from __future__ import annotations

from audiobook_mvp.clean.base import clean_base
from audiobook_mvp.clean.editorial import ensure_paragraph_punctuation, fix_pdf_broken_lines


def clean_spanish(text: str, is_pdf_page: bool = False) -> str:
    text = clean_base(text, is_pdf_page)
    text = fix_pdf_broken_lines(text)
    return ensure_paragraph_punctuation(text)
