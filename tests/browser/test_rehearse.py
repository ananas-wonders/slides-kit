"""Browser checks for rehearsal (lane rehearse): what the audience sees, truth, speed."""
import asyncio
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
SCRIPTS = helpers.SCRIPTS


def deck_of(slides, **extra):
    data = {
        'title': 'Rehearsal test',
        'style': 'bureau',
        'sections': [{'title': 'One', 'slides': slides}],
    }
    data.update(extra)
    return data


def cover(**extra):
    slide = {'id': 'cover', 'type': 'cover', 'notes': 'Cover note for the presenter.'}
    slide.update(extra)
    return slide


def run_deck(deck, style=None, facts=None, files=None, args=(), env=None, html_out=None):
    with helpers.built(deck, facts=facts, files=files, style=style) as html:
        report = html.with_name('rehearse.json')
        merged = dict(os.environ)
        if env:
            merged.update(env)
        cmd = [sys.executable, str(SCRIPTS / 'rehearse.py'), str(html),
               '--json', str(report), *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=merged)
        findings = (json.loads(report.read_text(encoding='utf-8'))
                    if report.exists() else [])
        if html_out:
            html_out[0] = html
            html_out[1] = report
        return proc, findings


def musts(findings, slide=None):
    return [f for f in findings
            if f['level'] == 'must' and (slide is None or f['slide'] == slide)]


def has(findings, slide, *fragments):
    for f in findings:
        if f['slide'] != slide:
            continue
        text = f['problem']
        if all(fragment in text for fragment in fragments):
            return True
    return False


class SeenTextTests(unittest.TestCase):
    def test_bad_text_patterns_and_empty_label_are_musts(self):
        html = ("<div class='b cus'><p id='bad'>undefined NaN null [object Object] "
                "Infinity {{ wait }} **broken**</p><div class='vo'><h3></h3></div></div>")
        deck = deck_of([
            cover(),
            {'id': 'bad', 'type': 'custom', 'title': 'Broken text', 'html': html},
        ])
        facts = {'wait': {'value': 27, 'show': '27', 'source': 'Test fact',
                          'status': 'checked'}}
        files = {'custom.css': ".t-custom .cus{inset:60px;font-size:38px;color:#17181A}"}
        proc, findings = run_deck(deck, style='bureau', facts=facts, files=files)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        for token in ('undefined', 'NaN', 'null', '[object Object]', 'Infinity',
                      '{{ wait }}', '**'):
            self.assertTrue(
                any(f['level'] == 'must' and 'bad' == f['slide'] and token in f['problem']
                    for f in findings),
                f'no must for visible {token!r}:\n' + proc.stdout)
        self.assertTrue(has(findings, 'bad', 'has no label'), proc.stdout)
        spot = next(f for f in findings if f['slide'] == 'bad'
                    and 'shows "undefined"' in f['problem'])
        self.assertIn('place', spot)
        self.assertTrue(all(k in spot['place'] for k in ('x', 'y', 'w', 'h')))
        self.assertIn('fix the value', spot['problem'])

    def test_plain_version_reported_from_kit_problems(self):
        deck = deck_of([
            cover(),
            {'id': 'bad', 'type': 'explore', 'title': 'Broken explore',
             'caption': 'Waiting', 'x': {'label': 'People', 'min': 0, 'max': 10},
             'series': [{'name': 'Wait', 'expr': '2*x + ('}],
             'say': 'At {x} the wait is {a}.'},
            {'id': 'end', 'type': 'statement', 'text': 'Still here'},
        ])
        proc, findings = run_deck(deck, style='bureau')
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertTrue(has(findings, 'bad', 'shows its plain version'), proc.stdout)
        self.assertTrue(has(findings, 'bad', 'fix'), proc.stdout)


