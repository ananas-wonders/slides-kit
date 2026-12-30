"""Read numbers from text and compare them by value.

Handles grouping and decimal separators in several locales, Arabic-Indic digits,
English number words and the number-like things that are not claims (dates, years,
times, versions, phone numbers, addresses, page and slide references, ordinals).
"""
import ast
import math
import re

REF_RE = re.compile(r'\{\{([\w-]+)\}\}')
BIDI_MARKS = '\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'
TOKEN_RE = re.compile(r"""
    (?<![A-Za-z0-9_.])
    (?P<sign>[-+\u2212])?
    [\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]*
    (?P<cur>[€$£¥])?\s?
    (?P<num>
        \d{1,3}(?:[ '\u2019\u00a0\u202f\u2009]\d{3})+(?:[.,]\d+)?
      | \d+(?:[.,]\d+)*
    )
""", re.X)
SUFFIX_RE = re.compile(
    r"\s*(?P<word>million|billion|trillion|thousand|milliard|milliards|millones|"
    r"millón|millónes|millions|mio\.?|mrd\.?|mn|bn|k|milliarde|milliarden|"
    r"milione|milioni|miliardo|miliardi|milion|miliony|milionów|miliard|"
    r"miliardy|miliardów|miljoen|miljoenen|miljard|miljarden|milhão|milhões|"
    r"bilhão|bilhões|milyon|milyar|مليون|ملايين|مليار|مليارات)\b", re.IGNORECASE)

SCALES = {
    'k': 1_000, 'thousand': 1_000, 'mn': 1_000_000, 'mio': 1_000_000,
    'mio.': 1_000_000, 'million': 1_000_000, 'millions': 1_000_000,
    'millones': 1_000_000, 'millón': 1_000_000, 'millónes': 1_000_000,
    'millon': 1_000_000, 'bn': 1_000_000_000, 'billion': 1_000_000_000,
    'mrd': 1_000_000_000, 'mrd.': 1_000_000_000, 'milliard': 1_000_000_000,
    'milliards': 1_000_000_000, 'milliarde': 1_000_000_000,
    'milliarden': 1_000_000_000, 'milione': 1_000_000, 'milioni': 1_000_000,
    'miliardo': 1_000_000_000, 'miliardi': 1_000_000_000,
    'milion': 1_000_000, 'miliony': 1_000_000, 'milionów': 1_000_000,
    'miliard': 1_000_000_000, 'miliardy': 1_000_000_000,
    'miliardów': 1_000_000_000, 'miljoen': 1_000_000, 'miljoenen': 1_000_000,
    'miljard': 1_000_000_000, 'miljarden': 1_000_000_000,
    'milhão': 1_000_000, 'milhões': 1_000_000, 'bilhão': 1_000_000_000,
    'bilhões': 1_000_000_000, 'milyon': 1_000_000, 'milyar': 1_000_000_000,
    'مليون': 1_000_000, 'ملايين': 1_000_000, 'مليار': 1_000_000_000,
    'مليارات': 1_000_000_000, 'trillion': 1_000_000_000_000,
}

COMMA_DECIMAL = frozenset('''
de fr es it pt nl pl ru sv no nb nn da fi tr cs sk hu ro bg hr sr sl lt lv et
el uk be id vi ca gl eu is sq mk af
'''.split())

MONTHS = (
    'january|february|march|april|may|june|july|august|september|october|november|december|'
    'jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|'
    'januar|februar|märz|maerz|mai|juni|juli|oktober|dezember|'
    'janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|'
    'novembre|décembre|decembre|'
    'enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|'
    'diciembre|'
    'janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|'
    'novembro|dezembro|'
    'يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|'
    'نوفمبر|ديسمبر'
)
MONTH_RE = re.compile(r'\b(?:' + MONTHS + r')\b', re.IGNORECASE)

