# ROI and risk assessment

*Round 2, December 2026. Every number comes from `cost_estimation/cost_model.py` (re-run it after changing an assumption; full tables in `cost_estimation/cost_analysis.md`). Scope: use case 1, AI-drafted chord and lyric sheets.*

## Bottom line for Chleo

- **Expected case: €22,650 upfront, break-even in month 7, ROI 120% after 12 months and 347% after 36.**
- The saving comes from freelancer time: a sheet takes 43 min to review instead of 90 min to transcribe. AI running costs are about €0.03 per sheet, under 1% of the saving.
- **The risk is accuracy, not cost.** If the AI does badly, review saves only 8% of the time and the project never pays back. That is why the money is staged: a 6-week pilot ends in a go / no-go decision in week 13, before rollout.

## 1. Costs

### Upfront (one-off)

| Item | Pessimistic | Expected | Optimistic |
| --- | --- | --- | --- |
| Build: 22 / 30 / 40 person-days × €400 / €500 / €650 | €26,000 | **€15,000** | €8,800 |
| Evaluation set: 50 catalogue songs labelled by freelancers | €1,875 | **€1,875** | €1,875 |
| Legal and compliance (DPAs, AI Act, GDPR check) | €3,500 | **€2,000** | €1,000 |
| Contingency (25 / 20 / 15%) | €7,844 | **€3,775** | €1,751 |
| **Total upfront** | €39,219 | **€22,650** | €13,426 |

The build (30 days, expected): discovery 3, pipeline service 8, review tool 6, CMS / n8n integration 4, evaluation on Chleo's catalogue + monitoring 4, pilot support and training 5.

### Ongoing

| Item | Pessimistic | Expected | Optimistic | Basis |
| --- | --- | --- | --- | --- |
| GPU per sheet (Modal L4) | €0.06 | **€0.03** | €0.005 | Measured: €0.004 back to back, €0.045 for a song sent alone |
| LLM per sheet (section labels) | €0.01 | **€0.005** | €0.001 | Measured: ~500 tokens in, ~50 out |
| Hosting and tools per month (n8n share, monitoring) | €120 | **€60** | €30 | Modal has no fixed fee |
| Maintenance after rollout | 3 days/month (€1,950) | **2 days/month (€1,000)** | 1 day/month (€400) | Model and dependency updates, monitoring review, support |
| **Ongoing, per month at 400 sheets** | ~€2,100 | **~€1,075** | ~€430 | |

Maintenance is the largest ongoing cost. Hosting and AI together are about €75 a month in the expected case.

## 2. Value

| | Pessimistic | Expected | Optimistic |
| --- | --- | --- | --- |
| Review time per sheet (manual: 90 min) | 83 min | **43 min** | 23 min |
| Time saved | 8% | **52%** | 75% |
| Cost per sheet (manual: €37.50) | €34.61 | **€18.08** | €9.56 |
| Net saving per month at full adoption (after hosting) | €1,037 | **€7,709** | €11,147 |
| Capacity with the same 20 freelancers | 1.1× | **2.1×** | 3.9× |

Review time is built from measured error rates, not guessed: 101 chords and 245 words per song, the chord error rate from the GuitarSet benchmark, and the Whisper word error rate (0.28) from the 12-song lyrics benchmark.

**Not counted, but real:** with 2.1× capacity Chleo can grow the catalogue instead of cutting hours. More songs supports retention, the sector's biggest lever (about 90% of beginners quit within a year). We don't put a number on it: no player publishes retention data, so the pilot would have to measure it.

## 3. ROI over 12 and 36 months

`ROI = net benefit / total cost × 100`, where net benefit = value − total cost, and total cost = upfront + running + maintenance over the period.

The savings follow the timeline: nothing during discovery and build (weeks 1–6), 3 of 20 freelancers during the pilot (weeks 7–13), a 4-week rollout ramp, then the full saving from week 18.

| | Pessimistic | Expected | Optimistic |
| --- | --- | --- | --- |
| **12 months:** value | €10,546 | **€69,242** | €99,452 |
| total cost | €56,492 | **€31,488** | €16,997 |
| net benefit | −€45,946 | **€37,753** | €82,455 |
| **ROI, 12 months** | **−81%** | **120%** | **485%** |
| **36 months:** value | €38,996 | **€256,042** | €367,752 |
| total cost | €106,844 | **€57,264** | €27,374 |
| net benefit | −€67,848 | **€198,777** | €340,377 |
| **ROI, 36 months** | **−64%** | **347%** | **1,243%** |

### Break-even

| | Pessimistic | Expected | Optimistic |
| --- | --- | --- | --- |
| Payback at full adoption (upfront ÷ monthly saving) | 38 months | **2.9 months** | 1.2 months |
| Break-even including ramp-up (cumulative value ≥ cumulative cost) | not within 5 years | **month 7** | month 5 |

**The go / no-go gate caps the downside.** In the pessimistic case the pilot shows a review saving of about 8%, far below the 50% target, so the project stops in week 13. The loss is then the upfront cost already spent (about €39,000 pessimistic, €23,000 expected), not the 36-month figure. A cheaper early check reduces this further: measuring the AI on 10 hand-labelled catalogue songs in week 2 shows most of the accuracy risk before the build money is spent.

### Sensitivity: business inputs (expected AI performance)

Net saving per year / payback at full adoption:

| Manual time per sheet | €15/h | €25/h | €45/h |
| --- | --- | --- | --- |
| 1 h | €19,152 / 13.3 mo | €32,512 / 8.1 mo | €59,232 / 4.7 mo |
| 1.5 h | €55,152 / 4.7 mo | **€92,512 / 2.9 mo** | €167,232 / 1.8 mo |
| 2 h | €91,152 / 2.9 mo | €152,512 / 1.8 mo | €275,232 / 1.1 mo |

