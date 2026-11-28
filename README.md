# AI chord and lyric sheets for a guitar-lesson platform

Ironhack AI Consulting Bootcamp capstone (Weeks 8–9), Ben Mayer.

**Client scenario:** Chleo is CEO of a small online guitar-lesson platform (20 full-time staff + 20 freelance music transcribers) and is wary of AI because it isn't transparent.

**Pitch:**

1. **AI-drafted chord and lyric sheets.** A pipeline drafts a timed chord sheet from a licensed song; freelancers review it instead of transcribing from scratch.
2. **AI practice coach.** The app listens to a learner play along and flags missed chord changes. Competitors already offer this; it reuses the same chord model at little extra cost.

Every chord carries a confidence score and every run is traced in LangSmith, so Chleo can see what the AI did.

## Status

| Round 1 item | Status | Location |
| --- | --- | --- |
| Sector + company size | Done | `research/sector_research.md` |
| Problem research | Done | `research/sector_research.md`, `research/sources/` |
| Opportunities and risks | Done | `research/opportunities_risks.md` |
| Use cases | Done | `research/use_cases.md` |
| Datasets | Done | `data/` |
| Chord model benchmark | Done: BTC large vocabulary picked | `evaluation/results/guitarset_summary.md` |
| Dashboard (Tableau) + docs | Data and docs done; workbook to build | `dashboard/` |
| n8n POC + docs | Done, tested live | `poc/`, design rule in `plan/decisions.md` |
| LangSmith traces + evaluation | Done (screenshots to add) | `evaluation/langsmith_documentation.md`, `langsmith/` |
| Cost + timeline | Done | `cost_estimation/cost_analysis.md`, `timeline_estimate.md` |
| Round 1 decision | After presentation | `feedback/round1_decision.md` |

## Structure

```
brief/            course instructions (brief, rubric, deliverables, presentation guides)
plan/             project plan and decision log (decisions.md)
research/         sector research, opportunities/risks, use cases; sources/ = full market report
data/             raw/ (gitignored, downloaded) and processed/ datasets; see data/README.md
pipeline/         audio pipeline: separation, transcription, chords, alignment
service/          FastAPI service wrapping the pipeline (used by n8n and the MVP)
evaluation/       chord accuracy (mir_eval) and lyric WER (jiwer)
dashboard/        PowerBI .pbix + documentation
poc/              n8n workflow export + documentation
langsmith/        tracing setup, evaluation dataset, screenshots
cost_estimation/  cost analysis and timeline
feedback/         Round 1 decision
compliance/       EU AI Act and GDPR documentation (Round 2)
mvp/              Streamlit MVP (Round 2)
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add API keys
```

Datasets are not in the repo. Download instructions are in `data/README.md`.

## Data

Public or synthetic data only, as the brief requires. The demo uses openly licensed datasets (GuitarSet, JamendoLyrics, McGill Billboard, Million Song Dataset) and the author's own recordings. In production, the system would run on the client's licensed song catalogue.