STREETS = (
    'Street|St\\.|Road|Rd\\.|Avenue|Ave\\.|Lane|Ln\\.|Drive|Dr\\.|Boulevard|Blvd\\.|'
    'Court|Ct\\.|Place|Pl\\.|Square|Sq\\.|Way|Rue|Allée|Impasse|Quai|Straße|Strasse|'
    'Weg|Platz|Gasse|Ring|Calle|Avenida|Plaza|Paseo|Rua|Travessa|شارع|طريق'
)
REF_WORDS = (
    'slide|slides|page|pages|pg\\.?|pp\\.?|p\\.|folie|seite|página|pág\\.?|pagina|pág|'
    'diapositiva|شريحة|الشريحة|صفحة|الصفحة|fig\\.?|figure|figura|abbildung|abb\\.?|'
    'table|tabla|tabelle|tbl\\.?|chapter|kapitel|capítulo|capitulo|section|sektion|'
    'sección|seccion|step|schritt|paso|etapa|part|teil|parte|question|frage|pregunta|'
    'سؤال|item|punkt|punto|عنصر|no\\.?|nr\\.?|number|nummer|número|numero|رقم|'
    'version|release|level|stufe|nivel|room|raum|sala|suite|gate|platform|track|band|'
    'vol\\.?|issue|ausgabe|edition|edición|year|jahr|año|سنة|عام'
)
VERSION_WORDS = (
    'version|versión|version|versão|versione|versie|wersja|verze|ver\\.?|release|v|'
    'python|node\\.js|node|ios|android|macos|windows|chrome|firefox|safari|excel|word|'
    'php|java|postgresql|postgres|bun|react|supabase'
)
CODE_WORDS = (
    'iso|din|en|iec|ieee|rfc|html|css|http|https|utf|sha|aes|tls|ssl|usb|hdmi|'
    'h\\.?264|mp3|mp4|pdf|png|jpg'
)

_EN_UNITS = {
    'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6,
    'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12,
    'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17,
    'eighteen': 18, 'nineteen': 19,
}
_EN_TENS = {
    'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60,
    'seventy': 70, 'eighty': 80, 'ninety': 90,
}
_EN_SCALES = {'hundred': 100, 'thousand': 1000, 'million': 10**6,
              'billion': 10**9, 'trillion': 10**12}
_WORD_TOKEN_RE = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")


def normalize_digits(text):
    """Turn Arabic-Indic digits and separators into ASCII forms of the same length."""
    out = []
    for ch in str(text):
        code = ord(ch)
        if 0x0660 <= code <= 0x0669:
            ch = chr(48 + code - 0x0660)
        elif 0x06F0 <= code <= 0x06F9:
            ch = chr(48 + code - 0x06F0)
        elif ch == '\u066B':
            ch = '.'
        elif ch == '\u066C':
            ch = ','
        elif ch == '\u066A':
            ch = '%'
        elif ch in '\u00a0\u202f\u2009\u2007\u2007':
            ch = ' '
        out.append(ch)
    return ''.join(out)


def locale_seps(locale):
    primary = str(locale or 'en-US').replace('_', '-').split('-')[0].lower()
    if primary in COMMA_DECIMAL:
        return ',', '.'
    return '.', ','


def _locale_primary(locale):
    return str(locale or 'en').replace('_', '-').split('-')[0].lower()


def _interpret(numstr, decimal_char):
    cleaned = re.sub(r"[ '\u2019]", '', numstr)
    if decimal_char is None:
        digits = cleaned.replace('.', '').replace(',', '')
        if not digits.isdigit():
            return None
        return float(int(digits)), 0
    if cleaned.count(decimal_char) != 1:
        return None
    left, right = cleaned.split(decimal_char)
    left = left.replace('.', '').replace(',', '')
    right = right.replace('.', '').replace(',', '')
    if not left or not right or not left.isdigit() or not right.isdigit():
        return None
    return float(int(left) + int(right) / (10 ** len(right))), len(right)


