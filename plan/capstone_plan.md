# Capstone Plan — AI Chord & Lyric Sheets for a Guitar-Lesson Platform

Nov 27, 2026 · Ben

Live version: https://claude.ai/artifact/Q3AEeLgczPTvEuK3EQ7Fgj (this file is a snapshot; the live doc may be newer)

## Client scenario

Chleo runs a small online guitar-lesson platform. The pitch: AI drafts chord and lyric sheets, and the existing transcribers review them instead of writing from scratch.

| Item | Detail |
| --- | --- |
| Sector | Music education (online lessons) |
| Size | 20 full-time staff + 20 freelance music transcribers |
| Core product | Lessons built around songs: chord sheets, lyric sheets, tabs |
| Pain point | Every sheet is transcribed by hand. Assumption to validate: 1–2 hours per song |
| Chleo's fear | AI is a black box: "what is *the AI*, and how do I sign up?" |

**The AI pitch.** A pipeline listens to a song and produces a draft sheet: chords over lyrics, timed to the audio. A freelancer corrects the draft. The platform publishes more songs per month at a lower cost per song.

**The transparency angle.** Every chord carries a confidence score, and low-confidence chords are highlighted for review. Every run is traced in LangSmith, so Chleo can see what the system did and why. The AI is a set of named tools in a pipeline, not a subscription to "the AI".

**Positioning for the freelancers.** The tool speeds up their work; it does not replace their judgement. This matters for buy-in and for the risk register.

**Licensing: commercial songs are the business, not the problem.** Learners want Ed Sheeran and Oasis. To show those lyrics and chord sheets, the platform already needs print/lyric licences from music publishers, AI or not. The AI changes what each sheet costs to produce, not whether a licence is needed.

| | Bootcamp demo | Chleo's production system |
| --- | --- | --- |
| Songs | Openly licensed songs (GuitarSet, Jamendo) + own recordings | Licensed commercial catalogue |
| Legal basis | Course rule: public or synthetic data only | Existing publisher licences |
| Purpose | Prove the pipeline works and measure accuracy | Produce sheets for songs they hold the rights to |

Pitch line: *"We validated on openly licensed music; the pilot runs on your licensed catalogue."*

## Technical approach

Use pretrained models joined into a pipeline. Training a chord model from scratch does not fit into 1.5 weeks; fine-tuning becomes a pilot-phase step.

```
                ┌────────── Traced in LangSmith ───────────────────────────┐
                │                    ┌─────────────┐                       │
                │               ┌──▶ │ Whisper     │ ──┐                   │
┌────────────┐  │ ┌──────────┐  │    │ timed words │   │  ┌──────────────┐ │
│ Song audio │──┼▶│ Demucs   │──┤    └─────────────┘   ├▶ │ LLM          │ │
└────────────┘  │ │ split    │  │    ┌─────────────┐   │  │ alignment    │ │
                │ └──────────┘  └──▶ │ Chord model │ ──┘  └──────┬───────┘ │
                │                    │ + confidence│             │         │
                │                    └──────▲──────┘             │         │
                └───────────────────────────┼────────────────────┼─────────┘
                           fine-tune (pilot)┊        draft sheet │
                                     ┌──────┴──────┐    ┌────────▼─────────┐
                                     │ Corrections │◀───│ Freelancer review│
                                     │ saved       │    │ fix flagged      │
                                     └─────────────┘    └────────┬─────────┘
                                                                 ▼
                                                        ┌──────────────────┐
                                                        │ Published sheet  │
                                                        └──────────────────┘
```

Demucs splits the song, Whisper and the chord model run in parallel, and the LLM merges their output. Freelancer corrections become training data for the pilot.

| Stage | Tool | Input → output | Why |
| --- | --- | --- | --- |
| 1. Source separation | Demucs | Full mix → vocal stem + accompaniment stem | Whisper is unreliable on full mixes; isolated vocals fix most of that |
| 2. Lyric transcription | faster-whisper medium (word timestamps) | Vocal stem → words with start/end times | Pretrained, multilingual, runs locally or via API |
| 3. Chord recognition | Chosen by benchmark: madmom, BTC, Chordino or baseline | Accompaniment stem → chord labels with times + confidence | Off-the-shelf major/minor recognisers; confidence feeds the transparency story |
| 4. Alignment | LLM (Claude or GPT) | Timed words + timed chords → formatted chord sheet | Places each chord above the right syllable; this is the step LangSmith traces |
| 5. Review | Human (freelancer) | Draft sheet with highlights → published sheet | Low-confidence chords are flagged for correction |

