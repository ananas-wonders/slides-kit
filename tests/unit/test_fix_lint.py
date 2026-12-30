"""Kept tests for wave 3 fix lane lint: timing, numbers, schema, notes, open."""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from kit import languages, notes, numbers, schema, timing, words  # noqa: E402

PLANTED = ROOT / 'tests' / 'planted-numbers' / 'planted30'
OK_DIR = ROOT / 'tests' / 'planted-numbers' / 'ok'
EXAMPLES = ROOT / 'examples'
AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')


def run_lint(folder):
    with tempfile.TemporaryDirectory(prefix='slides-kit-fixlint-') as tmp:
        out = Path(tmp) / 'lint.json'
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / 'lint.py'), str(folder), '--json', str(out)],
            capture_output=True, text=True, timeout=60)
        findings = json.loads(out.read_text(encoding='utf-8')) if out.exists() else []
        return proc.returncode, findings, proc.stdout


def write_deck(folder, deck, facts=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False),
                                          encoding='utf-8')
    return folder


def one_slide(slide, extra=None, facts=None):
    deck = {
        'title': 'Test deck', 'style': 'bureau', 'lang': 'en',
        'notes_style': 'cues',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Hello and welcome.'},
            slide,
        ]}],
    }
    if extra:
        deck.update(extra)
    return deck


def fact(value, show=None, status='checked', source='Test source', **kw):
    out = {'value': value, 'show': show if show is not None else str(value),
           'source': source, 'status': status}
    out.update(kw)
    return out


def lint_slides(deck, facts=None):
    with tempfile.TemporaryDirectory(prefix='slides-kit-fixlint-deck-') as tmp:
        return run_lint(write_deck(Path(tmp) / 'deck', deck, facts))


class PlantedNumbersTest(unittest.TestCase):
    FACT_PLANTS = {
        'p23': 'facts.badshow.show', 'p24': 'facts.badcalc.calc',
        'p25': 'facts.uncheckedf.status', 'p26': 'facts.conflictf.status',
        'p28': 'facts.nosource.source',
    }

    def test_planted30_finds_29_of_30(self):
        code, findings, _ = run_lint(PLANTED)
        self.assertEqual(code, 1)
        found = []
        for n in range(1, 31):
            sid = f'p{n:02d}'
            path = self.FACT_PLANTS.get(sid)
            hit = any(f['slide'] == sid or (path and path in f['path'])
                      for f in findings)
            if hit:
                found.append(sid)
        self.assertGreaterEqual(len(found), 29,
                                f'missed: {sorted(set(f"p{n:02d}" for n in range(1, 31)) - set(found))}')

    def test_correct_decks_have_no_false_alarms(self):
        for folder in sorted(p for p in OK_DIR.iterdir() if p.is_dir()):
            code, findings, _ = run_lint(folder)
            self.assertEqual([f for f in findings if f['level'] == 'must'], [],
                             f'{folder.name}: {findings}')
            if folder.name != 'ok09-negbar':
                self.assertEqual(findings, [], f'{folder.name}: {findings}')
            else:
                for finding in findings:
                    self.assertIn(finding['path'],
                                  ('facts.neg.status', 'sections[0].slides[6]'),
                                  finding)
            self.assertEqual(code, 0, folder.name)

    def test_negative_and_scaled_numbers(self):
        cases = [('-8', 'en-US', -8), ('−8', 'en-US', -8),
                 ('\u061c-\u0668', 'ar-EG', -8), ('7 billion', 'en-US', 7e9),
                 ('7 Milliarden', 'de-DE', 7e9), ('7 milliards', 'fr-FR', 7e9),
                 ('7 milyon', 'tr-TR', 7e6), ('7 مليار', 'ar-EG', 7e9)]
        for text, locale, want in cases:
            candidates = numbers.token_candidates(text, locale)
            self.assertTrue(any(numbers.candidate_matches(c, want) for c in candidates),
                            f'{text!r} in {locale}: {candidates}')
        self.assertIn('latin', numbers.digit_systems('12 و٣٤'))


