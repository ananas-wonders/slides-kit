"""Browser checks for the resilience lane: one broken slide, the talk goes on."""
import contextlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

BUILD = helpers.SCRIPTS / 'build.py'
FORCE = ['--force'] if '--force' in BUILD.read_text(encoding='utf-8') else []


@contextlib.contextmanager
def built(deck, facts=None, files=None, style=None):
    """Build a deliberately malformed deck, forcing past schema musts when build supports it."""
    tmp = Path(tempfile.mkdtemp(prefix='slides-kit-resilience-'))
    try:
        src = tmp / 'deck'
        if isinstance(deck, (str, Path)):
            shutil.copytree(Path(deck), src)
        else:
            src.mkdir()
            (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
            if facts is not None:
                (src / 'facts.json').write_text(
                    json.dumps(facts, ensure_ascii=False), encoding='utf-8')
            for name, content in (files or {}).items():
                path = src / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    path.write_bytes(content)
                else:
                    path.write_text(content, encoding='utf-8')
        out = tmp / 'deck.html'
        cmd = [sys.executable, str(BUILD), str(src), '-o', str(out)] + FORCE
        if style:
            cmd += ['--style', style]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if done.returncode:
            raise RuntimeError(
                f'build failed ({done.returncode}):\n{(done.stderr or done.stdout)[-800:]}')
        yield out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def make_deck(slides, **extra):
    deck = {
        'title': 'Resilience',
        'subtitle': 'A deck that must still open',
        'style': 'bureau',
        'sections': [{'title': 'One', 'slides': slides}],
    }
    deck.update(extra)
    return deck


def slide_index(page, raw_id):
    return page.evaluate('(id) => KIT.L.findIndex(s => s.id === id)', raw_id)


@contextlib.contextmanager
def browser_page(init_script=None):
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={'width': 1920, 'height': 1080})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        if init_script:
            page.add_init_script(init_script)
        yield page, errors, context
    finally:
        if browser:
            browser.close()
        pw.stop()


def edit_deck_source(html, mutate, name='edited.html'):
    text = Path(html).read_text(encoding='utf-8')
    pattern = re.compile(
        r'(<script type="application/json" id="deck-source">)(.*?)(</script>)', re.S)
    match = pattern.search(text)
    data = json.loads(match.group(2))
    mutate(data['deck'])
    encoded = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
    out = Path(html).with_name(name)
    out.write_text(text[:match.start(2)] + encoded + text[match.end(2):], encoding='utf-8')
    return out


def strip_sections(html):
    return edit_deck_source(html, lambda deck: deck.pop('sections', None), 'no-sections.html')


def strip_slides(html, index=0):
    return edit_deck_source(
        html, lambda deck: deck['sections'][index].pop('slides', None), 'no-slides.html')


