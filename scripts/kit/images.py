"""Find, clean and embed the pictures a deck folder uses."""
import base64
import difflib
import io
import json
import posixpath
import re
import struct
import sys
import urllib.parse
from pathlib import Path

from .errors import KitError

try:
    from PIL import Image, ImageOps
    try:
        from PIL import ImageCms
    except ImportError:
        ImageCms = None
    HAVE_PILLOW = True
except ImportError:
    Image = ImageOps = ImageCms = None
    HAVE_PILLOW = False

_SIZE_NOTE = ('Pillow is not installed, so photos stay large. Install it for smaller files: '
              '{python} -m pip install Pillow')
_PIP = '{python} -m pip install Pillow'
_IMAGE_FIELDS = ('image', 'logo', 'logo_dark')
_SAFE_PNG = {
    b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS', b'iCCP', b'sRGB', b'gAMA', b'cHRM',
    b'cICP', b'acTL', b'fcTL', b'fdAT', b'bKGD', b'sBIT', b'hIST', b'pHYs',
}
_FORMAT_MIME = {
    'jpeg': 'image/jpeg', 'png': 'image/png', 'gif': 'image/gif',
    'webp': 'image/webp', 'svg': 'image/svg+xml',
}
_CACHE = {}
_CACHE_LIMIT = 64


class Report:
    """Collects the image report, warnings and prepared photo details."""

    def __init__(self):
        self.images = []
        self.warnings = []
        self.notes = []
        self._seen = set()
        self._warned = set()

    def warn(self, message):
        if message not in self._warned:
            self._warned.add(message)
            self.warnings.append(message)

    def note(self, message):
        if message not in self.notes:
            self.notes.append(message)

    def add(self, ref, path, mime, info):
        key = str(path.resolve())
        if key in self._seen:
            return
        self._seen.add(key)
        self.images.append({
            'ref': ref, 'name': path.name,
            'path': str(path), 'mime': mime, 'info': info,
        })
        for warning in info.get('warnings', ()):
            self.warn(warning)

    def summary(self):
        """Return the one-line report for the person, or '' when there are no pictures."""
        if not self.images:
            return ''
        count = len(self.images)
        old = sum(item['info']['original_bytes'] for item in self.images)
        new = sum(item['info']['bytes'] for item in self.images)
        line = f"{count} photo{'s' if count != 1 else ''}, {_size_text(old)} became {_size_text(new)}"
        places = [item['name'] for item in self.images if item['info'].get('location_removed')]
        if places:
            line += '; location data removed from ' + ', '.join(places)
        else:
            hidden = [item['name'] for item in self.images if item['info'].get('removed')]
            if hidden:
                line += '; hidden data removed from ' + ', '.join(hidden)
        return line

    def text(self):
        lines = []
        line = self.summary()
        if line:
            lines.append(line)
        lines.extend(self.notes)
        lines.extend(f'Warning: {warning}' for warning in self.warnings)
        return '\n'.join(lines)


def _size_text(number):
    if number >= 1_000_000:
        return f'{number / 1_000_000:.1f} MB'
    if number >= 1000:
        return f'{number / 1000:.0f} KB'
    return f'{number} B'


# --- finding references -------------------------------------------------------

_PREFIX = re.compile(r'^(?:\./)?images[/\\]', re.IGNORECASE)
_ATTR = re.compile(
    r'''(?i)(?<![\w-])(?:src|href)\s*=\s*'''
    r'''(?:\\?(["'])([^\r\n]*?)\\?\1|([^\s"'<>]+))'''
)
_QUOTES = (
    re.compile(r'"((?:\\.|[^"\\\r\n])*)"'),
    re.compile(r"'((?:\\.|[^'\\\r\n])*)'"),
    re.compile(r'`([^`\r\n]*)`'),
)


def _looks_like_ref(value):
    text = value.strip()
    return bool(text) and not text.lower().startswith('data:') and bool(_PREFIX.match(text))


def _quoted_spans(text):
    spans = []
    for pattern in _QUOTES:
        for match in pattern.finditer(text):
            value = match.group(1)
            if _looks_like_ref(value) and '${' not in value:
                spans.append((match.start(1), match.end(1), value))
    return spans


def _attr_spans(text):
    spans = []
    for match in _ATTR.finditer(text):
        group = 2 if match.group(2) is not None else 3
        value = match.group(group)
        if not value or not _looks_like_ref(value):
            continue
        start, end = match.span(group)
        if group == 3:
            lead = len(value) - len(value.lstrip())
            value = value.strip()
            start, end = start + lead, start + lead + len(value)
        spans.append((start, end, value))
    return spans


def _url_spans(text):
    spans = []
    for match in re.finditer(r'(?i)(?<![\w-])url\s*\(', text):
        i = match.end()
        n = len(text)
        while i < n and text[i] in ' \t\r\n':
            i += 1
        if i < n and text[i] == '\\' and i + 1 < n and text[i + 1] in '"\'':
            i += 1
        if i < n and text[i] in '"\'':
            quote = text[i]
            i += 1
            start = i
            j = i
            while j < n:
                if text[j] == quote:
                    break
                if text[j] == '\\' and j + 1 < n and text[j + 1] == quote:
                    break
                j += 1
            if j >= n:
                continue
            value = text[start:j]
            if _looks_like_ref(value):
                spans.append((start, j, value))
            continue
        start = i
        depth = 1
        j = i
        while j < n:
            char = text[j]
            if char == '\\' and j + 1 < n:
                j += 2
                continue
            if char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if j >= n:
            continue
        raw = text[start:j]
        value = raw.strip()
        if not value or not _looks_like_ref(value):
            continue
        lead = len(raw) - len(raw.lstrip())
        spans.append((start + lead, start + lead + len(value), value))
    return spans


def _generic_spans(text):
    spans = _attr_spans(text) + _url_spans(text) + _quoted_spans(text)
    unique = {}
    for start, end, value in spans:
        unique.setdefault((start, end), value)
    return [(start, end, value) for (start, end), value in unique.items()]


def _json_string_map(raw):
    """Decode a JSON string body and record the raw offset of each character."""
    chars, starts, ends = [], [], []
    i, n = 0, len(raw)
    simple = {'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f',
              'n': '\n', 'r': '\r', 't': '\t'}
    while i < n:
        char = raw[i]
        if char != '\\':
            chars.append(char)
            starts.append(i)
            ends.append(i + 1)
            i += 1
            continue
        if i + 1 >= n:
            raise ValueError('bad escape')
        esc = raw[i + 1]
        if esc in simple:
            chars.append(simple[esc])
            starts.append(i)
            ends.append(i + 2)
            i += 2
            continue
        if esc != 'u' or i + 6 > n:
            raise ValueError('bad escape')
        code = int(raw[i + 2:i + 6], 16)
        end = i + 6
        if 0xD800 <= code <= 0xDBFF and raw[end:end + 2] == '\\u' and end + 6 <= n:
            low = int(raw[end + 2:end + 6], 16)
            if 0xDC00 <= low <= 0xDFFF:
                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                end += 6
        chars.append(chr(code))
        starts.append(i)
        ends.append(end)
        i = end
    return ''.join(chars), starts, ends