class LocaleTest(unittest.TestCase):
    def test_languages_one_locale(self):
        self.assertEqual(languages.locale_for({'lang': 'de'}), 'de-DE')
        self.assertEqual(languages.locale_for({'lang': 'ar'}), 'ar-EG')
        self.assertEqual(languages.locale_for({'lang': 'ar', 'digits': 'latin'}),
                         'ar-EG-u-nu-latn')
        self.assertEqual(languages.locale_for({'lang': 'ar', 'digits': 'arabic'}),
                         'ar-EG')
        self.assertEqual(languages.locale_for({'lang': 'ar', 'locale': 'en-US'}), 'en-US')
        self.assertEqual(languages.locale_for({}), 'en-US')
        self.assertEqual(languages.numbering_system({'lang': 'ar'}), 'arabic')
        self.assertEqual(languages.numbering_system(
            {'lang': 'ar', 'digits': 'latin'}), 'latin')

    def test_lint_uses_language_locale(self):
        facts = {'v': fact(1234.5, '1.234,5')}
        deck = one_slide({'id': 'n', 'type': 'number', 'title': 'N',
                          'number': '{{v}}', 'notes': 'Say the number.'},
                         {'lang': 'de'})
        code, findings, _ = lint_slides(deck, facts)
        self.assertEqual([f for f in findings if f['level'] == 'must'], [])
        self.assertEqual(code, 0)

    def test_arabic_without_dir_passes_lint(self):
        facts = {'v': fact(48, '٤٨')}
        deck = one_slide({'id': 'n', 'type': 'number', 'title': 'N',
                          'number': '{{v}}', 'notes': 'Say the number.'},
                         {'lang': 'ar'})
        code, findings, _ = lint_slides(deck, facts)
        self.assertFalse([f for f in findings if f['level'] == 'must'], findings)
        self.assertEqual(code, 0)

    def test_mixed_digits_is_should_with_places(self):
        deck = one_slide({'id': 'mix', 'type': 'statement',
                          'text': 'لدينا ١٢٣ مستخدمًا و456 زيارة.',
                          'notes': 'Say it.'}, {'lang': 'ar'})
        _, findings, _ = lint_slides(deck)
        hit = [f for f in findings if f['path'] == 'digits']
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]['level'], 'should')
        self.assertIn('mix', hit[0]['problem'])

    def test_build_writes_locale_and_plan(self):
        for digits, locale, time_re in (
                (None, 'ar-EG', r'[٠-٩]+:[٠-٩]{2}'),
                ('latin', 'ar-EG-u-nu-latn', r'[0-9]+:[0-9]{2}')):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                deck = {
                    'title': 'عنوان', 'lang': 'ar', 'minutes': 2,
                    'notes_style': 'cues',
                    'sections': [{'title': 'قسم', 'slides': [
                        {'id': 'cover', 'type': 'cover',
                         'notes': 'مرحبًا بالجميع في هذا العرض.'},
                        {'id': 'n', 'type': 'statement', 'text': 'نص قصير.',
                         'notes': 'قول قصير حول النص.'},
                    ]}],
                }
                if digits:
                    deck['digits'] = digits
                folder = write_deck(tmp / 'deck', deck)
                out = tmp / 'out' / 'deck.html'
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / 'build.py'), str(folder),
                     '-o', str(out)], capture_output=True, text=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                html = out.read_text(encoding='utf-8')
                match = re.search(
                    r'<script type="application/json" id="deck-source">(.*?)</script>',
                    html, re.S)
                data = json.loads(match.group(1))
                self.assertEqual(data['deck']['locale'], locale)
                self.assertEqual(data['deck']['dir'], 'rtl')
                self.assertNotIn('plan', data['deck'])
                self.assertEqual(data['plan']['full']['total'], 120)
                self.assertEqual(data['plan']['short']['total'], 120)
                self.assertEqual(set(data['plan']['full']['slides']), {'cover', 'n'})
                self.assertEqual(data['plan']['full']['slides'],
                                 {'cover': 60, 'n': 60})
                self.assertIn('deck.plan=source.plan', html)
                md = (out.parent / 'notes.md').read_text(encoding='utf-8')
                self.assertTrue(md.startswith('# ملاحظات المتحدث:'), md[:80])
                self.assertRegex(md, time_re)
                proc = subprocess.run(
                    [sys.executable, str(SCRIPTS / 'build.py'), str(folder),
                     '-o', str(out)], capture_output=True, text=True, timeout=120)
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


