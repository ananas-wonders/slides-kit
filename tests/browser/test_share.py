"""Browser checks for the share lane: reading page, phone, print, RTL, AX and show mode."""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SHARE = KIT / 'scripts' / 'share.py'
STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']

DECK = {
    'title': 'Share check',
    'subtitle': 'A readable copy',
    'event': 'Team day',
    'names': ['Alex Morgan', 'Sam Okafor'],
    'style': 'bureau',
    'lang': 'en',
    'minutes': 10,
    'sections': [
        {'title': 'One', 'speaker': 'Alex Morgan', 'handover_line': 'Handover secret',
         'slides': [
             {'id': 'cover', 'type': 'cover', 'right': '5 minutes',
              'notes': 'NOTE COVER SECRET'},
             {'id': 'points', 'type': 'points', 'title': 'Three points',
              'items': [
                  {'icon': 'clock', 'head': 'First point', 'text': 'First text'},
                  {'icon': 'users', 'head': 'Second point', 'text': 'Second text'},
                  {'icon': 'map-pin', 'head': 'Third point', 'text': 'Third text'},
              ], 'notes': 'NOTE POINTS SECRET'},
             {'id': 'chart', 'type': 'chart', 'title': 'Bars', 'caption': 'Bars caption',
              'data': [{'label': 'Alpha', 'value': 10}, {'label': 'Beta', 'value': 20}],
              'say': 'Bars say', 'notes': 'NOTE CHART SECRET'},
             {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'Cap',
              'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 1, 'end': 5, 'step': 1},
              'series': [{'name': 'First', 'points': [[0, 0], [10, 10]], 'hi': True},
                         {'name': 'Second', 'points': [[0, 2], [10, 12]]}],
              'say': 'At {x} first is {a} second is {b}.',
              'notes': 'NOTE EXPLORE SECRET'},
             {'id': 'quiz', 'type': 'quiz', 'question': 'Which?',
              'options': ['One', 'Two'], 'answer': 1, 'why': 'Because two',
              'seconds': 10, 'notes': 'NOTE QUIZ SECRET'},
             {'id': 'vote', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'],
              'example': [3, 1], 'verdict': 'Verdict', 'notes': 'NOTE VOTE SECRET'},
             {'id': 'vote2', 'type': 'vote', 'title': 'Pick blind',
              'options': ['C', 'D'], 'verdict': 'Blind verdict'},
             {'id': 'statement', 'type': 'statement', 'text': 'Big **statement**',
              'sub': 'Sub line'},
             {'id': 'steps', 'type': 'steps', 'title': 'Steps',
              'items': [{'when': 'First', 'head': 'Start', 'text': 'Begin here'},
                        {'when': 'Next', 'head': 'Go', 'text': 'Keep going'}]},
             {'id': 'picture', 'type': 'picture', 'title': 'Picture', 'art': 'box',
              'say': 'Picture say'},
             {'id': 'custom', 'type': 'custom', 'title': 'Custom',
              'html': '<p class="custom-text">Custom text</p>'},
         ]},
        {'title': 'Two', 'speaker': 'Sam Okafor', 'slides': [
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks', 'text': 'Bye'},
        ]},
    ],
    'backup': [{'id': 'backup1', 'type': 'statement', 'text': 'Backup text',
                'notes': 'NOTE BACKUP SECRET'}],
    'qa': [{'q': 'QA question secret', 'a': 'QA answer secret'}],
}

CUSTOM_JS = (
    '// SECRET JS COMMENT\n'
    'KIT_ART.box = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 400 300">` +\n'
    '  `<rect x="20" y="20" width="360" height="260" fill="var(--line)"></rect></svg>`;\n'
)

