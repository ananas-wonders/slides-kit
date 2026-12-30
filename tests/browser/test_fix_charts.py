"""Fixes for charts, explore, scale, RTL text, slider keys, forced colours and a11y.

Numbers, positions and labels are checked against independent Python calculations
for English, German and Arabic decks.
"""
import io
import json
import math
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = sorted(p.parent.name for p in helpers.KIT.glob('styles/*/style.css'))


def make_deck(slides, **extra):
    base = {
        'title': 'Fix chart tests', 'event': 'Tests', 'names': ['Test Author'],
        'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [{'id': 'cover', 'type': 'cover'}] + slides}],
    }
    base.update(extra)
    return base


def show_full(deck, sid, wait=160):
    idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', sid)
    if idx < 0:
        raise AssertionError(f'no slide {sid}: {deck.page.evaluate("KIT.els.map(e=>e.id)")}')
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    deck.page.wait_for_timeout(wait)


def parse_bgr(rgb):
    n = [int(float(x)) for x in re.findall(r'[\d.]+', rgb)[:3]]
    return tuple(n)


def colour_contrast(a, b):
    def lum(rgb):
        f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
        r, g, b = (v / 255 for v in rgb)
        return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
LAT_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def fmt_local(value, kind, decimals=0):
    neg = value < 0
    s = f'{abs(value):.{decimals}f}'
    if '.' in s:
        whole, dec = s.split('.')
    else:
        whole, dec = s, ''
    def grouped(sep):
        return sep.join(re.sub(r'(?<=\d)(?=(\d{3})+$)', '\x00', whole).split('\x00'))
    if kind == 'en':
        out = grouped(',') + ('.' + dec if dec else '')
        return ('-' if neg else '') + out
    if kind == 'de':
        out = grouped('.') + (',' + dec if dec else '')
        return ('-' if neg else '') + out
    if kind == 'ar':
        out = grouped('٬').translate(AR_DIGITS)
        if dec:
            out += '٫' + dec.translate(AR_DIGITS)
        return ('\u061c-' if neg else '') + out
    raise ValueError(kind)


def parse_local(text, kind):
    s = str(text).translate(LAT_DIGITS)
    s = re.sub(r'[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]', '', s)
    m = re.search(r'[-\u2212]?\d[\d.,]*', s)
    if not m:
        return None
    raw = m.group(0)
    neg = raw[0] in '-\u2212'
    raw = re.sub(r'^[-\u2212]', '', raw)
    if kind == 'de':
        raw = raw.replace('.', '').replace(',', '.')
    elif kind == 'en':
        raw = raw.replace(',', '')
    elif kind == 'ar':
        raw = raw.replace('٬', '').replace('٫', '.')
    return (-1 if neg else 1) * float(raw)


@unittest.skipIf(not helpers.KIT, 'kit missing')
class NumberAndLocaleFixTests(unittest.TestCase):
    def test_locale_fallback_percent_and_negative_reading(self):
        deck = make_deck([])
        with helpers.built(deck) as html, helpers.opened(html) as d:
            r = d.page.evaluate("""() => {
              const out = {};
              const run = (lang, locale) => {
                KIT.D.lang = lang;
                if (locale == null) delete KIT.D.locale; else KIT.D.locale = locale;
                const nf = (v, o) => KIT.formatNumber(v, o || {});
                return {
                  n: nf(1234.5, {decimals: 1}),
                  neg: nf(-8),
                  pct: nf(27, {unit: '%'}),
                  pctAr: nf(27, {unit: '٪'}),
                  readNeg: KIT.readNumber(nf(-8)),
                  readPct: KIT.readNumber(nf(27, {unit: '%'}) + ''),
                };
              };
              out.en = run('en', null);
              out.de = run('de', null);
              out.deLoc = run('de', 'de-DE');
              out.ar = run('ar', null);
              out.arLoc = run('ar', 'ar-EG');
              out.arLatn = run('ar', 'ar-EG-u-nu-latn');
              out.arabicNeg = KIT.readNumber('\\u061c-\\u0668');
              out.lrmNeg = KIT.readNumber('\\u200e-5');
              out.unicodeMinus = KIT.readNumber('\\u2212\\u0668');
              return out;
            }""")
        self.assertEqual(r['en']['n'], '1,234.5')
        self.assertEqual(r['de']['n'], fmt_local(1234.5, 'de', 1))
        self.assertEqual(r['deLoc']['n'], fmt_local(1234.5, 'de', 1))
        self.assertEqual(r['ar']['n'], fmt_local(1234.5, 'ar', 1))
        self.assertEqual(r['arLoc']['n'], fmt_local(1234.5, 'ar', 1))
        self.assertEqual(r['arLatn']['n'], '1,234.5')
        self.assertEqual(r['en']['pct'], '27%')
        self.assertEqual(r['de']['pct'], '27%')
        self.assertEqual(r['ar']['pct'], '٢٧٪')
        self.assertEqual(r['ar']['pctAr'], '٢٧٪')
        self.assertEqual(r['arLatn']['pct'], '27%')
        self.assertEqual(r['ar']['neg'], fmt_local(-8, 'ar'))
        self.assertEqual(r['ar']['readNeg'], -8)
        self.assertEqual(r['de']['readNeg'], -8)
        self.assertEqual(r['en']['readNeg'], -8)
        self.assertEqual(r['arabicNeg'], -8)
        self.assertEqual(r['lrmNeg'], -5)
        self.assertEqual(r['unicodeMinus'], -8)
        self.assertEqual(r['ar']['readPct'], 27)
        self.assertEqual(r['de']['readPct'], 27)

    def test_drawn_numbers_positions_and_labels_en_de_ar(self):
        say = {'en': 'At {x}: {a}.', 'de': 'Bei {x}: {a}.', 'ar': 'عند {x}: {a}.'}
        data = [{'label': 'One', 'value': 120}, {'label': 'Two', 'value': -45.5},
                {'label': 'Three', 'value': 30}]
        points = [[1, 10], [2, 20], [3, 15], [4, 25]]
        for kind, lang, locale, rtl in [
            ('en', 'en', 'en-US', False), ('de', 'de', 'de-DE', False),
            ('ar', 'ar', 'ar-EG', True),
        ]:
            with self.subTest(kind=kind):
                slides = [
                    {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'unit': 'kg',
                     'decimals': 1, 'data': data},
                    {'id': 'line', 'type': 'chart', 'title': 'Line', 'decimals': 1,
                     'series': [{'name': 'Curve', 'points': points}]},
                    {'id': 'ex', 'type': 'explore', 'title': 'Slider', 'caption': 'Value',
                     'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 2, 'end': 6, 'step': 1},
                     'series': [{'name': 'Double', 'expr': '2*x'}],
                     'say': say[kind]},
                ]
                extra = {'lang': lang, 'locale': locale}
                if rtl:
                    extra['dir'] = 'rtl'
                deck = make_deck(slides, **extra)
                with helpers.built(deck) as html, helpers.opened(html) as d:
                    self.assertEqual(d.errors, [])
                    p = d.page
                    # Bars: labels, heights, sides and table
                    show_full(d, 'bars')
                    info = p.evaluate("""() => {
                      const el = document.getElementById('bars'), svg = el.querySelector('.cht');
                      const local = e => { const r = e.getBoundingClientRect();
                        return {l: r.left, r: r.right, t: r.top, b: r.bottom}; };
                      const sr = svg.getBoundingClientRect();
                      const rects = [...svg.querySelectorAll('rect.gy')].map((e, i) => ({
                        ...local(e), h: e.getBoundingClientRect().height,
                        cx: e.getBoundingClientRect().left + e.getBoundingClientRect().width / 2}));
                      const zero = [...svg.querySelectorAll('path')].map(e => {
                        const m = /^M0 ([\\d.]+)H/.exec(e.getAttribute('d') || '');
                        return m ? sr.top + Number(m[1]) : null; }).find(v => v != null);
                      const labels = [...svg.querySelectorAll('text.la')].map(e => ({
                        txt: e.textContent.trim(), ...local(e)}));
                      return {rects, zero, labels, svgTop: sr.top,
                        table: el.querySelector('table.chart-data').textContent};
                    }""")
                    expected = [fmt_local(v, kind, 1) + ' kg' for v in (120, -45.5, 30)]
                    got = sorted([x['txt'] for x in info['labels']])
                    self.assertEqual(got, sorted(expected))
                    for ex in expected:
                        self.assertIn(ex, info['table'])
                    bars = sorted(info['rects'], key=lambda x: x['cx'])
                    if rtl:
                        bars = bars[::-1]
                    expect_vals = [120, -45.5, 30]
                    heights = [b['h'] for b in bars]
                    self.assertAlmostEqual(heights[0] / heights[2], 120 / 30, delta=.03)
                    self.assertAlmostEqual(heights[1] / heights[2], 45.5 / 30, delta=.03)
                    self.assertLessEqual(bars[0]['b'], info['zero'] + 3)
                    self.assertGreaterEqual(bars[2]['b'], info['zero'] - 3)
                    self.assertGreaterEqual(bars[1]['t'], info['zero'] - 3)
                    for txt, val in zip(expected, expect_vals):
                        lab = next(x for x in info['labels'] if x['txt'] == txt)
                        cx = (lab['l'] + lab['r']) / 2
                        bar = min(bars, key=lambda b: abs(b['cx'] - cx))
                        self.assertAlmostEqual(cx, bar['cx'], delta=4)
                        if val < 0:
                            self.assertGreaterEqual(lab['t'], bar['b'] - 3)
                        else:
                            self.assertLessEqual(lab['b'], bar['t'] + 3)
                    # Line: axis labels, point positions and table
                    show_full(d, 'line')
                    lin = p.evaluate("""() => {
                      const el = document.getElementById('line'), svg = el.querySelector('.cht');
                      const sr = svg.getBoundingClientRect();
                      const paths = [...svg.querySelectorAll('path.dr')].map(p =>
                        (p.getAttribute('d') || '').split(/[ML]/).filter(Boolean)
                          .map(s => s.trim().split(' ').map(Number)));
                      const grid = [...svg.querySelectorAll('path')].filter(p =>
                        /^M[\\d.]+ [\\d.]+H[\\d.]+$/.test(p.getAttribute('d') || ''))
                        .map(p => Number(/^M[\\d.]+ ([\\d.]+)H/.exec(p.getAttribute('d'))[1]));
                      const texts = [...svg.querySelectorAll('text')].map(t => ({
                        t: t.textContent.trim(), a: t.getAttribute('text-anchor'),
                        x: Number(t.getAttribute('x')), y: Number(t.getAttribute('y')),
                        cls: t.getAttribute('class') || ''}));
                      const ty = texts.filter(t => t.a === 'end' && !t.cls.includes('la'));
                      const tx = texts.filter(t => t.a === 'middle');
                      return {paths, grid, ty, tx, table: el.querySelector('table.chart-data').textContent};
                    }""")
                    vals = [parse_local(t['t'], kind) for t in lin['ty']]
                    self.assertEqual(len(lin['grid']), len(vals))
                    self.assertTrue(all(v is not None for v in vals))
                    pairs = list(zip(vals, lin['grid']))
                    vmin, vmax = min(vals), max(vals)
                    y_by_v = {v: y for v, y in pairs}
                    y1, y2 = y_by_v[vmin], y_by_v[vmax]
                    expected_ys = [y1 + (yv - vmin) / (vmax - vmin) * (y2 - y1)
                                   for _, yv in points]
                    pts = lin['paths'][0]
                    self.assertEqual(len(pts), len(points))
                    for (x, y), ey in zip(pts, expected_ys):
                        self.assertAlmostEqual(y, ey, delta=2.0)
                    xv = [parse_local(t['t'], kind) for t in lin['tx']]
                    self.assertEqual(xv, [1, 2, 3, 4])
                    xmap = {v: t['x'] for v, t in zip(xv, lin['tx'])}
                    for i, ((x, _), px) in enumerate(zip(points, pts)):
                        self.assertAlmostEqual(px[0], xmap[x], delta=2.0)
                    for v in (10, 20, 15, 25):
                        self.assertIn(fmt_local(v, kind, 1), lin['table'])
                    # Explore: knob fraction, marker and readout
                    show_full(d, 'ex', wait=220)
                    exp = p.evaluate("""() => {
                      const el = document.getElementById('ex'), svg = el.querySelector('.cht');
                      const trk = el.querySelector('.trk').getBoundingClientRect();
                      const knb = el.querySelector('.knb').getBoundingClientRect();
                      const texts = [...svg.querySelectorAll('text')].map(t => ({
                        t: t.textContent.trim(), a: t.getAttribute('text-anchor'),
                        x: Number(t.getAttribute('x')), y: Number(t.getAttribute('y'))}));
                      const grid = [...svg.querySelectorAll('path')].filter(p =>
                        /^M[\\d.]+ [\\d.]+H[\\d.]+$/.test(p.getAttribute('d') || ''))
                        .map(p => Number(/^M[\\d.]+ ([\\d.]+)H/.exec(p.getAttribute('d'))[1]));
                      const c = svg.querySelector('.mk circle');
                      return {knob: knb.left + knb.width / 2, trkL: trk.left, trkW: trk.width,
                        cx: Number(c.getAttribute('cx')), cy: Number(c.getAttribute('cy')),
                        ty: texts.filter(t => t.a === 'end' && !(t.t || '').includes(' ')),
                        grid, tx: texts.filter(t => t.a === 'middle'),
                        read: el.querySelector('.read').innerText.trim(),
                        sv: el.querySelector('.sv').textContent.trim()};
                    }""")
                    frac = (6 - 0) / (10 - 0)
                    self.assertAlmostEqual(exp['knob'],
                                           exp['trkL'] + exp['trkW'] * frac, delta=7)
                    txv = [parse_local(t['t'], kind) for t in exp['tx']]
                    txmap = {v: t['x'] for v, t in zip(txv, exp['tx'])}
                    self.assertAlmostEqual(exp['cx'],
                                           txmap[0] + (6 - 0) / 10 * (txmap[10] - txmap[0]),
                                           delta=2)
                    tyv = [parse_local(t['t'], kind) for t in exp['ty']]
                    ymap = {v: y for v, y in zip(tyv, exp['grid'])}
                    ylo, yhi = min(ymap), max(ymap)
                    ey = ymap[ylo] + (12 - ylo) / (yhi - ylo) * (ymap[yhi] - ymap[ylo])
                    self.assertAlmostEqual(exp['cy'], ey, delta=2)
                    self.assertEqual(exp['sv'], fmt_local(6, kind))
                    self.assertEqual(exp['read'], say[kind].replace('{x}', fmt_local(6, kind))
                                     .replace('{a}', fmt_local(12, kind)))


