"""Web de audiolibros: sube EPUB/PDF/TXT, elige motor y voz, cola de un libro a la vez, descarga m4b/mp3.

Escucha solo en 127.0.0.1:8610; se publica con Tailscale Serve.
Identidad: cabecera Tailscale-User-Login de Serve o, si no llega (equipo compartido), `tailscale whois` de la IP en X-Forwarded-For.
Sin identidad -> 403. Sin X-Forwarded-For (proceso local del servidor) -> administrador local.
ADMIN_LOGINS (coma) ve todos los libros; los demás, solo los suyos.
"""
from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.request
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

ROOT = Path(__file__).resolve().parent
MVP = ROOT.parent
CLI = MVP / ".venv" / "bin" / "audiobook-mvp"
DATA = MVP / "data" / "web"
DATA.mkdir(parents=True, exist_ok=True)
GPU_LOCK = Path(os.environ.get("GPU_LOCK", "/tmp/gpu.lock"))
MAX_UPLOAD = 50 * 1024 * 1024
MAX_BOOK_CHARS = 500_000           # los administradores (ADMIN_LOGINS) no tienen este límite, ni el de tamaño ni el de libros activos
MAX_UPLOAD_ADMIN = 500 * 1024 * 1024
MAX_ACTIVE_PER_USER = 3
KEEP_DAYS = 14

# Favoritas de Gustavo por idioma: (motor, nombre, velocidad, pesado). Pesado = espera a que Ollama no tenga modelo cargado.
LANG_ENGINES = {
    "es": [
        ("qwen3-design17", "Qwen3-TTS 1,7B · voz diseñada (narradora cálida)", "lento", True),
        ("qwen3-custom17", "Qwen3-TTS 1,7B · voz «serena»", "lento", True),
        ("kokoro", "Kokoro · voz «ef_dora»", "rápido", False),
        ("fish15", "Fish Speech 1.5", "medio", True),
        ("alltalk", "AllTalk XTTS · voz «female_01» (arranca su contenedor, +1 min)", "rápido", True),
    ],
    "en": [
        ("qwen3-custom06", "Qwen3-TTS 0,6B · voz «aiden»", "lento", True),
        ("kokoro", "Kokoro · voz «af_heart»", "rápido", False),
        ("styletts2", "StyleTTS2 (cadencia algo rara)", "rápido", True),
        ("voxcpm2", "VoxCPM2", "medio", True),
        ("supertonic", "Supertonic 3 · voz «F1» (sin GPU)", "rápido", False),
    ],
}
CHARS_PER_AUDIO_SECOND = 15.5           # medido: 922.000 caracteres ≈ 16 h
RTF = {"kokoro": 0.17, "supertonic": 0.2, "alltalk": 0.22, "styletts2": 0.16, "voxcpm2": 1.0, "fish15": 1.4,
       "qwen3-custom06": 1.9, "qwen3-custom17": 2.0, "qwen3-design17": 2.0}   # segundos de proceso por segundo de audio (medidos en la 3060)
HEAVY = {e: heavy for lst in LANG_ENGINES.values() for e, _, _, heavy in lst}

