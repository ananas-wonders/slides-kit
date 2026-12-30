"""One field table and validator for deck.json and facts.json.

validate(deck, facts) returns a list of findings.  Each finding has:
  level:   'must' or 'should'
  slide:   the slide id, or '-' for a deck or facts problem
  path:    where the problem is, such as sections[1].slides[2].options[0].head
  problem: what is wrong, in plain words
  fix:     what to write instead
"""
from __future__ import annotations

import difflib
import json
import math
import re
from pathlib import Path

try:
    from . import KIT
except ImportError:  # this file also runs on its own
    KIT = Path(__file__).resolve().parents[2]

SCHEMA_DIR = KIT / 'schema'
JSON_SCHEMA = 'https://json-schema.org/draft/2020-12/schema'

STATUSES = ('checked', 'given', 'unchecked', 'conflict', 'sample', 'background')
LEGACY_STATUS = {
    'confirmed': ('checked', 'Change "status" to "checked".'),
    'assumption': (
        'given',
        'Change "status" to "given", or to "sample" for an invented example.',
    ),
}

_LANG_CODES = """
aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co
cr cs cu cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl
gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg
ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk
ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps
pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta
te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za
zh zu iw in ji fil ckb prs
""".split()

LANGUAGES = frozenset(code.lower() for code in _LANG_CODES)
RTL_LANGS = frozenset({
    'ar', 'arc', 'azb', 'ckb', 'dv', 'fa', 'he', 'iw', 'khw', 'ks', 'lrc',
    'mzn', 'nqo', 'pnb', 'prs', 'ps', 'sd', 'syr', 'ug', 'ur', 'yi',
})

RESERVED_IDS = ('note', 'tl', 'stage')
ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]*$')
AUTO_ID_RE = re.compile(r'^s\d+$')
FACT_ID_RE = re.compile(r'^[A-Za-z0-9_-]+$')
LANG_RE = re.compile(r'^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$')
LOCALE_RE = re.compile(
    r'^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*(?:-u-nu-(?:latn|arab))?$')
HEX_COLOR_RE = re.compile(
    r'^(?:#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8}))?$'
)
REF_RE = re.compile(r'\{\{([\w-]+)\}\}')
REF_FULL_RE = re.compile(r'^\{\{[\w-]+\}\}$')
LET_NAME_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
EXPLORE_FUNCTIONS = frozenset({
    'min', 'max', 'abs', 'sqrt', 'exp', 'log', 'pow', 'round', 'floor', 'ceil',
})
PHOTO_TYPES = ('cover', 'statement', 'picture', 'thanks', 'quote', 'callouts')

FALLBACK_STYLES = (
    'bureau', 'control-room', 'editorial', 'night-line', 'stage', 'workshop',
)


def _load_styles():
    found = sorted(p.parent.name for p in KIT.glob('styles/*/style.css'))
    return tuple(found) if found else FALLBACK_STYLES


