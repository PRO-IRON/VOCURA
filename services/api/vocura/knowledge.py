import re

from .db import event
from .identity import local


CATEGORIES = [
    ('preparation', r'\b(bring|documents|prepar\w*|fasting|fast before)\b|दस्तावेज|कागज़|तैयारी|खाली पेट'),
    ('faq', r'visiting|visitor|मिलने का समय|मुलाकात'),
    ('policy', r'\b(policy|cancellation)\b|नीति'),
    ('doctor', r'profile|languages? (does|spoken)|speak|बोलते'),
    ('department', r'directions|where is|location|कहाँ|कहां|रास्ता|मंज़िल'),
    ('procedure', r'check.in|registration process|चेक इन|पंजीकरण प्रक्रिया'),
]
GENERIC_TERMS = ['policy', 'procedure', 'department', 'location', 'directions', 'doctor', 'profile',
                 'appointment', 'faq', 'steps', 'hours', 'where', 'when', 'विभाग', 'प्रक्रिया', 'नीति', 'कहाँ', 'रास्ता']


def category_for(text):
    return next((key for key, pattern in CATEGORIES if re.search(pattern, text, re.IGNORECASE)), None)


def respond(db, call, query, category):
    fallback = local(call, 'I couldn’t find an approved answer. You can ask staff for help.',
                     'मुझे स्वीकृत जवाब नहीं मिला। आप स्टाफ से मदद माँग सकते हैं।')
    rows = db.execute('''
        WITH query_terms AS (
            SELECT to_tsquery('simple', string_agg(quote_literal(term), ' | ')) AS query
            FROM unnest(tsvector_to_array(to_tsvector('simple', %(query)s))) AS term
            WHERE term <> ALL(%(generic)s)
        ), current_sources AS (
            SELECT DISTINCT ON (source_id) source_id, version, fact_key, answer, search_vector
            FROM knowledge
            WHERE approval_status = 'approved' AND lang = %(lang)s AND category = %(category)s
              AND effective_date <= current_date AND (expiry_date IS NULL OR expiry_date >= current_date)
            ORDER BY source_id, version DESC
        )
        SELECT source_id, version, fact_key, answer FROM current_sources, query_terms
        WHERE search_vector @@ query_terms.query
        ORDER BY source_id
    ''', {'lang': call['language'], 'category': category, 'query': query, 'generic': GENERIC_TERMS}).fetchall()
    if not rows or re.search(r'fasting|fast before|खाली पेट', query, re.IGNORECASE):
        event(db, call['id'], 'knowledge.abstained', category=category)
        return fallback
    facts = {(row['fact_key'], row['answer']) for row in rows}
    if len(facts) != 1:
        event(db, call['id'], 'knowledge.conflict', category=category)
        return fallback
    source = rows[0]
    event(db, call['id'], 'knowledge.answered', category=category, source_id=source['source_id'], version=source['version'])
    return source['answer']
