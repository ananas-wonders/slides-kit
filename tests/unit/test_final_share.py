"""Final-round unit tests for share: rounding, formulas, fallback copy and one photo."""
import base64
import contextlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from kit import reader  # noqa: E402

PNG = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA'
       'hKmMIQAAAABJRU5ErkJggg==')
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<rect width="20" height="20" fill="#123456"/></svg>')


def write_folder(folder, deck, facts=None, files=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts or {}, ensure_ascii=False),
                                       encoding='utf-8')
    for name, content in (files or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')


@contextlib.contextmanager
def shared(folder, **opts):
    with mock.patch.object(reader, 'font_css', return_value=''):
        out, report = reader.share(folder, **opts)
    yield out.read_text(encoding='utf-8'), report


def fallback_of(text):
    return text.split('<noscript id="read-fallback"')[1].split('</noscript>')[0]


class NumberRuleTests(unittest.TestCase):
    def test_half_away_from_zero_like_the_engine(self):
        cases = [
            (18.15, 1, '18.2'), (18.25, 1, '18.3'), (2.675, 2, '2.68'),
            (1.005, 2, '1.01'), (-2.675, 2, '-2.68'), (0.25, 1, '0.3'),
            (-0.25, 1, '-0.3'), (2.5, 0, '3'), (-2.5, 0, '-3'),
            (219.78021978021978, 1, '219.8'), (0.00042, 5, '0.00042'),
        ]
        for value, decimals, want in cases:
            with self.subTest(value=value, decimals=decimals):
                self.assertEqual(reader._format_number(value, decimals), want)

    def test_locale_digits_grouping_and_percent(self):
        self.assertEqual(reader._format_number(128904375, 0, locale='en-US'), '128,904,375')
        self.assertEqual(reader._format_number(128904375, 0, locale='de-DE'), '128.904.375')
        self.assertEqual(reader._format_number(128904375, 0, locale='ar-EG'), '١٢٨٬٩٠٤٬٣٧٥')
        self.assertEqual(reader._format_number(18.3, 1, locale='de-DE'), '18,3')
        self.assertEqual(reader._format_number(18.3, 1, locale='ar-EG'), '١٨٫٣')
        self.assertEqual(reader._format_number(18.3, 1, unit='%', locale='en-US'), '18.3%')
        self.assertEqual(reader._format_number(18.3, 1, unit='%', locale='ar-EG'), '١٨٫٣٪')
        self.assertEqual(reader._format_number(-2.675, 2, locale='de-DE'), '-2,68')

    def test_negative_zero_and_units(self):
        self.assertEqual(reader._format_number(-0.0, 0), '-0')
        self.assertEqual(reader._format_number(12, 0, unit='min'), '12 min')
        self.assertEqual(reader._format_number(12, 0, unit='°C'), '12°C')

    def test_digit_extension_in_locale(self):
        latin = 'ar-EG-u-nu-latn'
        arabic = 'ar-EG-u-nu-arab'
        self.assertEqual(reader._format_number(12345.6, 1, locale=latin), '12,345.6')
        self.assertEqual(reader._format_number(12345.6, 1, locale='ar-EG'), '١٢٬٣٤٥٫٦')
        self.assertEqual(reader._format_number(12345.6, 1, locale=arabic), '١٢٬٣٤٥٫٦')
        self.assertEqual(reader._format_number(12345.6, 1, locale='en-US-u-nu-arab'),
                         '١٢٬٣٤٥٫٦')
        self.assertEqual(reader._format_number(75, 0, unit='%', locale=latin), '75%')
        self.assertEqual(reader._format_number(75, 0, unit='%', locale='ar-EG'), '٧٥٪')
        self.assertEqual(reader._locale_for({'lang': 'ar', 'digits': 'latin'}),
                         'ar-EG-u-nu-latn')
        self.assertEqual(reader._locale_for({'lang': 'ar', 'locale': 'ar-EG',
                                             'digits': 'latin'}),
                         'ar-EG-u-nu-latn')



    def test_plain_copy_groups_plain_numbers_and_keeps_code_raw(self):
        def deck(lang, locale):
            return {
                'title': 'Numbers', 'style': 'bureau', 'lang': lang, 'locale': locale,
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'},
                    {'id': 'words', 'type': 'statement',
                     'text': 'We had {{plain}} visitors and {{small}} guests.'},
                    {'id': 'shown', 'type': 'statement', 'text': 'Shown as {{shown}}.'},
                    {'id': 'num', 'type': 'number', 'title': 'Count', 'number': 182000,
                     'unit': ''},
                    {'id': 'code', 'type': 'code', 'title': 'Code',
                     'code': 'limit = "{{plain}}"\nprint(limit)'},
                ]}],
            }
        facts = {'plain': {'value': 182000}, 'small': {'value': 9999},
                 'shown': {'value': 182000, 'show': '182k'}}
        want = {'en-US': ('182,000', '9999', '182k'),
                'de-DE': ('182.000', '9999', '182k'),
                'ar-EG': ('١٨٢٬٠٠٠', '9999', '182k')}
        for locale, (grouped, small, shown) in want.items():
            with self.subTest(locale=locale):
                with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
                    folder = Path(d) / 'numbers'
                    lang = locale.split('-')[0]
                    write_folder(folder, deck(lang, locale), facts)
                    with shared(folder) as (text, _report):
                        fb = fallback_of(text)
                        self.assertIn(f'We had {grouped} visitors and {small} guests.', fb)
                        self.assertIn(f'Shown as {shown}.', fb)
                        self.assertIn(f'<strong>{grouped}</strong>', fb)
                        self.assertIn('limit = &quot;182000&quot;', fb)
                        self.assertNotIn(f'limit = &quot;{grouped}&quot;', fb)

    def test_arabic_deck_with_latin_digits_plain_copy(self):
        def deck(extra=None):
            out = {'title': 'تجربة', 'lang': 'ar', 'dir': 'rtl', 'style': 'bureau',
                   'sections': [{'title': 'الأول', 'slides': [
                       {'id': 'cover', 'type': 'cover'},
                       {'id': 'words', 'type': 'statement',
                        'text': 'العدد {{v}} في التجربة.'},
                       {'id': 'vote', 'type': 'vote', 'title': 'اختر',
                        'options': ['أ', 'ب'], 'example': [3, 1],
                        'verdict': 'النتيجة'},
                   ]}]}
            out.update(extra or {})
            return out
        facts = {'v': {'value': 12345.6}}
        for extra, want, bad in (
                ({'digits': 'latin'}, '12,345.6', '١٢٬٣٤٥'),
                ({'locale': 'ar-EG', 'digits': 'latin'}, '12,345.6', '١٢٬٣٤٥'),
                ({}, '١٢٬٣٤٥٫٦', '12,345.6')):
            with self.subTest(extra=extra):
                with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
                    folder = Path(d) / 'digits'
                    write_folder(folder, deck(extra), facts)
                    with shared(folder) as (text, _report):
                        fb = fallback_of(text)
                        self.assertIn(want, fb)
                        self.assertNotIn(bad, fb)
                        if 'digits' in extra or extra.get('locale'):
                            self.assertIn('75%', fb)
                        else:
                            self.assertIn('٧٥٪', fb)

