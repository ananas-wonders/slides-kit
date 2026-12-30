"""Plain-English errors for the slides-kit commands."""
import importlib
import json
import re
import sys
from pathlib import Path

_CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f]')


class KitError(Exception):
    """A problem to show the person in plain English, with exit code 2."""

    def __init__(self, message, where=None, hint=None):
        self.message = message
        self.where = where
        self.hint = hint
        super().__init__(message)

    def __str__(self):
        text = f'{self.where}: {self.message}' if self.where else self.message
        return f'{text}\n{self.hint}' if self.hint else text


def run(main):
    """Run a command, print a KitError cleanly, and exit with code 2."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass
    try:
        main()
    except KitError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)


def need_file(path, label='File'):
    "Return path as a Path, or stop when it is missing or not a file."""
    path = Path(path)
    if not path.exists():
        raise KitError(f'{label} not found: {path}')
    if not path.is_file():
        raise KitError(f'{path} is a folder, not a file.')
    return path


def need_folder(path, label='Folder'):
    """Return path as a Path, or stop when it is missing or not a folder."""
    path = Path(path)
    if not path.exists():
        raise KitError(f'{label} not found: {path}')
    if not path.is_dir():
        raise KitError(f'{path} is a file, not a folder.',
                       hint='Pass the folder that holds deck.json.')
    return path


def read_text(path, label='File'):
    """Read a UTF-8 text file, or stop with a clear message."""
    path = need_file(path, label)
    try:
        return path.read_text(encoding='utf-8')
    except OSError as error:
        raise KitError(f'Could not read {path}: {error.strerror or error}') from None


def write_text(path, text, exclusive=False):
    """Write UTF-8 text with \n line endings, never through a symbolic link."""
    path = Path(path)
    if path.is_symlink():
        raise KitError(f'Refusing to write through a link: {path}',
                       hint='Remove the link or choose another file name.')
    mode = 'x' if exclusive else 'w'
    try:
        with open(path, mode, encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    except FileExistsError:
        raise KitError(f'{path} already exists.') from None
    except OSError as error:
        raise KitError(f'Could not write {path}: {error.strerror or error}') from None


def display(value):
    """Return text safe to print: control characters become question marks."""
    return _CONTROL.sub('?', str(value))


def is_inside(path, folder):
    """True when path would land inside folder, also on Windows drives."""
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
    except ValueError:
        return False
    return True


def parse_json(text, where=None):
    """Parse JSON and report the line and column when it is broken."""
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise KitError(
            f'Invalid JSON at line {error.lineno}, column {error.colno}: {error.msg}',
            where=where,
        ) from None


def read_json(path, label='File'):
    """Read and parse a JSON file, with clear messages for every failure."""
    path = need_file(path, label)
    return parse_json(read_text(path, label), where=path)


def require(module, package, purpose):
    """Import a package a command needs, or tell the person how to install it."""
    try:
        return importlib.import_module(module)
    except ImportError:
        raise KitError(
            f'{purpose} needs the {package} package.',
            hint=f'Install it for this Python:\n  {sys.executable} -m pip install {package}',
        ) from None
