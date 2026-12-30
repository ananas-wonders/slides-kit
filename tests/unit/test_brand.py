"""Unit tests for scripts/kit/brand.py (brand lane)."""
import base64
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / 'scripts'))

from kit import brand  # noqa: E402
from kit.errors import KitError  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"/>'


def rgb_of(hex_text):
    return brand._parse_colour(hex_text, 'test')[0]


class BrandColourTests(unittest.TestCase):
    def test_variables_readable_and_hue_kept(self):
        for accent in ('#4B2380', '#F4D35E', '#0A6E5C', '#D23B22', '#7F7F7F',
                       '#123456', '#abc', '#FFFFFF', '#000000'):
            result = brand.colours(accent)
            self.assertTrue({'--brand', '--brand-ink', '--brand-lit',
                             '--brand-on'} <= set(result))
            self.assertIsInstance(result, dict)
            self.assertIsInstance(result.warnings, list)
            original = rgb_of(result['--brand'])
            ink = rgb_of(result['--brand-ink'])
            lit = rgb_of(result['--brand-lit'])
            on = rgb_of(result['--brand-on'])
            self.assertGreaterEqual(brand._contrast(ink, brand.WHITE), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(lit, brand.DARK), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(on, original), 4.5, accent)
            for derived in (ink, lit):
                l0, a0, b0 = brand._rgb_to_oklab(original)
                l1, a1, b1 = brand._rgb_to_oklab(derived)
                chroma0 = math.hypot(a0, b0)
                if chroma0 > .03:
                    h0 = math.atan2(b0, a0)
                    h1 = math.atan2(b1, a1)
                    delta = abs((h1 - h0 + math.pi) % (2 * math.pi) - math.pi)
                    self.assertLess(math.degrees(delta), 12, f'{accent} hue drift')

    def test_dark_grounds_table_matches_style_css(self):
        styles = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
        self.assertEqual(sorted(brand.DARK_GROUNDS), styles)
        for style, entries in brand.DARK_GROUNDS.items():
            css = (KIT / 'styles' / style / 'style.css').read_text(encoding='utf-8')
            block = re.search(r'#stage\s*\{([^}]*)\}', css, re.S).group(1)
            tokens = dict((k, v.strip()) for k, v in
                          re.findall(r'(--[\w-]+)\s*:\s*([^;]+);', block))
            for name, hex_value in entries:
                if name.startswith('--'):
                    self.assertIn(name, tokens, f'{style} missing {name}')
                    self.assertEqual(tokens[name].upper(), hex_value.upper(),
                                     f'{style} {name} moved; update DARK_GROUNDS')
                else:
                    self.assertIn(hex_value.lower(), css.lower(),
                                  f'{style} {name} not in style.css')
            self.assertIn('var(--brand-lit', css, f'{style} does not read brand-lit')

    def test_each_style_dark_ground_lit_contrast_and_standout(self):
        accents = ('#4B2380', '#F4D35E', '#0A6E5C')
        for style, entries in brand.DARK_GROUNDS.items():
            grounds = [brand._parse_colour(h, 'ground')[0] for _, h in entries]
            for accent in accents:
                result = brand.colours(accent, style=style)
                lit = result[f'--brand-lit-{style}']
                fg = brand._parse_colour(lit, 'lit')[0]
                for ground in grounds:
                    self.assertGreaterEqual(brand._contrast(fg, ground), 4.5,
                                            f'{style} {accent} {lit} on ground')
                    self.assertTrue(brand._stands_out(fg, ground),
                                    f'{style} {accent} {lit} does not stand out')
                base = brand._parse_colour(result['--brand-lit'], 'base')[0]
                changed = any(brand._contrast(base, g) < 4.5
                              or not brand._stands_out(base, g) for g in grounds)
                if changed:
                    text = '\n'.join(result.warnings)
                    self.assertIn('lightened', text, f'{style} {accent}')
                    self.assertIn(style, text, f'{style} {accent}')
                    self.assertIn('stand out', text, f'{style} {accent}')


    def test_light_grounds_table_matches_style_css(self):
        styles = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
        self.assertEqual(sorted(brand.LIGHT_GROUNDS), styles)
        for style, entries in brand.LIGHT_GROUNDS.items():
            css = (KIT / 'styles' / style / 'style.css').read_text(encoding='utf-8')
            block = re.search(r'#stage\s*\{([^}]*)\}', css, re.S).group(1)
            tokens = dict((k, v.strip()) for k, v in
                          re.findall(r'(--[\w-]+)\s*:\s*([^;]+);', block))
            for name, hex_value in entries:
                self.assertIn(name, tokens, f'{style} missing {name}')
                def expand(v):
                    v = v.upper()
                    return '#' + ''.join(c * 2 for c in v[1:]) if len(v) == 4 else v
                self.assertEqual(expand(tokens[name]), expand(hex_value),
                                 f'{style} {name} moved; update LIGHT_GROUNDS')

    def test_audit_colours_pass_every_derived_variable(self):
        colours = ('#F2EFE6', '#17181C', '#FFD21F', '#D93025', '#808080',
                   '#1F5FBF', '#8B3DFF', '#7B3F8C')
        for accent in colours:
            result = brand.colours(accent, style='stage')
            brand_rgb = rgb_of(result['--brand'])
            on_rgb = rgb_of(result['--brand-on'])
            hi_rgb = rgb_of(result['--brand-hi'])
            on_hi = rgb_of(result['--brand-on-hi'])
            self.assertGreaterEqual(brand._contrast(on_rgb, brand_rgb), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(hi_rgb, brand_rgb), 3.0, accent)
            self.assertGreaterEqual(brand._contrast(on_hi, hi_rgb), 4.5, accent)
            soft = rgb_of(result['--brand-soft-editorial'])
            soft_ink = rgb_of(result['--brand-soft-ink'])
            self.assertGreaterEqual(brand._contrast(soft, brand.EDITORIAL_INK), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(soft_ink, soft), 4.5, accent)
            for style, entries in brand.LIGHT_GROUNDS.items():
                ink = rgb_of(result[f'--brand-ink-{style}'])
                for _, hex_value in entries:
                    ground = brand._parse_colour(hex_value, 'ground')[0]
                    self.assertGreaterEqual(brand._contrast(ink, ground), 4.5,
                                            f'{accent} ink on {style}')
            for style, entries in brand.DARK_GROUNDS.items():
                lit = rgb_of(result[f'--brand-lit-{style}'])
                for _, hex_value in entries:
                    ground = brand._parse_colour(hex_value, 'ground')[0]
                    self.assertGreaterEqual(brand._contrast(lit, ground), 4.5,
                                            f'{accent} lit on {style}')
            for style, panel in brand.PANEL_GROUNDS.items():
                btn = rgb_of(result[f'--brand-btn-{style}'])
                btn_ink = rgb_of(result[f'--brand-btn-ink-{style}'])
                ground = brand_rgb if panel is None else brand._parse_colour(panel, 'p')[0]
                self.assertGreaterEqual(brand._contrast(btn, ground), 3.0,
                                        f'{accent} button on {style}')
                self.assertGreaterEqual(brand._contrast(btn_ink, btn), 4.5,
                                        f'{accent} button ink on {style}')

    def test_dark_ground_warning_for_editorial_green(self):
        result = brand.colours('#0A6E5C', style='editorial')
        text = '\n'.join(result.warnings)
        self.assertIn("editorial's green field", text)
        self.assertIn('#0E4F3C', text)
        self.assertIn('lightened', text)
        self.assertIn(result['--brand-lit-editorial'], text)

    def test_pale_yellow_stays_yellow(self):
        result = brand.colours('#F4D35E')
        self.assertEqual(result['--brand-lit'], '#F4D35E')
        light, a, b = brand._rgb_to_oklab(rgb_of(result['--brand-ink']))
        self.assertGreater(b, .07, 'yellow ink lost its yellow direction')
        self.assertLess(abs(a), .05, 'yellow ink drifted off hue')
        self.assertEqual(result['--brand-on'], '#101216')

    def test_accent_text_overrides_ink_and_warns_when_pale(self):
        result = brand.colours('#0A6E5C', '#052E26', style='stage')
        self.assertEqual(result['--brand-ink'], '#052E26')
        self.assertFalse(result.warnings)
        weak = brand.colours('#0A6E5C', '#DCEFE9', style='stage')
        self.assertEqual(weak['--brand-ink'], '#DCEFE9')
        self.assertTrue(any('accent_text' in w and 'contrast' in w for w in weak.warnings))

    def test_near_style_ground_warning(self):
        result = brand.colours('#F4D35E')
        self.assertTrue(any('workshop' in w and 'background' in w for w in result.warnings))
        result = brand.colours('#FFC933')
        self.assertTrue(any('workshop' in w for w in result.warnings))
        result = brand.colours('#4B2380')
        self.assertFalse(any('background' in w for w in result.warnings))

    def test_empty_and_bad_colours(self):
        self.assertEqual(brand.colours(None), {})
        self.assertEqual(brand.colours(''), {})
        for bad in ('banana', '#12', '#12345', 'red', 12, []):
            with self.assertRaises(KitError) as caught:
                brand.colours(bad)
            self.assertIn('not a colour', str(caught.exception))
            self.assertIn(repr(bad), str(caught.exception))
        with self.assertRaises(KitError):
            brand.colours('#0A6E5C', 'not-a-colour')


class BrandResolveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.deck = self.root / 'talk'
        (self.deck / 'images').mkdir(parents=True)
        (self.deck / 'images' / 'logo.svg').write_text(SVG, encoding='utf-8')
        (self.deck / 'images' / 'logo-light.svg').write_text(SVG, encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_brand_leaves_deck_alone(self):
        deck = {'title': 'Plain', 'sections': []}
        result = brand.resolve(deck, self.deck)
        self.assertEqual(result, deck)
        self.assertNotIn('brand', result)
        result = brand.resolve({'title': 'Plain', 'accent': '', 'sections': []}, self.deck)
        self.assertNotIn('brand', result)

    def test_inline_brand_is_complete(self):
        original = {'accent': '#abc', 'logo': 'images/logo.svg',
                    'logo_alt': 'Acme', 'footer': 'Acme 2026',
                    'logo_dark': 'images/logo-light.svg',
                    'logo_everywhere': True}
        deck = {'brand': dict(original)}
        result = brand.resolve(deck, self.deck)
        self.assertEqual(result['brand'], {
            'accent': '#AABBCC', 'accent_text': '', 'logo': 'images/logo.svg',
            'logo_dark': 'images/logo-light.svg', 'logo_alt': 'Acme',
            'footer': 'Acme 2026', 'logo_everywhere': True,
        })
        self.assertEqual(result.warnings, [])
        self.assertEqual(deck['brand'], original, 'input deck must not be changed')
        self.assertIsNot(result, deck)

    def test_top_level_accent_and_accent_text(self):
        result = brand.resolve({'accent': '#0A6E5C', 'accent_text': '#052E26'},
                               self.deck)
        self.assertEqual(result['brand']['accent'], '#0A6E5C')
        self.assertEqual(result['brand']['accent_text'], '#052E26')
        self.assertEqual(result['brand']['logo'], '')
        self.assertEqual(result['brand']['footer'], '')
        self.assertFalse(result['brand']['logo_everywhere'])

    def test_inline_brand_overrides_top_level_accent(self):
        deck = {'accent': '#D23B22', 'brand': {'accent': '#0A6E5C'}}
        result = brand.resolve(deck, self.deck)
        self.assertEqual(result['brand']['accent'], '#0A6E5C')

    def test_brand_file_paths_are_relative_to_brand_file(self):
        shared = self.deck / 'shared'
        shared.mkdir()
        (shared / 'brand.json').write_text(json.dumps({
            'accent': '#0A6E5C', 'logo': '../images/logo.svg',
            'logo_dark': '../images/logo-light.svg', 'logo_alt': 'Acme',
            'footer': 'Acme · 2026', 'logo_everywhere': True,
        }), encoding='utf-8')
        deck = {'title': 'Talk', 'brand': 'shared/brand.json', 'sections': []}
        result = brand.resolve(deck, self.deck)
        self.assertEqual(result['brand']['logo'], 'images/logo.svg')
        self.assertEqual(result['brand']['logo_dark'], 'images/logo-light.svg')
        self.assertEqual(result['brand']['accent'], '#0A6E5C')
        self.assertEqual(result.warnings, [])

    def test_shared_brand_file_outside_deck_inlines_outside_logo(self):
        shared = self.root / 'shared'
        (shared / 'images').mkdir(parents=True)
        (shared / 'images' / 'logo.svg').write_text(SVG, encoding='utf-8')
        (shared / 'brand.json').write_text(json.dumps({
            'accent': '#0A6E5C', 'logo': 'images/logo.svg', 'logo_alt': 'Acme',
        }), encoding='utf-8')
        result = brand.resolve({'brand': '../shared/brand.json'}, self.deck)
        logo = result['brand']['logo']
        self.assertTrue(logo.startswith('data:image/svg+xml;base64,'))
        decoded = base64.b64decode(logo.split(',', 1)[1]).decode('utf-8')
        self.assertEqual(decoded, SVG)
        self.assertEqual(result['brand']['logo_dark'], '')

    def test_missing_brand_file_is_a_kit_error(self):
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': '/tmp/brand.json'}, self.deck)
        self.assertIn('relative', str(caught.exception).lower())
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': 'missing.json'}, self.deck)
        text = str(caught.exception).lower()
        self.assertIn('brand file', text)
        self.assertIn('not found', text)
        (self.deck / 'bad.json').write_text('{"accent": ,}', encoding='utf-8')
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': 'bad.json'}, self.deck)
        self.assertIn('line', str(caught.exception).lower())
        self.assertIn('column', str(caught.exception).lower())
        (self.deck / 'list.json').write_text('[]', encoding='utf-8')
        with self.assertRaises(KitError):
            brand.resolve({'brand': 'list.json'}, self.deck)

    def test_wrong_colours_are_kit_errors(self):
        for field, value in (('accent', 'purple'), ('accent', '#12345'),
                             ('accent_text', 'red'), ('accent', 7)):
            with self.assertRaises(KitError) as caught:
                brand.resolve({'brand': {field: value}}, self.deck)
            message = str(caught.exception)
            self.assertIn('not a colour', message)
            self.assertIn(repr(value), message)
        with self.assertRaises(KitError):
            brand.resolve({'accent': 'banana'}, self.deck)
        (self.deck / 'bad-colour.json').write_text('{"accent": "green"}', encoding='utf-8')
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': 'bad-colour.json'}, self.deck)
        self.assertIn('not a colour', str(caught.exception))

    def test_logo_errors_and_types(self):
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': {'logo': 'images/gone.svg'}}, self.deck)
        self.assertIn('logo not found', str(caught.exception).lower())
        (self.deck / 'images' / 'bad.gif').write_bytes(b'GIF89a')
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': {'logo': 'images/bad.gif'}}, self.deck)
        self.assertIn('not png, jpg, webp or svg', str(caught.exception).lower())
        with self.assertRaises(KitError):
            brand.resolve({'brand': {'logo': '/etc/passwd'}}, self.deck)
        for name in ('logo.png', 'logo.jpg', 'logo.jpeg', 'logo.webp', 'logo.svg'):
            (self.deck / 'images' / name).write_bytes(b'x')
            result = brand.resolve({'brand': {'logo': f'images/{name}'}}, self.deck)
            self.assertEqual(result['brand']['logo'], f'images/{name}')

    def test_warnings_for_alt_and_long_footer(self):
        result = brand.resolve({
            'brand': {'logo': 'images/logo.svg', 'footer': 'A very long footer ' * 6}
        }, self.deck)
        text = '\n'.join(result.warnings)
        self.assertIn('logo_alt', text)
        self.assertIn('footer', text)

    def test_footer_limits_promises_fit(self):
        exact = 'A' * 70
        result = brand.resolve({'brand': {'footer': exact}}, self.deck)
        self.assertEqual(result['brand']['footer'], exact)
        self.assertFalse(any('footer' in w for w in result.warnings))
        longer = 'B' * 71
        result = brand.resolve({'brand': {'footer': longer}}, self.deck)
        self.assertTrue(any('footer' in w for w in result.warnings))
        two = 'C' * 140
        result = brand.resolve({'brand': {'footer': two}}, self.deck)
        self.assertEqual(result['brand']['footer'], two)
        too_long = 'D' * 141
        with self.assertRaises(KitError) as caught:
            brand.resolve({'brand': {'footer': too_long}}, self.deck)
        message = str(caught.exception)
        self.assertIn('footer', message.lower())
        self.assertIn('140', message)

    def test_logo_everywhere_must_be_boolean(self):
        with self.assertRaises(KitError):
            brand.resolve({'brand': {'logo_everywhere': 'yes'}}, self.deck)



class OwnTextColourTests(unittest.TestCase):
    def test_accent_text_of_the_person_wins_in_every_style(self):
        found = brand.colours('#0A6E5C', '#07493D')
        inks = {name: value for name, value in found.items() if name.startswith('--brand-ink-')}
        self.assertTrue(inks)
        self.assertEqual(set(inks.values()), {'#07493D'}, inks)
        pale = brand.colours('#0A6E5C', '#9FD8CB')
        self.assertNotIn('#9FD8CB', [value for name, value in pale.items()
                                     if name.startswith('--brand-ink-')])


if __name__ == '__main__':
    unittest.main()
