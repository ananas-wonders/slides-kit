#!/usr/bin/env python3
"""List what changed between two versions of a deck, for the person who approves it.

  python scripts/changes.py old-deck new-deck
  python scripts/changes.py old.html new.html --md
  python scripts/changes.py old-deck new-deck --html review.html

Each version can be a deck folder or a finished HTML file. The HTML report puts the
old and new picture of each changed slide side by side when Chromium is available.
"""
import argparse
import asyncio
import base64
import hashlib
import html
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import (KitError, need_file, parse_json, read_json, read_text,  # noqa: E402
                        run)
from kit.notes import fill, shown_facts, talk_minutes  # noqa: E402

SOURCE_RE = re.compile(
    r'<script type="application/json" id="deck-source">(.*?)</script>', re.S)
TEXT_SKIP = {
    'id', 'type', 'art', 'part', 'class', 'pace', 'lint_ok', 'icon', 'image',
    'image_fit', 'image_alt', 'highlight', 'sideways', 'x', 'y', 'min', 'max',
    'start', 'end', 'step', 'decimals', 'ticks', 'seconds', 'example', 'answer',
}
LABELS = {
    'title': 'Title', 'question': 'Question', 'text': 'Text', 'sub': 'Subtitle',
    'verdict': 'Verdict', 'caption': 'Caption', 'say': 'Sentence',
    'notes': 'Speaker notes', 'source': 'Source line', 'head': 'Heading',
    'unit': 'Unit', 'value': 'Value', 'why': 'Why', 'items': 'Item',
    'options': 'Option', 'a': 'Side A', 'b': 'Side B', 'data': 'Bar',
    'series': 'Line', 'label': 'Label', 'rows': 'Row', 'who': 'Who',
    'role': 'Role', 'code': 'Code', 'texts': 'Text', 'html': 'Custom HTML',
    'q': 'Question', 'names': 'Names', 'event': 'Event', 'subtitle': 'Subtitle',
    'style': 'Style', 'lang': 'Language', 'dir': 'Direction', 'locale': 'Locale',
    'minutes': 'Minutes target', 'accent': 'Accent', 'accent_text': 'Accent text',
    'handover': 'Handover title slides', 'words': 'Translated words', 'qa': 'Q&A',
    'open': 'Open points', 'speaker': 'Speaker', 'short': 'Short name',
    'handover_line': 'Handover line',
}


def _key(slide, index, prefix):
    if isinstance(slide, dict) and slide.get('id'):
        return str(slide['id'])
    return f'{prefix}:{index}'


def _entries(deck, facts=None):
    main, backup = [], []
    number = 0
    for k, section in enumerate(deck.get('sections', []) or []):
        if not isinstance(section, dict):
            continue
        for slide in section.get('slides', []) or []:
            if not isinstance(slide, dict):
                continue
            number += 1
            main.append({
                'key': _key(slide, number, 'main'), 'slide': slide, 'section': section,
                'section_index': k, 'number': number,
                'where': 'slide', 'title': _title(slide, deck, facts),
            })
    for i, slide in enumerate(deck.get('backup', []) or []):
        if not isinstance(slide, dict):
            continue
        backup.append({
            'key': _key(slide, i + 1, 'backup'), 'slide': slide, 'section': None,
            'section_index': -1, 'number': None, 'where': 'backup',
            'title': _title(slide, deck, facts),
        })
    return main, backup


def _title(slide, deck, facts=None):
    raw = (slide.get('title') or slide.get('question') or slide.get('text')
           or slide.get('say') or deck.get('title') or '')
    return fill(str(raw), facts or {}).replace('\n', ' ') if facts is not None else str(raw)


def _flat(value, facts, path='', out=None, skip=TEXT_SKIP):
    out = {} if out is None else out
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).startswith('x_') or key in skip:
                continue
            _flat(item, facts, f'{path}.{key}' if path else key, out, skip)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _flat(item, facts, f'{path}[{i}]', out, skip)
    elif isinstance(value, str):
        out[path] = fill(value, facts).replace('\n', ' ').strip()
    elif isinstance(value, bool) or value is None:
        return out
    elif isinstance(value, (int, float)):
        out[path] = str(value)
    return out


def _slide_text(slide, facts, deck):
    out = _flat(slide, facts)
    if slide.get('type') == 'quiz' and isinstance(slide.get('answer'), int):
        letters = 'أبجد' if str(deck.get('lang', '')).lower().startswith('ar') else 'ABCD'
        i = slide['answer']
        out['answer'] = letters[i] if 0 <= i < len(letters) else str(i)
    return out


def _human(path):
    parts = []
    for name, index in re.findall(r'([A-Za-z_][\w-]*)(?:\[(\d+)\])?', path):
        label = LABELS.get(name, name.replace('_', ' ').capitalize())
        parts.append(f'{label} {int(index) + 1}' if index != '' else label)
    return ' '.join(parts) if parts else path


