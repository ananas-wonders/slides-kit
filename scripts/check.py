#!/usr/bin/env python3
"""Check a deck in one go: settings, words and numbers, build, play-through and pictures.

  python scripts/check.py my-deck                 full check
  python scripts/check.py my-deck --quick         only changed slides and slides sharing a fact
  python scripts/check.py my-deck --json          machine-readable report on stdout
  python scripts/check.py my-deck --json report.json

Exit code 0 when nothing must be fixed, 1 when a must finding exists, 2 on a setup error.
Without Chromium the text checks and build still run and the report says what was not checked.
"""
import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit import KIT  # noqa: E402
from kit.errors import KitError, need_folder, read_json, run  # noqa: E402
from kit.notes import open_md  # noqa: E402

REF_RE = re.compile(r'\{\{([\w-]+)\}\}')
STATE_NAME = '.last-checked.json'
STATE_VERSION = 2
IGNORE_DIRS = {'out', 'shots', 'style-picker', '__pycache__', '.git'}
# Fields that are private or not shown on a slide, so changing them alone needs no new pictures.
NO_SLIDE_FIELDS = {
    'lint_ok', 'open', 'qa', 'minutes', 'short_minutes', 'words_per_minute',
    'notes_style',
}


def _kit_version():
    try:
        return (KIT / 'VERSION').read_text(
            encoding='utf-8').strip()
    except OSError:
        return ''


# --- The one place that calls the other lanes' scripts. Keep adapters here. ---

def _schema(deck, facts):
    from kit.schema import validate
    return validate(deck, facts)


def _lint(folder):
    import lint as lint_mod
    return lint_mod.lint(folder)


def _build(folder, out=None, deck=None, style=None):
    import build as build_mod
    if deck is None:
        return build_mod.build(folder, style=style, out=out)
    return build_mod.build(folder, style=style, out=out, deck=deck)


async def _stages_in_one_browser(html, out_dir, only=None):
    import rehearse as rehearse_mod
    import shots as shots_mod
    from kit.browser import open_browser, open_deck, require_playwright
    require_playwright('Rehearsing a deck')
    async with open_browser() as browser:
        @asynccontextmanager
        async def borrowed_browser():
            yield browser

        def shared_deck(path, **options):
            options['browser'] = browser
            return open_deck(path, **options)

        old_browser = rehearse_mod.open_browser
        old_deck = shots_mod.open_deck
        rehearse_mod.open_browser = borrowed_browser
        shots_mod.open_deck = shared_deck
        try:
            return await asyncio.gather(
                rehearse_mod.rehearse(html, only=only),
                shots_mod.shoot(html, out_dir, only=only),
                return_exceptions=True)
        finally:
            rehearse_mod.open_browser = old_browser
            shots_mod.open_deck = old_deck


def _rehearse_and_shoot(html, out_dir, only=None):
    return asyncio.run(_stages_in_one_browser(html, out_dir, only))


def _sheets(files, out_dir):
    import shots as shots_mod
    try:
        return shots_mod.sheets(files, out_dir), None
    except KitError as error:
        if _pillow_error(error):
            return [], error
        raise
    except ImportError as error:
        return [], error


def _env_error(error):
    text = str(error).lower()
    return ('needs the playwright package' in text or 'chromium is not available' in text
            or 'needs the pil package' in text or 'needs the pillow package' in text
            or 'playwright install chromium' in text)


def _pillow_error(error):
    text = str(error).lower()
    return 'pillow' in text or 'pil.' in text or 'needs the pil package' in text


def _slide_labels(deck):
    """Map slide paths such as sections[0].slides[1] to the slide's id or engine id."""
    labels = {}
    if not isinstance(deck, dict):
        return labels
    index = 0
    for k, section in enumerate(deck.get('sections', []) or []):
        if not isinstance(section, dict):
            continue
        if k and deck.get('handover') is not False:
            index += 1
        slides = section.get('slides')
        if not isinstance(slides, list):
            continue
        for j, slide in enumerate(slides):
            if not isinstance(slide, dict):
                continue
            labels[f'sections[{k}].slides[{j}]'] = slide.get('id') or f's{index + 1}'
            index += 1
    backup = deck.get('backup')
    if isinstance(backup, list):
        for j, slide in enumerate(backup):
            if isinstance(slide, dict):
                labels[f'backup[{j}]'] = slide.get('id') or f's{index + 1}'
                index += 1
    return labels


