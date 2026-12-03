# AI chord and lyric sheets for a guitar-lesson platform

Ironhack AI Consulting Bootcamp capstone (Weeks 8–9), Ben Mayer.

**Client scenario:** Chleo is CEO of a small online guitar-lesson platform (20 full-time staff + 20 freelance music transcribers) and is wary of AI because it isn't transparent.

**Pitch:**

1. **AI-drafted chord and lyric sheets.** A pipeline drafts a timed chord sheet from a licensed song; freelancers review it instead of transcribing from scratch.
2. **AI practice coach.** The app listens to a learner play along and flags missed chord changes. Competitors already offer this; it reuses the same chord model at little extra cost.

Every chord carries a confidence score and every run is traced in LangSmith, so Chleo can see what the AI did. The models run as a serverless GPU service on Modal.

**MVP** (live, all on Modal; no n8n):

```
Web app: upload ──▶ GPU pipeline (Demucs → Whisper → BTC + beats → place chords (code) → label sections (LLM) → guardrail)
         ──▶ review editor: play along, fix chords and words on the beat ──▶ export .txt / .cho
                     └── traces ──▶ LangSmith
```

**POC** (Round 1): an n8n form sends the song to the same GPU pipeline and shows the draft on a static review or ready page.

## Status

| Round 1 item | Status | Location |
| --- | --- | --- |
| Sector + company size | Done | `research/sector_research.md` |
| Problem research | Done | `research/sector_research.md`, `research/sources/` |
| Opportunities and risks | Done | `research/opportunities_risks.md` |
| Use cases | Done | `research/use_cases.md` |
| Datasets | Done | `data/` |
| Chord model benchmark | Done: BTC large vocabulary picked | `evaluation/results/guitarset_summary.md` |
| Dashboard (Tableau) + docs | Done: 3 dashboards, 7 sheets | `dashboard/dashboard_v3.twbx`, `dashboard/dashboard_documentation.md` |
| n8n POC + docs | Done, tested live: upload a song (or a link), download the sheet as .txt or .cho | `n8n/`, design rule D1 in `plan/decisions.md` |
| LangSmith traces + evaluation | Done; linked to n8n (trace link, LLM step in the trace, section prompt in the Prompt Hub). Lyric benchmark done (12 songs × 4 Whisper setups) | `evaluation/langsmith_documentation.md`, screenshots in `langsmith/` |
| Model hosting (Modal GPU) | Done: live end to end (n8n execution 3957, 17 s per song, ~€0.004–0.045 per song) | `service/modal_app.py`, decision D2 in `plan/decisions.md` |
| Cost + timeline | Done | `cost_estimation/cost_analysis.md`, `timeline_estimate.md` |
| Round 1 decision | Done: KEEP, with the Round 2 priorities | `feedback/round1_decision.md` |

## Round 2

| Round 2 item | Status | Location |
| --- | --- | --- |
| Use case definition | Draft | `use_case_definition.md` |
| POC (n8n) + documentation | Done; demo recording to come | `n8n/poc_documentation.md`, `n8n/workflow.json` |
| **Working MVP**: upload a song, review and fix the draft, export | **Live:** https://ben-lukas-mayer--chord-sheets-demo.eu-west.modal.run (uploads need a passcode) | `mvp/mvp_documentation.md`, `service/` |
| ROI (12 / 36 months) and risk matrix | Draft | `roi_risk_assessment.md`, numbers from `cost_estimation/cost_model.py` |
| EU AI Act, GDPR | Draft: minimal risk; DPIA for freelancer review data; production hosted in the EU | `compliance/eu_ai_act_compliance.md`, `compliance/gdpr_documentation.md` |
| Strategic plan | Draft: internal tool first, then a tool for musicians | `strategic_plan.md` |
| Presentation | To do | |

## Structure

```
plan/             project plan and decision log (decisions.md)
research/         sector research, opportunities/risks, use cases; sources/ = full market report
data/             raw/ (gitignored, downloaded) and processed/ datasets; see data/README.md
pipeline/         audio pipeline: separation, transcription, chords, alignment
service/          Modal app: GPU pipeline (L4), the MVP web app (demo/), the endpoint the n8n POC calls; modal.sh runs the CLI with .env
evaluation/       chord accuracy (mir_eval) and lyric WER (jiwer)
dashboard/        Tableau workbook (.twbx), its data tables and documentation
n8n/              n8n workflow export + documentation
langsmith/        screenshots of the LangSmith trace and experiments (code in pipeline/ and evaluation/)
cost_estimation/  cost analysis and timeline
feedback/         Round 1 decision
compliance/       EU AI Act and GDPR documentation (Round 2)
use_case_definition.md, roi_risk_assessment.md, strategic_plan.md   Round 2 documents
mvp/              MVP documentation (Round 2); the MVP itself is service/demo_app.py + service/demo/
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add API keys
service/modal.sh deploy service/modal_app.py   # deploy the pipeline endpoint (Modal token in .env)
```

Datasets are not in the repo. Download instructions are in `data/README.md`.

## Data

Public or synthetic data only, as the brief requires. The demo uses openly licensed datasets (GuitarSet, JamendoLyrics, McGill Billboard, Million Song Dataset) and the author's own recordings. In production, the system would run on the client's licensed song catalogue.
