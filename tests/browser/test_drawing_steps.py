"""A drawing on a picture slide may have its own steps: they appear in play, on a jump, on the way back and after a resize."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

ART = """KIT_ART.parts = (w, h) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Three dots">` +
  [1, 2, 3].map(n => `<circle class="fx" data-s="${n}" cx="${w * n / 4}" cy="${h / 2}" r="40"/>`).join('') + '</svg>';"""
DECK = {
    'title': 'Steps in a drawing', 'subtitle': 'Test', 'event': 'Testing', 'names': ['Ada'], 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'},
        {'id': 'pic', 'type': 'picture', 'title': 'Three dots come one by one', 'art': 'parts', 'notes': 'Look.'},
        {'id': 'end', 'type': 'statement', 'text': 'Done', 'notes': 'Bye.'}]}],
}
SHOWN = "document.querySelectorAll('.slide.on svg .fx.in').length"


class DrawingSteps(unittest.TestCase):
    def check(self, how, reduce_motion=False):
        with helpers.built(DECK, files={'custom.js': ART}) as html:
            with helpers.opened(html, reduce_motion=reduce_motion) as deck:
                how(deck.page)
                deck.page.wait_for_function('!KIT.state().playing', timeout=10000)
                self.assertEqual(deck.page.evaluate("document.querySelectorAll('.slide.on svg .fx').length"), 3)
                self.assertEqual(deck.page.evaluate(SHOWN), 3)

    def test_playing_shows_them_one_by_one(self):
        def how(page):
            page.evaluate("""() => { window.seen = []; KIT.show(1);
              const t = setInterval(() => { const n = %s; if (seen.at(-1) !== n) seen.push(n); if (n === 3) clearInterval(t); }, 20); }""" % SHOWN)
            page.wait_for_function('seen.at(-1) === 3', timeout=10000)
            seen = page.evaluate('seen')
            self.assertEqual(seen, sorted(seen))
            self.assertIn(1, seen)
            self.assertIn(2, seen)
        self.check(how)

    def test_jump_shows_all(self):
        self.check(lambda page: page.evaluate('KIT.show(1, {full: true})'))

    def test_back_shows_all(self):
        def how(page):
            page.evaluate('KIT.show(2, {full: true})')
            page.keyboard.press('ArrowLeft')
            page.wait_for_function('KIT.state().index === 1 || document.querySelector(".slide.on").id === "pic"', timeout=5000)
        self.check(how)

    def test_resize_keeps_them(self):
        def how(page):
            page.evaluate('KIT.show(1, {full: true})')
            page.set_viewport_size({'width': 1024, 'height': 768})
            page.wait_for_timeout(400)
        self.check(how)

    def test_less_motion_shows_all(self):
        self.check(lambda page: page.evaluate('KIT.show(1)'), reduce_motion=True)


if __name__ == '__main__':
    unittest.main()
