#!/usr/bin/env python3
"""Browser tests for the Stage style: tokens, brand colour, vote, compare, quiz, RTL and motion."""
import json, re, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import build  # noqa: E402
from kit import brand as brandkit  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

REQ_TOKENS = ['--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi', '--bar', '--panel',
              '--focus', '--c1', '--c2', '--c3', '--c4', '--ct1', '--ct2', '--ct3', '--ct4']

BRANDS = {
    'none': '',
    'purple': '#stage{--brand:#7B2CBF;--brand-ink:#7B2CBF;--brand-lit:#C9A0F0;--brand-on:#FFFFFF}',
    'yellow': '#stage{--brand:#F4D35E;--brand-ink:#705300;--brand-lit:#F4D35E;--brand-on:#0B0A09}',
    'green': '#stage{--brand:#0A6E5C;--brand-ink:#0A6E5C;--brand-lit:#4FD1B0;--brand-on:#FFFFFF}',
}


def write_deck(folder, deck, css='', js='', facts=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts or {}, ensure_ascii=False), encoding='utf-8')
    if css:
        (folder / 'custom.css').write_text(css, encoding='utf-8')
    if js:
        (folder / 'custom.js').write_text(js, encoding='utf-8')


def lum(hexcol):
    h = hexcol.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def rgb(triple):
    return '#%02x%02x%02x' % tuple(int(x) for x in triple)


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def parse_rgb(s):
    nums = re.findall(r'[\d.]+', s)[:3]
    n = [int(round(float(x) * (255 if s.startswith('color(') else 1))) for x in nums]
    return rgb(n)

def wt(v):
    return 900 if v >= 100 else 700 if v <= 50 else round(700 + (v - 50) * 4)


class StageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest('playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='stage-test-'))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.ctx = cls.browser.new_context(viewport={'width': 1920, 'height': 1080}, reduced_motion='reduce')
        cls.pg = cls.ctx.new_page()
        cls.errs = []
        cls.pg.on('pageerror', lambda e: cls.errs.append(str(e)))
        cls.pg.on('console', lambda m: m.type == 'error' and cls.errs.append(m.text))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, html):
        self.errs.clear()
        self.pg.goto(Path(html).resolve().as_uri())
        self.pg.wait_for_function('document.documentElement.dataset.ready')
        self.pg.wait_for_timeout(120)

    def show(self, sid, full=True, reveal=False):
        i = self.pg.evaluate(f"KIT.els.findIndex(e=>e.id==='{sid}')")
        self.assertGreaterEqual(i, 0)
        self.pg.evaluate(f"KIT.show({i},{'{full:true}' if full else ''})")
        self.pg.wait_for_timeout(400)
        self.pg.evaluate(f"KIT.finish()")
        self.pg.wait_for_timeout(250)
        if reveal:
            self.pg.evaluate("KIT.next()")
            self.pg.wait_for_timeout(120)
        return i

    def resolve(self, sel, var):
        return self.pg.evaluate("""([sel,v])=>{
          const el=document.querySelector(sel); const d=document.createElement('div');
          d.style.color='var('+v+')'; d.style.position='absolute'; d.style.visibility='hidden';
          el.appendChild(d); const c=getComputedStyle(d).color; d.remove(); return c;
        }""", [sel, var])

    def test_01_tokens_and_no_hardcoded_highlight(self):
        css = (ROOT / 'styles/stage/style.css').read_text(encoding='utf-8')
        js = (ROOT / 'styles/stage/style.js').read_text(encoding='utf-8')
        for t in REQ_TOKENS:
            self.assertIn(t, css, f'{t} is not defined in style.css')
        self.assertNotRegex(js, r'#[0-9a-fA-F]{3,8}', 'style.js must not hardcode colours')
        self.assertEqual(len(re.findall(r'#FF5A1F', css, re.I)), 1, 'the orange belongs only in --or')
        for m in re.finditer(r'#FF5A1F', css, re.I):
            self.assertIn('var(--brand,', css[max(0, m.start() - 16):m.start()])
        self.assertLessEqual(len(re.findall(r'#D63C00', css, re.I)), 1)
        for m in re.finditer(r'#D63C00', css, re.I):
            self.assertIn('var(--brand-ink,', css[max(0, m.start() - 16):m.start()])
        deck = {'title': 'Tokens', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'], 'example': [2, 1], 'verdict': 'A wins.', 'notes': 'note'},
        ]}]}
        f = self.tmp / 'tokens'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'tokens.html'))
        vals = self.pg.evaluate("""(names)=>names.map(n=>getComputedStyle(document.getElementById('stage')).getPropertyValue(n).trim())""", REQ_TOKENS)
        for n, v in zip(REQ_TOKENS, vals):
            self.assertTrue(v, f'{n} is empty')
        self.assertEqual(self.errs, [])

    def test_02_grounds_contrast_focus_and_tokens(self):
        f = self.tmp / 'grounds'
        deck = {'title': 'Grounds', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'v1', 'type': 'vote', 'title': 'Pick one', 'options': ['A', 'B'], 'example': [2, 1], 'verdict': 'A.', 'notes': 'note'},
            {'id': 'n1', 'type': 'number', 'title': 'A number', 'number': '42', 'unit': 'days', 'text': 'a short line', 'notes': 'note'},
            {'id': 't1', 'type': 'thanks', 'title': 'Thanks', 'text': 'Bye', 'notes': 'note'},
        ]}]}
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'grounds.html'))
        for i in range(4):
            self.pg.evaluate(f"KIT.show({i},{{full:true}})"); self.pg.wait_for_timeout(150)
            row = self.pg.evaluate("""()=>{
              const s=KIT.els[KIT.state().i];
              const rv=v=>{const d=document.createElement('div');d.style.color='var('+v+')';s.appendChild(d);const c=getComputedStyle(d).color;d.remove();return c};
              return {g:s.dataset.g,bg:getComputedStyle(s).backgroundColor,ink:getComputedStyle(s).color,
                      focus:rv('--focus'),hi:rv('--hi'),c:['--c1','--c2','--c3','--c4'].map(rv),ct:['--ct1','--ct2','--ct3','--ct4'].map(rv)};
            }""")
            bg, ink = parse_rgb(row['bg']), parse_rgb(row['ink'])
            self.assertGreaterEqual(contrast(bg, ink), 4.5, f'ink on ground g{row["g"]}: {row}')
            self.assertGreaterEqual(contrast(bg, parse_rgb(row['focus'])), 3, f'focus ring on ground g{row["g"]}')
            self.assertEqual(len(set(row['c'])), 4, f'chart colours not distinct: {row["c"]}')
            self.assertNotIn(parse_rgb(row['hi']), [parse_rgb(c) for c in row['c']], 'a series colour equals --hi')
            for col in row['c']:
                self.assertGreaterEqual(contrast(bg, parse_rgb(col)), 3,
                                        f'series colour {col} hidden on ground g{row["g"]}')
            if row['g'] == '2':
                self.assertEqual(parse_rgb(row['c'][2]), '#2424b0', f'c3 on white: {row["c"]}')
                self.assertEqual(parse_rgb(row['c'][3]), '#78086a', f'c4 on white: {row["c"]}')
            self.assertEqual(len(set(row['ct'])), 4)
        # focus ring colour actually used on a focused button
        self.show('v1', full=False)
        self.pg.keyboard.press('Tab')
        self.pg.wait_for_timeout(80)
        info_f = self.pg.evaluate("""()=>({tag:document.activeElement.tagName,vis:document.activeElement.matches(':focus-visible'),col:getComputedStyle(document.activeElement).outlineColor,style:getComputedStyle(document.activeElement).outlineStyle})""")
        self.assertTrue(info_f['vis'], f'first Tab is not focus-visible: {info_f}')
        self.assertNotEqual(info_f['style'], 'none')
        self.assertEqual(parse_rgb(info_f['col']), parse_rgb(self.resolve('#v1', '--focus')))
        self.assertEqual(self.errs, [])

    def test_03_brand_colour_changes_many_slides_and_series_stay_distinct(self):
        art = '''window.KIT_ART={sq:(w,h)=>`<svg width="${w}" height="${h}" viewBox="0 0 10 10"><rect width="10" height="10" fill="var(--ink)"/></svg>`};'''
        lines = [{'name': f'S{i}', 'points': [[0, i + 1], [1, i + 2]]} for i in range(1, 5)]
        deck = {'title': 'Brand', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'l4', 'type': 'chart', 'title': 'Four lines', 'caption': 'Line chart', 'series': lines, 'notes': 'note'},
            {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'caption': 'Bars', 'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}], 'notes': 'note'},
            {'id': 'l4b', 'type': 'chart', 'title': 'Four lines on the brand ground', 'caption': 'Line chart', 'series': lines, 'notes': 'note'},
            {'id': 'cmp', 'type': 'compare', 'title': 'Compare', 'a': {'head': 'A', 'value': '10', 'unit': 'min', 'text': 'x'}, 'b': {'head': 'B', 'value': '20', 'unit': 'min', 'text': 'y'}, 'verdict': 'B is more.', 'notes': 'note'},
            {'id': 'v', 'type': 'vote', 'title': 'Pick', 'options': [{'head': 'A', 'art': 'sq'}, {'head': 'B', 'art': 'sq'}], 'example': [3, 1], 'verdict': 'A.', 'notes': 'note'},
            {'id': 'num', 'type': 'number', 'title': 'Num', 'number': '7', 'unit': 'days', 'text': 'line', 'notes': 'note'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks', 'text': 'Bye', 'notes': 'note'},
        ]}]}
        sigs = {}
        for name, css in BRANDS.items():
            f = self.tmp / f'brand-{name}'
            write_deck(f, deck, css=css, js=art)
            out = build.build(f, 'stage', self.tmp / f'brand-{name}.html')
            self.open(out)
            sig = self.pg.evaluate("""()=>{
              const rv=(el,v)=>{const d=document.createElement('div');d.style.color='var('+v+')';el.appendChild(d);const c=getComputedStyle(d).color;d.remove();return c};
              return KIT.els.map(s=>({id:s.id,g:s.dataset.g,bg:getComputedStyle(s).backgroundColor,
                color:getComputedStyle(s).color,sub:rv(s,'--sub'),focus:rv(s,'--focus'),hi:rv(s,'--hi'),
                hit:rv(s,'--hit'),onhi:rv(s,'--onhi'),cts:['--ct1','--ct2','--ct3','--ct4'].map(v=>rv(s,v))}));
            }""")
            sigs[name] = sig
            for row in sig:
                bg = parse_rgb(row['bg'])
                self.assertGreaterEqual(contrast(bg, parse_rgb(row['color'])), 4.5, f'{name} {row["id"]} ink')
                self.assertGreaterEqual(contrast(bg, parse_rgb(row['sub'])), 4.5, f'{name} {row["id"]} sub')
                self.assertGreaterEqual(contrast(bg, parse_rgb(row['focus'])), 3, f'{name} {row["id"]} focus')
                self.assertGreaterEqual(contrast(parse_rgb(row['onhi']), parse_rgb(row['hi'])), 4.5,
                                        f'{name} {row["id"]} onhi/hi')
                for ct in row['cts']:
                    self.assertGreaterEqual(contrast(bg, parse_rgb(ct)), 4.5, f'{name} {row["id"]} ct')
            if name == 'none':
                base = sig
                continue
            changed = [a['id'] for a, b in zip(base, sig) if a != b]
            self.assertGreaterEqual(len(changed), 4, f'{name}: brand changed only {changed}')
            # brand is really used on the brand ground, compare side and black/white highlight
            cover = next(x for x in sig if x['id'] == 'cover')
            self.assertEqual(parse_rgb(cover['bg']), name == 'purple' and '#7b2cbf' or name == 'yellow' and '#f4d35e' or '#0a6e5c')
            side = self.pg.evaluate("""()=>{KIT.show(KIT.els.findIndex(e=>e.id==='cmp'),{full:true});
               return {hi:getComputedStyle(document.querySelector('#cmp .side.hi')).backgroundColor,
                 base:getComputedStyle(document.querySelector('#cmp .side:not(.hi)')).backgroundColor};}""")
            self.assertEqual(parse_rgb(side['hi']), parse_rgb(cover['bg']))
            self.assertEqual(parse_rgb(side['base']), '#0b0a09')
            # chart colours distinct on every chart slide for this brand
            slides = {x['id']: x for x in sig}
            for cid in ('l4', 'l4b', 'bars'):
                self.show(cid)
                info = self.pg.evaluate("""(id)=>{
                  const s=document.getElementById(id);
                  const paths=[...s.querySelectorAll('.cht path.dr')].map(e=>getComputedStyle(e).stroke);
                  const rects=[...s.querySelectorAll('.cht rect')].map(e=>getComputedStyle(e).fill);
                  const rv=v=>{const d=document.createElement('div');d.style.color='var('+v+')';s.appendChild(d);const c=getComputedStyle(d).color;d.remove();return c};
                  return {paths,rects,hi:rv('--hi')};
                }""", cid)
                hi = parse_rgb(info['hi'])
                if cid in ('l4', 'l4b'):
                    cols = [parse_rgb(x) for x in info['paths']]
                    self.assertEqual(len(set(cols)), 4, f'{name} {cid} {cols}')
                    self.assertNotIn(hi, cols, f'{name} {cid} matches --hi {hi}')
                else:
                    cols = {parse_rgb(x) for x in info['rects']}
                    self.assertGreaterEqual(len(cols), 2, f'{name} bars {cols}')
                # contrast of brand-on on brand ground
            # focus ring contrast on the brand ground
            ground = parse_rgb(cover['bg'])
            self.assertGreaterEqual(contrast(ground, parse_rgb(cover['color'])), 4.5, name)
        self.assertEqual(self.errs, [])

    def test_04_vote_four_options_fit_art_and_shape(self):
        art = '''window.KIT_ART={sq:(w,h)=>`<svg width="${w}" height="${h}" viewBox="0 0 10 10"><rect width="10" height="10" fill="var(--ink)"/></svg>`};'''
        opts4 = [{'head': f'Option {c}', 'art': 'sq'} for c in 'ABCD']
        deck = {'title': 'Vote', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'v4', 'type': 'vote', 'title': 'Four options', 'options': opts4, 'example': [1, 1, 1, 1], 'verdict': 'All equal.', 'notes': 'note'},
            {'id': 'v4w', 'type': 'vote', 'title': 'Four options winner', 'options': opts4, 'example': [4, 2, 2, 0], 'verdict': 'A wins.', 'notes': 'note'},
            {'id': 'v3', 'type': 'vote', 'title': 'Three options', 'options': ['Weekend deliveries', 'Rural stops', 'The night shift'], 'example': [5, 9, 6], 'verdict': 'Rural stops.', 'notes': 'note'},
            {'id': 'v100', 'type': 'vote', 'title': 'One hundred', 'options': ['Yes', 'No'], 'example': [5, 0], 'verdict': 'Yes.', 'notes': 'note'},
        ]}]}
        f = self.tmp / 'vote'
        write_deck(f, deck, js=art)
        self.open(build.build(f, 'stage', self.tmp / 'vote.html'))
        for sid in ('v4', 'v3', 'v4w', 'v100'):
            self.show(sid, full=False)
            # before result: drawings visible, slide not mostly blank
            before = self.pg.evaluate("""(id)=>{
              const s=document.getElementById(id);
              const vas=[...s.querySelectorAll('.va')].map(v=>({d:getComputedStyle(v).display,w:v.getBoundingClientRect().width,h:v.getBoundingClientRect().height,svg:!!v.querySelector('svg')}));
              return {vas, texts:[...s.querySelectorAll('.vo h3')].map(h=>h.getBoundingClientRect().height)};
            }""", sid)
            if sid != 'v3':
                self.assertTrue(all(v['d'] != 'none' and v['svg'] and v['w'] > 30 and v['h'] > 30 for v in before['vas']),
                                f'{sid} art hidden: {before}')
            self.pg.evaluate("KIT.next()"); self.pg.wait_for_timeout(150)
            info = self.pg.evaluate("""(id)=>{
              const s=document.getElementById(id);
              const vo=[...s.querySelectorAll('.vo')].map(p=>{const r=p.getBoundingClientRect();return{left:r.left,right:r.right,top:r.top,bottom:r.bottom,win:p.classList.contains('win'),
                pct:(()=>{const b=p.querySelector('.bar b');const q=b.getBoundingClientRect();return{t:b.textContent,left:q.left,right:q.right,top:q.top,bottom:q.bottom,col:getComputedStyle(b).color,bg:getComputedStyle(b).backgroundColor}})(),
                mark:getComputedStyle(p.querySelector('h3'),'::after').content,
                vwin:(()=>{const w=p.querySelector('.vwin');if(!w)return null;const cs=getComputedStyle(w),q=w.getBoundingClientRect();
                  return {d:cs.display,t:w.textContent.trim(),fs:parseFloat(cs.fontSize),w:q.width,h:q.height};})(),
                fill:getComputedStyle(p.querySelector('.bar i')).backgroundImage}});
              const note=s.querySelector('.verdict .vnote');
              return {vo};
            }""", sid)
            for panel in info['vo']:
                pct = panel['pct']
                self.assertGreaterEqual(pct['left'], panel['left'] - 2, f'{sid} {pct} left of {panel}')
                self.assertLessEqual(pct['right'], panel['right'] + 2, f'{sid} {pct} right of {panel}')
                self.assertGreaterEqual(pct['top'], panel['top'] - 2)
                self.assertLessEqual(pct['bottom'], panel['bottom'] + 2)
                self.assertGreaterEqual(contrast(parse_rgb(pct['col']), parse_rgb(pct['bg'])), 4.5)
            pcts = [p['pct'] for p in info['vo']]
            for i, a in enumerate(pcts):
                for b in pcts[i + 1:]:
                    overlap = min(a['right'], b['right']) - max(a['left'], b['left']) > 2 and min(a['bottom'], b['bottom']) - max(a['top'], b['top']) > 2
                    self.assertFalse(overlap, f'{sid}: percentages overlap {a} {b}')
            self.assertTrue(all(p['mark'] in ('none', '') for p in info['vo']),
                            f'{sid}: old ::after winner mark is still drawn')
            if sid == 'v4':
                self.assertTrue(all(not p['win'] for p in info['vo']), 'tie marked one option as winner')
                self.assertTrue(all(p['vwin'] is None or p['vwin']['d'] == 'none' for p in info['vo']),
                                'tie showed a Most votes label')
                note = self.pg.inner_text('.slide.on .vnote')
                self.assertIn('Tie', note)
                self.assertIn('Example votes', note)
                self.assertGreaterEqual(self.pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.slide.on .vnote')).fontSize)"), 26)
            if sid in ('v4w', 'v100'):
                wins = [p for p in info['vo'] if p['win']]
                self.assertEqual(len(wins), 1, f'{sid}: winner classes {wins}')
                vw = wins[0]['vwin']
                self.assertTrue(vw and vw['d'] != 'none' and vw['w'] > 20 and vw['h'] > 20,
                                f'{sid}: no Most votes label: {vw}')
                self.assertIn('Most votes', vw['t'])
                self.assertGreaterEqual(vw['fs'], 26, f'{sid}: Most votes label too small: {vw}')
                self.assertTrue(any('linear-gradient' in p['fill'] for p in info['vo']), f'{sid}: no stripe cue')
        self.assertEqual(self.errs, [])

    def test_05_compare_reads_numbers_and_keeps_order(self):
        rows = [
            ('cmp-ok', '27', '8', 'min', 'min', .771),
            ('cmp-zero', '0', '100', 'min', 'min', .2),
            ('cmp-neg', '-10', '100', 'min', 'min', .5),
            ('cmp-words', 'No', 'Yes', '', '', .5),
            ('cmp-units', '27', '8', 'min', 'hours', .5),
            ('cmp-de', '1.284.500', '973.000', 'euros', 'euros', 1284500 / (1284500 + 973000)),
            ('cmp-decimal', '4,5', '9,5', 'kg', 'kg', .45 / 1.4),
        ]
        slides = [{'id': 'cover', 'type': 'cover', 'notes': 'note'}]
        for sid, a, b, ua, ub, _ in rows:
            slides.append({'id': sid, 'type': 'compare', 'title': 'Compare ' + sid,
                           'a': {'head': 'A', 'value': a, 'unit': ua, 'text': 'a'},
                           'b': {'head': 'B', 'value': b, 'unit': ub, 'text': 'b'},
                           'verdict': 'Verdict.', 'notes': 'note'})
        slides.append({'id': 'num', 'type': 'number', 'title': 'A number title', 'number': '42', 'unit': 'days', 'text': 'line', 'notes': 'note'})
        deck = {'title': 'Compare', 'locale': 'de-DE', 'sections': [{'title': 'One', 'slides': slides}]}
        f = self.tmp / 'cmp'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'cmp.html'))
        for sid, a, b, ua, ub, want in rows:
            self.show(sid)
            info = self.pg.evaluate("""(id)=>{
              const s=document.getElementById(id);
              const w=[...s.querySelectorAll('.side')].map(d=>d.getBoundingClientRect().width);
              const h=s.querySelector('.h h2'), r=h.getBoundingClientRect();
              const cmp=s.querySelector('.cmp').getBoundingClientRect();
              return {w, title:getComputedStyle(h.parentElement).display,
                fs:parseFloat(getComputedStyle(h).fontSize), tr:r.right, br:r.bottom, tl:r.left, tt:r.top, ct:cmp.top};
            }""", sid)
            wa, wb = info['w']
            r = wa / (wa + wb)
            self.assertGreaterEqual(wa, 383, f'{sid}: A too narrow {wa}')
            self.assertGreaterEqual(wb, 383, f'{sid}: B too narrow {wb}')
            self.assertAlmostEqual(r, want, delta=.02, msg=f'{sid}: width ratio {r} want {want}')
            if want != .5:
                self.assertEqual(wa > wb, want > .5, f'{sid}: smaller side is wider')
            self.assertNotEqual(info['title'], 'none', f'{sid}: title hidden')
            self.assertLessEqual(info['fs'], 64, f'{sid}: title not small ({info["fs"]}px)')
            self.assertLessEqual(info['br'], info['ct'] + 4, f'{sid}: title overlaps panels')
        self.show('num')
        num = self.pg.evaluate("""()=>{
          const s=document.getElementById('num'); const h=s.querySelector('.h h2'); const hr=h.getBoundingClientRect();
          const big=s.querySelector('.one .big').getBoundingClientRect();
          return {disp:getComputedStyle(h.parentElement).display, vis:getComputedStyle(h.parentElement).visibility,
                  fs:parseFloat(getComputedStyle(h).fontSize), bottom:hr.bottom, top0:big.top, text:h.textContent};
        }""")
        self.assertNotEqual(num['disp'], 'none', 'number title hidden')
        self.assertNotEqual(num['vis'], 'hidden')
        self.assertLessEqual(num['fs'], 64, f'number title not small: {num["fs"]}')
        self.assertIn('A number title', num['text'])
        self.assertLessEqual(num['bottom'], num['top0'] + 2, 'number title overlaps the number')
        self.assertEqual(self.errs, [])

    def test_06_compare_locale_arabic_digits_and_rtl_padding(self):
        deck = {'title': 'مقارنة', 'dir': 'rtl', 'lang': 'ar', 'locale': 'ar-EG',
                'words': {'next': 'التالية', 'hands': 'صوت', 'example': 'أصوات تجريبية', 'question': 'سؤال', 'thanks': 'شكراً'},
                'sections': [{'title': 'قسم', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة قصيرة.'},
                    {'id': 'cmp-ar', 'type': 'compare', 'title': 'اختبار', 'a': {'head': 'أقل', 'value': '٨', 'unit': 'دقيقة', 'text': 'نص'},
                     'b': {'head': 'أكثر', 'value': '٢٧', 'unit': 'دقيقة', 'text': 'نص'}, 'verdict': 'نص.', 'notes': 'نص.'},
                    {'id': 'cmp-neg', 'type': 'compare', 'title': 'سالب', 'a': {'head': 'أ', 'value': '-١٠', 'unit': 'دقيقة', 'text': 'نص'},
                     'b': {'head': 'ب', 'value': '١٠٠', 'unit': 'دقيقة', 'text': 'نص'}, 'verdict': 'نص.', 'notes': 'نص.'},
                ]}]}
        f = self.tmp / 'cmp-ar'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'cmp-ar.html'))
        self.show('cmp-ar')
        info = self.pg.evaluate("""()=>{
          const s=document.getElementById('cmp-ar');
          const sides=[...s.querySelectorAll('.side')].map(d=>{const r=d.getBoundingClientRect();const h=d.querySelector('h3').getBoundingClientRect();
            const cs=getComputedStyle(d);return{w:r.width,left:r.left,right:r.right,pl:parseFloat(cs.paddingLeft),pr:parseFloat(cs.paddingRight),hl:h.left,hr:h.right}});
          return {sides,dir:getComputedStyle(s).direction};
        }""")
        self.assertEqual(info['dir'], 'rtl')
        a, b = info['sides']
        ratio = a['w'] / (a['w'] + b['w'])
        self.assertAlmostEqual(ratio, 8 / 35, delta=.03, msg=f'Arabic digits ratio {ratio}')
        for side in (a, b):
            self.assertGreater(side['pl'], 20, f'physical padding left missing: {side}')
            self.assertGreater(side['pr'], 20, f'physical padding right missing: {side}')
            self.assertLessEqual(side['hr'], 1922)
            self.assertGreaterEqual(side['hl'], -2)
        self.show('cmp-neg')
        w = self.pg.evaluate("[...document.querySelector('#cmp-neg').querySelectorAll('.side')].map(d=>d.getBoundingClientRect().width)")
        self.assertAlmostEqual(w[0] / (w[0] + w[1]), .5, delta=.02, msg='negative value must be equal halves')
        self.assertEqual(self.errs, [])

    def test_07_quiz_keeps_question_and_marks_correct(self):
        f = self.tmp / 'quiz'
        deck = {'title': 'Quiz', 'sections': [{'title': 'One', 'slides': [
            {'id': 'q1', 'type': 'quiz', 'question': 'A shop has three counters. What makes the shared line faster?',
             'options': ['The staff work faster under pressure', 'No counter is idle while someone waits',
                         'Fewer customers decide to come in', 'Each customer needs less time'],
             'answer': 1, 'seconds': 0, 'why': 'The work is the same. The waiting is shared, so no counter is wasted.',
             'notes': 'note'}]}]}
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'quiz.html'))
        self.show('q1', full=False)
        self.pg.evaluate("KIT.next()")
        self.pg.wait_for_timeout(100)
        info = self.pg.evaluate("""()=>{
          const s=document.getElementById('q1'); const h=s.querySelector('.h'), h2=s.querySelector('.h h2');
          const ans=s.querySelector('.ans'), opts=s.querySelector('.opts'), ok=s.querySelector('.opts .ok');
          const mark=ok.querySelector('.mark');
          const r=e=>{const b=e.getBoundingClientRect();return{t:b.top,b:b.bottom,l:b.left,r:b.right}};
          return {vis:getComputedStyle(h).visibility, disp:getComputedStyle(h).display,
            q:r(h2), ans:r(ans), opts:r(opts), ansDisp:getComputedStyle(ans).display,
            ansText:ans.textContent, markText:mark?mark.textContent:'', markHidden:mark?mark.hidden:true,
            markDisp:mark?getComputedStyle(mark).display:'none', qtext:h2.textContent};
        }""")
        self.assertEqual(info['vis'], 'visible')
        self.assertEqual(info['disp'], 'block')
        self.assertNotEqual(info['ansDisp'], 'none')
        self.assertIn('shared', info['ansText'])
        self.assertIn('shared line', info['qtext'])
        self.assertLessEqual(info['q']['b'], info['ans']['t'] + 2, 'answer overlaps question')
        self.assertGreaterEqual(info['ans']['t'], info['opts']['b'] - 2, 'answer overlaps options')
        self.assertLessEqual(info['ans']['b'], 1082)
        self.assertFalse(info['markHidden'], 'correct answer mark is hidden')
        self.assertNotEqual(info['markDisp'], 'none')
        self.assertIn('✓', info['markText'])
        self.assertIn('Answer', info['markText'])
        self.assertEqual(self.errs, [])

    def test_08_highlight_has_shape_cue(self):
        lines = [{'name': f'S{i}', 'points': [[0, i + 1], [1, i + 2]]} for i in range(1, 5)]
        lines[1]['hi'] = True
        deck = {'title': 'Chart', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'chart', 'type': 'chart', 'title': 'Chart', 'caption': 'Lines', 'series': lines, 'notes': 'note'},
            {'id': 'bar', 'type': 'chart', 'title': 'Bars', 'caption': 'Bars', 'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}], 'notes': 'note'},
        ]}]}
        f = self.tmp / 'chart'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'chart.html'))
        self.show('chart')
        lw = self.pg.evaluate("""()=>[...document.querySelectorAll('#chart .cht path.dr')].map(e=>parseFloat(getComputedStyle(e).strokeWidth))""")
        self.assertEqual(len(lw), 4)
        self.assertGreater(lw[1], min(lw[0], lw[2], lw[3]) + 2, f'highlight line not thicker: {lw}')
        self.show('bar')
        bw = self.pg.evaluate("""()=>{KIT.show(KIT.els.findIndex(e=>e.id==='bar'),{full:true});
          return [...document.querySelectorAll('#bar .cht rect')].map(e=>parseFloat(getComputedStyle(e).strokeWidth)||0)}""")
        self.assertGreater(max(bw), 0, 'highlight bar has no outline')

    def test_09_rtl_font_axis_line_height_and_fit(self):
        deck = {'title': 'خط واحد\nأو ثلاثة؟', 'subtitle': 'نفس الموظفين ونفس العملاء. تغيير صغير يعيد للجميع نحو 19 دقيقة كل يوم.',
                'event': 'لقاء فريق الخدمة 2026', 'names': ['ليلى حسن', 'عمر خالد'], 'dir': 'rtl', 'lang': 'ar', 'locale': 'ar-EG',
                'words': {'next': 'التالية', 'question': 'سؤال', 'hands': 'صوت', 'example': 'أصوات تجريبية', 'thanks': 'شكراً'},
                'sections': [{'title': 'السؤال', 'speaker': 'ليلى حسن', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'right': '5 دقائق', 'notes': 'ملاحظة قصيرة هنا.'},
                    {'id': 'guess', 'type': 'vote', 'title': 'أي طابور تختار؟', 'options': [{'head': 'ثلاثة طوابير', 'art': 'sq'}, {'head': 'طابور واحد مشترك', 'art': 'sq'}], 'example': [14, 6], 'verdict': 'معظم الناس يختارون ثلاثة طوابير.', 'notes': 'ملاحظة.'},
                ]}, {'title': 'طريقتان للانتظار', 'speaker': 'عمر خالد', 'slides': [
                    {'id': 'compare', 'type': 'compare', 'title': 'الخط المشترك يقلل الانتظار بنسبة 70%',
                     'a': {'head': 'ثلاثة طوابير', 'value': '27', 'unit': 'دقيقة', 'text': 'متوسط الانتظار'},
                     'b': {'head': 'طابور واحد مشترك', 'value': '8', 'unit': 'دقيقة', 'text': 'نفس الموظفين'}, 'verdict': 'لا أحد يعمل أسرع.', 'notes': 'ملاحظة.'},
                    {'id': 'explore', 'type': 'explore', 'title': 'كلما ازدحم المركز زادت قيمة الخط المشترك', 'caption': 'متوسط الانتظار بالدقائق',
                     'x': {'label': 'نسبة انشغال الموظفين', 'min': 50, 'max': 95, 'start': 55, 'end': 90, 'step': 1, 'unit': '%'},
                     'series': [{'name': 'ثلاثة طوابير', 'expr': '3*(x/100)/(1-x/100)'}, {'name': 'طابور واحد', 'hi': True, 'expr': '2/(1-x/100)'}],
                     'say': 'عندما تكون النسبة {x}%، تكلفة الطوابير {a} دقيقة.', 'notes': 'ملاحظة.'},
                    {'id': 'points', 'type': 'points', 'title': 'ثلاثة أسباب', 'items': [{'icon': 'shuffle', 'head': 'حظ أفضل', 'text': 'تأخير شخص واحد لا يعطل طابوراً كاملاً.'}, {'icon': 'users', 'head': 'موظفون بلا فراغ', 'text': 'لا يتوقف موظف بينما ينتظر الناس.'}], 'notes': 'ملاحظة.'},
                    {'id': 'number', 'type': 'number', 'title': 'ما يعيده اليوم المزدحم', 'number': '136', 'unit': 'ساعة', 'text': 'من وقت العملاء في يوم عمل واحد', 'notes': 'ملاحظة.'},
                    {'id': 'quiz', 'type': 'quiz', 'question': 'ما الذي يجعل الطابور المشترك أسرع؟', 'options': ['الموظفون يعملون أسرع', 'لا يتوقف موظف بينما ينتظر أحد', 'عملاء أقل'], 'answer': 1, 'seconds': 0, 'why': 'العمل نفسه، الانتظار موزع.', 'notes': 'ملاحظة.'},
                    {'id': 'steps', 'type': 'steps', 'title': 'التبديل في عصر واحد', 'items': [{'when': 'يناير', 'head': 'حدد مدخلاً', 'text': 'نقطة بداية واحدة واضحة.'}, {'when': 'فبراير', 'head': 'وجّه الطابور', 'text': 'شريط أرضي يمنع انقسامه.'}], 'notes': 'ملاحظة.'},
                    {'id': 'chart', 'type': 'chart', 'title': 'رسم بياني', 'caption': 'أعمدة', 'data': [{'label': 'أ', 'value': 3}, {'label': 'ب', 'value': 5, 'hi': True}], 'notes': 'ملاحظة.'},
                    {'id': 'picture', 'type': 'picture', 'title': 'صورة', 'art': 'sq', 'say': 'رسم توضيحي.', 'notes': 'ملاحظة.'},
                    {'id': 'custom', 'type': 'custom', 'title': 'مخصص', 'html': '<button data-live>زر</button>', 'notes': 'ملاحظة.'},
                    {'id': 'statement', 'type': 'statement', 'text': 'لا تضف شباكاً. أزل طابورين.', 'sub': 'نفس الموظفين ونفس العملاء.', 'notes': 'ملاحظة.'},
                    {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً', 'text': 'أسئلة؟', 'notes': 'ملاحظة.'},
                ]}]}
        art = '''window.KIT_ART={sq:(w,h)=>`<svg width="${w}" height="${h}" viewBox="0 0 10 10"><rect width="10" height="10" fill="var(--ink)"/></svg>`};'''
        f = self.tmp / 'rtl'
        write_deck(f, deck, js=art)
        self.open(build.build(f, 'stage', self.tmp / 'rtl.html'))
        fam = self.pg.evaluate("""()=>({head:getComputedStyle(document.querySelector('#cover h1')).fontFamily,
            body:getComputedStyle(document.querySelector('#cover .sub')).fontFamily})""")
        self.assertIn('Noto Sans Arabic', fam['head'])
        self.assertLess(fam['head'].index('Anybody'), fam['head'].index('Noto Sans Arabic'))
        self.assertIn('Noto Sans Arabic', fam['body'])
        self.assertLess(fam['body'].index('Libre Franklin'), fam['body'].index('Noto Sans Arabic'))
        self.show('cover')
        lines = self.pg.evaluate("""()=>[...document.querySelectorAll('#cover .w')].map(n=>{
          const cs=getComputedStyle(n); const r=n.getBoundingClientRect();
          return {w:r.width,fs:parseFloat(cs.fontSize),lh:parseFloat(cs.lineHeight),fv:cs.fontVariationSettings,top:r.top,bottom:r.bottom};
        })""")
        self.assertGreaterEqual(len(lines), 1)
        for ln in lines:
            self.assertLessEqual(ln['w'], 1776 + 2, 'Arabic line runs wider than the wall')
            self.assertGreaterEqual(ln['lh'], ln['fs'] * 1.2, f'Arabic line height too tight: {ln}')
            if 'Noto Sans Arabic' in fam['head']:
                m = re.search(r'wdth"?\s+([\d.]+)', ln['fv'])
                self.assertIsNotNone(m, f'width axis not set: {ln["fv"]}')
                self.assertGreaterEqual(float(m.group(1)), 62.4)
                self.assertLessEqual(float(m.group(1)), 100.1)
        for ln in self.pg.evaluate("""()=>[...document.querySelectorAll('#cover .w')].map(n=>({fv:getComputedStyle(n).fontVariationSettings,fw:+getComputedStyle(n).fontWeight}))"""):
            v = float(re.search(r'wdth"?\s+([\d.]+)', ln['fv']).group(1))
            self.assertLessEqual(abs(ln['fw'] - wt(v)), 1, f'Arabic weight does not follow width: {ln}')
        axis = self.pg.evaluate("""()=>{
          const fs=document.fonts.check('700 100px "Noto Sans Arabic"');
          if(!fs) return null;
          const n=document.querySelector('#cover .w'); const old=n.style.fontVariationSettings;
          n.style.transition='none';
          n.style.fontVariationSettings='"wdth" 62.5'; const a=n.offsetWidth;
          n.style.fontVariationSettings='"wdth" 100'; const b=n.offsetWidth;
          return {a,b};
        }""")
        if axis:
            self.assertGreater(axis['b'], axis['a'] * 1.04, f'Noto Sans Arabic width axis does nothing: {axis}')
        # headline ink (ascent, marks, descenders) stays on the slide and lines do not collide
        ink = self.pg.evaluate("""()=>{const cv=document.createElement('canvas'),x=cv.getContext('2d');const res=[];
          for(let i=0;i<KIT.els.length;i++){const s=KIT.els[i],ws=[...s.querySelectorAll('.w')];if(!ws.length)continue;
            KIT.show(i,{full:true});
            const lines=ws.map(n=>{const cs=getComputedStyle(n),r=n.getBoundingClientRect(),fs=parseFloat(cs.fontSize),lh=parseFloat(cs.lineHeight);
              x.font=`${cs.fontWeight} ${fs}px "Noto Sans Arabic"`;const m=x.measureText(n.textContent);
              const base=r.top+(lh-(m.fontBoundingBoxAscent+m.fontBoundingBoxDescent))/2+m.fontBoundingBoxAscent;
              return[base-m.actualBoundingBoxAscent,base+m.actualBoundingBoxDescent]});
            res.push({id:s.id,lines});}
          return res;}""")
        for row in ink:
            for k, (top, bot) in enumerate(row['lines']):
                self.assertGreaterEqual(top, -1, f'{row["id"]}: Arabic marks clipped at top {row["lines"]}')
                self.assertLessEqual(bot, 1081, f'{row["id"]}: Arabic marks run off bottom')
                if k:
                    self.assertGreaterEqual(top - row['lines'][k - 1][1], -2,
                                            f'{row["id"]}: Arabic lines collide {row["lines"]}')
        # every slide type: no console errors, content on the slide, fonts and line heights sane
        n = self.pg.evaluate('KIT.els.length')
        for i in range(n):
            self.pg.evaluate(f"KIT.show({i},{{full:true}})"); self.pg.wait_for_timeout(60)
            r = self.pg.evaluate("""()=>{
              const s=KIT.els[KIT.state().i]; const br=s.getBoundingClientRect();
              const bad=[]; let minLh=99;
              s.querySelectorAll('h1,h2,h3,p,.val b,.val span,.stp .n,.opts li,.vo h3,.say,.sub,.verdict,.ans').forEach(e=>{
                if(!e.textContent.trim()) return; const cs=getComputedStyle(e);
                if(cs.visibility==='hidden'||cs.display==='none') return;
                for(const q of e.getClientRects()){if(q.width<2||q.height<2)continue;
                  if(q.left< -2||q.right>br.right+2||q.top< -2||q.bottom>br.bottom+2) bad.push([e.className||e.tagName,Math.round(q.left),Math.round(q.right),Math.round(q.top),Math.round(q.bottom)]);}
                const fs=parseFloat(cs.fontSize), lh=parseFloat(cs.lineHeight);
                if(fs>90 && lh/fs<minLh) minLh=lh/fs;
              });
              return {bad:bad.slice(0,5),minLh:s.id};
            }""")
            self.assertEqual(r['bad'], [], f'slide {i} text outside slide: {r["bad"]}')
        self.show('guess', full=False)
        tr = self.pg.evaluate("""()=>{const sv=document.querySelector('#guess .va svg');return sv?getComputedStyle(sv).transform:null}""")
        self.assertEqual(tr, 'none', f'deck drawing must not mirror: {tr}')
        self.pg.evaluate("document.querySelector('#guess .va svg').classList.add('art-own')")
        self.pg.wait_for_timeout(60)
        own = self.pg.evaluate("""()=>getComputedStyle(document.querySelector('#guess .va svg')).transform""")
        self.assertTrue(own.startswith('matrix(-1'), f'own vote drawing not mirrored: {own}')
        self.pg.evaluate("KIT.next()"); self.pg.wait_for_timeout(150)
        # vote percentages in RTL stay inside their panels
        v = self.pg.evaluate("""()=>[...document.querySelectorAll('#guess .vo')].map(p=>{
          const r=p.getBoundingClientRect(), b=p.querySelector('.bar b').getBoundingClientRect();
          return {ok:b.left>=r.left-2&&b.right<=r.right+2&&b.top>=r.top-2&&b.bottom<=r.bottom+2, pct:p.querySelector('.bar b').textContent};
        })""")
        self.assertTrue(all(x['ok'] for x in v), f'RTL vote label out of panel: {v}')
        self.assertEqual(self.errs, [])

    def test_10_reduced_motion_stops_headline_motion(self):
        f = self.tmp / 'rm'
        deck = {'title': 'One line\nor three?', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'note'},
            {'id': 'v', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'], 'example': [2, 1], 'verdict': 'A.', 'notes': 'note'},
        ]}]}
        write_deck(f, deck)
        out = build.build(f, 'stage', self.tmp / 'rm.html')
        ctx = self.browser.new_context(viewport={'width': 1920, 'height': 1080}, reduced_motion='reduce')
        pg = ctx.new_page()
        pg.goto(Path(out).resolve().as_uri())
        pg.wait_for_function("document.documentElement.dataset.ready")
        pg.wait_for_timeout(200)
        pg.evaluate('KIT.show(0)')
        pg.wait_for_timeout(60)
        info = pg.evaluate("""()=>{
          const w=document.querySelector('#cover .w'); const cs=getComputedStyle(w);
          return {dur:cs.transitionDuration, prop:cs.transitionProperty, anims:document.getAnimations().length};
        }""")
        self.assertIn(info['dur'], ('0s', ''), f'reduced motion still animates headline: {info}')
        self.assertEqual(info['anims'], 0, f'reduced motion leaves animations: {info}')
        pg.evaluate("KIT.show(1);KIT.finish()"); pg.wait_for_timeout(100)
        pg.evaluate("KIT.next()"); pg.wait_for_timeout(100)
        bar = pg.evaluate("getComputedStyle(document.querySelector('#v .bar i')).transitionDuration")
        self.assertIn(bar, ('0s', ''))
        ctx.close()
        self.assertEqual(self.errs, [])


    def test_11_weight_follows_width_and_avoids_squeeze(self):
        titles = [
            ('short', 'Halcyon Works\nannual review'),
            ('long', 'A much longer title than anyone really uses about regional delivery'),
            ('vlong', 'A much longer title than anyone should really use, about regional delivery performance'),
            ('wide', 'Extraordinary performances everywhere'),
            ('oneword', 'Extraordinariness'),
        ]
        for name, css in (('green', BRANDS['green']), ('plain', '')):
            f = self.tmp / f'weight-{name}'
            deck = {'title': 'Weight', 'sections': [{'title': 'One', 'slides': [
                *[{'id': i, 'type': 'cover', 'title': t, 'notes': 'note'} for i, t in titles],
                {'id': 'stmt', 'type': 'statement', 'text': 'Made in one place, shared everywhere.', 'sub': 'One brand.', 'notes': 'note'},
                {'id': 'pts', 'type': 'points', 'title': 'Three things', 'items': [
                    {'icon': 'clock', 'head': 'Fewer late nights', 'text': 'One step.'},
                    {'icon': 'users', 'head': 'One look', 'text': 'One colour.'}], 'notes': 'note'},
            ]}]}
            write_deck(f, deck, css=css)
            self.open(build.build(f, 'stage', self.tmp / f'weight-{name}.html'))
            seen_partial = False
            for i in range(self.pg.evaluate('KIT.els.length')):
                self.pg.evaluate(f"KIT.show({i},{{full:true}})"); self.pg.wait_for_timeout(60)
                info = self.pg.evaluate("""()=>{const s=KIT.els[KIT.state().i];
                  const one=n=>{const c=getComputedStyle(n),r=n.getBoundingClientRect();const m=/wdth"? +([0-9.]+)/.exec(c.fontVariationSettings);
                    return {id:s.id,t:n.textContent,v:m?+m[1]:null,fw:+c.fontWeight,w:r.width,fs:parseFloat(c.fontSize)};};
                  return [...s.querySelectorAll('.w,.pts h3')].map(one);}""")
                for x in info:
                    self.assertLessEqual(x['w'], 1776 + 2, f'{name} {x["id"]} line runs off: {x}')
                    self.assertIsNotNone(x['v'], f'{name} {x["id"]} has no width axis: {x}')
                    self.assertLessEqual(abs(x['fw'] - wt(x['v'])), 1,
                                         f'{name} {x["id"]} weight does not follow width: {x}')
                    if x['v'] < 100:
                        seen_partial = True
                    if x['id'] in ('long', 'vlong', 'wide', 'stmt'):
                        self.assertGreaterEqual(x['v'], 65, f'{name} {x["id"]} squeezed: {x}')
            self.assertTrue(seen_partial, f'{name}: no line exercised the weight fall')
        self.assertEqual(self.errs, [])


    def _vote_deck(self):
        shares = [
            ('v70', ['Yes', 'No'], [7, 3]),
            ('v100', ['Yes', 'No'], [1, 0]),
            ('v33', ['A', 'B', 'C'], [1, 1, 1]),
            ('v100b', ['A', 'B', 'C', 'D'], [0, 1, 0, 0]),
            ('v30', ['A', 'B', 'C'], [0, 3, 7]),
            ('v70b', ['A', 'B', 'C', 'D'], [1, 1, 1, 7]),
            ('v95', ['A', 'B'], [95, 5]),
            ('v0', ['A', 'B'], [0, 0]),
        ]
        slides = [{'id': 'cover', 'type': 'cover', 'title': 'Votes', 'notes': 'note'}]
        for sid, opts, ex in shares:
            slides.append({'id': sid, 'type': 'vote', 'title': 'Pick one', 'options': opts,
                           'example': ex, 'verdict': 'A short verdict.', 'notes': 'note'})
        return {'title': 'Votes', 'sections': [{'title': 'One', 'slides': slides}]}

    def test_12_vote_percentages_all_shares_and_grounds(self):
        deck = self._vote_deck()
        made = []
        for name in ('plain', 'brand'):
            f = self.tmp / f'vote-{name}'
            write_deck(f, dict(deck, brand='brand.json') if name == 'brand' else deck)
            if name == 'brand':
                (f / 'brand.json').write_text(json.dumps({'accent': '#8B3DFF'}), encoding='utf-8')
            out = build.build(f, 'stage', self.tmp / f'vote-{name}.html')
            made.append((name, out))
        seen_g = set()
        for name, out in made:
            self.open(out)
            for sid in [x['id'] for x in deck['sections'][0]['slides'][1:]]:
                i = self.show(sid, full=False)
                self.pg.evaluate('KIT.next()')
                self.pg.wait_for_timeout(80)
                info = self.pg.evaluate("""(sid)=>{
                  const s=document.getElementById(sid), br=s.getBoundingClientRect();
                  const slideBg=getComputedStyle(s).backgroundColor;
                  const cv=document.createElement('canvas'), cx=cv.getContext('2d');
                  return {g:s.dataset.g, bg:slideBg, novotes:s.classList.contains('novotes'),
                    note:(s.querySelector('.novotes-label')||{}).textContent||'',
                    vo:[...s.querySelectorAll('.vo')].map(p=>{
                      const r=p.getBoundingClientRect(), b=p.querySelector('.bar b');
                      const q=b.getBoundingClientRect(), cs=getComputedStyle(b);
                      const fill=p.querySelector('.bar i');
                      let ink={ok:true};
                      if(b.textContent.trim() && q.width>0){
                        const fs=parseFloat(cs.fontSize), lh=parseFloat(cs.lineHeight);
                        cx.font=`${cs.fontWeight} ${fs}px ${cs.fontFamily}`;
                        const m=cx.measureText(b.textContent.trim());
                        const fontH=m.fontBoundingBoxAscent+m.fontBoundingBoxDescent;
                        const base=q.top+parseFloat(cs.paddingTop)+(lh-fontH)/2+m.fontBoundingBoxAscent;
                        const top=base-m.actualBoundingBoxAscent, bot=base+m.actualBoundingBoxDescent;
                        ink={ok:top>=q.top-1.5 && bot<=q.bottom+1.5, top:Math.round(top), bot:Math.round(bot),
                          box:[Math.round(q.top),Math.round(q.bottom)]};
                      }
                      return {t:b.textContent.trim(), cls:b.className, x:q.left, y:q.top,
                        r:q.right, d:q.bottom, pl:r.left, pr:r.right, pt:r.top, pd:r.bottom,
                        col:cs.color, bg:cs.backgroundColor, fs:parseFloat(cs.fontSize),
                        lh:parseFloat(cs.lineHeight), ink,
                        win:p.classList.contains('win'),
                        fill:getComputedStyle(fill).backgroundImage, fillH:fill.getBoundingClientRect().height};
                    })};
                }""", sid)
                seen_g.add((name, info['g']))
                if name == 'brand' and info['g'] == '0':
                    self.assertEqual(parse_rgb(info['bg']), '#8b3dff', f'{sid}: not on brand ground')
                if sid == 'v0':
                    self.assertTrue(info['novotes'], 'zero votes marked novotes')
                    self.assertTrue(info['note'].strip(), 'no No votes sentence')
                    self.assertTrue(all(not p['t'] for p in info['vo']), f'zero votes drew %: {info["vo"]}')
                    continue
                texts = [p['t'] for p in info['vo']]
                want = {'v70': 2, 'v100': 2, 'v33': 3, 'v100b': 4, 'v30': 3, 'v70b': 4, 'v95': 2}[sid]
                self.assertEqual(len(texts), want, f'{name} {sid}: {texts}')
                self.assertTrue(all(t.endswith('%') for t in texts), f'{name} {sid}: {texts}')
                if sid in ('v100', 'v100b'):
                    self.assertIn('100%', texts, f'{name} {sid} missing 100%: {texts}')
                if sid == 'v30':
                    self.assertEqual(texts, ['0%', '30%', '70%'], f'{name} {sid}: {texts}')
                for p in info['vo']:
                    self.assertGreaterEqual(p['x'], p['pl'] - 2, f'{name} {sid} pct left {p}')
                    self.assertLessEqual(p['r'], p['pr'] + 2, f'{name} {sid} pct right {p}')
                    self.assertGreaterEqual(p['y'], p['pt'] - 2, f'{name} {sid} pct top {p}')
                    self.assertLessEqual(p['d'], p['pd'] + 2, f'{name} {sid} pct bottom {p}')
                    self.assertGreaterEqual(contrast(parse_rgb(p['col']), parse_rgb(p['bg'])), 4.5,
                                            f'{name} {sid} pct contrast {p}')
                    self.assertGreaterEqual(p['lh'], p['fs'] * .95, f'{name} {sid} pct line-height {p}')
                    self.assertGreaterEqual(p['d'] - p['y'], p['fs'] * .98, f'{name} {sid} pct box {p}')
                    self.assertTrue(p['ink']['ok'], f'{name} {sid} pct ink outside box: {p}')
        for g in ('0', '1', '2'):
            self.assertIn(('plain', g), seen_g, f'ground g{g} not covered')
            self.assertIn(('brand', g), seen_g, f'brand ground g{g} not covered')
        self.assertEqual(self.errs, [])

    def test_13_brand_quiz_code_chart_and_edit_contrast(self):
        lines = [
            'def forecast_boardings(areas, growth, first_year, last_year):',
            '    rows = {}',
            '    for name, area in areas.items():',
            "        base = area['weekday_trips']",
            "        start = area.get('opening_year', first_year)",
            '        for year in range(first_year, last_year + 1):',
            '            years_open = max(0, year - start)',
            '            factor = (1 + growth) ** years_open',
            '            total = base * factor',
            '            rows[name, year] = round(total)',
            '            if total > 10000:',
            '                print(name, year, total)',
            '    ordered = sorted(rows.items())',
            '    return ordered',
        ]
        self.assertEqual(len(lines), 14)
        deck = {'title': 'Brand', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Limits on brand colour', 'notes': 'note'},
            {'id': 'f0', 'type': 'statement', 'text': 'Filler one.', 'sub': 'x', 'notes': 'note'},
            {'id': 'f1', 'type': 'statement', 'text': 'Filler two.', 'sub': 'x', 'notes': 'note'},
            {'id': 'quiz4', 'type': 'quiz', 'question': 'Which option keeps the room calm?',
             'options': ['First option text', 'Second option text', 'Third option text', 'Fourth option text'],
             'answer': 1, 'seconds': 15, 'why': 'The second option keeps the room calm.', 'notes': 'note'},
            {'id': 'quiz3', 'type': 'quiz', 'question': 'Which option?',
             'options': ['A longer option that wraps on small widths', 'Second option here', 'Third option here'],
             'answer': 0, 'seconds': 0, 'why': 'Because it fits.', 'notes': 'note'},
            {'id': 'quiz2', 'type': 'quiz', 'question': 'Which one?',
             'options': ['First option', 'Second option'], 'answer': 1, 'seconds': 0, 'why': 'Short.', 'notes': 'note'},
            {'id': 'code14', 'type': 'code', 'title': 'Fourteen lines', 'language': 'python',
             'lines': [4, 9], 'code': '\n'.join(lines), 'notes': 'note'},
            {'id': 'bars1', 'type': 'chart', 'title': 'Highlight bars', 'caption': 'Weekday boardings',
             'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}], 'notes': 'note'},
            {'id': 'fill1', 'type': 'statement', 'text': 'A filler statement here.', 'sub': 'x', 'notes': 'note'},
            {'id': 'bars2', 'type': 'chart', 'title': 'Highlight bars on brand', 'caption': 'Weekday boardings',
             'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}], 'notes': 'note'},
        ]}]}
        brands = [('blue', '#1F5FBF'), ('midgrey', '#808080'), ('red', '#D93025'),
                  ('verydark', '#17181C'), ('verylight', '#F2EFE6'), ('yellow', '#FFD21F')]
        keys = ['--brand', '--brand-ink', '--brand-lit', '--brand-on', '--brand-hi', '--brand-on-hi',
                '--brand-series-1', '--brand-series-2', '--brand-series-3', '--brand-series-4',
                '--brand-btn-stage', '--brand-btn-ink-stage']
        variants = {}
        for name, hexv in brands:
            res = brandkit.colours(hexv, style='stage')
            tok = {k: res[k] for k in keys}
            variants[name] = tok
            self.assertGreaterEqual(contrast(tok['--brand'], tok['--brand-on']), 4.5, name)
            self.assertGreaterEqual(contrast(tok['--brand-hi'], tok['--brand-on-hi']), 4.5, name)
            self.assertGreaterEqual(contrast(tok['--brand'], tok['--brand-hi']), 3, name)
            self.assertGreaterEqual(contrast(tok['--brand-btn-stage'], tok['--brand-btn-ink-stage']), 4.5, name)
            for step in range(1, 5):
                self.assertGreaterEqual(contrast(tok['--brand'], tok[f'--brand-series-{step}']), 3,
                                        f'{name} series {step}')
        f = self.tmp / 'bq'
        write_deck(f, dict(deck, brand='brand.json'))
        (f / 'brand.json').write_text(json.dumps({
            'accent': '#808080',
            'footer': 'Harborline Transit Authority · Long-range plan 2040 and regional bus network'
        }), encoding='utf-8')
        self.open(build.build(f, 'stage', self.tmp / 'bq.html'))

        def set_brand(tok, name):
            self.pg.evaluate("""([tok, tone])=>{const st=document.getElementById('stage');
              Object.entries(tok).forEach(([k,v])=>st.style.setProperty(k,v));
              for(const s of KIT.els){if(s.dataset.g==='0'&&s.type!=='cover'&&s.type!=='thanks')s.dataset.tone=tone;}}""",
                             [tok, 'dark' if lum(tok['--brand-on']) > .5 else 'light'])

        def quiz_check(sid, n):
            self.show(sid, full=False)
            before = self.pg.evaluate("""(sid)=>{const s=document.getElementById(sid);
              const o=s.querySelector('.opts').getBoundingClientRect();
              const lis=[...s.querySelectorAll('.opts li')].map(li=>{const r=li.getBoundingClientRect();
                return {l:r.left,t:r.top,r:r.right,b:r.bottom};});
              const area=lis.reduce((a,q)=>a+(q.r-q.l)*(q.b-q.t),0)/(o.width*o.height);
              const h=s.querySelector('.h h2').getBoundingClientRect();
              return {area, n:lis.length, optTop:o.top, titleBottom:h.bottom};}""", sid)
            self.assertEqual(before['n'], n)
            self.assertGreater(before['area'], .93, f'{sid} does not fill its place: {before}')
            self.assertGreaterEqual(before['optTop'], before['titleBottom'] - 2, f'{sid} title overlap')
            self.pg.evaluate('KIT.next()')
            self.pg.wait_for_timeout(80)
            after = self.pg.evaluate("""(sid)=>{
              const s=document.getElementById(sid), slideBg=getComputedStyle(s).backgroundColor;
              const ans=s.querySelector('.ans').getBoundingClientRect();
              const tl=document.getElementById('tl').getBoundingClientRect();
              const o=s.querySelector('.opts').getBoundingClientRect();
              const opt=[...s.querySelectorAll('.opts li')].map(li=>{
                const t=li.querySelector('.t'), cs=getComputedStyle(t);
                return {cls:li.className, col:cs.color, bg:li.classList.contains('ok')
                  ? getComputedStyle(li).backgroundColor : slideBg,
                  op:parseFloat(getComputedStyle(li).opacity)};
              });
              const cd=s.querySelector('.cd'), u=cd&&cd.querySelector('.u');
              return {ans:[ans.top,ans.bottom], tlTop:tl.top, optsBottom:o.bottom,
                ansH:s.querySelector('.ans').scrollHeight, ansC:s.querySelector('.ans').clientHeight,
                opt, u:u?{fs:parseFloat(getComputedStyle(u).fontSize),t:u.textContent}:null};}""", sid)
            self.assertLessEqual(after['ans'][1], after['tlTop'] - 8,
                                 f'{sid} explanation touches timeline: {after}')
            self.assertGreaterEqual(after['ans'][0], after['optsBottom'] - 2,
                                    f'{sid} explanation over options: {after}')
            self.assertLessEqual(after['ansH'], after['ansC'] + 2, f'{sid} answer text overflows')
            for opt in after['opt']:
                self.assertEqual(opt['op'], 1, f'{sid} faded option {opt}')
            if sid == 'quiz4':
                self.assertTrue(after['u'] and after['u']['fs'] >= 26, f'clock unit {after["u"]}')
            return after

        quiz_check('quiz3', 3)
        quiz_check('quiz2', 2)
        for name, tok in variants.items():
            set_brand(tok, name)
            after = quiz_check('quiz4', 4)
            for opt in after['opt']:
                self.assertGreaterEqual(contrast(parse_rgb(opt['col']), parse_rgb(opt['bg'])), 4.5,
                                        f'{name} quiz option contrast {opt}')
            hl = self.pg.evaluate("""()=>{const b=document.querySelector('#code14 .ln.hl'),
              t=b.querySelector('.tx');return [getComputedStyle(t).color,getComputedStyle(b).backgroundColor];}""")
            self.assertGreaterEqual(contrast(parse_rgb(hl[0]), parse_rgb(hl[1])), 4.5,
                                    f'{name}: highlighted code line {hl}')
        self.show('code14', full=True)
        self.pg.wait_for_timeout(80)
        code = self.pg.evaluate("""()=>{const s=document.getElementById('code14');
          const w=s.querySelector('.codewrap'), c=s.querySelector('.code');
          const cl=s.querySelector('.clang'), cr=c.getBoundingClientRect();
          const foot=getComputedStyle(document.getElementById('stage')).getPropertyValue('--foot');
          return {lines:s.querySelectorAll('.ln').length, over:w.dataset.over||'',
            cr:[c.scrollHeight,c.clientHeight], cl:[cl.getBoundingClientRect().bottom,cr.top],
            cb:cr.bottom, foot:parseFloat(foot)};}""")
        self.assertEqual(code['lines'], 14)
        self.assertEqual(code['over'], '', f'14 lines do not fit: {code}')
        self.assertLessEqual(code['cr'][0], code['cr'][1] + 1, f'code scrolls: {code}')
        self.assertLessEqual(code['cl'][0], code['cl'][1] + 1, f'language tag on code: {code}')
        self.assertLessEqual(code['cb'], 1080 - code['foot'] + 1, f'code runs into footer: {code}')
        self.assertGreaterEqual(code['foot'], 80, 'long footer did not reserve its band')

        set_brand(variants['midgrey'], 'midgrey')
        self.show('bars2', full=True)
        self.pg.wait_for_timeout(80)
        chart = self.pg.evaluate("""()=>{const s=document.getElementById('bars2');
          const bg=getComputedStyle(s).backgroundColor;
          return {bg, onBrand:s.dataset.g==='0',
            texts:[...s.querySelectorAll('.cht text')].map(t=>({t:t.textContent,f:getComputedStyle(t).fill})),
            bars:[...s.querySelectorAll('.cht rect')].map(r=>({f:getComputedStyle(r).fill}))};}""")
        self.assertTrue(chart['onBrand'], 'chart is not on brand ground')
        self.assertEqual(parse_rgb(chart['bg']), variants['midgrey']['--brand'].lower())
        for tx in chart['texts']:
            self.assertGreaterEqual(contrast(parse_rgb(tx['f']), parse_rgb(chart['bg'])), 3,
                                    f'chart label {tx} on {chart["bg"]}')
        for bar in chart['bars']:
            self.assertGreaterEqual(contrast(parse_rgb(bar['f']), parse_rgb(chart['bg'])), 3,
                                    f'chart bar {bar} on {chart["bg"]}')

        self.pg.keyboard.press('e')
        self.pg.wait_for_timeout(80)
        for name, tok in variants.items():
            set_brand(tok, name)
            edit = self.pg.evaluate("""()=>{const b=document.querySelector('.edit-primary');
              if(!b)return null;const cs=getComputedStyle(b),r=b.getBoundingClientRect();
              return {bg:cs.backgroundColor,col:cs.color,w:r.width,h:r.height};}""")
            self.assertTrue(edit and edit['w'] > 20, f'{name}: no visible Save button')
            self.assertGreaterEqual(contrast(parse_rgb(edit['bg']), parse_rgb(edit['col'])), 4.5,
                                    f'{name}: Save button contrast {edit}')
        self.assertEqual(self.errs, [])

    def test_14_brand_cover_thanks_strip_and_edit(self):
        out = build.build(ROOT / 'tests/decks/full', 'stage', self.tmp / 'fullstage.html')
        self.open(out)
        for sid in ('c-cover', 'c-thanks'):
            self.show(sid, full=True)
            self.pg.wait_for_timeout(80)
            info = self.pg.evaluate("""(sid)=>{const s=document.getElementById(sid);
              const r=e=>{if(!e)return null;const b=e.getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom};};
              const hit=(a,b)=>a&&b&&Math.min(a.r,b.r)-Math.max(a.l,b.l)>2&&Math.min(a.b,b.b)-Math.max(a.t,b.t)>2;
              const sub=s.querySelector('.sub'), names=s.querySelector('.names'), h1=s.querySelector('h1');
              const hero=s.querySelector('.brand-logo-hero'), top=s.querySelector('.top'), tl=document.getElementById('tl');
              return {sub:r(sub), subFs:parseFloat(getComputedStyle(sub).fontSize),
                names:r(names), nameFs:parseFloat(getComputedStyle(names).fontSize),
                spans:[...names.querySelectorAll('span')].map(x=>parseFloat(getComputedStyle(x).fontSize)),
                h1:r(h1), hero:r(hero), tl:r(tl), top:r(top),
                hits:{subH1:hit(r(sub),r(h1)), namesH1:hit(r(names),r(h1)), subNames:hit(r(sub),r(names)),
                  subHero:hit(r(sub),r(hero)), namesHero:hit(r(names),r(hero)), topTl:hit(r(top),r(tl))},
                subRect:r(sub)};}""", sid)
            self.assertGreaterEqual(info['subFs'], 44, f'{sid} subtitle tiny: {info}')
            self.assertGreaterEqual(info['nameFs'], 30, f'{sid} names tiny: {info}')
            self.assertTrue(all(fs >= 30 for fs in info['spans']), f'{sid} name row tiny: {info["spans"]}')
            self.assertEqual([k for k, v in info['hits'].items() if v], [], f'{sid} overlaps: {info}')
            self.assertLessEqual(info['sub']['r'], 1842)
            self.assertGreaterEqual(info['sub']['t'], 600)
        self.show('c-points', full=True)
        self.pg.wait_for_timeout(80)
        strip = self.pg.evaluate("""()=>{const s=document.getElementById('c-points');
          const logo=s.querySelector('.brand-logo-mini'), foot=s.querySelector('.brand-foot');
          const r=e=>{const b=e.getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom};};
          const footVar=parseFloat(getComputedStyle(document.getElementById('stage')).getPropertyValue('--foot'));
          const last=s.querySelector('.pts li:last-child p');
          return {logo:r(logo), foot:r(foot), footFs:parseFloat(getComputedStyle(foot).fontSize),
            footVar, content:r(last), tl:r(document.getElementById('tl'))};}""")
        self.assertGreaterEqual(strip['logo']['b'] - strip['logo']['t'], 38, f'mini logo too small: {strip}')
        self.assertGreaterEqual(strip['logo']['t'], 1080 - strip['footVar'] - 1, f'logo above strip: {strip}')
        self.assertLessEqual(strip['logo']['b'], 1080)
        self.assertGreaterEqual(strip['footFs'], 26)
        self.assertGreaterEqual(strip['logo']['t'], strip['content']['b'] + 2, f'logo over last point: {strip}')
        self.assertLessEqual(abs(strip['tl']['b'] - (1080 - strip['footVar'])), 1, f'timeline vs strip: {strip}')
        self.show('c-points', full=True)
        self.pg.keyboard.press('e')
        self.pg.wait_for_timeout(80)
        edit = self.pg.evaluate("""()=>{const b=document.querySelector('.edit-primary');if(!b)return null;
          const cs=getComputedStyle(b);return {bg:cs.backgroundColor,col:cs.color};}""")
        self.assertTrue(edit, 'edit panel opened without Save')
        self.assertGreaterEqual(contrast(parse_rgb(edit['bg']), parse_rgb(edit['col'])), 4.5)
        self.assertEqual(self.errs, [])

    def test_15_compare_hi_number_and_two_item_cards(self):
        deck = {'title': 'Limits', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Limits', 'notes': 'note'},
            {'id': 'cmpb', 'type': 'compare', 'title': 'Compare default',
             'a': {'head': 'Old', 'value': '10', 'unit': 'min', 'text': 'a'},
             'b': {'head': 'New', 'value': '20', 'unit': 'min', 'text': 'b'},
             'verdict': 'The new one is longer.', 'notes': 'note'},
            {'id': 'cmpa', 'type': 'compare', 'title': 'Compare hi a', 'hi': 'a',
             'a': {'head': 'Old', 'value': '10', 'unit': 'min', 'text': 'a'},
             'b': {'head': 'New', 'value': '20', 'unit': 'min', 'text': 'b'},
             'verdict': 'The old one is picked.', 'notes': 'note'},
            {'id': 'cmpn', 'type': 'compare', 'title': 'Compare none', 'hi': 'none',
             'a': {'head': 'Old', 'value': '10', 'unit': 'min', 'text': 'a'},
             'b': {'head': 'New', 'value': '20', 'unit': 'min', 'text': 'b'},
             'verdict': 'No highlight.', 'notes': 'note'},
            {'id': 'num', 'type': 'number', 'title': 'A small share',
             'number': '0.00042', 'unit': 'of 18.6 million trips a year',
             'text': 'Small enough to hide in a yearly total, and large enough to leave people without a link.',
             'source': 'Model', 'notes': 'note'},
            {'id': 'pts2', 'type': 'points', 'title': 'Two reasons', 'items': [
                {'head': 'First long reason', 'text': 'A line of text under it.'},
                {'head': 'Second reason', 'text': 'Another line of text.'}], 'notes': 'note'},
            {'id': 'stp2', 'type': 'steps', 'title': 'Two steps', 'items': [
                {'when': 'January', 'head': 'Set the door', 'text': 'One clear way in.'},
                {'when': 'February', 'head': 'Guide the queue', 'text': 'A line on the floor.'}], 'notes': 'note'},
            {'id': 'small', 'type': 'table', 'title': 'Small table', 'columns': ['A', 'B'],
             'rows': [['One', 1]], 'source': 'Model', 'notes': 'note'},
        ]}]}
        f = self.tmp / 'limits'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'limits.html'))
        for sid, want in (('cmpb', 'b'), ('cmpa', 'a'), ('cmpn', '')):
            self.show(sid, full=True)
            self.pg.wait_for_timeout(80)
            info = self.pg.evaluate("""(sid)=>{
              const s=document.getElementById(sid);
              const rv=v=>{const d=document.createElement('div');d.style.color='var('+v+')';s.appendChild(d);
                const c=getComputedStyle(d).color;d.remove();return c;};
              const r=e=>{const b=e.getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom};};
              const cmp=r(s.querySelector('.cmp')), sides=[...s.querySelectorAll('.side')].map(d=>({...r(d),
                bg:getComputedStyle(d).backgroundColor, hi:d.classList.contains('hi'), cls:d.className,
                val:r(d.querySelector('.val b'))}));
              const ver=s.querySelector('.verdict'), vr=r(ver), vc=getComputedStyle(ver).color;
              const cx=(vr.l+vr.r)/2, cy=(vr.t+vr.b)/2;
              const under=sides.find(sd=>cx>=sd.l-2&&cx<=sd.r+2&&cy>=sd.t-2&&cy<=sd.b+2);
              return {cmp, sides, ink:rv('--ink'), or:rv('--or'),
                h2:r(s.querySelector('.h h2')), ver:{r:vr, col:vc, bg:under&&under.bg},
                h3:[...s.querySelectorAll('.side h3')].map(r),
                val:[...s.querySelectorAll('.val b')].map(r)};}""", sid)
            self.assertGreaterEqual(info['sides'][0]['t'], info['cmp']['t'] - 2, f'{sid} side shifted: {info}')
            self.assertLessEqual(info['sides'][0]['b'], info['cmp']['b'] + 2)
            self.assertLessEqual(info['sides'][1]['b'], info['cmp']['b'] + 2)
            self.assertGreaterEqual(info['sides'][0]['l'], -2)
            self.assertLessEqual(info['sides'][1]['r'], 1922)
            self.assertLessEqual(info['h2']['b'], min(s['t'] for s in info['sides']) + 2, f'{sid} title overlap')
            for k, side in enumerate(info['sides']):
                key = 'ab'[k]
                want_bg = info['or'] if key == want else info['ink']
                self.assertEqual(parse_rgb(side['bg']), parse_rgb(want_bg), f'{sid} side {key} colour {side}')
                self.assertEqual(side['hi'], key == want)
                self.assertLessEqual(side['val']['b'], side['b'] + 1, f'{sid} number off side')
            self.assertGreaterEqual(contrast(parse_rgb(info['ver']['col']), parse_rgb(info['ver']['bg'])), 4.5,
                                    f'{sid} verdict contrast: {info["ver"]}')
        self.show('num', full=True)
        self.pg.wait_for_timeout(80)
        num = self.pg.evaluate("""()=>{const s=document.getElementById('num');const r=e=>{const b=e.getBoundingClientRect();
          return {l:b.left,t:b.top,r:b.right,b:b.bottom};};
          const b=s.querySelector('.big b'), u=s.querySelector('.big span'), say=s.querySelector('.say');
          const one=r(s.querySelector('.one'));
          return {one, b:r(b), u:r(u), say:r(say), bfs:parseFloat(getComputedStyle(b).fontSize),
            ufs:parseFloat(getComputedStyle(u).fontSize)};}""")
        self.assertGreaterEqual(num['bfs'], 300, f'number too small: {num}')
        self.assertGreaterEqual(num['ufs'], 40, f'number unit tiny: {num}')
        self.assertGreaterEqual(num['u']['t'], num['b']['b'] - 1, f'unit over number: {num}')
        self.assertGreaterEqual(num['say']['t'], num['u']['b'] + 8, f'say over unit: {num}')
        self.assertLessEqual(num['say']['b'], num['one']['b'] - 80, f'say off number box: {num}')
        for sid, maxh in (('pts2', 300), ('stp2', 620)):
            self.show(sid, full=True)
            self.pg.wait_for_timeout(80)
            cards = self.pg.evaluate("""(sid)=>[...document.querySelectorAll('#'+sid+' li')].map(li=>{
              const b=li.getBoundingClientRect();return {t:b.top,b:b.bottom,h:b.height,l:b.left,r:b.right};})""", sid)
            self.assertEqual(len(cards), 2)
            for c in cards:
                self.assertLess(c['h'], maxh, f'{sid} card still stretches: {cards}')
                self.assertGreater(c['t'], 300, f'{sid} cards should sit inside the body: {cards}')
                self.assertLess(c['b'], 1000, f'{sid} card runs low: {cards}')
        self.show('small', full=True)
        self.pg.wait_for_timeout(80)
        tbl = self.pg.evaluate("""()=>{const t=document.querySelector('#small table');
          const b=t.getBoundingClientRect();return {fs:parseFloat(getComputedStyle(t).fontSize),
            r:b.right,b:b.bottom};}""")
        self.assertGreaterEqual(tbl['fs'], 56, f'small table still small: {tbl}')
        self.assertLessEqual(tbl['r'], 1922)
        self.assertLessEqual(tbl['b'], 1080)
        self.assertEqual(self.errs, [])

    def test_16_arabic_breaks_letter_spacing_and_step_digits(self):
        items = [
            {'head': 'الْمُسْتَقْبَلِيَّاتُالْمُتَعَدِّدَةُالْمُتَرَابِطَةُ',
             'text': 'كلمة طويلة مع علامات التشكيل توضع داخل بطاقة.'},
            {'head': 'طريق آخر', 'text': 'نص قصير يشرح الفكرة بوضوح.'},
            {'head': 'سبب ثالث', 'text': 'نص آخر داخل البطاقة.'},
            {'head': 'سبب رابع', 'text': 'نص رابع داخل البطاقة.'},
            {'head': 'سبب خامس', 'text': 'نص خامس داخل البطاقة.'},
            {'head': 'سبب سادس', 'text': 'نص سادس داخل البطاقة.'},
        ]
        deck = {'title': 'عربي', 'dir': 'rtl', 'lang': 'ar', 'locale': 'ar-EG',
                'words': {'next': 'التالية', 'hands': 'صوت', 'example': 'أصوات تجريبية',
                          'question': 'سؤال', 'thanks': 'شكراً'},
                'sections': [{'title': 'قسم', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'title': 'شكراً', 'subtitle': 'ملاحظة قصيرة هنا.', 'notes': 'ملاحظة.'},
                    {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً لكم. أول ترام ينطلق في ٢٠٣١.',
                     'text': 'أسئلة وأفكار على الطاولة.', 'notes': 'ملاحظة.'},
                    {'id': 'points', 'type': 'points', 'title': 'ستة أسباب جعلت الأمر أصعب',
                     'items': items, 'notes': 'ملاحظة.'},
                    {'id': 'rule', 'type': 'statement', 'text': 'أول ترام ينطلق في', 'sub': 'ملاحظة قصيرة.',
                     'notes': 'ملاحظة.'},
                    {'id': 'steps', 'type': 'steps', 'title': 'خطوتان', 'items': [
                        {'when': 1, 'head': 'افتح الباب', 'text': 'مدخل واحد واضح.'},
                        {'when': 2, 'head': 'وجّه الطابور', 'text': 'شريط على الأرض.'}], 'notes': 'ملاحظة.'},
                    {'id': 'table', 'type': 'table', 'title': 'التكلفة حسب الحزمة',
                     'columns': ['الحزمة', 'تكلفة رأس المال', 'الصيانة السنوية'],
                     'rows': [['نقطة الميناء', '١٢٬٤٨٠٬٠٠٠', '٤١٠٬٠٠٠'],
                              ['سوق السمك', '٣٬٩٦٠٬٥٠٠', '١٢٨٬٤٠٠']], 'notes': 'ملاحظة.'},
                ]}]}
        f = self.tmp / 'ar-breaks'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'ar-breaks.html'))
        self.show('cover', full=True)
        self.pg.wait_for_timeout(80)
        cover = self.pg.evaluate("""()=>{const s=document.getElementById('cover'), w=s.querySelector('h1 .w');
          const h=s.querySelector('h1').getBoundingClientRect(), r=w.getBoundingClientRect();
          return {leftGap:r.left-h.left, rightGap:h.right-r.right, ls:getComputedStyle(w).letterSpacing};}""")
        self.assertIn(cover['ls'], ('0px', 'normal'), f'Arabic letter spacing {cover}')
        self.assertLessEqual(abs(cover['leftGap'] - cover['rightGap']), 8, f'one word not centred: {cover}')
        self.show('thanks', full=True)
        self.pg.wait_for_timeout(80)
        thanks = self.pg.evaluate("""()=>{const s=document.getElementById('thanks');
          const ws=[...s.querySelectorAll('h1 .w')];
          return {lines:ws.map(n=>{const b=n.getBoundingClientRect();
            return {t:n.textContent.trim(), w:b.width, l:b.left, r:b.right,
              words:n.textContent.trim().split(/\\s+/).length};}),
            ls:ws.map(n=>getComputedStyle(n).letterSpacing)};}""")
        self.assertTrue(2 <= len(thanks['lines']) <= 4, f'thanks lines: {thanks}')
        self.assertTrue(all(x['words'] > 1 for x in thanks['lines']), f'lonely word on a wall line: {thanks}')
        widths = [x['w'] for x in thanks['lines']]
        self.assertLessEqual(max(widths), min(widths) * 2.1, f'thanks lines unbalanced: {thanks}')
        self.assertTrue(all(x in ('0px', 'normal') for x in thanks['ls']), f'Arabic letter spacing {thanks["ls"]}')
        self.show('points', full=True)
        self.pg.wait_for_timeout(80)
        pts = self.pg.evaluate("""()=>{const s=document.getElementById('points');
          const r=e=>{const b=e.getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom};};
          return {ls:[...s.querySelectorAll('h2,.pts h3,.pts p')].map(e=>getComputedStyle(e).letterSpacing),
            cards:[...s.querySelectorAll('.pts li')].map(li=>{const cb=r(li), h=li.querySelector('h3'), p=li.querySelector('p');
              return {li:cb, h:r(h), p:r(p), hfs:parseFloat(getComputedStyle(h).fontSize),
                hs:h.scrollWidth, hc:h.clientWidth, hb:r(h).b, pb:r(p).b, lb:cb.b};})};}""")
        self.assertTrue(all(x in ('0px', 'normal') for x in pts['ls']), f'letter spacing on Arabic: {pts["ls"]}')
        for c in pts['cards']:
            self.assertLessEqual(c['h']['r'], c['li']['r'] + 1)
            self.assertGreaterEqual(c['h']['l'], c['li']['l'] - 1)
            self.assertLessEqual(c['h']['b'], c['lb'] + 1, f'point heading over card: {c}')
            self.assertLessEqual(c['pb'], c['lb'] + 1, f'point text over card: {c}')
            self.assertGreaterEqual(c['hfs'], 26)
        self.show('rule', full=True)
        self.pg.wait_for_timeout(80)
        two = self.pg.evaluate("""()=>[...document.querySelectorAll('#rule .say .w')].map(n=>({
          t:n.textContent.trim(), w:n.getBoundingClientRect().width}))""")
        self.assertEqual(len(two), 2, f'two-word Arabic title not split into two balanced lines: {two}')
        self.assertLessEqual(max(x['w'] for x in two), min(x['w'] for x in two) * 2.2, f'unbalanced: {two}')
        self.show('steps', full=True)
        self.pg.wait_for_timeout(80)
        steps = self.pg.evaluate("""()=>[...document.querySelectorAll('#steps .stp .n')].map(n=>({
          t:n.textContent.trim(), cls:n.className, fs:parseFloat(getComputedStyle(n).fontSize)}))""")
        self.assertEqual([x['t'] for x in steps], ['١', '٢'], f'step digits not Arabic: {steps}')
        self.assertTrue(all('arword' not in x['cls'] and x['fs'] >= 100 for x in steps), f'step digits: {steps}')
        self.show('table', full=True)
        self.pg.wait_for_timeout(80)
        tbl = self.pg.evaluate("""()=>{const s=document.getElementById('table');
          return {ls:[...s.querySelectorAll('thead th,td')].map(e=>getComputedStyle(e).letterSpacing),
            bad:[...s.querySelectorAll('thead th,td')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.textContent)};}""")
        self.assertTrue(all(x in ('0px', 'normal') for x in tbl['ls']), f'table letter spacing: {tbl["ls"]}')
        self.assertEqual(tbl['bad'], [], f'table cells overflow: {tbl["bad"]}')
        self.assertEqual(self.errs, [])

    def test_17_forced_colors_keep_chart_labels_and_lines(self):
        lines = [{'name': f'S{i}', 'points': [[0, i + 1], [1, i + 2]]} for i in range(1, 5)]
        deck = {'title': 'Colours', 'sections': [{'title': 'One', 'slides': [
            {'id': 'lines', 'type': 'chart', 'title': 'Four lines', 'caption': 'Lines', 'series': lines, 'notes': 'note'},
            {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'caption': 'Bars',
             'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}], 'notes': 'note'},
            {'id': 'explore', 'type': 'explore', 'title': 'Slider', 'caption': 'Value',
             'x': {'label': 'X', 'min': 1, 'max': 10, 'start': 2, 'end': 8, 'step': 1},
             'series': [{'name': 'One', 'expr': 'x'}], 'say': 'At {x} the value is {a}.', 'notes': 'note'},
        ]}]}
        f = self.tmp / 'forced'
        write_deck(f, deck)
        out = build.build(f, 'stage', self.tmp / 'forced.html')
        ctx = self.browser.new_context(viewport={'width': 1920, 'height': 1080}, forced_colors='active', reduced_motion='reduce')
        pg = ctx.new_page()
        try:
            pg.goto(Path(out).resolve().as_uri())
            pg.wait_for_function('document.documentElement.dataset.ready')
            pg.wait_for_timeout(80)
            for sid in ('lines', 'bars', 'explore'):
                pg.evaluate("(id)=>{const i=KIT.els.findIndex(e=>e.id===id);KIT.show(i,{full:true});KIT.finish();}", sid)
                pg.wait_for_timeout(150)
                info = pg.evaluate("""(id)=>{const s=document.getElementById(id);
                  const pr=document.createElement('div');pr.style.color='CanvasText';s.appendChild(pr);
                  const ct=getComputedStyle(pr).color;pr.remove();
                  const bg=getComputedStyle(document.documentElement).backgroundColor==='rgba(0, 0, 0, 0)'
                    ? 'rgb(255, 255, 255)' : getComputedStyle(document.documentElement).backgroundColor;
                  const texts=[...s.querySelectorAll('.cht text')].map(t=>({t:t.textContent,f:getComputedStyle(t).fill}));
                  const marks=[...s.querySelectorAll('.cht path')].filter(p=>p.matches('.dr,.tg,.mkline'))
                    .map(p=>({s:getComputedStyle(p).stroke}));
                  const bars=[...s.querySelectorAll('.cht rect')].map(r=>({f:getComputedStyle(r).fill}));
                  return {ct, bg, slideBg:getComputedStyle(s).backgroundColor, texts, marks, bars};}""", sid)
                self.assertTrue(info['texts'], f'{sid}: no chart labels')
                for tx in info['texts']:
                    self.assertEqual(tx['f'], info['ct'], f'{sid}: label not CanvasText: {tx}')
                for mk in info['marks']:
                    self.assertNotIn(mk['s'], ('none', '', 'rgba(0, 0, 0, 0)'), f'{sid}: mark hidden: {mk}')
                for bar in info['bars']:
                    self.assertNotIn(bar['f'], ('none', '', 'rgba(0, 0, 0, 0)'), f'{sid}: bar hidden: {bar}')
        finally:
            ctx.close()

    def test_18_arabic_multiline_ink_clears_neighbouring_lines(self):
        deck = {'title': 'اختبار', 'dir': 'rtl', 'lang': 'ar', 'locale': 'ar-EG',
                'words': {'next': 'التالية', 'hands': 'صوت', 'example': 'أصوات تجريبية',
                          'question': 'سؤال', 'thanks': 'شكراً'},
                'sections': [{'title': 'قسم', 'slides': [
                    {'id': 'cover', 'type': 'cover',
                     'title': 'الْمُسْتَقْبَلِيَّاتُ الْمُتَعَدِّدَةُ وَالْخُطَطُ الْجَدِيدَةُ لِلْمَدِينَةِ',
                     'subtitle': 'نَصٌّ تَوْضِيحِيٌّ قَصِيرٌ.', 'notes': 'ملاحظة.'},
                    {'id': 'section', 'type': 'section',
                     'title': 'الْخَطُّ الطَّوِيلُ وَالْمُتَأَنِّي', 'notes': 'ملاحظة.'},
                    {'id': 'statement', 'type': 'statement',
                     'text': 'لَا تَضِفْ شُبَّاكًا. أَزِلْ طَابُورَيْنِ مِنَ الْقَاعَةِ.',
                     'sub': 'جُمْلَةٌ قَصِيرَةٌ.', 'notes': 'ملاحظة.'},
                    {'id': 'quote', 'type': 'quote',
                     'text': 'أَمْضَيْنَا تِسْعَ سَنَوَاتٍ نَتَنَاقَشُ حَوْلَ خَطٍّ لَهُ اسْمٌ وَمَسَارٌ وَطَابُورٌ مِنَ النَّاسِ يَنْتَظِرُونَهُ كُلَّ صَبَاحٍ.',
                     'who': 'د. عَبْدُ الرَّحْمَنِ', 'role': 'رَئِيسُ الْبَلَدِيَّةِ', 'notes': 'ملاحظة.'},
                    {'id': 'points', 'type': 'points', 'title': 'أَسْبَابٌ جَعَلَتِ الْأَمْرَ أَصْعَبَ',
                     'items': [
                         {'head': 'الْمُسْتَقْبَلِيَّاتُ الْمُتَعَدِّدَةُ', 'text': 'نَصٌّ طَوِيلٌ فِي الْبِطَاقَةِ الْأُولَى.'},
                         {'head': 'طَرِيقٌ آخَرُ', 'text': 'نَصٌّ قَصِيرٌ فِي الْبِطَاقَةِ الثَّانِيَةِ.'},
                         {'head': 'سَبَبٌ ثَالِثٌ', 'text': 'نَصٌّ آخَرُ فِي الْبِطَاقَةِ الثَّالِثَةِ.'}],
                     'notes': 'ملاحظة.'},
                    {'id': 'thanks', 'type': 'thanks',
                     'title': 'شُكْرًا لَكُمْ عَلَى الْحُضُورِ وَالْمُشَارَكَةِ',
                     'text': 'أَسْئِلَةٌ وَأَفْكَارٌ عَلَى الطَّاوِلَةِ.', 'notes': 'ملاحظة.'},
                ]}]}
        f = self.tmp / 'ar-ink'
        write_deck(f, deck)
        self.open(build.build(f, 'stage', self.tmp / 'ar-ink.html'))
        for sid in ('cover', 'section', 'statement', 'quote', 'thanks'):
            self.show(sid, full=True)
            self.pg.wait_for_timeout(80)
            res = self.pg.evaluate("""(sid)=>{
              const s=document.getElementById(sid), cv=document.createElement('canvas'), cx=cv.getContext('2d');
              const out=[];
              const inkLine=(e,text)=>{
                const cs=getComputedStyle(e), fs=parseFloat(cs.fontSize), lh=parseFloat(cs.lineHeight)||fs;
                cx.font=`${cs.fontWeight} ${fs}px ${cs.fontFamily}`;
                const m=cx.measureText(text||e.textContent);
                const b=e.getBoundingClientRect();
                const fa=m.fontBoundingBoxAscent, fd=m.fontBoundingBoxDescent;
                const base=b.top+(lh-(fa+fd))/2+fa;
                return {top:base-m.actualBoundingBoxAscent, bottom:base+m.actualBoundingBoxDescent, fs, lh, box:b};
              };
              const poster=(el,label)=>{
                const spans=[...el.querySelectorAll('.w')];
                if(spans.length<2)return;
                const ls=spans.map(sp=>({t:sp.textContent, ...inkLine(sp,sp.textContent)}));
                const gaps=[]; for(let i=1;i<ls.length;i++)gaps.push(ls[i].top-ls[i-1].bottom);
                out.push({label, lines:ls.length, gaps});
              };
              if(sid==='quote'){
                const q=s.querySelector('.qtext'), cs=getComputedStyle(q);
                cx.font=`${cs.fontWeight} ${parseFloat(cs.fontSize)}px ${cs.fontFamily}`;
                const rg=document.createRange(); rg.selectNodeContents(q.querySelector('.qsay')||q);
                const seen=new Set(); const rects=[...rg.getClientRects()].filter(r=>r.width>2&&r.height>2)
                  .filter(r=>{const k=Math.round(r.top);if(seen.has(k))return false;seen.add(k);return true;});
                const m=cx.measureText((q.querySelector('.qsay')||q).textContent.trim());
                const spaces=[]; for(let i=1;i<rects.length;i++)spaces.push(rects[i].top-rects[i-1].top);
                out.push({label:'.qtext', lines:rects.length,
                  ratio:parseFloat(cs.lineHeight)/parseFloat(cs.fontSize),
                  spacing:Math.min(...spaces), need:m.actualBoundingBoxAscent+m.actualBoundingBoxDescent});
              } else {
                const map={cover:['h1','.sub'], section:['h2'], statement:['.say','.sub'],
                  thanks:['h1','.sub']};
                for(const sel of map[sid]||[]){
                  s.querySelectorAll(sel).forEach(e=>{
                    if(e.matches('h1,h2,.say')||e.querySelectorAll('.w').length>1) poster(e,sel);
                    else if(e.textContent.trim()){
                      const cs=getComputedStyle(e), fs=parseFloat(cs.fontSize);
                      cx.font=`${cs.fontWeight} ${fs}px ${cs.fontFamily}`;
                      const mm=cx.measureText(e.textContent.trim());
                      const rg=document.createRange(); rg.selectNodeContents(e);
                      const rs=[...rg.getClientRects()].filter(r=>r.width>2&&r.height>2);
                      if(rs.length>1){
                        const lineH=parseFloat(cs.lineHeight)||fs;
                        out.push({label:sel, lines:rs.length, spacing:lineH,
                          need:mm.actualBoundingBoxAscent+mm.actualBoundingBoxDescent, fs});
                      }
                    }
                  });
                }
              }
              return out;
            }""", sid)
            self.assertTrue(res, f'{sid}: no multi-line Arabic text measured')
            for blk in res:
                if 'gaps' in blk:
                    for g in blk['gaps']:
                        self.assertGreaterEqual(g, -1.0, f'{sid} {blk["label"]} lines touch: {blk}')
                elif blk['label'] == '.qtext':
                    self.assertGreaterEqual(blk['lines'], 2, f'quote has one line: {blk}')
                    self.assertGreaterEqual(blk['ratio'], 1.4, f'quote line height: {blk}')
                    self.assertGreaterEqual(blk['spacing'] + 1, blk['need'], f'quote lines touch: {blk}')
                else:
                    self.assertGreaterEqual(blk['spacing'] + 1, blk['need'],
                                            f'{sid} {blk["label"]} lines touch: {blk}')
        self.assertEqual(self.errs, [])

    def test_19_chart_highlight_is_the_strongest_on_every_ground(self):
        lines = [{'name': f'Line {i}', 'points': [[0, i + 1], [1, i + 2]],
                  'hi': i == 1} for i in range(1, 5)]
        bars = [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True},
                {'label': 'C', 'value': 4}]
        slides = [
            {'id': 'cover', 'type': 'cover', 'title': 'Charts', 'notes': 'note'},
            {'id': 'f1', 'type': 'statement', 'text': 'One filler line.', 'sub': 'x', 'notes': 'note'},
            {'id': 'f2', 'type': 'statement', 'text': 'Two filler line.', 'sub': 'x', 'notes': 'note'},
            {'id': 'b0', 'type': 'chart', 'title': 'Bars orange', 'caption': 'Bars', 'data': bars, 'notes': 'note'},
            {'id': 'b1', 'type': 'chart', 'title': 'Bars black', 'caption': 'Bars', 'data': bars, 'notes': 'note'},
            {'id': 'b2', 'type': 'chart', 'title': 'Bars white', 'caption': 'Bars', 'data': bars, 'notes': 'note'},
            {'id': 'l0', 'type': 'chart', 'title': 'Lines orange', 'caption': 'Lines', 'series': lines, 'notes': 'note'},
            {'id': 'l1', 'type': 'chart', 'title': 'Lines black', 'caption': 'Lines', 'series': lines, 'notes': 'note'},
            {'id': 'l2', 'type': 'chart', 'title': 'Lines white', 'caption': 'Lines', 'series': lines, 'notes': 'note'},
        ]
        deck = {'title': 'Charts', 'sections': [{'title': 'One', 'slides': slides}]}
        made = []
        for name in ('plain', 'brand'):
            f = self.tmp / f'hi-{name}'
            write_deck(f, dict(deck, brand='brand.json') if name == 'brand' else deck)
            if name == 'brand':
                (f / 'brand.json').write_text(json.dumps({'accent': '#8B3DFF'}), encoding='utf-8')
            made.append((name, build.build(f, 'stage', self.tmp / f'hi-{name}.html')))
        grounds = {}
        for name, out in made:
            self.open(out)
            for sid in ('b0', 'b1', 'b2', 'l0', 'l1', 'l2'):
                self.show(sid, full=True)
                self.pg.wait_for_timeout(80)
                info = self.pg.evaluate("""(sid)=>{
                  const s=document.getElementById(sid), bg=getComputedStyle(s).backgroundColor;
                  const rv=v=>{const d=document.createElement('div');d.style.color='var('+v+')';s.appendChild(d);
                    const c=getComputedStyle(d).color;d.remove();return c;};
                  if(sid[0]==='b'){
                    const rs=[...s.querySelectorAll('.cht rect')].map(r=>({fill:getComputedStyle(r).fill,
                      stroke:getComputedStyle(r).stroke, sw:parseFloat(getComputedStyle(r).strokeWidth)||0}));
                    return {bg, ink:rv('--ink'), hi:rv('--hi'), bar:rv('--bar'), kind:'bars', rs};
                  }
                  const ps=[...s.querySelectorAll('.cht path.dr')].map(p=>({stroke:getComputedStyle(p).stroke,
                    sw:parseFloat(getComputedStyle(p).strokeWidth)}));
                  const labels=[...s.querySelectorAll('.cht text')].filter(t=>t.textContent.trim().length>3)
                    .map(t=>({t:t.textContent.trim(), f:getComputedStyle(t).fill}));
                  return {bg, ink:rv('--ink'), hi:rv('--hi'), kind:'lines', ps, labels};
                }""", sid)
                grounds[(name, sid)] = parse_rgb(info['bg'])
                onColourGround = sid in ('b0', 'l0')
                if info['kind'] == 'bars':
                    self.assertGreaterEqual(len(info['rs']), 2)
                    hi = [r for r in info['rs'] if r['stroke'] != 'none' and r['sw'] > 1]
                    self.assertEqual(len(hi), 1, f'{name} {sid}: highlight bar not marked: {info["rs"]}')
                    hi_c = contrast(parse_rgb(hi[0]['fill']), parse_rgb(info['bg']))
                    want_hi = info['ink'] if onColourGround else info['hi']
                    self.assertEqual(parse_rgb(hi[0]['fill']), parse_rgb(want_hi),
                                     f'{name} {sid}: highlight bar colour {hi[0]["fill"]} want {want_hi}')
                    for r in info['rs']:
                        c = contrast(parse_rgb(r['fill']), parse_rgb(info['bg']))
                        if r is not hi[0]:
                            self.assertGreaterEqual(c, 3.0, f'{name} {sid}: quiet bar too faint: {r}')
                            self.assertNotEqual(parse_rgb(r['fill']), parse_rgb(hi[0]['fill']))
                            if onColourGround:
                                self.assertGreater(hi_c, c + .15,
                                                   f'{name} {sid}: highlight bar not strongest ({hi_c} vs {c})')
                    if not onColourGround:
                        self.assertNotEqual(parse_rgb(hi[0]['fill']), parse_rgb(info['ink']),
                                            f'{name} {sid}: highlight colour lost on white/black')
                else:
                    self.assertGreaterEqual(len(info['ps']), 4)
                    order = sorted(info['ps'], key=lambda p: p['sw'], reverse=True)
                    self.assertGreater(order[0]['sw'], order[1]['sw'],
                                       f'{name} {sid}: highlight line not thickest: {info["ps"]}')
                    hi_c = contrast(parse_rgb(order[0]['stroke']), parse_rgb(info['bg']))
                    want_hi = info['ink'] if onColourGround else info['hi']
                    self.assertEqual(parse_rgb(order[0]['stroke']), parse_rgb(want_hi),
                                     f'{name} {sid}: highlight line colour {order[0]["stroke"]} want {want_hi}')
                    for p in order[1:]:
                        c = contrast(parse_rgb(p['stroke']), parse_rgb(info['bg']))
                        self.assertGreaterEqual(c, 3.0, f'{name} {sid}: quiet line too faint: {p}')
                        if onColourGround:
                            self.assertGreater(hi_c, c + .15,
                                               f'{name} {sid}: highlight line not strongest ({hi_c} vs {c})')
                    self.assertEqual(len({parse_rgb(p['stroke']) for p in info['ps']}), len(info['ps']),
                                     f'{name} {sid}: line colours not distinct')
                    if not onColourGround:
                        self.assertNotEqual(parse_rgb(order[0]['stroke']), parse_rgb(info['ink']),
                                            f'{name} {sid}: highlight colour lost on white/black')
                        if sid == 'l2':
                            for tx in info.get('labels', []):
                                self.assertGreaterEqual(contrast(parse_rgb(tx['f']), parse_rgb(info['bg'])), 4.5,
                                                        f'{name} {sid}: series name contrast {tx}')
        self.assertEqual(grounds[('plain', 'b0')], '#ff5a1f')
        self.assertEqual(grounds[('plain', 'b1')], '#0b0a09')
        self.assertEqual(grounds[('plain', 'b2')], '#ffffff')
        self.assertEqual(grounds[('brand', 'b0')], '#8b3dff')
        self.assertEqual(grounds[('brand', 'l0')], '#8b3dff')
        self.assertEqual(self.errs, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
