# Use case definition: AI-drafted chord and lyric sheets

*Round 2, December 2026. Builds on `research/` (Round 1) and the decision to keep the use case (`feedback/round1_decision.md`).*

**In one sentence:** an AI listens to each licensed song and drafts the chord and lyric sheet, marking what it is unsure about, so Chleo's freelancers review a draft in about 45 minutes instead of transcribing for 90.

## 1. Business problem

Every chord and lyric sheet on Chleo's platform is transcribed by hand. A freelancer listens to the song, writes down the lyrics, works out the chords and places them over the words: 1–2 hours per song (Chleo's estimate). With about 400 sheets a month, this is the company's largest variable cost and caps how fast the catalogue can grow.

Competitors have moved on. Ultimate Guitar generates chords from any YouTube link in about 10 minutes, and Songsterr generates tabs. Their output is fast but rough. Chleo's sheets are accurate but slow and expensive. The problem to solve: **keep the accuracy, lose most of the transcription time.**

| | Today |
| --- | --- |
| Time per sheet | 90 min (1–2 h) |
| Cost per sheet | €38 (at €25/h) |
| Sheets per month | ~400 (20 freelancers × 20; to validate) |
| Monthly spend on transcription | ~€15,000 |

## 2. Company profile

| Item | Detail |
| --- | --- |
| Company | Online guitar-lesson platform, CEO Chleo (scenario from the capstone brief) |
| Industry | Online music education: guitar lessons built around songs |
| Size | Small: 20 full-time staff + 20 freelance music transcribers |
| Product | Video lessons, chord sheets, lyric sheets and tabs for licensed commercial songs |
| Current state | No AI in production. All sheets are transcribed manually. Songs are licensed from publishers |
| Market position | A niche player in a flat, mature market. Yousician, the only player with public accounts, has 118 staff and €53M revenue |
| Attitude to AI | Wary: Chleo doesn't trust AI because it isn't transparent |

Sources: `research/sector_research.md`, `research/sources/`.

## 3. Proposed solution and system type

**System type:** a human-in-the-loop drafting assistant. The models run as a pipeline; a person approves every sheet. It is not an autonomous agent, and nothing is published without review.

```
licensed song
  → Demucs            separates the vocals from the band
  → Whisper           transcribes the lyrics, with a timestamp per word
  → BTC chord model   detects chords on the full mix, with a confidence per chord
  → code              places each chord above the word sung when it starts
  → LLM               names the sections (verse, chorus); never sees a chord
  → guardrail (code)  checks the sheet holds exactly the chords and lyrics the models heard
  → freelancer        reviews in the editor: unsure chords are highlighted; fixes, then publishes
```

| Component | What it is | Why |
| --- | --- | --- |
| Pretrained models (Demucs, faster-whisper, BTC) | Open-source audio models, no training from scratch | BTC won our benchmark on 180 GuitarSet clips (0.76 maj/min, 0.67 with sevenths); 1.5 weeks is too short to train |
| LLM (gpt-5.4-mini) | Labels song sections only | The one step that needs language understanding; optional, the sheet is correct without it |
| Deterministic code | Chord placement and guardrail | **Design rule D1:** the AI that hears the music is never overruled by the AI that writes the text. When an LLM placed the chords, it dropped 49 of 103 |
| Review editor (the MVP) | Web page to play, check and fix a draft | Freelancers are the users; the review is where the time saving is made or lost |
| Hosting (Modal, serverless GPU) | Runs the models per song, scales to zero | ~€0.004–0.045 per song; no server to run (decision D2) |
| Monitoring (LangSmith) | A trace for every run, evaluations against labelled data | Answers Chleo's transparency concern: every chord can be traced back to the model that heard it |
| Automation (n8n) | Intake form → service → review or publish | The no-code layer the content team can change without a developer |

**Transparency, the answer to Chleo's concern:** every chord on the sheet carries a confidence score, unsure chords are highlighted, and every run is recorded step by step in LangSmith.

## 4. Stakeholders

