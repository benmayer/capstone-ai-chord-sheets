# Strategic deployment and commercialisation plan

*Round 2, December 2026. Numbers from `cost_estimation/cost_model.py` (`roi_risk_assessment.md`). Compliance: `compliance/`. Scope: use case 1 as an internal tool first. The tool for musicians and the practice coach are later stages.*

## Bottom line for Chleo

- **Start internal, prove it, then sell it.** The tool first cuts Chleo's own transcription cost (expected €7.7k a month). Once it is refined on Chleo's catalogue, the same tool can be sold to musicians.
- **One decision point limits the risk:** a 6-week pilot with 3 freelancers ends in a go / no-go decision in week 13. Rollout money is only spent if review is at least 50% faster and accuracy is unchanged.
- **About 4 months from kick-off to all 20 freelancers** (17 weeks); break-even in month 7 (expected case).

## 1. Phases

```
 POC (done)  ─▶  Discovery + build  ─▶  PILOT  ─▶  GATE  ─▶  Full deployment  ─▶  Scale
 Round 1–2       weeks 1–6              7–12       13         14–17                 month 5+
 POC + MVP       EU hosting, CMS,       3 free-    go /       all 20 freelancers    model refined on corrections,
 on public data  catalogue test         lancers,   no-go                            then: tool for musicians,
                                        ~100 songs                                  practice coach
```

| Phase | When | What happens | Exit criterion |
| --- | --- | --- | --- |
| **0. POC + MVP** | Done (Round 1–2) | POC: n8n workflow. MVP: web app on Modal (upload, GPU pipeline, review editor, export). LangSmith monitoring; benchmarks on public data | Chleo agrees to discovery |
| **1. Discovery** | Weeks 1–2 | Map today's workflow and CMS; **measure today's time per sheet on 10 songs**; **run the AI on 10 hand-labelled catalogue songs**; legal check of publisher licences and BTC's training-data terms; sign DPAs | Accuracy on catalogue songs good enough to expect ≥ 50% saving; no licence blocker |
| **2. Build** | Weeks 3–6 | Move production to EU hosting (Scaleway, Paris); connect the web app to the CMS; reviews saved centrally; "AI-drafted, reviewed" label; evaluation on 50 catalogue songs; AI literacy session | 50-song evaluation done; pilot freelancers trained |
| **3. Pilot** | Weeks 7–12 | 3 freelancers draft and review ~100 songs in the editor; weekly check-in; senior transcriber spot-checks | Pilot KPIs measured (section 4) |
| **4. Go / no-go** | Week 13 | Chleo decides on the KPIs: go, go for some styles only, or stop | Decision recorded |
| **5. Full deployment** | Weeks 14–17 | All 20 freelancers, in two waves of 8–9; monitoring dashboard; correction log running | 20 freelancers active; KPIs hold at full volume |
| **6. Scale** | Month 5 onwards | Tune the flag threshold and section prompt; fine-tune the chord model on freelancer corrections (if the licence check allows); then the external tool and the practice coach (section 6) | Each add-on has its own business case and compliance check |

## 2. Timeline and milestones

Example dates for a kick-off on 11 January 2027.

| Milestone | Week | Date (example) | Owner |
| --- | --- | --- | --- |
| Kick-off; legal check started | 1 | 11 Jan 2027 | Chleo |
| Today's time per sheet measured (10 songs) | 2 | 22 Jan | Content lead |
| AI accuracy on 10 catalogue songs: early warning | 2 | 22 Jan | Tech lead |
| Licence and DPA sign-off | 4 | 5 Feb | Chleo + legal |
| EU hosting live; CMS connected | 6 | 19 Feb | Tech lead |
| Pilot starts (3 freelancers) | 7 | 22 Feb | Content lead |
| Pilot mid-point review | 10 | 15 Mar | All |
| **Go / no-go decision** | **13** | **5 Apr** | **Chleo** |
| Rollout wave 1 (8–9 freelancers) | 14 | 12 Apr | Content lead |
| Rollout wave 2 (all 20) | 16 | 26 Apr | Content lead |
| Full deployment review | 17 | 3 May | Chleo |
| Break-even (expected, cumulative) | month 7 | Jul 2027 | |

