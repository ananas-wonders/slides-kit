"""Brand colour, logo and footer settings for decks.

resolve(deck, folder) returns a copy of deck with a complete brand object when the
deck sets brand settings, or the deck unchanged when it sets none.
colours(accent, accent_text=None) returns the four #stage CSS variables.
Both return a normal dict that also carries a .warnings list of plain-English notes.
"""
from __future__ import annotations

import base64
import math
import os
import re
from pathlib import Path

from .errors import KitError, need_file, parse_json, read_text

KIT = Path(__file__).resolve().parents[2]
WHITE = (255.0, 255.0, 255.0)
DARK = (0x10, 0x12, 0x16)
HEX_COLOR = re.compile(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\Z')
LOGO_TYPES = {'.png', '.jpg', '.jpeg', '.webp', '.svg'}
LOGO_MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
             '.webp': 'image/webp', '.svg': 'image/svg+xml'}
BRAND_FIELDS = ('accent', 'accent_text', 'logo', 'logo_dark', 'logo_alt', 'footer',
                'logo_everywhere')
_GROUND_FALLBACK = {
    'bureau': '#FAFAF8', 'control-room': '#DFE4E3', 'editorial': '#F1F2EC',
    'night-line': '#060C1E', 'stage': '#0B0A09', 'workshop': '#FFC933',
}
# Dark grounds where each style uses the lit brand colour. The unit test checks
# every token and hex value against the style's CSS.
DARK_GROUNDS = {
    'bureau': (('--ink', '#17181A'),),
    'control-room': (('--dk', '#0C3B40'),),
    'editorial': (('--gr', '#0E4F3C'),),
    'night-line': (('--bg', '#060C1E'), ('--panel', '#0A1531'),
                   ('night glow', '#13234D'), ('night mid', '#0A1430'),
                   ('night edge', '#050A19')),
    'stage': (('--bk', '#0B0A09'),),
    'workshop': (('--ink', '#1D1B45'),),
}
# Light grounds where each style sets brand-coloured text or marks. The unit test
# checks every token and hex value against the style's CSS.
LIGHT_GROUNDS = {
    'bureau': (('--bg', '#FAFAF8'),),
    'control-room': (('--bg', '#DFE4E3'), ('--panel', '#F6F8F7')),
    'editorial': (('--bg', '#F1F2EC'), ('--plate', '#DFE2D8'), ('--tint', '#FFF9E6')),
    'night-line': (),
    'stage': (('--wh', '#FFFFFF'),),
    'workshop': (('--bg', '#FFC933'), ('--panel', '#FFFFFF')),
}
# Panel card grounds where the primary Edit button stands. Stage leaves its panel
# on the slide's brand ground, so it uses the brand-ground highlight pair.
PANEL_GROUNDS = {
    'bureau': '#FAFAF8', 'control-room': '#F6F8F7', 'editorial': '#F1F2EC',
    'night-line': '#0A1531', 'workshop': '#FFFFFF', 'stage': None,
}
EDITORIAL_TINT = (0xFF, 0xF9, 0xE6)
EDITORIAL_INK = (0x10, 0x15, 0x12)
FOOTER_ONE_LINE = 70
FOOTER_TWO_LINES = 140
_GROUND_LABEL = {
    'bureau': "bureau's dark section",
    'control-room': "control-room's dark panel",
    'editorial': "editorial's green field",
    'night-line': "night-line's night ground",
    'stage': "stage's black ground",
    'workshop': "workshop's dark ink",
}
DARK_TEXT_CONTRAST = 4.5
DARK_LARGE_CONTRAST = 3.0
MIN_LIGHT_DIFF = 0.20
MIN_HUE_DIFF = 25.0
_ACTIVE_STYLE = None


class Result(dict):
    """A normal dict that also carries .warnings for the person building."""

    def __init__(self, items=None, warnings=()):
        super().__init__(items or {})
        self.warnings = list(warnings)


def _parse_colour(value, field, where=None):
    if not isinstance(value, str) or not HEX_COLOR.match(value.strip()):
        raise KitError(
            f'"{field}" is not a colour: {value!r}. '
            'Write a hex colour like "#0A6E5C".', where=where)
    text = value.strip()[1:]
    if len(text) == 3:
        text = ''.join(c * 2 for c in text)
    rgb = tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    return rgb, '#' + text.upper()


