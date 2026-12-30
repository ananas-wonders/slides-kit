"""Browser checks for the show lane: safe callbacks, reload and backup, layout, short slides."""
import contextlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers


def optional_deck():
    return {
        'title': 'Optional talk',
        'subtitle': 'A deck with optional slides',
        'event': 'Testing',
        'names': ['Ada Lovelace'],
        'style': 'bureau',
        'sections': [
            {'title': 'One', 'speaker': 'Ada', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
                {'id': 'keep1', 'type': 'statement', 'text': 'First kept'},
                {'id': 'opt1', 'type': 'statement', 'text': 'Optional one', 'optional': True},
                {'id': 'keep2', 'type': 'statement', 'text': 'Second kept'},
            ]},
            {'title': 'Two', 'speaker': 'Ben', 'slides': [
                {'id': 'keep3', 'type': 'statement', 'text': 'Third kept'},
                {'id': 'opt2', 'type': 'statement', 'text': 'Optional two', 'optional': True},
            ]},
        ],
        'backup': [
            {'id': 'bk1', 'type': 'statement', 'text': 'Backup one'},
            {'id': 'bk2', 'type': 'statement', 'text': 'Backup two'},
        ],
    }


def index_of(deck, ident):
    return deck.page.evaluate(
        """(id) => {
            const k = KIT.L.findIndex(s => s && s.id === id);
            if (k >= 0 && k < KIT.els.length) return k;
            return KIT.els.findIndex(e => e.id === id);
        }""", ident)


def go(deck, ident, full=True, wait=True):
    i = index_of(deck, ident)
    if i < 0:
        raise AssertionError(f'no slide {ident!r}')
    deck.page.evaluate('(a) => KIT.show(a[0], a[1] ? {full: true} : {})', [i, full])
    if wait:
        deck.page.wait_for_function('!KIT.state().playing', timeout=10000)
        deck.page.wait_for_timeout(60)
    return i


def settled(deck):
    deck.page.wait_for_function('!KIT.state().playing', timeout=10000)


BUILD_ROOT = Path(tempfile.mkdtemp(prefix='slides-show-'))
STYLES = sorted(path.parent.name for path in (helpers.KIT / 'styles').glob('*/style.css'))
_pw = None
_browser = None


def _hook_files():
    return {'custom.js': """
KIT_PARTS.boomLeave = () => ({ leave() { throw new Error('leave broke'); } });
KIT_PARTS.boomNext = () => ({ gate: true, next() { throw new Error('next broke'); } });
"""}


def _every_hook_files():
    return {'custom.js': """
const origEach = KIT.style.each, origFit = KIT.style.fit, origEnter = KIT.style.enter;
KIT.style.each = function(el, slide, i, all) {
  if (el.dataset.i === '1') throw new Error('each broke');
  return origEach ? origEach.call(this, el, slide, i, all) : undefined;
};
KIT.style.fit = function(el) {
  const s = el.closest('.slide');
  if (s && s.dataset.i === '2') throw new Error('fit broke');
  return origFit ? origFit.call(this, el) : false;
};
KIT.style.enter = function(el, slide, stage) {
  if (el.dataset.i === '3') throw new Error('enter broke');
  return origEnter ? origEnter.call(this, el, slide, stage) : undefined;
};
['draw', 'reset', 'ready', 'intro', 'end', 'next', 'full', 'leave'].forEach(name => {
  const part = {};
  part[name] = function() {
    if (name === 'next') throw new Error('next broke');
    if (name === 'intro') throw new Error('intro broke');
    throw new Error(name + ' broke');
  };
  if (name === 'next') part.gate = true;
  KIT_PARTS['boom_' + name] = () => part;
});
KIT_PARTS.boom_draw = () => ({ draw() { throw new Error('draw broke'); } });
"""}


def _three_line_decks():
    ltr = {
        'title': 'A regional delivery\nperformance review\nfor every branch',
        'subtitle': 'One sentence that explains\nwhy this matters to every team',
        'event': 'Test', 'names': ['Alex Morgan'], 'lang': 'en', 'dir': 'ltr',
        'sections': [{'title': 'One', 'slides': [{'id': 'cover', 'type': 'cover'}]}],
    }
    ar = {
        'title': 'مراجعة أداء التسليم\nالإقليمي لكل فرع\nمن الفروع في المؤسسة',
        'subtitle': 'جملة واحدة تشرح\nلماذا يهم هذا كل فريق',
        'event': 'لقاء', 'names': ['ليلى حسن'], 'lang': 'ar', 'dir': 'rtl',
        'locale': 'ar-EG', 'sections': [{'title': 'قسم', 'slides': [
            {'id': 'cover', 'type': 'cover'}]}],
    }
    return ltr, ar


