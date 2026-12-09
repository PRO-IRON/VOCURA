# Vocura product brief

Vocura is a voice receptionist for hospitals and clinics. It helps patients book and change appointments, prepare for visits, check queue and administrative status, and log follow-up requests. It gives staff a shared view of the call and its tool outcomes. The prototype uses a fictional facility and synthetic patients.

Patients start a browser call in English, Hindi or Hinglish. Vocura asks for verification before attaching a past journey or opening a protected record, confirms critical details before writing, and answers hospital-policy questions from versioned content. An urgent or clinical turn interrupts the administrative flow and alerts staff. Staff acceptance and connection have separate states.

The [architecture diagram](review-drafts/TRD.md#turn-and-escalation-flow) shows how the LiveKit room and Sarvam speech services reach the deterministic FastAPI orchestrator. Local Qwen can propose intent and urgency. PostgreSQL records authoritative state and audit events for the staff console.

The deployment proposals are a clinic SaaS service or a private deployment for hospital networks. A pilot would begin in shadow mode, then move to staff-assisted operations and approved hospital-system adapters. Before using real patient data, the team needs to agree on identity and delegation policy, role access, retention, clinical wording, routing, and live takeover evidence. Buyer demand, pricing and operating cost are unmeasured.

The [demo runbook](DEMO_RUNBOOK.md) describes the journey demonstrations. The [evaluation index](EVALUATION.md) tracks evidence against the eight challenge requirements.
