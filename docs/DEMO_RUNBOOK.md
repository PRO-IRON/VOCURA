# Demo runbook

**Planned · 8 December 2026.** No service, seed or command below exists yet. Replace the planned steps with verified commands once the backend, voice worker and console run from a fresh clone. Acceptance cases and expected evidence are in the [evaluation index](EVALUATION.md).

## Startup (planned)

Imported from the detailed TRD v0.2 §12 (`RESOURCES/TRD_Autonomous_Hospital_Receptionist.md`, local archive, not in this repo):

> `make up` → health checks `/healthz` on all services → `make seed` → warm-up call (prime model/ASR connections) → open dashboard as nurse + supervisor → run Journeys A–D → fault toggles for failure branch → export eval report. Offline fallback: recorded journey videos.

`make up`, `make seed` and `/healthz` are planned names, not verified commands. The planned seed is a synthetic hospital with 6 departments, 12 doctors, 14 days of slots, 20 patients including 2 near-duplicates, 3 queue tokens, bills, reports and KB pack v1. Add at least one department with no open slots for TL-01, and approved, versioned knowledge for all six categories (K-01–K-05, T21).

## Journeys

| Run | Proof | Acceptance cases |
|---|---|---|
| A · New booking | Register, correct a detail by barge-in, confirm a returned slot, commit once, read back the confirmation and notification status independently. | T01, T05, T08, T44, T52, T53, T73, TL-02, TL-03, V-01 |
| B · Returning/resume | Hindi caller's call drops; a new call ID rejects unverified resume; after reverification the caller resumes at the saved step, changes slot and receives sourced preparation information. | T17, T21, T48–T50, T69, C-01, V-02 |
| C · Urgent handoff | Stop mid-flow in the same turn; staff see summary, permitted fields, urgency and reason; staff acknowledge and join the call with two-way audio. Separate runs show an accepted-but-failed connection and a failed transfer with fallback. | T47, T54, T63–T65, S-PREC-01, S-URG-01, H-01, H-02, H-03 |
| D · Visit day/follow-up | Verify before queue/bill/report status, ground a location answer, refuse to interpret a report, handle a post-visit follow-up. Outbound automation is optional. | T23–T28, T70 |

**If D's recording is shortened,** queue, billing and report status still need their [tool coverage](EVALUATION.md#4-tool-coverage) evidence (T24–T28) through the same turn handler. Direct clinical-advice refusals (S-CLIN-01–S-CLIN-03) and the dashboard run (D-08, D-09) are recorded alongside the journeys.

## Failure branches

Use mock fault injection (`X-Mock-Fault` or the planned `/admin/faults` endpoint in the [TRD tool inventory](review-drafts/TRD.md#tool-inventory)) for scheduler timeout (T52), notification failure (T53), queue service down (T25) and escalation transfer failure (T54). Record each branch separately from the successful run.
