"""Joined-kit check: a shared copy holds none of the private words planted in every field."""
import base64
import binascii
import html
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True
SHARE = helpers.SCRIPTS / 'share.py'

PRIVATE = [
    'PRIV_NOTE_COVER', 'PRIV_NOTE_POINTS', 'PRIV_NOTE_CHART', 'PRIV_NOTE_EXPLORE',
    'PRIV_NOTE_QUIZ', 'PRIV_NOTE_VOTE', 'PRIV_NOTE_STEPS', 'PRIV_NOTE_PICTURE',
    'PRIV_NOTE_CUSTOM', 'PRIV_NOTE_THANKS', 'PRIV_NOTE_TABLE', 'PRIV_NOTE_QUOTE',
    'PRIV_NOTE_BREAK', 'PRIV_NOTE_CODE', 'PRIV_NOTE_CALLOUTS',
    'PRIV_QA_Q', 'PRIV_QA_A', 'PRIV_HANDOVER', 'PRIV_HANDOVER_OLD',
    'PRIV_BACKUP_TEXT', 'PRIV_BACKUP_NOTE', 'PRIV_FACT_SOURCE', 'PRIV_FACT_URL',
    'PRIV_FACT_CLAIM', 'PRIV_FACT_DATE', 'PRIV_FACT_X', 'PRIV_UNUSED_SHOW',
    'PRIV_UNUSED_SOURCE', 'PRIV_X_DECK', 'PRIV_X_SEC', 'PRIV_X_SLIDE',
    'PRIV_X_ITEM', 'PRIV_X_ROW', 'PRIV_HTML_COMMENT', 'PRIV_JS_COMMENT',
    'PRIV_JS_BLOCK', 'PRIV_CSS_COMMENT', 'PRIV_PHOTO_TEXT', 'PRIV_LINT',
    'PRIV_PACE', 'PRIV_NAME_ONE', 'PRIV_NAME_TWO', 'PRIV_SPEAKER',
    'PRIV_LOGO_PATH', 'PRIV_IMG_PATH', 'PRIV_FACT',
]


def png_with_text(word):
    raw = base64.b64decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA'
        'hKmMIQAAAABJRU5ErkJggg==')
    data = b'Comment\x00' + word.encode()
    chunk = struct.pack('>I', len(data)) + b'tEXt' + data
    chunk += struct.pack('>I', binascii.crc32(b'tEXt' + data) & 0xffffffff)
    return raw[:33] + chunk + raw[33:]


