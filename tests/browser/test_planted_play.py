import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True  # tests/run.py runs each test method in its own process

KIT = helpers.KIT

# (name, level, slide, text) that tests/planted-play must report
PLANTED = [
    ('small text', 'should', 'tiny', '"This line is far too small" is 14'),
    ('pale text', 'must', 'pale', '"This line is far too pale" is hard'),
    ('overlap', 'must', 'clash', 'sit on top of each other'),
    ('text off the slide', 'must', 'out', '"This line leaves the slide" runs off'),
    ('missing drawing', 'must', 'noart', 'art "doesNotExist"'),
    ('broken picture', 'must', 'net', 'A picture did not load'),
    ('internet request', 'must', '-', 'asks the internet'),
    ('stored data', 'must', '-', 'stores something between runs'),
    ('heading that cannot fit', 'must', 'long', 'does not fit even at the smallest size'),
]


class PlantedPlayTests(unittest.TestCase):
    def test_planted_breakage_is_found_with_levels(self):
        code, findings = helpers.play(KIT / 'tests' / 'planted-play', 'bureau')
        self.assertEqual(code, 1, 'rehearse must exit 1 when planted musts are present')
        missing = []
        for name, level, slide, text in PLANTED:
            hit = any(f['level'] == level and f['slide'] == slide and text in f['problem']
                      for f in findings)
            if not hit:
                missing.append(f'{name}: wanted {level} [{slide}] containing {text!r}')
        self.assertEqual(missing, [], 'missing planted findings:\n' + '\n'.join(missing))


if __name__ == '__main__':
    unittest.main()
