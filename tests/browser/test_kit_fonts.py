"""Joined-kit check: every text in a slide uses a font embedded in the page."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import helpers
import test_kit_deck as fixture

PARALLEL = True
STYLES = fixture.STYLES

MARK = """() => {
  document.querySelectorAll('[data-kit-font]').forEach(e => e.removeAttribute('data-kit-font'));
  const slide = document.querySelector('.slide.on');
  for (const e of slide.querySelectorAll('*')) {
    if (e.closest('script,style')) continue;
    const direct = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!direct) continue;
    const cs = getComputedStyle(e);
    const r = e.getBoundingClientRect();
    if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1)
      continue;
    e.setAttribute('data-kit-font', '1');
  }
  return document.querySelectorAll('.slide.on [data-kit-font]').length;
}"""


def family_matches(name, families):
    return any(name == fam or name.startswith(fam + ' ') or fam.startswith(name + ' ')
               for fam in families)


def check_style(testcase, style):
    deck = fixture.deck_dict(rtl=True)
    with helpers.built(deck, facts=fixture.FACTS, files=fixture.files(), style=style) as html, \
            helpers.opened(html) as opened:
        page = opened.page
        page_families = set(page.evaluate('Object.keys(window.KIT_LETTERS || {})'))
        testcase.assertTrue(page_families, f'{style}: window.KIT_LETTERS is empty')
        cdp = page.context.new_cdp_session(page)
        cdp.send('DOM.enable')
        cdp.send('CSS.enable')
        n = page.evaluate('KIT.els.length')
        problems = []
        for i in range(n):
            page.evaluate('(i) => KIT.show(i, {full: true})', i)
            page.wait_for_timeout(40)
            page.evaluate(MARK)
            doc = cdp.send('DOM.getDocument', {'depth': 1})
            found = cdp.send('DOM.querySelectorAll', {
                'nodeId': doc['root']['nodeId'],
                'selector': '.slide.on [data-kit-font]'})
            for node in found['nodeIds']:
                fonts = cdp.send('CSS.getPlatformFontsForNode', {'nodeId': node})['fonts']
                bad = [f for f in fonts
                       if not f.get('isCustomFont')
                       or not family_matches(f['familyName'], page_families)]
                if bad:
                    outer = cdp.send('DOM.getOuterHTML', {'nodeId': node})['outerHTML']
                    sid = page.evaluate('(i) => KIT.els[i].id', i)
                    problems.append((sid, [f['familyName'] for f in bad], outer[:160]))
        testcase.assertEqual(problems, [], f'{style}: text uses a font not from the page')
        testcase.assertEqual(opened.errors, [], f'{style}: page errors')


def _make(style):
    def test(self):
        check_style(self, style)
    test.__name__ = f'test_every_slide_text_uses_page_font_{style.replace("-", "_")}'
    test._slow = True
    return test


class PageFontTests(unittest.TestCase):
    pass


for _style in STYLES:
    setattr(PageFontTests, f'test_every_slide_text_uses_page_font_{_style.replace("-", "_")}',
            _make(_style))


if __name__ == '__main__':
    unittest.main()