def _hex(rgb):
    return '#{:02X}{:02X}{:02X}'.format(*(int(c) for c in rgb))


def _luminance(rgb):
    def linear(value):
        value = value / 255.0
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _to_linear(rgb):
    out = []
    for value in rgb:
        value = value / 255.0
        out.append(value / 12.92 if value <= 0.04045
                   else ((value + 0.055) / 1.055) ** 2.4)
    return out


def _to_srgb(linear):
    out = []
    for value in linear:
        value = max(0.0, min(1.0, value))
        srgb = value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
        out.append(int(round(max(0.0, min(1.0, srgb)) * 255)))
    return tuple(out)


def _rgb_to_oklab(rgb):
    r, g, b = _to_linear(rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _oklab_to_rgb(light, a, b):
    l_ = light + 0.3963377774 * a + 0.2158037573 * b
    m_ = light - 0.1055613458 * a - 0.0638541728 * b
    s_ = light - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = (v ** 3 for v in (l_, m_, s_))
    return _to_srgb((
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ))


def _contrast_adjust(rgb, background, need, darker):
    """Change only OKLab lightness until contrast against background reaches need."""
    if _contrast(rgb, background) >= need:
        return rgb
    light, a, b = _rgb_to_oklab(rgb)
    best = (0, 0, 0) if darker else (255, 255, 255)
    if darker:
        passing, failing = 0.0, light
        for _ in range(44):
            mid = (passing + failing) / 2.0
            candidate = _oklab_to_rgb(mid, a, b)
            if _contrast(candidate, background) >= need:
                best, passing = candidate, mid
            else:
                failing = mid
    else:
        failing, passing = light, 1.0
        for _ in range(44):
            mid = (failing + passing) / 2.0
            candidate = _oklab_to_rgb(mid, a, b)
            if _contrast(candidate, background) >= need:
                best, passing = candidate, mid
            else:
                failing = mid
    if _contrast(best, background) < need:
        return None
    return best


def _readable(rgb, background, darker):
    """Change only OKLab lightness until contrast against background is 4.5:1."""
    found = _contrast_adjust(rgb, background, 4.5, darker)
    if found is not None:
        return found
    return (0, 0, 0) if darker else (255, 255, 255)


def _style_grounds():
    grounds = {}
    styles = KIT / 'styles'
    if styles.is_dir():
        for css in sorted(styles.glob('*/style.css')):
            name = css.parent.name
            text = css.read_text(encoding='utf-8', errors='ignore')
            match = re.search(r'--bg:\s*(#[0-9a-fA-F]{3,6})\b', text)
            if match:
                try:
                    grounds[name] = _parse_colour(match.group(1), 'ground')[0]
                except KitError:
                    pass
    for name, value in _GROUND_FALLBACK.items():
        if name not in grounds:
            grounds[name] = _parse_colour(value, 'ground')[0]
    return grounds


def _near_colour(a, b):
    la, aa, ba = _rgb_to_oklab(a)
    lb, ab, bb = _rgb_to_oklab(b)
    return math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2)


def _ground_hexes(style):
    return tuple(hex_value for _, hex_value in DARK_GROUNDS.get(style, ()))


def _oklab_hue_diff(a, b):
    _, a1, b1 = _rgb_to_oklab(a)
    _, a2, b2 = _rgb_to_oklab(b)
    if min(math.hypot(a1, b1), math.hypot(a2, b2)) < 0.03:
        return 180.0
    delta = abs(math.degrees(math.atan2(b1, a1) - math.atan2(b2, a2))) % 360.0
    return min(delta, 360.0 - delta)


def _stands_out(fg, bg):
    """The highlight must differ clearly in lightness or hue as well as contrast."""
    l1, _, _ = _rgb_to_oklab(fg)
    l2, _, _ = _rgb_to_oklab(bg)
    return (abs(l1 - l2) >= MIN_LIGHT_DIFF
            or _oklab_hue_diff(fg, bg) >= MIN_HUE_DIFF)


def _dark_ok(rgb, grounds):
    return all(_contrast(rgb, ground) >= DARK_TEXT_CONTRAST and _stands_out(rgb, ground)
               for ground in grounds)


