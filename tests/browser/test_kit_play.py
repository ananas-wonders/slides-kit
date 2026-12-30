"""Joined-kit check: one full talk from cover to the last slide with keys only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True

FACTS = {
    'cut': {'value': 43, 'show': '43%', 'source': 'Sample source', 'status': 'checked'},
    'wait': {'value': 27, 'show': '27', 'source': 'Sample source', 'status': 'checked'},
}

DECK = {
    'title': 'A full talk\nwith keys',
    'subtitle': 'No mouse, every slide in order',
    'event': 'Joined kit day',
    'names': ['Nora Whitfield'],
    'style': 'bureau',
    'minutes': 5,
    'sections': [
        {'title': 'The problem', 'speaker': 'Nora Whitfield', 'slides': [
            {'id': 'cover', 'type': 'cover', 'right': 'Five minutes',
             'notes': 'Cover note.'},
            {'id': 'points', 'type': 'points', 'title': 'Three reasons',
             'items': [
                 {'icon': 'clock', 'head': 'First', 'text': 'First reason text.'},
                 {'icon': 'users', 'head': 'Second', 'text': 'Second reason text.'},
                 {'icon': 'scale', 'head': 'Third', 'text': 'Third reason text.'},
             ], 'notes': 'Points note.'},
            {'id': 'chart', 'type': 'chart', 'title': 'The numbers',
             'caption': 'Share by team', 'unit': '%',
             'data': [{'label': 'North', 'value': '{{cut}}', 'hi': True},
                      {'label': 'South', 'value': '{{wait}}'}],
             'source': 'Sample data', 'notes': 'Chart note.'},
            {'id': 'explore', 'type': 'explore', 'title': 'Drag the handle',
             'caption': 'Waiting time',
             'x': {'label': 'Busy', 'min': 0, 'max': 4, 'start': 0, 'end': 2, 'step': 1},
             'series': [{'name': 'Wait', 'expr': 'x/2', 'hi': True}],
             'say': 'At {x} the wait is {a}.', 'source': 'Sample data',
             'notes': 'Explore note.'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which line is faster?',
             'options': ['Three lines', 'One shared line'], 'answer': 1, 'seconds': 0,
             'why': 'Sharing keeps desks busy.', 'notes': 'Quiz note.'},
            {'id': 'vote', 'type': 'vote', 'title': 'Which line do you join?',
             'options': ['Three lines', 'One shared line'], 'example': [7, 3],
             'verdict': 'Most people pick the shared line.', 'notes': 'Vote note.'},
        ]},
        {'title': 'The close', 'speaker': 'Nora Whitfield', 'slides': [
            {'id': 'statement', 'type': 'statement', 'text': 'Remove two lines.',
             'sub': 'Same staff, same customers.', 'notes': 'Statement note.'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you',
             'text': 'Questions?', 'notes': 'Thanks note.'},
        ]},
    ],
}


class FullTalkTests(unittest.TestCase):
    def test_full_talk_with_keys_only(self):
        deck_ids = [s['id'] for sec in DECK['sections'] for s in sec['slides']]
        with helpers.built(DECK, facts=FACTS) as html, helpers.opened(html) as deck:
            main_ids = deck.page.evaluate('KIT.els.slice(0, KIT.MAIN).map(e => e.id)')
            self.assertTrue(set(deck_ids) <= set(main_ids), main_ids)
            visited = [deck.state()['id']]
            for _ in range(80):
                deck.press('Space')
                deck.page.wait_for_timeout(160)
                current = deck.state()['id']
                if current != visited[-1]:
                    visited.append(current)
                if current == 'thanks' and visited.count('thanks') >= 1:
                    break
            self.assertEqual(visited, main_ids,
                             f'Space alone did not visit every slide in order: {visited}')
            self.assertEqual(deck.state()['id'], main_ids[-1])
            self.assertEqual(deck.page.evaluate('KIT.problems'), [])
            self.assertEqual(deck.errors, [])
            internet = [u for u in deck.requests
                        if not u.startswith(('file:', 'data:', 'blob:'))]
            self.assertEqual(internet, [])
            deck.page.wait_for_function('KIT.state().playing === false', timeout=8000)

    test_full_talk_with_keys_only._slow = True


if __name__ == '__main__':
    unittest.main()