def _label(entry, its_section):
    where = entry['where']
    if where == 'backup':
        return 'backup slide'
    sec = its_section.get('title', '') if isinstance(its_section, dict) else ''
    return f"slide {entry['number']}" + (f' in section "{sec}"' if sec else '')


def _load(path):
    path = Path(path)
    if not path.exists():
        raise KitError(f'Old or new deck not found: {path}')
    if path.is_dir():
        deck_path = path / 'deck.json'
        deck = read_json(deck_path, 'Deck file')
        facts_path = path / 'facts.json'
        facts = read_json(facts_path, 'Facts file') if facts_path.exists() else {}
        custom_js = read_text(path / 'custom.js', 'Custom file') if (path / 'custom.js').exists() else ''
        custom_css = read_text(path / 'custom.css', 'Custom file') if (path / 'custom.css').exists() else ''
        images = _image_hashes(path / 'images')
        kind = 'folder'
    else:
        need_file(path, 'Deck file')
        text = read_text(path, 'Deck file')
        match = SOURCE_RE.search(text)
        if not match:
            raise KitError(
                'This file was not made with slides-kit, or its source was removed.',
                where=path)
        data = parse_json(match[1], where=path)
        if not isinstance(data, dict) or not {'deck', 'facts'} <= set(data):
            raise KitError('The deck source in this file is incomplete.', where=path)
        deck, facts = data['deck'], data['facts']
        custom_js = data.get('custom_js') or ''
        custom_css = data.get('custom_css') or ''
        images = {}
        kind = 'html'
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=path)
    if not isinstance(facts, dict):
        raise KitError('The facts file must hold a JSON object.', where=path)
    return {
        'path': path, 'kind': kind, 'deck': deck, 'facts': facts,
        'custom_js': custom_js, 'custom_css': custom_css, 'images': images,
    }


def _image_hashes(folder):
    if not folder.is_dir():
        return {}
    out = {}
    for item in sorted(folder.rglob('*')):
        if item.is_file():
            out[item.relative_to(folder).as_posix()] = hashlib.sha1(
                item.read_bytes()).hexdigest()
    return out


def _compare_text(old_map, new_map):
    fields = []
    keys = list(old_map.keys()) + [k for k in new_map.keys() if k not in old_map]
    for key in keys:
        before = old_map.get(key)
        after = new_map.get(key)
        if before == after:
            continue
        fields.append({'path': key, 'label': _human(key),
                       'before': before or '', 'after': after or ''})
    return fields


def _refs(value):
    if isinstance(value, str):
        return set(re.findall(r'\{\{([\w-]+)\}\}', value))
    if isinstance(value, dict):
        refs = set()
        for key, item in value.items():
            if not str(key).startswith('x_'):
                refs |= _refs(item)
        return refs
    if isinstance(value, list):
        refs = set()
        for item in value:
            refs |= _refs(item)
        return refs
    return set()


def _facts_used(deck):
    return _refs(deck)


def _display_fact(fact):
    if not isinstance(fact, dict):
        return ''
    value = fact.get('show')
    if value is None:
        value = fact.get('value')
    return '' if value is None else str(value)


def _fact_source(fact):
    return fact.get('source', '') if isinstance(fact, dict) else ''


def _open_summary(item):
    bits = [f'"{item["text"]}"']
    if item.get('guess'):
        bits.append(f'(guess: {item["guess"]})')
    if item.get('slide'):
        bits.append(f'(slide: {item["slide"]})')
    return ' '.join(bits)


def _pair_text(old_items, new_items):
    """Match entries by their text, not by position."""
    remaining = list(old_items)
    pairs, added = [], []
    for item in new_items:
        found = None
        for index, old in enumerate(remaining):
            if old['text'] == item['text']:
                found = index
                break
        if found is None:
            added.append(item)
        else:
            pairs.append((remaining.pop(found), item))
    return pairs, remaining, added


def _qa_items(deck, facts):
    out = []
    for item in deck.get('qa') or []:
        if not isinstance(item, dict):
            continue
        out.append({
            'text': fill(str(item.get('q', '')), facts).strip(),
            'answer': fill(str(item.get('a', '')), facts).strip(),
        })
    return out


def _open_items(deck, facts):
    out = []
    for item in deck.get('open') or []:
        if isinstance(item, str):
            raw = {'text': item}
        elif isinstance(item, dict):
            raw = item
        else:
            continue
        out.append({
            'text': fill(str(raw.get('text', '')), facts).strip(),
            'guess': fill(str(raw.get('guess', '')), facts).strip(),
            'slide': fill(str(raw.get('slide', '')), facts).strip(),
        })
    return out


