import contextlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
DECKS = KIT / 'tests' / 'decks'
TYPES = DECKS / 'types'
STYLES = ('bureau', 'editorial', 'night-line', 'stage', 'workshop', 'control-room')
NEW_TYPES = {'table', 'quote', 'break', 'code', 'callouts'}



@contextlib.contextmanager
def built_forced(deck, facts=None, files=None, style=None):
    """Build a deck whose fixture deliberately breaks a must rule."""
    tmp = Path(tempfile.mkdtemp(prefix='slides-kit-types-'))
    try:
        src = tmp / 'deck'
        src.mkdir()
        (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
        if facts is not None:
            (src / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
        for name, content in (files or {}).items():
            target = src / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding='utf-8')
        out = tmp / 'deck.html'
        cmd = [sys.executable, str(helpers.SCRIPTS / 'build.py'), str(src), '-o', str(out), '--force']
        if style:
            cmd += ['--style', style]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise RuntimeError(f'build failed ({proc.returncode}):\n{proc.stderr[-500:]}')
        yield out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def fixture_files(folder):
    files = {}
    for path in folder.rglob('*'):
        rel = path.relative_to(folder).as_posix()
        if any(rel.startswith(d) for d in ('rtl/', 'full/', 'full-rtl/')) \
                or not path.is_file():
            continue
        if path.name not in ('deck.json', 'facts.json'):
            files[rel] = path.read_bytes()
    return files


def fixture(name=''):
    folder = TYPES / name if name else TYPES
    deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
    facts_path = folder / 'facts.json'
    facts = json.loads(facts_path.read_text(encoding='utf-8')) if facts_path.exists() else {}
    files = fixture_files(TYPES) if not name else {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob('*') if p.is_file() and p.name != 'deck.json'
    }
    return deck, facts, files


def slide_of(deck, slide_id):
    return next(s for sec in deck['sections'] for s in sec['slides'] if s.get('id') == slide_id)


def deck_with(deck, slides):
    one = {k: v for k, v in deck.items() if k not in ('sections', 'backup', 'qa')}
    one['sections'] = [{'title': 'One', 'slides': slides}]
    return one


def show(deck, slide_id):
    idx = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    deck.page.wait_for_timeout(160)


def frac_lefts(page, slide_id):
    return page.evaluate("""(id) => [...document.querySelectorAll(
        '#' + id + ' tbody tr')].map(tr => [...tr.children].map(td => {
        const f = td.querySelector('.frac');
        return f ? [f.getBoundingClientRect().left, f.textContent.length > 0] : null;
    }))""", slide_id)


def png_size(data):
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    return struct.unpack('>II', data[16:24])


class TableTests(unittest.TestCase):
    def test_alignment_highlight_rows_and_too_much_content(self):
        deck, facts, files = fixture()
        over = {
            'id': 'over', 'type': 'table', 'title': 'Nine rows do not fit',
            'columns': ['A', 'B'], 'rows': [[str(i), str(i + 1)] for i in range(9)]
        }
        slides = [slide_of(deck, s) for s in
                  ('table-main', 'table-one-row', 'table-eight')] + [over]
        one = deck_with(deck, slides)
        with built_forced(one, facts=facts, files=files) as html, \
                helpers.opened(html) as opened:
            pg = opened.page
            self.assertEqual(opened.errors, [])
            show(opened, 'table-main')
            self.assertIsNone(pg.get_attribute('#table-main .tbl', 'data-over'))
            rows = frac_lefts(pg, 'table-main')
            for col in (1, 2, 3):
                cells = [row[col] for row in rows]
                self.assertTrue(all(c is not None for c in cells), cells)
                self.assertTrue(any(c[1] for c in cells), cells)
                lefts = [c[0] for c in cells]
                self.assertLess(max(lefts) - min(lefts), 1.5, f'col {col}: {lefts}')
            self.assertEqual(pg.evaluate(
                "[...document.querySelectorAll('#table-main tr')]"
                ".filter(tr => tr.classList.contains('hi')).length"), 0)
            cells = pg.evaluate(
                "[...document.querySelectorAll('#table-main tbody tr')]"
                ".map(tr => tr.children[3].classList.contains('hi'))")
            self.assertEqual(cells, [True] * 4)
            self.assertTrue(pg.evaluate(
                "document.querySelectorAll('#table-main thead th')[3]"
                ".classList.contains('hi')"))
            strong = pg.evaluate("""() => { const c = document.querySelector(
                '#table-main tbody td.hi'); const s = getComputedStyle(c);
                const t = document.querySelector('#table-main table');
                const w = t.parentElement;
                const tr = document.querySelector('#table-main tbody tr');
                const trb = t.getBoundingClientRect(), wrb = w.getBoundingClientRect();
                return {w: +s.fontWeight, shadow: s.boxShadow,
                  size: parseFloat(getComputedStyle(c).fontSize),
                  row: tr.getBoundingClientRect().height,
                  gap: Math.abs((trb.left + trb.right) / 2 - (wrb.left + wrb.right) / 2),
                  frac: trb.width / wrb.width}; }""")
            self.assertGreaterEqual(strong['w'], 600)
            self.assertNotEqual(strong['shadow'], 'none')
            self.assertGreaterEqual(strong['size'], 44)
            self.assertLessEqual(strong['size'], 54)
            self.assertGreater(strong['row'], strong['size'] * 1.3)
            self.assertLess(strong['gap'], 3, 'few-column table is not centred')
            self.assertLess(strong['frac'], .9, 'few-column table spans the whole slide')

            show(opened, 'table-one-row')
            self.assertIsNone(pg.get_attribute('#table-one-row .tbl', 'data-over'))
            self.assertGreaterEqual(pg.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('#table-one-row tbody td'))"
                ".fontSize)"), 44)
            self.assertEqual(pg.evaluate(
                "[...document.querySelectorAll('#table-one-row tbody tr')]"
                ".map(tr => tr.classList.contains('hi'))"), [True])
            self.assertFalse(pg.evaluate(
                "[...document.querySelectorAll('#table-one-row tbody tr.hi > *')]"
                ".some(td => td.classList.contains('hi'))"))

            show(opened, 'table-eight')
            self.assertIsNone(pg.get_attribute('#table-eight .tbl', 'data-over'))
            self.assertEqual(pg.evaluate(
                "document.querySelectorAll('#table-eight tbody tr').length"), 8)
            eight = pg.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('#table-eight tbody td'))"
                ".fontSize)")
            self.assertGreaterEqual(eight, 30)
            self.assertLess(eight, 44)
            hi = pg.evaluate(
                "[...document.querySelectorAll('#table-eight tbody tr')]"
                ".map(tr => tr.classList.contains('hi'))")
            self.assertEqual(hi, [False] * 7 + [True])
            steps = pg.evaluate(
                "[...document.querySelectorAll('#table-eight tbody tr')]"
                ".map(tr => +tr.dataset.s)")
            self.assertEqual(steps, [1, 2, 3, 4, 5, 6, 7, 8])

            show(opened, 'over')
            self.assertEqual(pg.get_attribute('#over .tbl', 'data-over'), '1')
            self.assertEqual(pg.get_attribute('#over .tbl', 'data-limit'), '1')
            size = pg.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('#over td')).fontSize)")
            self.assertGreaterEqual(size, 26, 'overflow must not shrink the text')