class ExploreFixTests(unittest.TestCase):
    def test_explore_curve_marker_partial_range_pole_small_results(self):
        slides = [
            {'id': 'steep', 'type': 'explore', 'title': 'Steep', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 20, 'start': 0, 'end': 9.9, 'step': 0.1},
             'series': [{'name': 'Curve', 'expr': '1000/(1+exp(-20*(x-10)))', 'decimals': 1}],
             'say': 'At {x} the value is {a} minutes.'},
            {'id': 'partial', 'type': 'explore', 'title': 'Partial', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 100, 'start': 10, 'end': 50, 'step': 10},
             'series': [{'name': 'Pts', 'points': [[0, 1], [10, 11]]}],
             'say': 'At {x} the value is {a}.'},
            {'id': 'pole', 'type': 'explore', 'title': 'Pole', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 12, 'start': 0, 'end': 5, 'step': 1},
             'series': [{'name': 'Pole', 'expr': '1/(x-5)'}],
             'say': 'At {x} the value is {a}.'},
            {'id': 'small', 'type': 'explore', 'title': 'Small', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 0.3, 'start': 0, 'end': 0.3, 'step': 0.1},
             'series': [{'name': 'Curve', 'expr': 'x*x'}],
             'say': 'At {x} the value is {a}.'},
            {'id': 'none', 'type': 'explore', 'title': 'None', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 4, 'start': 0, 'end': 2, 'step': 1},
             'series': [{'name': 'None', 'expr': 'sqrt(-1-x)'}],
             'say': 'At {x} the value is {a}.'},
        ]
        with helpers.built(make_deck(slides)) as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            # steep: marker on the drawn polyline for every step
            show_full(d, 'steep')
            for end in (9.9, 9.5, 10.1, 12.3):
                p.evaluate("""(v) => {
                  const i = KIT.els.findIndex(e => e.id === 'steep');
                  KIT.parts[i].end();
                  const s = KIT.L[i];
                  s.x.end = v;
                }""", end)
            info = p.evaluate("""() => {
              const el = document.getElementById('steep'), svg = el.querySelector('.cht');
              const c = svg.querySelector('.mk circle');
              const cx = Number(c.getAttribute('cx')), cy = Number(c.getAttribute('cy'));
              const pts = (svg.querySelector('path.dr').getAttribute('d') || '')
                .split(/[ML]/).filter(Boolean).map(s => s.trim().split(' ').map(Number));
              let best = 1e9;
              for (let i = 1; i < pts.length; i++) {
                const [x1, y1] = pts[i - 1], [x2, y2] = pts[i];
                if (cx >= Math.min(x1, x2) - .01 && cx <= Math.max(x1, x2) + .01) {
                  const yy = y1 + (y2 - y1) * ((cx - x1) / ((x2 - x1) || 1));
                  best = Math.min(best, Math.abs(yy - cy));
                }
              }
              return {best, cx, cy, viewW: Number(svg.getAttribute('viewBox').split(' ')[2])};
            }""")
            self.assertLess(info['best'], 1.2, info)
            self.assertLessEqual(info['cx'], info['viewW'])
            # partial range: axis still spans 0..100, marker inside the chart
            show_full(d, 'partial')
            part = p.evaluate("""() => {
              const el = document.getElementById('partial'), svg = el.querySelector('.cht');
              const texts = [...svg.querySelectorAll('text')].map(t => t.textContent.trim());
              const c = svg.querySelector('.mk circle');
              const vb = svg.getAttribute('viewBox').split(' ').map(Number);
              const sr = svg.getBoundingClientRect();
              const cr = c.getBoundingClientRect();
              const d = svg.querySelector('path.dr').getAttribute('d') || '';
              const pts = d.split(/[ML]/).filter(Boolean).map(s => s.trim().split(' ').map(Number));
              const cx = Number(c.getAttribute('cx')), cy = Number(c.getAttribute('cy'));
              let on = false;
              for (let i = 1; i < pts.length; i++) {
                const [x1, y1] = pts[i - 1], [x2, y2] = pts[i];
                if (cx >= Math.min(x1, x2) - 1 && cx <= Math.max(x1, x2) + 1) {
                  const yy = y1 + (y2 - y1) * ((cx - x1) / ((x2 - x1) || 1));
                  if (Math.abs(yy - cy) < 1) on = true;
                }
              }
              return {texts, paths: pts, cr: {l: cr.left, r: cr.right, t: cr.top, b: cr.bottom},
                sr: {l: sr.left, r: sr.right, t: sr.top, b: sr.bottom}, on,
                read: el.querySelector('.read').innerText.trim()};
            }""")
            for want in ('0', '25', '50', '75', '100'):
                self.assertIn(want, part['texts'])
            self.assertLess(part['cr']['l'], part['sr']['r'])
            self.assertGreater(part['cr']['r'], part['sr']['l'])
            self.assertTrue(part['on'])
            self.assertEqual(part['read'], 'At 50 the value is 11.')
            # pole is a gap, no marker and no value
            show_full(d, 'pole')
            pole = p.evaluate("""() => {
              const el = document.getElementById('pole'), svg = el.querySelector('.cht');
              const d = svg.querySelector('path.dr').getAttribute('d') || '';
              return {m: (d.match(/M/g) || []).length,
                circles: svg.querySelectorAll('.mk circle').length,
                read: el.querySelector('.read').innerText.trim()};
            }""")
            self.assertGreaterEqual(pole['m'], 2)
            self.assertEqual(pole['circles'], 0)
            self.assertIn('no value', pole['read'])
            # small values keep enough decimals
            show_full(d, 'small')
            small = p.evaluate("""() => {
              const el = document.getElementById('small');
              return {sv: el.querySelector('.sv').textContent.trim(),
                read: el.querySelector('.read').innerText.trim()};
            }""")
            self.assertEqual(small['sv'], '0.3')
            self.assertEqual(small['read'], 'At 0.3 the value is 0.09.')
            # no value text comes from the word table
            show_full(d, 'none')
            none = p.evaluate("""() => {
              const el = document.getElementById('none'), svg = el.querySelector('.cht');
              const t = svg.querySelector('text');
              return {svg: t ? t.textContent.trim() : null,
                read: el.querySelector('.read').innerText.trim()};
            }""")
            self.assertIn('no value', none['read'])
            # word override
            slide = p.evaluate("() => { const i = KIT.els.findIndex(e => e.id === 'none');"
                               " return KIT.L[i]; }")
            self.assertIn('say', slide)
            self.assertIn('no value', none['svg'] or '')

    def test_chartNoValue_word_override(self):
        import tempfile
        slide = {'id': 'none', 'type': 'explore', 'title': 'None', 'caption': 'Value',
                 'x': {'label': 'X', 'min': 0, 'max': 4, 'start': 0, 'end': 2, 'step': 1},
                 'series': [{'name': 'None', 'expr': 'sqrt(-1-x)'}],
                 'say': 'At {x} the value is {a}.'}
        deck = make_deck([slide], words={'chartNoValue': 'بلا قيمة'})
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'deck'
            src.mkdir()
            (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                           encoding='utf-8')
            out = Path(tmp) / 'deck.html'
            proc = __import__('subprocess').run(
                [sys.executable, str(helpers.SCRIPTS / 'build.py'), str(src),
                 '--force', '-o', str(out)], capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            with helpers.opened(out) as d:
                show_full(d, 'none')
                info = d.page.evaluate("""() => {
                  const el = document.getElementById('none'), svg = el.querySelector('.cht');
                  return {svg: svg.querySelector('text').textContent.trim(),
                    read: el.querySelector('.read').innerText.trim()};
                }""")
                self.assertEqual(info['svg'], 'بلا قيمة')
                self.assertIn('بلا قيمة', info['read'])


class ChartLimitFixTests(unittest.TestCase):
    def test_facts_units_keys_targets_and_fact_bar_unit(self):
        facts = {'w': {'value': 42, 'show': '42', 'source': 'Fixture', 'status': 'checked'},
                 'one': {'value': 27, 'show': '27', 'source': 'Fixture', 'status': 'checked'}}
        slides = [
            {'id': 'barfact', 'type': 'chart', 'title': 'Fact bar', 'unit': ' min',
             'data': [{'label': 'Fact', 'value': '{{one}}'}, {'label': 'Raw', 'value': 12}]},
            {'id': 'refs', 'type': 'chart', 'title': 'Unit {{w}}', 'unit': 'u{{w}}',
             'xunit': 'x{{w}}', 'keys': ['K {{w}}', 'K2'], 'group': True,
             'target': {'value': 42, 'label': 'Targ {{w}}'},
             'data': [{'label': 'L {{w}}', 'values': [42, 1]}, {'label': 'L2', 'values': [2, 3]}]},
            {'id': 'line', 'type': 'chart', 'title': 'Line {{w}}', 'xunit': 'x{{w}}',
             'unit': 'u{{w}}', 'series': [{'name': 'SN {{w}}', 'points': [[1, 42], [2, 1]]}]},
            {'id': 'ex', 'type': 'explore', 'title': 'Ex {{w}}', 'caption': 'CapE',
             'x': {'label': 'XL', 'min': 0, 'max': 10, 'start': 0, 'end': 10, 'step': 1,
                   'unit': 'x{{w}}'},
             'series': [{'name': 'ESN {{w}}', 'expr': '{{w}}*x', 'unit': 's{{w}}'}],
             'say': 'At {x}, value {a}.'},
        ]
        with helpers.built(make_deck(slides, title='Talk {{w}}'), facts=facts) as html, \
                helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'barfact')
            bar = p.evaluate("""() => {
              const el = document.getElementById('barfact'), svg = el.querySelector('.cht');
              return {texts: [...svg.querySelectorAll('text')].map(t => t.textContent.trim()),
                table: el.querySelector('table.chart-data').textContent,
                svgText: svg.innerHTML};
            }""")
            self.assertIn('27 min', bar['texts'])
            self.assertIn('12 min', bar['texts'])
            self.assertIn('27 min', bar['table'])
            self.assertNotIn('{{', bar['svgText'])
            show_full(d, 'refs')
            refs = p.evaluate("""() => {
              const el = document.getElementById('refs'), svg = el.querySelector('.cht');
              return {texts: [...svg.querySelectorAll('text')].map(t => t.textContent.trim()),
                table: el.querySelector('table.chart-data').textContent,
                html: el.innerHTML};
            }""")
            for t in ('K 42', 'K2', 'L 42', 'L2', 'Targ 42'):
                self.assertIn(t, refs['texts'])
            self.assertIn('42 u42', refs['table'])
            self.assertNotIn('{{', refs['html'])
            show_full(d, 'line')
            line = p.evaluate("""() => {
              const el = document.getElementById('line'), svg = el.querySelector('.cht');
              return {texts: [...svg.querySelectorAll('text')].map(t => t.textContent.trim()),
                table: el.querySelector('table.chart-data').textContent,
                html: el.innerHTML};
            }""")
            self.assertTrue(any('x42' in t for t in line['texts']), line['texts'])
            self.assertTrue(any('42 u42' in c or '42' in c for c in line['table'].split()))
            self.assertIn('x42', line['table'])
            self.assertNotIn('{{', line['html'])
            show_full(d, 'ex')
            ex = p.evaluate("""() => {
              const el = document.getElementById('ex');
              return {read: el.querySelector('.read').innerText.trim(),
                sv: el.querySelector('.sv').textContent.trim(),
                texts: [...el.querySelectorAll('.cht text')].map(t => t.textContent.trim())};
            }""")
            self.assertEqual(ex['sv'], '10 x42')
            self.assertEqual(ex['read'], 'At 10 x42, value 420 s42.')
            self.assertTrue(any('ESN 42' in t for t in ex['texts']))

    def test_hidden_table_matches_visible_labels(self):
        facts = {'eight': {'value': 8.17, 'show': '8', 'source': 'Fixture',
                           'status': 'checked'}}
        slides = [
            {'id': 'single', 'type': 'chart', 'title': 'Single labels', 'unit': ' min',
             'data': [{'label': 'Fact', 'value': '{{eight}}'},
                      {'label': 'Show', 'value': 12, 'show': '-8'},
                      {'label': 'Raw', 'value': 27}]},
            {'id': 'stack', 'type': 'chart', 'title': 'Stack show', 'unit': ' min',
             'stack': True, 'keys': ['A', 'B'],
             'data': [{'label': 'Row', 'values': [10, 20], 'show': '99'}]},
            {'id': 'group', 'type': 'chart', 'title': 'Group no show', 'unit': ' kg',
             'group': True, 'keys': ['A', 'B'],
             'data': [{'label': 'Row', 'values': [10, 20], 'show': '99'}]},
            {'id': 'target', 'type': 'chart', 'title': 'Target no label', 'unit': ' min',
             'decimals': 1, 'target': {'value': 15.5},
             'data': [{'label': 'A', 'value': 10}, {'label': 'B', 'value': 20}]},
            {'id': 'marker', 'type': 'chart', 'title': 'Marker no label', 'xunit': ' wk',
             'marker': {'x': 2.5},
             'series': [{'name': 'Line', 'points': [[1, 10], [2.5, 20], [4, 15]]}]},
        ]
        with helpers.built(make_deck(slides), facts=facts) as html, \
                helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'single')
            single = p.evaluate("""() => {
              const el = document.getElementById('single'), svg = el.querySelector('.cht');
              const t = [...svg.querySelectorAll('text.la')].map(e => e.textContent.trim());
              const table = el.querySelector('table.chart-data');
              return {visible: t, cells: [...table.querySelectorAll('tbody tr')]
                .map(tr => [...tr.children].map(td => td.textContent.trim()))};
            }""")
            cells = {row[0]: row[1] for row in single['cells']}
            self.assertIn('8 min', single['visible'])
            self.assertEqual(cells['Fact'], '8 min')
            self.assertEqual(cells['Show'], '-8 min')
            self.assertEqual(cells['Raw'], '27.00 min')
            self.assertTrue(all(v in single['visible'] for v in cells.values()))
            show_full(d, 'stack')
            stack = p.evaluate("""() => {
              const el = document.getElementById('stack'), svg = el.querySelector('.cht');
              const vis = [...svg.querySelectorAll('text.la')].map(e => e.textContent.trim());
              const table = el.querySelector('table.chart-data');
              const cell = [...table.querySelectorAll('tbody tr')][0].lastElementChild.textContent.trim();
              return {vis, cell};
            }""")
            self.assertIn('99 min', stack['vis'])
            self.assertEqual(stack['cell'], '99 min')
            show_full(d, 'group')
            group = p.evaluate("""() => {
              const el = document.getElementById('group'), svg = el.querySelector('.cht');
              const vis = [...svg.querySelectorAll('text.la')].map(e => e.textContent.trim());
              const table = el.querySelector('table.chart-data');
              const cells = [...table.querySelectorAll('tbody tr')][0].children;
              return {vis, cells: [...cells].map(c => c.textContent.trim())};
            }""")
            self.assertNotIn('99', group['vis'])
            self.assertEqual(group['cells'], ['Row', '10 kg', '20 kg'])
            show_full(d, 'target')
            target = p.evaluate("""() => {
              const el = document.getElementById('target'), svg = el.querySelector('.cht');
              const txt = [...svg.querySelectorAll('text')].map(e => e.textContent.trim());
              const cap = el.querySelector('table.chart-data caption').textContent;
              return {txt, cap};
            }""")
            visible_target = next(t for t in target['txt'] if '15.5' in t)
            self.assertIn(f'Target: {visible_target}', target['cap'])
            show_full(d, 'marker')
            marker = p.evaluate("""() => {
              const el = document.getElementById('marker'), svg = el.querySelector('.cht');
              const txt = [...svg.querySelectorAll('text')].map(e => e.textContent.trim());
              const cap = el.querySelector('table.chart-data caption').textContent;
              return {txt, cap};
            }""")
            visible_marker = next(t for t in marker['txt'] if t.startswith('x ='))
            self.assertIn(f'Marker: {visible_marker}', marker['cap'])

    def test_bar_max_target_stacked_grouped_and_lines(self):
        slides = [
            {'id': 'maxbad', 'type': 'chart', 'title': 'Max bad', 'max': 50,
             'data': [{'label': 'A', 'value': 100}]},
            {'id': 'max100', 'type': 'chart', 'title': 'Max 100', 'max': 100,
             'data': [{'label': 'A', 'value': 100}]},
            {'id': 'max200', 'type': 'chart', 'title': 'Max 200', 'max': 200,
             'data': [{'label': 'A', 'value': 100}]},
            {'id': 'stack', 'type': 'chart', 'title': 'Stack signs', 'stack': True,
             'keys': ['Up', 'Down'],
             'data': [{'label': 'R1', 'values': [10, -4]}, {'label': 'R2', 'values': [-6, 3]}]},
            {'id': 'sside', 'type': 'chart', 'title': 'Stack side', 'stack': True,
             'sideways': True, 'keys': ['Up', 'Down'],
             'data': [{'label': 'R1', 'values': [10, -4]}, {'label': 'R2', 'values': [-6, 3]}]},
            {'id': 'gside', 'type': 'chart', 'title': 'Group side', 'group': True,
             'sideways': True, 'keys': ['A', 'B'],
             'data': [{'label': 'R1', 'values': [10, 20]}, {'label': 'R2', 'values': [30, 10]}]},
            {'id': 'target', 'type': 'chart', 'title': 'Target clear',
             'target': {'value': 15, 'label': 'Goal 15'},
             'series': [{'name': 'One', 'points': [[1, 40], [2, 32], [3, 26], [4, 21]]},
                        {'name': 'Two', 'points': [[1, 35], [2, 30], [3, 24], [4, 19]]}]},
        ]
        with helpers.built(make_deck(slides)) as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'maxbad')
            bad = p.evaluate("""() => {
              const el = document.getElementById('maxbad');
              const i = KIT.els.findIndex(e => e.id === 'maxbad');
              return {cls: el.className,
                problems: KIT.problems.filter(p => p.index === i).map(p => p.error).join(' | ')};
            }""")
            self.assertIn('broken', bad['cls'])
            self.assertIn('max', bad['problems'])
            self.assertIn('below the largest value', bad['problems'])
            heights = {}
            for sid in ('max100', 'max200'):
                show_full(d, sid)
                heights[sid] = p.evaluate(f"""() => {{
                  const el = document.getElementById('{sid}');
                  return el.querySelector('.cht rect.gy').getBoundingClientRect().height;
                }}""")
            self.assertAlmostEqual(heights['max100'] / heights['max200'], 2.0, delta=.08)
            # stacked mixed signs: totals outside the bars
            show_full(d, 'stack')
            st = p.evaluate("""() => {
              const el = document.getElementById('stack'), svg = el.querySelector('.cht');
              const bars = [...svg.querySelectorAll('rect.gy')].map(e => e.getBoundingClientRect());
              const labs = [...svg.querySelectorAll('text.la')].map(e => {
                const r = e.getBoundingClientRect();
                return {txt: e.textContent.trim(), l: r.left, r: r.right, top: r.top, bot: r.bottom};
              });
              return {bars: bars.map(r => ({l: r.left, r: r.right, t: r.top, b: r.bottom})), labs};
            }""")
            self.assertEqual(sorted(x['txt'] for x in st['labs']), ['-3', '6'])
            six = next(x for x in st['labs'] if x['txt'] == '6')
            neg3 = next(x for x in st['labs'] if x['txt'] == '-3')
            self.assertTrue(all(six['bot'] <= b['t'] + 2 or six['top'] >= b['b'] - 2
                                for b in st['bars']
                                if b['l'] < (six['l'] + six['r']) / 2 < b['r']),
                            f'total 6 lies on a stack: {six} {st["bars"]}')
            self.assertTrue(all(neg3['bot'] <= b['t'] + 2 or neg3['top'] >= b['b'] - 2
                                for b in st['bars']
                                if b['l'] < (neg3['l'] + neg3['r']) / 2 < b['r']),
                            f'total -3 lies on a stack: {neg3} {st["bars"]}')
            # sideways stacked totals outside too
            show_full(d, 'sside')
            ss = p.evaluate("""() => {
              const el = document.getElementById('sside'), svg = el.querySelector('.cht');
              const bars = [...svg.querySelectorAll('rect.gx')].map(e => e.getBoundingClientRect());
              const labs = [...svg.querySelectorAll('text.la')].map(e => {
                const r = e.getBoundingClientRect();
                return {txt: e.textContent.trim(), l: r.left, r: r.right, top: r.top, bot: r.bottom};
              });
              return {bars: bars.map(r => ({l: r.left, r: r.right, t: r.top, b: r.bottom})), labs};
            }""")
            six = next(x for x in ss['labs'] if x['txt'] == '6')
            neg3 = next(x for x in ss['labs'] if x['txt'] == '-3')
            self.assertTrue(all(six['l'] >= b['r'] - 2 or six['r'] <= b['l'] + 2
                                for b in ss['bars']
                                if b['t'] < (six['top'] + six['bot']) / 2 < b['b']))
            self.assertTrue(all(neg3['l'] >= b['r'] - 2 or neg3['r'] <= b['l'] + 2
                                for b in ss['bars']
                                if b['t'] < (neg3['top'] + neg3['bot']) / 2 < b['b']))
            # grouped sideways: every value is shown next to its bar
            show_full(d, 'gside')
            gs = p.evaluate("""() => {
              const el = document.getElementById('gside'), svg = el.querySelector('.cht');
              const bars = [...svg.querySelectorAll('rect.gx')].map(e => {
                const r = e.getBoundingClientRect();
                return {l: r.left, r: r.right, t: r.top, b: r.bottom};
              });
              const labs = [...svg.querySelectorAll('text.la')].map(e => {
                const r = e.getBoundingClientRect();
                return {txt: e.textContent.trim(), l: r.left, r: r.right, top: r.top, bot: r.bottom};
              });
              return {bars, labs};
            }""")
            self.assertEqual(sorted(x['txt'] for x in gs['labs']), ['10', '10', '20', '30'])
            for lab in gs['labs']:
                cy = (lab['top'] + lab['bot']) / 2
                near = min(gs['bars'], key=lambda b: abs((b['t'] + b['b']) / 2 - cy))
                gap = min(abs(lab['l'] - near['r']), abs(near['l'] - lab['r']))
                self.assertLess(gap, 30, (lab, near))
            # target label sits clear of the lines and has a readable plate
            show_full(d, 'target')
            tg = p.evaluate("""() => {
              const el = document.getElementById('target'), svg = el.querySelector('.cht');
              const txt = [...svg.querySelectorAll('text')].find(t => t.textContent.trim() === 'Goal 15');
              const plate = svg.querySelector('path.tgbg');
              const tr = txt.getBoundingClientRect(), pr = plate.getBoundingClientRect();
              let hit = 0;
              for (const p of svg.querySelectorAll('path.dr')) {
                const len = p.getTotalLength();
                for (let k = 0; k <= 300; k++) {
                  const pt = p.getPointAtLength(len * k / 300);
                  const m = p.getScreenCTM();
                  const x = pt.x * m.a + pt.y * m.c + m.e;
                  const y = pt.x * m.b + pt.y * m.d + m.f;
                  if (x > tr.left + 1 && x < tr.right - 1 && y > tr.top + 1 && y < tr.bottom - 1) hit++;
                }
              }
              return {hit, fill: getComputedStyle(txt).fill,
                plate: getComputedStyle(plate).fill,
                hasPlate: !!plate};
            }""")
            self.assertTrue(tg['hasPlate'])
            self.assertEqual(tg['hit'], 0)
            self.assertGreaterEqual(
                colour_contrast(parse_bgr(tg['fill']), parse_bgr(tg['plate'])), 4.5)


