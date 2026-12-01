"""Labelling sheets for hand-labelling song sections: one Markdown file per song, a row per bar with the
chords and the lyrics sung in that bar, and an empty Section column to fill in while listening.

    .venv/bin/python evaluation/make_label_sheets.py            # 20 dev songs, 5 per language

Bars come from madmom's downbeat tracker (RNN + DBN, 3/4 or 4/4), chords from BTC large vocabulary
(* = confidence below 0.5), lyrics and their word timings from JamendoLyrics' hand annotations (not
Whisper). Everything is estimated by software except the lyrics, so the grid can be off by a beat.

The sheets hold song lyrics, so they stay local (evaluation/labels/sheets/ is gitignored); only the
filled-in labels (section name + bar + time) get committed, via a parser written once labels exist.
"""

import csv
import hashlib
import json
import re
import os
import sys
from pathlib import Path

os.environ["LANGSMITH_TRACING"] = "false"   # no traces for a batch job like this
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "evaluation"), str(ROOT / "pipeline")]
from chord_models import btc_large_vocab  # noqa: E402
from section_labels import JAMENDO, build_examples  # noqa: E402
from transcribe import LOW_CONFIDENCE, chord_symbol  # noqa: E402

OUT = ROOT / "evaluation/labels/sheets"
CACHE = OUT / ".cache"      # beats + chords per song, so a re-run takes seconds
PER_LANGUAGE = 5
SNAP = 0.15   # a word sung up to 0.15 beat before a downbeat belongs to the new bar (onsets are marked a hair early)


def pick():
    dev = [e["metadata"] for e in build_examples() if e["split"] == "dev"]
    dev.sort(key=lambda m: hashlib.sha256(m["song"].encode()).hexdigest())
    chosen = []
    for lang in ("English", "French", "German", "Spanish"):
        chosen += [m for m in dev if m["language"] == lang][:PER_LANGUAGE]
    return chosen


def words(stem):
    """[(start, word, starts_line)] from the hand annotations."""
    toks = (JAMENDO / "lyrics" / f"{stem}.words.txt").read_text(encoding="utf-8").split()
    rows = list(csv.DictReader(open(JAMENDO / "annotations/words" / f"{stem}.csv", encoding="utf-8")))
    out, new_line = [], True
    for tok, r in zip(toks, rows):
        out.append((float(r["word_start"]), tok, new_line))
        new_line = r["line_end"] not in ("", "nan")
    return out


def downbeats(audio):
    from madmom.features.downbeats import DBNDownBeatTrackingProcessor, RNNDownBeatProcessor
    beats = DBNDownBeatTrackingProcessor(beats_per_bar=[3, 4], fps=100)(RNNDownBeatProcessor()(str(audio)))
    return [(float(t), int(pos)) for t, pos in beats]


def mmss(t):
    m, s = divmod(int(round(t)), 60)
    return f"{m}:{s:02d}"


def bar_rows(beats, chords, sung, duration):
    """Group beats into bars (a bar starts at beat position 1) and put chords and words into each.
    A word sung on the downbeat is **bold**; words before it in the row above are the pickup (Auftakt)."""
    bars, cur = [], []
    for t, pos in beats:
        if pos == 1 and cur:
            bars.append(cur)
            cur = []
        cur.append(t)
    if cur:
        bars.append(cur)

    def chord_at(t):
        for s, e, label, conf in chords:
            if s <= t < e:
                return chord_symbol(label) + ("*" if conf is not None and conf < LOW_CONFIDENCE else "")
        return "N.C."

    beat_len = (beats[-1][0] - beats[0][0]) / (len(beats) - 1)
    tol = SNAP * beat_len
    rows = []
    for i, bar in enumerate(bars):
        start = bar[0] - (tol if i else 0)
        end = bars[i + 1][0] - tol if i + 1 < len(bars) else duration
        per_beat = [chord_at(t + 0.05) for t in bar]
        cells = [per_beat[0]] + ["." if c == p else c for p, c in zip(per_beat, per_beat[1:])]
        chord_text = per_beat[0] if len(set(per_beat)) == 1 else " ".join(cells)
        if i == 0 and sung and sung[0][0] < start:   # words before the first downbeat (pickup) go in bar 1
            lyric_words = [w for w in sung if w[0] < end]
        else:
            lyric_words = [w for w in sung if start <= w[0] < end]
        lyric = " ".join(("/ " if new and j > 0 else "") + (f"**{w}**" if abs(t - bar[0]) <= tol else w)
                         for j, (t, w, new) in enumerate(lyric_words))
        if lyric_words and lyric_words[0][2]:
            lyric = "/ " + lyric if i > 0 else lyric
        rows.append((i + 1, mmss(start), chord_text, lyric))
    return rows


