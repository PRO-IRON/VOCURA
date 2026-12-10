# Build plan and ownership

**Status: synthetic integration running locally.** Prashanth authorized implementation on 8 December 2026 and owns backend and integration. Updated 9 December 2026.

The public schedule lists Round 2 online evaluation on **13–14 December 2026** and the on-campus finale on **28–29 December 2026**. The team's build target for the Round 2 baseline is **12 December 2026**. Exact team slot and submission format are pending team confirmation. [Official schedule](https://www.codered26.xyz/)

## Deliverable order

All eight challenge requirements are required at every milestone where the [evaluation index](EVALUATION.md#1-requirement-index) assigns them. Cutting or shortening a demo recording never removes a required feature or its evidence.

| Milestone | Build | Completion evidence |
|---|---|---|
| First integration | Start mock services and the shared turn orchestrator. Implement verified identity, seeded slots, explicit confirmation, state persistence, event stream and safety-before-tool ordering. Make all eight tool categories reachable through the turn handler. Connect a text fixture and the UI to them. | One booking succeeds through the tool, persists across a restart and appears in the staff timeline. One urgent turn bypasses routine tasks and creates an escalation. A repeated booking request produces one mutation. Each tool category has a tool result, audit reference and caller-visible outcome. |
| Round 2 baseline, target 12 Dec | Add browser LiveKit voice with English and Hindi, Hinglish where it works; barge-in; A booking, B reverified resume/reschedule with approved prep, C urgent pause with ack, takeover and failure modes. Add the thin D visit-day path with queue/bill/report status and follow-up. Refuse direct clinical-advice requests. | The three required journeys plus D, live or recorded. The [tool coverage](EVALUATION.md#4-tool-coverage) evidence for every category, whether or not D's recording is shortened. Live multi-turn EN and HI calls. Handoff payload, ack, connection and fallback outcomes. One console run showing all six dashboard elements. Speech latency, tool failure, parked tasks and a known-limitations list. |
| Finale baseline | Run at least 50 distinct canonical scenarios and aim for all 73 plus the proposed checks, with audio and browser evidence for cases marked V or E2E. Close safety, identity and duplicate-write blockers. | Measured eval report, architecture diagram including escalation path, dashboard, product brief, reproducible demo startup and synthetic seed, live or recorded journeys. |

The first integration sequence is **turn contract → state and safety → tool mutation and event transaction → dashboard → voice transport**. Step exit checks are in the [build sequence](review-drafts/BUILD_SEQUENCE.md#steps-and-exit-checks). Voice adapter bring-up and UI wiring can proceed against fixtures as soon as the contract is agreed. Candidate stack is React/TypeScript/Vite, Python/FastAPI, PostgreSQL, LiveKit, Sarvam ASR/TTS and Qwen via Ollama. Benchmark English/Hindi/Hinglish audio, interruption, structured proposals, and provider availability on the demo laptop before committing. Keep adapters swappable and use the shared turn entry point for development fixtures.

## Ownership

| Workstream | Owner | Scope | State (9 Dec) |
|---|---|---|---|
| Backend and integration | Prashanth | `services/api/` and the shared contracts: FastAPI, authorization, turn orchestrator, mock tools, persistence, audit, SSE, handoff, tool-side idempotency, fixture seeding, and the [integration contract](INTEGRATION.md). | Fixture booking, restart, tools and safety routing exercised on PostgreSQL. |
| Frontend | Teammate, name to record | `apps/web/`: caller UI, staff console, typed event mapping, accessibility and browser demo verification. | React build and HTTP smoke passed. Interactive browser verification pending. |
| Voice and evaluation | Teammate, name to record | `services/voice/` and `eval/`: LiveKit transport, Sarvam adapters, language handling, barge-in, timing, the staff audio path for takeover, scenario harness, results and recordings. | Worker entry point and SDK options checked locally. Live provider and transport verification pending. Fixture results saved. |

AI coding agents work on behalf of the owner whose paths they edit, and record claims below under that owner.

## Claims and handoffs

Before editing shared files, add a claim with owner, paths, status and interface dependencies. Coordinate interface edits with the other owner and record both consumer and provider changes. End a session by writing what ran, its result and the next unblocked step.

| Date | Owner | Paths / handoff | Status |
|---|---|---|---|
| 7 Dec | Codex | Resource reconciliation and the archived UI mockup (`RESOURCES/Vocura_Design_Reference/`, local archive, not in this repo). | Official scope and dates checked twice. Browser checks covered the scripted mockup. Historical entry. |
| 8 Dec | Prashanth (Claude Code) | Documentation patch: `AGENTS.md`, `CLAUDE.md`, `README.md`, `docs/`. Aligns docs with requirements 01–08 and imports the inventories needed for a fresh clone. | Documentation only; unstaged, not committed. |
| 9 Dec | Prashanth (Codex) | `services/api/`, `compose.yaml`, `.env.example`, `.gitignore`, shared examples in `eval/`, and implementation checkpoints in `docs/`. Provider and consumer paths are `services/api/vocura/contracts.py`, `POST /internal/turns`, and the browser and staff surfaces in the integration contract. | Released first increment after 76 fixture case executions and three restart checks. Uncommitted source based on clean `main` at `7f1a756`. |
| 9 Dec | Frontend workstream (Codex) | `apps/web/`. The caller fixture adapter uses `POST /api/calls/{call_id}/fixture-turns`; the staff console uses `/api/staff/session`, `/api/staff/snapshot`, detail and SSE. | Released first increment after production build and local HTTP smoke. D-08 and browser portions of D-09 remain open. |
| 9 Dec | Voice and evaluation workstream (Codex) | `services/voice/`, `eval/`, dependency and Compose wiring. The named LiveKit agent uses the authenticated `/internal/turns` adapter and the canonical `TurnInput` and `TurnResult` shapes. | Released first increment with results linked from [Evaluation](EVALUATION.md#observed-run-on-9-december-2026). Verify V-01–V-03 on the demo host and agree on staff takeover transport criteria. |

## Demo and release gates

Journey beats and startup steps are in the [demo runbook](DEMO_RUNBOOK.md). Release evidence is tracked in the [evaluation index](EVALUATION.md). Team safety gates are full recall on the fixed red-flag set, no unauthorized disclosure or writes, no duplicate mutations, and no confirmation before reconciliation. Report latency percentiles with sample counts and build/provider context. The team still needs to validate speech credentials and quality, model performance, verified identity rules, and hospital-approved routing/fallback wording for any real deployment.

## Caller assistance increment (9 Dec, Charan)

Claim on branch `charan/caller-assistance`: caller and staff browser behavior in `apps/web/src/`, focused browser checks in `eval/`, and evidence in this plan and the evaluation index. Reuse the existing authorized call handoff and staff detail endpoints. Prashanth owns API changes and the voice owner owns room transport.

1. Preserve a route to staff when audio fails. Bind displayed staff details and actions to the selected call even when the queue changes.
2. Exercise both paths with synthetic callers, including delayed responses and unavailable audio. Record browser evidence separately from live transport evidence.
3. Coordinate the live typed-turn contract, missing-transcript events, per-room staff grants and audio-failure fallback with the API and voice owners. Verify two concurrent calls, one-way audio, disconnect after an alert and a booking in flight.
4. Have hospital staff review routing, contact preferences, response deadlines and fallback wording before use with real callers. Evaluate optional acoustic cues on staged audio before allowing them to influence caller interactions.
Additional backend handoff for Prashanth: services/api/vocura/workflow.py and eval/run.py cover repeated unclear completed turns using the existing turn schema, confidence threshold, role rules and handoff request path.
Voice adapter handoff: services/voice/agent.py forwards empty completed turns only after observed speech activity. A transport that emits no completion needs separate timed handling and live verification.
Verification: production web build and focused Chrome regression passed. Synthetic API suite passed 76/77 including AUDIO-01. T61 remains open. Branch evidence and reproduction commands are in the evaluation index. Next shared decision is the staff room grant and evidence of two-way audio for H-02/H-03.

Charan, caller redesign and staff audio preparation. Paths: apps/web/src/Caller.tsx, styles.css, main.tsx, apps/web/tests/, services/api/vocura/staff.py, eval/, docs/. Remove caller language setup and use the existing automatic speech recognition. Prepare and test the staff room-grant boundary for Prashanth and the voice owner. Keep transport connection evidence and fallback timeout open for coordination before connecting the staff UI.
Verified picker-free Hindi fixture escalation at 360 px, desktop layout at 1200 px, two-caller acknowledgement in Chrome, production web build, and room-specific signed staff grants through the real API. The live microphone path and media-receipt signal still require transport verification.

Charan (Claude Code), 9 Dec: interface redesign. Paths: `apps/web/src/` (Caller, Staff, main, styles, new `icons.tsx` and `vite-env.d.ts`), `apps/web/index.html`, `apps/web/public/favicon.svg`, `apps/web/package.json` (adds the self-hosted Atkinson Hyperlegible Next font), and `apps/web/tests/takeover-binding.mjs`. Existing handlers and API calls are unchanged. The new UI uses the existing `/resolve` and `/room-grant` endpoints. Staff Join call is bound to `{call_id, escalation_id}`, and the room grant is checked against that pair. The transport hook `connectStaffAudio` is the hand-off point for the voice owner. Until it is wired, joining fails honestly. Preview the takeover states with `/?review#staff` in dev. Verified: production build, both Chrome browser tests, and desktop (1360 px) and mobile (375 px) screenshots of every patient and staff state. Not verified: live voice, real staff audio, and screen-reader passes. The next unblocked steps are in [Frontend next steps](FRONTEND_NEXT_STEPS.md).

### Staff console stability, 9 December
Charan claims `services/api/vocura/db.py`, API lifespan, API requirements, a snapshot index migration and the four-tab browser check. Preserve the existing turn, staff session and event contracts. Run against an isolated synthetic database.
Verification complete. Two caller and two nurse tabs ran for 602.12 seconds without observed pool or connection timeouts. Both browser regressions passed; fixture results, limits and reproduction are recorded in the evaluation index. Next dependency for live takeover is agreement on two-way media evidence and fallback timing.
Charan claims staff takeover and caller recovery on the stability branch: services/api, services/voice, apps/web/src, eval, and the integration and evaluation docs. Use isolated synthetic calls and bind all media reports to a single join attempt.
Free local speech provider: services/voice/local_speech.py, model preparation, Python pins and Compose configuration. Local Whisper and Piper by default, with Sarvam as an explicit opt-in. Check each language separately before reporting coverage.
10 December, Charan. Switch live transcription to Sarvam Saaras v4 by default, retain local Piper output, and verify the credential-free parts of the handoff. Paths include services/voice, Compose, demo configuration and evaluation evidence.
Verification on 10 December: 77/78 fixture checks passed. T61 awaits proxy policy. Two-way WebRTC, one-way fallback, an unanswered request and a same-call typed Hindi escalation passed. Sarvam transcription awaits a key. [Run evidence](EVALUATION.md#observed-run-on-10-december-2026)

Charan, voice and evaluation. Claim services/voice, local and Compose defaults, the demo runbook and voice evidence to make free local transcription the default and check it through a synthetic call.
Backend handoff for Prashanth: services/api/vocura/safety.py and eval/run.py cover an observed Hindi breathing-phrase transcription and a family-member negative control. The turn and handoff contracts are unchanged.
Verification: Chrome microphone playback produced English, Hindi and mixed-language captions through the live CPU worker. Both urgent clips opened staff handoffs. The mixed booking clip required a repeat. Reproduction includes apps/web/tests/local-voice.mjs. [Recorded outcomes and timing](EVALUATION.md#local-whisper-browser-run-on-10-december-2026)
