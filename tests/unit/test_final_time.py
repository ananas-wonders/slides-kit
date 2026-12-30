"""Tests for the one timing plan, notes/open wording and changes matching."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from kit import notes, timing  # noqa: E402


def _write(folder, deck, facts=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts or {}, ensure_ascii=False),
                                       encoding='utf-8')


def _clock(seconds):
    seconds = int(round(seconds))
    return f'{seconds // 60}:{seconds % 60:02d}'


class OnePlanTests(unittest.TestCase):
    def _deck(self):
        return {
            'title': 'Plan', 'notes_style': 'cues',
            'minutes': 6, 'short_minutes': 3,
            'sections': [
                {'title': 'A', 'minutes': 2, 'slides': [
                    {'id': f'a{i}', 'type': 'statement', 'text': f'A{i}'}
                    for i in range(1, 5)]},
                {'title': 'B', 'slides': [
                    {'id': 'b1', 'type': 'statement', 'text': 'B1'},
                    {'id': 'b2', 'type': 'statement', 'text': 'B2', 'optional': True},
                ]},
                {'title': 'C', 'slides': [
                    {'id': 'c1', 'type': 'statement', 'text': 'C1'}]},
            ],
        }

    def test_both_versions_scale_and_add_up(self):
        deck = self._deck()
        plan = timing.plan(deck, {})
        self.assertAlmostEqual(plan['total_seconds'], 345.0, places=6)
        self.assertAlmostEqual(plan['short_seconds'], 300.0, places=6)
        full, short = plan['full'], plan['short']
        self.assertAlmostEqual(full['total'], 360.0, places=6)
        self.assertAlmostEqual(short['total'], 180.0, places=6)
        self.assertAlmostEqual(sum(full['slides'].values()), full['total'], places=6)
        self.assertAlmostEqual(sum(short['slides'].values()), short['total'], places=6)
        self.assertAlmostEqual(sum(full['sections'].values()), full['total'], places=6)
        self.assertAlmostEqual(sum(short['sections'].values()), short['total'], places=6)
        self.assertEqual(set(short['slides']),
                         {'a1', 'a2', 'a3', 'a4', 'b1', 'c1', 'slide-5', 'slide-8'})
        self.assertNotIn('b2', short['slides'])
        self.assertAlmostEqual(full['sections'][0], 120.0, places=6)
        for ident in ('a1', 'a2', 'a3', 'a4'):
            self.assertAlmostEqual(full['slides'][ident], 30.0, places=6)
        self.assertAlmostEqual(short['sections'][0], 120.0, places=6)
        self.assertAlmostEqual(short['sections'][1], 30.0, places=6)
        self.assertAlmostEqual(short['sections'][2], 30.0, places=6)
        autos = [row for row in plan['rows'] if row['kind'] == 'auto']
        self.assertEqual(len(autos), 2)
        for row in autos:
            self.assertGreater(row['planned'], 0)
            self.assertGreater(row['running'], row['planned'])

    def test_breaks_keep_their_minutes_and_short_follows_the_full_plan(self):
        deck = {'minutes': 60, 'notes_style': 'cues', 'sections': [
            {'title': 'A', 'minutes': 10, 'slides': [
                {'id': 'a1', 'type': 'statement'},
                {'id': 'a2', 'type': 'points', 'optional': True}]},
            {'title': 'B', 'slides': [
                {'id': 'b1', 'type': 'chart'}, {'id': 'pause', 'type': 'break', 'minutes': 10},
                {'id': 'b2', 'type': 'vote'}]}]}
        full, short = (timing.plan(deck, {})[k] for k in ('full', 'short'))
        self.assertAlmostEqual(full['total'], 3600)
        self.assertAlmostEqual(full['slides']['pause'], 600)
        for ident, seconds in short['slides'].items():
            self.assertAlmostEqual(seconds, full['slides'][ident], msg=ident)
        self.assertAlmostEqual(short['total'], 3600 - full['slides']['a2'])
        short = timing.plan({**deck, 'short_minutes': 30}, {})['short']
        self.assertAlmostEqual(short['total'], 1800)
        self.assertAlmostEqual(short['slides']['pause'], 600)

    def test_notes_list_auto_section_slides_and_use_scaled_plan(self):
        deck = self._deck()
        plan = timing.plan(deck, {})
        md = notes.notes_md(deck, {})
        self.assertIn('about 6.0 minutes', md)
        self.assertIn('## A, planned 2:00, running 2:00', md)
        self.assertIn('## B, planned 2:33, running 4:33', md)
        self.assertIn('## C, planned 1:27, running 6:00', md)
        for section in plan['sections']:
            if not section['auto']:
                continue
            auto = section['auto']
            label = section['section']['title']
            line = (f"|  | Section title: {label} | {_clock(auto['planned'])} | "
                    f"{_clock(auto['running'])} |")
            self.assertIn(line, md)

    def test_page_plan_reads_the_same_numbers(self):
        deck = self._deck()
        plan = timing.plan(deck, {})
        page = timing.page_plan(deck, {})
        self.assertEqual(page['full']['slides'], plan['full']['slides'])
        self.assertEqual(page['short']['slides'], plan['short']['slides'])
        self.assertEqual(page['full']['total'], plan['full']['total'])
        self.assertTrue(page['full']['planned'])
        self.assertTrue(page['short']['planned'])

    def test_without_minutes_natural_times_stay(self):
        deck = self._deck()
        deck.pop('minutes')
        deck.pop('short_minutes')
        for section in deck['sections']:
            section.pop('minutes', None)
        plan = timing.plan(deck, {})
        page = timing.page_plan(deck, {})
        self.assertAlmostEqual(plan['full']['total'], plan['total_seconds'], places=6)
        self.assertAlmostEqual(plan['short']['total'], plan['short_seconds'], places=6)
        self.assertFalse(page['full']['planned'])
        self.assertFalse(page['short']['planned'])
        self.assertAlmostEqual(sum(plan['full']['slides'].values()),
                               plan['total_seconds'], places=6)


class ArabicNotesTests(unittest.TestCase):
    def _deck(self, **extra):
        deck = {
            'title': 'حديث', 'lang': 'ar', 'dir': 'rtl', 'notes_style': 'cues',
            'minutes': 2,
            'sections': [{'title': 'قسم', 'minutes': 2, 'slides': [
                {'id': 'cover', 'type': 'cover', 'title': 'عنوان',
                 'notes': 'ملاحظة قصيرة.'},
                {'id': 'n', 'type': 'statement', 'text': 'نص قصير.',
                 'notes': 'ملاحظة ثانية.'},
            ]}],
            'backup': [{'id': 'back', 'type': 'statement', 'title': 'احتياط',
                        'text': 'سطر.'}],
            'open': [{'text': 'هل العدد صحيح؟', 'guess': 'ثلاثة آلاف'}],
        }
        deck.update(extra)
        return deck

    def _facts(self, status='given'):
        return {
            'students_g3': {
                'value': 3250, 'show': '٣٬٢٥٠', 'status': status,
                'claim': 'عدد الطلاب', 'source': 'report-2026.md p1'},
        }

    def test_arabic_punctuation_and_untouched_identifiers(self):
        deck = self._deck()
        facts = self._facts()
        md = notes.notes_md(deck, facts)
        summary = md.splitlines()[2]
        self.assertIn('، ', summary)
        self.assertIn('٢٫٠', summary)
        self.assertNotIn(', ', summary)
        unsure = notes.notes_md(deck, self._facts('unchecked'))
        self.assertIn('students_g3', unsure)
        self.assertIn('report-2026.md p1', unsure)
        self.assertIn('### B1.', md)
        opened = notes.open_md(deck, facts)
        self.assertIn('١. ', opened)
        self.assertIn('٢. ', opened)
        self.assertIn('   - ', opened)

    def test_latin_digits_have_no_arabic_digits(self):
        deck = self._deck(digits='latin')
        md = notes.notes_md(deck, self._facts())
        opened = notes.open_md(deck, self._facts())
        self.assertFalse(re.search(r'[\u0660-\u0669\u06f0-\u06f9]', md))
        self.assertFalse(re.search(r'[\u0660-\u0669\u06f0-\u06f9]', opened))
        self.assertIn('2 = 4,900', opened)
        self.assertIn('1. ', opened)
        self.assertIn('2. ', opened)
        self.assertIn('students_g3', notes.notes_md(deck, self._facts('unchecked')))
        self.assertIn('   - ', opened)

    def test_plain_numbers_are_grouped_as_on_the_slide(self):
        facts = {'trips': {'value': 182000, 'claim': 'Trips', 'status': 'given'},
                 'year': {'value': 2031}, 'code': {'value': 90210, 'show': '90210'},
                 'text': {'value': '123456'}}
        deck = {'title': 'T', 'lang': 'de', 'sections': [{'title': 'A', 'slides': [
            {'id': 'a', 'type': 'statement', 'text': 'x',
             'notes': '{{trips}} {{year}} {{code}} {{text}}'}]}]}
        self.assertIn('182.000 2031 90210 123456', notes.notes_md(deck, facts))
        self.assertIn('182.000', notes.open_md(deck, facts))
        self.assertNotIn('show', facts['trips'])

    def test_open_given_facts_one_per_line(self):
        deck = self._deck(lang='en', dir='ltr')
        facts = {
            'a': {'value': 4, 'show': '4', 'status': 'given', 'source': 'Memo'},
            'b': {'value': 9, 'show': '9', 'status': 'given', 'source': 'Survey',
                  'claim': 'Members'},
        }
        opened = notes.open_md(deck, facts).splitlines()
        start = next(i for i, line in enumerate(opened)
                     if line.startswith('2. These figures come from your own files'))
        self.assertEqual(opened[start + 1], '   - 4 (source: Memo)')
        self.assertEqual(opened[start + 2], '   - Members: 9 (source: Survey)')
        self.assertEqual(opened[start + 3], '   Right?')


class ChangesByTextTests(unittest.TestCase):
    def _run(self, old, new):
        with tempfile.TemporaryDirectory(prefix='final-time-') as tmp:
            base = Path(tmp)
            _write(base / 'old', old)
            _write(base / 'new', new)
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / 'changes.py'),
                 str(base / 'old'), str(base / 'new'), '--md'],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc.stdout

    def test_inserted_question_and_open_point_are_matched_by_text(self):
        def deck(qa, open_points):
            return {
                'title': 'T', 'sections': [{'title': 'S', 'slides': [
                    {'id': 'a', 'type': 'statement', 'text': 'x'}]}],
                'qa': qa, 'open': open_points,
            }
        old = deck(
            [{'q': 'One?', 'a': '1'}, {'q': 'Two?', 'a': '2'},
             {'q': 'Three?', 'a': '3'}],
            ['First point', {'text': 'Second point', 'guess': 'g', 'slide': 'a'},
             'Third point'])
        new = deck(
            [{'q': 'One?', 'a': '1'}, {'q': 'New?', 'a': 'n'},
             {'q': 'Two?', 'a': '2'}, {'q': 'Three?', 'a': '3 changed'}],
            ['First point', {'text': 'Inserted point', 'guess': 'i'},
             {'text': 'Second point', 'guess': 'g2', 'slide': 'a'},
             'Third point'])
        out = self._run(old, new)
        self.assertIn('## Questions and answers', out)
        self.assertEqual(out.count('**Added**: "New?"'), 1)
        self.assertIn('**Changed**: "Three?": "3" -> "3 changed"', out)
        self.assertNotIn('"One?"', out)
        self.assertNotIn('"Two?"', out)
        self.assertIn('**Added**: "Inserted point"', out)
        self.assertIn('**Changed**: "Second point": guess: "g" -> "g2"', out)
        self.assertNotIn('"First point"', out)
        self.assertNotIn('"Third point"', out)


if __name__ == '__main__':
    unittest.main()
