"""Write the deck source into the HTML file, and get it back out again."""
import base64
import binascii
import json
import posixpath
import re
import shutil
import urllib.parse
from pathlib import Path

from .errors import KitError, display, is_inside, parse_json, read_text, write_text

FORMAT = 2
_SOURCE_RE = re.compile(
    r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>', re.S)
_DATA_URI = re.compile(
    r'data:image/[A-Za-z0-9.+-]+(?:;[^,\s"\'<>)]*)?,[A-Za-z0-9+/=%._~@-]+')
_OLD_REF = re.compile(r'images/[\w.-]+')
_OLD_DATA = r'(data:image/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=]+)'
_RESERVED = {'deck.json', 'facts.json', 'custom.js', 'custom.css', 'brand.json', 'notes.md'}
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f\x7f-\x9f]')
_DEVICE = re.compile(r'^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)', re.I)
_EXT = {
    'image/jpeg': '.jpg', 'image/jpg': '.jpg', 'image/png': '.png',
    'image/gif': '.gif', 'image/webp': '.webp', 'image/svg+xml': '.svg',
    'image/avif': '.avif', 'image/bmp': '.bmp', 'image/x-icon': '.ico',
}


def source_json(deck, facts, custom_js, custom_css, version,
                brand=None, brand_file=None, assets=None):
    """Return the JSON text stored inside the finished HTML file."""
    data = {
        'format': FORMAT,
        'kit': version,
        'deck': deck,
        'facts': facts,
        'custom_js': custom_js,
        'custom_css': custom_css,
    }
    if brand is not None:
        data['brand'] = brand
    if brand_file:
        data['brand_file'] = brand_file
    ordered = sorted(assets or [], key=lambda item: str(item.get('path', '')))
    data['assets'] = ordered
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def _free_name(path):
    number = 2
    while True:
        candidate = path.with_name(f'{path.name}-{number}')
        if not candidate.exists():
            return candidate
        if candidate.is_dir() and not candidate.is_symlink() and not any(candidate.iterdir()):
            return candidate
        number += 1


def _split_data_uri(uri):
    match = re.match(r'data:([^;,]+)((?:;[^;,]*)*),(.*)\Z', uri, re.S)
    if not match:
        raise ValueError('not a data URI')
    mime = match.group(1).strip().lower()
    options = match.group(2).lower()
    payload = match.group(3)
    if not mime.startswith('image/'):
        raise ValueError('not an image')
    try:
        if ';base64' in options:
            raw = base64.b64decode(payload, validate=True)
        else:
            raw = urllib.parse.unquote_to_bytes(payload)
    except (binascii.Error, ValueError):
        raise ValueError('bad image data') from None
    if not raw:
        raise ValueError('empty image data')
    return mime, raw


def _safe_target(out, raw, backup_names):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('empty file name')
    text = raw.replace('\\', '/')
    if text.startswith('/') or re.match(r'^[A-Za-z]:', text):
        raise ValueError('path is outside the folder')
    if '\x00' in text:
        raise ValueError('file name has a control character')
    parts = []
    for segment in text.split('/'):
        if segment in ('', '.'):
            continue
        if segment == '..':
            raise ValueError('path is outside the folder')
        if _BAD_CHARS.search(segment) or segment.endswith((' ', '.')) or _DEVICE.match(segment):
            raise ValueError('file name is not safe on every system')
        parts.append(segment)
    if not parts:
        raise ValueError('empty file name')
    if parts[0] in _RESERVED or parts[0].startswith('before-extract') or parts[0] in backup_names:
        raise ValueError('file name is used by the deck source')
    target = out.joinpath(*parts)
    if not is_inside(target, out):
        raise ValueError('path is outside the folder')
    walk = out
    for part in parts:
        walk = walk / part
        if walk.exists() and walk.is_symlink():
            raise ValueError('path goes through a link')
    return target, '/'.join(parts)


