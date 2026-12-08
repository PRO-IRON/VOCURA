# Vocura business model

**Draft for team review · 7 December 2026.** The pricing structure is a pitch hypothesis. The business researcher owns competitor evidence, cost assumptions and the eventual pricing proposal.

## Customer and offer

Start with private multispecialty or mid-size hospitals and clinic chains with high outpatient call volume. The operations head or hospital management is the likely buyer. Front-desk supervisors and IT evaluate workflow fit and integration. Begin in one outpatient department with a measured baseline, then run supervised booking and rescheduling. Present verified pilot outcomes before proposing a paid branch rollout.

The package proposed in slide 4 includes a monthly fee per facility or branch for voice operations and the staff console, an allowance with usage charges above it, and a one-time deployment or integration fee. Proactive outreach, additional channels or languages, and enterprise deployments are optional paid extensions. Pitch and pilot proposal: `RESOURCES/CODERED.pptx` (local archive, not in this repo).

## Competitor and buyer research

The researcher should collect at least one comparable hospital voice agent, one general voice agent offering and the buyer’s current front-desk baseline. Existing pitch leads can seed the comparison. Record equivalence before comparing fees.

| Record for each offer | Detail |
|---|---|
| Evidence | Product, plan, source URL or dated quote, date, geography and currency/tax treatment. |
| What gets billed | Per minute, per call, subscription or quote. Define billed time, rounding, included minutes, overage and usage minimums. |
| What is included | Telephony, supported languages, booking or HIS integration, staff dashboard, human routing, concurrency and support. |
| Comparable bill | Setup reported separately. Calculate the monthly cost at the same low, expected and peak connected-minute assumptions. Mark unavailable prices as quote required. |

For the pilot, record baseline routed call volume, completed bookings, average handling time and staff time per request. Compare these with verified completion, transfer quality and observed integration/support effort during supervised operation.

## Model pricing after engineering measurements

| Input owner | Evidence for the business researcher |
|---|---|
| Voice and evaluation | Connected minutes, billed ASR duration, TTS billable usage per journey, call-length distribution and peak concurrency. |
| Backend and safety | Hosting and database costs, local inference capacity and operating cost, telephony/transfer assumptions and integration effort. |
| Frontend and integration | Staff training and onboarding effort, ongoing support tasks and dashboard usage during the pilot. |

Calculate **variable cost per connected minute** as total usage-based serving cost divided by connected minutes. Then model monthly revenue as facility fee + metered overage + recurring add-ons. Estimate monthly contribution by subtracting usage cost and recurring branch-specific operating cost. Keep setup revenue and integration effort separate so they cannot make a weak recurring package look profitable. Test low, expected and peak usage and account for call-volume variability.

The price decision needs verified comparable plans, measured cost inputs and buyer feedback on the pilot offer. Record a recommended package, assumptions, expected recurring contribution and conditions for revisiting price. Use the Round 1 research leads (`RESOURCES/Round1_PPT_Content.md`, local archive) with source and date checks.
