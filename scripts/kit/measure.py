"""Turn one slide's DOM measurement and screenshots into findings.

No Pillow import at module level: rehearse imports this only after it has checked
that Pillow is installed, so a missing install still gets the clear KitError.
"""
import json
import math
import re
from pathlib import Path

from . import numbers
from .errors import KitError


def _lum(rgb):
    def channel(value):
        v = max(0.0, min(255.0, float(value))) / 255.0
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb[:3])
    return .2126 * r + .7152 * g + .0722 * b


def ratio(a, b):
    high, low = sorted((_lum(a), _lum(b)), reverse=True)
    return (high + .05) / (low + .05)


def blend(bg, fg, alpha):
    alpha = max(0.0, min(1.0, alpha))
    return tuple(bg[i] + (fg[i] - bg[i]) * alpha for i in range(3))


def _css_rgba(text):
    """Parse a computed css colour into (rgb, alpha), or None."""
    match = re.match(r'^\s*rgba?\(([^)]+)\)\s*$', str(text or ''))
    if not match:
        return None
    parts = [p for p in re.split(r'[,\s/]+', match.group(1).strip()) if p]
    if len(parts) < 3:
        return None
    try:
        values = [float(p) for p in parts[:4]]
    except ValueError:
        return None
    alpha = values[3] if len(values) > 3 else 1.0
    return tuple(values[:3]), alpha


def need_for(item):
    if item.get('sz', 0) >= 40 or (item.get('bold') and item.get('sz', 0) >= 27):
        return 3.0
    return 4.5


def _img_box(box, m, img):
    stage = m['stage']
    vp = m.get('viewport') or {'w': img.width, 'h': img.height}
    sx = img.width / float(vp['w'])
    sy = img.height / float(vp['h'])
    scale = stage['scale']
    left = (stage['x'] + box[0] * scale) * sx
    top = (stage['y'] + box[1] * scale) * sy
    right = (stage['x'] + box[2] * scale) * sx
    bottom = (stage['y'] + box[3] * scale) * sy
    left = max(0, min(img.width, int(math.floor(left))))
    top = max(0, min(img.height, int(math.floor(top))))
    right = max(0, min(img.width, int(math.ceil(right))))
    bottom = max(0, min(img.height, int(math.ceil(bottom))))
    return left, top, right, bottom


def _ink_mask(normal, textless, box, m):
    """Mask of pixels where text was drawn (normal differs from the textless screenshot)."""
    from PIL import ImageChops, ImageFilter
    left, top, right, bottom = _img_box(box, m, normal)
    if right - left < 2 or bottom - top < 2:
        return None, None
    a = normal.crop((left, top, right, bottom)).convert('RGB')
    b = textless.crop((left, top, right, bottom)).convert('RGB')
    try:
        diff = ImageChops.difference(a, b)
        r, g, bl = diff.split()
        bright = ImageChops.lighter(ImageChops.lighter(r, g), bl)
        mask = bright.point(lambda v: 255 if v >= 8 else 0)
        counts = mask.histogram()
        if len(counts) <= 255 or counts[255] < 4:
            return None, b
        mask = mask.filter(ImageFilter.MaxFilter(3))
        return mask, b
    except Exception:
        return None, b


def _cluster_colours(img, box, m, normal=None):
    left, top, right, bottom = _img_box(box, m, img)
    if right - left < 1 or bottom - top < 1:
        return []
    crop = img.crop((left, top, right, bottom)).convert('RGB')
    if crop.getcolors(maxcolors=64) is not None:
        cols = crop.getcolors(maxcolors=64)
        total = crop.width * crop.height
    else:
        quant = crop.quantize(colors=12)
        palette = quant.getpalette() or []
        counts = quant.histogram()
        cols = []
        total = 0
        for index, count in enumerate(counts):
            if not count or index * 3 + 2 >= len(palette):
                continue
            cols.append((count, tuple(palette[index * 3:index * 3 + 3])))
            total += count
    if not cols or not total:
        return []
    keep = [(count, rgb) for count, rgb in cols if count >= total * .03]
    if not keep:
        keep = [max(cols, key=lambda pair: pair[0])]
    return keep


def _clusters_masked(img, box, m, mask):
    left, top, right, bottom = _img_box(box, m, img)
    if right - left < 1 or bottom - top < 1:
        return []
    crop = img.crop((left, top, right, bottom)).convert('RGB')
    if mask is not None and (mask.width != crop.width or mask.height != crop.height):
        mask = None
    if mask is None:
        return _cluster_colours(img, box, m)
    quant = crop.quantize(colors=12)
    palette = quant.getpalette() or []
    counts = quant.histogram(mask=mask)
    cols = []
    total = 0
    for index, count in enumerate(counts):
        if not count or index * 3 + 2 >= len(palette):
            continue
        cols.append((count, tuple(palette[index * 3:index * 3 + 3])))
        total += count
    if not cols or not total:
        return []
    keep = [(count, rgb) for count, rgb in cols if count >= total * .03]
    if not keep:
        keep = [max(cols, key=lambda pair: pair[0])]
    return keep


def _item_colour(item, colour=None):
    if colour is None:
        col = item.get('col') or [0, 0, 0, 1]
        return col[:3], col[3] * item.get('op', 1)
    base = colour[:3]
    alpha = colour[3] if len(colour) > 3 else 1.0
    return base, alpha * item.get('op', 1)


def _worst_over(clusters, item, colour=None):
    if not clusters:
        return None
    base, alpha = _item_colour(item, colour)
    worst = None
    for _, bg in clusters:
        shown = blend(bg, base, alpha)
        value = ratio(bg, shown)
        if worst is None or value < worst[0]:
            worst = (value, bg)
    return worst


def _pixel_diff(normal, textless, box, m):
    if normal is None or textless is None:
        return None
    from PIL import ImageChops
    left, top, right, bottom = _img_box(box, m, normal)
    if right - left < 2 or bottom - top < 2:
        return None
    a = normal.crop((left, top, right, bottom)).convert('RGB')
    b = textless.crop((left, top, right, bottom)).convert('RGB')
    try:
        diff = ImageChops.difference(a, b)
        r, g, bl = diff.split()
        bright = ImageChops.lighter(ImageChops.lighter(r, g), bl)
        hist = bright.histogram()
        changed = sum(hist[16:])
        return changed / float(a.width * a.height)
    except Exception:
        return None


def contrast_against(item, textless, m, colour=None, normal=None, masked=None):
    """Worst contrast of the text colour against the background pixels behind it."""
    if textless is None:
        return None
    box = (item['x'], item['y'], item['r'], item['d'])
    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
        return None
    if masked is not None:
        mask, _ = _ink_mask(masked, textless, box, m)
        clusters = _clusters_masked(textless, box, m, mask) if mask is not None \
            else _cluster_colours(textless, box, m)
    elif normal is not None:
        mask, _ = _ink_mask(normal, textless, box, m)
        clusters = _clusters_masked(textless, box, m, mask) if mask is not None \
            else _cluster_colours(textless, box, m)
    else:
        clusters = _cluster_colours(textless, box, m)
    return _worst_over(clusters, item, colour)


def contrast_full_box(item, textless, m):
    if textless is None:
        return None
    box = (item['x'], item['y'], item['r'], item['d'])
    if box[2] - box[0] < 1 or box[3] - box[1] < 1:
        return None
    return _worst_over(_cluster_colours(textless, box, m), item)


def _panel_edges(panel):
    if not isinstance(panel, dict):
        return None
    box = _box4(panel.get('box'))
    if not box:
        return None
    sides = set(panel.get('sides') or [])
    if not sides:
        sides = {'top', 'right', 'bottom', 'left'}
    return box, sides


def _panel_dom_gap(item):
    edges = _panel_edges(item.get('panel'))
    if not edges:
        return None
    (px, py, pr, pb), sides = edges
    dists = []
    if 'left' in sides:
        dists.append(item['x'] - px)
    if 'right' in sides:
        dists.append(pr - item['r'])
    if 'top' in sides:
        dists.append(item['y'] - py)
    if 'bottom' in sides:
        dists.append(pb - item['d'])
    return min(dists) if dists else None


def needs_glyph_mask(m, normal, textless):
    """True when a masked text screenshot is needed to judge hidden glyph parts."""
    if normal is None or textless is None:
        return False
    for item in m.get('texts') or []:
        if item.get('miss') or item.get('art') or item.get('svg'):
            continue
        gap = _panel_dom_gap(item)
        if gap is not None and gap < 12 and item.get('shadow'):
            return True
    for item in m.get('texts') or []:
        if item.get('miss'):
            continue
        text = item.get('full') or item.get('t') or ''
        if not text:
            continue
        box = (item['x'], item['y'], item['r'], item['d'])
        if box[2] - box[0] < 1 or box[3] - box[1] < 1:
            continue
        left, top, right, bottom = _img_box(box, m, textless)
        if right - left < 1 or bottom - top < 1:
            continue
        need = need_for(item)
        crop = textless.crop((left, top, right, bottom)).convert('RGB')
        cols = crop.getcolors(maxcolors=64)
        if cols is not None:
            total = crop.width * crop.height
            sig = [(c, rgb) for c, rgb in cols if c >= total * .03]
            if not sig:
                sig = [max(cols, key=lambda pair: pair[0])]
            worst = _worst_over(sig, item)
            if worst is None or worst[0] >= need - .05:
                continue
            if len(sig) <= 1:
                continue
            ink = contrast_against(item, textless, m, normal=normal)
            if ink is None or ink[0] >= need - .05:
                return True
        else:
            ink = contrast_against(item, textless, m, normal=normal)
            if ink is None or ink[0] >= need - .05:
                return True
    return False


# ---- layout, text and language helpers ----

_ARABIC_RE = re.compile(
    r'[\u0621-\u065F\u066E-\u06D3\u06D5\u06E5-\u06E6\u06EE-\u06EF'
    r'\u06FA-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFD\uFE70-\uFEFC]')
_ARABIC_DIGITS_RE = re.compile(r'[\u0660-\u0669\u06F0-\u06F9]')
_LATIN_DIGITS_RE = re.compile(r'[0-9]')
_KIT_EN = None
_TRANS_CACHE = {}


def _box4(box):
    if not box:
        return None
    if isinstance(box, dict):
        x = float(box.get('x') or 0)
        y = float(box.get('y') or 0)
        return (x, y, x + float(box.get('w') or 0), y + float(box.get('h') or 0))
    return tuple(float(v) for v in box[:4])


def _overlap(a, b):
    if not a or not b:
        return (0.0, 0.0)
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return (max(0.0, w), max(0.0, h))


