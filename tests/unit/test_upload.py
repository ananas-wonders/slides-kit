"""The upload package: small enough for browser apps, and the same kit after it unpacks itself."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / 'scripts'))
import package as packer  # noqa: E402
from kit.errors import KitError  # noqa: E402

BUNDLED = ('engine', 'styles', 'examples')


def source_files():
    return {rel: path.read_bytes() for rel, path in packer.packable_files()}


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='slides-kit-upload-'))
        proc = subprocess.run([sys.executable, str(KIT / 'scripts/package.py'), '-o', str(cls.tmp)],
                              capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        cls.zip = cls.tmp / 'slides-kit-upload.zip'

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def unzip(self, name):
        folder = self.tmp / name
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(folder)
        return folder

    def run_script(self, home, *args, **env):
        return subprocess.run([sys.executable, *map(str, args)], cwd=home, capture_output=True,
                              text=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', **env})

    def test_browser_apps_accept_it(self):
        with zipfile.ZipFile(self.zip) as z:
            names = z.namelist()
        self.assertLessEqual(len(names), 100)
        self.assertIn('SKILL.md', names)
        self.assertEqual([n for n in names if not re.search(r'\.(md|txt|py|js|css|json|png)$', n)], [])
        self.assertEqual([n for n in names if n.startswith('.') or '/.' in n], [])

    def test_too_many_files_or_a_wrong_type_stop_the_package(self):
        with self.assertRaises(KitError):
            packer.check_upload({f'{n}.md': b'' for n in range(101)})
        with self.assertRaises(KitError):
            packer.check_upload({'font.woff2': b''})

    def test_first_command_restores_every_file(self):
        home = self.unzip('plain')
        proc = self.run_script(home, 'scripts/lint.py', '--help')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for rel, data in source_files().items():
            self.assertTrue((home / rel).is_file(), rel)
            self.assertEqual((home / rel).read_bytes(), data, rel)
        self.assertEqual(list(home.rglob('.unpack-*')), [])

    def test_a_lost_file_is_named_and_the_rest_still_works(self):
        for name in ('more', 'style-stage', 'engine'):
            home = self.unzip('lost-' + name)
            lost = home / 'bundle' / f'{name}.json'
            text = lost.read_bytes()
            lost.unlink()
            proc = self.run_script(home, 'scripts/doctor.py')
            self.assertIn(f'bundle/{name}.json', proc.stdout + proc.stderr)
            self.assertNotIn('Traceback', proc.stderr)
            made = self.run_script(home, 'scripts/build.py', KIT / 'examples/water-week',
                                   '-o', self.tmp / f'lost-{name}' / 'deck.html')
            self.assertEqual(made.returncode == 0, name != 'engine', made.stderr)
            lost.write_bytes(text)
            again = self.run_script(home, 'scripts/doctor.py').stdout
            self.assertNotIn('not complete', again)
            self.assertTrue((home / 'styles/stage/style.css').is_file())

    def test_a_damaged_or_lost_bundle_folder_is_explained(self):
        home = self.unzip('damaged')
        (home / 'bundle/more.json').write_text('{"a', encoding='utf-8')
        proc = self.run_script(home, 'scripts/build.py', '--help')
        self.assertIn('bundle/more.json cannot be read', proc.stderr)
        shutil.rmtree(home / 'bundle')
        proc = self.run_script(home, 'scripts/build.py', '--help')
        self.assertIn('bundle/ did not arrive', proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)

    def test_several_commands_at_once_and_a_newer_version(self):
        home = self.unzip('many')
        jobs = [subprocess.Popen([sys.executable, 'scripts/lint.py', '--help'], cwd=home,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for _ in range(4)]
        for job in jobs:
            err = job.communicate()[1]
            self.assertEqual(job.returncode, 0, err)
        (home / 'VERSION').write_text('0.0.1\n', encoding='utf-8')
        (home / 'engine/words.json').write_text('{}', encoding='utf-8')
        self.assertEqual(self.run_script(home, 'scripts/lint.py', '--help').returncode, 0)
        self.assertEqual((home / 'engine/words.json').read_bytes(),
                         (KIT / 'engine/words.json').read_bytes())

    def test_same_deck_without_internet_and_in_a_read_only_folder(self):
        def build(home, out, **env):
            proc = self.run_script(home, 'scripts/build.py', KIT / 'examples/water-week', '-o', out, **env)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return Path(out).read_bytes()

        want = build(KIT, self.tmp / 'out-source' / 'deck.html')
        self.assertEqual(build(self.unzip('writable'), self.tmp / 'out-plain' / 'deck.html'), want)
        home, temp = self.unzip('locked'), self.tmp / 'temp'
        temp.mkdir()
        folders = [home, *(p for p in home.rglob('*') if p.is_dir())]
        for folder in folders:
            folder.chmod(0o555)
        try:
            if os.access(home, os.W_OK):
                self.skipTest('this user can write everywhere')
            self.assertEqual(build(home, self.tmp / 'out-locked' / 'deck.html', TMPDIR=str(temp)), want)
            self.assertFalse((home / 'engine').exists())
            self.assertIn('cannot be written',
                          self.run_script(home, 'scripts/doctor.py', TMPDIR=str(temp)).stdout)
        finally:
            for folder in folders:
                folder.chmod(0o755)

    def test_licences_can_be_read_without_unpacking(self):
        with zipfile.ZipFile(self.zip) as z:
            text = z.read('FONT-AND-ICON-LICENSES.txt').decode('utf-8')
        for path in [*(KIT / 'styles').glob('*/fonts/*LICENSE*'), KIT / 'engine/ICONS-LICENSE.txt']:
            self.assertIn(path.relative_to(KIT).as_posix(), text)


class InstalledBrowserTests(unittest.TestCase):
    def test_an_installed_browser_is_the_second_choice(self):
        from kit import browser
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'chromium'
            fake.write_text('#!/bin/sh\n', encoding='utf-8')
            fake.chmod(0o755)
            old = os.environ['PATH']
            os.environ['PATH'] = tmp
            try:
                self.assertEqual(browser.launch_choices()[:2], [{}, {'executable_path': str(fake)}])
            finally:
                os.environ['PATH'] = old


if __name__ == '__main__':
    unittest.main()