ARABIC = {
    'title': 'طريقتان للانتظار',
    'subtitle': 'قصة قصيرة عن الصف الواحد',
    'event': 'يوم الفريق',
    'names': ['ليلى حسن'],
    'style': 'bureau',
    'lang': 'ar',
    'dir': 'rtl',
    'locale': 'ar-EG',
    'words': {'next': 'التالي', 'question': 'سؤال', 'answer': 'إجابة',
              'hands': 'أيدٍ', 'example': 'أصوات مثال', 'thanks': 'شكرًا'},
    'sections': [{'title': 'المشكلة', 'speaker': 'ليلى حسن', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة خاصة'},
        {'id': 'points', 'type': 'points', 'title': 'ثلاثة أسباب',
         'items': [{'icon': 'users', 'head': 'سبب أول', 'text': 'نص عربي'},
                   {'icon': 'clock', 'head': 'سبب ثان', 'text': 'نص آخر'}]},
        {'id': 'chart', 'type': 'chart', 'title': 'الانتظار', 'caption': 'دقائق',
         'data': [{'label': 'مكتب الخدمة', 'value': 27, 'hi': True},
                  {'label': 'المطار', 'value': 8}]},
        {'id': 'quiz', 'type': 'quiz', 'question': 'ما السبب؟',
         'options': ['الأول', 'الثاني'], 'answer': 1, 'why': 'لأن الثاني أفضل.',
         'seconds': 0},
        {'id': 'vote', 'type': 'vote', 'title': 'أي طابور؟',
         'options': ['ثلاثة', 'واحد'], 'example': [7, 3],
         'verdict': 'معظمهم يختار الأول.'},
        {'id': 'explore', 'type': 'explore', 'title': 'عدد الأكشاك',
         'caption': 'دقائق الانتظار',
         'x': {'label': 'الأكشاك', 'min': 0, 'max': 10, 'start': 1, 'end': 5,
               'step': 1},
         'series': [{'name': 'أول', 'points': [[0, 0], [10, 10]], 'hi': True}],
         'say': 'عند {x} يكون {a}.'},
        {'id': 'thanks', 'type': 'thanks', 'title': 'شكرًا لكم', 'text': 'الأسئلة مرحب بها.'},
    ]}],
}


