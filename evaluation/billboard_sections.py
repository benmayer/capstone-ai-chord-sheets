"""Can an LLM find a song's sections from its chords alone? Test on McGill Billboard.

    .venv/bin/python evaluation/billboard_sections.py [--songs 50] [--model gpt-5.4-mini]

Billboard (890 chart songs, 1958-1991) has what our lyric data lacks: section names (intro, verse,
chorus...) and the chords bar by bar, annotated by musicians. No lyrics and no audio, so this isolates
one signal a freelancer uses: repeated chord progressions. Title and artist are NOT sent, so the model
can't recall a famous song's structure; it only sees numbered bars.

Scores: boundaries (section starts vs. the annotators', exact and +-1 bar), and label accuracy per bar
(Verse 2 counts as Verse). Two no-AI baselines put the numbers in context: a new section every 8 bars,
and labelling every bar "Verse" (the most common section).
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langsmith import Client

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "pipeline"))
import sheet  # noqa: E402  (label parsing helpers)

BILLBOARD = ROOT / "data/raw/billboard/salami/McGill-Billboard"
DATASET = "billboard-sections"
RESULTS = ROOT / "evaluation/results/billboard_sections.csv"
LABELS = ["Intro", "Verse", "Pre-chorus", "Chorus", "Bridge", "Instrumental", "Outro"]
FUNCTION = {"intro": "Intro", "pre-intro": "Intro", "verse": "Verse", "pre-verse": "Verse",
            "pre-chorus": "Pre-chorus", "prechorus": "Pre-chorus", "pre chorus": "Pre-chorus",
            "chorus": "Chorus", "refrain": "Chorus", "bridge": "Bridge",
            "solo": "Instrumental", "instrumental": "Instrumental", "interlude": "Instrumental",
            "theme": "Instrumental", "main theme": "Instrumental",
            "outro": "Outro", "fadeout": "Outro", "fade out": "Outro", "coda": "Outro"}
QUAL = {"maj": "", "min": "m", "7": "7", "min7": "m7", "maj7": "maj7", "dim": "dim", "aug": "aug",
        "sus4": "sus4", "sus2": "sus2", "maj6": "6", "min6": "m6", "9": "9", "hdim7": "m7b5", "dim7": "dim7"}

SYSTEM = """You split a song into sections from its chord progression.
You get the song as numbered bars in 4/4, one line per bar: "n: chords" (several chords = several changes within the bar; N.C. = no chord).
Return JSON only, in this shape: {"sections": [{"label": "Intro", "first_bar": 0}, ...]}
- Labels: Intro, Verse, Pre-chorus, Chorus, Bridge, Instrumental, Outro. You may number repeats (Verse 2).
- first_bar is the bar where the section starts, in ascending order; the first section starts at bar 0.
- Sections usually last a multiple of 4 bars. A progression that comes back is usually the same kind of section."""


def symbol(c):
    if c in ("N", "X", "&pause"):
        return "N.C."
    root, _, q = c.partition(":")
    q = q.split("/")[0].split("(")[0]
    return root + QUAL.get(q or "maj", q)


def parse(path):
    """-> (bars: [str], truth: [{"label", "first_bar"}]) or None if not 4/4 or nothing to score."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if "# metre: 4/4" not in text:
        return None
    bars, truth, prev = [], [], "N.C."
    for line in text.splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        rest = line.split("\t", 1)[1]
        func = None
        for tok in [t.strip().lower() for t in rest.split(",")]:
            if tok in FUNCTION:
                func = FUNCTION[tok]
            elif tok in ("trans", "transition", "noise", "applause"):
                func = func or "Other"
        letter = re.match(r"^\s*[A-Z]'*\s*,", rest)
        cells = re.findall(r"\|([^|]*)(?=\|)", rest)
        reps = re.search(r"\|\s*x(\d+)", rest)
        line_bars = []
        for cell in cells:
            beats = cell.split()
            if not beats:
                continue
            chords = []
            for b in beats:
                c = prev if b == "." else symbol(b)
                prev = c
                if not chords or chords[-1] != c:
                    chords.append(c)
            line_bars.append(" ".join(chords))
        line_bars *= int(reps.group(1)) if reps else 1
        if line_bars and (letter or func):          # a new section starts on this line
            label = func or (truth[-1]["label"] if truth else "Other")
            if not truth or truth[-1]["first_bar"] != len(bars):
                truth.append({"label": label, "first_bar": len(bars)})
        bars += line_bars
    if len(bars) < 16 or len(truth) < 3:
        return None
    if truth[0]["first_bar"] != 0:
        truth.insert(0, {"label": "Other", "first_bar": 0})
    return bars, truth


def per_bar(sections, n):
    labels, cur = [], None
    starts = {s["first_bar"]: re.sub(r"\s*\d+$", "", s["label"]) for s in sections}
    for i in range(n):
        cur = starts.get(i, cur)
        labels.append(cur)
    return labels


def pick_songs(n, seed=0):
    seen, songs = set(), []
    for d in sorted(BILLBOARD.iterdir(), key=lambda p: int(p.name)):
        f = d / "salami_chords.txt"
        head = f.read_text(errors="replace").splitlines()[:2]
        key = tuple(h.lower() for h in head)              # the same song can chart more than once
        parsed = parse(f) if key not in seen else None
        if parsed:
            seen.add(key)
            songs.append((d.name, *parsed))
    random.Random(seed).shuffle(songs)
    return songs[:n]


