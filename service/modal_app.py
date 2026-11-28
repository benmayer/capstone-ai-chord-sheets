"""The audio pipeline as a cloud service on Modal: n8n POSTs a song URL, gets chords + lyrics back.

    POST https://<workspace>--chord-sheets-pipeline-pipeline-analyse.eu-west.modal.run   JSON {"audio_url", "title", "artist"}
    POST https://<workspace>--chord-sheets-pipeline-pipeline-upload.eu-west.modal.run    multipart: file, title, artist
    headers: Authorization: Bearer <proxy token id>.<proxy token secret>
    returns: the same JSON as pipeline/transcribe.py, plus a "service" block (GPU, region, seconds)

Why Modal: serverless GPU billed per second and scaled to zero, so ~400 songs a month cost a few
euros and nothing is paid while idle. Requests enter in the EU (routing_region); compute is unpinned on the current plan (decision D2).

Deploy (reads the Modal token from .env):  service/modal.sh deploy service/modal_app.py
"""

import hashlib
import os
import time
from pathlib import Path

import modal
from fastapi import File, Form, UploadFile   # request types for the upload endpoint

ROOT = Path(__file__).resolve().parents[1]
GPU = "L4"
# GPU location. "eu" (×1.15 price) is what production needs, but region pinning does not schedule on
# this account's plan (requests queue forever; probe 2026-11-28), so the POC runs unpinned. See decision D2.
REGION = None
ROUTING_REGION = "eu-west"   # where requests enter (no extra cost)
MAX_AUDIO_MB = 50
AUDIO_TYPES = (".mp3", ".wav", ".m4a", ".flac", ".ogg")


def download_weights():
    """Bake all model weights into the image, so a cold start doesn't download 2 GB."""
    from demucs.pretrained import get_model
    from faster_whisper import download_model
    from huggingface_hub import snapshot_download

    get_model("htdemucs")
    download_model("medium")
    snapshot_download("puar-playground/btc-chord")


image = (
    # CUDA 12 + cuDNN 9 runtime: what CTranslate2 (faster-whisper) needs on GPU.
    modal.Image.from_registry("nvidia/cuda:12.9.1-cudnn-runtime-ubuntu24.04", add_python="3.12")
    .apt_install("ffmpeg")
    .pip_install("torch==2.13.0", index_url="https://download.pytorch.org/whl/cu129")
    .pip_install(
        "demucs==4.1.0", "faster-whisper==1.2.1", "ctranslate2==4.9.1", "librosa==1.0.1",
        "soundfile==0.14.0", "numpy==2.5.5", "scipy==1.18.1", "huggingface_hub==2.5.0",
        "einops==0.8.2", "langsmith==0.16.2", "python-dotenv==1.2.4", "requests==2.34.2",
        "fastapi[standard]==0.165.0",
    )
    .run_function(download_weights)
    # Our code last, so a code change doesn't rebuild the layers above.
    .add_local_dir(ROOT / "pipeline", "/root/app/pipeline", ignore=["__pycache__"])
    .add_local_file(ROOT / "evaluation/chord_models.py", "/root/app/evaluation/chord_models.py")
)

# Only the LangSmith settings travel to the cloud, read from .env at deploy time.
def _langsmith_env():
    try:
        from dotenv import dotenv_values
        env = dotenv_values(ROOT / ".env")
    except ImportError:
        env = os.environ
    return {k: v for k, v in env.items() if k.startswith("LANGSMITH_") and v}


app = modal.App("chord-sheets-pipeline", image=image)


@app.cls(gpu=GPU, region=REGION, routing_region=ROUTING_REGION, timeout=15 * 60, scaledown_window=120,
         secrets=[modal.Secret.from_dict(_langsmith_env())])
class Pipeline:
    @modal.enter()
    def load(self):
        """Once per container: load the models into memory, so each song only pays for inference."""
        import sys
        sys.path.insert(0, "/root/app/pipeline")
        import transcribe
        from chord_models import btc_large_vocab

        self.t = transcribe
        transcribe.whisper_model("medium")
        import numpy as np, soundfile as sf               # warm BTC on a short silent clip

        sf.write("/tmp/silence.wav", np.zeros(22050 * 12, dtype="float32"), 22050)
        btc_large_vocab("/tmp/silence.wav")
        self.cold_start = True

    def _process(self, data, suffix, title, artist, source, t0):
        """Shared by both endpoints: save the audio, run the pipeline, add where/how fast it ran."""
        from fastapi import HTTPException
        from langsmith import tracing_context

        if len(data) > MAX_AUDIO_MB * 2**20:
            raise HTTPException(413, f"audio larger than {MAX_AUDIO_MB} MB")
        if suffix.lower() not in AUDIO_TYPES:
            raise HTTPException(415, f"audio type must be one of {', '.join(AUDIO_TYPES)}")
        # Named by content hash: the same song twice reuses the vocal separation, two songs never collide.
        audio = Path("/tmp/audio") / (hashlib.sha256(data).hexdigest()[:16] + suffix.lower())
        audio.parent.mkdir(exist_ok=True)
        audio.write_bytes(data)
        received_s = time.perf_counter() - t0

        cold, self.cold_start = self.cold_start, False
        with tracing_context(tags=["modal", GPU, source], metadata={"host": "modal", "gpu": GPU, "region": REGION,
                                                                     "cold_start": cold, "input": source}):
            result = self.t.run(str(audio), title, artist)
        result["service"] = {"host": "Modal", "gpu": GPU, "region": REGION, "cold_start": cold, "input": source,
                             "download_s": round(received_s, 1), "total_s": round(time.perf_counter() - t0, 1)}
        return result

    @modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
    def analyse(self, item: dict):
        """JSON body {audio_url, title, artist}: the service fetches the audio (catalogue storage, CDN)."""
        import requests
        from fastapi import HTTPException

        url = str(item.get("audio_url", ""))
        if not url.startswith("https://"):
            raise HTTPException(400, "audio_url must be an https URL")
        t0 = time.perf_counter()
        r = requests.get(url, timeout=60, stream=True)
        r.raise_for_status()
        data = r.raw.read(MAX_AUDIO_MB * 2**20 + 1, decode_content=True)
        return self._process(data, Path(url.split("?")[0]).suffix, item.get("title", ""), item.get("artist", ""), "url", t0)

    @modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
    def upload(self, file: UploadFile = File(...), title: str = Form(""), artist: str = Form("")):
        """Multipart form: the audio file itself (n8n form upload), plus title and artist."""
        t0 = time.perf_counter()
        data = file.file.read(MAX_AUDIO_MB * 2**20 + 1)
        return self._process(data, Path(file.filename or "").suffix, title, artist, "upload", t0)
