"""Final fixes for lane slides: custom html, Arabic numbers and percent, xunit,
grouping, odd points, edit labels and spoken commas."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = helpers.styles()
PARALLEL = True
VIEWPORTS = ((1920, 1080), (1366, 768), (1024, 768))


def deck_with(slides, **extra):
    base = {
        'title': 'Slides checks', 'event': 'Checks', 'names': ['Test Author'],
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'}] + slides}],
    }
    base.update(extra)
    return base


def show(deck, sid):
    idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', sid)
    if idx < 0:
        raise AssertionError(f'no slide {sid}')
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    deck.page.wait_for_timeout(160)


def resize(deck, width, height):
    deck.page.set_viewport_size({'width': width, 'height': height})
    deck.page.wait_for_timeout(160)


class CustomHtmlTests(unittest.TestCase):
    def test_custom_blocks_defaults_in_every_style(self):
        slides = [
            {'id': 'month', 'type': 'custom', 'title': 'Week by week',
             'html': '<ol><li>Soak and sow.</li><li>Thin the seedlings.</li>'
                     '<li>Pinch the tips.</li><li>Feed with compost tea.</li></ol>',
             'notes': 'x'},
            {'id': 'blocks', 'type': 'custom', 'title': 'Blocks',
             'html': '<h2>Plan</h2><p>Intro line.</p><ul><li>One</li><li>Two</li></ul>'
                     '<h3>Notes</h3><table><thead><tr><th>Week</th><th>Job</th></tr></thead>'
                     '<tbody><tr><td>1</td><td>Soak</td></tr></tbody></table>',
             'notes': 'x'},
        ]
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck_with(slides), style=style) as html, \
                        helpers.opened(html) as deck:
                    self.assertEqual(deck.errors, [])
                    show(deck, 'month')
                    info = deck.page.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const cus = s.querySelector('.cus');
                      const ol = s.querySelector('.cus ol');
                      const lis = [...ol.querySelectorAll('li')];
                      const cr = cus.getBoundingClientRect();
                      const cs = getComputedStyle(ol);
                      return {box: {t: cr.top, b: cr.bottom, l: cr.left, r: cr.right},
                        ls: cs.listStyleType, pl: parseFloat(cs.paddingInlineStart),
                        items: lis.map(li => { const r = li.getBoundingClientRect();
                          return {t: r.top, b: r.bottom, l: r.left, r: r.right}; }),
                        fs: parseFloat(getComputedStyle(ol).fontSize)};
                    }""")
                    self.assertEqual(info['ls'], 'decimal')
                    self.assertGreater(info['pl'], 20)
                    self.assertEqual(len(info['items']), 4)
                    self.assertGreater(info['items'][0]['t'], info['box']['t'] + 20)
                    self.assertLess(info['items'][-1]['b'], info['box']['b'] - 20)
                    for item in info['items']:
                        self.assertGreaterEqual(item['l'], info['box']['l'] + 20)
                        self.assertLessEqual(item['r'], info['box']['r'] + 1)
                    show(deck, 'blocks')
                    blocks = deck.page.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const p = s.querySelector('.cus p'), h2 = s.querySelector('.cus h2');
                      const h3 = s.querySelector('.cus h3'), ul = s.querySelector('.cus ul');
                      const tbl = s.querySelector('.cus table'), th = s.querySelector('.cus th');
                      const td = s.querySelector('.cus td');
                      return {ul: getComputedStyle(ul).listStyleType,
                        p: parseFloat(getComputedStyle(p).fontSize),
                        h2: parseFloat(getComputedStyle(h2).fontSize),
                        h3: parseFloat(getComputedStyle(h3).fontSize),
                        border: getComputedStyle(tbl).borderCollapse,
                        thw: parseInt(getComputedStyle(th).fontWeight, 10),
                        pad: parseFloat(getComputedStyle(td).paddingLeft)};
                    }""")
                    self.assertEqual(blocks['ul'], 'disc')
                    self.assertGreater(blocks['h2'], blocks['p'])
                    self.assertGreater(blocks['h3'], blocks['p'])
                    self.assertLess(blocks['h3'], blocks['h2'])
                    self.assertEqual(blocks['border'], 'collapse')
                    self.assertGreaterEqual(blocks['thw'], 600)
                    self.assertGreater(blocks['pad'], 5)

    def test_author_custom_css_wins(self):
        slides = [{'id': 'month', 'type': 'custom', 'title': 'Owner style',
                   'html': '<p>Styled line.</p><ol><li>One</li><li>Two</li></ol>',
                   'notes': 'x'}]
        css = '.t-custom .cus ol { list-style-type: upper-alpha; padding-inline-start: 90px; }\n' \
              '.t-custom .cus p { font-size: 30px; color: rgb(1, 2, 3); }'
        with helpers.built(deck_with(slides), style='bureau',
                           files={'custom.css': css}) as html, \
                helpers.opened(html) as deck:
            self.assertEqual(deck.errors, [])
            show(deck, 'month')
            got = deck.page.evaluate("""() => {
              const s = document.querySelector('.slide.on'), ol = s.querySelector('ol');
              const p = s.querySelector('p');
              return {ls: getComputedStyle(ol).listStyleType,
                pl: parseFloat(getComputedStyle(ol).paddingInlineStart),
                pfs: parseFloat(getComputedStyle(p).fontSize),
                pc: getComputedStyle(p).color};
            }""")
            self.assertEqual(got['ls'], 'upper-alpha')
            self.assertEqual(got['pl'], 90)
            self.assertEqual(got['pfs'], 30)
            self.assertEqual(got['pc'], 'rgb(1, 2, 3)')


class ArabicNumberTests(unittest.TestCase):
    def test_large_arabic_numbers_with_and_without_unit_all_styles(self):
        facts = {
            'n7': {'value': 1234567, 'show': '١٬٢٣٤٬٥٦٧',
                   'source': 'Fixture', 'status': 'checked'},
            'n8': {'value': 12904375, 'show': '١٢٬٩٠٤٬٣٧٥',
                   'source': 'Fixture', 'status': 'checked'},
            'n9': {'value': 128904375, 'show': '١٢٨٬٩٠٤٬٣٧٥',
                   'source': 'Fixture', 'status': 'checked'},
        }
        slides = []
        for key in ('n7', 'n8', 'n9'):
            slides.append({'id': key + 'u', 'type': 'number', 'title': 'الرقم',
                           'number': '{{%s}}' % key, 'unit': 'شخصا',
                           'text': 'في المنطقة', 'notes': 'x'})
            slides.append({'id': key, 'type': 'number', 'title': 'الرقم',
                           'number': '{{%s}}' % key, 'text': 'في المنطقة',
                           'notes': 'x'})
        deck = deck_with(slides, lang='ar', dir='rtl', locale='ar-EG')
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck, facts=facts, style=style) as html, \
                        helpers.opened(html) as open_deck:
                    self.assertEqual(open_deck.errors, [])
                    for sid in ('n7u', 'n8u', 'n9u', 'n7', 'n8', 'n9'):
                        show(open_deck, sid)
                        info = open_deck.page.evaluate("""() => {
                          const s = document.querySelector('.slide.on');
                          const one = s.querySelector('.one'), big = s.querySelector('.big');
                          const b = big.querySelector('b'), unit = big.querySelector('span');
                          const say = s.querySelector('.say');
                          const r = el => { const q = el.getBoundingClientRect();
                            return {l: q.left, r: q.right, t: q.top, b: q.bottom}; };
                          return {long: one.classList.contains('long'),
                            over: !!s.querySelector('[data-over="1"]'),
                            b: r(b), unit: r(unit), big: r(big), say: r(say),
                            unitText: unit.textContent.trim(),
                            bigOverflow: big.scrollWidth - big.clientWidth,
                            sayOverflow: say.scrollWidth - say.clientWidth};
                        }""")
                        self.assertTrue(info['long'], sid)
                        self.assertFalse(info['over'], sid)
                        self.assertLessEqual(info['bigOverflow'], 2, sid)
                        self.assertGreaterEqual(info['b']['l'], info['big']['l'] - 2, sid)
                        self.assertLessEqual(info['b']['r'], info['big']['r'] + 2, sid)
                        self.assertLessEqual(info['sayOverflow'], 2, sid)
                        if sid.endswith('u'):
                            self.assertEqual(info['unitText'], 'شخصا', sid)
                            self.assertGreaterEqual(info['unit']['t'],
                                                    info['b']['b'] - 2, sid)
                            self.assertGreaterEqual(info['unit']['l'],
                                                    info['big']['l'] - 2, sid)
                            self.assertLessEqual(info['unit']['r'],
                                                 info['big']['r'] + 2, sid)
                            u, s = info['unit'], info['say']
                            hit = min(u['r'], s['r']) > max(u['l'], s['l']) + 2 and \
                                min(u['b'], s['b']) > max(u['t'], s['t']) + 2
                            self.assertFalse(hit, sid)
                        else:
                            self.assertEqual(info['unitText'], '', sid)


class AxisUnitTests(unittest.TestCase):
    def test_xunit_once_at_axis_all_styles(self):
        slides = [
            {'id': 'line', 'type': 'chart', 'title': 'Months', 'unit': 'kg',
             'xunit': 'month',
             'series': [{'name': 'A', 'points': [[1, 10], [2, 20], [3, 30]]},
                        {'name': 'B', 'points': [[1, 12], [2, 18], [3, 28]]}],
             'notes': 'x'},
            {'id': 'ex', 'type': 'explore', 'title': 'Share', 'caption': 'Over time',
             'x': {'label': 'Busy', 'min': 10, 'max': 50, 'start': 20, 'end': 40,
                   'step': 10, 'unit': '%'},
             'series': [{'name': 'Load', 'expr': '2*x'}],
             'say': 'At {x}, load is {a}.', 'notes': 'x'},
        ]
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck_with(slides), style=style) as html, \
                        helpers.opened(html) as deck:
                    self.assertEqual(deck.errors, [])
                    show(deck, 'line')
                    info = deck.page.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const svg = s.querySelector('.cht');
                      const texts = [...svg.querySelectorAll('text')].map(t => {
                        const r = t.getBoundingClientRect(), sr = svg.getBoundingClientRect();
                        return {t: t.textContent.trim(),
                          size: parseFloat(getComputedStyle(t).fontSize),
                          inside: r.left >= sr.left - 1 && r.right <= sr.right + 1 &&
                            r.top >= sr.top - 1 && r.bottom <= sr.bottom + 1};
                      });
                      return {texts, table: s.querySelector('.chart-data').textContent};
                    }""")
                    units = [t for t in info['texts'] if t['t'] == 'month']
                    self.assertEqual(len(units), 1, info['texts'])
                    self.assertGreaterEqual(units[0]['size'], 26)
                    self.assertTrue(units[0]['inside'])
                    ticks = [t for t in info['texts'] if t['t'] in ('1', '2', '3')]
                    self.assertGreaterEqual(len(ticks), 3, info['texts'])
                    self.assertFalse(any('month' in t['t'] for t in ticks), info['texts'])
                    self.assertIn('1 month', info['table'])
                    show(deck, 'ex')
                    ex = deck.page.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const svg = s.querySelector('.cht');
                      return {texts: [...svg.querySelectorAll('text')].map(t => t.textContent.trim()),
                        knob: s.querySelector('.knb').getAttribute('aria-valuetext')};
                    }""")
                    self.assertEqual(sum('%' in t for t in ex['texts']), 1, ex['texts'])
                    self.assertTrue(ex['knob'] and '%' in ex['knob'])

    def test_xunit_once_for_arabic_line_chart(self):
        slides = [{'id': 'line', 'type': 'chart', 'title': 'أسابيع', 'xunit': 'أسبوع',
                   'series': [{'name': 'فريق', 'points': [[1, 10], [2, 20], [3, 30]]}],
                   'notes': 'x'}]
        deck = deck_with(slides, lang='ar', dir='rtl', locale='ar-EG')
        with helpers.built(deck, style='bureau') as html, helpers.opened(html) as open_deck:
            self.assertEqual(open_deck.errors, [])
            show(open_deck, 'line')
            texts = open_deck.page.evaluate(
                "[...document.querySelectorAll('.slide.on .cht text')]"
                ".map(t => t.textContent.trim())")
            self.assertEqual(sum('أسبوع' in t for t in texts), 1, texts)


class GroupingTests(unittest.TestCase):
    def make_deck(self, lang='en', locale='en-US'):
        facts = {
            'saving': {'value': 182000, 'source': 'Fixture', 'status': 'checked'},
            'year': {'value': 2026, 'source': 'Fixture', 'status': 'checked'},
            'code': {'value': '0012345', 'source': 'Fixture', 'status': 'checked'},
            'phone': {'value': '+1 555 0100', 'source': 'Fixture', 'status': 'checked'},
            'shown': {'value': 182000, 'show': '182000',
                      'source': 'Fixture', 'status': 'checked'},
            'small': {'value': 9999, 'source': 'Fixture', 'status': 'checked'},
            'dec': {'value': 12345.5, 'source': 'Fixture', 'status': 'checked'},
        }
        slides = [
            {'id': 'fact', 'type': 'number', 'title': 'Saving',
             'number': '{{saving}}', 'unit': 'euros', 'notes': 'x'},
            {'id': 'text', 'type': 'statement', 'text': 'Saving {{saving}} euros.',
             'notes': 'x'},
            {'id': 'year', 'type': 'number', 'title': 'Year', 'number': '{{year}}',
             'notes': 'x'},
            {'id': 'code', 'type': 'number', 'title': 'Code', 'number': '{{code}}',
             'notes': 'x'},
            {'id': 'phone', 'type': 'statement', 'text': 'Call {{phone}}.',
             'notes': 'x'},
            {'id': 'shown', 'type': 'number', 'title': 'Shown', 'number': '{{shown}}',
             'notes': 'x'},
            {'id': 'small', 'type': 'number', 'title': 'Small', 'number': '{{small}}',
             'notes': 'x'},
            {'id': 'dec', 'type': 'number', 'title': 'Decimal', 'number': '{{dec}}',
             'notes': 'x'},
            {'id': 'direct', 'type': 'number', 'title': 'Direct', 'number': 182000,
             'notes': 'x'},
            {'id': 'cmp', 'type': 'compare', 'title': 'Compare',
             'a': {'head': 'A', 'value': 12345, 'unit': 'kg'},
             'b': {'head': 'B', 'value': '2026', 'unit': 'kg'}, 'notes': 'x'},
            {'id': 'tbl', 'type': 'table', 'title': 'Table',
             'columns': ['Value', 'Code', 'Year'],
             'rows': [[182000, '00123', 2026]], 'notes': 'x'},
            {'id': 'snippet', 'type': 'code', 'title': 'Snippet',
             'code': 'const n = {{saving}};\nconst code = 0012345;', 'notes': 'x'},
            {'id': 'html', 'type': 'custom', 'title': 'Html',
             'html': '<p>Code 12345678, phone 5550100, '
                     '<a href="tel:5550100">call 5550100</a>.</p>', 'notes': 'x'},
            {'id': 'formula', 'type': 'explore', 'title': 'Formula', 'caption': 'Value',
             'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 0, 'end': 0, 'step': 1},
             'series': [{'name': 'Half', 'expr': '{{saving}}/1000 + x'}],
             'say': 'At {x}, value {a}.', 'notes': 'x'},
        ]
        return deck_with(slides, lang=lang, locale=locale), facts

    def test_plain_numbers_grouped_in_english(self):
        deck, facts = self.make_deck()
        with helpers.built(deck, facts=facts, style='bureau') as html, \
                helpers.opened(html) as d:
            self.assertEqual(d.errors, [])
            texts = {}
            for sid in ('fact', 'text', 'year', 'code', 'phone', 'shown', 'small', 'dec',
                        'direct', 'cmp', 'tbl', 'snippet', 'html'):
                show(d, sid)
                texts[sid] = d.page.evaluate(
                    "document.querySelector('.slide.on').innerText")
            self.assertIn('182,000', texts['fact'])
            self.assertIn('Saving 182,000 euros', texts['text'])
            self.assertIn('2026', texts['year'])
            self.assertNotIn('2,026', texts['year'])
            self.assertIn('0012345', texts['code'])
            self.assertIn('+1 555 0100', texts['phone'])
            self.assertIn('182000', texts['shown'])
            self.assertNotIn('182,000', texts['shown'])
            self.assertIn('9999', texts['small'])
            self.assertNotIn('9,999', texts['small'])
            self.assertIn('12,345.5', texts['dec'])
            self.assertIn('182,000', texts['direct'])
            self.assertIn('12,345', texts['cmp'])
            self.assertIn('2026', texts['cmp'])
            self.assertIn('182,000', texts['tbl'])
            self.assertIn('00123', texts['tbl'])
            self.assertIn('2026', texts['tbl'])
            self.assertIn('const n = 182000;', texts['snippet'])
            self.assertNotIn('182,000', texts['snippet'])
            self.assertIn('0012345', texts['snippet'])
            self.assertIn('12345678', texts['html'])
            self.assertIn('5550100', texts['html'])
            self.assertNotIn('12,345,678', texts['html'])
            href = d.page.evaluate(
                "document.querySelector('.slide.on .cus a').getAttribute('href')")
            self.assertEqual(href, 'tel:5550100')
            show(d, 'formula')
            read = d.page.evaluate("document.querySelector('.slide.on .read').innerText")
            self.assertIn('value 182.', read)
            self.assertNotIn('182,000', read)

    def test_grouped_six_digit_with_unit_fits_all_styles(self):
        facts = {'saving': {'value': 182000, 'source': 'Fixture',
                            'status': 'checked'}}
        slides = [{'id': 'saving', 'type': 'number', 'title': 'What the market keeps',
                   'number': '{{saving}}', 'unit': 'euros a year',
                   'text': 'in electricity and cooler bills across the lane',
                   'source': 'Fixture', 'notes': 'x'}]
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck_with(slides), facts=facts, style=style) as html, \
                        helpers.opened(html) as d:
                    self.assertEqual(d.errors, [])
                    show(d, 'saving')
                    info = d.page.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const one = s.querySelector('.one'), big = s.querySelector('.big');
                      const b = big.querySelector('b'), unit = big.querySelector('span');
                      const say = s.querySelector('.say');
                      const r = el => { const q = el.getBoundingClientRect();
                        return {l: q.left, r: q.right, t: q.top, b: q.bottom}; };
                      return {over: !!s.querySelector('[data-over="1"]'),
                        b: r(b), unit: r(unit), big: r(big), say: r(say),
                        slide: r(s), text: b.textContent,
                        overBox: [b, unit, say].some(el =>
                          el.scrollWidth > el.clientWidth + 2 &&
                          getComputedStyle(el).overflow !== 'visible')};
                    }""")
                    self.assertIn('182,000', info['text'])
                    self.assertFalse(info['over'], style)
                    self.assertFalse(info['overBox'], style)
                    for part in ('b', 'unit', 'say'):
                        self.assertGreaterEqual(info[part]['l'],
                                                info['slide']['l'] - 1, f'{style} {part}')
                        self.assertLessEqual(info[part]['r'],
                                             info['slide']['r'] + 1, f'{style} {part}')
                        self.assertGreaterEqual(info[part]['t'],
                                                info['slide']['t'] - 1, f'{style} {part}')
                        self.assertLessEqual(info[part]['b'],
                                             info['slide']['b'] + 1, f'{style} {part}')

    def test_plain_numbers_grouped_in_other_locales(self):
        deck, facts = self.make_deck(lang='ar', locale='ar-EG')
        with helpers.built(deck, facts=facts, style='bureau') as html, \
                helpers.opened(html) as d:
            show(d, 'fact')
            want = d.page.evaluate("KIT.formatNumber(182000, {decimals: 0})")
            got = d.page.evaluate("document.querySelector('.slide.on .big b').textContent")
            self.assertEqual(got, want)
            show(d, 'shown')
            got_shown = d.page.evaluate(
                "document.querySelector('.slide.on .big b').textContent")
            self.assertEqual(got_shown, '182000')
        deck_de, facts_de = self.make_deck(lang='de', locale='de-DE')
        with helpers.built(deck_de, facts=facts_de, style='bureau') as html, \
                helpers.opened(html) as d:
            show(d, 'fact')
            got_de = d.page.evaluate(
                "document.querySelector('.slide.on .big b').textContent")
            self.assertEqual(got_de, '182.000')