def _diff_by_text(old_items, new_items, fields):
    pairs, removed, added = _pair_text(old_items, new_items)
    changed = []
    for old, new in pairs:
        diffs = [{'name': name, 'before': old.get(name, ''),
                  'after': new.get(name, '')}
                 for name in fields if old.get(name, '') != new.get(name, '')]
        if diffs:
            changed.append({'text': new['text'], 'fields': diffs})
    return added, removed, changed


def _diff_facts(old_facts, new_facts, old_deck, new_deck):
    used_old, used_new = _facts_used(old_deck), _facts_used(new_deck)
    changed, added, removed = [], [], []
    keys = list(old_facts.keys()) + [k for k in new_facts if k not in old_facts]
    for key in keys:
        if str(key).startswith('x_'):
            continue
        old_fact, new_fact = old_facts.get(key), new_facts.get(key)
        if old_fact is None:
            if key in used_new:
                added.append({'id': key, 'value': _display_fact(new_fact),
                              'source': _fact_source(new_fact)})
            continue
        if new_fact is None:
            if key in used_old:
                removed.append({'id': key, 'value': _display_fact(old_fact),
                                'source': _fact_source(old_fact)})
            continue
        old_v, new_v = _display_fact(old_fact), _display_fact(new_fact)
        old_s = old_fact.get('source', '') if isinstance(old_fact, dict) else ''
        new_s = new_fact.get('source', '') if isinstance(new_fact, dict) else ''
        old_st = old_fact.get('status', '') if isinstance(old_fact, dict) else ''
        new_st = new_fact.get('status', '') if isinstance(new_fact, dict) else ''
        if old_v != new_v or old_s != new_s or old_st != new_st:
            changed.append({
                'id': key, 'before': old_v, 'after': new_v,
                'source_before': old_s, 'source_after': new_s,
                'status_before': old_st, 'status_after': new_st,
            })
    return changed, added, removed


def _diff_sections(old_deck, new_deck, old_facts, new_facts):
    old_secs = old_deck.get('sections', []) or []
    new_secs = new_deck.get('sections', []) or []
    out = []
    for i in range(max(len(old_secs), len(new_secs))):
        old_sec = old_secs[i] if i < len(old_secs) else {}
        new_sec = new_secs[i] if i < len(new_secs) else {}
        old_map = _flat(old_sec, old_facts, skip={'slides'})
        new_map = _flat(new_sec, new_facts, skip={'slides'})
        fields = _compare_text(old_map, new_map)
        if fields:
            out.append({'index': i + 1, 'title': new_sec.get('title') or old_sec.get('title') or '',
                        'fields': fields})
    return out


