"""Browser tests for the edit lane: edit text, notes, facts, save and extract."""
import base64
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk'
    '+A8AAQUBAScY42YAAAAASUVORK5CYII=')
CUSTOM_CSS = '.pix { background-image: url("images/pixel.png"); }'

CUSTOM_JS = """
KIT_ART.badge = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 100 100" role="img">`
  + `<circle cx="50" cy="50" r="40" fill="none" stroke="var(--hi)" stroke-width="8"/></svg>`;
KIT_PARTS.tap = (slide, el) => {
  let n = 0;
  const button = el.querySelector('.tap');
  const show = () => { button.textContent = 'Pressed ' + n + ' times'; };
  button.addEventListener('click', () => { n += 1; show(); });
  return { reset() { n = 0; show(); } };
};
""".strip()

FACTS = {
    'cut': {'value': 43, 'show': '43%', 'source': 'Fixture data', 'status': 'checked'},
    'hours': {'value': 136, 'show': '136', 'source': 'Fixture data', 'status': 'checked'},
}

DECK = {
    'title': 'Edit test',
    'subtitle': 'A **small** deck for {{cut}} less waiting',
    'event': 'Test day',
    'names': ['Test Person'],
    'style': 'bureau',
    'sections': [{
        'title': 'One',
        'speaker': 'Test Person',
        'slides': [
            {'id': 'cover', 'type': 'cover', 'right': 'Two minutes', 'notes': 'Cover notes.'},
            {'id': 'statement', 'type': 'statement', 'text': 'A **statement** about {{cut}}.',
             'sub': 'More text', 'source': 'Statement source', 'notes': 'Statement notes.'},
            {'id': 'points', 'type': 'points', 'title': 'Three points',
             'items': [
                 {'icon': 'clock', 'head': 'First head', 'text': 'First point text'},
                 {'icon': 'check', 'head': 'Second head', 'text': 'Point 2 has {{cut}} now'},
                 {'icon': 'users', 'head': 'Third head', 'text': 'Third **bold** text'}],
             'source': 'Points source', 'notes': 'Points notes.'},
            {'id': 'number', 'type': 'number', 'title': 'A number', 'number': '{{hours}}',
             'unit': 'hours', 'text': 'of waiting', 'source': 'Number source',
             'notes': 'Number notes.'},
            {'id': 'compare', 'type': 'compare', 'title': 'Compare',
             'a': {'head': 'Left', 'value': '{{cut}}', 'unit': '%', 'text': 'Left text'},
             'b': {'head': 'Right', 'value': '10', 'unit': 'min', 'text': 'Right text'},
             'verdict': 'A verdict', 'source': 'Compare source', 'notes': 'Compare notes.'},
            {'id': 'chart', 'type': 'chart', 'title': 'Bars', 'caption': 'Bars caption',
             'unit': '%', 'data': [
                 {'label': 'One', 'value': 10},
                 {'label': 'Two', 'value': 20, 'hi': True},
                 {'label': 'Three', 'value': 30, 'show': '30'}],
             'say': 'A chart note', 'source': 'Chart source', 'notes': 'Chart notes.'},
            {'id': 'chart-line', 'type': 'chart', 'title': 'Lines', 'caption': 'Line caption',
             'series': [
                 {'name': 'Line A', 'points': [[1, 10], [2, 20]]},
                 {'name': 'Line B', 'points': [[1, 5], [2, 8]]}],
             'source': 'Line source', 'notes': 'Line notes.'},
            {'id': 'explore', 'type': 'explore', 'title': 'Explore', 'caption': 'Explore caption',
             'x': {'label': 'Members', 'min': 0, 'max': 10, 'start': 1, 'end': 5, 'step': 1},
             'series': [{'name': 'Income', 'expr': '2*x', 'hi': True}],
             'say': 'At {x} we get {a}.', 'source': 'Explore source', 'notes': 'Explore notes.'},
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which one?',
             'options': ['One', 'Two', 'Three', 'Four'], 'answer': 1, 'seconds': 15,
             'why': 'Because two', 'source': 'Quiz source', 'notes': 'Quiz notes.'},
            {'id': 'vote', 'type': 'vote', 'title': 'Vote title',
             'options': [{'head': 'A option'}, {'head': 'B option'}],
             'example': [2, 1], 'verdict': 'Vote verdict', 'source': 'Vote source',
             'notes': 'Vote notes.'},
            {'id': 'steps', 'type': 'steps', 'title': 'Steps title',
             'items': [
                 {'when': 'First', 'head': 'Step head', 'text': 'Step text'},
                 {'head': 'Second head', 'text': 'Second step text'}],
             'source': 'Steps source', 'notes': 'Steps notes.'},
            {'id': 'picture', 'type': 'picture', 'title': 'Picture title', 'art': 'badge',
             'image': 'images/pixel.png', 'image_alt': 'a pixel',
             'say': 'Picture caption', 'source': 'Picture source', 'notes': 'Picture notes.'},
            {'id': 'custom', 'type': 'custom', 'title': 'Custom title',
             'html': '<button class="tap" data-live>Tap</button>', 'part': 'tap',
             'source': 'Custom source', 'notes': 'Custom notes.'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks title', 'text': 'Questions?',
             'source': 'Thanks source', 'notes': 'Thanks notes.'},
        ],
    }, {
        'title': 'Two',
        'speaker': 'Second Person',
        'slides': [
            {'id': 'second', 'type': 'statement', 'text': 'Second section line.',
             'notes': 'Second notes.'},
        ],
    }],
    'backup': [{'id': 'backup', 'type': 'statement', 'text': 'Backup line',
                'notes': 'Backup notes.'}],
    'qa': [{'q': 'A question?', 'a': 'An answer.'}],
}

