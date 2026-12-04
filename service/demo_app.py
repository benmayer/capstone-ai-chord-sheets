"""The demo page and its small API: upload a song, watch the stages, play along with the draft sheet.

Runs inside the Modal app (see modal_app.py: a cheap CPU container serves this; the GPU only starts when
a song is uploaded). Can also run locally to work on the page with the examples (no GPU, no key):

    .venv/bin/uvicorn --factory service.demo_app:create_app --port 8766

Endpoints: GET / (the page, shows the login first) · GET /logo.png · GET /api/session · POST /api/login · POST /api/logout
           GET /api/config · GET /api/examples/{id} · GET /examples/{id}.mp3 (+ {id}.vocals.mp3, {id}.music.mp3)
           GET /api/status (is the GPU warm?) · POST /api/warm · POST /api/jobs (upload) · GET /api/jobs/{id}
           GET /api/jobs/{id}/stems/{vocals|music} (the mixer's tracks: delivered once, then deleted)
Login gate: when DEMO_KEY is set, everything except the page, the logo and the login needs the password. The login
sets a session cookie (an HMAC of the key, so changing DEMO_KEY logs everyone out); scripts can send x-demo-key instead.
"""

import hashlib
import hmac
import io
import json
import os
import threading
import time
import uuid
from datetime import date
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

DEMO = Path(__file__).resolve().parent / "demo"
JOBS_DICT = "chord-sheets-demo-jobs"
MAX_AUDIO_MB = 50
AUDIO_TYPES = (".mp3", ".wav", ".m4a", ".flac", ".ogg")
JOBS_PER_DAY = 40            # spending cap: at ~€0.005 a song this is at most ~€0.20 a day
GPU_IDLE_S = 30 * 60             # keep in step with Pipeline's scaledown_window
SESSION_COOKIE = "chords_session"
SESSION_DAYS = 30
STEMS = ("vocals", "music")  # Demucs tracks for the player's mixer
STEM_TTL_S = 3600            # an upload's stems the page never fetched are deleted after this


def riff_info(data):
    """WAV files keep tags in a RIFF LIST/INFO chunk (INAM = title, IART = artist), which mutagen doesn't read."""
    out, i = {}, 12
    while i + 8 <= len(data):
        cid, size = data[i:i + 4], int.from_bytes(data[i + 4:i + 8], "little")
        if cid == b"LIST" and data[i + 8:i + 12] == b"INFO":
            j, end = i + 12, i + 8 + size
            while j + 8 <= end:
                sid, ssize = data[j:j + 4].decode("latin-1"), int.from_bytes(data[j + 4:j + 8], "little")
                out[sid] = data[j + 8:j + 8 + ssize].split(b"\0")[0].decode("utf-8", "replace").strip()
                j += 8 + ssize + (ssize & 1)
            break
        i += 8 + size + (size & 1)
    return out


def song_tags(data):
    """Title and artist from the file's own tags (ID3, MP4, FLAC, Ogg, RIFF INFO). The page reads the same tags
    before upload and asks for whatever is missing; this is the fallback for clients that send none."""
    title = artist = ""
    try:
        import mutagen
        f = mutagen.File(io.BytesIO(data), easy=True)
        tags = (f and f.tags) or {}

        def first(*keys):
            for k in keys:
                v = tags.get(k) if hasattr(tags, "get") else None
                v = getattr(v, "text", v)              # raw ID3 frames (WAV) hold their values in .text
                if isinstance(v, list):
                    v = v[0] if v else ""
                if v and str(v).strip():
                    return str(v).strip()
            return ""

        title, artist = first("title", "TIT2"), first("artist", "albumartist", "TPE1", "TPE2")
        if not title and data[:4] == b"RIFF":
            info = riff_info(data)
            title, artist = info.get("INAM", ""), artist or info.get("IART", "")
    except Exception:
        pass   # unreadable tags are not an error: the title and artist then have to be sent
    return title[:120], artist[:120]


