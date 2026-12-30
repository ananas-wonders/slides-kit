"""Fix-round browser checks for the share lane: numbers, access, print and phones."""
import base64
import collections
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
STYLES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
SHARE = KIT / 'scripts' / 'share.py'
BUILD = KIT / 'scripts' / 'build.py'
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA'
    'hKmMIQAAAABJRU5ErkJggg==')

DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
NUM_RE = re.compile(
    r'[\u061c\u200e\u200f]*[+\-\u2212]?\s*[0-9٠-٩۰-۹]+'
    r'(?:\s*[.,\u066b\u066c]\s*[0-9٠-٩۰-۹]+)*[%٪]?')


AR_WORDS = {
    'readCopy': 'نسخة القراءة',
    'readContents': 'المحتويات',
    'readShowSlides': 'اعرض كشرائح',
    'readPage': 'صفحة القراءة',
    'readChartData': 'بيانات الرسم',
    'readNotes': 'ملاحظات المتحدث',
    'readBackup': 'شرائح احتياطية',
    'readHandout': 'مذكرة مع ملاحظات المتحدث',
    'readAnswer': 'الإجابة الصحيحة',
    'readVotes': 'أصوات مثال',
    'readQuote': 'اقتباس',
    'readPicture': 'صورة',
    'readSlide': 'شريحة {n}',
    'readSection': 'قسم',
    'readLabel': 'التسمية',
    'readValue': 'القيمة',
    'readSeries': 'السلسلة',
    'readTotal': 'المجموع',
    'readTarget': 'الهدف',
    'readMarker': 'العلامة',
    'readX': 'س',
    'readSlides': 'الشرائح',
}
EN_DEFAULTS = [
    'Reading copy', 'Contents', 'Show as slides', 'Reading page', 'Chart data',
    'Speaker notes', 'Backup slides', 'Handout with speaker notes',
    'Example votes', 'Label', 'Value', 'Series', 'Total',
    'Target:', 'Marker:', 'Slides', 'The chart values appear',
]


def tokens(text):
    out = []
    # the Arabic percent sign stands in its own element: text nodes come with a space between
    for match in NUM_RE.findall(re.sub(r'\s+٪', '٪', text or '')):
        norm = match.translate(DIGITS).replace('\u2212', '-')
        norm = re.sub(r'\s+', '', norm).replace('٪', '%').replace('\u061c', '')
        out.append(norm)
    return out


