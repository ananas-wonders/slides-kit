#!/usr/bin/env python3
"""Check what is installed for slides-kit and what each missing part means.

  python scripts/doctor.py

Exit code 0 means a deck can be built with this Python. Missing optional parts
are listed with the exact install line for this Python.
"""
import argparse
import importlib.util
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
HOME = Path(__file__).resolve().parent.parent


def _install(*packages):
    return f'{shlex.quote(sys.executable)} -m pip install {" ".join(packages)}'


def _browser_install():
    return f'{shlex.quote(sys.executable)} -m playwright install chromium'


def _has(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _chromium():
    """Return (state, detail) where state is ok, missing or broken."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return 'no_playwright', ''
    from kit.browser import launch_choices
    first = None
    try:
        with sync_playwright() as playwright:
            for choice in launch_choices():
                try:
                    playwright.chromium.launch(**choice).close()
                    return 'ok', choice.get('executable_path') or choice.get('channel') or ''
                except Exception as caught:  # Playwright raises plain Exception here
                    first = first or caught
        raise first
    except Exception as error:
        detail = str(error).splitlines()[0] if str(error) else type(error).__name__
        lowered = detail.lower()
        if ('executable doesn' in lowered or 'not found' in lowered
                or 'does not exist' in lowered):
            return 'missing', detail
        return 'broken', detail


def probe():
    """Return a dict of what this Python has for the kit."""
    packages = {
        'playwright': _has('playwright'),
        'PIL': _has('PIL'),
        'pptx': _has('pptx'),
        'fontTools': _has('fontTools'),
        'brotli': _has('brotli'),
    }
    chromium = ('skipped', '')
    if packages['playwright']:
        chromium = _chromium()
    from kit import KIT
    from kit.browser import system_browser
    from kit.unpack import missing_parts
    return {
        'parts': missing_parts(),
        'kit': '' if KIT == HOME else str(KIT),
        'system_browser': system_browser(),
        'python': sys.version.split()[0],
        'executable': sys.executable,
        'packages': packages,
        'chromium': chromium,
    }


def lines(info):
    """Return (report lines, can_build)."""
    out = [f"Python {info['python']} at {info['executable']}"]
    if sys.version_info < (3, 9):
        out += ['', 'This Python is too old. slides-kit needs Python 3.9 or later.',
                'Install Python 3.9 or later, then run doctor.py again.']
        return out, False
    packages = info['packages']
    chromium_state, chromium_detail = info['chromium']
    if info.get('parts'):
        lost = [name[len('style-'):] for name in info['parts'] if name.startswith('style-')]
        out.append('This copy of slides-kit is not complete. Missing: '
                   + ', '.join(f'bundle/{name}.json' for name in info['parts']) + '. '
                   + (f"These styles do not work: {', '.join(lost)}. " if lost else 'Only the examples are affected. ')
                   + 'Upload the package again.')
    out.append('Can build a deck: yes' if sys.version_info >= (3, 9)
               else 'Can build a deck: no')
    out.append('')
    if info.get('kit'):
        out += [f"This kit folder cannot be written, so styles/, engine/ and examples/ are in {info['kit']}", '']
    out.append('Installed:')
    for label, key in (('Playwright', 'playwright'), ('Pillow', 'PIL'),
                       ('python-pptx', 'pptx'), ('fontTools', 'fontTools'),
                       ('brotli', 'brotli')):
        if packages.get(key):
            out.append(f'  {label}')
    out.append(f"  Chromium{f' ({chromium_detail}, already on this computer)' if chromium_detail else ''}"
               if chromium_state == 'ok' else '  Chromium: no')
    missing = []
    if not packages.get('playwright') or chromium_state == 'no_playwright':
        missing += [
            'No Playwright: you can build and present, and check the words and numbers, '
            'and preview live with watch.py; rehearsing, taking pictures, export and '
            'the style picker need it.',
            'Install it for this Python:',
            f'  {_install("playwright")}',
        ]
        missing += ([f"No browser download is needed: {info['system_browser']} is already here."]
                    if info.get('system_browser')
                    else ['Then install Chromium:', f'  {_browser_install()}'])
    elif chromium_state == 'missing':
        missing += [
            'No Chromium: you can build and present, and preview live with watch.py; '
            'rehearsing, taking pictures, export and the style picker need it.',
            'Install it for this Python:',
            f'  {_browser_install()}',
        ]
    elif chromium_state == 'broken':
        missing += [
            f'Chromium does not start: {chromium_detail}',
            'Try installing it again for this Python:',
            f'  {_browser_install()}',
        ]
    if not packages.get('PIL'):
        missing += [
            'No Pillow: you can build and present, but not rehearse or take pictures. '
            'Export and the style picker need it too.',
            'Install it for this Python:',
            f'  {_install("Pillow")}',
        ]
    if not packages.get('pptx'):
        missing += [
            'No python-pptx: you can build, present, rehearse and export PDF or PNG, '
            'but not PowerPoint.',
            'Install it for this Python:',
            f'  {_install("python-pptx")}',
        ]
    missing_fonts = [name for name in ('fontTools', 'brotli') if not packages.get(name)]
    if missing_fonts:
        out.append('')
        out.append('No ' + ' and '.join(missing_fonts)
                   + ': you can build and present; decks are larger because fonts are '
                   'embedded whole.')
        out.append('Optional, to make files smaller:')
        out.append(f'  {_install(*[n.lower() for n in missing_fonts])}')
    if missing:
        out.append('')
        out.append('What is missing:')
        out += ['  ' + line for line in missing]
        out.append('')
        out.append('Build, present and live preview with watch.py still work. Some '
                   'export formats and the style picker need the parts listed above.')
    elif missing_fonts:
        out.append('')
        out.append('Everything needed to build, present, preview, rehearse, take '
                   'pictures, export and use the style picker is installed; the optional '
                   'font tools above are missing, so files are larger.')
    else:
        out.append('')
        out.append('Everything is installed: you can build, present, preview, rehearse, '
                   'take pictures, export every format and use the style picker.')
    return out, True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args(argv)
    report, can_build = lines(probe())
    print('\n'.join(report))
    if can_build:
        print('\nNext: before you write the deck, show the person interview/styles.png, ask which '
              'style they want, and wait for the answer.')
    return 0 if can_build else 1


if __name__ == '__main__':
    raise SystemExit(main())
