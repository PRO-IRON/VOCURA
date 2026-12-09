# Frontend next steps: from conversation breakdown to human contact

Written on 9 December 2026 after the interface redesign on `charan/caller-assistance`. This doc covers the stretch from the moment a conversation breaks down until the caller can communicate again or a person takes responsibility. Ownership follows the [build plan](BUILD_PLAN.md#ownership). Record evidence in the [evaluation index](EVALUATION.md).

## Where things stand

| Area | State |
|---|---|
| Patient welcome, conversation, waiting for staff, ended | Built. One Start action, Request staff on every state, captions with a larger-text toggle, and a help tracker that separates *alerted*, *accepted* and *joined*. The wording says that requesting staff does not send an ambulance. |
| Staff sign-in, queue, selected call | Built. Urgent calls sort first and get a banner. The queue order holds under the pointer. The detail panel shows what happened, the caller's words, where the call paused, any pending tool outcome, a handoff progress bar, one next step and the audit timeline. |
| Join call: requesting, joining, verifying, connected, failed | The UI and binding are built. Join carries `{call_id, escalation_id}`, re-reads that call, requests the grant and rejects a grant for another call. **`connectStaffAudio` in `Staff.tsx` is a stub**, so joining always ends in the failed state. Preview all states at `/?review#staff`. |
| Typed replies during live voice | Not built. Typing only works in the fixture. |
| Check-in when speech fails | Backend handles repeated unclear turns. The caller UI has no check-in state yet. |

## Order of work

Do these in order. Each step makes the next one testable.

### 1. Make Join call real (Charan + voice owner)
1. Implement `connectStaffAudio(grant, onVerifying)`. Connect a LiveKit `Room` with the grant, publish the microphone and subscribe to the caller's track. Then call `onVerifying()`.
2. Agree on what "two-way" means before writing code. Proposed rule: staff side sees caller audio bytes increasing (via `getStats`), **and** the caller's browser reports receiving the staff track through a new caller endpoint. Only the server records `CONNECTED`, and only when both are true.
3. Agree on the connection timeout and the fallback timeout. Put both in `INTEGRATION.md`, then show the countdown in the connecting state.
4. Wire **I can't hear them** on both sides to a server event that reopens the fallback, even after `CONNECTED`.
5. Add **claim visibility**. Two nurses must not both join one call. The ack or grant response should say who holds the call, and other consoles should show "Being handled by another nurse" in place of Join.
6. Tests: two callers, two staff browsers, a queue that reorders during the click (extend `tests/takeover-binding.mjs`), audio blocked in one direction, and a staff member who never joins.

### 2. Let callers type during a live call (Prashanth + Charan)
- Backend: a typed-turn endpoint for live calls that writes into the same `call_id`, language and booking state as voice turns.
- UI: show the composer in live mode behind a **Type instead** button. Keep captions and Request staff where they are.
- Test: switch from voice to typing mid-booking, then confirm the booking step and language are kept.

### 3. Handle "I can't get an answer" (Charan + voice owner + Prashanth)
- The voice worker already sees speech-start and transcript events. Emit separate events for three cases: *caller spoke but transcription failed*, *mic disconnected*, and *connected but silent*. Fire on a timer, so the check-in still happens when no final transcript arrives.
- Add a `check_in` flag (or a new state) to `TurnResult`. The caller UI then pauses the booking, says once "I'll pause here. You can type or tap for a staff member.", and raises Type instead and Request staff.
- Staff detail already shows "N speech attempts produced no usable words" when `turn.final` carries empty text. Replace that guess with the new dedicated event.
- Never treat an unclear sound as consent to book or cancel.

### 4. Keep help open when the call drops (Prashanth + hospital)
- An open escalation already stays visible after disconnect, with a contact-loss warning. Next, capture a **contact preference** ("don't call this number back") as a staff-visible field and show it beside the disconnect.
- Block any automatic callback or SMS while an escalation is open. Route that decision to the hospital's approved procedure.

### 5. Transcript revisions and alert history (voice owner + Prashanth)
- Store interim and final wording, and record which version triggered the alert. Attach later corrections to the alert as `transcript.revised`, and show them under the quote in staff detail.
- A revision must never close an alert silently.
- Test with staged audio in English, Hindi and Hinglish: clipped words, late negations and background noise. Typed fixtures cannot exercise this.

### 6. Booking in flight during a handoff (Prashanth)
- Staff detail already flags "outcome pending" when a tool call never completes or returns a timeout status. On the backend, reconcile with the hospital record before retrying, and keep the pending booking reference on the escalation.
- Test: inject a scheduler timeout at confirmation (`PUT /internal/fixture/faults`), trigger an escalation, then reconnect. Expect at most one appointment and one escalation, each with a traceable outcome.

### 7. A different person starts speaking (team decision OD-05)
- Route the alert straight away. Attribute the new speaker's words as "caller reports…". Require proxy authorization before disclosing records or changing a booking. This needs a backend rule before any UI work.

### 8. Evaluate acoustic cues in shadow mode only
- Run a cough or quiet-voice detector in the background on consented, staged calls. Compare its output with human labels, and only let it change what the caller experiences if it beats the simpler communication checks. Its first use should only ever be giving the caller more time or offering help.

## Interfaces to agree before building

| Need | Proposed shape | Owners |
|---|---|---|
| Two-way audio evidence | Caller endpoint `POST /api/calls/{id}/staff-audio` with `{received: true}`, plus a staff-side stats check. The server emits `escalation.connected`. | Voice, Prashanth, Charan |
| Join failure / can't hear | `POST /api/staff/escalations/{id}/connection-failed` with a reason, opening `FALLBACK_OPEN` | Prashanth |
| Who holds the call | `acknowledged_by` (role and display name) on detail and snapshot rows | Prashanth |
| Speech breakdown | Events `speech.unusable` with a count and `mic.lost`, plus `check_in` on `TurnResult` | Voice, Prashanth |
| Contact preference | Extracted field `contact_preference`, staff-visible | Prashanth |
| Transcript revision | Event `transcript.revised` with the triggering and revised text, restricted like `exact_phrase` | Voice, Prashanth |

## How to prove it works

Run the first demo on the hard case. A synthetic caller starts booking, gets no usable transcript, taps Request staff, and reaches a nurse who can see where the booking stopped. Repeat it with a failed staff connection. Then run an ordinary quiet caller through the same booking and check that they can finish comfortably.

Track these separately for English, Hindi and Hinglish:

- Missed urgent cases (target: zero on the fixed red-flag set)
- Unnecessary interruptions of routine callers
- Time from request to human contact (median and p90, with sample counts)
- Failed joins that reached the backup route, compared with those that did not

## Recommended additions

Ranked by value for real use:

1. **Separate staff URL.** Don't link the console from the patient page. On a kiosk, a patient can currently click Staff console. Serve it from its own route or host.
2. **Kiosk privacy reset.** After a call ends, clear the transcript and return to the welcome screen after a short idle time, so the next person on a shared device can't see it.
3. **Reconnect after disconnect**, as specified in `UI_UX.md`, with reverification before any past context is shown.
4. **Translated interface text.** The conversation follows the caller's language, but buttons and help text are English only. Add Hindi strings for the patient screen.
5. **Opt-in staff alert sound and browser notification** for new E2 calls. The tab title already shows the count waiting.
6. **Staff sign-out and session-expiry banner.**
7. **Automated accessibility checks.** Add axe-core to the Playwright tests and do one NVDA pass of both screens.
8. **Wait-time telemetry**, so the "Average wait" metric shows a real value in place of a dash.
9. **Hospital-approved copy in one file.** Move `EMERGENCY_NOTE` and the caller handoff wording in `Caller.tsx` into a config file the hospital signs off.