class FormulaRuleTests(unittest.TestCase):
    def value(self, expr, x, let=None, facts=None):
        series = {'expr': expr}
        if let:
            series['let'] = let
        return reader._formula_value(series, x, facts or {})

    def test_power_unary_minus_and_precedence(self):
        self.assertEqual(self.value('x^2', 3), 9)
        self.assertEqual(self.value('x**2', 3), 9)
        self.assertEqual(self.value('-x^2', 2), -4)
        self.assertEqual(self.value('(-x)^2', 2), 4)
        self.assertEqual(self.value('2^-1', 0), 0.5)
        self.assertEqual(self.value('[-x]^2', 3), 9)

    def test_answers_ternary_and_comparisons(self):
        self.assertEqual(self.value('x > 0.5 ? x * 2 : x / 2', 0.2), 0.1)
        self.assertEqual(self.value('x > 0.5 ? x * 2 : x / 2', 0.8), 1.6)
        self.assertEqual(self.value('x == 0.5 ? 7 : 0', 0.5), 7)
        self.assertEqual(self.value('x != 0.5 ? 1 : 2', 0.5), 2)
        self.assertEqual(self.value('x <= 0.5 ? 1 : 2', 0.6), 2)
        self.assertEqual(self.value('x >= 0.5 ? 3 : 4', 0.5), 3)
        self.assertEqual(self.value('(x > 1) + (x > 2)', 3), 2)
        self.assertEqual(self.value('((x - 10) ? 1 : 2)', 10), 2)

    def test_gaps_and_division_by_zero(self):
        self.assertIsNone(self.value('1/(x-2)', 2))
        self.assertIsNone(self.value('0/(x-2)', 2))
        self.assertIsNone(self.value('sqrt(x-2)', 1))
        self.assertIsNone(self.value('log(x)', 0))
        self.assertIsNone(self.value('log(x)', -1))
        self.assertEqual(self.value('sqrt(x-2)', 6), 2)
        self.assertIsNone(self.value('exp(x)', 10000))

    def test_functions_and_let_steps(self):
        self.assertEqual(self.value('abs(x-0.5)', 0.2), 0.3)
        self.assertEqual(self.value('pow(x, 2)', 4), 16)
        self.assertEqual(self.value('min(x, 0.5, 0.25)', 2), 0.25)
        self.assertEqual(self.value('max(x, 0.5, 0.75)', 2), 2)
        self.assertEqual(self.value('round(x*3)', 0.5), 2)
        self.assertEqual(self.value('round(x*3)', 1.5), 5)
        self.assertEqual(self.value('floor(x*3)', 0.9), 2)
        self.assertEqual(self.value('ceil(x*3)', 0.1), 1)
        self.assertAlmostEqual(self.value('log(exp(x))', 1.2), 1.2, places=9)
        self.assertEqual(self.value('r*r + 1', 3, let={'r': 'x/2'}), 3.25)
        self.assertEqual(self.value('b-a', 1, let={'a': 'x+1', 'b': 'a*2'}), 2)

    def test_fact_placeholders_in_formulas(self):
        facts = {'rate': {'value': 2.5, 'show': '2.5'}, 'base': {'value': 7}}
        self.assertEqual(self.value('{{rate}}*x + {{base}}', 2, facts=facts), 12)


