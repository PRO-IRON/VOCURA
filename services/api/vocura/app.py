import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from typing import Literal

import psycopg
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import Field

from . import handoff, staff
from .contracts import CallStart, Input, State, TurnInput, TurnResult
from .db import api_connections, connect, digest, event, identifier, migrate
from .safety import Risk
from .workflow import CallMissing, ConflictingTurn, get_call, handle_turn, reply, save_call


CALL_COOKIE = 'vocura_caller'
FAULT_TOOLS = {'search_patient', 'verify_patient', 'register_patient', 'list_departments', 'list_doctors',
               'search_slots', 'book_appointment', 'update_appointment', 'get_appointment', 'send_notification',
               'queue_status', 'bill_status', 'report_status', 'create_escalation', 'create_followup'}


def expire_handoffs():
    with connect() as db:
        due = db.execute("SELECT c.id FROM calls c JOIN escalations e ON e.call_id = c.id "
                         "WHERE e.deadline <= now() ORDER BY e.deadline LIMIT 32 FOR UPDATE OF c SKIP LOCKED").fetchall()
        for row in due:
            call = get_call(db, row['id'])
            handoff.open_fallback(db, call, handoff.current(db, call['id'])['id'], 'handoff_timeout')
            save_call(db, call)


async def watch_deadlines():
    while True:
        try:
            await asyncio.to_thread(expire_handoffs)
        except psycopg.Error:
            logging.getLogger(__name__).exception('Handoff deadline check failed')
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    with api_connections():
        migrate()
        watcher = asyncio.create_task(watch_deadlines()) if mode() == 'live' else None
        try:
            yield
        finally:
            if watcher:
                watcher.cancel()
                with suppress(asyncio.CancelledError):
                    await watcher


app = FastAPI(title='Vocura', lifespan=lifespan)
app.include_router(staff.router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(status_code=422, content={'detail': [error['msg'] for error in exc.errors()]})


@app.exception_handler(CallMissing)
async def call_missing(request, exc):
    return JSONResponse(status_code=404, content={'detail': 'Call not found'})


@app.exception_handler(ConflictingTurn)
async def conflicting_turn(request, exc):
    return JSONResponse(status_code=409, content={'detail': 'Turn ID was already used for a different input'})


def mode():
    value = os.getenv('VOCURA_MODE', 'fixture')
    if value not in {'fixture', 'live'}:
        raise HTTPException(503, 'Invalid Vocura mode')
    return value


@app.get('/healthz')
def health():
    try:
        with connect() as db:
            db.execute('SELECT 1')
    except (KeyError, psycopg.Error):
        raise HTTPException(503, 'PostgreSQL unavailable') from None
    return {'ok': True, 'mode': mode()}


def grant(call_id, language):
    url = os.getenv('LIVEKIT_PUBLIC_URL') or os.getenv('LIVEKIT_URL')
    api_key = os.getenv('LIVEKIT_API_KEY')
    api_secret = os.getenv('LIVEKIT_API_SECRET')
    if not (url and api_key and api_secret):
        raise HTTPException(503, 'LiveKit has not been configured')
    from livekit import api

    return (url, api.AccessToken(api_key, api_secret)
            .with_identity(f'caller-{call_id}')
            .with_ttl(timedelta(minutes=5))
            .with_grants(api.VideoGrants(room_join=True, room=call_id, can_publish=True,
                                         can_subscribe=True, can_publish_data=False,
                                         can_publish_sources=['microphone']))
            .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(
                agent_name='vocura', metadata=language)]))
            .to_jwt())