def _load_icons():
    try:
        data = json.loads((KIT / 'engine' / 'icons.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return frozenset(str(k) for k in data)


STYLES = _load_styles()
ICONS = _load_icons()


# ---------- field specs ----------

def text(**kw):
    return {'kind': 'text', **kw}


def number(**kw):
    return {'kind': 'number', **kw}


def integer(**kw):
    return {'kind': 'integer', **kw}


def boolean(**kw):
    return {'kind': 'bool', **kw}


def number_or_text(**kw):
    return {'kind': 'number_or_text', **kw}


def listing(items, **kw):
    return {'kind': 'list', 'items': items, **kw}


def obj(fields, **kw):
    return {'kind': 'object', 'fields': fields, **kw}


def pair(first, second, **kw):
    return {'kind': 'pair', 'first': first, 'second': second, **kw}


def required(spec, missing_fix):
    out = dict(spec)
    out['required'] = True
    out['missing_fix'] = missing_fix
    return out


def color():
    return {'kind': 'color'}


def choice_dir():
    return {'kind': 'dir'}


def style_name():
    return {'kind': 'style'}


def icon_name():
    return {'kind': 'icon'}


def language():
    return {'kind': 'lang'}


def locale_name():
    return {'kind': 'locale'}


def choice(*values):
    return {'kind': 'choice', 'values': values}


def brand_setting():
    return {'kind': 'brand'}


def number_or_ref(**kw):
    return {'kind': 'number_or_ref', **kw}


def cell():
    return {'kind': 'cell'}


def bar_values():
    return {'kind': 'bar_values'}


def formula_map():
    return {'kind': 'formula_map'}


POINT = pair(number_or_ref(), number_or_ref(), example='[2020, 4.1]', what='a point')
XLABEL = pair(number(), text(), example='[2020, "2020"]',
               what='an x label')

BRAND_FIELDS = {
    'accent': color(),
    'accent_text': color(),
    'logo': text(),
    'logo_alt': text(),
    'logo_dark': text(),
    'logo_everywhere': boolean(),
    'footer': text(),
}


VOTE_OPTION_FIELDS = {
    'head': text(
        required=True,
        missing_problem='A vote option needs "head" with the words shown on the card.',
        missing_fix='Add "head": "..." to this option.',
    ),
    'art': text(),
}

POINTS_ITEM = obj({
    'icon': icon_name(),
    'head': text(
        required=True,
        missing_fix='Add "head": "..." with the point in a few words.',
    ),
    'text': text(),
})

STEPS_ITEM = obj({
    'when': number_or_text(),
    'head': text(
        required=True,
        missing_fix='Add "head": "..." with the step in a few words.',
    ),
    'text': text(),
})

TABLE_HI = obj({
    'row': integer(min_value=0),
    'column': integer(min_value=0),
})

QUOTE_FIELDS = {
    'title': text(),
    'text': text(
        not_empty=True,
        missing_fix='Add "text": "..." with the words of the quote.',
    ),
    'who': text(
        required=True,
        not_empty=True,
        missing_fix='Add "who": "..." with the name of the person quoted.',
    ),
    'role': text(),
    'image': text(),
}

CALLOUT_ITEM = obj({
    'x': number(required=True, min_value=0, max_value=100,
                missing_fix='Add "x": 50 with the horizontal position from 0 to 100.'),
    'y': number(required=True, min_value=0, max_value=100,
                missing_fix='Add "y": 50 with the vertical position from 0 to 100.'),
    'text': text(
        required=True,
        missing_fix='Add "text": "..." with the callout label.',
    ),
})

CHART_TARGET = obj({
    'value': number_or_text(
        required=True,
        missing_fix='Add "value": 27 or "{{fact}}" for the target line.',
    ),
    'label': text(),
})

CHART_MARKER = obj({
    'x': number_or_ref(
        required=True,
        missing_fix='Add "x": 2020 or "{{fact}}" for the marked point.',
    ),
    'label': text(),
})

OPEN_FIELDS = {
    'text': text(),
    'guess': text(),
    'slide': text(),
}

COMPARE_SIDE = obj({
    'head': text(
        required=True,
        missing_fix='Add "head": "..." with the name of this side.',
    ),
    'value': number_or_text(
        required=True,
        missing_fix='Add "value": "..." with the number or word for this side.',
    ),
    'unit': text(),
    'text': text(),
})

CHART_BAR = obj({
    'label': text(
        required=True,
        missing_fix='Add "label": "..." with the name of this bar.',
    ),
    'value': number_or_ref(),
    'values': bar_values(),
    'show': number_or_text(),
    'hi': boolean(),
})

CHART_SERIES = obj({
    'name': text(
        required=True,
        missing_fix='Add "name": "..." with the line name.',
    ),
    'hi': boolean(),
    'dots': boolean(),
    'points': required(
        listing(POINT, min_items=1, count_word='points', item_word='point',
                rule='unique_x'),
        'Add "points": [[x, y], ...] with at least one point.',
    ),
})

EXPLORE_SERIES = obj({
    'name': text(
        required=True,
        missing_fix='Add "name": "..." with the line name.',
    ),
    'expr': text(),
    'let': formula_map(),
    'points': listing(POINT, min_items=1, count_word='points',
                      item_word='point', rule='unique_x'),
    'hi': boolean(),
    'dots': boolean(),
    'decimals': integer(min_value=0),
    'unit': text(),
}, rules=('explore_series',))

EXPLORE_X = obj({
    'label': text(),
    'min': number(
        required=True,
        missing_fix='Add "min": 0 with the lowest value of the slider.',
    ),
    'max': number(
        required=True,
        missing_fix='Add "max": 100 with the highest value of the slider.',
    ),
    'start': number(),
    'end': number(),
    'step': number(gt=0),
    'unit': text(),
    'decimals': integer(min_value=0),
}, rules=('explore_x',))

QA_ITEM = obj({
    'q': text(
        required=True,
        missing_fix='Add "q": "..." with the likely question.',
    ),
    'a': text(
        required=True,
        missing_fix='Add "a": "..." with the answer.',
    ),
})

def _word_fields():
    keys = []
    try:
        data = json.loads((KIT / 'engine' / 'words.json').read_text(encoding='utf-8'))
        keys.extend(str(key) for key in data if isinstance(key, str))
    except (OSError, ValueError):
        pass
    try:
        data = json.loads((KIT / 'scripts' / 'kit' / 'languages.json').read_text(encoding='utf-8'))
        keys.extend(str(key) for key in data.get('script_words', []) if isinstance(key, str))
    except (OSError, ValueError):
        pass
    return {key: text() for key in dict.fromkeys(keys)}


WORD_FIELDS = _word_fields()

COMMON_SLIDE_FIELDS = {
    'id': {'kind': 'id'},
    'notes': text(),
    'source': text(),
    'class': text(),
    'pace': number(
        min_value=0,
        description='Milliseconds between reveal steps; 0 means no waiting.',
    ),
    'lint_ok': listing(text(), count_word='texts'),
    'optional': boolean(),
    'image': text(),
    'image_alt': text(),
    'image_fit': choice('cover', 'contain'),
}

SECTION_FIELDS = {
    'title': text(
        required=True,
        missing_fix='Add "title": "..." with the section name.',
    ),
    'speaker': text(),
    'short': text(),
    'handover_line': text(),
    'handover': text(),
    'minutes': number(gt=0),
    'slides': {'kind': 'slides', 'required': True, 'min_items': 1},
}

DECK_FIELDS = {
    'title': text(
        required=True,
        missing_fix='Add "title": "..." at the top level of deck.json.',
    ),
    'subtitle': text(),
    'event': text(),
    'names': listing(text(), count_word='names'),
    'style': style_name(),
    'lang': language(),
    'dir': choice_dir(),
    'locale': locale_name(),
    'digits': choice('arabic', 'latin'),
    'minutes': number(
        gt=0,
        fix='Write the minutes as a number without quotes, such as 10.',
    ),
    'sections': {
        'kind': 'sections',
        'required': True,
        'min_items': 1,
        'missing_fix': 'Add "sections": [...] with 1 to 6 sections.',
    },
    'backup': {'kind': 'slides'},
    'qa': listing(QA_ITEM, count_word='questions', item_word='question'),
    'open': listing({'kind': 'open_item'}, count_word='points', item_word='point'),
    'accent': color(),
    'accent_text': color(),
    'words': obj(WORD_FIELDS),
    'handover': boolean(),
    'formal_room': boolean(
        description='The room is formal: no vote, quiz or slider is expected.',
    ),
    'brand': brand_setting(),
    'notes_style': choice('script', 'cues'),
    'short_minutes': number(gt=0),
    'words_per_minute': number(gt=0),
    'lint_ok': listing(text(), count_word='texts'),
}

FACT_FIELDS = {
    'value': number_or_text(value_fix='Write the value as a number such as 27.'),
    'show': number_or_text(),
    'claim': text(),
    'source': text(),
    'url': text(),
    'date': text(),
    'status': text(schema_enum=STATUSES),
    'calc': text(),
}


# Rules that check fields against each other.  Add them to a type entry below.
def _rule_statement(slide, path, label, findings):
    if not (_filled(slide, 'text') or _filled(slide, 'title')):
        _add(findings, 'must', label, path + '.text',
             'A statement slide needs a sentence in "text" (or "title").',
             'Add "text": "The sentence to show." to this slide.')


def _rule_chart(slide, path, label, findings):
    has_data = 'data' in slide and slide['data'] is not None
    has_series = 'series' in slide and slide['series'] is not None
    if not has_data and not has_series:
        _add(findings, 'must', label, path + '.data',
             'A chart slide needs "data" for bars or "series" for lines.',
             'Add "data": [...] with bars, or "series": [...] with lines.')
    elif has_data and has_series:
        _add(findings, 'must', label, path + '.series',
             'A chart slide takes "data" for bars or "series" for lines, not both.',
             'Remove "data" or "series" so only one is left.')
    rows = slide.get('data')
    if not isinstance(rows, list):
        return
    multi = slide.get('stack') is True or slide.get('group') is True
    keys = slide.get('keys')
    if multi:
        if isinstance(keys, list) and len(keys) > 4:
            _add(findings, 'must', label, path + '.keys',
                 f'"keys" has {len(keys)} names; grouped or stacked bars take at most 4.',
                 'Keep 4 or fewer keys.')
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            has_obj_values = isinstance(row.get('values'), dict)
            if not keys and not has_obj_values:
                _add(findings, 'must', label, path + '.keys',
                     'Grouped or stacked bars need "keys" naming each value.',
                     'Add "keys": ["First", "Second"] with the names of the values.')
            if 'values' not in row:
                _add(findings, 'must', label, f'{path}.data[{i}].values',
                     'This bar in a grouped or stacked chart needs "values".',
                     'Add "values": [10, 20] or "values": {"First": 10, "Second": 20}.')
    else:
        for i, row in enumerate(rows):
            if isinstance(row, dict) and 'value' not in row:
                _add(findings, 'must', label, f'{path}.data[{i}].value',
                     'This bar has no "value".',
                     'Add "value": 27 or "value": "{{fact}}" to this bar.')


def _rule_quiz(slide, path, label, findings):
    answer = slide.get('answer')
    options = slide.get('options')
    if not isinstance(options, list) or not options:
        return
    if not _whole_num(answer):
        return
    whole = int(answer)
    if not 0 <= whole < len(options):
        _add(findings, 'must', label, path + '.answer',
             f'"answer" is {whole}, but the options are numbered 0 to {len(options) - 1}.',
             'Count from 0: the first option is 0, the second is 1, and so on.')


def _rule_vote(slide, path, label, findings):
    example = slide.get('example')
    options = slide.get('options')
    if example is None or not isinstance(example, list):
        return
    if not isinstance(options, list):
        return
    if len(example) != len(options):
        _add(findings, 'must', label, path + '.example',
             f'The example votes have {len(example)} numbers, but there are {len(options)} options.',
             'Give one number for each option, in the same order.')


def _rule_picture(slide, path, label, findings):
    if not (_filled(slide, 'title') or _filled(slide, 'say')):
        _add(findings, 'must', label, path + '.title',
             'A picture slide needs a "title" or a "say" sentence.',
             'Add "title": "..." or "say": "...".')


def _rule_picture_art(slide, path, label, findings):
    if not (_filled(slide, 'art') or _filled(slide, 'image')):
        _add(findings, 'must', label, path + '.art',
             'A picture slide needs "art" or "image" naming the picture.',
             'Add "art": "name" or "image": "images/photo.jpg".')


def _rule_custom(slide, path, label, findings):
    if not (_filled(slide, 'html') or _filled(slide, 'part')):
        _add(findings, 'must', label, path + '.html',
             'A custom slide needs "html" or a "part" from custom.js.',
             'Add "html": "<p>...</p>" or "part": "name".')


def _rule_quote(slide, path, label, findings):
    if not (_filled(slide, 'text') or _filled(slide, 'title')):
        _add(findings, 'must', label, path + '.text',
             'A quote needs the words in "text" (or "title").',
             'Add "text": "..." with the words of the quote.')
    raw = slide.get('text') if _filled(slide, 'text') else slide.get('title')
    if isinstance(raw, str) and len(raw) > 320:
        _add(findings, 'should', label, path + '.text',
             f'The quote is {len(raw)} characters; a quote on a slide reads best under 320.',
             'Shorten the quotation, or put a paraphrase in a statement slide.')


def _rule_break(slide, path, label, findings):
    minutes = slide.get('minutes')
    if _finite_num(minutes) and minutes > 60:
        _add(findings, 'should', label, path + '.minutes',
             f'The break is {minutes:g} minutes; a pause over 60 minutes is a different session.',
             'Keep a break under 60 minutes, or split it into two sessions.')
    if not _filled(slide, 'text'):
        _add(findings, 'should', label, path + '.text',
             'The break has no "text" telling people what to do.',
             'Add "text": "..." with what to do during the break.')


def _rule_code(slide, path, label, findings):
    code = slide.get('code')
    if not isinstance(code, str):
        return
    lines = code.splitlines() or ['']
    if len(lines) > 14:
        _add(findings, 'should', label, path + '.code',
             f'The code has {len(lines)} lines; more than 14 will not fit at a readable size.',
             'Cut the snippet to 14 lines or fewer, or split it across two slides.')
    for i, line in enumerate(lines):
        if len(line) > 80:
            _add(findings, 'should', label, path + '.code',
                 f'Line {i + 1} is {len(line)} characters; keep code lines to 80 or fewer.',
                 'Shorten this line so the code fits without scrolling.')
            break
    marked = slide.get('lines')
    if isinstance(marked, list):
        for i, number in enumerate(marked):
            if _whole_num(number) and not 1 <= int(number) <= len(lines):
                _add(findings, 'must', label, f'{path}.lines[{i}]',
                     f'Line {int(number)} is highlighted, but the code has {len(lines)} lines.',
                     f'Use a line number from 1 to {len(lines)}.')
        if len(marked) > 3:
            _add(findings, 'should', label, path + '.lines',
                 f'{len(marked)} lines are highlighted; 3 or fewer keeps the point clear.',
                 'Highlight the 1 to 3 lines that matter.')


def _rule_callouts(slide, path, label, findings):
    items = slide.get('items')
    if not isinstance(items, list):
        return
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        text = item.get('text')
        if isinstance(text, str) and len(text) > 140:
            _add(findings, 'should', label, f'{path}.items[{i}].text',
                 f'Callout {i + 1} has {len(text)} characters; keep it under 140.',
                 'Shorten the callout text.')
    points = [(i, item) for i, item in enumerate(items)
              if isinstance(item, dict) and _finite_num(item.get('x'))
              and _finite_num(item.get('y'))]
    for a in range(len(points)):
        for b in range(a + 1, len(points)):
            i, one = points[a]
            j, two = points[b]
            if abs(one['x'] - two['x']) < 6 and abs(one['y'] - two['y']) < 6:
                _add(findings, 'should', label, path + '.items',
                     f'Callouts {i + 1} and {j + 1} sit close together; the marks may overlap.',
                     'Move one callout so the marks are easy to tell apart.')
                return


def _rule_table(slide, path, label, findings):
    columns = slide.get('columns')
    rows = slide.get('rows')
    if not (isinstance(columns, list) and isinstance(rows, list)):
        return
    want = len(columns)
    for i, row in enumerate(rows):
        if isinstance(row, list) and len(row) != want:
            _add(findings, 'must', label, f'{path}.rows[{i}]',
                 f'Row {i + 1} has {len(row)} cells, but the table has {want} columns.',
                 f'Give this row {want} cells so each column has one.')
    hi = slide.get('hi')
    if isinstance(hi, dict):
        if 'row' in hi and 'column' in hi:
            _add(findings, 'must', label, path + '.hi',
                 'A table highlight takes "row" or "column", not both.',
                 'Remove one of "row" or "column" from "hi".')
        row = hi.get('row')
        if _whole_num(row) and not 0 <= int(row) < len(rows):
            _add(findings, 'must', label, path + '.hi.row',
                 f'"hi.row" is {int(row)}, but the table has {len(rows)} rows '
                 f'(numbered 0 to {len(rows) - 1}).',
                 'Point "row" at a row that exists, counting from 0.')
        column = hi.get('column')
        if _whole_num(column) and not 0 <= int(column) < want:
            _add(findings, 'must', label, path + '.hi.column',
                 f'"hi.column" is {int(column)}, but the table has {want} columns '
                 f'(numbered 0 to {want - 1}).',
                 'Point "column" at a column that exists, counting from 0.')


# Slide types.  Adding a type is one table entry here.
SLIDE_TYPES = {
    'cover': {
        'fields': {
            'title': text(),
            'subtitle': text(),
            'left': text(),
            'right': text(),
            'art': text(),
        },
    },
    'section': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the section name.',
            ),
            'speaker': text(),
        },
    },
    'statement': {
        'fields': {
            'title': text(),
            'text': text(),
            'sub': text(),
            'art': text(),
        },
        'rules': (_rule_statement,),
    },
    'points': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'items': required(
                listing(POINTS_ITEM, min_items=2, max_items=6,
                        count_word='items', item_word='item'),
                'Add "items": [...] with 2 to 6 points.',
            ),
        },
    },
    'number': {
        'fields': {
            'title': text(),
            'number': number_or_text(
                required=True,
                missing_fix='Add "number": "..." with the number or {{fact}} to show.',
            ),
            'unit': text(),
            'text': text(),
        },
    },
    'compare': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'hi': choice('a', 'b', 'none'),
            'a': required(
                COMPARE_SIDE,
                'Add "a": { "head": "...", "value": "..." } for the first side.',
            ),
            'b': required(
                COMPARE_SIDE,
                'Add "b": { "head": "...", "value": "..." } for the second side.',
            ),
            'verdict': text(),
        },
    },
    'chart': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'caption': text(),
            'unit': text(),
            'data': listing(CHART_BAR, min_items=1, count_word='bars',
                            item_word='bar'),
            'series': listing(
                CHART_SERIES,
                min_items=1,
                count_word='lines',
                item_word='line',
                soft_max=4,
            ),
            'say': text(),
            'xunit': text(),
            'xlabels': listing(XLABEL, count_word='labels', item_word='label'),
            'max': number(),
            'ticks': boolean(),
            'decimals': integer(min_value=0),
            'sideways': boolean(),
            'highlight': text(),
            'stack': boolean(),
            'group': boolean(),
            'keys': listing(text(), count_word='keys', item_word='key'),
            'target': CHART_TARGET,
            'xformat': choice('year'),
            'mirror_time': boolean(),
            'dots': boolean(),
            'marker': CHART_MARKER,
        },
        'rules': (_rule_chart,),
    },
    'explore': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'caption': text(),
            'x': required(
                EXPLORE_X,
                'Add "x": { "min": 0, "max": 100 } with the slider range.',
            ),
            'series': required(
                listing(
                    EXPLORE_SERIES,
                    min_items=1,
                    count_word='lines',
                    item_word='line',
                    soft_max=4,
                ),
                'Add "series": [...] with at least one line.',
            ),
            'say': text(
                required=True,
                missing_fix='Add "say": "..." with the sentence that changes.',
            ),
        },
    },
    'quiz': {
        'fields': {
            'title': text(),
            'question': text(
                required=True,
                missing_fix='Add "question": "..." with the question.',
            ),
            'options': required(
                listing(text(not_empty=True), min_items=2, max_items=4,
                        count_word='options', item_word='option'),
                'Add "options": ["...", "..."] with 2 to 4 answers.',
            ),
            'answer': integer(
                required=True,
                fix='Set "answer" to the position of the right answer, counting from 0.',
                missing_fix='Add "answer": 0 (the position of the right answer, counting from 0).',
            ),
            'why': text(
                required=True,
                missing_fix='Add "why": "..." to explain the answer.',
            ),
            'seconds': integer(min_value=0),
        },
        'rules': (_rule_quiz,),
    },
    'vote': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'options': required(
                listing({'kind': 'vote_option'}, min_items=2, max_items=4,
                        count_word='options', item_word='option'),
                'Add "options": ["...", "..."] with 2 to 4 choices.',
            ),
            'example': listing(number(min_value=0), count_word='numbers',
                               item_word='number'),
            'verdict': text(
                required=True,
                missing_fix='Add "verdict": "..." with the result of the vote.',
            ),
        },
        'rules': (_rule_vote,),
    },
    'steps': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'items': required(
                listing(STEPS_ITEM, min_items=2, max_items=6,
                        count_word='items', item_word='item'),
                'Add "items": [...] with 2 to 6 steps.',
            ),
        },
    },
    'picture': {
        'fields': {
            'title': text(),
            'art': text(),
            'say': text(),
        },
        'rules': (_rule_picture, _rule_picture_art),
    },
    'thanks': {
        'fields': {
            'title': text(),
            'text': text(),
            'art': text(),
        },
    },
    'table': {
        'fields': {
            'title': text(
                required=True,
                missing_fix='Add "title": "..." with the main message.',
            ),
            'columns': required(
                listing(text(), min_items=1, max_items=6, count_word='columns',
                        item_word='column'),
                'Add "columns": ["...", ...] with the column headings.',
            ),
            'rows': required(
                listing(listing(cell(), count_word='cells'),
                        min_items=1, max_items=8, count_word='rows', item_word='row'),
                'Add "rows": [["...", ...], ...] with the table cells.',
            ),
            'hi': TABLE_HI,
        },
        'rules': (_rule_table,),
    },
    'quote': {
        'fields': QUOTE_FIELDS,
        'rules': (_rule_quote,),
    },
    'break': {
        'fields': {
            'title': text(),
            'minutes': number(
                required=True,
                gt=0,
                missing_fix='Add "minutes": 5 with how long the break lasts.',
            ),
            'text': text(),
        },
        'rules': (_rule_break,),
    },
    'code': {
        'fields': {
            'title': text(),
            'code': text(
                required=True,
                not_empty=True,
                missing_fix='Add "code": "..." with the code to show.',
            ),
            'language': text(),
            'lines': listing(integer(min_value=1), count_word='lines',
                             item_word='line'),
        },
        'rules': (_rule_code,),
    },
    'callouts': {
        'fields': {
            'title': text(),
            'image': text(
                required=True,
                missing_fix='Add "image": "images/..." with the screenshot.',
            ),
            'image_alt': text(),
            'items': required(
                listing(CALLOUT_ITEM, min_items=1, max_items=6, count_word='callouts',
                        item_word='callout'),
                'Add "items": [{"x": 50, "y": 50, "text": "..."}] with the callouts.',
            ),
        },
        'rules': (_rule_callouts,),
    },
    'custom': {
        'fields': {
            'title': text(),
            'html': text(),
            'part': text(),
        },
        'rules': (_rule_custom,),
    },
}


