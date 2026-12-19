from __future__ import annotations

import json
import subprocess
import time
import wave
from pathlib import Path

from audiobook_mvp.utils.files import read_yaml

WORKER = Path(__file__).parent / "workers" / "engine_worker.py"
DEFAULT_CONFIG = Path(__file__).resolve().parents[3] / "config" / "default.yaml"


def load_config(path: Path | None = None) -> dict:
    return read_yaml(path or DEFAULT_CONFIG)


def _valid_wav(p: Path) -> bool:
    try:
        with wave.open(str(p)) as w:
            n = w.getnframes()
            return n > 0 and len(w.readframes(n)) == n * w.getsampwidth() * w.getnchannels()   # detecta WAV cortado
    except Exception:
        return False


def _clean_partial(audio_dir: Path) -> int:
    """Borra WAV a medias (.part) y WAV vacíos o corruptos, para que se regeneren."""
    n = 0
    for p in list(audio_dir.glob("*.part")) + [q for q in audio_dir.glob("*.wav") if not _valid_wav(q)]:
        p.unlink(); n += 1
    return n


def synthesize_book(work_dir: Path, engine: str, cfg: dict, voice: str | None = None, retries: int = 3, voice_lang: str | None = None, chapters: list[str] | None = None) -> Path:
    spec = dict(cfg["engines"][engine], engine=engine)
    if voice and "voices" in spec:
        spec["voices"] = {k: (voice if voice_lang in (None, k) else v) for k, v in spec["voices"].items()}
    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    if chapters:                                              # solo los capítulos elegidos
        manifest["segments"] = [s for s in manifest["segments"] if s["chapter_id"] in chapters]
    audio_dir = work_dir / "tts" / engine / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    dropped = _clean_partial(audio_dir)
    if dropped:
        print(f"descartados {dropped} WAV incompletos")

    def pending() -> list[dict]:
        jobs = []
        for s in manifest["segments"]:
            out = audio_dir / f"{s['id']}.wav"
            if not out.exists():
                text = (work_dir / s["text_file"]).read_text(encoding="utf-8")
                jobs.append({"id": s["id"], "text": text, "lang": s.get("lang", manifest["lang"]), "out": str(out)})
        return jobs

    for attempt in range(1, retries + 1):
        jobs = pending()
        if not jobs:
            return audio_dir
        print(f"[{engine}] intento {attempt}/{retries}: {len(jobs)} trozos por generar")
        (work_dir / "tts" / engine / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        (work_dir / "tts" / engine / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        try:
            proc = subprocess.run([spec["python"], str(WORKER), str(work_dir / "tts" / engine / "jobs.json"), str(work_dir / "tts" / engine / "spec.json")],
                                  capture_output=True, text=True)
        except OSError as e:
            print(f"[{engine}] no se pudo lanzar el trabajador: {e}")
            time.sleep(3 * attempt)
            continue
        for line in proc.stdout.splitlines():
            if line.startswith("FAIL"):
                print(line)
        if proc.returncode != 0:
            print(f"[{engine}] el trabajador salió con código {proc.returncode}: {proc.stderr[-300:]}")
        _clean_partial(audio_dir)
        time.sleep(3 * attempt if pending() else 0)
    missing = [j["id"] for j in pending()]
    if missing:
        raise RuntimeError(f"{engine}: faltan {len(missing)} trozos tras {retries} intentos (p. ej. {missing[:3]})")
    return audio_dir
