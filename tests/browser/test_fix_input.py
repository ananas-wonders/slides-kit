"""Fix-round browser checks for the input lane: focus, vote keys, edit notes,
Arabic words, winner mark, quiz clock, help, jump, decorative art, forced colours."""
import base64
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = ('bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop')
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk'
    '+A8AAQUBAScY42YAAAAASUVORK5CYII=')

FOCUS_DECK = {
    'title': 'Focus deck',
    'sections': [{'title': 'One', 'slides': [
        {'id': 'cover', 'type': 'cover', 'title': 'Cover', 'notes': 'Cover note'},
        {'id': 'vote', 'type': 'vote', 'title': 'Pick one',
         'options': ['Alpha', 'Beta'], 'example': [2, 1],
         'verdict': 'Alpha wins.', 'notes': 'Vote note'},
        {'id': 'quiz', 'type': 'quiz', 'question': 'Why?',
         'options': ['No', 'Yes'], 'answer': 1, 'why': 'Because.', 'seconds': 30,
         'notes': 'Quiz note'},
        {'id': 'explore', 'type': 'explore', 'title': 'Slider',
         'caption': 'Count', 'x': {'label': 'Members', 'min': 0, 'max': 10,
                                   'start': 0, 'end': 6, 'step': 1},
         'series': [{'name': 'Money', 'expr': '2*x'}],
         'say': 'At {x}: {a}.', 'notes': 'Explore note'},
        {'id': 'end', 'type': 'statement', 'text': 'End', 'notes': 'End note'},
    ]}],
}


def type_key(page, key, code=''):
    page.evaluate("""([k, c]) => window.dispatchEvent(new KeyboardEvent('keydown',
      {key: k, code: c, bubbles: true, cancelable: true}))""", [key, code])
    page.wait_for_timeout(60)


def show(deck, ident, full=False):
    index = deck.page.evaluate('(id) => KIT.els.findIndex(e => e.id === id)', ident)
    if index < 0:
        raise AssertionError(f'no slide {ident!r}')
    deck.page.evaluate('([i, f]) => KIT.show(i, {full: f})', [index, full])
    if not full:
        deck.page.wait_for_function('!KIT.state().playing', timeout=8000)
    deck.page.wait_for_timeout(80)


def active(deck):
    return deck.page.evaluate("""() => {
      const a = document.activeElement;
      return a ? {tag: a.tagName, id: a.id, cls: String(a.className),
        label: a.getAttribute ? a.getAttribute('aria-label') : null,
        inSlide: !!(a.closest && a.closest('.slide.on'))} : null;
    }""")


class FocusAndVoteKeysTests(unittest.TestCase):
    def test_button_focus_enter_and_escape_and_vote_keys(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page
            show(deck, 'vote')
            plus = page.locator('.slide.on .tal button[data-i="0"][data-d="1"]')
            plus.focus()
            page.keyboard.press('Enter')
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), '1')
            self.assertTrue(active(deck)['inSlide'])
            self.assertEqual(active(deck)['tag'], 'BUTTON')
            page.keyboard.press('Enter')
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), '2')
            self.assertEqual(deck.state()['id'], 'vote')
            self.assertFalse(deck.state()['rev'])
            # clicking the word hands or near the count never reveals the result
            box = page.locator('.slide.on .tal span').first.bounding_box()
            page.mouse.click(box['x'] + box['width'] * .25, box['y'] + box['height'] / 2)
            page.wait_for_timeout(80)
            self.assertFalse(deck.state()['rev'], 'click on hands must not reveal')
            # Enter in a count field only confirms the count
            field = page.locator('.slide.on .tal .cnt').nth(1)
            field.click()
            page.keyboard.type('4')
            page.keyboard.press('Enter')
            page.wait_for_timeout(80)
            self.assertFalse(deck.state()['rev'], 'Enter in a count field must not reveal')
            self.assertEqual(page.locator('.slide.on .tal .cnt').nth(1).inner_text(), '4')
            self.assertTrue(active(deck)['inSlide'])
            # Escape in a count field keeps focus in the slide (not body)
            field.click()
            page.keyboard.type('5')
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            self.assertTrue(active(deck)['inSlide'], active(deck))
            # keys 1 to 4 do not count behind a panel, under black, or after result
            before = page.locator('.slide.on .tal .cnt').first.inner_text()
            page.keyboard.press('g')
            page.wait_for_timeout(80)
            page.keyboard.type('1')
            page.wait_for_timeout(80)
            self.assertIn('1', page.locator('#panel .jump-typed').inner_text())
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), before)
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            page.keyboard.press('?')
            page.wait_for_timeout(80)
            page.keyboard.press('1')
            page.wait_for_timeout(80)
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), before)
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            page.keyboard.press('b')
            page.wait_for_timeout(80)
            page.keyboard.press('1')
            page.wait_for_timeout(80)
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), before)
            page.keyboard.press('b')
            page.wait_for_timeout(80)
            page.keyboard.press('PageDown')
            page.wait_for_timeout(120)
            self.assertTrue(deck.state()['rev'])
            pcts = page.locator('.slide.on .vo .bar b.pct').all_inner_texts()
            page.keyboard.press('3')
            page.wait_for_timeout(80)
            self.assertEqual(page.locator('.slide.on .vo .bar b.pct').all_inner_texts(), pcts)
            self.assertEqual(deck.errors, [])

    def test_quiz_clock_unit_pause_name_enter_focus(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html) as deck:
            page = deck.page
            show(deck, 'quiz')
            page.wait_for_timeout(300)
            clock = page.locator('.slide.on .cd')
            self.assertEqual(page.locator('.slide.on .cd .u').inner_text(), 's')
            label = clock.get_attribute('aria-label')
            self.assertIn('Pause timer', label)
            self.assertRegex(label, r'\d+ seconds left')
            clock.focus()
            page.keyboard.press('Enter')
            page.wait_for_timeout(120)
            self.assertIn('paused', clock.get_attribute('class'))
            self.assertEqual(active(deck)['tag'], 'BUTTON')
            self.assertEqual(deck.state()['id'], 'quiz')
            self.assertFalse(deck.state()['rev'])
            self.assertTrue(page.locator('.slide.on .cd .ps').is_visible())
            self.assertIn('Resume timer', clock.get_attribute('aria-label'))
            page.keyboard.press('Enter')
            page.wait_for_timeout(120)
            self.assertNotIn('paused', clock.get_attribute('class'))
            self.assertEqual(deck.state()['id'], 'quiz')
            self.assertFalse(deck.state()['rev'])
            self.assertIn('Pause timer', clock.get_attribute('aria-label'))
            self.assertFalse(page.locator('.slide.on .cd .ps').is_visible())
            self.assertEqual(deck.errors, [])

    def test_mouse_click_blurs_but_keyboard_does_not(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page
            show(deck, 'vote')
            plus = page.locator('.slide.on .tal button[data-i="0"][data-d="1"]')
            plus.click()
            self.assertNotEqual(active(deck)['tag'], 'BUTTON')
            plus.focus()
            page.keyboard.press('Space')
            self.assertEqual(active(deck)['tag'], 'BUTTON')
            self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), '2')
            self.assertFalse(deck.state()['rev'])


