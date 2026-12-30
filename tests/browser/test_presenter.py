#!/usr/bin/env python3
"""Browser tests for the presenter window (lane presenter)."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'


def make_deck(folder, deck, facts=None, files=None):
    src = Path(folder) / 'src'
    src.mkdir(parents=True, exist_ok=True)
    (src / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False), encoding='utf-8')
    if facts is not None:
        (src / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False), encoding='utf-8')
    for name, content in (files or {}).items():
        (src / name).write_text(content, encoding='utf-8')
    out = Path(folder) / 'deck.html'
    p = subprocess.run([sys.executable, str(SCRIPTS / 'build.py'), str(src), '-o', str(out)],
                       capture_output=True, text=True, timeout=180)
    if p.returncode:
        raise RuntimeError(f'build failed: {p.stderr or p.stdout}')
    return out


FACTS = {'wait': {'value': 27, 'show': '27', 'source': 'Test source', 'status': 'checked'}}


def english_deck():
    return {
        'title': 'Demo talk', 'subtitle': 'A short test', 'minutes': 10,
        'short_minutes': 5, 'style': 'bureau',
        'sections': [
            {'title': 'One', 'speaker': 'Alex Morgan', 'minutes': 4,
             'handover_line': '**Sam** takes over with {{wait}}.',
             'slides': [
                 {'id': 'cover', 'type': 'cover',
                  'notes': 'Opening **bold** about {{wait}}.\n\nSecond paragraph.'},
                 {'id': 'one', 'type': 'statement', 'text': 'One idea',
                  'notes': 'Notes for one. ' * 120},
                 {'id': 'two', 'type': 'statement', 'text': 'Two idea',
                  'notes': 'Second slide notes.'},
             ]},
            {'title': 'Two', 'speaker': 'Sam Okafor',
             'slides': [
                 {'id': 'three', 'type': 'statement', 'text': 'Three idea',
                  'notes': 'Third slide notes.'},
                 {'id': 'four', 'type': 'statement', 'text': 'Four idea',
                  'notes': 'Fourth slide notes.', 'optional': True},
             ]},
        ],
        'backup': [
            {'id': 'b1', 'type': 'statement', 'text': 'Backup one', 'notes': 'Extra notes.'},
            {'id': 'b2', 'type': 'statement', 'text': 'Backup two', 'notes': 'More notes.'},
        ],
        'qa': [
            {'q': 'How much?', 'a': 'About {{wait}}.'},
            {'q': 'Why?', 'a': 'Because **it** works.'},
        ],
    }


def late_deck():
    return {
        'title': 'Late talk', 'minutes': 0.05, 'style': 'bureau',
        'sections': [
            {'title': 'Start', 'speaker': 'Alex', 'minutes': 0.03,
             'slides': [
                 {'id': 'cover', 'type': 'cover', 'notes': 'Cover notes.'},
                 {'id': 'one', 'type': 'statement', 'text': 'One', 'notes': 'One notes.'},
             ]},
            {'title': 'End', 'speaker': 'Sam',
             'slides': [
                 {'id': 'two', 'type': 'statement', 'text': 'Two', 'notes': 'Two notes.'},
             ]},
        ],
    }


def share_deck():
    return {
        'title': 'Shared budget', 'minutes': 10, 'short_minutes': 6, 'style': 'bureau',
        'handover': False,
        'sections': [
            {'title': 'A', 'speaker': 'A', 'minutes': 4, 'slides': [
                {'id': 'a1', 'type': 'statement', 'text': 'A1', 'notes': 'A notes.'},
            ]},
            {'title': 'B', 'speaker': 'B', 'slides': [
                {'id': 'b1', 'type': 'statement', 'text': 'B1', 'notes': 'B notes.'},
            ]},
            {'title': 'C', 'speaker': 'C', 'slides': [
                {'id': 'c1', 'type': 'statement', 'text': 'C1', 'notes': 'C notes.'},
                {'id': 'c2', 'type': 'statement', 'text': 'C2', 'notes': 'C notes.'},
                {'id': 'c3', 'type': 'statement', 'text': 'C3', 'notes': 'C notes.'},
            ]},
        ],
    }


def rtl_deck():
    words = {
        'next': 'التالي', 'question': 'سؤال', 'answer': 'إجابة', 'hands': 'أيدٍ',
        'example': 'أصوات مثال', 'thanks': 'شكرًا',
        'presenterNotes': 'ملاحظات', 'presenterNoNotes': 'لا ملاحظات لهذه الشريحة.',
        'presenterSmallerNotes': 'خط أصغر', 'presenterLargerNotes': 'خط أكبر',
        'presenterTimeLeft': 'الوقت المتبقي', 'presenterElapsed': 'الزمن',
        'presenterThisSection': 'هذا القسم',
        'presenterLeft': 'متبقٍ', 'presenterPlan': 'الخطة {time}',
        'presenterBehindMin': 'متأخر {n} دقائق', 'presenterBehindOneMin': 'متأخر دقيقة',
        'presenterBehindSec': 'متأخر {n} ثوانٍ', 'presenterBehindOneSec': 'متأخر ثانية',
        'presenterPause': 'إيقاف مؤقت', 'presenterResume': 'متابعة', 'presenterReset': 'تصفير',
        'presenterNextPress': 'الضغطة التالية', 'presenterNextSlide': 'الشريحة التالية',
        'presenterEndTalk': 'نهاية العرض', 'showEndBackup': 'نهاية الشرائح الاحتياطية',
        'showFinishAnim': 'إنهاء الحركة', 'showRevealAnswer': 'إظهار الإجابة',
        'showRevealResult': 'إظهار النتيجة', 'showSectionNext': 'عنوان القسم: ',
        'presenterBack': 'رجوع', 'presenterNextButton': 'التالي',
        'presenterBlackScreen': 'شاشة سوداء', 'presenterHandover': 'التسليم',
        'presenterNextSpeaker': 'التالي: {who}', 'presenterSlideOf': 'الشريحة {n} من {total}',
        'presenterBackupOf': 'احتياطية {n} من {total}', 'presenterSectionTitle': 'عنوان القسم',
        'presenterQaTitle': 'أسئلة وأجوبة', 'presenterBackupTitle': 'شرائح احتياطية',
        'presenterOptionalTitle': 'شرائح اختيارية', 'presenterProblemsTitle': 'مشاكل',
        'presenterConnectionLost': 'انقطع الاتصال بالعرض. أغلق هذه النافذة وافتح العرض واضغط P.',
        'presenterPopupBlocked': 'اسمح بالنوافذ المنبثقة لهذا الملف ثم اضغط P مرة أخرى',
    }
    return {
        'title': 'طريقتان للانتظار', 'subtitle': 'قصة قصيرة', 'style': 'bureau',
        'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG', 'minutes': 10, 'words': words,
        'sections': [
            {'title': 'المشكلة', 'speaker': 'ليلى حسن', 'minutes': 4,
             'handover_line': 'الآن يشرح سام كيف يعمل الصف الواحد.',
             'slides': [
                 {'id': 'cover', 'type': 'cover',
                  'notes': 'مرحبًا بالجميع. هذه **نقطة** عن {{wait}}.\n\nفقرة ثانية.'},
                 {'id': 'points', 'type': 'points', 'title': 'ثلاثة أسباب',
                  'items': [
                      {'icon': 'clock', 'head': 'سبب أول', 'text': 'شرح قصير.'},
                      {'icon': 'users', 'head': 'سبب ثان', 'text': 'شرح قصير.'},
                  ],
                  'notes': 'ثلاث **نقاط** قصيرة تشرح {{wait}}.'},
             ]},
            {'title': 'الحل', 'speaker': 'Sam Okafor',
             'slides': [
                 {'id': 'end', 'type': 'statement', 'text': 'شكرًا', 'notes': 'خاتمة.'},
             ]},
        ],
        'backup': [{'id': 'bk', 'type': 'statement', 'text': 'احتياطي', 'notes': 'ملاحظة.'}],
        'qa': [{'q': 'هل هذا متاح؟', 'a': 'نعم، عن {{wait}}.'}],
    }


def clock_seconds(text):
    m, s = text.strip().split(':')
    return int(m) * 60 + int(s)


class PresenterCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='sk-presenter-'))
        cls.decks = {}
        cls.decks['main'] = make_deck(cls.tmp / 'main', english_deck(), FACTS)
        cls.decks['late'] = make_deck(cls.tmp / 'late', late_deck(), FACTS)
        cls.decks['share'] = make_deck(cls.tmp / 'share', share_deck(), FACTS)
        cls.decks['rtl'] = make_deck(cls.tmp / 'rtl', rtl_deck(), FACTS)
        custom_js = (
            'window.KIT_PARTS = window.KIT_PARTS || {};\n'
            'window.KIT_PARTS.spy = function () {\n'
            '  window.__partBuilds = (window.__partBuilds || 0) + 1;\n'
            '  return { next() { window.__partNexts = (window.__partNexts || 0) + 1;'
            ' return false; } };\n'
            '};\n'
        )
        unsafe = {
            'title': 'Unsafe next', 'style': 'bureau',
            'sections': [
                {'title': 'One', 'speaker': 'A', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'notes': 'Cover.'},
                    {'id': 'unsafe', 'type': 'custom', 'part': 'spy',
                     'title': 'Safe next',
                     'html': '<div class="x"><script>window.__cloned=1</script>'
                             '<audio autoplay></audio><video autoplay></video>'
                             '<iframe srcdoc="x"></iframe>'
                             '<img alt="x" onerror="window.__cloned=2">'
                             '<b>Safe next</b></div>',
                     'notes': 'Unsafe notes.'},
                    {'id': 'last', 'type': 'statement', 'text': 'Last', 'notes': 'End.'},
                ]},
                {'title': 'Two', 'speaker': 'B', 'slides': [
                    {'id': 'other', 'type': 'statement', 'text': 'Other', 'notes': 'Other.'},
                ]},
            ],
        }
        cls.decks['unsafe'] = make_deck(cls.tmp / 'unsafe', unsafe, FACTS,
                                        {'custom.js': custom_js})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @contextlib.contextmanager
    def browser(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest('Playwright is not installed')
        pw = sync_playwright().start()
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
        try:
            yield ctx
        finally:
            browser.close()
            pw.stop()

    def open_deck(self, ctx, name, errors):
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append('main: ' + str(e)))
        page.on('console', lambda m: errors.append('main console: ' + m.text)
                if m.type == 'error' else None)
        page.goto(Path(self.decks[name]).resolve().as_uri())
        page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
        page.wait_for_timeout(150)
        return page

    def open_presenter(self, page, errors):
        ctx = page.context
        with ctx.expect_page(timeout=5000) as info:
            page.keyboard.press('p')
        pop = info.value
        pop.on('pageerror', lambda e: errors.append('pop: ' + str(e)))
        pop.on('console', lambda m: errors.append('pop console: ' + m.text)
               if m.type == 'error' else None)
        pop.wait_for_selector('#notesLabel', timeout=8000)
        pop.wait_for_function("document.getElementById('where').textContent.length > 0",
                              timeout=5000)
        pop.wait_for_timeout(150)
        return pop

    def show_id(self, page, slide_id):
        return page.evaluate('(id) => { const i = KIT.els.findIndex(e => e.id === id);'
                             ' if (i >= 0) KIT.show(i, {full: true}); return i; }', slide_id)

    def wait_idle(self, page, timeout=5000):
        page.wait_for_function('!KIT.state().playing', timeout=timeout)

    def wait_text(self, locator, text, timeout=5000):
        self.assertIn(text, locator.inner_text(), f'expected {text!r} in {locator.inner_text()!r}')

    def test_notes_hierarchy_preview_and_size(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'cover')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            self.assertEqual(pop.title(), 'Presenter')
            self.assertIn('Demo talk', pop.inner_text('#sayTitle'))
            self.assertIn('Slide 1 of 5', pop.inner_text('#where'))
            notes = pop.inner_html('#notes')
            self.assertIn('<strong>bold</strong>', notes)
            self.assertIn('27', notes)
            self.assertEqual(notes.count('<p>'), 2)
            sizes = pop.evaluate(
                "(() => { const f = id => parseFloat(getComputedStyle("
                "document.getElementById(id)).fontSize);"
                " return {notes: f('notes'), time: f('timeLeft'), next: f('nextSays')}; })()")
            self.assertGreater(sizes['notes'], sizes['time'])
            self.assertGreater(sizes['time'], sizes['next'])
            self.assertGreaterEqual(sizes['notes'], 24)
            self.assertIn('One idea', pop.inner_text('#nextSays'))
            stage = pop.evaluate(
                "document.getElementById('preview').shadowRoot"
                ".querySelector('#stage').innerHTML")
            self.assertIn('One idea', stage)
            self.assertTrue(pop.evaluate(
                "document.getElementById('preview').shadowRoot"
                ".querySelector('#stage').style.transform.startsWith('scale(')"))
            self.assertFalse(pop.is_visible('#handoverCard'))
            self.assertEqual(errors, [])

    def test_notes_size_buttons_and_scroll_do_not_move_talk(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'one')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            pop.set_viewport_size({'width': 900, 'height': 600})
            pop.wait_for_timeout(200)
            base = pop.evaluate(
                "parseFloat(getComputedStyle(document.getElementById('notes')).fontSize)")
            pop.click('#fontUp')
            pop.wait_for_timeout(200)
            bigger = pop.evaluate(
                "parseFloat(getComputedStyle(document.getElementById('notes')).fontSize)")
            self.assertGreater(bigger, base)
            pop.click('#fontDown')
            pop.click('#fontDown')
            pop.wait_for_timeout(200)
            smaller = pop.evaluate(
                "parseFloat(getComputedStyle(document.getElementById('notes')).fontSize)")
            self.assertLess(smaller, base)
            box = pop.evaluate(
                "(() => { const n = document.getElementById('notes');"
                " return {over: n.scrollHeight > n.clientHeight,"
                "  fs: getComputedStyle(n).fontSize}; })()")
            self.assertTrue(box['over'], 'long notes should scroll on a small window')
            before = page.evaluate('KIT.state().i')
            pop.evaluate("document.getElementById('notes').scrollTop = 150")
            pop.hover('#notes')
            pop.mouse.wheel(0, 240)
            pop.wait_for_timeout(200)
            self.assertEqual(page.evaluate('KIT.state().i'), before)
            pop.reload()
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function(
                "document.getElementById('where').textContent.length > 0", timeout=5000)
            pop.wait_for_timeout(300)
            after = pop.evaluate(
                "parseFloat(getComputedStyle(document.getElementById('notes')).fontSize)")
            self.assertAlmostEqual(after, smaller, delta=0.5)
            self.assertEqual(errors, [])

    def test_clock_starts_on_first_move_pause_reset_section(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'cover')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            self.assertEqual(pop.inner_text('#timeLeft'), '10:00')
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            pop.wait_for_timeout(800)
            self.assertEqual(pop.inner_text('#clock'), '0:00')
            self.assertEqual(pop.inner_text('#timeLeft'), '10:00')
            self.show_id(page, 'one')
            pop.wait_for_timeout(1300)
            self.assertNotEqual(pop.inner_text('#clock'), '0:00')
            self.assertIn(pop.inner_text('#timeLeft'), ('9:59', '9:58', '9:57'))
            self.assertIn(pop.inner_text('#sectionLeft'), ('4:00', '3:59', '3:58'))
            pop.click('#pause')
            pop.wait_for_timeout(300)
            self.assertEqual(pop.inner_text('#pause'), 'Resume')
            clock, left = pop.inner_text('#clock'), pop.inner_text('#timeLeft')
            pop.wait_for_timeout(1100)
            self.assertEqual((pop.inner_text('#clock'), pop.inner_text('#timeLeft')),
                             (clock, left))
            pop.click('#pause')
            pop.wait_for_timeout(1000)
            self.assertNotEqual(pop.inner_text('#pause'), 'Resume')
            self.assertNotEqual(pop.inner_text('#clock'), clock)
            pop.click('#reset')
            pop.wait_for_timeout(300)
            self.assertIn(pop.inner_text('#clock'), ('0:00', '0:01'))
            self.assertIn(pop.inner_text('#timeLeft'), ('10:00', '9:59'))
            self.show_id(page, 'three')
            pop.wait_for_timeout(500)
            self.assertEqual(pop.inner_text('#sectionLeft'), '6:00')
            self.assertEqual(pop.inner_text('#sectionTitle'), 'Two')
            self.assertEqual(pop.inner_text('#sectionWho'), 'Sam Okafor')
            self.assertEqual(errors, [])

    def test_late_is_said_in_words(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'late', errors)
            self.show_id(page, 'one')
            pop = self.open_presenter(page, errors)
            pop.wait_for_timeout(3900)
            self.assertEqual(pop.inner_text('#timeLeft'), '0:00')
            pace = pop.inner_text('#pace')
            self.assertIn('behind', pace)
            self.assertRegex(pace, r'\b(second|minute)s? behind')
            section = pop.inner_text('#sectionLeft')
            self.assertIn('behind', section)
            self.assertTrue(pop.evaluate(
                "document.getElementById('timeLeft').classList.contains('late')"))
            self.assertEqual(errors, [])

    def test_shared_section_time_and_short_minutes(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'share', errors)
            self.show_id(page, 'a1')
            pop = self.open_presenter(page, errors)
            pop.wait_for_timeout(200)
            self.assertEqual(pop.inner_text('#timeLeft'), '10:00')
            # section B has 1 of 4 remaining slides; A has explicit 4 min
            self.show_id(page, 'b1')
            pop.wait_for_timeout(350)
            self.assertEqual(pop.inner_text('#sectionLeft'), '1:30')
            self.show_id(page, 'c1')
            pop.wait_for_timeout(350)
            self.assertEqual(pop.inner_text('#sectionLeft'), '4:30')
            page.evaluate(
                "(() => { const old = KIT.state; KIT.state = () =>"
                " Object.assign({}, old.call(KIT), {short: true}); })()")
            pop.wait_for_timeout(700)
            self.assertIn(pop.inner_text('#timeLeft'), ('6:00', '5:59'))
            self.assertIn(pop.inner_text('#sectionLeft'), ('1:30', '1:29'))
            self.show_id(page, 'b1')
            pop.wait_for_timeout(350)
            self.assertIn(pop.inner_text('#sectionLeft'), ('0:30', '0:29'))
            self.assertEqual(errors, [])

    def test_handover_on_section_end_and_title_slide(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'one')
            pop = self.open_presenter(page, errors)
            self.assertFalse(pop.is_visible('#handoverCard'))
            self.show_id(page, 'two')
            pop.wait_for_timeout(300)
            self.assertTrue(pop.is_visible('#handoverCard'))
            text = pop.inner_text('#handoverCard')
            self.assertIn('Sam', text)
            self.assertIn('27', text)
            self.assertIn('Next: Sam Okafor', text)
            title_index = page.evaluate(
                'KIT.L.findIndex(s => s.auto)')
            page.evaluate('(i) => KIT.show(i, {full: true})', title_index)
            pop.wait_for_timeout(400)
            self.assertTrue(pop.is_visible('#handoverCard'))
            self.assertIn('Next: Sam Okafor', pop.inner_text('#handoverCard'))
            self.assertIn('27', pop.inner_text('#handoverCard'))
            self.assertIn('Section title', pop.inner_text('#where'))
            self.assertEqual(errors, [])

    def test_qa_backup_optional_and_problems_lists(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'one')
            pop = self.open_presenter(page, errors)
            tray = pop.inner_text('#tray')
            self.assertIn('Questions and answers 2', tray)
            self.assertIn('Backup slides 2', tray)
            self.assertIn('Optional slides 1', tray)
            pop.click('.tab[data-tab="qa"]')
            pop.wait_for_timeout(150)
            self.assertIn('How much?', pop.inner_text('#panel'))
            pop.click('.qa-q')
            pop.wait_for_timeout(100)
            self.assertTrue(pop.is_visible('.qa-item.open .qa-a'))
            self.assertIn('27', pop.inner_text('.qa-item.open .qa-a'))
            self.assertEqual(pop.evaluate(
                "document.querySelector('.qa-item.open .qa-q')"
                ".getAttribute('aria-expanded')"), 'true')
            pop.click('.tab[data-tab="backups"]')
            pop.wait_for_timeout(100)
            self.assertIn('Backup one', pop.inner_text('#panel'))
            pop.click('#panel .jump:nth-child(2)')
            pop.wait_for_timeout(400)
            self.assertEqual(page.evaluate('KIT.state().id'), 'b2')
            self.assertIn('Backup 2 of 2', pop.inner_text('#where'))
            pop.click('.tab[data-tab="optional"]')
            pop.wait_for_timeout(100)
            pop.click('#panel .jump')
            pop.wait_for_timeout(400)
            self.assertEqual(page.evaluate('KIT.state().id'), 'four')
            page.evaluate(
                "KIT.problems = [{slide: 'two', problem: 'This slide could not be drawn'},"
                " 'A custom part failed']; true")
            pop.wait_for_timeout(700)
            self.assertIn('Problems 2', pop.inner_text('#tray'))
            pop.click('.tab[data-tab="problems"]')
            pop.wait_for_timeout(100)
            panel = pop.inner_text('#panel')
            self.assertIn('This slide could not be drawn', panel)
            self.assertIn('A custom part failed', panel)
            self.assertEqual(errors, [])

    def test_buttons_talk_keys_focus_typing_and_black(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'one')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            self.assertTrue(pop.is_visible('#back'))
            self.assertTrue(pop.is_visible('#nextBtn'))
            self.assertTrue(pop.is_visible('#blackBtn'))
            pop.click('#nextBtn')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            pop.click('#back')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            page.evaluate(
                "window.__keys = []; window.addEventListener('keydown',"
                " e => window.__keys.push(e.key), true); true")
            pop.click('#blackBtn')
            pop.wait_for_timeout(250)
            self.assertTrue(page.evaluate(
                "(() => (window.__keys || []).includes('b') ||"
                " (typeof KIT.curtainUp === 'function' && KIT.curtainUp()))()"))
            page.evaluate(
                "if (typeof KIT.curtainUp === 'function' && KIT.curtainUp())"
                " KIT.toggleCurtain(); true")
            self.show_id(page, 'one')
            self.wait_idle(page)
            pop.wait_for_timeout(300)
            pop.click('#pause')
            pop.wait_for_timeout(200)
            self.assertEqual(pop.evaluate('document.activeElement.tagName'), 'BODY')
            pop.keyboard.press('Space')
            pop.wait_for_timeout(450)
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            self.assertEqual(pop.inner_text('#pause'), 'Resume')
            self.show_id(page, 'one')
            self.wait_idle(page)
            pop.wait_for_timeout(300)
            pop.evaluate(
                "(() => { const i = document.createElement('input');"
                " i.id = 'typing-test'; document.body.appendChild(i); i.focus(); })()")
            pop.keyboard.type('b x', delay=25)
            pop.keyboard.press('ArrowRight')
            pop.wait_for_timeout(250)
            self.assertEqual(pop.eval_on_selector('#typing-test', 'e => e.value'), 'b x')
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            pop.evaluate("document.getElementById('typing-test').blur()")
            pop.keyboard.press('ArrowRight')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            pop.keyboard.press('ArrowLeft')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'one')
            pop.keyboard.press('Home')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'cover')
            pop.keyboard.press('End')
            pop.wait_for_timeout(350)
            self.assertEqual(page.evaluate('KIT.state().id'), 'four')
            pop.keyboard.press('p')
            pop.wait_for_timeout(300)
            self.assertEqual(len(ctx.pages), 2)
            self.assertFalse(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            self.assertEqual(errors, [])

    def test_preview_never_runs_code_plays_sound_or_clones_handlers(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'unsafe', errors)
            self.show_id(page, 'cover')
            self.wait_idle(page)
            self.assertEqual(page.evaluate('window.__partBuilds'), 1)
            pop = self.open_presenter(page, errors)
            self.assertIn('Safe next', pop.inner_text('#nextSays'))
            info = pop.evaluate(
                "(() => { const root = document.getElementById('preview').shadowRoot;"
                " const stage = root.querySelector('#stage');"
                " const html = stage.innerHTML;"
                " return {html, cloned: window.__cloned === undefined}; })()")
            self.assertTrue(info['cloned'])
            self.assertIn('Safe next', info['html'])
            for bad in ('<script', '<audio', '<video', '<iframe', 'onerror'):
                self.assertNotIn(bad, info['html'])
            self.assertEqual(page.evaluate('window.__partBuilds'), 1)
            self.assertIsNone(page.evaluate('window.__partNexts'))
            self.assertEqual(errors, [])

    def test_reloads_reconnect_reopen_and_main_closed(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'one')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            pop.wait_for_timeout(1200)
            self.assertNotEqual(pop.inner_text('#clock'), '0:00')
            page.keyboard.press('p')
            page.wait_for_timeout(400)
            self.assertEqual(len(ctx.pages), 2)
            self.assertFalse(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            pop.reload()
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function(
                "document.getElementById('where').textContent.includes('Slide 2')",
                timeout=5000)
            pop.wait_for_timeout(400)
            self.assertFalse(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            before = pop.inner_text('#clock')
            page.reload()
            page.wait_for_function('document.documentElement.dataset.ready', timeout=15000)
            page.wait_for_timeout(800)
            self.assertFalse(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            self.assertIn('Slide 2', pop.inner_text('#where'))
            self.assertGreaterEqual(clock_seconds(pop.inner_text('#clock')),
                                    clock_seconds(before))
            page.wait_for_function('!KIT.state().playing', timeout=6000)
            pop.click('#nextBtn')
            page.wait_for_timeout(400)
            self.assertEqual(page.evaluate('KIT.state().id'), 'two')
            # reloading the popup after a main reload: old blob URL is gone
            try:
                pop.reload()
            except Exception:
                pass
            page.wait_for_timeout(1900)
            pop = ctx.pages[-1]
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function(
                "document.getElementById('where').textContent.length > 0", timeout=5000)
            self.assertTrue(pop.url.startswith('blob:'))
            pop.wait_for_timeout(400)
            self.assertFalse(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            self.assertIn('Slide 3', pop.inner_text('#where'))
            pop.close()
            page.wait_for_timeout(400)
            self.assertEqual(len(ctx.pages), 1)
            with ctx.expect_page(timeout=5000) as info:
                page.keyboard.press('p')
            pop = info.value
            pop.wait_for_selector('#notesLabel', timeout=8000)
            pop.wait_for_function(
                "document.getElementById('where').textContent.length > 0", timeout=5000)
            pop.wait_for_timeout(300)
            self.assertNotEqual(pop.inner_text('#clock'), '0:00')
            page.close()
            pop.wait_for_timeout(2300)
            self.assertTrue(pop.evaluate(
                "document.getElementById('lost').classList.contains('on')"))
            lost = pop.inner_text('#lost')
            self.assertIn('lost', lost.lower())
            self.assertIn('P', lost)
            self.assertEqual(errors, [])

    def test_blocked_popup_shows_only_notice_for_a_few_seconds(self):
        errors = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            page.evaluate('window.open = () => null')
            page.keyboard.press('p')
            page.wait_for_selector('#popup-notice', timeout=3000)
            self.assertEqual(page.inner_text('#popup-notice'),
                             'Allow pop-ups for this file, then press P again')
            self.assertEqual(len(ctx.pages), 1)
            note = page.evaluate(
                "(() => { const n = document.getElementById('note');"
                " return n ? {on: n.classList.contains('on'),"
                "  display: getComputedStyle(n).display} : {on: false, display: 'none'}; })()")
            self.assertFalse(note['on'])
            self.assertEqual(note['display'], 'none')
            box = page.evaluate(
                "(() => { const e = document.getElementById('popup-notice');"
                " const r = e.getBoundingClientRect(); const s = getComputedStyle(e);"
                " return {l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width,"
                "  h: r.height, bg: s.backgroundColor, text: e.textContent,"
                "  iw: innerWidth, ih: innerHeight}; })()")
            self.assertLess(box['w'], box['iw'] / 2)
            self.assertLess(box['h'], box['ih'] / 4)
            self.assertGreaterEqual(box['l'], 0)
            self.assertGreaterEqual(box['t'], 0)
            self.assertLessEqual(box['r'], box['iw'])
            self.assertLessEqual(box['b'], box['ih'])
            self.assertNotEqual(box['bg'], 'rgb(0, 0, 0)')
            page.wait_for_timeout(4300)
            self.assertIsNone(page.query_selector('#popup-notice'))
            self.assertEqual(errors, [])

    def test_english_and_rtl_at_three_sizes(self):
        errors = []
        shots = os.environ.get('PRESENTER_SHOTS')
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'main', errors)
            self.show_id(page, 'two')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors)
            for width, height in ((900, 600), (1280, 720), (1440, 900)):
                pop.set_viewport_size({'width': width, 'height': height})
                pop.wait_for_timeout(200)
                self.check_layout(pop, width, height)
                if shots:
                    Path(shots).mkdir(parents=True, exist_ok=True)
                    pop.screenshot(path=str(Path(shots) / f'en-{width}x{height}.png'))
            self.assertEqual(errors, [])
        errors2 = []
        with self.browser() as ctx:
            page = self.open_deck(ctx, 'rtl', errors2)
            self.show_id(page, 'points')
            self.wait_idle(page)
            pop = self.open_presenter(page, errors2)
            self.assertEqual(pop.evaluate('document.documentElement.dir'), 'rtl')
            self.assertEqual(pop.evaluate('document.documentElement.lang'), 'ar')
            self.assertIn('ملاحظات', pop.inner_text('#notesLabel'))
            self.assertIn('الوقت المتبقي', pop.inner_text('#timeLabel'))
            self.assertIn('<strong>نقاط</strong>', pop.inner_html('#notes'))
            self.assertIn('27', pop.inner_text('#notes'))
            self.assertIn('عنوان القسم', pop.inner_text('#nextSays'))
            self.assertNotIn('section title', pop.inner_text('#nextSays'))
            self.assertRegex(pop.inner_text('#where'), r'الشريحة [٠-٩]+ من [٠-٩]+')
            self.assertRegex(pop.inner_text('#timeLeft'), r'^[٠-٩]+:[٠-٩]{2}$')
            self.assertRegex(pop.inner_text('#clock'), r'^[٠-٩]+:[٠-٩]{2}$')
            self.assertRegex(pop.inner_text('#sectionLeft'), r'^[٠-٩]+:[٠-٩]{2}$')
            self.assertRegex(pop.locator('#tabs .tab').first.inner_text(),
                             r'[٠-٩]+$')
            boxes = pop.evaluate(
                "(() => { const n = document.querySelector('.notes-pane')"
                ".getBoundingClientRect(); const s = document.querySelector('.side')"
                ".getBoundingClientRect(); return {nl: n.left, nr: n.right,"
                " sl: s.left, sr: s.right}; })()")
            self.assertGreater(boxes['nl'], boxes['sl'])
            self.assertGreater(boxes['nr'], boxes['sr'])
            self.assertEqual(pop.evaluate(
                "document.getElementById('preview').shadowRoot"
                ".querySelector('#stage').getAttribute('dir')"), 'rtl')
            for width, height in ((900, 600), (1280, 720), (1440, 900)):
                pop.set_viewport_size({'width': width, 'height': height})
                pop.wait_for_timeout(200)
                self.check_layout(pop, width, height)
                if shots:
                    pop.screenshot(path=str(Path(shots) / f'ar-{width}x{height}.png'))
            self.assertEqual(errors2, [])

    def check_layout(self, pop, width, height):
        info = pop.evaluate(
            "(() => {"
            " const f = id => parseFloat(getComputedStyle(document.getElementById(id)).fontSize);"
            " const ids = ['back','nextBtn','blackBtn','fontDown','fontUp','timeLeft','nextSays',"
            " 'preview','notes','sectionCard'];"
            " const rects = {};"
            " for (const id of ids) { const e = document.getElementById(id);"
            "  if (e && getComputedStyle(e).display !== 'none') { const r = e.getBoundingClientRect();"
            "   rects[id] = {l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width,"
            "    h: r.height}; } }"
            " return {SW: document.documentElement.scrollWidth, IW: innerWidth,"
            "  IH: innerHeight, fs: {notes: f('notes'), time: f('timeLeft'), next: f('nextSays')},"
            "  rects}; })()")
        self.assertLessEqual(info['SW'], width + 1, f'horizontal overflow at {width}x{height}')
        self.assertGreaterEqual(info['fs']['notes'], 24)
        self.assertGreater(info['fs']['notes'], info['fs']['time'])
        self.assertGreater(info['fs']['time'], info['fs']['next'])
        for key, rect in info['rects'].items():
            self.assertGreater(rect['w'], 0, f'{key} has no width at {width}x{height}')
            self.assertGreater(rect['h'], 0, f'{key} has no height at {width}x{height}')
            self.assertGreaterEqual(rect['l'], -1, f'{key} off left at {width}x{height}')
            self.assertLessEqual(rect['r'], width + 1, f'{key} off right at {width}x{height}')
            self.assertGreaterEqual(rect['t'], -1, f'{key} off top at {width}x{height}')
            self.assertLessEqual(rect['b'], height + 1, f'{key} off bottom at {width}x{height}')
        self.assertGreaterEqual(info['rects']['notes']['h'], 150)
        self.assertGreaterEqual(info['rects']['preview']['h'], 40)


if __name__ == '__main__':
    unittest.main()
