"""Small, careful removers of comments and whitespace for the built page.

They never touch the inside of strings, template literals or regular
expressions. CSS keeps one space where the source had one, so selectors and
calc() expressions stay the same.
"""
import re

_JS_NUMBER = re.compile(
    r'0[xX][0-9a-fA-F_]+n?|0[bB][01_]+n?|0[oO][0-7_]+n?|'
    r'(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?n?')
_JS_WORD = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*')
_JS_OPS = (
    '>>>=', '===', '!==', '**=', '>>>', '&&=', '||=', '??=', '...', '<<=', '>>=',
    '=>', '==', '!=', '<=', '>=', '&&', '||', '??', '++', '--', '+=', '-=', '*=',
    '/=', '%=', '&=', '|=', '^=', '<<', '>>', '**', '?.',
)
_DELIMS = set('{}()[];,')
_REGEX_WORDS = {
    'return', 'throw', 'case', 'delete', 'void', 'typeof', 'instanceof', 'in',
    'of', 'new', 'yield', 'await', 'else', 'do',
}


def _read_string(src, i):
    quote = src[i]
    j = i + 1
    n = len(src)
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == quote:
            return j + 1
        if c in '\r\n':
            return j
        j += 1
    return n


def _read_js_until_brace(src, j):
    """Skip a ${ ... } expression inside a template literal; return index after }."""
    n = len(src)
    depth = 1
    while j < n and depth:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c in '\'"':
            j = _read_string(src, j)
            continue
        if c == '`':
            j = _read_template(src, j)
            continue
        if c == '/' and j + 1 < n and src[j + 1] == '/':
            j += 2
            while j < n and src[j] not in '\r\n':
                j += 1
            continue
        if c == '/' and j + 1 < n and src[j + 1] == '*':
            k = src.find('*/', j + 2)
            j = (k + 2) if k >= 0 else n
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        j += 1
    return j


def _read_template(src, i):
    """Return the index after a template literal starting at i."""
    n = len(src)
    j = i + 1
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c == '`':
            return j + 1
        if c == '$' and j + 1 < n and src[j + 1] == '{':
            j = _read_js_until_brace(src, j + 2)
            continue
        j += 1
    return n


def _read_regex(src, i):
    """Return the index after /re/flags starting at i, or None if it is not one."""
    n = len(src)
    j = i + 1
    in_class = False
    while j < n:
        c = src[j]
        if c == '\\':
            j += 2
            continue
        if c in '\r\n':
            return None
        if c == '[':
            in_class = True
        elif c == ']':
            in_class = False
        elif c == '/' and not in_class:
            j += 1
            while j < n and (src[j].isalpha()):
                j += 1
            return j
        j += 1
    return None


def _needs_space(prev_kind, prev_tok, kind, tok):
    wordy = ('word', 'num', 'str', 'template', 'regex')
    if prev_kind in wordy and kind in wordy:
        return True
    if prev_kind == 'punct' and kind == 'punct':
        if prev_tok in _DELIMS or tok in _DELIMS:
            return False
        joined = prev_tok + tok
        for op in _JS_OPS:
            if joined.startswith(op):
                return True
        if joined.startswith('//') or joined.startswith('/*'):
            return True
        return prev_tok not in ('(', '[', '{', ',', ';', ':') and tok not in (')', ']', '}')
    if prev_kind == 'punct' and prev_tok in ('/',):
        return False
    if kind == 'regex' and prev_kind == 'word' and prev_tok in _REGEX_WORDS:
        return True
    return False


def _newline_needed(prev_kind, prev_tok, kind, tok):
    if prev_kind == 'punct' and prev_tok in (';', '{', '}', ',', '(', '[', ':', '?', '=>'):
        if prev_tok != '}' or tok not in ('(', '[', '/', '+', '-', '`'):
            return False
    if prev_kind == 'punct' and prev_tok not in _DELIMS and prev_tok not in (')', ']', '}', '++', '--', '.', '?.'):
        return False
    if kind == 'punct' and tok in (';', ',', ')', ']', '}', '.', ':', '?'):
        return False
    if kind == 'punct' and tok not in _DELIMS and tok not in (')', ']', '}', '++', '--', '.', '?.'):
        return False
    return True


def minify_js(src):
    """Remove comments and indentation; keep every string and any needed newline as written."""
    out = []
    i = 0
    n = len(src)
    pending = ''
    last_kind = None
    last_tok = ''
    regex_allowed = True

    def emit(tok, kind):
        nonlocal pending, last_kind, last_tok
        if out:
            if pending == '\n':
                if _newline_needed(last_kind, last_tok, kind, tok):
                    out.append('\n')
                elif _needs_space(last_kind, last_tok, kind, tok):
                    out.append(' ')
            elif pending == ' ' and _needs_space(last_kind, last_tok, kind, tok):
                out.append(' ')
        out.append(tok)
        last_kind, last_tok = kind, tok
        pending = ''

    while i < n:
        c = src[i]
        if c in ' \t\r\n\f\v':
            if c in '\r\n':
                pending = '\n'
                if c == '\r' and i + 1 < n and src[i + 1] == '\n':
                    i += 1
            elif pending == '':
                pending = ' '
            i += 1
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            i += 2
            while i < n and src[i] not in '\r\n':
                i += 1
            if pending == '':
                pending = ' '
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            end = src.find('*/', i + 2)
            block = src[i:end + 2] if end >= 0 else src[i:]
            pending = '\n' if ('\n' in block or '\r' in block) else (pending or ' ')
            i = end + 2 if end >= 0 else n
            continue
        if c in '\'"':
            j = _read_string(src, i)
            emit(src[i:j], 'str')
            regex_allowed = False
            i = j
            continue
        if c == '`':
            j = _read_template(src, i)
            emit(src[i:j], 'template')
            regex_allowed = False
            i = j
            continue
        if c == '/' and regex_allowed:
            j = _read_regex(src, i)
            if j is not None:
                emit(src[i:j], 'regex')
                regex_allowed = False
                i = j
                continue
        if c.isalpha() or c in '_$' or ord(c) > 127:
            m = _JS_WORD.match(src, i)
            if m:
                tok = m.group(0)
                emit(tok, 'word')
                regex_allowed = tok in _REGEX_WORDS
                i = m.end()
                continue
        if c.isdigit() or (c == '.' and i + 1 < n and src[i + 1].isdigit()):
            m = _JS_NUMBER.match(src, i)
            if m:
                tok = m.group(0)
                emit(tok, 'num')
                regex_allowed = False
                i = m.end()
                continue
        for op in _JS_OPS:
            if src.startswith(op, i):
                emit(op, 'punct')
                regex_allowed = op not in (')', ']', '++', '--', '.', '?.')
                i += len(op)
                break
        else:
            tok = c
            emit(tok, 'punct')
            regex_allowed = tok not in (')', ']', '++', '--')
            i += 1
    return ''.join(out)


