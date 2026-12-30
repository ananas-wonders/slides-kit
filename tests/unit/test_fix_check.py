"""Tests for the check lane fixes: picker cleanup, quick checks, reports, state, build, watch."""
import copy
import importlib.util
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from kit import notes, schema  # noqa: E402

BLOCK_SOURCE = '''import os, sys
names = [n.strip() for n in os.environ.get('KIT_BLOCK', '').split(',') if n.strip()]
class Block:
    def find_spec(self, fullname, path=None, target=None):
        for n in names:
            if fullname == n or fullname.startswith(n + '.'):
                raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)
        return None
if names:
    sys.meta_path.insert(0, Block())
'''


def _load_script(name):
    path = SCRIPTS / name
    spec = importlib.util.spec_from_file_location('fix_' + path.stem, path)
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


def _run_script(script, *args, cwd=None, env=None, timeout=120):
    cmd = [sys.executable, str(SCRIPTS / script)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                          capture_output=True, text=True, timeout=timeout)


def _blocked_env(base, blocks):
    block_dir = Path(base) / 'block'
    block_dir.mkdir(parents=True, exist_ok=True)
    (block_dir / 'sitecustomize.py').write_text(BLOCK_SOURCE, encoding='utf-8')
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    env['PYTHONPATH'] = str(block_dir)
    env['KIT_BLOCK'] = ','.join(blocks)
    return env


def _simple_deck(title='Tiny Talk'):
    return {
        'title': title,
        'subtitle': 'A clean small deck',
        'style': 'bureau',
        'minutes': 3,
        'sections': [{
            'title': 'One', 'speaker': 'Alex',
            'slides': [
                {'id': 'cover', 'type': 'cover',
                 'notes': 'Hello everyone, this is a small clean talk.'},
                {'id': 'amount', 'type': 'number', 'title': 'We saved {{n}} hours',
                 'number': '{{n}}', 'unit': 'hours', 'text': 'From the trial',
                 'source': 'Trial report',
                 'notes': 'The trial saved {{n}} hours in total.'},
                {'id': 'why', 'type': 'points', 'title': 'Two reasons',
                 'items': [{'icon': 'clock', 'head': 'Faster', 'text': 'Less waiting.'},
                           {'icon': 'users', 'head': 'Fairer', 'text': 'One line only.'}],
                 'notes': 'There are two reasons: faster and fairer.'},
            ],
        }],
        'backup': [{'id': 'back', 'type': 'statement', 'text': 'Backup line',
                    'notes': 'Use this if asked about the source.'}],
    }


def _simple_facts():
    return {'n': {'value': 5, 'show': '5', 'source': 'Trial report', 'status': 'checked'}}


