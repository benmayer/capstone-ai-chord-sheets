"""Lyrics evaluation in LangSmith: a dataset of JamendoLyrics songs with their hand-timed words,
one experiment per Whisper setup (small / medium, full mix / Demucs vocals). Same benchmark and
scoring as run_lyrics.py; the Whisper output comes from the Modal run (modal_lyrics.py), so this
script only uploads and scores, no GPU needed.

    service/modal.sh run evaluation/modal_lyrics.py      # first: transcribe on Modal
    .venv/bin/python evaluation/langsmith_lyrics.py      # then: 4 experiments in LangSmith

Only song names, reference lyrics (CC-licensed) and transcripts are uploaded, never audio.
"""

import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from langsmith import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
load_dotenv(ROOT / ".env")
from modal_lyrics import RAW, SIZES, songs  # noqa: E402
from run_lyrics import LANG, reference, score  # noqa: E402

DATASET = "jamendo-lyrics"


def ensure_dataset(client, chosen):
    if client.has_dataset(dataset_name=DATASET):
        return client.read_dataset(dataset_name=DATASET)
    ds = client.create_dataset(DATASET, description=(
        "JamendoLyrics songs (CC licences), 3 per language (EN, FR, DE, ES). Inputs: song id. "
        "Reference: the lyrics as words with their hand-annotated start times."))
    examples = []
    for _, s in chosen.iterrows():
        stem = Path(s.Filepath).stem
        toks, starts = reference(stem)
        examples.append({"inputs": {"song": stem},
                         "outputs": {"words": toks, "starts": [float(t) for t in starts], "language": LANG[s.Language]},
                         "metadata": {"language": s.Language, "genre": s.Genre, "words": len(toks)}})
    client.create_examples(dataset_id=ds.id, examples=examples)
    return ds


def make_target(raw, size, demucs):
    def target(inputs):
        song = raw[inputs["song"]]
        r = song["setups"][f"{size}|{demucs}"]
        return {"text": " ".join(w["word"] for w in r["words"]), "words": r["words"], "language": r["language"],
                "runtime_s": round(r["whisper_s"] + (song["separation_s"] if demucs else 0), 1)}
    target.__name__ = f"whisper-{size}" + ("-demucs" if demucs else "-full-mix")
    return target


# ---------- evaluators: the same scores as the benchmark ----------

def _score(outputs, ref):
    return score(ref["words"], ref["starts"], outputs["words"])


def wer(outputs, reference_outputs):
    """Word error rate: share of reference words missed, wrong or added (lower is better; can exceed 1)."""
    return {"key": "wer", "score": _score(outputs, reference_outputs)[0]}


def within_300ms(outputs, reference_outputs):
    """Of the words heard correctly, share that start within 0.3 s of the true time (what placing chords needs)."""
    return {"key": "within_300ms", "score": _score(outputs, reference_outputs)[2]}


def timing_median_s(outputs, reference_outputs):
    return {"key": "timing_median_s", "score": _score(outputs, reference_outputs)[1]}


def language_ok(outputs, reference_outputs):
    return {"key": "language_ok", "score": int(outputs["language"] == reference_outputs["language"])}


def runtime_s(outputs):
    """Seconds on the Modal L4 GPU, incl. Demucs when used and loading the Whisper model."""
    return {"key": "runtime_s", "score": outputs["runtime_s"]}


def corpus_wer(outputs, reference_outputs):
    """WER over all songs together, weighted by song length (a long song counts more than a short one)."""
    errors = sum(_score(o, r)[0] * len(r["words"]) for o, r in zip(outputs, reference_outputs))
    return {"key": "corpus_wer", "score": errors / sum(len(r["words"]) for r in reference_outputs)}


def main():
    raw = json.loads(RAW.read_text())
    chosen = songs(3)
    client = Client()
    ds = ensure_dataset(client, chosen)
    data = sorted(client.list_examples(dataset_id=ds.id), key=lambda ex: ex.inputs["song"])
    gpu = next(iter(raw.values()))["gpu"]
    for size in SIZES:
        for demucs in (False, True):
            setup = f"{size} + Demucs" if demucs else f"{size}, full mix"
            target = make_target(raw, size, demucs)
            results = client.evaluate(
                target, data=data,
                evaluators=[wer, within_300ms, timing_median_s, language_ok, runtime_s],
                summary_evaluators=[corpus_wer],
                experiment_prefix=target.__name__,
                description=f"Whisper {setup} on JamendoLyrics; transcribed on Modal {gpu}",
                metadata={"whisper": size, "demucs": demucs, "setup": setup, "hardware": f"Modal {gpu}", "songs": len(data)},
                max_concurrency=4,
            )
            df = results.to_pandas()
            cols = [c for c in df.columns if c.startswith("feedback.")]
            summary = {r.key: round(r.score, 3) for r in results._summary_results["results"]}
            print(f"\n{setup}: {results.experiment_name}\n{results.url}")
            print(df[cols].mean(numeric_only=True).round(3).to_string(), summary)


if __name__ == "__main__":
    main()
