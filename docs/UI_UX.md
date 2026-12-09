# UI/UX specification

Vocura has two proposed surfaces. The caller uses a focused browser voice interface with captions. Staff use a compact console for calls, tool outcomes, and escalations. An archived UI mockup (`RESOURCES/Vocura_Design_Reference/`, local archive, not in this repo) uses synthetic fixtures for design review; it is optional. The console must show all six dashboard elements for a real call; see D-08 and D-09 in the [evaluation index](EVALUATION.md#3-proposed-acceptance-cases).

## Staff console

| Area | Content and behavior |
|---|---|
| Workspace header | Staff console and patient preview switch. Show connection status and make a stale stream apparent. |
| Overview | Active calls, open escalations, completed journeys and average wait when telemetry is available. Derive values from the selected snapshot and time window. An empty metric displays a dash. |
| Queue | Filter all calls, open handoffs and completed journeys. Pin actionable E2 before routine calls. Rows present masked caller, intent, language, state and elapsed duration. Show an empty state for filters with zero matches. |
| Call detail | Present verified status, current stage, permitted extracted fields, and chronological call/tool/audit events. Keep the reason and acknowledgement action at the top of urgent call details. Exact speech excerpts are restricted to authorized roles. |
| Handoff | Distinguish queued, acknowledged, connected, and fallback with text status. Acknowledge only after staff API success. Retain open handoffs during fallback and show supervisor routing when confirmed. |

## Patient call

1. Offer **Start call** in live mode and **Start chat** in the synthetic fixture. Use the browser language for the opening greeting and the recognized language on live turns. Ask for microphone permission when starting voice. Disclose AI and provide **Request staff** at call entry. The preview uses a scenario picker for scripted review.
2. Keep a visible conversation status, elapsed time, last assistant response and caption transcript. Use the caller’s language for prompts once established. Answer in short turns and confirm names, dates, times and other critical fields before updates.
3. After a disconnect, show **Reconnect** with a new transport session. Reverification gates access to past context. Call states include ready, connecting, listening, responding, reconnecting, handoff pending, fallback and ended.
4. Use distinct words for awaiting confirmation, confirmed, pending verification and unavailable. When handoff starts, stop routine responses and keep the latest handoff status visible.

## Visual and accessibility rules

- Use ink `#132c2f`, deep teal `#103a3b`, mint `#dcf1ea`, and warm off-white `#f5f7f4`. Urgent `#a52f39`, pending `#8e4b14` and success `#1a664d` accompany visible status words. Keep the caller interface calmer and less dense than the queue.
- Use a 16 px body baseline, tabular numerals for times, and a system Devanagari font fallback. Provide 44 px targets for primary controls, clear focus indicators, reduced-motion support and keyboard access.
- On narrow screens stack queue and detail. Keep call actions reachable and give captions the available width. Announce state transitions politely, reserve alerts for urgent changes, and avoid announcing every timing tick.
- Keep clinical decisions with hospital staff. Show a booking reference only after the tool verifies success. When a source is missing or conflicts with another approved source, give an honest unavailable status and a staff route.
