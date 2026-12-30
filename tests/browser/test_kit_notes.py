"""Joined-kit check: speaker notes never reach the audience screen, whatever key is pressed."""
import string
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True
MARK = 'NOTEMARK_KIT_935'
DECK = {
    'title': 'Notes safety',
    'subtitle': 'A deck with a private note',
    'event': 'Joined kit day',
    'names': ['Nora Whitfield'],
    'style': 'bureau',
    'minutes': 3,
    'sections': [{'title': 'One', 'speaker': 'Nora Whitfield', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': MARK + ' cover speaker note'},
        {'id': 'two', 'type': 'statement', 'text': 'Second slide text',
         'notes': MARK + ' second speaker note'},
    ]}],
    'qa': [{'q': MARK + ' question', 'a': MARK + ' answer'}],
}

VISIBLE = """(m) => {
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!n.textContent.includes(m)) continue;
    const el = n.parentElement;
    if (!el || el.closest('script,style')) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0
        || r.width < 1 || r.height < 1) continue;
    const panel = el.closest('#panel');
    out.push({tag: el.tagName, cls: String(el.className), id: el.id,
              panel: panel ? panel.dataset.panel || '' : ''});
  }
  return out;
}"""


def audience_notes(page):
    """Return visible note-marker nodes outside the explicit edit panel."""
    return [n for n in page.evaluate(VISIBLE, MARK) if n['panel'] != 'edit']


def all_keys():
    chars = list(string.ascii_lowercase) + list(string.ascii_uppercase)
    chars += list(string.digits) + list('.,;:/?!-_+=[]{}()<>@#$%^&*~')
    named = ['Space', 'Enter', 'Tab', 'Escape', 'Backspace', 'Delete', 'Insert',
             'Home', 'End', 'PageUp', 'PageDown', 'ArrowLeft', 'ArrowRight',
             'ArrowUp', 'ArrowDown'] + [f'F{n}' for n in range(1, 13)]
    return chars + named


def close_panels(page):
    for _ in range(3):
        if page.evaluate('KIT.panelOpen ? KIT.panelOpen() : false'):
            page.keyboard.press('Escape')
            page.wait_for_timeout(30)
        else:
            break


class NotesSafetyTests(unittest.TestCase):
    def test_every_key_shows_no_notes_to_the_audience(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            self.assertIsNone(page.evaluate("document.getElementById('note')"))
            page.evaluate('window.open = () => null')
            for key in all_keys():
                page.keyboard.press(key)
                page.wait_for_timeout(12)
                leaked = audience_notes(page)
                self.assertEqual(leaked, [], f'key {key!r} showed notes: {leaked}')
                if key in ('e', 'E', 't', 'T'):
                    panel = page.evaluate(
                        "document.querySelector('#panel') ? "
                        "document.querySelector('#panel').dataset.panel : ''")
                    if panel == 'edit':
                        inside = page.evaluate(VISIBLE, MARK)
                        self.assertTrue(any(n['panel'] == 'edit' for n in inside),
                                        'edit panel should still show its notes field')
                        self.assertEqual(
                            [n for n in inside if n['panel'] != 'edit'], [],
                            f'key {key!r} showed notes outside the edit panel')
                close_panels(page)
                if key == 'Escape' and page.evaluate('KIT.curtainUp ? KIT.curtainUp() : false'):
                    page.keyboard.press('b')
                self.assertEqual(deck.errors, [], f'page error after key {key!r}')
            page.wait_for_timeout(120)
            self.assertEqual(audience_notes(page), [])
            self.assertEqual(deck.errors, [])

    def test_blocked_popup_shows_only_the_notice(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('window.open = () => null')
            page.keyboard.press('p')
            page.wait_for_selector('#popup-notice', timeout=3000)
            notice = page.inner_text('#popup-notice')
            self.assertIn('pop-ups', notice.lower())
            self.assertNotIn(MARK, notice)
            self.assertEqual(audience_notes(page), [])
            for key in ('n', 'N', 'Space', 'ArrowRight', 'Escape', 'e', 'E', 'x', 'g', '?'):
                page.keyboard.press(key)
                page.wait_for_timeout(15)
                if key in ('e', 'E'):
                    self.assertEqual(
                        [n for n in page.evaluate(VISIBLE, MARK) if n['panel'] != 'edit'],
                        [], f'blocked popup plus key {key!r} showed notes')
                    close_panels(page)
                else:
                    self.assertEqual(audience_notes(page), [],
                                     f'blocked popup plus key {key!r} showed notes')
            self.assertEqual(deck.errors, [])

    def test_presenter_window_gets_notes_but_audience_page_never_does(self):
        with helpers.built(DECK) as html, helpers.opened(html) as deck:
            page = deck.page
            with page.context.expect_page(timeout=5000) as info:
                page.keyboard.press('p')
            pop = info.value
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function(
                "(m) => document.getElementById('notes').innerText.includes(m)", arg=MARK,
                timeout=5000)
            self.assertIn(MARK, pop.inner_text('#notes'))
            for key in ('n', 'Space', 'ArrowRight', 'ArrowLeft', 'b', '.', 'x', 'g', '?',
                        'Escape', 'E', 'T'):
                page.keyboard.press(key)
                page.wait_for_timeout(20)
                self.assertEqual(audience_notes(page), [],
                                 f'popup open plus key {key!r} showed notes on audience page')
                if key in ('e', 'E', 'T'):
                    close_panels(page)
            self.assertEqual(deck.errors, [])
            pop.close()

    def test_page_carries_plan_and_locale_for_the_presenter(self):
        deck = {
            'title': 'خطة', 'lang': 'ar', 'minutes': 2, 'notes_style': 'cues',
            'sections': [{'title': 'قسم', 'slides': [
                {'id': 'cover', 'type': 'cover',
                 'notes': 'مرحبًا بالجميع في هذا العرض.'},
                {'id': 'n', 'type': 'statement', 'text': 'نص قصير.',
                 'notes': 'قول قصير حول النص.'},
            ]}],
        }
        with helpers.built(deck) as html, helpers.opened(html) as page_deck:
            page = page_deck.page
            self.assertEqual(page.evaluate('KIT.D.locale'), 'ar-EG')
            self.assertEqual(page.evaluate('KIT.D.dir'), 'rtl')
            plan = page.evaluate('KIT.D.plan')
            self.assertEqual(plan['full']['total'], 120)
            self.assertEqual(plan['short']['total'], 120)
            self.assertEqual(plan['full']['slides'], {'cover': 60, 'n': 60})
            self.assertEqual(plan['short']['slides'], {'cover': 60, 'n': 60})
            self.assertEqual(page_deck.errors, [])

    test_every_key_shows_no_notes_to_the_audience._slow = True
    test_blocked_popup_shows_only_the_notice._slow = True
    test_presenter_window_gets_notes_but_audience_page_never_does._slow = True


if __name__ == '__main__':
    unittest.main()