app = FastAPI(title="Audiolibros")
_db_lock = threading.Lock()
_db = sqlite3.connect(DATA / "jobs.db", check_same_thread=False)
_db.row_factory = sqlite3.Row
_db.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, owner TEXT, filename TEXT, title TEXT, engine TEXT, lang TEXT,
  voice TEXT, fmt TEXT, status TEXT, stage TEXT, done INTEGER DEFAULT 0, total INTEGER DEFAULT 0, error TEXT,
  created REAL, started REAL, finished REAL)""")
for col in ("chapters", "selected", "workdir"):
    try:
        _db.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT")
    except sqlite3.OperationalError:
        pass
_db.commit()


def q(sql: str, *a, one: bool = False):
    with _db_lock:
        cur = _db.execute(sql, a)
        _db.commit()
        rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


# ---------- identidad ----------
ADMINS = {x.strip().lower() for x in os.environ.get("ADMIN_LOGINS", "").split(",") if x.strip()}
_whois_cache: dict[str, tuple[float, str]] = {}


def _whois(ip: str) -> str:
    hit = _whois_cache.get(ip)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    try:
        d = json.loads(subprocess.run(["tailscale", "whois", "--json", ip], capture_output=True, text=True, timeout=5).stdout)
        login = (d.get("UserProfile") or {}).get("LoginName", "") if not (d.get("Node") or {}).get("Tags") else ""
    except Exception:
        login = ""
    _whois_cache[ip] = (time.time(), login.lower())
    return login.lower()


def who(request: Request) -> dict:
    if not ipaddress.ip_address(request.client.host).is_loopback:
        raise HTTPException(403, "Origen no permitido")
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not xff:
        return {"user": "local", "admin": True}                  # proceso del propio servidor
    login = (request.headers.get("tailscale-user-login") or "").strip().lower() or _whois(xff)
    if not login:
        raise HTTPException(403, "No se pudo identificar tu cuenta de Tailscale")
    return {"user": login, "admin": is_admin(login)}


def is_admin(user: str) -> bool:
    return user == "local" or user in ADMINS


def job_dict(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["files"] = []
    if r["status"] == "done":
        d["files"] = sorted(p.name for p in (job_dir(r["id"]) / "out").glob("*") if p.suffix in (".m4b", ".mp3"))
    d["percent"] = 100 if r["status"] == "done" else (min(99, int(100 * r["done"] / r["total"])) if r["total"] else 0)
    d["chapters"] = []
    for c in json.loads(r["chapters"] or "[]"):
        audio = c["chars"] / CHARS_PER_AUDIO_SECOND
        d["chapters"].append({**c, "audio_s": round(audio), "work_s": round(audio * RTF.get(r["engine"], 1.0))})
    d["selected"] = json.loads(r["selected"]) if r["selected"] else None
    d.pop("owner", None); d.pop("workdir", None)
    return d


def job_dir(jid: str) -> Path:
    return DATA / jid


def get_job(jid: str, me: dict) -> sqlite3.Row:
    r = q("SELECT * FROM jobs WHERE id=?", jid, one=True)
    if not r or not (me["admin"] or r["owner"] == me["user"]):
        raise HTTPException(404, "No existe")
    return r


# ---------- API ----------
@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/config")
def config(me: dict = Depends(who)):
    return {"user": me["user"], "engines": {l: [{"id": e, "name": n, "speed": sp} for e, n, sp, _ in lst] for l, lst in LANG_ENGINES.items()},
            "max_mb": MAX_UPLOAD // 2**20}


@app.get("/api/jobs")
def list_jobs(me: dict = Depends(who)):
    rows = q("SELECT * FROM jobs ORDER BY created DESC") if me["admin"] else q("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC", me["user"])
    return [{**job_dict(r), "owner": r["owner"] if me["admin"] else None} for r in rows]


@app.post("/api/jobs")
async def create_job(file: UploadFile = File(...), engine: str = Form(...), lang: str = Form(...),
                     fmt: str = Form("both"), me: dict = Depends(who)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".epub", ".pdf", ".txt"):
        raise HTTPException(400, "Solo EPUB, PDF o TXT")
    if lang not in LANG_ENGINES or engine not in [e for e, *_ in LANG_ENGINES[lang]] or fmt not in ("m4b", "mp3", "both"):
        raise HTTPException(400, "Idioma, motor o formato no válidos")
    active = q("SELECT COUNT(*) c FROM jobs WHERE owner=? AND status IN ('preparing','queued','running')", me["user"], one=True)["c"]
    if active >= MAX_ACTIVE_PER_USER and not me["admin"]:
        raise HTTPException(429, f"Ya tienes {active} libros en cola")
    jid = uuid.uuid4().hex[:12]
    d = job_dir(jid)
    d.mkdir(parents=True)
    path = d / ((re.sub(r"[^A-Za-z0-9_-]+", "_", Path(file.filename).stem)[:60].strip("_") or "libro") + ext)
    size = 0
    with path.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > (MAX_UPLOAD_ADMIN if me["admin"] else MAX_UPLOAD):
                f.close(); shutil.rmtree(d, ignore_errors=True)
                raise HTTPException(413, f"Máximo {(MAX_UPLOAD_ADMIN if me['admin'] else MAX_UPLOAD) // 2**20} MB")
            f.write(chunk)
    q("INSERT INTO jobs(id,owner,filename,title,engine,lang,voice,fmt,status,stage,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
      jid, me["user"], Path(file.filename).name[:120], Path(file.filename).stem[:120], engine, lang, "", fmt, "preparing", "Leyendo el libro y buscando capítulos", time.time())
    return job_dict(q("SELECT * FROM jobs WHERE id=?", jid, one=True))


@app.post("/api/jobs/{jid}/start")
async def start_job(jid: str, request: Request, me: dict = Depends(who)):
    r = get_job(jid, me)
    if r["status"] != "ready":
        raise HTTPException(409, "El libro no está esperando que elijas capítulos")
    body = await request.json()
    chosen = [c for c in body.get("chapters", []) if isinstance(c, str)]
    fmt = body.get("fmt", r["fmt"])
    chapters = {c["id"]: c for c in json.loads(r["chapters"])}
    if not chosen or any(c not in chapters for c in chosen) or fmt not in ("m4b", "mp3", "both"):
        raise HTTPException(400, "Elige al menos un capítulo de la lista")
    chars = sum(chapters[c]["chars"] for c in chosen)
    if chars > MAX_BOOK_CHARS and not me["admin"]:
        raise HTTPException(400, f"Los capítulos elegidos suman {chars:,} caracteres; máximo {MAX_BOOK_CHARS:,}. Elige menos capítulos.")
    order = [c for c in chapters if c in chosen]
    q("UPDATE jobs SET status='queued', stage='En cola', selected=?, fmt=?, total=?, done=0 WHERE id=?",
      json.dumps(order), fmt, sum(chapters[c]["segments"] for c in order), jid)
    return job_dict(q("SELECT * FROM jobs WHERE id=?", jid, one=True))


@app.get("/api/jobs/{jid}")
def one_job(jid: str, me: dict = Depends(who)):
    return job_dict(get_job(jid, me))


@app.delete("/api/jobs/{jid}")
def delete_job(jid: str, me: dict = Depends(who)):
    r = get_job(jid, me)
    if r["status"] in ("running", "preparing"):
        q("UPDATE jobs SET status='cancelled', stage='Cancelado' WHERE id=?", jid)   # el trabajador lo detiene y limpia
    else:
        q("DELETE FROM jobs WHERE id=?", jid)
        shutil.rmtree(job_dir(jid), ignore_errors=True)
    return {"ok": True}


@app.get("/api/jobs/{jid}/file/{name}")
def download(jid: str, name: str, me: dict = Depends(who)):
    r = get_job(jid, me)
    p = job_dir(r["id"]) / "out" / Path(name).name
    if r["status"] != "done" or p.suffix not in (".m4b", ".mp3") or not p.is_file():
        raise HTTPException(404, "No existe")
    return FileResponse(p, filename=p.name)


@app.get("/", response_class=HTMLResponse)
def index(me: dict = Depends(who)):
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")


# ---------- trabajador: un libro a la vez ----------
def ollama_busy() -> bool:
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    if not url:                      # sin Ollama en este equipo (instalación en Windows): la GPU nunca está ocupada por él
        return False
    try:
        with urllib.request.urlopen(url + "/api/ps", timeout=3) as r:
            return bool(json.load(r).get("models"))
    except Exception:
        return True      # ante la duda, no arrancar un motor pesado


def progress(jid: str, workdir: Path | None, engine: str, selected: list[str] | None = None) -> None:
    if not workdir:
        return
    try:
        segs = [x["id"] for x in json.loads((workdir / "manifest.json").read_text())["segments"] if not selected or x["chapter_id"] in selected]
        have = {p.stem for p in (workdir / "tts" / engine / "audio").glob("seg_*.wav")}
        q("UPDATE jobs SET done=?, total=? WHERE id=?", sum(i in have for i in segs), len(segs), jid)
    except Exception:
        pass


def run_proc(jid: str, cmd: list[str], workdir_hint=None, engine: str = "", selected: list[str] | None = None) -> tuple[int, str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=MVP)
    out: list[str] = []
    t = threading.Thread(target=lambda: out.extend(proc.stdout), daemon=True)
    t.start()
    while proc.poll() is None:
        r = q("SELECT status FROM jobs WHERE id=?", jid, one=True)
        if not r or r["status"] == "cancelled":
            proc.kill(); break
        progress(jid, workdir_hint, engine, selected)
        time.sleep(3)
    t.join(timeout=5)
    return proc.returncode if proc.returncode is not None else -9, "".join(out)


def prepare(r: sqlite3.Row) -> None:
    """Lee el libro, saca los capítulos y se detiene a esperar que el usuario elija."""
    jid, d = r["id"], job_dir(r["id"])
    src = next(p for p in d.iterdir() if p.is_file())
    code, out = run_proc(jid, [str(CLI), "build", str(src), "--work-root", str(d / "work"), "--lang", r["lang"]])
    m = re.search(r"^manifest=(.+)$", out, re.M)
    if code != 0 or not m:
        raise RuntimeError("No se pudo leer el libro (¿PDF escaneado o archivo dañado?)")
    work = Path(m.group(1)).parent
    manifest = json.loads((work / "manifest.json").read_text())
    if not manifest["segments"]:
        raise RuntimeError("El libro no tiene texto legible")
    chapters: dict[str, dict] = {}
    for s in manifest["segments"]:
        c = chapters.setdefault(s["chapter_id"], {"id": s["chapter_id"], "title": (s.get("chapter_title") or s["chapter_id"])[:100], "chars": 0, "segments": 0})
        c["chars"] += s["char_count"]; c["segments"] += 1
    q("UPDATE jobs SET title=?, chapters=?, workdir=?, status='ready', stage='Elige los capítulos' WHERE id=? AND status='preparing'",
      manifest["title"][:120], json.dumps(list(chapters.values())), str(work), jid)


def process(r: sqlite3.Row) -> None:
    jid, d = r["id"], job_dir(r["id"])
    work, selected = Path(r["workdir"]), json.loads(r["selected"])
    q("UPDATE jobs SET status='running', started=? WHERE id=?", time.time(), jid)
    if HEAVY[r["engine"]]:
        q("UPDATE jobs SET stage='Esperando a que la GPU esté libre' WHERE id=?", jid)
        while ollama_busy():
            if q("SELECT status FROM jobs WHERE id=?", jid, one=True)["status"] == "cancelled":
                return
            time.sleep(15)
    q("UPDATE jobs SET stage='Generando la voz' WHERE id=?", jid)
    cmd = [str(CLI), "speak", str(work), "--engine", r["engine"], "--format", r["fmt"], "--chapters", ",".join(selected)]
    with GPU_LOCK.open("a") as lock:
        if r["engine"] != "supertonic":              # el motor en CPU no usa la GPU
            fcntl.flock(lock, fcntl.LOCK_EX)         # candado compartido: `flock /srv/apps/gpu.lock <comando>`
        code, out = run_proc(jid, cmd, work, r["engine"], selected)
    if q("SELECT status FROM jobs WHERE id=?", jid, one=True)["status"] == "cancelled":
        return
    if code != 0:
        raise RuntimeError("Falló la síntesis: " + out.strip().splitlines()[-1][:200] if out.strip() else "Falló la síntesis")
    final = work / "tts" / r["engine"] / "final"
    (d / "out").mkdir(exist_ok=True)
    for p in final.glob("*"):
        if p.suffix in (".m4b", ".mp3"):
            shutil.copy2(p, d / "out" / p.name)
    shutil.rmtree(d / "work", ignore_errors=True)                 # el texto y los WAV ya no hacen falta
    q("UPDATE jobs SET status='done', stage='Listo', finished=?, done=total WHERE id=?", time.time(), jid)


def cleanup() -> None:
    old = time.time() - KEEP_DAYS * 86400
    for r in q("SELECT id FROM jobs WHERE status IN ('done','failed','cancelled','ready') AND COALESCE(finished, created) < ?", old):
        shutil.rmtree(job_dir(r["id"]), ignore_errors=True)
        q("DELETE FROM jobs WHERE id=?", r["id"])
    known = {r["id"] for r in q("SELECT id FROM jobs")}
    for p in DATA.iterdir():                                       # carpetas sin fila (cancelaciones, restos)
        if p.is_dir() and p.name not in known and p.stat().st_mtime < time.time() - 3600:
            shutil.rmtree(p, ignore_errors=True)


def loop(status: str, fn) -> None:
    """Un hilo por tipo de tarea: preparar (rápido) no espera a que acabe una síntesis larga."""
    while True:
        r = q("SELECT * FROM jobs WHERE status=? ORDER BY created LIMIT 1", status, one=True)
        if not r:
            time.sleep(3); continue
        try:
            fn(r)
        except Exception as e:
            q("UPDATE jobs SET status='failed', stage='Error', error=?, finished=? WHERE id=?", str(e)[:300], time.time(), r["id"])
        cur = q("SELECT status FROM jobs WHERE id=?", r["id"], one=True)
        if cur and cur["status"] == "cancelled":
            q("DELETE FROM jobs WHERE id=?", r["id"]); shutil.rmtree(job_dir(r["id"]), ignore_errors=True)


def housekeeping() -> None:
    while True:
        cleanup(); time.sleep(3600)


@app.on_event("startup")
def start_workers() -> None:
    q("UPDATE jobs SET status='queued', stage='En cola' WHERE status='running'")   # reinicio: reintentar
    for target in (lambda: loop("queued", process), lambda: loop("preparing", prepare), housekeeping):
        threading.Thread(target=target, daemon=True).start()
