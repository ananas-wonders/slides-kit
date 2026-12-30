"""Languages the kit can speak: direction, digits, quotes, quiz letters and words.

The data lives in languages.json (all translations are unreviewed by a native
speaker, reviewed is False). COVERAGE holds the character ranges of every font
family in styles/*/fonts, grouped by style and script. build_coverage reads them
from the font files:

    python scripts/kit/languages.py > /tmp/coverage.json

and tests/unit/test_fonts.py checks the table against the font files.
"""
import json
from pathlib import Path

_DATA = json.loads(Path(__file__).with_name('languages.json').read_text(encoding='utf-8'))
LANGUAGE_CODES = tuple(_DATA['language_codes'])
COVERAGE = _DATA['coverage']
LANGUAGES = _DATA['languages']

DEFAULT_LOCALES = {
    'ar': 'ar-EG', 'de': 'de-DE', 'en': 'en-US', 'es': 'es-ES', 'fr': 'fr-FR',
    'it': 'it-IT', 'nl': 'nl-NL', 'pl': 'pl-PL', 'pt': 'pt-PT', 'tr': 'tr-TR',
}
ARABIC_DIGITS = '٠١٢٣٤٥٦٧٨٩'
_DIGIT_TRANS = str.maketrans('0123456789', ARABIC_DIGITS)


def normalize(code):
    """Return the base language code: 'ar-EG' -> 'ar'."""
    if not isinstance(code, str):
        return ''
    code = code.strip().lower().replace('_', '-')
    return code.split('-')[0] if code else ''


def info(code):
    """Return the language entry for a code or locale, or None when unknown."""
    return LANGUAGES.get(normalize(code))


def locale_for(deck):
    """Return the one locale string used by engine, lint, notes and reader.

    An explicit locale wins. Without one, the language's default locale is
    used (ar gives ar-EG) and the deck's digits choice adds -u-nu-latn/-u-nu-arab.
    """
    if isinstance(deck, str):
        deck = {'lang': deck}
    if not isinstance(deck, dict):
        return 'en-US'
    raw = deck.get('locale')
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    lang = deck.get('lang')
    base = 'en-US'
    if isinstance(lang, str) and lang.strip():
        code = lang.strip()
        primary = normalize(code)
        base = code if '-' in code else DEFAULT_LOCALES.get(primary, code)
    digits = deck.get('digits')
    if digits == 'latin' and '-u-nu-' not in base:
        base += '-u-nu-latn'
    elif (digits == 'arabic' and '-u-nu-' not in base
          and not normalize(base) == 'ar'):
        base += '-u-nu-arab'
    return base


def numbering_system(deck):
    """Return 'arabic' when the deck's locale writes Arabic-Indic digits, else 'latin'."""
    locale = locale_for(deck)
    low = locale.lower()
    if '-u-nu-latn' in low:
        return 'latin'
    if '-u-nu-arab' in low:
        return 'arabic'
    entry = info(locale)
    if entry and str(entry.get('digits', '')).startswith('٠'):
        return 'arabic'
    if isinstance(deck, dict):
        entry = info(deck.get('lang'))
        if entry and str(entry.get('digits', '')).startswith('٠'):
            return 'arabic'
    return 'latin'


def localize_digits(text, deck):
    """Write the digits the deck's locale uses into every ASCII digit in text."""
    text = str(text if text is not None else '')
    if numbering_system(deck) != 'arabic':
        return text
    return text.translate(_DIGIT_TRANS)


def deck_word(deck, key, default=None):
    """A word from deck.words, else the language table, else default."""
    if isinstance(deck, dict) and isinstance(deck.get('words'), dict):
        value = deck['words'].get(key)
        if value not in (None, ''):
            return str(value)
    if isinstance(deck, dict):
        entry = info(deck.get('lang')) or info(deck.get('locale'))
        if entry and isinstance(entry.get('words'), dict):
            value = entry['words'].get(key)
            if value not in (None, ''):
                return str(value)
    return default


def for_deck(deck):
    """Return a deck copy with dir, locale and words filled from its language.

    The deck keeps any dir, locale and word it sets itself; missing values come
    from the language table. The entry's digits, quotes and quiz letters travel
    with the deck for the engine and the fonts.
    """
    if not isinstance(deck, dict):
        return deck
    entry = info(deck.get('lang'))
    out = dict(deck)
    out['locale'] = locale_for(deck)
    if not entry:
        return out
    if not out.get('dir'):
        out['dir'] = entry['dir']
    own = out.get('words') if isinstance(out.get('words'), dict) else {}
    words = dict(entry['words'])
    words.update(own)
    if out.get('words') != words:
        out['words'] = words
    return out


def parse_ranges(spec):
    """Turn a range string like '0020-007E,00A0' into (start, end) pairs."""
    ranges = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            ranges.append((int(a, 16), int(b, 16)))
        else:
            ranges.append((int(part, 16), int(part, 16)))
    return ranges


def build_coverage(root):
    """Read every style font file and return the COVERAGE dict (needs fontTools)."""
    from fontTools.ttLib import TTFont

    def ranges_for(codepoints):
        ranges = []
        for cp in sorted(codepoints):
            if ranges and cp == ranges[-1][1] + 1:
                ranges[-1][1] = cp
            else:
                ranges.append([cp, cp])
        return ','.join(f'{a:04X}-{b:04X}' if a != b else f'{a:04X}' for a, b in ranges)

    out = {}
    for style_dir in sorted((root / 'styles').glob('*/fonts')):
        style = style_dir.parent.name
        latin = {}
        fonts = json.loads((style_dir / 'fonts.json').read_text(encoding='utf-8'))
        for item in fonts:
            chars = latin.setdefault(item['family'], set())
            for key in ('file', 'ext'):
                if item.get(key):
                    chars.update(TTFont(style_dir / item[key]).getBestCmap())
        arabic = {}
        scripts = style_dir / 'scripts.json'
        if scripts.exists():
            data = json.loads(scripts.read_text(encoding='utf-8'))
            for script, entries in data.items():
                if script != 'arabic':
                    continue
                for item in entries:
                    arabic.setdefault(item['family'], set()).update(
                        TTFont(style_dir / item['file']).getBestCmap())
        out[style] = {
            'latin': {family: ranges_for(cps) for family, cps in latin.items()},
            'arabic': {family: ranges_for(cps) for family, cps in arabic.items()},
        }
    return out


if __name__ == '__main__':
    root = Path(__file__).resolve().parent.parent.parent
    print(json.dumps(build_coverage(root), indent=4, ensure_ascii=False))
