"""Pinbatch (modo local): elige fotos/vídeos de tus carpetas, se rellenan solos título,
descripción y tablero, y se preparan en una carpeta lista para arrastrar a Pinterest."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from hashlib import sha1
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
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
OUT_ROOT = Path(os.getenv("OUTPUT_ROOT", str(BASE_DIR / "preparadas"))).expanduser().resolve()
DESC_TEMPLATE = os.getenv("DESCRIPTION_TEMPLATE", "{titulo} · Recuerdos del verano {año}")

DATA = BASE_DIR / "data"
THUMBS = DATA / "thumbs"
THUMBS.mkdir(parents=True, exist_ok=True)
LOG_FILE = DATA / "registro.json"      # archivo -> {estado, fecha, ...}
META_FILE = DATA / "carpetas.json"     # carpeta -> {titulo, descripcion, tablero}

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff"}
PINTEREST_OK = {".jpg", ".jpeg", ".png", ".webp", ".gif"}   # se copian tal cual
VIDEO_EXT = {".mp4", ".mov", ".m4v"}
MAX_SIDE = 2400

app = FastAPI(title="Pinbatch")
_lock = threading.Lock()


# ---------- utilidades ----------

def kind_of(p: Path) -> str | None:
    ext = p.suffix.lower()
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else None


def safe_path(rel_path: str) -> Path:
    p = (ROOT / rel_path).resolve()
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


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except json.JSONDecodeError:
        return {}


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def clean_name(s: str) -> str:
    s = re.sub(r'[\\/:*?"<>|]+', "-", s).strip(" .")
    return s or "Sin titulo"


def year_of(text: str) -> str:
    m = re.search(r"(19|20)\d{2}", text)
    return m.group(0) if m else time.strftime("%Y")


def suggest(folder: str) -> dict:
    """Autorrelleno a partir del nombre de la carpeta (p. ej. 'Lisboa 2026')."""
    name = Path(folder).name if folder else ROOT.name
    parent = Path(folder).parent.name if folder and "/" in folder else ""
    year = year_of(folder or name)
    title = name
    try:
        desc = DESC_TEMPLATE.format(titulo=title, año=year, carpeta=name, padre=parent or name)
    except (KeyError, IndexError):
        desc = DESC_TEMPLATE
    return {"title": title, "description": desc, "board": parent or f"Verano {year}"}


# ---------- carpetas y archivos ----------

@app.get("/api/status")
def status():
    return {"root": str(ROOT), "root_exists": ROOT.exists(), "output": str(OUT_ROOT)}


@app.get("/api/folders")
def folders():
    if not ROOT.exists():
        raise HTTPException(404, f"No encuentro la carpeta {ROOT}")
    log = load(LOG_FILE)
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
                "uploaded": sum(1 for p in paths if log.get(p, {}).get("estado") == "subido"),
                "prepared": sum(1 for p in paths if log.get(p, {}).get("estado") == "preparado"),
            })
    return out


@app.get("/api/files")
def files(folder: str = ""):
    d = safe_path(folder)
    log = load(LOG_FILE)
    return [
        {"path": rel(f), "name": f.name, "kind": kind_of(f), "state": log.get(rel(f), {}).get("estado")}
        for f in media_in(d)
    ]


@app.get("/api/meta")
def get_meta(folder: str = ""):
    saved = load(META_FILE).get(folder)
    return saved or suggest(folder)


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


# ---------- preparar ----------

class PrepareReq(BaseModel):
    folder: str
    title: str
    description: str = ""
    board: str = ""
    files: list[str]


def copy_for_pinterest(src: Path, dest_base: Path) -> Path:
    ext = src.suffix.lower()
    if kind_of(src) == "video" or ext in PINTEREST_OK:
        dest = dest_base.with_suffix(ext)
        shutil.copy2(src, dest)
        return dest
    dest = dest_base.with_suffix(".jpg")  # HEIC, TIFF, BMP -> JPEG
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.save(dest, "JPEG", quality=92)
    return dest


@app.post("/api/prepare")
def prepare(req: PrepareReq):
    title = req.title.strip()
    if not req.files:
        raise HTTPException(400, "Selecciona al menos una foto o vídeo")
    if not title:
        raise HTTPException(400, "Escribe un título")
    srcs = [safe_path(f) for f in req.files]

    out_dir = OUT_ROOT / clean_name(title)
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = len([f for f in out_dir.iterdir() if f.is_file() and kind_of(f)])
    written = []
    for i, src in enumerate(srcs, start=existing + 1):
        dest = copy_for_pinterest(src, out_dir / f"{clean_name(title)} {i:02d}")
        written.append(dest.name)

    (out_dir / "pin.txt").write_text(
        f"Título: {title}\nDescripción: {req.description.strip()}\nTablero: {req.board.strip()}\n",
        encoding="utf-8",
    )
    with _lock:
        meta = load(META_FILE)
        meta[req.folder] = {"title": title, "description": req.description, "board": req.board}
        save(META_FILE, meta)
        log = load(LOG_FILE)
        for f in req.files:
            log[f] = {"estado": "preparado", "titulo": title, "tablero": req.board,
                      "carpeta_lista": str(out_dir), "fecha": time.strftime("%Y-%m-%d %H:%M")}
        save(LOG_FILE, log)
    return {"dir": str(out_dir), "files": written}


class MarkReq(BaseModel):
    files: list[str]
    state: str  # "subido" o "" para quitar la marca


@app.post("/api/mark")
def mark(req: MarkReq):
    if req.state not in ("subido", ""):
        raise HTTPException(400, "Estado no válido")
    with _lock:
        log = load(LOG_FILE)
        for f in req.files:
            safe_path(f)
            if req.state:
                log.setdefault(f, {})["estado"] = req.state
                log[f]["fecha"] = time.strftime("%Y-%m-%d %H:%M")
            else:
                log.pop(f, None)
        save(LOG_FILE, log)
    return {"ok": True}


class OpenReq(BaseModel):
    dir: str


@app.post("/api/open")
def open_folder(req: OpenReq):
    d = Path(req.dir).resolve()
    if d != OUT_ROOT and OUT_ROOT not in d.parents:
        raise HTTPException(400, "Solo se pueden abrir carpetas preparadas")
    if not d.exists():
        raise HTTPException(404, "La carpeta ya no existe")
    cmd = {"darwin": ["open"], "win32": ["explorer"]}.get(sys.platform, ["xdg-open"])
    try:
        subprocess.Popen(cmd + [str(d)])
    except OSError:
        raise HTTPException(500, f"No pude abrir la carpeta. Está en {d}")
    return {"ok": True}


app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
