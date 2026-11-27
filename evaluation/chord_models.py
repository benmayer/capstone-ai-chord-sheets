"""Chord recognition models under test.

Each model takes an audio path and returns a list of (start, end, label, confidence)
segments. Labels use the Harte syntax mir_eval expects (e.g. "G:maj", "E:min", "N").
Confidence is in [0, 1], or None when the model does not expose one.
"""

import numpy as np

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _frames_to_segments(labels, conf, fps):
    """Merge consecutive frames with the same label into segments."""
    segments, start = [], 0
    for i in range(1, len(labels) + 1):
        if i == len(labels) or labels[i] != labels[start]:
            c = float(np.mean(conf[start:i])) if conf is not None else None
            segments.append((start / fps, i / fps, labels[start], c))
            start = i
    return segments


# --- 1. Template baseline: chroma + 24 major/minor templates -----------------
# The "no machine learning" reference point: if a trained model can't beat this,
# it isn't worth its cost.

def _templates():
    names, temps = [], []
    for root in range(12):
        for quality, intervals in (("maj", (0, 4, 7)), ("min", (0, 3, 7))):
            t = np.zeros(12)
            t[[(root + i) % 12 for i in intervals]] = 1
            names.append(f"{NOTES[root]}:{quality}")
            temps.append(t / np.linalg.norm(t))
    return names, np.array(temps)


def template_baseline(path, sr=22050, hop=4096):
    import librosa
    import scipy.ndimage

    y, sr = librosa.load(path, sr=sr, mono=True)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    chroma = scipy.ndimage.median_filter(chroma, size=(1, 9))  # smooth over ~1.7 s
    energy = chroma.sum(axis=0)
    chroma = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)

    names, temps = _templates()
    sims = temps @ chroma                       # cosine similarity, 24 x frames
    best = sims.argmax(axis=0)
    labels = [names[b] for b in best]
    conf = sims.max(axis=0)
    quiet = energy < 0.1 * np.median(energy)    # near-silence -> no chord
    labels = ["N" if q else l for q, l in zip(quiet, labels)]
    return _frames_to_segments(labels, conf, sr / hop)


# --- 2. madmom CNN + CRF (Korzeniowski & Widmer 2016) ------------------------

_cache = {}


def madmom_cnn_crf(path):
    from madmom.features.chords import CNNChordFeatureProcessor, CRFChordRecognitionProcessor

    if "cnn" not in _cache:
        _cache["cnn"] = (CNNChordFeatureProcessor(), CRFChordRecognitionProcessor())
    feat, decode = _cache["cnn"]
    return [(float(s), float(e), str(l), None) for s, e, l in decode(feat(path))]


# --- 3. madmom deep chroma + classifier (Korzeniowski & Widmer 2016) ---------
# A learned chroma (instead of the hand-made one in the baseline) + a classifier.

def madmom_deepchroma(path):
    from madmom.audio.chroma import DeepChromaProcessor
    from madmom.features.chords import DeepChromaChordRecognitionProcessor

    if "dc" not in _cache:
        _cache["dc"] = (DeepChromaProcessor(), DeepChromaChordRecognitionProcessor())
    chroma_proc, decode = _cache["dc"]
    chroma = chroma_proc(path)
    segments = decode(chroma)
    return [(float(s), float(e), str(l), None) for s, e, l in segments]


# --- 4. BTC: bi-directional transformer (Park et al., ISMIR 2019) ------------
# Code from HF puar-playground/btc-chord (MIT), reviewed 2026-11-27. We skip its
# trust_remote_code loader and load the weights with weights_only=True: the pickles
# only reference tensors, numpy scalars and OrderedDict (checked with pickletools).
# Confidence = softmax probability of the chosen chord, per frame.

BTC_CFG = dict(feature_size=144, timestep=108, input_dropout=0.2, layer_dropout=0.2,
               attention_dropout=0.2, relu_dropout=0.2, num_layers=8, num_heads=4,
               hidden_size=128, total_key_depth=128, total_value_depth=128,
               filter_size=128, loss="ce", probs_out=False)


def _load_btc(large_voca):
    import sys
    import torch
    import numpy.core.multiarray as ma
    from huggingface_hub import snapshot_download

    repo = snapshot_download("puar-playground/btc-chord")
    if repo not in sys.path:
        sys.path.insert(0, repo)
    from btc_src.btc_model import BTC_model
    from btc_src import features

    model = BTC_model(config=dict(BTC_CFG, num_chords=170 if large_voca else 25))
    ckpt_file = "btc_model_large_voca.pt" if large_voca else "btc_model.pt"
    allowed = [(ma.scalar, "numpy.core.multiarray.scalar"), np.dtype, type(np.dtype("float64"))]
    with torch.serialization.safe_globals(allowed):
        ckpt = torch.load(f"{repo}/{ckpt_file}", map_location="cpu", weights_only=True)
    model.load_state_dict(ckpt["model"])
    model.eval()
    idx_to_chord = features.idx2voca_chord() if large_voca else features.idx2chord
    return model, float(ckpt["mean"]), float(ckpt["std"]), idx_to_chord, features


def _btc(path, large_voca):
    import torch

    key = f"btc_{large_voca}"
    if key not in _cache:
        _cache[key] = _load_btc(large_voca)
    model, mean, std, idx_to_chord, features = _cache[key]

    feat = features.audio_to_features(path).T              # frames x 144 log-CQT bins
    feat = (feat - mean) / std
    n = BTC_CFG["timestep"]                                # 108 frames = 10 s window
    n_frames = feat.shape[0]
    feat = np.pad(feat, ((0, (-n_frames) % n), (0, 0)))
    x = torch.tensor(feat, dtype=torch.float32).view(-1, n, feat.shape[1])
    with torch.no_grad():
        hidden, _ = model.self_attn_layers(x)
        probs = torch.softmax(model.output_layer.output_projection(hidden), -1)
    probs = probs.reshape(-1, probs.shape[-1])[:n_frames]
    conf, idx = probs.max(-1)
    labels = [idx_to_chord[int(i)] for i in idx]
    return _frames_to_segments(labels, conf.numpy(), n / 10.0)


def btc_majmin(path):
    return _btc(path, large_voca=False)


def btc_large_vocab(path):
    return _btc(path, large_voca=True)


MODELS = {
    "template_baseline": template_baseline,
    "madmom_cnn_crf": madmom_cnn_crf,
    "madmom_deepchroma": madmom_deepchroma,
    "btc_majmin": btc_majmin,
    "btc_large_vocab": btc_large_vocab,
}
