# Vocura project state

**Updated 8 December 2026 · Implementation authorized by Prashanth (backend and integration).**

| Area | Current evidence |
|---|---|
| Challenge and product | Official scope checked on 7 December 2026. Requirements 01–08 map to owners, checkpoints and acceptance cases in the [evaluation index](../EVALUATION.md). |
| UI design | An archived scripted mockup (`RESOURCES/Vocura_Design_Reference/`, local archive, not in this repo) demonstrates interaction states with synthetic fixtures. Chrome checks on 7 December 2026 covered its scripted flows and responsive/keyboard behavior; it is design evidence, not product evidence. |
| Engineering | Verified 8 December 2026: no application service, live voice integration, migration, fixture or validated benchmark exists in this checkout. Documents are plans. |
| Evaluation | 73 canonical scenarios plus proposed checks are planned. No run results exist. |
| Business | Customer, packaging and pilot hypotheses exist in the pitch. Competitor research, buyer evidence and pricing remain open. |
| Repository | Verified 8 December 2026 at 23:37 IST: `VOCURA/` is a Git checkout on `main` with no commits; `origin` is `https://github.com/PRO-IRON/VOCURA.git` and has no branches. Every file is untracked, so a clone currently contains nothing. Re-verify before reusing this row. |

## Ownership and decisions

Owners are recorded in the [build plan](../BUILD_PLAN.md#ownership).

| Owner | Workstream | Decision or evidence due |
|---|---|---|
| Team | Coordination | Record frontend and voice/evaluation owner names. Verify exact team evaluation logistics with the organiser. |
| Business researcher | Business model | Normalize competitor pricing, interview buyer or pilot contact, and propose a price with a contribution model. |
| Frontend owner | Caller/staff experience | Agree on staff fields per role, handoff presentation, shared API fixtures and accessibility acceptance. |
| Prashanth | Backend and integration | Confirm synthetic verification and proxy policy, field-level role rules, escalation destination and fallback wording, slot/idempotency behavior and the event contract. See the [open rules](PRD.md#identity-proxy-and-role-rules). |
| Voice/evaluation owner | Voice and evidence | Confirm demo host and provider access, the `CONNECTED` transport signal and timeouts, benchmark the candidate stack, and record mode-specific evidence. |

## Next gate

Commit the documentation so a fresh clone contains it, then start build step 1. Keep build status and gates here, contract changes in [Integration](../INTEGRATION.md) and regression evidence in the [evaluation index](../EVALUATION.md).
