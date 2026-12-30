"""Fix-round unit tests for share: GIF stripping, image errors, words and print CSS."""
import base64
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from kit import images, reader  # noqa: E402
from kit.errors import KitError  # noqa: E402

GIF = base64.b64decode(
    'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
COMMENT = b'\x21\xfe\x11GIFCOMMENT_SECRET\x00'
LOOP = b'\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00'
APP = b'\x21\xff\x07FOOAPPX\x01y\x00'


def marked_gif():
    flags = GIF[10]
    palette = 3 * (2 ** ((flags & 7) + 1)) if flags & 0x80 else 0
    head = GIF[:13 + palette]
    return head + LOOP + COMMENT + APP + GIF[13 + palette:] + b'TRAILING'


def write_folder(folder, deck, facts=None, files=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False),
                                      encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts or {}, ensure_ascii=False),
                                       encoding='utf-8')
    for name, content in (files or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')


class GifAndImageErrorTests(unittest.TestCase):
    def test_clean_image_strips_gif_comment_and_app_blocks(self):
        data = marked_gif()
        clean, changed = reader.clean_image(data, 'gif')
        self.assertTrue(changed)
        self.assertNotIn(b'GIFCOMMENT_SECRET', clean)
        self.assertNotIn(b'FOOAPPX', clean)
        self.assertNotIn(b'TRAILING', clean)
        self.assertIn(b'NETSCAPE2.0', clean)
        self.assertIn(b'\x21\xf9', clean)
        again, changed_again = reader.clean_image(clean, 'gif')
        self.assertFalse(changed_again)
        self.assertEqual(again, clean)

    def test_share_without_pillow_strips_gif_and_reports_only_real_removal(self):
        deck = {'title': 'GIF deck', 'style': 'bureau', 'sections': [{
            'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'pic', 'type': 'picture', 'title': 'Pic',
                 'image': 'images/pic.gif', 'image_alt': 'A dot'},
            ]}]}
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-share-') as d:
            folder = Path(d) / 'deck'
            write_folder(folder, deck, files={'images/pic.gif': marked_gif()})
            with mock.patch.object(images, 'HAVE_PILLOW', False), \
                    mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(folder)
            text = out.read_text(encoding='utf-8')
            m = re.search(r'data:image/gif;base64,([A-Za-z0-9+/=]+)', text)
            self.assertIsNotNone(m)
            raw = base64.b64decode(m.group(1))
            self.assertNotIn(b'GIFCOMMENT_SECRET', raw)
            self.assertNotIn(b'FOOAPPX', raw)
            self.assertIn(b'NETSCAPE2.0', raw)
            self.assertIn('hidden photo data from 1 photo', report)

            clean_deck = Path(d) / 'clean'
            write_folder(clean_deck, deck, files={
                'images/pic.gif': GIF[:19] + LOOP + GIF[19:]})
            with mock.patch.object(images, 'HAVE_PILLOW', False), \
                    mock.patch.object(reader, 'font_css', return_value=''):
                _, report2 = reader.share(clean_deck)
            self.assertNotIn('hidden photo data', report2)

    def test_unreadable_images_have_plain_messages(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-img-') as d:
            root = Path(d)
            bad = root / 'text.jpg'
            bad.write_bytes(b'this is not an image')
            with self.assertRaises(KitError) as caught:
                images.load(bad)
            text = str(caught.exception)
            self.assertIn('not a valid image', text.lower())
            self.assertNotIn('BytesIO', text)
            self.assertNotRegex(text.replace(d, ''), r'0x[0-9a-fA-F]+')
            self.assertNotIn('pillow-heif', text.lower())
            self.assertIn('jpeg or png', text.lower())
            heic = root / 'photo.heic'
            heic.write_bytes(b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic')
            with self.assertRaises(KitError) as caught:
                images.load(heic)
            text = str(caught.exception).lower()
            self.assertIn('jpeg or png', text)
            self.assertNotIn('pillow-heif', text.lower())
            self.assertNotIn('0x', text.replace(d.lower(), ''))
            self.assertNotRegex(text, r'object at')


class ReadingCopyUnitTests(unittest.TestCase):
    def test_reading_copy_words_quote_heading_toc_digits_and_fonts(self):
        deck = {
            'title': 'عنوان', 'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
            'style': 'bureau',
            'words': {
                'readCopy': 'نسخة', 'readContents': 'فهرس',
                'readShowSlides': 'عرض', 'readPage': 'صفحة',
                'readChartData': 'رسم',
                'readNotes': 'ملاحظات', 'readBackup': 'احتياطي',
                'readHandout': 'مذكرة', 'readAnswer': 'إجابة',
                'readVotes': 'أصوات', 'readLabel': 'تسمية', 'readValue': 'قيمة',
                'readSeries': 'سلسلة', 'readTotal': 'مجموع',
                'readTarget': 'هدف', 'readMarker': 'علامة',
                'readX': 'س', 'readSlides': 'شرائح',
            },
            'sections': [
                {'title': 'الأول', 'slides': [
                    {'id': 'cover', 'type': 'cover'},
                    {'id': 'q', 'type': 'quote', 'text': 'اقتباس خاص ٣',
                     'who': 'كاتب'},
                    {'id': 'c', 'type': 'chart', 'title': 'جدول',
                     'data': [{'label': 'أ', 'value': 12},
                              {'label': 'ب', 'value': 8}]},
                ]},
                {'title': 'الثاني', 'slides': [
                    {'id': 'end', 'type': 'statement', 'text': 'نهاية'},
                ]},
            ],
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-read-') as d:
            folder = Path(d) / 'deck'
            write_folder(folder, deck)
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(folder)
            text = out.read_text(encoding='utf-8')
            for value in ('نسخة', 'فهرس', 'عرض', 'صفحة', 'رسم',
                          'ملاحظات', 'احتياطي', 'تسمية', 'قيمة', 'سلسلة',
                          'مجموع', 'هدف', 'علامة', 'شرائح'):
                self.assertIn(value, text)
            self.assertIn('١.', text)
            self.assertIn('٢.', text)
            self.assertIn('اقتباس خاص ٣', text)
            self.assertNotIn('>Quote<', text)
            self.assertIn('<caption>جدول</caption>', text)
            self.assertIn('Kit Sans Arabic', text)
            self.assertNotIn('IBM Plex Sans Arabic', text)

    def test_fallback_repeats_own_labels_and_hides_raw_values(self):
        deck = {
            'title': 'Labels', 'style': 'bureau', 'lang': 'en', 'locale': 'en-US',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'bar', 'type': 'chart', 'title': 'Bar', 'unit': 'min',
                 'data': [{'label': 'A', 'value': 27.4, 'show': '27'},
                          {'label': 'B', 'value': '{{f}}'}]},
                {'id': 'stack', 'type': 'chart', 'title': 'Stack', 'stack': True,
                 'unit': 'min', 'keys': ['X', 'Y'],
                 'data': [{'label': 'Mon', 'values': [12, 8.2], 'show': '20'}]},
                {'id': 'line', 'type': 'chart', 'title': 'Line',
                 'target': {'value': '{{f}}', 'label': 'Target 8'},
                 'marker': {'x': 2022},
                 'series': [{'name': 'Delay', 'points': [[2022, 20]]}]},
            ]}],
        }
        facts = {'f': {'value': 8.17, 'show': '8'}}
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-read-') as d:
            folder = Path(d) / 'deck'
            write_folder(folder, deck, facts)
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, _ = reader.share(folder)
            text = out.read_text(encoding='utf-8')
            fallback = text.split('<noscript id="read-fallback"')[1]
            fallback = fallback.split('</noscript>')[0]
            self.assertIn('>27 min<', fallback)
            self.assertIn('>8 min<', fallback)
            self.assertIn('>20 min<', fallback)
            self.assertNotIn('8.17', fallback)
            self.assertNotIn('20.2', fallback)
            self.assertIn('Target 8', fallback)
            self.assertIn('Marker: x = 2022', fallback)

    def test_fallback_table_keeps_years_stacked_values_and_units(self):
        deck = {
            'title': 'Tables', 'style': 'bureau', 'lang': 'en', 'locale': 'en-US',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover'},
                {'id': 'bar', 'type': 'chart', 'title': 'Bar', 'unit': ' min',
                 'data': [{'label': 'A', 'value': 27}, {'label': 'B', 'value': 8.17}]},
                {'id': 'stack', 'type': 'chart', 'title': 'Stack', 'stack': True,
                 'keys': ['Morning', 'Evening'],
                 'data': [{'label': 'Mon', 'values': [12, 8]},
                          {'label': 'Tue', 'values': [15, 5]}]},
                {'id': 'line', 'type': 'chart', 'title': 'Line',
                 'series': [{'name': 'Delay',
                             'points': [[2020, 20], [2021, 24], [2023, 27]]}]},
            ]}],
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-read-') as d:
            folder = Path(d) / 'deck'
            write_folder(folder, deck)
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, _ = reader.share(folder)
            text = out.read_text(encoding='utf-8')
            fallback = text.split('<noscript id="read-fallback"')[1].split('</noscript>')[0]
            self.assertIn('27.00 min', fallback)
            self.assertIn('8.17 min', fallback)
            self.assertIn('>12<', fallback)
            self.assertIn('>20<', fallback)
            self.assertNotIn('2,020', fallback)
            self.assertIn('>2020<', fallback)
            self.assertIn('>2023<', fallback)
            self.assertIn('>27<', fallback)
            self.assertNotIn('None', fallback)
            self.assertNotIn('—', fallback)


if __name__ == '__main__':
    unittest.main()
