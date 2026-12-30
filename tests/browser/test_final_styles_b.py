"""Final round checks for the workshop and editorial styles.

Covers the statement source under the game timeline, drawings-free votes,
Arabic cover and section air, editorial Arabic cover and closing slides with a
logo, editorial picture sentences with a source line, two-drawing vote results
and title leading and line ends.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" '
        'viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#0A6E5C"/>'
        '<path d="M18 44V20h8l12 16V20h8v24h-8L26 28v16z" fill="#fff"/></svg>')
POT = ("KIT_ART.potA=(w,h)=>`<svg width='${w}' height='${h}' viewBox='0 0 200 120'>"
       "<rect x='30' y='30' width='140' height='70' rx='8' fill='var(--gr)'/></svg>`;"
       "KIT_ART.potB=(w,h)=>`<svg width='${w}' height='${h}' viewBox='0 0 200 120'>"
       "<rect x='55' y='20' width='90' height='80' rx='8' fill='var(--gr)'/></svg>`;"
       "KIT_ART.shelf=(w,h)=>`<svg width='${w}' height='${h}' viewBox='0 0 400 200'>"
       "<rect x='60' y='40' width='280' height='120' fill='var(--plate)' "
       "stroke='var(--ink)' stroke-width='6'/></svg>`;")


def write_deck(folder, deck, files):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')


def build(folder, out, style):
    r = subprocess.run([sys.executable, str(KIT / 'scripts/build.py'), str(folder),
                        '--style', style, '-o', str(out)],
                       capture_output=True, text=True, timeout=180)
    if r.returncode:
        raise AssertionError(f'build failed: {r.stderr[-500:]}')


def rehearse(html):
    report = html.with_suffix('.json')
    subprocess.run([sys.executable, str(KIT / 'scripts/rehearse.py'), str(html),
                    '--json', str(report)], capture_output=True, text=True, timeout=240)
    if not report.exists():
        return None
    return json.loads(report.read_text(encoding='utf-8'))


def ws_en_deck():
    return {
        'title': 'Workshop check', 'style': 'workshop',
        'sections': [{'title': 'The route', 'speaker': 'Alex Morgan', 'slides': [
            {'id': 'statement', 'type': 'statement',
             'text': 'The gate did not lower the river.',
             'sub': 'A survey at six stations below the sluice.',
             'source': 'Sample survey: invented for this test', 'notes': 'Say it and pause.'},
            {'id': 'vote', 'type': 'vote', 'title': 'Where would you put the herbs?',
             'options': ['North wall', 'East railing', 'South corner'],
             'example': [4, 10, 9],
             'verdict': 'Morning sun at the east railing suits most herbs.', 'notes': 'Count hands.'},
            {'id': 'steps', 'type': 'steps', 'title': 'From seed to plate',
             'items': [{'head': 'Sow early'}, {'head': 'Thin the seedlings'},
                       {'head': 'Pinch the tips'}, {'head': 'Water well'}], 'notes': 'Steps.'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you',
             'text': 'Take a seed bag home.', 'source': 'Sample notes, 2026', 'notes': 'Thanks.'},
        ]}],
    }


def ws_ar_deck():
    return {
        'title': 'ورشة تجريبية', 'subtitle': 'نفس الموظفين ونفس العملاء في غرفة واحدة.',
        'event': 'لقاء سكان الحيّ', 'names': ['ليلى حسن', 'عمر خالد'],
        'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG', 'style': 'workshop',
        'sections': [
            {'title': 'السؤال', 'speaker': 'ليلى حسن', 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'خمس دقائق', 'notes': 'ترحيب.'},
                {'id': 'vote', 'type': 'vote', 'title': 'أين نبدأ في الفصل الثاني؟',
                 'options': [{'head': 'توسيع للصف الثاني'}, {'head': 'شراء كتب'},
                             {'head': 'تدريب معلمات'}],
                 'example': [14, 6, 4],
                 'verdict': 'أغلب الآراء تبدأ بتوسيع البرنامج للصف الثاني.', 'notes': 'عدّوا الأيدي.'},
            ]},
            {'title': 'الخطوات', 'speaker': 'عمر خالد', 'slides': [
                {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً لحسن استماعكم',
                 'text': 'هل لديكم أسئلة؟', 'source': 'ملاحظات النادي ٢٠٢٦، بيانات تجريبية',
                 'notes': 'أسئلة.'},
            ]},
        ],
    }


def ed_en_deck():
    return {
        'title': 'A calmer weekly review', 'subtitle': 'Five slide shapes for a room that has '
        'to decide something', 'event': 'Team day 2026', 'names': ['Maya Haddad', 'Tom Becker'],
        'lang': 'en', 'style': 'editorial',
        'sections': [
            {'title': 'Before', 'speaker': 'Maya Haddad', 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'Ten minutes', 'notes': 'Welcome.'},
                {'id': 'pic', 'type': 'picture', 'title': 'The bench in the corner',
                 'art': 'shelf', 'say': 'Every tool passes the bench before it goes back.',
                 'source': 'Sample records, 2026', 'notes': 'The bench checks every tool.'},
                {'id': 'vote', 'type': 'vote', 'title': 'Which pot would you choose?',
                 'options': [{'head': 'Wide bowl', 'art': 'potA'},
                             {'head': 'Deep pot', 'art': 'potB'}],
                 'example': [15, 5], 'verdict': 'Mint sends runners sideways.',
                 'notes': 'Count hands.'},
            ]},
            {'title': 'Finding the route through a crowded town',
             'speaker': 'Bartholomew Okonkwo-Hughes', 'slides': [
                 {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you',
                  'text': 'Questions?', 'source': 'Sample notes, 2026', 'notes': 'Thanks.'},
             ]},
        ],
    }


def ed_ar_deck():
    return {
        'title': 'استعر، أصلح، أعد',
        'subtitle': 'كيف صارت ورشة صغيرة في شارعنا أكثر غرفة ازدحامًا في نورثفيلد',
        'event': 'منتدى نورثفيلد السنوي', 'names': ['مايا شين', 'توماس ريس'],
        'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG', 'style': 'editorial', 'brand': 'brand.json',
        'sections': [
            {'title': 'المكتبة', 'speaker': 'مايا شين', 'slides': [
                {'id': 'cover', 'type': 'cover', 'right': '١٥ دقيقة', 'notes': 'ترحيب.'},
                {'id': 'thanks', 'type': 'thanks', 'title': 'شكرًا لكم',
                 'text': 'أسئلة؟ تجدوننا خلف المكتبة في شارع الطاحونة.',
                 'source': 'سجلات مكتبة الأدوات، بيانات تجريبية ٢٠٢٦', 'notes': 'شكر.'},
                {'id': 'vote', 'type': 'vote', 'title': 'أي أصيص تختار للنعناع؟',
                 'options': [{'head': 'طبق واسع', 'art': 'potA'},
                             {'head': 'أصيص عميق', 'art': 'potB'}],
                 'example': [15, 5], 'verdict': 'النعناع يمدّ سيقانه جانبيًا.',
                 'notes': 'عُدّوا الأيدي.'},
                {'id': 'pic', 'type': 'picture', 'title': 'الطاولة قلب الغرفة',
                 'art': 'shelf', 'say': 'كل أداة تمر على الطاولة قبل أن تعود إلى الرف.',
                 'source': 'سجلات مكتبة الأدوات، بيانات تجريبية ٢٠٢٦', 'notes': 'الرف.'},
            ]},
            {'title': 'لماذا نجحت المكتبة', 'speaker': 'عمر خالد', 'slides': [
                {'id': 'close', 'type': 'statement', 'text': 'لا تضف مكتبًا. احذف طابورين.',
                 'sub': 'نفس الموظفين.', 'notes': 'خلاصة.'},
            ]},
        ],
    }


def files_for(deck):
    files = {'custom.js': POT, 'images/logo.svg': LOGO}
    if deck.get('brand'):
        files['brand.json'] = json.dumps({
            'accent': '#0A6E5C', 'logo': 'images/logo.svg', 'logo_alt': 'شعار المكتبة',
            'logo_everywhere': True, 'footer': 'مكتبة الأدوات في نورثفيلد · منتدى الحيّ',
        }, ensure_ascii=False)
    return files



POINT_HEADS = ['Every stop had a name people still used', 'Two narrow corners could not take a tram',
               'The funding arrived in three separate grants', 'Shops on the high street feared the work',
               'The seafront road is protected for birds', 'The depot had to move twice before it fit']
POINT_TEXTS = ['The old stop names stayed on the maps long after the signs changed.',
               'The survey team found two corners where a modern tram cannot turn safely.',
               'Each grant had its own rules and its own date, so the work moved in steps.',
               'Traders remembered the last closure and asked for a clear plan first.',
               'A winter roost on the seawall means the road closes for part of the year.',
               'The first yard flooded, and the second was too small for the new depot.']
AR_HEADS = ['كل موقف قديم ما زال له اسم يعرفه الناس', 'منعطفان ضيقان لا يستوعبان الترام',
            'التمويل وصل في ثلاث دفعات منفصلة', 'متاجر الشارع الرئيسي تخشى أشغال البناء',
            'طريق الواجهة محمي للطيور في الشتاء', 'المستودع انتقل مرتين قبل أن يستقر']
AR_TEXTS = ['بقيت أسماء المواقف القديمة على الخرائط بعد تغيير اللوحات.',
            'وجد فريق المسح منعطفين لا يمر منهما ترام حديث بأمان.',
            'لكل دفعة شروطها وتاريخها، فسار العمل على مراحل.',
            'يتذكر التجار الإغلاق السابق ويطلبون خطة واضحة أولا.',
            'مرقد الطيور الشتوي على الحاجز يغلق الطريق جزءا من السنة.',
            'أغرق أول مستودع، وكان الثاني أصغر من أن يتسع للمستودع الجديد.']


def points_slide(sid, n, icons=None, lang='en'):
    heads = AR_HEADS if lang == 'ar' else POINT_HEADS
    texts = AR_TEXTS if lang == 'ar' else POINT_TEXTS
    items = []
    for k in range(n):
        item = {'head': f'{heads[k % 6]} {k + 1}', 'text': texts[k % 6]}
        if icons and k in icons:
            item['icon'] = ['clock', 'users', 'coins', 'route', 'leaf'][k % 5]
        items.append(item)
    return {'id': sid, 'type': 'points', 'title': f'Reasons {sid}', 'items': items, 'notes': 'Points.'}


def points_deck(style, lang='en'):
    slides = [points_slide(f'p{n}', n, lang=lang) for n in (2, 3, 4, 5, 6)]
    slides += [points_slide('mix3', 3, {0, 2}, lang=lang),
               points_slide('mix5', 5, {1, 3}, lang=lang)]
    deck = {'title': 'Points', 'style': style, 'lang': lang,
            'sections': [{'title': 'One', 'slides': slides}]}
    if lang == 'ar':
        deck.update({'dir': 'rtl', 'locale': 'ar-EG'})
    return deck


class FinalStylesB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.html, cls.findings = {}, {}
        decks = {
            'ws_en': (ws_en_deck(), 'workshop'),
            'ws_ar': (ws_ar_deck(), 'workshop'),
            'ed_en': (ed_en_deck(), 'editorial'),
            'ed_ar': (ed_ar_deck(), 'editorial'),
        }
        for name, (deck, style) in decks.items():
            folder = root / name
            write_deck(folder, deck, files_for(deck))
            out = root / f'{name}.html'
            build(folder, out, style)
            cls.html[name] = out
            cls.findings[name] = rehearse(out)
        for name, src in {'types_ed': KIT / 'tests/decks/types',
                          'one_line_ed': KIT / 'examples/one-line-or-three'}.items():
            out = root / f'{name}.html'
            build(src, out, 'editorial')
            cls.html[name] = out
        for name, deck, style in (
                ('pts_ed_en', points_deck('editorial'), 'editorial'),
                ('pts_ed_ar', points_deck('editorial', 'ar'), 'editorial'),
                ('pts_ws', points_deck('workshop'), 'workshop')):
            folder = root / name
            files = files_for(deck)
            if name == 'pts_ws':
                files['brand.json'] = json.dumps({'footer': 'Sample footer for the points check'})
                deck['brand'] = 'brand.json'
            write_deck(folder, deck, files)
            out = root / f'{name}.html'
            build(folder, out, style)
            cls.html[name] = out
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def open_page(self, path):
        page = self.browser.new_page(viewport={'width': 1920, 'height': 1080})
        page.goto(Path(path).resolve().as_uri())
        page.wait_for_function('document.documentElement.dataset.ready')
        return page

    def show(self, page, sid, full=True):
        page.evaluate('([id, full]) => { const i = KIT.els.findIndex(e => e.id === id);'
                      ' KIT.show(i, {full}); }', [sid, full])

    def boxes(self, page, sels):
        js = '''(sels) => {
          const st = document.getElementById('stage').getBoundingClientRect();
          const k = st.width / 1920;
          const rect = e => { const r = e.getBoundingClientRect();
            return {l: (r.left - st.left) / k, t: (r.top - st.top) / k,
                    r: (r.right - st.left) / k, b: (r.bottom - st.top) / k,
                    w: r.width / k, h: r.height / k}; };
          const out = {};
          for (const sel of sels) {
            const list = sel.startsWith('#tl') ? [document.querySelector(sel)]
              : [...document.querySelectorAll('.slide.on ' + sel)];
            out[sel] = list.filter(Boolean).map(rect);
          }
          return out;
        }'''
        return page.evaluate(js, sels)

    def no_musts(self, name):
        found = self.findings[name]
        self.assertIsNotNone(found, f'{name}: no rehearsal report')
        bad = [f for f in found if f['level'] == 'must']
        self.assertEqual(bad, [], f'{name}: {bad}')

    def test_workshop_statement_source_keeps_clear_of_timeline_and_message(self):
        page = self.open_page(self.html['ws_en'])
        self.addCleanup(page.close)
        self.show(page, 'statement')
        page.wait_for_timeout(300)
        b = self.boxes(page, ['.sub', '.say', '.src', '#tl', '#tl .mark', '#tl ol'])
        src, sub = b['.src'][0], b['.sub'][0]
        timeline_top = min(b['#tl'][0]['t'], b['#tl .mark'][0]['t'], b['#tl ol'][0]['t'])
        self.assertGreaterEqual(timeline_top - src['b'], 10,
                                f'source sits under the timeline pawn/line: {b}')
        self.assertGreaterEqual(src['t'] - sub['b'], 12,
                                f'source sits under the message card: {b}')
        self.no_musts('ws_en')

    def test_workshop_vote_without_drawings_has_gaps_and_is_centred(self):
        page = self.open_page(self.html['ws_en'])
        self.addCleanup(page.close)
        self.show(page, 'vote', full=False)
        page.wait_for_timeout(200)
        before = page.evaluate('''() => [...document.querySelectorAll('.slide.on .vo')].map(vo => {
          const r = e => e.getBoundingClientRect();
          const h = vo.querySelector('h3'), tal = vo.querySelector('.tal');
          return {card: r(vo).height, name: r(h).bottom, count: r(tal).top,
                  btn: [...vo.querySelectorAll('.tal button')].map(e => [r(e).width, r(e).height])};
        })''')
        self.assertEqual(len(before), 3)
        for card in before:
            self.assertGreaterEqual(card['count'] - card['name'], 12,
                                    f'count sits on the name: {before}')
            self.assertGreaterEqual(card['card'], 280, f'vote card is too small: {before}')
            for w, h in card['btn']:
                self.assertGreaterEqual(min(w, h), 64, f'vote button small: {card}')
        self.show(page, 'vote')
        page.wait_for_timeout(300)
        after = page.evaluate('''() => {
          const s = document.querySelector('.slide.on');
          const k = document.getElementById('stage').getBoundingClientRect().width / 1920;
          const r = e => { const b = e.getBoundingClientRect();
            return {l: b.left / k, t: b.top / k, r: b.right / k, b: b.bottom / k}; };
          const cards = [...s.querySelectorAll('.vo')].map(vo => ({
            box: r(vo), name: r(vo.querySelector('h3')),
            win: vo.querySelector('.vwin').offsetParent ? r(vo.querySelector('.vwin')) : null,
            winText: vo.querySelector('.vwin').textContent.trim(),
            isWin: vo.classList.contains('win'),
            bar: r(vo.querySelector('.bar'))}));
          const v = s.querySelector('.verdict');
          return {cards, v: r(v), top: r(s.querySelector('.vts')).t};
        }''')
        winners = [c for c in after['cards'] if c['win']]
        self.assertEqual(len(winners), 1, f'expected one winning card: {after["cards"]}')
        for card in after['cards']:
            self.assertGreaterEqual(card['bar']['t'] - card['name']['b'], 12,
                                    f'name touches the bar: {card}')
        self.assertGreaterEqual(winners[0]['win']['t'] - winners[0]['name']['b'], 12,
                                f'Most votes touches the name: {winners[0]}')
        self.assertGreaterEqual(winners[0]['bar']['t'] - winners[0]['win']['b'], 12,
                                f'bar touches Most votes: {winners[0]}')
        free_top = 206
        free_bottom = 1080 - 156
        above = after['top'] - free_top
        below = free_bottom - after['v']['b']
        self.assertLessEqual(abs(above - below), 8,
                             f'text-only vote group not centred: {above} above {below} below')
        bottoms = [c['bar']['b'] for c in after['cards']]
        self.assertLessEqual(max(bottoms) - min(bottoms), 1,
                             f'bars of text-only options are not on one height: {bottoms}')
        self.show(page, 'steps')
        page.wait_for_timeout(150)
        cards = page.evaluate('''() => [...document.querySelectorAll('.slide.on .stp > li > div')]
          .map(d => d.getBoundingClientRect().height)''')
        self.assertTrue(cards and max(cards) < 190,
                        f'steps without text leave empty cards: {cards}')
        self.no_musts('ws_en')

    def test_workshop_arabic_cover_section_and_vote_gaps(self):
        page = self.open_page(self.html['ws_ar'])
        self.addCleanup(page.close)
        self.show(page, 'cover')
        page.wait_for_timeout(200)
        b = self.boxes(page, ['.top', 'h1'])
        self.assertGreaterEqual(b['h1'][0]['t'] - b['.top'][0]['b'], 36,
                                f'Arabic cover small line touches the title: {b}')
        sect = page.evaluate('KIT.els.findIndex(e => e.classList.contains("t-section"))')
        page.evaluate('(i) => KIT.show(i, {full: true})', sect)
        page.wait_for_timeout(200)
        b = self.boxes(page, ['.nx', 'h2'])
        self.assertGreaterEqual(b['h2'][0]['t'] - b['.nx'][0]['b'], 30,
                                f'Arabic section title touches Next: {b}')
        self.show(page, 'vote')
        page.wait_for_timeout(300)
        cards = page.evaluate('''() => {
          const r = e => e.getBoundingClientRect();
          return [...document.querySelectorAll('.slide.on .vo')].map(vo => {
            const h = vo.querySelector('h3'), bar = vo.querySelector('.bar'),
              win = vo.querySelector('.vwin');
            return {name: r(h).bottom, bar: r(bar).top,
                    winTop: win.offsetParent ? r(win).top : null,
                    winBottom: win.offsetParent ? r(win).bottom : null};
          });
        }''')
        winners = [c for c in cards if c['winTop'] is not None]
        self.assertEqual(len(winners), 1, f'expected one winning card: {cards}')
        for card in cards:
            self.assertGreaterEqual(card['bar'] - card['name'], 12,
                                    f'Arabic name touches the bar: {cards}')
            if card['winTop'] is not None:
                self.assertGreaterEqual(card['winTop'] - card['name'], 12,
                                        f'Most votes touches a two-line name: {cards}')
                self.assertGreaterEqual(card['bar'] - card['winBottom'], 12,
                                        f'bar touches Most votes: {cards}')
        self.show(page, 'thanks')
        page.wait_for_timeout(200)
        b = self.boxes(page, ['.top', 'h1'])
        self.assertGreaterEqual(b['h1'][0]['t'] - b['.top'][0]['b'], 36,
                                f'Arabic closing small line touches the title: {b}')
        self.no_musts('ws_ar')

    def test_editorial_cover_and_thanks_with_logo_clear_event_line(self):
        page = self.open_page(self.html['ed_ar'])
        self.addCleanup(page.close)
        for sid in ('cover', 'thanks'):
            self.show(page, sid)
            page.wait_for_timeout(200)
            b = self.boxes(page, ['.top', 'h1'])
            self.assertGreaterEqual(b['h1'][0]['t'] - b['.top'][0]['b'], 20,
                                    f'{sid}: event line and title boxes touch: {b}')
        self.show(page, 'pic')
        page.wait_for_timeout(250)
        b = self.boxes(page, ['.pic', '.say', '.src', '.brand-corner'])
        pic, say, src = b['.pic'][0], b['.say'][0], b['.src'][0]
        self.assertGreaterEqual(say['t'] - pic['b'], 20,
                                f'picture runs under the sentence: {b}')
        self.assertGreaterEqual(src['t'] - say['b'], 12,
                                f'source sits on the sentence: {b}')
        self.assertLessEqual(src['b'], b['.brand-corner'][0]['t'] - 8,
                             f'source touches the brand footer: {b}')
        self.no_musts('ed_ar')

    def test_thanks_source_sits_above_names_and_art(self):
        for name, sel_ok in (('ws_en', 'workshop'), ('ws_ar', 'workshop'),
                             ('ed_en', 'editorial'), ('ed_ar', 'editorial')):
            page = self.open_page(self.html[name])
            self.addCleanup(page.close)
            self.show(page, 'thanks')
            page.wait_for_timeout(250)
            b = self.boxes(page, ['.src', '.names', '.art', 'h1'])
            src, names = b['.src'][0], b['.names'][0]
            if names['w'] > 0:
                self.assertGreaterEqual(names['t'] - src['b'], 8,
                                        f'{name}: source sits on the names: {b}')
            if b['.art']:
                art = b['.art'][0]
                overlap_x = min(src['r'], art['r']) - max(src['l'], art['l'])
                overlap_y = min(src['b'], art['b']) - max(src['t'], art['t'])
                self.assertFalse(overlap_x > 2 and overlap_y > 2,
                                 f'{name}: source runs over the drawing: {b}')
            self.assertGreaterEqual(src['t'] - b['h1'][0]['b'], 4,
                                    f'{name}: source touches the title: {b}')
            self.no_musts(name)

    def test_editorial_two_drawing_vote_result_bars_are_full_width_and_together(self):
        for name, sid in (('ed_en', 'vote'), ('ed_ar', 'vote')):
            page = self.open_page(self.html[name])
            self.addCleanup(page.close)
            self.show(page, sid, full=False)
            page.wait_for_timeout(120)
            before = page.evaluate('''() => [...document.querySelectorAll('.slide.on .vo')]
              .map(vo => ({art: vo.querySelector('.va').getBoundingClientRect().height,
                           bar: getComputedStyle(vo.querySelector('.bar')).display}))''')
            self.assertTrue(all(x['art'] > 60 for x in before), before)
            self.assertTrue(all(x['bar'] == 'none' for x in before), before)
            self.show(page, sid)
            page.wait_for_timeout(350)
            out = page.evaluate('''() => {
              const r = e => e.getBoundingClientRect();
              return [...document.querySelectorAll('.slide.on .vo')].map(vo => ({
                voW: r(vo).width, barW: r(vo.querySelector('.bar')).width,
                barT: r(vo.querySelector('.bar')).top,
                nameB: r(vo.querySelector('h3')).bottom,
                win: (w => w.offsetParent ? [r(w).top, r(w).bottom] : null)(vo.querySelector('.vwin')),
                barBox: [r(vo.querySelector('.bar')).top, r(vo.querySelector('.bar')).bottom],
                art: getComputedStyle(vo.querySelector('.va')).display}));
            }''')
            self.assertGreaterEqual(len(out), 2)
            for row in out:
                self.assertAlmostEqual(row['barW'], row['voW'], delta=2,
                                       msg=f'{name}: result bar is not full width: {out}')
                self.assertGreaterEqual(row['barT'] - row['nameB'], 12,
                                        f'{name}: name touches its bar: {out}')
                self.assertEqual(row['art'], 'none')
                if row['win']:
                    self.assertGreaterEqual(row['win'][0], row['barBox'][0] - 1,
                                            f'{name}: badge above the bar line: {out}')
                    self.assertLessEqual(row['win'][1], row['barBox'][1] + 1,
                                         f'{name}: badge below the bar line: {out}')
            self.no_musts(name)

    def test_editorial_section_title_has_room_between_lines(self):
        page = self.open_page(self.html['ed_en'])
        self.addCleanup(page.close)
        sect = page.evaluate('KIT.els.findIndex(e => e.classList.contains("t-section"))')
        page.evaluate('(i) => KIT.show(i, {full: true})', sect)
        page.wait_for_timeout(200)
        info = page.evaluate('''() => {
          const h = document.querySelector('.slide.on h2');
          const c = getComputedStyle(h);
          return {ratio: parseFloat(c.lineHeight) / parseFloat(c.fontSize),
                  text: h.textContent.trim()};
        }''')
        self.assertIn('Finding the route', info['text'])
        self.assertGreaterEqual(info['ratio'], 1.04, f'section lines still tight: {info}')

    def test_editorial_cover_vote_pill_and_steps_padding(self):
        page = self.open_page(self.html['ed_en'])
        self.addCleanup(page.close)
        self.show(page, 'cover')
        page.wait_for_timeout(200)
        cover = page.evaluate('''() => {
          const h = document.querySelector('.slide.on h1');
          const c = getComputedStyle(h);
          const lines = [];
          const w = document.createTreeWalker(h, NodeFilter.SHOW_TEXT); let n;
          while ((n = w.nextNode())) {
            const re = /\\S+/g, raw = n.textContent; let m;
            while ((m = re.exec(raw))) {
              const r = document.createRange(); r.setStart(n, m.index);
              r.setEnd(n, m.index + m[0].length);
              const q = r.getClientRects()[0]; if (!q) continue;
              const line = lines.find(l => Math.abs(l.y - q.top) < 4);
              if (line) line.words++; else lines.push({y: q.top, words: 1});
            }
          }
          return {ratio: parseFloat(c.lineHeight) / parseFloat(c.fontSize),
                  last: lines[lines.length - 1].words};
        }''')
        self.assertGreaterEqual(cover['ratio'], 1.02, 'cover title lines too tight')
        self.assertGreater(cover['last'], 1, f'cover title ends on one word: {cover}')
        self.show(page, 'vote')
        page.wait_for_timeout(300)
        pill = page.evaluate('''() => {
          const b = document.querySelector('.slide.on .bar b');
          const c = getComputedStyle(b);
          const r = b.getBoundingClientRect();
          return {padTop: parseFloat(c.paddingTop), padBottom: parseFloat(c.paddingBottom),
                  top: parseFloat(c.top), within: r.bottom <= document.querySelector(
                    '.slide.on .bar').getBoundingClientRect().bottom + 1};
        }''')
        self.assertGreaterEqual(pill['padTop'], 4, f'vote percentage pill too tight: {pill}')
        self.assertGreaterEqual(pill['top'], 4, f'vote percentage pill at bar edge: {pill}')
        self.assertTrue(pill['within'], f'vote percentage pill leaves its bar: {pill}')

    def test_editorial_titles_leave_no_lonely_word(self):
        for name, sid, sel in (('types_ed', 'cover', 'h1'),
                               ('one_line_ed', 'steps', '.h h2')):
            page = self.open_page(self.html[name])
            self.addCleanup(page.close)
            self.show(page, sid)
            page.wait_for_timeout(250)
            info = page.evaluate('''(sel) => {
              const h = document.querySelector('.slide.on ' + sel);
              const lines = [];
              const w = document.createTreeWalker(h, NodeFilter.SHOW_TEXT); let n;
              while ((n = w.nextNode())) {
                const re = /\\S+/g, raw = n.textContent; let m;
                while ((m = re.exec(raw))) {
                  const r = document.createRange(); r.setStart(n, m.index);
                  r.setEnd(n, m.index + m[0].length);
                  const q = r.getClientRects()[0]; if (!q) continue;
                  const line = lines.find(l => Math.abs(l.y - q.top) < 4);
                  if (line) line.words++; else lines.push({y: q.top, words: 1});
                }
              }
              return {lines: lines.map(l => l.words), text: h.textContent.trim()};
            }''', sel)
            self.assertGreater(len(info['lines']), 1, (name, info))
            self.assertGreater(info['lines'][-1], 1,
                               f'{name}: title still ends on a lonely word: {info}')

    def test_editorial_arabic_six_steps_keep_ink_inside_panel(self):
        folder = Path(self.tmp.name) / 'ed_ar_steps'
        deck = ed_ar_deck()
        deck['sections'][1]['slides'][0] = {
            'id': 'steps', 'type': 'steps', 'title': 'ست خطوات',
            'items': [{'head': 'افتح قسمًا واحدًا في كل مرة',
                       'text': 'شغّل من الميناء إلى المتحف ثم مدد إلى المستشفى.'}
                      for _ in range(6)],
            'notes': 'خطوات.'}
        write_deck(folder, deck, files_for(deck))
        out = Path(self.tmp.name) / 'ed_ar_steps.html'
        build(folder, out, 'editorial')
        page = self.open_page(out)
        self.addCleanup(page.close)
        self.show(page, 'steps')
        page.wait_for_timeout(300)
        pad = page.evaluate('''() => {
          const li = document.querySelector('.slide.on .stp li');
          const c = getComputedStyle(li);
          return {top: parseFloat(c.paddingTop), bottom: parseFloat(c.paddingBottom)};
        }''')
        self.assertGreaterEqual(pad['top'], 14, f'six-step Arabic heading touches the rule: {pad}')
        found = rehearse(out)
        if found is not None:
            hits = [f for f in found if 'steps' == f['slide'] and 'touches the top edge' in f['problem']]
            self.assertEqual(hits, [], hits)


    def point_boxes(self, page, sid):
        self.show(page, sid)
        page.wait_for_timeout(120)
        return page.evaluate('''() => {
          const s = document.querySelector('.slide.on');
          const st = document.getElementById('stage').getBoundingClientRect();
          const k = st.width / 1920;
          const r = e => { const b = e.getBoundingClientRect();
            return {l: (b.left - st.left) / k, t: (b.top - st.top) / k,
                    r: (b.right - st.left) / k, b: (b.bottom - st.top) / k,
                    w: b.width / k}; };
          const items = [...s.querySelectorAll('.pts > li')].map(li => {
            const cell = li.querySelector(':scope > div');
            const h3 = li.querySelector('h3'), p = li.querySelector('p');
            return {li: r(li), cell: r(cell), h3: r(h3), p: r(p),
                    hasIcon: !!li.querySelector('.ic')};
          });
          const tl = document.getElementById('tl');
          const list = s.querySelector('.pts');
          return {items, list: r(list),
                  gap: getComputedStyle(list).rowGap,
                  tl: tl && getComputedStyle(tl).visibility !== 'hidden' ? r(tl) : null,
                  sw: [...s.querySelectorAll('.pts > li > div')]
                    .map(d => d.scrollWidth - d.clientWidth)};
        }''')

    def assert_points_fit(self, boxes, label):
        self.assertEqual(boxes['sw'], [0] * len(boxes['sw']), f'{label}: text overflows its card')
        for k, item in enumerate(boxes['items']):
            li, cell = item['li'], item['cell']
            self.assertGreaterEqual(cell['l'], li['l'] - 1, f'{label} item {k}: cell left of card')
            self.assertLessEqual(cell['r'], li['r'] + 1, f'{label} item {k}: cell right of card')
            self.assertGreaterEqual(cell['t'], li['t'] - 1, f'{label} item {k}: cell above card')
            self.assertLessEqual(cell['b'], li['b'] + 1, f'{label} item {k}: cell below card')
            self.assertGreaterEqual(cell['w'], 0.65 * li['w'],
                                    f'{label} item {k}: text squeezed into a narrow column: {item}')
            self.assertLessEqual(item['p']['r'], li['r'] + 1, f'{label} item {k}: text leaves card')
            self.assertGreaterEqual(item['p']['l'], li['l'] - 1, f'{label} item {k}: text leaves card')

    def test_points_without_icons_use_the_full_width_editorial(self):
        for name, dir_label in (('pts_ed_en', 'English'), ('pts_ed_ar', 'Arabic')):
            page = self.open_page(self.html[name])
            self.addCleanup(page.close)
            for sid in ('p2', 'p3', 'p4', 'p5', 'p6', 'mix3', 'mix5'):
                boxes = self.point_boxes(page, sid)
                self.assert_points_fit(boxes, f'{dir_label} {sid}')
                bare = [x for x in boxes['items'] if not x['hasIcon']]
                self.assertTrue(bare, f'{dir_label} {sid}: no icon-free item found')
                for item in bare:
                    self.assertGreaterEqual(item['cell']['w'], 0.88 * item['li']['w'],
                                            f'{dir_label} {sid}: icon-free text not full width: {item}')
                if sid.startswith('mix'):
                    with_icon = [x for x in boxes['items'] if x['hasIcon']]
                    self.assertTrue(with_icon, f'{sid}: mixed list has no icons')
                    self.assertGreater(min(x['cell']['l'] for x in with_icon),
                                       min(x['cell']['l'] for x in bare) - 1,
                                       f'{dir_label} {sid}: icon column not kept for icon items')
                for item in boxes['items']:
                    self.assertGreaterEqual(item['li']['l'], -1, f'{dir_label} {sid}: card off slide')
                    self.assertLessEqual(item['li']['r'], 1921, f'{dir_label} {sid}: card off slide')
                    self.assertLessEqual(item['li']['b'], 1081, f'{dir_label} {sid}: card off slide')

    def test_workshop_points_without_icons_and_row_gap(self):
        page = self.open_page(self.html['pts_ws'])
        self.addCleanup(page.close)
        for sid in ('p2', 'p3', 'p4', 'p5', 'p6', 'mix3', 'mix5'):
            boxes = self.point_boxes(page, sid)
            self.assert_points_fit(boxes, f'workshop {sid}')
            for item in boxes['items']:
                self.assertLessEqual(item['li']['b'], 1081, f'{sid}: card off slide')
            if sid in ('p5', 'p6', 'mix5'):
                self.assertGreaterEqual(float(boxes['gap'].replace('px', '')),
                                        36, f'{sid}: rows of cards too close: {boxes["gap"]}')
                rows = {}
                for item in boxes['items']:
                    key = round(item['li']['t'])
                    rows.setdefault(key, []).append(item['li'])
                keys = sorted(rows)
                self.assertEqual(len(keys), 2, f'{sid}: expected two rows: {keys}')
                first_bottom = max(x['b'] for x in rows[keys[0]])
                second_top = min(x['t'] for x in rows[keys[1]])
                self.assertGreaterEqual(second_top - first_bottom, 36,
                                        f'{sid}: card shadow meets next row: {second_top - first_bottom}')
                if boxes['tl'] is not None:
                    self.assertLessEqual(max(x['li']['b'] for x in boxes['items']),
                                         boxes['tl']['t'] - 20,
                                         f'{sid}: cards run into the timeline')


if __name__ == '__main__':
    unittest.main()
