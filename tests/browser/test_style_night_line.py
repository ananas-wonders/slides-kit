#!/usr/bin/env python3
"""Token and browser checks for the Night Line style."""
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
STYLE = KIT / 'styles' / 'night-line'
DEFAULT_HI = '#FFC845'
BRANDS = {
    'purple': ('#7B2CBF', '#5A1E8F', '#C49BF0', '#FFFFFF'),
    'yellow': ('#F4D35E', '#6B5A00', '#F4D35E', '#241C00'),
    'green': ('#0A6E5C', '#0A6E5C', '#4FC3AC', '#FFFFFF'),
}
CUSTOM_JS = (
    "KIT_ART.photo=(w,h)=>`<svg width=\"${w}\" height=\"${h}\" "
    "viewBox=\"0 0 100 100\" preserveAspectRatio=\"none\">"
    "<rect width=\"100\" height=\"100\" fill=\"var(--c1)\"/></svg>`;"
)


def hex_rgb(value):
    h = value.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def css_rgb(value):
    m = re.search(r'rgba?\(([^)]+)\)', value or '')
    if not m:
        return hex_rgb(value)
    nums = [float(x) for x in re.split(r'[,\s/]+', m.group(1).strip()) if x]
    return tuple(int(round(x)) for x in nums[:3])


def lin(v):
    v /= 255
    return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4


def lum(c):
    r, g, b = (lin(x) for x in c)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def lab(c):
    r, g, b = (lin(x) for x in c)
    x = .4124 * r + .3576 * g + .1805 * b
    y = .2126 * r + .7152 * g + .0722 * b
    z = .0193 * r + .1192 * g + .9505 * b
    f = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x / .95047) - f(y)), 200 * (f(y) - f(z / 1.08883))


def delta_e(a, b):
    return math.dist(lab(a), lab(b))


def deck_dict(arabic=False):
    if arabic:
        lang, direction, locale = 'ar', 'rtl', 'ar-EG'
        words = {'next': 'التالية', 'question': 'سؤال', 'answer': 'الإجابة',
                 'hands': 'صوت', 'example': 'أصوات تجريبية', 'thanks': 'شكراً',
                 'sources': 'المصادر'}
        cover, sub, event = 'خط واحد\nأو ثلاثة؟', 'نفس الموظفين ونفس العملاء.', 'لقاء فريق الخدمة'
        names = ['ليلى حسن', 'عمر خالد']
        sec1, sec2, speaker = 'القسم الأول', 'القسم الثاني', 'ليلى حسن'
        points = [{'icon': 'clock', 'head': 'لا حظ سيئ', 'text': 'العميل البطيء يؤخر مكتباً واحداً.'},
                  {'icon': 'users', 'head': 'لا موظف عاطل', 'text': 'المكتب لا يبقى فارغاً.'},
                  {'icon': 'scale', 'head': 'ترتيب عادل', 'text': 'الأول يأتي أولاً.'}]
        num = {'title': 'ما يعيده يوم مزدحم', 'number': '136', 'unit': 'ساعة',
               'text': 'من وقت العملاء في يوم عمل واحد.'}
        cmp = {'title': 'مقارنة الطوابير', 'a': {'head': 'ثلاثة طوابير', 'value': '27',
               'unit': 'دقيقة', 'text': 'انتظار طويل'}, 'b': {'head': 'طابور مشترك',
               'value': '8', 'unit': 'دقيقة', 'text': 'انتظار قصير'}, 'verdict': 'الطابور المشترك أسرع.'}
        bars = {'title': ' deliveries', 'caption': 'نسبة الوصول', 'data': [
            {'label': 'شمال', 'value': 12}, {'label': 'جنوب', 'value': 34, 'hi': True},
            {'label': 'شرق', 'value': 20}]}
        lines = {'title': 'سطران', 'caption': 'قيمة', 'series': [
            {'name': 'أول', 'points': [[1, 2], [2, 4]]},
            {'name': 'ثاني', 'hi': True, 'points': [[1, 1], [2, 3]]}]}
        lines4 = {'title': 'أربعة', 'caption': 'قيمة', 'series': [
            {'name': 'أول', 'points': [[1, 2], [2, 4]]},
            {'name': 'ثاني', 'points': [[1, 1], [2, 3]]},
            {'name': 'ثالث', 'points': [[1, 3], [2, 2]]},
            {'name': 'رابع', 'points': [[1, 0], [2, 1]]}]}
        exp = {'title': 'التغيير', 'caption': 'قيمة', 'x': {'label': 'عدد', 'min': 0, 'max': 10,
               'start': 2, 'end': 8, 'step': 1}, 'series': [
               {'name': 'أول', 'expr': 'x*2', 'hi': True}, {'name': 'ثاني', 'expr': 'x+1'},
               {'name': 'ثالث', 'expr': 'x*0.5'}, {'name': 'رابع', 'expr': '2'}],
               'say': 'عند {x}: {a} {b} {c} {d}', 'source': 'بيانات تجريبية'}
        quiz = {'question': 'أي طابور أسرع؟', 'options': ['الأول', 'الثاني', 'الثالث', 'الرابع'],
                'answer': 1, 'seconds': 15, 'why': 'الطابور المشترك أسرع.'}
        vote = {'title': 'أي طابور تختار؟', 'options': ['ثلاثة طوابير', 'طابور مشترك', 'لا أدري'],
                'example': [5, 9, 6], 'verdict': 'معظم الناس يختارون الطابور المشترك.'}
        steps = {'title': 'التحويل في ظهيرة واحدة', 'items': [
            {'when': 'أولاً', 'head': 'علّم مدخلاً', 'text': 'نقطة بداية واضحة.'},
            {'when': 'ثانياً', 'head': 'وجّه الطابور', 'text': 'حبل أو شريط أرضي.'},
            {'when': 'ثالثاً', 'head': 'ناد التالي', 'text': 'ضوء أو يد مرفوعة.'}]}
        state = {'text': 'لا تضف مكتباً. احذف طابورين.', 'sub': 'نفس الموظفين ونفس العملاء.'}
        photo = {'title': 'صورة في مكانها', 'art': 'photo', 'say': 'الصور مضمنة في الملف.'}
        custom = {'title': 'جزء خاص', 'html': '<button type="button" data-live>اضغط</button>'}
        thanks = {'title': 'شكراً', 'text': 'أسئلة؟'}
        backup = {'title': 'أرقام احتياطية', 'caption': 'قيمة',
                  'series': [{'name': 'أول', 'points': [[1, 1], [2, 2]]}]}
    else:
        lang, direction, locale = 'en', 'ltr', 'en-US'
        words = {}
        cover, sub, event = 'Night line\ntest', 'One glowing line and a dark room.', 'Sample'
        names = ['Alex Morgan', 'Sam Okafor']
        sec1, sec2, speaker = 'First part', 'Second part', 'Alex Morgan'
        points = [{'icon': 'clock', 'head': 'No bad luck', 'text': 'One slow customer delays one counter.'},
                  {'icon': 'users', 'head': 'No idle staff', 'text': 'A counter never sits empty.'},
                  {'icon': 'scale', 'head': 'Fair order', 'text': 'First to arrive is first served.'}]
        num = {'title': 'What a busy day gives back', 'number': '136', 'unit': 'hours',
               'text': 'of customer time saved in one day.'}
        cmp = {'title': 'Two queues', 'a': {'head': 'Three lines', 'value': '27',
               'unit': 'min', 'text': 'Average wait'}, 'b': {'head': 'One shared line',
               'value': '8', 'unit': 'min', 'text': 'Average wait'}, 'verdict': 'Sharing wins.'}
        bars = {'title': 'Deliveries by depot', 'caption': 'Share of all deliveries', 'data': [
            {'label': 'North', 'value': 12}, {'label': 'Harbour', 'value': 34, 'hi': True},
            {'label': 'East', 'value': 20}]}
        lines = {'title': 'Two lines', 'caption': 'Value', 'series': [
            {'name': 'First', 'points': [[1, 2], [2, 4]]},
            {'name': 'Second', 'hi': True, 'points': [[1, 1], [2, 3]]}]}
        lines4 = {'title': 'Four lines', 'caption': 'Value', 'series': [
            {'name': 'First', 'points': [[1, 2], [2, 4]]},
            {'name': 'Second', 'points': [[1, 1], [2, 3]]},
            {'name': 'Third', 'points': [[1, 3], [2, 2]]},
            {'name': 'Fourth', 'points': [[1, 0], [2, 1]]}]}
        exp = {'title': 'Explore', 'caption': 'Value', 'x': {'label': 'Members', 'min': 0,
               'max': 10, 'start': 2, 'end': 8, 'step': 1}, 'series': [
               {'name': 'First', 'expr': 'x*2', 'hi': True}, {'name': 'Second', 'expr': 'x+1'},
               {'name': 'Third', 'expr': 'x*0.5'}, {'name': 'Fourth', 'expr': '2'}],
               'say': 'At {x}: {a} {b} {c} {d}', 'source': 'Test data'}
        quiz = {'question': 'Which queue is faster?', 'options': ['A', 'B', 'C', 'D'],
                'answer': 1, 'seconds': 15, 'why': 'The shared line is faster.'}
        vote = {'title': 'Which queue would you join?', 'options': ['Three lines',
                'One shared line', 'Not sure'], 'example': [5, 9, 6],
                'verdict': 'Most people pick the shared line.'}
        steps = {'title': 'Switch in one afternoon', 'items': [
            {'when': 'First', 'head': 'Mark one entry', 'text': 'A clear start point.'},
            {'when': 'Second', 'head': 'Guide the line', 'text': 'Rope or floor tape.'},
            {'when': 'Third', 'head': 'Call the next', 'text': 'A light or a raised hand.'}]}
        state = {'text': 'Do not add a counter. Remove two lines.', 'sub': 'Same staff, same customers.'}
        photo = {'title': 'A photo in its place', 'art': 'photo', 'say': 'Photos are packed into the file.'}
        custom = {'title': 'A part made for one deck',
                  'html': '<button type="button" data-live>Tap</button>'}
        thanks = {'title': 'Thank you', 'text': 'Questions?'}
        backup = {'title': 'Backup numbers', 'caption': 'Value',
                  'series': [{'name': 'First', 'points': [[1, 1], [2, 2]]}]}
    slides1 = [
        {'id': 'cover', 'type': 'cover', 'right': '5 minutes'},
        dict({'id': 'points', 'type': 'points', 'title': points[0]['head']}, items=points),
        dict({'id': 'number', 'type': 'number'}, **num),
        dict({'id': 'compare', 'type': 'compare'}, **cmp),
        dict({'id': 'bars', 'type': 'chart'}, **bars),
        dict({'id': 'lines', 'type': 'chart'}, **lines),
        dict({'id': 'lines4', 'type': 'chart'}, **lines4),
        dict({'id': 'explore', 'type': 'explore'}, **exp),
        dict({'id': 'quiz', 'type': 'quiz'}, **quiz),
        dict({'id': 'vote', 'type': 'vote'}, **vote),
    ]
    slides2 = [
        dict({'id': 'steps', 'type': 'steps'}, **steps),
        dict({'id': 'statement', 'type': 'statement'}, **state),
        dict({'id': 'photo', 'type': 'picture'}, **photo),
        dict({'id': 'custom', 'type': 'custom'}, **custom),
        dict({'id': 'thanks', 'type': 'thanks'}, **thanks),
    ]
    return {
        'title': cover, 'subtitle': sub, 'event': event, 'names': names, 'style': 'night-line',
        'lang': lang, 'dir': direction, 'locale': locale, 'minutes': 5, 'words': words,
        'sections': [
            {'title': sec1, 'speaker': speaker, 'slides': slides1},
            {'title': sec2, 'speaker': speaker, 'slides': slides2},
        ],
        'backup': [dict({'id': 'backup', 'type': 'chart'}, **backup)],
    }


