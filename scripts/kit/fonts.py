"""Embed a style's fonts, cut down to the characters the deck uses."""
import base64
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

from . import languages
from .errors import KitError, read_json

KIT = Path(__file__).resolve().parent.parent.parent
_WHOLE_FONTS_NOTE_SHOWN = False

# Fonts whose licence header reserves a name may not keep that name once
# their file changes (a subset is a changed font). CSS and the name table use
# these neutral families instead; style files keep their own text.
NEUTRAL_FAMILIES = {
    'IBM Plex Sans Condensed': 'Kit Sans Condensed',
    'IBM Plex Sans Arabic': 'Kit Sans Arabic',
}
NEUTRAL_POSTSCRIPT = {
    'IBMPlexSansCond': 'KitSansCond',
    'IBMPlexSansArabic': 'KitSansArabic',
}

ARABIC_RANGES = (
    (0x0600, 0x06FF), (0x0750, 0x077F), (0x0870, 0x08FF),
    (0xFB50, 0xFDFF), (0xFE70, 0xFEFF),
)
# Digits of the numeral systems a reader may see in a slide or a widget.
DIGIT_RANGES = (
    (0x0030, 0x0039), (0x0660, 0x0669), (0x06F0, 0x06F9),
    (0x0966, 0x096F), (0x09E6, 0x09EF), (0x0A66, 0x0A6F),
    (0x0AE6, 0x0AEF), (0x0B66, 0x0B6F), (0x0BE6, 0x0BEF),
    (0x0C66, 0x0C6F), (0x0CE6, 0x0CEF), (0x0D66, 0x0D6F),
    (0x0E50, 0x0E59), (0x0ED0, 0x0ED9), (0x0F20, 0x0F29),
    (0x1040, 0x1049), (0x17E0, 0x17E9), (0x1810, 0x1819),
    (0x1B50, 0x1B59), (0xFF10, 0xFF19),
)
DIGITS = ''.join(chr(cp) for a, b in DIGIT_RANGES for cp in range(a, b + 1))
# Punctuation, spaces and signs the engine or a locale can put on a slide.
EXTRA_PUNCT = (
    '«»‹›‚„“”‘’‐‑‒–—―…•·×÷±−′″'
    '\u00a0\u2009\u200a\u202f\u2026\u2212\u2215\u066a\u066b\u066c'
    '\u060c\u061b\u061f\u0640\u200c\u200d'
    '€£¥¢©®™°ªº¡¿'
)
ASCII_PRINTABLE = ''.join(chr(cp) for cp in range(32, 127))
SAMPLE_CHARS = ASCII_PRINTABLE + DIGITS + EXTRA_PUNCT


def _note_whole_fonts(missing):
    """Say once why fonts are embedded whole, and how to install the tools."""
    global _WHOLE_FONTS_NOTE_SHOWN
    if _WHOLE_FONTS_NOTE_SHOWN:
        return
    _WHOLE_FONTS_NOTE_SHOWN = True
    names = ' and '.join(name for name, _ in missing)
    pip_names = ' '.join(pip for _, pip in missing)
    verb = 'is' if len(missing) == 1 else 'are'
    print(f'Note: building with whole fonts because {names} {verb} not installed.\n'
          f'Install for this Python to make files smaller:\n'
          f'  {sys.executable} -m pip install {pip_names}', file=sys.stderr)


def _font_tools():
    """Return (subset, TTFont) when fontTools and brotli are usable, else None."""
    missing = []
    subset = TTFont = None
    try:
        from fontTools import subset as subset_module
        from fontTools.ttLib import TTFont as font_class
        subset, TTFont = subset_module, font_class
    except ImportError:
        missing.append(('fontTools', 'fonttools'))
    try:
        import brotli  # noqa: F401
    except ImportError:
        missing.append(('brotli', 'brotli'))
    if missing:
        _note_whole_fonts(missing)
        return None, None
    return subset, TTFont


def neutral_family(name):
    """Return the family name used in the built page for a font."""
    return NEUTRAL_FAMILIES.get(name, name)


def neutral_css(css):
    """Rewrite reserved family names in a style stylesheet for the built page."""
    for old, new in NEUTRAL_FAMILIES.items():
        css = css.replace(old, new)
    return css


