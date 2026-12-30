"""Joined-kit check: one deck with every slide type and field draws in all six styles, LTR and RTL."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True
STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']
EXAMPLES = helpers.KIT / 'examples' / 'one-page-review' / 'images'

CUSTOM_JS = """
KIT_ART.badge = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 120 120">`
  + `<circle cx="60" cy="60" r="46" fill="none" stroke="var(--hi)" stroke-width="10"/>`
  + `<path d="M36 62L54 80L86 42" fill="none" stroke="var(--ink)" stroke-width="10"/>`
  + `</svg>`;
KIT_PARTS.tap = (slide, el) => {
  let n = 0;
  const button = el.querySelector('.tap');
  const show = () => { button.textContent = 'Pressed ' + n + ' times'; };
  button.addEventListener('click', () => { n += 1; show(); });
  return { reset() { n = 0; show(); } };
};
""".strip()

LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 60" width="200" height="60">'
        '<rect width="200" height="60" fill="none"/>'
        '<path d="M10 46V14h22v32H10z" fill="#0A6E5C"/>'
        '<text x="42" y="40" font-size="28" fill="#0D2A2E">Halcyon</text></svg>')
LOGO_DARK = LOGO.replace('#0D2A2E', '#ffffff')

FACTS = {
    'rate': {'value': 54, 'show': '54', 'source': 'Sample source', 'status': 'checked'},
    'hours': {'value': 136, 'show': '136', 'source': 'Sample source', 'status': 'checked'},
    'saved': {'value': 46, 'show': '46%', 'calc': '100 - {{rate}}', 'source': 'Sample calc',
              'status': 'checked'},
    'wait': {'value': 27, 'show': '27', 'source': 'Sample source', 'status': 'checked'},
    'used': {'value': 43, 'show': '43%', 'source': 'Sample source', 'status': 'checked'},
}


def deck_dict(rtl=False):
    d = {
        'title': 'Joined kit\ncheck',
        'subtitle': 'Every shape in one deck, with {{rate}} and {{saved}}',
        'event': 'Joined kit day',
        'names': ['Nora Whitfield', 'Elias Brandt'],
        'style': 'bureau',
        'lang': 'ar' if rtl else 'en',
        'locale': 'ar-EG' if rtl else 'en-US',
        'minutes': 12,
        'short_minutes': 8,
        'notes_style': 'cues',
        'words': {'next': 'التالي' if rtl else 'Next'},
        'brand': {
            'accent': '#0A6E5C', 'accent_text': '#07493D',
            'logo': 'images/logo.svg', 'logo_dark': 'images/logo-dark.svg',
            'logo_alt': 'Halcyon Works', 'logo_everywhere': True,
            'footer': 'Halcyon Works · 2026',
        },
        'sections': [
            {'title': 'First part', 'speaker': 'Nora Whitfield', 'minutes': 6,
             'handover_line': 'Elias takes the second half.',
             'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'Twelve minutes',
                 'image': 'images/page.png', 'image_alt': 'A flat one-page review drawing',
                 'image_fit': 'cover', 'notes': 'Opening note for the joined kit deck.'},
                {'id': 'statement', 'type': 'statement',
                 'text': 'One **line** with {{saved}} less work.',
                 'sub': 'A subtitle line under the statement.', 'art': 'badge',
                 'source': 'Statement source', 'notes': 'Statement notes.'},
                {'id': 'statement-image', 'type': 'statement',
                 'text': 'A statement with a picture field.',
                 'sub': 'No custom drawing code needed.',
                 'image': 'images/wall.png', 'image_alt': 'A flat drawing of the page on a wall',
                 'image_fit': 'contain', 'notes': 'Statement image notes.'},
                {'id': 'points', 'type': 'points', 'title': 'Four clear points',
                 'items': [
                     {'icon': 'clock', 'head': 'First point', 'text': 'Short supporting text.'},
                     {'icon': 'users', 'head': 'Second point', 'text': 'Another supporting line.'},
                     {'icon': 'scale', 'head': 'Third point', 'text': 'A third supporting line.'},
                     {'icon': 'check', 'head': 'Fourth point', 'text': 'The last supporting line.'},
                 ], 'notes': 'Points notes.'},
                {'id': 'number', 'type': 'number', 'title': 'A number slide',
                 'number': '{{hours}}', 'unit': 'hours', 'text': 'of customer time saved',
                 'source': 'Number source', 'notes': 'Number notes.'},
                {'id': 'compare', 'type': 'compare', 'title': 'Before and after',
                 'a': {'head': 'Before', 'value': '{{wait}}', 'unit': 'min',
                       'text': 'The old way'},
                 'b': {'head': 'After', 'value': '{{saved}}', 'unit': '',
                       'text': 'The new way'},
                 'verdict': 'A smaller wait for everyone.', 'source': 'Compare source',
                 'notes': 'Compare notes.'},
                {'id': 'bars', 'type': 'chart', 'title': 'Bars with facts',
                 'caption': 'Share by team', 'unit': '%',
                 'data': [
                     {'label': 'Delivery', 'value': '{{rate}}', 'hi': True},
                     {'label': 'Support', 'value': '{{wait}}'},
                     {'label': 'Desk', 'value': 12},
                 ], 'source': 'Chart source', 'notes': 'Bars notes.'},
                {'id': 'stack', 'type': 'chart', 'title': 'Stacked bars', 'stack': True,
                 'caption': 'Stacked values', 'keys': ['Done', 'Planned'],
                 'data': [
                     {'label': 'Week one', 'values': {'Done': 12, 'Planned': 4}},
                     {'label': 'Week two', 'values': {'Done': 9, 'Planned': 6}},
                 ], 'target': {'value': 18, 'label': 'Target'},
                 'source': 'Stack source', 'notes': 'Stack notes.'},
                {'id': 'group', 'type': 'chart', 'title': 'Grouped bars', 'group': True,
                 'caption': 'Grouped values', 'keys': ['This year', 'Last year'],
                 'data': [
                     {'label': 'North', 'values': [10, 8]},
                     {'label': 'South', 'values': [7, 9]},
                 ], 'optional': True, 'source': 'Group source', 'notes': 'Group notes.'},
                {'id': 'lines', 'type': 'chart', 'title': 'Two lines', 'caption': 'Trend',
                 'series': [
                     {'name': 'This year', 'hi': True, 'points': [[1, 4], [2, 7], [3, 5]]},
                     {'name': 'Last year', 'points': [[1, 3], [2, 5], [3, 6]]},
                 ], 'target': {'value': 6, 'label': 'Goal'}, 'source': 'Line source',
                 'notes': 'Line notes.'},
                {'id': 'explore', 'type': 'explore', 'title': 'Explore with let',
                 'caption': 'Waiting time',
                 'x': {'label': 'Busy', 'min': 50, 'max': 95, 'start': 55, 'end': 90,
                       'step': 1},
                 'series': [
                     {'name': 'One line',
                      'let': {'r': 'x/100', 'a': '3*r', 'l': 'a*a*a/6/(1-r)'},
                      'expr': '3*(l/(1+a+a*a/2+l))/(3*(1-r))', 'unit': 'min'},
                     {'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                 ], 'say': 'At {x}% the waits are {a} and {b}.',
                 'source': 'Explore source', 'notes': 'Explore notes.'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'Which queue is faster?',
                 'options': ['Three lines', 'One shared line', 'A shorter desk', 'None'],
                 'answer': 1, 'seconds': 10, 'why': 'Sharing the wait keeps desks busy.',
                 'source': 'Quiz source', 'notes': 'Quiz notes.'},
                {'id': 'vote', 'type': 'vote', 'title': 'Which line do you join?',
                 'options': [{'head': 'Three lines', 'art': 'badge'},
                             {'head': 'One shared line'}],
                 'example': [7, 3], 'verdict': 'Most people pick the shared line.',
                 'source': 'Vote source', 'notes': 'Vote notes.'},
                {'id': 'steps', 'type': 'steps', 'title': 'Three steps',
                 'items': [
                     {'when': 'First', 'head': 'Mark entry', 'text': 'One clear start point.'},
                     {'when': 'Second', 'head': 'Guide line', 'text': 'Tape on the floor.'},
                     {'when': 'Third', 'head': 'Call next', 'text': 'A light or a hand.'},
                 ], 'source': 'Steps source', 'notes': 'Steps notes.'},
                {'id': 'picture', 'type': 'picture', 'title': 'A picture field',
                 'image': 'images/wall.png', 'image_alt': 'A flat drawing of the page on a wall',
                 'image_fit': 'cover', 'say': 'Pictures travel in the file.',
                 'source': 'Picture source', 'notes': 'Picture notes.'},
                {'id': 'custom', 'type': 'custom', 'title': 'A custom part',
                 'html': '<div class="cus"><button type="button" data-live class="tap">Tap</button></div>',
                 'part': 'tap', 'notes': 'Custom notes.'},
                {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you',
                 'text': 'Questions?', 'image': 'images/page.png',
                 'image_alt': 'A flat one-page review drawing', 'image_fit': 'cover',
                 'notes': 'Thanks notes.'},
             ]},
            {'title': 'The shapes', 'speaker': 'Elias Brandt', 'minutes': 6,
             'handover_line': 'Elias shows the new shapes.',
             'slides': [
                {'id': 'table', 'type': 'table', 'title': 'A small table',
                 'columns': ['Team', 'Share', 'Note'],
                 'rows': [['Delivery', '{{saved}}', 'First row'],
                          ['Support', '{{used}}', 'Second row']],
                 'hi': {'column': 1}, 'source': 'Table source', 'notes': 'Table notes.'},
                {'id': 'quote', 'type': 'quote',
                 'text': 'Every meeting is a promise about attention.',
                 'who': 'Priya Raman', 'role': 'Team coach',
                 'image': 'images/wall.png', 'image_alt': 'A flat drawing of the page on a wall',
                 'image_fit': 'cover', 'notes': 'Quote notes.'},
                {'id': 'break', 'type': 'break', 'title': 'Two minutes to reset',
                 'minutes': 2, 'text': 'Stretch and come back ready.',
                 'notes': 'Break notes.'},
                {'id': 'code', 'type': 'code', 'title': 'A short function',
                 'language': 'python', 'lines': [2, 3],
                 'code': 'def total(rows):\n    return sum(r["done"] for r in rows)\n\nprint(total(rows))',
                 'notes': 'Code notes.'},
                {'id': 'callouts', 'type': 'callouts', 'title': 'Two points in the room',
                 'image': 'images/page.png',
                 'image_alt': 'A flat one-page review drawing',
                 'items': [{'x': 18, 'y': 30, 'text': 'The round window'},
                           {'x': 50, 'y': 76, 'text': 'The table'}],
                 'notes': 'Callout notes.'},
             ]},
        ],
        'backup': [{'id': 'backup', 'type': 'statement', 'text': 'Backup line',
                    'notes': 'Backup notes.'}],
        'qa': [{'q': 'A question?', 'a': 'An answer.'}],
    }
    if rtl:
        d['dir'] = 'rtl'
        d['title'] = 'فحص الحزمة\nكامل'
    return d


def files():
    return {
        'custom.js': CUSTOM_JS,
        'images/page.png': (EXAMPLES / 'page.png').read_bytes(),
        'images/wall.png': (EXAMPLES / 'wall.png').read_bytes(),
        'images/logo.svg': LOGO,
        'images/logo-dark.svg': LOGO_DARK,
    }


EXPECT = {
    'cover': 'h1',
    'statement': '.say',
    'points': '.pts li',
    'number': '.one .big b',
    'compare': '.cmp .side',
    'chart': '.cht',
    'explore': '.sl',
    'quiz': '.opts li',
    'vote': '.vo',
    'steps': '.stp li',
    'picture': 'img.photo',
    'custom': '.cus button',
    'thanks': 'h1',
    'section': 'h2',
    'table': '.tbl table',
    'quote': '.qtext',
    'break': '.brk .clock',
    'code': '.codewrap pre',
    'callouts': '.cal',
}

CHECK_JS = """(i) => {
  const slide = KIT.els[i];
  const on = document.querySelector('.slide.on');
  const text = (slide.innerText || '').replace(/\\s+/g, ' ').trim();
  const r = slide.getBoundingClientRect();
  const svgs = [...slide.querySelectorAll('svg')].filter(s => s.getBoundingClientRect().width > 2);
  return {type: slide.className.match(/t-([a-z]+)/)?.[1], on: on === slide,
          w: r.width, h: r.height, text,
          svgs: svgs.length,
          broken: svgs.filter(s => /NaN|Infinity/.test(s.innerHTML)).length,
          photos: [...slide.querySelectorAll('img.photo')].map(im => im.complete && im.naturalWidth > 0),
          emptyCharts: [...slide.querySelectorAll('.cht')].filter(s => !s.innerHTML.trim()).length};
}"""


def check_style(testcase, style):
    for rtl in (False, True):
        variant = 'rtl' if rtl else 'ltr'
        with helpers.built(deck_dict(rtl), facts=FACTS, files=files(), style=style) as html, \
                helpers.opened(html) as deck:
            testcase.assertEqual(deck.page.evaluate('document.documentElement.dir'),
                                 'rtl' if rtl else 'ltr')
            testcase.assertEqual(deck.page.evaluate('window.KIT.problems'), [],
                                 f'{style}/{variant}: KIT.problems')
            n = deck.page.evaluate('KIT.els.length')
            testcase.assertEqual(n, deck.page.evaluate('KIT.L.length'),
                                 f'{style}/{variant}: slide count')
            seen = set()
            for i in range(n):
                deck.page.evaluate('(i) => KIT.show(i, {full: true})', i)
                deck.page.wait_for_timeout(40)
                info = deck.page.evaluate(CHECK_JS, i)
                sid = deck.page.evaluate('(i) => KIT.els[i].id', i)
                kind = info['type']
                seen.add(kind)
                testcase.assertTrue(info['on'], f'{style}/{variant}/{sid}: slide did not show')
                testcase.assertGreater(info['w'], 100, f'{style}/{variant}/{sid}: width')
                testcase.assertGreater(info['h'], 100, f'{style}/{variant}/{sid}: height')
                for bad in ('undefined', 'NaN', '[object Object]', '{{'):
                    testcase.assertNotIn(bad, info['text'],
                                         f'{style}/{variant}/{sid}: text has {bad}')
                testcase.assertEqual(info['broken'], 0,
                                     f'{style}/{variant}/{sid}: broken svg numbers')
                testcase.assertEqual(info['emptyCharts'], 0,
                                     f'{style}/{variant}/{sid}: empty chart')
                testcase.assertTrue(all(info['photos']),
                                    f'{style}/{variant}/{sid}: photo did not load')
                selector = EXPECT.get(kind)
                testcase.assertIsNotNone(selector, f'{style}/{variant}/{sid}: unknown type {kind}')
                found = deck.page.locator(f'.slide.on {selector}').count()
                testcase.assertGreater(found, 0,
                                       f'{style}/{variant}/{sid}: {selector} missing')
                box = deck.page.evaluate(
                    "(s) => { const e = document.querySelector('.slide.on ' + s);"
                    " if (!e) return null; const r = e.getBoundingClientRect();"
                    " return {w: r.width, h: r.height}; }", selector)
                testcase.assertTrue(box and box['w'] > 1 and box['h'] > 1,
                                    f'{style}/{variant}/{sid}: {selector} not drawn: {box}')
                testcase.assertEqual(deck.errors, [], f'{style}/{variant}/{sid}: page errors')
                internet = [u for u in deck.requests
                            if not u.startswith(('file:', 'data:', 'blob:'))]
                testcase.assertEqual(internet, [], f'{style}/{variant}/{sid}: internet request')
            needed = set(EXPECT) - {'section'}
            testcase.assertTrue(needed <= seen, f'{style}/{variant}: missing types {needed - seen}')
            testcase.assertIn('section', seen, f'{style}/{variant}: no section slide')


def _make(style):
    def test(self):
        check_style(self, style)
    test.__name__ = f'test_every_type_and_field_{style.replace("-", "_")}'
    test._slow = True
    return test


class JoinedDeckTests(unittest.TestCase):
    pass


for _style in STYLES:
    setattr(JoinedDeckTests, f'test_every_type_and_field_{_style.replace("-", "_")}', _make(_style))


if __name__ == '__main__':
    unittest.main()
