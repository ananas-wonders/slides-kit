import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True  # tests/run.py runs each test method in its own process

KIT = helpers.KIT
DECKS = KIT / 'tests' / 'decks'
ALL_TYPES = {'cover', 'statement', 'points', 'number', 'compare', 'chart', 'explore',
             'quiz', 'vote', 'steps', 'picture', 'custom', 'thanks', 'section'}
BOX = """(s) => { const e = document.querySelector(s); if (!e) return null;
  const r = e.getBoundingClientRect();
  return {l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height}; }"""


def read_fixture(name):
    folder = DECKS / name
    deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
    facts_path = folder / 'facts.json'
    facts = json.loads(facts_path.read_text(encoding='utf-8')) if facts_path.exists() else {}
    files = {p.name: p.read_text(encoding='utf-8') for p in folder.iterdir()
             if p.is_file() and p.name not in ('deck.json', 'facts.json')}
    return deck, facts, files


def single(name, slide_id, style=None):
    deck, facts, files = read_fixture(name)
    slide = next(s for sec in deck['sections'] for s in sec['slides'] if s.get('id') == slide_id)
    one = {k: v for k, v in deck.items() if k not in ('sections', 'backup', 'qa')}
    if style:
        one['style'] = style
    one['sections'] = [{'title': 'One', 'slides': [slide]}]
    return helpers.built(one, facts=facts, files=files)


def box(deck, selector):
    return deck.page.evaluate(BOX, selector)


def overlap(a, b):
    w = min(a['r'], b['r']) - max(a['l'], b['l'])
    h = min(a['b'], b['b']) - max(a['t'], b['t'])
    return max(0.0, w) * max(0.0, h)


def show_full(deck):
    deck.page.evaluate('KIT.show(0, {full: true})')
    deck.page.wait_for_timeout(120)


def show_id(deck, slide_id):
    idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    if idx < 0:
        raise AssertionError(f'no slide with id {slide_id!r}')
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    deck.page.wait_for_timeout(150)


def chart_texts(deck):
    return deck.page.evaluate(
        "[...document.querySelectorAll('.cht text')].map(e => {"
        "const r = e.getBoundingClientRect();"
        "return {text: e.textContent.trim(), l: r.left, r: r.right,"
        " top: r.top, bottom: r.bottom}; })")


def line_colours(style):
    with single('charts', 'four-lines', style) as html, helpers.opened(html) as deck:
        show_full(deck)
        return deck.page.evaluate(
            'new Set([...document.querySelectorAll(".cht path.dr")]'
            '.map(e => getComputedStyle(e).stroke)).size')


class ChartFixtureTests(unittest.TestCase):
    def test_bar_decimals_are_used(self):
        with single('charts', 'decimals-bars') as html, helpers.opened(html) as deck:
            show_full(deck)
            labels = [x['text'] for x in chart_texts(deck)]
            self.assertEqual(deck.errors, [])
            self.assertIn('1.25 mg', labels)

    def test_years_on_axis_have_no_thousands_separator(self):
        with single('charts', 'years') as html, helpers.opened(html) as deck:
            show_full(deck)
            labels = [x['text'] for x in chart_texts(deck)]
            self.assertIn('2019', labels)
            self.assertNotIn('2,019', labels)

    def test_line_decimals_are_used(self):
        with single('charts', 'decimals-line') as html, helpers.opened(html) as deck:
            show_full(deck)
            labels = [x['text'] for x in chart_texts(deck)]
            self.assertTrue(any(re.fullmatch(r'-?\d+\.\d{2}', t) for t in labels), labels)

    def test_one_point_line_has_no_nan(self):
        with single('charts', 'one-point') as html, helpers.opened(html) as deck:
            show_full(deck)
            self.assertEqual(deck.errors, [])
            finite = deck.page.evaluate(
                "[...document.querySelectorAll('.cht path.dr')]"
                ".every(p => !/NaN|Infinity/.test(p.getAttribute('d') || ''))")
            self.assertTrue(finite)

    def test_zero_line_has_no_nan(self):
        with single('charts', 'zeros') as html, helpers.opened(html) as deck:
            show_full(deck)
            self.assertEqual(deck.errors, [])

    def test_negative_line_has_no_nan(self):
        with single('charts', 'negatives') as html, helpers.opened(html) as deck:
            show_full(deck)
            self.assertEqual(deck.errors, [])
            finite = deck.page.evaluate(
                "[...document.querySelectorAll('.cht path.dr')]"
                ".every(p => !/NaN|Infinity/.test(p.getAttribute('d') || ''))")
            self.assertTrue(finite)

    def test_zero_bar_has_no_height(self):
        with single('charts', 'zero-bar') as html, helpers.opened(html) as deck:
            show_full(deck)
            heights = deck.page.evaluate(
                "[...document.querySelectorAll('.cht rect')].map(e => Number(e.getAttribute('height')))")
            self.assertTrue(heights, 'no bars found')
            if len(heights) > 1:
                self.assertEqual(heights[1], 0, f'bar heights are {heights}')

    def test_long_label_stays_inside_slide(self):
        with single('charts', 'long-labels') as html, helpers.opened(html) as deck:
            show_full(deck)
            boxes = chart_texts(deck)
            bad = [x for x in boxes
                   if x['l'] < -1 or x['r'] > 1921 or x['top'] < -1 or x['bottom'] > 1081]
            self.assertEqual(bad, [], f'chart labels outside the slide: {bad}')

    def test_four_lines_are_distinct_in_bureau_control_room_night_line(self):
        for style in ('bureau', 'control-room', 'night-line'):
            self.assertEqual(line_colours(style), 4, f'{style} repeats a line colour')

    def test_four_lines_are_distinct_in_workshop(self):
        self.assertEqual(line_colours('workshop'), 4)

    def test_four_lines_are_distinct_in_editorial(self):
        self.assertEqual(line_colours('editorial'), 4)

    def test_four_lines_are_distinct_in_stage(self):
        self.assertEqual(line_colours('stage'), 4)