class ColourTests(unittest.TestCase):
    def test_transparent_and_modern_colours_are_measured(self):
        deck = deck_of([
            cover(),
            {'id': 'pale', 'type': 'statement', 'text': 'Fine',
             'sub': 'This line is far too pale'},
            {'id': 'modern', 'type': 'statement', 'text': 'Fine',
             'sub': 'This line is far too light'},
            {'id': 'mix', 'type': 'statement', 'text': 'Fine',
             'sub': 'This line is far too mixed'},
        ])
        files = {'custom.css': (
            '#pale .sub{color:rgba(20,20,20,.15)!important}'
            '#modern .sub{color:color(srgb 0.93 0.93 0.93)!important}'
            '#mix .sub{color:color-mix(in srgb,#000 8%,transparent)!important}'
        )}
        proc, findings = run_deck(deck, style='workshop', files=files)
        for slide in ('pale', 'modern', 'mix'):
            self.assertTrue(has(findings, slide, 'is hard to read'),
                            f'{slide}:\n' + proc.stdout)
        self.assertTrue(musts(findings, 'pale'), proc.stdout)

    def test_text_on_picture_is_judged_against_the_picture(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (800, 500), '#f2f2f2').save(buf, format='PNG')
        html = ("<div class='picov'><img src='images/light.png' alt=''>"
                "<span class='ot'>Words on the picture</span></div>")
        deck = deck_of([
            cover(),
            {'id': 'pic', 'type': 'custom', 'title': 'Picture text', 'html': html},
        ])
        files = {
            'images/light.png': buf.getvalue(),
            'custom.css': (
                ".t-custom .cus{inset:0}"
                ".picov{position:absolute;inset:96px;overflow:hidden}"
                ".picov img{width:100%;height:100%;object-fit:cover;display:block}"
                ".ot{position:absolute;left:40px;top:40px;font-size:72px;"
                "font-weight:700;color:#ffffff}"
            ),
        }
        proc, findings = run_deck(deck, style='bureau', files=files)
        self.assertTrue(has(findings, 'pic', 'Words on the picture', 'is hard to read'),
                        proc.stdout)
        self.assertFalse(has(findings, 'pic', 'A picture did not load'), proc.stdout)

    def test_both_sides_of_filling_bar_are_measured(self):
        deck = deck_of([
            cover(),
            {'id': 'v', 'type': 'vote', 'title': 'Which one?',
             'options': ['First option', 'Second option'], 'example': [95, 5],
             'verdict': 'Most hands chose the first.'},
        ])
        files = {'custom.css': (
            ".t-vote .bar i{width:100%!important;"
            "background:linear-gradient(90deg,#000 0 50%,#f2f2f2 50% 100%)!important}"
            ".t-vote .bar b{left:50%!important;right:auto!important;top:50%!important;"
            "transform:translate(-50%,-50%);background:transparent!important;"
            "color:#bcbcbc!important}"
        )}
        proc, findings = run_deck(deck, style='bureau', files=files)
        hits = [f for f in findings if f['slide'] == 'v' and 'is hard to read' in f['problem']
                and ('95%' in f['problem'] or '5%' in f['problem'])]
        self.assertTrue(hits, proc.stdout)

    def test_quiz_vote_and_focus_ring_colours(self):
        deck = deck_of([
            cover(),
            {'id': 'quiz', 'type': 'quiz', 'question': 'Which is right?',
             'options': ['Wrong one', 'Right one'], 'answer': 1, 'seconds': 0,
             'why': 'Because this reason is the answer.'},
            {'id': 'btn', 'type': 'custom', 'title': 'Button',
             'html': "<div class='b cus'><button type='button' class='go'>"
                     'Press this button</button></div>'},
        ])
        files = {'custom.css': (
            ".t-quiz.rev .ans{color:#f0f0f0!important;background:#f4f4f4!important}"
            "#stage :focus-visible{outline:6px solid #f7f7f7!important;outline-offset:4px!important}"
            ".t-custom .cus{inset:200px;font-size:48px}"
        )}
        proc, findings = run_deck(deck, style='bureau', files=files)
        self.assertTrue(has(findings, 'quiz', 'Because this reason', 'is hard to read'),
                        proc.stdout)
        self.assertTrue(has(findings, 'btn', 'focus ring', 'contrast'), proc.stdout)

    def test_text_behind_something_and_drawing_box_only_where_drawn(self):
        html_draw = (
            "<svg style='position:absolute;left:0;top:0;width:100%;height:100%' "
            "viewBox='0 0 1920 1080'><rect width='1920' height='1080' fill='none'/>"
            "<circle cx='1500' cy='500' r='120' fill='#222222'/></svg>"
            "<p style='position:absolute;left:120px;top:300px;font-size:60px;"
            "color:#17181A'>Clear words</p>"
        )
        html_hidden = (
            "<div style='position:absolute;left:100px;top:200px;width:900px;height:200px'>"
            "<p style='position:absolute;left:0;top:0;font-size:60px;color:#17181A'>"
            "Secret under box</p>"
            "<div style='position:absolute;inset:0;background:#FAFAF8'></div></div>"
        )
        deck = deck_of([
            cover(),
            {'id': 'draw', 'type': 'custom', 'title': 'Drawing', 'html': html_draw},
            {'id': 'hidden', 'type': 'custom', 'title': 'Covered', 'html': html_hidden},
        ])
        files = {'custom.css': ".t-custom .cus{inset:0;overflow:hidden}"}
        proc, findings = run_deck(deck, style='bureau', files=files)
        self.assertFalse(has(findings, 'draw', 'runs over the drawing'), proc.stdout)
        self.assertTrue(
            any(f['slide'] == 'hidden' and 'Secret under box' in f['problem']
                and ('hidden behind' in f['problem'] or 'not visible' in f['problem'])
                for f in findings), proc.stdout)