# ---------- clearing helpers ----------

def _language_dir(lang):
    """Direction supplied by the kit's language table, if the language is known."""
    import json as _json
    try:
        data = _json.loads(
            (KIT / 'scripts' / 'kit' / 'languages.json').read_text(encoding='utf-8'))
        entry = data.get('languages', {}).get(str(lang).lower().split('-')[0])
        return entry.get('dir') if isinstance(entry, dict) else None
    except (OSError, ValueError):
        return None


def _add(findings, level, slide, path, problem, fix):
    findings.append({
        'level': level,
        'slide': slide if isinstance(slide, str) and slide else '-',
        'path': path,
        'problem': problem,
        'fix': fix,
    })


def _what(value):
    if value is None:
        return 'empty (null)'
    if isinstance(value, bool):
        return 'true or false'
    if isinstance(value, (int, float)):
        return 'a number'
    if isinstance(value, str):
        return 'text'
    if isinstance(value, list):
        return 'a list'
    if isinstance(value, dict):
        return 'an object'
    return type(value).__name__


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite_num(value):
    if not _is_num(value):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _whole_num(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value) and value.is_integer()


def _usable(value):
    return value is not None and value != ''


def _filled(obj_value, key):
    value = obj_value.get(key)
    if isinstance(value, str):
        return value.strip() != ''
    return value is not None and value != '' and value != []