def diff(old, new):
    old_deck, new_deck = old['deck'], new['deck']
    old_facts = shown_facts(old['facts'], old['deck'])
    new_facts = shown_facts(new['facts'], new['deck'])
    old_main, old_backup = _entries(old_deck, old_facts)
    new_main, new_backup = _entries(new_deck, new_facts)
    result = {
        'old': old, 'new': new,
        'deck_fields': [], 'sections': [], 'added': [], 'removed': [],
        'moved': [], 'changed': [], 'facts': [], 'facts_added': [],
        'facts_removed': [], 'other': [], 'pictures': [],
        'qa_added': [], 'qa_removed': [], 'qa_changed': [],
        'open_added': [], 'open_removed': [], 'open_changed': [],
        'time': {
            'old': talk_minutes(old_deck, old_facts),
            'new': talk_minutes(new_deck, new_facts),
            'old_target': old_deck.get('minutes'),
            'new_target': new_deck.get('minutes'),
            'old_slides': len(old_main),
            'new_slides': len(new_main),
        },
    }
    deck_skip = {'sections', 'backup', 'qa', 'open'}
    old_deck_map = _flat({k: v for k, v in old_deck.items() if k not in deck_skip},
                         old_facts)
    new_deck_map = _flat({k: v for k, v in new_deck.items() if k not in deck_skip},
                         new_facts)
    result['deck_fields'] = _compare_text(old_deck_map, new_deck_map)
    result['sections'] = _diff_sections(old_deck, new_deck, old_facts, new_facts)
    old_qa, new_qa = _qa_items(old_deck, old_facts), _qa_items(new_deck, new_facts)
    (result['qa_added'], result['qa_removed'],
     result['qa_changed']) = _diff_by_text(old_qa, new_qa, ['answer'])
    old_open, new_open = (_open_items(old_deck, old_facts),
                          _open_items(new_deck, new_facts))
    (result['open_added'], result['open_removed'],
     result['open_changed']) = _diff_by_text(old_open, new_open,
                                             ['guess', 'slide'])

    old_map = {e['key']: e for e in old_main + old_backup}
    new_map = {e['key']: e for e in new_main + new_backup}
    for entry in new_main + new_backup:
        key = entry['key']
        if key not in old_map:
            result['added'].append(entry)
            result['pictures'].append({'key': key, 'title': entry['title'],
                                       'label': _label(entry, entry['section']),
                                       'status': 'added'})
    for entry in old_main + old_backup:
        key = entry['key']
        if key not in new_map:
            result['removed'].append(entry)
            result['pictures'].append({'key': key, 'title': entry['title'],
                                       'label': _label(entry, entry['section']),
                                       'status': 'removed'})
    for entry in new_main:
        key = entry['key']
        old_entry = old_map.get(key)
        if not old_entry or old_entry['where'] != 'slide':
            continue
        old_num = old_entry['number']
        new_num = entry['number']
        moved_sec = old_entry['section_index'] != entry['section_index']
        if old_num != new_num or moved_sec:
            result['moved'].append({
                'key': key, 'title': entry['title'],
                'old_number': old_num, 'new_number': new_num,
                'old_section': (old_entry['section'] or {}).get('title', ''),
                'new_section': (entry['section'] or {}).get('title', ''),
            })
    for entry in new_main + new_backup:
        key = entry['key']
        old_entry = old_map.get(key)
        if not old_entry or old_entry['where'] != entry['where']:
            continue
        before = _slide_text(old_entry['slide'], old_facts, old_deck)
        after = _slide_text(entry['slide'], new_facts, new_deck)
        fields = _compare_text(before, after)
        if old_entry['slide'].get('type') != entry['slide'].get('type'):
            fields.insert(0, {
                'path': 'type', 'label': 'Slide type',
                'before': str(old_entry['slide'].get('type', '')),
                'after': str(entry['slide'].get('type', '')),
            })
        if fields:
            changed = {
                'key': key, 'title': entry['title'],
                'number': entry['number'], 'where': entry['where'],
                'section': (entry['section'] or {}).get('title', '')
                if entry['where'] == 'slide' else '',
                'fields': fields,
            }
            result['changed'].append(changed)
            result['pictures'].append({
                'key': key, 'title': entry['title'],
                'label': _label(entry, entry['section']), 'status': 'changed',
            })
    changed_facts, added_facts, removed_facts = _diff_facts(
        old_facts, new_facts, old_deck, new_deck)
    result['facts'] = changed_facts
    result['facts_added'] = added_facts
    result['facts_removed'] = removed_facts
    changed_fact_ids = {item['id'] for item in changed_facts}
    if changed_fact_ids:
        for entry in new_main + new_backup:
            refs = _refs(entry['slide'])
            if refs & changed_fact_ids and not any(
                    p['key'] == entry['key'] for p in result['pictures']):
                result['pictures'].append({
                    'key': entry['key'], 'title': entry['title'],
                    'label': _label(entry, entry['section']), 'status': 'changed',
                })
    if old['custom_js'] != new['custom_js']:
        result['other'].append('Custom JavaScript (custom.js) changed.')
    if old['custom_css'] != new['custom_css']:
        result['other'].append('Custom styles (custom.css) changed.')
    if old['kind'] == 'folder' and new['kind'] == 'folder' and old['images'] != new['images']:
        result['other'].append('Image files in the deck folder changed.')
    return result


def _has_changes(result):
    return any(result[k] for k in (
        'deck_fields', 'sections', 'added', 'removed', 'moved', 'changed',
        'facts', 'facts_added', 'facts_removed', 'other',
        'qa_added', 'qa_removed', 'qa_changed',
        'open_added', 'open_removed', 'open_changed')) or (
        round(result['time']['old'], 1) != round(result['time']['new'], 1)
        or result['time']['old_target'] != result['time']['new_target'])


def _time_line(result):
    t = result['time']
    old_m, new_m = round(t['old'], 1), round(t['new'], 1)
    targets = []
    if t['old_target'] != t['new_target']:
        if t['old_target']:
            targets.append(f"old target {t['old_target']} minutes")
        if t['new_target']:
            targets.append(f"new target {t['new_target']} minutes")
    else:
        if t['new_target']:
            targets.append(f"target {t['new_target']} minutes")
    tail = f" ({', '.join(targets)})" if targets else ''
    if old_m == new_m:
        return f'Time of the talk: about {new_m:.1f} minutes (unchanged){tail}.'
    return f'Time of the talk: about {old_m:.1f} minutes -> about {new_m:.1f} minutes{tail}.'


def _fact_line(line):
    if 'added' in line:
        return (f"Number {line['id']} added: {line['value']} "
                f"(source: {line['source'] or 'none'}).")
    text = f"Number {line['id']}: {line['before']}"
    if line['source_before']:
        text += f' [source: {line["source_before"]}]'
    text += f" -> {line['after']}"
    if line['source_after']:
        text += f' [source: {line["source_after"]}]'
    if line['status_before'] != line['status_after']:
        text += f" (status: {line['status_before'] or 'none'} -> {line['status_after'] or 'none'})"
    return text + '.'


