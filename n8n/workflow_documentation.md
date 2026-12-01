# n8n POC: AI-drafted chord sheets (use case 1)

**What it does:** someone on the content team submits a song from the licensed catalogue. The workflow drafts a ChordPro chord sheet with lyrics, flags the chords the AI is unsure about, checks that the sheet holds exactly what the models heard, and routes the draft to review or to publishing.

**Design rule (decision D1, `plan/decisions.md`): the AI that hears the music is never overruled by the AI that writes the text.** Code places the chords from the timestamps; the LLM only names the sections. We first let the LLM place the chords, and it dropped 49 of 103.

Files: `workflow.json` (import into n8n), `build_workflow.py` (generates it), `samples/pipeline_output_hila.json` (real pipeline run).
Live copy: workflow `chords-poc` on the course n8n instance (uploaded via the n8n API).

![The chords-poc workflow in the n8n editor](workflow_screenshot.png)

## Flow

```
Form: song submitted (title, artist, audio file or URL, source)
  → Live service?
       yes → File uploaded?
               yes → Prepare upload → Analyse uploaded audio   multipart upload to Modal
               no  → Analyse audio (URL)                       Modal fetches the https link
             both: Demucs → faster-whisper → BTC on a Modal GPU: chords + lyrics + confidence
       no  → Sample pipeline run                 the same output, from a real run (see below)
  → Place chords on words              code: each chord before the word sung when it starts; flagged = [Chord*]
  → Fetch prompt (LangSmith) → Resolve prompt   section prompt from the Prompt Hub (tag production); embedded fallback
  → Label sections (LLM)               sees numbered lyric lines only; returns {label, first_line} JSON
       └ side branch: Build LangSmith run → Log to LangSmith   the LLM call joins the audio trace (live runs only)
  → Assemble sheet + guardrail         ChordPro sheet; chords and lyrics = exactly the models' output?
  → Needs freelancer review?
       yes → Review page                 sheet with flagged chords in red + downloads
       no  → Ready to publish page       sheet + downloads (.txt and .cho)
```