def write_deck(folder, deck, custom_js=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    if custom_js:
        (folder / 'custom.js').write_text(custom_js, encoding='utf-8')


def run_share(*args):
    res = subprocess.run([sys.executable, str(SHARE), *map(str, args)],
                         capture_output=True, text=True, timeout=180)
    if res.returncode:
        raise AssertionError(f'share failed ({res.returncode}):\n{res.stderr[-1200:]}')
    return res.stdout


class ShareBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='slides-kit-share-b-'))
        cls.deck = cls.tmp / 'deck'
        write_deck(cls.deck, DECK, CUSTOM_JS)
        cls.shares = {}
        for st in STYLES:
            out = cls.tmp / f'one-{st}.html'
            run_share(cls.deck, '--style', st, '-o', out)
            cls.shares[st] = out
        cls.notes = cls.tmp / 'notes.html'
        run_share(cls.deck, '--with-notes', '--backup', '-o', cls.notes)
        cls.arabic_dir = cls.tmp / 'arabic'
        write_deck(cls.arabic_dir, ARABIC)
        cls.arabic = cls.tmp / 'arabic.html'
        run_share(cls.arabic_dir, '-o', cls.arabic)
        cls.browser = None
        cls.pw = None

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.browser:
                cls.browser.close()
            if cls.pw:
                cls.pw.stop()
        finally:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def browser_page(self, html, width=1440, height=900, js=True, touch=False):
        if self.__class__.pw is None:
            from playwright.sync_api import sync_playwright
            self.__class__.pw = sync_playwright().start()
            self.__class__.browser = self.__class__.pw.chromium.launch()
        ctx = self.browser.new_context(viewport={'width': width, 'height': height},
                                       java_script_enabled=js, has_touch=touch)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(Path(html).resolve().as_uri())
        if js:
            page.wait_for_function(
                'document.documentElement.dataset.readerReady === "1"', timeout=20000)
            page.wait_for_timeout(250)
        else:
            page.wait_for_timeout(350)
        return ctx, page, errors

    def drag_slider_by_touch(self, ctx, page, target_ratio):
        box = page.locator('.t-explore .knb').bounding_box()
        track = page.locator('.t-explore .trk').bounding_box()
        cx = box['x'] + box['width'] / 2
        cy = box['y'] + box['height'] / 2
        tx = track['x'] + track['width'] * target_ratio
        cdp = ctx.new_cdp_session(page)
        try:
            cdp.send('Input.dispatchTouchEvent', {
                'type': 'touchStart', 'touchPoints': [{'x': cx, 'y': cy, 'id': 1}]})
            cdp.send('Input.dispatchTouchEvent', {
                'type': 'touchMove',
                'touchPoints': [{'x': (cx + tx) / 2, 'y': cy, 'id': 1}]})
            cdp.send('Input.dispatchTouchEvent', {
                'type': 'touchMove', 'touchPoints': [{'x': tx, 'y': cy, 'id': 1}]})
            cdp.send('Input.dispatchTouchEvent', {
                'type': 'touchEnd', 'touchPoints': []})
        finally:
            cdp.detach()

    def test_reading_page_all_styles_viewports(self):
        for st in STYLES:
            ctx, page, errors = self.browser_page(
                self.shares[st], 1440, 900, touch=True)
            info = page.evaluate('''() => {
              const slides = [...document.querySelectorAll('.read-article .slide')];
              const frames = [...document.querySelectorAll('.read-slide-frame')];
              const f = frames[0].getBoundingClientRect();
              const fx = [...document.querySelectorAll('.read-article .fx')]
                .filter(e => parseFloat(getComputedStyle(e).opacity) < .99);
              const quiz = document.querySelector('.read-article .t-quiz');
              const ans = quiz ? quiz.querySelector('.ans') : null;
              const voteEx = document.querySelector('.read-article .t-vote.ex');
              const voteNo = document.querySelector('.read-article .t-vote.no-example');
              const exPct = voteEx ? [...voteEx.querySelectorAll('.bar b')].map(e => e.textContent) : [];
              const voteNoBar = voteNo ? getComputedStyle(voteNo.querySelector('.bar')).display : '';
              const exLabelEl = voteEx ? voteEx.querySelector('.vnote .ex-label') : null;
              const talEl = voteEx ? voteEx.querySelector('.tal') : null;
              const read = document.querySelector('.t-explore .read');
              const svg = document.querySelector('.t-chart .cht');
              const details = document.querySelector('.read-chart-data');
              return {
                n: slides.length,
                visible: slides.every(e => getComputedStyle(e).visibility === 'visible'
                  && getComputedStyle(e).opacity === '1'),
                ratio: f.width / f.height,
                fxBad: fx.length,
                rev: !!quiz && quiz.classList.contains('rev'),
                ansVisible: !!ans && (ans.textContent.includes('Because two'))
                  && getComputedStyle(ans).visibility !== 'hidden'
                  && getComputedStyle(ans).display !== 'none'
                  && parseFloat(getComputedStyle(ans).opacity) > .99,
                exLabel: exLabelEl ? exLabelEl.textContent : '',
                exPct,
                talDisplay: talEl ? getComputedStyle(talEl).display : '',
                noExClass: !!voteNo,
                noExBar: voteNoBar,
                read: read ? read.textContent.trim() : '',
                chartMarks: svg ? svg.querySelectorAll('rect, path').length : 0,
                tableRows: details ? details.querySelectorAll('tbody tr').length : 0,
                sw: document.documentElement.scrollWidth,
                cw: document.documentElement.clientWidth,
                title: document.title,
              };
            }''')
            self.assertEqual(errors, [], st)
            self.assertEqual(info['n'], 13, st)
            self.assertTrue(info['visible'], st)
            self.assertAlmostEqual(info['ratio'], 16 / 9, delta=0.03, msg=st)
            self.assertEqual(info['fxBad'], 0, st)
            self.assertTrue(info['rev'], st)
            self.assertTrue(info['ansVisible'], st)
            self.assertEqual(info['exLabel'], 'Example votes', st)
            self.assertEqual(sorted(info['exPct']), ['25%', '75%'], st)
            self.assertTrue(info['noExClass'], st)
            self.assertEqual(info['noExBar'], 'none', st)
            self.assertEqual(info['talDisplay'], 'none', st)
            self.assertEqual(info['read'], 'At 5 first is 5 second is 7.', st)
            self.assertGreater(info['chartMarks'], 0, st)
            self.assertEqual(info['tableRows'], 2, st)
            self.assertLessEqual(info['sw'], info['cw'], st)
            self.assertEqual(info['title'], 'Share check', st)

            # tablet keeps the design and scales it
            page.set_viewport_size({'width': 768, 'height': 1024})
            page.wait_for_timeout(300)
            tinfo = page.evaluate('''() => {
              const f = document.querySelector('.read-slide-frame').getBoundingClientRect();
              return {ratio: f.width / f.height, sw: document.documentElement.scrollWidth,
                      cw: document.documentElement.clientWidth};
            }''')
            self.assertAlmostEqual(tinfo['ratio'], 16 / 9, delta=0.03, msg=st)
            self.assertLessEqual(tinfo['sw'], tinfo['cw'], st)

            # phone: readable column, full width charts and drawings, slider still works
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_timeout(450)
            pinfo = page.evaluate('''() => {
              const slide = document.querySelector('.read-article .slide');
              const frame = document.querySelector('.read-slide-frame');
              const p = document.querySelector('.t-points p');
              const chart = document.querySelector('.t-chart .plot');
              const svg = document.querySelector('.t-chart .cht');
              const art = document.querySelector('.t-picture .pic svg');
              const trk = document.querySelector('.t-explore .trk');
              const knob = document.querySelector('.t-explore .knb');
              const lab = document.querySelector('.t-explore .sl .lab');
              const labR = lab.getBoundingClientRect();
              const trkR = trk.getBoundingClientRect();
              const knobR = knob.getBoundingClientRect();
              const overlaps = (a, b) => Math.min(a.right, b.right) > Math.max(a.left, b.left) + 0.5
                && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 0.5;
              const ex = document.querySelector('.t-vote.ex');
              const turn = document.getElementById('turn-hint');
              const exVnote = document.querySelector('.t-vote.ex .vnote .ex-label');
              const exBar = document.querySelector('.t-vote.ex .bar');
              const exFill = exBar ? exBar.querySelector('i') : null;
              const exWin = document.querySelector('.t-vote.ex .vo.win');
              const winH3 = exWin ? exWin.querySelector('h3') : null;
              const winB = exWin ? exWin.querySelector('.bar b') : null;
              const pseudo = (el, which) => el ? getComputedStyle(el, which) : null;
              const winMark = exWin ? (
                parseFloat(getComputedStyle(exWin).outlineWidth) > 0
                || (pseudo(winH3, '::after') && pseudo(winH3, '::after').content !== 'none'
                    && pseudo(winH3, '::after').display !== 'none')
                || (pseudo(winB, '::after') && !['none', 'normal'].includes(pseudo(winB, '::after').content)
                    && pseudo(winB, '::after').display !== 'none')
                || (pseudo(winB, '::before') && !['none', 'normal'].includes(pseudo(winB, '::before').content)
                    && pseudo(winB, '::before').display !== 'none')
              ) : false;
              const small = [];
              document.querySelectorAll('.read-article .slide *').forEach(e => {
                if (!e.getClientRects().length || e.closest('svg')) return;
                const t = (e.textContent || '').trim();
                if (!t) return;
                const fs = parseFloat(getComputedStyle(e).fontSize);
                const r = e.getBoundingClientRect();
                if (fs && fs < 12 && r.width && r.height) small.push([e.tagName, fs]);
              });
              const over = [...document.querySelectorAll('.read-article .slide *')]
                .filter(e => { if (!e.getClientRects().length || e.closest('svg')) return false;
                  const r = e.getBoundingClientRect();
                  return r.right > innerWidth + 1 || r.left < -1; })
                .slice(0, 5).map(e => [e.tagName, e.className]);
              return {
                pos: getComputedStyle(slide).position,
                sw: document.documentElement.scrollWidth,
                cw: document.documentElement.clientWidth,
                bodyFont: parseFloat(getComputedStyle(p).fontSize),
                chartW: chart.getBoundingClientRect().width,
                chartH: chart.getBoundingClientRect().height,
                svgW: svg.getBoundingClientRect().width,
                artW: art.getBoundingClientRect().width,
                frameW: frame.getBoundingClientRect().width,
                trkPos: getComputedStyle(trk).position,
                trkW: trkR.width,
                trkH: trkR.height,
                trkBg: getComputedStyle(trk).backgroundColor,
                knobW: knobR.width,
                knobH: knobR.height,
                labelCovered: overlaps(labR, trkR) || overlaps(labR, knobR),
                sliderTop: Math.min(trkR.top, knobR.top),
                labelBottom: labR.bottom,
                turnDisplay: turn ? getComputedStyle(turn).display : 'missing',
                exLabelDisplay: exVnote ? getComputedStyle(exVnote).display : '',
                exLabelText: exVnote ? exVnote.textContent : '',
                exBarHeight: exBar ? exBar.getBoundingClientRect().height : 0,
                exFillWidth: exFill ? exFill.getBoundingClientRect().width : 0,
                exBarWidth: exBar ? exBar.getBoundingClientRect().width : 0,
                winMark,
                small, over,
              };
            }''')
            self.assertEqual(pinfo['pos'], 'relative', st)
            self.assertLessEqual(pinfo['sw'], pinfo['cw'], st)
            self.assertEqual(pinfo['over'], [], f'{st}: {pinfo["over"]}')
            self.assertGreaterEqual(pinfo['bodyFont'], 14, st)
            self.assertAlmostEqual(pinfo['svgW'], pinfo['chartW'], delta=8, msg=st)
            self.assertGreaterEqual(pinfo['chartH'], 180, st)
            self.assertGreaterEqual(pinfo['svgW'], pinfo['frameW'] - 60, st)
            self.assertGreaterEqual(pinfo['artW'], pinfo['frameW'] * 0.6, st)
            self.assertEqual(pinfo['trkPos'], 'relative', st)
            self.assertGreaterEqual(pinfo['trkW'], 200, st)
            self.assertGreaterEqual(pinfo['trkH'], 4, st)
            self.assertNotIn(pinfo['trkBg'],
                             ('transparent', 'rgba(0, 0, 0, 0)'), st)
            self.assertFalse(pinfo['labelCovered'], st)
            self.assertGreaterEqual(pinfo['sliderTop'],
                                    pinfo['labelBottom'] - 0.5, st)
            self.assertGreaterEqual(pinfo['knobW'], 44, st)
            self.assertGreaterEqual(pinfo['knobH'], 44, st)
            self.assertEqual(pinfo['turnDisplay'], 'none', st)
            self.assertNotEqual(pinfo['exLabelDisplay'], 'none', st)
            self.assertEqual(pinfo['exLabelText'], 'Example votes', st)
            self.assertGreaterEqual(pinfo['exBarHeight'], 10, st)
            self.assertGreater(pinfo['exFillWidth'], 0, st)
            self.assertLessEqual(pinfo['exFillWidth'], pinfo['exBarWidth'] + 1, st)
            self.assertTrue(pinfo['winMark'], f'{st}: winning vote mark missing on phone')
            self.assertEqual(pinfo['small'], [], f'{st}: small text {pinfo["small"]}')
            # slider keyboard works on phone too
            before = page.inner_text('.t-explore .read')
            page.locator('.t-explore .knb').focus()
            page.keyboard.press('ArrowLeft')
            page.wait_for_timeout(150)
            after = page.inner_text('.t-explore .read')
            self.assertNotEqual(before, after, st)
            # dragging the handle by touch changes the sentence
            page.locator('.t-explore').scroll_into_view_if_needed()
            before_touch = page.inner_text('.t-explore .read')
            self.drag_slider_by_touch(ctx, page, 0.15)
            page.wait_for_timeout(150)
            self.assertNotEqual(before_touch,
                                page.inner_text('.t-explore .read'), st)
            ctx.close()

    def test_show_mode_and_interaction(self):
        ctx, page, errors = self.browser_page(self.shares['bureau'], 1440, 900)
        self.assertTrue(page.evaluate('KIT.shared === true'))
        self.assertFalse(page.evaluate("!!document.getElementById('deck-source')"))
        self.assertFalse(page.evaluate("typeof KIT.source === 'function'"))
        before = page.evaluate('KIT.state().i')
        # reading keys and clicks must not move the engine or hide slides
        page.keyboard.press('ArrowLeft')
        page.keyboard.press('ArrowRight')
        page.keyboard.press('PageUp')
        page.locator('.slide.t-points p').first.click()
        self.assertEqual(page.evaluate('KIT.state().i'), before)
        self.assertTrue(page.evaluate(
            '[...document.querySelectorAll(".read-article .slide")]'
            '.every(e => !e.hasAttribute("inert") && !e.hasAttribute("aria-hidden"))'))
        # contents link and detail toggle still work
        page.click('.reader-toc a[href="#read-s12"]')
        self.assertEqual(page.evaluate('location.hash'), '#read-s12')
        self.assertTrue(page.evaluate(
            '!!document.querySelector("#read-s12 .slide")'))
        details = page.locator('.read-chart-data').first
        details.locator('summary').click()
        self.assertTrue(details.evaluate('(d) => d.open'))
        # explore slider
        page.locator('.t-explore').scroll_into_view_if_needed()
        r0 = page.inner_text('.t-explore .read')
        page.locator('.t-explore .knb').focus()
        page.keyboard.press('ArrowLeft')
        page.wait_for_timeout(120)
        r1 = page.inner_text('.t-explore .read')
        self.assertNotEqual(r0, r1)
        # show mode
        page.click('#show-slides')
        page.wait_for_timeout(250)
        self.assertIn('showing', page.evaluate('document.body.className'))
        self.assertTrue(page.evaluate(
            'getComputedStyle(document.getElementById("stage")).position === "fixed"'))
        visible = page.evaluate('''() => [...document.querySelectorAll('#stage .slide')]
          .filter(e => getComputedStyle(e).visibility === 'visible'
            && getComputedStyle(e).opacity === '1').map(e => e.id)''')
        self.assertEqual(visible, ['cover'])
        page.wait_for_function('KIT.state().playing === false', timeout=5000)
        page.keyboard.press('ArrowRight')
        page.wait_for_function('KIT.state().i !== 0', timeout=5000)
        # notes, presenter, edit and practice are off
        pages_before = len(ctx.pages)
        for key in ('n', 'p', 'e', 't'):
            page.keyboard.press(key)
            page.wait_for_timeout(60)
        self.assertEqual(len(ctx.pages), pages_before)
        self.assertFalse(page.evaluate('!!document.getElementById("note")'))
        self.assertNotIn('NOTE ', page.evaluate(
            '[...document.querySelectorAll("#stage .slide")].map(e => e.innerText).join(" ")'))
        self.assertFalse(page.evaluate(
            '!!document.querySelector("#panel[data-panel]")'))
        self.assertIn('showing', page.evaluate('document.body.className'))
        # Escape returns to the reading page with all slides usable
        page.keyboard.press('Escape')
        page.wait_for_timeout(350)
        self.assertIn('reading', page.evaluate('document.body.className'))
        self.assertEqual(page.evaluate('document.querySelectorAll(".read-article").length'), 13)
        self.assertTrue(page.evaluate(
            '[...document.querySelectorAll(".read-article .slide")]'
            '.every(e => !e.hasAttribute("inert") && !e.hasAttribute("aria-hidden")'
            ' && getComputedStyle(e).visibility === "visible")'))
        self.assertEqual(page.title(), 'Share check')
        page.locator('.t-explore').scroll_into_view_if_needed()
        page.locator('.t-explore .knb').focus()
        b = page.inner_text('.t-explore .read')
        page.keyboard.press('ArrowRight')
        page.wait_for_timeout(150)
        self.assertNotEqual(b, page.inner_text('.t-explore .read'))
        self.assertEqual(errors, [])
        ctx.close()

    def test_accessibility_tree_and_no_js_fallback(self):
        ctx, page, errors = self.browser_page(self.shares['bureau'], 1440, 900)
        cdp = ctx.new_cdp_session(page)
        cdp.send('Accessibility.enable')
        tree = cdp.send('Accessibility.getFullAXTree')
        by_id = {node['nodeId']: node for node in tree['nodes']}
        headings = []

        def walk(node_id):
            node = by_id.get(node_id)
            if not node:
                return
            if node.get('role', {}).get('value') == 'heading':
                level = None
                for prop in node.get('properties', []):
                    if prop['name'] == 'level':
                        level = prop['value'].get('value')
                headings.append((level, node.get('name', {}).get('value', '')))
            for child in node.get('childIds', []):
                walk(child)

        walk(tree['nodes'][0]['nodeId'])
        self.assertEqual(headings[0], (1, 'Share check'))
        self.assertEqual([h for h in headings if h[0] == 1].__len__(), 1)
        main = [(lvl, name) for lvl, name in headings if lvl in (2, 3)]
        expected = [
            (2, 'One'), (3, 'Three points'), (3, 'Bars'),
            (3, 'Explore'), (3, 'Which?'), (3, 'Pick'), (3, 'Pick blind'),
            (3, 'Big statement'), (3, 'Steps'), (3, 'Picture'), (3, 'Custom'),
            (2, 'Two'), (3, 'Thanks'),
        ]
        # The cover card drops its repeated title, so the page H1 is the single cover heading.
        self.assertEqual(main, expected)
        prev = 1
        for lvl, name in headings:
            self.assertLessEqual(lvl, prev + 1, f'skipped heading level before {name}')
            prev = lvl
        self.assertEqual(errors, [])
        ctx.close()

        ctx, page, errors = self.browser_page(self.shares['bureau'], 1440, 900, js=False)
        info = page.evaluate('''() => {
          const fb = document.querySelector('.read-fallback');
          const hs = [...document.querySelectorAll('h1, h2, h3')]
            .filter(h => !h.closest('.read-fallback') || h.closest('.read-fallback'))
            .map(h => [h.tagName, h.textContent.trim().slice(0, 30)]);
          return {
            articles: document.querySelectorAll('.read-fallback-slide').length,
            text: fb ? fb.innerText : '',
            tables: document.querySelectorAll('.read-fallback table').length,
            button: getComputedStyle(document.getElementById('show-slides')).display,
            headings: hs,
            sw: document.documentElement.scrollWidth,
            cw: document.documentElement.clientWidth,
          };
        }''')
        self.assertEqual(info['articles'], 13)
        self.assertIn('Three points', info['text'])
        self.assertIn('Because two', info['text'])
        self.assertIn('Example votes', info['text'])
        self.assertIn('75%', info['text'])
        self.assertNotIn('C (', info['text'].split('Pick blind')[1].split('\n')[0])
        self.assertIn('Blind verdict', info['text'])
        self.assertGreaterEqual(info['tables'], 2)
        self.assertEqual(info['button'], 'none')
        self.assertLessEqual(info['sw'], info['cw'])
        levels = [h[0] for h in info['headings']]
        self.assertEqual(levels[0], 'H1')
        self.assertIn('H2', levels)
        ctx.close()

    def test_arabic_rtl_and_print(self):
        ctx, page, errors = self.browser_page(self.arabic, 1440, 900, touch=True)
        a1 = page.evaluate('''() => {
          const el = document.querySelector('.reader-title');
          const range = document.createRange();
          range.selectNodeContents(el);
          const textBox = range.getBoundingClientRect();
          const s = document.querySelector('.read-article .slide');
          return {dir: document.documentElement.dir, lang: document.documentElement.lang,
                  title: el.textContent, rightSide: textBox.left + textBox.width / 2 > innerWidth / 2,
                  slideDir: getComputedStyle(s).direction,
                  sw: document.documentElement.scrollWidth,
                  cw: document.documentElement.clientWidth};
        }''')
        self.assertEqual(a1['dir'], 'rtl')
        self.assertEqual(a1['lang'], 'ar')
        self.assertEqual(a1['title'], 'طريقتان للانتظار')
        self.assertTrue(a1['rightSide'])
        self.assertEqual(a1['slideDir'], 'rtl')
        self.assertLessEqual(a1['sw'], a1['cw'])
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(450)
        a2 = page.evaluate('''() => ({
          sw: document.documentElement.scrollWidth,
          cw: document.documentElement.clientWidth,
          pos: getComputedStyle(document.querySelector('.read-article .slide')).position,
          over: [...document.querySelectorAll('.read-article .slide *')]
            .filter(e => { if (!e.getClientRects().length || e.closest('svg')) return false;
              const r = e.getBoundingClientRect();
              return r.right > innerWidth + 1 || r.left < -1; }).length
        })''')
        self.assertLessEqual(a2['sw'], a2['cw'])
        self.assertEqual(a2['pos'], 'relative')
        self.assertEqual(a2['over'], 0)
        slider = page.evaluate('''() => {
          const lab = document.querySelector('.t-explore .sl .lab');
          const trk = document.querySelector('.t-explore .trk');
          const knob = document.querySelector('.t-explore .knb');
          const l = lab.getBoundingClientRect();
          const t = trk.getBoundingClientRect();
          const k = knob.getBoundingClientRect();
          const overlaps = (a, b) =>
            Math.min(a.right, b.right) > Math.max(a.left, b.left) + 0.5
            && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 0.5;
          return {
            w: t.width, h: t.height, bg: getComputedStyle(trk).backgroundColor,
            kw: k.width, kh: k.height,
            covered: overlaps(l, t) || overlaps(l, k),
            below: Math.min(t.top, k.top) >= l.bottom - 0.5,
          };
        }''')
        self.assertGreaterEqual(slider['w'], 200)
        self.assertGreaterEqual(slider['h'], 4)
        self.assertNotIn(slider['bg'], ('transparent', 'rgba(0, 0, 0, 0)'))
        self.assertFalse(slider['covered'])
        self.assertTrue(slider['below'])
        self.assertGreaterEqual(slider['kw'], 44)
        self.assertGreaterEqual(slider['kh'], 44)
        page.locator('.t-explore').scroll_into_view_if_needed()
        before = page.inner_text('.t-explore .read')
        self.drag_slider_by_touch(ctx, page, 0.15)
        page.wait_for_timeout(150)
        self.assertNotEqual(before, page.inner_text('.t-explore .read'))
        self.assertEqual(errors, [])
        ctx.close()

        ctx, page, errors = self.browser_page(self.shares['bureau'], 1280, 900)
        for fmt in ('A4', 'Letter'):
            pdf = page.pdf(format=fmt, print_background=True)
            pages = len(re.findall(rb'/Type\s*/Page\b', pdf))
            self.assertEqual(pages, math.ceil(13 / 2), f'{fmt} pages')
            self.assertGreater(len(pdf), 1000)
        page.emulate_media(media='print')
        pinfo = page.evaluate('''() => {
          const arts = [...document.querySelectorAll('.read-article')];
          const f = arts[0].querySelector('.read-slide-frame').getBoundingClientRect();
          return {w: f.width, h: f.height,
                  b0: getComputedStyle(arts[0]).breakAfter,
                  b1: getComputedStyle(arts[1]).breakAfter,
                  hiddenTop: getComputedStyle(document.querySelector('.reader-top')).display};
        }''')
        self.assertAlmostEqual(pinfo['w'], 680.31, delta=1.5)
        self.assertAlmostEqual(pinfo['h'], 382.68, delta=1.5)
        self.assertEqual(pinfo['b0'], 'auto')
        self.assertEqual(pinfo['b1'], 'page')
        self.assertEqual(pinfo['hiddenTop'], 'none')
        self.assertEqual(errors, [])
        ctx.close()

    def test_a_break_reads_as_a_fact_and_not_as_a_timer(self):
        deck = {'title': 'Pause', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'One two three four.'},
            {'id': 'rest', 'type': 'break', 'title': 'A short break', 'minutes': 5, 'text': 'Stretch.',
             'notes': 'One two three four.'}]}]}
        write_deck(self.tmp / 'pause', deck)
        for style in STYLES:
            out = self.tmp / f'pause-{style}.html'
            run_share(self.tmp / 'pause', '--style', style, '-o', out)
            for width in (1440, 390):
                with self.subTest(style=style, width=width):
                    ctx, page, errors = self.browser_page(out, width, 844)
                    seen = page.evaluate("""() => {
                      const s = document.querySelector('.t-break'), c = s.querySelector('.clock');
                      const lines = c.getBoundingClientRect().height / parseFloat(getComputedStyle(c).fontSize);
                      return {lines, text: c.textContent,
                              buttons: [...s.querySelectorAll('button')].filter(b => b.getClientRects().length).length};
                    }""")
                    self.assertEqual((seen['text'], seen['buttons']), ('5:00', 0))
                    self.assertLess(seen['lines'], 1.9, 'the time is broken over two lines')
                    self.assertEqual(errors, [])
                    ctx.close()

    def test_notes_handout_and_backup(self):
        ctx, page, errors = self.browser_page(self.notes, 1440, 900)
        info = page.evaluate('''() => ({
          articles: document.querySelectorAll('.read-article').length,
          notes: document.querySelectorAll('.read-notes').length,
          visible: [...document.querySelectorAll('.read-notes')]
            .every(n => n.getClientRects().length > 0),
          banner: document.querySelector('.reader-banner')?.innerText || '',
          backup: !!document.querySelector('#read-backup1'),
          inSlide: [...document.querySelectorAll('.read-article .slide')]
            .some(s => s.textContent.includes('NOTE ')),
          notesText: [...document.querySelectorAll('.read-notes')]
            .map(n => n.innerText).join(' '),
          afterFrame: [...document.querySelectorAll('.read-article')]
            .filter(a => a.querySelector('.read-notes'))
            .every(a => a.querySelector('.read-slide-frame')
              .compareDocumentPosition(a.querySelector('.read-notes')) & Node.DOCUMENT_POSITION_FOLLOWING),
        })''')
        self.assertEqual(info['articles'], 14)
        self.assertEqual(info['notes'], 7)
        self.assertTrue(info['visible'])
        self.assertIn('handout with speaker notes', info['banner'].lower())
        self.assertTrue(info['backup'])
        self.assertFalse(info['inSlide'])
        self.assertIn('NOTE POINTS SECRET', info['notesText'])
        self.assertIn('NOTE BACKUP SECRET', info['notesText'])
        self.assertTrue(info['afterFrame'])
        self.assertEqual(errors, [])
        ctx.close()


if __name__ == '__main__':
    unittest.main()
