"""Build the speaker notes Markdown file and the list of open points."""
import re

from . import languages, timing
from .timing import fill, talk_minutes  # noqa: F401  (talk_minutes is used by changes.py)

ASK_TYPES = timing.ASK_TYPES
OPEN_STATUSES = ('conflict', 'unchecked', 'given')
REAL_STATUSES = ('conflict', 'unchecked')


def _words(deck, key, default):
    value = languages.deck_word(deck, key, None)
    return str(value) if value not in (None, '') else default


def _tpl(text, **values):
    return re.sub(r'\{(\w+)\}', lambda m: str(values[m.group(1)])
                  if m.group(1) in values else m.group(0), str(text))


def _clock(seconds):
    seconds = max(0, int(round(seconds)))
    return f'{seconds // 60}:{seconds % 60:02d}'


def _arabic(deck):
    return str(deck.get('lang', '') if isinstance(deck, dict) else '').lower().startswith('ar')


def _punct(deck, name):
    if _arabic(deck):
        return {'comma': '\u060c', 'semi': '\u061b', 'dec': '\u066b'}[name]
    return {'comma': ',', 'semi': ';', 'dec': '.'}[name]


def _num_text(value, deck, places=None):
    text = f'{value:.{places}f}' if places is not None else str(value)
    if _arabic(deck) and languages.numbering_system(deck) == 'arabic':
        text = text.replace('.', '\u066b')
    return text


_PROTECT_RE = re.compile(
    r'[A-Za-z0-9_./:#-]*[0-9\u0660-\u0669\u06f0-\u06f9][A-Za-z0-9_./:#-]*')
_ID_SHAPE = re.compile(r'^[A-Za-z]{1,2}[0-9]+[.]?$')
_TO_ARABIC = str.maketrans('0123456789', '\u0660\u0661\u0662\u0663\u0664'
                           '\u0665\u0666\u0667\u0668\u0669')
_TO_LATIN = str.maketrans(
    '\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669'
    '\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9',
    '01234567890123456789')


def _protect(token):
    if not any(ch.isalpha() for ch in token):
        return False
    if any(ch in token for ch in '_./:#-'):
        return True
    return bool(_ID_SHAPE.match(token))


def _localize(text, deck):
    """Write the deck's digits in generated text, but never inside fact names,
    slide ids or file names."""
    text = str(text if text is not None else '')
    system = languages.numbering_system(deck)

    def fix(part):
        if system == 'arabic':
            return part.translate(_TO_ARABIC)
        return (part.translate(_TO_LATIN).replace('\u066c', ',')
                .replace('\u066b', '.'))

    out = []
    last = 0
    for match in _PROTECT_RE.finditer(text):
        token = match.group(0)
        if _protect(token):
            out.append(fix(text[last:match.start()]))
            out.append(token)
        else:
            out.append(fix(text[last:match.end()]))
        last = match.end()
    out.append(fix(text[last:]))
    return ''.join(out)


def _lower_first(text):
    text = str(text)
    return text[:1].lower() + text[1:] if text else text


def _upper_first(text):
    text = str(text)
    return text[:1].upper() + text[1:] if text else text


def _bracketed(text):
    text = str(text).strip()
    return text if text.startswith('(') else f'({text})'


def _slide_title(slide, deck, facts):
    raw = (slide.get('title') or slide.get('question') or slide.get('text')
           or deck.get('title') or '')
    return fill(raw, facts).replace('\n', ' ').strip()


def plan_rows(deck, facts):
    """Return one row per main slide with its planned and running time."""
    return timing.plan(deck, facts)['rows']


def notes_title_prefixes(deck):
    """Return every first line the kit writes in notes.md, in any language, to know an old file."""
    names = {'Speaker notes', _words(deck, 'notesTitle', 'Speaker notes')}
    names |= {_words({'lang': code}, 'notesTitle', 'Speaker notes') for code in languages.LANGUAGES}
    return tuple(f'# {name}:' for name in sorted(names))