def _suggest(name, choices):
    names = sorted(str(c) for c in set(choices))
    matches = difflib.get_close_matches(str(name), names, n=1, cutoff=0.6)
    return matches[0] if matches else None


def _join(path, key):
    return key if not path else path + '.' + key


def _label(prefix, key):
    return key if not prefix else prefix + '.' + key


def _check_spec(value, spec, path, name, slide, findings):
    kind = spec['kind']

    if kind == 'text':
        if not isinstance(value, str):
            fix = spec.get('fix', 'Write the words inside double quotes, such as "Hello".')
            _add(findings, 'must', slide, path,
                 f'"{name}" must be text in quotes, but it is {_what(value)}.', fix)
            return
        if (spec.get('required') or spec.get('not_empty')) and not value.strip():
            fix = spec.get('empty_fix', f'Write the words for "{name}".')
            _add(findings, 'must', slide, path, f'"{name}" is empty.', fix)
            return
        return

    if kind == 'choice':
        values = spec['values']
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be text, but it is {_what(value)}.',
                 'Write one of: ' + ', '.join(values) + '.')
            return
        if value not in values:
            suggestion = _suggest(value, values)
            fix = 'Write one of: ' + ', '.join(values) + '.'
            if suggestion:
                fix = f'Did you mean "{suggestion}"? ' + fix
            _add(findings, 'must', slide, path,
                 f'"{name}" is "{value}", which is not one of the choices.', fix)
        return

    if kind == 'brand':
        if isinstance(value, str):
            if not value.strip():
                _add(findings, 'must', slide, path,
                     '"brand" is empty.', 'Write a brand file name, or remove "brand".')
            return
        if isinstance(value, dict):
            _check_fields(value, BRAND_FIELDS, path, name, slide, findings)
            return
        _add(findings, 'must', slide, path,
             f'"brand" must be an object of settings or a file name, but it is {_what(value)}.',
             'Write "brand": { "accent": "#0A6E5C", "footer": "..." }, or '
             '"brand": "brand.json".')
        return

    if kind == 'number_or_ref':
        if isinstance(value, str):
            if not REF_FULL_RE.match(value.strip()):
                _add(findings, 'must', slide, path,
                     f'"{name}" must be a number or a fact reference like "{{{{wait}}}}", '
                     f'but it is "{value}".',
                     f'Write "value": 27 (without quotes), or "value": "{{{{factName}}}}".')
            return
        if not _is_num(value):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a number or a fact reference, but it is {_what(value)}.',
                 'Write "value": 27, or "value": "{{factName}}".')
            return
        if not _finite_num(value):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a finite number, not {value}.',
                 'Write a normal number such as 27.')
        return

    if kind == 'cell':
        if isinstance(value, str):
            return
        if _finite_num(value):
            return
        _add(findings, 'must', slide, path,
             f'Each table cell must be text or a number, but it is {_what(value)}.',
             'Write the cell as "text" or as a number such as 27.')
        return

    if kind == 'formula_map':
        if not isinstance(value, dict):
            _add(findings, 'must', slide, path,
                 f'"let" must be an object of named formulas, but it is {_what(value)}.',
                 'Write "let": { "r": "x/100", "a": "3*r" }.')
            return
        for key_name, formula in value.items():
            name_text = str(key_name)
            if name_text == 'x' or name_text in EXPLORE_FUNCTIONS \
                    or not LET_NAME_RE.match(name_text):
                _add(findings, 'must', slide, f'{path}.{name_text}',
                     f'Bad "let" name "{name_text}"; use a plain name other than x '
                     'and the function names.',
                     'Use letters, digits or _ starting with a letter or _, '
                     'not x or min, max, abs, sqrt, exp, log, pow, round, floor, ceil.')
                continue
            if not isinstance(formula, str):
                _add(findings, 'must', slide, f'{path}.{key_name}',
                     f'The formula "{key_name}" must be text, but it is {_what(formula)}.',
                     f'Write "{key_name}": "x/100" in quotes.')
        return

    if kind == 'bar_values':
        if isinstance(value, list):
            items = list(enumerate(value))
        elif isinstance(value, dict):
            items = list(value.items())
        else:
            _add(findings, 'must', slide, path,
                 f'"values" must be a list or an object, but it is {_what(value)}.',
                 'Write "values": [10, 20] or "values": {"First": 10, "Second": 20}.')
            return
        for key, item in items:
            label = f'{name}[{key}]' if isinstance(key, int) else f'{name}.{key}'
            if isinstance(item, str):
                if not REF_FULL_RE.match(item.strip()):
                    _add(findings, 'must', slide, path + f'[{key}]' if isinstance(key, int)
                         else path + f'.{key}',
                         f'{label} must be a number or a fact reference like "{{{{wait}}}}", '
                         f'but it is "{item}".',
                         'Write 27, or "{{factName}}".')
            elif not _finite_num(item):
                _add(findings, 'must', slide,
                     path + f'[{key}]' if isinstance(key, int) else path + f'.{key}',
                     f'{label} must be a number or a fact reference, but it is {_what(item)}.',
                     'Write 27, or "{{factName}}".')
        return

    if kind == 'number':
        if not _is_num(value):
            fix = spec.get('fix', 'Write it as a number without quotes, such as 10.')
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a number, but it is {_what(value)}.', fix)
            return
        if not _finite_num(value):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a finite number, not {value}.',
                 'Write a normal number such as 10.')
            return
        if 'gt' in spec and not value > spec['gt']:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be greater than {spec["gt"]}.',
                 f'Write a number greater than {spec["gt"]}.')
            return
        if 'min_value' in spec and value < spec['min_value']:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {spec["min_value"]} or more.',
                 f'Write a number {spec["min_value"]} or more.')
            return
        if 'max_value' in spec and value > spec['max_value']:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {spec["max_value"]} or less.',
                 f'Write a number {spec["max_value"]} or less.')
            return
        return

    if kind == 'integer':
        if not _whole_num(value):
            fix = spec.get('fix', 'Write a whole number such as 1, without quotes.')
            if _is_num(value) and not _finite_num(value):
                problem = f'"{name}" must be a finite whole number, not {value}.'
            else:
                problem = f'"{name}" must be a whole number, but it is {_what(value)}.'
            _add(findings, 'must', slide, path, problem, fix)
            return
        whole = int(value)
        if 'min_value' in spec and whole < spec['min_value']:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {spec["min_value"]} or more.',
                 f'Write a whole number {spec["min_value"]} or more.')
            return
        if 'max_value' in spec and whole > spec['max_value']:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {spec["max_value"]} or less.',
                 f'Write a whole number {spec["max_value"]} or less.')
            return
        return

    if kind == 'bool':
        if not isinstance(value, bool):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be true or false, but it is {_what(value)}.',
                 'Write true or false without quotes.')
        return

    if kind == 'number_or_text':
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            fix = spec.get(
                'fix',
                'Write a number like 27, or text like "{{saved}}" in quotes.',
            )
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a number or text, but it is {_what(value)}.', fix)
            return
        if isinstance(value, str):
            if (spec.get('required') or spec.get('not_empty')) and not value.strip():
                fix = spec.get('empty_fix', f'Write the words or number for "{name}".')
                _add(findings, 'must', slide, path, f'"{name}" is empty.', fix)
            return
        if not _finite_num(value):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a finite number, not {value}.',
                 spec.get('value_fix', 'Write a normal number such as 27.'))
        return

    if kind == 'color':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a hex colour like "#0A6E5C", but it is {_what(value)}.',
                 'Write a hex colour in quotes, such as "#0A6E5C".')
            return
        if not HEX_COLOR_RE.match(value):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a hex colour like "#0A6E5C", not "{value}".',
                 'Use a hex colour with # and 3 or 6 digits, such as "#0A6E5C".')
        return

    if kind == 'style':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"style" must be text, but it is {_what(value)}.',
                 'Write a style name in quotes, such as "bureau".')
            return
        if value not in STYLES:
            suggestion = _suggest(value, STYLES)
            fix = 'Choose one of: ' + ', '.join(STYLES) + '.'
            if suggestion:
                fix = f'Did you mean "{suggestion}"? ' + fix
            _add(findings, 'must', slide, path,
                 f'There is no style "{value}".', fix)
        return

    if kind == 'icon':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"icon" must be text, but it is {_what(value)}.',
                 'Write an icon name in quotes, such as "check".')
            return
        if ICONS is not None and value not in ICONS:
            suggestion = _suggest(value, ICONS)
            fix = 'Choose an icon name from engine/icons.json, or remove "icon".'
            if suggestion:
                fix = f'Did you mean "{suggestion}"? ' + fix
            _add(findings, 'must', slide, path,
                 f'There is no icon called "{value}".', fix)
        return

    if kind == 'lang':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"lang" must be a language code in quotes, but it is {_what(value)}.',
                 'Write a code such as "en", "ar" or "de".')
            return
        if not LANG_RE.match(value):
            _add(findings, 'must', slide, path,
                 f'"{value}" is not a language code.',
                 'Use a language code like "en", "ar" or "de-DE".')
            return
        primary = value.split('-')[0].lower()
        if primary not in LANGUAGES:
            _add(findings, 'must', slide, path,
                 f'"{value}" is not a known language.',
                 'Use a two-letter language code such as "en", "ar", "fr" or "de".')
        return

    if kind == 'locale':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"locale" must be text in quotes, but it is {_what(value)}.',
                 'Write a locale such as "de-DE" or "en-US".')
            return
        if not LOCALE_RE.match(value):
            _add(findings, 'must', slide, path,
                 f'"{value}" is not a locale name.',
                 'Use a locale such as "de-DE" or "en-US".')
            return
        if value.split('-')[0].lower() not in LANGUAGES:
            _add(findings, 'must', slide, path,
                 f'"{value}" is not a known language.',
                 'Use a locale such as "de-DE" or "en-US".')
        return

    if kind == 'dir':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"dir" must be "ltr" or "rtl", but it is {_what(value)}.',
                 'Write "ltr" for left to right or "rtl" for right to left.')
            return
        if value not in ('ltr', 'rtl'):
            fix = 'Write "ltr" for left to right or "rtl" for right to left.'
            if value.lower() in ('ltr', 'rtl'):
                fix = f'Did you mean "{value.lower()}"? ' + fix
            _add(findings, 'must', slide, path,
                 f'"dir" must be "ltr" or "rtl", not "{value}".', fix)
        return

    if kind == 'id':
        if not isinstance(value, str):
            _add(findings, 'must', slide, path,
                 f'"id" must be text, but it is {_what(value)}.',
                 'Write a short id in quotes, such as "intro".')
        return

    if kind == 'list':
        if not isinstance(value, list):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be a list in square brackets, but it is {_what(value)}.',
                 'Put the entries inside [ ] with commas between them.')
            return
        count = len(value)
        low = spec.get('min_items')
        high = spec.get('max_items')
        word = spec.get('count_word', 'items')
        item_word = spec.get('item_word', word)
        if low is not None and high is not None and not (low <= count <= high):
            _add(findings, 'must', slide, path,
                 f'"{name}" takes {low} to {high} {word}; this has {count}.',
                 f'Use between {low} and {high} {word}.')
        elif low is not None and count < low:
            if low == 1:
                _add(findings, 'must', slide, path,
                     f'"{name}" is empty; it needs at least one {item_word}.',
                     f'Add at least one {item_word}.')
            else:
                _add(findings, 'must', slide, path,
                     f'"{name}" needs at least {low} {word}; this has {count}.',
                     f'Add at least {low} {word}.')
        elif high is not None and count > high:
            _add(findings, 'must', slide, path,
                 f'"{name}" takes at most {high} {word}; this has {count}.',
                 f'Keep {high} or fewer {word}.')
        soft_high = spec.get('soft_max')
        if soft_high is not None and count > soft_high:
            _add(findings, 'should', slide, path,
                 f'"{name}" has {count} {word}; more than {soft_high} is hard to read.',
                 f'Keep {soft_high} or fewer {word}.')
        item_spec = spec.get('items')
        if item_spec is not None:
            for i, item in enumerate(value):
                _check_spec(item, item_spec, f'{path}[{i}]',
                            f'{name}[{i}]', slide, findings)
        rule = spec.get('rule')
        if rule:
            _run_rule(rule, value, path, name, slide, findings)
        return

    if kind == 'object':
        if not isinstance(value, dict):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be an object in curly braces, but it is {_what(value)}.',
                 'Write it as { "field": "..." } with the field names in quotes.')
            return
        _check_fields(value, spec['fields'], path, name, slide, findings)
        for rule in spec.get('rules', ()):
            _run_rule(rule, value, path, name, slide, findings)
        return

    if kind == 'pair':
        example = spec.get('example', '[x, y]')
        what = spec.get('what', 'a pair')
        if not isinstance(value, list):
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {what}, like {example}, but it is {_what(value)}.',
                 f'Write it as {example}.')
            return
        if len(value) != 2:
            _add(findings, 'must', slide, path,
                 f'"{name}" must be {what} with exactly two parts, like {example}; it has {len(value)}.',
                 f'Write it as {example}.')
            return
        _check_spec(value[0], spec['first'], f'{path}[0]', f'{name}[0]',
                    slide, findings)
        _check_spec(value[1], spec['second'], f'{path}[1]', f'{name}[1]',
                    slide, findings)
        return

    if kind == 'vote_option':
        if isinstance(value, str):
            if not value.strip():
                _add(findings, 'must', slide, path,
                     'This vote option is empty.',
                     'Write the words for the option, such as "One shared line".')
            return
        if isinstance(value, dict):
            _check_fields(value, VOTE_OPTION_FIELDS, path, name, slide, findings)
            return
        _add(findings, 'must', slide, path,
             f'Each vote option must be text or an object with "head", but it is {_what(value)}.',
             'Write "Option text" or { "head": "Option text" }.')
        return

    if kind == 'open_item':
        if isinstance(value, str):
            if not value.strip():
                _add(findings, 'must', slide, path, 'This open point is empty.',
                     'Write the question or claim as text.')
            return
        if isinstance(value, dict):
            _check_fields(value, OPEN_FIELDS, path, name, slide, findings)
            if not _filled(value, 'text'):
                _add(findings, 'must', slide, path + '.text',
                     'This open point has no "text".',
                     'Add "text": "..." with the question or claim.')
            return
        _add(findings, 'must', slide, path,
             f'An open point must be text or an object with "text", but it is {_what(value)}.',
             'Write "The email says 5" or { "text": "...", "guess": "..." }.')
        return

    if kind in ('sections', 'slides'):
        return

    if kind == 'any':
        return


