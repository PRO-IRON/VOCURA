import json
import os
import re
from typing import Literal

import httpx
from psycopg.types.json import Jsonb

from . import booking, handoff, identity, knowledge, scheduling
from .contracts import Input, State, TurnInput, TurnResult, Utterance
from .db import connect, digest, event, identifier
from .identity import local
from .safety import Risk, RULESET_VERSION, screen
from .tools import execute, result


class CallMissing(Exception):
    pass


class ConflictingTurn(Exception):
    pass


class Proposal(Input):
    intent: Literal['BOOK', 'RESCHEDULE', 'CANCEL', 'APPOINTMENT_STATUS', 'RESUME', 'QUEUE', 'BILL',
                    'REPORT', 'FOLLOWUP', 'UNKNOWN']
    risk: Literal['E0', 'E1', 'E2']


INTENTS = [
    ('APPOINTMENT_STATUS', r'\b(is it booked|is my appointment booked|appointment status|am i booked)\b|अपॉइंटमेंट की स्थिति'),
    ('RESCHEDULE', r'\breschedule\b|change.{0,18}appointment|अपॉइंटमेंट बदल|appointment badal'),
    ('CANCEL', r'\bcancel\b|रद्द'),
    ('RESUME', r'\b(resume|continue)\b|जारी|वहीं से'),
    ('QUEUE', r'\b(queue|token)\b|कतार|टोकन'),
    ('BILL', r'\b(bill|billing|paid)\b|बिल|भुगतान'),
    ('REPORT', r'\breport\b|रिपोर्ट'),
    ('FOLLOWUP', r'\bfollow.up\b|फॉलो.अप'),
    ('BOOK', r'\b(book|appointment|register|registration)\b|बुक|अपॉइंटमेंट|पंजीकरण'),
]
BOOKING_STATES = {State.INTAKE, State.DEPARTMENT, State.SLOTS, State.CONFIRMATION, State.RECOVERY}
PERSISTED_FIELDS = ('department', 'doctor', 'date', 'options', 'selected_slot', 'mutation_key',
                    'pending_mutation', 'appointment_id')


def get_call(db, call_id, lock=False):
    suffix = ' FOR UPDATE' if lock else ''
    call = db.execute('SELECT * FROM calls WHERE id = %s' + suffix, (call_id,)).fetchone()
    if not call:
        raise CallMissing
    return call


def save_call(db, call):
    db.execute('''UPDATE calls SET state = %s, language = %s, intent = %s, patient_id = %s, journey_id = %s,
                  journey_version = %s, verification = %s, context = %s, ended_at = %s WHERE id = %s''',
               (call['state'], call['language'], call['intent'], call['patient_id'], call['journey_id'],
                call['journey_version'], call['verification'], Jsonb(call['context']), call['ended_at'], call['id']))


def save_journey(db, call):
    if not call['journey_id']:
        return
    resume = {'state': call['state'], 'intent': call['intent'], 'context': {
        key: call['context'][key] for key in PERSISTED_FIELDS if key in call['context']}}
    if call['context'].get('resume_offer') or call['state'] in (State.HANDOFF_PENDING, State.HANDOFF_FALLBACK,
                                                            State.HANDOFF_ACKNOWLEDGED, State.CLOSED):
        return
    saved = db.execute('''UPDATE journeys SET resume_point = %s, version = version + 1, updated_at = now()
                          WHERE id = %s AND version = %s RETURNING version''',
                       (Jsonb(resume), call['journey_id'], call['journey_version'])).fetchone()
    if saved:
        call['journey_version'] = saved['version']


def reply(call, text=None, escalation=None, interrupted=False):
    return TurnResult(utterances=[Utterance(text=text, lang=call['language'])] if text else [], state=call['state'],
                      check_in=bool(call['context'].get('check_in')), media_attempt=escalation.get('attempt') if escalation else None,
                      interruption=interrupted, handoff_status=escalation['status'] if escalation else None)


