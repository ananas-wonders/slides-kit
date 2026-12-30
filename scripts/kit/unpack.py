"""Find the kit folder, and unpack the upload package the first time it is used.

Some apps accept only about 100 files and only text files. The upload package made by
package.py therefore keeps engine, styles and examples inside bundle/*.json. The first
command writes them out as normal files, without internet: next to SKILL.md, or into
the temporary folder when that place cannot be written.
"""
import base64
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

HOME = Path(__file__).resolve().parents[2]


def _version(folder):
    try:
        return (folder / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        return None


def _put(path, data):
    """Write one file in one step, so that two commands at once never see half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=str(path.parent), prefix='.unpack-')
    try:
        with os.fdopen(handle, 'wb') as out:
            out.write(data)
        os.chmod(name, 0o644)
        os.replace(name, str(path))
    except BaseException:
        os.unlink(name)
        raise


def _shows(name):
    """Return one file that is there once the bundle with this name is unpacked."""
    if name.startswith('style-'):
        return 'styles/{}/style.css'.format(name[len('style-'):])
    return 'engine/words.json' if name == 'engine' else 'LICENSE'


def missing_parts(home=HOME):
    """Return the names of bundles that belong to this package but did not arrive."""
    bundle = home / 'bundle'
    try:
        names = (bundle / 'list.txt').read_text(encoding='utf-8').split()
    except OSError:
        return []
    return [name for name in names if not (bundle / (name + '.json')).is_file()
            and not (home / _shows(name)).is_file()]


def unpack(bundle, target):
    """Write every bundled file under target; VERSION comes last and marks it complete."""
    for part in sorted(bundle.glob('*.json')):
        try:
            files = json.loads(part.read_text(encoding='utf-8'))
        except ValueError:
            raise SystemExit('This copy of slides-kit is damaged: bundle/{} cannot be read.\n'
                             'Upload the package again.'.format(part.name))
        for rel, content in files.items():
            _put(target / rel, base64.b64decode(content['base64']) if isinstance(content, dict)
                 else content.encode('utf-8'))
    _put(target / 'VERSION', (bundle / 'version.txt').read_bytes())


def _ready(folder, bundle, wanted):
    return _version(folder) == wanted and all(
        (folder / _shows(part.stem)).is_file() for part in bundle.glob('*.json'))


def kit_folder(home=HOME):
    """Return the folder that holds engine/, styles/ and VERSION as normal files."""
    bundle = home / 'bundle'
    if not (bundle / 'version.txt').is_file():
        if (home / 'VERSION').is_file():
            return home
        raise SystemExit('This copy of slides-kit is not complete: the folder bundle/ did not '
                         'arrive.\nUpload the package again.')
    if 'engine' in missing_parts(home):
        raise SystemExit('This copy of slides-kit is not complete. Missing: {}.\n'
                         'Upload the package again.'.format(', '.join(
                             'bundle/{}.json'.format(name) for name in missing_parts(home))))
    wanted = (bundle / 'version.txt').read_text(encoding='utf-8').strip()
    if _ready(home, bundle, wanted):
        return home
    try:
        unpack(bundle, home)
        return home
    except OSError:
        pass
    mark = hashlib.sha256()
    for part in sorted(bundle.iterdir()):
        mark.update(part.read_bytes())
    user = os.getuid() if hasattr(os, 'getuid') else 'user'
    other = Path(tempfile.gettempdir()) / 'slides-kit-{}-{}'.format(user, mark.hexdigest()[:12])
    try:
        other.mkdir(mode=0o700, exist_ok=True)
        if other.is_symlink() or (user != 'user' and other.stat().st_uid != user):
            raise OSError('not our folder')
    except OSError:
        other = Path(tempfile.mkdtemp(prefix='slides-kit-'))
    if not _ready(other, bundle, wanted):
        for folder in ('scripts', 'schema'):
            shutil.copytree(str(home / folder), str(other / folder), dirs_exist_ok=True,
                            copy_function=shutil.copyfile,
                            ignore=shutil.ignore_patterns('__pycache__'))
        unpack(bundle, other)
    return other
