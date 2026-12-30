"""Build a safe reading page for a deck, for sending after the talk.

The page shows the finished slides drawn by the kit's own engine in the
reader's browser, with a plain HTML copy that works without JavaScript.
"""
import base64
import binascii
import copy
import hashlib
import html
import json
import math
import mimetypes
import re
import struct
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path

from .errors import KitError, need_file, parse_json, read_json, read_text
from . import languages
from . import numbers
from . import page as page_module
from .fonts import font_css, neutral_css
from .minify import filter_css, minify_css, minify_js
from .page import (KIT, STYLES, VERSION, brand_css, engine_css, engine_js,
                   used_icons)

_SOURCE_RE = re.compile(
    r'<script type="application/json" id="deck-source">(.*?)</script>', re.S)
_ASSET_RE = re.compile(r'(?:\./)?images/[A-Za-z0-9_.-]+')
_DATA_RE = re.compile(r'data:image/([A-Za-z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)')
_IMAGE_ATTR_RE = re.compile(
    r'''(?P<pre>\b(?:src|href|poster)\s*=\s*["']?|url\(\s*["']?)'''
    r'''(?P<path>(?:\./)?images/[A-Za-z0-9_.-]+)(?P<post>["']?\s*\)?)''', re.I)
_EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
_URL_RE = re.compile(r'https?://[^\s<>"\']+|www\.[^\s<>"\']+')
_PLACEHOLDER_RE = re.compile(r'\{\{([\w-]+)\}\}')
_FACT_FIELDS = ('value', 'show')
_DECK_KEEP = {'title', 'subtitle', 'event', 'names', 'style', 'lang', 'dir',
              'digits', 'locale', 'accent', 'accent_text', 'words', 'handover',
              'sections', 'backup', 'brand'}
_SECTION_KEEP = {'title', 'speaker', 'short', 'slides'}
_COMMON = {'id', 'type', 'source', 'class'}
_SLIDE_KEEP = {
    'cover': {'title', 'subtitle', 'left', 'right', 'art', 'image', 'image_alt',
              'image_fit'},
    'section': {'title', 'speaker'},
    'statement': {'title', 'text', 'sub', 'art', 'image', 'image_alt', 'image_fit'},
    'points': {'title', 'items'},
    'number': {'title', 'number', 'unit', 'text'},
    'compare': {'title', 'a', 'b', 'verdict'},
    'chart': {'title', 'caption', 'unit', 'data', 'series', 'say', 'xunit',
              'xlabels', 'max', 'ticks', 'decimals', 'sideways', 'highlight',
              'value', 'stack', 'group', 'keys', 'target', 'xformat',
              'mirror_time', 'dots', 'marker'},
    'explore': {'title', 'caption', 'x', 'series', 'say'},
    'quiz': {'title', 'question', 'options', 'answer', 'why', 'seconds'},
    'vote': {'title', 'options', 'example', 'verdict'},
    'steps': {'title', 'items'},
    'picture': {'title', 'art', 'say', 'image', 'image_alt', 'image_fit'},
    'thanks': {'title', 'text', 'art', 'image', 'image_alt', 'image_fit'},
    'custom': {'title', 'html', 'part'},
    'table': {'title', 'columns', 'rows', 'hi'},
    'quote': {'title', 'text', 'who', 'role', 'image', 'image_alt', 'image_fit'},
    'break': {'title', 'minutes', 'text'},
    'code': {'title', 'code', 'language', 'lines'},
    'callouts': {'title', 'image', 'image_alt', 'items'},
}
_NESTED = {
    'points': {'icon', 'head', 'text'},
    'steps': {'when', 'head', 'text'},
    'compare': {'head', 'value', 'unit', 'text'},
    'x': {'label', 'min', 'max', 'start', 'end', 'step', 'unit', 'decimals'},
    'chart_series': {'name', 'hi', 'dots', 'points'},
    'explore_series': {'name', 'expr', 'let', 'points', 'hi', 'decimals', 'unit'},
    'bar': {'label', 'value', 'values', 'show', 'hi'},
    'marker': {'x', 'label'},
    'vote_option': {'head', 'art'},
    'target': {'value', 'label'},
    'hi': {'row', 'column'},
    'callout': {'x', 'y', 'text'},
    'brand': {'accent', 'accent_text', 'logo', 'logo_dark', 'logo_alt',
              'footer', 'logo_everywhere'},
}
_ANY_PRIVATE = {'notes', 'qa', 'handover_line', 'optional', 'pace', 'lint_ok',
                'status', 'url', 'claim', 'date', 'notes_style', 'short_minutes'}
_DEFAULT_LOCALES = {
    'en': 'en-US', 'de': 'de-DE', 'fr': 'fr-FR', 'ar': 'ar-EG', 'es': 'es-ES',
    'it': 'it-IT', 'nl': 'nl-NL', 'pl': 'pl-PL', 'pt': 'pt-BR', 'tr': 'tr-TR',
}
_READ_WORDS = {
    'readCopy': 'Reading copy',
    'readContents': 'Contents',
    'readShowSlides': 'Show as slides',
    'readPage': 'Reading page',
    'readChartData': 'Chart data',
    'readNotes': 'Speaker notes',
    'readBackup': 'Backup slides',
    'readHandout': 'Handout with speaker notes',
    'readAnswer': 'Answer',
    'readVotes': 'Votes',
    'readQuote': 'Quote',
    'readPicture': 'Picture',
    'readSlide': 'Slide {n}',
    'readSection': 'Section',
    'readLabel': 'Label',
    'readValue': 'Value',
    'readSeries': 'Series',
    'readTotal': 'Total',
    'readTarget': 'Target',
    'readMarker': 'Marker',
    'readX': 'x',
    'readSlides': 'Slides',
}


def _ui_words(deck):
    own = deck.get('words') if isinstance(deck.get('words'), dict) else {}
    ui = {}
    for key, default in _READ_WORDS.items():
        value = own.get(key)
        ui[key] = value if isinstance(value, str) and value.strip() else default
    return ui


def _locale_for(deck):
    if not isinstance(deck, dict):
        return 'en-US'
    loc = deck.get('locale')
    if isinstance(loc, str) and loc.strip():
        tag = loc.strip()
    else:
        lang = deck.get('lang')
        if isinstance(lang, str) and lang.strip():
            code = lang.strip()
            tag = code if '-' in code else _DEFAULT_LOCALES.get(
                languages.normalize(code), 'en-US')
        else:
            tag = 'en-US'
    if '-u-nu-' not in tag.lower():
        digits = deck.get('digits')
        if digits == 'latin':
            tag += '-u-nu-latn'
        elif digits == 'arabic' and not tag.lower().split('-')[0] == 'ar':
            tag += '-u-nu-arab'
    return tag


def _locale_chars(locale):
    tag = str(locale or 'en-US').replace('_', '-').lower()
    primary = tag.split('-')[0]
    if '-u-nu-latn' in tag:
        minus = '\u200e-' if primary in ('ar', 'he', 'fa') else '-'
        return '0123456789', '.', ',', minus
    if '-u-nu-arab' in tag:
        return '٠١٢٣٤٥٦٧٨٩', '\u066b', '\u066c', '\u061c-'
    if primary == 'ar':
        return '٠١٢٣٤٥٦٧٨٩', '\u066b', '\u066c', '\u061c-'
    if primary == 'fr':
        return '0123456789', ',', '\u202f', '-'
    if primary in numbers.COMMA_DECIMAL:
        return '0123456789', ',', '.', '-'
    return '0123456789', '.', ',', '-'


def _local_digits(text, locale):
    digits, _dec, _grp, _minus = _locale_chars(locale)
    return str(text).translate(str.maketrans('0123456789', digits))


def _rounded_decimal(value, decimals):
    try:
        number = Decimal(str(value))
    except Exception:
        return None
    if not number.is_finite():
        return None
    step = Decimal(1).scaleb(-decimals)
    try:
        with localcontext() as ctx:
            ctx.prec = max(60, abs(number.adjusted()) + decimals + 12)
            return number.quantize(step, rounding=ROUND_HALF_UP)
    except Exception:
        return None


def _round_value(value, decimals):
    rounded = _rounded_decimal(value, decimals)
    return float(rounded) if rounded is not None else float(value)


