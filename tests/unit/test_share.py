"""Unit tests for the share lane: clean data, report, fallback HTML and decoding."""
import base64
import binascii
import contextlib
import html
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import zlib
from pathlib import Path
from unittest import mock

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from kit import reader  # noqa: E402

PRIVATE = [
    'PRIV_NOTE_COVER', 'PRIV_NOTE_POINTS', 'PRIV_NOTE_CHART', 'PRIV_NOTE_EXPLORE',
    'PRIV_NOTE_QUIZ', 'PRIV_NOTE_VOTE', 'PRIV_NOTE_CUSTOM', 'PRIV_NOTE_THANKS',
    'PRIV_QA_Q', 'PRIV_QA_A', 'PRIV_HANDOVER_ONE', 'PRIV_HANDOVER_TWO',
    'PRIV_BACKUP_NOTE', 'PRIV_FACT_SOURCE', 'PRIV_FACT_URL', 'PRIV_FACT_CLAIM',
    'PRIV_FACT_DATE', 'PRIV_FACT_X', 'PRIV_FACT_ID', 'PRIV_UNUSED_SHOW',
    'PRIV_UNUSED_SOURCE', 'PRIV_UNUSED_STATUS', 'PRIV_X_DECK', 'PRIV_X_SEC',
    'PRIV_X_SLIDE', 'PRIV_X_NESTED', 'PRIV_X_ITEM', 'PRIV_HTML_COMMENT',
    'PRIV_JS_COMMENT', 'PRIV_JS_BLOCK', 'PRIV_CSS_COMMENT', 'PRIV_PHOTO_TEXT',
    'PRIV_LINT', 'PRIV_FILE_PATH_HINT',
]


def _png_with_text(word):
    """A 1x1 PNG with a tEXt chunk holding word."""
    raw = base64.b64decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA'
        'hKmMIQAAAABJRU5ErkJggg==')
    data = b'Comment\x00' + word.encode()
    chunk = struct.pack('>I', len(data)) + b'tEXt' + data
    chunk += struct.pack('>I', binascii.crc32(b'tEXt' + data) & 0xffffffff)
    return raw[:33] + chunk + raw[33:]