class _JsonScan:
    """Find string members of a JSON text, keeping their raw positions."""

    def __init__(self, text):
        self.text = text
        self.i = 0
        self.members = []

    def _ws(self):
        while self.i < len(self.text) and self.text[self.i] in ' \t\r\n':
            self.i += 1

    def _string(self):
        if self.i >= len(self.text) or self.text[self.i] != '"':
            raise ValueError('not a string')
        start = self.i + 1
        j = start
        while j < len(self.text):
            char = self.text[j]
            if char == '\\':
                j += 2
                continue
            if char == '"':
                self.i = j + 1
                return start, j
            j += 1
        raise ValueError('unclosed string')

    def _value(self, key=None):
        self._ws()
        if self.i >= len(self.text):
            raise ValueError('end of text')
        char = self.text[self.i]
        if char == '"':
            start, end = self._string()
            if key in _IMAGE_FIELDS + ('html',):
                self.members.append((key, start, end))
            return
        if char == '{':
            self.i += 1
            self._ws()
            if self.i < len(self.text) and self.text[self.i] == '}':
                self.i += 1
                return
            while True:
                self._ws()
                kstart, kend = self._string()
                key = json.loads('"' + self.text[kstart:kend] + '"')
                self._ws()
                if self.i >= len(self.text) or self.text[self.i] != ':':
                    raise ValueError('missing colon')
                self.i += 1
                self._value(key)
                self._ws()
                if self.i >= len(self.text):
                    raise ValueError('unclosed object')
                close = self.text[self.i]
                self.i += 1
                if close == '}':
                    return
                if close != ',':
                    raise ValueError('bad object')
        elif char == '[':
            self.i += 1
            self._ws()
            if self.i < len(self.text) and self.text[self.i] == ']':
                self.i += 1
                return
            while True:
                self._value(None)
                self._ws()
                if self.i >= len(self.text):
                    raise ValueError('unclosed array')
                close = self.text[self.i]
                self.i += 1
                if close == ']':
                    return
                if close != ',':
                    raise ValueError('bad array')
        else:
            while self.i < len(self.text) and self.text[self.i] not in ',]} \t\r\n':
                self.i += 1

    def run(self):
        self._value(None)
        self._ws()
        if self.i != len(self.text):
            raise ValueError('trailing text')
        return self.members


def _json_spans(text):
    try:
        members = _JsonScan(text).run()
    except (ValueError, json.JSONDecodeError):
        return None
    spans = []
    for key, start, end in members:
        raw = text[start:end]
        try:
            decoded, starts, ends = _json_string_map(raw)
        except (ValueError, UnicodeDecodeError):
            continue
        if key in _IMAGE_FIELDS:
            value = decoded.strip()
            if value and not value.lower().startswith('data:'):
                lead = len(decoded) - len(decoded.lstrip())
                raw_start = start + starts[lead]
                raw_end = start + ends[lead + len(value) - 1]
                spans.append((raw_start, raw_end, value))
            continue
        for a, b, value in _generic_spans(decoded):
            raw_start = start + starts[a]
            raw_end = start + ends[b - 1] if b > a else raw_start
            spans.append((raw_start, raw_end, value))
    unique = {}
    for start, end, value in spans:
        unique.setdefault((start, end), value)
    return [(start, end, value) for (start, end), value in unique.items()]


def _find_spans(text):
    stripped = text.lstrip()
    if stripped[:1] == '{':
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            spans = _json_spans(text)
            if spans is not None:
                return spans
    return _generic_spans(text)


def find_refs(text):
    """Return the picture references in text, in order, without duplicates."""
    refs = []
    seen = set()
    for _, _, value in sorted(_find_spans(text), key=lambda item: item[0]):
        if value not in seen:
            seen.add(value)
            refs.append(value)
    return refs


# --- resolving references -----------------------------------------------------

def _candidate_files(folder):
    root = folder / 'images'
    if not root.is_dir():
        return []
    files = []
    for path in sorted(root.rglob('*')):
        if path.is_file():
            files.append(path.relative_to(folder).as_posix())
    return files


def _suggestion(ref, folder):
    target = posixpath.normpath(ref.replace('\\', '/'))
    if target.startswith('./'):
        target = target[2:]
    files = _candidate_files(folder)
    if not files:
        return None
    folded = target.casefold()
    for name in files:
        if name.casefold() == folded:
            return name
    matches = difflib.get_close_matches(target, files, n=1, cutoff=0.6)
    if matches:
        return matches[0]
    base = posixpath.basename(folded)
    named = [name for name in files if posixpath.basename(name).casefold() == base]
    if len(named) == 1:
        return named[0]
    bases = {posixpath.basename(name).casefold(): name for name in files}
    close = difflib.get_close_matches(base, list(bases), n=1, cutoff=0.6)
    return bases[close[0]] if close else None


