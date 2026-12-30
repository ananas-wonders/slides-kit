"""Unit tests for scripts/kit/images.py (images lane)."""
import base64
import hashlib
import io
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import zlib
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from kit import images  # noqa: E402
from kit.errors import KitError  # noqa: E402

try:
    from PIL import Image, PngImagePlugin
    HAS_PIL = True
except ImportError:
    Image = PngImagePlugin = None
    HAS_PIL = False
try:
    from PIL import ImageCms
except ImportError:
    ImageCms = None


def noisy_image(width, height):
    """A fast RGB image with far more than 256 colours (photo-like)."""
    r = Image.effect_noise((width, height), 80)
    g = Image.effect_noise((width, height), 80)
    b = Image.effect_noise((width, height), 80)
    return Image.merge('RGB', (r, g, b))


def jpeg_segment(marker, payload):
    return bytes([0xFF, marker]) + struct.pack('>H', len(payload) + 2) + payload


def minimal_png():
    def chunk(kind, payload):
        crc = zlib.crc32(kind + payload) & 0xffffffff
        return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', crc)

    header = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b'\x00\xff\x00\x00')
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + chunk(b'IDAT', pixels) + chunk(b'IEND', b''))


def add_jpeg_secrets(data, xmp=True, iptc=True, comment=True, trailing=True):
    extra = b''
    if xmp:
        xmp_payload = (b'http://ns.adobe.com/xap/1.0/\x00'
                       b'<x:xmpmeta>SECRET-XMP</x:xmpmeta>')
        extra += jpeg_segment(0xE1, xmp_payload)
    if iptc:
        extra += jpeg_segment(0xED, b'Photoshop 3.0\x00SECRET-IPTC')
    if comment:
        extra += jpeg_segment(0xFE, b'SECRET-COMMENT')
    out = data[:2] + extra + data[2:]
    if trailing:
        out += b'SECRET-TRAILING'
    return out


def make_exif(orientation=6, thumbnail=True):
    """Build a big-endian EXIF block with camera data, GPS and an IFD1 thumbnail."""
    def add_data(buf, blob):
        offset = DATA_START + len(buf)
        buf.extend(blob)
        return offset

    desc = b'SECRET-DESCRIPTION\x00'
    make = b'SECRET-CAMERA\x00'
    model = b'SECRET-MODEL\x00'
    software = b'SECRET-SOFTWARE\x00'
    artist = b'SECRET-ARTIST\x00'
    copyright_ = b'SECRET-COPYRIGHT\x00'
    lat = struct.pack('>6I', 51, 1, 30, 1, 26, 1)
    lon = struct.pack('>6I', 0, 1, 7, 1, 40, 1)
    thumb = b'\xff\xd8\xff\xe1\x00\x08SECRET-THUMB\xff\xd9' if thumbnail else b''
    ifd0_start = 8
    ifd0_count = 8
    ifd1_start = ifd0_start + 2 + ifd0_count * 12 + 4
    ifd1_count = 2 if thumbnail else 0
    ifd1_end = ifd1_start + 2 + ifd1_count * 12 + 4
    gps_start = ifd1_end
    gps_count = 4
    DATA_START = gps_start + 2 + gps_count * 12 + 4
    buf = bytearray()
    off_desc = add_data(buf, desc)
    off_make = add_data(buf, make)
    off_model = add_data(buf, model)
    off_software = add_data(buf, software)
    off_artist = add_data(buf, artist)
    off_copy = add_data(buf, copyright_)
    off_lat = add_data(buf, lat)
    off_lon = add_data(buf, lon)
    off_thumb = add_data(buf, thumb) if thumbnail else 0

    def ascii_entry(tag, blob, offset):
        return struct.pack('>HHII', tag, 2, len(blob), offset)

    def long_entry(tag, value):
        return struct.pack('>HHII', tag, 4, 1, value)

    def short_entry(tag, value):
        return struct.pack('>HHIHH', tag, 3, 1, value, 0)

    entries0 = [
        ascii_entry(0x010E, desc, off_desc),
        ascii_entry(0x010F, make, off_make),
        ascii_entry(0x0110, model, off_model),
        short_entry(0x0112, orientation),
        ascii_entry(0x0131, software, off_software),
        ascii_entry(0x013B, artist, off_artist),
        ascii_entry(0x8298, copyright_, off_copy),
        long_entry(0x8825, gps_start),
    ]
    ifd0 = (struct.pack('>H', ifd0_count) + b''.join(entries0)
            + struct.pack('>I', ifd1_start if thumbnail else 0))
    if thumbnail:
        entries1 = [
            long_entry(0x0201, off_thumb),
            long_entry(0x0202, len(thumb)),
        ]
        ifd1 = (struct.pack('>H', 2) + b''.join(entries1) + struct.pack('>I', 0))
    else:
        ifd1 = b''
    entries_gps = [
        struct.pack('>HHI', 1, 2, 2) + b'N\x00\x00\x00',
        struct.pack('>HHII', 2, 5, 3, off_lat),
        struct.pack('>HHI', 3, 2, 2) + b'W\x00\x00\x00',
        struct.pack('>HHII', 4, 5, 3, off_lon),
    ]
    gps = struct.pack('>H', gps_count) + b''.join(entries_gps) + struct.pack('>I', 0)
    header = b'MM\x00*' + struct.pack('>I', 8)
    return b'Exif\x00\x00' + header + ifd0 + ifd1 + gps + bytes(buf)


