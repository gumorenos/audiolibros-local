from __future__ import annotations

import re
from audiobook_mvp.clean.speech import to_speech
from audiobook_mvp.detect.language import detect_language
from audiobook_mvp.models import Segment, StructuredBook

DIALOGUE_PATTERN = re.compile(r'^(?:—|-|–)\s*')
# fin de frase: . ! ? … seguido de espacio y mayúscula, comilla o apertura (¿ ¡ —)
SENTENCE_BREAK = re.compile(r'(?<=[.!?…])["”»)]?\s+(?=["“«¿¡—(]?[A-ZÁÉÍÓÚÜÑ0-9])')
SOFT_BREAK = re.compile(r'(?<=[,;:—])\s+')


def _split_long(sentence: str, max_chars: int) -> list[str]:
    """Frase más larga que max_chars: corta en comas/; y si no hay, en espacios. Nunca a mitad de palabra."""
    if len(sentence) <= max_chars:
        return [sentence]
    pieces = SOFT_BREAK.split(sentence)
    out: list[str] = []
    cur = ""
    for piece in pieces:
        if len(piece) > max_chars:                      # sin comas: cortar por palabras
            if cur:
                out.append(cur); cur = ""
            words, buf = piece.split(), ""
            for w in words:
                if buf and len(buf) + 1 + len(w) > max_chars:
                    out.append(buf); buf = w
                else:
                    buf = f"{buf} {w}".strip()
            cur = buf
        elif cur and len(cur) + 1 + len(piece) > max_chars:
            out.append(cur); cur = piece
        else:
            cur = f"{cur} {piece}".strip()
    if cur:
        out.append(cur)
    return out


def split_paragraph(paragraph: str, max_chars: int = 300) -> list[str]:
    """Trozos de hasta max_chars, cortados siempre al final de una frase si se puede."""
    sentences: list[str] = []
    for s in SENTENCE_BREAK.split(paragraph):
        s = s.strip()
        if s:
            sentences.extend(_split_long(s, max_chars))
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > max_chars:
            chunks.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def paragraphs_of(text: str) -> list[str]:
    """Párrafos; un diálogo con rayas se reparte una intervención por línea."""
    out: list[str] = []
    for block in (b.strip() for b in text.split("\n\n")):
        if not block:
            continue
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if len(lines) > 1 and sum(bool(DIALOGUE_PATTERN.match(l)) for l in lines) >= len(lines) / 2:
            out.extend(lines)
        else:
            out.append(" ".join(lines))
    return out


def segment_book(book: StructuredBook, max_chars: int = 300, forced_lang: str | None = None) -> list[Segment]:
    segments: list[Segment] = []
    idx = 1

    def add(chapter_id: str, text: str, lang: str, heading: bool, para_end: bool) -> None:
        nonlocal idx
        segments.append(Segment(id=f"seg_{idx:04d}", chapter_id=chapter_id, text=text, char_count=len(text),
                                lang=lang, heading=heading, para_end=para_end))
        idx += 1

    for chapter in book.chapters:
        chapter_lang = forced_lang or detect_language(chapter.text, fallback=book.lang)
        if chapter.title not in {"front_matter", "back_matter", "intro"}:
            title = to_speech(re.sub(r'\s+', ' ', chapter.title).strip(), chapter_lang)
            for part in split_paragraph(title, max_chars):
                add(chapter.id, part, chapter_lang, heading=True, para_end=True)
        for para in paragraphs_of(chapter.text):
            lang = forced_lang or detect_language(para, fallback=chapter_lang)
            chunks = split_paragraph(to_speech(para, lang), max_chars)
            for i, chunk in enumerate(chunks):
                add(chapter.id, chunk, lang, heading=False, para_end=(i == len(chunks) - 1))
    return segments