def _inside(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def resolve(ref, folder):
    """Return the file for a reference inside the deck folder, or stop clearly."""
    folder = Path(folder)
    if not folder.is_dir():
        raise KitError('Deck folder not found.', where=folder)
    root = folder.resolve()
    text = (ref or '').strip()
    if not text or '\x00' in text:
        raise KitError(f'Image reference is empty or broken: {ref!r}', where=folder)
    lowered = text.lower()
    if lowered.startswith(('http://', 'https://', '//', 'file:', 'ftp://')):
        raise KitError(
            f'Image must be a file in the deck folder, not a web address: {text}',
            where=folder,
            hint='Download the picture into images/ and write its path, for example images/name.jpg.',
        )
    normalized = text.replace('\\', '/')
    try:
        decoded = urllib.parse.unquote(normalized, errors='strict')
    except UnicodeDecodeError:
        decoded = normalized
    candidates = []
    outside = None
    linked = False
    for candidate in dict.fromkeys([normalized, decoded]):
        candidate = candidate.replace('\\', '/')
        if candidate.startswith('/') or re.match(r'^[A-Za-z]:', candidate):
            outside = candidate
            continue
        clean = posixpath.normpath(candidate)
        if clean == '..' or clean.startswith('../'):
            outside = candidate
            continue
        target = folder.joinpath(*clean.split('/'))
        try:
            resolved = target.resolve(strict=False)
        except OSError:
            resolved = target
        if not _inside(resolved, root):
            outside = candidate
            linked = linked or target.is_symlink()
            continue
        candidates.append((target, resolved))
    if outside is not None:
        if linked:
            raise KitError(
                f'Image links outside the deck folder: {text}',
                where=folder,
                hint='Copy the picture into images/ instead of linking it.',
            )
        raise KitError(
            f'Image path leaves the deck folder: {text}',
            where=folder,
            hint='Move the picture into the deck folder (usually images/) and use its relative path.',
        )
    for target, resolved in candidates:
        if target.is_dir():
            raise KitError(f'Image is a folder, not a file: {text}',
                           where=folder, hint='Write the full file name, including its extension.')
        if resolved.is_file():
            return resolved
    hint = 'Put the file in images/ or fix the name.'
    guess = _suggestion(decoded, folder)
    if guess:
        hint = f'Did you mean {guess}?'
    raise KitError(f'Missing image: {text}', where=folder, hint=hint)


# --- reading hidden details ---------------------------------------------------

def _label_list(details, keep_icc=False):
    labels = []
    for key, label in (
        ('exif', 'EXIF'), ('gps', 'GPS location'), ('xmp', 'XMP'), ('iptc', 'IPTC'),
        ('comment', 'comment'), ('text', 'text chunks'), ('thumbnail', 'thumbnail'),
        ('trailing', 'trailing data'), ('timestamp', 'timestamp'),
        ('other', 'other metadata'),
    ):
        if details.get(key):
            labels.append(label)
    if details.get('icc') and not keep_icc:
        labels.append('ICC profile')
    return labels


def _tiff_info(tiff):
    result = {'gps': False, 'thumbnail': False, 'orientation': 1, 'xmp': False}
    if len(tiff) < 8 or tiff[:2] not in (b'II', b'MM'):
        return result
    endian = '<' if tiff[:2] == b'II' else '>'
    try:
        if struct.unpack(endian + 'H', tiff[2:4])[0] != 42:
            return result
        offset = struct.unpack(endian + 'I', tiff[4:8])[0]
        if offset + 2 > len(tiff):
            return result
        count = struct.unpack(endian + 'H', tiff[offset:offset + 2])[0]
        pos = offset + 2
        for _ in range(count):
            if pos + 12 > len(tiff):
                break
            tag, kind, num = struct.unpack(endian + 'HHI', tiff[pos:pos + 8])
            value_pos = pos + 8
            if tag == 0x0112 and num:
                result['orientation'] = struct.unpack(endian + 'H', tiff[value_pos:value_pos + 2])[0]
            elif tag == 0x8825:
                gps_offset = struct.unpack(endian + 'I', tiff[value_pos:value_pos + 4])[0]
                if gps_offset and gps_offset + 2 <= len(tiff):
                    gps_count = struct.unpack(endian + 'H', tiff[gps_offset:gps_offset + 2])[0]
                    result['gps'] = gps_count > 0
            elif tag == 0x02BC:
                result['xmp'] = True
            pos += 12
        next_pos = offset + 2 + count * 12
        if next_pos + 4 <= len(tiff):
            next_ifd = struct.unpack(endian + 'I', tiff[next_pos:next_pos + 4])[0]
            result['thumbnail'] = next_ifd != 0
    except (struct.error, IndexError):
        pass
    return result


def _jpeg_strip(data, keep_icc=True):
    details = {
        'exif': False, 'gps': False, 'xmp': False, 'iptc': False, 'comment': False,
        'text': False, 'thumbnail': False, 'trailing': False, 'icc': False,
        'other': False, 'orientation': 1, 'size': None,
    }
    if len(data) < 4 or data[:2] != b'\xff\xd8':
        raise KitError('Not a JPEG file.')
    out = bytearray(b'\xff\xd8')
    i, n = 2, len(data)
    found_eoi = False
    while i < n:
        if data[i] != 0xFF:
            break
        start = i
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker == 0xD9:
            out += b'\xff\xd9'
            found_eoi = True
            if i < n:
                details['trailing'] = True
            break
        if marker in (0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7):
            out += bytes((0xFF, marker))
            continue
        if i + 2 > n:
            raise KitError('JPEG is damaged.')
        length = int.from_bytes(data[i:i + 2], 'big')
        if length < 2 or i + length > n:
            raise KitError('JPEG is damaged.')
        payload_start, payload_end = i + 2, i + length
        payload = data[payload_start:payload_end]
        keep = True
        if marker == 0xE1:
            if payload.startswith(b'Exif\x00\x00'):
                details['exif'] = True
                tiff = _tiff_info(payload[6:])
                details['gps'] |= tiff['gps']
                details['thumbnail'] |= tiff['thumbnail']
                if tiff['orientation'] != 1:
                    details['orientation'] = tiff['orientation']
                details['xmp'] |= tiff['xmp']
            elif payload.startswith((b'http://ns.adobe.com/xap/1.0/',
                                     b'http://ns.adobe.com/xmp/extension/')):
                details['xmp'] = True
            else:
                details['other'] = True
            keep = False
        elif marker == 0xE2:
            if payload.startswith(b'ICC_PROFILE\x00'):
                details['icc'] = True
                keep = keep_icc
            else:
                details['other'] = True
                keep = False
        elif marker == 0xED:
            if payload.startswith(b'Photoshop 3.0'):
                details['iptc'] = True
            else:
                details['other'] = True
            keep = False
        elif 0xE3 <= marker <= 0xEF:
            details['other'] = True
            keep = False
        elif marker == 0xFE:
            details['comment'] = True
            keep = False
        elif marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA,
                        0xCB, 0xCD, 0xCE, 0xCF) and len(payload) >= 5:
            height = int.from_bytes(payload[1:3], 'big')
            width = int.from_bytes(payload[3:5], 'big')
            details['size'] = (width, height)
        if keep:
            out += data[start:payload_end]
        i = payload_end
        if marker == 0xDA:
            j = payload_end
            while j < n:
                if data[j] != 0xFF:
                    j += 1
                    continue
                k = j + 1
                while k < n and data[k] == 0xFF:
                    k += 1
                if k >= n:
                    j = n
                    break
                nxt = data[k]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    j = k + 1
                    continue
                break
            out += data[payload_end:j]
            i = j
    if not found_eoi:
        raise KitError('JPEG is damaged (no end marker).')
    return bytes(out), details


def _png_strip(data, keep_icc=True):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise KitError('Not a PNG file.')
    details = {
        'exif': False, 'gps': False, 'xmp': False, 'iptc': False, 'comment': False,
        'text': False, 'thumbnail': False, 'trailing': False, 'icc': False,
        'other': False, 'orientation': 1, 'size': None, 'timestamp': False,
    }
    out = bytearray(b'\x89PNG\r\n\x1a\n')
    i, n = 8, len(data)
    found_end = False
    while i + 8 <= n:
        length = int.from_bytes(data[i:i + 4], 'big')
        kind = data[i + 4:i + 8]
        end = i + 12 + length
        if end > n:
            raise KitError('PNG is damaged.')
        payload = data[i + 8:i + 8 + length]
        keep = True
        if kind == b'IHDR' and len(payload) >= 8:
            details['size'] = (int.from_bytes(payload[:4], 'big'),
                               int.from_bytes(payload[4:8], 'big'))
        elif kind == b'eXIf':
            details['exif'] = True
            tiff = _tiff_info(payload)
            details['gps'] |= tiff['gps']
            details['thumbnail'] |= tiff['thumbnail']
            details['orientation'] = tiff['orientation']
            details['xmp'] |= tiff['xmp']
            keep = False
        elif kind in (b'tEXt', b'zTXt', b'iTXt'):
            details['text'] = True
            keyword = payload.split(b'\x00', 1)[0].decode('latin-1', 'replace').lower()
            if keyword == 'xml:com.adobe.xmp':
                details['xmp'] = True
            if keyword == 'comment':
                details['comment'] = True
            keep = False
        elif kind == b'iCCP':
            details['icc'] = True
            keep = keep_icc
        elif kind == b'tIME':
            details['timestamp'] = True
            keep = False
        elif kind == b'IEND':
            keep = True
        elif kind not in _SAFE_PNG:
            details['other'] = True
            keep = False
        if keep:
            out += data[i:end]
        i = end
        if kind == b'IEND':
            found_end = True
            if i < n:
                details['trailing'] = True
            break
    if not found_end:
        raise KitError('PNG is damaged (no end chunk).')
    return bytes(out), details