class EverythingFixtureTests(unittest.TestCase):
    def test_every_slide_type_opens_and_custom_part_works(self):
        with helpers.built(DECKS / 'everything') as html, helpers.opened(html) as deck:
            types = deck.page.evaluate('KIT.L.slice(0, KIT.MAIN).map(s => s.type)')
            self.assertEqual(deck.errors, [])
            self.assertTrue(ALL_TYPES <= set(types), f'missing types: {ALL_TYPES - set(types)}')
            self.assertGreater(deck.page.evaluate('KIT.L.length'), deck.page.evaluate('KIT.MAIN'))
            show_id(deck, 'custom')
            deck.page.click('.t-custom .cus button')
            deck.page.wait_for_timeout(50)
            self.assertIn('Pressed 1 times', deck.page.inner_text('.t-custom .cus'))
            self.assertEqual(deck.errors, [])

    def test_number_long_unit_stays_in_box(self):
        with single('everything', 'number', 'bureau') as html, helpers.opened(html) as deck:
            show_full(deck)
            big = box(deck, '.t-number .one .big')
            span = box(deck, '.t-number .one .big span')
            say = box(deck, '.t-number .one .say')
            self.assertTrue(big and span and say)
            self.assertGreaterEqual(span['l'], big['l'] - 1)
            self.assertLessEqual(span['r'], big['r'] + 1)
            self.assertLessEqual(overlap(big, say), 0.5)

    def test_explore_readout_matches_displayed_value(self):
        with single('everything', 'explore') as html, helpers.opened(html) as deck:
            show_full(deck)
            sv = float(deck.page.inner_text('.t-explore .sv').strip().replace(',', ''))
            text = deck.page.inner_text('.t-explore .read')
            num = r'(-?\d+(?:[.,]\d+)?)'
            m = re.search(f'At {num}: first is {num}, second is {num}', text)
            self.assertIsNotNone(m, text)
            x, a, b = (float(g.replace(',', '')) for g in m.groups())
            self.assertAlmostEqual(x, sv, delta=0.05)
            self.assertLessEqual(abs(a - 2 * x), 0.51, text)
            self.assertLessEqual(abs(b - x / 3), 0.1, text)

    def test_vote_percentages_add_up_and_tie_has_no_winner(self):
        with single('everything', 'vote') as html, helpers.opened(html) as deck:
            show_full(deck)
            pcts = deck.page.evaluate("[...document.querySelectorAll('.vo .bar b')]"
                                      ".map(e => e.textContent.trim())")
            wins = deck.page.evaluate("[...document.querySelectorAll('.vo')]"
                                      ".map(e => e.classList.contains('win'))")
            total = sum(int(p.rstrip('%')) for p in pcts)
            self.assertEqual(total, 100, f'percentages are {pcts}')
            self.assertFalse(any(wins), f'tie marked as winner: {wins}')


