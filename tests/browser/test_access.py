"""Browser tests for the access lane: announcements, AX tree, focus, reduced motion,
print, RTL mirroring and zoom. Chromium's own accessibility tree is used through CDP;
no real screen reader was used."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
STYLES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))


def talk():
    return {'title': 'Talk title', 'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'title': 'First cover', 'notes': 'note text'},
        {'id': 'pts', 'type': 'points', 'title': 'Points title', 'items': [
            {'icon': 'clock', 'head': 'Point one head', 'text': 'Point one body'},
            {'icon': 'coins', 'head': 'Point two head', 'text': 'Point two body'},
            {'icon': 'users', 'head': 'Point three head', 'text': 'Point three body'},
        ], 'notes': 'note text'},
        {'id': 'vote', 'type': 'vote', 'title': 'Vote title', 'options': ['Yes option', 'No option'],
         'example': [2, 1], 'verdict': 'Vote verdict', 'notes': 'note text'},
    ]}]}


def print_deck(n):
    slides = [{'id': 'cover', 'type': 'cover', 'title': 'Print cover',
               'notes': 'secret speaker note'}]
    for k in range(2, n + 1):
        if k == 3:
            slides.append({'id': 'q', 'type': 'quiz', 'question': 'Why is that?',
                           'options': ['Wrong answer', 'Right answer'], 'answer': 1,
                           'seconds': 97, 'why': 'Answer why text', 'notes': 'note text'})
        elif k == 4:
            slides.append({'id': 'v', 'type': 'vote', 'title': 'Vote slide',
                           'options': ['Vote A', 'Vote B'], 'example': [2, 1],
                           'verdict': 'Vote verdict right edge', 'notes': 'note text'})
        elif k == 5:
            slides.append({'id': 'ex', 'type': 'explore', 'title': 'Explore slide',
                           'caption': 'Explore caption',
                           'x': {'label': 'CONTROL_SENTINEL', 'min': 0, 'max': 10,
                                 'start': 0, 'end': 7, 'step': 1},
                           'series': [{'name': 'Line', 'expr': 'x*2'}],
                           'say': 'At {x}: {a}.', 'notes': 'note text'})
        elif k == 6:
            slides.append({'id': 'pts', 'type': 'points', 'title': 'Step slide',
                           'items': [
                               {'icon': 'clock', 'head': 'Step one head', 'text': 'Step one body'},
                               {'icon': 'coins', 'head': 'Step two head', 'text': 'Step two body'},
                               {'icon': 'users', 'head': 'Step three head', 'text': 'Step three body'},
                           ], 'notes': 'note text'})
        else:
            slides.append({'id': f's{k}', 'type': 'statement', 'text': f'Slide number {k}',
                           'sub': 'right edge sentinel', 'notes': 'note text'})
    words = {'hands': 'HANDS_SENTINEL', 'example': 'EXAMPLE_SENTINEL'}
    return {'title': 'Print deck', 'words': words,
            'sections': [{'title': 'One', 'slides': slides}]}


def ax_nodes(page):
    """Non-ignored nodes from Chromium's full accessibility tree."""
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send('Accessibility.enable')
        tree = cdp.send('Accessibility.getFullAXTree')
    finally:
        cdp.detach()
    return [((node.get('role') or {}).get('value', ''),
             (node.get('name') or {}).get('value', ''))
            for node in tree['nodes'] if not node.get('ignored')]


def ax_has(nodes, text):
    return any(text in name for _, name in nodes)


def rgb_values(text):
    out = []
    for match in re.finditer(r'rgba?\(([^)]+)\)', text or ''):
        parts = [float(v) for v in re.split(r'[,\s/]+', match.group(1).strip()) if v]
        out.append(tuple(int(round(v)) for v in parts[:3]))
    return out


def luminance(rgb):
    values = []
    for value in rgb:
        v = value / 255.0
        values.append(v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4)
    return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def pdf_pages(path):
    data = Path(path).read_bytes()
    if shutil.which('pdfinfo'):
        info = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True).stdout
        match = re.search(r'^Pages:\s+(\d+)', info, re.M)
        if match:
            return int(match.group(1))
    return len(re.findall(rb'/Type\s*/Page\b', data))