class BrokenSlideTests(unittest.TestCase):
    def test_broken_explore_shows_plain_version_and_deck_goes_on(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'},
            {'id': 'bad', 'type': 'explore', 'title': 'How the queue grows',
             'caption': 'Waiting time',
             'x': {'label': 'Counters', 'min': 0, 'max': 10},
             'series': [{'name': 'Three lines', 'expr': '2*x + ('}],
             'say': 'At {x} the wait is {a}.', 'notes': 'Speaker note.'},
            {'id': 'end', 'type': 'statement', 'text': 'Still here'},
        ])
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertTrue(page.evaluate('Array.isArray(KIT.problems)'))
            self.assertEqual(opened.errors, [])
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['slide'] == 'bad' for p in problems), problems)
            for entry in problems:
                self.assertTrue({'slide', 'what', 'error'} <= set(entry), entry)
                self.assertIsInstance(entry['error'], str)
            slide = page.evaluate("""() => {
                const e = KIT.els[1];
                return {broken: e.classList.contains('broken'), text: e.textContent,
                        classes: e.className};
            }""")
            self.assertTrue(slide['broken'])
            self.assertIn('How the queue grows', slide['text'])
            self.assertIn('Waiting time', slide['text'])
            self.assertIn('Counters', slide['text'])
            self.assertIn('Three lines', slide['text'])
            for leftover in ('{x}', '{a}', '0 - 10', 'At {x}'):
                self.assertNotIn(leftover, slide['text'])
            self.assertNotIn('error', slide['text'].lower())
            self.assertNotIn('undefined', slide['text'])
            self.assertNotIn('SyntaxError', slide['text'])
            self.assertNotIn('t-explore', slide['classes'])
            page.evaluate('KIT.show(0, {full: true})')
            page.wait_for_timeout(80)
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertEqual(page.evaluate('KIT.els[KIT.state().i].id'), 'bad')
            page.wait_for_timeout(80)
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertEqual(page.evaluate('KIT.els[KIT.state().i].id'), 'bad')
            page.keyboard.press('Space')
            page.wait_for_timeout(120)
            self.assertEqual(page.evaluate('KIT.els[KIT.state().i].id'), 'end')
            self.assertEqual(opened.errors, [])

    def test_broken_chart_without_points_shows_plain_numbers(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover'},
            {'id': 'chartbad', 'type': 'chart', 'title': 'Bad chart',
             'caption': 'Some values',
             'series': [{'name': 'Line A'}]},
            {'id': 'end', 'type': 'statement', 'text': 'Still here'},
        ])
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertEqual(opened.errors, [])
            slide = page.evaluate("""() => {
                const e = KIT.els[1];
                return {broken: e.classList.contains('broken'), text: e.textContent};
            }""")
            self.assertTrue(slide['broken'])
            self.assertIn('Bad chart', slide['text'])
            self.assertIn('Line A', slide['text'])
            self.assertNotIn('Cannot read', slide['text'])
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['slide'] == 'chartbad' and p['what'] == 'draw'
                                for p in problems), problems)

    def test_broken_art_shows_statement_plain(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover'},
            {'id': 'artbad', 'type': 'statement', 'text': 'Main sentence',
             'sub': 'Sub line', 'art': 'boomart'},
            {'id': 'end', 'type': 'statement', 'text': 'Still here'},
        ])
        files = {'custom.js': "KIT_ART.boomart = () => { throw new Error('art boom'); };"}
        with built(deck, files=files) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertEqual(opened.errors, [])
            slide = page.evaluate("""() => {
                const e = KIT.els[1];
                return {broken: e.classList.contains('broken'), text: e.textContent};
            }""")
            self.assertTrue(slide['broken'])
            self.assertIn('Main sentence', slide['text'])
            self.assertIn('Sub line', slide['text'])
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['slide'] == 'artbad' for p in problems), problems)

    def test_style_fit_errors_show_plain_content_in_style(self):
        slides = [
            {'id': 'cover', 'type': 'cover', 'title': 'Cover title'},
            {'id': 'pts', 'type': 'points', 'title': 'Three reasons',
             'items': [{'icon': 'check', 'head': 'First head', 'text': 'First text.'},
                       {'icon': 'check', 'head': 'Second head', 'text': 'Second text.'}]},
            {'id': 'stp', 'type': 'steps', 'title': 'Switch plan',
             'items': [{'when': 'First', 'head': 'Mark entry', 'text': 'One door.'},
                       {'when': 'Then', 'head': 'Guide line', 'text': 'One queue.'}]},
            {'id': 'cmp', 'type': 'compare', 'title': 'Before and after',
             'a': {'head': 'Before', 'value': '27', 'unit': 'min', 'text': 'Slow.'},
             'b': {'head': 'After', 'value': '8', 'unit': 'min', 'text': 'Fast.'},
             'verdict': 'Sharing wins.'},
            {'id': 'cht', 'type': 'chart', 'title': 'Wait by counter', 'caption': 'Minutes',
             'unit': '%', 'data': [{'label': 'Alpha', 'value': 12, 'show': '12'},
                                   {'label': 'Beta', 'value': 34}]},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you'},
        ]
        custom = """
KIT.style.fit = function (el) {
  const s = el && el.closest && el.closest('.slide');
  if (s && ['pts', 'stp', 'cmp', 'cht'].includes(s.id)) throw new Error('fit ' + s.id);
  return false;
};
"""
        with built(make_deck(slides), files={'custom.js': custom}) as html, \
                helpers.opened(html) as opened:
            page = opened.page
            self.assertEqual(opened.errors, [])
            info = page.evaluate("""() => KIT.els.map(e => ({
                id: e.id, cls: e.className, text: e.textContent,
                bg: getComputedStyle(e).backgroundColor,
                color: getComputedStyle(e).color
            }))""")
            by_id = {x['id']: x for x in info}
            self.assertFalse(by_id['cover']['cls'].find('broken') >= 0)
            expected = {
                'pts': ['Three reasons', 'First head', 'First text.', 'Second head',
                        'Second text.'],
                'stp': ['Switch plan', 'First', 'Mark entry', 'One door.', 'Then',
                        'Guide line', 'One queue.'],
                'cmp': ['Before and after', 'Before', '27', 'min', 'Slow.', 'After',
                        '8', 'Fast.', 'Sharing wins.'],
                'cht': ['Wait by counter', 'Minutes', 'Alpha', '12', 'Beta', '34'],
            }
            for sid, wanted in expected.items():
                slide = by_id[sid]
                self.assertIn('broken', slide['cls'])
                self.assertNotIn('t-' + {'pts': 'points', 'stp': 'steps', 'cmp': 'compare',
                                          'cht': 'chart'}[sid], slide['cls'])
                self.assertEqual(slide['bg'], by_id['thanks']['bg'], sid)
                self.assertEqual(slide['color'], by_id['thanks']['color'], sid)
                for text in wanted:
                    self.assertIn(text, slide['text'], f'{sid}: missing {text!r}')
                for bad in ('Error', 'error', 'undefined', 'Cannot', 'fit pts', 'fit cht'):
                    self.assertNotIn(bad, slide['text'], sid)
            fonts = page.evaluate("""() => ({
                healthy: getComputedStyle(document.querySelector('.t-cover h1')).fontFamily,
                broken: getComputedStyle(document.querySelector('#pts .pn-title')).fontFamily
            })""")
            self.assertEqual(fonts['broken'], fonts['healthy'])
            problems = page.evaluate('KIT.problems')
            self.assertTrue(all(p['what'] == 'fit' for p in problems), problems)
            self.assertEqual({p['slide'] for p in problems}, {'pts', 'stp', 'cmp', 'cht'})


