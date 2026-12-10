# Vocura

Vocura is a voice-first hospital operations assistant for CodeRed ’26, Cassette Labs PS 01. It supports the administrative patient journey from registration through follow-up and routes potential clinical risk to hospital staff.

The synthetic prototype includes a FastAPI turn handler, PostgreSQL migrations and seed, a React patient and staff UI, and a LiveKit worker entry point. [Project state](docs/review-drafts/PROJECT_STATE.md) records verified behavior and open gates.

## Run locally

With Docker Compose, copy `.env.example` to `.env`. Set the PostgreSQL password and service token to distinct local values. Use a URL-safe PostgreSQL password and configure one distinct staff token per synthetic role you need. Enable `VOCURA_FIXTURE_SELF_VERIFICATION=1` to run the synthetic returning-caller flows.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open `http://127.0.0.1:5173/`. For the staff console, sign in with a configured staff token. For a new booking, say `new patient registration`, `name Demo Caller`, then provide a synthetic number in the `000000NNNN` range and a date of birth in `YYYY-MM-DD` format. The existing demo record is `0000000001` / `1990-01-01`. The same synthetic database supports both journeys.

For live calls, the worker transcribes locally with multilingual Whisper Small and speaks with Piper. Prepare the models once with `python services/voice/prepare_models.py`; the default speech path requires no paid service or API key.

See the [demo runbook](docs/DEMO_RUNBOOK.md) for native Windows startup, evaluation commands, and live-mode dependencies.

## Build references

These repo-local documents are canonical. A fresh clone needs nothing outside this repository.

- [Product requirements (PRD)](docs/review-drafts/PRD.md)
- [Technical requirements (TRD)](docs/review-drafts/TRD.md), including the state, tool, handoff, knowledge and event inventories
- [Build sequence and exit checks](docs/review-drafts/BUILD_SEQUENCE.md)
- [Build plan and ownership](docs/BUILD_PLAN.md)
- [Integration contract](docs/INTEGRATION.md)
- [Evaluation index and scenario matrix](docs/EVALUATION.md)
- [Demo runbook](docs/DEMO_RUNBOOK.md)
- [Project state](docs/review-drafts/PROJECT_STATE.md)
- [UI/UX specification](docs/UI_UX.md)
- [Product brief](docs/PRODUCT_BRIEF.md)
- [Documentation review notes](docs/review-drafts/README.md) and [business model draft](docs/review-drafts/BUSINESS_MODEL.md)

Pitch decks, diagrams and the archived UI mockup stay in the team's local `RESOURCES/` archive and are optional background.
