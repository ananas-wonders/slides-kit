#!/usr/bin/env python3
"""Brand audit kept: colours over every style and slide, footer band, grounds, covers."""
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

PARALLEL = True  # tests/run.py runs each method in its own process

DECK = ROOT / 'tests' / 'decks' / 'brand'
STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
AUDIT_COLOURS = ('#F2EFE6', '#17181C', '#FFD21F', '#D93025', '#808080',
                 '#1F5FBF', '#8B3DFF', '#7B3F8C')
FOOTER_70 = 'Harborline Transit Authority · Long-range plan 2040 review copy for th'
LONG_FOOTER = ('Harborline Transit Authority long-range plan for the coast: '
               'all services, fares, timetables and works in one place for the year')
ARABIC_FOOTER = 'هيئة النقل هاربرلاين · خطة المدى الطويل ٢٠٤٠ مراجعة'
NO_MOTION = '*, *::before, *::after { transition: none !important; animation: none !important; }'

MEASURE_JS = r"""
([index, full]) => {
  if (index >= 0) {
    KIT.show(index, {full: full});
    if (KIT.finish) KIT.finish();
  }
  const stage = document.getElementById('stage');
  const sr = stage.getBoundingClientRect();
  const k = sr.width / 1920 || 1;
  const parse = s => {
    const text = String(s || '').trim();
    if (!text || text === 'none' || text === 'transparent') return null;
    if (/^#[0-9a-f]{3,8}$/i.test(text)) {
      let h = text.slice(1);
      if (h.length === 3 || h.length === 4) h = h.split('').map(c => c + c).join('');
      if (h.length !== 6 && h.length !== 8) return null;
      const n = i => parseInt(h.slice(i, i + 2), 16);
      return {r: n(0), g: n(2), b: n(4), a: h.length === 8 ? n(6) / 255 : 1};
    }
    const nums = text.match(/-?[\d.]+/g);
    if (!nums || nums.length < 3) return null;
    const raw = nums.slice(0, 4).map(Number);
    const srgb = /^color\(/i.test(text);
    const pct = text.includes('%');
    const sc = (v, i) => srgb ? v * 255 : (pct ? v * 2.55 : v);
    const slash = text.lastIndexOf('/');
    const aPct = slash >= 0 && text.slice(slash).includes('%');
    const a = raw.length > 3 ? (aPct ? raw[3] / 100 : raw[3]) : 1;
    const o = {r: sc(raw[0], 0), g: sc(raw[1], 1), b: sc(raw[2], 2), a};
    return [o.r, o.g, o.b].every(Number.isFinite) ? o : null;
  };
  const lin = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
  const lum = c => .2126 * lin(c.r) + .7152 * lin(c.g) + .0722 * lin(c.b);
  const ratio = (a, b) => {
    const x = lum(a), y = lum(b);
    return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
  };
  const over = (base, top) => {
    if (!top || top.a <= .02) return base;
    if (!base) return top.a >= .98 ? {r: top.r, g: top.g, b: top.b, a: 1} : null;
    const a = top.a;
    return {r: base.r * (1 - a) + top.r * a, g: base.g * (1 - a) + top.g * a,
      b: base.b * (1 - a) + top.b * a, a: 1};
  };
  const boxOf = el => {
    const r = el.getBoundingClientRect();
    return {l: (r.left - sr.left) / k, t: (r.top - sr.top) / k,
      r: (r.right - sr.left) / k, b: (r.bottom - sr.top) / k};
  };
  const inside = (box, x, y) => x >= box.l && x <= box.r && y >= box.t && y <= box.b;
  const scanGround = (root, base, x, y) => {
    let ground = base;
    if (!root) return ground;
    root.querySelectorAll('*').forEach(el => {
      if (root.classList.contains('slide') &&
          el.closest('.brand-corner,.brand-logo')) return;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      const op = parseFloat(cs.opacity);
      if (Number.isFinite(op) && op < .05) return;
      if (!inside(boxOf(el), x, y)) return;
      let bg = parse(cs.backgroundColor);
      if (!bg) return;
      if (Number.isFinite(op) && op < 1) bg = {r: bg.r, g: bg.g, b: bg.b, a: bg.a * op};
      ground = over(ground, bg);
    });
    return ground;
  };
  const pseudoGround = (root, base, x, y) => {
    let ground = base;
    for (const pseudo of ['::before', '::after']) {
      const ps = getComputedStyle(root, pseudo);
      if (!ps || ps.content === 'none' || ps.display === 'none' || ps.visibility === 'hidden') {
        continue;
      }
      if (ps.position !== 'absolute' && ps.position !== 'fixed') continue;
      const bg = parse(ps.backgroundColor);
      if (!bg || bg.a <= .02) continue;
      const w = parseFloat(ps.width), h = parseFloat(ps.height);
      if (!(w > 0) || !(h > 0)) continue;
      const sb = boxOf(root);
      const left = parseFloat(ps.left), right = parseFloat(ps.right);
      const top = parseFloat(ps.top), bottom = parseFloat(ps.bottom);
      const px = Number.isFinite(left) ? sb.l + left
        : Number.isFinite(right) ? sb.r - right - w : sb.l;
      const py = Number.isFinite(top) ? sb.t + top
        : Number.isFinite(bottom) ? sb.b - bottom - h : sb.t;
      if (x >= px && x <= px + w && y >= py && y <= py + h) ground = over(ground, bg);
    }
    return ground;
  };
  const effective = (el, x, y) => {
    const panel = el.closest('#panel');
    if (panel) {
      const base = parse(getComputedStyle(panel).backgroundColor) || {r: 0, g: 0, b: 0, a: 1};
      return scanGround(panel, base, x, y) || {r: 255, g: 255, b: 255, a: 1};
    }
    const slide = document.querySelector('.slide.on');
    if (!slide) return {r: 255, g: 255, b: 255, a: 1};
    const scs = getComputedStyle(slide);
    let base = parse(scs.backgroundColor);
    if (!base || base.a <= .02) {
      if (scs.backgroundImage && scs.backgroundImage !== 'none') {
        base = parse(scs.getPropertyValue('--bg'));
      }
      if (!base || base.a <= .02) base = {r: 241, g: 242, b: 236, a: 1};
    }
    let ground = over(null, base);
    ground = pseudoGround(slide, ground, x, y);
    ground = scanGround(slide, ground, x, y) || ground;
    return ground;
  };
  const out = [];
  const panel = document.querySelector('#panel[data-panel]');
  const roots = [];
  if (panel) roots.push(panel);
  else {
    const slide = document.querySelector('.slide.on');
    if (slide) roots.push(slide);
    const tl = document.getElementById('tl');
    if (tl) roots.push(tl);
  }
  for (const root of roots) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    let n;
    while ((n = walker.nextNode())) {
      const text = (n.textContent || '').replace(/\s+/g, ' ').trim();
      if (!text) continue;
      const p = n.parentElement;
      if (!p) continue;
      if (p.closest('.sr, .chart-data, [hidden], .live-region')) continue;
      if (p.closest('[disabled], [aria-disabled="true"]')) continue;
      if (p.closest('.fx:not(.in)')) continue;
      const cs = getComputedStyle(p);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      let op = 1, q = p, skip = false;
      while (q && q !== document.documentElement) {
        const qcs = getComputedStyle(q);
        if (qcs.display === 'none' || qcs.visibility === 'hidden') { skip = true; break; }
        const o = parseFloat(qcs.opacity);
        if (Number.isFinite(o)) op *= o;
        q = q.parentElement;
      }
      if (skip || op < .05) continue;
      const isSvg = p.namespaceURI === 'http://www.w3.org/2000/svg';
      const colText = isSvg ? cs.fill : cs.color;
      if (isSvg && (!colText || colText === 'none')) continue;
      const col = parse(colText);
      if (!col) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      const rects = [...range.getClientRects()].filter(r => r.width >= 1 && r.height >= 1);
      if (!rects.length) continue;
      if (root.id === 'tl' && getComputedStyle(root).visibility === 'hidden') continue;
      let clipped = false;
      for (let a = p; a && a !== document.body; a = a.parentElement) {
        const acs = getComputedStyle(a);
        if (acs.overflowX === 'visible' && acs.overflowY === 'visible') continue;
        const ar = a.getBoundingClientRect();
        if (rects[0].right <= ar.left + 1 || rects[0].left >= ar.right - 1 ||
            rects[0].bottom <= ar.top + 1 || rects[0].top >= ar.bottom - 1) {
          clipped = true;
          break;
        }
      }
      if (clipped) continue;
      for (const rc of rects) {
        if (rc.right <= 0 || rc.bottom <= 0 || rc.left >= innerWidth || rc.top >= innerHeight) {
          continue;
        }
        const x = ((rc.left + rc.right) / 2 - sr.left) / k;
        const y = ((rc.top + rc.bottom) / 2 - sr.top) / k;
        const bg = effective(p, x, y);
        let fs = parseFloat(cs.fontSize) || 0;
        if (isSvg && p.getScreenCTM) {
          const m = p.getScreenCTM();
          fs *= Math.hypot(m.a, m.b);
        }
        const fw = cs.fontWeight === 'bold' ? 700 : (parseInt(cs.fontWeight, 10) || 400);
        const a = col.a * op;
        const shown = {r: bg.r * (1 - a) + col.r * a, g: bg.g * (1 - a) + col.g * a,
          b: bg.b * (1 - a) + col.b * a};
        const c = ratio(bg, shown);
        const need = fs >= 40 ? 3.0 : 4.5;
        if (c + .05 < need) {
          out.push({text: text.slice(0, 44), c: Math.round(c * 100) / 100, need,
            fs: Math.round(fs * 10) / 10, fw, ink: colText,
            bg: [Math.round(bg.r), Math.round(bg.g), Math.round(bg.b)],
            cls: String(p.className.baseVal !== undefined ? p.className.baseVal : p.className)
              .slice(0, 32),
            slide: (KIT.L[KIT.state().i] || {}).id,
            root: root.id || 'slide', phase: (KIT.L[KIT.state().i] || {}).type || panel.id});
        }
      }
    }
  }
  for (const root of roots) {
    if (root.id === 'panel') continue;
    for (const svg of root.querySelectorAll('svg.cht')) {
      const shapes = [];
      svg.querySelectorAll('rect').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 2 && r.height > 2) {
          shapes.push({el, paint: getComputedStyle(el).fill, sx: (r.left + r.right) / 2,
            sy: (r.top + r.bottom) / 2});
        }
      });
      svg.querySelectorAll('path.dr').forEach(el => {
        const len = el.getTotalLength ? el.getTotalLength() : 0;
        const m = el.getScreenCTM && el.getScreenCTM();
        if (len > 0 && m) {
          const p0 = el.getPointAtLength(len / 2);
          shapes.push({el, paint: getComputedStyle(el).stroke, stroke: true,
            sx: p0.x * m.a + p0.y * m.c + m.e, sy: p0.x * m.b + p0.y * m.d + m.f});
        }
      });
      svg.querySelectorAll('circle').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 1.5 && r.height > 1.5) {
          shapes.push({el, paint: getComputedStyle(el).fill,
            sx: (r.left + r.right) / 2, sy: (r.top + r.bottom) / 2});
        }
      });
      for (const sh of shapes) {
        if (!sh.paint || sh.paint === 'none') continue;
        const col = parse(sh.paint);
        if (!col || col.a < .05) continue;
        const x = (sh.sx - sr.left) / k, y = (sh.sy - sr.top) / k;
        const bg = effective(sh.el.parentElement || sh.el, x, y);
        const c = ratio(bg, {r: col.r, g: col.g, b: col.b});
        if (c + .03 < 3.0) {
          out.push({text: 'chart ' + sh.el.tagName + ' ' +
            (sh.el.getAttribute('fill') || sh.el.getAttribute('stroke') || ''),
            c: Math.round(c * 100) / 100, need: 3.0, fs: 0, fw: 400, ink: sh.paint,
            bg: [Math.round(bg.r), Math.round(bg.g), Math.round(bg.b)], cls: 'cht',
            slide: (KIT.L[KIT.state().i] || {}).id, root: 'slide', phase: 'graphic'});
        }
      }
    }
  }
  if (!panel) {
    const slide = document.querySelector('.slide.on');
    if (slide) {
      const scs = getComputedStyle(slide);
      const focus = parse(scs.getPropertyValue('--focus'));
      const halo = parse(scs.getPropertyValue('--focus-halo') ||
        scs.getPropertyValue('--panel'));
      const control = [...slide.querySelectorAll('button:not([disabled]), .knb, [tabindex]')]
        .find(el => el.getClientRects().length);
      const bx = control ? boxOf(control) : {l: 0, t: 0, r: 1920, b: 1080};
      const bg = effective(slide, (bx.l + bx.r) / 2, (bx.t + bx.b) / 2);
      const score = Math.max(focus ? ratio(focus, bg) : 0, halo ? ratio(halo, bg) : 0);
      if (focus && score + .03 < 3.0) {
        out.push({text: 'focus ring', c: Math.round(score * 100) / 100, need: 3.0,
          fs: 0, fw: 400, ink: 'focus', bg: [Math.round(bg.r), Math.round(bg.g), Math.round(bg.b)],
          cls: 'focus', slide: (KIT.L[KIT.state().i] || {}).id, root: 'slide',
          phase: (KIT.L[KIT.state().i] || {}).type || 'focus'});
      }
    }
  }
  return out;
}
"""