def _slide_for_path(labels, path):
    if not path:
        return '-'
    for prefix, label in labels.items():
        if path == prefix or path.startswith(prefix + '.'):
            return label
    return '-'


def _normalize(findings, stage, deck=None):
    labels = _slide_labels(deck) if deck is not None else {}
    out = []
    for item in findings or []:
        if not isinstance(item, dict):
            continue
        slide = item.get('slide') or '-'
        path = item.get('path')
        if slide == '-' and path:
            slide = _slide_for_path(labels, path)
        entry = {
            'level': item.get('level', 'must'),
            'slide': slide,
            'problem': str(item.get('problem') or item.get('message') or item),
            'stage': stage,
        }
        if path:
            entry['path'] = path
        if item.get('fix'):
            entry['fix'] = item['fix']
        out.append(entry)
    return out


def _load_inputs(folder):
    folder = need_folder(folder, 'Deck folder')
    deck_path = folder / 'deck.json'
    deck = read_json(deck_path, 'Deck file')
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=deck_path)
    facts_path = folder / 'facts.json'
    facts = read_json(facts_path, 'Facts file') if facts_path.exists() else {}
    if not isinstance(facts, dict):
        raise KitError('The facts file must hold a JSON object.', where=facts_path)
    return folder, deck, facts


# --- Engine-shaped list of slides, including automatic section slides. ---

def engine_entries(deck):
    """Return (entries, main_count) in the order the engine puts them in the talk."""
    entries = []
    index = 0
    for k, section in enumerate(deck.get('sections', []) or []):
        if not isinstance(section, dict):
            continue
        if k and deck.get('handover') is not False:
            slide = {'type': 'section', 'title': section.get('title', ''),
                     'speaker': section.get('speaker', ''),
                     'notes': section.get('handover') or section.get('handover_line') or ''}
            entries.append({
                'key': f'auto:{k}', 'effective': f's{index + 1}', 'kind': 'auto',
                'slide': slide, 'section': section, 'section_index': k, 'index': index,
            })
            index += 1
        for slide in section.get('slides', []) or []:
            if not isinstance(slide, dict):
                continue
            effective = slide.get('id') or f's{index + 1}'
            entries.append({
                'key': effective, 'effective': effective, 'kind': 'slide',
                'slide': slide, 'section': section, 'section_index': k, 'index': index,
            })
            index += 1
    main_count = len(entries)
    for slide in deck.get('backup', []) or []:
        if not isinstance(slide, dict):
            continue
        effective = slide.get('id') or f's{index + 1}'
        entries.append({
            'key': effective, 'effective': effective, 'kind': 'backup',
            'slide': slide, 'section': None, 'section_index': -1, 'index': index,
        })
        index += 1
    return entries, main_count


def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()


def _display_fact(fact):
    if not isinstance(fact, dict):
        return None
    return (fact.get('show'), fact.get('value'))


def _refs_in(value):
    if isinstance(value, str):
        return set(REF_RE.findall(value))
    if isinstance(value, dict):
        refs = set()
        for key, item in value.items():
            if not str(key).startswith('x_'):
                refs |= _refs_in(item)
        return refs
    if isinstance(value, list):
        refs = set()
        for item in value:
            refs |= _refs_in(item)
        return refs
    return set()


def _skip_field(name):
    return name in NO_SLIDE_FIELDS or str(name).startswith('x_')


def _deck_fields(deck):
    return {str(key): _digest(value) for key, value in (deck or {}).items()
            if key not in ('sections', 'backup') and not _skip_field(key)}


def _facts_hashes(facts):
    out = {}
    if isinstance(facts, dict):
        for key, fact in facts.items():
            if not str(key).startswith('x_'):
                out[str(key)] = _digest(_display_fact(fact))
    return out


def _section_heads(deck):
    return [[_digest(section.get('title')), _digest(section.get('short'))]
            for section in deck.get('sections', []) or []
            if isinstance(section, dict)]


