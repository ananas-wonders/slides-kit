"""Unit tests for the shared scripts package (wave 1, w1-scripts)."""
import asyncio
import math
import contextlib
import importlib.util
import io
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
sys.path.insert(0, str(SCRIPTS))

from kit import browser as browser_module  # noqa: E402
from kit import brand, fonts, page  # noqa: E402
from kit.errors import KitError  # noqa: E402



def _run(script, *args, cwd=None, env=None):
    merged = dict(os.environ)
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script)] + [str(a) for a in args],
        cwd=str(cwd) if cwd else None, env=merged, capture_output=True, text=True,
    )


def _write_deck(folder, deck, extra=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    for name, text in (extra or {}).items():
        (folder / name).write_text(text, encoding='utf-8')
    return folder


def _tiny_deck(**extra):
    deck = {
        'title': 'Test deck',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A short note for the speaker.'},
        ]}],
    }
    deck.update(extra)
    return deck


class EngineJoinTests(unittest.TestCase):
    def setUp(self):
        self.old_kit = page.KIT
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        page.KIT = self.root

    def tearDown(self):
        page.KIT = self.old_kit
        self.tmp.cleanup()

    def test_joins_src_and_css_in_name_order(self):
        src = self.root / 'engine' / 'src'
        css = self.root / 'engine' / 'css'
        src.mkdir(parents=True)
        css.mkdir(parents=True)
        (src / '10-b.js').write_text('b();', encoding='utf-8')
        (src / '00-a.js').write_text('a();', encoding='utf-8')
        (css / '20-b.css').write_text('b{}', encoding='utf-8')
        (css / '00-a.css').write_text('a{}', encoding='utf-8')
        self.assertEqual(page.engine_js(), "(()=>{'use strict';\na();\nb();\n})();")
        self.assertEqual(page.engine_css(), 'a{}\nb{}')

    def test_missing_engine_is_a_kit_error(self):
        engine = self.root / 'engine'
        engine.mkdir()
        with self.assertRaises(KitError):
            page.engine_js()
        with self.assertRaises(KitError):
            page.engine_css()


class BrandTests(unittest.TestCase):
    def _vars(self, css):
        return dict(re.findall(r'--(brand(?:-ink|-lit(?:-[a-z-]+)?|-on)?):([^;}]+)', css))

    def test_brand_variables_are_readable_and_keep_hue(self):
        accents = ['#0A6E5C', '#F2C94C', '#7F7F7F', '#D23B22', '#123456', '#abc']
        for accent in accents:
            css = page.brand_css(accent)
            values = self._vars(css)
            required = {'brand', 'brand-ink', 'brand-lit', 'brand-on'}
            self.assertTrue(required <= set(values), (accent, values))
            brand_rgb, _ = brand._parse_colour(values['brand'], 'brand')
            ink_rgb, _ = brand._parse_colour(values['brand-ink'], 'brand-ink')
            lit_rgb, _ = brand._parse_colour(values['brand-lit'], 'brand-lit')
            on_rgb, _ = brand._parse_colour(values['brand-on'], 'brand-on')
            self.assertGreaterEqual(brand._contrast(ink_rgb, brand.WHITE), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(lit_rgb, brand.DARK), 4.5, accent)
            self.assertGreaterEqual(brand._contrast(on_rgb, brand_rgb), 4.5, accent)
            _, a0, b0 = brand._rgb_to_oklab(brand_rgb)
            chroma0 = (a0 * a0 + b0 * b0) ** .5
            for rgb in (ink_rgb, lit_rgb):
                _, a1, b1 = brand._rgb_to_oklab(rgb)
                if chroma0 > .03 and (a1 * a1 + b1 * b1) ** .5 > .03:
                    h0 = math.atan2(b0, a0)
                    h1 = math.atan2(b1, a1)
                    delta = abs((h1 - h0 + math.pi) % (2 * math.pi) - math.pi)
                    self.assertLess(math.degrees(delta), 12, accent)

    def test_accent_text_wins_for_brand_ink_and_no_legacy_vars(self):
        css = page.brand_css('#0A6E5C', '#052E26')
        values = self._vars(css)
        self.assertEqual(values['brand-ink'], '#052E26')
        self.assertNotIn('--hi:', css)
        self.assertNotIn('--hit:', css)

    def test_no_accent_has_no_rule(self):
        self.assertEqual(page.brand_css(None), '')
        self.assertEqual(page.brand_css(''), '')

    def test_bad_accent_is_a_kit_error(self):
        for value in ['banana', '#12', '#12345', 'red', 12, []]:
            with self.assertRaises(KitError):
                page.brand_css(value)
        with self.assertRaises(KitError):
            page.brand_css('#0A6E5C', 'not-a-colour')


class CommandErrorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def assert_kit_error(self, proc, *fragments):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        for fragment in fragments:
            self.assertIn(fragment, proc.stderr.lower())

    def test_build_input_errors(self):
        missing = self.root / 'missing'
        proc = _run('build.py', missing, cwd=self.root)
        self.assert_kit_error(proc, 'not found')

        as_file = _write_deck(self.root / 'as-file', _tiny_deck())
        proc = _run('build.py', as_file / 'deck.json', cwd=self.root)
        self.assert_kit_error(proc, 'file', 'folder')

        bad_json = self.root / 'bad-json'
        bad_json.mkdir()
        (bad_json / 'deck.json').write_text('{"title": \n bad}', encoding='utf-8')
        proc = _run('build.py', bad_json, cwd=self.root)
        self.assert_kit_error(proc, 'line', 'column')

        no_title = _write_deck(self.root / 'no-title', {'sections': []})
        proc = _run('build.py', no_title, cwd=self.root)
        self.assert_kit_error(proc, 'title')

        no_sections = _write_deck(self.root / 'no-sections', {'title': 'x'})
        proc = _run('build.py', no_sections, cwd=self.root)
        self.assert_kit_error(proc, 'sections')

        deck = _write_deck(self.root / 'deck', _tiny_deck())
        proc = _run('build.py', deck, '--style', 'nope', cwd=self.root)
        self.assert_kit_error(proc, 'unknown style', 'nope')

        no_image = _write_deck(
            self.root / 'no-image', _tiny_deck(),
            {'custom.css': 'body{background:url(images/gone.png)}'},
        )
        proc = _run('build.py', no_image, cwd=self.root)
        self.assert_kit_error(proc, 'missing image', 'images/gone.png')

        bad_accent = _write_deck(self.root / 'bad-accent', _tiny_deck(accent='banana'))
        proc = _run('build.py', bad_accent, cwd=self.root)
        self.assert_kit_error(proc, 'not a colour', 'banana')

        bad_facts = _write_deck(self.root / 'bad-facts', _tiny_deck(),
                                {'facts.json': '{"x": 1,,}'})
        proc = _run('build.py', bad_facts, cwd=self.root)
        self.assert_kit_error(proc, 'line', 'column', 'facts.json')

    def test_package_and_extract_output_folder_errors(self):
        proc = _run('package.py', '-o', self.root / 'missing-folder', cwd=self.root)
        self.assert_kit_error(proc, 'not found')

        out_file = self.root / 'not-a-folder'
        out_file.write_text('x', encoding='utf-8')
        proc = _run('package.py', '-o', out_file, cwd=self.root)
        self.assert_kit_error(proc, 'file', 'folder')

        deck = _write_deck(self.root / 'deck', _tiny_deck())
        html = self.root / 'built' / 'deck.html'
        proc = _run('build.py', deck, '-o', html, cwd=self.root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = _run('build.py', '--extract', html, '-o', out_file, cwd=self.root)
        self.assert_kit_error(proc, 'file', 'folder')

    def test_extract_errors(self):
        missing = self.root / 'missing.html'
        proc = _run('build.py', '--extract', missing, '-o', self.root / 'back', cwd=self.root)
        self.assert_kit_error(proc, 'not found')

        plain = self.root / 'plain.html'
        plain.write_text('<html></html>', encoding='utf-8')
        proc = _run('build.py', '--extract', plain, '-o', self.root / 'back', cwd=self.root)
        self.assert_kit_error(proc, 'not made with slides-kit')

        broken = self.root / 'broken.html'
        broken.write_text(
            '<script type="application/json" id="deck-source">{bad}</script>', encoding='utf-8')
        proc = _run('build.py', '--extract', broken, '-o', self.root / 'back', cwd=self.root)
        self.assert_kit_error(proc, 'line', 'column')

    def test_lint_and_picker_input_errors(self):
        deck = _write_deck(self.root / 'deck', _tiny_deck())
        proc = _run('lint.py', self.root / 'missing', cwd=self.root)
        self.assert_kit_error(proc, 'not found')
        proc = _run('lint.py', deck / 'deck.json', cwd=self.root)
        self.assert_kit_error(proc, 'file', 'folder')
        bad = self.root / 'bad'
        bad.mkdir()
        (bad / 'deck.json').write_text('{"title":\n}', encoding='utf-8')
        proc = _run('lint.py', bad, cwd=self.root)
        self.assert_kit_error(proc, 'line', 'column')

        proc = _run('picker.py', self.root / 'missing', '-o', self.root / 'pick', cwd=self.root)
        self.assert_kit_error(proc, 'not found')
        proc = _run('picker.py', deck / 'deck.json', '-o', self.root / 'pick', cwd=self.root)
        self.assert_kit_error(proc, 'file', 'folder')
        no_title = _write_deck(self.root / 'no-title', {'sections': []})
        proc = _run('picker.py', no_title, '-o', self.root / 'pick', cwd=self.root)
        self.assert_kit_error(proc, 'title')
        proc = _run('picker.py', deck, '--styles', 'nope', '-o', self.root / 'pick', cwd=self.root)
        self.assert_kit_error(proc, 'unknown style', 'nope')

    def test_browser_commands_missing_file(self):
        for script, args in (
            ('shots.py', []),
            ('export.py', ['--pdf']),
            ('rehearse.py', []),
        ):
            proc = _run(script, self.root / 'missing.html', *args, cwd=self.root)
            self.assert_kit_error(proc, 'not found')

    def test_accent_build_emits_brand_variables_from_another_folder(self):
        deck = _write_deck(self.root / 'accent-deck', _tiny_deck(accent='#0A6E5C'))
        elsewhere = self.root / 'somewhere' / 'else'
        elsewhere.mkdir(parents=True)
        proc = _run('build.py', deck, '-o', self.root / 'out' / 'deck.html', cwd=elsewhere)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        html = (self.root / 'out' / 'deck.html').read_text(encoding='utf-8')
        self.assertIn('--brand:#0A6E5C', html)
        self.assertIn('--brand-ink:', html)
        self.assertIn('--brand-lit:', html)
        self.assertIn('--brand-on:', html)
        rule = re.search(r'#stage\{[^}]*--brand:#0A6E5C[^}]*\}', html)[0]
        self.assertNotIn('--hi:', rule)
        self.assertNotIn('--hit:', rule)

    def test_build_without_accent_has_no_brand_rule(self):
        deck = _write_deck(self.root / 'plain-deck', _tiny_deck())
        proc = _run('build.py', deck, '-o', self.root / 'out' / 'deck.html', cwd=self.root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        html = (self.root / 'out' / 'deck.html').read_text(encoding='utf-8')
        # a style may name the variable with its own colour as the default, but nothing sets it
        self.assertNotRegex(html, r'--brand(-ink|-lit|-on)?\s*:')
        self.assertTrue((self.root / 'out' / 'notes.md').exists())


class OptionalPackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.deck = _write_deck(self.root / 'deck', _tiny_deck())

    def tearDown(self):
        self.tmp.cleanup()

    def _stub(self, module):
        folder = self.root / ('stub-' + module)
        package = folder / module
        package.mkdir(parents=True)
        (package / '__init__.py').write_text('raise ImportError("blocked")\n', encoding='utf-8')
        return {'PYTHONPATH': str(folder)}

    def test_missing_fonttools_builds_whole_fonts_with_one_message(self):
        env = self._stub('fontTools')
        out = self.root / 'whole.html'
        proc = _run('build.py', self.deck, '-o', out, cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('whole fonts', proc.stderr.lower())
        self.assertIn(f'{sys.executable} -m pip install fonttools', proc.stderr)
        self.assertEqual(proc.stderr.count('whole fonts'), 1)
        self.assertTrue(out.exists())

    def test_missing_brotli_builds_whole_fonts_with_one_message(self):
        if not importlib.util.find_spec('fontTools'):
            self.skipTest('fontTools is not installed')
        env = self._stub('brotli')
        out = self.root / 'whole.html'
        proc = _run('build.py', self.deck, '-o', out, cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('whole fonts', proc.stderr.lower())
        self.assertIn(f'{sys.executable} -m pip install brotli', proc.stderr)
        self.assertEqual(proc.stderr.count('whole fonts'), 1)
        self.assertTrue(out.exists())

    def test_whole_fonts_message_is_said_once_per_process(self):
        old = fonts._WHOLE_FONTS_NOTE_SHOWN
        fonts._WHOLE_FONTS_NOTE_SHOWN = False
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                fonts._note_whole_fonts([('fontTools', 'fonttools')])
                fonts._note_whole_fonts([('fontTools', 'fonttools')])
            self.assertEqual(err.getvalue().count('whole fonts'), 1)
        finally:
            fonts._WHOLE_FONTS_NOTE_SHOWN = old

    def test_missing_playwright_names_install_command(self):
        html = self.root / 'deck.html'
        html.write_text('<html></html>', encoding='utf-8')
        env = self._stub('playwright')
        for script, extra in (('shots.py', ['-o', self.root / 'shots']),
                              ('rehearse.py', []), ('export.py', ['--pdf'])):
            proc = _run(script, html, *extra, cwd=self.root, env=env)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)
            self.assertIn(f'{sys.executable} -m pip install playwright', proc.stderr)

    def test_picker_without_playwright_reports_install_command(self):
        env = self._stub('playwright')
        out = self.root / 'pick'
        proc = _run('picker.py', '--title', 'Test deck', '--styles', 'bureau',
                    '-o', out, cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertIn(f'{sys.executable} -m pip install playwright', proc.stderr)
        self.assertFalse((out / 'bureau.html').exists(), 'a full deck holds private notes')

    def test_missing_pillow_names_install_command(self):
        if not importlib.util.find_spec('playwright'):
            self.skipTest('Playwright is not installed')
        env = self._stub('PIL')
        html = self.root / 'deck.html'
        html.write_text('<html></html>', encoding='utf-8')
        proc = _run('shots.py', html, '-o', self.root / 'shots', cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertIn(f'{sys.executable} -m pip install Pillow', proc.stderr)

    def test_missing_python_pptx_names_install_command(self):
        if not (importlib.util.find_spec('playwright') and importlib.util.find_spec('PIL')):
            self.skipTest('Playwright or Pillow is not installed')
        env = self._stub('pptx')
        html = self.root / 'deck.html'
        html.write_text('<html></html>', encoding='utf-8')
        proc = _run('export.py', html, '--pptx', cwd=self.root, env=env)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertIn(f'{sys.executable} -m pip install python-pptx', proc.stderr)

    def test_missing_chromium_names_install_command(self):
        class Chromium:
            async def launch(self):
                raise RuntimeError("Executable doesn't exist at /tmp/no-chromium")

        class Playwright:
            chromium = Chromium()

        class Manager:
            async def __aenter__(self):
                return Playwright()

            async def __aexit__(self, *args):
                return False

        class API:
            @staticmethod
            def async_playwright():
                return Manager()

        old = browser_module.require_playwright
        browser_module.require_playwright = lambda *a, **k: API

        async def go():
            async with browser_module.open_browser():
                pass

        try:
            with self.assertRaises(KitError) as caught:
                asyncio.run(go())
        finally:
            browser_module.require_playwright = old
        self.assertIn(f'{sys.executable} -m playwright install chromium', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
