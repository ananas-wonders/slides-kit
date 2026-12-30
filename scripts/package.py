#!/usr/bin/env python3
"""Pack the kit as a skill, in two forms.

  slides-kit.skill       a zip with one folder and every file as it is
  slides-kit-upload.zip  for apps that take uploads in the browser: at most 100 files,
                         only plain text files and pictures, SKILL.md at the top


  python scripts/package.py [-o folder]

The same kit files always give the same file: entries are sorted and carry a fixed
time and permission. The package leaves out caches, system files, plan/, tests/,
docs/, hidden files and the README; every file SKILL.md names must be inside.
"""
import argparse
import base64
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import KitError, read_text, run  # noqa: E402

K = Path(__file__).resolve().parent.parent
LEAVE_OUT = {'.git', '.github', '__pycache__', 'out', 'shots', 'style-picker',
             'tests', 'docs', 'plan', 'node_modules', 'bundle'}
SKIP_NAMES = {'.DS_Store', 'Thumbs.db', 'desktop.ini'}
SKIP_SUFFIXES = {'.skill', '.pyc', '.pyo'}
PATH_LIKE = re.compile(r'(?<![\w/])((?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.'
                       r'(?:md|py|json|txt|js|css|html))')
# What browser apps accept (Gemini: https://support.google.com/gemini/answer/17094296).
UPLOAD_FILES = 100
UPLOAD_TYPES = {'.md', '.txt', '.py', '.js', '.css', '.json', '.png'}
TOP_LEVEL = ('LICENSE', 'SKILL.md', 'CHANGELOG.md', 'VERSION')


def check_skill():
    """Read SKILL.md, check its header rules, and return (name, text)."""
    text = read_text(K / 'SKILL.md', 'SKILL.md')
    head = re.match(r'---\r?\n(.*?)\r?\n---\r?\n', text, re.S)
    if not head:
        raise KitError('SKILL.md has no header.',
                       hint='Start the file with ---, the name and description lines, then ---.')
    block = head[1]
    name = re.search(r'^name:\s*(.+?)\s*$', block, re.M)
    if not name:
        raise KitError('The SKILL.md header has no name line.',
                       hint='Add a line like: name: slides-kit')
    clean = name[1].strip()
    if not re.fullmatch(r'[a-z0-9-]{1,64}', clean):
        raise KitError(f'SKILL.md name "{clean}" is not allowed.',
                       hint='Use 1 to 64 lowercase letters, digits or hyphens.')
    desc = re.search(r'^description:\s*(.+)$', block, re.M)
    if not desc:
        raise KitError('The SKILL.md header has no description line.',
                       hint='Add a one-line description under name.')
    if len(desc[1]) > 1024:
        raise KitError(f'The SKILL.md description is {len(desc[1])} characters; the limit is 1024.',
                       hint='Shorten the description line.')
    if '<' in desc[1]:
        raise KitError('The SKILL.md description must not contain a < character.',
                       hint='Write the sentence without angle brackets.')
    lines = text.count('\n') + (0 if text.endswith('\n') else 1)
    if lines >= 500:
        raise KitError(f'SKILL.md has {lines} lines; the limit is 500.',
                       hint='Move detail into reference files and leave a pointer.')
    return clean, text


def mentioned_files(skill_text):
    """Return the kit paths SKILL.md mentions, skipping example deck paths."""
    found = set()
    for match in PATH_LIKE.finditer(skill_text):
        token = match[1].rstrip('.')
        if token.startswith('my-deck/'):
            continue
        if token.split('/')[0] in ('scripts', 'checks', 'interview', 'reference',
                                   'engine', 'styles', 'schema', 'examples', 'docs'):
            found.add(token)
    for name in TOP_LEVEL:
        if re.search(r'(?<![\w./-])' + re.escape(name) + r'(?![\w./-])', skill_text):
            found.add(name)
    return sorted(found)


def packable_files():
    """Return sorted (relative POSIX name, path) pairs that belong in the package."""
    pairs = []
    for path in K.rglob('*'):
        if not path.is_file():
            continue
        rel = path.relative_to(K)
        parts = rel.parts
        if rel.as_posix() == 'README.md':
            continue
        if any(part.startswith('.') or part in LEAVE_OUT for part in parts):
            continue
        if path.name in SKIP_NAMES or path.name.startswith('._'):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        pairs.append((rel.as_posix(), path))
    pairs.sort(key=lambda item: item[0])
    return pairs


