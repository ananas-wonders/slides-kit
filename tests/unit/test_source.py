"""Tests for the source lane: build checks, escaping, page source and extract."""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
BUILD = SCRIPTS / 'build.py'
sys.path.insert(0, str(SCRIPTS))

from kit import page  # noqa: E402
from kit import schema  # noqa: E402
from kit.errors import KitError  # noqa: E402

PNG_B64 = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQ'
           'DwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
PNG = base64.b64decode(PNG_B64)
SOURCE_RE = re.compile(
    r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>', re.S)


def run_build(*args, cwd=None, env=None):
    merged = dict(os.environ, PYTHONIOENCODING='utf-8')
    merged.update(env or {})
    return subprocess.run(
        [sys.executable, str(BUILD), *map(str, args)],
        capture_output=True, text=True, encoding='utf-8', timeout=300,
        cwd=str(cwd) if cwd else None, env=merged)


def write_deck(folder, deck, extra=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, content in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding='utf-8')
    return folder


def tiny_deck(**extra):
    deck = {
        'title': 'Test deck',
        'minutes': 2,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A short note.'},
        ]}],
    }
    deck.update(extra)
    return deck


def read_source(html):
    match = SOURCE_RE.search(html)
    if not match:
        raise AssertionError('no deck-source found')
    return json.loads(match[1])


class BuildCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='slides-kit-source-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_must_findings_stop_build_and_force_builds_anyway(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'] = [{'id': 'broken', 'notes': 'no type here'}]
        folder = write_deck(self.root / 'broken', deck)
        out = self.root / 'out' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        text = (proc.stdout + proc.stderr).lower()
        self.assertIn('problem', text)
        self.assertIn('broken', text)
        self.assertIn('type', text)
        self.assertIn('--force', text)
        self.assertFalse(out.exists())

        proc = run_build(folder, '-o', out, '--force')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(out.exists())
        self.assertIn('building anyway', proc.stderr.lower())
        self.assertEqual(read_source(out.read_text(encoding='utf-8'))['deck']['sections'][0]
                         ['slides'][0], {'id': 'broken', 'notes': 'no type here'})

    def test_should_findings_are_counted_in_one_line(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'].append(
            {'id': 'idea', 'type': 'statement', 'text': 'A fact is {{x}}.'})
        folder = write_deck(self.root / 'should', deck,
                            {'facts.json': json.dumps({'x': {'value': 3}})})
        out = self.root / 'out' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        lines = [line for line in proc.stderr.splitlines() if 'should finding' in line]
        self.assertEqual(len(lines), 1, proc.stderr)
        self.assertIn('1 should finding', lines[0])

    def test_invalid_values_are_refused_and_values_are_escaped(self):
        for name, extra in (
            ('lang', {'lang': 'en"><script>window.__pwn=1</script>'}),
            ('dir', {'dir': 'up" onclick="x'}),
            ('accent', {'accent': 'red}</style><script>window.__pwn=1</script>'}),
        ):
            folder = write_deck(self.root / name, tiny_deck(**extra))
            out = self.root / 'bad' / f'{name}.html'
            proc = run_build(folder, '-o', out, '--force')
            self.assertEqual(proc.returncode, 2, name + proc.stdout + proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)
            self.assertFalse(out.exists())
            self.assertIn(name, proc.stderr.lower())

        title = 'A <b>& "quoted" talk</b>'
        deck = tiny_deck(title=title, lang='ar', dir='rtl')
        folder = write_deck(self.root / 'escaped', deck)
        out = self.root / 'ok' / 'escaped.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        html = out.read_text(encoding='utf-8')
        self.assertIn('<html lang="ar" dir="rtl">', html)
        self.assertIn('<title>A &lt;b&gt;&amp; &quot;quoted&quot; talk&lt;/b&gt;</title>', html)
        self.assertNotIn('<b>&', html)

    def test_notes_and_html_are_never_overwritten_when_not_kit_files(self):
        folder = write_deck(self.root / 'deck', tiny_deck())
        out = self.root / 'out' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        notes = out.parent / 'notes.md'
        self.assertTrue(notes.read_text(encoding='utf-8').startswith('# Speaker notes:'))
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        notes.write_text('PERSONAL NOTES\n', encoding='utf-8')
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('not made by slides-kit', proc.stderr)
        self.assertEqual(notes.read_text(encoding='utf-8'), 'PERSONAL NOTES\n')
        notes.unlink()

        other = self.root / 'other' / 'deck.html'
        other.parent.mkdir(parents=True)
        other.write_text('<html><body>my file</body></html>', encoding='utf-8')
        proc = run_build(folder, '-o', other)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('not made by slides-kit', proc.stderr)
        self.assertEqual(other.read_text(encoding='utf-8'),
                         '<html><body>my file</body></html>')
        self.assertFalse((other.parent / 'notes.md').exists())

    def test_licence_notices_brand_rule_and_no_engine_fallback(self):
        folder = write_deck(self.root / 'brand', tiny_deck(accent='#0A6E5C'))
        out = self.root / 'brand' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        html = out.read_text(encoding='utf-8')
        self.assertRegex(html, r'(?s)<!--.*?-->')
        self.assertIn('SIL Open Font License', html)
        self.assertIn('The Archivo Project Authors', html)
        self.assertIn('ISC License', html)
        self.assertIn('Lucide Icons and Contributors', html)
        self.assertIn('Feather', html)
        comment = re.search(r'<!--.*?-->', html, re.S)[0]
        self.assertLess(len(comment), 6000)
        rule = re.search(r'#stage\{[^}]*--brand:#0A6E5C[^}]*\}', html)[0]
        self.assertNotIn('--hi:', rule)
        self.assertNotIn('--hit:', rule)
        self.assertNotIn('--hi:', page.brand_css('#0A6E5C'))

        old_kit = page.KIT
        empty = self.root / 'empty-kit'
        (empty / 'engine').mkdir(parents=True)
        page.KIT = empty
        try:
            with self.assertRaises(KitError):
                page.engine_js()
            with self.assertRaises(KitError):
                page.engine_css()
        finally:
            page.KIT = old_kit

    def test_custom_code_with_closing_tags_is_not_injected_as_markup(self):
        raw_js = ("const S = \"</script><script>window.__pwn='js'</script>\";\n"
                  "window.__ran = S.length > 0;\n")
        raw_css = "/* </style><script>window.__pwn='css'</script> */\n.top{color:red}\n"
        folder = write_deck(self.root / 'custom', tiny_deck(),
                            {'custom.js': raw_js, 'custom.css': raw_css})
        out = self.root / 'custom' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        html = out.read_text(encoding='utf-8')
        self.assertNotIn('<script>window.__pwn', html)
        self.assertNotIn("</style><script>window.__pwn", html)
        source = read_source(html)
        self.assertEqual(source['custom_js'], raw_js)
        self.assertEqual(source['custom_css'], raw_css)

    def test_source_keeps_deck_as_written_and_stores_picture_once(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'].append({
            'id': 'pic', 'type': 'custom',
            'html': '<img alt="A picture" src="images/pic.png">',
        })
        folder = write_deck(self.root / 'pic', deck,
                            {'images/pic.png': PNG,
                             'custom.js': "KIT_ART.x=(w,h)=>'<img src=\"images/pic.png\">';\n"})
        out = self.root / 'pic' / 'deck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        html = out.read_text(encoding='utf-8')
        source = read_source(html)
        self.assertEqual(source['format'], 2)
        self.assertEqual(source['deck']['sections'][0]['slides'][1]['html'],
                         '<img alt="A picture" src="images/pic.png">')
        self.assertEqual(source['custom_js'],
                         "KIT_ART.x=(w,h)=>'<img src=\"images/pic.png\">';\n")
        self.assertNotIn('data:image', json.dumps(source['deck']))
        self.assertEqual([a['path'] for a in source['assets']], ['images/pic.png'])
        data = source['assets'][0]['data']
        self.assertTrue(data.startswith('data:image/png;base64,'))
        self.assertEqual(html.count(data), 1)
        self.assertEqual(base64.b64decode(data.split(',', 1)[1]), PNG)

    def test_language_fills_dir_and_kit_words_for_a_deck(self):
        deck = tiny_deck(title='مرحبا', lang='ar', dir='rtl')
        folder = write_deck(self.root / 'arabic', deck)
        out = self.root / 'arabic' / 'out.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        source = read_source(out.read_text(encoding='utf-8'))
        self.assertEqual(source['deck']['words']['keyBack'], 'رجوع')
        self.assertEqual(source['deck']['words']['breakBack'], 'تعود القاعة عند')
        plain = tiny_deck(title='Bonjour', lang='fr')
        folder = write_deck(self.root / 'french', plain)
        out = self.root / 'french' / 'out.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        html = out.read_text(encoding='utf-8')
        self.assertIn('<html lang="fr" dir="ltr">', html)
        source = read_source(html)
        self.assertEqual(source['deck']['words']['keyBack'], 'Retour')

    def test_minified_build_leaves_unused_parts_and_other_styles_out(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'] += [
            {'id': 'bar', 'type': 'chart', 'title': 'Cost', 'data': [{'label': 'A', 'value': 2}],
             'notes': 'Say it.'},
            {'id': 'tbl', 'type': 'table', 'title': 'Numbers', 'columns': ['A'],
             'rows': [[1]], 'notes': 'Read it.'},
        ]
        folder = write_deck(self.root / 'min', deck)
        plain_out = self.root / 'min' / 'plain.html'
        proc = run_build(folder, '-o', plain_out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        readable_out = self.root / 'min' / 'readable.html'
        proc = run_build(folder, '-o', readable_out, '--readable')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        plain = plain_out.read_text(encoding='utf-8')
        readable = readable_out.read_text(encoding='utf-8')
        self.assertLess(len(plain), len(readable) - 2000)
        self.assertIn('/*', readable)
        engine = re.findall(r'<script>(.*?)</script>', plain, re.S)[-1]
        self.assertNotIn('/*', engine)
        self.assertIn('PART.chart', engine)
        self.assertIn('PART.table', engine)
        self.assertNotIn('PART.explore', engine)
        self.assertNotIn('PART.quiz', engine)
        self.assertNotIn('PART.vote', engine)
        self.assertIn('#stage.style-bureau', plain)
        self.assertNotIn('#stage.style-stage .', plain)  # rules shared by all styles may name it
        self.assertIn('PART.explore', re.findall(r'<script>(.*?)</script>', readable, re.S)[-1])

    def test_same_input_gives_same_bytes_across_hash_seeds(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'].append({
            'id': 'points', 'type': 'points', 'title': 'Things',
            'items': [{'icon': 'check', 'head': 'One'},
                      {'icon': 'clock', 'head': 'Two'}],
        })
        folder = write_deck(self.root / 'hash', deck)
        one = self.root / 'hash' / 'one.html'
        two = self.root / 'hash' / 'two.html'
        for seed, out in (('1', one), ('2', two)):
            proc = run_build(folder, '-o', out, env={'PYTHONHASHSEED': seed})
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(one.read_bytes(), two.read_bytes())
        html = one.read_text(encoding='utf-8')
        match = re.search(r'window\.KIT_ICONS=(\{.*?\});', html)
        self.assertIsNotNone(match)
        keys = list(json.loads(match[1]))
        self.assertEqual(keys, sorted(keys))

    def test_symlinked_source_file_is_refused(self):
        if not hasattr(os, 'symlink'):
            self.skipTest('this system has no symlinks')
        folder = write_deck(self.root / 'linked', tiny_deck())
        outside = self.root / 'outside.js'
        outside.write_text('window.__outside = 1;\n', encoding='utf-8')
        try:
            os.symlink(outside, folder / 'custom.js')
        except OSError:
            self.skipTest('could not make a symlink here')
        out = self.root / 'linked.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('link', proc.stderr.lower())
        self.assertFalse(out.exists())
        self.assertEqual(outside.read_text(encoding='utf-8'), 'window.__outside = 1;\n')

    def test_new_makes_a_valid_two_minute_starter(self):
        folder = self.root / 'my-deck'
        proc = run_build('--new', folder)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((folder / 'deck.json').exists())
        deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
        self.assertEqual(deck.get('minutes'), 2)
        self.assertEqual(schema.validate(deck, {}), [])
        out = folder / 'out' / 'starter.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(out.exists())

        before = (folder / 'deck.json').read_bytes()
        proc = run_build('--new', folder)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('already has something', proc.stderr)
        self.assertEqual((folder / 'deck.json').read_bytes(), before)


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='slides-kit-extract-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _built(self, name='deck', deck=None, extra=None, style=None):
        folder = write_deck(self.root / name, deck or tiny_deck(), extra)
        out = self.root / f'{name}.html'
        args = [folder, '-o', out]
        if style:
            args += ['--style', style]
        proc = run_build(*args)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return folder, out

    def test_nonempty_folder_is_refused_with_a_free_name(self):
        _folder, html = self._built()
        out = self.root / 'recovered-deck'
        out.mkdir()
        keep = out / 'keep.txt'
        keep.write_text('keep me', encoding='utf-8')
        proc = run_build('--extract', html, '-o', out)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn('recovered-deck-2', proc.stderr)
        self.assertIn('--force', proc.stderr)
        self.assertTrue(keep.exists())
        self.assertFalse((out / 'deck.json').exists())

        free = self.root / 'recovered-deck-2'
        proc = run_build('--extract', html, '-o', free)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((free / 'deck.json').exists())

    def test_force_moves_old_files_to_before_extract(self):
        _folder, html = self._built()
        out = self.root / 'forced'
        out.mkdir()
        (out / 'deck.json').write_text('OLD DECK', encoding='utf-8')
        (out / 'images').mkdir()
        (out / 'images' / 'old.png').write_text('OLD PIC', encoding='utf-8')
        proc = run_build('--extract', html, '-o', out, '--force')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual((out / 'before-extract' / 'deck.json').read_text(encoding='utf-8'),
                         'OLD DECK')
        self.assertEqual((out / 'before-extract' / 'images' / 'old.png').read_text(
            encoding='utf-8'), 'OLD PIC')
        self.assertNotEqual((out / 'deck.json').read_text(encoding='utf-8'), 'OLD DECK')
        self.assertIn('before-extract', proc.stdout)

    def test_file_names_from_the_page_never_leave_the_folder(self):
        source = {
            'format': 2, 'kit': 'test', 'deck': {'title': 'Craft', 'sections': []},
            'facts': {}, 'custom_js': '', 'custom_css': '',
            'assets': [
                {'path': '../escape.png', 'data': 'data:image/png;base64,' + PNG_B64},
                {'path': '..\\escape2.png', 'data': 'data:image/png;base64,' + PNG_B64},
                {'path': '/tmp/abs-escape.png', 'data': 'data:image/png;base64,' + PNG_B64},
                {'path': 'deck.json', 'data': 'data:image/png;base64,' + PNG_B64},
                {'path': 'images/ok.png', 'data': 'data:image/png;base64,' + PNG_B64},
            ],
        }
        html = self.root / 'craft.html'
        html.write_text(
            '<script type="application/json" id="deck-source">'
            + json.dumps(source).replace('<', '\\u003c') + '</script>', encoding='utf-8')
        out = self.root / 'safe-out'
        proc = run_build('--extract', html, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((out / 'images' / 'ok.png').exists())
        self.assertFalse((self.root / 'escape.png').exists())
        self.assertFalse((self.root / 'escape2.png').exists())
        self.assertEqual(json.loads((out / 'deck.json').read_text(encoding='utf-8'))['title'],
                         'Craft')
        self.assertIn('Could not restore:', proc.stdout)
        self.assertIn('escape.png', proc.stdout)
        self.assertIn('outside the folder', proc.stdout.lower())

    def test_version_one_pictures_become_files_again(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'].append({
            'id': 'cust', 'type': 'custom',
            'html': '<img alt="inline" src="data:image/png;base64,' + PNG_B64 + '">',
        })
        custom_js = "KIT_ART.p=(w,h)=>'<img src=\"images/hill.png\">';\n"
        custom_css = "body{background:url(images/bg.png)}\n"
        old_inlined_js = custom_js.replace(
            'images/hill.png', 'data:image/png;base64,' + PNG_B64)
        old_inlined_css = custom_css.replace(
            'images/bg.png', 'data:image/png;base64,' + PNG_B64)
        source = {
            'kit': '1.0.0', 'deck': deck, 'facts': {},
            'custom_js': custom_js, 'custom_css': custom_css,
        }
        html = (
            '<!DOCTYPE html><html lang="en"><head><style>' + old_inlined_css
            + '</style></head><body><main id="stage"></main>'
            '<script type="application/json" id="deck-source">'
            + json.dumps(source).replace('<', '\\u003c') + '</script>'
            '<script>' + old_inlined_js + '</script></body></html>'
        )
        old_html = self.root / 'old.html'
        old_html.write_text(html, encoding='utf-8')
        out = self.root / 'old-back'
        proc = run_build('--extract', old_html, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        deck_back = json.loads((out / 'deck.json').read_text(encoding='utf-8'))
        img = deck_back['sections'][0]['slides'][1]['html']
        self.assertNotIn('data:image', img)
        file_path = re.search(r'src="([^"]+)"', img)[1]
        self.assertTrue((out / file_path).exists())
        self.assertEqual((out / file_path).read_bytes(), PNG)
        self.assertTrue((out / 'images' / 'hill.png').exists())
        self.assertEqual((out / 'images' / 'hill.png').read_bytes(), PNG)
        self.assertTrue((out / 'images' / 'bg.png').exists())
        self.assertIn('images/hill.png', (out / 'custom.js').read_text(encoding='utf-8'))
        self.assertIn('images/bg.png', (out / 'custom.css').read_text(encoding='utf-8'))
        rebuilt = self.root / 'old-rebuilt.html'
        proc = run_build(out, '-o', rebuilt)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('data:image/png;base64,' + PNG_B64,
                      rebuilt.read_text(encoding='utf-8'))

    def test_brand_file_is_restored_and_rebuilds_the_same_page(self):
        deck = tiny_deck()
        deck['brand'] = 'brand.json'
        brand = {'accent': '#0A6E5C', 'footer': 'Test footer',
                 'logo': 'images/logo.png', 'logo_alt': 'Logo'}
        folder = write_deck(self.root / 'branddeck', deck,
                            {'brand.json': json.dumps(brand, indent=2),
                             'images/logo.png': PNG})
        out = self.root / 'branddeck.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        back = self.root / 'brand-back'
        proc = run_build('--extract', out, '-o', back)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((back / 'brand.json').exists())
        self.assertTrue((back / 'images' / 'logo.png').exists())
        again = self.root / 'brand-again.html'
        proc = run_build(back, '-o', again)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(out.read_bytes(), again.read_bytes())

    def test_inline_brand_is_extracted_and_rebuilds_the_same_page(self):
        deck = tiny_deck()
        deck['brand'] = {'accent': '#0A6E5C', 'footer': 'Inline footer'}
        folder = write_deck(self.root / 'inline-brand', deck)
        out = self.root / 'inline-brand.html'
        proc = run_build(folder, '-o', out)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        back = self.root / 'inline-brand-back'
        proc = run_build('--extract', out, '-o', back)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue((back / 'brand.json').exists())
        self.assertEqual(json.loads((back / 'deck.json').read_text(encoding='utf-8'))['brand'],
                         deck['brand'])
        again = self.root / 'inline-brand-again.html'
        proc = run_build(back, '-o', again)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(out.read_bytes(), again.read_bytes())

    def test_roundtrip_examples_stress_and_awkward_names(self):
        decks = [KIT / 'examples' / name
                 for name in ('borrow-shop', 'one-line-or-three', 'water-week')]
        decks.append(KIT / 'tests' / 'stress')

        awkward = self.root / 'awkward deck (v2)'
        awkward_deck = tiny_deck(title='Awkward names & characters')
        awkward_deck['sections'][0]['slides'].append({
            'id': 'pic', 'type': 'custom',
            'html': '<img alt="first" src="images/My Photo (1).png">',
        })
        awkward_deck['sections'][0]['slides'].append({
            'id': 'pic2', 'type': 'custom',
            'html': '<img alt="second" src="images/sub dir/Ünïcode & stuff.png">',
        })
        write_deck(awkward, awkward_deck, {
            'images/My Photo (1).png': PNG,
            'images/sub dir/Ünïcode & stuff.png': PNG,
            'custom.js': "KIT_ART.photo=(w,h)=>'<img src=\"images/My Photo (1).png\">';\n",
            'custom.css': '.t-cover{background-image:url("images/My Photo (1).png")}\n',
        })
        decks.append(awkward)

        for index, folder in enumerate(decks):
            with self.subTest(deck=folder.name):
                first = self.root / f'rt-{index}-a.html'
                proc = run_build(folder, '-o', first)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                back = self.root / f'rt-{index}-back'
                proc = run_build('--extract', first, '-o', back)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn('Could not restore: nothing', proc.stdout)
                second = self.root / f'rt-{index}-b.html'
                proc = run_build(back, '-o', second)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(first.read_bytes(), second.read_bytes(),
                                 f'{folder.name} did not rebuild byte for byte')
                self.assertTrue((back / 'deck.json').exists())
                self.assertTrue((back / 'facts.json').exists())
                self.assertTrue((back / 'custom.js').exists()
                                or not (folder / 'custom.js').exists())
        self.assertTrue((self.root / 'rt-4-back' / 'images' / 'My Photo (1).png').exists())
        self.assertTrue((self.root / 'rt-4-back' / 'images' / 'sub dir' /
                         'Ünïcode & stuff.png').exists())
        self.assertTrue((self.root / 'rt-3-back' / 'images' / 'hill.jpg').exists())


if __name__ == '__main__':
    unittest.main()
