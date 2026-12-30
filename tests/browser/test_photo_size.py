"""Tests for photo size warnings in rehearsal and chart number reading in measure.py."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(SCRIPTS))
import helpers  # noqa: E402
from kit import measure  # noqa: E402

HAS_BROWSER = (importlib.util.find_spec('playwright') is not None
               and importlib.util.find_spec('PIL') is not None)
SLIDE_TYPES = ('cover', 'statement', 'picture', 'quote', 'callouts', 'thanks')
SIZES = ('300', '800', '2400')
ASPECTS = ('wide', 'tall')
FITS = ('cover', 'contain')
DIMS = {
    ('300', 'wide'): (300, 200), ('300', 'tall'): (200, 300),
    ('800', 'wide'): (800, 533), ('800', 'tall'): (533, 800),
    ('2400', 'wide'): (2400, 1600), ('2400', 'tall'): (1600, 2400),
}


def noisy_jpeg(width, height, quality=75):
    from PIL import Image
    r = Image.effect_noise((width, height), 80)
    g = Image.effect_noise((width, height), 80)
    b = Image.effect_noise((width, height), 80)
    image = Image.merge('RGB', (r, g, b))
    from io import BytesIO
    out = BytesIO()
    image.save(out, format='JPEG', quality=quality)
    return out.getvalue()


def flat_png():
    from PIL import Image
    from io import BytesIO
    image = Image.new('RGB', (100, 60), '#f4f2ec')
    for x in range(10, 90):
        for y in range(10, 50):
            image.putpixel((x, y), (40, 100, 160) if x < 50 else (200, 140, 40))
    out = BytesIO()
    image.save(out, format='PNG')
    return out.getvalue()


def photo_slide(slide_id, slide_type, image, fit):
    slide = {'id': slide_id, 'type': slide_type, 'image': image,
             'image_alt': 'A test photo for the size check', 'image_fit': fit,
             'notes': 'A note for the photo test slide.'}
    if slide_type == 'statement':
        slide['text'] = 'A short line.'
    elif slide_type == 'picture':
        slide['title'] = 'A test picture'
        slide['say'] = 'A test picture.'
    elif slide_type == 'quote':
        slide['text'] = 'A short quotation.'
        slide['who'] = 'Test Speaker'
    elif slide_type == 'callouts':
        slide['title'] = 'A test picture'
        slide['items'] = [{'x': 50, 'y': 50, 'text': 'One point'}]
    elif slide_type == 'thanks':
        slide['title'] = 'Thank you'
        slide['text'] = 'Questions.'
    return slide


def load_measure(page):
    js = (SCRIPTS / 'kit' / 'measure.js').read_text(encoding='utf-8')
    page.evaluate('(js) => { window.__measure = (new Function("return (" + js + ")"))(); }', js)


def photo_findings(m, model):
    found = []

    def add(level, where, text, box=None, action=None):
        found.append({'level': level, 'slide': where, 'problem': text,
                      'action': action, 'box': box})

    measure.analyse(m, None, None, model, {}, add)
    return [f for f in found if 'but is shown at' in f['problem']]


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class PhotoSizeTests(unittest.TestCase):
    def test_all_sizes_aspects_fits_and_photo_slide_types(self):
        files = {}
        for (size, aspect), (w, h) in DIMS.items():
            files[f'images/{size}-{aspect}.jpg'] = noisy_jpeg(w, h)
        slides = []
        rows = []
        for slide_type in SLIDE_TYPES:
            for size in SIZES:
                for aspect in ASPECTS:
                    for fit in FITS:
                        sid = f'{slide_type}-{size}-{aspect}-{fit}'
                        model = photo_slide(sid, slide_type,
                                            f'images/{size}-{aspect}.jpg', fit)
                        slides.append(model)
                        rows.append((model, size))
        deck = {'title': 'Photo sizes', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': slides}]}
        with helpers.built(deck, files=files, style='bureau') as html, \
                helpers.opened(html) as opened:
            page = opened.page
            load_measure(page)
            flagged_types = set()
            for i, (model, size) in enumerate(rows):
                page.evaluate("""async (i) => {
                  KIT.show(i, {full: true});
                  const im = KIT.els[i].querySelector('img');
                  if (im && !im.complete) await new Promise(r =>
                    im.addEventListener('load', r, {once: true}));
                  await new Promise(r => requestAnimationFrame(() =>
                    requestAnimationFrame(r)));
                }""", i)
                m = page.evaluate('(i) => window.__measure.slide(i)', i)
                img = [x for x in m['misc']['imgs']
                       if x.get('ok') and x.get('file') == model['image']]
                self.assertEqual(len(img), 1, f'{model["id"]}: {m["misc"]["imgs"]}')
                info = img[0]
                nw, nh = info['nw'], info['nh']
                box = info['box']
                if info.get('fit') == 'contain':
                    scale = min(box['w'] / nw, box['h'] / nh)
                else:
                    scale = max(box['w'] / nw, box['h'] / nh)
                expected = scale > 2.5 + 1e-6
                hits = [f for f in photo_findings(m, model)
                        if f['level'] == 'should']
                if expected:
                    self.assertEqual(len(hits), 1,
                                     f'{model["id"]}: expected one photo finding, got {hits}')
                    hit = hits[0]
                    self.assertEqual(hit['slide'], model['id'])
                    self.assertIn(model['image'], hit['problem'])
                    self.assertIn(f'{nw} x {nh} pixels', hit['problem'])
                    self.assertIn('shown at', hit['problem'])
                    self.assertIn('pixels', hit['action'] or '')
                    self.assertIn('larger photo', hit['action'] or '')
                    if model['id'].endswith('-300-wide-cover') or \
                            model['id'].endswith('-300-tall-cover'):
                        flagged_types.add(model['type'])
                else:
                    self.assertEqual(hits, [], f'{model["id"]}: unexpected {hits}')
                if size == '2400':
                    self.assertEqual(hits, [], f'{model["id"]} is not too small')
            self.assertEqual(flagged_types, set(SLIDE_TYPES))

    def test_no_false_alarm_for_contain_shown_small(self):
        # A tall 300 px picture in the wide picture box is shown small by contain.
        model = photo_slide('small', 'picture', 'images/tall-300.jpg', 'contain')
        m = {
            'id': 'small',
            'locale': 'en-US',
            'misc': {'imgs': [{
                'ok': True, 'file': 'images/tall-300.jpg', 'nw': 200, 'nh': 300,
                'fit': 'contain', 'box': {'x': 100, 'y': 260, 'w': 1724, 'h': 562},
                'svg': False, 'logo': False, 'pixelated': False, 'flat': False,
                'alt': 'A tall photo', 'src': 'data:image/jpeg;base64,AAAA',
            }]},
        }
        self.assertEqual(photo_findings(m, model), [])

    def test_skips_logos_svg_pixelated_and_flat_drawings(self):
        files = {
            'images/photo-300.jpg': noisy_jpeg(300, 200),
            'images/logo.jpg': noisy_jpeg(60, 40),
            'images/pixel.jpg': noisy_jpeg(60, 40),
            'images/vector.svg': (
                '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
                'viewBox="0 0 10 10"><rect width="10" height="10" fill="#336699"/></svg>'),
            'images/flat.png': flat_png(),
        }
        slides = [photo_slide(f'p-{t}', t, 'images/photo-300.jpg', 'cover')
                  for t in SLIDE_TYPES]
        files['images/tall-300.jpg'] = noisy_jpeg(200, 300)
        slides += [
            {'id': 'contain-small', 'type': 'custom',
             'html': '<div class="strip"><img src="images/tall-300.jpg" '
                     'alt="A tall photo" style="position:absolute;left:100px;'
                     'top:300px;width:1600px;height:300px;object-fit:contain;'
                     'display:block"></div>',
             'notes': 'A tall photo in a wide contain frame.'},
            photo_slide('flat-drawing', 'picture', 'images/flat.png', 'cover'),
            photo_slide('svg-picture', 'picture', 'images/vector.svg', 'cover'),
            {'id': 'pixelated-part', 'type': 'custom',
             'html': '<div style="position:absolute;inset:0"><img src="images/pixel.jpg" '
                     'alt="Pixel art" style="image-rendering:pixelated;width:1200px;'
                     'height:800px;display:block"></div>',
             'notes': 'A deliberately pixelated custom part.'},
        ]
        deck = {'title': 'Photo exceptions', 'style': 'bureau', 'lang': 'en',
                'brand': {'logo': 'images/logo.jpg', 'logo_alt': 'Test logo'},
                'sections': [{'title': 'One', 'slides': slides}],
                'backup': []}
        with tempfile.TemporaryDirectory(prefix='slides-kit-photo-') as tmp:
            folder = Path(tmp) / 'deck'
            folder.mkdir()
            (folder / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
            (folder / 'custom.css').write_text('.t-custom .cus{inset:0}', encoding='utf-8')
            for name, content in files.items():
                p = folder / name
                p.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    p.write_bytes(content)
                else:
                    p.write_text(content, encoding='utf-8')
            code, findings = helpers.play(folder, style='bureau', timeout=300)
        photo = [f for f in findings if 'but is shown at' in f['problem']]
        flagged = {f['slide'] for f in photo}
        self.assertEqual(flagged, {f'p-{t}' for t in SLIDE_TYPES},
                         f'wrong photo findings:\n' +
                         '\n'.join(f"  [{f['level']} {f['slide']}] {f['problem']}"
                                   for f in findings))
        self.assertTrue(all(f['level'] == 'should' for f in photo), photo)
        for f in photo:
            self.assertIn('images/photo-300.jpg', f['problem'])
        self.assertNotIn('images/logo.jpg', json.dumps(findings))
        self.assertNotIn('images/vector.svg', json.dumps(findings))
        self.assertNotIn('images/flat.png', json.dumps(findings))
        self.assertNotIn('images/pixel.jpg', json.dumps(findings))
        # The new small-strip check deliberately flags the tall photo in a wide contain
        # box; that is the fault this fixture now guards, not a false alarm. Resolution
        # warnings still skip logos, SVG, pixelated art and flat drawings (checked above).
        extra = [f for f in findings if f['level'] == 'must'
                 and f['slide'] == 'contain-small' and 'small strip' in f['problem']]
        self.assertTrue(extra, f'no small strip finding: {findings}')
        other = [f for f in findings if f['level'] == 'must' and f not in extra]
        self.assertFalse(other, f'musts: {other}')
        self.assertEqual(code, 1)


class ChartNumberTests(unittest.TestCase):
    def test_rounding_matches_shared_reader(self):
        cases = [
            ('1,234.6', 1234.56, 'en-US', True),
            ('1.234,6', 1234.56, 'de-DE', True),
            ('1 234,6', 1234.56, 'fr-FR', True),
            ('1\u202f234,6', 1234.56, 'fr-FR', True),
            ('١٬٢٣٤٫٦', 1234.56, 'ar-EG', True),
            ('1,234.57', 1234.565, 'en-US', True),
            ('1,234.9', 1234.56, 'en-US', False),
            ('-1.234,6', -1234.56, 'de-DE', True),
            ('-1.234,9', -1234.56, 'de-DE', False),
            ('27%', 27, 'en-US', True),
            ('27%', 26, 'en-US', False),
            ('0.00003', 0.00003, 'en-US', True),
            ('0,00003', 0.00003, 'fr-FR', True),
            ('0,00006', 0.00003, 'fr-FR', False),
            ('1,200,000', 1200000, 'en-US', True),
            ('1,300,000', 1200000, 'en-US', False),
            ('1.200.000', 1200000, 'de-DE', True),
            ('١٬٢٠٠٬٠٠٠', 1200000, 'ar-EG', True),
        ]
        for text, expected, locale, want in cases:
            from kit import numbers
            info = numbers.parse_number_info(text, locale)
            self.assertIsNotNone(info, text)
            got = measure._matches_value(info[0], text, expected, locale)
            self.assertEqual(got, want, f'{locale} {text!r} expected {expected}')
        # Compact labels: measure.js reports the scaled number; rounding is in scale units.
        self.assertTrue(measure._matches_value(1200000, '1.2M', 1234567, 'en-US'))
        self.assertFalse(measure._matches_value(1300000, '1.3M', 1200000, 'en-US'))
        self.assertTrue(measure._matches_value(1200000, '1,2 Mio.', 1200000, 'de-DE'))
        self.assertTrue(measure._matches_value(1200000, '1,2 M', 1234567, 'fr-FR'))
        self.assertTrue(measure._matches_value(1200000, '١٫٢ مليون', 1234567, 'ar-EG'))
        self.assertFalse(measure._matches_value(1300000, '١٫٣ مليون', 1200000, 'ar-EG'))

    def test_fact_values_use_shared_reader_and_locale(self):
        facts = {
            'big_de': {'value': '1.284.500', 'show': '1.284.500', 'source': 'x',
                       'status': 'checked'},
            'big_ar': {'value': '٩٬٥٠٠', 'show': '٩٬٥٠٠', 'source': 'x',
                       'status': 'checked'},
            'num': {'value': 9000, 'show': '€9,000', 'source': 'x',
                    'status': 'checked'},
        }
        self.assertEqual(measure.resolve_number('{{big_de}}', facts, 'de-DE'), 1284500.0)
        self.assertEqual(measure.resolve_number('{{big_ar}}', facts, 'ar-EG'), 9500.0)
        self.assertEqual(measure.resolve_number('{{num}}', facts, 'en-US'), 9000.0)
        self.assertEqual(measure.resolve_number('1.284.500', facts, 'de-DE'), 1284500.0)
        self.assertIsNone(measure.resolve_number('{{missing}}', facts, 'en-US'))

    @unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
    def test_chart_labels_in_locales_are_read_without_false_alarms(self):
        slides = [
            {'id': 'cover', 'type': 'cover', 'notes': 'Welcome to the chart test.'},
            {'id': 'decimals', 'type': 'chart', 'title': 'Decimals', 'caption': 'Values',
             'decimals': 1, 'unit': ' kg',
             'data': [{'label': 'One', 'value': 1234.56},
                      {'label': 'Two', 'value': 9876.54}],
             'notes': 'A chart note.', 'source': 'Test source'},
            {'id': 'negative', 'type': 'chart', 'title': 'Negative', 'caption': 'Values',
             'decimals': 1, 'unit': '%',
             'data': [{'label': 'One', 'value': -1234.56},
                      {'label': 'Two', 'value': 27}],
             'notes': 'A chart note.', 'source': 'Test source'},
            {'id': 'small', 'type': 'chart', 'title': 'Small', 'caption': 'Values',
             'decimals': 5, 'unit': '',
             'data': [{'label': 'One', 'value': 0.00003},
                      {'label': 'Two', 'value': 0.00006}],
             'notes': 'A chart note.', 'source': 'Test source'},
            {'id': 'large', 'type': 'chart', 'title': 'Large', 'caption': 'Values',
             'decimals': 0, 'unit': '',
             'data': [{'label': 'One', 'value': 123456789012},
                      {'label': 'Two', 'value': 234567890123}],
             'notes': 'A chart note.', 'source': 'Test source'},
        ]
        deck = {'title': 'Chart locales', 'style': 'bureau', 'lang': 'en',
                'locale': 'en-US', 'sections': [{'title': 'One', 'slides': slides}]}
        with helpers.built(deck, style='bureau') as html:
            source = html.read_text(encoding='utf-8')
            self.assertIn('"locale":"en-US"', source)
            for locale in ('en-US', 'de-DE', 'fr-FR', 'ar-EG'):
                copy = html.with_name(f'talk-{locale}.html')
                copy.write_text(source.replace('"locale":"en-US"', f'"locale":"{locale}"'),
                                encoding='utf-8')
                with helpers.opened(copy) as opened:
                    page = opened.page
                    load_measure(page)
                    for i, slide in enumerate(slides[1:], 1):
                        page.evaluate(
                            'async (i) => { KIT.show(i, {full: true});'
                            ' await new Promise(r => setTimeout(r, 250)); }', i)
                        m = page.evaluate('(i) => window.__measure.slide(i)', i)
                        self.assertEqual(m.get('locale'), locale)
                        texts = [t for t in m['chart']['texts']
                                 if 'la' in (t.get('cls') or '').split()]
                        self.assertEqual(len(texts), 2, f'{locale} {slide["id"]}: {texts}')
                        self.assertTrue(all(t.get('num') is not None for t in texts),
                                        f'{locale} {slide["id"]}: {texts}')
                        found = []

                        def add(level, where, text, box=None, action=None):
                            found.append((level, text))

                        measure.analyse(m, None, None, slide, {}, add)
                        bad = [x for x in found if 'but its value is' in x[1]]
                        self.assertEqual(bad, [], f'{locale} {slide["id"]}: {bad}')


if __name__ == '__main__':
    unittest.main()