def _needed_decimals(values):
    finite = [float(v) for v in values
              if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
    distinct = len(set(finite))
    for d in range(13):
        rounded = [_round_value(v, d) for v in finite]
        if all(abs(v - r) <= 1e-9 * max(1.0, abs(v)) for v, r in zip(finite, rounded)):
            if len(set(rounded)) == distinct:
                return d
    return 12


def _format_number(value, decimals=None, group=True, unit='', locale='en-US'):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return '—'
    if decimals is None:
        decimals = _needed_decimals([value])
    decimals = max(0, min(15, int(decimals)))
    rounded = _rounded_decimal(value, decimals)
    if rounded is None:
        return '—'
    digits, dec, grp, minus = _locale_chars(locale)
    sign = rounded.is_signed()
    raw = format(abs(rounded), 'f')
    whole, dot, frac = raw.partition('.')
    if group:
        parts = []
        while len(whole) > 3:
            parts.insert(0, whole[-3:])
            whole = whole[:-3]
        parts.insert(0, whole)
        whole = grp.join(parts)
    text = whole + (dec + frac if dot else '')
    text = text.translate(str.maketrans('0123456789', digits))
    if sign:
        text = minus + text
    return _unit_text(text, unit, locale)


def _percent_sign(locale):
    digits, _dec, _grp, _minus = _locale_chars(locale)
    return '٪' if digits.startswith('٠') else '%'


def _unit_text(text, unit, locale='en-US'):
    if not unit:
        return text
    u = str(unit)
    if u in ('%', '٪'):
        return str(text) + _percent_sign(locale)
    if re.match(r'^[°‰′″]', u) or u[:1].isspace():
        return str(text) + u
    return str(text) + ' ' + u


def _numeric_like(text):
    return bool(re.fullmatch(
        r'[\s\d.,+\-\u2212\u0660-\u0669\u06f0-\u06f9\u061c\u200e\u200f'
        r'\u066b\u066c]*', str(text)))


def _ch_show_text(text, unit, locale):
    if not unit or text is None:
        return text if text is not None else ''
    return _unit_text(text, unit, locale) if _numeric_like(text) else str(text)


def _bar_show_text(row, facts, locale):
    if row.get('show') is not None:
        return plain_text(row.get('show'), facts, locale)
    value = row.get('value')
    if isinstance(value, str):
        match = re.fullmatch(r'\{\{([\w-]+)\}\}', value.strip())
        if match:
            fact = facts.get(match.group(1))
            if isinstance(fact, dict) and fact.get('show') is not None:
                return plain_text(value, facts, locale)
    return None


def _step_decimals(step):
    if not isinstance(step, (int, float)) or not math.isfinite(step) or step == 0:
        return 0
    d, x = 0, abs(step)
    while abs(x - round(x)) > 1e-8 and d < 15:
        x *= 10
        d += 1
    return d


def _nice_scale_decimals(lo, hi):
    try:
        lo, hi = float(lo), float(hi)
    except (TypeError, ValueError):
        return 0
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return 0
    if lo > hi:
        lo, hi = hi, lo
    lo, hi = min(lo, 0), max(hi, 0)
    if lo == hi:
        if lo == 0:
            hi = 1
        else:
            pad = abs(lo) * .1 or 1
            lo -= pad
            hi += pad
    raw = (hi - lo) / 4
    best = None
    if raw > 0 and math.isfinite(raw):
        mag = 10 ** math.floor(math.log10(raw))
        for k in (1, 2, 2.5, 5, 10):
            step = k * mag
            if not math.isfinite(step) or step <= 0:
                continue
            nlo = math.floor(lo / step + 1e-9) * step
            nhi = math.ceil(hi / step - 1e-9) * step
            count = round((nhi - nlo) / step) + 1
            if count > 7 or count < 2:
                continue
            score = abs(count - 5)
            if best is None or score < best[0]:
                best = (score, step)
    return _step_decimals(best[1] if best else (hi - lo) or 1)


def _fact_number(value, facts, locale='en-US'):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        text = value.strip()
        match = re.fullmatch(r'\{\{([\w-]+)\}\}', text)
        if match:
            fact = facts.get(match.group(1))
            if isinstance(fact, dict):
                raw = fact.get('value')
                if isinstance(raw, str) and raw.strip().startswith('{{'):
                    return None
                return _fact_number(raw, {}, locale)
            return None
        info = numbers.parse_number_info(text, locale)
        if info and info[0] is not None:
            return float(info[0])
    return None


def _slide_decimals(slide):
    value = slide.get('decimals')
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _decimals_of(value):
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return 0
    if isinstance(value, float):
        return numbers.decimals_of(value)
    info = numbers.parse_number_info(str(value))
    return info[1] if info else 0


def _explore_setup(slide, facts, locale):
    cfg = slide.get('x') if isinstance(slide.get('x'), dict) else {}
    lo = _fact_number(cfg.get('min'), facts, locale)
    hi = _fact_number(cfg.get('max'), facts, locale)
    if lo is None or hi is None or hi <= lo:
        return None
    step = None
    if cfg.get('step') is not None:
        step = _fact_number(cfg.get('step'), facts, locale)
    if not step or step <= 0:
        step = (hi - lo) / 20
    count = math.floor((hi - lo) / step + 1e-9)
    if count < 1:
        return None
    places = max(_decimals_of(cfg.get('min')), _decimals_of(step))

    def clean(v):
        return float(f'{v:.{min(places, 12)}f}')

    top = clean(lo + count * step)
    raw_end = cfg.get('end') if cfg.get('end') is not None else hi
    end = _fact_number(raw_end, facts, locale)
    if end is None:
        end = hi
    snapped = clean(lo + min(max(round((end - lo) / step), 0), count) * step)
    x_dec = cfg.get('decimals')
    x_dec = int(x_dec) if isinstance(x_dec, (int, float)) and not isinstance(x_dec, bool) \
        else max(_decimals_of(step), _decimals_of(cfg.get('min')))
    return {'lo': lo, 'hi': hi, 'top': top, 'step': step, 'count': count,
            'end': snapped, 'x_dec': x_dec, 'step_dec': _decimals_of(step)}


# ---------- pictures ----------

def _clean_png(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        return data
    out = bytearray(data[:8])
    i = 8
    skip = {b'tEXt', b'iTXt', b'zTXt', b'eXIf', b'tIME'}
    while i + 12 <= len(data):
        size = struct.unpack('>I', data[i:i + 4])[0]
        kind = data[i + 4:i + 8]
        end = i + 12 + size
        if end > len(data):
            return data
        if kind not in skip:
            out += data[i:end]
        i = end
        if kind == b'IEND':
            break
    return bytes(out)


def _clean_jpeg(data):
    if not data.startswith(b'\xff\xd8'):
        return data
    out = bytearray(b'\xff\xd8')
    i = 2
    n = len(data)
    while i < n:
        if data[i] != 0xff:
            return data
        while i < n and data[i] == 0xff:
            i += 1
        if i >= n:
            return data
        marker = data[i]
        i += 1
        if marker == 0xd9:
            out += b'\xff\xd9'
            return bytes(out)
        if marker == 0xda:
            out += data[i - 2:]
            return bytes(out)
        if marker in (0xd8, 0x01) or 0xd0 <= marker <= 0xd7:
            out += b'\xff' + bytes([marker])
            continue
        if i + 2 > n:
            return data
        length = int.from_bytes(data[i:i + 2], 'big')
        if length < 2 or i + length > n:
            return data
        seg = data[i - 2:i + length]
        if not (marker in (0xe1, 0xec, 0xed, 0xee, 0xef, 0xfe)):
            out += seg
        i += length
    return bytes(out)


def _clean_webp(data):
    if len(data) < 12 or data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        return data
    out = bytearray(b'RIFF\x00\x00\x00\x00WEBP')
    i = 12
    skip = {b'EXIF', b'XMP '}
    while i + 8 <= len(data):
        kind = data[i:i + 4]
        size = struct.unpack('<I', data[i + 4:i + 8])[0]
        end = i + 8 + size + (size & 1)
        if end > len(data):
            return data
        if kind not in skip:
            out += data[i:end]
        i = end
    out[4:8] = struct.pack('<I', len(out) - 8)
    return bytes(out)


def clean_image(data, kind):
    """Remove hidden photo data from one picture; return (bytes, changed)."""
    kind = (kind or '').lower()
    if kind in ('jpg', 'jpeg'):
        new = _clean_jpeg(data)
    elif kind == 'png':
        new = _clean_png(data)
    elif kind == 'webp':
        strip = _picture_strip('strip_webp')
        cleaned, removed = strip(data) if strip else (data, None)
        new = cleaned if removed is not None else data
    elif kind == 'gif':
        strip = _picture_strip('strip_gif')
        cleaned, removed = strip(data) if strip else (data, None)
        new = cleaned if removed is not None else data
    else:
        new = data
    return new, new != data


def _picture_strip(name):
    try:
        from . import images as images_module
    except ImportError:
        return None
    fn = getattr(images_module, name, None)
    return fn if callable(fn) else None


def _data_uri(kind, raw):
    return f'data:image/{kind};base64,' + base64.b64encode(raw).decode('ascii')


def _clean_uri_match(match, stats):
    kind, text = match.group(1), match.group(2)
    try:
        raw = base64.b64decode(re.sub(r'\s+', '', text), validate=True)
    except (binascii.Error, ValueError):
        return match.group(0)
    new, changed = clean_image(raw, kind)
    key = hashlib.sha256(new).hexdigest()
    stats['image_keys'].add(key)
    if changed:
        stats['changed_keys'].add(key)
    return _data_uri(kind, new)


def _clean_data_uris(text, stats):
    if not isinstance(text, str) or 'data:image/' not in text:
        return text
    return _DATA_RE.sub(lambda m: _clean_uri_match(m, stats), text)


def _normal_ref(ref):
    return ref[2:] if ref.startswith('./') else ref


def _read_picture(folder, path, stats):
    clean = _normal_ref(path.replace('\\', '/'))
    if clean.startswith('/') or '..' in clean.split('/'):
        raise KitError(f'Image path leaves the deck folder: {path}',
                       hint='Use a path inside the deck, such as "images/photo.jpg".')
    full = folder / clean
    try:
        full.resolve().relative_to(folder.resolve())
    except ValueError:
        raise KitError(f'Image path leaves the deck folder: {path}') from None
    if full.is_symlink():
        raise KitError(f'Image is a link, not a file: {path}',
                       hint='Copy the picture itself into the deck folder.')
    if not full.exists():
        raise KitError(f'Missing image: {path}', where=folder)
    if not full.is_file():
        raise KitError(f'Image path is a folder, not a file: {path}', where=folder)
    mime = mimetypes.guess_type(full.name)[0] or ''
    if not mime.startswith('image/'):
        raise KitError(f'Not a supported picture: {path}',
                       hint='Use a PNG, JPEG, GIF, WebP or SVG picture.')
    raw = read_bytes(full)
    kind = mime.split('/')[-1]
    try:
        from . import images as images_module
        loader = getattr(images_module, 'load', None)
    except ImportError:
        loader = None
    if callable(loader):
        use_mime, cleaned, info = loader(full)
        kind = use_mime.split('/')[-1]
        new, changed = clean_image(cleaned, kind)
        if info.get('removed'):
            changed = True
    else:
        new, changed = clean_image(raw, kind)
    key = hashlib.sha256(new).hexdigest()
    stats['image_keys'].add(key)
    if changed:
        stats['changed_keys'].add(key)
    return _data_uri(kind, new)


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError as error:
        raise KitError(f'Could not read {path}: {error.strerror or error}') from None


def _inline_attrs(text, resolve):
    return _IMAGE_ATTR_RE.sub(
        lambda m: m.group('pre') + resolve(m.group('path')) + m.group('post'), text)


def _inline_string(value, resolve, whole=False, code=False):
    if not isinstance(value, str):
        return value
    if code:
        return _ASSET_RE.sub(lambda m: resolve(m.group(0)), value)
    if whole:
        text = value.strip()
        if _ASSET_RE.fullmatch(text):
            return resolve(text)
        if text and not text.lower().startswith(('data:', 'http://', 'https://', '//')):
            return resolve(text)
    return _inline_attrs(value, resolve)


def _walk_images(obj, resolve, code_key=None, whole_keys=('image', 'logo', 'logo_dark')):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, str) and k in whole_keys:
                out[k] = _inline_string(v, resolve, whole=True)
            elif isinstance(v, str) and k in ('html', 'code'):
                out[k] = _inline_string(v, resolve)
            else:
                out[k] = _walk_images(v, resolve, k, whole_keys)
        return out
    if isinstance(obj, list):
        return [_walk_images(v, resolve, code_key, whole_keys) for v in obj]
    if isinstance(obj, str):
        return _inline_string(obj, resolve, code=(code_key in ('custom_js', 'custom_css')))
    return obj


# ---------- comments ----------

def strip_css_comments(src):
    out = []
    i, n, count = 0, len(src), 0
    while i < n:
        c = src[i]
        if c in ('"', "'"):
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = src[i]
                out.append(ch)
                i += 1
                if ch == '\\' and i < n:
                    out.append(src[i])
                    i += 1
                elif ch == quote:
                    break
        elif c == '/' and i + 1 < n and src[i + 1] == '*':
            count += 1
            i += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                i += 1
            i += 2
            out.append(' ')
        else:
            out.append(c)
            i += 1
    return ''.join(out), count


def strip_js_comments(src):
    out = []
    i, n, count = 0, len(src), 0
    prev = ''
    while i < n:
        c = src[i]
        if c in '"\'`':
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = src[i]
                out.append(ch)
                i += 1
                if ch == '\\' and i < n:
                    out.append(src[i])
                    i += 1
                elif ch == quote:
                    break
            prev = quote
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            count += 1
            i += 2
            while i < n and src[i] not in '\r\n':
                i += 1
            if i < n:
                out.append(src[i])
                i += 1
            prev = ''
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            count += 1
            i += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                i += 1
            i += 2
            out.append(' ')
            prev = ''
            continue
        if c == '/' and (prev == '' or prev in '=([{,:;!&|?+-*%^~<>'):
            out.append(c)
            i += 1
            in_class = False
            while i < n:
                ch = src[i]
                out.append(ch)
                i += 1
                if ch == '\\' and i < n:
                    out.append(src[i])
                    i += 1
                elif ch == '[':
                    in_class = True
                elif ch == ']':
                    in_class = False
                elif ch == '/' and not in_class:
                    break
                elif ch in '\r\n':
                    break
            prev = '/'
            continue
        out.append(c)
        if c.strip():
            prev = c
        i += 1
    return ''.join(out), count


def strip_html_comments(src):
    count = len(re.findall(r'<!--.*?-->', src, re.S))
    return re.sub(r'<!--.*?-->', '', src, flags=re.S), count


# ---------- input ----------

def load_input(source, stats):
    """Return dict with deck, facts, custom_js, custom_css, brand, notes source."""
    path = Path(source)
    if path.is_dir():
        return _load_folder(path, stats)
    path = need_file(source, 'Deck file')
    if path.suffix.lower() in ('.html', '.htm'):
        return _load_html(path, stats)
    raise KitError(f'{path} is neither a deck folder nor a finished .html file.')


def _load_folder(folder, stats):
    deck = read_json(folder / 'deck.json', 'Deck file')
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=folder / 'deck.json')
    facts_path = folder / 'facts.json'
    facts = read_json(facts_path, 'Facts file') if facts_path.exists() else {}
    if not isinstance(facts, dict):
        raise KitError('The facts file must hold a JSON object.', where=facts_path)

    def opt(name):
        p = folder / name
        return read_text(p, name) if p.exists() else ''

    custom_js, custom_css = opt('custom.js'), opt('custom.css')
    raw_brand = deck.get('brand')
    brand = raw_brand
    if isinstance(raw_brand, str):
        stats['brand_removed'] = 1
    resolved_deck = None
    try:
        from . import brand as brand_module
        if callable(getattr(brand_module, 'resolve', None)):
            resolved_deck = brand_module.resolve(deck, folder)
            brand = resolved_deck.get('brand')
            deck = {k: v for k, v in resolved_deck.items() if k != 'brand'}
    except ImportError:
        pass
    if resolved_deck is None and isinstance(brand, str):
        brand_path = folder / brand
        if not brand_path.exists():
            raise KitError(f'Brand settings file not found: {brand}', where=folder)
        brand = read_json(brand_path, 'Brand settings')
        if not isinstance(brand, dict):
            raise KitError('The brand file must hold a JSON object.', where=brand_path)
    cache = {}

    def resolve(ref):
        key = _normal_ref(ref)
        if key not in cache:
            cache[key] = _read_picture(folder, key, stats)
        return cache[key]

    custom_js, js_comments = strip_js_comments(custom_js)
    custom_css, css_comments = strip_css_comments(custom_css)
    stats['custom_comments'] += js_comments + css_comments
    deck = _walk_images(deck, resolve)
    brand = _walk_images(brand, resolve) if isinstance(brand, dict) else brand
    custom_js = _inline_string(custom_js, resolve, code=True)
    custom_css = _inline_string(custom_css, resolve, code=True)
    deck = _clean_data_uris_in_obj(deck, stats)
    brand = _clean_data_uris_in_obj(brand, stats) if isinstance(brand, dict) else brand
    custom_js = _clean_data_uris(custom_js, stats)
    custom_css = _clean_data_uris(custom_css, stats)
    if isinstance(brand, dict) and brand:
        deck = {**deck, 'brand': brand}
    stats['image_paths'] += len(cache) + stats.get('brand_removed', 0)
    return {'deck': deck, 'facts': facts, 'custom_js': custom_js,
            'custom_css': custom_css, 'brand': brand}


