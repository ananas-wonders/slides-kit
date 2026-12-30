"""Final-round browser checks for share: engine numbers, phones, print and no JS."""
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
SHARE = SCRIPTS / 'share.py'
BUILD = SCRIPTS / 'build.py'
STYLES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
sys.path.insert(0, str(SCRIPTS))
from kit import reader  # noqa: E402

PNG_1PX = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA'
           'hKmMIQAAAABJRU5ErkJggg==')
LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20">'
            '<rect width="40" height="20" rx="4" fill="#D9480F"/></svg>')
DOT_ART = '''KIT_ART.dotpot = (w, h) => `<svg viewBox="0 0 300 220" width="${w}" height="${h}">` +
  `<rect x="40" y="60" width="220" height="120" rx="16" fill="var(--hi)"/>` +
  `<circle cx="150" cy="120" r="34" fill="var(--panel)"/></svg>`;
'''


def write_folder(folder, deck, facts=None, files=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts or {}, ensure_ascii=False),
                                       encoding='utf-8')
    for name, content in (files or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')


def run_script(script, *args):
    res = subprocess.run([sys.executable, str(script), *map(str, args)],
                         capture_output=True, text=True, timeout=180)
    if res.returncode:
        raise AssertionError(f'{script.name} failed ({res.returncode}):\n'
                             f'{res.stdout[-600:]}\n{res.stderr[-1200:]}')
    return res.stdout


def noise_png(width, height, seed=7):
    """A poorly compressible PNG made with the standard library only."""
    data = bytearray()
    state = seed
    for _y in range(height):
        data.append(0)
        for _x in range(width * 3):
            state = (state * 1103515245 + 12345) & 0x7fffffff
            data.append((state >> 16) & 0xff)

    def chunk(kind, body):
        return (struct.pack('>I', len(body)) + kind + body
                + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff))

    head = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head)
            + chunk(b'IDAT', zlib.compress(bytes(data), 1)) + chunk(b'IEND', b''))


FORMULA_SERIES = [
    [{'name': 'Pow1', 'expr': 'x^2'}, {'name': 'Pow2', 'expr': 'x**3'},
     {'name': 'NegPow', 'expr': '-x^2'}, {'name': 'PowNeg', 'expr': '2^(-x)'},
     {'name': 'Nested', 'expr': '2^3^2'}, {'name': 'Unary', 'expr': '-(x-0.5)'},
     {'name': 'DoubleNeg', 'expr': '--x'},
     {'name': 'PowUnary', 'expr': '-2^2 + x'}],
    [{'name': 'Cond', 'expr': 'x > 0.5 ? x*2 : x/2'},
     {'name': 'Eq', 'expr': 'x == 0.5 ? 7 : 0'},
     {'name': 'Ne', 'expr': 'x != 0.5 ? 1 : 2'},
     {'name': 'Le', 'expr': 'x <= 0.5 ? 1 : 2'},
     {'name': 'Ge', 'expr': 'x >= 0.5 ? 3 : 4'},
     {'name': 'CompareArith', 'expr': '(x > 0.5) + (x > 0.8)'},
     {'name': 'NestedCond', 'expr': 'x < 0.2 ? 10 : x < 0.7 ? 20 : 30'},
     {'name': 'NanCond', 'expr': '(0/0) ? 1 : 2'}],
    [{'name': 'DivZero', 'expr': '1/(x-0.5)'}, {'name': 'ZeroZero', 'expr': '0/(x-0.5)'},
     {'name': 'RootGap', 'expr': 'sqrt(x-0.5)'}, {'name': 'Sqrt', 'expr': 'sqrt(x+0.1)'},
     {'name': 'Exp', 'expr': 'exp(x)'}, {'name': 'Log', 'expr': 'log(x+0.1)'},
     {'name': 'PowFn', 'expr': 'pow(x+0.2, 2)'}, {'name': 'Abs', 'expr': 'abs(x-0.5)'}],
    [{'name': 'Min', 'expr': 'min(x, 0.5, 0.25)'},
     {'name': 'Max', 'expr': 'max(x, 0.5, 0.75)'},
     {'name': 'Round', 'expr': 'round(x*3)'},
     {'name': 'Floor', 'expr': 'floor(x*3)'},
     {'name': 'Ceil', 'expr': 'ceil(x*3)'},
     {'name': 'Let1', 'expr': 'r*r + 1', 'let': {'r': 'x/2'}},
     {'name': 'Let2', 'expr': 'b - a', 'let': {'a': 'x + 1', 'b': 'a * 2'}},
     {'name': 'Fact', 'expr': '{{slope}}*x + {{base}}'},
     {'name': 'Tiny', 'expr': 'x/(x+0.05)'}],
]
FACT_FORMULAS = {'slope': {'value': 2.5}, 'base': {'value': 7}}
GAP_WORD = 'gap'


def formula_deck(lang, locale):
    slides = []
    for index, series in enumerate(FORMULA_SERIES):
        letters = 'abcdefghij'
        parts = ', '.join('{' + letters[i] + '}' for i in range(len(series)))
        x_cfg = {'label': 'x', 'min': 0, 'max': 1, 'start': 0, 'end': 1, 'step': 0.1}
        if index == 2:
            x_cfg['unit'] = 'kg'
        slides.append({
            'id': f'formula{index}', 'type': 'explore',
            'title': f'Formula set {index + 1}', 'caption': 'Value by x',
            'say': 'At {x}: ' + parts + '.', 'x': x_cfg, 'series': series,
        })
    return {
        'title': 'Formula rules', 'style': 'bureau', 'lang': lang, 'locale': locale,
        'words': {'chartNoValue': GAP_WORD},
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover'}] + slides}],
    }


