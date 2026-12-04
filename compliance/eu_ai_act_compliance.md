# EU AI Act compliance

*Round 2, December 2026. Regulation (EU) 2024/1689 as amended by the Digital Omnibus on AI (Regulation (EU) 2026/1744, in force since 27 July 2026). Scope: use case 1, AI-drafted chord and lyric sheets, as an internal tool. The later add-ons (practice coach, a product for musicians) are assessed in section 6 because they change the answer. This is a consultant's assessment, not legal advice: Chleo's lawyer confirms it in discovery (week 1).*

## Bottom line for Chleo

- **The chord sheet tool is minimal risk.** It is not prohibited, not high-risk, and has no mandatory transparency duty. No conformity assessment or EU registration is needed.
- **Two things are still required or wise:** AI literacy training for the staff and freelancers who use it (Art. 4), and labelling sheets as "AI-drafted, human-reviewed" (voluntary, nearly free).
- **One design rule keeps it out of high-risk:** the tool's review timer and correction logs must never be used to rate or manage individual freelancers. Doing that would make it an Annex III employment system (high-risk).
- **The add-ons change the picture:** the practice coach may count as evaluating learning outcomes, and selling the tool to musicians makes Chleo a provider placing AI on the market. Both are reassessed before they are built.

## 1. Risk classification, step by step

| Step | Question | Answer for the chord sheet tool | Article |
| --- | --- | --- | --- |
| 1 | Is it an **AI system**? | **Yes.** Machine-learning models (Demucs, Whisper, BTC) and an LLM infer chords, lyrics and section names from audio, with some autonomy | Art. 3(1) |
| 2 | What is **Chleo's role**? | **Provider and deployer.** Chleo has the tool developed and puts it into service under its own name for its own use. When sold to musicians later, Chleo places it on the market as provider | Art. 3(3), 3(4) |
| 3 | Is the use **out of scope**? | **No.** It is professional use in the EU, not research-only, military or purely personal | Art. 2 |
| 4 | Is it a **prohibited practice**? | **No.** No manipulation, exploitation of vulnerabilities, social scoring, biometric identification or categorisation, or emotion recognition. It processes songs, not people | Art. 5 |
| 5 | Is it **high-risk via product safety law** (Annex I)? | **No.** It is not a safety component of a regulated product (machinery, toys, medical devices…) | Art. 6(1) |
| 6 | Is it **high-risk via Annex III**? | **No, as designed.** Closest areas checked below | Art. 6(2) |
| 7 | Does it carry a **transparency duty**? | **Probably not.** It doesn't talk to people, and its text output is a transcription of an existing song, reviewed by a person before publication. We label it anyway (section 2) | Art. 50 |
| 8 | Does it use a **general-purpose AI model**? | **Yes,** gpt-5.4-mini for section names. The GPAI obligations fall on OpenAI as model provider, not on Chleo as a downstream user | Art. 53–55 |
| **Result** | | **Minimal risk.** Voluntary codes of conduct apply (Art. 95); AI literacy applies to everyone (Art. 4) | |

### Step 6 in detail: the Annex III areas that come close

| Annex III area | Why it could apply | Why it doesn't, and the condition that keeps it so |
| --- | --- | --- |
| **4. Employment and workers management**: systems that allocate tasks based on individual behaviour or that **monitor and evaluate the performance of workers** | The freelancers are workers; the editor measures review time, and every correction is logged | The tool drafts sheets. It doesn't assign work or assess people. **Condition:** review times and corrections are used only in aggregate (process measurement, model improvement) and never to rate, rank, pay or drop an individual freelancer. Written into the pilot rules and the GDPR register (purpose limitation) |
| **3. Education and vocational training**: systems that **evaluate learning outcomes** | Learners use the sheets | Use case 1 evaluates no one. It drafts content. (The practice coach is different: section 6) |
| 1. Biometrics | It processes singing voices | It doesn't identify, verify or categorise anyone by voice. Demucs separates the vocal track; Whisper transcribes words |

**Art. 6(3) check not needed:** the tool isn't listed in Annex III, so the derogation for "narrow procedural tasks" doesn't come into play.

### Dates that matter (after the Digital Omnibus)

| Obligation | Applies from | Relevant to Chleo |
| --- | --- | --- |
| Prohibitions, AI literacy | 2 February 2025 | Yes: AI literacy |
| GPAI model obligations | 2 August 2025 | OpenAI's duty, not Chleo's |
| Transparency (Art. 50) | 2 August 2026; watermarking (50(2)) had a transition to 2 December 2026 for systems already on the market | Musician product (section 6) |
| Annex III high-risk systems | **2 December 2027** (moved from 2 August 2026 by the Omnibus) | Only if the tool were used to evaluate freelancers, or for the practice coach if it qualifies |

