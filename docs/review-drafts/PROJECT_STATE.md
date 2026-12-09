# Vocura project state

**Updated 9 December 2026 · Implementation authorized by Prashanth (backend and integration).**

| Area | Current evidence |
|---|---|
| Challenge and product | Official scope checked on 7 December 2026. Requirements 01–08 map to owners, checkpoints and acceptance cases in the [evaluation index](../EVALUATION.md). |
| UI design | An archived scripted mockup (`RESOURCES/Vocura_Design_Reference/`, local archive, not in this repo) demonstrates interaction states with synthetic fixtures. Chrome checks on 7 December 2026 covered its scripted flows and responsive/keyboard behavior; it is design evidence, not product evidence. |
| Engineering | FastAPI, PostgreSQL migrations and seed, React caller and staff UI, LiveKit worker and local Compose definitions are in the working tree. The native API, database, Vite HTTP path and production build were exercised. Container startup and the live call remain open. |
| Evaluation | 76 fixture case executions from real API calls and PostgreSQL, 75 passing. Three API-restart checks passed. T61 proxy booking remains blocked by policy. See the [observed run](../EVALUATION.md#observed-run-on-9-december-2026). |
| Business | Customer, packaging and pilot hypotheses exist in the pitch. Competitor research, buyer evidence and pricing remain open. |
| Repository | `VOCURA/` was clean on `main` at `7f1a756` at the start of the 9 December session. The implementation and evidence are local working-tree changes. |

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

On the demo host, verify Compose startup, connect the LiveKit and Sarvam endpoints, and confirm the API reaches the Ollama model. Run V-01–V-03 and D-08/D-09 through the browser. The voice owner still needs to record a transport-backed connection signal and timeout for H-02/H-03. The proxy authorization decision remains open. Roadmap and artifact gaps include full journey recordings, the full state transition inventory, direct mock REST surfaces, provider latency, and an independent review.