class QuoteBreakTests(unittest.TestCase):
    def test_quote_marks_attribution_and_image(self):
        deck, facts, files = fixture()
        one = deck_with(deck, [slide_of(deck, 'quote-text'), slide_of(deck, 'quote-image')])
        with helpers.built(one, facts=facts, files=files) as html, \
                helpers.opened(html) as opened:
            pg = opened.page
            self.assertEqual(opened.errors, [])
            show(opened, 'quote-text')
            marks = pg.evaluate(
                "[...document.querySelectorAll('#quote-text .qm')].map(e => e.textContent)")
            self.assertEqual(marks, ['\u201c', '\u201d'])
            self.assertIn('Maren Holt', pg.inner_text('#quote-text .qwho'))
            self.assertIn('Workshop designer', pg.inner_text('#quote-text .qwho'))
            show(opened, 'quote-image')
            info = pg.evaluate("""() => { const i = document.querySelector(
                '#quote-image .qfig img'); return {alt: i.alt, w: i.naturalWidth}; }""")
            self.assertEqual(info['alt'], 'A reading corner with a lamp and books')
            self.assertGreater(info['w'], 0)

    def test_timer_starts_on_first_press_pauses_adds_zero_and_stops(self):
        deck = {
            'title': 'Timer', 'lang': 'en', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'pause', 'type': 'break', 'title': 'Five minutes',
                 'minutes': 5, 'text': 'Stretch and come back.'},
                {'id': 'after', 'type': 'statement', 'text': 'Back to work.'},
                {'id': 'short', 'type': 'break', 'title': 'One second',
                 'minutes': 0.02, 'text': 'Almost done.'},
                {'id': 'last', 'type': 'statement', 'text': 'Done.'}
            ]}]
        }
        with helpers.built(deck) as html, helpers.opened(html) as opened:
            pg = opened.page
            pg.wait_for_function('!KIT.state().playing', timeout=5000)
            text = lambda sel: pg.locator(sel).text_content()
            clock = lambda: text('#pause .clock')
            self.assertEqual(clock(), '5:00')
            self.assertEqual(text('#pause .go'), 'Start')
            self.assertRegex(text('#pause .at'), r'\d')
            opened.press('Space')
            pg.wait_for_timeout(300)
            self.assertEqual(opened.state()['id'], 'pause')
            self.assertTrue(opened.state()['rev'])
            self.assertEqual(text('#pause .go'), 'Pause')
            pg.wait_for_timeout(1100)
            self.assertNotEqual(clock(), '5:00')
            pg.click('#pause .plus')
            pg.wait_for_timeout(100)
            minutes, _ = clock().split(':')
            self.assertGreaterEqual(int(minutes), 5)
            pg.click('#pause .go')
            pg.wait_for_timeout(100)
            paused = clock()
            pg.wait_for_timeout(1100)
            self.assertEqual(clock(), paused)
            self.assertEqual(text('#pause .go'), 'Resume')
            pg.click('#pause .go')
            pg.wait_for_timeout(300)
            self.assertEqual(text('#pause .go'), 'Pause')
            opened.press('Space')
            self.assertEqual(opened.state()['id'], 'after')
            left = clock()
            pg.wait_for_timeout(1200)
            self.assertNotEqual(clock(), left, 'a running break stopped while away')
            pause = pg.evaluate("KIT.els.findIndex(e => e.id === 'pause')")
            pg.evaluate('(i) => KIT.show(i)', pause)
            pg.wait_for_timeout(150)
            self.assertEqual(opened.state()['id'], 'pause')
            self.assertEqual(text('#pause .go'), 'Pause')
            self.assertNotEqual(clock(), '5:00', 'returning reset the break')
            opened.press('r')
            pg.wait_for_timeout(150)
            self.assertEqual(text('#pause .clock'), '5:00')
            self.assertEqual(text('#pause .go'), 'Start')
            self.assertEqual(text('#pause .state'), 'Ready when you are')

            short = pg.evaluate("KIT.els.findIndex(e => e.id === 'short')")
            pg.evaluate('(i) => KIT.show(i)', short)
            pg.wait_for_function('!KIT.state().playing', timeout=5000)
            opened.press('Space')
            pg.wait_for_function(
                "document.querySelector('#short').classList.contains('done')", timeout=8000)
            self.assertEqual(opened.state()['id'], 'short', 'timer moved the talk')
            self.assertEqual(text('#short .clock'), '0:00')
            self.assertEqual(text('#short .state'), 'Time is up')
            self.assertEqual(text('#short .go'), 'Start again')
            self.assertEqual(opened.errors, [])


