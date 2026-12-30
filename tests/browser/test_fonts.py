"""Browser checks that cut fonts keep the shape and width of the whole fonts."""
import base64
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from kit import fonts  # noqa: E402

try:
    from fontTools.ttLib import TTFont
    HAVE_FONTTOOLS = True
except Exception:
    HAVE_FONTTOOLS = False


def _has_axis(path, tag):
    if not HAVE_FONTTOOLS:
        return False
    font = TTFont(path)
    if 'fvar' not in font:
        return False
    return any(axis.axisTag == tag for axis in font['fvar'].axes)

STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']
SAMPLES = {
    'arabic': 'الخط المشترك للانتظار ٢٧٪؟',
    'mixed': 'الطابور One shared line 27%',
    'polish': 'Zażółć gęślą jaźń Łódź',
    'turkish': 'İstanbul ğüşıöç I ı',
    'vietnamese': 'Tiếng Việt ệ ố ư đ',
    'symbols': '→ ← ↑ ↓ ✓ ✕ ≤ ≥ ± × − …',
}


def source_with(samples):
    text = ' | '.join(samples.values())
    deck = {
        'title': text, 'lang': 'en',
        'sections': [{'title': 'Samples', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': text},
            {'id': 'more', 'type': 'statement', 'text': text},
        ]}],
    }
    return json.dumps({'kit': '1.0.0', 'deck': deck, 'facts': {},
                       'custom_js': '', 'custom_css': ''}, ensure_ascii=False)


def _weights(spec):
    parts = [int(value) for value in spec.split()]
    return [str(value) for value in sorted(set(parts))]


def font_families(style):
    folder = ROOT / 'styles' / style / 'fonts'
    out = []
    for item in json.loads((folder / 'fonts.json').read_text(encoding='utf-8')):
        out.append({
            'kind': 'latin', 'original': item['family'],
            'family': fonts.neutral_family(item['family']),
            'style': item.get('style', 'normal'), 'weights': _weights(item['weight']),
            'files': [(item['file'], False), (item.get('ext'), True)],
            'extra': item.get('extra', ''),
        })
    path = folder / 'scripts.json'
    if path.exists():
        for entries in json.loads(path.read_text(encoding='utf-8')).values():
            for item in entries:
                out.append({
                    'kind': 'arabic', 'original': item['family'],
                    'family': fonts.neutral_family(item['family']),
                    'style': item.get('style', 'normal'), 'weights': _weights(item['weight']),
                    'files': [(item['file'], False)],
                    'extra': item.get('extra', ''),
                    'range': item['range'],
                    'has_wdth': _has_axis(folder / item['file'], 'wdth'),
                })
    return out


def _range_text(cps):
    ranges = []
    for cp in sorted(cps):
        if ranges and cp == ranges[-1][1] + 1:
            ranges[-1][1] = cp
        else:
            ranges.append([cp, cp])
    return ','.join(f'U+{a:04X}-{b:04X}' if a != b else f'U+{a:04X}' for a, b in ranges)


def _ext_range(folder, fam, base_file, ext_file):
    if not HAVE_FONTTOOLS:
        return 'U+0100-02FF,U+1E00-1EFF,U+20A0-20AB,U+20AD-20CF'
    base = set(TTFont(folder / base_file).getBestCmap())
    ext = set(TTFont(folder / ext_file).getBestCmap())
    return _range_text(ext - base)


def whole_css(style):
    folder = ROOT / 'styles' / style / 'fonts'
    rules = []
    for fam in font_families(style):
        base_file = fam['files'][0][0]
        for file, is_ext in fam['files']:
            if not file:
                continue
            raw = (folder / file).read_bytes()
            encoded = base64.b64encode(raw).decode()
            rng = ''
            if fam['kind'] == 'arabic':
                rng = 'unicode-range:' + fam['range'] + ';'
            elif is_ext:
                rng = 'unicode-range:' + _ext_range(folder, fam, base_file, file) + ';'
            rules.append(
                "@font-face{font-family:'Whole " + fam['family'] + "';font-style:" +
                fam['style'] + ";font-weight:" + fam['weights'][0] +
                ((' ' + fam['weights'][-1]) if len(fam['weights']) > 1 else '') +
                ';' + fam['extra'] + rng + "src:url(data:font/woff2;base64," + encoded +
                ") format('woff2')}")
    return '\n'.join(rules)


def test_page(style, samples):
    with contextlib.redirect_stderr(io.StringIO()):
        css = fonts.font_css(style, source_with(samples))
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<style>' + css + '</style>\n<style id="whole">' + whole_css(style) +
            '</style></head><body><div id="probe"></div></body></html>')


