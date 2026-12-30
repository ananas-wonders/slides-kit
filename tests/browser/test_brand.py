#!/usr/bin/env python3
"""Browser tests for the brand lane: logo, footer, dark grounds, RTL and no brand."""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

from kit import brand, page  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

DECK = ROOT / 'tests' / 'decks' / 'brand'
STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
WIDE = 'images/logo-wide.svg'
WIDE_LIGHT = 'images/logo-wide-light.svg'
SQUARE = 'images/logo-square.svg'
SQUARE_LIGHT = 'images/logo-square-light.svg'

SLIDE_JS = r"""
() => {
  const st = document.getElementById('stage');
  const k = st.getBoundingClientRect().width / 1920;
  const slide = document.querySelector('.slide.on');
  const rect = el => { const r = el.getBoundingClientRect();
    return {l: r.left / k, t: r.top / k, r: r.right / k, b: r.bottom / k,
            w: r.width / k, h: r.height / k}; };
  const shown = el => { for (let n = el; n && n !== st; n = n.parentElement) {
    const c = getComputedStyle(n);
    if (c.display === 'none' || c.visibility === 'hidden' || +c.opacity < .1) return false;
  } return true; };
  const box = el => el && shown(el) && el.getBoundingClientRect().width > 0
    ? rect(el) : null;
  const boxes = sel => [...slide.querySelectorAll(sel)].filter(shown)
    .map(rect).filter(r => r.w > 0 && r.h > 0);
  const shape = el => {
    const img = el && el.querySelector('img');
    if (!img) return null;
    return Object.assign(rect(img), {
      alt: img.getAttribute('alt'),
      src: img.getAttribute('src'),
      fit: getComputedStyle(img).objectFit,
      filter: getComputedStyle(img).filter,
      nat: [img.naturalWidth, img.naturalHeight],
      plate: el.classList.contains('brand-plate'),
      plateBg: getComputedStyle(el).backgroundColor,
      mini: el.classList.contains('brand-logo-mini'),
      hero: el.classList.contains('brand-logo-hero'),
    });
  };
  const logo = slide.querySelector('.brand-logo');
  const corner = slide.querySelector('.brand-corner');
  const foot = slide.querySelector('.brand-foot');
  const title = slide.querySelector('h1, .h h2, .t-section h2');
  const out = {
    id: slide.id,
    type: (KIT.L[KIT.state().i] || {}).type,
    logo: box(logo), logoImg: shape(logo),
    corner: box(corner), foot: foot && shown(foot) ? Object.assign(box(foot), {
      text: foot.textContent, scrollW: foot.scrollWidth, clientW: foot.clientWidth,
      line: parseFloat(getComputedStyle(foot).fontSize),
      dir: getComputedStyle(foot).direction,
    }) : null,
    title: box(title),
    src: (() => { const e = slide.querySelector('.src');
      return e && e.textContent.trim() ? box(e) : null; })(),
    tl: box(slide.querySelector('#tl')),
    art: [...slide.querySelectorAll('.art svg > *, .pic > div')].filter(shown)
      .map(rect).filter(r => r.w > 0 && r.h > 0),
    others: {},
  };
  const selectors = ['.top', '.sub', '.names', '.verdict', '.say', '.big',
    '.fig~.say', '.pic~.say', '.stp h3', '.stp p', '.stp .n', '.pts h3', '.pts p',
    '.pts .ic', '.opts li', '.ans', '.sl', '.who'];
  for (const sel of selectors) {
    const found = boxes(sel);
    if (found.length) out.others[sel] = found;
  }
  return out;
}
"""

DARK_JS = r"""
() => {
  const slide = document.querySelector('.slide.on');
  const st = document.getElementById('stage');
  const k = st.getBoundingClientRect().width / 1920;
  const l = slide.querySelector('.brand-logo');
  const img = l && l.querySelector('img');
  return {
    plate: !!l && l.classList.contains('brand-plate'),
    plateBg: l ? getComputedStyle(l).backgroundColor : '',
    src: img ? img.getAttribute('src') : '',
    logo: KIT.D.brand.logo, logoDark: KIT.D.brand.logo_dark || '',
  };
}
"""