ALL_TYPES = {'cover', 'section', 'statement', 'points', 'number', 'compare', 'chart',
             'explore', 'quiz', 'vote', 'steps', 'picture', 'custom', 'thanks'}


def open_deck(style='bureau', deck=None, facts=None):
    return helpers.built(deck or DECK, facts=FACTS if facts is None else facts,
                         files={'custom.js': CUSTOM_JS, 'custom.css': CUSTOM_CSS,
                                'images/pixel.png': PNG}, style=style)


def go(deck, slide_id):
    index = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
    if index < 0:
        raise AssertionError(f'no slide {slide_id!r}')
    deck.page.evaluate('(i) => KIT.show(i, {full: true})', index)
    deck.page.wait_for_timeout(80)
    return index


def open_panel(deck):
    deck.page.keyboard.press('e')
    deck.page.wait_for_timeout(80)
    state = deck.page.evaluate("""() => {
      const panel = document.querySelector('#panel');
      return panel && panel.dataset.panel === 'edit';
    }""")
    if not state:
        raise AssertionError('edit panel did not open')


def close_panel(deck):
    deck.page.keyboard.press('Escape')
    deck.page.wait_for_timeout(80)


def field(deck, label):
    return deck.page.locator(f'.edit-field:has(.edit-label:text-is("{label}")) .edit-text')


def show_notes(deck):
    toggle = deck.page.locator('.edit-notes-toggle')
    if toggle.count() and toggle.get_attribute('aria-expanded') == 'false':
        toggle.click()
        deck.page.wait_for_timeout(40)


def fill_field(deck, label, text):
    if label == 'Speaker notes':
        show_notes(deck)
    control = field(deck, label)
    control.click()
    deck.page.keyboard.press('Control+A')
    deck.page.keyboard.insert_text(text)
    deck.page.wait_for_timeout(80)


def labels(deck):
    return deck.page.evaluate(
        "[...document.querySelectorAll('.edit-label')].map(e => e.textContent)")


def panel_name(deck):
    return deck.page.evaluate(
        "document.querySelector('#panel') ? document.querySelector('#panel').dataset.panel || '' : ''")


def source(deck):
    return deck.page.evaluate('KIT.source()')