def _quiz_lines(slide, deck, facts, out):
    question_word = _words(deck, 'question', 'Question')
    answer_word = _words(deck, 'answer', 'Answer')
    lang = str(deck.get('lang', 'en')).lower()
    letters = 'أبجد' if lang.startswith('ar') else 'ABCD'
    right = _words(deck, 'notesRightAnswer', '(right answer)')
    options = [fill(x, facts) for x in slide.get('options', []) or []]
    answer = slide.get('answer')
    out += [f"**{question_word}:** {fill(slide.get('question', ''), facts)}", '']
    for i, text in enumerate(options):
        mark = f' {right}' if i == answer else ''
        out.append(f"- {letters[i] if i < len(letters) else i + 1}. {text}{mark}")
    out.append('')
    if isinstance(answer, int) and 0 <= answer < len(options):
        letter = letters[answer] if answer < len(letters) else str(answer + 1)
        out.append(f"**{answer_word}:** {letter}. {options[answer]}")
    if slide.get('why'):
        why_word = _words(deck, 'notesWhy', 'Why:')
        out.append(f"**{why_word}** {fill(slide['why'], facts)}")
    out.append('')


def _vote_lines(slide, deck, facts, out):
    options = slide.get('options', []) or []
    names = []
    for option in options:
        head = option.get('head', option) if isinstance(option, dict) else option
        names.append(fill(head, facts))
    vote_word = _words(deck, 'notesVote', 'Vote:')
    out.append(f"**{vote_word}** {fill(slide.get('title', ''), facts)}")
    if names:
        options_word = _words(deck, 'notesOptions', 'Options:')
        out.append(f'{options_word} ' + ' / '.join(names))
    example = slide.get('example')
    if isinstance(example, list) and example and len(example) == len(names):
        example_word = _words(deck, 'example', 'Example votes')
        pairs = (_punct(deck, 'comma') + ' ').join(
            f'{n} {v}' for n, v in zip(names, example))
        out.append(f'{example_word}: {pairs}')
    if slide.get('verdict'):
        reveal_word = _words(deck, 'notesReveal', 'When you reveal:')
        out.append(f"**{reveal_word}** {fill(slide['verdict'], facts)}")
    out.append('')


def _slide_block(row, deck, facts):
    slide = row['slide']
    title = _slide_title(slide, deck, facts)
    planned_word = _lower_first(_words(deck, 'notesPlanned', 'Planned'))
    running_word = _lower_first(_words(deck, 'notesRunning', 'Running'))
    time_text = (f"({planned_word} {_clock(row['planned'])}"
                 f"{_punct(deck, 'comma')} "
                 f"{running_word} {_clock(row['running'])})")
    head = f"### {row['number']}. {title} {time_text}"
    out = [head]
    if slide.get('optional'):
        leave = _words(deck, 'notesOptional', 'leave out if late')
        out += ['', f"**{_upper_first(leave)}.**"]
    out.append('')
    if slide.get('type') == 'quiz':
        _quiz_lines(slide, deck, facts, out)
    elif slide.get('type') == 'vote':
        _vote_lines(slide, deck, facts, out)
    notes = fill(slide.get('notes', ''), facts).strip()
    out += [notes or _words(deck, 'notesNone', 'No notes yet.'), '']
    return out


OPEN_WORDS = {
    'openTitle': 'Open points',
    'openIntro': 'Please check these points and reply in one message: "all fine", '
                 'or the number with the right answer, like "2 = 4,900".',
    'openUsed': 'I used: {guess}',
    'openRight': 'Right?',
    'openFrom': 'source: {source}',
    'openConflict': 'The sources disagree: {fact}',
    'openUnchecked': 'Not checked yet: {fact}',
    'openGiven': 'These figures come from your own files and were not checked elsewhere:',
    'openNothing': 'Nothing is open. Every number has a source and nothing is waiting for a reply.',
}


def _open_word(deck, key, **values):
    return _tpl(_words(deck, key, OPEN_WORDS[key]), **values)