class CodeTests(unittest.TestCase):
    def test_code_fits_80x14_and_highlights_without_colour_only(self):
        line = 'value = compute_total(items, ' + 'x' * 50 + ')'
        self.assertEqual(len(line), 80)
        code = '\n'.join([line] * 14)
        extra = 'def total(xs):\n    return sum(xs)'
        deck = {
            'title': 'Code', 'lang': 'en', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'long', 'type': 'code', 'title': 'A long program',
                 'language': 'python', 'lines': [2, 3], 'code': code},
                {'id': 'words', 'type': 'code', 'title': 'Two keywords',
                 'language': 'python', 'lines': [], 'code': extra}
            ]}]
        }
        for style in STYLES:
            with helpers.built(deck, style=style) as html, \
                    helpers.opened(html) as opened:
                show(opened, 'long')
                self.assertEqual(opened.errors, [])
                info = opened.page.evaluate("""() => {
                  const wrap = document.querySelector('.t-code .codewrap');
                  const pre = document.querySelector('.t-code .code');
                  const lines = [...pre.querySelectorAll('.ln')];
                  const hl = lines[1], plain = lines[0];
                  return {over: wrap.dataset.over || '', sw: pre.scrollWidth,
                    cw: pre.clientWidth, sh: pre.scrollHeight, ch: pre.clientHeight,
                    dir: getComputedStyle(pre).direction, n: lines.length,
                    hlCount: lines.filter(l => l.classList.contains('hl')).length,
                    mark: getComputedStyle(hl.querySelector('.mk'), '::before').content,
                    hw: parseFloat(getComputedStyle(hl.querySelector('.tx')).fontWeight),
                    nw: parseFloat(getComputedStyle(plain.querySelector('.tx')).fontWeight),
                    shadow: getComputedStyle(hl).boxShadow,
                    bg: getComputedStyle(hl).backgroundColor};
                }""")
                self.assertEqual(info['over'], '', f'{style} code overflows: {info}')
                self.assertLessEqual(info['sw'], info['cw'] + 1, f'{style} too wide')
                self.assertLessEqual(info['sh'], info['ch'] + 1, f'{style} too tall')
                self.assertEqual(info['dir'], 'ltr')
                self.assertEqual(info['n'], 14)
                self.assertEqual(info['hlCount'], 2)
                self.assertNotEqual(info['mark'], 'none')
                self.assertGreater(info['hw'], info['nw'])
                self.assertTrue(info['shadow'] != 'none' or
                                info['bg'] not in ('rgba(0, 0, 0, 0)', 'transparent'))
                show(opened, 'words')
                kws = opened.page.evaluate("""() => {
                  const k = [...document.querySelectorAll('#words .kw')];
                  const pre = document.querySelector('#words .code');
                  return {words: k.map(e => e.textContent),
                    cols: [...new Set(k.map(e => getComputedStyle(e).color))],
                    size: parseFloat(getComputedStyle(pre).fontSize)};
                }""")
                self.assertEqual(set(kws['words']), {'def', 'return'})
                self.assertEqual(len(kws['cols']), 1)
                self.assertGreaterEqual(kws['size'], 36, f'{style} short code too small')


    def test_code_is_monospaced_and_left_to_right_in_every_style(self):
        chars = ''.join(chr(c) for c in range(0x20, 0x7f))
        deck = {
            'title': 'Code', 'lang': 'en', 'dir': 'rtl', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'code', 'type': 'code', 'title': 'Code', 'language': 'python',
                 'code': 'def total(xs):\n    return sum(xs)'},
            ]}],
        }
        for style in STYLES:
            with self.subTest(style=style), helpers.built(deck, style=style) as html, \
                    helpers.opened(html) as opened:
                show(opened, 'code')
                info = opened.page.evaluate("""(chars) => new Promise(resolve => {
                  document.fonts.ready.then(() => {
                    const pre = document.querySelector('.slide.on .code');
                    const tx = pre.querySelector('.tx');
                    const cs = getComputedStyle(tx);
                    const cv = document.createElement('canvas');
                    const ctx = cv.getContext('2d');
                    ctx.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' +
                      cs.fontSize + ' ' + cs.fontFamily;
                    const widths = [...chars].map(ch => ctx.measureText(ch).width);
                    resolve({min: Math.min(...widths), max: Math.max(...widths),
                      family: cs.fontFamily, dir: getComputedStyle(pre).direction});
                  });
                })""", chars)
                self.assertEqual(info['dir'], 'ltr', f'{style} code direction')
                self.assertIn('Noto Sans Mono', info['family'], f'{style} code font')
                self.assertLessEqual(info['max'] - info['min'], 0.02,
                                     f'{style} code is not monospaced: {info}')


