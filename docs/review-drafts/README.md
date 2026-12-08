# Vocura documentation review

**Status: canonical baseline · drafted 7 December 2026, updated 8 December 2026. Implementation authorized by Prashanth.** The PRD, TRD, build sequence and project state in this folder are the canonical repo-local versions. They import the inventories and rules they need from the archived detailed PRD and TRD, which are no longer required references. Acceptance cases live in the [evaluation index](../EVALUATION.md).

| Draft | What to review |
|---|---|
| [PRD](PRD.md) | Prototype scope, personas, acceptance and official deliverables |
| [TRD](TRD.md) | Pitch stack, voice and workflow boundaries, validation gates |
| [Business Model](BUSINESS_MODEL.md) | Pilot, competitor research, cost model and pricing decision |
| [Project State](PROJECT_STATE.md) | Dated evidence, owners and open decisions |
| [Build Sequence](BUILD_SEQUENCE.md) | Proposed repository skeleton, build order and exit checks |

## Source and review record

Claude Code drafted a peer review from a curated summary of the source materials. Codex inspected the PowerPoint text, the embedded process diagram on slide 5, and the supporting project references, then reconciled Claude’s findings with those sources. Claude’s run used the summary as its input and returned drafts in text. Codex saved the reviewed drafts here.

Paths under `RESOURCES/` are local archive files outside this repository; a fresh clone does not contain them.

| Source | How it was used |
|---|---|
| [Official problem statement](https://www.codered26.xyz/tracks/track-2/problems/ps-1) | Challenge scope, three specified demos, six deliverables, language minimum, evaluation requirements and judging weights. |
| CODERED.pptx (`RESOURCES/CODERED.pptx`), slides 2–5 | Primary team source for journeys, stack and workflow. Slide 4 supplies the commercial proposal and pilot sequence. |
| Later named deck (`RESOURCES/CODERED (2).pptx`) and matching pitch PDF (`RESOURCES/casette_labs_ice-creambrownie.pdf`) | Confirmed Vocura’s product name and corroborated the pitch stack and journey slides. The old versions, slide experiments and template provide historical context. |
| Resource index (`RESOURCES/README.md`), architecture decision (`RESOURCES/Autonomous_Hospital_Receptionist_Revised_Architecture_Qwen_Ollama.md`), source brief (`RESOURCES/Autonomous_Hospital_Receptionist_Claude_Source_Brief.md`) | Cross-checked the Qwen/Ollama diagrams and report, notes and rehearsal materials. Older Gemini/Pipecat designs serve as background. |
| Evaluation matrix (`RESOURCES/Evaluation_and_Traceability.md`, now imported as [EVALUATION.md](../EVALUATION.md)), [integration handoff](../INTEGRATION.md), [UI/UX spec](../UI_UX.md), OpenClinic comparison (`RESOURCES/Repo_Comparison_01_OpenClinic.md`) | Carried forward test IDs, service contracts, failure states, captions and dashboard expectations. OpenClinic supplies comparative ideas. |
| Round 1 notes (`RESOURCES/Round1_PPT_Content.md`) and slide 4 market artwork | Lead list for the business researcher. Verify market definitions, price units, dates and sources before citing figures. |

## Corrections and open decisions

- **Journey count.** The official deliverable requires at least three demos and specifies new booking, returning reschedule/prep and urgent escalation. Vocura adds D to show visit-day support and post-visit follow-up. Follow-up is prototype scope and proactive outbound outreach is optional. [Official brief](https://www.codered26.xyz/tracks/track-2/problems/ps-1)
- **Slide 3 configuration.** The local OpenAI-compatible endpoint is `http://localhost:11434/v1` and the catalog tag is `qwen3.5:4b`. These correct the port and plus-sign tag in the slide. Installed model behavior and its runtime address from the API host still need a benchmark. [Ollama compatibility docs](https://docs.ollama.com/api/openai-compatibility) · [Ollama model catalog](https://ollama.com/library/qwen3.5:4b)
- **Speech adapter.** The pitch names Sarvam Saaras and Bulbul. Check the chosen Python LiveKit plugin release against the streaming endpoint and options before pinning. The prose integration guide and Python API reference describe different realtime defaults. Benchmark the actual installed route in English, Hindi and Hinglish. [LiveKit guide](https://docs.livekit.io/agents/models/stt/sarvam/) · [Python API reference](https://docs.livekit.io/reference/python/livekit/plugins/sarvam/index.html) · [Sarvam realtime docs](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming)
- **Staff handoff.** Slide 5 shows acknowledgement on the path to handoff. Demo status and audit must distinguish queue arrival, staff acceptance and a connected voice channel.
- **Approval.** Updated 8 December 2026: the repo (`PRO-IRON/VOCURA`) and the backend/integration owner (Prashanth) are confirmed. The team still needs to record the frontend and voice/evaluation owner names and confirm demo-host/provider setup, synthetic verification and proxy policy, fallback wording, and pricing evidence. Use the organiser’s team communication for evaluation logistics. [Official CodeRed site](https://www.codered26.xyz/)