class FivePointsTests(unittest.TestCase):
    def rows_of(self, deck):
        return deck.page.evaluate("""() => {
          const s = document.querySelector('.slide.on');
          const list = s.querySelector('.pts');
          const lr = list.getBoundingClientRect(), sr = s.getBoundingClientRect();
          const items = [...list.querySelectorAll('li')].map(li => {
            const r = li.getBoundingClientRect();
            return {l: r.left, r: r.right, t: r.top, b: r.bottom};
          });
          const rows = [];
          items.forEach(it => {
            const row = rows.find(row => Math.abs(row.t - it.t) < 16);
            if (row) { row.items.push(it); row.r = Math.max(row.r, it.r);
              row.l = Math.min(row.l, it.l); row.b = Math.max(row.b, it.b); }
            else rows.push({t: it.t, l: it.l, r: it.r, b: it.b, items: [it]});
          });
          rows.sort((a, b) => a.t - b.t);
          return {list: {l: lr.left, r: lr.right, t: lr.top, b: lr.bottom},
            slide: {l: sr.left, r: sr.right, t: sr.top, b: sr.bottom},
            rows: rows.map(row => ({n: row.items.length, w: row.r - row.l,
              l: row.l, r: row.r, t: row.t, b: row.b})),
            over: !!s.querySelector('[data-over="1"]'),
            scale: sr.width / 1920};
        }""")

    def check(self, lang, text):
        items = [{'head': f'{text} {i}', 'text': f'{text} short line {i}.'}
                 for i in range(1, 6)]
        slides = [{'id': 'five', 'type': 'points', 'title': text, 'items': items,
                   'notes': 'x'}]
        extra = {} if lang == 'en' else {'lang': lang, 'dir': 'rtl', 'locale': 'ar-EG'}
        for style in STYLES:
            with self.subTest(style=style, lang=lang):
                with helpers.built(deck_with(slides, **extra), style=style) as html, \
                        helpers.opened(html) as deck:
                    self.assertEqual(deck.errors, [])
                    show(deck, 'five')
                    for width, height in VIEWPORTS:
                        resize(deck, width, height)
                        info = self.rows_of(deck)
                        self.assertFalse(info['over'], f'{style} {width}')
                        self.assertEqual(sum(r['n'] for r in info['rows']), 5,
                                         f'{style} {width}')
                        total = info['list']['r'] - info['list']['l']
                        for row in info['rows']:
                            self.assertGreaterEqual(row['l'],
                                                    info['list']['l'] - 2, f'{style} {width}')
                            self.assertLessEqual(row['r'],
                                                 info['list']['r'] + 2, f'{style} {width}')
                            self.assertGreater(row['w'], 100 * info['scale'],
                                               f'{style} {width}: {row}')
                        if style in ('bureau', 'editorial', 'workshop'):
                            order = [2, 2, 1] if style == 'editorial' else [3, 2]
                            self.assertEqual([r['n'] for r in info['rows']], order,
                                             f'{style} {width}')
                            self.assertGreater(info['rows'][-1]['w'], total * .9,
                                               f'{style} {width}')
                        elif style == 'control-room':
                            self.assertEqual([r['n'] for r in info['rows']], [3, 2],
                                             f'{style} {width}')
                            gap_l = info['rows'][1]['l'] - info['list']['l']
                            gap_r = info['list']['r'] - info['rows'][1]['r']
                            self.assertAlmostEqual(gap_l, gap_r, delta=3,
                                                   msg=f'{style} {width}')
                        elif style == 'night-line':
                            self.assertEqual(len(info['rows']), 1, f'{style} {width}')
                        else:
                            self.assertEqual([r['n'] for r in info['rows']],
                                             [1, 1, 1, 1, 1], f'{style} {width}')
                            self.assertLess(abs(info['rows'][0]['l'] -
                                                info['list']['l']), 2, f'{style} {width}')
                            self.assertLess(abs(info['rows'][-1]['b'] -
                                                info['list']['b']), 4, f'{style} {width}')

    def test_night_line_rope_never_crosses_points_without_icons(self):
        items = [{'head': f'Point {i}', 'text': 'One short line of text.'} for i in range(1, 7)]
        slides = [{'id': f'n{n}', 'type': 'points', 'title': 'Points', 'items': items[:n]}
                  for n in range(2, 7)]
        with helpers.built(deck_with(slides), style='night-line') as html, \
                helpers.opened(html) as deck:
            for n in range(2, 7):
                show(deck, f'n{n}')
                gap = deck.page.evaluate("""() => {
                  const list = document.querySelector('.slide.on .pts');
                  const rope = parseFloat(getComputedStyle(list, '::before').top) + 5;
                  const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
                  const top = Math.min(...[...list.querySelectorAll('h3')].map(h =>
                    h.getBoundingClientRect().top));
                  return (top - list.getBoundingClientRect().top) / k - rope;
                }""")
                self.assertGreater(gap, 24, n)

    def test_five_points_in_english_all_styles(self):
        self.check('en', 'Point')

    def test_five_points_in_arabic_all_styles(self):
        self.check('ar', 'نقطة')


