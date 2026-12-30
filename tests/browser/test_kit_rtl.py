"""Joined-kit check: ticks, numbers, logos and clocks stay unmirrored in RTL."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True
STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']

LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 60" width="220" height="60">'
        '<rect x="4" y="10" width="34" height="40" fill="#0A6E5C"/>'
        '<circle cx="180" cy="30" r="24" fill="#D97800"/>'
        '<path d="M50 46V16h60v30H50z" fill="#0D2A2E"/></svg>')

CUSTOM_JS = """
KIT_ART.probe = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 600 400">`
  + `<path class="probe-tick" d="M80 180L140 240L300 70" fill="none"`
  + ` stroke="var(--ink)" stroke-width="18"/>`
  + `<text class="probe-num" x="380" y="160" font-size="96" font-weight="700"`
  + ` fill="var(--ink)">42</text>`
  + `<g class="probe-clock"><circle cx="150" cy="320" r="68" fill="none"`
  + ` stroke="var(--ink)" stroke-width="12"/>`
  + `<path class="probe-hand" d="M150 320H210" fill="none"`
  + ` stroke="var(--ink)" stroke-width="12"/></g>`
  + `<rect class="probe-logo-a" x="390" y="230" width="42" height="96" fill="var(--hi)"/>`
  + `<circle class="probe-logo-b" cx="530" cy="280" r="46" fill="var(--ink)"/>`
  + `</svg>`;
