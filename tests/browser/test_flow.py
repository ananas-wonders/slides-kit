"""Browser tests for the flow lane: quick check, live watch and change pictures."""
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
HAS_PLAYWRIGHT = importlib.util.find_spec('playwright') is not None
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _write_folder(folder, deck, facts=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=2),
                                      encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False, indent=2),
                                          encoding='utf-8')
    return folder


def _run_script(script, *args, cwd=None, timeout=300):
    cmd = [sys.executable, str(SCRIPTS / script)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True,
                          text=True, timeout=timeout)


def _quick_deck():
    return {
        'title': 'Quick Talk',
        'subtitle': 'A small deck for the quick check test',
        'style': 'bureau',
        'sections': [{
            'title': 'One',
            'slides': [
                {'id': 'cover', 'type': 'cover', 'right': 'One minute',
                 'notes': 'Hello everyone, this is a short talk.'},
                {'id': 'amount', 'type': 'number', 'title': 'We saved {{n}} hours',
                 'number': '{{n}}', 'unit': 'hours', 'text': 'From the trial',
                 'source': 'Trial report', 'notes': 'The trial saved {{n}} hours in total.'},
                {'id': 'statement', 'type': 'statement', 'text': 'We changed this line',
                 'sub': 'A small line below', 'notes': 'Say the closing line clearly now.'},
            ],
        }],
    }


def _quick_facts():
    return {'n': {'value': 5, 'show': '5', 'source': 'Trial report', 'status': 'checked'}}


def _watch_deck():
    return {
        'title': 'Live Talk',
        'style': 'bureau',
        'sections': [{
            'title': 'One',
            'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Hello everyone, opening line.'},
                {'id': 'second', 'type': 'statement', 'text': 'Second slide first draft',
                 'notes': 'This is the second slide note.'},
                {'id': 'third', 'type': 'statement', 'text': 'Third slide',
                 'notes': 'This is the third slide note.'},
            ],
        }],
    }