class RtlFixTests(unittest.TestCase):
    def test_rtl_text_direction_line_ends_slider_and_bars(self):
        slides = [
            {'id': 'side', 'type': 'chart', 'title': 'أعمدة', 'unit': 'دقيقة',
             'sideways': True,
             'data': [{'label': 'المحتوى (CMS)', 'value': 42, 'hi': True},
                      {'label': 'الدعم — Zendesk', 'value': -7}]},
            {'id': 'bars', 'type': 'chart', 'title': 'أعمدة', 'unit': 'طلب',
             'data': [{'label': 'أول', 'value': 120}, {'label': 'ثاني', 'value': 30}]},
            {'id': 'line', 'type': 'chart', 'title': 'خط', 'xunit': 'أسبوع', 'unit': 'دقيقة',
             'series': [{'name': 'الفريق الأول', 'points': [[1, 40], [2, 32], [3, 26], [4, 21]]},
                        {'name': 'الفريق الثاني',
                         'points': [[1, 35], [2, 30], [3, 24], [4, 19]], 'hi': True}]},
            {'id': 'mirror', 'type': 'chart', 'title': 'مرآة', 'mirror_time': True,
             'series': [{'name': 'الفريق', 'points': [[1, 40], [2, 30], [3, 20]]}]},
            {'id': 'ex', 'type': 'explore', 'title': 'منزلق', 'caption': 'قيمة',
             'x': {'label': 'عدد', 'min': 0, 'max': 10, 'start': 2, 'end': 8, 'step': 1},
             'series': [{'name': 'الوقت', 'expr': '2*x'}],
             'say': 'عند {x} القيمة {a}.'},
            {'id': 'end', 'type': 'statement', 'text': 'انتهى.'},
        ]
        deck = make_deck(slides, lang='ar', locale='ar-EG', dir='rtl')
        with helpers.built(deck) as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'side')
            side = p.evaluate("""() => {
              const el = document.getElementById('side'), svg = el.querySelector('.cht');
              const texts = [...svg.querySelectorAll('text')].map(t => {
                const r = t.getBoundingClientRect();
                const n = t.getNumberOfChars();
                const xs = [];
                for (let i = 0; i < n; i++) xs.push({
                  ch: t.textContent[i],
                  x: (t.getStartPositionOfChar(i).x + t.getEndPositionOfChar(i).x) / 2});
                return {t: t.textContent, dir: getComputedStyle(t).direction,
                  l: r.left, r: r.right, xs};
              });
              return texts;
            }""")
            mixed = next(t for t in side if t['t'] == 'المحتوى (CMS)')
            self.assertEqual(mixed['dir'], 'rtl')
            arab = [x['x'] for x in mixed['xs'] if '\u0600' <= x['ch'] <= '\u06ff']
            lat = [x['x'] for x in mixed['xs'] if x['ch'].isascii() and x['ch'].isalpha()]
            self.assertGreater(sum(arab) / len(arab), sum(lat) / len(lat))
            self.assertTrue(any('دقيقة' in t['t'] for t in side))
            self.assertTrue(any(t['dir'] == 'rtl' and '٤٢' in t['t'] for t in side))
            # bars: categories follow the reading direction, value text is RTL
            show_full(d, 'bars')
            bars = p.evaluate("""() => {
              const el = document.getElementById('bars'), svg = el.querySelector('.cht');
              const cats = [...svg.querySelectorAll('text')].filter(t =>
                ['أول', 'ثاني'].includes(t.textContent.trim())).map(t => {
                  const r = t.getBoundingClientRect(); return {t: t.textContent.trim(),
                    cx: (r.left + r.right) / 2, dir: getComputedStyle(t).direction}; });
              const vals = [...svg.querySelectorAll('text.la')].map(t => ({
                t: t.textContent.trim(), dir: getComputedStyle(t).direction,
                xs: (() => { const n = t.getNumberOfChars(); const a = [];
                  for (let i = 0; i < n; i++) a.push({ch: t.textContent[i],
                    x: (t.getStartPositionOfChar(i).x + t.getEndPositionOfChar(i).x) / 2});
                  return a; })()}));
              return {cats, vals};
            }""")
            cats = {c['t']: c for c in bars['cats']}
            self.assertGreater(cats['أول']['cx'], cats['ثاني']['cx'])
            self.assertTrue(all(v['dir'] == 'rtl' for v in bars['vals']))
            # line: time LTR, names at the newest end (right)
            show_full(d, 'line')
            ln = p.evaluate("""() => {
              const el = document.getElementById('line'), svg = el.querySelector('.cht');
              const paths = [...svg.querySelectorAll('path.dr')].map(e => e.getBoundingClientRect());
              const names = [...svg.querySelectorAll('text.la')].map(e => {
                const r = e.getBoundingClientRect(); return {t: e.textContent.trim(),
                  l: r.left, r: r.right}; });
              const xt = [...svg.querySelectorAll('text')].filter(t =>
                ['١', '٤'].includes(t.textContent.trim())).map(t => {
                  const r = t.getBoundingClientRect(); return {t: t.textContent.trim(),
                    cx: (r.left + r.right) / 2}; });
              return {paths: paths.map(r => ({l: r.left, r: r.right})), names, xt};
            }""")
            path_r = max(x['r'] for x in ln['paths'])
            six = next(n for n in ln['names'] if n['t'] == 'الفريق الأول')
            self.assertGreater(six['l'], path_r - 2)
            x1 = next(x for x in ln['xt'] if x['t'].startswith('١'))
            x4 = next(x for x in ln['xt'] if x['t'].startswith('٤'))
            self.assertLess(x1['cx'], x4['cx'])
            # mirror_time mirrors time, names, ticks and axis together
            show_full(d, 'mirror')
            mir = p.evaluate("""() => {
              const el = document.getElementById('mirror'), svg = el.querySelector('.cht');
              const paths = [...svg.querySelectorAll('path.dr')].map(e => e.getBoundingClientRect());
              const texts = [...svg.querySelectorAll('text')].map(t => {
                const r = t.getBoundingClientRect();
                return {t: t.textContent.trim(), a: t.getAttribute('text-anchor'),
                  cx: (r.left + r.right) / 2, l: r.left, r: r.right}; });
              return {paths: paths.map(r => ({l: r.left, r: r.right})), texts};
            }""")
            path_l = min(x['l'] for x in mir['paths'])
            name = next(t for t in mir['texts'] if t['t'] == 'الفريق')
            self.assertLessEqual(name['r'], path_l + 2)
            one = next(t for t in mir['texts'] if t['t'] == '١')
            three = next(t for t in mir['texts'] if t['t'] == '٣')
            self.assertGreater(one['cx'], three['cx'])
            ticks = [t for t in mir['texts']
                     if re.fullmatch(r'[٠-٩]+', t['t']) and t['t'] not in ('١', '٢', '٣')]
            path_r = max(x['r'] for x in mir['paths'])
            self.assertTrue(any(t['l'] > path_r - 2 for t in ticks))
            # explore slider and chart move the same way (left to right)
            show_full(d, 'ex', wait=220)
            ex = p.evaluate("""() => {
              const el = document.getElementById('ex'), svg = el.querySelector('.cht');
              const trk = el.querySelector('.trk').getBoundingClientRect();
              const knb = el.querySelector('.knb').getBoundingClientRect();
              const c = svg.querySelector('.mk circle');
              const texts = [...svg.querySelectorAll('text')].map(t => ({
                t: t.textContent.trim(), a: t.getAttribute('text-anchor'), x: Number(t.getAttribute('x'))}));
              const xt = texts.filter(t => t.a === 'middle');
              return {knob: knb.left + knb.width / 2, trkL: trk.left, trkW: trk.width,
                cx: Number(c.getAttribute('cx')), xt, read: el.querySelector('.read').innerText.trim()};
            }""")
            self.assertAlmostEqual(ex['knob'], ex['trkL'] + ex['trkW'] * (8 / 10), delta=7)
            xby = {parse_local(t['t'], 'ar'): t['x'] for t in ex['xt']}
            # x ticks show 0..10 with the unit; compare marker against tick positions
            tx = [t for t in ex['xt'] if t['t'].startswith('٠')][0]
            t10 = [t for t in ex['xt'] if t['t'].startswith('١٠')][0]
            expected_cx = tx['x'] + (8 / 10) * (t10['x'] - tx['x'])
            self.assertAlmostEqual(ex['cx'], expected_cx, delta=2.5)
            # dragging left lowers the value and the graph dot moves left too
            box = p.locator('.slide.on .trk').bounding_box()
            p.mouse.click(box['x'] + box['width'] * 0.25,
                          box['y'] + box['height'] / 2)
            p.wait_for_timeout(120)
            low = p.evaluate("""() => {
              const el = document.getElementById('ex'), svg = el.querySelector('.cht');
              const knb = el.querySelector('.knb').getBoundingClientRect();
              const c = svg.querySelector('.mk circle');
              return {v: Number(el.querySelector('.knb').getAttribute('aria-valuenow')),
                knob: knb.left + knb.width / 2, cx: Number(c.getAttribute('cx'))};
            }""")
            self.assertLess(low['v'], 8)
            self.assertLess(low['cx'], ex['cx'])
            self.assertLess(low['knob'], ex['knob'])
            # keyboard arrows move the handle right for +1 in RTL too
            p.focus('.slide.on .knb')
            p.keyboard.press('End')
            p.wait_for_timeout(100)
            self.assertEqual(p.get_attribute('.slide.on .knb', 'aria-valuenow'), '10')
            p.keyboard.press('ArrowLeft')
            p.wait_for_timeout(100)
            self.assertEqual(float(p.get_attribute('.slide.on .knb', 'aria-valuenow')), 9)
            # pointer use releases focus; Space turns the page
            box = p.locator('.slide.on .trk').bounding_box()
            p.mouse.click(box['x'] + box['width'] * 0.5, box['y'] + box['height'] / 2)
            p.wait_for_timeout(100)
            self.assertNotIn('knb', p.evaluate(
                "document.activeElement ? document.activeElement.className : ''"))
            p.keyboard.press('Space')
            p.wait_for_timeout(250)
            self.assertEqual(p.evaluate('KIT.state().id'), 'end')

    def test_rtl_latin_digits_direction_and_arabic_negative(self):
        facts = {'neg': {'value': '\u061c-\u0668', 'source': 'Fixture', 'status': 'checked'}}
        slides = [
            {'id': 'bars', 'type': 'chart', 'title': 'أعمدة', 'unit': 'طلب',
             'data': [{'label': 'A', 'value': 120}, {'label': 'B', 'value': -8}]},
            {'id': 'ex', 'type': 'explore', 'title': 'منزلق', 'caption': 'قيمة',
             'x': {'label': 'س', 'min': 0, 'max': 100, 'start': 0, 'end': 50, 'step': 10},
             'series': [{'name': 'خط', 'expr': '{{neg}}+x'}],
             'say': 'عند {x} القيمة {a}.'},
        ]
        deck = make_deck(slides, lang='ar', locale='en-US', dir='rtl')
        with helpers.built(deck, facts=facts) as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'bars')
            info = p.evaluate("""() => {
              const el = document.getElementById('bars'), svg = el.querySelector('.cht');
              return [...svg.querySelectorAll('text.la')].map(t => {
                const n = t.getNumberOfChars(); const xs = [];
                for (let i = 0; i < n; i++) xs.push({ch: t.textContent[i],
                  x: (t.getStartPositionOfChar(i).x + t.getEndPositionOfChar(i).x) / 2});
                return {t: t.textContent, dir: getComputedStyle(t).direction, xs};
              });
            }""")
            pos = next(t for t in info if '120' in t['t'])
            self.assertEqual(pos['dir'], 'rtl')
            digits = [x['x'] for x in pos['xs'] if x['ch'].isdigit()]
            arab = [x['x'] for x in pos['xs'] if '\u0600' <= x['ch'] <= '\u06ff']
            self.assertGreater(sum(digits) / len(digits), sum(arab) / len(arab))
            neg = next(t for t in info if '-8' in t['t'] or '\u061c-8' in t['t'])
            self.assertTrue(neg['t'].startswith('-') or neg['t'].startswith('\u061c-'))
            # chart bar is negative (below the zero line)
            negrect = p.evaluate("""() => {
              const svg = document.querySelector('#bars .cht');
              const zero = [...svg.querySelectorAll('path')].map(e =>
                /^M0 ([\\d.]+)H/.exec(e.getAttribute('d') || '')).filter(Boolean)
                .map(m => Number(m[1]))[0];
              const rects = [...svg.querySelectorAll('rect.gy')].map(e => {
                const r = e.getBoundingClientRect(); const sr = svg.getBoundingClientRect();
                return {t: r.top - sr.top, b: r.bottom - sr.top}; });
              return {zero, rects};
            }""")
            self.assertEqual(p.evaluate("() => KIT.readNumber('\\u061c-\\u0668')"), -8)
            self.assertTrue(any(r['t'] >= negrect['zero'] - 1.5 for r in negrect['rects']))
            show_full(d, 'ex', wait=220)
            ex = p.evaluate("""() => {
              const el = document.getElementById('ex');
              return {read: el.querySelector('.read').innerText.trim(),
                sv: el.querySelector('.sv').textContent.trim()};
            }""")
            self.assertEqual(ex['sv'], '50')
            self.assertEqual(ex['read'], 'عند 50 القيمة 42.')
            self.assertNotIn('58', ex['read'])


