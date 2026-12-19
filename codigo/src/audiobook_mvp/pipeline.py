from __future__ import annotations

from pathlib import Path
from audiobook_mvp.clean.english import clean_english
from audiobook_mvp.clean.spanish import clean_spanish
from audiobook_mvp.detect.language import detect_language
from audiobook_mvp.extract.epub import extract_epub
from audiobook_mvp.extract.pdf import extract_pdf
from audiobook_mvp.extract.txt import extract_txt
from audiobook_mvp.models import BuildPaths, ExtractionResult, Manifest, Segment, StructuredBook
from audiobook_mvp.segment.chunker import segment_book
from audiobook_mvp.segment.manifest import build_manifest
from audiobook_mvp.structure.chapters import build_structure
from audiobook_mvp.utils.files import ensure_dir, slugify, write_json, write_text


def extract_source(path: Path, lang: str | None = None, ocr_batch_size: int = 10) -> ExtractionResult:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path, lang=lang, ocr_batch_size=ocr_batch_size)
    if suffix == ".epub":
        return extract_epub(path, lang=lang)
    if suffix == ".txt":
        return extract_txt(path, lang=lang)

    header = path.read_bytes()[:256]
    if header.startswith(b"%PDF"):
        return extract_pdf(path, lang=lang, ocr_batch_size=ocr_batch_size)
    if b"application/epub+zip" in header or b"PK\x03\x04" in header:
        return extract_epub(path, lang=lang)
    raise ValueError(f"Unsupported source type: {suffix}")


def clean_blocks(extraction: ExtractionResult, forced_lang: str | None = None) -> list[str]:
    out = []
    for block in extraction.raw_blocks:
        if not block.text.strip():
            continue
        lang = forced_lang or detect_language(block.text, fallback=extraction.lang)
        cleaner = clean_spanish if lang == "es" else clean_english
        out.append(cleaner(block.text, is_pdf_page=extraction.source_type == "pdf"))
    return out


def prepare_paths(root: Path, title: str) -> BuildPaths:
    slug = slugify(title)
    work_dir = ensure_dir(root / slug)
    segments_dir = ensure_dir(work_dir / "segments")
    return BuildPaths(book_slug=slug, work_dir=work_dir, segments_dir=segments_dir)


def build_workflow(source: Path, work_root: Path, lang: str | None = None, voice: str | None = None, ocr_batch_size: int = 10, max_chars: int = 300) -> tuple[ExtractionResult, StructuredBook, list[Segment], Manifest, BuildPaths]:
    extraction = extract_source(source, lang=lang, ocr_batch_size=ocr_batch_size)
    cleaned_blocks = clean_blocks(extraction, forced_lang=lang)
    structured = build_structure(extraction, cleaned_blocks)
    segments = segment_book(structured, max_chars=max_chars, forced_lang=lang)
    voice_name = voice or ("default_es" if structured.lang == "es" else "default_en")
    manifest = build_manifest(structured, segments, voice=voice_name)
    paths = prepare_paths(work_root, structured.title)

    write_text(paths.work_dir / "clean.txt", "\n\n".join(cleaned_blocks))
    write_json(paths.work_dir / "structured.json", structured.model_dump())
    for seg in segments:
        write_text(paths.segments_dir / f"{seg.id}.txt", seg.text)
    write_json(paths.work_dir / "manifest.json", manifest.model_dump())
    return extraction, structured, segments, manifest, paths
