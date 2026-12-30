#!/usr/bin/env python3
"""Show the person real styles with their own title and one of their own slides, so they choose by looking.

  python scripts/picker.py my-deck                               -> style-picker/styles.png + styles.html
  python scripts/picker.py my-deck --styles bureau stage workshop
  python scripts/picker.py --title "Our budget" --subtitle "..."  -> before any deck exists
  python scripts/picker.py --title "Our budget" --accent "#0A6E5C"

styles.png is one picture to show in the chat. styles.html lets the person click through each style.
An empty --styles list is an error. Temporary folders go away afterwards, also after an error.
"""
import argparse
import asyncio
import base64
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
from kit.browser import finished, open_browser, open_deck, require_playwright, slides  # noqa: E402
from kit.errors import KitError, need_folder, read_json, require, run  # noqa: E402

ABOUT = {'bureau': ('Bureau', 'Calm and exact. Reports, research, serious rooms.'),
         'night-line': ('Night Line', 'Dark, glowing lines. Tech, launches, big dim rooms.'),
         'editorial': ('Editorial', 'Serif and deep green. Stories, culture, teaching.'),
         'stage': ('Stage', 'Giant words, few of them. Talks, pitches, big halls.'),
         'workshop': ('Workshop', 'Bright and friendly. Classes, training, young audiences.'),
         'control-room': ('Control Room', 'Clear panels. Numbers, status updates, operations.')}
SAMPLE = [
    {'id': 'pts', 'type': 'points', 'title': 'Three things to remember',
     'items': [{'icon': 'eye', 'head': 'See it', 'text': 'One idea on each slide.'},
               {'icon': 'hand', 'head': 'Try it', 'text': 'The room gets to take part.'},
               {'icon': 'check', 'head': 'Keep it', 'text': 'One clear line at the end.'}]},
    {'id': 'num', 'type': 'chart', 'title': 'Numbers look like this',
     'caption': 'Sample numbers',
     'data': [{'label': 'A', 'value': 24}, {'label': 'B', 'value': 41},
              {'label': 'C', 'value': 68, 'hi': True}, {'label': 'D', 'value': 52}]},
]


def choose(deck):
    """The cover, plus up to two of the person's own slides that show a style best."""
    rows = [s for sec in deck.get('sections') or [] if isinstance(sec, dict)
            for s in (sec.get('slides') or []) if isinstance(s, dict)]
    first = next((s for s in rows if s.get('type') == 'cover'),
                 {'id': 'cover', 'type': 'cover'})
    rest = []
    seen = set()
    for slide in rows:
        kind = slide.get('type')
        if slide is first or not kind or kind == 'cover' or kind in seen:
            continue
        seen.add(kind)
        rest.append(slide)
    if len(rest) < 2:
        rest += SAMPLE[:2 - len(rest)]
    return [first] + rest[:2]


async def shots(files):
    async with open_browser() as browser:
        out = {}
        for st, f in files.items():
            async with open_deck(f, scale=.5, browser=browser) as deck:
                pg = deck.page
                rows = [row for row in await slides(pg) if row['main']]
                out[st] = []
                for row in rows:
                    await finished(pg, row['i'])
                    out[st].append(await pg.screenshot())
        return out