class _Restorer:
    """Write restored files inside out, recording what worked and what did not."""

    def __init__(self, out, backup_names=()):
        self.out = out
        self.backup_names = set(backup_names)
        self.restored = []
        self.could_not = []
        self.used = set()
        self.uris = {}

    def note_missing(self, what, why):
        self.could_not.append(f'{display(what)} ({why})')

    def write_bytes(self, raw_path, data):
        try:
            target, rel = _safe_target(self.out, raw_path, self.backup_names)
        except ValueError as error:
            self.note_missing(raw_path, str(error))
            return None
        key = rel.lower()
        if key in self.used:
            self.note_missing(raw_path, 'duplicate file name')
            return None
        if target.exists() or target.is_symlink():
            self.note_missing(raw_path, 'file already exists')
            return None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, 'xb') as handle:
                handle.write(data)
        except OSError as error:
            self.note_missing(raw_path, error.strerror or str(error))
            return None
        self.used.add(key)
        self.restored.append(rel)
        return rel

    def restore_asset(self, entry):
        if not isinstance(entry, dict):
            self.note_missing('asset', 'not an object')
            return
        path = entry.get('path', '')
        uri = entry.get('data')
        if not isinstance(uri, str):
            kind = entry.get('type', '')
            blob = entry.get('base64')
            if isinstance(blob, str) and isinstance(kind, str):
                uri = f'data:{kind};base64,{blob}'
        if not isinstance(uri, str):
            self.note_missing(str(path), 'no picture data')
            return
        try:
            _mime, raw = _split_data_uri(uri)
        except ValueError as error:
            self.note_missing(str(path), str(error))
            return
        self.write_bytes(path, raw)

    def inline_uris(self, value, key=''):
        if isinstance(value, str):
            return _DATA_URI.sub(lambda match: self._uri_file(match.group(0)), value)
        if isinstance(value, list):
            return [self.inline_uris(item, key) for item in value]
        if isinstance(value, dict):
            return {k: self.inline_uris(v, k) for k, v in value.items()}
        return value

    def _uri_file(self, uri):
        if uri in self.uris:
            return self.uris[uri]
        try:
            mime, raw = _split_data_uri(uri)
        except ValueError as error:
            self.note_missing(uri[:60], str(error))
            return uri
        ext = _EXT.get(mime, '.img')
        number = len(self.used) + 1
        while True:
            rel = f'images/image-{number}{ext}'
            target, _ = _safe_target(self.out, rel, self.backup_names)
            if not target.exists() and rel.lower() not in self.used:
                break
            number += 1
        written = self.write_bytes(rel, raw)
        if written is None:
            return uri
        self.uris[uri] = written
        return written

    def recover_old_page_refs(self, html, text):
        matches = list(_OLD_REF.finditer(text))
        if not matches:
            return text
        pattern = ''
        refs = []
        last = 0
        for match in matches:
            pattern += re.escape(text[last:match.start()])
            pattern += _OLD_DATA
            refs.append(match.group(0))
            last = match.end()
        pattern += re.escape(text[last:])
        found = re.search(pattern, html, re.S)
        if not found:
            for ref in _unique(refs):
                self.note_missing(ref, 'picture not stored in this file')
            return text
        for ref, uri in zip(refs, found.groups()):
            if ref in self.uris:
                continue
            try:
                _mime, raw = _split_data_uri(uri)
            except ValueError as error:
                self.note_missing(ref, str(error))
                continue
            written = self.write_bytes(ref, raw)
            if written:
                self.uris[ref] = written
        return text


def _brand_file(out, raw_name, brand):
    """Write the brand file inside out; return its relative path or a reason string."""
    if not isinstance(raw_name, str) or not raw_name.strip():
        return 'empty file name'
    text = raw_name.replace('\\', '/')
    if text.startswith('/') or re.match(r'^[A-Za-z]:', text):
        return 'path is outside the folder'
    parts = []
    for segment in text.split('/'):
        if segment in ('', '.'):
            continue
        if segment == '..':
            return 'path is outside the folder'
        if _BAD_CHARS.search(segment) or segment.endswith((' ', '.')) or _DEVICE.match(segment):
            return 'file name is not safe on every system'
        parts.append(segment)
    if not parts or (len(parts) == 1 and parts[0] in (_RESERVED - {'brand.json'})):
        return 'file name is used by the deck source'
    rel = '/'.join(parts)
    target = out.joinpath(*parts)
    if not is_inside(target, out) or target.is_symlink():
        return 'path is outside the folder'
    base = posixpath.dirname(rel)
    saved = dict(brand)
    if base:
        for key in ('logo', 'logo_dark'):
            value = saved.get(key)
            if isinstance(value, str) and value and not value.lower().startswith(
                    ('data:', 'http://', 'https://', '//')) and not value.startswith('/'):
                norm = posixpath.normpath(value.replace('\\', '/'))
                if norm != '..' and not norm.startswith('../'):
                    saved[key] = posixpath.relpath(norm, base)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text(target, json.dumps(saved, ensure_ascii=False, indent=2), exclusive=True)
    except KitError as error:
        return error.message
    except OSError as error:
        return error.strerror or str(error)
    return rel


