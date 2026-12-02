"""Two Whisper transcripts (voice filter on / off), one LLM that merges them. Does it beat either alone?

Input: evaluation/results/lyrics_vad_raw.json (from modal_lyrics_vad.py). Per song the LLM sees both
transcripts as timed lines and returns the lyrics. Two variants:

  select   the LLM only picks line ids (A3, B7, ...); code assembles the words with their own timestamps.
           Every word on the sheet is still one Whisper heard (decision D1: the LLM never writes content).
  rewrite  the LLM writes the merged lines itself (may fix a word using the other version, or invent one).

Scored like the benchmark (WER, split into missed / wrong / made-up). Writes evaluation/results/lyrics_merge.csv.

    .venv/bin/python evaluation/lyrics_llm_merge.py
"""

import json
import sys
from pathlib import Path

import jiwer
import pandas as pd
from dotenv import load_dotenv
from langsmith import traceable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "pipeline"))
load_dotenv(ROOT / ".env")
from run_lyrics import norm, reference  # noqa: E402
from sheet import MODEL  # noqa: E402

RAW = ROOT / "evaluation/results/lyrics_vad_raw.json"
OUT = ROOT / "evaluation/results/lyrics_merge.csv"
A, B = "vad_on", "vad_off_lang"

RULES = """You merge two automatic transcripts of the same sung vocal track into the best lyrics.
Transcript A used a voice filter: it rarely invents words but sometimes skips whole sung lines.
Transcript B had no filter: it catches more lines but sometimes mishears or invents words (repeated
phrases, filler, words in quiet parts).
Rules:
- Use only what is in A or B. Never add lyrics from memory, never translate.
- Where both have a line at the same time, choose the version that reads like a real, coherent lyric.
- Keep a line that only one transcript has when it fits the song; drop it if it looks invented
  (a loop of the same words, filler like "thank you", text unrelated to the song).
- Keep the order of time. Don't output the same sung moment twice."""

SELECT = RULES + """
Return JSON: {"lines": ["A1", "B4", ...]}: the ids of the lines to keep, in time order."""

REWRITE = RULES + """
You may correct a word in one version using the other version.
Return JSON: {"lines": ["lyric line", ...]} in time order."""


def timed_lines(tag, setup):
    return [{"id": f"{tag}{i + 1}", "start": ln["start"], "end": ln["end"], "text": ln["text"]}
            for i, ln in enumerate(setup["lines"])]


def words_in(setup, line):
    return [w for w in setup["words"] if line["start"] - 0.05 <= w["start"] <= line["end"] + 0.05]


@traceable(run_type="chain", name="Merge two transcripts (LLM)")
def ask(system, song, a, b, model=MODEL):
    from langsmith.wrappers import wrap_openai
    from openai import OpenAI
    fmt = lambda ls: "\n".join(f'{l["id"]} [{l["start"]:.1f}-{l["end"]:.1f}s] {l["text"]}' for l in ls)
    resp = wrap_openai(OpenAI()).chat.completions.create(
        model=model, max_completion_tokens=16000, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": f"Song: {song}\n\nTranscript A:\n{fmt(a)}\n\nTranscript B:\n{fmt(b)}"}])
    u = resp.usage
    return json.loads(resp.choices[0].message.content)["lines"], u.prompt_tokens, u.completion_tokens


def parts(stem, text_words):
    ref, _ = reference(stem)
    hyp = [t for w in text_words for t in norm(w)]
    o = jiwer.process_words(" ".join(ref), " ".join(hyp or ["_"]))
    return {"wer": round(o.wer, 3), "missed": o.deletions, "wrong": o.substitutions, "made_up": o.insertions,
            "ref_words": len(ref)}


def main():
    raw = json.loads(RAW.read_text())
    rows = []
    for stem, d in raw.items():
        sa, sb = d["setups"][A], d["setups"][B]
        a, b = timed_lines("A", sa), timed_lines("B", sb)
        by_id = {l["id"]: (sa if l["id"][0] == "A" else sb, l) for l in a + b}
        base = {"song": stem, "in_benchmark": not stem.startswith("HILA")}
        rows.append({**base, "setup": "A: filter on", **parts(stem, [w["word"] for w in sa["words"]])})
        rows.append({**base, "setup": "B: filter off", **parts(stem, [w["word"] for w in sb["words"]])})

        ids, tin, tout = ask(SELECT, stem, a, b)
        kept = [by_id[i] for i in ids if i in by_id]
        words = [w["word"] for s, l in kept for w in words_in(s, l)]
        rows.append({**base, "setup": "LLM selects lines", **parts(stem, words), "in_tokens": tin, "out_tokens": tout,
                     "unknown_ids": sum(i not in by_id for i in ids)})

        lines, tin, tout = ask(REWRITE, stem, a, b)
        rows.append({**base, "setup": "LLM rewrites", **parts(stem, " ".join(lines).split()),
                     "in_tokens": tin, "out_tokens": tout})
        print(stem[:34], *(f"{r['setup']}={r['wer']}" for r in rows[-4:]), flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    bench = df[df.in_benchmark]
    print(bench.groupby("setup")[["wer"]].mean().round(3).join(
        bench.groupby("setup")[["missed", "wrong", "made_up", "in_tokens", "out_tokens"]].sum()))
    print(df.pivot_table(index="song", columns="setup", values="wer").round(3))


if __name__ == "__main__":
    main()