class StyleLayoutAccessFixTests(unittest.TestCase):
    def test_names_categories_unit_contrast_forced_and_ax(self):
        long_names = ['Fixed costs per loan', 'All costs incl. fees',
                      'Seasonal adjustment', 'Emergency reserve']
        lines = [{'name': n, 'points': [[1, 10 + k], [2, 14 + k], [3, 12 + k]]}
                 for k, n in enumerate(long_names)]
        months = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
                  'August', 'September', 'October', 'November', 'December']
        base_slides = [
            {'id': 'l4a', 'type': 'chart', 'title': 'Four lines A', 'series': lines},
            {'id': 'l4b', 'type': 'chart', 'title': 'Four lines B', 'series': lines},
            {'id': 'l4c', 'type': 'chart', 'title': 'Four lines C', 'series': lines},
            {'id': 'months', 'type': 'chart', 'title': 'Twelve months',
             'xlabels': [[i + 1, m] for i, m in enumerate(months)],
             'series': [{'name': 'Count', 'points': [[i + 1, i + 2] for i in range(12)]}]},
            {'id': 'longx', 'type': 'chart', 'title': 'Long x labels',
             'xlabels': [[i + 1, f'Season period {i + 1}'] for i in range(12)],
             'series': [{'name': 'Count', 'points': [[i + 1, i + 2] for i in range(12)]}]},
            {'id': 'bars7', 'type': 'chart', 'title': 'Seven districts',
             'caption': 'Daily flow by district', 'unit': 'boardings a day',
             'data': [{'label': f'District {i}', 'value': 1000 + i * 777}
                      for i in range(7)]},
            {'id': 'bars7cap', 'type': 'chart', 'title': 'Seven districts again',
             'caption': 'Boardings a day by district', 'unit': 'boardings a day',
             'data': [{'label': f'District {i}', 'value': 1000 + i * 777}
                      for i in range(7)]},
            {'id': 'hi', 'type': 'chart', 'title': 'Highlighted bar',
             'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}]},
            {'id': 'ex', 'type': 'explore', 'title': 'Explore', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 0, 'end': 8, 'step': 1},
             'series': [{'name': 'Double', 'expr': '2*x'}], 'say': 'At {x}: {a}.'},
        ]
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(make_deck(base_slides), style=style) as html, \
                        helpers.opened(html) as d:
                    p = d.page
                    self.assertEqual(d.errors, [])
                    # AX: only the present slide's chart table is exposed
                    cdp = p.context.new_cdp_session(p)
                    cdp.send('Accessibility.enable')
                    def ax_tables():
                        tree = cdp.send('Accessibility.getFullAXTree')
                        return [n.get('name', {}).get('value', '') for n in tree['nodes']
                                if n.get('role', {}).get('value') == 'table']
                    p.evaluate('KIT.show(0, {full: true})')
                    p.wait_for_timeout(150)
                    self.assertEqual(ax_tables(), [], f'{style}: hidden chart totals in AX')
                    show_full(d, 'bars7')
                    names = ax_tables()
                    self.assertEqual(len(names), 1, f'{style}: AX tables {names}')
                    self.assertIn('Seven districts', names[0])
                    self.assertFalse(any('Four lines' in n for n in names))
                    # 12 month names are all there, no ellipsis, inside the chart
                    show_full(d, 'months')
                    months_info = p.evaluate("""() => {
                      const el = document.getElementById('months'), svg = el.querySelector('.cht');
                      const sr = svg.getBoundingClientRect();
                      return [...svg.querySelectorAll('text')].map(t => {
                        const r = t.getBoundingClientRect();
                        return {t: t.textContent.trim(), l: r.left, r: r.right,
                          top: r.top, bot: r.bottom, sr: [sr.left, sr.top, sr.right, sr.bottom]};
                      });
                    }""")
                    texts = [m['t'] for m in months_info]
                    for m in months:
                        self.assertIn(m, texts, f'{style}: missing month {m}')
                    self.assertFalse(any('…' in t for t in texts), f'{style}: cut {texts}')
                    for m in months_info:
                        self.assertGreaterEqual(m['l'], m['sr'][0] - 2)
                        self.assertLessEqual(m['r'], m['sr'][2] + 2)
                        self.assertGreaterEqual(m['top'], m['sr'][1] - 2)
                        self.assertLessEqual(m['bot'], m['sr'][3] + 2)
                    # long custom x labels are all present, turned or in two rows, no overlaps
                    show_full(d, 'longx')
                    lx = p.evaluate("""() => {
                      const el = document.getElementById('longx'), svg = el.querySelector('.cht');
                      const sr = svg.getBoundingClientRect();
                      const xs = [...svg.querySelectorAll('text')].filter(t =>
                        t.textContent.trim().startsWith('Season period')).map(t => {
                          const b = t.getBoundingClientRect();
                          return {t: t.textContent.trim(), l: b.left, r: b.right,
                            top: b.top, bot: b.bottom};
                        });
                      const hits = [];
                      for (let i = 0; i < xs.length; i++) for (let j = i + 1; j < xs.length; j++) {
                        const a = xs[i], b = xs[j];
                        const w = Math.min(a.r, b.r) - Math.max(a.l, b.l);
                        const h = Math.min(a.bot, b.bot) - Math.max(a.top, b.top);
                        if (w > 4 && h > 3) hits.push([a.t, b.t]);
                      }
                      return {texts: xs, hits};
                    }""")
                    self.assertEqual(len(lx['texts']), 12, f'{style}: {lx["texts"]}')
                    self.assertFalse(any('…' in x['t'] for x in lx['texts']))
                    self.assertEqual(lx['hits'], [], f'{style}: long x labels overlap')
                    for x in lx['texts']:
                        self.assertGreaterEqual(x['top'], -2)
                        self.assertLessEqual(x['bot'], 1082)
                    # four long names are complete (wrapped allowed, never cut)
                    show_full(d, 'l4a')
                    l4 = p.evaluate("""() => {
                      const el = document.getElementById('l4a'), svg = el.querySelector('.cht');
                      return [...svg.querySelectorAll('text')].map(t => t.textContent.trim());
                    }""")
                    joined = ' '.join(l4)
                    self.assertFalse(any('…' in t for t in l4), f'{style}: cut names {l4}')
                    for name in long_names:
                        self.assertIn(name, joined, f'{style}: missing name {name} in {l4}')
                    # seven bars with a long unit: unit once, values at least 26 px
                    for sid, caption_has in (('bars7', False), ('bars7cap', True)):
                        show_full(d, sid)
                        b7 = p.evaluate("""(id) => {
                          const el = document.getElementById(id), svg = el.querySelector('.cht');
                          const texts = [...svg.querySelectorAll('text')].map(t => ({
                            t: t.textContent.trim(),
                            fs: parseFloat(getComputedStyle(t).fontSize),
                            cls: t.getAttribute('class') || ''}));
                          return {texts, cap: el.querySelector('figcaption').textContent,
                            unit: KIT.L[KIT.els.findIndex(e => e.id === id)].unit};
                        }""", sid)
                        vals = [t for t in b7['texts']
                                if re.fullmatch(r'[\d.,]+', t['t']) and t['cls'] != '']
                        self.assertEqual(len(vals), 7, f'{style}/{sid}: values {b7["texts"]}')
                        self.assertGreaterEqual(min(v['fs'] for v in vals), 26,
                                                f'{style}/{sid}: small values {vals}')
                        unit = b7['unit']
                        chart_unit = [t for t in b7['texts'] if unit in t['t']]
                        cap_count = b7['cap'].lower().count(unit.lower())
                        self.assertLessEqual(cap_count, 1)
                        self.assertEqual(len(chart_unit) + cap_count, 1,
                                         f'{style}/{sid}: unit once, chart={chart_unit}, cap={b7["cap"]}')
                    # colour contrast, distinct shapes, no dashes, highlight mark
                    info = p.evaluate("""() => {
                      const out = {};
                      for (const id of ['l4a', 'l4b', 'l4c', 'hi']) {
                        const el = document.getElementById(id), svg = el.querySelector('.cht');
                        const probe = document.createElement('div');
                        probe.style.cssText = 'position:absolute;width:0;height:0';
                        el.appendChild(probe); probe.style.color = 'var(--panel, var(--bg))';
                        const ground = getComputedStyle(probe).color; probe.remove();
                        const paths = [...svg.querySelectorAll('path.dr')].map(e => ({
                          stroke: getComputedStyle(e).stroke,
                          dash: getComputedStyle(e).strokeDasharray}));
                        const marks = [...svg.querySelectorAll('.pm')].map(e =>
                          e.tagName.toLowerCase() + ':' +
                          (e.getAttribute('points') || e.getAttribute('r') || ''));
                        const hiRects = [...svg.querySelectorAll('rect')].filter(e => {
                          const f = e.getAttribute('fill') || '';
                          return f.includes('--hi') || f.startsWith('url(');
                        }).map(e => ({fill: getComputedStyle(e).fill,
                          stroke: getComputedStyle(e).stroke,
                          sw: parseFloat(getComputedStyle(e).strokeWidth) || 0}));
                        out[id] = {ground, paths, marks, hiRects, g: el.dataset.g};
                      }
                      return out;
                    }""")
                    for sid in ('l4a', 'l4b', 'l4c'):
                        it = info[sid]
                        ground = parse_bgr(it['ground'])
                        self.assertEqual(len(it['paths']), 4)
                        colours = [parse_bgr(x['stroke']) for x in it['paths']]
                        self.assertEqual(len(set(colours)), 4, f'{style}/{sid}: {colours}')
                        for c in colours:
                            self.assertGreaterEqual(colour_contrast(c, ground), 3.0 - .05,
                                                    f'{style}/{sid}: {c} on {ground}')
                        for x in it['paths']:
                            self.assertIn(x['dash'], ('none', '1px', ''), f'{style}: dash {x}')
                        self.assertGreaterEqual(len(it['marks']), 4)
                        self.assertGreaterEqual(len(set(
                            m.split(':')[0] + ':' + ('poly' if m.startswith('polygon') else m.split(':')[1])
                            for m in it['marks'])), 3, f'{style}: shapes {it["marks"]}')
                    hi = info['hi']
                    self.assertTrue(any(
                        (h['stroke'] not in ('none', '') and h['sw'] > 0)
                        or h['fill'].startswith('url(')
                        for h in hi['hiRects']),
                        f'{style}: highlight has only colour {hi["hiRects"]}')
                    # forced colours: text, lines and bars stay visible
                    p.emulate_media(forced_colors='active')
                    p.wait_for_timeout(80)
                    show_full(d, 'l4a')
                    forced_series = p.evaluate("""() => {
                      const el = document.getElementById('l4a'), svg = el.querySelector('.cht');
                      const texts = [...svg.querySelectorAll('text')].map(e =>
                        ({fill: getComputedStyle(e).fill}));
                      const lines = [...svg.querySelectorAll('path.dr')].map(e =>
                        getComputedStyle(e).stroke);
                      return {texts, lines};
                    }""")
                    show_full(d, 'hi')
                    forced_bars = p.evaluate("""() => {
                      const el = document.getElementById('hi'), svg = el.querySelector('.cht');
                      const rects = [...svg.querySelectorAll('rect')].map(e =>
                        ({fill: getComputedStyle(e).fill, stroke: getComputedStyle(e).stroke}));
                      const texts = [...svg.querySelectorAll('text')].map(e =>
                        getComputedStyle(e).fill);
                      const probe = document.createElement('div');
                      probe.style.cssText = 'position:absolute;width:0;height:0';
                      el.appendChild(probe); probe.style.color = 'Canvas';
                      const canvas = getComputedStyle(probe).color; probe.remove();
                      return {rects, texts, canvas};
                    }""")
                    canvas = parse_bgr(forced_bars['canvas'])
                    for t in forced_series['texts']:
                        self.assertGreaterEqual(colour_contrast(parse_bgr(t['fill']), canvas), 4.5)
                    for s in forced_series['lines']:
                        self.assertGreaterEqual(colour_contrast(parse_bgr(s), canvas), 3.0)
                    for r in forced_bars['rects']:
                        self.assertGreaterEqual(colour_contrast(parse_bgr(r['fill']), canvas), 3.0)
                    for t in forced_bars['texts']:
                        self.assertGreaterEqual(colour_contrast(parse_bgr(t), canvas), 4.5)
                    p.emulate_media(forced_colors='none')
                    p.wait_for_timeout(80)

    def test_stage_brand_ground_highlight_contrast(self):
        if 'stage' not in STYLES:
            self.skipTest('stage style missing')
        slides = [
            {'id': f'b{i}', 'type': 'chart', 'title': f'Bars {i}',
             'data': [{'label': 'A', 'value': 3}, {'label': 'B', 'value': 5, 'hi': True}]}
            for i in range(3)
        ]
        deck = make_deck(slides, brand={'accent': '#8B3DFF'})
        with helpers.built(deck, style='stage') as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            found = False
            for i in range(3):
                show_full(d, f'b{i}')
                r = p.evaluate(f"""() => {{
                  const el = document.getElementById('b{i}'), svg = el.querySelector('.cht');
                  const probe = document.createElement('div');
                  probe.style.cssText = 'position:absolute;width:0;height:0';
                  el.appendChild(probe); probe.style.color = 'var(--panel, var(--bg))';
                  const ground = getComputedStyle(probe).color; probe.remove();
                  const hi = [...svg.querySelectorAll('rect')].find(e => {{
                    const f = e.getAttribute('fill') || '';
                    return f.includes('--hi');
                  }});
                  return {{ground, fill: hi ? getComputedStyle(hi).fill : null,
                    stroke: hi ? getComputedStyle(hi).stroke : null,
                    sw: hi ? parseFloat(getComputedStyle(hi).strokeWidth) || 0 : 0}};
                }}""")
                if parse_bgr(r['ground']) == parse_bgr('rgb(139, 61, 255)'):
                    found = True
                    self.assertIsNotNone(r['fill'])
                    contrast = colour_contrast(parse_bgr(r['fill']), parse_bgr(r['ground']))
                    self.assertGreaterEqual(contrast, 3.0 - .05)
                    self.assertTrue(contrast >= 3.0 or r['sw'] > 0)
            self.assertTrue(found, 'no bar slide landed on the stage brand ground')


