"""Wave 3 fix tests for lane types: tables, photos, titles, units, break, cards, RTL art and facts."""
import contextlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
DECKS = KIT / 'tests' / 'decks'
TYPES = DECKS / 'types'
FULL = TYPES / 'full'
FULL_RTL = TYPES / 'full-rtl'
STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
PARALLEL = True


@contextlib.contextmanager
def built_forced(deck, files=None, style=None):
    tmp = Path(tempfile.mkdtemp(prefix='slides-kit-fix-'))
    try:
        src = tmp / 'deck'
        src.mkdir()
        (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
        for name, content in (files or {}).items():
            target = src / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding='utf-8')
        out = tmp / 'deck.html'
        cmd = [sys.executable, str(helpers.SCRIPTS / 'build.py'), str(src), '-o',
               str(out), '--force']
        if style:
            cmd += ['--style', style]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise RuntimeError(f'build failed: {proc.stderr[-500:]}')
        yield out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


SPLIT_JS = """() => {
  const slide = document.querySelector('.slide.on');
  const bad = [];
  const range = document.createRange();
  const walk = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
  for (let part = walk.nextNode(); part; part = walk.nextNode()) {
    const parent = part.parentElement;
    if (!parent || !part.textContent.trim()) continue;
    if (parent.closest('.code, svg, script, style, .sr, [hidden]')) continue;
    const cs = getComputedStyle(parent);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    if (parent.getBoundingClientRect().width < 1) continue;
    const re = /\\S+/g;
    let match;
    while ((match = re.exec(part.textContent))) {
      range.setStart(part, match.index);
      range.setEnd(part, match.index + match[0].length);
      const rects = [...range.getClientRects()].filter(r => r.width > .5 && r.height > .5);
      const rows = [];
      for (const rect of rects) {
        if (!rows.some(top => Math.abs(top - rect.top) < Math.max(2, rect.height * .4))) {
          rows.push(rect.top);
        }
      }
      if (rows.length > 1) bad.push({word: match[0], tag: parent.tagName,
        cls: String(parent.className).slice(0, 40)});
    }
  }
  return bad;
}"""


def assert_words_whole(testcase, page, style, slide_id):
    bad = page.evaluate(SPLIT_JS)
    testcase.assertEqual(bad, [], f'{style} {slide_id}: split words {bad[:4]}')


def galley(folder):
    files = {}
    for path in Path(folder).rglob('*'):
        if not path.is_file():
            continue
        rel = path.relative_to(folder).as_posix()
        if rel in ('deck.json', 'facts.json', 'brand.json'):
            continue
        files[rel] = path.read_bytes()
    return files


def show_id(page, slide_id):
    idx = page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    if idx < 0:
        raise AssertionError(f'no slide {slide_id}')
    page.evaluate('(i) => KIT.show(i, {full: true})', idx)
    page.wait_for_timeout(60)
    return idx


class FullDeckTests(unittest.TestCase):
    def test_full_deck_fits_all_styles(self):
        deck = json.loads((FULL / 'deck.json').read_text(encoding='utf-8'))
        files = galley(FULL)
        brand = json.loads((FULL / 'brand.json').read_text(encoding='utf-8'))
        files['brand.json'] = json.dumps(brand).encode()
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    FULL, style=style, files=files) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                pg.wait_for_timeout(300)
                n = pg.evaluate('KIT.els.length')
                slides = []
                for i in range(n):
                    pg.evaluate('(i) => KIT.show(i, {full: true})', i)
                    pg.wait_for_timeout(20)
                    slides.append(pg.evaluate("""(i) => {
                      const k = document.getElementById('stage')
                        .getBoundingClientRect().width / 1920;
                      const rect = e => { const r = e.getBoundingClientRect();
                        return {l: r.left / k, t: r.top / k, r: r.right / k, b: r.bottom / k}; };
                      const s = KIT.els[i];
                      const info = {id: s.id, type: KIT.L[i].type,
                        over: [...s.querySelectorAll('[data-over="1"]')].map(e => e.className)};
                      const h2 = s.querySelector('.h h2');
                      if (h2) info.title = {fs: parseFloat(getComputedStyle(h2).fontSize),
                        box: rect(h2), wrap: getComputedStyle(h2).textWrap};
                      info.cards = [...s.querySelectorAll('.pts > li, .stp > li')].map(li => ({
                        sw: li.scrollWidth, cw: li.clientWidth, sh: li.scrollHeight,
                        ch: li.clientHeight,
                        bad: [...li.querySelectorAll('h3, p')].filter(t => {
                          const tr = t.getBoundingClientRect(), lr = li.getBoundingClientRect();
                          return tr.left < lr.left - 2 || tr.right > lr.right + 2 ||
                            tr.bottom > lr.bottom + 3; }).length
                      }));
                      const cal = s.querySelector('.cal');
                      if (cal) info.callouts = {bottom: rect(cal).b,
                        last: Math.max(...[...s.querySelectorAll('.citem')].map(e => rect(e).b)),
                        list: s.querySelector('.cal-list').scrollHeight <=
                          s.querySelector('.cal-list').clientHeight + 1};
                      const num = s.querySelector('.one');
                      if (num) info.number = {
                        over: [...s.querySelectorAll('.one [data-over="1"]')].length,
                        span: (() => { const e = s.querySelector('.one .big span');
                          if (!e) return null;
                          const r = rect(e), big = rect(s.querySelector('.one .big'));
                          return {inside: r.l >= big.l - 2 && r.r <= big.r + 2,
                            top: r.t, bottom: r.b}; })()};
                      const cmp = s.querySelector('.cmp');
                      if (cmp) info.hi = [...cmp.querySelectorAll('.side')]
                        .filter(e => e.classList.contains('hi')).map(e => e.className);
                      const code = s.querySelector('.code');
                      if (code) info.lines = code.querySelectorAll('.ln').length;
                      const table = s.querySelector('.tbl table');
                      if (table) { info.rows = table.querySelectorAll('tbody tr').length;
                        info.cols = table.querySelectorAll('thead th').length; }
                      return info;
                    }""", i))
                for item in slides:
                    self.assertEqual(item['over'], [], f'{style} {item["id"]} over {item["over"]}')
                    if 'title' in item:
                        self.assertGreaterEqual(item['title']['fs'], 44,
                                                f'{style} {item["id"]} title too small')
                        self.assertIn('balance', item['title']['wrap'])
                    for card in item['cards']:
                        self.assertEqual(card['bad'], 0, f'{style} {item["id"]} card text out')
                        self.assertLessEqual(card['sw'], card['cw'] + 1, f'{style} {item["id"]} wide')
                        self.assertLessEqual(card['sh'], card['ch'] + 2, f'{style} {item["id"]} tall')
                    if 'callouts' in item:
                        c = item['callouts']
                        self.assertLessEqual(c['last'], c['bottom'] + 1,
                                             f'{style} callouts list below body')
                        self.assertTrue(c['list'], f'{style} callouts list does not fit')
                    if item['id'] == 'code':
                        self.assertEqual(item.get('lines'), 14,
                                         f'{style} code line count')
                    if item['id'] == 'log':
                        self.assertEqual(item.get('rows'), 8, f'{style} table rows')
                        self.assertEqual(item.get('cols'), 6, f'{style} table columns')
                    assert_words_whole(self, pg, style, item['id'])
                    if 'number' in item:
                        self.assertEqual(item['number']['over'], 0)
                        if item['number']['span']:
                            self.assertTrue(item['number']['span']['inside'],
                                            f'{style} number unit outside box')
                    if item['type'] == 'compare':
                        self.assertEqual(len(item['hi']), 1, f'{style} compare highlight')
                        self.assertIn('hi', item['hi'][0].split())

    def test_full_rtl_deck_words_stay_whole(self):
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    FULL_RTL, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                self.assertEqual(pg.evaluate('document.documentElement.dir'), 'rtl')
                pg.wait_for_timeout(300)
                n = pg.evaluate('KIT.els.length')
                for i in range(n):
                    pg.evaluate('(i) => KIT.show(i, {full: true})', i)
                    pg.wait_for_timeout(20)
                    sid = pg.evaluate('KIT.els[KIT.state().i].id')
                    assert_words_whole(self, pg, style, sid)