**Why not train from scratch.** A useful chord model needs thousands of labelled songs, GPU time and several training runs. That is weeks of work and the result would likely be worse than existing models.

**Where training does fit.** In the pilot, fine-tune the chord model on the client's own corrected sheets. Every freelancer correction becomes a labelled example, so the model improves with use. This is a good Round 2 story: the data the company already produces is its advantage.

**Measure, don't guess.** Evaluate each stage separately:

- Chord accuracy: share of time the predicted chord matches the label (mir_eval)
- Lyrics: word error rate (WER) against reference lyrics
- Pipeline: minutes of processing and cost per song

## Model evaluation

A benchmark picks the chord model with data and tests two design decisions: whether Demucs is worth its cost, and whether confidence scores can be trusted. It answers the panel question "why this model and not another?"

### What we compare

| Test | Data | Candidates | Metrics |
| --- | --- | --- | --- |
| Chords | GuitarSet (360 clips, true labels) + hard-case set (10 Jamendo songs, hand-labelled) | Template baseline, Chordino, madmom, BTC | mir_eval accuracy at root, major/minor and 7th level; seconds per minute of audio |
| Confidence | Same as chords | Each model's confidence vs. whether it was right | Accuracy on high- vs. low-confidence chords; share of chords flagged |
| Lyrics | JamendoLyrics (80 songs) | faster-whisper small vs. medium, each with vs. without Demucs | WER, word timing error, run time |

### Candidates

| Model | Approach | Status (2026-11-27) |
| --- | --- | --- |
| Template baseline | No ML: chroma features matched against chord templates (librosa) | No install risk |
| Chordino | Classical signal processing + HMM (2010) | Needs a Vamp plugin; not tested |
| madmom | Neural network: CNN + CRF (2016) | Works when installed from GitHub (tested on Python 3.12, numpy 2.5) |
| BTC | Transformer (2019); major/minor and large-vocabulary weights | MIT-licensed on Hugging Face (`puar-playground/btc-chord`); not tested |
| faster-whisper medium | Whisper weights on the CTranslate2 engine | Weights cached locally; package to install |

**Why each one is there.** The baseline shows how much ML adds. Chordino is the classical standard. madmom and BTC are the deep-learning options.

### Hard-case test set: 10 songs

GuitarSet is solo acoustic guitar, the easy case. No open dataset has full-band audio with chord labels, so you hand-label 10 Jamendo songs.

Songs, not chord frames, are the unit of measurement, because frames in one song are not independent. Assume per-song accuracy varies by about 15 points between songs:

```
margin of error ≈ 2 × SD / √n
```

| Songs labelled | Margin on one model's accuracy | Hours of labelling (~20 min/song) |
| --- | --- | --- |
| 5 | ±13 points | ~2 |
| **10** | **±9 points** | **~3** |
| 20 | ±7 points | ~7 |

Comparing models on the same songs is more precise, because per-song differences vary less (assume about 5 points). With 10 songs, a gap of about 3 points between two models is detectable. Ten songs is the point where extra labelling buys little.

**Label without bias.**

- Label by ear from scratch. Correcting one model's output would favour that model.
- Take chord timing from a beat tracker, so you only decide the chord per beat or bar.
- Pick songs across genres and languages, with clearly audible harmony.

### Outputs

- `evaluation/results.csv` → a "Model comparison" page in PowerBI
- One LangSmith experiment per model, compared side by side; this doubles as the monitoring sample
- A model recommendation in Round 2, weighing accuracy, speed and cost

## Data strategy and copyright

"Older than 70 years" is not the rule. A song has three separate copyrights, and each runs on its own clock. Openly licensed datasets are the safe route for this project.

### Copyright terms (EU and US, as of 2026)

