"""Chord-model evaluation in LangSmith: a dataset of GuitarSet clips with their true chords,
one experiment per model, scored by mir_eval. Same benchmark as run_guitarset.py, but kept
in LangSmith so every future model or setting can be compared against it side by side.

    .venv/bin/python evaluation/langsmith_eval.py [--models btc_large_vocab,template_baseline] [--limit N]

Only clip names and chord labels are uploaded, never audio.
"""

import argparse
from pathlib import Path

import mir_eval
import numpy as np
from dotenv import load_dotenv
from langsmith import Client

from chord_models import MODELS
from run_guitarset import GS, load_reference, score

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATASET = "guitarset-chords"
LOW_CONFIDENCE = 0.5      # same threshold as the pipeline: below this, a chord is flagged for review
STEP = 0.1                # seconds; frame grid for the flag check


# ---------- dataset ----------

def ensure_dataset(client):
    if client.has_dataset(dataset_name=DATASET):
        return client.read_dataset(dataset_name=DATASET)
    ds = client.create_dataset(DATASET, description=(
        "GuitarSet accompaniment clips (CC BY 4.0). Inputs: clip id. Reference: lead-sheet chords "
        "(what the player was given) and performed chords (what they played), Harte syntax."))
    examples = []
    for jams in sorted((GS / "annotation").glob("*_comp.jams")):
        clip = jams.stem                                      # e.g. 00_BN1-129-Eb_comp
        (lead_iv, lead_lab), (perf_iv, perf_lab) = load_reference(jams)
        style = clip.split("_")[1].split("-")[0][:-1]
        examples.append({
            "inputs": {"clip": clip},
            "outputs": {"lead_sheet": [[float(s), float(e), l] for (s, e), l in zip(lead_iv, lead_lab)],
                        "performed": [[float(s), float(e), l] for (s, e), l in zip(perf_iv, perf_lab)]},
            "metadata": {"style": style, "player": clip.split("_")[0], "tempo": int(clip.split("-")[1])},
        })
    client.create_examples(dataset_id=ds.id, examples=examples)
    return ds


# ---------- target: one chord model on one clip ----------

def make_target(model_name):
    model = MODELS[model_name]

    def target(inputs):
        audio = GS / "audio_mono-mic" / f"{inputs['clip']}_mic.wav"
        return {"chords": [[float(s), float(e), l, None if c is None else round(float(c), 3)]
                           for s, e, l, c in model(str(audio))]}

    target.__name__ = model_name
    return target


# ---------- evaluators: the same scores as the benchmark ----------

def _ref(reference_outputs, key):
    rows = reference_outputs[key]
    return np.array([[s, e] for s, e, _ in rows]), [l for *_, l in rows]


def majmin(outputs, reference_outputs):
    """Major/minor accuracy against the lead sheet: the number on Chleo's dashboard."""
    return {"key": "majmin", "score": score(_ref(reference_outputs, "lead_sheet"), outputs["chords"])["majmin"]}


def sevenths(outputs, reference_outputs):
    """7th-chord accuracy against what was actually played."""
    return {"key": "sevenths", "score": score(_ref(reference_outputs, "performed"), outputs["chords"])["sevenths"]}


def root(outputs, reference_outputs):
    return {"key": "root", "score": score(_ref(reference_outputs, "lead_sheet"), outputs["chords"])["root"]}


def _frames(outputs, reference_outputs):
    """Per 0.1 s frame: was the model wrong (maj/min), and did it flag itself?"""
    ref_iv, ref_lab = _ref(reference_outputs, "lead_sheet")
    t = np.arange(ref_iv.min(), ref_iv.max(), STEP)
    est = outputs["chords"]
    est_iv = np.array([[s, e] for s, e, *_ in est])
    ref_at = mir_eval.util.interpolate_intervals(ref_iv, ref_lab, t, fill_value=mir_eval.chord.NO_CHORD)
    est_at = mir_eval.util.interpolate_intervals(est_iv, [l for _, _, l, _ in est], t, fill_value=mir_eval.chord.NO_CHORD)
    conf_at = mir_eval.util.interpolate_intervals(est_iv, [1.0 if c is None else c for *_, c in est], t, fill_value=1.0)
    cmp = mir_eval.chord.majmin(ref_at, est_at)
    keep = cmp >= 0                                   # -1 = excluded by mir_eval (e.g. unknown chord)
    return cmp[keep] == 0, np.array(conf_at)[keep] < LOW_CONFIDENCE


def _has_confidence(outputs):
    return any(c is not None for *_, c in outputs["chords"])


def flag_check(outputs, reference_outputs):
    """Share of this clip's wrong time that the model flagged itself (None if it got nothing wrong
    or the model gives no confidence)."""
    if not _has_confidence(outputs):
        return {"key": "errors_flagged", "score": None}
    wrong, flagged = _frames(outputs, reference_outputs)
    return {"key": "errors_flagged", "score": float((wrong & flagged).sum() / wrong.sum()) if wrong.any() else None}


def flag_summary(outputs, reference_outputs):
    """Across all clips: when the model flags a chord, how often is it really wrong (precision),
    and how much of all wrong time does it flag (recall)? This is what the review step relies on."""
    if not any(_has_confidence(o) for o in outputs):
        return [{"key": k, "score": None} for k in ("flag_precision", "flag_recall", "time_flagged")]
    wrong = np.concatenate([_frames(o, r)[0] for o, r in zip(outputs, reference_outputs)])
    flagged = np.concatenate([_frames(o, r)[1] for o, r in zip(outputs, reference_outputs)])
    hit = (wrong & flagged).sum()
    return [{"key": "flag_precision", "score": float(hit / flagged.sum()) if flagged.any() else None},
            {"key": "flag_recall", "score": float(hit / wrong.sum()) if wrong.any() else None},
            {"key": "time_flagged", "score": float(flagged.mean())}]


# ---------- run ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="btc_large_vocab,madmom_deepchroma,template_baseline")
    ap.add_argument("--limit", type=int, default=None, help="first N examples only (smoke test)")
    args = ap.parse_args()

    client = Client()
    ds = ensure_dataset(client)
    data = list(client.list_examples(dataset_id=ds.id))
    data = sorted(data, key=lambda ex: ex.inputs["clip"])[: args.limit]
    for name in args.models.split(","):
        target = make_target(name)
        target({"clip": data[0].inputs["clip"]})          # warm-up: load weights once, outside the experiment
        results = client.evaluate(
            target,
            data=data,
            evaluators=[majmin, sevenths, root, flag_check],
            summary_evaluators=[flag_summary],
            experiment_prefix=name,
            description=f"{name} on GuitarSet comp clips; flag threshold {LOW_CONFIDENCE}",
            metadata={"model": name, "low_confidence": LOW_CONFIDENCE, "clips": len(data)},
            max_concurrency=1,                            # audio models share one CPU; keeps run times honest
        )
        df = results.to_pandas()
        cols = [c for c in df.columns if c.startswith("feedback.")]
        summary = {r.key: r.score for r in results._summary_results["results"]}
        print(f"\n{name}: {results.experiment_name}\n{results.url}")
        print(df[cols].mean(numeric_only=True).round(3).to_string(), {k: round(v, 3) for k, v in summary.items() if v is not None})


if __name__ == "__main__":
    main()