def _entry_content(entry, deck, facts):
    if entry['kind'] == 'auto':
        sec = entry['section'] or {}
        raw = json.dumps({
            'title': sec.get('title'), 'speaker': sec.get('speaker'),
            'handover': sec.get('handover_line') or sec.get('handover') or '',
        }, sort_keys=True, ensure_ascii=False)
    else:
        raw = json.dumps(entry['slide'], sort_keys=True, ensure_ascii=False)
    section = entry.get('section')
    raw_section = ''
    refs = _refs_in(entry['slide'])
    if isinstance(section, dict):
        meta = {k: v for k, v in section.items() if k != 'slides'}
        raw_section = json.dumps(meta, sort_keys=True, ensure_ascii=False)
        refs |= _refs_in(meta)
    values = []
    for ref in sorted(refs):
        fact = facts.get(ref) if isinstance(facts, dict) else None
        if isinstance(fact, dict):
            values.append([ref, fact.get('show'), fact.get('value')])
        else:
            values.append([ref, None, None])
    content = json.dumps({'slide': raw, 'section': raw_section, 'facts': values,
                          'section_index': entry['section_index'], 'index': entry['index']},
                         sort_keys=True, ensure_ascii=False)
    return content, sorted(refs)


def _entry_fingerprints(entries, deck, facts):
    out = {}
    for entry in entries:
        content, refs = _entry_content(entry, deck, facts)
        out[entry['key']] = {'kind': entry['kind'], 'content': _digest(content),
                             'refs': refs}
    return out


def _is_check_report(path):
    if path.suffix.lower() != '.json':
        return False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return (isinstance(data, dict) and data.get('mode') in ('full', 'quick')
            and isinstance(data.get('findings'), list) and 'slides_total' in data)


def _file_hashes(folder, ignore=()):
    ignored = {Path(path).resolve() for path in ignore if path}
    out = {}
    for item in folder.iterdir():
        name = item.name
        if name in ('deck.json', 'facts.json') or name.startswith('.') or name.endswith('.md'):
            continue
        files = ([item] if item.is_file() else
                 sorted(item.rglob('*')) if item.is_dir() and name not in IGNORE_DIRS else [])
        for path in files:
            if not path.is_file() or '__pycache__' in path.parts:
                continue
            if path.resolve() in ignored or _is_check_report(path):
                continue
            rel = path.relative_to(folder).as_posix()
            try:
                out[rel] = hashlib.sha1(path.read_bytes()).hexdigest()
            except OSError:
                continue
    return out


def _make_state(deck, facts, folder, style, ignore=()):
    entries, _ = engine_entries(deck)
    return {
        'version': STATE_VERSION,
        'kit': _kit_version(),
        'style': style,
        'files': _file_hashes(folder, ignore),
        'fields': _deck_fields(deck),
        'facts': _facts_hashes(facts),
        'sections': _section_heads(deck),
        'entries': _entry_fingerprints(entries, deck, facts),
    }


def _load_state(out_dir):
    path = out_dir / STATE_NAME
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get('version') != STATE_VERSION:
        if isinstance(data, dict) and data.get('version') == 1:
            try:
                path.unlink()
            except OSError:
                pass
        return None
    if not isinstance(data.get('entries'), dict) or not isinstance(data.get('files'), dict):
        return None
    return data


