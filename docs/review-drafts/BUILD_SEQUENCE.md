# Vocura build sequence

**Canonical build sequence · drafted 7 December 2026, updated 9 December 2026.** Implementation was authorized by Prashanth on 8 December 2026. The first synthetic increment is in the paths below. See [Project state](PROJECT_STATE.md) for verification and constraints.

## Team repository structure

```text
team-repo/
├── AGENTS.md and CLAUDE.md     agent instructions
├── docs/                      approved specs, contracts and project state
├── apps/web/                  React patient and staff views
├── services/api/              FastAPI, workflows, safety, mocks and migrations
├── services/voice/            Python LiveKit worker and speech adapters
├── eval/                      fixtures, test harness and reporting
└── compose.yaml               local services and repeatable seed
```

`VOCURA/` is the canonical checkout of `PRO-IRON/VOCURA` (confirmed 8 December 2026; the remote was empty). Keep agent instructions and all linked team docs within the repository. Reference assets remain in the local resources archive unless the team chooses to share them.

## Steps and exit checks

| Step | Work | Exit check |
|---|---|---|
| 0 · Review and authorize | Approve requirements and provisional stack, name the owners, confirm the shared repo and agree on the turn/SSE contract. | Done in part on 8 December 2026: Prashanth authorized implementation and owns backend and integration; the repo is `PRO-IRON/VOCURA`. Frontend and voice/evaluation owner names and the turn/SSE contract agreement are still to be recorded. |
| 1 · Skeleton and fixture interfaces | Add service entry points, health checks, Compose startup, migrations and idempotent synthetic seed. Provide type-checked API fixtures to frontend and a fixture turn adapter to voice. | Fresh checkout starts known services with synthetic data. Contract owners can develop their slices independently. |
| 2 · Booking and tool coverage through the shared turn handler | Implement verification and registration, return available slots, require explicit confirmation, write one appointment, persist audit/outbox and prove the staff timeline sees it. Make all eight tool categories reachable through the turn handler, including queue, billing and report status reads. Seed the knowledge service with approved, versioned sources. | Booking succeeds once; repeat (T08) and contention (T73) checks pass; `UNKNOWN` reconciles before a confirmed response. Each [tool category](../EVALUATION.md#4-tool-coverage) shows a tool result, audit reference and caller-visible outcome, including no availability (TL-01), notification success (T01) and failure (T53), and a confirmed booking that persists across a restart (TL-02). |
| 3 · Safety and staff escalation | Route E1/E2 and caller-requested help. Refuse direct diagnosis, treatment and medication requests. Build the staff payload. Wire authorized staff ack, separate connection status, an injected failure and supervisor fallback. | S-CLIN-01–S-CLIN-03 refuse and offer the clinical-staff route. A mid-flow urgent turn (T47, S-URG-01) stops routine work within one turn, and a late tool response cannot resume it. Queue, ack and fallback are independently observable (T54). The staff detail shows summary, permitted fields, urgency and reason (H-01). |
| 4 · Real browser voice | Wire LiveKit, Saaras and Bulbul to the shared turn handler. Validate Qwen structured proposals, caption timing and cancellation, and measure EN/HI/Hinglish. Implement staff takeover in the caller's room once the voice owner records the `CONNECTED` signal and timeouts. A voice benchmark spike can run against fixtures in parallel after step 1. | Full multi-turn live calls in English (V-01) and Hindi (V-02) with audible replies, natural pauses and barge-in that cancels stale playback; Hinglish recorded separately (V-03). Successful two-way staff audio (H-02) and an accepted-but-failed connection (H-03). Dependencies pinned; provider and latency limitations recorded. |
| 5 · Additional workflows and evidence | Add reverification and resume, reschedule and approved prep, the visit-day journey and post-visit follow-up. Exercise replay and masking. Run the evaluation suite and package demo/architecture/product artifacts. | C-01 shows a new call ID, a rejected unverified resume and a reverified recovery, also after restart. K-01–K-07 and T21 give a cited answer or the right abstention for all six knowledge categories. D-08 and D-09 show all six dashboard elements for one backend-driven call, with history and role visibility after reload. A–C run live or recorded, D shows full scope or its tool evidence stands alone, at least 50 unique scenario outcomes are recorded, and limitations and failures are reported. |

Coordinate interface changes through [Integration](../INTEGRATION.md) and update [Project State](PROJECT_STATE.md) at each handoff. Use the [build plan](../BUILD_PLAN.md) for milestones and ownership and the [evaluation index](../EVALUATION.md) for acceptance cases. A step's exit check lists required evidence; cutting a demo recording does not remove it.