class TableScaleTests(unittest.TestCase):
    def test_table_figures_stay_apart_at_small_windows(self):
        deck = json.loads((TYPES / 'deck.json').read_text(encoding='utf-8'))
        facts = json.loads((TYPES / 'facts.json').read_text(encoding='utf-8'))
        files = {'images/' + p.name: p.read_bytes()
                 for p in (TYPES / 'images').iterdir() if p.is_file()}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, facts=facts, files=files, style=style) as html:
                for viewport in ((1366, 768), (1024, 768)):
                    with helpers.opened(html, viewport=viewport) as opened:
                        pg = opened.page
                        self.assertEqual(opened.errors, [], f'{style} {viewport}')
                        for sid in ('table-main', 'table-eight'):
                            show_id(pg, sid)
                            self.assertIsNone(pg.get_attribute(f'#{sid} .tbl', 'data-over'),
                                              f'{style} {viewport} {sid}')
                            clips = pg.evaluate("""(id) => {
                              const s = document.getElementById(id);
                              return [...s.querySelectorAll('tbody tr')].flatMap(tr =>
                                [...tr.children].map(td => {
                                  const nv = td.querySelector('.nv');
                                  if (!nv) return null;
                                  const w = nv.querySelector('.whole').getBoundingClientRect();
                                  const f = nv.querySelector('.frac').getBoundingClientRect();
                                  const t = nv.querySelector('.tail').getBoundingClientRect();
                                  const pre = nv.querySelector('.frac').textContent.length
                                    ? f : t;
                                  return {id, gap: pre.left - w.right,
                                    overlap: w.right - pre.left};
                                }).filter(Boolean)).filter(x => x.overlap > 1.5);
                            }""", sid)
                            self.assertEqual(clips, [], f'{style} {viewport} {sid}: {clips[:2]}')