def _lit_for_grounds(rgb, grounds):
    """Lighten only OKLCH lightness until contrast and stand-out pass on all grounds."""
    if _dark_ok(rgb, grounds):
        return rgb
    light, a, b = _rgb_to_oklab(rgb)
    low, high = light, 1.0
    best = None
    for _ in range(48):
        mid = (low + high) / 2.0
        candidate = _oklab_to_rgb(mid, a, b)
        if _dark_ok(candidate, grounds):
            best, high = candidate, mid
        else:
            low = mid
    return best if best is not None else (255, 255, 255)


def _style_lit(rgb, style):
    return _lit_for_grounds(rgb, [_parse_colour(g, 'ground')[0]
                                 for g in _ground_hexes(style)])


def _light_ground_hexes(style):
    return tuple(hex_value for _, hex_value in LIGHT_GROUNDS.get(style, ()))


def _style_ink(rgb, style):
    grounds = [_parse_colour(g, 'ground')[0] for g in _light_ground_hexes(style)]
    if not grounds:
        return _readable(rgb, WHITE, darker=True)
    return _dark_for_grounds(rgb, grounds)


SERIES_DARK = ((0x0B, 0x0A, 0x09), (0x4A, 0x3F, 0x34),
               (0x4E, 0x5D, 0x6C), (0x7A, 0x73, 0x6B))
SERIES_LIGHT = ((255, 255, 255), (0xE0, 0xC9, 0xAE),
                (0xA9, 0xC4, 0xDA), (0xB3, 0xAC, 0xA4))


def _series_on(ground, hi):
    """Four chart colours distinct from the brand ground, plain text and highlight."""
    use_light = _contrast(WHITE, ground) >= 4.5
    bases = SERIES_LIGHT if use_light else SERIES_DARK
    out = []
    for base in bases:
        colour = _contrast_adjust(base, ground, 4.5, not use_light)
        if colour is None:
            colour = _contrast_adjust(base, ground, 4.5, use_light)
        if colour is None:
            colour = (255, 255, 255) if use_light else (0, 0, 0)
        if _near_colour(colour, hi) < .10:
            for step in range(1, 8):
                trial = _oklab_to_rgb(*(
                    _rgb_to_oklab(colour)[0] + (step * .03) * (-1 if use_light else 1),
                    _rgb_to_oklab(colour)[1], _rgb_to_oklab(colour)[2]))
                if (_contrast(trial, ground) >= 4.5 and _near_colour(trial, hi) >= .10
                        and all(_near_colour(trial, c) >= .08 for c in out)):
                    colour = trial
                    break
        out.append(colour)
    return out


def _best_on(background):
    white = _contrast(WHITE, background)
    dark = _contrast(DARK, background)
    if max(white, dark) >= 4.5:
        return '#FFFFFF' if white >= dark else '#101216'
    if _contrast((0, 0, 0), background) > white:
        return '#000000'
    return '#FFFFFF'


def _highlight_on(rgb, on_rgb):
    """A highlight surface readable on the brand ground and unlike plain text."""
    options = []
    for darker in (True, False):
        candidate = _contrast_adjust(rgb, rgb, 3.0, darker)
        if candidate is not None:
            options.append(candidate)
    if not options:
        return rgb
    return max(options, key=lambda c: _near_colour(c, on_rgb))


def _adjust_for_grounds(rgb, grounds, need, darker):
    if all(_contrast(rgb, g) >= need for g in grounds):
        return rgb
    light, a, b = _rgb_to_oklab(rgb)
    if darker:
        passing, failing = 0.0, light
    else:
        passing, failing = light, 1.0
    best = None
    for _ in range(48):
        mid = (passing + failing) / 2.0
        candidate = _oklab_to_rgb(mid, a, b)
        if all(_contrast(candidate, g) >= need for g in grounds):
            best = candidate
            if darker:
                passing = mid
            else:
                failing = mid
        elif darker:
            failing = mid
        else:
            passing = mid
    return best


def _mark_for_grounds(rgb, grounds, need=3.0):
    found = _adjust_for_grounds(rgb, grounds, need, True)
    if found is None:
        found = _adjust_for_grounds(rgb, grounds, need, False)
    return found if found is not None else rgb


