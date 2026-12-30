#!/usr/bin/env python3
"""Make the pictures in docs/ from the sample decks in examples/.

  python3 docs/make_pictures.py

Needs Playwright with Chromium and Pillow. A handout page also needs
pdftoppm or pdftocairo, as used by scripts/export.py. Builds every deck in a
temporary folder, takes real screenshots at 1280 x 720, and writes the files
that README.md and docs/features.md link to. Old pictures in docs/screens/
that are no longer in the list are removed.
"""
import asyncio
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
SCRIPTS = KIT / 'scripts'
DOCS = KIT / 'docs'
SCREENS = DOCS / 'screens'
sys.path.insert(0, str(SCRIPTS))

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
except ImportError:
    sys.exit('docs/make_pictures.py needs Pillow: python3 -m pip install pillow')

from kit.browser import finished, open_browser, open_deck, slides, still  # noqa: E402

W, H = 1280, 720
STYLES = [
    ('bureau', 'Bureau'),
    ('night-line', 'Night Line'),
    ('editorial', 'Editorial'),
    ('stage', 'Stage'),
    ('workshop', 'Workshop'),
    ('control-room', 'Control Room'),
]
INK = '#17181A'
SUB = '#53575E'
PAPER = '#ECECEA'
BOLD = 'styles/control-room/fonts/ibm-plex-sans-condensed-latin-700-normal.woff2'
REGULAR = 'styles/bureau/fonts/inter-latin-wght-normal.woff2'

# key, deck folder, style override (None keeps the deck's own style)
BUILDS = [
    ('bs', 'borrow-shop', None),
    ('olt-bureau', 'one-line-or-three', 'bureau'),
    ('olt-night-line', 'one-line-or-three', 'night-line'),
    ('olt-editorial', 'one-line-or-three', 'editorial'),
    ('olt-stage', 'one-line-or-three', 'stage'),
    ('olt-workshop', 'one-line-or-three', 'workshop'),
    ('olt-control-room', 'one-line-or-three', 'control-room'),
    ('opr-editorial', 'one-page-review', 'editorial'),
    ('opr-workshop', 'one-page-review', 'workshop'),
    ('opr-night-line', 'one-page-review', 'night-line'),
    ('ww', 'water-week', None),
    ('ww-bureau', 'water-week', 'bureau'),
    ('ar', 'community-library-ar', 'editorial'),
]

# the style gallery in the README: one large slide and four small ones, from the same talk
GALLERY = ('cover', 'compare', 'picture', 'chart', 'quiz')
# the film of all six styles: what is shown first, the slide that follows, its real milliseconds
MOVES = [('big', 'pair', 2300, 'A number travels to the next slide'),
         ('rank1', 'rank2', 1300, 'Bars move to their new rank'),
         ('one', 'team', 2500, 'One person joins the team'),
         ('quiz', 'quiz', 800, 'The answer turns over')]
FILM_SLOW = 4       # played slower while the pictures are taken, shown at real speed
FILM_FPS = 14


def source_folder(name):
    return KIT / 'examples' / name


def run_script(name, *args, ok=(0,)):
    cmd = [sys.executable, str(SCRIPTS / name), *[str(a) for a in args]]
    proc = subprocess.run(cmd, cwd=str(KIT), capture_output=True, text=True)
    if proc.returncode not in ok:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        raise SystemExit(f'{name} failed with exit code {proc.returncode}')
    return proc.stdout


def copy_source(example, tmp, key):
    dst = tmp / 'src' / key
    shutil.copytree(source_folder(example), dst,
                    ignore=shutil.ignore_patterns('out', 'shots', 'style-picker', '__pycache__'))
    return dst


def read_deck(folder):
    return json.loads((folder / 'deck.json').read_text(encoding='utf-8'))


def write_deck(folder, deck):
    (folder / 'deck.json').write_text(json.dumps(deck, ensure_ascii=False, indent=1), encoding='utf-8')


def find_slide(deck, slide_id):
    for section in deck.get('sections', []):
        for slide in section.get('slides', []):
            if isinstance(slide, dict) and slide.get('id') == slide_id:
                return section, slide
    raise SystemExit(f'No slide with id {slide_id!r} in the sample deck')