def _rename_font(font, original):
    """Give a modified font a neutral family name in every name record."""
    neutral = NEUTRAL_FAMILIES[original]
    replacements = [(original, neutral)] + list(NEUTRAL_POSTSCRIPT.items())
    for record in font['name'].names:
        try:
            value = record.toUnicode()
        except Exception:
            continue
        changed = value
        for old, new in replacements:
            changed = changed.replace(old, new)
        if changed != value:
            record.string = changed


def is_arabic_letter(ch):
    """True for a letter written with the Arabic script (not digits or marks)."""
    cp = ord(ch)
    if not any(a <= cp <= b for a, b in ARABIC_RANGES):
        return False
    return unicodedata.category(ch).startswith('L')


def has_arabic_letters(text):
    return any(is_arabic_letter(ch) for ch in text)


def _source_has_arabic(data, text):
    if has_arabic_letters(text):
        return True
    if not data:
        return False
    strings = []
    _all_strings(data.get('deck'), strings)
    _all_strings(data.get('facts'), strings)
    _all_strings(data.get('custom_js'), strings)
    return any(has_arabic_letters(value) for value in strings)


def _arabic_candidates(chars):
    extra = '\u200c\u200d'
    return {ch for ch in set(chars) | set(extra)
            if any(a <= ord(ch) <= b for a, b in ARABIC_RANGES)
            or ch in extra}


def _all_strings(value, out):
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            _all_strings(item, out)
    elif isinstance(value, list):
        for item in value:
            _all_strings(item, out)


def _style_files(style):
    """Characters the kit's own code and the style's drawings can put on screen."""
    files = []
    for folder, pattern in (('engine', 'src/*.js'), ('engine', 'css/*.css')):
        path = KIT / folder
        if path.is_dir():
            files.extend(sorted(path.glob(pattern)))
    style_js = KIT / 'styles' / style / 'style.js'
    if style_js.is_file():
        files.append(style_js)
    chars = set()
    for path in files:
        try:
            text = path.read_text(encoding='utf-8')
        except OSError:
            continue
        chars.update(ch for ch in text if ord(ch) > 126)
    return chars


def _deck_info(text):
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict) and isinstance(data.get('deck'), dict):
        return data
    return None


def _decomposition_chars(chars):
    """Canonical parts and partial forms a font may use to shape a character."""
    out = set()
    for ch in chars:
        if ord(ch) < 0x80:
            continue
        nfd = unicodedata.normalize('NFD', ch)
        if nfd == ch:
            continue
        out.update(nfd)
        acc = nfd[0]
        for mark in nfd[1:]:
            acc = unicodedata.normalize('NFC', acc + mark)
            out.update(acc)
    return out


def _wanted_chars(style, text):
    """Every character the page can show, including words and widget values."""
    chars = set(text) | set(SAMPLE_CHARS) | _style_files(style)
    data = _deck_info(text)
    if data:
        deck = data['deck']
        strings = []
        _all_strings(deck, strings)
        _all_strings(data.get('facts', {}), strings)
        custom = data.get('custom_js')
        if isinstance(custom, str):
            strings.append(custom)
        entry = languages.info(deck.get('lang'))
        if entry:
            chars.update(entry.get('digits', ''))
            chars.update(entry.get('quotes', ''))
            chars.update(entry.get('quiz', ''))
            for word in entry.get('words', {}).values():
                if isinstance(word, str):
                    strings.append(word)
        words = deck.get('words')
        if isinstance(words, dict):
            _all_strings(words, strings)
        for value in strings:
            chars.update(value)
            for ch in value:
                if ch.isalpha():
                    chars.update(ch.upper())
                    chars.update(ch.lower())
        chars.update(text.upper())
    for ch in list(chars):
        if ch.isalpha():
            chars.update(ch.upper())
            chars.update(ch.lower())
    if data:
        lang = str(data['deck'].get('lang', '')).lower()
        if lang.startswith('tr'):
            chars.update('İı')
        if lang.startswith('de'):
            chars.update('ßẞ')
    chars |= _decomposition_chars(chars)
    return chars


def _family_ranges(style, group):
    groups = languages.COVERAGE.get(style, {})
    return groups.get(group, {})


