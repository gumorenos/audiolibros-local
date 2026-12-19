from __future__ import annotations

import re
from audiobook_mvp.utils.text import normalize_dashes, normalize_quotes, normalize_spacing, remove_urls_emails, strip_markdown


def remove_garbage(text: str, is_pdf_page: bool = False) -> str:
    text = re.sub(r'\[\d+\]|\[nota.*?\]|\[\*+\]', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*\*\s*\*\s*\*\s*', '\n\n', text)
    text = re.sub(r'^[-–—]{3,}$', '', text, flags=re.MULTILINE)
    return _drop_page_numbers(text, is_pdf_page)


def _drop_page_numbers(text: str, is_pdf_page: bool) -> str:
    """Quita líneas que son solo un número si parecen número de página.

    PDF (un bloque = una página): solo la primera o la última línea con texto.
    EPUB/TXT: solo si cortan una frase (antes sin punto final, después en minúscula).
    Un número solitario que abre un capítulo ("1") se conserva.
    shortcut: en PDF un número de capítulo en la cabecera de página se pierde; subir a detección por secuencia si molesta.
    """
    lines = text.split('\n')
    idx = [i for i, l in enumerate(lines) if l.strip()]
    drop: set[int] = set()
    for pos, i in enumerate(idx):
        if not re.fullmatch(r'\s*\d{1,4}\s*', lines[i]):
            continue
        if is_pdf_page:
            if pos in (0, len(idx) - 1):
                drop.add(i)
        elif 0 < pos < len(idx) - 1:
            prev, nxt = lines[idx[pos - 1]].rstrip(), lines[idx[pos + 1]].lstrip()
            if prev and prev[-1] not in '.!?…:»"”' and nxt[:1].islower():
                drop.add(i)
    return '\n'.join(l for i, l in enumerate(lines) if i not in drop)


def clean_base(text: str, is_pdf_page: bool = False) -> str:
    text = strip_markdown(text)
    text = normalize_quotes(text)
    text = normalize_dashes(text)
    text = remove_urls_emails(text)
    text = remove_garbage(text, is_pdf_page)
    text = normalize_spacing(text)
    return text.strip()