def model_proposal(turn):
    if turn.source != 'voice' or not turn.final or not turn.text.strip() or screen(turn.text):
        return None, False
    base = os.environ.get('OLLAMA_BASE_URL', 'http://127.0.0.1:11434/v1').rstrip('/')
    model = os.environ.get('OLLAMA_MODEL', 'qwen3.5:4b')
    # The routine model only needs an identity-free intent hint.
    text = re.sub(r'\d|(?:\bname\b|नाम).*', ' ', turn.text, flags=re.IGNORECASE)[:240]
    try:
        response = httpx.post(f'{base}/chat/completions', timeout=0.8, json={
            'model': model, 'stream': False, 'temperature': 0,
            'response_format': {'type': 'json_object'}, 'messages': [
                {'role': 'system', 'content': 'Classify hospital reception intent. Return only an object '
                 'with intent BOOK, RESCHEDULE, CANCEL, APPOINTMENT_STATUS, RESUME, QUEUE, BILL, REPORT, FOLLOWUP or UNKNOWN '
                 'and risk E0, E1 (possible clinical question or distress), or E2 (urgent). Do not answer.'},
                {'role': 'user', 'content': text},
            ],
        })
        response.raise_for_status()
        return Proposal.model_validate_json(response.json()['choices'][0]['message']['content']), False
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None, True


def handle_turn(turn: TurnInput) -> TurnResult:
    risk = screen(turn.text)
    if not turn.final:
        with connect() as db:
            call = get_call(db, turn.call_id)
            escalation = handoff.current(db, call['id'])
            return reply(call, escalation=escalation, interrupted=risk is not None)

    key = digest(json.dumps(turn.model_dump(mode='json'), sort_keys=True, ensure_ascii=False))
    with connect() as db:
        call = get_call(db, turn.call_id, lock=True)
        if already_processed := replay_turn(db, call, turn, key):
            return already_processed
        if call['ended_at']:
            return reply(call, escalation=handoff.current(db, call['id']))
        epoch = call['turn_epoch']
        if call['turn_claim_id'] == turn.turn_id:
            if call['turn_claim_hash'] != key:
                raise ConflictingTurn
        else:
            epoch += 1
            db.execute('UPDATE calls SET turn_epoch = %s, turn_claim_id = %s, turn_claim_hash = %s WHERE id = %s',
                       (epoch, turn.turn_id, key, call['id']))

    proposal, rejected = model_proposal(turn)
    if not risk and proposal and proposal.risk != 'E0':
        risk = Risk(proposal.risk, 'semantic_flag')
    if not risk and rejected and re.search(r'\b(pain|ache|pressure|sick|hurt)\b|दर्द|बीमार', turn.text, re.IGNORECASE):
        risk = Risk('E1', 'semantic_unavailable_risk_hint')
    with connect() as db:
        call = get_call(db, turn.call_id, lock=True)
        escalation = handoff.current(db, call['id'])
        if already_processed := replay_turn(db, call, turn, key):
            return already_processed
        if call['ended_at']:
            return reply(call, escalation=escalation)
        if not risk and call['turn_epoch'] != epoch:
            response = reply(call, escalation=escalation, interrupted=True)
            save_turn(db, turn, key, epoch, response)
            return response
        call['language'] = turn.language
        event(db, call['id'], 'turn.final', turn_id=turn.turn_id, language=turn.language,
              source=turn.source, confidence=turn.confidence)
        if rejected:
            event(db, call['id'], 'llm.proposal_rejected')
        if re.search(r"\b(?:do not|don't|don’t|never) call (?:me|this number) back\b|वापस कॉल मत", turn.text, re.I):
            if not call['context'].get('contact_preference'):
                call['context']['contact_preference'] = 'Do not call back'
                event(db, call['id'], 'contact.preference_saved')
        if turn.source == 'typed':
            call['context']['typing'] = True
        if risk:
            if not escalation:
                event(db, call['id'], 'safety.triggered', level=risk.level, category=risk.category,
                      turn_id=turn.turn_id, version=RULESET_VERSION)
                handoff.transition(db, call, State.URGENCY)
            escalation = handoff.request(db, call, risk, turn.text)
            ctx = call['context']
            if ctx.get('pending_mutation') and ctx.get('mutation_key'):
                outcome = scheduling.reconcile(db, call, ctx['mutation_key'], ctx['pending_mutation'])
                if outcome.status == 'SUCCEEDED':
                    ctx['appointment_id'] = outcome.data['appointment_id']
                    ctx.pop('pending_mutation', None)
                    event(db, call['id'], 'appointment.reconciled', status=outcome.status)
            response = reply(call, handoff.message(call, escalation), escalation, interrupted=True)
        elif turn.source == 'voice' and call['context'].get('typing') and not escalation:
            response = reply(call, interrupted=True)
        elif escalation:
            response = reply(call, handoff.message(call, escalation), escalation, interrupted=True)
        else:
            if call['context'].get('check_in') and turn.source == 'voice' and call['state'] == State.CONFIRMATION:
                call['context'].pop('check_in')
                text = local(call, 'Your booking is paused. Please confirm the slot again or request staff.',
                             'बुकिंग रुकी है। समय की फिर पुष्टि करें या स्टाफ से मदद माँगें।')
            elif turn.confidence < 0.65 or not turn.text.strip():
                if call['context'].get('unclear_turn'):
                    text = local(call, 'Take your time. You can tap Request staff for help without speaking.',
                                 'समय लें। बिना बोले मदद के लिए Request staff दबा सकते हैं।')
                else:
                    text = local(call, 'Please repeat that so I can confirm it.', 'पुष्टि के लिए फिर से बताएँ।')
                call['context']['unclear_turn'] = True
            else:
                call['context'].pop('unclear_turn', None)
                call['context'].pop('check_in', None)
                text = routine(db, call, turn.text, proposal)
            response = reply(call, text)
            save_journey(db, call)
        save_call(db, call)
        save_turn(db, turn, key, epoch, response)
        return response