def ensure_dataset(client, n):
    if client.has_dataset(dataset_name=DATASET):
        return client.read_dataset(dataset_name=DATASET)
    ds = client.create_dataset(DATASET, description=(
        f"{n} McGill Billboard songs in 4/4 (random, seed 0, no duplicates): chords bar by bar, no title, no lyrics. "
        "Reference: the annotators' sections (start bar + function mapped to Intro/Verse/Pre-chorus/Chorus/Bridge/Instrumental/Outro/Other)."))
    client.create_examples(dataset_id=ds.id, examples=[
        {"inputs": {"bars": "\n".join(f"{i}: {b}" for i, b in enumerate(bars))},
         "outputs": {"sections": truth, "n_bars": len(bars)},
         "metadata": {"billboard_id": sid, "bars": len(bars), "sections": len(truth)}}
        for sid, bars, truth in pick_songs(n)])
    return ds


def make_target(model):
    def target(inputs):
        from langsmith.wrappers import wrap_openai
        from openai import OpenAI
        n = len(inputs["bars"].splitlines())
        resp = wrap_openai(OpenAI()).chat.completions.create(
            model=model, max_completion_tokens=16000, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": inputs["bars"]}])
        try:
            raw = json.loads(resp.choices[0].message.content).get("sections", [])
        except (ValueError, AttributeError):
            raw = []
        secs = [{"label": s["label"], "first_line": s.get("first_bar")} for s in raw if isinstance(s, dict)]
        secs = sheet.clean_sections(secs, n)
        return {"sections": sorted(({"label": s["label"], "first_bar": s["first_line"]} for s in secs),
                                   key=lambda s: s["first_bar"])}
    target.__name__ = f"chords-only-{model}"
    return target


def _prf(pred, true, tol):
    hp = sum(any(abs(p - t) <= tol for t in true) for p in pred)
    ht = sum(any(abs(p - t) <= tol for p in pred) for t in true)
    p, r = (hp / len(pred) if pred else 0.0), (ht / len(true) if true else 0.0)
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def boundaries(outputs, reference_outputs):
    pred = sorted({s["first_bar"] for s in outputs["sections"]})
    true = [s["first_bar"] for s in reference_outputs["sections"]]
    p, r, f = _prf(pred, true, 0)
    return {"results": [{"key": "boundary_precision", "score": p}, {"key": "boundary_recall", "score": r},
                        {"key": "boundary_f1", "score": f}, {"key": "boundary_f1_pm1", "score": _prf(pred, true, 1)[2]}]}


def label_accuracy(outputs, reference_outputs):
    """Share of bars whose section type is right (Verse 2 = Verse)."""
    n = reference_outputs["n_bars"]
    pb, tb = per_bar(outputs["sections"], n), per_bar(reference_outputs["sections"], n)
    scored = [(p, t) for p, t in zip(pb, tb) if t != "Other"]
    return {"key": "label_accuracy", "score": sum(p == t for p, t in scored) / len(scored) if scored else None}


def chorus_f1(outputs, reference_outputs):
    """Finding the chorus: per bar, chorus or not."""
    n = reference_outputs["n_bars"]
    pb, tb = per_bar(outputs["sections"], n), per_bar(reference_outputs["sections"], n)
    tp = sum(p == t == "Chorus" for p, t in zip(pb, tb))
    fp, fn = sum(p == "Chorus" != t for p, t in zip(pb, tb)), sum(t == "Chorus" != p for p, t in zip(pb, tb))
    return {"key": "chorus_f1", "score": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None}


def baselines(examples):
    """No AI: a section every 8 bars; every bar called Verse."""
    out = {"every8_f1": [], "every8_f1_pm1": [], "all_verse_accuracy": []}
    for ex in examples:
        ref = ex.outputs
        pred = {"sections": [{"label": "Verse", "first_bar": b} for b in range(0, ref["n_bars"], 8)]}
        b = {r["key"]: r["score"] for r in boundaries(pred, ref)["results"]}
        out["every8_f1"].append(b["boundary_f1"])
        out["every8_f1_pm1"].append(b["boundary_f1_pm1"])
        out["all_verse_accuracy"].append(label_accuracy(pred, ref)["score"])
    return {k: round(sum(v) / len(v), 3) for k, v in out.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--songs", type=int, default=50)
    ap.add_argument("--model", default=sheet.MODEL)
    a = ap.parse_args()
    client = Client()
    ds = ensure_dataset(client, a.songs)
    data = list(client.list_examples(dataset_id=ds.id))
    print("baselines (no AI):", baselines(data))
    results = client.evaluate(
        make_target(a.model), data=data, evaluators=[boundaries, label_accuracy, chorus_f1],
        experiment_prefix=f"chords-only-{a.model}",
        description=f"Sections from chords alone (no lyrics, no title), {a.model}, {len(data)} Billboard songs",
        metadata={"model": a.model, "songs": len(data), "input": "chords per bar"}, max_concurrency=4)
    df = results.to_pandas()
    cols = [c for c in df.columns if c.startswith("feedback.")]
    means = df[cols].mean(numeric_only=True).round(3)
    print(f"\n{results.experiment_name}\n{results.url}\n{means.to_string()}")
    RESULTS.parent.mkdir(exist_ok=True)
    new = not RESULTS.exists()
    with open(RESULTS, "a") as f:
        if new:
            f.write("experiment,model,songs," + ",".join(c.removeprefix("feedback.") for c in cols) + "\n")
        f.write(f"{results.experiment_name},{a.model},{len(data)}," + ",".join(str(v) for v in means.tolist()) + "\n")


if __name__ == "__main__":
    main()
