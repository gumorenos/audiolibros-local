from __future__ import annotations

import json
import re
import subprocess
import wave
from collections import OrderedDict
from pathlib import Path

import unicodedata

from audiobook_mvp.utils.files import slugify as _slugify


def slugify(v: str) -> str:
    return _slugify(unicodedata.normalize('NFKD', v).encode('ascii', 'ignore').decode())


def _ff(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True, capture_output=True, text=True)


def _silence(path: Path, seconds: float, sr: int) -> Path:
    if not path.exists():
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(b"\x00\x00" * int(sr * seconds))
    return path


def _duration(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def _concat(files: list[Path], out: Path, extra: list[str] | None = None, listfile: Path | None = None, *tail: str) -> None:
    lst = listfile or out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in files), encoding="utf-8")
    _ff("-f", "concat", "-safe", "0", "-i", str(lst), *(extra or ["-c", "copy"]), *tail, str(out))


def build_audiobook(work_dir: Path, engine: str, cfg: dict, formats: tuple[str, ...] = ("m4b",), chapters: list[str] | None = None) -> dict:
    """WAV por trozo -> capítulos con pausas -> sonoridad única para todo el libro -> m4b con capítulos y/o mp3."""
    manifest = json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))
    if chapters:                                              # el m4b lleva solo los capítulos elegidos
        manifest["segments"] = [s for s in manifest["segments"] if s["chapter_id"] in chapters]
    pauses, audio = cfg["pauses"], cfg["audio"]
    sr = audio["sample_rate"]
    base = work_dir / "tts" / engine
    norm, chap_dir, final = base / "norm", base / "chapters", base / "final"
    for d in (norm, chap_dir, final):
        d.mkdir(parents=True, exist_ok=True)

    chapters: "OrderedDict[str, list[dict]]" = OrderedDict()
    for s in manifest["segments"]:
        chapters.setdefault(s["chapter_id"], []).append(s)

    chapter_wavs: list[tuple[str, str, Path]] = []
    for cid, segs in chapters.items():
        parts: list[Path] = []
        for i, s in enumerate(segs):
            src = base / "audio" / f"{s['id']}.wav"
            dst = norm / f"{s['id']}.wav"
            if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
                _ff("-i", str(src), "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(dst))
            parts.append(dst)
            last = i == len(segs) - 1
            gap = pauses["chapter"] if last else pauses["heading"] if s.get("heading") else pauses["paragraph"] if s.get("para_end", True) else pauses["sentence"]
            parts.append(_silence(norm / f"sil_{int(gap * 1000)}.wav", gap, sr))
        out = chap_dir / f"{cid}.wav"
        _concat(parts, out, listfile=chap_dir / f"{cid}.concat.txt")
        chapter_wavs.append((cid, segs[0].get("chapter_title") or cid, out))

    # sonoridad medida una vez sobre el libro entero; misma ganancia para todos los capítulos
    lst = base / "book.concat.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for _, _, p in chapter_wavs), encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "concat", "-safe", "0", "-i", str(lst), "-af",
                        f"loudnorm=I={audio['target_lufs']}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, check=True)
    measured = json.loads(re.findall(r"\{[^{}]*\}", r.stderr)[-1])
    gain = audio["target_lufs"] - float(measured["input_i"])
    leveled: list[tuple[str, str, Path]] = []
    for cid, title, wav in chapter_wavs:
        out = final / f"{cid}.wav"
        _ff("-i", str(wav), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.79:level=false", "-c:a", "pcm_s16le", str(out))
        leveled.append((cid, title, out))

    result: dict = {"engine": engine, "gain_db": round(gain, 2), "measured_lufs": float(measured["input_i"]), "chapters": [], "files": []}
    start = 0
    meta = [";FFMETADATA1", f"title={manifest['title']}", f"artist={manifest.get('author', '')}", "genre=Audiobook"]
    for n, (cid, title, wav) in enumerate(leveled, 1):
        dur = _duration(wav)
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(start * 1000)}", f"END={int((start + dur) * 1000)}", f"title={title}"]
        result["chapters"].append({"id": cid, "title": title, "start": round(start, 2), "duration": round(dur, 2)})
        start += dur
        if "mp3" in formats:
            mp3 = final / f"{n:03d}-{slugify(title)[:40]}.mp3"
            _ff("-i", str(wav), "-c:a", "libmp3lame", "-b:a", audio["mp3_bitrate"], "-metadata", f"title={title}",
                "-metadata", f"album={manifest['title']}", "-metadata", f"artist={manifest.get('author', '')}", "-metadata", f"track={n}", str(mp3))
            result["files"].append(str(mp3))
    if "m4b" in formats:
        mf = base / "chapters.ffmeta"
        mf.write_text("\n".join(meta) + "\n", encoding="utf-8")
        m4b = final / f"{slugify(manifest['title'])}.m4b"
        blst = base / "m4b.concat.txt"
        blst.write_text("".join(f"file '{p.resolve()}'\n" for _, _, p in leveled), encoding="utf-8")
        _ff("-f", "concat", "-safe", "0", "-i", str(blst), "-i", str(mf), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
            "-c:a", "aac", "-b:a", audio["m4b_bitrate"], "-movflags", "+faststart", "-f", "ipod", str(m4b))
        result["files"].append(str(m4b))
    result["total_seconds"] = round(start, 1)
    (final / "audiobook.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
