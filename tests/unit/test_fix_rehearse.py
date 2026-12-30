"""Unit tests for rehearsal checks that need no browser."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import lint as lint_mod  # noqa: E402
from kit import measure  # noqa: E402


def additions():
    found = []

    def add(level, where, text, box=None, action=None):
        found.append({'level': level, 'slide': where, 'problem': text,
                      'box': box, 'action': action})
    return found, add


def text_item(text, x, y, w, h, **extra):
    item = {
        't': text, 'full': text, 'x': x, 'y': y, 'r': x + w, 'd': y + h,
        'b': '0', 'sz': 40, 'bold': False, 'col': [0, 0, 0, 1], 'op': 1,
        'line': {'x': x, 'y': y, 'w': w, 'h': h}, 'own': [],
    }
    item.update(extra)
    return item


class NoiseTests(unittest.TestCase):
    def test_words_are_not_numbers_but_scales_are(self):
        self.assertIsNone(measure._axis_number('January', 'en-US'))
        self.assertIsNone(measure._axis_number('XL 42', 'en-US'))
        self.assertEqual(measure._axis_number('2,020', 'en-US'), 2020)
        self.assertEqual(measure._axis_number('1.234,5', 'de-DE'), 1234.5)
        self.assertEqual(measure._axis_number('٢٠٢٠', 'ar-EG'), 2020)
        self.assertTrue(measure._matches_value(7_000_000_000, '7 billion',
                                               7_000_000_000, 'en-US'))
        self.assertFalse(measure._matches_value(7_000_000_000, '7 billion',
                                                8_000_000_000, 'en-US'))

    def test_english_kit_words_are_ignored_in_their_translation(self):
        self.assertEqual(measure._english_kit_hit('Question', 'ar'), 'Question')
        self.assertIsNone(measure._english_kit_hit('سؤال', 'ar'))
        self.assertEqual(measure._english_kit_hit('Slide ٤ of ٢٣, عنوان', 'ar'),
                         'Slide ... of ...')
        self.assertIsNone(measure._english_kit_hit('Question', 'en'))

    def test_widget_digit_scripts(self):
        self.assertEqual(measure._digit_scripts('٤٣%'), {'arabic-indic'})
        self.assertEqual(measure._digit_scripts('43%'), {'latin'})
        self.assertEqual(measure._digit_scripts('٤٣ 43'), {'arabic-indic', 'latin'})
        self.assertEqual(measure._digit_scripts('hands'), set())


class ChartTests(unittest.TestCase):
    SVG = {'x': 100, 'y': 100, 'w': 900, 'h': 900, 'scale': 1}

    def chart(self, **extra):
        out = {'svg': self.SVG, 'texts': [], 'bars': [], 'lines': [], 'bad': [],
               'markers': []}
        out.update(extra)
        return out

    def test_target_label_must_agree_with_target_value(self):
        found, add = additions()
        model = {'type': 'chart', 'data': [{'label': 'One', 'value': 70}],
                 'target': {'value': 70, 'label': 'Goal 80'}}
        chart = self.chart(texts=[
            {'text': 'One', 'num': None, 'tip': '', 'cls': '', 'anchor': 'middle',
             'box': {'x': 100, 'y': 800, 'w': 100, 'h': 30}},
            {'text': '70', 'num': 70, 'tip': '', 'cls': 'la', 'anchor': 'middle',
             'box': {'x': 100, 'y': 700, 'w': 40, 'h': 30}},
            {'text': 'Goal 80', 'num': 80, 'tip': '', 'cls': '', 'anchor': 'start',
             'box': {'x': 120, 'y': 400, 'w': 120, 'h': 30}},
        ], bars=[{'cls': 'gy', 'box': {'x': 120, 'y': 500, 'w': 80, 'h': 300}}])
        measure.analyse_chart(model, chart, 's', {}, add, None, 'en-US')
        self.assertTrue(any('Target label "Goal 80" does not match its value 70'
                            in f['problem'] for f in found), found)

    def line_chart(self, xlabels, axis_texts):
        model = {'type': 'chart', 'title': 'Line',
                 'series': [{'name': 'Alpha', 'points': [[2020, 0], [2024, 10]]}],
                 'xlabels': xlabels}
        texts = [
            {'text': 'Alpha', 'num': None, 'tip': '', 'cls': 'la', 'anchor': 'end',
             'box': {'x': 900, 'y': 100, 'w': 80, 'h': 30}},
            {'text': '0', 'num': 0, 'tip': '', 'cls': '', 'anchor': 'end',
             'box': {'x': 50, 'y': 895, 'w': 30, 'h': 10}},
            {'text': '10', 'num': 10, 'tip': '', 'cls': '', 'anchor': 'end',
             'box': {'x': 40, 'y': 95, 'w': 40, 'h': 10}},
        ] + axis_texts
        # y scale from ticks above: value 0 at y 900, value 10 at y 100
        lines = [{'runs': [[{'x': 100, 'y': 900}, {'x': 900, 'y': 100}]],
                  'stroke': 'rgb(0,0,0)', 'dash': 'none'}]
        return model, texts, lines

    def test_x_axis_labels_must_match_their_value(self):
        found, add = additions()
        axis = [
            {'text': '2021', 'num': 2021, 'tip': '', 'cls': '', 'anchor': 'middle',
             'box': {'x': 70, 'y': 1000, 'w': 60, 'h': 30}},
            {'text': '2023', 'num': 2023, 'tip': '', 'cls': '', 'anchor': 'middle',
             'box': {'x': 870, 'y': 1000, 'w': 60, 'h': 30}},
        ]
        model, texts, lines = self.line_chart(
            [[2020, '2021'], [2024, '2023']], axis)
        measure._analyse_line_chart(model, self.chart(), 's', {}, add, texts,
                                    lines, (100, 100, 1000, 1000), 'en-US')
        self.assertTrue(any('X axis label "2021" does not match its x value 2020'
                            in f['problem'] for f in found), found)

    def test_missing_x_axis_label_is_reported(self):
        found, add = additions()
        axis = [{'text': 'January', 'num': None, 'tip': '', 'cls': '',
                 'anchor': 'middle', 'box': {'x': 50, 'y': 1000, 'w': 100, 'h': 30}}]
        model, texts, lines = self.line_chart(
            [[2020, 'January'], [2024, 'February']], axis)
        measure._analyse_line_chart(model, self.chart(), 's', {}, add, texts,
                                    lines, (100, 100, 1000, 1000), 'en-US')
        self.assertTrue(any('X axis label "February" is missing' in f['problem']
                            for f in found), found)

    def test_slider_marker_must_sit_on_its_line(self):
        found, add = additions()
        model = {'type': 'explore', 'title': 'Slider',
                 'x': {'min': 0, 'max': 10},
                 'series': [{'name': 'Curve', 'expr': 'x'}], 'say': 'At {x}'}
        texts = [{'text': 'Curve', 'num': None, 'tip': '', 'cls': 'la',
                  'anchor': 'start', 'box': {'x': 900, 'y': 100, 'w': 80, 'h': 30}}]
        chart = self.chart(
            texts=texts,
            lines=[{'runs': [[{'x': 100, 'y': 500}, {'x': 900, 'y': 100}]],
                    'stroke': 'rgb(0,0,0)', 'dash': 'none'}],
            markers=[{'cx': 500, 'cy': 100, 'r': 14, 'fill': 'rgb(0,0,0)'}])
        measure._analyse_explore_chart(model, chart, 's', {}, add, texts,
                                       chart['lines'], (100, 100, 1000, 1000), 'en-US')
        self.assertTrue(any('away from its line' in f['problem'] for f in found), found)
        found, add = additions()
        chart['markers'][0]['cy'] = 300
        measure._analyse_explore_chart(model, chart, 's', {}, add, texts,
                                       chart['lines'], (100, 100, 1000, 1000), 'en-US')
        self.assertFalse(any('away from its line' in f['problem'] for f in found), found)


class LayoutTests(unittest.TestCase):
    def analyse(self, m, model=None):
        found, add = additions()
        measure.analyse(m, None, None, model or {}, {}, add)
        return found

    def m(self, texts=None, misc=None, **extra):
        out = {'id': 's', 'locale': 'en-US', 'lang': 'en', 'texts': texts or [],
               'misc': misc or {}}
        out.update(extra)
        return out

    def test_truncated_label_and_off_slide_box(self):
        found = self.analyse(self.m(misc={
            'truncated': [{'text': 'A long label', 'cls': 'trunc',
                           'box': {'x': 10, 'y': 20, 'w': 80, 'h': 20},
                           'mode': 'ellipsis'}],
            'boxes': [{'tag': 'div', 'cls': 'card', 'text': 'boom',
                       'box': {'x': 1800, 'y': 100, 'w': 300, 'h': 200}}],
        }))
        self.assertTrue(any('cut with "..."' in f['problem'] for f in found), found)
        self.assertTrue(any('runs off the slide at the right edge' in f['problem']
                            for f in found), found)

    def test_text_over_card_edge_is_found_but_text_inside_card_is_not(self):
        card = {'id': 0, 'cls': 'vo', 'box': {'x': 100, 'y': 100, 'w': 400, 'h': 400},
                'paint': {'x': 100, 'y': 100, 'w': 400, 'h': 414}}
        edge_text = text_item('over the edge', 50, 480, 500, 40, own=[])
        found = self.analyse(self.m([edge_text], {'cards': [card]}))
        self.assertTrue(any('sits on top of a card' in f['problem'] for f in found),
                        found)
        inside = text_item('on the card', 150, 150, 200, 40, own=[])
        found = self.analyse(self.m([inside], {'cards': [card]}))
        self.assertFalse(any('sits on top of a card' in f['problem'] for f in found),
                         found)
        found = self.analyse(self.m([
            text_item('own text', 50, 480, 500, 40, own=[0], overBox=True,
                      card=card['box'])], {'cards': [card]}))
        self.assertTrue(any('sticks out of its box' in f['problem'] for f in found),
                        found)

    def test_arabic_letter_spacing_font_and_english_kit_words(self):
        texts = [
            text_item('مرحبا', 100, 100, 200, 50, ls=-2.0),
            text_item('Hello', 100, 200, 200, 50, ls=-2.0),
            text_item('Question', 100, 300, 200, 50, kit=True),
            text_item('نص', 100, 400, 200, 50, noEmbed=True, ff='Georgia, serif'),
        ]
        m = self.m(texts, {'chrome': [{'kind': 'page title',
                                       'text': 'Slide ٤ of ٢٣, عنوان'}]},
                   lang='ar')
        found = self.analyse(m)
        probs = [f['problem'] for f in found]
        self.assertEqual(sum('letter-spacing' in p and 'مرحبا' in p for p in probs), 1)
        self.assertFalse(any('letter-spacing' in p and 'Hello' in p for p in probs))
        self.assertTrue(any('not embedded' in p for p in probs), probs)
        self.assertTrue(any('English kit text "Question"' in p for p in probs), probs)
        self.assertTrue(any('English kit text "Slide ... of ..."' in p for p in probs),
                        probs)

    def test_mixed_widget_digits_and_title_widow(self):
        m = self.m(misc={
            'widgets': [
                {'what': 'cn', 'text': '1', 'box': {'x': 10, 'y': 10, 'w': 20, 'h': 20}},
                {'what': 'cnt', 'text': '١', 'box': {'x': 40, 'y': 10, 'w': 20, 'h': 20}},
            ],
            'widows': [{'text': 'A long title ending alone', 'box': {'x': 0, 'y': 0, 'w': 500, 'h': 100},
                        'line': {'x': 100, 'y': 60, 'w': 80, 'h': 30}}],
        })
        found = self.analyse(m)
        self.assertTrue(any('both Arabic-Indic and Latin digits' in f['problem']
                            for f in found), found)
        widow = [f for f in found if 'single word on its last line' in f['problem']]
        self.assertTrue(widow, found)
        self.assertEqual(widow[0]['level'], 'should')


class LookFaultTests(unittest.TestCase):
    def find(self, fn, m):
        found, add = additions()
        fn(m, 's', add, set())
        return found

    def test_lines_that_touch_are_musts(self):
        first = text_item('one text', 100, 100, 300, 40, b='1')
        second = text_item('one text', 100, 125, 300, 40, b='1',
                           line={'x': 100, 'y': 125, 'w': 300, 'h': 40})
        found = self.find(measure._analyse_lines, {'texts': [first, second]})
        self.assertTrue(any('touch each other' in f['problem'] for f in found), found)
        second['y'] = second['d'] = 200
        found = self.find(measure._analyse_lines, {'texts': [first, second]})
        self.assertFalse(any('touch each other' in f['problem'] for f in found), found)

    def test_separate_texts_and_timeline_too_close_are_shoulds(self):
        first = text_item('First words', 100, 100, 300, 40, b='1')
        second = text_item('Second words', 100, 144, 300, 40, b='2')
        found = self.find(measure._analyse_spacing, {'texts': [first, second]})
        self.assertTrue(any(f['level'] == 'should' and 'only 4 px apart' in f['problem']
                            for f in found), found)
        far = text_item('Far words', 100, 180, 300, 40, b='2')
        found = self.find(measure._analyse_spacing,
                          {'texts': [first, far],
                           'misc': {'timeline': {'x': 0, 'y': 226, 'w': 1920, 'h': 40}}})
        self.assertTrue(any('above the timeline' in f['problem'] for f in found), found)

    def test_squeezed_round_and_square_buttons_are_found(self):
        m = {'misc': {'buttons': [
            {'text': '+', 'box': {'x': 10, 'y': 10, 'w': 40, 'h': 72},
             'w': 40, 'h': 72, 'radius': '50%', 'aspect': 'auto'},
            {'text': '+', 'box': {'x': 10, 'y': 10, 'w': 40, 'h': 80},
             'w': 40, 'h': 80, 'radius': '0px', 'aspect': 'auto', 'square': True},
            {'text': 'Start', 'box': {'x': 10, 'y': 10, 'w': 180, 'h': 76},
             'w': 180, 'h': 76, 'radius': '6px', 'aspect': 'auto', 'square': False},
        ]}}
        found = self.find(measure._analyse_buttons, m)
        probs = [f['problem'] for f in found]
        self.assertTrue(any('round button' in p for p in probs), probs)
        self.assertTrue(any('square button' in p for p in probs), probs)
        self.assertFalse(any('Start' in p for p in probs), probs)

    def test_empty_bordered_shape_is_found(self):
        m = {'misc': {'emptyShapes': [
            {'tag': 'div', 'cls': 'pill', 'box': {'x': 10, 'y': 10, 'w': 200, 'h': 60}}]}}
        found = self.find(measure._analyse_empty_shapes, m)
        self.assertTrue(any('empty bordered shape' in f['problem'] for f in found), found)

    def test_weak_highlight_against_ground_is_found(self):
        model = {'data': [{'label': 'A', 'value': 1, 'hi': True},
                          {'label': 'B', 'value': 2}]}
        chart = {'ground': 'rgb(255, 255, 255)', 'bars': [
            {'box': {'x': 0, 'y': 0, 'w': 10, 'h': 50}, 'fill': 'rgb(240, 240, 240)',
             'fillOpacity': 1, 'stroke': 'none', 'strokeWidth': 0},
            {'box': {'x': 20, 'y': 0, 'w': 10, 'h': 50}, 'fill': 'rgb(10, 10, 10)',
             'fillOpacity': 1, 'stroke': 'none', 'strokeWidth': 0},
        ]}
        found, add = additions()
        measure._analyse_highlight(model, chart, 's', add)
        self.assertTrue(any('highlighted bar' in f['problem'] for f in found), found)
        chart['bars'][0]['fill'] = 'rgb(0, 0, 0)'
        found, add = additions()
        measure._analyse_highlight(model, chart, 's', add)
        self.assertFalse(found)

    def test_long_chart_label_fits_three_lines(self):
        self.assertTrue(lint_mod.label_fits_three_lines(
            'This is an extremely long label that should stay inside the slide and chart'))
        self.assertFalse(lint_mod.label_fits_three_lines('word ' * 45))
        self.assertFalse(lint_mod.label_fits_three_lines('x' * 50))

    def test_lint_warns_about_unfittable_chart_label(self):
        import tempfile
        deck = {
            'title': 'Long label', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'A cover note.'},
                {'id': 'c', 'type': 'chart', 'title': 'Chart', 'source': 'Test data',
                 'data': [{'label': 'word ' * 45, 'value': 1}],
                 'notes': 'A chart note.'},
            ]}],
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-label-') as tmp:
            folder = Path(tmp)
            (folder / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
            findings, _info = lint_mod.lint(folder)
        hits = [f for f in findings if 'cannot fit on three lines' in f['problem']]
        self.assertTrue(hits, [f['problem'] for f in findings])
        self.assertEqual(hits[0]['level'], 'should')


class PhotoShapeTests(unittest.TestCase):
    def photo(self, nw, nh, box, fit, **extra):
        img = {'ok': True, 'file': 'images/pic.png', 'nw': nw, 'nh': nh,
               'fit': fit, 'box': {'x': box[0], 'y': box[1],
                                   'w': box[2] - box[0], 'h': box[3] - box[1]},
               'svg': False, 'logo': False, 'pixelated': False, 'flat': False}
        img.update(extra)
        return {'id': 's', 'locale': 'en-US', 'misc': {'imgs': [img]}}

    def run_photos(self, m, model=None):
        found, add = additions()
        measure.analyse_photos(m, add, model or {})
        return [f['problem'] for f in found]

    def test_squashed_and_small_strip(self):
        probs = self.run_photos(self.photo(1000, 500, (0, 0, 400, 400), 'fill'))
        self.assertTrue(any('squashed out of its shape' in p for p in probs), probs)
        probs = self.run_photos(self.photo(800, 1400, (0, 0, 1728, 570), 'contain'))
        self.assertTrue(any('small strip in a large empty box' in p for p in probs), probs)

    def test_default_cover_crop_is_flagged_but_explicit_cover_is_kept(self):
        m = self.photo(1600, 720, (0, 0, 1728, 570), 'cover')
        probs = self.run_photos(m, {'image': 'images/photo.jpg'})
        self.assertTrue(any('loses' in p and '% of itself' in p for p in probs), probs)
        probs = self.run_photos(m, {'image': 'images/photo.jpg', 'image_fit': 'cover'})
        self.assertFalse(any('loses' in p for p in probs), probs)
        probs = self.run_photos(m, {'art': 'photo'})  # a custom drawing chooses its own crop
        self.assertFalse(any('loses' in p for p in probs), probs)


class DeckFixtureTests(unittest.TestCase):
    DECKS = ROOT / 'tests' / 'decks'

    def load(self, name):
        return json.loads((self.DECKS / name / 'deck.json').read_text(encoding='utf-8'))

    def types(self, deck):
        out = []
        for sec in deck['sections']:
            out.extend(s.get('type') for s in sec['slides'])
        out.extend(s.get('type') for s in deck.get('backup') or [])
        return out

    def test_full_and_small_have_every_slide_type(self):
        every = {'cover', 'section', 'statement', 'points', 'number', 'compare',
                 'chart', 'explore', 'quiz', 'vote', 'steps', 'picture', 'quote',
                 'break', 'code', 'callouts', 'custom', 'thanks'}
        for name in ('full', 'small', 'full-ar'):
            self.assertTrue(every <= set(self.types(self.load(name))),
                            f'{name}: {every - set(self.types(self.load(name)))}')

    def test_full_is_at_schema_limits_and_small_is_at_minimum(self):
        def slides(deck):
            for sec in deck['sections']:
                yield from sec['slides']
        full = list(slides(self.load('full')))
        by_type = {s['type']: s for s in full}
        self.assertEqual(len(by_type['points']['items']), 6)
        self.assertEqual(len(by_type['steps']['items']), 6)
        self.assertEqual(len(by_type['callouts']['items']), 6)
        self.assertEqual(len(by_type['quiz']['options']), 4)
        self.assertEqual(len(by_type['vote']['options']), 4)
        self.assertEqual(len(by_type['table']['columns']), 6)
        self.assertEqual(len(by_type['table']['rows']), 8)
        self.assertEqual(len(by_type['code']['code'].splitlines()), 14)
        chart = next(s for s in full if s['type'] == 'chart' and s.get('data'))
        self.assertGreaterEqual(len(chart['data']), 7)
        self.assertEqual(len(by_type['explore']['series']), 4)
        brand = json.loads((self.DECKS / 'full' / 'brand.json').read_text(encoding='utf-8'))
        for key in ('accent', 'logo', 'logo_dark', 'logo_alt', 'logo_everywhere', 'footer'):
            self.assertIn(key, brand)
        self.assertTrue((self.DECKS / 'full' / brand['logo']).exists())
        self.assertTrue((self.DECKS / 'full' / brand['logo_dark']).exists())
        small = list(slides(self.load('small')))
        sm = {s['type']: s for s in small}
        self.assertEqual(len(sm['points']['items']), 2)
        self.assertEqual(len(sm['steps']['items']), 2)
        self.assertEqual(len(sm['callouts']['items']), 1)
        self.assertEqual(len(sm['quiz']['options']), 2)
        self.assertEqual(len(sm['vote']['options']), 2)
        self.assertEqual(len(sm['table']['columns']), 1)
        self.assertEqual(len(sm['table']['rows']), 1)
        self.assertEqual(len(sm['chart']['data']), 1)
        self.assertEqual(len(sm['explore']['series']), 1)
        self.assertEqual(len(sm['code']['code'].splitlines()), 1)

    def test_arabic_full_is_rtl_and_uses_arabic_digits(self):
        deck = self.load('full-ar')
        self.assertEqual(deck.get('dir'), 'rtl')
        self.assertEqual(deck.get('lang'), 'ar')
        brand = json.loads((self.DECKS / 'full-ar' / 'brand.json').read_text(encoding='utf-8'))
        self.assertIn('سلطة النقل', brand['footer'])


if __name__ == '__main__':
    unittest.main()
