# POC documentation: n8n workflow `chords-poc`

*Round 2, December 2026. The no-code / low-code proof of concept for use case 1. Node-by-node detail and every test run: [`workflow_documentation.md`](workflow_documentation.md). The MVP built on the same service: [`../mvp/mvp_documentation.md`](../mvp/mvp_documentation.md).*

**What it proves:** a person on Chleo's content team submits a song in a web form, and a few seconds to minutes later gets a draft chord sheet with lyrics, the unsure chords marked, a check that nothing was changed by the language model, and a link to the full record of what the AI did.

![The chords-poc workflow in the n8n editor](workflow_screenshot.png)

## Tools

| Tool | Role in the POC | Why this tool |
| --- | --- | --- |
| **n8n** (course instance) | Intake form, routing (review or ready), result pages and downloads | No-code: the content team can change the flow without a developer |
| **Modal** (serverless L4 GPU) | Runs the AI pipeline as a web endpoint | The audio models need Python and a GPU; Modal bills per second and scales to zero (~€0.004–0.045 per song; decision D2) |
| **Demucs, faster-whisper, BTC** | Open-source audio models: vocals, lyrics, chords | Pretrained; BTC won the chord benchmark |
| **OpenAI gpt-5.4-mini** | Names the song sections | The one step that needs language; optional |
| **LangSmith** (EU) | A trace per run, the section prompt (Prompt Hub), evaluations | Chleo's transparency concern: every step is recorded |

## Steps

```
1. Form          title, artist, audio file (or an https link), "sample run" or "live service"
2. n8n → Modal   the audio goes to the GPU endpoint (proxy-token auth)
3. Modal         Demucs → Whisper → BTC → place chords (code) → label sections (LLM) → guardrail (code)
                 every step is a child run in one LangSmith trace
4. n8n           formats the sheet; routes: any unsure chord or a failed guardrail → review page, else → ready page
5. Result page   sheet with unsure chords in red, models used, prompt version, token cost, trace link,
                 downloads: .txt (chords above lyrics) and .cho (ChordPro)
```

## AI capability shown

| Capability | Evidence |
| --- | --- |
| **Listening:** chords and lyrics from a full song, with timestamps | HILA test song: 103 chords, 12 lyric lines in 16.6 s on the GPU (laptop: 97–180 s) |
| **Knowing what it doesn't know:** a confidence per chord; below 0.5 is flagged | A flagged chord is wrong 61% of the time vs 24% overall. But flags catch only 25% of errors, so the freelancer still listens to the whole song |
| **Language where it helps, and only there:** the LLM names sections from the lyric lines and never sees a chord | Design rule D1. When the LLM placed the chords (execution 3948) it wrote 54 of 103. With code placing them (3952 onwards): 103 of 103 |
| **A guardrail in code** checks that the sheet's chords and lyrics are exactly what the models produced | Passed on every live run since 3952; a failure sends the sheet to review |
| **Traceability:** one LangSmith trace per run, linked both ways with the n8n execution | Execution 4057: Demucs 13.0 s, Whisper 5.8 s, BTC 2.2 s, LLM 4.4 s (584 in / 52 out tokens, $0.0007) in one trace |
| **Prompt versioning:** the section prompt lives in the LangSmith Prompt Hub, tag `production` | Execution 4110: the page and the trace both record `LangSmith Prompt Hub @ 1e367893` |

## Limits compared with production

| POC | Production would need |
| --- | --- |
| Songs come from a form, one at a time | Intake from Chleo's CMS / catalogue storage, batch submission |
| Result is a page and a file download | The draft goes into the review editor and on to publishing in the CMS |
| Public test songs only (Creative Commons; course rule) | Chleo's licensed catalogue, after the licence check (risk R3) |
| GPU compute isn't pinned to the EU on this Modal plan (requests enter via eu-west) | Modal paid plan with an EU pin, or Scaleway (GDPR, decision D2) |
| First song after a quiet period waits for a GPU (6–12 min measured; n8n waits up to 20 min) | Fine for batch drafting; memory snapshots or a smaller image to shorten it |
| Accuracy measured on solo guitar (GuitarSet) and 12 lyric songs | Evaluation on 50 labelled catalogue songs before rollout |
| Lyric merge (decision D3, errors 0.274 → 0.230) tested but not wired in | Two Whisper passes + LLM merge in the service |
| Section labels from a small model are rough | A labelled test set for sections, then prompt work in LangSmith |
| No user accounts; the endpoint is protected by one proxy token | Per-user access, audit log |

## How to reproduce

**Without the GPU (2 minutes):**
1. Import `poc/poc_workflow.json` into any n8n instance (⋯ → Import from file).
2. Click *Execute workflow*, fill in the form and choose **Sample run**. It replays a real run of *HILA – Give Me The Same* (CC BY-ND), so no service or key is needed.

**Live, with the GPU:**
1. `cp .env.example .env` and fill in the Modal token, `OPENAI_API_KEY` and the LangSmith settings.
2. Deploy the service: `service/modal.sh deploy service/modal_app.py`.
3. Create a Modal proxy token (`service/modal.sh workspace proxy-tokens create --name n8n-chords-poc`) and add it in n8n as a header credential (`Authorization: Bearer ID.SECRET`, allowed domain `*.modal.run`).
4. Run `poc/build_workflow.py` (the service URL is `SERVICE_URL` there), then `poc/upload_workflow.py`, or import the regenerated `poc_workflow.json`.
5. Execute the workflow, choose **Live pipeline service**, and upload an mp3 (or paste an https link, e.g. the HILA mp3 from the JamendoLyrics GitHub repo). Send one song first to wake the GPU.
6. Open the trace link on the result page to see every step in LangSmith.

## Demo recording

2–5 minute recording on Google Drive: [POC demo](https://drive.google.com/file/d/17zTjs78o7hpboScchEbJu26DuT_w2bhj/view) (also linked from the README). Before recording, warm the GPU about 10 minutes ahead.