def picture(pics, out):
    require('PIL.ImageDraw', 'Pillow', 'Making the style picker')
    from PIL import Image, ImageDraw, ImageFont
    w, h, g, cap = 960, 540, 28, 84
    n = len(pics)
    cols = 1 if n < 4 else 2
    # one row for each style: large cover, two smaller slides beside it
    sw, sh = 464, 261
    bw = w + g // 2 + sw
    bh = h + cap
    rows = -(-n // cols)
    im = Image.new('RGB', (g + cols * (bw + g), g + rows * (bh + g)), '#ECECEA')
    d = ImageDraw.Draw(im)
    try:
        from fontTools.ttLib import TTFont
        file = next((build.KIT / 'styles/bureau/fonts').glob('archivo-latin-wght*.woff2'))
        f = TTFont(str(file))
        f.flavor = None
        bio = io.BytesIO()
        f.save(bio)

        def font(z):
            return ImageFont.truetype(io.BytesIO(bio.getvalue()), z)
        font(20)
    except Exception:
        def font(z):
            try:
                return ImageFont.load_default(z)
            except TypeError:
                return ImageFont.load_default()
    for i, (st, p) in enumerate(pics.items()):
        x, y = g + (i % cols) * (bw + g), g + (i // cols) * (bh + g)
        title = f'{i + 1}. {ABOUT[st][0]}'
        d.text((x, y + 16), title, fill='#17181A', font=font(38))
        tw = d.textlength(title, font=font(38))
        d.text((x + tw + 24, y + 28), ABOUT[st][1], fill='#53575E', font=font(25))
        for k, raw in enumerate(p[:3]):
            a = Image.open(io.BytesIO(raw)).convert('RGB')
            a = a.resize((w, h) if not k else (sw, sh), Image.LANCZOS)
            im.paste(a, (x, y + cap) if not k else (x + w + g // 2,
                                                    y + cap + (k - 1) * (h - sh)))
    im.save(out)


def page(pics, out):
    require('PIL.Image', 'Pillow', 'Making the style picker')
    from PIL import Image

    def j(raw):
        b = io.BytesIO()
        Image.open(io.BytesIO(raw)).convert('RGB').save(b, 'JPEG', quality=86)
        return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()

    data = json.dumps([{'name': ABOUT[s][0], 'text': ABOUT[s][1], 'pics': [j(x) for x in p]}
                       for s, p in pics.items()])
    out.write_text("""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Choose a style</title><style>
*{box-sizing:border-box}body{margin:0;background:#ececea;color:#17181a;font:17px/1.5 system-ui,sans-serif;padding:16px;max-width:1240px;margin:auto}h1{font-size:24px;margin:4px 0 14px}nav{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}button{font:inherit;cursor:pointer;border:2px solid #17181a;background:#fff;color:#17181a;border-radius:8px;padding:8px 16px}button[aria-pressed=true]{background:#17181a;color:#fff}button:focus-visible{outline:3px solid #2f6fed;outline-offset:2px}#big{width:100%;display:block;aspect-ratio:16/9;border-radius:6px;background:#ccc}#th{display:flex;gap:12px;margin-top:12px}#th button{flex:1;padding:0;border-width:3px;border-color:transparent;overflow:hidden;background:none}#th button[aria-pressed=true]{border-color:#17181a}#th img{width:100%;display:block}p{margin:12px 0}</style>
<h1>Which one feels right?</h1><nav></nav><img id="big" alt=""><div id="th"></div><p id="t"></p><script>const D=""" + data + """;let s=0,k=0;const $=q=>document.querySelector(q);function draw(){$('nav').innerHTML=D.map((d,i)=>`<button aria-pressed="${i===s}" data-s="${i}">${i+1}. ${d.name}</button>`).join('');$('#big').src=D[s].pics[k];$('#big').alt=D[s].name+', slide '+(k+1);$('#th').innerHTML=D[s].pics.map((p,i)=>`<button aria-pressed="${i===k}" data-k="${i}" aria-label="Slide ${i+1}"><img src="${p}" alt=""></button>`).join('');$('#t').textContent=D[s].text}
document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.s)s=+b.dataset.s;else k=+b.dataset.k;draw()});draw()</script></html>""", encoding='utf-8')


def read_deck(path):
    folder = need_folder(path, 'Deck folder')
    deck = read_json(folder / 'deck.json', 'Deck file')
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=folder / 'deck.json')
    if not deck.get('title'):
        raise KitError('The deck has no title.', where=folder / 'deck.json')
    if not isinstance(deck.get('sections'), list) or not deck['sections']:
        raise KitError('The deck has no sections.', where=folder / 'deck.json')
    mini = {k: v for k, v in deck.items() if k not in ('sections', 'backup')}
    first = next((sec for sec in deck['sections'] if isinstance(sec, dict)), {})
    mini['sections'] = [{'title': first.get('title', ''), 'slides': choose(deck)}]
    return folder, mini


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck', nargs='?')
    a.add_argument('--styles', nargs='*', default=None,
                   help='styles to show (default: all six); an empty list is an error')
    a.add_argument('--title')
    a.add_argument('--subtitle', default='')
    a.add_argument('--event', default='')
    a.add_argument('--names', nargs='*', default=[])
    a.add_argument('--accent', help='brand colour hex, for example "#0A6E5C"')
    a.add_argument('--accent-text', help='darker brand colour for text on light grounds')
    a.add_argument('--lang', help='two-letter language code, for example "ar"')
    a.add_argument('--dir', choices=('ltr', 'rtl'), help='text direction')
    a.add_argument('-o', '--out', default='style-picker')
    a = a.parse_args()
    styles = list(ABOUT) if a.styles is None else list(dict.fromkeys(a.styles))
    if not styles:
        raise KitError('--styles needs at least one style.',
                       hint='Choose from: ' + ', '.join(ABOUT))
    bad = [s for s in styles if s not in ABOUT]
    if bad:
        raise KitError(f"Unknown style: {', '.join(bad)}. Choose from {', '.join(ABOUT)}")
    out = Path(a.out)
    if a.deck:
        folder, mini = read_deck(a.deck)
    elif a.title:
        folder = None
        mini = {'title': a.title, 'subtitle': a.subtitle, 'event': a.event, 'names': a.names,
                'sections': [{'title': 'Sample',
                              'slides': [{'id': 'cover', 'type': 'cover'}] + SAMPLE}]}
    else:
        sys.exit(__doc__)
    if a.accent:
        mini['accent'] = a.accent
    if a.accent_text:
        mini['accent_text'] = a.accent_text
    if a.lang:
        mini['lang'] = a.lang
    if a.dir:
        mini['dir'] = a.dir
    require_playwright('Making the style picker')
    require('PIL.Image', 'Pillow', 'Making the style picker')
    with tempfile.TemporaryDirectory(prefix='slides-kit-picker-') as tmp_name:
        tmp = Path(tmp_name)
        base = folder if folder is not None else tmp
        files = {s: build.build(base, s, tmp / s / 'deck.html', deck=mini) for s in styles}
        pics = asyncio.run(shots(files))
        ready = tmp / 'ready'
        ready.mkdir()
        picture(pics, ready / 'styles.png')
        page(pics, ready / 'styles.html')
        out.mkdir(parents=True, exist_ok=True)
        for name in ('styles.png', 'styles.html'):
            (out / name).write_bytes((ready / name).read_bytes())
    print(out / 'styles.png', out / 'styles.html')


if __name__ == '__main__':
    run(main)