def create_app(jobs=None, pipeline=None):
    """jobs: a dict-like store shared with the GPU (modal.Dict in the cloud); pipeline: the Modal class."""
    app = FastAPI(title="Chord sheet demo", docs_url=None, redoc_url=None)
    origins = [o for o in os.environ.get("DEMO_ORIGINS", "").split(",") if o]   # e.g. the page on your own domain
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["x-demo-key"])
    examples = json.loads((DEMO / "examples/examples.json").read_text())
    for e in examples:   # the mixer needs both tracks next to the song (gitignored: copied there before deploying)
        e["stems"] = all((DEMO / "examples" / f"{e['id']}.{s}.mp3").exists() for s in STEMS)

    def key():
        return os.environ.get("DEMO_KEY", "")

    def session_token():
        return hmac.new(key().encode(), b"chord-sheets-demo-session", hashlib.sha256).hexdigest()

    def logged_in(request: Request):
        if not key():
            return True   # local preview without a key: no gate
        cookie, header = request.cookies.get(SESSION_COOKIE, ""), request.headers.get("x-demo-key", "")
        return hmac.compare_digest(cookie, session_token()) or hmac.compare_digest(header, key())

    def require_login(request: Request):
        if not logged_in(request):
            raise HTTPException(401, "log in first")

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

    @app.get("/logo.png")
    def logo():
        return FileResponse(DEMO / "logo.png", media_type="image/png")

    @app.get("/api/session")
    def session(request: Request):
        return {"login_required": bool(key()), "logged_in": logged_in(request)}

    @app.post("/api/login")
    def login(request: Request, response: Response, password: str = Body("", embed=True)):
        if not key() or not hmac.compare_digest(password.strip(), key()):
            time.sleep(1)   # slows down guessing
            raise HTTPException(401, "wrong password")
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(SESSION_COOKIE, session_token(), max_age=SESSION_DAYS * 86400, httponly=True,
                            secure=https, samesite="lax")
        return {"ok": True}

    @app.post("/api/logout")
    def logout(response: Response):
        response.delete_cookie(SESSION_COOKIE)
        return {"ok": True}

    @app.get("/api/config")
    def config(request: Request):
        require_login(request)
        return {"examples": examples, "uploads": jobs is not None, "jobs_per_day": JOBS_PER_DAY,
                "max_audio_mb": MAX_AUDIO_MB, "page_version": int((DEMO / "index.html").stat().st_mtime)}

    @app.get("/api/examples/{eid}")
    def example(eid: str, request: Request):
        require_login(request)
        if eid not in {e["id"] for e in examples}:
            raise HTTPException(404)
        return json.loads((DEMO / "examples" / f"{eid}.json").read_text())

    @app.get("/examples/{name}.mp3")
    def example_audio(name: str, request: Request):   # "hila" or a stem: "hila.vocals", "hila.music"
        require_login(request)
        eid, _, stem = name.partition(".")
        f = DEMO / "examples" / f"{name}.mp3"
        if eid not in {e["id"] for e in examples} or (stem and stem not in STEMS) or not f.exists():
            raise HTTPException(404)
        return FileResponse(f, media_type="audio/mpeg")

    @app.get("/api/status")
    def status(request: Request):
        require_login(request)
        if jobs is None:
            return {"gpu": "local preview"}
        sweep_stems()   # every open page asks this every 15 s: unfetched tracks don't wait for the next upload
        idle = time.time() - (jobs.get("_gpu_last") or 0)
        return {"gpu": "warm" if idle < GPU_IDLE_S else "asleep", "idle_s": round(idle)}

    @app.post("/api/warm")
    def warm(request: Request):
        require_login(request)
        need_gpu()
        in_background(lambda: pipeline().warm.remote())
        return {"ok": True}

    @app.post("/api/jobs")
    def submit(request: Request, file: UploadFile = File(...), title: str = Form(""), artist: str = Form("")):
        require_login(request)
        need_gpu()
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in AUDIO_TYPES:
            raise HTTPException(415, f"audio type must be one of {', '.join(AUDIO_TYPES)}")
        data = file.file.read(MAX_AUDIO_MB * 2**20 + 1)
        if len(data) > MAX_AUDIO_MB * 2**20:
            raise HTTPException(413, f"audio larger than {MAX_AUDIO_MB} MB")
        title, artist = title.strip(), artist.strip()
        if not (title and artist):
            tag_title, tag_artist = song_tags(data)
            title, artist = title or tag_title, artist or tag_artist
        if not (title and artist):
            raise HTTPException(422, "title and artist are needed (not found in the file's tags)")
        sweep_stems()
        count_key = f"_count_{date.today().isoformat()}"
        if (jobs.get(count_key) or 0) >= JOBS_PER_DAY:
            raise HTTPException(429, f"daily limit of {JOBS_PER_DAY} songs reached")
        jobs[count_key] = (jobs.get(count_key) or 0) + 1
        job_id = uuid.uuid4().hex
        jobs[job_id] = {"state": "queued", "created": time.time(), "stages": {}}
        in_background(lambda: pipeline().process_job.remote(job_id, data, suffix, title[:120], artist[:120]), job_id)
        return {"job_id": job_id, "title": title[:120], "artist": artist[:120]}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, request: Request):
        require_login(request)
        need_gpu()
        j = jobs.get(job_id) if len(job_id) == 32 else None
        if not j:
            raise HTTPException(404, "unknown job")
        if j.get("state") in ("done", "error"):   # delivered once, then deleted: no lyrics or results kept
            jobs.pop(job_id, None)
        return {**j, "now": time.time()}

    def sweep_stems():
        """Delete stems older than STEM_TTL_S: the page closed before fetching them."""
        try:
            for k in [k for k in jobs.keys() if isinstance(k, str) and k.rsplit(":", 1)[-1] in STEMS]:
                v = jobs.get(k)
                if not v or time.time() - v.get("at", 0) > STEM_TTL_S:
                    jobs.pop(k, None)
        except Exception:
            pass   # housekeeping never blocks an upload

    @app.get("/api/jobs/{job_id}/stems/{stem}")
    def job_stem(job_id: str, stem: str, request: Request):
        require_login(request)
        need_gpu()
        v = jobs.pop(f"{job_id}:{stem}", None) if len(job_id) == 32 and stem in STEMS else None
        if not v:
            raise HTTPException(404, "no such track (already delivered, or expired)")
        return Response(v["mp3"], media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    return app
