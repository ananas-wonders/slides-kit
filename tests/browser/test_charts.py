"""Chart and scale checks: true numbers, layouts, facts, new fields, RTL, table and errors."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']
LONG_LABEL = ('This is an extremely long label that should stay inside the slide '
              'and chart without trouble at all')


def deck(slides, **extra):
    base = {
        'title': 'Chart tests', 'subtitle': 'Charts at the limits', 'event': 'Tests',
        'names': ['Test Author'], 'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [{'id': 'cover', 'type': 'cover'}] + slides}],
    }
    base.update(extra)
    return base


def feature_slides():
    four = []
    for k, name in enumerate(['Line A', 'Line B', 'Line C', 'Line D']):
        four.append({'name': name, 'points': [[1, 1 + k], [2, 2 + k], [3, 5.0 + k * .2]]})
    many = [{'label': f'Item {i + 1}', 'value': (i * 7) % 23 + 1} for i in range(30)]
    return [
        {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'unit': ' min',
         'data': [{'label': 'One', 'value': 4.4}, {'label': 'Two', 'value': 4.5},
                  {'label': 'Zero', 'value': 0}]},
        {'id': 'neg-bars', 'type': 'chart', 'title': 'Negative bars',
         'data': [{'label': 'Up', 'value': 12}, {'label': 'Down', 'value': -8},
                  {'label': 'More down', 'value': -3}]},
        {'id': 'side-bars', 'type': 'chart', 'title': 'Sideways bars', 'sideways': True,
         'data': [{'label': 'One', 'value': 12}, {'label': 'Two', 'value': -8},
                  {'label': 'Three', 'value': 5}]},
        {'id': 'lines', 'type': 'chart', 'title': 'Negative line',
         'series': [{'name': 'Change', 'points': [[1, -4], [2, 3], [3, -2], [4, 5]]}]},
        {'id': 'one-point', 'type': 'chart', 'title': 'One point',
         'series': [{'name': 'Only', 'points': [[2020, 4.4]]}]},
        {'id': 'zeros', 'type': 'chart', 'title': 'Zeros',
         'series': [{'name': 'Flat', 'points': [[1, 0], [2, 0], [3, 0]]}]},
        {'id': 'huge', 'type': 'chart', 'title': 'Huge values',
         'say': 'Look at the last bar.',
         'data': [{'label': lbl, 'value': v} for lbl, v in zip(
             'ABCDEF', [1234567890123, 2234567890123, 3234567890123,
                        4234567890123, 5234567890123, 6234567890123])]},
        {'id': 'tiny', 'type': 'chart', 'title': 'Tiny values',
         'series': [{'name': 'Tiny', 'points': [[1, 0.00001], [2, 0.00002], [3, 0.00003]]}]},
        {'id': 'many', 'type': 'chart', 'title': 'Many bars', 'data': many},
        {'id': 'long', 'type': 'chart', 'title': 'Long label',
         'data': [{'label': LONG_LABEL, 'value': 42, 'hi': True},
                  {'label': 'Short', 'value': 18}]},
        {'id': 'four', 'type': 'chart', 'title': 'Four lines', 'series': four},
        {'id': 'stack', 'type': 'chart', 'title': 'Stacked', 'stack': True,
         'keys': ['Fuel', 'Power'],
         'data': [{'label': '2022', 'values': {'Fuel': 12, 'Power': 8}},
                  {'label': '2023', 'values': {'Fuel': 15, 'Power': 5}}]},
        {'id': 'group', 'type': 'chart', 'title': 'Grouped', 'group': True,
         'keys': ['Fuel', 'Power', 'Heat'],
         'data': [{'label': '2022', 'values': [10, 6, 4]},
                  {'label': '2023', 'values': [12, 5, 3]}]},
        {'id': 'target', 'type': 'chart', 'title': 'Target bars',
         'target': {'value': 70, 'label': 'Target 70'},
         'data': [{'label': 'One', 'value': 50}, {'label': 'Two', 'value': 80}]},
        {'id': 'dots', 'type': 'chart', 'title': 'Dots', 'dots': True,
         'series': [{'name': 'Line', 'points': [[1, 1], [2, 2], [3, 1.5], [4, 3]]}]},
        {'id': 'hi-none', 'type': 'chart', 'title': 'No highlight',
         'data': [{'label': 'A', 'value': 4}, {'label': 'B', 'value': 6}]},
        {'id': 'hi-two', 'type': 'chart', 'title': 'Two highlights',
         'data': [{'label': 'A', 'value': 4, 'hi': True}, {'label': 'B', 'value': 6},
                  {'label': 'C', 'value': 8, 'hi': True}]},
    ]


GEOM = """(sid) => {
  const i = KIT.els.findIndex(e => e.id === sid);
  KIT.show(i, {full: true});
  return new Promise(resolve => setTimeout(() => {
    const el = KIT.els[i], svg = el.querySelector('.cht');
    const box = e => { const r = e.getBoundingClientRect();
      return {l: r.left, r: r.right, top: r.top, bot: r.bottom, w: r.width, h: r.height}; };
    const texts = [...el.querySelectorAll('.cht text')].map(e => {
      const b = box(e), size = parseFloat(getComputedStyle(e).fontSize);
      const mid = (b.top + b.bot) / 2, hh = size * .72;
      return {t: e.textContent.trim(), anchor: e.getAttribute('text-anchor'), size,
        full: e.getAttribute('data-full') || '', l: b.l, r: b.r, w: b.w,
        top: mid - hh / 2, bot: mid + hh / 2, h: hh, rawTop: b.top, rawBot: b.bot};
    });
    const bars = [...el.querySelectorAll('.cht rect.gx, .cht rect.gy')].map(e => ({
      fill: e.getAttribute('fill'), ...box(e)}));
    const rects = [...el.querySelectorAll('.cht rect')].map(e => ({
      fill: e.getAttribute('fill'), cls: e.getAttribute('class') || '', ...box(e)}));
    const paths = [...el.querySelectorAll('.cht path.dr')].map(e => ({
      stroke: getComputedStyle(e).stroke, d: e.getAttribute('d') || '',
      ...box(e)}));
    const special = [...el.querySelectorAll('.cht path.tg, .cht path.mkline')].map(e => ({
      cls: e.getAttribute('class'), d: e.getAttribute('d') || '', ...box(e)}));
    const marks = [...el.querySelectorAll('.cht .pm')].map(e => e.tagName.toLowerCase());
    const holder = svg ? document.getElementById(svg.getAttribute('aria-describedby')) : null;
    resolve({
      slide: box(el), svg: svg ? box(svg) : null,
      viewBox: svg ? svg.getAttribute('viewBox') : '',
      nan: svg ? /NaN|Infinity|undefined/.test(svg.innerHTML) : true,
      direction: svg ? getComputedStyle(svg).direction : '',
      texts, bars, rects, paths, special, marks,
      tableId: svg ? svg.getAttribute('aria-describedby') : null,
      tableText: holder ? holder.textContent : null,
      tableInSlide: holder ? el.contains(holder) : null,
      tableHidden: holder ? (() => {
        const s = getComputedStyle(holder.closest('.chart-data') || holder);
        return s.overflow === 'hidden' || s.position === 'absolute';
      })() : false,
    });
  }, 180));
}"""


def geom(deck_obj, sid):
    return deck_obj.page.evaluate(GEOM, sid)


def overlaps(texts):
    out = []
    for a in range(len(texts)):
        for b in range(a + 1, len(texts)):
            A, B = texts[a], texts[b]
            w = min(A['r'], B['r']) - max(A['l'], B['l'])
            h = min(A['bot'], B['bot']) - max(A['top'], B['top'])
            if w > 4 and h > 3:
                out.append((A['t'], B['t'], round(w), round(h)))
    return out


def assert_readable(tc, g, where):
    tc.assertFalse(g['nan'], f'{where}: NaN or Infinity in the chart SVG')
    tc.assertEqual(g['direction'], 'ltr', f'{where}: the chart SVG must stay left to right')
    s = g['slide']
    off_slide = [t for t in g['texts'] if t['l'] < s['l'] - 2 or t['r'] > s['r'] + 2
                 or t['top'] < s['top'] - 2 or t['bot'] > s['bot'] + 2]
    tc.assertEqual(off_slide, [], f'{where}: text off the slide: {off_slide}')
    v = g['svg']
    off_svg = [t for t in g['texts'] if t['l'] < v['l'] - 2 or t['r'] > v['r'] + 2
               or t['top'] < v['top'] - 2 or t['bot'] > v['bot'] + 2]
    tc.assertEqual(off_svg, [], f'{where}: text off the chart: {off_svg}')
    hits = overlaps(g['texts'])
    tc.assertEqual(hits, [], f'{where}: chart text overlaps: {hits}')


class ScaleFunctionTests(unittest.TestCase):
    def test_format_scale_read_fact(self):
        facts = {'wait': {'value': 27, 'show': '27 minutes'}}
        with helpers.built(deck([]), facts=facts) as html, helpers.opened(html) as d:
            r = d.page.evaluate("""() => {
              const out = {};
              out.f44 = KIT.formatNumber(4.4);
              out.fStep = KIT.formatNumber(7.5, {step: 2.5});
              out.fYear = KIT.formatNumber(2020, {group: false});
              out.fUnit = KIT.formatNumber(27, {unit: 'min'});
              out.fPct = KIT.formatNumber(27, {unit: '%'});
              out.old = KIT.fmt(4.4);
              const s9 = KIT.niceScale(0, 9);
              out.s9 = s9.ticks.map(t => KIT.formatNumber(t, {decimals: s9.decimals}));
              out.s10 = KIT.niceScale(0, 10).ticks.length;
              out.s100 = KIT.niceScale(0, 100).ticks.length;
              const tiny = KIT.niceScale(0, 0.00003);
              out.tiny = tiny.ticks.map(t => KIT.formatNumber(t, {decimals: tiny.decimals}));
              const neg = KIT.niceScale(-10, 5);
              out.neg = {lo: neg.lo, hi: neg.hi, hasZero: neg.ticks.includes(0)};
              const zero = KIT.niceScale(0, 0);
              out.zero = {hi: zero.hi, n: zero.ticks.length};
              out.nan = KIT.niceScale(NaN, 1);
              out.en = [KIT.readNumber('1,284.50'), KIT.readNumber('1,284'),
                KIT.readNumber('27%'), KIT.readNumber('\\u221210')];
              const old = KIT.D.locale;
              KIT.D.locale = 'de-DE';
              out.de = [KIT.formatNumber(1284.5, {decimals: 1}),
                KIT.readNumber('1.284.500'), KIT.readNumber('1.284,50')];
              KIT.D.locale = 'ar-EG';
              out.arFmt = KIT.formatNumber(27);
              out.ar = [KIT.readNumber('\\u0662\\u0667'), KIT.readNumber('\\u0661\\u0662\\u066B\\u0665')];
              KIT.D.locale = old;
              out.fact = [KIT.factNumber('{{wait}}'), KIT.factNumber('{{missing}}'), KIT.factNumber(12.5)];
              return out;
            }""")
        self.assertEqual(r['f44'], '4.4')
        self.assertEqual(r['fStep'], '7.5')
        self.assertEqual(r['fYear'], '2020')
        self.assertEqual(r['fUnit'], '27 min')
        self.assertEqual(r['fPct'], '27%')
        self.assertEqual(r['old'], '4.4')
        self.assertIn('7.5', r['s9'])
        self.assertGreaterEqual(r['s10'], 4)
        self.assertGreaterEqual(r['s100'], 4)
        self.assertGreaterEqual(len(set(r['tiny'])), 3)
        self.assertLessEqual(r['neg']['lo'], -10)
        self.assertGreaterEqual(r['neg']['hi'], 5)
        self.assertTrue(r['neg']['hasZero'])
        self.assertGreater(r['zero']['hi'], 0)
        self.assertGreaterEqual(r['zero']['n'], 2)
        self.assertIsNone(r['nan'])
        self.assertEqual(r['en'], [1284.5, 1284, 27, -10])
        self.assertEqual(r['de'], ['1.284,5', 1284500, 1284.5])
        self.assertNotEqual(r['arFmt'], '27')
        self.assertEqual(r['ar'], [27, 12.5])
        self.assertEqual(r['fact'], [27, None, 12.5])


class ChartStyleTests(unittest.TestCase):
    def check_slides(self, d, style, slides, rtl=False):
        self.assertEqual(d.errors, [])
        g = {}
        for slide in slides:
            g[slide['id']] = geom(d, slide['id'])
            assert_readable(self, g[slide['id']], f'{style}{" RTL" if rtl else ""}/{slide["id"]}')

        def texts(sid):
            return [t['t'] for t in g[sid]['texts']]

        if not rtl:
            bar_texts = texts('bars')
            self.assertTrue(any(t.startswith('4.4') for t in bar_texts), bar_texts)
            self.assertTrue(any(t.startswith('4.5') for t in bar_texts), bar_texts)
            self.assertTrue(any(t.startswith('0.0') for t in bar_texts), bar_texts)
            self.assertNotIn('4 min', bar_texts)
            self.assertNotIn('5 min', bar_texts)
            self.assertTrue(any(b['h'] == 0 for b in g['bars']['bars']),
                            f'{style}: a zero bar must have no height: {g["bars"]["bars"]}')
            self.assertIn('4.4', g['bars']['tableText'])
            self.assertIn('4.5', g['bars']['tableText'])
            self.assertTrue(g['bars']['tableId'])
            self.assertTrue(g['bars']['tableInSlide'])
            self.assertTrue(g['bars']['tableHidden'])

            paths = d.page.evaluate("(i)=>[...KIT.els[i].querySelectorAll('.cht path')]"
                                    ".map(p=>p.getAttribute('d'))",
                                    d.page.evaluate("KIT.els.findIndex(e=>e.id==='neg-bars')"))
            zy = None
            for p in paths:
                m = re.match(r'^M0 ([\d.]+)H', p or '')
                if m:
                    zy = float(m.group(1))
            self.assertIsNotNone(zy, 'no zero line on negative bars')
            zy += g['neg-bars']['svg']['top']
            up = next(b for b in g['neg-bars']['bars'] if b['bot'] <= zy + 2)
            down = next(b for b in g['neg-bars']['bars'] if b['top'] >= zy - 2 and b['h'] > 2)
            self.assertLessEqual(up['bot'], zy + 2)
            self.assertGreaterEqual(down['top'], zy - 2)
            self.assertGreater(down['h'], 0)

            self.assertIn('2020', texts('one-point'))
            self.assertNotIn('2,020', texts('one-point'))
            self.assertGreaterEqual(len(g['one-point']['marks']), 1)
            self.assertGreaterEqual(len(g['zeros']['texts']), 2)
            self.assertTrue(all(re.match(r'^-?[\d.,]+$', t) for t in texts('zeros')[:4]))

            self.assertTrue(any(re.fullmatch(r'\d+\.\d+T', t) for t in texts('huge')),
                            texts('huge'))
            self.assertIn('6,234,567,890,123', g['huge']['tableText'])
            self.assertIn('1,234,567,890,123', g['huge']['tableText'])
            tick_texts = [t for t in texts('tiny') if re.match(r'^0\.0+\d+$', t)]
            self.assertGreaterEqual(len(set(tick_texts)), 3, texts('tiny'))

            self.assertEqual(len(g['many']['bars']), 30)
            self.assertTrue(all(t['size'] >= 22 for t in g['many']['texts']))

            long_texts = texts('long')
            # shown whole on up to three lines, or shortened with the whole label as its tooltip
            whole = LONG_LABEL in ' '.join(long_texts)
            self.assertTrue(whole or any(t.endswith('…') for t in long_texts), long_texts)
            self.assertIn(LONG_LABEL, g['long']['tableText'])
            self.assertTrue(whole or any(t['full'] == LONG_LABEL for t in g['long']['texts']))

            strokes = {p['stroke'] for p in g['four']['paths']}
            self.assertEqual(len(strokes), 4, f'{style}: line colours {strokes}')
            self.assertGreaterEqual(len(g['four']['marks']), 4)
            self.assertTrue(set(g['four']['marks']) >= {'circle', 'rect', 'polygon'},
                            f'{style}: line markers {g["four"]["marks"]}')
            self.assertTrue(all(f'Line {x}' in texts('four') for x in 'ABCD'))

            self.assertEqual(len(g['stack']['bars']), 4)
            self.assertEqual(len({b['fill'] for b in g['stack']['bars']}), 2)
            self.assertIn('Fuel', texts('stack'))
            self.assertIn('Power', texts('stack'))
            self.assertIn('Total', g['stack']['tableText'])
            self.assertIn('20', g['stack']['tableText'])

            self.assertEqual(len(g['group']['bars']), 6)
            self.assertEqual(len({b['fill'] for b in g['group']['bars']}), 3)
            for key in ('Fuel', 'Power', 'Heat'):
                self.assertIn(key, texts('group'))
            self.assertIn('Fuel', g['group']['tableText'])

            self.assertTrue(any(p['cls'] == 'tg' for p in g['target']['special']))
            self.assertIn('Target 70', texts('target'))
            self.assertIn('Target: Target 70', g['target']['tableText'])

            self.assertGreaterEqual(len(g['dots']['marks']), 5)

            marked = lambda b: b['fill'] == 'var(--hi)' or b['fill'].startswith('url(')
            hi_two = [b for b in g['hi-two']['bars'] if marked(b)]
            self.assertEqual(len(hi_two), 2)
            hi_none = [b for b in g['hi-none']['bars'] if marked(b)]
            self.assertEqual(hi_none, [])
        else:
            bar_box = g['side-bars']['bars']
            plot_r = max(b['r'] for b in bar_box)
            plot_l = min(b['l'] for b in bar_box)
            cats = [t for t in g['side-bars']['texts'] if t['t'] in ('One', 'Two', 'Three')]
            vals = [t for t in g['side-bars']['texts'] if t['t'] in ('12', '-8', '5')]
            self.assertEqual(len(cats), 3, g['side-bars']['texts'])
            self.assertEqual(len(vals), 3, g['side-bars']['texts'])
            self.assertTrue(all(t['l'] > plot_r + 2 for t in cats), f'{style} RTL categories not right')
            self.assertTrue(all(t['anchor'] == 'start' for t in cats), f'{style} RTL cat anchors')
            cat_left = min(t['l'] for t in cats)
            self.assertTrue(all(t['r'] < cat_left - 2 for t in vals), f'{style} RTL values next to cats')
            for t in vals:
                cy = (t['top'] + t['bot']) / 2
                bar = min(bar_box, key=lambda b: abs((b['top'] + b['bot']) / 2 - cy))
                if t['t'] == '-8':
                    self.assertEqual(t['anchor'], 'start')
                    self.assertGreater(t['l'], bar['r'] + 2, f'{style} RTL negative value side')
                else:
                    self.assertEqual(t['anchor'], 'end')
                    self.assertLess(t['r'], bar['l'] - 2, f'{style} RTL positive value side')
            vcent = {t['t']: (t['l'] + t['r']) / 2 for t in g['bars']['texts']
                     if t['t'] in ('One', 'Two', 'Zero')}
            self.assertGreater(vcent['One'], vcent['Two'], f'{style} RTL vertical bar order')
            self.assertGreater(vcent['Two'], vcent['Zero'], f'{style} RTL vertical bar order')
            self.assertIn('-8', [t['t'] for t in g['side-bars']['texts']])

            line_paths = g['lines']['paths']
            path_r = max(p['r'] for p in line_paths)
            path_l = min(p['l'] for p in line_paths)
            ticks = [t for t in g['lines']['texts'] if t['anchor'] == 'end']
            self.assertTrue(ticks, g['lines']['texts'])
            self.assertTrue(all(t['r'] < path_l + 2 for t in ticks), f'{style} RTL y ticks not left')
            ends = [t for t in g['lines']['texts'] if t['t'] == 'Change']
            self.assertEqual(len(ends), 1)
            self.assertGreater(ends[0]['l'], path_r - 2, f'{style} RTL series name not right')

            x1 = next(t for t in g['lines']['texts'] if t['t'] == '1' and t['anchor'] == 'middle')
            x4 = next(t for t in g['lines']['texts'] if t['t'] == '4' and t['anchor'] == 'middle')
            self.assertLess((x1['l'] + x1['r']) / 2, (x4['l'] + x4['r']) / 2,
                            f'{style} RTL time axis should still run left to right')

            self.assertGreaterEqual(len({p['stroke'] for p in g['four']['paths']}), 4)
            neg_texts = [t for t in g['bars']['texts'] if t['t'].startswith('-')]
            self.assertTrue(neg_texts or any('-' in t['t'] for t in g['lines']['texts']))

    def test_all_styles_ltr(self):
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck(feature_slides()), style=style) as html, \
                        helpers.opened(html) as d:
                    self.check_slides(d, style, feature_slides(), rtl=False)

    def test_all_styles_rtl(self):
        slides = [s for s in feature_slides()
                  if s['id'] in ('bars', 'neg-bars', 'side-bars', 'lines', 'four', 'stack',
                                 'group', 'many')]
        for style in STYLES:
            with self.subTest(style=style):
                data = deck(slides, dir='rtl', lang='ar', locale='en-US')
                with helpers.built(data, style=style) as html, helpers.opened(html) as d:
                    self.check_slides(d, style, slides, rtl=True)


class ChartFeatureTests(unittest.TestCase):
    def test_facts_and_mirror_time(self):
        slides = [
            {'id': 'fact-bars', 'type': 'chart', 'title': 'Facts in bars',
             'data': [{'label': 'A', 'value': '{{wait}}'},
                      {'label': 'B', 'value': '{{wait2}}'},
                      {'label': 'C', 'value': 7}]},
            {'id': 'fact-line', 'type': 'chart', 'title': 'Facts in points',
             'series': [{'name': 'Wait', 'points': [[1, '{{wait}}'], [2, '{{wait2}}']]}]},
            {'id': 'mirror', 'type': 'chart', 'title': 'Mirrored time',
             'mirror_time': True,
             'series': [{'name': 'Weeks', 'points': [[1, 2], [2, 3], [3, 4], [4, 5]]}]},
        ]
        facts = {'wait': {'value': 27, 'show': '27 minutes'},
                 'wait2': {'value': 14, 'show': '14 minutes'}}
        with helpers.built(deck(slides), facts=facts) as html, helpers.opened(html) as d:
            g = {s['id']: geom(d, s['id']) for s in slides}
            for sid, item in g.items():
                assert_readable(self, item, sid)
            texts = [t['t'] for t in g['fact-bars']['texts']]
            self.assertIn('27 minutes', texts)
            self.assertIn('14 minutes', texts)
            self.assertIn('7', texts)
            self.assertIn('27', g['fact-bars']['tableText'])
            self.assertIn('27', g['fact-line']['tableText'])
            self.assertIn('14', g['fact-line']['tableText'])
            heights = sorted([b['h'] for b in g['fact-bars']['bars']], reverse=True)
            self.assertAlmostEqual(heights[0] / heights[1], 27 / 14, places=1)
            self.assertEqual(g['fact-line']['nan'], False)

        # mirror_time with RTL is tested in the RTL deck below.

    def test_mirror_time_rtl_reverses_time_only(self):
        slides = [{'id': 'mirror', 'type': 'chart', 'title': 'Mirrored time',
                   'mirror_time': True,
                   'series': [{'name': 'Weeks', 'points': [[1, 2], [2, 3], [3, 4], [4, 5]]}]}]
        with helpers.built(deck(slides, dir='rtl', lang='ar', locale='en-US'), style='bureau') as html, \
                helpers.opened(html) as d:
            g = geom(d, 'mirror')
            assert_readable(self, g, 'mirror')
            pts = {t['t']: (t['l'] + t['r']) / 2 for t in g['texts'] if t['t'] in '1234'}
            self.assertGreater(pts['1'], pts['2'])
            self.assertGreater(pts['2'], pts['3'])
            self.assertGreater(pts['3'], pts['4'])

    def test_equal_x_points_draw_one_tick_and_mark(self):
        slides = [{'id': 'equal-x', 'type': 'chart', 'title': 'Equal x',
                   'series': [{'name': 'Same', 'points': [[2024, 10], [2025, 20]]}]}]
        with helpers.built(deck(slides)) as html, helpers.opened(html) as d:
            d.page.evaluate("""() => {
              const i = KIT.L.findIndex(s => s.id === 'equal-x');
              KIT.L[i].series[0].points = [[2024, 10], [2024, 20]];
            }""")
            item = geom(d, 'equal-x')
            texts = [t['t'] for t in item['texts']]
            self.assertEqual(texts.count('2024'), 1)
            self.assertGreaterEqual(len(item['marks']), 1)
            self.assertEqual(d.errors, [])

    def test_chart_errors_name_slide_and_field(self):
        slides = [
            {'id': 'bad-bar', 'type': 'chart', 'title': 'Bad bar',
             'data': [{'label': 'A', 'value': 5}]},
            {'id': 'bad-line', 'type': 'chart', 'title': 'Bad line',
             'series': [{'name': 'S', 'points': [[1, 2], [2, 3]]}]},
            {'id': 'bad-max', 'type': 'chart', 'title': 'Bad max', 'max': 10,
             'series': [{'name': 'S', 'points': [[1, 2], [2, 8]]}]},
        ]
        with helpers.built(deck(slides)) as html, helpers.opened(html) as d:
            r = d.page.evaluate("""() => {
              const out = {};
              const run = (id, change) => {
                const i = KIT.L.findIndex(s => s.id === id);
                change(KIT.L[i]);
                const before = KIT.problems.length;
                KIT.parts[i].draw();
                return KIT.problems.slice(before).map(p => p.error).join(' | ') || null;
              };
              out.value = run('bad-bar', s => { s.data[0].value = 'abc'; });
              out.points = run('bad-line', s => { s.series[0].points = []; });
              out.max = run('bad-max', s => { s.max = 1; });
              return out;
            }""")
        self.assertIn('bad-bar', r['value'])
        self.assertIn('data[0].value', r['value'])
        self.assertIn('bad-line', r['points'])
        self.assertIn('series[0].points', r['points'])
        self.assertIn('bad-max', r['max'])
        self.assertIn('"max"', r['max'])


if __name__ == '__main__':
    unittest.main()