def make_mini_deck(example, slide_id, style, tmp, key):
    """One section and one slide, so the slide counter stays 1 / 1 in the demo."""
    folder = copy_source(example, tmp, key)
    deck = read_deck(folder)
    section, slide = find_slide(deck, slide_id)
    mini = {k: v for k, v in deck.items() if k not in ('qa', 'open', 'backup', 'sections')}
    mini['style'] = style
    mini['sections'] = [{'title': section.get('title', 'Demo'),
                         'short': section.get('short') or section.get('title', 'Demo'),
                         'slides': [slide]}]
    write_deck(folder, mini)
    return folder


def make_short_presenter_deck(tmp, key):
    """A copy of one-line-or-three with one optional slide, for the short button."""
    folder = copy_source('one-line-or-three', tmp, key)
    deck = read_deck(folder)
    _, slide = find_slide(deck, 'picture')
    slide['optional'] = True
    deck['short_minutes'] = 8
    write_deck(folder, deck)
    return folder


def build_decks(tmp):
    built = {}
    for key, example, style in BUILDS:
        out = tmp / 'decks' / f'{key}.html'
        out.parent.mkdir(parents=True, exist_ok=True)
        args = [source_folder(example), '-o', out]
        if style:
            args += ['--style', style]
        run_script('build.py', *args)
        built[key] = out
    extras = {
        'pr-short': make_short_presenter_deck(tmp, 'pr-short'),
        'demo-chart': make_mini_deck('one-line-or-three', 'chart', 'bureau', tmp, 'demo-chart'),
        'demo-vote': make_mini_deck('borrow-shop', 'own', 'workshop', tmp, 'demo-vote'),
        'demo-explore': make_mini_deck('borrow-shop', 'break', 'night-line', tmp, 'demo-explore'),
    }
    for style, _label in STYLES:
        out = tmp / 'decks' / f'moves-{style}.html'
        run_script('build.py', DOCS / 'moves', '-o', out, '--style', style)
        built[f'moves-{style}'] = out
    for key, folder in extras.items():
        out = tmp / 'decks' / f'{key}.html'
        run_script('build.py', folder, '-o', out)
        built[key] = out
    return built


async def snap(page, index, path):
    await finished(page, index)
    await page.screenshot(path=str(path), type='png')


async def rows_of(deck):
    return await slides(deck.page)


def index_of(rows, *, slide_id=None, kind=None, auto=None):
    for row in rows:
        if not row.get('main'):
            continue
        if slide_id is not None and row.get('id') != slide_id:
            continue
        if kind is not None and row.get('type') != kind:
            continue
        if auto is not None and bool(row.get('auto')) != bool(auto):
            continue
        return row['i']
    raise SystemExit(f'No slide found for id={slide_id!r} type={kind!r} auto={auto!r}')


def fail_errors(deck, where):
    if deck.errors:
        raise SystemExit(f'Page error while taking {where}: {deck.errors[0]}')


async def capture_borrow_shop(path, raw, browser):
    async with open_deck(path, width=W, height=H, browser=browser) as deck:
        pg = deck.page
        rows = await rows_of(deck)
        for name, slide_id in [('type-cover', 'cover'), ('type-statement', 'idea'),
                               ('type-explore', 'break'), ('type-thanks', 'thanks'),
                               ('type-custom', 'card')]:
            await snap(pg, index_of(rows, slide_id=slide_id), raw / f'{name}.png')
        # vote counted by hand, then its result
        vote_i = index_of(rows, slide_id='own')
        await pg.evaluate('(i) => { KIT.show(i); KIT.finish(); }', vote_i)
        await still(pg)
        for key, count in [('1', 12), ('2', 7), ('3', 5)]:
            for _ in range(count):
                await pg.keyboard.press(key)
        await pg.wait_for_timeout(120)
        await pg.keyboard.press('Space')
        await still(pg)
        await pg.screenshot(path=str(raw / 'vote-after.png'), type='png')
        # practice run on the number slide
        drill_i = index_of(rows, slide_id='drill')
        await finished(pg, drill_i)
        await pg.keyboard.press('t')
        await pg.wait_for_selector('#pr-start-root')
        await pg.click('[data-pr-where="here"]')
        await pg.wait_for_selector('#pr-hud')
        await pg.wait_for_timeout(1800)
        await pg.screenshot(path=str(raw / 'practice.png'), type='png')
        fail_errors(deck, 'borrow-shop')