class CalloutsTests(unittest.TestCase):
    def check_points(self, page, slide_id):
        return page.evaluate("""(id) => {
          const slide = KIT.els.find(e => e.id === id);
          const img = slide.querySelector('.cal-fig img').getBoundingClientRect();
          const marks = [...slide.querySelectorAll('.cal .mark')].map((m, i) => {
            const anchor = m.getBoundingClientRect();
            return {i, x: (anchor.left - img.left) / img.width * 100,
                    y: (anchor.top - img.top) / img.height * 100};
          });
          const fig = slide.querySelector('.cal-fig').getBoundingClientRect();
          const list = slide.querySelector('.cal-list').getBoundingClientRect();
          const steps = [...slide.querySelectorAll('.cal .mark')].map(e => +e.dataset.s);
          const itemSteps = [...slide.querySelectorAll('.cal .citem')].map(e => +e.dataset.s);
          return {marks, ratio: img.width / img.height,
            natural: slide.querySelector('.cal-fig img').naturalWidth /
                     slide.querySelector('.cal-fig img').naturalHeight,
            figLeft: fig.left, figRight: fig.right,
            listLeft: list.left, listRight: list.right, steps, itemSteps,
            dir: getComputedStyle(slide.querySelector('.cal')).direction,
            over: slide.querySelector('.cal').dataset.over || ''};
        }""", slide_id)

    def test_callouts_marks_stay_on_picture_points_wide_and_tall(self):
        deck, facts, files = fixture()
        one = deck_with(deck, [slide_of(deck, 'callouts-wide'),
                               slide_of(deck, 'callouts-tall')])
        with helpers.built(one, facts=facts, files=files) as html, \
                helpers.opened(html) as opened:
            for sid in ('callouts-wide', 'callouts-tall'):
                show(opened, sid)
                info = self.check_points(opened.page, sid)
                self.assertEqual(opened.errors, [])
                self.assertEqual(info['over'], '')
                self.assertAlmostEqual(info['ratio'], info['natural'], delta=.02)
                items = slide_of(deck, sid)['items']
                self.assertEqual(len(info['marks']), len(items))
                for mark, item in zip(info['marks'], items):
                    self.assertAlmostEqual(mark['x'], item['x'], delta=1.0)
                    self.assertAlmostEqual(mark['y'], item['y'], delta=1.0)
                self.assertLessEqual(info['figRight'], info['listLeft'] + 1)
                self.assertEqual(info['steps'], list(range(1, len(items) + 1)))
                self.assertEqual(info['itemSteps'], list(range(1, len(items) + 1)))


