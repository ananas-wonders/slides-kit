"""Browser checks for the export fixes: print styles, PDF structure, clock, notes, motion."""
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers  # noqa: E402

KIT = helpers.KIT
SCRIPTS = helpers.SCRIPTS
HAS_BROWSER = (importlib.util.find_spec('playwright') is not None
               and importlib.util.find_spec('PIL') is not None)
HAS_POPPLER = bool(shutil.which('pdfinfo') and shutil.which('pdftotext')
                   and shutil.which('pdftoppm'))
STYLE_NAMES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))
IMAGE = KIT / 'tests' / 'decks' / 'types' / 'images' / 'wide.png'
PHOTO = KIT / 'tests' / 'decks' / 'types' / 'images' / 'tall.png'

DECK = {
    'title': 'Export fix deck',
    'subtitle': 'A small deck',
    'event': 'Test day',
    'names': ['A B'],
    'lang': 'en',
    'brand': {'footer': 'Acme Labs', 'logo': 'images/logo.png',
              'logo_alt': 'Acme logo', 'logo_everywhere': True},
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
        {'id': 'ab', 'type': 'statement', 'text': 'One clear line.',
         'sub': 'Second line', 'source': 'Test source', 'notes': 'Statement note.'},
        {'id': 'table', 'type': 'table', 'title': 'A table title',
         'columns': ['Name', 'Value'], 'rows': [['Alpha', '0.0004'], ['Beta', '19.5']],
         'notes': 'Table note.'},
        {'id': 'callouts', 'type': 'callouts', 'title': 'Look here',
         'image': 'images/photo.png', 'image_alt': 'A quiet garden',
         'items': [{'x': 30, 'y': 40, 'text': 'First spot'},
                   {'x': 70, 'y': 60, 'text': 'Second spot'}],
         'notes': 'Callout note.'},
        {'id': 'code', 'type': 'code', 'title': 'Code sample', 'language': 'python',
         'lines': [1], 'code': 'def f(x):\n    return x + 1', 'notes': 'Code note.'},
        {'id': 'number', 'type': 'number', 'title': 'Big number', 'number': '19',
         'unit': 'minutes', 'text': 'short line', 'notes': 'Number note.'},
        {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
         'options': ['First', 'Second'], 'answer': 1, 'why': 'Because second.',
         'seconds': 15, 'notes': 'Quiz note.'},
    ]}],
}


def run_script(name, *args, timeout=300):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)],
                          capture_output=True, text=True, timeout=timeout)


