from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Language = Literal['en', 'hi', 'hi-en']
Mode = Literal['fixture', 'live']


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class State(StrEnum):
    CALL_RECEIVED = 'S00'
    DISCLOSURE = 'S01'
    INTENT = 'S02'
    URGENCY = 'S03'
    IDENTITY_LOOKUP = 'S04'
    IDENTITY_VERIFICATION = 'S05'
    REGISTRATION = 'S06'
    INTAKE = 'S07'
    DEPARTMENT = 'S08'
    SLOTS = 'S09'
    CONFIRMATION = 'S10'
    PREPARATION = 'S11'
    ARRIVAL = 'S12'
    QUEUE = 'S13'
    BILL_OR_REPORT = 'S14'
    FOLLOWUP = 'S15'
    HANDOFF_PENDING = 'S16'
    HANDOFF_ACKNOWLEDGED = 'S17'
    RECOVERY = 'S18'
    CLOSED = 'S19'
    HANDOFF_FALLBACK = 'S20'


class Handoff(StrEnum):
    REQUESTED = 'REQUESTED'
    QUEUED = 'QUEUED'
    ACKNOWLEDGED = 'ACKNOWLEDGED'
    CONNECTED = 'CONNECTED'
    FALLBACK_OPEN = 'FALLBACK_OPEN'
    RESOLVED = 'RESOLVED'


class CallStart(Input):
    language: Language = 'en'


class TurnInput(Input):
    call_id: str = Field(min_length=1, max_length=96)
    turn_id: str = Field(min_length=1, max_length=96)
    text: str = Field(max_length=2000)
    language: Language
    confidence: float = Field(ge=0, le=1)
    final: bool
    source: Literal['voice', 'fixture', 'typed']


class Utterance(BaseModel):
    text: str
    lang: Language


class TurnResult(BaseModel):
    media_attempt: str | None = None
    check_in: bool = False
    utterances: list[Utterance]
    state: State
    interruption: bool = False
    handoff_status: Handoff | None = None


class ToolResult(BaseModel):
    status: Literal['SUCCEEDED', 'FAILED', 'PENDING', 'UNKNOWN']
    request_id: str
    data: dict = Field(default_factory=dict)
    error: dict | None = None


class StaffLogin(Input):
    token: str = Field(min_length=1, max_length=512)
