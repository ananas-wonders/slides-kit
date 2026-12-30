"""Movement: parts follow each other, shared things travel, bars change places, the answer turns over,
and one press, a jump or "less motion" always gives the finished slide with nothing left behind."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

FACTS = {key: {'value': 27, 'show': '27', 'claim': f'Sample wait {key}', 'source': 'Invented', 'status': 'sample'}
         for key in ('wait', 'other')}
ART = """
KIT_ART.one = (w, h) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="One dot">
  <g class="fx" data-s="1"><circle data-morph="dot" cx="${w / 2}" cy="${h / 2}" r="150" fill="var(--hi)"/></g></svg>`;
KIT_ART.many = (w, h) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Four dots">
  <g class="fx" data-s="1">${[0, 1, 2, 3].map(i => `<circle ${i ? '' : 'data-morph="dot"'} cx="${100 + i * 200}" cy="100" r="60" fill="var(--ink)"/>`).join('')}
  <path d="M100 300H900" fill="none" stroke="var(--ink)" stroke-width="6"/></g></svg>`;
"""


def bars(*rows):
    return {'type': 'chart', 'sideways': True, 'data': [{'label': n, 'value': v} for n, v in rows], 'notes': 'Look here.'}


DECK = {
    'title': 'Movement (sample)', 'subtitle': 'Test', 'event': 'Testing', 'names': ['Ada'], 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'},
        {'id': 'big', 'type': 'number', 'title': 'Before', 'number': '{{wait}}', 'unit': 'minutes', 'text': 'too long', 'notes': 'Long.'},
        {'id': 'pair', 'type': 'compare', 'title': 'Then', 'a': {'head': 'Old', 'value': '{{wait}}'}, 'b': {'head': 'New', 'value': 8}, 'notes': 'Short.'},
        {'id': 'twin', 'type': 'number', 'title': 'Another 27', 'number': '{{other}}', 'text': 'not the same thing', 'notes': 'Other.'},
        {'id': 'rank1', 'title': 'Spring', **bars(('Pool', 90), ('Library', 30))},
        {'id': 'rank2', 'title': 'Autumn', **bars(('Library', 120), ('Pool', 85))},
        {'id': 'one', 'type': 'picture', 'title': 'One', 'art': 'one', 'notes': 'One.'},
        {'id': 'many', 'type': 'picture', 'title': 'Many', 'art': 'many', 'notes': 'Many.'},
        {'id': 'quiz', 'type': 'quiz', 'question': 'How long?', 'options': ['One', 'Two', 'Three'], 'answer': 1,
         'why': 'Because.', 'seconds': 0, 'notes': 'Guess.'}]}],
}
GO = "([id, o]) => KIT.show(KIT.els.findIndex(e => e.id === id), o || {})"
LEFT = """() => ({flying: document.querySelectorAll('#moving > *').length, leaving: document.querySelectorAll('.slide.bye').length,
  running: document.getAnimations().filter(a => a.playState === 'running' && !a.transitionProperty).length,
  hidden: [...document.querySelectorAll('.slide.on [data-morph], .slide.on .fx')].filter(e => +getComputedStyle(e).opacity < .5
    || getComputedStyle(e).visibility === 'hidden').length})"""
CLEAN = {'flying': 0, 'leaving': 0, 'running': 0, 'hidden': 0}


class Movement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = helpers.built(DECK, facts=FACTS, files={'custom.js': ART})
        cls.html = cls.build.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.build.__exit__(None, None, None)

    def open(self, **options):
        deck = helpers.opened(self.html, **options)
        page = deck.__enter__()
        self.addCleanup(deck.__exit__, None, None, None)
        return page

    def full(self, deck, ident):
        deck.page.evaluate(GO, [ident, {'full': True}])
        deck.page.wait_for_timeout(80)

    def settled(self, deck):
        deck.page.wait_for_function('!KIT.state().playing', timeout=10000)
        deck.page.wait_for_timeout(500)
        self.assertEqual(deck.page.evaluate(LEFT), CLEAN)
        self.assertEqual(deck.errors, [])

    def test_parts_of_one_step_start_one_after_another(self):
        deck = self.open()
        self.full(deck, 'cover')
        deck.page.evaluate(GO, ['many', None])
        deck.page.wait_for_function("document.querySelector('.slide.on svg g.in')", timeout=5000)
        delays = deck.page.evaluate("""() => [...document.querySelectorAll('.slide.on svg g > *')]
          .map(e => e.getAnimations().map(a => a.effect.getTiming().delay)[0])""")
        self.assertEqual(len(delays), 5)
        self.assertEqual(delays, sorted(set(delays)))
        self.assertLessEqual(delays[-1], 700)
        line = deck.page.evaluate("document.querySelector('.slide.on svg g > path').getAnimations()[0].effect.getKeyframes()[0].strokeDashoffset")
        self.assertNotIn(str(line), ('0', '0px', 'None'))
        self.settled(deck)

    def test_the_same_fact_travels_and_lands_on_its_place(self):
        deck = self.open()
        self.full(deck, 'big')
        old = deck.page.evaluate("(() => { const r = document.querySelector('.slide.on b').getBoundingClientRect(); return [r.x, r.height]; })()")
        deck.page.evaluate(GO, ['pair', None])
        first = deck.page.evaluate("""() => { const f = document.querySelector('#moving > div'); f.getAnimations().forEach(a => { a.pause(); a.currentTime = 0; });
          const r = f.getBoundingClientRect(), out = [f.textContent, r.x]; f.getAnimations().forEach(a => a.play()); return out; }""")
        self.assertEqual(first[0], '27')
        self.assertAlmostEqual(first[1], old[0], delta=6)
        self.settled(deck)
        self.assertEqual(deck.page.evaluate("document.querySelector('.slide.on .side.a b').style.opacity"), '')

    def test_a_landed_number_does_not_fade_when_its_card_appears(self):
        deck = self.open()
        self.full(deck, 'big')
        deck.page.evaluate(GO, ['pair', None])
        faint = deck.page.evaluate("""() => new Promise(done => { const real = document.querySelector('.slide.on .side.a b'); let low = 1;
          const look = () => { const copy = document.querySelector('#moving > div');
            let seen = copy ? 1 : +getComputedStyle(real).opacity * +getComputedStyle(real.closest('.fx')).opacity;
            low = Math.min(low, seen); if (KIT.state().playing) requestAnimationFrame(look); else done(low); };
          look(); })""")
        self.assertGreater(faint, .95)
        self.settled(deck)

    def test_equal_numbers_from_different_facts_do_not_travel(self):
        deck = self.open()
        self.full(deck, 'pair')
        deck.page.evaluate(GO, ['twin', None])
        self.assertEqual(deck.page.evaluate("document.querySelectorAll('#moving > *').length"), 0)
        self.settled(deck)

    def test_a_marked_part_of_a_drawing_travels(self):
        deck = self.open()
        self.full(deck, 'one')
        deck.page.evaluate(GO, ['many', None])
        self.assertEqual(deck.page.evaluate("document.querySelectorAll('#moving > *').length"), 1)
        self.settled(deck)

    def test_bars_start_where_the_same_bar_was(self):
        deck = self.open()
        self.full(deck, 'rank1')
        place = """name => { const r = document.querySelector(`.slide.on .gx[data-row="${name}"]`).getBoundingClientRect(); return [r.x, r.y, r.width].map(Math.round); }"""
        old = deck.page.evaluate(place, 'Library')
        deck.page.evaluate(GO, ['rank2', None])
        deck.page.evaluate("document.querySelectorAll('.slide.on [data-row]').forEach(e => e.getAnimations().forEach(a => { a.pause(); a.currentTime = 0; }))")
        for a, b in zip(deck.page.evaluate(place, 'Library'), old):
            self.assertAlmostEqual(a, b, delta=3)
        deck.page.evaluate("document.querySelectorAll('.slide.on [data-row]').forEach(e => e.getAnimations().forEach(a => a.play()))")
        self.settled(deck)
        new, other = deck.page.evaluate(place, 'Library'), deck.page.evaluate(place, 'Pool')
        self.assertLess(new[1], other[1])
        self.assertGreater(new[2], other[2])

    def test_the_answer_is_there_at_once_and_its_card_turns(self):
        deck = self.open()
        deck.page.evaluate(GO, ['quiz', None])
        deck.page.wait_for_function('!KIT.state().playing', timeout=10000)
        got = deck.page.evaluate("""() => { KIT.next(); return [document.querySelector('.slide.on').classList.contains('rev'),
          document.querySelectorAll('#moving > *').length]; }""")
        self.assertEqual(got, [True, 1])
        deck.page.wait_for_timeout(900)
        self.assertEqual({**deck.page.evaluate(LEFT), 'hidden': 0}, CLEAN)

    def test_one_press_ends_every_movement(self):
        deck = self.open()
        for ident, before in (('pair', 'big'), ('rank2', 'rank1'), ('many', 'one'), ('big', 'cover')):
            with self.subTest(slide=ident):
                self.full(deck, before)
                deck.page.evaluate(GO, [ident, None])
                deck.page.wait_for_timeout(150)
                deck.press()
                deck.page.wait_for_timeout(60)
                left = deck.page.evaluate(LEFT)
                self.assertEqual(left, CLEAN)
                self.assertEqual(deck.state()['id'], ident)

    def test_running_through_leaves_nothing_behind(self):
        deck = self.open()
        for key in ['Space'] * 24 + ['ArrowLeft'] * 6 + ['Space'] * 9:
            deck.press(key)
            deck.page.wait_for_timeout(25)
        deck.page.wait_for_timeout(1500)
        self.settled(deck)

    def still(self, how, **options):
        deck = self.open(**options)
        for ident in ('big', 'pair', 'rank1', 'rank2', 'one', 'many'):
            deck.page.evaluate(GO, [ident, how])
            self.assertEqual(deck.page.evaluate("document.querySelectorAll('#moving > *, .slide.bye').length"), 0, ident)
            if how:
                self.assertEqual(deck.page.evaluate(LEFT), CLEAN, ident)
        self.assertEqual(deck.errors, [])

    def test_less_motion_does_not_move(self):
        self.still(None, reduce_motion=True)

    def test_a_jump_to_the_finished_slide_does_not_move(self):
        self.still({'full': True})


if __name__ == '__main__':
    unittest.main()
