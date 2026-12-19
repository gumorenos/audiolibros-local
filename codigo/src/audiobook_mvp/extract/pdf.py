from __future__ import annotations

from pathlib import Path
import fitz

from audiobook_mvp.detect.language import detect_language
from audiobook_mvp.extract.ocr import ocr_pdf, ocr_probe_pdf
from audiobook_mvp.models import ExtractionResult, RawBlock


def extract_pdf(path: Path, lang: str | None = None, allow_ocr: bool = True, ocr_batch_size: int = 10) -> ExtractionResult:
    doc = fitz.open(path)
    title = doc.metadata.get('title') or path.stem
    author = doc.metadata.get('author') or 'Unknown'
    page_texts: list[str] = [page.get_text() for page in doc]
    used_ocr = False
    ocr_probe = None
    ocr_pages: list[int] = []
    if allow_ocr:
        low_text_pages = [idx + 1 for idx, text in enumerate(page_texts) if len(text.strip()) < 40]
        if low_text_pages:
            ocr_probe = ocr_probe_pdf(path, lang=lang or "es", pages=low_text_pages[: min(6, len(low_text_pages))])
            ocr_output_dir = path.parent / f".{path.name}.ocr-pages"
            ocr_texts = ocr_pdf(
                path,
                lang=lang or "es",
                batch_size=ocr_batch_size,
                start_page=min(low_text_pages),
                end_page=max(low_text_pages),
                progress_path=path.parent / f".{path.name}.ocr-progress.json",
                output_dir=ocr_output_dir,
                resume=True,
            )
            for page_no, ocr_text in zip(range(min(low_text_pages), max(low_text_pages) + 1), ocr_texts):
                if page_no in low_text_pages and len(ocr_text.strip()) > len(page_texts[page_no - 1].strip()):
                    page_texts[page_no - 1] = ocr_text
                    ocr_pages.append(page_no)
            used_ocr = bool(ocr_pages)
    raw_blocks = [RawBlock(id=f"pdf-{i+1:04d}", text=t, meta={"page": i + 1}) for i, t in enumerate(page_texts) if t.strip()]
    resolved_lang = lang or detect_language("\n".join(page_texts))
    return ExtractionResult(
        source_path=str(path),
        source_type="pdf",
        title=title,
        author=author,
        lang=resolved_lang,
        raw_blocks=raw_blocks,
        source_meta={
            "used_ocr": used_ocr,
            "pages": len(page_texts),
            "ocr_probe": ocr_probe,
            "ocr_pages": ocr_pages,
            "ocr_output_dir": str(path.parent / f".{path.name}.ocr-pages") if used_ocr else None,
        },
    )