LTR_DECK, AR_DECK = _three_line_decks()
WORDS_DECK = {
    'title': 'Words', 'style': 'bureau',
    'words': {
        'showFinishAnim': 'WAIT', 'showRevealAnswer': 'SHOW ANSWER',
        'showRevealResult': 'SHOW RESULT', 'showEndTalk': 'DONE TALK',
        'showEndBackup': 'DONE BACKUP', 'showSectionNext': 'COMING UP: '
    },
    'sections': [
        {'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Q?',
             'options': ['a', 'b'], 'answer': 0, 'why': 'Because', 'seconds': 0},
            {'id': 'vote', 'type': 'vote', 'title': 'V?', 'options': ['a', 'b'],
             'verdict': 'Done'},
        ]},
        {'title': 'Two', 'slides': [
            {'id': 'last', 'type': 'statement', 'text': 'End'},
        ]},
    ],
    'backup': [
        {'id': 'b1', 'type': 'statement', 'text': 'Backup'},
        {'id': 'b2', 'type': 'statement', 'text': 'Backup two'},
    ],
}
HASH_DECK = {
    'title': 'Hash ids', 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'first', 'type': 'cover'},
        {'id': 'my slide', 'type': 'statement', 'text': 'A spaced id'},
        {'id': 'last', 'type': 'statement', 'text': 'Last'},
    ]}],
}
HOOKS_DECK = {
    'title': 'Broken callbacks', 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'badleave', 'type': 'custom', 'html': '<p>leave</p>', 'part': 'boomLeave'},
        {'id': 'badnext', 'type': 'custom', 'html': '<p>next</p>', 'part': 'boomNext'},
        {'id': 'end', 'type': 'statement', 'text': 'End'},
    ]}],
}
_every_slides = [
    {'id': 'cover', 'type': 'cover'},
    {'id': 'bad-each', 'type': 'points', 'title': 'Each',
     'items': [{'head': 'One', 'text': 'One'}, {'head': 'Two', 'text': 'Two'}]},
    {'id': 'bad-fit', 'type': 'points', 'title': 'Fit',
     'items': [{'head': 'Two', 'text': 'Two'}, {'head': 'Three', 'text': 'Three'}]},
    {'id': 'bad-enter', 'type': 'statement', 'text': 'Enter'},
]
for _name in ('draw', 'reset', 'ready', 'intro', 'end', 'next', 'full', 'leave'):
    _every_slides.append({'id': 'bad-' + _name, 'type': 'custom',
                          'html': '<p>' + _name + '</p>', 'part': 'boom_' + _name})
_every_slides.append({'id': 'end', 'type': 'statement', 'text': 'End'})
EVERY_HOOKS_DECK = {
    'title': 'Broken hooks', 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': _every_slides}],
}
FIT_OVER = (
    {
        'title': 'Fit over', 'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover',
             'title': 'A long overflowing title that keeps on going'},
        ]}],
    },
    {'custom.css': '.t-cover h1{font-size:60px;line-height:1;width:600px;'
                   'max-height:60px;--min:.9}'},
)
FIT_MARKS = (
    {
        'title': 'Marks', 'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'بِسْمِ اللَّهِ'},
        ]}],
    },
    {'custom.css': ".t-cover h1{font-family:'DejaVu Sans',sans-serif;"
                   "font-size:100px;line-height:1;width:1600px;"
                   "max-height:100px;--min:.95}"},
)
APART_TITLE = (
    {
        'title': 'Apart title', 'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover',
             'title': 'Regional delivery performance review', 'subtitle': 'Message here'},
        ]}],
    },
    {'custom.css': """
.t-cover h1{top:120px;inset-inline-start:90px;width:1200px;max-height:600px;
  font-size:120px;line-height:1;--min:.3}
.t-cover .sub{position:absolute;inset-inline-start:1000px;top:120px;width:760px;
  font-size:40px;line-height:1.4}
.t-cover .names{display:none}
"""},
)
APART_ARABIC = (
    {
        'title': 'طريقتان للانتظار', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
        'names': ['ليلى حسن'],
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'طريقتان للانتظار'},
        ]}],
    },
    {'custom.css': """
.t-cover h1{top:176px;inset-inline-start:90px;width:1300px;max-height:600px;
  font-size:100px;line-height:2;--min:.4;font-family:'DejaVu Sans',sans-serif}
.t-cover .sub{display:none}
.t-cover .names{position:absolute;inset-inline-start:90px;top:346px;width:900px}
"""},
)
APART_MARKS = (
    {
        'title': 'بِسْمِ اللَّهِ', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
        'names': ['ليلى حسن'],
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'بِسْمِ اللَّهِ'},
        ]}],
    },
    {'custom.css': """
.t-cover h1{top:176px;inset-inline-start:90px;width:1300px;max-height:300px;
  font-size:100px;line-height:1;--min:.4;font-family:'DejaVu Sans',sans-serif}
.t-cover .sub{display:none}
.t-cover .names{position:absolute;inset-inline-start:90px;top:296px;width:900px}
"""},
)
DIGITS_DECK = {
    'title': 'عرض', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
    'locale': 'ar-EG', 'minutes': 10,
    'sections': [{'title': 'قسم', 'slides': [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'one', 'type': 'statement', 'text': 'الأول'},
        {'id': 'brk', 'type': 'break', 'title': 'استراحة', 'minutes': 5,
         'text': 'نعود بعد قليل'},
        {'id': 'two', 'type': 'statement', 'text': 'الثاني'},
    ]}],
}
RELAYOUT = (
    {
        'title': 'Relayout', 'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'vote', 'type': 'vote', 'title': 'Vote', 'options': ['Yes', 'No'],
             'example': [5, 5], 'verdict': 'Verdict'},
            {'id': 'explore', 'type': 'explore', 'title': 'Slider', 'caption': 'Values',
             'x': {'label': 'Members', 'min': 0, 'max': 100, 'start': 10, 'end': 90, 'step': 5},
             'series': [{'name': 'Line', 'expr': '2*x', 'hi': True}],
             'say': 'At {x}: {a}'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Pick one',
             'options': ['A', 'B'], 'answer': 1, 'why': 'Because', 'seconds': 0},
        ]}],
    },
    {'custom.js': """
KIT.style.each = function() { window.__each = (window.__each || 0) + 1; };
KIT.style.enter = function() { window.__enter = (window.__enter || 0) + 1; };
"""},
)
END_VOTE_DECK = {
    'title': 'End vote', 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['Yes', 'No'],
         'example': [5, 5], 'verdict': 'Done'},
    ]}],
}
END_QUIZ_DECK = {
    'title': 'End quiz', 'style': 'bureau',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'quiz', 'type': 'quiz', 'question': 'Pick one',
         'options': ['A', 'B'], 'answer': 1, 'why': 'Because', 'seconds': 20},
    ]}],
}
RTL_COUNTER_DECK = {
    'title': 'عنوان', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
    'locale': 'en-US',
    'sections': [{'title': 'قسم', 'slides': [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'one', 'type': 'statement', 'text': 'الأول'},
        {'id': 'two', 'type': 'statement', 'text': 'الثاني'},
        {'id': 'three', 'type': 'statement', 'text': 'الثالث'},
    ]}],
}


