"""Browser checks for the source lane: safe custom code, pictures and page source."""
import base64
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
PNG_B64 = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQ'
           'DwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
PNG = base64.b64decode(PNG_B64)
SOURCE_RE = re.compile(
    r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>', re.S)


def tiny_deck(**extra):
    deck = {
        'title': 'Browser source deck',
        'minutes': 2,
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A short note.'},
        ]}],
    }
    deck.update(extra)
    return deck


class SourceBrowserTests(unittest.TestCase):
    def test_custom_js_and_css_run_with_closing_tags(self):
        deck = tiny_deck()
        custom_js = (
            "window.__ran = 'yes';\n"
            "window.__tag = \"</script><script>window.__pwn='js'</script>\";\n"
        )
        custom_css = (
            "/* </style><script>window.__pwn='css'</script> */\n"
            ".t-cover .top { color: rgb(12, 34, 56); }\n"
        )
        with helpers.built(deck, files={'custom.js': custom_js, 'custom.css': custom_css}) as html:
            with helpers.opened(html) as page:
                self.assertEqual(page.errors, [])
                self.assertIsNone(page.page.evaluate('window.__pwn ?? null'))
                self.assertEqual(page.page.evaluate('window.__ran'), 'yes')
                self.assertEqual(page.page.evaluate('window.__tag'),
                                 "</script><script>window.__pwn='js'</script>")
                colour = page.page.evaluate(
                    "getComputedStyle(document.querySelector('.t-cover .top')).color")
                self.assertEqual(colour, 'rgb(12, 34, 56)')

    def test_pictures_work_for_engine_custom_parts_and_kits_source(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'] += [
            {'id': 'art', 'type': 'statement', 'text': 'A drawn picture', 'art': 'photo'},
            {'id': 'pic', 'type': 'custom', 'title': 'A picture slide',
             'html': '<img id="inline-pic" alt="inline" src="images/My Photo (1).png">'},
        ]
        files = {
            'images/My Photo (1).png': PNG,
            'images/sub dir/Ünïcode & stuff.png': PNG,
            'custom.js': ("KIT_ART.photo=(w,h)=>"
                          "'<img id=\"art-pic\" alt=\"art\" "
                          "src=\"images/sub dir/Ünïcode & stuff.png\">';\n"),
            'custom.css': '.t-cover { background-image: url("images/My Photo (1).png"); }\n',
        }
        with helpers.built(deck, files=files) as html:
            saved = json.loads(SOURCE_RE.search(html.read_text(encoding='utf-8'))[1])
            with helpers.opened(html) as opened:
                page = opened.page
                self.assertEqual(opened.errors, [])
                page.evaluate(
                    "KIT.show(KIT.els.findIndex(e => e.id === 'pic'), {full: true})")
                page.wait_for_function(
                    "document.getElementById('inline-pic')"
                    ".naturalWidth > 0", timeout=5000)
                src = page.evaluate(
                    "document.getElementById('inline-pic').getAttribute('src')")
                self.assertTrue(src.startswith('data:image/png;base64,'))

                page.evaluate(
                    "KIT.show(KIT.els.findIndex(e => e.id === 'art'), {full: true})")
                page.wait_for_function(
                    "document.getElementById('art-pic')"
                    ".naturalWidth > 0", timeout=5000)
                art_src = page.evaluate(
                    "document.getElementById('art-pic').getAttribute('src')")
                self.assertTrue(art_src.startswith('data:image/png;base64,'))

                background = page.evaluate(
                    "getComputedStyle(document.querySelector('.t-cover')).backgroundImage")
                self.assertTrue(background.startswith('url("data:image/png;base64,'),
                                background[:80])

                source = page.evaluate('KIT.source()')
                self.assertEqual(source, saved)
                self.assertEqual(source['deck']['sections'][0]['slides'][2]['html'],
                                 '<img id="inline-pic" alt="inline" src="images/My Photo (1).png">')
                self.assertEqual(
                    sorted(asset['path'] for asset in source['assets']),
                    ['images/My Photo (1).png', 'images/sub dir/Ünïcode & stuff.png'])
                self.assertNotIn('data:image', json.dumps(source['deck']))
                fresh = page.evaluate(
                    "(() => { const a = KIT.source(); a.deck.title = 'changed';"
                    " return KIT.source().deck.title; })()")
                self.assertEqual(fresh, 'Browser source deck')
                self.assertEqual(opened.errors, [])

    def test_brand_file_logo_and_footer_use_prepared_pictures(self):
        deck = tiny_deck()
        deck['brand'] = 'brand.json'
        deck['sections'][0]['slides'].append(
            {'id': 'say', 'type': 'statement', 'text': 'Brand on this slide.'})
        brand = {'accent': '#0A6E5C', 'footer': 'Acme Studio',
                 'logo': 'images/logo.png', 'logo_alt': 'Acme logo'}
        files = {'brand.json': json.dumps(brand), 'images/logo.png': PNG}
        with helpers.built(deck, files=files) as html:
            with helpers.opened(html) as opened:
                page = opened.page
                self.assertEqual(opened.errors, [])
                page.wait_for_function(
                    "document.querySelector('.brand-img')"
                    " && document.querySelector('.brand-img').naturalWidth > 0",
                    timeout=5000)
                self.assertEqual(page.evaluate(
                    "document.querySelector('.brand-img').getAttribute('alt')"), 'Acme logo')
                self.assertTrue(page.evaluate(
                    "document.querySelector('.brand-img').getAttribute('src')"
                    ".startsWith('data:image/png;base64,')"))
                self.assertTrue(page.evaluate(
                    "String(KIT.D.brand.logo).startsWith('data:image/png;base64,')"))
                page.evaluate(
                    "KIT.show(KIT.els.findIndex(e => e.id === 'say'), {full: true})")
                page.wait_for_timeout(120)
                self.assertIn('Acme Studio',
                              page.inner_text('.t-statement .brand-foot'))
                source = page.evaluate('KIT.source()')
                self.assertEqual(source['deck']['brand'], 'brand.json')
                self.assertEqual(source['brand']['accent'], '#0A6E5C')
                self.assertEqual(source['brand']['logo'], 'images/logo.png')

    def test_notes_never_show_on_the_audience_screen(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'][0]['notes'] = 'SECRET NOTE ONLY FOR SPEAKER'
        with helpers.built(deck) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertFalse(page.evaluate("!!document.getElementById('note')"))
            self.assertNotIn('SECRET NOTE ONLY FOR SPEAKER', page.inner_text('body'))
            page.keyboard.press('n')
            page.wait_for_timeout(100)
            self.assertNotIn('SECRET NOTE ONLY FOR SPEAKER', page.inner_text('body'))
            self.assertEqual(opened.errors, [])

    def test_custom_js_runtime_error_reaches_problems(self):
        deck = tiny_deck()
        deck['sections'][0]['slides'].append(
            {'id': 'second', 'type': 'statement', 'text': 'Still here'})
        files = {'custom.js': "throw new Error('custom level failure');\n"}
        with helpers.built(deck, files=files) as html, helpers.opened(html) as opened:
            page = opened.page
            self.assertTrue(page.evaluate("document.documentElement.dataset.ready"))
            problems = page.evaluate('KIT.problems')
            self.assertTrue(any(p['what'] == 'custom.js' and p['slide'] == '-'
                                and 'custom level failure' in p['error']
                                for p in problems), problems)
            page.evaluate('KIT.show(1, {full: true})')
            page.wait_for_timeout(60)
            self.assertEqual(page.evaluate('KIT.state().i'), 1)
            self.assertIn('Still here', page.inner_text('#second'))

    def test_lang_dir_and_title_are_correct_in_the_dom(self):
        deck = tiny_deck(title='مرحبا <x>', lang='ar', dir='rtl')
        with helpers.built(deck) as html:
            with helpers.opened(html) as opened:
                page = opened.page
                self.assertEqual(page.evaluate('document.documentElement.lang'), 'ar')
                self.assertEqual(page.evaluate('document.documentElement.dir'), 'rtl')
                self.assertEqual(page.evaluate('document.title'),
                                 'الشريحة ١ من ١، مرحبا <x>')
                self.assertEqual(opened.errors, [])

    def test_new_starter_deck_opens(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-starter-') as tmp:
            folder = Path(tmp) / 'my deck'
            import subprocess
            proc = subprocess.run(
                [sys.executable, str(KIT / 'scripts' / 'build.py'), '--new', str(folder)],
                capture_output=True, text=True, encoding='utf-8', timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            with helpers.built(folder) as html:
                with helpers.opened(html) as opened:
                    page = opened.page
                    self.assertEqual(opened.errors, [])
                    self.assertGreaterEqual(page.evaluate('KIT.MAIN'), 4)
                    self.assertEqual(opened.state()['id'], 'cover')
                    opened.press('Space')
                    page.wait_for_timeout(80)
                    self.assertEqual(opened.state()['id'], 'cover')
                    page.evaluate('KIT.show(1, {full: true})')
                    page.wait_for_timeout(60)
                    self.assertEqual(opened.state()['id'], 'idea')


if __name__ == '__main__':
    unittest.main()
