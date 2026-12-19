from __future__ import annotations

import json
import subprocess
from collections import defaultdict
from pathlib import Path


def assemble_chapters(work_dir: Path, result_path: Path | None = None) -> dict:
    result_path = result_path or work_dir / "tts_alltalk" / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    chapter_map: dict[str, list[dict]] = defaultdict(list)
    for item in result["items"]:
        chapter_map[item["chapter_id"]].append(item)

    assembled_dir = work_dir / "tts_alltalk" / "assembled"
    assembled_dir.mkdir(parents=True, exist_ok=True)
    assembled = []

    for chapter_id, items in chapter_map.items():
        items = sorted(items, key=lambda x: x["id"])
        concat_file = assembled_dir / f"{chapter_id}.concat.txt"
        concat_lines = []
        for item in items:
            audio_file = Path(item["audio_file"]).resolve()
            concat_lines.append(f"file '{audio_file}'")
        concat_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        out_path = assembled_dir / f"{chapter_id}.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-c",
            "copy",
            str(out_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        assembled.append(
            {
                "chapter_id": chapter_id,
                "chapter_title": items[0].get("chapter_title"),
                "audio_file": str(out_path),
                "segments": len(items),
            }
        )

    output = {"assembled": assembled}
    output_path = assembled_dir / "assembled.json"
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
