"""Unit checks for font embedding, languages and honest missing-glyph warnings."""
import base64
import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from kit import fonts, languages  # noqa: E402

try:
    from fontTools.ttLib import TTFont
    import brotli  # noqa: F401
    HAVE_FONTTOOLS = True
except Exception:
    HAVE_FONTTOOLS = False

STYLES = ['bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop']
ARABIC_TITLE = 'الخط المشترك للانتظار ٢٧٪؟'
LATIN_TITLE = 'One shared line, 27%'


def source_of(deck, facts=None, custom_js=''):
    return json.dumps({
        'kit': '1.0.0', 'deck': deck, 'facts': facts or {},
        'custom_js': custom_js, 'custom_css': '',
    }, ensure_ascii=False)


def deck_of(title, lang='en', extra_slides=None):
    slides = [{'id': 'cover', 'type': 'cover', 'title': title}]
    slides.extend(extra_slides or [])
    return {'title': title, 'lang': lang, 'sections': [{'title': 'One', 'slides': slides}]}


FACE_RE = re.compile(
    r"@font-face\{font-family:'([^']+)';font-style:([^;]+);font-weight:([^;]+);"
    r"(.*?)src:url\(data:font/woff2;base64,([^)]+)\) format\('woff2'\)\}"
)


def faces(css):
    out = []
    for m in FACE_RE.finditer(css):
        extras = m.group(4)
        range_match = re.search(r'unicode-range:([^;]+);', extras)
        out.append({
            'family': m.group(1), 'style': m.group(2), 'weight': m.group(3),
            'extra': extras.replace(range_match.group(0), '') if range_match else extras,
            'range': range_match.group(1) if range_match else None,
            'bytes': base64.b64decode(m.group(5)),
        })
    return out


def letters_of(css):
    m = re.search(r'window\.KIT_LETTERS=(\{.*?\});</script>', css)
    if not m:
        raise AssertionError('window.KIT_LETTERS is missing')
    return json.loads(m.group(1))


def latin_entries(style):
    folder = ROOT / 'styles' / style / 'fonts'
    return json.loads((folder / 'fonts.json').read_text(encoding='utf-8'))


def arabic_entries(style):
    folder = ROOT / 'styles' / style / 'fonts'
    path = folder / 'scripts.json'
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding='utf-8')).get('arabic', [])


def _unique_families(entries):
    out = []
    for entry in entries:
        family = fonts.neutral_family(entry['family'])
        if family not in out:
            out.append(family)
    return out


def latin_families(style):
    return _unique_families(latin_entries(style))


def arabic_families(style):
    return _unique_families(arabic_entries(style))


def ranges_text(cps):
    ranges = []
    for cp in sorted(cps):
        if ranges and cp == ranges[-1][1] + 1:
            ranges[-1][1] = cp
        else:
            ranges.append([cp, cp])
    return ','.join(f'{a:04X}-{b:04X}' if a != b else f'{a:04X}' for a, b in ranges)