def _covered_ranges(style, arabic=True, latin_families=None, arabic_families=None):
    ranges = []
    for family, spec in _family_ranges(style, 'latin').items():
        if latin_families is None or family in latin_families:
            ranges.extend(languages.parse_ranges(spec))
    if arabic:
        for family, spec in _family_ranges(style, 'arabic').items():
            if arabic_families is None or family in arabic_families:
                ranges.extend(languages.parse_ranges(spec))
    return ranges


def _in_ranges(cp, ranges):
    return any(a <= cp <= b for a, b in ranges)


def _family_letters(spec):
    """Letters and marks in a coverage range string, sorted by codepoint."""
    chars = []
    for a, b in languages.parse_ranges(spec):
        for cp in range(a, b + 1):
            ch = chr(cp)
            if unicodedata.category(ch)[0] in 'LM':
                chars.append(ch)
    return ''.join(sorted(set(chars), key=ord))


def _face(font, raw, rng=''):
    style_part = font.get('extra', '')
    family = neutral_family(font['family'])
    encoded = base64.b64encode(raw).decode()
    return (
        f"@font-face{{font-family:'{family}';font-style:{font.get('style', 'normal')};"
        f"font-weight:{font['weight']};{style_part}{rng}font-display:block;"
        f"src:url(data:font/woff2;base64,{encoded}) format('woff2')}}"
    )


def _embedded_letters(chars):
    return ''.join(sorted(
        {ch for ch in chars if unicodedata.category(ch)[0] in 'LM'}, key=ord))


def _family_letters_table(folder, original):
    """Letters in a family's whole font files, from the coverage table."""
    style = folder.parent.name
    groups = languages.COVERAGE.get(style, {})
    for group in ('latin', 'arabic'):
        spec = groups.get(group, {}).get(original)
        if spec:
            return set(_family_letters(spec))
    return set()


def _add_latin_faces(folder, fonts, chars, subset, TTFont, out, letters_by_family):
    for font in fonts:
        left = set(chars)
        ext = font.get('ext')
        original = font['family']
        mapped = neutral_family(original)
        for file in filter(None, (font['file'], ext)):
            try:
                raw = (folder / file).read_bytes()
            except OSError as error:
                raise KitError(f'Could not read font file {folder / file}: '
                               f'{error.strerror or error}') from None
            if not subset:       # no fontTools: embed whole files, only the size changes
                rng = ('unicode-range:U+0100-02FF,U+1E00-1EFF,U+20A0-20AB,U+20AD-20CF;'
                       if file == ext else '')
                out.append(_face(font, raw, rng))
                letters_by_family.setdefault(mapped, set()).update(
                    _family_letters_table(folder, original))
                continue
            font_obj = TTFont(io.BytesIO(raw), recalcTimestamp=False)
            cmap = font_obj.getBestCmap()
            have = {c for c in left if ord(c) in cmap}
            left -= have
            letters_by_family.setdefault(mapped, set()).update(_embedded_letters(have))
            if not have:
                continue
            if original in NEUTRAL_FAMILIES:
                _rename_font(font_obj, original)
            ok = subset.Options()
            ok.flavor = 'woff2'
            ok.layout_features = ['*']
            ok.layout_closure = True
            ok.notdef_outline = True
            ok.name_IDs = ['*']
            cut = subset.Subsetter(ok)
            cut.populate(unicodes=[ord(c) for c in sorted(have)])
            cut.subset(font_obj)
            font_obj.flavor = 'woff2'
            buf = io.BytesIO()
            font_obj.save(buf)
            rng = ('unicode-range:' + ','.join(f'U+{ord(c):X}' for c in sorted(have)) + ';'
                   if file == ext else '')
            out.append(_face(font, buf.getvalue(), rng))


