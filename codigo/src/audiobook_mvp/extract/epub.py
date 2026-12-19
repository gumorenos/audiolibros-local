from __future__ import annotations

from pathlib import Path
import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup

from audiobook_mvp.detect.language import detect_language
from audiobook_mvp.models import ExtractionResult, RawBlock


def extract_epub(path: Path, lang: str | None = None) -> ExtractionResult:
    book = epub.read_epub(str(path))
    t_meta = book.get_metadata('DC', 'title')
    title = t_meta[0][0] if t_meta else path.stem
    a_meta = book.get_metadata('DC', 'creator')
    author = a_meta[0][0] if a_meta else 'Unknown'
    raw_blocks = []
    spine_items = [book.get_item_with_id(item[0]) for item in book.spine]
    idx = 1
    full_text_parts: list[str] = []
    for item in spine_items:
        if item and item.get_type() == ebooklib.ITEM_DOCUMENT:
            soup = BeautifulSoup(item.get_content(), 'html.parser')
            for x in soup(["script", "style", "nav"]):
                x.extract()
            text = soup.get_text("\n")
            if text.strip():
                raw_blocks.append(RawBlock(id=f"epub-{idx:04d}", text=text, meta={"name": getattr(item, 'file_name', '')}))
                full_text_parts.append(text)
                idx += 1
    resolved_lang = lang or detect_language("\n".join(full_text_parts))
    return ExtractionResult(
        source_path=str(path),
        source_type="epub",
        title=title,
        author=author,
        lang=resolved_lang,
        raw_blocks=raw_blocks,
    )
