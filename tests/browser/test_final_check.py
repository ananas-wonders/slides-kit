"""Final fix round browser tests for lane check: false card musts, zero images."""
import io
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(ROOT / 'tests'))
import helpers  # noqa: E402

HAS_BROWSER = (importlib.util.find_spec('playwright') is not None
               and importlib.util.find_spec('PIL') is not None)


def png(width, height, colour=(60, 90, 140)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (width, height), colour).save(buf, format='PNG')
    return buf.getvalue()


def rehearse(deck, style='bureau', files=None, only=None, timeout=300):
    with helpers.built(deck, files=files, style=style) as html:
        report = html.with_name('rehearse.json')
        cmd = [sys.executable, str(SCRIPTS / 'rehearse.py'), str(html),
               '--json', str(report)]
        if only:
            cmd += ['--only', *only]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        findings = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
        if not report.exists():
            findings = [{'level': 'must', 'slide': '-', 'problem': proc.stderr[-400:]}]
        return proc.returncode, findings


def cover(note='Welcome to this short check.'):
    return {'id': 'cover', 'type': 'cover', 'notes': note}


@unittest.skipUnless(HAS_BROWSER, 'Playwright or Pillow is not installed')
class VisibleCardTests(unittest.TestCase):
    def test_big_number_inside_its_card_is_not_a_false_must(self):
        deck = {
            'title': 'Safe cover', 'style': 'control-room', 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                cover(),
                {'id': 'shade', 'type': 'number', 'title': 'Shade from noon to close',
                 'number': '14', 'unit': 'hours of shade',
                 'text': 'over the busiest lane at midsummer',
                 'source': 'Sample data, invented',
                 'notes': 'Read the number clearly.'},
                {'id': 'second', 'type': 'number', 'title': 'A smaller number',
                 'number': '42', 'unit': 'people', 'text': 'in one short line',
                 'source': 'Sample data, invented',
                 'notes': 'Read this number too.'},
            ]}]}
        _code, findings = rehearse(deck, style='control-room',
                                   only=['shade', 'second'])
        bad = [f for f in findings if 'sticks out of its box' in f['problem']]
        self.assertEqual(bad, [], str(findings[:12]))

    def test_quote_attribution_under_a_rule_is_not_a_false_must(self):
        deck = {
            'title': 'عنوان', 'style': 'control-room', 'lang': 'ar',
            'dir': 'rtl', 'locale': 'ar-EG',
            'sections': [{'title': 'قسم', 'slides': [
                cover('مرحبًا بكم في هذا العرض.'),
                {'id': 'teacher-quote', 'type': 'quote',
                 'text': 'القراءة هنا لم تكن واجبًا، صارت عادة يحبها الطلاب في المدرسة كل يوم.',
                 'who': 'هدى العامري',
                 'role': 'معلمة اللغة العربية ومنسقة البرنامج',
                 'source': 'مقابلة مع المعلمة',
                 'notes': 'اقرأ الاقتباس ثم اذكر الاسم.'},
            ]}]}
        _code, findings = rehearse(deck, style='control-room',
                                   only=['teacher-quote'])
        bad = [f for f in findings if 'sticks out of its box' in f['problem']]
        self.assertEqual(bad, [], str(findings[:12]))

    def test_text_leaving_a_visible_card_stays_a_must(self):
        deck = {
            'title': 'Cards', 'style': 'bureau', 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                cover(),
                {'id': 'card', 'type': 'custom', 'title': 'Card',
                 'html': "<div class='b cus'><div class='card'>"
                         '<p>This line is much too long for its little card</p>'
                         '</div></div>',
                 'notes': 'A line that leaves its card.'},
            ]}]}
        files = {'custom.css': (
            '.t-custom .cus{inset:120px}'
            '.card{position:absolute;left:100px;top:100px;width:300px;height:120px;'
            'background:#eee;padding:10px}'
            '.card p{margin:0;font-size:44px;white-space:nowrap;color:#111}'
        )}
        _code, findings = rehearse(deck, files=files, only=['card'])
        hits = [f for f in findings if f['slide'] == 'card'
                and 'sticks out of its box' in f['problem']]
        self.assertTrue(hits, str(findings[:12]))
        self.assertEqual(hits[0]['level'], 'must')

    def test_back_through_a_counted_vote_returns_to_the_first_slide(self):
        deck = {
            'title': 'Back test', 'style': 'bureau', 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                cover(),
                {'id': 'why', 'type': 'statement', 'text': 'One clear reason.',
                 'notes': 'Give the one reason for the plan.'},
                {'id': 'vote', 'type': 'vote', 'title': 'Which option first?',
                 'options': ['The first option', 'The second option'],
                 'example': [3, 2], 'verdict': 'The first option wins.',
                 'notes': 'Count hands and show the result.'},
                {'id': 'end', 'type': 'statement', 'text': 'Thank you.',
                 'notes': 'Close the talk and take questions.'},
            ]}]}
        _code, findings = rehearse(deck)
        bad = [f for f in findings if 'Going back' in f['problem']]
        self.assertEqual(bad, [], str(findings[:12]))

    def test_zero_size_picture_and_logo_are_musts(self):
        deck = {
            'title': 'Zero picture', 'style': 'bureau', 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [
                cover(),
                {'id': 'zero', 'type': 'custom', 'title': 'Zero picture',
                 'html': "<div class='b cus'><div class='zero'>"
                         "<img src='images/dot.png' alt='A dot' "
                         "style='width:0;height:0;display:block'></div></div>",
                 'notes': 'A picture with no size.'},
            ]}]}
        files = {'images/dot.png': png(12, 12),
                 'custom.css': '.t-custom .cus{inset:120px}'
                               '.zero{position:absolute;left:100px;top:200px}'}
        _code, findings = rehearse(deck, files=files, only=['zero'])
        hits = [f for f in findings if f['slide'] == 'zero'
                and 'shown with size 0 x 0' in f['problem']]
        self.assertTrue(hits, str(findings[:12]))
        self.assertEqual(hits[0]['level'], 'must')
        self.assertIn('picture', hits[0]['problem'])
        self.assertIn('width and height', hits[0]['problem'])

        logo_deck = {
            'title': 'Zero logo', 'style': 'bureau', 'lang': 'en',
            'brand': {'logo': 'images/logo.png', 'logo_alt': 'Test logo'},
            'sections': [{'title': 'One', 'slides': [cover()]}]}
        files = {'images/logo.png': png(48, 48),
                 'custom.css': '.brand-img{width:0!important;height:0!important}'}
        _code, findings = rehearse(logo_deck, files=files, only=['cover'])
        hits = [f for f in findings if 'shown with size 0' in f['problem']
                and 'logo' in f['problem']]
        self.assertTrue(hits, str(findings[:12]))
        self.assertEqual(hits[0]['level'], 'must')


if __name__ == '__main__':
    unittest.main()
