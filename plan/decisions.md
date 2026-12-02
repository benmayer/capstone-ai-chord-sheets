# Decision log

Design decisions with the evidence behind them. Newest first.

## D3: Listen to the lyrics twice, let an LLM merge the two versions

*2026-12-02 · Status: tested, not yet in the pipeline · Applies to: MVP*

**For Chleo, in plain words.** The first version of the tool got about 1 sung word in 3 wrong on our test song, and most of those weren't misheard: whole lines were missing, so the freelancer had to listen and type them in. We found the cause (a filter that skips what it thinks is silence also skips quiet singing). Now the tool listens twice, once with the filter and once without, and an AI combines the two. On 12 test songs that cuts the lyric errors by about a sixth on average, and by up to half on songs that had missing lines. On our test song, errors fell from 28% to 13%, about what a freelancer's 14-minute review achieved. The freelancer still checks every sheet. The AI's guesses get highlighted, and so do stretches where someone sings but no words were found. Extra cost: well under a cent per song.

**Context.** A first freelancer-style review of *HILA – Give Me The Same* in the demo took 14 minutes and brought lyric errors from 34% to 13%. Scored against the reference lyrics, 81 of the AI's 110 errors were **missed words**: whole lines (1:32 "now you're out all night / telling your lies", most of the bridge, repeated chorus lines). The benchmark had reported the average (~0.29 WER) but not that the errors come as missing lines, which is the slowest kind to fix by hand.

**What we tried** (details and numbers: `evaluation/langsmith_documentation.md`, "Lyrics, round 2"):

| Try | Result on 12 songs (WER, lower is better) | Verdict |
| --- | --- | --- |
| Today: voice filter on | 0.274 | baseline |
| Filter off | 0.329: one song came out in Welsh (language guessed from the intro) | ✗ |
| Filter off, language given | 0.273: finds lines, but makes up 2.5× more words | ✗ on its own |
| Re-listen only to the gaps (HILA only) | 0.34 → 0.25 on HILA, but clips lose the song's context | ✗ |
| Code merge of both | 0.307 | ✗ |
| LLM picks lines from both | 0.332 | ✗ |
| **LLM rewrites from both** | **0.230 / 0.238 (two runs)** | **✓** |

**Decision.**
1. **Whisper runs twice** on the vocals: filter on, then filter off. The language is always passed in, from the catalogue or from the first run.
2. **An LLM merges the two transcripts** (gpt-5.4-mini, ~1,700 tokens a song). The rules: use only what was heard, never lyrics from memory, never translate.
3. **Code puts the timestamps back:** each merged word is matched to a word Whisper heard, with the same matching the demo uses for edits. **A word in neither transcript is flagged** as unsure (2.8% of words in the test).
4. **The review page also flags "sung, no words" stretches** (a vocal-energy check found 9 real gaps out of 11 flags on HILA) and **low-confidence words**. A word Whisper got right has a median confidence of 0.98, a wrong one 0.65.

**How this fits D1.** D1 keeps the LLM away from the chords, and that stays. For lyrics, the LLM now edits text, but only by choosing between and combining two heard versions. Every word stays traceable: it either matches a Whisper word, with its time and confidence, or it is marked as the LLM's. The guardrail changes from "lyrics exactly as heard" to "lyrics heard, or flagged".

**Consequences.**
- About 8 s more GPU time and one more LLM call per song. Both are negligible against the cost model.
- Gains vary by song (better on 5, the same on 5, worse on 2 French songs). 12 songs is a small sample, so we re-measure on the 20 hand-labelled songs before quoting a number to Chleo's team.
- Found along the way: the benchmark split French contractions, which overstated French errors. Also, the GPU image hadn't built since madmom was added (no C compiler); it now builds.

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
- Hosting is a rounding error in the business case: the cost model's expected €60/month + €0.05/sheet (~€80/month) is about 1% of the ~€7.7k monthly saving. The measured cost per song replaces the assumption once the endpoint has run.
- **EU processing is a production requirement, not a POC one.** Options for Round 2: Modal paid plan (EU pin, ×1.15) or Scaleway (EU-owned; the same container, started per batch). Decide in the GDPR review.
- Catalogue audio is licensed music, not personal data. Learner recordings (use case 2) are, and need their own GDPR assessment before they go to any host.

**Update 2026-12-02: production goes to EU hosting (Chleo's call, user's decision); POC and demo stay on Modal.** Found while deploying the demo: on Modal, functions routed outside us-east can only be called with `.remote()` / `.map()` (not `.spawn()`), and **inputs over 2 MiB still go through Modal's object storage in us-east**, even with EU routing and an EU compute pin. Nearly every song is over 2 MiB, so Modal can't keep the audio fully in the EU. Recommendation for production: Scaleway L4 (Paris), the same container started per batch by n8n (about 2 days of setup). Modal with an EU pin stays the low-effort option if Chleo accepts US storage for licensed songs, which aren't personal data. See `compliance/gdpr_documentation.md`, section 3.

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