def _render_qa_open_text(result, lines):
    for title, kind in (('Questions and answers', 'qa'), ('Open points', 'open')):
        added, removed, changed = (result[kind + '_added'],
                                   result[kind + '_removed'],
                                   result[kind + '_changed'])
        if not (added or removed or changed):
            continue
        lines += ['', title + ':']
        for item in added:
            lines.append('  Added: ' + (f'"{item["text"]}": {item["answer"]}'
                                        if kind == 'qa' else _open_summary(item)))
        for item in removed:
            lines.append('  Removed: ' + (f'"{item["text"]}": {item["answer"]}'
                                          if kind == 'qa' else _open_summary(item)))
        for item in changed:
            if kind == 'qa':
                lines.append(f'  Changed: "{item["text"]}": '
                             f'"{item["fields"][0]["before"]}" -> '
                             f'"{item["fields"][0]["after"]}"')
            else:
                parts = ', '.join(
                    f'{field["name"]}: "{field["before"]}" -> "{field["after"]}"'
                    for field in item['fields'])
                lines.append(f'  Changed: "{item["text"]}": {parts}')


def render_text(result):
    old_name = result['old']['path'].name
    new_name = result['new']['path'].name
    lines = [f'Changes from {old_name} to {new_name}', '', _time_line(result)]
    if not _has_changes(result):
        return '\n'.join(lines + ['', 'No changes: the slides, numbers and time are the same.']) + '\n'
    for field in result['deck_fields']:
        lines.append(f"Deck {field['label'].lower()}: \"{field['before']}\" -> \"{field['after']}\"")
    for section in result['sections']:
        for field in section['fields']:
            lines.append(
                f"Section {section['index']} ({section['title']}) {field['label'].lower()}: "
                f"\"{field['before']}\" -> \"{field['after']}\"")
    _render_qa_open_text(result, lines)
    if result['added']:
        lines += ['', f"Slides added ({len(result['added'])}):"]
        for e in result['added']:
            lines.append(f"  {_label(e, e['section'])}: {e['title']} ({e['slide'].get('type')})")
    if result['removed']:
        lines += ['', f"Slides removed ({len(result['removed'])}):"]
        for e in result['removed']:
            lines.append(f"  {_label(e, e['section'])}: {e['title']} ({e['slide'].get('type')})")
    if result['moved']:
        lines += ['', f"Slides moved ({len(result['moved'])}):"]
        for e in result['moved']:
            where = f"slide {e['old_number']} -> slide {e['new_number']}"
            if e['old_section'] != e['new_section']:
                where += f" (section \"{e['old_section']}\" -> \"{e['new_section']}\")"
            lines.append(f"  \"{e['key']}\" {e['title']}: {where}")
    if result['changed']:
        lines += ['', f"Text changes ({len(result['changed'])}):"]
        for change in result['changed']:
            where = (f"slide {change['number']}" if change['where'] == 'slide'
                     else 'backup slide')
            lines.append(f"  {where} \"{change['key']}\" {change['title']}:")
            for field in change['fields']:
                lines.append(f"    - {field['label']}: \"{field['before']}\" -> "
                             f"\"{field['after']}\"")
    if result['facts'] or result['facts_added'] or result['facts_removed']:
        lines += ['', 'Numbers with their source:']
        for item in result['facts']:
            lines.append('  ' + _fact_line(item))
        for item in result['facts_added']:
            lines.append('  ' + _fact_line({'added': True, **item}))
        for item in result['facts_removed']:
            lines.append(
                f"  Number {item['id']} removed: was {item['value']} "
                f"(source: {item['source'] or 'none'}).")
    for note in result['other']:
        lines.append('  ' + note)
    return '\n'.join(lines) + '\n'


def _render_qa_open_md(result, lines):
    for title, kind in (('Questions and answers', 'qa'), ('Open points', 'open')):
        added, removed, changed = (result[kind + '_added'],
                                   result[kind + '_removed'],
                                   result[kind + '_changed'])
        if not (added or removed or changed):
            continue
        lines += ['', '## ' + title, '']
        for item in added:
            body = (f'"{item["text"]}": {item["answer"]}' if kind == 'qa'
                    else _open_summary(item))
            lines.append('- **Added**: ' + body)
        for item in removed:
            body = (f'"{item["text"]}": {item["answer"]}' if kind == 'qa'
                    else _open_summary(item))
            lines.append('- **Removed**: ' + body)
        for item in changed:
            if kind == 'qa':
                lines.append(f'- **Changed**: "{item["text"]}": '
                             f'"{item["fields"][0]["before"]}" -> '
                             f'"{item["fields"][0]["after"]}"')
            else:
                parts = ', '.join(
                    f'{field["name"]}: "{field["before"]}" -> "{field["after"]}"'
                    for field in item['fields'])
                lines.append(f'- **Changed**: "{item["text"]}": {parts}')


