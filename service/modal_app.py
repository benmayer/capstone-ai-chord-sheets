"""The pipeline as a cloud service on Modal: n8n (or the MVP) POSTs a song, gets chords + lyrics + the draft sheet back.

    POST https://<workspace>--chord-sheets-pipeline-pipeline-analyse.eu-west.modal.run   JSON {"audio_url", "title", "artist"}
    POST https://<workspace>--chord-sheets-pipeline-pipeline-upload.eu-west.modal.run    multipart: file, title, artist
    GET  https://<workspace>--chord-sheets-pipeline-demo.eu-west.modal.run                the demo page (service/demo_app.py)
    headers: Authorization: Bearer <proxy token id>.<proxy token secret>
    returns: the same JSON as pipeline/transcribe.py, a "sheet" block (pipeline/sheet.py: ChordPro, text,
             section labels, guardrail) and a "service" block (GPU, region, seconds)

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
        "fastapi[standard]==0.165.0", "openai==3.59.0",
    )
    .run_function(download_weights)
    # Beat + bar tracking for the demo's chord grid. madmom isn't on PyPI for Python 3.12: build from git
    # (same commit as requirements.lock.txt). After the weights, so this layer doesn't re-download them.
    .apt_install("git", "build-essential")   # madmom compiles C extensions
    .pip_install("cython==3.3.2", "mido==1.3.3")
    .run_commands("CC=gcc LDSHARED=\"gcc -pthread -shared\" pip install --no-build-isolation git+https://github.com/CPJKU/madmom@27f032e8947204902c675e5e341a3faf5dc86dae")
    # Our code last, so a code change doesn't rebuild the layers above.
    .add_local_dir(ROOT / "pipeline", "/root/app/pipeline", ignore=["__pycache__"])
    .add_local_file(ROOT / "evaluation/chord_models.py", "/root/app/evaluation/chord_models.py")
)

# The demo page runs on a small CPU image: it starts in a second or two and costs next to nothing while
# idle. Example audio (service/demo/examples/*.mp3, CC licences, see examples.json) is not in git
# (*.mp3 is ignored): copy it there before deploying, or the example plays without sound. The mixer also
# needs <id>.vocals.mp3 and <id>.music.mp3 there (pipeline/transcribe.py stems_mp3 makes them from the
# Demucs output); without them the example opens with the mixer switched off.
web_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi[standard]==0.165.0", "mutagen==1.48.1")
    .add_local_file(ROOT / "service/demo_app.py", "/root/demo_app.py")
    .add_local_dir(ROOT / "service/demo", "/root/demo")
)
JOBS_DICT = "chord-sheets-demo-jobs"   # job progress + results, shared by the page's API and the GPU

# Only the LangSmith settings and the OpenAI key (section labels) travel to the cloud, read from .env at deploy time.
# Sent under the older LANGCHAIN_* names: the SDK copies every LANGSMITH_* variable into each run's metadata
# (clutter), but skips these. Same settings, same behaviour.
LEGACY_NAMES = {"LANGSMITH_API_KEY": "LANGCHAIN_API_KEY", "LANGSMITH_TRACING": "LANGCHAIN_TRACING_V2",
                "LANGSMITH_PROJECT": "LANGCHAIN_PROJECT", "LANGSMITH_ENDPOINT": "LANGCHAIN_ENDPOINT"}


def _demo_env():
    try:
        from dotenv import dotenv_values
        env = dotenv_values(ROOT / ".env")
    except ImportError:
        env = os.environ
    return {k: v for k, v in env.items() if k in ("DEMO_KEY", "DEMO_ORIGINS") and v}


def _secrets_env():
    try:
        from dotenv import dotenv_values
        env = dotenv_values(ROOT / ".env")
    except ImportError:
        env = os.environ
    return {LEGACY_NAMES.get(k, k): v for k, v in env.items()
            if (k.startswith("LANGSMITH_") or k == "OPENAI_API_KEY") and v}


app = modal.App("chord-sheets-pipeline", image=image)


@app.cls(gpu=GPU, cpu=4.0, region=REGION, routing_region=ROUTING_REGION, timeout=15 * 60, scaledown_window=30 * 60,
         secrets=[modal.Secret.from_dict(_secrets_env())])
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
        self.jobs = modal.Dict.from_name(JOBS_DICT, create_if_missing=True)
        self.jobs["_gpu_last"] = time.time()

    def _process(self, data, suffix, title, artist, source, t0, n8n=None, progress=None, keep_audio=True, bars=False,
                 stems=None):
        """Shared by both endpoints: save the audio, run the pipeline, add where/how fast it ran.
        stems: a dict to fill with the vocal and music tracks as MP3 bytes (the demo page's mixer)."""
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
        # n8n tells us which of its executions asked: searchable in LangSmith, and the link back to n8n.
        n8n = {k: v for k, v in (n8n or {}).items() if v}
        with tracing_context(tags=["modal", GPU, source] + (["n8n"] if n8n else []),
                             metadata={"host": "modal", "gpu": GPU, "cold_start": cold, "input": source,
                                       "compute_region": REGION or "not pinned", "routing_region": ROUTING_REGION, **n8n}):
            try:
                result = self.t.run(str(audio), title, artist, draft=True, progress=progress, bars=bars)
            finally:
                if stems is not None:   # before the clean-up below deletes them; a failure only drops the mixer
                    try:
                        stems.update(self.t.stems_mp3(str(audio)))
                    except Exception:
                        pass
                if not keep_audio:   # demo uploads: delete the song and its separated vocals right after the run
                    import shutil
                    audio.unlink(missing_ok=True)
                    shutil.rmtree(self.t.SEPARATED / "htdemucs" / audio.stem, ignore_errors=True)
        self.jobs["_gpu_last"] = time.time()
        result["service"] = {"host": "Modal", "gpu": GPU, "region": REGION or f"not pinned (routed via {ROUTING_REGION})", "cold_start": cold, "input": source,
                             "download_s": round(received_s, 1), "total_s": round(time.perf_counter() - t0, 1)}
        return result

    @modal.method()
    def warm(self):
        """Demo page's "wake up" button: starting this container loads the models; nothing else to do."""
        self.jobs["_gpu_last"] = time.time()
        return {"cold_start": self.cold_start}

    @modal.method()
    def process_job(self, job_id, data, suffix, title, artist):
        """A song from the demo page: progress per stage goes into the shared Dict, which the page polls."""
        job = {**(self.jobs.get(job_id) or {}), "state": "running", "started": time.time(), "cold_start": self.cold_start}
        stages = {}

        def progress(stage, state, seconds):
            stages[stage] = {"state": state, "seconds": seconds, "at": time.time()}
            self.jobs[job_id] = {**job, "stages": stages}

        self.jobs[job_id] = {**job, "stages": stages}
        stems = {}
        try:
            result = self._process(data, suffix, title, artist, "demo", time.perf_counter(), progress=progress,
                                   keep_audio=False, bars=True, stems=stems)
            # Each stem under its own key, so polling the job never carries megabytes; the page fetches each
            # once and the API deletes it then (or after an hour if the page never asks).
            for name, mp3 in stems.items():
                self.jobs[f"{job_id}:{name}"] = {"at": time.time(), "mp3": mp3}
            result["stems"] = sorted(stems)
            # Plain JSON types only: the result holds numpy numbers (beat tracking), and the page's small CPU
            # container has no numpy to unpickle them from the Dict.
            import json
            result = json.loads(json.dumps(result, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
            self.jobs[job_id] = {**job, "state": "done", "stages": stages, "finished": time.time(), "result": result}
        except Exception as e:   # the page shows the error instead of waiting forever
            self.jobs[job_id] = {**job, "state": "error", "stages": stages, "error": f"{type(e).__name__}: {e}"[:300]}
        self.jobs["_gpu_last"] = time.time()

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
        return self._process(data, Path(url.split("?")[0]).suffix, item.get("title", ""), item.get("artist", ""), "url", t0,
                             {"n8n_execution_id": str(item.get("n8n_execution_id", "")), "n8n_url": str(item.get("n8n_url", ""))})

    @modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
    def upload(self, file: UploadFile = File(...), title: str = Form(""), artist: str = Form(""),
               n8n_execution_id: str = Form(""), n8n_url: str = Form("")):
        """Multipart form: the audio file itself (n8n form upload), plus title and artist."""
        t0 = time.perf_counter()
        data = file.file.read(MAX_AUDIO_MB * 2**20 + 1)
        return self._process(data, Path(file.filename or "").suffix, title, artist, "upload", t0,
                             {"n8n_execution_id": n8n_execution_id, "n8n_url": n8n_url})


@app.function(image=web_image, routing_region=ROUTING_REGION, scaledown_window=300,
              secrets=[modal.Secret.from_dict(_demo_env())])
@modal.concurrent(max_inputs=50)
@modal.asgi_app(label="chord-sheets-demo")
def demo():
    """The demo page + API (service/demo_app.py). Public URL behind a login: the password is DEMO_KEY."""
    import sys
    sys.path.insert(0, "/root")
    from demo_app import create_app
    return create_app(jobs=modal.Dict.from_name(JOBS_DICT, create_if_missing=True), pipeline=Pipeline)