def _save_state(out_dir, deck, facts, folder, style, ignore=()):
    data = _make_state(deck, facts, folder, style, ignore)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / STATE_NAME).write_text(
        json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def _cover_keys(entries):
    keys = set()
    for entry in entries:
        if entry['kind'] != 'slide':
            continue
        slide = entry['slide']
        if slide.get('id') == 'cover' or slide.get('type') == 'cover':
            keys.add(entry['key'])
    if not keys:
        first = next((e for e in entries if e['kind'] == 'slide'), None)
        if first:
            keys.add(first['key'])
    return keys


def _changed_files(old, new):
    names = set(old or {}) | set(new or {})
    return sorted(name for name in names if (old or {}).get(name) != (new or {}).get(name))


def _files_note(names):
    if len(names) == 1:
        return f'The file {names[0]} changed, so every slide was checked.'
    shown = ', '.join(names[:5])
    if len(names) > 5:
        shown += f' and {len(names) - 5} more'
    return f'These files changed: {shown}, so every slide was checked.'


def _deck_refs(deck):
    return _refs_in({key: value for key, value in (deck or {}).items()
                     if key not in ('sections', 'backup') and not _skip_field(key)})


def _section_refs(deck):
    refs = set()
    for section in deck.get('sections', []) or []:
        if isinstance(section, dict):
            refs |= _refs_in({k: v for k, v in section.items() if k != 'slides'})
    return refs


def _fact_note(where, ids):
    shown = ', '.join('{{' + name + '}}' for name in sorted(ids))
    return f'The number {shown} used {where} changed, so every slide was checked.'


def _select_quick(state, deck, facts, folder, style, ignore=()):
    """Return (selected keys, entries by key, note)."""
    entries, _ = engine_entries(deck)
    new_map = {e['key']: e for e in entries}
    all_keys = set(new_map)
    if state.get('version') != STATE_VERSION:
        return all_keys, new_map, 'No earlier check in out/: checked every slide.'
    if state.get('style') != style:
        return all_keys, new_map, 'The style changed, so every slide was checked.'
    if state.get('kit') != _kit_version():
        return all_keys, new_map, 'The slides-kit version changed, so every slide was checked.'
    changed_files = _changed_files(state.get('files') or {},
                                   _file_hashes(folder, ignore))
    if changed_files:
        return all_keys, new_map, _files_note(changed_files)
    old_fields = state.get('fields') or {}
    new_fields = _deck_fields(deck)
    if old_fields != new_fields:
        names = sorted(set(old_fields) ^ set(new_fields) |
                       {name for name in new_fields
                        if old_fields.get(name) != new_fields[name]})
        return all_keys, new_map, (
            f"The deck changed ({', '.join(names[:5])}), so every slide was checked.")
    if state.get('sections') != _section_heads(deck):
        return all_keys, new_map, (
            'A section title or short name changed, so every slide was checked.')
    old_entries = state.get('entries') or {}
    new_fp = _entry_fingerprints(entries, deck, facts)
    selected = set()
    for entry in entries:
        key = entry['key']
        old = old_entries.get(key)
        if (old is None or old.get('kind') != entry['kind']
                or old.get('content') != new_fp[key]['content']):
            selected.add(key)
    old_facts = state.get('facts') or {}
    new_facts = _facts_hashes(facts)
    changed_facts = {name for name in set(old_facts) | set(new_facts)
                     if old_facts.get(name) != new_facts.get(name)}
    if changed_facts:
        outer = _deck_refs(deck) & changed_facts
        if outer:
            return all_keys, new_map, _fact_note('outside the slides', outer)
        in_sections = _section_refs(deck) & changed_facts
        if in_sections:
            return all_keys, new_map, _fact_note('in a section heading', in_sections)
        for entry in entries:
            if set(new_fp[entry['key']]['refs']) & changed_facts:
                selected.add(entry['key'])
    shared_facts = set()
    for key in selected:
        shared_facts |= set(new_fp.get(key, {}).get('refs') or [])
    if selected & _cover_keys(entries):
        shared_facts |= _refs_in({key: deck.get(key)
                                  for key in ('title', 'subtitle', 'event', 'names')})
    if shared_facts:
        for entry in entries:
            if set(new_fp[entry['key']]['refs']) & shared_facts:
                selected.add(entry['key'])
    selected &= all_keys
    if not selected:
        return selected, new_map, 'No slide changed since the last check in out.'
    unchanged = len(all_keys) - len(selected)
    return selected, new_map, (
        f'Only changed slides and slides sharing a fact were checked: '
        f'{len(selected)} of {len(all_keys)} slides; {unchanged} unchanged.')


# --- Quick rehearsal on a trimmed copy of the deck. ---

def _clear_pictures(folder):
    if folder.is_dir():
        for item in folder.glob('*.png'):
            if item.is_file():
                item.unlink()


def _slides_summary(info):
    if not isinstance(info, dict) or not info:
        return ''
    parts = []
    for key, value in info.items():
        if key == 'minutes':
            parts.append(f'about {value} minutes')
        else:
            parts.append(f'{value} {key}')
    return ', '.join(parts)


def check(folder_arg, quick=False, style=None, report=None):
    started = time.monotonic()
    folder, deck, facts = _load_inputs(folder_arg)
    style_used = style or deck.get('style', 'bureau')
    ignore = [report] if report else []
    findings = []
    not_checked = []
    checked_stages = ['settings', 'words and numbers']
    findings += _normalize(_schema(deck, facts), 'settings', deck)
    lint_findings, info = _lint(folder)
    findings += _normalize(lint_findings, 'words', deck)
    schema_must = [f for f in findings
                   if f['stage'] == 'settings' and f['level'] == 'must']
    out_dir = folder / 'out'
    state = _load_state(out_dir) if quick else None
    selected = None
    entries_map = None
    quick_note = ''
    if quick:
        if state:
            selected, entries_map, quick_note = _select_quick(
                state, deck, facts, folder, style_used, ignore)
        else:
            entries, _ = engine_entries(deck)
            entries_map = {e['key']: e for e in entries}
            selected = set(entries_map)
            quick_note = 'No earlier check in out/: checked every slide.'
        findings = [f for f in findings
                    if f['slide'] == '-' or f['slide'] in selected]
    else:
        entries, _ = engine_entries(deck)
        entries_map = {e['key']: e for e in entries}
        selected = set(entries_map)

    built = None
    build_failed = False
    try:
        built = _build(folder, style=style)
        checked_stages.append('build')
    except KitError as error:
        build_failed = True
        message = error.message if hasattr(error, 'message') else str(error)
        schema_count = re.match(r'^The deck has (\d+) problems? to fix first:', message)
        if (schema_must and schema_count
                and int(schema_count.group(1)) == len(schema_must)):
            present = {(item['slide'], item.get('path'), item['problem'])
                       for item in findings}
            for item in schema_must:
                marker = (item['slide'], item.get('path'), item['problem'])
                if marker not in present:
                    findings.append(item)
                    present.add(marker)
        else:
            findings.append({
                'level': 'must', 'slide': 'build', 'problem': message,
                'stage': 'build', **({'fix': error.hint} if getattr(error, 'hint', None) else {}),
            })
    if built is not None:
        out_dir = built.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    open_path = out_dir / 'open.md'
    open_path.write_text(open_md(deck, facts), encoding='utf-8')

    pictures_files, picture_sheets, pictures_dir = [], [], None
    if build_failed:
        not_checked.append(('play-through', 'The deck did not build.'))
        not_checked.append(('pictures', 'The deck did not build.'))
    elif quick and selected is not None and not selected:
        pass
    else:
        pictures_dir = out_dir / 'shots'
        _clear_pictures(pictures_dir)
        subset = bool(quick and selected is not None and selected != set(entries_map))
        only_ids = None
        if subset and not any(entries_map[key]['kind'] == 'auto' for key in selected):
            only_ids = sorted({entries_map[key]['effective'] for key in selected})
        try:
            raw, shot_result = _rehearse_and_shoot(built, pictures_dir, only_ids)
        except KitError as error:
            raw = shot_result = error
        env_blocked = None
        if isinstance(raw, Exception):
            if not isinstance(raw, KitError):
                raise raw
            if _env_error(raw):
                not_checked.append(('play-through', str(raw)))
                env_blocked = raw
            else:
                findings.append({
                    'level': 'must', 'slide': '-',
                    'problem': raw.message if hasattr(raw, 'message') else str(raw),
                    'stage': 'play-through',
                    **({'fix': raw.hint} if getattr(raw, 'hint', None) else {}),
                })
        else:
            findings += _normalize(raw, 'play-through', deck)
            checked_stages.append('play-through')
        if env_blocked is not None and not _pillow_error(env_blocked):
            message = str(env_blocked).replace('Rehearsing a deck', 'Taking pictures')
            not_checked.append(('pictures', message))
        elif isinstance(shot_result, Exception):
            if not isinstance(shot_result, KitError):
                raise shot_result
            if _env_error(shot_result):
                not_checked.append(('pictures', str(shot_result)))
            else:
                findings.append({
                    'level': 'must', 'slide': '-', 'problem': shot_result.message,
                    'stage': 'pictures',
                })
        else:
            pictures_files, _rows = shot_result
            checked_stages.append('pictures')
            picture_sheets, sheet_error = _sheets(pictures_files, pictures_dir)
            if sheet_error is not None:
                not_checked.append(('contact sheets', str(sheet_error)))
    if built is not None and not not_checked:
        _save_state(out_dir, deck, facts, folder, style_used, ignore)
    unique = []
    seen = set()
    for item in findings:
        marker = (item['level'], item['slide'], item['problem'], item.get('path'))
        if marker not in seen:
            seen.add(marker)
            unique.append(item)
    findings = sorted(unique, key=lambda f: f['level'] != 'must')
    picture_paths = [str(p) for p in list(picture_sheets) + list(pictures_files)]
    return {
        'folder': folder, 'deck': deck, 'facts': facts, 'style': style_used,
        'quick': quick, 'quick_note': quick_note, 'selected': selected or set(),
        'entries_map': entries_map or {}, 'findings': findings,
        'checked': checked_stages, 'not_checked': not_checked,
        'pictures': picture_paths, 'pictures_dir': str(pictures_dir) if pictures_dir else None,
        'sheets': [str(p) for p in picture_sheets],
        'build': str(built) if built else None,
        'notes_md': str(built.parent / 'notes.md') if built else None,
        'open_md': str(open_path), 'info': info,
        'seconds': round(time.monotonic() - started, 2),
    }


def _finding_text(item):
    place = f"[{item['slide']}]"
    if item.get('path'):
        place += f" ({item['path']})"
    line = f"  [{item['stage']}] {place} {item['problem']}"
    if item.get('fix'):
        line += f" Fix: {item['fix']}"
    return line


def render_report(result):
    findings = result['findings']
    must = [f for f in findings if f['level'] == 'must']
    should = [f for f in findings if f['level'] != 'must']
    mode = 'quick' if result['quick'] else 'full'
    lines = [f"Check ({mode}): {result['folder']}"]
    if result['quick'] and result['quick_note']:
        lines.append(result['quick_note'])
    lines.append(f'Must be fixed ({len(must)}):')
    for item in must:
        lines.append(_finding_text(item))
    lines.append(f"Should be looked at ({len(should)}):")
    for item in should:
        lines.append(_finding_text(item))
    lines.append(f"Pictures to look at ({len(result['pictures'])}):")
    for path in result['pictures']:
        lines.append(f'  {path}')
    if not result['pictures']:
        lines.append('  none')
    if result['not_checked']:
        lines.append('What was not checked:')
        for stage, reason in result['not_checked']:
            first = reason.splitlines()
            lines.append(f'  [{stage}] {first[0] if first else reason}')
            for extra in first[1:]:
                lines.append(f'    {extra}')
    lines.append('Checked: ' + ', '.join(result['checked']) + '.')
    summary = _slides_summary(result['info'])
    if summary:
        lines.append(summary)
    lines.append(f"Took {result['seconds']:.1f} seconds.")
    return '\n'.join(lines) + '\n'


def _payload(result):
    must = [f for f in result['findings'] if f['level'] == 'must']
    should = [f for f in result['findings'] if f['level'] != 'must']
    return {
        'deck': str(result['folder']),
        'mode': 'quick' if result['quick'] else 'full',
        'quick_note': result['quick_note'],
        'ok': not must,
        'findings': result['findings'],
        'must': must,
        'should': should,
        'checked': result['checked'],
        'not_checked': [{'stage': stage, 'reason': reason}
                        for stage, reason in result['not_checked']],
        'pictures': result['pictures'],
        'slides_dir': result['pictures_dir'],
        'slides_checked': sorted(result['selected']) if result['quick'] else None,
        'slides_total': len(result['entries_map']),
        'build': result['build'],
        'notes_md': result['notes_md'],
        'open_md': result['open_md'],
        'info': result['info'],
        'seconds': result['seconds'],
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('deck')
    parser.add_argument('--quick', action='store_true',
                        help='check only slides that changed or share a fact with them')
    parser.add_argument('--json', nargs='?', const='-', metavar='FILE',
                        help='write the report as JSON (stdout when no FILE)')
    parser.add_argument('--style', help='build with this style instead of the deck style')
    args = parser.parse_args()
    report = None if args.json in (None, '-') else args.json
    result = check(args.deck, quick=args.quick, style=args.style, report=report)
    payload = _payload(result)
    if args.json == '-':
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_report(result), end='')
        if args.json:
            path = Path(args.json)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    raise SystemExit(0 if payload['ok'] else 1)


if __name__ == '__main__':
    run(main)
