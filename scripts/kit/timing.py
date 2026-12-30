"""One timing model for lint, notes.md, changes and the presenter plan.

The rules are in reference/story.md: cues gives 45 seconds a slide, script reads
the notes at words_per_minute, and quizzes, votes, explore slides, breaks and
automatic section slides add their own time. Natural times are scaled into the
promised minutes (deck.minutes, short_minutes, section.minutes) once here; the
page, notes.md and practice only read the result.
"""
import re

from .words import word_count

WPM_DEFAULT = 125
SCRIPT_THRESHOLD = 50
CUES_SLIDE = 45
CUES_SECTION = 15
CUES_MOMENT = 20
BREAK_DEFAULT = 5
ASK_TYPES = ('quiz', 'vote', 'explore')

_REF_RE = re.compile(r'\{\{([\w-]+)\}\}')


def fill(text, facts):
    """Put fact values into {{fact}} placeholders and drop ** markers."""
    def repl(match):
        fact = facts.get(match.group(1)) if isinstance(facts, dict) else None
        if not isinstance(fact, dict):
            return match.group(0)
        value = fact.get('show')
        if value is None:
            value = fact.get('value')
        return match.group(0) if value is None else str(value)

    return _REF_RE.sub(repl, str(text or '')).replace('**', '')


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _minutes(value):
    return float(value) if _is_num(value) and value > 0 else None


def _notes_text(slide, facts):
    notes = slide.get('notes') if isinstance(slide, dict) else ''
    return fill(notes, facts).strip() if isinstance(notes, str) else ''


def notes_words(slide, facts):
    return word_count(_notes_text(slide, facts))


def _slides(deck):
    out = []
    if not isinstance(deck, dict):
        return out
    for si, section in enumerate(deck.get('sections') or []):
        if not isinstance(section, dict):
            continue
        for ji, slide in enumerate(section.get('slides') or []):
            if isinstance(slide, dict):
                out.append((si, section, ji, slide))
    return out


def words_per_minute(deck):
    raw = deck.get('words_per_minute') if isinstance(deck, dict) else None
    return float(raw) if _is_num(raw) and raw > 0 else float(WPM_DEFAULT)


def style_of(deck, facts):
    """Return (style, note) where style is 'script' or 'cues'."""
    explicit = deck.get('notes_style') if isinstance(deck, dict) else None
    if explicit in ('script', 'cues'):
        return explicit, 'set in deck'
    counts = [notes_words(slide, facts) for _, _, _, slide in _slides(deck)]
    noted = [count for count in counts if count > 0]
    avg = (sum(noted) / len(noted)) if noted else 0
    if avg >= SCRIPT_THRESHOLD:
        return 'script', 'from long notes'
    return 'cues', 'from short notes'


def _break_seconds(slide):
    minutes = slide.get('minutes')
    return (float(minutes) if _is_num(minutes) and minutes > 0 else BREAK_DEFAULT) * 60


def _quiz_seconds(slide):
    sec = slide.get('seconds', 20)
    return float(sec) if _is_num(sec) and sec >= 0 else 20


def slide_seconds(slide, facts, style=None, wpm=None):
    """Natural seconds for one slide with the given style or the deck default."""
    if not isinstance(slide, dict):
        return 0.0
    if style is None:
        style = 'cues'
    if wpm is None or not _is_num(wpm) or wpm <= 0:
        wpm = float(WPM_DEFAULT)
    t = slide.get('type')
    if t == 'break':
        seconds = _break_seconds(slide)
        if style == 'script':
            seconds += notes_words(slide, facts) / wpm * 60
        return seconds
    if style == 'script':
        seconds = notes_words(slide, facts) / wpm * 60
        if t == 'quiz':
            seconds += _quiz_seconds(slide)
        elif t in ('vote', 'explore'):
            seconds += CUES_MOMENT
        return seconds
    seconds = CUES_SLIDE
    if t == 'quiz':
        seconds += _quiz_seconds(slide)
    elif t in ('vote', 'explore'):
        seconds += CUES_MOMENT
    return float(seconds)