def build(deck, root, style='bureau', files=None):
    src = Path(root) / 'src'
    src.mkdir(parents=True, exist_ok=True)
    (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    content = {
        'images/logo.png': IMAGE.read_bytes() if IMAGE.exists() else b'',
        'images/photo.png': PHOTO.read_bytes() if PHOTO.exists() else b'',
    }
    content.update(files or {})
    for rel, value in content.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(value if isinstance(value, bytes) else value.encode('utf-8'))
    html = Path(root) / 'talk.html'
    proc = run_script('build.py', src, '--style', style, '-o', html)
    if proc.returncode:
        raise AssertionError(proc.stdout + proc.stderr)
    return html


def pdf_pages(pdf):
    out = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
    return int(re.search(r'^Pages:\s+(\d+)', out, re.M).group(1))


def pdf_info(pdf):
    return subprocess.check_output(['pdfinfo', str(pdf)], text=True)


def pdf_text(pdf, page=None):
    cmd = ['pdftotext']
    if page:
        cmd += ['-f', str(page), '-l', str(page)]
    cmd += [str(pdf), '-']
    return subprocess.check_output(cmd, text=True)


def pdf_decoded(path):
    raw = Path(path).read_bytes()
    parts = [raw]
    for match in re.finditer(rb'stream\r?\n', raw):
        start = match.end()
        end = raw.find(b'endstream', start)
        try:
            parts.append(zlib.decompress(raw[start:end]))
        except zlib.error:
            pass
    return b'\n'.join(parts)


def render_pages(pdf, root, dpi=72):
    prefix = Path(root) / 'page'
    subprocess.check_call(['pdftoppm', '-png', '-r', str(dpi), str(pdf), str(prefix)])
    return sorted(Path(root).glob('page-*.png'), key=lambda p: int(p.stem.split('-')[-1]))


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class ExportFixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_structure_brand_reading_order_and_handout_notes(self):
        html = build(DECK, self.root, style='bureau')
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr.strip(), '')
        pdf = html.with_suffix('.pdf')
        info = pdf_info(pdf)
        self.assertRegex(info, r'Tagged:\s+yes')
        self.assertRegex(info, r'Title:\s+Export fix deck')
        raw = pdf_decoded(pdf)
        for token in (b'/StructTreeRoot', b'/Outlines', b'/Lang (en)', b'/S /H1',
                      b'/S /H2', b'/S /Table', b'/S /TH', b'/Scope /Column',
                      b'/Scope /Row'):
            self.assertIn(token, raw, token)
        self.assertIn(b'A quiet garden', raw)
        self.assertIn(b'Acme logo', raw)
        self.assertEqual(pdf_pages(pdf), 7)
        pages = [pdf_text(pdf, n) for n in range(1, 8)]
        checks = [
            (0, 'Export fix deck', 'A small deck'),
            (2, 'A table title', 'Alpha'),
            (3, 'Look here', 'First spot'),
            (4, 'Code sample', 'return x + 1'),
            (5, 'Big number', '19'),
            (6, 'Which one?', 'First'),
        ]
        for index, title, body in checks:
            text = pages[index]
            self.assertLess(text.find(title), text.find(body), (index, text))
        for flag, suffix, pages_wanted in (('--handout', '-handout.pdf', 4),
                                           ('--notes', '-notes.pdf', 7)):
            with self.subTest(mode=flag):
                proc = run_script('export.py', html, flag)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr.strip(), '')
                out = html.with_name('talk' + suffix)
                self.assertTrue(out.exists())
                self.assertEqual(pdf_pages(out), pages_wanted)
                self.assertRegex(pdf_info(out), r'Tagged:\s+yes')

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_every_style_pdf_exits_cleanly(self):
        for style in STYLE_NAMES:
            with self.subTest(style=style):
                html = build(DECK, self.root / style, style=style)
                proc = run_script('export.py', html, '--pdf')
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr.strip(), '')

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_rtl_handout_and_notes_exit_cleanly(self):
        deck = {
            'title': 'كيف نبني', 'subtitle': 'خطة', 'lang': 'ar', 'dir': 'rtl',
            'brand': {'footer': 'فريق العمل', 'logo': 'images/logo.png',
                      'logo_alt': 'شعار الفريق', 'logo_everywhere': True},
            'sections': [{'title': 'أول', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة الغلاف'},
                {'id': 'table', 'type': 'table', 'title': 'جدول صغير',
                 'columns': ['الاسم', 'القيمة'], 'rows': [['ألفا', '0.0004']],
                 'notes': 'ملاحظة الجدول'},
                {'id': 'callouts', 'type': 'callouts', 'title': 'انظر هنا',
                 'image': 'images/photo.png', 'image_alt': 'حديقة هادئة',
                 'items': [{'x': 30, 'y': 40, 'text': 'النقطة الأولى'}],
                 'notes': 'ملاحظة الصورة'},
                {'id': 'code', 'type': 'code', 'title': 'مثال',
                 'code': 'x = 1', 'notes': 'ملاحظة الرمز'},
                {'id': 'end', 'type': 'statement', 'text': 'مصر',
                 'notes': 'ملاحظة الختام'},
            ]}],
        }
        html = build(deck, self.root / 'rtl', style='editorial')
        for flag in ('--handout', '--notes'):
            with self.subTest(mode=flag):
                proc = run_script('export.py', html, flag)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr.strip(), '')

    def test_final_failure_removes_pdf_and_explains(self):
        files = {'custom.css': '@media print { .page, .sheet '
                                '{ transform: translateX(300px) !important; } }'}
        html = build(DECK, self.root, files=files)
        out = html.with_suffix('.pdf')
        out.write_bytes(b'old wrong pdf')
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertFalse(out.exists(), 'failed export left a PDF on disk')
        self.assertIn('still differs', proc.stderr.lower())
        self.assertIn('No PDF was saved', proc.stderr)
        self.assertIn('run export again', proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_pptx_warning_alt_text_and_quiz_clock_in_exports(self):
        deck = {'title': 'Clock deck', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
                    {'id': 'num', 'type': 'number', 'title': 'Big value',
                     'number': '19', 'unit': 'minutes', 'text': 'short',
                     'notes': 'Number note.'},
                    {'id': 'tbl', 'type': 'table', 'title': 'Tiny numbers',
                     'columns': ['Name', 'Value'],
                     'rows': [['Alpha', '0.0004'], ['Beta', '19.5']],
                     'notes': 'Table note.'},
                    {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
                     'options': ['First', 'Second'], 'answer': 1,
                     'why': 'Because second.', 'seconds': 15, 'notes': 'Quiz note.'},
                ]}]}
        html = build(deck, self.root / 'clock', style='bureau')
        proc = run_script('export.py', html, '--pptx')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('contains speaker notes', proc.stdout)
        pptx = html.with_suffix('.pptx')
        self.assertTrue(pptx.exists())
        descr = []
        with zipfile.ZipFile(pptx) as z:
            for n in sorted(x for x in z.namelist()
                            if re.fullmatch(r'ppt/slides/slide\d+\.xml', x)):
                root = ET.fromstring(z.read(n))
                for el in root.iter():
                    if el.tag.endswith('}cNvPr'):
                        descr.append(el.get('descr', ''))
        self.assertTrue(any('19 minutes' in d for d in descr), descr)
        self.assertTrue(any('0.0004' in d and '0 .0004' not in d for d in descr), descr)
        self.assertTrue(any('15' in d and 'Which one?' in d for d in descr), descr)

        proc = run_script('export.py', html, '--pdf', '--png')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr.strip(), '')
        pdf = html.with_suffix('.pdf')
        self.assertIn('15', pdf_text(pdf, 4))
        pictures = sorted((html.with_name('talk-pictures')).glob('0[1-4]-*.png'))
        self.assertEqual(len(pictures), 4)
        from PIL import Image
        shot = Image.open(html.with_name('talk-pictures') / '04-quiz.png').convert('RGB')
        clock_area = shot.crop((1640, 50, 1825, 150))
        raw = clock_area.tobytes()
        dark = sum(1 for i in range(0, len(raw), 3)
                   if raw[i] + raw[i + 1] + raw[i + 2] < 360)
        self.assertGreater(dark, 30, 'quiz clock missing from PNG export')

        for flag, name, pages_wanted in (('--handout', 'talk-handout.pdf', 2),
                                         ('--notes', 'talk-notes.pdf', 4)):
            with self.subTest(mode=flag):
                proc = run_script('export.py', html, flag)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr.strip(), '')
                out = html.with_name(name)
                self.assertEqual(pdf_pages(out), pages_wanted)
                self.assertIn('15', pdf_text(out, pages_wanted))

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_fallback_slide_gets_its_words_as_alt_text(self):
        deck = {'title': 'Fallback deck', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
                    {'id': 'ab', 'type': 'statement', 'text': 'Fallback words here.',
                     'source': 'Test source', 'notes': 'Statement note.'},
                ]}]}
        files = {'custom.css': '@media print { .t-statement '
                               '{ background: #ff00ff !important; } }'}
        html = build(deck, self.root / 'fallback', files=files)
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('Print did not match', proc.stderr)
        self.assertIn('ab', proc.stderr)
        raw = pdf_decoded(html.with_suffix('.pdf'))
        self.assertIn(b'/Alt (Fallback words here.', raw)

    def test_shots_motion_freezes_at_half_the_style_pace(self):
        deck = {'title': 'Motion', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'ab', 'type': 'statement', 'text': 'One clear line.',
                     'notes': 'n'}]}]}
        html = build(deck, self.root / 'motion', style='control-room')
        out = self.root / 'shots'
        proc = run_script('shots.py', html, '-o', out, '--motion', '--only', 'ab')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        midway = out / '01-ab-midway.png'
        self.assertTrue(midway.exists())
        # control-room pace is 480 ms, so the frozen frame is at 240 ms.
        from PIL import Image, ImageChops
        with helpers.opened(html) as deck_open:
            page = deck_open.page
            page.evaluate('(i) => KIT.show(i)', 0)
            page.evaluate("""async () => {
              const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
              await frame(); await frame();
              for (const anim of document.getAnimations ? document.getAnimations() : []) {
                try { anim.pause(); anim.currentTime = 240; } catch (_) {}
              }
            }""")
            expected = Image.open(io.BytesIO(page.screenshot())).convert('RGB')
        got = Image.open(midway).convert('RGB')
        self.assertEqual(expected.size, got.size)
        diff = ImageChops.difference(expected, got)
        changed = sum(1 for px in diff.convert('L').tobytes() if px > 20)
        self.assertLess(changed, 50, f'{changed} pixels differ from the 240 ms frame')


for _name in ('test_structure_brand_reading_order_and_handout_notes',
              'test_every_style_pdf_exits_cleanly', 'test_rtl_handout_and_notes_exit_cleanly',
              'test_pptx_warning_alt_text_and_quiz_clock_in_exports',
              'test_fallback_slide_gets_its_words_as_alt_text',
              'test_shots_motion_freezes_at_half_the_style_pace'):
    getattr(ExportFixTests, _name)._slow = True


if __name__ == '__main__':
    unittest.main()