class ArabicFixtureTests(unittest.TestCase):
    def test_arabic_fixture_is_rtl_and_opens(self):
        with helpers.built(DECKS / 'arabic') as html, helpers.opened(html) as deck:
            self.assertEqual(deck.page.evaluate('document.documentElement.dir'), 'rtl')
            self.assertEqual(deck.page.evaluate('document.documentElement.lang'), 'ar')
            self.assertEqual(deck.errors, [])
            self.assertEqual(deck.state()['id'], 'cover')

    def test_rtl_number_ticket_does_not_overlap_text(self):
        with single('arabic', 'number', 'workshop') as html, helpers.opened(html) as deck:
            show_full(deck)
            big = box(deck, '.t-number .one .big')
            say = box(deck, '.t-number .one .say')
            self.assertTrue(big and say)
            self.assertLessEqual(overlap(big, say), 0.5, f'big={big} say={say}')

    def test_rtl_timeline_fill_starts_at_the_right(self):
        with helpers.built(DECKS / 'arabic', style='editorial') as html, helpers.opened(html) as deck:
            idx = deck.page.evaluate('KIT.L.findIndex(s => s.k === 1)')
            self.assertGreater(idx, 0)
            deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
            deck.page.wait_for_timeout(150)
            rail = box(deck, '#tl .rail')
            fill = box(deck, '#tl .rail .fill')
            self.assertGreater(fill['w'], 1)
            self.assertLessEqual(abs(fill['r'] - rail['r']), 3, f'rail={rail} fill={fill}')

    def test_rtl_section_title_does_not_hit_art(self):
        with helpers.built(DECKS / 'arabic', style='night-line') as html, helpers.opened(html) as deck:
            idx = deck.page.evaluate("KIT.L.findIndex(s => s.type === 'section')")
            self.assertGreater(idx, 0)
            deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
            deck.page.wait_for_timeout(150)
            rect = deck.page.evaluate(
                "(() => { const e = document.querySelector('.t-section h2');"
                "const q = document.createRange(); q.selectNodeContents(e);"
                "const r = q.getBoundingClientRect();"
                "return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })()")
            parts = deck.page.evaluate(
                "[...document.querySelectorAll('.t-section .art svg text, "
                ".t-section .art svg circle')].map(e => { const r = e.getBoundingClientRect();"
                "return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })")
            hits = [p for p in parts if min(rect['r'], p['r']) - max(rect['l'], p['l']) > 4
                    and min(rect['b'], p['b']) - max(rect['t'], p['t']) > 4]
            self.assertEqual(hits, [], f'title box {rect} hits art {hits}')

    def test_rtl_compare_keeps_text_off_the_edge(self):
        with single('arabic', 'compare', 'stage') as html, helpers.opened(html) as deck:
            gaps = deck.page.evaluate(
                "[...document.querySelectorAll('.t-compare .side')].flatMap(side => {"
                "const sr = side.getBoundingClientRect();"
                "return [...side.querySelectorAll('h3, .val b')].map(e => {"
                "const r = e.getBoundingClientRect();"
                "return {tag: e.tagName, cls: e.className, left: r.left - sr.left,"
                " right: sr.right - r.right}; }); })")
            self.assertTrue(gaps)
            bad = [g for g in gaps if g['left'] < 20 or g['right'] < 20]
            self.assertEqual(bad, [], f'text too close to the side edge: {bad}')

    def test_rtl_compare_widths_follow_arabic_values(self):
        with single('arabic', 'compare', 'stage') as html, helpers.opened(html) as deck:
            widths = deck.page.evaluate(
                "[...document.querySelectorAll('.t-compare .side')]"
                ".map(e => e.getBoundingClientRect().width)")
            self.assertEqual(len(widths), 2, widths)
            bigger, smaller = max(widths), min(widths)
            self.assertGreater(bigger, smaller * 2, f'widths are {widths}')

    def test_rtl_chart_labels_do_not_overlap_bars(self):
        with single('arabic', 'chart-bar', 'bureau') as html, helpers.opened(html) as deck:
            show_full(deck)
            hits = deck.page.evaluate(
                "(() => { const ts = [...document.querySelectorAll('.cht text')]"
                ".map(e => [e.textContent.trim(), e.getBoundingClientRect()]);"
                "const bs = [...document.querySelectorAll('.cht rect')]"
                ".map(e => e.getBoundingClientRect()); const out = [];"
                "for (const [t, a] of ts) for (const b of bs) {"
                "const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);"
                "const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);"
                "if (w > 2 && h > 2) out.push([t, Math.round(w), Math.round(h)]); }"
                "return out; })()")
            self.assertEqual(hits, [], f'chart text overlaps bars: {hits}')

    def test_rtl_explore_arrow_right_raises_value(self):
        with single('arabic', 'explore') as html, helpers.opened(html) as deck:
            show_full(deck)
            before = _number(deck.page.inner_text('.t-explore .sv'))
            deck.page.focus('.knb')
            deck.page.keyboard.press('ArrowRight')  # the slider follows its chart, left to right
            deck.page.wait_for_timeout(50)
            after = _number(deck.page.inner_text('.t-explore .sv'))
            self.assertGreater(after, before, f'slider went {before} -> {after}')

    def test_rehearse_rtl_back_key(self):
        code, findings = helpers.play(DECKS / 'arabic', 'bureau', timeout=300)
        problems = '\n'.join(f['problem'] for f in findings)
        self.assertNotIn('Going back does not return through every slide', problems)
        self.assertIsInstance(code, int)

    test_rehearse_rtl_back_key._slow = True


def _number(text):
    table = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
    digits = text.translate(table)
    m = re.search(r'-?\d+(?:\.\d+)?', digits.replace(',', '.'))
    if not m:
        raise AssertionError(f'no number in {text!r}')
    return float(m.group(0))


if __name__ == '__main__':
    unittest.main()