class PhotoTests(unittest.TestCase):
    def test_photos_keep_shape_crop_limit_text_room_and_callouts(self):
        wide = (TYPES / 'images' / 'wide.png').read_bytes()
        tall = (TYPES / 'images' / 'tall.png').read_bytes()
        logo = (FULL / 'images' / 'logo.png').read_bytes()
        harbour = (FULL / 'images' / 'wide_harbour.png').read_bytes()
        items = [
            {'x': 12, 'y': 15, 'text':
             'A long callout sentence that fills its line and tells the room where the '
             'ticket hut sits beside the gate, the board and the waiting bench.'},
            {'x': 76, 'y': 36, 'text':
             'Another long callout sentence that fills its line and names the sign on the '
             'board by the north pier, the clock and the little window behind it.'},
            {'x': 45, 'y': 28, 'text':
             'A third long callout sentence that fills its line and points at the clock '
             'above the waiting room door where every boat time is written down.'},
            {'x': 88, 'y': 82, 'text':
             'A fourth long callout sentence that fills its line and marks the kiosk '
             'window at the far side of the hall near the ramp and the bicycle racks.'},
            {'x': 24, 'y': 78, 'text':
             'A fifth long callout sentence that fills its line and points at the benches '
             'where people wait for the boat when the weather turns cold.'},
            {'x': 66, 'y': 78, 'text':
             'A sixth long callout sentence that fills its line and marks the ramp that '
             'takes prams down to the water beside the timetable board.'}
        ]
        deck = {
            'title': 'Photo shapes', 'style': 'bureau', 'lang': 'en',
            'brand': 'brand.json',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover-photo', 'type': 'cover', 'title': 'A cover photo',
                 'image': 'images/wide.png', 'image_alt': 'A wide test picture'},
                {'id': 'statement-photo', 'type': 'statement', 'text': 'A statement.',
                 'image': 'images/tall.png', 'image_alt': 'A tall test picture'},
                {'id': 'pic-wide', 'type': 'picture', 'title': 'A wide picture without a fit',
                 'image': 'images/wide.png', 'image_alt': 'A wide test picture',
                 'say': 'A caption that runs over two or three lines so the picture '
                        'has to leave room for all of it above.'},
                {'id': 'pic-tall', 'type': 'picture', 'title': 'A tall picture beside words',
                 'image': 'images/tall.png', 'image_alt': 'A tall test picture',
                 'say': 'A tall picture keeps its whole shape while this sentence stands beside it.'},
                {'id': 'pic-cover', 'type': 'picture', 'title': 'Explicit cover',
                 'image': 'images/wide.png', 'image_alt': 'A wide test picture',
                 'image_fit': 'cover', 'say': 'Cover is obeyed.'},
                {'id': 'pic-contain', 'type': 'picture', 'title': 'Explicit contain',
                 'image': 'images/tall.png', 'image_alt': 'A tall test picture',
                 'image_fit': 'contain', 'say': 'Contain shows it whole.'},
                {'id': 'pic-wide-contain', 'type': 'picture', 'title': 'Wide contain',
                 'image': 'images/wide.png', 'image_alt': 'A wide test picture',
                 'image_fit': 'contain', 'say': 'No wide empty bars.'},
                {'id': 'quote-tall', 'type': 'quote', 'text': 'A short line.',
                 'who': 'Maren Holt', 'image': 'images/tall.png',
                 'image_alt': 'A tall test picture'},
                {'id': 'callouts', 'type': 'callouts', 'title': 'Six callouts on one plan',
                 'image': 'images/harbour.png',
                 'image_alt': 'A wide harbour plan with a ticket hut, sign and ramp',
                 'items': items}
            ]}]
        }
        files = {'images/wide.png': wide, 'images/tall.png': tall,
                 'images/logo.png': logo, 'images/harbour.png': harbour,
                 'brand.json': json.dumps({'logo': 'images/logo.png',
                   'logo_alt': 'Test logo', 'footer': 'Test footer'}).encode()}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, files=files, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                for sid in ('cover-photo', 'statement-photo'):
                    show_id(pg, sid)
                    art = pg.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const im = s.querySelector('.art img.photo');
                      const art = im.closest('.art');
                      const ir = im.getBoundingClientRect(), ar = art.getBoundingClientRect();
                      const cs = getComputedStyle(art);
                      return {fit: getComputedStyle(im).objectFit,
                        ratio: ir.width / ir.height,
                        nat: im.naturalWidth / im.naturalHeight,
                        inside: ir.left >= ar.left - 2 && ir.right <= ar.right + 2 &&
                          ir.top >= ar.top - 2 && ir.bottom <= ar.bottom + 2,
                        bg: cs.backgroundColor, bw: parseFloat(cs.borderTopWidth)};
                    }""")
                    self.assertEqual(art['fit'], 'contain', f'{style} {sid}')
                    self.assertAlmostEqual(art['ratio'] / art['nat'], 1, delta=.02,
                                           msg=f'{style} {sid} art frame shape')
                    self.assertTrue(art['inside'], f'{style} {sid} art photo outside slot')
                    self.assertEqual(art['bg'], 'rgba(0, 0, 0, 0)', f'{style} {sid} art bars')
                    self.assertEqual(art['bw'], 0, f'{style} {sid} art frame border')
                for sid in ('pic-wide', 'pic-tall', 'pic-cover', 'pic-contain',
                            'pic-wide-contain'):
                    show_id(pg, sid)
                    info = pg.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const im = s.querySelector('img.photo'); const pic = s.querySelector('.pic');
                      const say = s.querySelector(':scope > .say');
                      const r = e => e.getBoundingClientRect();
                      const ir = r(im), pr = r(pic), sr = say ? r(say) : null;
                      return {fit: getComputedStyle(im).objectFit,
                        nat: im.naturalWidth / im.naturalHeight,
                        ratio: ir.width / ir.height, iw: ir.width, ih: ir.height,
                        pw: r(s.firstElementChild.nextElementSibling || pic).width,
                        pic: {l: pr.left, r: pr.right, t: pr.top, b: pr.bottom, w: pr.width, h: pr.height},
                        say: sr && {l: sr.left, r: sr.right, t: sr.top, b: sr.bottom,
                          h: sr.height},
                        pad: getComputedStyle(pic).paddingTop,
                        tall: s.classList.contains('tall-photo')};
                    }""")
                    if sid in ('pic-wide', 'pic-tall'):
                        if info['fit'] == 'contain':
                            self.assertAlmostEqual(info['ratio'] / info['nat'], 1, delta=.02,
                                                   msg=f'{style} {sid} frame shape')
                        else:
                            loss = 1 - min(info['ratio'] / info['nat'], info['nat'] / info['ratio'])
                            self.assertLessEqual(loss, .21, f'{style} {sid} crops too much')
                    elif sid == 'pic-cover':
                        self.assertEqual(info['fit'], 'cover')
                    else:
                        self.assertEqual(info['fit'], 'contain')
                        self.assertEqual(info['pad'], '0px', f'{style} {sid} card padding')
                        self.assertAlmostEqual(info['ratio'] / info['nat'], 1, delta=.02,
                                               msg=f'{style} {sid} contains without bars')
                    if info['tall']:
                        self.assertIn(sid, ('pic-tall', 'pic-contain'),
                                      f'{style} {sid} should not be tall layout')
                        self.assertEqual(info['pad'], '0px', f'{style} {sid} card padding')
                        s = info['say']
                        self.assertTrue(s['r'] <= info['pic']['l'] + 1 or
                                        s['l'] >= info['pic']['r'] - 1,
                                        f'{style} tall photo and text overlap {info}')
                    elif info['say'] and info['say']['h'] > 0:
                        self.assertGreater(info['say']['t'], info['pic']['b'] - 1,
                                           f'{style} {sid} say overlaps photo')
                show_id(pg, 'quote-tall')
                q = pg.evaluate("""() => {
                  const im = document.querySelector('.slide.on .qfig img');
                  const r = im.getBoundingClientRect();
                  const qf = im.closest('.qfig').getBoundingClientRect();
                  return {fit: getComputedStyle(im).objectFit,
                    ratio: r.width / r.height, nat: im.naturalWidth / im.naturalHeight,
                    inside: qf.width + 2 >= r.width && qf.height + 2 >= r.height};
                }""")
                self.assertEqual(q['fit'], 'contain', style)
                self.assertAlmostEqual(q['ratio'] / q['nat'], 1, delta=.02, msg=style)
                self.assertTrue(q['inside'], style)
                show_id(pg, 'callouts')
                cal = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const img = s.querySelector('.cal-fig .shotimg');
                  const fr = s.querySelector('.frame'); const fig = s.querySelector('.cal-fig');
                  const cal = s.querySelector('.cal'); const list = s.querySelector('.cal-list');
                  const items = [...s.querySelectorAll('.citem')];
                  const im = img.getBoundingClientRect(), f = fr.getBoundingClientRect();
                  const fs = getComputedStyle(fig);
                  const padX = parseFloat(fs.paddingLeft) + parseFloat(fs.paddingRight) +
                    parseFloat(fs.borderLeftWidth) + parseFloat(fs.borderRightWidth);
                  const padY = parseFloat(fs.paddingTop) + parseFloat(fs.paddingBottom) +
                    parseFloat(fs.borderTopWidth) + parseFloat(fs.borderBottomWidth);
                  const marks = [...s.querySelectorAll('.mark')].map((m, i) => {
                    const a = m.getBoundingClientRect();
                    const pin = m.querySelector('.pin').getBoundingClientRect();
                    const lead = m.querySelector('.lead').getBoundingClientRect();
                    const ls = getComputedStyle(m.querySelector('.lead'));
                    return {x: (a.left - im.left) / im.width * 100,
                      y: (a.top - im.top) / im.height * 100,
                      dx: (pin.left + pin.width / 2 - a.left) / pin.width,
                      dy: (pin.top + pin.height / 2 - a.top) / pin.height,
                      pw: pin.width, lw: lead.width, lh: lead.height,
                      leadLeft: ls.left, leadTop: ls.top};
                  });
                  return {fit: getComputedStyle(img).objectFit,
                    nat: img.naturalWidth / img.naturalHeight,
                    ratio: f.width / f.height, frame: [f.left, f.top, f.right, f.bottom],
                    img: [im.left, im.top, im.right, im.bottom],
                    figW: fig.getBoundingClientRect().width, figH: fig.getBoundingClientRect().height,
                    frameW: f.width, frameH: f.height, padX, padY,
                    calBottom: cal.getBoundingClientRect().bottom,
                    lastBottom: Math.max(...items.map(e => e.getBoundingClientRect().bottom)),
                    listFits: list.scrollHeight <= list.clientHeight + 1,
                    marks, over: cal.dataset.over || '',
                    alt: img.alt};
                }""")
                self.assertEqual(cal['fit'], 'contain', style)
                self.assertAlmostEqual(cal['ratio'] / cal['nat'], 1, delta=.02,
                                       msg=f'{style} callout picture shape')
                self.assertLessEqual(cal['figW'], cal['frameW'] + cal['padX'] + 6,
                                     f'{style} callout card wider than picture')
                self.assertLessEqual(cal['figH'], cal['frameH'] + cal['padY'] + 6,
                                     f'{style} callout card taller than picture')
                self.assertLessEqual(cal['lastBottom'], cal['calBottom'] + 1,
                                     f'{style} callout list off slide')
                self.assertTrue(cal['listFits'], f'{style} callout list does not fit')
                self.assertEqual(cal['over'], '', f'{style} callout over flagged')
                self.assertEqual(cal['alt'], 'A wide harbour plan with a ticket hut, sign and ramp')
                self.assertEqual(len(cal['marks']), 6)
                for mark, item in zip(cal['marks'], items):
                    self.assertAlmostEqual(mark['x'], item['x'], delta=1.0, msg=style)
                    self.assertAlmostEqual(mark['y'], item['y'], delta=1.0, msg=style)
                    dist = (mark['dx'] ** 2 + mark['dy'] ** 2) ** .5
                    self.assertGreater(dist, .45, f'{style} pin covers its point')
                    self.assertGreater(mark['lw'], 10, f'{style} no leader line')
                    self.assertEqual((mark['leadLeft'], mark['leadTop']), ('0px', '0px'),
                                     f'{style} leader not at point')

    def test_tall_photo_alignment_and_say_size_ltr_rtl(self):
        files = {'images/tall.png': (TYPES / 'images' / 'tall.png').read_bytes()}
        base = {'title': 'A tall photo', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'tall', 'type': 'picture', 'title': 'The tall shelf',
                     'image': 'images/tall.png', 'image_alt': 'A tall picture',
                     'say': 'A sentence beside a tall picture uses the room it has.'}]}]}
        for direction in ('ltr', 'rtl'):
            deck = dict(base, dir=direction)
            for style in STYLES:
                with self.subTest(style=style, direction=direction), helpers.built(
                        deck, files=files, style=style) as html, \
                        helpers.opened(html) as opened:
                    pg = opened.page
                    self.assertEqual(opened.errors, [], f'{style} {direction}')
                    show_id(pg, 'tall')
                    info = pg.evaluate("""() => {
                      const s = document.querySelector('.slide.on');
                      const r = e => e.getBoundingClientRect();
                      const pic = r(s.querySelector('.pic'));
                      const head = r(s.querySelector('.h'));
                      const say = s.querySelector('.say');
                      const old = parseFloat(getComputedStyle(say).fontSize);
                      s.style.setProperty('--tall-say-size', '72px');
                      const custom = parseFloat(getComputedStyle(say).fontSize);
                      s.style.removeProperty('--tall-say-size');
                      return {pic: {l: pic.left, r: pic.right}, head: {l: head.left, r: head.right},
                        fs: old, custom, tall: s.classList.contains('tall-photo')};
                    }""")
                    self.assertTrue(info['tall'], f'{style} {direction}: not tall layout')
                    if direction == 'ltr':
                        self.assertAlmostEqual(info['pic']['l'], info['head']['l'], delta=2,
                                               msg=f'{style} tall photo not aligned with title')
                    else:
                        self.assertAlmostEqual(info['pic']['r'], info['head']['r'], delta=2,
                                               msg=f'{style} RTL tall photo not aligned with title')
                    self.assertGreaterEqual(info['fs'], 60,
                                            f'{style} {direction}: tall say small')
                    self.assertAlmostEqual(info['custom'], 72, delta=1,
                                           msg=f'{style} --tall-say-size not used')

    def test_callouts_rtl_marks_are_not_mirrored(self):
        files = {'images/harbour.png': (FULL / 'images' / 'wide_harbour.png').read_bytes()}
        item = {'x': 76, 'y': 36, 'text': 'A point on the right side of the plan.'}
        deck = {'title': 'Callouts', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
                'locale': 'ar-EG', 'sections': [{'title': 'One', 'slides': [
                    {'id': 'cal', 'type': 'callouts', 'title': 'واحدة',
                     'image': 'images/harbour.png', 'image_alt': 'خطة',
                     'items': [item]}]}]}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, files=files, style=style) as html, helpers.opened(html) as opened:
                show_id(opened.page, 'cal')
                info = opened.page.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const im = s.querySelector('.shotimg').getBoundingClientRect();
                  const m = s.querySelector('.mark'); const a = m.getBoundingClientRect();
                  const pin = m.querySelector('.pin').getBoundingClientRect();
                  const lead = m.querySelector('.lead').getBoundingClientRect();
                  return {x: (a.left - im.left) / im.width * 100,
                    y: (a.top - im.top) / im.height * 100,
                    dx: pin.left + pin.width / 2 - a.left,
                    dy: pin.top + pin.height / 2 - a.top,
                    dir: getComputedStyle(s.querySelector('.cal')).direction,
                    leadDir: getComputedStyle(s.querySelector('.marks')).direction,
                    leadW: lead.width, pinText: m.querySelector('.pin').textContent};
                }""")
                self.assertAlmostEqual(info['x'], item['x'], delta=1.0, msg=style)
                self.assertAlmostEqual(info['y'], item['y'], delta=1.0, msg=style)
                self.assertGreater(info['dx'], 5, f'{style} RTL mark offset mirrored')
                self.assertLess(info['dy'], -5, f'{style} RTL mark offset mirrored')
                self.assertEqual(info['leadDir'], 'ltr', style)
                self.assertGreater(info['leadW'], 10, style)
                self.assertEqual(info['pinText'], '١', style)