## 3. Go-to-market

### Stage A: internal tool (now)

The first "market" is inside the company: the buyer is Chleo, the users are the freelancers.

| Item | Detail |
| --- | --- |
| Buyer | Chleo (budget owner) |
| Users | 20 freelance transcribers, content team |
| Channel | Pilot with 3 freelancers who help shape the editor, then two rollout waves |
| Price | Internal: €22,650 upfront, ~€1,075 a month to run (mostly maintenance) |
| Differentiator vs. buying a tool | No off-the-shelf tool produces reviewed, licensed sheets in Chleo's format. AI chord sites (Ultimate Guitar, Chordify) are fast but rough and not built for a review workflow |
| Adoption message to freelancers | "The AI drafts, you decide." The saving goes into more songs, not fewer freelancers |

### Stage B: a tool for musicians (once refined, month 12+)

| Item | Detail |
| --- | --- |
| Buyers | Hobby and semi-pro guitarists who want chords for songs they play; guitar teachers preparing lessons; cover and church bands; songwriters transcribing their own songs |
| Channel | Chleo's own learners first (in-app offer, newsletter), then guitar teachers and YouTube guitar creators as partners, then plugin marketplaces |
| Pricing (to test) | Free: 3 songs a month. Pro: **€6.99/month or €59/year** for 30 songs. Teachers: €12.99/month with sharing to students. Comparison: Chordify £3–6/month, Klangio Transcription Studio $8.49/month, Ultimate Guitar Pro $9.99/month; education apps' median monthly price is $9.99 |
| Differentiator | **Draft you can trust and fix:** every chord has a confidence score, unsure chords are highlighted, and the on-the-beat editor makes fixing them quick. Exports to ChordPro. Competitors show one answer with no sign of where it might be wrong |
| Constraint | Users may only upload songs they have the rights to use (own recordings, songs they own, for private practice). Sheets of commercial songs stay private to the user; publishing requires a licence. Terms, a notice in the upload form, and no public sharing of commercial-song sheets |

## 4. KPIs per phase

| Phase | KPI | Target | Source |
| --- | --- | --- | --- |
| Discovery | AI chord accuracy on 10 catalogue songs | ≥ 0.80 on pop / rock / singer-songwriter | Hand-labelled songs, `evaluation/` |
| Discovery | Today's time per sheet | Measured (assumed 90 min) | Freelancer time log |
| Build | 50-song evaluation | Done; results by style | LangSmith experiment |
| Pilot | **Review time per sheet** | **≥ 50% below manual** (model expects 52%) | Editor review timer, medians |
| Pilot | **Accuracy after review** | **Same as manual sheets** | Senior spot checks on 20 pilot sheets |
| Pilot | **Freelancer acceptance** | **Majority of the 3 prefer reviewing** | Survey + interview |
| Pilot | **Guardrail** | **100% of sheets hold exactly the models' chords and lyrics** | LangSmith |
| Pilot | Cost per sheet | ≤ €20 (from €38) | Review hours × rate + AI cost |
| Full deployment | Sheets per month with the same team | 400 → 600+ in month 6 | CMS |
| Full deployment | Learner-reported sheet errors | No increase vs. before | Support tickets |
| Full deployment | GPU + LLM cost per sheet | ≤ €0.05 | Hosting bill, LangSmith |
| Scale | Flag recall (share of errors the flag catches) | 25% → 40% | Threshold tuning on the evaluation set |
| Tool for musicians | Free → Pro conversion; monthly churn | ≥ 4%; ≤ 8% | Product analytics |

### What greenlights pilot → full deployment

