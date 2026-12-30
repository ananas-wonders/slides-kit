"""Browser tests for the presenter lane fixes (wave 3)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers


PRINTABLE = [chr(code) for code in range(32, 127)]


def keys_deck():
    return {
        'title': 'Keys deck', 'style': 'bureau', 'minutes': 10, 'short_minutes': 5,
        'sections': [
            {'title': 'One', 'speaker': 'Alex', 'minutes': 4, 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'NOTES_SECRET cover notes.'},
                {'id': 'one', 'type': 'statement', 'text': 'One',
                 'notes': 'NOTES_SECRET one notes.'},
                {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'Cap',
                 'x': {'label': 'x', 'min': 0, 'max': 10, 'start': 5, 'end': 7, 'step': 1},
                 'series': [{'name': 'S', 'expr': 'x', 'hi': True}],
                 'say': 'At {x}: {a}', 'notes': 'NOTES_SECRET explore notes.'},
                {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['Yes', 'No'],
                 'example': [2, 1], 'verdict': 'Done', 'notes': 'NOTES_SECRET vote notes.'},
                {'id': 'opt', 'type': 'statement', 'text': 'Optional', 'optional': True,
                 'notes': 'NOTES_SECRET optional notes.'},
            ]},
            {'title': 'Two', 'speaker': 'Sam', 'slides': [
                {'id': 'last', 'type': 'statement', 'text': 'Last',
                 'notes': 'NOTES_SECRET last notes.'},
            ]},
        ],
        'backup': [{'id': 'b1', 'type': 'statement', 'text': 'Backup',
                    'notes': 'NOTES_SECRET backup notes.'}],
        'qa': [{'q': 'What?', 'a': 'This.'}],
    }


def says_deck():
    return {
        'title': 'Next press', 'style': 'bureau', 'minutes': 5,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'table', 'type': 'table', 'title': 'Numbers',
             'columns': ['A', 'B'], 'rows': [['1', '2'], ['3', '4']]},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
             'options': ['A', 'B'], 'answer': 0, 'why': 'Because', 'seconds': 0},
            {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'],
             'example': [1, 1], 'verdict': 'Done'},
            {'id': 'brk', 'type': 'break', 'title': 'Break', 'minutes': 1},
            {'id': 'say', 'type': 'custom', 'part': 'sayer', 'title': 'Sayer',
             'html': '<p>Sayer</p>'},
            {'id': 'end', 'type': 'statement', 'text': 'End'},
        ]}],
    }


SAYS_CUSTOM = """
KIT_PARTS.sayer = function () {
  let idle = true;
  return {
    says() { return idle ? 'showStartBreak' : ''; },
    next() { if (idle) { idle = false; return true; } return false; }
  };
};
"""


def parse_clock(text):
    minutes, seconds = text.strip().split(':')
    return int(minutes) * 60 + int(seconds)


def open_presenter(page, errors, context):
    with context.expect_page(timeout=5000) as info:
        page.keyboard.press('p')
    pop = info.value
    pop.on('pageerror', lambda e: errors.append('pop: ' + str(e)))
    pop.on('console', lambda m: errors.append('pop console: ' + m.text)
           if m.type == 'error' else None)
    pop.wait_for_selector('#notesLabel', timeout=8000)
    pop.wait_for_function("document.getElementById('where').textContent.length > 0", timeout=5000)
    pop.wait_for_timeout(250)
    return pop


def show_id(page, slide_id, full=True, wait=True):
    index = page.evaluate("(id) => KIT.els.findIndex(e => e.id === id)", slide_id)
    if index < 0:
        raise AssertionError(f'no slide {slide_id!r}')
    page.evaluate('(a) => KIT.show(a[0], a[1] ? {full: true} : {})', [index, full])
    if wait:
        page.wait_for_function('!KIT.state().playing', timeout=10000)
        page.wait_for_timeout(80)
    return index


def wait_at(page, slide_id):
    page.wait_for_function(
        "(id) => KIT.state().id === id && !KIT.state().playing", arg=slide_id, timeout=10000)
    page.wait_for_timeout(50)


def press_event(pop, key, code='', shift=False):
    pop.evaluate("""([key, code, shift]) => {
        const e = new KeyboardEvent('keydown', {
            key, code, shiftKey: shift, bubbles: true, cancelable: true
        });
        document.body.dispatchEvent(e);
    }""", [key, code, shift])


def post_key(pop, key, code='', shift=False):
    pop.evaluate("""([key, code, shift]) => {
        window.opener.postMessage({kit: 'kit-pres', kind: 'cmd', cmd: 'key',
            key, code, shiftKey: shift}, '*');
    }""", [key, code, shift])


class PresenterKeyTests(unittest.TestCase):
    def test_printable_keys_filter_hint_jump_vote_and_message_filter(self):
        errors = []
        with helpers.built(keys_deck()) as html, \
                helpers.opened(html, viewport=(1280, 720)) as deck:
            page = deck.page
            page.evaluate("""() => {
                window.__codes = [];
                window.addEventListener('keydown', e => window.__codes.push(e.code), true);
                window.__fs = 0;
                Element.prototype.requestFullscreen = function () {
                    window.__fs++; return Promise.resolve();
                };
            }""")
            pop = open_presenter(page, errors, page.context)
            # SH8: named tabs/panel and counts as separate words
            roles = pop.evaluate("""() => {
                const tabs = document.getElementById('tabs');
                const list = [...tabs.querySelectorAll('.tab')];
                return {
                    role: tabs.getAttribute('role'),
                    label: tabs.getAttribute('aria-label'),
                    tabs: list.map(b => ({
                        role: b.getAttribute('role'),
                        sel: b.getAttribute('aria-selected'),
                        ctrl: b.getAttribute('aria-controls'),
                        name: b.innerText.trim(),
                        hasLabel: !!b.querySelector('.tab-label'),
                        count: b.querySelector('.tab-count') ?
                            b.querySelector('.tab-count').textContent : null
                    }))
                };
            }""")
            self.assertEqual(roles['role'], 'tablist')
            self.assertTrue(roles['label'])
            self.assertGreaterEqual(len(roles['tabs']), 3)
            for tab in roles['tabs']:
                self.assertEqual(tab['role'], 'tab')
                self.assertEqual(tab['ctrl'], 'panel')
                self.assertTrue(tab['hasLabel'])
                self.assertIsNotNone(tab['count'])
                self.assertRegex(tab['name'], r'\S+ \d+$')
            pop.click('.tab[data-tab="qa"]')
            pop.wait_for_timeout(100)
            panel = pop.evaluate("""() => {
                const p = document.getElementById('panel');
                const tab = document.querySelector('.tab[data-tab="qa"]');
                const heading = document.getElementById(p.getAttribute('aria-labelledby'));
                return {
                    role: p.getAttribute('role'),
                    labelledby: p.getAttribute('aria-labelledby'),
                    selected: tab.getAttribute('aria-selected'),
                    name: heading ? heading.innerText.trim() : ''
                };
            }""")
            self.assertEqual(panel['role'], 'tabpanel')
            self.assertEqual(panel['labelledby'], 'tab-qa')
            self.assertEqual(panel['selected'], 'true')
            self.assertIn('Questions and answers', panel['name'])
            pop.click('.tab[data-tab="qa"]')
            pop.wait_for_timeout(80)
            self.assertEqual(pop.get_attribute('.tab[data-tab="qa"]', 'aria-selected'), 'false')

            # Every printable key: only the talk keys can reach the audience.
            show_id(page, 'cover')
            pop.evaluate("document.activeElement && document.activeElement.blur &&"
                         " document.activeElement.blur()")
            allowed = set(' bB.xXrRfF+-gG')
            blocked = [ch for ch in PRINTABLE if ch not in allowed]
            pop.evaluate("""(keys) => {
                for (const key of keys) {
                    document.body.dispatchEvent(new KeyboardEvent('keydown', {
                        key, bubbles: true, cancelable: true
                    }));
                }
            }""", blocked)
            pop.wait_for_timeout(350)
            info = page.evaluate("""() => ({
                id: KIT.state().id,
                i: KIT.state().i,
                panel: KIT.panelOpen(),
                curtain: KIT.curtainUp(),
                edit: !!document.querySelector('[data-panel="edit"]'),
                help: !!document.querySelector('[data-panel="help"]'),
                practice: document.querySelectorAll('#pr-start-root, #pr-hud').length,
                secret: document.body.innerText.includes('NOTES_SECRET')
            })""")
            self.assertEqual(info['id'], 'cover')
            self.assertEqual(info['i'], 0)
            self.assertFalse(info['panel'], info)
            self.assertFalse(info['curtain'], info)
            self.assertFalse(info['edit'], info)
            self.assertFalse(info['help'], info)
            self.assertEqual(info['practice'], 0, info)
            self.assertFalse(info['secret'], info)

            # E, T and ? show one hint each and do nothing on the audience screen.
            for key in ('e', 't', '?', 'E', 'T'):
                press_event(pop, key)
                pop.wait_for_timeout(80)
                hint = pop.inner_text('#keyHint').strip()
                self.assertIn('deck window', hint)
                self.assertIn('on', pop.get_attribute('#keyHint', 'class') or '')
                before = page.evaluate('KIT.state().i')
                self.assertEqual(before, 0)
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(page.locator('#pr-start-root').count(), 0)

            # G opens the jump list inside the presenter window, Arabic digits work.
            press_event(pop, 'g')
            pop.wait_for_timeout(120)
            self.assertTrue(pop.is_visible('#jumpPanel'))
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            pop.fill('#jumpInput', '٣')
            pop.wait_for_timeout(100)
            self.assertEqual(pop.locator('.jump-row').count(), 1)
            self.assertIn('Explore', pop.inner_text('.jump-row'))
            pop.keyboard.press('Enter')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'explore')
            self.assertFalse(pop.is_visible('#jumpPanel'))

            # Allowed talk keys reach the audience.
            show_id(page, 'cover')
            pop.keyboard.press('Space')
            wait_at(page, 'one')
            pop.keyboard.press('PageDown')
            wait_at(page, 'explore')
            pop.keyboard.press('PageUp')
            wait_at(page, 'one')
            for forward, back in (('ArrowRight', 'ArrowLeft'),
                                  ('ArrowDown', 'ArrowUp')):
                pop.keyboard.press(forward)
                wait_at(page, 'explore')
                pop.keyboard.press(back)
                wait_at(page, 'one')
            pop.keyboard.press('Enter')
            wait_at(page, 'explore')
            pop.keyboard.press('Backspace')
            wait_at(page, 'one')
            pop.keyboard.press('Home')
            wait_at(page, 'cover')
            pop.keyboard.press('End')
            wait_at(page, 'last')
            pop.keyboard.press('r')
            wait_at(page, 'last')
            pop.keyboard.press('x')
            wait_at(page, 'b1')
            pop.keyboard.press('x')
            wait_at(page, 'last')
            pop.keyboard.press('b')
            pop.wait_for_timeout(150)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            pop.keyboard.press('b')
            pop.wait_for_timeout(150)
            self.assertFalse(page.evaluate('KIT.curtainUp()'))
            pop.keyboard.press('.')
            pop.wait_for_timeout(150)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            pop.keyboard.press('.')
            pop.wait_for_timeout(150)
            self.assertFalse(page.evaluate('KIT.curtainUp()'))
            pop.keyboard.press('f')
            pop.wait_for_timeout(200)
            self.assertEqual(page.evaluate('window.__fs'), 1)

            # + and - reach the slider part.
            explore_index = page.evaluate(
                "(id) => KIT.els.findIndex(e => e.id === id)", 'explore')
            show_id(page, 'explore')
            page.evaluate("""(i) => {
                window.__nudge = [];
                KIT.parts[i].nudge = d => window.__nudge.push(d);
            }""", explore_index)
            press_event(pop, '+', 'Equal', True)
            press_event(pop, '-', 'Minus', False)
            pop.wait_for_timeout(150)
            self.assertEqual(page.evaluate('window.__nudge'), [1, -1])

            # Digits 1-4 count on a vote; Shift removes one; others do nothing.
            vote_index = show_id(page, 'vote', full=False)
            page.wait_for_function('!KIT.state().playing', timeout=5000)
            counts = lambda: page.locator('.slide.t-vote .tal .cnt').all_inner_texts()
            self.assertEqual(counts(), ['0', '0'])
            pop.keyboard.press('1')
            pop.wait_for_timeout(120)
            self.assertEqual(counts(), ['1', '0'])
            press_event(pop, '!', 'Digit1', True)
            pop.wait_for_timeout(120)
            self.assertEqual(counts(), ['0', '0'])
            pop.keyboard.press('8')
            pop.wait_for_timeout(120)
            self.assertEqual(counts(), ['0', '0'])
            self.assertEqual(page.evaluate('KIT.state().i'), vote_index)

            # The same filter applies to messages, not only to keydown.
            show_id(page, 'cover')
            for key in ('e', 't', '?', 'g', 'a'):
                post_key(pop, key)
            pop.wait_for_timeout(250)
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(page.evaluate('KIT.state().id'), 'cover')
            self.assertFalse(page.evaluate("document.body.innerText.includes('NOTES_SECRET')"))
            post_key(pop, 'ArrowRight')
            wait_at(page, 'one')
            show_id(page, 'vote', full=False)
            page.wait_for_timeout(100)
            post_key(pop, '1', 'Digit1')
            pop.wait_for_timeout(200)
            self.assertEqual(counts(), ['1', '0'])
            post_key(pop, 'e')
            pop.wait_for_timeout(150)
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            self.assertFalse(page.evaluate("document.body.innerText.includes('NOTES_SECRET')"))
            self.assertEqual(errors, [])

    def test_next_says_follows_each_part_and_state(self):
        errors = []
        with helpers.built(says_deck(), files={'custom.js': SAYS_CUSTOM}) as html, \
                helpers.opened(html) as deck:
            page = deck.page
            page.evaluate("""() => {
                const i = KIT.els.findIndex(e => e.id === 'brk');
                const part = KIT.parts[i];
                KIT.__brkPatched = false;
                if (typeof part.says !== 'function') {
                    KIT.__brkPatched = true;
                    const el = KIT.els[i];
                    part.says = () => {
                        const box = el.querySelector('.brk');
                        return box && box.dataset.state === 'idle' ? 'showStartBreak' : '';
                    };
                }
            }""")
            pop = open_presenter(page, errors, page.context)
            says = lambda: page.evaluate('KIT.state().says')
            shown = lambda: pop.inner_text('#nextSays')

            show_id(page, 'table', full=False, wait=False)
            self.assertEqual(says(), 'finish the animation')
            self.assertIn('finish the animation', shown())
            page.wait_for_function('!KIT.state().playing', timeout=5000)
            pop.wait_for_timeout(120)
            self.assertEqual(says(), 'Which one?')
            self.assertIn('Which one?', shown())

            show_id(page, 'quiz', full=False, wait=False)
            page.wait_for_function('!KIT.state().playing', timeout=5000)
            pop.wait_for_timeout(120)
            self.assertEqual(says(), 'show the answer')
            page.keyboard.press('Space')
            pop.wait_for_timeout(180)
            self.assertIn('Pick', shown())

            show_id(page, 'vote', full=False, wait=False)
            page.wait_for_function('!KIT.state().playing', timeout=5000)
            pop.wait_for_timeout(120)
            self.assertEqual(says(), 'show the result')
            page.keyboard.press('Space')
            pop.wait_for_timeout(180)
            self.assertIn('Break', shown())

            show_id(page, 'brk', full=False, wait=False)
            page.wait_for_function('!KIT.state().playing', timeout=5000)
            pop.wait_for_timeout(120)
            self.assertEqual(says(), 'start the break timer')
            self.assertEqual(shown(), 'start the break timer')
            self.assertFalse(page.evaluate('KIT.state().leaves'))
            page.keyboard.press('Space')
            pop.wait_for_timeout(220)
            self.assertEqual(page.evaluate('KIT.state().id'), 'brk')
            self.assertIn('Sayer', shown())
            page.keyboard.press('Space')
            pop.wait_for_timeout(300)
            self.assertEqual(page.evaluate('KIT.state().id'), 'say')

            show_id(page, 'say', full=False)
            self.assertEqual(says(), 'start the break timer')
            self.assertFalse(page.evaluate('KIT.state().leaves'))
            page.keyboard.press('Space')
            pop.wait_for_timeout(180)
            self.assertEqual(page.evaluate('KIT.state().id'), 'say')
            self.assertEqual(says(), 'End')
            self.assertTrue(page.evaluate('KIT.state().leaves'))
            self.assertIn('End', shown())
            page.keyboard.press('Space')
            pop.wait_for_timeout(250)
            self.assertEqual(page.evaluate('KIT.state().id'), 'end')
            self.assertEqual(errors, [])


class ClockCurtainTests(unittest.TestCase):
    def test_practice_never_touches_the_talk_clock_and_ends_ready_at_the_cover(self):
        errors = []
        deck_def = {
            'title': 'Practice clock', 'style': 'bureau', 'minutes': 5,
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover notes.'},
                {'id': 'one', 'type': 'statement', 'text': 'One', 'notes': 'One notes.'},
                {'id': 'two', 'type': 'statement', 'text': 'Two', 'notes': 'Two notes.'},
            ]}],
        }
        with helpers.built(deck_def) as html, helpers.opened(html) as deck:
            page = deck.page
            pop = open_presenter(page, errors, page.context)
            self.assertEqual(pop.inner_text('#timeLeft'), '5:00')
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            page.keyboard.press('t')
            page.wait_for_selector('#pr-start-root')
            page.click('[data-pr-where="start"]')
            page.wait_for_selector('#pr-hud')
            page.evaluate("KIT.show(1, {full: true})")
            page.wait_for_timeout(1400)
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            self.assertEqual(pop.inner_text('#timeLeft'), '5:00')
            page.keyboard.press('t')
            page.wait_for_selector('#pr-summary-root')
            page.click('[data-pr-action="close"]')
            page.wait_for_selector('#pr-summary-root', state='detached')
            page.wait_for_timeout(250)
            self.assertEqual(page.evaluate('KIT.state().id'), 'cover')
            self.assertEqual(page.evaluate('KIT.state().i'), 0)
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            self.assertEqual(pop.inner_text('#timeLeft'), '5:00')
            page.wait_for_timeout(700)
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            self.assertEqual(pop.inner_text('#timeLeft'), '5:00')
            self.assertEqual(errors, [])

    def test_black_screen_presenter_moves_p_and_panel_guards(self):
        errors = []
        deck_def = {
            'title': 'Curtain', 'style': 'bureau', 'minutes': 5,
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover.'},
                {'id': 'one', 'type': 'statement', 'text': 'One'},
                {'id': 'two', 'type': 'statement', 'text': 'Two'},
                {'id': 'three', 'type': 'statement', 'text': 'Three'},
            ]}],
        }
        with helpers.built(deck_def) as html, helpers.opened(html) as deck:
            page = deck.page
            pop = open_presenter(page, errors, page.context)
            show_id(page, 'one')
            page.keyboard.press('b')
            page.wait_for_timeout(120)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            pop.click('#nextBtn')
            page.wait_for_timeout(200)
            self.assertFalse(page.evaluate('KIT.curtainUp()'))
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            pop.click('#nextBtn')
            wait_at(page, 'two')
            # Keyboard move under the black screen does the same.
            page.keyboard.press('b')
            page.wait_for_timeout(100)
            pop.keyboard.press('Space')
            page.wait_for_timeout(200)
            self.assertFalse(page.evaluate('KIT.curtainUp()'))
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            # An open audience panel blocks presenter movement.
            page.keyboard.press('?')
            page.wait_for_timeout(120)
            self.assertTrue(page.evaluate('KIT.panelOpen()'))
            pop.click('#nextBtn')
            page.wait_for_timeout(220)
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            self.assertTrue(page.evaluate('KIT.panelOpen()'))
            page.keyboard.press('Escape')
            page.wait_for_timeout(150)
            pop.click('#nextBtn')
            wait_at(page, 'three')
            # P under the black screen focuses the open presenter and keeps black.
            show_id(page, 'one')
            page.keyboard.press('b')
            page.wait_for_timeout(100)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            pages = len(page.context.pages)
            page.keyboard.press('p')
            page.wait_for_timeout(300)
            self.assertEqual(len(page.context.pages), pages)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            pop.close()
            page.wait_for_timeout(300)
            # P under the black screen opens a new presenter window and keeps black.
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            with page.context.expect_page(timeout=5000) as info:
                page.keyboard.press('p')
            pop2 = info.value
            pop2.wait_for_selector('#notesLabel', timeout=8000)
            pop2.wait_for_function(
                "document.getElementById('where').textContent.length > 0", timeout=5000)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            self.assertEqual(errors, [])


class ShortPlanTests(unittest.TestCase):
    def test_d_plan_section_budgets_short_button_and_worded_savings(self):
        errors = []
        deck_def = {
            'title': 'Plan deck', 'style': 'bureau', 'handover': False,
            'sections': [
                {'title': 'One', 'speaker': 'A', 'slides': [
                    {'id': 'a1', 'type': 'statement', 'text': 'A1'},
                    {'id': 'a2', 'type': 'statement', 'text': 'A2', 'optional': True},
                ]},
                {'title': 'Two', 'speaker': 'B', 'slides': [
                    {'id': 'b1', 'type': 'statement', 'text': 'B1'},
                    {'id': 'b2', 'type': 'statement', 'text': 'B2'},
                ]},
            ],
        }
        plan = {
            'full': {'slides': {'a1': 120, 'a2': 120, 'b1': 180, 'b2': 180},
                     'sections': {'0': 240, '1': 360}, 'total': 600,
                     'planned': True},
            'short': {'slides': {'a1': 120, 'b1': 180, 'b2': 180},
                      'sections': {'0': 120, '1': 360}, 'total': 480,
                      'planned': True},
        }
        with helpers.built(deck_def) as html:
            path = Path(html)
            text = path.read_text(encoding='utf-8')
            marker = '<script type="application/json" id="deck-source">'
            start = text.index(marker) + len(marker)
            end = text.index('</script>', start)
            data = json.loads(text[start:end])
            data['plan'] = plan
            data['deck']['plan'] = plan
            path.write_text(text[:start] + json.dumps(
                data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
                + text[end:], encoding='utf-8')
            with helpers.opened(html) as deck:
                page = deck.page
                pop = open_presenter(page, errors, page.context)
                self.assertEqual(pop.inner_text('#timeLeft'), '10:00')
                self.assertEqual(pop.inner_text('#shortBtn'), 'Short version')
                self.assertIn('1', pop.inner_text('#shortInfo'))
                self.assertIn('2:00', pop.inner_text('#shortInfo'))
                show_id(page, 'a1')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#sectionLeft')) - 240), 4)
                show_id(page, 'b1')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#sectionLeft')) - 360), 4)
                pop.click('#shortBtn')
                pop.wait_for_timeout(350)
                self.assertTrue(page.evaluate('KIT.state().short'))
                self.assertIn('short', page.evaluate('location.search'))
                self.assertEqual(pop.inner_text('#shortBtn'), 'Full version')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#timeLeft')) - 480), 8)
                show_id(page, 'a1')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#sectionLeft')) - 120), 4)
                show_id(page, 'b1')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#sectionLeft')) - 360), 4)
                pop.click('#shortBtn')
                pop.wait_for_timeout(350)
                self.assertFalse(page.evaluate('KIT.state().short'))
                self.assertEqual(pop.inner_text('#shortBtn'), 'Short version')
                self.assertLessEqual(abs(parse_clock(pop.inner_text('#timeLeft')) - 600), 8)
                self.assertEqual(errors, [])

    def test_no_short_button_without_optional_slides(self):
        deck = {'title': 'Nothing optional', 'minutes': 5, 'short_minutes': 3, 'sections': [
            {'title': 'One', 'slides': [{'id': 'a', 'type': 'cover', 'notes': 'Hello.'},
                                        {'id': 'b', 'type': 'statement', 'text': 'One idea.'}]}]}
        errors = []
        with helpers.built(deck) as html, helpers.opened(html) as open_deck:
            pop = open_presenter(open_deck.page, errors, open_deck.page.context)
            self.assertFalse(pop.is_visible('#shortBtn'))
            self.assertEqual(pop.inner_text('#shortInfo').strip(), '')

    def test_short_section_minutes_shrink_with_the_plan(self):
        errors = []
        deck_def = {
            'title': 'Short sections', 'style': 'bureau', 'handover': False,
            'minutes': 15, 'short_minutes': 13,
            'sections': [
                {'title': 'A', 'speaker': 'A', 'minutes': 5, 'slides': [
                    {'id': 'a1', 'type': 'statement', 'text': 'A1'},
                    {'id': 'a2', 'type': 'statement', 'text': 'A2', 'optional': True},
                ]},
                {'title': 'B', 'speaker': 'B', 'minutes': 5, 'slides': [
                    {'id': 'b1', 'type': 'statement', 'text': 'B1'},
                ]},
                {'title': 'C', 'speaker': 'C', 'minutes': 5, 'slides': [
                    {'id': 'c1', 'type': 'statement', 'text': 'C1'},
                ]},
            ],
        }
        with helpers.built(deck_def) as html, helpers.opened(html) as deck:
            page = deck.page
            pop = open_presenter(page, errors, page.context)
            self.assertEqual(pop.inner_text('#timeLeft'), '15:00')
            self.assertEqual(pop.inner_text('#shortBtn'), 'Short version')
            self.assertIn('1', pop.inner_text('#shortInfo'))
            self.assertIn('2:00', pop.inner_text('#shortInfo'))
            pop.click('#shortBtn')
            pop.wait_for_timeout(350)
            self.assertTrue(page.evaluate('KIT.state().short'))
            self.assertEqual(pop.inner_text('#timeLeft'), '13:00')
            self.assertEqual(pop.inner_text('#shortBtn'), 'Full version')
            for slide_id in ('a1', 'b1', 'c1'):
                show_id(page, slide_id)
                self.assertLessEqual(
                    abs(parse_clock(pop.inner_text('#sectionLeft')) - 260), 5, slide_id)
            self.assertEqual(errors, [])


class PracticeBarTests(unittest.TestCase):
    def test_stage_shrinks_above_practice_bar_and_restores_at_three_sizes(self):
        deck_def = {
            'title': 'Bar', 'style': 'workshop', 'minutes': 5,
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover.'},
                {'id': 'one', 'type': 'statement', 'text': 'One',
                 'notes': ' '.join(['word'] * 160)},
            ]}],
        }
        rect_js = """() => {
            const r = document.getElementById('stage').getBoundingClientRect();
            return [r.left, r.top, r.right, r.bottom, r.width, r.height];
        }"""
        with helpers.built(deck_def) as html:
            for width, height in ((1920, 1080), (1366, 768), (1024, 768)):
                with self.subTest(size=(width, height)), \
                        helpers.opened(html, viewport=(width, height)) as deck:
                    page = deck.page
                    before = page.evaluate(rect_js)
                    page.keyboard.press('t')
                    page.wait_for_selector('#pr-start-root')
                    page.click('[data-pr-where="start"]')
                    page.wait_for_selector('#pr-hud')
                    page.wait_for_timeout(350)
                    info = page.evaluate("""() => {
                        const s = document.getElementById('stage').getBoundingClientRect();
                        const d = document.getElementById('pr-dock').getBoundingClientRect();
                        return {s: [s.left, s.top, s.right, s.bottom, s.width, s.height],
                            d: [d.left, d.top, d.right, d.bottom, d.width, d.height],
                            iw: innerWidth, ih: innerHeight};
                    }""")
                    self.assertGreater(info['d'][5], 0)
                    self.assertGreaterEqual(info['d'][0], -1)
                    self.assertLessEqual(info['d'][2], width + 1)
                    self.assertLessEqual(info['d'][3], height + 1)
                    self.assertGreaterEqual(info['s'][0], -1)
                    self.assertGreaterEqual(info['s'][1], -1)
                    self.assertLessEqual(info['s'][2], width + 1)
                    self.assertLessEqual(info['s'][3], info['d'][1] + 1,
                                         f'slide covered by bar at {width}x{height}')
                    self.assertTrue(
                        abs(info['s'][5] - before[5]) > 1 or abs(info['s'][1] - before[1]) > 1,
                        f'stage did not shrink at {width}x{height}')
                    page.keyboard.press('t')
                    page.wait_for_selector('#pr-summary-root')
                    page.click('[data-pr-action="close"]')
                    page.wait_for_selector('#pr-summary-root', state='detached')
                    page.wait_for_timeout(250)
                    self.assertEqual(page.locator('#pr-dock').count(), 0)
                    after = page.evaluate(rect_js)
                    for a, b in zip(after, before):
                        self.assertAlmostEqual(a, b, delta=1.5)
                    self.assertEqual(deck.errors, [])


class ArabicPresenterTests(unittest.TestCase):
    def test_embedded_fonts_arabic_keys_and_jump_digits(self):
        errors = []
        deck_def = {
            'title': 'عرض تجريبي', 'subtitle': 'وصف قصير', 'style': 'bureau',
            'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG', 'minutes': 5,
            'sections': [{'title': 'قسم', 'speaker': 'ليلى حسن', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظات سرية عن العرض.'},
                {'id': 'one', 'type': 'statement', 'text': 'واحد',
                 'notes': 'ملاحظة قصيرة للأول.'},
                {'id': 'two', 'type': 'statement', 'text': 'اثنان',
                 'notes': 'ملاحظة قصيرة للثاني.'},
                {'id': 'three', 'type': 'statement', 'text': 'ثلاثة',
                 'notes': 'ملاحظة قصيرة للثالث.'},
            ]}],
        }
        with helpers.built(deck_def) as html, helpers.opened(html) as deck:
            page = deck.page
            main_font = page.evaluate(
                "getComputedStyle(document.querySelector('.slide')).fontFamily")
            pop = open_presenter(page, errors, page.context)
            pop.wait_for_function('document.fonts.status === "loaded"', timeout=8000)
            pop.wait_for_timeout(200)
            fonts = pop.evaluate("""() => {
                const style = document.getElementById('deck-fonts');
                const preview = document.getElementById('preview').shadowRoot;
                return {
                    deck: style ? style.textContent : '',
                    preview: preview.querySelector('style').textContent.includes('@font-face'),
                    notes: getComputedStyle(document.getElementById('notes')).fontFamily,
                    body: getComputedStyle(document.body).fontFamily,
                    loaded: [...document.fonts].filter(f => f.status === 'loaded')
                        .map(f => f.family)
                };
            }""")
            self.assertIn('@font-face', fonts['deck'])
            self.assertTrue(fonts['preview'])
            self.assertEqual(fonts['notes'], main_font)
            self.assertEqual(fonts['body'], main_font)
            self.assertTrue(any('Kit' in name for name in fonts['loaded']), fonts['loaded'])
            cdp = pop.context.new_cdp_session(pop)
            cdp.send('DOM.enable')
            cdp.send('CSS.enable')
            doc = cdp.send('DOM.getDocument')
            node = cdp.send('DOM.querySelector', {
                'nodeId': doc['root']['nodeId'], 'selector': '#notes'})
            platform = cdp.send('CSS.getPlatformFontsForNode', {
                'nodeId': node['nodeId']})
            self.assertTrue(any(f.get('isCustomFont') for f in platform['fonts']),
                            platform)

            # Arabic layout physical keys: B works, E hints, G opens the jump list.
            page.evaluate("""() => {
                window.__codes = [];
                window.addEventListener('keydown', e => window.__codes.push(e.code), true);
            }""")
            press_event(pop, 'ح', 'KeyB')
            pop.wait_for_timeout(250)
            self.assertTrue(page.evaluate('KIT.curtainUp()'))
            self.assertIn('KeyB', page.evaluate('window.__codes'))
            press_event(pop, 'ح', 'KeyB')
            pop.wait_for_timeout(200)
            self.assertFalse(page.evaluate('KIT.curtainUp()'))
            press_event(pop, 'ث', 'KeyE')
            pop.wait_for_timeout(100)
            self.assertTrue(pop.inner_text('#keyHint').strip())
            self.assertIn('on', pop.get_attribute('#keyHint', 'class') or '')
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            press_event(pop, '؟')
            pop.wait_for_timeout(100)
            self.assertTrue(pop.inner_text('#keyHint').strip())
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            press_event(pop, 'ل', 'KeyG')
            pop.wait_for_timeout(120)
            self.assertTrue(pop.is_visible('#jumpPanel'))
            # Arabic-Indic and Persian digits both count as 0-9 in the jump list.
            for digit in ('٤', '۴'):
                pop.fill('#jumpInput', digit)
                pop.wait_for_timeout(100)
                self.assertEqual(pop.locator('.jump-row').count(), 1, digit)
                self.assertIn('ثلاثة', pop.inner_text('.jump-row'))
            pop.keyboard.press('Enter')
            wait_at(page, 'three')
            self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