def _build_one(job):
    key, deck, files, style = job
    src = BUILD_ROOT / key
    src.mkdir(parents=True, exist_ok=True)
    (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, content in (files or {}).items():
        p = src / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding='utf-8')
    out = BUILD_ROOT / (key + '.html')
    cmd = [sys.executable, str(helpers.SCRIPTS / 'build.py'), str(src), '-o', str(out)]
    if style:
        cmd += ['--style', style]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode or not out.exists():
        raise RuntimeError(f'build {key} failed: {(proc.stderr or proc.stdout)[-400:]}')
    return key


def _jobs():
    jobs = [
        ('optional', optional_deck(), None, None),
        ('words', WORDS_DECK, None, None),
        ('hash', HASH_DECK, None, None),
        ('hooks', HOOKS_DECK, _hook_files(), None),
        ('hookerrors', EVERY_HOOKS_DECK, _every_hook_files(), None),
        ('fitover', FIT_OVER[0], FIT_OVER[1], None),
        ('fitmarks', FIT_MARKS[0], FIT_MARKS[1], None),
        ('aparttitle', APART_TITLE[0], APART_TITLE[1], None),
        ('apartarabic', APART_ARABIC[0], APART_ARABIC[1], None),
        ('apartmarks', APART_MARKS[0], APART_MARKS[1], None),
        ('digits', DIGITS_DECK, None, None),
        ('relayout', RELAYOUT[0], RELAYOUT[1], None),
        ('endvote', END_VOTE_DECK, None, None),
        ('endquiz', END_QUIZ_DECK, None, None),
        ('rtlcounter', RTL_COUNTER_DECK, None, None),
    ]
    for style in STYLES:
        jobs.append(('three-%s-ltr' % style, LTR_DECK, None, style))
        jobs.append(('three-%s-rtl' % style, AR_DECK, None, style))
    return jobs


def setUpModule():
    global _pw, _browser
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_build_one, _jobs()))
    from playwright.sync_api import sync_playwright
    _pw = sync_playwright().start()
    _browser = _pw.chromium.launch()


def tearDownModule():
    global _pw, _browser
    if _browser:
        _browser.close()
        _browser = None
    if _pw:
        _pw.stop()
        _pw = None
    shutil.rmtree(BUILD_ROOT, ignore_errors=True)


@contextlib.contextmanager
def opened_deck(key, viewport=(1920, 1080)):
    page = _browser.new_page(viewport={'width': viewport[0], 'height': viewport[1]})
    deck = helpers.OpenDeck(page)
    page.on('pageerror', lambda e: deck.errors.append(str(e)))
    page.on('console', lambda m: deck.errors.append(m.text) if m.type == 'error' else None)
    page.on('request', lambda r: deck.requests.append(r.url))
    try:
        page.goto((BUILD_ROOT / (key + '.html')).resolve().as_uri())
        page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
        page.wait_for_timeout(100)
        yield deck
    finally:
        page.close()