Even at the worst combination (1 h per sheet, €15/h), expected AI performance pays back in about a year. **The business case depends more on the AI's accuracy than on Chleo's inputs.**

## 4. Assumptions

| Assumption | Expected (range) | Source | Confidence |
| --- | --- | --- | --- |
| Manual time per sheet | 1.5 h (1–2 h) | Chleo's estimate | Medium: measured on 10 songs in discovery |
| Freelancer rate | €25/h (€15–45) | Marketplace research: Upwork $14–56/h, forums $15–100/h | Medium |
| Sheets per month | 400 | 20 freelancers × 20 sheets | **Low: to validate with Chleo**; scales the saving linearly |
| Chord error rate on catalogue songs | 15% (10–25%) | GuitarSet: 0.90 accuracy on pop / rock, 0.76 overall; full band mixes are harder | Medium: 10 hand-labelled full mixes pending |
| Lyric word error rate | 0.28 (0.20–0.35) | Measured: 12 songs, 4 languages, Whisper medium + Demucs | Medium: small sample |
| Listen-through per sheet | 8 min (6–10) | One full listen + spot checks; the flag catches only 25% of errors, so nobody skips the listen | Medium |
| Minutes per fix | 1.0 per chord, 0.25 per word | Assumption | Low: the pilot measures it |
| GPU cost per sheet | €0.03 (€0.005–0.06) | Measured on Modal, 2026-11-28 | High |
| LLM cost per sheet | €0.005 | Measured token counts | High |
| Build effort | 30 person-days at €500 | Task breakdown above | Medium |
| Maintenance | 2 person-days a month after rollout | Assumption | Medium |
| Contingency | 20% | Standard buffer | |
| Adoption ramp | 0% build, 15% pilot, 4-week ramp | `cost_estimation/timeline_estimate.md` | Medium |

**Not included:** publisher licence fees (paid with or without AI); fine-tuning on freelancer corrections (a later step); the practice coach (use case 2); possible extra licence fees for AI-derived sheets (risk R3).

## 5. Risk matrix

Likelihood and impact on a 1–5 scale; score = likelihood × impact. **High: 12 or more.**

| # | Risk | Category | L | I | Score | Mitigation | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1 | **Chord accuracy on full band mixes is too low to save time** (GuitarSet is solo guitar; jazz and funk score 0.58–0.67) | Technical | 4 | 4 | **16** | Measure on 10 hand-labelled catalogue songs in week 2; pilot gate at ≥ 50% time saved; fall back to the styles where it works (pop, rock, singer-songwriter) | Tech lead |
| R2 | **Freelancers see the AI as a threat** and resist, or leave | Operational / ethical | 3 | 4 | **12** | Position as a drafting tool; 3 freelancers co-design the pilot; use the saving to publish more songs, not to cut freelancers; agree on pay per sheet vs per hour before the pilot | Chleo |
| R3 | **Publisher licences don't cover AI-drafted sheets**, or the chord model's training data forbids commercial use (one secondary source says BTC's annotations are non-commercial) | Regulatory / legal | 3 | 5 | **15** | Legal check of licence terms in discovery (week 1); verify BTC's dataset terms; if blocked, retrain on licence-clean data (Chleo's own reviewed sheets) or switch model | Chleo + legal |
| R4 | **Reviewers trust the AI too much** (automation bias): they accept unflagged chords without listening, so errors reach learners | Ethical / technical | 3 | 4 | **12** | The flag catches only 25% of errors, so the editor asks for a full listen; spot checks by a senior transcriber; accuracy after review is a gate KPI | Content lead |
| R5 | **Review data turns into performance monitoring**: the editor's review timer and correction logs could be used to rate freelancers | Ethical / regulatory (GDPR) | 2 | 3 | 6 | Purpose limited to process measurement and model improvement; report aggregates, not individuals; documented in the GDPR assessment | Chleo |
| R6 | **Data residency**: on the current Modal plan GPU compute isn't pinned to the EU | Regulatory (GDPR) | 2 | 3 | 6 | Catalogue audio isn't personal data, so the POC is fine. Production: Modal paid plan with an EU pin (+15%) or Scaleway (EU-owned, same container) | Tech lead |
| R7 | **The LLM invents lyrics** when merging the two lyric transcripts (decision D3) | Technical / ethical | 2 | 3 | 6 | Prompt allows only heard words; every word not found in either transcript is flagged for the reviewer; guardrail checks it in code | Tech lead |
| R8 | **Vendor or price change** (Modal, OpenAI, LangSmith) | Operational | 3 | 2 | 6 | Open-source models in a portable container (runs on Scaleway or RunPod too); the LLM is optional and switchable (Claude ready); AI costs are under 1% of the saving | Tech lead |
| R9 | **Cold starts**: the first song after a quiet period waits minutes for a GPU | Operational | 4 | 1 | 4 | Fine for production (sheets are reviewed later); warm the service before demos; memory snapshots or a smaller image later | Tech lead |
| R10 | **AI chords become a commodity**, so the feature alone wins no customers | Market | 4 | 2 | 8 | Compete on reviewed accuracy and the lessons, not the AI; the saving funds catalogue growth | Chleo |

**The three highest risks (R1, R3, R2) are each tested before the rollout money is spent:** R1 by the week-2 accuracy check and the pilot gate, R3 by the legal check in week 1, R2 by involving freelancers in the pilot and measuring their acceptance as a gate KPI.

Compliance detail: `compliance/eu_ai_act_compliance.md`, `compliance/gdpr_documentation.md`.
