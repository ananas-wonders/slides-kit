#!/usr/bin/env python3
"""The engine parts can be joined in name order (scripts/kit/page.py does the joining)."""
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2] / 'engine'
PARTS = [*sorted((ENGINE / 'src').glob('*.js')), *sorted((ENGINE / 'css').glob('*.css'))]


class EngineParts(unittest.TestCase):
    def test_each_part_says_what_it_is_for(self):
        for path in PARTS:
            self.assertTrue(path.read_text(encoding='utf-8').startswith('/*'), f'{path.name}: needs a header')

    def test_parts_have_no_wrapper_and_short_lines(self):
        for path in PARTS:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn("'use strict'", text, path.name)
            for number, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(len(line), 110, f'{path.name}:{number} is too long')

    def test_registries_exist_before_the_deck_is_built(self):
        names = [p.name for p in PARTS if p.suffix == '.js']
        for registry in ('const T =', 'const PART ='):
            home = next(p.name for p in PARTS if registry in p.read_text(encoding='utf-8'))
            self.assertLess(names.index(home), names.index('50-build.js'), registry)


if __name__ == '__main__':
    unittest.main()