def _token_candidates(numstr, locale='en-US'):
    dec, grp = locale_seps(locale)
    raw = re.sub(r"[ '\u2019]", '', numstr)
    dots = raw.count('.')
    commas = raw.count(',')
    options = []

    def add(decimal_char):
        got = _interpret(raw, decimal_char)
        if got and all(abs(got[0] - v) > 1e-12 or got[1] != d for v, d, _ in options):
            options.append((got[0], got[1], 1))

    if dots and commas:
        add('.' if raw.rfind('.') > raw.rfind(',') else ',')
        if all(len(part) == 3 for part in re.split(r'[.,]', raw)[1:]):
            add(None)
    elif dots or commas:
        ch = '.' if dots else ','
        count = dots or commas
        parts = raw.split(ch)
        if count > 1:
            if all(len(part) == 3 for part in parts[1:]):
                add(None)
            else:
                add(ch)
        else:
            left, right = parts
            if ch == dec:
                add(ch)
                if len(right) == 3 and left != '0':
                    add(None)
            elif ch == grp:
                if len(right) == 3 and left != '0':
                    add(None)
                    add(ch)
                else:
                    add(ch)
            else:
                if len(right) == 3 and left != '0':
                    add(None)
                    add(ch)
                else:
                    add(ch)
    else:
        if raw.isdigit():
            options.append((float(int(raw)), 0, 1))
    return options or [(None, None, None)]


def parse_number_info(text, locale='en-US'):
    """Parse the first number in text by value. Returns (value, decimals, scale) or None."""
    if isinstance(text, bool) or text is None:
        return None
    if isinstance(text, (int, float)):
        return (float(text), _float_decimals(text), 1)
    norm = normalize_digits(text)
    match = TOKEN_RE.search(norm)
    if match:
        num = match.group('num')
        found = _token_candidates(num, locale)
        if found and found[0][0] is not None:
            value, decimals, scale = found[0]
            if match.group('sign') in ('-', '\u2212'):
                value = -value
            suffix = SUFFIX_RE.match(norm[match.end():])
            if suffix:
                mult = SCALES.get(suffix.group('word').lower())
                if mult:
                    value *= mult
                    scale *= mult
            return value, decimals, scale
    words = find_english_words(norm)
    if words:
        first = words[0]
        return float(first['value']), 0, 1
    return None


def _float_decimals(value):
    if isinstance(value, int):
        return 0
    text = repr(float(value))
    if 'e' in text or 'E' in text:
        return 0
    return len(text.split('.')[1].rstrip('0')) if '.' in text else 0


def token_candidates(text, locale='en-US'):
    """All reasonable numeric readings of a value, so 9.000 fits 9 and 9000.

    The sign, bidi direction marks and a scale word such as billion are kept.
    """
    if isinstance(text, bool) or text is None:
        return []
    if isinstance(text, (int, float)):
        return [(float(text), _float_decimals(text), 1)]
    norm = normalize_digits(text)
    match = TOKEN_RE.search(norm)
    if match:
        found = [c for c in _token_candidates(match.group('num'), locale)
                 if c[0] is not None]
        if match.group('sign') in ('-', '\u2212'):
            found = [(-value, dec, scale) for value, dec, scale in found]
        suffix = SUFFIX_RE.match(norm[match.end():])
        if suffix:
            mult = SCALES.get(suffix.group('word').lower())
            if mult:
                found = [(value * mult, dec, scale * mult)
                         for value, dec, scale in found]
        return found
    words = find_english_words(norm)
    if words:
        return [(float(words[0]['value']), 0, 1)]
    return []


