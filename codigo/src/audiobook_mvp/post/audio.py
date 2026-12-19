from __future__ import annotations

import json
import subprocess
from pathlib import Path


def normalize_wav(input_path: Path, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-af",
        "loudnorm=I=-16:TP=-1.5:LRA=11",
        str(output_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def export_mp3(input_path: Path, output_path: Path, bitrate: str = "128k") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-codec:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        str(output_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def process_assembled(work_dir: Path) -> dict:
    assembled_index = work_dir / "tts_alltalk" / "assembled" / "assembled.json"
    data = json.loads(assembled_index.read_text(encoding="utf-8"))
    final_dir = work_dir / "final_audio"
    final_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for item in data["assembled"]:
        wav_path = Path(item["audio_file"])
        normalized = final_dir / f"{wav_path.stem}.normalized.wav"
        mp3_path = final_dir / f"{wav_path.stem}.mp3"
        normalize_wav(wav_path, normalized)
        export_mp3(normalized, mp3_path)
        items.append(
            {
                "chapter_id": item["chapter_id"],
                "chapter_title": item.get("chapter_title"),
                "normalized_wav": str(normalized),
                "mp3": str(mp3_path),
            }
        )
    result = {"final_audio": items}
    result_path = final_dir / "final_audio.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
