"""Final export checks: charts, votes, quizzes and number slides stay text in PDFs,
handouts and notes in every style, in English and Arabic."""
import importlib.util
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers  # noqa: E402

KIT = helpers.KIT
SCRIPTS = helpers.SCRIPTS
HAS_BROWSER = (importlib.util.find_spec('playwright') is not None
               and importlib.util.find_spec('PIL') is not None)
HAS_POPPLER = bool(shutil.which('pdftotext'))
PARALLEL = True


def text_deck(lang='en'):
    if lang == 'ar':
        return {
            'title': 'النص يبقى نصا', 'subtitle': 'فحص ملف بي دي إف',
            'event': 'يوم الاختبار', 'names': ['أ ب'], 'lang': 'ar', 'dir': 'rtl',
            'locale': 'ar-EG',
            'sections': [{'title': 'أول', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'ملاحظة الغلاف.'},
                {'id': 'chart-slide', 'type': 'chart', 'title': 'وقت الانتظار عند الشباك',
                 'caption': 'دقائق حسب الشباك',
                 'data': [{'label': 'الشمال', 'value': 12},
                          {'label': 'الجنوب', 'value': 30, 'hi': True}],
                 'say': 'الجنوب هو الأبطأ.', 'source': 'أرقام مخترعة',
                 'notes': 'ملاحظة الرسم.'},
                {'id': 'vote-slide', 'type': 'vote', 'title': 'أي موقع نصلح أولا؟',
                 'options': ['الميناء الشمالي', 'السوق الجنوبي', 'مدرسة الشرق'],
                 'example': [17, 9, 4], 'verdict': 'الميناء الشمالي أولا.',
                 'notes': 'ملاحظة التصويت.'},
                {'id': 'quiz-slide', 'type': 'quiz', 'question': 'أي شباك كان الأبطأ؟',
                 'options': ['الشمال', 'الجنوب'], 'answer': 1,
                 'why': 'الجنوب أخذ وقتا أطول.', 'seconds': 20,
                 'notes': 'ملاحظة السؤال.'},
                {'id': 'ask-slide', 'type': 'number', 'title': 'ما نحتاجه',
                 'number': '9000', 'unit': 'يورو',
                 'text': 'يشتري الرف الأول وبابا أماميا يغلق',
                 'source': 'أرقام مخترعة لهذا الاختبار', 'notes': 'ملاحظة الرقم.'},
                {'id': 'statement-slide', 'type': 'statement',
                 'text': 'شرائح أقل. قرارات أفضل.', 'sub': 'سطر ثان قصير.',
                 'source': 'مصدر الاختبار', 'notes': 'ملاحظة الختام.'},
            ]}],
        }
    return {
        'title': 'Text stays text', 'subtitle': 'A PDF check', 'event': 'Test day',
        'names': ['A B'], 'lang': 'en',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
            {'id': 'chart-slide', 'type': 'chart', 'title': 'Waiting by counter',
             'caption': 'Minutes by counter',
             'data': [{'label': 'North', 'value': 12},
                      {'label': 'South', 'value': 30, 'hi': True}],
             'say': 'South is slowest.', 'source': 'Invented numbers',
             'notes': 'Chart note.'},
            {'id': 'vote-slide', 'type': 'vote', 'title': 'Which site to fix first?',
             'options': ['North harbour', 'South market', 'East school'],
             'example': [17, 9, 4], 'verdict': 'North harbour comes first.',
             'notes': 'Vote note.'},
            {'id': 'quiz-slide', 'type': 'quiz', 'question': 'Which counter was slowest?',
             'options': ['North', 'South'], 'answer': 1,
             'why': 'South took the longest.', 'seconds': 20, 'notes': 'Quiz note.'},
            {'id': 'ask-slide', 'type': 'number', 'title': 'What we need',
             'number': '9000', 'unit': 'euros',
             'text': 'buys the first shelf and a front door that locks',
             'source': 'Invented for this test', 'notes': 'Number note.'},
            {'id': 'statement-slide', 'type': 'statement',
             'text': 'Fewer slides. Better decisions.', 'sub': 'A short second line.',
             'source': 'Test source', 'notes': 'Statement note.'},
        ]}],
    }