def phone_deck(lang, locale, words=None):
    ar = lang == 'ar'
    title = 'عرض تجريبي' if ar else 'Pilot review'
    subtitle = 'ما تغيّر في فصل' if ar else 'What changed in one term'
    event = 'يوم الفريق' if ar else 'Team day'
    section_one = 'الجزء الأول' if ar else 'Part one'
    section_two = 'الجزء الثاني' if ar else 'Part two'
    number_show = '١٬٢٣٤' if ar else '1,234'
    unit = 'زائرًا' if ar else 'visitors'
    unit_short = 'دقيقة' if ar else 'min'
    hours = 'الساعة' if ar else 'hours'
    bt = 'بلا' if ar else 'No'
    votes = [
        {'id': 'vote-art', 'type': 'vote', 'title': 'أي وعاء؟' if ar else 'Which pot?',
         'options': [{'head': 'وعاء واسع' if ar else 'Wide bowl', 'art': 'dotpot'},
                     {'head': 'وعاء عميق' if ar else 'Deep pot', 'art': 'dotpot'}],
         'example': [15, 5], 'verdict': 'الواسع أفضل.' if ar else 'The wide one wins.'},
    ]
    deck = {
        'title': title, 'subtitle': subtitle, 'event': event,
        'names': ['ليلى منصور' if ar else 'Noor Haddad'],
        'style': 'bureau', 'lang': lang, 'dir': 'rtl' if ar else 'ltr',
        'locale': locale,
        'brand': {'logo': 'images/logo.svg', 'logo_alt': 'Mark',
                  'footer': 'شريط سفلي' if ar else 'Team footer',
                  'logo_everywhere': True},
        'sections': [
            {'title': section_one, 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': '٥ دقائق' if ar else '5 minutes',
                 'notes': 'Cover note'},
                {'id': 'points', 'type': 'points',
                 'title': 'ثلاث نقاط' if ar else 'Three points',
                 'items': [{'head': 'أولًا' if ar else 'First', 'text': 'نص' if ar else 'Text one'},
                           {'head': 'ثانيًا' if ar else 'Second', 'text': 'نص' if ar else 'Text two'},
                           {'head': 'كثير' if ar else 'Many', 'text': '{{plainnum}}'}]},
                {'id': 'num', 'type': 'number', 'title': 'العدد' if ar else 'The count',
                 'number': '{{num}}', 'unit': unit, 'text': 'في فصل واحد' if ar else 'in one term'},
                {'id': 'cmp', 'type': 'compare', 'title': 'قبل وبعد' if ar else 'Before and after',
                 'a': {'head': 'قبل' if ar else 'Before', 'value': '10',
                       'unit': unit_short, 'text': 'سطر' if ar else 'One line'},
                 'b': {'head': 'بعد' if ar else 'After', 'value': '20',
                       'unit': unit_short, 'text': 'سطر' if ar else 'One line'},
                 'verdict': 'تحسّن' if ar else 'Better now'},
                {'id': 'list', 'type': 'custom',
                 'title': 'أربع خطوات' if ar else 'Four steps',
                 'html': ('<ol><li>انقع</li><li>ازرع</li></ol>' if ar
                          else '<ol><li>Soak</li><li>Sow</li></ol>')},
            ] + votes + [
                {'id': 'line', 'type': 'chart', 'title': 'درجة الحرارة' if ar else 'Morning line',
                 'caption': 'قياس' if ar else 'Measure', 'xunit': hours,
                 'series': [{'name': 'الخط' if ar else 'Line', 'dots': True,
                             'points': [[6, 12], [8, 15], [10, 18], [12, 21],
                                        [14, 23], [16, 24]]}]},
                {'id': 'exp', 'type': 'explore', 'title': 'استكشاف' if ar else 'Explore',
                 'caption': 'قيمة' if ar else 'Value', 'say': 'عند {x}: {a} و {b}.' if ar
                 else 'At {x}: {a} and {b}.',
                 'x': {'label': 'المدخل' if ar else 'Input', 'min': 0, 'max': 5,
                       'start': 0.5, 'end': 4.5, 'step': 0.1, 'unit': 'كجم' if ar else 'kg'},
                 'series': [{'name': 'أول' if ar else 'First', 'expr': '10/(x+1)'},
                            {'name': 'ثان' if ar else 'Second', 'expr': '2*x + 1', 'unit': unit_short}]},
            ]},
            {'title': section_two, 'slides': [
                {'id': 'end', 'type': 'statement', 'text': 'النهاية' if ar else 'The end'},
                {'id': 'thanks', 'type': 'thanks',
                 'title': 'شكرًا لكم' if ar else 'Thank you',
                 'text': 'إلى اللقاء' if ar else 'See you soon.'},
            ]},
        ],
    }
    if ar:
        deck['words'] = {
            'readCopy': 'نسخة القراءة', 'readContents': 'المحتويات',
            'readShowSlides': 'اعرض كشرائح', 'readPage': 'صفحة القراءة',
            'readChartData': 'بيانات الرسم', 'readNotes': 'ملاحظات',
            'readBackup': 'احتياطي', 'readHandout': 'مذكرة',
            'readAnswer': 'إجابة', 'readVotes': 'أصوات', 'readQuote': 'اقتباس',
            'readPicture': 'صورة', 'readSlide': 'شريحة {n}', 'readSection': 'قسم',
            'readLabel': 'التسمية', 'readValue': 'القيمة', 'readSeries': 'السلسلة',
            'readTotal': 'المجموع', 'readTarget': 'الهدف', 'readMarker': 'العلامة',
            'readX': 'س', 'readSlides': 'الشرائح',
        }
        if words:
            deck['words'].update(words)
    return deck, {'num': {'value': 1234, 'show': number_show},
                  'plainnum': {'value': 182000}}