class TimingTest(unittest.TestCase):
    def test_examples_agree_between_lint_notes_and_plan(self):
        for folder in sorted(p for p in EXAMPLES.iterdir() if p.is_dir()):
            deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
            facts = json.loads((folder / 'facts.json').read_text(encoding='utf-8'))
            plan = timing.plan(deck, facts)
            minutes = plan['total_seconds'] / 60.0
            code, findings, out = run_lint(folder)
            self.assertEqual(code, 0, f'{folder.name}: {findings}')
            match = re.search(r'about ([\d.]+) minutes', out.translate(AR_DIGITS))
            self.assertIsNotNone(match, out)
            self.assertAlmostEqual(float(match.group(1)), minutes, delta=0.06)
            self.assertAlmostEqual(notes.talk_minutes(deck, facts), minutes, places=6)
            page = timing.page_plan(deck, facts)
            self.assertAlmostEqual(page['full']['total'], plan['full']['total'],
                                   delta=0.06)
            self.assertAlmostEqual(page['full']['total'], deck['minutes'] * 60,
                                   delta=0.06)
            self.assertAlmostEqual(
                sum(plan_row['planned'] for plan_row in plan['rows']),
                plan['full']['total'], places=6)
            md = notes.notes_md(deck, facts)
            total = f"{plan['full']['total'] / 60.0:.1f}"
            if str(deck.get('lang', '')).lower().startswith('ar'):
                total = total.replace('.', '\u066b')
            self.assertIn(languages.localize_digits(total, deck), md)
        opr = EXAMPLES / 'one-page-review'
        deck = json.loads((opr / 'deck.json').read_text(encoding='utf-8'))
        facts = json.loads((opr / 'facts.json').read_text(encoding='utf-8'))
        rows = timing.plan(deck, facts)['rows']
        index = next(i for i, r in enumerate(rows)
                     if r['slide'] and r['slide'].get('id') == 'break')
        row = rows[index]
        self.assertEqual(row['planned'], 180)
        seconds = int(round(row['planned']))
        clock = f'{seconds // 60}:{seconds % 60:02d}'
        running = int(round(sum(r['planned'] for r in rows[:index + 1])))
        run_clock = f'{running // 60}:{running % 60:02d}'
        md = notes.notes_md(deck, facts)
        self.assertIn(f'| 6 | Three minutes: write your own one page | '
                      f'{clock} | {run_clock} |', md)

    def test_notes_of_another_language_are_known_as_the_kits_own(self):
        from kit.notes import notes_md, notes_title_prefixes
        deck = {'title': 'T', 'sections': [{'title': 'S', 'slides': [
            {'id': 'a', 'type': 'cover', 'notes': 'Hello there.'}]}]}
        for lang in ('en', 'ar', 'de', 'tr'):
            first = notes_md({**deck, 'lang': lang}, {}).splitlines()[0]
            for now in ('en', 'ar', 'fr'):
                self.assertTrue(first.startswith(notes_title_prefixes({'lang': now})), (lang, now))
        self.assertFalse('# My own notes'.startswith(notes_title_prefixes({})))

    def test_notes_in_deck_language_and_digits(self):
        deck = {
            'title': 'T', 'lang': 'ar', 'minutes': 1, 'notes_style': 'cues',
            'sections': [{'title': 'قسم', 'speaker': 'ليلى',
                          'handover_line': 'إلى سامي.', 'slides': [
                              {'id': 'a', 'type': 'cover',
                               'notes': 'مرحبًا بالجميع هنا.', 'optional': True},
                              {'id': 'b', 'type': 'statement', 'text': 'نص.',
                               'notes': 'قول قصير حول النص.'},
                          ]}],
        }
        md = notes.notes_md(deck, {})
        self.assertTrue(md.startswith('# ملاحظات المتحدث: T'))
        self.assertIn('الخطة:', md)
        self.assertIn('| # | الشريحة | المخطط | التراكمي |', md)
        self.assertIn('المخطط ٠:٣٠', md)
        self.assertIn('يُستبعد عند التأخر', md)
        self.assertIn('إلى سامي.', md)
        deck['digits'] = 'latin'
        md = notes.notes_md(deck, {})
        self.assertIn('0:30', md)
        self.assertNotRegex(md, r'[٠-٩]')

    def test_speaker_split_uses_shared_time_model(self):
        deck = {
            'title': 'Split', 'style': 'bureau', 'lang': 'en', 'notes_style': 'cues',
            'sections': [
                {'title': 'One', 'speaker': 'Ana', 'slides': [
                    {'id': 'q', 'type': 'quiz', 'question': 'Q?',
                     'options': ['A', 'B'], 'answer': 0, 'why': 'Because.',
                     'seconds': 120, 'notes': 'Ask the quiz now.'},
                ]},
                {'title': 'Two', 'speaker': 'Bo', 'slides': [
                    {'id': 'p', 'type': 'break', 'title': 'Pause', 'minutes': 1,
                     'text': 'Stretch.', 'notes': 'One minute please.'},
                ]},
            ],
        }
        _, findings, _ = lint_slides(deck)
        hit = [f for f in findings if 'Speaking time is uneven' in f['problem']]
        self.assertEqual(len(hit), 1, findings)
        self.assertIn('Ana', hit[0]['problem'])
        self.assertIn('Bo', hit[0]['problem'])


