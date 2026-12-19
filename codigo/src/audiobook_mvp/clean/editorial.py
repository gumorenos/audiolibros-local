from __future__ import annotations

import re

_TERMINAL = '.!?…:;»"”)'


def fix_pdf_broken_lines(text: str) -> str:
    """Une solo lo que el PDF partió: palabra con guion al final de línea y frases cortadas.

    Respeta líneas en blanco, diálogos (— / -), versos y títulos.
    """
    # guion de fin de línea + continuación en minúscula: "informa-\nción"
    text = re.sub(r'(\w)-[ \t]*\n[ \t]*([a-záéíóúüñ])', r'\1\2', text)
    out: list[str] = []
    for line in text.split('\n'):
        line = line.rstrip()
        if (out and out[-1] and line
                and out[-1][-1] not in _TERMINAL                      # la anterior no cierra frase
                and re.match(r'[a-záéíóúüñ(¿¡"“«]', line)             # esta continúa en minúscula
                and not re.match(r'[—–-]\s', line)                    # no es diálogo
                and len(out[-1]) > 40):                               # no es un título o verso corto
            out[-1] += ' ' + line.lstrip()
        else:
            out.append(line)
    return '\n'.join(out)


def ensure_paragraph_punctuation(text: str) -> str:
    paragraphs = text.split('\n\n')
    fixed = []
    for p in paragraphs:
        candidate = p.strip()  # conserva los saltos de línea internos (diálogos, versos)
        if candidate:
            if len(candidate) > 20 and not re.search(r'[.!?;:»"]$', candidate):
                candidate += '.'
            fixed.append(candidate)
    return '\n\n'.join(fixed)