def filter_css(text, style):
    """Drop rules that mention another style's stage class (#stage.style-other)."""
    if not style:
        return text
    out = []
    i = 0
    n = len(text)

    def skip_ws_comments(j):
        while j < n:
            if text[j] in ' \t\r\n\f':
                j += 1
            elif text[j:j + 2] == '/*':
                k = text.find('*/', j + 2)
                j = (k + 2) if k >= 0 else n
            else:
                break
        return j

    def read_until(j, stops):
        start = j
        depth = 0
        while j < n:
            c = text[j]
            if c in '"\'':
                q = c
                j += 1
                while j < n:
                    if text[j] == '\\':
                        j += 2
                        continue
                    if text[j] == q:
                        j += 1
                        break
                    j += 1
                continue
            if c == '(':
                depth += 1
            elif c == ')':
                depth = max(0, depth - 1)
            elif depth == 0 and c in stops:
                break
            j += 1
        return text[start:j], j

    def read_block(j):
        start = j
        depth = 1
        while j < n and depth:
            c = text[j]
            if c in '"\'':
                q = c
                j += 1
                while j < n:
                    if text[j] == '\\':
                        j += 2
                        continue
                    if text[j] == q:
                        j += 1
                        break
                    j += 1
                continue
            if text[j:j + 2] == '/*':
                k = text.find('*/', j + 2)
                j = (k + 2) if k >= 0 else n
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
            j += 1
        return text[start:j], j

    def split_selectors(prelude):
        parts, depth, start = [], 0, 0
        for at, char in enumerate(prelude):
            depth += (char == '(') - (char == ')')
            if char == ',' and depth == 0:
                parts.append(prelude[start:at])
                start = at + 1
        return parts + [prelude[start:]]

    def keep_selector(sel):
        name = r'\.style-([A-Za-z0-9_-]+)'
        excluded = re.findall(r':not\(\s*(?:#stage)?' + name + r'\s*\)', sel)
        named = re.findall(name, re.sub(r':not\([^()]*\)', '', sel))
        return style not in excluded and (not named or style in named)

    while i < n:
        i = skip_ws_comments(i)
        if i >= n:
            break
        prelude, j = read_until(i, '{;')
        if j >= n or text[j] == ';':
            out.append(text[i:j + 1])
            i = j + 1
            continue
        body, k = read_block(j + 1)
        inner = body[:-1] if body.endswith('}') else body
        trimmed = prelude.strip()
        if trimmed.startswith('@'):
            name = re.match(r'@[A-Za-z-]+', trimmed)
            at = name.group(0).lower() if name else ''
            if at in ('@media', '@supports', '@layer', '@container', '@document',
                      '@scope', '@starting-style'):
                out.append(prelude + '{' + filter_css(inner, style) + '}')
            else:
                out.append(prelude + '{' + inner + '}')
        else:
            parts = split_selectors(prelude)
            kept = [part for part in parts if keep_selector(part)]
            if kept:
                out.append(','.join(kept) + '{' + inner + '}')
        i = k
    return ''.join(out)


def minify_css(text):
    """Remove comments and repeated whitespace, keeping strings and one space where needed."""
    out = []
    i = 0
    n = len(text)
    pending = False

    def emit_space():
        nonlocal pending
        if out and pending:
            prev = out[-1][-1:] if out[-1] else ''
            if prev not in '{};,':
                out.append(' ')

    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] == '*':
            end = text.find('*/', i + 2)
            i = end + 2 if end >= 0 else n
            pending = True
            continue
        if c in ' \t\r\n\f':
            pending = True
            i += 1
            continue
        if c in '"\'':
            emit_space()
            pending = False
            j = i + 1
            while j < n:
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == c:
                    j += 1
                    break
                j += 1
            out.append(text[i:j])
            i = j
            continue
        if c in '{};,':
            if out and out[-1] == ' ':
                out.pop()
            pending = False
            # drop a semicolon right before a closing brace
            if c == '}':
                while out and out[-1] == ';':
                    out.pop()
            out.append(c)
            i += 1
            continue
        if c == ':':
            emit_space()
            pending = False
            out.append(c)
            i += 1
            while i < n and text[i] in ' \t\r\n\f':
                i += 1
            continue
        if c == '!':
            if out and out[-1] == ' ':
                out.pop()
            pending = False
            out.append(c)
            i += 1
            continue
        emit_space()
        pending = False
        out.append(c)
        i += 1
    return ''.join(out).strip()