def _gif_details(data):
    details = {
        'exif': False, 'gps': False, 'xmp': False, 'iptc': False, 'comment': False,
        'text': False, 'thumbnail': False, 'trailing': False, 'icc': False,
        'other': False, 'orientation': 1, 'size': None, 'timestamp': False,
    }
    if len(data) < 13:
        return details
    details['size'] = (int.from_bytes(data[6:8], 'little'),
                       int.from_bytes(data[8:10], 'little'))
    flags = data[10]
    i = 13
    if flags & 0x80:
        i += 3 * (2 ** ((flags & 7) + 1))
    n = len(data)
    while i < n:
        block = data[i]
        i += 1
        if block == 0x3B:
            if i < n:
                details['trailing'] = True
            break
        if block == 0x21:
            if i >= n:
                break
            label = data[i]
            i += 1
            chunks = []
            while i < n:
                size = data[i]
                i += 1
                if size == 0:
                    break
                chunks.append(data[i:i + size])
                i += size
            if label == 0xFE:
                details['comment'] = True
            elif label == 0x01:
                details['text'] = True
            elif label == 0xFF:
                ident = chunks[0] if chunks else b''
                if ident.startswith(b'XMP DataXMP'):
                    details['xmp'] = True
                elif not ident.startswith((b'NETSCAPE2.0', b'ANIMEXTS')):
                    details['other'] = True
            elif label != 0xF9:
                details['other'] = True
        elif block == 0x2C:
            if i + 9 > n:
                break
            frame_flags = data[i + 8]
            i += 9
            if frame_flags & 0x80:
                i += 3 * (2 ** ((frame_flags & 7) + 1))
            if i >= n:
                break
            i += 1
            while i < n:
                size = data[i]
                i += 1
                if size == 0:
                    break
                i += size
        else:
            details['other'] = True
            break
    return details


def _webp_details(data):
    details = {
        'exif': False, 'gps': False, 'xmp': False, 'iptc': False, 'comment': False,
        'text': False, 'thumbnail': False, 'trailing': False, 'icc': False,
        'other': False, 'orientation': 1, 'size': None, 'timestamp': False,
    }
    if len(data) < 12:
        return details
    riff_end = 8 + int.from_bytes(data[4:8], 'little')
    if riff_end < len(data):
        details['trailing'] = True
    limit = min(len(data), riff_end) if riff_end > 12 else len(data)
    i = 12
    while i + 8 <= limit:
        kind = data[i:i + 4]
        size = int.from_bytes(data[i + 4:i + 8], 'little')
        payload = data[i + 8:i + 8 + size]
        if kind == b'EXIF':
            details['exif'] = True
            tiff = payload[6:] if payload.startswith(b'Exif\x00\x00') else payload
            parsed = _tiff_info(tiff)
            details['gps'] |= parsed['gps']
            details['thumbnail'] |= parsed['thumbnail']
            details['orientation'] = parsed['orientation']
            details['xmp'] |= parsed['xmp']
        elif kind == b'XMP ':
            details['xmp'] = True
        elif kind == b'ICCP':
            details['icc'] = True
        elif kind in (b'ANIM', b'ANMF'):
            details['animated'] = True
        i += 8 + size + (size & 1)
    return details


def _detect_format(data, suffix=''):
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    if len(data) >= 4 and data[:4] in (b'II*\x00', b'MM\x00*'):
        return 'tiff'
    if len(data) >= 12 and data[4:8] == b'ftyp':
        brands = data[8:64]
        if b'avif' in brands or b'avis' in brands:
            return 'avif'
        if any(brand in brands for brand in (
                b'heic', b'heix', b'hevc', b'hevx', b'heim', b'heis', b'hevm', b'hevs',
                b'mif1', b'msf1')):
            return 'heic'
    head = data.lstrip()[:512].lower()
    if head.startswith((b'<?xml', b'<svg', b'<!doctype svg')) or suffix.lower() == '.svg':
        if _SVG_START_RE.search(data[:8192]):
            return 'svg'
    return 'unknown'


# --- SVG ----------------------------------------------------------------------

_SCRIPT_RE = re.compile(
    r'(?is)<((?:[\w.-]+:)?script)\b[^>]*/\s*>|<((?:[\w.-]+:)?script)\b[^>]*>.*?</\2\s*>')
_EVENT_RE = re.compile(r'''(?i)(?<![\w:-])on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)''')
_EXT_ATTR_RE = re.compile(
    r'''(?i)(?<![\w:-])(?:xlink:href|href|src|data|poster|action|xml:base)\s*=\s*'''
    r'''(?:"([^"]*)"|'([^']*)'|([^\s>]+))'''
)
_CSS_URL_RE = re.compile(r'''(?is)url\(\s*(["\']?)([^)]*?)\1\s*\)''')
_IMPORT_RE = re.compile(r'(?is)@import\s+[^;]+;?')
_COMMENT_RE = re.compile(r'(?s)<!--.*?-->')
_STYLE_RE = re.compile(
    r'(?is)(<(?:[\w.-]+:)?style\b[^>]*>)(.*?)(</(?:[\w.-]+:)?style\s*>)')
_CSS_COMMENT_RE = re.compile(r'(?s)/\*.*?\*/')
_REMOVED_ELEM_RE = re.compile(
    r'(?is)<((?:[\w.-]+:)?(?:metadata|title|desc))\b[^>]*?(?:/>|>.*?</\1\s*>)')
_EDITOR_TAG = r'(?:sodipodi|inkscape|illustrator|graph|rdf|cc|dc|sketch|serif|x|i)'
_EDITOR_ELEM_RE = re.compile(
    r'(?is)<(' + _EDITOR_TAG + r':[\w.:-]+)\b[^>]*?(?:/>|>.*?</\1\s*>)')
_EDITOR_XMLNS_RE = re.compile(
    r'''(?is)\s+xmlns:(?:sodipodi|inkscape|illustrator|graph|rdf|cc|dc|sketch|serif|x|i|osb|'''
    r'''xmp|xmpMM|stEvt|stRef|photoshop|ns\d+)\s*=\s*(?:"[^"]*"|'[^']*')''')
_EDITOR_ATTR_RE = re.compile(
    r'''(?is)\s+(?:sodipodi|inkscape|illustrator|graph|rdf|cc|dc|sketch|serif|x|i|'''
    r'''xmp|xmpMM|stEvt|stRef|photoshop|ns\d+):[\w.:-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)''')
_PROCESSING_RE = re.compile(r'(?is)<\?(?!xml[\s?-])[^>]*\?>')
_PLAIN_EDITOR_ATTR_RE = re.compile(
    r'''(?is)\s+(?:enable-background|data-name)\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)''')
_SVG_ROOT_RE = re.compile(r'''(?is)<(?:[\w.-]+:)?svg\b(?:[^>"']|"[^"]*"|'[^']*')*>''')
_SVG_START_RE = re.compile(rb'(?i)<(?:[\w.-]+:)?svg\b')
_SVG_NAMESPACE_RE = re.compile(
    r'''(?is)\sxmlns:([\w.-]+)\s*=\s*["']http://www\.w3\.org/(?:2000/svg|1999/xlink)["']''')
