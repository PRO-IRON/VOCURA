# Frontend and backend integration contract

Build contract for Vocura, updated 8 December 2026. Implementation was authorized by Prashanth (backend and integration owner) on 8 December 2026. The [TRD](review-drafts/TRD.md#imported-inventories) defines workflow states S00–S20, mock tool behaviors and staff event types. Implement these interfaces with synthetic fixtures first. Coordinate any change here with the frontend and voice owners and record it in the [build plan](BUILD_PLAN.md#claims-and-handoffs). Acceptance cases are in the [evaluation index](EVALUATION.md).

## Caller and turn boundary

| Surface | Contract |
|---|---|
| Browser start | `POST /api/calls` with `{language: "en" \| "hi" \| "hi-en"}`. Return `call_id`, short-lived `room_url` and `room_token` limited to the caller’s room. Keep model and provider secrets server-side. |
| Internal turn | One `handle_turn` entry point accepting `{call_id, turn_id, text, language, confidence, final, source}`. The adapter passes `source: "voice"`; the dev harness passes `"fixture"`. An urgent partial may preempt routine audio. Process final transcripts once per `call_id + turn_id`. |
| Turn result | Return ordered `{utterances: [{text, lang}], state, interruption, handoff_status}`. The voice adapter sends captions and TTS from this result. Stale speech is cancelled at barge-in or safety override and late tool results are reconciled with the audit trail. |
| Caller actions | `POST /api/calls/{call_id}/handoff` and `POST /api/calls/{call_id}/end` authorize against a call-scoped session. Both are safe to repeat. Reconnect creates a fresh call ID and prompts for identity verification before attaching a saved journey. |

## Staff read and write surfaces

Use same-origin staff authentication in the browser (server-issued, HTTP-only session cookie). The API derives role and visible fields from the session. Authorize every read, event stream and staff action. Keep exact speech restricted to authorized detail responses and audit those reads.

| Verb/path | Contract |
|---|---|
| `GET /api/staff/snapshot` | Return `{cursor, calls, counts}`. Each list row has `call_id, caller_label, language, intent, state, started_at, ended_at, verification, handoff`. `handoff` is null or `{id, level, status}`. Use UTC ISO 8601 timestamps and display call times in Asia/Kolkata. |
| `GET /api/staff/calls/{call_id}` | Return the authorized row, extracted fields, timeline, and staff-visible handoff reason. If access to any field changes with role, apply it here and in the stream before serializing data. |
| `GET /api/staff/events?after={cursor}` | SSE with `id: <seq>`, `event: <type>`, and serialized event envelope. On reconnect honor `Last-Event-ID` over the initial query. Replay authorized retained events after that cursor, in order, deduplicate by `seq`, then tail. If the cursor has expired, signal `stream.reset` and reload the snapshot. |
| `POST /api/staff/escalations/{id}/ack` | Nurse/supervisor action. Acknowledge transactionally and return the current authoritative result on retry. Receiving a staff ack and establishing the live voice connection are separate. |

Example sanitized SSE data:

```json
{
  "seq": 42,
  "type": "escalation.delivered",
  "ts": "2026-12-12T05:20:00Z",
  "call_id": "call_demo_204",
  "data": {"escalation_id": "esc_demo_204", "level": "E2", "status": "QUEUED"}
}
```

### Handoff status and takeover

The handoff statuses are `REQUESTED` → `QUEUED` → `ACKNOWLEDGED` → `CONNECTED`. Before connection a routing failure may move to `FALLBACK_OPEN`; a later authorized acknowledgement can move it to `ACKNOWLEDGED`, with the history retained. A terminal staff action emits `escalation.resolved` and state `RESOLVED`. These statuses supersede the `PENDING / DELIVERED / FAILED` names in the archived PRD v0.2.

| Status | Meaning | Caller may hear |
|---|---|---|
| `QUEUED` | The escalation is recorded in the staff queue. | Staff have been alerted. |
| `ACKNOWLEDGED` | Authorized staff (nurse or supervisor) accepted it. Completes S17. | A staff member has accepted the request. |
| `CONNECTED` | Transport-backed evidence shows the staff audio path to the caller. | You are now connected to staff. |
| `FALLBACK_OPEN` | Delivery, acceptance or connection failed or timed out. The escalation stays open. | The configured fallback message. |

**Staff payload.** The detail response for an escalated call carries a concise call summary, the collected fields the viewer's role permits, the urgency level and the escalation reason, plus the exact phrase for nurse and supervisor roles. Field-level role rules follow the [PRD draft](review-drafts/PRD.md#identity-proxy-and-role-rules). The payload shape is in the [TRD](review-drafts/TRD.md#handoff-payload).

After acknowledgement, the staff member joins the caller’s LiveKit room using a short-lived grant. See [staff audio and recovery](#staff-audio-and-recovery-10-december) for the transport evidence and synthetic fallback deadlines.

Tool outcomes retain `SUCCEEDED | FAILED | PENDING | UNKNOWN`. Bind each mutation’s idempotency key to its normalized request. In-flight or unknown results reconcile with that key and the stored request before a retry. Emit confirmed success, audit and the application’s resulting state from committed data. Booking contention returns `SLOT_TAKEN` to the losing write and preserves an existing booking when a reschedule loses.

## Development order

1. Agree on the envelope names and committed-state semantics, then implement the same set in the frontend fixture adapter and backend handler.
2. Wire a verified call, real mock booking with persisted effect, and a mock escalation before adding LiveKit credentials.
3. Exercise stale-stream recovery, duplicate delivery, late tool returns after escalation, wrong-role detail reads and competing writes using the [evaluation index](EVALUATION.md).

## Implemented adapter endpoints

The API adds `mode` and `disclosure` to call creation. In fixture mode, `room_url` and `room_token` are null. The authenticated browser adapter posts `{turn_id, text, language}` to `/api/calls/{call_id}/fixture-turns`, which adds fixture metadata and calls the same `handle_turn` used by voice. The worker uses `POST /internal/turns` with its configured service bearer token. Example requests are in [`eval/turn-examples.json`](../eval/turn-examples.json).

The caller can poll `GET /api/calls/{call_id}` under its call cookie. The worker uses `GET /internal/calls/{call_id}/status` with the service token. Both expose a `TurnResult` view of committed handoff status. The staff fixture opens a server session with `POST /api/staff/session`. Role is determined by the matching configured token and returned on snapshot. Staff call rows include `appointment_updated` from the persisted mutation audit. Staff can resolve an eligible escalation with `POST /api/staff/escalations/{id}/resolve`.

Fixture fault injection uses `PUT /internal/fixture/faults` with `{call_id, tool, fault}` and the service token. Posting to `/internal/fixture/escalations/{call_id}/connection-failed` simulates a failed audio connection after staff acknowledgement. This path requires fixture mode.

The verification toggle enables the proposed phone and birth-date rule for synthetic self-service testing. It defaults to disabled. Proxy changes are denied pending OD-05. The tested staff capabilities are configured synthetic roles on the integration contract surfaces, with exact speech restricted to nurses and supervisors. Live mode also requires a separate opt-in to use synthetic staff sign-in.

### Staff audio preparation
The API now provides `POST /api/staff/escalations/{id}/room-grant` for nurses and supervisors on an acknowledged, open live call. The grant expires in one minute and permits joining the selected room, subscribing and publishing microphone audio. Issuance preserves the acknowledged state.

## Staff audio and recovery, 10 December

A live acknowledgement claims the escalation for the authenticated staff session. The room grant is bound to a fresh attempt. Both browsers measure increasing inbound audio RTP counts on the intended remote track with active playback and report receipt under that attempt. The server checks each session, serializes reports, and emits one connected event when both arrive. Packet flow does not establish that a human heard the words. Either side can report missing audio.

The prototype opens a visible supervisor fallback after 60 seconds without acceptance, 60 seconds after acceptance without a grant, or 30 seconds without two-way evidence after a grant. The client also monitors audio loss. These are demo defaults pending hospital approval. A dropped connection, a callback preference and reconciled bookings remain visible to staff. The backup route is the synthetic supervisor queue.