def stress_dict(arabic=False):
    """Four-option votes, 2/3-option quizzes, a short statement, Arabic prose."""
    ar_words = deck_dict(True)['words']
    if arabic:
        return {
            'title': 'اختبار', 'style': 'night-line', 'lang': 'ar', 'dir': 'rtl',
            'locale': 'ar-EG', 'minutes': 5, 'words': ar_words,
            'sections': [{'title': 'القسم', 'slides': [
                {'id': 'vote4', 'type': 'vote', 'title': 'أي جزء من الخطة يدفع المجلس ثمنه أولًا؟',
                 'options': [
                     {'head': 'إعادة بناء موقف الميناء والحاجز البحري', 'art': 'photo'},
                     {'head': 'حفر النفق تحت تلة المستشفى', 'art': 'photo'},
                     {'head': 'بناء مستودع جديد في مرسى الشرق'},
                     {'head': 'فتح مسار الواجهة إلى العبارة'}],
                 'example': [12, 19, 7, 15],
                 'verdict': 'معظم الناس يختارون نفق المستشفى أولًا، '
                            'لكن موقف الميناء يفتح أكثر الرحلات المبكرة.'},
                {'id': 'quiz3', 'type': 'quiz',
                 'question': 'أي تغيير يقلل أكثر رحلات السيارات في قسم التلة في السنة الأولى؟',
                 'options': ['فتح نفق المستشفى قبل الفرع الشرقي',
                             'إضافة ترام ثانٍ كل ساعة على خط الميناء',
                             'نقل موقف المتحف أقرب إلى مدخل السوق'],
                 'answer': 0, 'seconds': 15,
                 'why': 'ينقل النفق الحركة العابرة من طريق التلة من الصباح الأول، '
                        'بينما تساعد التغييرات الأخرى عند الأطراف.'},
                {'id': 'quote', 'type': 'quote',
                 'text': 'الوضوح ليس أن تشرح أكثر، بل أن تجعل القرار أسهل.',
                 'who': 'ليلى حسن', 'role': 'مديرة المكتبة'},
                {'id': 'table', 'type': 'table', 'title': 'المقارنة',
                 'columns': ['الفريق', 'قبل (دقيقة)', 'بعد (دقيقة)'],
                 'rows': [['فريق أ', '٣٥', '١٢'], ['فريق ب', '٢٨', '١٤']]},
                {'id': 'short', 'type': 'statement', 'text': 'أصلحه.'},
            ]}],
        }
    return {
        'title': 'Stress', 'style': 'night-line', 'lang': 'en', 'dir': 'ltr',
        'locale': 'en-US', 'minutes': 5,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'vote4', 'type': 'vote', 'title': 'Which part should be paid for first?',
             'options': [
                 {'head': 'Rebuild the harbour stop and sea wall', 'art': 'photo'},
                 {'head': 'Dig the tunnel under the hospital hill', 'art': 'photo'},
                 {'head': 'Build a new depot at East Marina'},
                 {'head': 'Open the seafront path to the ferry'}],
             'example': [12, 19, 7, 15],
             'verdict': 'Most people choose the hospital tunnel first, '
                        'but the harbour stop unlocks the most early journeys.'},
            {'id': 'compare', 'type': 'compare', 'title': 'Two queues', 'hi': 'a',
             'a': {'head': 'Three lines', 'value': '27', 'unit': 'min',
                   'text': 'Average wait'},
             'b': {'head': 'One shared line', 'value': '8', 'unit': 'min',
                   'text': 'Average wait'},
             'verdict': 'Sharing wins.'},
            {'id': 'quiz3', 'type': 'quiz',
             'question': 'What did the log show about Saturday loans?',
             'options': ['They were lower than Friday', 'They were the busiest day of the week',
                         'They matched Monday exactly'],
             'answer': 1, 'seconds': 15,
             'why': 'Saturday is when volunteers open the door, so everyone comes at once.'},
            {'id': 'quiz2', 'type': 'quiz', 'question': 'One?', 'options': ['Yes', 'No'],
             'answer': 0, 'seconds': 0, 'why': 'Yes.'},
            {'id': 'short', 'type': 'statement', 'text': 'Fix it.'},
        ]}],
    }


def build_data(parent, name, data):
    folder = parent / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                      encoding='utf-8')
    (folder / 'custom.js').write_text(CUSTOM_JS, encoding='utf-8')
    return _build(folder, parent / f'{name}.html')


def _build(folder, out):
    proc = subprocess.run(
        [sys.executable, str(KIT / 'scripts' / 'build.py'), str(folder),
         '--style', 'night-line', '-o', str(out)],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-1000:])
    return out


def build_fixture(parent, name):
    return _build(KIT / 'tests' / 'decks' / name, parent / f'{name}.html')


def build_deck(parent, name, arabic=False, custom_css=None):
    folder = parent / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck_dict(arabic), ensure_ascii=False, indent=1),
                                      encoding='utf-8')
    (folder / 'custom.js').write_text(CUSTOM_JS, encoding='utf-8')
    if custom_css:
        (folder / 'custom.css').write_text(custom_css, encoding='utf-8')
    return _build(folder, parent / f'{name}.html')


