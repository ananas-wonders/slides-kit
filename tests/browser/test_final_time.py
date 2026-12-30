"""Browser tests for the final time lane: one plan in presenter and practice,
the short plan rule, and the notes window at 480 px."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True

SPLIT_JS = """() => {
  const box = document.getElementById('notes');
  const bad = [];
  const range = document.createRange();
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  for (let part = walk.nextNode(); part; part = walk.nextNode()) {
    if (!part.textContent.trim()) continue;
    const re = /\\S+/g;
    let match;
    while ((match = re.exec(part.textContent))) {
      range.setStart(part, match.index);
      range.setEnd(part, match.index + match[0].length);
      const rects = [...range.getClientRects()].filter(r => r.width > .5 && r.height > .5);
      const rows = [];
      for (const rect of rects) {
        if (!rows.some(top => Math.abs(top - rect.top) < Math.max(2, rect.height * .4))) {
          rows.push(rect.top);
        }
      }
      if (rows.length > 1) bad.push(match[0]);
    }
  }
  return bad;
}"""


def install_clock(page):
    page.evaluate("""() => {
      window.__now = 1700000000000;
      Date.now = () => window.__now;
      window.__advance = ms => { window.__now += ms; };
    }""")


def advance(page, ms):
    page.evaluate('(ms) => window.__advance(ms)', ms)


def open_presenter(page, errors):
    with page.context.expect_page(timeout=6000) as info:
        page.keyboard.press('p')
    pop = info.value
    pop.on('pageerror', lambda e: errors.append('pop: ' + str(e)))
    pop.on('console', lambda m: errors.append('pop console: ' + m.text)
           if m.type == 'error' else None)
    pop.wait_for_selector('#notesLabel', timeout=8000)
    pop.wait_for_function("document.getElementById('where').textContent.length > 0",
                          timeout=5000)
    pop.wait_for_timeout(200)
    return pop


def show_id(page, slide_id):
    index = page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    if index < 0:
        raise AssertionError(f'no slide {slide_id!r}')
    page.evaluate('(i) => KIT.show(i, {full: true})', index)
    page.wait_for_timeout(120)
    return index


def parse_clock(text):
    minutes, seconds = text.strip().split(':')
    return int(minutes) * 60 + int(seconds)


class FinalTimeTests(unittest.TestCase):
    def _practice_deck(self):
        return {
            'title': 'Practice plan', 'handover': False,
            'minutes': 4, 'short_minutes': 2, 'notes_style': 'cues',
            'sections': [
                {'title': 'One', 'speaker': 'Alex', 'slides': [
                    {'id': 's1', 'type': 'statement', 'text': 'Start',
                     'notes': 'One short note here.'},
                    {'id': 's2', 'type': 'statement', 'text': 'Optional',
                     'notes': 'Optional note here.', 'optional': True},
                ]},
                {'title': 'Two', 'speaker': 'Sam', 'slides': [
                    {'id': 's3', 'type': 'statement', 'text': 'Next',
                     'notes': 'Another short note.'},
                    {'id': 's4', 'type': 'statement', 'text': 'End',
                     'notes': 'Last short note here.', 'optional': True},
                ]},
            ],
        }

    def test_practice_uses_short_plan_only_when_short_version_is_on(self):
        errors = []
        with helpers.built(self._practice_deck()) as html, \
                helpers.opened(html) as deck:
            page = deck.page
            install_clock(page)
            plan = page.evaluate('KIT.D.plan')
            self.assertEqual(plan['full']['total'], 240)
            self.assertEqual(plan['short']['total'], 120)
            page.keyboard.press('t')
            page.wait_for_selector('#pr-start-root')
            page.click('[data-pr-where="start"]')
            page.wait_for_selector('#pr-hud')
            page.keyboard.press('t')
            page.wait_for_selector('#pr-summary-root')
            text = page.locator('#pr-summary-root').inner_text()
            self.assertIn('0:00, planned 4:00', text)
            self.assertNotIn('0:00, planned 2:00', text)
            page.click('[data-pr-action="close"]')
            page.wait_for_selector('#pr-summary-root', state='detached')
            page.evaluate('KIT.setShort(true)')
            page.evaluate('KIT.show(0, {full: true})')
            page.wait_for_timeout(60)
            page.keyboard.press('t')
            page.wait_for_selector('#pr-start-root')
            page.click('[data-pr-where="start"]')
            page.wait_for_selector('#pr-hud')
            page.keyboard.press('t')
            page.wait_for_selector('#pr-summary-root')
            text = page.locator('#pr-summary-root').inner_text()
            self.assertIn('0:00, planned 2:00', text)
            self.assertEqual(errors, [])

    def test_presenter_reads_python_section_and_total_plan(self):
        errors = []
        deck = {
            'title': 'Plan window', 'minutes': 10, 'short_minutes': 5,
            'notes_style': 'cues',
            'sections': [
                {'title': 'One', 'minutes': 5, 'handover_line': 'To two.',
                 'slides': [
                     {'id': 'a1', 'type': 'statement', 'text': 'A1'},
                     {'id': 'a2', 'type': 'statement', 'text': 'A2',
                      'optional': True},
                 ]},
                {'title': 'Two', 'minutes': 5, 'slides': [
                    {'id': 'b1', 'type': 'statement', 'text': 'B1'},
                    {'id': 'b2', 'type': 'statement', 'text': 'B2'},
                ]},
            ],
        }
        with helpers.built(deck) as html, helpers.opened(html) as open_deck:
            page = open_deck.page
            install_clock(page)
            pop = open_presenter(page, errors)
            self.assertEqual(pop.inner_text('#timeLeft'), '10:00')
            self.assertEqual(pop.text_content('#clockLabel'), 'Elapsed')
            self.assertTrue(pop.is_visible('#clockLabel'))
            plan = page.evaluate('KIT.D.plan')
            self.assertEqual(plan['full']['total'], 600)
            self.assertEqual(plan['full']['sections']['1'], 300)
            show_id(page, 'b1')
            pop.wait_for_timeout(250)
            self.assertEqual(pop.inner_text('#sectionTitle'), 'Two')
            self.assertLessEqual(
                abs(parse_clock(pop.inner_text('#sectionLeft')) - 300), 4)
            pop.click('#shortBtn')
            pop.wait_for_timeout(250)
            self.assertEqual(pop.inner_text('#timeLeft'), '5:00')
            short_plan = page.evaluate('KIT.D.plan.short')
            show_id(page, 'b1')
            pop.wait_for_timeout(250)
            self.assertLessEqual(
                abs(parse_clock(pop.inner_text('#sectionLeft'))
                    - round(short_plan['sections']['1'])), 4)
            self.assertEqual(errors, [])
            pop.close()

    def test_notes_window_at_480_has_no_broken_words_and_labels_clock(self):
        for lang, label in (('en', 'Elapsed'), ('ar', 'الوقت المنقضي')):
            errors = []
            deck = {
                'title': 'Narrow notes', 'lang': lang, 'minutes': 2,
                'notes_style': 'cues',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'a', 'type': 'statement', 'text': 'A',
                     'notes': "Welcome to the Saturday beginner's class. "
                              'Today we plant three herbs in pots and learn '
                              'how much sunlight each one needs every week.'},
                    {'id': 'b', 'type': 'statement', 'text': 'B',
                     'notes': 'Thank the room and open the questions.'},
                ]}],
            }
            with helpers.built(deck) as html, helpers.opened(html) as open_deck:
                page = open_deck.page
                pop = open_presenter(page, errors)
                pop.set_viewport_size({'width': 480, 'height': 780})
                pop.wait_for_timeout(250)
                self.assertEqual(pop.text_content('#clockLabel'), label)
                self.assertTrue(pop.is_visible('#clockLabel'))
                self.assertEqual(pop.evaluate(SPLIT_JS), [], lang)
                metrics = pop.evaluate("""() => {
                  const pane = document.querySelector('.notes-pane');
                  const side = document.querySelector('.side');
                  const notes = document.getElementById('notes');
                  return {
                    width: pane.getBoundingClientRect().width,
                    view: innerWidth,
                    notesFont: parseFloat(getComputedStyle(notes).fontSize),
                    overflowWrap: getComputedStyle(notes).overflowWrap,
                    sideBelow: side.getBoundingClientRect().top >=
                      pane.getBoundingClientRect().bottom - 1,
                    scrollWidth: notes.scrollWidth,
                    clientWidth: notes.clientWidth
                  };
                }""")
                self.assertGreaterEqual(metrics['width'], metrics['view'] * 0.8)
                self.assertTrue(metrics['sideBelow'], metrics)
                self.assertNotEqual(metrics['overflowWrap'], 'anywhere')
                self.assertLessEqual(metrics['notesFont'], 36)
                self.assertLessEqual(metrics['scrollWidth'],
                                     metrics['clientWidth'] + 1)
                self.assertEqual(errors, [])
                pop.close()


if __name__ == '__main__':
    unittest.main()