class StateTests(unittest.TestCase):
    def test_state_gives_section_speaker_number_total_and_leaves(self):
        with opened_deck('optional') as deck:
            go(deck, 'keep1')
            st = deck.state()
            self.assertEqual(st['section'], 'One')
            self.assertEqual(st['speaker'], 'Ada')
            self.assertEqual(st['n'], 2)
            self.assertEqual(st['total'], 6)
            self.assertTrue(st['leaves'])
            self.assertFalse(st['short'])
            go(deck, 'keep3')
            st = deck.state()
            self.assertEqual(st['section'], 'Two')
            self.assertEqual(st['speaker'], 'Ben')
            self.assertEqual(st['n'], 5)
            go(deck, 'opt2')
            self.assertFalse(deck.state()['leaves'])
            go(deck, 'bk1')
            st = deck.state()
            self.assertEqual(st['section'], '')
            self.assertEqual(st['speaker'], '')
            self.assertIsNone(st['n'])
            self.assertTrue(st['leaves'])
            go(deck, 'bk2')
            self.assertFalse(deck.state()['leaves'])

    def test_next_says_uses_words(self):
        words = {
            'showFinishAnim': 'WAIT', 'showRevealAnswer': 'SHOW ANSWER',
            'showRevealResult': 'SHOW RESULT', 'showEndTalk': 'DONE TALK',
            'showEndBackup': 'DONE BACKUP', 'showSectionNext': 'COMING UP: '
        }
        deck = {
            'title': 'Words', 'style': 'bureau', 'words': words,
            'sections': [
                {'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'},
                    {'id': 'quiz', 'type': 'quiz', 'question': 'Q?',
                     'options': ['a', 'b'], 'answer': 0, 'why': 'Because', 'seconds': 0},
                    {'id': 'vote', 'type': 'vote', 'title': 'V?', 'options': ['a', 'b'],
                     'verdict': 'Done'},
                ]},
                {'title': 'Two', 'slides': [
                    {'id': 'last', 'type': 'statement', 'text': 'End'},
                ]},
            ],
            'backup': [
                {'id': 'b1', 'type': 'statement', 'text': 'Backup'},
                {'id': 'b2', 'type': 'statement', 'text': 'Backup two'},
            ],
        }
        with opened_deck('words') as deck_open:
            page = deck_open.page
            qi = index_of(deck_open, 'quiz')
            page.evaluate('(i) => KIT.show(i)', qi)
            self.assertEqual(deck_open.state()['says'], 'WAIT')
            settled(deck_open)
            self.assertEqual(deck_open.state()['says'], 'SHOW ANSWER')
            self.assertFalse(deck_open.state()['leaves'])
            page.keyboard.press('Space')
            page.wait_for_timeout(60)
            self.assertEqual(deck_open.state()['says'], 'V?')
            self.assertTrue(deck_open.state()['leaves'])
            go(deck_open, 'vote', full=False)
            settled(deck_open)
            self.assertEqual(deck_open.state()['says'], 'SHOW RESULT')
            page.keyboard.press('Space')
            page.wait_for_timeout(60)
            self.assertEqual(deck_open.state()['says'], 'COMING UP: Two')
            go(deck_open, 'last')
            self.assertEqual(deck_open.state()['says'], 'DONE TALK')
            go(deck_open, 'b1')
            self.assertEqual(deck_open.state()['says'], 'Backup two')
            go(deck_open, 'b2')
            self.assertEqual(deck_open.state()['says'], 'DONE BACKUP')


class ShortTests(unittest.TestCase):
    def test_short_query_skips_optional_everywhere(self):
        with opened_deck('optional') as deck:
            page = deck.page
            page.goto((BUILD_ROOT / 'optional.html').resolve().as_uri() + '?short')
            page.wait_for_function('document.documentElement.dataset.ready')
            page.wait_for_timeout(100)
            self.assertTrue(deck.state()['short'])
            self.assertEqual(deck.state()['total'], 4)
            go(deck, 'cover')
            visible = page.evaluate("""() => [...document.querySelectorAll('#tl .dots i')]
                .filter(d => getComputedStyle(d).display !== 'none').length""")
            self.assertEqual(visible, 4)
            self.assertEqual(page.text_content('#tl .cnt').strip(), '1 / 4')
            go(deck, 'keep1')
            self.assertEqual(deck.state()['n'], 2)
            self.assertEqual(page.text_content('#tl .cnt').strip(), '2 / 4')
            self.assertTrue(deck.state()['leaves'])
            # next skips the optional slide
            page.evaluate('KIT.next()')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'keep2')
            self.assertEqual(deck.state()['n'], 3)
            self.assertEqual(page.text_content('#tl .cnt').strip(), '3 / 4')
            # back skips the optional slide too
            page.evaluate('KIT.prev()')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'keep1')
            # the next active slide is the automatic section title
            go(deck, 'keep2')
            self.assertEqual(deck.state()['says'], 'section title: Two')
            page.evaluate('KIT.next()')
            settled(deck)
            self.assertEqual(deck.state()['type'], 'section')
            page.evaluate('KIT.next()')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'keep3')
            self.assertEqual(deck.state()['n'], 4)
            self.assertFalse(deck.state()['leaves'])
            self.assertEqual(deck.state()['says'], 'end of the talk')
            # a left-out slide can still be reached by jumping to it
            oi = go(deck, 'opt1')
            self.assertEqual(deck.state()['i'], oi)
            self.assertEqual(deck.state()['id'], 'opt1')
            self.assertTrue(deck.state()['short'])
            page.evaluate('KIT.next()')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'keep2')
            # switching off brings the optional slides back
            page.evaluate('KIT.setShort(false)')
            page.wait_for_timeout(60)
            self.assertFalse(deck.state()['short'])
            self.assertNotIn('short', page.evaluate('location.search'))
            self.assertEqual(deck.state()['total'], 6)
            go(deck, 'keep2')
            self.assertEqual(page.text_content('#tl .cnt').strip(), '4 / 6')
            page.evaluate('KIT.setShort(true)')
            page.wait_for_timeout(60)
            self.assertTrue(deck.state()['short'])
            self.assertIn('short', page.evaluate('location.search'))
            self.assertEqual(deck.state()['total'], 4)
            self.assertEqual(deck.page.evaluate(
                "[...document.querySelectorAll('#tl .dots i')]"
                ".filter(d => getComputedStyle(d).display !== 'none').length"), 4)
            # switching to short while on an optional slide moves to a kept slide
            go(deck, 'opt2')
            page.evaluate('KIT.setShort(false)')
            page.evaluate('KIT.setShort(true)')
            page.wait_for_timeout(100)
            self.assertNotEqual(deck.state()['id'], 'opt2')
            self.assertTrue(deck.state()['short'])


