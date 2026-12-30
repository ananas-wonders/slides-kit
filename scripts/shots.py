#!/usr/bin/env python3
"""Take pictures of a finished deck for the visual check.

  python scripts/shots.py deck.html -o shots          -> one PNG per slide (finished) + contact sheets
  python scripts/shots.py deck.html -o shots --only quiz 3 cover

--only takes slide ids, slide numbers or slide types. If nothing matches, it stops
and lists the slide ids. Old numbered pictures made by the kit for slides that are
no longer in the deck are removed; other files in the folder are left alone.
"""
import argparse
import asyncio
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.browser import finished, open_deck, require_playwright, slides, still  # noqa: E402
from kit.errors import KitError, need_file, require, run  # noqa: E402

PICTURE = re.compile(r'^\d{2,}-[A-Za-z0-9][A-Za-z0-9._-]*\.png$')
SHEET = re.compile(r'^sheet-\d+\.png$')


def safe_id(sid):
    """Turn any slide id into a short, safe file name part."""
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', str(sid or '')).strip('.-')
    text = re.sub(r'-{2,}', '-', text)
    return text[:60] or 'slide'


def choose_rows(rows, only):
    """Return the slide rows matched by ids, numbers or types; or raise."""
    if only is None:
        return list(rows)
    tokens = [t.strip() for t in only if str(t).strip()]
    if not tokens:
        raise KitError('--only needs a slide id, number or type.',
                       hint='Slide ids: ' + ', '.join(row['id'] for row in rows))
    picked = set()
    for token in tokens:
        number = token[1:] if token.startswith('#') else token
        if number.isdigit():
            n = int(number)
            hit = {row['i'] for row in rows if row['number'] == n}
            if not hit:
                hit = {row['i'] for row in rows
                       if not row['number'] and row['i'] + 1 == n}
            picked |= hit
        else:
            for row in rows:
                if token == row['id'] or token.lower() == row['type'].lower():
                    picked.add(row['i'])
    result = [row for row in rows if row['i'] in picked]
    if not result:
        ids = ', '.join(row['id'] for row in rows)
        raise KitError(f"Nothing matches --only {', '.join(tokens)}.",
                       hint='Slide ids: ' + ids)
    return result


async def move_shot(pg, i):
    """Show slide i moving and freeze its animations at half the style's pace."""
    await pg.evaluate('(i) => KIT.show(i)', i)
    await pg.evaluate("""async () => {
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      await frame(); await frame();
      const half = ((KIT.style && KIT.style.pace) || 900) / 2;
      for (const anim of document.getAnimations ? document.getAnimations() : []) {
        try { anim.pause(); anim.currentTime = half; } catch (_) {}
      }
    }""")


async def shoot(path, out, only=None, motion=False):
    require_playwright('Taking pictures')
    path = need_file(path, 'Deck file')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    async with open_deck(path) as deck:
        pg = deck.page
        rows = await slides(pg)
        picked = choose_rows(rows, only)
        for row in picked:
            i = row['i']
            name = f'{i + 1:02d}-{safe_id(row["id"])}'
            if motion:
                await move_shot(pg, i)
                f = out / f'{name}-midway.png'
                await pg.screenshot(path=f)
                files.append(f)
            gate = await pg.evaluate(f'!!(KIT.parts[{i}] && KIT.parts[{i}].gate)')
            if gate:
                # a question slide is also shown before the answer
                await pg.evaluate(f'KIT.show({i}); KIT.finish()')
                await still(pg)
                f = out / f'{name}-before.png'
                await pg.screenshot(path=f)
                files.append(f)
            await finished(pg, i)
            f = out / f'{name}.png'
            await pg.screenshot(path=f)
            files.append(f)
    return files, rows


def sheets(files, out, cols=3, rows=4, w=640):
    require('PIL.ImageDraw', 'Pillow', 'Writing contact sheets')
    from PIL import Image, ImageDraw
    h = w * 9 // 16
    per = cols * rows
    made = []
    for k in range(math.ceil(len(files) / per)):
        part = files[k * per:(k + 1) * per]
        r = math.ceil(len(part) / cols)
        im = Image.new('RGB', (cols * (w + 10) + 10, r * (h + 36) + 10), '#777')
        d = ImageDraw.Draw(im)
        for i, f in enumerate(part):
            x, y = 10 + (i % cols) * (w + 10), 10 + (i // cols) * (h + 36)
            im.paste(Image.open(f).convert('RGB').resize((w, h), Image.LANCZOS), (x, y + 24))
            d.text((x, y + 6), Path(f).stem, fill='white')
        s = Path(out) / f'sheet-{k + 1}.png'
        im.save(s)
        made.append(s)
    return made


def remove_stale(out, rows, kept_sheets):
    """Remove kit-made pictures for slides that are not in the deck any more."""
    current = {f'{row["i"] + 1:02d}-{safe_id(row["id"])}' for row in rows}
    for f in Path(out).iterdir():
        if not f.is_file():
            continue
        if PICTURE.match(f.name):
            stem = f.stem
            for suffix in ('-before', '-midway'):
                if stem.endswith(suffix):
                    stem = stem[:-len(suffix)]
                    break
            if stem not in current:
                f.unlink()
        elif SHEET.match(f.name) and f.name not in kept_sheets:
            f.unlink()


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck')
    a.add_argument('-o', '--out', default='shots')
    a.add_argument('--only', nargs='*',
                   help='slide ids, numbers or types; nothing found is an error')
    a.add_argument('--motion', action='store_true',
                   help='also take a picture part way through the motion on each slide')
    a = a.parse_args()
    need_file(a.deck, 'Deck file')
    require_playwright('Taking pictures')
    require('PIL.Image', 'Pillow', 'Writing contact sheets')
    files, rows = asyncio.run(shoot(a.deck, a.out, a.only, a.motion))
    made = sheets(files, a.out)
    remove_stale(a.out, rows, {p.name for p in made})
    print(len(files), 'pictures;', ', '.join(map(str, made)))


if __name__ == '__main__':
    run(main)