def _unique(items):
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def extract(path, out, force=False):
    """Recover deck.json, facts and pictures from a finished HTML file."""
    html = read_text(path, 'Deck file')
    match = _SOURCE_RE.search(html)
    if not match:
        raise KitError('This file was not made with slides-kit, or its source was removed.')
    data = parse_json(match[1], where=path)
    if not isinstance(data, dict) or 'kit' not in data or 'deck' not in data:
        raise KitError('The deck source in this file is incomplete.', where=path)
    deck = data.get('deck')
    if not isinstance(deck, dict):
        raise KitError('The deck source in this file is incomplete.', where=path)
    out = Path(out)
    if out.exists() and not out.is_dir():
        raise KitError(f'{out} is a file, not a folder.',
                       hint='Choose a folder for the recovered deck.')
    if out.is_symlink():
        raise KitError(f'{out} is a link, not a plain folder.',
                       hint='Choose a new folder name.')
    backup_names = []
    backup_path = None
    if out.exists():
        entries = list(out.iterdir())
        if entries and not force:
            free = _free_name(out)
            raise KitError(
                f'{out} already has something in it.',
                hint=f'Choose a new folder such as {free}, or pass --force to keep the old '
                     'files in before-extract and replace them.')
        if entries and force:
            base = 'before-extract'
            number = 2
            while (out / base).exists():
                base = f'before-extract-{number}'
                number += 1
            backup = out / base
            backup.mkdir()
            for entry in entries:
                shutil.move(str(entry), str(backup / entry.name))
            backup_names.append(base)
            backup_path = backup
    out.mkdir(parents=True, exist_ok=True)

    restorer = _Restorer(out, backup_names)
    facts = data.get('facts') if 'facts' in data else {}
    if not isinstance(facts, dict):
        facts = {}
    custom_js = data.get('custom_js') if isinstance(data.get('custom_js'), str) else ''
    custom_css = data.get('custom_css') if isinstance(data.get('custom_css'), str) else ''
    assets = data.get('assets')
    if isinstance(assets, list):
        for entry in assets:
            restorer.restore_asset(entry)
    legacy = int(data.get('format', 1) or 1) < FORMAT
    if legacy:
        custom_js = restorer.recover_old_page_refs(html, custom_js)
        custom_css = restorer.recover_old_page_refs(html, custom_css)
    deck = restorer.inline_uris(deck)
    facts = restorer.inline_uris(facts)
    custom_js = restorer.inline_uris(custom_js)
    custom_css = restorer.inline_uris(custom_css)

    files = []
    write_text(out / 'deck.json', json.dumps(deck, ensure_ascii=False, indent=2), exclusive=True)
    files.append('deck.json')
    write_text(out / 'facts.json', json.dumps(facts, ensure_ascii=False, indent=2), exclusive=True)
    files.append('facts.json')
    for name, text in (('custom.js', custom_js), ('custom.css', custom_css)):
        if text:
            write_text(out / name, text, exclusive=True)
            files.append(name)
    brand = data.get('brand')
    brand_name = data.get('brand_file')
    if not (isinstance(brand_name, str) and brand_name.strip()):
        brand_name = deck.get('brand') if isinstance(deck.get('brand'), str) else None
    if isinstance(brand, dict) and (brand_name or 'brand' in deck):
        target_name = brand_name or 'brand.json'
        saved = _brand_file(out, target_name, brand)
        if isinstance(saved, str):
            files.append(saved)
        else:
            restorer.note_missing(target_name, saved)
    files.extend(restorer.restored)

    kit_name = display(data.get('kit', '?'))
    style_name = display(deck.get('style', ''))
    print(f'Recovered into {display(out)} (made with slides-kit {kit_name}, style {style_name})')
    if backup_path is not None:
        print(f'Old files kept in {display(backup_path)}')
    print('Came back: ' + (', '.join(files) if files else 'nothing'))
    if restorer.could_not:
        print('Could not restore: ' + '; '.join(restorer.could_not))
    else:
        print('Could not restore: nothing')
    if 'custom.js' in files:
        print('Note: custom.js is code from this deck and runs when the deck is opened.')
    return out