def _add_arabic_faces(folder, scripts, chars, subset, TTFont, out, letters_by_family,
                      arabic_included):
    arabic = scripts.get('arabic') if isinstance(scripts, dict) else None
    if not arabic or not arabic_included:
        return
    candidates = _arabic_candidates(chars)
    for font in arabic:
        try:
            raw = (folder / font['file']).read_bytes()
        except OSError as error:
            raise KitError(f'Could not read font file {folder / font["file"]}: '
                           f'{error.strerror or error}') from None
        mapped = neutral_family(font['family'])
        rng = 'unicode-range:' + font['range'] + ';'
        if not subset:
            out.append(_face(font, raw, rng))
            letters_by_family.setdefault(mapped, set()).update(
                _family_letters_table(folder, font['family']))
            continue
        font_obj = TTFont(io.BytesIO(raw), recalcTimestamp=False)
        cmap = font_obj.getBestCmap()
        have = {c for c in candidates if ord(c) in cmap}
        if not have:
            continue
        letters_by_family.setdefault(mapped, set()).update(_embedded_letters(have))
        if font['family'] in NEUTRAL_FAMILIES:
            _rename_font(font_obj, font['family'])
        ok = subset.Options()
        ok.flavor = 'woff2'
        ok.layout_features = ['*']
        ok.layout_closure = True
        ok.notdef_outline = True
        ok.name_IDs = ['*']
        cut = subset.Subsetter(ok)
        cut.populate(unicodes=[ord(c) for c in sorted(have)])
        cut.subset(font_obj)
        font_obj.flavor = 'woff2'
        buf = io.BytesIO()
        font_obj.save(buf)
        out.append(_face(font, buf.getvalue(), rng))


def _locations(text):
    """Return [(label, text)] for every place a person can see deck text."""
    data = _deck_info(text)
    if not data or not isinstance(data.get('deck'), dict):
        return [('deck', str(text))]
    deck = data['deck']
    facts = data.get('facts') if isinstance(data.get('facts'), dict) else {}
    found = []
    slides = []
    for k, section in enumerate(deck.get('sections') or []):
        if not isinstance(section, dict):
            continue
        for slide in section.get('slides') or []:
            if isinstance(slide, dict):
                slides.append((slide, False))
    for slide in deck.get('backup') or []:
        if isinstance(slide, dict):
            slides.append((slide, True))
    first = None
    for slide, backup in slides:
        if not backup and slide.get('type') == 'cover':
            first = slide
            break
    if first is None and slides:
        first = slides[0][0]
    def label(slide, backup=False, number=None):
        sid = slide.get('id') if isinstance(slide, dict) else None
        if isinstance(sid, str) and sid:
            return f'slide {sid}' if not backup else f'backup slide {sid}'
        if backup:
            return f'backup slide {number}'
        return f'slide {number}'
    cover_label = label(first) if first else 'deck title'
    deck_strings = []
    _all_strings(deck.get('title'), deck_strings)
    _all_strings(deck.get('subtitle'), deck_strings)
    _all_strings(deck.get('event'), deck_strings)
    _all_strings(deck.get('names'), deck_strings)
    found.append((cover_label, ' '.join(deck_strings)))
    for k, section in enumerate(deck.get('sections') or []):
        if not isinstance(section, dict):
            continue
        sec_strings = []
        _all_strings(section.get('title'), sec_strings)
        _all_strings(section.get('speaker'), sec_strings)
        _all_strings(section.get('handover_line'), sec_strings)
        _all_strings(section.get('handover'), sec_strings)
        _all_strings(section.get('short'), sec_strings)
        sec_name = str(section.get('title') or f'section {k + 1}')
        found.append((f'section {sec_name}', ' '.join(sec_strings)))
        for j, slide in enumerate(section.get('slides') or []):
            if not isinstance(slide, dict):
                continue
            number = None
            for idx, (other, _) in enumerate(slides):
                if other is slide:
                    number = idx + 1
                    break
            slide_strings = []
            _all_strings(slide, slide_strings)
            joined = ' '.join(slide_strings)
            for key in set(re.findall(r'\{\{([\w-]+)\}\}', joined)):
                fact = facts.get(key)
                if isinstance(fact, dict):
                    for field in ('show', 'value', 'claim'):
                        if isinstance(fact.get(field), str):
                            joined += ' ' + fact[field]
            found.append((label(slide, False, number), joined))
    for j, slide in enumerate(deck.get('backup') or []):
        if not isinstance(slide, dict):
            continue
        slide_strings = []
        _all_strings(slide, slide_strings)
        joined = ' '.join(slide_strings)
        for key in set(re.findall(r'\{\{([\w-]+)\}\}', joined)):
            fact = facts.get(key)
            if isinstance(fact, dict):
                for field in ('show', 'value', 'claim'):
                    if isinstance(fact.get(field), str):
                        joined += ' ' + fact[field]
        found.append((label(slide, True, j + 1), joined))
    words = deck.get('words')
    if isinstance(words, dict) and words:
        by_type = {}
        for slide, backup in slides:
            if not backup:
                by_type.setdefault(slide.get('type'), []).append(slide)
        mapping = {
            'question': 'quiz', 'answer': 'quiz', 'sec': 'quiz',
            'hands': 'vote', 'example': 'vote', 'tie': 'vote', 'novotes': 'vote',
            'thanks': 'thanks', 'next': 'section',
            'start': 'break', 'pause': 'break', 'resume': 'break', 'again': 'break',
            'plus': 'break', 'back': 'break', 'ready': 'break', 'running': 'break',
            'paused': 'break', 'done': 'break', 'time': 'break',
        }
        for key, value in words.items():
            if not isinstance(value, str) or not value:
                continue
            target = mapping.get(key)
            targets = by_type.get(target) if target else None
            if not targets:
                found.append(('interface', value))
                continue
            for slide in targets:
                number = next((i + 1 for i, (other, _) in enumerate(slides)
                               if other is slide), None)
                found.append((label(slide, False, number), value))
    qa_strings = []
    _all_strings(deck.get('qa'), qa_strings)
    if qa_strings:
        found.append(('Q&A', ' '.join(qa_strings)))
    custom = data.get('custom_js')
    if isinstance(custom, str) and custom:
        found.append(('custom.js', custom))
    return found