class MissedFaultsTest(unittest.TestCase):
    def test_target_label_and_xlabel_musts(self):
        deck = one_slide({
            'id': 'c', 'type': 'chart', 'title': 'Chart', 'source': 'Study',
            'target': {'value': '{{wait}}', 'label': 'Goal 60'},
            'xlabels': [[2020, '2021'], [2024, '2024']],
            'series': [{'name': 'A', 'points': [[2020, '{{wait}}'], [2024, '{{wait}}']]}],
            'notes': 'Say the chart.',
        }, facts={'wait': fact(27)})
        _, findings, _ = lint_slides(deck, {'wait': fact(27)})
        target = [f for f in findings if f['path'].endswith('target.label')
                  and f['level'] == 'must']
        self.assertEqual(len(target), 1, findings)
        self.assertIn('60', target[0]['problem'])
        xlab = [f for f in findings if f['path'].endswith('xlabels[0][1]')]
        self.assertEqual([f['level'] for f in xlab], ['must'], findings)

    def test_small_numbers_one_should_per_slide(self):
        deck = {
            'title': 'Small', 'style': 'bureau', 'lang': 'en', 'notes_style': 'cues',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Hello and welcome.'},
                {'id': 'chart', 'type': 'chart', 'title': 'Bar', 'source': 'Log',
                 'data': [{'label': 'A', 'value': 11}, {'label': 'B', 'value': 5}],
                 'notes': 'Look at both bars.'},
                {'id': 'table', 'type': 'table', 'title': 'Cells', 'source': 'Log',
                 'columns': ['A', 'B'], 'rows': [[5, '7']],
                 'notes': 'Look at the table.'},
                {'id': 'formula', 'type': 'explore', 'title': 'Line', 'source': 'Model',
                 'x': {'min': 0, 'max': 10}, 'series': [{'name': 'L', 'expr': '5*x+2'}],
                 'say': 'At {x} it is {a}.', 'notes': 'Move the handle.'},
            ]}],
        }
        _, findings, _ = lint_slides(deck)
        for sid, numbers_wanted in (('chart', ('11', '5')), ('table', ('5', '7')),
                                    ('formula', ('5', '2'))):
            hits = [f for f in findings if f['slide'] == sid
                    and 'no fact behind' in f['problem']]
            self.assertEqual(len(hits), 1, f'{sid}: {hits}')
            for raw in numbers_wanted:
                self.assertIn(raw, hits[0]['problem'])

    def test_stacked_show_total(self):
        deck = one_slide({
            'id': 's', 'type': 'chart', 'title': 'Stack', 'source': 'Log',
            'stack': True, 'keys': ['A', 'B'],
            'data': [{'label': 'Row', 'values': [10, 20], 'show': '99'}],
            'lint_ok': ['10', '20', '99'], 'notes': 'Look at the total.',
        })
        _, findings, _ = lint_slides(deck)
        hits = [f for f in findings if f['path'].endswith('data[0].show')]
        self.assertEqual([f['level'] for f in hits], ['must'], findings)
        self.assertIn('30', hits[0]['problem'])

    def test_sample_fact_needs_label(self):
        facts = {'s': fact(99, status='sample')}
        unlabelled = one_slide({'id': 'a', 'type': 'statement',
                                'text': 'We counted {{s}} people.',
                                'notes': 'Say the count.'}, facts=facts)
        _, findings, _ = lint_slides(unlabelled, facts)
        self.assertTrue(any(f['slide'] == 'a' and 'sample fact' in f['problem']
                            for f in findings), findings)
        labelled = one_slide({'id': 'a', 'type': 'statement',
                              'text': 'We counted {{s}} people.',
                              'source': 'Sample data', 'notes': 'Say the count.'},
                             facts=facts)
        _, findings, _ = lint_slides(labelled, facts)
        self.assertFalse([f for f in findings if 'sample fact' in f['problem']], findings)

    def test_unit_repeated_in_say(self):
        deck = one_slide({
            'id': 'e', 'type': 'explore', 'title': 'Line', 'source': 'Model',
            'x': {'min': 0, 'max': 10}, 'series': [{'name': 'L', 'expr': 'x',
                                                    'unit': 'min'}],
            'say': 'It is {a} minutes.', 'notes': 'Move the handle.',
        })
        _, findings, _ = lint_slides(deck)
        hits = [f for f in findings if f['path'].endswith('.unit')]
        self.assertEqual(len(hits), 1, findings)
        self.assertEqual(hits[0]['level'], 'should')


