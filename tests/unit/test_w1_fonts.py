"""Checks the Arabic companion fonts described by styles/*/fonts/scripts.json."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STYLES = ROOT / 'styles'

try:
    from fontTools.ttLib import TTFont
    import brotli  # noqa: F401  needed to read woff2
    HAVE_FONTTOOLS = True
except Exception:
    HAVE_FONTTOOLS = False

# Family, weight and file count each style promises.
EXPECTED = {
    'bureau': dict(families={'IBM Plex Sans Arabic'},
                   weights={'400', '500', '600', '700'}, count=4, supplement=True),
    'night-line': dict(families={'Cairo'}, weights={'200 1000'}, count=1, supplement=False),
    'editorial': dict(families={'Amiri', 'Noto Naskh Arabic'},
                      weights={'400', '700', '400 700'}, count=3, supplement=True),
    'stage': dict(families={'Noto Sans Arabic'}, weights={'100 900'}, count=1, supplement=True),
    'workshop': dict(families={'Baloo Bhaijaan 2'}, weights={'400 800'}, count=1, supplement=False),
    'control-room': dict(families={'IBM Plex Sans Arabic'},
                         weights={'400', '500', '600', '700'}, count=4, supplement=True),
}
LIMIT = 150 * 1024
# Stage keeps both variable axes and all presentation forms; its file is 234 KB.
STAGE_LIMIT = 240 * 1024
BASE_LETTERS = list(range(0x0621, 0x063B)) + list(range(0x0641, 0x064B))
MARKS = list(range(0x064B, 0x0653))
DIGITS = list(range(0x0660, 0x066A))
PUNCT = [0x060C, 0x061B, 0x061F, 0x066A, 0x066B, 0x066C, 0x0640]
RANGE_PART = r'U\+[0-9A-F]{4,6}(-[0-9A-F]{4,6})?'
RANGE_RE = r'^' + RANGE_PART + '(,' + RANGE_PART + ')*$'


def fonts_dir(style):
    return STYLES / style / 'fonts'


def scripts(style):
    return json.loads((fonts_dir(style) / 'scripts.json').read_text())['arabic']


class ScriptsFiles(unittest.TestCase):
    def test_every_style_is_covered(self):
        found = sorted(p.parent.parent.name for p in STYLES.glob('*/fonts/scripts.json'))
        self.assertEqual(found, sorted(EXPECTED))

    def test_entries_and_faces(self):
        for style, want in EXPECTED.items():
            entries = scripts(style)
            self.assertEqual(len(entries), want['count'], style)
            self.assertEqual({e['family'] for e in entries}, want['families'], style)
            self.assertEqual({e['weight'] for e in entries}, want['weights'], style)
            for entry in entries:
                with self.subTest(style=style, file=entry.get('file')):
                    self.assertEqual(set(entry) - {'extra'}, {'file', 'family', 'weight', 'style', 'range'})
                    self.assertEqual(entry['style'], 'normal')
                    self.assertRegex(entry['weight'], r'^\d{3,4}( \d{3,4})?$')
                    self.assertTrue((fonts_dir(style) / entry['file']).is_file())
                    self.assertRegex(entry['range'], RANGE_RE)
                    self.assertIn('U+0600-06FF', entry['range'])
                    self.assertIn('U+FB50-FDFF', entry['range'])
                    self.assertIn('U+FE70-FEFF', entry['range'])
                    self.assertEqual('U+0750-077F' in entry['range'], want['supplement'], style)

    def test_woff2_files_are_small(self):
        for style in EXPECTED:
            for entry in scripts(style):
                path = fonts_dir(style) / entry['file']
                with self.subTest(style=style, file=entry['file']):
                    self.assertEqual(path.read_bytes()[:4], b'wOF2')
                    limit = STAGE_LIMIT if style == 'stage' else LIMIT
                    self.assertLessEqual(path.stat().st_size, limit)

    def test_licences_sit_beside_fonts(self):
        for style in EXPECTED:
            for family in EXPECTED[style]['families']:
                name = family.lower().replace(' ', '-') + '-LICENSE.txt'
                with self.subTest(style=style, licence=name):
                    text = (fonts_dir(style) / name).read_text(encoding='utf-8')
                    self.assertIn('SIL Open Font License, Version 1.1', text)
                    self.assertRegex(text.splitlines()[0], r'^Copyright .+')

    def test_fonts_json_does_not_list_arabic_files(self):
        for style in EXPECTED:
            listed = set()
            for item in json.loads((fonts_dir(style) / 'fonts.json').read_text()):
                listed.add(item['file'])
                if item.get('ext'):
                    listed.add(item['ext'])
            self.assertFalse(listed & {e['file'] for e in scripts(style)}, style)

    def test_stage_declares_width_range(self):
        entry = scripts('stage')[0]
        self.assertEqual(entry.get('extra'), 'font-stretch:62.5% 100%;')


@unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
class FontStructure(unittest.TestCase):
    def fonts(self):
        for style in EXPECTED:
            for entry in scripts(style):
                yield style, entry, TTFont(fonts_dir(style) / entry['file'])

    def test_shaping_tables_and_features(self):
        for style, entry, font in self.fonts():
            with self.subTest(style=style, file=entry['file']):
                for table in ('GSUB', 'GPOS', 'GDEF', 'cmap'):
                    self.assertIn(table, font)
                gsub = {r.FeatureTag for r in font['GSUB'].table.FeatureList.FeatureRecord}
                gpos = {r.FeatureTag for r in font['GPOS'].table.FeatureList.FeatureRecord}
                self.assertTrue({'init', 'medi', 'fina', 'rlig'} <= gsub)
                self.assertTrue({'mark', 'mkmk'} <= gpos)
                # layout closure keeps contextual glyphs that the cmap cannot reach
                self.assertGreater(font['maxp'].numGlyphs, len(font.getBestCmap()))

    def test_cmap_is_arabic_only(self):
        for style, entry, font in self.fonts():
            with self.subTest(style=style, file=entry['file']):
                cmap = font.getBestCmap()
                for cp in BASE_LETTERS + MARKS + DIGITS + PUNCT:
                    self.assertIn(cp, cmap)
                self.assertFalse([cp for cp in cmap if 0x20 <= cp <= 0x7E])
                self.assertTrue(any(0xFB50 <= cp <= 0xFDFF for cp in cmap))
                self.assertTrue(any(0xFE70 <= cp <= 0xFEFF for cp in cmap))
                has_supplement = any(0x0750 <= cp <= 0x077F for cp in cmap)
                self.assertEqual(has_supplement, EXPECTED[style]['supplement'])

    def test_variable_axes(self):
        for style, entry, font in self.fonts():
            with self.subTest(style=style, file=entry['file']):
                if ' ' in entry['weight']:
                    self.assertIn('fvar', font)
                    self.assertIn('gvar', font)
                    axes = {a.axisTag: (a.minValue, a.maxValue) for a in font['fvar'].axes}
                    lo, hi = (float(x) for x in entry['weight'].split())
                    self.assertEqual(axes.get('wght'), (lo, hi))
                    if style == 'stage':
                        self.assertEqual(axes.get('wdth'), (62.5, 100.0))
                    if style == 'bureau':
                        self.assertNotIn('wdth', axes)
                else:
                    self.assertNotIn('fvar', font)
                    self.assertEqual(str(font['OS/2'].usWeightClass), entry['weight'])


if __name__ == '__main__':
    unittest.main()