| Stakeholder | Role | Interest | Concern | How we address it |
| --- | --- | --- | --- | --- |
| Chleo (CEO) | Decision-maker, budget owner | Lower cost per sheet; grow the catalogue faster; keep up with competitors | AI isn't transparent; money spent on something that doesn't work | Confidence scores and traces; go / no-go gate after a 6-week pilot before rollout money is spent |
| 20 freelance transcribers | Daily users | Less tedious work; same or better income | AI replaces them; a bad draft takes longer to fix than to write | Positioned as a drafting tool; 3 freelancers co-design the pilot; the saving goes into more songs, not fewer freelancers |
| Content team (staff) | Submit songs, publish sheets | Faster turnaround; fewer handovers | Another tool to learn | n8n intake form; same publishing step as today |
| Learners (subscribers) | Read and play the sheets | Accurate sheets for more songs | Errors in sheets | A person approves every sheet; accuracy is a pilot KPI |
| Music publishers | License the songs | Licence terms respected | AI-derived sheets outside the licence | Only licensed songs are processed; licence terms checked before rollout (open question from Round 1) |
| Developer / IT (external) | Builds and runs the service | A small system that is easy to operate | Maintenance load | Serverless hosting; one Python service; ~2 person-days a month after rollout |

## 5. Success criteria

Measured in the pilot (3 freelancers, ~100 songs, weeks 7–12) and decided at the go / no-go gate in week 13.

| # | Outcome | Target | How it is measured | Today's evidence |
| --- | --- | --- | --- | --- |
| 1 | **Review time per sheet** | ≥ 50% below manual (90 → ≤ 45 min) | The editor's review timer, against today's time measured on 10 songs in discovery | Cost model expects 43 min (52% less); pessimistic case 83 min |
| 2 | **Accuracy after review** | Same as today's manual sheets | A senior transcriber spot-checks a sample of pilot sheets against manual ones | Chord model alone: 0.90 on rock / singer-songwriter, 0.58–0.67 on jazz and funk |
| 3 | **Guardrail** | 100% of sheets hold exactly the models' chords and lyrics | Checked in code on every run; failures logged in LangSmith | 100% since D1 (n8n runs 3952 onwards) |
| 4 | **Freelancer acceptance** | A majority of pilot freelancers prefer reviewing to transcribing | Short survey and interview at the end of the pilot | Not measured yet |
| 5 | **Cost per published sheet** | Down from €38 to ~€18 | Review hours × rate + AI cost, from the pilot | Model: €18.08 expected |

Criteria 1–4 are the gate. If 1 or 2 fails, the project stops, or continues only for the styles where it works (pop, rock, singer-songwriter).

## 6. Out of scope

| Out of scope | Why |
| --- | --- |
| Tabs, melodies, solos and playing techniques | Different, harder problem; the chord model doesn't output them |
| Publishing without human review | The AI's unsure flag catches only 25% of its errors, so a person listens to every song |
| Songs Chleo has no licence for | Licensing is the hardest constraint in the sector, with or without AI |
| Training a model from scratch | Pretrained models are good enough to test the business case; fine-tuning on freelancer corrections is a later step |
| The AI practice coach (use case 2) | Not built. It reuses the chord model and comes after rollout; it processes learners' recordings (personal data), so it needs its own GDPR assessment |
| Integration with Chleo's CMS | Done in the build phase after discovery; the POC and MVP export ChordPro and text files |
| Real-time drafting | Sheets are reviewed later, so a draft that takes a minute (or several on a cold start) is fine |

## 7. How this evolved from Round 1

**Decision: KEEP.** Same industry, same company, same use case. The Round 1 feedback confirmed that the pipeline works and the testing is honest. What changed:

| Round 1 | Round 2 | Why |
| --- | --- | --- |
| Two use cases pitched side by side | Use case 1 only; the practice coach is a later add-on | Focus: one capability that runs end to end |
| The LLM was called from n8n | All AI logic in one Python service (`pipeline/sheet.py`); n8n only orchestrates | n8n, the MVP and the evaluations run the same code |
| Results shown on n8n form pages | A review editor (the MVP): play along, fix chords and words on the beat, export | The review is where the time is saved, so it is what we test |
| Lyrics: one Whisper pass, WER 0.28 | Two passes merged by an LLM tested: errors 0.274 → 0.230 on 12 songs (decision D3; not in the live pipeline yet) | A freelancer review showed most lyric errors are missing lines, the slowest kind to fix |
| Lyric timing reported as 69% → 87% with vocal separation | Corrected: a tie (92% vs 91.5%) when scored on the same songs and words | The Round 1 comparison was unfair; WER and the cost model are unaffected |
| ROI for year 1 only | 12- and 36-month ROI with pilot ramp-up and maintenance (`roi_risk_assessment.md`) | Round 2 asks for both horizons |
| Difficulty grading (use case 3) as a separate idea | A dashboard metric plus the capo suggestion (97 → 244 of 890 songs become beginner-friendly) | Comes free from use case 1's output |