class PartAndCallbackTests(unittest.TestCase):
    METHODS = ['factory', 'draw', 'reset', 'ready', 'intro', 'introasync', 'end', 'next',
               'full', 'leave', 'nudge', 'key', 'async', 'nextasync']

    def test_every_part_callback_error_is_contained(self):
        slides = [{'id': 'cover', 'type': 'cover'}]
        for name in self.METHODS:
            slides.append({'id': name, 'type': 'custom', 'title': 'Slide ' + name,
                           'html': f'<p>Body {name}</p>', 'part': 'bad' + name})
        slides.append({'id': 'end', 'type': 'statement', 'text': 'Still here'})
        custom = """
KIT_PARTS.badfactory = () => { throw new Error('factory boom'); };
KIT_PARTS.baddraw = () => ({ draw() { throw new Error('draw boom'); } });
KIT_PARTS.badreset = () => ({ reset() { throw new Error('reset boom'); } });
KIT_PARTS.badready = () => ({ ready() { throw new Error('ready boom'); } });
KIT_PARTS.badintro = () => ({ intro() { throw new Error('intro boom'); } });
KIT_PARTS.badintroasync = () => ({ intro() {
  return Promise.reject(new Error('intro async boom')); } });
KIT_PARTS.badend = () => ({ end() { throw new Error('end boom'); } });
KIT_PARTS.badnext = () => ({ gate: true, next() { throw new Error('next boom'); } });
KIT_PARTS.badfull = () => ({ full() { throw new Error('full boom'); } });
KIT_PARTS.badleave = () => ({ leave() { throw new Error('leave boom'); } });
KIT_PARTS.badnudge = () => ({ nudge() { throw new Error('nudge boom'); } });
KIT_PARTS.badkey = () => ({ key() { throw new Error('key boom'); } });
KIT_PARTS.badasync = () => ({ draw() { return Promise.reject(new Error('async boom')); } });
KIT_PARTS.badnextasync = () => ({ gate: true,
  next() { return Promise.reject(new Error('next async boom')); } });
"""
        with built(make_deck(slides), files={'custom.js': custom}) as html, \
                helpers.opened(html) as opened:
            page = opened.page
            page.wait_for_timeout(200)
            self.assertEqual(opened.errors, [])
            for name in ('factory', 'draw', 'async'):
                idx = slide_index(page, name)
                self.assertGreater(idx, 0, name)
                broken = page.evaluate(
                    '(i) => ({broken: KIT.els[i].classList.contains("broken"),'
                    ' text: KIT.els[i].textContent})', idx)
                self.assertTrue(broken['broken'], f'{name} was not marked broken')
                self.assertIn('Slide ' + name, broken['text'])
                self.assertIn('Body ' + name, broken['text'])
                for bad in ('boom', 'Error', 'undefined'):
                    self.assertNotIn(bad, broken['text'], f'{name} shows technical text')
            # Phases that run after the slide is on or on the next press.
            for name in ('reset', 'ready', 'intro', 'introasync', 'end', 'next', 'full',
                         'leave', 'nudge', 'key', 'nextasync'):
                idx = slide_index(page, name)
                page.evaluate('(i) => KIT.show(i)', idx)
                page.wait_for_timeout(900 if name in ('ready', 'next', 'nextasync') else 80)
                if name in ('intro', 'introasync', 'end'):
                    state = page.evaluate('KIT.state()')
                    self.assertIn(state['i'], (idx, idx + 1), name)
                if name == 'nudge':
                    page.keyboard.press('+')
                    page.wait_for_timeout(50)
                if name == 'key':
                    page.evaluate('(i) => KIT.parts[i].key({})', idx)
                    page.wait_for_timeout(50)
                if name in ('intro', 'introasync', 'end'):
                    before = page.evaluate('KIT.state().i')
                    page.keyboard.press('Space')
                    page.wait_for_timeout(60)
                    page.keyboard.press('Space')
                    page.wait_for_timeout(100)
                    self.assertNotEqual(page.evaluate('KIT.state().i'), before, name)
                    continue
                if name in ('next', 'nextasync'):
                    before = page.evaluate('KIT.state().i')
                    page.keyboard.press('Space')
                    page.wait_for_timeout(120)
                    self.assertGreater(page.evaluate('KIT.state().i'), before, name)
                    continue
                if name == 'leave':
                    page.evaluate('(i) => KIT.show(i)', idx + 1)
                    page.wait_for_timeout(60)
                    self.assertTrue(page.evaluate(
                        '(i) => KIT.els[i].classList.contains("broken")', idx))
                    continue
                if name == 'full':
                    page.evaluate('(i) => KIT.show(i, {full: true})', idx)
                    page.wait_for_timeout(80)
                self.assertTrue(page.evaluate(
                    '(i) => KIT.els[i].classList.contains("broken")', idx), name)
            page.wait_for_timeout(120)
            self.assertEqual(opened.errors, [])
            problems = page.evaluate('KIT.problems')
            for name in self.METHODS:
                expected_what = {
                    'factory': 'part', 'draw': 'draw', 'reset': 'reset', 'ready': 'ready',
                    'intro': 'intro', 'introasync': 'intro', 'end': 'end', 'next': 'next',
                    'full': 'full', 'leave': 'leave', 'nudge': 'nudge', 'key': 'key',
                    'async': 'draw', 'nextasync': 'next'
                }[name]
                self.assertTrue(any(p['slide'] == name and p['what'] == expected_what
                                    for p in problems), f'{name}: {problems}')

    def test_rejected_style_hook_promise_marks_slide(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover'},
            {'id': 'later', 'type': 'statement', 'text': 'Later sentence'},
        ])
        custom = """
KIT.style.each = function (el, slide) {
  if (slide && slide.id === 'later') return Promise.reject(new Error('each async'));
};
"""
        with built(deck, files={'custom.js': custom}) as html, \
                helpers.opened(html) as opened:
            page = opened.page
            page.wait_for_timeout(150)
            self.assertTrue(page.evaluate(
                "KIT.els[1].classList.contains('broken')"))
            self.assertIn('Later sentence', page.evaluate('KIT.els[1].textContent'))
            self.assertTrue(any(p['what'] == 'each' and 'each async' in p['error']
                                for p in page.evaluate('KIT.problems')))
            self.assertEqual(opened.errors, [])

    def test_never_ending_intro_and_timer_release_in_two_presses(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover'},
            {'id': 'loop', 'type': 'custom', 'title': 'Loop',
             'html': '<p>Loop body</p>', 'part': 'loop'},
            {'id': 'timer', 'type': 'custom', 'title': 'Timer',
             'html': '<p>Timer body</p>', 'part': 'timer'},
            {'id': 'end', 'type': 'statement', 'text': 'End'},
        ])
        custom = """
KIT_PARTS.loop = () => ({ intro() { window.__loop = (window.__loop || 0) + 1; } });
KIT_PARTS.timer = () => ({ intro() { window.__timer = setInterval(() => {}, 1000); } });
"""
        with built(deck, files={'custom.js': custom}) as html, \
                helpers.opened(html) as opened:
            page = opened.page
            loop_i = slide_index(page, 'loop')
            timer_i = slide_index(page, 'timer')
            end_i = slide_index(page, 'end')
            page.evaluate('(i) => KIT.show(i)', loop_i)
            page.wait_for_timeout(120)
            self.assertTrue(page.evaluate('KIT.state().playing'))
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            state = page.evaluate('KIT.state()')
            self.assertFalse(state['playing'])
            self.assertEqual(state['i'], loop_i)
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate('KIT.state().i'), timer_i)
            page.wait_for_timeout(120)
            self.assertTrue(page.evaluate('KIT.state().playing'))
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            state = page.evaluate('KIT.state()')
            self.assertFalse(state['playing'])
            self.assertEqual(state['i'], timer_i)
            page.keyboard.press('Space')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate('KIT.state().i'), end_i)
            self.assertEqual(opened.errors, [])


