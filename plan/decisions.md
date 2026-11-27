# Decision log

Design decisions with the evidence behind them. Newest first.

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