class EditNotesFocusTests(unittest.TestCase):
    def test_notes_hidden_behind_button_and_focus_returns_to_slide(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page
            show(deck, 'vote')
            page.keyboard.press('e')
            page.wait_for_timeout(100)
            notes = page.locator('.edit-notes-field')
            self.assertTrue(notes.count(), 1)
            self.assertTrue(notes.evaluate('e => e.hidden'))
            self.assertEqual(page.inner_text('#panel').count('Vote note'), 0)
            toggle = page.locator('.edit-notes-toggle')
            self.assertEqual(toggle.get_attribute('aria-expanded'), 'false')
            self.assertIn('Show speaker notes', toggle.inner_text())
            toggle.click()
            page.wait_for_timeout(60)
            self.assertTrue(page.locator('.edit-notes-field').is_visible())
            self.assertEqual(toggle.get_attribute('aria-expanded'), 'true')
            self.assertIn('Hide speaker notes', toggle.inner_text())
            field = page.locator('.edit-field:has(.edit-label:text-is("Title")) .edit-text')
            field.click()
            page.keyboard.type('X')
            page.wait_for_timeout(80)
            page.keyboard.press('Escape')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate("document.querySelector('#panel').dataset.panel || ''"), '')
            state = active(deck)
            self.assertTrue(state['inSlide'], state)
            self.assertEqual(state['tag'], 'H2')
            page.keyboard.press('e')
            page.wait_for_timeout(100)
            self.assertTrue(page.locator('.edit-notes-field').evaluate('e => e.hidden'))
            self.assertEqual(page.locator('.edit-notes-toggle').get_attribute('aria-expanded'), 'false')
            self.assertEqual(deck.errors, [])