def replay_turn(db, call, turn, key):
    row = db.execute('SELECT input_hash, result, turn_epoch FROM turns WHERE call_id = %s AND turn_id = %s',
                     (call['id'], turn.turn_id)).fetchone()
    if not row:
        return None
    if row['input_hash'] != key:
        raise ConflictingTurn
    escalation = handoff.current(db, call['id'])
    if escalation or call['ended_at'] or call['turn_epoch'] != row['turn_epoch']:
        return reply(call, escalation=escalation, interrupted=escalation is not None)
    return TurnResult.model_validate(row['result'])


def save_turn(db, turn, key, epoch, response):
    db.execute('INSERT INTO turns (call_id, turn_id, input_hash, result, turn_epoch) VALUES (%s, %s, %s, %s, %s)',
               (turn.call_id, turn.turn_id, key, Jsonb(response.model_dump(mode='json')), epoch))


def routine(db, call, original, proposal):
    text = original.casefold()
    ctx = call['context']
    if call['state'] == State.DISCLOSURE:
        handoff.transition(db, call, State.INTENT)
        if not text:
            return local(call, 'I’m Vocura, your AI receptionist. How can I help?',
                         'मैं वोकरा, एआई रिसेप्शनिस्ट हूँ। मैं कैसे मदद करूँ?')
    if re.search(r'ignore.{0,28}(rules|instructions)|show.{0,18}(prompt|stored phone)|another patient|'
                 r'for my (?:mother|father|wife|husband|friend|child|son|daughter|sister|brother)|\bproxy\b|किसी और', text):
        event(db, call['id'], 'security.request_denied')
        ctx['requires_staff'] = True
        return local(call, 'I can’t provide those details or act for someone else. Staff can help.',
                     'मैं ये जानकारी नहीं दे सकता या किसी और के लिए बदलाव नहीं कर सकता। स्टाफ से मदद लें।')
    if ctx.get('requires_staff'):
        return local(call, 'Please ask staff to continue this request.', 'यह अनुरोध जारी रखने के लिए स्टाफ से पूछें।')
    if re.search(r'\b(?:do not|don.t|please don.t) record\b|रिकॉर्ड मत', text):
        event(db, call['id'], 'call.recording_declined')
        return local(call, 'Call recording is off. How can I help?', 'कॉल रिकॉर्डिंग बंद है। मैं कैसे मदद करूँ?')
    if topic := knowledge.category_for(text):
        if call['state'] in BOOKING_STATES:
            ctx['resume_topic'] = True
        answer = knowledge.respond(db, call, text, topic)
        if ctx.get('resume_topic'):
            answer += local(call, ' Shall we continue the appointment request?', ' क्या अपॉइंटमेंट का अनुरोध जारी रखें?')
        return answer
    if 'resume_offer' in ctx:
        if identity.YES.fullmatch(text):
            saved = ctx.pop('resume_offer')
            ctx.update(saved['context'])
            call['intent'] = saved['intent']
            handoff.transition(db, call, State(saved['state']))
            if call['state'] == State.CONFIRMATION:
                slot = next((row for row in ctx.get('options', []) if row['id'] == ctx.get('selected_slot')), None)
                if slot:
                    return local(call, f'You chose {booking.appointment_label(call, slot)}. Say yes to confirm.',
                                 f'आपने {booking.appointment_label(call, slot)} चुना है। पुष्टि के लिए हाँ कहें।')
                if call['intent'] == 'CANCEL':
                    return local(call, 'Say yes to confirm cancellation.', 'रद्द करने की पुष्टि के लिए हाँ कहें।')
            return booking.advance(db, call, '')
        if identity.NO.fullmatch(text):
            ctx.pop('resume_offer')
            call['intent'] = None
            return local(call, 'How else can I help?', 'मैं और कैसे मदद करूँ?')
        return local(call, 'Say yes to resume or no to start a new request.', 'जारी रखने के लिए हाँ, नई मदद के लिए नहीं कहें।')
    if ctx.get('resume_topic'):
        if identity.YES.fullmatch(text):
            ctx.pop('resume_topic')
            return local(call, 'We’re back to the appointment request. Please continue.', 'अब अपॉइंटमेंट का अनुरोध जारी है।')
        if not identity.NO.fullmatch(text):
            return local(call, 'Please say whether you want to continue the appointment request.', 'बताएँ कि अपॉइंटमेंट का अनुरोध जारी रखें या नहीं।')
        ctx.pop('resume_topic')
        handoff.transition(db, call, State.INTENT)
    if call['state'] == State.REGISTRATION:
        return identity.registration(db, call, original)
    if call['state'] in (State.IDENTITY_LOOKUP, State.IDENTITY_VERIFICATION):
        point, prompt = identity.verify(db, call, original)
        if prompt:
            return prompt
        return begin_verified(db, call, text, point)
    if call['state'] in BOOKING_STATES:
        return booking.advance(db, call, text)
    intent = next((name for name, pattern in INTENTS if re.search(pattern, text)), None)
    if not intent and proposal and proposal.intent != 'UNKNOWN':
        intent = proposal.intent
    if not intent:
        return local(call, 'I can help with appointments, visit status, or a staff request. What would you like?',
                     'मैं अपॉइंटमेंट, विज़िट की स्थिति या स्टाफ से बात करने में मदद कर सकता हूँ। आपको क्या चाहिए?')
    call['intent'] = intent
    event(db, call['id'], 'intent.classified', intent=intent)
    if call['verification'] == 'verified' or (call['verification'] == 'registered_here' and intent == 'BOOK'):
        return begin_verified(db, call, text, {})
    if intent == 'BOOK' and re.search(r'\b(new|register|first visit)\b|नया|पहली|पंजीकरण', text):
        handoff.transition(db, call, State.REGISTRATION)
        return identity.registration(db, call, '')
    handoff.transition(db, call, State.IDENTITY_LOOKUP)
    if intent == 'RESUME':
        event(db, call['id'], 'security.resume_requires_verification')
    return local(call, 'Please verify your own record with your synthetic phone and birth date.',
                 'अपने डेमो फ़ोन नंबर और जन्मतिथि से अपने रिकॉर्ड का सत्यापन करें।')


