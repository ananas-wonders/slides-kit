import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
ART = """
KIT_ART.optionDot = (w, h) => '<svg width="' + w + '" height="' + h + '" viewBox="0 0 100 100">'
  + '<circle cx="50" cy="50" r="34" fill="var(--hi)"/>'
  + '<rect x="20" y="20" width="60" height="60" fill="none" stroke="var(--ink)" stroke-width="4"/></svg>';
"""


def deck_with(*slides, fast=True, **extra):
    slides = [dict(slide, pace=1) if fast else dict(slide) for slide in slides]
    deck = {
        'title': 'Quiz and vote',
        'sections': [
            {'title': 'One', 'slides': slides},
            {'title': 'Two', 'slides': [{'id': 'end', 'type': 'thanks', 'title': 'End'}]},
        ],
    }
    deck.update(extra)
    return deck


def vote_slide(sid='vote', options=('Alpha', 'Beta', 'Gamma'), **fields):
    slide = {'id': sid, 'type': 'vote', 'title': 'Which one?', 'options': list(options),
             'verdict': 'The verdict text.'}
    slide.update(fields)
    return slide


def quiz_slide(sid='quiz', options=('One', 'Two', 'Three'), answer=1, **fields):
    slide = {'id': sid, 'type': 'quiz', 'question': 'Which one is right?',
             'options': list(options), 'answer': answer, 'why': 'Because it is.'}
    slide.update(fields)
    return slide


def show(deck, sid, full=False):
    idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', sid)
    if idx < 0:
        raise AssertionError(f'no slide {sid!r}')
    deck.page.evaluate('([i, f]) => KIT.show(i, {full: f})', [idx, full])
    deck.page.wait_for_timeout(40)


def settle(deck, timeout=8000):
    deck.page.wait_for_function('!KIT.state().playing', timeout=timeout)
    deck.page.wait_for_timeout(60)


def number(text):
    clean = str(text).translate(DIGITS).replace('%', '').replace('٪', '').strip()
    if not clean:
        return None
    return float(clean.replace(',', '').replace('\u066c', ''))


def counts(deck):
    return [number(e.inner_text()) for e in deck.page.locator('.slide.on .tal .cnt').all()]


def pcts(deck):
    return [number(e.inner_text()) for e in
            deck.page.locator('.slide.on .vo .bar b.pct').all()]


def type_count(deck, k, value):
    field = deck.page.locator('.slide.on .tal .cnt').nth(k)
    field.click()
    deck.page.keyboard.type(str(value))
    deck.page.keyboard.press('Escape')



def note_clashes(page):
    return page.evaluate("""() => {
      const note = document.querySelector('.slide.on .vnote');
      const tl = document.getElementById('tl');
      if (!note || !note.textContent.trim() || !tl
          || getComputedStyle(tl).visibility === 'hidden') return [];
      const a = note.getBoundingClientRect();
      return [...tl.querySelectorAll('li, .cnt')].filter(e => {
        const b = e.getBoundingClientRect();
        return a.left < b.right - 2 && b.left < a.right - 2
          && a.top < b.bottom - 2 && b.top < a.bottom - 2;
      }).map(e => e.textContent.trim());
    }""")

def inside_slide(deck, extra=''):
    selector = ('.slide.on .vo, .slide.on .opts > li, .slide.on .cd, '
                '.slide.on .vnote, .slide.on .h, .slide.on .ans' + extra)
    return deck.page.evaluate("""(sel) => {
      const slide = document.querySelector('.slide.on').getBoundingClientRect();
      const boxes = [...document.querySelectorAll(sel)].filter(e =>
        e.textContent.trim() || e.matches('.vo, .opts > li, .cd, .h'));
      return boxes.map(e => {
        const r = e.getBoundingClientRect();
        return {tag: e.tagName, cls: String(e.className), text: e.textContent.trim().slice(0, 24),
          inside: r.width > 0 && r.height > 0 && r.left >= slide.left - 2
            && r.right <= slide.right + 2 && r.top >= slide.top - 2
            && r.bottom <= slide.bottom + 2};
      }).filter(b => !b.inside);
    }""", selector)