def _open_entry_question(entry, deck):
    """One numbered question: what is in the deck now, and what the person should confirm."""
    if entry['kind'] == 'guess':
        parts = []
        if entry.get('guess'):
            used = _open_word(deck, 'openUsed', guess=str(entry['guess']))
            if entry.get('slide_ref'):
                slide = _words(deck, 'notesSlide', 'Slide')
                used += f" ({slide} {languages.localize_digits(str(entry['slide_ref']), deck)})"
            parts.append(used + '.')
        if entry.get('text'):
            parts.append(str(entry['text']).strip())
        line = ' '.join(parts).strip()
    else:
        key = 'openConflict' if entry.get('status') == 'conflict' else 'openUnchecked'
        line = _open_word(deck, key, fact=_given_words(entry, deck) or str(entry['id']))
    if not line or line.endswith(('?', '\u061f')):
        return line
    return f"{line.rstrip('.')}. {_open_word(deck, 'openRight')}"


def _given_words(entry, deck):
    value = ' '.join(str(entry.get('value', '') or '').split())
    claim = ' '.join(str(entry.get('claim', '') or '').split())
    source = ' '.join(str(entry.get('source', '') or '').split())
    if claim and value and value not in claim:
        text = f'{claim}: {value}'
    else:
        text = claim or value
    if source:
        text = f"{text} ({_open_word(deck, 'openFrom', source=source)})" if text else source
    return text


def open_entries(deck, facts):
    """Return the guesses and unsure facts listed in deck.json and facts.json."""
    numbers = {}
    if isinstance(deck, dict):
        number = 0
        for section in deck.get('sections', []) or []:
            for slide in (section.get('slides') or []) if isinstance(section, dict) else []:
                if isinstance(slide, dict):
                    number += 1
                    if slide.get('id'):
                        numbers[slide['id']] = number
    entries = []
    raw_open = deck.get('open') if isinstance(deck, dict) else None
    if isinstance(raw_open, list):
        for item in raw_open:
            if isinstance(item, str) and item.strip():
                entries.append({'kind': 'guess', 'text': item.strip(), 'guess': '',
                                'slide': '', 'slide_ref': ''})
            elif isinstance(item, dict):
                text = str(item.get('text', '')).strip()
                guess = str(item.get('guess', '')).strip()
                slide = str(item.get('slide', '')).strip()
                if text or guess:
                    ref = numbers.get(slide, slide)
                    entries.append({'kind': 'guess', 'text': fill(text, facts),
                                    'guess': fill(guess, facts), 'slide': slide,
                                    'slide_ref': ref})
    if isinstance(facts, dict):
        for key, fact in facts.items():
            if not isinstance(fact, dict):
                continue
            status = fact.get('status')
            if status not in OPEN_STATUSES:
                continue
            value = fact.get('show')
            if value is None:
                value = fact.get('value')
            entries.append({
                'kind': 'fact', 'id': key, 'status': status,
                'value': '' if value is None else str(value),
                'claim': fill(str(fact.get('claim', '') or '').strip(), facts),
                'source': fill(str(fact.get('source', '') or '').strip(), facts),
            })
    return entries


def _open_note(entry, deck=None):
    if entry['kind'] == 'guess':
        slide_ref = _tpl(_words(deck, 'notesSlideRef', 'slide {n}'),
                         n=entry.get('slide_ref', ''))
        where = f" ({slide_ref})" if entry.get('slide_ref') else ''
        guess_word = _words(deck, 'notesGuess', 'Guess')
        bits = [f"{guess_word}{where}:", entry.get('text', '').strip()]
        if entry.get('guess'):
            bits.append(_tpl(_words(deck, 'notesUsing', 'Using: {guess}.'),
                             guess=entry['guess']))
        return ' '.join(b for b in bits if b).strip()
    status = entry.get('status')
    status_word = _words(deck, f'notesStatus{str(status).capitalize()}', status)
    fact_tpl = _words(deck, 'notesFact', 'Fact "{id}" ({status})')
    bits = [_tpl(fact_tpl, id=entry['id'], status=status_word)]
    if entry.get('value'):
        bits.append(f": {entry['value']}")
    if entry.get('claim'):
        bits.append(f" - {entry['claim']}")
    if entry.get('source'):
        source_tpl = _words(deck, 'notesSource', '(source: {source})')
        bits.append(' ' + _tpl(source_tpl, source=entry['source']))
    return ''.join(bits)


