#!/usr/bin/env python3
"""Check the words and numbers of a deck before anyone looks at it.

  python scripts/lint.py my-deck            -> report, exit 1 if something must be fixed
  python scripts/lint.py my-deck --json l.json

It cannot tell whether a fact is true. It checks the deck against its facts: numbers,
calculations, chart labels, timing, placeholders and language rules. Exit codes:
0 clean, 1 a finding is a must, 2 the deck or facts cannot be read.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import KitError, need_folder, read_json, run  # noqa: E402
from kit import languages, numbers, schema as schema_mod, timing, words  # noqa: E402

COMMON_CONSTANTS = {24, 60, 100, 365, 1000, 3600, 10000}
MAX_WORDS = {'quiz': 85, 'points': 75, 'steps': 75}
SAMPLE_WORDS = {
    'en': ('sample', 'example', 'demo'),
    'de': ('beispiel', 'muster', 'demo', 'stichprobe'),
    'fr': ('exemple', 'échantillon', 'echantillon', 'démo', 'demo'),
    'es': ('ejemplo', 'muestra', 'demo'),
    'it': ('esempio', 'campione', 'demo'),
    'nl': ('voorbeeld', 'steekproef', 'demo'),
    'pl': ('przykład', 'przyklad', 'próbka', 'probka', 'demo'),
    'pt': ('exemplo', 'amostra', 'demo'),
    'tr': ('örnek', 'ornek', 'demo'),
    'ar': ('مثال', 'مثالاً', 'أمثلة', 'تجريبي', 'تجريبية', 'عينة'),
}
INVENTED_WORDS = {
    'en': ('invented',), 'de': ('erfunden',), 'fr': ('inventé', 'invente'),
    'es': ('inventado',), 'it': ('inventato',), 'nl': ('verzonnen',),
    'pl': ('wymyślony', 'wymyslony'), 'pt': ('inventado',),
    'tr': ('uydurma',), 'ar': ('مخترع', 'مختلق', 'مُختلق'),
}

TEXT_KEYS = {
    'title', 'text', 'sub', 'subtitle', 'left', 'right', 'say', 'caption',
    'verdict', 'unit', 'xunit', 'question', 'why', 'who', 'role', 'head',
    'label', 'name', 'language', 'short', 'event', 'when', 'image_alt',
    'logo_alt', 'footer',
}
SKIP_KEYS = {
    'id', 'type', 'class', 'pace', 'lint_ok', 'optional', 'notes', 'source',
    'art', 'part', 'icon', 'expr', 'code', 'lines', 'image', 'image_fit',
    'highlight', 'stack', 'group', 'example', 'answer', 'seconds', 'minutes',
    'decimals', 'ticks', 'sideways', 'max', 'points', 'hi',
}


def is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def fmt_num(value):
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value)
    return text.rstrip('0').rstrip('.') if '.' in text and 'e' not in text else text


def fact_value_numeric(fact, locale):
    if not isinstance(fact, dict):
        return None, None
    value = fact.get('value')
    if is_num(value):
        return float(value), numbers.decimals_of(value)
    if isinstance(value, str):
        info = numbers.parse_number_info(value, locale)
        if info and value.strip():
            return info[0], info[1]
    return None, None


def fact_show_numeric(fact, locale):
    if not isinstance(fact, dict):
        return None, None
    show = fact.get('show')
    if is_num(show):
        return float(show), numbers.decimals_of(show)
    if isinstance(show, str):
        info = numbers.parse_number_info(show, locale)
        if info and show.strip():
            return info[0], info[1]
    return None, None


def show_value(fact, key):
    if not isinstance(fact, dict):
        return '{{' + str(key) + '}}'
    if 'show' in fact and fact['show'] is not None:
        return str(fact['show'])
    if 'value' in fact and fact['value'] is not None:
        return str(fact['value'])
    return '{{' + str(key) + '}}'


def fill(text, facts):
    def repl(match):
        return show_value(facts.get(match.group(1)), match.group(1))
    return re.sub(r'\{\{([\w-]+)\}\}', repl, str(text or '')).replace('**', '')


def strip_refs(text):
    return re.sub(r'\{\{[\w-]+\}\}', ' ', str(text or '')).replace('**', '')


def strip_tags(html):
    return re.sub(r'<[^>]+>', ' ', str(html or ''))


def fmt_braces(key, wrap=True):
    return ('{{' + str(key) + '}}') if wrap else str(key)


TEXT_TYPES = ('points', 'steps', 'table', 'statement', 'code')
CLOSING_TYPES = ('thanks', 'statement', 'quote', 'break', 'custom')


def snippet(text, n=50):
    flat = ' '.join(str(text).split())
    return flat[:n] + ('...' if len(flat) > n else '')


def label_conflict(label, value, lang, locale):
    """How surely a marker or target label contradicts its own value: 'must', 'should' or ''.

    Names such as "Phase 2", "Covid-19" or "Opened 14 May" are no contradiction.
    """
    tokens = numbers.number_tokens(label, locale)
    same = [value, value * 100] if '%' in numbers.normalize_digits(label) else [value]
    if any(numbers.candidates_match(t['candidates'], v) for t in tokens for v in same):
        return ''

    def year(number):
        return number == int(number) and 1000 <= number <= 2999
    if year(value):
        return 'must' if any(year(t['candidates'][0][0]) for t in tokens) else ''
    claims = [t for t in numbers.find_numbers(label, lang, locale, skip_small=False)
              if not re.search(r'\w[-\u2011]?$', label[:t['start']])]
    if not claims:
        return ''
    return 'must' if any(abs(t['value']) > 12 for t in claims) else 'should'


def label_fits_three_lines(label, capacity=40):
    """True when a chart label wraps into at most three lines of about 40 characters."""
    words = str(label or '').split()
    lines, used = 1, 0
    for word in words:
        if len(word) > capacity:
            return False
        if used == 0:
            used = len(word)
        elif used + 1 + len(word) <= capacity:
            used += 1 + len(word)
        else:
            lines += 1
            used = len(word)
            if lines > 3:
                return False
    return lines <= 3


def lint(folder):
    folder = need_folder(folder, 'Deck folder')
    findings = []

    def add(level, slide, path, problem, fix):
        findings.append({
            'level': level, 'slide': str(slide or '-'), 'path': str(path),
            'problem': problem, 'fix': fix,
        })

    deck = read_json(folder / 'deck.json', 'Deck file')
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=folder / 'deck.json')
    facts_path = folder / 'facts.json'
    facts = read_json(facts_path, 'Facts file') if facts_path.exists() else {}
    if not isinstance(facts, dict):
        raise KitError('The facts file must hold a JSON object.', where=facts_path)
    if not all(isinstance(k, str) for k in facts):
        raise KitError('Fact names must be text.', where=facts_path)

    for finding in schema_mod.validate(deck, facts):
        findings.append(dict(finding))

    lang = words.lang_primary(deck.get('lang'))
    locale = languages.locale_for(deck)

    # Facts index
    facts_info = {}
    numeric_facts = {}
    for key, fact in facts.items():
        if key.startswith('x_') or not isinstance(fact, dict):
            continue
        value_num, value_dec = fact_value_numeric(fact, locale)
        show_num, show_dec = fact_show_numeric(fact, locale)
        facts_info[key] = {
            'value_num': value_num, 'value_dec': value_dec,
            'show_num': show_num, 'show_dec': show_dec,
            'targets': [x for x in (value_num, show_num) if x is not None],
        }
        num = value_num if value_num is not None else show_num
        if num is not None:
            numeric_facts[key] = num

    refs = set(re.findall(r'\{\{([\w-]+)\}\}', json.dumps(deck, ensure_ascii=False)))
    changed = True
    while changed:
        changed = False
        for key in list(refs):
            fact = facts.get(key)
            if isinstance(fact, dict) and isinstance(fact.get('calc'), str):
                for ref in numbers.REF_RE.findall(fact['calc']):
                    if ref not in refs:
                        refs.add(ref)
                        changed = True
    used = refs

    def match_facts_number(candidate_list):
        keys = []
        for key, info in facts_info.items():
            for target in info['targets']:
                if numbers.candidates_match(candidate_list, target):
                    keys.append(key)
                    break
        return keys

    def match_facts_value(value, decimals):
        cand = [(float(value), decimals, 1)]
        return match_facts_number(cand)

    def suppress(raw, ok_values):
        for token in ok_values:
            token = str(token).strip()
            if not token:
                continue
            if token == raw or token == raw.rstrip('%'):
                return True
            info = numbers.parse_number_info(token, locale)
            found = numbers.find_numbers(raw, lang, locale, skip_small=False)
            if info and found:
                if any(numbers.candidate_matches(c, info[0]) for c in found[0]['candidates']):
                    return True
        return False

    deck_ok = deck.get('lint_ok', []) if isinstance(deck.get('lint_ok'), list) else []

    entries = []
    claims = []
    chart_rows = []
    exprs = []
    target_checks = []
    xlabel_checks = []
    marker_checks = []
    slide_words = Counter()
    slide_roots = []
    missing_buckets = {}

    def add_entry(text, slide, path, typed=True, style=True, numbers_ok=True,
                  group=None):
        if isinstance(text, str) and text.strip():
            entries.append({
                'text': text, 'slide': slide, 'path': path, 'typed': typed,
                'style': style, 'numbers': numbers_ok, 'group': group,
            })

    def add_claim(value, slide, path, kind, typed=False, show=None,
                  show_path=None, owner=None, category='slide'):
        if is_num(value):
            claims.append({
                'value': float(value), 'slide': slide, 'path': path, 'kind': kind,
                'typed': typed, 'show': show, 'show_path': show_path,
                'owner': owner, 'category': category,
            })

    def add_missing(label, path, raw, category):
        root = root_for(path)
        root_path = root[2] if root else ''
        key = root_path or label
        bucket = missing_buckets.setdefault(
            key, {'slide': label, 'root': root_path, 'items': []})
        bucket['items'].append({'raw': str(raw), 'path': path,
                                'category': category})

    # Deck visible fields
    add_entry(deck.get('title'), 'cover', 'title')
    add_entry(deck.get('subtitle'), 'cover', 'subtitle')
    add_entry(deck.get('event'), 'cover', 'event')
    if isinstance(deck.get('names'), list):
        for i, name in enumerate(deck['names']):
            add_entry(name, 'cover', f'names[{i}]')
    brand = deck.get('brand')
    if isinstance(brand, dict):
        add_entry(brand.get('footer'), '-', 'brand.footer')
        add_entry(brand.get('logo_alt'), '-', 'brand.logo_alt', typed=False)
    if isinstance(deck.get('words'), dict):
        for key, value in deck['words'].items():
            add_entry(value, '-', f'words.{key}', typed=False)
    if isinstance(deck.get('qa'), list):
        for i, item in enumerate(deck['qa']):
            if not isinstance(item, dict):
                continue
            for key in ('q', 'a'):
                if isinstance(item.get(key), str):
                    add_entry(item[key], '-', f'qa[{i}].{key}', typed=False)

    def walk_slide(slide, path, label):
        t = slide.get('type')
        owner = path

        def text_entry(key, val, typed=True, sub=''):
            if isinstance(val, str):
                add_entry(val, label, sub or key, typed=typed)
                slide_words[owner] += words.word_count(fill(val, facts))
            elif is_num(val) and key == 'when':
                add_claim(val, label, sub or key, 'slide', typed=True, owner=owner)

        for key, val in slide.items():
            if key == 'number':
                if isinstance(val, str):
                    add_entry(val, label, f'{path}.number', typed=True)
                    slide_words[owner] += words.word_count(fill(val, facts))
                elif is_num(val):
                    add_claim(val, label, f'{path}.number', 'slide', typed=True,
                              owner=owner)
                continue
            if key in SKIP_KEYS or key in ('data', 'series', 'x', 'a', 'b', 'options',
                                           'items', 'columns', 'rows', 'keys', 'target',
                                           'xlabels', 'html'):
                continue
            if key in TEXT_KEYS:
                text_entry(key, val, typed=True, sub=f'{path}.{key}')
        if isinstance(slide.get('html'), str):
            text = strip_tags(slide['html'])
            add_entry(text, label, f'{path}.html', typed=True)
            slide_words[owner] += words.word_count(fill(text, facts))
        if isinstance(slide.get('a'), dict):
            for side in ('a', 'b'):
                part = slide.get(side)
                if not isinstance(part, dict):
                    continue
                for key in ('head', 'text', 'unit'):
                    if isinstance(part.get(key), str):
                        add_entry(part[key], label, f'{path}.{side}.{key}', typed=True)
                        slide_words[owner] += words.word_count(fill(part[key], facts))
                val = part.get('value')
                if isinstance(val, str):
                    add_entry(val, label, f'{path}.{side}.value', typed=True)
                    slide_words[owner] += words.word_count(fill(val, facts))
                elif is_num(val):
                    add_claim(val, label, f'{path}.{side}.value', 'slide',
                              typed=True, owner=owner)
        if isinstance(slide.get('options'), list):
            for i, opt in enumerate(slide['options']):
                if isinstance(opt, str):
                    add_entry(opt, label, f'{path}.options[{i}]', typed=True)
                    slide_words[owner] += words.word_count(fill(opt, facts))
                elif isinstance(opt, dict):
                    for key in ('head', 'text'):
                        if isinstance(opt.get(key), str):
                            add_entry(opt[key], label, f'{path}.options[{i}].{key}',
                                      typed=True)
                            slide_words[owner] += words.word_count(fill(opt[key], facts))
        if isinstance(slide.get('items'), list):
            for i, item in enumerate(slide['items']):
                if isinstance(item, str):
                    add_entry(item, label, f'{path}.items[{i}]', typed=True)
                    slide_words[owner] += words.word_count(fill(item, facts))
                    continue
                if not isinstance(item, dict):
                    continue
                for key in ('head', 'text'):
                    if isinstance(item.get(key), str):
                        add_entry(item[key], label, f'{path}.items[{i}].{key}', typed=True)
                        slide_words[owner] += words.word_count(fill(item[key], facts))
                when = item.get('when')
                if isinstance(when, str):
                    add_entry(when, label, f'{path}.items[{i}].when', typed=True)
                    slide_words[owner] += words.word_count(fill(when, facts))
                elif is_num(when):
                    add_claim(when, label, f'{path}.items[{i}].when', 'slide',
                              typed=True, owner=owner)
        if isinstance(slide.get('columns'), list):
            for i, col in enumerate(slide['columns']):
                if isinstance(col, str):
                    add_entry(col, label, f'{path}.columns[{i}]', typed=True)
                    slide_words[owner] += words.word_count(fill(col, facts))
        if isinstance(slide.get('rows'), list):
            for r, row in enumerate(slide['rows']):
                if not isinstance(row, list):
                    continue
                for c, cell_val in enumerate(row):
                    cell_path = f'{path}.rows[{r}][{c}]'
                    if isinstance(cell_val, str):
                        add_entry(cell_val, label, cell_path, typed=True, group='table')
                        slide_words[owner] += words.word_count(fill(cell_val, facts))
                    elif is_num(cell_val):
                        add_claim(cell_val, label, cell_path, 'slide',
                                  typed=True, owner=owner, category='table')
        if isinstance(slide.get('x'), dict):
            for key in ('label', 'unit'):
                if isinstance(slide['x'].get(key), str):
                    add_entry(slide['x'][key], label, f'{path}.x.{key}', typed=False)
                    slide_words[owner] += words.word_count(fill(slide['x'][key], facts))
        if isinstance(slide.get('xlabels'), list):
            for i, pair in enumerate(slide['xlabels']):
                if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[1], str):
                    add_entry(pair[1], label, f'{path}.xlabels[{i}][1]', typed=False)
                    if is_num(pair[0]):
                        xlabel_checks.append({
                            'slide': label, 'path': f'{path}.xlabels[{i}][1]',
                            'x': float(pair[0]), 'text': pair[1],
                        })
        if isinstance(slide.get('keys'), list):
            for i, key in enumerate(slide['keys']):
                if isinstance(key, str):
                    add_entry(key, label, f'{path}.keys[{i}]', typed=False)
        if isinstance(slide.get('marker'), dict):
            marker = slide['marker']
            if isinstance(marker.get('label'), str):
                add_entry(marker['label'], label, f'{path}.marker.label', typed=False)
                if 'x' in marker:
                    marker_checks.append({
                        'slide': label, 'path': f'{path}.marker.label',
                        'x': marker['x'], 'label': marker['label'],
                    })
        if isinstance(slide.get('target'), dict):
            target = slide['target']
            target_num = None
            raw_target = target.get('value')
            if is_num(raw_target):
                target_num = float(raw_target)
            elif isinstance(raw_target, str):
                ref = numbers.REF_RE.match(raw_target.strip())
                if ref:
                    info = facts_info.get(ref.group(1))
                    if info:
                        target_num = (info['value_num'] if info['value_num'] is not None
                                      else info['show_num'])
            if isinstance(target.get('label'), str):
                add_entry(target['label'], label, f'{path}.target.label', typed=False)
                if target_num is not None:
                    target_checks.append({
                        'slide': label, 'path': f'{path}.target.label',
                        'target': target_num, 'label': fill(target['label'], facts),
                    })
            if is_num(raw_target):
                add_claim(raw_target, label, f'{path}.target.value', 'chart',
                          typed=False, category='chart')
        if isinstance(slide.get('data'), list):
            for i, row in enumerate(slide['data']):
                if not isinstance(row, dict):
                    continue
                row_path = f'{path}.data[{i}]'
                if isinstance(row.get('label'), str):
                    add_entry(row['label'], label, f'{row_path}.label', typed=False)
                    if not label_fits_three_lines(fill(row['label'], facts)):
                        add('should', label, f'{row_path}.label',
                            f'Chart label "{snippet(fill(row["label"], facts), 60)}" '
                            'cannot fit on three lines.',
                            'Shorten the label, or move the detail into the caption or source.')
                if 'value' in row:
                    add_claim(row['value'], label, f'{row_path}.value', 'chart',
                              typed=False, category='chart')
                values = row.get('values')
                if isinstance(values, list):
                    for j, item in enumerate(values):
                        add_claim(item, label, f'{row_path}.values[{j}]', 'chart',
                                  typed=False, category='chart')
                elif isinstance(values, dict):
                    for k, item in values.items():
                        add_claim(item, label, f'{row_path}.values.{k}', 'chart',
                                  typed=False, category='chart')
                chart_rows.append({
                    'row': row, 'path': row_path, 'slide': label,
                    'has_values': 'values' in row,
                })
        if isinstance(slide.get('series'), list):
            for s, series in enumerate(slide['series']):
                if not isinstance(series, dict):
                    continue
                series_path = f'{path}.series[{s}]'
                if isinstance(series.get('name'), str):
                    add_entry(series['name'], label, f'{series_path}.name', typed=False)
                    slide_words[owner] += words.word_count(fill(series['name'], facts))
                if isinstance(series.get('expr'), str) and series['expr'].strip():
                    exprs.append({'text': series['expr'], 'slide': label,
                                  'path': f'{series_path}.expr'})
                if isinstance(series.get('let'), dict):
                    for name, formula in series['let'].items():
                        if isinstance(formula, str) and formula.strip():
                            exprs.append({'text': formula, 'slide': label,
                                          'path': f'{series_path}.let.{name}'})
                if isinstance(series.get('points'), list):
                    for p, point in enumerate(series['points']):
                        if isinstance(point, list) and len(point) >= 2:
                            add_claim(point[1], label,
                                      f'{series_path}.points[{p}][1]', 'chart',
                                      typed=False, category='chart')

    main_slides = []
    for si, section in enumerate(deck.get('sections') or []):
        if not isinstance(section, dict):
            continue
        sec_path = f'sections[{si}]'
        if isinstance(section.get('title'), str):
            add_entry(section['title'], '-', f'{sec_path}.title')
        if isinstance(section.get('short'), str):
            add_entry(section['short'], '-', f'{sec_path}.short')
        if isinstance(section.get('speaker'), str):
            add_entry(section['speaker'], '-', f'{sec_path}.speaker',
                      typed=False, numbers_ok=False)
        for key in ('handover_line', 'handover'):
            if isinstance(section.get(key), str):
                add_entry(section[key], '-', f'{sec_path}.{key}',
                          typed=False)
        for i, slide in enumerate(section.get('slides') or []):
            if not isinstance(slide, dict):
                continue
            slide_path = f'{sec_path}.slides[{i}]'
            label = slide.get('id') if isinstance(slide.get('id'), str) and slide.get('id') else '-'
            slide_roots.append((slide, section, slide_path, label, True, si, i))
            main_slides.append((slide, section, slide_path, label))
            if isinstance(slide.get('notes'), str):
                add_entry(slide['notes'], label, f'{slide_path}.notes',
                          typed=False)
            if isinstance(slide.get('source'), str):
                add_entry(slide['source'], label, f'{slide_path}.source',
                          typed=False, style=False)
            walk_slide(slide, slide_path, label)
    backup_slides = []
    for i, slide in enumerate(deck.get('backup') or []):
        if not isinstance(slide, dict):
            continue
        slide_path = f'backup[{i}]'
        label = slide.get('id') if isinstance(slide.get('id'), str) and slide.get('id') else '-'
        backup_slides.append((slide, None, slide_path, label))
        slide_roots.append((slide, None, slide_path, label, False, -1, i))
        if isinstance(slide.get('notes'), str):
            add_entry(slide['notes'], label, f'{slide_path}.notes', typed=False)
        if isinstance(slide.get('source'), str):
            add_entry(slide['source'], label, f'{slide_path}.source',
                      typed=False, style=False)
        walk_slide(slide, slide_path, label)

    def root_for(path):
        for root in slide_roots:
            if root[2] and (path == root[2] or path.startswith(root[2] + '.')):
                return root
        return None

    # Placeholders, style words and numbers in all text
    for entry in entries:
        text, slide, path = entry['text'], entry['slide'], entry['path']
        found = words.placeholder(text, lang)
        if found:
            add('must', slide, path,
                f'Placeholder text left in: "{snippet(text, 60)}" (found "{found}").',
                f'Replace "{found}" with the real text, or remove this field.')
        if entry['style']:
            cheesy = words.cheesy(text)
            if cheesy:
                add('should', slide, path,
                    f'Sounds like a stage act, not a person: "{cheesy}".',
                    'Write it the way you would say it to one colleague.')
            if words.long_dash(text, lang):
                add('should', slide, path,
                    f'Long dash in "{snippet(text, 50)}"; a full stop or a comma reads better.',
                    'Replace the long dash with a full stop, comma or colon.')
        if not entry['numbers']:
            continue
        clean = strip_refs(text)
        ok = list(deck_ok)
        root = root_for(path)
        if root and isinstance(root[0].get('lint_ok'), list):
            ok += root[0]['lint_ok']
        table_cell = entry.get('group') == 'table'
        for n in numbers.find_numbers(clean, lang, locale,
                                      skip_small=not table_cell):
            if suppress(n['raw'], ok):
                continue
            matched = match_facts_number(n['candidates'])
            if matched:
                if entry['typed']:
                    key = sorted(matched)[0]
                    ref = fmt_braces(key)
                    add('should', slide, path,
                        f'"{n["raw"]}" is typed by hand; use {ref} from facts.json '
                        'so the text can never disagree.',
                        f'Replace "{n["raw"]}" with "{ref}", or list "{n["raw"]}" in '
                        '"lint_ok" if it is not a claim.')
            elif table_cell:
                add_missing(slide, path, n['raw'], 'table')
            else:
                add('should', slide, path,
                    f'"{n["raw"]}" has no fact behind it. Add it to facts.json with a '
                    'source, or list it in "lint_ok" if it is not a claim.',
                    f'Add a fact for "{n["raw"]}" to facts.json with a source and use '
                    f'{{{{factName}}}} in the text, or add "{n["raw"]}" to "lint_ok".')

    # Numbers in JSON fields
    def claim_ok(raw, ok_values):
        return suppress(raw, ok_values)

    for claim in claims:
        value = claim['value']
        category = claim.get('category', 'slide')
        strict = category in ('chart', 'table')
        if strict:
            if value == 0 or (value == int(value) and 1900 <= value <= 2100):
                continue
        elif value == int(value) and (abs(value) <= 12 or 1900 <= value <= 2100):
            continue
        raw = fmt_num(value)
        slide = claim['slide']
        slots = root_for(claim['path'])
        ok = list(deck_ok)
        if slots and isinstance(slots[0].get('lint_ok'), list):
            ok += slots[0]['lint_ok']
        if claim_ok(raw, ok):
            continue
        matched = match_facts_value(value, numbers.decimals_of(value))
        if matched:
            if claim['typed']:
                key = sorted(matched)[0]
                ref = fmt_braces(key)
                add('should', slide, claim['path'],
                    f'"{raw}" is typed by hand; use {ref} from facts.json so the '
                    'slide can never disagree.',
                    f'Replace the number {raw} with "{ref}", or list it in "lint_ok".')
        elif category in ('chart', 'table'):
            add_missing(slide, claim['path'], raw, category)
        elif claim['kind'] == 'chart':
            add('should', slide, claim['path'],
                f'The chart value {raw} has no fact behind it. Add it to facts.json '
                'with a source, or list it in "lint_ok" if it is not a claim.',
                f'Add a fact with value {raw} to facts.json, use "{{{{factName}}}}" '
                'as the value, or list it in "lint_ok".')
        else:
            add('should', slide, claim['path'],
                f'"{raw}" has no fact behind it. Add it to facts.json with a source, '
                'or list it in "lint_ok" if it is not a claim.',
                f'Add a fact with value {raw} to facts.json, or list "{raw}" in '
                '"lint_ok" if it is not a claim.')

    def claimed_number(raw):
        if is_num(raw):
            return float(raw)
        if isinstance(raw, str):
            ref = numbers.REF_RE.match(raw.strip())
            if ref:
                info = facts_info.get(ref.group(1))
                if info:
                    return (info['value_num'] if info['value_num'] is not None
                            else info['show_num'])
        return None

    def show_candidates(raw):
        if is_num(raw):
            return [(float(raw), numbers.decimals_of(raw), 1)], str(raw)
        if isinstance(raw, str) and numbers.REF_RE.match(raw.strip()):
            ref_key = numbers.REF_RE.match(raw.strip()).group(1)
            show_text = show_value(facts.get(ref_key), ref_key)
        else:
            show_text = str(raw)
        return numbers.token_candidates(show_text, locale), show_text

    # Chart labels and bar values
    for item in chart_rows:
        row, path, slide = item['row'], item['path'], item['slide']
        if item['has_values']:
            slot = root_for(path)
            slide_obj = slot[0] if slot else None
            if not slide_obj or slide_obj.get('stack') is not True:
                continue
            values = row.get('values')
            items = (list(values) if isinstance(values, list)
                     else list(values.values()) if isinstance(values, dict) else [])
            nums = [claimed_number(v) for v in items]
            if not nums or any(n is None for n in nums):
                continue
            total = sum(nums)
            show = row.get('show')
            if show is None or show == '':
                continue
            show_cands, show_text = show_candidates(show)
            if not show_cands:
                continue
            if not any(numbers.candidate_matches(c, total) for c in show_cands):
                add('must', slide, f'{path}.show',
                    f'The stacked bar label "{show_text}" does not match the total '
                    f'{fmt_num(total)}.',
                    f'Set "show" to a label that rounds to {fmt_num(total)}, or change '
                    f'"values" to match "{show_text}".')
            continue
        raw_value = row.get('value')
        target = claimed_number(raw_value)
        show = row.get('show')
        if target is None or show is None or show == '':
            continue
        show_cands, show_text = show_candidates(show)
        if not show_cands:
            continue
        if not any(numbers.candidate_matches(c, target) for c in show_cands):
            add('must', slide, f'{path}.show',
                f'The chart label "{show_text}" does not match the bar value {fmt_num(target)}.',
                f'Set "show" to a label that rounds to {fmt_num(target)}, or change '
                f'"value" to match "{show_text}".')

    # Explore formula literals
    for item in exprs:
        clean = strip_refs(item['text'])
        slide = item['slide']
        ok = list(deck_ok)
        slot = root_for(item['path'])
        if slot and isinstance(slot[0].get('lint_ok'), list):
            ok += slot[0]['lint_ok']
        for n in numbers.find_numbers(clean, lang, locale, skip_small=False):
            value = n['value']
            if value == 0 or (int(value) == value and value in COMMON_CONSTANTS):
                continue
            if suppress(n['raw'], ok):
                continue
            if not match_facts_number(n['candidates']):
                add_missing(slide, item['path'], n['raw'], 'formula')

    # One grouped should per slide for numbers without facts in charts, tables
    # and formulas, including small ones.
    for bucket in missing_buckets.values():
        items = bucket['items']
        slide = bucket['slide']
        if not items:
            continue
        if len(items) == 1:
            item = items[0]
            raw = item['raw']
            category = item['category']
            path = item['path']
            if category == 'chart':
                add('should', slide, path,
                    f'The chart value {raw} has no fact behind it. Add it to facts.json '
                    'with a source, or list it in "lint_ok" if it is not a claim.',
                    f'Add a fact with value {raw} to facts.json, use "{{{{factName}}}}" '
                    'as the value, or list it in "lint_ok".')
            elif category == 'table':
                add('should', slide, path,
                    f'"{raw}" has no fact behind it. Add it to facts.json with a '
                    'source, or list it in "lint_ok" if it is not a claim.',
                    f'Add a fact with value {raw} to facts.json, or list "{raw}" in '
                    '"lint_ok" if it is not a claim.')
            else:
                add('should', slide, path,
                    f'The formula uses {raw}, which has no fact behind it.',
                    f'Add a fact for {raw} to facts.json and write its reference '
                    'in the formula, or list it in "lint_ok".')
        else:
            raws = []
            for item in items:
                if item['raw'] not in raws:
                    raws.append(item['raw'])
            path = bucket['root'] or items[0]['path']
            add('should', slide, path,
                f'These numbers on this slide have no fact behind them: '
                f'{", ".join(raws)}. Add them to facts.json with a source, or list '
                'them in "lint_ok" if they are not claims.',
                f'Add facts for {", ".join(raws)} to facts.json and use '
                '"{{factName}}" in the slide, or list them in "lint_ok".')

    # Target labels and x labels must agree with the number they mark
    for check in target_checks:
        level = label_conflict(check['label'], check['target'], lang, locale)
        if not level:
            continue
        add(level, check['slide'], check['path'],
            f'The target label "{check["label"]}" names a different number than '
            f'the target value {fmt_num(check["target"])}.',
            f'Write a label without a different number, or set "target.value" to '
            f'match "{check["label"]}".')
    for check in xlabel_checks:
        label = fill(check['text'], facts)
        tokens = numbers.number_tokens(label, locale)
        if not tokens:
            continue
        if any(numbers.candidates_match(t['candidates'], check['x']) for t in tokens):
            continue
        add('must', check['slide'], check['path'],
            f'The x label "{label}" does not match its x value {fmt_num(check["x"])}.',
            f'Write the label as "{fmt_num(check["x"])}" or a name without another '
            'number, or change the data point x.')
    for check in marker_checks:
        marker_x = claimed_number(check['x'])
        if marker_x is None:
            continue
        label = fill(check['label'], facts)
        level = label_conflict(label, marker_x, lang, locale)
        if not level:
            continue
        add(level, check['slide'], check['path'],
            f'The marker label "{label}" names a different number than its x value '
            f'{fmt_num(marker_x)}.',
            f'Write a label without a different number, or set "marker.x" to '
            f'match "{label}".')

    # Facts: sources, unused facts, unchecked, show, calc
    for key, fact in facts.items():
        if key.startswith('x_') or not isinstance(fact, dict):
            continue
        is_used = key in used
        source = fact.get('source')
        if source is None or (isinstance(source, str) and not source.strip()):
            add('must' if is_used else 'should', '-', f'facts.{key}.source',
                f'Fact "{key}" has no source.',
                f'Add "source": "..." to facts.{key} saying where the number comes from, or '
                'remove the fact.')
        status = fact.get('status')
        if not is_used and status == 'unchecked':
            add('should', '-', f'facts.{key}.status',
                f'Fact "{key}" has not been checked yet (status: unchecked).',
                'Check it against its source and set "status" to "checked" or "given", '
                'or stop using the fact.')
        if not is_used and status != 'background':
            add('should', '-', f'facts.{key}.status',
                f'Fact "{key}" is never used.',
                f'Use {fmt_braces(key)} on a slide, add "status": "background" to '
                f'facts.{key} if it is kept only for reference, or remove it.')
        value_num, value_dec = fact_value_numeric(fact, locale)
        show_num, show_dec = fact_show_numeric(fact, locale)
        show = fact.get('show')
        show_text = str(show) if show is not None else ''
        if value_num is not None and show is not None:
            if is_num(show):
                show_cands = [(float(show), numbers.decimals_of(show), 1)]
            else:
                show_cands = numbers.token_candidates(show_text, locale)
            if show_cands and not any(numbers.candidate_matches(c, value_num)
                                      for c in show_cands):
                level = 'must' if is_used else 'should'
                add(level, '-', f'facts.{key}.show',
                    f'The show text "{show_text}" for fact "{key}" does not match its '
                    f'value {fmt_num(value_num)}.',
                    f'Set "show" to a label that rounds to {fmt_num(value_num)} '
                    f'(for example "{fmt_num(value_num)}"), or change "value" to '
                    f'match "{show_text}".')
            if (isinstance(show, str) and numbers.locale_seps(locale)[1] == '.'
                    and abs(value_num - round(value_num)) < 1e-9
                    and re.search(r'\d{1,3}(?:,\d{3})+',
                                  numbers.normalize_digits(show_text))):
                level = 'must' if is_used else 'should'
                add(level, '-', f'facts.{key}.show',
                    f'The show text "{show_text}" for fact "{key}" groups digits '
                    'with commas; this language does not.',
                    f'Write the number with the separators of {locale}, or set '
                    '"show" without grouping.')
        calc = fact.get('calc')
        if isinstance(calc, str) and calc.strip():
            try:
                result = numbers.evaluate_calc(calc, numeric_facts)
            except numbers.CalcError as error:
                add('must', '-', f'facts.{key}.calc',
                    f'Fact "{key}" calc cannot be worked out: {error}',
                    f'Fix "calc" in facts.{key}: use numbers and {{{{factName}}}} references.')
                continue
            target = value_num if value_num is not None else show_num
            target_dec = value_dec if value_num is not None else show_dec
            if target is None:
                add('must', '-', f'facts.{key}.calc',
                    f'Fact "{key}" has "calc" but no numeric value to compare it with.',
                    'Add a numeric "value" or "show" to this fact.')
                continue
            tol = numbers._tolerance(target_dec or 0, 1) + 1e-6
            pct = '%' in show_text or '٪' in show_text
            ok = abs(result - target) <= tol
            if pct and abs(result * 100 - target) <= tol:
                ok = True
            if not ok:
                extra = (f' (that is {fmt_num(round(result * 100, 2))} in percent)'
                         if pct or abs(result) <= 1.5 else '')
                add('must', '-', f'facts.{key}.calc',
                    f'The calc "{calc}" for fact "{key}" gives {fmt_num(result)}{extra}, '
                    f'but "value" is {fmt_num(target)}.',
                    f'Change "value" and "show" of facts.{key} to agree with the calc, or '
                    'fix "calc".')

    # Per-slide checks
    titles_done = set()
    if isinstance(deck.get('title'), str):
        limit = words.title_limit(lang)
        title = fill(deck['title'], facts)
        if limit and len(title) > limit:
            add('should', 'cover', 'title',
                f'The title is {len(title)} characters; say the message in under {limit}.',
                f'Shorten the title to under {limit} characters, or move detail to "subtitle".')
        elif len(title) > 160:
            add('should', 'cover', 'title',
                f'The title is {len(title)} characters; it cannot fit on the slide.',
                'Shorten the title, or move detail to "subtitle".')
    if isinstance(brand, dict) and isinstance(brand.get('footer'), str):
        footer = fill(brand['footer'], facts)
        if len(footer) > 70:
            add('should', '-', 'brand.footer',
                f'The brand footer is {len(footer)} characters; it cannot fit on the '
                'slide.',
                'Keep the footer to 70 characters or fewer so it fits in every style.')

    def ok_list_for(slide):
        ok = list(deck_ok)
        if isinstance(slide.get('lint_ok'), list):
            ok += slide['lint_ok']
        return ok

    for slide, section, path, label in main_slides + backup_slides:
        t = slide.get('type')
        is_main = section is not None
        if t not in schema_mod.SLIDE_TYPES:
            continue
        limit = words.title_limit(lang)
        if isinstance(slide.get('title'), str):
            title = fill(slide['title'], facts)
            if limit and len(title) > limit:
                add('should', label, f'{path}.title',
                    f'The title is {len(title)} characters; say the message in under {limit}.',
                    f'Shorten the title to under {limit} characters, or move detail to '
                    '"text".')
            elif len(title) > 160:
                add('should', label, f'{path}.title',
                    f'The title is {len(title)} characters; it cannot fit on the slide.',
                    'Shorten the title, or move detail to "text".')
        count = slide_words.get(path, 0)
        lim = MAX_WORDS.get(t, 60)
        if count > lim:
            add('should', label, path,
                f'{count} words on one slide; the audience reads instead of listening. '
                f'Aim for under {lim}.',
                f'Cut the slide to under {lim} words.')
        if t in ('chart', 'compare', 'number', 'explore', 'table') and not slide.get('source'):
            raw_fields = {k: slide.get(k) for k in
                          ('data', 'series', 'number', 'a', 'b', 'columns', 'rows')
                          if k in slide}
            if re.search(r'\d', json.dumps(raw_fields, ensure_ascii=False)):
                ok = ok_list_for(slide)
                if not ok:
                    add('should', label, f'{path}.source',
                        'This slide shows numbers without a source line.',
                        'Add "source": "..." naming where the numbers come from, or '
                        'list non-claim numbers in "lint_ok".')
        if t == 'quiz':
            raw_opts = slide.get('options') if isinstance(slide.get('options'), list) else []
            opts = [fill(x, facts) for x in raw_opts if isinstance(x, str)]
            answer = slide.get('answer')
            if isinstance(answer, int) and not isinstance(answer, bool) \
                    and 0 <= answer < len(opts):
                rest = [len(x) for i, x in enumerate(opts) if i != answer]
                if rest and len(opts[answer]) > max(rest) * 1.25:
                    add('should', label, f'{path}.options[{answer}]',
                        'The right answer is clearly the longest one; people will guess it.',
                        'Shorten the right answer or make the wrong answers about as long.')
                if len({x.strip().lower() for x in opts}) != len(opts):
                    add('must', label, f'{path}.options',
                        'Two answers are the same.',
                        'Remove the repeated answer or make each one different.')
        if not is_main:
            continue
        notes_raw = slide.get('notes')
        notes_text = fill(notes_raw, facts).strip() if isinstance(notes_raw, str) else ''
        if len(notes_text.split()) < 3:
            add('should', label, f'{path}.notes',
                'The speaker notes are only one or two words.' if notes_text
                else 'No speaker notes.',
                'Add "notes" with what you will say on this slide.')
        else:
            if notes_text.lower().rstrip('.') == fill(slide.get('title', ''), facts).lower().rstrip('.'):
                add('should', label, f'{path}.notes',
                    'The notes only repeat the title.',
                    'Write what you will say about the title, not the title again.')
        if t == 'explore' and isinstance(slide.get('series'), list):
            letters = 'abcdefghijklmnopqrstuvwyz'
            say = fill(slide.get('say', ''), facts) if isinstance(slide.get('say'), str) else ''
            for i, series in enumerate(slide['series']):
                if not isinstance(series, dict) or i >= len(letters):
                    continue
                unit = fill(series.get('unit', ''), facts)
                unit = unit.strip() if isinstance(unit, str) else ''
                if not unit:
                    continue
                letter = letters[i]
                before = re.compile(re.escape(unit) + r'[\s\u00a0]*\{' + letter + r'\}',
                                    re.IGNORECASE)
                after = re.compile(r'\{' + letter + r'\}[\s\u00a0]*' + re.escape(unit),
                                   re.IGNORECASE)
                if before.search(say) or after.search(say):
                    add('should', label, f'{path}.series[{i}].unit',
                        f'The series unit "{unit}" is written again in "say"; the '
                        'readout will show it twice.',
                        f'Remove the unit from "say" around {{{letter}}}, or remove '
                        '"unit" from the series.')

    # A sample fact needs a sample or example note on the slide title or source
    sample_words = SAMPLE_WORDS.get(lang, SAMPLE_WORDS['en'])
    for slide, section, path, label, is_main, si, i in slide_roots:
        if not isinstance(slide, dict):
            continue
        visible = {k: v for k, v in slide.items() if k not in ('notes', 'id', 'type')}
        refs_in_slide = set(re.findall(
            r'\{\{([\w-]+)\}\}', json.dumps(visible, ensure_ascii=False)))
        sample_keys = sorted(key for key in refs_in_slide
                             if isinstance(facts.get(key), dict)
                             and facts[key].get('status') == 'sample')
        if not sample_keys:
            continue
        title = fill(slide.get('title', ''), facts) if isinstance(slide.get('title'), str) else ''
        source = fill(slide.get('source', ''), facts) if isinstance(slide.get('source'), str) else ''
        hay = (title + ' ' + source).lower()
        if any(word in hay for word in sample_words):
            continue
        add('should', label, f'{path}.source',
            f'The slide uses sample fact "{sample_keys[0]}", but neither the slide '
            'nor its source says sample or example.',
            f'Add to "source" that the data is a sample or example, or change the '
            f'status of fact "{sample_keys[0]}".')

    # One digit system for the whole deck
    arabic_places = []
    latin_places = []
    for entry in entries:
        systems = numbers.digit_systems(strip_refs(entry['text']))
        place = f'[{entry["slide"]}] {entry["path"]}'
        if 'arabic' in systems and place not in arabic_places:
            arabic_places.append(place)
        if 'latin' in systems and place not in latin_places:
            latin_places.append(place)
    if arabic_places and latin_places:
        def _places(items):
            shown = ', '.join(items[:4])
            return shown + (f' and {len(items) - 4} more' if len(items) > 4 else '')
        add('should', '-', 'digits',
            'The deck mixes Arabic-Indic digits ('
            f'{_places(arabic_places)}) and Latin digits ({_places(latin_places)}).',
            'Write the deck texts in one digit system, or set "digits" to "latin" '
            'or "arabic" to choose the language default.')

    # Audience moments, runs, quiz answer positions
    letters = []
    asks = 0
    for slide, section, path, label in main_slides:
        t = slide.get('type')
        if t in ('quiz', 'vote', 'explore'):
            asks += 1
        if t == 'quiz':
            answer = slide.get('answer')
            raw_opts = slide.get('options') if isinstance(slide.get('options'), list) else []
            if isinstance(answer, int) and not isinstance(answer, bool) \
                    and 0 <= answer < max(1, len(raw_opts)):
                letters.append(answer)
    if len(letters) >= 3 and len(set(letters)) == 1:
        add('should', '-', 'sections',
            f'Every quiz has the right answer at {"ABCD"[letters[0]]}.',
            'Move the right answer to a different position on some quizzes.')
    if len(main_slides) > 8 and asks == 0 and deck.get('formal_room') is not True:
        add('should', '-', 'sections',
            'Nobody in the room gets to do anything. Add one vote, quiz or slider.',
            'Add a vote, quiz or explore slide, or set "formal_room": true if the '
            'room is formal.')
    run = 1
    for a, b in zip(main_slides, main_slides[1:]):
        ta, tb = a[0].get('type'), b[0].get('type')
        run = run + 1 if ta == tb else 1
        if run == 3:
            add('should', b[3], b[2],
                f'Three "{tb}" slides in a row; the talk goes flat here.',
                'Break the run with another slide type or a section.')
    content = [item[0] for item in main_slides
               if item[0].get('type') not in ('cover', 'thanks', 'section', 'break')]
    text_only = [s for s in content if s.get('type') in TEXT_TYPES
                 and not s.get('art') and not s.get('image')]
    if len(content) >= 8 and len(text_only) * 2 > len(content):
        add('should', '-', 'sections',
            f'{len(text_only)} of {len(content)} slides are only text (lists, steps, tables, '
            'statements): the room reads more than it sees.',
            'Turn the main ideas into a chart, a diagram, a photo or a before and after; '
            'reference/drawing.md lists what to show for which kind of idea.')

    if len(content) >= 6 and main_slides[-1][0].get('type') not in CLOSING_TYPES:
        add('should', main_slides[-1][3], 'type',
            'The talk has no end slide: this one stays on the screen during the questions.',
            'Add a "thanks" slide with the decision you ask for or the one line to remember.')

    # Timing
    plan = timing.plan(deck, facts)
    style = plan['style']
    style_note = plan['style_note']
    mins = plan['total_seconds'] / 60.0
    goal = deck.get('minutes') if is_num(deck.get('minutes')) and deck.get('minutes') > 0 else None
    style_label = f'{style} ({style_note})' if style_note != 'set in deck' else style
    if goal:
        if mins > goal * 1.1:
            add('should', '-', 'minutes',
                f'About {mins:.0f} minutes by {style} for a {goal:g} minute slot. '
                'Cut slides or shorten the notes.',
                f'Cut about {max(1, round(mins - goal))} minutes of material, or raise '
                f'"minutes" to {round(mins)}.')
        elif mins < goal * 0.5:
            add('should', '-', 'minutes',
                f'About {mins:.0f} minutes of {style} for a {goal:g} minute slot. '
                'The talk is too short.',
                f'Add slides or notes, or lower "minutes" to about {max(1, round(mins))}.')
    short_raw = deck.get('short_minutes')
    short_minutes = float(short_raw) if is_num(short_raw) and short_raw > 0 else None
    short_mins = None
    if short_minutes is not None:
        has_optional = any(slide.get('optional') is True
                           for slide, _, _, _ in main_slides)
        short_mins = plan['short_seconds'] / 60.0
        if not has_optional:
            add('should', '-', 'short_minutes',
                'No slides are marked "optional", so the short version is the same length '
                'as the full talk.',
                'Add "optional": true to the slides left out of the short version, or '
                'remove "short_minutes".')
        elif short_mins > short_minutes * 1.1:
            add('should', '-', 'short_minutes',
                f'The short version is about {short_mins:.0f} minutes by {style} for a '
                f'{short_minutes:g} minute slot.',
                f'Mark more slides "optional" or raise "short_minutes" to about '
                f'{round(short_mins)}.')
        elif short_mins < short_minutes * 0.5:
            add('should', '-', 'short_minutes',
                f'The short version is about {short_mins:.0f} minutes of {style} for a '
                f'{short_minutes:g} minute slot; it is too short.',
                f'Keep more slides in the short version or lower "short_minutes" to about '
                f'{max(1, round(short_mins))}.')

    sections = deck.get('sections') if isinstance(deck.get('sections'), list) else []
    if goal and sections and all(isinstance(sec, dict) and is_num(sec.get('minutes'))
                                 for sec in sections):
        total_sec = sum(float(sec['minutes']) for sec in sections)
        if abs(total_sec - goal) > 0.01:
            add('should', '-', 'sections',
                f'Section minutes add up to {fmt_num(total_sec)} but the deck slot is '
                f'{fmt_num(goal)} minutes.',
                f'Change the section minutes so they add up to {fmt_num(goal)}, or change '
                '"minutes".')

    # Speaker split uses the same time model as the talk total
    speaker_minutes = {key: value / 60.0
                       for key, value in plan['speaker_seconds'].items()}
    speaker_display = {}
    for slide, section, path, label in main_slides:
        name = section.get('speaker') if isinstance(section, dict) else ''
        key = words.speaker_key(name)
        if key and key not in speaker_display:
            speaker_display[key] = words.speaker_display(name)
    if len(speaker_minutes) > 1:
        lo = min(speaker_minutes.values())
        hi = max(speaker_minutes.values())
        if hi > 2.5 * lo and lo > 0:
            parts = ', '.join(f'{speaker_display.get(k, k)} {v:.1f} min'
                              for k, v in sorted(speaker_minutes.items()))
            add('should', '-', 'sections',
                f'Speaking time is uneven: {parts}.',
                'Move slides between speakers or trim the longer part of the talk.')

    # Images referenced by the deck must exist beside deck.json
    def check_image(value, slide, path):
        if not isinstance(value, str) or not value.strip():
            return
        ref = value.strip()
        if ref.startswith(('data:', 'http://', 'https://')):
            return
        if not (folder / ref).is_file() and not (folder / unquote(ref)).is_file():
            add('must', slide, path,
                f'The image "{ref}" does not exist in the deck folder.',
                f'Put the picture at "{ref}" beside deck.json, or fix the path.')

    for slide, section, path, label in main_slides + backup_slides:
        check_image(slide.get('image'), label, f'{path}.image')
    if isinstance(brand, dict):
        for key in ('logo', 'logo_dark'):
            check_image(brand.get(key), '-', f'brand.{key}')
    if isinstance(deck.get('brand'), str) and deck['brand'].strip():
        if not (folder / deck['brand'].strip()).is_file():
            add('must', '-', 'brand',
                f'The brand file "{deck["brand"]}" does not exist in the deck folder.',
                f'Put "{deck["brand"]}" beside deck.json, or change "brand".')

    findings.sort(key=lambda f: f['level'] != 'must')
    info = {
        'slides': len(main_slides),
        'backup': len(backup_slides),
        'minutes': round(mins, 1),
        'audience moments': asks,
        'facts': len([k for k in facts if not str(k).startswith('x_')]),
        'timing': style_label,
    }
    if short_mins is not None:
        info['short minutes'] = round(short_mins, 1)
    return findings, info


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck')
    a.add_argument('--json')
    a = a.parse_args()
    findings, info = lint(a.deck)
    must = [x for x in findings if x['level'] == 'must']
    for x in findings:
        tag = 'MUST  ' if x['level'] == 'must' else 'should'
        print(f"{tag} [{x['slide']}] {x['path']}: {x['problem']} Fix: {x['fix']}")
    parts = []
    for key, value in info.items():
        if key == 'minutes':
            parts.append(f'about {value} minutes')
        elif key == 'timing':
            parts.append(f'timing {value}')
        else:
            parts.append(f'{value} {key}')
    print('\n' + ', '.join(parts))
    print(f'{len(must)} must be fixed, {len(findings) - len(must)} should be looked at.')
    if a.json:
        Path(a.json).write_text(json.dumps(findings, ensure_ascii=False, indent=2),
                                encoding='utf-8')
    sys.exit(1 if must else 0)


if __name__ == '__main__':
    run(main)