**All four bold pilot KPIs must pass at the week-13 gate.** If review time passes only for some styles (likely pop, rock and singer-songwriter, where the chord model scores about 0.90), roll out for those styles only and keep manual transcription for jazz and funk. If review time or accuracy fails overall, stop: the loss is the upfront cost already spent (about €23k expected).

## 5. Stakeholder communication plan

| Audience | What they need to hear | Channel | When | Owner |
| --- | --- | --- | --- | --- |
| **Chleo** (CEO) | Progress against KPIs, spend vs. budget, risks; the gate decision with evidence | 30-min fortnightly update; one-page gate report | Fortnightly; week 13 | Consultant / tech lead |
| **Freelancers** (all 20) | Why the tool exists, that it drafts and they decide, what is recorded about their work and what isn't | Kick-off call; written FAQ; AI literacy session | Week 1; before their wave | Chleo + content lead |
| **Pilot freelancers** (3) | How to use the editor; their feedback shapes it | Weekly 30-min check-in; shared feedback board | Weeks 7–12 | Content lead |
| **Content team** | New intake form, where drafts appear, how publishing changes | Demo + short guide | Week 6 | Tech lead |
| **Learners** | More songs, still checked by people; the "AI-drafted, reviewed" label | Release note; label on sheets | At rollout | Marketing |
| **Publishers** | Only licensed songs are processed; sheets are reviewed by people | Letter or account-manager call after the legal check | Weeks 2–4 | Chleo |
| **Data protection lead / lawyer** | DPIA, DPAs, AI Act classification | Review meeting | Weeks 1–4; at the gate | Consultant |

## 6. Commercialisation model

| Stage | Model | Value | Investment | When |
| --- | --- | --- | --- | --- |
| **A. Internal tool** | Cost saving | €7.7k a month expected (€92.5k a year); or 2.1× the songs with the same team. ROI 120% at 12 months, 347% at 36 | €22,650 upfront + ~€1,075/month | Now |
| **B. Tool for musicians** | Freemium subscription (SaaS) | AI cost is about €0.01–0.05 per song, so a 30-song Pro plan at €6.99 keeps a gross margin above 90% | Accounts, payments, onboarding, legal terms: estimate 25–35 person-days (~€15k), plus marketing | After 6 months of internal use |
| C. Practice coach | Premium feature for Chleo's learners (feature parity with Yousician and Ultimate Guitar) | Retention: the sector's biggest lever (about 90% of beginners quit within a year) | Reuses the chord model; own DPIA (learner recordings, possibly children) | After B, or earlier if churn data argues for it |
| D. Licence to other lesson platforms (option) | B2B licence of the review editor + pipeline | Spreads the maintenance cost | Integration per client | Only if asked |

**Stage B break-even (rough, to validate):** at about €5.50 a month net per Pro subscriber (after VAT and payment fees), a €15k build pays back with about 230 subscribers kept for a year. Chleo's own learner base is the cheapest place to find them. No public conversion data exists for music apps, so the first 3 months of B are a test with a stop rule: below 100 paying users after 3 months, keep the tool internal.

**Why this order:** stage A pays for itself on Chleo's own costs and creates the asset that makes B possible: thousands of freelancer corrections that refine the model on real songs. Competitors don't have that data. Selling first would mean selling the unrefined tool against Ultimate Guitar and Chordify on their terms.

## 7. Risks to the plan

Full risk matrix: `roi_risk_assessment.md`, section 5. The three that can stop the plan, and where they are tested:

| Risk | Tested in | If it fails |
| --- | --- | --- |
| Accuracy on full band mixes too low (R1) | Discovery (10 songs), pilot gate | Styles-only rollout, or stop |
| Licences don't cover AI-drafted sheets, or BTC's training data forbids commercial use (R3) | Legal check, weeks 1–4 | Renegotiate, or retrain the chord model on licence-clean data |
| Freelancers resist (R2) | Pilot acceptance KPI | Redesign the editor with the pilot group; slower rollout |
