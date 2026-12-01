"""Section-label evaluation in LangSmith: does the LLM split a song into sections where a person would,
and does it name repeated parts consistently?

    .venv/bin/python evaluation/section_labels.py                       # baseline: production prompt, dev + test
    .venv/bin/python evaluation/section_labels.py --split dev --model gpt-5.4-mini --prompt-ref <commit>

Data: JamendoLyrics lyric files (CC licences, 4 languages). The transcriber's blank lines mark the
stanzas, so the correct section *boundaries* come for free; stanzas with identical text are repeats
(usually the chorus). What the data can't say is the *name* of a section (verse vs. bridge): that
needs hand labels (evaluation/labels/), scored by `label_match` once they exist.

Inputs are the clean lyric lines, an upper bound: in production the LLM gets Whisper's lines, which
are longer and noisier. A final check on real transcripts comes after the prompt work.

The target calls pipeline/sheet.py's label_sections, the exact code the service runs. Each example's
input is {"payload": "<JSON string>"}, the prompt's own variable, so the dataset also works in the
LangSmith Playground. Split: dev (iterate the prompt on these) and test (check once at the end).
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langsmith import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
load_dotenv(ROOT / ".env")
import sheet  # noqa: E402

DATASET = "section-labels"
JAMENDO = ROOT / "data/raw/jamendolyrics/repo"
RESULTS = ROOT / "evaluation/results/section_labels.csv"
ALLOWED = re.compile(r"^(Intro|Verse \d+|Pre-chorus|Chorus|Bridge|Outro)$")


def stanzas(stem):
    text = (JAMENDO / "lyrics" / f"{stem}.txt").read_text(encoding="utf-8").strip()
    return [b.strip().splitlines() for b in re.split(r"\n\s*\n", text) if b.strip()]


def norm(lines):
    return re.sub(r"\W+", " ", " ".join(lines).lower()).strip()


def build_examples():
    meta = {Path(r["Filepath"]).stem: r for r in csv.DictReader(open(JAMENDO / "JamendoLyrics.csv", encoding="utf-8"))}
    examples = []
    for stem, m in sorted(meta.items()):
        blocks = stanzas(stem)
        n_lines = sum(map(len, blocks))
        if len(blocks) < 3 or n_lines / len(blocks) < 2:   # one block, or one line per block: no usable structure
            continue
        lines, starts, by_text = [], [], {}
        for b in blocks:
            starts.append(len(lines))
            by_text.setdefault(norm(b), []).append(len(lines))
            lines += b
        repeats = [v for v in by_text.values() if len(v) > 1]
        payload = {"title": m["Title"], "lines": [{"n": i, "text": t} for i, t in enumerate(lines)]}
        examples.append({
            "inputs": {"payload": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))},
            "outputs": {"stanza_starts": starts, "repeats": repeats, "n_lines": len(lines)},
            "metadata": {"song": stem, "language": m["Language"], "genre": m["Genre"],
                         "stanzas": len(blocks), "lines": len(lines), "has_repeats": bool(repeats)},
            "split": None})
    # Split half/half within each language, in a fixed pseudo-random order: dev and test get the same language mix.
    by_lang = {}
    for e in sorted(examples, key=lambda e: hashlib.sha256(e["metadata"]["song"].encode()).hexdigest()):
        by_lang.setdefault(e["metadata"]["language"], []).append(e)
    for group in by_lang.values():
        for i, e in enumerate(group):
            e["split"] = e["metadata"]["split"] = "dev" if i % 2 == 0 else "test"
    return examples


def ensure_dataset(client):
    if client.has_dataset(dataset_name=DATASET):
        return client.read_dataset(dataset_name=DATASET)
    ds = client.create_dataset(DATASET, description=(
        "JamendoLyrics songs (CC licences; EN, FR, DE, ES) as numbered lyric lines, the input the section prompt gets. "
        "Reference: where the stanzas start (the transcriber's blank lines) and which stanzas repeat word for word. "
        "Split: dev for prompt work, test for the final check."))
    client.create_examples(dataset_id=ds.id, examples=build_examples())
    return ds


def make_target(model, system, human):
    def target(inputs):
        p = json.loads(inputs["payload"])
        sections, info = sheet.label_sections(p["title"], p["lines"], system, human, model)
        return {"sections": sections, "llm": info}
    target.__name__ = f"sections-{model}"
    return target


# ---------- evaluators (code: deterministic, free) ----------

def format_ok(outputs):
    """Valid JSON, nothing dropped, line numbers strictly ascending, starts at line 0."""
    fl = [s["first_line"] for s in outputs["sections"]]
    ok = (outputs["llm"]["output_valid"] and outputs["llm"].get("dropped", 0) == 0 and bool(fl)
          and fl == sorted(set(fl)) and fl[0] == 0)
    return {"key": "format_ok", "score": int(ok)}


def allowed_labels(outputs):
    """Share of labels from the prompt's list (Intro, Verse n, Pre-chorus, Chorus, Bridge, Outro)."""
    labels = [s["label"] for s in outputs["sections"]]
    return {"key": "allowed_labels", "score": sum(bool(ALLOWED.match(l)) for l in labels) / len(labels) if labels else 0}


