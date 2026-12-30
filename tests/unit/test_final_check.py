"""Final fix round tests for lane check: visible cards, zero images, lint rules."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import lint as lint_mod  # noqa: E402
from kit import measure, schema  # noqa: E402


def _load_script(name):
    path = SCRIPTS / name
    spec = importlib.util.spec_from_file_location('final_' + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fact(value, show=None, status='checked', source='Test source', **extra):
    out = {'value': value, 'show': show if show is not None else str(value),
           'source': source, 'status': status}
    out.update(extra)
    return out


def write_deck(folder, deck, facts=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                      encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False),
                                           encoding='utf-8')
    return folder


def lint_deck(deck, facts=None):
    with tempfile.TemporaryDirectory(prefix='slides-kit-final-check-') as tmp:
        folder = write_deck(Path(tmp) / 'deck', deck, facts)
        findings, info = lint_mod.lint(folder)
        return findings, info


def one_slide(slide, extra=None, facts=None):
    deck = {
        'title': 'Check deck', 'style': 'bureau', 'lang': 'en',
        'notes_style': 'cues',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Hello and welcome.'},
            slide,
        ]}],
    }
    if extra:
        deck.update(extra)
    return deck


class MarkerLabelTests(unittest.TestCase):
    def chart_deck(self, marker_x, label):
        return one_slide({
            'id': 'c', 'type': 'chart', 'title': 'Score by year', 'source': 'Study',
            'series': [{'name': 'Now', 'points': [[2022, 10], [2024, 20]]}],
            'xlabels': [[2022, '2022'], [2024, '2024']],
            'marker': {'x': marker_x, 'label': label},
            'notes': 'Show the marker and the line.',
        })

    def test_marker_label_must_match_marker_x(self):
        findings, _ = lint_deck(self.chart_deck(2023, 'Launch 2024'))
        hits = [f for f in findings if f['path'].endswith('.marker.label')
                and 'names a different number' in f['problem']]
        self.assertEqual([f['level'] for f in hits], ['must'], findings)
        self.assertIn('2023', hits[0]['problem'])
        self.assertIn('2024', hits[0]['problem'])
        self.assertIn('marker.x', hits[0]['fix'])
        findings, _ = lint_deck(self.chart_deck(2023, 'Launch 2023'))
        self.assertFalse([f for f in findings if f['path'].endswith('.marker.label')
                          and 'names a different number' in f['problem']], findings)

    def test_names_with_numbers_are_no_contradiction(self):
        for value, label in ((2023, 'Phase 2 starts'), (2023, 'Covid-19'), (18, 'Covid-19'),
                             (2023, 'Opened 14 May'), (18, 'Since 2024'), (6, 'Week 6 of 10'),
                             (0.8, 'Target 80%'), (18, 'Break-even at 18 members')):
            self.assertEqual(lint_mod.label_conflict(label, value, 'en', 'en-US'), '', label)
        for value, label in ((2023, 'Launch 2024'), (18, 'Break-even at 20'), (12, 'Target 15')):
            self.assertEqual(lint_mod.label_conflict(label, value, 'en', 'en-US'), 'must', label)
        self.assertEqual(lint_mod.label_conflict('Goal for 3 shops', 12, 'en', 'en-US'), 'should')

    def test_marker_x_from_fact_is_resolved(self):
        facts = {'year': fact(2023, '2023')}
        findings, _ = lint_deck(self.chart_deck('{{year}}', 'Launch 2024'), facts)
        self.assertTrue(any(f['path'].endswith('.marker.label')
                            and 'names a different number' in f['problem']
                            for f in findings), findings)


class MostlyTextTests(unittest.TestCase):
    def found(self, kinds):
        slides = [{'id': f's{i}', 'notes': 'Say it in your own words.', **slide}
                  for i, slide in enumerate(kinds)]
        deck = {'title': 'T', 'style': 'bureau', 'formal_room': True,
                'sections': [{'title': 'A', 'slides': slides}]}
        findings, _ = lint_deck(deck)
        return [f for f in findings if 'only text' in f['problem']]

    def test_a_deck_of_lists_gets_one_hint_and_pictures_end_it(self):
        text = {'type': 'statement', 'text': 'One clear sentence.'}
        chart = {'type': 'chart', 'title': 'Growth', 'data': [{'label': 'A', 'value': 1}]}
        self.assertEqual(len(self.found([text] * 6 + [chart] * 3)), 1)
        self.assertEqual(self.found([text] * 4 + [chart] * 4), [])
        self.assertEqual(self.found([text] * 5), [])
        drawn = {**text, 'art': 'shelf'}
        self.assertEqual(self.found([drawn] * 6 + [text] * 3), [])


class EndSlideTests(unittest.TestCase):
    def found(self, *kinds):
        chart = {'type': 'chart', 'title': 'Growth', 'data': [{'label': 'A', 'value': 1}]}
        slides = [{'id': f's{i}', 'notes': 'Say it in your own words.', **slide}
                  for i, slide in enumerate([chart] * 6 + list(kinds))]
        findings, _ = lint_deck({'title': 'T', 'style': 'bureau', 'formal_room': True,
                                 'sections': [{'title': 'A', 'slides': slides}]})
        return [f for f in findings if 'no end slide' in f['problem']]

    def test_a_talk_that_just_stops_gets_one_hint(self):
        self.assertEqual(len(self.found()), 1)
        self.assertEqual(self.found({'type': 'thanks', 'title': 'Approve it today'}), [])
        self.assertEqual(self.found({'type': 'statement', 'text': 'One line stays.'}), [])


class FactShowGroupingTests(unittest.TestCase):
    def show_findings(self, lang, value, show):
        facts = {'big': fact(value, show)}
        deck = one_slide({'id': 'n', 'type': 'statement', 'text': 'It is {{big}}.',
                          'notes': 'Read the number slowly.'}, {'lang': lang})
        findings, _ = lint_deck(deck, facts)
        return [f for f in findings if f['path'] == 'facts.big.show'
                and 'groups digits with commas' in f['problem']]

    def test_comma_grouping_is_flagged_in_dot_grouping_language(self):
        hits = self.show_findings('de', 128904375, '128,904,375')
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]['level'], 'must')
        self.assertIn('128,904,375', hits[0]['problem'])
        self.assertTrue(hits[0]['fix'])

    def test_correct_grouping_and_decimals_stay_clean(self):
        self.assertEqual(self.show_findings('de', 128904375, '128.904.375'), [])
        self.assertEqual(self.show_findings('de', 1.234, '1,234'), [])
        self.assertEqual(self.show_findings('en', 1234567, '1,234,567'), [])


class FormalRoomTests(unittest.TestCase):
    def nine_slides(self):
        slides = []
        for i in range(9):
            slides.append({'id': f's{i}', 'type': 'statement',
                           'text': f'Line {i + 1}.',
                           'notes': 'Say this line out loud.'})
        return {'title': 'Formal talk', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': slides}]}

    def nobody(self, findings):
        return [f for f in findings if 'Nobody in the room' in f['problem']]

    def test_formal_room_field_clears_the_single_note(self):
        deck = self.nine_slides()
        findings, _ = lint_deck(deck)
        notes = self.nobody(findings)
        self.assertEqual(len(notes), 1, findings)
        self.assertIn('formal_room', notes[0]['fix'])
        deck['formal_room'] = True
        findings, _ = lint_deck(deck)
        self.assertEqual(self.nobody(findings), [])
        self.assertFalse([f for f in schema.validate(deck, {})
                          if 'formal_room' in f['path']])

    def test_formal_room_is_documented_and_typed_in_the_schema(self):
        spec = schema.deck_schema()['properties']['formal_room']
        self.assertEqual(spec['type'], 'boolean')
        self.assertIn('formal', spec.get('description', '').lower())
        saved = json.loads((ROOT / 'schema' / 'deck.schema.json').read_text(
            encoding='utf-8'))
        self.assertEqual(saved['properties']['formal_room'], spec)
        deck = self.nine_slides()
        deck['formal_room'] = 'yes'
        self.assertTrue(any(f['path'] == 'formal_room' and f['level'] == 'must'
                            for f in schema.validate(deck, {})))


class DoctorTests(unittest.TestCase):
    def info(self, chromium=('ok', ''), **packages):
        base = {'playwright': True, 'PIL': True, 'pptx': True,
                'fontTools': True, 'brotli': True}
        base.update(packages)
        return {'python': '3.12.0', 'executable': '/my python/bin/python3',
                'packages': base, 'chromium': chromium}

    def test_missing_browser_says_watch_previews_live(self):
        doctor = _load_script('doctor.py')
        for info in (self.info(chromium=('skipped', ''), playwright=False),
                     self.info(chromium=('missing', ''))):
            text = '\n'.join(doctor.lines(info)[0])
            self.assertIn('preview live with watch.py', text)
            self.assertNotIn('not preview', text)
            self.assertIn('export', text.lower())
            self.assertIn('picker', text.lower())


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


class CardOverflowTests(unittest.TestCase):
    CARD = (40, 180, 1270, 914)

    def test_ink_inside_a_visible_card_is_clean(self):
        item = text_item('14', 100, 323, 486, 345, card={
            'x': 40, 'y': 180, 'w': 1230, 'h': 734},
            cardSides=['top', 'right', 'bottom', 'left'])
        self.assertFalse(measure._card_overflow(item, (100, 323, 586, 668),
                                                self.CARD))

    def test_ink_leaving_a_visible_side_or_clip_is_a_must(self):
        found, add = additions()
        item = text_item('too wide', 100, 200, 1300, 60, card={
            'x': 40, 'y': 180, 'w': 1230, 'h': 734},
            cardSides=['top', 'right', 'bottom', 'left'])
        m = {'id': 's', 'locale': 'en-US', 'lang': 'en', 'texts': [item],
             'misc': {}}
        measure.analyse(m, None, None, {}, {}, add)
        self.assertTrue(any('sticks out of its box' in f['problem'] for f in found),
                        found)

    def test_a_rule_with_no_visible_bottom_edge_is_not_a_box(self):
        item = text_item('name', 1640, 814, 176, 41, card={
            'x': 104, 'y': 778, 'w': 1712, 'h': 72},
            cardSides=['top'])
        self.assertFalse(measure._card_overflow(item, (1640, 814, 1816, 855),
                                                (104, 778, 1816, 850)))
        item['cardSides'] = ['top', 'bottom']
        self.assertTrue(measure._card_overflow(item, (1640, 814, 1816, 855),
                                               (104, 778, 1816, 850)))


class ZeroSizeImageTests(unittest.TestCase):
    def photo(self, box, **extra):
        img = {'ok': True, 'file': 'images/logo.svg', 'nw': 64, 'nh': 64,
               'fit': 'contain', 'box': {'x': box[0], 'y': box[1],
                                         'w': box[2] - box[0],
                                         'h': box[3] - box[1]},
               'svg': False, 'logo': False, 'pixelated': False, 'flat': False}
        img.update(extra)
        return {'id': 's', 'locale': 'en-US', 'misc': {'imgs': [img]}}

    def run_photos(self, m):
        found, add = additions()
        measure.analyse_photos(m, add, {})
        return found

    def test_zero_size_picture_and_logo_are_musts(self):
        found = self.run_photos(self.photo((96, 888, 96, 984), logo=True))
        zero = [f for f in found if 'shown with size 0 x 96' in f['problem']]
        self.assertEqual(len(zero), 1, found)
        self.assertEqual(zero[0]['level'], 'must')
        self.assertIn('logo', zero[0]['problem'])
        self.assertIn('width and height', zero[0]['action'])
        found = self.run_photos(self.photo((98, 206, 98, 246), logo=False,
                                           file='images/pic.png'))
        zero = [f for f in found if 'shown with size 0 x 40' in f['problem']]
        self.assertEqual(len(zero), 1, found)
        self.assertEqual(zero[0]['level'], 'must')
        self.assertIn('picture', zero[0]['problem'])

    def test_a_visible_logo_is_clean(self):
        found = self.run_photos(self.photo((96, 888, 192, 984), logo=True))
        self.assertEqual(found, [])


class NewFindingActionTests(unittest.TestCase):
    def find(self, fn, m):
        found, add = additions()
        fn(m, 's', add, set())
        return found

    def test_new_findings_name_a_deck_action(self):
        first = text_item('one text', 100, 100, 300, 40, b='1')
        second = text_item('one text', 100, 125, 300, 40, b='1',
                           line={'x': 100, 'y': 125, 'w': 300, 'h': 40})
        lines = self.find(measure._analyse_lines, {'texts': [first, second]})
        self.assertTrue(lines and 'custom.css' in (lines[0]['action'] or ''), lines)
        gap = self.find(measure._analyse_spacing, {
            'texts': [text_item('First words', 100, 100, 300, 40, b='1'),
                      text_item('Second words', 100, 144, 300, 40, b='2')]})
        self.assertTrue(gap and 'custom.css' in (gap[0]['action'] or ''), gap)
        buttons = self.find(measure._analyse_buttons, {'misc': {'buttons': [
            {'text': '+', 'box': {'x': 10, 'y': 10, 'w': 40, 'h': 72},
             'w': 40, 'h': 72, 'radius': '50%', 'aspect': 'auto'}]}})
        self.assertTrue(buttons and 'custom.css' in (buttons[0]['action'] or ''),
                        buttons)
        shapes = self.find(measure._analyse_empty_shapes, {'misc': {'emptyShapes': [
            {'tag': 'div', 'cls': 'pill', 'box': {'x': 10, 'y': 10, 'w': 200,
                                                  'h': 60}}]}})
        self.assertTrue(shapes and 'remove' in (shapes[0]['action'] or ''), shapes)


if __name__ == '__main__':
    unittest.main()