class SliderFocusKeyFixTests(unittest.TestCase):
    def test_pointer_releases_focus_and_page_keys_turn_the_page(self):
        slide = {'id': 'ex', 'type': 'explore', 'title': 'A slider', 'caption': 'Value',
                 'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 2, 'end': 6, 'step': 1},
                 'series': [{'name': 'Double', 'expr': '2*x'}], 'say': 'At {x}: {a}.'}
        end = {'id': 'end', 'type': 'statement', 'text': 'Done.'}
        with helpers.built(make_deck([slide, end])) as html, helpers.opened(html) as d:
            p = d.page
            self.assertEqual(d.errors, [])
            show_full(d, 'ex', wait=200)
            box = p.locator('.slide.on .trk').bounding_box()
            p.mouse.click(box['x'] + box['width'] * 0.5, box['y'] + box['height'] / 2)
            p.wait_for_timeout(100)
            active = p.evaluate("document.activeElement ? document.activeElement.className : ''")
            self.assertNotIn('knb', active)
            # mouse use then Space, Enter, PageDown and PageUp move the talk
            for key in ('Space',):
                p.keyboard.press(key)
                p.wait_for_timeout(200)
                self.assertEqual(p.evaluate('KIT.state().id'), 'end')
                p.keyboard.press('PageUp')
                p.wait_for_timeout(150)
                self.assertEqual(p.evaluate('KIT.state().id'), 'ex')
            point = p.locator('.slide.on .trk').bounding_box()
            p.mouse.click(point['x'] + point['width'] * 0.4,
                          point['y'] + point['height'] / 2)
            p.wait_for_timeout(80)
            p.keyboard.press('PageDown')
            p.wait_for_timeout(150)
            self.assertEqual(p.evaluate('KIT.state().id'), 'end')
            p.keyboard.press('PageUp')
            p.wait_for_timeout(150)
            point = p.locator('.slide.on .trk').bounding_box()
            p.mouse.click(point['x'] + point['width'] * 0.4,
                          point['y'] + point['height'] / 2)
            p.wait_for_timeout(80)
            p.keyboard.press('Enter')
            p.wait_for_timeout(150)
            self.assertEqual(p.evaluate('KIT.state().id'), 'end')
            p.keyboard.press('PageUp')
            p.wait_for_timeout(150)
            # keyboard user keeps focus on handle; arrows/Home/End move handle,
            # PageUp/PageDown/Space/Enter still turn the page
            p.focus('.slide.on .knb')
            start = float(p.get_attribute('.slide.on .knb', 'aria-valuenow'))
            p.keyboard.press('ArrowRight')
            p.wait_for_timeout(50)
            self.assertEqual(float(p.get_attribute('.slide.on .knb', 'aria-valuenow')), start + 1)
            p.keyboard.press('Home')
            self.assertEqual(float(p.get_attribute('.slide.on .knb', 'aria-valuenow')), 0)
            p.keyboard.press('End')
            self.assertEqual(float(p.get_attribute('.slide.on .knb', 'aria-valuenow')), 10)
            self.assertEqual(p.evaluate('KIT.state().id'), 'ex')
            p.keyboard.press('PageDown')
            p.wait_for_timeout(150)
            self.assertEqual(p.evaluate('KIT.state().id'), 'end')
            p.keyboard.press('PageUp')
            p.wait_for_timeout(150)
            p.focus('.slide.on .knb')
            p.keyboard.press('Space')
            p.wait_for_timeout(150)
            self.assertEqual(p.evaluate('KIT.state().id'), 'end')


