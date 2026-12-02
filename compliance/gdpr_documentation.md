# GDPR documentation

*Round 2, December 2026. Scope: use case 1, AI-drafted chord and lyric sheets, as an internal tool in production, plus the public demo (MVP). The later add-ons (practice coach, a tool for musicians) are covered in section 7 because they bring in new personal data. This is a consultant's draft for Chleo's data protection lead, not legal advice.*

## Bottom line for Chleo

- **The AI processes songs, not people.** The audio models and the LLM receive licensed recordings, titles and lyric lines. No freelancer or learner data goes to them.
- **The personal data is the freelancers' review activity** (who reviewed which sheet, how long it took, what they corrected). That is the highest-risk processing, because it could turn into monitoring workers. A short DPIA (section 4) sets the rules: aggregate reporting only, and corrections de-linked from the reviewer after 30 days.
- **Production runs in the EU** (decision: EU hosting for production; the demo may stay on Modal). Recommended host: **Scaleway (Paris)**, because on Modal song uploads over 2 MiB pass through US storage even when compute is pinned to the EU.
- **To do before rollout:** sign DPAs with each processor, add one paragraph to the freelancer privacy notice, set retention periods in each tool.

## 1. Data flow map

```
                       PERSONAL DATA                                      NOT PERSONAL DATA (songs)
                       ─────────────                                      ─────────────────────────
Content team ──(login: name, email)──▶ n8n (EU) ──── song audio, title, artist ────▶ GPU service (EU: Scaleway, Paris)
                                         │                                           Demucs → Whisper → BTC → sheet
                                         │                                           audio deleted after the run
                                         │                                                │        │
                                         │                       numbered lyric lines ────┘        │
                                         │                       (no names, no IDs)                ▼
                                         │                                ▼                LangSmith (EU region)
                                         │                        LLM API (OpenAI)        trace: models, timings,
                                         │                        section names            song, lyrics, n8n run id
                                         ▼                                                 no reviewer identity
Freelancer ──(login, review time, ──▶ Review editor ──▶ Chleo's CMS (EU) ──▶ published sheet ──▶ Learners
              corrections)              │                  account data, review log
                                        └──▶ correction log ──(after 30 days: reviewer ID removed)──▶ labelled data for model improvement

Demo page (MVP), public: visitor upload ──▶ Modal (US company; compute not pinned) ──▶ result shown once, then deleted
                         audio deleted from the GPU right after the run; edits stay in the visitor's own browser
```

**Design rule:** reviewer identity stays inside Chleo's systems (editor, CMS). The GPU service, the LLM and LangSmith only ever see songs.

## 2. Records of processing activities (Art. 30)