def _is_emoji(ch):
    cp = ord(ch)
    if 0x1F000 <= cp <= 0x1FAFF or 0x1F1E6 <= cp <= 0x1F1FF:
        return True
    if 0x1F3FB <= cp <= 0x1F3FF:
        return True
    if cp in (0x2713, 0x2714, 0x2715, 0x2716, 0x2717, 0x2718,
              0x2605, 0x2606):
        return False
    return 0x2600 <= cp <= 0x27BF


def _script_name(ch):
    cp = ord(ch)
    ranges = (
        (0x0041, 0x024F, 'Latin'), (0x1E00, 0x1EFF, 'Latin'),
        (0x2C60, 0x2C7F, 'Latin'), (0xA720, 0xA7FF, 'Latin'),
        (0x0370, 0x03FF, 'Greek'), (0x1F00, 0x1FFF, 'Greek'),
        (0x0400, 0x052F, 'Cyrillic'), (0x2DE0, 0x2DFF, 'Cyrillic'),
        (0x0590, 0x05FF, 'Hebrew'), (0xFB1D, 0xFB4F, 'Hebrew'),
        (0x0900, 0x097F, 'Devanagari'), (0x0980, 0x09FF, 'Bengali'),
        (0x0E00, 0x0E7F, 'Thai'), (0x3040, 0x30FF, 'Japanese'),
        (0x4E00, 0x9FFF, 'Chinese'), (0x3400, 0x4DBF, 'Chinese'),
        (0xAC00, 0xD7AF, 'Korean'), (0x1100, 0x11FF, 'Korean'),
        (0x0530, 0x058F, 'Armenian'), (0x10A0, 0x10FF, 'Georgian'),
    )
    for a, b, name in ranges:
        if a <= cp <= b:
            return name
    for a, b in ARABIC_RANGES:
        if a <= cp <= b:
            return 'Arabic'
    try:
        return unicodedata.name(ch).split()[0].title()
    except ValueError:
        return 'unknown'


def _char_name(ch):
    try:
        return unicodedata.name(ch).lower()
    except ValueError:
        return 'symbol'