class TitleAndNumberTests(unittest.TestCase):
    def test_three_line_titles_and_units_fit(self):
        deck = {'title': 'Fit', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'title', 'type': 'table', 'title':
                     'How one ferry slip\nlost its waiting room\nand found a timetable',
                     'columns': ['A', 'B'], 'rows': [['1', '2']]},
                    {'id': 'title-natural', 'type': 'points',
                     'title': 'Six hidden costs of an untimed ferry slipway at the north gate',
                     'items': [{'head': 'One', 'text': 'A reason.'},
                               {'head': 'Two', 'text': 'Another reason.'}]},
                    {'id': 'num-long', 'type': 'number', 'title': 'Big number',
                     'number': '1,284,567',
                     'unit': 'passenger journeys a year across the whole valley',
                     'text': 'counted by hand'},
                    {'id': 'num-short', 'type': 'number', 'title': 'Short unit',
                     'number': '18', 'unit': 'hours a week', 'text': 'saved'}]}]}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                for sid in ('title', 'title-natural'):
                    show_id(pg, sid)
                    info = pg.evaluate("""() => {
                      const h = document.querySelector('.slide.on .h h2');
                      const cs = getComputedStyle(h);
                      return {fs: parseFloat(cs.fontSize), wrap: cs.textWrap,
                        over: h.dataset.over || '', sh: h.scrollHeight, ch: h.clientHeight,
                        br: h.querySelectorAll('br').length};
                    }""")
                    self.assertGreaterEqual(info['fs'], 44, f'{style} {sid} tiny title')
                    self.assertIn('balance', info['wrap'], style)
                    self.assertEqual(info['over'], '', f'{style} {sid} title over')
                show_id(pg, 'num-long')
                info = pg.evaluate("""() => {
                  const e = document.querySelector('.slide.on .one .big');
                  const b = e.querySelector('b').getBoundingClientRect();
                  const s = e.querySelector('span');
                  const sr = s.getBoundingClientRect(), er = e.getBoundingClientRect();
                  const words = s.textContent.trim().split(/\\s+/);
                  const node = s.firstChild;
                  const single = words.every(w => {
                    const at = s.textContent.indexOf(w);
                    const r = document.createRange();
                    r.setStart(node, at); r.setEnd(node, at + w.length);
                    return [...r.getClientRects()].filter(x => x.width > .5 && x.height > .5)
                      .length === 1;
                  });
                  const br = e.querySelector('b').getBoundingClientRect();
                  return {fs: parseFloat(getComputedStyle(s).fontSize),
                    inside: sr.left >= er.left - 2 && sr.right <= er.right + 2 &&
                      sr.bottom <= er.bottom + 2 && sr.top >= er.top - 2,
                    below: sr.top >= br.top + br.height * .6 && sr.top >= br.bottom - 24,
                    single, over: e.dataset.over || '',
                    ws: getComputedStyle(s).whiteSpace};
                }""")
                self.assertTrue(info['inside'], f'{style} long unit outside box')
                self.assertTrue(info['below'], f'{style} long unit not under number')
                self.assertTrue(info['single'], f'{style} a unit word is split')
                self.assertGreaterEqual(info['fs'], 24, f'{style} long unit too small')
                self.assertNotEqual(info['ws'], 'nowrap', f'{style} long unit cannot wrap')
                self.assertEqual(info['over'], '', f'{style} long number over')
                show_id(pg, 'num-short')
                info = pg.evaluate("""() => {
                  const e = document.querySelector('.slide.on .one .big');
                  const s = e.querySelector('span');
                  const er = e.getBoundingClientRect(), sr = s.getBoundingClientRect();
                  const r = document.createRange();
                  r.selectNodeContents(s);
                  const boxes = [...r.getClientRects()].filter(x => x.width > .5);
                  return {inside: sr.left >= er.left - 2 && sr.right <= er.right + 2,
                    lines: Math.max(...boxes.map(x => x.top)) -
                      Math.min(...boxes.map(x => x.top)) < 4};
                }""")
                self.assertTrue(info['inside'], f'{style} short unit outside box')
                self.assertTrue(info['lines'], f'{style} short unit broken over lines')


