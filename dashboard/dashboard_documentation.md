# Dashboard: can AI draft our chord sheets?

**Audience:** Chleo (CEO) and the content team lead. **Tool:** Tableau Desktop Public Edition (free; the packaged workbook is `dashboard/dashboard_v3.twbx`, data included). It replaces PowerBI, whose Desktop app is Windows-only; agreed alternative per the Round 1 deliverables.

**The three questions it answers, one dashboard each:**

1. **Is the AI good enough?** Accuracy, where it fails, how much a human still checks.
2. **What do learners need?** The chords and difficulty of real chart songs.
3. **What does it save?** Cost per sheet, manual vs. AI-assisted.

## Metrics

| # | Metric | Chart | Data (`dashboard/data/`) | Stakeholder question |
| --- | --- | --- | --- | --- |
| 1 | Chord accuracy by model: simple (major/minor) and 7th chords | Grouped bar, two shades per model, each labelled with its own value; speed in the caption | `model_benchmark.csv` | "How often is the AI right, and why this model?" |
| 2 | Chord accuracy by music style | Highlight table, model × style | `model_benchmark.csv` | "Which songs will need the most review?" |
| 3 | Lyric word error rate by language and setup | Grouped bar | `lyrics.csv` | "Can it handle our non-English songs?" |
| 4 | Share of chords flagged for review per song | Histogram + average line | `review_share.csv` | "How much does a human still check?" |
| 5 | Most-played chords by decade | Bar, top 10, decade filter | `billboard_chords.csv` | "What should beginners learn first?" |
| 6 | Song difficulty with and without a capo | Stacked 100% bar | `difficulty_share.csv` (from `billboard_songs.csv`) | "How much of the catalogue suits beginners?" |
| 7 | Minutes and cost per sheet: manual vs. AI-assisted | Side-by-side bar + KPI | `cost_per_sheet.csv` | "What does it save?" |

Supporting view (optional): catalogue keys and tempos, `msd_songs.csv` (10,000 songs).

## Screenshots

Workbook: `dashboard_v3.twbx` (Tableau Public; open it to see captions and tooltips).

**Is the AI good enough?** (sheets 1–4)

![Is the AI good enough?](is-ai-good-enough.png)

**What does it save?** (sheet 7)

![What does it save?](what-does-it-save.png)

**What do learners need?** (sheets 5–6)

| Most-played chords | Difficulty with and without a capo |
| --- | --- |
| ![Most-played chords](most-common-chords.png) | ![Difficulty](difficulty.png) |

Single sheets: [model accuracy](model-accuracy.png), [accuracy by style](accuracy-by-genre.png), [lyrics WER](lyrics-wer.png), [review share](human-review-share.png), [cost](cost.png).

## Key findings so far

- **BTC large vocabulary** is the pick: 0.76 maj/min accuracy (ties the best), +14 points on 7th chords, 0.09 s per 30 s clip, confidence per chord. See `evaluation/results/guitarset_summary.md`.
- Rock and singer-songwriter: about 0.9 accuracy. Jazz and funk: 0.58–0.67, so that's where review time goes.
- About 1 in 7 chords per song (14%) is flagged for review. A flagged chord is wrong 61% of the time, but flags catch only 25% of errors, so the reviewer still listens to the whole song.
- Lyrics: separating the vocals first (Demucs) cuts the word error rate from 0.70 to 0.29 (Whisper medium, 12 songs). On the full mix, Whisper heard no vocals at all on 3 songs.
- With a suggested capo position, **beginner-level Billboard songs rise from 97 to 244 of 890** (2.5×). A cheap add-on to the chord sheets.
- G, C, D, A and E are the most-played chords in every decade.

## Build guide (Tableau Desktop Public Edition)

**Data:** *Connect → Text file*, add each CSV as its own data source (no joins needed). Run `.venv/bin/python dashboard/prepare_data.py` first to refresh the files.

| Sheet | Steps |
| --- | --- |
| 1 Model accuracy | Source `model_benchmark`. *Measure Values* (AVG majmin and AVG sevenths only) → Columns and Label (format 0%); *model* then *Measure Names* → Rows, so each model has two bars; *Measure Names* → Colour (dark blue major/minor, light blue 7th). Seconds per clip go in the caption, not on the bars |
| 2 Accuracy by style | *style* → Columns, *model* → Rows, *AVG(majmin)* → Colour + Label, mark type Square |
| 3 Lyrics WER | Source `lyrics`. *language* → Columns, *setup* → Colour + Columns, *AVG(wer)* → Rows. Add a reference line at the overall average |
| 4 Review share | Source `review_share`. *flagged_share* → Columns, *Bins* (size 0.05) → histogram; Filter *hard_case_set* = False; the average (14%) is stated in the caption |
| 5 Common chords | Source `billboard_chords`. *chord* → Rows, *SUM(seconds)* → Columns, Top 10 filter by SUM(seconds); *decade* → Filters (show as single-value list); Colour by *open_chord* |
| 6 Difficulty | Source `difficulty_share` (long format, made by `prepare_data.py`). *capo_setting* → Rows, *SUM(share)* → Columns, *difficulty* → Colour, *SUM(share)* → Label |
| 7 Cost | Source `cost_per_sheet`. Filter *scenario* = expected (or show all three side by side). *process* → Columns, *cost_eur* and *minutes* → Rows. KPI text from `cost_estimation/cost_analysis.md`: €38 → €18 per sheet, payback 2.9 months |

**Dashboards:** "Is the AI good enough?" (1–4), "What do learners need?" (5–6), "What does it save?" (7). Each dashboard and sheet title states the answer, not the topic. A bar's label always shows that bar's own value; each sheet's caption says what it measures, the result and the details.

**Save:** *File → Save As → Tableau Packaged Workbook (.twbx)* into `dashboard/dashboard_v3.twbx`. Every source must be packaged (or extracted), not linked to a local path, or the workbook breaks on another computer.

## Data and assumptions

| Source | What it is | Licence |
| --- | --- | --- |
| GuitarSet | 180 accompaniment clips with true chords; model scores from `evaluation/run_guitarset.py` | CC BY 4.0 |
| JamendoLyrics | 80 songs, 4 languages, word-timed lyrics. WER on 12 of them (3 per language), transcribed on Modal (`evaluation/modal_lyrics.py`); review share on 67 songs plus 12 hard test songs (`run_review_share.py`) | CC per song |
| McGill Billboard | Expert chord annotations of 890 chart songs, 1958–1991 | CC0 |
| Million Song Subset | 10,000-song metadata and audio features | Research use |

- **Open chord:** a chord a beginner can play without a barre (C, A, G, E, D, Am, Em, Dm and their common 7th/sus forms). List in `prepare_data.py`.
- **Difficulty:** Beginner = at least 90% of playing time on open chords and at most 6 different chords; Advanced = under 50% open or more than 12 chords; else Intermediate. A rule of thumb, to validate with Chleo's teachers.
- **Capo:** the fret (0–7) that maximises open-chord playing time.
- **Cost model:** `cost_estimation/cost_model.py` (assumptions table with sources; expected / pessimistic / optimistic scenarios).

## Limits

- GuitarSet is solo guitar; full mixes are harder. The 10 hand-labelled Jamendo songs measure that (pending).
- Billboard covers 1958–1991 only; today's charts may differ.
- Review share uses the model's own confidence. Checked in LangSmith (`evaluation/langsmith_documentation.md`): a flagged chord is wrong 61% of the time, but flags catch only 25% of errors, so the review stays a full listen-through.