def set_colour(page_obj, vars_dict):
    page_obj.evaluate("""(vars) => {
      const st = document.getElementById('stage');
      for (const [k, v] of Object.entries(vars)) st.style.setProperty(k, v);
      window.dispatchEvent(new Event('resize'));
    }""", vars_dict)


def open_page(browser, html):
    pg = browser.new_page(viewport={'width': 1920, 'height': 1080}, reduced_motion='reduce')
    pg.goto(Path(html).resolve().as_uri())
    pg.wait_for_function('document.documentElement.dataset.ready')
    return pg


def copy_fixture(tmp, name, deck_changes=None, brand_changes=None):
    folder = tmp / name
    shutil.copytree(DECK, folder)
    if deck_changes:
        deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
        deck.update(deck_changes)
        (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                          encoding='utf-8')
    if brand_changes:
        bf = folder / 'shared' / 'brand.json'
        info = json.loads(bf.read_text(encoding='utf-8'))
        info.update(brand_changes)
        bf.write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
    return folder


def format_failures(fails):
    lines = []
    for r in fails[:24]:
        lines.append(
            f"{r['c']}<{r['need']} {r.get('colour', '')} {r['phase']} {r['slide']} "
            f"fs={r['fs']} cls={r['cls']} bg={r['bg']} ink={r['ink']} text={r['text']!r}")
    if len(fails) > 24:
        lines.append(f"... and {len(fails) - 24} more")
    return '\n'.join(lines)


class BrandFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = Path(tempfile.mkdtemp(prefix='brand-fix-'))
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_colours(self, style, colours, only_ids=None, panels=('?', 'g', 'e', 't')):
        out = self.tmp / f'colour-{style}' / 'deck.html'
        page.build(DECK, style, out)
        pg = open_page(self.browser, out)
        fails = []
        try:
            pg.add_style_tag(content=NO_MOTION)
            info = pg.evaluate(
                'KIT.L.map((s, i) => ({i, id: KIT.els[i].id, type: s.type}))')
            if only_ids is not None:
                info = [s for s in info if s['id'] in only_ids]
            for colour in colours:
                set_colour(pg, dict(brand.colours(colour)))
                for s in info:
                    states = [True]
                    if s['type'] in ('quiz', 'vote'):
                        states = [False, True]
                    for full in states:
                        rows = pg.evaluate(MEASURE_JS, [s['i'], full])
                        for r in rows:
                            r['colour'] = colour
                            r['phase'] = ('full' if full else 'before')
                            fails.append(r)
                if panels:
                    target = next((s['i'] for s in info if s['type'] == 'points'), 0)
                    pg.evaluate('(i) => KIT.show(i, {full: true})', target)
                    pg.wait_for_timeout(10)
                    for key in panels:
                        pg.keyboard.press(key)
                        rows = pg.evaluate(MEASURE_JS, [-1, True])
                        for r in rows:
                            r['colour'] = colour
                            r['phase'] = 'panel-' + key
                            fails.append(r)
                        pg.keyboard.press('Escape')
        finally:
            pg.close()
        return fails

    def test_01_quick_sample_colours(self):
        fails = self.run_colours(
            'stage', ('#F2EFE6', '#8B3DFF'),
            only_ids={'cover', 'points', 'chart', 'explore', 'quiz', 'vote', 'break', 'code'},
            panels=('e', '?'))
        self.assertEqual(fails, [], format_failures(fails))

    def test_02_all_styles_all_colours(self):
        for style in STYLES:
            with self.subTest(style=style):
                fails = self.run_colours(style, AUDIT_COLOURS)
                self.assertEqual(fails, [], f'{style}:\n' + format_failures(fails))

    def test_03_footer_band_and_cover_all_styles(self):
        footer_deck = copy_fixture(self.tmp, 'footer70',
                                   brand_changes={'footer': FOOTER_70})
        rtl_folder = self.tmp / 'rtl70'
        shutil.copytree(footer_deck, rtl_folder)
        deck = json.loads((rtl_folder / 'deck.json').read_text(encoding='utf-8'))
        deck['lang'] = 'ar'
        deck['dir'] = 'rtl'
        deck['title'] = 'مراجعة هالسيون السنوية\nوالعام القادم\nخطة طويلة'
        deck['subtitle'] = 'علامة واحدة مشتركة لكل عرض وفريق ومنطقة طوال العام.'
        deck['event'] = 'مؤتمر هالسيون السنوي، جلسة الخريف'
        deck['names'] = ['ألكسندرا مونتغمري فيتزجيرالد', 'بارثولوميو أوكونكو هيوز',
                         'سيسيليا فان دير بيرغ', 'دميتري سوكولوف',
                         'إيفانجلين فيذرستونو', 'فرناندو دي لا كروز']
        (rtl_folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                              encoding='utf-8')
        bf = rtl_folder / 'shared' / 'brand.json'
        info = json.loads(bf.read_text(encoding='utf-8'))
        info['footer'] = ARABIC_FOOTER
        info['logo_alt'] = 'هالسيون للأعمال'
        bf.write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
        for label, folder in (('ltr', footer_deck), ('rtl', rtl_folder)):
            for style in STYLES:
                with self.subTest(direction=label, style=style):
                    out = self.tmp / f'layout-{label}-{style}' / 'deck.html'
                    page.build(folder, style, out)
                    self.check_layout(out, style, rtl=(label == 'rtl'))

    def check_layout(self, out, style, rtl=False):
        pg = open_page(self.browser, out)
        try:
            pg.add_style_tag(content=NO_MOTION)
            count = pg.evaluate('KIT.L.length')
            for i in range(count):
                info = pg.evaluate("""(i) => {
                  KIT.show(i, {full: true});
                  if (KIT.finish) KIT.finish();
                  const st = document.getElementById('stage');
                  const k = st.getBoundingClientRect().width / 1920;
                  const slide = document.querySelector('.slide.on');
                  const rect = el => { const r = el.getBoundingClientRect();
                    return {l: r.left / k, t: r.top / k, r: r.right / k, b: r.bottom / k}; };
                  const shown = el => { for (let n = el; n && n !== st; n = n.parentElement) {
                    const c = getComputedStyle(n);
                    if (c.display === 'none' || c.visibility === 'hidden' ||
                        +c.opacity < .1) return false;
                  } return true; };
                  const hit = (a, b, tol = 1) =>
                    Math.min(a.r, b.r) - Math.max(a.l, b.l) > tol &&
                    Math.min(a.b, b.b) - Math.max(a.t, b.t) > tol;
                  const type = (KIT.L[KIT.state().i] || {}).type;
                  const corner = slide.querySelector('.brand-corner');
                  const foot = slide.querySelector('.brand-foot');
                  const hero = slide.querySelector('.brand-logo-hero');
                  const cRect = corner && shown(corner) ? rect(corner) : null;
                  const fRect = foot && shown(foot) ? rect(foot) : null;
                  const lRect = hero && shown(hero) ? rect(hero) : null;
                  const issues = [];
                  if (foot && shown(foot) &&
                      foot.scrollWidth > foot.clientWidth + 1) issues.push('footer clipped');
                  if (fRect) {
                    const line = parseFloat(getComputedStyle(foot).fontSize) * 1.2;
                    if (fRect.b - fRect.t > line * 1.6 + 1) issues.push('footer wraps');
                  }
                  if (fRect && corner) {
                    const mini = corner.querySelector('.brand-logo');
                    if (mini && shown(mini) && hit(fRect, rect(mini))) {
                      issues.push('footer meets logo');
                    }
                  }
                  if (cRect) {
                    if (cRect.l < -1 || cRect.r > 1921 || cRect.t < -1 || cRect.b > 1081) {
                      issues.push('corner off slide');
                    }
                  }
                  if (hero && shown(hero)) {
                    const hr = rect(hero);
                    if (hr.l < 0 || hr.r > 1920 || hr.t < 0 || hr.b > 1080) {
                      issues.push('hero off slide');
                    }
                  }
                  const textHit = sel => {
                    const out = [];
                    const els = sel ? [...slide.querySelectorAll(sel)] : [slide];
                    for (const root of els) {
                      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
                      let n;
                      while ((n = walker.nextNode())) {
                        const t = (n.textContent || '').trim();
                        if (!t) continue;
                        const p = n.parentElement;
                        if (!p || p.closest('.brand-corner,.brand-logo,.sr,' +
                            '.chart-data,#chart-data,[hidden]')) continue;
                        if (!shown(p)) continue;
                        const range = document.createRange();
                        range.selectNodeContents(n);
                        for (const rc of range.getClientRects()) {
                          if (rc.width < 2 || rc.height < 2) continue;
                          const b = {l: (rc.left - st.getBoundingClientRect().left) / k,
                            t: (rc.top - st.getBoundingClientRect().top) / k,
                            r: (rc.right - st.getBoundingClientRect().left) / k,
                            b: (rc.bottom - st.getBoundingClientRect().top) / k};
                          if (cRect && hit(cRect, b)) out.push('corner text ' + t.slice(0, 18));
                          if (lRect && hit(lRect, b)) out.push('hero text ' + t.slice(0, 18));
                          if (b.b > 1080.5 || b.t < -0.5 || b.l < -0.5 || b.r > 1920.5) {
                            out.push('text clip ' + t.slice(0, 18));
                          }
                        }
                      }
                    }
                    return out;
                  };
                  issues.push(...textHit(null));
                  const src = slide.querySelector('.src');
                  if (cRect && src && shown(src) && hit(cRect, rect(src))) {
                    issues.push('corner on source');
                  }
                  const tl = document.getElementById('tl');
                  if (cRect && tl && getComputedStyle(tl).visibility !== 'hidden' &&
                      shown(tl) && hit(cRect, rect(tl))) {
                    issues.push('corner on timeline');
                  }
                  if (type === 'cover' || type === 'thanks') {
                    const parts = {};
                    for (const sel of ['.brand-logo-hero', '.top', 'h1', '.sub', '.names']) {
                      const el = slide.querySelector(sel);
                      if (el && shown(el)) parts[sel] = rect(el);
                    }
                    const keys = Object.keys(parts);
                    for (let a = 0; a < keys.length; a++) {
                      for (let b = a + 1; b < keys.length; b++) {
                        if (hit(parts[keys[a]], parts[keys[b]], 2)) {
                          issues.push('meet ' + keys[a] + '/' + keys[b]);
                        }
                      }
                    }
                  }
                  const footVar = getComputedStyle(slide).getPropertyValue('--foot').trim();
                  if (type === 'section' || type === 'cover' || type === 'thanks') {
                    if (footVar !== '0px') issues.push('foot variable on edge/section');
                  } else if (footVar !== '56px') {
                    issues.push('foot band missing on content');
                  }
                  return {id: slide.id, type, issues, footVar,
                    footText: foot ? foot.textContent : '',
                    dir: foot ? getComputedStyle(foot).direction : '',
                    src: (corner && corner.querySelector('img')) ?
                      corner.querySelector('img').getAttribute('src') : ''};
                }""", i)
                self.assertEqual(info['issues'], [],
                                 f'{style} {info["id"]} {info["type"]}: {info["issues"]}')
                if info['type'] not in ('cover', 'thanks', 'section'):
                    self.assertEqual(info['footText'],
                                     ARABIC_FOOTER if rtl else FOOTER_70)
                    if rtl:
                        self.assertEqual(info['dir'], 'rtl', f'{style} {info["id"]}')
            # long footer wraps to at most two lines without colliding
            info = pg.evaluate("""(longText) => {
              const st = document.getElementById('stage');
              st.classList.add('has-brand-foot-long');
              const slide = document.querySelector('.slide.on');
              const foot = slide.querySelector('.brand-foot');
              const corner = slide.querySelector('.brand-corner');
              if (!foot) return {skip: true};
              corner.classList.add('brand-corner-long');
              foot.textContent = longText;
              const k = st.getBoundingClientRect().width / 1920;
              const fr = foot.getBoundingClientRect();
              const cr = corner.getBoundingClientRect();
              const line = parseFloat(getComputedStyle(foot).fontSize) * 1.2;
              return {lines: (fr.height / k) / line, bottom: cr.bottom / k,
                clipped: foot.scrollWidth > foot.clientWidth + 1};
            }""", LONG_FOOTER)
            if not info.get('skip'):
                self.assertFalse(info['clipped'], style)
                self.assertLessEqual(info['lines'], 2.25, f'{style}: long footer lines')
                self.assertLessEqual(info['bottom'], 1081, f'{style}: long footer off slide')
            if rtl:
                return
            # no brand: --foot is 0
            plain = copy_fixture(self.tmp, f'plain-{out.parent.name}')
            deck = json.loads((plain / 'deck.json').read_text(encoding='utf-8'))
            deck.pop('brand', None)
            (plain / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                             encoding='utf-8')
            out2 = self.tmp / f'plain-{style}' / 'deck.html'
            page.build(plain, style, out2)
            pg2 = open_page(self.browser, out2)
            try:
                self.assertEqual(pg2.evaluate(
                    "getComputedStyle(document.getElementById('stage'))"
                    ".getPropertyValue('--foot').trim()"), '0px', style)
            finally:
                pg2.close()
        finally:
            pg.close()

    def test_04_logo_and_footer_follow_ground(self):
        pr = self.browser.new_page(viewport={'width': 1920, 'height': 1080},
                                   reduced_motion='reduce')
        try:
            for style in STYLES:
                out = self.tmp / f'ground-{style}' / 'deck.html'
                page.build(DECK, style, out)
                pg = open_page(self.browser, out)
                try:
                    info = pg.evaluate("""() => {
                      const out = {};
                      const dark = () => {
                        const slide = document.querySelector('.slide.on');
                        const l = slide.querySelector('.brand-logo');
                        const img = l && l.querySelector('img');
                        const c = slide.querySelector('.brand-corner');
                        return {plate: !!l && l.classList.contains('brand-plate'),
                          src: img ? img.getAttribute('src') : '',
                          foot: c ? getComputedStyle(c).color : ''};
                      };
                      const show = id => {
                        const i = KIT.els.findIndex(e => e.id === id);
                        if (i < 0) return null;
                        KIT.show(i, {full: true});
                        if (KIT.finish) KIT.finish();
                        return dark();
                      };
                      const ids = KIT.els.map(e => e.id);
                      out.statement = show('statement');
                      out.break = show('break');
                      out.quiz = show('quiz');
                      out.cover = show('cover');
                      out.thanks = show('thanks');
                      out.points = show('points');
                      const section = KIT.els.findIndex(e => e.classList.contains('t-section'));
                      if (section >= 0) {
                        KIT.show(section, {full: true});
                        out.section = dark();
                      }
                      out.logo = KIT.D.brand.logo;
                      out.logoDark = KIT.D.brand.logo_dark;
                      return out;
                    }""")
                finally:
                    pg.close()
                if style == 'bureau':
                    self.assertEqual(info['section']['src'], info['logoDark'])
                elif style == 'control-room':
                    self.assertEqual(info['cover']['src'], info['logoDark'])
                    self.assertEqual(info['thanks']['src'], info['logoDark'])
                elif style == 'editorial':
                    self.assertEqual(info['statement']['src'], info['logoDark'])
                    self.assertEqual(info['statement']['foot'], 'rgb(255, 255, 255)')
                elif style == 'night-line':
                    for key in ('statement', 'break', 'quiz', 'cover', 'thanks'):
                        self.assertEqual(info[key]['src'], info['logoDark'], key)
                elif style == 'stage':
                    self.assertEqual(info['cover']['src'], info['logoDark'])
                    self.assertEqual(info['quiz']['src'], info['logoDark'])
                    self.assertEqual(info['points']['src'], info['logo'])
                elif style == 'workshop':
                    self.assertEqual(info['section']['src'], info['logoDark'])
                    self.assertEqual(info['quiz']['src'], info['logo'])
        finally:
            pr.close()


for _name in ('test_02_all_styles_all_colours', 'test_03_footer_band_and_cover_all_styles',
              'test_04_logo_and_footer_follow_ground'):
    getattr(BrandFixTests, _name)._slow = True


if __name__ == '__main__':
    unittest.main()
