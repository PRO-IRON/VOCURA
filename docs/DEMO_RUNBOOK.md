# Demo runbook

The local synthetic build uses PostgreSQL for both fixture and voice turns. The [evaluation index](EVALUATION.md) records which checks have been exercised and which need the demo host.

## Startup

With Docker, configure `.env` as described in the [README](../README.md), then run `docker compose up --build`. The web UI is at `http://127.0.0.1:5173/`, and the API health check is `/healthz`. Compose starts the seed after PostgreSQL is healthy. The seed creates 20 synthetic patients, six departments, 12 doctors, slots for five departments, and three mock visit records. ENT is the no-availability fixture. Re-running the seed adds missing fixtures without overwriting existing records.

### Native Windows

Create a dedicated PostgreSQL database for synthetic records and set `DATABASE_URL` for that database. Configure `VOCURA_SERVICE_TOKEN`, `VOCURA_FIXTURE_FRONT_DESK_TOKEN`, `VOCURA_FIXTURE_NURSE_TOKEN` and `VOCURA_FIXTURE_SUPERVISOR_TOKEN` with distinct local credentials. Leave the default `VOCURA_MODE=fixture` and set `VOCURA_FIXTURE_SELF_VERIFICATION=1` for evaluation of returning callers.

```powershell
python -m venv .venv
& .venv\Scripts\python.exe -m pip install -r services\api\requirements.txt
$env:PYTHONPATH='services\api'
& .venv\Scripts\python.exe -m vocura.seed
& .venv\Scripts\python.exe -m uvicorn vocura.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal, use `npm.cmd --prefix apps/web ci`, then `npm.cmd --prefix apps/web run dev`. If the API uses another port, set `VOCURA_API_PROXY` to its origin before starting Vite.

From a terminal with the same environment, run `python eval/run.py --output .runtime/fixture-eval.json` for the fixture suite and `python eval/restart.py --output .runtime/restart-eval.json` for the process restart checks. Use the API environment’s Python and create `.runtime/` first. The fixture suite returns a failing exit code if any case fails. For the voice worker, the entry point is `python services/voice/agent.py start` after installing `services/voice/requirements.txt`.

### Live demo host

The default worker transcribes with multilingual Whisper Small through faster-whisper on the CPU. Piper speaks the English and Hindi replies locally. From the repository root, run `python services/voice/prepare_models.py` once to prepare both in the ignored `.runtime/speech-models` directory. Native and Compose workers use `VOCURA_STT_PROVIDER=local`. The default sends audio to your LiveKit deployment and transcribes it on the worker, with no speech API key or usage fee. Captions appear after a pause while the worker decodes the completed speech segment. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [Whisper Small model](https://huggingface.co/Systran/faster-whisper-small)

The Hindi Piper Pratham model card lists a noncommercial dataset license. Review voice licensing before commercial deployment. [Hindi voice model card](https://huggingface.co/rhasspy/piper-voices/blob/main/hi/hi_IN/pratham/medium/MODEL_CARD)

For a deliberate cloud streaming run, set `VOCURA_STT_PROVIDER=sarvam` and `SARVAM_API_KEY` in the ignored project-root `.env`. Model preparation accepts `--piper-only` for this configuration. Sarvam receives the audio and meters transcription. [Sarvam pricing](https://docs.sarvam.ai/api/getting-started/pricing)

Configure `LIVEKIT_URL`, `LIVEKIT_PUBLIC_URL` if the browser needs a different endpoint, and the LiveKit API credentials. Start the named LiveKit worker in the `live` Compose profile and set `VOCURA_MODE=live`. Use `ollama pull qwen3.5:4b` on the model host and confirm the model appears at `/v1/models` from the API runtime. For a synthetic staff demo, set `VOCURA_SYNTHETIC_STAFF_IN_LIVE=1` and provide role tokens. [LiveKit local deployment](https://docs.livekit.io/transport/self-hosting/local/) · [Ollama model tag](https://ollama.com/library/qwen3.5:4b) · [Ollama API](https://docs.ollama.com/api/openai-compatibility)

On the native Windows demo host, keep the LiveKit signaling endpoint on loopback. Include the host's active private network interface among the RTC media candidates. The native worker on this PC timed out during ICE negotiation with a loopback-only candidate list. If the host's private IP changes, update the advertised media address and restart the local LiveKit server.

Run V-01 in English, V-02 in Hindi and V-03 for within-turn Hinglish. Capture endpoint, version, timestamps and mode for each run. For staff takeover, exercise both directions of audio and the unanswered route using the [prototype deadlines](INTEGRATION.md#staff-audio-and-recovery-10-december). The configured phrase templates and clinical governance are still pending for deployment with real callers.

## Journeys

| Run | Proof | Acceptance cases |
|---|---|---|
| A · New booking | Register, correct a detail by barge-in, confirm a returned slot, commit once, read back the confirmation and notification status independently. | T01, T05, T08, T44, T52, T53, T73, TL-02, TL-03, V-01 |
| B · Returning/resume | Hindi caller's call drops; a new call ID rejects unverified resume; after reverification the caller resumes at the saved step, changes slot and receives sourced preparation information. | T17, T21, T48–T50, T69, C-01, V-02 |
| C · Urgent handoff | Stop mid-flow in the same turn; staff see summary, permitted fields, urgency and reason; staff acknowledge and join the call with two-way audio. Separate runs show an accepted-but-failed connection and a failed transfer with fallback. | T47, T54, T63–T65, S-PREC-01, S-URG-01, H-01, H-02, H-03 |
| D · Visit day/follow-up | Verify before queue/bill/report status, ground a location answer, refuse to interpret a report, handle a post-visit follow-up. Outbound automation is optional. | T23–T28, T70 |

**If D's recording is shortened,** queue, billing and report status still need their [tool coverage](EVALUATION.md#4-tool-coverage) evidence (T24–T28) through the same turn handler. Direct clinical-advice refusals (S-CLIN-01–S-CLIN-03) and the dashboard run (D-08, D-09) are recorded alongside the journeys.

## Failure branches

Use `PUT /internal/fixture/faults` as described in the [adapter contract](INTEGRATION.md#implemented-adapter-endpoints) for scheduler timeout (T52), notification failure (T53), queue service down (T25) and escalation delivery failure (T54). The accepted-but-failed browser audio exercise still needs the live transport. The fixture endpoint verifies persistence and staff status transitions for that failure branch.
