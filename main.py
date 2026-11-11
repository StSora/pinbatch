"""Pinbatch: elige fotos/vídeos de tus carpetas y súbelos en lote a un tablero de Pinterest."""
import base64
import io
import json
import mimetypes
import os
import secrets
import threading
import time
import uuid
from hashlib import sha1
from pathlib import Path
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel

try:  # fotos HEIC del iPhone
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

ROOT = Path(os.getenv("PHOTOS_ROOT", str(BASE_DIR / "fotos"))).expanduser().resolve()
ENV = os.getenv("PINTEREST_ENV", "production").lower()
API = os.getenv(
    "PINTEREST_API_BASE",
    "https://api-sandbox.pinterest.com/v5" if ENV == "sandbox" else "https://api.pinterest.com/v5",
)
OAUTH_TOKEN_URL = "https://api.pinterest.com/v5/oauth/token"
APP_ID = os.getenv("PINTEREST_APP_ID", "")
APP_SECRET = os.getenv("PINTEREST_APP_SECRET", "")
REDIRECT_URI = os.getenv("PINTEREST_REDIRECT_URI", "http://localhost:8000/auth/callback")
SCOPES = "boards:read,boards:write,pins:read,pins:write,user_accounts:read"

DATA = BASE_DIR / "data"
THUMBS = DATA / "thumbs"
THUMBS.mkdir(parents=True, exist_ok=True)
TOKEN_FILE = DATA / "token.json"
LOG_FILE = DATA / "subidos.json"

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff"}
VIDEO_EXT = {".mp4", ".mov", ".m4v"}
MAX_SIDE = 2400  # px; las fotos se reescalan y se envían como JPEG

app = FastAPI(title="Pinbatch")
_lock = threading.Lock()
_states: set[str] = set()
JOBS: dict[str, dict] = {}


# ---------- utilidades ----------

def kind_of(p: Path) -> str | None:
    ext = p.suffix.lower()
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else None


def safe_path(rel: str) -> Path:
    p = (ROOT / rel).resolve()
    if p != ROOT and ROOT not in p.parents:
        raise HTTPException(400, "Ruta fuera de la carpeta raíz")
    if not p.exists():
        raise HTTPException(404, "No existe")
    return p


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def media_in(d: Path) -> list[Path]:
    return sorted(
        (f for f in d.iterdir() if f.is_file() and not f.name.startswith(".") and kind_of(f)),
        key=lambda f: f.name.lower(),
    )


def read_log() -> dict:
    return json.loads(LOG_FILE.read_text()) if LOG_FILE.exists() else {}


def write_log_entry(path: str, entry: dict) -> None:
    with _lock:
        log = read_log()
        log[path] = entry
        LOG_FILE.write_text(json.dumps(log, indent=2, ensure_ascii=False))


def api_error(r: httpx.Response) -> str:
    try:
        body = r.json()
        return body.get("message") or json.dumps(body)
    except Exception:
        return f"HTTP {r.status_code}: {r.text[:200]}"


# ---------- token / OAuth ----------

def save_token(t: dict) -> None:
    t["expires_at"] = time.time() + int(t.get("expires_in", 0))
    TOKEN_FILE.write_text(json.dumps(t, indent=2))


def get_token() -> str | None:
    if ENV == "sandbox" and os.getenv("PINTEREST_SANDBOX_TOKEN"):
        return os.getenv("PINTEREST_SANDBOX_TOKEN")
    if os.getenv("PINTEREST_ACCESS_TOKEN"):
        return os.getenv("PINTEREST_ACCESS_TOKEN")
    if not TOKEN_FILE.exists():
        return None
    t = json.loads(TOKEN_FILE.read_text())
    if t.get("expires_at", 0) < time.time() + 120 and t.get("refresh_token"):
        r = httpx.post(
            OAUTH_TOKEN_URL,
            auth=(APP_ID, APP_SECRET),
            data={"grant_type": "refresh_token", "refresh_token": t["refresh_token"]},
        )
        if r.status_code != 200:
            return None
        new = r.json()
        new.setdefault("refresh_token", t["refresh_token"])
        save_token(new)
        t = new
    return t.get("access_token")


