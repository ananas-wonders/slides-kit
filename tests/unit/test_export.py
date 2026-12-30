"""Unit tests for the export lane: package, shots selection, picker, file names."""
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]
SCRIPTS = KIT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import export  # noqa: E402
import package as packer  # noqa: E402
import picker  # noqa: E402
import shots  # noqa: E402
from kit.errors import KitError  # noqa: E402


def run_script(script, *args, env=None, cwd=None):
    merged = dict(os.environ)
    if env:
        merged.update(env)
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True, env=merged, cwd=str(cwd) if cwd else None)


def rows_for_test():
    return [
        {'i': 0, 'id': 'cover', 'type': 'cover', 'main': True, 'backup': False,
         'auto': False, 'number': 1},
        {'i': 1, 'id': 'a/b', 'type': 'vote', 'main': True, 'backup': False,
         'auto': False, 'number': 2},
        {'i': 2, 'id': 's3', 'type': 'section', 'main': True, 'backup': False,
         'auto': True, 'number': 0},
        {'i': 3, 'id': 'extra', 'type': 'chart', 'main': False, 'backup': True,
         'auto': False, 'number': 0},
    ]


class SafeNameTests(unittest.TestCase):
    def test_bad_ids_become_safe_file_names(self):
        for sid in ('a/b', 'a:b', '..', 'x y', 'مرحبا', 'a\\b', ''):
            for name in (export.safe_id(sid), shots.safe_id(sid)):
                self.assertTrue(name)
                self.assertNotIn('/', name)
                self.assertNotIn('\\', name)
                self.assertNotIn(':', name)
                self.assertFalse(name.startswith('.'))
        self.assertEqual(export.safe_id('a/b'), 'a-b')
        self.assertEqual(shots.safe_id('..'), 'slide')
        self.assertEqual(export.safe_id('one-two_three'), 'one-two_three')


class ShotsChooseTests(unittest.TestCase):
    def test_matches_id_type_number_and_backup_number(self):
        rows = rows_for_test()
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['vote'])], ['a/b'])
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['a/b'])], ['a/b'])
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['2'])], ['a/b'])
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['#2'])], ['a/b'])
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['section'])], ['s3'])
        self.assertEqual([r['id'] for r in shots.choose_rows(rows, ['4'])], ['extra'])

    def test_nothing_found_lists_ids(self):
        rows = rows_for_test()
        with self.assertRaises(KitError) as caught:
            shots.choose_rows(rows, ['nope'])
        self.assertIn('cover', str(caught.exception))
        self.assertIn('a/b', str(caught.exception))
        with self.assertRaises(KitError):
            shots.choose_rows(rows, [])


class ExportFolderTests(unittest.TestCase):
    def test_write_pngs_clears_old_kit_pictures_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            deck = root / 'talk.html'
            folder = root / 'talk-pictures'
            folder.mkdir()
            (folder / '02-old.png').write_bytes(b'old')
            (folder / '02-old-before.png').write_bytes(b'old')
            (folder / 'keep.txt').write_text('mine', encoding='utf-8')
            (folder / 'photo.PNG').write_bytes(b'mine')
            data = {'items': [
                {'i': 0, 'id': 'a/b', 'kind': 'before', 'png': b'BEFORE'},
                {'i': 0, 'id': 'a/b', 'kind': 'after', 'png': b'AFTER'},
            ]}
            out = export.write_pngs(data, deck)
            self.assertEqual(out, folder)
            self.assertEqual((folder / '01-a-b-before.png').read_bytes(), b'BEFORE')
            self.assertEqual((folder / '01-a-b.png').read_bytes(), b'AFTER')
            self.assertFalse((folder / '02-old.png').exists())
            self.assertFalse((folder / '02-old-before.png').exists())
            self.assertTrue((folder / 'keep.txt').exists())
            self.assertTrue((folder / 'photo.PNG').exists())

    def test_labels_and_relationship_paths(self):
        item = {'i': 1, 'id': 'quiz', 'number': 4, 'kind': 'before'}
        self.assertEqual(export.page_label(item), 'Slide 4 (before the answer)')
        self.assertEqual(export.item_name(item), 'quiz (before)')
        self.assertEqual(export.resolve_rel('ppt/slides/_rels/slide1.xml.rels',
                                            '../media/image1.png'),
                         'ppt/media/image1.png')
        self.assertEqual(export.resolve_rel('_rels/.rels', 'docProps/app.xml'),
                         'docProps/app.xml')