def arabic_deck():
    img = 'images/ar.png'
    return {
        'title': 'عرض تجريبي عن العمل',
        'subtitle': 'قصة قصيرة عن الجيران والعمل معًا',
        'event': 'يوم الفريق',
        'names': ['ليلى حسن'],
        'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG',
        'sections': [
            {'title': 'البداية', 'speaker': 'ليلى حسن',
             'handover_line': 'ننتقل الآن إلى الجزء الثاني.',
             'slides': [
                 {'id': 'cover', 'type': 'cover', 'title': 'عنوان الغلاف',
                  'right': 'عشر دقائق', 'notes': 'ملاحظات الغلاف.'},
                 {'id': 'statement', 'type': 'statement', 'text': 'جملة رئيسية واضحة.',
                  'sub': 'سطر فرعي قصير.', 'notes': 'ملاحظات الجملة.'},
                 {'id': 'points', 'type': 'points', 'title': 'ثلاث نقاط مهمة',
                  'items': [
                      {'icon': 'clock', 'head': 'النقطة الأولى', 'text': 'نص قصير أول.'},
                      {'icon': 'users', 'head': 'النقطة الثانية', 'text': 'نص قصير ثان.'},
                      {'icon': 'coins', 'head': 'النقطة الثالثة', 'text': 'نص قصير ثالث.'}],
                  'notes': 'ملاحظات النقاط.'},
                 {'id': 'number', 'type': 'number', 'title': 'رقم كبير',
                  'number': '٤٢', 'unit': 'دقيقة', 'text': 'نص توضيحي للرقم.',
                  'source': 'مصدر تجريبي', 'notes': 'ملاحظات الرقم.'},
                 {'id': 'compare', 'type': 'compare', 'title': 'مقارنة بين أمرين',
                  'a': {'head': 'الجانب الأول', 'value': '١٠', 'unit': 'دقيقة',
                        'text': 'نص الجانب الأول.'},
                  'b': {'head': 'الجانب الثاني', 'value': '٢٠', 'unit': 'دقيقة',
                        'text': 'نص الجانب الثاني.'},
                  'verdict': 'الجانب الأول أفضل.', 'notes': 'ملاحظات المقارنة.'},
                 {'id': 'chart', 'type': 'chart', 'title': 'رسم بياني بسيط',
                  'caption': 'قيمة كل شهر', 'unit': 'كيلو',
                  'data': [{'label': 'الربيع', 'value': 12},
                           {'label': 'الصيف', 'value': 20}],
                  'source': 'مصدر تجريبي', 'notes': 'ملاحظات الرسم.'},
                 {'id': 'explore', 'type': 'explore', 'title': 'منزلق بسيط',
                  'caption': 'القيمة حسب العدد',
                  'x': {'label': 'الأعضاء', 'min': 0, 'max': 10, 'start': 0,
                        'end': 5, 'step': 1},
                  'series': [{'name': 'المبلغ', 'expr': 'x*2'}],
                  'say': 'عند {x} نحصل على {a}.',
                  'source': 'مصدر تجريبي', 'notes': 'ملاحظات المنزلق.'},
                 {'id': 'quiz', 'type': 'quiz', 'question': 'أي خيار صحيح؟',
                  'options': ['الخيار الأول', 'الخيار الثاني', 'الخيار الثالث'],
                  'answer': 1, 'why': 'لأن الخيار الثاني مناسب.', 'seconds': 30,
                  'notes': 'ملاحظات السؤال.'},
                 {'id': 'vote-win', 'type': 'vote', 'title': 'صوت تجريبي',
                  'options': ['الخيار الأول', 'الخيار الثاني'],
                  'example': [5, 3], 'verdict': 'فاز الخيار الأول.',
                  'source': 'مصدر تجريبي', 'notes': 'ملاحظات التصويت.'},
                 {'id': 'vote-tie', 'type': 'vote', 'title': 'تعادل تجريبي',
                  'options': ['الخيار الأول', 'الخيار الثاني'],
                  'example': [2, 2], 'verdict': 'تعادل الخياران.',
                  'notes': 'ملاحظات التعادل.'},
                 {'id': 'vote-none', 'type': 'vote', 'title': 'بلا أصوات',
                  'options': ['الخيار الأول', 'الخيار الثاني'],
                  'verdict': 'لم يصوت أحد.', 'notes': 'ملاحظات بلا أصوات.'},
                 {'id': 'vote-count', 'type': 'vote', 'title': 'عد الأيدي',
                  'options': ['الخيار الأول', 'الخيار الثاني'],
                  'verdict': 'فاز الخيار الأول بعد العد.',
                  'notes': 'ملاحظات العد.'},
                 {'id': 'steps', 'type': 'steps', 'title': 'ثلاث خطوات',
                  'items': [
                      {'when': 'أولًا', 'head': 'الخطوة الأولى', 'text': 'نص أول.'},
                      {'when': 'ثانيًا', 'head': 'الخطوة الثانية', 'text': 'نص ثان.'},
                      {'when': 'ثالثًا', 'head': 'الخطوة الثالثة', 'text': 'نص ثالث.'}],
                  'notes': 'ملاحظات الخطوات.'},
                 {'id': 'picture', 'type': 'picture', 'title': 'صورة قصيرة',
                  'image': img, 'image_alt': 'صورة تجريبية', 'say': 'تعليق الصورة.',
                  'notes': 'ملاحظات الصورة.'},
                 {'id': 'custom', 'type': 'custom', 'title': 'جزء مخصص',
                  'html': '<p>فقرة مخصصة قصيرة.</p>', 'optional': True,
                  'notes': 'ملاحظات الجزء المخصص.'},
                 {'id': 'table', 'type': 'table', 'title': 'جدول قصير',
                  'columns': ['الاسم', 'العدد'],
                  'rows': [['الصف الأول', '٣'], ['الصف الثاني', '٥']],
                  'notes': 'ملاحظات الجدول.'},
                 {'id': 'quote', 'type': 'quote', 'title': 'اقتباس',
                  'text': 'جملة مقتبسة قصيرة.', 'who': 'ليلى حسن', 'role': 'متحدثة',
                  'notes': 'ملاحظات الاقتباس.'},
                 {'id': 'code', 'type': 'code', 'title': 'شيفرة قصيرة',
                  'code': 'عدد = ١', 'notes': 'ملاحظات الشيفرة.'},
                 {'id': 'callouts', 'type': 'callouts', 'title': 'تعليقات على صورة',
                  'image': img, 'image_alt': 'صورة تجريبية للتعليقات',
                  'items': [{'x': 30, 'y': 30, 'text': 'التعليق الأول.'},
                            {'x': 65, 'y': 60, 'text': 'التعليق الثاني.'}],
                  'notes': 'ملاحظات التعليقات.'},
             ]},
            {'title': 'النهاية', 'speaker': 'سامي', 'slides': [
                {'id': 'thanks', 'type': 'thanks', 'title': 'شكرًا للحضور',
                 'text': 'نرحب بالأسئلة.', 'notes': 'ملاحظات الختام.'},
                {'id': 'break', 'type': 'break', 'title': 'استراحة قصيرة',
                 'minutes': 1, 'text': 'خذ نفسًا وعد بعد دقيقة.',
                 'notes': 'ملاحظات الاستراحة.'},
            ]},
        ],
        'backup': [
            {'id': 'backup', 'type': 'statement', 'text': 'شريحة احتياطية.',
             'notes': 'ملاحظات احتياطية.'},
        ],
    }


