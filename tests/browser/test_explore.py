"""Browser checks for the explore live part: snapping, exact values, formula
language, errors, non-finite gaps, keys, ARIA, touch and all six styles."""
import contextlib
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']
EXAMPLES = ['borrow-shop', 'one-line-or-three']


def explore_slide(**over):
    slide = {
        'id': 'explore', 'type': 'explore', 'title': 'A slider', 'caption': 'Value',
        'x': {'label': 'Members', 'min': 0, 'max': 5, 'start': 0, 'end': 2.325, 'step': 0.1},
        'series': [
            {'name': 'Double', 'expr': '2*x', 'hi': True},
            {'name': 'Third', 'expr': 'x/3'},
        ],
        'say': 'At {x}: first is {a}, second is {b}.',
        'source': 'Fixture data, not a real source',
    }
    slide.update(over)
    return slide


def deck_with(slides, **over):
    if isinstance(slides, dict):
        slides = [slides]
    deck = {
        'title': 'Explore test', 'event': 'Tests', 'names': ['Test Author'],
        'style': 'bureau',
        'sections': [{'title': 'One', 'slides': slides}],
    }
    deck.update(over)
    return deck


def full(deck, slide_id=None):
    if slide_id is None:
        idx = 0
    else:
        idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    deck.page.wait_for_timeout(120)


def read_text(deck, slide_id=None):
    return deck.page.inner_text('.slide.on .read').strip()


def sv_text(deck):
    return deck.page.inner_text('.slide.on .sv').strip()


def value_of(deck):
    return float(deck.page.get_attribute('.slide.on .knb', 'aria-valuenow'))


def slider_box(deck):
    return deck.page.evaluate("""() => {
      const trk = document.querySelector('.slide.on .trk').getBoundingClientRect();
      const knb = document.querySelector('.slide.on .knb').getBoundingClientRect();
      return {left: trk.left, right: trk.right, width: trk.width,
              top: trk.top, height: trk.height,
              knob: knb.left + knb.width / 2};
    }""")


def load_example(name):
    folder = KIT / 'examples' / name
    deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
    facts_path = folder / 'facts.json'
    facts = json.loads(facts_path.read_text(encoding='utf-8')) if facts_path.exists() else {}
    files = {p.name: p.read_text(encoding='utf-8') for p in folder.iterdir()
             if p.is_file() and p.name not in ('deck.json', 'facts.json')}
    return deck, facts, files


