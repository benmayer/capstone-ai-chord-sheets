"""Benchmark chord models on GuitarSet (accompaniment recordings, mono mic).

Writes one row per (model, clip) to evaluation/results/guitarset.csv:
mir_eval scores, run time and mean confidence. Usage:

    .venv/bin/python evaluation/run_guitarset.py [--models a,b] [--limit N]
"""

import argparse
import json
import time
from pathlib import Path

import mir_eval
import numpy as np
import pandas as pd

from chord_models import MODELS

ROOT = Path(__file__).resolve().parents[1]
GS = ROOT / "data/raw/guitarset"
OUT = ROOT / "evaluation/results/guitarset.csv"


def load_reference(jams_path):
    """GuitarSet stores two chord annotations: [0] the lead sheet the player was
    given (simple chords), [1] what they actually played (detailed chords)."""
    j = json.loads(jams_path.read_text())
    chords = [a for a in j["annotations"] if a["namespace"] == "chord"]
    refs = []
    for ann in chords:
        iv = np.array([[d["time"], d["time"] + d["duration"]] for d in ann["data"]])
        refs.append((iv, [d["value"] for d in ann["data"]]))
    return refs  # [(intervals, labels) lead sheet, (intervals, labels) performed]


def score(ref, segments):
    est_iv = np.array([[s, e] for s, e, _, _ in segments])
    est_lab = [l for _, _, l, _ in segments]
    ref_iv, ref_lab = ref
    # Fit the estimate to the reference time span, as MIREX does.
    est_iv, est_lab = mir_eval.util.adjust_intervals(
        est_iv, est_lab, ref_iv.min(), ref_iv.max(), mir_eval.chord.NO_CHORD, mir_eval.chord.NO_CHORD)
    return mir_eval.chord.evaluate(ref_iv, ref_lab, est_iv, est_lab)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    clips = sorted((GS / "annotation").glob("*_comp.jams"))[: args.limit]
    rows = []
    for name in args.models.split(","):
        model = MODELS[name]
        # Warm-up call: load weights and JIT-compile once, so run times are per song.
        model(str(GS / "audio_mono-mic" / f"{clips[0].stem}_mic.wav"))
        for k, jams in enumerate(clips, 1):
            clip = jams.stem                       # e.g. 00_BN1-129-Eb_comp
            audio = GS / "audio_mono-mic" / f"{clip}_mic.wav"
            lead, played = load_reference(jams)
            t0 = time.perf_counter()
            segments = model(str(audio))
            runtime = time.perf_counter() - t0
            s_lead, s_played = score(lead, segments), score(played, segments)
            confs = [c for *_, c in segments if c is not None]
            player, style = clip.split("_")[0], clip.split("_")[1].split("-")[0][:-1]
            rows.append({
                "model": name, "clip": clip, "player": player, "style": style,
                "duration_s": round(float(lead[0].max()), 2),
                "runtime_s": round(runtime, 3),
                "root": s_lead["root"], "majmin": s_lead["majmin"],
                "sevenths": s_played["sevenths"], "segmentation": s_lead["seg"],
                "mean_confidence": round(float(np.mean(confs)), 3) if confs else None,
            })
            print(f"{name:18s} {k:3d}/{len(clips)} {clip:28s} majmin={s_lead['majmin']:.2f} {runtime:.1f}s")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    if OUT.exists():  # keep results of models not re-run this time
        old = pd.read_csv(OUT)
        df = pd.concat([old[~old.model.isin(df.model.unique())], df])
    df.to_csv(OUT, index=False)
    print(df.groupby("model")[["root", "majmin", "sevenths", "runtime_s"]].mean().round(3))


if __name__ == "__main__":
    main()