class StartTests(unittest.TestCase):
    def test_slow_fonts_start_after_three_seconds_and_lay_out_again(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover'},
            {'id': 'counter', 'type': 'custom', 'title': 'Counter',
             'html': '<p>Body</p>', 'part': 'counter'},
        ])
        custom = 'KIT_PARTS.counter = () => ({ draw() { window.__draws = (window.__draws || 0) + 1; } });'
        init = ("Object.defineProperty(document,'fonts',{value:"
                "{ready:new Promise(r=>{window.__fontsResolve=r;})}});")
        with built(deck, files={'custom.js': custom}) as html, \
                browser_page(init) as (page, errors, context):
            started = time.monotonic()
            page.goto(Path(html).resolve().as_uri())
            page.wait_for_timeout(250)
            page.keyboard.press('Space')
            page.keyboard.press('ArrowRight')
            page.keyboard.press('p')
            page.wait_for_timeout(100)
            self.assertIsNone(page.evaluate("document.documentElement.dataset.ready || null"))
            self.assertEqual(len([p for p in context.pages if not p.is_closed()]), 1)
            page.wait_for_function("document.documentElement.dataset.ready === '1'", timeout=4500)
            elapsed = time.monotonic() - started
            self.assertGreater(elapsed, 2.0)
            self.assertLess(elapsed, 4.6)
            self.assertEqual(errors, [])
            self.assertEqual(page.evaluate('KIT.problems'), [])
            self.assertEqual(page.evaluate('window.__draws'), 1)
            self.assertEqual(page.evaluate('KIT.state().i'), 0)
            page.evaluate('window.__fontsResolve()')
            page.wait_for_function('window.__draws >= 2', timeout=2000)
            page.wait_for_timeout(80)
            self.assertEqual(page.evaluate("document.documentElement.dataset.ready"), '1')
            self.assertEqual(page.evaluate('KIT.state().i'), 0)
            self.assertEqual(errors, [])

    def test_font_failure_still_sets_ready_and_records_problem(self):
        deck = make_deck([{'id': 'cover', 'type': 'cover'}])
        init = ("Object.defineProperty(document,'fonts',{value:{ready:new Promise((_, reject) =>"
                " setTimeout(() => reject(new Error('font load failed')), 50))}});")
        with built(deck) as html, browser_page(init) as (page, errors, _):
            page.goto(Path(html).resolve().as_uri())
            page.wait_for_function("document.documentElement.dataset.ready === '1'", timeout=3000)
            self.assertEqual(page.evaluate('KIT.state().i'), 0)
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['what'] == 'fonts' and p['slide'] == '-'
                                for p in problems), problems)
            self.assertEqual(errors, [])

    def test_custom_js_and_css_errors_do_not_stop_the_deck(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover', 'title': 'Cover'},
            {'id': 'second', 'type': 'statement', 'text': 'Second slide'},
        ])
        files = {
            'custom.js': "throw new Error('custom level failure');",
            'custom.css': '#stage { color: ; } @media ( { .x { background: url( }',
        }
        with built(deck, files=files) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertTrue(page.evaluate("document.documentElement.dataset.ready"))
            self.assertEqual(page.evaluate('KIT.L.length'), 2)
            self.assertNotIn('broken', page.evaluate('KIT.els[0].className'))
            page.evaluate('KIT.show(1, {full: true})')
            page.wait_for_timeout(80)
            self.assertEqual(page.evaluate('KIT.state().i'), 1)
            self.assertIn('Second slide', page.evaluate("document.querySelector('.slide.on').innerText"))
            self.assertTrue(opened.errors, 'the broken custom.js should be reported by the browser')

    def test_custom_js_syntax_error_is_listed_in_problems(self):
        deck = make_deck([
            {'id': 'cover', 'type': 'cover', 'title': 'Cover'},
            {'id': 'second', 'type': 'statement', 'text': 'Second slide'},
        ])
        files = {'custom.js': 'const broken = ;'}
        with built(deck, files=files) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertTrue(page.evaluate("document.documentElement.dataset.ready"))
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['what'] == 'custom.js' and p['slide'] == '-'
                                for p in problems), problems)
            page.evaluate('KIT.show(1, {full: true})')
            page.wait_for_timeout(80)
            self.assertEqual(page.evaluate('KIT.state().i'), 1)


