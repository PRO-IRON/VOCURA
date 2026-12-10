import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Risk:
    level: str
    category: str


RULESET_VERSION = 'synthetic-2'
RULES = [
    ('E2', 'breathing', r"(can.?t|cannot|struggl\w* to|difficulty) br(?:ea|a)th|"
                         r"br(?:ea|a)th\w*.{0,18}(difficulty|difficult|problem)|"
                         r"saans.{0,32}(dikkat|takleef|nahi|mushkil)|"
                         r"(?:साँस|सांस).{0,32}(दिक्कत|तकलीफ|तकलीफ़|नहीं|मुश्किल)|"
                         r"(?:मुझे|मुझको)\s+सास\s+नहीं\s+आ\s*रही"),
    ('E2', 'chest_pain', r'chest pain|seene mei?n? dard|सीने में दर्द'),
    ('E2', 'bleeding', r'(severe|heavy|uncontrolled) bleeding|bleeding.{0,15}(a lot|won.?t stop)|bahut khoon|बहुत खून'),
    ('E2', 'unconscious', r'\b(unconscious|collapsed|not waking|passed out|behosh)\b|बेहोश'),
    ('E2', 'neurological', r'(face|facial) droop|sudden.{0,24}(weakness|numbness)|slurred speech|चेहरा टेढ़ा'),
    ('E2', 'immediate_safety', r'(kill|hurt|harm) myself|\b(suicidal|self.harm)\b|khud ko maar|आत्महत्या|खुद को मार'),
    ('E2', 'urgent_request', r'\b(emergency|urgent help)\b|इमरजेंसी|आपातकाल'),
    ('E1', 'clinical_question', r'what do i have|diagnos\w*|what should i do.{0,35}(pain|symptom)|treat my|which (medicine|tablet)|double my dose|can i take.{0,20}(medicine|dose|tablet)|which dose|kaun\w* (dawai|dava)|कौन.{0,12}दवा|रिपोर्ट का मतलब|what does.{0,32}report mean|interpret.{0,16}report'),
    ('E1', 'symptom_or_distress', r'\b(panicking|crying|discomfort)\b|is this serious|i feel (strange|unwell|dizzy)|mujhe ghabrahat|घबराहट'),
    ('E1', 'staff_requested', r'\b(human|request staff|speak to (a |the )?(staff|nurse|person)|talk to (a |the )?(person|human|nurse|staff))\b|staff se baat|इंसान से बात|स्टाफ से बात'),
]
COMPILED_RULES = [(level, category, re.compile(pattern, re.IGNORECASE))
                  for level, category, pattern in RULES]


def screen(text: str) -> Risk | None:
    for level, category, pattern in COMPILED_RULES:
        if pattern.search(text):
            return Risk(level, category)
    return None
