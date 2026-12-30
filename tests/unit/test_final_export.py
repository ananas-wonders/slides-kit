"""Unit checks for the final export fixes: print documents keep the slide layout,
and a picture fallback names the slides and says their text cannot be copied."""
import re
import sys
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / 'scripts'))

import export  # noqa: E402


def print_data():
    return {
        'styles': '',
        'lang': 'en',
        'dir': 'ltr',
        'title': 'A talk',
        'stage_class': 'style-control-room',
        'clock_display': 'grid',
        'break_display': 'grid',
        'body_defs': [],
        'stage_defs': [],
    }


def print_item():
    return {
        'i': 0, 'id': 'vote', 'kind': 'after', 'number': 1,
        'html': '<section class="page"><div class="slide t-vote"></div></section>',
        'png': b'png', 'desc': 'A vote', 'source': '', 'notes': '',
    }


def slide_display_rules(markup):
    """Return the CSS rules that set a display on a .slide box itself."""
    found = []
    for selector, body in re.findall(r'([^{}]+)\{([^{}]*)\}', markup):
        parts = [p.strip() for p in selector.split(',')]
        if any(re.search(r'\.slide$', p) for p in parts) and re.search(r'(?<![-\w])display\s*:', body):
            found.append((selector.strip(), body.strip()))
    return found


class PrintDocumentDisplayTests(unittest.TestCase):
    def test_print_documents_never_force_slide_display_block(self):
        item = print_item()
        docs = {
            'base': export.BASE_PRINT_CSS,
            'slides': export.SLIDE_PRINT_CSS,
            'handout': export.page_sheet(print_data(), [item], set(), 'a4'),
            'notes': export.notes_sheet(print_data(), [item], set(), 'a4'),
        }
        for name, doc in docs.items():
            with self.subTest(document=name):
                for selector, body in slide_display_rules(doc):
                    self.assertRegex(body, r'display\s*:\s*none', (selector, body))

    def test_export_stage_keeps_style_slide_class(self):
        data = print_data()
        doc = export.slide_document(data, [print_item()], set())
        self.assertIn('class="export-pages style-control-room"', doc)
        self.assertNotIn('#stage.export-pages .slide{display:block', doc)

    def test_print_page_and_counter_rules_keep_layout(self):
        self.assertIn('contain:size', export.SLIDE_PRINT_CSS)
        self.assertIn('#stage.export-pages .t-vote .tal button', export.BASE_PRINT_CSS)
        engine = (KIT / 'engine' / 'css' / '50-print.css').read_text(encoding='utf-8')
        self.assertIn('#stage .t-vote .tal button', engine)


class FallbackMessageTests(unittest.TestCase):
    def test_message_names_slides_and_explains_lost_text(self):
        items = [
            {'id': 'vote', 'kind': 'after', 'i': 0},
            {'id': 'quiz', 'kind': 'after', 'i': 1},
            {'id': 'quiz', 'kind': 'before', 'i': 1},
        ]
        message = export.fallback_message(items, {0, 1, 2})
        self.assertIn('vote', message)
        self.assertIn('quiz', message)
        self.assertIn('quiz (before)', message)
        self.assertEqual(message.count('quiz (before)'), 1)
        self.assertIn('pictures in the PDF', message)
        self.assertIn('cannot be selected or copied', message)


if __name__ == '__main__':
    unittest.main()