def _prf(pred, true, tol):
    hit_p = sum(any(abs(p - t) <= tol for t in true) for p in pred)
    hit_t = sum(any(abs(p - t) <= tol for p in pred) for t in true)
    prec = hit_p / len(pred) if pred else 0.0
    rec = hit_t / len(true) if true else 0.0
    return prec, rec, (2 * prec * rec / (prec + rec) if prec + rec else 0.0)


def boundaries(outputs, reference_outputs):
    """Section starts vs. stanza starts. Precision: starts that are real; recall: stanzas found; F1: both."""
    pred = sorted({s["first_line"] for s in outputs["sections"]})
    p, r, f = _prf(pred, reference_outputs["stanza_starts"], 0)
    _, _, f1_tol = _prf(pred, reference_outputs["stanza_starts"], 1)
    return {"results": [{"key": "boundary_precision", "score": p}, {"key": "boundary_recall", "score": r},
                        {"key": "boundary_f1", "score": f}, {"key": "boundary_f1_pm1", "score": f1_tol}]}


def repeats_consistent(outputs, reference_outputs):
    """Stanzas with identical text get the identical label (the chorus is 'Chorus' every time)."""
    groups = reference_outputs["repeats"]
    if not groups:
        return {"key": "repeats_consistent", "score": None}
    secs = sorted(outputs["sections"], key=lambda s: s["first_line"])
    def label_at(line):
        cur = None
        for s in secs:
            if s["first_line"] <= line:
                cur = s["label"]
        return cur
    same = sum(len({label_at(i) for i in g}) == 1 and label_at(g[0]) is not None for g in groups)
    return {"key": "repeats_consistent", "score": same / len(groups)}


def sections_per_stanza(outputs, reference_outputs):
    """Granularity: 1.0 = one section per stanza; below 1 merges stanzas, above 1 splits them."""
    return {"key": "sections_per_stanza", "score": len(outputs["sections"]) / len(reference_outputs["stanza_starts"])}


EVALUATORS = [format_ok, allowed_labels, boundaries, repeats_consistent, sections_per_stanza]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--model", default=sheet.MODEL)
    ap.add_argument("--prompt-ref", default=sheet.PROMPT_TAG, help="Prompt Hub tag or commit")
    a = ap.parse_args()

    client = Client()
    ds = ensure_dataset(client)
    data = [ex for ex in client.list_examples(dataset_id=ds.id)
            if a.split == "all" or ex.metadata.get("split") == a.split]
    commit = client.pull_prompt_commit(f"{sheet.PROMPT_NAME}:{a.prompt_ref}")
    system, human = [m["kwargs"]["prompt"]["kwargs"]["template"] for m in commit.manifest["kwargs"]["messages"]]
    results = client.evaluate(
        make_target(a.model, system, human), data=data, evaluators=EVALUATORS,
        experiment_prefix=f"sections-{a.model}-{commit.commit_hash[:8]}",
        description=f"Section labels, {a.model}, prompt {sheet.PROMPT_NAME}@{commit.commit_hash[:8]}, {a.split} split, clean lyric lines",
        metadata={"model": a.model, "prompt_commit": commit.commit_hash[:8], "split": a.split, "songs": len(data),
                  "input": "clean JamendoLyrics lines"},
        max_concurrency=4)

    df = results.to_pandas()
    cols = [c for c in df.columns if c.startswith("feedback.")]
    meta = {str(ex.id): ex.metadata for ex in data}
    df["split"] = [meta[str(i)].get("split") for i in df["example_id"]]
    means = df[cols].mean(numeric_only=True).round(3)
    print(f"\n{results.experiment_name}\n{results.url}\n{len(data)} songs\n{means.to_string()}")
    print(df.groupby("split")[cols].mean(numeric_only=True).round(3).T.to_string())

    RESULTS.parent.mkdir(exist_ok=True)
    new = not RESULTS.exists()
    with open(RESULTS, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["experiment", "model", "prompt_commit", "split", "songs", *[c.removeprefix("feedback.") for c in cols]])
        w.writerow([results.experiment_name, a.model, commit.commit_hash[:8], a.split, len(data), *means.tolist()])


if __name__ == "__main__":
    main()