class PackageTests(unittest.TestCase):
    def test_package_contents_order_and_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            proc = run_script('package.py', '-o', out, cwd=out)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn('KB', proc.stdout)
            z = zipfile.ZipFile(out / 'slides-kit.skill')
            infos = z.infolist()
            names = [i.filename for i in infos]
            self.assertEqual(names, sorted(names))
            self.assertTrue(all(n.startswith('slides-kit/') for n in names))
            self.assertTrue(all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in infos))
            self.assertTrue(all(i.compress_type == zipfile.ZIP_DEFLATED for i in infos))
            self.assertTrue(all((i.external_attr >> 16) & 0o777 == 0o644 for i in infos))
            packed = set(names)
            self.assertIn('slides-kit/LICENSE', packed)
            self.assertIn('slides-kit/SKILL.md', packed)
            self.assertIn('slides-kit/engine/ICONS-LICENSE.txt', packed)
            for path in (KIT / 'styles').glob('*/fonts/*LICENSE*'):
                self.assertIn('slides-kit/' + path.relative_to(KIT).as_posix(), packed)
            for name in names:
                rest = name[len('slides-kit/'):]
                parts = rest.split('/')
                self.assertFalse(any(p.startswith('.') for p in parts), name)
                self.assertNotIn(parts[0], ('plan', 'tests', 'docs', 'out', 'shots'))
                self.assertNotIn('__pycache__', parts)
                self.assertNotEqual(rest, 'README.md')
            skill_text = (KIT / 'SKILL.md').read_text(encoding='utf-8')
            for rel in packer.mentioned_files(skill_text):
                self.assertIn('slides-kit/' + rel, packed)
            self.assertIn(str((out / 'slides-kit.skill').stat().st_size // 1024), proc.stdout)

    def test_same_files_give_same_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = root / 'a.txt'
            b = root / 'b.txt'
            a.write_text('same', encoding='utf-8')
            b.write_text('other', encoding='utf-8')
            os.utime(a, (1000, 1000))
            os.utime(b, (2000, 2000))
            one, two = root / 'one.skill', root / 'two.skill'
            packer.write_zip(one, 'slides-kit', [('a.txt', a), ('b.txt', b)])
            os.utime(a, (9000, 9000))
            os.utime(b, (100, 100))
            packer.write_zip(two, 'slides-kit', [('a.txt', a), ('b.txt', b)])
            self.assertEqual(one.read_bytes(), two.read_bytes())

    def test_packable_files_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                'SKILL.md': 'x', 'LICENSE': 'x', 'README.md': 'x',
                'plan/notes/a.md': 'x', 'tests/t.py': 'x', 'docs/a.png': 'x',
                '.hidden': 'x', 'a/.secret': 'x', 'Thumbs.db': 'x', '._x': 'x',
                '.DS_Store': 'x', '__pycache__/a.pyc': 'x', 'out/a.html': 'x',
                'checks/README.md': 'x', 'scripts/tool.py': 'x', 'notes.txt': 'x',
            }
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8')
            old = packer.K
            packer.K = root
            try:
                names = [rel for rel, _ in packer.packable_files()]
            finally:
                packer.K = old
            self.assertEqual(names, ['LICENSE', 'SKILL.md', 'checks/README.md',
                                     'notes.txt', 'scripts/tool.py'])

    def test_skill_header_errors_are_clear(self):
        old = packer.K
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                packer.K = root
                cases = [
                    ('no header\n', 'header'),
                    ('---\ndescription: x\n---\n', 'name'),
                    ('---\nname: Bad Name\ndescription: x\n---\n', 'lowercase'),
                    ('---\nname: ok\n---\n', 'description'),
                    ('---\nname: ok\ndescription: ' + 'x' * 1025 + '\n---\n', '1024'),
                    ('---\nname: ok\ndescription: a < b\n---\n', '<'),
                    ('---\nname: ok\ndescription: fine\n---\n' + 'line\n' * 499, '500'),
                ]
                for text, word in cases:
                    (root / 'SKILL.md').write_text(text, encoding='utf-8')
                    with self.assertRaises(KitError) as caught:
                        packer.check_skill()
                    self.assertIn(word, str(caught.exception).lower(), text[:40])
        finally:
            packer.K = old

    def test_missing_mentioned_file_fails_package_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'SKILL.md').write_text('---\nname: x\ndescription: y\n---\n'
                                           'Read `reference/gone.md`.\n', encoding='utf-8')
            (root / 'LICENSE').write_text('MIT', encoding='utf-8')
            old = packer.K
            packer.K = root
            try:
                pairs = packer.packable_files()
                with self.assertRaises(KitError) as caught:
                    packer.check_package('x', (root / 'SKILL.md').read_text(), pairs)
            finally:
                packer.K = old
            self.assertIn('reference/gone.md', str(caught.exception))

    def test_package_output_folder_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = run_script('package.py', '-o', root / 'missing', cwd=root)
            self.assertEqual(proc.returncode, 2)
            self.assertIn('not found', proc.stderr)
            file = root / 'file'
            file.write_text('x', encoding='utf-8')
            proc = run_script('package.py', '-o', file, cwd=root)
            self.assertEqual(proc.returncode, 2)
            self.assertIn('folder', proc.stderr)


