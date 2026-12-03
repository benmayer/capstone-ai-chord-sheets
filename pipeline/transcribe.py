"""Audio pipeline: song -> timed chords + timed lyrics, as JSON.

    Demucs (split vocals) -> faster-whisper (lyrics, word timestamps)
                          -> BTC large vocabulary (chords + confidence, on the full mix)

With draft=True (--sheet), pipeline/sheet.py then places the chords and an LLM labels the sections.
Each step is traced
in LangSmith when LANGSMITH_TRACING=true in .env (project LANGSMITH_PROJECT). Usage:

    .venv/bin/python pipeline/transcribe.py song.mp3 --title "..." --artist "..." [--sheet] -o out.json
"""

import argparse
import contextvars
import functools
import json
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from langsmith import get_current_run_tree, traceable

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")   # LangSmith key and settings; tracing is off without them
sys.path.insert(0, str(ROOT / "evaluation"))
from chord_models import btc_large_vocab  # noqa: E402  (the benchmark winner)

LOW_CONFIDENCE = 0.5   # chords below this are flagged for the freelancer
MIN_CHORD_S = 0.5      # shorter chord segments are merged into the previous one

QUALITY = {"maj": "", "min": "m", "7": "7", "min7": "m7", "maj7": "maj7", "dim": "dim",
           "aug": "aug", "min6": "m6", "maj6": "6", "minmaj7": "m(maj7)", "dim7": "dim7",
           "hdim7": "m7b5", "sus2": "sus2", "sus4": "sus4"}


# Guitar sheets spell these as flats (Bb, Eb, Ab); C# and F# stay sharp.
SPELLING = {"A#": "Bb", "D#": "Eb", "G#": "Ab"}


def chord_symbol(harte):
    """'E:min7' -> 'Em7', 'G#' -> 'Ab', 'N' -> 'N.C.'"""
    if harte in ("N", "X"):
        return "N.C."
    root, _, quality = harte.partition(":")
    return SPELLING.get(root, root) + QUALITY.get(quality or "maj", quality)


SEPARATED = ROOT / "data/processed/separated"   # cache: Demucs takes minutes per song on CPU


@traceable(run_type="tool", name="Separate vocals (Demucs)", metadata={"model": "htdemucs"})
def separate_vocals(audio):
    vocals = SEPARATED / "htdemucs" / Path(audio).stem / "vocals.wav"
    if not vocals.exists():
        subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs",
                        "-o", str(SEPARATED), str(audio)], check=True, capture_output=True)
    return vocals


STEMS = {"vocals": "vocals.wav", "music": "no_vocals.wav"}   # Demucs --two-stems output, by the name the page uses


def stems_mp3(audio, bitrate="112k"):
    """The two Demucs stems of an already separated song as MP3 bytes, for the demo page's mixer.
    ~0.8 MB a minute each, so a 5-minute song is ~4 MB a stem (Modal's Dict advises under 5 MiB a value)."""
    folder = SEPARATED / "htdemucs" / Path(audio).stem
    procs = {name: subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(folder / wav), "-codec:a", "libmp3lame",
                                     "-b:a", bitrate, "-f", "mp3", "-"], stdout=subprocess.PIPE)
             for name, wav in STEMS.items() if (folder / wav).exists()}
    out = {name: p.communicate()[0] for name, p in procs.items()}   # both encode in parallel
    return {name: data for name, data in out.items() if procs[name].returncode == 0 and data}


def device():
    """GPU when there is one (cloud service), else CPU (laptop)."""
    try:
        import ctranslate2
        return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    except Exception:
        return "cpu"


@functools.lru_cache(maxsize=2)
def whisper_model(size):
    from faster_whisper import WhisperModel
    dev = device()
    return WhisperModel(size, device=dev, compute_type="float16" if dev == "cuda" else "int8")


@traceable(run_type="tool", name="Transcribe lyrics (Whisper)", metadata={"model": "faster-whisper"})
def transcribe_lyrics(vocals, model_size="medium", vad=True, language=None):
    """vad: skip what the voice filter (Silero VAD) calls silence. On sung vocals it also drops real lines.
    language: e.g. "de"; None = Whisper guesses from the first 30 s (can go wrong on an instrumental intro)."""
    import librosa

    # Decode with librosa, not faster-whisper's PyAV path (fails with PyAV 19: unknown metadata_errors argument).
    samples, _ = librosa.load(str(vocals), sr=16000, mono=True)
    segments, info = whisper_model(model_size).transcribe(samples, word_timestamps=True, vad_filter=vad,
                                                             language=language)
    lines, words = [], []
    for seg in segments:
        lines.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": seg.text.strip()})
        words += [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip(),
                   "probability": round(w.probability, 3)} for w in seg.words]
    return lines, words, info.language


@traceable(run_type="tool", name="Detect chords (BTC)",
           metadata={"model": "BTC large vocabulary", "low_confidence": LOW_CONFIDENCE, "min_chord_s": MIN_CHORD_S})
def detect_chords(audio):
    merged = []
    for start, end, label, conf in btc_large_vocab(str(audio)):
        if merged and (end - start < MIN_CHORD_S or merged[-1]["harte"] == label):
            merged[-1]["end"] = end                  # absorb short blips / repeats
            continue
        merged.append({"start": start, "end": end, "harte": label, "confidence": conf})
    for c in merged:
        c["start"], c["end"], c["confidence"] = round(c["start"], 2), round(c["end"], 2), round(c["confidence"], 3)
        c["chord"] = chord_symbol(c["harte"])
        c["needs_review"] = c["confidence"] < LOW_CONFIDENCE
    return merged