def number_tokens(text, locale='en-US'):
    """Every numeric token in text, including years and small integers."""
    if not isinstance(text, str) or not text:
        return []
    norm = normalize_digits(text)
    out = []
    for match in TOKEN_RE.finditer(norm):
        found = [c for c in _token_candidates(match.group('num'), locale)
                 if c[0] is not None]
        if not found:
            continue
        value, decimals, scale = found[0]
        sign = -1 if match.group('sign') in ('-', '\u2212') else 1
        if sign < 0:
            value = -value
            found = [(-v, d, s) for v, d, s in found]
        end = match.end()
        suffix = SUFFIX_RE.match(norm[end:])
        if suffix:
            mult = SCALES.get(suffix.group('word').lower())
            if mult:
                value *= mult
                scale *= mult
                found = [(v * mult, d, s * mult) for v, d, s in found]
                end += suffix.end()
        raw = text[match.start():end].strip() or norm[match.start():end].strip()
        out.append({'raw': raw, 'value': value, 'decimals': decimals,
                    'scale': scale, 'candidates': found})
    return out


def digit_systems(text):
    """Return the digit systems ('arabic', 'latin') present in text."""
    found = set()
    if not isinstance(text, str):
        return found
    for ch in text:
        code = ord(ch)
        if 0x0660 <= code <= 0x0669 or 0x06F0 <= code <= 0x06F9:
            found.add('arabic')
        elif 0x30 <= code <= 0x39:
            found.add('latin')
    return found


def _tolerance(decimals, scale):
    scale = scale or 1
    return 0.5 * (10 ** (-max(0, decimals))) * scale + 1e-9


def candidate_matches(cand, target):
    value, decimals, scale = cand
    return abs(value - target) <= _tolerance(decimals, scale)


def candidates_match(candidates, target):
    return any(candidate_matches(c, target) for c in candidates)


def decimals_of(value):
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return 0
    if isinstance(value, float):
        return _float_decimals(value)
    info = parse_number_info(value)
    return info[1] if info else 0


def values_close(a, b, decimals=None):
    if decimals is None:
        decimals = max(decimals_of(a), decimals_of(b))
    return abs(a - b) <= _tolerance(decimals, 1)


