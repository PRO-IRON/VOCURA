from .db import connect, migrate


DEPARTMENTS = [
    ('general', 'General Medicine', 'सामान्य चिकित्सा'),
    ('eye', 'Ophthalmology', 'नेत्र विभाग'),
    ('skin', 'Dermatology', 'त्वचा विभाग'),
    ('ortho', 'Orthopaedics', 'हड्डी विभाग'),
    ('dental', 'Dentistry', 'दंत विभाग'),
    ('ent', 'ENT', 'कान नाक गला'),
]

# Team demo fixtures describe the fictional facility only.
KNOWLEDGE = [
    ('appointments', 'policy', 'cancellation', 'Appointment policy',
     'cancellation cancel policy appointment', 'Contact reception to cancel or change an appointment.',
     'अपॉइंटमेंट रद्द नीति बदलें', 'अपॉइंटमेंट रद्द करने या बदलने के लिए रिसेप्शन से संपर्क करें।'),
    ('eye-desk', 'department', 'eye_location', 'Eye department',
     'eye ophthalmology department location directions', 'The eye department is on the first floor.',
     'आँख आंख नेत्र विभाग कहाँ रास्ता दिशा', 'नेत्र विभाग पहली मंज़िल पर है।'),
    ('doctor-01', 'doctor', 'doctor_anand', 'Doctor profile',
     'anand profile specialty speaks languages', 'Dr Anand works in General Medicine and speaks Hindi and English.',
     'आनंद डॉक्टर भाषा बोलते', 'डॉक्टर आनंद सामान्य चिकित्सा विभाग में हैं और हिंदी व अंग्रेज़ी बोलते हैं।'),
    ('check-in', 'procedure', 'check_in', 'Check-in',
     'check in check-in arrival registration reception steps', 'Check in at reception and give your appointment reference.',
     'चेक इन पंजीकरण प्रक्रिया रिसेप्शन', 'रिसेप्शन पर चेक इन करें और अपना अपॉइंटमेंट नंबर दें।'),
    ('visit-documents', 'preparation', 'documents', 'Documents to bring',
     'bring documents preparation prepare paperwork', 'Bring identification and your appointment reference.',
     'दस्तावेज़ दस्तावेज कागज़ लाना तैयारी', 'अपना पहचान पत्र और अपॉइंटमेंट नंबर साथ लाएँ।'),
    ('visiting-hours', 'faq', 'visiting_hours', 'Visiting hours',
     'visiting hours visitors timing', 'The demo hospital visiting hours are 4 to 6 p.m.',
     'मिलने का समय मुलाकात', 'डेमो अस्पताल में मिलने का समय शाम चार से छह बजे तक है।'),
]


def seed():
    migrate()
    with connect() as db:
        for department in DEPARTMENTS:
            db.execute('INSERT INTO departments VALUES (%s, %s, %s) ON CONFLICT DO NOTHING', department)
        names = ['Anand', 'Mehta', 'Rao', 'Sen', 'Das', 'Roy', 'Iyer', 'Shah', 'Nair', 'Pal', 'Gill', 'Lal']
        for index, name in enumerate(names):
            db.execute('INSERT INTO doctors VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
                       (f'dr-{index + 1:02}', DEPARTMENTS[index // 2][0], f'Dr {name}'))
        db.execute('''
            INSERT INTO slots (id, doctor_id, starts_at)
            SELECT 'slot-' || d.id || '-' || day::date, d.id,
                   (day::date + time '10:00' + (right(d.id, 2)::int % 2) * interval '1 hour')
                       AT TIME ZONE 'Asia/Kolkata'
            FROM doctors d, generate_series((now() AT TIME ZONE 'Asia/Kolkata')::date + 1,
                                           (now() AT TIME ZONE 'Asia/Kolkata')::date + 14,
                                           interval '1 day') AS day
            WHERE d.department_id <> 'ent' ON CONFLICT DO NOTHING
        ''')
        for number in range(1, 21):
            name = 'Demo Asha' if number in (2, 3) else f'Demo Patient {number:02}'
            db.execute('INSERT INTO patients VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING',
                       (f'pat-demo-{number:02}', name, f'000000{number:04}', f'1990-01-{number:02}'))
        for number in range(1, 4):
            db.execute('INSERT INTO visits VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING',
                       (f'visit-{number}', f'pat-demo-{number:02}', f'Q-00{number}', number,
                        'paid' if number == 1 else 'pending', 'pending' if number != 2 else 'available'))
        for source, category, key, title, en_terms, en_answer, hi_terms, hi_answer in KNOWLEDGE:
            for lang, terms, answer in [('en', en_terms, en_answer), ('hi', hi_terms, hi_answer),
                                        ('hi-en', f'{hi_terms} {en_terms}', hi_answer)]:
                db.execute('''
                    INSERT INTO knowledge (source_id, version, lang, category, fact_key, title, owner,
                                           approval_status, effective_date, last_reviewed, terms, answer)
                    VALUES (%s, 1, %s, %s, %s, %s, 'Vocura synthetic fixture', 'approved',
                            '2026-01-01', '2026-01-01', %s, %s) ON CONFLICT DO NOTHING
                ''', (source, lang, category, key, title, terms, answer))
        for source, approval, answer in [('refund-draft', 'draft', 'Refunds are automatic.'),
                                         ('visitor-seating-a', 'approved', 'Visitor seating is in Hall A.'),
                                         ('visitor-seating-b', 'approved', 'Visitor seating is in Hall B.')]:
            policy = source == 'refund-draft'
            db.execute('''
                INSERT INTO knowledge (source_id, version, lang, category, fact_key, title, owner,
                                       approval_status, effective_date, last_reviewed, terms, answer)
                VALUES (%s, 1, 'en', %s, %s, %s, 'Vocura negative test fixture', %s,
                        '2026-01-01', '2026-01-01', %s, %s) ON CONFLICT DO NOTHING
            ''', (source, 'policy' if policy else 'faq', 'refund' if policy else 'visitor_seating', source,
                  approval, 'refund reimbursement' if policy else 'visitor seating', answer))


if __name__ == '__main__':
    seed()