class VoteCountingTests(unittest.TestCase):
    def test_buttons_field_keys_repeat_and_space(self):
        deck = deck_with(vote_slide(), vote_slide('twice', options=('A', 'B')))
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            show(d, 'vote')
            settle(d)
            page = d.page
            plus = page.locator('.slide.on .tal button[data-i="0"][data-d="1"]')
            minus = page.locator('.slide.on .tal button[data-i="0"][data-d="-1"]')
            plus.click()
            plus.click()
            minus.click()
            self.assertEqual(counts(d), [1, 0, 0])
            for key in ('1', '2', '3'):
                page.keyboard.press(key)
            self.assertEqual(counts(d), [2, 1, 1])
            page.keyboard.press('Shift+2')
            self.assertEqual(counts(d), [2, 0, 1])
            page.evaluate("""() => {
              window.dispatchEvent(new KeyboardEvent('keydown',
                {key: '3', code: 'Digit3', bubbles: true}));
              for (let i = 0; i < 3; i++) window.dispatchEvent(new KeyboardEvent('keydown',
                {key: '3', code: 'Digit3', repeat: true, bubbles: true}));
            }""")
            self.assertEqual(counts(d), [2, 0, 5])
            self.assertEqual(d.state()['id'], 'vote')
            type_count(d, 1, 30)
            self.assertEqual(counts(d), [2, 30, 5])
            self.assertIn('30', page.locator('.slide.on .tal .cnt').nth(1).inner_text()
                          .translate(DIGITS))
            page.locator('.slide.on .tal .cnt').nth(2).click()
            page.keyboard.type('7')
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            self.assertEqual(counts(d), [2, 30, 7])
            self.assertEqual(sum(pcts(d)), 100)
            show(d, 'twice')
            settle(d)
            plus = page.locator('.slide.on .tal button[data-i="0"][data-d="1"]')
            plus.focus()
            page.keyboard.press('Enter')
            self.assertEqual(counts(d), [1, 0])
            self.assertTrue(page.evaluate(
                "document.activeElement && document.activeElement.tagName === 'BUTTON'"))
            self.assertEqual(d.state()['id'], 'twice')
            self.assertFalse(d.state()['rev'])
            page.keyboard.press('Enter')
            self.assertEqual(counts(d), [2, 0])
            page.keyboard.press('PageDown')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            self.assertEqual(counts(d), [2, 0])
            self.assertEqual(page.locator('.slide.on .tal:visible').count(), 0,
                             'counters must not appear on a finished vote')
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertFalse(d.state()['rev'])
            self.assertGreater(page.locator('.slide.on .tal:visible').count(), 0)
            plus = page.locator('.slide.on .tal button[data-i="1"][data-d="1"]')
            plus.click()
            self.assertEqual(counts(d), [2, 1])
            self.assertEqual(d.errors, [])


