"""Browser tests for the check lane fixes: quick selection of brand and report files."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
HAS_PLAYWRIGHT = importlib.util.find_spec('playwright') is not None


def _write_folder(folder, deck, facts=None, extra=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=2),
                                      encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False, indent=2),
                                          encoding='utf-8')
    for name, content in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    return folder


def _run_script(script, *args, cwd=None, timeout=300):
    cmd = [sys.executable, str(SCRIPTS / script)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True,
                          text=True, timeout=timeout)


def _deck():
    return {
        'title': 'Brand Talk',
        'subtitle': 'A small deck for the quick brand test',
        'style': 'bureau',
        'minutes': 3,
        'sections': [{
            'title': 'One',
            'slides': [
                {'id': 'cover', 'type': 'cover',
                 'notes': 'Hello everyone, this is a short talk.'},
                {'id': 'amount', 'type': 'number', 'title': 'We saved {{n}} hours',
                 'number': '{{n}}', 'unit': 'hours', 'text': 'From the trial',
                 'source': 'Trial report',
                 'notes': 'The trial saved {{n}} hours in total.'},
                {'id': 'why', 'type': 'statement', 'text': 'One clear reason',
                 'notes': 'Say the closing line clearly.'},
            ],
        }],
        'brand': 'brand.json',
    }


def _facts():
    return {'n': {'value': 5, 'show': '5', 'source': 'Trial report', 'status': 'checked'}}


@unittest.skipUnless(HAS_PLAYWRIGHT, 'Playwright is not installed')
class QuickBrandBrowserTests(unittest.TestCase):
    def test_inline_brand_and_brand_fact_recheck_every_slide(self):
        deck = _deck()
        deck['brand'] = {'accent': '#8A1F4B', 'footer': 'Total {{n}} hours'}
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = _write_folder(base / 'deck', deck, _facts())
            cwd = base / 'elsewhere'
            cwd.mkdir()
            full_report = cwd / 'full.json'
            p = _run_script('check.py', folder, '--json', full_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            every = ['amount', 'cover', 'why']
            changed = json.loads(json.dumps(deck))
            changed['brand']['footer'] = 'A much longer footer line: {{n}} hours'
            _write_folder(folder, changed, _facts())
            brand_report = cwd / 'brand.json'
            p = _run_script('check.py', folder, '--quick', '--json', brand_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            quick = json.loads(brand_report.read_text(encoding='utf-8'))
            self.assertEqual(quick['slides_checked'], every, quick['quick_note'])
            names = [Path(x).name for x in quick['pictures']]
            for slide in ('01-cover.png', '02-amount.png', '03-why.png'):
                self.assertIn(slide, names)
            facts = _facts()
            facts['n'] = {'value': 7, 'show': '7', 'source': 'Trial report',
                          'status': 'checked'}
            _write_folder(folder, changed, facts)
            fact_report = cwd / 'fact.json'
            p = _run_script('check.py', folder, '--quick', '--json', fact_report, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            fact_quick = json.loads(fact_report.read_text(encoding='utf-8'))
            self.assertEqual(fact_quick['slides_checked'], every,
                             fact_quick['quick_note'])


@unittest.skipUnless(HAS_PLAYWRIGHT, 'Playwright is not installed')
class QuickReportBrowserTests(unittest.TestCase):
    def test_report_in_deck_folder_does_not_recheck_and_file_change_is_named(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = _write_folder(base / 'deck', _deck(), _facts(),
                                   extra={'brand.json': '{"accent": "#0A6E5C"}'})
            cwd = base / 'elsewhere'
            cwd.mkdir()
            report_in_deck = folder / 'check_full.json'
            p = _run_script('check.py', folder, '--json', report_in_deck, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(report_in_deck.exists())
            first = cwd / 'quick1.json'
            p = _run_script('check.py', folder, '--quick', '--json', first, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(first.read_text(encoding='utf-8'))
            self.assertEqual(data['slides_checked'], [], data['quick_note'])
            self.assertIn('No slide changed', data['quick_note'])
            p = _run_script('check.py', folder, '--quick', '--json', report_in_deck, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('No slide changed', p.stdout)
            (folder / 'brand.json').write_text('{"accent": "#8A1F4B"}', encoding='utf-8')
            named = cwd / 'quick2.json'
            p = _run_script('check.py', folder, '--quick', '--json', named, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(named.read_text(encoding='utf-8'))
            self.assertEqual(data['slides_checked'], ['amount', 'cover', 'why'])
            self.assertIn('brand.json', data['quick_note'])


if __name__ == '__main__':
    unittest.main()