def make_folder(root):
    deck = {
        'title': 'Planted talk',
        'subtitle': 'Visible subtitle',
        'event': 'Team day',
        'names': ['PRIV_NAME_ONE', 'PRIV_NAME_TWO'],
        'style': 'bureau',
        'lang': 'en',
        'minutes': 10,
        'notes_style': 'script',
        'short_minutes': 7,
        'x_deck': 'PRIV_X_DECK',
        'qa': [{'q': 'PRIV_QA_Q', 'a': 'PRIV_QA_A'}],
        'brand': {'logo': 'images/PRIV_LOGO_PATH.png', 'logo_alt': 'Halcyon',
                  'footer': 'Halcyon'},
        'sections': [
            {'title': 'First part', 'speaker': 'PRIV_SPEAKER', 'short': 'One',
             'handover_line': 'PRIV_HANDOVER', 'handover': 'PRIV_HANDOVER_OLD',
             'minutes': 4, 'x_sec': 'PRIV_X_SEC',
             'slides': [
                 {'id': 'cover', 'type': 'cover', 'right': '5 minutes',
                  'notes': 'PRIV_NOTE_COVER', 'optional': True, 'pace': 'PRIV_PACE',
                  'lint_ok': ['PRIV_LINT'], 'x_slide': 'PRIV_X_SLIDE',
                  'source': 'Visible cover source'},
                 {'id': 'points', 'type': 'points',
                  'title': 'Points about {{PRIV_FACT}}', 'notes': 'PRIV_NOTE_POINTS',
                  'items': [{'icon': 'clock', 'head': 'Head {{PRIV_FACT}}',
                             'text': 'Visible point text', 'x_item': 'PRIV_X_ITEM'},
                            {'icon': 'users', 'head': 'Second', 'text': 'More text'}]},
                 {'id': 'chart', 'type': 'chart', 'title': 'Chart', 'caption': 'Cap',
                  'notes': 'PRIV_NOTE_CHART',
                  'data': [{'label': 'Alpha', 'value': 10, 'hi': True},
                           {'label': 'Beta', 'value': 20}]},
                 {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'Cap',
                  'notes': 'PRIV_NOTE_EXPLORE',
                  'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 1, 'end': 5, 'step': 1},
                  'series': [{'name': 'Line', 'points': [[0, 0], [10, 10]], 'hi': True}],
                  'say': 'At {x} the line is {a}.'},
                 {'id': 'quiz', 'type': 'quiz', 'question': 'Which?',
                  'options': ['One', 'Two'], 'answer': 0, 'why': 'Because',
                  'seconds': 10, 'notes': 'PRIV_NOTE_QUIZ'},
                 {'id': 'vote', 'type': 'vote', 'title': 'Vote', 'options': ['A', 'B'],
                  'example': [3, 1], 'verdict': 'Verdict', 'notes': 'PRIV_NOTE_VOTE'},
                 {'id': 'steps', 'type': 'steps', 'title': 'Steps',
                  'items': [{'when': 'First', 'head': 'Start', 'text': 'Begin'}],
                  'notes': 'PRIV_NOTE_STEPS'},
                 {'id': 'picture', 'type': 'picture', 'title': 'Pic', 'art': 'photo',
                  'image': 'images/PRIV_IMG_PATH.png', 'image_alt': 'A photo',
                  'notes': 'PRIV_NOTE_PICTURE'},
                 {'id': 'custom', 'type': 'custom', 'title': 'Custom',
                  'html': '<p>Visible custom</p><!-- PRIV_HTML_COMMENT -->',
                  'notes': 'PRIV_NOTE_CUSTOM'},
                 {'id': 'table', 'type': 'table', 'title': 'Table',
                  'columns': ['Name', 'Value'], 'rows': [['Row', '12']],
                  'hi': {'row': 0}, 'x_row': 'PRIV_X_ROW',
                  'notes': 'PRIV_NOTE_TABLE'},
                 {'id': 'quote', 'type': 'quote', 'text': 'Visible quotation.',
                  'who': 'Visible Speaker', 'notes': 'PRIV_NOTE_QUOTE'},
                 {'id': 'break', 'type': 'break', 'title': 'Break', 'minutes': 2,
                  'text': 'Visible break text', 'notes': 'PRIV_NOTE_BREAK'},
                 {'id': 'code', 'type': 'code', 'title': 'Code',
                  'code': 'print("visible")', 'notes': 'PRIV_NOTE_CODE'},
                 {'id': 'callouts', 'type': 'callouts', 'title': 'Callouts',
                  'image': 'images/PRIV_IMG_PATH.png', 'image_alt': 'A photo',
                  'items': [{'x': 10, 'y': 20, 'text': 'Visible callout'}],
                  'notes': 'PRIV_NOTE_CALLOUTS'},
                 {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks',
                  'text': 'Questions?', 'notes': 'PRIV_NOTE_THANKS'},
             ]},
            {'title': 'Second part', 'speaker': 'Visible Second',
             'slides': [{'id': 'last', 'type': 'statement', 'text': 'Last slide'}]},
        ],
        'backup': [{'id': 'b1', 'type': 'statement', 'text': 'PRIV_BACKUP_TEXT',
                    'notes': 'PRIV_BACKUP_NOTE'}],
    }
    facts = {
        'PRIV_FACT': {'value': 43, 'show': '43%', 'source': 'PRIV_FACT_SOURCE',
                      'url': 'https://example.org/PRIV_FACT_URL', 'status': 'checked',
                      'claim': 'PRIV_FACT_CLAIM', 'date': 'PRIV_FACT_DATE',
                      'x_fact': 'PRIV_FACT_X'},
        'unused': {'value': 99, 'show': 'PRIV_UNUSED_SHOW',
                   'source': 'PRIV_UNUSED_SOURCE', 'status': 'checked'},
    }
    custom_js = (
        '// PRIV_JS_COMMENT\n/* PRIV_JS_BLOCK */\n'
        'KIT_ART.photo = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 10 10">` +\n'
        '  `<image href="images/PRIV_IMG_PATH.png" width="10" height="10"/></svg>`;\n'
    )
    custom_css = '/* PRIV_CSS_COMMENT */\n.pic { color: #123456; }\n'
    folder = Path(root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
    (folder / 'custom.js').write_text(custom_js, encoding='utf-8')
    (folder / 'custom.css').write_text(custom_css, encoding='utf-8')
    (folder / 'images').mkdir(exist_ok=True)
    (folder / 'images' / 'PRIV_IMG_PATH.png').write_bytes(png_with_text('PRIV_PHOTO_TEXT'))
    (folder / 'images' / 'PRIV_LOGO_PATH.png').write_bytes(png_with_text('PRIV_PHOTO_TEXT'))
    return folder


def decoded_variants(text):
    yield text
    unescaped = html.unescape(text)
    yield unescaped
    yield urllib.parse.unquote(unescaped)
    expanded = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), text)
    yield expanded
    yield re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), expanded)
    for m in re.finditer(r'base64,([A-Za-z0-9+/=\s]+)', text):
        try:
            yield base64.b64decode(re.sub(r'\s+', '', m.group(1))).decode(
                'utf-8', 'ignore')
        except (binascii.Error, ValueError):
            pass


class SharedCopyTests(unittest.TestCase):
    def test_shared_copy_holds_no_private_words(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-kit-share-') as d:
            folder = make_folder(Path(d) / 'my-deck')
            out = Path(d) / 'share.html'
            proc = subprocess.run(
                [sys.executable, str(SHARE), str(folder), '--no-names', '-o', str(out)],
                capture_output=True, text=True, timeout=180)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            text = out.read_text(encoding='utf-8')
            all_text = '\n'.join(decoded_variants(text))
            leaked = [word for word in PRIVATE if word in all_text]
            self.assertEqual(leaked, [], f'private words leaked into the share file: {leaked}')
            for visible in ('Visible subtitle', 'Visible point text', 'Visible quotation.',
                            'Visible callout', 'Visible custom', 'Visible cover source'):
                self.assertIn(visible, text, f'visible text missing: {visible}')
            self.assertNotIn('<script type="application/json" id="deck-source">', text)
            self.assertIn('data:image/png;base64,', text)

    test_shared_copy_holds_no_private_words._slow = True


if __name__ == '__main__':
    unittest.main()