async def capture_one_line(decks, raw, browser):
    for style, _label in STYLES:
        async with open_deck(decks[f'olt-{style}'], width=W, height=H, browser=browser) as deck:
            pg = deck.page
            rows = await rows_of(deck)
            await snap(pg, index_of(rows, slide_id='cover'), raw / f'style-cover-{style}.png')
            for ident in GALLERY[1:]:
                await snap(pg, index_of(rows, slide_id=ident), raw / f'style-{ident}-{style}.png')
            fail_errors(deck, f'one-line-or-three {style}')
    async with open_deck(decks['olt-bureau'], width=W, height=H, browser=browser) as deck:
        pg = deck.page
        rows = await rows_of(deck)
        await snap(pg, index_of(rows, kind='section', auto=True), raw / 'type-section.png')
        await snap(pg, index_of(rows, slide_id='picture'), raw / 'type-picture.png')
        await snap(pg, index_of(rows, slide_id='quiz'), raw / 'quiz-after.png')
        compare_i = index_of(rows, slide_id='compare')
        await finished(pg, compare_i)
        await pg.keyboard.press('?')
        await pg.wait_for_selector('#panel .panel-card')
        await pg.wait_for_timeout(120)
        await pg.screenshot(path=str(raw / 'help.png'), type='png')
        await pg.keyboard.press('Escape')
        await pg.wait_for_function('() => !document.querySelector("#panel .panel-card")')
        await pg.keyboard.press('e')
        await pg.wait_for_selector('#panel .edit-panel')
        await pg.wait_for_timeout(120)
        hidden = await pg.evaluate(
            '() => { const n = document.querySelector("#panel .edit-notes-field");'
            ' return n ? !!n.hidden : true; }')
        if not hidden:
            raise SystemExit('edit.png would show speaker notes')
        await pg.screenshot(path=str(raw / 'edit.png'), type='png')
        await pg.keyboard.press('Escape')
        fail_errors(deck, 'one-line-or-three bureau')
    async with open_deck(decks['olt-night-line'], width=W, height=H, browser=browser) as deck:
        rows = await rows_of(deck)
        await snap(deck.page, index_of(rows, slide_id='quiz'), raw / 'type-quiz.png')
        fail_errors(deck, 'one-line-or-three night-line')
    async with open_deck(decks['olt-stage'], width=W, height=H, browser=browser) as deck:
        pg, rows = deck.page, await rows_of(deck)
        await snap(pg, index_of(rows, slide_id='number'), raw / 'type-number.png')
        await snap(pg, index_of(rows, slide_id='guess'), raw / 'type-vote.png')
        fail_errors(deck, 'one-line-or-three stage')


async def capture_others(decks, raw, share_html, browser):
    for key, items, where in [
        ('opr-editorial', [('type-table', 'table'), ('type-callouts', 'callouts')], 'one-page-review editorial'),
        ('opr-workshop', [('type-quote', 'quote')], 'one-page-review workshop'),
        ('opr-night-line', [('type-code', 'code'), ('type-break', 'break')], 'one-page-review night-line'),
        ('ww', [('type-points', 'why'), ('type-compare', 'ba'), ('type-steps', 'next')], 'water-week'),
        ('ww-bureau', [('type-chart', 'trend')], 'water-week bureau'),
        ('ar', [('arabic', 'cover')], 'community-library-ar'),
    ]:
        async with open_deck(decks[key], width=W, height=H, browser=browser) as deck:
            rows = await rows_of(deck)
            for name, slide_id in items:
                await snap(deck.page, index_of(rows, slide_id=slide_id), raw / f'{name}.png')
            fail_errors(deck, where)
    async with open_deck(share_html, width=390, height=1080, browser=browser) as deck:
        await deck.page.wait_for_timeout(500)
        await deck.page.screenshot(path=str(raw / 'share-phone.png'), type='png')
        fail_errors(deck, 'share copy')