class PhotoAndBrandTests(unittest.TestCase):
    def test_images_all_five_types_missing_alt_and_brand_colour(self):
        deck, facts, files = fixture()
        deck['accent'] = '#0A6E5C'
        deck['accent_text'] = '#07493D'
        slide_of(deck, 'picture-wide').pop('image_alt')
        with built_forced(deck, facts=facts, files=files) as html, \
                helpers.opened(html) as opened:
            pg = opened.page
            self.assertEqual(opened.errors, [])
            for sid in ('cover', 'statement', 'picture-wide', 'picture-tall',
                        'quote-image', 'thanks'):
                show(opened, sid)
                info = pg.evaluate("""(id) => {
                  const s = KIT.els.find(e => e.id === id);
                  const i = s.querySelector('img.photo');
                  if (!i) return null;
                  return {alt: i.alt, w: i.naturalWidth, cls: i.className,
                    fit: getComputedStyle(i).objectFit};
                }""", sid)
                self.assertIsNotNone(info, sid)
                self.assertGreater(info['w'], 0, f'{sid} image did not load')
                if sid == 'picture-wide':
                    self.assertEqual(info['alt'], '')
                else:
                    self.assertTrue(info['alt'], f'{sid} lost alt text')
                if sid == 'picture-tall':
                    self.assertIn('fit-contain', info['cls'])
                    self.assertEqual(info['fit'], 'contain')
            show(opened, 'table-main')
            shadow = pg.evaluate(
                "getComputedStyle(document.querySelector('.t-table tbody td.hi')).boxShadow")
            self.assertIn('rgb(10, 110, 92)', shadow)
            show(opened, 'quote-text')
            self.assertEqual(pg.evaluate(
                "getComputedStyle(document.querySelector('.t-quote .qm')).color"),
                'rgb(7, 73, 61)')
            show(opened, 'code')
            self.assertGreaterEqual(pg.evaluate(
                "parseFloat(getComputedStyle(document.querySelector('#code .code')).fontSize)"),
                36)
            bad = pg.evaluate("""() => ({
              over: [...document.querySelectorAll('[data-over="1"]')]
                .map(e => e.closest('.slide').id),
              broken: [...document.querySelectorAll('img')]
                .filter(i => !i.naturalWidth).length,
              dirty: KIT.D.sections.flatMap(s => s.slides)
                .filter(s => s.image && s.art).map(s => s.id)})""")
            self.assertEqual(bad, {'over': [], 'broken': 0, 'dirty': []})


    def test_images_fill_their_place_for_every_size_shape_and_fit(self):
        variants = [(400, 300), (1200, 900), (4000, 3000),
                    (400, 600), (1200, 1800), (4000, 6000)]
        files = {}
        for w, h in variants:
            files[f'images/p-{w}x{h}.svg'] = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
                f'viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#336699"/>'
                f'</svg>')
        slides = []
        for w, h in variants:
            for fit in ('cover', 'contain'):
                path = f'images/p-{w}x{h}.svg'
                suffix = f'{w}x{h}-{fit}'
                slides.extend([
                    {'id': f'cover-{suffix}', 'type': 'cover', 'title': 'Photo',
                     'image': path, 'image_alt': 'A blue test picture', 'image_fit': fit},
                    {'id': f'statement-{suffix}', 'type': 'statement', 'text': 'Photo',
                     'image': path, 'image_alt': 'A blue test picture', 'image_fit': fit},
                    {'id': f'picture-{suffix}', 'type': 'picture', 'say': 'Photo',
                     'image': path, 'image_alt': 'A blue test picture', 'image_fit': fit},
                    {'id': f'quote-{suffix}', 'type': 'quote', 'text': 'A short line',
                     'who': 'Maren Holt', 'image': path, 'image_alt': 'A blue test picture',
                     'image_fit': fit},
                    {'id': f'thanks-{suffix}', 'type': 'thanks', 'title': 'Photo',
                     'image': path, 'image_alt': 'A blue test picture', 'image_fit': fit},
                ])
        deck = {'title': 'Photo place', 'lang': 'en', 'style': 'bureau',
                'sections': [{'title': 'One', 'slides': slides}]}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(deck, files=files, style=style) as html, \
                    helpers.opened(html) as opened:
                self.assertEqual(opened.errors, [], style)
                for i in range(opened.page.evaluate('KIT.els.length')):
                    opened.page.evaluate('(i) => KIT.show(i, {full: true})', i)
                    opened.page.wait_for_timeout(30)
                    info = opened.page.evaluate("""() => {
                      const img = document.querySelector('.slide.on img.photo');
                      if (!img) return null;
                      const parent = img.parentElement;
                      const cs = getComputedStyle(parent);
                      const k = document.getElementById('stage')
                        .getBoundingClientRect().width / 1920;
                      const r = img.getBoundingClientRect();
                      return {id: KIT.els[KIT.state().i].id,
                        nw: img.naturalWidth, nh: img.naturalHeight,
                        w: r.width / k, h: r.height / k,
                        pw: parent.clientWidth - parseFloat(cs.paddingLeft) -
                          parseFloat(cs.paddingRight),
                        ph: parent.clientHeight - parseFloat(cs.paddingTop) -
                          parseFloat(cs.paddingBottom),
                        fit: getComputedStyle(img).objectFit};
                    }""")
                    self.assertIsNotNone(info, style)
                    sid = info['id']
                    fit = sid.rsplit('-', 1)[1]
                    self.assertEqual(info['fit'], fit, f'{style} {sid}: object-fit')
                    width, height = [int(n) for n in sid.split('-')[1].split('x')]
                    self.assertEqual((info['nw'], info['nh']), (width, height),
                                     f'{style} {sid}: natural size')
                    self.assertGreater(info['pw'], 20, f'{style} {sid}: place width')
                    self.assertGreater(info['ph'], 20, f'{style} {sid}: place height')
                    if fit == 'cover':
                        self.assertAlmostEqual(info['w'], info['pw'], delta=2,
                                               msg=f'{style} {sid}: cover width')
                        self.assertAlmostEqual(info['h'], info['ph'], delta=2,
                                               msg=f'{style} {sid}: cover height')
                    else:
                        ratio = (info['w'] / info['h']) / (width / height)
                        self.assertAlmostEqual(ratio, 1, delta=.02,
                                               msg=f'{style} {sid}: contain keeps its shape')
                        self.assertLessEqual(info['w'], info['pw'] + 2,
                                             f'{style} {sid}: contain wider than place')
                        self.assertLessEqual(info['h'], info['ph'] + 2,
                                             f'{style} {sid}: contain taller than place')