def keys_line(deck):
    """Return the key list from plan/CONTRACTS.md, in one printable block."""
    default = (
        '**Keys.** Space, Right, PageDown or Enter next; Left, PageUp or Backspace back '
        '(the left and right arrows mirror in right-to-left decks; PageUp and PageDown '
        'are never swapped). B or . black screen, X backup slides, G jump to a slide, '
        'P presenter window, ? help and clicker test, F full screen, R replay, T '
        'practice, E edit text, Home and End first and last, + and - move a chart '
        'slider. On a vote, 1 to 4 add a hand and Shift with 1 to 4 removes one. '
        'N does nothing.'
    )
    return _words(deck, 'notesKeys', default)


def shown_facts(facts, deck):
    """Facts as the slides show them: a plain number from 10,000 on gets the locale's grouping."""
    from .reader import _format_number
    locale, out = languages.locale_for(deck), {}
    for key, fact in (facts if isinstance(facts, dict) else {}).items():
        value = fact.get('value') if isinstance(fact, dict) else None
        if (isinstance(value, (int, float)) and not isinstance(value, bool)
                and abs(value) >= 10000 and fact.get('show') is None):
            fact = {**fact, 'show': _format_number(value, locale=locale)}
        out[key] = fact
    return out


def notes_md(deck, facts):
    """Return the speaker notes.md text for a deck and its facts."""
    deck = deck if isinstance(deck, dict) else {}
    facts = shown_facts(facts, deck)
    computed = timing.plan(deck, facts)
    rows = computed['rows']
    main_rows = [r for r in rows if r['kind'] == 'slide']
    main_slides = [r['slide'] for r in main_rows]
    backup = [s for s in (deck.get('backup') or []) if isinstance(s, dict)]
    minutes = computed['full']['total'] / 60.0
    asks = sum(1 for s in main_slides if s.get('type') in ASK_TYPES)
    optional = sum(1 for r in main_rows if r['optional'])
    comma = _punct(deck, 'comma')
    title_label = _words(deck, 'notesTitle', 'Speaker notes')
    out = [f"# {title_label}: {fill(deck.get('title', ''), facts)}", '']
    plan_label = _words(deck, 'notesPlan', 'Plan')
    parts = [f"{len(main_slides)} {_words(deck, 'notesSlides', 'slides')}",
             f"{len(backup)} {_words(deck, 'notesBackupCount', 'backup')}",
             f"{_words(deck, 'notesAbout', 'about')} "
             f"{_num_text(minutes, deck, 1)} {_words(deck, 'notesMinutes', 'minutes')}",
             f"{asks} {_words(deck, 'notesMoments', 'audience moments')}"]
    out.append(f"{plan_label}: {(comma + ' ').join(parts)}.")
    if optional:
        out.append(f"{optional} {_words(deck, 'notesOptionalCount', 'optional')} "
                   f"{_bracketed(_words(deck, 'notesOptional', 'leave out if late'))}.")
    if deck.get('minutes'):
        out.append(f"{_words(deck, 'notesTarget', 'Target')}: "
                   f"{_num_text(deck['minutes'], deck)} "
                   f"{_words(deck, 'notesMinutes', 'minutes')}.")
    out.append('')
    out += [f"| # | {_words(deck, 'notesSlide', 'Slide')} | "
            f"{_words(deck, 'notesPlanned', 'Planned')} | "
            f"{_words(deck, 'notesRunning', 'Running')} |",
            '|---|---|---|---|']
    optional_word = _words(deck, 'notesOptional', 'leave out if late')
    section_word = _words(deck, 'presenterSectionTitle', 'Section title')
    for row in rows:
        if row['kind'] == 'auto':
            title = _slide_title(row['section'], deck, facts).replace('|', '/')
            label = f"{section_word}: {title}".replace('|', '/')
            out.append(f"|  | {label} | {_clock(row['planned'])} | "
                       f"{_clock(row['running'])} |")
            continue
        title = _slide_title(row['slide'], deck, facts).replace('|', '/')
        if row['optional']:
            title += f' {_bracketed(optional_word)}'
        out.append(f"| {row['number']} | {title} | {_clock(row['planned'])} | "
                   f"{_clock(row['running'])} |")
    out.append('')
    planned_word = _lower_first(_words(deck, 'notesPlanned', 'Planned'))
    running_word = _lower_first(_words(deck, 'notesRunning', 'Running'))
    section_times = {item['index']: item for item in computed['sections']}
    index = 0
    for si, section in enumerate(deck.get('sections', []) or []):
        if not isinstance(section, dict):
            continue
        speaker = (f" ({fill(section['speaker'], facts)})"
                   if section.get('speaker') else '')
        extra = ''
        item = section_times.get(si)
        if item:
            extra = (f"{comma} {planned_word} {_clock(item['planned'])}"
                     f"{comma} {running_word} {_clock(item['running'])}")
        out += [f"## {fill(section.get('title', ''), facts)}{speaker}{extra}", '']
        for slide in section.get('slides', []) or []:
            if not isinstance(slide, dict):
                continue
            if index < len(main_rows):
                out += _slide_block(main_rows[index], deck, facts)
            index += 1
        handover = timing.handover_line(section)
        if handover:
            handover_word = _words(deck, 'notesHandover', 'Handover')
            out += [f"**{handover_word}:** {fill(handover, facts)}", '']
    if backup:
        out += [f"## {_words(deck, 'notesBackup', 'Backup slides')}", '']
        for i, slide in enumerate(backup, 1):
            title = _slide_title(slide, deck, facts)
            out += [f"### B{i}. {title}", '']
            if slide.get('type') == 'quiz':
                _quiz_lines(slide, deck, facts, out)
            elif slide.get('type') == 'vote':
                _vote_lines(slide, deck, facts, out)
            notes = fill(slide.get('notes', ''), facts).strip()
            out += [notes or _words(deck, 'notesNone', 'No notes yet.'), '']
    questions = deck.get('qa') if isinstance(deck.get('qa'), list) else []
    if questions:
        question_word = _words(deck, 'question', 'Question')
        answer_word = _words(deck, 'answer', 'Answer')
        out += [f"## {_words(deck, 'notesQuestions', 'Prepared questions')}", '']
        for item in questions:
            if not isinstance(item, dict):
                continue
            out += [f"**{question_word}:** {fill(item.get('q', ''), facts)}", '',
                    f"**{answer_word}:** {fill(item.get('a', ''), facts)}", '']
    out += [keys_line(deck), '',
            '## ' + _words(deck, 'notesOpen', 'Still open'), '']
    entries = open_entries(deck, facts)
    given = [e for e in entries if e.get('status') == 'given']
    asks = [e for e in entries if e.get('status') != 'given']
    out += [f"- {_open_note(e, deck)}" for e in asks]
    if given:  # one line; open.md lists them
        told = _open_word(deck, 'openGiven').rstrip(' :\u00a0')
        out.append(f"- {told} ({_num_text(len(given), deck)}).")
    if not entries:
        out.append(_words(deck, 'notesNothingOpen', 'Nothing is open.'))
    return _localize('\n'.join(out) + '\n', deck)


def open_md(deck, facts):
    """Return open.md: one short message a person can answer in one reply."""
    facts = shown_facts(facts, deck)
    all_entries = open_entries(deck, facts)
    real = [e for e in all_entries if e['kind'] == 'guess'
            or e.get('status') in REAL_STATUSES]
    given = [e for e in all_entries
             if e['kind'] == 'fact' and e.get('status') == 'given']
    title = fill(deck.get('title', ''), facts) if isinstance(deck, dict) else ''
    head = f"# {_open_word(deck, 'openTitle')}: {title}"
    if not real and not given:
        return _localize(f"{head}\n\n{_open_word(deck, 'openNothing')}\n", deck)
    lines = [head, '', _open_word(deck, 'openIntro'), '']
    lines += [f'{i}. {_open_entry_question(entry, deck)}' for i, entry in enumerate(real, 1)]
    if given:
        lines.append(f"{len(real) + 1}. {_open_word(deck, 'openGiven')}")
        for entry in given:
            text = _given_words(entry, deck)
            if text:
                lines.append(f"   - {text}")
        lines.append(f"   {_open_word(deck, 'openRight')}")
    return _localize('\n'.join(lines) + '\n', deck)