class ColourBlindPaletteTests(unittest.TestCase):
    """The values handed to the style lanes keep 3:1 and stay apart under 3 simulations."""
    MATRICES = {
        'protan': [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216],
                   [-0.003882, -0.048116, 1.051998]],
        'deutan': [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413],
                   [-0.011820, 0.042940, 0.968881]],
        'tritan': [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602],
                   [0.004733, 0.691367, 0.303900]],
    }
    PROPOSED = {
        'editorial': ('#F1F2EC', ['#101512', '#1F5FA8', '#B0785C', '#5C5C08']),
        'control-room': ('#F6F8F7', ['#0878B0', '#8C3F52', '#401694', '#006600']),
        'stage': ('#FF5A1F', ['#0B0A09', '#4A3F34', '#2424B0', '#78086A']),
    }

    def test_proposed_values_contrast_and_colour_blind_gaps(self):
        def h(c):
            c = c.lstrip('#')
            return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        def sim(c, m):
            r, g, b = (v / 255 for v in c)
            return [max(0, min(1, m[i][0] * r + m[i][1] * g + m[i][2] * b)) * 255
                    for i in range(3)]
        def dist(a, b):
            return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))
        for name, (bg, cols) in self.PROPOSED.items():
            ground = h(bg)
            rgbs = [h(c) for c in cols]
            for c in rgbs:
                self.assertGreaterEqual(colour_contrast(c, ground), 3.0, name)
            for simname, m in self.MATRICES.items():
                sims = [sim(c, m) for c in rgbs]
                worst = min(dist(sims[i], sims[j]) for i in range(4) for j in range(i + 1, 4))
                self.assertGreater(worst, 45, f'{name}/{simname}: {worst:.1f}')


if __name__ == '__main__':
    unittest.main()
