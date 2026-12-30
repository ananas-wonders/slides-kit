#!/usr/bin/env python3
"""Build one offline HTML file from a deck folder.

  python scripts/build.py my-deck                     -> my-deck/out/my-deck-bureau.html + notes.md
  python scripts/build.py my-deck --style stage       -> same deck in another style
  python scripts/build.py my-deck --force             -> build even when deck.json has must findings
  python scripts/build.py my-deck --readable          -> keep the engine code as written (larger file)
  python scripts/build.py --new my-deck               -> make a small starter deck folder
  python scripts/build.py --extract finished.html -o recovered-deck   -> get the source back out

A deck folder holds deck.json, and if needed facts.json, brand.json, custom.js, custom.css and images/.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import KitError, run, write_text  # noqa: E402
from kit.fonts import font_css  # noqa: E402
from kit.images import inline_images  # noqa: E402
from kit.notes import fill, notes_md  # noqa: E402
from kit.page import (KIT, STYLES, VERSION, build as _page_build, refs_ok,  # noqa: E402
                      used_icons)
from kit.source import extract  # noqa: E402

__all__ = ['KIT', 'STYLES', 'VERSION', 'font_css', 'inline_images', 'used_icons',
           'refs_ok', 'fill', 'notes_md', 'build', 'extract']

_SOURCE_RE = re.compile(
    r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>', re.S)


def _deck_title(folder, deck):
    if isinstance(deck, dict):
        title = deck.get('title')
        return None if title is None else str(title)
    try:
        data = json.loads((Path(folder) / 'deck.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get('title') is None:
        return None
    return str(data['title'])


def _built_title(path):
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return None
    match = _SOURCE_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match[1])
    except ValueError:
        return None
    deck = data.get('deck') if isinstance(data, dict) else None
    if not isinstance(deck, dict) or deck.get('title') is None:
        return None
    return str(deck['title'])


def _target_path(folder, style, out, deck):
    if out:
        return Path(out)
    if not isinstance(deck, dict):
        try:
            deck = json.loads((Path(folder) / 'deck.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
    style_name = style or (deck.get('style') if isinstance(deck, dict)
                           and isinstance(deck.get('style'), str)
                           and deck.get('style') else 'bureau')
    return Path(folder) / 'out' / f'{Path(folder).resolve().name}-{style_name}.html'


def _inside(path, folder):
    return Path(folder).resolve() in Path(path).resolve().parents


def build(folder, style=None, out=None, deck=None, force=False, readable=False):
    """Build one deck, warning when the output file came from a different deck."""
    target = _target_path(folder, style, out, deck)
    # In the deck's own out folder a new title is just an edit; elsewhere it may be another deck.
    old_title = _built_title(target) if target and out and not _inside(target, folder) else None
    new_title = _deck_title(folder, deck)
    result = _page_build(folder, style=style, out=out, deck=deck,
                         force=force, readable=readable)
    if old_title is not None and new_title is not None and old_title != new_title:
        print(f'Warning: {target} was built from another deck ("{old_title}"). '
              'Building replaces it and notes.md.', file=sys.stderr)
    return result


STARTER = {
    'title': 'One small change',
    'subtitle': 'A two-minute talk to try on Monday',
    'minutes': 2,
    'sections': [
        {
            'title': 'The idea',
            'slides': [
                {
                    'id': 'cover',
                    'type': 'cover',
                    'notes': 'Good morning. In the next two minutes I want to show you one '
                             'small change that made our weekly meeting shorter and calmer. '
                             'It takes one rule, and anyone can try it on Monday. There is no '
                             'new software to install and nothing to buy. Just one rule in the '
                             'meeting.',
                },
                {
                    'id': 'idea',
                    'type': 'statement',
                    'text': 'One clear idea is easier to remember than five.',
                    'sub': 'Say it once, then show it.',
                    'notes': 'Most meetings try to carry too much at once. People leave with '
                             'five tasks and remember none of them. So we picked one thing, '
                             'made it visible from every seat, and stopped adding to it. '
                             'The room got quieter, and the decisions got clearer. When we '
                             'tried it, the first meeting ran eight minutes shorter. Nobody '
                             'had to speak faster; we simply stopped covering things that did '
                             'not need a decision.',
                },
            ],
        },
        {
            'title': 'Making it work',
            'slides': [
                {
                    'id': 'steps',
                    'type': 'steps',
                    'title': 'Three steps to try',
                    'items': [
                        {'when': 1, 'head': 'Pick one thing',
                         'text': 'Choose the task that wastes the most time.'},
                        {'when': 2, 'head': 'Make it visible',
                         'text': 'Put it where everyone can see it.'},
                        {'when': 3, 'head': 'Keep it small',
                         'text': 'Add nothing until the first thing works.'},
                    ],
                    'notes': 'First, pick the one task that costs the team the most time. '
                             'Second, make it visible, not hidden in a document. Third, keep '
                             'it small and resist adding more until it works. That is the '
                             'whole method, and it starts with one decision. Write the three '
                             'steps on one card and keep it beside the table. At the end, ask '
                             'one question: did this save us time today?',
                },
                {
                    'id': 'thanks',
                    'type': 'thanks',
                    'title': 'Thank you',
                    'text': 'Questions?',
                    'notes': 'Thank you. I am happy to take questions, and I will share the '
                             'short checklist with everyone this afternoon. If one idea from '
                             'these two minutes stays with you, let it be this one. Start with '
                             'one thing, keep it visible, and add nothing until it works.',
                },
            ],
        },
    ],
}


def create_starter(folder):
    """Make a small valid starter deck folder without overwriting anything."""
    path = Path(folder)
    if path.is_symlink():
        raise KitError(f'{path} is a link, not a plain folder.',
                       hint='Choose a new folder name for the starter deck.')
    if path.exists():
        if not path.is_dir():
            raise KitError(f'{path} is a file, not a folder.',
                           hint='Choose a new folder name for the starter deck.')
        if any(path.iterdir()):
            raise KitError(f'{path} already has something in it.',
                           hint='Choose a new folder name for the starter deck.')
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise KitError(f'Could not create folder {path}: {error.strerror or error}') from None
    deck_path = path / 'deck.json'
    write_text(deck_path, json.dumps(STARTER, ensure_ascii=False, indent=2) + '\n')
    print(f'Created {deck_path}')
    print(f'Build it with: python3 scripts/build.py "{path}"')


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck', nargs='?')
    a.add_argument('--style')
    a.add_argument('-o', '--out')
    a.add_argument('--extract', metavar='HTML')
    a.add_argument('--new', metavar='FOLDER')
    a.add_argument('--readable', action='store_true',
                   help='keep the engine code and styles as written (larger file)')
    a.add_argument('--force', action='store_true',
                   help='build broken slides anyway, or overwrite extract files '
                        '(old files are kept in before-extract)')
    a = a.parse_args()
    if a.new:
        if a.deck or a.extract:
            raise KitError('Use --new by itself.',
                           hint='For example: python3 scripts/build.py --new my-deck')
        create_starter(a.new)
    elif a.extract:
        if a.deck:
            raise KitError('Pass either a deck folder or --extract, not both.')
        extract(a.extract, a.out or 'recovered-deck', force=a.force)
    elif a.deck:
        p = build(a.deck, a.style, a.out, force=a.force, readable=a.readable)
        print(f'{p} ({p.stat().st_size // 1024} KB)')
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    run(main)