def client() -> httpx.Client:
    token = get_token()
    if not token:
        raise HTTPException(401, "Conecta tu cuenta de Pinterest primero")
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {token}"}, timeout=120)


@app.get("/auth/login")
def auth_login():
    if not APP_ID or not APP_SECRET:
        raise HTTPException(500, "Falta PINTEREST_APP_ID / PINTEREST_APP_SECRET en .env")
    state = secrets.token_urlsafe(16)
    _states.add(state)
    q = urlencode({
        "client_id": APP_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPES,
        "state": state,
    })
    return RedirectResponse(f"https://www.pinterest.com/oauth/?{q}")


@app.get("/auth/callback")
def auth_callback(code: str = "", state: str = "", error: str = ""):
    if error or state not in _states:
        raise HTTPException(400, f"Autorización fallida {error}".strip())
    _states.discard(state)
    r = httpx.post(
        OAUTH_TOKEN_URL,
        auth=(APP_ID, APP_SECRET),
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI},
    )
    if r.status_code != 200:
        raise HTTPException(400, api_error(r))
    save_token(r.json())
    return RedirectResponse("/")


@app.post("/auth/logout")
def auth_logout():
    TOKEN_FILE.unlink(missing_ok=True)
    return {"ok": True}


# ---------- estado, carpetas y archivos ----------

@app.get("/api/status")
def status():
    user = None
    token = get_token()
    if token:
        try:
            r = httpx.get(f"{API}/user_account", headers={"Authorization": f"Bearer {token}"}, timeout=15)
            if r.status_code == 200:
                user = r.json().get("username")
        except httpx.HTTPError:
            pass
    return {
        "env": ENV,
        "root": str(ROOT),
        "root_exists": ROOT.exists(),
        "connected": bool(token),
        "user": user,
        "oauth_configured": bool(APP_ID and APP_SECRET),
    }


@app.get("/api/folders")
def folders():
    if not ROOT.exists():
        raise HTTPException(404, f"No encuentro la carpeta {ROOT}")
    log = read_log()
    dirs = [ROOT] + sorted(
        (d for d in ROOT.rglob("*") if d.is_dir() and not any(x.startswith(".") for x in d.relative_to(ROOT).parts)),
        key=lambda d: d.as_posix().lower(),
    )
    out = []
    for d in dirs:
        files = media_in(d)
        if files:
            paths = [rel(f) for f in files]
            out.append({
                "path": "" if d == ROOT else rel(d),
                "name": d.name,
                "count": len(files),
                "uploaded": sum(1 for p in paths if p in log),
            })
    return out


@app.get("/api/files")
def files(folder: str = ""):
    d = safe_path(folder)
    log = read_log()
    return [
        {"path": rel(f), "name": f.name, "kind": kind_of(f), "uploaded": rel(f) in log}
        for f in media_in(d)
    ]


@app.get("/api/media")
def media(path: str):
    return FileResponse(safe_path(path))


@app.get("/api/thumb")
def thumb(path: str):
    p = safe_path(path)
    if kind_of(p) != "image":
        return FileResponse(p)
    key = sha1(f"{p}{p.stat().st_mtime}".encode()).hexdigest()
    out = THUMBS / f"{key}.jpg"
    if not out.exists():
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((480, 480))
            im.save(out, "JPEG", quality=82)
    return FileResponse(out, headers={"Cache-Control": "max-age=86400"})


# ---------- tableros ----------

@app.get("/api/boards")
def boards():
    out, bookmark = [], None
    with client() as c:
        while True:
            params = {"page_size": 100}
            if bookmark:
                params["bookmark"] = bookmark
            r = c.get("/boards", params=params)
            if r.status_code != 200:
                raise HTTPException(r.status_code, api_error(r))
            body = r.json()
            out += [{"id": b["id"], "name": b["name"], "privacy": b.get("privacy")} for b in body.get("items", [])]
            bookmark = body.get("bookmark")
            if not bookmark:
                break
    return sorted(out, key=lambda b: b["name"].lower())


