from datetime import date
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from .contracts import ToolResult
from .db import event, identifier
from .tools import execute, result


KOLKATA = ZoneInfo('Asia/Kolkata')


def search_slots(db, call_id, department=None, doctor=None, day=None):
    def search(failure):
        if failure:
            return result('FAILED', code='SCHEDULER_UNAVAILABLE', retryable=True)
        rows = db.execute('''
            SELECT s.id, s.starts_at, d.name FROM slots s JOIN doctors d ON s.doctor_id = d.id
            WHERE s.starts_at > now() AND (%(department)s::text IS NULL OR d.department_id = %(department)s)
              AND (%(doctor)s::text IS NULL OR d.id = %(doctor)s)
              AND (%(day)s::date IS NULL OR (s.starts_at AT TIME ZONE 'Asia/Kolkata')::date = %(day)s)
              AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.slot_id = s.id AND a.status = 'booked')
            ORDER BY s.starts_at, s.id LIMIT 3
        ''', {'department': department, 'doctor': doctor, 'day': day}).fetchall()
        slots = [{'id': row['id'], 'starts_at': row['starts_at'].astimezone(KOLKATA).isoformat(),
                  'doctor': row['name']} for row in rows]
        return result(data={'slots': slots}) if slots else result('FAILED', code='NO_SLOTS')
    return execute(db, call_id, 'search_slots', search)[0]


def appointment(db, call):
    def lookup(failure):
        if failure:
            return result('FAILED', code='SCHEDULER_UNAVAILABLE', retryable=True)
        rows = db.execute('''SELECT id FROM appointments WHERE patient_id = %s AND status = 'booked'
                             ORDER BY id LIMIT 2''', (call['patient_id'],)).fetchall()
        if len(rows) != 1:
            return result('FAILED', code='AMBIGUOUS_APPOINTMENT' if rows else 'NO_APPOINTMENT')
        return result(data={'appointment_id': rows[0]['id']})
    return execute(db, call['id'], 'get_appointment', lookup)[0]


def change_appointment(db, call, key, request):
    def change(failure):
        existing = db.execute('SELECT request, result FROM mutations WHERE key = %s', (key,)).fetchone()
        if existing:
            if existing['request'] != request:
                return result('FAILED', code='IDEMPOTENCY_CONFLICT')
            return ToolResult.model_validate(existing['result'])
        if failure == 'error' or failure == 'unavailable':
            return result('FAILED', code='SCHEDULER_UNAVAILABLE', retryable=True)
        outcome = mutate(db, call, request)
        db.execute('INSERT INTO mutations VALUES (%s, %s, %s)',
                   (key, Jsonb(request), Jsonb(outcome.model_dump())))
        if failure == 'timeout':
            return result('UNKNOWN', code='SCHEDULER_TIMEOUT', retryable=True)
        return outcome
    tool = 'book_appointment' if request['action'] == 'book' else 'update_appointment'
    return execute(db, call['id'], tool, change)[0]


def mutate(db, call, request):
    patient_id = request['patient_id']
    action = request['action']
    appointment_id = request['appointment_id']
    if action != 'book':
        old = db.execute('SELECT patient_id, status FROM appointments WHERE id = %s FOR UPDATE',
                         (appointment_id,)).fetchone()
        if not old or old['patient_id'] != patient_id:
            return result('FAILED', code='NOT_OWNER')
        if old['status'] != 'booked':
            return result('FAILED', code='INVALID_TRANSITION')
    if action != 'cancel':
        slot_id = request['slot_id']
        slot = db.execute('SELECT id FROM slots WHERE id = %s AND starts_at > now() FOR UPDATE',
                          (slot_id,)).fetchone()
        occupied = db.execute("SELECT id FROM appointments WHERE slot_id = %s AND status = 'booked'", (slot_id,)).fetchone()
        if not slot or occupied:
            return result('FAILED', code='SLOT_TAKEN', retryable=True)
    if action == 'book':
        appointment_id = identifier('apt')
        db.execute("INSERT INTO appointments VALUES (%s, %s, %s, 'booked')",
                   (appointment_id, patient_id, slot_id))
    elif action == 'reschedule':
        db.execute('UPDATE appointments SET slot_id = %s WHERE id = %s', (slot_id, appointment_id))
    else:
        db.execute("UPDATE appointments SET status = 'cancelled' WHERE id = %s", (appointment_id,))
    event(db, call['id'], 'appointment.mutated', action=action, appointment_ref=appointment_id)
    return result(data={'appointment_id': appointment_id, 'action': action})


def reconcile(db, call, key, request):
    def lookup(failure):
        if failure:
            return result('UNKNOWN', code='RECONCILIATION_UNAVAILABLE', retryable=True)
        row = db.execute('SELECT request, result FROM mutations WHERE key = %s', (key,)).fetchone()
        if not row:
            return result('UNKNOWN', code='NO_COMMITTED_RESULT', retryable=True)
        if row['request'] != request:
            return result('FAILED', code='IDEMPOTENCY_CONFLICT')
        return ToolResult.model_validate(row['result'])
    return execute(db, call['id'], 'get_appointment', lookup)[0]


def notify(db, call, appointment_id, key):
    def send(failure):
        if db.execute("SELECT 1 FROM escalations WHERE call_id = %s AND status <> 'RESOLVED'", (call['id'],)).fetchone():
            return result('FAILED', code='HANDOFF_OPEN')
        stored = db.execute('SELECT status FROM notifications WHERE id = %s', (key,)).fetchone()
        status = stored['status'] if stored else ('failed' if failure else 'sent')
        if not stored:
            db.execute('INSERT INTO notifications VALUES (%s, %s, %s)', (key, appointment_id, status))
            if status == 'sent':
                event(db, call['id'], 'notification.sent')
        return result(data={'status': status}) if status == 'sent' else result('FAILED', code='PROVIDER_UNAVAILABLE')
    return execute(db, call['id'], 'send_notification', send)[0]


def iso_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None