class HashBackupTests(unittest.TestCase):
    def test_reload_keeps_slide_and_backup_return_in_hash(self):
        with opened_deck('optional') as deck:
            page = deck.page
            go(deck, 'keep2')
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready')
            page.wait_for_timeout(100)
            self.assertEqual(deck.state()['id'], 'keep2')
            keep2_id = page.evaluate('KIT.els[KIT.state().i].id')
            page.keyboard.press('x')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'bk1')
            bk1_id = page.evaluate('KIT.els[KIT.state().i].id')
            hash1 = page.evaluate('decodeURIComponent(location.hash)')
            self.assertIn(bk1_id, hash1)
            self.assertIn(keep2_id, hash1)
            self.assertEqual(page.evaluate('localStorage.length + sessionStorage.length'), 0)
            page.keyboard.press('Space')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'bk2')
            bk2_id = page.evaluate('KIT.els[KIT.state().i].id')
            self.assertEqual(page.evaluate('localStorage.length + sessionStorage.length'), 0)
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready')
            page.wait_for_timeout(100)
            self.assertEqual(deck.state()['id'], 'bk2')
            self.assertIn(bk2_id, page.evaluate('decodeURIComponent(location.hash)'))
            self.assertIn(keep2_id, page.evaluate('decodeURIComponent(location.hash)'))
            page.keyboard.press('x')
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'keep2')

    def test_back_forward_and_hash_change(self):
        with opened_deck('optional') as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('Space')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'keep1')
            page.keyboard.press('Space')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'opt1')
            page.go_back()
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'keep1')
            page.go_back()
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'cover')
            page.go_forward()
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'keep1')
            page.go_forward()
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['id'], 'opt1')
            # a hash change to another slide works
            target = page.evaluate('KIT.els[3].id')
            page.evaluate('(id) => { location.hash = "#" + id; }', target)
            page.wait_for_timeout(120)
            self.assertEqual(deck.state()['i'], 3)
            # a hash change that resolves to the current slide does not restart it
            page.wait_for_function('!KIT.state().playing')
            before = deck.state()
            page.evaluate("""(id) => {
                history.replaceState(null, '', '#elsewhere');
                location.hash = '#' + id;
            }""", target)
            page.wait_for_timeout(120)
            after = deck.state()
            self.assertEqual(after['i'], before['i'])
            self.assertFalse(after['playing'])
            self.assertEqual(deck.errors, [])

    def test_reload_decodes_hash_with_spaces(self):
        deck_def = {
            'title': 'Hash ids', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'first', 'type': 'cover'},
                {'id': 'my slide', 'type': 'statement', 'text': 'A spaced id'},
                {'id': 'last', 'type': 'statement', 'text': 'Last'},
            ]}],
        }
        with opened_deck('hash') as deck:
            page = deck.page
            i = go(deck, 'my slide')
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready')
            page.wait_for_timeout(100)
            self.assertEqual(deck.state()['i'], i)
            self.assertEqual(deck.state()['id'], page.evaluate('KIT.els[1].id'))


class SafeHookTests(unittest.TestCase):
    def test_leave_and_next_errors_still_move_both_ways(self):
        files = {'custom.js': """
KIT_PARTS.boomLeave = () => ({ leave() { throw new Error('leave broke'); } });
KIT_PARTS.boomNext = () => ({ gate: true, next() { throw new Error('next broke'); } });
"""}
        deck_def = {
            'title': 'Broken callbacks', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'badleave', 'type': 'custom', 'html': '<p>leave</p>', 'part': 'boomLeave'},
                {'id': 'badnext', 'type': 'custom', 'html': '<p>next</p>', 'part': 'boomNext'},
                {'id': 'end', 'type': 'statement', 'text': 'End'},
            ]}],
        }
        with opened_deck('hooks') as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertEqual(deck.state()['id'], 'badleave')
            page.wait_for_timeout(700)
            page.keyboard.press('Space')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'badnext')
            page.keyboard.press('Space')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'end')
            page.keyboard.press('ArrowLeft')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'badnext')
            page.keyboard.press('ArrowLeft')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'badleave')
            page.keyboard.press('ArrowLeft')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'cover')
            self.assertEqual(deck.errors, [])

    def test_every_slide_hook_error_is_contained(self):
        files = {'custom.js': """
const origEach = KIT.style.each, origFit = KIT.style.fit, origEnter = KIT.style.enter;
KIT.style.each = function(el, slide, i, all) {
  if (el.dataset.i === '1') throw new Error('each broke');
  return origEach ? origEach.call(this, el, slide, i, all) : undefined;
};
KIT.style.fit = function(el) {
  const s = el.closest('.slide');
  if (s && s.dataset.i === '2') throw new Error('fit broke');
  return origFit ? origFit.call(this, el) : false;
};
KIT.style.enter = function(el, slide, stage) {
  if (el.dataset.i === '3') throw new Error('enter broke');
  return origEnter ? origEnter.call(this, el, slide, stage) : undefined;
};
['draw', 'reset', 'ready', 'intro', 'end', 'next', 'full', 'leave'].forEach(name => {
  const part = {};
  part[name] = function() {
    if (name === 'next') throw new Error('next broke');
    if (name === 'intro') throw new Error('intro broke');
    throw new Error(name + ' broke');
  };
  if (name === 'next') part.gate = true;
  KIT_PARTS['boom_' + name] = () => part;
});
KIT_PARTS.boom_draw = () => ({ draw() { throw new Error('draw broke'); } });
"""}
        slides = [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'bad-each', 'type': 'points', 'title': 'Each',
             'items': [{'head': 'One', 'text': 'One'}, {'head': 'Two', 'text': 'Two'}]},
            {'id': 'bad-fit', 'type': 'points', 'title': 'Fit',
             'items': [{'head': 'Two', 'text': 'Two'}, {'head': 'Three', 'text': 'Three'}]},
            {'id': 'bad-enter', 'type': 'statement', 'text': 'Enter'},
        ]
        for name in ('draw', 'reset', 'ready', 'intro', 'end', 'next', 'full', 'leave'):
            slides.append({'id': 'bad-' + name, 'type': 'custom',
                           'html': '<p>' + name + '</p>', 'part': 'boom_' + name})
        slides.append({'id': 'end', 'type': 'statement', 'text': 'End'})
        deck_def = {
            'title': 'Broken hooks', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': slides}],
        }
        with opened_deck('hookerrors') as deck:
            page = deck.page
            self.assertEqual(deck.errors, [])
            self.assertTrue(page.evaluate('Array.isArray(KIT.problems)'))
            count = page.evaluate('KIT.L.length')
            for i in range(count):
                page.evaluate('(i) => KIT.show(i)', i)
                settled(deck)
                self.assertEqual(deck.state()['i'], i)
                page.evaluate('(i) => KIT.show(i, {full: true})', i)
                page.wait_for_timeout(30)
                self.assertEqual(deck.state()['i'], i)
                self.assertFalse(deck.state()['playing'])
            self.assertEqual(deck.errors, [])