class LanguageTable(unittest.TestCase):
    def test_all_nine_languages(self):
        self.assertEqual(set(languages.LANGUAGES),
                         {'ar', 'fr', 'de', 'es', 'it', 'pt', 'nl', 'pl', 'tr'})
        for code, entry in languages.LANGUAGES.items():
            with self.subTest(code=code):
                self.assertIn(entry['dir'], ('ltr', 'rtl'))
                self.assertEqual(entry['dir'] == 'rtl', code == 'ar')
                self.assertEqual(len(entry['digits']), 10)
                if code == 'ar':
                    self.assertEqual(entry['digits'][0], '\u0660')
                    self.assertEqual(entry['quiz'], 'أبجد')
                else:
                    self.assertEqual(entry['digits'], '0123456789')
                    self.assertEqual(entry['quiz'], 'ABCD')
                self.assertEqual(len(entry['quotes']), 2)
                self.assertEqual(entry['reviewed'], False)
                self.assertTrue(entry['words'])
                for key, word in entry['words'].items():
                    self.assertIsInstance(word, str, (code, key))
                    self.assertTrue(word, (code, key))

    def test_words_match_schema(self):
        from kit import schema
        words = json.loads((ROOT / 'engine' / 'words.json').read_text(encoding='utf-8'))
        data = json.loads((ROOT / 'scripts' / 'kit' / 'languages.json').read_text(encoding='utf-8'))
        script_words = data['script_words']
        for name in ('sources', 'slide', 'speakerNotes', 'notes'):
            self.assertIn(name, script_words)
        keys = set(words) | set(script_words)
        self.assertEqual(set(schema.WORD_FIELDS), keys)
        for code, entry in languages.LANGUAGES.items():
            with self.subTest(code=code):
                self.assertEqual(set(entry['words']), keys)
                self.assertEqual(set(entry), {'name', 'dir', 'digits', 'quotes',
                                              'quiz', 'words', 'reviewed'})
                for key, word in entry['words'].items():
                    self.assertIsInstance(word, str, (code, key))
                    self.assertTrue(word.strip(), (code, key))

    def test_engine_word_keys_are_all_in_the_table(self):
        import re
        words = json.loads((ROOT / 'engine' / 'words.json').read_text(encoding='utf-8'))
        used = set()
        for path in sorted((ROOT / 'engine' / 'src').glob('*.js')):
            text = path.read_text(encoding='utf-8')
            used.update(re.findall(r'(?<![A-Za-z0-9_$])W\.([A-Za-z_]\w*)', text))
            used.update(re.findall(r"inputWord\('([A-Za-z_]\w*)'", text))
            used.update(re.findall(r"pracW\('([A-Za-z_]\w*)'", text))
            used.update(re.findall(r"showWord\('([A-Za-z_]\w*)'", text))
        ignored = {'toFixed'}
        data = json.loads((ROOT / 'scripts' / 'kit' / 'languages.json').read_text(encoding='utf-8'))
        expected = set(words) | set(data['script_words'])
        self.assertEqual(sorted(used - expected - ignored),
                         [], 'word keys used by the engine but missing from the word tables')
        for code, entry in languages.LANGUAGES.items():
            self.assertEqual(set(entry['words']), expected, code)

    def test_lookup_and_for_deck(self):
        self.assertEqual(languages.normalize('ar-EG'), 'ar')
        self.assertEqual(languages.normalize('FR_fr'), 'fr')
        self.assertIsNone(languages.info('en'))
        self.assertEqual(languages.info('de-AT')['dir'], 'ltr')
        deck = {'lang': 'ar-EG', 'title': 'x', 'sections': []}
        got = languages.for_deck(deck)
        self.assertEqual(got['dir'], 'rtl')
        self.assertEqual(got['words']['next'], languages.LANGUAGES['ar']['words']['next'])
        self.assertNotIn('dir', deck)
        own = languages.for_deck({
            'lang': 'fr', 'dir': 'ltr', 'words': {'next': 'Allez'}, 'sections': [],
        })
        self.assertEqual(own['words']['next'], 'Allez')
        self.assertEqual(own['words']['thanks'], 'Merci')


class CoverageTable(unittest.TestCase):
    def test_table_shape(self):
        for style in STYLES:
            self.assertIn(style, languages.COVERAGE)
            groups = languages.COVERAGE[style]
            self.assertTrue(groups['latin'])
            self.assertIn('arabic', groups)
            for group in ('latin', 'arabic'):
                for family, spec in groups[group].items():
                    self.assertTrue(family)
                    self.assertRegex(spec, r'^[0-9A-F]+(-[0-9A-F]+)?(,[0-9A-F]+(-[0-9A-F]+)?)*$')

    def test_latin_and_arabic_basic_coverage(self):
        for style in STYLES:
            latin = ','.join(languages.COVERAGE[style]['latin'].values())
            arabic = ','.join(languages.COVERAGE[style]['arabic'].values())
            ranges_l = languages.parse_ranges(latin)
            ranges_a = languages.parse_ranges(arabic)
            self.assertTrue(any(a <= 0x41 <= b for a, b in ranges_l), style)
            self.assertTrue(any(a <= 0x30 <= b for a, b in ranges_l), style)
            self.assertTrue(any(a <= 0x0627 <= b for a, b in ranges_a), style)
            self.assertTrue(any(a <= 0x0660 <= b for a, b in ranges_a), style)

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_table_matches_font_files(self):
        out = languages.build_coverage(ROOT)
        self.assertEqual(out, languages.COVERAGE)


