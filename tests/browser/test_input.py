"""Browser checks for the input lane: panel, keys, fields, clicks, touch, help, jump, curtain."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

FORM_HTML = (
    '<div id="livebox" data-live>live area</div>' 
    '<a id="lnk" href="#keep" onclick="event.preventDefault();window.__link=(window.__link||0)+1">link</a>' 
    '<input id="q" data-live><textarea id="t"></textarea>' 
    '<div id="ed" contenteditable="true">edit</div>' 
    '<button id="opener">Open</button>' 
    '<button id="counter" onclick="this.dataset.n=(+(this.dataset.n||0)+1)">Count</button>'
)

DECK = {
    'title': 'Input deck',
    'sections': [
        {'title': 'One', 'short': '1', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Start', 'notes': 'SECRET NOTE ONE'},
            {'id': 'form', 'type': 'custom', 'title': 'Form', 'html': FORM_HTML,
             'notes': 'SECRET NOTE FORM'},
            {'id': 'second', 'type': 'statement', 'text': 'Second slide', 'notes': 'SECRET NOTE TWO'},
            {'id': 'optional', 'type': 'statement', 'text': 'Optional slide', 'optional': True},
        ]},
        {'title': 'Two', 'speaker': 'Sam', 'slides': [
            {'id': 'third', 'type': 'statement', 'text': 'Third slide'},
            {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'Count',
             'x': {'label': 'Members', 'min': 0, 'max': 100, 'start': 50, 'end': 80, 'step': 10},
             'series': [{'name': 'Money', 'expr': '2*x', 'hi': True}],
             'say': 'With {x} members: {a}'},
            {'id': 'quiz', 'type': 'quiz', 'title': 'Quiz', 'question': 'Pick one',
             'options': ['A', 'B'], 'answer': 1, 'why': 'Because', 'seconds': 10},
            {'id': 'fourth', 'type': 'statement', 'text': 'Fourth slide'},
        ]},
    ],
    'backup': [
        {'id': 'backup1', 'type': 'statement', 'text': 'Backup one', 'notes': 'SECRET BACKUP'},
        {'id': 'backup2', 'type': 'statement', 'text': 'Backup two'},
    ],
}


def settled(deck):
    deck.page.wait_for_function('!KIT.state().playing', timeout=10000)


def slide_id(deck, ident):
    return deck.page.evaluate('(id) => { const i = KIT.els.findIndex(e => e.id === id); return i; }', ident)


def go(deck, ident):
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', slide_id(deck, ident))
    deck.page.wait_for_timeout(60)


class PanelTests(unittest.TestCase):
    def test_panel_focus_keys_and_no_notes(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            page.evaluate('document.getElementById("opener").focus()')
            page.evaluate("""KIT.openPanel('demo',
                '<h2 id="ph">Edit</h2><button data-close>Close</button><button id="b2">B</button>')""")
            self.assertTrue(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(page.evaluate('document.activeElement.id'), 'panel')
            self.assertNotIn('SECRET', page.inner_text('#panel'))
            before = deck.state()['i']
            for k in ('Space', 'ArrowRight', 'b', 'PageDown'):
                page.keyboard.press(k)
            self.assertEqual(deck.state()['i'], before)
            self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            page.keyboard.press('Tab')
            inside = "document.getElementById('panel').contains(document.activeElement)"
            self.assertTrue(page.evaluate(inside))
            for _ in range(5):
                page.keyboard.press('Tab')
                self.assertTrue(page.evaluate(inside))
            page.keyboard.press('Escape')
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(page.evaluate('document.activeElement.id'), 'opener')
            self.assertEqual(deck.errors, [])

    def test_panel_input_focus_and_click_close_and_talk_keys_resume(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'cover')
            page.evaluate("KIT.openPanel('demo', '<input id=\"ed1\"><button data-close>Close</button>')")
            self.assertEqual(page.evaluate('document.activeElement.id'), 'ed1')
            page.keyboard.type('b r')
            page.keyboard.press('Escape')
            self.assertEqual(deck.state()['i'], 0)
            self.assertNotEqual(page.evaluate('document.activeElement.id'), 'ed1')
            self.assertTrue(page.evaluate('KIT.panelOpen()'))
            page.click('#panel [data-close]')
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            page.keyboard.press('Space')
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], 1)


class FieldTests(unittest.TestCase):
    def test_typing_in_fields_stays_in_field(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            for sel, text in (('#q', 'ab cd'), ('#t', 'b p r n f'), ('#ed', 'ab cd')):
                page.click(sel)
                page.keyboard.type(text)
                page.keyboard.press('ArrowRight')
                page.keyboard.press('ArrowLeft')
                self.assertEqual(deck.state()['i'], slide_id(deck, 'form'))
                got = page.evaluate('(sel) => sel === "#ed" ? document.querySelector("#ed").textContent'
                                    ' : document.querySelector(sel).value', sel)
                self.assertIn(text, got)
            page.click('#q')
            page.keyboard.press('Escape')
            self.assertNotEqual(page.evaluate('document.activeElement.id'), 'q')
            self.assertEqual(deck.state()['i'], slide_id(deck, 'form'))
            self.assertEqual(deck.errors, [])

    def test_escape_leaves_contenteditable(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            page.click('#ed')
            page.keyboard.press('Escape')
            self.assertTrue(page.evaluate("document.activeElement.id !== 'ed'"))
            page.keyboard.press('Space')
            page.wait_for_timeout(50)
            self.assertNotEqual(deck.state()['i'], slide_id(deck, 'form'))


class KeyTests(unittest.TestCase):
    def test_black_backup_and_n(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            form = slide_id(deck, 'form')
            page.keyboard.press('n')
            self.assertEqual(deck.state()['i'], form)
            self.assertFalse(page.evaluate("!!document.querySelector('#note.on')"))
            page.keyboard.press('b')
            self.assertTrue(page.evaluate("!!document.querySelector('#curtain.on')"))
            self.assertEqual(deck.state()['i'], form)
            page.keyboard.press('.')
            page.wait_for_timeout(50)
            self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            page.keyboard.press('x')
            self.assertEqual(deck.state()['i'], slide_id(deck, 'backup1'))
            page.keyboard.press('x')
            self.assertEqual(deck.state()['i'], form)
            self.assertEqual(deck.errors, [])

    def test_repeat_does_not_move(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'cover')
            page.evaluate("""() => { for (let k = 0; k < 4; k++)
                dispatchEvent(new KeyboardEvent('keydown',
                  {key: 'ArrowRight', repeat: true, bubbles: true, cancelable: true})); }""")
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], 0)

    def test_f5_and_escape_do_not_reload_or_move(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('window.__alive = 1')
            go(deck, 'cover')
            page.keyboard.press('F5')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate('window.__alive'), 1)
            page.keyboard.press('Escape')
            self.assertEqual(deck.state()['i'], 0)
            page.keyboard.press('Home')
            self.assertEqual(deck.state()['i'], 0)
            page.keyboard.press('End')
            self.assertEqual(deck.state()['i'], slide_id(deck, 'fourth'))

    def test_rtl_pagedown_is_always_next(self):
        rtl = {**DECK, 'dir': 'rtl'}
        with helpers.built(rtl) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('PageDown')
            page.wait_for_timeout(50)
            self.assertNotEqual(deck.state()['i'], 0)
            page.keyboard.press('PageUp')
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], 0)
            go(deck, 'cover')
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(50)
            third = deck.state()['i']
            self.assertNotEqual(third, 0)
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], 0)
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(50)
            page.keyboard.press('PageUp')
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], 0)

    def test_no_backup_and_no_slider_keys_not_in_help(self):
        one = {
            'title': 'Small', 'sections': [{'title': 'One', 'slides': [
                {'id': 'a', 'type': 'statement', 'text': 'A'},
                {'id': 'b', 'type': 'statement', 'text': 'B'},
            ]}],
        }
        with helpers.built(one) as html, helpers.opened(html) as deck:
            deck.page.keyboard.press('?')
            text = deck.page.inner_text('#panel')
            self.assertNotIn('Backup', text)
            self.assertNotIn('Value up', text)
            self.assertNotIn('SECRET', text)


class ClickTouchTests(unittest.TestCase):
    def test_back_zone_measured_on_slide(self):
        with helpers.built(DECK) as html, helpers.opened(html, viewport=(2560, 1080)) as deck:
            page = deck.page
            go(deck, 'second')
            rect = page.evaluate("""(() => { const r = document.getElementById('stage')
                .getBoundingClientRect(); return {l:r.left,w:r.width,t:r.top,h:r.height}; })()""")
            self.assertGreater(rect['l'], 100)
            page.mouse.click(50, 540)
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))
            page.mouse.click(rect['l'] + rect['w'] * .08, rect['t'] + rect['h'] * .5)
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'form'))
            page.mouse.click(rect['l'] + rect['w'] * .92, rect['t'] + rect['h'] * .5)
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))

    def test_timeline_opens_section_never_next(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            items = page.locator('#tl ol li')
            count = items.count()
            self.assertGreaterEqual(count, 2)
            items.nth(1).click()
            page.wait_for_timeout(50)
            idx = deck.state()['i']
            self.assertEqual(deck.page.evaluate('(i) => KIT.L[i].k', idx), 1)
            page.mouse.click(*page.evaluate("""(() => { const r = document.querySelector('#tl .rail')
                .getBoundingClientRect(); return [r.left + r.width * .5, r.top + r.height * .5]; })()"""))
            page.wait_for_timeout(50)
            self.assertEqual(deck.state()['i'], idx)

    def test_live_parts_links_fields_buttons_keep_clicks(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            form = slide_id(deck, 'form')
            page.click('#livebox')
            self.assertEqual(deck.state()['i'], form)
            page.click('#lnk')
            self.assertEqual(page.evaluate('window.__link'), 1)
            self.assertEqual(deck.state()['i'], form)
            page.click('#counter')
            self.assertEqual(page.evaluate("document.getElementById('counter').dataset.n"), '1')
            self.assertEqual(deck.state()['i'], form)
            self.assertNotEqual(page.evaluate('document.activeElement.id'), 'counter')
            page.click('#q')
            page.keyboard.type('x')
            self.assertEqual(page.evaluate("document.getElementById('q').value"), 'x')
            self.assertEqual(deck.state()['i'], form)
            page.click('#ed')
            page.keyboard.type('!')
            self.assertEqual(page.evaluate("document.getElementById('ed').textContent"), 'edit!')
            self.assertEqual(deck.state()['i'], form)
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))

    def test_drag_selection_is_not_click(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'second')
            page.mouse.move(900, 400)
            page.mouse.down()
            page.mouse.move(1400, 400, steps=8)
            page.mouse.up()
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))

    def test_touch_swipe_live_part_and_two_fingers(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        with helpers.built(DECK) as html:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                context = browser.new_context(
                    viewport={'width': 1920, 'height': 1080}, has_touch=True)
                page = context.new_page()
                page.goto(Path(html).resolve().as_uri())
                page.wait_for_function('document.documentElement.dataset.ready')
                page.wait_for_timeout(100)
                cdp = context.new_cdp_session(page)

                def touch(kind, pts):
                    cdp.send('Input.dispatchTouchEvent', {
                        'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in pts]})

                def go_(ident):
                    page.evaluate('(i) => KIT.show(i, {full: true})',
                                  page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', ident))

                go_('second')
                page.wait_for_timeout(500)
                before = page.evaluate('KIT.state().i')
                touch('touchStart', [(1300, 500)])
                touch('touchMove', [(800, 500)])
                touch('touchEnd', [])
                page.wait_for_timeout(100)
                self.assertNotEqual(page.evaluate('KIT.state().i'), before)
                go_('form')
                page.wait_for_timeout(500)
                form = page.evaluate('KIT.state().i')
                box = page.locator('#q').bounding_box()
                x = box['x'] + box['width'] - 8
                y = box['y'] + box['height'] / 2
                touch('touchStart', [(x, y)])
                touch('touchMove', [(x - 160, y)])
                touch('touchEnd', [])
                page.wait_for_timeout(100)
                self.assertEqual(page.evaluate('KIT.state().i'), form)
                touch('touchStart', [(1200, 500), (1300, 500)])
                touch('touchMove', [(700, 500), (800, 500)])
                touch('touchEnd', [])
                page.wait_for_timeout(100)
                self.assertEqual(page.evaluate('KIT.state().i'), form)
                browser.close()


class HelpTests(unittest.TestCase):
    def test_help_keys_and_clicker_without_moving(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'form')
            form = slide_id(deck, 'form')
            page.keyboard.press('?')
            self.assertTrue(page.evaluate("KIT.panelOpen()"))
            text = page.inner_text('#panel')
            self.assertIn('Press the buttons of your clicker', text)
            self.assertIn('Black screen', text)
            self.assertIn('Backup slides', text)
            self.assertNotIn('SECRET', text)
            for key, expect in (('PageDown', 'Next'), ('PageUp', 'Back'),
                                ('b', 'Black screen'), ('x', 'Backup slides'),
                                ('?', 'Closes this card')):
                if key == '?':
                    page.keyboard.press('?')
                    self.assertFalse(page.evaluate('KIT.panelOpen()'))
                    page.keyboard.press('?')
                    continue
                page.keyboard.press(key)
                result = page.inner_text('#panel .clicker-result')
                self.assertIn(expect, result, f'{key} -> {result}')
                self.assertEqual(deck.state()['i'], form)
                self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            page.keyboard.press('Space')
            self.assertIn('Next', page.inner_text('#panel .clicker-result'))
            self.assertEqual(deck.state()['i'], form)
            page.keyboard.press('Escape')
            self.assertFalse(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(deck.state()['i'], form)
            self.assertEqual(deck.errors, [])

    def test_help_uses_words_and_f5_in_clicker_test(self):
        deck_def = {**DECK, 'words': {'help': 'مساعدة', 'keyBlack': 'شاشة سوداء'}}
        with helpers.built(deck_def) as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('window.__alive = 1')
            go(deck, 'form')
            page.keyboard.press('?')
            self.assertIn('مساعدة', page.inner_text('#panel'))
            self.assertIn('شاشة سوداء', page.inner_text('#panel'))
            page.keyboard.press('F5')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate('window.__alive'), 1)
            self.assertIn('F5', page.inner_text('#panel .clicker-result'))
            self.assertEqual(deck.state()['i'], slide_id(deck, 'form'))


class JumpTests(unittest.TestCase):
    def test_jump_groups_marks_filters_and_back(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('g')
            self.assertTrue(page.evaluate("KIT.panelOpen()"))
            text = page.inner_text('#panel')
            for want in ('One', 'Two', 'Optional', 'Backup', 'Backup one', 'Backup two'):
                self.assertIn(want, text)
            self.assertNotIn('SECRET', text)
            page.keyboard.type('third')
            page.keyboard.press('Enter')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'third'))
            page.keyboard.press('g')
            page.keyboard.press('g')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'cover'))
            # number jump and back button
            page.keyboard.press('g')
            num = page.evaluate('KIT.L[KIT.els.findIndex(e => e.id === "second")].n')
            page.keyboard.type(str(num))
            page.keyboard.press('Enter')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))
            page.keyboard.press('g')
            back = page.locator('#panel [data-jump-back]')
            self.assertTrue(back.is_visible())
            cover = page.evaluate('KIT.L[KIT.els.findIndex(e => e.id === "cover")].n')
            self.assertIn(f'Back to slide {cover}', back.inner_text())
            self.assertEqual(page.evaluate('KIT.jumpBackLabel()'), back.inner_text())
            back.click()
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'cover'))
            self.assertEqual(deck.errors, [])

    def test_arrows_and_click_and_kit_jump_back(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('g')
            page.keyboard.press('ArrowDown')
            page.keyboard.press('ArrowDown')
            page.keyboard.press('Enter')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))
            self.assertTrue(page.evaluate('KIT.jumpBack()'))
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'cover'))
            page.keyboard.press('g')
            page.locator('#panel .jump-row', has_text='Third slide').click()
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'third'))

    def test_long_deck_scrolls(self):
        slides = [{'id': f's{i}', 'type': 'statement', 'text': f'Slide number {i}'} for i in range(1, 31)]
        big = {'title': 'Long', 'sections': [{'title': 'One', 'slides': slides[:15]},
                                             {'title': 'Two', 'slides': slides[15:]}]}
        with helpers.built(big) as html, helpers.opened(html) as deck:
            page = deck.page
            page.keyboard.press('g')
            info = page.evaluate("""(() => { const l = document.querySelector('#panel .jump-list');
                return {sh: l.scrollHeight, ch: l.clientHeight}; })()""")
            self.assertGreater(info['sh'], info['ch'])
            page.keyboard.press('End')
            page.keyboard.press('Enter')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['i'], deck.page.evaluate('KIT.L.length - 1'))


class CurtainTests(unittest.TestCase):
    def test_black_keeps_slide_timers_and_first_move_reveals(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            quiz = slide_id(deck, 'quiz')
            page.evaluate('(i) => KIT.show(i)', quiz)
            page.wait_for_function("!!document.querySelector('.slide.on .cd.run')", timeout=5000)
            page.wait_for_timeout(1100)
            before = page.evaluate("() => +document.querySelector('.slide.on .cd b').textContent")
            self.assertLess(before, 10)
            page.keyboard.press('b')
            self.assertTrue(page.evaluate("!!document.querySelector('#curtain.on')"))
            page.wait_for_timeout(1300)
            during = page.evaluate("() => +document.querySelector('.slide.on .cd b').textContent")
            self.assertLess(during, before)
            self.assertEqual(deck.state()['i'], quiz)
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(50)
            self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            self.assertEqual(deck.state()['i'], quiz)
            self.assertLessEqual(page.evaluate(
                "() => +document.querySelector('.slide.on .cd b').textContent"), during)
            self.assertEqual(deck.state()['rev'], False)
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(100)
            self.assertTrue(deck.state()['rev'])
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(100)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'fourth'))
            self.assertEqual(deck.errors, [])

    def test_black_css_and_no_slide_restart(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            go(deck, 'second')
            page.evaluate("window.__slide = document.querySelector('.slide.on')")
            page.keyboard.press('b')
            self.assertTrue(page.evaluate("!!document.querySelector('#curtain.on')"))
            self.assertEqual(page.evaluate(
                "getComputedStyle(document.getElementById('curtain')).visibility"), 'visible')
            page.keyboard.press('b')
            page.wait_for_timeout(450)
            self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            self.assertEqual(page.evaluate('window.__slide === document.querySelector(".slide.on")'), True)
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))
            page.keyboard.press('b')
            page.wait_for_timeout(50)
            page.mouse.click(960, 540)
            page.wait_for_timeout(50)
            self.assertFalse(page.evaluate("!!document.querySelector('#curtain.on')"))
            self.assertEqual(deck.state()['i'], slide_id(deck, 'second'))


class PortraitHintTests(unittest.TestCase):
    def test_phone_portrait_hint_dismiss_and_landscape(self):
        with helpers.built(DECK) as html:
            with helpers.opened(html, viewport=(390, 844)) as deck:
                page = deck.page
                self.assertTrue(page.locator('#turn-hint').is_visible())
                self.assertIn('sideways', page.inner_text('#turn-hint').lower())
                page.click('#turn-hint button')
                self.assertFalse(page.locator('#turn-hint').is_visible())
            with helpers.opened(html, viewport=(768, 1024)) as deck:
                self.assertTrue(deck.page.locator('#turn-hint').is_visible())
            with helpers.opened(html, viewport=(1920, 1080)) as deck:
                self.assertFalse(deck.page.locator('#turn-hint').is_visible())
            with helpers.opened(html, viewport=(844, 390)) as deck:
                self.assertFalse(deck.page.locator('#turn-hint').is_visible())


def _rgb(text):
    m = re.match(r'rgba?\(([^)]+)\)', text)
    return [float(x) for x in m.group(1).split(',')[:3]] if m else None


def _contrast(a, b):
    def lum(rgb):
        def f(c):
            c /= 255
            return c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
        return .2126 * f(rgb[0]) + .7152 * f(rgb[1]) + .0722 * f(rgb[2])
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


class PanelStyleTests(unittest.TestCase):
    def test_panels_fit_and_contrast_in_all_styles_ltr_and_rtl(self):
        small = {
            'title': 'Panel check',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'a', 'type': 'statement', 'text': 'One'},
                {'id': 'b', 'type': 'statement', 'text': 'Two'},
                {'id': 'c', 'type': 'statement', 'text': 'Three', 'optional': True},
            ]}],
            'backup': [{'id': 'z', 'type': 'statement', 'text': 'Backup'}],
        }
        for style in ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop'):
            with helpers.built(small, style=style) as html, helpers.opened(html) as deck:
                page = deck.page
                for direction in ('ltr', 'rtl'):
                    page.evaluate('(d) => document.documentElement.dir = d', direction)
                    for key in ('?', 'g'):
                        page.keyboard.press(key)
                        page.wait_for_timeout(80)
                        info = page.evaluate("""() => {
                          const card = document.querySelector('#panel .panel-card');
                          const r = card.getBoundingClientRect();
                          const s = document.getElementById('stage').getBoundingClientRect();
                          const cs = getComputedStyle(card);
                          const text = document.querySelector(
                            '#panel .key-what, #panel .jump-row:not(.on) .jump-title');
                          return {r:[r.left,r.top,r.right,r.bottom], s:[s.left,s.top,s.right,s.bottom],
                            bg: cs.backgroundColor, fg: getComputedStyle(text).color,
                            sw: card.scrollWidth, cw: card.clientWidth,
                            sh: card.scrollHeight, ch: card.clientHeight};
                        }""")
                        self.assertGreaterEqual(info['r'][0], info['s'][0] - 1, (style, direction, key))
                        self.assertGreaterEqual(info['r'][1], info['s'][1] - 1, (style, direction, key))
                        self.assertLessEqual(info['r'][2], info['s'][2] + 1, (style, direction, key))
                        self.assertLessEqual(info['r'][3], info['s'][3] + 1, (style, direction, key))
                        self.assertLessEqual(info['sh'], info['ch'] + 1, f'{style} panel scrolls')
                        self.assertGreaterEqual(_contrast(_rgb(info['fg']), _rgb(info['bg'])), 4.5,
                                                (style, direction, key, info))
                        page.keyboard.press('Escape')
                        page.wait_for_timeout(30)


def core_text_outside_defaults(root):
    text = (root / 'engine' / 'src' / '00-core.js').read_text(encoding='utf-8')
    start = text.index('const W = Object.assign({')
    end = text.index('}, D.words || {});', start) + len('}, D.words || {});')
    out = text[:start] + text[end:]
    for path in sorted((root / 'engine' / 'src').glob('*.js')):
        if path.name not in ('34-brand.js', '00-core.js'):
            out += '\n' + path.read_text(encoding='utf-8')
    return out


class WordKeyTests(unittest.TestCase):
    """Every word has one feature prefix, one English text, and one place it is set."""

    ROOT = Path(__file__).resolve().parents[2]
    CORE = {
        'next', 'question', 'answer', 'hands', 'example', 'thanks', 'sec',
        'tie', 'novotes', 'letters', 'edit', 'progress',
    }
    PREFIXES = ('break', 'key', 'help', 'jump', 'practice', 'presenter', 'show',
                'edit', 'vote', 'announce', 'quiz', 'read', 'chart')
    # Kept here for the reader, presenter and explore lanes, which add them together.
    CROSS_LANE = {
        'showStartBreak', 'presenterShort', 'presenterFull', 'presenterShortSaves',
        'presenterKeyElsewhere', 'presenterJump', 'chartNoValue',
        'readCopy', 'readContents', 'readShowSlides', 'readPage', 'readChartData',
        'readBackup', 'readHandout', 'readAnswer', 'readVotes', 'readLabel',
        'readValue', 'readSeries', 'readTotal', 'readTarget', 'readMarker',
        'readSlides', 'readQuote', 'readPicture', 'readSection', 'readX',
    }

    @staticmethod
    def _read_js_strings(scanner, text):
        import ast
        parts = []
        while True:
            while scanner < len(text) and text[scanner].isspace():
                scanner += 1
            assert text[scanner] == "'", text[scanner:scanner + 20]
            end = scanner + 1
            while end < len(text):
                if text[end] == '\\':
                    end += 2
                    continue
                if text[end] == "'":
                    break
                end += 1
            raw = text[scanner + 1:end]
            parts.append(ast.literal_eval("'" + raw.replace("\\'", "'") + "'")
                         if "\\'" in raw else raw.replace("\\n", "\n"))
            scanner = end + 1
            while scanner < len(text) and text[scanner].isspace():
                scanner += 1
            if scanner < len(text) and text[scanner] == '+':
                scanner += 1
                continue
            break
        return ''.join(parts), scanner

    def _defaults(self):
        text = (self.ROOT / 'engine' / 'src' / '00-core.js').read_text(encoding='utf-8')
        start = text.index('const W = Object.assign({') + len('const W = Object.assign({')
        end = text.index('}, D.words || {});', start)
        body = text[start:end]
        found, dupes = {}, []
        at = 0
        while True:
            while at < len(body) and (body[at].isspace() or body[at] == ','):
                at += 1
            if at >= len(body):
                break
            match = re.match(r'(\w+)\s*:\s*', body[at:])
            self.assertIsNotNone(match, body[at:at + 30])
            key = match.group(1)
            at += match.end()
            value, at = self._read_js_strings(at, body)
            if key in found:
                dupes.append(key)
            found[key] = value
        self.assertEqual(dupes, [], f'duplicate default keys: {dupes}')
        return found

    def test_words_json_matches_defaults_and_has_no_clash(self):
        import json
        words_path = self.ROOT / 'engine' / 'words.json'
        pairs = json.loads(words_path.read_text(encoding='utf-8'),
                           object_pairs_hook=lambda items: items)
        seen = {}
        for key, value in pairs:
            self.assertNotIn(key, seen, f'duplicate key in words.json: {key}')
            self.assertIsInstance(value, str, key)
            self.assertTrue(value.strip() or key == 'practiceListSep', key)
            seen[key] = value
        words = dict(pairs)
        self.assertEqual(self._defaults(), words)
        for key in words:
            if key in self.CORE:
                continue
            self.assertTrue(any(key.startswith(prefix) and
                                (len(key) == len(prefix) or key[len(prefix)].isupper())
                                for prefix in self.PREFIXES), f'key needs a feature prefix: {key}')
        refs = {}
        for path in sorted((self.ROOT / 'engine' / 'src').glob('*.js')):
            if path.name == '34-brand.js':
                continue
            text = path.read_text(encoding='utf-8')
            for match in re.finditer(r"\bW\.([A-Za-z_]\w*)", text):
                key = match.group(1)
                if key not in ('js', 'py', 'sql', 'toFixed'):
                    refs.setdefault(key, set()).add(path.name)
            for match in re.finditer(r"(?:inputWord|pracW)\(\s*'([A-Za-z_]\w*)'", text):
                refs.setdefault(match.group(1), set()).add(path.name)
            for match in re.finditer(r"W\[['\"]([A-Za-z_]\w*)['\"]\]", text):
                refs.setdefault(match.group(1), set()).add(path.name)
            for match in re.finditer(r"\bW\.([A-Za-z_]\w*)\s*\|\|\s*'([^']*)'", text):
                key = match.group(1)
                if not match.group(2):
                    continue
                self.assertEqual(words.get(key), match.group(2),
                                 f'{path.name} default for {key} disagrees with words.json')
            for match in re.finditer(r"inputWord\(\s*'([A-Za-z_]\w*)'\s*,\s*'([^']*)'", text):
                key = match.group(1)
                self.assertEqual(words.get(key), match.group(2),
                                 f'{path.name} default for {key} disagrees with words.json')
        missing = sorted(k for k in refs if k not in words)
        self.assertEqual(missing, [], f'used but not in words.json: {missing}')
        consumer = core_text_outside_defaults(self.ROOT)
        unused = sorted(k for k in words if k not in self.CROSS_LANE
                        and not re.search(r'\b' + re.escape(k) + r'\b', consumer))
        self.assertEqual(unused, [], f'declared but never used: {unused}')

if __name__ == '__main__':
    unittest.main()
