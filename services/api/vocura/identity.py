import os
import re

from psycopg.types.json import Jsonb

from .contracts import State
from .db import event, identifier
from .handoff import transition
from .scheduling import iso_date
from .tools import execute, result


PHONE = re.compile(r'(?<!\d)(000000\d{4})(?!\d)')
DOB = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')
YES = re.compile(r'^(yes|yes please|confirm|i confirm|हाँ|हां|जी हाँ|haan|han)[.!।]?$')
NO = re.compile(r'^(no|no thanks|नहीं|नही|nahi)[.!।]?$')


def local(call, en, hi):
    return en if call['language'] == 'en' else hi


def attach(db, call, patient_id, verification):
    db.execute('INSERT INTO journeys (id, patient_id, resume_point) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
               (identifier('jrn'), patient_id, Jsonb({})))
    journey = db.execute('SELECT id, version, resume_point FROM journeys WHERE patient_id = %s', (patient_id,)).fetchone()
    call.update(patient_id=patient_id, journey_id=journey['id'], journey_version=journey['version'],
                verification=verification)
    return journey['resume_point']


def registration(db, call, text):
    fields = call['context'].setdefault('registration', {})
    lowered = text.casefold()
    if call['context'].get('registration_read_back') and YES.fullmatch(lowered):
        def create(failure):
            if failure:
                return result('FAILED', code='PATIENT_SERVICE_UNAVAILABLE', retryable=True)
            patient_id = identifier('pat')
            created = db.execute('''INSERT INTO patients VALUES (%s, %s, %s, %s)
                                   ON CONFLICT (phone, birth_date) DO NOTHING RETURNING id''',
                                 (patient_id, fields['name'], fields['phone'], fields['dob'])).fetchone()
            return (result(data={'patient_id': patient_id}) if created else
                    result('FAILED', code='DUPLICATE_CANDIDATE'))
        outcome, _ = execute(db, call['id'], 'register_patient', create)
        if outcome.status == 'SUCCEEDED':
            attach(db, call, outcome.data['patient_id'], 'registered_here')
            call['context'].pop('registration', None)
            call['context'].pop('registration_read_back', None)
            transition(db, call, State.INTAKE)
            return local(call, 'Registration saved. Which department would you like to book?',
                         'पंजीकरण दर्ज हो गया है। आप किस विभाग का अपॉइंटमेंट चाहते हैं?')
        return local(call, 'I couldn’t complete registration. You can ask staff for help.',
                     'पंजीकरण पूरा नहीं हुआ। आप स्टाफ से मदद माँग सकते हैं।')
    if call['context'].get('registration_read_back') and NO.fullmatch(lowered):
        fields.clear()
        call['context'].pop('registration_read_back', None)
    name = re.search(r'^(?:(?:my )?name(?: is|:)?\s+|नाम\s*[:：]?\s*)(.+)$', text, re.IGNORECASE)
    if name and 2 <= len(name[1]) <= 70 and all(char.isalpha() or char in " .'-" for char in name[1]):
        fields['name'] = name[1]
    if phone := PHONE.search(text):
        fields['phone'] = phone[1]
    if (dob := DOB.search(text)) and iso_date(dob[1]):
        fields['dob'] = dob[1]
    for key, prompt, hindi in [
        ('name', 'What is your synthetic patient name? Say “name” before it.', 'अपना डेमो नाम बताएँ। पहले “नाम” कहें।'),
        ('phone', 'What is your 10-digit synthetic phone number?', 'अपना 10 अंकों वाला डेमो फ़ोन नंबर बताएँ।'),
        ('dob', 'What is your synthetic date of birth? Use YYYY-MM-DD.', 'अपनी डेमो जन्मतिथि YYYY-MM-DD में बताएँ।'),
    ]:
        if key not in fields:
            return local(call, prompt, hindi)
    call['context']['registration_read_back'] = True
    return local(call, f"I heard {fields['name']}, phone {' '.join(fields['phone'])}, born {fields['dob']}. Is that correct?",
                 f"नाम {fields['name']}, फ़ोन {' '.join(fields['phone'])}, जन्मतिथि {fields['dob']}। क्या यह सही है?")


def verify(db, call, text):
    if os.getenv('VOCURA_FIXTURE_SELF_VERIFICATION') != '1':
        event(db, call['id'], 'security.verification_restricted')
        return None, local(call, 'Staff verification is required to access an existing record.',
                           'पुराने रिकॉर्ड के लिए स्टाफ से सत्यापन आवश्यक है।')
    fields = call['context'].setdefault('verification_input', {})
    if phone := PHONE.search(text):
        fields['phone'] = phone[1]
    if (dob := DOB.search(text)) and iso_date(dob[1]):
        fields['dob'] = dob[1]
    if 'phone' not in fields:
        if match := re.fullmatch(r'(?:my name is|name|नाम)\s+(.{2,70})', text, re.IGNORECASE):
            matches, _ = execute(db, call['id'], 'search_patient', lambda failure:
                                 result('FAILED', code='PATIENT_SERVICE_UNAVAILABLE') if failure else result(data={'matches':
                                 db.execute('SELECT id FROM patients WHERE lower(name) = lower(%s) LIMIT 2',
                                            (match[1],)).fetchall()}))
            if len(matches.data.get('matches', [])) > 1:
                event(db, call['id'], 'security.identity_ambiguous')
        return None, local(call, 'Please give your 10-digit synthetic phone number.', 'अपना 10 अंकों वाला डेमो फ़ोन नंबर बताएँ।')
    transition(db, call, State.IDENTITY_VERIFICATION)
    if 'dob' not in fields:
        return None, local(call, 'Please give your synthetic birth date in YYYY-MM-DD format.', 'डेमो जन्मतिथि YYYY-MM-DD में बताएँ।')

    def lookup(failure):
        if failure:
            return result('FAILED', code='PATIENT_SERVICE_UNAVAILABLE', retryable=True)
        matches = db.execute('SELECT id FROM patients WHERE phone = %s LIMIT 3', (fields['phone'],)).fetchall()
        return result(data={'count': len(matches)})

    def verify_record(failure):
        if failure:
            return result('FAILED', code='PATIENT_SERVICE_UNAVAILABLE', retryable=True)
        row = db.execute('SELECT id FROM patients WHERE phone = %s AND birth_date = %s',
                         (fields['phone'], fields['dob'])).fetchone()
        return result(data={'id': row['id']}) if row else result('FAILED', code='VERIFICATION_FAILED')

    search, _ = execute(db, call['id'], 'search_patient', lookup)
    outcome, _ = execute(db, call['id'], 'verify_patient', verify_record) if search.status == 'SUCCEEDED' else (search, None)
    call['context'].pop('verification_input', None)
    if outcome.status != 'SUCCEEDED':
        call['verification'] = 'failed'
        event(db, call['id'], 'security.verification_failed')
        return None, local(call, 'I couldn’t verify the record. Please try again or ask staff.',
                           'रिकॉर्ड का सत्यापन नहीं हो सका। फिर कोशिश करें या स्टाफ से मदद माँगें।')
    return attach(db, call, outcome.data['id'], 'verified'), None
