"""Browser checks for the bureau style: contract tokens, brand colours, layout, RTL, cues."""
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]


def build(folder, out):
    r = subprocess.run(
        [sys.executable, str(KIT / 'scripts/build.py'), str(folder), '--style', 'bureau',
         '-o', str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f'build failed: {r.stderr[-400:]}')
    return Path(out)


def write_deck(folder, deck, custom_js='', custom_css='', facts=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
    if custom_js:
        (folder / 'custom.js').write_text(custom_js, encoding='utf-8')
    if custom_css:
        (folder / 'custom.css').write_text(custom_css, encoding='utf-8')


class Page:
    def __init__(self):
        self._pw = None
        self._b = None
        self.pg = None

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._b = self._pw.chromium.launch()
        self.pg = self._b.new_page(viewport={'width': 1920, 'height': 1080})
        return self.pg

    def __exit__(self, *a):
        self._b.close()
        self._pw.stop()


def open_deck(pg, html):
    pg.goto(Path(html).resolve().as_uri())
    pg.wait_for_function('document.documentElement.dataset.ready')


def slide_index(pg, sid):
    i = pg.evaluate('sid => KIT.L.findIndex(s => s.id === sid)', sid)
    if i < 0:
        raise AssertionError(f'no slide {sid}')
    return i


def show(pg, i, full=True):
    arg = 'true' if full else 'false'
    pg.evaluate(f'KIT.show({i}, {{full: {arg}}})')
    pg.wait_for_timeout(250)


MEASURE_JS = r"""
() => {
 const st=document.getElementById('stage'),el=document.querySelector('.slide.on');
 const k=st.getBoundingClientRect().width/1920,out=[];
 const vis=e=>{for(let n=e;n&&n!==st;n=n.parentElement){const c=getComputedStyle(n);
   if(c.visibility==='hidden'||c.display==='none'||+c.opacity<.15)return false;
   if(c.clipPath&&c.clipPath!=='none')return false}return true};
 const block=e=>{let n=e;while(n&&n!==st&&getComputedStyle(n).display.startsWith('inline')&&n.tagName!=='text')n=n.parentElement;return n};
 const ids=new Map(),idOf=n=>{if(!ids.has(n))ids.set(n,ids.size);return ids.get(n)};
 const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT); let t;
 while(t=w.nextNode()){const s=t.textContent.trim();
  if(!s||!t.parentElement||!vis(t.parentElement))continue;
  const p=t.parentElement; if(p.closest('.cd,style,script,.sr,.live'))continue;
  const r=document.createRange();r.selectNodeContents(t); const b=block(p);
  for(const q of r.getClientRects()){ if(q.width<2)continue;
   out.push({t:s.slice(0,50),b:idOf(b),art:!!p.closest('.art,.pic,.va'),
    x:q.left/k,r:q.right/k,y:q.top/k,d:q.bottom/k,svg:!!p.closest('svg')});
  }
 }
 return out;
}
"""


def text_problems(items):
    probs = []
    for t in items:
        if t['art']:
            continue
        if t['x'] < -2 or t['r'] > 1922 or t['y'] < -2 or t['d'] > 1082:
            probs.append(f"off slide: {t['t']!r} ({t['x']:.0f},{t['y']:.0f})-({t['r']:.0f},{t['d']:.0f})")
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if a['b'] == b['b'] or a['art'] or b['art']:
                continue
            w = min(a['r'], b['r']) - max(a['x'], b['x'])
            h = min(a['d'], b['d']) - max(a['y'], b['y'])
            if w > 4 and h > 3:
                probs.append(f"overlap: {a['t']!r} and {b['t']!r}")
    return sorted(set(probs))


def rgb_of(hex_colour):
    h = hex_colour.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def parse_rgb(s):
    nums = [int(float(x)) for x in re.findall(r'[\d.]+', s)[:3]]
    return tuple(nums)


RTL_DECK = {
    'title': 'خط واحد أو ثلاثة؟',
    'subtitle': 'نفس الموظفين ونفس العملاء. تغيير صغير يعيد للجميع 19 دقيقة كل يوم.',
    'event': 'لقاء فريق الخدمة 2026',
    'names': ['ليلى حسن', 'عمر خالد'],
    'style': 'bureau', 'lang': 'ar', 'dir': 'rtl',
    'sections': [{
        'title': 'السؤال', 'speaker': 'ليلى حسن',
        'slides': [
            {'id': 'cover', 'type': 'cover', 'right': '10 دقائق', 'notes': 'ملاحظات المتحدث هنا'},
            {'id': 'guess', 'type': 'vote', 'title': 'أي طابور تختار؟',
             'options': ['ثلاثة طوابير', 'طابور مشترك'], 'example': [9, 3],
             'verdict': 'معظم الناس يختارون الطابور الأقصر.', 'notes': 'ملاحظات المتحدث هنا'},
            {'id': 'cmp', 'type': 'compare', 'title': 'الخط المشترك يقلل الانتظار بنسبة 70%',
             'a': {'head': 'ثلاثة طوابير', 'value': '27', 'unit': 'دقيقة',
                   'text': 'متوسط الانتظار عندما تكون المكاتب مشغولة'},
             'b': {'head': 'طابور مشترك', 'value': '8', 'unit': 'دقيقة',
                   'text': 'نفس المكاتب ونفس العملاء'},
             'verdict': 'لا أحد يعمل أسرع. الناس فقط يتوقفون عن الاحتجاز.',
             'source': 'نموذج اختبار للأرقام'},
            {'id': 'explore', 'type': 'explore', 'title': 'كلما ازدحم المركز زادت قيمة الخط المشترك',
             'caption': 'متوسط الانتظار بالدقائق',
             'x': {'label': 'المكاتب مشغولة', 'min': 50, 'max': 95, 'start': 95,
                   'step': 1, 'unit': '%'},
             'series': [{'name': 'ثلاثة طوابير', 'expr': '3*(x/100)/(1-x/100)'},
                         {'name': 'طابور واحد', 'expr': '2*(x/100)/(1-x/100)'}],
             'say': 'عندما تكون المكاتب {x} مشغولة، ثلاثة طوابير تكلف {a} دقيقة والطابور المشترك {b}.',
             'source': 'نموذج اختبار للأرقام'},
            {'id': 'picture', 'type': 'picture', 'title': 'عميل واحد بطيء يعطل طابوراً كاملاً',
             'art': 'demo', 'say': 'في الطابور المشترك يأخذ المكتب الحر الشخص التالي.', 'notes': 'ملاحظات'},
            {'id': 'why', 'type': 'points', 'title': 'ثلاثة أسباب تجعل المشاركة أفضل',
             'items': [{'icon': 'shuffle', 'head': 'لا حظ سيئ',
                        'text': 'العميل البطيء يؤخر مكتباً واحداً لا طابوراً كاملاً.'},
                       {'icon': 'users', 'head': 'لا موظف عاطل',
                        'text': 'لا يبقى مكتب فارغاً بينما ينتظر الناس في الطابور.'},
                       {'icon': 'scale', 'head': 'ترتيب عادل',
                        'text': 'الأول وصولاً هو الأول خدمة في كل مرة.'}], 'notes': 'ملاحظات'},
            {'id': 'number', 'type': 'number', 'title': 'ما يعيده يوم مزدحم', 'number': '136',
             'unit': 'ساعة', 'text': 'من وقت العملاء في يوم عمل واحد مع ثلاثة مكاتب مشغولة.',
             'source': 'نموذج اختبار للأرقام', 'notes': 'ملاحظات'},
            {'id': 'chart', 'type': 'chart', 'title': 'كل مكتب إضافي يخدم الطابور المشترك أكثر',
             'caption': 'متوسط الانتظار بالدقائق',
             'data': [{'label': 'مكتب واحد', 'value': 27, 'show': '27'},
                      {'label': 'مكتبان', 'value': 13, 'show': '13'},
                      {'label': 'ثلاثة مكاتب', 'value': 8, 'show': '8'},
                      {'label': 'أربعة مكاتب', 'value': 6, 'show': '6'},
                      {'label': 'خمسة مكاتب', 'value': 5, 'show': '5'}],
             'say': 'مع ثلاثة طوابير منفصلة يبقى الانتظار 27 دقيقة.', 'source': 'نموذج اختبار للأرقام',
             'notes': 'ملاحظات'},
            {'id': 'chart-line', 'type': 'chart', 'title': 'الفارق يتسع بسرعة مع الازدحام',
             'caption': 'متوسط الانتظار بالدقائق حسب نسبة انشغال الموظفين',
             'xunit': '%',
             'series': [{'name': 'ثلاثة طوابير', 'points': [[50, 3], [70, 7], [90, 27], [95, 57]]},
                        {'name': 'طابور واحد', 'points': [[50, 0.5], [70, 1.6], [90, 8], [95, 18]]}],
             'source': 'نموذج اختبار للأرقام', 'notes': 'ملاحظات'},
            {'id': 'quiz', 'type': 'quiz', 'title': 'مركز خدمة فيه ثلاثة مكاتب. ما الذي يجعل الطابور المشترك أسرع؟',
             'question': 'مركز خدمة فيه ثلاثة مكاتب. ما الذي يجعل الطابور المشترك أسرع؟',
             'options': ['الموظفون يعملون أسرع تحت الضغط', 'لا يبقى مكتب عاطلاً بينما ينتظر أحد',
                         'عملاء أقل يأتون', 'كل عميل يحتاج وقتاً أقل'],
             'answer': 1, 'seconds': 15, 'why': 'العمل نفسه. الانتظار مقسم فلا يضيع مكتب.', 'notes': 'ملاحظات'},
            {'id': 'steps', 'type': 'steps', 'title': 'التحويل في ظهيرة واحدة',
             'items': [{'head': 'علّم مدخلاً واحداً', 'text': 'ضع نقطة بداية واحدة واضحة.'},
                       {'head': 'وجّه الطابور', 'text': 'استخدم حبلاً أو شريط أرضية.'},
                       {'head': 'نادِ التالي', 'text': 'ضوء أو إشارة يد تظهر المكتب الحر.'},
                       {'head': 'قس أسبوعاً', 'text': 'سجل عشرة عملاء يومياً قبل وبعد.'}], 'notes': 'ملاحظات'},
            {'id': 'close', 'type': 'statement',
             'text': 'لا تضف مكتباً. احذف طابورين.',
             'sub': 'نفس الموظفين ونفس العملاء، 19 دقيقة تعود للجميع.', 'notes': 'ملاحظات'},
            {'id': 'where', 'type': 'custom', 'title': 'أين يقف فريقك اليوم؟',
             'html': '<p dir="rtl">نص مخصص يوضح الفكرة بجملة واحدة.</p>'},
        ]}, {
        'title': 'الخاتمة', 'speaker': 'عمر خالد',
        'slides': [
            {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً', 'text': 'أسئلة؟', 'notes': 'ملاحظات'},
        ]}],
    'backup': [{'id': 'b-lines', 'type': 'chart', 'title': 'احتياطي: الأرقام خلف المنحنى',
                'caption': 'متوسط الانتظار بالدقائق',
                'series': [{'name': 'ثلاثة طوابير', 'points': [[50, 3], [70, 7], [90, 27]]},
                           {'name': 'طابور واحد', 'points': [[50, 0.5], [70, 1.6], [90, 8]]}],
                'notes': 'ملاحظات'}]
}

HIGHLIGHT_DECK = {
    'title': 'Highlight checks', 'style': 'bureau', 'names': ['Alex Morgan'],
    'sections': [{
        'title': 'One', 'speaker': 'Alex',
        'slides': [
            {'id': 'cover', 'type': 'cover', 'right': '5 min', 'notes': 'x'},
            {'id': 'bars', 'type': 'chart', 'title': 'Bars',
             'caption': 'One bar is marked',
             'data': [{'label': 'A', 'value': 4}, {'label': 'B', 'value': 9, 'hi': True},
                      {'label': 'C', 'value': 2}], 'notes': 'x'},
            {'id': 'lines', 'type': 'chart', 'title': 'Lines', 'caption': 'One line is marked',
             'series': [{'name': 'Other', 'points': [[1, 2], [2, 3], [3, 4]]},
                        {'name': 'Subject', 'hi': True, 'points': [[1, 1], [2, 4], [3, 2]]},
                        {'name': 'Third', 'points': [[1, 3], [2, 1], [3, 1]]}], 'notes': 'x'},
            {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'One series is marked',
             'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 10},
             'series': [{'name': 'One', 'expr': 'x', 'hi': True}, {'name': 'Two', 'expr': 'x/2'}],
             'say': 'At {x}, one is {a} and two is {b}.', 'notes': 'x'},
            {'id': 'vote', 'type': 'vote', 'title': 'Pick one',
             'options': ['First', 'Second', 'Third'], 'example': [5, 9, 6],
             'verdict': 'Second wins.', 'notes': 'x'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?', 'options': ['Wrong', 'Right', 'Also wrong'],
             'answer': 1, 'seconds': 0, 'why': 'Because it is.', 'notes': 'x'},
            {'id': 'points', 'type': 'points', 'title': 'Two things',
             'items': [{'icon': 'clock', 'head': 'First', 'text': 'A.'},
                       {'icon': 'users', 'head': 'Second', 'text': 'B.'}],
             'source': 'Sample source', 'notes': 'x'},
        ]}, {
        'title': 'Two', 'speaker': 'Sam',
        'slides': [
            {'id': 'chart4', 'type': 'chart', 'title': 'Four lines', 'caption': 'Four series',
             'series': [{'name': 'A', 'points': [[1, 1], [2, 2], [3, 3]]},
                        {'name': 'B', 'points': [[1, 2], [2, 3], [3, 4]]},
                        {'name': 'C', 'points': [[1, 3], [2, 4], [3, 5]]},
                        {'name': 'D', 'points': [[1, 4], [2, 5], [3, 6]]}], 'notes': 'x'},
            {'id': 'chart4hi', 'type': 'chart', 'title': 'Four lines, one marked',
             'caption': 'Four series, D marked',
             'series': [{'name': 'A', 'points': [[1, 1], [2, 2], [3, 3]]},
                        {'name': 'B', 'points': [[1, 2], [2, 3], [3, 4]]},
                        {'name': 'C', 'points': [[1, 3], [2, 4], [3, 5]]},
                        {'name': 'D', 'hi': True, 'points': [[1, 4], [2, 5], [3, 6]]}], 'notes': 'x'},
            {'id': 'cmp-b', 'type': 'compare', 'title': 'Default compare',
             'a': {'head': 'Left', 'value': '10', 'unit': 'kg', 'text': 'Left side text.'},
             'b': {'head': 'Right', 'value': '20', 'unit': 'kg', 'text': 'Right side text.'},
             'verdict': 'Right wins.', 'notes': 'x'},
            {'id': 'cmp-a', 'type': 'compare', 'title': 'First side highlighted',
             'hi': 'a',
             'a': {'head': 'Left', 'value': '10', 'unit': 'kg', 'text': 'Left side text.'},
             'b': {'head': 'Right', 'value': '20', 'unit': 'kg', 'text': 'Right side text.'},
             'verdict': 'Left wins.', 'notes': 'x'},
            {'id': 'cmp-none', 'type': 'compare', 'title': 'No side highlighted',
             'hi': 'none',
             'a': {'head': 'Left', 'value': '10', 'unit': 'kg', 'text': 'Left side text.'},
             'b': {'head': 'Right', 'value': '20', 'unit': 'kg', 'text': 'Right side text.'},
             'verdict': 'No winner.', 'notes': 'x'},
        ]}]
}

BRANDS = {
    'purple': {'brand': '#7B2CBF', 'ink': '#7B2CBF', 'lit': '#D0B3FF', 'on': '#FFFFFF'},
    'yellow': {'brand': '#F4D35E', 'ink': '#5C4A00', 'lit': '#F4D35E', 'on': '#17181A'},
    'green': {'brand': '#0A6E5C', 'ink': '#0A6E5C', 'lit': '#6EE7CF', 'on': '#FFFFFF'},
}


class BureauStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        W = cls.work = Path(cls.tmp.name)
        cls.html = {}
        for name, src in [('stress', KIT / 'tests/stress'),
                          ('one-line', KIT / 'examples/one-line-or-three'),
                          ('full', KIT / 'tests/decks/full'),
                          ('full-ar', KIT / 'tests/decks/full-ar'),
                          ('small', KIT / 'tests/decks/small')]:
            dst = W / name
            shutil.copytree(src, dst)
            cls.html[name] = build(dst, W / f'{name}.html')
        write_deck(W / 'rtl', RTL_DECK,
                   custom_js="KIT_ART.demo=(w,h)=>`<svg width='${w}' height='${h}'>"
                             "<rect width='100%' height='100%' fill='var(--line)'/></svg>`;")
        cls.html['rtl'] = build(W / 'rtl', W / 'rtl.html')
        write_deck(W / 'hl', HIGHLIGHT_DECK)
        cls.html['hl'] = build(W / 'hl', W / 'hl.html')
        for name, b in BRANDS.items():
            css = (f"#stage{{--brand:{b['brand']};--brand-ink:{b['ink']};"
                   f"--brand-lit:{b['lit']};--brand-on:{b['on']}}}")
            write_deck(W / f'brand-{name}', HIGHLIGHT_DECK, custom_css=css)
            cls.html[f'brand-{name}'] = build(W / f'brand-{name}', W / f'brand-{name}.html')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_quiz_long_option_and_answer_word_fit_every_card(self):
        with Page() as pg:
            open_deck(pg, self.html['stress'])
            show(pg, slide_index(pg, 'qlong'))
            pg.evaluate('KIT.finish()')
            pg.wait_for_timeout(300)
            bad = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const base = document.getElementById('stage').getBoundingClientRect();
              return [...document.querySelectorAll('.slide.on .opts li')].map(li => {
                const lr = li.getBoundingClientRect(), tr = li.querySelector('.t').getBoundingClientRect();
                return {text: li.innerText.slice(0, 40),
                  out: tr.left < lr.left - 1 || tr.right > lr.right + 1 ||
                       tr.top < lr.top - 1 || tr.bottom > lr.bottom + 1};
              }).filter(x => x.out);
            }""")
            self.assertEqual(bad, [], f'long quiz option leaves its card: {bad}')
            for name, word, lang in [('de', 'Richtige Antwort', 'de'),
                                     ('ar', 'الإجابة الصحيحة', 'ar')]:
                folder = self.work / f'quizword-{name}'
                write_deck(folder, {
                    'title': 'Quiz', 'lang': lang, 'dir': 'rtl' if lang == 'ar' else 'ltr',
                    'style': 'bureau', 'words': {'answer': word},
                    'sections': [{'title': 'One', 'slides': [{
                        'id': 'q', 'type': 'quiz', 'question': 'Which one is right?',
                        'options': ['A fairly long option that wraps over a couple of lines',
                                    'Second choice', 'Third choice', 'Fourth choice'],
                        'answer': 0, 'seconds': 0, 'why': 'Because that is the one.'}]}],
                })
                open_deck(pg, build(folder, self.work / f'quizword-{name}.html'))
                show(pg, slide_index(pg, 'q'))
                pg.evaluate('KIT.finish()')
                pg.wait_for_timeout(300)
                info = pg.evaluate("""() => {
                  const li = document.querySelector('.slide.on .opts .ok');
                  const mark = li.querySelector('.mark'), wd = li.querySelector('.wd');
                  const lr = li.getBoundingClientRect(), mr = mark.getBoundingClientRect();
                  return {fs: parseFloat(getComputedStyle(wd).fontSize),
                    text: wd.textContent,
                    inside: mr.left >= lr.left - 1 && mr.right <= lr.right + 1 &&
                            mr.top >= lr.top - 1 && mr.bottom <= lr.bottom + 1};
                }""")
                self.assertEqual(info['text'], word)
                self.assertGreaterEqual(info['fs'], 26, f'{name} answer word too small: {info}')
                self.assertTrue(info['inside'], f'{name} answer word leaves its card: {info}')

    def test_style_contract_and_no_stray_highlight_hex(self):
        css = (KIT / 'styles/bureau/style.css').read_text(encoding='utf-8')
        js = (KIT / 'styles/bureau/style.js').read_text(encoding='utf-8')
        self.assertRegex(css, r'--hi:\s*var\(--brand,\s*#D23B22\)')
        self.assertRegex(css, r'--hit:\s*var\(--brand-ink,\s*#D23B22\)')
        self.assertIn('--brand-lit', css)
        for tok in ['--bg', '--ink', '--sub', '--line', '--onhi', '--bar', '--panel', '--focus',
                    '--c1', '--c2', '--c3', '--c4', '--ct1', '--ct2', '--ct3', '--ct4']:
            self.assertIn(tok + ':', css, tok)
        # highlight hex may only appear in the token block at the top
        head, _, rest = css.partition('}')
        for hexcol in ('#D23B22', '#FF7A5C'):
            self.assertNotIn(hexcol.lower(), rest.lower(), f'{hexcol} outside tokens')
            self.assertNotIn(hexcol.lower(), js.lower(), f'{hexcol} in style.js')
        self.assertIn("IBM Plex Sans Arabic", css)

    def test_brand_colours_drive_highlights_and_keep_four_series_distinct(self):
        with Page() as pg:
            for name, b in BRANDS.items():
                open_deck(pg, self.html[f'brand-{name}'])
                ink, lit = rgb_of(b['ink']), rgb_of(b['lit'])
                brand = rgb_of(b['brand'])
                # highlight marks follow the brand variables
                show(pg, slide_index(pg, 'points'))
                col = parse_rgb(pg.evaluate("getComputedStyle(document.querySelector("
                                            "'.slide.on .pts li:first-child .ic')).color"))
                self.assertEqual(col, ink, f'{name}: first icon')
                show(pg, slide_index(pg, 'quiz'))
                col = parse_rgb(pg.evaluate("getComputedStyle(document.querySelector("
                                            "'.slide.on .kick')).color"))
                self.assertEqual(col, ink, f'{name}: quiz kicker')
                col = parse_rgb(pg.evaluate("getComputedStyle(document.querySelector("
                                            "'.slide.on .opts .ok .k')).color"))
                self.assertEqual(col, ink, f'{name}: correct marker')
                # the section ground uses the lit brand
                open_sec = pg.evaluate("KIT.L.findIndex(s => s.type === 'section')")
                show(pg, open_sec)
                col = parse_rgb(pg.evaluate("getComputedStyle(document.querySelector("
                                            "'.slide.on .nx')).color"))
                self.assertEqual(col, lit, f'{name}: section label')
                fills = pg.evaluate("[...document.querySelectorAll('.slide.on .art circle')]"
                                    ".map(e => getComputedStyle(e).fill)")
                self.assertEqual(parse_rgb(fills[-1]), lit, f'{name}: section figure')
                # four series stay distinct from each other and from the brand
                for sid in ('chart4', 'chart4hi', 'bars'):
                    show(pg, slide_index(pg, sid))
                    if sid == 'bars':
                        fill = parse_rgb(pg.evaluate(
                            "getComputedStyle(document.querySelector("
                            "'.slide.on .cht rect[fill=\"var(--hi)\"]')).fill"))
                        self.assertEqual(fill, brand, f'{name}: highlighted bar fill')
                        strok = pg.evaluate(
                            "getComputedStyle(document.querySelector("
                            "'.slide.on .cht rect[fill=\"var(--hi)\"]')).stroke")
                        self.assertNotIn(strok, ('none', ''), f'{name}: highlighted bar needs a shape cue')
                        continue
                    cols = pg.evaluate("[...document.querySelectorAll('.slide.on .cht path.dr')]"
                                       ".map(e => getComputedStyle(e).stroke)")
                    vals = [parse_rgb(c) for c in cols]
                    self.assertEqual(len(vals), 4, f'{name}/{sid}: four series')
                    self.assertEqual(len(set(vals)), 4, f'{name}/{sid}: duplicate series {vals}')
                    if sid == 'chart4':
                        self.assertNotIn(brand, vals, f'{name}/chart4: series equals highlight {vals}')
                    else:
                        self.assertEqual(vals.count(brand), 1,
                                         f'{name}: marked series must be the only brand colour {vals}')
                        self.assertEqual(len([v for v in vals if v != brand]), 3,
                                         f'{name}: other series repeat the brand {vals}')

    def test_points_close_the_icon_text_gap_for_2_3_4_6_items(self):
        cases = [('stress', 'p2'), ('stress', 'p4'), ('stress', 'p6'), ('one-line', 'why')]
        with Page() as pg:
            for deck, sid in cases:
                open_deck(pg, self.html[deck])
                show(pg, slide_index(pg, sid))
                gaps = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .pts li')].map(li => {
                    const ic = li.querySelector('.ic').getBoundingClientRect();
                    const h = li.querySelector('h3').getBoundingClientRect();
                    const n = li.parentElement.children.length;
                    // two or three points stack; four or more have the icon beside the words
                    return {n, gap: n > 3 ? h.left - ic.right : h.top - ic.bottom};
                })""")
                self.assertTrue(gaps, f'{deck}/{sid}: no points')
                for g in gaps:
                    self.assertGreaterEqual(g['gap'], 0, f'{deck}/{sid}: icon hits text')
                    self.assertLessEqual(g['gap'], 60, f'{deck}/{sid}: gap {g["gap"]:.0f}')
                self.assertLessEqual(max(g['gap'] for g in gaps) - min(g['gap'] for g in gaps), 2)

    def test_points_use_the_height_of_the_slide(self):
        with Page() as pg:
            open_deck(pg, self.html['stress'])
            for sid in ('p2', 'p4', 'p6'):
                show(pg, slide_index(pg, sid))
                low = pg.evaluate("Math.max(...[...document.querySelectorAll('.slide.on .pts p')]"
                                  ".map(p => p.getBoundingClientRect().bottom))")
                self.assertGreater(low, 660, f'{sid}: the lower half of the slide is empty')

    def test_number_source_sits_with_the_number_and_six_item_text_is_large(self):
        with Page() as pg:
            open_deck(pg, self.html['stress'])
            show(pg, slide_index(pg, 'numx'))
            box = pg.evaluate("""() => {
                const one = document.querySelector('.slide.on .one').getBoundingClientRect();
                const src = document.querySelector('.slide.on .src').getBoundingClientRect();
                return {oneBottom: one.bottom, srcTop: src.top, srcBottom: src.bottom};
            }""")
            self.assertGreater(box['srcTop'], 850, f"source stranded at the top: {box}")
            self.assertLess(box['srcTop'] - box['oneBottom'], 80)
            sizes = pg.evaluate("""() => ({
                p6: parseFloat(getComputedStyle(document.querySelector('#p6 .pts p')).fontSize),
                step6: (() => { const e = document.querySelector('.stp.n6 p'); return e ? parseFloat(getComputedStyle(e).fontSize) : null; })(),
                src: parseFloat(getComputedStyle(document.querySelector('.src')).fontSize)
            })""")
            self.assertGreaterEqual(sizes['p6'], 30)
            self.assertGreaterEqual(sizes['src'], 26)
            # find any six-step slide for its body size
            i = pg.evaluate("KIT.L.findIndex(s => s.type === 'steps' && s.items && s.items.length === 6)")
            if i >= 0:
                show(pg, i)
                s6 = pg.evaluate("parseFloat(getComputedStyle(document.querySelector("
                                 "'.slide.on .stp p')).fontSize)")
                self.assertGreaterEqual(s6, 30)

    def test_desk_helper_exists_and_draws(self):
        with Page() as pg:
            open_deck(pg, self.html['stress'])
            r = pg.evaluate("""() => {
                if (typeof KIT.style.desk !== 'function') return null;
                const s = KIT.style.desk(10, 100, 80);
                return {type: typeof s, hasRect: /<rect/.test(s), ink: /var\\(--ink\\)/.test(s)};
            }""")
            self.assertIsNotNone(r, 'KIT.style.desk is missing')
            self.assertTrue(r['hasRect'], r)
            self.assertTrue(r['ink'], r)

    def test_non_colour_cues_for_vote_quiz_and_highlight(self):
        with Page() as pg:
            open_deck(pg, self.html['hl'])
            show(pg, slide_index(pg, 'vote'))
            v = pg.evaluate("""() => {
                const win = document.querySelector('.slide.on .vo.win');
                const tag = win.querySelector('.vwin');
                const c = getComputedStyle(tag);
                const after = getComputedStyle(win.querySelector('.bar b'), '::after');
                const own = win.getBoundingClientRect(), box = tag.getBoundingClientRect();
                return {display: c.display, fs: parseFloat(c.fontSize),
                  text: tag.textContent.trim(), after: after.content,
                  inside: box.left >= own.left - 1 && box.right <= own.right + 1 &&
                          box.top >= own.top - 1 && box.bottom <= own.bottom + 1};
            }""")
            self.assertNotEqual(v['display'], 'none', f'vote winner label hidden: {v}')
            self.assertEqual(v['text'], 'Most votes')
            self.assertGreaterEqual(v['fs'], 26, f'vote winner label too small: {v}')
            self.assertIn(v['after'], ('none', 'normal'), f'old tick still drawn: {v}')
            self.assertTrue(v['inside'], f'vote winner label leaves its card: {v}')
            show(pg, slide_index(pg, 'quiz'))
            q = pg.evaluate("""() => {
                const ok = document.querySelector('.slide.on .opts .ok');
                const mark = ok.querySelector('.mark');
                const c = getComputedStyle(ok);
                return {bw: c.borderBottomWidth, hidden: mark.hidden,
                        display: getComputedStyle(mark).display,
                        sign: mark.querySelector('.sg').textContent.trim()};
            }""")
            self.assertFalse(q['hidden'])
            self.assertNotEqual(q['display'], 'none')
            self.assertEqual(q['sign'], '✓')
            self.assertTrue(q['bw'] not in ('0px', 'none'),
                            f'quiz answer has no non-colour cue: {q}')
            show(pg, slide_index(pg, 'lines'))
            lines = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht path.dr')]
                .map(e => ({hi: e.getAttribute('stroke').includes('--hi'),
                            w: parseFloat(getComputedStyle(e).strokeWidth)}))""")
            hi = [l['w'] for l in lines if l['hi']]
            lo = [l['w'] for l in lines if not l['hi']]
            self.assertTrue(hi and lo and min(hi) > max(lo), f'highlight line cue: {lines}')
            show(pg, slide_index(pg, 'bars'))
            bars = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht rect')].map(e => ({
                hi: e.getAttribute('fill').includes('--hi'),
                sw: parseFloat(getComputedStyle(e).strokeWidth) || 0}))""")
            self.assertTrue(any(b['hi'] and b['sw'] > 0 for b in bars), f'highlight bar cue: {bars}')
            show(pg, slide_index(pg, 'explore'))
            dot = pg.evaluate("""() => {
                const e = document.querySelector('.slide.on .cht circle[fill="var(--hi)"]');
                const c = getComputedStyle(e); return {sw: parseFloat(c.strokeWidth) || 0, r: c.r};
            }""")
            self.assertGreater(dot['sw'], 0, f'highlight point cue: {dot}')

    def test_compare_colour_follows_the_hi_class(self):
        with Page() as pg:
            open_deck(pg, self.html['hl'])
            info = pg.evaluate("""() => {
              const read = () => {
                const sides = [...document.querySelectorAll('.slide.on .side')];
                return sides.map(s => ({
                  hi: s.classList.contains('hi'),
                  val: getComputedStyle(s.querySelector('.val b')).color,
                  border: getComputedStyle(s).borderTopColor
                }));
              };
              const out = {};
              for (const sid of ['cmp-b', 'cmp-a', 'cmp-none']) {
                const i = KIT.L.findIndex(s => s.id === sid);
                KIT.show(i, {full: true}); if (KIT.finish) KIT.finish();
                out[sid] = read();
              }
              return out;
            }""")
            brand, ink = 'rgb(210, 59, 34)', 'rgb(23, 24, 26)'
            self.assertEqual([s['hi'] for s in info['cmp-b']], [False, True])
            self.assertEqual(info['cmp-b'][1]['val'], brand)
            self.assertEqual(info['cmp-b'][1]['border'], brand)
            self.assertEqual(info['cmp-b'][0]['val'], ink)
            self.assertEqual(info['cmp-a'][0]['hi'], True)
            self.assertEqual(info['cmp-a'][0]['val'], brand)
            self.assertEqual(info['cmp-a'][1]['val'], ink)
            self.assertEqual([s['hi'] for s in info['cmp-none']], [False, False])
            for s in info['cmp-none']:
                self.assertEqual(s['val'], ink)
                self.assertEqual(s['border'], ink)

    def test_vote_art_stays_in_its_card_and_no_art_is_centred(self):
        with Page() as pg:
            open_deck(pg, self.html['full'])
            i = slide_index(pg, 'c-vote')
            show(pg, i, full=False)
            before = pg.evaluate("""() => {
              const cards = [...document.querySelectorAll('.slide.on .vo')];
              return cards.map(c => {
                const R = e => e.getBoundingClientRect();
                const svg = c.querySelector('.va svg'), bar = c.querySelector('.bar');
                const tal = c.querySelector('.tal'), vo = R(c);
                const pct = c.querySelector('.bar b');
                return {svgBottom: R(svg).bottom, barTop: R(bar).top,
                  talTop: R(tal).top, talBottom: R(tal).bottom, voBottom: vo.bottom,
                  pctInside: R(pct).left >= vo.left - 1 && R(pct).right <= vo.right + 1};
              });
            }""")
            for c in before:
                self.assertLessEqual(c['svgBottom'], c['barTop'] + 1)
                self.assertLessEqual(c['barTop'], c['talTop'] + 1)
                self.assertLessEqual(c['talBottom'], c['voBottom'] + 1)
                self.assertTrue(c['pctInside'])
            show(pg, i, full=True)
            after = pg.evaluate("""() => {
              const card = document.querySelector('.slide.on .vo.win');
              const vo = card.getBoundingClientRect(), R = e => e.getBoundingClientRect();
              const svg = R(card.querySelector('.va svg')), bar = R(card.querySelector('.bar'));
              const pct = R(card.querySelector('.bar b')), verdict = R(document.querySelector('.slide.on .verdict'));
              const note = R(document.querySelector('.slide.on .vnote'));
              const text = R(document.querySelector('.slide.on .vt'));
              const tag = R(document.querySelector('.slide.on .vo.win .vwin'));
              return {svgBottom: svg.bottom, barTop: bar.top, pctBottom: pct.bottom,
                pctInside: pct.left >= vo.left - 1 && pct.right <= vo.right + 1,
                tagInside: tag.left >= vo.left - 1 && tag.right <= vo.right + 1 &&
                           tag.top >= vo.top - 1 && tag.bottom <= vo.bottom + 1,
                verdictInside: note.top >= verdict.top - 1 && text.bottom <= verdict.bottom + 1};
            }""")
            self.assertLessEqual(after['svgBottom'], after['barTop'] + 1)
            self.assertLessEqual(after['pctBottom'], after['barTop'])
            self.assertTrue(after['pctInside'])
            self.assertTrue(after['tagInside'])
            self.assertTrue(after['verdictInside'])
            # no drawings: option block stands compact and centred, with a neutral track
            open_deck(pg, self.html['hl'])
            show(pg, slide_index(pg, 'vote'), full=False)
            plain = pg.evaluate("""() => {
              const vts = document.querySelector('.slide.on .vts');
              const r = vts.getBoundingClientRect();
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const bar = vts.querySelector('.bar');
              const h3 = vts.querySelector('h3'), tal = vts.querySelector('.tal');
              return {top: r.top / k, bottom: r.bottom / k, h: r.height / k,
                gap: (tal.getBoundingClientRect().top - h3.getBoundingClientRect().bottom) / k,
                barOpacity: parseFloat(getComputedStyle(bar).opacity)};
            }""")
            self.assertLess(plain['h'], 400, f'vote without art leaves a hole: {plain}')
            self.assertLess(abs((plain['top'] + plain['bottom']) / 2 - 540), 80, f'not centred: {plain}')
            self.assertLess(plain['gap'], 170, f'heading far from counts: {plain}')
            self.assertLess(plain['barOpacity'], .05, 'empty vote track should not show before the result')

    def test_slider_keeps_space_from_its_label_at_both_ends(self):
        cases = [('full', 'ltr'), ('full-ar', 'rtl')]
        with Page() as pg:
            for deck, direction in cases:
                open_deck(pg, self.html[deck])
                show(pg, slide_index(pg, 'c-explore'))
                pg.evaluate("KIT.finish()")
                pg.focus('.slide.on .knb')
                for key in ('Home', 'End'):
                    pg.keyboard.press(key)
                    pg.wait_for_timeout(180)
                    gap = pg.evaluate("""() => {
                      const k = document.getElementById('stage')
                        .getBoundingClientRect().width / 1920;
                      const lab = document.querySelector('.slide.on .sl .lab')
                        .getBoundingClientRect();
                      const knob = document.querySelector('.slide.on .sl .knb')
                        .getBoundingClientRect();
                      return Math.max(lab.left - knob.right, knob.left - lab.right) / k;
                    }""")
                    self.assertGreaterEqual(
                        gap, 23.5,
                        f'{deck} {direction} {key}: label and handle touch ({gap:.1f} px)')

    def test_quiz_header_options_answer_and_wrong_option_contrast(self):
        with Page() as pg:
            open_deck(pg, self.html['full'])
            i = slide_index(pg, 'c-quiz')
            show(pg, i, full=False)
            pg.wait_for_function('!KIT.state().playing', timeout=10000)
            before = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const kick = s.querySelector('.kick').getBoundingClientRect();
              const h2 = s.querySelector('.h h2').getBoundingClientRect();
              const lis = [...s.querySelectorAll('.opts li')].map(li => li.getBoundingClientRect());
              const opts = s.querySelector('.opts').getBoundingClientRect();
              return {gap: h2.top - kick.bottom, n: lis.length,
                cols: new Set(lis.map(r => Math.round(r.left))).size,
                fill: opts.bottom};
            }""")
            self.assertLessEqual(before['gap'], 20, f'question far from its label: {before}')
            self.assertEqual(before['n'], 4)
            self.assertEqual(before['cols'], 2)
            show(pg, i, full=True)
            after = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const R = e => e.getBoundingClientRect();
              const opts = R(s.querySelector('.opts')), ans = R(s.querySelector('.ans'));
              const img = R(s.querySelector('.ans'));
              const wrong = s.querySelector('.opts li.no');
              const cs = getComputedStyle(wrong);
              return {ansTop: ans.top, optsBottom: opts.bottom,
                color: cs.color, opacity: parseFloat(cs.opacity),
                bg: getComputedStyle(s).backgroundColor};
            }""")
            self.assertGreaterEqual(after['ansTop'], after['optsBottom'] - 1,
                                    f'answer box covers the options: {after}')
            self.assertGreaterEqual(after['opacity'], .6)
        with Page() as pg:
            open_deck(pg, self.html['hl'])
            show(pg, slide_index(pg, 'quiz'))
            three = pg.evaluate("""() => {
              const lis = [...document.querySelectorAll('.slide.on .opts li')];
              const xs = lis.map(li => Math.round(li.getBoundingClientRect().left));
              const r = lis[0].getBoundingClientRect(), k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              return {xs, w: r.width / k};
            }""")
            self.assertEqual(len(three['xs']), 3)
            self.assertEqual(len(set(three['xs'])), 1, f'3 options leave an empty cell: {three}')
            self.assertGreater(three['w'], 1500, f'3 options should use the width: {three}')

    def test_statement_points_and_brand_names_hold_their_edges(self):
        with Page() as pg:
            open_deck(pg, self.html['full'])
            show(pg, slide_index(pg, 'c-statement'))
            st = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const R = e => e.getBoundingClientRect();
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              return {sub: R(s.querySelector('.sub')).bottom / k,
                rail: R(document.getElementById('tl')).top / k};
            }""")
            self.assertLessEqual(st['sub'], st['rail'] - 12, f'statement sub runs into the timeline: {st}')
            show(pg, slide_index(pg, 'c-points'))
            pts = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              return [...document.querySelectorAll('.slide.on .pts li')].map(li => {
                const p = li.querySelector('p'), pb = p.getBoundingClientRect();
                return {fs: parseFloat(getComputedStyle(p).fontSize),
                  gap: (li.getBoundingClientRect().bottom - pb.bottom) / k};
              });
            }""")
            for item in pts:
                self.assertGreaterEqual(item['fs'], 30, f'6-point body too small: {item}')
                self.assertGreaterEqual(item['gap'], 8, f'last line touches the row edge: {item}')
            for sid in ('c-cover', 'c-thanks'):
                show(pg, slide_index(pg, sid))
                br = pg.evaluate("""() => {
                  const s = document.querySelector('.slide.on');
                  const R = e => e.getBoundingClientRect();
                  const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
                  const n = R(s.querySelector('.names')), sub = R(s.querySelector('.sub'));
                  const logo = R(s.querySelector('.brand-logo-hero')), art = R(s.querySelector('.art'));
                  return {w: n.width / k, top: n.top / k, bottom: n.bottom / k,
                    left: n.left / k, right: n.right / k, subBottom: sub.bottom / k,
                    logoLeft: logo.left / k, logoRight: logo.right / k, artBottom: art.bottom / k};
                }""")
                self.assertGreaterEqual(br['w'], 1000, f'{sid}: names still in a narrow column: {br}')
                self.assertGreaterEqual(br['top'], br['subBottom'] + 8, f'{sid}: names touch sub: {br}')
                self.assertGreaterEqual(br['top'], br['artBottom'] + 8, f'{sid}: names touch art: {br}')
                self.assertTrue(br['left'] >= br['logoRight'] + 8 or
                                br['right'] <= br['logoLeft'] - 8,
                                f'{sid}: names overlap the logo: {br}')
            show(pg, slide_index(pg, 'c-quote'))
            mini = pg.evaluate("document.querySelector('.slide.on .brand-logo-mini').getBoundingClientRect().height")
            self.assertGreaterEqual(mini, 40, 'the small logo in the strip is hard to see')

    def test_arabic_tracking_and_callout_lines(self):
        with Page() as pg:
            open_deck(pg, self.html['full-ar'])
            spaced = pg.evaluate("""() => {
              const bad = [];
              for (const e of document.querySelectorAll('#stage .slide *')) {
                if (e.closest('svg,script,style,.sr')) continue;
                const own = [...e.childNodes].some(n => n.nodeType === 3 &&
                  /[\u0600-\u06ff]/.test(n.textContent));
                if (!own) continue;
                const ls = getComputedStyle(e).letterSpacing;
                if (ls !== 'normal' && Math.abs(parseFloat(ls) || 0) > .05)
                  bad.push(e.className + ':' + ls);
              }
              return [...new Set(bad)].slice(0, 8);
            }""")
            self.assertEqual(spaced, [], f'Arabic text keeps Latin tracking: {spaced}')
            show(pg, slide_index(pg, 'c-callouts'))
            cal = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const items = [...document.querySelectorAll('.slide.on .citem')];
              return items.map(li => {
                const p = li.querySelector('.ctext');
                const range = document.createRange(); range.selectNodeContents(p);
                const bottoms = [...range.getClientRects()].map(r => r.bottom);
                const lr = li.getBoundingClientRect();
                return {lh: parseFloat(getComputedStyle(p).lineHeight) / parseFloat(getComputedStyle(p).fontSize),
                  over: (Math.max(...bottoms) - lr.bottom) / k};
              });
            }""")
            for item in cal:
                self.assertGreaterEqual(item['lh'], 1.35, f'Arabic callout leading too tight: {item}')
                self.assertLessEqual(item['over'], 1, f'Arabic callout line leaves its item: {item}')

    def test_focus_ring_contrast_and_text_contrast(self):
        with Page() as pg:
            open_deck(pg, self.html['hl'])
            show(pg, slide_index(pg, 'vote'), full=False)
            pg.evaluate('KIT.finish()')
            pg.wait_for_timeout(150)
            pg.keyboard.press('Tab')
            pg.wait_for_timeout(50)
            f = pg.evaluate("""() => {
                const e = document.activeElement;
                const c = getComputedStyle(e);
                return {tag: e.tagName, cls: e.className, outline: c.outlineStyle,
                        width: parseFloat(c.outlineWidth) || 0, color: c.outlineColor,
                        bg: getComputedStyle(document.querySelector('.slide.on')).backgroundColor};
            }""")
            self.assertTrue(f['width'] > 0 and f['outline'] != 'none', f'no focus ring: {f}')

            def lum(col):
                r, g, b = (v / 255 for v in col[:3])
                fn = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
                return .2126 * fn(r) + .7152 * fn(g) + .0722 * fn(b)

            def ratio(a, b):
                la, lb = sorted((lum(a), lum(b)), reverse=True)
                return (la + .05) / (lb + .05)

            self.assertGreaterEqual(ratio(parse_rgb(f['color']), parse_rgb(f['bg'])), 3.0,
                                    f'focus ring too pale: {f}')
            show(pg, slide_index(pg, 'points'))
            cols = pg.evaluate("""() => ({
                body: getComputedStyle(document.querySelector('.slide.on .pts p')).color,
                src: getComputedStyle(document.querySelector('.slide.on .src')).color,
                bg: getComputedStyle(document.querySelector('.slide.on')).backgroundColor
            })""")
            for k in ('body', 'src'):
                ratio_v = ratio(parse_rgb(cols[k]), parse_rgb(cols['bg']))
                self.assertGreaterEqual(ratio_v, 4.5, f'{k} contrast {ratio_v:.2f}')

    def test_rtl_every_slide_type_has_no_overlap_and_arabic_leading(self):
        with Page() as pg:
            open_deck(pg, self.html['rtl'])
            types = pg.evaluate("KIT.L.slice(0, KIT.MAIN).map(s => s.type)")
            seen = set(types)
            for required in ('cover', 'section', 'vote', 'compare', 'explore', 'picture', 'points',
                             'number', 'chart', 'quiz', 'steps', 'statement', 'thanks', 'custom'):
                self.assertIn(required, seen, f'missing slide type in fixture: {required}')
            total = pg.evaluate('KIT.L.length')
            for i in range(total):
                sid = pg.evaluate(f'KIT.els[{i}].id')
                show(pg, i)
                items = pg.evaluate(MEASURE_JS)
                probs = text_problems(items)
                self.assertFalse(probs, f'RTL slide {sid}: ' + '; '.join(probs[:8]))
            # font stack and leading on key elements
            show(pg, slide_index(pg, 'why'))
            m = pg.evaluate("""() => {
                const e = document.querySelector('.slide.on .pts p');
                const c = getComputedStyle(e);
                return {ff: c.fontFamily, lh: parseFloat(c.lineHeight) / parseFloat(c.fontSize)};
            }""")
            self.assertIn('Kit Sans Arabic', m['ff'])
            self.assertGreaterEqual(m['lh'], 1.5, f'Arabic body leading {m}')
            wt = pg.evaluate("parseFloat(getComputedStyle(document.querySelector("
                             "'.slide.on .pts p')).fontWeight)")
            self.assertGreaterEqual(wt, 500, f'Arabic running text weight {wt}')
            show(pg, slide_index(pg, 'cover'))
            m = pg.evaluate("""() => {
                const e = document.querySelector('.slide.on h1');
                const c = getComputedStyle(e);
                const t = e.getBoundingClientRect(), a = document.querySelector(
                    '.slide.on .art svg').getBoundingClientRect();
                return {lh: parseFloat(c.lineHeight) / parseFloat(c.fontSize),
                        titleLeft: t.left, artRight: a.right};
            }""")
            self.assertGreaterEqual(m['lh'], 1.15, f'Arabic cover leading {m}')
            self.assertLessEqual(m['artRight'], m['titleLeft'] + 2,
                                 f'cover art must stay on the free side: {m}')
            show(pg, slide_index(pg, 'quiz'))
            lh = pg.evaluate("""() => {
                const e = document.querySelector('.slide.on .h h2');
                const c = getComputedStyle(e);
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh, 1.2, f'Arabic headline leading {lh}')
            # the slide counter reads left to right in an RTL deck
            d = pg.evaluate("getComputedStyle(document.getElementById('tl').querySelector('.cnt'))"
                            ".direction")
            self.assertEqual(d, 'ltr')
            side = pg.evaluate("document.querySelector('#tl .cnt').getBoundingClientRect().right")
            self.assertLess(side, 400, 'the counter must sit on the left, away from the first section name')
            # compare sides mirror: first side sits on the right in RTL
            show(pg, slide_index(pg, 'cmp'))
            xs = pg.evaluate("[...document.querySelectorAll('.slide.on .side')]"
                             ".map(e => e.getBoundingClientRect().left)")
            self.assertGreater(xs[0], xs[1], f'compare did not mirror: {xs}')


if __name__ == '__main__':
    unittest.main()
