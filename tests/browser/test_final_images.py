"""Final fix browser tests: viewBox-only SVG logos and pictures have a real size."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

from kit import page  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
VIEWPORTS = ((1920, 1080), (1366, 768), (1024, 768))
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="8" fill="#0A6E5C"/></svg>')
PICTURE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180">'
           '<rect width="320" height="180" fill="#DCE6F0"/>'
           '<circle cx="160" cy="90" r="50" fill="#0A6E5C"/></svg>')

MEASURE_JS = r"""
() => {
  const box = el => {
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {w: r.width, h: r.height};
  };
  const slide = document.querySelector('.slide.on');
  const hero = slide.querySelector('.brand-logo-hero');
  const mini = slide.querySelector('.brand-logo-mini');
  const logo = slide.querySelector('.brand-logo img');
  const pics = [...slide.querySelectorAll('img:not(.brand-img)')].map(img => ({
    box: box(img), nw: img.naturalWidth, nh: img.naturalHeight, ok: img.complete,
  }));
  return {
    hero: box(hero), mini: box(mini), logo: box(logo),
    logoNw: logo ? logo.naturalWidth : 0,
    logoNh: logo ? logo.naturalHeight : 0,
    pics,
  };
}
"""


class ViewBoxSvgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='final-images-'))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def open_html(self, html):
        page_obj = self.browser.new_page(viewport={'width': 1920, 'height': 1080},
                                        reduced_motion='reduce')
        errors = []
        page_obj.on('pageerror', lambda e: errors.append(str(e)))
        page_obj.on('console', lambda m: errors.append(m.text)
                    if m.type == 'error' else None)
        page_obj.goto(Path(html).resolve().as_uri())
        page_obj.wait_for_function('document.documentElement.dataset.ready',
                                   timeout=20000)
        page_obj.wait_for_timeout(80)
        return page_obj, errors

    def test_viewbox_only_logo_and_picture_are_visible_in_every_style(self):
        folder = self.tmp / 'deck'
        (folder / 'images').mkdir(parents=True)
        (folder / 'images' / 'logo.svg').write_text(LOGO, encoding='utf-8')
        (folder / 'images' / 'pic.svg').write_text(PICTURE, encoding='utf-8')
        deck = {
            'title': 'ViewBox test',
            'brand': {'logo': 'images/logo.svg', 'logo_alt': 'Test logo',
                      'logo_everywhere': True},
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'A short note.'},
                {'id': 'pic', 'type': 'picture', 'title': 'The diagram',
                 'say': 'A small diagram.', 'image': 'images/pic.svg',
                 'image_alt': 'A blue shape on a pale ground',
                 'notes': 'Show the diagram.'},
            ]}],
        }
        (folder / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
        for style in STYLES:
            out = self.tmp / f'deck-{style}.html'
            page.build(folder, style, out)
            page_obj, errors = self.open_html(out)
            try:
                for width, height in VIEWPORTS:
                    page_obj.set_viewport_size({'width': width, 'height': height})
                    page_obj.wait_for_timeout(30)
                    page_obj.evaluate("KIT.show(KIT.els.findIndex(e => e.id === 'cover'),"
                                      "{full: true})")
                    page_obj.wait_for_timeout(60)
                    cover = page_obj.evaluate(MEASURE_JS)
                    label = f'{style}/{width}x{height}/cover'
                    self.assertTrue(cover['hero'], label)
                    self.assertGreater(cover['hero']['w'], 0, label)
                    self.assertGreater(cover['hero']['h'], 0, label)
                    self.assertTrue(cover['logo'], label)
                    self.assertGreater(cover['logo']['w'], 0, label)
                    self.assertGreater(cover['logo']['h'], 0, label)
                    self.assertGreater(cover['logoNw'], 0, label)
                    self.assertGreater(cover['logoNh'], 0, label)

                    page_obj.evaluate("KIT.show(KIT.els.findIndex(e => e.id === 'pic'),"
                                      "{full: true})")
                    page_obj.wait_for_timeout(60)
                    pic = page_obj.evaluate(MEASURE_JS)
                    label = f'{style}/{width}x{height}/pic'
                    self.assertTrue(pic['mini'], label)
                    self.assertGreater(pic['mini']['w'], 0, label)
                    self.assertGreater(pic['mini']['h'], 0, label)
                    self.assertGreater(pic['logoNw'], 0, label)
                    self.assertGreater(pic['logoNh'], 0, label)
                    self.assertTrue(pic['pics'], label)
                    shown = [p for p in pic['pics'] if p['ok'] and p['nw'] > 0]
                    self.assertTrue(shown, label)
                    self.assertGreater(shown[0]['box']['w'], 0, label)
                    self.assertGreater(shown[0]['box']['h'], 0, label)
                self.assertEqual(errors, [], style)
            finally:
                page_obj.close()


if __name__ == '__main__':
    unittest.main()