class ExploreFallbackTests(unittest.TestCase):
    DECK = {
        'title': 'Models', 'style': 'bureau', 'lang': 'en', 'locale': 'en-US',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'steep', 'type': 'explore', 'title': 'Steep', 'caption': 'Load',
             'say': 'At {x}, steep is {a} and linear is {b}.',
             'x': {'label': 'Load', 'min': 0, 'max': 5, 'start': 0.5, 'end': 4.5,
                   'step': 0.1, 'unit': 'kg'},
             'series': [
                 {'name': 'Steep', 'expr': '{{steepTop}}/(x+{{steepOff}})'},
                 {'name': 'Linear', 'expr': '{{rate}}*x + {{base}}', 'unit': 'pts'}]},
            {'id': 'gaps', 'type': 'explore', 'title': 'Gaps', 'caption': 't',
             'say': 'At {x}, root is {a} and inverse is {b}.',
             'x': {'label': 't', 'min': 0, 'max': 6, 'start': 0, 'end': 6, 'step': 0.5},
             'series': [{'name': 'Root', 'expr': 'sqrt(x-2)'},
                        {'name': 'Inverse', 'expr': '1/(x-2)'}]},
        ]}],
    }
    FACTS = {
        'steepTop': {'value': 1000}, 'steepOff': {'value': 0.05},
        'rate': {'value': 2.5}, 'base': {'value': 7},
    }

    def test_fallback_uses_engine_rounding_and_keeps_every_series(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'models'
            write_folder(folder, self.DECK, self.FACTS)
            with shared(folder) as (text, _report):
                fallback = fallback_of(text)
                self.assertIn('At 4.5 kg, steep is 219.8 and linear is 18.3 pts.', fallback)
                self.assertIn('At 6.0, root is 2.0 and inverse is 0.3.', fallback)
                self.assertIn('<th scope="col">Root</th>', fallback)
                self.assertIn('<th scope="col">Inverse</th>', fallback)
                # the square-root series keeps its values, the gaps stay empty
                self.assertIn('<th scope="row">4.5 kg</th><td>219.8</td><td>18.3 pts</td>'
                              '</tr>', fallback)
                self.assertIn('<th scope="row">2.5 kg</th><td>392.2</td>'
                              '<td>13.3 pts</td></tr>', fallback)
                self.assertIn('<th scope="col">Steep</th>', fallback)

    def test_arabic_fallback_numbers_use_arabic_digits(self):
        deck = dict(self.DECK, lang='ar', dir='rtl', locale='ar-EG')
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'models'
            write_folder(folder, deck, self.FACTS)
            with shared(folder) as (text, _report):
                fallback = fallback_of(text)
                self.assertIn('٢١٩٫٨', fallback)
                self.assertIn('١٨٫٣', fallback)
                self.assertIn('٠٫٣', fallback)


class FallbackCopyTests(unittest.TestCase):
    def deck(self, cover_title=None, cover_sub=None):
        cover = {'id': 'cover', 'type': 'cover', 'right': '5 minutes',
                 'notes': 'Cover note secret'}
        if cover_title is not None:
            cover['title'] = cover_title
        if cover_sub is not None:
            cover['subtitle'] = cover_sub
        return {
            'title': 'Pilot review', 'subtitle': 'What changed in one term',
            'event': 'Team day', 'names': ['Ada Test'], 'style': 'bureau',
            'lang': 'en', 'locale': 'en-US',
            'sections': [
                {'title': 'One', 'slides': [
                    cover,
                    {'id': 'point', 'type': 'points', 'title': 'Three points',
                     'items': [{'head': 'First', 'text': 'One'}]},
                ]},
                {'title': 'Two', 'slides': [
                    {'id': 'end', 'type': 'statement', 'text': 'The end'},
                ]},
            ],
        }

    def test_cover_duplicate_title_is_hidden_in_screen_but_kept_for_print(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'review'
            write_folder(folder, self.deck())
            with shared(folder, with_notes=True) as (text, _report):
                fallback = fallback_of(text)
                self.assertIn('id="reader-title"', text)
                cover = fallback.split('id="read-cover"')[1].split('</article>')[0]
                self.assertIn('aria-labelledby="reader-title"', fallback)
                self.assertIn('class="read-dup-title"', cover)
                self.assertIn('class="read-sub read-dup-sub"', cover)
                self.assertIn('Cover note secret', cover)
                self.assertIn('Ada Test', cover)
                self.assertIn('Team day', cover)
                self.assertIn('5 minutes', cover)
                self.assertIn('Cover note secret', text)
                self.assertNotIn('read-dup', fallback.split('id="read-point"')[0]
                                 .split('id="read-cover"')[0])

    def test_custom_cover_title_is_not_hidden(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'review'
            write_folder(folder, self.deck(cover_title='Another opening'))
            with shared(folder) as (text, _report):
                fallback = fallback_of(text)
                cover = fallback.split('id="read-cover"')[1].split('</article>')[0]
                self.assertNotIn('read-dup-title', cover)
                self.assertIn('aria-labelledby="h-cover"', fallback)
                self.assertIn('Another opening', cover)

    def test_automatic_section_has_no_next_word(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'review'
            write_folder(folder, self.deck())
            with shared(folder) as (text, _report):
                fallback = fallback_of(text)
                self.assertNotIn('>Next<', fallback)
                self.assertIn('The end', fallback)


    def test_minimal_duplicate_cover_is_hidden_in_screen_fallback(self):
        deck = {'title': 'Only title', 'subtitle': 'Only subtitle', 'style': 'bureau',
                'lang': 'en', 'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'},
                    {'id': 'p', 'type': 'statement', 'text': 'Words'},
                ]}]}
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'bare'
            write_folder(folder, deck)
            with shared(folder) as (text, _report):
                fallback = fallback_of(text)
                self.assertIn('read-cover-empty', fallback)
                css = (KIT / 'scripts' / 'kit' / 'reader.css').read_text(encoding='utf-8')
                self.assertIn('.read-fallback .read-cover-empty { display: none; }', css)
                self.assertIn('.read-fallback .read-cover-empty { display: block !important; }', css)

    def test_reading_styles_hide_duplicate_text_in_screens_only(self):
        css = (KIT / 'scripts' / 'kit' / 'reader.css').read_text(encoding='utf-8')
        self.assertIn('.read-dup-title', css)
        self.assertIn('.read-dup-sub', css)
        screen_hide = css.split('body.reading #stage .read-article .slide .read-dup-title')
        self.assertGreater(len(screen_hide), 1)
        self.assertIn('@media print', css)


