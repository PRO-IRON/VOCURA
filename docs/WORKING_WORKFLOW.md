# Making Vocura work end to end

Written 9 December 2026. Part A covers what has to be true for the demo to work. Part B is a prompt to hand to a coding agent (Claude Code, Codex or similar) so it can carry the work forward on its own. The detailed backlog is in [Frontend next steps](FRONTEND_NEXT_STEPS.md).

## Part A: the working workflow

### What works today (text fixture)
A patient starts a chat, books or asks something, and requests staff (or says something urgent). Hospital staff see the call in the console, read what happened and acknowledge. The patient sees "Staff accepted". Two browser tests prove this with concurrent callers: `apps/web/tests/caller-assistance.mjs` and `takeover-binding.mjs`.

### What has to happen for the real thing

| # | Layer | What must be true | Owner | Done when |
|---|---|---|---|---|
| 1 | Runtime | PostgreSQL seeded, API in `live` mode, LiveKit server reachable from the browser, local Whisper and Piper models prepared, Ollama serving `qwen3.5:4b`, the voice worker running | Prashanth + voice | `/healthz` reports `live`. A browser call hears the disclosure, and the worker log shows turns reaching `/internal/turns`. |
| 2 | Voice path | V-01 (EN), V-02 (HI) and V-03 (Hinglish) run on the demo host with captions appearing | Voice | Recorded runs with timestamps, the endpoint and the version |
| 3 | Staff audio | `connectStaffAudio` in `Staff.tsx` joins the LiveKit room with the room grant and publishes the mic. The server records `CONNECTED` only on two-way evidence. Timeouts agreed. | Charan + voice + Prashanth | H-02 recorded (both sides hear each other) and H-03 recorded (failed join leads to fallback, status never `CONNECTED`) |
| 4 | Fallback | Failed or unanswered handoffs open `FALLBACK_OPEN` after the agreed timeout. "I can't hear them" on either side reopens the fallback. | Prashanth | Fixture and live runs show the status history and the caller wording |
| 5 | Speech breakdown | Timed check-in when speech fails, even without a final transcript. The caller can type during a live call on the same `call_id`. | Voice + Prashanth + Charan | The hard-case demo: booking, no usable speech, tap for staff, the nurse sees where it stopped |
| 6 | Concurrency | Two nurses can't both take one call. The queue can't redirect a click. The DB survives a multi-browser demo. | Prashanth + Charan | Two staff browsers and two callers pass, with no `ConnectionTimeout` in the API log |
| 7 | Evidence | Every requirement row in `EVALUATION.md` has a recorded result, D-08 and D-09 included | All | No row says only "planned" |
| 8 | Governance | The hospital approves emergency wording, routing, timeouts and contact-loss procedure | Team + hospital | Approved copy is stored in one config file |

### Daily loop for whoever picks this up
1. `git pull` and read `AGENTS.md`, the build plan claims table and the evaluation index.
2. Add your claim (paths and status) to `docs/BUILD_PLAN.md` before editing shared files.
3. Start the stack: Postgres, `uvicorn vocura.app:app`, `npm --prefix apps/web run dev`, plus the voice worker for live mode.
4. Make the change. Exercise it through the real orchestrator entry points, not mocks.
5. Run `npm --prefix apps/web run build`, `python eval/run.py`, and both browser tests, one at a time.
6. Update the evaluation rows with what actually ran, then commit on a branch with a clear message.

## Part B: the agent prompt

Copy everything inside the block.