META_KEYS = {'id', 'type', 'part', 'style', 'lang', 'dir', 'locale', 'image',
             'image_fit', 'language'}


def latin_values(value, out, key=None):
    if key in META_KEYS:
        return out
    if isinstance(value, str):
        out.update(re.findall(r'[A-Za-z]{2,}', value))
    elif isinstance(value, list):
        for item in value:
            latin_values(item, out)
    elif isinstance(value, dict):
        for name, item in value.items():
            latin_values(item, out, name)
    return out


def page_latin_tokens(page):
    data = page.evaluate("""() => {
      const attrs = [];
      for (const el of document.querySelectorAll(
          '[aria-label],[aria-valuetext],[title],[alt],[placeholder]')) {
        if (el.closest('.chart-data')) continue;
        for (const name of ['aria-label', 'aria-valuetext', 'title', 'alt', 'placeholder']) {
          const value = el.getAttribute(name);
          if (value) attrs.push(value);
        }
      }
      const live = [...document.querySelectorAll('[aria-live],.sr')]
        .map(el => el.textContent);
      const texts = [];
      const skip = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE']);
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const value = node.textContent;
        if (!value.trim() || !node.parentElement) continue;
        let el = node.parentElement, hidden = false;
        while (el && el !== document.body) {
          if (skip.has(el.tagName) || el.closest('.chart-data') || el.closest('.sr')
              || el.hasAttribute('hidden') || el.hasAttribute('inert')) {
            hidden = true;
            break;
          }
          const cs = getComputedStyle(el);
          if (cs.display === 'none' || cs.visibility === 'hidden') {
            hidden = true;
            break;
          }
          el = el.parentElement;
        }
        if (hidden) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        const rects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0);
        if (!rects.some(r => r.right > 0 && r.bottom > 0
            && r.left < innerWidth && r.top < innerHeight)) continue;
        texts.push(value);
      }
      return {text: texts.join(' '), title: document.title, attrs, live};
    }""")
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send('Accessibility.enable')
        tree = cdp.send('Accessibility.getFullAXTree')
    finally:
        cdp.detach()
    content_roles = {'StaticText', 'InlineTextBox', 'columnheader', 'rowheader', 'cell'}
    names = []
    for node in tree['nodes']:
        if node.get('ignored'):
            continue
        role = (node.get('role') or {}).get('value') or ''
        if role in content_roles:
            continue
        name = (node.get('name') or {}).get('value') or ''
        if name:
            names.append(name)
    parts = [data['text'], data['title'], *data['attrs'], *data['live'], *names]
    return set(re.findall(r'[A-Za-z]{2,}', '\n'.join(parts)))

