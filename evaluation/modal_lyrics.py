"""Lyrics benchmark on Modal: the GPU work runs in the cloud, the scoring stays here.

Per song: Demucs once, then Whisper small and medium, each on the full mix and on the isolated vocals
(4 setups). Same songs and scoring as run_lyrics.py (3 non-polyphonic songs per language, random_state=0).

    service/modal.sh run evaluation/modal_lyrics.py                     # all 12 songs
    service/modal.sh run evaluation/modal_lyrics.py --per-language 1    # quick check

Run it detached and keep the Mac awake: a sleeping laptop drops the connection and `modal run` would
stop the job. Each song's result is also kept in a Modal Dict, so a rerun collects finished songs:

    caffeinate -i service/modal.sh run --detach evaluation/modal_lyrics.py

Writes evaluation/results/lyrics_raw.json (Whisper output per song and setup; resumable: songs already
there are skipped) and evaluation/results/lyrics.csv (scores). One L4 container runs the songs in turn.
Runtimes are measured on the GPU and include loading the Whisper model.
"""

import json
import sys
import time
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "evaluation/results/lyrics_raw.json"
SIZES = ("small", "medium")

if modal.is_local():
    sys.path.insert(0, str(ROOT / "service"))
    from modal_app import GPU, image   # the service's image: models baked in, layers already built
else:
    GPU, image = "L4", None             # inside the container the image is already running

app = modal.App("lyrics-benchmark", image=image)
results = modal.Dict.from_name("lyrics-benchmark-results", create_if_missing=True)   # survives disconnects


@app.cls(gpu=GPU, timeout=30 * 60, scaledown_window=60, max_containers=1)
class Lyrics:
    @modal.enter()
    def load(self):
        sys.path.insert(0, "/root/app/pipeline")
        import transcribe
        from faster_whisper import download_model

        download_model("small")   # medium is baked into the image; small is ~0.5 GB
        self.t = transcribe

    @modal.method()
    def run(self, name: str, audio: bytes) -> dict:
        path = Path("/tmp/audio") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        t = time.perf_counter()
        vocals = self.t.separate_vocals(path)
        out = {"separation_s": round(time.perf_counter() - t, 1), "gpu": GPU, "setups": {}}
        for size in SIZES:
            for demucs in (False, True):
                t = time.perf_counter()
                _, words, lang = self.t.transcribe_lyrics(vocals if demucs else path, size)
                out["setups"][f"{size}|{demucs}"] = {"words": [{"word": w["word"], "start": w["start"]} for w in words],
                                                     "language": lang, "whisper_s": round(time.perf_counter() - t, 1)}
        results[Path(name).stem] = out
        return out


def songs(per_language):
    import pandas as pd
    from run_lyrics import JL
    meta = pd.read_csv(JL / "JamendoLyrics.csv")
    return meta[~meta.Polyphonic].groupby("Language").sample(per_language, random_state=0)


def score_all(raw, chosen):
    """Score the saved Whisper output with run_lyrics.py's functions; same columns as before, plus hardware."""
    import pandas as pd
    from run_lyrics import LANG, OUT, reference, score
    rows = []
    for _, s in chosen.iterrows():
        stem = Path(s.Filepath).stem
        if stem not in raw:
            continue
        ref_toks, ref_starts = reference(stem)
        for size in SIZES:
            for demucs in (False, True):
                r = raw[stem]["setups"][f"{size}|{demucs}"]
                wer, timing, within = score(ref_toks, ref_starts, r["words"])
                rows.append({"song": stem, "language": s.Language, "genre": s.Genre,
                             "whisper": size, "demucs": demucs,
                             "setup": f"{size} + Demucs" if demucs else f"{size}, full mix",
                             "wer": round(wer, 3), "timing_median_s": None if timing is None else round(timing, 3),
                             "within_300ms": round(within, 3),
                             "language_detected_ok": r["language"] == LANG[s.Language],
                             "runtime_s": round(r["whisper_s"] + (raw[stem]["separation_s"] if demucs else 0), 1),
                             "ref_words": len(ref_toks), "hardware": f"Modal {raw[stem]['gpu']}"})
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    print(df.groupby("setup")[["wer", "timing_median_s", "within_300ms", "runtime_s"]].mean().round(3))
    print(df.pivot_table(index="language", columns="setup", values="wer").round(2))


@app.local_entrypoint()
def main(per_language: int = 3):
    sys.path.insert(0, str(ROOT / "evaluation"))
    from run_lyrics import JL
    chosen = songs(per_language)
    raw = json.loads(RAW.read_text()) if RAW.exists() else {}
    for _, s in chosen.iterrows():                     # collect songs finished by an earlier, interrupted run
        stem = Path(s.Filepath).stem
        if stem not in raw and results.contains(stem):
            raw[stem] = results[stem]
    RAW.write_text(json.dumps(raw))
    todo = [s for _, s in chosen.iterrows() if Path(s.Filepath).stem not in raw]
    print(f"{len(chosen)} songs, {len(todo)} to run on Modal")
    if todo:
        names = [Path(s.Filepath).name for s in todo]
        audio = [(JL / "mp3" / s.Filepath).read_bytes() for s in todo]
        calls = [Lyrics().run.spawn(n, a) for n, a in zip(names, audio)]   # all queued at once; run in turn
        for name, call in zip(names, calls):
            out = call.get()
            raw[Path(name).stem] = out
            RAW.write_text(json.dumps(raw))   # save as we go
            print(f"done {name}  separation {out['separation_s']} s", flush=True)
    score_all(raw, chosen)