def pdf_text(path):
    if not shutil.which('pdftotext'):
        return None
    p = subprocess.run(['pdftotext', str(path), '-'], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def pdf_mean(path, page_no, out_dir):
    if not shutil.which('pdftoppm'):
        return None
    from PIL import Image
    stem = Path(out_dir) / f'page-{page_no}'
    subprocess.run(['pdftoppm', '-f', str(page_no), '-l', str(page_no),
                    '-singlefile', '-r', '20', '-png', str(path), str(stem)],
                   check=True, capture_output=True)
    im = Image.open(str(stem) + '.png').convert('RGB').resize((8, 8))
    pixels = list(im.get_flattened_data()) if hasattr(im, 'get_flattened_data') \
        else list(im.getdata())
    return tuple(sum(p[i] for p in pixels) // len(pixels) for i in range(3))


class AccessTests(unittest.TestCase):
    def test_announce_once_and_page_title(self):
        with helpers.built(talk(), style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            self.assertEqual(deck.errors, [])
            info = page.evaluate("""() => {
                const live = document.querySelector('[role="status"]');
                const slide = KIT.els[0], heading = slide.querySelector('h1, h2, h3, [data-fit], .say');
                return {role: live.getAttribute('role'), polite: live.getAttribute('aria-live'),
                    atomic: live.getAttribute('aria-atomic'),
                    outside: !document.getElementById('stage').contains(live),
                    live: live.textContent, title: document.title,
                    labelled: slide.getAttribute('aria-labelledby'), headingId: heading.id,
                    label: slide.getAttribute('aria-label'), tab: heading.getAttribute('tabindex'),
                    active: document.activeElement === heading};
            }""")
            self.assertEqual(info['role'], 'status')
            self.assertEqual(info['polite'], 'polite')
            self.assertEqual(info['atomic'], 'true')
            self.assertTrue(info['outside'])
            self.assertEqual(info['live'], 'Slide 1 of 3, First cover')
            self.assertIn('Slide 1 of 3, First cover', info['title'])
            self.assertEqual(info['labelled'], info['headingId'])
            self.assertIsNone(info['label'])
            self.assertEqual(info['tab'], '-1')
            self.assertTrue(info['active'], 'focus did not move to the slide heading')

            page.evaluate('KIT.finish()')
            page.wait_for_timeout(80)
            page.evaluate("""() => {
                window.__live = [];
                const live = document.querySelector('[role="status"]');
                new MutationObserver(() => window.__live.push(live.textContent)).observe(
                    live, {childList: true, characterData: true, subtree: true});
            }""")
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            self.assertEqual(
                page.evaluate("document.querySelector('[role=\"status\"]').textContent"),
                'Slide 2 of 3, Points title')
            self.assertIn('Slide 2 of 3, Points title', page.title())
            page.evaluate('KIT.finish()')
            page.wait_for_timeout(120)
            page.keyboard.press('Space')
            page.wait_for_timeout(80)
            state = page.evaluate("({live:document.querySelector('[role=\"status\"]').textContent,"
                                  " title:document.title, log:window.__live})")
            self.assertEqual(state['live'], 'Slide 3 of 3, Vote title')
            self.assertIn('Slide 3 of 3, Vote title', state['title'])
            self.assertEqual(state['log'].count('Slide 3 of 3, Vote title'), 1)
            self.assertEqual(state['log'].count('Slide 2 of 3, Points title'), 1)
            self.assertEqual(page.evaluate('KIT.state().i'), 2)

    def test_reveal_announced_once(self):
        data = {'title': 'Reveals', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Reveal cover'},
            {'id': 'q', 'type': 'quiz', 'question': 'Which line wins?',
             'options': ['Wrong option', 'Right option'], 'answer': 1, 'seconds': 0,
             'why': 'Because shared queues never leave a counter idle.'},
            {'id': 'v', 'type': 'vote', 'title': 'Pick a queue',
             'options': ['Two lines', 'One line'], 'example': [2, 1],
             'verdict': 'One shared line serves everyone sooner.'},
        ]}]}
        with helpers.built(data, style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('KIT.finish()')
            page.wait_for_timeout(60)
            page.evaluate('KIT.show(1)')
            page.wait_for_timeout(120)
            page.evaluate('KIT.finish()')
            page.wait_for_timeout(60)
            live = lambda: page.evaluate(
                "document.querySelector('body > .sr').textContent")
            self.assertEqual(live(), 'Slide 2 of 3, Which line wins?')
            page.evaluate('KIT.next()')
            page.wait_for_timeout(120)
            text = live()
            self.assertIn('Right option', text)
            self.assertIn('Because shared queues never leave a counter idle.', text)
            page.evaluate('KIT.show(2)')
            page.wait_for_timeout(120)
            page.evaluate('KIT.finish()')
            page.wait_for_timeout(60)
            self.assertEqual(live(), 'Slide 3 of 3, Pick a queue')
            page.evaluate('KIT.next()')
            page.wait_for_timeout(120)
            self.assertEqual(live(), 'One shared line serves everyone sooner.')
            page.evaluate("document.querySelector('#v .tal button[data-d=\"1\"]').click()")
            page.wait_for_timeout(80)
            self.assertEqual(live(), 'One shared line serves everyone sooner.')

    def test_shared_reader_reading_page_is_left_alone(self):
        with helpers.built(talk(), style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate("""() => {
                KIT.els.forEach(el => {
                    el.removeAttribute('inert');
                    el.removeAttribute('aria-hidden');
                });
                KIT.shared = true;
                document.body.classList.add('reading');
                document.title = 'Share check';
                document.querySelector('body > .sr').textContent = '';
                if (document.activeElement && document.activeElement.blur)
                    document.activeElement.blur();
            }""")
            page.evaluate('KIT.show(1)')
            page.wait_for_timeout(120)
            state = page.evaluate("""() => ({
                clean: KIT.els.every(el => !el.hasAttribute('inert')
                    && !el.hasAttribute('aria-hidden')),
                title: document.title,
                live: document.querySelector('body > .sr').textContent,
                active: document.activeElement === document.body
            })""")
            self.assertTrue(state['clean'], state)
            self.assertEqual(state['title'], 'Share check')
            self.assertEqual(state['live'], '')
            self.assertTrue(state['active'], state)

    def test_only_current_slide_in_tree_and_tab_order(self):
        deck_data = {'title': 'AX deck', 'sections': [{'title': 'One', 'slides': [
            {'id': 'one', 'type': 'vote', 'title': 'Old vote title',
             'options': ['Old option', 'Other old'], 'example': [1, 1], 'verdict': 'Old verdict'},
            {'id': 'two', 'type': 'vote', 'title': 'New vote title',
             'options': ['New option', 'Other new'], 'example': [2, 1], 'verdict': 'New verdict'},
        ]}]}
        with helpers.built(deck_data, style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            nodes = ax_nodes(page)
            self.assertTrue(ax_has(nodes, 'Old vote title'))
            self.assertFalse(ax_has(nodes, 'New vote title'))
            self.assertFalse(ax_has(nodes, 'New option'))
            page.wait_for_timeout(80)
            page.evaluate("document.querySelector('#one .tal button').focus()")
            page.evaluate("KIT.show(1)")
            sync = page.evaluate("""() => {
                const old = document.getElementById('one'), cur = document.getElementById('two');
                return {oldInert: old.inert, oldAria: old.getAttribute('aria-hidden'),
                    oldVis: getComputedStyle(old).visibility, oldOn: old.classList.contains('on'),
                    curInert: cur.inert, curAria: cur.getAttribute('aria-hidden'),
                    curOn: cur.classList.contains('on')};
            }""")
            self.assertTrue(sync['oldInert'], 'outgoing slide not inert immediately')
            self.assertEqual(sync['oldAria'], 'true')
            self.assertFalse(sync['oldOn'])
            self.assertFalse(sync['curInert'])
            self.assertIsNone(sync['curAria'])
            self.assertTrue(sync['curOn'])

            page.wait_for_timeout(80)
            nodes = ax_nodes(page)
            self.assertFalse(ax_has(nodes, 'Old vote title'), 'old slide still in AX tree')
            self.assertFalse(ax_has(nodes, 'Old option'), 'old slide button still in AX tree')
            self.assertTrue(ax_has(nodes, 'New vote title'))
            regions = [name for role, name in nodes if role == 'region']
            self.assertEqual(regions.count('New vote title'), 1, regions)
            self.assertNotIn('Old vote title', regions)
            # it may still be seen giving way for a moment, but then it is gone
            page.wait_for_function("getComputedStyle(document.getElementById('one')).visibility === 'hidden'", timeout=2000)

            # Focus moved into the current slide, and Tab never enters the old slide.
            self.assertEqual(page.evaluate(
                "document.activeElement.closest('.slide').id"), 'two')
            seen = []
            for _ in range(4):
                page.keyboard.press('Tab')
                page.wait_for_timeout(20)
                seen.append(page.evaluate(
                    "document.activeElement.closest('.slide')?.id || document.activeElement.tagName"))
            self.assertNotIn('one', seen, f'Tab reached the old slide: {seen}')

    def test_steps_silent_until_shown(self):
        with helpers.built(talk(), style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('KIT.show(1)')
            page.wait_for_timeout(100)
            nodes = ax_nodes(page)
            self.assertTrue(ax_has(nodes, 'Points title'))
            self.assertFalse(ax_has(nodes, 'Point one head'), 'later step in AX tree too early')
            self.assertFalse(ax_has(nodes, 'Point two head'), 'later step in AX tree too early')
            self.assertFalse(ax_has(nodes, 'Point three body'), 'later step in AX tree too early')
            vis = page.evaluate("""() => [...document.querySelectorAll('#pts .fx')]
                .map(e => getComputedStyle(e).visibility)""")
            self.assertEqual(vis[0], 'visible')
            self.assertTrue(all(v == 'hidden' for v in vis[1:]), vis)
            page.wait_for_function(
                "document.querySelector('#pts .fx[data-s=\"1\"]').classList.contains('in')",
                timeout=4000)
            nodes = ax_nodes(page)
            self.assertTrue(ax_has(nodes, 'Point one head'), 'step 1 silent after it appeared')
            self.assertFalse(ax_has(nodes, 'Point two head'), 'step 2 in AX tree too early')
            page.evaluate('KIT.finish()')
            page.wait_for_timeout(100)
            nodes = ax_nodes(page)
            for text in ('Point one head', 'Point two head', 'Point two body',
                         'Point three head', 'Point three body'):
                self.assertTrue(ax_has(nodes, text), f'{text} missing after reveal')

    def test_reduced_motion_finishes_at_once_in_every_style(self):
        for style in STYLES:
            with self.subTest(style=style):
                data = {'title': 'Reduced motion', 'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'title': 'Reduced cover'},
                    {'id': 'pts', 'type': 'points', 'title': 'Reduced points', 'items': [
                        {'icon': 'clock', 'head': 'One', 'text': 'First'},
                        {'icon': 'coins', 'head': 'Two', 'text': 'Second'}]},
                    {'id': 'ex', 'type': 'explore', 'title': 'Reduced explore',
                     'caption': 'Cap',
                     'x': {'label': 'N', 'min': 0, 'max': 10, 'start': 0, 'end': 6, 'step': 1},
                     'series': [{'name': 'L', 'expr': '2*x'}], 'say': 'At {x}: {a}.'},
                    {'id': 'q', 'type': 'quiz', 'question': 'Reduced quiz?',
                     'options': ['A', 'B'], 'answer': 1, 'seconds': 20, 'why': 'Why.'},
                    {'id': 'v', 'type': 'vote', 'title': 'Reduced vote',
                     'options': ['A', 'B'], 'example': [2, 1], 'verdict': 'V.'},
                ]}]}
                with helpers.built(data, style=style) as html, \
                        helpers.opened(html, reduce_motion=True) as deck:
                    page = deck.page
                    page.evaluate('KIT.show(1)')
                    page.wait_for_timeout(60)
                    info = page.evaluate("""() => ({
                        playing: KIT.state().playing, shown: KIT.state().shown,
                        all: KIT.state().all,
                        hidden: [...document.querySelectorAll('#pts .fx:not(.in)')].length,
                        anims: document.getAnimations().length,
                        trans: [...document.querySelectorAll('#pts .fx, #stage .slide')]
                            .map(e => getComputedStyle(e).transitionDuration)
                    })""")
                    self.assertFalse(info['playing'])
                    self.assertEqual(info['shown'], info['all'])
                    self.assertEqual(info['hidden'], 0)
                    self.assertEqual(info['anims'], 0)
                    self.assertTrue(all(d in ('0s', '') for d in info['trans']), info)
                    page.evaluate('KIT.show(2)')
                    page.wait_for_timeout(60)
                    ex = page.evaluate("""() => ({
                        sv: document.querySelector('#ex .sv').textContent,
                        read: document.querySelector('#ex .read').textContent,
                        anims: document.getAnimations().length,
                        playing: KIT.state().playing
                    })""")
                    self.assertFalse(ex['playing'])
                    self.assertIn('12', ex['read'])
                    self.assertEqual(ex['anims'], 0)
                    page.evaluate('KIT.show(3)')
                    before = page.evaluate("""() => ({
                        count: document.querySelector('#q .cd b').textContent,
                        anims: document.getAnimations().length,
                        cdAnim: getComputedStyle(document.querySelector('#q .cd i')).animationName,
                        playing: KIT.state().playing
                    })""")
                    page.wait_for_timeout(1300)
                    after = page.evaluate("""() => ({
                        count: document.querySelector('#q .cd b').textContent,
                        anims: document.getAnimations().length
                    })""")
                    self.assertFalse(before['playing'])
                    self.assertEqual(before['anims'], 0)
                    self.assertEqual(before['cdAnim'], 'none')
                    self.assertEqual(after['count'], before['count'],
                                     'countdown still counted under reduced motion')
                    self.assertEqual(after['anims'], 0)
                    self.assertEqual(deck.errors, [])

    def test_reduced_motion_live_change_finishes_current_slide(self):
        with helpers.built(talk(), style='workshop') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate('KIT.show(1)')
            page.wait_for_timeout(60)
            self.assertTrue(page.evaluate('KIT.state().playing'))
            page.emulate_media(reduced_motion='reduce')
            page.wait_for_timeout(120)
            state = page.evaluate("({playing:KIT.state().playing, shown:KIT.state().shown,"
                                  " all:KIT.state().all, anims:document.getAnimations().length})")
            self.assertFalse(state['playing'])
            self.assertEqual(state['shown'], state['all'])
            self.assertEqual(state['anims'], 0)

    def test_focus_ring_has_focus_token_and_second_ring(self):
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(talk(), style=style) as html, helpers.opened(html) as deck:
                    page = deck.page
                    page.evaluate("KIT.show(2)")
                    page.wait_for_timeout(60)
                    page.evaluate('KIT.finish()')
                    page.wait_for_timeout(80)
                    page.keyboard.press('Tab')
                    page.wait_for_timeout(40)
                    info = page.evaluate("""() => {
                        const e = document.activeElement;
                        const s = document.querySelector('#vote');
                        const probe = document.createElement('div');
                        probe.style.color = 'var(--focus, #0B0A09)';
                        s.appendChild(probe);
                        const focus = getComputedStyle(probe).color;
                        probe.remove();
                        const c = getComputedStyle(e);
                        return {outline: c.outlineStyle, width: parseFloat(c.outlineWidth) || 0,
                            color: c.outlineColor, shadow: c.boxShadow, focus: focus,
                            bg: getComputedStyle(s).backgroundColor};
                    }""")
                    self.assertNotEqual(info['outline'], 'none')
                    self.assertGreaterEqual(info['width'], 3, info)
                    self.assertEqual(rgb_values(info['color']),
                                     rgb_values(info['focus']), info)
                    shadow_cols = rgb_values(info['shadow'])
                    self.assertTrue(shadow_cols, f'no second ring: {info}')
                    outline = rgb_values(info['color'])[0]
                    self.assertTrue(any(col != outline for col in shadow_cols), info)
                    bg = rgb_values(info['bg'])[0]
                    rings = [outline] + shadow_cols
                    self.assertGreaterEqual(max(contrast(col, bg) for col in rings), 3.0,
                                            f'focus ring lost on {style}: {info}')

    def test_focus_ring_contrasts_on_dark_ground(self):
        for style in STYLES:
            with self.subTest(style=style):
                data = {'title': 'Dark focus', 'sections': [
                    {'title': 'One', 'slides': [{'id': 'a', 'type': 'vote', 'title': 'A',
                        'options': ['A', 'B'], 'example': [1, 1], 'verdict': 'V.'}]},
                    {'title': 'Two', 'slides': [{'id': 'b', 'type': 'vote', 'title': 'B',
                        'options': ['C', 'D'], 'example': [1, 1], 'verdict': 'V.'}]},
                ]}
                data['handover'] = True
                with helpers.built(data, style=style) as html, helpers.opened(html) as deck:
                    page = deck.page
                    idx = page.evaluate("KIT.els.findIndex(e => e.type === 'section')")
                    if idx < 0:
                        continue
                    page.evaluate('(i) => KIT.show(i, {full: true})', idx)
                    page.wait_for_timeout(80)
                    # No buttons on a section slide, so add one focusable probe inside it.
                    info = page.evaluate("""() => {
                        const s = document.querySelector('.slide.on');
                        const b = document.createElement('button');
                        b.textContent = 'probe';
                        b.style.cssText = 'position:absolute;left:200px;top:600px;width:80px;height:40px';
                        s.appendChild(b); b.focus();
                        const c = getComputedStyle(b);
                        const probe = document.createElement('div');
                        probe.style.color = 'var(--focus, #0B0A09)';
                        s.appendChild(probe);
                        const focus = getComputedStyle(probe).color;
                        probe.remove();
                        const out = {color: c.outlineColor, width: parseFloat(c.outlineWidth) || 0,
                            shadow: c.boxShadow, focus: focus,
                            bg: getComputedStyle(s).backgroundColor};
                        b.remove();
                        return out;
                    }""")
                    self.assertGreaterEqual(info['width'], 3, info)
                    self.assertEqual(rgb_values(info['color']), rgb_values(info['focus']), info)
                    shadow_cols = rgb_values(info['shadow'])
                    self.assertTrue(shadow_cols, info)
                    bg = rgb_values(info['bg'])[0]
                    rings = rgb_values(info['color']) + shadow_cols
                    self.assertGreaterEqual(max(contrast(col, bg) for col in rings), 3.0,
                                            f'dark ground lost focus ring in {style}: {info}')

    def test_print_a4_letter_and_page_counts(self):
        with tempfile.TemporaryDirectory(prefix='access-print-') as tmp:
            for style in STYLES:
                with self.subTest(style=style):
                    with helpers.built(print_deck(12), style=style) as html, \
                            helpers.opened(html) as deck:
                        page = deck.page
                        for fmt in ('A4', 'Letter'):
                            pdf = Path(tmp) / f'{style}-12-{fmt}.pdf'
                            # Default print_background is False; print-color-adjust must keep it.
                            page.pdf(path=str(pdf), format=fmt, landscape=True)
                            self.assertEqual(pdf_pages(pdf), 12,
                                             f'{style} {fmt}: wrong page count')
                            if style in ('night-line', 'stage'):
                                mean = pdf_mean(pdf, 2, tmp)
                                if mean is not None:
                                    self.assertLess(sum(mean) / 3, 230,
                                                    f'{style} {fmt}: background lost {mean}')
                            text = pdf_text(pdf)
                            if text is None:
                                continue
                            flat = re.sub(r'\s+', ' ', text).casefold()
                            for want in ('answer why text', 'vote verdict right edge',
                                         'step three head', 'step three body',
                                         'right edge sentinel'):
                                self.assertIn(want, flat, f'{style} {fmt}: missing {want}')
                            self.assertRegex(text, r'(?i)at\s*7\s*:\s*14',
                                             f'{style} {fmt}: explore end value missing')
                            self.assertRegex(text, r'67\s*%',
                                             f'{style} {fmt}: vote share missing')
                            self.assertRegex(text, r'33\s*%',
                                             f'{style} {fmt}: vote share missing')
                            for hidden in ('hands_sentinel', 'control_sentinel',
                                           'secret speaker note'):
                                self.assertNotIn(hidden, flat, f'{style} {fmt}: leaked {hidden}')
                            self.assertNotIn('97', flat, f'{style} {fmt}: countdown clock printed')
                        state = page.evaluate(
                            "KIT.els.map(e => [e.id, e.classList.contains('rev')])")
                        self.assertTrue(all(not rev for _, rev in state), state)
            # A longer talk: 21 slides must still give one page per slide.
            with helpers.built(print_deck(21), style='night-line') as html, \
                    helpers.opened(html) as deck:
                page = deck.page
                for fmt in ('A4', 'Letter'):
                    pdf = Path(tmp) / f'night-line-21-{fmt}.pdf'
                    page.pdf(path=str(pdf), format=fmt, landscape=True)
                    self.assertEqual(pdf_pages(pdf), 21)
                    text = pdf_text(pdf)
                    if text is not None:
                        flat = re.sub(r'\s+', ' ', text).casefold()
                        self.assertIn('answer why text', flat)
                        self.assertIn('step three body', flat)
                        self.assertNotIn('hands_sentinel', flat)

    def test_print_keeps_revealed_state_and_restores_afterprint(self):
        with tempfile.TemporaryDirectory(prefix='access-print-rev-') as tmp:
            with helpers.built(print_deck(6), style='bureau') as html, \
                    helpers.opened(html) as deck:
                page = deck.page
                page.evaluate("KIT.show(2)")
                page.wait_for_timeout(60)
                page.evaluate('KIT.finish()')
                page.wait_for_timeout(60)
                page.evaluate('KIT.next()')
                page.wait_for_timeout(60)
                before = page.evaluate("""() => ({
                    rev: document.getElementById('q').classList.contains('rev'),
                    ans: getComputedStyle(document.querySelector('#q .ans')).visibility,
                    index: KIT.state().i
                })""")
                self.assertTrue(before['rev'])
                pdf = Path(tmp) / 'revealed.pdf'
                page.pdf(path=str(pdf), format='A4', landscape=True)
                self.assertEqual(pdf_pages(pdf), 6)
                after = page.evaluate("""() => ({
                    rev: document.getElementById('q').classList.contains('rev'),
                    vote: document.getElementById('v').classList.contains('rev'),
                    ex: document.getElementById('v').classList.contains('ex'),
                    index: KIT.state().i
                })""")
                self.assertTrue(after['rev'], 'revealed quiz lost its rev class')
                self.assertFalse(after['vote'])
                self.assertEqual(after['index'], 2)
                text = pdf_text(pdf)
                if text is not None:
                    flat = re.sub(r'\s+', ' ', text).casefold()
                    self.assertIn('answer why text', flat)
                    self.assertIn('vote verdict right edge', flat)

    def test_rtl_slider_follows_the_chart_and_bars_mirror(self):
        rtl = {'title': 'اختبار', 'dir': 'rtl', 'lang': 'ar',
               'sections': [{'title': 'قسم', 'slides': [
                   {'id': 'cover', 'type': 'cover', 'title': 'غلاف'},
                   {'id': 'ex', 'type': 'explore', 'title': 'شريط',
                    'caption': 'وصف',
                    'x': {'label': 'الأعضاء', 'min': 0, 'max': 10, 'start': 0, 'end': 5,
                          'step': 1},
                    'series': [{'name': 'خط', 'expr': '2*x'}], 'say': 'عند {x}: {a}.'},
                   {'id': 'chart', 'type': 'chart', 'title': 'أعمدة', 'caption': 'عدد',
                    'data': [{'label': 'أ', 'value': 5}, {'label': 'ب', 'value': 3}]},
               ]}]}
        ltr = json.loads(json.dumps(rtl))
        ltr['dir'] = 'ltr'
        ltr['lang'] = 'en'
        with helpers.built(rtl, style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate("KIT.show(1, {full: true})")
            page.wait_for_timeout(100)
            geo = page.evaluate("""() => {
                const t = document.querySelector('#ex .trk').getBoundingClientRect();
                const f = document.querySelector('#ex .fil').getBoundingClientRect();
                return {trk: {l: t.left, r: t.right}, fil: {l: f.left, r: f.right}};
            }""")
            # The slider runs the same way as its chart: numbers grow to the right.
            self.assertAlmostEqual(geo['fil']['l'], geo['trk']['l'], delta=2,
                                   msg=f'RTL slider runs against its chart: {geo}')
            self.assertLess(geo['fil']['r'], geo['trk']['r'])
            bar_origin = page.evaluate("""() => {
                const box = document.createElement('div');
                box.style.cssText = 'position:absolute;left:0;top:0;width:200px;height:20px';
                const bar = document.createElement('div');
                bar.className = 'gx';
                bar.style.cssText = 'width:100px;height:10px;transform:none';
                box.append(bar);
                document.body.append(box);
                const o = getComputedStyle(bar).transformOrigin;
                box.remove();
                return o;
            }""")
            self.assertAlmostEqual(float(bar_origin.split()[0].replace('px', '')), 100,
                                   delta=1, msg=bar_origin)
        with helpers.built(ltr, style='bureau') as html, helpers.opened(html) as deck:
            page = deck.page
            page.evaluate("KIT.show(1, {full: true})")
            page.wait_for_timeout(100)
            geo = page.evaluate("""() => {
                const t = document.querySelector('#ex .trk').getBoundingClientRect();
                const f = document.querySelector('#ex .fil').getBoundingClientRect();
                return {trk: {l: t.left, r: t.right}, fil: {l: f.left, r: f.right}};
            }""")
            self.assertAlmostEqual(geo['fil']['l'], geo['trk']['l'], delta=2,
                                   msg=f'LTR slider fill not at inline-start: {geo}')
            bar_origin = page.evaluate("""() => {
                const box = document.createElement('div');
                box.style.cssText = 'position:absolute;left:0;top:0;width:200px;height:20px';
                const bar = document.createElement('div');
                bar.className = 'gx';
                bar.style.cssText = 'width:100px;height:10px;transform:none';
                box.append(bar);
                document.body.append(box);
                const o = getComputedStyle(bar).transformOrigin;
                box.remove();
                return o;
            }""")
            self.assertAlmostEqual(float(bar_origin.split()[0].replace('px', '')), 0,
                                   delta=1, msg=bar_origin)

    def test_the_whole_slide_fits_every_window(self):
        from playwright.sync_api import sync_playwright
        deck = {'title': 'Fit', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'One two three four.'}]}]}
        with sync_playwright() as p, helpers.built(deck) as html:
            browser = p.chromium.launch()
            for width, height in ((844, 390), (960, 540), (990, 700), (390, 844), (1024, 768), (2560, 1080)):
                with self.subTest(window=(width, height)):
                    page = browser.new_page(viewport={'width': width, 'height': height})
                    page.goto(Path(html).resolve().as_uri())
                    page.wait_for_function('document.documentElement.dataset.ready')
                    box = page.evaluate("(() => { const r = document.getElementById('stage')"
                                        ".getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()")
                    self.assertGreaterEqual(min(box[0], box[1]), -1)
                    self.assertLessEqual(box[2], width + 1)
                    self.assertLessEqual(box[3], height + 1)
                    page.close()
            browser.close()

    def test_old_note_and_hold_rules_are_gone(self):
        for path in sorted((KIT / 'engine' / 'css').glob('*.css')):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('#note', text, path.name)
            self.assertNotIn('#hold', text, path.name)


if __name__ == '__main__':
    unittest.main()
