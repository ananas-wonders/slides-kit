"""Browser checks for the workshop style: contract tokens, brand colour, layout, RTL, cues."""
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

BRANDS = {
    'purple': {'brand': '#7B2CBF', 'ink': '#6A22A8', 'lit': '#D8B4FF', 'on': '#FFFFFF'},
    'yellow': {'brand': '#F4D35E', 'ink': '#6B5200', 'lit': '#FFE9A8', 'on': '#1D1B45'},
    'green': {'brand': '#0A6E5C', 'ink': '#075043', 'lit': '#8FF0D0', 'on': '#FFFFFF'},
}


def build(folder, out):
    r = subprocess.run(
        [sys.executable, str(KIT / 'scripts/build.py'), str(folder), '--style', 'workshop',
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


def reveal(pg):
    pg.evaluate('KIT.finish()')
    pg.wait_for_timeout(120)
    pg.evaluate('KIT.next()')
    pg.wait_for_timeout(750)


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
  const cs=getComputedStyle(p); let sz=parseFloat(cs.fontSize);
  const svg=p.closest('svg');
  if(svg&&p.getScreenCTM){const m=p.getScreenCTM(); sz*=Math.hypot(m.a,m.b)/k;}
  const r=document.createRange();r.selectNodeContents(t); const b=block(p);
  for(const q of r.getClientRects()){ if(q.width<2)continue;
   const mid=(q.top+q.bottom)/2/k, half=sz*.42;
   out.push({t:s.slice(0,50),b:idOf(b),art:!!p.closest('.art,.pic,.va'),
    x:q.left/k,r:q.right/k,y:mid-half,d:mid+half});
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


def parse_rgb(s):
    nums = [float(x) for x in re.findall(r'[\d.]+', s)[:3]]
    return tuple(int(x) for x in nums)


def hex_rgb(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(col):
    fn = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (fn(v / 255) for v in col[:3])
    return .2126 * r + .7152 * g + .0722 * b


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


def delta_e(a, b):
    def lab(c):
        r, g, bl = (v / 255 for v in c[:3])
        f = lambda x: x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
        r, g, bl = f(r), f(g), f(bl)
        x = (r * .4124564 + g * .3575761 + bl * .1804375) / .95047
        y = r * .2126729 + g * .7151522 + bl * .0721750
        z = (r * .0193339 + g * .1191920 + bl * .9503041) / 1.08883
        g_ = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
        fx, fy, fz = g_(x), g_(y), g_(z)
        return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))

    L1, a1, b1 = lab(a)
    L2, a2, b2 = lab(b)
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = .5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7))) if Cb else 0
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0
    dLp, dCp = L2 - L1, C2p - C1p
    dhp = 0 if C1p * C2p == 0 else (
        h2p - h1p if abs(h2p - h1p) <= 180 else
        (h2p - h1p - 360 if h2p - h1p > 180 else h2p - h1p + 360))
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lb, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2
    else:
        hbp = (h1p + h2p - 360) / 2
    T = (1 - .17 * math.cos(math.radians(hbp - 30)) + .24 * math.cos(math.radians(2 * hbp)) +
         .32 * math.cos(math.radians(3 * hbp + 6)) - .20 * math.cos(math.radians(4 * hbp - 63)))
    dth = 30 * math.exp(-((hbp - 275) / 25) ** 2)
    Rc = 2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7)) if Cbp else 0
    Sl = 1 + .015 * (Lb - 50) ** 2 / math.sqrt(20 + (Lb - 50) ** 2)
    Sc, Sh = 1 + .045 * Cbp, 1 + .015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dth)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 +
                     Rt * (dCp / Sc) * (dHp / Sh))


