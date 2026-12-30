"""Small shared tools for slides-kit tests. Each helper has one example below.

Unit tests can import this file with the standard library alone: Playwright is
imported only inside `opened`.
"""
import contextlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
SCRIPTS = KIT / 'scripts'


def styles():
    """The style names, read from the folders in styles/ (never written by hand).

    Example:
        for style in helpers.styles():
            with helpers.built(deck, style=style) as html:
                ...
    """
    return tuple(sorted(p.parent.name for p in (KIT / 'styles').glob('*/style.css')))


def _tail(text):
    return (text or '').strip()[-600:]


def _run_build(src, out, style):
    cmd = [sys.executable, str(SCRIPTS / 'build.py'), str(src), '-o', str(out)]
    if style:
        cmd += ['--style', style]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if p.returncode:
        raise RuntimeError(f'build failed ({p.returncode}):\n{_tail(p.stderr or p.stdout)}')
    if not out.exists():
        raise RuntimeError(f'build did not write {out}:\n{_tail(p.stdout)}')


@contextlib.contextmanager
def built(deck, facts=None, files=None, style=None):
    """Build a deck from a dict (or a deck folder) in a temp folder removed afterwards.

    Example:
        deck = {'title': 'Demo', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'Hello there.'}]}]}
        with helpers.built(deck, style='bureau') as html:
            print(html)
    """
    tmp = Path(tempfile.mkdtemp(prefix='slides-kit-test-'))
    try:
        src = tmp / 'deck'
        if isinstance(deck, (str, Path)):
            shutil.copytree(Path(deck), src)
        else:
            src.mkdir()
            (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
            if facts is not None:
                (src / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
            for name, content in (files or {}).items():
                p = src / name
                p.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    p.write_bytes(content)
                else:
                    p.write_text(content, encoding='utf-8')
        out = tmp / 'deck.html'
        _run_build(src, out, style)
        yield out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def lint(deck, timeout=60):
    """Run scripts/lint.py on a deck folder and return (exit_code, findings).

    Example:
        code, findings = helpers.lint(KIT / 'tests' / 'planted-words')
        assert code == 1 and any(f['level'] == 'must' for f in findings)
    """
    with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
        out = Path(d) / 'lint.json'
        p = subprocess.run(
            [sys.executable, str(SCRIPTS / 'lint.py'), str(deck), '--json', str(out)],
            capture_output=True, text=True, timeout=timeout)
        findings = json.loads(out.read_text(encoding='utf-8')) if out.exists() else []
        if not out.exists():
            findings = [{'level': 'must', 'slide': '-', 'problem': _tail(p.stderr or p.stdout)}]
        return p.returncode, findings


def play(deck, style=None, timeout=300):
    """Build a deck (dict or folder) and run scripts/rehearse.py; returns (exit_code, findings).

    Example:
        code, findings = helpers.play(KIT / 'tests' / 'planted-play', 'bureau')
        assert code == 1 and any(f['level'] == 'must' for f in findings)
    """
    with built(deck, style=style) as html:
        report = html.with_name('rehearse.json')
        try:
            p = subprocess.run(
                [sys.executable, str(SCRIPTS / 'rehearse.py'), str(html), '--json', str(report)],
                capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            msg = f'rehearse did not finish in {timeout} seconds'
            return 1, [{'level': 'must', 'slide': '-', 'problem': msg}]
        if report.exists():
            findings = json.loads(report.read_text(encoding='utf-8'))
        else:
            findings = [{'level': 'must', 'slide': '-', 'problem': _tail(p.stderr or p.stdout)}]
        return p.returncode, findings


class OpenDeck:
    """A deck open in Chromium. See `opened` for the example."""

    def __init__(self, page):
        self.page = page
        self.errors = []
        self.requests = []

    def state(self):
        """Return KIT.state() as a dict."""
        return self.page.evaluate('KIT.state()')

    def press(self, *keys):
        """Press keys in order; with no key, press Space."""
        for key in (keys or ('Space',)):
            self.page.keyboard.press(key)

    def shot(self, slide_id, path=None):
        """Show a slide by id in its finished state and return its PNG bytes; save to `path` if given."""
        index = self.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', slide_id)
        if index < 0:
            ids = self.page.evaluate('KIT.els.map(e => e.id)')
            raise AssertionError(f'no slide with id {slide_id!r}; slide ids are {ids}')
        self.page.evaluate('(i) => KIT.show(i, {full: true})', index)
        self.page.wait_for_timeout(120)
        png = self.page.screenshot()
        if path:
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(png)
        return png


@contextlib.contextmanager
def opened(html, viewport=(1920, 1080), reduce_motion=False):
    """Open a built deck in Chromium; `.errors` collects page and console errors.

    Example:
        with helpers.built(deck) as html, helpers.opened(html) as deck:
            deck.press('Space')
            assert not deck.errors
            png = deck.shot('cover')
            print(deck.state()['id'])
    Use `deck.page` for anything else (Playwright sync Page).
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise unittest.SkipTest('Playwright is not installed')
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.launch()
        opts = {'viewport': {'width': viewport[0], 'height': viewport[1]}}
        if reduce_motion:
            opts['reduced_motion'] = 'reduce'
        page = browser.new_page(**opts)
        deck = OpenDeck(page)
        page.on('pageerror', lambda e: deck.errors.append(str(e)))
        page.on('console', lambda m: deck.errors.append(m.text) if m.type == 'error' else None)
        page.on('request', lambda r: deck.requests.append(r.url))
        page.goto(Path(html).resolve().as_uri())
        try:
            page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
        except Exception as e:
            raise AssertionError(f'deck did not become ready: {type(e).__name__}; errors={deck.errors}')
        page.wait_for_timeout(100)
        yield deck
    finally:
        if browser:
            browser.close()
        pw.stop()


def expected_failure(file, why):
    """Mark a test as an expected failure now, naming the file that must change.

    Example:
        @helpers.expected_failure('styles/bureau/style.css', 'long unit overflows')
        def test_long_unit(self):
            ...
    A pass later is an unexpected success and fails the run, so the marker is removed.
    """
    def mark(fn):
        fn._expected_file = f'{file}: {why}'
        return unittest.expectedFailure(fn)
    return mark
