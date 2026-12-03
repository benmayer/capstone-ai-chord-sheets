# LangSmith: tracing and evaluation

**Why:** the app shows *that* a sheet was made. LangSmith shows *how*: which model produced each part, how long it took, how sure it was, and whether a change to the pipeline made results better or worse. That's the evidence behind Chleo's transparency question.

Workspace: EU region (`eu.smith.langchain.com`), so trace data stays in the EU. Key and settings in `.env` (see `.env.example`).

## 1. Traces: what happens inside one song

Project **`chord-sheet-pipeline`**. Every run of `pipeline/transcribe.py` is recorded as a tree:

```
Chord sheet pipeline            chain   song, models, stats; tag needs-review / no-flags
 ├─ Separate vocals (Demucs)    tool    path to vocals stem (cached after first run)
 ├─ Transcribe lyrics (Whisper) tool    lyric lines + words with timestamps, language
 └─ Detect chords (BTC)         tool    every chord with start, end, confidence, needs_review
```

| Traced run: *HILA – Give Me The Same* | |
| --- | --- |
| Total | 96.6 s (Whisper 89.7 s, BTC 6.9 s, Demucs cached) |
| Chords | 103, mean confidence 0.80, **2 flagged** → tag `needs-review` |
| Metadata | title, artist, language, chord count, flagged count (filterable in the UI) |

**How to read it:** open the project → click a run → the left panel is the tree, the right shows each step's inputs and outputs. Filter by tag `needs-review` to see only songs that need a freelancer.

Instrumentation is one decorator per step (`@traceable`), so it costs nothing when tracing is off. Audio is never uploaded, only file paths, chords and lyrics (public CC-licensed test songs).

The same tree is recorded when the pipeline runs on Modal (`service/modal_app.py`), tagged `modal` and `L4` with `cold_start` in the metadata, so laptop and cloud runs can be compared side by side.

### The n8n POC and LangSmith are linked

```
Chord sheet pipeline            chain   tags modal, L4, n8n; metadata n8n_execution_id, n8n_url
 ├─ Separate vocals (Demucs)    tool
 ├─ Transcribe lyrics (Whisper) tool
 ├─ Detect chords (BTC)         tool
 └─ Draft sheet                 chain   pipeline/sheet.py (since 2026-12-01; before: posted by n8n)
     ├─ Place chords on words (code)       tool
     ├─ Label sections (LLM)               chain
     │   └─ ChatOpenAI                     llm    prompt, tokens, cost (wrap_openai)
     └─ Assemble sheet + guardrail (code)  tool
```