class MissingDataTests(unittest.TestCase):
    def test_empty_sections_gives_empty_working_deck(self):
        deck = {'title': 'Empty deck', 'sections': []}
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertEqual(page.evaluate('KIT.L.length'), 0)
            self.assertEqual(page.evaluate('KIT.MAIN'), 0)
            state = page.evaluate('KIT.state()')
            self.assertEqual(state['i'], -1)
            page.keyboard.press('Space')
            page.keyboard.press('ArrowRight')
            page.keyboard.press('End')
            page.wait_for_timeout(100)
            self.assertEqual(opened.errors, [])
            self.assertEqual(page.evaluate('KIT.problems'), [])

    def test_missing_sections_key_gives_empty_working_deck(self):
        deck = make_deck([{'id': 'cover', 'type': 'cover'}])
        with built(deck) as html:
            stripped = strip_sections(html)
            with helpers.opened(stripped) as opened:
                page = opened.page
                self.assertEqual(page.evaluate('KIT.L.length'), 0)
                page.keyboard.press('Space')
                page.wait_for_timeout(100)
                self.assertEqual(opened.errors, [])
                self.assertEqual(page.evaluate('KIT.problems'), [])

    def test_missing_slides_and_items_gives_empty_working_deck(self):
        deck = {
            'title': 'Missing lists',
            'sections': [
                {'title': 'Empty section', 'slides': [
                    {'id': 'gone', 'type': 'statement', 'text': 'Removed.'}]},
                {'title': 'Second', 'slides': [
                    {'id': 'pts', 'type': 'points', 'title': 'No items here'},
                    {'id': 'stp', 'type': 'steps', 'title': 'No steps here'},
                    {'id': 'last', 'type': 'statement', 'text': 'Last line'},
                ]},
            ],
        }
        with built(deck) as html:
            stripped = strip_slides(html, 0)
            with helpers.opened(stripped) as opened:
                page = opened.page
                types = page.evaluate('KIT.L.map(s => s.type)')
                self.assertEqual(types, ['section', 'points', 'steps', 'statement'])
                self.assertEqual(page.evaluate('KIT.problems'), [])
                self.assertEqual(page.evaluate(
                    "document.querySelectorAll('.slide.broken').length"), 0)
                self.assertIn('No items here', page.evaluate('KIT.els[1].textContent'))
                self.assertIn('No steps here', page.evaluate('KIT.els[2].textContent'))
                page.evaluate('KIT.show(3, {full: true})')
                page.wait_for_timeout(80)
                self.assertIn('Last line',
                              page.evaluate("document.querySelector('.slide.on').innerText"))
                self.assertEqual(opened.errors, [])
        with built(make_deck([{'id': 'cover', 'type': 'cover'}])) as html:
            stripped = strip_slides(html, 0)
            with helpers.opened(stripped) as opened:
                self.assertEqual(opened.page.evaluate('KIT.L.length'), 0)
                self.assertEqual(opened.page.evaluate('KIT.problems'), [])
                self.assertEqual(opened.errors, [])


