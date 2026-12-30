"""Unit checks for print document fixes: style class, fallback alt text, cleanup."""
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / 'scripts'))

import export  # noqa: E402


class PrintDocumentTests(unittest.TestCase):
    def test_html_document_keeps_style_class_language_and_controls(self):
        data = {
            'styles': '',
            'lang': 'ar',
            'dir': 'rtl',
            'stage_class': 'style-control-room',
            'clock_display': 'block',
            'break_display': 'block',
        }
        doc = export.html_document(data, 'عنوان', '<p>نص</p>', '')
        self.assertIn('class="export-pages style-control-room"', doc)
        self.assertIn('lang="ar" dir="rtl"', doc)
        self.assertIn('<title>عنوان</title>', doc)
        self.assertIn('#stage.export-pages .slide .cd{display:block!important}', doc)
        self.assertIn('#stage.export-pages .slide.t-break .bbtns button'
                      '{display:block!important}', doc)

    def test_slide_document_uses_style_class_on_stage(self):
        data = {
            'styles': '',
            'lang': 'en',
            'dir': 'ltr',
            'stage_class': 'style-workshop',
            'clock_display': 'grid',
            'title': 'A talk',
            'body_defs': [],
            'stage_defs': [],
        }
        item = {'i': 0, 'id': 'cover', 'kind': 'after', 'html': '<section>Hi</section>',
                'png': b'png', 'desc': 'Hi'}
        doc = export.slide_document(data, [item], set())
        self.assertIn('<div id="stage" class="export-pages style-workshop">', doc)

    def test_fallback_picture_alt_has_escaped_words(self):
        item = {'i': 1, 'id': 'ab', 'kind': 'after', 'png': b'png',
                'desc': 'One clear line & "more".'}
        body = export.slide_body(item, True)
        self.assertIn('alt="One clear line &amp; &quot;more&quot;."', body)
        self.assertIn('data:image/png;base64,cG5n', body)

    def test_discard_pdf_removes_target_and_ignores_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'talk.pdf'
            target.write_bytes(b'wrong')
            export.discard_pdf(target)
            self.assertFalse(target.exists())
            export.discard_pdf(target)


if __name__ == '__main__':
    unittest.main()
