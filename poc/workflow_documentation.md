# n8n POC: AI-drafted chord sheets (use case 1)

**What it does:** someone on the content team submits a song from the licensed catalogue. The workflow drafts a ChordPro chord sheet with lyrics, flags the chords the AI is unsure about, checks that the LLM didn't alter the music, and routes the draft to review or to publishing.

Files: `workflow.json` (import into n8n), `build_workflow.py` (generates it), `samples/pipeline_output_hila.json` (real pipeline run).
Live copy: workflow `chords-poc` on the course n8n instance (uploaded via the n8n API).

## Flow

```
Form: song submitted (title, artist, audio URL, source)
  → Live service?
       yes → Analyse audio (pipeline service)   Demucs → faster-whisper → BTC: chords + lyrics + confidence
       no  → Sample pipeline run                 the same output, from a real run (see below)
  → Flag low-confidence chords           confidence < 0.5 → review list
  → Lay chords over lyrics (Claude)      ChordPro sheet; flagged chords written as [Chord*]
  → Guardrail check                      chords in the sheet = chords from the model?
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
| Flag low-confidence chords | Code | Uses BTC's per-chord confidence (benchmark: confidence tracks accuracy, r = 0.62) |
| Lay chords over lyrics | HTTP Request to the Claude API | Places chords on the right syllable, adds verse/chorus labels. Prompt forbids changing chords or lyrics |
| Guardrail check | Code | Compares the chord sequence in the LLM output with the model's. Any difference → review. The LLM can format, never invent |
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

Code nodes tested locally (Node.js, stand-in LLM reply): a faithful reply passes the guardrail; a reply that changes one chord (Cm → C) fails it and goes to review.

## Setup

1. Already uploaded to `chords-poc`. To update: `build_workflow.py`, then `upload_workflow.py` (keeps credentials chosen in the UI). Elsewhere: import `workflow.json` (⋯ → Import from file).
2. The LLM node uses the existing "Ben's OpenAi" credential.
3. Click *Execute workflow*, fill in the form and pick **Sample run**: no service needed.
4. Later: deploy the FastAPI service, set its URL in *Analyse audio*, pick **Live pipeline service**.

## Known limits

- Whisper misses some sung words (e.g. the first line of the sample). Measured in the lyrics benchmark (WER).
- LLM: gpt-5.4-mini via the existing OpenAI credential (Claude Opus 5.5 ready: set `PROVIDER = "anthropic"`). First live run (execution 3948, 2026-11-27): 2,199 input / 480 output tokens. **The guardrail fired: the LLM wrote 54 of 103 chords**, so the sheet went to review. Fix under discussion: place chords in code by timestamp, LLM only adds section labels.
- Chord spelling uses flats for B♭/E♭/A♭; a key-aware spelling is a later improvement.
