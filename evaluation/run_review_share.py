"""How much does a freelancer still check? BTC on all JamendoLyrics songs (full band mixes).

Per song: chords detected, chords flagged (confidence below the pipeline threshold),
flagged share, mean confidence. Aggregates only: no chord names are saved, so the
hand-labelling set stays unbiased. Writes evaluation/results/review_share.csv.
"""

import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from transcribe import LOW_CONFIDENCE, detect_chords  # noqa: E402

JL = ROOT / "data/raw/jamendolyrics/repo"
OUT = ROOT / "evaluation/results/review_share.csv"

hard_case = (ROOT / "evaluation/hard_case_songs.md").read_text()
rows = []
for _, s in pd.read_csv(JL / "JamendoLyrics.csv").iterrows():
    t = time.perf_counter()
    chords = [c for c in detect_chords(JL / "mp3" / s.Filepath) if c["chord"] != "N.C."]
    flagged = sum(c["needs_review"] for c in chords)
    minutes = (chords[-1]["end"] - chords[0]["start"]) / 60 if chords else 0
    rows.append({"song": Path(s.Filepath).stem, "genre": s.Genre, "language": s.Language,
                 "hard_case_set": s.Filepath in hard_case,
                 "chords": len(chords), "flagged": flagged,
                 "flagged_share": round(flagged / max(len(chords), 1), 3),
                 "mean_confidence": round(sum(c["confidence"] for c in chords) / max(len(chords), 1), 3),
                 "chords_per_min": round(len(chords) / minutes, 1) if minutes else None,
                 "threshold": LOW_CONFIDENCE, "runtime_s": round(time.perf_counter() - t, 1)})
    print(f"{rows[-1]['song'][:40]:40s} {len(chords):4d} chords {flagged:3d} flagged", flush=True)

df = pd.DataFrame(rows)
df.to_csv(OUT, index=False)
print(df[["chords", "flagged", "flagged_share", "mean_confidence"]].describe().round(3))
print(df.groupby("genre")["flagged_share"].mean().sort_values().round(3))
