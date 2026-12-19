from __future__ import annotations

import json
import time
from pathlib import Path

from audiobook_mvp.post.assemble import assemble_chapters
from audiobook_mvp.post.audio import process_assembled
from audiobook_mvp.tts.alltalk import synthesize_manifest


def _load_manifest(work_dir: Path) -> dict:
    return json.loads((work_dir / "manifest.json").read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def split_manifest_by_chapter(work_dir: Path) -> dict:
    manifest = _load_manifest(work_dir)
    chapter_groups: dict[str, list[dict]] = {}
    for item in manifest["segments"]:
        chapter_groups.setdefault(item["chapter_id"], []).append(item)

    jobs_dir = work_dir / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for chapter_id, items in chapter_groups.items():
        job_dir = jobs_dir / chapter_id
        job_dir.mkdir(parents=True, exist_ok=True)
        job_manifest = dict(manifest)
        job_manifest["segments"] = items
        _write_json(job_dir / "manifest.json", job_manifest)
        status = {
            "chapter_id": chapter_id,
            "chapter_title": items[0].get("chapter_title"),
            "segments_total": len(items),
            "segments_done": 0,
            "state": "pending",
            "updated_at": int(time.time()),
        }
        _write_json(job_dir / "status.json", status)
        written.append(status)
    index = {"jobs": written}
    _write_json(jobs_dir / "jobs_index.json", index)
    return index


def run_job(work_dir: Path, chapter_id: str, base_url: str, voice: str, resume: bool = True) -> dict:
    jobs_dir = work_dir / "jobs"
    job_dir = jobs_dir / chapter_id
    manifest = _load_manifest(job_dir)
    status_path = job_dir / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["state"] = "running"
    status["updated_at"] = int(time.time())
    _write_json(status_path, status)

    result = synthesize_manifest(
        manifest=manifest,
        segments_dir=work_dir / "segments",
        output_dir=job_dir / "tts_alltalk",
        base_url=base_url,
        voice=voice,
        resume=resume,
    )
    result_path = job_dir / "tts_alltalk" / "result.json"
    _write_json(result_path, result)
    assembled = assemble_chapters(job_dir)
    final_audio = process_assembled(job_dir)

    generated = sum(1 for item in result["items"] if item["status"] in {"generated", "reused"})
    status.update(
        {
            "segments_done": generated,
            "state": "done",
            "assembled_chapters": len(assembled["assembled"]),
            "final_audio_items": len(final_audio["final_audio"]),
            "updated_at": int(time.time()),
        }
    )
    _write_json(status_path, status)
    return status