| Layer | EU term | US term | What is public domain in 2026 |
| --- | --- | --- | --- |
| Composition (melody, chords) | Author's life + 70 years | Life + 70; older works 95 years from publication | EU: composer died before 1956. US: published before 1931 |
| Lyrics | Author's life + 70 years | Same as composition | Same as composition |
| Sound recording | 70 years from publication (recordings published before 1963 expired under the old 50-year rule) | Recordings published before 1926 | EU: recordings before 1963. US: before 1926 |

**What this means.** A 1960 recording can be public domain in the EU while its song is still protected, because the songwriter died recently. Public-domain music that is fully clear is mostly pre-1930 material, which doesn't suit a modern guitar platform.

**Two legal points for Round 2.**

- *Training on copyrighted audio.* The EU text-and-data-mining exception (DSM Directive 2019/790, Art. 3 and 4) allows mining lawfully accessed works unless the rights holder opts out. Art. 3 covers research; Art. 4 covers commercial use with the opt-out.
- *Publishing chord sheets.* Chleo's company already needs print/lyric licences from music publishers to show chord sheets of commercial songs. AI changes how sheets are made, not whether they need a licence.

### Datasets

| Dataset | What it contains | Audio included? | Licence | Use in this project |
| --- | --- | --- | --- | --- |
| [GuitarSet](https://zenodo.org/record/3371780) | 360 excerpts of solo acoustic guitar, 6 players, 5 styles; chord + note annotations | Yes | Open (CC BY 4.0 per the ISMIR paper; check the Zenodo record) | **Main chord evaluation set**: audio + true labels |
| [JamendoLyrics MultiLang](https://huggingface.co/datasets/morgangautho/jamendolyrics) | 80 songs, several languages, word-level timestamps | Yes | Creative Commons per song (varies, some non-commercial) | **Whisper evaluation**: WER + timing |
| [McGill Billboard](<https://ddmal.music.mcgill.ca/research/The_McGill_Billboard_Project_(Chord_Analysis_Dataset)>) | Expert chord annotations of ~900 Billboard Hot 100 songs (1958–1991) + precomputed chroma features | No | CC0 per [mirdata](https://mirdata.readthedocs.io/en/latest/_modules/mirdata/datasets/billboard.html); confirm on the DDMAL page | **Dashboard**: chord frequencies, common progressions, difficulty by decade. Optional: train a small chroma-to-chord classifier on the provided features |
| [Million Song Dataset](https://datadryad.org/dataset/doi:10.15146/R3467H) (your sample) | Metadata + Echo Nest features: key, mode, tempo, year, popularity, chroma per segment | No | Free for research; check the terms on millionsongdataset.com | **Dashboard**: catalogue view (keys, tempos, years). No chord labels, so no model training |
| Synthetic MIDI | Chord progressions you generate, rendered to audio | Yes | Yours | Controlled tests: labels are correct by construction |
| Your own recordings | You playing a few songs on guitar | Yes | Yours | **Demo material**, no copyright risk |

**Can you use Billboard and MSD?** Yes, for analysis and the dashboard. Neither contains audio, so they can't feed the end-to-end pipeline. GuitarSet and JamendoLyrics cover that.

**Demo choice.** Record yourself playing 2–3 public-domain songs (e.g. traditional folk). It avoids copyright, and it shows the pipeline works on real guitar audio.

## Use cases

Use case 1 cuts internal cost and is the Round 1 core. Use case 2 closes a gap: competitors already offer it, Chleo doesn't, and it reuses the same chord model at little extra cost. Pick the Round 2 MVP after staff feedback.

| # | Use case | What it does | Value | Why it fits a 40-person company | Build in |
| --- | --- | --- | --- | --- | --- |
| 1 | **Draft chord + lyric sheets** | Licensed song in → timed chord sheet with confidence highlights → freelancer reviews | Lower cost per sheet; more songs per month | Targets the biggest variable cost (20 freelancers); no new hires; human stays in the loop | Round 1 POC; MVP option A |
| 2 | **AI practice coach** | Student plays along to a song; the app listens through the microphone and shows which chord changes they missed | Keeps Chleo level with competitors who already offer it; premium feature for learners | Same chord model, so low extra build cost; no copyright issue in the audio (it is the student's own playing); reference sheet comes from the licensed catalogue | Round 1 "next step" slide; MVP option B |
| 3 | Difficulty grading | Scores each song by chord types, chord changes per minute, tempo, barre chords | Better course structure | Lets a small content team sort the catalogue into levels without manual review | Dashboard metric |

**Not in scope:** tab and melody transcription, generating new music, and processing songs the company has no licence for.

**Use case 2 adds compliance work.** Student recordings are personal data, so the GDPR section grows: consent, retention, deletion. That is extra work, but it gives the Round 2 compliance docs real substance.

## Competitors

Every major competitor already ships AI chords or AI playing feedback. Use case 1 keeps Chleo's cost per sheet competitive; use case 2 closes a feature gap they would otherwise fall behind on.

| Product | AI it ships | Overlap | Chleo's angle |
| --- | --- | --- | --- |
| Ultimate Guitar (Muse Group) | "Song chords by AI" from any YouTube link (2026); Practice Mode listens and scores playing (Jan 2024) | Use cases 1 and 2 | Human-checked sheets tied to lessons |
| Songsterr | AI tabs from YouTube or own recordings (~2025); "fairly accurate" but weak on techniques and solos (heise test) | Use case 1 | Human review fixes exactly those weak spots |
| Chordify | Chord and beat detection from audio (long-standing) | Use case 1 | Lyrics and lessons alongside the chords |
| Yousician | Listens and scores playing; AI tutor "June" (separate app); GuitarTuna Play auto-scrolls chord sheets | Use case 2 | Without a coach feature, Chleo falls behind the market leader |
| Deplike (Chordie AI) | AI feedback app; 250,000+ active users (company claim, ~Nov 2025) | Use case 2 | Same feature, tied to Chleo's own catalogue |
| Moises | Stem separation and chord detection; 50M registered users (Jan 2025) | Pipeline stages 1 and 3 | Possible vendor instead of building in-house |
| Fender Play | Video lessons with licensed songs; paid publishers for algorithmically generated chords (2019) | Overall platform | Proof that publishers expect payment for chord displays |

Source: own market research, `research/sources/online_guitar_learning_market.md` (Nov 2026), sections 2 and 6, with dated links to each claim.

## Round 1 deliverables

Round 1 shows Chleo three things: the business case in numbers, a pipeline that runs, and a trace of what the AI did.

### Research (`research/`)

- `sector_research.md`: online music-education market, how lesson platforms source chord sheets, licensing model
- `opportunities_risks.md`: AI opportunities vs. risks (accuracy, copyright, freelancer trust, vendor lock-in)
- `use_cases.md`: the three use cases above, with the fit argument

### PowerBI dashboard (`dashboard/`), 6 metrics

| Metric | Source | Stakeholder question it answers |
| --- | --- | --- |
| Chord accuracy by model and style | GuitarSet evaluation run | "How often is the AI right, and why this model?" |
| Lyric WER by language | JamendoLyrics evaluation run | "Can it handle our non-English songs?" |
| Low-confidence share per song | Pipeline output | "How much does a human still check?" |
| Most common chords and progressions by decade | McGill Billboard | "What do learners need to know first?" |
| Catalogue by key, tempo and year | Million Song Dataset sample | "What does a typical catalogue look like?" |
| Minutes and cost per song: manual vs. AI-assisted | Cost model (assumptions) | "What does it save?" |

### n8n POC (`poc/`)

1. Trigger: a file lands in a watched folder, or a form upload
2. HTTP call to a small Python service that runs Demucs, Whisper and the chord model
3. LLM node aligns chords and lyrics into a sheet
4. Output: the draft sheet goes to email or a Google Doc for the reviewer, flagged chords listed at the top

Keep the heavy audio work in the Python service; n8n only orchestrates. That service becomes the MVP backend in Round 2.

### LangSmith (`langsmith/`)

- Trace every pipeline run with `@traceable`: separation, transcription, chord recognition and alignment as child runs
- Log chord confidence and processing time as metadata on each run
- Dataset of ~10 songs with reference sheets; one evaluation run that scores chord accuracy and WER
- Screenshot evidence for the deck: one full trace, one evaluation table

### Cost and timeline (`cost_estimation/`)

Assumptions to state explicitly, each with a source or a "to validate with Chleo" note:

- Songs transcribed per month, and freelancer hours + hourly rate per song today
- Review time per song with an AI draft
- API cost per song (Whisper, LLM) or GPU hosting cost if self-hosted
- Build effort: POC days, pilot weeks, integration with their content system

## Round 2 deliverables

Round 2 turns the Round 1 pipeline into a clickable MVP and adds the business and legal package around it.

### Working MVP (`mvp/`)

Streamlit app, one capability end to end. Option A (sheet drafting) is shown below; option B (practice coach) swaps the upload for a microphone recording compared against a reference sheet.

1. Upload an audio file (or pick a demo song)
2. The pipeline runs, with a progress bar per stage
3. Output: chord sheet with chords above lyrics; low-confidence chords in a warning colour
4. Reviewer can edit a chord and export the sheet (PDF or text)
5. Link to the LangSmith trace for that run

The edited chords are saved as labelled examples. That proves the fine-tuning story without training anything yet.

### ROI and risk (`roi_risk_assessment.md`)

- Cost per song today vs. with AI drafts, from the Round 1 cost model
- 12- and 36-month ROI = (net benefit / total cost) × 100, with low / expected / high scenarios, an assumptions table and a break-even month
- Risk matrix: at least 6 risks across regulatory, technical, ethical and operational, each scored 1–5 for likelihood and impact (e.g. accuracy below target, freelancer pushback, copyright claims, API price changes, vendor dependency, student-recording misuse)

### EU AI Act (`compliance/eu_ai_act_compliance.md`)

- **Likely class: minimal risk.** Music transcription is not in Annex III (high-risk) and not a prohibited practice. Write down this reasoning step by step. The brief still asks for a 1–2 page conformity summary and a technical documentation outline, even at minimal risk.
- **Art. 4 AI literacy** applies to deployers: train staff and freelancers on what the tool can and can't do.
- **Art. 50 transparency:** check whether AI-drafted sheets must be marked as AI-generated. The human-review step and the "assistive editing" exception are the arguments to weigh.
- If they ever train a general-purpose model, GPAI copyright obligations apply. Not the case here; say so.

### GDPR (`compliance/gdpr_documentation.md`)

- **Data flows:** audio → Python service → Whisper / LLM API → sheet store. Mark where data leaves the EU.
- **Personal data:** singers' voices (personal data if identifiable, not biometric unless used to identify), freelancer accounts and correction logs, and student practice recordings if the practice coach is built (consent, short retention, easy deletion).
- **Watch-out:** correction logs can become freelancer performance monitoring. Limit their purpose to model improvement.
- **Legal bases:** contract for freelancers, legitimate interest for model improvement (with a balancing test).
- **Third-party transfers:** OpenAI / Anthropic as processors; DPA + EU–US Data Privacy Framework or SCCs.
- **Short DPIA** and data-subject rights (access, erasure of uploads).

### Strategic plan (`strategic_plan.md`)

- POC (done) → pilot → full rollout, with go/no-go criteria at each gate
- Pilot: 3–4 freelancers, ~50 songs, compare review time and accuracy against manual work
- KPIs: minutes per published sheet, chord accuracy after review, songs per month, freelancer satisfaction
- Commercialisation: the AI practice coach (use case 2) as a premium learner feature

### Final presentation

10–12 slides, 10 minutes + Q&A, for a panel of CEO, legal, CTO and operations. Business case, legal answer, live MVP demo with a backup recording. Slides due Week 9, Day 5. Expect "why not just use Chordify or Yousician?": the competitors table is the answer.

## Schedule and repo

Get the pipeline running on one song on day 1. Every other deliverable depends on it.

### Day by day (exact dates depend on your presentation slots)

1. **Day 1: pipeline + data.** Download GuitarSet, JamendoLyrics, Billboard. Run Demucs → Whisper → chord model on one song in a notebook. Record 2–3 demo songs yourself.
2. **Day 2: evaluation + dashboard.** Run the model benchmark (chords on GuitarSet, lyrics on JamendoLyrics), hand-label the 10 hard-case songs, export results to CSV, build the PowerBI dashboard.
3. **Day 3: POC + monitoring + cost.** Wrap the pipeline in a FastAPI service, build the n8n workflow, add LangSmith tracing, write the cost model. Rehearse.
4. **Round 1 presentation.** Present, collect feedback, write `round1_decision.md` within 24 hours.
5. **Day 4: MVP.** Streamlit front end on the FastAPI service. Record the POC demo.
6. **Day 5: package.** ROI/risk, EU AI Act, GDPR, use case definition.
7. **Day 6: strategy + deck.** Strategic plan, final deck, MVP backup recording, rehearsal.

### Repo structure

```
proj-capstone/
├── README.md
├── brief/                 # course instructions (saved from the portal)
├── plan/                  # this plan
├── data/                  # raw/ (gitignored), processed/, eval_results.csv
├── research/              # sector_research, opportunities_risks, use_cases
├── pipeline/              # separate.py, transcribe.py, chords.py, align.py, run.py
├── service/               # FastAPI app wrapping pipeline/ (used by n8n + MVP)
├── evaluation/            # chord accuracy (mir_eval), WER (jiwer)
├── dashboard/             # dashboard.pbix + dashboard_documentation.md
├── poc/                   # n8n poc_workflow.json + workflow_documentation.md
├── langsmith/             # dataset, eval script, screenshots
├── cost_estimation/       # cost_analysis.md, timeline_estimate.md
├── feedback/              # round1_decision.md
├── compliance/            # eu_ai_act_compliance.md, gdpr_documentation.md
├── mvp/                   # Streamlit app + mvp_documentation.md
├── use_case_definition.md
├── roi_risk_assessment.md
├── strategic_plan.md
├── presentation.pdf
├── requirements.txt
└── .env.example
```

One `pipeline/` package serves the notebook, the n8n POC and the MVP, so you build the hard part once.

## Risks and open questions

The biggest risk is chord accuracy on full band mixes. Present the real number and use it to justify human review.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Chord accuracy on full mixes is low (expect roughly 60–75%) | High | Medium | Report it honestly; human review is the design, not a patch; GuitarSet for clean numbers |
| Demucs + Whisper too slow on a laptop | Medium | Medium | Use 30–60 s clips; Whisper API; pre-process demo songs |
| Library install problems (madmom, Demucs on Apple Silicon) | Medium | High | madmom tested and working from GitHub; BTC and the template baseline as fallbacks |
| Live demo fails | Medium | High | Backup recording; cached results for demo songs |
| Scope creep (tabs, melody, more use cases) | Medium | High | MVP = use case 1 only |
| Compliance section shallow | Medium | Medium | Classify early; write obligations before the slides |
| Dataset licence differs from what is listed here | Low | Medium | Check each licence page before use; cite it in the README |

### Open questions

- [ ] Which chord model wins? Decided by the benchmark.
- [ ] Whisper local (faster-whisper, cached) or via API? Local keeps data in the EU; the benchmark shows whether local is fast enough.
- [ ] Which LLM for alignment: Claude or GPT?
- [ ] Exact presentation dates for Round 1 and Round 2
- [ ] Cost assumptions: what hourly rate and hours per song to assume for freelancers

## Sources

- [GuitarSet on Zenodo](https://zenodo.org/record/3371780) and [ISMIR 2018 paper](https://ismir2018.ismir.net/doc/pdfs/188_Paper.pdf)
- [JamendoLyrics (Hugging Face mirror)](https://huggingface.co/datasets/morgangautho/jamendolyrics)
- [McGill Billboard Project (DDMAL)](<https://ddmal.music.mcgill.ca/research/The_McGill_Billboard_Project_(Chord_Analysis_Dataset)>) and [mirdata loader (licence note)](https://mirdata.readthedocs.io/en/latest/_modules/mirdata/datasets/billboard.html)
- [Million Song Dataset (Dryad)](https://datadryad.org/dataset/doi:10.15146/R3467H)
- Copyright terms: EU Directives 2006/116/EC and 2011/77/EU, DSM Directive 2019/790; US Copyright Act and Music Modernization Act. From memory, so check before citing in Round 2.