class OnePhotoTests(unittest.TestCase):
    def test_photo_and_brand_logo_are_stored_once(self):
        deck = {
            'title': 'Photo deck', 'subtitle': 'One picture', 'style': 'bureau',
            'lang': 'en', 'locale': 'en-US',
            'brand': {'logo': 'images/logo.svg', 'logo_alt': 'Mark',
                      'footer': 'Team footer', 'logo_everywhere': True},
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'pic', 'type': 'picture', 'title': 'Pic', 'say': 'Look',
                 'image': 'images/photo.png', 'image_alt': 'A dot'},
                {'id': 'points', 'type': 'points', 'title': 'Points',
                 'items': [{'head': 'One', 'text': 'Two'}]},
            ]}],
        }
        png = base64.b64decode(PNG)
        with tempfile.TemporaryDirectory(prefix='slides-kit-final-share-') as d:
            folder = Path(d) / 'photo-deck'
            write_folder(folder, deck, files={'images/photo.png': png,
                                              'images/logo.svg': LOGO})
            with shared(folder) as (text, report):
                photo_uri = 'data:image/png;base64,' + base64.b64encode(png).decode()
                self.assertEqual(text.count(photo_uri), 1)
                logo_uri = text.split('<footer class="reader-brand">')[1].split('</footer>')[0]
                logo_src = re.search(r'src="(data:image/svg\+xml;base64,[^"]+)"', logo_uri)
                self.assertIsNotNone(logo_src)
                self.assertEqual(text.count(logo_src.group(1)), 1)
                data = json.loads(text.split('<script type="application/json" id="share-data">')[1]
                                  .split('</script>')[0])
                slide = data['deck']['sections'][0]['slides'][1]
                self.assertTrue(slide['image'].startswith('@read-img:'))
                self.assertTrue(data['deck']['brand']['logo'].startswith('@read-img:'))
                self.assertNotIn('images/photo.png', text)
                self.assertIn('2 picture or brand file paths', report)
                self.assertIn('2 pictures embedded', report)


if __name__ == '__main__':
    unittest.main()