def render_md(result):
    old_name = result['old']['path'].name
    new_name = result['new']['path'].name
    lines = [f'# Changes: {old_name} to {new_name}', '', _time_line(result)]
    if not _has_changes(result):
        return '\n'.join(lines + ['', 'No changes: the slides, numbers and time are the same.']) + '\n'
    if result['deck_fields']:
        lines += ['', '## Deck text', '']
        for field in result['deck_fields']:
            lines.append(f"- **{field['label']}**: \"{field['before']}\" -> \"{field['after']}\"")
    if result['sections']:
        lines += ['', '## Sections', '']
        for section in result['sections']:
            for field in section['fields']:
                lines.append(
                    f"- **Section {section['index']} ({section['title']}), "
                    f"{field['label'].lower()}**: \"{field['before']}\" -> \"{field['after']}\"")
    _render_qa_open_md(result, lines)
    if result['added']:
        lines += ['', '## Slides added', '']
        for e in result['added']:
            lines.append(f"- {_label(e, e['section'])}: **{e['title']}** ({e['slide'].get('type')})")
    if result['removed']:
        lines += ['', '## Slides removed', '']
        for e in result['removed']:
            lines.append(f"- {_label(e, e['section'])}: **{e['title']}** ({e['slide'].get('type')})")
    if result['moved']:
        lines += ['', '## Slides moved', '']
        for e in result['moved']:
            where = f"slide {e['old_number']} -> slide {e['new_number']}"
            if e['old_section'] != e['new_section']:
                where += f" (section \"{e['old_section']}\" -> \"{e['new_section']}\")"
            lines.append(f"- **{e['key']}** {e['title']}: {where}")
    if result['changed']:
        lines += ['', '## Texts before and after', '']
        for change in result['changed']:
            where = (f"Slide {change['number']}" if change['where'] == 'slide'
                     else 'Backup slide')
            lines.append(f"### {where}: {change['title']} ({change['key']})")
            lines.append('')
            for field in change['fields']:
                lines.append(f"- **{field['label']}**:")
                lines.append(f"  - Before: \"{field['before']}\"")
                lines.append(f"  - After: \"{field['after']}\"")
            lines.append('')
    if result['facts'] or result['facts_added'] or result['facts_removed']:
        lines += ['', '## Numbers with their source', '']
        for item in result['facts']:
            lines.append('- ' + _fact_line(item))
        for item in result['facts_added']:
            lines.append('- ' + _fact_line({'added': True, **item}))
        for item in result['facts_removed']:
            lines.append(f"- Number {item['id']} removed: was {item['value']} "
                         f"(source: {item['source'] or 'none'}).")
    if result['other']:
        lines += ['', '## Other changes', ''] + [f'- {note}' for note in result['other']]
    return '\n'.join(lines) + '\n'


def _picture_plan(result):
    return result['pictures']


def _build_if_folder(source, out):
    if source['kind'] == 'html':
        return source['path']
    import build as build_mod
    return build_mod.build(source['path'], out=out)


async def _shoot_keys(html_path, keys):
    from kit.browser import open_deck
    shots = {}
    if not keys:
        return shots
    async with open_deck(html_path) as deck:
        page = deck.page
        ids = await page.evaluate('KIT.els.map(e => e.id)')
        lookup = {sid: i for i, sid in enumerate(ids)}
        for key in keys:
            if key not in lookup:
                continue
            await page.evaluate('(i) => KIT.show(i, {full: true})', lookup[key])
            await page.wait_for_timeout(150)
            shots[key] = base64.b64encode(await page.screenshot()).decode('ascii')
    return shots


def take_pictures(result):
    """Return (pictures, note). Pictures is {key: {'old': ..., 'new': ...}}."""
    plan = _picture_plan(result)
    if not plan:
        return {}, ''
    note = ''
    pics = {}
    old_keys = set()
    new_keys = set()
    for item in plan:
        old_keys.add(item['key'])
        new_keys.add(item['key'])
    try:
        with tempfile.TemporaryDirectory(prefix='slides-kit-changes-') as folder:
            temp = Path(folder)
            old_html = _build_if_folder(result['old'], temp / 'old' / 'deck.html')
            new_html = _build_if_folder(result['new'], temp / 'new' / 'deck.html')
            old_present = _keys_present(result['old'], plan)
            new_present = _keys_present(result['new'], plan)
            try:
                old_shots = asyncio.run(_shoot_keys(
                    old_html, [item['key'] for item in plan if item['key'] in old_present]))
                new_shots = asyncio.run(_shoot_keys(
                    new_html, [item['key'] for item in plan if item['key'] in new_present]))
            except KitError as error:
                msg = str(error).splitlines()[0]
                if ('playwright' in msg.lower() or 'chromium' in msg.lower()
                        or 'browser' in msg.lower() or 'PIL' in msg
                        or 'Pillow' in msg):
                    note = f'Pictures were not taken: {msg}'
                else:
                    raise
                return pics, note
            for item in plan:
                key = item['key']
                pics[key] = {'old': old_shots.get(key), 'new': new_shots.get(key)}
    except ImportError as error:
        note = f'Pictures were not taken: {error}'
    return pics, note


