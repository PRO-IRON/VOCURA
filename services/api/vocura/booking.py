import re
from datetime import datetime, timedelta

from . import scheduling
from .contracts import State
from .db import identifier
from .handoff import transition
from .identity import NO, YES, local
from .tools import execute, result


SLOT_NUMBER = re.compile(r'^(?:(?:slot|option|स्लॉट|विकल्प)\s+)?([1-3])[.!।]?$')
DEPARTMENT_ALIASES = {'general': 'general medicine|general|सामान्य', 'eye': 'eye|ophthalmology|नेत्र|आँख|आंख',
                      'skin': 'dermatology|skin|त्वचा', 'ortho': 'ortho|orthopaedics|orthopedics|हड्डी',
                      'dental': 'dental|dentistry|दंत|दाँत', 'ent': r'\bent\b|कान नाक गला'}


def appointment_label(call, slot):
    when = datetime.fromisoformat(slot['starts_at'])
    return local(call, f"{slot['doctor']} on {when:%d %B %Y} at {when:%H:%M} IST",
                 f"{slot['doctor']}, {when:%d-%m-%Y} को {when:%H:%M} बजे भारतीय समय")


def select_options(db, call, text):
    transition(db, call, State.DEPARTMENT)
    context = call['context']
    department = next((key for key, pattern in DEPARTMENT_ALIASES.items() if re.search(pattern, text)), None)
    doctor = None
    if match := re.search(r'\b(?:dr\.?|doctor)\s+(\w+)', text):
        doctors, _ = execute(db, call['id'], 'list_doctors', lambda failure:
                             result('FAILED', code='DIRECTORY_UNAVAILABLE') if failure else result(data={'doctors':
                             db.execute('SELECT id, department_id FROM doctors WHERE lower(name) = %s',
                                        (f'dr {match[1]}',)).fetchall()}))
        if doctors.status != 'SUCCEEDED' or not doctors.data['doctors']:
            return local(call, 'I couldn’t confirm that doctor. Please repeat the name or choose a department.',
                         'उस डॉक्टर की पुष्टि नहीं हुई। नाम दोहराएँ या विभाग चुनें।')
        doctor = doctors.data['doctors'][0]
        department = doctor['department_id']
    if department:
        context.pop('date', None)
        context.update(department=department, doctor=doctor['id'] if doctor else None)
    if 'department' not in context:
        catalog, _ = execute(db, call['id'], 'list_departments', lambda failure:
                             result('FAILED', code='DIRECTORY_UNAVAILABLE') if failure else result(data={'departments':
                             db.execute('SELECT name, name_hi FROM departments ORDER BY name').fetchall()}))
        if catalog.status != 'SUCCEEDED':
            return local(call, 'The department directory is unavailable. You can ask staff for help.',
                         'विभाग सूची उपलब्ध नहीं है। स्टाफ से मदद माँगें।')
        labels = ', '.join(local(call, row['name'], row['name_hi']) for row in catalog.data['departments'])
        return local(call, f'Which department do you prefer? {labels}.', f'आप कौन सा विभाग चाहते हैं? {labels}।')
    if day := re.search(r'\b\d{4}-\d{2}-\d{2}\b', text):
        if not (selected_date := scheduling.iso_date(day[0])):
            return local(call, 'Please give a valid date in YYYY-MM-DD format.', 'सही तारीख YYYY-MM-DD में बताएँ।')
        context['date'] = selected_date
    elif 'friday' in text:
        today = datetime.now(scheduling.KOLKATA).date()
        days = 11 - today.weekday() if 'next friday' in text else (4 - today.weekday()) % 7 or 7
        context['date'] = (today + timedelta(days=days)).isoformat()
    transition(db, call, State.SLOTS)
    outcome = scheduling.search_slots(db, call['id'], context['department'], context.get('doctor'), context.get('date'))
    context['options'] = outcome.data.get('slots', [])
    if outcome.status != 'SUCCEEDED':
        if outcome.error['code'] == 'NO_SLOTS':
            return local(call, 'There are no open slots. You can give another date or ask staff.',
                         'कोई समय खाली नहीं है। दूसरी तारीख बताएँ या स्टाफ से मदद माँगें।')
        return local(call, 'I couldn’t check slots. Try again or ask staff.', 'खाली समय नहीं देख सका। फिर कोशिश करें या स्टाफ से पूछें।')
    slots = '; '.join(f'{index}. {appointment_label(call, slot)}' for index, slot in enumerate(context['options'], 1))
    return local(call, f'Available slots are {slots}. Say the option number.', f'ये समय खाली हैं: {slots}। विकल्प संख्या बताएँ।')


