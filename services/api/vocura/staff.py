import asyncio
import json
import os
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from . import handoff
from .contracts import StaffLogin, State
from typing import Literal
from .db import connect, digest, event, identifier
from .workflow import CallMissing, get_call, save_call


router = APIRouter(prefix='/api/staff')
COOKIE = 'vocura_staff'
ROLES = ('front_desk', 'nurse', 'supervisor')
ESCALATION_ROLES = ('nurse', 'supervisor')
VISIBLE_EVENTS = {
    'call.started', 'call.ended', 'state.changed', 'turn.final', 'intent.classified', 'tool.called',
    'tool.completed', 'safety.triggered', 'escalation.created', 'escalation.delivered',
    'escalation.acknowledged', 'escalation.failed', 'escalation.resolved', 'escalation.connected', 'speech.unusable', 'mic.lost', 'escalation.audio_received', 'appointment.reconciled', 'appointment.mutated',
    'notification.sent', 'knowledge.answered', 'knowledge.abstained', 'knowledge.conflict',
}


@router.post('/session')
def login(body: StaffLogin, response: Response):
    if (os.getenv('VOCURA_MODE', 'fixture') != 'fixture' and
            os.getenv('VOCURA_SYNTHETIC_STAFF_IN_LIVE') != '1'):
        raise HTTPException(503, 'Staff identity provider has not been configured')
    matches = [role for role in ROLES if (configured := os.getenv(f'VOCURA_FIXTURE_{role.upper()}_TOKEN')) and
               secrets.compare_digest(body.token.encode(), configured.encode())]
    if len(matches) != 1:
        raise HTTPException(401, 'Invalid credentials')
    token = secrets.token_urlsafe(32)
    with connect() as db:
        db.execute("INSERT INTO staff_sessions VALUES (%s, %s, now() + interval '8 hours')", (digest(token), matches[0]))
    response.set_cookie(COOKIE, token, max_age=28800, httponly=True, samesite='strict',
                        secure=os.getenv('VOCURA_SECURE_COOKIES') == '1', path='/api/staff')
    response.headers['Cache-Control'] = 'no-store'
    return {'role': matches[0]}


def authenticated_role(db, request):
    token = request.cookies.get(COOKIE)
    if token:
        row = db.execute('SELECT role FROM staff_sessions WHERE token_hash = %s AND expires_at > now()',
                         (digest(token),)).fetchone()
        if row:
            return row['role']
    raise HTTPException(401, 'Staff session required')


def call_row(call):
    return {'call_id': call['id'], 'caller_label': f"Caller {call['id'][-4:].upper()}",
            'language': call['language'], 'intent': call['intent'], 'state': call['state'],
            'started_at': call['started_at'].astimezone(timezone.utc),
            'ended_at': call['ended_at'].astimezone(timezone.utc) if call['ended_at'] else None,
            'verification': call['verification'], 'appointment_updated': call['appointment_updated'],
            'handoff': None if not call['escalation_id'] else
            {'id': call['escalation_id'], 'level': call['level'], 'status': call['status']}}


LIST_CALLS = '''SELECT c.id, c.language, c.intent, c.state, c.started_at, c.ended_at, c.verification,
                       e.id AS escalation_id, e.level, e.status,
                       EXISTS (SELECT 1 FROM events a WHERE a.call_id = c.id AND a.type = 'appointment.mutated')
                           AS appointment_updated
                FROM calls c LEFT JOIN escalations e ON e.call_id = c.id'''


@router.get('/snapshot')
def snapshot(request: Request, response: Response):
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        role = authenticated_role(db, request)
        cursor = db.execute('SELECT coalesce(max(seq), 0) AS cursor FROM events').fetchone()['cursor']
        calls = [call_row(call) for call in db.execute(LIST_CALLS + ' ORDER BY c.started_at DESC, c.id').fetchall()]
    response.headers['Cache-Control'] = 'no-store'
    counts = {'active': sum(call['ended_at'] is None for call in calls),
              'open_escalations': sum(bool(call['handoff'] and call['handoff']['status'] != 'RESOLVED') for call in calls),
              'completed': sum(call['appointment_updated'] for call in calls)}
    return {'cursor': cursor, 'calls': calls, 'counts': counts, 'role': role}