def planted_folder(root):
    deck = {
        'title': 'Planted talk',
        'subtitle': 'Visible subtitle',
        'event': 'Team day',
        'names': ['Alex Morgan', 'Sam Okafor'],
        'style': 'bureau',
        'lang': 'en',
        'minutes': 10,
        'notes_style': 'script',
        'short_minutes': 7,
        'x_deck': 'PRIV_X_DECK',
        'qa': [{'q': 'PRIV_QA_Q', 'a': 'PRIV_QA_A'}],
        'sections': [
            {'title': 'First part', 'speaker': 'Alex Morgan', 'short': 'One',
             'handover_line': 'PRIV_HANDOVER_ONE', 'handover': 'PRIV_HANDOVER_TWO',
             'minutes': 4, 'x_sec': 'PRIV_X_SEC',
             'slides': [
                 {'id': 'cover', 'type': 'cover', 'title': 'Planted talk',
                  'right': '5 minutes', 'notes': 'PRIV_NOTE_COVER',
                  'optional': True, 'pace': 800, 'lint_ok': ['PRIV_LINT'],
                  'x_slide': 'PRIV_X_SLIDE', 'x_nested': {'x_in': 'PRIV_X_NESTED'},
                  'source': 'Visible source line'},
                 {'id': 'points', 'type': 'points', 'title': 'Points about {{PRIV_FACT_ID}}',
                  'notes': 'PRIV_NOTE_POINTS', 'source': 'Visible points source',
                  'items': [{'icon': 'clock', 'head': 'Head {{PRIV_FACT_ID}}',
                             'text': 'Body text', 'x_item': 'PRIV_X_ITEM'},
                            {'icon': 'users', 'head': 'Second', 'text': 'More'}]},
                 {'id': 'chart', 'type': 'chart', 'title': 'Chart {{PRIV_FACT_ID}}',
                  'caption': 'Caption', 'notes': 'PRIV_NOTE_CHART',
                  'data': [{'label': 'Alpha', 'value': 10, 'hi': True},
                           {'label': 'Beta', 'value': 20}],
                  'say': 'Chart say'},
                 {'id': 'explore', 'type': 'explore', 'title': 'Explore',
                  'caption': 'Cap', 'notes': 'PRIV_NOTE_EXPLORE',
                  'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 1, 'end': 5,
                        'step': 1},
                  'series': [{'name': 'Line', 'points': [[0, 0], [10, 10]], 'hi': True}],
                  'say': 'At {x} the line is {a}.'},
                 {'id': 'quiz', 'type': 'quiz', 'question': 'Which?',
                  'options': ['One', 'Two'], 'answer': 0, 'why': 'Because',
                  'seconds': 10, 'notes': 'PRIV_NOTE_QUIZ'},
                 {'id': 'vote', 'type': 'vote', 'title': 'Vote', 'options': ['A', 'B'],
                  'example': [3, 1], 'verdict': 'Verdict one',
                  'notes': 'PRIV_NOTE_VOTE'},
                 {'id': 'vote2', 'type': 'vote', 'title': 'Vote no example',
                  'options': ['C', 'D'], 'verdict': 'Verdict two'},
                 {'id': 'custom', 'type': 'custom', 'title': 'Custom',
                  'html': '<p>Visible custom</p><!-- PRIV_HTML_COMMENT -->',
                  'notes': 'PRIV_NOTE_CUSTOM'},
                 {'id': 'pic', 'type': 'picture', 'title': 'Pic', 'art': 'photo',
                  'say': 'Pic say', 'image': 'images/photo.png', 'image_alt': 'Pic alt'},
                 {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks',
                  'text': 'Write to hello@example.org or https://example.org/x',
                  'notes': 'PRIV_NOTE_THANKS', 'source': 'Visible thanks source'},
             ]},
            {'title': 'Second part', 'speaker': 'Sam Okafor',
             'slides': [{'id': 'last', 'type': 'statement', 'text': 'Last slide'}]},
        ],
        'backup': [{'id': 'b1', 'type': 'statement', 'text': 'BACKUP_VISIBLE',
                    'notes': 'PRIV_BACKUP_NOTE'}],
        'x_extra': 'PRIV_X_DECK',
    }
    facts = {
        'PRIV_FACT_ID': {'value': 43, 'show': '43%', 'source': 'PRIV_FACT_SOURCE',
                         'url': 'https://example.org/' + 'PRIV_FACT_URL',
                         'status': 'checked', 'claim': 'PRIV_FACT_CLAIM',
                         'date': 'PRIV_FACT_DATE', 'x_fact': 'PRIV_FACT_X'},
        'unused': {'value': 99, 'show': 'PRIV_UNUSED_SHOW',
                   'source': 'PRIV_UNUSED_SOURCE', 'status': 'PRIV_UNUSED_STATUS'},
    }
    custom_js = (
        '// PRIV_JS_COMMENT ' + 'PRIV_FILE_PATH_HINT' + '\n'
        '/* PRIV_JS_BLOCK */\n'
        'KIT_ART.photo = (w, h) => "<img src=\\"images/photo.png\\" width=\\"" + w + '
        '\\" height=\\"" + h + "\\" alt=\\"A photo\\">";\n'
        'KIT_PARTS.tap = (s, el) => ({ reset() {} });\n'
    )
    custom_css = (
        '/* PRIV_CSS_COMMENT */\n'
        '.marked { color: #123456; }\n'
        '.photo { background: url(images/photo.png); }\n'
    )
    folder = Path(root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
    (folder / 'custom.js').write_text(custom_js, encoding='utf-8')
    (folder / 'custom.css').write_text(custom_css, encoding='utf-8')
    (folder / 'images').mkdir(exist_ok=True)
    (folder / 'images' / 'photo.png').write_bytes(_png_with_text('PRIV_PHOTO_TEXT'))
    return folder


def decoded_variants(text):
    yield text
    unescaped = html.unescape(text)
    yield unescaped
    yield urllib.parse.unquote(unescaped)

    def u(m):
        return chr(int(m.group(1), 16))

    expanded = re.sub(r'\\u([0-9a-fA-F]{4})', u, text)
    yield expanded
    yield re.sub(r'\\x([0-9a-fA-F]{2})', u, expanded)
    for m in re.finditer(r'base64,([A-Za-z0-9+/=\s]+)', text):
        try:
            yield base64.b64decode(re.sub(r'\s+', '', m.group(1))).decode(
                'utf-8', 'ignore')
        except (binascii.Error, ValueError):
            pass


def share_data(html_text):
    m = re.search(r'<script type="application/json" id="share-data">(.*?)</script>',
                  html_text, re.S)
    assert m, 'share-data block missing'
    return json.loads(m.group(1))


class ShareTests(unittest.TestCase):
    @contextlib.contextmanager
    def build(self, **opts):
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-') as d:
            folder = planted_folder(Path(d) / 'my-deck')
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(folder, **opts)
            yield folder, out, out.read_text(encoding='utf-8'), report

    def test_private_fields_are_left_out_even_decoded(self):
        with self.build() as (folder, out, text, report):
            all_text = '\n'.join(decoded_variants(text))
            for word in PRIVATE:
                self.assertNotIn(word, all_text, f'{word} leaked into the share file')
            self.assertNotIn('images/photo.png', all_text)
            self.assertNotIn('/home/', all_text)
            self.assertIn('Visible source line', text)
            self.assertIn('Visible thanks source', text)
            self.assertIn('hello@example.org', text)
            self.assertNotIn('BACKUP_VISIBLE', text)
            data = share_data(text)
            deck = data['deck']
            self.assertEqual(deck['names'], ['Alex Morgan', 'Sam Okafor'])
            self.assertNotIn('qa', deck)
            self.assertNotIn('minutes', deck)
            self.assertNotIn('handover_line', deck['sections'][0])
            self.assertNotIn('handover', deck['sections'][0])
            slide = deck['sections'][0]['slides'][0]
            for key in ('notes', 'optional', 'pace', 'lint_ok', 'x_slide'):
                self.assertNotIn(key, slide)
            self.assertNotIn('x_deck', json.dumps(deck))
            self.assertEqual(set(data['facts']), {'f1'})
            self.assertEqual(set(data['facts']['f1']), {'value', 'show'})
            self.assertNotIn('PRIV_', json.dumps(data['custom_js']))
            self.assertNotIn('PRIV_', json.dumps(data['custom_css']))
            self.assertNotIn('images/photo.png', text)
            self.assertTrue(re.search(r'data:image/png;base64,', text))
            self.assertIn('data:image/png;base64,', data['custom_js'])
            self.assertNotIn('PRIV_HTML_COMMENT', text)
            self.assertIn('Visible custom', text)

    def test_report_plain_words(self):
        with self.build() as (folder, out, text, report):
            self.assertIn('Left out:', report)
            self.assertIn('Speaker notes on 8 slides', report)
            self.assertIn('1 question and answer (qa)', report)
            self.assertIn('handover lines', report)
            self.assertIn('unused fact', report)
            self.assertIn('hidden photo data from 1 photo', report)
            self.assertIn('Names on the cover: Alex Morgan, Sam Okafor', report)
            self.assertIn('1 slide shows an email address', report)
            self.assertIn('1 slide shows a web address', report)
            self.assertNotIn('PRIV_', report)

    def test_fallback_reads_without_javascript(self):
        with self.build() as (folder, out, text, report):
            self.assertIn('<noscript>', text)
            m = re.search(r'<noscript[^>]*>(<div class="read-fallback">.*?)</noscript>', text, re.S)
            self.assertIsNotNone(m)
            fallback = m.group(1)
            self.assertIn('43%', fallback)
            self.assertIn('At 5 the line is 5.', fallback)
            self.assertIn('Chart data', fallback)
            self.assertIn('<table>', fallback)
            self.assertIn('Alpha', fallback)
            self.assertIn('20', fallback)
            self.assertIn('(Answer)', fallback)
            self.assertIn('Because', fallback)
            self.assertIn('Example votes', fallback)
            self.assertIn('75%', fallback)
            self.assertIn('25%', fallback)
            vote2 = fallback.split('Vote no example')[1].split('</article>')[0]
            self.assertNotIn('%', vote2)
            self.assertIn('Verdict two', vote2)
            self.assertIn('id="sec-0"', fallback)
            self.assertIn('id="read-cover"', fallback)
            self.assertIn('href="#read-s11"', text)  # auto section slide link
            for target in re.findall(r'href="#([^"]+)"', text):
                self.assertIn(f'id="{target}"', text)

    def test_share_data_has_no_deck_source_block(self):
        with self.build() as (folder, out, text, report):
            self.assertNotIn('id="deck-source"', text)
            self.assertIn('cannot be rebuilt', report)
            res = subprocess.run(
                [sys.executable, str(SCRIPTS / 'build.py'), '--extract', str(out),
                 '-o', str(folder / 'back')], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 2)
            self.assertIn('not made with slides-kit', res.stderr)

    def test_no_names_backup_and_with_notes_options(self):
        with self.build(no_names=True, backup=True, with_notes=True) as (folder, out, text, report):
            self.assertNotIn('Alex Morgan', text)
            self.assertNotIn('Sam Okafor', text)
            self.assertIn('BACKUP_VISIBLE', text)
            self.assertIn('PRIV_NOTE_POINTS', text)
            self.assertIn('PRIV_BACKUP_NOTE', text)
            self.assertIn('Handout with speaker notes', text)
            self.assertIn('Speaker notes', text)
            self.assertIn('handout with speaker notes', report.lower())
            self.assertNotIn('Speaker notes on 8 slides', report)
            data = share_data(text)
            self.assertIn('points', data['notes'])
            self.assertIn('b1', data['notes'])
            # notes are not inside the sanitized deck used by the slide show
            self.assertNotIn('PRIV_NOTE_POINTS', json.dumps(data['deck']))

    def test_default_output_path_for_folder_and_finished_file(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-') as d:
            folder = planted_folder(Path(d) / 'my-deck')
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, _ = reader.share(folder)
            self.assertEqual(out, folder / 'out' / 'my-deck-share.html')
            self.assertTrue(out.exists())
        # finished HTML input: use a built deck from the private kit
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-') as d:
            out_dir = Path(d) / 'sample' / 'out'
            out_dir.mkdir(parents=True)
            html_path = out_dir / 'sample-bureau.html'
            res = subprocess.run(
                [sys.executable, str(SCRIPTS / 'build.py'), str(KIT / 'examples' / 'borrow-shop'),
                 '-o', str(html_path)], capture_output=True, text=True, timeout=180)
            if res.returncode != 0:
                self.skipTest('build.py could not build the example: ' + res.stderr[-200:])
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(html_path)
            self.assertEqual(out, out_dir / 'sample-share.html')
            self.assertTrue(out.exists())
            self.assertIn('Left out:', report)

    def test_finished_v2_file_with_assets_is_cleaned(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-v2-') as d:
            folder = planted_folder(Path(d) / 'my-deck')
            deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
            facts = json.loads((folder / 'facts.json').read_text(encoding='utf-8'))
            custom_js = (folder / 'custom.js').read_text(encoding='utf-8')
            custom_css = (folder / 'custom.css').read_text(encoding='utf-8')
            png = base64.b64encode(_png_with_text('PRIV_PHOTO_TEXT')).decode()
            data = {
                'format': 2, 'kit': '1.0.0', 'deck': deck, 'facts': facts,
                'custom_js': custom_js, 'custom_css': custom_css,
                'assets': [{'path': 'images/photo.png',
                            'data': 'data:image/png;base64,' + png}],
            }
            raw = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
            html_file = Path(d) / 'my-deck' / 'out' / 'my-deck-bureau.html'
            html_file.parent.mkdir(parents=True)
            html_file.write_text(
                '<!DOCTYPE html><html><head></head><body>'
                '<script type="application/json" id="deck-source">' + raw
                + '</script></body></html>', encoding='utf-8')
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(html_file)
            self.assertEqual(out, html_file.parent / 'my-deck-share.html')
            text = out.read_text(encoding='utf-8')
            all_text = '\n'.join(decoded_variants(text))
            for word in PRIVATE:
                self.assertNotIn(word, all_text, f'{word} leaked from finished file')
            self.assertNotIn('images/photo.png', all_text)
            self.assertIn('data:image/png;base64,', text)
            self.assertIn('hidden photo data from 1 photo', report)
            self.assertIn('data:image/png;base64,', share_data(text)['custom_js'])

    def test_image_metadata_cleaners(self):
        # JPEG: APP1 (Exif/XMP) and COM removed, APP0 and scan kept.
        app0 = b'JFIF\x00' + b'\x00' * 9
        exif = b'Exif\x00\x00' + b'PRIV_PHOTO_GPS'
        com = b'PRIV_PHOTO_COMMENT'
        jpeg = (b'\xff\xd8' + b'\xff\xe0' + (len(app0) + 2).to_bytes(2, 'big') + app0
                + b'\xff\xe1' + (len(exif) + 2).to_bytes(2, 'big') + exif
                + b'\xff\xfe' + (len(com) + 2).to_bytes(2, 'big') + com
                + b'\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00PRIV_SCAN'
                + b'\xff\xd9')
        out, changed = reader.clean_image(jpeg, 'jpeg')
        self.assertTrue(changed)
        self.assertIn(b'JFIF', out)
        self.assertIn(b'PRIV_SCAN', out)
        self.assertNotIn(b'PRIV_PHOTO_GPS', out)
        self.assertNotIn(b'PRIV_PHOTO_COMMENT', out)
        # PNG: tEXt removed.
        png = _png_with_text('PRIV_PHOTO_TEXT')
        other, changed = reader.clean_image(png, 'png')
        self.assertTrue(changed)
        self.assertNotIn(b'PRIV_PHOTO_TEXT', other)
        self.assertTrue(other.startswith(b'\x89PNG\r\n\x1a\n'))
        # WebP: EXIF and XMP chunks removed and size fixed.
        def chunk(kind, data):
            pad = b'\x00' if len(data) % 2 else b''
            return kind + struct.pack('<I', len(data)) + data + pad
        body = chunk(b'VP8X', b'\x00' * 10) + chunk(b'EXIF', b'PRIV_EXIF') \
            + chunk(b'XMP ', b'PRIV_XMP')
        webp = b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WEBP' + body
        out, changed = reader.clean_image(webp, 'webp')
        self.assertTrue(changed)
        self.assertNotIn(b'PRIV_EXIF', out)
        self.assertNotIn(b'PRIV_XMP', out)
        self.assertEqual(struct.unpack('<I', out[4:8])[0], len(out) - 8)

    def test_fallback_expr_explore_uses_end_values_and_numbers_table(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-') as d:
            folder = Path(d) / 'formula'
            folder.mkdir()
            deck = {
                'title': 'Formula deck',
                'style': 'bureau',
                'lang': 'en',
                'facts': {},
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'},
                    {'id': 'cost', 'type': 'explore', 'title': 'Cost',
                     'x': {'label': 'Members', 'min': 0, 'max': 100, 'start': 10,
                           'end': 50, 'step': 10},
                     'series': [
                         {'name': 'Income', 'expr': '6*x', 'hi': True},
                         {'name': 'Costs', 'let': {'r': 'x/100'}, 'expr': '20 + 4*r'},
                     ],
                     'say': 'With {x} members income is {a} and cost is {b}.'},
                ]}],
            }
            facts = {'rent': {'value': 20, 'show': '20', 'source': 'Test',
                              'status': 'checked'}}
            (folder / 'deck.json').write_text(json.dumps(deck), encoding='utf-8')
            (folder / 'facts.json').write_text(json.dumps(facts), encoding='utf-8')
            with mock.patch.object(reader, 'font_css', return_value=''):
                out, report = reader.share(folder)
            text = out.read_text(encoding='utf-8')
            self.assertIn('With 50 members income is 300 and cost is 22.', text)
            match = re.search(r'<noscript id="read-fallback"[^>]*>(.*?)</noscript>',
                              text, re.S)
            self.assertIsNotNone(match)
            fallback = match.group(1)
            self.assertIn('<th scope="col">Income</th>', fallback)
            self.assertIn('<td>300</td>', fallback)
            self.assertNotIn('The chart values appear when JavaScript is on.', fallback)
            self.assertIn('Chart data', fallback)

    def test_planted_folder_keeps_visible_content_and_clean_json(self):
        with self.build() as (folder, out, text, report):
            data = share_data(text)
            # source line kept on slides
            self.assertEqual(data['deck']['sections'][0]['slides'][0]['source'],
                             'Visible source line')
            # placeholders point at renamed facts
            self.assertIn('{{f1}}', json.dumps(data['deck']))
            self.assertNotIn('{{PRIV_FACT_ID}}', text)
            # custom comments removed but code kept
            self.assertIn('KIT_ART.photo', data['custom_js'])
            self.assertNotIn('PRIV_JS_COMMENT', data['custom_js'])
            self.assertIn('.marked', data['custom_css'])
            # chart numbers are in the fallback table
            self.assertIn('<th scope="col">Label</th>', text)


if __name__ == '__main__':
    unittest.main()