class TruthTests(unittest.TestCase):
    def test_chart_labels_and_drawn_sizes_must_match_data(self):
        script = """
KIT.style.bar = (x, y, w, h, c, dir, dl) => {
  window.__barN = (window.__barN || 0) + 1;
  const hh = (dir === 'y' && window.__barN % 2 === 0) ? 240 : h;
  return `<rect class="g${dir}" style="--d:${dl}s" x="${x}" y="${y}" ` +
    `width="${w}" height="${hh}" fill="${c}"/>`;
};
""".strip()
        deck = deck_of([
            cover(),
            {'id': 'labels', 'type': 'chart', 'title': 'Labels', 'caption': 'Values',
             'data': [{'label': 'Alpha', 'value': 50, 'show': '25'},
                      {'label': 'Beta', 'value': 25}]},
            {'id': 'sizes', 'type': 'chart', 'title': 'Sizes', 'caption': 'Values',
             'data': [{'label': 'One', 'value': 50}, {'label': 'Two', 'value': 25}]},
        ])
        proc, findings = run_deck(deck, style='bureau', files={'custom.js': script})
        self.assertTrue(
            any(f['slide'] == 'labels' and 'Alpha' in f['problem']
                and 'shows' in f['problem'] and '50' in f['problem']
                for f in findings), proc.stdout)
        self.assertTrue(
            any(f['slide'] == 'sizes' and ('bar sizes' in f['problem']
                                           or 'is drawn' in f['problem'])
                for f in findings), proc.stdout)


class NoFalseAlarmTests(unittest.TestCase):
    def _clean_filter(self, findings, fragments):
        return [f for f in findings
                if any(fragment in f['problem'] for fragment in fragments)]

    def test_decks_ending_on_vote_quiz_or_slider(self):
        endings = [
            deck_of([cover(), {'id': 'v', 'type': 'vote', 'title': 'Pick',
                               'options': ['A', 'B'], 'example': [3, 1],
                               'verdict': 'Most picked A.'}]),
            deck_of([cover(), {'id': 'q', 'type': 'quiz', 'question': 'Why?',
                               'options': ['One', 'Two'], 'answer': 1, 'seconds': 5,
                               'why': 'Because.'}]),
            deck_of([cover(), {'id': 'x', 'type': 'explore', 'title': 'Slider',
                               'caption': 'Value',
                               'x': {'label': 'People', 'min': 0, 'max': 10,
                                     'start': 0, 'end': 10, 'step': 1},
                               'series': [{'name': 'Twice', 'expr': '2*x'}],
                               'say': 'At {x}: {a}.'}]),
        ]
        fragments = ('Next does nothing here', 'did not visit every slide',
                     'Pressing next on the last slide',
                     'Keys in the presenter window do not move')
        for k, deck in enumerate(endings):
            proc, findings = run_deck(deck, style='bureau')
            hits = self._clean_filter(findings, fragments)
            self.assertEqual(hits, [], f'ending {k}:\n{proc.stdout}')

    def test_custom_gate_and_four_lines(self):
        script = """
KIT_PARTS.step = (s, el) => {
  let open = false;
  const out = el.querySelector('#stepout');
  const paint = () => { out.textContent = open ? 'Result shown' : 'Press next'; };
  return {
    gate: true,
    reset() { open = false; paint(); },
    next() { if (open) return false; open = true; paint(); return true; }
  };
};
""".strip()
        deck = deck_of([
            cover(),
            {'id': 'gate', 'type': 'custom', 'title': 'Waits for a press',
             'html': "<div class='b cus'><p id='stepout'>Press next</p></div>",
             'part': 'step'},
            {'id': 'lines', 'type': 'chart', 'title': 'Four lines',
             'caption': 'Four series',
             'series': [
                 {'name': 'Alpha', 'points': [[1, 1], [2, 2], [3, 3]]},
                 {'name': 'Beta', 'points': [[1, 2], [2, 2.5], [3, 2]]},
                 {'name': 'Gamma', 'points': [[1, 3], [2, 2.8], [3, 2.4]]},
                 {'name': 'Delta', 'points': [[1, 1.5], [2, 1.8], [3, 2.6]]},
             ]},
        ])
        proc, findings = run_deck(deck, style='bureau',
                                  files={'custom.js': script})
        bad = self._clean_filter(findings, (
            'Next does nothing here', 'did not visit every slide',
            'Fast presses skip', 'same colour'))
        self.assertEqual(bad, [], proc.stdout)

    def test_rtl_keys_pagedown_and_arabic_descenders(self):
        deck = deck_of([
            cover(),
            {'id': 'ar', 'type': 'statement',
             'text': 'حروف تنزل تحت السطر: ج ح خ ع غ م ن ي',
             'sub': 'نص عربي قصير'},
            {'id': 'end', 'type': 'statement', 'text': 'نهاية'},
        ], dir='rtl', lang='ar', locale='ar-EG')
        proc, findings = run_deck(deck, style='bureau')
        bad = self._clean_filter(findings, (
            'Going back does not return', 'does not move to the next slide',
            'does not go back a slide', 'PageDown', 'PageUp'))
        self.assertEqual(bad, [], proc.stdout)
        desc = [f for f in findings if f['slide'] == 'ar'
                and ('runs off the slide' in f['problem']
                     or 'sticks out of its box' in f['problem'])]
        self.assertEqual(desc, [], proc.stdout)

    def test_one_slide_and_no_backup(self):
        proc, findings = run_deck(deck_of([cover()]), style='bureau')
        bad = self._clean_filter(findings, (
            'Next does nothing', 'did not visit', 'Pressing next on the last',
            'X does not open the backup', 'could not finish', 'KeyError'))
        self.assertEqual(bad, [], proc.stdout)