def _check_fields(value, fields, path, label, slide, findings,
                  check_unknown=True, extra_allowed=()):
    for key, spec in fields.items():
        child_path = _join(path, key)
        child_label = _label(label, key)
        if key not in value:
            if spec.get('required'):
                problem = spec.get(
                    'missing_problem',
                    f'"{key}" is needed here, but it is missing.',
                )
                fix = spec.get('missing_fix', f'Add "{key}" here.')
                _add(findings, 'must', slide, child_path, problem, fix)
            continue
        _check_spec(value[key], spec, child_path, child_label, slide, findings)
    if check_unknown:
        allowed = set(fields) | set(extra_allowed)
        for key in value:
            if key in allowed:
                continue
            if isinstance(key, str) and key.startswith('x_'):
                continue
            key_name = key if isinstance(key, str) else str(key)
            suggestion = _suggest(key_name, allowed)
            if suggestion:
                problem = f'There is no field "{key_name}" here. Did you mean "{suggestion}"?'
                fix = f'Change "{key_name}" to "{suggestion}".'
            else:
                problem = f'There is no field "{key_name}" here.'
                fix = f'Remove "{key_name}", or check the spelling against reference/deck.md.'
            _add(findings, 'must', slide, _join(path, key_name), problem, fix)


# ---------- rules shared by types and nested items ----------

