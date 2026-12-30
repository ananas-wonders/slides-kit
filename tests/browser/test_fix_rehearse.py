"""Browser checks for the wave 3 rehearse lane."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

KIT = helpers.KIT
PARALLEL = True


def play_deck(deck, style='bureau', files=None, timeout=300):
    with helpers.built(deck, files=files, style=style) as html:
        report = html.with_name('rehearse.json')
        proc = subprocess.run([sys.executable, str(helpers.SCRIPTS / 'rehearse.py'),
                               str(html), '--json', str(report)],
                              capture_output=True, text=True, timeout=timeout)
        findings = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
        if not report.exists():
            findings = [{'level': 'must', 'slide': '-', 'problem': proc.stderr[-400:]}]
        return proc.returncode, findings


def deck_of(slides, **extra):
    data = {
        'title': 'Rehearse fix test',
        'style': 'bureau',
        'sections': [{'title': 'One', 'slides': [
            {'id': 'cover', 'type': 'cover', 'notes': 'A note for the presenter.'}
        ] + slides}],
    }
    data.update(extra)
    return data


class RehearseFixTests(unittest.TestCase):
    def test_mixed_bidi_text_has_no_false_hidden_finding(self):
        html = ("<div class='b cus'><p>استخدم PowerPoint ٢٠٢٦ مع Python 3.12 "
                "في التقرير الأسبوعي.</p><p>هاتف الدعم: +٩٦٦ ١٢٣٤ ٥٦٧٨</p></div>")
        deck = deck_of([
            {'id': 'mixed', 'type': 'custom', 'title': 'نص مختلط', 'html': html,
             'notes': 'ملاحظة قصيرة للمتحدث.'},
        ], lang='ar', dir='rtl', locale='ar-EG')
        files = {'custom.css': '.t-custom .cus{inset:120px;font-size:48px;line-height:1.3}'}
        _code, findings = play_deck(deck, files=files)
        bad = [f for f in findings if f['slide'] == 'mixed'
               and ('hidden behind something' in f['problem']
                    or 'is not visible' in f['problem'])]
        self.assertEqual(bad, [], str(bad))

    def test_small_viewport_overlap_is_found(self):
        deck = deck_of([
            {'id': 'tv', 'type': 'number', 'title': 'Numbers at every window',
             'number': '42', 'unit': 'widgets', 'text': 'A short note.',
             'notes': 'A number slide.'},
        ])
        files = {'custom.css': (
            '@media (max-width:1200px){'
            '#tv .one .big{position:relative}'
            '#tv .one .big span{position:absolute;left:140px;top:260px}'
            '}'
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'tv' and 'sit on top of each other' in f['problem']
                            for f in findings), str(findings[:10]))

    def test_presenter_next_press_text_must_match_the_press(self):
        script = """