def build_brand(folder, style, out, overrides=None):
    folder = Path(folder)
    deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
    resolved = brand.resolve(deck, folder)
    if overrides:
        inline = dict(resolved.get('brand') or {})
        inline.update(overrides)
        deck2 = dict(deck)
        deck2['brand'] = inline
        resolved = brand.resolve(deck2, folder)
    b = resolved.get('brand') or {}
    variables = brand.colours(b.get('accent'), b.get('accent_text'))
    original = getattr(page, 'brand_css', None)
    if original is not None:
        def patched(accent=None, accent_text=None):
            if not variables:
                return ''
            return '#stage{' + ''.join(f'{k}:{v};' for k, v in variables.items()) + '}'
        page.brand_css = patched
    out = Path(out)
    notes = out.parent / 'notes.md'
    if notes.exists():
        notes.unlink()
    try:
        return Path(page.build(folder, style, out, deck=resolved))
    finally:
        if original is not None:
            page.brand_css = original


def overlaps(a, b, tol=0.5):
    return (min(a['r'], b['r']) - max(a['l'], b['l']) > tol
            and min(a['b'], b['b']) - max(a['t'], b['t']) > tol)


def collisions(info, limit=0.5):
    bad = []
    logo = info['logo']
    corner = info['corner']
    foot = info['foot']
    if logo:
        for name in ('title', 'src', 'tl'):
            if info[name] and overlaps(logo, info[name], 1):
                bad.append(f'logo overlaps {name}')
        for art in info['art']:
            if overlaps(logo, art, 1):
                bad.append('logo overlaps art')
                break
        for name, boxes in info['others'].items():
            if any(overlaps(logo, box, 1) for box in boxes):
                bad.append(f'logo overlaps {name}')
    if corner:
        for name in ('title', 'src', 'tl'):
            if info[name] and overlaps(corner, info[name], 1):
                bad.append(f'corner overlaps {name}')
        for art in info['art']:
            if overlaps(corner, art, 1):
                bad.append('corner overlaps art')
                break
        for name, boxes in info['others'].items():
            if any(overlaps(corner, box, 1) for box in boxes):
                bad.append(f'corner overlaps {name}')
        if (corner['l'] < -1 or corner['r'] > 1921 or corner['t'] < -1
                or corner['b'] > 1081):
            bad.append('corner off slide')
    if foot and info['src'] and overlaps(foot, info['src']):
        bad.append('footer overlaps source')
    if foot and info['tl'] and overlaps(foot, info['tl']):
        bad.append('footer overlaps timeline')
    return sorted(set(bad))


def color_is_light(css_color):
    nums = []
    part = ''
    for ch in css_color:
        if ch.isdigit() or ch == '.':
            part += ch
        elif part:
            nums.append(float(part))
            part = ''
    if part:
        nums.append(float(part))
    return len(nums) >= 3 and min(nums[:3]) > 230


class BrandBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='brand-test-'))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def open_deck(self, html):
        page_obj = self.browser.new_page(viewport={'width': 1920, 'height': 1080},
                                       reduced_motion='reduce')
        errors = []
        page_obj.on('pageerror', lambda e: errors.append(str(e)))
        page_obj.on('console', lambda m: errors.append(m.text)
                    if m.type == 'error' else None)
        page_obj.goto(Path(html).resolve().as_uri())
        page_obj.wait_for_function('document.documentElement.dataset.ready',
                                   timeout=15000)
        page_obj.wait_for_timeout(80)
        return page_obj, errors

    def slides(self, page_obj):
        count = page_obj.evaluate('KIT.L.length')
        out = []
        for i in range(count):
            page_obj.evaluate('(i) => KIT.show(i, {full: true})', i)
            page_obj.wait_for_timeout(70)
            out.append(page_obj.evaluate(SLIDE_JS))
        return out

    def test_01_no_brand_markup_unchanged(self):
        folder = self.tmp / 'plain'
        folder.mkdir()
        deck = {'title': 'Plain', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A note.'},
            {'id': 'num', 'type': 'number', 'title': 'N', 'number': '7',
             'notes': 'A note.'},
        ]}]}
        (folder / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
        html = page.build(folder, 'bureau', self.tmp / 'plain.html')
        page_obj, errors = self.open_deck(html)
        try:
            found = page_obj.evaluate(
                "document.querySelectorAll('.brand-logo,.brand-foot,.brand-corner').length")
            self.assertEqual(found, 0)
            brand_var = page_obj.evaluate(
                "getComputedStyle(document.getElementById('stage')).getPropertyValue('--brand')")
            self.assertEqual(brand_var.strip(), '')
            self.assertEqual(errors, [])
        finally:
            page_obj.close()

    def test_02_logo_footer_rules_all_styles(self):
        for style in STYLES:
            out = self.tmp / f'brand-{style}.html'
            build_brand(DECK, style, out)
            page_obj, errors = self.open_deck(out)
            try:
                slides = self.slides(page_obj)
                self.assertEqual(errors, [], style)
                for info in slides:
                    sid, kind = info['id'], info['type']
                    bad = collisions(info)
                    self.assertEqual(bad, [], f'{style}/{sid}: {bad}')
                    if kind in ('cover', 'thanks'):
                        self.assertIsNotNone(info['logo'], f'{style}/{sid}: no hero logo')
                        self.assertTrue(info['logoImg']['hero'])
                        self.assertIsNone(info['corner'], f'{style}/{sid}: corner on edge')
                        self.assertIsNone(info['foot'], f'{style}/{sid}: footer on edge')
                        shape = info['logoImg']
                        self.assertEqual(shape['alt'], 'Halcyon Works')
                        self.assertEqual(shape['fit'], 'contain')
                        self.assertEqual(shape['filter'], 'none')
                        self.assertGreaterEqual(shape['h'], 48, f'{style}/{sid}: hero small')
                        natural = shape['nat'][0] / shape['nat'][1]
                        rendered = shape['w'] / shape['h']
                        self.assertAlmostEqual(rendered / natural, 1, delta=.08,
                                               msg=f'{style}/{sid}: shape changed')
                    elif kind == 'section':
                        self.assertIsNone(info['foot'], f'{style}/{sid}: footer on section')
                        self.assertIsNotNone(info['logo'], f'{style}/{sid}: no mini logo')
                        self.assertTrue(info['logoImg']['mini'])
                        self.assertLessEqual(info['logo']['h'], 40)
                    else:
                        self.assertIsNotNone(info['foot'], f'{style}/{sid}: no footer')
                        self.assertEqual(info['foot']['text'], 'Halcyon Works · 2026')
                        self.assertEqual(info['foot']['dir'], 'ltr')
                        self.assertLessEqual(
                            info['foot']['scrollW'], info['foot']['clientW'] + 1,
                            f'{style}/{sid}: footer clipped')
                        self.assertLessEqual(info['foot']['h'], info['foot']['line'] * 1.6,
                                             f'{style}/{sid}: footer wraps')
                        self.assertIsNotNone(info['logo'], f'{style}/{sid}: no mini logo')
                        self.assertTrue(info['logoImg']['mini'])
                        self.assertLessEqual(info['logo']['h'], 40)
            finally:
                page_obj.close()

    def test_03_logo_configuration_square_plate_and_dark_swap(self):
        dark_slides = {
            'bureau': 'slide-8', 'control-room': 'cover', 'editorial': 'statement',
            'night-line': 'cover', 'stage': 'statement', 'workshop': 'slide-8',
        }
        light_slides = {
            'bureau': 'cover', 'control-room': 'number', 'editorial': 'cover',
            'night-line': None, 'stage': 'points', 'workshop': 'cover',
        }
        for style in STYLES:
            # no logo_everywhere: edge only
            out = self.tmp / f'edge-{style}.html'
            build_brand(DECK, style, out, {'logo_everywhere': False})
            page_obj, errors = self.open_deck(out)
            try:
                for info in self.slides(page_obj):
                    if info['type'] in ('cover', 'thanks'):
                        self.assertIsNotNone(info['logo'])
                    else:
                        self.assertIsNone(info['logo'],
                                          f'{style}/{info["id"]}: mini logo without flag')
                        if info['type'] != 'section':
                            self.assertIsNotNone(info['foot'])
                    self.assertEqual(collisions(info), [], f'{style}/{info["id"]}')
            finally:
                page_obj.close()

            # square logo, no logo_dark: dark grounds get a quiet light plate
            out = self.tmp / f'plate-{style}.html'
            build_brand(DECK, style, out,
                        {'logo': SQUARE, 'logo_dark': None, 'logo_everywhere': True})
            page_obj, errors = self.open_deck(out)
            try:
                count = page_obj.evaluate('KIT.L.length')
                seen_plate = False
                for i in range(count):
                    page_obj.evaluate('(i) => KIT.show(i, {full: true})', i)
                    page_obj.wait_for_timeout(50)
                    sid = page_obj.evaluate('KIT.els[KIT.state().i].id')
                    if sid == dark_slides[style]:
                        state = page_obj.evaluate(DARK_JS)
                        if state['src']:
                            self.assertTrue(state['plate'],
                                            f'{style}/{sid}: dark ground has no plate')
                            if state['plate']:
                                self.assertTrue(color_is_light(state['plateBg']),
                                                f'{style}/{sid}: plate not light')
                                seen_plate = True
                    if sid == light_slides[style]:
                        state = page_obj.evaluate(DARK_JS)
                        self.assertFalse(state['plate'], f'{style}/{sid}: plate on light')
                if style != 'night-line':
                    self.assertTrue(seen_plate, f'{style}: no dark slide got a plate')
                first = page_obj.evaluate(
                    "(()=>{KIT.show(0,{full:true});"
                    "const i=document.querySelector('.brand-img');"
                    "const r=i.getBoundingClientRect();return [r.width/r.height,"
                    "i.naturalWidth/i.naturalHeight,getComputedStyle(i).objectFit]})()")
                self.assertAlmostEqual(first[0] / first[1], 1, delta=.08,
                                       msg=f'{style}: square logo distorted')
                self.assertEqual(first[2], 'contain')
            finally:
                page_obj.close()

            # with logo_dark: dark grounds swap file, no plate
            out = self.tmp / f'swap-{style}.html'
            build_brand(DECK, style, out,
                        {'logo': SQUARE, 'logo_dark': SQUARE_LIGHT})
            page_obj, errors = self.open_deck(out)
            try:
                count = page_obj.evaluate('KIT.L.length')
                swapped = False
                for i in range(count):
                    page_obj.evaluate('(i) => KIT.show(i, {full: true})', i)
                    page_obj.wait_for_timeout(50)
                    sid = page_obj.evaluate('KIT.els[KIT.state().i].id')
                    state = page_obj.evaluate(DARK_JS)
                    if sid == dark_slides[style]:
                        if state['src']:
                            self.assertEqual(state['src'], state['logoDark'],
                                             f'{style}/{sid}: dark logo not used')
                            self.assertFalse(state['plate'], f'{style}/{sid}: plate on dark')
                            swapped = True
                    if sid == light_slides[style]:
                        self.assertEqual(state['src'], state['logo'],
                                         f'{style}/{sid}: wrong logo on light')
                self.assertTrue(swapped, f'{style}: no dark logo check')
            finally:
                page_obj.close()

    def test_05_shared_brand_file_outside_deck_builds(self):
        root = self.tmp / 'shared-case'
        talk, shared = root / 'talk', root / 'shared'
        (shared / 'images').mkdir(parents=True)
        talk.mkdir(parents=True)
        for name in ('facts.json', 'custom.js'):
            shutil.copy2(DECK / name, talk / name)
        shutil.copytree(DECK / 'images', talk / 'images')
        shutil.copy2(DECK / 'images' / 'logo-wide.svg',
                     shared / 'images' / 'logo-wide.svg')
        brand_file = shared / 'brand.json'
        brand_file.write_text(json.dumps({
            'accent': '#0A6E5C', 'logo': 'images/logo-wide.svg',
            'logo_alt': 'Halcyon Works', 'footer': 'Halcyon Works · 2026',
        }), encoding='utf-8')
        deck = json.loads((DECK / 'deck.json').read_text(encoding='utf-8'))
        deck['brand'] = '../shared/brand.json'
        (talk / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                        encoding='utf-8')
        out = root / 'shared.html'
        page.build(talk, 'bureau', out)
        page_obj, errors = self.open_deck(out)
        try:
            page_obj.evaluate("KIT.show(KIT.els.findIndex(e=>e.id==='cover'),"
                              "{full:true})")
            page_obj.wait_for_timeout(80)
            info = page_obj.evaluate(SLIDE_JS)
            self.assertEqual(errors, [])
            self.assertTrue(info['logoImg']['src'].startswith('data:image/svg+xml'))
            self.assertEqual(info['logoImg']['alt'], 'Halcyon Works')
        finally:
            page_obj.close()

    def test_06_hero_logo_size_and_clear_space_variants(self):
        six = ['Nora Vale', 'Idris Bell', 'Amara Okafor', 'Lukasz Zielinski',
               'Ayse Celik', 'Alexandra Montgomery']
        rtl = {'lang': 'ar', 'dir': 'rtl', 'names': six,
               'subtitle': 'نظرة قصيرة على العام في عرض واحد',
               'event': 'هالسيون للأعمال · ٢٠٢٦'}
        square = {'logo': '../images/logo-square.svg',
                  'logo_dark': '../images/logo-square-light.svg'}
        rtl_square = dict(square, footer='هالسيون للأعمال · ٢٠٢٦',
                          logo_alt='هالسيون للأعمال')
        cases = [
            ('wide-word-ltr', {'title': 'Halcyon', 'names': six}, None),
            ('wide-four-rtl', dict(rtl, title='عنوان طويل\nالسطر الثاني\n'
                                              'السطر الثالث\nالسطر الرابع'), None),
            ('square-word-rtl', dict(rtl, title='هالسيون'), rtl_square),
            ('square-four-ltr', {'title': 'One long\nsecond line\nthird line\n'
                                         'fourth line', 'names': six}, square),
        ]
        for case, changes, brand_changes in cases:
            folder = self.tmp / f'hero-{case}'
            if folder.exists():
                shutil.rmtree(folder)
            shutil.copytree(DECK, folder)
            deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
            deck.update(changes)
            (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                              encoding='utf-8')
            if brand_changes:
                bf = folder / 'shared' / 'brand.json'
                brand_info = json.loads(bf.read_text(encoding='utf-8'))
                brand_info.update(brand_changes)
                bf.write_text(json.dumps(brand_info, ensure_ascii=False), encoding='utf-8')
            for style in STYLES:
                out = self.tmp / f'hero-{case}-{style}.html'
                notes = self.tmp / 'notes.md'
                if notes.exists():
                    notes.unlink()
                page.build(folder, style, out, force=True)
                page_obj, errors = self.open_deck(out)
                try:
                    self.assertEqual(errors, [], f'{case}/{style}')
                    for sid in ('cover', 'thanks'):
                        page_obj.evaluate(
                            '(id)=>KIT.show(KIT.els.findIndex(e=>e.id===id),'
                            '{full:true})', sid)
                        page_obj.wait_for_timeout(60)
                        info = page_obj.evaluate(SLIDE_JS)
                        label = f'{case}/{style}/{sid}'
                        self.assertEqual(info['id'], sid)
                        self.assertIsNotNone(info['logo'], f'{label}: no hero')
                        shape = info['logoImg']
                        self.assertTrue(shape['hero'], label)
                        self.assertEqual(shape['alt'],
                                         'هالسيون للأعمال' if brand_changes and
                                         brand_changes.get('logo_alt') else 'Halcyon Works')
                        self.assertGreaterEqual(shape['h'], 90, label)
                        self.assertLessEqual(shape['h'], 122, label)
                        self.assertLessEqual(info['logo']['w'], 421, label)
                        nat = shape['nat'][0] / shape['nat'][1]
                        self.assertAlmostEqual(shape['w'] / shape['h'] / nat, 1,
                                               delta=.08, msg=f'{label}: shape')
                        logo = info['logo']
                        h = logo['h']
                        clear = {'l': logo['l'] - h, 't': logo['t'] - h,
                                 'r': logo['r'] + h, 'b': logo['b'] + h}
                        self.assertGreaterEqual(clear['l'], -1, f'{label}: left edge')
                        self.assertGreaterEqual(clear['t'], -1, f'{label}: top edge')
                        self.assertLessEqual(clear['r'], 1921, f'{label}: right edge')
                        self.assertLessEqual(clear['b'], 1081, f'{label}: bottom edge')
                        boxes = []
                        if info['title']:
                            boxes.append(('title', info['title']))
                        for art in info['art']:
                            boxes.append(('art', art))
                        for name, found in info['others'].items():
                            for box in found:
                                boxes.append((name, box))
                        for name, box in boxes:
                            self.assertFalse(overlaps(clear, box, 1),
                                             f'{label}: clear space hits {name}')
                finally:
                    page_obj.close()

    def test_04_rtl_no_collision_and_mirrors(self):
        rtl_folder = self.tmp / 'rtl-deck'
        shutil.copytree(DECK, rtl_folder)
        deck = json.loads((rtl_folder / 'deck.json').read_text(encoding='utf-8'))
        deck['title'] = 'مراجعة هالسيون السنوية'
        deck['subtitle'] = 'نظرة قصيرة على العام في عرض واحد'
        deck['event'] = 'هالسيون للأعمال · ٢٠٢٦'
        deck['names'] = ['نورا فالي', 'إدريس بيل']
        deck['lang'] = 'ar'
        deck['dir'] = 'rtl'
        deck['sections'][0]['title'] = 'العام'
        deck['sections'][0]['short'] = 'العام'
        deck['sections'][0]['speaker'] = 'نورا فالي'
        (rtl_folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                               encoding='utf-8')
        brand_file = rtl_folder / 'shared' / 'brand.json'
        info = json.loads(brand_file.read_text(encoding='utf-8'))
        info['footer'] = 'هالسيون للأعمال · ٢٠٢٦'
        brand_file.write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
        for style in STYLES:
            ltr = self.tmp / f'ltr-{style}.html'
            build_brand(DECK, style, ltr)
            rtl = self.tmp / f'rtl-{style}.html'
            build_brand(rtl_folder, style, rtl)
            page_obj, errors = self.open_deck(rtl)
            try:
                for slide in self.slides(page_obj):
                    self.assertEqual(collisions(slide), [],
                                     f'{style}/{slide["id"]}: RTL collision')
                    if slide['foot']:
                        self.assertLessEqual(
                            slide['foot']['scrollW'], slide['foot']['clientW'] + 1,
                            f'{style}/{slide["id"]}: RTL footer clipped')
                        self.assertEqual(slide['foot']['dir'], 'rtl')
                self.assertEqual(errors, [], style)
            finally:
                page_obj.close()
            # one side check: the footer corner on content slides moves to the mirror side
            p1, _ = self.open_deck(ltr)
            p2, _ = self.open_deck(rtl)
            try:
                for pg in (p1, p2):
                    pg.evaluate("KIT.show(KIT.els.findIndex(e=>e.id==='number'),{full:true})")
                    pg.wait_for_timeout(80)
                a = p1.evaluate(SLIDE_JS)['corner']
                b = p2.evaluate(SLIDE_JS)['corner']
                if a and b:
                    if style in ('bureau', 'editorial', 'night-line', 'stage'):
                        self.assertGreater(a['r'], 1600, style)
                        self.assertLess(b['l'], 320, style)
                    else:
                        self.assertLess(a['l'], 320, style)
                        self.assertGreater(b['r'], 1600, style)
            finally:
                p1.close()
                p2.close()


if __name__ == '__main__':
    unittest.main()