def check_package(name, skill_text, pairs):
    """Check licences and that every path SKILL.md mentions is in the package."""
    packed = {rel for rel, _ in pairs}
    missing = []
    for rel in mentioned_files(skill_text):
        if not (K / rel).exists():
            missing.append(f'SKILL.md mentions {rel}, but that file does not exist')
        elif rel not in packed:
            missing.append(f'SKILL.md mentions {rel}, but the package leaves it out')
    if 'LICENSE' not in packed or not (K / 'LICENSE').is_file():
        missing.append('The package needs LICENSE')
    licences = sorted(p.relative_to(K).as_posix() for p in K.rglob('*')
                      if p.is_file() and re.search(r'licen[cs]e', p.name, re.I)
                      and 'tests' not in p.relative_to(K).parts
                      and 'plan' not in p.relative_to(K).parts)
    for rel in licences:
        if rel not in packed:
            missing.append(f'The package lacks licence file {rel}')
    for folder in sorted((K / 'styles').glob('*/fonts')):
        if folder.is_dir() and not any(re.search(r'licen[cs]e', p.name, re.I)
                                       for p in folder.iterdir()):
            rel = folder.relative_to(K).as_posix()
            missing.append(f'The package needs a font licence in {rel}')
    if missing:
        raise KitError('The package check failed:\n  ' + '\n  '.join(missing),
                       hint='Fix SKILL.md, add the file to the kit, or update package.py.')
    return packed


def write_zip(out, name, pairs):
    """Write entries in sorted order with fixed times, modes and compression."""
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel, path in sorted(pairs):
            info = zipfile.ZipInfo(f'{name}/{rel}' if name else rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, path if isinstance(path, bytes) else path.read_bytes())


def upload_files(pairs):
    """Return {name: bytes} for the upload package: engine, styles and examples as text bundles.

    scripts/kit/unpack.py writes the bundled files back, byte for byte.
    """
    files, bundles, licences = {}, {}, []
    for rel, path in pairs:
        data, parts = path.read_bytes(), rel.split('/')
        if parts[0] in ('engine', 'styles', 'examples') or rel == 'LICENSE':
            name = f'style-{parts[1]}' if parts[0] == 'styles' and len(parts) > 2 else (
                'engine' if parts[0] == 'engine' else 'more')
            try:
                content = data.decode('utf-8')
            except UnicodeDecodeError:
                content = {'base64': base64.b64encode(data).decode('ascii')}
            bundles.setdefault(name, {})[rel] = content
            if re.search(r'licen[cs]e', path.name, re.I) and rel != 'LICENSE':
                licences.append(f'{rel}\n\n{content}')
        elif rel != 'VERSION':
            files[rel] = data
    for name, content in bundles.items():
        files[f'bundle/{name}.json'] = json.dumps(content, ensure_ascii=False).encode('utf-8')
    files['bundle/list.txt'] = ('\n'.join(sorted(bundles)) + '\n').encode('utf-8')
    files['bundle/version.txt'] = (K / 'VERSION').read_bytes()
    files['LICENSE.txt'] = (K / 'LICENSE').read_bytes()
    files['FONT-AND-ICON-LICENSES.txt'] = ('\n\n' + '=' * 78 + '\n\n').join(licences).encode('utf-8')
    return files


def check_upload(files):
    """Stop when a browser app would refuse the upload package."""
    wrong = [rel for rel in files if Path(rel).suffix.lower() not in UPLOAD_TYPES]
    if wrong or len(files) > UPLOAD_FILES:
        raise KitError(f'The upload package would be refused: {len(files)} files (limit '
                       f'{UPLOAD_FILES}); types not allowed: {", ".join(wrong) or "none"}.',
                       hint='Add the files to a bundle in upload_files().')


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('-o', '--out', default='.')
    a = a.parse_args()
    out_dir = Path(a.out)
    if not out_dir.exists():
        raise KitError(f'Output folder not found: {out_dir}',
                       hint='Create the folder first or pass another -o folder.')
    if not out_dir.is_dir():
        raise KitError(f'{out_dir} is a file, not a folder.', hint='Pass a folder as -o.')
    name, text = check_skill()
    pairs = packable_files()
    check_package(name, text, pairs)
    out = out_dir / f'{name}.skill'
    write_zip(out, name, pairs)
    print(f'{out} ({out.stat().st_size // 1024} KB, {len(pairs)} files)')
    files = upload_files(pairs)
    check_upload(files)
    upload = out_dir / f'{name}-upload.zip'
    write_zip(upload, '', files.items())
    print(f'{upload} ({upload.stat().st_size // 1024} KB, {len(files)} files)')


if __name__ == '__main__':
    run(main)