""".strip()

STYLE_TAG = ('.art,.brand-logo,.t-break .clock'
             '{background:#7f7f7f !important;}')


def deck_dict(rtl=False):
    d = {
        'title': 'RTL shapes',
        'subtitle': 'Ticks, numbers, logos and clocks',
        'event': 'Joined kit day',
        'names': ['Nora Whitfield'],
        'style': 'bureau',
        'lang': 'en',
        'dir': 'rtl' if rtl else 'ltr',
        'minutes': 3,
        'brand': {'accent': '#0A6E5C', 'logo': 'images/logo.svg',
                  'logo_alt': 'Halcyon', 'logo_everywhere': True, 'footer': 'Halcyon'},
        'sections': [
            {'title': 'First', 'speaker': 'Nora Whitfield', 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'Three minutes',
                 'notes': 'Cover note.'},
                {'id': 'statement', 'type': 'statement', 'text': 'Drawn shapes',
                 'art': 'probe', 'notes': 'Statement note.'},
                {'id': 'number', 'type': 'number', 'title': 'A number', 'number': '42',
                 'unit': '', 'text': 'A number text', 'notes': 'Number note.'},
                {'id': 'break', 'type': 'break', 'title': 'Break', 'minutes': 5,
                 'text': 'Come back soon.', 'notes': 'Break note.'},
            ]},
            {'title': 'Second', 'speaker': 'Nora Whitfield', 'slides': [
                {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you',
                 'text': 'Questions?', 'notes': 'Thanks note.'},
            ]},
        ],
    }
    return d


def det_js():
    return """(selector) => {
  const el = document.querySelector('.slide.on ' + selector);
  if (!el) return null;
  let det = 1;
  if (el.getScreenCTM) {
    const m = el.getScreenCTM();
    return m ? m.a * m.d - m.b * m.c : 1;
  }
  for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
    const t = getComputedStyle(e).transform;
    if (t && t !== 'none') {
      const m = new DOMMatrixReadOnly(t);
      det *= m.a * m.d - m.b * m.c;
    }
  }
  return det;
}"""


PROBE_JS = """() => {
  const art = document.querySelector('.slide.on .art svg');
  const tick = art.querySelector('.probe-tick');
  const hand = art.querySelector('.probe-hand');
  const mt = tick.getScreenCTM(), mh = hand.getScreenCTM();
  const t0 = tick.getPointAtLength(0).matrixTransform(mt);
  const t1 = tick.getPointAtLength(tick.getTotalLength()).matrixTransform(mt);
  const h0 = hand.getPointAtLength(0).matrixTransform(mh);
  const h1 = hand.getPointAtLength(hand.getTotalLength()).matrixTransform(mh);
  const box = s => {
    const r = art.querySelector(s).getBoundingClientRect();
    return {x: r.left + r.width / 2, y: r.top + r.height / 2};
  };
  const a = box('.probe-logo-a'), b = box('.probe-logo-b');
  const num = art.querySelector('.probe-num');
  const mn = num.getScreenCTM();
  return {tickDx: Math.sign(t1.x - t0.x), handDx: Math.sign(h1.x - h0.x),
          logoLeft: Math.sign(a.x - b.x), numDet: mn.a * mn.d - mn.b * mn.c};
}"""


def _closest(a, b):
    from PIL import ImageChops, ImageStat
    best = 1e9
    for dx in (-2, -1, 0, 1, 2):
        for dy in (-2, -1, 0, 1, 2):
            moved = ImageChops.offset(b, dx, dy)
            score = sum(ImageStat.Stat(ImageChops.difference(a, moved)).mean) / 3
            best = min(best, score)
    return best


def diff_score(first, second):
    from PIL import Image
    a = Image.open(io.BytesIO(first)).convert('RGB')
    b = Image.open(io.BytesIO(second)).convert('RGB')
    resized = a.size != b.size
    if resized:
        b = b.resize(a.size, Image.Resampling.LANCZOS)
    direct = _closest(a, b)
    flipped = b.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    mirror = _closest(a, flipped)
    return direct, mirror, resized


def capture(html, rtl):
    result = {}
    with helpers.opened(html, reduce_motion=True) as opened:
        page = opened.page
        page.add_style_tag(content=STYLE_TAG)

        def show(sid):
            idx = page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', sid)
            page.evaluate('(i) => KIT.show(i, {full: true})', idx)
            page.wait_for_timeout(160)

        def text_shot(selector):
            rect = page.locator(selector).first.evaluate(
                """(e) => { const r = document.createRange(); r.selectNodeContents(e);
                const b = r.getBoundingClientRect();
                return {x: Math.max(0, b.left - 3), y: Math.max(0, b.top - 3),
                        width: b.width + 6, height: b.height + 6}; }""")
            return page.screenshot(clip=rect)

        show('statement')
        result['probe'] = page.evaluate(PROBE_JS)
        result['art'] = page.locator('.slide.on .art svg').screenshot()
        result['art_det'] = page.evaluate(det_js(), '.art svg')
        show('cover')
        logo = page.locator('.slide.on .brand-logo').first
        result['logo'] = logo.screenshot()
        result['logo_det'] = page.evaluate(det_js(), '.brand-logo')
        show('number')
        result['number'] = text_shot('.slide.on .one .big b')
        result['number_det'] = page.evaluate(det_js(), '.one .big b')
        show('break')
        clock = page.locator('.slide.on .t-break .clock, .slide.on .brk .clock').first
        result['clock_text'] = clock.inner_text().strip()
        result['clock'] = text_shot('.slide.on .brk .clock')
        result['clock_det'] = page.evaluate(det_js(), '.brk .clock')
        # built-in art ticks and numerals on every slide, when a style has them
        ticks = []
        total = page.evaluate('KIT.els.length')
        for i in range(total):
            page.evaluate('(i) => KIT.show(i, {full: true})', i)
            page.wait_for_timeout(60)
            found = page.evaluate(
                "(() => { const out = [];"
                " for (const el of document.querySelectorAll('.slide.on .art .tick,"
                " .slide.on .art svg text')) {"
                "  const m = el.getScreenCTM();"
                "  if (m) out.push({cls: el.getAttribute('class') || el.tagName,"
                "   text: (el.textContent || '').trim(), det: m.a * m.d - m.b * m.c}); }"
                " return out; })()")
            for item in found:
                item['slide'] = page.evaluate('(i) => KIT.els[i].id', i)
            ticks.extend(found)
        result['builtin'] = ticks
        result['problems'] = page.evaluate('KIT.problems')
        result['errors'] = list(opened.errors)
    return result


def check_style(testcase, style):
    files = {'custom.js': CUSTOM_JS, 'images/logo.svg': LOGO}
    with helpers.built(deck_dict(False), files=files, style=style) as ltr_html:
        with helpers.built(deck_dict(True), files=files, style=style) as rtl_html:
            ltr = capture(ltr_html, False)
            rtl = capture(rtl_html, True)
    testcase.assertEqual(ltr['errors'], [], f'{style} LTR errors')
    testcase.assertEqual(rtl['errors'], [], f'{style} RTL errors')
    testcase.assertEqual(rtl['problems'], [], f'{style} RTL KIT.problems')
    for side, data in (('LTR', ltr), ('RTL', rtl)):
        testcase.assertEqual(data['probe']['tickDx'], 1, f'{style} {side}: tick mirrored')
        testcase.assertEqual(data['probe']['handDx'], 1, f'{style} {side}: clock hand mirrored')
        testcase.assertEqual(data['probe']['logoLeft'], -1,
                             f'{style} {side}: logo shapes mirrored')
        testcase.assertGreater(data['probe']['numDet'], 0,
                               f'{style} {side}: number mirrored')
        testcase.assertGreater(data['art_det'], 0, f'{style} {side}: art mirrored')
        testcase.assertGreater(data['logo_det'], 0, f'{style} {side}: brand logo mirrored')
        testcase.assertEqual(data['clock_text'], '5:00',
                             f'{style} {side}: clock text mirrored or wrong')
        testcase.assertGreater(data['clock_det'], 0, f'{style} {side}: clock mirrored')
        for item in data['builtin']:
            testcase.assertGreater(item['det'], 0,
                                   f'{style} {side}: built-in {item["cls"]} on '
                                   f'{item["slide"]} mirrored ({item["text"]!r})')
    for name, label in (('art', 'drawn art'), ('logo', 'brand logo'),
                        ('number', 'number'), ('clock', 'clock')):
        direct, mirror, resized = diff_score(ltr[name], rtl[name])
# SVG text picks up style RTL leading and fonts; the direct<mirror check still catches any flip.
        limit = 30.0 if resized else (20.0 if name in ('number', 'clock', 'art') else 6.0)
        testcase.assertLess(
            direct, mirror, f'{style}: {label} looks mirrored in RTL '
            f'(direct diff {direct:.2f}, flipped diff {mirror:.2f})')
        testcase.assertLess(direct, limit,
                            f'{style}: {label} changed in RTL '
                            f'(direct diff {direct:.2f}, flipped diff {mirror:.2f})')


def _make(style):
    def test(self):
        check_style(self, style)
    test.__name__ = f'test_shapes_stay_unmirrored_{style.replace("-", "_")}'
    test._slow = True
    return test


class RtlShapeTests(unittest.TestCase):
    pass


for _style in STYLES:
    setattr(RtlShapeTests, f'test_shapes_stay_unmirrored_{_style.replace("-", "_")}',
            _make(_style))


if __name__ == '__main__':
    unittest.main()
