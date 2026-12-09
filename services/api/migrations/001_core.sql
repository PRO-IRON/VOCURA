CREATE TABLE patients (
    id text PRIMARY KEY,
    name text NOT NULL,
    phone text NOT NULL,
    birth_date date NOT NULL,
    UNIQUE (phone, birth_date)
);

CREATE TABLE journeys (
    id text PRIMARY KEY,
    patient_id text NOT NULL UNIQUE REFERENCES patients(id),
    resume_point jsonb NOT NULL,
    version bigint NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE calls (
    id text PRIMARY KEY,
    session_hash text NOT NULL,
    language text NOT NULL CHECK (language IN ('en', 'hi', 'hi-en')),
    state text NOT NULL,
    intent text,
    patient_id text REFERENCES patients(id),
    journey_id text REFERENCES journeys(id),
    journey_version bigint,
    verification text NOT NULL DEFAULT 'unknown',
    context jsonb NOT NULL DEFAULT '{}',
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz
);

CREATE TABLE turns (
    call_id text NOT NULL REFERENCES calls(id),
    turn_id text NOT NULL,
    input_hash text NOT NULL,
    result jsonb NOT NULL,
    PRIMARY KEY (call_id, turn_id)
);

CREATE TABLE departments (id text PRIMARY KEY, name text NOT NULL, name_hi text NOT NULL);

CREATE TABLE doctors (
    id text PRIMARY KEY,
    department_id text NOT NULL REFERENCES departments(id),
    name text NOT NULL
);

CREATE TABLE slots (
    id text PRIMARY KEY,
    doctor_id text NOT NULL REFERENCES doctors(id),
    starts_at timestamptz NOT NULL,
    UNIQUE (doctor_id, starts_at)
);

CREATE TABLE appointments (
    id text PRIMARY KEY,
    patient_id text NOT NULL REFERENCES patients(id),
    slot_id text NOT NULL REFERENCES slots(id),
    status text NOT NULL CHECK (status IN ('booked', 'cancelled'))
);
CREATE UNIQUE INDEX one_active_appointment_per_slot ON appointments(slot_id) WHERE status = 'booked';

CREATE TABLE mutations (
    key text PRIMARY KEY,
    request jsonb NOT NULL,
    result jsonb NOT NULL
);

CREATE TABLE notifications (
    id text PRIMARY KEY,
    appointment_id text NOT NULL REFERENCES appointments(id),
    status text NOT NULL CHECK (status IN ('sent', 'failed'))
);

CREATE TABLE visits (
    id text PRIMARY KEY,
    patient_id text NOT NULL REFERENCES patients(id),
    queue_token text NOT NULL UNIQUE,
    queue_position integer CHECK (queue_position >= 0),
    bill_status text NOT NULL,
    report_status text NOT NULL
);

CREATE TABLE followups (
    id text PRIMARY KEY,
    patient_id text NOT NULL REFERENCES patients(id),
    call_id text NOT NULL REFERENCES calls(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE escalations (
    id text PRIMARY KEY,
    call_id text NOT NULL UNIQUE REFERENCES calls(id),
    level text NOT NULL CHECK (level IN ('E1', 'E2')),
    status text NOT NULL CHECK (status IN ('REQUESTED','QUEUED','ACKNOWLEDGED','CONNECTED','FALLBACK_OPEN','RESOLVED')),
    category text NOT NULL,
    reason text NOT NULL,
    exact_phrase text,
    paused_intent text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE events (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type text NOT NULL,
    ts timestamptz NOT NULL DEFAULT clock_timestamp(),
    call_id text NOT NULL REFERENCES calls(id),
    data jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX events_by_call ON events(call_id, seq);

CREATE TABLE staff_sessions (
    token_hash text PRIMARY KEY,
    role text NOT NULL CHECK (role IN ('front_desk', 'nurse', 'supervisor')),
    expires_at timestamptz NOT NULL
);

CREATE TABLE fixture_faults (call_id text NOT NULL REFERENCES calls(id), tool text NOT NULL, fault text NOT NULL,
    PRIMARY KEY (call_id, tool));

CREATE TABLE knowledge (
    source_id text NOT NULL,
    version integer NOT NULL,
    lang text NOT NULL CHECK (lang IN ('en', 'hi', 'hi-en')),
    category text NOT NULL,
    fact_key text NOT NULL,
    title text NOT NULL,
    owner text NOT NULL,
    approval_status text NOT NULL,
    effective_date date NOT NULL,
    expiry_date date,
    last_reviewed date NOT NULL,
    terms text NOT NULL,
    answer text NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, terms)) STORED,
    PRIMARY KEY (source_id, version, lang)
);
CREATE INDEX knowledge_search ON knowledge USING GIN(search_vector);
