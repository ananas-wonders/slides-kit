#!/usr/bin/env python3
"""Tests for scripts/lint.py, scripts/kit/words.py and scripts/kit/numbers.py."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
PLANTED = ROOT / 'tests' / 'planted-words'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


numbers = _load('kit_numbers', SCRIPTS / 'kit' / 'numbers.py')

sys.path.insert(0, str(SCRIPTS))
from kit import words  # noqa: E402


def run_lint(folder, timeout=60):
    with tempfile.TemporaryDirectory(prefix='slides-kit-lint-') as tmp:
        out = Path(tmp) / 'lint.json'
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / 'lint.py'), str(folder), '--json', str(out)],
            capture_output=True, text=True, timeout=timeout)
        findings = json.loads(out.read_text(encoding='utf-8')) if out.exists() else []
        return proc.returncode, findings, proc.stdout, proc.stderr


def write_deck(folder, deck, facts=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                     encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False),
                                          encoding='utf-8')
    return folder


def fact(value, show=None, source='Test source', status='checked', **extra):
    out = {'value': value, 'source': source, 'status': status,
           'show': show if show is not None else str(value)}
    out.update(extra)
    return out


def one_slide(slide, deck_extra=None, facts=None):
    deck = {'title': 'Test deck', 'style': 'bureau', 'lang': 'en',
            'notes_style': 'cues', 'sections': [
                {'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover',
                     'notes': 'Hello and welcome.'},
                    slide,
                ]}]}
    if deck_extra:
        deck.update(deck_extra)
    return deck


# (deck folder, expected exit code, [(name, level, slide, text, path tail), ...])
MISTAKES = [
    ('', 1, [
        ('answer out of range', 'must', 'range', '"answer"', 'answer'),
        ('unknown icon', 'must', 'nonotes', 'icon called "unicorn"', '.icon'),
        ('one item', 'must', 'nonotes', 'takes 2 to 6 items', 'items'),
        ('unknown type', 'must', 'typo', 'Unknown slide type', '.type'),
        ('same id', 'must', 'cover', 'Two slides share', '.id'),
        ('missing fact', 'must', 'missing', '{{nothere}}', '.number'),
        ('placeholder name', 'must', 'cover', 'Placeholder', 'names[0]'),
        ('fact without source', 'must', '-', 'Fact "share" has no source', '.source'),
        ('unchecked fact', 'should', '-', 'Fact "old" has not been checked', '.status'),
        ('number without a fact', 'should', 'nofact', '"37%" has no fact', '.text'),
        ('long dash', 'should', 'nofact', 'Long dash', '.text'),
        ('fact typed by hand', 'should', 'byhand', '"55%" is typed by hand',
         '.number'),
        ('number without source', 'should', 'byhand', 'shows numbers without a source',
         '.source'),
        ('longest answer', 'should', 'tell',
         'The right answer is clearly the longest', '.options[1]'),
        ('no notes', 'should', 'nonotes', 'No speaker notes', '.notes'),
        ('cheesy line', 'should', 'cheesy', 'Sounds like', '.text'),
        ('too short', 'should', '-', 'minute slot', 'minutes'),
    ]),
    ('lang-en', 1, [
        ('chart label disagrees', 'must', 'chart', 'does not match the bar value 4.4',
         'data[0].show'),
        ('fact calc wrong', 'must', '-', 'calc', 'facts.cut.calc'),
        ('fact show wrong', 'must', '-', 'The show text "47%"', 'facts.share.show'),
        ('missing image file', 'must', 'photo', 'does not exist', '.image'),
        ('placeholder TODO', 'must', 'todo', 'Placeholder', '.text'),
        ('unknown field', 'must', 'extra', 'There is no field "stlye"', '.stlye'),
        ('text number no fact', 'should', 'grow', '"37%" has no fact', '.text'),
        ('table cell no fact', 'should', 'table', '"73%" has no fact',
         '.rows[0][1]'),
        ('notes number no fact', 'should', 'need', '"eight thousand" has no fact',
         '.notes'),
        ('qa number no fact', 'should', '-', '"7,500" has no fact', 'qa[0].a'),
        ('footer number no fact', 'should', '-', '"37" has no fact', 'brand.footer'),
        ('section title number', 'should', '-', '"37" has no fact',
         'sections[0].title'),
        ('slider label number', 'should', 'explore', '"37" has no fact', '.x.label'),
        ('long English title', 'should', 'longtitle',
         'characters; say the message', '.title'),
        ('three in a row', 'should', 'grow', 'Three "statement" slides', ''),
    ]),
    ('lang-de', 1, [
        ('German name placeholder', 'must', 'cover', 'Placeholder', 'names[0]'),
        ('German section placeholder', 'must', '-', 'Placeholder',
         'sections[0].title'),
        ('German chart label', 'must', 'chart', 'does not match the bar value 4.4',
         'data[0].show'),
        ('German fact show', 'must', '-', 'The show text "9.500"', 'facts.need.show'),
        ('German thousands no fact', 'should', 'germanwrong', '"8.000" has no fact',
         '.text'),
    ]),
    ('lang-fr', 1, [
        ('French name placeholder', 'must', 'cover', 'Placeholder', 'names[0]'),
        ('French section placeholder', 'must', '-', 'Placeholder',
         'sections[0].title'),
        ('French chart label', 'must', 'chart', 'does not match the bar value 4.4',
         'data[0].show'),
        ('French fact show', 'must', '-', 'The show text "9 500"', 'facts.need.show'),
        ('French thousands no fact', 'should', 'frenchwrong', '"7 000" has no fact',
         '.text'),
    ]),
    ('lang-es', 1, [
        ('Spanish name placeholder', 'must', 'cover', 'Placeholder', 'names[0]'),
        ('Spanish section placeholder', 'must', '-', 'Placeholder',
         'sections[0].title'),
        ('Spanish chart label', 'must', 'chart', 'does not match the bar value 4.4',
         'data[0].show'),
        ('Spanish fact show', 'must', '-', 'The show text "8.500"', 'facts.need.show'),
        ('Spanish thousands no fact', 'should', 'spanishwrong', '"8.000" has no fact',
         '.text'),
    ]),
    ('lang-ar', 1, [
        ('Arabic section placeholder', 'must', '-', 'Placeholder',
         'sections[0].title'),
        ('Arabic standalone placeholder', 'must', 'yatba', 'Placeholder', '.text'),
        ('Arabic chart label', 'must', 'chart', 'does not match the bar value 4.4',
         'data[0].show'),
        ('Arabic fact show', 'must', '-', 'The show text "٩٬٥٠٠"', 'facts.need.show'),
        ('Arabic thousands no fact', 'should', 'arabicwrong', '٨٬٠٠٠',
         '.text'),
        ('Arabic notes number no fact', 'should', 'note90', '٩٠', '.notes'),
    ]),
    ('should-only', 0, [
        ('should only', 'should', 'grow', '"37%" has no fact', '.text'),
    ]),
]


# Clean decks look like they should produce findings but must stay silent.
LOOKALIKES = [
    ('clean-en', '2026', 'year'),
    ('clean-en', '14:30', 'time'),
    ('clean-en', 'Version 2.1.0', 'version'),
    ('clean-en', '+1 555 0143', 'phone number'),
    ('clean-en', '10 Downing Street', 'address'),
    ('clean-en', '221B Baker Street', 'address with letters'),
    ('clean-en', 'Slide 3 of 4', 'slide number'),
    ('clean-en', 'page 4', 'page number'),
    ('clean-en', '1st place', 'ordinal'),
    ('clean-en', '21st place', 'large ordinal'),
    ('clean-en', 'Chapter 4', 'reference'),
    ('clean-en', 'figure 2', 'figure reference'),
    ('clean-en', '24/7', '24/7'),
    ('clean-en', 'nine thousand', 'English number words'),
    ('clean-en', '€9,000', 'euro prefix'),
    ('clean-en', '9000 EUR', 'currency suffix'),
    ('clean-en', 'Three reasons', 'small number word'),
    ('clean-en', 'twelve months', 'small number word'),
    ('clean-en', '3 counters', 'small digit'),
    ('clean-en', '5 minutes', 'small digit'),
    ('clean-de', 'Ein langer deutscher Titel', 'long German title'),
    ('clean-de', '9.000', 'German thousands'),
    ('clean-de', '14.30 Uhr', 'German time'),
    ('clean-de', 'Hauptstraße 12', 'German address'),
    ('clean-de', '3. Oktober 2026', 'German date'),
    ('clean-de', 'Version 2.1.0', 'version'),
    ('clean-de', 'Drei Gründe', 'German small number word'),
    ('clean-de', 'zwölf Monate', 'German small number word'),
    ('clean-de', 'Anna Müller ', 'speaker name with stray space'),
    ('clean-fr', '— Bonjour', 'French dash'),
    ('clean-fr', '9 000', 'French space thousands'),
    ('clean-fr', '12 mars 2026', 'French date'),
    ('clean-fr', '14h30', 'French time'),
    ('clean-fr', 'rue de la Paix 4', 'French address'),
    ('clean-fr', '1er prix', 'French ordinal'),
    ('clean-fr', '21e place', 'French ordinal'),
    ('clean-fr', '3 personnes sur 4', '3 of 4'),
    ('clean-es', 'Todo el mundo', 'Spanish Todo'),
    ('clean-es', '9.000', 'Spanish thousands'),
    ('clean-es', '12 de marzo de 2026', 'Spanish date'),
    ('clean-es', '14:30', 'Spanish time'),
    ('clean-es', 'Calle Mayor 12', 'Spanish address'),
    ('clean-es', '1.º lugar', 'Spanish ordinal'),
    ('clean-es', '21.º puesto', 'Spanish ordinal'),
    ('clean-es', 'Versión 2.1.0', 'Spanish version'),
    ('clean-es', '3 de 4', '3 of 4'),
    ('clean-es', 'Tres razones', 'Spanish small number word'),
    ('clean-ar', '٢٠٢٦', 'Arabic year'),
    ('clean-ar', '٩٬٠٠٠', 'Arabic thousands'),
    ('clean-ar', '١٢ مارس ٢٠٢٦', 'Arabic date'),
    ('clean-ar', '١٤:٣٠', 'Arabic time'),
    ('clean-ar', 'شارع النيل ١٢', 'Arabic address'),
    ('clean-ar', 'الإصدار ٢٫١٫٠', 'Arabic version'),
    ('clean-ar', '٣ من ٤', 'Arabic 3 of 4'),
    ('clean-ar', 'ثلاثة أسباب', 'Arabic small number word'),
    ('clean-ar', 'اثنا عشر شهرًا', 'Arabic small number word'),
    ('clean-ar', 'ليلى حسن ', 'Arabic speaker name with stray space'),
]


class PlantedTest(unittest.TestCase):
    def test_planted_mistakes_have_level_slide_and_exit_code(self):
        total = 0
        for name, want_code, expected in MISTAKES:
            total += len(expected)
            folder = PLANTED / name if name else PLANTED
            code, findings, _, stderr = run_lint(folder)
            self.assertEqual(code, want_code,
                             f'{name} exited {code}: {stderr}\n{findings}')
            missing = []
            for item_name, level, slide, text, path_tail in expected:
                hit = any(f['level'] == level and f['slide'] == slide
                          and text in f['problem']
                          and (not path_tail or path_tail in f['path'])
                          for f in findings)
                if not hit:
                    missing.append(f'{item_name}: wanted {level} [{slide}] '
                                   f'{text!r} at {path_tail!r}')
            self.assertEqual(missing, [], f'{name} missing:\n' + '\n'.join(missing))
        self.assertGreaterEqual(total, 30, 'at least 30 planted mistakes')

    def test_lookalikes_are_clean(self):
        checked = set()
        for deck_name, token, what in LOOKALIKES:
            folder = PLANTED / deck_name
            blob = (folder / 'deck.json').read_text(encoding='utf-8')
            if (folder / 'facts.json').exists():
                blob += (folder / 'facts.json').read_text(encoding='utf-8')
            self.assertIn(token, blob, f'{deck_name} does not contain {token!r} ({what})')
            if deck_name in checked:
                continue
            checked.add(deck_name)
            code, findings, _, _ = run_lint(folder)
            self.assertEqual(code, 0, f'{deck_name} exited {code}: {findings}')
            self.assertEqual(findings, [], f'{deck_name} has findings: {findings}')
        self.assertGreaterEqual(len(LOOKALIKES), 30,
                                'at least 30 lookalikes that must stay silent')


class NumbersTest(unittest.TestCase):
    def test_same_value_in_many_written_forms(self):
        self.assertEqual(numbers.parse_number_info('9,000')[0], 9000)
        self.assertEqual(numbers.parse_number_info('9.000', 'de-DE')[0], 9000)
        self.assertEqual(numbers.parse_number_info('9 000', 'fr-FR')[0], 9000)
        self.assertEqual(numbers.parse_number_info('nine thousand')[0], 9000)
        self.assertEqual(numbers.parse_number_info('€9,000')[0], 9000)
        self.assertEqual(numbers.parse_number_info('9000 EUR')[0], 9000)
        self.assertEqual(numbers.parse_number_info('٩٬٠٠٠', 'ar-EG')[0], 9000)
        self.assertEqual(numbers.parse_number_info('٢٬٠٢٠', 'ar-EG')[0], 2020)
        self.assertEqual(numbers.parse_number_info('€6')[0], 6)
        self.assertEqual(numbers.parse_number_info('one hundred and eighty')[0], 180)

    def test_non_claims_are_not_numbers(self):
        text = ('On 12 March 2026 at 14:30 we shipped version 2.1.0 to '
                '+1 555 0143 at 10 Downing Street, slide 3 of 4, 1st place, '
                '24/7, page 12, chapter 4, figure 2, 2020-2024, 3 counters.')
        self.assertEqual(numbers.find_numbers(text), [])

    def test_large_spelled_numbers_are_found(self):
        found = numbers.find_numbers(
            'We need nine thousand euros and one hundred and eighty members.')
        self.assertEqual([item['value'] for item in found], [9000, 180])

    def test_calc_arithmetic(self):
        value = numbers.evaluate_calc('1 - {{wait1}} / {{wait3}}',
                                      {'wait1': 8.17, 'wait3': 27.0})
        self.assertAlmostEqual(value, 0.6974, places=3)
        with self.assertRaises(numbers.CalcError):
            numbers.evaluate_calc('{{missing}} * 2', {})
        with self.assertRaises(numbers.CalcError):
            numbers.evaluate_calc('__import__("os")', {})

    def test_word_rules_by_language(self):
        self.assertIsNone(words.placeholder('Todo el mundo paga.', 'es'))
        self.assertIsNone(words.placeholder('Todo mundo paga.', 'pt'))
        self.assertEqual(words.placeholder('TODO fix this', 'en'), 'TODO')
        self.assertFalse(words.long_dash('— Bonjour à tous.', 'fr'))
        self.assertTrue(words.long_dash('— Bonjour à tous.', 'en'))
        self.assertIsNone(words.title_limit('de'))
        self.assertEqual(words.title_limit('en'), 75)
        self.assertEqual(words.placeholder('سيتم التحديد لاحقاً.', 'ar'),
                         'سيتم التحديد')
        self.assertEqual(words.placeholder('Votre nom', 'en'), 'Votre nom')
        self.assertEqual(words.speaker_key('Alex Morgan '),
                         words.speaker_key(' alex  morgan'))


class TimingTest(unittest.TestCase):
    def test_script_uses_words_and_words_per_minute(self):
        notes = ' '.join(['word'] * 125)
        deck = one_slide({'id': 'n', 'type': 'statement', 'text': 'Point.',
                          'notes': notes},
                         {'notes_style': 'script', 'minutes': 1})
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, out, _ = run_lint(write_deck(tmp, deck))
        self.assertEqual(code, 0, findings)
        self.assertNotIn('minute slot', ' '.join(f['problem'] for f in findings))
        self.assertRegex(out, r'about 1\.0 minutes')

        deck['words_per_minute'] = 250
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, out, _ = run_lint(write_deck(tmp, deck))
        self.assertRegex(out, r'about 0\.5 minutes')
        deck['minutes'] = 0.5
        deck.pop('words_per_minute')
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, out, _ = run_lint(write_deck(tmp, deck))
        self.assertRegex(out, r'about 1\.0 minutes')

    def test_cues_counts_slides_moments_breaks_and_sections(self):
        slides = [
            {'id': 'cover', 'type': 'cover', 'notes': 'Welcome to this talk.'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Q?', 'options': ['A', 'B'],
             'answer': 0, 'why': 'Because.', 'seconds': 30,
             'notes': 'Ask the room.'},
            {'id': 'vote', 'type': 'vote', 'title': 'Which?', 'options': ['A', 'B'],
             'verdict': 'Most pick A.', 'notes': 'Count the hands.'},
            {'id': 'break', 'type': 'break', 'title': 'Break', 'minutes': 2,
             'text': 'Stretch.', 'notes': 'Two minutes please.'},
        ]
        deck = {'title': 'Timing deck', 'style': 'bureau', 'lang': 'en',
                'notes_style': 'cues',
                'sections': [
                    {'title': 'One', 'slides': slides},
                    {'title': 'Two', 'slides': [
                        {'id': 'end', 'type': 'thanks', 'title': 'Bye',
                         'notes': 'Thank you for listening.'}]},
                ]}
        # 45 + (45+30) + (45+20) + 120 + one auto section 15 + last slide 45 = 365s
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, out, _ = run_lint(write_deck(tmp, deck))
        self.assertRegex(out, r'about 6\.1 minutes')

    def test_short_minutes_excludes_optional_slides(self):
        deck = {
            'title': 'Short deck', 'style': 'bureau', 'lang': 'en',
            'notes_style': 'cues', 'minutes': 3, 'short_minutes': 1.5,
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Welcome here today.'},
                {'id': 'a', 'type': 'statement', 'text': 'Point one.',
                 'notes': 'Say the first point.'},
                {'id': 'b', 'type': 'statement', 'text': 'Point two.',
                 'optional': True, 'notes': 'Say the second point.'},
            ]}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, out, _ = run_lint(write_deck(tmp, deck))
        self.assertEqual(code, 0)
        self.assertFalse([f for f in findings if 'minute slot' in f['problem']],
                         findings)
        self.assertIn('1.5 short minutes', out)
        deck['short_minutes'] = 1.5
        deck['sections'][0]['slides'][2]['optional'] = False
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, _, _ = run_lint(write_deck(tmp, deck))
        self.assertTrue(any('No slides are marked "optional"' in f['problem']
                            for f in findings), findings)

    def test_auto_notes_style_is_reported(self):
        short = one_slide({'id': 's', 'type': 'statement', 'text': 'Point.',
                           'notes': 'Say it now.'},
                          {'notes_style': None})
        short.pop('notes_style', None)
        long = one_slide({'id': 's', 'type': 'statement', 'text': 'Point.',
                          'notes': ' '.join(['spoken'] * 120)},
                         {'notes_style': None})
        long.pop('notes_style', None)
        with tempfile.TemporaryDirectory() as tmp:
            _, _, out, _ = run_lint(write_deck(tmp, short))
        self.assertIn('timing cues', out)
        with tempfile.TemporaryDirectory() as tmp:
            _, _, out, _ = run_lint(write_deck(tmp, long))
        self.assertIn('timing script', out)

    def test_story_range_fits_cues_style(self):
        def deck_for(slides, moments):
            body = [{'id': 'cover', 'type': 'cover',
                     'notes': 'Welcome to the ten minute talk.'}]
            for i in range(slides - 1):
                if i < moments:
                    body.append({'id': f'q{i}', 'type': 'vote', 'title': f'Poll {i}?',
                                 'options': ['Yes', 'No'], 'verdict': 'Most said yes.',
                                 'notes': 'Ask the room to vote.'})
                else:
                    body.append({'id': f's{i}', 'type': 'statement',
                                 'text': f'Point {i}.',
                                 'notes': 'Say the point clearly and pause.'})
            return {'title': 'Ten minute talk', 'style': 'bureau', 'lang': 'en',
                    'minutes': 10, 'notes_style': 'cues',
                    'sections': [{'title': 'One', 'slides': body}]}

        for slides, moments in ((9, 1), (10, 2), (12, 2)):
            with tempfile.TemporaryDirectory() as tmp:
                code, findings, out, _ = run_lint(
                    write_deck(tmp, deck_for(slides, moments)))
            self.assertEqual(code, 0, findings)
            self.assertFalse([f for f in findings if 'minute slot' in f['problem']],
                             f'{slides} slides, {moments} moments: {findings}')
            self.assertIn('timing cues', out)


class FindingsTest(unittest.TestCase):
    def test_every_finding_has_path_and_fix_and_json_shape(self):
        code, findings, out, _ = run_lint(PLANTED / 'lang-en')
        self.assertEqual(code, 1)
        self.assertTrue(findings)
        for finding in findings:
            self.assertEqual(set(finding),
                             {'level', 'slide', 'path', 'problem', 'fix'})
            for key in ('slide', 'path', 'problem', 'fix'):
                self.assertIsInstance(finding[key], str)
                self.assertTrue(finding[key])
            self.assertIn(finding['level'], ('must', 'should'))
            self.assertIn(finding['path'], out)
            self.assertIn(finding['fix'], out)

    def test_calc_correct_and_wrong(self):
        facts = {
            'wait3': fact(27, '27'),
            'wait1': fact(8.17, '8'),
            'cut': fact(69.7, '70%', calc='1 - {{wait1}} / {{wait3}}'),
        }
        deck = one_slide({'id': 'n', 'type': 'statement',
                          'text': 'Cut the wait by {{cut}}.',
                          'notes': 'We cut the wait a lot.'},
                         {'minutes': None}, facts)
        deck.pop('minutes', None)
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, _, _ = run_lint(write_deck(tmp, deck, facts))
        self.assertEqual(code, 0)
        self.assertFalse([f for f in findings if 'calc' in f['path']], findings)

        facts['wait1'] = fact(9, '9')
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, _, _ = run_lint(write_deck(tmp, deck, facts))
        self.assertEqual(code, 1)
        self.assertTrue(any(f['level'] == 'must'
                            and f['path'] == 'facts.cut.calc' for f in findings))

    def test_chart_label_disagrees_is_must(self):
        deck = one_slide({
            'id': 'c', 'type': 'chart', 'title': 'Wait', 'source': 'Survey',
            'data': [{'label': 'A', 'value': 4.4, 'show': '94%'}],
            'notes': 'Wait is short now.'})
        facts = {'wait': fact(4.4, '4.4')}
        deck['sections'][0]['slides'][1]['data'][0]['value'] = '{{wait}}'
        with tempfile.TemporaryDirectory() as tmp:
            code, findings, _, _ = run_lint(write_deck(tmp, deck, facts))
        self.assertEqual(code, 1)
        hits = [f for f in findings if f['path'].endswith('.show')
                and f['slide'] == 'c']
        self.assertEqual([f['level'] for f in hits], ['must'])
        self.assertIn('4.4', hits[0]['problem'])
        self.assertIn('94%', hits[0]['problem'])

    def test_unreadable_decks_exit_2_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cases = [('missing folder', tmp / 'nope')]
            empty = tmp / 'empty'
            empty.mkdir()
            cases.append(('missing deck', empty))
            bad = tmp / 'bad'
            bad.mkdir()
            (bad / 'deck.json').write_text('{not json', encoding='utf-8')
            cases.append(('bad json', bad))
            arr = tmp / 'arr'
            arr.mkdir()
            (arr / 'deck.json').write_text('[]', encoding='utf-8')
            cases.append(('list deck', arr))
            badfacts = tmp / 'badfacts'
            badfacts.mkdir()
            (badfacts / 'deck.json').write_text(json.dumps(
                {'title': 'T', 'sections': [{'title': 'S', 'slides': []}]}),
                encoding='utf-8')
            (badfacts / 'facts.json').write_text('{"a":', encoding='utf-8')
            cases.append(('bad facts json', badfacts))
            listfacts = tmp / 'listfacts'
            listfacts.mkdir()
            (listfacts / 'deck.json').write_text(json.dumps(
                {'title': 'T', 'sections': [{'title': 'S', 'slides': []}]}),
                encoding='utf-8')
            (listfacts / 'facts.json').write_text('[]', encoding='utf-8')
            cases.append(('list facts', listfacts))
            for name, folder in cases:
                code, _, _, stderr = run_lint(folder)
                self.assertEqual(code, 2, f'{name}: {stderr}')
                self.assertNotIn('Traceback', stderr, name)
                self.assertTrue(stderr.strip(), name)


if __name__ == '__main__':
    unittest.main()