class RtlTests(unittest.TestCase):
    def test_rtl_arabic_new_types_and_brand(self):
        for style in ('bureau', 'editorial'):
            with helpers.built(TYPES / 'rtl', style=style) as html, \
                    helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(pg.evaluate('document.documentElement.dir'), 'rtl')
                self.assertEqual(pg.evaluate('document.documentElement.lang'), 'ar')
                self.assertEqual(opened.errors, [], style)
                show(opened, 'quote-image')
                marks = pg.evaluate(
                    "[...document.querySelectorAll('#quote-image .qm')].map(e => e.textContent)")
                self.assertEqual(marks, ['\u00ab', '\u00bb'])
                self.assertEqual(pg.evaluate(
                    "document.querySelector('#quote-image .qfig img').alt"),
                    'ركن قراءة فيه مصباح وكتب ونبتة')
                show(opened, 'code')
                code = pg.evaluate("""() => {
                  const pre = document.querySelector('.t-code .code');
                  const k = [...pre.querySelectorAll('.kw')];
                  return {dir: getComputedStyle(pre).direction,
                    cols: [...new Set(k.map(e => getComputedStyle(e).color))]};
                }""")
                self.assertEqual(code['dir'], 'ltr')
                # one keyword colour, plus a readable one on the highlighted line
                self.assertLessEqual(len(code['cols']), 2)
                show(opened, 'break')
                self.assertEqual(pg.locator('#break .go').text_content(), 'ابدأ')
                for sid in ('table-main', 'table-eight'):
                    show(opened, sid)
                    self.assertIsNone(pg.get_attribute(f'#{sid} .tbl', 'data-over'))
                    rows = frac_lefts(pg, sid)
                    checked = 0
                    for col in range(len(rows[0])):
                        cells = [row[col] for row in rows]
                        if not any(c and c[1] for c in cells):
                            continue
                        checked += 1
                        self.assertTrue(all(c is not None for c in cells), cells)
                        lefts = [c[0] for c in cells]
                        self.assertLess(max(lefts) - min(lefts), 1.5,
                                        f'{style} {sid} col {col}')
                    self.assertGreaterEqual(checked, 3)
                for sid in ('callouts-wide', 'callouts-tall'):
                    show(opened, sid)
                    info = CalloutsTests().check_points(pg, sid)
                    items = slide_of(
                        json.loads((TYPES / 'rtl' / 'deck.json').read_text(encoding='utf-8')),
                        sid)['items']
                    for mark, item in zip(info['marks'], items):
                        self.assertAlmostEqual(mark['x'], item['x'], delta=1.2)
                        self.assertAlmostEqual(mark['y'], item['y'], delta=1.2)
                    self.assertLessEqual(info['listRight'], info['figLeft'] + 1)
                show(opened, 'table-main')
                shadow = pg.evaluate(
                    "getComputedStyle(document.querySelector('#table-main tbody td.hi'))"
                    ".boxShadow")
                self.assertTrue('rgb(10, 110, 92)' in shadow or
                                'rgb(7, 73, 61)' in shadow, shadow)

    def test_rtl_six_column_eight_row_table_fits_all_styles(self):
        for style in STYLES:
            with helpers.built(TYPES / 'rtl', style=style) as html, \
                    helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                for sid in ('table-main', 'table-eight'):
                    show(opened, sid)
                    self.assertIsNone(pg.get_attribute(f'#{sid} .tbl', 'data-over'),
                                      f'{style} {sid} overflows')
                    size = pg.evaluate(
                        f"parseFloat(getComputedStyle(document.querySelector("
                        f"'#{sid} tbody td')).fontSize)")
                    self.assertGreaterEqual(size, 30, f'{style} {sid} too small')
                    self.assertLessEqual(size, 54, f'{style} {sid} too large')


