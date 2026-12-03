# MVP documentation: chord sheet draft and review editor

*Round 2, December 2026. The working MVP for use case 1. The POC it builds on: [`../n8n/poc_documentation.md`](../n8n/poc_documentation.md).*

**Live:** https://ben-lukas-mayer--chord-sheets-demo.eu-west.modal.run

**What it is:** a single web page where a freelancer uploads a song, watches the AI draft the sheet stage by stage, then plays along, fixes the unsure chords and the lyrics on the beat, and exports the finished sheet. It is the review step, the place where the time saving is made or lost, so it is what the pilot would test.

**Everything runs on Modal:** the page, the job API and the GPU pipeline. n8n is not part of the MVP; it was the POC.

## What a user can do

| Step | What happens | AI involved |
| --- | --- | --- |
| 0. **Log in** | One shared password opens the app; the session lasts 30 days on that browser | |
| 1. **Open an example** | A real run of *HILA – Give Me The Same* (CC BY-ND) opens straight away | Pre-computed |
| 2. **Or upload a song** (Transcribe Song) | mp3, wav, m4a, flac or ogg, up to 50 MB. Title and artist are filled in from the file's tags as soon as it is dropped (read in the browser); whatever is missing has to be typed before the GPU starts. The page shows each stage with its seconds: separation, lyrics, chords, beats, sheet | Demucs, Whisper, BTC, madmom beat tracking, LLM, all running on a GPU |
| 3. **Listen** | Lyrics view and Chords view; the current line and chord light up. Click any chord, beat or word to play from there. Capo toggle (0–7) | |
| 4. **Review** (Edit sheet, or E) | One bar per line, chords in beat boxes, the words sung on each beat underneath. Unsure chords in a warning colour; **Next unsure** jumps to the next one. Hover a beat to hear it, confirm the chord or type a new one. Type or drag words to fix lyrics and their timing. Add or rename sections on any bar. Undo | Shows the model's confidence per chord |
| 5. **Finish review** | Review time (measured while the editor is open), what the AI produced vs what you changed | |
| 6. **Export** | Text (.txt, chords above lyrics) or ChordPro (.cho), with the fixes, lyric edits, section names and capo | |
| 7. **Transparency panel** | Processing time per stage, cost of this run, pipeline checks (guardrail), **open this run in LangSmith** | Every step and the LLM call in one trace |

Work is saved in the browser as you go (autosave, with the previous version kept). Older save formats still load, so no review is lost after an update.

## Architecture

```
Browser (service/demo/index.html, one file, no framework)
   │  POST /api/login (session cookie) · GET examples · POST /api/jobs (song) · GET /api/jobs/{id} (poll)
   ▼
Modal web function "demo" (small CPU container, service/demo_app.py, FastAPI)
   │  .remote() in a background thread · job progress in a Modal Dict
   ▼
Modal GPU class "Pipeline" (L4, service/modal_app.py), the same class the n8n POC calls
   Demucs → faster-whisper → BTC + beat tracking → pipeline/sheet.py (place chords, LLM section labels, guardrail)
   │
   └── trace per run ──▶ LangSmith (EU)
```

| Choice | Why |
| --- | --- |
| **One service for POC and MVP** | n8n, the MVP page and the evaluations call the same `pipeline/` code, so a fix or a prompt change reaches all three at once |
| **Two containers: a cheap CPU one for the page, a GPU one for the models** | The page loads in about a second and costs next to nothing when idle; the GPU only starts when a song is uploaded and stops 2 minutes after the last one |
| **The page polls a job instead of waiting on one long request** | A cold GPU can take minutes to start; the page shows "GPU asleep / waking" and the progress of each stage instead of hanging |
| **Plain HTML page instead of Streamlit** | Needs a custom audio-synced editor (beat boxes, drag and drop, play from a word) that Streamlit can't do well; nothing to install for the user |
| **Design rule D1 in the editor too** | The editor shows the chord model's chords and confidence; nothing in the page or the LLM changes a chord, only the reviewer does |

## Error handling

| Situation | What happens |
| --- | --- |
| Not logged in, or wrong password | Every API call answers 401 and the page shows the login; a wrong password waits 1 s to slow guessing. Strangers can't see the examples or spend GPU time |
| File too large (> 50 MB) or not audio | 413 / 415 with the reason, before any GPU time is used |
| More than 40 songs in a day | 429 "daily limit reached": a spending cap (at most ~€0.20–2 a day) |
| GPU asleep | The header shows "GPU asleep" with a **wake up** button that starts the GPU before uploading |
| Service unreachable | The header says "service unreachable" |
| A pipeline stage fails | The job is marked as an error with the reason; the page says "The pipeline failed" instead of waiting forever |
| The GPU call itself fails (container crash, timeout) | The background thread records the error on the job, so the page stops waiting |
| Network error while polling | The page shows "Network error" and the reason |
| LLM unavailable (no key, outage) | The sheet still comes out, correct, without section labels |
| LangSmith unreachable | The embedded copy of the prompt is used; no trace link; the page says "No LangSmith trace for this run" |
| Guardrail fails (sheet differs from what the models heard) | Shown under Pipeline checks; the sheet goes to review |
| Browser storage unavailable (private mode) | Editing works; nothing is saved between visits |

