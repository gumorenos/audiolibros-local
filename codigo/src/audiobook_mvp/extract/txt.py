from __future__ import annotations

import re
from pathlib import Path
from audiobook_mvp.models import ExtractionResult, RawBlock
from audiobook_mvp.detect.language import detect_language

# un .txt no tiene páginas: se corta en cada línea "Capítulo X" / "Chapter X" para que la estructura vea los capítulos
CHAPTER_LINE = re.compile(r'\n(?=[ \t]*(?:cap[íi]tulo|chapter|parte|part)[ \t]+[\wIVXLCDM]+\.?[ \t]*\n)', re.IGNORECASE)


def extract_txt(path: Path, lang: str | None = None) -> ExtractionResult:
    text = path.read_text(encoding="utf-8")
    resolved_lang = lang or detect_language(text)
    parts = [p for p in CHAPTER_LINE.split("\n" + text) if p.strip()]
    return ExtractionResult(
        source_path=str(path),
        source_type="txt",
        title=path.stem,
        author="Unknown",
        lang=resolved_lang,
        raw_blocks=[RawBlock(id=f"txt-{i:04d}", text=p) for i, p in enumerate(parts, 1)],
    )
