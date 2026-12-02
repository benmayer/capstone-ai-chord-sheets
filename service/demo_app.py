"""The demo page and its small API: upload a song, watch the stages, play along with the draft sheet.

Runs inside the Modal app (see modal_app.py: a cheap CPU container serves this; the GPU only starts when
a song is uploaded). Can also run locally to work on the page with the examples (no GPU, no key):

    .venv/bin/uvicorn --factory service.demo_app:create_app --port 8766

Endpoints: GET / (the page) · GET /api/config · GET /api/examples/{id} · GET /examples/{id}.mp3
           GET /api/status (is the GPU warm?) · POST /api/warm · POST /api/jobs (upload) · GET /api/jobs/{id}
Upload and warm-up need the demo passcode (DEMO_KEY), so strangers can't spend GPU time.
"""

import hmac
import json
import os
import threading
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

DEMO = Path(__file__).resolve().parent / "demo"
JOBS_DICT = "chord-sheets-demo-jobs"
MAX_AUDIO_MB = 50
AUDIO_TYPES = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
JOBS_PER_DAY = 40            # spending cap: at ~€0.005 a song this is at most ~€0.20 a day
GPU_IDLE_S = 120             # keep in step with Pipeline's scaledown_window


def create_app(jobs=None, pipeline=None):
    """jobs: a dict-like store shared with the GPU (modal.Dict in the cloud); pipeline: the Modal class."""
    app = FastAPI(title="Chord sheet demo", docs_url=None, redoc_url=None)
    origins = [o for o in os.environ.get("DEMO_ORIGINS", "").split(",") if o]   # e.g. the page on your own domain
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["x-demo-key"])
    examples = json.loads((DEMO / "examples/examples.json").read_text())

    def check_key(key):
        expected = os.environ.get("DEMO_KEY", "")
        if not expected or not hmac.compare_digest(key or "", expected):
            raise HTTPException(401, "wrong or missing passcode")

    def in_background(call, job_id=None):
        """Start a GPU call without waiting for it. The pipeline is routed via eu-west, and Modal only allows
        .remote() (not .spawn()) on regionally routed functions, so the call waits in a thread of this container
        (kept alive by the page polling the job). If the call itself fails, the job says so."""
        def run():
            try:
                call()
            except Exception as e:
                if job_id:
                    jobs[job_id] = {**(jobs.get(job_id) or {}), "state": "error", "error": f"{type(e).__name__}: {e}"[:300]}
        threading.Thread(target=run, daemon=True).start()

    def need_gpu():
        if jobs is None or pipeline is None:
            raise HTTPException(503, "uploads only work in the deployed app (this is a local preview)")

    @app.get("/", response_class=HTMLResponse)
    def page():   # never cached: a reload always gets the current page
        return HTMLResponse((DEMO / "index.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/api/config")
    def config():
        return {"examples": examples, "uploads": jobs is not None, "jobs_per_day": JOBS_PER_DAY,
                "max_audio_mb": MAX_AUDIO_MB, "page_version": int((DEMO / "index.html").stat().st_mtime)}

    @app.get("/api/examples/{eid}")
    def example(eid: str):
        if eid not in {e["id"] for e in examples}:
            raise HTTPException(404)
        return json.loads((DEMO / "examples" / f"{eid}.json").read_text())

    @app.get("/examples/{eid}.mp3")
    def example_audio(eid: str):
        f = DEMO / "examples" / f"{eid}.mp3"
        if eid not in {e["id"] for e in examples} or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="audio/mpeg")

    @app.get("/api/status")
    def status():
        if jobs is None:
            return {"gpu": "local preview"}
        idle = time.time() - (jobs.get("_gpu_last") or 0)
        return {"gpu": "warm" if idle < GPU_IDLE_S else "asleep", "idle_s": round(idle)}

    @app.post("/api/warm")
    def warm(x_demo_key: str = Header("")):
        check_key(x_demo_key)
        need_gpu()
        in_background(lambda: pipeline().warm.remote())
        return {"ok": True}

    @app.post("/api/jobs")
    def submit(file: UploadFile = File(...), title: str = Form(""), artist: str = Form(""),
               x_demo_key: str = Header("")):
        check_key(x_demo_key)
        need_gpu()
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in AUDIO_TYPES:
            raise HTTPException(415, f"audio type must be one of {', '.join(AUDIO_TYPES)}")
        data = file.file.read(MAX_AUDIO_MB * 2**20 + 1)
        if len(data) > MAX_AUDIO_MB * 2**20:
            raise HTTPException(413, f"audio larger than {MAX_AUDIO_MB} MB")
        count_key = f"_count_{date.today().isoformat()}"
        if (jobs.get(count_key) or 0) >= JOBS_PER_DAY:
            raise HTTPException(429, f"daily limit of {JOBS_PER_DAY} songs reached")
        jobs[count_key] = (jobs.get(count_key) or 0) + 1
        job_id = uuid.uuid4().hex
        jobs[job_id] = {"state": "queued", "created": time.time(), "stages": {}}
        in_background(lambda: pipeline().process_job.remote(job_id, data, suffix, title[:120], artist[:120]), job_id)
        return {"job_id": job_id}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        need_gpu()
        j = jobs.get(job_id) if len(job_id) == 32 else None
        if not j:
            raise HTTPException(404, "unknown job")
        if j.get("state") in ("done", "error"):   # delivered once, then deleted: no lyrics or results kept
            jobs.pop(job_id, None)
        return {**j, "now": time.time()}

    return app