def _surface_on(rgb, ground, need=3.0):
    """Keep the brand hue, changing lightness until the fill stands off the ground."""
    if _contrast(rgb, ground) >= need:
        return rgb
    darker = _luminance(ground) > 0.25
    found = _contrast_adjust(rgb, ground, need, darker)
    if found is None:
        found = _contrast_adjust(rgb, ground, need, not darker)
    return found if found is not None else rgb


def _editorial_soft(rgb):
    """A light brand tint with room for editorial ink, plus a brand-coloured ink on it."""
    low, high = 0.0, 0.62
    chosen = EDITORIAL_TINT
    for _ in range(24):
        mid = (low + high) / 2.0
        candidate = tuple(int(round(rgb[i] * mid + EDITORIAL_TINT[i] * (1 - mid)))
                          for i in range(3))
        if _contrast(candidate, EDITORIAL_INK) >= 4.5:
            chosen, low = candidate, mid
        else:
            high = mid
    return chosen, _readable(rgb, chosen, darker=True)


def _dark_ground_warning(style, accent_out, base_lit, lit_rgb):
    grounds = [_parse_colour(g, 'ground')[0] for g in _ground_hexes(style)]
    worst = min(grounds, key=lambda g: _contrast(base_lit, g))
    worst_hex = _hex(worst)
    return (f'Brand colour {accent_out} is close to {_GROUND_LABEL[style]} '
            f'({worst_hex}); the dark-ground highlight was lightened to '
            f'{_hex(lit_rgb)} so text keeps 4.5:1 and large numbers stand out.')


def colours(accent, accent_text=None, style=None):
    """Return #stage brand variables and warnings for accent and accent_text.

    Also sets one --brand-lit-<style> per style for its dark grounds and one
    --brand-ink-<style> per style for its light grounds. style names the deck's
    style for the warning; without it the last resolved deck's style is used,
    or all changed styles are named.
    """
    global _ACTIVE_STYLE
    if accent is None or accent == '':
        return Result()
    accent_rgb, accent_out = _parse_colour(accent, 'accent')
    warnings = []
    if accent_text is None or accent_text == '':
        ink_rgb = _readable(accent_rgb, WHITE, darker=True)
        ink_out = _hex(ink_rgb)
    else:
        ink_rgb, ink_out = _parse_colour(accent_text, 'accent_text')
        ratio = _contrast(ink_rgb, WHITE)
        if ratio < 4.5:
            warnings.append(
                f'Brand accent_text {ink_out} has contrast {ratio:.1f}:1 on white; '
                'use a darker accent_text so text on light grounds stays readable.')
    lit_base = _readable(accent_rgb, DARK, darker=False)
    on_out = _best_on(accent_rgb)
    for name, ground in _style_grounds().items():
        if _near_colour(accent_rgb, ground) < 0.085:
            warnings.append(
                f'Brand colour {accent_out} is close to the {name} background '
                f'{_hex(ground)}; it will be hard to see on that style.')
    hi_rgb = _highlight_on(accent_rgb, _parse_colour(on_out, 'on')[0])
    on_hi_out = _best_on(hi_rgb)
    series = _series_on(accent_rgb, hi_rgb)
    soft_rgb, soft_ink_rgb = _editorial_soft(accent_rgb)
    all_dark = [ground for name in DARK_GROUNDS for ground in
                [_parse_colour(g, 'ground')[0] for g in _ground_hexes(name)]]
    lit_all = _lit_for_grounds(lit_base, all_dark) if all_dark else lit_base
    variables = {
        '--brand': accent_out,
        '--brand-ink': ink_out,
        '--brand-lit': _hex(lit_all),
        '--brand-on': on_out,
        '--brand-hi': _hex(hi_rgb),
        '--brand-on-hi': on_hi_out,
        '--brand-soft-editorial': _hex(soft_rgb),
        '--brand-soft-ink': _hex(soft_ink_rgb),
    }
    for index, colour in enumerate(series, 1):
        variables[f'--brand-series-{index}'] = _hex(colour)
    active = style or _ACTIVE_STYLE
    changed = []
    for name in DARK_GROUNDS:
        safe = _style_lit(lit_base, name)
        variables[f'--brand-lit-{name}'] = _hex(safe)
        if safe != lit_base:
            changed.append((name, safe))
        # The person's own accent_text wins; it only gets darker where it would be hard to read.
        own_ink = ink_rgb if accent_text else accent_rgb
        variables[f'--brand-ink-{name}'] = _hex(_style_ink(own_ink, name))
        panel = PANEL_GROUNDS.get(name)
        if panel is None:
            btn = hi_rgb
            btn_ink = on_hi_out
        else:
            btn = _surface_on(accent_rgb, _parse_colour(panel, 'panel')[0], 3.0)
            btn_ink = _best_on(btn)
        variables[f'--brand-btn-{name}'] = _hex(btn)
        variables[f'--brand-btn-ink-{name}'] = btn_ink
        if name == 'stage':
            mark, mark_ink = hi_rgb, on_hi_out
        elif name == 'night-line':
            mark = safe
            mark_ink = _best_on(mark)
        else:
            light_grounds = [_parse_colour(g, 'ground')[0]
                             for g in _light_ground_hexes(name)]
            mark = _mark_for_grounds(accent_rgb, light_grounds, 3.0)
            mark_ink = _best_on(mark)
        variables[f'--brand-mark-{name}'] = _hex(mark)
        variables[f'--brand-mark-ink-{name}'] = mark_ink
    if active in DARK_GROUNDS:
        safe = _parse_colour(variables[f'--brand-lit-{active}'], 'x')[0]
        if safe != lit_base:
            warnings.append(_dark_ground_warning(active, accent_out, lit_base, safe))
    elif changed:
        names = ', '.join(name for name, _ in changed)
        warnings.append(
            f'Brand colour {accent_out} is close to dark grounds in {names}; '
            'lighter dark-ground highlight colours were set for those styles.')
    return Result(variables, warnings)