class ExploreSnapTests(unittest.TestCase):
    def test_snap_to_step_and_formula_readout(self):
        with helpers.built(deck_with(explore_slide())) as html, helpers.opened(html) as deck:
            full(deck)
            self.assertEqual(sv_text(deck), '2.3')
            self.assertEqual(read_text(deck), 'At 2.3: first is 4.6, second is 0.8.')
            self.assertEqual(value_of(deck), 2.3)
            text = deck.page.get_attribute('.slide.on .knb', 'aria-valuetext')
            for part in ('2.3', '4.6', '0.8'):
                self.assertIn(part, text)
            self.assertEqual(deck.errors, [])

    def test_readout_uses_formula_not_sampled_points(self):
        slide = explore_slide(
            x={'label': 'X', 'min': 0, 'max': 1000, 'start': 0, 'end': 70, 'step': 70},
            series=[{'name': 'Curve', 'expr': 'x*x/1000', 'decimals': 2}],
            say='At {x}: {a}.')
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            full(deck)
            self.assertEqual(sv_text(deck), '70')
            self.assertEqual(read_text(deck), 'At 70: 4.90.')
            # the old 81-point interpolation gave 4.94 between 62.5 and 75
            self.assertEqual(deck.errors, [])

    def test_drag_and_tap_snap_to_step_and_show_exact_values(self):
        slide = explore_slide(
            x={'label': 'Members', 'min': 0, 'max': 400, 'start': 40, 'end': 180, 'step': 10},
            series=[
                {'name': 'Money in', 'expr': '6*x', 'hi': True},
                {'name': 'Costs', 'expr': '720+2*x'},
            ],
            say='With {x} members we take in {a} euros and spend {b}.')
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            full(deck)
            box = deck.page.locator('.slide.on .trk').bounding_box()
            y = box['y'] + box['height'] / 2
            deck.page.mouse.click(box['x'] + box['width'] * 133 / 400, y)
            deck.page.wait_for_timeout(80)
            self.assertEqual(sv_text(deck), '130')
            self.assertEqual(read_text(deck),
                             'With 130 members we take in 780 euros and spend 980.')
            self.assertEqual(deck.state()['id'], 'explore')
            # drag the knob and check every rest position is on a step
            kbox = deck.page.locator('.slide.on .knb').bounding_box()
            deck.page.mouse.move(kbox['x'] + kbox['width'] / 2, kbox['y'] + kbox['height'] / 2)
            deck.page.mouse.down()
            for frac in (0.22, 0.337, 0.55, 0.71):
                deck.page.mouse.move(box['x'] + box['width'] * frac, y, steps=3)
                deck.page.wait_for_timeout(30)
                value = value_of(deck)
                self.assertEqual(value % 10, 0, f'value {value} is not on a step')
                shown = float(sv_text(deck).replace(',', ''))
                self.assertEqual(shown, value)
            deck.page.mouse.up()
            self.assertEqual(deck.state()['id'], 'explore')
            self.assertEqual(deck.errors, [])

    def test_knob_position_matches_value(self):
        with helpers.built(deck_with(explore_slide())) as html, helpers.opened(html) as deck:
            full(deck)
            box = slider_box(deck)
            frac = 2.3 / 5
            self.assertAlmostEqual(box['knob'], box['left'] + box['width'] * frac, delta=6)
            self.assertAlmostEqual(value_of(deck), 2.3, places=6)


