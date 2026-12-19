from __future__ import annotations

import re
from audiobook_mvp.models import Lang

# palabras funcionales frecuentes; se puntúa por proporción, no por 5 marcadores
ES = set("el la los las de del que y en un una es por con para no se su al lo como más pero sus le ya o este sí porque esta entre cuando muy sin sobre también me hasta hay donde quien desde todo nos durante todos uno les ni contra otros ese eso ante ellos e esto mí antes algunos qué unos yo otro otras otra él tanto esa estos mucho quienes nada muchos cual poco ella estar estas algunas algo nosotros mi mis tú te ti tu tus ellas".split())
EN = set("the of and to in a is that for it as was with be by on not he I this are or his from at which but have an had they you were their one all we can her has there been if more when will would who so no".split())


def detect_language(text: str, fallback: Lang = "es", min_words: int = 12) -> Lang:
    """Idioma por proporción de palabras funcionales; con poco texto o empate devuelve fallback."""
    words = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", text)
    if len(words) < min_words:
        return fallback
    es = sum(w.lower() in ES for w in words)
    en = sum((w in EN or w.lower() in EN) for w in words)
    if abs(es - en) < max(2, 0.03 * len(words)):
        return fallback
    return "en" if en > es else "es"