## 2. What Chleo must and should do

The tool is minimal risk, so the high-risk requirements (risk management system, data governance, logging, human oversight, accuracy, conformity assessment, registration) don't apply as law. **We meet most of them anyway, because they are the answer to Chleo's transparency concern and they cost little.**

| Requirement | Status | How we meet it |
| --- | --- | --- |
| **AI literacy (Art. 4), mandatory** | To do in the pilot | 1-hour session for the 3 pilot freelancers and the content team, repeated for all 20 at rollout: what each model does, what the confidence score means and doesn't mean (a flag is wrong 61% of the time, but flags catch only 25% of errors, so always listen to the whole song), and when to escalate. Attendance logged |
| Labelling AI output (voluntary, in the spirit of Art. 50) | Partly built | Built: unreviewed unsure chords are listed in the exported ChordPro file ("AI unsure, please check"). To add: an "AI-drafted, reviewed by a person" line in every export and on the platform |
| Human oversight (voluntary, cf. Art. 14) | Built | A person reviews every sheet before publication; the editor highlights unsure chords; nothing is published automatically |
| Logging and traceability (voluntary, cf. Art. 12) | Built | One LangSmith trace per run: models, versions, timings, prompt version, LLM tokens |
| Accuracy and robustness (voluntary, cf. Art. 15) | Built, to extend | Benchmarks on GuitarSet and JamendoLyrics; guardrail checks every sheet holds exactly the models' chords and lyrics; 50-song evaluation on Chleo's catalogue before rollout |
| Purpose limitation for freelancer data | Rule to adopt | Review data only in aggregate; never used to evaluate individuals (keeps the tool out of Annex III point 4) |
| Code of conduct (Art. 95, voluntary) | Optional | The five commitments above, published to freelancers as the tool's "rules of use" |

## 3. Conformity assessment summary

*A self-assessment. A minimal-risk system needs no formal conformity assessment, CE marking, EU declaration of conformity or database registration. This summary documents the decision and what would change it.*

**System.** Chord sheet drafting assistant: Demucs (vocal separation), faster-whisper medium (lyrics with word timestamps), BTC large vocabulary (chords with confidence), deterministic chord placement, gpt-5.4-mini (section names only), deterministic guardrail, browser-based review editor. Hosted on a serverless GPU (Modal during the POC; EU hosting in production). Monitored in LangSmith (EU region).

**Intended purpose.** Draft chord and lyric sheets for songs Chleo has licensed, for review by trained freelance transcribers before publication on Chleo's lesson platform. Not intended for: publishing without review, evaluating people, songs without a licence.

**Users and affected persons.** Users: freelance transcribers and the content team. Affected: learners who read the published sheets (indirectly; a reviewed sheet reaches them). No one is the subject of an AI decision.

**Classification.** Minimal risk (section 1): not prohibited (Art. 5), not high-risk under Art. 6(1) or Annex III, no Art. 50 duty for an internal tool producing reviewed transcriptions.

**Obligations applicable.** AI literacy (Art. 4). Everything else is voluntary and adopted as listed in section 2.

**Main risks and controls.**

| Risk | Control |
| --- | --- |
| A wrong chord or word reaches learners | Full human review; unsure chords highlighted; accuracy after review is a pilot gate KPI |
| Reviewers trust the AI too much | AI literacy training on the flag's limits; senior spot checks |
| The LLM changes chords or lyrics | Design rule D1: the LLM never sees chords; a guardrail in code checks every sheet (100% passed since run 3952) |
| Review data used to evaluate freelancers | Purpose limitation, aggregate-only reporting |

**Evidence.** `evaluation/` (benchmarks), `evaluation/langsmith_documentation.md` (traces, experiments), `plan/decisions.md` (D1–D3), `poc/poc_documentation.md`, `mvp/mvp_documentation.md`.

**Triggers for reassessment.** Any of these reopens the classification before go-live:
1. Review data is to be used to assess, pay or select individual freelancers (→ Annex III point 4, high-risk).
2. The practice coach is built (→ possibly Annex III point 3, see section 6).
3. The tool is offered to people outside Chleo (→ Chleo becomes a provider placing on the market; Art. 50 applies to generated content shown to the public).
4. Sheets are published without human review.
5. A substantial change of model or purpose.

**Review cycle.** At the go / no-go gate (week 13), at rollout, then yearly. Owner: Chleo, with the tech lead.

