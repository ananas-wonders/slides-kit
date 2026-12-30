#!/usr/bin/env python3
"""Control Room style checks: tokens, brand colour, geometry, contrast, cues and RTL."""
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import build  # noqa: E402
from kit import fonts  # noqa: E402

BRANDS = {
    'purple': ('#7B2CBF', '#5A1E8F', '#D0A6F5', '#FFFFFF'),
    'yellow': ('#F4D35E', '#7A5C00', '#F4D35E', '#0D2A2E'),
    'green': ('#0A6E5C', '#075748', '#5FD0B8', '#FFFFFF'),
}
TOKENS = ['--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi',
          '--bar', '--panel', '--focus', '--c1', '--ct1', '--c2', '--ct2',
          '--c3', '--ct3', '--c4', '--ct4']
ORANGE = [(217, 120, 0), (242, 165, 65), (176, 90, 0), (184, 98, 0)]


def rgb(s):
    s = str(s).strip()
    if s.startswith('#'):
        h = s[1:]
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    n = [float(x) for x in re.findall(r'[\d.]+', s)]
    return tuple(int(round(x)) for x in n[:3])


def css_rgb(c):
    return f'rgb({c[0]}, {c[1]}, {c[2]})'


def lum(c):
    def f(v):
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (f(v / 255) for v in c)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    a, b = sorted((lum(rgb(a)), lum(rgb(b))), reverse=True)
    return (a + .05) / (b + .05)


def dist(a, b):
    a, b = rgb(a), rgb(b)
    return math.dist(a, b)


class ControlRoomStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='control-room-'))
        cls.one = build.build(ROOT / 'examples/one-line-or-three', 'control-room', cls.tmp / 'one.html')
        cls.stress = build.build(ROOT / 'tests/stress', 'control-room', cls.tmp / 'stress.html')
        cls.full = build.build(ROOT / 'tests/decks/full', 'control-room', cls.tmp / 'full.html')
        cls.full_ar = build.build(ROOT / 'tests/decks/full-ar', 'control-room',
                                  cls.tmp / 'full-ar.html')
        cls.small = build.build(ROOT / 'tests/decks/small', 'control-room',
                                cls.tmp / 'small.html')
        cls.water = build.build(ROOT / 'examples/water-week', 'control-room',
                                cls.tmp / 'water.html')
        cls.brand_html = {}
        for name, (raw, ink, lit, on) in BRANDS.items():
            src = ROOT / 'examples/one-line-or-three'
            d = cls.tmp / f'brand-{name}'
            shutil.copytree(src, d)
            (d / 'custom.css').write_text(
                f'#stage{{--brand:{raw};--brand-ink:{ink};--brand-lit:{lit};--brand-on:{on}}}\n'
            )
            cls.brand_html[name] = build.build(d, 'control-room', cls.tmp / f'brand-{name}.html')
        four = cls.tmp / 'four'
        four.mkdir()
        deck = {
            'title': 'Four lines',
            'sections': [{'title': 'Charts', 'slides': [
                {'id': 'four', 'type': 'chart', 'title': 'Four series', 'caption': 'Four series',
                 'series': [
                     {'name': 'North', 'points': [[50, 3], [60, 4.5], [70, 7], [80, 12]]},
                     {'name': 'South', 'points': [[50, 2], [60, 3.5], [70, 5], [80, 8]]},
                     {'name': 'East', 'points': [[50, 1.5], [60, 2.5], [70, 4], [80, 6]]},
                     {'name': 'West', 'points': [[50, 1], [60, 2], [70, 3], [80, 5]]}], 'notes': 'x'},
                {'id': 'hi', 'type': 'chart', 'title': 'One highlighted', 'caption': 'One highlighted',
                 'series': [
                     {'name': 'North', 'points': [[50, 3], [60, 4.5], [70, 7], [80, 12]]},
                     {'name': 'South', 'hi': True, 'points': [[50, 2], [60, 3.5], [70, 5], [80, 9]]},
                     {'name': 'East', 'points': [[50, 1.5], [60, 2.5], [70, 4], [80, 6]]},
                     {'name': 'West', 'points': [[50, 1], [60, 2], [70, 3], [80, 5]]}], 'notes': 'x'},
            ]}],
        }
        (four / 'deck.json').write_text(json.dumps(deck))
        cls.four_default = build.build(four, 'control-room', cls.tmp / 'four-default.html')
        cls.four_brand = {}
        for name, (raw, ink, lit, on) in BRANDS.items():
            (four / 'custom.css').write_text(
                f'#stage{{--brand:{raw};--brand-ink:{ink};--brand-lit:{lit};--brand-on:{on}}}\n'
            )
            cls.four_brand[name] = build.build(four, 'control-room', cls.tmp / f'four-{name}.html')
        edge = cls.tmp / 'edge'
        edge.mkdir()
        edge_deck = {
            'title': 'Edge',
            'sections': [{'title': 'Edge', 'slides': [
                {'id': 'cmp2', 'type': 'compare', 'title': 'Two line verdict',
                 'a': {'head': 'Before', 'value': '27', 'unit': 'min', 'text': 'One note'},
                 'b': {'head': 'After', 'value': '8', 'unit': 'min', 'text': 'One note'},
                 'verdict': 'Nobody works faster. People simply stop getting stuck, and the work '
                            'is the same every single day of the week.',
                 'source': 'Queue model: random arrivals, three minutes per customer, no one switches',
                 'notes': 'x'},
                {'id': 'numsrc', 'type': 'number', 'title': 'Number with source', 'number': '136',
                 'unit': 'hours', 'text': 'of customer time saved in one busy day with three counters',
                 'source': 'Queue model: 54 customers an hour, each saving 19 minutes', 'notes': 'x'},
                {'id': 'state', 'type': 'statement', 'text': 'Remove two lines.',
                 'sub': 'Same staff, same customers, 19 minutes back for everyone.',
                 'source': 'Model note', 'notes': 'x'},
                {'id': 'cmpa', 'type': 'compare', 'title': 'First side wins', 'hi': 'a',
                 'a': {'head': 'Before', 'value': '27', 'unit': 'min'},
                 'b': {'head': 'After', 'value': '8', 'unit': 'min'}, 'notes': 'x'},
                {'id': 'cmpn', 'type': 'compare', 'title': 'No side wins', 'hi': 'none',
                 'a': {'head': 'Before', 'value': '27', 'unit': 'min'},
                 'b': {'head': 'After', 'value': '8', 'unit': 'min'}, 'notes': 'x'},
                {'id': 'expl', 'type': 'explore', 'title': 'Explore source', 'caption': 'Wait',
                 'x': {'label': 'Busy', 'min': 50, 'max': 95, 'start': 55, 'end': 90, 'step': 1, 'unit': '%'},
                 'series': [{'name': 'A', 'expr': 'x/10'}, {'name': 'B', 'expr': 'x/20'}],
                 'say': 'At {x}%: {a} and {b}.', 'source': 'Explore model note', 'notes': 'x'},
            ]}],
        }
        (edge / 'deck.json').write_text(json.dumps(edge_deck))
        cls.edge = build.build(edge, 'control-room', cls.tmp / 'edge.html')
        rtl = cls.tmp / 'rtl'
        shutil.copytree(ROOT / 'examples/one-line-or-three', rtl)
        d = json.loads((rtl / 'deck.json').read_text())
        d['dir'] = 'rtl'
        (rtl / 'deck.json').write_text(json.dumps(d, ensure_ascii=False))
        cls.rtl = build.build(rtl, 'control-room', cls.tmp / 'rtl.html')

        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.ctx = cls.browser.new_context(
            viewport={'width': 1920, 'height': 1080}, reduced_motion='reduce')
        cls.page = cls.ctx.new_page()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def load(self, path):
        self.page.goto(Path(path).resolve().as_uri())
        self.page.wait_for_function('document.documentElement.dataset.ready')
        self.page.wait_for_timeout(60)

    def show(self, sid):
        self.page.evaluate(
            "id=>{const i=KIT.els.findIndex(e=>e.id===id);KIT.show(i,{full:true})}", sid)
        self.page.wait_for_timeout(80)

    def show_type(self, cls):
        self.page.evaluate(
            "c=>{const i=KIT.els.findIndex(e=>e.classList.contains(c));KIT.show(i,{full:true})}", cls)
        self.page.wait_for_timeout(80)

    def show_before(self, sid):
        self.page.evaluate(
            "id=>{const i=KIT.els.findIndex(e=>e.id===id);KIT.show(i);KIT.finish()}", sid)
        self.page.wait_for_timeout(80)

    def tokens(self):
        names = TOKENS + ['--hi-lit', '--te', '--dk']
        return self.page.evaluate(
            """()=>{const c=getComputedStyle(document.getElementById('stage'));const o={};
            %s.forEach(n=>o[n]=c.getPropertyValue(n).trim());return o}""" % json.dumps(names))

    def test_tokens_contrast_and_no_stray_highlight_hex(self):
        self.load(self.one)
        t = self.tokens()
        for name in TOKENS:
            self.assertTrue(t.get(name), f'{name} is not defined')
        self.assertGreaterEqual(contrast(t['--ink'], t['--panel']), 4.5)
        self.assertGreaterEqual(contrast(t['--sub'], t['--bg']), 4.5)
        self.assertGreaterEqual(contrast(t['--hit'], t['--panel']), 4.5)
        self.assertGreaterEqual(contrast(t['--te'], t['--panel']), 4.5)
        self.assertGreaterEqual(contrast(t['--hi-lit'], t['--dk']), 4.5)
        self.assertGreaterEqual(contrast(t['--onhi'], t['--hi']), 4.5)
        series = [t[f'--c{i}'] for i in range(1, 5)]
        for i in range(4):
            self.assertGreaterEqual(contrast(t[f'--ct{i + 1}'], t['--panel']), 4.5)
            self.assertGreater(dist(series[i], t['--hi']), 40)
            self.assertGreater(dist(series[i], t['--hit']), 40)
            for j in range(i + 1, 4):
                self.assertGreater(dist(series[i], series[j]), 40)
        style_js = (ROOT / 'styles/control-room/style.js').read_text()
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', style_js))
        style_css = (ROOT / 'styles/control-room/style.css').read_text()
        token_block = re.search(r'#stage\s*\{.*?\}', style_css, re.S).group(0)
        outside = style_css.replace(token_block, '', 1)
        for lit in ('#D97800', '#F2A541', '#B86200', '#B05A00'):
            self.assertNotIn(lit.lower(), outside.lower())

    def test_points_close_the_gap_and_six_items_use_two_rows(self):
        self.load(self.stress)
        for sid in ('p2', 'p4', 'p6'):
            self.show(sid)
            data = self.page.evaluate(
                """()=>[...document.querySelectorAll('.slide.on .pts li')].map(li=>{
                const ic=li.querySelector('.ic').getBoundingClientRect();
                const h=li.querySelector('h3').getBoundingClientRect();
                return {gap:h.top-ic.bottom, top:Math.round(li.getBoundingClientRect().top)}})""")
            self.assertTrue(all(8 <= x['gap'] <= 70 for x in data), (sid, data))
            if sid == 'p6':
                self.assertEqual(len(data), 6)
                self.assertEqual(len({x['top'] for x in data}), 2)

    def test_statement_number_and_compare_panels(self):
        self.load(self.stress)
        self.show('state')
        st = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on'),ps=getComputedStyle(s,'::before');
            const tl=document.getElementById('tl').getBoundingClientRect();
            return {top:ps.top,bottom:ps.bottom,left:ps.left,right:ps.right,
            tl:[tl.left,tl.top,tl.right,tl.bottom],
            vis:getComputedStyle(document.getElementById('tl')).visibility}}""")
        self.assertEqual((st['top'], st['bottom'], st['left'], st['right']),
                         ('40px', '40px', '40px', '40px'))
        self.assertNotEqual(st['vis'], 'hidden')
        self.assertGreaterEqual(st['tl'][0], 40)
        self.assertLessEqual(st['tl'][2], 1880)
        self.assertGreaterEqual(st['tl'][1], 40)
        self.assertLessEqual(st['tl'][3], 1040)
        for sid in ('numx', 'num1'):
            self.show(sid)
            data = self.page.evaluate(
                """()=>{const p=document.querySelector('.slide.on .one .say'),r=p.getBoundingClientRect();
                const rg=document.createRange();rg.selectNodeContents(p);const t=rg.getBoundingClientRect();
                const src=document.querySelector('.slide.on .src');
                return {pc:(r.top+r.bottom)/2,tc:(t.top+t.bottom)/2,pb:r.bottom,
                        st:src?src.getBoundingClientRect().top:null}}""")
            self.assertLess(abs(data['pc'] - data['tc']), 30)
            if data['st'] is not None:
                self.assertGreaterEqual(data['st'], data['pb'])
        self.show('cmpx')
        cmp_data = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const src=s.querySelector('.src').getBoundingClientRect();
            const v=s.querySelector('.verdict').getBoundingClientRect();
            const val=s.querySelector('.side.a .val b');
            return {st:src.top,vb:v.bottom,col:getComputedStyle(val).color,
            bg:getComputedStyle(s.querySelector('.side.a')).backgroundColor}}""")
        self.assertGreaterEqual(cmp_data['st'], cmp_data['vb'])
        self.assertGreaterEqual(contrast(cmp_data['col'], cmp_data['bg']), 4.5)

    def test_source_outside_panels_and_two_line_verdict(self):
        self.load(self.edge)
        self.show('cmp2')
        data = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const v=s.querySelector('.verdict').getBoundingClientRect();
            const src=s.querySelector('.src').getBoundingClientRect();
            const rg=document.createRange();rg.selectNodeContents(s.querySelector('.verdict .run'));
            const lines=[...rg.getClientRects()].filter(r=>r.width>4);
            const ys=[...new Set(lines.map(r=>Math.round(r.top)))];
            const vt=[...lines].reduce((a,r)=>Math.min(a,r.top),1e9);
            const vb=[...lines].reduce((a,r)=>Math.max(a,r.bottom),-1e9);
            return {srcTop:src.top,vBottom:v.bottom,vTop:v.top,rows:ys.length,vt,vb}}""")
        self.assertEqual(data['rows'], 2)
        self.assertGreaterEqual(data['srcTop'], data['vBottom'])
        self.assertGreaterEqual(data['vt'], data['vTop'])
        self.assertLessEqual(data['vb'], data['vBottom'])
        self.show('numsrc')
        n = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');const r=s.querySelector('.one .say')
            .getBoundingClientRect(),src=s.querySelector('.src').getBoundingClientRect();
            return {pb:r.bottom,st:src.top}}""")
        self.assertGreaterEqual(n['st'], n['pb'])
        self.show('expl')
        e = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const src=s.querySelector('.src').getBoundingClientRect();
            const panels=[...s.querySelectorAll('.b,.sl,.say,.fig')]
              .map(e=>e.getBoundingClientRect());
            return {src:[src.left,src.top,src.right,src.bottom],
              panels:panels.map(p=>[p.left,p.top,p.right,p.bottom])}}""")
        for p in e['panels']:
            overlap = (min(e['src'][2], p[2]) - max(e['src'][0], p[0]) > 4 and
                       min(e['src'][3], p[3]) - max(e['src'][1], p[1]) > 4)
            self.assertFalse(overlap, (e['src'], p))
        self.show('state')
        s = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');const src=s.querySelector('.src');
            const sub=s.querySelector('.sub').getBoundingClientRect();return {col:getComputedStyle(src).color,
            bg:getComputedStyle(s.querySelector('.say')).color,
            st:src.getBoundingClientRect().top,sb:sub.bottom}}""")
        self.assertGreaterEqual(s['st'], s['sb'])

    def test_cover_and_section_art_are_equipment(self):
        self.load(self.one)
        self.show('cover')
        c = self.page.evaluate(
            """()=>{const svg=document.querySelector('.slide.on .art svg');
            return {texts:svg.querySelectorAll('text').length,
            lines:svg.querySelectorAll('line,polyline').length,
            panels:[...svg.querySelectorAll('rect')].filter(r=>r.getAttribute('rx')==='6').length,
            w:svg.getAttribute('width'),h:svg.getAttribute('height')}}""")
        self.assertEqual(c['texts'], 0)
        self.assertEqual(c['lines'], 0)
        self.assertGreaterEqual(c['panels'], 6)
        self.show_type('t-section')
        s = self.page.evaluate(
            """()=>{const svg=document.querySelector('.slide.on .art svg');
            return {texts:svg.querySelectorAll('text').length,
            lines:svg.querySelectorAll('line,polyline').length,
            w:svg.getAttribute('width'),h:svg.getAttribute('height')}}""")
        self.assertEqual(s['texts'], 0)
        self.assertEqual(s['lines'], 0)
        self.assertEqual((s['w'], s['h']), ('546', '770'))

    def test_vote_quiz_and_highlight_have_shape_cues(self):
        self.load(self.one)
        self.show('guess')
        v = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on'),w=s.querySelector('.vo.win');
            const c=getComputedStyle(w),b=getComputedStyle(w.querySelector('.bar i'));
            const others=[...s.querySelectorAll('.vo:not(.win) .bar i')]
              .map(e=>getComputedStyle(e).backgroundImage);
            return {n:s.querySelectorAll('.vo.win').length,ws:c.outlineStyle,ww:parseFloat(c.outlineWidth),
            bg:b.backgroundImage,others}}""")
        self.assertEqual(v['n'], 1)
        self.assertEqual(v['ws'], 'solid')
        self.assertGreaterEqual(v['ww'], 4)
        self.assertIn('repeating-linear-gradient', v['bg'])
        self.assertTrue(all(x == 'none' for x in v['others']))
        self.show('quiz')
        q = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on'),ok=s.querySelector('.opts .ok');
            const mark=ok.querySelector('.mark'),other=s.querySelector('.opts .no .mark');
            const sg=mark.querySelector('.sg');
            return {hidden:mark.hidden,display:getComputedStyle(mark).display,
            sign:sg.textContent.trim(),word:mark.querySelector('.wd').textContent.trim(),
            noSign:other.querySelector('.sg').textContent.trim(),
            oldCheck:getComputedStyle(ok.querySelector('.k'),'::after').content,
            oldText:getComputedStyle(ok.querySelector('.t'),'::after').content}}""")
        self.assertFalse(q['hidden'])
        self.assertNotEqual(q['display'], 'none')
        self.assertEqual(q['sign'], '✓')
        self.assertTrue(q['word'])
        self.assertEqual(q['noSign'], '✕')
        self.assertIn(q['oldCheck'], ('none', 'normal'))
        self.assertIn(q['oldText'], ('none', 'normal'))
        self.show('chart')
        ch = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on'),svg=s.querySelector('.cht');
            const pat=svg.querySelector('pattern#cr-hi');
            const hi=[...svg.querySelectorAll('rect')].find(r=>r.getAttribute('fill')==='url(#cr-hi)');
            const fills=[...svg.querySelectorAll('text.la')].map(t=>getComputedStyle(t).fill);
            return {pat:!!pat,hi:hi?hi.getAttribute('class'):null,fills,
            panel:getComputedStyle(s.querySelector('.fig')).backgroundColor}}""")
        self.assertTrue(ch['pat'])
        self.assertIsNotNone(ch['hi'])
        hit = self.tokens()['--hit']
        self.assertIn(css_rgb(rgb(hit)), ch['fills'])
        for f in ch['fills']:
            self.assertGreaterEqual(contrast(f, ch['panel']), 4.5)
        self.load(self.four_default)
        self.show('hi')
        line = self.page.evaluate(
            """()=>{const p=document.querySelector('.slide.on .cht path[stroke="var(--hi)"]');
            const s=getComputedStyle(p);
            return {stroke:s.stroke,dash:s.strokeDasharray,w:parseFloat(s.strokeWidth)}}""")
        self.assertEqual(rgb(line['stroke']), rgb(self.tokens()['--hit']))
        self.assertNotIn(',', line['dash'], 'a dashed line reads as a forecast')
        self.assertGreaterEqual(line['w'], 14)

    def test_brand_colours_take_every_highlight_and_keep_series_apart(self):
        for name, (raw, ink, lit, on) in BRANDS.items():
            raw, ink, lit, on = map(rgb, (raw, ink, lit, on))
            with self.subTest(brand=name):
                self.load(self.brand_html[name])
                t = self.tokens()
                self.assertEqual(rgb(t['--hi']), raw)
                self.assertEqual(rgb(t['--hit']), ink)
                self.assertEqual(rgb(t['--hi-lit']), lit)
                self.assertEqual(rgb(t['--onhi']), on)
                self.show('cover')
                cover = self.page.evaluate(
                    """()=>{const els=[...document.querySelectorAll('.slide.on .art svg *')];
                    return {fills:els.map(e=>getComputedStyle(e).fill),
                    strokes:els.map(e=>getComputedStyle(e).stroke)}}""")
                self.assertIn(css_rgb(raw), cover['fills'])
                self.assertIn(css_rgb(lit), cover['fills'])
                self.show_type('t-section')
                sec = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    const els=[...s.querySelectorAll('.art svg *')];
                    return {nx:getComputedStyle(s.querySelector('.nx')).color,
                    fills:els.map(e=>getComputedStyle(e).fill)}}""")
                self.assertEqual(rgb(sec['nx']), lit)
                self.assertIn(css_rgb(lit), sec['fills'])
                self.show('compare')
                cmp_col = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    return {hi:getComputedStyle(s.querySelector('.side.hi .val b')).color,
                    base:getComputedStyle(s.querySelector('.side:not(.hi) .val b')).color}}""")
                self.assertEqual(rgb(cmp_col['hi']), ink)
                self.assertEqual(rgb(cmp_col['base']), rgb(t['--te']))
                self.show('number')
                num = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    const b=s.querySelector('.one .big b');
                    return {col:getComputedStyle(b).color,
                    bg:getComputedStyle(s.querySelector('.one .big')).backgroundColor}}""")
                self.assertEqual(rgb(num['col']), lit)
                self.assertGreaterEqual(contrast(num['col'], num['bg']), 4.5)
                self.show('quiz')
                quiz = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    return {kick:getComputedStyle(s.querySelector('.kick')).color,
                    cd:getComputedStyle(s.querySelector('.cd i')).backgroundColor,
                    kbg:getComputedStyle(s.querySelector('.opts .ok .k')).backgroundColor,
                    kcol:getComputedStyle(s.querySelector('.opts .ok .k')).color}}""")
                self.assertEqual(rgb(quiz['kick']), lit)
                self.assertEqual(rgb(quiz['cd']), lit)
                self.assertEqual(rgb(quiz['kbg']), lit)
                self.assertGreaterEqual(contrast(quiz['kcol'], quiz['kbg']), 4.5)
                self.show('steps')
                steps = self.page.evaluate(
                    """()=>[...document.querySelectorAll('.slide.on .stp .n')]
                    .map(n=>{const c=getComputedStyle(n);return {bg:c.backgroundColor,
                    col:c.color}})""")
                self.assertEqual(len({s['bg'] for s in steps}), 1)
                self.assertNotEqual(rgb(steps[0]['bg']), raw)
                self.assertGreaterEqual(contrast(steps[0]['col'], steps[0]['bg']), 4.5)
                self.show('guess')
                vote = self.page.evaluate(
                    """()=>{const w=document.querySelector('.slide.on .vo.win');
                    return {outline:getComputedStyle(w).outlineColor,
                    bg:getComputedStyle(w.querySelector('.bar i')).backgroundImage}}""")
                self.assertEqual(rgb(vote['outline']), ink)
                self.assertIn(css_rgb(raw), vote['bg'])
                self.show('chart')
                chart = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    const pat=s.querySelector('.cht pattern#cr-hi');
                    const fills=[...s.querySelectorAll('.cht text.la')].map(t=>getComputedStyle(t).fill);
                    const rect=pat?pat.querySelector('rect'):null;
                    return {fills, patFill:rect?getComputedStyle(rect).fill:null}}""")
                self.assertIn(css_rgb(ink), chart['fills'])
                if chart['patFill']:
                    self.assertEqual(rgb(chart['patFill']), ink)
                burnt = self.page.evaluate(
                    """(orange)=>{const bad=[];
                    const props=['color','backgroundColor','fill','stroke'];
                    document.querySelectorAll('#stage .slide *').forEach(e=>{
                      const c=getComputedStyle(e);props.forEach(p=>{
                        if(orange.includes(c[p]))bad.push(e.className.baseVal||e.className||e.tagName)})});
                    return bad}""", [css_rgb(c) for c in ORANGE])
                self.assertEqual(burnt, [])
                self.load(self.four_brand[name])
                self.show('four')
                strokes = self.page.evaluate(
                    """()=>[...document.querySelectorAll('.slide.on .cht path.dr')]
                    .map(p=>getComputedStyle(p).stroke)""")
                self.assertEqual(len(strokes), 4)
                self.assertEqual(len({rgb(s) for s in strokes}), 4)
                for i in range(4):
                    self.assertGreater(dist(strokes[i], raw), 40)
                    for j in range(i + 1, 4):
                        self.assertGreater(dist(strokes[i], strokes[j]), 40)
                self.show('hi')
                hi = self.page.evaluate(
                    """()=>{const ps=[...document.querySelectorAll('.slide.on .cht path.dr')];
                    return ps.map(p=>{const c=getComputedStyle(p);
                    return {s:c.stroke,d:c.strokeDasharray,
                    w:parseFloat(c.strokeWidth)}})}""")
                hi_line = next(x for x in hi if x['w'] > 10)
                self.assertEqual(rgb(hi_line['s']), ink)
                self.assertNotIn(',', hi_line['d'], 'a dashed line reads as a forecast')
                for x in hi:
                    if x is hi_line:
                        continue
                    self.assertGreater(dist(x['s'], hi_line['s']), 20)
                    self.assertGreater(dist(x['s'], raw), 40)

    def test_layout_mirrors_and_font_suits_arabic(self):
        self.load(self.one)
        ltr = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');return {
            font:getComputedStyle(s).fontFamily}}""")
        latin = fonts.neutral_family('IBM Plex Sans Condensed')
        arabic = fonts.neutral_family('IBM Plex Sans Arabic')
        self.assertLess(ltr['font'].index(latin), ltr['font'].index(arabic))
        self.show('cover')
        ltr_cover = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');const h=s.querySelector('h1');
            const a=s.querySelector('.art').getBoundingClientRect();const hr=h.getBoundingClientRect();
            return {ratio:parseFloat(getComputedStyle(h).lineHeight)/parseFloat(getComputedStyle(h).fontSize),
            artLeft:a.left,hLeft:hr.left}}""")
        self.show('explore')
        ltr_expl = self.page.evaluate(
            """()=>{const sl=document.querySelector('.slide.on .sl'),
            kn=document.querySelector('.slide.on .knb'),
            b=document.querySelector('.slide.on .bar');const c=getComputedStyle(sl);
            return {pl:parseFloat(c.paddingLeft),pr:parseFloat(c.paddingRight),
            kn:getComputedStyle(kn).outlineColor}}""")
        self.show('quiz')
        ltr_cd = self.page.evaluate(
            """()=>{const e=document.querySelector('.slide.on .cd i'),c=getComputedStyle(e);
            return {to:c.transformOrigin,w:e.getBoundingClientRect().width}}""")
        self.show('guess')
        ltr_bar = self.page.evaluate(
            """()=>{const e=document.querySelector('.slide.on .bar i'),c=getComputedStyle(e);
            return {to:c.transformOrigin,w:e.getBoundingClientRect().width}}""")
        self.show('compare')
        ltr_cmp = self.page.evaluate(
            """()=>{const a=document.querySelector('.slide.on .side.a').getBoundingClientRect(),
            b=document.querySelector('.slide.on .side.b').getBoundingClientRect();return a.left<b.left}""")
        ltr_tl = self.page.evaluate(
            "()=>document.getElementById('tl').getBoundingClientRect().left")
        ltr_sec = self.page.evaluate(
            """()=>{const i=KIT.els.findIndex(e=>e.classList.contains('t-section'));
            KIT.show(i,{full:true});const r=document.querySelector('.slide.on .art').getBoundingClientRect();
            return r.left}""")
        # pivot the same elements in the right-to-left build
        self.load(self.rtl)
        self.assertEqual(self.page.evaluate('document.documentElement.dir'), 'rtl')
        rtl_font = self.page.evaluate("()=>getComputedStyle(document.querySelector('.slide')).fontFamily")
        self.assertLess(rtl_font.index(latin), rtl_font.index(arabic))
        self.show('cover')
        rtl_cover = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');const h=s.querySelector('h1');
            const a=s.querySelector('.art').getBoundingClientRect();const hr=h.getBoundingClientRect();
            return {ratio:parseFloat(getComputedStyle(h).lineHeight)/parseFloat(getComputedStyle(h).fontSize),
            artLeft:a.left,hLeft:hr.left}}""")
        self.assertGreaterEqual(rtl_cover['ratio'], 1.1)
        self.assertGreater(rtl_cover['ratio'], ltr_cover['ratio'] + .1)
        self.assertLess(rtl_cover['artLeft'], rtl_cover['hLeft'])
        self.assertGreater(ltr_cover['artLeft'], ltr_cover['hLeft'])
        self.show('explore')
        rtl_expl = self.page.evaluate(
            """()=>{const c=getComputedStyle(document.querySelector('.slide.on .sl'));
            return {pl:parseFloat(c.paddingLeft),pr:parseFloat(c.paddingRight)}}""")
        self.assertEqual((ltr_expl['pl'], ltr_expl['pr']), (40, 60))
        self.assertEqual((rtl_expl['pl'], rtl_expl['pr']), (60, 40))
        self.show('quiz')
        rtl_cd = self.page.evaluate(
            """()=>{const e=document.querySelector('.slide.on .cd i'),c=getComputedStyle(e);
            return {to:c.transformOrigin,w:e.getBoundingClientRect().width}}""")
        self.assertNotEqual(ltr_cd['to'], rtl_cd['to'])
        self.assertAlmostEqual(float(rtl_cd['to'].split()[0].rstrip('px%')), 0, delta=1)
        self.show('guess')
        rtl_bar = self.page.evaluate(
            """()=>{const e=document.querySelector('.slide.on .bar i'),c=getComputedStyle(e);
            return {to:c.transformOrigin,w:e.getBoundingClientRect().width}}""")
        self.assertNotEqual(ltr_bar['to'], rtl_bar['to'])
        ltr_x = float(ltr_bar['to'].split()[0].rstrip('px%'))
        rtl_x = float(rtl_bar['to'].split()[0].rstrip('px%'))
        self.assertAlmostEqual(ltr_x, 0, delta=1)
        self.assertGreater(rtl_x, ltr_bar['w'] * .5)
        self.show('compare')
        rtl_cmp = self.page.evaluate(
            """()=>{const a=document.querySelector('.slide.on .side.a').getBoundingClientRect(),
            b=document.querySelector('.slide.on .side.b').getBoundingClientRect();return a.left>b.left}""")
        self.assertTrue(rtl_cmp)
        self.assertTrue(ltr_cmp)
        rtl_tl = self.page.evaluate("()=>document.getElementById('tl').getBoundingClientRect().left")
        self.assertLess(rtl_tl, 960)
        self.assertGreater(ltr_tl, 960)
        rtl_sec = self.page.evaluate(
            """()=>{const i=KIT.els.findIndex(e=>e.classList.contains('t-section'));
            KIT.show(i,{full:true});const r=document.querySelector('.slide.on .art').getBoundingClientRect();
            return r.left}""")
        self.assertLess(rtl_sec, 960)
        self.assertGreater(ltr_sec, 960)
        # every slide type in the right-to-left deck keeps its text inside the slide
        types = set()
        n = self.page.evaluate('KIT.els.length')
        for i in range(n):
            self.page.evaluate('i=>KIT.show(i,{full:true})', i)
            self.page.wait_for_timeout(30)
            out = self.page.evaluate(
                """()=>{const s=document.querySelector('.slide.on');
                const rects=[];
                s.querySelectorAll('h1,h2,h3,p,span,b,button,.k,.n,.who,.nx,.names,.src,.t,.sub').forEach(e=>{
                  if(e.closest('.cht'))return;
                  const c=getComputedStyle(e);
                  if(c.visibility==='hidden'||c.display==='none'||!e.textContent.trim())return;
                  const r=e.getBoundingClientRect();if(r.width<2||r.height<2)return;
                  rects.push([r.left,r.top,r.right,r.bottom])});
                return {type:s.className.match(/t-([a-z]+)/)[1],rects}}""")
            types.add(out['type'])
            for r in out['rects']:
                self.assertGreaterEqual(r[0], -2, (i, out['type'], r))
                self.assertGreaterEqual(r[1], -2, (i, out['type'], r))
                self.assertLessEqual(r[2], 1922, (i, out['type'], r))
                self.assertLessEqual(r[3], 1082, (i, out['type'], r))
        for needed in ('cover', 'section', 'vote', 'compare', 'explore', 'picture',
                       'points', 'number', 'chart', 'quiz', 'steps', 'statement', 'thanks'):
            self.assertIn(needed, types)

    def test_focus_ring_is_visible_on_every_ground(self):
        self.load(self.one)
        t = self.tokens()
        dark, light = rgb(t['--focus']), rgb(t['--panel'])
        grounds = [t['--bg'], t['--panel'], t['--dk'], t['--te'], t['--hi'],
                   t['--hi-lit'], '#7B2CBF', '#F4D35E', '#0A6E5C']
        for g in grounds:
            self.assertGreaterEqual(max(contrast(dark, g), contrast(light, g)), 3.0, g)
        self.show('explore')
        self.page.focus('.knb')
        focus = self.page.evaluate(
            """()=>{const c=getComputedStyle(document.querySelector('.slide.on .knb'));
            return {w:parseFloat(c.outlineWidth),col:c.outlineColor,sh:c.boxShadow}}""")
        self.assertGreaterEqual(focus['w'], 3)
        self.assertEqual(rgb(focus['col']), dark)
        self.assertIn(css_rgb(light), focus['sh'])
        self.page.evaluate(
            "id=>{const i=KIT.els.findIndex(e=>e.id===id);KIT.show(i)}", 'guess')
        self.page.wait_for_timeout(80)
        self.page.focus('.slide.on .tal button')
        focus2 = self.page.evaluate(
            """()=>{const c=getComputedStyle(document.querySelector('.slide.on .tal button'));
            return {w:parseFloat(c.outlineWidth),col:c.outlineColor,sh:c.boxShadow}}""")
        self.assertGreaterEqual(focus2['w'], 3)
        self.assertEqual(rgb(focus2['col']), dark)
        self.assertIn(css_rgb(light), focus2['sh'])

    def test_compare_highlight_follows_class_hi(self):
        self.load(self.edge)
        t = self.tokens()
        for sid, hi_side in (('cmpx', 'b'), ('cmpa', 'a'), ('cmpn', None)):
            self.show(sid)
            sides = self.page.evaluate(
                """()=>[...document.querySelectorAll('.slide.on .side')].map(e=>({
                hi:e.classList.contains('hi'),
                col:getComputedStyle(e.querySelector('.val b')).color}))""")
            self.assertEqual(len(sides), 2)
            for i, side in enumerate(sides):
                key = 'ab'[i]
                if key == hi_side:
                    self.assertTrue(side['hi'], (sid, key))
                    self.assertEqual(rgb(side['col']), rgb(t['--hit']), (sid, key))
                else:
                    self.assertFalse(side['hi'], (sid, key))
                    self.assertEqual(rgb(side['col']), rgb(t['--te']), (sid, key))

    def test_cover_with_logo_flows_meta_title_and_long_names(self):
        for path, sid in ((self.full, 'c-cover'), (self.full_ar, 'c-cover')):
            self.load(path)
            self.show(sid)
            d = self.page.evaluate(
                """()=>{const s=document.querySelector('.slide.on');
                const R=e=>{const r=e.getBoundingClientRect();return {l:r.left,t:r.top,
                  r:r.right,b:r.bottom,w:r.width,h:r.height}};
                const spans=[...s.querySelectorAll('.top span')].map(R);
                const names=[...s.querySelectorAll('.names span')].map(e=>({
                  ...R(e), fs:parseFloat(getComputedStyle(e).fontSize)}));
                return {rtl:getComputedStyle(s).direction==='rtl',
                  top:R(s.querySelector('.top')), h1:R(s.querySelector('h1')),
                  sub:R(s.querySelector('.sub')), names:R(s.querySelector('.names')),
                  spans, nameRects:names}}""")
            self.assertEqual(len(d['spans']), 2)
            for span in d['spans']:
                self.assertLessEqual(span['h'], 44, f'{path} meta line wraps: {d["spans"]}')
            self.assertLessEqual(d['top']['b'] + 8, d['h1']['t'])
            self.assertLessEqual(d['h1']['b'] + 8, d['sub']['t'])
            self.assertLessEqual(d['sub']['b'] + 8, d['names']['t'])
            self.assertLessEqual(d['names']['b'], 1040)
            self.assertGreaterEqual(len(d['nameRects']), 2)
            for name in d['nameRects']:
                self.assertGreaterEqual(name['fs'], 24)
                self.assertLessEqual(name['b'], 1040)
                if d['rtl']:
                    self.assertGreaterEqual(name['l'], 1000)
                    self.assertLessEqual(name['r'], 1880)
                else:
                    self.assertGreaterEqual(name['l'], 40)
                    self.assertLessEqual(name['r'], 920)

    def test_break_fits_and_timeline_reads_on_its_ground(self):
        self.load(self.full)
        self.show('c-break')
        d = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{const r=e.getBoundingClientRect();return {l:r.left,t:r.top,
              r:r.right,b:r.bottom}};
            const foot=s.querySelector('.brand-corner');const c=getComputedStyle(foot);
            const st=getComputedStyle(document.getElementById('stage'));
            return {clock:R(s.querySelector('.bclock')), side:R(s.querySelector('.bside')),
              foot:R(foot), footCol:c.color, bg:st.getPropertyValue('--bg').trim()}}""")
        self.assertLessEqual(d['clock']['b'], 920)
        self.assertLessEqual(d['side']['b'], 920)
        self.assertGreaterEqual(d['foot']['t'], d['clock']['b'])
        self.assertGreaterEqual(contrast(d['footCol'], d['bg']), 4.5)
        self.load(self.small)
        for sid in ('b-break', 'b-custom'):
            self.show(sid)
            light = self.page.evaluate(
                """()=>{const s=document.querySelector('.slide.on');const tl=document.getElementById('tl');
                const c=getComputedStyle(tl);const st=getComputedStyle(document.getElementById('stage'));
                const box=e=>{const r=e.getBoundingClientRect();return r.bottom};
                return {fs:parseFloat(c.fontSize), col:c.color,
                  bg:st.getPropertyValue('--bg').trim(),
                  bottom:Math.max(...[...s.querySelectorAll('.brk,.b')].map(box), 0)}}""")
            self.assertGreaterEqual(light['fs'], 24)
            self.assertGreaterEqual(contrast(light['col'], light['bg']), 4.5, sid)
            if sid == 'b-break':
                self.assertLessEqual(light['bottom'], 980)
        self.load(self.full)
        self.show('c-points')
        dark = self.page.evaluate(
            """()=>{const tl=document.getElementById('tl');const c=getComputedStyle(tl);
            const st=getComputedStyle(document.getElementById('stage'));
            return {fs:parseFloat(c.fontSize), col:c.color,
              bg:st.getPropertyValue('--dk').trim()}}""")
        self.assertGreaterEqual(dark['fs'], 24)
        self.assertGreaterEqual(contrast(dark['col'], dark['bg']), 4.5)

    def test_points_and_steps_have_equal_weight_and_ordered_text(self):
        self.load(self.full)
        t = self.tokens()
        self.show('c-points')
        pts = self.page.evaluate(
            """()=>[...document.querySelectorAll('.slide.on .pts li')]
            .map(e=>getComputedStyle(e).backgroundColor)""")
        self.assertEqual(len(pts), 6)
        self.assertEqual(len(set(pts)), 1)
        self.assertEqual(rgb(pts[0]), rgb(t['--panel']))
        self.show('c-steps')
        steps = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>e.getBoundingClientRect();
            const ns=[...s.querySelectorAll('.stp .n')], vs=[...s.querySelectorAll('.stp li>div')];
            return {nbg:ns.map(e=>getComputedStyle(e).backgroundColor),
              nb:ns.map(e=>R(e).bottom), dt:vs.map(e=>R(e).top),
              ht:vs.map(e=>R(e.querySelector('h3')).top)}}""")
        self.assertEqual(len(steps['nbg']), 6)
        self.assertEqual(len(set(steps['nbg'])), 1)
        self.assertLess(max(steps['nb']) - min(steps['nb']), 2)
        self.assertLess(max(steps['dt']) - min(steps['dt']), 2)
        self.assertLess(max(steps['ht']) - min(steps['ht']), 2)
        gap = steps['ht'][0] - steps['nb'][0]
        self.assertGreaterEqual(gap, 16)
        self.assertLessEqual(gap, 44)
        self.load(self.small)
        for sid, limit in (('b-points', 320), ('b-steps', 420)):
            self.show(sid)
            two = self.page.evaluate(
                """()=>{const s=document.querySelector('.slide.on');
                const rs=[...s.querySelectorAll('.pts li,.stp li')].map(e=>e.getBoundingClientRect());
                return {hs:rs.map(r=>r.height), cs:rs.map(r=>r.top+r.height/2)}}""")
            self.assertEqual(len(two['hs']), 2)
            self.assertLess(max(two['hs']), limit, sid)
            self.assertLess(abs(two['cs'][0] - 575), 35, sid)
            self.assertLess(abs(two['cs'][1] - 575), 35, sid)

    def test_chart_sentence_panel_hugs_text_and_chart_takes_width(self):
        self.load(self.water)
        self.show('trend')
        d = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{const r=e.getBoundingClientRect();return {l:r.left,t:r.top,
              r:r.right,b:r.bottom,w:r.width,h:r.height}};
            return {fig:R(s.querySelector('.fig')), say:R(s.querySelector('.say'))}}""")
        self.assertGreaterEqual(d['fig']['w'], 1300)
        self.assertLessEqual(d['say']['w'], 500)
        self.assertLessEqual(d['say']['h'], 260)
        self.assertLessEqual(d['say']['h'], d['fig']['h'] * .4)
        self.assertGreaterEqual(d['say']['l'], d['fig']['r'] + 10)
        self.load(self.full)
        self.show('c-bars')
        d = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{const r=e.getBoundingClientRect();return {w:r.width,h:r.height}};
            return {fig:R(s.querySelector('.fig')), say:R(s.querySelector('.say'))}}""")
        self.assertGreaterEqual(d['fig']['w'], 1300)
        self.assertLessEqual(d['say']['w'], 500)
        self.assertLessEqual(d['say']['h'], d['fig']['h'] * .65)

    def test_vote_without_drawings_is_compact_and_drawings_stay_in_place(self):
        self.load(self.small)
        self.show_before('b-vote')
        d = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{const r=e.getBoundingClientRect();return {t:r.top,b:r.bottom,
              l:r.left,r:r.right,w:r.width,h:r.height}};
            const cards=[...s.querySelectorAll('.vts .vo')];
            return {va:cards.filter(c=>c.querySelector('.va')).length,
              hs:cards.map(c=>c.getBoundingClientRect().height),
              cy:cards.map(c=>{const r=c.getBoundingClientRect();
                return r.top+r.height/2}),
              vts:R(s.querySelector('.vts')),
              gaps:cards.map(c=>c.querySelector('.tal').getBoundingClientRect().top -
                c.querySelector('h3').getBoundingClientRect().bottom)}}""")
        self.assertEqual(d['va'], 0)
        self.assertLess(max(d['hs']), 320)
        vc = d['vts']['t'] + d['vts']['h'] / 2
        for cy in d['cy']:
            self.assertLess(abs(cy - vc), 30)
        for gap in d['gaps']:
            self.assertLess(gap, 70)
        self.show('b-vote')
        group = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>e.getBoundingClientRect();
            const cards=[...s.querySelectorAll('.vts .vo')].map(R);
            const v=R(s.querySelector('.verdict'));
            const top=Math.min(...cards.map(c=>c.top));
            const bottom=Math.max(...cards.map(c=>c.bottom));
            return {top, bottom, vt:v.top, vb:v.bottom,
              text:s.querySelector('.verdict').textContent}}""")
        self.assertLess(group['vt'] - group['bottom'], 40)
        self.assertGreaterEqual(group['vt'] - group['bottom'], 8)
        self.assertLess(abs((group['top'] + group['vb']) / 2 - 575), 25)
        self.assertIn('No votes', group['text'])
        self.load(self.full)
        self.show_before('c-vote')
        clean = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{if(!e)return null;const r=e.getBoundingClientRect();
              return {l:r.left,t:r.top,r:r.right,b:r.bottom,h:r.height}};
            return [...s.querySelectorAll('.vts .vo')].map(c=>({
              svg:R(c.querySelector('.va svg')), va:R(c.querySelector('.va')),
              tal:R(c.querySelector('.tal')), bar:R(c.querySelector('.bar'))}))}""")
        for card in clean:
            self.assertIsNotNone(card['svg'])
            self.assertLessEqual(card['svg']['b'], card['bar']['t'] - 4)
            self.assertLess(card['svg']['h'], card['va']['h'] + 1)
            self.assertLessEqual(card['bar']['b'], card['tal']['t'] + 1)
        self.show('c-vote')
        result = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const R=e=>{if(!e)return null;const r=e.getBoundingClientRect();
              return {l:r.left,t:r.top,r:r.right,b:r.bottom,h:r.height}};
            const w=s.querySelector('.vo.win .vwin'), v=s.querySelector('.verdict');
            const n=s.querySelector('.verdict .vnote');
            const bar=getComputedStyle(s.querySelector('.vo.win .bar i'));
            return {winFS:parseFloat(getComputedStyle(w).fontSize),
              winDisp:getComputedStyle(w).display,
              hatch:bar.backgroundImage, outline:getComputedStyle(s.querySelector('.vo.win')).outlineStyle,
              verdict:R(v), vnote:R(n),
              svgs:[...s.querySelectorAll('.vts .vo .va svg')].map(R),
              cardsBottom:Math.max(...[...s.querySelectorAll('.vts .vo')]
                .map(c=>c.getBoundingClientRect().bottom)),
              over:v.scrollHeight>v.clientHeight+1}}""")
        for before, after in zip(clean, result['svgs']):
            for key in ('l', 't', 'r', 'b'):
                self.assertAlmostEqual(before['svg'][key], after[key], delta=1.5)
        self.assertGreaterEqual(result['winFS'], 26)
        self.assertNotEqual(result['winDisp'], 'none')
        self.assertIn('repeating-linear-gradient', result['hatch'])
        self.assertEqual(result['outline'], 'solid')
        self.assertFalse(result['over'])
        self.assertGreaterEqual(result['verdict']['t'], result['cardsBottom'] + 10)
        self.assertLessEqual(result['verdict']['b'], 920)
        self.assertGreaterEqual(result['vnote']['t'], result['verdict']['t'])
        self.assertLessEqual(result['vnote']['b'], result['verdict']['b'])

    def test_picture_say_callouts_and_table_use_their_room(self):
        self.load(self.full)
        self.show('c-picture-wide')
        say = self.page.evaluate(
            """()=>{const e=document.querySelector('.slide.on .pic~.say');
            const r=e.getBoundingClientRect();const c=getComputedStyle(e);
            const rg=document.createRange();rg.selectNodeContents(e);
            const t=rg.getBoundingClientRect();
            return {top:r.top,bottom:r.bottom,padT:parseFloat(c.paddingTop),
              padB:parseFloat(c.paddingBottom),tt:t.top,tb:t.bottom,
              over:e.scrollHeight>e.clientHeight+1}}""")
        self.assertGreaterEqual(say['padT'], 12)
        self.assertGreaterEqual(say['padB'], 12)
        self.assertGreaterEqual(say['tt'], say['top'] + 8)
        self.assertLessEqual(say['tb'], say['bottom'] - 8)
        self.assertFalse(say['over'])
        self.show('c-callouts')
        cal = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            return {fs:[...s.querySelectorAll('.ctext')].map(e=>parseFloat(getComputedStyle(e).fontSize)),
              lw:s.querySelector('.cal-list').getBoundingClientRect().width}}""")
        self.assertGreaterEqual(min(cal['fs']), 30)
        self.assertGreaterEqual(cal['lw'], 750)
        self.show('c-table')
        table = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const w=s.querySelector('.tbl'), t=w.querySelector('table');
            const wr=w.getBoundingClientRect(), tr=t.getBoundingClientRect();
            const c=getComputedStyle(w);
            return {ww:wr.width, tw:tr.width, wl:wr.left, wr:wr.right,
              tl:tr.left, tr:tr.right,
              inner:wr.width-parseFloat(c.paddingLeft)-parseFloat(c.paddingRight)}}""")
        self.assertGreaterEqual(table['tw'], table['inner'] - 2)
        self.assertGreaterEqual(table['tl'], table['wl'])
        self.assertLessEqual(table['tr'], table['wr'])
        self.load(self.small)
        self.show('b-table')
        small = self.page.evaluate(
            """()=>{const r=document.querySelector('.slide.on .tbl')
            .getBoundingClientRect();return {w:r.width,c:r.left+r.width/2}}""")
        self.assertLess(small['w'], 500)
        self.assertLess(abs(small['c'] - 960), 3)

    def test_chart_palette_and_highlight_mark(self):
        self.load(self.full)
        t = self.tokens()
        self.assertEqual(rgb(t['--c1']), (8, 120, 176))
        self.assertEqual(rgb(t['--c3']), (64, 22, 148))
        for i in range(1, 5):
            self.assertGreaterEqual(contrast(t[f'--ct{i}'], t['--panel']), 4.5)
        self.show('c-bars')
        mark = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on .cht');
            const pattern=s.querySelector('pattern#cr-hi');
            const rect=[...s.querySelectorAll('rect')].find(r=>
              (r.getAttribute('fill')||'').startsWith('url(#cr-hi)'));
            const labels=[...s.querySelectorAll('text.la')].map(e=>({
              fill:getComputedStyle(e).fill,
              td:getComputedStyle(e).textDecorationLine,
              fw:parseInt(getComputedStyle(e).fontWeight,10)}));
            return {pat:!!pattern, rect:!!rect, labels}}""")
        self.assertTrue(mark['pat'], 'highlight bar is not hatched')
        self.assertTrue(mark['rect'])
        hit = css_rgb(rgb(self.tokens()['--hit']))
        hi = [x for x in mark['labels'] if x['fill'] == hit]
        self.assertEqual(len(hi), 1)
        self.assertIn('underline', hi[0]['td'])
        self.assertGreaterEqual(hi[0]['fw'], 700)

    def test_arabic_has_no_letter_spacing_and_its_fits_hold(self):
        self.load(self.full_ar)
        bad = self.page.evaluate(
            """()=>{const out=[];
            document.querySelectorAll('.slide *, #tl *').forEach(e=>{
              const ls=getComputedStyle(e).letterSpacing;
              if(ls && ls!=='normal' && parseFloat(ls)!==0)
                out.push([e.tagName, e.className, ls]);});
            return out.slice(0, 8)}""")
        self.assertEqual(bad, [])
        for sid in ('c-cover', 'c-quote', 'c-custom', 'c-explore', 'c-callouts'):
            self.show(sid)
            fit = self.page.evaluate(
                """()=>{const s=document.querySelector('.slide.on');
                const over=[...s.querySelectorAll('.qrole,.cus span,.cus p')]
                  .filter(e=>e.scrollHeight>e.clientHeight+1 ||
                    e.scrollWidth>e.clientWidth+1)
                  .map(e=>[e.className, e.textContent.trim().slice(0, 24),
                    e.scrollHeight, e.clientHeight]);
                const sv=s.querySelector('.sl .sv'), kn=s.querySelector('.sl .knb');
                let gap=null;
                if(sv&&kn){gap=sv.getBoundingClientRect().left-
                  kn.getBoundingClientRect().right}
                return {over, gap}}""")
            self.assertEqual(fit['over'], [], sid)
            if sid == 'c-explore':
                self.assertIsNotNone(fit['gap'])
                self.assertGreaterEqual(fit['gap'], 12)

    def test_titles_keep_clear_of_the_timeline(self):
        for path in (self.full, self.full_ar):
            self.load(path)
            n = self.page.evaluate('KIT.els.length')
            for i in range(n):
                self.page.evaluate('i=>KIT.show(i,{full:true})', i)
                self.page.wait_for_timeout(25)
                gap = self.page.evaluate(
                    """()=>{const s=document.querySelector('.slide.on');
                    const h2=s.querySelector('.h h2');
                    const tl=document.getElementById('tl');
                    if(!h2 || getComputedStyle(tl).visibility==='hidden' ||
                       tl.getBoundingClientRect().width < 10) return null;
                    const rtl=getComputedStyle(s).direction==='rtl';
                    const rg=document.createRange();rg.selectNodeContents(h2);
                    const t=rg.getBoundingClientRect();
                    const boxes=[...tl.querySelectorAll('li')].map(li=>{
                      const r=document.createRange();r.selectNodeContents(li);
                      return r.getBoundingClientRect();});
                    const edge=rtl ? Math.max(...boxes.map(b=>b.right))
                      : Math.min(...boxes.map(b=>b.left));
                    return rtl ? t.left-edge : edge-t.right;}""")
                if gap is not None:
                    self.assertGreaterEqual(gap, 47.5, (path.stem, i))
                    self.assertLessEqual(gap, 900, (path.stem, i))

    def test_no_title_break_starts_below_the_timeline(self):
        self.load(self.small)
        self.show('b-break')
        d = self.page.evaluate(
            """()=>{const s=document.querySelector('.slide.on');
            const brk=s.querySelector('.brk').getBoundingClientRect();
            const tl=document.getElementById('tl').getBoundingClientRect();
            return {bt:brk.top, tb:tl.bottom, tlh:tl.height}}""")
        self.assertGreaterEqual(d['bt'], d['tb'] + 8)
        self.assertLessEqual(d['bt'], 190)

    def test_number_without_text_fills_body(self):
        self.load(self.small)
        self.show('b-number')
        r = self.page.evaluate(
            """()=>{const r=document.querySelector('.slide.on .one .big')
            .getBoundingClientRect();return {l:r.left,t:r.top,r:r.right,b:r.bottom}}""")
        self.assertGreaterEqual(r['r'] - r['l'], 1700)
        self.assertGreaterEqual(r['l'], 39)
        self.assertLessEqual(r['r'], 1881)
        self.assertGreaterEqual(r['t'], 179)
        self.assertLessEqual(r['b'], 971)


if __name__ == '__main__':
    unittest.main()