def _load_html(path, stats):
    text = read_text(path, 'Deck file')
    match = _SOURCE_RE.search(text)
    if not match:
        raise KitError('This file was not made with slides-kit, or its source was removed.',
                       where=path)
    data = parse_json(match.group(1), where=path)
    if not isinstance(data, dict) or not {'deck', 'facts'} <= set(data):
        raise KitError('The deck source in this file is incomplete.', where=path)
    deck, facts = data['deck'], data['facts']
    if not isinstance(deck, dict) or not isinstance(facts, dict):
        raise KitError('The deck source in this file is incomplete.', where=path)
    assets = {}
    for item in data.get('assets') or []:
        if isinstance(item, dict) and isinstance(item.get('path'), str):
            assets[item['path']] = item.get('data', '')
    for k, v in list(assets.items()):
        if isinstance(v, str):
            assets[k] = _clean_data_uris(v, stats)
            assets[_normal_ref(k)] = assets[k]

    def resolve(ref):
        key = _normal_ref(ref.replace('\\', '/'))
        if key in assets:
            stats['image_paths'] += 1
            return assets[key]
        raise KitError(
            f'The finished file does not hold the picture {ref}. '
            'Share from the deck folder instead.', where=path)

    deck = _clean_data_uris_in_obj(deck, stats)
    deck = _walk_images(deck, resolve)
    brand = data.get('brand')
    if not isinstance(brand, dict) and isinstance(deck.get('brand'), dict):
        brand = deck['brand']
    if isinstance(brand, dict):
        brand = _clean_data_uris_in_obj(brand, stats)
        brand = _walk_images(brand, resolve)
        deck = {**deck, 'brand': brand}
    else:
        deck = {k: v for k, v in deck.items() if k != 'brand'}
    if data.get('brand_file'):
        stats['brand_removed'] += 1
    stats['image_paths'] += 1 if data.get('brand_file') else 0
    custom_js = data.get('custom_js') or ''
    custom_css = data.get('custom_css') or ''
    custom_js, js_comments = strip_js_comments(custom_js)
    custom_css, css_comments = strip_css_comments(custom_css)
    stats['custom_comments'] += js_comments + css_comments
    custom_js = _clean_data_uris(custom_js, stats)
    custom_css = _clean_data_uris(custom_css, stats)
    custom_js = _inline_string(custom_js, resolve, code=True)
    custom_css = _inline_string(custom_css, resolve, code=True)
    return {'deck': deck, 'facts': facts, 'custom_js': custom_js,
            'custom_css': custom_css, 'brand': brand}


def _clean_data_uris_in_obj(obj, stats):
    if isinstance(obj, str):
        return _clean_data_uris(obj, stats)
    if isinstance(obj, list):
        return [_clean_data_uris_in_obj(v, stats) for v in obj]
    if isinstance(obj, dict):
        return {k: _clean_data_uris_in_obj(v, stats) for k, v in obj.items()}
    return obj


# ---------- sanitize ----------

def _new_stats():
    return {
        'notes': 0, 'qa': 0, 'handover': 0, 'timing': 0, 'optional': 0,
        'backup': 0, 'unused_facts': 0, 'fact_meta': 0, 'fact_meta_facts': 0,
        'x_fields': 0, 'comments': 0, 'custom_comments': 0, 'other': 0,
        'image_keys': set(), 'changed_keys': set(), 'image_paths': 0,
        'names': 0, 'brand_removed': 0,
    }


def _strip_x(obj, stats):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and k.startswith('x_'):
                stats['x_fields'] += 1
                continue
            out[k] = _strip_x(v, stats)
        return out
    if isinstance(obj, list):
        return [_strip_x(v, stats) for v in obj]
    return obj


def _pick(obj, allowed, stats):
    """Copy only allowed keys; count other keys as extra."""
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if isinstance(k, str) and k.startswith('x_'):
            stats['x_fields'] += 1
            continue
        if k in allowed:
            out[k] = _strip_x(v, stats)
        else:
            stats['other'] += 1
    return out


def _group_plain(value, locale='en-US'):
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)) and math.isfinite(value) and abs(value) >= 10000:
        return _format_number(value, None, True, '', locale)
    return _fmt_value(value)


def _resolve_raw(text, facts, locale=None):
    if text is None:
        return ''
    if isinstance(text, bool):
        return 'true' if text else 'false'
    if isinstance(text, (int, float)):
        if locale is None:
            return _fmt_value(text)
        return _group_plain(text, locale)

    def rep(m):
        fact = facts.get(m.group(1))
        if isinstance(fact, dict):
            if locale is None:
                val = fact.get('show')
                if val is None:
                    val = fact.get('value')
                return _fmt_value(val) if val is not None else ''
            if fact.get('show') is not None:
                return _fmt_value(fact.get('show'))
            return _group_plain(fact.get('value'), locale)
        return m.group(0)
    return _PLACEHOLDER_RE.sub(rep, str(text))