def handover_line(section):
    if not isinstance(section, dict):
        return ''
    line = section.get('handover_line')
    if not isinstance(line, str) or not line.strip():
        line = section.get('handover')
    return line if isinstance(line, str) else ''


def handover_words(section, facts):
    return word_count(fill(handover_line(section), facts))


def handover_seconds(section, facts, style='cues', wpm=None):
    if style == 'script':
        if wpm is None or not _is_num(wpm) or wpm <= 0:
            wpm = float(WPM_DEFAULT)
        return max(CUES_SECTION, handover_words(section, facts) / wpm * 60)
    return float(CUES_SECTION)


def _handovers_on(deck):
    return not (isinstance(deck, dict) and deck.get('handover') is False)


def _layout(deck, facts, style, wpm):
    """Return natural elements in page order and sections that hold them."""
    ids = iter(_element_ids(deck))
    raw_sections = deck.get('sections') if isinstance(deck, dict) else None
    raw_sections = raw_sections if isinstance(raw_sections, list) else []
    elements = []
    sections = []
    number = 0
    for k, section in enumerate(raw_sections):
        if not isinstance(section, dict):
            continue
        sec = {'index': k, 'section': section, 'elements': []}
        sections.append(sec)
        if k and _handovers_on(deck):
            _slide, ident = next(ids)
            prev = raw_sections[k - 1] if k and isinstance(raw_sections[k - 1], dict) else {}
            element = {
                'kind': 'auto', 'id': ident, 'section_index': k, 'slide': None,
                'number': None, 'slide_index': None, 'optional': False,
                'natural': handover_seconds(prev, facts, style, wpm),
            }
            elements.append(element)
            sec['elements'].append(element)
        for ji, slide in enumerate(section.get('slides') or []):
            if not isinstance(slide, dict):
                continue
            _slide, ident = next(ids)
            number += 1
            element = {
                'kind': 'slide', 'id': ident, 'section_index': k, 'slide': slide,
                'number': number, 'slide_index': ji,
                'optional': slide.get('optional') is True,
                'natural': slide_seconds(slide, facts, style, wpm),
            }
            elements.append(element)
            sec['elements'].append(element)
    return elements, sections


def _share(items, budget):
    """Share seconds by natural length; breaks keep their own minutes when there is room.

    items maps a key to (natural seconds, seconds of breaks in them).
    """
    if not items:
        return {}
    kept = sum(fixed for _natural, fixed in items.values())
    weights = {key: max(0.0, natural - fixed) for key, (natural, fixed) in items.items()}
    if sum(weights.values()) <= 0 or kept >= budget:
        kept = 0.0
        weights = {key: max(0.0, natural) for key, (natural, _fixed) in items.items()}
    if sum(weights.values()) <= 0:
        weights = {key: 1.0 for key in items}
    room, total = max(0.0, budget - kept), sum(weights.values())
    return {key: (fixed if kept else 0.0) + room * weights[key] / total
            for key, (_natural, fixed) in items.items()}


def _fixed(element):
    slide = element['slide']
    return element['natural'] if slide and slide.get('type') == 'break' else 0.0


def _allocate(sections, explicit_minutes, target):
    """Give each section its planned seconds: own minutes keep, the rest is shared."""
    alloc = {k: mins * 60.0 for k, mins in explicit_minutes.items()}
    free = {sec['index']: (sum(el['natural'] for el in sec['elements']),
                           sum(_fixed(el) for el in sec['elements']))
            for sec in sections if sec['index'] not in alloc}
    if target is None:
        alloc.update({k: natural for k, (natural, _fixed_part) in free.items()})
        return alloc
    promised = sum(alloc.values())
    if promised > target:
        alloc = {k: value * target / promised for k, value in alloc.items()}
        promised = target
    alloc.update(_share(free, target - promised))
    return alloc