def visible_event(row, role):
    kind = row['type']
    if kind not in VISIBLE_EVENTS and role != 'supervisor':
        return None
    data = dict(row['data'])
    if role != 'supervisor':
        data.pop('appointment_ref', None)
    if role not in ESCALATION_ROLES:
        for field in ('category', 'reason', 'supervisor_alert'):
            data.pop(field, None)
    return {**row, 'ts': row['ts'].astimezone(timezone.utc), 'data': data}


@router.get('/calls/{call_id}')
def details(call_id: str, request: Request, response: Response):
    with connect() as db:
        role = authenticated_role(db, request)
        row = db.execute(LIST_CALLS + ' WHERE c.id = %s', (call_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Call not found')
        call = get_call(db, call_id)
        escalation = handoff.current(db, call_id)
        card = call_row(row)
        fields = {key: call['context'][key] for key in ('department', 'date', 'contact_preference') if key in call['context']}
        if escalation:
            card['handoff']['summary'] = f"Staff requested during {(escalation['paused_intent'] or 'call intake').lower()}."
            if role in ESCALATION_ROLES:
                card['handoff'].update(owned_here=escalation['owner_session'] == digest(request.cookies[COOKIE]), owner_role=escalation['owner_role'], reason=escalation['reason'], exact_phrase=escalation['exact_phrase'])
                event(db, call_id, 'audit.sensitive_view', role=role, field='handoff.exact_phrase')
        rows = db.execute('SELECT seq, type, ts, call_id, data FROM events WHERE call_id = %s ORDER BY seq',
                          (call_id,)).fetchall()
        timeline = [item for row in rows if (item := visible_event(row, role))]
    response.headers['Cache-Control'] = 'no-store'
    return {**card, 'extracted_fields': fields, 'timeline': timeline}


def replay(request, cursor):
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        role = authenticated_role(db, request)
        latest = db.execute('SELECT coalesce(max(seq), 0) AS seq FROM events').fetchone()['seq']
        window = max(1, int(os.getenv('VOCURA_EVENT_REPLAY_WINDOW', '2000')))
        if cursor > latest or cursor < max(0, latest - window):
            return None, latest
        rows = db.execute('SELECT seq, type, ts, call_id, data FROM events WHERE seq > %s ORDER BY seq LIMIT 200',
                          (cursor,)).fetchall()
        return [item for row in rows if (item := visible_event(row, role))], rows[-1]['seq'] if rows else cursor


@router.get('/events')
async def staff_events(request: Request, after: int = 0):
    try:
        cursor = max(0, int(request.headers.get('Last-Event-ID', after)))
    except ValueError:
        raise HTTPException(400, 'Invalid event cursor') from None
    initial = await run_in_threadpool(replay, request, cursor)

    async def messages():
        batch = initial
        while not await request.is_disconnected():
            items, head = batch
            if items is None:
                yield f'event: stream.reset\ndata: {{"cursor": {head}}}\n\n'
                return
            for item in items:
                payload = json.dumps(jsonable_encoder(item), ensure_ascii=False, separators=(',', ':'))
                yield f"id: {item['seq']}\nevent: {item['type']}\ndata: {payload}\n\n"
            if not items:
                yield ': heartbeat\n\n'
            await asyncio.sleep(0.35)
            try:
                batch = await run_in_threadpool(replay, request, head)
            except HTTPException:
                return

    return StreamingResponse(messages(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})


@router.post('/escalations/{escalation_id}/room-grant')
def staff_room_grant(escalation_id: str, request: Request, response: Response):
    with connect() as db:
        if authenticated_role(db, request) not in ESCALATION_ROLES:
            raise HTTPException(403, 'Staff audio requires nurse or supervisor access')
        if os.getenv('VOCURA_MODE') != 'live':
            raise HTTPException(409, 'Staff audio requires a live call')
        row = db.execute('SELECT call_id FROM escalations WHERE id = %s', (escalation_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Escalation not found')
        call = get_call(db, row['call_id'], lock=True)
        escalation = handoff.current(db, call['id'])
        if call['ended_at'] or escalation['status'] != 'ACKNOWLEDGED':
            raise HTTPException(409, 'An open call and accepted handoff are required')
        live_start = db.execute("""SELECT 1 FROM events WHERE call_id = %s AND type = 'call.started'
                                   AND data->>'mode' = 'live'""", (call['id'],)).fetchone()
        if not live_start:
            raise HTTPException(409, 'This call has no live room')
        url = os.getenv('LIVEKIT_PUBLIC_URL') or os.getenv('LIVEKIT_URL')
        key, secret = os.getenv('LIVEKIT_API_KEY'), os.getenv('LIVEKIT_API_SECRET')
        if not (url and key and secret):
            raise HTTPException(503, 'Staff audio is unavailable')
        if escalation['owner_session'] != digest(request.cookies[COOKIE]) or escalation['attempt']:
            raise HTTPException(409, 'Staff session does not hold an available handoff')
        attempt = identifier('media')
        db.execute("UPDATE escalations SET attempt = %s, caller_received = false, staff_received = false, "
                   "deadline = now() + interval '30 seconds' WHERE id = %s", (attempt, escalation_id))
        from livekit import api
        grant = (api.AccessToken(key, secret).with_identity(f'staff-{attempt}')
                 .with_ttl(timedelta(minutes=1))
                 .with_grants(api.VideoGrants(room_join=True, room=call['id'], can_publish=True,
                                              can_publish_sources=['microphone'], can_subscribe=True,
                                              can_publish_data=False)).to_jwt())
        event(db, call['id'], 'escalation.room_grant_issued', escalation_id=escalation_id)
    response.headers['Cache-Control'] = 'no-store'
    return {'attempt': attempt, 'call_id': call['id'], 'room_url': url, 'room_token': grant}


@router.get('/calls/{call_id}/media/{attempt}')
def media_status(call_id: str, attempt: str, request: Request):
    with connect() as db:
        if authenticated_role(db, request) not in ESCALATION_ROLES:
            raise HTTPException(403, 'Staff session required')
        esc = handoff.current(db, call_id)
        if not esc or esc['attempt'] != attempt or esc['owner_session'] != digest(request.cookies[COOKIE]):
            raise HTTPException(409, 'Audio attempt has ended')
        return {'status': esc['status']}


@router.post('/calls/{call_id}/media/{attempt}/{signal}')
def staff_media(call_id: str, attempt: str, signal: Literal['received', 'failed'], request: Request):
    with connect() as db:
        role = authenticated_role(db, request)
        call = get_call(db, call_id, lock=True)
        esc = handoff.current(db, call_id)
        if role not in ESCALATION_ROLES or not esc or esc['owner_session'] != digest(request.cookies[COOKIE]):
            raise HTTPException(403, 'Handoff owner required')
        updated = handoff.media_report(db, call, attempt, 'staff', signal == 'failed')
        save_call(db, call)
        return {'status': updated['status']}


@router.post('/escalations/{escalation_id}/{action}')
def escalation_action(escalation_id: str, action: str, request: Request):
    if action not in ('ack', 'resolve'):
        raise HTTPException(404, 'Unknown staff action')
    with connect() as db:
        role = authenticated_role(db, request)
        row = db.execute('SELECT call_id FROM escalations WHERE id = %s', (escalation_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Escalation not found')
        call_id = row['call_id']
        if role not in ESCALATION_ROLES:
            event(db, call_id, 'security.staff_action_denied', role=role, action=action)
            db.commit()
            raise HTTPException(403, 'Escalation action requires nurse or supervisor')
        call = get_call(db, call_id, lock=True)
        escalation = handoff.current(db, call_id)
        if os.getenv('VOCURA_MODE') == 'live' and escalation['owner_session'] not in (None, digest(request.cookies[COOKIE])):
            raise HTTPException(409, 'Another staff session holds this call')
        if action == 'ack' and escalation['status'] in ('QUEUED', 'FALLBACK_OPEN'):
            if os.getenv('VOCURA_MODE') == 'live':
                db.execute("UPDATE escalations SET owner_session = %s, owner_role = %s, deadline = now() + interval '60 seconds' WHERE id = %s",
                           (digest(request.cookies[COOKIE]), role, escalation_id))
            status, kind = 'ACKNOWLEDGED', 'escalation.acknowledged'
            if not call['ended_at']:
                handoff.transition(db, call, State.HANDOFF_ACKNOWLEDGED)
        elif action == 'resolve' and escalation['status'] in ('ACKNOWLEDGED', 'FALLBACK_OPEN', 'CONNECTED'):
            db.execute('UPDATE escalations SET deadline = NULL, attempt = NULL WHERE id = %s', (escalation_id,))
            status, kind = 'RESOLVED', 'escalation.resolved'
        else:
            return {'id': escalation_id, 'status': escalation['status']}
        db.execute('UPDATE escalations SET status = %s, updated_at = now() WHERE id = %s', (status, escalation_id))
        event(db, call_id, kind, escalation_id=escalation_id, status=status)
        save_call(db, call)
        return {'id': escalation_id, 'status': status}