def _keys_present(source, plan):
    del plan
    main, backup = _entries(source['deck'])
    return {e['key'] for e in main + backup}


def _render_qa_open_html(result, parts, esc):
    for title, kind in (('Questions and answers', 'qa'), ('Open points', 'open')):
        added, removed, changed = (result[kind + '_added'],
                                   result[kind + '_removed'],
                                   result[kind + '_changed'])
        if not (added or removed or changed):
            continue
        items = []
        for item in added:
            body = (f'"{item["text"]}": {item["answer"]}' if kind == 'qa'
                    else _open_summary(item))
            items.append('<b>Added</b>: ' + esc(body))
        for item in removed:
            body = (f'"{item["text"]}": {item["answer"]}' if kind == 'qa'
                    else _open_summary(item))
            items.append('<b>Removed</b>: ' + esc(body))
        for item in changed:
            if kind == 'qa':
                body = (f'"{item["text"]}": "{item["fields"][0]["before"]}" -> '
                        f'"{item["fields"][0]["after"]}"')
            else:
                parts_txt = ', '.join(
                    f'{field["name"]}: "{field["before"]}" -> "{field["after"]}"'
                    for field in item['fields'])
                body = f'"{item["text"]}": {parts_txt}'
            items.append('<b>Changed</b>: ' + esc(body))
        parts.append(f'<h2>{title}</h2>' + '<ul>' +
                     ''.join(f'<li>{i}</li>' for i in items) + '</ul>')