def _distribute(elements, budget):
    shares = _share({i: (el['natural'], _fixed(el)) for i, el in enumerate(elements)}, budget)
    for i, el in enumerate(elements):
        el['planned'] = shares[i]


def _apply(elements, sections, explicit_minutes, target):
    naturals = {sec['index']: sum(el['natural'] for el in sec['elements'])
                for sec in sections}
    alloc = _allocate(sections, explicit_minutes, target)
    running = 0.0
    for sec in sections:
        _distribute(sec['elements'], alloc.get(sec['index'], 0.0))
        sec['natural'] = naturals[sec['index']]
        sec['planned'] = 0.0
        for el in sec['elements']:
            sec['planned'] += el['planned']
            running += el['planned']
            el['running'] = running
        sec['running'] = running
    return {el['id']: el['planned'] for el in elements}, \
        {sec['index']: sec['planned'] for sec in sections}, running


def _explicit_minutes(sections):
    out = {}
    for sec in sections:
        minutes = _minutes(sec['section'].get('minutes'))
        if minutes is not None:
            out[sec['index']] = minutes
    return out


def plan(deck, facts):
    """Return the one plan for a deck: full and short versions plus natural length.

    Natural seconds are not rounded; scaling into promised minutes happens here
    once. total_seconds and short_seconds stay natural for the lint warning about
    a talk longer than its minutes.
    """
    facts = facts if isinstance(facts, dict) else {}
    deck = deck if isinstance(deck, dict) else {}
    style, style_note = style_of(deck, facts)
    wpm = words_per_minute(deck)
    elements, sections = _layout(deck, facts, style, wpm)
    natural_total = sum(el['natural'] for el in elements)

    deck_minutes = _minutes(deck.get('minutes'))
    explicit_full = _explicit_minutes(sections)
    target_full = deck_minutes * 60.0 if deck_minutes is not None else None
    full_slides, full_sections, total = _apply(
        elements, sections, explicit_full, target_full)
    planned_full = target_full is not None or bool(explicit_full)

    # Short version: the same slides without the optional ones and the sections left empty.
    # With short_minutes the promised times are shared anew, else every slide keeps its full plan.
    short_minutes = _minutes(deck.get('short_minutes'))
    kept_secs = [sec for sec in sections
                 if any(el['kind'] == 'slide' and not el['optional'] for el in sec['elements'])]
    short_sections, short_natural = [], 0.0
    previous = None
    for sec in kept_secs:
        items = [dict(el) for el in sec['elements']
                 if not el['optional'] and (el['kind'] == 'slide' or previous is not None)]
        for el in items:
            if el['kind'] == 'auto':
                el['natural'] = handover_seconds(previous['section'], facts, style, wpm)
            short_natural += el['natural']
            if short_minutes is None:
                el['natural'] = el['planned']
        short_sections.append({'index': sec['index'], 'section': sec['section'],
                               'elements': items})
        previous = sec
    short_elements = [el for sec in short_sections for el in sec['elements']]
    promised = short_minutes is not None
    short_slides, short_sections_sec, short_total = _apply(
        short_elements, short_sections, _explicit_minutes(short_sections) if promised else {},
        short_minutes * 60.0 if promised else None)
    planned_short = promised or planned_full

    rows = elements
    by_section = {sec['index']: sec for sec in sections}
    for row in rows:
        row['section'] = by_section[row['section_index']]['section']
    out_sections = []
    for sec in sections:
        auto = next((el for el in sec['elements'] if el['kind'] == 'auto'), None)
        out_sections.append({
            'index': sec['index'], 'section': sec['section'],
            'rows': [el for el in sec['elements'] if el['kind'] == 'slide'],
            'auto': auto, 'planned_slides': sum(
                el['planned'] for el in sec['elements'] if el['kind'] == 'slide'),
            'natural': sec['natural'], 'planned': sec['planned'],
            'running': sec['running'],
        })

    speaker_seconds = {}
    for i, sec in enumerate(sections):
        section = sec['section']
        name = section.get('speaker')
        if not isinstance(name, str) or not name.strip():
            continue
        key = ' '.join(name.split()).casefold()
        seconds = sum(el['natural'] for el in sec['elements'] if el['kind'] == 'slide')
        if i < len(sections) - 1 and _handovers_on(deck):
            seconds += handover_seconds(section, facts, style, wpm)
        speaker_seconds[key] = speaker_seconds.get(key, 0.0) + seconds

    return {
        'style': style, 'style_note': style_note, 'wpm': wpm, 'rows': rows,
        'sections': out_sections, 'total_seconds': natural_total,
        'short_seconds': short_natural, 'speaker_seconds': speaker_seconds,
        'speaker_names': {
            ' '.join(section.get('speaker', '').split()).casefold():
                ' '.join(section.get('speaker', '').split())
            for _si, section, _ji, _s in _slides(deck)
            if isinstance(section.get('speaker'), str) and section['speaker'].strip()
        },
        'full': {'slides': full_slides, 'sections': full_sections,
                 'total': total, 'planned': planned_full},
        'short': {'slides': short_slides, 'sections': short_sections_sec,
                  'total': short_total, 'planned': planned_short},
    }