**Privacy by design:** an uploaded song and its separated vocals are deleted from the GPU right after the run. The result, and the two separated tracks the mixer plays (vocals, music), are deleted from the job store as soon as the page has received them; tracks a closed page never fetched are deleted after an hour.

## How to run it

**Locally, examples only (no GPU, no keys):**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
.venv/bin/uvicorn --factory service.demo_app:create_app --port 8766
# open http://127.0.0.1:8766 and pick the example
```

The example audio (`service/demo/examples/hila.mp3`) isn't in git (`*.mp3` is ignored): download *HILA – Give Me The Same* from the JamendoLyrics dataset (`data/README.md`) and copy it there, or the example plays without sound.

**Deployed, with uploads:**

```bash
cp .env.example .env    # fill in MODAL_TOKEN_ID / SECRET, OPENAI_API_KEY, LANGSMITH_*, DEMO_KEY
service/modal.sh deploy service/modal_app.py
# prints the URL of the "demo" function: https://<workspace>--chord-sheets-demo.eu-west.modal.run
```

`service/modal.sh` runs the Modal CLI with the token from `.env`. The deploy sends only the LangSmith settings, `OPENAI_API_KEY` and `DEMO_KEY` to Modal as secrets. The first upload after a deploy waits for the GPU image to start (minutes); later songs take about 15–40 s.

**Before a demo:** open the page, log in and let it warm the GPU about 10 minutes ahead; send a song at least every 20 minutes to keep it warm.

## Repo structure (MVP parts)

```
pipeline/
  transcribe.py      audio → timed chords + timed lyrics (Demucs, faster-whisper, BTC; LangSmith tracing)
  sheet.py           place chords (code) → section labels (LLM, prompt from the LangSmith Hub) → sheet + guardrail
evaluation/
  chord_models.py    BTC and the other benchmarked chord models (used by the service)
service/
  modal_app.py       Modal app: GPU class Pipeline (n8n endpoints + demo jobs) and the demo web function
  demo_app.py        FastAPI app for the page: config, examples, status, warm-up, jobs; login, tag reading and limits
  demo/index.html    the page: upload, progress, listen views, review editor, export, transparency panel
  demo/examples/     example run (hila.json, examples.json); audio copied in locally
  modal.sh           Modal CLI with the token from .env
mvp/
  mvp_documentation.md   this file
requirements.txt     Python dependencies (exact versions: requirements.lock.txt)
.env.example         every key the project uses, with comments
```

## Tested

| Test | Result |
| --- | --- |
| Example in the deployed page (2026-12-02) | Opens; audio plays; editor opens with "2 of 2 unsure chords left"; Next unsure, review timer |
| Live upload through the deployed page's API (2026-12-02, *Baila – Alfonso Lugo*, JamendoLyrics, Spanish) | Cold GPU: 45 s on the service (separation 12 s, lyrics 8.3 s, chords 2.2 s, beats 39 s in parallel, sheet + LLM 4.2 s); 74 chords (16 unsure), 52 lines, 6 sections; all three checks passed; cost €0.012; trace in LangSmith. The result opens in the page with the same views and panel as the example |
| Two bugs found and fixed in this test | Modal allows only `.remote()` on functions routed via eu-west (`.spawn()` failed); the result held numpy numbers that the page's container couldn't read. Both fixed in `service/` |
| Save formats v1–v5 | All load in the current editor |
| Endpoints without logging in | 401 (only the page, the logo and the login answer) |

## Known limits

- **First song after a quiet period waits for the GPU** (minutes). Fine for drafting; for demos, warm up first.
- **One shared password, no user accounts.** Enough for a demo and a 3-freelancer pilot; production needs per-user login and an audit log.
- **Reviews are saved in the browser only.** The pilot needs them stored centrally, both for the CMS and to collect corrections as labelled data for later fine-tuning.
- **Lyric merge (D3) isn't in the pipeline yet**, so lyrics have the measured ~0.28 word error rate and some missing lines.
- **Compute isn't pinned to the EU** on this Modal plan (requests enter via eu-west). Fine for public test songs; production needs an EU pin (decision D2).
- **The practice coach (use case 2) is not part of the MVP.**