class ExploreFormulaTests(unittest.TestCase):
    def test_parser_operators_functions_facts_and_ternary(self):
        facts = {'fee': {'value': 6, 'show': '6', 'source': 'Fixture', 'status': 'sample'}}
        slides = [
            explore_slide(
                id='a', x={'label': 'X', 'min': 1, 'max': 4, 'start': 1, 'end': 2, 'step': 1},
                series=[
                    {'name': 'Ops', 'expr': '[2 + 3 * x] + ((x - 1) * 2) - 4 / 2'},
                    {'name': 'Power', 'expr': 'x^2 + x**2'},
                    {'name': 'Fn', 'expr': 'min(x, 3) + max(0, x - 1) + abs(x - 3)'},
                    {'name': 'Cond', 'expr': 'x < 3 ? 10 : 20'},
                ],
                say='At {x}: {a} {b} {c} {d}.'),
            explore_slide(
                id='b', x={'label': 'X', 'min': 1, 'max': 4, 'start': 1, 'end': 2, 'step': 1},
                series=[
                    {'name': 'One', 'expr': 'sqrt(4) + exp(0) + log(1)'},
                    {'name': 'Two', 'expr': 'pow(2, x) + round(1.6) + floor(2.9) + ceil(2.1)'},
                ],
                say='At {x}: {a} {b}.'),
            explore_slide(
                id='c', x={'label': 'X', 'min': 1, 'max': 4, 'start': 1, 'end': 2, 'step': 1},
                series=[{'name': 'Fee', 'expr': '{{fee}}*x'}],
                say='Fee {a}.'),
            explore_slide(
                id='d', x={'label': 'Counters are', 'min': 50, 'max': 95, 'start': 55,
                           'end': 90, 'step': 1, 'unit': '%'},
                series=[
                    {'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                    {'name': 'One line', 'let': {'r': 'x/100', 'a': '3*r', 'l': 'a*a*a/6/(1-r)'},
                     'expr': '3*(l/(1+a+a*a/2+l))/(3*(1-r))'},
                ],
                say='When counters are {x} busy, three lines cost {a} minutes. ' +
                    'One shared line costs {b}.'),
            explore_slide(
                id='e', x={'label': 'Counters are', 'min': 50, 'max': 95, 'start': 55,
                           'end': 90, 'step': 1, 'unit': '%'},
                series=[
                    {'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                    {'name': 'One line',
                     'expr': '(()=>{const r=x/100,a=3*r,l=a*a*a/6/(1-r);' +
                             'return 3*(l/(1+a+a*a/2+l))/(3*(1-r))})()'},
                ],
                say='When counters are {x} busy, three lines cost {a} minutes. ' +
                    'One shared line costs {b}.'),
            explore_slide(
                id='f', x={'label': 'X', 'min': 0, 'max': 5, 'start': 0, 'end': 2, 'step': 1},
                series=[
                    {'name': 'Dec', 'expr': 'x/3', 'decimals': 2},
                    {'name': 'Plain', 'expr': 'x/3', 'decimals': 0},
                ],
                say='{a} and {b}.'),
        ]
        with helpers.built(deck_with(slides), facts=facts) as html, \
                helpers.opened(html) as deck:
            full(deck, 'a')
            self.assertEqual(read_text(deck), 'At 2: 8 8 4 10.')
            full(deck, 'b')
            self.assertEqual(read_text(deck), 'At 2: 3 11.')
            full(deck, 'c')
            self.assertEqual(read_text(deck), 'Fee 12.')
            full(deck, 'd')
            self.assertEqual(sv_text(deck), '90%')
            self.assertEqual(read_text(deck),
                             'When counters are 90% busy, three lines cost 27 minutes. ' +
                             'One shared line costs 8.')
            full(deck, 'e')
            self.assertEqual(read_text(deck),
                             'When counters are 90% busy, three lines cost 27 minutes. ' +
                             'One shared line costs 8.')
            full(deck, 'f')
            self.assertEqual(read_text(deck), '0.67 and 1.')
            self.assertEqual(deck.errors, [])


@contextlib.contextmanager
def opened_deck(deck_dict, **kw):
    with helpers.built(deck_dict) as html:
        with helpers.opened(html, **kw) as deck:
            yield deck


def _page_errors(html):
    from playwright.sync_api import sync_playwright
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1920, 'height': 1080})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(Path(html).resolve().as_uri())
        page.wait_for_timeout(700)
        body = page.locator('body').inner_text()
        browser.close()
    return '\n'.join(errors) + '\n' + body