_SVG_ATTR_RE = re.compile(
    r'''(?is)\s+([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''')
_LENGTH_RE = re.compile(r'^\s*([0-9]*\.?[0-9]+)\s*(?:px|pt|pc|mm|cm|in|em|ex)?\s*\Z')


def _is_external(value):
    text = value.strip().lower()
    return text.startswith(('http:', 'https:', '//', 'file:', 'ftp:', 'javascript:'))


def _add_label(labels, label):
    if label not in labels:
        labels.append(label)


def _clean_svg(text):
    scripts = links = 0
    hidden = []
    text, found = _SCRIPT_RE.subn('', text)
    scripts += found
    text, found = _EVENT_RE.subn('', text)
    scripts += found

    def strip_attr(match):
        nonlocal scripts, links
        value = next(group for group in match.groups() if group is not None)
        low = value.strip().lower()
        if low.startswith('#') or low.startswith('data:'):
            return match.group(0)
        if low.startswith('javascript:'):
            scripts += 1
        else:
            links += 1
        return ''

    text = _EXT_ATTR_RE.sub(strip_attr, text)

    def strip_css(match):
        nonlocal scripts, links
        target = (match.group(2) or '').strip().lower()
        if target.startswith('#') or target.startswith('data:'):
            return match.group(0)
        if target.startswith('javascript:'):
            scripts += 1
        else:
            links += 1
        return 'url()'

    def strip_import(match):
        nonlocal links
        text = match.group(0)
        if any(word in text.lower() for word in ('http:', 'https:', '//', 'file:', 'ftp:')):
            links += 1
            return ''
        return text

    text = _IMPORT_RE.sub(strip_import, text)
    text = _CSS_URL_RE.sub(strip_css, text)

    def strip_pi(match):
        nonlocal links
        if _is_external(match.group(0)) or 'http:' in match.group(0).lower() \
                or 'https:' in match.group(0).lower():
            links += 1
            return ''
        return match.group(0)

    text = re.sub(r'(?is)<\?xml-stylesheet\b[^>]*\?>', strip_pi, text)

    if _COMMENT_RE.search(text):
        _add_label(hidden, 'comments')
        text = _COMMENT_RE.sub('', text)

    def strip_style_comments(match):
        body = match.group(2)
        if _CSS_COMMENT_RE.search(body):
            _add_label(hidden, 'comments')
            body = _CSS_COMMENT_RE.sub('', body)
        return match.group(1) + body + match.group(3)

    text = _STYLE_RE.sub(strip_style_comments, text)
    if _REMOVED_ELEM_RE.search(text):
        _add_label(hidden, 'metadata')
        text = _REMOVED_ELEM_RE.sub('', text)
    needed = {name.lower() for name in _SVG_NAMESPACE_RE.findall(text)}

    def strip_editor(match):
        name = re.sub(r'(?i)^(?:<|\s+(?:xmlns:)?)', '', match.group(0))
        if re.match(r'[\w.-]*', name).group(0).lower() in needed:
            return match.group(0)
        _add_label(hidden, 'editor data')
        return ''

    for pattern in (_EDITOR_ELEM_RE, _EDITOR_XMLNS_RE, _EDITOR_ATTR_RE, _PLAIN_EDITOR_ATTR_RE,
                    _PROCESSING_RE):
        text = pattern.sub(strip_editor, text)
    return text, scripts, links, hidden


def _svg_length(value):
    if value is None:
        return None
    match = _LENGTH_RE.match(value)
    if not match:
        return None
    number = float(match.group(1))
    return number if number > 0 else None


def _svg_number(value):
    number = round(float(value), 6)
    if number == int(number):
        return str(int(number))
    return f'{number:g}'


def _svg_viewbox(value):
    if not value:
        return None
    parts = re.split(r'[\s,]+', value.strip())
    if len(parts) != 4:
        return None
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return None
    if numbers[2] <= 0 or numbers[3] <= 0:
        return None
    return numbers


def _size_svg(text, path):
    """Give a sized SVG explicit width and height from its viewBox."""
    match = _SVG_ROOT_RE.search(text)
    if not match:
        raise KitError(
            f'{path.name} is not a readable SVG picture.',
            where=path, hint='Save the picture again as SVG or use PNG or JPEG.')
    tag = match.group(0)
    attrs = {}
    for attr in _SVG_ATTR_RE.finditer(tag):
        value = next(group for group in attr.groups()[1:] if group is not None)
        attrs[attr.group(1).lower()] = value
    width = _svg_length(attrs.get('width'))
    height = _svg_length(attrs.get('height'))
    if width is not None and height is not None:
        return text, False
    viewbox = _svg_viewbox(attrs.get('viewbox'))
    if viewbox is None:
        raise KitError(
            f'{path.name} is an SVG with no usable width, height and viewBox, '
            'so it has no size.',
            where=path,
            hint='Give the SVG width and height, or a viewBox such as viewBox="0 0 64 64".')
    vb_width, vb_height = viewbox[2], viewbox[3]
    if width is None and height is None:
        new_width, new_height = vb_width, vb_height
    elif width is None:
        new_width, new_height = height * vb_width / vb_height, height
    else:
        new_width, new_height = width, width * vb_height / vb_width

    def drop_size(attr):
        if attr.group(1).lower() in ('width', 'height'):
            return ''
        return attr.group(0)

    cleaned = _SVG_ATTR_RE.sub(drop_size, tag)
    self_close = cleaned.endswith('/>')
    body = cleaned[:-2] if self_close else cleaned[:-1]
    close = '/>' if self_close else '>'
    new_tag = (body + f' width="{_svg_number(new_width)}" '
               f'height="{_svg_number(new_height)}"' + close)
    return text[:match.start()] + new_tag + text[match.end():], True


def _load_svg(path, data):
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise KitError('SVG must be saved as UTF-8.', where=path) from None
    original = text
    text, scripts, links, hidden = _clean_svg(text)
    text, sized = _size_svg(text, path)
    if text == original:
        out = data
    else:
        text = re.sub(r'(?i)(<\?xml[^>]*?encoding\s*=\s*["\'])[^"\']+',
                      r'\1utf-8', text, count=1)
        out = text.encode('utf-8')
    labels = []
    if scripts:
        labels.append('scripts')
    if links:
        labels.append('links')
    labels.extend(hidden)
    warnings = []
    if scripts or links:
        pieces = []
        if scripts:
            pieces.append(f"{scripts} script{'s' if scripts != 1 else ''}")
        if links:
            pieces.append(f"{links} link{'s' if links != 1 else ''} to other sites")
        warnings.append(f"Removed {' and '.join(pieces)} from {path.name}.")
    info = {
        'format': 'svg', 'mime': 'image/svg+xml',
        'original_bytes': len(data), 'bytes': len(out),
        'original_size': None, 'size': None, 'resized': sized, 'turned': False,
        'animated': False, 'used_pillow': False,
        'removed': labels, 'location_removed': False, 'warnings': warnings,
    }
    return 'image/svg+xml', out, info