class OptionsTests(unittest.TestCase):
    def test_only_pictures_place_and_times(self):
        deck = deck_of([
            cover(),
            {'id': 'tiny', 'type': 'statement', 'text': 'This line is far too small',
             'sub': 'Fine'},
            {'id': 'pale', 'type': 'statement', 'text': 'Fine',
             'sub': 'This line is far too pale'},
            {'id': 'other', 'type': 'custom', 'title': 'Other',
             'html': "<p>undefined in another slide</p>"},
        ])
        files = {'custom.css': (
            '#tiny .sub{font-size:14px!important}'
            '#pale .sub{color:rgba(20,20,20,.15)!important}'
            '.t-custom .cus{inset:60px;font-size:40px}'
        )}
        with helpers.built(deck, files=files, style='bureau') as html:
            report = html.with_name('rehearse.json')
            shots = html.with_name('pictures')
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / 'rehearse.py'), str(html),
                 '--json', str(report), '--only', 'pale', '--pictures', str(shots),
                 '--times'],
                capture_output=True, text=True, timeout=300)
            findings = json.loads(report.read_text(encoding='utf-8'))
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            slides = {f['slide'] for f in findings}
            self.assertNotIn('tiny', slides, proc.stdout)
            self.assertNotIn('other', slides, proc.stdout)
            self.assertIn('pale', slides, proc.stdout)
            self.assertIn('time  measure:', proc.stdout)
            self.assertIn('time  total:', proc.stdout)
            for f in findings:
                if f['level'] != 'must':
                    continue
                self.assertIn('picture', f, f)
                path = Path(f['picture'])
                self.assertTrue(path.exists(), f)
                self.assertGreater(path.stat().st_size, 40)
                self.assertLess(path.stat().st_size, 400000)
                if f['slide'] == 'pale':
                    self.assertIn('place', f)
                    self.assertTrue(shots.exists())
            pale = [f for f in findings if f['slide'] == 'pale'
                    and 'is hard to read' in f['problem']]
            self.assertTrue(pale, proc.stdout)

    def test_only_unknown_slide_is_a_clear_error(self):
        with helpers.built(deck_of([cover()]), style='bureau') as html:
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / 'rehearse.py'), str(html),
                 '--only', 'nope'],
                capture_output=True, text=True, timeout=300)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)
            self.assertIn('No slide has the id', proc.stderr)
            self.assertIn('cover', proc.stderr)

    def test_fast_clock_gives_same_findings_as_real_clock(self):
        deck = deck_of([
            cover(),
            {'id': 'tiny', 'type': 'statement', 'text': 'Fine',
             'sub': 'This line is far too small'},
            {'id': 'v', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'],
             'example': [3, 1], 'verdict': 'Most picked A.'},
            {'id': 'q', 'type': 'quiz', 'question': 'Why?', 'options': ['One', 'Two'],
             'answer': 1, 'seconds': 0, 'why': 'Because.'},
        ])
        files = {'custom.css': '#tiny .sub{font-size:14px!important}'}
        fast_proc, fast = run_deck(deck, style='bureau', files=files)
        real_proc, real = run_deck(deck, style='bureau', files=files,
                                   env={'REHEARSE_REAL_CLOCK': '1'})
        self.assertEqual(fast_proc.returncode, real_proc.returncode,
                         fast_proc.stdout + real_proc.stdout)
        self.assertEqual(
            [(f['level'], f['slide'], f['problem']) for f in fast],
            [(f['level'], f['slide'], f['problem']) for f in real],
            'fast clock findings differ from real clock')

    def test_browser_helpers_slides_and_finished(self):
        sys.path.insert(0, str(SCRIPTS))
        from kit import browser
        deck = deck_of([
            cover(),
            {'id': 'two', 'type': 'statement', 'text': 'Second'},
        ], backup=[{'id': 'bk', 'type': 'statement', 'text': 'Backup'}])

        async def go(html):
            async with browser.open_browser() as br:
                async with browser.open_deck(html, browser=br) as opened:
                    page = opened.page
                    rows = await browser.slides(page)
                    self.assertEqual([r['id'] for r in rows], ['cover', 'two', 'bk'])
                    self.assertEqual([r['main'] for r in rows], [True, True, False])
                    await browser.finished(page, 1)
                    state = await page.evaluate('KIT.state()')
                    self.assertEqual(state['id'], 'two')
                    self.assertFalse(state['playing'])
                    running = await page.evaluate(
                        "document.getAnimations().filter(a => a.playState === 'running').length")
                    self.assertEqual(running, 0)

        with helpers.built(deck, style='bureau') as html:
            asyncio.run(go(html))


