# Vocura technical requirements

**Canonical technical requirements · drafted 7 December 2026, updated 8 December 2026.** The stack below follows `CODERED.pptx` slides 3 and 5. The chosen releases, provider credentials and measured performance are pending. The [integration contract](../INTEGRATION.md) carries the browser and staff surfaces. State, tool, handoff, knowledge and event inventories are [imported below](#imported-inventories). Acceptance cases live in the [evaluation index](../EVALUATION.md).

## Pitch baseline

| Layer | Proposed choice and responsibility |
|---|---|
| Caller and staff frontend | React, TypeScript and Vite for browser voice, captions and staff console. |
| Transport and voice worker | LiveKit WebRTC and Python LiveKit Agents for room audio, interruption handling and turn delivery. |
| Speech | Sarvam Saaras streaming ASR and Sarvam Bulbul streaming TTS behind provider adapters. Pin the compatible plugin and model options after a live test. |
| Intent and language | Qwen 3.5 via local Ollama, beginning with the `qwen3.5:4b` candidate at `http://localhost:11434/v1` on its host. Qwen proposes intent, entities, tool arguments and drafts. |
| Deterministic backend | Python and FastAPI for state machine, verification, permissions, action validation, safety routing and documented mock REST APIs. |
| Persistence and retrieval | PostgreSQL for patient journeys, appointments and audits, plus full-text retrieval over approved, versioned demo knowledge. |
| Staff updates and dev environment | Authenticated SSE with replay. Local Docker Compose for repeatable setup, with an explicitly reachable Ollama runtime. |

## Turn and escalation flow

```mermaid
flowchart LR
    Caller[Browser microphone] --> Room[LiveKit WebRTC]
    Room --> Speech[VAD and Saaras ASR]
    Speech --> Safety[Deterministic turn screening]
    Safety -->|Routine| Proposal[Qwen action proposal]
    Proposal --> Policy[State, identity and action validation]
    Policy --> Tools[Mock tools and approved knowledge]
    Tools --> Reply[Validated response and Bulbul TTS]
    Reply --> Room
    Safety -->|Escalate| Handoff[Staff queue and acknowledgement]
    Handoff -->|Failure or timeout| Fallback[Fallback and supervisor alert]
    Handoff -->|Staff accepts| Transport[Separate connection confirmation]
    Policy --> Store[(PostgreSQL state and audit)]
    Handoff --> Store
    Store --> Staff[Authorized staff console via SSE]
```

1. Final transcripts enter one turn handler shared by voice and fixtures. Deduplicate by call and turn. An urgent partial may cancel playback early. Confirm only allowed final actions.
2. Run deterministic multilingual screening before routine LLM or tool work. A semantic backstop may raise routing urgency. It cannot override a hard escalation or independently change identity, state or hospital records.
3. Keep the call ID separate from the persistent journey through S00–S20. Reverify in a fresh session before attaching saved context. Gate every protected read and mutation on identity, role, state and intent, with explicit confirmation for scheduling changes.
4. Bind an idempotency key to the normalized mutation. Commit slot occupancy, appointment change and associated audit/outbox records transactionally. A conflicting booking returns `SLOT_TAKEN`. Reconcile `UNKNOWN` with the stored request and original key. Keep the old appointment when rescheduling fails.
5. Validate tool results and retrieval evidence before speaking. Render live status from authoritative data. Cancel stale audio on barge-in or escalation, reconcile in-flight writes, and keep their results in the audit.
6. Record `REQUESTED`, `QUEUED`, `ACKNOWLEDGED`, `CONNECTED`, `FALLBACK_OPEN` and `RESOLVED` as distinct handoff outcomes. Keep fallback open for later staff action. Preserve the failed attempt in the audit.
7. Give staff a masked snapshot and authorized SSE replay from its cursor. Publish in resumable order, deduplicate by sequence and refresh after cursor expiry. Derive role from the authenticated session. Restrict verbatim excerpts to authorized detail views. Use synthetic data and keep raw call audio out of persistence.

## Benchmarks before pinning the release

| Validation | Evidence to capture |
|---|---|
| Voice and language | Installed adapter and model versions, partial/final transcript behavior, correct critical entities in EN/HI/Hinglish, cancellation and first-audio timing. |
| Model and host | Ollama address as reached from the API, schema-valid Qwen proposals, warm/cold latency, memory headroom and behavior on malformed or timed-out output. |
| Safety and correctness | Language fixtures, hard-rule precedence, verified resume, timeout reconciliation, no duplicate commit and correct fallback. |
| Measurement | Report sample count, P50/P95 and environment. Track urgency detection to handoff initiation separately from queue delivery and staff acceptance. |

The deck’s host sizing is a planning estimate. The team’s voice and escalation targets are provisional and listed under [provisional latency targets](#provisional-latency-targets). Configuration references and documentation discrepancies are recorded in the [review notes](README.md).

## Imported inventories

The sections below are imported from the detailed TRD v0.2 (7 December 2026), `RESOURCES/TRD_Autonomous_Hospital_Receptionist.md`, a local archive file outside this repository. Text is verbatim unless marked **Clarified 8 Dec**. These copies are canonical for implementation. The [integration contract](../INTEGRATION.md) remains canonical for browser and staff HTTP/SSE surfaces, and the [evaluation index](../EVALUATION.md) for acceptance cases.

### State inventory

State IDs are shared by product, code and tests. Do not renumber them.

| ID | State | Entry | Exit |
|---|---|---|---|
| S00 | `CALL_RECEIVED` | Transport connected | Session + journey resolved |
| S01 | `DISCLOSURE_AND_CONSENT` | Always | Disclosure played; consent captured if recording enabled |
| S02 | `INTENT_CLASSIFICATION` | After disclosure or task completion | Intent with confidence ≥ threshold, or clarification |
| S03 | `URGENCY_CHECK` | **Concurrent guard on every turn** (modelled as a guard, logged as state on trigger) | E0 → continue; E1/E2 → S16 |
| S04 | `IDENTITY_LOOKUP` | Task needs identity | 0 / 1 / many matches |
| S05 | `IDENTITY_VERIFICATION` | 1 candidate | verified / failed / staff_required |
| S06 | `NEW_PATIENT_REGISTRATION` | Caller is new | Record created (after duplicate check + read-back) |
| S07 | `PREVISIT_INTAKE` | Booking intent | Required intake fields resolved |
| S08 | `DEPARTMENT_OR_DOCTOR_SELECTION` | Intake done | Department/doctor chosen by caller preference |
| S09 | `SLOT_SEARCH` | Selection made | Slots returned / none |
| S10 | `BOOKING_CONFIRMATION` | Caller picked slot | Explicit yes → mutation → SUCCEEDED/FAILED/UNKNOWN |
| S11 | `PREPARATION_AND_NOTIFICATION` | Booking succeeded | Prep delivered (or abstain), notification status known |
| S12 | `ARRIVAL_AND_CHECKIN` | Directions/arrival intent | Done |
| S13 | `QUEUE_STATUS` | Queue intent | Done |
| S14 | `BILL_OR_REPORT_STATUS` | Bill/report intent | Done |
| S15 | `POST_VISIT_FOLLOWUP` | Inbound request or outbound follow-up job | Follow-up task captured/delivered |
| S16 | `HUMAN_HANDOFF_PENDING` | Safety trigger or human request | ACK → S17; failure/timeout → S20 |
| S17 | `HUMAN_HANDOFF_COMPLETE` | Staff acknowledged the request | A separate transport signal confirms connection; the call may also close |
| S18 | `RECOVERY_OR_RETRY` | Transient tool/audio failure | Reconciled → previous state; else handoff offer |
| S19 | `CALL_CLOSED` | End | — |
| S20 | `ESCALATION_FALLBACK` (added) | Transfer failed / unacknowledged | Fallback delivered; escalation stays open and may later be acknowledged |

**Clarified 8 Dec.** S17 keeps its ID and name for compatibility, but it means *authorized staff accepted the handoff* (`ACKNOWLEDGED`). It does not mean a voice connection exists. `CONNECTED` is recorded separately on transport-backed evidence; see [handoff status](../INTEGRATION.md#handoff-status-and-takeover).

Transition rules (enforced in code):

- `* → S16` on E1/E2 or human request. Allowed from every state, including S10 mid-mutation (mutation result reconciled in background, not spoken until after handoff).
- `S16 → S20` after `max_attempts` (default 2) × `ack_timeout` (default 30 s) [PROVISIONAL] or transfer error. Never `S16 → previous task`.
- `S10` mutation guard: `identity_status == verified OR (new patient created this call)` AND `explicit_confirmation == true` AND `slot_hold valid`.
- Retry in `S18`: mutations only via `GET /appointments?idempotency_key=` reconciliation before resubmit.
- Ambiguous identity (`many`) → ask one additional approved identifier → still many → `identity_status = staff_required`.
- Topic switch: push current task onto `task_stack`; handle new intent; on completion ask "Shall we continue with your booking?"; urgent topic bypasses stack → S16.
- Call drop: persist `resume_point = {state, pending_action, task_stack}`; resume only after re-verification on the next call.

Journey state record:

```json
{
  "call_id": "call_...", "journey_id": "jrn_...", "patient_id": null,
  "channel": "webrtc", "language": "hi-IN",
  "caller_relationship": "self | proxy | unknown",
  "intent": "BOOK_APPOINTMENT", "intent_confidence": 0.91,
  "urgency_level": "E0", "urgency_reason": null,
  "identity_status": "unknown | candidate | verified | failed | staff_required",
  "journey_state": "S09", "previous_state": "S08",
  "pending_action": "SELECT_SLOT", "task_stack": ["BILL_STATUS"],
  "missing_fields": ["phone"],
  "intake": {"reason_for_visit": {"value": "...caller words...", "source": "asr", "confidence": 0.88, "confirmed": true}},
  "appointment": {"appointment_id": null, "slot_id": "slot_...", "status": null, "idempotency_key": "idem_..."},
  "notification_status": null,
  "escalation": {"escalation_id": null, "destination": null, "trigger": null, "transfer_status": null, "ack_by": null},
  "resume_point": null, "audit_refs": []
}
```

### Safety precedence

| Layer | Mechanism | Can raise | Can lower |
|---|---|---|---|
| L1 Deterministic rules | Versioned YAML phrase/regex lists per language + category; fuzzy match (edit distance ≤1 on tokens ≥5 chars) | → E1/E2 | **Never** |
| L2 Semantic classifier | LLM/small classifier returning `{level, category, evidence}` | → E1/E2 | Never below L1 |
| L3 Policy | `final_level = max(L1, L2, explicit_request_level)`; L2 timeout (>800 ms [PROVISIONAL]) on a turn with any `risk_hint` → treat as E1 | — | — |
| L4 Human | Nurse/staff own assessment | — | Only staff may close |

Direct requests for diagnosis, treatment or medication advice are refused even without a red-flag term. The post-generation boundary filter and the E1 `clinical_question` rule category handle them, and the caller is offered the configured clinical-staff route. Acceptance cases are S-CLIN-01–S-CLIN-03 in the [evaluation index](../EVALUATION.md#3-proposed-acceptance-cases).

### Escalation sequence

1. `safety.triggered` (rule ID, version, matched text, turn_id).
2. Cancel TTS and pending non-mutating tool calls; state → S16.
3. Initiate `POST /escalations` within 1.0 s of the routing decision [PROVISIONAL]. Play `[HOSPITAL_APPROVED_URGENT_WORDING]` concurrently, in a short template for the caller’s language.
4. Confirm queue delivery only once it is recorded. After a staff ack, enter S17 and state that a staff member accepted the request. Report a live connection only on a successful transport event.
5. On transfer failure or timeout, enter S20 and apply `[HOSPITAL_APPROVED_FALLBACK_MESSAGE]` with the configured contact where available, alert the supervisor, and retain `FALLBACK_OPEN`. A later staff ack preserves the failed attempt in the timeline.

### Handoff payload

```json
{"escalation_id": "esc_...", "level": "E2", "category": "breathing",
 "reason": "Rule breathing/hi_latn matched", "exact_phrase": "mujhe saans lene mein dikkat ho rahi hai",
 "summary": "Caller was rescheduling a GM appointment; reported breathing difficulty.",
 "identity_status": "verified", "patient_ref": "pat_***42", "callback_ref": "call_...",
 "language": "hi-IN", "tools_called": ["patients.verify:SUCCEEDED", "slots.search:SUCCEEDED"],
 "unresolved_action": "reschedule pending (not executed)", "created_at": "..."}
```
Summary is template + LLM (non-clinical wording, filtered); exact phrase is verbatim ASR text.

Role rules for the payload are in the [PRD draft](PRD.md#identity-proxy-and-role-rules) and the integration contract.

### Tool inventory

All tools are documented mocks. Common envelope:

```json
{"status": "SUCCEEDED | FAILED | PENDING | UNKNOWN", "request_id": "req_...", "data": {}, "error": {"code": "...", "message": "...", "retryable": true}}
```
Headers: `X-Correlation-Id` (= call_id), `Idempotency-Key` (mutations), `Authorization: Bearer <service token>` (assumed service-to-service auth). Mocks support **fault injection** via `X-Mock-Fault: timeout|error|slow|unavailable` and a `/admin/faults` endpoint so failure demos are deterministic.

| Tool (LLM name) | Method + path | Timeout | Retry | Idempotent | Key errors | Fallback |
|---|---|---|---|---|---|---|
| `search_patient` | `POST /patients/search` | 2 s | 1 | yes (read) | `PATIENT_SERVICE_UNAVAILABLE` | No disclosure; offer staff |
| `verify_patient` | `POST /patients/verify` | 2 s | 1 | yes | `VERIFICATION_FAILED`, `LOCKED` | General info only |
| `register_patient` | `POST /patients` | 3 s | 0 (reconcile) | key | `DUPLICATE_CANDIDATE`, `VALIDATION_ERROR` | Hold data in journey, staff |
| `list_departments` | `GET /departments` | 1.5 s | 2 | yes | `DIRECTORY_UNAVAILABLE` | Ask preference, staff |
| `list_doctors` | `GET /doctors?department_id=` | 1.5 s | 2 | yes | same | same |
| `search_slots` | `GET /appointments/slots?department_id=&doctor_id=&from=&to=` | 2 s | 1 | yes | `NO_SLOTS` | Waitlist (P1) / other dates |
| `book_appointment` | `POST /appointments` | 3 s | 0 → reconcile | key | `SLOT_TAKEN`, `SCHEDULER_TIMEOUT` | Refresh slots / UNKNOWN path |
| `get_appointment` | `GET /appointments?patient_id=&idempotency_key=` | 2 s | 2 | yes | — | — |
| `update_appointment` | `PATCH /appointments/{id}` (reschedule/cancel) | 3 s | 0 → reconcile | key | `NOT_OWNER`, `INVALID_TRANSITION` | Staff |
| `join_waitlist` | `POST /appointments/{id}/waitlist` | 2 s | 0 | key | `WAITLIST_DISABLED` | — |
| `send_notification` | `POST /notifications` | 2 s | 2 (backoff) | key | `PROVIDER_UNAVAILABLE` | Spoken read-back + "confirmation message could not be sent" |
| `queue_status` | `GET /queue/{token}` | 1.5 s | 1 | yes | `TOKEN_NOT_FOUND`, `QUEUE_UNAVAILABLE` | Desk route |
| `bill_status` | `GET /billing/{visit_id}/status` | 1.5 s | 1 | yes | `BILLING_UNAVAILABLE` | Billing desk |
| `report_status` | `GET /reports/{visit_id}/status` | 1.5 s | 1 | yes | `REPORT_SERVICE_UNAVAILABLE` | Report desk |
| `create_escalation` | `POST /escalations` | 1 s | 2 (fast) | key | `QUEUE_UNAVAILABLE` | S20 fallback |
| `ack_escalation` | `POST /escalations/{id}/ack` (dashboard) | — | — | yes | — | — |
| `create_callback_task` | `POST /calls/{id}/callback-task` | 2 s | 1 | key | — | Don't promise callback |
| `create_followup` | `POST /followups` | 2 s | 1 | key | — | — |
| `search_knowledge` | `GET /knowledge/search?q=&lang=` | 1 s | 1 | yes | `NO_APPROVED_ANSWER` | Abstain |

### Knowledge sources

- Source format: Markdown/YAML files in `kb/` with front-matter `{source_id, title, owner, approval_status, version, effective_date, last_reviewed, lang}`.
- Ingestion rejects expired or unapproved docs, chunks approved material, and stores it with language, source and version metadata.
- Retrieval starts with Postgres full-text search, scoped to approved and current sources and checked on the Hindi/Hinglish fixture queries. Empty, weak or conflicting matches cause abstention. Embeddings are an optional follow-up.
- Generation: prompt includes only retrieved chunks; answer must cite `source_id`s (internal); validator checks every cited ID was retrieved; uncited → abstain.
- Conflict: two retrieved approved chunks with contradictory values on same key (structured FAQ keys like `visiting_hours`) → abstain + `knowledge.conflict` event to admin.
- Live data (slots, queue, bill, report) is **not** in the KB; asked via tools.
- No patient data is ever indexed.
- Demo pack (synthetic): hospital profile, departments, doctors, hours, appointment/cancellation policy, documents-to-bring, directions/parking/accessibility, billing/report explanations, escalation config. **Medical preparation instructions (fasting etc.) intentionally omitted** unless vetted content is supplied → T22 abstains.

**Clarified 8 Dec.** Requirement 04 needs approved, versioned demo examples for all six categories: policies, departments, doctors, administrative procedures, preparation instructions and FAQs. Approved administrative preparation (documents to bring) is in scope. Medical preparation stays omitted unless vetted content is supplied.

### Staff events and access control

Event types: `call.started`, `call.ended`, `state.changed`, `turn.final`, `intent.classified`, `tool.called`, `tool.completed`, `safety.triggered`, `safety.semantic_flag`, `escalation.created`, `escalation.delivered`, `escalation.acknowledged`, `escalation.connected`, `escalation.failed`, `escalation.fallback_delivered`, `escalation.resolved`, `appointment.mutated`, `notification.sent`, `knowledge.answered`, `knowledge.abstained`, `knowledge.conflict`, `llm.proposal_rejected`, `security.*`, `audit.sensitive_view`, `latency.turn` (stage timings).

| Control | Implementation |
|---|---|
| Minimisation | Per-intent required-field lists; LLM receives only those fields |
| Masking | Phone `+91******4321`, names initials-only on list views; PII scrubber on logs (regex for phone/DOB/IDs) |
| RBAC | Roles: `front_desk` (masked details, non-clinical edits), `nurse` (escalations, exact phrase), `supervisor` (all + audit). JWT with role claim; server-side checks per endpoint |
| Privileged access log | `audit.sensitive_view` on every unmask |

### Provisional latency targets

| Metric | Target | Start timestamp | End timestamp |
|---|---:|---|---|
| Barge-in | ≤ 300 ms | `vad.speech_start` | `tts.cancelled` |
| Endpointing | ≤ 600 ms (default) | last voiced frame | `turn.closed` |
| ASR partial | ≤ 500 ms | audio frame ts | partial emitted |
| Simple response | P50 ≤ 1.5 s, P95 ≤ 2.5 s | `turn.closed` | first TTS audio byte sent |
| Tool-backed response | P95 ≤ 3.0 s | `turn.closed` | first TTS audio byte |
| Escalation initiation | ≤ 1.0 s | `safety.triggered` | `escalation.created` request sent |

### Second-channel feasibility

**Proposed 8 Dec, decision pending.** The prototype channel is browser WebRTC. Continuity across calls on that channel is required (C-01). A second channel such as telephony is P1 in the source PRD and is not planned for the 12 December baseline. The journey record already carries `channel`, so a later channel can attach to the same verified journey. Record the team's decision here.