- **n8n → LangSmith:** n8n passes its execution id and URL to Modal, which stamps them on every run. Filter the project on `n8n_execution_id` to find a run's trace.
- **LangSmith → n8n:** the trace's `n8n_url` opens the execution; the n8n result page links to the trace.
- **The LLM step** runs inside the service since 2026-12-01, so it is an ordinary child run of the trace. In Round 1 n8n posted it as a child run itself (`POST /runs` with the parent's `trace_id` and `dotted_order`); either way one trace holds every step with tokens and cost. Example (execution 4057, Color Out): Demucs 13.0 s, Whisper 5.8 s, BTC 2.2 s, LLM 4.4 s (584 in / 52 out, $0.0007), 21.5 s for the pipeline.
- **Sample runs** have no trace.

### The section prompt is versioned in LangSmith

Prompt `chord-sheet-section-labels` (Prompts page, tag `production`). The service pulls the tagged version on every run (MVP and POC); the trace records `prompt_commit` and `prompt_source`. To change it: commit a new version, test it, then move the `production` tag. Playground experiments on a section-label dataset are planned for the MVP.

Run metadata is kept clean: the Modal secret uses the `LANGCHAIN_*` variable names (the SDK copies `LANGSMITH_*` into metadata), and the region shows as `compute_region: not pinned`, `routing_region: eu-west`. Laptop runs still show the `LANGSMITH_*` keys.

## 2. Evaluation: is a model good enough, and is it getting better?

**Dataset `guitarset-chords`:** 180 GuitarSet clips (CC BY 4.0). Each example holds the clip id and two references: the lead-sheet chords and the chords actually played. Metadata: style, player, tempo, so results can be grouped by style.

**Experiments:** one per model, same dataset, scored by code (mir_eval), not by an LLM judge. Chord accuracy has a right answer, so a deterministic scorer is cheaper and more reliable.

| Evaluator | Measures |
| --- | --- |
| `majmin` | Share of time the major/minor chord is right (vs. lead sheet) |
| `sevenths` | Same, including 7th chords (vs. what was played) |
| `root` | Root note right |
| `errors_flagged` | Per clip: share of wrong time the model flagged itself |
| `flag_precision`, `flag_recall`, `time_flagged` | Across all clips (summary evaluator): does the "unsure" flag work? |

**Results (180 clips):**

| Model | maj/min | 7ths | root | Flag precision | Flag recall | Time flagged |
| --- | --- | --- | --- | --- | --- | --- |
| **BTC large vocabulary** | **0.76** | **0.67** | **0.80** | **0.61** | **0.25** | 9% |
| madmom DeepChroma | 0.75 | 0.53 | 0.78 | n/a (no confidence) | | |
| Template baseline | 0.57 | 0.45 | 0.65 | 0.98 | 0.00 | 0.2% |

The accuracy numbers match the local benchmark (`results/guitarset_summary.md`) exactly, so LangSmith now holds the reference results for future comparisons.

### Where to see the scores

Scores from `langsmith_eval.py` are written inside `evaluate()`, so they appear as columns on each experiment (*Datasets & Experiments → guitarset-chords → Experiments*, then *Compare*), not on the *Evaluators* page, which lists evaluators defined in the UI. Experiments belong to their dataset, not to the tracing project. Prompts, datasets and experiments can be attached to the LangSmith "agent" `chord-sheet-pipeline` in the UI (done by hand).

### Lyrics: dataset `jamendo-lyrics`, four Whisper setups

**Dataset:** 12 JamendoLyrics songs (CC licences), 3 each in English, French, German and Spanish. Each example holds the song id and the true lyrics as words with their hand-annotated start times. Export: `langsmith/dataset_jamendo_lyrics.json`.

**Experiments:** Whisper small and medium, each on the full mix and on the vocals isolated by Demucs. Transcribed on Modal (L4 GPU, `evaluation/modal_lyrics.py`, 2026-11-30), then scored by `evaluation/langsmith_lyrics.py`. Code evaluators again: `wer`, `within_300ms` (share of correctly heard words that start within 0.3 s of the true time: what placing chords needs), `timing_median_s`, `language_ok`, `runtime_s`, plus `corpus_wer` over all songs (weighted by song length).

| Setup | WER (mean) | Corpus WER | Words within 0.3 s | Language right | Seconds on L4 |
| --- | --- | --- | --- | --- | --- |
| small, full mix | 0.73 | 0.64 | 54% | 11 / 12 | 3.8 |
| medium, full mix | 0.70 | 0.61 | 69% | 11 / 12 | 5.9 |
| small + Demucs | 0.37 | 0.34 | 83% | 12 / 12 | 17.6 |
| **medium + Demucs (pipeline)** | **0.29** | **0.28** | **87%** | **12 / 12** | 20.2 |

WER by language (medium + Demucs): German 0.13, Spanish 0.25, English 0.35, French 0.44.

**What it shows:**
- **Demucs is what makes lyrics usable:** WER more than halves (0.70 → 0.29) and timing improves from 69% to 87% of words within 0.3 s. Its ~13 s on the GPU is worth it. On the full mix Whisper often hears only a fraction of the words.
- **Medium beats small** once vocals are isolated (0.29 vs 0.37), for 2.6 s more. The 2-song pilot run had suggested they were equal; 12 songs say otherwise.
- **About 1 word in 4 still needs fixing.** That's higher than the cost model's expected 0.20 (see `cost_estimation/cost_analysis.md`), and French is weakest. The freelancer review remains essential for lyrics as well as chords.

### Lyrics, round 2: voice filter off, and an LLM that merges two transcripts (2026-12-02)

**Why.** Reviewing HILA in the demo, a freelancer had to type in whole missing lines. Scored against the reference: WER 0.34, and **74% of the errors were missed words**, not misheard ones (81 of 110). Suspect: Whisper's voice filter (Silero VAD), which cuts what it thinks is silence before Whisper listens.

**Runs** (same 12 songs, plus HILA as a 13th, Whisper medium on Demucs vocals, Modal L4):
- `evaluation/modal_lyrics_vad.py`: filter on vs. off (and off with the language given), in the same container.
- `evaluation/lyrics_llm_merge.py`: gpt-5.4-mini gets both transcripts as timed lines and returns the lyrics, either by **selecting** line ids (code keeps Whisper's words and times) or by **rewriting** the lines.
- Results: `evaluation/results/lyrics_vad.csv`, `lyrics_merge.csv`.

| Setup (12 benchmark songs) | WER (mean) | Missed | Wrong | Made up | HILA |
| --- | --- | --- | --- | --- | --- |
| Filter on (today's pipeline) | 0.274 | 296 | 484 | 79 | 0.28 |
| Filter off | 0.329 | 318 | 633 | 129 | 0.21 |
| Filter off, language given | 0.273 | 227 | 453 | 196 | 0.14 |
| Code merge (on + off words in the gaps) | 0.307 | 188 | 513 | 193 | 0.22 |
| Best of the two, if we knew which (ceiling for picking) | 0.258 | | | | 0.14 |
| LLM selects lines | 0.332 | 374 | 428 | 205 | 0.18 |
| **LLM rewrites from both** | **0.230** (2nd run 0.238) | 314 | 328 | **22** | **0.13** |

WER from Whisper's line text (fair to French: the word list splits "qu'il" into "qu'" + "il", which the scorer counted as an error; scored from words, the filter-on baseline was 0.306). Missed / wrong / made-up counts are from the word list.

**What it shows:**
- **Turning the filter off alone doesn't help on average.** It finds missed lines (missed words −23%) but makes up 2.5× as many. On one German song it guessed the language from the instrumental intro and transcribed in Welsh (WER 1.0). **Always pass the language** (the catalogue knows it).
- **Each setting fails badly on different songs** (filter on: Pure Mids 0.84; filter off: Freifliegen, Musik). So listening twice and combining is the right idea.
- **The LLM is the better combiner when it may rewrite:** −16% WER against today (0.274 → 0.230), better on 5 songs, equal on 5, worse on 2 (both French). Biggest gains where lines went missing (HILA 0.28 → 0.13, Pure Mids 0.84 → 0.44). It almost never makes words up (22 vs 79).
- **Selecting whole lines is worse than either transcript:** the right line often exists only half-right in each version.
- **Words in neither transcript: 82 of 2,945 (2.8%),** mostly French contractions written as one word; a few real inventions ("brillo", "entfliehn"). Flag these for the reviewer.
- **Cost:** about 1,400 input + 300 output tokens per song, plus a second Whisper pass (~8 s on the L4).
- **Small sample** (12 songs, 2 LLM runs). Re-check on the 20 hand-labelled songs before relying on the size of the gain.

### Section labels: dataset `section-labels`, baseline (2026-12-01)

Does the LLM split a song into sections where a person would, and name repeated parts the same way? `evaluation/section_labels.py` scores the exact function the service runs (`pipeline/sheet.py` `label_sections`).

- **Data:** 74 JamendoLyrics songs (4 languages, CC licences) as numbered lyric lines, the prompt's own input (`{"payload": ...}`, so the dataset also works in the Playground). The transcriber's blank lines give the true stanza starts; stanzas with identical text are repeats (usually the chorus). 5 songs with no usable structure are left out. Split by language into **dev (38)** for prompt work and **test (36)** for the final check.
- **Scores (code, free):** `format_ok` (valid JSON, ascending, starts at line 0), `allowed_labels`, `boundary_precision / recall / f1` (section starts vs. stanza starts; also ±1 line), `repeats_consistent` (identical stanzas get the identical label), `sections_per_stanza` (below 1 = stanzas merged).
- **Not covered yet:** whether a name is right (verse vs. bridge). That needs hand labels; the data can't say.

| Prompt `1e367893` (production), gpt-5.4-mini | All 74 | Dev | Test |
| --- | --- | --- | --- |
| Format OK | 96% | 100% | 92% |
| Allowed labels | 100% | 100% | 100% |
| Boundary precision | 0.87 | 0.84 | 0.90 |
| Boundary recall | 0.62 | 0.60 | 0.63 |
| Boundary F1 (±1 line) | 0.70 (0.74) | 0.68 (0.73) | 0.73 (0.75) |
| Repeats labelled consistently | 64% | 64% | 63% |
| Sections per stanza | 0.74 | 0.78 | 0.70 |

**What it shows:**
- **When it starts a section, it is usually right** (precision 0.87), but **it misses about 4 in 10 stanza starts**: it merges stanzas into longer sections. Part of that is fair (a verse can span two stanzas), which is why the names need hand labels.
- **The chorus isn't always called the chorus:** a third of repeated stanzas get different labels, mostly because one copy is merged into the verse before it. For a freelancer that is the most visible error.
- **3 test songs had broken order:** two sections on the same line, or line numbers out of order. Harmless on the sheet (the label lands on the right line), but worth fixing in code.
- **Clean lines are an upper bound.** In production the LLM gets Whisper's lines (fewer, longer, some words missing), so expect lower scores there.

### What the lyric data can't tell us, and the chords test (2026-12-01)

**The stanza breaks are a stand-in, not ground truth.** JamendoLyrics has no section names and no section timing, only the transcriber's blank lines. To judge labels properly we need what a freelancer uses: lyrics **and** the music (repeated chord progressions, repeated melody, energy, gaps in the singing, sections in multiples of 4 bars). The pipeline already measures most of this. Plan: give the LLM one row per line or bar with time, chords, energy and repeats, and score it against **hand labels made by listening** (20 JamendoLyrics songs, `evaluation/make_label_sheets.py` builds bar-by-bar sheets for that).

**First check: can the chords alone show the structure?** `evaluation/billboard_sections.py`, dataset `billboard-sections`: 50 McGill Billboard songs (random, 4/4, no duplicates), where musicians annotated the sections and the chords bar by bar. The LLM gets only numbered bars of chords: no title (so it can't recall a famous song), no lyrics.

| 50 Billboard songs, chords only | gpt-5.4-mini | No-AI baseline |
| --- | --- | --- |
| Boundary F1 (±1 bar) | **0.52** (0.59) | 0.27 (0.40): a new section every 8 bars |
| Bars with the right section type | 45% | 36%: call every bar "Verse" |
| Chorus found (F1 per bar) | 0.25 | |

**What it shows:** chords show *where* sections change (about twice the baseline), but barely *what* they are. Finding the chorus needs the lyrics (the chorus repeats its words) and the energy. So the signals are complementary, which is the case for giving the LLM all of them.

## What we learned: the flag helps, but it doesn't replace listening

- When BTC flags a chord, it **is wrong 61% of the time**, against 24% for chords overall: a flagged chord is **2.6× more likely** to be wrong. The flag points the reviewer to the right places.
- But it **catches only 25% of the errors**. Three in four wrong chords look confident.
- **Consequence:** the freelancer must still listen through the whole song; the flag is a priority list, not a filter. The cost model already assumes a full listen-through (`cost_estimation/cost_analysis.md`), and the review page should say so.
- **Next:** test a higher threshold (e.g. 0.7) as a new experiment. It should catch more errors at the cost of more flags; LangSmith's comparison view shows the trade-off directly.

## How to run

```bash
.venv/bin/python pipeline/transcribe.py song.mp3 --title "..." --artist "..."   # one traced run
.venv/bin/python evaluation/langsmith_eval.py                                    # all three models
.venv/bin/python evaluation/langsmith_eval.py --models btc_large_vocab --limit 5 # quick check
caffeinate -i service/modal.sh run --detach evaluation/modal_lyrics.py           # lyrics: transcribe 12 songs on Modal
.venv/bin/python evaluation/langsmith_lyrics.py                                  # lyrics: 4 experiments in LangSmith
.venv/bin/python evaluation/section_labels.py --split dev                       # section labels (prompt tag production)
.venv/bin/python evaluation/billboard_sections.py                             # sections from chords alone (Billboard)
```

In LangSmith: *Datasets & Experiments → guitarset-chords → select experiments → Compare* to see per-clip differences between models.

## Limits

- GuitarSet is solo guitar. The 10 hand-labelled Jamendo songs (`hard_case_songs.md`) become a second dataset for full mixes.
- Lyrics: 12 songs, 3 per language, so per-language numbers rest on 3 songs each. Non-polyphonic songs only (one lead singer). Runtimes include loading the Whisper model.
- The 0.7 flag-threshold test is optional; it can probably be recomputed from stored confidences without a rerun (not checked).
- Free plan: 5,000 traces a month (3,627 used on 2026-11-30). The chord benchmark (180 clips per model) is the main cost; the lyric benchmark added 48.