class FeatureTests(unittest.TestCase):
    def test_input_keys_and_typing_are_rehearsed_clean(self):
        html = ("<div class='b cus'><input id='q' data-live>"
                "<textarea id='t'></textarea></div>")
        deck = deck_of([
            cover(),
            {'id': 'form', 'type': 'custom', 'title': 'Form', 'html': html,
             'notes': 'SECRET NOTE FORM'},
            {'id': 'second', 'type': 'statement', 'text': 'Second',
             'notes': 'SECRET NOTE SECOND'},
        ], backup=[{'id': 'bk', 'type': 'statement', 'text': 'Backup'}])
        proc, findings = run_deck(deck, style='bureau')
        bad = [f for f in findings
               if any(k in f['problem'] for k in (
                   'does not show a black screen', 'X does not', 'G does not',
                   '? does not', 'Escape does not', 'Typing ',
                   'bring the slide back'))]
        self.assertEqual(bad, [], proc.stdout)

    def test_presenter_survives_reload_and_keeps_notes_private(self):
        deck = deck_of([
            cover(notes='SECRET NOTE ONE'),
            {'id': 'two', 'type': 'statement', 'text': 'Second',
             'notes': 'SECRET NOTE TWO'},
        ])
        proc, findings = run_deck(deck, style='bureau')
        bad = [f for f in findings
               if any(k in f['problem'] for k in (
                   'presenter window', 'Speaker notes appear', 'notes appear'))]
        self.assertEqual(bad, [], proc.stdout)

    def test_short_version_is_rehearsed_clean(self):
        deck = deck_of([
            cover(),
            {'id': 'keep', 'type': 'statement', 'text': 'Kept'},
            {'id': 'opt', 'type': 'statement', 'text': 'Optional', 'optional': True},
            {'id': 'end', 'type': 'statement', 'text': 'End'},
        ], short_minutes=2)
        proc, findings = run_deck(deck, style='bureau')
        bad = [f for f in findings
               if 'short version' in f['problem'].lower() or '?short' in f['problem']]
        self.assertEqual(bad, [], proc.stdout)

    def test_reduced_motion_has_no_running_animations(self):
        deck = deck_of([
            cover(),
            {'id': 'q', 'type': 'quiz', 'question': 'Why?', 'options': ['A', 'B'],
             'answer': 0, 'seconds': 5, 'why': 'Because.'},
            {'id': 'v', 'type': 'vote', 'title': 'Pick', 'options': ['A', 'B'],
             'example': [2, 1], 'verdict': 'A wins.'},
        ])
        proc, findings = run_deck(deck, style='bureau')
        bad = [f for f in findings if 'reduced motion' in f['problem']]
        self.assertEqual(bad, [], proc.stdout)


if __name__ == '__main__':
    unittest.main()