class FixtureTests(unittest.TestCase):
    def test_fixture_has_types_awkward_cases_and_two_shapes(self):
        deck, _, files = fixture()
        slides = [s for sec in deck['sections'] for s in sec['slides']]
        types = {s['type'] for s in slides}
        self.assertTrue(NEW_TYPES <= types, NEW_TYPES - types)
        self.assertTrue({'cover', 'statement', 'picture', 'thanks'} <= types)
        tables = [s for s in slides if s['type'] == 'table']
        self.assertTrue(any(len(t['rows']) == 1 for t in tables))
        self.assertTrue(any(len(t['rows']) == 8 for t in tables))
        self.assertTrue(any(len(t['columns']) == 6 for t in tables))
        pictures = {s['id']: s for s in slides if s['type'] == 'picture'}
        self.assertEqual(pictures['picture-wide']['image_fit'], 'cover')
        self.assertEqual(pictures['picture-tall']['image_fit'], 'contain')
        quotes = [s for s in slides if s['type'] == 'quote']
        self.assertTrue(any('image' in q for q in quotes))
        self.assertTrue(any('image' not in q for q in quotes))
        wide = png_size(files['images/wide.png'])
        tall = png_size(files['images/tall.png'])
        self.assertGreater(wide[0] / wide[1], 1.4)
        self.assertLess(tall[0] / tall[1], .7)
        rtl, _, _ = fixture('rtl')
        rtypes = {s['type'] for sec in rtl['sections'] for s in sec['slides']}
        self.assertTrue(NEW_TYPES <= rtypes, NEW_TYPES - rtypes)
        self.assertEqual(rtl['accent'], '#0A6E5C')


if __name__ == '__main__':
    unittest.main()