class PercentSpanTests(unittest.TestCase):
    def test_arabic_percent_span_gap_all_styles_and_sizes(self):
        facts = {'pct': {'value': 78, 'show': '٧٨٪',
                         'source': 'Fixture', 'status': 'checked'}}
        slides = [
            {'id': 'num', 'type': 'number', 'title': 'النسبة',
             'number': '{{pct}}', 'notes': 'x'},
            {'id': 'numu', 'type': 'number', 'title': 'النسبة',
             'number': '{{pct}}', 'unit': 'من الطلاب', 'notes': 'x'},
            {'id': 'say', 'type': 'statement', 'text': 'نمت المبيعات ٧٨٪ هذا العام.',
             'notes': 'x'},
            {'id': 'tbl', 'type': 'table', 'title': 'جدول',
             'columns': ['A', 'B'], 'rows': [['x', '٧٨٪']], 'notes': 'x'},
        ]
        deck = deck_with(slides, lang='ar', dir='rtl', locale='ar-EG')
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck, facts=facts, style=style) as html, \
                        helpers.opened(html) as d:
                    self.assertEqual(d.errors, [])
                    for width, height in VIEWPORTS:
                        resize(d, width, height)
                        for sid in ('num', 'numu'):
                            show(d, sid)
                            info = d.page.evaluate("""() => {
                              const b = document.querySelector('.slide.on .big b');
                              const span = b.querySelector('.ar-pct');
                              const prev = span && span.previousSibling;
                              const range = document.createRange();
                              if (prev) range.selectNodeContents(prev);
                              const pr = prev ? range.getBoundingClientRect() : null;
                              const tr = document.createRange();
                              if (span) tr.selectNodeContents(span);
                              const r = span ? tr.getBoundingClientRect() : null;
                              const gap = r && pr ? Math.max(pr.left - r.right,
                                r.left - pr.right) : -1;
                              return {html: b.innerHTML, text: b.textContent,
                                inner: b.innerText, gap,
                                margin: span && getComputedStyle(span).marginInlineStart,
                                size: span && parseFloat(getComputedStyle(span).fontSize),
                                bsize: parseFloat(getComputedStyle(b).fontSize)};
                            }""")
                            self.assertIn('<i class="ar-pct">', info['html'], sid)
                            self.assertEqual(info['text'], '٧٨٪', sid)
                            self.assertEqual(info['inner'], '٧٨٪', sid)
                            self.assertGreater(info['gap'], 1.5, f'{sid} {width}')
                            self.assertNotEqual(info['margin'], '0px', sid)
                            self.assertAlmostEqual(info['size'], info['bsize'],
                                                   delta=info['bsize'] * .06, msg=sid)
                        show(d, 'say')
                        say = d.page.evaluate("""() => {
                          const el = document.querySelector('.slide.on .say');
                          return {text: el.textContent.replace(/\\s+/g, ''),
                            spans: el.querySelectorAll('.ar-pct').length};
                        }""")
                        self.assertEqual(say['text'], 'نمتالمبيعات٧٨٪هذاالعام.', width)
                        if style != 'stage':
                            self.assertEqual(say['spans'], 1, f'{style} {width}')
                        show(d, 'tbl')
                        tbl = d.page.evaluate("""() => {
                          const cell = document.querySelector('.slide.on tbody td .nv');
                          const el = document.querySelector('.slide.on .tail');
                          return {text: cell.textContent,
                            spans: cell.querySelectorAll('.ar-pct').length,
                            tail: el.textContent};
                        }""")
                        self.assertEqual(tbl['text'], '٧٨٪')
                        self.assertEqual(tbl['spans'], 1)
                        self.assertEqual(tbl['tail'], '٪')