# --- Pillow -------------------------------------------------------------------

def _has_transparency(im):
    if im.mode in ('RGBA', 'LA', 'RGBa', 'La'):
        try:
            alpha = im.getchannel('A')
            low, high = alpha.getextrema()
            return low < 255
        except (ValueError, KeyError):
            return True
    if im.mode == 'P':
        return 'transparency' in im.info
    return False


def _few_colours(im):
    if im.mode in ('1',):
        return True
    try:
        colours = im.getcolors(maxcolors=257)
    except (ValueError, AttributeError):
        return False
    return colours is not None and len(colours) <= 256


def _to_srgb(im, icc, has_alpha):
    target = 'RGBA' if has_alpha else 'RGB'
    if icc and ImageCms is not None:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            destination = ImageCms.createProfile('sRGB')
            if im.mode not in ('RGB', 'RGBA', 'CMYK', 'L', 'LA'):
                im = im.convert(target)
            if im.mode in ('RGBA', 'LA'):
                alpha = im.getchannel('A')
                base = im.convert('RGB')
                converted = ImageCms.profileToProfile(base, source, destination,
                                                      outputMode='RGB')
                converted.putalpha(alpha)
                return converted
            return ImageCms.profileToProfile(
                im, source, destination, outputMode=target).convert(target)
        except Exception:
            pass
    return im.convert(target)


def _resize_size(size, max_px):
    width, height = size
    if not max_px or max(width, height) <= max_px:
        return size, False
    scale = max_px / float(max(width, height))
    return (max(1, round(width * scale)), max(1, round(height * scale))), True


def _resample():
    return getattr(Image, 'Resampling', Image).LANCZOS


def _transpose(im, orientation):
    methods = {
        2: ('FLIP_LEFT_RIGHT',), 3: ('ROTATE_180',), 4: ('FLIP_TOP_BOTTOM',),
        5: ('TRANSPOSE',), 6: ('ROTATE_270',), 7: ('TRANSVERSE',), 8: ('ROTATE_90',),
    }
    if orientation not in methods:
        return im
    transpose = getattr(Image, 'Transpose', Image)
    method = getattr(transpose, methods[orientation][0])
    return im.transpose(method)


def _default_details():
    return {
        'exif': False, 'gps': False, 'xmp': False, 'iptc': False, 'comment': False,
        'text': False, 'thumbnail': False, 'trailing': False, 'icc': False,
        'other': False, 'orientation': 1, 'size': None, 'timestamp': False,
    }


def _base_info(fmt, mime, data, details, size, orientation, used_pillow, keep_icc=False):
    labels = _label_list(details, keep_icc=keep_icc)
    return {
        'format': fmt, 'mime': mime,
        'original_bytes': len(data), 'bytes': len(data),
        'original_size': details.get('size'), 'size': size,
        'resized': False, 'turned': orientation not in (1, None),
        'animated': bool(details.get('animated')),
        'used_pillow': used_pillow,
        'removed': labels, 'location_removed': bool(details.get('gps')),
        'warnings': [],
    }


def _pillow_merge_details(im, details):
    if im.info.get('icc_profile'):
        details['icc'] = True
    if im.info.get('xmp'):
        details['xmp'] = True
    if im.info.get('comment'):
        details['comment'] = True
    if im.info.get('photoshop'):
        details['iptc'] = True
    try:
        exif = im.getexif()
    except Exception:
        exif = None
    if exif:
        details['exif'] = True
        try:
            gps = exif.get_ifd(0x8825)
            if gps:
                details['gps'] = True
        except Exception:
            pass
        orientation = exif.get(0x0112)
        if isinstance(orientation, int) and orientation in range(1, 9):
            details['orientation'] = orientation
    return details


def _tiff_details(im):
    details = _default_details()
    tags = getattr(im, 'tag_v2', {}) or {}
    hidden = {270, 271, 272, 305, 306, 315, 33432, 34665, 34853, 700, 33723,
              34377, 37510}
    if any(tag in tags for tag in hidden):
        details['exif'] = True
    details['gps'] = 34853 in tags
    details['xmp'] = 700 in tags
    details['iptc'] = 33723 in tags or 34377 in tags
    details['comment'] = 37510 in tags
    details['icc'] = 34675 in tags
    orientation = tags.get(274)
    if isinstance(orientation, int) and orientation in range(1, 9):
        details['orientation'] = orientation
    return details


def _pillow_details(im, fmt, data):
    if fmt == 'jpeg':
        _, details = _jpeg_strip(data, keep_icc=True)
    elif fmt == 'png':
        _, details = _png_strip(data, keep_icc=True)
    elif fmt == 'gif':
        details = _gif_details(data)
    elif fmt == 'webp':
        details = _webp_details(data)
    elif fmt == 'tiff':
        details = _tiff_details(im)
        details['size'] = im.size
        return details
    else:
        details = _default_details()
        details['size'] = im.size
    return _pillow_merge_details(im, details)


def _oriented_size(size, orientation):
    if orientation in (5, 6, 7, 8):
        return size[1], size[0]
    return size


def _load_animated(im, fmt, data, details, max_px):
    orientation = details.get('orientation', 1)
    original_size = im.size
    oriented_size = _oriented_size(original_size, orientation)
    new_size, resized = _resize_size(oriented_size, max_px)
    if (not resized and orientation in (1, None) and not _label_list(details)
            and not im.info.get('icc_profile')):
        mime = _FORMAT_MIME[fmt]
        info = _base_info(fmt, mime, data, details, original_size, orientation, True)
        info['original_size'] = original_size
        info['size'] = oriented_size
        info['animated'] = True
        return mime, data, info
    frames = []
    durations = []
    loop = im.info.get('loop', 0)
    for index in range(getattr(im, 'n_frames', 1)):
        im.seek(index)
        frame = im.copy()
        duration = frame.info.get('duration', im.info.get('duration', 100))
        durations.append(int(duration or 100))
        if orientation in range(2, 9):
            frame = _transpose(frame, orientation)
        frame = frame.convert('RGBA' if _has_transparency(frame) else 'RGB')
        frame.info = {}
        if resized:
            frame = frame.resize(new_size, _resample())
        frames.append(frame)
    out = io.BytesIO()
    if fmt == 'gif':
        mime = 'image/gif'
        save_format = 'GIF'
        frames[0].save(out, format=save_format, save_all=True, append_images=frames[1:],
                       duration=durations, loop=loop, disposal=2, optimize=False)
    else:
        mime = 'image/webp'
        frames[0].save(out, format='WEBP', save_all=True, append_images=frames[1:],
                       duration=durations, loop=loop, quality=85, method=4)
    clean = out.getvalue()
    info = _base_info(fmt, mime, data, details, new_size if resized else original_size,
                      orientation, True)
    info['original_size'] = original_size
    info['size'] = new_size if resized else oriented_size
    info['resized'] = resized
    info['animated'] = True
    info['bytes'] = len(clean)
    return mime, clean, info