PAGES = {
    'en': {
        2: ('Waiting by counter', 'South', 'South is slowest.'),
        3: ('Which site to fix first?', 'North harbour', 'North harbour comes first.'),
        4: ('Which counter was slowest?', 'South took the longest.'),
        5: ('What we need', '9000', 'euros'),
        6: ('Fewer slides', 'Test source'),
    },
    'ar': {
        2: ('الجنوب',),
        3: (),
        4: (),
        5: (),
        6: (),
    },
}


def squash(text):
    return ''.join(text.split())


def has_arabic_letters(text):
    return any('\u0621' <= ch <= '\u064a' for ch in text)


def run_export(html, *flags):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / 'export.py'), str(html), *flags],
        capture_output=True, text=True, timeout=300)


def page_text(pdf, page):
    out = subprocess.check_output(
        ['pdftotext', '-f', str(page), '-l', str(page), str(pdf), '-'], text=True)
    return out


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class ExportTextTests(unittest.TestCase):
    def check_styles(self, styles, lang='en'):
        deck = text_deck(lang)
        for style in styles:
            with self.subTest(style=style, lang=lang):
                with helpers.built(deck, style=style) as html:
                    proc = run_export(html, '--pdf')
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertNotIn('Print did not match', proc.stderr)
                    pdf = html.with_suffix('.pdf')
                    self.assertTrue(pdf.exists())
                    if not HAS_POPPLER:
                        continue
                    for page, needles in PAGES[lang].items():
                        text = squash(page_text(pdf, page))
                        lowered = text.lower()
                        for needle in needles:
                            self.assertIn(squash(needle).lower(), lowered,
                                          (style, page, needle))
                        if lang == 'ar':
                            # pdftotext moves some Arabic letters; require real text.
                            self.assertGreater(len(text), 12, (style, page))
                            self.assertTrue(has_arabic_letters(text), (style, page))

    def test_text_pages_in_bureau_control_room_and_editorial(self):
        self.check_styles(('bureau', 'control-room', 'editorial'))

    def test_text_pages_in_stage_workshop_and_night_line(self):
        self.check_styles(('stage', 'workshop', 'night-line'))

    def test_rtl_text_pages_in_bureau_control_room_and_stage(self):
        self.check_styles(('bureau', 'control-room', 'stage'), lang='ar')

    def test_rtl_text_pages_in_editorial_workshop_and_night_line(self):
        self.check_styles(('editorial', 'workshop', 'night-line'), lang='ar')

    @unittest.skipUnless(HAS_POPPLER, 'poppler-utils not installed')
    def test_handout_and_notes_keep_text_in_control_room(self):
        deck = text_deck()
        with helpers.built(deck, style='control-room') as html:
            for flag, suffix in (('--handout', '-handout.pdf'),
                                 ('--notes', '-notes.pdf')):
                with self.subTest(mode=flag):
                    proc = run_export(html, flag)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertNotIn('Print did not match', proc.stderr)
                    pdf = html.with_name('deck' + suffix)
                    self.assertTrue(pdf.exists())
                    text = squash(subprocess.check_output(
                        ['pdftotext', str(pdf), '-'], text=True))
                    for needle in ('Which site to fix first?', 'South took the longest.',
                                   'North harbour comes first.'):
                        self.assertIn(squash(needle), text)

    def test_vote_drawings_keep_their_place_when_counters_are_hidden(self):
        deck = {
            'title': 'Hidden counter row', 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Cover note.'},
                {'id': 'art-vote', 'type': 'vote', 'title': 'Which queue?',
                 'options': [{'head': 'Three lines', 'art': 'threeLines'},
                             {'head': 'One shared line', 'art': 'oneLine'}],
                 'example': [14, 6],
                 'verdict': 'Most people pick three lines.',
                 'notes': 'Count the hands.'},
            ]}],
        }
        for style in ('night-line', 'control-room'):
            with self.subTest(style=style):
                with helpers.built(deck, style=style) as html:
                    for flag in ('--pdf', '--handout', '--notes'):
                        with self.subTest(flag=flag):
                            proc = run_export(html, flag)
                            self.assertEqual(proc.returncode, 0,
                                             proc.stdout + proc.stderr)
                            self.assertNotIn('Print did not match', proc.stderr)
                            self.assertNotIn('still differs', proc.stderr.lower())


if __name__ == '__main__':
    unittest.main()