class LayoutTests(unittest.TestCase):
    def test_fit_remeasures_when_the_text_changes(self):
        files = {
            'custom.css': '.t-cover h1{font-size:60px;line-height:1;width:600px;'
                          'max-height:60px;--min:.9}',
        }
        deck_def = {
            'title': 'Fit over', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover',
                 'title': 'A long overflowing title that keeps on going'},
            ]}],
        }
        with opened_deck('fitover') as deck:
            page = deck.page
            over = page.evaluate("document.querySelector('.t-cover h1').dataset.over")
            self.assertEqual(over, '1')
            page.evaluate("""() => {
                document.querySelector('.t-cover h1').textContent = 'Short';
                document.fonts.dispatchEvent(new Event('loadingdone'));
            }""")
            page.wait_for_timeout(120)
            over = page.evaluate("document.querySelector('.t-cover h1').dataset.over")
            self.assertEqual(over, '')

    def test_fit_counts_marks_when_measuring_height(self):
        files = {
            'custom.css': ".t-cover h1{font-family:'DejaVu Sans',sans-serif;"
                          "font-size:100px;line-height:1;width:1600px;"
                          "max-height:100px;--min:.95}",
        }
        deck_def = {
            'title': 'Marks', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'title': 'بِسْمِ اللَّهِ'},
            ]}],
        }
        with opened_deck('fitmarks') as deck:
            over = deck.page.evaluate(
                "document.querySelector('.t-cover h1').dataset.over")
            self.assertEqual(over, '1')

    def test_apart_shrinks_the_title_before_the_message(self):
        files = {'custom.css': """
.t-cover h1{top:120px;inset-inline-start:90px;width:1200px;max-height:600px;
  font-size:120px;line-height:1;--min:.3}
.t-cover .sub{position:absolute;inset-inline-start:1000px;top:120px;width:760px;
  font-size:40px;line-height:1.4}
.t-cover .names{display:none}
"""}
        deck_def = {
            'title': 'Apart title', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover',
                 'title': 'Regional delivery performance review', 'subtitle': 'Message here'},
            ]}],
        }
        with opened_deck('aparttitle') as deck:
            info = deck.page.evaluate("""() => {
              const s = document.querySelector('.t-cover');
              const h = s.querySelector('h1'), sub = s.querySelector('.sub');
              const q = document.createRange(); q.selectNodeContents(h);
              const hr = q.getBoundingClientRect(), sr = sub.getBoundingClientRect();
              return {fs: parseFloat(getComputedStyle(h).fontSize),
                      hit: hr.width && sr.width && hr.left < sr.right && sr.left < hr.right
                        && hr.top < sr.bottom - 2 && sr.top < hr.bottom - 2};
            }""")
            self.assertLess(info['fs'], 119, info)
            self.assertFalse(info['hit'], info)

    def test_apart_respects_line_height_for_arabic(self):
        files = {'custom.css': """
.t-cover h1{top:176px;inset-inline-start:90px;width:1300px;max-height:600px;
  font-size:100px;line-height:2;--min:.4;font-family:'DejaVu Sans',sans-serif}
.t-cover .sub{display:none}
.t-cover .names{position:absolute;inset-inline-start:90px;top:346px;width:900px}
"""}
        deck_def = {
            'title': 'طريقتان للانتظار', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
            'names': ['ليلى حسن'],
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'title': 'طريقتان للانتظار'},
            ]}],
        }
        with opened_deck('apartarabic') as deck:
            fs = deck.page.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('.t-cover h1')).fontSize)")
            self.assertLess(fs, 99)

    def test_apart_counts_letters_with_marks(self):
        files = {'custom.css': """
.t-cover h1{top:176px;inset-inline-start:90px;width:1300px;max-height:300px;
  font-size:100px;line-height:1;--min:.4;font-family:'DejaVu Sans',sans-serif}
.t-cover .sub{display:none}
.t-cover .names{position:absolute;inset-inline-start:90px;top:296px;width:900px}
"""}
        deck_def = {
            'title': 'بِسْمِ اللَّهِ', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
            'names': ['ليلى حسن'],
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'title': 'بِسْمِ اللَّهِ'},
            ]}],
        }
        with opened_deck('apartmarks') as deck:
            fs = deck.page.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('.t-cover h1')).fontSize)")
            self.assertLess(fs, 99)


    def test_three_line_title_and_two_line_subtitle_stay_apart_in_all_styles(self):
        styles = sorted(path.parent.name for path in (helpers.KIT / 'styles').glob('*/style.css'))
        deck = {
            'title': 'A regional delivery\nperformance review\nfor every branch',
            'subtitle': 'One sentence that explains\nwhy this matters to every team',
            'event': 'Test', 'names': ['Alex Morgan'], 'lang': 'en', 'dir': 'ltr',
            'sections': [{'title': 'One', 'slides': [{'id': 'cover', 'type': 'cover'}]}],
        }
        arabic = {
            'title': 'مراجعة أداء التسليم\nالإقليمي لكل فرع\nمن الفروع في المؤسسة',
            'subtitle': 'جملة واحدة تشرح\nلماذا يهم هذا كل فريق',
            'event': 'لقاء', 'names': ['ليلى حسن'], 'lang': 'ar', 'dir': 'rtl',
            'locale': 'ar-EG', 'sections': [{'title': 'قسم', 'slides': [
                {'id': 'cover', 'type': 'cover'}]}],
        }
        for style in styles:
            for name, data in (('ltr', deck), ('rtl', arabic)):
                with self.subTest(style=style, dir=name), \
                        opened_deck(f'three-{style}-{name}') as opened:
                    opened.page.wait_for_function('!KIT.state().playing', timeout=10000)
                    info = opened.page.evaluate("""() => {
                      const slide = document.querySelector('.slide.on');
                      const h = slide.querySelector('h1'), sub = slide.querySelector('.sub');
                      const box = el => el.getBoundingClientRect();
                      const a = box(h), b = box(sub);
                      return {hit: a.left < b.right - 2 && b.left < a.right - 2
                                     && a.top < b.bottom - 4 && b.top < a.bottom - 4,
                              inside: [a, b].every(r => r.left >= -2 && r.right <= 1922
                                       && r.top >= -2 && r.bottom <= 1082)};
                    }""")
                    self.assertFalse(info['hit'], f'{style} {name}: title meets subtitle')
                    self.assertTrue(info['inside'], f'{style} {name}: title or subtitle off slide')

