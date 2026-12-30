import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
DECKS = ([p for p in sorted((KIT / 'examples').iterdir()) if p.is_dir()]
         + [KIT / 'tests' / 'stress'])
STYLES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
PARALLEL = True  # tests/run.py runs each play in its own process


def _make_test(deck_dir, style):
    deck_name = deck_dir.name

    def test(self):
        code, findings = helpers.play(deck_dir, style, timeout=300)
        lines = '\n'.join(
            f"  [{f['level']} {f['slide']}] {f['problem']}" for f in findings[:8])
        self.assertEqual(findings, [], f'{deck_name} in {style} has findings:\n{lines}')
        self.assertEqual(code, 0, f'{deck_name} in {style} exited {code}')

    method = 'test_' + deck_name.replace('-', '_') + '_' + style
    test.__name__ = method
    test._play_deck = deck_name
    test._play_style = style
    test._quick_play = deck_name == 'water-week'
    return method, test


class ExamplePlays(unittest.TestCase):
    pass


for _deck in DECKS:
    for _style in STYLES:
        _name, _fn = _make_test(_deck, _style)
        setattr(ExamplePlays, _name, _fn)


if __name__ == '__main__':
    unittest.main()