def contrast_ratio(a, b):
    def lum(rgb):
        values = []
        for value in rgb[:3]:
            c = value / 255
            values.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]
    high, low = sorted((lum(a), lum(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def parse_rgb(text):
    nums = [float(x) for x in re.findall(r'[0-9.]+', text)]
    return nums[:3]


class EditTests(unittest.TestCase):
    def test_fields_labels_live_edit_bold_and_fact_tag(self):
        with open_deck() as html, helpers.opened(html) as deck:
            index = go(deck, 'points')
            open_panel(deck)
            seen = labels(deck)
            for wanted in ('Title', 'Point 2, text', 'Speaker notes', 'Source'):
                self.assertIn(wanted, seen)
            self.assertGreaterEqual(deck.page.get_by_label('Title').count(), 1)
            point_two = field(deck, 'Point 2, text')
            chip = point_two.locator('.edit-fact-tag')
            self.assertEqual(chip.count(), 1)
            self.assertEqual(chip.get_attribute('title'), 'This number comes from the fact list')
            self.assertEqual(chip.inner_text(), '43%')
            chip.click()
            deck.page.wait_for_timeout(80)
            self.assertIn('This number comes from the fact list',
                          deck.page.locator('.edit-fact-editor').inner_text())
            fact_input = deck.page.locator('.edit-fact-input')
            self.assertEqual(fact_input.input_value(), '43%')
            slide_links = deck.page.locator('.edit-fact-slides .edit-slide-link')
            self.assertGreaterEqual(slide_links.count(), 2)
            self.assertTrue(any('Slide 3' in text or 'Slide 5' in text
                                for text in slide_links.all_inner_texts()))
            fact_input.fill('50%')
            deck.page.wait_for_timeout(80)
            self.assertEqual(source(deck)['facts']['cut']['show'], '50%')
            self.assertEqual(point_two.locator('.edit-fact-tag').inner_text(), '50%')
            self.assertIn('50%', deck.page.locator('.slide.on').inner_text())
            self.assertTrue(any('Fact cut' in item
                                for item in deck.page.locator('.edit-changes-body li').all_inner_texts()))
            fill_field(deck, 'Point 2, text', 'New **bold** point')
            rendered = deck.page.locator('.slide.on li').nth(1).locator('p').inner_html()
            self.assertIn('<strong>bold</strong>', rendered)
            data = source(deck)['deck']
            self.assertEqual(data['sections'][0]['slides'][2]['items'][1]['text'],
                             'New **bold** point')
            fill_field(deck, 'Title', 'Changed **title**')
            self.assertIn('<strong>title</strong>', deck.page.locator('.slide.on h2').inner_html())
            fill_field(deck, 'Source', 'New source line')
            self.assertEqual(deck.page.locator('.slide.on .src').inner_text(), 'New source line')
            fill_field(deck, 'Speaker notes', 'Fresh speaker notes')
            self.assertEqual(source(deck)['deck']['sections'][0]['slides'][2]['notes'],
                             'Fresh speaker notes')
            self.assertEqual(deck.errors, [])
            close_panel(deck)

    def test_chart_numbers_steps_and_fitting(self):
        with open_deck() as html, helpers.opened(html) as deck:
            index = go(deck, 'chart')
            open_panel(deck)
            seen = labels(deck)
            for wanted in ('Title', 'Caption', 'Bar 1, label', 'Bar 1, value',
                           'Bar 3, value', 'Speaker notes', 'Source'):
                self.assertIn(wanted, seen)
            fill_field(deck, 'Bar 1, label', 'First')
            fill_field(deck, 'Bar 1, value', '35')
            fill_field(deck, 'Bar 3, value', '45')
            data = source(deck)['deck']['sections'][0]['slides'][5]
            self.assertEqual(data['data'][0]['label'], 'First')
            self.assertEqual(data['data'][0]['value'], 35)
            self.assertEqual(data['data'][2]['value'], 45)
            self.assertEqual(data['data'][2]['show'], '45')
            texts = deck.page.locator('.slide.on .cht text').all_text_contents()
            self.assertIn('First', texts)
            self.assertIn('35%', texts)
            self.assertIn('45%', texts)  # a bar's own label gets the chart's unit too
            self.assertGreaterEqual(deck.page.locator('.slide.on .cht rect').count(), 3)
            close_panel(deck)
            line_index = go(deck, 'chart-line')
            open_panel(deck)
            seen = labels(deck)
            self.assertIn('Series 1, name', seen)
            self.assertIn('Series 1, point 2, value', seen)
            fill_field(deck, 'Series 1, name', 'Renamed line')
            fill_field(deck, 'Series 1, point 2, value', '28')
            lines = source(deck)['deck']['sections'][0]['slides'][6]['series']
            self.assertEqual(lines[0]['name'], 'Renamed line')
            self.assertEqual(lines[0]['points'][1][1], 28)
            self.assertIn('Renamed line',
                          deck.page.locator('.slide.on .cht').text_content())
            close_panel(deck)
            go(deck, 'steps')
            open_panel(deck)
            fill_field(deck, 'Step 2, text', 'New second step text')
            self.assertIn('New second step text', deck.page.locator('.slide.on').inner_text())
            self.assertGreater(deck.page.locator('.slide.on .fx.in').count(), 0)
            close_panel(deck)
            go(deck, 'number')
            open_panel(deck)
            long_title = 'A very long heading ' * 8
            fill_field(deck, 'Title', long_title)
            self.assertIsNotNone(
                deck.page.locator('.slide.on h2').get_attribute('data-over'))
            self.assertEqual(deck.errors, [])

    def test_undo_redo_reset_changes_dirty_and_beforeunload(self):
        with open_deck() as html, helpers.opened(html) as deck:
            go(deck, 'points')
            open_panel(deck)
            dirty_before = deck.page.evaluate("""() => {
              const event = new Event('beforeunload', {cancelable: true});
              window.dispatchEvent(event);
              return {blocked: event.defaultPrevented, hidden: document.querySelector('.edit-dot').hidden};
            }""")
            self.assertEqual(dirty_before, {'blocked': False, 'hidden': True})
            fill_field(deck, 'Title', 'New title')
            self.assertEqual(deck.page.locator('.edit-dot').get_attribute('hidden'), None)
            changes = deck.page.locator('.edit-changes-body').inner_text()
            self.assertIn('Title', changes)
            self.assertIn('New title', changes)
            dirty = deck.page.evaluate("""() => {
              const event = new Event('beforeunload', {cancelable: true});
              window.dispatchEvent(event);
              return event.defaultPrevented;
            }""")
            self.assertTrue(dirty)
            deck.page.click('[data-act="undo"]')
            deck.page.wait_for_timeout(80)
            self.assertEqual(deck.page.locator('.slide.on h2').inner_text(), 'Three points')
            self.assertIn('No changes yet.', deck.page.locator('.edit-changes-body').inner_text())
            self.assertTrue(deck.page.locator('.edit-dot').get_attribute('hidden') is not None)
            deck.page.click('[data-act="redo"]')
            deck.page.wait_for_timeout(80)
            self.assertEqual(deck.page.locator('.slide.on h2').inner_text(), 'New title')
            fill_field(deck, 'Speaker notes', 'Another note')
            deck.page.click('[data-act="reset"]')
            deck.page.wait_for_timeout(80)
            self.assertEqual(deck.page.locator('.slide.on h2').inner_text(), 'Three points')
            data = source(deck)['deck']['sections'][0]['slides'][2]
            self.assertEqual(data['notes'], 'Points notes.')
            self.assertIn('No changes yet.', deck.page.locator('.edit-changes-body').inner_text())
            self.assertTrue(deck.page.locator('.edit-dot').get_attribute('hidden') is not None)
            fill_field(deck, 'Title', 'Typed')
            deck.page.keyboard.press('Control+z')
            deck.page.wait_for_timeout(80)
            self.assertEqual(deck.page.locator('.slide.on h2').inner_text(), 'Three points')
            deck.page.keyboard.press('Control+Shift+z')
            deck.page.wait_for_timeout(80)
            self.assertEqual(deck.page.locator('.slide.on h2').inner_text(), 'Typed')
            close_panel(deck)
            self.assertEqual(deck.errors, [])

    def test_escape_space_and_typing_safety(self):
        with open_deck() as html, helpers.opened(html) as deck:
            deck.page.wait_for_function('!KIT.state().playing', timeout=5000)
            deck.press('Space')
            deck.page.wait_for_timeout(50)
            moved = deck.state()['i']
            self.assertEqual(moved, 1)
            open_panel(deck)
            focused = deck.page.evaluate(
                "document.activeElement && document.activeElement.classList.contains('edit-text')")
            self.assertTrue(focused)
            start = deck.state()['i']
            before_title = field(deck, 'Text').inner_text()
            deck.page.keyboard.type('z')
            self.assertEqual(deck.state()['i'], start)
            deck.page.keyboard.press('Space')
            self.assertEqual(deck.state()['i'], start)
            after_title = field(deck, 'Text').inner_text()
            self.assertNotEqual(after_title, before_title)
            self.assertIn('z', after_title)
            close_panel(deck)
            panel = deck.page.evaluate("document.querySelector('#panel').dataset.panel || ''")
            self.assertEqual(panel, '')
            deck.press('Space')
            deck.page.wait_for_timeout(120)
            self.assertNotEqual(deck.state()['i'], start)
            self.assertEqual(deck.errors, [])

    def test_save_download_reopen_extract_build_and_compare(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-edit-') as tmp:
            tmp = Path(tmp)
            with open_deck() as html, helpers.opened(html) as deck:
                original_text = Path(html).read_text(encoding='utf-8')
                total = deck.page.evaluate('KIT.L.length')
                ids = deck.page.evaluate('KIT.els.map(e => e.id)')
                original = []
                for i in range(total):
                    original.append(deck.page.evaluate(
                        '(i) => { KIT.show(i, {full: true}); return KIT.els[i].innerHTML; }', i))
                deck.page.wait_for_timeout(80)
                go(deck, 'cover')
                open_panel(deck)
                special = 'Tricky "quote" </script> emoji 😀 عربي'
                fill_field(deck, 'Title', special)
                go(deck, 'points')
                fill_field(deck, 'Point 2, text', 'Point </script> **bold** 😀 عربي')
                fill_field(deck, 'Speaker notes', 'New notes with </script> and "quotes".')
                go(deck, 'chart')
                fill_field(deck, 'Bar 1, value', '77')
                go(deck, 'cover')
                chip = field(deck, 'Subtitle').locator('.edit-fact-tag')
                chip.click()
                deck.page.wait_for_timeout(80)
                deck.page.locator('.edit-fact-input').fill('55% "q" </script>')
                deck.page.wait_for_timeout(80)
                deck.page.evaluate("""() => {
                  const style = document.createElement('style');
                  style.id = 'ext-marker-style';
                  style.textContent = 'body { outline: 3px solid lime; }';
                  document.head.append(style);
                  const extra = document.createElement('div');
                  extra.id = 'ext-marker';
                  extra.textContent = 'browser extension addition';
                  document.body.append(extra);
                  document.body.setAttribute('data-ext', '1');
                  document.documentElement.setAttribute('data-ext-html', '1');
                  document.querySelector('.slide.on').setAttribute('data-ext-slide', '1');
                }""")
                with deck.page.expect_download() as info:
                    deck.page.click('[data-act="save"]')
                download = info.value
                self.assertEqual(download.suggested_filename, 'deck-edited.html')
                saved_path = tmp / 'deck-edited.html'
                download.save_as(saved_path)
                self.assertIn('Open the new file and press Space once',
                              deck.page.locator('.edit-status').inner_text())
                self.assertTrue(deck.page.locator('.edit-dot').get_attribute('hidden') is not None)
                self.assertFalse(deck.page.evaluate("""() => {
                  const event = new Event('beforeunload', {cancelable: true});
                  window.dispatchEvent(event);
                  return event.defaultPrevented;
                }"""))
                self.assertEqual(deck.errors, [])
            text = saved_path.read_text(encoding='utf-8')
            self.assertNotIn('<div id="ext-marker"', text)
            self.assertNotIn('browser extension addition', text)
            self.assertNotIn('ext-marker-style', text)
            self.assertNotIn('data-ext-html', text)
            self.assertNotIn('data-ext-slide', text)
            before_scripts = text[text.index('<body>'):text.index('<script')]
            self.assertNotIn('edit-panel', before_scripts)
            self.assertIn('<main id="stage" class="style-bureau"></main>', text)
            self.assertIn('<script type="application/json" id="deck-source">', text)
            self.assertRegex(text, r'\\u003c/script>')
            self.assertIn('"image":"images/pixel.png"', text)
            self.assertNotIn('"image":"data:image', text)
            for marker in ('Font and icon licence notices', 'window.KIT_LETTERS='):
                if marker in original_text:
                    self.assertIn(marker, text)
            self.assertEqual(text.count('<style>'), original_text.count('<style>'))
            with helpers.opened(saved_path) as saved:
                self.assertEqual(saved.page.locator('.edit-panel').count(), 0)
                self.assertEqual(saved.page.evaluate('KIT.L.length'), total)
                self.assertEqual(saved.page.evaluate('KIT.els.map(e => e.id)'), ids)
                for i in range(total):
                    rendered = saved.page.evaluate(
                        '(i) => { KIT.show(i, {full: true}); return KIT.els[i].innerHTML; }', i)
                    if ids[i] in ('cover', 'statement', 'points', 'compare', 'chart'):
                        continue
                    self.assertEqual(rendered, original[i], f'slide {ids[i]} differs after save')
                saved.page.evaluate('(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})',
                                    'cover')
                saved.page.wait_for_timeout(80)
                self.assertIn('Tricky "quote" </script> emoji 😀 عربي',
                              saved.page.locator('.slide.on h1').inner_text())
                saved.page.evaluate('(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})',
                                    'points')
                saved.page.wait_for_timeout(80)
                self.assertIn('Point </script> bold 😀 عربي',
                              saved.page.locator('.slide.on').inner_text())
                saved.page.evaluate('(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})',
                                    'chart')
                saved.page.wait_for_timeout(80)
                self.assertIn('77%', saved.page.locator('.slide.on').text_content())
                saved.page.evaluate('(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})',
                                    'cover')
                saved.page.wait_for_timeout(80)
                open_panel(saved)
                self.assertIn('Tricky "quote" </script> emoji 😀 عربي',
                              field(saved, 'Title').inner_text())
                fill_field(saved, 'Title', 'Edited again')
                self.assertIn('Edited again', saved.page.locator('.slide.on h1').inner_text())
                self.assertEqual(saved.errors, [])
            extracted = tmp / 'extracted'
            p = subprocess.run([sys.executable, str(helpers.SCRIPTS / 'build.py'),
                                '--extract', str(saved_path), '-o', str(extracted)],
                               capture_output=True, text=True, timeout=120)
            self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
            data = json.loads((extracted / 'deck.json').read_text(encoding='utf-8'))
            facts = json.loads((extracted / 'facts.json').read_text(encoding='utf-8'))
            self.assertEqual(data['title'], special)
            self.assertEqual(data['sections'][0]['slides'][2]['items'][1]['text'],
                             'Point </script> **bold** 😀 عربي')
            self.assertEqual(data['sections'][0]['slides'][11]['image'], 'images/pixel.png')
            self.assertEqual(facts['cut']['show'], '55% "q" </script>')
            self.assertEqual((extracted / 'custom.js').read_text(encoding='utf-8'), CUSTOM_JS)
            self.assertEqual((extracted / 'custom.css').read_text(encoding='utf-8'), CUSTOM_CSS)
            recovered_png = (extracted / 'images' / 'pixel.png').read_bytes()
            self.assertTrue(recovered_png.startswith(b'\x89PNG\r\n\x1a\n'))
            self.assertGreater(len(recovered_png), 0)
            rebuilt = tmp / 'rebuilt.html'
            p = subprocess.run([sys.executable, str(helpers.SCRIPTS / 'build.py'),
                                str(extracted), '-o', str(rebuilt)],
                               capture_output=True, text=True, timeout=180)
            self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
            with helpers.opened(rebuilt) as again:
                again.page.evaluate(
                    '(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})', 'cover')
                again.page.wait_for_timeout(80)
                self.assertIn(special, again.page.locator('.slide.on h1').inner_text())
                self.assertEqual(again.errors, [])

    def test_editing_off_without_notes_and_when_shared(self):
        deck = copy.deepcopy(DECK)
        for section in deck['sections']:
            for slide in section['slides']:
                slide.pop('notes', None)
        for slide in deck.get('backup', []):
            slide.pop('notes', None)
        with open_deck(deck=deck) as html, helpers.opened(html) as opened:
            opened.press('e')
            opened.page.wait_for_timeout(100)
            self.assertEqual(panel_name(opened), '')
            self.assertEqual(opened.errors, [])
        with open_deck() as html, helpers.opened(html) as opened:
            opened.page.evaluate('KIT.shared = true')
            opened.press('e')
            opened.page.wait_for_timeout(100)
            self.assertEqual(panel_name(opened), '')
            self.assertEqual(opened.errors, [])
        with tempfile.TemporaryDirectory(prefix='slides-kit-share-') as tmp:
            with open_deck() as html:
                shared = Path(tmp) / 'deck.html'
                shared.write_text(
                    html.read_text(encoding='utf-8').replace(
                        'window.KIT={};', 'window.KIT={shared:true};'),
                    encoding='utf-8')
            with helpers.opened(shared) as opened:
                opened.press('e')
                opened.page.wait_for_timeout(100)
                self.assertEqual(panel_name(opened), '')
                self.assertEqual(opened.errors, [])

    def test_all_slide_types_ltr_and_rtl(self):
        with open_deck() as html, helpers.opened(html) as deck:
            total = deck.page.evaluate('KIT.L.length')
            seen = set()
            for i in range(total):
                info = deck.page.evaluate(
                    '(i) => { KIT.show(i, {full: true}); return KIT.L[i].type; }', i)
                seen.add(info)
                open_panel(deck)
                count = deck.page.evaluate("document.querySelectorAll('.edit-text').length")
                self.assertGreater(count, 0, f'no fields for slide {i} type {info}')
                close_panel(deck)
            self.assertTrue(ALL_TYPES <= seen, f'missing types: {ALL_TYPES - seen}')
            auto_index = deck.page.evaluate('KIT.L.findIndex(slide => slide.auto)')
            self.assertGreaterEqual(auto_index, 0)
            deck.page.evaluate('(i) => KIT.show(i, {full: true})', auto_index)
            deck.page.wait_for_timeout(80)
            open_panel(deck)
            auto_labels = labels(deck)
            for wanted in ('Title', 'Speaker', 'Speaker notes'):
                self.assertIn(wanted, auto_labels)
            fill_field(deck, 'Speaker notes', 'Auto handover text')
            self.assertEqual(
                source(deck)['deck']['sections'][0]['handover_line'],
                'Auto handover text')
            self.assertEqual(deck.page.evaluate('(i) => KIT.L[i].notes', auto_index),
                             'Auto handover text')
            close_panel(deck)
            self.assertEqual(deck.errors, [])
        rtl_deck = copy.deepcopy(DECK)
        rtl_deck.update({
            'title': 'تحرير النص', 'subtitle': 'عرض قصير عن {{cut}}', 'event': 'يوم الاختبار',
            'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
            'names': ['ليلى حسن'],
        })
        rtl_deck['sections'][0]['title'] = 'القسم الأول'
        rtl_deck['sections'][0]['speaker'] = 'ليلى حسن'
        rtl_deck['sections'][0]['slides'][2].update({
            'title': 'ثلاث نقاط',
            'items': [
                {'icon': 'clock', 'head': 'أولًا', 'text': 'النص الأول'},
                {'icon': 'check', 'head': 'ثانيًا', 'text': 'النص الثاني {{cut}}'},
                {'icon': 'users', 'head': 'ثالثًا', 'text': 'النص الثالث **عريض**'}],
            'source': 'مصدر تجريبي', 'notes': 'ملاحظات المتحدث بالعربية.'})
        rtl_deck['sections'][0]['slides'][5].update({
            'title': 'أعمدة', 'caption': 'وصف الأعمدة', 'unit': '٪',
            'data': [{'label': 'الأول', 'value': 10}, {'label': 'الثاني', 'value': 20, 'hi': True}],
            'say': 'ملاحظة الرسم', 'source': 'مصدر', 'notes': 'ملاحظات الرسم.'})
        with tempfile.TemporaryDirectory(prefix='slides-kit-rtl-') as tmp:
            rtl_saved = Path(tmp) / 'deck-edited.html'
            with open_deck(deck=rtl_deck, style='bureau') as html, \
                    helpers.opened(html) as deck:
                self.assertEqual(deck.page.evaluate('document.documentElement.dir'), 'rtl')
                total = deck.page.evaluate('KIT.L.length')
                for i in range(total):
                    deck.page.evaluate('(i) => KIT.show(i, {full: true})', i)
                    open_panel(deck)
                    self.assertGreater(
                        deck.page.evaluate("document.querySelectorAll('.edit-text').length"), 0)
                    close_panel(deck)
                go(deck, 'points')
                open_panel(deck)
                fill_field(deck, 'النقطة ٢: النص', 'نص جديد {{cut}} بالعربية')
                self.assertIn('هذا الرقم يأتي من قائمة الحقائق',
                              deck.page.locator('.edit-legend').inner_text())
                self.assertIn('نص جديد', deck.page.locator('.slide.on').inner_text())
                self.assertIn('43%', deck.page.locator('.slide.on li').nth(1).inner_text())
                panel_box = deck.page.evaluate("""() => {
                  const card = document.querySelector('.panel-card');
                  const r = card.getBoundingClientRect();
                  return {l: r.left, t: r.top, r: r.right, b: r.bottom,
                          vw: innerWidth, vh: innerHeight,
                          overflow: card.scrollWidth - card.clientWidth};
                }""")
                self.assertGreaterEqual(panel_box['l'], -1)
                self.assertGreaterEqual(panel_box['t'], -1)
                self.assertLessEqual(panel_box['r'], panel_box['vw'] + 1)
                self.assertLessEqual(panel_box['b'], panel_box['vh'] + 1)
                self.assertLessEqual(panel_box['overflow'], 1)
                with deck.page.expect_download() as info:
                    deck.page.click('[data-act="save"]')
                info.value.save_as(rtl_saved)
                text = rtl_saved.read_text(encoding='utf-8')
                self.assertIn('نص جديد {{cut}} بالعربية', text)
                self.assertIn('<html lang="ar" dir="rtl">', text)
                self.assertEqual(deck.errors, [])
            with helpers.opened(rtl_saved) as again:
                again.page.evaluate(
                    '(id) => KIT.show(KIT.els.findIndex(e => e.id === id), {full: true})',
                    'points')
                again.page.wait_for_timeout(80)
                self.assertIn('نص جديد', again.page.locator('.slide.on').inner_text())
                self.assertEqual(again.errors, [])

    def test_panel_in_all_six_styles(self):
        styles = sorted(p.parent.name for p in (helpers.KIT / 'styles').glob('*/style.css'))
        self.assertEqual(len(styles), 6)
        for style in styles:
            with self.subTest(style=style):
                with open_deck(style=style) as html, helpers.opened(html) as deck:
                    go(deck, 'points')
                    open_panel(deck)
                    metrics = deck.page.evaluate("""() => {
                      const card = document.querySelector('.panel-card');
                      const panel = document.querySelector('#panel');
                      const fields = [...document.querySelectorAll('.edit-text')]
                        .filter(f => f.getClientRects().length);
                      const tags = [...document.querySelectorAll('.edit-fact-tag')];
                      const cardBox = card.getBoundingClientRect();
                      const outside = fields.filter(f => {
                        const r = f.getBoundingClientRect();
                        return r.left < cardBox.left - 1 || r.right > cardBox.right + 1;
                      }).length;
                      const cs = getComputedStyle(panel);
                      return {
                        display: cs.display, fields: fields.length,
                        outside, tags: tags.length,
                        overflow: card.scrollWidth - card.clientWidth,
                        card: [cardBox.left, cardBox.top, cardBox.right, cardBox.bottom],
                        vw: innerWidth, vh: innerHeight,
                        color: getComputedStyle(fields[0]).color,
                        cardColor: getComputedStyle(card).backgroundColor,
                        labelColor: getComputedStyle(document.querySelector('.edit-label')).color,
                        primary: getComputedStyle(document.querySelector('.edit-primary')).color,
                        primaryBg: getComputedStyle(document.querySelector('.edit-primary')).backgroundColor
                      };
                    }""")
                    self.assertEqual(metrics['display'], 'flex')
                    self.assertGreaterEqual(metrics['fields'], 3)
                    self.assertGreaterEqual(metrics['tags'], 1)
                    self.assertEqual(metrics['outside'], 0)
                    self.assertLessEqual(metrics['overflow'], 1)
                    self.assertGreaterEqual(metrics['card'][0], -1)
                    self.assertGreaterEqual(metrics['card'][1], -1)
                    self.assertLessEqual(metrics['card'][2], metrics['vw'] + 1)
                    self.assertLessEqual(metrics['card'][3], metrics['vh'] + 1)
                    card_rgb = parse_rgb(metrics['cardColor'])
                    self.assertGreaterEqual(
                        contrast_ratio(parse_rgb(metrics['color']), card_rgb), 4.5, style)
                    self.assertGreaterEqual(
                        contrast_ratio(parse_rgb(metrics['labelColor']), card_rgb), 4.5, style)
                    self.assertGreaterEqual(
                        contrast_ratio(parse_rgb(metrics['primary']),
                                       parse_rgb(metrics['primaryBg'])), 4.5, style)
                    close_panel(deck)
                    go(deck, 'chart')
                    open_panel(deck)
                    chart_metrics = deck.page.evaluate("""() => {
                      const card = document.querySelector('.panel-card');
                      const cardBox = card.getBoundingClientRect();
                      const fields = [...document.querySelectorAll('.edit-text')]
                        .filter(f => f.getClientRects().length);
                      const outside = fields.filter(f => {
                        const r = f.getBoundingClientRect();
                        return r.left < cardBox.left - 1 || r.right > cardBox.right + 1;
                      }).length;
                      return {fields: fields.length, outside};
                    }""")
                    self.assertGreaterEqual(chart_metrics['fields'], 5)
                    self.assertEqual(chart_metrics['outside'], 0)
                    self.assertEqual(deck.errors, [])

    def test_missing_letter_warning_and_saved_font(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-font-') as tmp:
            saved = Path(tmp) / 'deck-edited.html'
            with open_deck() as html, helpers.opened(html) as deck:
                go(deck, 'points')
                open_panel(deck)
                self.assertEqual(deck.page.locator('.edit-warning').inner_text(), '')
                control = field(deck, 'Title')
                control.click()
                deck.page.keyboard.press('End')
                deck.page.keyboard.insert_text(' Ж')
                deck.page.wait_for_timeout(120)
                warning = deck.page.locator('.edit-warning').inner_text()
                self.assertIn('This letter will show in a plain font', warning)
                self.assertIn('Ж', warning)
                deck.page.click('[data-act="undo"]')
                deck.page.wait_for_timeout(100)
                self.assertEqual(deck.page.locator('.edit-warning').inner_text(), '')
                control = field(deck, 'Title')
                control.click()
                deck.page.keyboard.press('End')
                deck.page.keyboard.insert_text(' Ω')
                deck.page.wait_for_timeout(120)
                self.assertIn('This letter will show in a plain font',
                              deck.page.locator('.edit-warning').inner_text())
                with deck.page.expect_download() as info:
                    deck.page.click('[data-act="save"]')
                info.value.save_as(saved)
                self.assertEqual(deck.errors, [])
            with helpers.opened(saved) as again:
                go(again, 'points')
                open_panel(again)
                control = field(again, 'Title')
                control.click()
                again.page.keyboard.press('End')
                again.page.keyboard.insert_text(' Ф')
                again.page.wait_for_timeout(120)
                warning = again.page.locator('.edit-warning').inner_text()
                self.assertIn('This letter will show in a plain font', warning)
                self.assertIn('Ф', warning)
                self.assertEqual(again.errors, [])


if __name__ == '__main__':
    unittest.main()