class OpenAndWordsTest(unittest.TestCase):
    def test_open_md_gives_real_questions_first_and_given_together(self):
        deck = {
            'title': 'Open', 'open': [{'text': 'Why 5?', 'guess': '5'}],
            'sections': [{'title': 'S', 'slides': [
                {'id': 'a', 'type': 'statement', 'text': 'x'}]}],
        }
        facts = {
            'cost': fact(2, status='conflict', source='Report'),
            'old': fact(1, status='unchecked', source='Note'),
            'g1': fact(4, status='given', source='Memo'),
            'g2': fact(9, status='given', source='Survey', claim='Members'),
            'ok': fact(7),
        }
        text = notes.open_md(deck, facts)
        self.assertIn('1. I used: 5. Why 5?', text)
        self.assertIn('2. The sources disagree: 2 (source: Report). Right?', text)
        self.assertIn('3. Not checked yet: 1 (source: Note). Right?', text)
        self.assertIn('4. These figures come from your own files and were not '
                      'checked elsewhere:', text)
        lines = text.strip().splitlines()
        start = next(i for i, line in enumerate(lines)
                     if line.startswith('4. These figures come from your own files'))
        self.assertTrue(lines[start + 1].startswith('   - '))
        self.assertIn('4 (source: Memo)', lines[start + 1])
        self.assertIn('Members: 9 (source: Survey)', lines[start + 2])
        self.assertNotIn('Fact "g1"', text)
        self.assertNotIn('Fact "ok"', text)
        self.assertTrue(text.rstrip().endswith('Right?'))
        arabic = notes.open_md({**deck, 'lang': 'ar', 'dir': 'rtl'}, facts)
        for english in ('Please', 'Right?', 'source:', 'Not checked', 'These figures', 'I used'):
            self.assertNotIn(english, arabic)
        self.assertIn('المصدر: Report', arabic)
        self.assertNotIn('؟. ', notes.open_md({**deck, 'lang': 'ar', 'dir': 'rtl', 'open': ['أي رقم صحيح؟']}, {}))

    def test_word_rules_arabic(self):
        self.assertIsNone(words.placeholder('تصل الميزة الجديدة قريبًا إلى الجميع.', 'ar'))
        self.assertEqual(words.placeholder('قريبًا', 'ar'), 'قريبًا')
        self.assertEqual(words.placeholder('[قريبًا]', 'ar'), '[قريبًا]')
        found = numbers.find_numbers('بين ٢٥٠ و٥٠٠ مستخدم')
        self.assertEqual([item['value'] for item in found], [250, 500])
        found = numbers.find_numbers('لدينا ١٢٣ مستخدمًا و456 زيارة')
        self.assertEqual([item['value'] for item in found], [123, 456])