def _run_rule(rule, value, path, name, slide, findings):
    if rule == 'unique_x':
        _rule_unique_x(value, path, slide, findings)
    elif rule == 'explore_series':
        _rule_explore_series(value, path, slide, findings)
    elif rule == 'explore_x':
        _rule_explore_x(value, path, slide, findings)


def _rule_unique_x(points, path, slide, findings):
    if not isinstance(points, list):
        return
    seen = {}
    for i, point in enumerate(points):
        if not (isinstance(point, list) and len(point) == 2):
            continue
        x = point[0]
        if not _finite_num(x):
            continue
        if x in seen:
            _add(findings, 'must', slide, f'{path}[{i}]',
                 f'This line has two points with the same x value ({x}).',
                 'Change or remove one point so every x value appears once.')
        else:
            seen[x] = i


def _rule_explore_series(value, path, slide, findings):
    has_expr = 'expr' in value and value['expr'] not in (None, '')
    has_points = 'points' in value and value['points'] is not None
    if not has_expr and not has_points:
        _add(findings, 'must', slide, path + '.expr',
             'An explore line needs "expr" (a formula in x) or "points" (a list of [x, y] pairs).',
             'Add "expr": "6*x" or "points": [[0, 0], [10, 6]] to this line.')
    elif has_expr and has_points:
        _add(findings, 'should', slide, path + '.expr',
             'This explore line has both "expr" and "points"; "points" is used and "expr" is ignored.',
             'Remove "expr" or "points".')


def _rule_explore_x(value, path, slide, findings):
    low = value.get('min')
    high = value.get('max')
    if not (_finite_num(low) and _finite_num(high)):
        return
    if low >= high:
        _add(findings, 'must', slide, path + '.max',
             f'"x.max" ({high}) must be larger than "x.min" ({low}).',
             'Set "max" to a number larger than "min".')
        return
    for key in ('start', 'end'):
        point = value.get(key)
        if _finite_num(point) and not (low <= point <= high):
            _add(findings, 'should', slide, f'{path}.{key}',
                 f'"x.{key}" ({point}) is outside the slider range {low} to {high}.',
                 f'Set "{key}" between {low} and {high}.')


# ---------- deck, sections, slides, facts ----------

def _slide_label(slide):
    if isinstance(slide, dict):
        sid = slide.get('id')
        if isinstance(sid, str) and sid:
            return sid
    return '-'


def _validate_slide(slide, path, seen_ids, findings):
    if not isinstance(slide, dict):
        _add(findings, 'must', '-', path,
             'This slide must be an object with a "type" and its fields.',
             'Write the slide as { "type": "..." } with fields from reference/deck.md.')
        return
    sid = slide.get('id')
    label = sid if isinstance(sid, str) and sid else '-'
    if isinstance(sid, str):
        if sid == '':
            _add(findings, 'should', label, path + '.id',
                 'The slide "id" is empty.',
                 'Write a short id such as "intro", or remove "id".')
        elif sid in RESERVED_IDS:
            _add(findings, 'should', label, path + '.id',
                 f'The id "{sid}" is also used by the page itself.',
                 'Choose a different id such as "intro".')
        elif AUTO_ID_RE.match(sid):
            _add(findings, 'should', label, path + '.id',
                 f'The id "{sid}" looks like an automatic id for a slide without an id.',
                 'Choose a different id, or leave "id" out of this slide.')
        elif not ID_RE.match(sid):
            _add(findings, 'should', label, path + '.id',
                 f'The id "{sid}" is awkward in a web address.',
                 'Use letters, digits, hyphens and underscores, with no spaces or slashes '
                 '(for example "my-slide"), or leave "id" out.')
        if sid:
            if sid in seen_ids:
                _add(findings, 'must', label, path + '.id',
                     f'Two slides share the id "{sid}".',
                     'Change one of them to a different id.')
            else:
                seen_ids[sid] = path
    slide_type = slide.get('type')
    check_unknown = True
    if 'type' not in slide:
        _add(findings, 'must', label, path + '.type',
             'This slide has no "type".',
             'Add "type": one of ' + ', '.join(sorted(SLIDE_TYPES)) + '.')
        fields = dict(COMMON_SLIDE_FIELDS)
        rules = ()
        check_unknown = False
    elif not isinstance(slide_type, str):
        _add(findings, 'must', label, path + '.type',
             f'"type" must be text such as "statement", but it is {_what(slide_type)}.',
             'Write the slide type in quotes, such as "statement".')
        fields = dict(COMMON_SLIDE_FIELDS)
        rules = ()
        check_unknown = False
    elif slide_type not in SLIDE_TYPES:
        suggestion = _suggest(slide_type, SLIDE_TYPES)
        fix = 'Use one of: ' + ', '.join(sorted(SLIDE_TYPES)) + '.'
        if suggestion:
            fix = f'Did you mean "{suggestion}"? ' + fix
        _add(findings, 'must', label, path + '.type',
             f'Unknown slide type "{slide_type}".', fix)
        fields = dict(COMMON_SLIDE_FIELDS)
        rules = ()
        check_unknown = False
    else:
        entry = SLIDE_TYPES[slide_type]
        fields = dict(COMMON_SLIDE_FIELDS)
        fields.update(entry.get('fields', {}))
        rules = entry.get('rules', ())
    _check_fields(slide, fields, path, '', label, findings,
                  check_unknown=check_unknown, extra_allowed=('type',))
    for rule in rules:
        rule(slide, path, label, findings)
    if _filled(slide, 'image') and not _filled(slide, 'image_alt'):
        _add(findings, 'must', label, path + '.image_alt',
             'An "image" needs "image_alt" text describing the picture.',
             'Add "image_alt": "..." saying what the picture shows.')
    if (_filled(slide, 'image') and isinstance(slide_type, str)
            and slide_type in SLIDE_TYPES and slide_type not in PHOTO_TYPES):
        _add(findings, 'should', label, path + '.image',
             f'"image" is not shown on a "{slide_type}" slide.',
             'Remove "image", or use a type that shows pictures: '
             + ', '.join(PHOTO_TYPES) + '.')


