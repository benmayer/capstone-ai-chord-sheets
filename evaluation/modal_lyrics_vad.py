"""Does Whisper's voice filter (VAD) drop sung lines? Whisper medium on the Demucs vocals, VAD on vs. off.

Same 12 JamendoLyrics songs as modal_lyrics.py (3 per language, random_state=0), plus HILA, the demo song
(not in the 12). Both setups run on the same L4 in the same container, so only the filter differs.
Keeps every word with its confidence, for the "unsure words" and "two transcripts" experiments.

    caffeinate -i service/modal.sh run evaluation/modal_lyrics_vad.py

Writes evaluation/results/lyrics_vad_raw.json (resumable) and evaluation/results/lyrics_vad.csv.
WER is split into its parts: missed words (deletions), wrong words (substitutions), made-up words (insertions).
"""

import json
import sys
import time
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "evaluation/results/lyrics_vad_raw.json"
OUT = ROOT / "evaluation/results/lyrics_vad.csv"
DEMO_SONG = "HILA_-_Give_Me_the_Same.mp3"

if modal.is_local():
    sys.path.insert(0, str(ROOT / "service"))
    from modal_app import GPU, image
else:
    GPU, image = "L4", None

app = modal.App("lyrics-vad-benchmark", image=image)
results = modal.Dict.from_name("lyrics-vad-benchmark-results", create_if_missing=True)


@app.cls(gpu=GPU, timeout=30 * 60, scaledown_window=60, max_containers=1)
class Lyrics:
    @modal.enter()
    def load(self):
        sys.path.insert(0, "/root/app/pipeline")
        import transcribe
        self.t = transcribe

    @modal.method()
    def run(self, name: str, audio: bytes) -> dict:
        path = Path("/tmp/audio") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        t = time.perf_counter()
        vocals = self.t.separate_vocals(path)
        out = {"separation_s": round(time.perf_counter() - t, 1), "gpu": GPU, "setups": {}}
        for vad in (True, False):
            t = time.perf_counter()
            lines, words, lang = self.t.transcribe_lyrics(vocals, "medium", vad=vad)
            out["setups"]["vad_on" if vad else "vad_off"] = {
                "words": words, "lines": lines, "language": lang, "whisper_s": round(time.perf_counter() - t, 1)}
        results[Path(name).stem] = out
        return out

    @modal.method()
    def run_with_language(self, name: str, audio: bytes, language: str) -> dict:
        """Filter off, language given (here: the one the filter-on pass detected), so the intro can't mislead it."""
        path = Path("/tmp/audio") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        vocals = self.t.separate_vocals(path)
        t = time.perf_counter()
        lines, words, lang = self.t.transcribe_lyrics(vocals, "medium", vad=False, language=language)
        return {"words": words, "lines": lines, "language": lang, "whisper_s": round(time.perf_counter() - t, 1)}


def chosen_songs():
    sys.path.insert(0, str(ROOT / "evaluation"))
    from modal_lyrics import songs
    from run_lyrics import JL
    rows = [(Path(s.Filepath).name, s.Language, s.Genre) for _, s in songs(3).iterrows()]
    meta = __import__("pandas").read_csv(JL / "JamendoLyrics.csv")
    hila = meta[meta.Filepath == DEMO_SONG].iloc[0]
    return rows + [(DEMO_SONG, hila.Language, hila.Genre)]


def score_all(raw, chosen):
    import jiwer
    import pandas as pd
    from run_lyrics import LANG, norm, reference, score
    rows = []
    for name, language, genre in chosen:
        stem = Path(name).stem
        if stem not in raw:
            continue
        ref_toks, ref_starts = reference(stem)
        for setup, r in raw[stem]["setups"].items():
            wer, timing, within = score(ref_toks, ref_starts, r["words"])
            hyp = [t for w in r["words"] for t in norm(w["word"])]
            o = jiwer.process_words(" ".join(ref_toks), " ".join(hyp or ["_"]))
            rows.append({"song": stem, "language": language, "genre": genre, "setup": setup,
                         "in_benchmark": name != DEMO_SONG, "wer": round(wer, 3),
                         "missed": o.deletions, "wrong": o.substitutions, "made_up": o.insertions,
                         "ref_words": len(ref_toks), "within_300ms": round(within, 3),
                         "language_detected_ok": r["language"] == LANG[language],
                         "whisper_s": r["whisper_s"], "hardware": f"Modal {raw[stem]['gpu']}"})
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    b = df[df.in_benchmark]
    print(b.groupby("setup")[["wer", "within_300ms", "whisper_s"]].mean().round(3))
    print(b.groupby("setup")[["missed", "wrong", "made_up", "ref_words"]].sum())
    print(df.pivot_table(index="song", columns="setup", values="wer").round(3))


@app.local_entrypoint()
def main():
    from run_lyrics import JL
    chosen = chosen_songs()
    raw = json.loads(RAW.read_text()) if RAW.exists() else {}
    for name, *_ in chosen:
        stem = Path(name).stem
        if stem not in raw and results.contains(stem):
            raw[stem] = results[stem]
    todo = [name for name, *_ in chosen if Path(name).stem not in raw]
    print(f"{len(chosen)} songs, {len(todo)} to run on Modal")
    calls = [(n, Lyrics().run.spawn(n, (JL / "mp3" / n).read_bytes())) for n in todo]
    for name, call in calls:
        raw[Path(name).stem] = call.get()
        RAW.write_text(json.dumps(raw))
        print(f"done {name}", flush=True)
    todo = [name for name, *_ in chosen if "vad_off_lang" not in raw[Path(name).stem]["setups"]]
    calls = [(n, Lyrics().run_with_language.spawn(n, (JL / "mp3" / n).read_bytes(),
                                                  raw[Path(n).stem]["setups"]["vad_on"]["language"])) for n in todo]
    for name, call in calls:
        raw[Path(name).stem]["setups"]["vad_off_lang"] = call.get()
        RAW.write_text(json.dumps(raw))
        print(f"done {name} (language given)", flush=True)
    score_all(raw, chosen)