def _load_pillow(path, data, fmt, max_px):
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        hint = _unsupported_hint(path, fmt)
        suffix = path.suffix.lower()
        if fmt == 'heic' or suffix in ('.heic', '.heif'):
            message = f'{path.name} is a HEIC photo. Save it as JPEG or PNG.'
        else:
            message = f'{path.name} is not a valid image. The file may be damaged.'
        raise KitError(message, where=path, hint=hint) from None
    real_fmt = (im.format or '').lower()
    if real_fmt == 'jpg':
        real_fmt = 'jpeg'
    if fmt in ('unknown',) and real_fmt in ('jpeg', 'png', 'gif', 'webp', 'tiff', 'avif', 'bmp'):
        fmt = real_fmt
    details = _pillow_details(im, fmt, data)
    if getattr(im, 'is_animated', False) and getattr(im, 'n_frames', 1) > 1 \
            and fmt in ('gif', 'webp'):
        return _load_animated(im, fmt, data, details, max_px)
    orientation = details.get('orientation', 1)
    original_size = im.size
    icc = im.info.get('icc_profile')
    has_alpha = _has_transparency(im)
    few = False if has_alpha else _few_colours(im)
    wants_png = has_alpha or few
    if (orientation in (1, None) and not _resize_size(original_size, max_px)[1]
            and not _label_list(details) and not icc
            and real_fmt == ('png' if wants_png else 'jpeg')):
        mime = 'image/png' if wants_png else 'image/jpeg'
        info = _base_info(fmt, mime, data, details, original_size, orientation, True)
        return mime, data, info
    if orientation in range(2, 9):
        im = _transpose(im, orientation)
    im = _to_srgb(im, icc, has_alpha)
    new_size, resized = _resize_size(im.size, max_px)
    if resized:
        im = im.resize(new_size, _resample())
    im.info = {}
    out = io.BytesIO()
    if wants_png:
        mime = 'image/png'
        clean_fmt = 'png'
        im.save(out, format='PNG', optimize=True)
    else:
        mime = 'image/jpeg'
        clean_fmt = 'jpeg'
        if im.mode != 'RGB':
            im = im.convert('RGB')
        im.save(out, format='JPEG', quality=85, optimize=True)
    clean = out.getvalue()
    info = _base_info(clean_fmt, mime, data, details, im.size, orientation, True)
    info['original_size'] = original_size
    info['size'] = im.size
    info['resized'] = resized
    info['bytes'] = len(clean)
    return mime, clean, info


# --- without Pillow -----------------------------------------------------------

def _unsupported_hint(path, fmt):
    suffix = path.suffix.lower().lstrip('.')
    name = suffix or fmt
    if fmt == 'heic' or suffix in ('heic', 'heif'):
        return ('HEIC photos must be converted to JPEG or PNG. Save it as JPEG or PNG '
                'with Photos or an image editor.')
    if fmt == 'tiff' or suffix in ('tif', 'tiff'):
        return ('TIFF images must be converted to JPEG or PNG. Save it as JPEG or PNG, or '
                f'install Pillow ({_PIP.format(python=sys.executable)}) to convert it automatically.')
    if fmt == 'avif' or suffix == 'avif':
        return ('AVIF images must be converted to JPEG or PNG. Save it as JPEG or PNG, or '
                'install Pillow with AVIF support.')
    if fmt in ('jpeg', 'png', 'gif', 'webp') or suffix in (
            'jpg', 'jpeg', 'png', 'gif', 'webp'):
        return ('The file may be damaged or not an image. Open it in a viewer, then save '
                'a fresh copy as JPEG or PNG.')
    return f'Use a JPEG, PNG, GIF, WebP or SVG file instead of {name}.'


def _no_pillow_size_warning():
    return _SIZE_NOTE.format(python=sys.executable)


def _load_jpeg_no_pillow(path, data, max_px):
    try:
        clean, details = _jpeg_strip(data, keep_icc=True)
    except KitError as error:
        raise KitError(error.message, where=path, hint=error.hint) from None
    size = details.get('size')
    orientation = details.get('orientation', 1)
    info = _base_info('jpeg', 'image/jpeg', data, details, size, orientation, False,
                      keep_icc=True)
    info['bytes'] = len(clean)
    warnings = [_no_pillow_size_warning()]
    if orientation in range(2, 9):
        warnings.append(
            f'{path.name} needs turning, but Pillow is not installed. Turn the photo before '
            f'adding it, or install Pillow: {_PIP.format(python=sys.executable)}')
    info['warnings'] = warnings
    return 'image/jpeg', clean, info


def _load_png_no_pillow(path, data, max_px):
    try:
        clean, details = _png_strip(data, keep_icc=True)
    except KitError as error:
        raise KitError(error.message, where=path, hint=error.hint) from None
    size = details.get('size')
    orientation = details.get('orientation', 1)
    info = _base_info('png', 'image/png', data, details, size, orientation, False,
                      keep_icc=True)
    info['bytes'] = len(clean)
    warnings = [_no_pillow_size_warning()]
    if orientation in range(2, 9):
        warnings.append(
            f'{path.name} needs turning, but Pillow is not installed. Turn the photo before '
            f'adding it, or install Pillow: {_PIP.format(python=sys.executable)}')
    info['warnings'] = warnings
    return 'image/png', clean, info


def _gif_subblock_end(data, i):
    n = len(data)
    while i < n:
        size = data[i]
        i += 1
        if size == 0:
            return i
        if i + size > n:
            return None
        i += size
    return None


def strip_gif(data):
    """Remove GIF comment and application text blocks; return (clean, removed) or (data, None)."""
    if len(data) < 13 or data[:6] not in (b'GIF87a', b'GIF89a'):
        return data, None
    flags = data[10]
    i = 13
    if flags & 0x80:
        i += 3 * (2 ** ((flags & 7) + 1))
    if i > len(data):
        return data, None
    out = bytearray(data[:i])
    removed = _default_details()
    n = len(data)
    ok = False
    while i < n:
        block = data[i]
        if block == 0x3B:
            out.append(0x3B)
            i += 1
            ok = True
            if i < n:
                removed['trailing'] = True
            break
        if block == 0x21:
            if i + 2 > n:
                return data, None
            label = data[i + 1]
            start = i
            if label == 0xFF and i + 3 <= n:
                size = data[i + 2]
                ident = data[i + 3:i + 3 + size]
                if ident.startswith(b'XMP DataXMP'):
                    pos = data.find(b'\x01\xff\xfe\xfd\xfc\xfb\xfa\xf9\xf8', i + 3 + size)
                    if pos < 0 or pos + 258 > n:
                        return data, None
                    removed['xmp'] = True
                    i = pos + 258
                    continue
            end = _gif_subblock_end(data, i + 2)
            if end is None:
                return data, None
            if label == 0xF9:
                out += data[start:end]
            elif label == 0xFE:
                removed['comment'] = True
            elif label == 0x01:
                removed['text'] = True
            elif label == 0xFF:
                size = data[i + 2]
                ident = data[i + 3:i + 3 + size]
                if ident.startswith((b'NETSCAPE2.0', b'ANIMEXTS')):
                    out += data[start:end]
                else:
                    removed['other'] = True
            else:
                removed['other'] = True
            i = end
            continue
        if block == 0x2C:
            if i + 10 > n:
                return data, None
            packed = data[i + 9]
            j = i + 10
            if packed & 0x80:
                j += 3 * (2 ** ((packed & 7) + 1))
            if j >= n:
                return data, None
            j += 1
            end = _gif_subblock_end(data, j)
            if end is None:
                return data, None
            out += data[i:end]
            i = end
            continue
        return data, None
    if not ok:
        return data, None
    return bytes(out), removed