class VoteResultTests(unittest.TestCase):
    def test_percentages_tie_winner_no_votes_example_and_back(self):
        words = {'tie': 'Dead heat', 'novotes': 'Nobody voted', 'example': 'Sample only'}
        deck = deck_with(
            vote_slide(),
            vote_slide('empty', options=('Yes', 'No')),
            vote_slide('example', options=('Red', 'Blue'), example=[14, 6]),
            words=words)
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            show(d, 'vote')
            settle(d)
            for key in ('1', '2', '3'):
                page.keyboard.press(key)
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(pcts(d), [34, 33, 33])
            self.assertEqual(sum(pcts(d)), 100)
            self.assertFalse(page.evaluate(
                "[...document.querySelectorAll('.slide.on .vo')]"
                ".some(e => e.classList.contains('win'))"))
            self.assertTrue(page.evaluate(
                "document.querySelector('.slide.on').classList.contains('tie')"))
            self.assertIn('Dead heat', page.inner_text('.slide.on .vnote'))
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertFalse(d.state()['rev'])
            self.assertEqual(counts(d), [1, 1, 1])
            page.keyboard.press('2')
            page.keyboard.press('2')
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(pcts(d), [20, 60, 20])
            self.assertEqual(page.evaluate(
                "[...document.querySelectorAll('.slide.on .vo')]"
                ".map(e => e.classList.contains('win'))"), [False, True, False])
            self.assertNotIn('Dead heat', page.inner_text('.slide.on .vnote'))
            self.assertFalse(page.evaluate(
                "document.querySelector('.slide.on').classList.contains('tie')"))
            show(d, 'empty')
            settle(d)
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(pcts(d), [None, None])
            self.assertIn('Nobody voted', page.inner_text('.slide.on .vnote'))
            self.assertTrue(page.evaluate(
                "document.querySelector('.slide.on').classList.contains('novotes')"))
            self.assertTrue(page.locator('.slide.on .verdict').is_visible())
            show(d, 'example')
            settle(d)
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(pcts(d), [70, 30])
            self.assertIn('Sample only', page.inner_text('.slide.on .vnote'))
            self.assertTrue(page.evaluate(
                "document.querySelector('.slide.on').classList.contains('ex')"))
            self.assertEqual(d.errors, [])

    def test_back_returns_to_counting_then_leaves_and_leaving_resets(self):
        deck = deck_with(quiz_slide('first'), vote_slide(options=('A', 'B')))
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            show(d, 'vote')
            settle(d)
            page.keyboard.press('1')
            page.keyboard.press('1')
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertFalse(d.state()['rev'])
            self.assertEqual(d.state()['id'], 'vote')
            self.assertEqual(counts(d), [2, 0])
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertEqual(d.state()['id'], 'first')
            show(d, 'vote')
            settle(d)
            self.assertEqual(counts(d), [0, 0])
            self.assertEqual(pcts(d), [None, None])
            self.assertFalse(d.state()['rev'])
            show(d, 'vote', full=True)
            self.assertTrue(d.state()['rev'])
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertFalse(d.state()['rev'])
            self.assertEqual(d.state()['id'], 'vote')
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(60)
            self.assertEqual(d.state()['id'], 'first')
            self.assertEqual(d.errors, [])

class QuizClockTests(unittest.TestCase):
    def test_clock_waits_pauses_keyboard_and_stops_at_zero(self):
        deck = deck_with(
            quiz_slide('timed', seconds=6),
            quiz_slide('quick', options=('A', 'B'), answer=0, seconds=1),
            quiz_slide('off', options=('A', 'B'), answer=0, seconds=0), fast=False)
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html) as d:
            page = d.page
            show(d, 'timed')
            self.assertEqual(page.inner_text('.slide.on .cd b'), '6')
            self.assertNotIn('in', page.evaluate(
                "document.querySelector('.slide.on .opts .fx').className"))
            page.wait_for_timeout(450)
            self.assertEqual(page.inner_text('.slide.on .cd b'), '6')
            settle(d)
            page.wait_for_timeout(1200)
            self.assertLess(number(page.inner_text('.slide.on .cd b')), 6)
            before = page.inner_text('.slide.on .cd b')
            clock = page.locator('.slide.on .cd')
            clock.click()
            self.assertIn('paused', clock.get_attribute('class'))
            self.assertEqual(clock.get_attribute('aria-pressed'), 'true')
            page.wait_for_timeout(1200)
            self.assertEqual(page.inner_text('.slide.on .cd b'), before)
            self.assertEqual(d.state()['id'], 'timed')
            self.assertFalse(d.state()['rev'])
            clock.click()
            page.wait_for_timeout(1200)
            self.assertLess(number(page.inner_text('.slide.on .cd b')), number(before))
            self.assertFalse(d.state()['rev'])
            clock.focus()
            page.keyboard.press('Enter')
            self.assertIn('paused', clock.get_attribute('class'))
            self.assertTrue(page.evaluate(
                "document.activeElement === document.querySelector('.slide.on .cd')"))
            self.assertEqual(d.state()['id'], 'timed')
            self.assertFalse(d.state()['rev'])
            page.keyboard.press('Enter')
            page.wait_for_timeout(100)
            self.assertNotIn('paused', clock.get_attribute('class'))
            self.assertEqual(d.state()['id'], 'timed')
            self.assertFalse(d.state()['rev'])
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('PageDown')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            show(d, 'quick')
            settle(d)
            page.wait_for_function("document.querySelector('.slide.on .cd b')"
                                   ".textContent === '0'", timeout=5000)
            self.assertFalse(d.state()['rev'])
            self.assertTrue(page.locator('.slide.on .ans').evaluate('e => e.hidden'))
            page.wait_for_timeout(500)
            self.assertFalse(d.state()['rev'])
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            show(d, 'off')
            settle(d)
            self.assertEqual(page.locator('.slide.on .cd').count(), 0)
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertTrue(d.state()['rev'])
            self.assertEqual(d.errors, [])