def choose_slot(db, call, choice):
    ctx = call['context']
    options = ctx.get('options', [])
    if choice > len(options):
        return local(call, 'Please choose a listed option.', 'सूची से विकल्प चुनें।')
    slot = options[choice - 1]
    ctx['selected_slot'] = slot['id']
    ctx['mutation_key'] = identifier('idem')
    transition(db, call, State.CONFIRMATION)
    label = appointment_label(call, slot)
    return local(call, f'You chose {label}. Say yes to confirm.', f'आपने {label} चुना है। पुष्टि के लिए हाँ कहें।')


def finish(db, call, outcome):
    ctx = call['context']
    if outcome.status in ('PENDING', 'UNKNOWN'):
        transition(db, call, State.RECOVERY)
        return local(call, 'The result is pending. Ask me to check its status.', 'नतीजा लंबित है। फिर से स्थिति पूछ सकते हैं।')
    ctx.pop('pending_mutation', None)
    if outcome.status != 'SUCCEEDED':
        if outcome.error['code'] == 'SLOT_TAKEN':
            return local(call, 'That slot is no longer available. ', 'वह समय अब खाली नहीं है। ') + select_options(db, call, '')
        transition(db, call, State.INTENT)
        return local(call, 'The appointment change could not be completed. You can ask staff.',
                     'अपॉइंटमेंट नहीं बदल सका। आप स्टाफ से मदद माँग सकते हैं।')
    action = outcome.data['action']
    appointment_id = outcome.data['appointment_id']
    notification = scheduling.notify(db, call, appointment_id, ctx['mutation_key'])
    transition(db, call, State.PREPARATION)
    words = {'book': ('booked', 'बुक'), 'reschedule': ('rescheduled', 'बदल'), 'cancel': ('cancelled', 'रद्द')}[action]
    status = local(call, f'Appointment {words[0]}. Reference {appointment_id}.',
                   f'अपॉइंटमेंट {words[1]} दिया गया है। नंबर {appointment_id}।')
    delivery = (local(call, ' The demo notification was recorded as sent.', ' डेमो सूचना भेजी गई है।')
                if notification.status == 'SUCCEEDED' else
                local(call, ' The confirmation message could not be sent.', ' पुष्टि संदेश नहीं भेजा जा सका।'))
    return status + delivery


def advance(db, call, text):
    ctx = call['context']
    if call['state'] == State.RECOVERY and ctx.get('pending_mutation'):
        return finish(db, call, scheduling.reconcile(db, call, ctx['mutation_key'], ctx['pending_mutation']))
    if call['state'] in (State.SLOTS, State.CONFIRMATION) and (choice := SLOT_NUMBER.fullmatch(text)):
        return choose_slot(db, call, int(choice[1]))
    if call['state'] == State.CONFIRMATION and YES.fullmatch(text):
        action = {'BOOK': 'book', 'RESCHEDULE': 'reschedule', 'CANCEL': 'cancel'}[call['intent']]
        request = {'patient_id': call['patient_id'], 'action': action, 'slot_id': ctx.get('selected_slot'),
                   'appointment_id': ctx.get('appointment_id')}
        ctx['pending_mutation'] = request
        return finish(db, call, scheduling.change_appointment(db, call, ctx['mutation_key'], request))
    if call['state'] == State.CONFIRMATION and NO.fullmatch(text):
        ctx.pop('selected_slot', None)
        ctx.pop('mutation_key', None)
        if call['intent'] == 'CANCEL':
            transition(db, call, State.INTENT)
            return local(call, 'The appointment remains booked.', 'अपॉइंटमेंट अभी भी बुक है।')
        return select_options(db, call, '')
    if call['state'] == State.CONFIRMATION:
        return local(call, 'Please confirm with yes, decline, or give a listed option.',
                     'हाँ कहकर पुष्टि करें, मना करें, या सूची से विकल्प चुनें।')
    return select_options(db, call, text)