MEASURE_JS = r"""
async ({samples, families}) => {
  const load = async (weight, family, sample) => {
    try { await document.fonts.load(weight + ' 60px "' + family + '"', sample); }
    catch (_) {}
  };
  const jobs = [];
  for (const fam of families) {
    for (const w of fam.weights) {
      for (const sample of Object.values(samples)) {
        jobs.push(load(w, fam.family, sample));
        jobs.push(load(w, 'Whole ' + fam.family, sample));
      }
    }
  }
  await Promise.all(jobs);
  await document.fonts.ready;
  const cv = document.createElement('canvas');
  const ctx = cv.getContext('2d');
  const width = (font, text) => { ctx.font = font; return ctx.measureText(text).width; };
  const diffs = [];
  for (const fam of families) {
    for (const w of fam.weights) {
      for (const [name, sample] of Object.entries(samples)) {
        const cut = width(w + ' 60px "' + fam.family + '"', sample);
        const whole = width(w + ' 60px "Whole ' + fam.family + '"', sample);
        diffs.push({family: fam.family, weight: w, sample: name, cut, whole,
                    diff: Math.abs(cut - whole)});
      }
    }
  }
  const latin = families.find(f => f.kind === 'latin');
  const arabic = families.find(f => f.kind === 'arabic');
  let join = null;
  if (arabic) {
    const w = arabic.weights.includes('400') ? '400' : arabic.weights[0];
    const joined = width(w + ' 60px "' + arabic.family + '"', 'الخط');
    const joinedWhole = width(w + ' 60px "Whole ' + arabic.family + '"', 'الخط');
    const apart = width(w + ' 60px "' + arabic.family + '"', 'ا ل خ ط');
    const lam = width(w + ' 60px "' + arabic.family + '"', 'لا');
    const lamWhole = width(w + ' 60px "Whole ' + arabic.family + '"', 'لا');
    const lamApart = width(w + ' 60px "' + arabic.family + '"', 'ل ا');
    join = {joined, joinedWhole, apart, lam, lamWhole, lamApart};
  }
  let stack = null;
  if (latin && arabic) {
    const lw = latin.weights.includes('400') ? '400' : latin.weights[0];
    const aw = arabic.weights.includes('400') ? '400' : arabic.weights[0];
    const f = '400 60px "' + latin.family + '", "' + arabic.family + '"';
    const wf = '400 60px "Whole ' + latin.family + '", "Whole ' + arabic.family + '"';
    stack = {
      cut: width(f, samples.mixed), whole: width(wf, samples.mixed),
      arabicCut: width(f, samples.arabic), arabicWhole: width(wf, samples.arabic),
    };
  }
  let axis = null;
  const axisFam = families.find(f => f.kind === 'arabic' && f.has_wdth);
  if (axisFam && document.querySelector('#whole')) {
    const probe = document.getElementById('probe');
    const weight = axisFam.weights[axisFam.weights.length - 1];
    const measure = (family, wdth) => {
      const span = document.createElement('span');
      span.style.cssText = 'position:absolute;white-space:nowrap;font-weight:' + weight + ';' +
        'font-size:100px;font-variation-settings:"wdth" ' + wdth + ';' +
        'font-family:"' + family + '"';
      span.textContent = samples.arabic;
      probe.appendChild(span);
      const w = span.getBoundingClientRect().width;
      span.remove();
      return w;
    };
    axis = {
      cut62: measure(axisFam.family, 62.5),
      cut100: measure(axisFam.family, 100),
      whole62: measure('Whole ' + axisFam.family, 62.5),
      whole100: measure('Whole ' + axisFam.family, 100),
    };
  }
  return {diffs, join, stack, axis};
}
"""


