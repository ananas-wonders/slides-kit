import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

PARALLEL = True  # tests/run.py runs each test method in its own process

COMPARE = Path(__file__).resolve().parent.parent / 'compare.py'
DECK = {
    'title': 'Compare test',
    'subtitle': 'A small deck for compare.py',
    'event': 'Tests',
    'names': ['Test Author'],
    'style': 'bureau',
    'sections': [{
        'title': 'One',
        'slides': [
            {'id': 'cover', 'type': 'cover', 'right': 'One minute',
             'notes': 'Hello there, this is a compare test.'},
            {'id': 'statement', 'type': 'statement', 'text': 'A sentence worth checking.',
             'sub': 'With a subtitle line below.', 'notes': 'Say the line slowly.'},
            {'id': 'chart', 'type': 'chart', 'title': 'A small chart', 'caption': 'Values',
             'unit': '%', 'data': [{'label': 'One', 'value': 70, 'hi': True},
                                   {'label': 'Two', 'value': 30}],
             'source': 'Test data', 'notes': 'Two bars in this chart.'},
            {'id': 'compare', 'type': 'compare', 'title': 'Before and after',
             'a': {'head': 'Before', 'value': '12', 'unit': 'min', 'text': 'Longer wait'},
             'b': {'head': 'After', 'value': '4', 'unit': 'min', 'text': 'Shorter wait'},
             'verdict': 'Shorter is better.', 'source': 'Test data',
             'notes': 'Compare the two sides.'},
        ],
    }],
}


def run_compare(old, new, sheet):
    p = subprocess.run([sys.executable, str(COMPARE), str(old), str(new), '-o', str(sheet)],
                       capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise AssertionError(f'compare.py exited {p.returncode}:\n{p.stdout}\n{p.stderr}')
    results = {}
    for m in re.finditer(r'^(\S+)\s+(same|changed|added|removed)\s+([\d.]+)%', p.stdout, re.M):
        results[m.group(1)] = (m.group(2), float(m.group(3)))
    return p.stdout, results


class CompareTests(unittest.TestCase):
    def test_identical_builds_report_no_change(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
            sheet = Path(d) / 'sheet.png'
            with helpers.built(DECK) as old, helpers.built(DECK) as new:
                out, results = run_compare(old, new, sheet)
            self.assertIn('no change', out.lower(), out)
            self.assertEqual(set(results), {'cover', 'statement', 'chart', 'compare'}, out)
            self.assertTrue(all(status == 'same' and pct == 0 for status, pct in results.values()))
            self.assertTrue(sheet.exists() and sheet.stat().st_size > 1000)

    def test_brand_colour_variant_reports_changed_slides(self):
        variant = dict(DECK, accent='#7B2CBF', accent_text='#5A1E8F')
        with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
            sheet = Path(d) / 'sheet.png'
            with helpers.built(DECK) as old, helpers.built(variant) as new:
                out, results = run_compare(old, new, sheet)
            self.assertNotIn('no change', out.lower(), out)
            changed = {k: v for k, v in results.items() if v[0] == 'changed'}
            self.assertTrue(changed, out)
            self.assertTrue(any(pct > 0.1 for _, pct in changed.values()), out)
            self.assertTrue(sheet.exists() and sheet.stat().st_size > 1000)
            from PIL import Image
            with Image.open(sheet) as im:
                self.assertGreater(im.height, im.width // 3)


if __name__ == '__main__':
    unittest.main()