KIT_PARTS.mislead = (s, el) => ({
  gate: true,
  reset() {},
  says() { return 'The next thing'; },
  next() { return true; }
});
""".strip()
        deck = deck_of([
            {'id': 'trap', 'type': 'custom', 'title': 'Trap', 'part': 'mislead',
             'html': "<div class='b cus'><p>Trap</p></div>",
             'notes': 'A gate part with a misleading label.'},
            {'id': 'after', 'type': 'statement', 'text': 'The next thing',
             'notes': 'The slide after the trap.'},
        ])
        files = {'custom.js': script,
                 'custom.css': '.t-custom .cus{inset:120px;font-size:48px}'}
        code, findings = play_deck(deck, files=files)
        self.assertEqual(code, 1)
        self.assertTrue(any(f['slide'] == 'trap' and 'presenter says' in f['problem']
                            for f in findings), str(findings[:20]))

    def test_arabic_faults_are_found(self):
        html = ("<div class='b cus'>"
                "<p class='ls' style='letter-spacing:.18em!important'>"
                "نص عربي بتباعد أحرف</p>"
                "<p class='nonembed'>نص بخط غير مدمج</p>"
                "<p class='vnote'>Question</p>"
                "<span class='cn'>1</span><span class='cn'>١</span>"
                "<span aria-label='Progress'></span>"
                "</div>")
        deck = deck_of([
            {'id': 'arbad', 'type': 'custom', 'title': 'عيوب عربية', 'html': html,
             'notes': 'شريحة لاختبار العيوب.'},
        ], lang='ar', dir='rtl', locale='ar-EG')
        files = {'custom.css': (
            '.t-custom .cus{inset:100px;font-size:44px}'
            '#arbad .ls{letter-spacing:.18em!important}'
            '#arbad .nonembed{font-family:Georgia,serif!important}'
        )}
        _code, findings = play_deck(deck, files=files)
        probs = [f['problem'] for f in findings]
        self.assertTrue(any('letter-spacing' in p for p in probs), probs)
        self.assertTrue(any('not embedded' in p for p in probs), probs)
        self.assertTrue(any('English kit text "Question"' in p for p in probs), probs)
        self.assertTrue(any('both Arabic-Indic and Latin digits' in p for p in probs),
                        probs)

    def test_picture_shape_faults_are_found(self):
        image = (KIT / 'tests' / 'decks' / 'types' / 'images' / 'tall.png').read_bytes()
        deck = deck_of([
            {'id': 'strip', 'type': 'custom', 'title': 'Wide contain frame',
             'html': "<div class='b cus'><img src='images/tall.png' alt='Tall' "
                     "style='position:absolute;left:100px;top:200px;width:1400px;"
                     "height:300px;object-fit:contain;display:block'></div>",
             'notes': 'A tall picture in a wide contain box.'},
            {'id': 'squash', 'type': 'custom', 'title': 'Squashed picture',
             'html': "<div class='b cus'><img src='images/tall.png' alt='Tall' "
                     "style='width:400px;height:400px;display:block'></div>",
             'notes': 'A stretched custom picture.'},
        ])
        files = {'images/tall.png': image,
                 'custom.css': '.t-custom .cus{inset:200px}'}
        code, findings = play_deck(deck, files=files)
        self.assertEqual(code, 1)
        self.assertTrue(any(f['slide'] == 'strip' and 'small strip in a large empty box'
                            in f['problem'] for f in findings), str(findings[:20]))
        self.assertTrue(any(f['slide'] == 'squash' and 'squashed out of its shape'
                            in f['problem'] for f in findings), str(findings[:20]))

    def test_correct_number_words_months_and_axis_labels_are_clean(self):
        deck = deck_of([
            {'id': 'bars', 'type': 'chart', 'title': 'Words', 'caption': 'Values',
             'data': [{'label': 'Alpha', 'value': 7000000000, 'show': '7 billion'},
                      {'label': 'Beta', 'value': 2000000000, 'show': '2 billion'}],
             'notes': 'A bar chart with word scales.'},
            {'id': 'line', 'type': 'chart', 'title': 'Months', 'caption': 'Values',
             'series': [{'name': 'Line', 'points': [[1, 10], [2, 20]]}],
             'xlabels': [[1, 'XL 42'], [2, 'XL 84']],
             'notes': 'A line chart with word and letter labels.'},
        ])
        _code, findings = play_deck(deck)
        bad = [f for f in findings if any(t in f['problem'] for t in (
            'but its value is', 'binomial', 'outside the chart data range',
            'X axis label', 'does not match its x value'))]
        self.assertEqual(bad, [], str(bad))


class LookFaultRehearsalTests(unittest.TestCase):
    def test_touching_lines_of_one_text_are_found(self):
        html = ("<div class='ar' dir='rtl'>"
                "الخط العربي يمتد تحت السطر وفوقه بثلاث نقاط وتشكيل واضح في نص طويل"
                "</div>")
        deck = deck_of([
            {'id': 'lines', 'type': 'custom', 'title': 'Lines', 'html': html,
             'notes': 'A tight Arabic paragraph.'},
        ], lang='ar', dir='rtl', locale='ar-EG')
        files = {'custom.css': (
            ".t-custom .cus{inset:100px 1100px 200px 100px;font-size:64px}"
            ".cus .ar{font-size:64px;line-height:.7;color:#111}"
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'lines' and 'Lines of' in f['problem']
                            and 'touch each other' in f['problem'] for f in findings),
                        str(findings[:12]))

    def test_text_ink_on_its_panel_edge_is_found(self):
        html = "<div class='panel'><p class='word' dir='rtl'>ي</p></div>"
        deck = deck_of([
            {'id': 'edge', 'type': 'custom', 'title': 'Edge', 'html': html,
             'notes': 'Arabic dots on the panel edge.'},
        ])
        files = {'custom.css': (
            ".t-custom .cus{inset:0}"
            ".panel{position:absolute;left:300px;top:300px;width:500px;height:150px;"
            "background:#eee;border-bottom:6px solid #111}"
            ".panel .word{position:absolute;left:120px;bottom:-12px;margin:0;"
            "font-size:90px;line-height:1;color:#111}"
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'edge' and 'edge of its panel' in f['problem']
                            for f in findings), str(findings[:12]))

    def test_separate_texts_and_timeline_too_close_are_found(self):
        html = ("<p class='t1'>First separate text</p>"
                "<p class='t2'>Second separate text</p>"
                "<p class='near'>Near the timeline</p>")
        deck = deck_of([
            {'id': 'gap', 'type': 'custom', 'title': 'Gap', 'html': html,
             'notes': 'Two close texts and a line near the timeline.'},
        ])
        files = {'custom.css': (
            ".t-custom .cus{inset:120px 400px 260px 120px}"
            ".cus p{margin:0;font-size:44px;line-height:1.05;color:#17181A}"
            ".cus .near{position:fixed;left:120px;bottom:90px}"
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'gap' and f['level'] == 'should'
                            and 'only' in f['problem'] and 'apart' in f['problem']
                            for f in findings), str(findings[:12]))
        self.assertTrue(any(f['slide'] == 'gap' and 'above the timeline' in f['problem']
                            for f in findings), str(findings[:12]))

    def test_squeezed_round_and_square_buttons_are_found(self):
        html = ("<div class='row'><button class='sq'>+</button></div>"
                "<button class='rd'>+</button>")
        deck = deck_of([
            {'id': 'buttons', 'type': 'custom', 'title': 'Buttons', 'html': html,
             'notes': 'Two squeezed buttons.'},
        ])
        files = {'custom.css': (
            ".t-custom .cus{inset:200px}"
            ".cus .row{width:40px}"
            ".cus .sq{display:block;width:80px;height:80px;max-width:100%;"
            "box-sizing:border-box;padding:0;border-radius:0;border:2px solid #111}"
            ".cus .rd{display:block;width:40px;height:64px;box-sizing:border-box;"
            "padding:0;border-radius:50%;border:2px solid #111}"
        )}
        _code, findings = play_deck(deck, files=files)
        probs = [f['problem'] for f in findings if f['slide'] == 'buttons']
        self.assertTrue(any('round button' in p for p in probs), probs)
        self.assertTrue(any('square button' in p for p in probs), probs)

    def test_weak_highlight_bar_is_found(self):
        deck = deck_of([
            {'id': 'highlight', 'type': 'chart', 'title': 'Highlight',
             'caption': 'Two bars', 'source': 'Test data',
             'data': [{'label': 'Alpha', 'value': 7, 'hi': True},
                      {'label': 'Beta', 'value': 4}],
             'notes': 'One highlighted bar.'},
        ])
        files = {'custom.css': (
            '#highlight{--hi:#F1F1EF;--hit:#F1F1EF;--bar:#17181A}'
            '.cht rect[fill="var(--hi)"]{stroke:none!important}'
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'highlight'
                            and 'highlighted bar' in f['problem'] for f in findings),
                        str(findings[:12]))

    def test_empty_bordered_shape_is_found(self):
        html = "<div class='pill'></div>"
        deck = deck_of([
            {'id': 'empty', 'type': 'custom', 'title': 'Empty', 'html': html,
             'notes': 'An empty pill.'},
        ])
        files = {'custom.css': (
            ".t-custom .cus{inset:200px}"
            ".pill{position:absolute;left:100px;top:100px;width:240px;height:70px;"
            "border:4px solid #111;border-radius:999px}"
        )}
        _code, findings = play_deck(deck, files=files)
        self.assertTrue(any(f['slide'] == 'empty'
                            and 'empty bordered shape' in f['problem'] for f in findings),
                        str(findings[:12]))

    def test_73_character_bar_label_is_not_cut(self):
        deck = deck_of([
            {'id': 'long', 'type': 'chart', 'title': 'Long label',
             'caption': 'One label', 'source': 'Test data',
             'data': [{'label': 'This is an extremely long label that should stay inside '
                                'the slide and chart', 'value': 42},
                      {'label': 'Short', 'value': 18}],
             'notes': 'A long label on three lines.'},
        ])
        _code, findings = play_deck(deck)
        self.assertFalse(any(f['slide'] == 'long' and 'cut with' in f['problem']
                             for f in findings), str(findings[:12]))


DECKS = ('full', 'full-ar', 'small', 'rare', 'rare-ar')
STYLES = helpers.styles()


def _make_deck_test(name, style):
    def test(self):
        code, findings = helpers.play(KIT / 'tests' / 'decks' / name, style, timeout=300)
        lines = '\n'.join(
            f"  [{f['level']} {f['slide']}] {f['problem']}" for f in findings[:8])
        self.assertEqual(findings, [], f'{name} in {style} has findings:\n{lines}')
        self.assertEqual(code, 0, f'{name} in {style} exited {code}')
    method = 'test_' + name.replace('-', '_') + '_' + style.replace('-', '_')
    test.__name__ = method
    test._play_deck = name
    test._play_style = style
    return method, test


class DeckPlays(unittest.TestCase):
    pass


for _deck in DECKS:
    for _style in STYLES:
        _name, _fn = _make_deck_test(_deck, _style)
        setattr(DeckPlays, _name, _fn)


if __name__ == '__main__':
    unittest.main()