class NewBoard(BaseModel):
    name: str
    privacy: str = "PUBLIC"


@app.post("/api/boards")
def create_board(b: NewBoard):
    with client() as c:
        r = c.post("/boards", json={"name": b.name.strip(), "privacy": b.privacy})
        if r.status_code not in (200, 201):
            raise HTTPException(r.status_code, api_error(r))
        d = r.json()
        return {"id": d["id"], "name": d["name"], "privacy": d.get("privacy")}


# ---------- subida ----------

class UploadReq(BaseModel):
    board_id: str
    title: str
    description: str = ""
    link: str = ""
    files: list[str]


def image_source(p: Path) -> dict:
    with Image.open(p) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
    return {
        "source_type": "image_base64",
        "content_type": "image/jpeg",
        "data": base64.b64encode(buf.getvalue()).decode(),
    }


def video_source(c: httpx.Client, p: Path, item: dict) -> dict:
    if ENV == "sandbox":
        raise RuntimeError("El Sandbox de Pinterest no admite pines de vídeo")
    r = c.post("/media", json={"media_type": "video"})
    if r.status_code not in (200, 201):
        raise RuntimeError(api_error(r))
    m = r.json()
    item["status"] = "subiendo vídeo"
    mime = mimetypes.guess_type(p.name)[0] or "video/mp4"
    with p.open("rb") as fh:  # va a S3: sin la cabecera de Pinterest
        up = httpx.post(m["upload_url"], data=m["upload_parameters"], files={"file": (p.name, fh, mime)}, timeout=900)
    if up.status_code >= 300:
        raise RuntimeError(f"Fallo al subir el vídeo ({up.status_code})")
    item["status"] = "procesando vídeo"
    for _ in range(180):  # hasta ~15 min
        s = c.get(f"/media/{m['media_id']}")
        st = s.json().get("status") if s.status_code == 200 else None
        if st == "succeeded":
            break
        if st == "failed":
            raise RuntimeError("Pinterest no pudo procesar el vídeo")
        time.sleep(5)
    else:
        raise RuntimeError("El procesado del vídeo tardó demasiado")
    return {"source_type": "video_id", "media_id": m["media_id"], "cover_image_key_frame_time": 1}


def run_job(job: dict, req: UploadReq) -> None:
    try:
        c = client()
    except HTTPException as e:
        for it in job["items"]:
            it.update(status="error", error=e.detail)
        job["done"] = True
        return
    with c:
        for it in job["items"]:
            p = ROOT / it["path"]
            it["status"] = "preparando"
            try:
                source = image_source(p) if kind_of(p) == "image" else video_source(c, p, it)
                it["status"] = "creando pin"
                body = {
                    "board_id": req.board_id,
                    "title": req.title.strip()[:100],
                    "media_source": source,
                }
                if req.description.strip():
                    body["description"] = req.description.strip()[:500]
                if req.link.strip():
                    body["link"] = req.link.strip()
                r = c.post("/pins", json=body)
                if r.status_code not in (200, 201):
                    raise RuntimeError(api_error(r))
                pin_id = r.json()["id"]
                it.update(status="ok", pin_id=pin_id)
                write_log_entry(it["path"], {
                    "pin_id": pin_id, "board_id": req.board_id, "title": req.title,
                    "env": ENV, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                })
            except Exception as e:  # sigue con el resto aunque uno falle
                it.update(status="error", error=str(e))
            time.sleep(1)  # margen con los límites de la API
    job["done"] = True


@app.post("/api/upload")
def upload(req: UploadReq, bg: BackgroundTasks):
    if not req.files:
        raise HTTPException(400, "No hay archivos seleccionados")
    if not req.title.strip():
        raise HTTPException(400, "El título no puede estar vacío")
    for f in req.files:
        safe_path(f)
    job = {
        "id": uuid.uuid4().hex[:10],
        "done": False,
        "items": [{"path": f, "status": "en cola", "error": None, "pin_id": None} for f in req.files],
    }
    JOBS[job["id"]] = job
    bg.add_task(run_job, job, req)
    return job


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Trabajo no encontrado")
    return JOBS[job_id]


app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
