import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True  # tests/run.py runs each test method in its own process

DECK = {
    'title': 'Helper check',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'Hello from the helper test.'},
        {'id': 'second', 'type': 'statement', 'text': 'Second slide.',
         'notes': 'Say the second line.'},
    ]}],
}


class HelperTests(unittest.TestCase):
    def test_built_deck_opens_shoots_presses_and_cleans_up(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
            saved = Path(d) / 'cover.png'
            with helpers.built(DECK) as html:
                html_path = html
                self.assertTrue(html.exists())
                with helpers.opened(html) as deck:
                    self.assertEqual(deck.state()['id'], 'cover')
                    png = deck.shot('cover', saved)
                    self.assertTrue(png.startswith(b'\x89PNG'))
                    self.assertEqual(saved.read_bytes(), png)
                    self.assertEqual(deck.errors, [])
                    deck.press('Space')
                    self.assertEqual(deck.state()['id'], 'second')
                    deck.press('ArrowLeft')
                    self.assertEqual(deck.state()['id'], 'cover')
            self.assertFalse(html_path.exists())
            self.assertFalse(html_path.parent.exists())

    def test_page_errors_are_collected(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            deck.page.evaluate("setTimeout(() => { throw new Error('helper boom') }, 0)")
            deck.page.wait_for_timeout(100)
            self.assertTrue(any('helper boom' in e for e in deck.errors), deck.errors)


if __name__ == '__main__':
    unittest.main()
