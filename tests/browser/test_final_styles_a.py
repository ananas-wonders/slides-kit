#!/usr/bin/env python3
"""Final round checks for lane styles-a: stage and control-room."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import build  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

LINES_JS = r"""
(el) => {
  const out = [];
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    if (!n.textContent.trim()) continue;
    const re = /\S+/g;
    let m;
    while ((m = re.exec(n.textContent))) {
      const rg = document.createRange();
      rg.setStart(n, m.index);
      rg.setEnd(n, m.index + m[0].length);
      const r = rg.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) continue;
      const tol = Math.max(2, r.height * .35);
      let line = out.find(l => Math.abs(l.top - r.top) < tol);
      if (!line) {
        line = {top: r.top, bottom: r.bottom, left: r.left, right: r.right, words: 0};
        out.push(line);
      }
      line.top = Math.min(line.top, r.top);
      line.bottom = Math.max(line.bottom, r.bottom);
      line.left = Math.min(line.left, r.left);
      line.right = Math.max(line.right, r.right);
      line.words += 1;
    }
  }
  out.sort((a, b) => a.top - b.top);
  return out;
}
"""


def write_deck(folder, deck, files=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, data in (files or {}).items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(data, encoding='utf-8')


def lum(hexcol):
    h = hexcol.lstrip('#')
    vals = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(vals[0]) + .7152 * f(vals[1]) + .0722 * f(vals[2])


def rgb_hex(text):
    nums = re.findall(r'[\d.]+', text)[:3]
    return '#' + ''.join(f'{int(round(float(v))):02x}' for v in nums)


class StylesATest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest('playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='styles-a-'))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.ctx = cls.browser.new_context(viewport={'width': 1920, 'height': 1080},
                                          reduced_motion='reduce')
        cls.pg = cls.ctx.new_page()
        cls.errs = []
        cls.pg.on('pageerror', lambda e: cls.errs.append(str(e)))

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def open(self, html):
        self.errs.clear()
        self.pg.goto(Path(html).resolve().as_uri())
        self.pg.wait_for_function('document.documentElement.dataset.ready')
        self.pg.wait_for_timeout(120)

    def show(self, sid, full=True):
        i = self.pg.evaluate("(sid)=>KIT.els.findIndex(e=>e.id===sid)", sid)
        self.assertGreaterEqual(i, 0, sid)
        self.pg.evaluate("([i,full])=>{KIT.show(i,{full:full});KIT.finish();}", [i, full])
        self.pg.wait_for_timeout(350)

    def rect(self, sel):
        return self.pg.evaluate("""(sel)=>{const e=document.querySelector(sel);
          const r=e.getBoundingClientRect();const c=getComputedStyle(e);
          return {l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height,
            fs:parseFloat(c.fontSize),lh:parseFloat(c.lineHeight),
            pt:parseFloat(c.paddingTop),pb:parseFloat(c.paddingBottom),
            bg:c.backgroundColor,color:c.color,cls:e.className};}""", sel)

    def lines(self, sel):
        return self.pg.evaluate("""([sel,js])=>{const f=new Function('el','return ('+js+')(el);');
          return f(document.querySelector(sel));}""", [sel, LINES_JS])

    def test_stage_arabic_quiz_vote_steps_and_brand_cover(self):
        logo = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" '
                'width="120" height="120"><circle cx="60" cy="44" r="24" fill="#FDBA74"/>'
                '<path d="M10 76L60 60l50 16-14 26H24z" fill="#FFFFFF"/></svg>')
        deck = {
            'title': 'القراءة صارت عادة', 'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
            'brand': {'accent': '#D9480F', 'logo': 'images/logo.svg',
                      'logo_dark': 'images/logo-light.svg', 'logo_alt': 'شعار',
                      'footer': 'مشروع تجريبي', 'logo_everywhere': True},
            'sections': [{'title': 'قسم', 'slides': [
                {'id': 'cover', 'type': 'cover',
                 'title': 'القراءة صارت عادة',
                 'subtitle': 'نتائج برنامج «قارئ الأسبوع» وقرار التوسّع في الفصل الثاني',
                 'left': 'مجلس الآباء والمعلمين، مدرسة الياسمين الابتدائية',
                 'right': '١٠ دقائق', 'notes': 'ملاحظة.'},
                {'id': 'vote', 'type': 'vote', 'title': 'أين نبدأ في الفصل الثاني؟',
                 'options': ['توسيع للصف الثاني', 'شراء ٤٠٠ كتاب', 'تدريب ٨ معلمات'],
                 'example': [2, 1, 1],
                 'verdict': 'أغلب الآراء تبدأ بتوسيع البرنامج للصف الثاني.',
                 'notes': 'ملاحظة.'},
                {'id': 'quiz', 'type': 'quiz',
                 'question': 'كم يحتاج أصيص الريحان الجديد من الماء؟',
                 'options': ['رشّة صغيرة كل ساعة', 'بلّل جيدًا ثم انتظر الجفاف',
                             'اتركه واقفًا في الماء دائمًا'], 'answer': 1, 'seconds': 0,
                 'why': 'الجذور تحتاج الهواء كما تحتاج الماء. بلّل جيدًا ثم اترك السنتيمتر العلوي يجف.',
                 'notes': 'ملاحظة.'},
                {'id': 'steps', 'type': 'steps', 'title': 'خمس خطوات للفصل الثاني',
                 'items': [{'when': i + 1, 'head': f'خطوة رقم {i + 1}',
                            'text': 'نص قصير يشرح الخطوة.'} for i in range(5)],
                 'source': 'تقرير برنامج «قارئ الأسبوع» — التوصيات', 'notes': 'ملاحظة.'},
            ]}],
        }
        f = self.tmp / 'stage-ar'
        write_deck(f, deck, {'images/logo.svg': logo, 'images/logo-light.svg': logo})
        self.open(build.build(f, 'stage', self.tmp / 'stage-ar.html'))
        self.show('cover')
        top = self.rect('.top')
        tl = self.rect('#tl')
        self.assertLessEqual(top['b'] + 16, tl['t'], f'cover line too close to timeline: {top} {tl}')
        hero = self.rect('.brand-logo-hero')
        self.assertLess(lum(rgb_hex(hero['bg'])), .15,
                        f'logo plate missing on dark brand ground: {hero}')
        self.show('vote')
        h2 = self.rect('#vote .h h2')
        ver = self.rect('#vote .verdict')
        self.assertGreaterEqual(h2['lh'] / h2['fs'], 1.4, f'Arabic vote title leading: {h2}')
        self.assertGreaterEqual(ver['t'] - h2['b'], 6, f'vote title and verdict too close: {h2} {ver}')
        vwin = self.rect('#vote .vo.win .vwin')
        self.assertGreaterEqual(vwin['lh'] / vwin['fs'], 1.25, f'winner label leading: {vwin}')
        self.assertGreaterEqual(vwin['pt'], 8, f'winner label padding: {vwin}')
        self.show('quiz')
        h2 = self.rect('#quiz .h h2')
        opts = self.rect('#quiz .opts')
        ans = self.rect('#quiz .ans')
        lis = self.pg.evaluate("""()=>[...document.querySelectorAll('#quiz .opts li')]
          .map(li=>{const r=li.getBoundingClientRect();return {t:r.top,b:r.bottom,h:r.height}});""")
        self.assertLessEqual(h2['b'] + 4, opts['t'], f'quiz question into options: {h2} {opts}')
        self.assertEqual(len(lis), 3)
        self.assertLess(max(x['h'] for x in lis) - min(x['h'] for x in lis), 3, f'quiz rows: {lis}')
        self.assertLessEqual(max(x['b'] for x in lis), ans['t'] + 2, f'options over explanation: {lis} {ans}')
        self.assertGreaterEqual(ans['pt'], 8, f'explanation top padding: {ans}')
        self.show('steps')
        cards = self.pg.evaluate("""()=>[...document.querySelectorAll('#steps .stp li')]
          .map(li=>{const r=li.getBoundingClientRect();return {l:r.left,t:r.top,r:r.right,b:r.bottom}});""")
        src = self.rect('#steps .src')
        tl = self.rect('#tl')
        self.assertLessEqual(max(x['b'] for x in cards) + 6, src['t'],
                             f'steps cards over source: {cards} {src}')
        self.assertLessEqual(src['b'] + 8, tl['t'], f'source into timeline: {src} {tl}')
        self.assertEqual(self.errs, [])

    def test_stage_compare_hi_unit_and_photo_cover(self):
        wide = (ROOT / 'tests/decks/types/images/wide.png').read_bytes()
        deck = {
            'title': 'Compare and photo', 'lang': 'en', 'locale': 'en-US',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cmp', 'type': 'compare', 'title': 'One summer apart',
                 'a': {'head': 'Summer 2026', 'value': '38', 'unit': '°C'},
                 'b': {'head': 'Summer 2027', 'value': '24', 'unit': '°C'},
                 'verdict': 'The canopy is the only change between the two summers.',
                 'source': 'Sample data: invented readings for this audit', 'notes': 'note'},
                {'id': 'photo', 'type': 'cover', 'title': 'A calmer weekly review',
                 'image': 'images/wide.png', 'image_alt': 'A room',
                 'subtitle': 'Five slide shapes', 'notes': 'note'},
            ]}],
        }
        f = self.tmp / 'stage-cmp'
        write_deck(f, deck, {'images/wide.png': wide})
        self.open(build.build(f, 'stage', self.tmp / 'stage-cmp.html'))
        self.show('cmp')
        cmp = self.pg.evaluate("""()=>{const s=document.getElementById('cmp');
          const sides=[...s.querySelectorAll('.side')].map(d=>{const c=getComputedStyle(d);
            const b=d.querySelector('.val b').getBoundingClientRect();
            const u=d.querySelector('.val span').getBoundingClientRect();
            return {hi:d.classList.contains('hi'),bg:c.backgroundColor,
              inline:d.classList.contains('unit-inline'),
              b:[b.left,b.top,b.right,b.bottom],u:[u.left,u.top,u.right,u.bottom]};});
          const rv=v=>{const d=document.createElement('div');d.style.color='var('+v+')';
            s.appendChild(d);const col=getComputedStyle(d).color;d.remove();return col;};
          return {sides,or:rv('--or'),ink:rv('--ink')};}""")
        hi = [x for x in cmp['sides'] if x['hi']]
        base = [x for x in cmp['sides'] if not x['hi']]
        self.assertEqual(len(hi), 1)
        self.assertEqual(len(base), 1)
        self.assertEqual(rgb_hex(hi[0]['bg']), rgb_hex(cmp['or']),
                         f'hi side not accent: {cmp}')
        self.assertEqual(rgb_hex(base[0]['bg']), rgb_hex(cmp['ink']),
                         f'base side not ink: {cmp}')
        for side in cmp['sides']:
            self.assertTrue(side['inline'], f'unit not beside number: {side}')
            self.assertLessEqual(side['b'][2], side['u'][0] + 1, f'unit overlaps number: {side}')
            self.assertLess(side['u'][1], side['b'][3], f'unit not on number row: {side}')
        src = self.rect('#cmp .src')
        tl = self.rect('#tl')
        self.assertLessEqual(src['b'] + 16, tl['t'], f'compare source too close to timeline: {src} {tl}')
        self.show('photo')
        lines = self.lines('#photo h1')
        self.assertEqual(len(lines), 2, f'photo cover title lines: {lines}')
        self.assertGreaterEqual(lines[-1]['words'], 2, f'photo cover title widow: {lines}')
        self.assertEqual(self.errs, [])

    def test_control_room_long_titles_and_cover_leading(self):
        long_title = ('What four years of gauges cannot tell us about the winter floods, '
                      'the old mill weir, the fish ladder and every farm that pumps downstream')
        deck = {
            'title': 'Titles', 'lang': 'en', 'locale': 'en-US',
            'sections': [{'title': 'Finding the route through a crowded town', 'slides': [
                {'id': 'long', 'type': 'points', 'title': long_title,
                 'items': [{'head': 'One', 'text': 'First point.'},
                           {'head': 'Two', 'text': 'Second point.'}], 'notes': 'note'},
                {'id': 'two', 'type': 'points',
                 'title': 'Six reasons the old route was harder to replace than anyone expected',
                 'items': [{'head': 'One', 'text': 'First point.'},
                           {'head': 'Two', 'text': 'Second point.'}], 'notes': 'note'},
                {'id': 'section', 'type': 'section',
                 'title': 'Finding the route through a crowded town', 'notes': 'note'},
            ]}],
        }
        deck2 = dict(deck, names=['Maya Haddad'])
        deck2['sections'] = [dict(deck['sections'][0], slides=[
            {'id': 'cover', 'type': 'cover', 'title': 'A calmer weekly review',
             'notes': 'note'},
        ] + deck['sections'][0]['slides'])]
        f = self.tmp / 'cr-titles'
        write_deck(f, deck2)
        self.open(build.build(f, 'control-room', self.tmp / 'cr-titles.html'))
        self.show('long')
        head = self.rect('#long .h')
        h2 = self.rect('#long .h h2')
        lines = self.lines('#long .h h2')
        self.assertGreaterEqual(len(lines), 3, f'long title lines: {lines}')
        self.assertGreaterEqual(h2['fs'], 44, f'long title too small: {h2}')
        self.assertLessEqual(h2['b'] + 8, head['b'], f'long title leaves header: {h2} {head}')
        self.show('two')
        lines = self.lines('#two .h h2')
        head = self.rect('#two .h')
        h2 = self.rect('#two .h h2')
        self.assertEqual(len(lines), 2, f'two-line title lines: {lines}')
        self.assertLessEqual(h2['b'] + 8, head['b'],
                             f'two-line title too close to header edge: {h2} {head}')
        self.show('cover')
        cover = self.rect('#cover h1')
        self.assertGreaterEqual(cover['lh'] / cover['fs'], 1.1, f'cover line height: {cover}')
        lines = self.lines('#cover h1')
        self.assertEqual(len(lines), 2, f'cover title lines: {lines}')
        self.assertGreaterEqual(lines[-1]['words'], 2, f'cover title widow: {lines}')
        self.show('section')
        sec = self.rect('#section h2')
        self.assertGreaterEqual(sec['lh'] / sec['fs'], 1.1, f'section line height: {sec}')
        lines = self.lines('#section h2')
        self.assertGreaterEqual(len(lines), 2, f'section lines: {lines}')
        for a, b in zip(lines, lines[1:]):
            self.assertGreaterEqual(b['top'] - a['top'], sec['lh'] - 1,
                                    f'section lines close: {lines}')
        self.assertEqual(self.errs, [])


    def test_rare_decks_sources_bars_and_three_option_quiz(self):
        rare = ROOT / 'tests/decks/rare'
        rare_ar = ROOT / 'tests/decks/rare-ar'
        out = self.tmp / 'rare-stage-ar.html'
        self.open(build.build(rare_ar, 'stage', out))
        for sid, sel in (('p6', '.pts li'), ('vote', '.vts .vo')):
            self.show(sid)
            boxes = self.pg.evaluate("""(sel)=>[...document.querySelectorAll('.slide.on '+sel)]
              .map(e=>{const r=e.getBoundingClientRect();return {t:r.top,b:r.bottom}})""", sel)
            src = self.rect('#' + sid + ' .src')
            tl = self.rect('#tl')
            self.assertLessEqual(max(x['b'] for x in boxes) + 6, src['t'],
                                 f'{sid} cards over source: {boxes} {src}')
            self.assertLessEqual(src['b'] + 8, tl['t'], f'{sid} source into timeline: {src} {tl}')
        self.show('quiz')
        ans = self.rect('#quiz .ans')
        opts = self.rect('#quiz .opts')
        src = self.rect('#quiz .src')
        self.assertLessEqual(opts['b'] + 4, ans['t'], f'quiz options over answer: {opts} {ans}')
        self.assertLessEqual(ans['b'] + 6, src['t'], f'quiz answer over source: {ans} {src}')
        self.show('thanks')
        top = self.rect('#thanks .top')
        src = self.rect('#thanks .src')
        self.assertLessEqual(top['b'] + 8, src['t'], f'thanks event over source: {top} {src}')
        self.assertLessEqual(src['b'] + 6, self.rect('#tl')['t'], 'thanks source into rail')
        self.show('compare')
        cmp = self.pg.evaluate("""()=>{const hi=document.querySelector('#compare .side.hi');
          const s=document.getElementById('compare');
          const d=document.createElement('div');d.style.color='var(--or)';
          s.appendChild(d);const or=getComputedStyle(d).color;d.remove();
          return {cls:hi.className, bg:getComputedStyle(hi).backgroundColor, or};}""")
        self.assertIn('side a', cmp['cls'])
        self.assertEqual(rgb_hex(cmp['bg']), rgb_hex(cmp['or']), f'hi a not accent: {cmp}')

        for deck, name in ((rare, 'rare'), (rare_ar, 'rare-ar')):
            out = self.tmp / f'{name}-cr.html'
            self.open(build.build(deck, 'control-room', out))
            self.show('thanks')
            src = self.rect('#thanks .src')
            art = self.rect('#thanks .art')
            names = self.rect('#thanks .names')
            overlap = not (src['r'] <= art['l'] + 2 or art['r'] <= src['l'] + 2
                           or src['b'] <= art['t'] + 2 or art['b'] <= src['t'] + 2)
            self.assertFalse(overlap, f'{name} thanks source over drawing: {src} {art}')
            self.assertLessEqual(names['b'] + 6, src['t'], f'{name} names over source: {names} {src}')
            self.show('vote')
            bars = self.pg.evaluate("""()=>[...document.querySelectorAll('.slide.on .vo.na .bar')]
              .map(e=>{const r=e.getBoundingClientRect();return {t:r.top,b:r.bottom,h:r.height}})""")
            self.assertEqual(len(bars), 4)
            self.assertLess(max(x['b'] for x in bars) - min(x['b'] for x in bars), 2,
                            f'{name} vote bars not on one height: {bars}')
            self.show('quiz')
            opts = self.pg.evaluate("""()=>{const o=document.querySelector('.slide.on .opts');
              return {cls:o.className, tops:[...o.querySelectorAll('li')].map(li=>li.getBoundingClientRect().top)};}""")
            self.assertIn('simple3', opts['cls'], f'{name} three simple options not one row: {opts}')
            self.assertLess(max(opts['tops']) - min(opts['tops']), 2, f'{name} quiz rows: {opts}')
        self.open(build.build(rare_ar, 'control-room', self.tmp / 'rare-ar-cr2.html'))
        self.show('list')
        head = self.rect('#list .cus h3')
        first = self.rect('#list .cus li')
        self.assertLessEqual(head['b'], first['t'] + 1, f'custom heading over list: {head} {first}')
        lh = self.pg.evaluate("""()=>{const li=document.querySelector('#list .cus li');
          const c=getComputedStyle(li);return parseFloat(c.lineHeight)/parseFloat(c.fontSize);}""")
        self.assertGreaterEqual(lh, 1.4, f'Arabic custom list leading: {lh}')
        self.assertEqual(self.errs, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