def add_png_secrets(data, text=True, itxt=True, exif=True, time_chunk=True, trailing=True):
    def chunk(kind, payload):
        crc = zlib.crc32(kind + payload) & 0xffffffff
        return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', crc)

    iend = data.rfind(b'IEND') - 4
    extra = b''
    if text:
        extra += chunk(b'tEXt', b'Author\x00SECRET-PNG-TEXT')
    if itxt:
        extra += chunk(b'iTXt', b'XML:com.adobe.xmp\x00\x00\x00\x00\x00SECRET-PNG-XMP')
    if exif:
        extra += chunk(b'eXIf', make_exif(orientation=1, thumbnail=True)[6:])
    if time_chunk:
        extra += chunk(b'tIME', bytes([7, 200, 1, 2, 3, 4, 5]))
    out = data[:iend] + extra + data[iend:]
    if trailing:
        out += b'SECRET-PNG-TRAILING'
    return out


def add_webp_chunk(data, fourcc, payload):
    pad = b'\x00' if len(payload) & 1 else b''
    body = data[12:] + fourcc + struct.pack('<I', len(payload)) + payload + pad
    return b'RIFF' + struct.pack('<I', len(body) + 4) + b'WEBP' + body


def write_deck(folder, deck, files=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, content in (files or {}).items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding='utf-8')
    return folder


def tiny_deck(**extra):
    deck = {
        'title': 'Image test', 'sections': [
            {'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'A short note.'},
            ]},
        ],
    }
    deck.update(extra)
    return deck


