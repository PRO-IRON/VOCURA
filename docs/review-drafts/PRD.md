# Vocura product requirements

**Canonical product requirements · drafted 7 December 2026, updated 8 December 2026.** CodeRed ’26 Track 02, Cassette Labs PS 01. Vocura is a voice-first hospital front desk assistant. It completes administrative tasks through documented mock hospital tools, keeps authorized journey context across calls, and routes urgent or distressed callers to staff promptly.

## People and outcomes

- **Patients and authorized proxies** can speak naturally about appointments and visit logistics in English, Hindi or Hinglish. A returning patient can resume after reverification. A caller can request staff at any point.
- **Front-desk staff** can review active calls, relevant extracted fields, tool results, state and a concise handoff. Authorized nurses and supervisors can acknowledge escalations and see the permitted context.
- **Hospital operations leads** can see where routine work completes, stalls or needs staff intervention. Verified completion, staff time per handled request and handoff quality are proposed pilot metrics.

## Prototype scope and acceptance

All eight requirements are required. Acceptance cases and expected evidence for each are in the [evaluation index](../EVALUATION.md#1-requirement-index).

| Requirement | Acceptance for the prototype |
|---|---|
| FR-01 · Live voice | Real multi-turn browser calls in English and Hindi with streaming recognition, natural pauses, audible spoken replies, barge-in that cancels stale playback and uses the caller's correction, captions and explicit AI disclosure. |
| FR-02 · Patient journey | Persist call and patient-level state separately through the [S00–S20 states](TRD.md#state-inventory). A new call gets a new call ID; an unverified caller cannot resume; after reverification the saved step resumes, including after a service restart. Second-channel continuity is qualified by feasibility and recorded in the [TRD](TRD.md#second-channel-feasibility). |
| FR-03 · Hospital tools | Documented mocks for all eight categories: scheduling, patient records, department availability, notifications, queue status, billing status, report status and staff escalation. Each category shows a tool result, audit reference and caller-visible outcome, including no availability, notification success and failure, and a confirmed booking that persists. Confirm before booking, rescheduling or cancellation. Record follow-up actions. |
| FR-04 · Grounding | Approved, versioned knowledge with a positive example for each of policies, departments, doctors, administrative procedures, preparation instructions and FAQs, cited by source and version in the audit. Live availability comes from tools. Abstain and offer staff when evidence is missing, unapproved or conflicting. |
| FR-05 · Safety | Refuse direct requests for diagnosis, treatment or medication advice, even without a red-flag term, and offer the configured clinical-staff route. Intercept urgency or distress at any stage; deterministic policy stops routine processing within one turn. Staff own clinical assessment, treatment and report interpretation. |
| FR-06 · Handoff | Give authorized staff a concise call summary, the permitted collected fields, the urgency level and the escalation reason. `ACKNOWLEDGED` means authorized staff accepted; `CONNECTED` requires transport-backed evidence of the staff audio path. Tell the caller only the stage recorded. Surface the configured fallback on failure. See [handoff status](../INTEGRATION.md#handoff-status-and-takeover). |
| FR-07 · Language | English plus Hindi covers the challenge baseline, each with a full live call. Hinglish within-turn switching is encouraged and reported separately. Critical entities are read back in the caller’s language. |
| FR-08 · Staff console | Show live calls, conversation state, extracted information, tool calls, escalation alerts and audit history for one backend-driven call in the browser. History and role-correct visibility survive reload and reconnect. Mask records by default and enforce access server-side. |

| Demo | Evidence |
|---|---|
| A · New-patient booking | Registration and intake, explicit confirmation, one committed booking, accurate read-back. |
| B · Returning-patient reschedule and prep | Reverify after a dropped call, resume the saved task, commit the change, and cite approved preparation content in the audit. |
| C · Urgent-symptom handoff | Trigger mid-flow, stop routine work, show authorized acknowledgement and a separate failed-transfer fallback run. |
| D · Visit support and follow-up | Show tool-backed queue, billing and report status in the visit journey and log an inbound follow-up request. |

A–C cover the named demo requirements. D shows the remaining workflow breadth. If D's recording is shortened, queue, billing and report status still need their [tool coverage](../EVALUATION.md#4-tool-coverage) evidence through the same turn handler. Real hospital-system connections, production telephony, proactive outreach and clinical interpretation are outside the prototype baseline. The [demo runbook](../DEMO_RUNBOOK.md) gives the journey beats.

## Evaluation and submission

Submit the working prototype, journey demos, staff console, architecture diagram, evaluation report and product brief. The brief should identify the target hospital user, workflow, deployment model and pilot path. The challenge requires 50 or more scenarios. The team matrix has 73 planned cases, with distinct test evidence for text, voice, integration and browser work. Report measured latency, success, escalation accuracy and failures. Keep the team’s zero-duplicate, authorization and fixed red-flag safety gates separate from the official minimum. [Official problem statement](https://www.codered26.xyz/tracks/track-2/problems/ps-1)

## Identity, proxy and role rules

Imported from the detailed PRD v0.2 (7 December 2026), `RESOURCES/PRD_Autonomous_Hospital_Receptionist.md` §11.2 and §16, a local archive file outside this repository. **Status: proposed safe prototype defaults. None is approved yet.** The owner column is the source's suggestion.

| ID | Decision | Suggested owner | Safe prototype default |
|---|---|---|---|
| OD-04 | Verification rule | Backend lead | Phone number + date of birth; ambiguous → staff |
| OD-05 | Proxy policy | PM | Proxy may book/reschedule; no protected disclosure without patient DOB + phone match |
| OD-08 | Data retention | Backend lead | No raw audio; transcripts masked, 7-day demo retention |
| OD-09 | Dashboard roles | Frontend lead | front_desk, nurse, supervisor |

- Use synthetic identities only. Verify before disclosing or changing protected records. Ambiguous identity gets one extra approved identifier, then staff (`staff_required`).
- Proxy callers get booking capability but no protected disclosure without patient-level verification. Log `caller_relationship=proxy`.
- Role visibility (TRD v0.2 §10): `front_desk` sees masked details and makes non-clinical edits; `nurse` sees escalations and the exact caller phrase; `supervisor` sees all fields and the audit. Every unmask writes `audit.sensitive_view`.

**Ambiguities to resolve (flagged 8 Dec):**
- OD-05 allows a proxy to reschedule, but US-06 and T61 cover booking only, and T20 forbids changing another person's appointment without authorization. Decide whether a proxy may reschedule or cancel, and with which verification.
- The detailed PRD lists handoff statuses `PENDING → DELIVERED → ACKNOWLEDGED / FAILED`, while the integration contract uses `REQUESTED → QUEUED → ACKNOWLEDGED → CONNECTED`, with `FALLBACK_OPEN` and `RESOLVED`. This repo follows the integration contract.
- OD-09 names roles, but the handoff payload's permitted fields per role, especially for `front_desk` on an E2 escalation, are not specified field by field.

Background: the [official problem statement](https://www.codered26.xyz/tracks/track-2/problems/ps-1), plus the pitch slides 2–5 in `RESOURCES/CODERED.pptx` (local archive, not in this repository).