def line_words(page, selector):
    """The words on the last rendered line of the first match of selector."""
    return page.evaluate("""(sel) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const node = [...el.childNodes].find(n => n.nodeType === 3 && n.textContent.trim());
      if (!node) return null;
      const text = node.textContent;
      const range = document.createRange();
      const lines = [];
      let pos = 0;
      for (const part of text.split(/(\\s+)/)) {
        if (part.trim()) {
          range.setStart(node, pos);
          range.setEnd(node, pos + part.length);
          const r = range.getBoundingClientRect();
          let line = lines.find(l => Math.abs(l.top - r.top) < 4);
          if (!line) { line = {top: r.top, words: []}; lines.push(line); }
          line.words.push(part);
        }
        pos += part.length;
      }
      lines.sort((a, b) => a.top - b.top);
      return lines.length ? lines[lines.length - 1].words : [];
    }""", selector)


class NightLineStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as err:
            raise unittest.SkipTest(f'Playwright not available: {err}')
        cls.tmp = tempfile.TemporaryDirectory(prefix='night-line-')
        cls.dir = Path(cls.tmp.name)
        cls.en = build_deck(cls.dir, 'compact-en')
        cls.ar = build_deck(cls.dir, 'compact-ar', arabic=True)
        cls.stress = build_data(cls.dir, 'stress', stress_dict())
        cls.stress_ar = build_data(cls.dir, 'stress-ar', stress_dict(arabic=True))
        cls.full = build_fixture(cls.dir, 'full')
        cls.full_ar = build_fixture(cls.dir, 'full-ar')
        cls.brand = {}
        for name, (brand, ink, lit, on) in BRANDS.items():
            css = (f'#stage{{--brand:{brand};--brand-ink:{ink};'
                   f'--brand-lit:{lit};--brand-on:{on}}}\n')
            cls.brand[name] = build_deck(cls.dir, f'brand-{name}', custom_css=css)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, 'browser', None):
            cls.browser.close()
            cls.pw.stop()
            cls.tmp.cleanup()

    def open(self, html, forced=False):
        page = self.browser.new_page(viewport={'width': 1920, 'height': 1080})
        if forced:
            page.emulate_media(forced_colors='active')
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(html.resolve().as_uri())
        page.wait_for_function('document.documentElement.dataset.ready')
        page.wait_for_timeout(200)
        self.addCleanup(page.close)
        self.addCleanup(lambda: self.assertEqual(errors, [], 'page errors'))
        return page

    def show(self, page, slide_id=None, slide_type=None):
        idx = page.evaluate(
            '([id,t]) => KIT.L.findIndex(s => id ? s.id === id : s.type === t)',
            [slide_id, slide_type])
        self.assertGreaterEqual(idx, 0, f'slide not found: {slide_id or slide_type}')
        page.evaluate(f'KIT.show({idx}, {{full: true}})')
        page.wait_for_timeout(300)
        return idx

    def test_tokens_and_contract(self):
        css = (STYLE / 'style.css').read_text(encoding='utf-8')
        js = (STYLE / 'style.js').read_text(encoding='utf-8')
        block = re.search(r'#stage\s*\{([^}]*)\}', css, re.S).group(1)
        tokens = {k: v.strip() for k, v in re.findall(r'(--[\w-]+)\s*:\s*([^;]+);', block)}
        required = {'--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi', '--bar',
                    '--panel', '--focus', '--c1', '--c2', '--c3', '--c4',
                    '--ct1', '--ct2', '--ct3', '--ct4'}
        self.assertLessEqual(required, set(tokens))
        for key in ('--hi', '--hit'):
            self.assertEqual(tokens[key], 'var(--brand-lit,#FFC845)')
        for key in ('--hi', '--hit', '--onhi', '--focus'):
            self.assertTrue(tokens[key].startswith('#') or 'var(--' in tokens[key])
        series = [hex_rgb(tokens[f'--c{i}']) for i in range(1, 5)]
        text_series = [hex_rgb(tokens[f'--ct{i}']) for i in range(1, 5)]
        hi_list = [hex_rgb(DEFAULT_HI)] + [hex_rgb(v[2]) for v in BRANDS.values()]
        for i in range(4):
            for j in range(i + 1, 4):
                self.assertGreater(delta_e(series[i], series[j]), 20,
                                   'series colours must differ clearly')
            for hi in hi_list:
                self.assertGreater(delta_e(series[i], hi), 20,
                                   'a series colour is too close to the highlight')
            for ground in ('--bg', '--panel'):
                self.assertGreaterEqual(
                    contrast(text_series[i], hex_rgb(tokens[ground])), 4.5,
                    f'--ct{i + 1} must be readable on {ground}')
        onhi = hex_rgb(tokens['--onhi'])
        for hi in hi_list:
            self.assertGreaterEqual(contrast(onhi, hi), 4.5, 'text on highlight fill')
        self.assertGreaterEqual(contrast(hex_rgb(tokens['--ink']), hex_rgb(tokens['--bg'])), 4.5)
        self.assertGreaterEqual(contrast(hex_rgb(tokens['--sub']), hex_rgb(tokens['--bg'])), 4.5)
        self.assertGreaterEqual(contrast(hex_rgb(tokens['--focus']), hex_rgb(tokens['--bg'])), 3)
        self.assertEqual(len(re.findall(r'#ffc845', css, re.I)), 2)
        self.assertNotIn('#ffc845', js.lower())
        self.assertNotIn('#ff8fa3', css.lower())
        self.assertIn('Outfit,Cairo,sans-serif', css)
        self.assertIn('Figtree,Cairo,sans-serif', css)
        self.assertIn('Outfit,Cairo,sans-serif', js)
        clean = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        physical = re.findall(
            r'(?<![\w-])(?:left|right|margin-left|margin-right|padding-left|padding-right)\s*:',
            clean)
        self.assertEqual(physical, [], 'use logical properties for positions')
        self.assertIn('#stage :focus-visible', css)
        self.assertIn('var(--focus)', css)
        self.assertIn('transform:scaleX(-1)', css)
        self.assertIn('[dir="rtl"] .slide{line-height', css)

    def test_number_shape_is_not_a_gauge(self):
        page = self.open(self.en)
        self.show(page, 'number')
        info = page.evaluate("""() => {
          const big = document.querySelector('.slide.on .one .big');
          const b = getComputedStyle(big, '::before');
          const a = getComputedStyle(big, '::after');
          const sides = s => [s.borderTopWidth, s.borderRightWidth,
                              s.borderBottomWidth, s.borderLeftWidth]
            .map(v => parseFloat(v) || 0);
          return {bSides: sides(b), aSides: sides(a),
            bBorder: b.borderTopStyle, aBorder: a.borderTopStyle,
            bBg: b.backgroundImage, aBg: a.backgroundImage,
            w: parseFloat(a.width), h: parseFloat(a.height)};
        }""")
        self.assertEqual(max(info['bSides']), 0, 'no ring border')
        self.assertEqual(max(info['aSides']), 0)
        self.assertIn('radial-gradient', info['bBg'])
        self.assertIn('linear-gradient', info['aBg'])
        self.assertLessEqual(info['h'], 12)
        self.assertGreater(info['w'] / info['h'], 10, 'the mark is a line, not a ring')

    def test_vote_percentage_readable_at_every_share(self):
        page = self.open(self.en)
        self.show(page, 'vote')
        info = page.evaluate("""() => {
          const vo = document.querySelector('.slide.on .vo');
          const bar = vo.querySelector('.bar');
          const b = bar.querySelector('b');
          vo.classList.add('win');
          const out = [];
          for (let p = 0; p <= 100; p++) {
            vo.style.setProperty('--v', p / 100);
            const cs = getComputedStyle(b);
            out.push([p, cs.color, cs.backgroundColor, cs.zIndex,
              parseFloat(cs.width), parseFloat(cs.height)]);
          }
          const br = bar.getBoundingClientRect();
          return {out, bar: [br.left, br.right, br.top, br.bottom],
            box: b.getBoundingClientRect().toJSON()};
        }""")
        fill = css_rgb(DEFAULT_HI)
        self.assertTrue(all(item[1] and item[2] for item in info['out']))
        for p, fg, bg, z, w, h in info['out']:
            alpha = re.search(r'rgba\([^)]*,\s*([\d.]+)\)', bg)
            self.assertFalse(alpha and float(alpha.group(1)) < 1, f'chip is opaque at {p}%')
            self.assertGreaterEqual(contrast(css_rgb(fg), css_rgb(bg)), 4.5,
                                    f'percentage contrast at {p}%')
            self.assertGreaterEqual(int(float(z or 0)), 1)
            self.assertGreater(w, 40)
            self.assertGreater(h, 40)
        self.assertGreaterEqual(contrast(css_rgb(info['out'][100][2]), fill), 4.5)
        box = info['box']
        bar = info['bar']
        self.assertGreaterEqual(box['left'], bar[0] - 2)
        self.assertLessEqual(box['right'], bar[1] + 2)
        self.assertGreaterEqual(box['top'], bar[2] - 2)
        self.assertLessEqual(box['bottom'], bar[3] + 2)

    def test_shape_and_label_cues(self):
        page = self.open(self.en)
        self.show(page, 'quiz')
        quiz = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const ok = el.querySelector('.rev .opts .ok');
          const mark = ok.querySelector('.mark');
          const after = getComputedStyle(ok.querySelector('.t'), '::after');
          const k = getComputedStyle(ok.querySelector('.k'));
          const hi = getComputedStyle(document.getElementById('stage'))
            .getPropertyValue('--hi').trim();
          const cue = mark && !mark.hidden ? {
            kind: 'mark', sign: mark.querySelector('.sg').textContent.trim(),
            word: mark.querySelector('.wd') ? mark.querySelector('.wd').textContent.trim() : '',
            color: getComputedStyle(mark).color
          } : {
            kind: 'pseudo', content: after.content,
            border: after.borderBottomColor,
            w: parseFloat(after.width), h: parseFloat(after.height)
          };
          return {okBorder: getComputedStyle(ok).borderTopColor,
            kBg: k.backgroundColor, kColor: k.color, cue, hi};
        }""")
        if quiz['cue']['kind'] == 'mark':
            self.assertTrue(quiz['cue']['sign'])
            self.assertTrue(quiz['cue']['word'])
            self.assertGreaterEqual(
                contrast(css_rgb(quiz['cue']['color']), hex_rgb('#0A1531')), 3)
        else:
            self.assertEqual(quiz['cue']['content'], '""')
            self.assertEqual(css_rgb(quiz['cue']['border']), css_rgb(quiz['hi']))
            self.assertGreater(quiz['cue']['w'], 0)
            self.assertGreater(quiz['cue']['h'], 0)
        self.assertEqual(css_rgb(quiz['kBg']), css_rgb(quiz['hi']))
        self.assertEqual(css_rgb(quiz['kColor']), hex_rgb('#0A1430'))

        self.show(page, 'vote')
        vote = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const win = el.querySelector('.vo.win');
          const lose = [...el.querySelectorAll('.vo')].find(v => !v.classList.contains('win'));
          const wv = win.querySelector('.vwin');
          const lv = lose.querySelector('.vwin');
          const fill = getComputedStyle(win.querySelector('.bar i'));
          const note = el.querySelector('.verdict .vnote .ex-label');
          const noteEl = el.querySelector('.verdict .vnote');
          const cards = [...el.querySelectorAll('.vo')].map(v => v.getBoundingClientRect());
          const verdict = el.querySelector('.verdict').getBoundingClientRect();
          const wcs = getComputedStyle(wv);
          const lcs = getComputedStyle(lv);
          return {tick: getComputedStyle(win.querySelector('h3'), '::after').content,
            border: getComputedStyle(win).borderTopColor,
            bg: fill.backgroundColor, img: fill.backgroundImage,
            loseImg: getComputedStyle(lose.querySelector('.bar i')).backgroundImage,
            wDisp: wcs.display, wVis: wcs.visibility, wText: wv.textContent.trim(),
            wFont: parseFloat(wcs.fontSize),
            loseShown: lcs.display !== 'none' && lcs.visibility === 'visible',
            note: note.textContent.trim(), noteVis: getComputedStyle(noteEl).visibility,
            noteFont: parseFloat(getComputedStyle(noteEl).fontSize),
            verdictBelow: verdict.top >= Math.max(...cards.map(r => r.bottom)) - 1};
        }""")
        self.assertEqual(vote['tick'], 'none', 'the old tick is gone')
        self.assertEqual(vote['border'], 'rgb(255, 200, 69)')
        self.assertEqual(vote['bg'], 'rgb(255, 200, 69)')
        self.assertIn('repeating-linear-gradient', vote['img'])
        self.assertNotIn('repeating-linear-gradient', vote['loseImg'])
        self.assertNotEqual(vote['wDisp'], 'none', 'the winner word is shown')
        self.assertEqual(vote['wVis'], 'visible')
        self.assertTrue(vote['wText'])
        self.assertGreaterEqual(vote['wFont'], 26)
        self.assertFalse(vote['loseShown'], 'only the winner gets the word')
        self.assertEqual(vote['note'], 'Example votes')
        self.assertEqual(vote['noteVis'], 'visible')
        self.assertGreaterEqual(vote['noteFont'], 26)
        self.assertTrue(vote['verdictBelow'], 'verdict clears the cards')

        self.show(page, 'bars')
        bars = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const rects = [...el.querySelectorAll('.cht rect')];
          const hi = rects.filter(r => r.getAttribute('fill') === 'url(#nl-hatch)');
          const lo = rects.filter(r => r.getAttribute('fill') !== 'url(#nl-hatch)');
          const pat = document.querySelector('#nl-hatch line');
          const ham = document.querySelector('#nl-hatch rect');
          return {hiCount: hi.length, hiStroke: hi.map(r => getComputedStyle(r).strokeWidth),
            loStroke: lo.map(r => getComputedStyle(r).strokeWidth),
            patStroke: pat ? getComputedStyle(pat).stroke : null,
            patFill: ham ? getComputedStyle(ham).fill : null,
            labels: [...el.querySelectorAll('.cht text')].map(t => getComputedStyle(t).fill)};
        }""")
        self.assertEqual(bars['hiCount'], 1, 'highlighted bar is hatched')
        self.assertEqual(bars['hiStroke'], ['6px'])
        self.assertTrue(all(s == '5px' for s in bars['loStroke']))
        self.assertEqual(css_rgb(bars['patStroke']), hex_rgb(DEFAULT_HI))
        self.assertIn('rgb(255, 200, 69)', bars['labels'])

        self.show(page, 'lines')
        lines = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const paths = [...el.querySelectorAll('.cht path.dr')].map(p => ({
            s: getComputedStyle(p).stroke, w: getComputedStyle(p).strokeWidth,
            m: getComputedStyle(p).markerEnd}));
          const labels = [...el.querySelectorAll('.cht text')].map(t => ({
            txt: t.textContent, fill: getComputedStyle(t).fill,
            weight: getComputedStyle(t).fontWeight}));
          const mk = document.querySelector('#nl-mark path');
          return {paths, labels, markFill: mk ? getComputedStyle(mk).fill : null};
        }""")
        hi_paths = [p for p in lines['paths'] if p['s'] == 'rgb(255, 200, 69)']
        self.assertEqual(len(hi_paths), 1)
        self.assertEqual(hi_paths[0]['w'], '9px')
        self.assertIn('nl-mark', hi_paths[0]['m'])
        self.assertIn('nl-mark', hi_paths[0]['m'])
        self.assertEqual(css_rgb(lines['markFill']), hex_rgb(DEFAULT_HI))
        hi_lbl = [l for l in lines['labels'] if l['fill'] == 'rgb(255, 200, 69)']
        self.assertEqual(len(hi_lbl), 1, 'highlight label takes --hit')
        self.assertEqual(hi_lbl[0]['weight'], '800')

        self.show(page, 'lines4')
        four = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          return [...el.querySelectorAll('.cht path.dr')].map(p => getComputedStyle(p).stroke);
        }""")
        self.assertEqual(len(four), 4)
        self.assertEqual(len(set(four)), 4, 'four lines use four colours')
        for colour in four:
            self.assertGreater(delta_e(css_rgb(colour), hex_rgb(DEFAULT_HI)), 20)
            self.assertGreaterEqual(
                contrast(css_rgb(colour), hex_rgb('#0A1531')), 3)

        self.show(page, 'explore')
        exp = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const hiPath = [...el.querySelectorAll('.cht path.dr')]
            .find(p => getComputedStyle(p).stroke === 'rgb(255, 200, 69)');
          const lv = [...el.querySelectorAll('.lv')].map(e =>
            [e.className, getComputedStyle(e).color, e.textContent]);
          const dot = el.querySelector('.mk circle');
          return {marker: hiPath ? getComputedStyle(hiPath).markerEnd : null,
            dot: dot ? getComputedStyle(dot).fill : null, lv,
            c1: getComputedStyle(document.getElementById('stage'))
              .getPropertyValue('--c1').trim()};
        }""")
        self.assertIn('nl-mark', exp['marker'])
        self.assertEqual(css_rgb(exp['dot']), hex_rgb(DEFAULT_HI))
        self.assertEqual(len(exp['lv']), 5)

    def test_brand_accent_reaches_highlights(self):
        for name, (_brand, _ink, lit, _on) in BRANDS.items():
            with self.subTest(brand=name):
                lit_rgb = hex_rgb(lit)
                lit_css = f'rgb({lit_rgb[0]}, {lit_rgb[1]}, {lit_rgb[2]})'
                page = self.open(self.brand[name])
                hi = page.evaluate("""() => {
                  const c = getComputedStyle(document.getElementById('stage'));
                  return [c.getPropertyValue('--hi').trim(), c.getPropertyValue('--hit').trim()];
                }""")
                self.assertEqual(css_rgb(hi[0]), lit_rgb)
                self.assertEqual(css_rgb(hi[1]), lit_rgb)
                self.show(page, 'cover')
                cover = page.evaluate("""() => {
                  const p = document.querySelector('.slide.on .art .gd');
                  return {stroke: getComputedStyle(p).stroke,
                    filt: p.parentElement.getAttribute('filter')};
                }""")
                self.assertEqual(css_rgb(cover['stroke']), lit_rgb)
                self.assertEqual(cover['filt'], 'url(#glow)')
                self.assertNotEqual(lit_rgb, hex_rgb(DEFAULT_HI))

                self.show(page, slide_type='section')
                sec = page.evaluate("""() => {
                  const el = document.querySelector('.slide.on');
                  const circle = el.querySelector('.art circle[r="96"]');
                  const text = el.querySelector('.art text');
                  return {stroke: getComputedStyle(circle).stroke,
                    fill: getComputedStyle(text).fill,
                    nx: getComputedStyle(el.querySelector('.nx')).color};
                }""")
                self.assertEqual(css_rgb(sec['stroke']), lit_rgb)
                self.assertEqual(css_rgb(sec['fill']), lit_rgb)
                self.assertEqual(css_rgb(sec['nx']), lit_rgb)

                self.show(page, 'number')
                num = page.evaluate("""() => getComputedStyle(
                  document.querySelector('.slide.on .one .big'), '::after').backgroundImage""")
                self.assertIn(lit_css, num)
                self.show(page, 'compare')
                cmp = page.evaluate("""() => {
                  const el = document.querySelector('.slide.on');
                  return [getComputedStyle(el.querySelector('.side.hi .val b')).color,
                    getComputedStyle(el.querySelector('.side.hi h3')).color];
                }""")
                self.assertEqual(css_rgb(cmp[0]), lit_rgb)
                self.assertEqual(css_rgb(cmp[1]), lit_rgb)

                self.show(page, 'bars')
                bars = page.evaluate("""() => {
                  const pat = document.querySelector('#nl-hatch line');
                  const ham = document.querySelector('#nl-hatch rect');
                  const texts = [...document.querySelectorAll('.slide.on .cht text')]
                    .map(t => getComputedStyle(t).fill);
                  return {stroke: getComputedStyle(pat).stroke,
                    fill: getComputedStyle(ham).fill, texts};
                }""")
                self.assertEqual(css_rgb(bars['stroke']), lit_rgb)
                self.assertEqual(css_rgb(bars['fill']), lit_rgb)
                self.assertIn(lit_css, bars['texts'])

                self.show(page, 'lines')
                lines = page.evaluate("""(lit) => {
                  const el = document.querySelector('.slide.on');
                  const hi = [...el.querySelectorAll('.cht path.dr')]
                    .find(p => getComputedStyle(p).stroke === lit);
                  const mk = document.querySelector('#nl-mark path');
                  const labels = [...el.querySelectorAll('.cht text')]
                    .map(t => getComputedStyle(t).fill);
                  return {hi: hi ? getComputedStyle(hi).stroke : null,
                    mark: getComputedStyle(mk).fill, labels};
                }""", lit_css)
                self.assertEqual(css_rgb(lines['hi']), lit_rgb)
                self.assertEqual(css_rgb(lines['mark']), lit_rgb)
                self.assertIn(lit_css, lines['labels'])

                self.show(page, 'quiz')
                quiz = page.evaluate("""() => {
                  const el = document.querySelector('.slide.on');
                  const ok = el.querySelector('.rev .opts .ok');
                  const k = ok.querySelector('.k');
                  const mark = ok.querySelector('.mark');
                  const chk = getComputedStyle(ok.querySelector('.t'), '::after');
                  const cue = mark && !mark.hidden ? getComputedStyle(mark).color
                    : chk.borderBottomColor;
                  return {bg: getComputedStyle(k).backgroundColor,
                    color: getComputedStyle(k).color, cue};
                }""")
                self.assertEqual(css_rgb(quiz['bg']), lit_rgb)
                self.assertEqual(css_rgb(quiz['color']), hex_rgb('#0A1430'))
                self.assertEqual(css_rgb(quiz['cue']), lit_rgb)
                self.assertGreaterEqual(contrast(css_rgb(quiz['color']), lit_rgb), 4.5)

                self.show(page, 'vote')
                vote = page.evaluate("""() => {
                  const el = document.querySelector('.slide.on');
                  const win = el.querySelector('.vo.win');
                  const fill = getComputedStyle(win.querySelector('.bar i'));
                  const chip = getComputedStyle(win.querySelector('.bar b'));
                  const wv = win.querySelector('.vwin');
                  return {border: getComputedStyle(win).borderTopColor,
                    label: wv.textContent.trim(),
                    labelVis: getComputedStyle(wv).visibility,
                    bg: fill.backgroundColor, img: fill.backgroundImage,
                    fg: chip.color, chipBg: chip.backgroundColor};
                }""")
                self.assertEqual(css_rgb(vote['border']), lit_rgb)
                self.assertTrue(vote['label'])
                self.assertEqual(vote['labelVis'], 'visible')
                self.assertEqual(css_rgb(vote['bg']), lit_rgb)
                self.assertIn('repeating-linear-gradient', vote['img'])
                self.assertGreaterEqual(
                    contrast(css_rgb(vote['fg']), css_rgb(vote['chipBg'])), 4.5)

    def test_focus_ring_and_fonts(self):
        page = self.open(self.en)
        idx = page.evaluate("KIT.els.findIndex(e => e.id === 'vote')")
        page.evaluate('(i) => KIT.show(i)', idx)
        page.wait_for_function('!KIT.state().playing', timeout=5000)
        page.focus('.slide.on .tal button')
        ring = page.evaluate("""() => {
          const c = getComputedStyle(document.activeElement);
          const stage = getComputedStyle(document.getElementById('stage'));
          return {style: c.outlineStyle, width: c.outlineWidth,
            color: c.outlineColor, offset: c.outlineOffset, shadow: c.boxShadow,
            focus: stage.getPropertyValue('--focus').trim(),
            bg: stage.getPropertyValue('--bg').trim(),
            slideFont: getComputedStyle(document.querySelector('.slide')).fontFamily,
            h1Font: getComputedStyle(document.querySelector('h1')).fontFamily};
        }""")
        self.assertEqual(ring['style'], 'solid')
        self.assertEqual(ring['width'], '5px')
        self.assertEqual(css_rgb(ring['color']), hex_rgb(ring['focus']))
        self.assertGreaterEqual(float(ring['offset'].replace('px', '')), 1)
        self.assertIn('rgb(5, 10, 25)', ring['shadow'])
        self.assertGreaterEqual(contrast(hex_rgb(ring['focus']), hex_rgb(ring['bg'])), 3)
        self.assertLess(ring['slideFont'].index('Figtree'), ring['slideFont'].index('Cairo'))
        self.assertLess(ring['h1Font'].index('Outfit'), ring['h1Font'].index('Cairo'))

        self.show(page, 'explore')
        page.focus('.slide.on .knb')
        knob = page.evaluate("""() => {
          const c = getComputedStyle(document.activeElement);
          return {tag: document.activeElement.className, style: c.outlineStyle,
            color: c.outlineColor, shadow: c.boxShadow};
        }""")
        self.assertEqual(knob['style'], 'solid')
        self.assertEqual(css_rgb(knob['color']), hex_rgb(ring['focus']))
        self.assertNotEqual(knob['shadow'], 'none')

    def test_rtl_every_slide_type(self):
        page = self.open(self.ar)
        self.assertEqual(page.evaluate('document.documentElement.dir'), 'rtl')
        data = page.evaluate("""() => KIT.L.map((s, i) => ({
          i, id: KIT.els[i].id, type: s.type}))""")
        types = {row['type'] for row in data}
        self.assertLessEqual(
            {'cover', 'section', 'points', 'number', 'compare', 'chart', 'explore',
             'quiz', 'vote', 'steps', 'statement', 'picture', 'custom', 'thanks'}, types)
        for row in data:
            i, sid, kind = row['i'], row['id'], row['type']
            page.evaluate(f'KIT.show({i}, {{full: true}})')
            page.wait_for_timeout(120)
            info = page.evaluate("""() => {
              const el = document.querySelector('.slide.on');
              const stage = document.getElementById('stage');
              const k = stage.getBoundingClientRect().width / 1920;
              const outside = [];
              const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
              let node;
              while ((node = tw.nextNode())) {
                const text = node.textContent.trim();
                const parent = node.parentElement;
                if (!text || !parent || parent.closest('svg')) continue;
                const cs = getComputedStyle(parent);
                if (cs.visibility === 'hidden' || cs.display === 'none') continue;
                const range = document.createRange();
                range.selectNodeContents(node);
                for (const r of range.getClientRects()) {
                  if (r.width < 2) continue;
                  const l = r.left / k, rt = r.right / k;
                  const top = r.top / k, bot = r.bottom / k;
                  if (l < -4 || rt > 1924 || top < -4 || bot > 1084) {
                    outside.push([text.slice(0, 28), Math.round(l), Math.round(rt),
                                  Math.round(top), Math.round(bot)]);
                  }
                }
              }
              const artSvg = el.querySelector('.art svg');
              const art = artSvg ? artSvg : null;
              const artParts = art ? [...art.querySelectorAll('.gd, .ln, circle, text')]
                .map(e => e.getBoundingClientRect())
                .filter(r => r.width > 0 && r.height > 0) : [];
              const artRight = artParts.length ?
                Math.max(...artParts.map(r => r.right)) / k : 0;
              const title = el.querySelector('h1, h2');
              const titleRect = title ? title.getBoundingClientRect() : null;
              const overflow = [...el.querySelectorAll('[data-over="1"]')].length;
              const miss = [...el.querySelectorAll('.miss')].length;
              const say = el.querySelector('.say');
              const big = el.querySelector('.one .big');
              const overlapNum = big && say && (() => {
                const a = big.getBoundingClientRect(), b = say.getBoundingClientRect();
                return a.left < b.right - 4 && b.left < a.right - 4 &&
                  a.top < b.bottom - 4 && b.top < a.bottom - 4;
              })();
              const check = (sel) => {
                const e = el.querySelector(sel);
                if (!e) return null;
                const cs = getComputedStyle(e);
                return [parseFloat(cs.lineHeight) / parseFloat(cs.fontSize),
                        cs.letterSpacing];
              };
              return {
                outside, overflow, miss, overlapNum,
                artTransform: art ? getComputedStyle(art).transform : null,
                numeralTransform: el.querySelector('.art text') ?
                  getComputedStyle(el.querySelector('.art text')).transform : null,
                numeral: el.querySelector('.art text') ?
                  el.querySelector('.art text').textContent : null,
                artRight, titleLeft: titleRect ? titleRect.left / k : null,
                lhH1: check('h1'), lhH2: check('h2'), lhSay: check('.say'),
                lhSub: check('.sub'), lhPts: check('.pts p'), lhStp: check('.stp p'),
                lhOpt: check('.opts li'), lhVerdict: check('.verdict'),
                lhWho: check('.who'), lhBig: check('.one .big b'),
                lhVal: check('.val b'), lhFigSay: check('.fig~.say'),
                spacing: ['.t-statement .say', 'h1', 'h2'].map(s => {
                  const e = el.querySelector(s);
                  return e ? getComputedStyle(e).letterSpacing : null;
                }),
                slideFont: getComputedStyle(el).fontFamily,
                h2Font: title ? getComputedStyle(title).fontFamily : null,
              };
            }""")
            self.assertEqual(info['outside'], [], f'{sid}: text runs off the slide')
            self.assertEqual(info['overflow'], 0, f'{sid}: a text box overflows')
            self.assertEqual(info['miss'], 0, f'{sid}: missing drawing')
            self.assertFalse(info['overlapNum'], f'{sid}: number and text overlap')
            if kind in ('cover', 'thanks', 'section'):
                self.assertIn('matrix(-1', info['artTransform'], f'{sid}: art mirrors')
                self.assertIsNotNone(info['titleLeft'])
                self.assertLessEqual(info['artRight'], info['titleLeft'] + 2,
                                     f'{sid}: art covers the title')
                if kind == 'section':
                    self.assertIn('matrix(-1', info['numeralTransform'])
                    self.assertRegex(info['numeral'], r'^[0-9٠-٩]+$')
            for key in ('lhH1', 'lhH2', 'lhSay', 'lhSub', 'lhPts', 'lhStp', 'lhOpt',
                        'lhVerdict', 'lhWho', 'lhBig', 'lhVal', 'lhFigSay'):
                if info[key] is not None:
                    self.assertGreaterEqual(info[key][0], 1.05,
                                            f'{sid}: {key} line height suits Arabic')
            for spacing in info['spacing']:
                if spacing is not None:
                    self.assertIn(spacing, ('normal', '0px'), f'{sid}: no tight tracking')
            self.assertLess(info['slideFont'].index('Figtree'),
                            info['slideFont'].index('Cairo'))
            if info['h2Font']:
                self.assertLess(info['h2Font'].index('Outfit'),
                                info['h2Font'].index('Cairo'))


    def test_vote_four_options_and_result_layout(self):
        page = self.open(self.stress)
        idx = page.evaluate("KIT.L.findIndex(s => s.id === 'vote4')")
        page.evaluate('(i) => KIT.show(i)', idx)
        page.wait_for_function('!KIT.state().playing', timeout=5000)
        before = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const cards = [...el.querySelectorAll('.vo')];
          const na = cards.filter(v => v.classList.contains('na'));
          const gaps = na.map(v => rect(v.querySelector('.tal'))[1] -
            rect(v.querySelector('h3'))[3]);
          const vis = [...el.querySelectorAll('.vwin')].filter(v =>
            getComputedStyle(v).display !== 'none' &&
            getComputedStyle(v).visibility === 'visible').length;
          const bars = [...el.querySelectorAll('.vo.na .bar')].every(b =>
            getComputedStyle(b).display === 'none');
          const talOut = cards.filter(v => {
            const vr = rect(v);
            return [...v.querySelectorAll('.tal button, .tal .cnt')].some(c => {
              const cr = rect(c);
              return cr[0] < vr[0] - 1 || cr[2] > vr[2] + 1;
            });
          }).length;
          return {gaps, vis, bars, na: na.length, talOut};
        }""")
        self.assertGreater(before['na'], 0)
        self.assertLessEqual(max(before['gaps']), 60, 'heading and counter stay together')
        self.assertEqual(before['vis'], 0, 'no winner word before the result')
        self.assertTrue(before['bars'], 'empty bars are hidden before the result')
        self.assertEqual(before['talOut'], 0, 'counters stay inside their cards')

        self.show(page, 'vote4')
        info = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const cards = [...el.querySelectorAll('.vo')];
          const headOut = cards.filter(v => {
            const h = v.querySelector('h3'), vr = rect(v), hr = rect(h);
            return h.scrollWidth > h.clientWidth + 1 || hr[0] < vr[0] - 1 || hr[2] > vr[2] + 1;
          }).length;
          const artOut = cards.filter(v => {
            const va = v.querySelector('.va'), svg = v.querySelector('.va svg');
            if (!svg) return false;
            const ar = rect(va), sr = rect(svg);
            return sr[0] < ar[0] - 2 || sr[2] > ar[2] + 2 ||
              sr[1] < ar[1] - 2 || sr[3] > ar[3] + 2;
          }).length;
          const cardsBottom = Math.max(...cards.map(v => rect(v)[3]));
          const verdict = rect(el.querySelector('.verdict'));
          const note = rect(el.querySelector('.verdict .vnote'));
          const win = el.querySelector('.vo.win');
          const wv = getComputedStyle(win.querySelector('.vwin'));
          const lose = cards.find(v => !v.classList.contains('win'));
          const lw = getComputedStyle(lose.querySelector('.vwin'));
          return {headOut, artOut, cardsBottom, verdict, note,
            tick: getComputedStyle(win.querySelector('h3'), '::after').content,
            label: win.querySelector('.vwin').textContent.trim(),
            labelVis: wv.visibility, labelFont: parseFloat(wv.fontSize),
            loseShown: lw.display !== 'none' && lw.visibility === 'visible',
            noteText: el.querySelector('.vnote .ex-label').textContent.trim(),
            noteFont: parseFloat(getComputedStyle(el.querySelector('.vnote')).fontSize)};
        }""")
        self.assertEqual(info['headOut'], 0, 'headings stay inside their cards')
        self.assertEqual(info['artOut'], 0, 'drawings stay inside their area')
        self.assertTrue(info['tick'] == 'none', 'the old tick is gone')
        self.assertTrue(info['label'])
        self.assertEqual(info['labelVis'], 'visible')
        self.assertGreaterEqual(info['labelFont'], 26)
        self.assertFalse(info['loseShown'], 'only the winner gets the word')
        self.assertEqual(info['noteText'], 'Example votes')
        self.assertGreaterEqual(info['noteFont'], 26)
        self.assertGreaterEqual(info['verdict'][1], info['cardsBottom'] - 1)
        self.assertGreaterEqual(info['note'][1], info['cardsBottom'] - 1)

    def test_compare_highlight_follows_hi_class(self):
        page = self.open(self.stress)
        self.show(page, 'compare')
        state = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const hit = getComputedStyle(document.getElementById('stage'))
            .getPropertyValue('--hit').trim();
          const sides = [...el.querySelectorAll('.side')];
          const read = () => sides.map(s => [
            s.classList.contains('hi'), s.className,
            getComputedStyle(s.querySelector('h3')).color,
            getComputedStyle(s.querySelector('.val b')).color]);
          const first = read();
          const a = sides.find(s => s.classList.contains('a'));
          const b = sides.find(s => s.classList.contains('b'));
          a.classList.remove('hi');
          b.classList.add('hi');
          const moved = read();
          a.classList.remove('hi');
          b.classList.remove('hi');
          const none = read();
          return {hit, first, moved, none};
        }""")
        gold = css_rgb(state['hit'])
        self.assertEqual([s[0] for s in state['first']], [True, False], 'hi comes from the class')
        self.assertEqual(css_rgb(state['first'][0][2]), gold)
        self.assertEqual(css_rgb(state['first'][0][3]), gold)
        self.assertNotEqual(css_rgb(state['first'][1][2]), gold)
        self.assertNotEqual(css_rgb(state['first'][1][3]), gold)
        self.assertEqual([s[0] for s in state['moved']], [False, True])
        self.assertNotEqual(css_rgb(state['moved'][0][2]), gold)
        self.assertEqual(css_rgb(state['moved'][1][3]), gold)
        for row in state['none']:
            self.assertNotEqual(css_rgb(row[2]), gold)
            self.assertNotEqual(css_rgb(row[3]), gold)

    def test_quiz_options_and_answer_layout(self):
        page = self.open(self.stress)
        self.show(page, 'quiz3')
        quiz = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const lis = [...el.querySelectorAll('.opts li')];
          const tops = lis.map(li => Math.round(rect(li)[1]));
          const lefts = lis.map(li => Math.round(rect(li)[0]));
          const out = lis.filter(li => {
            const t = li.querySelector('.t'), lr = rect(li), tr = rect(t);
            return t.scrollWidth > t.clientWidth + 1 || tr[0] < lr[0] - 1 ||
              tr[2] > lr[2] + 1 || tr[1] < lr[1] - 1 || tr[3] > lr[3] + 1;
          }).length;
          const bottom = Math.max(...lis.map(li => rect(li)[3]));
          const ans = rect(el.querySelector('.ans'));
          return {count: lis.length, tops, lefts, out, below: ans[1] >= bottom + 2,
            tick: getComputedStyle(el.querySelector('.opts .ok .t'), '::after').content};
        }""")
        self.assertEqual(quiz['count'], 3)
        self.assertEqual(len(set(quiz['lefts'])), 1, 'three options stack in one column')
        self.assertEqual(len(set(quiz['tops'])), 3, 'each option has its own row')
        self.assertEqual(quiz['out'], 0)
        self.assertTrue(quiz['below'], 'answer clears the options')
        self.assertEqual(quiz['tick'], 'none', 'the old tick is gone')
        words = line_words(page, '.slide.on .h h2')
        self.assertGreater(len(words), 1, 'no single word on the last line of the question')

        self.show(page, 'quiz2')
        two = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const lis = [...el.querySelectorAll('.opts li')];
          return {tops: lis.map(li => Math.round(rect(li)[1])),
            bottoms: lis.map(li => rect(li)[3]),
            ansTop: rect(el.querySelector('.ans'))[1]};
        }""")
        self.assertEqual(len(two['tops']), 2)
        self.assertLessEqual(abs(two['tops'][0] - two['tops'][1]), 2,
                             'two options share one row')
        self.assertGreaterEqual(two['ansTop'], max(two['bottoms']) + 2)

    def test_statement_mark_follows_text(self):
        page = self.open(self.stress)
        self.show(page, 'short')
        info = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          return {say: rect(el.querySelector('.say')), art: rect(el.querySelector('.art'))};
        }""")
        gap = info['art'][1] - info['say'][3]
        self.assertGreaterEqual(gap, 0, 'mark sits under the sentence')
        self.assertLessEqual(gap, 110, 'mark stays with a short sentence')

    def test_arabic_letter_spacing_and_layout(self):
        page = self.open(self.stress_ar)
        self.show(page, 'quote')
        quote = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          return {sp: getComputedStyle(el.querySelector('.qtext')).letterSpacing,
            font: getComputedStyle(el.querySelector('.qtext')).fontFamily,
            cairo: document.fonts.check('600 40px Cairo')};
        }""")
        self.assertIn(quote['sp'], ('normal', '0px'))
        self.assertLess(quote['font'].index('Outfit'), quote['font'].index('Cairo'))
        self.assertTrue(quote['cairo'], 'Cairo is loaded')

        self.show(page, 'table')
        table = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const cells = [...el.querySelectorAll('thead th, tbody th, td')];
          const wrap = el.querySelector('.tbl');
          return {spacings: cells.map(c => getComputedStyle(c).letterSpacing),
            spill: wrap.scrollHeight > wrap.clientHeight + 1 ||
              wrap.scrollWidth > wrap.clientWidth + 1};
        }""")
        self.assertTrue(all(s in ('normal', '0px') for s in table['spacings']))
        self.assertFalse(table['spill'])

        self.show(page, 'vote4')
        vote = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const cards = [...el.querySelectorAll('.vo')];
          const tall = cards.map(v => {
            const vr = rect(v);
            const shown = c => c.getClientRects().length > 0;
            return {h3: getComputedStyle(v.querySelector('h3')).letterSpacing,
              out: [...v.querySelectorAll('.tal button, .tal .cnt')]
                .filter(shown).some(c => {
                  const cr = rect(c);
                  return cr[0] < vr[0] - 1 || cr[2] > vr[2] + 1;
                }),
              span: [...v.querySelectorAll('.tal span')]
                .filter(shown).some(s => s.scrollWidth > s.clientWidth + 1)};
          });
          const bottom = Math.max(...cards.map(v => rect(v)[3]));
          return {tall, bottom, verdict: rect(el.querySelector('.verdict')),
            sp: getComputedStyle(el.querySelector('.verdict')).letterSpacing};
        }""")
        self.assertTrue(all(t['h3'] in ('normal', '0px') for t in vote['tall']))
        self.assertFalse(any(t['out'] for t in vote['tall']))
        self.assertFalse(any(t['span'] for t in vote['tall']))
        self.assertIn(vote['sp'], ('normal', '0px'))
        self.assertGreaterEqual(vote['verdict'][1], vote['bottom'] - 1)

        self.show(page, 'quiz3')
        quiz = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const lis = [...el.querySelectorAll('.opts li')];
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          const tops = lis.map(li => Math.round(rect(li)[1]));
          const bottom = Math.max(...lis.map(li => rect(li)[3]));
          return {tops, below: rect(el.querySelector('.ans'))[1] >= bottom + 2,
            sp: [...el.querySelectorAll('.opts li, .ans')].map(e =>
              getComputedStyle(e).letterSpacing),
            out: lis.filter(li => {
              const t = li.querySelector('.t'), lr = rect(li), tr = rect(t);
              return t.scrollWidth > t.clientWidth + 1 ||
                tr[2] > lr[2] + 2 || tr[1] < lr[1] - 2 || tr[3] > lr[3] + 2;
            }).length};
        }""")
        self.assertEqual(len(set(quiz['tops'])), 3)
        self.assertTrue(quiz['below'])
        self.assertTrue(all(s in ('normal', '0px') for s in quiz['sp']))
        self.assertEqual(quiz['out'], 0)

        self.show(page, 'short')
        short = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.right / k, r.bottom / k]; };
          return {say: rect(el.querySelector('.say')), art: rect(el.querySelector('.art'))};
        }""")
        self.assertGreaterEqual(short['art'][1], short['say'][3])
        self.assertLessEqual(short['art'][1] - short['say'][3], 110)
        self.assertLessEqual(abs(short['art'][2] - short['say'][2]), 4,
                             'the mark starts from the right edge like the text')

    def test_forced_colours_charts(self):
        page = self.open(self.en, forced=True)
        self.show(page, 'bars')
        bars = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const get = (e, p) => getComputedStyle(e)[p];
          return {texts: [...el.querySelectorAll('.cht text')].map(t => get(t, 'fill')),
            paths: [...el.querySelectorAll('.cht path')].map(p =>
              [get(p, 'stroke'), get(p, 'fill')]),
            rects: [...el.querySelectorAll('.cht rect')].map(r =>
              [get(r, 'fill'), get(r, 'stroke')]),
            mark: [...document.querySelectorAll('#nl-mark path')].map(p =>
              [get(p, 'fill'), get(p, 'stroke')]),
            hatch: [...document.querySelectorAll('#nl-hatch *')].map(p =>
              [get(p, 'fill'), get(p, 'stroke')])};
        }""")
        white = (255, 255, 255)
        self.assertTrue(bars['texts'])
        for fill in bars['texts']:
            if fill and fill != 'none':
                self.assertGreaterEqual(contrast(css_rgb(fill), white), 4.5, fill)
        for items in ('paths', 'rects', 'mark', 'hatch'):
            self.assertTrue(bars[items], items)
            for pair in bars[items]:
                best = max(contrast(css_rgb(c), white) for c in pair
                           if c and c != 'none') if any(
                    c and c != 'none' for c in pair) else 0
                self.assertGreaterEqual(best, 3, f'{items}: {pair}')

        self.show(page, 'lines')
        lines = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          return [...el.querySelectorAll('.cht text')].map(t => getComputedStyle(t).fill);
        }""")
        for fill in lines:
            self.assertGreaterEqual(contrast(css_rgb(fill), white), 4.5, fill)

    def test_number_hero_uses_free_width(self):
        for deck, label in ((self.full, 'full'), (self.full_ar, 'full-ar')):
            page = self.open(deck)
            sizes = {}
            for sid in ('c-number-huge', 'c-number-tiny'):
                self.show(page, sid)
                info = page.evaluate("""() => {
                  const el = document.querySelector('.slide.on');
                  const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
                  const rect = e => { const r = e.getBoundingClientRect();
                    return [r.left / k, r.top / k, r.width / k, r.height / k]; };
                  const one = el.querySelector('.one');
                  const big = el.querySelector('.one .big');
                  const num = big.querySelector('b');
                  const unit = big.querySelector('span');
                  const say = el.querySelector('.one .say');
                  const rng = document.createRange();
                  rng.selectNodeContents(unit);
                  const tops = [...rng.getClientRects()].filter(r => r.width > 1)
                    .map(r => Math.round(r.top / 4));
                  const lines = new Set(tops).size;
                  const R = {one: rect(one), big: rect(big), num: rect(num),
                    unit: rect(unit), say: rect(say)};
                  return {R, lines,
                    unitBelow: R.unit[1] >= R.num[1] + R.num[3] - 2,
                    sayBelow: R.say[1] >= R.unit[1] + R.unit[3] - 2,
                    inside: R.big[1] >= R.one[1] - 2 &&
                      R.say[1] + R.say[3] <= R.one[1] + R.one[3] + 2,
                    numOver: el.querySelectorAll('.one [data-over="1"]').length};
                }""")
                self.assertEqual(info['numOver'], 0, f'{label}/{sid}: over')
                self.assertLessEqual(info['lines'], 1, f'{label}/{sid}: unit wraps')
                self.assertTrue(info['unitBelow'], f'{label}/{sid}: unit below number')
                self.assertTrue(info['sayBelow'], f'{label}/{sid}: text below unit')
                self.assertTrue(info['inside'], f'{label}/{sid}: content inside slide')
                self.assertLessEqual(info['R']['unit'][2], info['R']['one'][2] + 1,
                                     f'{label}/{sid}: unit wider than content')
                sizes[sid] = info['R']
            huge = sizes['c-number-huge']['num']
            tiny = sizes['c-number-tiny']['num']
            self.assertGreaterEqual(huge[3], 180, f'{label}: nine digits are small')
            self.assertGreater(tiny[3], huge[3], f'{label}: short number is not larger')
            self.assertGreaterEqual(huge[2], sizes['c-number-huge']['one'][2] * .85,
                                    f'{label}: nine digits did not use the width')

    def test_vote_drawings_stay_still_and_buttons_are_big(self):
        page = self.open(self.stress)
        idx = page.evaluate("KIT.L.findIndex(s => s.id === 'vote4')")
        page.evaluate('(i) => KIT.show(i)', idx)
        page.wait_for_function('!KIT.state().playing', timeout=5000)
        page.wait_for_timeout(300)
        js = """() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return [r.left / k, r.top / k, r.width / k, r.height / k]; };
          const cards = [...el.querySelectorAll('.vo')];
          const art = cards.map(v => {
            const svg = v.querySelector('.va svg');
            const va = v.querySelector('.va');
            if (!svg) return null;
            return {svg: rect(svg), va: rect(va), card: rect(v)};
          }).filter(Boolean);
          const buttons = [...el.querySelectorAll('.tal button')]
            .filter(b => b.getClientRects().length)
            .map(b => rect(b));
          return {art, buttons};
        }"""
        before = page.evaluate(js)
        self.assertTrue(before['art'], 'the vote has drawings')
        self.assertTrue(before['buttons'])
        for x, y, w, h in before['buttons']:
            self.assertGreaterEqual(round(w, 2), 56)
            self.assertGreaterEqual(round(h, 2), 56)
        for item in before['art']:
            self.assertGreaterEqual(item['svg'][0], item['va'][0] - 1)
            self.assertGreaterEqual(item['svg'][1], item['va'][1] - 1)
            self.assertLessEqual(item['svg'][0] + item['svg'][2],
                                 item['va'][0] + item['va'][2] + 1)
            self.assertLessEqual(item['svg'][1] + item['svg'][3],
                                 item['va'][1] + item['va'][3] + 1)
            self.assertLessEqual(item['va'][1] + item['va'][3], item['card'][1] + item['card'][3])

        self.show(page, 'vote4')
        page.wait_for_timeout(500)
        after = page.evaluate(js)
        self.assertEqual(len(after['art']), len(before['art']))
        for a, b in zip(before['art'], after['art']):
            for i in range(4):
                self.assertAlmostEqual(a['svg'][i], b['svg'][i], delta=1,
                                       msg='drawing jumps between before and after')

    def test_quote_breathing_room_and_compare_divider_gap(self):
        page = self.open(self.full_ar)
        self.show(page, 'c-quote')
        quote = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const t = el.querySelector('.qtext');
          const cs = getComputedStyle(t);
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const r = e => e.getBoundingClientRect();
          const tr = r(t), wr = r(el.querySelector('.qwho'));
          return {ratio: parseFloat(cs.lineHeight) / parseFloat(cs.fontSize),
            gap: (wr.top - tr.bottom) / k,
            shadow: getComputedStyle(el.querySelector('.qwho')).boxShadow};
        }""")
        self.assertGreaterEqual(quote['ratio'], 1.4)
        self.assertGreaterEqual(quote['gap'], -2)
        self.assertEqual(quote['shadow'], 'none')

        page = self.open(self.en)
        self.show(page, 'compare')
        cmp = page.evaluate("""() => {
          const el = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const div = el.querySelector('.cmp').getBoundingClientRect();
          const x = (div.left + div.width / 2 - el.getBoundingClientRect().left) / k;
          const sides = [...el.querySelectorAll('.side')].map(s => {
            const r = s.getBoundingClientRect();
            const sl = el.getBoundingClientRect().left;
            return [(r.left - sl) / k, (r.right - sl) / k];
          }).sort((a, b) => a[0] - b[0]);
          return {x, leftGap: x - sides[0][1], rightGap: sides[1][0] - x};
        }""")
        self.assertGreaterEqual(cmp['leftGap'], 39)
        self.assertGreaterEqual(cmp['rightGap'], 39)

    def test_smallest_text_sizes(self):
        page = self.open(self.en)
        self.show(page, 'explore')
        explore = page.evaluate("""() => {
          const sizes = s => [...document.querySelectorAll(s)]
            .filter(e => e.getBoundingClientRect().width > 0)
            .map(e => parseFloat(getComputedStyle(e).fontSize));
          return {src: sizes('.src'), cnt: sizes('#tl .cnt'), cap: sizes('.fig figcaption')};
        }""")
        self.assertTrue(explore['src'])
        self.assertTrue(all(s >= 24 for s in explore['src']), explore['src'])
        self.assertTrue(explore['cnt'])
        self.assertTrue(all(s >= 24 for s in explore['cnt']), explore['cnt'])
        self.assertTrue(all(s >= 26 for s in explore['cap']))
        self.show(page, 'quiz')
        clock = page.evaluate("""() => [...document.querySelectorAll('.slide.on .cd b, .slide.on .cd .u')]
          .map(e => parseFloat(getComputedStyle(e).fontSize))""")
        self.assertTrue(clock)
        self.assertTrue(all(s >= 26 for s in clock), clock)


if __name__ == '__main__':
    unittest.main()