def _dark_for_grounds(rgb, grounds):
    if _dark_ok(rgb, grounds):
        return rgb
    light, a, b = _rgb_to_oklab(rgb)
    passing, failing = 0.0, light
    best = None
    for _ in range(48):
        mid = (passing + failing) / 2.0
        candidate = _oklab_to_rgb(mid, a, b)
        if _dark_ok(candidate, grounds):
            best, passing = candidate, mid
        else:
            failing = mid
    return best if best is not None else (0, 0, 0)


def _logo_path(value, field, base, deck, where, warnings=None):
    if value is None or value == '':
        return ''
    if not isinstance(value, str):
        raise KitError(f'"{field}" must be a file path in quotes.', where=where)
    raw = value.strip()
    if not raw:
        return ''
    if Path(raw).is_absolute():
        raise KitError(
            f'"{field}" must be a path relative to the brand file or deck folder, '
            f'not {value!r}.', where=where)
    target = (base / raw).resolve()
    if not target.exists():
        raise KitError(
            f'Logo not found: {raw}.', where=base,
            hint=f'Put the file beside the brand file and check "{field}".')
    if not target.is_file():
        raise KitError(f'Logo path is a folder, not a file: {raw}.', where=base)
    if target.suffix.lower() not in LOGO_TYPES:
        raise KitError(
            f'Logo "{raw}" is not PNG, JPG, WebP or SVG.', where=base,
            hint='Use a .png, .jpg, .jpeg, .webp or .svg file.')
    try:
        rel = target.relative_to(deck.resolve())
        return rel.as_posix()
    except ValueError:
        # The build only embeds pictures inside the deck folder; a shared brand logo
        # outside it travels as a data URI so one brand.json can serve several decks.
        try:
            from . import images as images_module
            mime, clean, info = images_module.load(target)
        except OSError as error:
            raise KitError(f'Could not read logo {raw}: {error.strerror or error}',
                           where=base) from None
        if warnings is not None:
            for warning in info.get('warnings', ()):
                if warning not in warnings:
                    warnings.append(warning)
        data = base64.b64encode(clean).decode('ascii')
        return f'data:{mime};base64,{data}'


def _brand_text(value, field, where):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise KitError(f'"{field}" must be text in quotes.', where=where)
    return value.strip()


