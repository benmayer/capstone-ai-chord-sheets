# Opportunities and risks of AI for Chleo's guitar-lesson platform

*November 2026. Evidence is drawn from [`sector_research.md`](sector_research.md) and the full report in [`sources/`](sources/).*

The best opportunities use AI to make existing work faster (transcription) and to close a feature gap (playing feedback). The biggest risks are accuracy, freelancer trust and licensing.

## Opportunities

| # | Opportunity | Evidence | Value for Chleo | Fit for a 40-person company |
| --- | --- | --- | --- | --- |
| O1 | **AI-drafted chord + lyric sheets**, reviewed by freelancers | Ultimate Guitar and Songsterr already generate chords/tabs with AI; industry is moving to "AI generates, humans curate" | Lower cost per sheet, more songs per month from the same 20 freelancers | High: no new hires, uses existing review skills |
| O2 | **AI practice coach**: the app listens and flags missed chord changes | Yousician, UG Practice Mode and Deplike offer it; Chleo does not | Feature parity; premium tier; targets the 90% first-year quit rate | High: reuses the chord model from O1 |
| O3 | **Difficulty grading** of the catalogue | Chord types, changes per minute and tempo are already output by O1 | Better course structure and song recommendations | Medium: small add-on to O1 |
| O4 | **Fine-tuning on own corrections** | Every freelancer correction is a labelled example | Model improves on Chleo's catalogue over time; a data advantage competitors lack | Medium: pilot phase only |
| O5 | **Transparent AI as a selling point** | No competitor publishes accuracy or outcome data | Confidence scores and traces answer Chleo's fear and can be shown to learners | High: comes free with the monitoring setup |

## Risks

Likelihood and impact on a 1–5 scale (5 = highest).

| # | Risk | Category | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- | --- | --- |
| R1 | Chord accuracy on full band mixes is too low to save time | Technical | 4 | 4 | Measure on GuitarSet first; human review by design; flag low-confidence chords; go/no-go gate in the pilot |
| R2 | Freelancers see AI as a threat and resist | Operational / ethical | 3 | 4 | Position as a drafting tool; involve 3–4 freelancers in the pilot; share the time saved |
| R3 | AI-generated sheets raise new licensing questions with publishers | Regulatory | 2 | 5 | Process only licensed songs; check existing licence terms cover derived sheets; legal review before rollout |
| R4 | Student practice recordings create GDPR exposure | Regulatory | 3 | 3 | Consent, short retention, deletion on request, processing in the EU where possible |
| R5 | Correction logs turn into freelancer performance monitoring | Ethical / regulatory | 2 | 3 | Limit purpose to model improvement; aggregate data; document in the DPIA |
| R6 | API price changes or vendor lock-in (Whisper, LLM) | Operational | 3 | 2 | Open-source models run locally as fallback; costs tracked per song |
| R7 | Practice coach gives wrong feedback and frustrates learners | Technical | 3 | 3 | Show confidence; "not sure" instead of a false error; beta with a small learner group |
| R8 | AI tools become a commodity, so the feature alone wins no customers | Market | 4 | 2 | Compete on reviewed accuracy and lessons, not on the AI itself |

## Out of scope

Tab and melody transcription, generating new music, and processing songs the company has no licence for.