class SchemaTest(unittest.TestCase):
    def deck(self, slide):
        return {
            'title': 'Schema', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'},
                slide,
            ]}],
        }

    def test_quote_title_dots_image_let_pace_hi_digits(self):
        deck = self.deck({'id': 'q', 'type': 'quote', 'title': 'Less is more.',
                          'who': 'Someone', 'notes': 'Read it.'})
        self.assertEqual(schema.validate(deck, {}), [])
        deck = self.deck({'id': 'q', 'type': 'quote', 'who': 'Someone',
                          'notes': 'Read it.'})
        hit = [f for f in schema.validate(deck, {})
               if f['path'].endswith('.text') and f['level'] == 'must']
        self.assertTrue(hit)

        deck = self.deck({'id': 'c', 'type': 'chart', 'title': 'Chart',
                          'data': [{'label': 'A', 'value': 1}],
                          'notes': 'Say it.'})
        deck['sections'][0]['slides'].append({
            'id': 'e', 'type': 'explore', 'title': 'E', 'x': {'min': 0, 'max': 1},
            'series': [{'name': 'L', 'expr': 'x', 'dots': True}],
            'say': 'At {x} it is {a}.', 'notes': 'Try it.'})
        deck['sections'][0]['slides'].append({
            'id': 'cmp', 'type': 'compare', 'title': 'C', 'hi': 'none',
            'a': {'head': 'A', 'value': 1}, 'b': {'head': 'B', 'value': 2},
            'verdict': 'B.', 'notes': 'Look.'})
        self.assertEqual(schema.validate(deck, {}), [])

        deck['sections'][0]['slides'][1]['hi'] = 'c'
        self.assertTrue(any(f['path'].endswith('.hi') and f['level'] == 'must'
                            for f in schema.validate(deck, {})))
        deck['sections'][0]['slides'][1].pop('hi')

        slides = {s['id']: s for s in deck['sections'][0]['slides']}
        slides['cmp']['hi'] = 'c'
        self.assertTrue(any(f['path'].endswith('.hi') and f['level'] == 'must'
                            for f in schema.validate(deck, {})))
        slides['cmp']['hi'] = 'a'
        slides['e']['series'][0]['let'] = {'x': 'x'}
        self.assertTrue(any('let' in f['path'] and f['level'] == 'must'
                            for f in schema.validate(deck, {})))
        slides['e']['series'][0]['let'] = {'r': 'x/2'}
        self.assertEqual([f for f in schema.validate(deck, {})
                          if f['slide'] == 'e'], [])

        deck['sections'][0]['slides'][0]['pace'] = 0
        self.assertEqual(schema.validate(deck, {}), [])
        pace_schema = schema.deck_schema()['$defs']['slide']['oneOf'][0]['properties']['pace']
        self.assertIn('0 means no waiting', pace_schema.get('description', ''))
        variant = next(v for v in schema.deck_schema()['$defs']['slide']['oneOf']
                       if v['title'] == 'explore slide')
        self.assertEqual(
            variant['properties']['series']['items']['properties']['let']
            ['additionalProperties'], {'type': 'string'})

    def test_image_should_on_unsupported_types(self):
        deck = self.deck({'id': 'p', 'type': 'points', 'title': 'P',
                          'image': 'images/x.png', 'image_alt': 'X',
                          'items': [{'head': 'A'}, {'head': 'B'}],
                          'notes': 'Look.'})
        hit = [f for f in schema.validate(deck, {})
               if f['path'].endswith('.image') and f['level'] == 'should']
        self.assertEqual(len(hit), 1)
        for name in ('cover', 'statement', 'picture', 'thanks', 'quote', 'callouts'):
            self.assertIn(name, hit[0]['problem'] + ' ' + hit[0]['fix'])
        deck = self.deck({'id': 'p', 'type': 'picture', 'title': 'P',
                          'image': 'images/x.png', 'image_alt': 'X',
                          'notes': 'Look.'})
        self.assertFalse([f for f in schema.validate(deck, {})
                          if f['path'].endswith('.image')])

    def test_digits_and_locale_extensions(self):
        deck = self.deck({'id': 'c', 'type': 'cover', 'notes': 'Hello.'})
        deck['lang'] = 'ar'
        deck['digits'] = 'latin'
        self.assertEqual(schema.validate(deck, {}), [])
        deck['locale'] = 'ar-EG-u-nu-latn'
        self.assertEqual(schema.validate(deck, {}), [])
        deck['locale'] = 'ar-EG-u-nu-arab'
        self.assertEqual(schema.validate(deck, {}), [])
        deck['locale'] = 'ar-EG-u-nu-other'
        self.assertTrue(any(f['path'] == 'locale' and f['level'] == 'must'
                            for f in schema.validate(deck, {})))
        deck['locale'] = 'ar-EG'
        deck['digits'] = 'roman'
        self.assertTrue(any(f['path'] == 'digits' and f['level'] == 'must'
                            for f in schema.validate(deck, {})))

    def test_facts_in_python_notes_and_open(self):
        deck = {
            'title': 'Facts', 'sections': [{
                'title': 'Sec {{w}}', 'speaker': 'Speaker {{w}}',
                'handover_line': 'Over to {{w}}.', 'slides': [
                    {'id': 'a', 'type': 'statement', 'text': 'Value {{w}}',
                     'notes': 'Say {{w}}.'},
                ]}],
            'open': [{'text': 'Is {{w}} right?', 'guess': '{{w}}'}],
        }
        facts = {'w': fact(42), 'g': fact(7, status='given', source='File {{w}}',
                                          claim='Claim {{w}}')}
        md = notes.notes_md(deck, facts)
        self.assertIn('## Sec 42 (Speaker 42), planned', md)
        self.assertIn('Over to 42.', md)
        self.assertIn('- These figures come from your own files and were not checked elsewhere (1).', md)
        opened = notes.open_md(deck, facts)
        self.assertIn('Claim 42: 7 (source: File 42)', opened)
        self.assertNotIn('{{w}}', opened)

    def test_schema_notes_list_engine_lanes(self):
        note = ROOT / 'plan' / 'notes' / 'w1-schema.md'
        if not note.exists():
            self.skipTest('plan/ is not part of a public release tree')
        text = note.read_text(encoding='utf-8')
        for word in ('`charts`', '`types`', 'image_alt', 'xunit', 'series `unit`'):
            self.assertIn(word, text)


