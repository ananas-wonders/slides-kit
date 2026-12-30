"""Final fix tests for lane images: SVG sizing and cleaning, brand x_ fields."""
import base64
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.dom import minidom

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
BUILD = SCRIPTS / 'build.py'
SHARE = SCRIPTS / 'share.py'
sys.path.insert(0, str(SCRIPTS))

from kit import brand, images, page  # noqa: E402
from kit.errors import KitError  # noqa: E402

SOURCE_RE = re.compile(
    r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>', re.S)
SVG_URI_RE = re.compile(r'data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)')

LOGO_SVG = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">\n'
    '<rect width="64" height="64" rx="8" fill="#0A6E5C"/>\n'
    '</svg>\n')
PIC_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180">'
    '<rect width="320" height="180" fill="#DCE6F0"/></svg>')


def svg_with_secrets():
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!-- Generator: Adobe Illustrator 27.0, /home/alice/private/logo.ai -->\n'
        '<svg xmlns="http://www.w3.org/2000/svg"\n'
        '     xmlns:xlink="http://www.w3.org/1999/xlink"\n'
        '     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"\n'
        '     xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"\n'
        '     xmlns:i="http://ns.adobe.com/AdobeIllustrator/10.0/"\n'
        '     xmlns:dc="http://purl.org/dc/elements/1.1/"\n'
        '     xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"\n'
        '     width="64" height="64" viewBox="0 0 64 64" version="1.1"\n'
        '     inkscape:version="1.2" sodipodi:docname="/Users/alice/secret/logo.svg"\n'
        '     i:viewOrigin="0 0" enable-background="new 0 0 64 64"\n'
        '     data-name="/Users/alice/secret/logo">\n'
        '  <title>Adobe Illustrator artwork /Users/alice/secret/logo</title>\n'
        '  <desc>Created with Inkscape /home/alice/secret</desc>\n'
        '  <metadata><rdf:RDF><cc:Work><dc:title>S_SVGMETA7QV</dc:title>'
        '</cc:Work></rdf:RDF></metadata>\n'
        '  <sodipodi:namedview id="base" inkscape:zoom="1"/>\n'
        '  <i:pgf id="adobe">S_SVGPGF7QX</i:pgf>\n'
        '  <style>.st0{fill:#0A6E5C}/* /home/alice/secret.css */</style>\n'
        '  <!-- S_SVGCOMMENT7QU -->\n'
        '  <rect width="64" height="64" rx="6" fill="#0A6E5C"/>\n'
        '  <image href="/Users/alice/secret/logo.png" width="4" height="4"/>\n'
        '  <rect style="fill:url(/home/alice/secret/pattern.png)" width="1" height="1"/>\n'
        '  <use xlink:href="#local"/>\n'
        '</svg>\n')


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True,
                          text=True, encoding='utf-8', timeout=180)


def write_deck(folder, deck, extra=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                      encoding='utf-8')
    for name, content in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')
    return folder


def tiny_deck(**extra):
    deck = {
        'title': 'Test deck', 'minutes': 2,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A short note.'},
        ]}],
    }
    deck.update(extra)
    return deck


def decode_svg_uris(text):
    return [base64.b64decode(match).decode('utf-8')
            for match in SVG_URI_RE.findall(text)]


class SvgSizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='final-images-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def load_svg(self, name, text):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return images.load(path)

    def test_viewbox_only_svgs_get_their_size_from_the_viewbox(self):
        cases = [
            ('square', '0 0 64 64', '64', '64'),
            ('wide', '0 0 240 64', '240', '64'),
            ('commas', '0,0,120,40', '120', '40'),
            ('offset', '-10 -20 300 150', '300', '150'),
        ]
        for name, viewbox, width, height in cases:
            with self.subTest(name=name):
                svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}">'
                       '<rect width="10" height="10"/></svg>')
                mime, clean, info = self.load_svg(f'{name}.svg', svg)
                self.assertEqual(mime, 'image/svg+xml')
                text = clean.decode('utf-8')
                self.assertIn(f'width="{width}"', text)
                self.assertIn(f'height="{height}"', text)
                self.assertIn(f'viewBox="{viewbox}"', text)
                self.assertTrue(info['resized'])
                self.assertEqual(info['removed'], [])
                self.assertEqual(info['warnings'], [])

    def test_one_missing_side_is_worked_out_from_the_viewbox(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" '
               'viewBox="0 0 100 50"><rect width="10" height="10"/></svg>')
        _mime, clean, _info = self.load_svg('one.svg', svg)
        text = clean.decode('utf-8')
        self.assertIn('width="200"', text)
        self.assertIn('height="100"', text)

    def test_percentage_sizes_are_replaced_by_the_viewbox_size(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" '
               'viewBox="0 0 64 32"><rect width="10" height="10"/></svg>')
        _mime, clean, _info = self.load_svg('percent.svg', svg)
        text = clean.decode('utf-8')
        self.assertIn('width="64"', text)
        self.assertIn('height="32"', text)
        self.assertNotIn('100%', text)

    def test_svg_without_width_height_or_viewbox_is_a_clear_must(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>'
        with self.assertRaises(KitError) as caught:
            self.load_svg('blank.svg', svg)
        message = str(caught.exception)
        self.assertIn('blank.svg', message)
        lowered = message.lower()
        self.assertIn('width', lowered)
        self.assertIn('height', lowered)
        self.assertIn('viewbox', lowered)

    def test_svg_with_width_and_height_is_unchanged(self):
        raw = (b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
               b'<circle r="4"/></svg>')
        path = self.root / 'clean.svg'
        path.write_bytes(raw)
        mime, clean, info = images.load(path)
        self.assertEqual(mime, 'image/svg+xml')
        self.assertEqual(clean, raw)
        self.assertFalse(info['resized'])
        self.assertEqual(info['removed'], [])
        self.assertEqual(info['warnings'], [])

    def test_svg_cleaning_removes_private_and_editor_data(self):
        path = self.root / 'dirty.svg'
        original = svg_with_secrets()
        path.write_text(original, encoding='utf-8')
        _mime, clean, info = images.load(path)
        text = clean.decode('utf-8')
        for token in ('S_SVGCOMMENT7QU', 'S_SVGMETA7QV', 'S_SVGPGF7QX',
                      '<metadata', '<title', '</title', '<desc', '</desc',
                      'inkscape', 'sodipodi', 'AdobeIllustrator',
                      'enable-background', 'data-name', 'adobe', 'rdf:',
                      'dc:', 'cc:', 'i:pgf', '/Users/alice', '/home/alice'):
            self.assertNotIn(token, text, token)
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', text)
        self.assertIn('xmlns:xlink="http://www.w3.org/1999/xlink"', text)
        self.assertIn('fill="#0A6E5C"', text)
        self.assertIn('xlink:href="#local"', text)
        self.assertIn('comments', info['removed'])
        self.assertIn('metadata', info['removed'])
        self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_files_of_many_programs_stay_valid_and_lose_their_secrets(self):
        svg, xlink = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'
        files = {
            'prefix': f'<ns0:svg xmlns:ns0="{svg}" xmlns:ns1="{xlink}" viewBox="0 0 40 20">'
                      '<ns0:g id="a"/><ns0:use ns1:href="#a"/></ns0:svg>',
            'prefixed-secrets': f'<svg:svg xmlns:svg="{svg}" viewBox="0 0 40 20">'
                                '<svg:script>SECRET()</svg:script><svg:title>SECRET</svg:title>'
                                '<svg:metadata>SECRET</svg:metadata><svg:rect/></svg:svg>',
            'processing': f'<?xpacket begin="" id="SECRET"?><svg xmlns="{svg}" '
                          'viewBox="0 0 40 20"/>',
            'greater-than': f'<svg xmlns="{svg}" data-x="a>b" viewBox="0 0 40 20"/>',
            'editor': f'<svg xmlns="{svg}" xmlns:inkscape="http://i" inkscape:path="/SECRET" '
                      'viewBox="0,0,40,20"><inkscape:grid id="SECRET"/></svg>',
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                with self.subTest(name):
                    path = Path(tmp) / (name + '.svg')
                    path.write_text(text, encoding='utf-8')
                    clean = images.load(path)[1].decode('utf-8')
                    root = minidom.parseString(clean).documentElement
                    self.assertEqual((root.getAttribute('width'), root.getAttribute('height')),
                                     ('40', '20'))
                    self.assertNotIn('SECRET', clean)

    def test_shared_brand_logo_outside_deck_is_cleaned_and_sized(self):
        deck = self.root / 'talk'
        shared = self.root / 'shared'
        deck.mkdir()
        (shared / 'images').mkdir(parents=True)
        (shared / 'images' / 'logo.svg').write_text(
            svg_with_secrets().replace('width="64" height="64" ', ''),
            encoding='utf-8')
        (shared / 'brand.json').write_text(json.dumps({
            'accent': '#0A6E5C', 'logo': 'images/logo.svg',
            'logo_alt': 'Acme logo', 'x_brand_secret': 'SX_BRAND7Q',
        }), encoding='utf-8')
        result = brand.resolve({'brand': '../shared/brand.json'}, deck)
        self.assertEqual(result['brand']['x_brand_secret'], 'SX_BRAND7Q')
        logo = result['brand']['logo']
        self.assertTrue(logo.startswith('data:image/svg+xml;base64,'))
        decoded = base64.b64decode(logo.split(',', 1)[1]).decode('utf-8')
        self.assertIn('width="64"', decoded)
        self.assertIn('height="64"', decoded)
        for token in ('S_SVGCOMMENT7QU', 'S_SVGMETA7QV', 'inkscape', 'adobe'):
            self.assertNotIn(token, decoded)


class BuildAndShareSvgTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='final-images-build-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make_deck(self):
        deck = tiny_deck()
        deck['brand'] = {
            'logo': 'images/logo.svg', 'logo_alt': 'North Shop logo',
            'logo_everywhere': True,
        }
        deck['sections'][0]['slides'].append({
            'id': 'pic', 'type': 'picture', 'title': 'The diagram',
            'say': 'A small diagram.', 'image': 'images/pic.svg',
            'image_alt': 'A blue rectangle', 'notes': 'Show the diagram.',
        })
        brand_json = json.dumps({
            'accent': '#0A6E5C', 'logo': 'images/logo.svg',
            'logo_alt': 'North Shop logo', 'logo_everywhere': True,
            'x_brand_secret': 'SX_BRAND7Q',
        })
        return write_deck(self.root / 'deck', deck, {
            'brand.json': brand_json,
            'images/logo.svg': svg_with_secrets().replace(
                'width="64" height="64" ', ''),
            'images/pic.svg': PIC_SVG,
        })

    def test_built_file_and_share_copies_have_sized_clean_svgs(self):
        deck = self.make_deck()
        # Use the brand file, not the inline object.
        raw = json.loads((deck / 'deck.json').read_text(encoding='utf-8'))
        raw['brand'] = 'brand.json'
        (deck / 'deck.json').write_text(json.dumps(raw), encoding='utf-8')
        html = self.root / 'deck.html'
        result = run(BUILD, deck, '-o', html)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = html.read_text(encoding='utf-8')
        source = json.loads(SOURCE_RE.search(text)[1])
        self.assertEqual(source['brand']['logo_alt'], 'North Shop logo')
        self.assertEqual(source['deck']['sections'][0]['slides'][1]['image_alt'],
                         'A blue rectangle')
        svgs = decode_svg_uris(text)
        self.assertEqual(len(svgs), 2)
        self.assertTrue(any('width="64"' in s and 'height="64"' in s
                            for s in svgs))
        self.assertTrue(any('width="320"' in s and 'height="180"' in s
                            for s in svgs))
        for svg in svgs:
            for token in ('S_SVGCOMMENT7QU', 'S_SVGMETA7QV', 'S_SVGPGF7QX',
                          'inkscape', 'sodipodi', 'adobe'):
                self.assertNotIn(token, svg)

        share_folder = self.root / 'share-folder.html'
        result = run(SHARE, deck, '-o', share_folder)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        share_html = self.root / 'share-html.html'
        result = run(SHARE, html, '-o', share_html)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for out in (share_folder, share_html):
            copy = out.read_text(encoding='utf-8')
            copies = decode_svg_uris(copy)
            self.assertTrue(copies, out.name)
            self.assertTrue(any(
                'width="64" height="64"' in s for s in copies), out.name)
            for svg in copies:
                self.assertTrue('width=' in svg and 'height=' in svg,
                                out.name)
                for token in ('S_SVGCOMMENT7QU', 'S_SVGMETA7QV', 'S_SVGPGF7QX',
                              'inkscape', 'sodipodi', 'adobe'):
                    self.assertNotIn(token, svg)
            self.assertNotIn('S_SVGCOMMENT7QU', copy)
            self.assertNotIn('S_SVGMETA7QV', copy)

    def test_extract_keeps_brand_private_fields(self):
        deck = self.make_deck()
        raw = json.loads((deck / 'deck.json').read_text(encoding='utf-8'))
        raw['brand'] = 'brand.json'
        (deck / 'deck.json').write_text(json.dumps(raw), encoding='utf-8')
        html = self.root / 'deck.html'
        result = run(BUILD, deck, '-o', html)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        back = self.root / 'recovered'
        result = run(BUILD, '--extract', html, '-o', back)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Could not restore: nothing', result.stdout)
        recovered = json.loads((back / 'brand.json').read_text(encoding='utf-8'))
        self.assertEqual(recovered['x_brand_secret'], 'SX_BRAND7Q')
        self.assertEqual(recovered['logo'], 'images/logo.svg')
        extracted_logo = (back / 'images' / 'logo.svg').read_text(encoding='utf-8')
        self.assertIn('width="64"', extracted_logo)
        self.assertNotIn('S_SVGCOMMENT7QU', extracted_logo)
        self.assertNotIn('S_SVGMETA7QV', extracted_logo)
        self.assertIn('Could not restore: nothing', result.stdout)
        again = self.root / 'again.html'
        result = run(BUILD, back, '-o', again)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(html.read_bytes(), again.read_bytes())

    def test_extract_keeps_inline_brand_private_fields(self):
        deck = self.root / 'inline'
        data = tiny_deck(brand={
            'accent': '#0A6E5C', 'footer': 'Inline footer',
            'x_brand_secret': 'SX_INLINE7Q',
        })
        write_deck(deck, data)
        html = self.root / 'inline.html'
        result = run(BUILD, deck, '-o', html)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        source = json.loads(SOURCE_RE.search(html.read_text(encoding='utf-8'))[1])
        self.assertEqual(source['brand']['x_brand_secret'], 'SX_INLINE7Q')
        back = self.root / 'inline-back'
        result = run(BUILD, '--extract', html, '-o', back)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        recovered = json.loads((back / 'brand.json').read_text(encoding='utf-8'))
        self.assertEqual(recovered['x_brand_secret'], 'SX_INLINE7Q')


if __name__ == '__main__':
    unittest.main()