class LocaleDigitTests(unittest.TestCase):
    def test_counter_and_break_clock_use_the_deck_digits(self):
        deck_def = {
            'title': 'عرض', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
            'locale': 'ar-EG', 'minutes': 10,
            'sections': [{'title': 'قسم', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'one', 'type': 'statement', 'text': 'الأول'},
                {'id': 'brk', 'type': 'break', 'title': 'استراحة', 'minutes': 5,
                 'text': 'نعود بعد قليل'},
                {'id': 'two', 'type': 'statement', 'text': 'الثاني'},
            ]}],
        }
        with opened_deck('digits') as deck:
            page = deck.page
            go(deck, 'one')
            self.assertEqual(page.text_content('#tl .cnt').strip(), '٢ / ٤')
            self.assertEqual(page.evaluate(
                "getComputedStyle(document.querySelector('#tl .cnt')).direction"), 'ltr')
            go(deck, 'brk')
            self.assertEqual(page.locator('#brk .clock').inner_text(), '٥:٠٠')
            page.click('#brk .plus')
            page.wait_for_timeout(60)
            self.assertEqual(page.locator('#brk .clock').inner_text(), '٦:٠٠')
            self.assertEqual(deck.errors, [])


class RelayoutTests(unittest.TestCase):
    def test_resize_fullscreen_and_fonts_relayout_without_losing_state(self):
        files = {'custom.js': """
KIT.style.each = function() { window.__each = (window.__each || 0) + 1; };
KIT.style.enter = function() { window.__enter = (window.__enter || 0) + 1; };
"""}
        deck_def = {
            'title': 'Relayout', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'vote', 'type': 'vote', 'title': 'Vote', 'options': ['Yes', 'No'],
                 'example': [5, 5], 'verdict': 'Verdict'},
                {'id': 'explore', 'type': 'explore', 'title': 'Slider', 'caption': 'Values',
                 'x': {'label': 'Members', 'min': 0, 'max': 100, 'start': 10, 'end': 90, 'step': 5},
                 'series': [{'name': 'Line', 'expr': '2*x', 'hi': True}],
                 'say': 'At {x}: {a}'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'Pick one',
                 'options': ['A', 'B'], 'answer': 1, 'why': 'Because', 'seconds': 0},
            ]}],
        }
        with opened_deck('relayout') as deck:
            page = deck.page
            # vote: count hands, reveal the result, then resize
            go(deck, 'vote', full=False)
            settled(deck)
            plus = page.locator('.slide.t-vote .tal button[data-d="1"]').first
            plus.click()
            plus.click()
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertTrue(deck.state()['rev'])
            hands = page.locator('.slide.t-vote .tal b').first.inner_text()
            bars = page.evaluate(
                "[...document.querySelectorAll('.slide.t-vote .bar b')]"
                ".map(e => e.textContent.trim())")
            enter_before = page.evaluate('window.__enter')
            each_before = page.evaluate('window.__each')
            page.set_viewport_size({'width': 1280, 'height': 720})
            page.wait_for_timeout(250)
            self.assertGreater(page.evaluate('window.__each'), each_before)
            self.assertEqual(page.evaluate('window.__enter'), enter_before)
            self.assertEqual(deck.state()['id'], 'vote')
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(deck.state()['playing'])
            self.assertEqual(page.locator('.slide.t-vote .tal b').first.inner_text(), hands)
            self.assertEqual(page.evaluate(
                "[...document.querySelectorAll('.slide.t-vote .bar b')]"
                ".map(e => e.textContent.trim())"), bars)
            # explore: move the slider, then relayout with resize, full screen and fonts
            go(deck, 'explore', full=False)
            settled(deck)
            page.evaluate('(i) => KIT.parts[i].nudge(-5)', index_of(deck, 'explore'))
            page.wait_for_timeout(80)
            read = page.locator('.slide.t-explore .sv').inner_text()
            knob = page.evaluate(
                "document.querySelector('.slide.t-explore .knb').style.insetInlineStart")
            enter_before = page.evaluate('window.__enter')
            each_before = page.evaluate('window.__each')
            page.set_viewport_size({'width': 1024, 'height': 768})
            page.wait_for_timeout(200)
            page.evaluate("document.dispatchEvent(new Event('fullscreenchange'))")
            page.wait_for_timeout(120)
            page.evaluate("document.fonts.dispatchEvent(new Event('loadingdone'))")
            page.wait_for_timeout(120)
            self.assertGreaterEqual(page.evaluate('window.__each') - each_before, 2)
            self.assertEqual(page.evaluate('window.__enter'), enter_before)
            self.assertEqual(page.locator('.slide.t-explore .sv').inner_text(), read)
            self.assertEqual(
                page.evaluate("document.querySelector('.slide.t-explore .knb').style.insetInlineStart"),
                knob)
            self.assertFalse(deck.state()['playing'])
            page.wait_for_timeout(300)
            self.assertEqual(page.locator('.slide.t-explore .sv').inner_text(), read)
            # quiz: reveal the answer, then relayout
            go(deck, 'quiz', full=False)
            settled(deck)
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertTrue(deck.state()['rev'])
            enter_before = page.evaluate('window.__enter')
            page.evaluate("document.dispatchEvent(new Event('fullscreenchange'))")
            page.wait_for_timeout(150)
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(deck.state()['playing'])
            self.assertEqual(page.evaluate('window.__enter'), enter_before)
            self.assertEqual(deck.errors, [])


