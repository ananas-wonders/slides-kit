"""Unit tests for the flow lane: notes, doctor, check, watch and changes."""
import importlib.util
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from kit import notes, timing  # noqa: E402


def _load_script(name):
    path = SCRIPTS / name
    spec = importlib.util.spec_from_file_location('flow_' + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_folder(folder, deck, facts=None, extra=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=2),
                                      encoding='utf-8')
    if facts is not None:
        (folder / 'facts.json').write_text(json.dumps(facts, ensure_ascii=False, indent=2),
                                          encoding='utf-8')
    for name, content in (extra or {}).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    return folder


def _deck_with_everything():
    return {
        'title': 'Paper Talk',
        'subtitle': 'A small deck for the notes test',
        'minutes': 4,
        'sections': [
            {
                'title': 'Start', 'speaker': 'Alex', 'minutes': 2,
                'handover_line': 'Now Sam explains the cost.',
                'slides': [
                    {'id': 'cover', 'type': 'cover',
                     'notes': 'Hello everyone, welcome to the paper talk.'},
                    {'id': 'price', 'type': 'number', 'title': 'It costs {{cost}}',
                     'number': '{{cost}}', 'unit': 'pounds', 'text': 'One line',
                     'notes': 'The report gives a cost of {{cost}} pounds.',
                     'optional': True},
                    {'id': 'vote', 'type': 'vote', 'title': 'Which do you prefer?',
                     'options': [{'head': 'Small'}, {'head': 'Large'}],
                     'example': [4, 6], 'verdict': 'Most people pick the large one.',
                     'notes': 'Ask for hands and then show the result.'},
                ],
            },
            {
                'title': 'End', 'speaker': 'Sam',
                'slides': [
                    {'id': 'quiz', 'type': 'quiz',
                     'question': 'What is the cost?', 'options': ['One', 'Two'],
                     'answer': 1, 'why': 'The report says two.',
                     'notes': 'Take hands before showing the answer.'},
                ],
            },
        ],
        'backup': [{'id': 'back', 'type': 'statement', 'text': 'Backup line',
                    'notes': 'Use this if asked about the source.'}],
        'qa': [{'q': 'Is it audited?', 'a': 'Yes, last year.'}],
        'open': [{'text': 'The email says the cost is 5 pounds, not 2.',
                  'guess': '2 pounds from the report', 'slide': 'price'}],
    }


def _facts_with_open():
    return {
        'cost': {'value': 2, 'show': '2', 'source': 'Report page 3', 'status': 'conflict'},
        'guess': {'value': 4, 'show': '4', 'source': 'Memo', 'status': 'given'},
        'old': {'value': 1, 'show': '1', 'source': 'Old note', 'status': 'unchecked'},
        'good': {'value': 9, 'show': '9', 'source': 'Survey', 'status': 'checked'},
    }


def _clean_deck():
    return {
        'title': 'Tiny Talk',
        'subtitle': 'A clean small deck',
        'minutes': 2,
        'sections': [{
            'title': 'One', 'speaker': 'Alex',
            'slides': [
                {'id': 'cover', 'type': 'cover',
                 'notes': 'Hello everyone, this is a small clean talk.'},
                {'id': 'amount', 'type': 'number', 'title': 'We saved {{n}} hours',
                 'number': '{{n}}', 'unit': 'hours', 'text': 'From the trial',
                 'source': 'Trial report', 'notes': 'The trial saved {{n}} hours in total.'},
                {'id': 'why', 'type': 'points', 'title': 'Two reasons',
                 'items': [
                     {'icon': 'clock', 'head': 'Faster', 'text': 'Less waiting.'},
                     {'icon': 'users', 'head': 'Fairer', 'text': 'One line only.'},
                 ], 'notes': 'There are two reasons: faster and fairer.'},
            ],
        }],
    }


def _clean_facts():
    return {'n': {'value': 5, 'show': '5', 'source': 'Trial report', 'status': 'checked'}}


