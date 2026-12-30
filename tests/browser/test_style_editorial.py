"""Browser checks for the editorial style: tokens, brand colour, charts, cues, RTL."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]

BRANDS = {
    'purple': ('#7B2CBF', '#5A1E8F', '#D9C2FF', '#FFFFFF'),
    'yellow': ('#F4D35E', '#6B4E00', '#F4D35E', '#1A1300'),
    'green': ('#0A6E5C', '#064B3F', '#7FE3CC', '#FFFFFF'),
}

ART = """KIT_ART.a = (w, h) => `<svg viewBox="0 0 400 200" width="${w}" height="${h}"`
  + ` preserveAspectRatio="xMidYMid meet"><rect x="20" y="20" width="140"`
  + ` height="160" fill="var(--gr)"/><rect x="220" y="20" width="140"`
  + ` height="160" fill="var(--hi)"/></svg>`;
KIT_ART.b = (w, h) => `<svg viewBox="0 0 400 200" width="${w}" height="${h}"`
  + ` preserveAspectRatio="xMidYMid meet"><rect x="40" y="40" width="320"`
  + ` height="120" fill="var(--g14)"/></svg>`;
"""


def deck_main():
    line = lambda points, **extra: {'points': points, **extra}
    return {
        'title': 'Editorial test deck', 'subtitle': 'One short line', 'style': 'editorial',
        'event': 'Coastal transport conference, autumn session',
        'lang': 'en', 'names': ['Alex Morgan'],
        'sections': [
            {'title': 'One', 'speaker': 'Alex Morgan', 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'Eighteen minutes',
                 'notes': 'Notes.'},
                {'id': 'v2', 'type': 'vote', 'title': 'Which queue would you join?',
                 'options': [{'head': 'Three lines', 'art': 'a'},
                             {'head': 'One shared line', 'art': 'b'}],
                 'example': [7, 3], 'verdict': 'Most people pick three lines.', 'notes': 'Notes.'},
                {'id': 'v3', 'type': 'vote', 'title': 'Which of these three would you cut?',
                 'options': ['Alpha', 'Beta', 'Gamma'], 'example': [5, 9, 6],
                 'verdict': 'Most people protect the weekend.', 'notes': 'Notes.'},
                {'id': 'v4a', 'type': 'vote', 'title': 'Which stop should come first?',
                 'options': [{'head': 'Harbour', 'art': 'a'},
                             {'head': 'Market', 'art': 'b'},
                             {'head': 'School', 'art': 'a'},
                             {'head': 'Clinic', 'art': 'b'}],
                 'example': [9, 7, 4, 2], 'verdict': 'The harbour comes first.',
                 'notes': 'Notes.'},
                {'id': 'v0', 'type': 'vote', 'title': 'Which colour should win?',
                 'options': ['Green', 'Amber'], 'verdict': 'Nobody voted.',
                 'notes': 'Notes.'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'What makes a shared line faster?',
                 'options': ['Staff speed', 'No idle counter', 'Fewer customers', 'Shorter jobs'],
                 'answer': 1, 'seconds': 15, 'why': 'The work is the same.', 'notes': 'Notes.'},
                {'id': 'number', 'type': 'number', 'title': 'Hours saved', 'number': '136',
                 'unit': 'hours', 'text': 'of customer time saved.', 'notes': 'Notes.'},
                {'id': 'compare', 'type': 'compare', 'title': 'Sharing cuts the wait',
                 'a': {'head': 'Three lines', 'value': '27', 'unit': 'min', 'text': 'Wait'},
                 'b': {'head': 'One line', 'value': '8', 'unit': 'min', 'text': 'Wait'},
                 'verdict': 'Nobody works faster.', 'notes': 'Notes.'},
                {'id': 'statement', 'type': 'statement',
                 'text': "Don't add a counter. Remove two lines.", 'sub': 'Same staff.',
                 'notes': 'Notes.'},
                {'id': 'compare_a', 'type': 'compare', 'hi': 'a',
                 'title': 'Sharing raises the wait',
                 'a': {'head': 'One line', 'value': '8', 'unit': 'min', 'text': 'Wait'},
                 'b': {'head': 'Three lines', 'value': '27', 'unit': 'min', 'text': 'Wait'},
                 'verdict': 'The other side is quiet.', 'notes': 'Notes.'},
            ]},
            {'title': 'Two', 'speaker': 'Sam Okafor', 'slides': [
                {'id': 'l4', 'type': 'chart', 'title': 'Four lines, no highlight',
                 'caption': 'Index, one year', 'notes': 'Notes.', 'series': [
                     line([[1, 80], [2, 74], [3, 66], [4, 58]], name='Fuel'),
                     line([[1, 60], [2, 61], [3, 60], [4, 58]], name='Wages'),
                     line([[1, 20], [2, 25], [3, 18], [4, 14]], name='Repairs'),
                     line([[1, 40], [2, 42], [3, 44], [4, 45]], name='Rent')]},
                {'id': 'l3', 'type': 'chart', 'title': 'Three lines, no highlight',
                 'caption': 'Index, one year', 'notes': 'Notes.', 'series': [
                     line([[1, 80], [2, 74], [3, 66]], name='Fuel'),
                     line([[1, 60], [2, 61], [3, 60]], name='Wages'),
                     line([[1, 20], [2, 25], [3, 18]], name='Repairs')]},
                {'id': 'lhi', 'type': 'chart', 'title': 'One line highlighted',
                 'caption': 'Index, one year', 'notes': 'Notes.', 'series': [
                     line([[1, 80], [2, 74], [3, 66]], name='Fuel'),
                     line([[1, 60], [2, 61], [3, 60]], name='Wages', hi=True),
                     line([[1, 20], [2, 25], [3, 18]], name='Repairs'),
                     line([[1, 40], [2, 42], [3, 44]], name='Rent')]},
                {'id': 'bhi', 'type': 'chart', 'title': 'Bars highlighted', 'caption': 'Minutes',
                 'notes': 'Notes.', 'data': [
                     {'label': 'One', 'value': 27}, {'label': 'Two', 'value': 13},
                     {'label': 'Three', 'value': 8, 'hi': True}]},
                {'id': 'explore', 'type': 'explore', 'title': 'Explore the gap',
                 'caption': 'Minutes', 'notes': 'Notes.',
                 'x': {'label': 'Busy', 'min': 50, 'max': 95, 'start': 55, 'end': 90,
                       'step': 1, 'unit': '%'},
                 'series': [
                     {'name': 'Three lines', 'expr': '3*(x/100)/(1-x/100)'},
                     {'name': 'One line', 'hi': True,
                      'expr': '(()=>{const r=x/100,a=3*r,l=a*a*a/6/(1-r);'
                              'return 3*(l/(1+a+a*a/2+l))/(3*(1-r))})()'}],
                 'say': 'At {x}% busy, three lines cost {a} minutes and one line {b}.'},
                {'id': 'points', 'type': 'points', 'title': 'Three reasons', 'notes': 'Notes.',
                 'items': [
                     {'icon': 'users', 'head': 'Fair', 'text': 'First to arrive first served.'},
                     {'icon': 'clock', 'head': 'Fast', 'text': 'No idle counter.'},
                     {'icon': 'scale', 'head': 'Calm', 'text': 'No bad luck.'}]},
                {'id': 'steps', 'type': 'steps', 'title': 'Three steps', 'notes': 'Notes.',
                 'items': [
                     {'when': '1', 'head': 'Ask', 'text': 'Talk to crews.'},
                     {'when': '2', 'head': 'Try', 'text': 'Two depots.'},
                     {'when': '3', 'head': 'Decide', 'text': 'Keep what works.'}]},
                {'id': 'code', 'type': 'code', 'title': 'Loop', 'language': 'python',
                 'lines': [2],
                 'code': 'def total(a, b):\n    for part in (a, b):\n'
                         '        pass\n    return a + b\nprint(total(1, 2))',
                 'notes': 'Notes.'},
                {'id': 'quote', 'type': 'quote', 'title': 'A quote',
                 'text': 'One short line.', 'who': 'Alex Morgan',
                 'notes': 'Notes.'},
                {'id': 'break', 'type': 'break', 'minutes': 5, 'text': 'Rest.',
                 'notes': 'Notes.'},
                {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you', 'text': 'Questions?',
                 'notes': 'Notes.'},
            ]},
        ],
    }


def deck_picture():
    return {
        'title': 'Picture', 'style': 'editorial', 'lang': 'en',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'photo', 'type': 'picture', 'title': 'See',
             'image': 'images/wide.png',
             'image_alt': 'A row of market stalls opens onto a quiet street.',
             'notes': 'Notes.'},
        ]}],
    }


def deck_rtl():
    return {
        'title': 'عنوان تجريبي', 'subtitle': 'سطر قصير تحت العنوان', 'style': 'editorial',
        'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
        'event': 'مؤتمر النقل الساحلي، الجلسة الخريفية',
        'names': ['ليلى حسن', 'عمر خالد'],
        'words': {'next': 'التالية', 'question': 'سؤال', 'answer': 'الإجابة', 'hands': 'صوت',
                  'example': 'أصوات تجريبية', 'thanks': 'شكراً'},
        'sections': [
            {'title': 'الأول', 'speaker': 'ليلى حسن', 'slides': [
                {'id': 'cover', 'type': 'cover', 'art': 'a', 'right': 'ثماني عشرة دقيقة',
                 'notes': 'ملاحظة'},
                {'id': 'v3', 'type': 'vote', 'title': 'أي طابور تختار؟',
                 'options': ['الطابور الأول', 'الطابور الثاني', 'الطابور الثالث'],
                 'example': [5, 9, 6], 'verdict': 'معظم الناس يختارون الطابور الأول.',
                 'notes': 'ملاحظة'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'ما الذي يجعل الطابور المشترك أسرع؟',
                 'options': ['الموظفون أسرع', 'لا مكتب عاطل', 'عملاء أقل', 'وقت أقل'],
                 'answer': 1, 'seconds': 15, 'why': 'العمل نفسه والانتظار مشترك.', 'notes': 'ملاحظة'},
                {'id': 'compare', 'type': 'compare', 'title': 'مقارنة الانتظار',
                 'a': {'head': 'ثلاثة طوابير', 'value': '27', 'unit': 'دقيقة',
                       'text': 'متوسط الانتظار'},
                 'b': {'head': 'طابور مشترك', 'value': '8', 'unit': 'دقيقة',
                       'text': 'نفس الموظفين'},
                 'verdict': 'لا أحد يعمل أسرع.', 'notes': 'ملاحظة'},
                {'id': 'number', 'type': 'number', 'title': 'وقت موفر', 'number': '136',
                 'unit': 'ساعة', 'text': 'من وقت العملاء', 'notes': 'ملاحظة'},
                {'id': 'quote', 'type': 'quote', 'text': 'نص اقتباس قصير للمعاينة.',
                 'who': 'هدى العلي', 'role': 'كاتبة', 'notes': 'ملاحظة'},
            ]},
            {'title': 'الثاني', 'speaker': 'عمر خالد', 'slides': [
                {'id': 'statement', 'type': 'statement',
                 'text': 'لا تضف مكتباً، احذف طابورين.', 'sub': 'نفس الموظفين.', 'notes': 'ملاحظة'},
                {'id': 'points', 'type': 'points', 'title': 'ثلاثة أسباب', 'notes': 'ملاحظة',
                 'items': [
                     {'icon': 'users', 'head': 'عدل', 'text': 'الأول وصولاً أول خدمة.'},
                     {'icon': 'clock', 'head': 'سرعة', 'text': 'لا مكتب عاطل.'},
                     {'icon': 'scale', 'head': 'هدوء', 'text': 'لا حظ سيئ.'}]},
                {'id': 'steps', 'type': 'steps', 'title': 'ثلاث خطوات', 'notes': 'ملاحظة',
                 'items': [
                     {'when': '1', 'head': 'اسأل', 'text': 'تحدث إلى الأطقم.'},
                     {'when': '2', 'head': 'جرب', 'text': 'مستودعان.'},
                     {'when': '3', 'head': 'قرر', 'text': 'أبق ما ينجح.'}]},
                {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً', 'text': 'أسئلة؟',
                 'notes': 'ملاحظة'},
            ]},
        ],
    }


def to_rgb(value):
    if isinstance(value, tuple):
        return value
    text = str(value).strip()
    if text.startswith('#'):
        h = text[1:]
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    nums = re.findall(r'[\d.]+', text)
    if text.startswith('color('):
        return tuple(round(float(x) * 255) for x in nums[:3])
    return tuple(round(float(x)) for x in nums[:3])


def lum(rgb):
    def f(v):
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (f(x / 255) for x in rgb)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    a, b = sorted((lum(to_rgb(a)), lum(to_rgb(b))), reverse=True)
    return (a + .05) / (b + .05)


class EditorialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.deck = deck_main()
        cls.default_html = cls.build(root / 'default', cls.deck, art=ART)
        cls.rtl_html = cls.build(root / 'rtl', deck_rtl(), art=ART)
        pic_dir = root / 'picture'
        (pic_dir / 'images').mkdir(parents=True, exist_ok=True)
        shutil.copy(KIT / 'tests' / 'decks' / 'small' / 'images' / 'wide.png',
                    pic_dir / 'images' / 'wide.png')
        cls.picture_html = cls.build(pic_dir, deck_picture())
        cls.full_html = root / 'full.html'
        subprocess.run(
            [sys.executable, str(KIT / 'scripts' / 'build.py'),
             str(KIT / 'tests' / 'decks' / 'full'), '--style', 'editorial',
             '-o', str(cls.full_html)],
            check=True, capture_output=True, text=True)
        cls.brand_html = {}
        for name, (brand, ink, lit, on) in BRANDS.items():
            css = (f'#stage{{--brand:{brand};--brand-ink:{ink};'
                   f'--brand-lit:{lit};--brand-on:{on}}}\n')
            cls.brand_html[name] = cls.build(root / name, cls.deck, css=css, art=ART)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    @classmethod
    def build(cls, folder, deck, css='', art=''):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
        if art:
            (folder / 'custom.js').write_text(art, encoding='utf-8')
        if css:
            (folder / 'custom.css').write_text(css, encoding='utf-8')
        out = folder / 'deck.html'
        subprocess.run(
            [sys.executable, str(KIT / 'scripts' / 'build.py'), str(folder),
             '--style', 'editorial', '-o', str(out)],
            check=True, capture_output=True, text=True)
        return out

    def open_page(self, path):
        page = self.browser.new_page(viewport={'width': 1920, 'height': 1080})
        page.goto(path.as_uri())
        page.wait_for_function('document.documentElement.dataset.ready')
        return page

    def show(self, page, sid, full=True):
        page.evaluate(
            '([id, full]) => { const i = KIT.els.findIndex(e => e.id === id);'
            ' KIT.show(i, {full}); }', [sid, full])

    def tokens(self, page):
        return page.evaluate('''() => {
            const s = getComputedStyle(document.getElementById('stage'));
            const out = {};
            for (const k of ['--bg','--ink','--sub','--line','--hi','--hit','--onhi','--lit',
                             '--bar','--panel','--focus','--focus-halo','--gr','--gr-mist',
                             '--c1','--c2','--c3','--c4','--ct1','--ct2','--ct3','--ct4'])
                out[k] = s.getPropertyValue(k).trim();
            return out;
        }''')

    def test_tokens_contrast_and_focus(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        t = self.tokens(page)
        for key in ['--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi', '--bar',
                    '--panel', '--focus', '--c1', '--c2', '--c3', '--c4',
                    '--ct1', '--ct2', '--ct3', '--ct4']:
            self.assertTrue(t[key], key)
        bg, ink, sub, gr = to_rgb(t['--bg']), to_rgb(t['--ink']), to_rgb(t['--sub']), to_rgb(t['--gr'])
        hi, hit, onhi = to_rgb(t['--hi']), to_rgb(t['--hit']), to_rgb(t['--onhi'])
        lit, plate = to_rgb(t['--lit']), to_rgb('#DFE2D8')
        pairs = [(ink, bg), (sub, bg), (sub, plate), (hit, bg), (bg, gr),
                 (to_rgb(t['--gr-mist']), gr), (lit, gr), (onhi, hi)]
        for a, b in pairs:
            self.assertGreaterEqual(contrast(a, b), 4.5, (a, b))
        series = [to_rgb(t[f'--c{i}']) for i in range(1, 5)]
        self.assertEqual(len(set(series)), 4)
        for i in range(1, 5):
            self.assertNotEqual(to_rgb(t[f'--c{i}']), hi)
            self.assertNotEqual(to_rgb(t[f'--ct{i}']), hi)
            self.assertGreaterEqual(contrast(t[f'--ct{i}'], bg), 4.5)
            self.assertGreaterEqual(contrast(t[f'--c{i}'], bg), 3)
        focus, halo = to_rgb(t['--focus']), to_rgb(t['--focus-halo'])
        for ground in [bg, plate, gr, hi]:
            self.assertGreaterEqual(max(contrast(focus, ground), contrast(halo, ground)), 3)
        page.evaluate('KIT.show(KIT.els.findIndex(e => e.id === "v2"))')
        page.wait_for_function('!KIT.state().playing', timeout=5000)
        page.evaluate('document.querySelector(".slide.on .tal button").focus()')
        info = page.evaluate('''() => {
            const c = getComputedStyle(document.activeElement);
            return {outline: c.outlineColor, shadow: c.boxShadow};
        }''')
        self.assertEqual(to_rgb(info['outline']), focus)
        self.assertIn('255, 255, 255', info['shadow'])
        self.assertGreaterEqual(contrast(focus, bg), 3)
        helpers = page.evaluate('''() => ({
            desk: KIT.style.desk(0, 100, 20), knob: KIT.style.knob,
            cover: KIT.style.cover({}, {}),
        })''')
        self.assertIn('var(--hi)', helpers['desk'])
        self.assertIn('var(--ink)', helpers['desk'])
        self.assertIn('var(--onhi)', helpers['knob'])
        self.assertIn('var(--lit)', helpers['cover'])
        self.assertIn('var(--hi)', helpers['cover'])
        self.assertNotIn('#E2A72E', helpers['cover'])

    def test_chart_series_and_highlight_cues(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        t = self.tokens(page)
        hi = to_rgb(t['--hi'])
        self.show(page, 'l4')
        page.wait_for_timeout(60)
        info = page.evaluate('''() => [...document.querySelectorAll('.slide.on path.dr')]
            .map(e => [getComputedStyle(e).stroke, getComputedStyle(e).strokeWidth])''')
        colours = [to_rgb(x[0]) for x in info]
        self.assertEqual(len(colours), 4)
        self.assertEqual(len(set(colours)), 4)
        self.assertNotIn(hi, colours)
        self.show(page, 'l3')
        page.wait_for_timeout(60)
        colours = page.evaluate('''() => [...document.querySelectorAll('.slide.on path.dr')]
            .map(e => getComputedStyle(e).stroke)''')
        self.assertEqual(len(colours), 3)
        self.assertEqual(len(set(to_rgb(c) for c in colours)), 3)
        self.assertNotIn(hi, [to_rgb(c) for c in colours])
        self.show(page, 'lhi')
        page.wait_for_timeout(60)
        lines = page.evaluate('''() => [...document.querySelectorAll('.slide.on path.dr')]
            .map(e => { const c = getComputedStyle(e); return [c.stroke, c.strokeWidth, c.filter]; })''')
        strokes = [to_rgb(x[0]) for x in lines]
        self.assertEqual(len(strokes), 4)
        self.assertEqual(len(set(strokes)), 4)
        self.assertIn(hi, strokes)
        picked = [x for x in lines if to_rgb(x[0]) == hi][0]
        self.assertEqual(picked[1], '10px')
        self.assertNotEqual(picked[2], 'none')
        labels = page.evaluate('''() => [...document.querySelectorAll('.slide.on .cht text.la')]
            .map(e => [getComputedStyle(e).fill, getComputedStyle(e).textDecorationLine])''')
        hit = to_rgb(t['--hit'])
        self.assertTrue(any(to_rgb(f) == hit and d == 'underline' for f, d in labels))
        self.show(page, 'bhi')
        page.wait_for_timeout(60)
        bars = page.evaluate('''() => [...document.querySelectorAll('.slide.on .cht rect')]
            .map(e => { const c = getComputedStyle(e); return [c.fill, c.stroke, c.strokeWidth]; })''')
        hi_bar = [b for b in bars if to_rgb(b[0]) == hi]
        self.assertEqual(len(hi_bar), 1)
        self.assertNotEqual(hi_bar[0][1], 'none')
        self.assertEqual(hi_bar[0][2], '3px')
        bars_lab = page.evaluate('''() => [...document.querySelectorAll('.slide.on .cht text.la')]
            .map(e => [getComputedStyle(e).fill, getComputedStyle(e).textDecorationLine])''')
        self.assertTrue(any(to_rgb(f) == hit and d == 'underline' for f, d in bars_lab))
        self.show(page, 'explore')
        page.wait_for_timeout(120)
        exp = page.evaluate('''() => {
            const sv = document.querySelector('.slide.on .cht');
            const c = [...sv.querySelectorAll('circle')].map(e => {
                const s = getComputedStyle(e); return [s.fill, s.stroke];
            });
            const p = [...sv.querySelectorAll('path.dr')].map(e => {
                const s = getComputedStyle(e); return [s.stroke, s.strokeWidth];
            });
            return {c, p};
        }''')
        hi_circles = [c for c in exp['c'] if to_rgb(c[0]) == hi]
        self.assertTrue(hi_circles)
        self.assertEqual(to_rgb(hi_circles[0][1]), to_rgb(t['--ink']))
        hi_lines = [p for p in exp['p'] if to_rgb(p[0]) == hi]
        self.assertTrue(hi_lines)
        self.assertEqual(hi_lines[0][1], '10px')

    def test_cover_top_stays_in_text_column(self):
        for index, path in enumerate((self.default_html, self.rtl_html)):
            with self.subTest(rtl=index == 1):
                page = self.open_page(path)
                try:
                    self.show(page, 'cover')
                    page.wait_for_timeout(60)
                    info = page.evaluate('''() => {
                        const s = document.querySelector('.slide.on');
                        const r = e => { const b = e.getBoundingClientRect();
                            return [b.left, b.top, b.right, b.bottom]; };
                        return {names: r(s.querySelector('.names')),
                                top: r(s.querySelector('.top')),
                                spans: [...s.querySelectorAll('.top span')].map(r)};
                    }''')
                    names, top = info['names'], info['top']
                    self.assertGreaterEqual(top[0], names[0] - 2)
                    self.assertLessEqual(top[2], names[2] + 2)
                    for span in info['spans']:
                        self.assertGreaterEqual(span[0], names[0] - 2)
                        self.assertLessEqual(span[2], names[2] + 2)
                    if index == 0:
                        self.assertGreater(info['spans'][1][1], info['spans'][0][1] + 10,
                                           'long duration should wrap below the event')
                finally:
                    page.close()

    def test_break_without_title_clears_timeline(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        self.show(page, 'break')
        page.wait_for_timeout(60)
        info = page.evaluate('''() => {
            const panel = document.querySelector('.slide.on .brk');
            const tl = document.getElementById('tl');
            const parts = [...tl.querySelectorAll('li, .cnt')];
            const bottoms = parts.map(e => e.getBoundingClientRect().bottom);
            return {noTitle: panel.classList.contains('no-title'),
                    top: panel.getBoundingClientRect().top,
                    tlBottom: Math.max(...bottoms)};
        }''')
        self.assertTrue(info['noTitle'])
        self.assertGreaterEqual(info['top'] - info['tlBottom'], 24)

    def test_picture_without_say_keeps_equal_margins(self):
        page = self.open_page(self.picture_html)
        self.addCleanup(page.close)
        self.show(page, 'photo')
        page.wait_for_function(
            "document.querySelector('.slide.on .pic img')?.complete")
        page.wait_for_timeout(60)
        info = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const img = s.querySelector('.pic img');
            const sr = s.getBoundingClientRect(), r = img.getBoundingClientRect();
            return {slide: [sr.left, sr.top, sr.right, sr.bottom],
                    img: [r.left, r.top, r.right, r.bottom]};
        }''')
        sl, im = info['slide'], info['img']
        left, right, bottom = im[0] - sl[0], sl[2] - im[2], sl[3] - im[3]
        self.assertGreater(im[2] - im[0], 500)
        self.assertAlmostEqual(left, right, delta=2)
        self.assertGreaterEqual(bottom, 80)
        self.assertAlmostEqual(bottom, left, delta=3)

    def test_six_points_keep_gap_and_use_height(self):
        page = self.open_page(self.full_html)
        self.addCleanup(page.close)
        self.show(page, 'c-points')
        page.wait_for_timeout(80)
        info = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const body = s.querySelector('.pts');
            const br = body.getBoundingClientRect();
            const items = [...body.querySelectorAll(':scope > li')];
            const gaps = [];
            items.forEach(li => {
                const lr = li.getBoundingClientRect();
                const text = [...li.querySelectorAll('h3, p')]
                    .map(e => e.getBoundingClientRect().bottom);
                const next = items.find(other => other !== li
                    && Math.abs(other.getBoundingClientRect().left - lr.left) < 2
                    && other.getBoundingClientRect().top > lr.top + 10);
                const edge = next ? next.getBoundingClientRect().top : br.bottom;
                gaps.push({gap: edge - Math.max(...text),
                           p: parseFloat(getComputedStyle(li.querySelector('p')).fontSize),
                           h3: parseFloat(getComputedStyle(li.querySelector('h3')).fontSize)});
            });
            return {top: br.top, bottom: br.bottom, gaps};
        }''')
        self.assertLessEqual(info['top'], 205)
        self.assertGreaterEqual(info['bottom'], 940)
        self.assertEqual(len(info['gaps']), 6)
        for item in info['gaps']:
            self.assertGreaterEqual(item['gap'], 20, info['gaps'])
            self.assertGreaterEqual(item['p'], 26)
            self.assertGreaterEqual(item['h3'], 30)

    def test_vote_layout_and_cues(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        self.show(page, 'v2', full=False)
        page.wait_for_timeout(120)
        before = page.evaluate('''() => {
            const slide = document.querySelector('.slide.on');
            const v = slide.querySelector('.verdict');
            const va = slide.querySelector('.va');
            const svg = va && va.querySelector('svg');
            const bar = slide.querySelector('.bar');
            const br = e => { const r = e.getBoundingClientRect();
                return [r.left, r.top, r.right, r.bottom, r.width, r.height]; };
            return {
                verdict: getComputedStyle(v).visibility,
                artVisible: getComputedStyle(va).display !== 'none'
                    && br(va)[4] > 80 && br(va)[5] > 60,
                svg: svg ? br(svg) : null,
                barDisplay: getComputedStyle(bar).display,
            };
        }''')
        self.assertEqual(before['verdict'], 'hidden')
        self.assertTrue(before['artVisible'], before)
        self.assertGreater(before['svg'][5], 60)
        self.assertEqual(before['barDisplay'], 'none')
        self.show(page, 'v2')
        page.wait_for_timeout(1250)
        info = page.evaluate('''() => {
            const slide = document.querySelector('.slide.on');
            const win = slide.querySelector('.vo.win');
            const lose = slide.querySelector('.vo:not(.win)');
            const wb = win.querySelector('.bar');
            const wi = wb.querySelector('i');
            const lb = lose.querySelector('.bar');
            const li = lb.querySelector('i');
            const va = win.querySelector('.va');
            const txt = wb.querySelector('b');
            const vw = win.querySelector('.vwin');
            const br = e => { const r = e.getBoundingClientRect();
                return [r.left, r.top, r.right, r.bottom, r.width, r.height]; };
            return {
                verdict: getComputedStyle(slide.querySelector('.verdict')).visibility,
                winCheck: getComputedStyle(txt, '::before').content,
                vwin: {text: vw.textContent.trim(), rect: br(vw),
                       fs: parseFloat(getComputedStyle(vw).fontSize),
                       display: getComputedStyle(vw).display},
                winWeight: +getComputedStyle(win.querySelector('h3')).fontWeight,
                winBarBg: getComputedStyle(wi).backgroundColor,
                loseBarBg: getComputedStyle(li).backgroundColor,
                barLabel: {color: getComputedStyle(txt).color,
                           bg: getComputedStyle(txt).backgroundColor},
                winBar: br(wb), winFill: br(wi), loseBar: br(lb), loseFill: br(li),
                txt: br(txt), track: getComputedStyle(wb).backgroundColor,
                art: {display: getComputedStyle(va).display, rect: br(va)},
                slide: br(slide),
            };
        }''')
        self.assertEqual(info['verdict'], 'visible')
        self.assertIn(info['winCheck'], ('none', 'normal'))
        self.assertEqual(info['vwin']['text'], 'Most votes')
        self.assertNotEqual(info['vwin']['display'], 'none')
        self.assertGreaterEqual(info['vwin']['fs'], 26)
        self.assertGreater(info['vwin']['rect'][4], 0)
        self.assertGreaterEqual(info['winWeight'], 500)
        self.assertNotEqual(to_rgb(info['winBarBg']), (0, 0, 0, 0))
        self.assertNotEqual(info['track'], 'rgba(0, 0, 0, 0)')
        self.assertEqual(info['art']['display'], 'none')
        self.assertEqual(info['art']['rect'][4], 0)
        self.assertLess(info['winFill'][4], info['winBar'][4])
        self.assertLessEqual(info['txt'][2], info['winBar'][2] + 2)
        self.assertGreaterEqual(contrast(info['barLabel']['color'], info['barLabel']['bg']), 4.5)
        for box in [info['winBar'], info['winFill'], info['loseBar'], info['loseFill']]:
            self.assertGreaterEqual(box[0], info['slide'][0] - 2)
            self.assertLessEqual(box[2], info['slide'][2] + 2)
        self.show(page, 'v4a', full=False)
        page.wait_for_timeout(120)
        four_before = page.evaluate('''() => [...document.querySelectorAll('.slide.on .vo')]
            .map(vo => {
                const va = vo.querySelector('.va');
                return {va: !!va, h: va ? va.getBoundingClientRect().height : 0,
                        svg: va && va.querySelector('svg')
                            ? va.querySelector('svg').getBoundingClientRect().height : 0,
                        bar: getComputedStyle(vo.querySelector('.bar')).display};
            })''')
        self.assertEqual(len(four_before), 4)
        self.assertTrue(all(x['va'] and x['h'] > 80 and x['svg'] > 60 for x in four_before),
                        four_before)
        self.assertTrue(all(x['bar'] == 'none' for x in four_before))
        self.show(page, 'v4a')
        page.wait_for_timeout(1250)
        four_after = page.evaluate('''() => [...document.querySelectorAll('.slide.on .vo')]
            .map(vo => ({
                va: getComputedStyle(vo.querySelector('.va')).display,
                bar: getComputedStyle(vo.querySelector('.bar')).display,
                fill: vo.querySelector('.bar i').getBoundingClientRect().width,
            }))''')
        self.assertTrue(all(x['va'] == 'none' for x in four_after), four_after)
        self.assertTrue(all(x['bar'] == 'block' and x['fill'] > 20 for x in four_after),
                        four_after)
        self.show(page, 'v0')
        page.wait_for_timeout(1250)
        empty = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            return {novotes: s.classList.contains('novotes'),
                    bars: [...s.querySelectorAll('.bar')].map(b => getComputedStyle(b).display),
                    fills: [...s.querySelectorAll('.bar i')].map(i => i.getBoundingClientRect().width),
                    vnote: s.querySelector('.vnote').innerText,
                    verdict: getComputedStyle(s.querySelector('.verdict')).visibility};
        }''')
        self.assertTrue(empty['novotes'])
        self.assertTrue(all(x == 'none' for x in empty['bars']), empty)
        self.assertTrue(all(x == 0 for x in empty['fills']), empty)
        self.assertIn('No votes counted', empty['vnote'])
        self.assertEqual(empty['verdict'], 'visible')
        self.show(page, 'v3', full=False)
        page.wait_for_timeout(80)
        before3 = page.evaluate('''() => {
            const vo = document.querySelector('.slide.on .vo.na');
            return {align: getComputedStyle(vo).alignContent,
                    bar: getComputedStyle(vo.querySelector('.bar')).display};
        }''')
        self.assertEqual(before3['align'], 'center')
        self.assertEqual(before3['bar'], 'none')
        self.show(page, 'v3')
        page.wait_for_timeout(1250)
        info3 = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const vo = s.querySelector('.vo.na');
            const win = s.querySelector('.vo.win');
            const bar = vo.querySelector('.bar');
            const winBar = win.querySelector('.bar');
            const v = s.querySelector('.verdict');
            const br = e => {
                const r = e.getBoundingClientRect();
                return [r.left, r.top, r.right, r.bottom];
            };
            return {na: !!vo, bar: br(bar), vo: br(vo), verdict: br(v),
                    title: br(s.querySelector('.h h2')),
                    head: br(vo.querySelector('h3')),
                    winHead: br(win.querySelector('h3')),
                    winBar: br(winBar),
                    vwin: br(win.querySelector('.vwin'))};
        }''')
        self.assertTrue(info3['na'])
        self.assertGreaterEqual(info3['bar'][1] - info3['head'][3], 12)
        self.assertGreaterEqual(info3['winBar'][1] - info3['winHead'][3], 12)
        self.assertTrue(info3['vo'][1] <= info3['bar'][1] <= info3['bar'][3] <= info3['vo'][3] + 1)
        self.assertGreaterEqual(info3['vwin'][1], info3['winBar'][1])
        self.assertLessEqual(info3['vwin'][3], info3['winBar'][3])
        self.assertLessEqual(info3['title'][2], 1120)
        self.assertGreaterEqual(info3['verdict'][1], info3['title'][3])

    def test_compare_colours_follow_hi_class(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        self.show(page, 'compare_a')
        page.wait_for_timeout(60)
        info = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const hi = s.querySelector('.side.hi');
            const other = [...s.querySelectorAll('.side')].find(e => e !== hi);
            return {hiClass: hi.className, hiBg: getComputedStyle(hi).backgroundColor,
                    otherBg: getComputedStyle(other).backgroundColor};
        }''')
        self.assertIn(' a ', ' ' + info['hiClass'] + ' ')
        self.assertEqual(to_rgb(info['hiBg']), (14, 79, 60))
        self.assertEqual(to_rgb(info['otherBg']), to_rgb('#DFE2D8'))

    def test_quiz_hidden_answer_and_check_badge(self):
        page = self.open_page(self.default_html)
        self.addCleanup(page.close)
        self.show(page, 'quiz', full=False)
        page.wait_for_timeout(80)
        state = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const ans = s.querySelector('.ans');
            return {vis: getComputedStyle(ans).visibility, rev: s.classList.contains('rev')};
        }''')
        self.assertEqual(state['vis'], 'hidden')
        self.assertFalse(state['rev'])
        self.show(page, 'quiz')
        page.wait_for_timeout(120)
        state = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const ok = s.querySelector('.opts .ok');
            const no = s.querySelector('.opts .no');
            const ans = s.querySelector('.ans');
            const mark = ok.querySelector('.mark');
            const noMark = no.querySelector('.mark');
            return {
                vis: getComputedStyle(ans).visibility,
                okHidden: mark.hidden,
                okDisplay: getComputedStyle(mark).display,
                okSign: mark.querySelector('.sg').textContent.trim(),
                okWord: mark.querySelector('.wd').textContent.trim(),
                noSign: noMark.querySelector('.sg').textContent.trim(),
                oldCheck: getComputedStyle(ok.querySelector('.t'), '::after').content,
                weight: +getComputedStyle(ok).fontWeight,
                border: getComputedStyle(ok).borderTopColor,
            };
        }''')
        self.assertEqual(state['vis'], 'visible')
        self.assertFalse(state['okHidden'])
        self.assertNotEqual(state['okDisplay'], 'none')
        self.assertEqual(state['okSign'], '✓')
        self.assertTrue(state['okWord'], 'the right answer shows the word Answer')
        self.assertEqual(state['noSign'], '✕')
        self.assertIn(state['oldCheck'], ('none', 'normal'))
        self.assertGreaterEqual(state['weight'], 700)
        self.assertEqual(to_rgb(state['border']), (16, 21, 18))

    def test_brand_variants(self):
        for name, spec in BRANDS.items():
            brand, ink, lit, on = spec
            with self.subTest(brand=name):
                page = self.open_page(self.brand_html[name])
                try:
                    t = self.tokens(page)
                    self.assertEqual(to_rgb(t['--hi']), to_rgb(brand))
                    self.assertEqual(to_rgb(t['--hit']), to_rgb(ink))
                    self.assertEqual(to_rgb(t['--lit']), to_rgb(lit))
                    self.assertEqual(to_rgb(t['--onhi']), to_rgb(on))
                    self.assertEqual(to_rgb(t['--bg']), (241, 242, 236))
                    self.assertGreaterEqual(contrast(ink, t['--bg']), 4.5)
                    self.assertGreaterEqual(contrast(lit, t['--gr']), 4.5)
                    self.assertGreaterEqual(contrast(on, brand), 4.5)
                    series = [to_rgb(t[f'--c{i}']) for i in range(1, 5)]
                    self.assertEqual(len(set(series)), 4)
                    for s in series:
                        self.assertNotEqual(s, to_rgb(brand))
                    self.show(page, 'number')
                    page.wait_for_timeout(60)
                    state = page.evaluate('''() => {
                        const s = document.querySelector('.slide.on');
                        const big = s.querySelector('.one .big');
                        return {color: getComputedStyle(big).color,
                                bg: getComputedStyle(s.querySelector('.one')).backgroundColor};
                    }''')
                    self.assertEqual(to_rgb(state['color']), to_rgb(lit))
                    self.assertEqual(to_rgb(state['bg']), (14, 79, 60))
                    self.show(page, 'cover')
                    page.wait_for_timeout(60)
                    fills = page.evaluate('''() => [...document.querySelectorAll(
                        '.slide.on .art svg *')].map(e => getComputedStyle(e).fill)''')
                    fills = {to_rgb(f) for f in fills}
                    self.assertIn(to_rgb(brand), fills)
                    self.assertIn(to_rgb(lit), fills)
                    self.show(page, 'v2')
                    page.wait_for_timeout(1250)
                    vote = page.evaluate('''() => {
                        const win = document.querySelector('.slide.on .vo.win');
                        const wb = win.querySelector('.bar');
                        const wi = wb.querySelector('i');
                        const vw = win.querySelector('.vwin');
                        return {
                            barBg: getComputedStyle(wi).backgroundColor,
                            winColor: getComputedStyle(wb.querySelector('b')).color,
                            winBg: getComputedStyle(wb.querySelector('b')).backgroundColor,
                            vwin: {display: getComputedStyle(vw).display,
                                   fs: parseFloat(getComputedStyle(vw).fontSize),
                                   color: getComputedStyle(vw).color},
                            tick: getComputedStyle(wb.querySelector('b'), '::before').content,
                            fillBg: getComputedStyle(document.querySelector('#tl .fill')).backgroundColor,
                        };
                    }''')
                    self.assertEqual(to_rgb(vote['barBg']), to_rgb(brand))
                    self.assertEqual(to_rgb(vote['winColor']), to_rgb(on))
                    self.assertEqual(to_rgb(vote['winBg']), to_rgb(brand))
                    self.assertIn(vote['tick'], ('none', 'normal'))
                    self.assertNotEqual(vote['vwin']['display'], 'none')
                    self.assertGreaterEqual(vote['vwin']['fs'], 26)
                    self.assertEqual(to_rgb(vote['fillBg']), to_rgb(brand))
                    self.show(page, 'code')
                    page.wait_for_timeout(60)
                    code = page.evaluate('''() => {
                        const line = document.querySelector('.slide.on .ln.hl');
                        const kw = line.querySelector('.kw');
                        const tx = line.querySelector('.tx');
                        return {bg: getComputedStyle(line).backgroundColor,
                                kw: kw ? getComputedStyle(kw).color : null,
                                tx: getComputedStyle(tx).color};
                    }''')
                    self.assertIsNotNone(code['kw'])
                    self.assertGreaterEqual(contrast(code['kw'], code['bg']), 4.5)
                    self.assertGreaterEqual(contrast(code['tx'], code['bg']), 4.5)
                    self.show(page, 'explore')
                    page.wait_for_timeout(200)
                    knob = page.evaluate('''() => {
                        const k = document.querySelector('.slide.on .sl .knb');
                        return {bg: getComputedStyle(k).backgroundColor,
                                stroke: getComputedStyle(k.querySelector('path')).stroke};
                    }''')
                    self.assertEqual(to_rgb(knob['bg']), to_rgb(brand))
                    self.assertEqual(to_rgb(knob['stroke']), to_rgb(on))
                    self.show(page, 'lhi')
                    page.wait_for_timeout(60)
                    lines = page.evaluate('''() => [...document.querySelectorAll(
                        '.slide.on path.dr')].map(e => getComputedStyle(e).stroke)''')
                    strokes = [to_rgb(x) for x in lines]
                    self.assertEqual(len(set(strokes)), 4)
                    self.assertIn(to_rgb(brand), strokes)
                    self.show(page, 'bhi')
                    page.wait_for_timeout(60)
                    rects = page.evaluate('''() => [...document.querySelectorAll(
                        '.slide.on .cht rect')].map(e => {
                            const c = getComputedStyle(e);
                            return [c.fill, c.stroke, c.strokeWidth]; })''')
                    hi_rect = [r for r in rects if to_rgb(r[0]) == to_rgb(brand)]
                    self.assertEqual(len(hi_rect), 1)
                    self.assertNotEqual(hi_rect[0][1], 'none')
                    self.show(page, 'compare')
                    page.wait_for_timeout(60)
                    side = page.evaluate('''() => {
                        const s = document.querySelector('.slide.on');
                        return {val: getComputedStyle(s.querySelector('.side.hi .val b')).color,
                                bg: getComputedStyle(s.querySelector('.side.hi')).backgroundColor};
                    }''')
                    self.assertEqual(to_rgb(side['val']), to_rgb(lit))
                    self.assertEqual(to_rgb(side['bg']), (14, 79, 60))
                finally:
                    page.close()

    def test_rtl_mirrors_typography_and_bounds(self):
        page = self.open_page(self.rtl_html)
        self.addCleanup(page.close)
        cover = page.evaluate('''() => {
            const s = document.querySelector('.t-cover');
            const h = s.querySelector('h1');
            const art = s.querySelector('.art');
            const svg = art.querySelector('svg');
            const first = s.querySelector('.top span:first-child');
            const hc = getComputedStyle(h), sc = getComputedStyle(s);
            const br = e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; };
            return {
                h1Font: hc.fontFamily, h1Style: hc.fontStyle,
                h1Ratio: parseFloat(hc.lineHeight) / parseFloat(hc.fontSize),
                h1Spacing: hc.letterSpacing,
                slideFont: sc.fontFamily,
                firstStyle: getComputedStyle(first).fontStyle,
                art: br(art), h1: br(h), svg: getComputedStyle(svg).transform,
            };
        }''')
        self.assertIn('Newsreader', cover['h1Font'])
        self.assertIn('Amiri', cover['h1Font'])
        self.assertLess(cover['h1Font'].index('Newsreader'), cover['h1Font'].index('Amiri'))
        self.assertIn('Libre Franklin', cover['slideFont'])
        self.assertIn('Noto Naskh Arabic', cover['slideFont'])
        self.assertLess(cover['slideFont'].index('Libre Franklin'),
                        cover['slideFont'].index('Noto Naskh Arabic'))
        self.assertEqual(cover['h1Style'], 'normal')
        self.assertEqual(cover['firstStyle'], 'normal')
        self.assertGreaterEqual(cover['h1Ratio'], 1.2)
        self.assertIn(cover['h1Spacing'], ('normal', '0px'))
        self.assertLess(cover['art'][1], cover['h1'][0])
        self.assertIn(cover['svg'], ('none', 'matrix(1, 0, 0, 1, 0, 0)'),
                      'custom drawing must not mirror')
        sec = page.evaluate('''() => {
            const i = KIT.els.findIndex(e => e.classList.contains('t-section'));
            KIT.show(i, {full: true});
            return i;
        }''')
        page.wait_for_timeout(60)
        section = page.evaluate('''() => {
            const s = KIT.els.find(e => e.classList.contains('t-section') && e.classList.contains('on'));
            const art = s.querySelector('.art'), h = s.querySelector('h2'), nx = s.querySelector('.nx');
            const br = e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; };
            const hc = getComputedStyle(h);
            return {art: br(art), h2: br(h), svg: getComputedStyle(art.querySelector('svg')).transform,
                    nxStyle: getComputedStyle(nx).fontStyle,
                    ratio: parseFloat(hc.lineHeight) / parseFloat(hc.fontSize)};
        }''')
        self.assertTrue(sec >= 0)
        self.assertLess(section['art'][1], section['h2'][0])
        self.assertTrue(section['svg'].startswith('matrix(-1,'))
        self.assertEqual(section['nxStyle'], 'normal')
        self.assertGreaterEqual(section['ratio'], 1.2)
        self.show(page, 'v3')
        page.wait_for_timeout(1250)
        vote = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const win = s.querySelector('.vo.win');
            const bar = win.querySelector('.bar'), fill = bar.querySelector('i');
            const rail = document.querySelector('#tl .rail'), tl = document.getElementById('tl');
            const f = rail.querySelector('.fill'), cnt = tl.querySelector('.cnt');
            const br = e => { const r = e.getBoundingClientRect();
                return [r.left, r.right, r.width]; };
            const ol = [...tl.querySelectorAll('li')].map(br);
            const b = br(bar), i = br(fill);
            return {
                fill: br(f), rail: br(rail), cnt: br(cnt), tl: br(tl), ol,
                cntText: cnt.textContent, cntDir: getComputedStyle(cnt).direction,
                bar: b, barFill: i,
                tick: getComputedStyle(bar.querySelector('b'), '::before').content,
                vwin: {display: getComputedStyle(s.querySelector('.vo.win .vwin')).display,
                       fs: parseFloat(getComputedStyle(s.querySelector('.vo.win .vwin')).fontSize)},
                h3: getComputedStyle(s.querySelector('.vo h3')).fontFamily,
                h3Ratio: parseFloat(getComputedStyle(s.querySelector('.vo h3')).lineHeight)
                    / parseFloat(getComputedStyle(s.querySelector('.vo h3')).fontSize),
                verdictRatio: parseFloat(getComputedStyle(s.querySelector('.verdict')).lineHeight)
                    / parseFloat(getComputedStyle(s.querySelector('.verdict')).fontSize),
                verdictVis: getComputedStyle(s.querySelector('.verdict')).visibility,
            };
        }''')
        self.assertAlmostEqual(vote['fill'][1], vote['rail'][1], delta=3)
        self.assertGreater(vote['fill'][2], 0)
        self.assertLess(vote['fill'][2], vote['rail'][2])
        self.assertLessEqual(vote['cnt'][0], vote['tl'][0] + 3)
        self.assertEqual(vote['cntDir'], 'ltr')
        self.assertRegex(vote['cntText'], r'\d+ / \d+')
        self.assertGreaterEqual(max(o[1] for o in vote['ol']), vote['rail'][1] - 4)
        self.assertAlmostEqual(vote['barFill'][1], vote['bar'][1], delta=8)
        self.assertGreater(vote['barFill'][0], vote['bar'][0] + 5)
        self.assertIn(vote['tick'], ('none', 'normal'))
        self.assertNotEqual(vote['vwin']['display'], 'none')
        self.assertGreaterEqual(vote['vwin']['fs'], 26)
        self.assertEqual(vote['verdictVis'], 'visible')
        self.assertIn('Amiri', vote['h3'])
        self.assertGreaterEqual(vote['h3Ratio'], 1.25)
        self.assertGreaterEqual(vote['verdictRatio'], 1.35)
        self.show(page, 'quiz', full=False)
        page.wait_for_timeout(80)
        quiz = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const cd = s.querySelector('.cd i');
            const bar = cd.getBoundingClientRect();
            const origin = getComputedStyle(cd).transformOrigin.split(' ')[0];
            return {vis: getComputedStyle(s.querySelector('.ans')).visibility,
                    kick: getComputedStyle(s.querySelector('.kick')).fontStyle,
                    k: getComputedStyle(s.querySelector('.opts .k')).fontStyle,
                    origin, width: bar.width,
                    liRatio: parseFloat(getComputedStyle(s.querySelector('.opts li')).lineHeight)
                        / parseFloat(getComputedStyle(s.querySelector('.opts li')).fontSize)};
        }''')
        self.assertEqual(quiz['vis'], 'hidden')
        self.assertEqual(quiz['kick'], 'normal')
        self.assertEqual(quiz['k'], 'normal')
        self.assertGreaterEqual(quiz['liRatio'], 1.3)
        origin_px = float(quiz['origin'].replace('px', ''))
        self.assertGreaterEqual(origin_px, quiz['width'] * .9)
        for sid, selectors in {
            'compare': ['.side h3', '.val span'],
            'number': ['.one .big span'],
            'quote': ['.qtext'],
            'points': ['.pts p'],
            'steps': ['.stp .n', '.stp p'],
            'statement': ['.say', '.sub'],
            'thanks': ['.t-thanks h1'],
        }.items():
            self.show(page, sid)
            page.wait_for_timeout(60)
            info = page.evaluate('''sels => {
                const s = document.querySelector('.slide.on');
                const out = {};
                for (const sel of sels) {
                    const e = s.querySelector(sel);
                    const c = getComputedStyle(e);
                    out[sel] = {style: c.fontStyle, ratio: parseFloat(c.lineHeight)
                        / parseFloat(c.fontSize), font: c.fontFamily, ls: c.letterSpacing};
                }
                return out;
            }''', selectors)
            serif_sels = {'.side h3', '.val span', '.one .big span', '.stp .n',
                          '.say', '.t-thanks h1', '.qtext'}
            for sel, v in info.items():
                self.assertEqual(v['style'], 'normal', (sid, sel))
                self.assertIn(v['ls'], ('normal', '0px'), (sid, sel))
                if sel in serif_sels:
                    self.assertIn('Amiri', v['font'], (sid, sel))
                else:
                    self.assertIn('Noto Naskh Arabic', v['font'], (sid, sel))
                if sel in ('.pts p', '.stp p', '.sub'):
                    self.assertGreaterEqual(v['ratio'], 1.4, (sid, sel))
                if sel == '.say':
                    self.assertGreaterEqual(v['ratio'], 1.28, (sid, sel))
                if sel == '.qtext':
                    self.assertGreaterEqual(v['ratio'], 1.25, (sid, sel))
                if sel == '.stp .n':
                    self.assertGreaterEqual(v['ratio'], 1.1)
        thanks = page.evaluate('''() => {
            const s = document.querySelector('.slide.on');
            const art = s.querySelector('.art svg'), h = s.querySelector('h1');
            const br = e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; };
            return {svg: getComputedStyle(art).transform, art: br(art), h: br(h)};
        }''')
        self.assertTrue(thanks['svg'].startswith('matrix(-1,'))
        self.assertLess(thanks['art'][1], thanks['h'][0])
        bounds = page.evaluate('''() => {
            const bad = [];
            const sel = 'h1,h2,h3,p,figcaption,.val b,.val span,.stp .n,.big b,.big span,'
                + '.names span,.src,.t,.verdict,.ans,.say,.opts .k';
            const n = KIT.L.length;
            for (let i = 0; i < n; i++) {
                KIT.show(i, {full: true});
                const slide = KIT.els[i];
                for (const e of slide.querySelectorAll(sel)) {
                    if (e.closest('.art,.pic,.va')) continue;
                    const c = getComputedStyle(e);
                    if (c.visibility === 'hidden' || c.display === 'none' || +c.opacity < .15) continue;
                    const r = e.getBoundingClientRect();
                    if (r.width < 2 || r.height < 2) continue;
                    if (r.left < -3 || r.right > 1923 || r.top < -3 || r.bottom > 1083)
                        bad.push([KIT.els[i].id, e.tagName, e.className,
                                  Math.round(r.left), Math.round(r.right),
                                  Math.round(r.top), Math.round(r.bottom)]);
                }
            }
            return bad;
        }''')
        self.assertEqual(bounds, [])


if __name__ == '__main__':
    unittest.main()