class QuizRevealTests(unittest.TestCase):
    def test_letters_answer_word_marks_hidden_and_question_visible(self):
        words = {'answer': 'Correct pick', 'letters': 'WXYZ'}
        deck = deck_with(quiz_slide(options=('One', 'Two', 'Three', 'Four'), answer=2,
                                    seconds=0), words=words)
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            show(d, 'quiz')
            settle(d)
            self.assertEqual(page.evaluate(
                "[...document.querySelectorAll('.slide.on .opts .k')]"
                ".map(e => e.textContent)"), ['W', 'X', 'Y', 'Z'])
            self.assertFalse(page.locator('.slide.on .ans').is_visible())
            self.assertTrue(page.locator('.slide.on .ans').evaluate('e => e.hidden'))
            self.assertEqual(page.evaluate(
                "[...document.querySelectorAll('.slide.on .opts .mark')]"
                ".map(e => e.hidden)"), [True, True, True, True])
            self.assertEqual(d.state()['says'], 'show the answer')
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertNotEqual(d.state()['says'], 'show the answer')
            self.assertTrue(page.locator('.slide.on .ans').is_visible())
            self.assertFalse(page.locator('.slide.on .ans').evaluate('e => e.hidden'))
            marks = page.evaluate("[...document.querySelectorAll('.slide.on .opts .mark')]"
                                  ".map(e => ({h: e.hidden, t: e.textContent.trim()}))")
            self.assertFalse(any(m['h'] for m in marks))
            self.assertIn('Correct pick', marks[2]['t'])
            self.assertIn('✓', marks[2]['t'])
            for j in (0, 1, 3):
                self.assertIn('✕', marks[j]['t'])
            vis = page.evaluate("(() => { const e = document.querySelector('.slide.on .h');"
                                "const r = e.getBoundingClientRect();"
                                "return {v: getComputedStyle(e).visibility, w: r.width,"
                                " h: r.height}; })()")
            self.assertNotEqual(vis['v'], 'hidden')
            self.assertGreater(vis['w'], 100)
            self.assertGreater(vis['h'], 40)
            self.assertIn('Because it is.', page.inner_text('.slide.on .ans'))
            self.assertEqual(d.errors, [])


