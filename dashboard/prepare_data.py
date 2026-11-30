"""Build the flat CSV tables the Tableau dashboard reads (dashboard/data/).

    .venv/bin/python dashboard/prepare_data.py

Tables:
  model_benchmark.csv   chord model scores per GuitarSet clip   (from evaluation/results)
  billboard_songs.csv   one row per Billboard song: chords, changes/min, difficulty
  billboard_chords.csv  one row per (song, chord): seconds played, open chord or not
  msd_songs.csv         Million Song Subset catalogue: key, mode, tempo, year, genre
  lyrics.csv            Whisper WER per song and setup             (from evaluation/results)
  review_share.csv      chords flagged for review per song          (from evaluation/results)
"""

import glob
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
OUT = ROOT / "dashboard/data"

KEYS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
QUALITY = {"maj": "", "min": "m", "7": "7", "min7": "m7", "maj7": "maj7", "dim": "dim",
           "aug": "aug", "sus4": "sus4", "sus2": "sus2", "maj6": "6", "min6": "m6",
           "hdim7": "m7b5", "dim7": "dim7", "9": "9", "min9": "m9", "maj9": "maj9", "11": "11", "13": "13"}
# Chords a beginner learns first: no barre needed.
OPEN_CHORDS = {"C", "A", "G", "E", "D", "Am", "Em", "Dm", "A7", "B7", "C7", "D7", "E7", "G7",
               "Am7", "Em7", "Dm7", "Cmaj7", "Fmaj7", "Asus2", "Asus4", "Dsus2", "Dsus4", "Esus4"}


def symbol(harte):
    """'A:min7/b3' -> 'Am7'; 'N'/'X' -> None. Extensions in brackets are dropped."""
    if harte in ("N", "X"):
        return None
    root, _, q = harte.split("/")[0].partition(":")
    q = (q or "maj").split("(")[0] or "maj"
    root = FLAT.get(root, root)
    return root + QUALITY.get(q, q)


def transpose(chord, semitones):
    """Shift a chord symbol's root: transpose('A#m', -1) -> 'Am'."""
    root = chord[:2] if len(chord) > 1 and chord[1] == "#" else chord[:1]
    return KEYS[(KEYS.index(root) + semitones) % 12] + chord[len(root):]


def best_capo(per_chord):
    """Capo fret 0-7 that makes the most playing time open chords.
    With a capo on fret k, a shape X sounds k semitones higher, so the shape is chord - k."""
    shares = []
    for k in range(8):
        shapes = per_chord.rename(lambda c: transpose(c, -k))
        shares.append(shapes[shapes.index.isin(OPEN_CHORDS)].sum() / shapes.sum())
    k = int(np.argmax(shares))
    return k, shares[k]


def model_benchmark():
    df = pd.read_csv(ROOT / "evaluation/results/guitarset.csv")
    df["style"] = df["style"].map({"BN": "Bossa nova", "SS": "Singer-songwriter",
                                   "Rock": "Rock", "Jazz": "Jazz", "Funk": "Funk"})
    df["model"] = df["model"].map({
        "template_baseline": "Template baseline (no ML)", "madmom_cnn_crf": "madmom CNN+CRF",
        "madmom_deepchroma": "madmom DeepChroma", "btc_majmin": "BTC maj/min",
        "btc_large_vocab": "BTC large vocabulary"})
    df["has_confidence"] = df["mean_confidence"].notna()
    df["realtime_factor"] = (df["duration_s"] / df["runtime_s"]).round(0)
    return df