def _fmt_value(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _clean_fact(fact):
    if not isinstance(fact, dict):
        return {}
    return {k: fact[k] for k in _FACT_FIELDS if k in fact}


def sanitize(data, opts, stats):
    """Return (clean deck, clean facts, notes by slide ref, reports)."""
    original_facts = data['facts'] if isinstance(data['facts'], dict) else {}
    deck = data['deck']
    notes = {}
    with_notes = bool(opts.get('with_notes'))

    def clean_slide(slide, ref):
        kind = slide.get('type', 'custom') if isinstance(slide, dict) else 'custom'
        stats_notes = slide.get('notes') if isinstance(slide, dict) else None
        if isinstance(stats_notes, str) and stats_notes.strip():
            stats['notes'] += 1
            if with_notes:
                text = _resolve_raw(stats_notes, original_facts).replace('**', '')
                notes[ref] = text
        raw = dict(slide) if isinstance(slide, dict) else {}
        if 'optional' in raw:
            if raw['optional']:
                stats['optional'] += 1
            del raw['optional']
        if 'pace' in raw:
            stats['timing'] += 1
            del raw['pace']
        if 'lint_ok' in raw:
            stats['other'] += 1
            del raw['lint_ok']
        raw.pop('notes', None)
        allowed = _COMMON | _SLIDE_KEEP.get(kind, _SLIDE_KEEP['custom'])
        clean = _pick(raw, allowed, stats)
        clean['type'] = kind
        if isinstance(clean.get('html'), str):
            value, count = strip_html_comments(clean['html'])
            stats['custom_comments'] += count
            clean['html'] = value
        return _clean_slide_nested(clean, kind, stats)

    def clean_section(sec, k):
        if not isinstance(sec, dict):
            return {'title': '', 'slides': []}
        raw = dict(sec)
        for key in ('handover_line', 'handover'):
            if isinstance(raw.get(key), str) and raw[key].strip():
                stats['handover'] += 1
            raw.pop(key, None)
        if 'minutes' in raw:
            stats['timing'] += 1
            del raw['minutes']
        if opts.get('no_names') and isinstance(raw.get('speaker'), str):
            if raw['speaker'].strip():
                stats['names'] += 1
            raw.pop('speaker', None)
        raw['slides'] = raw.get('slides') if isinstance(raw.get('slides'), list) else []
        out = _pick(raw, _SECTION_KEEP, stats)
        slides = []
        for j, slide in enumerate(raw.get('slides') or []):
            slides.append(clean_slide(slide, (k, j)))
        out['slides'] = slides
        return out

    clean = {}
    raw_deck = dict(deck)
    if 'qa' in raw_deck:
        qa = raw_deck.pop('qa')
        stats['qa'] += len(qa) if isinstance(qa, list) else 1
    for key in ('minutes', 'short_minutes'):
        if key in raw_deck:
            stats['timing'] += 1
            del raw_deck[key]
    if 'notes_style' in raw_deck:
        stats['other'] += 1
        del raw_deck['notes_style']
    if opts.get('no_names') and 'names' in raw_deck:
        names = raw_deck.pop('names')
        stats['names'] = len(names) if isinstance(names, list) else 1
    backup = raw_deck.pop('backup', None)
    if isinstance(backup, list):
        if opts.get('backup'):
            backup_out = []
            for b, slide in enumerate(backup):
                backup_out.append(clean_slide(slide, ('backup', b)))
        else:
            stats['backup'] = len(backup)
            backup_out = None
    else:
        backup_out = None
    if isinstance(raw_deck.get('handover'), str):
        if raw_deck['handover'].strip():
            stats['handover'] += 1
        del raw_deck['handover']
    brand = raw_deck.pop('brand', None)
    if brand is None and data.get('brand') is not None:
        brand = data['brand']
    if isinstance(brand, dict):
        brand = _pick(brand, _NESTED['brand'], stats)
    raw_deck['sections'] = raw_deck.get('sections') if isinstance(
        raw_deck.get('sections'), list) else []
    sections = [clean_section(sec, k) for k, sec in enumerate(raw_deck['sections'])]
    raw_deck['sections'] = sections
    if backup_out is not None:
        raw_deck['backup'] = backup_out
    if isinstance(raw_deck.get('words'), dict):
        words = {}
        for k, v in raw_deck['words'].items():
            if isinstance(k, str) and k.startswith('x_'):
                stats['x_fields'] += 1
            elif isinstance(v, str):
                words[k] = _strip_x(v, stats)
            else:
                stats['other'] += 1
        raw_deck['words'] = words
    if isinstance(brand, dict) and brand:
        raw_deck['brand'] = brand
    raw_deck.pop('brand_file', None)
    for k, v in list(raw_deck.items()):
        if k not in _DECK_KEEP:
            stats['other'] += 1
            del raw_deck[k]
    clean = _pick(raw_deck, _DECK_KEEP, stats)
    clean['style'] = _style_for(clean)
    if 'title' not in clean or not clean.get('title'):
        raise KitError('The deck has no title.', where='deck.json')
    if not isinstance(clean.get('sections'), list) or not clean.get('sections'):
        raise KitError('The deck has no sections.', where='deck.json')
    clean, clean_facts = remap_facts(clean, original_facts, stats)
    return {'deck': clean, 'facts': clean_facts, 'notes': notes,
            'custom_js': _clean_data_uris(data.get('custom_js') or '', stats),
            'custom_css': _clean_data_uris(data.get('custom_css') or '', stats)}


def _style_for(deck):
    style = deck.get('style', 'bureau')
    if style not in STYLES:
        raise KitError(f"Unknown style '{style}'. Choose from: {', '.join(STYLES)}")
    return style


def _clean_slide_nested(slide, kind, stats):
    def clean_objects(items, allowed):
        out = []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                out.append(_pick(item, allowed, stats))
            else:
                out.append(_strip_x(item, stats))
        return out

    if kind == 'points':
        slide['items'] = clean_objects(slide.get('items'), _NESTED['points'])
    elif kind == 'steps':
        slide['items'] = clean_objects(slide.get('items'), _NESTED['steps'])
    elif kind == 'compare':
        for side in ('a', 'b'):
            if isinstance(slide.get(side), dict):
                slide[side] = _pick(slide[side], _NESTED['compare'], stats)
    elif kind == 'chart':
        if isinstance(slide.get('data'), list):
            slide['data'] = clean_objects(slide['data'], _NESTED['bar'])
        series = []
        for item in slide.get('series') or []:
            if isinstance(item, dict):
                series.append(_pick(item, _NESTED['chart_series'], stats))
        if series or 'series' in slide:
            slide['series'] = series
        if isinstance(slide.get('target'), dict):
            slide['target'] = _pick(slide['target'], _NESTED['target'], stats)
        if isinstance(slide.get('marker'), dict):
            slide['marker'] = _pick(slide['marker'], _NESTED['marker'], stats)
        if 'xlabels' in slide:
            slide['xlabels'] = _strip_x(slide['xlabels'], stats)
    elif kind == 'explore':
        if isinstance(slide.get('x'), dict):
            slide['x'] = _pick(slide['x'], _NESTED['x'], stats)
        series = []
        for item in slide.get('series') or []:
            if isinstance(item, dict):
                series.append(_pick(item, _NESTED['explore_series'], stats))
        if series or 'series' in slide:
            slide['series'] = series
    elif kind == 'vote':
        opts = []
        for item in slide.get('options') or []:
            if isinstance(item, dict):
                opts.append(_pick(item, _NESTED['vote_option'], stats))
            else:
                opts.append(_strip_x(item, stats))
        slide['options'] = opts
    elif kind == 'callouts':
        slide['items'] = clean_objects(slide.get('items'), _NESTED['callout'])
    elif kind == 'table':
        if 'columns' in slide:
            slide['columns'] = _strip_x(slide['columns'], stats)
        if 'rows' in slide:
            slide['rows'] = _strip_x(slide['rows'], stats)
        if isinstance(slide.get('hi'), dict):
            slide['hi'] = _pick(slide['hi'], _NESTED['hi'], stats)
    elif kind == 'quiz' and isinstance(slide.get('options'), list):
        slide['options'] = [_strip_x(v, stats) for v in slide['options']]
    return slide


def _replace_placeholders(obj, mapping):
    if isinstance(obj, str):
        return _PLACEHOLDER_RE.sub(
            lambda m: '{{' + mapping[m.group(1)] + '}}' if m.group(1) in mapping
            else m.group(0), obj)
    if isinstance(obj, list):
        return [_replace_placeholders(v, mapping) for v in obj]
    if isinstance(obj, dict):
        return {k: _replace_placeholders(v, mapping) for k, v in obj.items()}
    return obj


def remap_facts(deck, facts, stats):
    text = json.dumps(deck, ensure_ascii=False)
    used = sorted(set(_PLACEHOLDER_RE.findall(text)))
    missing = [k for k in used if k not in facts]
    if missing:
        raise KitError('These facts are used in deck.json but not in facts.json: '
                       + ', '.join(missing))
    mapping = {old: f'f{i}' for i, old in enumerate(used, 1)}
    clean_facts = {}
    for old in used:
        fact = facts[old]
        if not isinstance(fact, dict):
            raise KitError(f'The fact "{old}" in facts.json is not an object.')
        clean = _clean_fact(fact)
        if not clean:
            raise KitError(f'The fact "{old}" has no value or show text.')
        extra = [k for k in fact if k not in _FACT_FIELDS]
        if extra:
            stats['fact_meta_facts'] += 1
            stats['fact_meta'] += len(extra)
        clean_facts[mapping[old]] = clean
    stats['unused_facts'] = len([k for k in facts if k not in set(used)])
    deck = _replace_placeholders(deck, mapping)
    return deck, clean_facts


# ---------- slide order and static HTML ----------

def build_order(deck):
    """Mirror engine 50-build's slide list and ids."""
    entries = []
    for k, section in enumerate(deck.get('sections', [])):
        if k and deck.get('handover') is not False:
            entries.append({'kind': 'section', 'auto': True, 'k': k,
                            'section': section, 'slide': None})
        for j, slide in enumerate(section.get('slides', [])):
            entries.append({'kind': 'slide', 'auto': False, 'k': k, 'j': j,
                            'section': section, 'slide': slide})
    main = len(entries)
    for b, slide in enumerate(deck.get('backup') or []):
        entries.append({'kind': 'backup', 'auto': False, 'k': -1, 'b': b,
                        'section': None, 'slide': slide})
    for i, entry in enumerate(entries):
        slide = entry['slide']
        entry['id'] = (slide.get('id') if slide else None) or f's{i + 1}'
        entry['type'] = 'section' if entry['auto'] else slide.get('type', 'custom')
        entry['main'] = i < main
    sections = []
    for k, section in enumerate(deck.get('sections', [])):
        first = next((e for e in entries if e['kind'] == 'slide' and e['k'] == k), None)
        auto = next((e for e in entries if e['auto'] and e['k'] == k), None)
        sections.append({
            'k': k, 'title': section.get('title', ''),
            'auto': auto, 'first': first,
            'target': f"read-{auto['id']}" if auto else f'sec-{k}',
        })
    backup = [e for e in entries if e['kind'] == 'backup']
    return entries, sections, backup


def plain_text(text, facts, locale=None):
    return re.sub(r'\s+', ' ',
                  _resolve_raw(text, facts, locale).replace('**', '')).strip()


def rich_text(text, facts, locale=None):
    s = html.escape(_resolve_raw(text, facts, locale))
    s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
    return s.replace('\n', '<br>')


def _esc(text, facts=None, locale=None):
    value = _resolve_raw(text, facts, locale) if facts is not None else text
    return html.escape(str(value if value is not None else ''))


def _fill_formula_facts(text, facts):
    def rep(m):
        fact = facts.get(m.group(1))
        if isinstance(fact, dict):
            value = fact.get('value', fact.get('show'))
            return _fmt_value(value)
        return m.group(0)
    return _PLACEHOLDER_RE.sub(rep, str(text or ''))


_FORMULA_TOKEN_RE = re.compile(
    r'\s*(?:((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|([A-Za-z_]\w*)|'
    r'(\*\*|===|!==|<=|>=|==|!=|[+\-*/^()\[\],?:<>]))')


def _f_sqrt(value):
    return math.sqrt(value) if value >= 0 else math.nan


def _f_log(value):
    if value > 0:
        return math.log(value)
    return -math.inf if value == 0 else math.nan


def _f_exp(value):
    try:
        return math.exp(value)
    except OverflowError:
        return math.inf


def _f_pow(base, power):
    try:
        return math.pow(base, power)
    except OverflowError:
        odd = float(power).is_integer() and int(power) % 2 != 0
        return -math.inf if base < 0 and odd else math.inf
    except ValueError:
        if base == 0 and power < 0:
            return math.inf
        return math.nan


def _f_min(*args):
    if any(isinstance(arg, float) and math.isnan(arg) for arg in args):
        return math.nan
    return min(args)


def _f_max(*args):
    if any(isinstance(arg, float) and math.isnan(arg) for arg in args):
        return math.nan
    return max(args)


_FORMULA_FUNCS = {
    'min': (1, None, _f_min),
    'max': (1, None, _f_max),
    'abs': (1, 1, abs),
    'sqrt': (1, 1, _f_sqrt),
    'exp': (1, 1, _f_exp),
    'log': (1, 1, _f_log),
    'pow': (2, 2, _f_pow),
    'round': (1, 1, lambda value: math.floor(value + 0.5)),
    'floor': (1, 1, lambda value: math.floor(value)),
    'ceil': (1, 1, lambda value: math.ceil(value)),
}


def _formula_tokens(source):
    tokens, pos, size = [], 0, len(source)
    while pos < size:
        if source[pos].isspace():
            pos += 1
            continue
        match = _FORMULA_TOKEN_RE.match(source, pos)
        if not match:
            raise numbers.CalcError(f'Bad character in formula "{source}".')
        number, name, op = match.groups()
        if number is not None:
            tokens.append(('num', float(number)))
        elif name is not None:
            tokens.append(('name', name))
        else:
            tokens.append(('op', '==' if op == '===' else '!=' if op == '!==' else op))
        pos = match.end()
    tokens.append(('eof', None))
    return tokens


def _formula_parse(source):
    tokens = _formula_tokens(source)
    at = [0]

    def peek():
        return tokens[at[0]]

    def is_op(ops):
        return peek()[0] == 'op' and peek()[1] in ops

    def eat(op):
        if is_op([op]):
            at[0] += 1
            return True
        return False

    def fail(message):
        raise numbers.CalcError(f'{message} in formula "{source}".')

    def primary():
        kind, value = peek()
        if kind == 'num':
            at[0] += 1
            return ('num', value)
        if kind == 'name':
            at[0] += 1
            if is_op(['(']):
                at[0] += 1
                args = []
                if not is_op([')']):
                    while True:
                        args.append(expr())
                        if not eat(','):
                            break
                if not eat(')'):
                    fail(f'Missing ")" after {value}(')
                spec = _FORMULA_FUNCS.get(value)
                if not spec:
                    fail(f'Unknown function "{value}"')
                low, high = spec[0], spec[1]
                if len(args) < low or (high is not None and len(args) > high):
                    fail(f'Wrong number of arguments for "{value}"')
                return ('call', value, args)
            return ('var', value)
        if is_op(['(', '[']):
            opening = value
            at[0] += 1
            inner = expr()
            closing = ')' if opening == '(' else ']'
            if not eat(closing):
                fail(f'Missing "{closing}"')
            return inner
        fail('Expected a number, a name or a bracket')

    def power():
        left = primary()
        if is_op(['^', '**']):
            at[0] += 1
            return ('bin', '^', left, unary())
        return left

    def unary():
        if is_op(['+', '-']):
            op = peek()[1]
            at[0] += 1
            return ('un', op, unary())
        return power()

    def mul():
        left = unary()
        while is_op(['*', '/']):
            op = peek()[1]
            at[0] += 1
            left = ('bin', op, left, unary())
        return left

    def add():
        left = mul()
        while is_op(['+', '-']):
            op = peek()[1]
            at[0] += 1
            left = ('bin', op, left, mul())
        return left

    def compare():
        left = add()
        while is_op(['<', '<=', '>', '>=', '==', '!=']):
            op = peek()[1]
            at[0] += 1
            left = ('bin', op, left, add())
        return left

    def expr():
        cond = compare()
        if is_op(['?']):
            at[0] += 1
            yes = expr()
            if not eat(':'):
                fail('Missing ":" after "?"')
            no = expr()
            return ('cond', cond, yes, no)
        return cond

    tree = expr()
    if peek()[0] != 'eof':
        fail(f'Unexpected "{peek()[1]}"')
    return tree


def _js_truth(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0 and not math.isnan(value)
    return bool(value)


def _formula_eval(node, env):
    kind = node[0]
    if kind == 'num':
        return node[1]
    if kind == 'var':
        if node[1] not in env:
            raise numbers.CalcError(f'Unknown name "{node[1]}".')
        return env[node[1]]
    if kind == 'un':
        value = _formula_eval(node[2], env)
        return -value if node[1] == '-' else value
    if kind == 'cond':
        return _formula_eval(node[2], env) if _js_truth(_formula_eval(node[1], env)) \
            else _formula_eval(node[3], env)
    if kind == 'call':
        fn = _FORMULA_FUNCS[node[1]][2]
        return fn(*[_formula_eval(arg, env) for arg in node[2]])
    left, right, op = _formula_eval(node[2], env), _formula_eval(node[3], env), node[1]
    if op == '+':
        return left + right
    if op == '-':
        return left - right
    if op == '*':
        return left * right
    if op == '/':
        if right == 0:
            if left == 0 or math.isnan(left):
                return math.nan
            return math.inf if left > 0 else -math.inf
        return left / right
    if op == '^':
        return _f_pow(left, right)
    if op == '<':
        return left < right
    if op == '<=':
        return left <= right
    if op == '>':
        return left > right
    if op == '>=':
        return left >= right
    if op == '==':
        return left == right
    return left != right


def _formula_value(series, x, facts):
    env = {'x': float(x)}
    lets = series.get('let') if isinstance(series.get('let'), dict) else {}
    errors = (numbers.CalcError, ValueError, OverflowError, ZeroDivisionError, TypeError)
    for name, formula in lets.items():
        try:
            value = float(_formula_eval(
                _formula_parse(_fill_formula_facts(formula, facts)), env))
        except errors:
            return None
        if not math.isfinite(value):
            return None
        env[name] = value
    try:
        value = float(_formula_eval(
            _formula_parse(_fill_formula_facts(series.get('expr'), facts)), env))
    except errors:
        return None
    return value if math.isfinite(value) else None


def _series_points(series, slide, facts, locale):
    pts = series.get('points')
    if isinstance(pts, list) and pts:
        out = []
        for point in pts:
            if not (isinstance(point, list) and len(point) >= 2):
                continue
            x = _fact_number(point[0], facts, locale)
            y = _fact_number(point[1], facts, locale)
            if x is not None and y is not None:
                out.append([x, y])
        return sorted(out, key=lambda p: p[0])
    if not isinstance(series.get('expr'), str):
        return []
    setup = _explore_setup(slide, facts, locale)
    if setup:
        lo, hi = setup['lo'], setup['hi']
        step = setup.get('step')
    else:
        x = slide.get('x') if isinstance(slide.get('x'), dict) else {}
        lo = _fact_number(x.get('min'), facts, locale)
        hi = _fact_number(x.get('max'), facts, locale)
        step = _fact_number(x.get('step'), facts, locale)
        if lo is None or hi is None or lo == hi:
            return []
    out = []
    if step is not None and step > 0 and hi > lo:
        total = round((hi - lo) / step)
        if total > 0 and abs(lo + total * step - hi) <= step * 1e-6:
            ks = list(range(total + 1)) if total <= 12 else sorted(
                {round(total * k / 10) for k in range(11)})
            for m in ks:
                at = round(lo + m * step, 10)
                value = _formula_value(series, at, facts)
                if value is not None:
                    out.append([at, value])
            return out
    for k in range(11):
        at = lo + (hi - lo) * k / 10
        value = _formula_value(series, at, facts)
        if value is not None:
            out.append([at, value])
    return out


def _sample_points(points, limit=20):
    if len(points) <= limit:
        return points
    step = max(1, len(points) // 10)
    sampled = [p for i, p in enumerate(points) if i % step == 0]
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled


def _table_open(caption, heads, cls=''):
    out = ['<table' + (f' class="{cls}"' if cls else '') + '>']
    if caption:
        out.append('<caption>' + html.escape(caption) + '</caption>')
    out.append('<thead><tr>' + ''.join(
        '<th scope="col">' + html.escape(head) + '</th>' for head in heads)
        + '</tr></thead><tbody>')
    return ''.join(out)


def _bar_table(slide, facts, ui, locale, caption):
    rows = [row for row in slide['data'] if isinstance(row, dict)]
    multi = bool(slide.get('stack') or slide.get('group'))
    unit = plain_text(slide.get('unit', ''), facts, locale)
    dec_slide = _slide_decimals(slide)
    out = []
    if not multi:
        values = [_fact_number(row.get('value'), facts, locale) for row in rows]
        dec = max(dec_slide, _needed_decimals([v for v in values if v is not None]))
        out.append(_table_open(caption, [ui['readLabel'], ui['readValue']]))
        for row, value in zip(rows, values):
            label = plain_text(row.get('label', ''), facts, locale)
            own = _bar_show_text(row, facts, locale)
            cell = _ch_show_text(own, unit, locale) if own is not None \
                else _format_number(value, dec, unit=unit, locale=locale)
            out.append('<tr><td>' + html.escape(label) + '</td><td>'
                       + html.escape(cell) + '</td></tr>')
        out.append('</tbody></table>')
        return ''.join(out)
    keys = slide.get('keys') if isinstance(slide.get('keys'), list) else None
    if not keys:
        first = next((row for row in rows
                      if isinstance(row.get('values'), dict)), None)
        keys = list(first['values']) if first else []
    raw_keys = list(keys)
    display_keys = [plain_text(k, facts, locale) for k in raw_keys]

    def values_of(row):
        values = row.get('values')
        if isinstance(values, list):
            raw = values
        elif isinstance(values, dict):
            raw = [values.get(k) for k in raw_keys]
        else:
            raw = []
        return [_fact_number(raw[i] if i < len(raw) else None, facts, locale)
                for i in range(len(raw_keys))]

    parsed = [(plain_text(row.get('label', ''), facts, locale), values_of(row), row)
              for row in rows]
    all_values = [v for _label, vals, _row in parsed for v in vals
                  if v is not None]
    dec = max(dec_slide, _needed_decimals(all_values))
    heads = [ui['readLabel']] + display_keys
    if slide.get('stack'):
        heads.append(ui['readTotal'])
    out.append(_table_open(caption, heads))
    for label, vals, row in parsed:
        cells = ['<td>' + html.escape(label) + '</td>']
        for value in vals:
            cells.append('<td>' + html.escape(
                _format_number(value, dec, unit=unit, locale=locale)) + '</td>')
        if slide.get('stack'):
            own = plain_text(row.get('show'), facts, locale) if row.get('show') is not None \
                else None
            if own is not None:
                total_text = _ch_show_text(own, unit, locale)
            else:
                total = sum(v for v in vals if v is not None)
                total_text = _format_number(total, dec, unit=unit, locale=locale)
            cells.append('<td>' + html.escape(total_text) + '</td>')
        out.append('<tr>' + ''.join(cells) + '</tr>')
    out.append('</tbody></table>')
    return ''.join(out)


def _line_table(slide, facts, ui, locale, caption, is_explore):
    series = [s for s in slide.get('series') or [] if isinstance(s, dict)]
    points_series = []
    for s in series:
        pts = _series_points(s, slide, facts, locale)
        if is_explore:
            pts = _sample_points(pts)
        if pts:
            points_series.append((s, pts))
    if not points_series:
        return ''
    xs = sorted({p[0] for _s, pts in points_series for p in pts})
    if is_explore:
        setup = _explore_setup(slide, facts, locale)
        cfg = slide.get('x') if isinstance(slide.get('x'), dict) else {}
        x_dec = setup['x_dec'] if setup else 0
        x_group = True
        x_unit = plain_text(cfg.get('unit', ''), facts, locale)
        y_opts = []
        for s, _pts in points_series:
            if setup:
                dec, auto = _explore_decimals(slide, s, setup, facts, locale)
            else:
                dec, auto = 0, False
            y_opts.append((dec, auto, plain_text(s.get('unit', ''), facts, locale)))
    else:
        year = slide.get('xformat') == 'year' or (
            bool(xs) and all(float(x).is_integer() and 1000 <= x <= 2999 for x in xs))
        x_dec = 0 if year else _needed_decimals(xs)
        x_group = not year
        x_unit = plain_text(slide.get('xunit', ''), facts, locale)
        y_dec = max(_slide_decimals(slide), _needed_decimals(
            [p[1] for _s, pts in points_series for p in pts]))
        y_unit = plain_text(slide.get('unit', ''), facts, locale)
        y_opts = [(y_dec, False, y_unit)] * len(points_series)
    x_cfg = slide.get('x') if isinstance(slide.get('x'), dict) else {}
    x_label = plain_text(x_cfg.get('label', ''), facts, locale) if x_cfg else ''
    heads = [x_label or ui['readX']] + [plain_text(s.get('name', ''), facts, locale)
                                       for s, _pts in points_series]
    out = [_table_open(caption, heads)]
    lookup = [dict((p[0], p[1]) for p in pts) for _s, pts in points_series]
    for x in xs:
        cells = ['<th scope="row">' + html.escape(_format_number(
            x, x_dec, group=x_group, unit=x_unit, locale=locale)) + '</th>']
        for (s, _pts), table, (dec, auto, unit) in zip(points_series, lookup, y_opts):
            if x in table:
                if is_explore:
                    text = _explore_value_text(s, table[x], dec, auto, facts, locale)
                else:
                    text = _format_number(table[x], dec, unit=unit, locale=locale)
                cells.append('<td>' + html.escape(text) + '</td>')
            else:
                cells.append('<td></td>')
        out.append('<tr>' + ''.join(cells) + '</tr>')
    out.append('</tbody></table>')
    return ''.join(out)


def _chart_table(slide, facts, ui, locale, caption=''):
    kind = slide.get('type')
    if kind == 'chart' and isinstance(slide.get('data'), list) and slide['data']:
        return _bar_table(slide, facts, ui, locale, caption)
    return _line_table(slide, facts, ui, locale, caption, kind == 'explore')


def _interp(points, x):
    if not points:
        return None
    if x <= points[0][0]:
        return points[0][1]
    for i in range(1, len(points)):
        if x <= points[i][0]:
            a, b = points[i - 1], points[i]
            if b[0] == a[0]:
                return b[1]
            return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
    return points[-1][1]


def _explore_max_abs(slide, series, setup, facts, locale):
    if isinstance(series.get('expr'), str):
        lo, top, step = setup['lo'], setup['top'], setup['step']
        samples = [lo + (top - lo) * k / 200 for k in range(201)]
        samples.extend(lo + k * step for k in range(setup['count'] + 1))
        best = 0.0
        for x in samples:
            value = _formula_value(series, x, facts)
            if value is not None and abs(value) > best:
                best = abs(value)
        return best
    pts = _series_points(series, slide, facts, locale)
    values = [abs(y) for x, y in pts
              if setup['lo'] - 1e-9 <= x <= setup['top'] + 1e-9]
    if not values:
        values = [abs(y) for _x, y in pts]
    return max(values) if values else 0.0


def _explore_decimals(slide, series, setup, facts, locale):
    explicit = series.get('decimals')
    if isinstance(explicit, (int, float)) and not isinstance(explicit, bool):
        return int(explicit), False
    decimals = setup['step_dec']
    max_abs = _explore_max_abs(slide, series, setup, facts, locale)
    if 0 < max_abs < 1:
        decimals = max(decimals, math.ceil(-math.log10(max_abs) - 1e-9))
    return decimals, True


def _explore_value_text(series, value, decimals, auto, facts, locale):
    count = decimals
    if auto and value != 0:
        while count < 12 and _round_value(value, count) == 0:
            count += 1
    return _format_number(value, count,
                          unit=plain_text(series.get('unit', ''), facts, locale),
                          locale=locale)


def _explore_say(slide, facts, locale):
    setup = _explore_setup(slide, facts, locale)
    values = {}
    if setup:
        cfg = slide.get('x') if isinstance(slide.get('x'), dict) else {}
        values['x'] = _format_number(
            setup['end'], setup['x_dec'], unit=plain_text(cfg.get('unit', ''), facts, locale),
            locale=locale)
        end = setup['end']
        for i, series in enumerate(slide.get('series') or []):
            if not isinstance(series, dict):
                continue
            if isinstance(series.get('expr'), str):
                value = _formula_value(series, end, facts)
            else:
                pts = _series_points(series, slide, facts, locale)
                value = _interp(pts, end) if pts else None
            if value is None:
                continue
            decimals, auto = _explore_decimals(slide, series, setup, facts, locale)
            values[chr(97 + i)] = _explore_value_text(
                series, value, decimals, auto, facts, locale)

    def rep(m):
        return values.get(m.group(1), '…')
    text = _resolve_raw(slide.get('say', ''), facts, locale)
    return re.sub(r'\{(\w)\}', rep, text)


def _chart_scale_info(slide, facts, locale):
    target = slide.get('target')
    target_val = _fact_number(target.get('value'), facts, locale) \
        if isinstance(target, dict) else None
    max_val = _fact_number(slide.get('max'), facts, locale) \
        if slide.get('max') is not None else None
    series = [s for s in slide.get('series') or [] if isinstance(s, dict)]
    if series:
        points = []
        for item in series:
            points.extend(_series_points(item, slide, facts, locale))
        xs = sorted({p[0] for p in points})
        if not points:
            return False, xs, 0
        y_vals = [p[1] for p in points]
        bottom, top = min(y_vals), max(y_vals)
        if max_val is not None:
            top = max(top, max_val)
        if target_val is not None:
            bottom = min(bottom, target_val)
            top = max(top, target_val)
        year = slide.get('xformat') == 'year' or (
            bool(xs) and all(float(x).is_integer() and 1000 <= x <= 2999 for x in xs))
        return year, xs, _nice_scale_decimals(bottom, top)
    data = slide.get('data') if isinstance(slide.get('data'), list) else []
    rows = [row for row in data if isinstance(row, dict)]
    multi = bool(slide.get('stack') or slide.get('group'))
    values = []
    if multi:
        keys = slide.get('keys') if isinstance(slide.get('keys'), list) else None
        if not keys:
            first = next((row for row in rows if isinstance(row.get('values'), dict)),
                         None)
            keys = list(first['values']) if first else []
        for row in rows:
            raw_values = row.get('values')
            if isinstance(raw_values, list):
                raw = raw_values
            elif isinstance(raw_values, dict):
                raw = [raw_values.get(k) for k in keys]
            else:
                raw = []
            vals = [_fact_number(raw[i] if i < len(raw) else None, facts, locale)
                    for i in range(len(keys))]
            vals = [v for v in vals if v is not None]
            if slide.get('stack'):
                values.append(sum(v for v in vals if v > 0))
                values.append(sum(v for v in vals if v < 0))
            else:
                values.extend(vals)
    else:
        values = [_fact_number(row.get('value'), facts, locale) for row in rows]
        values = [v for v in values if v is not None]
    if not values:
        return False, None, 0
    lo, hi = min(0.0, min(values)), max(0.0, max(values))
    if max_val is not None:
        hi = max(hi, max_val)
    if target_val is not None:
        lo = min(lo, target_val)
        hi = max(hi, target_val)
    return False, None, _nice_scale_decimals(lo, hi)


def _chart_caption(slide, facts, ui, locale, title):
    parts = [title] if title else []
    unit = plain_text(slide.get('unit', ''), facts, locale)
    xunit = plain_text(slide.get('xunit', ''), facts, locale)
    year, uniq_x, scale_dec = _chart_scale_info(slide, facts, locale)
    target = slide.get('target')
    if isinstance(target, dict):
        text = plain_text(target.get('label'), facts, locale) \
            if target.get('label') is not None else ''
        if text:
            raw = text
        else:
            value = _fact_number(target.get('value'), facts, locale)
            dec = max(_slide_decimals(slide), scale_dec)
            raw = _format_number(value, dec, unit=unit, locale=locale)
        parts.append(ui['readTarget'] + ': ' + raw)
    marker = slide.get('marker')
    if isinstance(marker, dict):
        text = plain_text(marker.get('label'), facts, locale) \
            if marker.get('label') is not None else ''
        if text:
            raw = text
        else:
            mv = _fact_number(marker.get('x'), facts, locale)
            xs = uniq_x if uniq_x else [mv]
            dec = 0 if year else _needed_decimals(xs)
            raw = 'x = ' + _format_number(mv, dec, group=not year, unit=xunit,
                                          locale=locale)
        parts.append(ui['readMarker'] + ': ' + raw)
    if slide.get('type') != 'chart' or not isinstance(slide.get('data'), list):
        names = [plain_text(s.get('name', ''), facts, locale)
                 for s in slide.get('series') or []
                 if isinstance(s, dict) and plain_text(s.get('name', ''), facts, locale)]
        if names:
            parts.append(ui['readSeries'] + ': ' + ', '.join(names))
    return '. '.join(parts)


def _chart_details(slide, facts, ui, locale):
    if slide.get('type') not in ('chart', 'explore'):
        return ''
    title = plain_text(slide.get('title', ''), facts, locale)
    caption = _chart_caption(slide, facts, ui, locale, title)
    table = _chart_table(slide, facts, ui, locale, caption)
    summary = ui['readChartData'] + (': ' + title if title else '')
    return ('<details class="chart-data"><summary>' + html.escape(summary) + '</summary>'
            + table + '</details>')


def _slide_heading(slide, entry, deck, facts, ui, locale=None):
    if entry['auto']:
        return plain_text(entry['section'].get('title', ''), facts, locale) or ui['readSection']
    kind = slide.get('type')
    if kind == 'statement':
        text = slide.get('text') or slide.get('title')
        if isinstance(text, str) and text.strip():
            return plain_text(text, facts, locale)
    if kind == 'quiz':
        if isinstance(slide.get('question'), str) and slide['question'].strip():
            return plain_text(slide['question'], facts, locale)
    if kind == 'cover':
        return plain_text(slide.get('title') or deck.get('title', ''), facts, locale)
    if kind == 'thanks':
        words = deck.get('words') or {}
        return plain_text(slide.get('title') or words.get('thanks') or 'Thank you', facts, locale)
    if kind == 'picture':
        return plain_text(slide.get('title') or slide.get('say') or ui['readPicture'], facts, locale)
    if kind == 'quote':
        text = slide.get('text') or slide.get('title')
        if isinstance(text, str) and text.strip():
            return plain_text(text, facts, locale)
        return ui['readQuote']
    if kind == 'number':
        if isinstance(slide.get('title'), str) and slide['title'].strip():
            return plain_text(slide['title'], facts, locale)
        return plain_text(slide.get('number', ''), facts, locale)
    for key in ('title', 'question', 'text'):
        if isinstance(slide.get(key), str) and slide[key].strip():
            return plain_text(slide[key], facts, locale)
    return ui['readSlide'].replace('{n}', '').strip() or ui['readSlide']


def _image_key(uri):
    return hashlib.sha256(uri.encode('utf-8')).hexdigest()[:16]


def _image_tag(slide, facts, locale=None):
    if isinstance(slide.get('image'), str) and slide['image'].startswith('data:'):
        key = _image_key(slide['image'])
        return ('<img class="read-figure" data-read-key="' + key + '" src="'
                + html.escape(slide['image'])
                + '" alt="' + _esc(slide.get('image_alt', ''), facts, locale) + '">')
    return ''


def _vote_shares(counts, total):
    exact = [n / total * 100 for n in counts]
    out = [math.floor(x) for x in exact]
    left = max(0, 100 - sum(out))
    order = sorted(range(len(exact)),
                   key=lambda k: (-(exact[k] - math.floor(exact[k])), k))
    for k in range(left):
        out[order[k % len(order)]] += 1
    return out


def _clock_text(total, locale):
    minutes, seconds = divmod(int(total), 60)
    if minutes < 60:
        text = f'{minutes}:{seconds:02d}'
    else:
        hours, minutes = divmod(minutes, 60)
        text = f'{hours}:{minutes:02d}:{seconds:02d}'
    return _local_digits(text, locale)


def _cover_repeats(slide, deck, facts, locale=None):
    if not isinstance(slide, dict) or slide.get('type') != 'cover':
        return False, False
    deck_title = plain_text(deck.get('title', ''), facts, locale).strip()
    deck_sub = plain_text(deck.get('subtitle', ''), facts, locale).strip()
    title = plain_text(slide.get('title') or deck.get('title', ''), facts, locale).strip()
    sub = plain_text(slide.get('subtitle') or deck.get('subtitle', ''), facts, locale).strip()
    return title == deck_title, bool(deck_sub) and sub == deck_sub


def _fallback_content(slide, entry, deck, facts, ui, locale):
    kind = entry['type']
    p = lambda text, tag='p', cls='': (
        f'<{tag} class="{cls}" dir="auto">{rich_text(text, facts, locale)}</{tag}>'
        if text not in (None, '') else '')
    if kind == 'section':
        speaker = entry['section'].get('speaker') if entry['auto'] \
            else slide.get('speaker')
        return p(speaker, 'p', 'read-speaker')
    if entry['auto']:
        speaker = entry['section'].get('speaker')
        return p(speaker, 'p', 'read-speaker')
    out = []
    words = deck.get('words') or {}
    if kind == 'cover':
        _dup_title, dup_sub = _cover_repeats(slide, deck, facts, locale)
        out.append(_image_tag(slide, facts, locale))
        sub_cls = 'read-sub read-dup-sub' if dup_sub else 'read-sub'
        out.append(p(slide.get('subtitle') or deck.get('subtitle', ''), 'p', sub_cls))
        left = slide.get('left') or deck.get('event', '')
        top = ' | '.join(x for x in (plain_text(left, facts, locale),
                                     plain_text(slide.get('right', ''), facts, locale)) if x)
        out.append(p(top, 'p', 'read-meta'))
    elif kind == 'statement':
        out.append(_image_tag(slide, facts, locale))
        out.append(p(slide.get('sub'), 'p', 'read-sub'))
    elif kind == 'points':
        items = slide.get('items') or []
        out.append('<ul class="read-list">' + ''.join(
            '<li><strong>' + _esc(it.get('head', ''), facts, locale) + '</strong>'
            + (' ' + rich_text(it.get('text', ''), facts, locale) if it.get('text') else '')
            + '</li>' for it in items if isinstance(it, dict)) + '</ul>')
    elif kind == 'number':
        unit = plain_text(slide.get('unit', ''), facts, locale)
        out.append('<p class="read-number" dir="auto"><strong>'
                   + _esc(slide.get('number', ''), facts, locale) + '</strong>'
                   + (' ' + html.escape(unit) if unit else '') + '</p>')
        out.append(p(slide.get('text'), 'p'))
    elif kind == 'compare':
        for side in ('a', 'b'):
            s = slide.get(side) or {}
            value = plain_text(s.get('value', ''), facts, locale)
            unit = plain_text(s.get('unit', ''), facts, locale)
            out.append('<p dir="auto"><strong>' + _esc(s.get('head', ''), facts, locale)
                       + ':</strong> ' + html.escape(value + (' ' + unit if unit else ''))
                       + (' - ' + rich_text(s.get('text', ''), facts, locale) if s.get('text') else '')
                       + '</p>')
        out.append(p(slide.get('verdict'), 'p', 'read-verdict'))
    elif kind == 'chart':
        out.append(p(slide.get('caption'), 'p', 'read-caption'))
        out.append(p(slide.get('say'), 'p'))
        out.append(_chart_details(slide, facts, ui, locale))
    elif kind == 'explore':
        out.append(p(slide.get('caption'), 'p', 'read-caption'))
        series = [plain_text(s.get('name', ''), facts, locale)
                  for s in slide.get('series') or [] if isinstance(s, dict)]
        if series:
            out.append(p(', '.join(series), 'p', 'read-legend'))
        x = slide.get('x') if isinstance(slide.get('x'), dict) else {}
        setup = _explore_setup(slide, facts, locale)
        if setup:
            lbl = plain_text(x.get('label', ''), facts, locale) or ui['readValue']
            unit = plain_text(x.get('unit', ''), facts, locale)
            lo = _format_number(setup['lo'], setup['x_dec'], unit=unit, locale=locale)
            hi = _format_number(setup['hi'], setup['x_dec'], unit=unit, locale=locale)
            out.append(p(f'{lbl}: {lo} to {hi}', 'p', 'read-range'))
        say = _explore_say(slide, facts, locale)
        out.append('<p dir="auto">' + html.escape(say) + '</p>'
                   if say else '')
        out.append(_chart_details(slide, facts, ui, locale))
    elif kind == 'quiz':
        opts = slide.get('options') or []
        answer = slide.get('answer')
        out.append('<ol class="read-options">')
        for i, opt in enumerate(opts):
            mark = ' (' + ui['readAnswer'] + ')' if i == answer else ''
            text = rich_text(str(opt), facts, locale) + html.escape(mark)
            out.append(f'<li>{("<strong>" + text + "</strong>") if i == answer else text}</li>')
        out.append('</ol>')
        out.append(p(slide.get('why'), 'p', 'read-why'))
    elif kind == 'vote':
        opts = slide.get('options') or []
        example = slide.get('example')
        counts = None
        shares = None
        if isinstance(example, list) and len(example) == len(opts) and opts:
            try:
                counts = [max(0, int(round(float(x)))) if isinstance(x, (int, float))
                          and not isinstance(x, bool) else 0 for x in example]
            except (TypeError, ValueError):
                counts = None
            total = sum(counts) if counts else 0
            if total > 0:
                shares = _vote_shares(counts, total)
        out.append('<ol class="read-options" aria-label="' + _esc(ui['readVotes']) + '">')
        for i, opt in enumerate(opts):
            name = opt.get('head', '') if isinstance(opt, dict) else str(opt)
            text = _esc(name, facts, locale)
            if shares and i < len(shares):
                pct = _format_number(shares[i], 0, unit='%', locale=locale)
                text += ' (' + html.escape(pct) + ')'
            out.append(f'<li>{text}</li>')
        out.append('</ol>')
        if shares:
            out.append('<p class="read-example" dir="auto">'
                       + _esc(words.get('example', 'Example votes'), facts, locale) + '</p>')
        out.append(p(slide.get('verdict'), 'p', 'read-verdict'))
    elif kind == 'steps':
        items = slide.get('items') or []
        out.append('<ol class="read-steps">' + ''.join(
            '<li><strong>' + _esc(str(it.get('when', i + 1)), facts, locale) + ' '
            + _esc(it.get('head', ''), facts, locale) + '</strong>'
            + (' ' + rich_text(it.get('text', ''), facts, locale) if it.get('text') else '')
            + '</li>' for i, it in enumerate(items) if isinstance(it, dict)) + '</ol>')
    elif kind == 'picture':
        out.append(_image_tag(slide, facts, locale))
        out.append(p(slide.get('say'), 'p'))
    elif kind == 'thanks':
        out.append(_image_tag(slide, facts, locale))
        out.append(p(slide.get('text'), 'p', 'read-sub'))
    elif kind == 'custom':
        if isinstance(slide.get('html'), str) and slide['html'].strip():
            safe_html = re.sub(r'</noscript', '&lt;/noscript', slide['html'], flags=re.I)
            out.append('<div class="read-custom" dir="auto">' + safe_html + '</div>')
    elif kind == 'table':
        cols = slide.get('columns') or []
        rows = slide.get('rows') or []
        if cols:
            title = plain_text(slide.get('title', ''), facts, locale)
            out.append(_table_open(
                title, [plain_text(c, facts, locale) for c in cols], 'read-table'))
            for row in rows:
                out.append('<tr>' + ''.join('<td>' + html.escape(
                    plain_text(c, facts, locale)) + '</td>' for c in row) + '</tr>')
            out.append('</tbody></table>')
    elif kind == 'quote':
        out.append(_image_tag(slide, facts, locale))
        text = slide.get('text') or slide.get('title') or ''
        out.append('<blockquote class="read-quote" dir="auto">'
                   + rich_text(text, facts, locale) + '</blockquote>')
        who = ' - '.join(x for x in (plain_text(slide.get('who', ''), facts, locale),
                                     plain_text(slide.get('role', ''), facts, locale)) if x)
        if who:
            out.append('<p class="read-who" dir="auto">' + html.escape(who) + '</p>')
    elif kind == 'break':
        mins = _fact_number(slide.get('minutes'), facts, locale)
        total = round(mins * 60) if mins is not None and mins > 0 else 300
        out.append('<p class="read-meta read-clock">' + _clock_text(total, locale) + '</p>')
        out.append(p(slide.get('text'), 'p'))
    elif kind == 'code':
        out.append('<pre class="read-code"><code>' + _esc(slide.get('code', ''), facts) + '</code></pre>')
    elif kind == 'callouts':
        out.append(_image_tag(slide, facts, locale))
        items = slide.get('items') or []
        if items:
            out.append('<ul class="read-list">' + ''.join(
                '<li>' + rich_text(it.get('text', ''), facts, locale) + '</li>'
                for it in items if isinstance(it, dict)) + '</ul>')
    names = deck.get('names') if kind in ('cover', 'thanks') else None
    if isinstance(names, list) and names:
        out.append('<p class="read-names" dir="auto">' + ', '.join(
            html.escape(plain_text(n, facts, locale)) for n in names) + '</p>')
    if slide.get('source'):
        out.append('<p class="read-source" dir="auto">'
                   + rich_text(slide['source'], facts, locale) + '</p>')
    return ''.join(x for x in out if x)


def _notes_html(text, ui):
    if not text:
        return ''
    paras = [html.escape(line) for line in text.splitlines() if line.strip()]
    body = '<br>'.join(paras)
    label = html.escape(ui['readNotes'])
    return (f'<aside class="read-notes" aria-label="{label}">'
            f'<p class="read-notes-title">{label}</p>'
            f'<p class="read-notes-body" dir="auto">{body}</p></aside>')


def fallback_html(clean, entries, sections, backup, notes_by_slide, ui, locale):
    facts = clean['facts']
    deck = clean['deck']
    out = ['<div class="read-fallback">']
    for sec in sections:
        if not sec['auto']:
            out.append('<h2 class="read-section-title" id="sec-' + str(sec['k'])
                       + '" dir="auto">'
                       + html.escape(plain_text(sec['title'], facts, locale)
                                     or ui['readSection'])
                       + '</h2>')
        for entry in entries:
            if entry['k'] != sec['k'] or entry['kind'] == 'backup':
                continue
            slide = entry['slide'] or {'type': 'section'}
            out.append(_fallback_article(entry, slide, deck, facts, notes_by_slide,
                                         ui, locale))
    if backup:
        out.append('<h2 class="read-section-title" id="sec-backup">'
                   + html.escape(ui['readBackup']) + '</h2>')
        for entry in backup:
            out.append(_fallback_article(entry, entry['slide'], deck, facts,
                                         notes_by_slide, ui, locale))
    out.append('</div>')
    return '\n'.join(out)


def _fallback_article(entry, slide, deck, facts, notes_by_slide, ui, locale):
    heading = _slide_heading(slide, entry, deck, facts, ui, locale)
    dup_title, _dup_sub = _cover_repeats(slide, deck, facts, locale)
    classes = []
    if entry['auto']:
        hid = f"sec-{entry['k']}"
        h = f'<h2 id="{hid}" dir="auto">{html.escape(heading)}</h2>'
    elif entry['type'] == 'section':
        hid = f"h-{entry['id']}"
        h = f'<h2 id="{hid}" dir="auto">{html.escape(heading)}</h2>'
    else:
        hid = f"h-{entry['id']}"
        if entry['type'] == 'quote':
            classes.append('read-hidden-heading')
        if dup_title:
            classes.append('read-dup-title')
        cls = f' class="{" ".join(classes)}"' if classes else ''
        h = f'<h3 id="{hid}"{cls} dir="auto">{html.escape(heading)}</h3>'
    if dup_title:
        label = 'reader-title'
    else:
        label = hid
    content = _fallback_content(slide, entry, deck, facts, ui, locale)
    notes = notes_by_slide.get(entry['id'], '')
    article_cls = 'read-fallback-slide'
    if (entry['type'] == 'cover' and dup_title and _dup_sub and not notes
            and not slide.get('image') and not slide.get('left')
            and not slide.get('right') and not deck.get('event')
            and not deck.get('names')):
        article_cls += ' read-cover-empty'
    return (f'<article class="{article_cls}" '
            f'data-type="{html.escape(entry["type"])}" '
            f'id="read-{html.escape(entry["id"])}" aria-labelledby="{label}">'
            f'{h}{content}{_notes_html(notes, ui)}</article>')


def _toc_html(sections, facts, ui, locale):
    items = []
    for i, sec in enumerate(sections, 1):
        title = plain_text(sec['title'], facts, locale) or ui['readSection']
        num = _local_digits(str(i), locale)
        items.append(f'<li><span class="reader-toc-num" aria-hidden="true">{num}.</span> '
                     f'<a href="#{html.escape(sec["target"])}">'
                     f'{html.escape(title)}</a></li>')
    label = html.escape(ui['readContents'])
    return (f'<nav class="reader-toc" aria-label="{label}">'
            f'<p class="reader-toc-title">{label}</p>'
            '<ol class="reader-toc-list">' + ''.join(items) + '</ol></nav>')


# ---------- page ----------

_TAG_CSS = {tag: re.compile(r'(?<![\w.#-])' + tag + r'(?![\w-])')
            for tag in ('h1', 'h2', 'h3')}
_IMG_PREFIX = '@read-img:'


def _tag_css(text):
    for tag, pattern in _TAG_CSS.items():
        text = pattern.sub(f':is({tag},.read-{tag})', text)
    return text


def _placeholder_slide(slide):
    if isinstance(slide, dict) and isinstance(slide.get('image'), str) \
            and slide['image'].startswith('data:image/'):
        slide['image'] = _IMG_PREFIX + _image_key(slide['image'])


def _placeholder_deck(deck, footer_logo=''):
    out = copy.deepcopy(deck)
    for section in out.get('sections') or []:
        if isinstance(section, dict):
            for slide in section.get('slides') or []:
                _placeholder_slide(slide)
    for slide in out.get('backup') or []:
        _placeholder_slide(slide)
    brand = out.get('brand')
    if isinstance(brand, dict) and footer_logo:
        key = _IMG_PREFIX + _image_key(footer_logo)
        for field in ('logo', 'logo_dark'):
            if brand.get(field) == footer_logo:
                brand[field] = key
    return out


def _footer_logo(deck):
    brand = deck.get('brand') if isinstance(deck.get('brand'), dict) else {}
    logo = brand.get('logo') or brand.get('logo_dark')
    return logo if isinstance(logo, str) and logo.startswith('data:image/') else ''


def _brand_footer_html(deck, facts, locale=None):
    brand = deck.get('brand') if isinstance(deck.get('brand'), dict) else {}
    logo = brand.get('logo') or brand.get('logo_dark')
    footer = plain_text(brand.get('footer', ''), facts, locale) if brand.get('footer') else ''
    if not logo and not footer:
        return ''
    parts = []
    if logo:
        alt = _esc(brand.get('logo_alt', ''), facts, locale)
        key = f' data-read-key="{_image_key(logo)}"' if _footer_logo(deck) else ''
        parts.append('<img class="reader-brand-logo"' + key + ' src="' + html.escape(logo)
                     + '" alt="' + alt + '">')
    if footer:
        parts.append('<span dir="auto">' + html.escape(footer) + '</span>')
    return '<footer class="reader-brand">' + ''.join(parts) + '</footer>\n'


def page_html(clean, opts, stats):
    deck = clean['deck']
    facts = clean['facts']
    style = deck['style']
    entries, sections, backup = build_order(deck)
    notes_by_slide = {}
    for entry in entries:
        if entry['kind'] == 'backup':
            ref = ('backup', entry['b'])
        elif entry['auto']:
            continue
        else:
            ref = (entry['k'], entry['j'])
        if ref in clean['notes']:
            notes_by_slide[entry['id']] = clean['notes'][ref]
    lang = deck.get('lang', 'en')
    direction = deck.get('dir', 'ltr')
    with_notes = bool(opts.get('with_notes'))
    ui = _ui_words(deck)
    locale = _locale_for(deck)
    title = plain_text(deck.get('title', ''), facts, locale)
    subtitle = plain_text(deck.get('subtitle', ''), facts, locale)
    kicker = ui['readHandout'] if with_notes else ui['readCopy']
    headings = {e['id']: _slide_heading(e['slide'] or {'type': 'section'},
                                         e, deck, facts, ui, locale)
                for e in entries}
    fallback_body = fallback_html(
        clean, entries, sections, backup, notes_by_slide, ui, locale)
    share_data = {
        'kit': VERSION,
        'deck': _placeholder_deck(deck, _footer_logo(deck)),
        'facts': facts,
        'custom_js': clean.get('custom_js', ''),
        'custom_css': _tag_css(clean.get('custom_css', '')),
        'notes': notes_by_slide if with_notes else {},
        'headings': headings,
        'ui': {**ui, 'with_notes': with_notes, 'backup': len(backup)},
    }
    data_text = json.dumps(share_data, ensure_ascii=False, separators=(',', ':'))
    data_text = data_text.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    reader_css = minify_css(read_text(KIT / 'scripts' / 'kit' / 'reader.css',
                                      'Reader stylesheet'))
    reader_js = minify_js(read_text(KIT / 'scripts' / 'kit' / 'reader.js', 'Reader script'))
    style_css = read_text(KIT / 'styles' / style / 'style.css', 'Style file')
    style_js = read_text(KIT / 'styles' / style / 'style.js', 'Style script')
    icons = used_icons(deck)
    subset_text = (json.dumps(deck, ensure_ascii=False)
                   + json.dumps(facts, ensure_ascii=False)
                   + clean.get('custom_js', '') + clean.get('custom_css', '')
                   + ' '.join(notes_by_slide.values())
                   + ' ' + ' '.join(ui.values()))
    brand_settings = deck.get('brand') if isinstance(deck.get('brand'), dict) else {}
    accent = deck.get('accent') or brand_settings.get('accent')
    accent_text = deck.get('accent_text') or brand_settings.get('accent_text')
    tint = brand_css(accent, accent_text) if accent else ''
    notices = ''
    notice_fn = getattr(page_module, '_notices_comment', None)
    if callable(notice_fn):
        try:
            notices = notice_fn(style) + '\n'
        except Exception:
            notices = ''
    banner = ''
    if with_notes:
        banner = ('<p class="reader-banner" role="note">'
                  + html.escape(ui['readHandout']) + '</p>')
    head = (
        '<!DOCTYPE html>\n'
        f'<html lang="{html.escape(lang)}" dir="{html.escape(direction)}">'
        '<head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1">'
        f'<title>{html.escape(title)}</title>\n'
        f'<meta name="generator" content="slides-kit {VERSION}, reader {style}">\n'
        f'{notices}'
        '<noscript><style>.js-only{display:none}'
        'html body > noscript#read-fallback.read-fallback-wrap{display:block}'
        '@media print{html body > noscript#read-fallback.read-fallback-wrap{display:block!important}'
        'html body:not(.reading):not(.showing) #stage{display:none!important}}'
        '</style></noscript>\n'
        f'<style>{font_css(style, subset_text)}\n'
        f'{_tag_css(neutral_css(engine_css(deck, style, False, deck.get("brand"))))}\n'
        f'{_tag_css(minify_css(filter_css(neutral_css(style_css), style)))}\n'
        f'{tint}</style>\n'
        f'<style class="reader-css">{reader_css}</style></head><body>\n'
    )
    top = (
        '<header class="reader-top">'
        f'<p class="reader-kicker">{html.escape(kicker)}</p>'
        f'{banner}'
        f'<h1 class="reader-title" id="reader-title" dir="auto">{html.escape(title)}</h1>'
        + (f'<p class="reader-sub" dir="auto">{html.escape(subtitle)}</p>' if subtitle else '')
        + _toc_html(sections, facts, ui, locale)
        + '<div class="reader-actions"><button type="button" id="show-slides" '
          'class="js-only">' + html.escape(ui['readShowSlides']) + '</button></div>'
        + '</header>\n'
    )
    stage = (f'<main id="stage" class="style-{html.escape(style)}" aria-label="'
             + html.escape(ui['readSlides']) + '"></main>\n')
    brand_footer = _brand_footer_html(deck, facts, locale)
    fallback = '<noscript id="read-fallback" class="read-fallback-wrap">' + fallback_body + '</noscript>\n'
    show_exit = ('<button type="button" id="leave-show" class="show-only">'
                 + html.escape(ui['readPage']) + '</button>\n')
    icons_json = json.dumps(icons, ensure_ascii=False).replace('<', '\\u003c')
    scripts = (
        f'<script>window.KIT={{shared:true}};window.KIT_ART={{}};window.KIT_PARTS={{}};'
        f'window.KIT_ICONS={icons_json};</script>\n'
        f'<script>{minify_js(neutral_css(style_js))}</script>\n'
        f'<script type="application/json" id="share-data">{data_text}</script>\n'
        '<script>(function(){var d=JSON.parse(document.getElementById("share-data").textContent);'
        'try{var ns=document.getElementById("read-fallback"),map={};'
        'var scan=function(list){for(var i=0;i<list.length;i++){'
        'var k=list[i].getAttribute("data-read-key"),s=list[i].getAttribute("src");'
        'if(k&&s&&!(k in map))map[k]=s;}};'
        'if(ns&&ns.textContent){var doc=new DOMParser().parseFromString(ns.textContent,"text/html");'
        'scan(doc.querySelectorAll("img[data-read-key]"));}'
        'scan(document.querySelectorAll(".reader-brand img[data-read-key]"));'
        'var fix=function(v){if(typeof v==="string"){'
        'if(v.slice(0,10)==="@read-img:"){var k=v.slice(10);'
        'return Object.prototype.hasOwnProperty.call(map,k)?map[k]:"";}return v;}'
        'if(Array.isArray(v)){for(var j=0;j<v.length;j++)v[j]=fix(v[j]);return v;}'
        'if(v&&typeof v==="object"){for(var key in v)v[key]=fix(v[key]);return v;}return v;};'
        'd.deck=fix(d.deck);}catch(e){}window.KIT_SHARE_DATA=d;'
        'if(d.custom_css){var st=document.createElement("style");st.textContent=d.custom_css;'
        'var rc=document.head.querySelector("style.reader-css");'
        'if(rc)rc.before(st);else document.head.appendChild(st);}'
        'if(d.custom_js){var sc=document.createElement("script");sc.textContent=d.custom_js;'
        'document.documentElement.appendChild(sc);}'
        'window.KIT_SOURCE={kit:d.kit,deck:d.deck,facts:d.facts};})();</script>\n'
        f'<script>{engine_js(deck, False, deck.get("brand"))}</script>\n'
        f'<script>{reader_js}</script>\n'
    )
    return (head + top + stage + brand_footer + fallback + show_exit
            + scripts + '</body></html>')


# ---------- report ----------

def report_text(clean, stats, opts, out_path, entries, sections, backup):
    deck = clean['deck']
    facts = clean['facts']
    lines = [f'Wrote {out_path} ({out_path.stat().st_size // 1024} KB)', '']
    if opts.get('with_notes'):
        lines.append('Handout with speaker notes: the notes are under each slide in this file.')
        lines.append('Do not send this file to the audience.')
        lines.append('')
    removed = []
    if stats['notes'] and not opts.get('with_notes'):
        n = stats['notes']
        removed.append(f'Speaker notes on {n} slide{"s" if n != 1 else ""}')
    if stats['qa']:
        n = stats['qa']
        removed.append(f'{n} question{"s" if n != 1 else ""} and '
                       f'answer{"s" if n != 1 else ""} (qa)')
    if stats['handover']:
        n = stats['handover']
        removed.append(f'{n} handover line{"s" if n != 1 else ""}')
    if stats['timing']:
        n = stats['timing']
        removed.append(f'Speaker timing and pacing ({n} field{"s" if n != 1 else ""})')
    if stats['optional']:
        n = stats['optional']
        removed.append(f'{n} optional slide mark{"s" if n != 1 else ""}')
    if stats['backup']:
        n = stats['backup']
        removed.append(f'{n} backup slide{"s" if n != 1 else ""} (use --backup to include)')
    if stats['unused_facts']:
        n = stats['unused_facts']
        removed.append(f'{n} unused fact{"s" if n != 1 else ""}')
    if stats['fact_meta']:
        n = stats['fact_meta_facts']
        removed.append(f'{n} fact{"s" if n != 1 else ""} with source, status or url details')
    if stats['x_fields']:
        n = stats['x_fields']
        removed.append(f'{n} private x_ field{"s" if n != 1 else ""}')
    if stats['custom_comments']:
        n = stats['custom_comments']
        removed.append(f'{n} comment{"s" if n != 1 else ""} in custom code and HTML')
    if stats['changed_keys']:
        n = len(stats['changed_keys'])
        removed.append(f'hidden photo data from {n} photo{"s" if n != 1 else ""}')
    if stats['image_paths']:
        n = stats['image_paths']
        removed.append(f'{n} picture or brand file path{"s" if n != 1 else ""} '
                       '(files are inside)')
    if stats['names']:
        n = stats['names']
        removed.append(f'{n} name{"s" if n != 1 else ""} '
                       '(cover and section titles) because of --no-names')
    if stats['other']:
        removed.append(f'{stats["other"]} other authoring fields')
    removed.append('the deck source block (this file cannot be rebuilt with --extract)')
    lines.append('Left out:')
    for item in removed:
        lines.append(f'- {item}')
    lines.append('')
    inside = []
    names = deck.get('names')
    if isinstance(names, list) and names:
        inside.append('Names on the cover: ' + ', '.join(
            plain_text(n, facts) for n in names))
    speakers = []
    for sec in deck.get('sections', []):
        sp = plain_text(sec.get('speaker', ''), facts)
        if sp and sp not in speakers:
            speakers.append(sp)
    if speakers:
        inside.append('Speaker names on section titles: ' + ', '.join(speakers))
    emails = 0
    urls = 0
    deck_text = _resolve_raw(json.dumps(
        {k: deck.get(k) for k in ('title', 'subtitle', 'event', 'names') if k in deck},
        ensure_ascii=False), facts)
    if _EMAIL_RE.search(deck_text):
        emails += 1
    if _URL_RE.search(deck_text):
        urls += 1
    for entry in entries:
        slide = entry['slide']
        if not slide:
            continue
        text = _resolve_raw(json.dumps(slide, ensure_ascii=False), facts)
        if _EMAIL_RE.search(text):
            emails += 1
        if _URL_RE.search(text):
            urls += 1
    if emails:
        inside.append(f'{emails} slide{"s" if emails != 1 else ""} '
                      f'show{"s" if emails == 1 else ""} an email address')
    if urls:
        inside.append(f'{urls} slide{"s" if urls != 1 else ""} '
                      f'show{"s" if urls == 1 else ""} a web address')
    if deck.get('backup') and backup:
        n = len(backup)
        inside.append(f'{n} backup slide{"s" if n != 1 else ""} included (--backup)')
    interactive = sum(1 for e in entries if e['type'] in ('vote', 'quiz', 'explore', 'custom'))
    if interactive:
        inside.append(f'{interactive} interactive slide{"s keep" if interactive != 1 else " keeps"} '
                      'the code that makes it work')
    if clean.get('custom_js'):
        size = len(clean['custom_js'])
        label = f'{size // 1024} KB' if size >= 1024 else f'{size} bytes'
        inside.append(f'Custom drawings and code are included (custom.js, {label})')
    if clean.get('custom_css'):
        inside.append('Custom styles are included (custom.css)')
    if stats['image_keys']:
        n = len(stats['image_keys'])
        inside.append(f'{n} picture{"s" if n != 1 else ""} embedded')
    if opts.get('with_notes'):
        inside.append('Speaker notes are included under each slide (--with-notes)')
    lines.append('Still inside (check before sending):')
    if inside:
        for item in inside:
            lines.append(f'- {item}')
    else:
        lines.append('- Slides only.')
    return '\n'.join(lines) + '\n'


def default_out(source):
    path = Path(source)
    if path.is_dir():
        return path / 'out' / f'{path.resolve().name}-share.html'
    parent = path.parent
    if (parent.name == 'out' and parent.parent.name
            and path.stem.startswith(parent.parent.name)):
        return parent / f'{parent.parent.name}-share.html'
    return path.with_name(path.stem + '-share.html')


def share(source, out=None, style=None, backup=False, no_names=False,
          with_notes=False):
    source_path = Path(source)
    opts = {'backup': backup, 'no_names': no_names, 'with_notes': with_notes}
    stats = _new_stats()
    data = load_input(source_path, stats)
    if style:
        data['deck'] = {**data['deck'], 'style': style}
    data['deck'] = languages.for_deck(data['deck'])
    clean = sanitize(data, opts, stats)
    entries, sections, backup_entries = build_order(clean['deck'])
    if out is None:
        out_path = default_out(source_path)
    else:
        out_path = Path(out)
        if out_path.is_dir():
            out_path = out_path / (
                f'{source_path.resolve().name}-share.html' if source_path.is_dir()
                else f'{source_path.stem}-share.html')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    page = page_html(clean, opts, stats)
    out_path.write_text(page, encoding='utf-8')
    report = report_text(clean, stats, opts, out_path, entries, sections, backup_entries)
    return out_path, report
