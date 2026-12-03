"""Show what Demucs does: waveform of the full song vs. its vocal and instrumental stems.

Writes three listenable MP3s + two PNGs (whole song, 15 s zoom).
Stems must already exist in data/processed/separated/htdemucs/<stem name>/ (run Demucs first).
Run: uv run --no-project --with matplotlib --with soundfile --with numpy python visuals/demucs_waveforms.py
     ... visuals/demucs_waveforms.py --song Oasis_-_Wonderwall --original /path/to.wav --out visuals/demucs/wonderwall
"""
import argparse
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
SONG = "HILA_-_Give_Me_the_Same"   # default: the demo song
SR = 44100

TRACKS = [  # (file name, label, what it is for, colour)
    ("1_original", "Original song", "BTC reads chords from this full mix", "#6b7280"),
    ("2_vocals", "Vocals only (Demucs)", "Whisper writes the lyrics from this", "#2563eb"),
    ("3_instrumental", "Instrumental (Demucs)", "the rest: guitar, bass, drums, keys", "#d97706"),
]


def load(path):
    """Decode any audio file with ffmpeg to mono float32 at SR."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def to_mp3(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:a",
                    "-codec:a", "libmp3lame", "-q:a", "2", str(dst)], check=True)


def envelope(y, bins):
    """Min/max per pixel column: how audio editors draw a waveform."""
    chunks = np.array_split(y, bins)
    return np.array([c.min() for c in chunks]), np.array([c.max() for c in chunks])


def plot(signals, start, end, path, title):
    fig, axes = plt.subplots(3, 1, figsize=(16, 9), sharex=True)
    t0, t1 = int(start * SR), int(end * SR)
    for ax, (name, label, use, colour) in zip(axes, TRACKS):
        y = signals[name][t0:t1]
        lo, hi = envelope(y, 2000)
        t = np.linspace(start, end, len(lo))
        ax.fill_between(t, lo, hi, color=colour, linewidth=0)
        ax.set_ylim(-1, 1)
        ax.set_yticks([])
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.text(0.0, 1.02, label, transform=ax.transAxes, fontsize=17, weight="bold", color=colour)
        ax.text(1.0, 1.02, use, transform=ax.transAxes, fontsize=13, color="#374151", ha="right")
    axes[-1].set_xlabel("seconds", fontsize=12)
    fig.suptitle(title, fontsize=20, x=0.06, ha="left", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", default=SONG, help="Demucs folder name")
    ap.add_argument("--original", type=Path, default=ROOT / "data/raw/jamendolyrics/repo/mp3" / f"{SONG}.mp3")
    ap.add_argument("--out", type=Path, default=ROOT / "visuals/demucs")
    ap.add_argument("--zoom-start", type=int, help="also draw a 15 s zoom from this second (e.g. a loud chorus)")
    a = ap.parse_args()
    OUT, stems = a.out, ROOT / "data/processed/separated/htdemucs" / a.song
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {"1_original": a.original, "2_vocals": stems / "vocals.wav", "3_instrumental": stems / "no_vocals.wav"}
    signals = {}
    for name, src in sources.items():
        to_mp3(src, OUT / f"{name}.mp3")
        signals[name] = load(src)
    n = min(len(s) for s in signals.values())
    signals = {k: v[:n] for k, v in signals.items()}
    peak = max(np.abs(v).max() for v in signals.values())  # one scale for all three: loudness is comparable
    signals = {k: v / peak for k, v in signals.items()}

    plot(signals, 0, n / SR, OUT / "waveforms_full_song.png", "Demucs splits one song into voice and band")

    # Zoom on the 15 s where the voice is loudest relative to the band (clearest picture)
    win, hop = 15 * SR, SR
    ratio = [np.sqrt(np.mean(signals["2_vocals"][i:i + win] ** 2)) /
             (np.sqrt(np.mean(signals["3_instrumental"][i:i + win] ** 2)) + 1e-9)
             for i in range(0, n - win, hop)]
    start = int(np.argmax(ratio))
    plot(signals, start, start + 15, OUT / "waveforms_zoom_15s.png",
         f"Zoom: {start}–{start + 15} s, flat blue = the singer pauses, the band keeps playing")
    if a.zoom_start is not None:
        z = a.zoom_start
        plot(signals, z, z + 15, OUT / f"waveforms_zoom_{z}-{z + 15}s.png",
             f"Zoom: {z}–{z + 15} s, the voice pulled out from under the full band")
    print(f"zoom window {start}-{start + 15} s; files in {OUT}")


if __name__ == "__main__":
    main()