async def capture_presenter(path, raw, browser):
    async with open_deck(path, width=W, height=H, browser=browser) as deck:
        pg = deck.page
        rows = await rows_of(deck)
        compare = next(r for r in rows if r.get('main') and r.get('id') == 'compare')
        await finished(pg, 0)
        async with pg.context.expect_page(timeout=5000) as info:
            await pg.keyboard.press('p')
        pop = await info.value
        await pop.wait_for_selector('#notesLabel', timeout=8000)
        await pop.wait_for_function(
            "document.getElementById('where').textContent.length > 0", timeout=5000)
        await finished(pg, compare['i'])
        n = str(compare.get('number') or '')
        if n:
            await pop.wait_for_function(
                '(n) => document.getElementById("where").textContent.includes(n)', arg=n, timeout=5000)
        await pop.wait_for_selector('#shortBtn', state='visible', timeout=5000)
        await pop.wait_for_function(
            "document.getElementById('shortBtn').textContent.trim().length > 0", timeout=5000)
        await pg.wait_for_timeout(1200)
        await pop.set_viewport_size({'width': W, 'height': H})
        await pop.wait_for_timeout(400)
        if not await pop.is_visible('#shortBtn'):
            raise SystemExit('The presenter window has no short version button')
        await pop.screenshot(path=str(raw / 'presenter.png'))
        await pop.close()
        fail_errors(deck, 'presenter')


async def record(pg, seconds, frames, times, offset, events=(), interval=0.09):
    """Take screenshots for a fixed span; events are (relative time, async callable)."""
    start = time.monotonic()
    events = sorted(events, key=lambda item: item[0])
    next_event = 0
    next_tick = 0.0
    while True:
        now = time.monotonic() - start
        if now >= seconds:
            break
        while next_event < len(events) and events[next_event][0] <= now:
            await events[next_event][1]()
            next_event += 1
        before = time.monotonic() - start
        raw = await pg.screenshot(type='png')
        after = time.monotonic() - start
        frames.append(raw)
        times.append(offset + (before + after) / 2)
        next_tick += interval
        cur = time.monotonic() - start
        if next_tick > cur:
            await asyncio.sleep(next_tick - cur)
        else:
            next_tick = cur
    return offset + seconds


def press(pg, key):
    async def go():
        await pg.keyboard.press(key)
    return go


async def capture_demo(decks, browser):
    """Three styles: a chart draws itself, a vote is counted, an explore slider moves."""
    frames, times = [], []
    offset = 0.0
    # 1. Bureau: the chart draws itself once its line appears
    async with open_deck(decks['demo-chart'], width=W, height=H, browser=browser) as deck:
        pg = deck.page
        await pg.evaluate('KIT.show(0)')
        await pg.wait_for_function(
            "() => { const c = document.querySelector('.slide.on .cht');"
            " return !!(c && c.classList.contains('in')); }", timeout=6000)
        await pg.wait_for_timeout(300)
        offset = await record(pg, 3.0, frames, times, offset)
        fail_errors(deck, 'demo chart')
    # 2. Workshop: count hands, then show the vote result
    async with open_deck(decks['demo-vote'], width=W, height=H, browser=browser) as deck:
        pg = deck.page
        await pg.evaluate('() => { KIT.show(0); KIT.finish(); }')
        await still(pg)
        events, t = [], 0.55
        for key, count in [('1', 12), ('2', 7), ('3', 5)]:
            for _ in range(count):
                events.append((t, press(pg, key)))
                t += 0.06
        t += 0.35
        events.append((t, press(pg, 'Space')))
        offset = await record(pg, 4.0, frames, times, offset, events=events)
        fail_errors(deck, 'demo vote')
    # 3. Night Line: the explore slider moves by itself
    async with open_deck(decks['demo-explore'], width=W, height=H, browser=browser) as deck:
        pg = deck.page
        await pg.evaluate('KIT.show(0)')
        await pg.wait_for_timeout(800)
        offset = await record(pg, 3.5, frames, times, offset)
        fail_errors(deck, 'demo explore')
    fail_errors(deck, 'demo')
    return frames, times, offset