def _warn_missing(style, text, arabic_included, latin_families=None,
                  arabic_families=None):
    """Say what the style's fonts cannot show, with the slide where it appears."""
    ranges = _covered_ranges(style, arabic=arabic_included,
                             latin_families=latin_families,
                             arabic_families=arabic_families)
    letters = {}
    symbols = {}
    emoji = {}

    def remember(bucket, ch, where):
        places = bucket.setdefault(ch, [])
        if where not in places:
            places.append(where)

    for where, content in _locations(text):
        for ch in content:
            cp = ord(ch)
            if cp in (0xFE0E, 0xFE0F) or 0xE0100 <= cp <= 0xE01EF:
                continue
            cat = unicodedata.category(ch)
            if cat in ('Cc', 'Cf', 'Zs', 'Zl', 'Zp'):
                continue
            if cat[0] not in 'LMNPS':
                continue
            if _in_ranges(cp, ranges):
                continue
            if _is_emoji(ch):
                remember(emoji, ch, where)
            elif cat[0] in 'LM':
                remember(letters, ch, where)
            else:
                remember(symbols, ch, where)

    def places(ch, bucket):
        locs = bucket[ch]
        shown = ', '.join(locs[:3])
        return shown + (f' and {len(locs) - 3} more' if len(locs) > 3 else '')

    if letters:
        by_script = {}
        for ch in letters:
            by_script.setdefault(_script_name(ch), []).append(ch)
        for script in sorted(by_script):
            chars = sorted(by_script[script], key=ord)
            items = []
            for ch in chars[:12]:
                items.append(ch)
            extra = f' and {len(chars) - 12} more' if len(chars) > 12 else ''
            all_places = []
            for ch in chars:
                for where in letters[ch]:
                    if where not in all_places:
                        all_places.append(where)
            where_text = ', '.join(all_places[:4])
            if len(all_places) > 4:
                where_text += f' and {len(all_places) - 4} more'
            print(f'WARNING: the {style} fonts have no glyphs for {script} letters: '
                  f'{"".join(items)}{extra} ({where_text}). '
                  'They will show in a plain system font.', file=sys.stderr)
    if symbols:
        items = []
        has_digit = False
        for ch in sorted(symbols, key=ord):
            if unicodedata.category(ch) == 'Nd':
                has_digit = True
            items.append(f'{ch} ({_char_name(ch)}) on {places(ch, symbols)}')
        shown = '; '.join(items[:10])
        if len(items) > 10:
            shown += f'; and {len(items) - 10} more'
        kind = 'symbols and digits' if has_digit else 'symbols'
        print(f'WARNING: the {style} fonts have no glyphs for {kind}: {shown}. '
              'They will show in a plain system font.', file=sys.stderr)
    if emoji:
        items = []
        for ch in sorted(emoji, key=ord):
            items.append(f'{ch} on {places(ch, emoji)}')
        shown = ', '.join(items[:8])
        if len(items) > 8:
            shown += f', and {len(items) - 8} more'
        print(f'Note: Emoji {shown} will show in your device emoji font. '
              'That is normal.', file=sys.stderr)


def _letters_tag(letters):
    payload = json.dumps(letters, ensure_ascii=False, separators=(',', ':'))
    payload = payload.replace('</', '<\\/')
    return f'</style><script>window.KIT_LETTERS={payload};</script><style>'


def font_css(style, text):
    """Embed the style's fonts for the text the deck can show.

    The Arabic faces are added only when the text has Arabic letters. Their
    files never receive Latin letters. Every digit and basic punctuation mark
    is kept so live widgets can change numbers without a new build.
    """
    folder = KIT / 'styles' / style / 'fonts'
    fonts = read_json(folder / 'fonts.json', 'Fonts file')
    scripts_path = folder / 'scripts.json'
    scripts = read_json(scripts_path, 'Fonts file') if scripts_path.exists() else {}
    chars = _wanted_chars(style, text)
    arabic_included = _source_has_arabic(_deck_info(text), text)
    letters_by_family = {}
    out = []
    subset, TTFont = _font_tools()
    _add_latin_faces(folder, fonts, chars, subset, TTFont, out, letters_by_family)
    _add_arabic_faces(folder, scripts, chars, subset, TTFont, out, letters_by_family,
                      arabic_included)
    latin_names = {font['family'] for font in fonts}
    script_entries = scripts.get('arabic', []) if isinstance(scripts, dict) else []
    script_names = {font['family'] for font in script_entries}
    _warn_missing(style, text, arabic_included, latin_names, script_names)
    letters = {family: _embedded_letters(value)
               for family, value in sorted(letters_by_family.items())}
    letters = {family: value for family, value in letters.items() if value}
    out.append(_letters_tag(letters))
    return '\n'.join(out)