def _start_watch(folder, base):
    proc = subprocess.Popen(
        [sys.executable, str(SCRIPTS / 'watch.py'), str(folder)],
        cwd=str(base), env=dict(os.environ, PYTHONIOENCODING='utf-8'),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    deadline = time.monotonic() + 20
    url = None
    seen = []
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            time.sleep(0.05)
            continue
        seen.append(line)
        if line.startswith('Preview:'):
            url = line.split(':', 1)[1].strip().rstrip('/')
            break
    if url is None:
        proc.kill()
        raise AssertionError('watch did not print a preview address: ' + ''.join(seen))
    return proc, url


def _stop_watch(proc):
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            output = proc.communicate(timeout=10)[0]
        except subprocess.TimeoutExpired:
            proc.kill()
            output = proc.communicate()[0]
    else:
        output = proc.communicate()[0]
    return output or ''


def _find_deck_frame(page):
    for frame in page.frames:
        if '/deck.html' in frame.url:
            return frame
    return None


@unittest.skipUnless(HAS_PLAYWRIGHT, 'Playwright is not installed')
class QuickCheckBrowserTests(unittest.TestCase):
    def test_full_then_quick_checks_only_changed_slides_and_is_faster(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            folder = _write_folder(base / 'Quick Deck', _quick_deck(), _quick_facts())
            cwd = base / 'other place'
            cwd.mkdir()
            full_report = cwd / 'full report.json'
            p = _run_script('check.py', folder, '--json', full_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            full = json.loads(full_report.read_text(encoding='utf-8'))
            self.assertEqual(full['mode'], 'full')
            self.assertIn('play-through', full['checked'])
            self.assertIn('pictures', full['checked'])
            names = [Path(x).name for x in full['pictures']]
            self.assertIn('01-cover.png', names)
            self.assertIn('02-amount.png', names)
            self.assertIn('03-statement.png', names)
            state = folder / 'out' / '.last-checked.json'
            self.assertTrue(state.exists())

            deck = _quick_deck()
            deck['sections'][0]['slides'][2]['text'] = 'We changed this line now'
            _write_folder(folder, deck, _quick_facts())
            quick_report = cwd / 'quick one.json'
            p = _run_script('check.py', folder, '--quick', '--json', quick_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            quick = json.loads(quick_report.read_text(encoding='utf-8'))
            self.assertEqual(quick['mode'], 'quick')
            self.assertEqual(quick['slides_checked'], ['statement'])
            self.assertIn('pictures', quick['checked'])
            names = [Path(x).name for x in quick['pictures']]
            self.assertTrue(any('03-statement' in n for n in names), names)
            self.assertFalse(any('01-cover' in n or '02-amount' in n for n in names), names)
            self.assertLess(quick['seconds'], full['seconds'])

            facts = _quick_facts()
            facts['n'] = {'value': 6, 'show': '6', 'source': 'Trial report',
                          'status': 'checked'}
            _write_folder(folder, deck, facts)
            fact_report = cwd / 'quick two.json'
            p = _run_script('check.py', folder, '--quick', '--json', fact_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            fact_quick = json.loads(fact_report.read_text(encoding='utf-8'))
            self.assertEqual(fact_quick['slides_checked'], ['amount'])
            names = [Path(x).name for x in fact_quick['pictures']]
            self.assertTrue(any('02-amount' in n for n in names), names)
            self.assertFalse(any('01-cover' in n or '03-statement' in n for n in names), names)


@unittest.skipUnless(HAS_PLAYWRIGHT, 'Playwright is not installed')
class WatchBrowserTests(unittest.TestCase):
    def test_preview_refreshes_keeps_slide_and_shows_errors(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit watch ') as base:
            base = Path(base)
            folder = _write_folder(base / 'Watched Live Deck', _watch_deck())
            proc, url = _start_watch(folder, base)
            playwright = None
            browser = None
            try:
                from playwright.sync_api import sync_playwright
                playwright = sync_playwright().start()
                browser = playwright.chromium.launch()
                page = browser.new_page(viewport={'width': 1280, 'height': 800})
                page.goto(url + '/')
                deadline = time.monotonic() + 15
                frame = None
                while time.monotonic() < deadline:
                    frame = _find_deck_frame(page)
                    if frame is not None:
                        try:
                            if frame.evaluate('!!document.documentElement.dataset.ready'):
                                break
                        except Exception:
                            pass
                    frame = None
                    page.wait_for_timeout(100)
                self.assertIsNotNone(frame, 'deck iframe did not become ready')
                frame.evaluate("KIT.show(1)")
                self.assertEqual(frame.evaluate('KIT.state().id'), 'second')

                deck = _watch_deck()
                deck['sections'][0]['slides'][1]['text'] = 'Second slide rebuilt'
                _write_folder(folder, deck)
                found = None
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    for candidate in page.frames:
                        if '/deck.html' not in candidate.url:
                            continue
                        try:
                            if 'Second slide rebuilt' in candidate.inner_text('body'):
                                if candidate.evaluate('KIT.state().id') == 'second':
                                    found = candidate
                                    break
                        except Exception:
                            pass
                    if found:
                        break
                    page.wait_for_timeout(150)
                self.assertIsNotNone(found, 'preview did not refresh on the same slide')
                self.assertEqual(found.evaluate('KIT.state().id'), 'second')

                (folder / 'deck.json').write_text('{"title": "broken",', encoding='utf-8')
                page.locator('#error').wait_for(state='visible', timeout=8000)
                self.assertIn('Build failed', page.locator('#error').inner_text())
                good = None
                for candidate in page.frames:
                    if '/deck.html' not in candidate.url:
                        continue
                    try:
                        if 'Second slide rebuilt' in candidate.inner_text('body'):
                            good = candidate
                    except Exception:
                        pass
                self.assertIsNotNone(good, 'last good deck did not stay on the page')
                self.assertEqual(good.evaluate('KIT.state().id'), 'second')

                deck = _watch_deck()
                deck['sections'][0]['slides'][1]['text'] = 'Second slide fixed now'
                _write_folder(folder, deck)
                fixed = None
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    hidden = page.locator('#error').is_hidden()
                    for candidate in page.frames:
                        if '/deck.html' not in candidate.url:
                            continue
                        try:
                            if (hidden and 'Second slide fixed now' in
                                    candidate.inner_text('body')
                                    and candidate.evaluate('KIT.state().id') == 'second'):
                                fixed = candidate
                                break
                        except Exception:
                            pass
                    if fixed:
                        break
                    page.wait_for_timeout(150)
                self.assertIsNotNone(fixed, 'preview did not recover after a fix')
                self.assertEqual(fixed.evaluate('KIT.state().id'), 'second')
                built = folder / 'out' / 'Watched Live Deck-bureau.html'
                text = built.read_text(encoding='utf-8')
                self.assertNotIn('/status', text)
                self.assertNotIn('Build failed:', text)
            finally:
                if browser:
                    browser.close()
                if playwright:
                    playwright.stop()
                output = _stop_watch(proc)
            self.assertIn('Build failed:', output)
            self.assertIn('Stopped.', output)


@unittest.skipUnless(HAS_PLAYWRIGHT, 'Playwright is not installed')
class ChangesBrowserTests(unittest.TestCase):
    def test_changes_html_has_two_pictures_side_by_side(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit changes ') as base:
            base = Path(base)
            old = _quick_deck()
            new = json.loads(json.dumps(old))
            new['sections'][0]['slides'][2]['text'] = 'We changed this line in the new deck'
            old_dir = _write_folder(base / 'old deck', old, _quick_facts())
            new_dir = _write_folder(base / 'new deck', new, _quick_facts())
            report = base / 'review report.html'
            elsewhere = base / 'elsewhere'
            elsewhere.mkdir()
            p = _run_script('changes.py', old_dir, new_dir, '--html', report,
                            cwd=elsewhere, timeout=180)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(report.exists())
            text = report.read_text(encoding='utf-8')
            self.assertIn('data:image/png;base64,', text)
            self.assertGreaterEqual(text.count('data:image/png;base64,'), 2)
            self.assertIn('<figcaption>Before</figcaption>', text)
            self.assertIn('<figcaption>After</figcaption>', text)
            self.assertIn('We changed this line in the new deck', text)
            self.assertNotIn('Pictures were not taken', text)


if __name__ == '__main__':
    unittest.main()
