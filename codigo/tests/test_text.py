"""Pruebas de texto: python tests/test_text.py  (sin pytest)."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from audiobook_mvp.clean.base import clean_base
from audiobook_mvp.clean.editorial import fix_pdf_broken_lines
from audiobook_mvp.clean.speech import to_speech
from audiobook_mvp.detect.language import detect_language
from audiobook_mvp.models import Chapter, StructuredBook
from audiobook_mvp.segment.chunker import segment_book, split_paragraph

es = lambda s: to_speech(s, "es"); en = lambda s: to_speech(s, "en")
assert es("3,5") == "tres coma cinco" and es("1.000") == "mil" and es("3.5") == "tres coma cinco"
assert es("1.º") == "primero" and es("2.ª") == "segunda"
assert es("5,50 €") == "cinco euros con cincuenta céntimos" and es("1 €") == "un euro"
assert es("Capítulo IV") == "Capítulo cuatro" and es("siglo XIX") == "siglo diecinueve"
assert es("50%") == "cincuenta por ciento"
assert en("$5.50") == "five dollars and fifty cents" and en("1984") == "nineteen eighty-four"
assert en("the 21st") == "the twenty-first" and en("Chapter XII") == "Chapter twelve"
# markdown no se lee
assert "#" not in clean_base("# Capítulo 1\n\nTexto con **negrita** y *cursiva*.")
# PDF: une palabra partida y frase cortada, respeta diálogos y párrafos
t = fix_pdf_broken_lines("La informa-\nción llegó a la oficina central\nde la ciudad.\n\n— Hola.\n— Adiós.")
assert "información llegó a la oficina central de la ciudad." in t and "— Hola.\n— Adiós." in t, t
# número solitario: página (PDF, última línea) se va; apertura de capítulo en EPUB se queda
assert "12" not in clean_base("Texto largo de la página que sigue.\n\n12", is_pdf_page=True)
assert clean_base("1\n\nPrimer párrafo del capítulo.").startswith("1")
# idioma
assert detect_language("The old man and the sea were quiet, and he had not slept for the whole of the night.") == "en"
assert detect_language("El viejo y el mar estaban en calma, y no había dormido en toda la noche.") == "es"
assert detect_language("Hola", fallback="en") == "en"
# trozos <= 300 y cortados en frase
p = " ".join(f"Esta es la frase número {i} del párrafo largo." for i in range(40))
ch = split_paragraph(p, 300)
assert all(len(c) <= 300 for c in ch) and all(c.endswith(".") for c in ch) and len(ch) > 3
assert all(len(c) <= 300 for c in split_paragraph("palabra " * 200, 300))
# libro mixto: un párrafo en inglés dentro de un capítulo en español
book = StructuredBook(source_path="x", title="t", author="a", lang="es", chapters=[Chapter(id="ch001", title="Capítulo IV", text=
    "Era una noche tranquila en la ciudad, y todos los vecinos dormían en sus casas desde hacía horas.\n\nNadie sabía lo que había pasado esa noche en la casa de la plaza, pero todos lo comentaban en la calle.\n\nThe old man looked at the sea and he knew that it was the end of the day for all of them.")])
segs = segment_book(book)
assert segs[0].heading and segs[0].text == "Capítulo cuatro", segs[0]
assert [s.lang for s in segs if not s.heading] == ["es", "es", "en"], [(s.lang, s.text[:20]) for s in segs]
assert es("■ Líderes que guían • y más") == "Líderes que guían y más" and "■" not in en("■ Leaders ▶ lead")
print("OK")

# los párrafos sobreviven a la detección de capítulos
from audiobook_mvp.structure.chapters import _extract_heading
h, rest = _extract_heading("CAPÍTULO II\n\nPrimer párrafo bastante largo para pasar el umbral de ochenta caracteres del cuerpo.\n\nSegundo párrafo.", "es")
assert h and "\n\n" in rest, (h, rest)
print("OK 2")