class CardWordsTests(unittest.TestCase):
    def test_vote_names_shrink_only_as_far_as_needed_and_points_stay_apart(self):
        names = ['The north pier commuter gate', 'The south pier market crossing',
                 'The school slip morning boat', 'The harbour office charter desk']
        deck = {'title': 'Cards', 'sections': [{'title': 'One', 'slides': [
            {'id': 'v', 'type': 'vote', 'title': 'Which gate?', 'options': names,
             'example': [4, 3, 2, 1], 'verdict': 'The north pier.'},
            {'id': 'p', 'type': 'points', 'title': 'Six reasons', 'items': [
                {'head': f'{name} was hard to replace', 'text': 'A short text about it.'}
                for name in names + names[:2]]}]}]}
        for style in STYLES:
            with self.subTest(style=style), built_forced(deck, style=style) as html, \
                    helpers.opened(html) as open_deck:
                page = open_deck.page
                show_id(page, 'v')
                size = page.evaluate("Math.min(...[...document.querySelectorAll('#v .vo h3')]"
                                     ".map(n => parseFloat(getComputedStyle(n).fontSize)))")
                self.assertGreaterEqual(size, 36, 'vote names became far smaller than needed')
                show_id(page, 'p')
                hits = page.evaluate("""() => {
                  const ink = n => { const r = document.createRange(); r.selectNodeContents(n);
                    return r.getBoundingClientRect(); };
                  return [...document.querySelectorAll('#p .pts li')].filter(li => {
                    const a = ink(li.querySelector('h3')), b = ink(li.querySelector('p'));
                    return a.right > b.left + 1 && b.right > a.left + 1
                      && a.bottom > b.top + 8 && b.bottom > a.top + 8;
                  }).length;
                }""")
                self.assertEqual(hits, 0, 'heading and text of a point overlap')

    def test_long_words_fit_points_steps_vote_and_quiz(self):
        long_head = 'NeighbourhoodNeighbourhood'
        long_text = 'Verantwortungsbereichsübergabeverantwortung'
        items = [{'icon': 'clock', 'head': long_head, 'text': long_text}
                 for _ in range(6)]
        steps = [{'head': long_head, 'text': long_text} for _ in range(6)]
        deck = {'title': 'Long words', 'style': 'bureau', 'lang': 'de',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'points', 'type': 'points', 'title': 'Six points',
                     'items': items},
                    {'id': 'steps', 'type': 'steps', 'title': 'Six steps',
                     'items': steps},
                    {'id': 'vote', 'type': 'vote', 'title': 'Four options',
                     'options': [{'head': long_head + ' A'},
                                 {'head': long_head + ' B'},
                                 {'head': long_head + ' C'},
                                 {'head': long_head + ' D'}],
                     'example': [1, 1, 1, 1], 'verdict': 'A verdict line.'},
                    {'id': 'quiz', 'type': 'quiz',
                     'question': 'Which long word is the longest?',
                     'options': [long_head + ' A', long_head + ' B',
                                 long_head + ' C', long_head + ' D'],
                     'answer': 0, 'seconds': 15, 'why': 'Because it is. ' + long_text}
                ]}]}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                for sid in ('points', 'steps'):
                    show_id(pg, sid)
                    cards = pg.evaluate("""() => [...document.querySelectorAll(
                      '.slide.on .pts > li, .slide.on .stp > li')].map(li => {
                        const lr = li.getBoundingClientRect();
                        return {sw: li.scrollWidth, cw: li.clientWidth,
                          sh: li.scrollHeight, ch: li.clientHeight,
                          bad: [...li.querySelectorAll('h3,p')].filter(t => {
                            const tr = t.getBoundingClientRect();
                            return tr.left < lr.left - 2 || tr.right > lr.right + 2 ||
                              tr.bottom > lr.bottom + 3; }).length};
                      })""")
                    self.assertEqual(len(cards), 6, f'{style} {sid}')
                    for card in cards:
                        self.assertEqual(card['bad'], 0, f'{style} {sid} text out of card')
                        self.assertLessEqual(card['sw'], card['cw'] + 1, f'{style} {sid} wide')
                        self.assertLessEqual(card['sh'], card['ch'] + 2, f'{style} {sid} tall')
                show_id(pg, 'vote')
                vote = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .vo')]
                  .map(card => { const cr = card.getBoundingClientRect();
                    const h = card.querySelector('h3'); const hr = h.getBoundingClientRect();
                    return {sw: card.scrollWidth, cw: card.clientWidth,
                      hsw: h.scrollWidth, hcw: h.clientWidth,
                      inside: hr.left >= cr.left - 2 && hr.right <= cr.right + 2 &&
                        hr.bottom <= cr.bottom + 2}; })""")
                self.assertEqual(len(vote), 4, style)
                for card in vote:
                    self.assertTrue(card['inside'], f'{style} vote word outside card')
                    self.assertLessEqual(card['hsw'], card['hcw'] + 1, f'{style} vote word wide')
                show_id(pg, 'quiz')
                quiz = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .opts li')]
                  .map(card => { const cr = card.getBoundingClientRect();
                    const t = card.querySelector('.t'); const tr = t.getBoundingClientRect();
                    return {sw: card.scrollWidth, cw: card.clientWidth,
                      tsw: t.scrollWidth, tcw: t.clientWidth,
                      inside: tr.left >= cr.left - 2 && tr.right <= cr.right + 2 &&
                        tr.bottom <= cr.bottom + 2}; })""")
                self.assertEqual(len(quiz), 4, style)
                for card in quiz:
                    self.assertTrue(card['inside'], f'{style} quiz word outside card')
                    self.assertLessEqual(card['tsw'], card['tcw'] + 1, f'{style} quiz word wide')