class PickerFixTests(unittest.TestCase):
    def _deck(self, base):
        deck = {
            'title': 'Private Picker Deck',
            'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'NOTES_SECRET_7f1a',
                 'x_slide': 'XSLIDE_SECRET_1'},
                {'id': 'line', 'type': 'statement', 'text': 'A line',
                 'notes': 'NOTES_SECRET_2'},
            ]}],
            'qa': [{'q': 'Question?', 'a': 'QA_SECRET_2b2c'}],
            'x_private': 'XDECK_SECRET_88ee',
        }
        return _write_folder(base / 'deck', deck)

    def test_picker_missing_playwright_leaves_nothing_and_names_install(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = self._deck(base)
            out = base / 'picker-out'
            env = _blocked_env(base, ['playwright'])
            p = _run_script('picker.py', folder, '-o', out, '--styles', 'bureau', env=env)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn('pip install playwright', p.stderr)
            self.assertNotIn('Traceback', p.stderr)
            self.assertFalse(out.exists(), list(out.rglob('*')) if out.exists() else '')
            self.assertFalse(any(base.rglob('NOTES_SECRET_7f1a')))
            for secret in ('NOTES_SECRET_7f1a', 'QA_SECRET_2b2c', 'XDECK_SECRET_88ee'):
                self.assertNotIn(secret, p.stderr)

    def test_picker_missing_pillow_leaves_nothing_and_names_install(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = self._deck(base)
            out = base / 'picker-out'
            env = _blocked_env(base, ['PIL'])
            p = _run_script('picker.py', folder, '-o', out, '--styles', 'bureau', env=env)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn('pip install Pillow', p.stderr)
            self.assertFalse(out.exists())
            self.assertFalse(any(base.rglob('NOTES_SECRET_7f1a')))

    def test_picker_interrupted_run_leaves_nothing(self):
        picker = _load_script('picker.py')
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = self._deck(base)
            out = base / 'picker-out'
            temps = base / 'temps'
            temps.mkdir()

            async def interrupt(files):
                raise KeyboardInterrupt

            argv = ['picker.py', str(folder), '-o', str(out), '--styles', 'bureau']
            with mock.patch.object(sys, 'argv', argv), \
                    mock.patch.object(picker, 'shots', interrupt), \
                    mock.patch.object(picker, 'require_playwright', lambda *a, **k: None), \
                    mock.patch.object(picker, 'require', lambda *a, **k: None), \
                    mock.patch.object(tempfile, 'tempdir', str(temps)):
                with self.assertRaises(KeyboardInterrupt):
                    picker.main()
            self.assertFalse(out.exists())
            self.assertEqual(list(temps.glob('slides-kit-picker-*')), [])


class DoctorFixTests(unittest.TestCase):
    def _info(self, **packages):
        base = {'playwright': True, 'PIL': True, 'pptx': True,
                'fontTools': True, 'brotli': True}
        base.update(packages)
        return {'python': '3.12.0', 'executable': '/my python/bin/python3',
                'packages': base, 'chromium': ('ok', '')}

    def test_optional_fonts_missing_summary_is_true(self):
        doctor = _load_script('doctor.py')
        for missing in ({'fontTools': False}, {'brotli': False},
                        {'fontTools': False, 'brotli': False}):
            report, can_build = doctor.lines(self._info(**missing))
            self.assertTrue(can_build)
            last = [line for line in report if line.strip()][-1]
            self.assertNotIn('Everything is installed', last)
            self.assertIn('larger', last.lower())
            self.assertIn('font', last.lower())
            text = '\n'.join(report)
            self.assertIn('export', text)
            self.assertIn('picker', text)

    def test_missing_pillow_and_playwright_name_export_and_picker(self):
        doctor = _load_script('doctor.py')
        report, _ = doctor.lines(self._info(PIL=False, playwright=False,
                                            chromium=('skipped', '')))
        text = '\n'.join(report)
        no_pil = next(line.strip() for line in report if line.strip().startswith('No Pillow:'))
        no_pw = next(line.strip() for line in report if line.strip().startswith('No Playwright:'))
        for line in (no_pil, no_pw):
            self.assertIn('export', line.lower())
            self.assertIn('picker', line.lower())
        self.assertNotIn('Everything is installed', text)
        last = [line for line in report if line.strip()][-1]
        self.assertIn('export', last.lower())
        self.assertIn('picker', last.lower())

    def test_all_installed_sentence_stays(self):
        doctor = _load_script('doctor.py')
        report, _ = doctor.lines(self._info())
        self.assertIn('Everything is installed:', report[-1])
        self.assertIn('export', report[-1])
        self.assertIn('picker', report[-1])


class QuickFieldTests(unittest.TestCase):
    def setUp(self):
        self.check = _load_script('check.py')
        self.tmp = tempfile.TemporaryDirectory(prefix='slides-kit-fix-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def _state(self, folder, deck, facts, style='bureau', ignore=()):
        return self.check._make_state(deck, facts, folder, style, ignore)

    def _keys(self, deck):
        entries, _ = self.check.engine_entries(deck)
        return {e['key'] for e in entries}, {e['key']: e for e in entries}

    def test_every_deck_field_is_safe(self):
        folder = _write_folder(self.base / 'deck', _simple_deck(), _simple_facts())
        deck, facts = _simple_deck(), _simple_facts()
        state = self._state(folder, deck, facts)
        all_keys, _ = self._keys(deck)
        for field in schema.DECK_FIELDS:
            if field in ('sections', 'backup'):
                continue
            with self.subTest(field=field):
                changed = copy.deepcopy(deck)
                changed[field] = {'changed': True}
                selected, _, note = self.check._select_quick(
                    state, changed, facts, folder, 'bureau')
                if field in self.check.NO_SLIDE_FIELDS:
                    self.assertEqual(selected, set(), note)
                else:
                    self.assertEqual(selected, all_keys, note)
        changed = copy.deepcopy(deck)
        changed['future_field'] = 'new value'
        selected, _, note = self.check._select_quick(
            state, changed, facts, folder, 'bureau')
        self.assertEqual(selected, all_keys, note)
        changed = copy.deepcopy(deck)
        changed['x_private'] = 'new private value'
        selected, _, _ = self.check._select_quick(state, changed, facts, folder, 'bureau')
        self.assertEqual(selected, set())

    def test_every_section_field_backup_and_section_fact_are_safe(self):
        deck = _simple_deck()
        deck['sections'][0]['title'] = 'One {{n}}'
        folder = _write_folder(self.base / 'deck', deck, _simple_facts())
        state = self._state(folder, deck, _simple_facts())
        section_keys = {'cover', 'amount', 'why'}
        for field in schema.SECTION_FIELDS:
            if field == 'slides':
                continue
            with self.subTest(section_field=field):
                changed = copy.deepcopy(deck)
                changed['sections'][0][field] = {'changed': True}
                selected, _, note = self.check._select_quick(
                    state, changed, _simple_facts(), folder, 'bureau')
                self.assertTrue(section_keys <= selected, note)
        changed = copy.deepcopy(deck)
        changed['sections'][0]['future_section_field'] = 'new value'
        selected, _, note = self.check._select_quick(
            state, changed, _simple_facts(), folder, 'bureau')
        self.assertTrue(section_keys <= selected, note)
        changed = copy.deepcopy(deck)
        changed['sections'][0]['slides'] = copy.deepcopy(deck['sections'][0]['slides'])
        changed['backup'][0]['text'] = 'A changed backup line'
        selected, _, note = self.check._select_quick(
            state, changed, _simple_facts(), folder, 'bureau')
        self.assertEqual(selected, {'back'}, note)
        facts = _simple_facts()
        facts['n'] = {'value': 6, 'show': '6', 'source': 'Trial report',
                      'status': 'checked'}
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau')
        all_keys, _ = self._keys(deck)
        self.assertEqual(selected, all_keys, note)

    def test_inline_brand_change_and_brand_fact_select_every_slide(self):
        deck = _simple_deck()
        deck['brand'] = {'accent': '#8A1F4B', 'footer': 'Total {{n}} hours'}
        folder = _write_folder(self.base / 'deck', deck, _simple_facts())
        state = self._state(folder, deck, _simple_facts())
        all_keys, _ = self._keys(deck)
        changed = copy.deepcopy(deck)
        changed['brand']['footer'] = 'A much longer footer line'
        selected, _, note = self.check._select_quick(
            state, changed, _simple_facts(), folder, 'bureau')
        self.assertEqual(selected, all_keys, note)
        facts = _simple_facts()
        facts['n'] = {'value': 7, 'show': '7', 'source': 'Trial report',
                      'status': 'checked'}
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau')
        self.assertEqual(selected, all_keys, note)

    def test_kit_version_change_checks_every_slide(self):
        folder = _write_folder(self.base / 'deck', _simple_deck(), _simple_facts())
        deck, facts = _simple_deck(), _simple_facts()
        state = self._state(folder, deck, facts)
        state['kit'] = '0.0.0'
        all_keys, _ = self._keys(deck)
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau')
        self.assertEqual(selected, all_keys)
        self.assertIn('version', note)

    def test_changed_file_is_named_and_report_file_is_ignored(self):
        folder = _write_folder(self.base / 'deck', _simple_deck(), _simple_facts())
        deck, facts = _simple_deck(), _simple_facts()
        state = self._state(folder, deck, facts)
        brand = folder / 'brand.json'
        brand.write_text('{"accent": "#0A6E5C"}', encoding='utf-8')
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau')
        self.assertEqual(selected, self._keys(deck)[0])
        self.assertIn('brand.json', note)
        state = self._state(folder, deck, facts)
        report = folder / 'check_full.json'
        report.write_text(json.dumps({'mode': 'full', 'findings': [],
                                      'slides_total': 4, 'ok': True}), encoding='utf-8')
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau')
        self.assertEqual(selected, set(), note)
        self.assertIn('No slide changed', note)
        other = folder / 'my report.txt'
        other.write_text('{"mode": "quick", "findings": [], "slides_total": 4}',
                         encoding='utf-8')
        state = self._state(folder, deck, facts, ignore=[other])
        self.assertNotIn('my report.txt', state['files'])
        selected, _, note = self.check._select_quick(
            state, deck, facts, folder, 'bureau', ignore=[other])
        self.assertEqual(selected, set(), note)

    def test_state_holds_fingerprints_not_private_deck(self):
        deck = _simple_deck()
        deck['sections'][0]['slides'][0]['notes'] = 'NOTES_SECRET_7f1a'
        deck['qa'] = [{'q': 'Question?', 'a': 'QA_SECRET_2b2c'}]
        deck['open'] = [{'text': 'OPEN_SECRET_c3d4'}]
        deck['x_private'] = 'XDECK_SECRET_88ee'
        facts = _simple_facts()
        facts['n']['source'] = 'SOURCE_SECRET_55bb'
        facts['n']['claim'] = 'CLAIM_SECRET_44aa'
        folder = _write_folder(self.base / 'deck', deck, facts)
        out = folder / 'out'
        self.check._save_state(out, deck, facts, folder, 'bureau')
        text = (out / self.check.STATE_NAME).read_text(encoding='utf-8')
        data = json.loads(text)
        self.assertEqual(data['version'], 2)
        self.assertNotIn('deck', data)
        for secret in ('NOTES_SECRET_7f1a', 'QA_SECRET_2b2c', 'OPEN_SECRET_c3d4',
                       'XDECK_SECRET_88ee', 'SOURCE_SECRET_55bb', 'CLAIM_SECRET_44aa',
                       'Trial report'):
            self.assertNotIn(secret, text)
        loaded = self.check._load_state(out)
        self.assertEqual(loaded['kit'], self.check._kit_version())
        old = out / self.check.STATE_NAME
        old.write_text(json.dumps({'version': 1, 'deck': {'notes': 'OLD_SECRET'},
                                   'facts': {}}), encoding='utf-8')
        self.assertIsNone(self.check._load_state(out))
        self.assertFalse(old.exists())


class ReportFixTests(unittest.TestCase):
    def _env(self, base):
        return dict(os.environ, PYTHONIOENCODING='utf-8',
                    PLAYWRIGHT_BROWSERS_PATH=str(base / 'no-browsers'))

    def test_idless_slides_keep_all_findings_and_show_the_place(self):
        deck = {
            'title': 'No ids deck', 'style': 'bureau',
            'sections': [{'title': 'Sec', 'slides': [
                {'type': 'statement', 'text': 'The first line.', 'notes': ''},
                {'type': 'statement', 'text': 'The second line.', 'notes': ''},
                {'type': 'statement', 'text': 'The third line.', 'notes': ''},
            ]}],
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = _write_folder(base / 'idless', deck)
            p = _run_script('check.py', folder, cwd=base, env=self._env(base))
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            notes_lines = [line for line in p.stdout.splitlines()
                           if 'No speaker notes.' in line]
            self.assertEqual(len(notes_lines), 3, p.stdout)
            for i, line in enumerate(notes_lines):
                self.assertIn(f'sections[0].slides[{i}].notes', line)
                self.assertIn(f'[s{i + 1}]', line)
            p2 = _run_script('check.py', folder, '--json', cwd=base,
                             env=self._env(base))
            data = json.loads(p2.stdout)
            self.assertEqual(len([f for f in data['should']
                                  if f['problem'] == 'No speaker notes.']), 3)

    def test_schema_error_counted_once_when_build_fails(self):
        deck = {
            'title': 'Bad deck', 'style': 'bureau',
            'sections': [{'title': 'One', 'slides': [
                {'id': 'pic', 'type': 'picture', 'title': 'A picture',
                 'image': 'images/normal.jpg', 'say': 'Look.', 'notes': 'A photo.',
                 'notted': 'oops'},
                {'id': 'quiz', 'type': 'quiz', 'question': 'Which?',
                 'options': ['A', 'B', 'C'], 'answer': 9, 'why': '', 'notes': 'Ask.'},
            ]}],
        }
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = _write_folder(base / 'baddeck', deck,
                                   extra={'images/normal.jpg': 'x'})
            p = _run_script('check.py', folder, cwd=base, env=self._env(base))
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn('Must be fixed (4):', p.stdout)
            self.assertNotIn('[build]', p.stdout)
            p2 = _run_script('check.py', folder, '--json', cwd=base,
                             env=self._env(base))
            data = json.loads(p2.stdout)
            self.assertEqual(len(data['must']), 4)
            self.assertEqual(len({(f['slide'], f['problem']) for f in data['must']}), 4)


class ChangesFixTests(unittest.TestCase):
    def _deck(self):
        return {
            'title': 'Changed Talk', 'style': 'bureau', 'minutes': 3,
            'x_top': 'X_OLD_SECRET', 'x_keep': {'a': 'X_NESTED_OLD'},
            'sections': [{'title': 'One', 'slides': [
                {'id': 'cover', 'type': 'cover', 'notes': 'Opening line.',
                 'x_slide': 'X_SLIDE_OLD'},
                {'id': 'point', 'type': 'statement', 'text': 'Old text',
                 'notes': 'Say this point clearly.', 'x_b': 'X_DEEP_OLD'},
            ]}],
            'qa': [{'q': 'Old question?', 'a': 'QA_SECRET_99'}],
        }

    def _pair(self, base):
        old = self._deck()
        new = copy.deepcopy(old)
        new['x_top'] = 'X_NEW_SECRET'
        new['x_keep']['a'] = 'X_NESTED_NEW'
        new['sections'][0]['slides'][0]['x_slide'] = 'X_SLIDE_NEW'
        new['sections'][0]['slides'][1]['x_b'] = 'X_DEEP_NEW'
        new['sections'][0]['slides'][1]['text'] = 'New text'
        old_dir = _write_folder(base / 'old', old)
        new_dir = _write_folder(base / 'new', new)
        return old, new, old_dir, new_dir

    def test_private_x_fields_stay_out_of_all_reports(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            old, new, old_dir, new_dir = self._pair(base)
            for args in ((), ('--md',), ('--html', base / 'review.html')):
                p = _run_script('changes.py', old_dir, new_dir, *args, cwd=base)
                self.assertEqual(p.returncode, 0, p.stderr)
                for secret in ('X_OLD_SECRET', 'X_NEW_SECRET', 'X_NESTED_OLD',
                               'X_NESTED_NEW', 'X_SLIDE_OLD', 'X_SLIDE_NEW',
                               'X_DEEP_OLD', 'X_DEEP_NEW', 'x_top', 'x_keep',
                               'x_slide', 'x_b'):
                    self.assertNotIn(secret, p.stdout)
            outputs = [p for p in base.rglob('*') if p.is_file()]
            for path in outputs:
                if path.parent.name in ('old', 'new'):
                    continue
                text = path.read_text(encoding='utf-8')
                for secret in ('X_OLD_SECRET', 'X_NEW_SECRET', 'X_NESTED_OLD',
                               'X_NESTED_NEW', 'X_SLIDE_OLD', 'X_SLIDE_NEW',
                               'X_DEEP_OLD', 'X_DEEP_NEW', 'x_top', 'x_keep',
                               'x_slide', 'x_b'):
                    self.assertNotIn(secret, text, f'{path}: {secret}')
                self.assertIn('New text', text)

    def test_only_private_change_reports_no_change(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            old = self._deck()
            new = copy.deepcopy(old)
            new['x_top'] = 'X_NEW_SECRET'
            new['x_keep']['a'] = 'X_NESTED_NEW'
            new['sections'][0]['slides'][1]['x_b'] = 'X_DEEP_NEW'
            old_dir = _write_folder(base / 'old', old)
            new_dir = _write_folder(base / 'new', new)
            p = _run_script('changes.py', old_dir, new_dir, cwd=base)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('No changes', p.stdout)

    def test_time_line_uses_notes_talk_minutes(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            old, new, old_dir, new_dir = self._pair(base)
            new['sections'][0]['slides'][1]['notes'] = 'A much longer note. ' * 30
            _write_folder(new_dir, new)
            p = _run_script('changes.py', old_dir, new_dir, cwd=base)
            self.assertEqual(p.returncode, 0, p.stderr)
            minutes = notes.talk_minutes(new, {})
            self.assertIn(f'about {minutes:.1f} minutes', p.stdout)


class BuildWarnTests(unittest.TestCase):
    def test_second_deck_into_same_output_warns(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            first = _write_folder(base / 'same name' / 'deck', _simple_deck('First Deck'),
                                  _simple_facts())
            second = _write_folder(base / 'other' / 'deck', _simple_deck('Second Deck'),
                                   _simple_facts())
            shared = base / 'shared' / 'talk.html'
            p1 = _run_script('build.py', first, '-o', shared, cwd=base)
            self.assertEqual(p1.returncode, 0, p1.stderr)
            self.assertNotIn('another deck', p1.stderr)
            p2 = _run_script('build.py', second, '-o', shared, cwd=base)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn('another deck', p2.stderr)
            self.assertIn('First Deck', p2.stderr)
            p3 = _run_script('build.py', second, '-o', shared, cwd=base)
            self.assertEqual(p3.returncode, 0, p3.stderr)
            self.assertNotIn('another deck', p3.stderr)


class WatchBusyPortTests(unittest.TestCase):
    def test_busy_port_message_exit_two_before_building(self):
        with tempfile.TemporaryDirectory(prefix='slides-kit-fix-') as base:
            base = Path(base)
            folder = _write_folder(base / 'deck', _simple_deck(), _simple_facts())
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(('127.0.0.1', 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            try:
                p = _run_script('watch.py', folder, '--port', port, cwd=base,
                                timeout=30)
            finally:
                sock.close()
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn(f'Port {port} is already in use.', p.stderr)
            self.assertIn('Omit --port', p.stderr)
            self.assertNotIn('Traceback', p.stderr)
            self.assertFalse((folder / 'out').exists())


if __name__ == '__main__':
    unittest.main()
