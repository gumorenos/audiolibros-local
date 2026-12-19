from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class AllTalkClient:
    def __init__(self, base_url: str, voice: str, timeout: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.voice = voice
        self.timeout = timeout

    def _request(self, path: str, payload: dict) -> dict:
        data = urllib.parse.urlencode(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _download(self, url: str, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=self.timeout) as resp:
            destination.write_bytes(resp.read())
        return destination

    def healthcheck(self) -> bool:
        for path in ["/api/ready", "/ready", "/api/health", "/health", "/api/status"]:
            try:
                req = urllib.request.Request(f"{self.base_url}{path}", method="GET")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    if 200 <= resp.status < 300:
                        return True
            except Exception:
                continue
        return False

    def synthesize_segment(self, text: str, output_path: Path, voice: str | None = None, language: str = "es") -> tuple[Path, str | None]:
        output_name = output_path.name
        payload = {
            "text": text,
            "voice": voice or self.voice,
            "language": language,
            "output_file": output_name,
        }
        result = self._request("/tts-demo-request", payload)
        remote_name = result.get("output_file_path")
        remote_url = f"{self.base_url}/audio/{remote_name}" if remote_name else None
        if remote_url:
            self._download(remote_url, output_path)
        return output_path, remote_url


def synthesize_manifest(
    manifest: dict,
    segments_dir: Path,
    output_dir: Path,
    base_url: str,
    voice: str,
    resume: bool = True,
) -> dict:
    client = AllTalkClient(base_url=base_url, voice=voice)
    output_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = output_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for item in manifest["segments"]:
        seg_id = item["id"]
        text_path = segments_dir / Path(item["text_file"]).name
        out_path = audio_dir / f"{seg_id}.wav"
        remote_url = None
        if resume and out_path.exists() and out_path.stat().st_size > 0:
            status = "reused"
        else:
            text = text_path.read_text(encoding="utf-8")
            _, remote_url = client.synthesize_segment(text=text, output_path=out_path, voice=voice, language=manifest.get("lang", "es"))
            status = "generated"
        results.append(
            {
                "id": seg_id,
                "chapter_id": item["chapter_id"],
                "chapter_title": item.get("chapter_title"),
                "audio_file": str(out_path),
                "remote_audio_url": remote_url,
                "status": status,
                "generated_at": int(time.time()),
            }
        )
    return {
        "engine": "alltalk",
        "base_url": base_url,
        "voice": voice,
        "items": results,
    }