class EndTests(unittest.TestCase):
    def test_end_on_last_vote_keeps_hands_and_shows_result(self):
        deck_def = {
            'title': 'End vote', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['Yes', 'No'],
                 'example': [5, 5], 'verdict': 'Done'},
            ]}],
        }
        with opened_deck('endvote') as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('End')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'vote')
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(deck.state()['playing'])
            self.assertEqual(deck.state()['says'], 'end of the talk')
            self.assertFalse(deck.state()['leaves'])
            go(deck, 'vote', full=False)
            settled(deck)
            plus = page.locator('.tal button[data-d="1"]').first
            plus.click()
            plus.click()
            page.keyboard.press('End')
            page.wait_for_timeout(120)
            self.assertEqual(page.locator('.slide.t-vote .tal b').first.inner_text(), '2')
            self.assertTrue(deck.state()['rev'])
            self.assertIn('100%', page.locator('.slide.t-vote').inner_text())
            self.assertEqual(deck.state()['says'], 'end of the talk')
            self.assertEqual(deck.errors, [])

    def test_end_on_last_quiz_shows_answer_and_stops_the_clock(self):
        deck_def = {
            'title': 'End quiz', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'Pick one',
                 'options': ['A', 'B'], 'answer': 1, 'why': 'Because', 'seconds': 20},
            ]}],
        }
        with opened_deck('endquiz') as deck:
            page = deck.page
            go(deck, 'cover')
            page.keyboard.press('End')
            settled(deck)
            self.assertEqual(deck.state()['id'], 'quiz')
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(deck.state()['leaves'])
            cd = page.locator('.cd b')
            before = cd.evaluate('e => +e.textContent')
            page.wait_for_timeout(1200)
            self.assertEqual(cd.evaluate('e => +e.textContent'), before)
            page.keyboard.press('End')
            page.wait_for_timeout(120)
            self.assertTrue(deck.state()['rev'])
            self.assertFalse(deck.state()['playing'])
            self.assertEqual(deck.state()['says'], 'end of the talk')
            self.assertEqual(deck.errors, [])


class RtlCounterTests(unittest.TestCase):
    def test_counter_reads_left_to_right_in_rtl(self):
        deck_def = {
            'title': 'عنوان', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
            'locale': 'en-US',
            'sections': [{'title': 'قسم', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'one', 'type': 'statement', 'text': 'الأول'},
                {'id': 'two', 'type': 'statement', 'text': 'الثاني'},
                {'id': 'three', 'type': 'statement', 'text': 'الثالث'},
            ]}],
        }
        with opened_deck('rtlcounter') as deck:
            go(deck, 'two')
            info = deck.page.evaluate("""() => {
              const c = document.querySelector('#tl .cnt');
              const t = c.textContent.trim();
              const r = document.createRange();
              const out = [...t].map((ch, i) => {
                r.setStart(c.firstChild, i); r.setEnd(c.firstChild, i + 1);
                return {ch, x: r.getBoundingClientRect().left};
              });
              return {text: t, dir: getComputedStyle(c).direction, out};
            }""")
            self.assertEqual(info['text'], '3 / 4')
            self.assertEqual(info['dir'], 'ltr')
            xs = [row['x'] for row in info['out'] if row['ch'].strip()]
            self.assertEqual(xs, sorted(xs), info['out'])


if __name__ == '__main__':
    unittest.main()