class FitTest(unittest.TestCase):
    def test_footer_and_title_that_cannot_fit(self):
        long_footer = ('A very long footer line that cannot fit on the slide '
                       'anywhere at all in any style')
        deck = one_slide({'id': 'n', 'type': 'statement', 'text': 'Point.',
                          'notes': 'Say the point.'},
                         {'brand': {'footer': long_footer}})
        _, findings, _ = lint_slides(deck)
        self.assertTrue(any(f['path'] == 'brand.footer' and f['level'] == 'should'
                            for f in findings), findings)
        short = one_slide({'id': 'n', 'type': 'statement', 'text': 'Point.',
                           'notes': 'Say the point.'},
                          {'brand': {'footer': 'Corner Shop'}})
        _, findings, _ = lint_slides(short)
        self.assertFalse([f for f in findings if f['path'] == 'brand.footer'])
        long_title = 'Ein sehr langer Titel ' * 10
        deck = one_slide({'id': 'n', 'type': 'statement', 'text': 'Point.',
                          'title': long_title, 'notes': 'Say the point.'},
                         {'lang': 'de'})
        _, findings, _ = lint_slides(deck)
        hits = [f for f in findings if 'cannot fit' in f['problem']]
        self.assertTrue(hits, findings)


if __name__ == '__main__':
    unittest.main()