def _validate_section(section, path, seen_ids, findings):
    if not isinstance(section, dict):
        _add(findings, 'must', '-', path,
             'Each section must be an object with a title and slides.',
             'Write the section as { "title": "...", "slides": [...] }.')
        return
    _check_fields(section, SECTION_FIELDS, path, '', '-', findings)
    if 'slides' not in section:
        return
    slides = section['slides']
    if not isinstance(slides, list):
        _add(findings, 'must', '-', path + '.slides',
             '"slides" must be a list of slides in square brackets.',
             'Put the slides inside [ ] with commas between them.')
        return
    if not slides:
        _add(findings, 'must', '-', path + '.slides',
             'This section has no slides.',
             'Add at least one slide to "slides".')
    for i, slide in enumerate(slides):
        _validate_slide(slide, f'{path}.slides[{i}]', seen_ids, findings)


def _validate_deck(deck, findings):
    if not isinstance(deck, dict):
        _add(findings, 'must', '-', 'deck',
             'deck.json must be an object with a title and sections.',
             'Write deck.json as { "title": "...", "sections": [...] }.')
        return
    _check_fields(deck, DECK_FIELDS, '', '', '-', findings)
    seen_ids = {}
    if 'sections' in deck:
        sections = deck['sections']
        if not isinstance(sections, list):
            _add(findings, 'must', '-', 'sections',
                 '"sections" must be a list of sections in square brackets.',
                 'Put the sections inside [ ] with commas between them.')
        else:
            count = len(sections)
            if count == 0:
                _add(findings, 'must', '-', 'sections',
                     'The deck has no sections, so it has no slides.',
                     'Add a section: { "title": "...", "slides": [...] }.')
            elif count > 6:
                _add(findings, 'should', '-', 'sections',
                     f'The deck has {count} sections; more than 6 crowd the timeline.',
                     'Join sections that belong together.')
            for i, section in enumerate(sections):
                _validate_section(section, f'sections[{i}]', seen_ids, findings)
    if 'backup' in deck:
        backup = deck['backup']
        if not isinstance(backup, list):
            _add(findings, 'must', '-', 'backup',
                 '"backup" must be a list of slides in square brackets.',
                 'Put the backup slides inside [ ] with commas between them.')
        else:
            for i, slide in enumerate(backup):
                _validate_slide(slide, f'backup[{i}]', seen_ids, findings)
    lang = deck.get('lang')
    if isinstance(lang, str):
        primary = lang.split('-')[0].lower()
        if primary in RTL_LANGS and deck.get('dir') != 'rtl':
            if deck.get('dir') is None and _language_dir(lang) == 'rtl':
                pass
            else:
                _add(findings, 'must', '-', 'dir',
                     f'The deck language is "{lang}", which is written right to left, '
                     'but "dir" is not "rtl".',
                     'Add "dir": "rtl" at the top level of deck.json.')


def _validate_facts(facts, used_keys, findings):
    for key, fact in facts.items():
        if not isinstance(key, str):
            _add(findings, 'must', '-', 'facts',
                 'Every fact name must be text.',
                 'Use a name such as "wait" as the fact key.')
            continue
        if key.startswith('x_'):
            continue
        path = f'facts.{key}'
        if not FACT_ID_RE.match(key):
            _add(findings, 'must', '-', path,
                 f'The fact name "{key}" cannot be used in {{...}} text.',
                 'Use only letters, digits, underscores and hyphens in the fact name.')
        if not isinstance(fact, dict):
            _add(findings, 'must', '-', path,
                 f'The fact "{key}" must be an object with "value" or "show".',
                 'Write it as { "value": 27, "show": "27", "source": "...", '
                 '"status": "checked" }.')
            continue
        _check_fields(fact, FACT_FIELDS, path, '', '-', findings)
        has_value = 'value' in fact and _usable(fact['value'])
        has_show = 'show' in fact and _usable(fact['show'])
        if not has_value and not has_show:
            _add(findings, 'must', '-', path,
                 f'The fact "{key}" has neither "value" nor "show", so nothing can appear on a slide.',
                 'Add "value": 27 and "show": "27" to this fact.')
        status = fact.get('status')
        if 'status' not in fact:
            _add(findings, 'should', '-', path + '.status',
                 f'The fact "{key}" has no "status".',
                 'Add "status" with one of: ' + ', '.join(STATUSES) + '.')
        elif isinstance(status, str):
            if status in STATUSES:
                pass
            elif status in LEGACY_STATUS:
                replacement, fix = LEGACY_STATUS[status]
                _add(findings, 'should', '-', path + '.status',
                     f'The fact "{key}" uses the old status "{status}"; '
                     f'the replacement is "{replacement}".', fix)
            else:
                _add(findings, 'must', '-', path + '.status',
                     f'The fact "{key}" has an unknown status "{status}".',
                     'Use one of: ' + ', '.join(STATUSES) + '.')
        if status in ('conflict', 'unchecked') and key in used_keys:
            if status == 'conflict':
                problem = f'The fact "{key}" is used on a slide, but its status is "conflict".'
                fix = ('Settle the conflict between its sources, then set "status" to '
                       '"checked" or "given", or stop using the fact.')
            else:
                problem = f'The fact "{key}" is used on a slide, but its status is "unchecked".'
                fix = ('Check the fact against its source and settle it: set "status" to '
                       '"checked" (or "given" if someone gave it to you), or stop using the fact.')
            _add(findings, 'must', '-', path + '.status', problem, fix)


def _scan_refs(value, path, label, refs, depth=0):
    if depth > 60:
        return
    if isinstance(value, str):
        for match in REF_RE.finditer(value):
            refs.setdefault(match.group(1), (path, label))
    elif isinstance(value, dict):
        for key, child in value.items():
            if isinstance(key, str) and key.startswith('x_'):
                continue
            _scan_refs(child, _join(path, str(key)), label, refs, depth + 1)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            _scan_refs(child, f'{path}[{i}]', label, refs, depth + 1)


def _collect_refs(deck, refs):
    for key, value in deck.items():
        key_name = str(key)
        if isinstance(key, str) and key.startswith('x_'):
            continue
        if key == 'sections' and isinstance(value, list):
            for i, section in enumerate(value):
                section_path = f'sections[{i}]'
                if isinstance(section, dict):
                    for field, child in section.items():
                        if isinstance(field, str) and field.startswith('x_'):
                            continue
                        field_name = str(field)
                        if field == 'slides' and isinstance(child, list):
                            for j, slide in enumerate(child):
                                _scan_refs(
                                    slide,
                                    f'{section_path}.slides[{j}]',
                                    _slide_label(slide),
                                    refs,
                                )
                        else:
                            _scan_refs(child, _join(section_path, field_name),
                                       '-', refs)
                else:
                    _scan_refs(section, section_path, '-', refs)
        elif key == 'backup' and isinstance(value, list):
            for i, slide in enumerate(value):
                _scan_refs(slide, f'backup[{i}]', _slide_label(slide), refs)
        else:
            _scan_refs(value, key_name, '-', refs)


def validate(deck, facts):
    """Check deck and facts and return a list of findings.  Never raises."""
    findings = []
    refs = {}
    if isinstance(deck, dict):
        _collect_refs(deck, refs)
    _validate_deck(deck, findings)
    if isinstance(facts, dict):
        _validate_facts(facts, set(refs), findings)
    else:
        _add(findings, 'must', '-', 'facts',
             'facts.json must be an object with fact names as keys.',
             'Write facts.json as { "factName": { "value": 27, "show": "27" } }, '
             'or leave the file out.')
    for key, (path, label) in refs.items():
        if isinstance(facts, dict) and key in facts:
            continue
        used = '{{' + key + '}}'
        _add(findings, 'must', label, path,
             f'The text uses {used} but there is no fact "{key}" in facts.json.',
             f'Add "{key}" to facts.json with value, show, source and status, '
             'or change the text.')
    findings.sort(key=lambda f: f['level'] != 'must')
    return findings


# ---------- JSON Schema 2020-12 generation ----------