class BreakAndSmallTests(unittest.TestCase):
    def test_break_says_persists_and_no_title_fills_slide(self):
        deck = {'title': 'Break', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'rest', 'type': 'break', 'minutes': 5, 'text': 'Stretch.'},
                    {'id': 'after', 'type': 'statement', 'text': 'Back.'}]}]}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                show_id(pg, 'rest')
                says = pg.evaluate("KIT.parts[KIT.state().i].says()")
                self.assertEqual(says, 'showStartBreak', style)
                box = pg.evaluate("""() => {
                  const b = document.querySelector('.slide.on .b.brk');
                  const r = b.getBoundingClientRect();
                  return {w: r.width, h: r.height, top: r.top};
                }""")
                self.assertGreater(box['w'], 1920 * .8, f'{style} untitled break narrow')
                self.assertLessEqual(box['top'], 190, f'{style} untitled break top')
        with helpers.built(deck, style='bureau') as html, helpers.opened(html) as opened:
            pg = opened.page
            show_id(pg, 'rest')
            opened.press('Space')
            pg.wait_for_timeout(300)
            self.assertEqual(pg.evaluate("KIT.parts[KIT.state().i].says()"), '')
            self.assertEqual(pg.locator('#rest .go').text_content(), 'Pause')
            clock = lambda: pg.locator('#rest .clock').text_content()
            started = clock()
            show_id(pg, 'after')
            pg.wait_for_timeout(700)
            back = pg.evaluate("KIT.els.findIndex(e => e.id === 'rest')")
            pg.evaluate('(i) => KIT.show(i)', back)
            pg.wait_for_timeout(100)
            self.assertTrue(pg.evaluate("KIT.state().rev"), 'returning lost running state')
            self.assertNotEqual(clock(), started, 'returning lost the time')
            self.assertEqual(pg.locator('#rest .go').text_content(), 'Pause')
            opened.press('r')
            pg.wait_for_timeout(120)
            self.assertEqual(clock(), '5:00', 'replay did not reset the break')
            self.assertEqual(pg.locator('#rest .go').text_content(), 'Start')

    def test_small_content_is_large_and_content_sized(self):
        deck = {'title': 'Small', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'tiny-table', 'type': 'table', 'title': 'One cell',
                     'columns': ['A'], 'rows': [['1']]},
                    {'id': 'tiny-code', 'type': 'code', 'title': 'One line',
                     'language': 'python', 'code': 'print("hello")'},
                    {'id': 'one-cal', 'type': 'callouts', 'title': 'One point',
                     'image': 'images/tall.png', 'image_alt': 'A picture',
                     'items': [{'x': 40, 'y': 50, 'text': 'Only one point here.'}]},
                    {'id': 'bare', 'type': 'custom', 'title': 'Bare',
                     'html': 'End.'}]}]}
        files = {'images/wide.png': (TYPES / 'images' / 'wide.png').read_bytes(),
                 'images/tall.png': (TYPES / 'images' / 'tall.png').read_bytes()}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, files=files, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                show_id(pg, 'tiny-table')
                t = pg.evaluate("""() => {
                  const w = document.querySelector('.slide.on .tbl');
                  const td = w.querySelector('tbody td');
                  const slide = w.closest('.slide');
                  return {small: w.classList.contains('small'),
                    fs: parseFloat(getComputedStyle(td).fontSize),
                    w: w.getBoundingClientRect().width,
                    sw: slide.getBoundingClientRect().width};
                }""")
                self.assertTrue(t['small'], style)
                self.assertGreaterEqual(t['fs'], 64, f'{style} tiny table too small')
                self.assertLess(t['w'], t['sw'] * .8, f'{style} tiny table fills slide')
                show_id(pg, 'tiny-code')
                c = pg.evaluate("""() => {
                  const w = document.querySelector('.slide.on .codewrap');
                  const pre = w.querySelector('.code');
                  const slide = w.closest('.slide');
                  return {small: w.classList.contains('small'),
                    fs: parseFloat(getComputedStyle(pre).fontSize),
                    w: w.getBoundingClientRect().width,
                    sw: slide.getBoundingClientRect().width};
                }""")
                self.assertTrue(c['small'], style)
                self.assertGreaterEqual(c['fs'], 52, f'{style} tiny code too small')
                self.assertLess(c['w'], c['sw'] * .8, f'{style} tiny code fills slide')
                show_id(pg, 'one-cal')
                cal = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const cal = s.querySelector('.cal');
                  const fig = s.querySelector('.cal-fig').getBoundingClientRect();
                  const cell = s.querySelector('.cal-cell').getBoundingClientRect();
                  const txt = s.querySelector('.ctext');
                  const img = s.querySelector('.shotimg').getBoundingClientRect();
                  return {few: cal.classList.contains('few'),
                    fs: parseFloat(getComputedStyle(txt).fontSize),
                    ratio: img.width / img.height,
                    nat: s.querySelector('.shotimg').naturalWidth /
                      s.querySelector('.shotimg').naturalHeight,
                    cardNarrow: fig.width <= cell.width * .95};
                }""")
                self.assertTrue(cal['few'], style)
                self.assertGreaterEqual(cal['fs'], 36, f'{style} single callout text small')
                self.assertAlmostEqual(cal['ratio'] / cal['nat'], 1, delta=.02, msg=style)
                self.assertTrue(cal['cardNarrow'], f'{style} callout card fills its cell')
                show_id(pg, 'bare')
                u = pg.evaluate("""() => {
                  const e = document.querySelector('.slide.on .cus');
                  const slide = e.closest('.slide');
                  return {bare: e.classList.contains('bare'),
                    fs: parseFloat(getComputedStyle(e).fontSize),
                    w: e.getBoundingClientRect().width,
                    sw: slide.getBoundingClientRect().width,
                    text: e.textContent.trim()};
                }""")
                self.assertTrue(u['bare'], style)
                self.assertGreaterEqual(u['fs'], 70, f'{style} bare custom tiny')
                self.assertLess(u['w'], u['sw'] * .5, f'{style} bare custom fills slide')
                self.assertEqual(u['text'], 'End.')


class ArabicArtAndFactsTests(unittest.TestCase):
    def test_arabic_direction_digits_and_diacritics_fit(self):
        long_word = 'الاستقلاليةالخدماتية'
        deck = {'title': 'عرض', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
                'locale': 'ar-EG', 'sections': [{'title': 'واحد', 'slides': [
                    {'id': 'quote', 'type': 'quote',
                     'text': 'PDF تقرير كامل عن الحفل', 'who': 'كاتب'},
                    {'id': 'cal', 'type': 'callouts', 'title': 'نقاط',
                     'image': 'images/wide.png', 'image_alt': 'صورة',
                     'items': [{'x': 30, 'y': 40, 'text': 'HTML نقطة أولى'}]},
                    {'id': 'rest', 'type': 'break', 'title': 'راحة', 'minutes': 5,
                     'text': 'PDF نص الراحة'},
                    {'id': 'steps', 'type': 'steps', 'title': 'خطوات',
                     'items': [{'head': long_word, 'text': long_word},
                               {'head': long_word, 'text': long_word}]},
                    {'id': 'compare', 'type': 'compare', 'title': 'مقارنة', 'hi': 'a',
                     'a': {'head': 'أ', 'value': '1', 'unit': 'دقيقة', 'text': 'نص'},
                     'b': {'head': 'ب', 'value': '2', 'unit': 'دقيقة', 'text': 'نص'}}]}]}
        files = {'images/wide.png': (TYPES / 'images' / 'wide.png').read_bytes()}
        for style in STYLES:
            with self.subTest(style=style), built_forced(
                    deck, files=files, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                show_id(pg, 'quote')
                q = pg.evaluate("""() => { const e = document.querySelector('.slide.on .qtext');
                  return {dir: getComputedStyle(e).direction,
                    wrap: getComputedStyle(e).textWrap}; }""")
                self.assertEqual(q['dir'], 'rtl', f'{style} quote direction')
                self.assertIn('balance', q['wrap'], f'{style} quote balance')
                show_id(pg, 'cal')
                c = pg.evaluate("""() => { const s = document.querySelector('.slide.on');
                  const t = s.querySelector('.ctext');
                  const pin = s.querySelector('.pin').textContent;
                  const cn = s.querySelector('.cn').textContent;
                  return {dir: getComputedStyle(t).direction, pin, cn}; }""")
                self.assertEqual(c['dir'], 'rtl', f'{style} callout direction')
                self.assertEqual(c['pin'], '١', style)
                self.assertEqual(c['cn'], '١', style)
                show_id(pg, 'rest')
                b = pg.evaluate("""() => { const s = document.querySelector('.slide.on');
                  const t = s.querySelector('.btext');
                  const at = s.querySelector('.at').textContent;
                  const clock = s.querySelector('.clock').textContent;
                  return {dir: getComputedStyle(t).direction, at, clock}; }""")
                self.assertEqual(b['dir'], 'rtl', f'{style} break direction')
                self.assertTrue(all(ch in '٠١٢٣٤٥٦٧٨٩' for ch in b['clock'].replace(':', '')),
                                f'{style} clock digits {b["clock"]}')
                self.assertTrue(any(ch in '٠١٢٣٤٥٦٧٨٩' for ch in b['at']),
                                f'{style} time digits {b["at"]}')
                show_id(pg, 'steps')
                st = pg.evaluate("""() => { const s = document.querySelector('.slide.on');
                  const n = s.querySelector('.stp .n').textContent;
                  const h2 = s.querySelector('.h h2');
                  const cards = [...s.querySelectorAll('.stp > li')].map(li => ({
                    sw: li.scrollWidth, cw: li.clientWidth,
                    bad: [...li.querySelectorAll('h3,p')].filter(t => {
                      const tr = t.getBoundingClientRect(), lr = li.getBoundingClientRect();
                      return tr.left < lr.left - 2 || tr.right > lr.right + 2; }).length}));
                  return {n, cards, wrap: getComputedStyle(h2).textWrap}; }""")
                self.assertIn('balance', st['wrap'], f'{style} Arabic title balance')
                self.assertTrue(st['n'] in ('١', '1'), f'{style} step number {st["n"]}')
                for card in st['cards']:
                    self.assertEqual(card['bad'], 0, f'{style} Arabic long word out')
                    self.assertLessEqual(card['sw'], card['cw'] + 1, f'{style} long word wide')
                show_id(pg, 'compare')
                hi = pg.evaluate("[...document.querySelectorAll('.slide.on .side')]"
                                 ".map(e => e.className)")
                self.assertIn('hi', hi[0], f'{style} hi a')
                self.assertNotIn('hi', hi[1], f'{style} hi a')

    def test_style_drawings_hide_and_only_own_art_mirrors(self):
        deck = {'title': 'Art', 'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
                'locale': 'ar-EG', 'sections': [
                    {'title': 'One', 'slides': [
                        {'id': 'cover', 'type': 'cover', 'title': 'غلاف', 'art': 'deckart'},
                        {'id': 'vote', 'type': 'vote', 'title': 'تصويت',
                         'options': [{'head': 'أ', 'art': 'deckart'}, {'head': 'ب'}],
                         'example': [1, 1], 'verdict': 'نتيجة'}]},
                    {'title': 'Two', 'slides': [
                        {'id': 'thanks', 'type': 'thanks', 'title': 'شكرًا'}]}]}
        custom = ("KIT_ART.deckart = (w, h) => '<svg class=\"deck-art\" width=\"200\" height=\"200\" "
                  "viewBox=\"0 0 200 200\"><rect width=\"200\" height=\"200\" fill=\"#336699\"/>"
                  "</svg>';")
        files = {'custom.js': custom}
        for style in STYLES:
            with self.subTest(style=style), helpers.built(
                    deck, files=files, style=style) as html, helpers.opened(html) as opened:
                pg = opened.page
                self.assertEqual(opened.errors, [], style)
                show_id(pg, 'cover')
                cover = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const c = s.querySelector('.art.art-custom svg');
                  return {own: c.classList.contains('art-own'),
                    tf: getComputedStyle(c).transform};
                }""")
                self.assertFalse(cover['own'], f'{style} deck art marked own')
                self.assertTrue(cover['tf'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)'),
                                f'{style} deck art mirrored: {cover["tf"]}')
                show_id(pg, 'vote')
                vote = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const sv = s.querySelector('.va svg');
                  return sv ? {own: sv.classList.contains('art-own'),
                    tf: getComputedStyle(sv).transform} : null;
                }""")
                if vote:
                    self.assertFalse(vote['own'], f'{style} vote deck art own')
                    self.assertTrue(vote['tf'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)'),
                                    f'{style} vote deck art mirrored')
                show_id(pg, 'thanks')
                th = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const svg = s.querySelector('.art > svg');
                  return svg ? {own: svg.classList.contains('art-own'),
                    hidden: svg.getAttribute('aria-hidden'),
                    tf: getComputedStyle(svg).transform} : null;
                }""")
                if style == 'stage':
                    self.assertIsNone(th, 'stage has no cover art')
                else:
                    self.assertIsNotNone(th, f'{style} no own thanks art')
                    self.assertTrue(th['own'], f'{style} style art not art-own')
                    self.assertEqual(th['hidden'], 'true', f'{style} style art not hidden')
                    if style == 'editorial':
                        self.assertTrue(th['tf'].startswith('matrix(-1'),
                                        f'editorial own art should mirror: {th["tf"]}')
                sec_idx = pg.evaluate("KIT.els.findIndex(e => e.classList.contains('t-section'))")
                if sec_idx >= 0:
                    pg.evaluate('(i) => KIT.show(i, {full: true})', sec_idx)
                    pg.wait_for_timeout(60)
                    sec = pg.evaluate("""() => {
                      const svg = document.querySelector('.slide.on .art > svg');
                      return svg ? {own: svg.classList.contains('art-own'),
                        hidden: svg.getAttribute('aria-hidden')} : null;
                    }""")
                    if sec:
                        self.assertTrue(sec['own'], f'{style} section art not own')
                        self.assertEqual(sec['hidden'], 'true', f'{style} section art not hidden')

    def test_facts_fill_in_image_alt_custom_and_code(self):
        facts = {'w': {'value': 42, 'show': '42', 'source': 'Test source', 'status': 'checked'}}
        deck = {'title': 'Facts', 'style': 'bureau', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'pic', 'type': 'picture', 'title': 'Picture',
                     'image': 'images/wide.png', 'image_alt': 'Alt {{w}}',
                     'image_fit': 'cover', 'say': 'A picture.'},
                    {'id': 'custom', 'type': 'custom', 'title': 'Custom',
                     'html': '<p>Count {{w}}</p>'},
                    {'id': 'code', 'type': 'code', 'title': 'Code', 'language': 'python',
                     'code': 'print("{{w}}")'}]}]}
        files = {'images/wide.png': (TYPES / 'images' / 'wide.png').read_bytes()}
        with helpers.built(deck, facts=facts, files=files) as html, helpers.opened(html) as opened:
            pg = opened.page
            self.assertEqual(opened.errors, [])
            show_id(pg, 'pic')
            self.assertEqual(pg.get_attribute('#pic .pic img', 'alt'), 'Alt 42')
            show_id(pg, 'custom')
            self.assertIn('Count 42', pg.inner_text('#custom .cus'))
            self.assertNotIn('{{', pg.inner_text('#custom .cus'))
            show_id(pg, 'code')
            text = pg.inner_text('#code .code')
            self.assertIn('print("42")', text)
            self.assertNotIn('{{', text)


if __name__ == '__main__':
    unittest.main()