def existing(path):
    """Labels and notes already typed into a sheet, so regenerating never loses them."""
    if not path.exists():
        return {"labels": {}, "notes": "", "lyrics": {}}
    text = path.read_text(encoding="utf-8")
    note = re.search(r"^Notes \(optional[^)]*\):(.*)$", text, re.M)
    labels, lyrics = {}, {}
    for row in re.findall(r"^\|\s*(\d+)\s*\|[^|]*\|[^|]*\|([^|]*)\|([^|]*)\|\s*$", text, re.M):
        lyrics[int(row[0])] = row[1].strip()
        if row[2].strip():
            labels[int(row[0])] = row[2].strip()
    return {"labels": labels, "notes": note.group(1).strip() if note else "", "lyrics": lyrics}


def write_sheet(n, m, meta):
    stem = m["song"]
    path = OUT / f"{n:02d}_{stem}.md"
    old = existing(path)
    audio = JAMENDO / "mp3" / f"{stem}.mp3"
    import librosa
    cached = CACHE / f"{stem}.json"
    if cached.exists():
        c = json.loads(cached.read_text())
    else:
        c = {"duration": librosa.get_duration(path=str(audio)), "beats": downbeats(audio),
             "chords": [list(x) for x in btc_large_vocab(str(audio))]}
        CACHE.mkdir(exist_ok=True)
        cached.write_text(json.dumps(c))
    duration, beats = c["duration"], [tuple(b) for b in c["beats"]]
    rows = bar_rows(beats, [tuple(x) for x in c["chords"]], words(stem), duration)
    bpm = 60 / ((beats[-1][0] - beats[0][0]) / (len(beats) - 1))
    beats_per_bar = max(pos for _, pos in beats)
    lines = [
        f"# {n:02d}. {meta['Title']} – {meta['Artist']}",
        "",
        f"{m['language']}, {meta['Genre']}, {mmss(duration)} · about {bpm:.0f} BPM, {beats_per_bar}/4 (estimated) · "
        f"{len(rows)} bars · licence {meta['LicenseType']}",
        "",
        f"Audio: [{stem}.mp3](../../../data/raw/jamendolyrics/repo/mp3/{stem}.mp3) · [Jamendo page]({meta['URL']})",
        "",
        "Write the section name on the bar where its first downbeat is (**bold** = word sung on beat 1). "
        "Pickup words (Auftakt) stay at the end of the bar above, as on a chord sheet. Leave the other rows empty.",
        "",
        "Notes (optional; e.g. grid off by a beat, unclear part):" + (f" {old['notes']}" if old.get("notes") else ""),
        "",
        "| Bar | Time | Chords (AI) | Lyrics (sung in this bar; / = new line) | Section |",
        "| ---: | ---: | --- | --- | --- |",
    ]
    lines += [f"| {b} | {t} | {c} | {l.replace('|', '/')} | {old['labels'].get(b, '')} |" for b, t, c, l in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for b, _, _, l in rows:        # a labelled bar whose words moved: worth a second look
        if b in old["labels"] and old["lyrics"].get(b, l).replace("**", "") != l.replace("**", ""):
            print(f"   check bar {b} ({old['labels'][b]}): lyrics now '{l}'")
    return path, len(rows), bpm


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {Path(r["Filepath"]).stem: r for r in csv.DictReader(open(JAMENDO / "JamendoLyrics.csv", encoding="utf-8"))}
    index = ["# Section labelling: 20 songs", "",
             "For each song: open the sheet, play the audio, and write a section name in the **Section** column on the "
             "bar where a section starts. Names: Intro, Verse, Pre-chorus, Chorus, Bridge, Instrumental, Outro "
             "(number repeats if you like: Verse 2). Everything else stays blank.", "",
             "- **Pickups (Auftakt):** a section starts on its first downbeat. Words sung on beat 1 are **bold**; "
             "words before them sit at the end of the bar above, as on a chord sheet. Label the bar with the bold word.",
             "- **Bars and beats** are estimated by a beat tracker (madmom): the grid can be off by a beat or "
             "take a 4-bar phrase as two bars. If so, say so in the sheet's notes line.",
             "- **Chords** are BTC's guesses, not checked (* = the model is unsure). They are there to help you see "
             "the progression repeat, not to be corrected.",
             "- **Lyrics** are JamendoLyrics' hand annotations with their own word timings, so they are reliable.",
             "- Also useful for Chleo: write down roughly how long each song took you.", "",
             "| # | Song | Language | Bars | BPM |", "| ---: | --- | --- | ---: | ---: |"]
    for n, m in enumerate(pick(), 1):
        path, bars, bpm = write_sheet(n, m, meta[m["song"]])
        index.append(f"| {n} | [{meta[m['song']]['Title']} – {meta[m['song']]['Artist']}]({path.name}) | {m['language']} | {bars} | {bpm:.0f} |")
        print(f"{n:2d} {m['song']}: {bars} bars, {bpm:.0f} BPM", flush=True)
    (OUT / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