@app.post('/api/calls', status_code=201)
def start_call(body: CallStart, response: Response):
    call_id = identifier('call')
    token = secrets.token_urlsafe(32)
    transport = mode()
    room_url, room_token = grant(call_id, body.language) if transport == 'live' else (None, None)
    with connect() as db:
        db.execute('INSERT INTO calls (id, session_hash, language, state) VALUES (%s, %s, %s, %s)',
                   (call_id, digest(token), body.language, State.CALL_RECEIVED))
        event(db, call_id, 'call.started', language=body.language, mode=transport)
        call = get_call(db, call_id)
        handoff.transition(db, call, State.DISCLOSURE)
        save_call(db, call)
    response.set_cookie(CALL_COOKIE, token, httponly=True, samesite='strict', max_age=7200,
                        secure=os.getenv('VOCURA_SECURE_COOKIES') == '1', path=f'/api/calls/{call_id}')
    response.headers['Cache-Control'] = 'no-store'
    return {'call_id': call_id, 'room_url': room_url, 'room_token': room_token, 'mode': transport,
            'disclosure': ('I’m Vocura, your AI receptionist.' if body.language == 'en' else
                           'मैं वोकरा, एआई रिसेप्शनिस्ट हूँ।')}


def authorize_caller(call, request):
    supplied = digest(request.cookies.get(CALL_COOKIE, ''))
    if not secrets.compare_digest(supplied, call['session_hash']):
        raise HTTPException(403, 'Call session required')


def authorize_service(authorization):
    token = os.getenv('VOCURA_SERVICE_TOKEN')
    if not token or not secrets.compare_digest((authorization or '').encode(), f'Bearer {token}'.encode()):
        raise HTTPException(401, 'Service credentials required')


def status(db, call):
    escalation = handoff.current(db, call['id'])
    message = handoff.message(call, escalation) if escalation and not call['ended_at'] else None
    return reply(call, message, escalation, interrupted=escalation is not None)


@app.get('/api/calls/{call_id}', response_model=TurnResult)
def caller_status(call_id: str, request: Request, response: Response):
    with connect() as db:
        call = get_call(db, call_id)
        authorize_caller(call, request)
        response.headers['Cache-Control'] = 'no-store'
        return status(db, call)


@app.get('/internal/calls/{call_id}/status', response_model=TurnResult)
def internal_status(call_id: str, authorization: str | None = Header(None)):
    authorize_service(authorization)
    with connect() as db:
        return status(db, get_call(db, call_id))


@app.post('/api/calls/{call_id}/handoff', response_model=TurnResult)
def caller_handoff(call_id: str, request: Request):
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        authorize_caller(call, request)
        if call['ended_at']:
            return reply(call, escalation=handoff.current(db, call_id))
        escalation = handoff.request(db, call, Risk('E1', 'staff_requested'), None)
        save_call(db, call)
        return reply(call, handoff.message(call, escalation), escalation, interrupted=True)


@app.post('/api/calls/{call_id}/end', response_model=TurnResult)
def end_call(call_id: str, request: Request):
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        authorize_caller(call, request)
        if not call['ended_at']:
            esc = handoff.current(db, call_id)
            if esc and esc['status'] in ('QUEUED', 'ACKNOWLEDGED', 'CONNECTED') and mode() == 'live':
                handoff.open_fallback(db, call, esc['id'], 'caller_disconnected')
            handoff.transition(db, call, State.CLOSED)
            call['ended_at'] = datetime.now(timezone.utc)
            call['context'] = {key: call['context'][key] for key in ('department', 'date', 'contact_preference') if key in call['context']}
            save_call(db, call)
            event(db, call_id, 'call.ended')
        return reply(call, escalation=handoff.current(db, call_id), interrupted=True)


class FixtureText(Input):
    turn_id: str = Field(min_length=1, max_length=96)
    text: str = Field(max_length=2000)
    language: Literal['en', 'hi', 'hi-en']


@app.post('/api/calls/{call_id}/fixture-turns', response_model=TurnResult)
def fixture_turn(call_id: str, body: FixtureText, request: Request):
    if mode() != 'fixture':
        raise HTTPException(404, 'Fixture mode is disabled')
    with connect() as db:
        authorize_caller(get_call(db, call_id), request)
    return handle_turn(TurnInput(call_id=call_id, source='fixture', final=True, confidence=1, **body.model_dump()))