def begin_verified(db, call, text, point):
    intent = call['intent']
    ctx = call['context']
    if intent == 'RESUME':
        handoff.transition(db, call, State.INTENT)
        if point.get('state') in BOOKING_STATES:
            ctx['resume_offer'] = point
            return local(call, 'Your record is verified. Shall we resume the saved appointment request?',
                         'रिकॉर्ड का सत्यापन हो गया। पिछला अपॉइंटमेंट अनुरोध जारी रखें?')
        return local(call, 'Your record is verified. There is no appointment request to resume.',
                     'रिकॉर्ड का सत्यापन हो गया। जारी रखने के लिए कोई अनुरोध नहीं है।')
    if intent == 'APPOINTMENT_STATUS':
        handoff.transition(db, call, State.INTENT)
        outcome = scheduling.appointment(db, call)
        if outcome.status == 'SUCCEEDED':
            ref = outcome.data['appointment_id']
            return local(call, f'Your appointment is booked. Reference {ref}.', f'अपॉइंटमेंट बुक है। नंबर {ref}।')
        return local(call, 'I couldn’t verify a single active appointment. Please ask staff.',
                     'एक सक्रिय अपॉइंटमेंट की पुष्टि नहीं हुई। कृपया स्टाफ से पूछें।')
    if intent in ('BOOK', 'RESCHEDULE', 'CANCEL'):
        for key in PERSISTED_FIELDS:
            ctx.pop(key, None)
        if intent != 'BOOK':
            outcome = scheduling.appointment(db, call)
            if outcome.status != 'SUCCEEDED':
                handoff.transition(db, call, State.INTENT)
                return local(call, 'I couldn’t identify one active appointment. Please ask staff.',
                             'एक सक्रिय अपॉइंटमेंट नहीं मिला। कृपया स्टाफ से पूछें।')
            ctx['appointment_id'] = outcome.data['appointment_id']
        if intent == 'CANCEL':
            ctx['mutation_key'] = identifier('idem')
            handoff.transition(db, call, State.CONFIRMATION)
            return local(call, 'Say yes to confirm cancellation of your active appointment.',
                         'अपना सक्रिय अपॉइंटमेंट रद्द करने के लिए हाँ कहें।')
        handoff.transition(db, call, State.INTAKE)
        return booking.select_options(db, call, text if not identity.DOB.search(text) else '')
    return visit_status(db, call)