BRAND_DECK = {
    'title': 'Brand check', 'subtitle': 'One deck for every colour place',
    'event': 'Team day', 'names': ['Alex Morgan'], 'style': 'workshop',
    'sections': [
        {'title': 'First part', 'speaker': 'Alex', 'slides': [
            {'id': 'cover', 'type': 'cover', 'right': '5 min', 'notes': 'x'},
            {'id': 'why', 'type': 'points', 'title': 'Two things',
             'items': [{'icon': 'clock', 'head': 'Time', 'text': 'Six weeks left.'},
                       {'icon': 'coins', 'head': 'Money', 'text': 'Budget is fine.'}], 'notes': 'x'},
            {'id': 'number', 'type': 'number', 'title': 'Hours back', 'number': '136',
             'unit': 'hours', 'text': 'of time saved', 'notes': 'x'},
            {'id': 'compare', 'type': 'compare', 'title': 'Before and after',
             'a': {'head': 'Three lines', 'value': '27', 'unit': 'min', 'text': 'Average wait'},
             'b': {'head': 'One line', 'value': '8', 'unit': 'min', 'text': 'Same counters'},
             'verdict': 'Nobody works faster.', 'notes': 'x'},
            {'id': 'vote', 'type': 'vote', 'title': 'Pick one',
             'options': ['First', 'Second', 'Third'], 'example': [5, 9, 6],
             'verdict': 'Second wins.', 'notes': 'x'},
            {'id': 'bars', 'type': 'chart', 'title': 'Bars', 'caption': 'One marked',
             'data': [{'label': 'A', 'value': 4}, {'label': 'B', 'value': 9, 'hi': True},
                      {'label': 'C', 'value': 2}], 'notes': 'x'},
            {'id': 'lines', 'type': 'chart', 'title': 'Four lines', 'caption': 'Four series',
             'series': [{'name': 'A', 'points': [[1, 1], [2, 2], [3, 3]]},
                        {'name': 'B', 'points': [[1, 2], [2, 3], [3, 4]]},
                        {'name': 'C', 'points': [[1, 3], [2, 4], [3, 5]]},
                        {'name': 'D', 'points': [[1, 4], [2, 5], [3, 6]]}], 'notes': 'x'},
            {'id': 'lineshi', 'type': 'chart', 'title': 'Four lines marked', 'caption': 'D marked',
             'series': [{'name': 'A', 'points': [[1, 1], [2, 2], [3, 3]]},
                        {'name': 'B', 'points': [[1, 2], [2, 3], [3, 4]]},
                        {'name': 'C', 'points': [[1, 3], [2, 4], [3, 5]]},
                        {'name': 'D', 'hi': True, 'points': [[1, 4], [2, 5], [3, 6]]}], 'notes': 'x'},
        ]},
        {'title': 'Second part', 'speaker': 'Sam', 'slides': [
            {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'One marked',
             'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 10},
             'series': [{'name': 'One', 'expr': 'x', 'hi': True}, {'name': 'Two', 'expr': 'x/2'}],
             'say': 'At {x}, one is {a} and two is {b}.', 'notes': 'x'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
             'options': ['Wrong', 'Right', 'Also wrong', 'Fourth wrong'], 'answer': 1, 'seconds': 0,
             'why': 'Because it is.', 'notes': 'x'},
            {'id': 'steps', 'type': 'steps', 'title': 'Steps',
             'items': [{'head': 'One', 'text': 'First.'}, {'head': 'Two', 'text': 'Second.'},
                       {'head': 'Three', 'text': 'Third.'}, {'head': 'Four', 'text': 'Fourth.'}],
             'notes': 'x'},
            {'id': 'state', 'type': 'statement', 'text': 'A short statement.',
             'sub': 'And a line under it.', 'notes': 'x'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you', 'text': 'Questions?', 'notes': 'x'},
        ]}]
}

VOTE_DECK = {
    'title': 'Shares', 'style': 'workshop',
    'sections': [{'title': 'Votes', 'speaker': '', 'slides': [
        {'id': f'v{k}', 'type': 'vote', 'title': f'Share {k}',
         'options': ['A', 'B'], 'example': ex, 'verdict': 'Done.', 'notes': 'x'}
        for k, ex in enumerate([[0, 100], [1, 99], [50, 50], [99, 1], [100, 0]])
    ]}]
}

RTL_DECK = {
    'title': 'خط واحد أو ثلاثة؟',
    'subtitle': 'نفس الموظفين ونفس العملاء. تغيير صغير يعيد للجميع 19 دقيقة كل يوم.',
    'event': 'لقاء فريق الخدمة 2026',
    'names': ['ليلى حسن', 'عمر خالد'],
    'style': 'workshop', 'lang': 'ar', 'dir': 'rtl',
    'sections': [{
        'title': 'السؤال', 'speaker': 'ليلى حسن',
        'slides': [
            {'id': 'cover', 'type': 'cover', 'right': '10 دقائق', 'notes': 'ملاحظات المتحدث هنا'},
            {'id': 'guess', 'type': 'vote', 'title': 'أي طابور تختار؟',
             'options': [{'head': 'ثلاثة طوابير', 'art': 'demo'}, {'head': 'طابور مشترك', 'art': 'demo'}],
             'example': [9, 3], 'verdict': 'معظم الناس يختارون الطابور الأقصر.', 'notes': 'ملاحظات'},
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
            {'id': 'where', 'type': 'points', 'title': 'ثلاثة أسباب تجعل المشاركة أفضل',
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
             'say': 'مع ثلاثة طوابير منفصلة يبقى الانتظار 27 دقيقة.',
             'source': 'نموذج اختبار للأرقام', 'notes': 'ملاحظات'},
            {'id': 'chart-line', 'type': 'chart', 'title': 'الفارق يتسع بسرعة مع الازدحام',
             'caption': 'متوسط الانتظار بالدقائق حسب نسبة انشغال الموظفين',
             'xunit': '%',
             'series': [{'name': 'ثلاثة طوابير', 'points': [[50, 3], [70, 7], [90, 27], [95, 57]]},
                        {'name': 'طابور واحد', 'points': [[50, 0.5], [70, 1.6], [90, 8], [95, 18]]}],
             'source': 'نموذج اختبار للأرقام', 'notes': 'ملاحظات'},
            {'id': 'quiz', 'type': 'quiz',
             'question': 'مركز خدمة فيه ثلاثة مكاتب. ما الذي يجعل الطابور المشترك أسرع؟',
             'options': ['الموظفون يعملون أسرع تحت الضغط', 'لا يبقى مكتب عاطلاً بينما ينتظر أحد',
                         'عملاء أقل يأتون', 'كل عميل يحتاج وقتاً أقل'],
             'answer': 1, 'seconds': 0, 'why': 'العمل نفسه. الانتظار مقسم فلا يضيع مكتب.',
             'notes': 'ملاحظات'},
        ]}, {
        'title': 'الخطوات', 'speaker': 'عمر خالد',
        'slides': [
            {'id': 'steps', 'type': 'steps', 'title': 'التحويل في ظهيرة واحدة',
             'items': [{'head': 'علّم مدخلاً واحداً', 'text': 'ضع نقطة بداية واحدة واضحة.'},
                       {'head': 'وجّه الطابور', 'text': 'استخدم حبلاً أو شريط أرضية.'},
                       {'head': 'نادِ التالي', 'text': 'ضوء أو إشارة يد تظهر المكتب الحر.'},
                       {'head': 'قس أسبوعاً', 'text': 'سجل عشرة عملاء يومياً قبل وبعد.'}], 'notes': 'ملاحظات'},
            {'id': 'close', 'type': 'statement', 'text': 'لا تضف مكتباً. احذف طابورين.',
             'sub': 'نفس الموظفين ونفس العملاء، 19 دقيقة تعود للجميع.', 'notes': 'ملاحظات'},
            {'id': 'custom', 'type': 'custom', 'title': 'أين يقف فريقك اليوم؟',
             'html': '<p dir="rtl">نص مخصص يوضح الفكرة بجملة واحدة.</p>'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً لحسن استماعكم',
             'text': 'هل لديكم أسئلة؟', 'notes': 'ملاحظات'},
        ]}],
    'backup': [{'id': 'b-lines', 'type': 'chart', 'title': 'احتياطي: الأرقام خلف المنحنى',
                'caption': 'متوسط الانتظار بالدقائق',
                'series': [{'name': 'ثلاثة طوابير', 'points': [[50, 3], [70, 7], [90, 27]]},
                           {'name': 'طابور واحد', 'points': [[50, 0.5], [70, 1.6], [90, 8]]}],
                'notes': 'ملاحظات'}]
}


EDGE_DECK = {
    'title': 'Edge cases', 'style': 'workshop',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'qshort', 'type': 'quote', 'text': 'Hi.', 'who': 'A.',
         'role': 'Tester', 'notes': 'A short quote.'},
        {'id': 'p2', 'type': 'points', 'title': 'Plan',
         'items': [{'head': 'Stop'}, {'head': 'Fix'}], 'notes': 'Two points.'},
        {'id': 's2', 'type': 'steps', 'title': 'Do',
         'items': [{'head': 'One', 'text': 'First.'},
                   {'head': 'Two', 'text': 'Second.'}], 'notes': 'Two steps.'},
        {'id': 'quiz2', 'type': 'quiz', 'question': 'Which?', 'options': ['A', 'B'],
         'answer': 0, 'seconds': 15, 'why': 'Short.', 'notes': 'Two options.'},
        {'id': 'quiz3', 'type': 'quiz', 'question': 'Which?', 'options': ['A', 'B', 'C'],
         'answer': 1, 'seconds': 0, 'why': 'Short.', 'notes': 'Three options.'},
        {'id': 'vote4', 'type': 'vote', 'title': 'Pick',
         'options': ['Alpha long option', 'Beta long option',
                     'Gamma long option', 'Delta long option'],
         'example': [10, 12, 8, 6],
         'verdict': 'Alpha wins, but Beta has a long second line that must sit below the cards cleanly.',
         'notes': 'Four long options.'},
        {'id': 'cmp-a', 'type': 'compare', 'title': 'Marked left', 'hi': 'a',
         'a': {'head': 'Left', 'value': '2', 'unit': 'min', 'text': 'Marked'},
         'b': {'head': 'Right', 'value': '4', 'unit': 'min', 'text': 'Plain'},
         'verdict': 'Left matters.', 'notes': 'Marked left.'},
        {'id': 'cmp-b', 'type': 'compare', 'title': 'Marked right', 'hi': 'b',
         'a': {'head': 'Left', 'value': '2', 'unit': 'min', 'text': 'Plain'},
         'b': {'head': 'Right', 'value': '4', 'unit': 'min', 'text': 'Marked'},
         'verdict': 'Right matters.', 'notes': 'Marked right.'},
        {'id': 'cmp-none', 'type': 'compare', 'title': 'No mark', 'hi': 'none',
         'a': {'head': 'Left', 'value': '2', 'unit': 'min', 'text': 'Plain'},
         'b': {'head': 'Right', 'value': '4', 'unit': 'min', 'text': 'Plain'},
         'verdict': 'No mark.', 'notes': 'No mark.'},
        {'id': 'end', 'type': 'statement', 'text': 'Done.', 'notes': 'Last slide.'},
    ]}]
}

EDGE_AR_DECK = {
    'title': 'حواف', 'style': 'workshop', 'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
    'sections': [{'title': 'واحد', 'slides': [
        {'id': 'cover', 'type': 'cover', 'title': 'عنوان قصير',
         'subtitle': 'نص فرعي قصير', 'right': 'خمس دقائق', 'notes': 'غلاف.'},
        {'id': 'cust', 'type': 'custom', 'title': 'نص مخصص',
         'html': '<div style="height:100%;display:flex;flex-direction:column;'
                 'justify-content:center;gap:28px"><p style="margin:0;font-size:50px;'
                 'line-height:1.08;font-weight:700">سطر مخصص.</p><div style="display:grid;'
                 'grid-template-columns:repeat(2,minmax(0,1fr));gap:22px">'
                 '<div style="border-top:8px solid var(--ink);padding-top:18px">'
                 '<b style="font-size:74px;line-height:.9;display:block">١</b>'
                 '<span style="font-size:32px;line-height:1.25;display:block">'
                 'لا ينتقل أي موقف بعد تشغيل أول ترام.</span></div>'
                 '<div style="border-top:8px solid var(--ink);padding-top:18px">'
                 '<b style="font-size:74px;line-height:.9;display:block">٢</b>'
                 '<span style="font-size:32px;line-height:1.25;display:block">'
                 'يفتح موقف المستشفى في السنة الأولى.</span></div></div></div>',
         'notes': 'نص مخصص.'},
        {'id': 'qar', 'type': 'quiz',
         'question': 'أَيُّ تَغْيِيرٍ يُقَلِّلُ رِحْلَاتِ السَّيَّارَاتِ؟',
         'options': ['خيار أول', 'خيار ثان', 'خيار ثالث'], 'answer': 1,
         'seconds': 15, 'why': 'لأن الإجابة الثانية هي الأصح.', 'notes': 'اختبار.'},
        {'id': 'cmp', 'type': 'compare', 'title': 'مقارنة', 'hi': 'a',
         'a': {'head': 'سيارات أقل', 'value': '٨٬٩٤٠', 'unit': 'يوميًا',
               'text': 'نص قصير'},
         'b': {'head': 'سيارات أكثر', 'value': '٢١٬٠٦٠', 'unit': 'يوميًا',
               'text': 'نص آخر'},
         'verdict': 'الجملة الختامية.', 'notes': 'مقارنة.'},
        {'id': 'end', 'type': 'statement', 'text': 'انتهى.', 'notes': 'النهاية.'},
    ]}]
}


class WorkshopStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        W = cls.work = Path(cls.tmp.name)
        cls.html = {}
        for name, src in [('stress', KIT / 'tests/stress'), ('one-line', KIT / 'examples/one-line-or-three')]:
            dst = W / name
            shutil.copytree(src, dst)
            cls.html[name] = build(dst, W / f'{name}.html')
        write_deck(W / 'brand', BRAND_DECK)
        cls.html['brand'] = build(W / 'brand', W / 'brand.html')
        for name, b in BRANDS.items():
            css = (f"#stage{{--brand:{b['brand']};--brand-ink:{b['ink']};"
                   f"--brand-lit:{b['lit']};--brand-on:{b['on']}}}")
            write_deck(W / f'brand-{name}', BRAND_DECK, custom_css=css)
            cls.html[f'brand-{name}'] = build(W / f'brand-{name}', W / f'brand-{name}.html')
            write_deck(W / f'votes-{name}', VOTE_DECK, custom_css=css)
            cls.html[f'votes-{name}'] = build(W / f'votes-{name}', W / f'votes-{name}.html')
        write_deck(W / 'votes', VOTE_DECK)
        cls.html['votes'] = build(W / 'votes', W / 'votes.html')
        write_deck(W / 'rtl', RTL_DECK,
                   custom_js="KIT_ART.demo=(w,h)=>`<svg width='${w}' height='${h}'>"
                             "<rect width='97%' height='97%' fill='var(--line)'/></svg>`;")
        cls.html['rtl'] = build(W / 'rtl', W / 'rtl.html')
        write_deck(W / 'edge', EDGE_DECK)
        cls.html['edge'] = build(W / 'edge', W / 'edge.html')
        write_deck(W / 'edge-ar', EDGE_AR_DECK)
        cls.html['edge-ar'] = build(W / 'edge-ar', W / 'edge-ar.html')
        cls.html['full'] = build(KIT / 'tests' / 'decks' / 'full', W / 'full.html')
        cls.html['full-ar'] = build(KIT / 'tests' / 'decks' / 'full-ar', W / 'full-ar.html')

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
                    'style': 'workshop', 'words': {'answer': word},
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

    def test_style_contract_tokens_and_no_hex_in_style_js(self):
        css = (KIT / 'styles/workshop/style.css').read_text(encoding='utf-8')
        js = (KIT / 'styles/workshop/style.js').read_text(encoding='utf-8')
        head, _, rest = css.partition('}')
        for tok in ['--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi', '--bar',
                    '--panel', '--focus', '--c1', '--c2', '--c3', '--c4',
                    '--ct1', '--ct2', '--ct3', '--ct4']:
            self.assertIn(tok + ':', head, f'token {tok} missing from #stage')
        for var in ('--brand', '--brand-ink', '--brand-lit', '--brand-on'):
            self.assertIn(var, css, f'{var} not used by style.css')
            self.assertIn(var, head, f'{var} fallback missing from #stage')
        self.assertFalse(re.search(r'#[0-9a-fA-F]{3,8}\b', js),
                         'style.js must not contain hex colours; use CSS variables')
        # the highlight stays coral (not the brand) in this style
        hi = re.search(r'--hi:\s*([^;]+)', head)
        self.assertTrue(hi and '#F45B43' in hi.group(1).upper(), f'--hi should keep coral: {hi}')
        # style-only tokens and art palette live in the token block
        self.assertFalse(re.search(r'#[0-9a-fA-F]{3,8}\b', rest),
                         'hex colour outside the #stage token block')
        self.assertIn('"Baloo Bhaijaan 2"', css)
        self.assertRegex(css, r'--sans:\s*Rubik,\s*"Baloo Bhaijaan 2"')
        self.assertRegex(css, r'font-family:\s*var\(--sans\)')

    def test_tokens_contrast_and_four_series_distinct(self):
        with Page() as pg:
            open_deck(pg, self.html['brand'])
            val = pg.evaluate("""() => {
                const c = getComputedStyle(document.getElementById('stage'));
                const out = {};
                for (const k of ['bg','ink','sub','hi','hit','onhi','panel','focus',
                                 'c1','c2','c3','c4','ct1','ct2','ct3','ct4','line'])
                    out[k] = c.getPropertyValue('--' + k).trim();
                return out;
            }""")
            for k, v in val.items():
                self.assertTrue(v, f'--{k} empty')
            g = {k: hex_rgb(v) for k, v in val.items() if v.startswith('#')}
            panel, bg = g['panel'], g['bg']
            self.assertGreaterEqual(ratio(g['ink'], bg), 4.5, 'ink on bg')
            self.assertGreaterEqual(ratio(g['sub'], bg), 4.5, 'sub on bg')
            self.assertGreaterEqual(ratio(g['sub'], panel), 4.5, 'sub on panel')
            self.assertGreaterEqual(ratio(g['hi'], panel), 3.0, 'coral hi on panel')
            self.assertGreaterEqual(ratio(g['hit'], bg), 3.0, 'hit kicker on bg')
            self.assertGreaterEqual(ratio(g['onhi'], g['hi']), 4.5, 'onhi on hi')
            cs = [g[f'c{i}'] for i in range(1, 5)]
            cts = [g[f'ct{i}'] for i in range(1, 5)]
            for i, c in enumerate(cs, 1):
                self.assertGreaterEqual(ratio(c, panel), 3.0, f'c{i} on panel')
                self.assertNotEqual(c, g['hi'], f'c{i} equals hi')
            for i, c in enumerate(cts, 1):
                self.assertGreaterEqual(ratio(c, panel), 4.5, f'ct{i} on panel')
            for i in range(4):
                for j in range(i + 1, 4):
                    self.assertGreater(delta_e(cs[i], cs[j]), 15,
                                       f'c{i+1} and c{j+1} too close')
            for i in range(4):
                self.assertGreater(delta_e(cs[i], g['hi']), 15, f'c{i+1} too close to hi')

    def test_brand_colour_reaches_every_role_and_keeps_coral(self):
        with Page() as pg:
            open_deck(pg, self.html['brand'])
            default = pg.evaluate("""() => {
                const s = getComputedStyle(document.getElementById('stage'));
                const cs = getComputedStyle(document.querySelector('.slide'));
                return {hi: s.getPropertyValue('--hi').trim(),
                        ink: s.getPropertyValue('--ink').trim(),
                        series: [1,2,3,4].map(i => s.getPropertyValue('--c' + i).trim())};
            }""")
            for name, b in BRANDS.items():
                open_deck(pg, self.html[f'brand-{name}'])
                brand, ink = hex_rgb(b['brand']), hex_rgb(b['ink'])
                lit, on = hex_rgb(b['lit']), hex_rgb(b['on'])
                stage = pg.evaluate("""() => {
                    const s = getComputedStyle(document.getElementById('stage'));
                    const sl = getComputedStyle(document.querySelector('.slide'));
                    return {bl: s.getPropertyValue('--bl').trim(),
                            bink: s.getPropertyValue('--b-ink').trim(),
                            lit: s.getPropertyValue('--b-lit').trim(),
                            on: s.getPropertyValue('--b-on').trim(),
                            hi: s.getPropertyValue('--hi').trim(),
                            line: sl.getPropertyValue('--line').trim()};
                }""")
                self.assertEqual(hex_rgb(stage['bl']), brand, f'{name}: --bl')
                self.assertEqual(hex_rgb(stage['bink']), ink, f'{name}: --b-ink')
                self.assertEqual(hex_rgb(stage['lit']), lit, f'{name}: --b-lit')
                self.assertEqual(hex_rgb(stage['on']), on, f'{name}: --b-on')
                self.assertEqual(stage['hi'].upper(), default['hi'].upper(), f'{name}: coral changed')

                show(pg, slide_index(pg, 'cover'))
                pawn = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .art svg circle')]
                    .map(e => {const c = getComputedStyle(e);
                      return {fill: c.fill, stroke: c.stroke, sw: parseFloat(c.strokeWidth) || 0}})""")
                self.assertTrue(pawn and parse_rgb(pawn[0]['fill']) == brand, f'{name}: first pawn {pawn[:1]}')
                self.assertGreater(pawn[0]['sw'], 0, f'{name}: first pawn needs an edge {pawn[:1]}')
                if name == 'yellow':
                    self.assertGreaterEqual(ratio(parse_rgb(pawn[0]['stroke']), hex_rgb('#FFC933')), 3.0,
                                            f'pale yellow brand pawn needs a visible edge: {pawn[:1]}')

                sec = pg.evaluate("KIT.L.findIndex(s => s.type === 'section')")
                show(pg, sec)
                sec_style = pg.evaluate("""() => {
                    const sl = document.querySelector('.slide.on');
                    const nx = sl.querySelector('.nx');
                    return {bg: getComputedStyle(sl).backgroundColor,
                            color: getComputedStyle(sl.querySelector('h2')).color,
                            nxBg: getComputedStyle(nx).backgroundColor,
                            nxColor: getComputedStyle(nx).color,
                            nxShadow: getComputedStyle(nx).boxShadow};
                }""")
                self.assertEqual(parse_rgb(sec_style['bg']), brand, f'{name}: section ground')
                self.assertEqual(parse_rgb(sec_style['color']), on, f'{name}: section title')
                self.assertGreaterEqual(ratio(parse_rgb(sec_style['nxColor']), hex_rgb('#FFC933')), 4.5,
                                        f'{name}: section Next pill text')

                show(pg, slide_index(pg, 'why'))
                pts = pg.evaluate("""() => {
                    const li = document.querySelector('.slide.on .pts li');
                    const ic = li.querySelector('.ic');
                    return {bg: getComputedStyle(ic).backgroundColor,
                            color: getComputedStyle(ic).color};
                }""")
                self.assertEqual(parse_rgb(pts['bg']), brand, f'{name}: first point icon')
                self.assertEqual(parse_rgb(pts['color']), on, f'{name}: first point icon symbol')

                show(pg, slide_index(pg, 'number'))
                num = pg.evaluate("getComputedStyle(document.querySelector('.slide.on .one .big b')).color")
                self.assertEqual(parse_rgb(num), ink, f'{name}: ticket number')
                self.assertGreaterEqual(ratio(parse_rgb(num), hex_rgb('#FFFFFF')), 4.5,
                                        f'{name}: ticket number on white')

                show(pg, slide_index(pg, 'compare'))
                sides = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .side')].map(e => ({
                    hi: e.classList.contains('hi'),
                    bg: getComputedStyle(e).backgroundColor, color: getComputedStyle(e).color}))""")
                marked = [x for x in sides if x['hi']]
                plain = [x for x in sides if not x['hi']]
                self.assertEqual(len(marked), 1, f'{name}: one marked compare side')
                self.assertEqual(parse_rgb(marked[0]['bg']), hex_rgb('#F45B43'),
                                 f'{name}: marked compare side is coral')
                self.assertEqual(parse_rgb(marked[0]['color']), hex_rgb('#1D1B45'),
                                 f'{name}: marked compare text is ink')
                self.assertEqual(parse_rgb(plain[0]['bg']), (255, 255, 255),
                                 f'{name}: plain compare side is a white card')
                self.assertEqual(parse_rgb(plain[0]['color']), hex_rgb('#1D1B45'),
                                 f'{name}: plain compare text is ink')

                show(pg, slide_index(pg, 'vote'), full=False)
                reveal(pg)
                vo = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .vo')].map(e => ({
                    win: e.classList.contains('win'),
                    fill: getComputedStyle(e.querySelector('.bar i')).backgroundColor,
                    b: getComputedStyle(e.querySelector('.bar b')).backgroundColor}))""")
                self.assertEqual(parse_rgb(vo[0]['fill']), brand, f'{name}: vote bar fill')
                wins = [v for v in vo if v['win']]
                self.assertEqual(len(wins), 1, f'{name}: one winner')
                self.assertEqual(parse_rgb(wins[0]['fill']), hex_rgb('#F45B43'),
                                 f'{name}: winner bar coral')

                show(pg, slide_index(pg, 'bars'))
                bars = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht rect')].map(e => ({
                    fill: getComputedStyle(e).fill,
                    hi: (e.getAttribute('fill') || '').includes('--hi'),
                    stroke: e.getAttribute('stroke') || ''}))""")
                plain = [x for x in bars if not x['hi']]
                self.assertTrue(plain, f'{name}: no plain bars')
                self.assertEqual(parse_rgb(plain[0]['fill']), ink, f'{name}: chart bar')
                self.assertTrue(any(x['hi'] and x['stroke'] for x in bars),
                                f'{name}: highlighted bar needs a shape cue')

                show(pg, slide_index(pg, 'lines'))
                strokes = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht path.dr')]
                    .map(e => getComputedStyle(e).stroke)""")
                vals = [parse_rgb(x) for x in strokes]
                self.assertEqual(len(vals), 4, f'{name}: four lines')
                self.assertEqual(len(set(vals)), 4, f'{name}: duplicate series {vals}')
                self.assertEqual(vals[0], ink, f'{name}: first series follows brand-ink')
                self.assertNotIn(hex_rgb('#F45B43'), vals, f'{name}: series uses coral hi')
                for i in range(4):
                    for j in range(i + 1, 4):
                        self.assertGreater(delta_e(vals[i], vals[j]), 15,
                                           f'{name}: series {i+1}/{j+1} too close {vals}')

                show(pg, slide_index(pg, 'lineshi'))
                strokes = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht path.dr')]
                    .map(e => getComputedStyle(e).stroke)""")
                vals = [parse_rgb(x) for x in strokes]
                self.assertEqual(len(set(vals)), 4, f'{name}: highlighted four lines clash {vals}')
                self.assertEqual(vals.count(hex_rgb('#F45B43')), 1,
                                 f'{name}: marked series keeps coral {vals}')

                show(pg, slide_index(pg, 'explore'))
                ex = pg.evaluate("""() => ({
                    mark: getComputedStyle(document.querySelector('.slide.on .cht .mk circle')).fill,
                    knb: getComputedStyle(document.querySelector('.slide.on .knb')).backgroundColor,
                    hiStroke: getComputedStyle(document.querySelector(
                        '.slide.on .cht path.dr[stroke="var(--hi)"]')).strokeWidth,
                    loStroke: getComputedStyle(document.querySelector(
                        '.slide.on .cht path.dr:not([stroke="var(--hi)"])')).strokeWidth})""")
                self.assertEqual(parse_rgb(ex['mark']), hex_rgb('#F45B43'),
                                 f'{name}: marked dot stays coral')
                self.assertEqual(parse_rgb(ex['knb']), brand, f'{name}: slider knob')
                self.assertGreater(float(ex['hiStroke'].replace('px', '')),
                                   float(ex['loStroke'].replace('px', '')),
                                   f'{name}: highlighted line thicker')

                show(pg, slide_index(pg, 'quiz'))
                qz = pg.evaluate("""() => {
                    const li = document.querySelector('.slide.on .opts li');
                    const k = li.querySelector('.k');
                    const last = document.querySelector('.slide.on .opts li:nth-child(4)');
                    return {bg: getComputedStyle(li).backgroundColor, color: getComputedStyle(li).color,
                            kColor: getComputedStyle(k).color,
                            lastColor: getComputedStyle(last).color};
                }""")
                self.assertEqual(parse_rgb(qz['bg']), brand, f'{name}: quiz option one')
                self.assertEqual(parse_rgb(qz['color']), on, f'{name}: quiz option one text')
                self.assertEqual(parse_rgb(qz['lastColor']), lit, f'{name}: dark option uses lit brand')

                show(pg, slide_index(pg, 'steps'))
                st = pg.evaluate("""() => {
                    const n = document.querySelector('.slide.on .stp .n');
                    const last = document.querySelector('.slide.on .stp li:nth-child(4) .n');
                    return {bg: getComputedStyle(n).backgroundColor, color: getComputedStyle(n).color,
                            lastColor: getComputedStyle(last).color};
                }""")
                self.assertEqual(parse_rgb(st['bg']), brand, f'{name}: first step marker')
                self.assertEqual(parse_rgb(st['color']), on, f'{name}: first step number')
                self.assertEqual(parse_rgb(st['lastColor']), lit, f'{name}: dark step uses lit brand')

                mark = pg.evaluate("getComputedStyle(document.getElementById('tl').querySelector('.mark'))"
                                   ".backgroundColor")
                self.assertEqual(parse_rgb(mark), ink, f'{name}: timeline pawn')
                if name == 'yellow':
                    bgc = hex_rgb('#FFC933')
                    self.assertGreaterEqual(ratio(parse_rgb(mark), bgc), 3.0,
                                            'pale yellow brand must still show on the yellow table')

    def test_points_gap_thanks_and_vote_alignment(self):
        with Page() as pg:
            open_deck(pg, self.html['stress'])
            for sid in ('p2', 'p4', 'p6'):
                show(pg, slide_index(pg, sid))
                gaps = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .pts li')].map(li => {
                    const ic = li.querySelector('.ic').getBoundingClientRect();
                    const h = li.querySelector('h3').getBoundingClientRect();
                    // two or three points stack; four or more have the icon beside the words
                    return li.parentElement.children.length > 3 ? h.left - ic.right : h.top - ic.bottom;
                })""")
                gap = pg.evaluate("""() => {
                  const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
                  return Math.max(...[...document.querySelectorAll('.slide.on .pts li')]
                    .map(li => (li.getBoundingClientRect().bottom -
                      li.querySelector('p').getBoundingClientRect().bottom) / k));
                }""")
                self.assertLess(gap, 60, f'{sid}: the lower half of the cards is empty')
                self.assertTrue(gaps, f'{sid}: no points')
                for gap in gaps:
                    self.assertGreaterEqual(gap, 0, f'{sid}: icon hits text')
                    self.assertLessEqual(gap, 60, f'{sid}: icon-text gap {gap:.0f}')
                self.assertLessEqual(max(gaps) - min(gaps), 2, f'{sid}: uneven gaps {gaps}')

            show(pg, slide_index(pg, 'thanks'))
            th = pg.evaluate("""() => {
                const h = document.querySelector('.slide.on h1');
                const r = document.createRange(); r.selectNodeContents(h);
                const hr = r.getBoundingClientRect();
                const sub = document.querySelector('.slide.on .sub').getBoundingClientRect();
                const names = document.querySelector('.slide.on .names').getBoundingClientRect();
                return {hRight: hr.right, subLeft: sub.left, hBottom: hr.bottom, namesTop: names.top};
            }""")
            self.assertLessEqual(th['hRight'], th['subLeft'] - 12,
                                 f'long thanks title touches the message card: {th}')
            self.assertLessEqual(th['hBottom'], th['namesTop'] - 8,
                                 f'thanks names too close to title: {th}')
            nsize = pg.evaluate("parseFloat(getComputedStyle(document.querySelector("
                                "'.slide.on .names.many span')).fontSize)")
            self.assertGreaterEqual(nsize, 26, f'six names too small: {nsize}')

            show(pg, slide_index(pg, 'vote3'), full=False)
            pg.evaluate('KIT.finish()')
            pg.wait_for_timeout(200)
            text_gap = pg.evaluate("""() => {
                const c = document.querySelector('.slide.on .vo');
                const t = c.querySelector('.tal').getBoundingClientRect();
                const cr = c.getBoundingClientRect();
                return {bottom: cr.bottom - t.bottom, top: t.top - cr.top};
            }""")
            open_deck(pg, self.html['one-line'])
            show(pg, slide_index(pg, 'guess'), full=False)
            pg.evaluate('KIT.finish()')
            pg.wait_for_timeout(200)
            art_gap = pg.evaluate("""() => {
                const c = document.querySelector('.slide.on .vo');
                const t = c.querySelector('.tal').getBoundingClientRect();
                const cr = c.getBoundingClientRect();
                return {bottom: cr.bottom - t.bottom, top: t.top - cr.top};
            }""")
            # a vote card without drawings follows its own text instead of keeping an
            # empty drawing place: the controls sit in the card with a clear lower pad
            self.assertGreaterEqual(text_gap['bottom'], 12,
                                    f'text-only vote controls touch the card edge: {text_gap}')
            self.assertLessEqual(text_gap['bottom'], 60,
                                 f'text-only vote controls leave a hole below: {text_gap}')
            self.assertGreaterEqual(art_gap['bottom'], 8,
                                    f'art vote controls sit on the card edge: {art_gap}')

    def test_vote_percentage_contrast_at_every_share_and_brand(self):
        with Page() as pg:
            for deck in ['votes'] + [f'votes-{n}' for n in BRANDS]:
                open_deck(pg, self.html[deck])
                for k in range(5):
                    show(pg, slide_index(pg, f'v{k}'), full=False)
                    reveal(pg)
                    rows = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .vo')].map(vo => {
                        const b = vo.querySelector('.bar b');
                        const bs = getComputedStyle(b);
                        const r = b.getBoundingClientRect();
                        const vr = vo.getBoundingClientRect();
                        return {text: b.textContent, color: bs.color, bg: bs.backgroundColor,
                                inside: r.left >= vr.left - 1 && r.right <= vr.right + 1 &&
                                        r.top >= vr.top - 1 && r.bottom <= vr.bottom + 1};
                    })""")
                    for row in rows:
                        self.assertTrue(row['inside'], f'{deck}/v{k}: {row["text"]} leaves its card')
                        bg = parse_rgb(row['bg'])
                        alpha = re.findall(r'[\d.]+', row['bg'])
                        if len(alpha) > 3:
                            self.assertGreaterEqual(float(alpha[3]), .99,
                                                    f'{deck}/v{k}: percentage background transparent')
                        self.assertGreaterEqual(ratio(parse_rgb(row['color']), bg), 4.5,
                                                f'{deck}/v{k}: percentage contrast {row}')

    def test_non_colour_cues_quiz_vote_and_highlight(self):
        with Page() as pg:
            open_deck(pg, self.html['brand'])
            show(pg, slide_index(pg, 'quiz'), full=False)
            reveal(pg)
            q = pg.evaluate("""() => {
                const ok = document.querySelector('.slide.on .opts .ok');
                const c = getComputedStyle(ok);
                const badge = ok.querySelector('.mark .sg');
                const b = getComputedStyle(badge);
                return {outlineStyle: c.outlineStyle, outlineWidth: parseFloat(c.outlineWidth) || 0,
                        outlineColor: c.outlineColor, after: badge.textContent,
                        badgeBg: b.backgroundColor, badgeColor: b.color};
            }""")
            self.assertTrue(q['outlineWidth'] >= 6 and q['outlineStyle'] != 'none',
                            f'quiz correct card needs an ink outline: {q}')
            self.assertIn('✓', q['after'], f'quiz correct card needs a check badge: {q}')
            self.assertGreaterEqual(ratio(parse_rgb(q['badgeColor']), parse_rgb(q['badgeBg'])), 4.5,
                                    f'quiz badge contrast: {q}')

            show(pg, slide_index(pg, 'vote'), full=False)
            reveal(pg)
            v = pg.evaluate("""() => {
                const win = document.querySelector('.slide.on .vo.win');
                const c = getComputedStyle(win);
                const b = win.querySelector('.bar b');
                const after = getComputedStyle(b, '::after');
                const label = win.querySelector('.vwin');
                const lc = getComputedStyle(label);
                return {outlineWidth: parseFloat(c.outlineWidth) || 0,
                        outlineStyle: c.outlineStyle,
                        after: after.content, clip: after.clipPath,
                        afterW: parseFloat(after.width) || 0,
                        label: label.textContent.trim(),
                        labelDisplay: lc.display,
                        labelSize: parseFloat(lc.fontSize) || 0,
                        fill: getComputedStyle(win.querySelector('.bar i')).backgroundColor};
            }""")
            self.assertTrue(v['outlineWidth'] >= 6 and v['outlineStyle'] != 'none',
                            f'vote winner needs an outline: {v}')
            self.assertIn(v['after'], ('none', 'normal'), f'the old star must be gone: {v}')
            self.assertEqual(v['clip'], 'none', f'the old star must be gone: {v}')
            self.assertEqual(v['afterW'], 0, f'the old star must be gone: {v}')
            self.assertEqual(v['fill'], 'rgb(244, 91, 67)',
                             f'vote winner keeps the coral bar: {v}')
            self.assertIn(v['labelDisplay'], ('inline-flex', 'flex'),
                          f'vote winner needs the "Most votes" label: {v}')
            self.assertEqual(v['label'], 'Most votes')
            self.assertGreaterEqual(v['labelSize'], 26, f'winner label too small: {v}')

            show(pg, slide_index(pg, 'lineshi'))
            lines = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht path.dr')]
                .map(e => ({hi: e.getAttribute('stroke').includes('--hi'),
                            w: parseFloat(getComputedStyle(e).strokeWidth),
                            dash: getComputedStyle(e).strokeDasharray}))""")
            hi = [x for x in lines if x['hi']]
            lo = [x for x in lines if not x['hi']]
            self.assertTrue(hi and lo and min(x['w'] for x in hi) > max(x['w'] for x in lo),
                            f'highlight line needs a width cue: {lines}')
            self.assertTrue(all(x['dash'] in ('none', '1px', '') for x in hi),
                            f'a dashed line reads as a forecast: {lines}')

            show(pg, slide_index(pg, 'bars'))
            bars = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .cht rect')].map(e => ({
                hi: (e.getAttribute('fill') || '').includes('--hi'),
                stroke: e.getAttribute('stroke') || '', dash: e.getAttribute('stroke-dasharray') || ''}))""")
            hb = [x for x in bars if x['hi']]
            self.assertTrue(hb and all(x['stroke'] and x['dash'] for x in hb),
                            f'highlight bar needs a dashed outline: {bars}')

            show(pg, slide_index(pg, 'explore'))
            dot = pg.evaluate("""() => {
                const hi = document.querySelector('.slide.on .cht .mk circle[fill="var(--hi)"]');
                const lo = document.querySelector('.slide.on .cht .mk circle:not([fill="var(--hi)"])');
                const a = getComputedStyle(hi), b = getComputedStyle(lo);
                return {hi: parseFloat(a.strokeWidth), hiStroke: a.stroke, lo: parseFloat(b.strokeWidth)};
            }""")
            self.assertGreater(dot['hi'], dot['lo'], f'highlight dot needs an ink ring: {dot}')

    def test_focus_ring_and_rtl_every_slide(self):
        with Page() as pg:
            open_deck(pg, self.html['brand'])
            show(pg, slide_index(pg, 'vote'), full=False)
            pg.evaluate('KIT.finish()')
            pg.wait_for_timeout(150)
            pg.keyboard.press('Tab')
            pg.wait_for_timeout(80)
            f = pg.evaluate("""() => {
                const e = document.activeElement;
                const c = getComputedStyle(e);
                const s = getComputedStyle(document.getElementById('stage'));
                return {tag: e.tagName, outlineStyle: c.outlineStyle,
                        width: parseFloat(c.outlineWidth) || 0, color: c.outlineColor,
                        shadow: c.boxShadow, focus: s.getPropertyValue('--focus').trim(),
                        panel: s.getPropertyValue('--panel').trim()};
            }""")
            self.assertTrue(f['width'] >= 3 and f['outlineStyle'] != 'none', f'no focus ring: {f}')
            self.assertEqual(parse_rgb(f['color']), hex_rgb(f['focus']), f'focus ring colour: {f}')
            for g in ('#FFC933', '#FFFFFF', '#1D1B45', '#F45B43', '#2F55E8', '#7B2CBF'):
                gr = hex_rgb(g)
                ok = max(ratio(hex_rgb(f['focus']), gr), ratio(hex_rgb(f['panel']), gr))
                self.assertGreaterEqual(ok, 3.0, f'focus ring not visible on {g}')

            open_deck(pg, self.html['rtl'])
            seen = set(pg.evaluate('KIT.L.slice(0, KIT.MAIN).map(s => s.type)'))
            for required in ('cover', 'section', 'vote', 'compare', 'explore', 'picture', 'points',
                             'number', 'chart', 'quiz', 'steps', 'statement', 'thanks', 'custom'):
                self.assertIn(required, seen, f'missing slide type in RTL fixture: {required}')
            for i in range(pg.evaluate('KIT.L.length')):
                sid = pg.evaluate(f'KIT.els[{i}].id')
                gate = pg.evaluate(f'!!KIT.parts[{i}].gate')
                for full in ([False, True] if gate else [True]):
                    show(pg, i, full=full)
                    if not full:
                        pg.evaluate('KIT.finish()')
                        pg.wait_for_timeout(120)
                    probs = text_problems(pg.evaluate(MEASURE_JS))
                    state = 'after' if full else 'before'
                    self.assertFalse(probs, f'RTL slide {sid} ({state}): ' + '; '.join(probs[:8]))
            show(pg, slide_index(pg, 'number'))
            num = pg.evaluate("""() => {
                const big = document.querySelector('.slide.on .one .big').getBoundingClientRect();
                const say = document.querySelector('.slide.on .one .say').getBoundingClientRect();
                return {big: [big.left, big.right], say: [say.left, say.right]};
            }""")
            self.assertLessEqual(num['say'][1], num['big'][0] + 2,
                                 f'number ticket overlaps say in RTL: {num}')
            self.assertGreater(num['big'][0], 600, f'number ticket did not mirror: {num}')

            show(pg, slide_index(pg, 'cover'))
            m = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on'));
                const h = getComputedStyle(document.querySelector('.slide.on h1'));
                const art = document.querySelector('.slide.on .art svg');
                return {ff: c.fontFamily, lh: parseFloat(h.lineHeight) / parseFloat(h.fontSize),
                        artTransform: getComputedStyle(art).transform};
            }""")
            self.assertRegex(m['ff'], r'Rubik.*"Baloo Bhaijaan 2".*sans-serif')
            self.assertGreaterEqual(m['lh'], 1.12, f'Arabic cover leading: {m}')
            self.assertTrue(m['artTransform'].startswith('matrix(-1'),
                            f'RTL cover art should mirror: {m}')

            lh = {}
            show(pg, slide_index(pg, 'quiz'))
            lh['h2'] = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on .h h2'));
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh['h2'], 1.15, f'Arabic title leading: {lh}')
            show(pg, slide_index(pg, 'where'))
            lh['p'] = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on .pts p'));
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh['p'], 1.45, f'Arabic body leading: {lh}')
            show(pg, slide_index(pg, 'close'))
            lh['say'] = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on .say'));
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh['say'], 1.15, f'Arabic statement leading: {lh}')
            show(pg, slide_index(pg, 'steps'))
            lh['step'] = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on .stp p'));
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh['step'], 1.45, f'Arabic step body leading: {lh}')
            show(pg, slide_index(pg, 'cmp'))
            lh['val'] = pg.evaluate("""() => {
                const c = getComputedStyle(document.querySelector('.slide.on .val b'));
                return parseFloat(c.lineHeight) / parseFloat(c.fontSize);
            }""")
            self.assertGreaterEqual(lh['val'], 1.1, f'Arabic compare value leading: {lh}')

            show(pg, slide_index(pg, 'cmp'))
            xs = pg.evaluate("[...document.querySelectorAll('.slide.on .side')].map(e => e.getBoundingClientRect().left)")
            self.assertGreater(xs[0], xs[1], f'compare did not mirror in RTL: {xs}')

            clash = pg.evaluate("""() => {
                const a = document.querySelector('#tl .cnt').getBoundingClientRect();
                const b = document.querySelector('#tl .rail').getBoundingClientRect();
                return a.right > b.left && a.left < b.right;
            }""")
            self.assertFalse(clash, 'the counter sits on the timeline')
            d = pg.evaluate("getComputedStyle(document.querySelector('#tl .cnt')).direction")
            self.assertEqual(d, 'ltr', 'timeline counter should read left to right')

            show(pg, slide_index(pg, 'chart'))
            chart_dir = pg.evaluate("getComputedStyle(document.querySelector('.slide.on .cht')).direction")
            self.assertEqual(chart_dir, 'ltr', 'chart labels need a left-to-right coordinate system')


    def _boxes(self, pg, selector):
        return pg.evaluate("""(sel) => {
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return {l: r.left / k, t: r.top / k, r: r.right / k, b: r.bottom / k,
                    w: r.width / k, h: r.height / k}; };
          return [...document.querySelectorAll('.slide.on ' + sel)].map(rect);
        }""", selector)

    def test_edge_quiz_quote_points_steps_vote_and_compare(self):
        with Page() as pg:
            open_deck(pg, self.html['edge'])
            show(pg, slide_index(pg, 'qshort'))
            q = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k,
                        w: b.width / k, h: b.height / k}; };
              return {quo: r(s.querySelector('.quo')), qmain: r(s.querySelector('.qmain')),
                qtext: r(s.querySelector('.qtext')), qwho: r(s.querySelector('.qwho'))};
            }""")
            self.assertLess(q['qmain']['h'], q['quo']['h'] * .65,
                            f'short quote card still fills the body: {q}')
            self.assertGreater(q['qmain']['l'], 200, f'short quote card is not centred: {q}')
            self.assertLessEqual(q['qtext']['b'], q['qwho']['t'] + 1)

            show(pg, slide_index(pg, 'p2'))
            p = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const list = [...document.querySelectorAll('.slide.on .pts li')];
              return list.map(li => {
                const r = li.getBoundingClientRect();
                return {t: r.top / k, b: r.bottom / k, h: r.height / k,
                  sh: li.scrollHeight, ch: li.clientHeight};
              });
            }""")
            self.assertEqual(len(p), 2)
            self.assertTrue(all(c['h'] < 360 for c in p), f'two points still stretch: {p}')
            self.assertTrue(all(c['sh'] <= c['ch'] + 2 for c in p), f'two points overflow: {p}')
            self.assertLess(p[0]['t'], 500, 'two points are not centred in the body')

            show(pg, slide_index(pg, 's2'))
            st = self._boxes(pg, '.stp > li > div')
            self.assertEqual(len(st), 2)
            self.assertLess(abs(st[0]['h'] - st[1]['h']), 2, f'two steps unequal: {st}')
            self.assertLess(abs(st[0]['t'] - st[1]['t']), 2, f'two steps not aligned: {st}')
            self.assertTrue(all(c['h'] < 280 for c in st), f'two steps still tall: {st}')

            show(pg, slide_index(pg, 'quiz2'), full=False)
            reveal(pg)
            q2 = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k,
                        w: b.width / k, h: b.height / k}; };
              return {cards: [...s.querySelectorAll('.opts li')].map(r),
                ans: r(s.querySelector('.ans')), cd: r(s.querySelector('.cd')),
                num: r(s.querySelector('.cd b')), unit: r(s.querySelector('.cd .u')),
                unitSize: parseFloat(getComputedStyle(s.querySelector('.cd .u')).fontSize)};
            }""")
            self.assertEqual(len(q2['cards']), 2)
            self.assertGreater(q2['cards'][0]['w'], 1500, f'two options do not fill width: {q2}')
            self.assertGreater(q2['cards'][1]['t'], q2['cards'][0]['b'] - 1,
                               f'two options are not two rows: {q2}')
            self.assertGreater(q2['ans']['t'], max(c['b'] for c in q2['cards']),
                               f'quiz explanation on cards: {q2}')
            self.assertGreaterEqual(q2['unitSize'], 26, f'clock unit small: {q2}')
            self.assertGreaterEqual(q2['unit']['t'], q2['num']['b'] - 1,
                                    f'clock unit crammed into number: {q2}')

            show(pg, slide_index(pg, 'quiz3'), full=False)
            reveal(pg)
            q3 = self._boxes(pg, '.opts li')
            self.assertEqual(len(q3), 3)
            self.assertGreater(q3[2]['w'], q3[0]['w'] * 1.7, f'third option leaves a hole: {q3}')
            self.assertGreater(q3[2]['t'], q3[0]['b'] - 1)

            show(pg, slide_index(pg, 'vote4'), full=False)
            reveal(pg)
            v = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k,
                        w: b.width / k, h: b.height / k}; };
              const cards = [...s.querySelectorAll('.vo')].map(vo => ({
                box: r(vo), h3: r(vo.querySelector('h3')),
                vwin: r(vo.querySelector('.vwin')),
                vwinText: vo.querySelector('.vwin').textContent.trim(),
                vwinSize: parseFloat(getComputedStyle(vo.querySelector('.vwin')).fontSize),
                win: vo.classList.contains('win')}));
              const ver = s.querySelector('.verdict');
              return {cards, verdict: r(ver),
                vnote: r(ver.querySelector('.vnote')),
                vnoteSize: parseFloat(getComputedStyle(ver.querySelector('.vnote')).fontSize),
                vnoteText: ver.querySelector('.vnote').textContent};
            }""")
            self.assertEqual(len(v['cards']), 4)
            self.assertGreater(v['verdict']['t'], max(c['box']['b'] for c in v['cards']) + 4,
                               f'vote verdict lies on the cards: {v}')
            self.assertGreaterEqual(v['vnoteSize'], 26, f'Example votes too small: {v}')
            self.assertIn('Example votes', v['vnoteText'])
            self.assertGreaterEqual(v['vnote']['t'], max(c['box']['b'] for c in v['cards']) + 4,
                                    f'Example votes lies on the cards: {v}')
            wins = [c for c in v['cards'] if c['win']]
            self.assertEqual(len(wins), 1)
            self.assertGreaterEqual(wins[0]['vwinSize'], 26, f'Most votes too small: {v}')
            self.assertEqual(wins[0]['vwinText'], 'Most votes')
            for c in v['cards']:
                self.assertGreaterEqual(c['h3']['t'], c['box']['t'] - 1)
                self.assertLessEqual(c['h3']['b'], c['box']['b'] + 1)

            for sid, marked in (('cmp-a', 0), ('cmp-b', 1), ('cmp-none', None)):
                show(pg, slide_index(pg, sid))
                sides = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .side')]
                  .map(e => ({hi: e.classList.contains('hi'),
                    bg: getComputedStyle(e).backgroundColor}))""")
                self.assertEqual([i for i, x in enumerate(sides) if x['hi']],
                                 [] if marked is None else [marked], f'{sid}: hi class {sides}')
                for i, side in enumerate(sides):
                    want = (244, 91, 67) if i == marked else (255, 255, 255)
                    self.assertEqual(parse_rgb(side['bg']), want, f'{sid}: side {i} colour')

    def test_arabic_edges_and_timeline_number_clear(self):
        with Page() as pg:
            open_deck(pg, self.html['edge-ar'])
            show(pg, slide_index(pg, 'qar'), full=False)
            reveal(pg)
            q = pg.evaluate("""() => {
              const s = document.querySelector('.slide.on');
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k,
                        w: b.width / k, h: b.height / k}; };
              return {kick: r(s.querySelector('.kick')), h2: r(s.querySelector('.h h2')),
                cards: [...s.querySelectorAll('.opts li')].map(r),
                ans: r(s.querySelector('.ans')),
                unit: r(s.querySelector('.cd .u')), num: r(s.querySelector('.cd b')),
                unitSize: parseFloat(getComputedStyle(s.querySelector('.cd .u')).fontSize),
                ls: [...s.querySelectorAll('.kick, .h h2, .opts .t')]
                  .map(e => getComputedStyle(e).letterSpacing)};
            }""")
            self.assertGreaterEqual(q['h2']['t'] - q['kick']['b'], 12,
                                    f'Arabic diacritics kicker touches question: {q}')
            self.assertGreater(q['ans']['t'], max(c['b'] for c in q['cards']),
                               f'Arabic quiz explanation on cards: {q}')
            self.assertGreaterEqual(q['unitSize'], 26)
            self.assertTrue(set(q['ls']) <= {'0px', 'normal'},
                            f'Arabic tracking left: {q["ls"]}')

            show(pg, slide_index(pg, 'cust'))
            c = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const cols = [...document.querySelectorAll('.slide.on .cus div[style*="border-top"]')];
              return cols.map(col => {
                const cr = col.getBoundingClientRect();
                return [...col.querySelectorAll('span')].map(sp => {
                  const sr = sp.getBoundingClientRect();
                  return {inside: sr.bottom / k <= cr.bottom / k + 1 &&
                    sr.left / k >= cr.left / k - 1 && sr.right / k <= cr.right / k + 1,
                    lh: parseFloat(getComputedStyle(sp).lineHeight) /
                        parseFloat(getComputedStyle(sp).fontSize),
                    ls: getComputedStyle(sp).letterSpacing};
                });
              });
            }""")
            self.assertEqual(len(c), 2)
            for col in c:
                self.assertTrue(col and all(x['inside'] for x in col),
                                f'Arabic custom text leaves its box: {c}')
                self.assertTrue(all(x['lh'] >= 1.4 for x in col),
                                f'Arabic custom leading too tight: {c}')
                self.assertTrue(all(x['ls'] in ('0px', 'normal') for x in col),
                                f'Arabic custom tracking left: {c}')

            # last slide has p = 1: the piece must stand clear of the counter
            last = pg.evaluate('KIT.MAIN - 1')
            show(pg, last)
            boxes = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = sel => { const e = document.querySelector(sel);
                const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              return {mark: r('#tl .mark'), cnt: r('#tl .cnt'),
                dir: getComputedStyle(document.querySelector('#tl .cnt')).direction};
            }""")
            self.assertEqual(boxes['dir'], 'ltr')
            self.assertGreaterEqual(boxes['mark']['l'], boxes['cnt']['r'] + 8,
                                    f'RTL timeline piece covers counter: {boxes}')

            open_deck(pg, self.html['edge'])
            show(pg, pg.evaluate('KIT.MAIN - 1'))
            boxes = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = sel => { const e = document.querySelector(sel);
                const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              return {mark: r('#tl .mark'), cnt: r('#tl .cnt')};
            }""")
            self.assertLessEqual(boxes['mark']['r'], boxes['cnt']['l'] - 8,
                                 f'LTR timeline piece covers counter: {boxes}')


    def test_full_decks_number_margins_vote_buttons_and_chart_gap(self):
        with Page() as pg:
            for deck in ('full', 'full-ar'):
                open_deck(pg, self.html[deck])
                for sid in ('c-number-huge', 'c-number-tiny'):
                    show(pg, slide_index(pg, sid), full=True)
                    info = pg.evaluate("""() => {
                      const k = document.getElementById('stage')
                        .getBoundingClientRect().width / 1920;
                      const s = document.querySelector('.slide.on');
                      const r = e => { const b = e.getBoundingClientRect();
                        return {l: b.left / k, t: b.top / k, r: b.right / k,
                                b: b.bottom / k}; };
                      return {big: r(s.querySelector('.one .big')),
                        num: r(s.querySelector('.one .big b')),
                        unit: r(s.querySelector('.one .big span'))};
                    }""")
                    big = info['big']
                    mid = (big['l'] + big['r']) / 2
                    for part in ('num', 'unit'):
                        box = info[part]
                        self.assertGreaterEqual(box['l'] - big['l'], 70,
                                                f'{deck}/{sid}: {part} hits the ticket edge: {info}')
                        self.assertGreaterEqual(big['r'] - box['r'], 70,
                                                f'{deck}/{sid}: {part} hits the ticket edge: {info}')
                        self.assertLessEqual(abs((box['l'] + box['r']) / 2 - mid), 12,
                                             f'{deck}/{sid}: {part} is not centred: {info}')
                        self.assertGreaterEqual(box['t'], big['t'] - 1)
                        self.assertLessEqual(box['b'], big['b'] + 1)

                show(pg, slide_index(pg, 'c-vote'), full=False)
                pg.evaluate('KIT.finish()')
                pg.wait_for_timeout(250)
                v = pg.evaluate("""() => {
                  const k = document.getElementById('stage')
                    .getBoundingClientRect().width / 1920;
                  const s = document.querySelector('.slide.on');
                  const r = e => { const b = e.getBoundingClientRect();
                    return {l: b.left / k, t: b.top / k, r: b.right / k,
                            b: b.bottom / k, w: b.width / k, h: b.height / k}; };
                  return [...s.querySelectorAll('.vo')].map(vo => {
                    const card = r(vo);
                    const label = vo.querySelector('.tal > span');
                    const lr = r(label), ls = getComputedStyle(label);
                    return {card, label: lr, labelFont: parseFloat(ls.fontSize),
                      labelWraps: lr.h > parseFloat(ls.fontSize) * 1.6 ||
                        label.scrollWidth > label.clientWidth + 1,
                      buttons: [...vo.querySelectorAll('.tal button')].map(r)};
                  });
                }""")
                self.assertEqual(len(v), 4, f'{deck}: four vote cards')
                self.assertEqual(pg.evaluate(
                    "[...document.querySelectorAll('.slide.on .bar b')]"
                    ".filter(b => getComputedStyle(b).visibility !== 'hidden').length"), 0,
                    f'{deck}: empty percentage pill shows before the result')
                for card in v:
                    self.assertEqual(len(card['buttons']), 2, f'{deck}: plus and minus')
                    self.assertFalse(card['labelWraps'], f'{deck}: vote label broke: {card}')
                    for btn in card['buttons']:
                        self.assertGreaterEqual(btn['w'], 64, f'{deck}: vote button small: {btn}')
                        self.assertGreaterEqual(btn['h'], 64, f'{deck}: vote button small: {btn}')
                        self.assertLessEqual(abs(btn['w'] - btn['h']), 1.5,
                                             f'{deck}: vote button is not round: {btn}')
                        self.assertGreaterEqual(btn['l'], card['card']['l'] - 1)
                        self.assertLessEqual(btn['r'], card['card']['r'] + 1)
                        self.assertLessEqual(btn['b'], card['card']['b'] + 1)
                    self.assertLessEqual(card['label']['b'],
                                         min(b['t'] for b in card['buttons']) + 1,
                                         f'{deck}: vote label sits on the buttons: {card}')

                for sid in ('c-bars', 'c-lines', 'c-explore'):
                    show(pg, slide_index(pg, sid), full=True)
                    gap = pg.evaluate("""() => {
                      const k = document.getElementById('stage')
                        .getBoundingClientRect().width / 1920;
                      const s = document.querySelector('.slide.on');
                      const fig = s.querySelector('.fig').getBoundingClientRect();
                      const say = s.querySelector('.fig~.say').getBoundingClientRect();
                      const rtl = getComputedStyle(s).direction === 'rtl';
                      return rtl ? (fig.left - say.right) / k
                        : (say.left - fig.right) / k;
                    }""")
                    self.assertGreaterEqual(gap, 47.5,
                                            f'{deck}/{sid}: chart sentence only {gap:.1f}px away')

    def test_full_decks_keep_text_off_art_cards_and_furniture(self):
        with Page() as pg:
            open_deck(pg, self.html['full'])
            for sid in ('c-cover', 'c-thanks'):
                show(pg, slide_index(pg, sid))
                e = self._boxes(pg, '.sub')[0], self._boxes(pg, '.names')[0], \
                    self._boxes(pg, '.art')[0]
                sub, names, art = e
                self.assertLessEqual(sub['b'], art['t'], f'{sid}: subtitle card touches art: {e}')
                self.assertLessEqual(names['b'], art['t'], f'{sid}: names touch art: {e}')
            show(pg, slide_index(pg, 'c-statement'))
            sub = self._boxes(pg, '.sub')[0]
            mark = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const b = document.querySelector('#tl .mark').getBoundingClientRect();
              return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k};
            }""")
            self.assertLessEqual(sub['b'], mark['t'] - 4,
                                 f'statement subtitle touches timeline: {sub} {mark}')

            show(pg, slide_index(pg, 'c-vote'), full=False)
            reveal(pg)
            v = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              const s = document.querySelector('.slide.on');
              return {cards: [...s.querySelectorAll('.vo')].map(vo =>
                  ({box: r(vo), h3: r(vo.querySelector('h3')), label: r(vo.querySelector('.vwin'))})),
                verdict: r(s.querySelector('.verdict')),
                vnote: r(s.querySelector('.vnote')),
                star: getComputedStyle(s.querySelector('.vo.win .bar b'), '::after').content,
                vwinSize: parseFloat(getComputedStyle(s.querySelector('.vwin')).fontSize),
                vnoteSize: parseFloat(getComputedStyle(s.querySelector('.vnote')).fontSize)};
            }""")
            top = max(c['box']['b'] for c in v['cards'])
            self.assertGreaterEqual(v['verdict']['t'], top + 2, f'full vote verdict on cards: {v}')
            self.assertGreaterEqual(v['vnote']['t'], top + 2, f'full Example votes on cards: {v}')
            self.assertIn(v['star'], ('none', 'normal'), f'old star is back: {v}')
            self.assertGreaterEqual(v['vwinSize'], 26)
            self.assertGreaterEqual(v['vnoteSize'], 26)
            for c in v['cards']:
                self.assertLessEqual(c['h3']['b'], c['box']['b'] + 1)
                self.assertLessEqual(c['label']['b'], c['box']['b'] + 1)

            show(pg, slide_index(pg, 'c-quiz'), full=False)
            reveal(pg)
            z = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              const s = document.querySelector('.slide.on');
              return {opts: [...s.querySelectorAll('.opts li')].map(li =>
                  ({box: r(li), t: r(li.querySelector('.t')), mark: r(li.querySelector('.mark'))})),
                ans: r(s.querySelector('.ans')), kick: r(s.querySelector('.kick')),
                h2: r(s.querySelector('.h h2')),
                num: r(s.querySelector('.cd b')), unit: r(s.querySelector('.cd .u')),
                unitSize: parseFloat(getComputedStyle(s.querySelector('.cd .u')).fontSize)};
            }""")
            low = max(o['box']['b'] for o in z['opts'])
            self.assertGreaterEqual(z['ans']['t'], low + 2, f'quiz explanation on cards: {z}')
            self.assertGreaterEqual(z['h2']['t'], z['kick']['b'] - 1,
                                    f'kicker touches question: {z}')
            self.assertGreaterEqual(z['unitSize'], 26)
            self.assertGreaterEqual(z['unit']['t'], z['num']['b'] - 1)
            for o in z['opts']:
                self.assertGreaterEqual(o['t']['t'], o['box']['t'] - 1)
                self.assertLessEqual(o['t']['b'], o['box']['b'] + 1)
                self.assertLessEqual(o['mark']['r'], o['box']['r'] + 16)

            show(pg, slide_index(pg, 'c-points'))
            pts = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = e => { const b = e.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              return [...document.querySelectorAll('.slide.on .pts li')].map(li =>
                ({box: r(li), h3: r(li.querySelector('h3')), p: r(li.querySelector('p')),
                  sh: li.scrollHeight, ch: li.clientHeight}));
            }""")
            for card in pts:
                self.assertGreaterEqual(card['h3']['t'] - card['box']['t'], 18,
                                        f'point heading on the card edge: {card}')
                self.assertLessEqual(card['p']['b'], card['box']['b'] - 8,
                                     f'point text fills the card edge: {card}')
                self.assertLessEqual(card['sh'], card['ch'] + 2)

            show(pg, slide_index(pg, 'c-steps'))
            st = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .stp li')]
              .map(li => ({h3: parseFloat(getComputedStyle(li.querySelector('h3')).fontSize),
                p: parseFloat(getComputedStyle(li.querySelector('p')).fontSize),
                sh: li.scrollHeight, ch: li.clientHeight}))""")
            self.assertTrue(all(x['h3'] >= 34 for x in st), f'six step headings small: {st}')
            self.assertTrue(all(x['p'] >= 27 for x in st), f'six step body small: {st}')
            self.assertTrue(all(x['sh'] <= x['ch'] + 2 for x in st), f'six step cards overflow: {st}')

            show(pg, slide_index(pg, 'c-compare'))
            foot = self._boxes(pg, '.brand-foot')[0]
            src = self._boxes(pg, '.src')[0]
            overlap = (min(foot['r'], src['r']) - max(foot['l'], src['l']) > 1 and
                       min(foot['b'], src['b']) - max(foot['t'], src['t']) > 1)
            self.assertFalse(overlap, f'footer and source overlap: {foot} {src}')
            self.assertGreater(foot['l'], 900, f'footer is in the source corner: {foot}')
            self.assertLess(src['l'], 200)

            open_deck(pg, self.html['full-ar'])
            for sid, sels in (('c-cover', ('.sub', '.names', '.art')),
                              ('c-thanks', ('.sub', '.names', '.art'))):
                show(pg, slide_index(pg, sid))
                sub, names, art = [self._boxes(pg, x)[0] for x in sels]
                self.assertLessEqual(sub['b'], art['t'], f'{sid} RTL subtitle touches art')
                self.assertLessEqual(names['b'], art['t'], f'{sid} RTL names touch art')

            show(pg, slide_index(pg, 'c-compare'))
            cmp = pg.evaluate("""() => [...document.querySelectorAll('.slide.on .side')].map(e => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = x => { const b = x.getBoundingClientRect();
                return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
              return {box: r(e), scrollH: e.scrollHeight, clientH: e.clientHeight,
                h3: r(e.querySelector('h3')), val: r(e.querySelector('.val')),
                t: r(e.querySelector('.t'))};
            })""")
            for side in cmp:
                self.assertLessEqual(side['scrollH'], side['clientH'] + 2,
                                     f'Arabic compare overflows: {side}')
                for key in ('h3', 'val', 't'):
                    self.assertLessEqual(side[key]['b'], side['box']['b'] + 1,
                                         f'Arabic compare {key} outside card: {side}')
            show(pg, slide_index(pg, 'c-explore'))
            ex = pg.evaluate("""() => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const r = sel => { const b = document.querySelector('.slide.on ' + sel)
                .getBoundingClientRect(); return {l: b.left / k, t: b.top / k,
                  r: b.right / k, b: b.bottom / k}; };
              return {knob: r('.knb'), value: r('.sl .sv'),
                sayLs: getComputedStyle(document.querySelector('.slide.on .read')).letterSpacing,
                lvLs: getComputedStyle(document.querySelector('.slide.on .lv')).letterSpacing};
            }""")
            overlap = (min(ex['knob']['r'], ex['value']['r']) -
                       max(ex['knob']['l'], ex['value']['l']) > 1 and
                       min(ex['knob']['b'], ex['value']['b']) -
                       max(ex['knob']['t'], ex['value']['t']) > 1)
            self.assertFalse(overlap, f'slider knob covers readout: {ex}')
            self.assertIn(ex['sayLs'], ('0px', 'normal'))
            self.assertIn(ex['lvLs'], ('0px', 'normal'))
            show(pg, slide_index(pg, 'c-quote'))
            self.assertIn(pg.evaluate("getComputedStyle(document.querySelector("
                              "'.slide.on .qtext')).letterSpacing"), ('0px', 'normal'))
            show(pg, slide_index(pg, 'c-custom'))
            custom = pg.evaluate("""() => [...document.querySelectorAll(
                '.slide.on .cus div[style*="border-top"] span')].map(sp => {
              const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
              const col = sp.parentElement.getBoundingClientRect();
              const r = sp.getBoundingClientRect();
              return {inside: r.bottom / k <= col.bottom / k + 1 &&
                r.left / k >= col.left / k - 1 && r.right / k <= col.right / k + 1};
            })""")
            self.assertTrue(custom and all(x['inside'] for x in custom),
                            f'Arabic custom text leaves its box: {custom}')


if __name__ == '__main__':
    unittest.main()