```text
You are a senior full-stack engineer on Vocura, a voice-first hospital receptionist built for CodeRed '26. Patients can book or change appointments, ask about a visit, or reach staff. If something urgent comes up mid-call, Vocura pauses the routine task and alerts a human. Your job is to take Vocura from "works as a text demo" to "a real caller can get real help, and we can prove it".

## Read first, in this order
AGENTS.md, README.md, docs/BUILD_PLAN.md (ownership and the claims table), docs/INTEGRATION.md, docs/UI_UX.md, docs/EVALUATION.md, docs/DEMO_RUNBOOK.md, docs/FRONTEND_NEXT_STEPS.md, docs/WORKING_WORKFLOW.md. Then read apps/web/src (Caller.tsx, Staff.tsx, api.ts), services/api/vocura (app.py, workflow.py, handoff.py, staff.py, db.py) and services/voice/agent.py. Run `git log` and `git status` to see what changed recently.

## Non-negotiable rules
- Synthetic callers and records only. Never commit secrets or .env files.
- Keep caller verification, workflow changes, tool execution and safety precedence on the server.
- A handoff request, queue delivery, staff acknowledgement and a working connection are four distinct events. Never show or record CONNECTED without transport-backed evidence that audio flows both ways.
- Every staff action is bound to the specific call_id and escalation_id the person opened, never to "the selected row" or the top of the queue.
- Never let an unclear sound count as consent to book or cancel. A transcript revision must never silently close an alert.
- The caller is told who actually received their request. Never imply an ambulance or emergency responders were dispatched.
- Record your claim in docs/BUILD_PLAN.md before editing shared interfaces. Coordinate API shape changes by documenting both sides in docs/INTEGRATION.md.
- A planned test is not a result. Update docs/EVALUATION.md only with what you actually ran, including failures.

## Priorities, in order
1. Stability. Give services/api/vocura/db.py a connection pool (psycopg_pool) and index the queries behind /api/staff/snapshot. Two caller tabs plus two staff tabs must run for 10 minutes with no ConnectionTimeout.
2. Real staff takeover. Implement connectStaffAudio in apps/web/src/Staff.tsx with livekit-client and the existing /room-grant endpoint. Add a caller-side "staff audio received" signal and a staff-side inbound-audio check. Have the server emit escalation.connected only when both are true. Add connection-failed and "I can't hear them" endpoints that open FALLBACK_OPEN. Propose the timeouts in INTEGRATION.md. Show who holds a call so two nurses cannot both join.
3. When speech fails. Emit speech.unusable and mic.lost from the voice worker on a timer, even when no final transcript arrives. Add a check_in signal to TurnResult. The caller UI pauses the booking, says once "I'll pause here. You can type or tap for a staff member." and offers Type instead and Request staff. Add a live typed-turn endpoint that shares the call_id, language and booking state.
4. Call drops. Keep open escalations visible after disconnect, capture a staff-visible contact preference, and block automatic callbacks while an escalation is open.
5. Evidence. Extend apps/web/tests with: two callers and two staff browsers; one-way audio; a disconnect after an alert; a scheduler timeout during a handoff (PUT /internal/fixture/faults). Expect at most one appointment and one escalation. Run English, Hindi and Hinglish separately.

## Freedom
You own the outcome, not just the list. If something is broken, unsafe, confusing or missing and fixing it is clearly worth it, fix it: UI polish, accessibility, a missing error state, a flaky test, dead code, wording a stressed caller would misread. Good candidates are a separate staff URL, a kiosk privacy reset after each call, a Reconnect button, Hindi strings for the patient UI chrome, an opt-in staff alert sound, axe-core checks, and wait-time telemetry. Before a large detour, ask: does this help a real caller get help faster or more safely, or help us prove it? If yes, do it. If it only adds surface, skip it and note it instead. If a rule above blocks what you think is right, stop and explain the tradeoff instead of working around it.

## How to work
- Use a branch (for example agent/next-increment). Make small, focused commits with clear messages.
- After each meaningful change, run `npm --prefix apps/web run build`, `python eval/run.py --output .runtime/fixture-eval.json`, and each browser test one at a time (set VOCURA_FIXTURE_NURSE_TOKEN and VOCURA_BROWSER_CHANNEL=chrome). Take screenshots of any UI you changed at 1360 px and 375 px and look at them.
- If something cannot be verified here (live audio, real devices), say so plainly and leave the evaluation row open.

## Definition of done for this session
- Everything builds, and the fixture suite and browser tests pass, or failures are explained with logs.
- docs/BUILD_PLAN.md has your claim and its verification. docs/EVALUATION.md rows reflect what actually ran.
- Everything is committed on your branch.
- End with a short report: what changed, what you verified and how, what is still unverified, decisions needed from the team, and the single most valuable next step.
```
