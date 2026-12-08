# Vocura repository instructions

Implementation was authorized by Prashanth on 8 December 2026. Prashanth owns backend and integration; the frontend and voice/evaluation owners are listed in the [build plan](docs/BUILD_PLAN.md#ownership).

## Before you change anything

Start with the [README](README.md) reading list, the [build plan](docs/BUILD_PLAN.md) and the [evaluation index](docs/EVALUATION.md). Read the [UI and interaction spec](docs/UI_UX.md) and [integration contract](docs/INTEGRATION.md) before changing a shared surface.

- Check the ownership table and actual workspace changes before writing. Record the files or directories you are editing and your latest verification under [claims and handoffs](docs/BUILD_PLAN.md#claims-and-handoffs). Coordinate changes to shared interfaces with the other owner before editing both sides.
- Use synthetic callers and records. Keep caller verification, workflow changes, tool execution and safety precedence server-side. A handoff request, queue delivery, staff acknowledgement and connection are distinct events.
- Exercise the real orchestrator through its entry points before recording functional, voice, safety or latency results. Update the affected requirement rows and scenario evidence in the [evaluation index](docs/EVALUATION.md) when behavior changes. A planned test is not a result.
- All eight challenge requirements are required. A deadline cut may shorten a demo recording, never a required feature or its evidence.

## Source control

This folder is the canonical checkout of `https://github.com/PRO-IRON/VOCURA.git`. Use a separate branch or worktree for concurrent implementation. Never commit secrets or `.env` files.