class EditAndSpeechTests(unittest.TestCase):
    def test_edit_label_follows_direction(self):
        ar = deck_with([], lang='ar', dir='rtl', locale='ar-EG')
        ar['sections'][0]['slides'][0]['right'] = '١٠ دقائق'
        with helpers.built(ar, style='bureau') as html, helpers.opened(html) as d:
            d.page.keyboard.press('e')
            d.page.wait_for_timeout(120)
            labels = d.page.evaluate(
                "[...document.querySelectorAll('.edit-label')].map(e => e.textContent)")
            self.assertIn('أعلى اليسار', labels)
            self.assertNotIn('أعلى اليمين', labels)
        for lang, locale, style in (('en', 'en-US', 'bureau'),
                                    ('de', 'de-DE', 'control-room')):
            deck = deck_with([], lang=lang, locale=locale, style=style)
            deck['sections'][0]['slides'][0]['right'] = 'Two minutes'
            with helpers.built(deck, style=style) as html, helpers.opened(html) as d:
                d.page.keyboard.press('e')
                d.page.wait_for_timeout(120)
                labels = d.page.evaluate(
                    "[...document.querySelectorAll('.edit-label')].map(e => e.textContent)")
                self.assertNotIn('Top left', labels)
                self.assertIn('Top right' if lang == 'en' else 'Oben rechts', labels)

    def test_spoken_text_uses_language_comma(self):
        slides = [
            {'id': 'ex', 'type': 'explore', 'title': 'منزلق', 'caption': 'قيمة',
             'x': {'label': 'عدد', 'min': 0, 'max': 10, 'start': 2, 'end': 8, 'step': 1},
             'series': [{'name': 'الوقت', 'expr': '2*x'}],
             'say': 'عند {x} القيمة {a}.', 'notes': 'x'},
        ]
        deck = deck_with(slides, lang='ar', dir='rtl', locale='ar-EG')
        with helpers.built(deck, style='bureau') as html, helpers.opened(html) as d:
            self.assertEqual(d.errors, [])
            show(d, 'ex')
            live = d.page.evaluate(
                "({live: document.querySelector('body > .sr').textContent,"
                " title: document.title,"
                " vt: document.querySelector('.slide.on .knb').getAttribute('aria-valuetext')})")
            self.assertIn('الشريحة ٢ من ٢، ', live['live'])
            self.assertNotIn(', ', live['live'])
            self.assertIn('، ', live['title'])
            self.assertTrue(live['vt'])
            self.assertIn('، ', live['vt'])
            self.assertNotIn(', ', live['vt'])
        en = deck_with(slides[:1], style='bureau')
        with helpers.built(en, style='bureau') as html, helpers.opened(html) as d:
            show(d, 'ex')
            live = d.page.evaluate(
                "({live: document.querySelector('body > .sr').textContent,"
                " title: document.title,"
                " vt: document.querySelector('.slide.on .knb').getAttribute('aria-valuetext')})")
            self.assertIn('Slide 2 of 2, ', live['live'])
            self.assertIn('Slide 2 of 2, ', live['title'])
            self.assertIn(', ', live['vt'])