**Conclusion.** The system may be put into service as designed. Compliance work: AI literacy training, the freelancer-data rule, and the voluntary labelling.

## 4. Technical documentation outline

*Kept voluntarily, following the structure of Annex IV, so it can be completed quickly if a trigger in section 3 ever makes the system high-risk. Where the content exists today, the file is named.*

1. **General description**
   1.1 Intended purpose, provider, version, date (`use_case_definition.md`)
   1.2 How it interacts with other systems: GPU service, CMS, LangSmith (`mvp/mvp_documentation.md`)
   1.3 Software and model versions (`requirements.lock.txt`, `service/modal_app.py`)
   1.4 Hardware and hosting: L4 GPU, serverless; EU region in production (`plan/decisions.md` D2)
   1.5 User interface and instructions for use (`mvp/mvp_documentation.md`)
2. **Development and design**
   2.1 Architecture and design choices, incl. D1 (the LLM never touches chords) and D3 (lyric merge) (`plan/decisions.md`)
   2.2 Pretrained models used, their sources and licences (BTC, Whisper, Demucs; BTC training-data licence check pending: risk R3)
   2.3 Data: evaluation datasets (GuitarSet, JamendoLyrics), their licences and limits (`data/README.md`)
   2.4 Human oversight measures: review editor, unsure-chord flags (`mvp/mvp_documentation.md`)
   2.5 Guardrail and validation logic (`pipeline/sheet.py`)
3. **Performance and limits**
   3.1 Accuracy metrics and results by style and language (`evaluation/results/`)
   3.2 Known limitations: jazz and funk, missing lyric lines, cold starts
   3.3 Confidence calibration: flag precision 61%, recall 25%
4. **Risk management**
   4.1 Risk register (`roi_risk_assessment.md`, section 5)
   4.2 Foreseeable misuse: unlicensed songs, unreviewed publishing, freelancer evaluation
5. **Monitoring and logging**
   5.1 LangSmith traces, tags, retention (`evaluation/langsmith_documentation.md`)
   5.2 Post-deployment monitoring: accuracy after review, guardrail rate, flag rate per month
6. **Changes over the lifecycle**: version log of models and prompts (LangSmith prompt commits, `production` tag)
7. **Standards and codes applied**: Art. 95 code of conduct (section 2); ISO/IEC 42001 as a later reference
8. **AI literacy records**: training content and attendance
9. **Classification record**: this document, with review dates

## 5. Responsibilities

| Role | Who | AI Act duties |
| --- | --- | --- |
| Provider and deployer | Chleo's company | Classification, AI literacy, the freelancer-data rule, documentation upkeep |
| Developer (contractor) | External developer / consultant | Builds to the documented design; keeps the technical documentation |
| GPAI model provider | OpenAI (gpt-5.4-mini) | Art. 53 duties (technical documentation, copyright policy, training-data summary) |
| Open-source model authors | Demucs (Meta), Whisper (OpenAI), BTC (research code) | Free and open-source models are largely exempt; Chleo checks their licences |

## 6. The add-ons change the classification

| Add-on | What changes | Likely class | Before building |
| --- | --- | --- | --- |
| **Practice coach** (use case 2): listens to a learner and flags missed chord changes | It evaluates a person's performance. Annex III point 3(b) covers evaluating learning outcomes "in educational and vocational training institutions". A consumer lesson app is probably not such an institution, but it is close | Probably minimal or limited risk; **high-risk if offered to schools or used for grading or certification** | Legal check of the "institution" question; never use it for grades, certificates or admission; Art. 50(1) notice if it talks to learners |
| **Tool for musicians** (sold externally, once refined) | Chleo places an AI system on the market as provider; the public sees AI-generated sheets | Minimal risk, plus **Art. 50(2): output marked as AI-generated in a machine-readable way**, since sheets are no longer always reviewed by a professional | Machine-readable AI marker in exported files (e.g. a ChordPro metadata line) and a visible label; instructions for use; terms that forbid uploading songs the user has no rights to |

Sources: [Digital Omnibus on AI, AI Act Explorer](https://artificialintelligenceact.eu/ai-act-explorer/digital-omnibus/); [Cooley: Digital AI Omnibus delays key deadlines](https://cdp.cooley.com/digital-ai-omnibus-delays-key-deadlines-introduces-new-rules/); [Usercentrics: Digital Omnibus now in force](https://usercentrics.com/knowledge-hub/eu-ai-act-high-risk-delay-article-50-transparency-consent/). The Omnibus dates come from secondary sources; check them against the Official Journal text of Regulation (EU) 2026/1744 in discovery.