def _ignored_spans(text):
    spans = []

    def add(pattern, flags=re.IGNORECASE):
        for m in re.finditer(pattern, text, flags):
            spans.append((m.start(), m.end()))

    add(r'https?://\S+|www\.\S+')
    add(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
    add(r'(?<![\d.])\d{1,2}:\d{2}(?::\d{2})?(?:\s?(?:am|pm|a\.m\.|p\.m\.))?(?![\d])')
    add(r'\b\d{1,2}[hH]\d{2}\b')
    add(r'\b\d{1,2}\.\d{2}\s?(?:Uhr|h)\b')
    add(r'\b\d{1,2}\s?(?:am|pm|a\.m\.|p\.m\.)\b')
    add(r'\b\d{1,2}\s?(?:Uhr|h)\b')
    add(r'\b24\s*/\s*7\b')
    add(r'\b\d{1,4}[./-]\d{1,2}[./-]\d{1,4}\b')
    add(r'\b\d{1,2}\.\d{1,2}\.(?!\d)')
    add(r'\b\d{1,2}\.\s+(?:' + MONTHS + r')\b')
    add(r'\b\d{1,2}\.?\s+(?:de\s+)?(?:' + MONTHS + r')(?:\s+\d{4})?\b')
    add(r'\b(?:' + MONTHS + r')\s+\d{1,2}(?:,?\s+\d{4})?\b')
    add(r'(?<!\d)(?<![.,]\d)\b(?:19|20)\d{2}\b(?!\d|[.,]\d)')
    add(r'\b\d{4}\s*(?:BC|BCE|AD|CE)\b')
    add(r'\b[vV]?\d+(?:\.\d+){2,}(?:[-+][0-9A-Za-z.-]+)?\b')
    add(r'\b[vV]\d+(?:\.\d+)*\b')
    add(r'\b(?:' + VERSION_WORDS + r')\s+\d+(?:\.\d+)*\b')
    add(r'\b(?:' + CODE_WORDS + r')\s*-?\s*\d+(?:\.\d+)*\b')
    add(r'\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b')
    add(r'\b[A-Z]{2,}-\d+\b')
    add(r'\b\d+(?:st|nd|rd|th|er|ère|ere|e|ème|eme|º|ª|°)\b')
    add(r'\b\d+\.\s*[ºª°]')
    add(r'\b\d+\.(?=\s*(?:Platz|Kapitel|Seite|Stock|Rang|Klasse|Runde|Woche|'
        r'Jahrhundert|Jahr)\b)')
    add(r'#\s*\d+')
    add(r'\b\d+\s+of\s+\d+\b')
    add(r'\b\d+\s+out\s+of\s+\d+\b')
    add(r'\b(?:week|wk|woche|kw|semaine|sem\.?|semana|أسبوع|الأسبوع)\s*\.?\s*\d{1,2}\b')
    add(r'\b(?:' + REF_WORDS + r')\s*\.?\s*#?\s*\d+(?:\.\d+)?'
        r'(?:\s*(?:of|/|von|de|من|-)\s*\d+)?')
    add(r'\b\d+[A-Za-z]?(?:\s+[\w\'’-]+){0,4}\s+(?:' + STREETS + r')(?![A-Za-z])')
    add(r'\b\d+[A-Za-z]?(?:\s+(?:bis|ter))?\s+(?:' + STREETS + r')(?![A-Za-z])')
    add(r'\b\w*(?:straße|strasse|weg|platz|allee|gasse|ring|street|road|avenue|'
        r'lane|drive|rue|calle|avenida)\s+\d+[A-Za-z]?\b')
    add(r'\b(?:' + STREETS + r')\.?\s+(?:de\s+|la\s+|le\s+|del\s+|der\s+|des\s+)?'
        r'[\w\'’-]+(?:\s+[\w\'’-]+){0,4}\s+\d+[A-Za-z]?\b')

    phone = re.compile(r'(?<![A-Za-z0-9])\+?\(?\d[\d\s().-]{5,}\d(?![A-Za-z0-9])')
    for m in phone.finditer(text):
        piece = m.group(0)
        digits = re.sub(r'\D', '', piece)
        if len(digits) < 7:
            continue
        grouped = re.fullmatch(r'\d{1,3}(?:[ ,.\u00a0\u202f]\d{3})+', piece.strip())
        if grouped:
            continue
        if re.search(r'\d{1,4}[./-]\d{1,2}[./-]\d{1,4}', piece):
            continue
        spans.append((m.start(), m.end()))
    return sorted(spans)


def _in_spans(start, end, spans):
    for a, b in spans:
        if start < b and end > a:
            return True
    return False


def _allowed_word(token):
    parts = token.lower().split('-')
    return all(p in _EN_UNITS or p in _EN_TENS or p in _EN_SCALES for p in parts)


def _phrase_value(phrase):
    value = 0
    current = 0
    seen_unit = False
    for token in re.findall(r"[A-Za-z]+", phrase.lower()):
        if token in _EN_UNITS:
            current += _EN_UNITS[token]
            seen_unit = True
        elif token in _EN_TENS:
            current += _EN_TENS[token]
            seen_unit = True
        elif token in _EN_SCALES:
            scale = _EN_SCALES[token]
            if scale == 100:
                current = (current or 1) * 100
            else:
                value += (current or 1) * scale
                current = 0
    return value + current, seen_unit


def find_english_words(text):
    """Find English number phrases such as 'nine thousand' or 'one hundred and eighty'."""
    tokens = list(_WORD_TOKEN_RE.finditer(text))
    out = []
    seq = []

    def flush():
        if not seq:
            return
        phrase = text[seq[0].start():seq[-1].end()]
        value, seen_unit = _phrase_value(phrase)
        if seen_unit and value > 0:
            out.append({'raw': phrase, 'start': seq[0].start(), 'end': seq[-1].end(),
                        'value': value, 'kind': 'word'})
        seq.clear()

    for token in tokens:
        low = token.group(0).lower()
        if seq:
            gap = text[seq[-1].end():token.start()]
            if not re.fullmatch(r'\s+', gap):
                flush()
        if low == 'and' and seq:
            seq.append(token)
        elif _allowed_word(low):
            seq.append(token)
        else:
            flush()
    flush()
    return out


def find_numbers(text, lang='en', locale='en-US', skip_small=True):
    """Return number claims in text: digits and English number words, skipping non-claims."""
    if text is None:
        return []
    norm = normalize_digits(text)
    spans = _ignored_spans(norm)
    found = []
    for match in TOKEN_RE.finditer(norm):
        if _in_spans(match.start(), match.end(), spans):
            continue
        num = match.group('num')
        candidates = _token_candidates(num, locale)
        value, decimals, scale = candidates[0]
        if value is None:
            continue
        if match.group('sign') in ('-', '\u2212'):
            value = -value
            candidates = [(-v, d, s) for v, d, s in candidates if v is not None]
        end = match.end()
        suffix = SUFFIX_RE.match(norm[end:])
        raw_end = end
        scale_word = None
        if suffix:
            scale_word = suffix.group('word')
            raw_end = end + suffix.end()
            mult = SCALES.get(scale_word.lower())
            if mult:
                value = value * mult
                scale = scale * mult
                candidates = [(v * mult, d, s * mult) for v, d, s in candidates]
        if norm[raw_end:raw_end + 1] == '%':
            raw_end += 1
        start = match.start()
        raw = text[start:raw_end].strip()
        if not raw:
            raw = norm[start:raw_end].strip()
        if skip_small and scale_word is None and all(
                c[0] == int(c[0]) and abs(c[0]) <= 12 for c in candidates):
            continue
        found.append({
            'raw': raw, 'start': start, 'end': raw_end, 'value': value,
            'decimals': decimals, 'scale': scale, 'candidates': candidates,
            'kind': 'number',
        })
    for item in find_english_words(norm):
        if _in_spans(item['start'], item['end'], spans):
            continue
        value = item['value']
        if skip_small and value <= 12:
            continue
        raw = text[item['start']:item['end']].strip() or norm[item['start']:item['end']]
        found.append({
            'raw': raw, 'start': item['start'], 'end': item['end'],
            'value': float(value), 'decimals': 0, 'scale': 1,
            'candidates': [(float(value), 0, 1)], 'kind': 'word',
        })
    found.sort(key=lambda item: item['start'])
    return found


class CalcError(Exception):
    pass


def evaluate_calc(expr, values, names=None):
    """Evaluate a fact calc expression with {{fact}} references. Raises CalcError.

    names optionally maps a bare variable name (such as x) to its number.
    """
    def replace_ref(match):
        key = match.group(1)
        if key not in values:
            raise CalcError(f'The formula uses {{{{{key}}}}}, but there is no number for it.')
        return repr(float(values[key]))

    source = REF_RE.sub(replace_ref, str(expr or '')).strip()
    if not source:
        raise CalcError('The formula is empty.')
    try:
        tree = ast.parse(source, mode='eval')
    except SyntaxError:
        raise CalcError(f'The formula "{expr}" is not valid arithmetic.')

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise CalcError(f'The formula "{expr}" must use numbers only.')
            return float(node.value)
        if isinstance(node, ast.Name):
            if names and node.id in names:
                return float(names[node.id])
            raise CalcError(f'The formula "{expr}" uses an unknown name "{node.id}".')
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = walk(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise CalcError('The formula divides by zero.')
                return left / right
            if isinstance(node.op, ast.Mod):
                if right == 0:
                    raise CalcError('The formula divides by zero.')
                return left % right
            if isinstance(node.op, ast.Pow):
                return left ** right
        raise CalcError(f'The formula "{expr}" must use +, -, * and / only.')

    try:
        result = walk(tree)
    except (OverflowError, ZeroDivisionError):
        raise CalcError(f'The formula "{expr}" cannot be worked out.')
    if not math.isfinite(result):
        raise CalcError(f'The formula "{expr}" cannot be worked out.')
    return result