def strip_webp(data):
    """Remove WebP EXIF, XMP and trailing data; return (clean, removed) or (data, None)."""
    if len(data) < 12 or data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        return data, None
    riff_end = 8 + int.from_bytes(data[4:8], 'little')
    if riff_end > len(data) or riff_end < 12:
        return data, None
    removed = _default_details()
    if riff_end < len(data):
        removed['trailing'] = True
    out = bytearray(b'RIFF\x00\x00\x00\x00WEBP')
    i = 12
    while i + 8 <= riff_end:
        kind = data[i:i + 4]
        size = int.from_bytes(data[i + 4:i + 8], 'little')
        end = i + 8 + size + (size & 1)
        if end > riff_end:
            return data, None
        if kind == b'EXIF':
            removed['exif'] = True
            payload = data[i + 8:i + 8 + size]
            tiff = payload[6:] if payload.startswith(b'Exif\x00\x00') else payload
            parsed = _tiff_info(tiff)
            removed['gps'] |= parsed['gps']
            removed['thumbnail'] |= parsed['thumbnail']
        elif kind == b'XMP ':
            removed['xmp'] = True
        else:
            out += data[i:end]
        i = end
    if i < riff_end:
        return data, None
    out[4:8] = struct.pack('<I', len(out) - 8)
    return bytes(out), removed


def _load_unsafe_no_pillow(path, data, fmt):
    original = _gif_details(data) if fmt == 'gif' else _webp_details(data)
    clean, removed = strip_gif(data) if fmt == 'gif' else strip_webp(data)
    mime = _FORMAT_MIME[fmt]
    base = _default_details()
    base['size'] = original.get('size')
    base['animated'] = original.get('animated', False)
    info = _base_info(fmt, mime, data, base, base.get('size'),
                      original.get('orientation', 1), False, keep_icc=True)
    if removed is not None:
        info['removed'] = _label_list(removed, keep_icc=True)
        info['location_removed'] = bool(removed.get('gps'))
        info['bytes'] = len(clean)
        info['warnings'] = [_no_pillow_size_warning()]
        return mime, clean, info
    info['removed'] = []
    warnings = [_no_pillow_size_warning()]
    if _label_list(original, keep_icc=True):
        warnings.append(
            f'Could not remove hidden details from {path.name} without Pillow. '
            f'Install it first: {_PIP.format(python=sys.executable)}, or save the picture as JPEG or PNG.')
    info['warnings'] = warnings
    return mime, data, info


# --- public load --------------------------------------------------------------

def load(path, max_px=1920):
    """Return (mime, clean_bytes, info) for one picture; the file on disk is only read."""
    path = Path(path)
    if not path.is_file():
        raise KitError('Image file not found.', where=path)
    data = path.read_bytes()
    if not data:
        raise KitError('Image file is empty.', where=path)
    fmt = _detect_format(data, path.suffix)
    if fmt == 'svg':
        return _load_svg(path, data)
    if HAVE_PILLOW:
        return _load_pillow(path, data, fmt, max_px)
    if fmt == 'jpeg':
        return _load_jpeg_no_pillow(path, data, max_px)
    if fmt == 'png':
        return _load_png_no_pillow(path, data, max_px)
    if fmt in ('gif', 'webp'):
        return _load_unsafe_no_pillow(path, data, fmt)
    suffix = path.suffix.lower()
    if fmt in ('tiff', 'heic', 'avif') or suffix in (
            '.tif', '.tiff', '.heic', '.heif', '.avif'):
        raise KitError(
            f'Could not convert {path.name} because Pillow is not installed.',
            where=path,
            hint=_unsupported_hint(path, fmt) + ' Install Pillow: '
                 + _PIP.format(python=sys.executable),
        )
    raise KitError(f'{path.name} is not a supported image.',
                   where=path, hint=_unsupported_hint(path, fmt))


# --- embedding ----------------------------------------------------------------

def _cached_load(path, max_px):
    resolved = path.resolve()
    stat = resolved.stat()
    key = (str(resolved), stat.st_size, stat.st_mtime_ns, max_px)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    result = load(resolved, max_px=max_px)
    if len(_CACHE) >= _CACHE_LIMIT:
        _CACHE.clear()
    _CACHE[key] = result
    return result


def _data_uri(mime, data):
    return f'data:{mime};base64,{base64.b64encode(data).decode("ascii")}'


def _as_report(report):
    if isinstance(report, Report):
        return report, None
    if report is None:
        return Report(), None
    return Report(), report


def _publish(internal, sink):
    if sink is None:
        return
    if isinstance(sink, dict):
        sink.setdefault('images', []).extend(internal.images)
        sink.setdefault('warnings', []).extend(internal.warnings)
        summary = internal.summary()
        if summary:
            old = sink.get('summary', '')
            sink['summary'] = f'{old}; {summary}' if old else summary
        return
    warn = getattr(sink, 'warn', None)
    if callable(warn):
        for message in internal.warnings:
            warn(message)
    else:
        warnings = getattr(sink, 'warnings', None)
        if isinstance(warnings, list):
            warnings.extend(internal.warnings)
    images = getattr(sink, 'images', None)
    if isinstance(images, list):
        images.extend(internal.images)
        seen = getattr(sink, '_seen', None)
        if isinstance(seen, set):
            seen.update(item['path'] for item in internal.images)
    elif isinstance(sink, list):
        sink.extend(internal.warnings)


def embed(text, folder, report=None):
    """Replace picture references in text with cleaned data URIs.

    folder is the deck folder. report is a Report; the same photo used again
    is prepared and counted once. Without a report, warnings still print.
    """
    folder = Path(folder)
    quiet = report is not None
    internal, sink = _as_report(report)
    spans = sorted(_find_spans(text), key=lambda item: item[0])
    if not spans and quiet:
        _publish(internal, sink)
        return text
    pieces = []
    last = 0
    for start, end, value in spans:
        if start < last:
            continue
        path = resolve(value, folder)
        mime, data, info = _cached_load(path, 1920)
        internal.add(value, path, mime, info)
        pieces.append(text[last:start])
        pieces.append(_data_uri(mime, data))
        last = end
    pieces.append(text[last:])
    if not quiet:
        for warning in internal.warnings:
            print(f'Warning: {warning}', file=sys.stderr)
    else:
        _publish(internal, sink)
    return ''.join(pieces)


_INLINE_WARNED = {}


def inline_images(s, deck):
    """Old loop: replace image references in s and print the report for the person."""
    report = Report()
    out = embed(s, deck, report)
    summary = report.summary()
    if summary:
        print(summary, file=sys.stderr)
    key = str(Path(deck).resolve())
    seen = _INLINE_WARNED.setdefault(key, set())
    for warning in report.warnings:
        if warning not in seen:
            seen.add(warning)
            print(f'Warning: {warning}', file=sys.stderr)
    return out


__all__ = ['Report', 'find_refs', 'embed', 'load', 'resolve', 'inline_images']