class ExploreErrorTests(unittest.TestCase):
    def check_error(self, slide, needles, facts=None):
        with helpers.built(deck_with(slide), facts=facts) as html, \
                helpers.opened(html) as deck:
            self.assertEqual(deck.errors, [])
            problems = deck.page.evaluate('KIT.problems')
            text = ' '.join(str(p.get('error', '')) for p in problems)
            self.assertIn('A slider', deck.page.inner_text('.slide.on'))
            self.assertIn('"explore"', text)
        self.assertIn('Explore slide', text)
        for needle in needles:
            self.assertIn(needle, text)
        self.assertRegex(text, r'position \d+')
        return text

    def test_broken_slider_plain_version_is_clean(self):
        slide = explore_slide(series=[{'name': 'Bad', 'expr': '2*x + ('}])
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            page = deck.page
            info = page.evaluate("""() => {
                const e = document.querySelector('.slide.broken');
                return {text: e ? e.textContent : '', cls: e ? e.className : ''};
            }""")
            self.assertIn('broken', info['cls'])
            self.assertNotIn('t-explore', info['cls'])
            for wanted in ('A slider', 'Value', 'Members', 'Bad'):
                self.assertIn(wanted, info['text'])
            for leftover in ('{x}', '{a}', '0 - 5', 'formula'):
                self.assertNotIn(leftover, info['text'])
            self.assertEqual(deck.errors, [])

    def test_bad_expr_names_slide_formula_and_position(self):
        slide = explore_slide(series=[{'name': 'Bad', 'expr': '2*x + ('}])
        text = self.check_error(slide, ['2*x + (', 'position 8'])
        self.assertIn('Bad', text)
        self.assertIn('slide', text.lower())

    def test_unknown_name_function_and_unsafe_text_are_errors(self):
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': '2*foo'}]),
                         ['2*foo', 'foo', 'position 3'])
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': 'alert(1)'}]),
                         ['alert(1)', 'alert', 'position 1'])
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': 'x; return 2'}]),
                         ['x; return 2', 'position 2'])

    def test_bad_let_formula_reports_formula_and_position(self):
        slide = explore_slide(series=[
            {'name': 'Bad', 'let': {'r': 'x/'}, 'expr': 'r*2'}])
        text = self.check_error(slide, ['x/', 'position 3', 'let "r"'])

    def test_unclosed_call_and_bad_fact_are_errors(self):
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': 'sqrt(4'}]),
                         ['sqrt(4', 'position 7'])
        facts = {'word': {'value': 'many', 'show': 'many', 'source': 'Fixture',
                          'status': 'sample'}}
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': '{{word}} + x'}]),
                         ['{{word}} + x', 'position 1', 'word'], facts=facts)
        self.check_error(explore_slide(series=[{'name': 'Bad', 'expr': ' '}]),
                         ['empty', 'position 1'])


class ExploreGapTests(unittest.TestCase):
    def test_infinite_endpoint_is_a_gap_and_never_flattens_the_chart(self):
        slide = explore_slide(
            id='inf', x={'label': 'X', 'min': 0, 'max': 100, 'start': 0, 'end': 100, 'step': 1},
            series=[{'name': 'Blow up', 'expr': '3/(1-x/100)'},
                    {'name': 'Line', 'expr': 'x/100'}],
            say='{a} and {b} at {x}.')
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            full(deck)
            self.assertEqual(read_text(deck), 'no value and 1 at 100.')
            html_cht = deck.page.inner_html('.slide.on .cht')
            self.assertNotIn('NaN', html_cht)
            self.assertNotIn('Infinity', html_cht)
            self.assertNotIn('∞', deck.page.evaluate(
                "document.querySelector('.slide.on .cht').textContent"))
            circles = deck.page.locator('.slide.on .cht .mk circle').count()
            self.assertEqual(circles, 1)
            labels = deck.page.evaluate(
                "[...document.querySelectorAll('.slide.on .cht text')]" +
                ".map(e => e.textContent.trim())")
            numeric = [t for t in labels if re.fullmatch(r'[-0-9.,]+', t)]
            self.assertGreaterEqual(len(numeric), 3, labels)
            self.assertEqual(deck.errors, [])

    def test_interior_hole_splits_the_line_and_reads_no_value(self):
        slide = explore_slide(
            id='gap', x={'label': 'X', 'min': 0, 'max': 100, 'start': 0, 'end': 60, 'step': 10},
            series=[{'name': 'Gap', 'expr': '1/(x-50)'},
                    {'name': 'Ok', 'expr': 'x/10'}],
            say='{a} and {b} at {x}.')
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            full(deck)
            self.assertNotIn('NaN', deck.page.inner_html('.slide.on .cht'))
            first = deck.page.evaluate(
                "document.querySelectorAll('.slide.on .cht path.dr')[0].getAttribute('d')")
            self.assertGreaterEqual(first.count('M'), 2, first)
            second = deck.page.evaluate(
                "document.querySelectorAll('.slide.on .cht path.dr')[1].getAttribute('d')")
            self.assertEqual(second.count('M'), 1, second)
            box = deck.page.locator('.slide.on .trk').bounding_box()
            deck.page.mouse.click(box['x'] + box['width'] * 0.5,
                                  box['y'] + box['height'] / 2)
            deck.page.wait_for_timeout(80)
            self.assertEqual(read_text(deck), 'no value and 5 at 50.')
            self.assertEqual(deck.page.locator('.slide.on .cht .mk circle').count(), 1)
            self.assertEqual(deck.errors, [])

    def test_all_non_finite_series_does_not_hide_the_other(self):
        slide = explore_slide(
            id='nan', x={'label': 'X', 'min': 0, 'max': 4, 'start': 0, 'end': 2, 'step': 1},
            series=[{'name': 'None', 'expr': 'sqrt(-1-x)'},
                    {'name': 'Good', 'expr': '2*x'}],
            say='{a} and {b}.')
        with helpers.built(deck_with(slide)) as html, helpers.opened(html) as deck:
            full(deck)
            self.assertEqual(read_text(deck), 'no value and 4.')
            self.assertNotIn('NaN', deck.page.inner_html('.slide.on .cht'))
            self.assertEqual(deck.page.locator('.slide.on .cht path.dr').count(), 1)
            self.assertEqual(deck.page.locator('.slide.on .cht .mk circle').count(), 1)
            self.assertEqual(deck.errors, [])


