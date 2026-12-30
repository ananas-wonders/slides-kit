"""Language-aware word rules: placeholders, tired phrasing, long dashes, names, counts."""
import re

CHEESY = re.compile(
    r"\b(game.?changer|let'?s dive in|dive into|unlock(ing)? the|unleash|"
    r"in today'?s fast.paced|buckle up|spoiler alert|drum ?roll|"
    r"everybody (stand )?up|give yourself|wake up)\b",
    re.IGNORECASE,
)

_BRACKET_PLACE = re.compile(
    r"\[[^\]\n]{0,80}\b(?:your|insert|name|title|text|placeholder|date|topic|"
    r"tbd|todo|votre|insérez|inserez|nom|texte|titre|ihr|euer|text|titel|"
    r"platzhalter|su|tu|nombre|texto|título|titulo|seu|nome|اسم|عنوان|نص|"
    r"قريبًا|قريبا)"
    r"[^\]\n]{0,80}\]",
    re.IGNORECASE,
)
_ANGLE_PLACE = re.compile(
    r"<\s*(?:name|title|your[^>\n]*|insert[^>\n]*|nom|titre|votre[^>\n]*|"
    r"name|titel|ihr[^>\n]*|nombre|título|titulo|texto|اسم|عنوان|"
    r"قريبًا|قريبا)\s*>",
    re.IGNORECASE,
)
_LATIN_PLACE = (
    r"lorem ipsum|lorem|ipsum|tbd|tba|fixme|placeholder|insert here|"
    r"sample text|xxx+"
)
_DE_PLACE = (
    r"platzhalter|mustertext|beispieltext|text hier|titel hier|ihr name|"
    r"dein name|hier einfügen|hier einfuegen|wird noch ergänzt|"
    r"wird noch ergaenzt|folgt noch"
)
_FR_PLACE = (
    r"votre nom|ton nom|texte ici|titre ici|texte à remplacer|texte a remplacer|"
    r"à compléter|a completer|insérez ici|inserez ici|espace réservé|"
    r"espace reserve|modèle de texte|modele de texte|brouillon|texte provisoire"
)
_ES_PLACE = (
    r"su nombre|tu nombre|texto aquí|texto aqui|título aquí|titulo aqui|"
    r"marcador de posición|marcador de posicion|rellenar aquí|rellenar aqui|"
    r"inserte aquí|inserte aqui|inserte el texto|por definir|ejemplo de texto|"
    r"texto de ejemplo|escriba aquí|escriba aqui"
)
_PT_PLACE = (
    r"seu nome|texto aqui|título aqui|titulo aqui|marcador de posição|"
    r"marcador de posicao|preencher aqui|insira aqui|insira o texto|"
    r"por definir|a definir|exemplo de texto|texto de exemplo|escreva aqui"
)
_AR_PLACE = (
    r"سيتم\s+التحديد|سيتم\s+تحديده|سيتم\s+تحديدها|أدخل\s+النص|ادخل\s+النص|"
    r"أدخل\s+العنوان|ادخل\s+العنوان|اكتب\s+هنا|اكتب\s+النص|ضع\s+النص|"
    r"ضع\s+العنوان|اسم\s+المتحدث|عنوان\s+الشريحة|نص\s+تجريبي|نص\s+بديل|"
    r"هنا\s+النص|هنا\s+العنوان|لوريم\s+إيبسوم|لوريم\s+ايبسوم"
)

_MULTI_RE = re.compile(
    r"(?:" + _LATIN_PLACE + r"|" + _DE_PLACE + r"|" + _FR_PLACE + r"|"
    + _ES_PLACE + r"|" + _PT_PLACE + r"|" + _AR_PLACE + r")",
    re.IGNORECASE,
)
_AR_STANDALONE = re.compile(r"^\s*(?:يتبع|قريبًا|قريبا)\s*[.!؟?]?\s*$")


def lang_primary(lang):
    code = str(lang or 'en').replace('_', '-').split('-')[0].lower()
    return code or 'en'


def placeholder(text, lang='en'):
    """Return the placeholder found in text, or None. 'Todo' is a word in es and pt."""
    if not isinstance(text, str) or not text.strip():
        return None
    primary = lang_primary(lang)
    for pattern in (_BRACKET_PLACE, _ANGLE_PLACE):
        found = pattern.search(text)
        if found:
            return found.group(0)
    found = _MULTI_RE.search(text)
    if found:
        return found.group(0)
    standalone = _AR_STANDALONE.match(text)
    if standalone:
        return standalone.group(0).strip().rstrip('.!؟?')
    if primary in ('es', 'pt'):
        found = re.search(r'\bTODO\b', text)
    else:
        found = re.search(r'\btodo\b', text, re.IGNORECASE)
    if found:
        return found.group(0)
    return None


def cheesy(text):
    if not isinstance(text, str):
        return None
    found = CHEESY.search(text)
    return found.group(0) if found else None


def long_dash(text, lang='en'):
    """True for an em dash, except in French where it is normal punctuation."""
    if not isinstance(text, str):
        return False
    if lang_primary(lang) == 'fr':
        return False
    return '\u2014' in text


def title_limit(lang='en'):
    """Characters allowed in a slide title, or None where counting is not fair.

    German compound nouns make long titles normal, and translations run longer.
    The rehearsal check measures whether the title actually fits.
    """
    if lang_primary(lang) == 'en':
        return 75
    return None


def speaker_display(name):
    return ' '.join(str(name or '').split())


def speaker_key(name):
    return speaker_display(name).casefold()


def word_count(text):
    if not isinstance(text, str):
        return 0
    return len(re.findall(r'\S+', text.replace('**', '')))