class Base(unittest.TestCase):
    def setUp(self):
        images._CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory(prefix='slides-kit-images-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        images._CACHE.clear()
        self.tmp.cleanup()

    def assert_kit_error(self, call, *fragments):
        with self.assertRaises(KitError) as caught:
            call()
        text = str(caught.exception).lower()
        for fragment in fragments:
            self.assertIn(fragment.lower(), text)
        return caught.exception


class FindRefsTests(Base):
    def test_deck_fields_and_custom_html_only(self):
        deck = {
            'title': 'T',
            'source': 'https://example.com/images/report.png',
            'notes': 'Look in images/team.jpg for the detail.',
            'image': 'images/Cover one.jpg',
            'brand': {
                'logo': 'images/logo.svg',
                'logo_dark': 'images/sub/Logo dark.png',
                'logo_alt': 'images/not-a-field.png',
            },
            'sections': [{'title': 'S', 'slides': [{
                'id': 'a', 'type': 'points', 'title': 'x',
                'notes': 'The logo is at images/notes.jpg in our folder.',
                'image': 'images/slide(1).jpg',
                'html': ('<img src="images/custom.png">'
                         '<a href="https://example.com/images/x.png">x</a>'
                         '<div style="background:url(images/bg.svg)"></div>'),
            }]}],
        }
        refs = images.find_refs(json.dumps(deck, ensure_ascii=False))
        self.assertEqual(refs, [
            'images/Cover one.jpg', 'images/logo.svg', 'images/sub/Logo dark.png',
            'images/slide(1).jpg', 'images/custom.png', 'images/bg.svg',
        ])

    def test_custom_js_css_and_html_contexts(self):
        text = (
            'const cover = "images/Cover one.jpg";\n'
            'const u = "https://example.com/images/report.png";\n'
            'const note = "see images/team.jpg here";\n'
            'const img = `<img src="images/my photo (1).jpg">`;\n'
            '<a href=\'images/sub/Logo dark.png\'>x</a>'
        )
        self.assertEqual(images.find_refs(text), [
            'images/Cover one.jpg', 'images/my photo (1).jpg',
            'images/sub/Logo dark.png',
        ])
        css = ('body{background:url("images/bg.svg")}'
               '.x{background:url(images/sub/pic.png)}'
               '/* see images/not-an-image.jpg */')
        self.assertEqual(images.find_refs(css), ['images/bg.svg', 'images/sub/pic.png'])
        self.assertEqual(images.find_refs('The logo is at images/tiny.png in our folder.'), [])
        self.assertEqual(images.find_refs('url(https://example.com/images/x.png)'), [])
        self.assertEqual(images.find_refs('src="https://example.com/images/x.png"'), [])

    def test_percent_encoded_and_json_escapes(self):
        deck = {
            'title': 'T',
            'sections': [{'title': 'S', 'slides': [{
                'id': 'a', 'type': 'image',
                'image': 'images/صورة فريق.jpg',
                'html': '<img src="images/my%20photo%20(1).jpg">',
            }]}],
        }
        text = json.dumps(deck, ensure_ascii=True)
        self.assertEqual(images.find_refs(text), [
            'images/صورة فريق.jpg', 'images/my%20photo%20(1).jpg',
        ])


@unittest.skipUnless(HAS_PIL, 'Pillow is not installed')
class LoadPillowTests(Base):
    def make_gps_jpeg(self, orientation=6):
        image = noisy_image(2400, 800)
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=90, exif=make_exif(orientation))
        return add_jpeg_secrets(raw.getvalue())

    def test_jpeg_turns_shrinks_and_removes_every_hidden_detail(self):
        src = self.root / 'team.jpg'
        data = self.make_gps_jpeg(orientation=6)
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/jpeg')
        self.assertEqual(info['size'], (640, 1920))
        self.assertEqual(info['original_size'], (2400, 800))
        self.assertTrue(info['turned'])
        self.assertTrue(info['resized'])
        self.assertTrue(info['location_removed'])
        for label in ('EXIF', 'GPS location', 'XMP', 'IPTC', 'comment',
                      'thumbnail', 'trailing data'):
            self.assertIn(label, info['removed'])
        for secret in (b'SECRET-', b'Exif', b'GPS', b'xmpmeta', b'Photoshop', b'comment'):
            self.assertNotIn(secret, clean)
        self.assertEqual(clean[:2], b'\xff\xd8')
        self.assertEqual(clean[-2:], b'\xff\xd9')
        reread = Image.open(io.BytesIO(clean))
        self.assertEqual(reread.format, 'JPEG')
        self.assertEqual(reread.size, (640, 1920))
        self.assertEqual(dict(reread.getexif()), {})
        self.assertEqual(images._jpeg_strip(clean, True)[1]['exif'], False)
        self.assertEqual(src.read_bytes(), data, 'original file was changed')

    def test_orientation_makes_photo_upright(self):
        image = Image.new('RGB', (200, 100), (0, 0, 255))
        image.paste((255, 0, 0), (0, 0, 100, 100))
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=95, exif=make_exif(orientation=6, thumbnail=False))
        src = self.root / 'side.jpg'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        out = Image.open(io.BytesIO(clean)).convert('RGB')
        self.assertEqual(out.size, (100, 200))
        self.assertGreater(out.getpixel((50, 20))[0], 180)
        self.assertGreater(out.getpixel((50, 180))[2], 180)
        self.assertTrue(info['turned'])

    def test_png_photo_becomes_jpeg_and_metadata_is_gone(self):
        image = noisy_image(2200, 600)
        meta = PngImagePlugin.PngInfo()
        meta.add_text('Author', 'SECRET-PNG')
        meta.add_itxt('XML:com.adobe.xmp', '<xmp>SECRET-XMP</xmp>')
        raw = io.BytesIO()
        image.save(raw, 'PNG', pnginfo=meta)
        data = add_png_secrets(raw.getvalue())
        src = self.root / 'photo.png'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/jpeg')
        self.assertEqual(info['size'], (1920, 524))
        self.assertTrue(info['resized'])
        self.assertTrue(info['location_removed'])
        for label in ('EXIF', 'XMP', 'text chunks', 'trailing data', 'timestamp'):
            self.assertIn(label, info['removed'])
        for secret in (b'SECRET-', b'tEXt', b'iTXt', b'eXIf', b'tIME'):
            self.assertNotIn(secret, clean)
        reread = Image.open(io.BytesIO(clean))
        self.assertEqual(dict(reread.getexif()), {})
        self.assertEqual(src.read_bytes(), data)

    def test_drawing_keeps_png_and_is_not_upscaled(self):
        image = Image.new('RGB', (100, 80), (250, 250, 250))
        image.paste((200, 20, 20), (10, 10, 50, 40))
        raw = io.BytesIO()
        image.save(raw, 'PNG')
        src = self.root / 'drawing.png'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/png')
        self.assertEqual(info['size'], (100, 80))
        self.assertFalse(info['resized'])
        self.assertEqual(Image.open(io.BytesIO(clean)).size, (100, 80))

    def test_clean_opaque_png_photo_still_becomes_jpeg(self):
        raw = io.BytesIO()
        noisy_image(400, 300).save(raw, 'PNG')
        src = self.root / 'clean-photo.png'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/jpeg')
        self.assertEqual(Image.open(io.BytesIO(clean)).format, 'JPEG')

    def test_max_px_shrinks_and_never_upscales(self):
        raw = io.BytesIO()
        noisy_image(800, 400).save(raw, 'JPEG', quality=85)
        src = self.root / 'size.jpg'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src, max_px=200)
        self.assertEqual(info['size'], (200, 100))
        self.assertTrue(info['resized'])
        self.assertEqual(Image.open(io.BytesIO(clean)).size, (200, 100))
        mime, clean, info = images.load(src, max_px=1920)
        self.assertEqual(info['size'], (800, 400))
        self.assertFalse(info['resized'])

    def test_transparent_png_keeps_png_and_alpha(self):
        opaque = noisy_image(3000, 600).convert('RGBA')
        transparent = Image.new('RGBA', (3000, 600), (0, 0, 0, 0))
        image = Image.composite(opaque, transparent, opaque.getchannel('A'))
        # Make the left third fully transparent.
        image.paste((0, 0, 0, 0), (0, 0, 1000, 600))
        raw = io.BytesIO()
        image.save(raw, 'PNG')
        src = self.root / 'transparent.png'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/png')
        self.assertEqual(info['size'], (1920, 384))
        out = Image.open(io.BytesIO(clean))
        self.assertEqual(out.mode, 'RGBA')
        self.assertEqual(out.getpixel((10, 10))[3], 0)
        self.assertEqual(out.getpixel((1900, 10))[3], 255)
        self.assertTrue(info['resized'])

    def test_icc_profile_is_converted_to_srgb_and_removed(self):
        if ImageCms is None:
            self.skipTest('ImageCms is not available')
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        image = noisy_image(600, 400)
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=90, icc_profile=profile)
        src = self.root / 'icc.jpg'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        self.assertIn('ICC profile', info['removed'])
        self.assertNotIn(b'ICC_PROFILE', clean)
        self.assertIsNone(Image.open(io.BytesIO(clean)).info.get('icc_profile'))

    def test_animated_gif_stays_animated_and_resizes(self):
        frames = [Image.new('RGB', (2400, 400), colour)
                  for colour in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        raw = io.BytesIO()
        frames[0].save(raw, 'GIF', save_all=True, append_images=frames[1:],
                       duration=[100, 150, 200], loop=0)
        gif = raw.getvalue()
        flags = gif[10]
        palette = 3 * (2 ** ((flags & 7) + 1)) if flags & 0x80 else 0
        comment_text = b'SECRET-GIF-COMMENT'
        comment = b'\x21\xfe' + bytes([len(comment_text)]) + comment_text + b'\x00'
        data = gif[:13 + palette] + comment + gif[13 + palette:] + b'SECRET-GIF-TRAIL'
        src = self.root / 'moving.gif'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/gif')
        self.assertTrue(info['animated'])
        self.assertEqual(info['size'], (1920, 320))
        self.assertIn('comment', info['removed'])
        self.assertIn('trailing data', info['removed'])
        self.assertNotIn(b'SECRET', clean)
        out = Image.open(io.BytesIO(clean))
        self.assertEqual(out.n_frames, 3)
        expected = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
        for index in range(3):
            out.seek(index)
            pixel = out.convert('RGB').getpixel((960, 160))
            for got, want in zip(pixel, expected[index]):
                self.assertLessEqual(abs(got - want), 25)
            self.assertEqual(out.info.get('duration'), [100, 150, 200][index])

    def test_animated_webp_stays_animated_and_drops_exif_and_xmp(self):
        frames = [Image.new('RGBA', (500, 300), colour)
                  for colour in ((255, 0, 0, 255), (0, 0, 255, 128))]
        raw = io.BytesIO()
        frames[0].save(raw, 'WEBP', save_all=True, append_images=frames[1:],
                       duration=120, loop=0)
        data = add_webp_chunk(raw.getvalue(), b'EXIF', make_exif(orientation=1,
                                                                 thumbnail=False))
        data = add_webp_chunk(data, b'XMP ', b'<xmp>SECRET-XMP</xmp>')
        src = self.root / 'moving.webp'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/webp')
        self.assertTrue(info['animated'])
        self.assertIn('EXIF', info['removed'])
        self.assertIn('XMP', info['removed'])
        self.assertNotIn(b'SECRET', clean)
        self.assertNotIn(b'EXIF', clean)
        self.assertNotIn(b'XMP ', clean)
        out = Image.open(io.BytesIO(clean))
        self.assertEqual(out.n_frames, 2)
        self.assertTrue(out.is_animated)

    def test_tiff_converts_and_strips_metadata(self):
        image = noisy_image(700, 400)
        raw = io.BytesIO()
        image.save(raw, 'TIFF', tiffinfo={270: 'SECRET-TIFF-DESC', 305: 'SECRET-SOFT'})
        src = self.root / 'scan.tiff'
        src.write_bytes(raw.getvalue())
        mime, clean, info = images.load(src)
        self.assertIn(mime, ('image/jpeg', 'image/png'))
        self.assertEqual(info['size'], (700, 400))
        self.assertNotIn(b'SECRET', clean)
        self.assertIn('EXIF', info['removed'])

    def test_heic_without_reader_gives_clear_message(self):
        src = self.root / 'phone.heic'
        src.write_bytes(b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic')
        err = self.assert_kit_error(lambda: images.load(src), 'heic',
                                    'save it as jpeg or png')
        text = str(err).lower()
        self.assertNotIn('pillow-heif', text)
        self.assertNotIn('traceback', text)
        self.assertNotIn('0x', text)

    def test_svg_sanitises_scripts_and_external_links(self):
        svg = (
            '<?xml version="1.0"?>'
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
            'onload="evil()">'
            '<script>alert(1)</script>'
            '<a href="https://evil.example/x"><text>hi</text></a>'
            '<use xlink:href="#local"/>'
            '<image href="https://evil.example/p.png"/>'
            '<rect style="fill:url(https://evil.example/g)"/>'
            '</svg>'
        ).encode('utf-8')
        src = self.root / 'logo.svg'
        src.write_bytes(svg)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/svg+xml')
        text = clean.decode('utf-8')
        self.assertNotIn('<script', text)
        self.assertNotIn('onload', text)
        self.assertNotIn('https://evil.example', text)
        self.assertIn('#local', text)
        self.assertIn('scripts', info['removed'])
        self.assertIn('links', info['removed'])
        self.assertEqual(len(info['warnings']), 1)
        self.assertIn('Removed', info['warnings'][0])
        self.assertIn('logo.svg', info['warnings'][0])
        self.assertEqual(src.read_bytes(), svg)

    def test_clean_svg_is_embedded_unchanged(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">' \
              b'<circle r="4"/></svg>'
        src = self.root / 'clean.svg'
        src.write_bytes(svg)
        mime, clean, info = images.load(src)
        self.assertEqual(clean, svg)
        self.assertEqual(info['warnings'], [])
        self.assertEqual(info['removed'], [])


class ResolveEmbedTests(Base):
    def make_file(self, folder, name, data=None):
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if data is None:
            data = b'\x89PNG\r\n\x1a\n' + b'x' * 20
        path.write_bytes(data)
        return path

    def test_tricky_names_and_percent_encoding_work(self):
        if not HAS_PIL:
            self.skipTest('Pillow is not installed')
        deck = self.root / 'deck'
        image = noisy_image(40, 30)
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=80)
        data = raw.getvalue()
        names = [
            'images/Team.jpg', 'images/my photo (1).jpg', 'images/café crème.jpg',
            'images/صورة فريق.jpg', 'images/sub/Deep [1]/Pic.JPG',
        ]
        for name in names:
            self.make_file(deck, name, data)
        quoted = urllib.parse.quote('images/صورة فريق.jpg')
        text = (
            '<img src="images/Team.jpg">'
            '<img src="images/my%20photo%20%281%29.jpg">'
            '<img src="images/café crème.jpg">'
            f'<img src="{quoted}">'
            '<img src="images/sub/Deep [1]/Pic.JPG">'
        )
        report = images.Report()
        out = images.embed(text, deck, report)
        self.assertEqual(out.count('data:image/jpeg;base64,'), 5)
        self.assertNotIn('images/', out)
        self.assertEqual(len(report.images), 5)
        self.assertEqual(sorted(item['name'] for item in report.images), [
            'Pic.JPG', 'Team.jpg', 'café crème.jpg', 'my photo (1).jpg', 'صورة فريق.jpg',
        ])

    def test_prose_and_web_addresses_are_left_alone_when_embedding(self):
        deck = self.root / 'deck'
        self.make_file(deck, 'images/tiny.png', minimal_png())
        deck_data = {
            'title': 'T',
            'source': 'https://example.com/images/report.png',
            'sections': [{'title': 'S', 'slides': [{
                'id': 'a', 'type': 'cover',
                'notes': 'The logo is at images/tiny.png in our folder.',
                'html': '<img src="https://example.com/images/x.png">'
                        '<img src="images/tiny.png">',
            }]}],
        }
        text = json.dumps(deck_data, ensure_ascii=False)
        out = images.embed(text, deck, images.Report())
        parsed = json.loads(out)
        slide = parsed['sections'][0]['slides'][0]
        self.assertEqual(slide['notes'], deck_data['sections'][0]['slides'][0]['notes'])
        self.assertEqual(parsed['source'], deck_data['source'])
        self.assertIn('https://example.com/images/x.png', slide['html'])
        self.assertIn('data:image/png;base64,', slide['html'])
        custom = 'const u="https://example.com/images/x.png"; const s="in images/tiny.png now";'
        self.assertEqual(images.embed(custom, deck, images.Report()), custom)

    def test_wrong_capital_and_near_misses_suggest(self):
        deck = self.root / 'deck'
        self.make_file(deck, 'images/Team.jpg', b'JPEG')
        self.make_file(deck, 'images/sub/Deep [1]/Pic.JPG', b'JPEG')
        err = self.assert_kit_error(
            lambda: images.resolve('images/team.jpg', deck),
            'missing image', 'images/team.jpg', 'Did you mean images/Team.jpg?')
        self.assertIn('Did you mean images/Team.jpg?', str(err))
        err = self.assert_kit_error(lambda: images.resolve('images/Team.jp', deck),
                                    'Did you mean images/Team.jpg?')
        err = self.assert_kit_error(lambda: images.resolve('Images/Team.jpg', deck),
                                    'Did you mean images/Team.jpg?')
        err = self.assert_kit_error(lambda: images.resolve('images/Teem.jpg', deck),
                                    'Did you mean images/Team.jpg?')
        err = self.assert_kit_error(
            lambda: images.resolve('images/sub/deep [1]/pic.jpg', deck),
            'Did you mean images/sub/Deep [1]/Pic.JPG?')
        err = self.assert_kit_error(
            lambda: images.embed('<img src="images/team.jpg">', deck),
            'missing image', 'Did you mean images/Team.jpg?')

    def test_paths_outside_folder_and_symlinks_are_refused(self):
        deck = self.root / 'deck'
        self.make_file(deck, 'images/ok.png', b'PNG')
        secret = self.root / 'secret.txt'
        secret.write_bytes(b'SECRET')
        for bad in ('images/../../secret.txt', '../secret.txt', '/etc/passwd',
                    'images/sub/../../../secret.txt', 'images/%2e%2e/%2e%2e/secret.txt'):
            err = self.assert_kit_error(lambda bad=bad: images.resolve(bad, deck),
                                        'leaves the deck folder')
            self.assertIn(bad, str(err))
        link = deck / 'images' / 'leak.png'
        link.symlink_to(secret)
        err = self.assert_kit_error(lambda: images.resolve('images/leak.png', deck),
                                    'links outside the deck folder')
        self.assertIn('Copy the picture into images/', str(err))
        self.assertNotIn(b'SECRET', str(err).encode())
        deck_json = json.dumps({'title': 'T', 'sections': [{'title': 'S', 'slides': [
            {'id': 'a', 'type': 'cover', 'image': '../secret.txt'}]}]})
        self.assert_kit_error(lambda: images.embed(deck_json, deck),
                              'leaves the deck folder')
        web = json.dumps({'title': 'T', 'sections': [{'title': 'S', 'slides': [
            {'id': 'a', 'type': 'cover', 'image': 'https://example.com/a.jpg'}]}]})
        self.assert_kit_error(lambda: images.embed(web, deck), 'not a web address')

    def test_directory_and_missing_messages(self):
        deck = self.root / 'deck'
        self.make_file(deck, 'images/sub/x.png', b'PNG')
        self.assert_kit_error(lambda: images.resolve('images/sub', deck),
                              'is a folder, not a file', 'images/sub')
        self.assert_kit_error(lambda: images.resolve('images/gone.png', deck),
                              'missing image', 'images/gone.png')

    def test_report_summary_format_and_same_photo_prepared_once(self):
        if not HAS_PIL:
            self.skipTest('Pillow is not installed')
        report = images.Report()
        for name, old, new, location in (
            ('team.jpg', 4_000_000, 600_000, True),
            ('site.jpg', 2_400_000, 300_000, False),
            ('room.jpg', 2_000_000, 200_000, False),
        ):
            info = {'original_bytes': old, 'bytes': new, 'removed': [],
                    'location_removed': location, 'warnings': []}
            report.add('images/' + name, self.root / name, 'image/jpeg', info)
        self.assertEqual(report.summary(),
                         '3 photos, 8.4 MB became 1.1 MB; '
                         'location data removed from team.jpg')

        deck = self.root / 'deck'
        image = noisy_image(200, 100).convert('RGB')
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=80)
        self.make_file(deck, 'images/team.jpg', raw.getvalue())
        images._CACHE.clear()
        calls = []
        original_load = images.load

        def counted(path, max_px=1920):
            calls.append(Path(path).name)
            return original_load(path, max_px=max_px)

        images.load = counted
        try:
            shared = images.Report()
            one = images.embed('<img src="images/team.jpg">', deck, shared)
            two = images.embed('url(images/team.jpg)', deck, shared)
        finally:
            images.load = original_load
        self.assertEqual(calls, ['team.jpg'])
        self.assertEqual(len(shared.images), 1)
        self.assertIn('1 photo,', shared.summary())
        uri_one = re.search(r'data:image/jpeg;base64,[A-Za-z0-9+/=]+', one).group(0)
        uri_two = re.search(r'data:image/jpeg;base64,[A-Za-z0-9+/=]+', two).group(0)
        self.assertEqual(uri_one, uri_two)

    def test_inline_images_compatibility(self):
        if not HAS_PIL:
            self.skipTest('Pillow is not installed')
        deck = self.root / 'deck'
        image = Image.new('RGB', (40, 30), (20, 40, 60))
        raw = io.BytesIO()
        image.save(raw, 'PNG')
        self.make_file(deck, 'images/a.png', raw.getvalue())
        stderr = io.StringIO()
        old = sys.stderr
        sys.stderr = stderr
        try:
            out = images.inline_images('<img src="images/a.png">', deck)
        finally:
            sys.stderr = old
        self.assertIn('data:image/png;base64,', out)
        self.assertIn('1 photo', stderr.getvalue())
        self.assert_kit_error(lambda: images.inline_images('url(images/no.png)', deck),
                              'missing image', 'images/no.png')


class NoPillowTests(Base):
    def setUp(self):
        super().setUp()
        self._old_pillow = images.HAVE_PILLOW
        images.HAVE_PILLOW = False

    def tearDown(self):
        images.HAVE_PILLOW = self._old_pillow
        super().tearDown()

    @unittest.skipUnless(HAS_PIL, 'Pillow is not installed to create fixtures')
    def test_jpeg_strips_segments_keeps_size_and_warns_to_turn(self):
        image = noisy_image(1000, 500)
        raw = io.BytesIO()
        image.save(raw, 'JPEG', quality=85, exif=make_exif(orientation=6))
        data = add_jpeg_secrets(raw.getvalue())
        src = self.root / 'big.jpg'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/jpeg')
        self.assertFalse(info['used_pillow'])
        self.assertFalse(info['resized'])
        self.assertTrue(info['turned'])
        self.assertTrue(info['location_removed'])
        self.assertEqual(info['size'], (1000, 500))
        self.assertEqual(info['bytes'], len(clean))
        for label in ('EXIF', 'GPS location', 'XMP', 'IPTC', 'comment',
                      'thumbnail', 'trailing data'):
            self.assertIn(label, info['removed'])
        for secret in (b'SECRET-', b'Exif', b'xmpmeta', b'Photoshop'):
            self.assertNotIn(secret, clean)
        self.assertEqual(clean[:2], b'\xff\xd8')
        self.assertEqual(clean[-2:], b'\xff\xd9')
        self.assertEqual(len(clean), len(clean))
        warnings = ' '.join(info['warnings']).lower()
        self.assertIn('photos stay large', warnings)
        self.assertIn('needs turning', warnings)
        self.assertIn('pillow', warnings)
        self.assertEqual(src.read_bytes(), data)

    @unittest.skipUnless(HAS_PIL, 'Pillow is not installed to create fixtures')
    def test_png_strips_chunks_and_keeps_icc_profile(self):
        image = noisy_image(300, 200)
        raw = io.BytesIO()
        image.save(raw, 'PNG')
        data = add_png_secrets(raw.getvalue())
        src = self.root / 'big.png'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/png')
        self.assertFalse(info['resized'])
        self.assertEqual(info['size'], (300, 200))
        for secret in (b'SECRET-', b'tEXt', b'iTXt', b'eXIf', b'tIME'):
            self.assertNotIn(secret, clean)
        after = images._png_strip(clean, True)[1]
        self.assertFalse(after['exif'] or after['text'] or after['trailing']
                         or after['timestamp'])
        self.assertIn('photos stay large', ' '.join(info['warnings']).lower())

    def test_gif_and_webp_remove_metadata_without_pillow(self):
        gif = base64.b64decode(
            'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        flags = gif[10]
        palette = 3 * (2 ** ((flags & 7) + 1)) if flags & 0x80 else 0
        comment = b'\x21\xfe\x0eSECRET-COMMENT\x00'
        loop = b'\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00'
        app = b'\x21\xff\x06FOOAPP\x01x\x00'
        data = gif[:13 + palette] + loop + comment + app + gif[13 + palette:] + b'TRAIL'
        src = self.root / 'marked.gif'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/gif')
        self.assertNotIn(b'SECRET-COMMENT', clean)
        self.assertNotIn(b'FOOAPP', clean)
        self.assertNotIn(b'TRAIL', clean)
        self.assertIn(b'NETSCAPE2.0', clean)
        self.assertEqual(clean[:6], b'GIF89a')
        self.assertIn('comment', info['removed'])
        self.assertIn('trailing data', info['removed'])
        self.assertNotIn('could not remove hidden details',
                         ' '.join(info['warnings']).lower())
        if HAS_PIL:
            out = Image.open(io.BytesIO(clean))
            self.assertEqual(out.size, (1, 1))
            out.load()

        def chunk(kind, payload):
            pad = b'\x00' if len(payload) % 2 else b''
            return kind + struct.pack('<I', len(payload)) + payload + pad
        body = chunk(b'VP8X', b'\x00' * 10) + chunk(b'EXIF', b'SECRET-GPS') \
            + chunk(b'XMP ', b'SECRET-XMP')
        webp = b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WEBP' + body + b'TAIL'
        src2 = self.root / 'marked.webp'
        src2.write_bytes(webp)
        mime2, clean2, info2 = images.load(src2)
        self.assertEqual(mime2, 'image/webp')
        self.assertNotIn(b'SECRET-GPS', clean2)
        self.assertNotIn(b'SECRET-XMP', clean2)
        self.assertNotIn(b'TAIL', clean2)
        self.assertIn('EXIF', info2['removed'])
        self.assertIn('XMP', info2['removed'])
        self.assertIn('trailing data', info2['removed'])
        self.assertNotIn('could not remove hidden details',
                         ' '.join(info2['warnings']).lower())

    @unittest.skipUnless(HAS_PIL, 'Pillow is not installed to create fixtures')
    def test_animated_gif_keeps_frames_without_pillow(self):
        frames = [Image.new('RGB', (40, 20), colour)
                  for colour in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        raw = io.BytesIO()
        frames[0].save(raw, 'GIF', save_all=True, append_images=frames[1:],
                       duration=[100, 150, 200], loop=0)
        gif = raw.getvalue()
        flags = gif[10]
        palette = 3 * (2 ** ((flags & 7) + 1)) if flags & 0x80 else 0
        text = b'ANIMATED-SECRET-COMMENT'
        comment = b'\x21\xfe' + bytes([len(text)]) + text + b'\x00'
        data = gif[:13 + palette] + comment + gif[13 + palette:] + b'TRAIL'
        src = self.root / 'moving.gif'
        src.write_bytes(data)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/gif')
        self.assertNotIn(b'ANIMATED-SECRET-COMMENT', clean)
        self.assertNotIn(b'TRAIL', clean)
        self.assertIn('comment', info['removed'])
        self.assertIn('trailing data', info['removed'])
        self.assertNotIn('could not remove hidden details',
                         ' '.join(info['warnings']).lower())
        out = Image.open(io.BytesIO(clean))
        self.assertEqual(out.n_frames, 3)
        self.assertEqual(out.info.get('loop'), 0)
        for index, want in enumerate(((255, 0, 0), (0, 255, 0), (0, 0, 255))):
            out.seek(index)
            pixel = out.convert('RGB').getpixel((20, 10))
            for got, expected in zip(pixel, want):
                self.assertLessEqual(abs(got - expected), 25)

    def test_damaged_gif_warns_and_removes_nothing(self):
        content = b'GIF89a' + b'\x00' * 40
        src = self.root / 'bad.gif'
        src.write_bytes(content)
        mime, clean, info = images.load(src)
        self.assertEqual(mime, 'image/gif')
        self.assertEqual(clean, content)
        self.assertEqual(info['removed'], [])
        text = ' '.join(info['warnings']).lower()
        self.assertIn('could not remove hidden details', text)
        self.assertIn('photos stay large', text)

    def test_heic_tiff_and_unknown_have_clear_messages(self):
        for name, magic, words in (
            ('a.tiff', b'II*\x00' + b'\x00' * 20, ('tiff', 'jpeg or png', 'pillow')),
            ('a.heic', b'\x00\x00\x00\x18ftypheic' + b'\x00' * 16, ('heic', 'convert')),
            ('a.bmp', b'BM' + b'\x00' * 20, ('not a supported image', 'jpeg')),
        ):
            src = self.root / name
            src.write_bytes(magic)
            self.assert_kit_error(lambda src=src: images.load(src), *words)

    @unittest.skipUnless(HAS_PIL, 'Pillow is not installed to create fixtures')
    def test_report_warns_once_about_large_photos(self):
        deck = self.root / 'deck'
        raw = io.BytesIO()
        noisy_image(300, 200).save(raw, 'JPEG', quality=80)
        for name in ('images/one.jpg', 'images/two.jpg'):
            target = deck / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw.getvalue())
        report = images.Report()
        out = images.embed('<img src="images/one.jpg"><img src="images/two.jpg">',
                           deck, report)
        self.assertEqual(out.count('data:image/jpeg;base64,'), 2)
        self.assertEqual(len(report.images), 2)
        self.assertEqual(sum('photos stay large' in w.lower() for w in report.warnings), 1)
        self.assertTrue(report.summary().startswith('2 photos,'))


@unittest.skipUnless(HAS_PIL, 'Pillow is not installed')
class BuiltDeckTests(Base):
    def build(self, deck, env_extra=None):
        out = self.root / 'out' / 'deck.html'
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / 'build.py'), str(deck), '-o', str(out)],
            capture_output=True, text=True, timeout=180, env=env)
        return proc, out

    def test_built_deck_reveals_nothing_from_metadata(self):
        deck = self.root / 'deck'
        raw = io.BytesIO()
        noisy_image(2400, 800).save(raw, 'JPEG', quality=90, exif=make_exif(orientation=6))
        team = add_jpeg_secrets(raw.getvalue())
        drawing = Image.new('RGB', (60, 40), (240, 240, 240))
        drawing.paste((200, 20, 20), (5, 5, 30, 20))
        draw_raw = io.BytesIO()
        drawing.save(draw_raw, 'PNG')
        photo_raw = io.BytesIO()
        noisy_image(2200, 600).save(photo_raw, 'PNG')
        photo_png = add_png_secrets(photo_raw.getvalue())
        files = {
            'images/Team.jpg': team,
            'images/logo.png': draw_raw.getvalue(),
            'images/photo.png': photo_png,
            'custom.js': (
                'KIT_ART.team=(w,h)=>`<img src="images/Team.jpg">`;\n'
                'const u="https://example.com/images/report.png";\n'
                'const note="see images/Team.jpg here";\n'
            ),
            'custom.css': 'body{background:url(images/Team.jpg)}',
        }
        deck_json = tiny_deck(
            brand={'logo': 'images/logo.png', 'logo_alt': 'Logo'},
            sections=[{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'image': 'images/Team.jpg',
                 'image_alt': 'The team at work',
                 'notes': 'The logo is at images/Team.jpg in our folder.'},
                {'id': 'web', 'type': 'custom',
                 'source': 'https://example.com/images/report.png',
                 'html': '<img src="images/photo.png">'},
            ]}],
        )
        write_deck(deck, deck_json, files)
        before = {name: hashlib.sha256((deck / name).read_bytes()).hexdigest()
                  for name in files}
        proc, out = self.build(deck)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        html = out.read_bytes()
        for secret in (b'SECRET-', b'PrivateCam', b'Secret', b'xmpmeta',
                       b'Photoshop', b'TRAILING'):
            self.assertNotIn(secret, html, secret)
        text = html.decode('utf-8')
        self.assertIn('The logo is at images/Team.jpg in our folder.', text)
        self.assertIn('https://example.com/images/report.png', text)
        self.assertIn('see images/Team.jpg here', text)
        uris = set(re.findall(r'data:image/(?:jpeg|png);base64,([A-Za-z0-9+/=]+)', text))
        self.assertEqual(len(uris), 3)
        kinds = set()
        for encoded in uris:
            clean = base64.b64decode(encoded)
            kinds.add(clean[:4])
            if clean[:2] == b'\xff\xd8':
                after = images._jpeg_strip(clean, True)[1]
                self.assertFalse(after['exif'] or after['gps'] or after['xmp']
                                 or after['iptc'] or after['comment']
                                 or after['trailing'] or after['thumbnail'])
                self.assertEqual(clean[-2:], b'\xff\xd9')
            else:
                self.assertEqual(clean[:8], b'\x89PNG\r\n\x1a\n')
                after = images._png_strip(clean, True)[1]
                self.assertFalse(after['exif'] or after['text'] or after['xmp']
                                 or after['trailing'] or after['timestamp'])
        self.assertEqual(len(kinds), 2)
        self.assertIn('location data removed from Team.jpg', proc.stderr)
        self.assertIn('became', proc.stderr)
        self.assertTrue((out.parent / 'notes.md').exists())
        after_hashes = {name: hashlib.sha256((deck / name).read_bytes()).hexdigest()
                        for name in files}
        self.assertEqual(before, after_hashes, 'original files were changed')

    def test_build_without_pillow_still_strips_metadata_and_warns(self):
        deck = self.root / 'deck'
        raw = io.BytesIO()
        noisy_image(800, 400).save(raw, 'JPEG', quality=85, exif=make_exif(orientation=6))
        jpeg = add_jpeg_secrets(raw.getvalue())
        png_raw = io.BytesIO()
        noisy_image(300, 200).save(png_raw, 'PNG')
        png = add_png_secrets(png_raw.getvalue())
        deck_json = tiny_deck(
            brand={'logo': 'images/logo.png', 'logo_alt': 'Logo'},
            sections=[{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'image': 'images/big.jpg',
                 'image_alt': 'A large photo'},
            ]}],
        )
        write_deck(deck, deck_json, {'images/big.jpg': jpeg, 'images/logo.png': png})
        stub = self.root / 'stub'
        pil = stub / 'PIL'
        pil.mkdir(parents=True)
        (pil / '__init__.py').write_text('raise ImportError("blocked")\n', encoding='utf-8')
        proc, out = self.build(deck, {'PYTHONPATH': str(stub)})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('photos stay large', proc.stderr)
        self.assertEqual(proc.stderr.lower().count('photos stay large'), 1)
        self.assertIn('needs turning', proc.stderr)
        self.assertEqual(proc.stderr.lower().count('needs turning'), 1)
        html = out.read_bytes()
        for secret in (b'SECRET-', b'PrivateCam', b'xmpmeta', b'Photoshop'):
            self.assertNotIn(secret, html)
        self.assertNotIn(b'Traceback', proc.stderr.encode())

    def test_stress_hill_has_recorded_origin_and_is_clean(self):
        hill = KIT / 'tests' / 'stress' / 'images' / 'hill.jpg'
        script = KIT / 'tests' / 'stress' / 'images' / 'make_hill.py'
        self.assertTrue(hill.is_file())
        self.assertTrue(script.is_file())
        text = script.read_text(encoding='utf-8')
        self.assertIn('in-house', text)
        self.assertIn('MIT', text)
        with Image.open(hill) as image:
            self.assertEqual(image.size, (1200, 700))
            self.assertEqual(dict(image.getexif()), {})
        details = images._jpeg_strip(hill.read_bytes(), True)[1]
        for key in ('exif', 'gps', 'xmp', 'iptc', 'comment', 'thumbnail',
                    'trailing', 'icc', 'other'):
            self.assertFalse(details[key], key)
        target = self.root / 'hill.jpg'
        proc = subprocess.run([sys.executable, str(script), str(target)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with Image.open(target) as made:
            self.assertEqual(made.size, (1200, 700))
            self.assertEqual(dict(made.getexif()), {})


if __name__ == '__main__':
    unittest.main()