class ArabicWordsTests(unittest.TestCase):
    def test_every_type_panel_and_state_has_no_stray_latin_words(self):
        deck_def = arabic_deck()
        allowed = latin_values(deck_def, set())
        problems = []
        with helpers.built(deck_def, files={'images/ar.png': PNG},
                           style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as deck:
            page = deck.page

            def check(label):
                found = page_latin_tokens(page) - allowed
                if found:
                    problems.append(f'{label}: {sorted(found)}')

            total = page.evaluate('KIT.L.length')
            for i in range(total):
                ident = page.evaluate('(i) => KIT.L[i].id || ("slide " + i)', i)
                kind = page.evaluate('(i) => KIT.L[i].type', i)
                page.evaluate('(i) => KIT.show(i)', i)
                page.wait_for_timeout(60)
                if kind == 'vote':
                    check(f'vote counting {ident}')
                    if ident == 'vote-count':
                        page.keyboard.press('1')
                        page.keyboard.press('1')
                        page.keyboard.press('2')
                        page.keyboard.press('Space')
                        page.wait_for_timeout(100)
                    else:
                        page.evaluate('KIT.next()')
                        page.wait_for_timeout(100)
                    check(f'vote result {ident}')
                elif kind == 'quiz':
                    check(f'quiz open {ident}')
                    page.evaluate('KIT.next()')
                    page.wait_for_timeout(100)
                    check(f'quiz revealed {ident}')
                elif kind == 'break':
                    check(f'break idle {ident}')
                    page.locator('.slide.on .bbtns .go').click()
                    page.wait_for_timeout(120)
                    check(f'break running {ident}')
                    page.locator('.slide.on .bbtns .go').click()
                    page.wait_for_timeout(120)
                    check(f'break paused {ident}')
                else:
                    page.evaluate('KIT.show(%d, {full: true})' % i)
                    page.wait_for_timeout(80)
                    check(f'slide {kind} {ident}')

            page.evaluate("""() => {
              const i = KIT.els.findIndex(e => e.id === 'statement');
              KIT.show(i, {full: true});
            }""")
            page.wait_for_timeout(100)
            page.keyboard.press('?')
            page.wait_for_timeout(100)
            check('help panel')
            page.keyboard.press('1')
            page.wait_for_timeout(80)
            check('help clicker result')
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            page.keyboard.press('g')
            page.wait_for_timeout(100)
            check('jump panel')
            type_key(page, '٣', 'Digit3')
            check('jump filtered')
            type_key(page, 'ز')
            type_key(page, 'ز')
            type_key(page, 'ز')
            check('jump none')
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            page.keyboard.press('e')
            page.wait_for_timeout(120)
            check('edit panel notes closed')
            page.locator('.edit-notes-toggle').click()
            page.wait_for_timeout(100)
            check('edit panel notes shown')
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            page.keyboard.press('t')
            page.wait_for_timeout(120)
            check('practice panel')
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
            self.assertEqual(deck.errors, [])
        self.assertEqual(problems, [], '\n'.join(problems[:20]))


class VoteMarkTests(unittest.TestCase):
    def test_winner_mark_no_votes_and_example_never_over_source(self):
        deck = {'title': 'Votes', 'sections': [{'title': 'One', 'slides': [
            {'id': 'win', 'type': 'vote', 'title': 'Pick one',
             'options': ['First choice', 'Second choice', 'Third choice'],
             'example': [5, 3, 2], 'verdict': 'The first choice wins.',
             'source': 'Long source line that sits along the bottom of the slide.'},
            {'id': 'none', 'type': 'vote', 'title': 'No votes',
             'options': ['Yes', 'No'], 'verdict': 'Nobody voted.',
             'source': 'Long source line that sits along the bottom of the slide.'},
        ]}]}
        js = (helpers.KIT / 'engine' / 'src' / '44-vote.js').read_text(encoding='utf-8')
        css = (helpers.KIT / 'engine' / 'css' / '44-vote.css').read_text(encoding='utf-8')
        for mark in ('✓', '✕', '★', '☆'):
            self.assertNotIn(mark, js)
            self.assertNotIn(mark, css)
        self.assertNotIn('::after', css.replace('.t-vote.ex::after', ''))
        for style in STYLES:
            with self.subTest(style=style):
                with helpers.built(deck, style=style) as html, \
                        helpers.opened(html, reduce_motion=True) as d:
                    page = d.page
                    show(d, 'win')
                    page.keyboard.press('Space')
                    page.wait_for_timeout(1000)
                    info = page.evaluate("""() => {
                      const slide = document.querySelector('.slide.on');
                      const win = slide.querySelector('.vo.win .vwin');
                      const src = slide.querySelector('.src');
                      const note = slide.querySelector('.vnote');
                      const vo = slide.querySelector('.vo.win');
                      const h3 = vo.querySelector('h3');
                      const bar = vo.querySelector('.bar b');
                      const box = el => el.getBoundingClientRect();
                      const overlap = (a, b) => {
                        const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
                        const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
                        return x > 1 && y > 1;
                      };
                      return {text: win ? win.innerText : '',
                        display: win ? getComputedStyle(win).display : '',
                        visible: win ? box(win).width > 0 : false,
                        border: win ? getComputedStyle(win).borderTopWidth : '0px',
                        noteSrc: note && src ? overlap(box(note), box(src)) : null,
                        winH3: win ? overlap(box(win), box(h3)) : null,
                        winBar: win ? overlap(box(win), box(bar)) : null,
                        slide: box(slide), winBox: win ? box(win) : null};
                    }""")
                    # Stage writes this label in capitals like its headings
                    self.assertEqual(info['text'].lower(), 'most votes', style)
                    self.assertIn(info['display'], ('inline-flex', 'flex'), style)
                    self.assertTrue(info['visible'], style)
                    if style != 'stage':  # Stage uses a solid label instead of a border
                        self.assertNotEqual(info['border'], '0px', style)
                    self.assertFalse(info['noteSrc'], f'{style}: note over source')
                    self.assertFalse(info['winH3'], f'{style}: mark over heading')
                    self.assertFalse(info['winBar'], f'{style}: mark over percentage')
                    wb, sb = info['winBox'], info['slide']
                    self.assertGreaterEqual(wb['left'], sb['left'] - 1, style)
                    self.assertLessEqual(wb['right'], sb['right'] + 1, style)
                    show(d, 'none')
                    page.keyboard.press('Space')
                    page.wait_for_timeout(800)
                    none = page.evaluate("""() => {
                      const slide = document.querySelector('.slide.on');
                      const bars = [...slide.querySelectorAll('.vo .bar')];
                      const note = slide.querySelector('.vnote');
                      const src = slide.querySelector('.src');
                      const box = el => el.getBoundingClientRect();
                      const a = note.getBoundingClientRect(), b = src.getBoundingClientRect();
                      const over = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1
                        && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
                      return {bars: bars.map(e => getComputedStyle(e).display),
                        note: note.innerText, verdict: slide.querySelector('.verdict').innerText,
                        over, dash: slide.querySelector('.verdict').innerText.includes('–')};
                    }""")
                    self.assertTrue(all(b == 'none' for b in none['bars']),
                                    f'{style}: empty bars shown')
                    self.assertIn('No votes counted', none['note'], style)
                    self.assertIn('Nobody voted.', none['verdict'], style)
                    self.assertFalse(none['over'], style)
                    self.assertFalse(none['dash'], style)
                    self.assertEqual(d.errors, [])


class HelpJumpArtTests(unittest.TestCase):
    def test_help_lists_feature_rows_only_when_present(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            page.keyboard.press('?')
            page.wait_for_timeout(100)
            fit = page.evaluate("""() => {
              const card = document.querySelector('#panel .panel-card');
              return card.scrollHeight - card.clientHeight;
            }""")
            self.assertLessEqual(fit, 1, 'help card must fit without scrolling')
            rows = [row.replace('\n', ' | ') for row in
                    page.locator('#panel .key-row').all_inner_texts()]
            joined = '\n'.join(rows)
            self.assertIn('Count hands', joined)
            self.assertIn('1', joined)
            self.assertIn('Pause or resume the quiz clock', joined)
            self.assertIn('Click', joined)
            self.assertIn('Move the chart slider', joined)
            self.assertIn('←', joined)
            page.keyboard.press('Escape')
            page.wait_for_timeout(80)
        small = {'title': 'Small', 'sections': [{'title': 'One', 'slides': [
            {'id': 'a', 'type': 'statement', 'text': 'A'},
            {'id': 'b', 'type': 'statement', 'text': 'B'}]}]}
        with helpers.built(small) as html, helpers.opened(html, reduce_motion=True) as d:
            d.page.keyboard.press('?')
            d.page.wait_for_timeout(100)
            text = d.page.inner_text('#panel')
            self.assertNotIn('Count hands', text)
            self.assertNotIn('Pause or resume the quiz clock', text)
            self.assertNotIn('Move the chart slider', text)

    def test_jump_roles_count_arabic_digits_and_physical_keys(self):
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            # Arabic question mark and physical key shortcuts work
            page.evaluate("""() => window.dispatchEvent(new KeyboardEvent('keydown',
              {key: '؟', bubbles: true, cancelable: true}))""")
            page.wait_for_timeout(80)
            self.assertTrue(page.evaluate('KIT.panelOpen()'))
            self.assertEqual(page.locator('#panel').get_attribute('data-panel'), 'help')
            page.keyboard.press('Escape')
            page.wait_for_timeout(60)
            page.evaluate("""() => window.dispatchEvent(new KeyboardEvent('keydown',
              {key: 'ح', code: 'KeyG', bubbles: true, cancelable: true}))""")
            page.wait_for_timeout(80)
            self.assertEqual(page.locator('#panel').get_attribute('data-panel'), 'jump')
            self.assertFalse(page.evaluate(
                "document.querySelector('#panel .jump-list').hasAttribute('role')"))
            type_key(page, '٣', 'Digit3')
            count = page.locator('#panel .jump-count').inner_text()
            self.assertRegex(count, r'Slides that match: \d+')
            rows = page.locator('#panel .jump-row:visible')
            self.assertEqual(rows.count(), 1)
            page.keyboard.press('Enter')
            page.wait_for_timeout(100)
            self.assertEqual(page.evaluate("document.querySelector('.slide.on').id"), 'quiz')
            # a Latin letter on another keyboard layout must win over its physical key
            page.evaluate("""() => window.dispatchEvent(new KeyboardEvent('keydown',
              {key: 'd', code: 'KeyE', bubbles: true, cancelable: true}))""")
            page.wait_for_timeout(80)
            self.assertFalse(page.evaluate('KIT.panelOpen()'))

    def test_decorative_art_hidden_and_labeled_art_kept(self):
        art = ('KIT_ART.dot = (w, h) => \'<svg width="\' + w + \'" height="\' + h + \'" '
               'viewBox="0 0 100 100"><circle cx="50" cy="50" r="40"/></svg>\';')
        deck = {'title': 'Art', 'sections': [
            {'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'title': 'Cover'},
                {'id': 'vote', 'type': 'vote', 'title': 'Vote',
                 'options': [{'head': 'One', 'art': 'dot'}, {'head': 'Two', 'art': 'dot'}],
                 'example': [2, 1], 'verdict': 'One.'},
                {'id': 'explore', 'type': 'explore', 'title': 'Slider',
                 'x': {'label': 'X', 'min': 0, 'max': 10, 'start': 0, 'end': 5, 'step': 1},
                 'series': [{'name': 'S', 'expr': 'x*2'}], 'say': 'At {x}: {a}.'},
                {'id': 'statement', 'type': 'statement', 'text': 'Words'},
            ]},
            {'title': 'Two', 'slides': [{'id': 'thanks', 'type': 'thanks'}]},
        ]}
        with helpers.built(deck, style='editorial', files={'custom.js': art}) as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            page.evaluate('KIT.show(0, {full: true})')
            page.wait_for_timeout(100)
            svgs = page.evaluate("""() => [...document.querySelectorAll(
                '.art svg, .va svg, .knb svg')].map(s => ({
                  hidden: s.getAttribute('aria-hidden') === 'true',
                  role: s.getAttribute('role')}))""")
            self.assertTrue(svgs, 'expected decorative svgs')
            self.assertTrue(all(s['hidden'] for s in svgs), svgs)
            show(d, 'vote')
            page.wait_for_timeout(300)
            va = page.evaluate("""() => [...document.querySelectorAll('.va svg')].map(
                s => s.getAttribute('aria-hidden'))""")
            self.assertTrue(va)
            self.assertTrue(all(x == 'true' for x in va), va)
            show(d, 'explore')
            page.wait_for_timeout(200)
            knob = page.evaluate("""() => [...document.querySelectorAll('.knb svg')].map(
                s => s.getAttribute('aria-hidden'))""")
            self.assertTrue(knob)
            self.assertTrue(all(x == 'true' for x in knob), knob)
            cdp = page.context.new_cdp_session(page)
            try:
                cdp.send('Accessibility.enable')
                tree = cdp.send('Accessibility.getFullAXTree')
            finally:
                cdp.detach()
            unnamed = [n for n in tree['nodes'] if not n.get('ignored')
                       and (n.get('role') or {}).get('value') == 'image'
                       and not ((n.get('name') or {}).get('value') or '')]
            self.assertEqual(unnamed, [])



class WordingAndHeadingTests(unittest.TestCase):
    def test_heading_levels_cover_and_thanks_one_others_two(self):
        deck = {'title': 'Heads', 'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'title': 'Cover'},
            {'id': 'statement', 'type': 'statement', 'text': 'A statement'},
            {'id': 'quote', 'type': 'quote', 'text': 'A quote', 'who': 'Someone'},
            {'id': 'thanks', 'type': 'thanks', 'title': 'Thanks'},
        ]}]}
        with helpers.built(deck, style='bureau') as html, \
                helpers.opened(html, reduce_motion=True) as d:
            page = d.page
            levels = {}
            for i in range(4):
                page.evaluate('(i) => KIT.show(i, {full: true})', i)
                page.wait_for_timeout(80)
                levels[i] = page.evaluate("""() => {
                  const h = document.querySelector('.slide.on [data-slide-heading]');
                  if (!h) return null;
                  const h1 = h.tagName === 'H1';
                  return {level: h.getAttribute('aria-level') || (h1 ? '1' : ''),
                    role: h.getAttribute('role')};
                }""")
            for i in (0, 3):
                self.assertIsNotNone(levels[i], i)
                self.assertEqual(levels[i]['level'], '1', i)
            for i in (1, 2):
                self.assertIsNotNone(levels[i], i)
                self.assertEqual(levels[i]['level'], '2', i)
                self.assertEqual(levels[i]['role'], 'heading', i)

    def test_arabic_percent_sign_and_hands_label(self):
        for extra, pattern in (({'locale': 'ar-EG'}, r'^[٠-٩]+٪$'),
                               ({'digits': 'latin'}, r'^[0-9]+%$')):
            deck = {'title': 'تصويت', 'lang': 'ar', 'dir': 'rtl', **extra,
                    'sections': [{'title': 'قسم', 'slides': [
                        {'id': 'v', 'type': 'vote', 'title': 'أي خيار؟',
                         'options': ['الأول', 'الثاني'], 'example': [2, 1],
                         'verdict': 'فاز الأول.'}]}]}
            with self.subTest(extra=extra), helpers.built(deck, style='bureau') as html, \
                    helpers.opened(html, reduce_motion=True) as d:
                page = d.page
                page.evaluate('KIT.show(1)')
                page.keyboard.press('Space')
                page.wait_for_timeout(150)
                labels = page.locator('.slide.on .vo .bar b.pct').all_inner_texts()
                self.assertEqual(len(labels), 2)
                for label in labels:
                    self.assertRegex(label, pattern)
                count_text = page.locator('.slide.on .tal span').first.inner_text()
                self.assertTrue(count_text.startswith('الأيدي:'), count_text)
                self.assertTrue(any(ch in count_text for ch in '٠١٢٣٤٥٦٧٨٩0123456789'))

    def test_touch_tap_blurs_slide_button(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={'width': 1920, 'height': 1080},
                                          has_touch=True, reduced_motion='reduce')
            page = context.new_page()
            try:
                page.goto(Path(html).resolve().as_uri())
                page.wait_for_function('document.documentElement.dataset.ready')
                page.evaluate("""() => {
                  const i = KIT.els.findIndex(e => e.id === 'vote');
                  KIT.show(i);
                }""")
                page.wait_for_timeout(200)
                box = page.locator('.slide.on .tal button[data-i="0"][data-d="1"]').bounding_box()
                page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
                page.wait_for_timeout(120)
                self.assertEqual(page.locator('.slide.on .tal .cnt').first.inner_text(), '1')
                self.assertNotEqual(
                    page.evaluate('document.activeElement.tagName'), 'BUTTON')
            finally:
                context.close()
                browser.close()


