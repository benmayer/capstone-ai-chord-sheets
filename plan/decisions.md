# Decision log

Design decisions with the evidence behind them. Newest first.

## D2: Host the audio models on Modal (serverless GPU, EU region)

*2026-11-28 · Status: adopted, deployed · Applies to: POC, MVP, cost model*

**Context.** The audio models (Demucs, Whisper, BTC) ran only on a laptop, so the n8n POC replayed a saved run instead of analysing a new song. Chleo's team can't run models on a laptop; the pipeline needs a host that n8n can call.

**Workload.** About 400 songs a month (20 freelancers × 20 sheets), each 3–5 min of audio. Nobody waits in real time: a sheet can take minutes to draft. On a laptop CPU one song takes ~1.5–3 min; on a GPU well under a minute.

**Options researched** (prices as listed, November 2026):

| Option | How it bills | Estimated cost at 400 songs/month | Trade-off |
| --- | --- | --- | --- |
| **Modal** (serverless) | Per second, scales to zero. L4 GPU ~$0.80/h, CPU ~$0.047 per core-hour, memory ~$0.008 per GiB-hour; EU region pin ×1.15 | **~€5–10/month** (~€0.02 per song) | Python-native, no server to run; US company (EU compute region available) |
| RunPod (serverless) | Per second, idle workers free; GPUs from ~$0.58/h; EU data centres | Similar to Modal | Container-based, more setup |
| Scaleway L4 (Paris) | Per minute; €0.75/h | A few € if switched on for batches; ~€550 if left running | EU company; we'd start/stop it ourselves |
| Hetzner (Germany), always-on CPU server | Monthly; ~€50–160 after the 2026 price rise | Fixed | Simple, but pays for idle time and needs maintenance |
| Chleo's laptop | | | Not an option |

**Decision.** Deploy the pipeline as a Modal web endpoint (`service/modal_app.py`):
1. **L4 GPU; requests enter in the EU (`routing_region="eu-west"`, no extra cost).** The plan was also to pin compute to the EU (`region="eu"`, 1.15× base price; a narrow region like `eu-west` is 1.75×). **Finding (2026-11-28):** on this account's plan, pinned functions never start: requests queue with no container, while the same function unpinned starts in 4 s (probe in `service/modal_app.py` notes). So the POC runs with unpinned compute. That's acceptable for licensed catalogue audio, which isn't personal data; production needs either Modal's paid plan with EU pinning or the Scaleway fallback.
2. **Models baked into the image, loaded once per container.** A song only pays for inference; the container stays warm for 2 minutes, then scales to zero.
3. **Protected by a Modal proxy token.** n8n sends it from a header credential that may only be used on `*.modal.run`.
4. **Traces go to LangSmith** from the cloud too, tagged `modal`, so laptop and cloud runs share one record.

**Result (2026-11-28).** Deployed as `chord-sheets-pipeline`. HILA test song: **16.6 s** on the L4 (laptop CPU: 97–180 s), identical chords (103, 2 flagged); 5.4 s on a warm container; no key → 401. First container start took ~6 min (3 GB image copied to a new machine). Live through n8n: execution 3957, guardrail passed. Cost per song ~€0.004 back to back, ~€0.045 sent alone, so ~€2–18 a month at 400 songs; the cost model now uses €0.03 per sheet (expected).

**Why Modal.** It costs least to operate, not just to run: no server to patch, no start/stop scripts, pay per second, and $30 a month of free credit covers the POC. The code stays plain Python.

**Consequences.**
- n8n's "Live pipeline service" option now calls a real endpoint: form → models → sheet, end to end.
- Hosting is a rounding error in the business case: the cost model's expected €60/month + €0.05/sheet (~€80/month) is under 1% of the ~€8.8k monthly saving. The measured cost per song replaces the assumption once the endpoint has run.
- **EU processing is a production requirement, not a POC one.** Options for Round 2: Modal paid plan (EU pin, ×1.15) or Scaleway (EU-owned; the same container, started per batch). Decide in the GDPR review.
- Catalogue audio is licensed music, not personal data. Learner recordings (use case 2) are, and need their own GDPR assessment before they go to any host.

Sources: [Modal pricing](https://modal.com/pricing), [Modal region selection](https://modal.com/docs/guide/region-selection), [Scaleway L4](https://www.scaleway.com/en/l4-gpu-instance/), [RunPod serverless pricing](https://docs.runpod.io/serverless/pricing), [Hetzner price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/).

## D1: The AI that hears the music is never overruled by the AI that writes the text

*2026-11-27 · Status: adopted · Applies to: pipeline, n8n POC, MVP*

**Context.** The pipeline has two kinds of AI. The listening models (BTC for chords, Whisper for lyrics) produce timed chords and words, with a confidence per chord. An LLM then turns them into a readable ChordPro sheet.

**What we tried first.** The LLM received the timed chords and lyric lines and placed each chord above its word. The prompt forbade adding, dropping or changing chords, and a guardrail compared the sheet's chords with the chord model's.

**What happened.** First live run (n8n execution 3948, gpt-5.4-mini, *HILA – Give Me The Same*): the LLM wrote **54 of the 103 chords**. It simplified the progression, dropped both low-confidence chords, and kept a plausible-looking layout. The guardrail caught it and sent the sheet to review. A stricter prompt or a stronger model might reduce this, but cannot rule it out, and a sheet that silently drops chords is exactly the opacity Chleo fears.

**Decision.**
1. **Code places the chords**, deterministically, from the timestamps: each chord goes before the word being sung when it starts (`Place chords on words` node).
2. **The LLM only labels sections** (verse, chorus, bridge). It receives the numbered lyric lines only, never a chord, and returns line numbers and labels as JSON. Labels are sanitised so they can't carry a chord.
3. **The guardrail stays**, now checking that both the chords and the lyrics in the final sheet are exactly what the models produced.

**Result.** Second live run (execution 3952): all 103 chords placed, both flagged chords visible, guardrail passed on chords and lyrics. LLM tokens fell from 2,199 in / 480 out to 487 in / 43 out. Locally tested failure cases: a label containing `[C]` is defused, an out-of-range line is dropped, a non-JSON reply leaves the sheet correct without section labels.

**Consequences.**
- The LLM is now optional: if it fails, the sheet is still right, just without section labels.
- What's on the sheet is traceable to a model output with a timestamp and a confidence. That's the transparency argument for the pitch.
- Placement errors can still come from the listening models (a wrong chord, a misheard word). Those are what the confidence flags and the freelancer review are for.
- The same rule applies to the MVP and to use case 2 (practice coach): an LLM may explain or format feedback, never change what the chord model heard.
