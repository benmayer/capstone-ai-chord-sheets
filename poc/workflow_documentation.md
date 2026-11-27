# n8n POC: AI-drafted chord sheets (use case 1)

**What it does:** someone on the content team submits a song from the licensed catalogue. The workflow drafts a ChordPro chord sheet with lyrics, flags the chords the AI is unsure about, checks that the sheet holds exactly what the models heard, and routes the draft to review or to publishing.

**Design rule (decision D1, `plan/decisions.md`): the AI that hears the music is never overruled by the AI that writes the text.** Code places the chords from the timestamps; the LLM only names the sections. We first let the LLM place the chords, and it dropped 49 of 103.

Files: `workflow.json` (import into n8n), `build_workflow.py` (generates it), `samples/pipeline_output_hila.json` (real pipeline run).
Live copy: workflow `chords-poc` on the course n8n instance (uploaded via the n8n API).

## Flow

```
Form: song submitted (title, artist, audio URL, source)
  → Live service?
       yes → Analyse audio (pipeline service)   Demucs → faster-whisper → BTC: chords + lyrics + confidence
       no  → Sample pipeline run                 the same output, from a real run (see below)
  → Place chords on words              code: each chord before the word sung when it starts; flagged = [Chord*]
  → Label sections (LLM)               sees numbered lyric lines only; returns {label, first_line} JSON
  → Assemble sheet + guardrail         ChordPro sheet; chords and lyrics = exactly the models' output?
  → Needs freelancer review?
       yes → Review page                 sheet with flagged chords in red
       no  → Ready to publish page
```

| Node | Type | Why it's built this way |
| --- | --- | --- |
| Song submitted | Form Trigger | Simplest input for a small content team; no app to build |
| Live service? | IF | Lets the demo run before the Python service is deployed |
| Analyse audio | HTTP Request | Audio models need Python and minutes of CPU, so they run in a separate service; n8n only orchestrates |
| Sample pipeline run | Code | Real pipeline output, embedded. (n8n's API can't upload pinned data, so a branch replaces it) |
| Place chords on words | Code | Deterministic and checkable: uses BTC's chord times and Whisper's word times. Flags chords below 0.5 confidence (benchmark: confidence tracks accuracy, r = 0.62) |
| Label sections | HTTP Request to the OpenAI API (gpt-5.4-mini; Claude ready via `PROVIDER`) | The one job that needs language understanding. Never sees a chord; JSON mode; labels sanitised so they can't carry one |
| Assemble sheet + guardrail | Code | Builds the ChordPro sheet; checks chords **and** lyrics against the models' output. If the LLM fails, the sheet is still correct, just unlabelled |
| Needs freelancer review? | IF | Review if any chord is flagged or the guardrail fails |
| Review / Ready pages | Form ending | Shows the sheet, the flags, the models used and the token cost: Chleo's transparency ask |

## Sample run

The pipeline service isn't deployed yet, so *Sample run* in the form replays a real run on *HILA – Give Me The Same* (JamendoLyrics, CC BY-ND, 3:54):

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

Failure cases tested locally (Node.js, stand-in LLM replies): a label containing `[C]` is defused to text; an out-of-range line number is dropped; a reply that isn't JSON leaves the sheet correct, without section labels.

## Setup

1. Already uploaded to `chords-poc`. To update: `build_workflow.py`, then `upload_workflow.py` (keeps credentials chosen in the UI). Elsewhere: import `workflow.json` (⋯ → Import from file).
2. The LLM node uses the existing "Ben's OpenAi" credential.
3. Click *Execute workflow*, fill in the form and pick **Sample run**: no service needed.
4. Later: deploy the FastAPI service, set its URL in *Analyse audio*, pick **Live pipeline service**.

## Known limits

- Whisper misses some sung words (e.g. the first line of the sample). Measured in the lyrics benchmark (WER).
- Section labels from a small model are rough (e.g. a chorus marked late). Harmless: labels never touch chords or lyrics; the freelancer fixes them in review.
- Whisper's line breaks are long (up to ~15 s); splitting at phrase boundaries is a later improvement.
- Chord spelling uses flats for B♭/E♭/A♭; a key-aware spelling is a later improvement.
