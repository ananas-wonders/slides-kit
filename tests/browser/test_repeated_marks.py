#!/usr/bin/env python3
"""A highlighted bar shows on every chart of a deck, not only on the first one.

Patterns and markers are shared by name, and the browser takes the first one in the page. When that one sits on a
hidden slide it can draw nothing, so the second highlighted bar would vanish.
"""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import helpers  # noqa: E402

STYLES = sorted(p.parent.name for p in helpers.KIT.glob('styles/*/style.css'))
VALUES = {'first': [30, 60], 'second': [30, 60], 'loss': [50, -40]}


def chart(name):
    return {'id': name, 'type': 'chart', 'title': name, 'source': 'Invented', 'notes': 'One two three four.',
            'data': [{'label': 'A', 'value': VALUES[name][0]}, {'label': 'B', 'value': VALUES[name][1], 'hi': True}]}


DECK = {'title': 'Marks', 'sections': [{'title': 'One', 'slides': [
    {'id': 'cover', 'type': 'cover', 'notes': 'One two three four.'}, *map(chart, VALUES)]}]}
MIDDLE = """id => { const r = [...document.getElementById(id).querySelectorAll('svg.cht rect')]
  .filter(e => e.getBoundingClientRect().height > 60).pop().getBoundingClientRect();
  return [r.left + r.width / 2, r.top + r.height / 2, r.left - 30]; }"""


class RepeatedMarks(unittest.TestCase):
    def test_every_highlighted_bar_is_painted(self):
        from PIL import Image
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for style in STYLES:
                with helpers.built(DECK, style=style) as html:
                    page = browser.new_page(viewport={'width': 1920, 'height': 1080})
                    page.goto(Path(html).resolve().as_uri())
                    page.wait_for_function('document.documentElement.dataset.ready')
                    for name in VALUES:
                        with self.subTest(style=style, chart=name):
                            page.evaluate('i => KIT.show(KIT.L.findIndex(s => s.id === i), {full: true})', name)
                            page.wait_for_timeout(1600)
                            x, y, beside = page.evaluate(MIDDLE, name)
                            shot = Image.open(io.BytesIO(page.screenshot())).convert('RGB')
                            ground = shot.getpixel((int(beside), int(y)))
                            patch = shot.crop((int(x) - 20, int(y) - 20, int(x) + 20, int(y) + 20))
                            far = sum(sum(abs(a - b) for a, b in zip(c, ground)) > 60 for c in patch.getdata())
                            self.assertGreater(far, 300, 'the highlighted bar is not painted')
                    page.close()
            browser.close()


if __name__ == '__main__':
    unittest.main()