def _card_overflow(item, b, card):
    """True when the text ink leaves the visible sides of its box."""
    if not card:
        return False
    sides = item.get('cardSides')
    if sides is None:
        sides = ('top', 'right', 'bottom', 'left')
    checks = {
        'left': b[0] < card[0] - 3,
        'top': b[1] < card[1] - 3,
        'right': b[2] > card[2] + 3,
        'bottom': b[3] > card[3] + 3,
    }
    if any(checks[side] for side in sides if side in checks):
        return True
    return bool(item.get('overBox'))


def _has_arabic(text):
    return bool(_ARABIC_RE.search(str(text or '')))


def _digit_scripts(text):
    text = str(text or '')
    out = set()
    if _ARABIC_DIGITS_RE.search(text):
        out.add('arabic-indic')
    if _LATIN_DIGITS_RE.search(text):
        out.add('latin')
    return out


def _kit_english():
    global _KIT_EN
    if _KIT_EN is not None:
        return _KIT_EN
    values = set()
    try:
        words = json.loads((Path(__file__).resolve().parents[2] / 'engine' /
                            'words.json').read_text(encoding='utf-8'))
        for value in words.values():
            if isinstance(value, str) and len(value.strip()) >= 2:
                values.add(value.strip())
    except Exception:
        pass
    extra = (
        'Slide', 'Section', 'Backup', 'Progress', 'one fewer', 'one more', 'Value',
        'Code', 'no value', 'Show speaker notes', 'Edit text', 'Jump to a slide',
        'Reset this slide', 'Save a new file', 'Unsaved changes', 'Changes made',
        'No changes yet.', 'Speaker notes', 'Source', 'Title', 'Subtitle', 'Event',
        'Top right', 'Text', 'Sub-line', 'Number', 'Unit', 'First side', 'Second side',
        'Verdict', 'Caption', 'Chart text', 'Slider label', 'Slider unit', 'Question',
        'Explanation', 'Result line', 'Quote', 'Who', 'Role', 'Callout', 'Reading copy',
        'Contents', 'Show as slides', 'Reading page', 'Chart data', 'Label', 'Series',
        'Target:', 'Marker:', 'Total', 'The chart values appear when JavaScript is on.',
        'Backup slides', 'Slide {n} of {total}', 'Saved', 'Save cancelled.'
    )
    values.update(extra)
    _KIT_EN = values
    return values


_KIT_NORM = None


def _kit_english_norm():
    global _KIT_NORM
    if _KIT_NORM is None:
        items = []
        seen = set()
        for phrase in _kit_english():
            pnorm = ' '.join(phrase.split()).casefold()
            if pnorm and pnorm not in seen:
                seen.add(pnorm)
                items.append((phrase, pnorm))
        items.sort(key=lambda pair: len(pair[1]), reverse=True)
        _KIT_NORM = items
    return _KIT_NORM


def _translated_lower(lang):
    key = str(lang or '').split('-')[0].lower()
    if key in _TRANS_CACHE:
        return _TRANS_CACHE[key]
    out = set()
    try:
        table = json.loads((Path(__file__).with_name('languages.json'))
                           .read_text(encoding='utf-8')).get('languages') or {}
        entry = table.get(key) or {}
        for value in (entry.get('words') or {}).values():
            if isinstance(value, str):
                out.add(' '.join(value.split()).casefold())
    except Exception:
        pass
    _TRANS_CACHE[key] = out
    return out


def _english_kit_hit(text, lang):
    norm = ' '.join(str(text or '').split())
    if not norm:
        return None
    if str(lang or '').lower().startswith('en'):
        return None
    if re.match(r'^Slide\s+\S+\s+of\s+\S+', norm):
        return 'Slide ... of ...'
    low = norm.casefold()
    if re.match(r'^backup\s+\S+\s+of\s+\S+', low):
        return 'Backup ... of ...'
    if not re.search(r'[a-z]', low):
        return None
    transformed = _translated_lower(lang)
    for phrase, pnorm in _kit_english_norm():
        if not pnorm or pnorm in transformed:
            continue
        if low == pnorm:
            return phrase
    return None


def _english_kit_in_chrome(text, lang):
    norm = ' '.join(str(text or '').split())
    if not norm:
        return None
    found = _english_kit_hit(norm, lang)
    if found:
        return found
    if str(lang or '').lower().startswith('en'):
        return None
    low = norm.casefold()
    if not re.search(r'[a-z]', low):
        return None
    transformed = _translated_lower(lang)
    for phrase, pnorm in _kit_english_norm():
        if len(pnorm) < 4 or pnorm in transformed:
            continue
        if re.search(r'(?<![A-Za-z])' + re.escape(pnorm) + r'(?![A-Za-z])', low):
            return phrase
    return None


# ---- chart numbers and labels ----

def plain_text(value, facts):
    if value is None:
        return ''
    text = str(value)
    text = re.sub(r'\{\{([\w-]+)\}\}',
                  lambda m: _fact_show(facts.get(m.group(1)), m.group(0)), text)
    return ' '.join(text.replace('**', '').split())


def _fact_show(fact, fallback):
    if not isinstance(fact, dict):
        return fallback
    shown = fact.get('show')
    if shown is None:
        shown = fact.get('value')
    return '' if shown is None else str(shown)


def _parse_simple_number(text, locale='en-US'):
    if isinstance(text, bool) or text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text) if math.isfinite(float(text)) else None
    info = numbers.parse_number_info(str(text), locale)
    return info[0] if info is not None else None


def resolve_number(value, facts, locale='en-US'):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    text = str(value).strip()
    match = re.fullmatch(r'\{\{([\w-]+)\}\}', text)
    if match:
        fact = facts.get(match.group(1))
        if not isinstance(fact, dict):
            return None
        raw = fact.get('value')
        if raw is None:
            raw = fact.get('show')
        return _parse_simple_number(raw, locale)
    return _parse_simple_number(text, locale)


def _matches_value(shown_num, shown_text, expected, locale='en-US'):
    if shown_num is None or expected is None:
        return None
    info = numbers.parse_number_info(shown_text, locale)
    if info is None:
        return None
    base, decimals, scale = info
    if base and shown_num:
        ratio = abs(shown_num / base)
        for factor in (1e3, 1e6, 1e9, 1e12):
            if abs(ratio - factor) <= factor * 1e-6:
                scale = factor
                break
    return numbers.candidate_matches((float(shown_num), decimals, scale), float(expected))


def _norm(text):
    return ' '.join(str(text or '').split())


