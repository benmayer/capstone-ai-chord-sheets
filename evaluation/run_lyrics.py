"""Lyrics benchmark on JamendoLyrics: Whisper small vs. medium, with and without Demucs.

Per song and setup: word error rate (WER, jiwer), word timing error against the
hand-annotated word starts, detected language, run time.
Writes evaluation/results/lyrics.csv. Usage:

    .venv/bin/python evaluation/run_lyrics.py [--per-language 3]
"""

import argparse
import re
import sys
import time
from pathlib import Path

import jiwer
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from transcribe import separate_vocals, transcribe_lyrics  # noqa: E402

JL = ROOT / "data/raw/jamendolyrics/repo"
OUT = ROOT / "evaluation/results/lyrics.csv"
LANG = {"English": "en", "French": "fr", "German": "de", "Spanish": "es"}
SETUPS = [("small", False), ("small", True), ("medium", False), ("medium", True)]


def norm(word):
    """Lowercase, drop punctuation (keep letters incl. accents, digits). 'Don't,' -> ['dont']"""
    return re.sub(r"[^\w\s]", "", word.lower()).split()


def reference(stem):
    words = (JL / "lyrics" / f"{stem}.words.txt").read_text().split("\n")
    times = pd.read_csv(JL / "annotations/words" / f"{stem}.csv")["word_start"].tolist()
    toks, starts = [], []
    for w, t in zip(words, times):
        for tok in norm(w):
            toks.append(tok)
            starts.append(t)
    return toks, starts


def score(ref_toks, ref_starts, hyp_words):
    hyp_toks, hyp_starts = [], []
    for w in hyp_words:
        for tok in norm(w["word"]):
            hyp_toks.append(tok)
            hyp_starts.append(w["start"])
    if not hyp_toks:
        return 1.0, None, 0.0
    out = jiwer.process_words(" ".join(ref_toks), " ".join(hyp_toks))
    errors = []
    for chunk in out.alignments[0]:
        if chunk.type == "equal":   # matched words: compare their start times
            for k in range(chunk.ref_end_idx - chunk.ref_start_idx):
                errors.append(abs(hyp_starts[chunk.hyp_start_idx + k] - ref_starts[chunk.ref_start_idx + k]))
    errors = np.array(errors)
    return (out.wer,
            float(np.median(errors)) if len(errors) else None,
            float((errors <= 0.3).mean()) if len(errors) else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-language", type=int, default=3)
    args = ap.parse_args()

    meta = pd.read_csv(JL / "JamendoLyrics.csv")
    songs = meta[~meta.Polyphonic].groupby("Language").sample(args.per_language, random_state=0)
    rows = []
    for _, s in songs.iterrows():
        stem = Path(s.Filepath).stem
        audio = JL / "mp3" / s.Filepath
        ref_toks, ref_starts = reference(stem)
        t = time.perf_counter()
        vocals = separate_vocals(audio)
        sep_s = time.perf_counter() - t
        for size, demucs in SETUPS:
            t = time.perf_counter()
            _, words, lang = transcribe_lyrics(vocals if demucs else audio, size)
            runtime = time.perf_counter() - t
            wer, timing, within = score(ref_toks, ref_starts, words)
            rows.append({"song": stem, "language": s.Language, "genre": s.Genre,
                         "whisper": size, "demucs": demucs,
                         "setup": f"{size} + Demucs" if demucs else f"{size}, full mix",
                         "wer": round(wer, 3), "timing_median_s": None if timing is None else round(timing, 3),
                         "within_300ms": round(within, 3),
                         "language_detected_ok": lang == LANG[s.Language],
                         "runtime_s": round(runtime + (sep_s if demucs else 0), 1),
                         "ref_words": len(ref_toks)})
            print(f"{stem[:34]:34s} {s.Language:8s} {rows[-1]['setup']:16s} WER={wer:.2f} {runtime:.0f}s", flush=True)
            pd.DataFrame(rows).to_csv(OUT, index=False)   # save as we go: the run takes a while
    df = pd.DataFrame(rows)
    print(df.groupby("setup")[["wer", "timing_median_s", "within_300ms", "runtime_s"]].mean().round(3))
    print(df.pivot_table(index="language", columns="setup", values="wer").round(2))


if __name__ == "__main__":
    main()