class ExploreKeyTests(unittest.TestCase):
    def _slide(self):
        return explore_slide(
            x={'label': 'Counters are', 'min': 50, 'max': 95, 'start': 55, 'end': 90,
               'step': 1, 'unit': '%'},
            series=[{'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                    {'name': 'One line', 'expr': 'x/100'}],
            say='{x} busy: {a} and {b}.')

    def test_keys_on_handle_never_move_the_talk(self):
        end = {'id': 'end', 'type': 'statement', 'text': 'Done.'}
        with opened_deck(deck_with([self._slide(), end])) as deck:
            full(deck)
            index = deck.state()['i']
            deck.page.focus('.slide.on .knb')
            deck.page.keyboard.press('ArrowRight')
            self.assertEqual(value_of(deck), 91)
            deck.page.keyboard.press('ArrowLeft')
            self.assertEqual(value_of(deck), 90)
            deck.page.keyboard.press('ArrowUp')
            self.assertEqual(value_of(deck), 91)
            deck.page.keyboard.press('ArrowDown')
            self.assertEqual(value_of(deck), 90)
            deck.page.keyboard.press('Home')
            self.assertEqual(value_of(deck), 50)
            deck.page.keyboard.press('End')
            self.assertEqual(value_of(deck), 95)
            self.assertEqual(deck.state()['i'], index)
            # plus and minus work without focus and do not move the talk
            deck.page.evaluate('document.activeElement && document.activeElement.blur()')
            deck.page.keyboard.press('-')
            self.assertEqual(value_of(deck), 94)
            deck.page.keyboard.press('+')
            self.assertEqual(value_of(deck), 95)
            self.assertEqual(deck.state()['i'], index)
            # page keys and Space leave the slide even from the focused handle
            deck.page.focus('.slide.on .knb')
            deck.page.keyboard.press('PageDown')
            deck.page.wait_for_timeout(150)
            self.assertEqual(deck.state()['i'], index + 1)
            deck.page.keyboard.press('PageUp')
            deck.page.wait_for_timeout(100)
            self.assertEqual(deck.state()['i'], index)
            deck.page.focus('.slide.on .knb')
            deck.page.keyboard.press('Space')
            deck.page.wait_for_timeout(150)
            self.assertEqual(deck.state()['i'], index + 1)

    def test_rtl_arrows_follow_the_left_to_right_slider(self):
        deck_dict = deck_with([self._slide(), {'id': 'end', 'type': 'statement',
                                               'text': 'Done.'}],
                              dir='rtl', lang='ar', locale='en-US')
        with opened_deck(deck_dict) as deck:
            full(deck)
            index = deck.state()['i']
            deck.page.focus('.slide.on .knb')
            deck.page.keyboard.press('Home')
            self.assertEqual(value_of(deck), 50)
            deck.page.keyboard.press('ArrowRight')
            self.assertEqual(value_of(deck), 51)
            deck.page.keyboard.press('ArrowLeft')
            self.assertEqual(value_of(deck), 50)
            deck.page.keyboard.press('ArrowUp')
            self.assertEqual(value_of(deck), 51)
            deck.page.keyboard.press('End')
            self.assertEqual(value_of(deck), 95)
            self.assertEqual(deck.state()['i'], index)
            deck.page.keyboard.press('PageDown')
            deck.page.wait_for_timeout(150)
            self.assertEqual(deck.state()['i'], index + 1)


class ExploreAriaTests(unittest.TestCase):
    def _slide(self):
        return explore_slide(
            x={'label': 'Counters are', 'min': 50, 'max': 95, 'start': 55, 'end': 90,
               'step': 1, 'unit': '%'},
            series=[{'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                    {'name': 'One line',
                     'let': {'r': 'x/100', 'a': '3*r', 'l': 'a*a*a/6/(1-r)'},
                     'expr': '3*(l/(1+a+a*a/2+l))/(3*(1-r))'}],
            say='When counters are {x} busy, three lines cost {a} minutes. ' +
                'One shared line costs {b}.')

    def test_valuetext_and_live_region_after_movement(self):
        with opened_deck(deck_with(self._slide())) as deck:
            full(deck)
            knob = deck.page.locator('.slide.on .knb')
            self.assertEqual(knob.get_attribute('aria-valuenow'), '90')
            valuetext = knob.get_attribute('aria-valuetext')
            for part in ('90%', 'Three lines 27', 'One line 8'):
                self.assertIn(part, valuetext)
            live = deck.page.locator('.slide.on .sl [role="status"]')
            self.assertEqual(live.count(), 1)
            self.assertEqual(deck.page.get_attribute('.slide.on .read', 'aria-live'), None)
            # dragging: readout changes on screen, live region waits for pointer up
            self.assertEqual(live.inner_text().strip(), read_text(deck))
            box = slider_box(deck)
            kbox = deck.page.locator('.slide.on .knb').bounding_box()
            deck.page.mouse.move(kbox['x'] + kbox['width'] / 2, kbox['y'] + kbox['height'] / 2)
            deck.page.mouse.down()
            deck.page.mouse.move(box['left'] + box['width'] * 0.5, box['top'] + 4, steps=4)
            deck.page.wait_for_timeout(120)
            during_read = read_text(deck)
            self.assertNotEqual(during_read, 'When counters are 90% busy, three lines cost 27 ' +
                                'minutes. One shared line costs 8.')
            self.assertNotEqual(live.inner_text().strip(), during_read)
            deck.page.mouse.up()
            deck.page.wait_for_timeout(80)
            self.assertEqual(live.inner_text().strip(), read_text(deck))
            # keyboard: live region waits until the key is released
            deck.page.focus('.slide.on .knb')
            deck.page.wait_for_timeout(50)
            before = live.inner_text().strip()
            deck.page.keyboard.down('ArrowRight')
            deck.page.wait_for_timeout(100)
            key_read = read_text(deck)
            self.assertNotEqual(key_read, before)
            self.assertEqual(live.inner_text().strip(), before)
            deck.page.keyboard.up('ArrowRight')
            deck.page.wait_for_timeout(50)
            self.assertEqual(live.inner_text().strip(), read_text(deck))
            self.assertEqual(deck.errors, [])

    def test_intro_announces_only_after_movement_stops(self):
        with opened_deck(deck_with(self._slide())) as deck:
            live = deck.page.locator('.slide.on .sl [role="status"]')
            self.assertEqual(live.inner_text().strip(), '')
            deck.page.wait_for_function(
                "document.querySelector('.slide.on .sv').textContent.trim() !== '55%'",
                timeout=4000)
            self.assertEqual(live.inner_text().strip(), '')
            deck.page.wait_for_function("!KIT.state().playing", timeout=6000)
            deck.page.wait_for_timeout(80)
            self.assertEqual(live.inner_text().strip(), read_text(deck))
            self.assertEqual(deck.errors, [])


class ExploreIntroTests(unittest.TestCase):
    def _deck(self):
        slide = explore_slide()
        return deck_with([slide, {'id': 'end', 'type': 'statement', 'text': 'Done.'}])

    def test_press_during_opening_finishes_at_end_then_moves_on(self):
        with opened_deck(self._deck()) as deck:
            deck.page.wait_for_function(
                "document.querySelector('.slide.on .sv').textContent.trim() !== '0.0'",
                timeout=4000)
            self.assertTrue(deck.state()['playing'])
            self.assertEqual(deck.state()['id'], 'explore')
            deck.page.keyboard.press('Space')
            deck.page.wait_for_timeout(60)
            self.assertFalse(deck.state()['playing'])
            self.assertEqual(deck.state()['id'], 'explore')
            self.assertEqual(sv_text(deck), '2.3')
            self.assertEqual(read_text(deck), 'At 2.3: first is 4.6, second is 0.8.')
            deck.page.keyboard.press('Space')
            deck.page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'end')

    def test_every_sentence_is_true_while_the_handle_moves(self):
        slide = explore_slide(
            x={'label': 'Members', 'min': 0, 'max': 400, 'start': 40, 'end': 180, 'step': 1},
            series=[{'name': 'Money', 'expr': '6*x'}, {'name': 'Costs', 'expr': '720+2*x'}],
            say='With {x}: {a} and {b}.')
        with opened_deck(deck_with([slide])) as deck:
            seen = set()
            for _ in range(60):
                seen.add(read_text(deck))
                deck.page.wait_for_timeout(50)
                if not deck.state()['playing'] and len(seen) > 5:
                    break
            self.assertGreater(len(seen), 5)
            for text in seen:
                x, money, costs = [int(n.replace(',', '')) for n in re.findall(r'[\d,]*\d', text)]
                self.assertEqual((money, costs), (6 * x, 720 + 2 * x), text)

    def test_waits_for_presenter_after_opening_and_one_press_moves_on(self):
        with opened_deck(self._deck()) as deck:
            deck.page.wait_for_function("!KIT.state().playing", timeout=6000)
            self.assertEqual(deck.state()['id'], 'explore')
            self.assertEqual(sv_text(deck), '2.3')
            self.assertEqual(read_text(deck), 'At 2.3: first is 4.6, second is 0.8.')
            deck.page.keyboard.press('Space')
            deck.page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'end')