class ForcedColorsTests(unittest.TestCase):
    def test_controls_do_not_disappear_in_forced_colours(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        with helpers.built(FOCUS_DECK, style='bureau') as html, \
                sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={'width': 1920, 'height': 1080},
                                          forced_colors='active')
            page = context.new_page()
            try:
                page.goto(Path(html).resolve().as_uri())
                page.wait_for_function('document.documentElement.dataset.ready')
                page.evaluate("""() => {
                  const i = KIT.els.findIndex(e => e.id === 'quiz');
                  KIT.show(i);
                }""")
                page.evaluate('KIT.finish()')
                page.wait_for_function(
                    "!!document.querySelector('.slide.on .cd.run')", timeout=5000)
                page.locator('.slide.on .cd').click()
                page.wait_for_timeout(100)
                clock = page.evaluate("""() => {
                  const cd = document.querySelector('.slide.on .cd');
                  const unit = cd.querySelector('.u');
                  const paused = cd.querySelector('.ps');
                  const cs = getComputedStyle(cd);
                  return {unit: getComputedStyle(unit).display,
                    paused: paused.hidden ? 'none' : getComputedStyle(paused).display,
                    color: getComputedStyle(paused).color, bg: cs.backgroundColor,
                    label: cd.getAttribute('aria-label')};
                }""")
                self.assertNotEqual(clock['unit'], 'none')
                self.assertNotEqual(clock['paused'], 'none')
                self.assertIn('Resume timer', clock['label'])
                page.evaluate("""() => {
                  const i = KIT.els.findIndex(e => e.id === 'vote');
                  KIT.show(i, {full: true});
                }""")
                page.wait_for_timeout(300)
                vote = page.evaluate("""() => {
                  const win = document.querySelector('.slide.on .vo.win .vwin');
                  const note = document.querySelector('.slide.on .vnote');
                  const cnt = document.querySelector('.slide.on .tal .cnt');
                  const wcs = win ? getComputedStyle(win) : null;
                  return {win: win ? wcs.display : 'none',
                    winBorder: win ? wcs.borderTopWidth : '0px',
                    winColor: win ? wcs.color : '',
                    note: note ? getComputedStyle(note).display : 'none',
                    cntBorder: cnt ? getComputedStyle(cnt).borderBottomWidth : '0px'};
                }""")
                self.assertIn(vote['win'], ('inline-flex', 'flex'))
                self.assertNotEqual(vote['winBorder'], '0px')
                self.assertNotEqual(vote['note'], 'none')
                self.assertNotEqual(vote['cntBorder'], '0px')
                page.keyboard.press('?')
                page.wait_for_timeout(100)
                page.keyboard.press('1')
                page.wait_for_timeout(80)
                active_help = page.evaluate("""() => {
                  const row = document.querySelector('#panel .key-row.on');
                  if (!row) return null;
                  const cs = getComputedStyle(row);
                  return {outline: cs.outlineStyle, width: cs.outlineWidth};
                }""")
                self.assertIsNotNone(active_help)
                self.assertEqual(active_help['outline'], 'solid')
                page.keyboard.press('Escape')
                page.wait_for_timeout(60)
                page.keyboard.press('g')
                page.wait_for_timeout(100)
                jump = page.evaluate("""() => {
                  const row = document.querySelector('#panel .jump-row.on');
                  if (!row) return null;
                  const cs = getComputedStyle(row);
                  return {outline: cs.outlineStyle, width: cs.outlineWidth};
                }""")
                self.assertIsNotNone(jump)
                self.assertEqual(jump['outline'], 'solid')
                page.keyboard.press('Escape')
                page.wait_for_timeout(60)
                page.keyboard.press('e')
                page.wait_for_timeout(100)
                edit = page.evaluate("""() => {
                  const dot = document.querySelector('.edit-dot');
                  const btn = document.querySelector('.edit-notes-toggle');
                  return {dot: dot ? getComputedStyle(dot).backgroundColor : '',
                    btn: btn ? getComputedStyle(btn).borderTopWidth : '0px',
                    chip: !!document.querySelector('.edit-fact-tag')};
                }""")
                self.assertNotEqual(edit['dot'], 'rgba(0, 0, 0, 0)')
                self.assertNotEqual(edit['btn'], '0px')
            finally:
                context.close()
                browser.close()


if __name__ == '__main__':
    unittest.main()