async def film_style(path, browser):
    """Return [(slide pair number, real milliseconds, picture)] for one style."""
    shots = []
    async with open_deck(path, width=640, height=360, browser=browser) as deck:
        pg = deck.page
        cdp = await pg.context.new_cdp_session(pg)
        await cdp.send('Animation.enable')
        await cdp.send('Animation.setPlaybackRate', {'playbackRate': 1 / FILM_SLOW})
        await pg.evaluate('s => KIT.L.forEach(x => { x.pace = (x.pace ?? KIT.style.pace ?? 900) * s; })', FILM_SLOW)
        place = 'id => KIT.els.findIndex(e => e.id === id)'
        for number, (first, then, length, _words) in enumerate(MOVES):
            i, j = await pg.evaluate(place, first), await pg.evaluate(place, then)
            if first == then:
                await pg.evaluate('i => { KIT.show(i); KIT.next(); }', i)
            else:
                await pg.evaluate('i => KIT.show(i, {full: true})', i)
            await pg.wait_for_timeout(200)
            shots.append((number, -500, await pg.screenshot(type='jpeg', quality=92)))
            start = await pg.evaluate('([j, press]) => { press ? KIT.next() : KIT.show(j); return performance.now(); }',
                                      [j, first == then])
            while True:
                at = (await pg.evaluate('performance.now()') - start) / FILM_SLOW
                if at > length:
                    break
                shots.append((number, at, await pg.screenshot(type='jpeg', quality=92)))
        fail_errors(deck, 'moves')
    return shots


async def capture_moves(decks, browser):
    films = {}
    for k in range(0, len(STYLES), 3):
        some = [style for style, _label in STYLES[k:k + 3]]
        for style, shots in zip(some, await asyncio.gather(*(film_style(decks[f'moves-{s}'], browser) for s in some))):
            films[style] = shots
    return films