def resolve(deck, folder):
    """Return a copy of deck with a complete brand object, and warnings.

    brand may be an object in the deck or a path to a brand.json file relative to
    the deck folder. Logo paths in brand.json are relative to brand.json.
    Top-level accent and accent_text still work when brand does not set them.
    """
    global _ACTIVE_STYLE
    if not isinstance(deck, dict):
        raise KitError('The deck must be a JSON object.')
    folder = Path(folder)
    style_name = deck.get('style')
    _ACTIVE_STYLE = style_name if isinstance(style_name, str) else None
    raw = deck.get('brand')
    top_accent = deck.get('accent')
    top_text = deck.get('accent_text')
    has_top = any(value not in (None, '') for value in (top_accent, top_text))
    if raw in (None, '') and not has_top:
        return Result(dict(deck))
    settings = {}
    if top_accent not in (None, ''):
        settings['accent'] = top_accent
    if top_text not in (None, ''):
        settings['accent_text'] = top_text
    if isinstance(raw, dict):
        base = folder
        where = folder / 'deck.json' if (folder / 'deck.json').exists() else None
        source = raw
    elif isinstance(raw, str):
        if not raw.strip():
            source = {}
            base = folder
            where = None
        elif Path(raw).is_absolute() or re.match(r'^[A-Za-z]:', raw):
            raise KitError(
                f'The brand file "{raw}" must be a path relative to the deck folder.',
                where=folder)
        else:
            brand_path = need_file(folder / raw, 'Brand file')
            text = read_text(brand_path, 'Brand file')
            source = parse_json(text, where=brand_path)
            if not isinstance(source, dict):
                raise KitError('The brand file must hold a JSON object.',
                               where=brand_path)
            base = brand_path.parent
            where = brand_path
    elif raw is None or raw == '':
        source = {}
        base = folder
        where = folder / 'deck.json' if (folder / 'deck.json').exists() else None
    else:
        raise KitError(
            'The deck "brand" must be an object or the path to a brand.json file.',
            where=folder / 'deck.json')
    for key in BRAND_FIELDS:
        if key in source:
            settings[key] = source[key]
    warnings = []
    accent = settings.get('accent')
    if accent is None or accent == '':
        accent_out = ''
    else:
        _, accent_out = _parse_colour(accent, 'brand.accent' if 'accent' in source
                                      else 'accent', where)
    accent_text = settings.get('accent_text')
    if accent_text is None or accent_text == '':
        text_out = ''
    else:
        _, text_out = _parse_colour(accent_text, 'brand.accent_text'
                                    if 'accent_text' in source else 'accent_text', where)
    logo = _logo_path(settings.get('logo'), 'brand.logo', base, folder, where, warnings)
    logo_dark = _logo_path(settings.get('logo_dark'), 'brand.logo_dark', base, folder,
                           where, warnings)
    logo_alt = _brand_text(settings.get('logo_alt'), 'brand.logo_alt', where)
    footer = _brand_text(settings.get('footer'), 'brand.footer', where)
    logo_everywhere = settings.get('logo_everywhere', False)
    if not isinstance(logo_everywhere, bool):
        raise KitError('"brand.logo_everywhere" must be true or false.', where=where)
    if logo and not logo_alt:
        warnings.append('The brand logo has no logo_alt; add a short description for '
                        'screen readers.')
    if logo_dark and not logo:
        warnings.append('The brand sets logo_dark without logo; add logo as well.')
    if len(footer) > FOOTER_TWO_LINES:
        raise KitError(
            f'The brand footer is {len(footer)} characters; keep it to '
            f'{FOOTER_TWO_LINES} characters ({FOOTER_ONE_LINE} for one line).', where=where)
    if len(footer) > FOOTER_ONE_LINE:
        warnings.append('The brand footer is long; it may wrap to two lines. Keep it '
                        f'to {FOOTER_ONE_LINE} characters to fit on one line beside the logo.')
    brand = {
        'accent': accent_out,
        'accent_text': text_out,
        'logo': logo,
        'logo_dark': logo_dark,
        'logo_alt': logo_alt,
        'footer': footer,
        'logo_everywhere': logo_everywhere,
    }
    for key, value in source.items():
        if isinstance(key, str) and key.startswith('x_'):
            brand[key] = value
    out = dict(deck)
    out['brand'] = brand
    return Result(out, warnings)
