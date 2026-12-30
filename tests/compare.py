#!/usr/bin/env python3
"""Compare every slide of two built decks and write one old/new/difference sheet.

  python tests/compare.py old/deck.html new/deck.html
  python tests/compare.py old.html new.html --out sheet.png

It prints one line for each slide with the share of pixels that changed, and says
`no change` when the two decks look the same. Needs Playwright and Pillow.
"""
import argparse
import io
import sys
from pathlib import Path

THRESHOLD = 8  # a pixel counts as changed when its largest channel moves by more than this


def take_shots(html):
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = None
    try:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1920, 'height': 1080})
        page.goto(Path(html).resolve().as_uri())
        page.wait_for_function('document.documentElement.dataset.ready', timeout=60000)
        page.add_style_tag(content='*, *::before, *::after {transition: none !important;'
                                   ' animation: none !important}')
        ids = page.evaluate('KIT.els.map(e => e.id)')
        shots = []
        for i in range(len(ids)):
            page.evaluate('(i) => KIT.show(i, {full: true})', i)
            page.wait_for_timeout(120)
            shots.append(page.screenshot())
        return ids, shots
    finally:
        if browser:
            browser.close()
        pw.stop()


def compare_pixels(old_png, new_png):
    from PIL import Image, ImageChops
    a = Image.open(io.BytesIO(old_png)).convert('RGB')
    b = Image.open(io.BytesIO(new_png)).convert('RGB')
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    biggest = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = biggest.histogram()
    total = a.size[0] * a.size[1]
    changed = sum(hist[THRESHOLD + 1:])
    mean = sum(i * n for i, n in enumerate(hist)) / total
    peak = max((i for i, n in enumerate(hist) if n), default=0)
    return changed, total, mean, peak, diff


def make_sheet(rows, out, slides):
    from PIL import Image, ImageDraw, ImageFont
    panel_w, panel_h, pad, label_h = 560, 315, 8, 26
    width = pad + 3 * (panel_w + pad)
    height = pad + label_h + len(rows) * (label_h + panel_h + pad)
    sheet = Image.new('RGB', (width, height), '#23252b')
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=18)
    except TypeError:
        font = ImageFont.load_default()
    for col, title in enumerate(('Old', 'New', 'Difference')):
        draw.text((pad + col * (panel_w + pad), pad + 2), title, fill='white', font=font)
    for n, row in enumerate(rows):
        y = pad + label_h + n * (label_h + panel_h + pad)
        text = f"{n + 1:02d}  {row['id']}  {row['line']}"
        draw.text((pad, y + 2), text[:140], fill='white', font=font)
        top = y + label_h
        for col, kind in enumerate(('old', 'new', 'diff')):
            x = pad + col * (panel_w + pad)
            if kind == 'diff':
                if row['diff'] is not None:
                    img = row['diff'].point(lambda v: min(255, v * 3)).resize(
                        (panel_w, panel_h), Image.BILINEAR)
                else:
                    img = Image.new('RGB', (panel_w, panel_h), '#3a3d45')
            else:
                src = row.get(kind)
                if src is None:
                    img = Image.new('RGB', (panel_w, panel_h), '#3a3d45')
                else:
                    raw = Image.open(io.BytesIO(slides[kind][src])).convert('RGB')
                    img = raw.resize((panel_w, panel_h), Image.BILINEAR)
            sheet.paste(img, (x, top))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('old')
    a.add_argument('new')
    a.add_argument('-o', '--out', help='sheet to write (default: next to old as <name>-compare.png)')
    a = a.parse_args()
    try:
        old_ids, old_shots = take_shots(a.old)
        new_ids, new_shots = take_shots(a.new)
    except FileNotFoundError as e:
        sys.exit(f'compare.py: missing file: {e.filename or e}')
    except ImportError as e:
        sys.exit(f'compare.py needs Playwright and Pillow: {e}')
    old_map = dict(zip(old_ids, old_shots))
    new_map = dict(zip(new_ids, new_shots))
    order = list(old_ids) + [x for x in new_ids if x not in old_map]
    slides = {'old': old_map, 'new': new_map}
    rows, lines, changed_count = [], [], 0
    for slide_id in order:
        produced = []
        if slide_id not in old_map:
            changed, total, mean, peak, diff = 0, 1, 0.0, 0, None
            pct, status = 100.0, 'added'
        elif slide_id not in new_map:
            changed, total, mean, peak, diff = 0, 1, 0.0, 0, None
            pct, status = 100.0, 'removed'
        else:
            changed, total, mean, peak, diff = compare_pixels(old_map[slide_id], new_map[slide_id])
            pct = changed / total * 100.0
            status = 'changed' if changed else 'same'
        if status != 'same':
            changed_count += 1
        line = f'{status:<9} {pct:6.2f}%  mean {mean:5.2f}  max {peak:3d}'
        rows.append({'id': slide_id, 'old': slide_id if slide_id in old_map else None,
                     'new': slide_id if slide_id in new_map else None,
                     'diff': diff, 'line': line})
        lines.append(f'{slide_id:<16} {line}')
    out = Path(a.out) if a.out else Path(a.old).with_name(Path(a.old).stem + '-compare.png')
    try:
        make_sheet(rows, out, slides)
    except ImportError as e:
        sys.exit(f'compare.py needs Pillow: {e}')
    print('slide            result    changed    mean    max')
    for line in lines:
        print(line)
    if changed_count:
        print(f'\n{changed_count} of {len(order)} slides changed')
    else:
        print(f'\nno change ({len(order)} slides identical)')
    print(f'sheet: {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