def rows_of_table(table_html):
    rows = []
    for tr in re.findall(r'<tr>(.*?)</tr>', table_html, re.S):
        cells = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', tr, re.S)
        rows.append([re.sub(r'\s+', ' ', _strip(c)).strip() for c in cells])
    return rows


def _strip(text):
    import html as html_module
    return html_module.unescape(re.sub(r'<[^>]+>', '', text))


def article_html(fallback, slide_id):
    match = re.search(
        r'<article[^>]*id="read-%s"[^>]*>(.*?)</article>' % re.escape(slide_id),
        fallback, re.S)
    assert match, f'article {slide_id} missing'
    return match.group(1)


class ShareFinalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.tmp = Path(tempfile.mkdtemp(prefix='slides-kit-final-share-'))

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
            cls.pw.stop()
        finally:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def open_page(self, html, width=1440, height=900, js=True, ready='readerReady'):
        ctx = self.browser.new_context(viewport={'width': width, 'height': height},
                                       java_script_enabled=js)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(Path(html).resolve().as_uri())
        if js and ready:
            page.wait_for_function(
                'document.documentElement.dataset.' + ready + ' === "1"', timeout=20000)
            page.wait_for_timeout(250)
        else:
            page.wait_for_timeout(300)
        return ctx, page, errors

    def sample_engine_formulas(self, finished, slide_ids):
        ctx, page, errors = self.open_page(finished, 1440, 900, ready='ready')
        try:
            data = page.evaluate('''async (ids) => {
              const out = {};
              for (let i = 0; i < KIT.L.length; i++) {
                const slide = KIT.L[i];
                if (ids.indexOf(slide.id) < 0) continue;
                KIT.show(i, {full: true, history: 'none'});
                await new Promise(r => setTimeout(r, 40));
                const el = KIT.els[i], part = KIT.parts[i];
                part.reset();
                const rows = [];
                const grab = () => {
                  const map = {};
                  el.querySelectorAll('.read .lv').forEach(b => {
                    b.classList.forEach(c => {
                      if (c.length === 2 && c.charAt(0) === 'l') map[c.charAt(1)] = b.textContent;
                    });
                  });
                  map.say = (el.querySelector('.read') || {}).textContent || '';
                  return map;
                };
                for (let k = 0; k <= 10; k++) {
                  rows.push(grab());
                  if (k < 10) part.nudge(1);
                }
                out[slide.id] = rows;
              }
              return out;
            }''', slide_ids)
            self.assertEqual(errors, [])
            return data
        finally:
            ctx.close()

    def reading_tables(self, share, slide_ids):
        ctx, page, errors = self.open_page(share, 1280, 900)
        try:
            data = page.evaluate('''(ids) => {
              const out = {};
              ids.forEach(id => {
                const art = document.getElementById('read-' + id);
                const table = art ? art.querySelector('.read-chart-data table') : null;
                out[id] = table ? [...table.querySelectorAll('tr')].map(tr =>
                  [...tr.children].map(c => c.textContent.trim())) : null;
              });
              return out;
            }''', slide_ids)
            self.assertEqual(errors, [])
            return data
        finally:
            ctx.close()

    def test_formulas_match_engine_numbers_and_both_tables(self):
        langs = {'en': 'en-US', 'de': 'de-DE', 'ar': 'ar-EG'}
        for lang, locale in langs.items():
            with self.subTest(lang=lang):
                folder = self.tmp / f'formulas-{lang}'
                write_folder(folder, formula_deck(lang, locale), FACT_FORMULAS)
                finished = self.tmp / f'formulas-{lang}.html'
                share = self.tmp / f'formulas-{lang}-share.html'
                run_script(BUILD, folder, '-o', finished)
                run_script(SHARE, folder, '-o', share)
                deck = formula_deck(lang, locale)
                slides = deck['sections'][0]['slides'][1:]
                ids = [s['id'] for s in slides]
                engine = self.sample_engine_formulas(finished, ids)
                text = share.read_text(encoding='utf-8')
                fallback = text.split('<noscript id="read-fallback"')[1].split('</noscript>')[0]
                reading = self.reading_tables(share, ids)
                for index, slide in enumerate(slides):
                    sid = slide['id']
                    setup = reader._explore_setup(slide, FACT_FORMULAS, locale)
                    x_unit = 'kg' if index == 2 else ''
                    places = max(reader._decimals_of(slide['x']['min']),
                                 reader._decimals_of(setup['step']))
                    for k in range(11):
                        x = float(f'{setup["lo"] + k * setup["step"]:.{min(places, 12)}f}')
                        row = engine[sid][k]
                        want_x = reader._format_number(
                            x, setup['x_dec'], unit=x_unit, locale=locale)
                        self.assertEqual(row['x'], want_x,
                                         f'{lang} {sid} step {k} x label')
                        for i, series in enumerate(slide['series']):
                            letter = chr(97 + i)
                            value = reader._formula_value(series, x, FACT_FORMULAS)
                            if value is None:
                                self.assertEqual(row[letter], GAP_WORD,
                                                 f'{lang} {sid} step {k} {letter}')
                                continue
                            decimals, auto = reader._explore_decimals(
                                slide, series, setup, FACT_FORMULAS, locale)
                            want = reader._explore_value_text(
                                series, value, decimals, auto, FACT_FORMULAS, locale)
                            self.assertEqual(row[letter], want,
                                             f'{lang} {sid} step {k} {letter}')
                    body = article_html(fallback, sid)
                    table = re.search(r'<table>(.*?)</table>', body, re.S).group(1)
                    fallback_rows = rows_of_table(table)
                    self.assertEqual(fallback_rows[0],
                                     ['x'] + [s['name'] for s in slide['series']],
                                     f'{lang} {sid} table head')
                    self.assertIsNotNone(reading[sid], f'{lang} {sid} reading table')
                    self.assertEqual(reading[sid], fallback_rows,
                                     f'{lang} {sid} reading and fallback tables differ')
                    for k, row in enumerate(fallback_rows[1:]):
                        x_table = setup['lo'] + (setup['hi'] - setup['lo']) * k / 10
                        want_x = reader._format_number(
                            x_table, setup['x_dec'], unit=x_unit, locale=locale)
                        self.assertEqual(row[0], want_x, f'{lang} {sid} table x {k}')
                        self.assertEqual(row[0], engine[sid][k]['x'],
                                         f'{lang} {sid} table x vs engine {k}')
                        for i, series in enumerate(slide['series']):
                            value = reader._formula_value(series, x_table, FACT_FORMULAS)
                            if value is None:
                                self.assertEqual(row[1 + i], '',
                                                 f'{lang} {sid} table gap {k}')
                                continue
                            decimals, auto = reader._explore_decimals(
                                slide, series, setup, FACT_FORMULAS, locale)
                            want = reader._explore_value_text(
                                series, value, decimals, auto, FACT_FORMULAS, locale)
                            self.assertEqual(row[1 + i], want,
                                             f'{lang} {sid} table {k} col {i}')
                            self.assertEqual(row[1 + i], engine[sid][k][chr(97 + i)],
                                             f'{lang} {sid} table vs engine {k} {i}')
                    say = re.search(r'<p dir="auto">(.*?)</p>', body, re.S).group(1)
                    say = re.sub(r'\s+', ' ', _strip(say)).strip()
                    engine_say = re.sub(r'\s+', ' ', engine[sid][10]['say']).strip()
                    self.assertEqual(say, engine_say, f'{lang} {sid} say text')

    def test_widths_styles_languages_reading_print_and_no_js(self):
        for lang, locale in (('en', 'en-US'), ('ar', 'ar-EG')):
            deck, facts = phone_deck(lang, locale)
            folder = self.tmp / f'phone-{lang}'
            files = {'images/logo.svg': LOGO_SVG, 'custom.js': DOT_ART}
            write_folder(folder, deck, facts, files)
            for style in STYLES:
                with self.subTest(lang=lang, style=style):
                    out = self.tmp / f'phone-{lang}-{style}.html'
                    run_script(SHARE, folder, '--style', style, '-o', out)
                    ctx, page, errors = self.open_page(out, 1366, 900)
                    try:
                        for width in (1366, 768, 390, 360):
                            page.set_viewport_size({'width': width, 'height': 900})
                            page.wait_for_timeout(280)
                            info = page.evaluate(self.READING_PROBE, width)
                            self.assertEqual(errors, [], f'{lang} {style} {width}')
                            self.assertEqual(info['issues'], [],
                                             f'{lang} {style} {width}: {info["issues"]}')
                        page.emulate_media(media='print')
                        page.wait_for_timeout(150)
                        print_info = page.evaluate('''() => {
                          const top = document.querySelector('.reader-top');
                          const cover = document.querySelector('.read-article .slide.t-cover');
                          const title = cover ? cover.querySelector('.read-dup-title') : null;
                          const frame = document.querySelector('.read-slide-frame');
                          return {
                            top: top ? getComputedStyle(top).display : '',
                            title: title ? getComputedStyle(title).display : '',
                            titleBox: title ? title.getBoundingClientRect().height : 0,
                            frame: frame ? frame.getBoundingClientRect().height : 0,
                            brand: (() => { const b = document.querySelector('.reader-brand');
                              return b ? getComputedStyle(b).display : ''; })(),
                          };
                        }''')
                        self.assertEqual(print_info['top'], 'none', f'{lang} {style} print')
                        self.assertNotEqual(print_info['title'], 'none',
                                            f'{lang} {style} print cover title')
                        self.assertGreater(print_info['titleBox'], 0, f'{lang} {style} print')
                        self.assertGreater(print_info['frame'], 50, f'{lang} {style} print')
                        self.assertEqual(print_info['brand'], 'none', f'{lang} {style} print')
                    finally:
                        ctx.close()

                    plain_deck = {k: v for k, v in deck.items() if k != 'brand'}
                    plain_folder = self.tmp / f'plain-{lang}'
                    if not plain_folder.exists():
                        write_folder(plain_folder, plain_deck, facts,
                                     {'custom.js': DOT_ART})
                    plain_out = self.tmp / f'plain-{lang}-{style}.html'
                    run_script(SHARE, plain_folder, '--style', style, '-o', plain_out)
                    ctx, page, errors = self.open_page(plain_out, 390, 844)
                    try:
                        for width in (390, 360):
                            page.set_viewport_size({'width': width, 'height': 900})
                            page.wait_for_timeout(280)
                            info = page.evaluate(self.READING_PROBE,
                                                 {'width': width, 'brand': False})
                            self.assertEqual(errors, [], f'{lang} {style} {width} plain')
                            self.assertEqual(
                                info['issues'], [],
                                f'{lang} {style} {width} plain: {info["issues"]}')
                    finally:
                        ctx.close()

                    ctx, page, errors = self.open_page(out, 1366, 900, js=False)
                    try:
                        for width in (1366, 768, 390, 360):
                            page.set_viewport_size({'width': width, 'height': 900})
                            page.wait_for_timeout(120)
                            info = page.evaluate(self.NOJS_PROBE)
                            self.assertEqual(errors, [], f'{lang} {style} {width} nojs')
                            self.assertEqual(info['issues'], [],
                                             f'{lang} {style} {width} nojs: {info["issues"]}')
                        page.emulate_media(media='print')
                        page.wait_for_timeout(120)
                        pinfo = page.evaluate('''() => {
                          const slide = document.querySelector('.read-fallback-slide');
                          const title = slide ? slide.querySelector('.read-dup-title') : null;
                          const frame = slide ? slide.getBoundingClientRect().height : 0;
                          const top = document.querySelector('.reader-top');
                          return {
                            title: title ? getComputedStyle(title).display : '',
                            titleBox: title ? title.getBoundingClientRect().height : 0,
                            frame,
                            top: top ? getComputedStyle(top).display : '',
                          };
                        }''')
                        self.assertEqual(pinfo['top'], 'none', f'{lang} {style} print nojs')
                        self.assertNotEqual(pinfo['title'], 'none',
                                            f'{lang} {style} print nojs cover title')
                        self.assertGreater(pinfo['titleBox'], 0, f'{lang} {style} nojs print')
                        self.assertGreater(pinfo['frame'], 20, f'{lang} {style} nojs print')
                    finally:
                        ctx.close()

    READING_PROBE = r'''(opts) => {
      const out = {issues: []};
      const add = msg => out.issues.push(msg);
      const width = typeof opts === 'number' ? opts : opts.width;
      const expectBrand = typeof opts === 'object' && opts.brand !== undefined ? opts.brand : true;
      if (document.documentElement.scrollWidth > document.documentElement.clientWidth)
        add('horizontal overflow');
      const arts = [...document.querySelectorAll('.read-article')];
      const phone = width <= 640;
      // headings and repeated text
      const heads = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')]
        .filter(h => getComputedStyle(h).display !== 'none');
      if (heads.length && heads[0].tagName !== 'H1') add('first heading not H1');
      if (heads.filter(h => h.tagName === 'H1').length !== 1) add('H1 count');
      let prev = 0;
      for (const h of heads) {
        const lvl = +h.tagName[1];
        if (lvl > prev + 1) add('heading jump to ' + h.tagName);
        prev = lvl;
      }
      const bodyText = document.body.innerText;
      const title = document.querySelector('.reader-title').innerText.trim();
      const sub = document.querySelector('.reader-sub');
      const titleCount = bodyText.split(title).length - 1;
      if (titleCount !== 1) add('title visible ' + titleCount + ' times');
      if (sub) {
        const st = sub.innerText.trim();
        const n = bodyText.split(st).length - 1;
        if (n !== 1) add('subtitle visible ' + n + ' times');
      }
      const cover = document.querySelector('.read-article .slide.t-cover');
      if (!cover) add('cover card missing');
      else {
        if (cover.querySelector('.read-dup-title') &&
            getComputedStyle(cover.querySelector('.read-dup-title')).display !== 'none')
          add('cover repeated title visible');
        if (!cover.innerText.includes('Team day') && !cover.innerText.includes('يوم الفريق'))
          add('cover event missing');
        if (!cover.innerText.includes('Noor Haddad') && !cover.innerText.includes('ليلى منصور'))
          add('cover names missing');
      }
      const nx = [...document.querySelectorAll('.t-section .nx')]
        .filter(e => e.getClientRects().length && getComputedStyle(e).display !== 'none');
      if (nx.length) add('Next visible in section cards');
      // number / compare unit space
      const big = document.querySelector('.read-article .slide .one .big');
      if (big) {
        const txt = big.textContent;
        if (!/[\d٠-٩]\s+\S/.test(txt)) add('no real space in number slide: ' + txt);
      }
      const val = document.querySelector('.read-article .slide .val');
      if (val) {
        const txt = val.textContent;
        if (!/[\d٠-٩]\s+\S/.test(txt)) add('no real space in compare slide: ' + txt);
      }
      // brand footer
      const corners = [...document.querySelectorAll('.brand-corner')]
        .filter(e => e.getClientRects().length && getComputedStyle(e).display !== 'none');
      const brand = document.querySelector('.reader-brand');
      if (phone) {
        if (corners.length) add('brand corner visible on phone');
        if (expectBrand) {
          if (!brand || getComputedStyle(brand).display === 'none') add('reader brand missing');
          else {
            if (!brand.innerText.trim()) add('reader brand empty');
            if (brand.querySelectorAll('img').length !== 1) add('reader brand logo count');
          }
        }
      } else if (brand && getComputedStyle(brand).display !== 'none') {
        add('reader brand shown on wide screen');
      }
      if (!phone && expectBrand) {
        const logo = document.querySelector('.read-article .brand-logo img');
        if (!logo || !(logo.getAttribute('src') || '').startsWith('data:image/') ||
            !logo.naturalWidth) add('slide brand logo missing');
      }
      if (phone) {
        const AR = document.documentElement.lang === 'ar';
        const expected = AR ? {
          event: 'يوم الفريق', plain: '١٨٢٬٠٠٠', lineUnit: 'الساعة', expUnit: 'كجم'
        } : {
          event: 'Team day', plain: '182,000', lineUnit: 'hours', expUnit: 'kg'
        };
        for (const item of [
            ['cover', '.read-article .slide.t-cover', ['logo', 'event', 'names', 'drawing']],
            ['thanks', '.read-article .slide.t-thanks',
             ['logo', 'event', 'title', 'message', 'names', 'drawing']]]) {
          const name = item[0], want = item[2];
          const sl = document.querySelector(item[1]);
          if (!sl) { add(name + ' card missing'); continue; }
          const cs = getComputedStyle(sl);
          if (cs.display !== 'flex') add(name + ' not a flex block: ' + cs.display);
          if (cs.flexDirection !== 'column') add(name + ' not a column');
          if (cs.gridTemplateColumns !== 'none') add(name + ' keeps grid columns');
          const padL = parseFloat(cs.paddingLeft), padR = parseFloat(cs.paddingRight);
          if (padL > 24 || padR > 24) add(name + ' large padding ' + padL + '/' + padR);
          const sr = sl.getBoundingClientRect();
          const rtl = getComputedStyle(sl).direction === 'rtl';
          const startX = rtl ? sr.right - padR : sr.left + padL;
          const nearStart = r => rtl ? Math.abs(r.right - startX) <= 3
                                     : Math.abs(r.left - startX) <= 3;
          const top = sl.querySelector('.top');
          if (top && getComputedStyle(top).display !== 'none') {
            const tr = top.getBoundingClientRect();
            if (parseFloat(getComputedStyle(top).fontSize) > 16)
              add(name + ' event line large');
            for (const sp of top.querySelectorAll('span')) {
              if (parseFloat(getComputedStyle(sp).fontSize) > 16)
                add(name + ' event text large');
            }
            if (!nearStart(tr)) add(name + ' event line not at start side');
            if (name === 'thanks' && top.innerText.split(expected.event).length - 1 !== 1)
              add(name + ' event line count');
          }
          const visKids = [...sl.children].filter(c => {
            const st = getComputedStyle(c);
            const r = c.getBoundingClientRect();
            return st.display !== 'none' && st.visibility !== 'hidden' && r.height > 0;
          });
          const kindOf = c => {
            if (c.classList.contains('brand-logo')) return 'logo';
            if (c.classList.contains('top')) return 'event';
            if (c.classList.contains('sub')) return 'message';
            if (c.classList.contains('names')) return 'names';
            if (c.classList.contains('art')) return 'drawing';
            if (c.matches('h1, h2, h3, .read-h1')) return 'title';
            return 'other';
          };
          const ordered = visKids.slice().sort((a, b) => {
            const oa = parseFloat(getComputedStyle(a).order) || 0;
            const ob = parseFloat(getComputedStyle(b).order) || 0;
            if (oa !== ob) return oa - ob;
            return visKids.indexOf(a) - visKids.indexOf(b);
          }).map(kindOf);
          const wantHere = want.filter(k => {
            if (k === 'drawing') return ordered.includes('drawing');
            if (k === 'logo') return ordered.includes('logo');
            return true;
          });
          if (ordered.join(',') !== wantHere.join(','))
            add(name + ' order ' + ordered.join(','));
          for (const c of visKids) {
            if (c.classList.contains('art')) continue;
            if (!nearStart(c.getBoundingClientRect()))
              add(name + ' ' + kindOf(c) + ' wrong side');
          }
          const logo = sl.querySelector('.brand-logo');
          if (logo && getComputedStyle(logo).display !== 'none') {
            const lr = logo.getBoundingClientRect();
            const img = logo.querySelector('img');
            if (!img || !img.naturalWidth) add(name + ' logo missing');
            else {
              const ir = img.getBoundingClientRect();
              if (ir.top < lr.top - 1 || ir.bottom > lr.bottom + 1)
                add(name + ' logo image outside its box');
            }
          }
        }
        for (const art of arts) {
          const list = art.querySelector('.slide.t-custom .cus ol, .slide.t-custom .cus ul');
          if (!list) continue;
          if (getComputedStyle(list).listStyleType === 'none')
            add('custom list markers removed');
          if (parseFloat(getComputedStyle(list).paddingInlineStart) < 10)
            add('custom list has no indent');
          if (list.querySelectorAll('li').length < 2) add('custom list items missing');
        }
        const pts = document.querySelector('.read-article .slide.t-points');
        if (pts && !pts.innerText.replace(/\u00ad/g, '').includes(expected.plain))
          add('grouped number missing from points');
        // votes
        for (const art of arts) {
          const s = art.querySelector('.slide');
          if (!s || !s.classList.contains('t-vote')) continue;
          const cards = [...s.querySelectorAll('.vo')].map(c => c.getBoundingClientRect());
          for (let i = 0; i + 1 < cards.length; i++)
            if (cards[i].bottom > cards[i + 1].top + 0.5) add('vote cards overlap');
          for (const vo of s.querySelectorAll('.vo')) {
            const cs = getComputedStyle(vo);
            if (parseFloat(cs.outlineWidth) > 0 && parseFloat(cs.outlineOffset) > 0)
              add('winner outline outside card');
            const boxes = [];
            const push = name => {
              const el = vo.querySelector(name);
              if (!el) return;
              const st = getComputedStyle(el);
              const r = el.getBoundingClientRect();
              if (st.display === 'none' || st.visibility === 'hidden' || !r.height || !r.width)
                return;
              boxes.push({name, r, el});
            };
            push('.read-h3'); push('.vwin'); push('.va'); push('.bar'); push('.bar b');
            for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
              const a = boxes[i].r, b = boxes[j].r;
              if (a.left < b.right - 0.5 && b.left < a.right - 0.5 &&
                  a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5)
                add('vote parts overlap ' + boxes[i].name + '/' + boxes[j].name);
            }
            const badge = vo.querySelector('.vwin');
            if (badge && badge.getClientRects().length) {
              if (parseFloat(getComputedStyle(badge).fontSize) > 20) add('badge too large');
            }
            const pct = vo.querySelector('.bar b');
            if (pct && parseFloat(getComputedStyle(pct).fontSize) > 20) add('pct too large');
            const title = vo.querySelector('.read-h3');
            if (title && parseFloat(getComputedStyle(title).fontSize) > 22) add('vote title large');
            const va = vo.querySelector('.va');
            const bar = vo.querySelector('.bar');
            if (va && getComputedStyle(va).display !== 'none' && bar) {
              const ar = va.getBoundingClientRect(), br = bar.getBoundingClientRect();
              if (ar.height > 20 && br.top < ar.bottom - 0.5) add('bar through drawing');
            }
          }
          const note = s.querySelector('.verdict .vnote');
          if (note && getComputedStyle(note).display !== 'none' &&
              parseFloat(getComputedStyle(note).fontSize) > 18) add('example label too large');
          if (note && note.getBoundingClientRect().width > s.getBoundingClientRect().width + 1)
            add('example label overflows');
        }
        // charts
        for (const art of arts) {
          const s = art.querySelector('.slide');
          if (!s || (!s.classList.contains('t-chart') && !s.classList.contains('t-explore')))
            continue;
          const svg = s.querySelector('.cht');
          if (!svg) continue;
          const sr = svg.getBoundingClientRect();
          if (sr.width > s.getBoundingClientRect().width + 1) add('chart wider than slide');
          for (const p of svg.querySelectorAll('path.dr')) {
            const sw = parseFloat(getComputedStyle(p).strokeWidth);
            if (!(sw > 0) || sw > 5.01) add('chart line width ' + sw);
          }
          const texts = [...svg.querySelectorAll('text')].filter(t => t.textContent.trim())
            .map(t => ({text: t.textContent, r: t.getBoundingClientRect()}))
            .filter(t => t.r.width > 0 && t.r.height > 0);
          const unit = s.id === 'line' ? expected.lineUnit : expected.expUnit;
          const units = texts.filter(t => t.text.trim() === unit);
          if (units.length !== 1) add('x unit count ' + units.length + ' for ' + s.id);
          for (const t of texts) {
            if (/\d[.,٫]\d{3,}/.test(t.text)) add('long decimal tick ' + t.text);
            if (/[0-9٠-٩]/.test(t.text) && t.text.includes(unit))
              add('unit repeated on tick ' + t.text);
          }
          const bottom = texts.filter(t => t.r.top > sr.top + sr.height * 0.68);
          for (let i = 0; i < bottom.length; i++)
            for (let j = i + 1; j < bottom.length; j++) {
              const a = bottom[i].r, b = bottom[j].r;
              if (a.left < b.right - 1 && b.left < a.right - 1 &&
                  a.top < b.bottom - 2.5 && b.top < a.bottom - 2.5)
                add('x tick overlap ' + bottom[i].text + ' / ' + bottom[j].text);
            }
        }
      }
      return out;
    }'''

    NOJS_PROBE = r'''() => {
      const out = {issues: []};
      const add = msg => out.issues.push(msg);
      if (document.documentElement.scrollWidth > document.documentElement.clientWidth)
        add('horizontal overflow');
      const fb = document.getElementById('read-fallback');
      if (!fb || getComputedStyle(fb).display === 'none') add('fallback hidden');
      const arts = [...document.querySelectorAll('.read-fallback-slide')];
      if (arts.length < 5) add('few fallback articles ' + arts.length);
      document.querySelectorAll('.read-fallback details').forEach(d => { d.open = true; });
      for (const t of document.querySelectorAll('.read-fallback table')) {
        const r = t.getBoundingClientRect();
        if (r.width && (r.right > innerWidth + 1 || r.left < -1)) add('table overflow');
      }
      const heads = [...document.querySelectorAll('h1,h2,h3')]
        .filter(h => getComputedStyle(h).display !== 'none');
      if (!heads.length || heads[0].tagName !== 'H1') add('first heading not H1');
      if (heads.filter(h => h.tagName === 'H1').length !== 1) add('H1 count');
      let prev = 0;
      for (const h of heads) {
        const lvl = +h.tagName[1];
        if (lvl > prev + 1) add('heading jump to ' + h.tagName);
        prev = lvl;
      }
      const title = document.querySelector('.reader-title').innerText.trim();
      const bodyText = document.body.innerText;
      if (bodyText.split(title).length - 1 !== 1) add('title visible twice');
      const cover = document.querySelector('.read-fallback-slide[data-type="cover"]');
      if (!cover) add('no cover article');
      else {
        if (!cover.innerText.includes('Team day') && !cover.innerText.includes('يوم الفريق'))
          add('cover event missing');
        if (!cover.innerText.includes('Noor Haddad') && !cover.innerText.includes('ليلى منصور'))
          add('cover names missing');
        if (cover.innerText.includes(title)) add('cover repeats title');
      }
      if (/التالي|>Next</.test(bodyText)) add('Next word in reading copy');
      const nx = [...document.querySelectorAll('.t-section .nx')]
        .filter(e => e.getClientRects().length && getComputedStyle(e).display !== 'none');
      if (nx.length) add('Next visible in section cards');
      const big = document.querySelector('.read-fallback .read-number');
      if (big && !/[\d٠-٩]\s+\S/.test(big.textContent)) add('number unit glued');
      const AR = document.documentElement.lang === 'ar';
      const plain = AR ? '١٨٢٬٠٠٠' : '182,000';
      const fbText = fb.innerText;
      if (!fbText.includes(plain)) add('fallback grouped number missing');
      if (fbText.includes('182000')) add('fallback raw number shown');
      const flist = document.querySelector('.read-fallback .read-custom ol, '
        + '.read-fallback .read-custom ul');
      if (flist && getComputedStyle(flist).listStyleType === 'none')
        add('fallback custom list markers removed');
      return out;
    }'''

    def test_arabic_deck_with_latin_digits_in_share_copy(self):
        for extra in ({'digits': 'latin'}, {'locale': 'ar-EG', 'digits': 'latin'}):
            with self.subTest(extra=extra):
                deck = {
                    'title': 'تجربة', 'lang': 'ar', 'dir': 'rtl', 'style': 'bureau',
                    'sections': [{'title': 'الأول', 'slides': [
                        {'id': 'cover', 'type': 'cover'},
                        {'id': 'words', 'type': 'statement', 'text': 'العدد {{v}}.'},
                        {'id': 'num', 'type': 'number', 'title': 'رقم',
                         'number': '{{v}}', 'unit': ''},
                    ]}],
                }
                deck.update(extra)
                folder = self.tmp / ('latin-' + '-'.join(sorted(extra)))
                write_folder(folder, deck, {'v': {'value': 12345.6}})
                out = self.tmp / ('latin-' + '-'.join(sorted(extra)) + '.html')
                run_script(SHARE, folder, '-o', out)
                text = out.read_text(encoding='utf-8')
                fallback = text.split('<noscript id="read-fallback"')[1].split('</noscript>')[0]
                self.assertIn('12,345.6', fallback)
                self.assertIsNone(re.search(r'[٠-٩]', fallback))
                ctx, page, errors = self.open_page(out, 390, 844, js=False)
                try:
                    body = page.inner_text('body')
                    self.assertIn('12,345.6', body)
                    self.assertIsNone(re.search(r'[٠-٩]', body))
                    self.assertEqual(errors, [])
                finally:
                    ctx.close()
                ctx, page, errors = self.open_page(out, 390, 844)
                try:
                    words = page.inner_text('#read-words')
                    self.assertIn('12,345.6', words)
                    num = page.inner_text('#read-num')
                    self.assertIn('12,345.6', num)
                    self.assertEqual(errors, [])
                finally:
                    ctx.close()

    def test_share_copy_with_photo_is_not_larger_than_the_deck(self):
        png = noise_png(800, 600)
        self.assertGreater(len(png), 500000)
        deck = {
            'title': 'Noisy photo deck', 'style': 'bureau', 'lang': 'en',
            'locale': 'en-US',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'pic', 'type': 'picture', 'title': 'Photo', 'say': 'Look',
                 'image': 'images/photo.png', 'image_alt': 'Noise'},
            ]}],
        }
        folder = self.tmp / 'noisy'
        write_folder(folder, deck, files={'images/photo.png': png})
        built = self.tmp / 'noisy.html'
        out = self.tmp / 'noisy-share.html'
        run_script(BUILD, folder, '-o', built)
        run_script(SHARE, folder, '-o', out)
        built_size = built.stat().st_size
        share_size = out.stat().st_size
        self.assertLessEqual(share_size, built_size * 1.10,
                             f'share {share_size} vs deck {built_size}')
        self.assertLess(share_size - built_size, 80000,
                        'the share copy adds only the reader code, not a photo copy')
        text = out.read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'data:image/[a-z0-9+.-]+;base64,', text)), 1)
        ctx, page, errors = self.open_page(out, 1366, 900)
        try:
            src = page.evaluate('''() => {
              const img = document.querySelector('.read-article .slide.t-picture img.photo');
              return img ? {src: img.getAttribute('src'), w: img.naturalWidth} : null;
            }''')
            self.assertIsNotNone(src)
            self.assertTrue(src['src'].startswith('data:image/'))
            self.assertGreater(src['w'], 0)
            self.assertEqual(errors, [])
        finally:
            ctx.close()
        ctx, page, errors = self.open_page(out, 390, 844, js=False)
        try:
            pix = page.evaluate('''() => {
              const img = document.querySelector('.read-figure');
              return img ? {w: img.naturalWidth, box: img.getBoundingClientRect().width} : null;
            }''')
            self.assertIsNotNone(pix)
            self.assertGreater(pix['w'], 0)
            self.assertGreater(pix['box'], 50)
            self.assertEqual(errors, [])
        finally:
            ctx.close()


if __name__ == '__main__':
    unittest.main()