class ExploreTouchTests(unittest.TestCase):
    def test_hit_area_is_large_on_a_tablet(self):
        slide = explore_slide()
        with helpers.built(deck_with(slide)) as html, \
                helpers.opened(html, viewport=(768, 1024)) as deck:
            full(deck)
            hit = deck.page.locator('.slide.on .hit').bounding_box()
            track = deck.page.locator('.slide.on .trk').bounding_box()
            self.assertGreaterEqual(hit['height'], 44, hit)
            self.assertGreater(hit['width'], track['width'], hit)
            # tapping a little above the thin track still moves the handle
            target = track['x'] + track['width'] * 0.5
            deck.page.mouse.click(target, track['y'] - 15)
            deck.page.wait_for_timeout(80)
            self.assertEqual(value_of(deck), 2.5)
            self.assertEqual(deck.state()['i'], 0)
            self.assertEqual(deck.errors, [])

    def test_touch_tap_drags_slider_and_swipe_does_not_turn_the_slide(self):
        from playwright.sync_api import sync_playwright
        slide = explore_slide(
            x={'label': 'Members', 'min': 0, 'max': 400, 'start': 40, 'end': 180, 'step': 10},
            series=[{'name': 'Money in', 'expr': '6*x', 'hi': True}],
            say='With {x} members: {a}.')
        deck_dict = deck_with([slide, {'id': 'end', 'type': 'statement', 'text': 'Done.'}])
        with helpers.built(deck_dict) as html:
            pw = sync_playwright().start()
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={'width': 1024, 'height': 768},
                                      has_touch=True)
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
            try:
                page.goto(Path(html).resolve().as_uri())
                page.wait_for_function('document.documentElement.dataset.ready')
                page.evaluate('KIT.show(0, {full: true})')
                page.wait_for_timeout(150)
                track = page.locator('.slide.on .trk').bounding_box()
                page.touchscreen.tap(track['x'] + track['width'] * 133 / 400,
                                     track['y'] + track['height'] / 2)
                page.wait_for_timeout(100)
                self.assertEqual(page.inner_text('.slide.on .sv').strip(), '130')
                self.assertEqual(page.inner_text('.slide.on .read').strip(),
                                 'With 130 members: 780.')
                self.assertEqual(page.evaluate('KIT.state().id'), 'explore')
                # a swipe that starts on the slider must not turn the slide
                page.evaluate("""() => {
                  const hit = document.querySelector('.slide.on .hit');
                  const r = hit.getBoundingClientRect();
                  const touch = (x) => new Touch({identifier: 1, target: hit,
                    clientX: x, clientY: r.top + r.height / 2});
                  const fire = (type, touches, changed) => hit.dispatchEvent(
                    new TouchEvent(type, {bubbles: true, cancelable: true,
                      touches: touches, changedTouches: changed}));
                  const t = touch(r.left + r.width * 0.5);
                  fire('touchstart', [t], [t]);
                  const t2 = touch(r.left + r.width * 0.5 - 300);
                  fire('touchend', [], [t2]);
                }""")
                page.wait_for_timeout(100)
                self.assertEqual(page.evaluate('KIT.state().id'), 'explore')
                self.assertEqual(errors, [])
            finally:
                browser.close()
                pw.stop()