| # | Processing | Data subjects | Personal data | Purpose | Legal basis | Retention | Recipients |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1 | **Review activity** in the editor | 20 freelance transcribers | Account (name, email), sheet IDs reviewed, review time per sheet, corrections with timestamps | Do the contracted transcription work; measure the process in aggregate; improve the model from corrections | Art. 6(1)(b) contract (accounts, work records); Art. 6(1)(f) legitimate interest (aggregate measurement, model improvement), with a balancing test (section 4) | Accounts: contract + 3 months. Review times: 12 months, then aggregated. Corrections: reviewer ID removed after 30 days; the chord/lyric fix itself kept as non-personal training data | Content lead (aggregates only), CMS host (processor) |
| P2 | **Workflow users** in n8n | Content team (staff) | Name, email, login, execution logs | Submit songs, route drafts | Art. 6(1)(b) employment contract | Accounts: employment + 3 months. Execution logs: 30 days | n8n (processor) |
| P3 | **Song processing** on the GPU | Performing artists (identifiable voices on published recordings) | Licensed recordings; title and artist | Draft chord and lyric sheets | Art. 6(1)(f) legitimate interest, within the publisher licence; low impact (published works, no profiling, no identification by voice) | Audio and separated vocals deleted after each run; draft kept with the sheet | GPU host (processor) |
| P4 | **Monitoring traces** | Artists (as P3); no freelancer data by design | Song title, artist, lyrics, chords, timings, n8n run ID | Transparency, debugging, quality evaluation | Art. 6(1)(f) legitimate interest | LangSmith plan setting: base traces 14 days; extended retention only for evaluation datasets | LangChain (processor, EU region) |
| P5 | **Section names by LLM** | Artists (lyric lines) | Numbered lyric lines only | Name song sections | Art. 6(1)(f) legitimate interest | No retention at the provider (zero-retention API option where offered); result kept with the sheet | OpenAI (processor) |
| P6 | **Public demo** (MVP) | Demo visitors | Uploaded audio (may contain the visitor's voice), IP address in hosting logs | Show the MVP to the client and the course panel | Art. 6(1)(f) legitimate interest; the visitor starts the upload themselves | Audio deleted right after the run; result deleted once delivered to the page; hosting logs per Modal's default; edits only in the visitor's browser | Modal (processor, US) |

**Not processed:** special categories (Art. 9). The tool doesn't identify anyone by voice, so it isn't biometric processing. No automated decisions about people (Art. 22).

## 3. Processors and transfers outside the EU

| Processor | Role | Company location | Where data is processed | Transfer mechanism | Action |
| --- | --- | --- | --- | --- | --- |
| **Scaleway** (production GPU, recommended) | Runs the audio models | France | Paris | None needed (EU) | DPA (standard terms); same container image as today |
| Modal (POC and demo only) | Runs the audio models | USA | Requests enter via eu-west; compute not pinned on the current plan; **inputs over 2 MiB go through US object storage (us-east)** | EU-US Data Privacy Framework if Modal is certified (check), otherwise SCCs + transfer impact assessment | Demo only; no personal data except visitor uploads (P6) |
| LangChain (LangSmith) | Traces and evaluations | USA | **EU region** (eu.smith.langchain.com) | DPF or SCCs for support access from the US | DPA; set trace retention; never send reviewer IDs |
| OpenAI | Section names (LLM) | USA | US unless the EU data residency option is used | DPF or SCCs | DPA; zero-retention / EU residency option; or switch to an EU-hosted model; it only receives lyric lines |
| n8n | Workflow | Germany | n8n Cloud in the EU, or self-hosted on Chleo's EU server | None needed | DPA; 30-day execution log retention |
| Chleo's CMS host | Accounts, review log, published sheets | (existing) | (existing) | (existing) | Extend the existing DPA to the review log |

**Hosting decision (Chleo's call, made):** production in the EU. **Recommendation: Scaleway L4 in Paris**, started per batch of songs by n8n. Why not Modal with an EU pin: compute can be pinned, but inputs over 2 MiB (nearly every song) pass through Modal's US storage, so the data never stays fully in the EU. Cost stays negligible either way: about 400 songs × 20 s of GPU time is a few hours a month at €0.75/h. The extra cost is about 2 days of setup (start/stop by batch) and some upkeep. If Chleo accepts US storage for licensed songs (not personal data), Modal on its paid plan with an EU pin is the lower-effort option.

## 4. Short DPIA: freelancer review activity (P1)

**Why a DPIA.** Two criteria from the EDPB list apply: the data subjects are in a dependent working relationship (power imbalance), and the editor records their work systematically (review times, every correction). Together these mean a DPIA is advisable even though the data itself is ordinary.

**Description.** The editor records who reviewed each sheet, how long the review took, and what was changed. The pilot needs this to answer the go / no-go question (is review ≥ 50% faster?), and corrections are the training data for improving the model later.

**Necessity and proportionality.**

| Question | Answer |
| --- | --- |
| Is the data needed? | Review times: yes, the business case and the pilot gate depend on them. Corrections: yes, for quality checks and model improvement. Who made them: only for a short time (questions about a fix, pay per sheet) |
| Could less do? | Yes, so we do less: times reported only as medians across freelancers; corrections de-linked from the reviewer after 30 days; nothing about the reviewer goes to the AI services or LangSmith |
| Are freelancers informed? | Privacy notice paragraph + the AI literacy session (EU AI Act Art. 4) explain what is recorded and why |
| Legitimate-interest balancing | Chleo's interest (measure a new process, improve the tool) is legitimate; the impact on freelancers is low if the data can't be used against them; they would reasonably expect a work tool to record what was done. Holds only with the safeguards below |

**Risks to the freelancers and safeguards.**

| Risk | Likelihood | Severity | Safeguard | Residual |
| --- | --- | --- | --- | --- |
| Review times used to rank, pay less or drop a freelancer | Medium | High | Written purpose limitation: aggregate use only; no per-person dashboards; access limited to the content lead. Using it on individuals would also make the tool high-risk under the AI Act (Annex III point 4) | Low |
| A freelancer is blamed for errors the AI made | Low | Medium | Traces show what the AI proposed and what the reviewer changed; shared responsibility stated in the rules of use | Low |
| Correction logs reveal working patterns (hours, speed) | Medium | Medium | Reviewer ID removed after 30 days; timestamps rounded to the day in the training data | Low |
| Unauthorised access to accounts | Low | Medium | CMS login with two-factor authentication; role-based access | Low |

**Outcome.** Processing can go ahead with these safeguards. Consult the freelancers in the pilot (their feedback is a gate KPI anyway). Review the DPIA at the go / no-go gate and before any new use of the data.

## 5. Data subject rights

| Right | Applies to | How it is handled |
| --- | --- | --- |
| Information (Art. 13) | P1, P2, P6 | Freelancer and staff privacy notices get one paragraph on the tool; the demo page states that uploads are deleted after the run |
| Access (Art. 15) | P1, P2 | Export from the CMS: account, sheets reviewed, review times, corrections still linked |
| Rectification (Art. 16) | P1, P2 | Account data in the CMS; review records corrected on request |
| Erasure (Art. 17) | P1, P2, P6 | Delete the account and the linked review log; corrections already de-linked stay as non-personal data. Demo uploads are deleted automatically |
| Restriction, objection (Art. 18, 21) | P1 (legitimate-interest parts) | A freelancer can object to their corrections being used for model improvement; they are then excluded from the training data |
| Portability (Art. 20) | P1 (contract basis) | Same export as for access, as CSV or JSON |
| Not to be subject to automated decisions (Art. 22) | n/a | No decisions about people are made by the AI |

**Process:** requests go to Chleo's privacy contact; answered within one month; logged. The tech lead knows where each data set lives (section 1).

**Artists (P3–P5):** in practice they don't exercise rights against a lesson platform, but a request would be handled the same way: the platform holds published lyrics under licence, and the pipeline keeps no audio.

## 6. Security measures (Art. 32)

- Song audio and separated vocals deleted from the GPU after every run (built in the demo; same in production).
- Pipeline endpoint behind a proxy token; demo uploads behind a passcode and a daily cap.
- Secrets in `.env` and the host's secret store, never in git.
- Traces carry no reviewer identity; LangSmith account in the EU region with short retention.
- Access to review data limited by role; two-factor authentication on the CMS.

## 7. Add-ons bring new personal data

| Add-on | New personal data | What GDPR needs before building |
| --- | --- | --- |
| **Practice coach** (use case 2) | Learners' recordings of their own playing (and voice, if they sing); possibly children | Separate DPIA; consent or contract basis stated clearly; processing in the EU (the reason for EU hosting); short retention (delete after feedback, unless the learner saves it); age check and parental consent under 16 (or the national age) |
| **Tool for musicians** (sold externally) | Customer accounts, payment data, uploaded recordings (often their own voice) | Consumer privacy notice; contract basis; EU hosting; deletion after the run by default; payment through a processor (no card data stored); terms that forbid uploading songs the user has no rights to |

Sources: [Modal region selection and regional routing](https://modal.com/docs/guide/region-selection) (the 2 MiB storage note); [Scaleway L4 GPU instances](https://www.scaleway.com/en/l4-gpu-instance/); EDPB guidelines on DPIA (WP248 rev.01).