| Node | Type | Why it's built this way |
| --- | --- | --- |
| Song submitted | Form Trigger | Simplest input for a small content team; no app to build. Upload a file (mp3, wav, m4a, flac, ogg; max 50 MB) or paste an https link |
| File uploaded? / Prepare upload | IF + Code | Upload goes as a multipart file to the `upload` endpoint; a link goes as JSON to `analyse`. Prepare upload gives the file a fixed name for the HTTP node |
| Live service? | IF | Lets the demo run before the Python service is deployed |
| Analyse audio | HTTP Request to the Modal endpoint | Audio models need Python and a GPU, so they run as a serverless service on Modal (L4 GPU, requests routed via eu-west; decision D2). Auth: proxy token in a header credential allowed only on `*.modal.run`. Follows Modal's 303 redirect for runs over 150 s |
| Sample pipeline run | Code | Real pipeline output, embedded. (n8n's API can't upload pinned data, so a branch replaces it) |
| Place chords on words | Code | Deterministic and checkable: uses BTC's chord times and Whisper's word times. Flags chords below 0.5 confidence (benchmark: confidence tracks accuracy, r = 0.62) |
| Fetch prompt / Resolve prompt | HTTP Request + Code | The section prompt lives in LangSmith (`chord-sheet-section-labels`, tag `production`), so it can be edited and versioned without touching n8n. Any failure falls back to the embedded copy. The prompt commit is shown on the page and in the trace |
| Build LangSmith run / Log to LangSmith | Code + HTTP Request | Posts the LLM call as a child run of the trace Modal started (`POST /runs`, key in a header credential allowed only on `eu.api.smith.langchain.com`). Side branch with `onError: continue`: it can never block a sheet. Sample runs have no trace, so nothing is posted |
| Label sections | HTTP Request to the OpenAI API (gpt-5.4-mini; Claude ready via `PROVIDER`) | The one job that needs language understanding. Never sees a chord; JSON mode; labels sanitised so they can't carry one |
| Assemble sheet + guardrail | Code | Builds the ChordPro sheet; checks chords **and** lyrics against the models' output. If the LLM fails, the sheet is still correct, just unlabelled |
| Needs freelancer review? | IF | Review if any chord is flagged or the guardrail fails |
| Review / Ready pages | Form ending | Shows the sheet, the flags, the models used, the prompt version, the token cost and a link to the full LangSmith trace (Chleo's transparency ask), with two downloads: **.txt** (chords above the lyrics, opens in any editor; flagged chords keep a `*` and are listed at the bottom) and **.cho** (ChordPro for chord apps; flagged chords listed in a comment at the top, since apps reject `Ab*`) |

## Sample run

*Sample run* in the form replays a real laptop run on *HILA – Give Me The Same* (JamendoLyrics, CC BY-ND, 3:54), so the demo works even when the service is down. *Live pipeline service* analyses the song on Modal:

| Stage | Result | Time (laptop CPU) |
| --- | --- | --- |
| Demucs vocal separation | vocals.wav | 40 s |
| faster-whisper medium | 12 lyric lines, English detected | 139 s |
| BTC large vocabulary | 103 chords, key A♭ major, mean confidence 0.80 | 5.5 s |
| Flags | 2 chords < 0.5 (A♭ at 1:35, Amaj7 at 1:38; Amaj7 is out of key, so the flag catches a real error) | |

Live runs on the course n8n instance:

| Run | Design | Chords on the sheet | Guardrail | LLM tokens (in / out) |
| --- | --- | --- | --- | --- |
| Execution 3948 | LLM places chords | 54 of 103 | Failed → review | 2,199 / 480 |
| Execution 3952 | Code places chords, LLM labels sections | 103 of 103, both flags visible | Passed (chords + lyrics) | 487 / 43 |
| **Execution 3957** | **Live: audio analysed on Modal (L4 GPU) in 5.7 s**, then as 3952 | 103 of 103, both flags visible | Passed (chords + lyrics) | 495 / 72 |
| **Execution 3958** | **Live, file upload** (mp3 from the form) → Modal `upload` endpoint in 9.8 s | 103 of 103, both flags visible | Passed (chords + lyrics) | 557 / 72 |

| **Execution 4057** | **Live, file upload, linked to LangSmith** (Color Out – Falling Star) | trace `01a22bd2…` holds Demucs 13.0 s, Whisper 5.8 s, BTC 2.2 s and the LLM call; 117 chords, 14 flagged | needs review | 584 / 52 |
| Execution 4078 | Live upload, first call after a redeploy | n8n gave up at its 10-min limit while Modal was still starting a fresh container (~12 min); timeout raised to 20 min | error | n/a |
| **Execution 4110** | **Live upload, prompt from the Hub** (same song) | prompt fetched in 106 ms ("LangSmith Prompt Hub @ 1e367893", also in the LLM run's metadata); trace metadata clean (`compute_region: not pinned`, no `LANGSMITH_*` keys); pipeline 16.3 s | needs review | 587 / 62 |

Execution 3957 is the full loop with no replay: form → Modal endpoint → n8n → review page. Node times: analyse audio 5.7 s (warm container; a new song takes ~17 s, a cold container minutes), place chords 1.4 s, LLM 2.3 s, rest < 0.1 s.

Failure cases tested locally (Node.js, stand-in LLM replies): a label containing `[C]` is defused to text; an out-of-range line number is dropped; a reply that isn't JSON leaves the sheet correct, without section labels.

## Setup

1. Already uploaded to `chords-poc`. To update: `build_workflow.py`, then `upload_workflow.py` (keeps credentials chosen in the UI). Elsewhere: import `workflow.json` (⋯ → Import from file).
2. The LLM node uses the existing "Ben's OpenAi" credential.
3. Click *Execute workflow* (or activate the workflow), fill in the form and pick **Sample run**: no service needed.
4. **Live run:** pick **Live pipeline service** and upload an audio file, or paste an https audio URL (e.g. the HILA mp3 from the JamendoLyrics GitHub repo, shown as the placeholder). The service is `service/modal_app.py`; redeploy with `service/modal.sh deploy service/modal_app.py`, and its URL goes into `SERVICE_URL` in `build_workflow.py`.

## n8n ↔ LangSmith

n8n sends its execution id and URL to Modal; Modal puts them in the metadata of every run of the trace (tag `n8n`) and returns the trace link, which the result page shows. So you can go from an n8n execution to its trace and back. Details in `evaluation/langsmith_documentation.md`.

Setup once: `n8n/create_langsmith_credential.py` creates the n8n credential from `LANGSMITH_API_KEY` in `.env`; its id is `LANGSMITH_CREDENTIAL` in `build_workflow.py`.

## Known limits

- Whisper misses some sung words (e.g. the first line of the sample). Measured in the lyrics benchmark (WER).
- Section labels from a small model are rough (e.g. a chorus marked late). Harmless: labels never touch chords or lyrics; the freelancer fixes them in review.
- Whisper's line breaks are long (up to ~15 s); splitting at phrase boundaries is a later improvement.
- A cold Modal container takes minutes on the first call (the 3 GB image is copied to a new machine), longest right after a redeploy (~12 min, execution 4078). n8n now waits up to 20 min (follows Modal's 150 s redirects, max 20). Before a demo, send one song to warm it up. While it waits, the form shows a message under the button ("usually under a minute, up to 20 minutes…"), set as custom CSS on the trigger; it relies on n8n's `#submit-btn` id, so check it after n8n updates. For detail, check *Executions* in n8n or the app's *Containers* tab in Modal.
- Compute isn't pinned to the EU on the current Modal plan (D2); fine for licensed catalogue audio, not for learner recordings.
- The section prompt's user message (`{{payload}}`: title and numbered lines) is still built in n8n; only the system text is editable in LangSmith.
- If LangSmith is unreachable the sheet is still produced (embedded prompt, no trace link); the page then says "embedded fallback".
- Chord spelling uses flats for B♭/E♭/A♭; a key-aware spelling is a later improvement.