class ExploreExampleTests(unittest.TestCase):
    EXPECTED = {
        'borrow-shop': {'id': 'break', 'sv': '180',
                        'read': 'With 180 members we take in 1,080 euros and spend 1,080.',
                        'frac': 180 / 400},
        'one-line-or-three': {'id': 'explore', 'sv': '90%',
                              'read': 'When counters are 90% busy, three lines cost 27 ' +
                                      'minutes. One shared line costs 8.',
                              'frac': (90 - 50) / (95 - 50)},
    }

    def test_examples_at_end_all_styles_ltr_and_rtl(self):
        for name in EXAMPLES:
            want = self.EXPECTED[name]
            for style in STYLES:
                for rtl in (False, True):
                    with self.subTest(example=name, style=style, rtl=rtl):
                        deck, facts, files = load_example(name)
                        if rtl:
                            deck = {**deck, 'dir': 'rtl', 'lang': 'ar', 'locale': 'en-US'}
                        with helpers.built(deck, facts=facts, files=files, style=style) as html, \
                                helpers.opened(html) as page_deck:
                            full(page_deck, want['id'])
                            self.assertEqual(sv_text(page_deck), want['sv'])
                            self.assertEqual(read_text(page_deck), want['read'])
                            box = slider_box(page_deck)
                            expected = box['left'] + box['width'] * want['frac']
                            self.assertAlmostEqual(box["knob"], expected, delta=6)
                            self.assertEqual(
                                page_deck.page.locator('.slide.on .cht .mk circle').count(), 2)
                            self.assertEqual(
                                page_deck.page.locator('.slide.on .cht path.dr').count(), 2)
                            cht = page_deck.page.inner_html('.slide.on .cht')
                            self.assertNotIn('NaN', cht)
                            self.assertNotIn('Infinity', cht)
                            self.assertEqual(page_deck.errors, [])


if __name__ == '__main__':
    unittest.main()