class VoteStylesTests(unittest.TestCase):
    def _check_vote_share(self, d, style, a, b):
        page = d.page
        page.evaluate("([a, b]) => {"
                      "const fs = [...document.querySelectorAll('.slide.on .tal .cnt')];"
                      "fs.forEach((f, k) => { f.textContent = String(k ? b : a);"
                      "f.dispatchEvent(new InputEvent('input', {bubbles: true})); }); }",
                      [a, b])
        if not d.state()['rev']:
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
        if a:
            self.assertEqual(sum(pcts(d)), 100, f'{style} {a}/{b}: {pcts(d)}')
        fits = page.evaluate("""() => [...document.querySelectorAll('.slide.on .vo')]
          .map(vo => {
            const label = vo.querySelector('.bar b.pct');
            const fill = vo.querySelector('.bar i');
            const ghost = fill.cloneNode(false);
            ghost.style.transition = 'none';
            ghost.style.animation = 'none';
            fill.parentElement.append(ghost);
            const f = ghost.getBoundingClientRect();
            const l = label.getBoundingClientRect();
            ghost.remove();
            const w = Math.min(f.right, l.right) - Math.max(f.left, l.left);
            const h = Math.min(f.bottom, l.bottom) - Math.max(f.top, l.top);
            return {on: label.classList.contains('on-fill'), hit: w > 1 && h > 1};
          })""")
        for item in fits:
            self.assertEqual(item['on'], item['hit'], f'{style} {a}/{b}: {fits}')
        if a == 0:
            self.assertEqual(pcts(d), [None, None])
            self.assertIn('No votes counted', page.inner_text('.slide.on .vnote'))
        if a == 100:
            self.assertEqual(pcts(d), [100, 0])
            self.assertTrue(page.evaluate(
                "document.querySelector('.slide.on .vo').classList.contains('win')"))
        if a == 50:
            self.assertFalse(page.evaluate(
                "document.querySelector('.slide.on .vo').classList.contains('win')"))
        bad = inside_slide(d, ', .slide.on .bar b')
        self.assertEqual(bad, [], f'{style} {a}/{b}: outside slide {bad}')
        return any(item['on'] for item in fits)

    def test_all_styles_shares_options_art_and_rtl(self):
        art_options = [{'head': 'One', 'art': 'optionDot'}, {'head': 'Two'},
                       {'head': 'Three', 'art': 'optionDot'}]
        ltr = deck_with(
            vote_slide('vshare', options=('A', 'B')),
            vote_slide('v3', options=art_options, example=[5, 5, 5]),
            vote_slide('v4', options=('A', 'B', 'C', 'D')),
            quiz_slide('q2', options=('A', 'B'), answer=0, seconds=0),
            quiz_slide('q3', options=('A', 'B', 'C'), answer=2, seconds=0),
            quiz_slide('q4', options=('A', 'B', 'C', 'D'), answer=1, seconds=0))
        rtl = deck_with(
            vote_slide('v2', options=('أ', 'ب'), example=[1, 3]),
            vote_slide('v3', options=('أول', 'ثاني', 'ثالث'), example=[2, 2, 1]),
            vote_slide('v4', options=('١', '٢', '٣', '٤'), example=[4, 3, 2, 1]),
            quiz_slide('q2', options=('أ', 'ب'), answer=1, seconds=0),
            quiz_slide('q3', options=('أ', 'ب', 'ج'), answer=0, seconds=0),
            quiz_slide('q4', options=('أ', 'ب', 'ج', 'د'), answer=3, seconds=0),
            lang='ar', dir='rtl', locale='ar-EG')
        any_on_fill = False
        for style in STYLES:
            with self.subTest(style=style, dir='ltr'):
                with helpers.built(ltr, style=style, files={'custom.js': ART}) as html, \
                        helpers.opened(html, reduce_motion=True) as d:
                    page = d.page
                    show(d, 'vshare')
                    settle(d)
                    for a, b in ((0, 0), (50, 50), (95, 5), (100, 0)):
                        any_on_fill = self._check_vote_share(d, style, a, b) or any_on_fill
                    show(d, 'v3')
                    settle(d)
                    self.assertEqual(page.locator('.slide.on .vo').count(), 3)
                    self.assertEqual(page.locator('.slide.on .va').count(), 2)
                    widths = page.evaluate(
                        "[...document.querySelectorAll('.slide.on .va')].map(e => e.clientWidth)")
                    if any(widths):
                        self.assertEqual(page.locator('.slide.on .va svg').count(), 2)
                    page.keyboard.press('Space')
                    page.wait_for_timeout(100)
                    self.assertEqual(sum(pcts(d)), 100)
                    self.assertIn('Example votes', page.inner_text('.slide.on .vnote'))
                    self.assertIn('Tie', page.inner_text('.slide.on .vnote'))
                    self.assertFalse(page.evaluate(
                        "[...document.querySelectorAll('.slide.on .vo')]"
                        ".some(e => e.classList.contains('win'))"))
                    self.assertEqual(inside_slide(d), [], f'{style} v3')
                    self.assertEqual(note_clashes(page), [], f'{style} v3 vote note')
                    show(d, 'v4')
                    settle(d)
                    self.assertEqual(page.locator('.slide.on .vo').count(), 4)
                    page.keyboard.press('Space')
                    page.wait_for_timeout(100)
                    self.assertEqual(pcts(d), [None, None, None, None])
                    self.assertIn('No votes counted', page.inner_text('.slide.on .vnote'))
                    self.assertTrue(page.locator('.slide.on .verdict').is_visible())
                    self.assertEqual(inside_slide(d), [], f'{style} v4')
                    self.assertEqual(note_clashes(page), [], f'{style} v4 vote note')
                    for sid, n in (('q2', 2), ('q3', 3), ('q4', 4)):
                        show(d, sid)
                        settle(d)
                        self.assertEqual(page.locator('.slide.on .opts li').count(), n)
                        self.assertEqual(page.locator('.slide.on .opts .k').all_inner_texts(),
                                         list('ABCD'[:n]))
                        self.assertEqual(page.evaluate(
                            "[...document.querySelectorAll('.slide.on .opts .mark')]"
                            ".every(e => e.hidden)"), True)
                        page.keyboard.press('Space')
                        page.wait_for_timeout(80)
                        self.assertTrue(page.locator('.slide.on .ans').is_visible())
                        self.assertTrue(page.locator('.slide.on .opts .ok .mark')
                                        .is_visible())
                        self.assertEqual(page.evaluate(
                            "getComputedStyle(document.querySelector('.slide.on .h'))"
                            ".visibility"), 'visible')
                        self.assertEqual(inside_slide(d), [], f'{style} {sid}')
                    self.assertEqual(d.errors, [], f'{style}: {d.errors}')
            with self.subTest(style=style, dir='rtl'):
                with helpers.built(rtl, style=style) as html, \
                        helpers.opened(html, reduce_motion=True) as d:
                    page = d.page
                    self.assertEqual(page.evaluate('document.documentElement.dir'), 'rtl')
                    for sid, n in (('v2', 2), ('v4', 4)):
                        show(d, sid)
                        settle(d)
                        self.assertEqual(page.locator('.slide.on .vo').count(), n)
                        page.keyboard.press('Space')
                        page.wait_for_timeout(80)
                        self.assertEqual(len(pcts(d)), n)
                        self.assertEqual(sum(pcts(d)), 100, f'{style} rtl {sid}')
                        self.assertEqual(inside_slide(d), [], f'{style} rtl {sid}')
                        self.assertEqual(note_clashes(page), [], f'{style} rtl {sid} vote note')
                    show(d, 'v3')
                    settle(d)
                    page.keyboard.press('1')
                    page.keyboard.press('1')
                    page.keyboard.press('3')
                    page.keyboard.press('Shift+3')
                    page.keyboard.press('Space')
                    page.wait_for_timeout(100)
                    self.assertEqual(sum(pcts(d)), 100)
                    self.assertTrue(page.evaluate(
                        "document.querySelector('.slide.on .vo').classList.contains('win')"))
                    page.keyboard.press('ArrowRight')
                    page.wait_for_timeout(60)
                    self.assertFalse(d.state()['rev'])
                    self.assertEqual(counts(d), [2, 0, 0])
                    self.assertEqual(inside_slide(d), [], f'{style} rtl v3')
                    for sid, n in (('q2', 2), ('q3', 3), ('q4', 4)):
                        show(d, sid)
                        settle(d)
                        self.assertEqual(page.locator('.slide.on .opts .k').all_inner_texts(),
                                         list('أبجد'[:n]))
                        page.keyboard.press('Space')
                        page.wait_for_timeout(80)
                        self.assertIn('✓', page.locator('.slide.on .opts .ok .mark')
                                      .text_content())
                        self.assertEqual(inside_slide(d), [], f'{style} rtl {sid}')
                    self.assertEqual(d.errors, [], f'{style} rtl: {d.errors}')
        self.assertTrue(any_on_fill, 'no style ever marked a percentage on-fill')


if __name__ == '__main__':
    unittest.main()