def billboard():
    idx = pd.read_csv(RAW / "billboard/billboard-2.0-index.csv").dropna(subset=["title"])
    songs, chords = [], []
    for lab in sorted(glob.glob(str(RAW / "billboard/lab/McGill-Billboard/*/full.lab"))):
        sid = int(Path(lab).parent.name)
        meta = idx[idx["id"] == sid]
        if meta.empty:
            continue
        m = meta.iloc[0]
        seg = pd.read_csv(lab, sep="\t", header=None, names=["start", "end", "harte"])
        seg["chord"] = seg["harte"].map(symbol)
        seg["dur"] = seg["end"] - seg["start"]
        played = seg.dropna(subset=["chord"])
        if played.empty:
            continue
        # A "change" is a new chord, not a re-strike of the same one.
        changes = (played["chord"] != played["chord"].shift()).sum()
        minutes = played["dur"].sum() / 60
        per_chord = played.groupby("chord")["dur"].sum()
        open_share = per_chord[per_chord.index.isin(OPEN_CHORDS)].sum() / per_chord.sum()
        year = int(str(m["chart_date"])[:4])
        n_unique = len(per_chord)
        capo, capo_share = best_capo(per_chord)

        def level(share):
            return ("Beginner" if share >= 0.9 and n_unique <= 6 else
                    "Advanced" if share < 0.5 or n_unique > 12 else "Intermediate")
        songs.append({"song_id": sid, "title": m["title"], "artist": m["artist"], "year": year,
                      "decade": f"{year // 10 * 10}s", "peak_rank": m["peak_rank"],
                      "unique_chords": n_unique, "changes_per_min": round(changes / minutes, 1),
                      "open_chord_share": round(open_share, 3), "difficulty": level(open_share),
                      "best_capo_fret": capo, "open_chord_share_with_capo": round(capo_share, 3),
                      "difficulty_with_capo": level(capo_share)})
        for c, s in per_chord.items():
            chords.append({"song_id": sid, "decade": f"{year // 10 * 10}s", "chord": c,
                           "seconds": round(s, 1), "open_chord": c in OPEN_CHORDS})
    return pd.DataFrame(songs), pd.DataFrame(chords)


def difficulty_share(songs):
    """Long format for the 100% stacked bar: share of songs per difficulty, with and without capo."""
    rows = []
    for setting, col in (("Without capo", "difficulty"), ("With suggested capo", "difficulty_with_capo")):
        counts = songs[col].value_counts()
        for level_name in ("Beginner", "Intermediate", "Advanced"):
            n = int(counts.get(level_name, 0))
            rows.append({"capo_setting": setting, "difficulty": level_name,
                         "songs": n, "share": round(n / len(songs), 4)})
    return pd.DataFrame(rows)


def msd():
    import h5py

    rows = []
    for f in glob.glob(str(RAW / "msd/MillionSongSubset/**/*.h5"), recursive=True):
        with h5py.File(f) as h:
            meta, ana = h["metadata/songs"][0], h["analysis/songs"][0]
            terms = h["metadata/artist_terms"][:]
            year = int(h["musicbrainz/songs"][0]["year"])
            rows.append({
                "track_id": ana["track_id"].decode(), "title": meta["title"].decode(),
                "artist": meta["artist_name"].decode(),
                "genre": terms[0].decode() if len(terms) else None,
                "year": year or None, "decade": f"{year // 10 * 10}s" if year else None,
                "key": KEYS[int(ana["key"])], "mode": "major" if ana["mode"] == 1 else "minor",
                "key_confidence": round(float(ana["key_confidence"]), 3),
                "tempo_bpm": round(float(ana["tempo"]), 1),
                "duration_s": round(float(ana["duration"]), 1),
                "loudness_db": round(float(ana["loudness"]), 1),
                "song_hotttnesss": None if np.isnan(meta["song_hotttnesss"]) else round(float(meta["song_hotttnesss"]), 3),
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    tables = {"model_benchmark": model_benchmark()}
    tables["billboard_songs"], tables["billboard_chords"] = billboard()
    tables["difficulty_share"] = difficulty_share(tables["billboard_songs"])
    tables["msd_songs"] = msd()
    # Results of the other benchmarks, passed through when they exist.
    for name in ("lyrics", "review_share"):
        f = ROOT / "evaluation/results" / f"{name}.csv"
        if f.exists():
            tables[name] = pd.read_csv(f)
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False)
        print(f"{name:18s} {len(df):6d} rows")