class PickerTests(unittest.TestCase):
    def test_choose_uses_own_slides_and_samples(self):
        deck = {'title': 'T', 'sections': [{'title': 'S', 'slides': [
            {'id': 'cover', 'type': 'cover'},
            {'id': 'one', 'type': 'table', 'title': 'A'},
            {'id': 'two', 'type': 'table', 'title': 'B'},
            {'id': 'three', 'type': 'quote', 'title': 'C'},
            {'id': 'broken'},
        ]}]}
        chosen = picker.choose(deck)
        self.assertEqual([s['id'] for s in chosen], ['cover', 'one', 'three'])
        only_cover = {'title': 'T', 'sections': [{'slides': [{'id': 'cover', 'type': 'cover'}]}]}
        chosen = picker.choose(only_cover)
        self.assertEqual(len(chosen), 3)
        self.assertEqual(chosen[1]['type'], 'points')

    def test_read_deck_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(KitError):
                picker.read_deck(root)
            (root / 'deck.json').write_text('{"title": "T"}', encoding='utf-8')
            with self.assertRaises(KitError) as caught:
                picker.read_deck(root)
            self.assertIn('sections', str(caught.exception))
            (root / 'deck.json').write_text('{"sections": []}', encoding='utf-8')
            with self.assertRaises(KitError) as caught:
                picker.read_deck(root)
            self.assertIn('title', str(caught.exception))

    def test_empty_styles_is_an_error_before_any_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proc = run_script('picker.py', '--title', 'A talk', '--styles',
                              '-o', root / 'out', cwd=root)
            self.assertEqual(proc.returncode, 2)
            self.assertIn('at least one style', proc.stderr.lower())
            self.assertFalse((root / 'out' / 'styles.png').exists())

    def test_temp_folder_removed_after_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stub = root / 'stub'
            (stub / 'playwright').mkdir(parents=True)
            (stub / 'playwright' / '__init__.py').write_text('raise ImportError("no")\n')
            tmpdir = root / 'tmp'
            tmpdir.mkdir()
            env = {'PYTHONPATH': str(stub), 'TMPDIR': str(tmpdir)}
            proc = run_script('picker.py', '--title', 'Draft talk', '--styles', 'bureau',
                              '--accent', '#0A6E5C', '-o', root / 'pick', cwd=root, env=env)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn('install playwright', proc.stderr.lower())
            self.assertEqual(list(tmpdir.glob('slides-kit-picker-*')), [])
            self.assertFalse((root / 'pick' / 'bureau.html').exists())


class ExportCliTests(unittest.TestCase):
    def test_conflicting_pdf_modes_exit_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = Path(tmp) / 'deck.html'
            html.write_text('<html></html>', encoding='utf-8')
            for args in (['--handout', '--notes'], ['--notes', '--pptx']):
                proc = run_script('export.py', html, *args, cwd=tmp)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertNotIn('Traceback', proc.stderr)

    def test_export_css_hides_controls_but_keeps_quiz_clock(self):
        self.assertIn('.tal', export.EXPORT_CSS)
        self.assertNotIn('.cd', export.EXPORT_CSS)
        self.assertIn('display:none', export.EXPORT_CSS)


if __name__ == '__main__':
    unittest.main()