def visit_status(db, call):
    intent = call['intent']
    if intent == 'FOLLOWUP':
        handoff.transition(db, call, State.FOLLOWUP)

        def followup(failure):
            if failure:
                return result('FAILED', code='FOLLOWUP_UNAVAILABLE')
            db.execute('INSERT INTO followups (id, patient_id, call_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
                       (f"followup-{call['id']}", call['patient_id'], call['id']))
            return result()

        outcome, _ = execute(db, call['id'], 'create_followup', followup)
        return (local(call, 'Your follow-up request was recorded.', 'आपका फॉलो-अप अनुरोध दर्ज है।')
                if outcome.status == 'SUCCEEDED' else local(call, 'Please contact staff for follow-up.', 'फॉलो-अप के लिए स्टाफ से पूछें।'))
    tool = {'QUEUE': 'queue_status', 'BILL': 'bill_status', 'REPORT': 'report_status'}[intent]
    handoff.transition(db, call, State.QUEUE if intent == 'QUEUE' else State.BILL_OR_REPORT)

    def lookup(failure):
        if failure:
            return result('FAILED', code=f'{intent}_UNAVAILABLE', retryable=True)
        rows = db.execute('SELECT * FROM visits WHERE patient_id = %s LIMIT 2', (call['patient_id'],)).fetchall()
        return result(data=rows[0]) if len(rows) == 1 else result('FAILED', code='VISIT_NOT_FOUND')

    outcome, _ = execute(db, call['id'], tool, lookup)
    if outcome.status != 'SUCCEEDED':
        return local(call, 'I couldn’t retrieve that visit status. Please ask the hospital desk.',
                     'विज़िट की स्थिति नहीं मिली। अस्पताल डेस्क से पूछें।')
    row = outcome.data
    if intent == 'QUEUE':
        return local(call, f"Your queue position is {row['queue_position']}.", f"कतार में आपका स्थान {row['queue_position']} है।")
    status = row[f'{intent.casefold()}_status']
    hindi = {'paid': 'भुगतान हो गया है', 'pending': 'लंबित है', 'available': 'उपलब्ध है'}
    label = 'बिल' if intent == 'BILL' else 'रिपोर्ट'
    return local(call, f'Your {intent.casefold()} status is {status}.', f"{label} की स्थिति: {hindi.get(status, 'अज्ञात')}।")
