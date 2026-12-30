import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent.parent
BUILD = KIT / 'scripts' / 'build.py'


def build(*args):
    return subprocess.run([sys.executable, str(BUILD), *map(str, args)],
                          capture_output=True, text=True, timeout=180)


class RoundTripTests(unittest.TestCase):
    def test_finished_file_rebuilds_from_itself(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-test-') as d:
            d = Path(d)
            html = d / 'x' / 'deck.html'
            r = build(KIT / 'examples' / 'borrow-shop', '--style', 'workshop', '-o', html)
            self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
            back = d / 'back'
            r = build('--extract', html, '-o', back)
            self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
            again = d / 'y' / 'deck.html'
            r = build(back, '--style', 'workshop', '-o', again)
            self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
            self.assertEqual(html.read_bytes(), again.read_bytes(),
                             'a finished file did not rebuild from itself byte for byte')


if __name__ == '__main__':
    unittest.main()
