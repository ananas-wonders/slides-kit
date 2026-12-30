"""Joined-kit check: build, edit in the browser, save, extract, build, equal pictures."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True
EXAMPLES = helpers.KIT / 'examples' / 'one-page-review' / 'images'
CUSTOM_JS = """
KIT_ART.badge = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 100 100">`
  + `<circle cx="50" cy="50" r="40" fill="none" stroke="var(--hi)" stroke-width="8"/></svg>`;
""".strip()
CUSTOM_CSS = '.marked { letter-spacing: .01em; }'
FACTS = {
    'cut': {'value': 43, 'show': '43%', 'source': 'Sample data', 'status': 'checked'},
    'hours': {'value': 136, 'show': '136', 'source': 'Sample data', 'status': 'checked'},
}
DECK = {
    'title': 'Round trip',
    'subtitle': 'Edit, save, extract and rebuild',
    'event': 'Joined kit day',
    'names': ['Nora Whitfield'],
    'style': 'bureau',
    'minutes': 4,
    'sections': [{'title': 'One', 'speaker': 'Nora Whitfield', 'slides': [
        {'id': 'cover', 'type': 'cover', 'right': 'Four minutes',
         'notes': 'Cover notes for the round trip.'},
        {'id': 'points', 'type': 'points', 'title': 'Three points',
         'items': [{'icon': 'clock', 'head': 'First', 'text': 'First text with {{cut}}.'},
                   {'icon': 'users', 'head': 'Second', 'text': 'Second text.'}],
         'source': 'Points source', 'notes': 'Points notes.'},
        {'id': 'chart', 'type': 'chart', 'title': 'Bars', 'caption': 'Shares', 'unit': '%',
         'data': [{'label': 'One', 'value': 43, 'hi': True}, {'label': 'Two', 'value': 57}],
         'source': 'Chart source', 'notes': 'Chart notes.'},
        {'id': 'picture', 'type': 'picture', 'title': 'A picture',
         'image': 'images/page.png', 'image_alt': 'A flat one-page review drawing',
         'image_fit': 'cover', 'say': 'The picture stays in the file.',
         'notes': 'Picture notes.'},
        {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you', 'text': 'Questions?',
         'notes': 'Thanks notes.'},
    ]}],
}


def open_panel(deck):
    deck.page.keyboard.press('e')
    deck.page.wait_for_timeout(100)
    ok = deck.page.evaluate(
        "document.querySelector('#panel') && document.querySelector('#panel').dataset.panel === 'edit'")
    assert ok, 'edit panel did not open'


def edit_field(deck, label, text):
    control = deck.page.locator(f'.edit-field:has(.edit-label:text-is("{label}")) .edit-text')
    control.click()
    deck.page.keyboard.press('Control+A')
    deck.page.keyboard.insert_text(text)
    deck.page.wait_for_timeout(100)


class RoundTripTests(unittest.TestCase):
    def test_build_edit_save_extract_rebuild_equal_pictures(self):
        files = {
            'custom.js': CUSTOM_JS,
            'custom.css': CUSTOM_CSS,
            'images/page.png': (EXAMPLES / 'page.png').read_bytes(),
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-kit-rt-') as d:
            tmp = Path(d)
            with helpers.built(DECK, facts=FACTS, files=files, style='bureau') as html, \
                    helpers.opened(html) as deck:
                idx = deck.page.evaluate("KIT.els.findIndex(e => e.id === 'points')")
                deck.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
                deck.page.wait_for_timeout(100)
                open_panel(deck)
                edited = 'Edited **round** trip text 77'
                edit_field(deck, 'Point 1, text', edited)
                toggle = deck.page.locator('.edit-notes-toggle')
                if toggle.count() and toggle.get_attribute('aria-expanded') == 'false':
                    toggle.click()
                    deck.page.wait_for_timeout(40)
                edit_field(deck, 'Speaker notes', 'Fresh notes after editing.')
                self.assertIn('Edited round trip text 77',
                              deck.page.locator('.slide.on li').first.inner_text())
                with deck.page.expect_download() as info:
                    deck.page.click('[data-act="save"]')
                saved = tmp / 'deck-edited.html'
                info.value.save_as(saved)
                self.assertEqual(info.value.suggested_filename, 'deck-edited.html')
                self.assertEqual(deck.errors, [])

            extracted = tmp / 'extracted'
            p = subprocess.run([sys.executable, str(helpers.SCRIPTS / 'build.py'),
                                '--extract', str(saved), '-o', str(extracted)],
                               capture_output=True, text=True, timeout=180)
            self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
            data = json.loads((extracted / 'deck.json').read_text(encoding='utf-8'))
            item = data['sections'][0]['slides'][1]
            self.assertEqual(item['items'][0]['text'], edited)
            self.assertEqual(item['notes'], 'Fresh notes after editing.')
            self.assertEqual(data['sections'][0]['slides'][3]['image'], 'images/page.png')
            restored = (extracted / 'images' / 'page.png').read_bytes()
            self.assertEqual(restored, files['images/page.png'])
            self.assertEqual((extracted / 'custom.js').read_text(encoding='utf-8'), CUSTOM_JS)
            self.assertEqual((extracted / 'custom.css').read_text(encoding='utf-8'), CUSTOM_CSS)

            rebuilt = tmp / 'rebuilt.html'
            p = subprocess.run([sys.executable, str(helpers.SCRIPTS / 'build.py'),
                                str(extracted), '-o', str(rebuilt)],
                               capture_output=True, text=True, timeout=180)
            self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
            with helpers.opened(rebuilt) as again:
                self.assertEqual(again.errors, [])
                again.page.evaluate('(i) => KIT.show(i, {full: true})', idx)
                again.page.wait_for_timeout(100)
                self.assertIn('Edited round trip text 77',
                              again.page.locator('.slide.on li').first.inner_text())

            sheet = tmp / 'compare.png'
            cmp = subprocess.run(
                [sys.executable, str(helpers.KIT / 'tests' / 'compare.py'),
                 str(saved), str(rebuilt), '-o', str(sheet)],
                capture_output=True, text=True, timeout=240)
            self.assertEqual(cmp.returncode, 0, cmp.stdout + cmp.stderr)
            self.assertIn('no change', cmp.stdout.lower(),
                          f'saved and rebuilt pictures differ:\n{cmp.stdout}')
            self.assertTrue(sheet.exists() and sheet.stat().st_size > 1000)

    test_build_edit_save_extract_rebuild_equal_pictures._slow = True


if __name__ == '__main__':
    unittest.main()