def make_moves(films):
    """All six styles at the same moment, as one GIF."""
    cell_w, cell_h, gap, top, label_h = 416, 234, 10, 44, 28
    size = (gap + 3 * (cell_w + gap), top + 2 * (label_h + cell_h + gap))
    title, small, pics = kit_font(BOLD, 26), kit_font(BOLD, 19), []
    for number, (_first, _then, length, words) in enumerate(MOVES):
        at = -500
        while at < length + 700:
            card = Image.new('RGB', size, PAPER)
            draw = ImageDraw.Draw(card)
            draw.text((gap, top // 2 + 2), words, fill=INK, font=title, anchor='lm')
            for k, (style, label) in enumerate(STYLES):
                x, y = gap + k % 3 * (cell_w + gap), top + k // 3 * (label_h + cell_h + gap)
                shown = [raw for n, t, raw in films[style] if n == number and t <= max(at, -500)][-1]
                draw.text((x, y + label_h // 2), label, fill=SUB, font=small, anchor='lm')
                card.paste(Image.open(io.BytesIO(shown)).convert('RGB').resize((cell_w, cell_h), Image.LANCZOS), (x, y + label_h))
            pics.append(card)
            at += 1000 / FILM_FPS
    sheet = Image.new('RGB', (size[0] * 3, size[1] * 4))
    for k in range(12):
        sheet.paste(pics[round(k * (len(pics) - 1) / 11)], (size[0] * (k % 3), size[1] * (k // 3)))
    palette = sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    quant = [pic.quantize(palette=palette, dither=Image.Dither.NONE) for pic in pics]
    out = io.BytesIO()
    quant[0].save(out, format='GIF', save_all=True, append_images=quant[1:], duration=round(1000 / FILM_FPS / 10) * 10,
                  loop=0, optimize=True, disposal=1)
    return out.getvalue()


def make_gallery(raw, style):
    """One style: the cover large, four more slides of the same talk beside it."""
    gap, big_w, big_h, small_w, small_h = 16, 832, 468, 402, 226
    card = Image.new('RGB', (gap * 4 + big_w + small_w * 2, gap * 2 + big_h), PAPER)
    for k, ident in enumerate(GALLERY):
        pic = Image.open(raw / f'style-{ident}-{style}.png').convert('RGB')
        if k == 0:
            card.paste(pic.resize((big_w, big_h), Image.LANCZOS), (gap, gap))
        else:
            card.paste(pic.resize((small_w, small_h), Image.LANCZOS),
                       (gap * 2 + big_w + (k - 1) % 2 * (small_w + gap), gap + (k - 1) // 2 * (small_h + gap)))
    return card


def kit_font(relative, size):
    path = KIT / relative
    try:
        return ImageFont.truetype(str(path), size)
    except Exception as error:
        raise SystemExit(f'Could not load kit font {relative}: {error}')


def make_styles(raw):
    cell_w, cell_h = 640, 360
    margin, gap, label_h = 24, 24, 44
    width = margin * 2 + cell_w * 2 + gap
    height = margin * 2 + 3 * (label_h + cell_h) + 2 * 18
    card = Image.new('RGB', (width, height), PAPER)
    draw = ImageDraw.Draw(card)
    font = kit_font(BOLD, 32)
    for k, (style, label) in enumerate(STYLES):
        x = margin + (k % 2) * (cell_w + gap)
        y = margin + (k // 2) * (label_h + cell_h + 18)
        draw.text((x, y + label_h // 2), label, fill=INK, font=font, anchor='lm')
        pic = Image.open(raw / f'style-cover-{style}.png').convert('RGB')
        card.paste(pic.resize((cell_w, cell_h), Image.LANCZOS), (x, y + label_h))
    return card


def make_social(raw):
    width, height = 1280, 640
    card = Image.new('RGB', (width, height), '#F5F4F0')
    draw = ImageDraw.Draw(card)
    title_font = kit_font(BOLD, 96)
    kicker_font = kit_font(BOLD, 20)
    body_font = kit_font(REGULAR, 27)
    small_font = kit_font(REGULAR, 21)
    strong_font = kit_font(BOLD, 22)
    label_font = kit_font(BOLD, 17)
    draw.text((62, 58), 'A skill for AI agents', fill=SUB, font=kicker_font)
    draw.text((60, 92), 'slides-kit', fill=INK, font=title_font)
    draw.rectangle((62, 226, 146, 232), fill='#E5432C')
    lines = [
        'One offline HTML presentation,',
        'in six styles, with live charts, votes,',
        'quizzes, sliders, a presenter window',
        'and speaker notes.',
    ]
    for k, line in enumerate(lines):
        draw.text((62, 262 + k * 38), line, fill=SUB, font=body_font)
    draw.text((62, 478), 'One file. Opens in any modern browser.', fill=INK, font=strong_font)
    draw.text((62, 512), 'One key moves it forward.', fill=SUB, font=small_font)
    cell_w, cell_h = 288, 162
    x0, y0 = 648, 34
    for k, (style, label) in enumerate(STYLES):
        x = x0 + (k % 2) * (cell_w + 16)
        y = y0 + (k // 2) * (cell_h + 30)
        pic = Image.open(raw / f'style-cover-{style}.png').convert('RGB')
        card.paste(pic.resize((cell_w, cell_h), Image.LANCZOS), (x, y))
        draw.text((x, y + cell_h + 4), label, fill=INK, font=label_font)
    return card


def make_gif(frames, times, total):
    pics = [Image.open(io.BytesIO(raw)).convert('RGB').resize((900, 506), Image.LANCZOS)
            for raw in frames]
    count = len(pics)
    picks = [pics[round(k * (count - 1) / 11)] for k in range(12)]
    sample = Image.new('RGB', (900 * 4, 506 * 3))
    for k, pic in enumerate(picks):
        sample.paste(pic, (900 * (k % 4), 506 * (k // 4)))
    palette = sample.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                              dither=Image.Dither.NONE)
    quant = [pic.quantize(palette=palette, dither=Image.Dither.NONE) for pic in pics]
    durations = []
    for i in range(count - 1):
        durations.append(max(30, int(round((times[i + 1] - times[i]) * 1000))))
    durations.append(max(150, int(round((total - times[-1]) * 1000))))
    out = io.BytesIO()
    quant[0].save(out, format='GIF', save_all=True, append_images=quant[1:],
                  duration=durations, loop=0, optimize=True, disposal=1)
    return out.getvalue()


def optimize_png(image):
    """Return small PNG bytes; use a palette when the difference is not visible."""
    rgb = Image.new('RGB', image.size, 'white')
    rgb.paste(image.convert('RGB'))
    plain = io.BytesIO()
    rgb.save(plain, format='PNG', optimize=True, compress_level=9)
    best = plain.getvalue()
    quant = rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                         dither=Image.Dither.NONE)
    diff = ImageChops.difference(rgb, quant.convert('RGB'))
    mean = sum(ImageStat.Stat(diff).mean) / 3
    if mean <= 0.6:
        small = io.BytesIO()
        quant.save(small, format='PNG', optimize=True, compress_level=9)
        if len(small.getvalue()) < len(best):
            best = small.getvalue()
    return best


async def take_screenshots(decks, raw, share_html, browser):
    await capture_borrow_shop(decks['bs'], raw, browser)
    await capture_one_line(decks, raw, browser)
    await capture_others(decks, raw, share_html, browser)
    await capture_presenter(decks['pr-short'], raw, browser)
    frames, times, total = await capture_demo(decks, browser)
    return frames, times, total


def main():
    with tempfile.TemporaryDirectory(prefix='slides-kit-pictures-') as tmp_name:
        tmp = Path(tmp_name)
        raw = tmp / 'raw'
        raw.mkdir()
        print('Building the sample decks...')
        decks = build_decks(tmp)
        share_html = tmp / 'share.html'
        run_script('share.py', KIT / 'examples' / 'one-page-review', '-o', share_html)

        frames, times, total, films = [], [], 0.0, {}
        print('Taking pictures in Chromium...')
        async def shots():
            nonlocal frames, times, total, films
            async with open_browser() as browser:
                frames, times, total = await take_screenshots(decks, raw, share_html, browser)
                films = await capture_moves(decks, browser)
        asyncio.run(shots())

        print('Making the check contact sheet and the handout page...')
        check_dir = tmp / 'check-deck'
        shutil.copytree(KIT / 'examples' / 'borrow-shop', check_dir,
                        ignore=shutil.ignore_patterns('out', 'shots', 'style-picker', '__pycache__'))
        run_script('check.py', check_dir)
        sheet = check_dir / 'out' / 'shots' / 'sheet-1.png'
        if not sheet.exists():
            raise SystemExit('check.py did not write a contact sheet')
        shutil.copyfile(sheet, raw / 'check-report.png')

        run_script('export.py', decks['opr-editorial'], '--pdf', '--handout')
        pdf = decks['opr-editorial'].with_name('opr-editorial-handout.pdf')
        tool = shutil.which('pdftoppm') or shutil.which('pdftocairo')
        if not tool:
            raise SystemExit('Making docs/screens/handout.png needs pdftoppm or pdftocairo (poppler-utils).')
        prefix = tmp / 'handout'
        if Path(tool).name == 'pdftoppm':
            cmd = [tool, '-png', '-r', '110', '-f', '1', '-l', '1', '-singlefile',
                   str(pdf), str(prefix)]
        else:
            cmd = [tool, '-png', '-r', '110', '-f', '1', '-l', '1', '-singlefile',
                   str(pdf), str(prefix)]
        subprocess.run(cmd, check=True, capture_output=True)
        page_png = prefix.with_suffix('.png')
        if not page_png.exists():
            cands = sorted(tmp.glob('handout*.png'))
            if not cands:
                raise SystemExit('Could not rasterise the handout PDF page')
            page_png = cands[0]
        shutil.copyfile(page_png, raw / 'handout.png')

        print('Writing compressed pictures...')
        results = {}
        for source in sorted(raw.glob('*.png')):
            if source.name.startswith('style-'):
                continue
            results[f'screens/{source.name}'] = optimize_png(Image.open(source))
        results['../interview/styles.png'] = optimize_png(make_styles(raw))
        results['social-preview.png'] = optimize_png(make_social(raw))
        results['demo.gif'] = make_gif(frames, times, total)
        results['styles-moving.gif'] = make_moves(films)
        for style, _label in STYLES:
            results[f'styles/{style}.png'] = optimize_png(make_gallery(raw, style))

        SCREENS.mkdir(parents=True, exist_ok=True)
        for rel, data in results.items():
            target = DOCS / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        keep = {Path(rel).name for rel in results if rel.startswith('screens/')}
        for old in SCREENS.glob('*.png'):
            if old.name not in keep:
                old.unlink()
        old_gif = DOCS / 'demo-explore.gif'
        if old_gif.exists():
            old_gif.unlink()
        total_bytes = sum(p.stat().st_size for p in DOCS.rglob('*') if p.is_file())
        print(f'Wrote {len(results)} files to {DOCS.relative_to(KIT)} '
              f'({total_bytes / 1024 / 1024:.1f} MB in docs/, '
              f'demo {total:.1f} s, {len(results["demo.gif"]) / 1024 / 1024:.2f} MB).')


if __name__ == '__main__':
    main()