def _spec_schema(spec):
    kind = spec['kind']
    if kind == 'text':
        out = {'type': 'string'}
        enum = spec.get('schema_enum') or spec.get('enum')
        if enum is not None:
            out['enum'] = list(enum)
        if spec.get('pattern'):
            out['pattern'] = spec['pattern']
        if spec.get('not_empty') or spec.get('required'):
            out['minLength'] = 1
        return out
    if kind == 'number':
        out = {'type': 'number'}
        if 'gt' in spec:
            out['exclusiveMinimum'] = spec['gt']
        if 'min_value' in spec:
            out['minimum'] = spec['min_value']
        if 'max_value' in spec:
            out['maximum'] = spec['max_value']
        if spec.get('description'):
            out['description'] = spec['description']
        return out
    if kind == 'integer':
        out = {'type': 'integer'}
        if 'min_value' in spec:
            out['minimum'] = spec['min_value']
        if 'max_value' in spec:
            out['maximum'] = spec['max_value']
        return out
    if kind == 'bool':
        out = {'type': 'boolean'}
        if spec.get('description'):
            out['description'] = spec['description']
        return out
    if kind == 'number_or_text':
        return {'type': ['number', 'string']}
    if kind == 'choice':
        return {'type': 'string', 'enum': list(spec['values'])}
    if kind == 'brand':
        brand_obj = {
            'type': 'object',
            'properties': {key: _spec_schema(sub)
                           for key, sub in BRAND_FIELDS.items()},
            'patternProperties': {'^x_': {}},
            'additionalProperties': False,
        }
        return {'anyOf': [{'type': 'string', 'minLength': 1}, brand_obj]}
    if kind == 'number_or_ref':
        return {
            'anyOf': [
                {'type': 'number'},
                {'type': 'string', 'pattern': REF_FULL_RE.pattern},
            ],
        }
    if kind == 'cell':
        return {'type': ['string', 'number']}
    if kind == 'bar_values':
        one = {
            'anyOf': [
                {'type': 'number'},
                {'type': 'string', 'pattern': REF_FULL_RE.pattern},
            ],
        }
        return {
            'anyOf': [
                {'type': 'array', 'items': one},
                {'type': 'object', 'additionalProperties': one},
            ],
        }
    if kind == 'formula_map':
        return {
            'type': 'object',
            'propertyNames': {'pattern': LET_NAME_RE.pattern},
            'additionalProperties': {'type': 'string'},
        }
    if kind == 'color':
        return {'type': 'string', 'pattern': HEX_COLOR_RE.pattern}
    if kind == 'style':
        return {'type': 'string', 'enum': list(STYLES)}
    if kind == 'icon':
        out = {'type': 'string'}
        if ICONS is not None:
            out['enum'] = sorted(ICONS)
        return out
    if kind == 'lang':
        return {'type': 'string', 'pattern': LANG_RE.pattern}
    if kind == 'locale':
        return {'type': 'string', 'pattern': LOCALE_RE.pattern}
    if kind == 'dir':
        return {'type': 'string', 'enum': ['ltr', 'rtl']}
    if kind == 'id':
        return {'type': 'string'}
    if kind == 'list':
        out = {'type': 'array', 'items': _spec_schema(spec['items'])}
        if spec.get('min_items') is not None:
            out['minItems'] = spec['min_items']
        if spec.get('max_items') is not None:
            out['maxItems'] = spec['max_items']
        return out
    if kind == 'object':
        props = {key: _spec_schema(sub) for key, sub in spec['fields'].items()}
        out = {
            'type': 'object',
            'properties': props,
            'patternProperties': {'^x_': {}},
            'additionalProperties': False,
        }
        req = [key for key, sub in spec['fields'].items() if sub.get('required')]
        if req:
            out['required'] = req
        return out
    if kind == 'pair':
        return {
            'type': 'array',
            'prefixItems': [_spec_schema(spec['first']), _spec_schema(spec['second'])],
            'minItems': 2,
            'maxItems': 2,
        }
    if kind == 'vote_option':
        option = {
            'type': 'object',
            'properties': {key: _spec_schema(sub)
                           for key, sub in VOTE_OPTION_FIELDS.items()},
            'required': ['head'],
            'patternProperties': {'^x_': {}},
            'additionalProperties': False,
        }
        return {
            'anyOf': [
                {'type': 'string', 'minLength': 1},
                option,
            ],
        }
    if kind == 'open_item':
        return {
            'anyOf': [
                {'type': 'string', 'minLength': 1},
                {
                    'type': 'object',
                    'properties': {key: _spec_schema(sub)
                                   for key, sub in OPEN_FIELDS.items()},
                    'required': ['text'],
                    'patternProperties': {'^x_': {}},
                    'additionalProperties': False,
                },
            ],
        }
    if kind == 'sections':
        out = {'type': 'array', 'items': {'$ref': '#/$defs/section'}}
        if spec.get('min_items') is not None:
            out['minItems'] = spec['min_items']
        if spec.get('max_items') is not None:
            out['maxItems'] = spec['max_items']
        return out
    if kind == 'slides':
        out = {'type': 'array', 'items': {'$ref': '#/$defs/slide'}}
        if spec.get('min_items') is not None:
            out['minItems'] = spec['min_items']
        if spec.get('max_items') is not None:
            out['maxItems'] = spec['max_items']
        return out
    return {}


def _slide_variant(name, entry):
    props = {key: _spec_schema(spec)
             for key, spec in COMMON_SLIDE_FIELDS.items()}
    for key, spec in entry.get('fields', {}).items():
        props[key] = _spec_schema(spec)
    props['type'] = {'const': name}
    req = ['type']
    for key, spec in list(COMMON_SLIDE_FIELDS.items()) + list(entry.get('fields', {}).items()):
        if spec.get('required') and key not in req:
            req.append(key)
    return {
        'title': f'{name} slide',
        'type': 'object',
        'properties': props,
        'required': req,
        'patternProperties': {'^x_': {}},
        'additionalProperties': False,
    }


def deck_schema():
    props = {key: _spec_schema(spec) for key, spec in DECK_FIELDS.items()}
    req = [key for key, spec in DECK_FIELDS.items() if spec.get('required')]
    sec_props = {key: _spec_schema(spec) for key, spec in SECTION_FIELDS.items()}
    sec_req = [key for key, spec in SECTION_FIELDS.items() if spec.get('required')]
    return {
        '$schema': JSON_SCHEMA,
        'title': 'slides-kit deck.json',
        'description': 'Fields for a slides-kit deck. Fields starting x_ are private.',
        'type': 'object',
        'properties': props,
        'required': req,
        'patternProperties': {'^x_': {}},
        'additionalProperties': False,
        '$defs': {
            'slide': {
                'oneOf': [_slide_variant(name, entry)
                          for name, entry in SLIDE_TYPES.items()],
            },
            'section': {
                'type': 'object',
                'properties': sec_props,
                'required': sec_req,
                'patternProperties': {'^x_': {}},
                'additionalProperties': False,
            },
        },
    }


def facts_schema():
    fact_props = {key: _spec_schema(spec) for key, spec in FACT_FIELDS.items()}
    fact_req = [key for key, spec in FACT_FIELDS.items() if spec.get('required')]
    fact_schema = {
        'type': 'object',
        'properties': fact_props,
        'patternProperties': {'^x_': {}},
        'additionalProperties': False,
        'anyOf': [{'required': ['value']}, {'required': ['show']}],
    }
    if fact_req:
        fact_schema['required'] = fact_req
    return {
        '$schema': JSON_SCHEMA,
        'title': 'slides-kit facts.json',
        'description': 'Facts used by a slides-kit deck. Keys starting x_ are private.',
        'type': 'object',
        'propertyNames': {'pattern': FACT_ID_RE.pattern},
        'patternProperties': {'^x_': {}},
        'additionalProperties': fact_schema,
    }


def schema_text(schema_obj):
    return json.dumps(schema_obj, indent=2, ensure_ascii=False) + '\n'


def write_schemas(folder=None):
    target = Path(folder) if folder else SCHEMA_DIR
    target.mkdir(parents=True, exist_ok=True)
    (target / 'deck.schema.json').write_text(
        schema_text(deck_schema()), encoding='utf-8')
    (target / 'facts.schema.json').write_text(
        schema_text(facts_schema()), encoding='utf-8')
    return target


if __name__ == '__main__':
    write_schemas()
    print('Wrote schema/deck.schema.json and schema/facts.schema.json')