def full_deck(lang):
    local = {
        'en': {'title': 'Every slide type', 'sub': 'A full deck', 'event': 'Team day',
               'one': 'One', 'two': 'Part 2', 'wait': '27', 'wait1': '8',
               'saved': '19', 'cut': '70%', 'large': '1,234.5',
               'twenty': '20', 'unit': 'min', 'number_unit': 'minutes', 'dir': 'ltr',
               'locale': 'en-US'},
        'de': {'title': 'Alle Folientypen', 'sub': 'Ein voller Satz', 'event': 'Teamtag',
               'one': 'Eins', 'two': 'Teil 2', 'wait': '27', 'wait1': '8',
               'saved': '19', 'cut': '70%', 'large': '1.234,5',
               'twenty': '20', 'unit': 'Min.', 'number_unit': 'Minuten', 'dir': 'ltr',
               'locale': 'de-DE'},
        'ar': {'title': 'جميع أنواع الشرائح', 'sub': 'عرض كامل', 'event': 'يوم الفريق',
               'one': 'الأول', 'two': 'الجزء ٢', 'wait': '٢٧', 'wait1': '٨',
               'saved': '١٩', 'cut': '٧٠٪', 'large': '١٬٢٣٤٫٥',
               'twenty': '٢٠', 'unit': 'دقيقة', 'number_unit': 'دقيقة', 'dir': 'rtl',
               'locale': 'ar-EG'},
    }[lang]
    facts = {
        'wait': {'value': 27, 'show': local['wait']},
        'wait1': {'value': 8.17, 'show': local['wait1']},
        'saved': {'value': 18.83, 'show': local['saved']},
        'cut': {'value': 70, 'show': local['cut']},
        'large': {'value': 1234.5, 'show': local['large']},
        'neg': {'value': -8},
        'plain': {'value': 182000},
    }
    slides = [
        {'id': 'cover', 'type': 'cover'},
        {'id': 'statement', 'type': 'statement',
         'text': 'We cut the wait by {{cut}} for {{wait}} people.',
         'sub': 'The saving is {{saved}} minutes, about {{plain}} visits.',
         'notes': 'NOTE {{wait1}}'},
        {'id': 'points', 'type': 'points', 'title': 'Three points 3',
         'items': [{'icon': 'clock', 'head': 'Point 1', 'text': 'Text 1'},
                   {'icon': 'users', 'head': 'Point 2', 'text': 'Text 2'}]},
        {'id': 'number', 'type': 'number', 'title': 'The saving',
         'number': 182000, 'unit': local['number_unit'],
         'text': 'from {{wait}} to {{wait1}} minutes.'},
        {'id': 'compare', 'type': 'compare', 'title': 'Before and after',
         'a': {'head': 'Before', 'value': '{{wait}}', 'unit': local['unit'],
               'text': 'Three lines'},
         'b': {'head': 'After', 'value': '{{wait1}}', 'unit': local['unit'],
               'text': 'One line'},
         'verdict': 'Saved {{saved}}.'},
        {'id': 'table1', 'type': 'table', 'title': 'Table 9',
         'columns': ['Team', 'Before', 'After'],
         'rows': [['Delivery', '184.5', '162.25'], ['Support', '96', '88.5']]},
        {'id': 'quote1', 'type': 'quote', 'text': 'A calm process leaves 3 minutes.',
         'who': 'Maren Holt', 'role': 'Designer 2'},
        {'id': 'break1', 'type': 'break', 'title': 'Break 3', 'minutes': 5,
         'text': 'Stretch 4.'},
        {'id': 'code1', 'type': 'code', 'title': 'Code 6', 'language': 'python',
         'code': 'x = 1234\nprint(x)', 'lines': [1]},
        {'id': 'callouts1', 'type': 'callouts', 'title': 'Callouts 11',
         'image': 'images/dot.png', 'image_alt': 'A dot',
         'items': [{'x': 10, 'y': 20, 'text': 'Callout 13'}]},
        {'id': 'picture1', 'type': 'picture', 'title': 'Picture 8',
         'image': 'images/dot.png', 'image_alt': 'A dot', 'say': 'Picture 7'},
        {'id': 'custom1', 'type': 'custom', 'title': 'Custom',
         'html': '<p class="custom-text">Custom value 42</p>'},
        {'id': 'chart-bar', 'type': 'chart', 'title': 'Bar chart', 'caption': 'Minutes',
         'unit': local['unit'],
         'data': [{'label': 'North', 'value': '{{wait}}', 'hi': True},
                  {'label': 'South', 'value': '{{wait1}}'},
                  {'label': 'West', 'value': '{{saved}}'},
                  {'label': 'Drop', 'value': '{{neg}}'},
                  {'label': 'Large', 'value': '{{large}}'}],
         'say': 'Bars say 27.'},
        {'id': 'chart-stack', 'type': 'chart', 'title': 'Stacked split', 'stack': True,
         'unit': local['unit'], 'keys': ['Morning', 'Evening'],
         'data': [{'label': 'Mon', 'values': [12, 8.2],
                           'show': local['twenty']},
                  {'label': 'Tue', 'values': [15, 5]}]},
        {'id': 'chart-group', 'type': 'chart', 'title': 'Grouped split', 'group': True,
         'keys': ['A', 'B'],
         'data': [{'label': 'One', 'values': {'A': 3, 'B': 4}},
                  {'label': 'Two', 'values': {'A': 5, 'B': 6}}]},
        {'id': 'chart-line', 'type': 'chart', 'title': 'Delay by year',
         'unit': local['unit'],
         'target': {'value': '{{wait1}}', 'label': 'Target 8'},
         'marker': {'x': 2022, 'label': 'Release 2022'},
         'series': [{'name': 'This year',
                     'points': [[2020, 20], [2021, 24], [2023, '{{wait}}']]}]},
        {'id': 'explore1', 'type': 'explore', 'title': 'Explore 14',
         'x': {'label': 'Reports', 'min': 0, 'max': 10, 'start': 1, 'end': 5,
               'step': 1},
         'series': [{'name': 'First', 'points': [[0, 0], [10, 10]], 'hi': True},
                    {'name': 'Second', 'expr': '2*x'}],
         'say': 'At {x} first is {a} second is {b}.'},
        {'id': 'quiz1', 'type': 'quiz', 'question': 'Which day has 12 visitors?',
         'options': ['Monday 12', 'Tuesday 15'], 'answer': 1,
         'why': 'Because 15 is more than 12.', 'seconds': 10},
        {'id': 'vote1', 'type': 'vote', 'title': 'Pick 1',
         'options': ['A', 'B', 'C'], 'example': [1, 1, 1], 'verdict': 'Verdict 2023'},
        {'id': 'steps1', 'type': 'steps', 'title': 'Steps 4',
         'items': [{'when': '1', 'head': 'Start', 'text': 'Begin 5'},
                   {'when': '2', 'head': 'Go', 'text': 'Keep 6'}]},
        {'id': 'section1', 'type': 'section', 'title': 'Section 2024',
         'speaker': 'Speaker 2'},
        {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks 2024', 'text': 'Bye 5.'},
    ]
    deck = {
        'title': local['title'], 'subtitle': local['sub'], 'event': local['event'],
        'names': ['Alex Morgan'], 'style': 'bureau', 'lang': lang,
        'dir': local['dir'], 'locale': local['locale'], 'minutes': 10,
        'sections': [
            {'title': local['one'], 'speaker': 'Alex Morgan', 'slides': slides},
            {'title': local['two'], 'speaker': 'Sam Okafor', 'slides': [
                {'id': 'last', 'type': 'statement', 'text': 'Last 9.'},
            ]},
        ],
    }
    return deck, facts


def write_folder(folder, deck, facts):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
    (folder / 'images').mkdir(exist_ok=True)
    (folder / 'images' / 'dot.png').write_bytes(PNG)


def run_script(script, *args):
    res = subprocess.run([sys.executable, str(script), *map(str, args)],
                         capture_output=True, text=True, timeout=180)
    if res.returncode:
        raise AssertionError(f'{script.name} failed ({res.returncode}):\n'
                             f'{res.stdout[-800:]}\n{res.stderr[-1200:]}')
    return res.stdout


class ShareNumbersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        cls.browser = None
        cls.pw = None

    @classmethod
    def tearDownClass(cls):
        if cls.browser:
            cls.browser.close()
        if cls.pw:
            cls.pw.stop()

    def open_page(self, html, width=1440, height=900, js=True):
        if self.__class__.pw is None:
            from playwright.sync_api import sync_playwright
            self.__class__.pw = sync_playwright().start()
            self.__class__.browser = self.__class__.pw.chromium.launch()
        ctx = self.browser.new_context(viewport={'width': width, 'height': height},
                                       java_script_enabled=js)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(Path(html).resolve().as_uri())
        if js:
            ready = 'readerReady' if 'share' in Path(html).name else 'ready'
            page.wait_for_function(
                f'document.documentElement.dataset.{ready} === "1"', timeout=20000)
            page.wait_for_timeout(250)
        else:
            page.wait_for_timeout(350)
        return ctx, page, errors

    def finished_data(self, html):
        ctx, page, errors = self.open_page(html, 1920, 1080)
        data = page.evaluate('''async () => {
          const textOf = root => {
            if (!root) return '';
            const out = [];
            const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const node = walker.currentNode;
              const parent = node.parentElement;
              if (parent && parent.closest('.t-break .cont')) continue;
              const data = parent && parent.closest('.chart-data');
              if (data && data !== root && root.contains(data)) continue;
              const value = node.nodeValue;
              if (value && value.trim()) out.push(value.trim());
            }
            return out.join(' ');
          };
          const out = [];
          for (let i = 0; i < KIT.L.length; i++) {
            try { KIT.show(i, {full: true, history: 'none'}); } catch (e) {}
            await new Promise(r => setTimeout(r, 40));
            const slide = KIT.L[i], el = KIT.els[i];
            let table = '';
            const id = 'chart-data-' + String(slide.id || el.id || 'chart')
              .replace(/[^\\w-]/g, '-');
            const node = document.getElementById(id);
            if (node) table = textOf(node);
            out.push({id: slide.id || el.id || '', type: slide.type, text: textOf(el), table: textOf(node)});
          }
          return out;
        }''')
        self.assertEqual(errors, [])
        ctx.close()
        return data

    def share_reading_data(self, html):
        ctx, page, errors = self.open_page(html)
        data = page.evaluate('''() => {
          const textOf = root => {
            if (!root) return '';
            const out = [];
            const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const node = walker.currentNode;
              const parent = node.parentElement;
              if (parent && parent.closest('.t-break .cont')) continue;
              const data = parent && parent.closest('.chart-data');
              if (data && data !== root && root.contains(data)) continue;
              const value = node.nodeValue;
              if (value && value.trim()) out.push(value.trim());
            }
            return out.join(' ');
          };
          const out = [];
          KIT.els.forEach((el, i) => {
            const slide = KIT.L[i];
            const article = el.closest('.read-article');
            const details = article.querySelector('.read-chart-data');
            const table = details ? details.querySelector('table') : null;
            out.push({
              id: slide.id || el.id || '',
              type: slide.type,
              text: textOf(el),
              table: table ? textOf(table) : '',
              tables: article.querySelectorAll('.read-chart-data table').length,
              summary: details ? details.querySelector('summary').textContent : '',
            });
          });
          return out;
        }''')
        page_text = page.evaluate('''() => {
          const clone = document.body.cloneNode(true);
          clone.querySelectorAll('script, style').forEach(n => n.remove());
          return clone.textContent;
        }''')
        self.assertEqual(errors, [])
        ctx.close()
        return data, page_text

    def fallback_data(self, html):
        ctx, page, errors = self.open_page(html, js=False)
        data = page.evaluate('''() => {
          const textOf = root => {
            if (!root) return '';
            const out = [];
            const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
              const node = walker.currentNode;
              const parent = node.parentElement;
              if (parent && parent.closest('.t-break .cont')) continue;
              const data = parent && parent.closest('.chart-data');
              if (data && data !== root && root.contains(data)) continue;
              const value = node.nodeValue;
              if (value && value.trim()) out.push(value.trim());
            }
            return out.join(' ');
          };
          const rows = [...document.querySelectorAll('.read-fallback-slide')].map(art => {
            const copy = art.cloneNode(true);
            copy.querySelectorAll('.chart-data').forEach(n => n.remove());
            const details = art.querySelector('.chart-data');
            const table = details ? details.querySelector('table') : null;
            return {
              id: art.id,
              text: textOf(copy),
              table: table ? textOf(table) : '',
            };
          });
          const clone = document.body.cloneNode(true);
          clone.querySelectorAll('script, style').forEach(n => n.remove());
          return {rows, page: clone.textContent};
        }''')
        page_text = data['page']
        data = data['rows']
        self.assertEqual(errors, [])
        ctx.close()
        return data, page_text

    def test_numbers_of_finished_deck_and_share_copy_match_all_slide_types(self):
        tmp = Path(tempfile.mkdtemp(prefix='slides-kit-fix-share-'))
        try:
            for lang in ('en', 'de', 'ar'):
                with self.subTest(lang=lang):
                    deck, facts = full_deck(lang)
                    folder = tmp / lang
                    write_folder(folder, deck, facts)
                    finished = tmp / f'{lang}-finished.html'
                    share = tmp / f'{lang}-share.html'
                    notes = tmp / f'{lang}-notes.html'
                    run_script(BUILD, folder, '-o', finished)
                    run_script(SHARE, folder, '-o', share)
                    run_script(SHARE, folder, '--with-notes', '-o', notes)
                    fin = self.finished_data(finished)
                    read, read_page = self.share_reading_data(share)
                    fall, fall_page = self.fallback_data(share)
                    self.assertEqual(len(fin), len(read))
                    self.assertEqual(len(fin), len(fall))
                    labels_by_id = {}
                    for sec in deck['sections']:
                        for slide in sec['slides']:
                            labels = []
                            data = slide.get('data')
                            if isinstance(data, list):
                                for row in data:
                                    if isinstance(row, dict):
                                        if row.get('label'):
                                            labels.append(str(row['label']))
                                        if isinstance(row.get('values'), dict):
                                            labels.extend(str(k) for k in row['values'])
                            labels.extend(str(k) for k in slide.get('keys') or [])
                            for series in slide.get('series') or []:
                                if isinstance(series, dict) and series.get('name'):
                                    labels.append(str(series['name']))
                            for key in ('target', 'marker'):
                                part = slide.get(key)
                                if isinstance(part, dict) and part.get('label'):
                                    labels.append(str(part['label']))
                            if labels:
                                labels_by_id[str(slide.get('id'))] = labels
                    expected_labels = {
                        'en': ['27 min', '8 min', '19 min', '1,234.5 min',
                               '-8.00 min', '20 min'],
                        'de': ['27 Min.', '8 Min.', '19 Min.', '1.234,5 Min.',
                               '-8,00 Min.', '20 Min.'],
                        'ar': ['٢٧ دقيقة', '٨ دقيقة', '١٩ دقيقة', '١٬٢٣٤٫٥ دقيقة',
                               '؜-٨٫٠٠ دقيقة', '٢٠ دقيقة'],
                    }[lang]
                    raw_forms = {
                        'en': ['8.17', '18.83', '20.2'],
                        'de': ['8,17', '18,83', '20,2'],
                        'ar': ['8\u066b17', '18\u066b83', '20\u066b2'],
                    }[lang]
                    combined = [read_page, fall_page]
                    fin_union = set()
                    share_union = set()
                    for i, (f, r) in enumerate(zip(fin, read)):
                        self.assertEqual(f['type'], r['type'])
                        self.assertEqual(collections.Counter(tokens(r['text'])),
                                         collections.Counter(tokens(f['text'])),
                                         f'{lang} slide {i} ({f["type"]})')
                        combined.extend([r['text'], r['table']])
                        fin_union.update(tokens(f['text']))
                        share_union.update(tokens(r['text']))
                        if f['type'] == 'chart':
                            self.assertTrue(f['table'], f'{lang} {i} has no chart table')
                            self.assertEqual(r['tables'], 1)
                            self.assertEqual(set(tokens(r['table'])),
                                             set(tokens(f['table'])),
                                             f'{lang} chart table {i}')
                            for label in labels_by_id.get(str(f['id']), []):
                                self.assertIn(label, f['table'], f'{lang} fin {label}')
                                self.assertIn(label, r['table'], f'{lang} share {label}')
                            if str(f['id']) == 'chart-bar':
                                for label in expected_labels[:-1]:
                                    bare = label.rsplit(' ', 1)[0]
                                    self.assertIn(bare, f['text'], f'{lang} slide {label}')
                                    self.assertIn(label, f['table'], f'{lang} fin table {label}')
                                    self.assertIn(bare, r['text'], f'{lang} slide copy {label}')
                                    self.assertIn(label, r['table'], f'{lang} copy table {label}')
                            if str(f['id']) == 'chart-stack':
                                stack_label = expected_labels[-1]
                                self.assertIn(stack_label, f['text'], f'{lang} stack slide')
                                self.assertIn(stack_label, f['table'], f'{lang} stack fin')
                                self.assertIn(stack_label, r['table'], f'{lang} stack copy')
                            if str(f['id']) == 'chart-line':
                                for label in ('Target 8', 'Release 2022'):
                                    self.assertIn(label, f['table'], f'{lang} line {label}')
                                    self.assertIn(label, r['table'], f'{lang} copy line {label}')
                            fin_union.update(tokens(f['table']))
                            share_union.update(tokens(r['table']))
                        elif f['type'] == 'explore':
                            self.assertEqual(r['tables'], 1)
                            self.assertTrue(r['table'])
                            if i < len(fall):
                                self.assertEqual(set(tokens(fall[i]['table'])),
                                                 set(tokens(r['table'])),
                                                 f'{lang} explore table {i}')
                            self.assertTrue(r['summary'].strip())
                    for i, (f, r, fb) in enumerate(zip(fin, read, fall)):
                        self.assertTrue(set(tokens(fb['text'])) <= set(tokens(f['text'])),
                                        f'{lang} fallback slide {i}: '
                                        f'{set(tokens(fb["text"])) - set(tokens(f["text"]))}')
                        combined.extend([fb['text']])
                        share_union.update(tokens(fb['text']))
                        if f['type'] == 'chart':
                            self.assertEqual(set(tokens(fb['table'])),
                                             set(tokens(f['table'])),
                                             f'{lang} fallback chart table {i}')
                            for label in labels_by_id.get(str(f['id']), []):
                                self.assertIn(label, fb['table'], f'{lang} fb {label}')
                            if str(f['id']) == 'chart-bar':
                                for label in expected_labels[:-1]:
                                    self.assertIn(label, fb['table'],
                                                  f'{lang} fb table {label}')
                            if str(f['id']) == 'chart-stack':
                                self.assertIn(expected_labels[-1], fb['table'],
                                              f'{lang} fb stack')
                            combined.append(fb['table'])
                            share_union.update(tokens(fb['table']))
                        elif f['type'] == 'explore':
                            self.assertEqual(set(tokens(fb['table'])),
                                             set(tokens(r['table'])))
                        else:
                            share_union.update(tokens(fb['table']))
                    self.assertEqual(fin_union, share_union, f'{lang} all numbers')
                    for text in [f['table'] for f in fin if f['type'] == 'chart']:
                        self.assertTrue(text)
                    ctx, page, errors = self.open_page(notes)
                    note_text = page.evaluate('''() => [...document.querySelectorAll(
                      '.read-notes')].map(n => n.textContent).join(' | ')''')
                    show1 = facts['wait1']['show']
                    self.assertIn('NOTE ' + show1, note_text, lang)
                    combined.append(note_text)
                    used_tokens = set()
                    for chunk in combined:
                        used_tokens.update(tokens(chunk))
                    for raw in raw_forms:
                        self.assertNotIn(raw, used_tokens,
                                         f'{lang} hidden raw {raw} leaked')
                    ctx.close()
                    self.assertEqual(errors, [])
                    ctx, page, errors = self.open_page(notes, js=False)
                    fb_text = page.inner_text('#read-fallback')
                    self.assertIn('NOTE ' + show1, fb_text, lang)
                    ctx.close()
                    self.assertEqual(errors, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_reading_page_access_and_localised_ui(self):
        tmp = Path(tempfile.mkdtemp(prefix='slides-kit-fix-a11y-'))
        try:
            deck, facts = full_deck('ar')
            deck['words'] = dict(AR_WORDS)
            deck['backup'] = [{'id': 'b1', 'type': 'statement',
                               'text': 'احتياطي ١',
                               'notes': 'ملاحظة احتياطية'}]
            folder = tmp / 'ar'
            write_folder(folder, deck, facts)
            out = tmp / 'ar-share.html'
            run_script(SHARE, folder, '--backup', '--with-notes', '-o', out)

            ctx, page, errors = self.open_page(out)
            info = page.evaluate('''() => {
              const refs = [...document.querySelectorAll('[aria-labelledby]')];
              const bad = refs.filter(el => !document.getElementById(
                el.getAttribute('aria-labelledby'))).map(el => el.id || el.tagName);
              const desc = [...document.querySelectorAll('[aria-describedby]')]
                .filter(el => el.getAttribute('aria-describedby').split(/\\s+/)
                  .some(id => id && !document.getElementById(id)))
                .map(el => el.id || el.tagName);
              const articles = [...document.querySelectorAll('.read-article')];
              const chartArticles = [...document.querySelectorAll('.read-article')]
                .filter(a => a.querySelector('.slide.t-chart, .slide.t-explore'));
              const summaries = [...document.querySelectorAll('.read-chart-data summary')]
                .map(e => e.textContent);
              const captions = [...document.querySelectorAll('.read-chart-data caption')]
                .map(e => e.textContent);
              const focusables = [...document.querySelectorAll(
                'button, [role="slider"], a[href], input, select, textarea')]
                .filter(el => el.getClientRects().length && !el.disabled
                  && el.tabIndex >= 0)
                .map(el => [el.tagName, el.id, el.className, el.textContent.trim()]);
              const quote = articles.find(a => a.dataset.type === 'quote');
              const quoteLabel = quote ? document.getElementById(
                quote.getAttribute('aria-labelledby')) : null;
              return {
                bad, badDesc: desc, articles: articles.length,
                innerLabelled: document.querySelectorAll(
                  '.read-article .slide[aria-labelledby],' +
                  ' .read-article .slide[aria-label]').length,
                summaries, captions,
                chartCount: chartArticles.length,
                oneTable: chartArticles.every(a =>
                  a.querySelectorAll('.read-chart-data table').length === 1),
                uniqueSummaries: new Set(summaries).size === summaries.length,
                shelf: !!document.getElementById('chart-data'),
                focusables,
                quizClockDisplay: (() => {
                  const cd = document.querySelector('.slide.t-quiz .cd');
                  return cd ? getComputedStyle(cd).display : 'none';
                })(),
                tableName: (() => {
                  const t = document.querySelector('#read-table1 table');
                  return t ? (t.getAttribute('aria-label') || '') : '';
                })(),
                quoteHeading: quoteLabel ? quoteLabel.textContent : '',
                top: document.querySelector('.reader-top').innerText,
                toc: document.querySelector('.reader-toc').innerText,
                stageLabel: document.getElementById('stage').getAttribute('aria-label'),
                leave: document.getElementById('leave-show').textContent,
                leaveLabel: document.getElementById('leave-show')
                  .getAttribute('aria-label') || '',
                voteListLabel: (() => {
                  const v = document.querySelector('#read-vote1 .vts');
                  return v ? (v.getAttribute('aria-label') || '') : '';
                })(),
                notes: [...document.querySelectorAll('.read-notes')]
                  .map(n => n.textContent).join(' | '),
                backupHeading: [...document.querySelectorAll('.read-section-title')]
                  .map(h => h.textContent).join(' | '),
                bodyText: document.body.innerText,
                detailsText: [...document.querySelectorAll('.read-chart-data')]
                  .map(d => d.textContent).join(' | '),
              };
            }''')
            self.assertEqual(errors, [], 'js')
            self.assertEqual(info['bad'], [])
            self.assertEqual(info['badDesc'], [])
            self.assertEqual(info['innerLabelled'], 0, 'duplicate slide landmarks')
            self.assertEqual(info['articles'], 25)
            self.assertTrue(info['oneTable'])
            self.assertTrue(info['uniqueSummaries'])
            self.assertFalse(info['shelf'])
            self.assertEqual(info['chartCount'], 5)
            self.assertTrue(all(s.startswith(AR_WORDS['readChartData'] + ': ')
                                for s in info['summaries']), info['summaries'])
            self.assertTrue(all(c.strip() for c in info['captions']))
            self.assertTrue(all(info['captions'][i].strip() for i in range(len(info['captions']))))
            self.assertEqual(info['quizClockDisplay'], 'none')
            labels = [f[3] for f in info['focusables']]
            self.assertIn(AR_WORDS['readShowSlides'], labels)
            self.assertFalse(any('10' == l for l in labels), labels)
            self.assertEqual(info['tableName'], 'Table 9')
            self.assertEqual(info['quoteHeading'], 'A calm process leaves 3 minutes.')
            self.assertIn(AR_WORDS['readHandout'], info['top'])
            self.assertIn(AR_WORDS['readContents'], info['toc'])
            self.assertIn('١.', info['toc'])
            self.assertIn('٢.', info['toc'])
            self.assertEqual(info['stageLabel'], AR_WORDS['readSlides'])
            self.assertEqual(info['leave'], AR_WORDS['readPage'])
            self.assertEqual(info['leaveLabel'], '')
            self.assertEqual(info['voteListLabel'], AR_WORDS['readVotes'])
            self.assertIn(AR_WORDS['readNotes'], info['notes'])
            self.assertIn(AR_WORDS['readBackup'], info['backupHeading'])
            details = info['detailsText']
            for key in ('readLabel', 'readValue', 'readTotal', 'readSeries',
                        'readTarget', 'readMarker', 'readX'):
                self.assertIn(AR_WORDS[key], details, key)
            visible = '\n'.join([info['top'], info['toc'], info['detailsText'],
                                 info['notes'], info['backupHeading']])
            for word in EN_DEFAULTS:
                self.assertNotIn(word, visible, word)

            cdp = ctx.new_cdp_session(page)
            cdp.send('Accessibility.enable')
            tree = cdp.send('Accessibility.getFullAXTree')
            by_id = {node['nodeId']: node for node in tree['nodes']}
            roles = []
            headings = []

            def walk(node_id):
                node = by_id.get(node_id)
                if not node:
                    return
                role = node.get('role', {}).get('value', '')
                name = node.get('name', {}).get('value', '')
                if role in ('article', 'region'):
                    roles.append((role, name))
                if role == 'heading':
                    level = None
                    for prop in node.get('properties', []):
                        if prop['name'] == 'level':
                            level = prop['value'].get('value')
                    headings.append((level, name))
                for child in node.get('childIds', []):
                    walk(child)

            walk(tree['nodes'][0]['nodeId'])
            cdp.detach()
            self.assertEqual(headings[0], (1, deck['title']))
            self.assertTrue(any('A calm process' in n for _, n in headings))
            self.assertNotIn(info['quoteHeading'], AR_WORDS.values())
            article_names = {n for r, n in roles if r == 'article'}
            self.assertEqual(len(article_names), info['articles'])
            dup = [r for r in roles if r[0] == 'region' and r[1] in article_names]
            self.assertEqual(dup, [], 'duplicate landmarks')
            prev = 1
            for lvl, name in headings:
                self.assertLessEqual(lvl, prev + 1, f'heading jump before {name}')
                prev = lvl

            page.click('#show-slides')
            page.wait_for_timeout(250)
            self.assertIn('showing', page.evaluate('document.body.className'))
            page.keyboard.press('Escape')
            page.wait_for_timeout(350)
            self.assertIn('reading', page.evaluate('document.body.className'))
            self.assertEqual(page.evaluate('document.activeElement.id'), 'show-slides')
            ctx.close()

            ctx, page, errors = self.open_page(out, js=False)
            info = page.evaluate('''() => {
              const refs = [...document.querySelectorAll('[aria-labelledby]')];
              const bad = refs.filter(el => !document.getElementById(
                el.getAttribute('aria-labelledby'))).map(el => el.id || el.tagName);
              const arts = [...document.querySelectorAll('.read-fallback-slide')];
              const quote = arts.find(a => a.dataset.type === 'quote');
              const quoteHead = quote ? document.getElementById(
                quote.getAttribute('aria-labelledby')) : null;
              const heads = [...document.querySelectorAll(
                '.read-fallback h1, .read-fallback h2, .read-fallback h3')];
              const top = document.querySelector('.reader-top').innerText;
              const topAll = document.querySelector('.reader-top').textContent;
              const toc = document.querySelector('.reader-toc').innerText;
              const text = document.querySelector('.read-fallback').innerText;
              const html = document.querySelector('.read-fallback').textContent;
              const htmlAll = document.querySelector('.read-fallback').innerHTML;
              const leave = document.getElementById('leave-show').textContent;
              return {bad, articles: arts.length,
                quoteHeading: quoteHead ? quoteHead.textContent : '',
                quoteClass: quoteHead ? quoteHead.className : '',
                heads: heads.map(h => h.tagName),
                top, topAll, toc, text, html, htmlAll, leave};
            }''')
            self.assertEqual(errors, [], 'nojs')
            self.assertEqual(info['bad'], [])
            self.assertEqual(info['articles'], 25)
            self.assertEqual(info['quoteHeading'], 'A calm process leaves 3 minutes.')
            self.assertIn('read-hidden-heading', info['quoteClass'])
            self.assertTrue(info['heads'])
            self.assertIn('٢.', info['toc'])
            all_words = info['topAll'] + info['text'] + info['html'] + info['htmlAll'] + info['leave']
            for key in ('readHandout', 'readContents', 'readShowSlides', 'readPage',
                        'readChartData', 'readNotes', 'readBackup', 'readAnswer',
                        'readVotes', 'readLabel', 'readValue', 'readSeries',
                        'readTotal', 'readTarget', 'readMarker', 'readX'):
                self.assertIn(AR_WORDS[key], all_words, key)
            for word in EN_DEFAULTS:
                self.assertNotIn(word, info['top'] + info['text'], word)
            ctx.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_no_js_print_320_and_reading_page_all_styles(self):
        tmp = Path(tempfile.mkdtemp(prefix='slides-kit-fix-vp-'))
        try:
            folders = {}
            for lang in ('en', 'ar'):
                deck, facts = full_deck(lang)
                folders[lang] = tmp / lang
                write_folder(folders[lang], deck, facts)
            shares = {}
            for lang, folder in folders.items():
                for style in STYLES:
                    out = tmp / f'{lang}-{style}.html'
                    run_script(SHARE, folder, '--style', style, '-o', out)
                    shares[(lang, style)] = out
            for (lang, style), out in shares.items():
                if style in ('bureau', 'control-room'):
                    text = out.read_text(encoding='utf-8')
                    self.assertNotIn('IBM Plex Sans Arabic', text,
                                     f'{lang} {style} keeps original font name')
                ctx, page, errors = self.open_page(out, 1280, 900)
                if style in ('bureau', 'control-room'):
                    family = page.evaluate(
                        "getComputedStyle(document.querySelector("
                        "'.read-article .slide.t-cover .read-h1')).fontFamily")
                    self.assertIn('Kit Sans Arabic', family, f'{lang} {style}')
                for width in (1280, 390, 320):
                    page.set_viewport_size({'width': width, 'height': 900})
                    page.wait_for_timeout(350 if width == 390 else 200)
                    info = page.evaluate('''() => {
                      document.querySelectorAll('.read-chart-data').forEach(d => {
                        d.open = true;
                      });
                      const tables = [...document.querySelectorAll('.read-chart-data table')];
                      return {
                      sw: document.documentElement.scrollWidth,
                      cw: document.documentElement.clientWidth,
                      overTables: tables.filter(t => {
                        const r = t.getBoundingClientRect();
                        return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1);
                      }).length,
                      articles: document.querySelectorAll('.read-article').length,
                      visible: [...document.querySelectorAll('.read-article .slide')]
                        .filter(e => getComputedStyle(e).visibility === 'visible'
                          && getComputedStyle(e).opacity === '1').length,
                      ratio: (() => {
                        const f = document.querySelector('.read-slide-frame');
                        const r = f.getBoundingClientRect();
                        return r.height ? r.width / r.height : 0;
                      })(),
                      };
                    }''')
                    self.assertEqual(errors, [], f'{lang} {style} {width}')
                    self.assertLessEqual(info['sw'], info['cw'],
                                         f'{lang} {style} {width}')
                    self.assertEqual(info['overTables'], 0,
                                     f'{lang} {style} {width} chart table')
                    self.assertEqual(info['articles'], 24)
                    self.assertEqual(info['visible'], 24)
                    if width == 1280:
                        self.assertAlmostEqual(info['ratio'], 16 / 9, delta=0.04)
                ctx.close()

            for (lang, style), out in shares.items():
                ctx, page, errors = self.open_page(out, 320, 640, js=False)
                info = page.evaluate('''() => {
                  document.querySelectorAll('.read-fallback details').forEach(d => {
                    d.open = true;
                  });
                  const tables = [...document.querySelectorAll('.read-fallback table')];
                  const rect = r => r.getBoundingClientRect();
                  return {
                    sw: document.documentElement.scrollWidth,
                    cw: document.documentElement.clientWidth,
                    tables: tables.length,
                    over: tables.filter(t => rect(t).width > 0
                      && (rect(t).right > innerWidth + 1 || rect(t).left < -1))
                      .map(t => t.className),
                    fb: getComputedStyle(document.getElementById('read-fallback')).display,
                    text: document.querySelector('.read-fallback').innerText.length,
                  };
                }''')
                self.assertEqual(errors, [], f'{lang} {style} nojs')
                self.assertLessEqual(info['sw'], info['cw'], f'{lang} {style} 320 nojs')
                self.assertEqual(info['over'], [], f'{lang} {style} table 320')
                self.assertGreater(info['tables'], 3)
                self.assertEqual(info['fb'], 'block')
                self.assertGreater(info['text'], 500)
                page.emulate_media(media='print')
                pinfo = page.evaluate('''() => ({
                  fb: getComputedStyle(document.getElementById('read-fallback')).display,
                  stage: getComputedStyle(document.getElementById('stage')).display,
                  first: (() => {
                    const el = document.querySelector('.read-fallback-slide');
                    return el ? el.getBoundingClientRect().height : 0;
                  })(),
                })''')
                self.assertEqual(pinfo['fb'], 'block', f'{lang} {style} print')
                self.assertEqual(pinfo['stage'], 'none', f'{lang} {style} print stage')
                self.assertGreater(pinfo['first'], 20, f'{lang} {style} print')
                if style == 'bureau' and lang in ('en', 'ar'):
                    pdf = page.pdf(format='A4', print_background=True)
                    self.assertGreater(len(pdf), 3000)
                    pdf_path = tmp / f'{lang}-nojs.pdf'
                    pdf_path.write_bytes(pdf)
                    text = subprocess.run(['pdftotext', str(pdf_path), '-'],
                                          capture_output=True, text=True).stdout
                    self.assertGreater(len(text.strip()), 200, f'{lang} print blank')
                    if lang == 'en':
                        self.assertIn('Every slide type', text)
                    else:
                        self.assertIn('جميع أنواع الشرائح', text)
                ctx.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
