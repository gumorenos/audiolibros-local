from __future__ import annotations

import re
from audiobook_mvp.models import Chapter, ExtractionResult, StructuredBook


ES_PATTERN = re.compile(
    r'^(cap[íi]tulo|parte|libro|secci[oó]n|pr[oó]logo|ep[íi]logo|introducci[oó]n|prefacio)\b',
    re.IGNORECASE,
)
EN_PATTERN = re.compile(
    r'^(chapter|part|book|section|prologue|epilogue|introduction|preface)\b',
    re.IGNORECASE,
)
ROMAN_PATTERN = re.compile(r'^(cap[íi]tulo\s+)?[IVXLCDM]+$|^[IVXLCDM]+\.?$', re.IGNORECASE)
ARABIC_PATTERN = re.compile(r'^(cap[íi]tulo|chapter)?\s*\d{1,3}\b', re.IGNORECASE)
INLINE_CHAPTER_PATTERN = re.compile(
    r'^(?P<head>(cap[íi]tulo|chapter|parte|part|secci[oó]n|section)\s+[\wIVXLCDMáéíóúñÑ.-]+)\s+(?P<body>.+)$',
    re.IGNORECASE,
)
INLINE_UPPERCASE_HEADING = re.compile(
    r'^(?P<head>[A-ZÁÉÍÓÚÑ0-9][A-ZÁÉÍÓÚÑ0-9 ,;:()\-]{8,}?[A-ZÁÉÍÓÚÑ0-9.])\s{2,}(?P<body>.+)$'
)
BACK_MATTER_PATTERN = re.compile(r'^(ap[ée]ndice|anexo|bibliograf[íi]a|notas|índice|indice|agradecimientos)\b', re.IGNORECASE)


def _rest_after(block: str, n: int) -> str:
    """Texto que queda tras las n primeras líneas no vacías, conservando las líneas en blanco (párrafos)."""
    seen, out = 0, []
    for line in block.splitlines():
        if seen >= n:
            out.append(line)
        elif line.strip():
            seen += 1
    return "\n".join(out).strip()


def _clean_lines(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line]


def _heading_score(line: str, lang: str) -> int:
    compact = " ".join(line.split())
    if len(compact) > 90 or len(compact) < 3:
        return -100
    if sum(ch.isalpha() for ch in compact) < 3:
        return -100
    if len(re.findall(r'[^\w\sÁÉÍÓÚáéíóúÑñ.,:;!?()-]', compact)) > 2:
        return -50
    if re.fullmatch(r'[A-Z]{1,3}\.\s*\d{2,6}', compact):
        return -80
    if re.fullmatch(r'[-–—\sA]+', compact):
        return -80

    score = 0
    pattern = ES_PATTERN if lang == "es" else EN_PATTERN
    if pattern.search(compact):
        score += 6
    if ROMAN_PATTERN.search(compact):
        score += 3
    if ARABIC_PATTERN.search(compact):
        score += 4

    words = compact.split()
    uppercase_words = sum(1 for w in words if w.isupper())
    if 2 <= len(words) <= 10 and uppercase_words >= max(1, len(words) - 1):
        score += 3
    if 2 <= len(words) <= 8 and compact == compact.title() and any(ch.isalpha() for ch in compact):
        score += 2
    if re.search(r'\b(isbn|copyright|dep[oó]sito legal|impreso en|editorial)\b', compact, re.IGNORECASE):
        score -= 8
    return score


def _classify_heading(heading: str, extraction: ExtractionResult, page_no: int | None) -> str:
    title_lc = (extraction.title or "").lower()
    heading_lc = heading.lower()
    if BACK_MATTER_PATTERN.search(heading_lc):
        return "back_matter"
    if page_no and page_no <= 3:
        if title_lc and title_lc in heading_lc:
            return "front_matter"
        if any(token in heading_lc for token in ["microsoft word", ".doc", ".pdf"]):
            return "front_matter"
        if heading_lc.count(" ") <= 4:
            return "front_matter"
    return "main_body"


def _extract_heading(block: str, lang: str) -> tuple[str | None, str]:
    lines = _clean_lines(block)
    if not lines:
        return None, block

    for idx, line in enumerate(lines[:4]):
        candidate = line.strip()
        inline = INLINE_CHAPTER_PATTERN.match(candidate)
        if inline:
            head = inline.group('head').strip()
            body = inline.group('body').strip()
            remaining = "\n".join(([body] if body else []) + [_rest_after(block, idx + 1)]).strip()
            if len(remaining) >= 80 and _heading_score(head, lang) >= 4:
                return head, remaining
        inline_upper = INLINE_UPPERCASE_HEADING.match(candidate)
        if inline_upper:
            head = inline_upper.group('head').strip()
            body = inline_upper.group('body').strip()
            remaining = "\n".join(([body] if body else []) + [_rest_after(block, idx + 1)]).strip()
            if len(remaining) >= 80 and _heading_score(head, lang) >= 3:
                return head, remaining
        score = _heading_score(candidate, lang)
        if score < 3:
            continue
        if idx + 1 < len(lines):
            next_line = lines[idx + 1].strip()
            joined = f"{candidate} {next_line}".strip()
            if len(joined) <= 120 and _heading_score(next_line, lang) >= 2:
                candidate = joined
                idx += 1
        remaining = _rest_after(block, idx + 1)
        if remaining and len(remaining) < 80:
            continue
        return candidate, remaining or block
    return None, block


def build_structure(extraction: ExtractionResult, cleaned_blocks: list[str]) -> StructuredBook:
    front_matter: list[str] = []
    back_matter: list[str] = []
    chapters: list[Chapter] = []
    current_title = "intro"
    current_parts: list[str] = []
    current_kind = "main_body"
    chapter_no = 1

    def flush() -> None:
        nonlocal current_parts, current_title, current_kind, chapter_no
        text = "\n\n".join(part for part in current_parts if part.strip()).strip()
        if not text:
            current_parts = []
            return
        if current_kind == "front_matter":
            front_matter.append(text)
        elif current_kind == "back_matter":
            back_matter.append(text)
        else:
            chapters.append(Chapter(id=f"ch{chapter_no:03d}", title=current_title, text=text))
            chapter_no += 1
        current_parts = []

    for idx, block in enumerate(cleaned_blocks):
        heading, body = _extract_heading(block, extraction.lang)
        page_no = extraction.raw_blocks[idx].meta.get("page") if idx < len(extraction.raw_blocks) else None

        if heading:
            flush()
            current_title = heading
            current_kind = _classify_heading(heading, extraction, page_no)
            current_parts.append(body)
            continue

        if page_no and page_no <= 3 and not chapters and not current_parts:
            current_kind = "front_matter"
            current_parts.append(body if body else block)
            continue

        if current_kind == "front_matter" and not heading and page_no and page_no > 3:
            flush()
            current_kind = "main_body"
            current_title = extraction.title or "body"
        current_parts.append(body if body else block)

    flush()

    if front_matter:
        chapters.insert(0, Chapter(id="frontmatter", title="front_matter", text="\n\n".join(front_matter).strip()))
    if back_matter:
        chapters.append(Chapter(id="backmatter", title="back_matter", text="\n\n".join(back_matter).strip()))

    if not chapters and cleaned_blocks:
        chapters.append(Chapter(id="ch001", title=extraction.title or "full_text", text="\n\n".join(cleaned_blocks).strip()))

    return StructuredBook(
        source_path=extraction.source_path,
        title=extraction.title,
        author=extraction.author,
        lang=extraction.lang,
        chapters=chapters,
    )