def talk_minutes(deck, facts):
    """Return the natural talk length in minutes."""
    return plan(deck, facts)['total_seconds'] / 60.0


_RESERVED_IDS = {
    'note', 'tl', 'stage', 'deck-source', 'glow', 'nl-hatch', 'nl-mark', 'cr-hi',
    'turn-hint', 'panel', 'curtain', 'pr-start-root', 'pr-summary-root', 'pr-hud',
    'pr-clock', 'pr-state', 'pr-notes', 'sr-live', 'live-region',
}


def _safe_id(raw):
    return (isinstance(raw, str) and raw != '' and raw not in _RESERVED_IDS
            and not re.match(r'^s\d+$', raw) and not raw.startswith('chart-data-'))


def _element_ids(deck):
    """Match engine 50-build.js element ids for main slides, with auto sections."""
    if not isinstance(deck, dict):
        return []
    seq = []
    sections = deck.get('sections') if isinstance(deck.get('sections'), list) else []
    for k, section in enumerate(sections):
        if not isinstance(section, dict):
            continue
        if k and _handovers_on(deck):
            seq.append((None, k))
        for slide in section.get('slides') or []:
            if isinstance(slide, dict):
                seq.append((slide, k))
    explicit = {str(slide.get('id')) for slide, _k in seq
                if isinstance(slide, dict) and _safe_id(slide.get('id'))}
    for slide in deck.get('backup') or []:
        if isinstance(slide, dict) and _safe_id(slide.get('id')):
            explicit.add(str(slide.get('id')))
    used = set()
    out = []
    for i, (slide, _k) in enumerate(seq):
        raw = slide.get('id') if isinstance(slide, dict) else ''
        raw = str(raw) if raw is not None else ''
        if _safe_id(raw) and raw not in used and raw + '-h' not in used:
            used.add(raw)
            used.add(raw + '-h')
            out.append((slide, raw))
            continue
        base = 'slide-' + str(i + 1)
        ident = base
        n = 1
        while (ident in used or ident + '-h' in used or ident in explicit
               or ident + '-h' in explicit or ident in _RESERVED_IDS
               or re.match(r'^s\d+$', ident)):
            n += 1
            ident = base + '-' + str(n)
        used.add(ident)
        used.add(ident + '-h')
        out.append((slide, ident))
    return out


def page_plan(deck, facts):
    """Return {"full": {...}, "short": {...}} planned seconds for the page."""
    computed = plan(deck, facts)

    def version(item):
        return {
            'slides': dict(item['slides']),
            'sections': {str(k): value for k, value in item['sections'].items()},
            'total': item['total'],
            'planned': item['planned'],
        }

    return {'full': version(computed['full']),
            'short': version(computed['short'])}