@app.post('/api/calls/{call_id}/typed-turns', response_model=TurnResult)
def typed_turn(call_id: str, body: FixtureText, request: Request):
    if mode() != 'live':
        raise HTTPException(409, 'Live mode required')
    with connect() as db:
        authorize_caller(get_call(db, call_id), request)
    return handle_turn(TurnInput(call_id=call_id, source='typed', final=True, confidence=1, **body.model_dump()))


@app.post('/api/calls/{call_id}/media/{attempt}/{signal}')
def caller_media(call_id: str, attempt: str, signal: Literal['received', 'failed'], request: Request):
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        authorize_caller(call, request)
        esc = handoff.media_report(db, call, attempt, 'caller', signal == 'failed')
        save_call(db, call)
        return {'status': esc['status']}


@app.post('/api/calls/{call_id}/no-callback')
def no_callback(call_id: str, request: Request):
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        authorize_caller(call, request)
        if call['ended_at']:
            raise HTTPException(409, 'Call ended')
        if not call['context'].get('contact_preference'):
            call['context']['contact_preference'] = 'Do not call back'
            event(db, call_id, 'contact.preference_saved')
            save_call(db, call)
        return {'saved': True}


@app.post('/internal/calls/{call_id}/communication/{kind}')
def communication(call_id: str, kind: Literal['mic.lost', 'speech.unusable'], authorization: str | None = Header(None)):
    authorize_service(authorization)
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        esc = handoff.current(db, call_id)
        if not esc and not call['ended_at'] and not call['context'].get('check_in'):
            call['context']['check_in'] = True
            event(db, call_id, kind)
            save_call(db, call)
            return reply(call, 'Take your time. You can type or request staff.' if call['language'] == 'en'
                         else 'समय लें। आप लिख सकते हैं या स्टाफ से मदद माँग सकते हैं।', interrupted=True)
        return reply(call, escalation=esc)


@app.post('/internal/turns', response_model=TurnResult)
def internal_turn(turn: TurnInput, authorization: str | None = Header(None)):
    authorize_service(authorization)
    if (mode() == 'live') != (turn.source == 'voice'):
        raise HTTPException(409, 'Turn source does not match the configured mode')
    return handle_turn(turn)


class Fault(Input):
    call_id: str
    tool: str
    fault: Literal['timeout', 'error', 'unavailable'] | None


@app.put('/internal/fixture/faults')
def fixture_fault(body: Fault, authorization: str | None = Header(None)):
    authorize_service(authorization)
    if mode() != 'fixture' or body.tool not in FAULT_TOOLS:
        raise HTTPException(404, 'Fixture fault is unavailable')
    with connect() as db:
        get_call(db, body.call_id, lock=True)
        if body.fault:
            db.execute('''INSERT INTO fixture_faults VALUES (%s, %s, %s)
                          ON CONFLICT (call_id, tool) DO UPDATE SET fault = excluded.fault''',
                       (body.call_id, body.tool, body.fault))
        else:
            db.execute('DELETE FROM fixture_faults WHERE call_id = %s AND tool = %s', (body.call_id, body.tool))
    return {'tool': body.tool, 'fault': body.fault}


@app.post('/internal/fixture/escalations/{call_id}/connection-failed', response_model=TurnResult)
def connection_failed(call_id: str, authorization: str | None = Header(None)):
    authorize_service(authorization)
    if mode() != 'fixture':
        raise HTTPException(404, 'Fixture mode is disabled')
    with connect() as db:
        call = get_call(db, call_id, lock=True)
        escalation = handoff.current(db, call_id)
        if not escalation or escalation['status'] not in {'ACKNOWLEDGED', 'FALLBACK_OPEN'}:
            raise HTTPException(409, 'Staff acceptance is required')
        if escalation['status'] != 'FALLBACK_OPEN':
            handoff.open_fallback(db, call, escalation['id'], 'fixture_audio_connection_failed')
            save_call(db, call)
            escalation = handoff.current(db, call_id)
        return reply(call, handoff.message(call, escalation), escalation, interrupted=True)