class FontEmbedding(unittest.TestCase):
    def setUp(self):
        self.arabic = source_of(deck_of(ARABIC_TITLE, 'ar'))
        self.latin = source_of(deck_of(LATIN_TITLE, 'en'))

    def css(self, style, text):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            return fonts.font_css(style, text), err.getvalue()

    def test_arabic_face_only_for_arabic_letters(self):
        expected = set(arabic_families('bureau'))
        css, _ = self.css('bureau', self.arabic)
        self.assertTrue(expected & {f['family'] for f in faces(css)})
        css, _ = self.css('bureau', self.latin)
        self.assertFalse(expected & {f['family'] for f in faces(css)})
        digits = source_of(deck_of('Number ٢٧٪،', 'en'))
        css, _ = self.css('bureau', digits)
        self.assertFalse(expected & {f['family'] for f in faces(css)})
        mixed = source_of(deck_of('One line الخط', 'en'))
        css, _ = self.css('bureau', mixed)
        self.assertTrue(expected & {f['family'] for f in faces(css)})

    def test_arabic_range_and_no_latin_letters(self):
        for style in STYLES:
            with self.subTest(style=style):
                css, _ = self.css(style, self.arabic)
                scripts = json.loads(
                    (ROOT / 'styles' / style / 'fonts' / 'scripts.json').read_text())
                want_range = scripts['arabic'][0]['range']
                ar_faces = [f for f in faces(css)
                            if f['family'] in {fonts.neutral_family(e['family'])
                                               for e in scripts['arabic']}]
                self.assertEqual(len(ar_faces), len(scripts['arabic']))
                for face in ar_faces:
                    self.assertEqual(face['range'], want_range)
                if HAVE_FONTTOOLS:
                    for face in ar_faces:
                        font = TTFont(io.BytesIO(face['bytes']))
                        cmap = font.getBestCmap()
                        self.assertFalse([cp for cp in cmap if 0x20 <= cp <= 0x7E])
                        self.assertTrue(any(0x0621 <= cp <= 0x064A for cp in cmap))
                        self.assertIn('GSUB', font)
                        self.assertIn('GPOS', font)
                        self.assertIn('GDEF', font)
                        self.assertGreater(font['maxp'].numGlyphs, len(cmap))
                        tags = {r.FeatureTag for r in
                                font['GSUB'].table.FeatureList.FeatureRecord}
                        self.assertTrue({'init', 'medi', 'fina', 'rlig'} <= tags)

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_variable_axes_survive_arabic_cut(self):
        for style in STYLES:
            entries = arabic_entries(style)
            folder = ROOT / 'styles' / style / 'fonts'
            originals = [TTFont(folder / entry['file']) for entry in entries]
            if not any('fvar' in font for font in originals):
                continue
            with self.subTest(style=style):
                css, _ = self.css(style, self.arabic)
                by_name = {}
                for face in faces(css):
                    by_name[(face['family'], face['weight'])] = face
                for entry, original in zip(entries, originals):
                    family = fonts.neutral_family(entry['family'])
                    face = by_name.get((family, entry['weight']))
                    self.assertIsNotNone(face, (style, entry['family']))
                    cut = TTFont(io.BytesIO(face['bytes']))
                    if 'fvar' in original:
                        self.assertIn('fvar', cut)
                        self.assertIn('gvar', cut)
                        want = {a.axisTag: (a.minValue, a.maxValue)
                                for a in original['fvar'].axes}
                        got = {a.axisTag: (a.minValue, a.maxValue)
                               for a in cut['fvar'].axes}
                        self.assertEqual(got, want)
                    else:
                        self.assertNotIn('fvar', cut)

    def test_without_fonttools_embeds_whole_arabic_file(self):
        old = fonts._WHOLE_FONTS_NOTE_SHOWN
        fonts._WHOLE_FONTS_NOTE_SHOWN = True
        try:
            entries = arabic_entries('bureau')
            family = fonts.neutral_family(entries[0]['family'])
            with mock.patch.object(fonts, '_font_tools', return_value=(None, None)):
                css, err = self.css('bureau', self.arabic)
                ar = [f for f in faces(css) if f['family'] == family]
                self.assertEqual(len(ar), len(entries))
                for entry, face in zip(entries, ar):
                    whole = (ROOT / 'styles' / 'bureau' / 'fonts' /
                             entry['file']).read_bytes()
                    self.assertEqual(face['bytes'], whole)
                    self.assertIn('unicode-range:' + entry['range'], css)
                self.assertEqual(err, '')
        finally:
            fonts._WHOLE_FONTS_NOTE_SHOWN = old

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_digits_and_basic_punctuation_kept_even_when_unused(self):
        def cut_cmap(css_text, family):
            cps = set()
            for face in faces(css_text):
                if face['family'] == family:
                    cps.update(TTFont(io.BytesIO(face['bytes'])).getBestCmap())
            return cps
        entry = latin_entries('bureau')[0]
        folder = ROOT / 'styles' / 'bureau' / 'fonts'
        original = set(TTFont(folder / entry['file']).getBestCmap())
        css, _ = self.css('bureau', source_of(deck_of('Hello', 'en')))
        cmap = cut_cmap(css, fonts.neutral_family(entry['family']))
        self.assertIn(ord('0'), original)
        for ch in '0123456789%+-:/.−“”‘’«»\u00a0':
            if ord(ch) in original:
                self.assertIn(ord(ch), cmap, repr(ch))
        self.assertTrue(ord('0') in cmap and ord('%') in cmap)
        self.assertIn('\u202f', fonts._wanted_chars('bureau', source_of(deck_of('Hi'))))
        for style in ('bureau', 'workshop'):
            css, _ = self.css(style, self.arabic)
            for ae in arabic_entries(style):
                family = fonts.neutral_family(ae['family'])
                orig_path = ROOT / 'styles' / style / 'fonts' / ae['file']
                orig = set(TTFont(orig_path).getBestCmap())
                cmap = cut_cmap(css, family)
                wanted = [cp for cp in orig if (0x0660 <= cp <= 0x0669
                                                or 0x06F0 <= cp <= 0x06F9
                                                or cp in (0x060C, 0x061B, 0x061F,
                                                          0x066A, 0x066B, 0x066C))]
                self.assertTrue(any(0x0660 <= cp <= 0x0669 for cp in wanted))
                for cp in wanted:
                    self.assertIn(cp, cmap, (style, ae['family'], hex(cp)))

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_canonical_decomposition_parts_are_kept(self):
        deck = {'title': 'Tiếng Việt ệ ố ư đ', 'lang': 'en',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'}]}]}
        found = 0
        for style in STYLES:
            entries = latin_entries(style)
            if not entries:
                continue
            entry = entries[0]
            folder = ROOT / 'styles' / style / 'fonts'
            original = TTFont(folder / entry['file']).getBestCmap()
            if not (ord('ê') in original and 0x0301 in original
                    and ord('ế') not in original):
                continue
            found += 1
            with self.subTest(style=style):
                css, _ = self.css(style, source_of(deck))
                cps = set()
                family = fonts.neutral_family(entry['family'])
                for face in faces(css):
                    if face['family'] == family:
                        cps.update(TTFont(io.BytesIO(face['bytes'])).getBestCmap())
                self.assertIn(ord('ê'), cps)
                self.assertIn(ord('ô'), cps)
                self.assertIn(0x0301, cps)
        self.assertGreater(found, 0)

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_uppercase_and_kit_words_are_in_the_font(self):
        deck = {'title': 'x', 'lang': 'fr',
                'sections': [{'title': 'One', 'slides': [
                    {'id': 'cover', 'type': 'cover'}]}]}
        css, _ = self.css('bureau', source_of(deck))
        def family_cmap(css_text, family):
            cps = set()
            for face in faces(css_text):
                if face['family'] == family:
                    cps.update(TTFont(io.BytesIO(face['bytes'])).getBestCmap())
            return cps
        family = latin_families('bureau')[0]
        cmap = family_cmap(css, family)
        # 'É' comes from the French words translated by languages.py and upper-case
        self.assertIn(ord('É'), cmap)
        self.assertIn(ord('é'), cmap)
        tr = {'title': 'istanbul', 'lang': 'tr',
              'sections': [{'title': 'One', 'slides': [
                  {'id': 'cover', 'type': 'cover'}]}]}
        css, _ = self.css('bureau', source_of(tr))
        cmap = family_cmap(css, family)
        self.assertIn(ord('İ'), cmap)
        self.assertIn(ord('ı'), cmap)
        self.assertIn(ord('I'), cmap)

    def test_warnings_letters_symbols_and_emoji_without_fonttools(self):
        deck = {'title': 'Cover', 'lang': 'en', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Arrow → and check ✓'},
            {'id': 'quiz', 'type': 'statement', 'text': 'Greek αββ and 中文'},
            {'id': 'smile', 'type': 'statement', 'text': 'Hello 😀'},
        ]}]}
        old = fonts._WHOLE_FONTS_NOTE_SHOWN
        fonts._WHOLE_FONTS_NOTE_SHOWN = True
        try:
            with mock.patch.object(fonts, '_font_tools', return_value=(None, None)):
                _, err = self.css('bureau', source_of(deck))
        finally:
            fonts._WHOLE_FONTS_NOTE_SHOWN = old
        self.assertIn('WARNING', err)
        self.assertNotIn('→', err)
        self.assertIn('✓', err)
        self.assertIn('check mark', err)
        self.assertIn('slide cover', err)
        self.assertIn('Greek', err)
        self.assertIn('slide quiz', err)
        self.assertIn('Chinese', err)
        self.assertLess(err.count('slide smile'), 2)
        emoji_lines = [line for line in err.splitlines() if '😀' in line]
        self.assertTrue(emoji_lines)
        self.assertIn('emoji', emoji_lines[0].lower())
        self.assertNotIn('WARNING', emoji_lines[0])

    def test_no_warning_for_covered_text(self):
        deck = {'title': 'الخط المشترك', 'lang': 'ar', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover',
             'title': 'Łódź ğüşıöç ệ ố ư đ ٢٧٪؟'},
        ]}]}
        _, err = self.css('bureau', source_of(deck))
        self.assertEqual(err, '')

    @unittest.skipUnless(HAVE_FONTTOOLS, 'fontTools and brotli are not installed')
    def test_reserved_font_names_get_neutral_names(self):
        flagged = set()
        families = {}
        for style in STYLES:
            folder = ROOT / 'styles' / style / 'fonts'
            for item in json.loads((folder / 'fonts.json').read_text()):
                families[item['family']] = style
            path = folder / 'scripts.json'
            if path.exists():
                for entries in json.loads(path.read_text()).values():
                    for item in entries:
                        families[item['family']] = style
        for family, style in families.items():
            name = family.lower().replace(' ', '-') + '-LICENSE.txt'
            path = ROOT / 'styles' / style / 'fonts' / name
            self.assertTrue(path.is_file(), path)
            head = path.read_text(encoding='utf-8').splitlines()[0]
            if 'with Reserved Font Name' in head:
                flagged.add(family)
            self.assertIn('Reserved Font Name', path.read_text(encoding='utf-8'))
        self.assertTrue(flagged <= set(fonts.NEUTRAL_FAMILIES))
        for old in flagged:
            new = fonts.NEUTRAL_FAMILIES[old]
            self.assertNotIn('plex', new.lower())
            self.assertNotEqual(old, new)
        css, _ = self.css('control-room', source_of(deck_of(ARABIC_TITLE, 'ar')))
        families_out = {f['family'] for f in faces(css)}
        expected = set(latin_families('control-room')) | set(arabic_families('control-room'))
        self.assertTrue(expected <= families_out, (expected, families_out))
        for old in fonts.NEUTRAL_FAMILIES:
            self.assertNotIn(old, families_out)
        for face in faces(css):
            if face['family'] in fonts.NEUTRAL_FAMILIES.values():
                font = TTFont(io.BytesIO(face['bytes']))
                for rec in font['name'].names:
                    if rec.nameID in (1, 3, 4, 6, 16):
                        text = rec.toUnicode()
                        self.assertNotIn('Plex', text, (face['family'], rec.nameID, text))
        style_css = (ROOT / 'styles' / 'control-room' / 'style.css').read_text(
            encoding='utf-8')
        mapped = fonts.neutral_css(style_css)
        for old in fonts.NEUTRAL_FAMILIES:
            self.assertNotIn(old, mapped)
        self.assertIn(latin_families('control-room')[0], mapped)

    def test_kit_letters_lists_embedded_letters(self):
        css, _ = self.css('bureau', self.arabic)
        letters = letters_of(css)
        expected_latin = set(latin_families('bureau'))
        expected_arabic = set(arabic_families('bureau'))
        self.assertEqual(set(letters), expected_latin | expected_arabic)
        arabic_family = arabic_families('bureau')[0]
        latin_family = latin_families('bureau')[0]
        for ch in 'الخط':
            self.assertIn(ch, letters[arabic_family])
        self.assertIn('A', letters[latin_family])
        self.assertFalse(any(ch.isdigit() for ch in ''.join(letters.values())))
        self.assertLess(len(json.dumps(letters, ensure_ascii=False)), 6000)
        css, _ = self.css('bureau', self.latin)
        letters = letters_of(css)
        self.assertEqual(set(letters), expected_latin)
        self.assertFalse(any('\u0600' <= ch <= '\u06ff' for ch in ''.join(letters.values())))
        css, _ = self.css('control-room', self.latin)
        self.assertIn(latin_families('control-room')[0], letters_of(css))

if __name__ == '__main__':
    unittest.main()
