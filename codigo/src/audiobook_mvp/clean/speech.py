"""Lo que se dice en voz alta: números, monedas, ordinales, romanos, abreviaturas.

Se aplica por párrafo y con el idioma de ese párrafo, justo antes de trocear.
"""
from __future__ import annotations

import re
from num2words import num2words

ROMAN_RE = r'(?=[IVXLCDM])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})'
ROMAN_CTX = {
    "es": r'((?i:cap[íi]tulo|parte|libro|tomo|acto|secci[oó]n|volumen|siglo|tema))',
    "en": r'((?i:chapter|part|book|volume|act|section|century))',
}
ABBR = {
    "es": {r'\bSr\.': 'Señor', r'\bSra\.': 'Señora', r'\bSres\.': 'Señores', r'\bDr\.': 'Doctor', r'\bDra\.': 'Doctora',
           r'\bUd\.': 'usted', r'\bUds\.': 'ustedes', r'\bProf\.': 'Profesor', r'\bIng\.': 'Ingeniero', r'\bLic\.': 'Licenciado',
           r'\bEE\.\s?UU\.': 'Estados Unidos', r'\bp\.\s?ej\.': 'por ejemplo', r'\bpág\.': 'página', r'\bpágs\.': 'páginas',
           r'\bnúm\.': 'número', r'\bvs\.': 'versus', r'\betc\.': 'etcétera.'},
    "en": {r'\bMr\.': 'Mister', r'\bMrs\.': 'Missus', r'\bMs\.': 'Miss', r'\bDr\.': 'Doctor', r'\bProf\.': 'Professor',
           r'\bSt\.': 'Saint', r'\bvs\.': 'versus', r'\be\.g\.': 'for example', r'\bi\.e\.': 'that is', r'\betc\.': 'et cetera.'},
}
CURRENCY = {
    "es": {'€': ('euro', 'euros', 'céntimo', 'céntimos'), '$': ('dólar', 'dólares', 'centavo', 'centavos'),
           'S/': ('sol', 'soles', 'céntimo', 'céntimos'), '£': ('libra', 'libras', 'penique', 'peniques')},
    "en": {'€': ('euro', 'euros', 'cent', 'cents'), '$': ('dollar', 'dollars', 'cent', 'cents'),
           '£': ('pound', 'pounds', 'penny', 'pence')},
}


def _roman(s: str) -> int:
    vals = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    total = 0
    for a, b in zip(s, s[1:] + ' '):
        v = vals[a]
        total += -v if b != ' ' and vals[b] > v else v
    return total


def _say(n: int, lang: str) -> str:
    return num2words(n, lang=lang)


def _digits(s: str, lang: str) -> str:
    return " ".join(num2words(int(c), lang=lang) for c in s)


def _number(raw: str, lang: str) -> str:
    """'1.234,5' (es) o '1,234.5' (en) -> palabras."""
    dec_sep, th_sep = (',', '.') if lang == "es" else ('.', ',')
    intp, frac = raw, ""
    if dec_sep in raw:
        intp, frac = raw.rsplit(dec_sep, 1)
    elif th_sep in raw and not re.fullmatch(r'\d{1,3}(?:%s\d{3})+' % re.escape(th_sep), raw):
        # 3.5 en español: un punto que no agrupa millares es decimal
        intp, frac = raw.rsplit(th_sep, 1)
    intp = intp.replace(th_sep, '')
    if not intp.isdigit():
        return raw
    if (len(intp) > 9 or (len(intp) > 1 and intp.startswith('0'))) and not frac:
        return _digits(intp, lang)
    words = _say(int(intp), lang)
    if frac.isdigit():
        point = "coma" if lang == "es" else "point"
        fw = _digits(frac, lang) if (frac.startswith('0') or len(frac) > 3) else _say(int(frac), lang)
        words += f" {point} {fw}"
    return words


def _year_en(n: int) -> str:
    if 2000 <= n <= 2009 or n % 100 == 0:
        return _say(n, "en")
    return f"{_say(n // 100, 'en')} {_say(n % 100, 'en')}"


NUM = r'\d+(?:[.,]\d+)*'