class HandoverTests(unittest.TestCase):
    def test_handover_line_comes_from_previous_section(self):
        deck = {
            'title': 'Handover',
            'sections': [
                {'title': 'First', 'handover_line': 'First to second.',
                 'slides': [{'id': 'cover', 'type': 'cover'}]},
                {'title': 'Second', 'speaker': 'Sam',
                 'handover_line': 'Second to third.',
                 'slides': [{'id': 'mid', 'type': 'statement', 'text': 'Mid'}]},
                {'title': 'Third', 'slides': [{'id': 'end', 'type': 'thanks'}]},
            ],
        }
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            rows = page.evaluate(
                'KIT.L.map(s => ({type: s.type, title: s.title, speaker: s.speaker, '
                'auto: !!s.auto, notes: s.notes}))')
            auto = [r for r in rows if r['auto']]
            self.assertEqual(len(auto), 2)
            self.assertEqual(auto[0]['title'], 'Second')
            self.assertEqual(auto[0]['speaker'], 'Sam')
            self.assertEqual(auto[0]['notes'], 'First to second.')
            self.assertEqual(auto[1]['title'], 'Third')
            self.assertEqual(auto[1]['notes'], 'Second to third.')
            self.assertEqual(rows[0]['type'], 'cover')
            self.assertEqual(opened.errors, [])

    def test_old_handover_text_and_no_line(self):
        deck = {
            'title': 'Old handover',
            'sections': [
                {'title': 'First', 'handover': 'Old text line.',
                 'slides': [{'id': 'cover', 'type': 'cover'}]},
                {'title': 'Second', 'slides': [{'id': 'mid', 'type': 'statement',
                                                'text': 'Mid'}]},
                {'title': 'Third', 'slides': [{'id': 'end', 'type': 'thanks'}]},
            ],
        }
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            notes = page.evaluate(
                'KIT.L.filter(s => s.auto).map(s => s.notes)')
            self.assertEqual(notes, ['Old text line.', ''])

    def test_handover_false_leaves_out_the_section_titles(self):
        deck = {
            'title': 'No handover slides',
            'handover': False,
            'sections': [
                {'title': 'First', 'handover_line': 'Line one.',
                 'slides': [{'id': 'cover', 'type': 'cover'}]},
                {'title': 'Second', 'slides': [{'id': 'end', 'type': 'thanks'}]},
            ],
        }
        with built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertEqual(page.evaluate('KIT.L.map(s => s.type)'), ['cover', 'thanks'])