def _env_without_chromium(folder):
    os.makedirs(folder, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    env['PLAYWRIGHT_BROWSERS_PATH'] = str(folder)
    return env


def _run_script(script, *args, cwd=None, env=None, timeout=120):
    cmd = [sys.executable, str(SCRIPTS / script)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                          capture_output=True, text=True, timeout=timeout)


class NotesTests(unittest.TestCase):
    def test_notes_have_plan_answers_handover_and_open(self):
        deck, facts = _deck_with_everything(), _facts_with_open()
        text = notes.notes_md(deck, facts)
        self.assertIn('| # | Slide | Planned | Running |', text)
        self.assertIn('### 1. Paper Talk (planned ', text)
        self.assertIn('running ', text)
        self.assertIn('Leave out if late.', text)
        self.assertIn('| 2 | It costs 2 (leave out if late) |', text)
        self.assertIn('Paper Talk', text)
        self.assertIn('It costs 2', text)
        self.assertIn('A. One', text)
        self.assertIn('B. Two (right answer)', text)
        self.assertIn('**Answer:** B. Two', text)
        self.assertIn('**Why:** The report says two.', text)
        self.assertIn('**Vote:** Which do you prefer?', text)
        self.assertIn('**When you reveal:** Most people pick the large one.', text)
        self.assertIn('## Prepared questions', text)
        self.assertIn('Is it audited?', text)
        self.assertIn('Yes, last year.', text)
        self.assertIn('**Handover:** Now Sam explains the cost.', text)
        self.assertIn('**Keys.**', text)
        for key in ('B or . black screen', 'X backup slides', 'G jump',
                    'P presenter window', '? help', 'F full screen', 'R replay',
                    'T practice', 'E edit text', 'Home and End', '+ and -', '1 to 4',
                    'N does nothing', 'PageDown', 'PageUp'):
            self.assertIn(key, text)
        self.assertIn('## Still open', text)
        self.assertIn('Guess (slide 2): The email says the cost is 5 pounds, not 2.',
                      text)
        self.assertIn('Using: 2 pounds from the report.', text)
        self.assertIn('Fact "cost" (conflict)', text)
        self.assertNotIn('Fact "guess"', text)
        self.assertIn('These figures come from your own files and were not checked elsewhere (1).', text)
        self.assertIn('Fact "old" (unchecked)', text)
        self.assertNotIn('Fact "good"', text.split('## Still open')[1])
        self.assertLess(text.index('Now Sam explains the cost.'),
                        text.index('## End (Sam)'))
        self.assertIn('### B1. Backup line', text)
        self.assertIn('Use this if asked about the source.', text)

    def test_plan_rows_add_up_to_the_scaled_plan(self):
        deck = _clean_deck()
        facts = _clean_facts()
        computed = timing.plan(deck, facts)
        planned = sum(row['planned'] for row in computed['rows'])
        self.assertAlmostEqual(computed['full']['total'], planned, places=6)
        self.assertAlmostEqual(notes.talk_minutes(deck, facts),
                               computed['total_seconds'] / 60.0, places=6)

    def test_open_md_is_one_answerable_message(self):
        text = notes.open_md(_deck_with_everything(), _facts_with_open())
        self.assertIn('reply in one message', text)
        self.assertIn('1. I used: 2 pounds from the report', text)
        self.assertTrue(text.rstrip().endswith('Right?'))
        self.assertIn('2. The sources disagree:', text)
        self.assertIn('source: Report page 3', text)
        self.assertIn('Right?', text)
        clean = notes.open_md(_clean_deck(), _clean_facts())
        self.assertIn('Nothing is open.', clean)

    def test_notes_in_rtl_and_arabic_letters(self):
        deck = _deck_with_everything()
        deck['title'] = 'حديث قصير'
        deck['lang'] = 'ar'
        deck['dir'] = 'rtl'
        deck['sections'][1]['slides'][0]['options'] = ['واحد', 'اثنان']
        deck['sections'][1]['slides'][0]['question'] = 'ما التكلفة؟'
        text = notes.notes_md(deck, _facts_with_open())
        self.assertIn('حديث قصير', text)
        self.assertIn('أ. واحد', text)
        self.assertIn('ب. اثنان (الإجابة الصحيحة)', text)
        self.assertFalse(any(ord(c) == 0xfffd for c in text))


class DoctorTests(unittest.TestCase):
    def test_doctor_reports_missing_chromium_and_still_exits_zero(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-flow-') as d:
            env = _env_without_chromium(Path(d) / 'empty browsers')
            p = _run_script('doctor.py', env=env, cwd=d)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('Can build a deck: yes', p.stdout)
        self.assertIn('preview live with watch.py', p.stdout)
        if importlib.util.find_spec('playwright') is not None:
            self.assertIn('No Chromium', p.stdout)
            expected = f'{shlex.quote(sys.executable)} -m playwright install chromium'
            self.assertIn(expected, p.stdout)
        else:
            self.assertIn('No Playwright', p.stdout)
            expected = f'{shlex.quote(sys.executable)} -m pip install playwright'
            self.assertIn(expected, p.stdout)

    def test_doctor_meanings_for_missing_packages(self):
        doctor = _load_script('doctor.py')
        info = {
            'python': '3.12.0', 'executable': '/my python/bin/python3',
            'packages': {'playwright': True, 'PIL': False, 'pptx': False,
                         'fontTools': False, 'brotli': False},
            'chromium': ('ok', ''),
        }
        report, can_build = doctor.lines(info)
        text = '\n'.join(report)
        self.assertTrue(can_build)
        self.assertIn('No Pillow: you can build and present, but not rehearse', text)
        self.assertIn('No python-pptx:', text)
        self.assertIn('No fontTools and brotli:', text)
        exe = shlex.quote(sys.executable)
        self.assertIn(f'{exe} -m pip install Pillow', text)
        self.assertIn(f'{exe} -m pip install python-pptx', text)

    def test_doctor_rejects_old_python_style_message_shape(self):
        doctor = _load_script('doctor.py')
        report, can_build = doctor.lines({
            'python': '3.12.0', 'executable': '/x',
            'packages': {'playwright': False, 'PIL': True, 'pptx': True,
                         'fontTools': True, 'brotli': True},
            'chromium': ('skipped', '')})
        text = '\n'.join(report)
        self.assertTrue(can_build)
        self.assertIn('No Playwright: you can build and present, and check the words', text)
        self.assertIn('Then install Chromium:', text)


class CheckFlowTests(unittest.TestCase):
    def test_check_without_chromium_does_what_it_can_and_is_honest(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            deck = _write_folder(base / 'My Talk Deck', _clean_deck(), _clean_facts())
            cwd = base / 'some other folder'
            cwd.mkdir()
            env = _env_without_chromium(base / 'no browsers')
            report_path = cwd / 'report one.json'
            p = _run_script('check.py', deck, '--json', report_path, cwd=cwd, env=env)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertTrue(report_path.exists())
            data = json.loads(report_path.read_text(encoding='utf-8'))
            self.assertTrue(data['ok'])
            self.assertEqual(data['mode'], 'full')
            self.assertNotIn('play-through', data['checked'])
            self.assertNotIn('pictures', data['checked'])
            stages = {item['stage'] for item in data['not_checked']}
            self.assertIn('play-through', stages)
            self.assertIn('pictures', stages)
            reasons = '\n'.join(item['reason'] for item in data['not_checked'])
            self.assertIn('playwright', reasons.lower())
            self.assertIn('Must be fixed (0):', p.stdout)
            self.assertIn('Should be looked at (', p.stdout)
            self.assertIn('Pictures to look at (0):', p.stdout)
            self.assertIn('What was not checked:', p.stdout)
            self.assertLess(p.stdout.index('Must be fixed'),
                            p.stdout.index('Should be looked at'))
            self.assertLess(p.stdout.index('Should be looked at'),
                            p.stdout.index('Pictures to look at'))
            self.assertIn('Checked: settings, words and numbers, build.', p.stdout)
            built = Path(data['build'])
            self.assertTrue(built.exists())
            self.assertTrue((built.parent / 'notes.md').exists())
            self.assertTrue(Path(data['open_md']).exists())
            self.assertIn('Nothing is open.', Path(data['open_md']).read_text(encoding='utf-8'))
            self.assertIn('Speaker notes: Tiny Talk', (built.parent / 'notes.md')
                          .read_text(encoding='utf-8'))

    def test_json_on_stdout_is_only_json(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-flow-') as base:
            base = Path(base)
            deck = _write_folder(base / 'a deck', _clean_deck(), _clean_facts())
            env = _env_without_chromium(base / 'empty-browsers')
            p = _run_script('check.py', deck, '--quick', '--json', cwd=base, env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(p.stdout)
            self.assertEqual(data['mode'], 'quick')
            self.assertIn('No earlier check', data['quick_note'])

    def test_must_exit_code_and_missing_fact_build_failure(self):
        deck = _clean_deck()
        deck['sections'][0]['slides'][1]['title'] = 'Missing {{nothere}}'
        with tempfile.TemporaryDirectory(prefix='slides-kit-flow-') as base:
            base = Path(base)
            folder = _write_folder(base / 'broken deck', deck, _clean_facts())
            env = _env_without_chromium(base / 'empty-browsers')
            p = _run_script('check.py', folder, '--json', cwd=base, env=env)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            data = json.loads(p.stdout)
            self.assertFalse(data['ok'])
            self.assertTrue(data['must'])
            self.assertIn('nothere', ' '.join(f['problem'] for f in data['must']))
            self.assertIn('The deck did not build.', p.stdout)

    def test_check_writes_open_md_from_deck_open_list(self):
        deck = _deck_with_everything()
        with tempfile.TemporaryDirectory(prefix='slides-kit-flow-') as base:
            base = Path(base)
            folder = _write_folder(base / 'open deck', deck, _facts_with_open())
            env = _env_without_chromium(base / 'empty-browsers')
            p = _run_script('check.py', folder, '--json', cwd=base, env=env)
            self.assertIn(p.returncode, (0, 1), p.stderr)
            text = (folder / 'out' / 'open.md').read_text(encoding='utf-8')
            self.assertIn('1. I used: 2 pounds from the report', text)
            self.assertIn('The email says the cost is 5 pounds, not 2.', text)
            self.assertIn('Right?', text)

    def test_quick_selects_changed_slide_and_slides_sharing_a_fact(self):
        check = _load_script('check.py')
        with tempfile.TemporaryDirectory(prefix='slides-kit-flow-') as base:
            folder = _write_folder(Path(base) / 'deck', _clean_deck(), _clean_facts())
            old_deck, old_facts = _clean_deck(), _clean_facts()
            state = check._make_state(old_deck, old_facts, folder, 'bureau')
            new_deck = json.loads(json.dumps(old_deck))
            new_deck['sections'][0]['slides'][2]['notes'] = 'A new note on the points slide.'
            selected, _, note = check._select_quick(
                state, new_deck, old_facts, folder, 'bureau')
            self.assertEqual(selected, {'why'})
            new_facts = json.loads(json.dumps(old_facts))
            new_facts['n']['value'] = 8
            new_facts['n']['show'] = '8'
            selected, _, _ = check._select_quick(
                state, old_deck, new_facts, folder, 'bureau')
            self.assertEqual(selected, {'amount'})
            new_deck2 = json.loads(json.dumps(old_deck))
            new_deck2['style'] = 'stage'
            selected, _, note = check._select_quick(
                state, new_deck2, old_facts, folder, 'stage')
            self.assertEqual(selected, {'cover', 'amount', 'why'})
            new_deck3 = json.loads(json.dumps(old_deck))
            new_deck3['sections'][0]['slides'].append({
                'id': 'new', 'type': 'statement', 'text': 'New slide',
                'notes': 'A new slide with a note.'})
            selected, _, _ = check._select_quick(
                state, new_deck3, old_facts, folder, 'bureau')
            self.assertEqual(selected, {'new'})
            both = json.loads(json.dumps(old_deck))
            both['sections'][0]['slides'][2]['notes'] = 'It saved {{n}} hours too.'
            _write_folder(folder, both, old_facts)
            state_both = check._make_state(both, old_facts, folder, 'bureau')
            changed_both = json.loads(json.dumps(both))
            changed_both['sections'][0]['slides'][1]['title'] = 'We saved {{n}} hours!'
            selected, _, _ = check._select_quick(
                state_both, changed_both, old_facts, folder, 'bureau')
            self.assertEqual(selected, {'amount', 'why'})

    def test_quick_end_to_end_without_chromium_keeps_other_slides_unchecked(self):
        check = _load_script('check.py')
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            folder = _write_folder(base / 'Quick Deck', _clean_deck(), _clean_facts())
            env = _env_without_chromium(base / 'empty-browsers')
            p = _run_script('check.py', folder, '--json', cwd=base, env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse((folder / 'out' / check.STATE_NAME).exists())
            check._save_state(folder / 'out', _clean_deck(), _clean_facts(),
                              folder, 'bureau')
            deck = _clean_deck()
            deck['sections'][0]['slides'][2]['notes'] = 'Changed notes only on this slide.'
            _write_folder(folder, deck, _clean_facts())
            p = _run_script('check.py', folder, '--quick', '--json', cwd=base, env=env)
            data = json.loads(p.stdout)
            self.assertEqual(data['mode'], 'quick')
            self.assertEqual(data['slides_checked'], ['why'])
            self.assertIn('Only changed slides', data['quick_note'])
            stages = {item['stage'] for item in data['not_checked']}
            self.assertIn('play-through', stages)
            self.assertNotIn('play-through', data['checked'])
            saved = json.loads((folder / 'out' / check.STATE_NAME)
                               .read_text(encoding='utf-8'))
            self.assertEqual(saved['version'], 2)
            self.assertNotIn('deck', saved)
            self.assertNotIn('There are two reasons: faster and fairer.',
                             (folder / 'out' / check.STATE_NAME).read_text(encoding='utf-8'))


class ChangesTests(unittest.TestCase):
    def _pair(self, base):
        old = _clean_deck()
        old_facts = _clean_facts()
        new = json.loads(json.dumps(old))
        new['title'] = 'Tiny Talk, revised'
        new['sections'][0]['slides'][1]['title'] = 'We saved {{n}} hours every week'
        new_facts = json.loads(json.dumps(old_facts))
        new_facts['n']['value'] = 7
        new_facts['n']['show'] = '7'
        new_facts['n']['source'] = 'New trial report'
        new['sections'][0]['slides'].insert(2, {
            'id': 'extra', 'type': 'statement', 'text': 'A slide added later',
            'notes': 'Say this new sentence.'})
        new['sections'][0]['slides'][1]['notes'] = 'The new trial saved {{n}} hours.'
        return (old, old_facts), (new, new_facts)

    def test_changes_text_and_markdown_from_another_folder(self):
        (old, old_facts), (new, new_facts) = self._pair(None)
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            old_dir = _write_folder(base / 'old deck', old, old_facts)
            new_dir = _write_folder(base / 'new deck', new, new_facts)
            cwd = base / 'elsewhere'
            cwd.mkdir()
            p = _run_script('changes.py', old_dir, new_dir, cwd=cwd)
            self.assertEqual(p.returncode, 0, p.stderr)
            text = p.stdout
            self.assertIn('Time of the talk:', text)
            self.assertIn('Slides added (1):', text)
            self.assertIn('A slide added later', text)
            self.assertIn('Text changes', text)
            self.assertIn('We saved 5 hours', text)
            self.assertIn('We saved 7 hours every week', text)
            self.assertIn('Numbers with their source:', text)
            self.assertIn('Number n: 5 [source: Trial report] -> 7', text)
            self.assertIn('New trial report', text)
            self.assertNotIn('No changes', text)
            p2 = _run_script('changes.py', old_dir, new_dir, '--md', cwd=cwd)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn('# Changes:', p2.stdout)
            self.assertIn('## Slides added', p2.stdout)
            self.assertIn('## Numbers with their source', p2.stdout)
            p3 = _run_script('changes.py', old_dir, old_dir, cwd=cwd)
            self.assertIn('No changes', p3.stdout)

    def test_changes_html_without_chromium_still_writes_report(self):
        (old, old_facts), (new, new_facts) = self._pair(None)
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            old_dir = _write_folder(base / 'old deck', old, old_facts)
            new_dir = _write_folder(base / 'new deck', new, new_facts)
            report = base / 'review report.html'
            env = _env_without_chromium(base / 'no browsers')
            p = _run_script('changes.py', old_dir, new_dir, '--html', report,
                            cwd=base, env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(report.exists())
            text = report.read_text(encoding='utf-8')
            self.assertIn('<h1>Changes:', text)
            self.assertIn('Slides added', text)
            self.assertIn('Tiny Talk, revised', text)
            self.assertIn('We saved 5 hours', text)
            if importlib.util.find_spec('playwright') is not None:
                self.assertIn('Pictures were not taken', text)

    def test_changes_reads_finished_html_files(self):
        (old, old_facts), (new, new_facts) = self._pair(None)
        with tempfile.TemporaryDirectory(prefix='slides-kit flow ') as base:
            base = Path(base)
            old_dir = _write_folder(base / 'old deck', old, old_facts)
            new_dir = _write_folder(base / 'new deck', new, new_facts)
            old_html = base / 'old copy.html'
            new_html = base / 'new copy.html'
            for folder, target in ((old_dir, old_html), (new_dir, new_html)):
                p = _run_script('build.py', folder, '-o', target, cwd=base)
                self.assertEqual(p.returncode, 0, p.stderr)
            p = _run_script('changes.py', old_html, new_html, cwd=base)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('A slide added later', p.stdout)
            self.assertIn('Number n: 5', p.stdout)


class WatchFlowTests(unittest.TestCase):
    def _start_watch(self, folder, base, env=None):
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPTS / 'watch.py'), str(folder)],
            cwd=str(base), env=env or dict(os.environ, PYTHONIOENCODING='utf-8'),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        deadline = time.monotonic() + 15
        url = None
        lines = []
        while time.monotonic() < deadline:
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                time.sleep(0.05)
                continue
            lines.append(line)
            if line.startswith('Preview:'):
                url = line.split(':', 1)[1].strip()
                break
        self.assertIsNotNone(url, 'watch.py did not print a preview address: ' + ''.join(lines))
        return proc, url.rstrip('/'), lines

    def _status(self, url):
        with urllib.request.urlopen(url + '/status', timeout=5) as response:
            return json.loads(response.read().decode('utf-8'))

    def _html(self, url):
        with urllib.request.urlopen(url + '/deck.html', timeout=5) as response:
            return response.read().decode('utf-8')

    def _wait_status(self, url, predicate, timeout=10):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            try:
                last = self._status(url)
                if predicate(last):
                    return last
            except OSError:
                pass
            time.sleep(0.15)
        self.fail(f'watch status did not reach the wanted state: {last}')

    def test_watch_rebuilds_serves_and_keeps_last_good_on_error(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit watch ') as base:
            base = Path(base)
            folder = _write_folder(base / 'Watched Deck', _clean_deck(), _clean_facts())
            proc, url, initial = self._start_watch(folder, base)
            try:
                self.assertTrue(url.startswith('http://127.0.0.1:'))
                first = self._status(url)
                self.assertEqual(first['error'], '')
                self.assertTrue(first['has_deck'])
                html_text = self._html(url)
                self.assertIn('Tiny Talk', html_text)
                self.assertNotIn('/status', html_text)
                self.assertNotIn('Build failed:', html_text)
                built = folder / 'out' / 'Watched Deck-bureau.html'
                self.assertTrue(built.exists())
                self.assertNotIn('/status', built.read_text(encoding='utf-8'))
                with urllib.request.urlopen(url + '/', timeout=5) as response:
                    wrapper = response.read().decode('utf-8')
                self.assertIn('Build failed:', wrapper)
                self.assertNotIn('Build failed:', built.read_text(encoding='utf-8'))

                changed = _clean_deck()
                changed['title'] = 'Tiny Talk changed'
                _write_folder(folder, changed, _clean_facts())
                started = time.monotonic()
                status = self._wait_status(url, lambda s: s['version'] > first['version'])
                self.assertLess(time.monotonic() - started, 8)
                self.assertEqual(status['error'], '')
                self.assertIn('Tiny Talk changed', self._html(url))

                (folder / 'deck.json').write_text('{"title": "broken",', encoding='utf-8')
                broken = self._wait_status(url, lambda s: s['error'] != '')
                self.assertIn('Invalid JSON', broken['error'])
                self.assertIn('line 1', broken['error'])
                last_good = self._html(url)
                self.assertIn('Tiny Talk changed', last_good)
                self.assertEqual(self._status(url)['has_deck'], True)

                _write_folder(folder, changed, _clean_facts())
                fixed = self._wait_status(
                    url, lambda s: s['error'] == '' and s['version'] > broken['version'])
                self.assertIn('Tiny Talk changed', self._html(url))
                self.assertGreater(fixed['version'], broken['version'])
            finally:
                proc.send_signal(signal.SIGINT)
                try:
                    output = ''.join(initial) + (proc.communicate(timeout=10)[0] or '')
                except subprocess.TimeoutExpired:
                    proc.kill()
                    output = ''.join(initial) + (proc.communicate()[0] or '')
            self.assertIn('Build failed:', output)
            self.assertIn('Stopped.', output)
            self.assertIn('Watching', output)

    def test_watch_first_build_error_shows_message_then_recovers(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit watch ') as base:
            base = Path(base)
            folder = _write_folder(base / 'Bad Start', {'title': 'oops'}, _clean_facts())
            proc, url, initial = self._start_watch(folder, base)
            try:
                status = self._status(url)
                self.assertNotEqual(status['error'], '')
                self.assertFalse(status['has_deck'])
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(url + '/deck.html', timeout=5)
                self.assertEqual(caught.exception.code, 503)
                _write_folder(folder, _clean_deck(), _clean_facts())
                fixed = self._wait_status(
                    url, lambda s: s['error'] == '' and s['has_deck'])
                self.assertGreater(fixed['version'], 0)
                self.assertIn('Tiny Talk', self._html(url))
            finally:
                proc.send_signal(signal.SIGINT)
                try:
                    output = ''.join(initial) + (proc.communicate(timeout=10)[0] or '')
                except subprocess.TimeoutExpired:
                    proc.kill()
                    output = ''.join(initial) + (proc.communicate()[0] or '')
            self.assertIn('Build failed:', output)


if __name__ == '__main__':
    unittest.main()