def render_html(result, pictures, picture_note):
    old_name = html.escape(result['old']['path'].name)
    new_name = html.escape(result['new']['path'].name)
    esc = html.escape

    def ul(items, cls=''):
        return f'<ul class="{cls}">' + ''.join(f'<li>{i}</li>' for i in items) + '</ul>'

    parts = [f'<h1>Changes: {old_name} to {new_name}</h1>',
             f'<p class="time">{esc(_time_line(result))}</p>']
    if not _has_changes(result):
        parts.append('<p>No changes: the slides, numbers and time are the same.</p>')
    else:
        if result['deck_fields']:
            items = [f"<b>{esc(f['label'])}</b>: &ldquo;{esc(f['before'])}&rdquo; &rarr; "
                     f"&ldquo;{esc(f['after'])}&rdquo;" for f in result['deck_fields']]
            parts.append('<h2>Deck text</h2>' + ul(items))
        if result['sections']:
            items = []
            for section in result['sections']:
                for field in section['fields']:
                    items.append(
                        f"<b>Section {section['index']} ({esc(section['title'])}), "
                        f"{esc(field['label'].lower())}</b>: &ldquo;{esc(field['before'])}&rdquo; "
                        f"&rarr; &ldquo;{esc(field['after'])}&rdquo;")
            parts.append('<h2>Sections</h2>' + ul(items))
        _render_qa_open_html(result, parts, esc)
        if result['added']:
            items = [f"{esc(_label(e, e['section']))}: <b>{esc(e['title'])}</b> "
                     f"({esc(str(e['slide'].get('type', '')))})" for e in result['added']]
            parts.append('<h2>Slides added</h2>' + ul(items))
        if result['removed']:
            items = [f"{esc(_label(e, e['section']))}: <b>{esc(e['title'])}</b> "
                     f"({esc(str(e['slide'].get('type', '')))})" for e in result['removed']]
            parts.append('<h2>Slides removed</h2>' + ul(items))
        if result['moved']:
            items = []
            for e in result['moved']:
                where = f"slide {e['old_number']} &rarr; slide {e['new_number']}"
                if e['old_section'] != e['new_section']:
                    where += (f" (section &ldquo;{esc(e['old_section'])}&rdquo; &rarr; "
                              f"&ldquo;{esc(e['new_section'])}&rdquo;)")
                items.append(f"<b>{esc(e['key'])}</b> {esc(e['title'])}: {where}")
            parts.append('<h2>Slides moved</h2>' + ul(items))
        if result['changed']:
            parts.append('<h2>Texts before and after</h2>')
            for change in result['changed']:
                where = (f"Slide {change['number']}" if change['where'] == 'slide'
                         else 'Backup slide')
                parts.append(f"<h3>{esc(where)}: {esc(change['title'])} "
                             f"({esc(change['key'])})</h3><table><tr><th>Field</th>"
                             f'<th>Before</th><th>After</th></tr>')
                for field in change['fields']:
                    parts.append(
                        f"<tr><td>{esc(field['label'])}</td>"
                        f"<td>{esc(field['before'])}</td><td>{esc(field['after'])}</td></tr>")
                parts.append('</table>')
        if result['facts'] or result['facts_added'] or result['facts_removed']:
            items = []
            for item in result['facts']:
                items.append(esc(_fact_line(item)))
            for item in result['facts_added']:
                items.append(esc(_fact_line({'added': True, **item})))
            for item in result['facts_removed']:
                items.append(f"Number {esc(item['id'])} removed: was {esc(item['value'])} "
                             f"(source: {esc(item['source'] or 'none')}).")
            parts.append('<h2>Numbers with their source</h2>' + ul(items))
        if result['other']:
            parts.append('<h2>Other changes</h2>' + ul([esc(n) for n in result['other']]))
    if result['pictures']:
        parts.append('<h2>Pictures side by side</h2>')
        if picture_note:
            parts.append(f'<p class="note">{esc(picture_note)}</p>')
        for item in result['pictures']:
            key = item['key']
            pair = pictures.get(key, {})
            old_img = (f'<img src="data:image/png;base64,{pair["old"]}" alt="Old">'
                       if pair.get('old') else '<div class="empty">No old picture</div>')
            new_img = (f'<img src="data:image/png;base64,{pair["new"]}" alt="New">'
                       if pair.get('new') else '<div class="empty">No new picture</div>')
            parts.append(
                f'<div class="slide"><h3>{esc(item["label"])}: {esc(item["title"])} '
                f'({esc(item["status"])})</h3><div class="pair">'
                f'<figure><figcaption>Before</figcaption>{old_img}</figure>'
                f'<figure><figcaption>After</figcaption>{new_img}</figure></div></div>')
    style = (
        'body{font:16px/1.45 system-ui,sans-serif;max-width:1200px;margin:24px auto;'
        'padding:0 16px;color:#1b1d21;background:#fff}'
        'h1{font-size:26px}h2{margin-top:28px;border-bottom:1px solid #ddd;padding-bottom:4px}'
        'h3{margin:18px 0 6px;font-size:18px}ul{margin:6px 0}li{margin:4px 0}'
        '.time{font-weight:600}table{border-collapse:collapse;width:100%;margin:6px 0 14px}'
        'td,th{border:1px solid #ddd;padding:6px 8px;vertical-align:top;text-align:left}'
        'th{background:#f5f5f5}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}'
        'figure{margin:0}figcaption{font-size:13px;color:#555;margin-bottom:4px}'
        'img{width:100%;height:auto;border:1px solid #ccc}'
        '.empty{padding:40px;text-align:center;background:#f3f3f3;color:#666}'
        '.note{padding:10px 12px;background:#fff4d6;border:1px solid #e3c66b}'
        '.slide{margin:14px 0 26px;padding-top:6px;border-top:1px solid #eee}'
        '@media(max-width:700px){.pair{grid-template-columns:1fr}}'
    )
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>Changes: {old_name} to {new_name}</title><style>{style}</style>'
            '</head><body>\n' + '\n'.join(parts) + '\n</body></html>\n')


def _load_or_error(path, label):
    del label
    try:
        return _load(path)
    except KitError as error:
        raise KitError(error.message, where=error.where or path, hint=error.hint) from None


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('old')
    parser.add_argument('new')
    parser.add_argument('--md', action='store_true', help='print Markdown')
    parser.add_argument('--html', nargs='?', const='', metavar='FILE',
                        help='write an HTML report with pictures side by side')
    parser.add_argument('-o', '--out', help='write text or Markdown to this file')
    args = parser.parse_args()
    old = _load_or_error(args.old, 'Old deck')
    new = _load_or_error(args.new, 'New deck')
    result = diff(old, new)
    if args.html is not None:
        target_arg = args.out or args.html
        if target_arg:
            target = Path(target_arg)
        elif new['kind'] == 'folder':
            target = new['path'] / 'out' / 'changes.html'
        else:
            target = new['path'].with_name(new['path'].stem + '-changes.html')
        pictures, note = take_pictures(result)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_html(result, pictures, note), encoding='utf-8')
        print(target)
        return
    text = render_md(result) if args.md else render_text(result)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')
        print(out)
    else:
        print(text, end='')


if __name__ == '__main__':
    run(main)