@traceable(run_type="tool", name="Detect bars (madmom)", metadata={"model": "madmom RNN + DBN downbeats, 3/4 or 4/4"})
def detect_bars(audio):
    """Beats and downbeats, for the bar grid on the demo page (and, later, bars as input for section labels)."""
    from madmom.features.downbeats import DBNDownBeatTrackingProcessor, RNNDownBeatProcessor
    b = DBNDownBeatTrackingProcessor(beats_per_bar=[3, 4], fps=100)(RNNDownBeatProcessor()(str(audio)))
    beats = [[round(float(t), 3), int(pos)] for t, pos in b]
    bpm = 60 / ((beats[-1][0] - beats[0][0]) / (len(beats) - 1)) if len(beats) > 1 else None
    return {"beats": beats, "bpm": round(bpm, 1) if bpm else None,
            "beats_per_bar": max((pos for _, pos in beats), default=None)}


def trace_reference(rt):
    """Where this run lives in LangSmith: ids so another system can add child runs, plus a link for people."""
    try:
        url = rt.get_url()
    except Exception:   # a missing link must never break a song
        url = None
    return {"run_id": str(rt.id), "trace_id": str(rt.trace_id), "dotted_order": rt.dotted_order,
            "project": rt.session_name, "url": url}


def summary_outputs(result):
    """What the trace shows at the top: the stats, not every chord and word (those are in the child steps)."""
    return {"song": result["song"], "models": result["models"], "stats": result["stats"]}


@traceable(run_type="chain", name="Chord sheet pipeline", process_outputs=summary_outputs)
def run(audio, title, artist, use_demucs=True, whisper="medium", draft=False, progress=None, bars=False):
    """progress(stage, state, seconds) is called as each stage starts and ends (the demo page shows it live).
    bars=True also tracks beats and bars (CPU, in parallel with the GPU stages; a failure only drops the grid)."""
    report = progress or (lambda *a: None)
    timings = {}

    def stage(name, key, fn, *args):
        report(name, "running", None)
        t = time.perf_counter()
        out = fn(*args)
        timings[key] = round(time.perf_counter() - t, 1)
        report(name, "done", timings[key])
        return out

    bar_job, pool = None, None
    if bars:
        from concurrent.futures import ThreadPoolExecutor
        pool = ThreadPoolExecutor(1)
        bar_job = pool.submit(contextvars.copy_context().run, stage, "bars", "bars_s", detect_bars, audio)
    vocals = stage("separation", "separation_s", separate_vocals, audio) if use_demucs else audio
    lines, words, language = stage("lyrics", "lyrics_s", transcribe_lyrics, vocals, whisper)
    chords = stage("chords", "chords_s", detect_chords, audio)
    bar_grid = None
    if bar_job:
        try:
            bar_grid = bar_job.result()
        except Exception as e:   # the sheet never depends on the bar grid
            report("bars", "error", None)
            bar_grid = {"error": f"{type(e).__name__}: {e}"[:200]}
        pool.shutdown()
    timings = {"separation_s": timings.get("separation_s", 0.0), **timings}   # same keys and order as before

    played = [c for c in chords if c["chord"] != "N.C."]
    flagged = sum(c["needs_review"] for c in played)
    trace = None
    if (rt := get_current_run_tree()) is not None:   # searchable in LangSmith: filter, sort, chart
        rt.add_metadata({"title": title, "artist": artist, "language": language,
                         "chords": len(played), "flagged": flagged})
        rt.add_tags(["needs-review" if flagged else "no-flags"])
        trace = trace_reference(rt)
    result = {
        "song": {"title": title, "artist": artist, "language": language,
                 "duration_s": chords[-1]["end"] if chords else None},
        "models": {"separation": "htdemucs" if use_demucs else None,
                   "lyrics": f"faster-whisper {whisper} ({'float16, GPU' if device() == 'cuda' else 'int8, CPU'})",
                   "chords": "BTC large vocabulary (ISMIR 2019)"},
        "stats": {"chords": len(played),
                  "needs_review": flagged,
                  "mean_confidence": round(sum(c["confidence"] for c in played) / max(len(played), 1), 3),
                  "low_confidence_threshold": LOW_CONFIDENCE, **timings},
        "trace": trace,          # lets n8n and the MVP link to this trace
        "chords": chords,
        "lines": lines,
        "words": words,
    }
    if bars:
        result["bars"] = bar_grid
    if draft:   # chord placement + LLM section labels + guardrail, as child runs of this trace
        from sheet import draft_sheet
        report("sheet", "running", None)
        t = time.perf_counter()
        result["sheet"] = draft_sheet(result)
        result["stats"]["sheet_s"] = round(time.perf_counter() - t, 1)
        report("sheet", "done", result["stats"]["sheet_s"])
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--title", default="")
    ap.add_argument("--artist", default="")
    ap.add_argument("--no-demucs", action="store_true")
    ap.add_argument("--whisper", default="medium")
    ap.add_argument("--sheet", action="store_true", help="also draft the chord sheet (needs OPENAI_API_KEY)")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    result = run(a.audio, a.title, a.artist, not a.no_demucs, a.whisper, a.sheet)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    Path(a.out).write_text(text) if a.out else print(text)
