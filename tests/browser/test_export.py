"""Browser checks for the export lane: PDF, handout, notes, PowerPoint, PNG, shots, picker."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers  # noqa: E402

KIT = helpers.KIT
SCRIPTS = helpers.SCRIPTS
HAS_BROWSER = (importlib.util.find_spec('playwright') is not None
               and importlib.util.find_spec('PIL') is not None)
HAS_POPPLER = bool(shutil.which('pdfinfo') and shutil.which('pdftotext')
                   and shutil.which('pdftoppm'))
PARALLEL = True

DECK = {
    'title': 'Export test',
    'subtitle': 'A small deck',
    'event': 'Test day',
    'names': ['A B'],
    'sections': [
        {'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
            {'id': 'ab', 'type': 'statement', 'text': 'One clear line.',
             'source': 'Test source line', 'notes': 'Statement note.'},
        ]},
        {'title': 'Two', 'slides': [
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
             'options': ['First', 'Second'], 'answer': 1, 'why': 'Because second.',
             'seconds': 15, 'source': 'Quiz source', 'notes': 'Quiz note.'},
            {'id': 'vote', 'type': 'vote', 'title': 'Pick one',
             'options': ['Left', 'Right'], 'example': [3, 2],
             'verdict': 'Left wins.', 'notes': 'Vote note.'},
            {'id': 'explore', 'type': 'explore', 'title': 'Slide it',
             'caption': 'Value', 'x': {'label': 'X', 'min': 0, 'max': 10,
                                       'start': 2, 'end': 8, 'step': 1},
             'series': [{'name': 'Line', 'expr': 'x'}],
             'say': 'At {x} the value is {a}.', 'notes': 'Explore note.'},
        ]},
    ],
    'backup': [
        {'id': 'b1', 'type': 'statement', 'text': 'Backup one', 'notes': 'Backup note.'},
        {'id': 'b2', 'type': 'statement', 'text': 'Backup two'},
        {'id': 'b3', 'type': 'statement', 'text': 'Backup three'},
    ],
}
MAIN_SLIDES = 6
TOTAL_WITH_BACKUP = 9

FAULT_DECK = {
    'title': 'Fault test',
    'subtitle': 'Final check faults',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'notes': 'Cover notes.'},
        {'id': 'landing', 'type': 'statement', 'text': 'One clear line.',
         'notes': 'Statement notes.'},
        {'id': 'chart', 'type': 'chart', 'title': 'A small chart',
         'caption': 'Values by group', 'unit': '',
         'data': [{'label': 'One', 'value': 10, 'show': '10'},
                  {'label': 'Two', 'value': 20, 'show': '20', 'hi': True}],
         'say': 'It grows with every group.', 'source': 'Test source',
         'notes': 'Chart notes.'},
    ]}],
}

FAULT_BASE = '.slide#cover{background:#17181A !important}'
FAULT_CSS = {
    'shift': FAULT_BASE + '@media print{.page,.sheet{transform:translateX(3%) !important}}',
    'cut': FAULT_BASE + '@media print{.page,.frame{clip-path:inset(0 0 10% 0) !important}}',
    'chart': FAULT_BASE + '''@media print{
      .page:nth-of-type(3)::after,
      .sheet:nth-of-type(2) .hand:nth-of-type(1) .frame::after,
      .sheet:nth-of-type(3) .nbody .nleft .frame::after{
        content:"";position:absolute;z-index:9;left:4%;top:17%;width:64%;height:69%;
        background:var(--bg,#FAFAF8)}}''',
    'line': FAULT_BASE + '''@media print{
      .page:nth-of-type(2)::after,
      .sheet:nth-of-type(1) .hand:nth-of-type(2) .frame::after,
      .sheet:nth-of-type(2) .nbody .nleft .frame::after{
        content:"";position:absolute;z-index:9;left:0;top:0;width:100%;height:50%;
        background:var(--bg,#FAFAF8)}}''',
    'white': FAULT_BASE + '@media print{.page,.sheet{opacity:0 !important}}',
}
FAULT_NAMES = {'shift': 'cover', 'cut': 'cover', 'chart': 'chart',
               'line': 'landing', 'white': 'cover'}


def run_script(name, *args, timeout=300, env=None):
    merged = dict(os.environ)
    if env:
        merged.update(env)
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)],
                          capture_output=True, text=True, timeout=timeout, env=merged)


def build(deck, root, style='bureau', files=None, name='talk.html'):
    src = Path(root) / ('src-' + name)
    src.mkdir(parents=True, exist_ok=True)
    (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for rel, content in (files or {}).items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding='utf-8')
    html = Path(root) / name
    proc = run_script('build.py', src, '--style', style, '-o', html)
    if proc.returncode:
        raise AssertionError(proc.stdout + proc.stderr)
    return html


def build_folder(folder, root, style='bureau'):
    folder = Path(folder)
    html = Path(root) / f'{folder.name}-{style}.html'
    proc = run_script('build.py', folder, '--style', style, '-o', html, timeout=180)
    if proc.returncode:
        raise AssertionError(proc.stdout + proc.stderr)
    return html


def pdf_pages(pdf):
    out = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
    for line in out.splitlines():
        if line.startswith('Pages:'):
            return int(line.split()[1])
    raise AssertionError('no page count')


def pdf_size(pdf):
    out = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
    for line in out.splitlines():
        if line.startswith('Page size:'):
            words = line.split()
            idx = words.index('x')
            return float(words[idx - 1]), float(words[idx + 1])
    raise AssertionError('no page size')


def pdf_title(pdf):
    out = subprocess.check_output(['pdfinfo', str(pdf)], text=True)
    for line in out.splitlines():
        if line.startswith('Title:'):
            return line.split(':', 1)[1].strip()
    return ''


def pdf_text(pdf, page=None):
    cmd = ['pdftotext']
    if page:
        cmd += ['-f', str(page), '-l', str(page)]
    cmd += [str(pdf), '-']
    return subprocess.check_output(cmd, text=True)


def render_pages(pdf, root, dpi=72):
    prefix = Path(root) / 'page'
    subprocess.check_call(['pdftoppm', '-png', '-r', str(dpi), str(pdf), str(prefix)])
    return sorted(Path(root).glob('page-*.png'), key=lambda p: int(p.stem.split('-')[-1]))


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pdf_vector_text_small_and_backgrounds(self):
        html = build(DECK, self.root, style='night-line')
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        pdf = html.with_suffix('.pdf')
        self.assertTrue(pdf.exists())
        self.assertEqual(proc.stderr.strip(), '')
        self.assertIn(str(pdf), proc.stdout)
        self.assertLess(pdf.stat().st_size, 800_000)
        if not HAS_POPPLER:
            self.skipTest('poppler-utils not installed')
        self.assertEqual(pdf_pages(pdf), MAIN_SLIDES)
        text = pdf_text(pdf)
        self.assertIn('One clear line.', text)
        self.assertIn('Because second.', text)
        self.assertIn('Left wins.', text)
        pages = render_pages(pdf, self.root, dpi=144)
        self.assertEqual(len(pages), MAIN_SLIDES)
        from PIL import Image
        first = Image.open(pages[0]).convert('RGB')
        self.assertEqual(first.size, (1920, 1080))
        r, g, b = first.getpixel((5, 5))
        self.assertLess(r + g + b, 120)  # night-line has a dark ground
        # the page matches the picture of its slide
        png_proc = run_script('export.py', html, '--png')
        self.assertEqual(png_proc.returncode, 0, png_proc.stdout + png_proc.stderr)
        pictures = sorted((html.with_name('talk-pictures')).glob('01-*.png'))
        self.assertEqual(len(pictures), 1)
        matched = False
        for page in pages:
            changed, mean = _diff(pictures[0].read_bytes(), page)
            if changed <= 0.04 and mean <= 8.0:
                matched = True
        self.assertTrue(matched)

    def test_pdf_falls_back_to_picture_and_names_slide(self):
        files = {'custom.css': '@media print { .t-statement { background: #ff00ff !important; } }'}
        html = build(DECK, self.root, files=files)
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('ab', proc.stderr)
        self.assertIn('picture', proc.stderr.lower())
        pdf = html.with_suffix('.pdf')
        self.assertTrue(pdf.exists())
        if HAS_POPPLER:
            self.assertEqual(pdf_pages(pdf), MAIN_SLIDES)
            pages = render_pages(pdf, self.root)
            self.assertEqual(len(pages), MAIN_SLIDES)
            from PIL import Image
            px = Image.open(pages[1]).convert('RGB').getpixel((20, 20))
            self.assertFalse(px[0] > 220 and px[2] > 220 and px[1] < 40, px)
            self.assertNotIn('One clear line.', pdf_text(pdf, 2))

    def test_png_before_backup_and_stale_files(self):
        html = build(DECK, self.root)
        folder = html.with_name('talk-pictures')
        folder.mkdir()
        (folder / '99-old.png').write_bytes(b'old')
        (folder / 'keep.txt').write_text('mine', encoding='utf-8')
        proc = run_script('export.py', html, '--png')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('3 backup slides left out', proc.stdout)
        names = sorted(p.name for p in folder.glob('*.png'))
        self.assertIn('02-ab.png', names)
        self.assertEqual(len(names), MAIN_SLIDES)
        self.assertFalse((folder / '99-old.png').exists())
        self.assertTrue((folder / 'keep.txt').exists())
        self.assertFalse(any(p.is_dir() for p in folder.iterdir()))
        proc = run_script('export.py', html, '--png', '--backup', '--before')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn('backup slides left out', proc.stdout)
        names = sorted(p.name for p in folder.glob('*.png'))
        self.assertEqual(len(names), TOTAL_WITH_BACKUP + 2)
        self.assertIn('04-quiz-before.png', names)
        self.assertIn('04-quiz.png', names)
        self.assertIn('05-vote-before.png', names)
        self.assertIn('07-b1.png', names)
        from PIL import Image
        before = Image.open(folder / '04-quiz-before.png')
        after = Image.open(folder / '04-quiz.png')
        self.assertEqual(before.size, (1920, 1080))
        self.assertNotEqual(before.tobytes(), after.tobytes())


    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_rtl_pdf_is_vector_and_handout_notes_mirror(self):
        deck = {
            'title': 'كيف نبني', 'subtitle': 'خطة', 'lang': 'ar', 'dir': 'rtl',
            'sections': [{'title': 'أول', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة خاصة'},
                {'id': 'end', 'type': 'statement', 'text': 'مصر',
                 'source': 'مصدر', 'notes': 'جملة أخرى'},
            ]}],
        }
        html = build(deck, self.root, style='editorial')
        proc = run_script('export.py', html, '--pdf')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn('Print did not match', proc.stderr)
        pdf = html.with_suffix('.pdf')
        self.assertEqual(pdf_pages(pdf), 2)
        text = pdf_text(pdf)
        self.assertIn('كيف', text)
        self.assertIn('نبني', text)
        self.assertLess(text.find('كيف'), text.find('نبني'))
        self.assertIn('مصر', text)
        (self.root / 'rtl-pages').mkdir()
        (self.root / 'rtl-hand').mkdir()
        pages = render_pages(pdf, self.root / 'rtl-pages')
        from PIL import Image
        self.assertEqual(len(pages), 2)
        for page in pages:
            im = Image.open(page).convert('RGB')
            xs = [x for x in range(im.width) if im.getpixel((x, 5)) != (255, 255, 255)]
            self.assertLess(min(xs), 4)
            self.assertGreater(max(xs), im.width - 5)
        proc = run_script('export.py', html, '--handout')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        hand = html.with_name('talk-handout.pdf')
        self.assertEqual(pdf_pages(hand), 1)
        page_png = render_pages(hand, self.root / 'rtl-hand', dpi=96)[0]
        im = Image.open(page_png).convert('RGB')
        # The source line sits on the right of the mirrored handout.
        # pdftotext -bbox lists Arabic letters in visual order.
        self._assert_word_x(hand, 1, 'ردصملا', pdf_size(hand)[0], right=True)
        hand_text = pdf_text(hand)
        self.assertIn('المصدر', hand_text)
        self.assertNotIn('Source:', hand_text)
        proc = run_script('export.py', html, '--notes')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        notes = html.with_name('talk-notes.pdf')
        self.assertEqual(pdf_pages(notes), 2)
        # In a right-to-left deck the slide is on the right, the notes on the left.
        (self.root / 'rtl-notes').mkdir()
        note_png = render_pages(notes, self.root / 'rtl-notes', dpi=96)[0]
        im = Image.open(note_png).convert('RGB')
        bg = (241, 242, 236)
        xs = [x for x in range(0, im.width, 2) for y in range(0, im.height, 4)
              if all(abs(c - t) < 4 for c, t in zip(im.getpixel((x, y)), bg))]
        self.assertTrue(xs)
        self.assertGreater(sum(xs) / len(xs), im.width * 0.55)
        note_text = pdf_text(notes)
        self.assertIn('ملاحظات', note_text)
        self.assertIn('الشريحة', note_text)
        self.assertIn('١', note_text)
        self.assertNotIn('Speaker notes', note_text)
        self.assertNotIn('Slide ', note_text)
        self.assertNotIn('Source', note_text)

    def _assert_word_x(self, pdf, page, word, width, right):
        out = subprocess.check_output(['pdftotext', '-bbox', '-f', str(page), '-l', str(page),
                                       str(pdf), '-'], text=True)
        import re
        match = re.search(r'<word[^>]*xMin="([0-9.]+)"[^>]*>[^<]*'
                          + re.escape(word) + r'[^<]*</word>', out)
        self.assertTrue(match, f'{word} not found in {pdf}')
        x = float(match.group(1))
        if right:
            self.assertGreater(x, width * 0.45)
        else:
            self.assertLess(x, width * 0.55)

    def test_final_pdf_mismatch_is_error_for_every_kind(self):
        files = {'custom.css': '@media print { .page { transform: translateX(900px) !important; } '
                                '.sheet { transform: translateX(900px) !important; } }'}
        html = build(DECK, self.root, files=files)
        for flag, suffix in (('--pdf', '.pdf'), ('--handout', '-handout.pdf'),
                             ('--notes', '-notes.pdf')):
            out = html.with_name('talk' + suffix)
            if out.exists():
                out.unlink()
            proc = run_script('export.py', html, flag)
            self.assertEqual(proc.returncode, 1, flag + ' ' + proc.stdout + proc.stderr)
            self.assertIn('still differs', proc.stderr.lower())
            self.assertIn('cover', proc.stderr)
            self.assertIn('quiz', proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_handout_and_notes_pdf(self):
        html = build(DECK, self.root)
        proc = run_script('export.py', html, '--handout', '--paper', 'a4')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        handout = html.with_name('talk-handout.pdf')
        self.assertTrue(handout.exists())
        self.assertEqual(pdf_pages(handout), 3)
        width, height = pdf_size(handout)
        self.assertAlmostEqual(width, 595.28, delta=3)
        self.assertAlmostEqual(height, 841.89, delta=3)
        text = pdf_text(handout)
        self.assertIn('Test source line', text)
        self.assertIn('Quiz source', text)
        first = pdf_text(handout, 1)
        self.assertIn('One clear line.', first)
        self.assertIn('Test source line', first)
        proc = run_script('export.py', html, '--handout', '--paper', 'letter')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        width, height = pdf_size(handout)
        self.assertAlmostEqual(width, 612, delta=3)
        self.assertAlmostEqual(height, 792, delta=3)
        proc = run_script('export.py', html, '--notes')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('contains speaker notes', proc.stdout.lower())
        notes = html.with_name('talk-notes.pdf')
        self.assertTrue(notes.exists())
        self.assertEqual(pdf_pages(notes), MAIN_SLIDES)
        width, height = pdf_size(notes)
        self.assertGreater(width, height)
        self.assertIn('speaker notes', pdf_title(notes).lower())
        page2 = pdf_text(notes, 2)
        self.assertIn('Statement note.', page2)
        self.assertIn('One clear line.', page2)

    def test_pptx_structure_metadata_alt_text_and_notes(self):
        html = build(DECK, self.root, style='bureau')
        proc = run_script('export.py', html, '--pptx', '--backup')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        pptx = html.with_suffix('.pptx')
        self.assertTrue(pptx.exists())
        self.assertIn(str(pptx), proc.stdout)
        with zipfile.ZipFile(pptx) as z:
            names = z.namelist()
            self.assertNotIn('docProps/thumbnail.jpeg', names)
            self.assertFalse(any('printerSettings' in n for n in names))
            parts = {n: z.read(n) for n in names}
        for name, raw in parts.items():
            if name.endswith(('.xml', '.rels')):
                ET.fromstring(raw)
                if not name.startswith(('ppt/slides/', 'ppt/notesSlides/')):
                    low = raw.decode('utf-8', 'ignore').lower()
                    for word in ('python-pptx', 'steve canny', 'microsoft macintosh powerpoint',
                                 '2013-01-27'):
                        self.assertNotIn(word, low, name)
        core = ET.fromstring(parts['docProps/core.xml'])
        dc = '{http://purl.org/dc/elements/1.1/}'
        cp = '{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}'
        self.assertEqual(core.findtext(dc + 'title'), 'Export test')
        self.assertEqual(core.findtext(dc + 'creator'), '')
        self.assertEqual(core.findtext(cp + 'lastModifiedBy'), '')
        self.assertEqual(core.findtext(dc + 'description'), '')
        year = str(time.gmtime().tm_year)
        self.assertTrue(core.findtext('{http://purl.org/dc/terms/}created').startswith(year))
        app = ET.fromstring(parts['docProps/app.xml'])
        e_ns = '{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}'
        self.assertEqual(app.findtext(e_ns + 'Slides'), str(TOTAL_WITH_BACKUP))
        self.assertEqual(app.findtext(e_ns + 'Notes'), str(TOTAL_WITH_BACKUP))
        self.assertEqual(app.findtext(e_ns + 'PresentationFormat'), 'Widescreen')
        self.assertEqual(app.findtext(e_ns + 'Application'), 'slides-kit')
        pres = ET.fromstring(parts['ppt/presentation.xml'])
        p_ns = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
        size = pres.find(p_ns + 'sldSz')
        self.assertEqual((size.get('cx'), size.get('cy')), ('12192000', '6858000'))
        for n in range(1, TOTAL_WITH_BACKUP + 1):
            slide = ET.fromstring(parts[f'ppt/slides/slide{n}.xml'])
            pics = slide.findall('.//' + p_ns + 'pic/' + p_ns + 'nvPicPr/' + p_ns + 'cNvPr')
            self.assertEqual(len(pics), 1)
            self.assertTrue(pics[0].get('descr', '').strip())
            notes = ET.fromstring(parts[f'ppt/notesSlides/notesSlide{n}.xml'])
            a_ns = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
            body = ''.join(t.text or '' for t in notes.findall('.//' + a_ns + 't'))
            if n == 1:
                self.assertIn('Cover note.', body)
                self.assertIn('Export test', pics[0].get('descr'))
        from pptx import Presentation
        pr = Presentation(pptx)
        self.assertEqual(len(pr.slides), TOTAL_WITH_BACKUP)
        self.assertEqual(pr.slide_width, 12192000)
        self.assertEqual(pr.slide_height, 6858000)
        self.assertEqual(pr.core_properties.author or '', '')
        self.assertEqual(pr.core_properties.title, 'Export test')
        self.assertEqual(len(pr.slides[0].shapes), 1)
        self.assertIn('Cover note.', pr.slides[0].notes_slide.notes_text_frame.text)


    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_notes_sizes_and_pagination_ltr_and_rtl(self):
        for name, lang, dirn in (('ltr', 'en', 'ltr'), ('rtl', 'ar', 'rtl')):
            slides = []
            for k, count in enumerate((5, 100, 400), 1):
                tokens = ' '.join(f'm{i:03d}' for i in range(1, count + 1))
                slides.append({'id': f's{k}', 'type': 'statement',
                               'text': f'Slide {k}' if dirn == 'ltr' else 'نص',
                               'notes': tokens})
            deck = {'title': 'Notes sizes', 'lang': lang, 'dir': dirn,
                    'sections': [{'title': 'One', 'slides': slides}]}
            html = build(deck, self.root / name, style='editorial')
            proc = run_script('export.py', html, '--notes')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            pdf = html.with_name('talk-notes.pdf')
            pages = pdf_pages(pdf)
            self.assertGreaterEqual(pages, 4)
            texts = [pdf_text(pdf, page) for page in range(1, pages + 1)]
            all_text = ' '.join(texts)
            for i in range(1, 401):
                self.assertIn(f'm{i:03d}', all_text, f'{name} lost m{i:03d}')
            if dirn == 'ltr':
                slide_pages = [t for t in texts if 'Slide 3' in t]
            else:
                slide_pages = [t for t in texts if 'الشريحة' in t and '٣' in t]
            self.assertGreaterEqual(len(slide_pages), 2, name)
            bbox = subprocess.check_output(
                ['pdftotext', '-bbox', '-f', '3', '-l', '3', str(pdf), '-'], text=True)
            import re
            match = re.search(r'<word[^>]*yMin="([0-9.]+)"[^>]*yMax="([0-9.]+)"[^>]*>m001</word>',
                              bbox)
            self.assertTrue(match, bbox[:200])
            self.assertGreater(float(match.group(2)) - float(match.group(1)), 12)

    def test_shots_only_stale_and_safe_names(self):
        html = build(DECK, self.root)
        out = self.root / 'shots'
        out.mkdir()
        (out / '99-gone.png').write_bytes(b'old')
        (out / 'sheet-9.png').write_bytes(b'old')
        (out / 'keep.png').write_bytes(b'mine')
        (out / '01-cover.png').write_bytes(b'old cover')
        t0 = time.time()
        proc = run_script('shots.py', html, '-o', out, '--only', 'quiz')
        elapsed = time.time() - t0
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertLess(elapsed, 60)
        names = {p.name for p in out.iterdir()}
        self.assertIn('04-quiz.png', names)
        self.assertIn('04-quiz-before.png', names)
        self.assertIn('sheet-1.png', names)
        self.assertIn('01-cover.png', names)
        self.assertIn('keep.png', names)
        self.assertNotIn('99-gone.png', names)
        self.assertNotIn('sheet-9.png', names)
        proc = run_script('shots.py', html, '-o', out, '--only', 'ab')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((out / '02-ab.png').exists())
        self.assertFalse(list(out.glob('*/*.png')))
        proc = run_script('shots.py', html, '-o', out, '--only', '3')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('04-quiz.png', {p.name for p in out.iterdir()})
        proc = run_script('shots.py', html, '-o', out, '--only', 'nope')
        self.assertEqual(proc.returncode, 2)
        self.assertIn('cover', proc.stderr)
        self.assertIn('quiz', proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)

    def test_picker_title_only_fast_with_brand_description(self):
        out = self.root / 'pick'
        t0 = time.time()
        proc = run_script('picker.py', '--title', 'Our budget', '--accent', '#FF0000',
                          '-o', out, timeout=120)
        elapsed = time.time() - t0
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertLess(elapsed, 60)
        self.assertTrue((out / 'styles.png').exists())
        page = (out / 'styles.html').read_text(encoding='utf-8')
        for word in ('Bureau', 'Night Line', 'Editorial', 'Stage', 'Workshop', 'Control Room'):
            self.assertIn(word, page)
        self.assertIn('Dark, glowing lines. Tech, launches, big dim rooms.', page)
        from PIL import Image
        im = Image.open(out / 'styles.png').convert('RGB')
        raw = im.tobytes()
        red = sum(1 for a, g, b in zip(raw[0::3], raw[1::3], raw[2::3])
                  if a > 230 and g < 40 and b < 40)
        self.assertGreater(red, 50)

    def test_picker_draft_and_rtl(self):
        draft = {
            'title': 'First draft', 'subtitle': 'Early idea', 'accent': '#0A6E5C',
            'sections': [{'title': 'Start', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'one', 'type': 'points', 'title': 'Two points',
                 'items': [{'icon': 'eye', 'head': 'See', 'text': 'First.'},
                           {'icon': 'check', 'head': 'Keep', 'text': 'Second.'}]},
            ]}],
        }
        out = self.root / 'pick-draft'
        deck_folder = self._deck_folder(draft)
        proc = run_script('picker.py', deck_folder, '--styles', 'bureau', 'stage',
                          '-o', out, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((out / 'styles.png').exists())
        arabic = KIT / 'tests' / 'decks' / 'arabic'
        if arabic.exists():
            out2 = self.root / 'pick-rtl'
            t0 = time.time()
            proc = run_script('picker.py', arabic, '-o', out2, timeout=180)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertLess(time.time() - t0, 60)
            self.assertTrue((out2 / 'styles.png').exists())
            self.assertTrue((out2 / 'styles.html').exists())

    def _deck_folder(self, deck):
        folder = self.root / 'draft'
        folder.mkdir(exist_ok=True)
        (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
        return folder


# Every existing browser check stays in the full run. The quick run uses one small
# sample: each output kind once, LTR and RTL, in two styles.
for _test_name in [name for name in vars(ExportTests) if name.startswith('test_')]:
    getattr(ExportTests, _test_name)._slow = True


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class ExportQuickSampleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_quick_sample_each_output_kind_ltr_rtl_two_styles(self):
        sample = {
            'title': 'Export sample', 'subtitle': 'A small deck',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
                {'id': 'end', 'type': 'statement', 'text': 'One clear line.',
                 'source': 'Sample source', 'notes': 'Statement note.'},
            ]}],
        }
        html = build(sample, self.root / 'ltr', style='bureau')
        for flag, suffix in (('--pdf', '.pdf'), ('--pptx', '.pptx')):
            with self.subTest(flag=flag):
                proc = run_script('export.py', html, flag, timeout=300)
                message = f'{flag}: {proc.stdout}\n{proc.stderr}'
                self.assertEqual(proc.returncode, 0, message)
                self.assertNotIn('still differs', proc.stderr.lower(), message)
                self.assertNotIn('Traceback', proc.stderr, message)
                self.assertTrue(html.with_suffix(suffix).exists(), message)
        with self.subTest(flag='--png'):
            proc = run_script('export.py', html, '--png', timeout=300)
            message = f'--png: {proc.stdout}\n{proc.stderr}'
            self.assertEqual(proc.returncode, 0, message)
            self.assertNotIn('still differs', proc.stderr.lower(), message)
            self.assertNotIn('Traceback', proc.stderr, message)
            pictures = list(html.with_name('talk-pictures').glob('*.png'))
            self.assertEqual(len(pictures), 2, message)

        rtl = {
            'title': 'كيف نبني', 'subtitle': 'خطة', 'lang': 'ar', 'dir': 'rtl',
            'sections': [{'title': 'أول', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة خاصة'},
                {'id': 'end', 'type': 'statement', 'text': 'مصر',
                 'source': 'مصدر', 'notes': 'جملة أخرى'},
            ]}],
        }
        html2 = build(rtl, self.root / 'rtl', style='workshop')
        for flag, suffix in (('--handout', '-handout.pdf'), ('--notes', '-notes.pdf')):
            with self.subTest(flag=flag, rtl=True):
                proc = run_script('export.py', html2, flag, timeout=300)
                message = f'{flag}: {proc.stdout}\n{proc.stderr}'
                self.assertEqual(proc.returncode, 0, message)
                self.assertNotIn('still differs', proc.stderr.lower(), message)
                self.assertNotIn('Traceback', proc.stderr, message)
                self.assertTrue(html2.with_name('talk' + suffix).exists(), message)


GOOD_DECKS = [
    KIT / 'examples' / 'borrow-shop',
    KIT / 'examples' / 'one-line-or-three',
    KIT / 'examples' / 'water-week',
    KIT / 'tests' / 'stress',
    KIT / 'tests' / 'decks' / 'arabic',
]
STYLE_NAMES = sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css'))


@unittest.skipUnless(HAS_BROWSER and HAS_POPPLER, 'Playwright or poppler-utils not installed')
class ExportFinalGoodTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _check(self, folder, style):
        html = build_folder(folder, self.root, style)
        for flag in ('--pdf', '--handout', '--notes'):
            with self.subTest(deck=folder.name, style=style, mode=flag):
                proc = run_script('export.py', html, flag, timeout=300)
                message = f'{folder.name} {style} {flag}: {proc.stdout}\n{proc.stderr}'
                self.assertEqual(proc.returncode, 0, message)
                self.assertNotIn('still differs', proc.stderr.lower(), message)
                self.assertNotIn('Traceback', proc.stderr, message)


def _make_good_test(folder, style):
    def method(self):
        self._check(folder, style)
    method.__name__ = ('test_good_' + folder.name.replace('-', '_')
                       + '_' + style.replace('-', '_'))
    method._slow = True
    return method.__name__, method


for _folder in GOOD_DECKS:
    for _style in STYLE_NAMES:
        _name, _fn = _make_good_test(_folder, _style)
        setattr(ExportFinalGoodTests, _name, _fn)


@unittest.skipUnless(HAS_BROWSER and HAS_POPPLER, 'Playwright or poppler-utils not installed')
class ExportFinalFaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _check(self, css, expected):
        html = build(FAULT_DECK, self.root, files={'custom.css': css})
        for flag, suffix in (('--pdf', '.pdf'), ('--handout', '-handout.pdf'),
                             ('--notes', '-notes.pdf')):
            with self.subTest(mode=flag):
                out = html.with_name('talk' + suffix)
                if out.exists():
                    out.unlink()
                proc = run_script('export.py', html, flag, timeout=180)
                message = f'{flag}: {proc.stdout}\n{proc.stderr}'
                self.assertEqual(proc.returncode, 1, message)
                self.assertIn('still differs', proc.stderr.lower(), message)
                self.assertIn(expected, proc.stderr, message)
                self.assertNotIn('Traceback', proc.stderr, message)


def _make_fault_test(fault):
    def method(self):
        self._check(FAULT_CSS[fault], FAULT_NAMES[fault])
    method.__name__ = 'test_fault_' + fault
    method._slow = True
    return method.__name__, method


for _fault in FAULT_CSS:
    _name, _fn = _make_fault_test(_fault)
    setattr(ExportFinalFaultTests, _name, _fn)

def _diff(png_bytes, page_path):
    import io
    from PIL import Image, ImageChops
    a = Image.open(io.BytesIO(png_bytes)).convert('RGB').resize((480, 270), Image.BILINEAR)
    b = Image.open(page_path).convert('RGB').resize((480, 270), Image.BILINEAR)
    d = ImageChops.difference(a, b)
    r, g, bl = d.split()
    big = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = big.histogram()
    total = big.size[0] * big.size[1]
    return sum(hist[33:]) / total, sum(i * n for i, n in enumerate(hist)) / total


if __name__ == '__main__':
    unittest.main()
