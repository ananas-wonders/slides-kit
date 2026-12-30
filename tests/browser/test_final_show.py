"""Final fixes for the show lane: revisit of quizzes, votes, explore and break;
no navigation path reveals an answer before it was asked; one section row in the jump panel."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def paths_deck():
    slides = [
        {'id': 'cover', 'type': 'cover', 'pace': 1},
        {'id': 'q1', 'type': 'quiz', 'question': 'Alpha question?',
         'options': ['One', 'Two'], 'answer': 1, 'why': 'Because one.', 'seconds': 20,
         'pace': 1},
        {'id': 'v1', 'type': 'vote', 'title': 'Tool vote?', 'options': ['Yes', 'No'],
         'verdict': 'Done.', 'example': [1, 2], 'pace': 1},
        {'id': 'mid', 'type': 'statement', 'text': 'Middle slide', 'pace': 1},
        {'id': 'opt', 'type': 'statement', 'text': 'Optional slide', 'optional': True,
         'pace': 1},
        {'id': 'q2', 'type': 'quiz', 'question': 'Beta question?',
         'options': ['One', 'Two'], 'answer': 0, 'why': 'Because two.', 'seconds': 20,
         'pace': 1},
        {'id': 'tail', 'type': 'statement', 'text': 'Last main', 'pace': 1},
    ]
    return {
        'title': 'Revisit deck', 'style': 'bureau', 'handover': False, 'minutes': 10,
        'sections': [{'title': 'One', 'slides': slides}],
        'backup': [
            {'id': 'bq', 'type': 'quiz', 'question': 'Backup question?',
             'options': ['One', 'Two'], 'answer': 0, 'why': 'Because backup.',
             'seconds': 0, 'pace': 1},
            {'id': 'bv', 'type': 'vote', 'title': 'Backup vote?',
             'options': ['One', 'Two'], 'verdict': 'Backup done.', 'pace': 1},
        ],
    }


def sections_deck(lang='en'):
    if lang == 'ar':
        return {
            'title': 'أقسام', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
            'locale': 'ar-EG',
            'sections': [
                {'title': 'القسم الأول', 'slides': [
                    {'id': 'a', 'type': 'statement', 'text': 'الشريحة الأولى'}]},
                {'title': 'القسم الثاني', 'slides': [
                    {'id': 'b', 'type': 'statement', 'text': 'الشريحة الثانية'}]},
            ],
            'backup': [{'id': 'bk', 'type': 'statement', 'text': 'احتياطية'}],
        }
    return {
        'title': 'Jump sections', 'style': 'bureau',
        'sections': [
            {'title': 'First part', 'slides': [
                {'id': 'a', 'type': 'statement', 'text': 'Alpha slide'}]},
            {'title': 'Second part', 'slides': [
                {'id': 'b', 'type': 'statement', 'text': 'Beta slide'}]},
        ],
        'backup': [{'id': 'bk', 'type': 'statement', 'text': 'Backup slide'}],
    }


def live_deck():
    return {
        'title': 'Explore and break', 'style': 'bureau', 'minutes': 10,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'pace': 1},
            {'id': 'exp', 'type': 'explore', 'title': 'Slider test',
             'caption': 'Readout', 'pace': 1,
             'x': {'label': 'x', 'min': 0, 'max': 100, 'start': 20, 'end': 80, 'step': 10},
             'series': [{'name': 'Twice', 'expr': 'x*2'}],
             'say': 'At {x}: {a}'},
            {'id': 'brk', 'type': 'break', 'title': 'Short break', 'minutes': 5,
             'pace': 1},
            {'id': 'end', 'type': 'statement', 'text': 'End', 'pace': 1},
        ]}],
    }


def settled(deck):
    deck.page.wait_for_function('!KIT.state().playing', timeout=10000)
    deck.page.wait_for_timeout(40)


def wait_at(deck, ident):
    deck.page.wait_for_function(
        '(id) => KIT.state().id === id && !KIT.state().playing',
        arg=ident, timeout=10000)
    deck.page.wait_for_timeout(50)


def counts(deck):
    return [text.translate(DIGITS).strip()
            for text in deck.page.locator('.slide.on .tal .cnt').all_text_contents()]


def marks_hidden(deck):
    return deck.page.evaluate(
        "[...document.querySelectorAll('.slide.on .opts .mark')].every(e => e.hidden)")


def answer_hidden(deck):
    return deck.page.evaluate("document.querySelector('.slide.on .ans').hidden")


def jump(deck, query):
    page = deck.page
    page.keyboard.press('g')
    page.wait_for_timeout(40)
    page.keyboard.type(query)
    page.keyboard.press('Enter')
    page.wait_for_timeout(80)
    settled(deck)


def press(deck, *keys):
    for key in keys:
        deck.page.keyboard.press(key)
        deck.page.wait_for_timeout(40)


class RevisitTests(unittest.TestCase):
    def test_vote_and_quiz_return_as_left_and_next_is_fresh(self):
        with helpers.built(paths_deck()) as html, \
                helpers.opened(html) as deck:
            page = deck.page
            settled(deck)
            page.keyboard.press('ArrowRight')
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            self.assertTrue(marks_hidden(deck))
            self.assertIn('run', page.get_attribute('.slide.on .cd', 'class') or '')

            press(deck, 'Space')
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(answer_hidden(deck))
            self.assertFalse(marks_hidden(deck))
            self.assertNotIn('run', page.get_attribute('.slide.on .cd', 'class') or '')

            page.keyboard.press('ArrowRight')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())
            press(deck, '1', '1', '2', 'Space')
            self.assertTrue(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            self.assertTrue(page.locator('.slide.on .verdict').is_visible())

            # Back hides the result and keeps the counts, one more Back leaves.
            press(deck, 'ArrowLeft')
            self.assertEqual(deck.state()['id'], 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())
            self.assertTrue(page.locator('.slide.on .tal').first.is_visible())

            press(deck, 'Space')
            self.assertTrue(deck.state()['rev'])
            page.keyboard.press('ArrowRight')
            wait_at(deck, 'mid')
            press(deck, 'ArrowLeft')
            wait_at(deck, 'v1')
            self.assertTrue(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            self.assertTrue(page.locator('.slide.on .verdict').is_visible())
            press(deck, 'ArrowLeft')
            self.assertEqual(deck.state()['id'], 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            press(deck, 'ArrowLeft')
            wait_at(deck, 'q1')
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(answer_hidden(deck))
            self.assertFalse(marks_hidden(deck))
            self.assertNotIn('run', page.get_attribute('.slide.on .cd', 'class') or '')

            # A jump to the vote left with counts so far shows the question and counts.
            jump(deck, 'tool')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            press(deck, 'Space')
            self.assertTrue(deck.state()['rev'])
            jump(deck, 'middle')
            wait_at(deck, 'mid')
            jump(deck, 'tool')
            wait_at(deck, 'v1')
            self.assertTrue(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            self.assertTrue(page.locator('.slide.on .verdict').is_visible())
            press(deck, 'ArrowLeft')
            self.assertEqual(deck.state()['id'], 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['2', '1'])
            press(deck, 'ArrowLeft')
            wait_at(deck, 'q1')
            self.assertTrue(deck.state()['rev'])

            # R starts the quiz fresh.
            press(deck, 'r')
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            self.assertTrue(marks_hidden(deck))
            self.assertIn('run', page.get_attribute('.slide.on .cd', 'class') or '')
            self.assertEqual(deck.errors, [])

    def test_unanswered_returns_with_counts_and_question_and_paused_clock(self):
        with helpers.built(paths_deck()) as html, \
                helpers.opened(html) as deck:
            page = deck.page
            settled(deck)
            jump(deck, 'tool')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            press(deck, '1')
            self.assertEqual(counts(deck), ['1', '0'])

            jump(deck, 'middle')
            wait_at(deck, 'mid')
            press(deck, 'ArrowLeft')
            wait_at(deck, 'v1')
            self.assertEqual(deck.state()['id'], 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['1', '0'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())

            press(deck, 'Space')
            self.assertTrue(deck.state()['rev'])
            press(deck, 'r')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(counts(deck), ['0', '0'])

            # An unanswered quiz keeps its question and clock state.
            jump(deck, 'beta')
            wait_at(deck, 'q2')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            self.assertTrue(marks_hidden(deck))
            self.assertIn('run', page.get_attribute('.slide.on .cd', 'class') or '')
            page.locator('.slide.on .cd').click()
            page.wait_for_timeout(60)
            self.assertIn('paused', page.get_attribute('.slide.on .cd', 'class') or '')

            jump(deck, 'last')
            wait_at(deck, 'tail')
            press(deck, 'ArrowLeft')
            wait_at(deck, 'q2')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            self.assertTrue(marks_hidden(deck))
            self.assertIn('paused', page.get_attribute('.slide.on .cd', 'class') or '')
            self.assertEqual(
                page.get_attribute('.slide.on .cd', 'aria-pressed'), 'true')

            # Back leaves from the unanswered question to the slide before it.
            press(deck, 'ArrowLeft')
            self.assertEqual(deck.state()['id'], 'opt')
            self.assertEqual(deck.errors, [])

    def test_no_navigation_path_shows_an_answer_before_it_was_asked(self):
        with helpers.built(paths_deck()) as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page
            # keys: Next to a fresh quiz, then Back/jump to a fresh vote.
            page.keyboard.press('ArrowRight')
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            jump(deck, 'middle')
            wait_at(deck, 'mid')
            press(deck, 'ArrowLeft')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())

            # mouse: click forward to a fresh quiz after reload, click back to a fresh vote.
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
            page.wait_for_timeout(120)
            press(deck, 'Home')
            wait_at(deck, 'cover')
            box = page.evaluate("""() => { const r = document.getElementById('stage')
                .getBoundingClientRect(); return {l: r.left, t: r.top, w: r.width, h: r.height}; }""")
            page.mouse.click(box['l'] + box['w'] * .6, box['t'] + box['h'] * .5)
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            jump(deck, 'middle')
            wait_at(deck, 'mid')
            page.mouse.click(box['l'] + box['w'] * .08, box['t'] + box['h'] * .5)
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])

            # jump panel: a fresh quiz and a fresh vote.
            jump(deck, 'beta')
            wait_at(deck, 'q2')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            jump(deck, 'tool')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])

            # backup: X opens a fresh backup quiz and X returns without revealing.
            page.keyboard.press('x')
            wait_at(deck, 'bq')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            page.keyboard.press('x')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])

            # short version: turning it on from an optional slide lands fresh on a quiz.
            jump(deck, 'optional')
            wait_at(deck, 'opt')
            page.evaluate('KIT.setShort(true)')
            wait_at(deck, 'q2')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            page.evaluate('KIT.setShort(false)')
            self.assertTrue(deck.state()['short'] is False)

            # hash: landing on a quiz by hash is fresh, and reload after answering is fresh.
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
            page.evaluate("location.hash = 'q1'")
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            press(deck, 'Space')
            self.assertTrue(deck.state()['rev'])
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            page.evaluate("location.hash = 'v1'")
            page.wait_for_timeout(100)
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertEqual(deck.errors, [])

    def test_both_windows_never_show_an_answer_before_it_was_asked(self):
        with helpers.built(paths_deck()) as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page
            errors = []
            with page.context.expect_page(timeout=5000) as info:
                page.keyboard.press('p')
            pop = info.value
            pop.on('pageerror', lambda e: errors.append(str(e)))
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function("document.getElementById('where').textContent.length > 0",
                                  timeout=5000)
            pop.wait_for_timeout(150)

            # notes window jump to a fresh quiz and a fresh vote.
            fill_jump(pop, 'alpha')
            pop.keyboard.press('Enter')
            wait_at(deck, 'q1')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(answer_hidden(deck))
            fill_jump(pop, 'tool')
            pop.keyboard.press('Enter')
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())

            # notes window Back from a fresh slide goes to a fresh vote.
            jump(deck, 'middle')
            wait_at(deck, 'mid')
            pop.locator('#back').click()
            wait_at(deck, 'v1')
            self.assertFalse(deck.state()['rev'])
            self.assertFalse(page.locator('.slide.on .verdict').is_visible())

            # the audience window keeps its own Back and jump in the same talk.
            jump(deck, 'beta')
            wait_at(deck, 'q2')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(page.locator('.slide.on .ans').is_hidden())
            self.assertEqual(errors, [])
            self.assertEqual(deck.errors, [])


def fill_jump(pop, text):
    pop.keyboard.press('g')
    pop.wait_for_timeout(80)
    pop.fill('#jumpInput', text)
    pop.wait_for_timeout(80)


class LiveRevisitTests(unittest.TestCase):
    def test_explore_and_break_back_and_jump(self):
        with helpers.built(live_deck()) as html, \
                helpers.opened(html) as deck:
            page = deck.page
            settled(deck)
            page.keyboard.press('ArrowRight')
            page.wait_for_timeout(60)
            if deck.state()['playing']:
                page.keyboard.press('Space')
            wait_at(deck, 'exp')
            page.wait_for_timeout(60)
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '80')
            page.keyboard.press('-')
            page.wait_for_timeout(60)
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '70')

            page.keyboard.press('ArrowRight')
            wait_at(deck, 'brk')
            self.assertEqual(page.get_attribute('.slide.on .brk', 'data-state'), 'idle')
            press(deck, 'Space')
            self.assertEqual(page.get_attribute('.slide.on .brk', 'data-state'), 'running')
            clock_before = page.inner_text('.slide.on .brk .clock')
            page.wait_for_timeout(1200)
            page.keyboard.press('ArrowRight')
            wait_at(deck, 'end')
            press(deck, 'ArrowLeft')
            wait_at(deck, 'brk')
            self.assertEqual(page.get_attribute('.slide.on .brk', 'data-state'), 'running')
            self.assertNotEqual(page.inner_text('.slide.on .brk .clock'), clock_before)
            press(deck, 'ArrowLeft')
            wait_at(deck, 'exp')
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '70')
            page.wait_for_timeout(200)
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '70')

            page.keyboard.press('ArrowRight')
            wait_at(deck, 'brk')
            self.assertEqual(page.get_attribute('.slide.on .brk', 'data-state'), 'running')
            jump(deck, 'slider')
            wait_at(deck, 'exp')
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '70')
            page.wait_for_timeout(200)
            self.assertEqual(page.get_attribute('.slide.on .knb', 'aria-valuenow'), '70')
            jump(deck, 'short')
            wait_at(deck, 'brk')
            self.assertEqual(page.get_attribute('.slide.on .brk', 'data-state'), 'running')
            self.assertEqual(deck.errors, [])


class JumpSectionTests(unittest.TestCase):
    def check_section_row(self, lang):
        deck = sections_deck(lang)
        title = 'القسم الثاني' if lang == 'ar' else 'Second part'
        badge = 'قسم' if lang == 'ar' else 'Section'
        with helpers.built(deck) as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            page.keyboard.press('g')
            page.wait_for_timeout(100)
            info = page.evaluate("""([title, badge]) => {
                const panel = document.querySelector('#panel');
                const rows = [...panel.querySelectorAll('.jump-row')];
                const auto = rows.filter(r => r.classList.contains('jump-section'));
                const heads = [...panel.querySelectorAll('.jump-group h3')]
                  .map(h => h.textContent.trim());
                const row = auto[0];
                if (!row) return {auto: 0};
                const t = row.querySelector('.jump-title');
                const b = [...row.querySelectorAll('.jump-badge')]
                  .find(e => e.textContent.trim() === badge);
                const tr = t.getBoundingClientRect(), br = b ? b.getBoundingClientRect() : null;
                const rtl = document.documentElement.dir === 'rtl';
                return {
                  auto: auto.length,
                  title: t.textContent.trim(),
                  badge: b ? b.textContent.trim() : '',
                  heads,
                  gap: br ? (rtl ? tr.left - br.right : br.left - tr.right) : 9999,
                  count: panel.querySelector('.jump-list').innerText.split(title).length - 1
                };
            }""", [title, badge])
            self.assertEqual(info['auto'], 1, info)
            self.assertEqual(info['title'], title)
            self.assertEqual(info['badge'], badge)
            self.assertNotIn(title, info['heads'])
            self.assertEqual(info['count'], 1, info)
            self.assertGreaterEqual(info['gap'], 0, info)
            self.assertLessEqual(info['gap'], 40, info)
            page.locator('#panel .jump-row.jump-section').first.click()
            page.wait_for_timeout(100)
            got = page.evaluate(
                "(() => { const s = KIT.L[KIT.state().i];"
                " return {auto: !!s.auto, title: s.title || ''}; })()")
            self.assertTrue(got['auto'])
            self.assertEqual(got['title'], title)
            self.assertEqual(d.errors, [])

    def test_one_section_row_with_badge_beside_title_ltr(self):
        self.check_section_row('en')

    def test_one_section_row_with_badge_beside_title_rtl(self):
        self.check_section_row('ar')


if __name__ == '__main__':
    unittest.main()
