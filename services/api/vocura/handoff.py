import os

from fastapi import HTTPException

from .contracts import State
from .db import event, identifier
from .tools import execute, result


def transition(db, call, state):
    previous = call['state']
    if previous != state:
        call['state'] = state
        event(db, call['id'], 'state.changed', previous=previous, state=state)


def current(db, call_id):
    return db.execute('SELECT * FROM escalations WHERE call_id = %s', (call_id,)).fetchone()


def request(db, call, risk, text):
    old = current(db, call['id'])
    if old:
        if old['level'] == 'E1' and risk.level == 'E2' and old['status'] != 'RESOLVED':
            db.execute('''UPDATE escalations SET level = 'E2', category = %s, reason = %s,
                          exact_phrase = %s WHERE id = %s''',
                       (risk.category, risk.category.replace('_', ' '), text, old['id']))
            event(db, call['id'], 'safety.triggered', level='E2', category=risk.category,
                  escalation_id=old['id'])
        return current(db, call['id'])
    escalation_id = identifier('esc')
    transition(db, call, State.HANDOFF_PENDING)
    db.execute('''INSERT INTO escalations (id, call_id, level, status, category, reason, exact_phrase, paused_intent)
                  VALUES (%s, %s, %s, 'REQUESTED', %s, %s, %s, %s)''',
               (escalation_id, call['id'], risk.level, risk.category, risk.category.replace('_', ' '),
                text, call['intent']))
    event(db, call['id'], 'escalation.created', escalation_id=escalation_id,
          level=risk.level, status='REQUESTED')
    outcome, _ = execute(db, call['id'], 'create_escalation', lambda failure:
                         result('FAILED', code='QUEUE_UNAVAILABLE') if failure else result())
    if outcome.status == 'SUCCEEDED':
        db.execute("UPDATE escalations SET status = 'QUEUED', updated_at = now() WHERE id = %s",
                   (escalation_id,))
        event(db, call['id'], 'escalation.delivered', escalation_id=escalation_id,
              level=risk.level, status='QUEUED')
    else:
        open_fallback(db, call, escalation_id, 'queue_unavailable')
    if os.getenv('VOCURA_MODE') == 'live' and outcome.status == 'SUCCEEDED':
        db.execute("UPDATE escalations SET deadline = now() + interval '60 seconds' WHERE id = %s", (escalation_id,))
    return current(db, call['id'])


def media_report(db, call, attempt, side, failed):
    escalation = current(db, call['id'])
    if not escalation or escalation['attempt'] != attempt or escalation['status'] not in ('ACKNOWLEDGED', 'CONNECTED'):
        raise HTTPException(409, 'Audio attempt has expired')
    if failed:
        open_fallback(db, call, escalation['id'], side + '_audio_unavailable')
    elif not call['ended_at'] and escalation['status'] == 'ACKNOWLEDGED':
        field = 'caller_received' if side == 'caller' else 'staff_received'
        if not escalation[field]:
            db.execute(f'UPDATE escalations SET {field} = true WHERE id = %s', (escalation['id'],))
            event(db, call['id'], 'escalation.audio_received', side=side, escalation_id=escalation['id'])
        connected = db.execute("UPDATE escalations SET status = 'CONNECTED', deadline = NULL, updated_at = now() "
                               "WHERE id = %s AND caller_received AND staff_received RETURNING id", (escalation['id'],)).fetchone()
        if connected:
            event(db, call['id'], 'escalation.connected', escalation_id=escalation['id'], status='CONNECTED')
    return current(db, call['id'])


def open_fallback(db, call, escalation_id, reason):
    db.execute("UPDATE escalations SET status = 'FALLBACK_OPEN', deadline = NULL, attempt = NULL, owner_session = NULL, owner_role = NULL, updated_at = now() WHERE id = %s",
               (escalation_id,))
    event(db, call['id'], 'escalation.failed', escalation_id=escalation_id, reason=reason,
          status='FALLBACK_OPEN', supervisor_alert=True)
    if call['ended_at'] is None:
        transition(db, call, State.HANDOFF_FALLBACK)


def message(call, escalation):
    status = escalation['status']
    if status == 'FALLBACK_OPEN':
        language = 'HI' if call['language'] != 'en' else 'EN'
        return ('The staff connection is unavailable. ' +
                os.getenv(f'VOCURA_FALLBACK_{language}', '') if language == 'EN' else
                'स्टाफ से कॉल नहीं जुड़ सकी। ' + os.getenv(f'VOCURA_FALLBACK_{language}', '')).strip()
    if status == 'ACKNOWLEDGED':
        return ('A staff member has accepted the request.' if call['language'] == 'en' else
                'स्टाफ ने आपका अनुरोध स्वीकार कर लिया है।')
    if status == 'CONNECTED':
        return 'Staff audio is connected.' if call['language'] == 'en' else 'स्टाफ से ऑडियो जुड़ गया है।'
    if status == 'QUEUED':
        if escalation['category'] == 'clinical_question':
            return ('I can’t assess symptoms, interpret reports, or give medical advice. Staff have been alerted.'
                    if call['language'] == 'en' else 'मैं चिकित्सा सलाह नहीं दे सकता। स्टाफ को सूचना दे दी गई है।')
        return ('Staff have been alerted.' if call['language'] == 'en' else 'स्टाफ को सूचना दे दी गई है।')
    return ('The staff request was recorded.' if call['language'] == 'en' else 'स्टाफ का अनुरोध दर्ज है।')
