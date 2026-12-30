"""Browser tests for practice: the ask panel, per-slide timing, pause, long slides,
suggestions, pace, runs, copy and save, RTL, reduced motion and the six styles."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
BOX = """(el) => {
  const box = (el.closest('.panel-card') || el).getBoundingClientRect();
  return {x: box.x, y: box.y, width: box.width, height: box.height};
}"""
SCROLL_TOP = """(el) => {
  const card = el.closest('.panel-card');
  return card ? card.scrollTop : el.scrollTop;
}"""
WORDS_80 = ' '.join(['word'] * 80)
WORDS_60 = ' '.join(['word'] * 60)
WORDS_30 = ' '.join(['word'] * 30)


def base_deck(**extra):
    deck = {
        'title': 'Practice test',
        'style': 'bureau',
        'handover': False,
        'minutes': 10,
        'sections': [
            {'title': 'First part', 'speaker': 'Alex Morgan', 'minutes': 4, 'slides': [
                {'id': 's1', 'type': 'cover', 'title': 'Hello there',
                 'notes': 'Welcome to the first slide with enough words to read.'},
                {'id': 's2', 'type': 'statement', 'text': 'A clear point here',
                 'notes': 'One short note for the second slide.'}
            ]},
            {'title': 'Second part', 'speaker': 'Sam Okafor', 'slides': [
                {'id': 's3', 'type': 'thanks', 'title': 'Thank you',
                 'notes': 'Thank the room and open the questions.'}
            ]}
        ]
    }
    deck.update(extra)
    return deck


def install_clock(page):
    """Replace Date.now with a fake clock that only moves when the test says so."""
    page.evaluate("""() => {
      window.__now = 1700000000000;
      Date.now = () => window.__now;
      window.__advance = ms => { window.__now += ms; };
    }""")


def advance(page, ms):
    page.evaluate('(ms) => window.__advance(ms)', ms)


def state(page):
    return page.evaluate('KIT.state()')


def next_slide(page, ms=0):
    """Advance to the next slide as a speaker would, finishing animation and gates."""
    if ms:
        advance(page, ms)
    start = state(page)['i']
    for _ in range(10):
        page.keyboard.press('Space')
        if state(page)['i'] != start:
            return state(page)['i']
    raise AssertionError(f'slide {start} did not change')


def open_start(page):
    page.keyboard.press('t')
    page.wait_for_selector('#pr-start-root')


def start_run(page, where='here'):
    open_start(page)
    page.click(f'[data-pr-where="{where}"]')
    page.wait_for_selector('#pr-hud')


def end_run(page):
    page.keyboard.press('t')
    page.wait_for_selector('#pr-summary-root')


def finish_talk(page):
    if state(page)['playing']:
        page.keyboard.press('Space')
    page.keyboard.press('Space')
    page.wait_for_selector('#pr-summary-root')


def summary_text(page):
    return page.locator('.pr-plain').text_content()


def shown_text(page):
    return page.locator('#pr-summary-root').inner_text()


class PracticeTests(unittest.TestCase):
    def test_t_asks_before_starting_and_offers_here_or_start(self):
        with helpers.built(base_deck()) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            deck.page.evaluate('KIT.show(1, {full: true})')
            deck.page.wait_for_timeout(60)
            deck.page.keyboard.press('t')
            deck.page.wait_for_selector('#pr-start-root')
            text = deck.page.locator('#pr-start-root').inner_text()
            self.assertIn('Practise this talk?', text)
            self.assertIn('Practise from this slide', text)
            self.assertIn('Practise from the start', text)
            self.assertEqual(deck.page.locator('#pr-hud').count(), 0)
            self.assertEqual(deck.page.locator('#pr-notes').count(), 0)
            self.assertEqual(state(deck.page)['i'], 1)
            deck.page.keyboard.press('Escape')
            self.assertEqual(deck.page.locator('#pr-start-root').count(), 0)
            self.assertEqual(deck.page.locator('#pr-hud').count(), 0)
            start_run(deck.page, 'start')
            self.assertEqual(state(deck.page)['i'], 0)
            hud = deck.page.locator('#pr-hud').inner_text()
            self.assertIn('Practice', hud)
            self.assertIn('Pause', hud)
            self.assertIn('End practice', hud)
            notes = deck.page.locator('#pr-notes').inner_text()
            self.assertIn('Practice notes', notes)
            self.assertIn('Welcome to the first slide', notes)
            storage = deck.page.evaluate(
                "(() => { try { return localStorage.length + sessionStorage.length; } "
                "catch (e) { return 0; } })()")
            self.assertEqual(storage, 0)
            end_run(deck.page)
            deck.page.click('[data-pr-action="close"]')
            deck.page.wait_for_selector('#pr-summary-root', state='detached')
            deck.page.evaluate('KIT.show(1, {full: true})')
            deck.page.wait_for_timeout(60)
            start_run(deck.page, 'here')
            self.assertEqual(state(deck.page)['i'], 1)
            self.assertIn('A clear point here', deck.page.locator('.slide.on').inner_text())
            self.assertEqual(deck.errors, [])

    def test_timing_revisit_pause_sections_and_plain_text(self):
        with helpers.built(base_deck()) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 30000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 20000)
            deck.page.keyboard.press('ArrowLeft')
            deck.page.wait_for_timeout(30)
            self.assertEqual(state(deck.page)['i'], 0)
            advance(deck.page, 15000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 10000)
            deck.page.click('[data-pr-action="pause"]')
            deck.page.wait_for_timeout(30)
            self.assertEqual(deck.page.locator('#pr-hud').get_attribute('data-paused'), 'true')
            before = deck.page.locator('#pr-clock').inner_text()
            self.assertEqual(before, '1:15')
            advance(deck.page, 120000)
            deck.page.wait_for_timeout(300)
            self.assertEqual(deck.page.locator('#pr-clock').inner_text(), '1:15')
            self.assertIn('Paused', deck.page.locator('#pr-hud').inner_text())
            deck.page.click('[data-pr-action="pause"]')
            deck.page.wait_for_timeout(30)
            self.assertEqual(deck.page.locator('#pr-hud').get_attribute('data-paused'), 'false')
            advance(deck.page, 5000)
            self.assertIn('One short note', deck.page.locator('#pr-notes').inner_text())
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('1:20, planned 10:00', text)
            self.assertIn('First part', text)
            self.assertIn('Alex Morgan', text)
            self.assertIn('1:20', text)
            plain = summary_text(deck.page)
            self.assertIn('Practice summary', plain)
            self.assertIn('1:20, planned 10:00', plain)
            self.assertIn('First part (Alex Morgan): 1:20 (planned 4:00)', plain)
            self.assertEqual(deck.errors, [])

    def test_suggestions_optional_notes_fits_and_runs_compare(self):
        deck_data = {
            'title': 'Suggestions',
            'handover': False,
            'minutes': 2,
            'sections': [
                {'title': 'One', 'speaker': 'Alex', 'slides': [
                    {'id': 'a1', 'type': 'statement', 'text': 'A', 'notes': WORDS_60},
                    {'id': 'a2', 'type': 'statement', 'text': 'B',
                     'notes': 'Short note here only five words.'}
                ]},
                {'title': 'Two', 'speaker': 'Sam', 'slides': [
                    {'id': 'b1', 'type': 'statement', 'text': 'C',
                     'notes': 'Short note again for the optional slide.', 'optional': True}
                ]}
            ]
        }
        with helpers.built(deck_data) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 10000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 70000)
            self.assertEqual(next_slide(deck.page), 2)
            advance(deck.page, 60000)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('2:20, planned 2:00', text)
            self.assertIn('Leaving out slide 3 (C)', text)
            self.assertIn('60 words of notes for 0:10', text)
            self.assertIn('Slide 2: B', text)
            plain = summary_text(deck.page)
            self.assertIn('What to try next time', plain)
            self.assertIn('Leaving out slide 3 (C)', plain)
            self.assertEqual(deck.page.locator('.pr-suggestions li').count(), 2)
            deck.page.click('[data-pr-action="close"]')
            deck.page.wait_for_selector('#pr-summary-root', state='detached')
            start_run(deck.page, 'start')
            advance(deck.page, 30000)
            next_slide(deck.page)
            advance(deck.page, 30000)
            next_slide(deck.page)
            advance(deck.page, 30000)
            finish_talk(deck.page)
            text = shown_text(deck.page)
            self.assertIn('1:30, planned 2:00', text)
            self.assertIn('It fits the plan. No changes needed.', text)
            self.assertIn('Every slide fitted its plan.', text)
            self.assertEqual(deck.page.locator('.pr-suggestions').count(), 0)
            table = deck.page.locator('.pr-table').inner_text()
            self.assertIn('Run 1', table)
            self.assertIn('Run 2', table)
            self.assertIn('2:20', table)
            self.assertIn('1:30', table)
            plain = summary_text(deck.page)
            self.assertIn('Runs this sitting', plain)
            self.assertIn('Run 1: 2:20, planned 2:00', plain)
            self.assertEqual(deck.errors, [])

    def test_waiting_backup_and_own_pace(self):
        deck_data = {
            'title': 'Waiting and backup',
            'handover': False,
            'minutes': 5,
            'sections': [
                {'title': 'Talk', 'speaker': 'Alex', 'slides': [
                    {'id': 'n1', 'type': 'statement', 'text': 'Normal', 'notes': WORDS_80},
                    {'id': 'qz', 'type': 'quiz', 'question': 'Which?',
                     'options': ['One', 'Two'], 'answer': 0, 'why': 'Because one.',
                     'seconds': 10, 'notes': ' '.join(['quiz'] * 100)},
                    {'id': 'vt', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'],
                     'example': [2, 1], 'verdict': 'A wins.', 'notes': 'Vote notes.'}
                ]},
                {'title': 'Break and close', 'speaker': 'Sam', 'slides': [
                    {'id': 'br', 'type': 'break', 'title': 'Break', 'minutes': 1,
                     'notes': 'Take a short break now.'},
                    {'id': 'th', 'type': 'thanks', 'title': 'Thanks',
                     'notes': 'Thank you for listening.'}
                ]}
            ],
            'backup': [{'id': 'bk', 'type': 'statement', 'text': 'Backup',
                        'notes': 'Backup notes.'}]
        }
        with helpers.built(deck_data) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 40000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 25000)
            self.assertEqual(next_slide(deck.page), 2)
            advance(deck.page, 30000)
            self.assertEqual(next_slide(deck.page), 3)
            advance(deck.page, 40000)
            self.assertEqual(next_slide(deck.page), 4)
            advance(deck.page, 10000)
            deck.page.keyboard.press('x')
            deck.page.wait_for_timeout(40)
            self.assertEqual(state(deck.page)['i'], 5)
            advance(deck.page, 15000)
            deck.page.keyboard.press('x')
            deck.page.wait_for_timeout(40)
            self.assertEqual(state(deck.page)['i'], 4)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('2:25, planned 5:00', text)
            self.assertIn('Waiting: 1:35', text)
            self.assertIn('Backup slides: 0:15', text)
            self.assertIn('about 101 words a minute', text)
            plain = summary_text(deck.page)
            self.assertIn('Waiting: 1:35', plain)
            self.assertIn('Backup slides: 0:15', plain)
            self.assertIn('Talk (Alex): 1:35 (planned 3:09)', plain)
            self.assertIn('Break and close (Sam): 0:50 (planned 1:51)', plain)
            self.assertEqual(deck.errors, [])

    def test_long_slide_asks_and_toggles_count(self):
        deck_data = base_deck(minutes=1, sections=[
            {'title': 'One', 'speaker': 'Alex', 'slides': [
                {'id': 's1', 'type': 'statement', 'text': 'A slow start',
                 'notes': 'One short note for this slide.'},
                {'id': 's2', 'type': 'statement', 'text': 'Finish',
                 'notes': 'Another short note for this slide.'}
            ]}
        ])
        with helpers.built(deck_data) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 302000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 10000)
            end_run(deck.page)
            self.assertEqual(deck.page.locator('.pr-long').count(), 1)
            text = shown_text(deck.page)
            self.assertIn('took 5:02. Count it?', text)
            self.assertIn('5:12, planned 1:00', text)
            self.assertIn('Counted', text)
            deck.page.click('[data-pr-action="long"][data-pr-count="0"]')
            deck.page.wait_for_timeout(50)
            text = shown_text(deck.page)
            self.assertIn('0:10, planned 1:00', text)
            self.assertIn('Not counted', text)
            self.assertIn('It fits the plan. No changes needed.', text)
            deck.page.click('[data-pr-action="long"][data-pr-count="1"]')
            deck.page.wait_for_timeout(50)
            self.assertIn('5:12, planned 1:00', shown_text(deck.page))
            self.assertEqual(deck.errors, [])

    def test_pace_needs_enough_data_and_names_words_per_minute(self):
        deck_data = base_deck(minutes=2, words_per_minute=120, sections=[
            {'title': 'One', 'speaker': 'Alex', 'slides': [
                {'id': 's1', 'type': 'statement', 'text': 'A', 'notes': WORDS_30}
            ]}
        ])
        with helpers.built(deck_data) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 5000)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertNotIn('words a minute', text)
            self.assertNotIn('words_per_minute', text)
            deck.page.click('[data-pr-action="close"]')
            deck.page.wait_for_selector('#pr-summary-root', state='detached')
            start_run(deck.page, 'start')
            advance(deck.page, 60000)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('about 30 words a minute', text)
            self.assertIn('from 120 to 30', text)
            self.assertIn('words_per_minute', summary_text(deck.page))
            self.assertEqual(deck.errors, [])

    def test_short_version_skips_optional_and_uses_short_minutes(self):
        deck_data = {
            'title': 'Short one',
            'handover': False,
            'minutes': 10,
            'short_minutes': 4,
            'sections': [
                {'title': 'One', 'speaker': 'Alex', 'slides': [
                    {'id': 's1', 'type': 'statement', 'text': 'Start',
                     'notes': 'One short note for the first slide.'},
                    {'id': 's2', 'type': 'statement', 'text': 'Extra',
                     'notes': 'One short note for the optional slide.', 'optional': True}
                ]},
                {'title': 'Two', 'speaker': 'Sam', 'slides': [
                    {'id': 's3', 'type': 'statement', 'text': 'End',
                     'notes': 'One short note for the last slide.'}
                ]}
            ]
        }
        with helpers.built(deck_data) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 150000)
            deck.page.evaluate('KIT.show(2, {full: true})')
            deck.page.wait_for_timeout(40)
            advance(deck.page, 150000)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('5:00, planned 10:00', text)
            self.assertNotIn('Leaving out', text)
            deck.page.click('[data-pr-action="close"]')
            deck.page.wait_for_selector('#pr-summary-root', state='detached')
            start_run(deck.page, 'start')
            advance(deck.page, 20000)
            self.assertEqual(next_slide(deck.page), 1)
            advance(deck.page, 20000)
            self.assertEqual(next_slide(deck.page), 2)
            advance(deck.page, 20000)
            end_run(deck.page)
            self.assertIn('1:00, planned 10:00', shown_text(deck.page))
            if deck.page.evaluate("typeof KIT.setShort === 'function'"):
                deck.page.click('[data-pr-action="close"]')
                deck.page.wait_for_selector('#pr-summary-root', state='detached')
                deck.page.evaluate('KIT.setShort(true)')
                deck.page.evaluate('KIT.show(0, {full: true})')
                deck.page.wait_for_timeout(40)
                start_run(deck.page, 'start')
                advance(deck.page, 30000)
                self.assertEqual(next_slide(deck.page), 2)
                advance(deck.page, 30000)
                end_run(deck.page)
                text = shown_text(deck.page)
                self.assertIn('1:00, planned 4:00', text)
                self.assertNotIn('Leaving out', text)
            self.assertEqual(deck.errors, [])

    def test_rtl_translation_reduced_motion_and_no_storage(self):
        deck_data = {
            'title': 'طريقتان للانتظار',
            'handover': False,
            'lang': 'ar',
            'dir': 'rtl',
            'minutes': 3,
            'words': {
                'practice': 'تدريب',
                'practiceAsk': 'أتريد التدرب على هذه المحادثة؟',
                'practiceFromHere': 'ابدأ من هذه الشريحة',
                'practiceFromStart': 'ابدأ من البداية',
                'practicePause': 'إيقاف مؤقت',
                'practiceSummary': 'ملخص التدريب',
                'practiceClose': 'إغلاق',
                'practiceFits': 'يناسب الخطة. لا حاجة لتغييرات.'
            },
            'sections': [
                {'title': 'المشكلة', 'speaker': 'ليلى حسن', 'slides': [
                    {'id': 's1', 'type': 'statement', 'text': 'صف واحد أفضل',
                     'notes': 'ملاحظات قصيرة للشريحة الأولى.'}
                ]},
                {'title': 'الفكرة', 'speaker': 'سام', 'slides': [
                    {'id': 's2', 'type': 'statement', 'text': 'فكرة بسيطة',
                     'notes': 'ملاحظات قصيرة للشريحة الثانية.'}
                ]}
            ]
        }
        with helpers.built(deck_data) as html, \
                helpers.opened(html, viewport=(1440, 900), reduce_motion=True) as deck:
            install_clock(deck.page)
            self.assertTrue(deck.page.evaluate(
                "matchMedia('(prefers-reduced-motion: reduce)').matches"))
            deck.page.keyboard.press('t')
            deck.page.wait_for_selector('#pr-start-root')
            root = deck.page.locator('#pr-start-root')
            self.assertIn('أتريد التدرب على هذه المحادثة؟', root.inner_text())
            self.assertEqual(root.evaluate('(el) => getComputedStyle(el).direction'), 'rtl')
            self.assertEqual(root.evaluate(
                '(el) => getComputedStyle(el).transitionDuration'), '0s')
            deck.page.click('[data-pr-where="start"]')
            deck.page.wait_for_selector('#pr-hud')
            self.assertIn('تدريب', deck.page.locator('#pr-hud').inner_text())
            self.assertEqual(deck.page.locator('.pr-notes-text').get_attribute('dir'), 'auto')
            advance(deck.page, 70000)
            end_run(deck.page)
            text = shown_text(deck.page)
            self.assertIn('ملخص التدريب', text)
            self.assertNotIn('Practice summary', text)
            self.assertIn('يناسب الخطة', text)
            box = deck.page.locator('#pr-summary-root').evaluate(BOX)
            self.assertGreaterEqual(box['x'], -1)
            self.assertGreaterEqual(box['y'], -1)
            self.assertLessEqual(box['x'] + box['width'], 1441)
            self.assertLessEqual(box['y'] + box['height'], 901)
            storage = deck.page.evaluate(
                "(() => { try { return localStorage.length + sessionStorage.length; } "
                "catch (e) { return 0; } })()")
            self.assertEqual(storage, 0)
            self.assertEqual(deck.errors, [])

    def test_copy_and_save_summary_are_choices(self):
        with helpers.built(base_deck()) as html, helpers.opened(html) as deck:
            install_clock(deck.page)
            start_run(deck.page, 'start')
            advance(deck.page, 20000)
            end_run(deck.page)
            plain = summary_text(deck.page)
            deck.page.evaluate("""() => {
              window.__copied = null;
              Object.defineProperty(navigator, 'clipboard', {
                configurable: true,
                value: { writeText: text => { window.__copied = text; return Promise.resolve(); } }
              });
            }""")
            deck.page.click('[data-pr-action="copy"]')
            deck.page.wait_for_function('window.__copied !== null')
            self.assertEqual(deck.page.evaluate('window.__copied'), plain)
            self.assertEqual(deck.page.locator('[data-pr-action="copy"]').inner_text(), 'Copied')
            with deck.page.expect_download() as info:
                deck.page.click('[data-pr-action="save"]')
            download = info.value
            self.assertEqual(download.suggested_filename, 'practice-summary.txt')
            saved = Path(download.path()).read_text(encoding='utf-8')
            self.assertEqual(saved, plain)
            self.assertIn('0:20, planned 10:00', saved)
            self.assertEqual(deck.errors, [])

    def test_five_and_forty_slides_fit_all_six_styles(self):
        def make_deck(count):
            sections = []
            per_section = max(1, count // 4)
            made = 0
            for k in range(4):
                slides = []
                remaining = count - made
                take = per_section if k < 3 else remaining
                take = min(take, max(0, remaining))
                for j in range(take):
                    made += 1
                    slides.append({'id': f's{made}', 'type': 'statement',
                                   'text': f'Slide {made}', 'notes': f'Short note {made}.'})
                if slides:
                    sections.append({'title': f'Part {k + 1}', 'speaker': f'Speaker {k + 1}',
                                     'slides': slides})
            return {'title': f'Deck {count}', 'handover': False, 'minutes': 10,
                    'sections': sections}
        for style in STYLES:
            for count in (5, 40):
                with helpers.built(make_deck(count), style=style) as html, \
                        helpers.opened(html, viewport=(1440, 900)) as deck:
                    install_clock(deck.page)
                    open_start(deck.page)
                    root = deck.page.locator('#pr-start-root')
                    box = root.evaluate(BOX)
                    self.assertGreaterEqual(box['x'], -1, f'{style} {count} panel')
                    self.assertGreaterEqual(box['y'], -1, f'{style} {count} panel')
                    self.assertLessEqual(box['x'] + box['width'], 1441, f'{style} {count} panel')
                    self.assertLessEqual(box['y'] + box['height'], 901, f'{style} {count} panel')
                    self.assertLessEqual(root.evaluate('(el) => el.scrollWidth'),
                                         root.evaluate('(el) => el.clientWidth') + 2,
                                         f'{style} {count} panel width')
                    deck.page.click('[data-pr-where="start"]')
                    deck.page.wait_for_selector('#pr-hud')
                    for i in range(1, count):
                        advance(deck.page, 3000)
                        deck.page.evaluate('(i) => KIT.show(i, {full: true})', i)
                    deck.page.wait_for_timeout(40)
                    end_run(deck.page)
                    root = deck.page.locator('#pr-summary-root')
                    box = root.evaluate(BOX)
                    self.assertGreaterEqual(box['x'], -1, f'{style} {count} summary')
                    self.assertGreaterEqual(box['y'], -1, f'{style} {count} summary')
                    self.assertLessEqual(box['x'] + box['width'], 1441, f'{style} {count} summary')
                    self.assertLessEqual(box['y'] + box['height'], 901, f'{style} {count} summary')
                    self.assertLessEqual(root.evaluate('(el) => el.scrollWidth'),
                                         root.evaluate('(el) => el.clientWidth') + 2,
                                         f'{style} {count} summary width')
                    self.assertEqual(root.evaluate(SCROLL_TOP), 0,
                                     f'{style} {count} summary starts at the top')
                    self.assertIn('Copy summary as text',
                                  deck.page.locator('#pr-summary-root').inner_text())
                    self.assertEqual(deck.errors, [], f'{style} {count}')


if __name__ == '__main__':
    unittest.main()