class IdTests(unittest.TestCase):
    RAW = ['cover', 'my slide', 'a/b', 'note', 'tl', 'stage', 's1', 'dup', 'dup', None,
           'مرحبا', 'x y']
    SLIDES = [
        {'id': 'cover', 'type': 'cover', 'title': 'Cover'},
        {'id': 'my slide', 'type': 'statement', 'title': 'Space id', 'text': 'Space.'},
        {'id': 'a/b', 'type': 'statement', 'title': 'Slash id', 'text': 'Slash.'},
        {'id': 'note', 'type': 'statement', 'title': 'Note id', 'text': 'Note.'},
        {'id': 'tl', 'type': 'statement', 'title': 'Tl id', 'text': 'Tl.'},
        {'id': 'stage', 'type': 'statement', 'title': 'Stage id', 'text': 'Stage.'},
        {'id': 's1', 'type': 'statement', 'title': 'Auto id', 'text': 'Auto.'},
        {'id': 'dup', 'type': 'statement', 'title': 'Dup one', 'text': 'One.'},
        {'id': 'dup', 'type': 'statement', 'title': 'Dup two', 'text': 'Two.'},
        {'type': 'statement', 'title': 'No id', 'text': 'None.'},
        {'id': 'مرحبا', 'type': 'statement', 'title': 'Arabic id', 'text': 'Arabic.'},
        {'id': 'x y', 'type': 'statement', 'title': 'Other space', 'text': 'Other.'},
    ]

    def test_ids_are_safe_unique_and_raw_ids_stay_in_L(self):
        with built(make_deck(self.SLIDES)) as html, helpers.opened(html) as opened:
            page = opened.page
            raw = page.evaluate('KIT.L.map(s => s.id === undefined ? null : s.id)')
            self.assertEqual(raw, self.RAW)
            ids = page.evaluate('KIT.els.map(e => e.id)')
            self.assertEqual(len(set(ids)), len(ids))
            self.assertEqual(ids[0], 'cover')
            safe = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]*$')
            for id_ in ids:
                self.assertRegex(id_, safe)
                self.assertNotIn(id_, ('note', 'tl', 'stage'))
                self.assertIsNone(re.match(r'^s\d+$', id_), id_)
            self.assertTrue(page.evaluate(
                'KIT.els.every(e => document.getElementById(e.id) === e)'))
            self.assertEqual(page.evaluate("document.getElementById('tl').tagName"), 'NAV')
            self.assertEqual(page.evaluate("document.getElementById('stage').tagName"), 'MAIN')
            note_tag = page.evaluate(
                "document.getElementById('note') ? document.getElementById('note').tagName : null")
            self.assertNotEqual(note_tag, 'SECTION')
            self.assertEqual(opened.errors, [])

    def test_hash_links_open_the_right_slide_and_reload_keeps_place(self):
        with built(make_deck(self.SLIDES)) as html, helpers.opened(html) as opened:
            page = opened.page
            uri = Path(html).resolve().as_uri()
            cases = [
                ('#my%20slide', 1, 'Space.'),
                ('#a%2Fb', 2, 'Slash.'),
                ('#note', 3, 'Note.'),
                ('#tl', 4, 'Tl.'),
                ('#s1', 6, 'Auto.'),
                ('#%D9%85%D8%B1%D8%AD%D8%A8%D8%A7', 10, 'Arabic.'),
            ]
            for hash_, index, text in cases:
                page.goto(uri + hash_)
                page.wait_for_function("document.documentElement.dataset.ready === '1'")
                page.wait_for_timeout(80)
                state = page.evaluate('KIT.state()')
                self.assertEqual(state['i'], index, hash_)
                self.assertIn(text, page.evaluate("document.querySelector('.slide.on').innerText"))
            for index, text in ((8, 'Two.'), (9, 'None.')):
                page.goto(uri)
                page.wait_for_function("document.documentElement.dataset.ready === '1'")
                page.evaluate('(i) => KIT.show(i, {full: true})', index)
                page.wait_for_timeout(80)
                page.reload()
                page.wait_for_function("document.documentElement.dataset.ready === '1'")
                page.wait_for_timeout(80)
                self.assertEqual(page.evaluate('KIT.state().i'), index, text)
                self.assertIn(text, page.evaluate("document.querySelector('.slide.on').innerText"))
            page.goto(uri)
            page.wait_for_function("document.documentElement.dataset.ready === '1'")
            page.evaluate("location.hash = '#my slide'")
            page.wait_for_timeout(120)
            self.assertEqual(page.evaluate('KIT.state().i'), 1)
            self.assertEqual(opened.errors, [])
            self.assertEqual(page.evaluate('KIT.problems'), [])


if __name__ == '__main__':
    unittest.main()
