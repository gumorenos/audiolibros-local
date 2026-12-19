from __future__ import annotations

import re


def normalize_quotes(text: str) -> str:
    replacements = {'“': '"', '”': '"', '‘': "'", '’': "'", '«': '"', '»': '"', '„': '"'}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def normalize_dashes(text: str) -> str:
    return text.replace('—', ' - ').replace('–', '-').replace('−', '-')


def normalize_spacing(text: str) -> str:
    text = re.sub(r'[ \t]+$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^[ \t]+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)
    return text.strip()


def remove_urls_emails(text: str) -> str:
    return re.sub(r'https?://\S+|www\.\S+|\S+@\S+\.\S+', '', text)


def strip_markdown(text: str) -> str:
    """Quita marcas markdown que el motor leería en voz alta (#, *, _, `, >, enlaces)."""
    text = re.sub(r'(?m)^\s{0,3}#{1,6}\s*', '', text)                 # títulos
    text = re.sub(r'(?m)^\s{0,3}>\s?', '', text)                       # citas
    text = re.sub(r'(?m)^\s*[-*+]\s+(?=\S)', '', text)                 # viñetas
    text = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', text)            # enlaces e imágenes
    text = re.sub(r'(\*\*|__)(.+?)\1', r'\2', text)                  # negrita
    text = re.sub(r'(?<![\w*])[*_](\S(?:.*?\S)?)[*_](?![\w*])', r'\1', text)  # cursiva
    return text.replace('`', '')