def _find_label(texts, expected):
    want = _norm(expected)
    for t in texts:
        if _norm(t.get('text')) == want or _norm(t.get('text')).rstrip('…') == want.rstrip('…'):
            return True
        if t.get('tip') and (_norm(t['tip']) == want or want in _norm(t['tip'])):
            return True
    joined = _norm(' '.join(t.get('text', '') for t in texts))
    if want and want in joined:
        return True
    if len(want) >= 8:
        stem = want[:max(4, len(want) // 2)]
        if any(_norm(t.get('text', '')).startswith(stem) for t in texts):
            return True
    return False


def _axis_number(text, locale='en-US'):
    """A number only when the label itself is numeric (not "XL 42" or a month)."""
    norm = str(text or '').strip()
    if not re.match(r'^[-+\u2212]?[€$£¥]?\s*[\d\u0660-\u0669\u06F0-\u06F9]', norm):
        return None
    return _parse_simple_number(norm, locale)


def _point_segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if abs(dx) < 1e-12 and abs(dy) < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _polyline_distance(px, py, points):
    if not points:
        return None
    if len(points) == 1:
        return math.hypot(px - points[0]['x'], py - points[0]['y'])
    best = None
    for a, b in zip(points, points[1:]):
        dist = _point_segment_distance(px, py, a['x'], a['y'], b['x'], b['y'])
        if best is None or dist < best:
            best = dist
    return best


def _analyse_explore_chart(model, chart, where, facts, add, texts, lines, svg_box, locale):
    series = model.get('series') or []
    expected_names = [plain_text(s.get('name'), facts) if isinstance(s, dict) else ''
                      for s in series]
    name_texts = [t for t in texts if 'la' in (t.get('cls') or '').split()]
    for k, name in enumerate(expected_names):
        if name and not _find_label(name_texts, name):
            add('must', where, f'Chart line "{name}" is not labelled on the chart',
                box=svg_box, action='show each series name beside its line or in a legend.')
    markers = chart.get('markers') or []
    paths = [[pt for run in (line.get('runs') or []) for pt in run] for line in lines]
    strokes = [str(line.get('stroke') or '') for line in lines]
    used_paths = set()
    for k, marker in enumerate(markers):
        cx, cy = marker.get('cx'), marker.get('cy')
        if cx is None or cy is None:
            continue
        if (cx < svg_box[0] - 2 or cx > svg_box[2] + 2
                or cy < svg_box[1] - 2 or cy > svg_box[3] + 2):
            add('must', where, 'The slider marker is drawn outside the chart',
                box=(cx - 20, cy - 20, cx + 20, cy + 20),
                action='keep the slider range and the chart range the same so the marker stays inside the chart.')
            continue
        fill = str(marker.get('fill') or '')
        pk = None
        for i, stroke in enumerate(strokes):
            if stroke and stroke == fill and i not in used_paths:
                pk = i
                break
        if pk is None and k < len(paths) and k not in used_paths:
            pk = k
        if pk is not None:
            used_paths.add(pk)
            points = paths[pk]
        elif len(paths) == 1:
            points = paths[0]
        else:
            points = [pt for path in paths for pt in path]
        dist = _polyline_distance(cx, cy, points)
        if dist is not None and dist > 5.0:
            name = expected_names[k] if k < len(expected_names) and expected_names[k] \
                else f'line {k + 1}'
            add('must', where,
                f'The slider marker on "{name}" is {dist:.0f} px away from its line',
                box=(cx - 24, cy - 24, cx + 24, cy + 24),
                action='put the marker on the same curve that is drawn, at every value.')


def analyse_chart(model, chart, where, facts, add, slide_box, locale='en-US'):
    if not chart:
        return
    svg_box = [chart['svg']['x'], chart['svg']['y'],
               chart['svg']['x'] + chart['svg']['w'], chart['svg']['y'] + chart['svg']['h']]
    if chart.get('bad'):
        first = chart['bad'][0]
        add('must', where, f'The chart has "{first["value"][:24]}" in its drawing '
            f'({first["tag"]} {first["attr"]})', box=svg_box,
            action='fix the chart data and formulas so every point has a number.')
    lines = chart.get('lines') or []
    texts = chart.get('texts') or []
    series = model.get('series') if isinstance(model.get('series'), list) else None
    data = model.get('data') if isinstance(model.get('data'), list) else None
    _analyse_highlight(model, chart, where, add)

    for t in texts:
        shown = _norm(t.get('text'))
        tip = _norm(t.get('tip'))
        if shown and ('…' in shown or '...' in shown
                      or (tip and tip != shown and len(tip) > len(shown))):
            add('must', where, f'Chart label "{tip or shown}" is cut with "..."',
                box=_box4(t.get('box')) or svg_box,
                action='let the label wrap or give it more room; never cut a label.')
    target = model.get('target') if isinstance(model.get('target'), dict) else None
    if target and target.get('label') is not None:
        expected = resolve_number(target.get('value'), facts, locale)
        label = plain_text(target.get('label'), facts)
        info = numbers.parse_number_info(label, locale) if expected is not None else None
        if info is not None and not numbers.candidate_matches(info, expected):
            add('must', where,
                f'Target label "{label[:60]}" does not match its value {expected:g}',
                box=svg_box, action='make the target label and the target value agree.')

    # lines: duplicate colours or dash styles
    if len(lines) > 1:
        names = []
        if series:
            names = [plain_text(s.get('name'), facts) if isinstance(s, dict) else ''
                     for s in series]
        seen = {}
        dup = None
        for k, line in enumerate(lines):
            key = (line.get('stroke'), line.get('dash'))
            if key in seen and dup is None:
                dup = (seen[key], k, line.get('stroke'), line.get('dash'))
            seen.setdefault(key, k)
        if dup:
            a, b, stroke, dash = dup
            na = names[a] if a < len(names) and names[a] else f'line {a + 1}'
            nb = names[b] if b < len(names) and names[b] else f'line {b + 1}'
            add('must', where, f'Chart lines "{na}" and "{nb}" have the same colour ({stroke})',
                box=svg_box, action='give each line a different colour or dash pattern.')

    if model.get('type') == 'explore':
        _analyse_explore_chart(model, chart, where, facts, add, texts, lines,
                               svg_box, locale)
        return

    if series and chart.get('lines') is not None and not data:
        _analyse_line_chart(model, chart, where, facts, add, texts, lines, svg_box, locale)
    elif data:
        _analyse_bar_chart(model, chart, where, facts, add, texts, svg_box, locale)


def _analyse_line_chart(model, chart, where, facts, add, texts, lines, svg_box, locale='en-US'):
    series = model.get('series') or []
    expected_names = []
    for k, raw in enumerate(series):
        if not isinstance(raw, dict):
            continue
        name = plain_text(raw.get('name'), facts)
        expected_names.append(name)
        if not name:
            add('must', where, f'Chart line {k + 1} has no name; add a "name" to its series.',
                box=svg_box, action='give every line a name so the chart can be read.')
    name_texts = []
    for t in texts:
        classes = (t.get('cls') or '').split()
        if 'la' in classes:
            name_texts.append(t)
    for k, name in enumerate(expected_names):
        if not name:
            continue
        if not _find_label(name_texts, name):
            add('must', where, f'Chart line "{name}" is not labelled on the chart',
                box=svg_box, action='show each series name beside its line or in a legend.')
    # path points in slide coordinates
    xmap = None
    runs = []
    for line in lines:
        pts = [pt for run in (line.get('runs') or []) for pt in run]
        if pts:
            runs.append(pts)
    all_pts = [pt for pts in runs for pt in pts]
    if not all_pts:
        if series:
            add('must', where, 'No line was drawn for the chart',
                box=svg_box, action='check the series points and the chart drawing.')
        return
    min_x = min(p['x'] for p in all_pts)
    max_x = max(p['x'] for p in all_pts)
    min_y = min(p['y'] for p in all_pts)
    max_y = max(p['y'] for p in all_pts)
    numeric = [t for t in texts if t.get('num') is not None]
    y_ticks = []
    for t in numeric:
        if 'la' in (t.get('cls') or '').split():
            continue
        b = t['box']
        cx = b['x'] + b['w'] / 2
        if b['x'] + b['w'] <= min_x + 1.5 or b['x'] >= max_x - 1.5:
            y_ticks.append(t)
    y_ticks.sort(key=lambda t: t['num'])
    if len(y_ticks) >= 2 and y_ticks[-1]['num'] != y_ticks[0]['num']:
        xs = [t['num'] for t in y_ticks]
        ys = [t['box']['y'] + t['box']['h'] / 2 for t in y_ticks]
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        den = sum((x - mx) ** 2 for x in xs)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0
        intercept = my - slope * mx
        plot_h = max(1.0, max_y - min_y)
        tick_tol = max(2.5, plot_h * .008)
        bad_tick = None
        for t, x, y in zip(y_ticks, xs, ys):
            if abs(intercept + slope * x - y) > tick_tol:
                bad_tick = t
                break
        if bad_tick is not None:
            add('must', where, f'Value label "{bad_tick["text"]}" does not sit on the scale '
                f'its position shows', box=svg_box,
                action='keep every value label at its number on the scale.')
        # points against the scale
        for k, raw in enumerate(series):
            if not isinstance(raw, dict):
                continue
            name = expected_names[k] if k < len(expected_names) else f'line {k + 1}'
            points = raw.get('points')
            if not isinstance(points, list) or not points:
                continue
            clean = []
            for p in points:
                if isinstance(p, (list, tuple)) and len(p) >= 2:
                    px = resolve_number(p[0], facts, locale)
                    py = resolve_number(p[1], facts, locale)
                    if px is not None and py is not None:
                        clean.append((px, py))
            clean.sort(key=lambda pair: pair[0])
            if not clean or k >= len(runs):
                continue
            drawn = runs[k]
            if len(clean) > 600 or len(drawn) != len(clean):
                if len(clean) <= 600:
                    add('must', where, f'Chart line "{name}" draws {len(drawn)} points '
                        f'but the data has {len(clean)}', box=svg_box,
                        action='fix the line data or the way the line is drawn.')
                continue
            tol = max(3.0, plot_h * .015)
            bad = None
            for j, ((px, py), pt) in enumerate(zip(clean, drawn)):
                want_y = intercept + slope * py
                if abs(pt['y'] - want_y) > tol:
                    bad = (j, py, pt['y'], want_y)
                    break
            if bad:
                j, py, have, want = bad
                add('must', where, f'Chart line "{name}" point {j + 1} (value {py:g}) '
                    f'is drawn at y {have:.0f}, not at y {want:.0f}', box=svg_box,
                    action='fix the line scale or the data so the drawing matches the numbers.')
            # x positions linear in the data x values
            xs_data = [pair[0] for pair in clean]
            if len(set(xs_data)) > 1:
                xmean = sum(xs_data) / len(xs_data)
                px_drawn = [pt['x'] for pt in drawn]
                xdmean = sum(px_drawn) / len(px_drawn)
                denx = sum((v - xmean) ** 2 for v in xs_data)
                kx = sum((v - xmean) * (d - xdmean) for v, d in zip(xs_data, px_drawn))
                kx = kx / denx if denx else 0
                bx = xdmean - kx * xmean
                if xmap is None:
                    xmap = (kx, bx)
                plot_w = max(1.0, max_x - min_x)
                x_tol = max(3.0, plot_w * .015)
                bad_x = None
                for j, (px, pt) in enumerate(zip(xs_data, drawn)):
                    if abs(bx + kx * px - pt['x']) > x_tol:
                        bad_x = (j, px, pt['x'], bx + kx * px)
                        break
                if bad_x:
                    j, px, have, want = bad_x
                    add('must', where, f'Chart line "{name}" point {j + 1} (x {px:g}) '
                        f'is drawn at x {have:.0f}, not at x {want:.0f}', box=svg_box,
                        action='fix the x scale or the data so the drawing matches the numbers.')
    # x labels: every expected label, matching its x value and inside the data
    data_x = []
    for raw in series:
        if isinstance(raw, dict):
            for p in raw.get('points') or []:
                px = (resolve_number(p[0], facts, locale)
                      if isinstance(p, (list, tuple)) and len(p) >= 1 else None)
                if px is not None:
                    data_x.append(px)
    highest_tick = (max(t['box']['y'] + t['box']['h'] / 2 for t in y_ticks)
                    if y_ticks else max_y)
    axis_texts = [t for t in texts
                  if 'la' not in (t.get('cls') or '').split()
                  and t.get('anchor') == 'middle'
                  and t['box']['y'] + t['box']['h'] / 2 > highest_tick + 8]
    x_ticks = [t for t in axis_texts if t.get('num') is not None]
    if x_ticks and data_x:
        lo, hi = min(data_x), max(data_x)
        span = max(1.0, hi - lo)
        for t in x_ticks:
            if t['num'] < lo - span * .05 or t['num'] > hi + span * .05:
                add('must', where, f'X axis label "{t["text"]}" is outside the '
                    f'chart data range', box=svg_box,
                    action='set "xlabels" to match the data or fix the x values.')
                break
    expected_ticks = []
    xlabels = model.get('xlabels')
    if isinstance(xlabels, list) and xlabels:
        for pair in xlabels:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                val = resolve_number(pair[0], facts, locale)
                if val is not None:
                    expected_ticks.append((val, plain_text(pair[1], facts)))
    else:
        uniq = sorted(set(data_x))
        if 1 <= len(uniq) <= 5:
            expected_ticks = [(v, None) for v in uniq]
    if expected_ticks and data_x:
        kx, bx = xmap if xmap is not None else (0.0, 0.0)
        plot_w = max(1.0, max_x - min_x)
        used = set()
        for val, want_text in expected_ticks:
            hit = None
            if want_text is not None:
                for idx, t in enumerate(axis_texts):
                    if _norm(t.get('text')) == _norm(want_text):
                        hit = (idx, t)
                        break
            if hit is None and want_text is None and axis_texts:
                for idx, t in enumerate(axis_texts):
                    if idx in used:
                        continue
                    n = t.get('num')
                    if n is None:
                        n = _axis_number(t.get('text'), locale)
                    if n is not None and abs(n - val) < 1e-6:
                        hit = (idx, t)
                        break
            if hit is None and (axis_texts and xmap is not None):
                want_x = bx + kx * val
                best = None
                best_d = 1e9
                for idx, t in enumerate(axis_texts):
                    if idx in used:
                        continue
                    cx = t['box']['x'] + t['box']['w'] / 2
                    dist = abs(cx - want_x)
                    if dist < best_d:
                        best_d = dist
                        best = (idx, t)
                tol = max(30.0, plot_w * .07)
                if best is not None and best_d <= tol:
                    hit = best
            if hit is None:
                label = want_text if want_text is not None else f'{val:g}'
                add('must', where, f'X axis label "{label}" is missing',
                    box=svg_box, action='show every axis label on the chart.')
                continue
            idx, t = hit
            used.add(idx)
            shown_num = _axis_number(t.get('text'), locale)
            if shown_num is not None and abs(shown_num - val) > 1e-6:
                add('must', where,
                    f'X axis label "{t["text"]}" does not match its x value {val:g}',
                    box=_box4(t.get('box')) or svg_box,
                    action='use the x value for this axis label.')
                continue
            if want_text is not None and _norm(t.get('text')) != _norm(want_text):
                add('must', where,
                    f'X axis label "{want_text}" is missing',
                    box=svg_box, action='show every axis label on the chart.')


def _bar_boxes(chart):
    bars = []
    for bar in chart.get('bars') or []:
        b = bar.get('box')
        if not b:
            continue
        bars.append({
            'cls': bar.get('cls') or '',
            'box': [b['x'], b['y'], b['x'] + b['w'], b['y'] + b['h']],
            'w': b['w'], 'h': b['h']
        })
    return bars


def _analyse_bar_chart(model, chart, where, facts, add, texts, svg_box, locale='en-US'):
    data = model.get('data') or []
    multi = bool(model.get('stack') or model.get('group'))
    stacked = bool(model.get('stack'))
    rows = []
    keys = []
    if multi:
        keys = model.get('keys')
        if not isinstance(keys, list) or not keys:
            for row in data:
                if isinstance(row, dict) and isinstance(row.get('values'), dict):
                    keys = list(row['values'].keys())
                    break
        keys = [str(k) for k in (keys or [])]
    labels = []
    expected_all = []
    for k, row in enumerate(data):
        if not isinstance(row, dict):
            continue
        label = plain_text(row.get('label'), facts)
        labels.append(label)
        if not label:
            add('must', where, f'Chart bar {k + 1} has no label; add a label in the chart data.',
                box=svg_box, action='give every bar a short label so the audience knows what it is.')
        if multi:
            vals = row.get('values')
            if isinstance(vals, dict):
                raw_values = [vals.get(key) for key in keys]
            elif isinstance(vals, list):
                raw_values = vals
            else:
                raw_values = []
            nums = [resolve_number(v, facts, locale) for v in raw_values]
            rows.append({'label': label, 'values': nums, 'raw': row})
            expected_all.extend(nums)
        else:
            value = resolve_number(row.get('value'), facts, locale)
            rows.append({'label': label, 'value': value, 'raw': row})
            expected_all.append(value)
    for label in labels:
        if label and not _find_label(texts, label):
            add('must', where, f'Category label "{label}" is not shown on the chart',
                box=svg_box, action='fix the bar label so it matches the data.')
    if multi:
        for key in keys:
            shown = plain_text(key, facts)
            if shown and not _find_label(texts, shown):
                add('must', where, f'Chart legend label "{shown}" is not shown',
                    box=svg_box, action='show every key name in the legend.')
    value_texts = [t for t in texts if 'la' in (t.get('cls') or '').split()]
    if not multi:
        if len(value_texts) != len(rows):
            add('must', where, f'The chart shows {len(value_texts)} value labels for '
                f'{len(rows)} bars', box=svg_box,
                action='show one value label for each bar, matching its number.')
        else:
            for row, text in zip(rows, value_texts):
                value = row['value']
                if value is None:
                    continue
                ok = _matches_value(text.get('num'), text.get('text'), value, locale)
                if ok is False:
                    add('must', where, f'Bar "{row["label"]}" shows "{text["text"]}" '
                        f'but its value is {value:g}', box=svg_box,
                        action='make the label and the bar size match the number in the data.')
    elif stacked and len(value_texts) == len(rows):
        for row, text in zip(rows, value_texts):
            vals = [v for v in row['values'] if v is not None]
            total = sum(vals) if vals else None
            if total is None:
                continue
            ok = _matches_value(text.get('num'), text.get('text'), total, locale)
            if ok is False:
                add('must', where, f'Stacked bar "{row["label"]}" shows "{text["text"]}" '
                    f'but its total is {total:g}', box=svg_box,
                    action='make the label and the bar segments match the summed data.')

    bars = _bar_boxes(chart)
    if not bars:
        return
    horiz = any('gx' in (b['cls'].split()) for b in bars)
    # expected segment list in drawing order
    expected = []
    if multi:
        for row in rows:
            for v in row['values']:
                if stacked and (v is None or abs(v) < 1e-12):
                    continue
                expected.append((row['label'], v))
    else:
        expected = [(row['label'], row['value']) for row in rows]
    if len(expected) != len(bars):
        add('must', where, f'The chart draws {len(bars)} bars but its data has '
            f'{len(expected)}', box=svg_box,
            action='fix the bar data or the bar drawing so every value is drawn once.')
        return
    if stacked:
        lengths = [(b['w'] if horiz else b['h']) for b in bars]
        pairs = [(abs(v), ln, label, v) for (label, v), ln in zip(expected, lengths)
                 if v is not None and abs(v) > 1e-12]
        if pairs:
            num = sum(a * ln for a, ln, _, _ in pairs)
            den = sum(a * a for a, _, _, _ in pairs)
            scale = num / den if den else 0
            worst = max(abs(ln - scale * a) for a, ln, _, _ in pairs)
            tol = max(2.0, .015 * max(lengths or [1]))
            if scale <= 0 or worst > tol:
                bad = max(pairs, key=lambda p: abs(p[1] - scale * p[0]))
                add('must', where, f'Bar "{bad[2]}" (value {bad[3]:g}) is drawn '
                    f'{bad[1]:.0f} px long, not {scale * bad[0]:.0f} px', box=svg_box,
                    action='make each stacked segment match its value in the data.')
    else:
        lengths = [(b['w'] if horiz else b['h']) for b in bars]
        mids = [((b['box'][0] + b['box'][2]) / 2 if horiz else (b['box'][1] + b['box'][3]) / 2)
                for b in bars]
        edges = []
        for b in bars:
            if horiz:
                edges.extend([b['box'][0], b['box'][2]])
            else:
                edges.extend([b['box'][1], b['box'][3]])
        best, base = None, 0.0
        for candidate in edges:
            score = sum(1 for b in bars
                        if min(abs(edge - candidate) for edge in
                               ([b['box'][0], b['box'][2]] if horiz else
                                [b['box'][1], b['box'][3]])) <= 1.5)
            if best is None or score > best:
                best, base = score, candidate
        signed = []
        for b, mid in zip(bars, mids):
            signed.append(2 * ((mid - base) if horiz else (base - mid)))
        active = [(v, s, label, ln) for (label, v), s, ln in zip(expected, signed, lengths)
                  if v is not None and abs(v) > 1e-12]
        if active:
            num = sum(v * s for v, s, _, _ in active)
            den = sum(v * v for v, _, _, _ in active)
            scale = num / den if den else 0
            tol = max(2.0, .015 * max(abs(s) for _, s, _, _ in active))
            worst = max(abs(s - scale * v) for v, s, _, _ in active)
            if abs(scale) < 1e-9 or worst > tol:
                bad = max(active, key=lambda item: abs(item[1] - scale * item[0]))
                add('must', where, f'Bar "{bad[2]}" (value {bad[0]:g}) is drawn '
                    f'{abs(bad[1]):.0f} px from the baseline, not '
                    f'{abs(scale * bad[0]):.0f} px', box=svg_box,
                    action='make the bar sizes follow the data values.')
        for (label, v), s, ln in zip(expected, signed, lengths):
            if v is not None and abs(v) <= 1e-12 and ln > 2.0:
                add('must', where, f'Bar "{label}" has value 0 but is drawn {ln:.0f} px long',
                    box=svg_box, action='draw a zero value with no length (1 px or less).')
                break


# ---- text and page checks ----

BAD_PATTERNS = [
    ('[object Object]', re.compile(r'\[object Object\]'),
     'shows [object Object]', 'replace the object with plain text.'),
    ('undefined', re.compile(r'(?<![A-Za-z0-9_])undefined(?![A-Za-z0-9_])'),
     'shows "undefined"', 'fix the value that is missing and rebuild the deck.'),
    ('NaN', re.compile(r'(?<![A-Za-z0-9_])NaN(?![A-Za-z0-9_])'),
     'shows "NaN"', 'fix the number that is not a number and rebuild the deck.'),
    ('Infinity', re.compile(r'(?<![A-Za-z0-9_])Infinity(?![A-Za-z0-9_])'),
     'shows "Infinity"', 'fix the calculation that runs past the largest number.'),
    ('null', re.compile(r'(?<![A-Za-z0-9_])null(?![A-Za-z0-9_])'),
     'shows "null"', 'fix the value that is missing and rebuild the deck.'),
    ('placeholder', re.compile(r'\{\{[^{}]*\}\}'),
     'leaves {{...}} unfilled', 'add the fact to facts.json or replace the placeholder with text.'),
    ('bold', re.compile(r'\*\*'),
     'shows ** marks as text', 'close the bold pair or remove the ** marks.'),
]


def _box_union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def analyse_photos(m, add, model=None):
    where = m.get('id') or '-'
    misc = m.get('misc') or {}
    model = model or {}
    for img in misc.get('imgs') or []:
        if not img.get('ok'):
            continue
        box0 = img.get('box') or {}
        nw0 = float(img.get('nw') or 0)
        nh0 = float(img.get('nh') or 0)
        w0 = float(box0.get('w') or 0)
        h0 = float(box0.get('h') or 0)
        fit0 = img.get('fit') or 'fill'
        file = img.get('file') or img.get('alt') or 'photo'
        pbox = (float(box0.get('x') or 0), float(box0.get('y') or 0),
                float(box0.get('x') or 0) + w0, float(box0.get('y') or 0) + h0)
        if w0 < 1 or h0 < 1:
            what = 'logo' if img.get('logo') else 'picture'
            add('must', where,
                f'The {what} "{file}" is shown with size {w0:.0f} x {h0:.0f}; '
                'it cannot be seen',
                box=pbox,
                action='give it a width and height, or use a picture or logo '
                       'that has its own size.')
            continue
        if not img.get('logo') and not img.get('svg') and nw0 > 0 and nh0 > 0 \
                and w0 > 0 and h0 > 0 and not img.get('pixelated'):
            ar = nw0 / nh0
            br = w0 / h0
            ratio = min(ar, br) / max(ar, br) if max(ar, br) else 1.0
            if fit0 == 'fill' and ratio < .95:
                add('must', where,
                    f'The picture "{file}" is squashed out of its shape '
                    f'(shown {w0:.0f} x {h0:.0f} for a {int(nw0)} x {int(nh0)} picture)',
                    box=pbox,
                    action='show the picture in its own shape, with object-fit cover or contain.')
            elif (fit0 == 'cover' and model.get('image')  # custom drawings choose their own crop
                  and model.get('image_fit') != 'cover' and ratio < .8):
                add('must', where,
                    f'The picture "{file}" loses {round((1 - ratio) * 100)}% of itself '
                    f'to the frame (shown {w0:.0f} x {h0:.0f} for a {int(nw0)} x {int(nh0)} picture)',
                    box=pbox,
                    action='show the whole picture in a frame that follows it, or set image_fit: cover.')
            elif fit0 == 'contain' and ratio < .35:
                add('must', where,
                    f'The picture "{file}" is shown as a small strip in a large empty box '
                    f'({round(ratio * 100)}% of the box)',
                    box=pbox,
                    action='show it beside the text or let the frame follow the picture.')
        if img.get('logo') or img.get('svg') or img.get('pixelated') or img.get('flat'):
            continue
        nw = img.get('nw') or 0
        nh = img.get('nh') or 0
        box = img.get('box') or {}
        x, y = float(box.get('x') or 0), float(box.get('y') or 0)
        w, h = float(box.get('w') or 0), float(box.get('h') or 0)
        if nw <= 0 or nh <= 0 or w <= 0 or h <= 0:
            continue
        fit = img.get('fit') or 'fill'
        if fit == 'contain':
            scale = min(w / nw, h / nh)
        elif fit == 'cover':
            scale = max(w / nw, h / nh)
        else:
            scale = max(w / nw, h / nh)
        if scale <= 2.5 + 1e-6:
            continue
        shown_w = max(1, int(round(nw * scale)))
        shown_h = max(1, int(round(nh * scale)))
        add('should', where,
            f'The photo "{file}" on slide "{where}" is {nw} x {nh} pixels but is shown at '
            f'{shown_w} x {shown_h} pixels ({scale:.1f} times larger). It needs about '
            f'{shown_w} x {shown_h} pixels to look sharp',
            box=(x, y, x + w, y + h),
            action=f'use a larger photo (at least {shown_w} x {shown_h} pixels) '
                   'or show it smaller.')


def _text_lines(m):
    groups = {}
    for item in m.get('texts') or []:
        if item.get('miss') or item.get('svg') or item.get('art'):
            continue
        block = item.get('b')
        if block is None:
            continue
        groups.setdefault(block, []).append(item)
    out = []
    for block, items in groups.items():
        items = sorted(items, key=lambda it: (
            (it.get('line') or {}).get('y', it.get('y', 0)), it.get('x', 0)))
        lines = []
        for it in items:
            line = it.get('line') or {}
            lt = line.get('y', it.get('y', 0))
            lb = lt + line.get('h', max(1.0, it.get('d', 0) - it.get('y', 0)))
            ink_top = it.get('y', lt)
            ink_bot = it.get('d', lb)
            x1 = it.get('x', line.get('x', 0))
            x2 = it.get('r', x1 + line.get('w', 0))
            if lines:
                prev = lines[-1]
                ph = max(.001, prev['line_bot'] - prev['line_top'])
                h = max(.001, lb - lt)
                ov = min(prev['line_bot'], lb) - max(prev['line_top'], lt)
                centre = abs((prev['line_top'] + prev['line_bot']) / 2 - (lt + lb) / 2)
                xov = min(prev['x2'], x2) - max(prev['x1'], x1)
                same = (ov > .5 * min(ph, h) and centre < .35 * min(ph, h)) \
                    or (xov <= 0 and ov > 0)
                if same:
                    prev['ink_top'] = min(prev['ink_top'], ink_top)
                    prev['ink_bot'] = max(prev['ink_bot'], ink_bot)
                    prev['x1'] = min(prev['x1'], x1)
                    prev['x2'] = max(prev['x2'], x2)
                    prev['items'].append(it)
                    prev['words'].extend(it.get('words') or [])
                    continue
            lines.append({'line_top': lt, 'line_bot': lb,
                          'ink_top': ink_top, 'ink_bot': ink_bot,
                          'x1': x1, 'x2': x2, 'items': [it], 'b': block,
                          'base': it.get('base', ink_bot), 'size': it.get('sz', 20),
                          'words': list(it.get('words') or [])})
        out.append((block, lines))
    return out


def _word_gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return max(dx, dy)


def _ink_connects_touch(a, b, wa, wb, base_img, textless, m):
    """True when real glyph pixels of two neighbouring lines connect in 2D."""
    from collections import deque
    from PIL import ImageChops
    stage = m.get('stage') or {}
    scale_stage = stage.get('scale') or 1.0
    vp = m.get('viewport') or {'w': base_img.width, 'h': base_img.height}
    sx = base_img.width / float(vp['w'])
    sy = base_img.height / float(vp['h'])
    pad = 2.0
    box = (min(wa[0], wb[0]) - pad, min(wa[1], wb[1]) - pad,
           max(wa[2], wb[2]) + pad, max(wa[3], wb[3]) + pad)
    left, top, right, bottom = _img_box(box, m, base_img)
    if right - left < 2 or bottom - top < 2 or right - left > 900 or bottom - top > 400:
        return False
    crop = base_img.crop((left, top, right, bottom)).convert('RGB')
    bg = textless.crop((left, top, right, bottom)).convert('RGB')
    diff = ImageChops.difference(crop, bg)
    r, g, bl = diff.split()
    bright = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    mask = bright.point(lambda v: 255 if v >= 64 else 0)
    if mask.getbbox() is None:
        return False
    w, h = mask.size
    data = mask.tobytes()
    ys = []
    for y in range(h):
        row = data[y * w:(y + 1) * w]
        if 255 in row:
            ys.append(y)
    if not ys:
        return False
    t = m.get('stage') or {}
    oy = t.get('y', 0)
    base_a = ((a.get('base', a['ink_bot']) + oy) * scale_stage) * sy - top
    base_b = ((b.get('base', b['ink_top']) + oy) * scale_stage) * sy - top
    size_px = float(a.get('size') or 20) * scale_stage * sy
    upper_lim = base_a + 2.0
    lower_lim = base_b - .35 * size_px
    if lower_lim <= upper_lim:
        lower_lim = upper_lim + 0.5
    seen_px = set()
    for y in ys:
        for x in range(w):
            if data[y * w + x] == 255 and (x, y) not in seen_px:
                queue = deque([(x, y)])
                seen_px.add((x, y))
                min_y = max_y = y
                while queue:
                    cx, cy = queue.popleft()
                    if cy < min_y:
                        min_y = cy
                    if cy > max_y:
                        max_y = cy
                    for dy in (-1, 0, 1):
                        ny = cy + dy
                        if ny < 0 or ny >= h:
                            continue
                        for dx in (-1, 0, 1):
                            nx = cx + dx
                            if nx < 0 or nx >= w:
                                continue
                            if data[ny * w + nx] == 255 and (nx, ny) not in seen_px:
                                seen_px.add((nx, ny))
                                queue.append((nx, ny))
                if min_y <= upper_lim and max_y >= lower_lim:
                    return True
    return False


def _lines_touch(a, b, base_img, textless, m):
    if base_img is None or textless is None:
        if a.get('words') and b.get('words'):
            return False
        return (b['ink_top'] - a['ink_bot']) <= 1.5
    if a.get('words') and b.get('words'):
        for wa in a['words']:
            for wb in b['words']:
                if _word_gap(wa, wb) > 1.0:
                    continue
                if _ink_connects_touch(a, b, wa, wb, base_img, textless, m):
                    return True
        return False
    box_a = (a['x1'], a['ink_top'], a['x2'], a['ink_bot'])
    box_b = (b['x1'], b['ink_top'], b['x2'], b['ink_bot'])
    return _ink_connects_touch(a, b, box_a, box_b, base_img, textless, m)


def _analyse_lines(m, where, add, seen, normal=None, textless=None, masked=None):
    base_img = masked if masked is not None else normal
    for block, lines in _text_lines(m):
        if len(lines) < 2:
            continue
        lines.sort(key=lambda row: row['ink_top'])
        for a, b in zip(lines, lines[1:]):
            vertical = b['ink_top'] - a['ink_bot']
            if vertical > 2.5:
                continue
            if not _lines_touch(a, b, base_img, textless, m):
                continue
            gap = max(0.0, b['ink_top'] - a['ink_bot'])
            item = a['items'][0]
            text = _norm(item.get('full') or item.get('t') or '')
            if not text:
                continue
            key = ('lines', text[:60], round(a['ink_bot']), round(b['ink_top']))
            if key in seen:
                continue
            seen.add(key)
            box = (min(a['x1'], b['x1']), min(a['ink_top'], b['ink_top']),
                   max(a['x2'], b['x2']), max(a['ink_bot'], b['ink_bot']))
            how = ('overlap' if vertical < 0 else
                   f'only {gap:.0f} px apart')
            add('must', where,
                f'Lines of "{text[:60]}" touch each other ({how})',
                box=box,
                action='shorten the text, or set its line height in custom.css.')


def _ink_bbox(item, masked, normal, textless, m):
    from PIL import ImageChops
    base = masked if masked is not None else normal
    if base is None or textless is None:
        return None
    pad_x, pad_y = 8.0, 3.0
    box = (item['x'] - pad_x, item['y'] - pad_y,
           item['r'] + pad_x, item['d'] + pad_y)
    left, top, right, bottom = _img_box(box, m, base)
    if right - left < 2 or bottom - top < 2:
        return None
    a = base.crop((left, top, right, bottom)).convert('RGB')
    b = textless.crop((left, top, right, bottom)).convert('RGB')
    try:
        diff = ImageChops.difference(a, b)
        r, g, bl = diff.split()
        bright = ImageChops.lighter(ImageChops.lighter(r, g), bl)
        mask = bright.point(lambda v: 255 if v >= 8 else 0)
        bb = mask.getbbox()
    except Exception:
        return None
    if not bb:
        return None
    stage = m.get('stage') or {}
    vp = m.get('viewport') or {'w': base.width, 'h': base.height}
    sx = base.width / float(vp['w'])
    sy = base.height / float(vp['h'])
    scale = stage.get('scale') or 1.0
    ox, oy = stage.get('x', 0), stage.get('y', 0)
    x1 = ((left + bb[0]) / sx - ox) / scale
    y1 = ((top + bb[1]) / sy - oy) / scale
    x2 = ((left + bb[2]) / sx - ox) / scale
    y2 = ((top + bb[3]) / sy - oy) / scale
    return x1, y1, x2, y2


def _analyse_panels(m, normal, textless, masked, where, add, seen):
    if normal is None or textless is None:
        return
    for item in m.get('texts') or []:
        if item.get('miss') or item.get('svg') or item.get('art'):
            continue
        edges = _panel_edges(item.get('panel'))
        if not edges:
            continue
        gap0 = _panel_dom_gap(item)
        if gap0 is None or gap0 > 12:
            continue
        (px, py, pr, pb), sides = edges
        ink = _ink_bbox(item, masked, normal, textless, m)
        if ink is None:
            ink = (item['x'], item['y'], item['r'], item['d'])
        x1, y1, x2, y2 = ink
        dists = []
        if 'left' in sides:
            dists.append(('left', x1 - px))
        if 'right' in sides:
            dists.append(('right', pr - x2))
        if 'top' in sides:
            dists.append(('top', y1 - py))
        if 'bottom' in sides:
            dists.append(('bottom', pb - y2))
        if not dists:
            continue
        side, dist = min(dists, key=lambda pair: pair[1])
        if dist >= 4:
            continue
        text = _norm(item.get('full') or item.get('t') or '')
        if not text:
            continue
        key = ('panel', text[:60], side, round(px), round(py), round(pr), round(pb))
        if key in seen:
            continue
        seen.add(key)
        if dist < -0.5:
            add('must', where,
                f'The ink of "{text[:60]}" crosses the {side} edge of its panel '
                f'by {abs(dist):.0f} px', box=(px, py, pr, pb),
                action='shorten the text, or add padding in custom.css.')
        else:
            edge = (f'touches the {side} edge' if dist <= 0
                    else f'comes within {dist:.0f} px of the {side} edge')
            add('should', where,
                f'The ink of "{text[:60]}" {edge} of its panel',
                box=(px, py, pr, pb),
                action='shorten the text, or add padding in custom.css.')


def _text_blocks(m):
    blocks = {}
    for item in m.get('texts') or []:
        if item.get('miss') or item.get('svg') or item.get('art') or item.get('nav'):
            continue
        block = item.get('b')
        if block is None:
            continue
        row = blocks.get(block)
        text = _norm(item.get('full') or item.get('t') or '')
        card = item.get('card')
        if isinstance(card, dict):
            card = (round(card.get('x', 0)), round(card.get('y', 0)),
                    round(card.get('x', 0) + card.get('w', 0)),
                    round(card.get('y', 0) + card.get('h', 0)))
        panel = item.get('panel')
        if isinstance(panel, dict):
            pb = _box4(panel.get('box'))
            panel = tuple(round(v) for v in pb) if pb else None
        if row is None:
            row = {'x1': item['x'], 'y1': item['y'], 'x2': item['r'],
                   'y2': item['d'], 'text': text, 'code': bool(item.get('code')),
                   'src': bool(item.get('src')), 'card': card, 'panel': panel}
            blocks[block] = row
        else:
            row['code'] = row['code'] and bool(item.get('code'))
            row['src'] = row['src'] and bool(item.get('src'))
            row['panel'] = row['panel'] if row['panel'] == panel else None
            row['x1'] = min(row['x1'], item['x'])
            row['y1'] = min(row['y1'], item['y'])
            row['x2'] = max(row['x2'], item['r'])
            row['y2'] = max(row['y2'], item['d'])
            if text and text not in row['text']:
                row['text'] = (row['text'] + ' ' + text).strip()
    return [row for row in blocks.values() if row['text']]


def _analyse_spacing(m, where, add, seen):
    blocks = _text_blocks(m)
    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            if a['code'] and b['code']:
                continue
            if a['src'] and b['src']:
                continue
            if a['card'] is not None and b['card'] is not None:
                continue
            if a['panel'] is not None and a['panel'] == b['panel']:
                continue
            aw, ah = a['x2'] - a['x1'], a['y2'] - a['y1']
            bw, bh = b['x2'] - b['x1'], b['y2'] - b['y1']
            if aw <= 0 or ah <= 0 or bw <= 0 or bh <= 0:
                continue
            xov = min(a['x2'], b['x2']) - max(a['x1'], b['x1'])
            yov = min(a['y2'], b['y2']) - max(a['y1'], b['y1'])
            gap = None
            axis = None
            if xov > max(4.0, .15 * min(aw, bw)) and yov <= 0:
                if a['y2'] <= b['y1']:
                    gap, axis = b['y1'] - a['y2'], 'above'
                elif b['y2'] <= a['y1']:
                    gap, axis = a['y1'] - b['y2'], 'above'
            elif yov > max(4.0, .25 * min(ah, bh)) and xov <= 0:
                if a['x2'] <= b['x1']:
                    gap, axis = b['x1'] - a['x2'], 'beside'
                elif b['x2'] <= a['x1']:
                    gap, axis = a['x1'] - b['x2'], 'beside'
            if gap is None or gap >= 6:
                continue
            left, right = sorted((a, b), key=lambda row: (row['y1'], row['x1']))
            key = ('gap', left['text'][:50], right['text'][:50],
                   round(left['x1']), round(left['y1']))
            if key in seen:
                continue
            seen.add(key)
            add('should', where,
                f'"{left["text"][:50]}" and "{right["text"][:50]}" are only '
                f'{gap:.0f} px apart ' + ('above each other' if axis == 'above'
                                          else 'side by side'),
                box=(min(a['x1'], b['x1']), min(a['y1'], b['y1']),
                     max(a['x2'], b['x2']), max(a['y2'], b['y2'])),
                action='shorten one of them, or set the gap in custom.css.')
    tl = (m.get('misc') or {}).get('timeline')
    if tl:
        tl_y = tl['y']
        tl_x1, tl_x2 = tl['x'], tl['x'] + tl['w']
        for a in blocks:
            if a['x2'] < tl_x1 or a['x1'] > tl_x2:
                continue
            gap = tl_y - a['y2']
            if 0 <= gap < 8:
                key = ('timeline', a['text'][:50], round(a['y2']))
                if key in seen:
                    continue
                seen.add(key)
                add('should', where,
                    f'"{a["text"][:50]}" is only {gap:.0f} px above the timeline',
                    box=(a['x1'], a['y1'], a['x2'], a['y2']),
                    action='shorten the text, or move it in custom.css.')


def _analyse_buttons(m, where, add, seen):
    for b in (m.get('misc') or {}).get('buttons') or []:
        w, h = float(b.get('w') or 0), float(b.get('h') or 0)
        if w < 6 or h < 6:
            continue
        radius = str(b.get('radius') or '0px').strip()
        pct = radius.endswith('%')
        try:
            rv = float(radius.rstrip('%px').strip() or 0)
        except ValueError:
            rv = 0.0
        text = _norm(b.get('text') or '') or _norm(b.get('label') or '') or 'button'
        box = _box4(b.get('box'))
        aspect = str(b.get('aspect') or 'auto').strip()
        squeezed = False
        kind = 'round' if pct and rv >= 45 else 'square'
        if kind == 'round':
            squeezed = abs(w - h) > max(2.0, .05 * max(w, h))
        else:
            forced = aspect not in ('auto', '') and \
                abs(w - h) > .06 * max(w, h)
            diff = abs(w - h) > max(2.5, .08 * max(w, h))
            squeezed = (bool(b.get('square')) or forced) and diff
        if not squeezed:
            continue
        key = ('button', kind, text[:40], round(w), round(h), round(box[0]) if box else 0)
        if key in seen:
            continue
        seen.add(key)
        add('must', where,
            f'The {kind} button "{text[:40]}" is squeezed ({w:.0f} x {h:.0f})',
            box=box,
            action='set its width and height in custom.css so they match.')


def _analyse_empty_shapes(m, where, add, seen):
    for shape in (m.get('misc') or {}).get('emptyShapes') or []:
        box = _box4(shape.get('box'))
        if not box:
            continue
        key = ('empty', shape.get('cls'), shape.get('tag'),
               round(box[0]), round(box[1]), round(box[2] - box[0]),
               round(box[3] - box[1]))
        if key in seen:
            continue
        seen.add(key)
        add('must', where,
            f'An empty bordered shape {shape.get("tag", "box")} '
            f'("{shape.get("cls", "")[:40]}") has no content',
            box=box,
            action='remove the shape, or put text or an icon inside it.')


def _mark_contrast(mark, ground):
    fill = mark.get('fill') or 'none'
    fop = mark.get('fillOpacity')
    fop = 1.0 if fop is None else float(fop)
    values = []
    if fill.startswith('url('):
        for colour in mark.get('pattern') or []:
            parsed = _css_rgba(colour)
            if parsed:
                rgb, alpha = parsed
                values.append(ratio(ground, blend(ground, rgb, alpha)))
    elif fill != 'none':
        parsed = _css_rgba(fill)
        if parsed:
            rgb, alpha = parsed
            values.append(ratio(ground, blend(ground, rgb, alpha * fop)))
    stroke = mark.get('stroke') or 'none'
    sw = mark.get('strokeWidth')
    if stroke != 'none' and sw is not None and float(sw) > 0:
        parsed = _css_rgba(stroke)
        if parsed:
            rgb, alpha = parsed
            sop = mark.get('strokeOpacity')
            sop = 1.0 if sop is None else float(sop)
            values.append(ratio(ground, blend(ground, rgb, alpha * sop)))
    return max(values) if values else None


def _analyse_highlight(model, chart, where, add):
    ground_parsed = _css_rgba(chart.get('ground'))
    if not ground_parsed:
        return
    ground = ground_parsed[0]
    highlight = model.get('highlight')
    data = model.get('data') if isinstance(model.get('data'), list) else None
    bars = chart.get('bars') or []
    if data and bars and not model.get('stack') and not model.get('group') \
            and len(bars) == len(data):
        hi_idx = [i for i, row in enumerate(data)
                  if isinstance(row, dict) and (row.get('hi') or (
                      highlight is not None and
                      _norm(row.get('label')) == _norm(highlight)))]
        if hi_idx:
            cons = [_mark_contrast(bar, ground) for bar in bars]
            hi = [cons[i] for i in hi_idx if i < len(cons) and cons[i] is not None]
            others = [c for i, c in enumerate(cons)
                      if i not in hi_idx and c is not None]
            if hi and others and min(hi) < min(others) * .8:
                box = _box4(bars[hi_idx[0]].get('box')) or _box4(chart.get('svg'))
                add('must', where,
                    f'The highlighted bar has contrast {min(hi):.1f}:1 against its '
                    f'ground; the other bars have at least {min(others):.1f}:1',
                    box=box,
                    action='highlight another bar, or use a stronger accent colour.')
    series = model.get('series') if isinstance(model.get('series'), list) else None
    lines = chart.get('lines') or []
    if series and lines and len(lines) == len(series):
        hi_idx = [i for i, row in enumerate(series)
                  if isinstance(row, dict) and (row.get('hi') or (
                      highlight is not None and
                      _norm(row.get('name')) == _norm(highlight)))]
        if hi_idx:
            cons = [_mark_contrast(line, ground) for line in lines]
            hi = [cons[i] for i in hi_idx if i < len(cons) and cons[i] is not None]
            others = [c for i, c in enumerate(cons)
                      if i not in hi_idx and c is not None]
            if hi and others and min(hi) < min(others) * .8:
                add('must', where,
                    f'The highlighted line has contrast {min(hi):.1f}:1 against its '
                    f'ground; the other lines have at least {min(others):.1f}:1',
                    box=_box4(chart.get('svg')),
                    action='highlight another line, or use a stronger accent colour.')


def _analyse_layout_extra(m, where, texts, seen, add):
    misc = m.get('misc') or {}
    boxes = misc.get('boxes') or []
    off = []
    for bx in boxes:
        b4 = _box4(bx.get('box'))
        if not b4:
            continue
        if b4[0] < -2 or b4[1] < -2 or b4[2] > 1922 or b4[3] > 1082:
            off.append((b4, bx))
    off.sort(key=lambda pair: (pair[0][2] - pair[0][0]) * (pair[0][3] - pair[0][1]),
             reverse=True)
    reported = []
    for b4, bx in off:
        if any(b4[0] >= r[0] - 4 and b4[1] >= r[1] - 4 and b4[2] <= r[2] + 4
               and b4[3] <= r[3] + 4 for r in reported):
            continue
        edges = []
        if b4[0] < -2:
            edges.append('left')
        if b4[2] > 1922:
            edges.append('right')
        if b4[1] < -2:
            edges.append('top')
        if b4[3] > 1082:
            edges.append('bottom')
        desc = bx.get('cls') or bx.get('tag') or 'box'
        excerpt = _norm(bx.get('text', ''))[:50]
        add('must', where, f'The box "{desc}" runs off the slide at the '
            f'{" and ".join(edges)} edge' + (f' ("{excerpt}")' if excerpt else ''),
            box=b4, action='move the box inside the slide or make its content fit.')
        reported.append(b4)
    cards = misc.get('cards') or []
    for item in texts:
        if item.get('miss'):
            continue
        text = item.get('full') or item.get('t') or ''
        if not text:
            continue
        own = set(item.get('own') or [])
        line = item.get('line') or {}
        if line.get('w') and line.get('h'):
            tb = (line['x'], line['y'], line['x'] + line['w'], line['y'] + line['h'])
        else:
            tb = (item['x'], item['y'], item['r'], item['d'])
        tw = max(1.0, tb[2] - tb[0])
        th = max(1.0, tb[3] - tb[1])
        for card in cards:
            cid = card.get('id')
            if cid in own:
                continue
            cb = _box4(card.get('paint') or card.get('box'))
            if not cb:
                continue
            ow, oh = _overlap(tb, cb)
            if ow <= 3 or oh <= 3:
                continue
            inside = (tb[0] >= cb[0] - 2 and tb[2] <= cb[2] + 2
                      and tb[1] >= cb[1] - 2 and tb[3] <= cb[3] + 2)
            if inside:
                continue
            if (ow / tw > .12 or oh / th > .12) and (ow * oh) / (tw * th) > .04:
                key = ('overcard', text[:60], cid)
                if key in seen:
                    continue
                seen.add(key)
                add('must', where, f'"{text[:70]}" sits on top of a card',
                    box=(max(tb[0], cb[0]), max(tb[1], cb[1]),
                         min(tb[2], cb[2]), min(tb[3], cb[3])),
                    action='move the text off the card or give the card room for it.')
                break
    for item in misc.get('truncated') or []:
        txt = _norm(item.get('text', ''))
        b4 = _box4(item.get('box'))
        if not txt or not b4:
            continue
        key = ('trunc', item.get('cls'), round(b4[0]), round(b4[1]), txt[:40])
        if key in seen:
            continue
        seen.add(key)
        if item.get('mode') == 'ellipsis':
            add('must', where, f'"{txt[:70]}" is cut with "..."', box=b4,
                action='give it more room or shorten it; never cut a label.')
        else:
            add('must', where, f'"{txt[:70]}" is cut off by its box', box=b4,
                action='let the text fit inside its box or shorten it.')
    for w in misc.get('widows') or []:
        if len(w.get('text', '').split()) <= 3:
            continue  # with so few words one of them always stands alone
        add('should', where,
            f'Title "{w.get("text", "")[:70]}" has a single word on its last line',
            box=_box4(w.get('line')) or _box4(w.get('box')),
            action='balance the title or shorten it so the last line has more than one word.')
    widgets = misc.get('widgets') or []
    scripts = {}
    for w in widgets:
        for script in _digit_scripts(w.get('text')):
            scripts.setdefault(script, []).append(
                f'{w.get("what", "label")} "{w.get("text", "")}"')
    if len(scripts) > 1:
        a = scripts.get('arabic-indic', [])[:2]
        l = scripts.get('latin', [])[:2]
        add('must', where,
            'This slide uses both Arabic-Indic and Latin digits in its own labels: '
            f'Arabic-Indic {", ".join(a)}; Latin {", ".join(l)}',
            box=_box4(widgets[0].get('box')) if widgets else None,
            action='use one digit system in every widget of the deck.')


def _analyse_type_extra(m, model, where, texts, seen, add):
    misc = m.get('misc') or {}
    lang = str(m.get('lang') or '')
    for item in texts:
        if item.get('miss'):
            continue
        text = item.get('full') or item.get('t') or ''
        excerpt = text[:80]
        b = (item['x'], item['y'], item['r'], item['d'])
        ls = float(item.get('ls') or 0)
        if _has_arabic(text) and abs(ls) > 0.1 and not item.get('code'):
            key = ('ls', item.get('full', '')[:80], round(ls, 2))
            if key not in seen:
                seen.add(key)
                add('must', where,
                    f'"{excerpt}" has letter-spacing {ls:.2f}px on Arabic letters',
                    box=b, action='set letter-spacing to 0 for Arabic text.')
        if item.get('noEmbed') and not item.get('code'):
            key = ('font', item.get('ff', '')[:80], text[:60])
            if key not in seen:
                seen.add(key)
                ff = str(item.get('ff') or '').split(',')[0].strip(' "\'')
                add('must', where,
                    f'"{excerpt}" is in a font that is not embedded ({ff or "unknown font"})',
                    box=b, action='embed the font in the deck or use one of the deck fonts.')
    if lang and not lang.lower().startswith('en'):
        for item in texts:
            if (item.get('code') or item.get('miss') or item.get('art')
                    or not item.get('kit')):
                continue
            text = item.get('full') or item.get('t') or ''
            hit = _english_kit_hit(text, lang)
            if not hit:
                continue
            key = ('lang', hit, text[:50])
            if key in seen:
                continue
            seen.add(key)
            add('must', where,
                f'English kit text "{hit}" appears in a deck of language "{lang}": '
                f'"{text[:60]}"', box=(item['x'], item['y'], item['r'], item['d']),
                action='use the deck language words for this label.')
        for ch in misc.get('chrome') or []:
            text = ch.get('text') or ''
            hit = _english_kit_in_chrome(text, lang) or _english_kit_hit(text, lang)
            if not hit:
                continue
            key = ('langchrome', hit, text[:60])
            if key in seen:
                continue
            seen.add(key)
            add('must', where,
                f'English kit text "{hit}" appears in the {ch.get("kind", "label")} '
                f'of a deck of language "{lang}": "{text[:70]}"',
                box=_box4(ch.get('box')),
                action='translate the page title, labels and messages for this language.')


def _analyse_layout_pass(m, model, facts, add):
    where = m.get('id') or '-'
    locale = m.get('locale') or 'en-US'
    texts = m.get('texts') or []
    seen = set()
    for item in texts:
        if item.get('miss'):
            continue
        text = item.get('full') or item.get('t') or ''
        excerpt = text[:80]
        b = (item['x'], item['y'], item['r'], item['d'])
        if not item.get('art') and (b[0] < -2 or b[2] > 1922 or b[1] < -2 or b[3] > 1082):
            if ('off', text) not in seen:
                seen.add(('off', text))
                edges = []
                if b[0] < -2:
                    edges.append('left')
                if b[2] > 1922:
                    edges.append('right')
                if b[1] < -2:
                    edges.append('top')
                if b[3] > 1082:
                    edges.append('bottom')
                add('must', where, f'"{excerpt}" runs off the slide at the '
                    f'{" and ".join(edges)} edge', box=b,
                    action='move it inside the slide or make it shorter.')
        card = item.get('card')
        if isinstance(card, dict):
            card = (card['x'], card['y'], card['x'] + card['w'], card['y'] + card['h'])
        if _card_overflow(item, b, card):
            if ('card', text) not in seen:
                seen.add(('card', text))
                add('must', where, f'"{excerpt}" sticks out of its box', box=b,
                    action='shorten it or move it inside its card.')
    for i, a in enumerate(texts):
        if a.get('miss'):
            continue
        for b in texts[i + 1:]:
            if b.get('miss'):
                continue
            if (a.get('nav') and b.get('nav')) or (a.get('b') == b.get('b') and a.get('t') == b.get('t')):
                continue
            w = min(a['r'], b['r']) - max(a['x'], b['x'])
            h = min(a['d'], b['d']) - max(a['y'], b['y'])
            if w <= 4 or h <= 3 or h <= .15 * min(a['d'] - a['y'], b['d'] - b['y']):
                continue
            pair = tuple(sorted((a.get('t', ''), b.get('t', ''))))
            if ('overlap', pair) in seen:
                continue
            seen.add(('overlap', pair))
            box = (max(a['x'], b['x']), max(a['y'], b['y']),
                   min(a['r'], b['r']), min(a['d'], b['d']))
            add('must', where, f'"{a.get("t", "")[:60]}" and "{b.get("t", "")[:60]}" '
                f'sit on top of each other', box=box,
                action='shorten one or move them apart.')
    _analyse_layout_extra(m, where, texts, seen, add)
    _analyse_spacing(m, where, add, seen)
    if (m.get('misc') or {}).get('dataOver'):
        add('must', where, 'The slide content does not fit even at the smallest size',
            box=(0, 0, 1920, 1080), action='shorten the text or split the slide.')
    analyse_chart(model or {}, m.get('chart'), where, facts or {}, add, None, locale)


def analyse(m, normal, textless, model, facts, add, layout_only=False, masked=None):
    if layout_only:
        _analyse_layout_pass(m, model, facts, add)
        return
    where = m.get('id') or '-'
    locale = m.get('locale') or 'en-US'
    texts = m.get('texts') or []
    seen = set()
    contrast_cache = {}

    for item in texts:
        text = item.get('full') or item.get('t') or ''
        excerpt = text[:80]
        b = (item['x'], item['y'], item['r'], item['d'])
        for name, pattern, phrase, action in BAD_PATTERNS:
            if item.get('code'):
                break
            match = pattern.search(text)
            if not match:
                continue
            key = (name, text, where)
            if key in seen:
                continue
            seen.add(key)
            if name == 'placeholder':
                add('must', where, f'"{excerpt}" {phrase}: {match.group(0)}', box=b,
                    action=action)
            else:
                add('must', where, f'"{excerpt}" {phrase}', box=b, action=action)
        if item.get('occ'):
            add('must', where, f'"{excerpt}" is hidden behind {item["occ"]}', box=b,
                action='move the text or the element in front so the text shows.')
        if item.get('artHit') and not item.get('art') and not item.get('miss'):
            add('must', where, f'"{excerpt}" runs over the drawing', box=b,
                action='move the text or the drawing so they do not overlap.')
        if item.get('miss'):
            continue
        low = 20 if (item.get('nav') or item.get('src') or item.get('art')) else 26
        sz = item.get('sz', 0)
        if sz < low and ('size', text) not in seen:
            seen.add(('size', text))
            add('should', where,
                f'"{excerpt}" is {sz:g} px high on a 1920 slide; '
                f'the back row needs {low} or more', box=b,
                action=f'use at least {low} px so the back row can read it.')
        if not item.get('art') and (b[0] < -2 or b[2] > 1922 or b[1] < -2 or b[3] > 1082):
            if ('off', text) not in seen:
                seen.add(('off', text))
                edges = []
                if b[0] < -2:
                    edges.append('left')
                if b[2] > 1922:
                    edges.append('right')
                if b[1] < -2:
                    edges.append('top')
                if b[3] > 1082:
                    edges.append('bottom')
                add('must', where, f'"{excerpt}" runs off the slide at the '
                    f'{" and ".join(edges)} edge', box=b,
                    action='move it inside the slide or make it shorter.')
        card = item.get('card')
        if isinstance(card, dict):
            card = (card['x'], card['y'], card['x'] + card['w'], card['y'] + card['h'])
        if _card_overflow(item, b, card):
            if ('card', text) not in seen:
                seen.add(('card', text))
                add('must', where, f'"{excerpt}" sticks out of its box', box=b,
                    action='shorten it or move it inside its card.')
        if text and ('contrast', text) not in seen:
            worst = contrast_cache.get(id(item), 'none')
            if worst == 'none':
                worst = contrast_against(item, textless, m, normal=normal, masked=masked)
                contrast_cache[id(item)] = worst
            if worst is not None:
                value, bg = worst
                need = need_for(item)
                if value < need - .05:
                    seen.add(('contrast', text))
                    add('must', where,
                        f'"{excerpt}" is hard to read: contrast {value:.1f}, needs {need:g}',
                        box=b, action='use a larger or darker text colour, or a lighter background.')
        if text and ('visible', text) not in seen and normal is not None \
                and textless is not None and not item.get('occ'):
            worst = contrast_cache.get(id(item), 'none')
            if worst == 'none':
                worst = contrast_against(item, textless, m, normal=normal, masked=masked)
                contrast_cache[id(item)] = worst
            need = need_for(item)
            if worst is not None and worst[0] >= need - .05:
                changed = _pixel_diff(normal, textless, b, m)
                if changed is not None and changed < .003:
                    seen.add(('visible', text))
                    add('must', where,
                        f'"{excerpt}" is hidden behind something; it is not visible on the slide',
                        box=b, action='move the text or the element in front so the text shows.')

    for i, a in enumerate(texts):
        if a.get('miss'):
            continue
        for b in texts[i + 1:]:
            if b.get('miss'):
                continue
            if (a.get('nav') and b.get('nav')) or (a.get('b') == b.get('b') and a.get('t') == b.get('t')):
                continue
            w = min(a['r'], b['r']) - max(a['x'], b['x'])
            h = min(a['d'], b['d']) - max(a['y'], b['y'])
            if w <= 4 or h <= 3 or h <= .15 * min(a['d'] - a['y'], b['d'] - b['y']):
                continue
            pair = tuple(sorted((a.get('t', ''), b.get('t', ''))))
            if ('overlap', pair) in seen:
                continue
            seen.add(('overlap', pair))
            box = (max(a['x'], b['x']), max(a['y'], b['y']),
                   min(a['r'], b['r']), min(a['d'], b['d']))
            add('must', where, f'"{a.get("t", "")[:60]}" and "{b.get("t", "")[:60]}" '
                f'sit on top of each other', box=box,
                action='shorten one or move them apart.')

    misc = m.get('misc') or {}
    for item in misc.get('over') or []:
        box = [item['box']['x'], item['box']['y'],
               item['box']['x'] + item['box']['w'], item['box']['y'] + item['box']['h']]
        cls = item.get('cls', '')
        if 'tbl' in cls or item.get('limit'):
            add('must', where, 'The table does not fit even at the smallest size', box=box,
                action='remove rows or shorten the cells.')
        elif 'codewrap' in cls or 'code' in cls:
            add('must', where, 'The code does not fit even at the smallest size', box=box,
                action='shorten the lines or show fewer lines.')
        elif 'cal' in cls:
            add('must', where, 'The callouts do not fit even at the smallest size', box=box,
                action='shorten the callout text.')
        else:
            excerpt = item.get('text', '')[:70]
            add('must', where, f'"{excerpt}" does not fit even at the smallest size', box=box,
                action='shorten it.')
    for item in misc.get('miss') or []:
        box = [item['box']['x'], item['box']['y'],
               item['box']['x'] + item['box']['w'], item['box']['y'] + item['box']['h']]
        add('must', where, item.get('text', 'An art drawing is missing'), box=box,
            action='add the drawing to custom.js or fix the art name.')
    for img in misc.get('imgs') or []:
        if img.get('ok'):
            continue
        desc = img.get('alt') or img.get('src') or 'image'
        box = [img['box']['x'], img['box']['y'],
               img['box']['x'] + img['box']['w'], img['box']['y'] + img['box']['h']]
        add('must', where, f'A picture did not load: {desc}', box=box,
            action='check the file is in the deck folder and the file name matches.')
    for item in misc.get('labels') or []:
        box = [item['box']['x'], item['box']['y'],
               item['box']['x'] + item['box']['w'], item['box']['y'] + item['box']['h']]
        add('must', where, f'The {item["what"]} {item["k"]} has no label', box=box,
            action='add text to it in the deck data.')
    if misc.get('vote'):
        vote = misc['vote']
        pcts = [p for p in vote.get('pcts') or [] if p.get('text')]
        nums = [p.get('num') for p in pcts]
        if vote.get('shown') and pcts and all(n is not None for n in nums):
            total = sum(nums)
            if abs(total - 100) > .01:
                boxes = []
                for p in pcts:
                    pb = p['box']
                    boxes.append((pb['x'], pb['y'], pb['x'] + pb['w'], pb['y'] + pb['h']))
                parts = ' + '.join(f'{n:g}%' for n in nums)
                add('must', where, f'Vote percentages add up to {total:g}% ({parts})',
                    box=_box_union(boxes),
                    action='round the shares so they add up to 100%.')
    if misc.get('empty'):
        add('must', where, 'The slide is empty', box=(0, 0, 1920, 1080),
            action='add text or a picture to the slide.')
    if misc.get('dataOver'):
        add('must', where, 'The slide content does not fit even at the smallest size',
            box=(0, 0, 1920, 1080), action='shorten the text or split the slide.')

    _analyse_layout_extra(m, where, texts, seen, add)
    _analyse_lines(m, where, add, seen, normal, textless, masked)
    _analyse_spacing(m, where, add, seen)
    _analyse_panels(m, normal, textless, masked, where, add, seen)
    _analyse_buttons(m, where, add, seen)
    _analyse_empty_shapes(m, where, add, seen)
    _analyse_type_extra(m, model, where, texts, seen, add)
    analyse_photos(m, add, model)
    analyse_chart(model or {}, m.get('chart'), where, facts or {}, add, None, locale)


def _ring_samples(img, box, m, distance):
    """Colour samples on a rectangle just outside an element, where a focus ring sits."""
    stage = m['stage']
    vp = m.get('viewport') or {'w': img.width, 'h': img.height}
    sx = img.width / float(vp['w'])
    sy = img.height / float(vp['h'])
    scale = stage['scale']
    x1, y1, x2, y2 = box
    d = distance
    points = []
    for k in range(7):
        f = k / 6.0
        x = x1 + (x2 - x1) * f
        y = y1 + (y2 - y1) * f
        points.extend([(x, y1 - d), (x, y2 + d), (x1 - d, y), (x2 + d, y)])
    out = []
    for x, y in points:
        px = int((stage['x'] + x * scale) * sx)
        py = int((stage['y'] + y * scale) * sy)
        px = max(0, min(img.width - 1, px))
        py = max(0, min(img.height - 1, py))
        out.append(img.getpixel((px, py))[:3])
    return out


def analyse_focus(focusers, where, textless, m, add):
    """Check that each keyboard-focusable control shows a ring of at least 3:1."""
    if textless is None:
        return
    for item in focusers or []:
        b = item['box']
        box = [b['x'], b['y'], b['x'] + b['w'], b['y'] + b['h']]
        colours = []
        if item.get('outline'):
            colours.append(item['outline']['color'])
        for colour in item.get('shadows') or []:
            colours.append(colour)
        if item.get('border'):
            colours.append(item['border']['color'])
        what = item.get('text') or item.get('tag') or 'control'
        if not colours:
            add('must', where, f'The focus ring is missing on "{what}"', box=box,
                action='style :focus-visible with a visible outline or ring.')
            continue
        outline = item.get('outline')
        ground = item.get('ground')
        if ground and len(ground) >= 3:
            samples = [tuple(ground[:3])]
        else:
            dist = max(14.0, (outline.get('offset', 0) + outline.get('width', 0) + 8)
                       if outline else 8.0)
            samples = _ring_samples(textless, box, m, dist)
        best = 0.0
        for colour in colours:
            worst = 99.0
            alpha = colour[3] * item.get('opacity', 1)
            for bg in samples:
                shown = blend(bg, colour[:3], alpha)
                worst = min(worst, ratio(bg, shown))
            best = max(best, worst)
        if best < 2.95:
            add('must', where, f'The focus ring on "{what}" has contrast {best:.1f}, needs 3',
                box=box, action='use a focus colour that is at least 3:1 against the slide ground.')
