import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
DECKS = KIT / 'tests' / 'decks'

# (name, level, slide, text) that tests/planted-words must report
PLANTED = [
    ('number without a fact', 'should', 'nofact', '"37%" has no fact'),
    ('long dash', 'should', 'nofact', 'Long dash'),
    ('fact typed by hand', 'should', 'byhand', '"55%" is typed by hand'),
    ('number without source line', 'should', 'byhand', 'This slide shows numbers'),
    ('fact without source', 'must', '-', 'Fact "share" has no source'),
    ('unchecked fact', 'should', '-', 'Fact "old" has not been checked'),
    ('missing fact', 'must', 'missing', '{{nothere}}'),
    ('longest answer', 'should', 'tell', 'The right answer is clearly the longest'),
    ('answer out of range', 'must', 'range', '"answer"'),
    ('no notes', 'should', 'nonotes', 'No speaker notes'),
    ('one item', 'must', 'nonotes', 'takes 2 to 6 items'),
    ('unknown icon', 'must', 'nonotes', 'icon called "unicorn"'),
    ('cheesy line', 'should', 'cheesy', 'Sounds like'),
    ('unknown type', 'must', 'typo', 'Unknown slide type'),
    ('same id', 'must', 'cover', 'Two slides share'),
    ('placeholder name', 'must', 'cover', 'Placeholder'),
    ('too short', 'should', '-', 'minute slot'),
]


class LintTests(unittest.TestCase):
    def test_examples_are_clean(self):
        for folder in sorted(p for p in (KIT / 'examples').iterdir() if p.is_dir()):
            code, findings = helpers.lint(folder)
            lines = '\n'.join(f"  [{f['level']} {f['slide']}] {f['problem']}" for f in findings)
            self.assertEqual(findings, [], f'{folder.name} has findings:\n{lines}')
            self.assertEqual(code, 0, f'{folder.name} lint exited {code}')

    def test_planted_words_are_found_with_levels(self):
        code, findings = helpers.lint(KIT / 'tests' / 'planted-words')
        self.assertEqual(code, 1, 'lint must exit 1 when a planted must is present')
        missing = []
        for name, level, slide, text in PLANTED:
            hit = any(f['level'] == level and f['slide'] == slide and text in f['problem']
                      for f in findings)
            if not hit:
                missing.append(f'{name}: wanted {level} [{slide}] containing {text!r}')
        self.assertEqual(missing, [], 'missing planted findings:\n' + '\n'.join(missing))

    def test_fixture_decks_lint_without_must(self):
        for name in ('charts', 'arabic', 'everything'):
            code, findings = helpers.lint(DECKS / name)
            musts = [f for f in findings if f['level'] == 'must']
            self.assertEqual(musts, [], f'{name} fixture has must lint findings: {musts}')
            self.assertEqual(code, 0, f'{name} fixture lint exited {code}')

    def test_exit_code_follows_level(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
            should_only = Path(d) / 'should'
            should_only.mkdir()
            deck = {'title': 'Should only', 'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'}]}]}
            (should_only / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
            code, findings = helpers.lint(should_only)
            self.assertEqual(code, 0, f'should-only deck exited {code}: {findings}')
            self.assertTrue(any(f['level'] == 'should' for f in findings))
            self.assertFalse(any(f['level'] == 'must' for f in findings))

            has_must = Path(d) / 'must'
            has_must.mkdir()
            deck['sections'][0]['slides'][0] = {
                'id': 'cover', 'type': 'statement', 'text': 'TBD', 'notes': 'Hello there.'}
            (has_must / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
            code, findings = helpers.lint(has_must)
            self.assertEqual(code, 1, f'must deck exited {code}: {findings}')
            self.assertTrue(any(f['level'] == 'must' for f in findings))


if __name__ == '__main__':
    unittest.main()