class FontWidths(unittest.TestCase):
    def test_cut_font_widths_match_whole_fonts_for_every_style(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        failures = []
        with tempfile.TemporaryDirectory(prefix='slides-kit-fonts-') as tmp:
            tmp = Path(tmp)
            pw = sync_playwright().start()
            browser = None
            try:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={'width': 1400, 'height': 900})
                for index, style in enumerate(STYLES):
                    with self.subTest(style=style):
                        html = tmp / f'{style}.html'
                        html.write_text(test_page(style, SAMPLES), encoding='utf-8')
                        page.goto(html.resolve().as_uri())
                        families = font_families(style)
                        result = page.evaluate(MEASURE_JS, {
                            'samples': SAMPLES, 'families': families,
                        })
                        for row in result['diffs']:
                            if row['diff'] > 0.2:
                                failures.append(
                                    f"{style} {row['family']} {row['weight']} "
                                    f"{row['sample']}: cut {row['cut']:.2f} vs whole "
                                    f"{row['whole']:.2f}")
                        join = result['join']
                        if join:
                            self.assertLess(join['joined'], join['apart'] * 0.72, style)
                            self.assertLess(join['lam'], join['lamApart'] * 0.72, style)
                            self.assertLess(abs(join['joined'] - join['joinedWhole']),
                                            0.2, style)
                            self.assertLess(abs(join['lam'] - join['lamWhole']), 0.2, style)
                        stack = result['stack']
                        if stack:
                            self.assertLess(abs(stack['cut'] - stack['whole']), 0.2, style)
                            self.assertLess(abs(stack['arabicCut'] - stack['arabicWhole']),
                                            0.2, style)
                        letters = page.evaluate('window.KIT_LETTERS')
                        self.assertIsInstance(letters, dict, style)
                        self.assertTrue({f['family'] for f in families} <= set(letters), style)
                        axis = result['axis']
                        if axis:
                            self.assertGreater(axis['cut100'], axis['cut62'] + 20, style)
                            self.assertLess(abs(axis['cut62'] - axis['whole62']), 0.5, style)
                            self.assertLess(abs(axis['cut100'] - axis['whole100']), 0.5, style)
            finally:
                if browser:
                    browser.close()
                pw.stop()
        self.assertEqual(failures, [])

    def test_platform_fonts_are_embedded_for_every_style(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        deck = {
            'title': 'Latin and Arabic',
            'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'latin', 'type': 'statement', 'text': 'One shared line 27%'},
                {'id': 'arabic', 'type': 'statement',
                 'text': 'الخط المشترك للانتظار ٢٧٪'},
                {'id': 'mixed', 'type': 'statement',
                 'text': 'الخط المشترك One line 27%'},
            ]}],
        }
        checks = [('latin', 'latin'), ('arabic', 'arabic'), ('mixed', 'both')]
        with tempfile.TemporaryDirectory(prefix='slides-kit-platform-') as tmp:
            tmp = Path(tmp)
            pw = sync_playwright().start()
            browser = None
            try:
                browser = pw.chromium.launch()
                pg = browser.new_page(viewport={'width': 1920, 'height': 1080})
                cdp = pg.context.new_cdp_session(pg)
                cdp.send('DOM.enable')
                cdp.send('CSS.enable')
                for style in STYLES:
                    with self.subTest(style=style):
                        folder = tmp / style / 'src'
                        folder.mkdir(parents=True)
                        (folder / 'deck.json').write_text(
                            json.dumps(deck, ensure_ascii=False), encoding='utf-8')
                        if style == 'control-room':
                            (folder / 'custom.css').write_text(
                                '.say{font-family:"IBM Plex Sans Condensed",'
                                '"IBM Plex Sans Arabic",sans-serif}', encoding='utf-8')
                        out = tmp / style / 'deck.html'
                        proc = subprocess.run(
                            [sys.executable, str(SCRIPTS / 'build.py'), str(folder),
                             '--style', style, '-o', str(out)],
                            capture_output=True, text=True, timeout=180)
                        self.assertEqual(proc.returncode, 0,
                                         f'{style}: {proc.stderr[-500:]}')
                        html = out.read_text(encoding='utf-8')
                        self.assertIn('@font-face', html, style)
                        self.assertIn('window.KIT_LETTERS=', html, style)
                        pg.goto(out.resolve().as_uri())
                        pg.wait_for_function('document.documentElement.dataset.ready',
                                             timeout=15000)
                        page_families = set(pg.evaluate('Object.keys(window.KIT_LETTERS)'))
                        fams = font_families(style)
                        latin = {f['family'] for f in fams if f['kind'] == 'latin'}
                        arabic = {f['family'] for f in fams if f['kind'] == 'arabic'}
                        for sid, want in checks:
                            idx = pg.evaluate(
                                '(id) => KIT.L.findIndex(s => s.id === id)', sid)
                            self.assertGreaterEqual(idx, 0, sid)
                            pg.evaluate('(i) => KIT.show(i, {full: true})', idx)
                            pg.wait_for_timeout(80)
                            doc = cdp.send('DOM.getDocument', {'depth': 1})
                            node = cdp.send('DOM.querySelector', {
                                'nodeId': doc['root']['nodeId'],
                                'selector': f'#{sid} .say',
                            })['nodeId']
                            self.assertGreater(node, 0, f'{style} {sid}: no .say node')
                            used = cdp.send('CSS.getPlatformFontsForNode',
                                            {'nodeId': node})['fonts']
                            self.assertTrue(used, f'{style} {sid}: no fonts')
                            for font in used:
                                name = font['familyName']
                                self.assertTrue(
                                    font['isCustomFont'],
                                    f'{style} {sid}: fallback font {name}')
                                self.assertTrue(
                                    any(name == fam or name.startswith(fam + ' ')
                                        or fam.startswith(name + ' ')
                                        for fam in page_families | latin | arabic),
                                    f'{style} {sid}: {name} is not from the page '
                                    f'{sorted(page_families)}')
                            names = {font['familyName'] for font in used}
                            if want in ('latin', 'both'):
                                self.assertTrue(
                                    any(any(n == f or n.startswith(f + ' ')
                                            or f.startswith(n + ' ') for f in latin)
                                        for n in names),
                                    f'{style} {sid}: Latin font missing: {names}')
                            if want in ('arabic', 'both'):
                                self.assertTrue(
                                    any(any(n == f or n.startswith(f + ' ')
                                            or f.startswith(n + ' ') for f in arabic)
                                        for n in names),
                                    f'{style} {sid}: Arabic font missing: {names}')
            finally:
                if browser:
                    browser.close()
                pw.stop()

if __name__ == '__main__':
    unittest.main()