def _money(m: re.Match, lang: str) -> str:
    d = m.groupdict()
    sym = d.get('sym') or d.get('sym2')
    amount = d['amt']
    one, many, c_one, c_many = CURRENCY[lang][sym]
    dec_sep = ',' if lang == "es" else '.'
    whole, cents = (amount.rsplit(dec_sep, 1) + [""])[:2] if re.search(r'%s\d{1,2}$' % re.escape(dec_sep), amount) else (amount, "")
    w = whole.replace('.' if lang == "es" else ',', '')
    if not w.isdigit():
        return m.group(0)
    n = int(w)
    out = f"{'un' if lang == 'es' and n == 1 else _say(n, lang)} {one if n == 1 else many}"
    if cents.isdigit() and int(cents.ljust(2, '0')) > 0:
        c = int(cents.ljust(2, '0'))
        out += f"{' con ' if lang == 'es' else ' and '}{_say(c, lang)} {c_one if c == 1 else c_many}"
    return out


def _ordinal(m: re.Match, lang: str) -> str:
    n = int(m.group(1))
    if lang == "en":
        return num2words(n, lang="en", to="ordinal")
    word = num2words(n, lang="es", to="ordinal")
    mark = m.group(2)
    if mark in ("ª", "a") and word.endswith("o"):
        return word[:-1] + "a"
    if mark == "er":
        return {"primero": "primer", "tercero": "tercer"}.get(word, word)
    return word


def to_speech(text: str, lang: str) -> str:
    """Convierte lo que no se pronuncia tal cual. lang: 'es' | 'en'."""
    # romanos con contexto (Capítulo IV) o líneas que son solo un romano
    text = re.sub(r'\b%s\s+(%s)\b' % (ROMAN_CTX[lang], ROMAN_RE),
                  lambda m: f"{m.group(1)} {_say(_roman(m.group(2)), lang)}", text)
    text = re.sub(r'(?m)^(%s)\.?$' % ROMAN_RE, lambda m: _say(_roman(m.group(1)), lang) if m.group(1) else m.group(0), text)
    for pat, rep in ABBR[lang].items():
        text = re.sub(pat, rep, text)
    # moneda: "$5,50", "5 €", "S/ 20"
    sym = '|'.join(re.escape(s) for s in CURRENCY[lang])
    text = re.sub(r'(?P<sym>%s)\s?(?P<amt>%s)' % (sym, NUM), lambda m: _money(m, lang), text)
    text = re.sub(r'(?P<amt>%s)\s?(?P<sym2>[€£$])' % NUM, lambda m: _money(m, lang), text)
    # porcentaje
    pct = " por ciento" if lang == "es" else " percent"
    text = re.sub(r'(%s)\s?%%' % NUM, lambda m: _number(m.group(1), lang) + pct, text)
    # ordinales: 1.º 2.ª 3.er  /  1st 2nd
    if lang == "es":
        text = re.sub(r'\b(\d+)\.?(º|°|ª|er)(?!\w)', lambda m: _ordinal(m, lang), text)
    else:
        text = re.sub(r'\b(\d+)(st|nd|rd|th)\b', lambda m: _ordinal(m, lang), text)
    # horas 10:30
    text = re.sub(r'\b(\d{1,2}):(\d{2})\b', lambda m: f"{_say(int(m.group(1)), lang)} {'y ' if lang == 'es' else ''}{_say(int(m.group(2)), lang)}" if m.group(2) != "00" else _say(int(m.group(1)), lang), text)
    # símbolos
    text = re.sub(r'(?<=\d)\s?°\s?[CF]?\b', ' grados' if lang == "es" else ' degrees', text)
    text = re.sub(r'\s&\s', ' y ' if lang == "es" else ' and ', text)
    text = re.sub(r'(?<=\d)\s?\+\s?(?=\d)', ' más ' if lang == "es" else ' plus ', text)
    text = re.sub(r'(?<=\d)\s?=\s?(?=\d)', ' igual a ' if lang == "es" else ' equals ', text)
    # años y números sueltos
    def num(m: re.Match) -> str:
        raw = m.group(0)
        if lang == "en" and re.fullmatch(r'\d{4}', raw) and 1000 <= int(raw) <= 2099:
            return _year_en(int(raw))
        return _number(raw, lang)
    text = re.sub(r'(?<![\w.,])%s(?![\w])' % NUM, num, text)
    return _only_speakable(text)


def _only_speakable(text: str) -> str:
    """Quita viñetas y símbolos que los motores rechazan (■ •, etc.); deja letras, dígitos y puntuación normal."""
    text = re.sub(r"[^\w\s.,;:!?¿¡…\-–—'\"“”«»()]", " ", text).replace("_", " ")
    return re.sub(r"[ \t]{2,}", " ", text).strip()