class SentenceSpacesTests(unittest.TestCase):
    """A hyphenated or bold word keeps the spaces around it in every bar of text."""

    def test_spaces_stay_in_every_style(self):
        text = 'Shows a side-by-side view and **one** result only.'
        slides = [
            {'id': 'pair', 'type': 'compare', 'title': 'Two', 'a': {'head': 'A', 'value': 1}, 'b': {'head': 'B', 'value': 2}, 'verdict': text},
            {'id': 'num', 'type': 'number', 'title': 'One', 'number': 7, 'text': text},
            {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'data': [{'label': 'A', 'value': 1}, {'label': 'B', 'value': 2}], 'say': text},
            {'id': 'ask', 'type': 'quiz', 'question': 'Which?', 'options': ['One', 'Two'], 'answer': 0, 'why': text, 'seconds': 0},
        ]
        gaps = """() => { const box = document.querySelector('.slide.on').querySelector('.verdict, .ans, .say'), out = [];
          const all = [], walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
          for (let n = walk.nextNode(); n; n = walk.nextNode()) for (const m of n.data.matchAll(/\\S+/g)) {
            const r = document.createRange(); r.setStart(n, m.index); r.setEnd(n, m.index + m[0].length);
            const b = r.getClientRects()[0]; all.push([m[0], b.left, b.right, b.top, b.height]); }
          for (let i = 1; i < all.length; i++) if (Math.abs(all[i][3] - all[i - 1][3]) < all[i][4] * .6)
            out.push([all[i - 1][0] + ' ' + all[i][0], (all[i][1] - all[i - 1][2]) / all[i][4]]);
          return out; }"""
        for style in STYLES:
            with self.subTest(style=style), helpers.built(deck_with(slides), style=style) as html:
                with helpers.opened(html) as deck:
                    for sid in ('pair', 'num', 'bars', 'ask'):
                        show(deck, sid)
                        found = deck.page.evaluate(gaps)
                        self.assertGreater(len(found), 2, sid)
                        self.assertGreater(min(found, key=lambda item: item[1])[1], .08, f'{sid}: {found}')


if __name__ == '__main__':
    unittest.main()
