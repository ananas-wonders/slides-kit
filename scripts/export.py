#!/usr/bin/env python3
"""Turn a finished deck into other files.

  python scripts/export.py deck.html --pdf [--handout | --notes] [--paper a4|letter] [--backup] [--before]
  python scripts/export.py deck.html --pptx [--backup] [--before]
  python scripts/export.py deck.html --png [--backup] [--before]

--pdf prints the finished slides to a small PDF with real, selectable text, one
slide per page and backgrounds kept. A slide that does not print faithfully is
replaced by its picture and named. --handout puts two slides on each A4 or Letter
page with the visible source lines and space for writing. --notes puts the speaker
notes beside each slide; the command says that the PDF contains speaker notes.
--pptx makes 16:9 pictures with notes and a text description for screen readers
(checked by package structure, not opened in PowerPoint itself). --png writes one
picture per slide into <name>-pictures/.
--backup adds backup slides; without it they are left out and the count is printed.
--before also exports the state before the answer on question slides.
"""
import argparse
import asyncio
import base64
import html
import io
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit import languages  # noqa: E402
from kit.browser import finished, open_browser, open_deck, require_playwright, slides, still  # noqa: E402
from kit.errors import KitError, need_file, require, run  # noqa: E402

KIT = Path(__file__).resolve().parent.parent
VERSION = (KIT / 'VERSION').read_text(encoding='utf-8').strip()
PICTURE = re.compile(r'^\d{2,}-[A-Za-z0-9][A-Za-z0-9._-]*\.png$')
SLIDE_SIZE = (1920, 1080)
SLIDE_PDF = {'width': '13.333in', 'height': '7.5in', 'scale': 0.6667}
PAPERS = {'a4': (210.0, 297.0), 'letter': (215.9, 279.4)}
NOTES_PAPERS = {'a4': (297.0, 210.0), 'letter': (279.4, 215.9)}

EXPORT_CSS = """
.slide .tal{display:none!important}
*,*::before,*::after{transition:none!important;animation:none!important;caret-color:transparent!important}
#note,#hold,#turn-hint,#panel,#curtain{display:none!important}
"""

BASE_PRINT_CSS = """
html,body{margin:0!important;padding:0!important;height:auto!important;overflow:visible!important;
  background:#fff!important;direction:ltr!important}
#stage.export-pages{direction:ltr!important}
*,*::before,*::after{transition:none!important;animation:none!important;caret-color:transparent!important}
#stage.export-pages{position:static!important;transform:none!important;zoom:1!important;width:auto!important;
  height:auto!important;overflow:visible!important;background:transparent!important;display:block!important}
/* keep the style's display (flex or grid on some slide types); force only visibility */
#stage.export-pages .slide{visibility:visible!important;opacity:1!important;
  break-after:auto!important;break-inside:auto!important;page-break-after:auto!important;
  page-break-inside:auto!important}
#stage.export-pages .tal{display:none!important}
#stage.export-pages .tl-clone{display:block!important}
#stage.export-pages .sl{display:flex!important}
#stage.export-pages .knb{display:block!important}
#stage.export-pages .tl-clone .cnt{white-space:nowrap!important}
#stage.export-pages .slide button[data-live]{display:inline-block!important}
#stage.export-pages .t-vote .tal button{display:inline-block!important}
"""

SLIDE_PRINT_CSS = BASE_PRINT_CSS + """
@page{size:13.333in 7.5in;margin:0}
.page{position:relative!important;width:1920px!important;height:1080px!important;overflow:hidden!important;
  contain:size;break-after:page!important;background:#000}
.page:last-child{break-after:auto!important}
.page>.slide{position:absolute!important;inset:0!important;width:1920px!important;height:1080px!important}
.page>.fallback-pic{position:absolute!important;inset:0!important;width:1920px!important;
  height:1080px!important;display:block!important}
"""

FREEZE_JS = """i => {
  const el = KIT.els[i];
  const orig = document.querySelector('#stage > #tl');
  if (!orig) return el.outerHTML;
  const clone = orig.cloneNode(true);
  clone.classList.add('tl-clone');
  const props = ['visibility', 'display', 'color', 'backgroundColor', 'backgroundImage',
    'borderTopColor', 'borderRightColor', 'borderBottomColor', 'borderLeftColor',
    'width', 'height', 'insetInlineStart', 'insetInlineEnd', 'left', 'right', 'top', 'bottom',
    'opacity'];
  const walk = (a, b) => {
    const cs = getComputedStyle(a);
    for (const p of props) b.style.setProperty(p.replace(/[A-Z]/g, m => '-' + m.toLowerCase()), cs[p]);
    [...a.children].forEach((c, k) => walk(c, b.children[k]));
  };
  walk(orig, clone);
  el.appendChild(clone);
  const html = el.outerHTML;
  clone.remove();
  return html;
}"""

META_JS = """i => {
  const el = KIT.els[i], src = el.querySelector('.src');
  let desc = el.innerText.replace(/\\s+/g, ' ').trim();
  if (el.querySelector('.nv, .big > b, .val > b')) {
    const copy = el.cloneNode(true);
    copy.removeAttribute('id');
    copy.classList.remove('on');
    copy.classList.add('still');
    copy.setAttribute('aria-hidden', 'true');
    copy.style.cssText = 'position:absolute;left:-99999px;top:0;width:1920px;height:1080px;' +
      'visibility:visible;opacity:1;pointer-events:none';
    copy.querySelectorAll('.nv').forEach(n => {
      n.replaceWith(document.createTextNode(n.textContent.replace(/\\s+/g, '')));
    });
    copy.querySelectorAll('.big > b, .val > b').forEach(b => {
      const next = b.nextElementSibling;
      if (next && next.tagName === 'SPAN' &&
          /^[A-Za-z\\u00C0-\\u06FF0-9]/.test(next.textContent)) {
        b.after(document.createTextNode(' '));
      }
    });
    const host = document.getElementById('stage') || document.body;
    host.appendChild(copy);
    desc = copy.innerText.replace(/\\s+/g, ' ').trim();
    copy.remove();
  }
  return {
    notes: KIT.plain((KIT.L[i] && KIT.L[i].notes) || ''),
    source: src ? src.innerText.replace(/\\s+/g, ' ').trim() : '',
    desc: desc.slice(0, 1500),
    label: el.getAttribute('aria-label') || ''
  };
}"""


def safe_id(sid):
    """Turn any slide id into a short, safe file name part."""
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', str(sid or '')).strip('.-')
    text = re.sub(r'-{2,}', '-', text)
    return text[:60] or 'slide'


def b64_png(raw):
    return base64.b64encode(raw).decode('ascii')


async def grab_item(pg, row, kind):
    """Capture one finished or before state: picture, metadata and print HTML."""
    png = await pg.screenshot()
    meta = await pg.evaluate(META_JS, row['i'])
    markup = await pg.evaluate(FREEZE_JS, row['i'])
    return {**row, 'kind': kind, 'png': png, 'html': markup, **meta}


async def collect(path, include_backup, want_before):
    """Open the deck once and collect every selected slide state."""
    async with open_browser() as browser:
        async with open_deck(path, browser=browser) as deck:
            pg = deck.page
            await pg.add_style_tag(content=EXPORT_CSS)
            rows = await slides(pg)
            main = [r for r in rows if r['main']]
            backup = [r for r in rows if r['backup']]
            picked = main + (backup if include_backup else [])
            data = {
                'title': await pg.evaluate('KIT.plain((KIT.D && KIT.D.title) || document.title || "")'),
                'lang': await pg.evaluate('document.documentElement.lang || "en"'),
                'locale': await pg.evaluate('(KIT.D && KIT.D.locale) || ""'),
                'dir': await pg.evaluate('document.documentElement.dir || "ltr"'),
                'words': await pg.evaluate('(KIT.D && KIT.D.words) || {}'),
                'digits': await pg.evaluate('(KIT.D && KIT.D.digits) || ""'),
                'stage_class': await pg.evaluate(
                    "(() => { const s = document.getElementById('stage');"
                    " return s ? s.className : ''; })()"),
                'clock_display': await pg.evaluate(
                    "(() => { const c = document.querySelector('#stage .t-quiz .cd');"
                    " return c ? getComputedStyle(c).display : ''; })()"),
                'break_display': await pg.evaluate(
                    "(() => { const c = document.querySelector('#stage .t-break .bbtns button');"
                    " return c ? getComputedStyle(c).display : ''; })()"),
                'styles': await pg.evaluate(
                    "[...document.querySelectorAll('style')].map(s => s.textContent).join('\\n')"),
                'body_defs': await pg.evaluate(
                    "[...document.querySelectorAll('body > svg')].map(s => s.outerHTML)"),
                'stage_defs': await pg.evaluate(
                    "[...document.querySelectorAll('#stage > svg')].map(s => s.outerHTML)"),
                'backup_count': len(backup),
                'items': [],
            }
            for row in picked:
                i = row['i']
                gate = await pg.evaluate(f'!!(KIT.parts[{i}] && KIT.parts[{i}].gate)')
                if want_before and gate:
                    await pg.evaluate(f'KIT.show({i}); KIT.finish()')
                    await still(pg)
                    data['items'].append(await grab_item(pg, row, 'before'))
                await finished(pg, i)
                data['items'].append(await grab_item(pg, row, 'after'))
            return data


def page_label(item):
    num = item.get('number') or (item['i'] + 1)
    if item['kind'] == 'before':
        return f'Slide {num} (before the answer)'
    return f'Slide {num}'


def item_name(item):
    return item['id'] + (' (before)' if item['kind'] == 'before' else '')


def unique_names(items):
    return list(dict.fromkeys(item_name(item) for item in items))


def deck_dir(data):
    return 'rtl' if str(data.get('dir') or '').lower() == 'rtl' else 'ltr'


def deck_entry(data):
    return (languages.info(data.get('lang')) or languages.info(data.get('locale'))
            or {})


def deck_words(data):
    words = dict(deck_entry(data).get('words') or {})
    own = data.get('words')
    if isinstance(own, dict):
        words.update(own)
    return words


def deck_digits(data):
    digits = str(data.get('digits') or '')
    if len(digits) < 10:
        digits = str(deck_entry(data).get('digits') or '')
    return digits if len(digits) >= 10 else '0123456789'


def local_digits(value, digits):
    return ''.join(digits[int(ch)] if ch.isdigit() else ch for ch in str(value))


def word_label(data, keys, fallback):
    words = deck_words(data)
    for key in keys:
        if words.get(key):
            return str(words[key])
    return fallback


def text_labels(data):
    return {
        'speaker_notes': word_label(data, ('speakerNotes', 'presenterNotes', 'notes'),
                                    'Speaker notes'),
        'notes': word_label(data, ('notes', 'presenterNotes', 'practiceNotes'), 'Notes'),
        'source': word_label(data, ('source', 'sources'), 'Source'),
    }


def slide_label(data, num, before=False):
    words = deck_words(data)
    digits = deck_digits(data)
    template = str(words.get('slide') or words.get('practiceSlideRef') or 'Slide {n}')
    number = local_digits(num, digits)
    text = template.replace('{n}', number) if '{n}' in template else f'{template} {number}'
    if deck_dir(data) != 'rtl' and text[:1].islower():
        text = text[:1].upper() + text[1:]
    if before:
        suffix = str(words.get('beforeAnswer') or 'before the answer')
        text = f'{text} ({suffix})'
    return text


class PrintMismatch(Exception):
    """The finished PDF page still differs from its slide picture."""

    def __init__(self, names):
        self.names = names
        super().__init__(', '.join(names))


def html_document(data, title, body, extra_css):
    styles = data['styles']
    body_defs = ''.join(data.get('body_defs') or [])
    stage_defs = ''.join(data.get('stage_defs') or [])
    stage_class = ' '.join(x for x in ('export-pages', str(data.get('stage_class') or '').strip())
                           if x)
    shown_css = ''
    for key, selector in (('clock_display', '.slide .cd'),
                          ('break_display', '.slide.t-break .bbtns button')):
        display = str(data.get(key) or '')
        if re.fullmatch(r'[a-z-]+', display):
            shown_css += f'\n#stage.export-pages {selector}{{display:{display}!important}}'
    return (
        '<!DOCTYPE html>\n'
        f'<html lang="{html.escape(data["lang"])}" dir="{html.escape(data["dir"])}">'
        '<head><meta charset="utf-8">'
        f'<title>{html.escape(title)}</title>'
        f'<style>{styles}</style>'
        f'<style>{EXPORT_CSS}\n{extra_css}{shown_css}</style></head>'
        f'<body>{body_defs}<div id="stage" class="{html.escape(stage_class)}">'
        f'{stage_defs}{body}</div>'
        '</body></html>'
    )


def slide_alt(item):
    text = item.get('desc') or item.get('label') or ''
    return html.escape(text, quote=True)


def slide_body(item, fallback):
    if fallback:
        return (f'<img class="fallback-pic" alt="{slide_alt(item)}" '
                f'src="data:image/png;base64,{b64_png(item["png"])}">')
    return item['html']


def slide_document(data, items, bad):
    pages = [
        f'<section class="page">{slide_body(item, k in bad)}</section>'
        for k, item in enumerate(items)
    ]
    css = SLIDE_PRINT_CSS + f".page>.slide{{direction:{deck_dir(data)}!important}}"
    return html_document(data, data['title'], ''.join(pages), css)


async def render_pdf(browser, document, out_path, width, height, scale, tmp):
    """Print a constructed document to PDF with Chromium."""
    src = tmp / f'print-{len(list(tmp.glob("print-*.html")))}.html'
    src.write_text(document, encoding='utf-8')
    context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
    try:
        page = await context.new_page()
        await page.goto(src.resolve().as_uri())
        await page.evaluate('document.fonts.ready.then(() => true)')
        await page.evaluate("""() => Promise.all([...document.images].map(img =>
          img.complete ? true : new Promise(resolve => { img.onload = img.onerror = resolve; })))""")
        await page.emulate_media(media='print')
        await page.pdf(path=str(out_path), width=width, height=height, scale=scale,
                       print_background=True, prefer_css_page_size=False,
                       tagged=True, outline=True,
                       margin={'top': '0', 'bottom': '0', 'left': '0', 'right': '0'})
    finally:
        await context.close()


def page_sheet(data, items, bad, paper):
    """Return the HTML for a two-slide handout page set."""
    pw, ph = PAPERS[paper]
    sw = 190.0 if paper == 'a4' else 175.0
    sh = sw * 9 / 16
    cell_h = ((ph - 20.0) - 5.0 - 1.0) / 2.0
    k = (sw * 96 / 25.4) / 1920.0
    dirn = deck_dir(data)
    css = BASE_PRINT_CSS + f"""
@page{{size:{pw}mm {ph}mm;margin:0}}
.sheet{{width:{pw}mm;height:{ph}mm;padding:10mm;box-sizing:border-box;display:flex;flex-direction:column;
  gap:5mm;background:#fff;color:#111;break-after:page;overflow:hidden;font-family:system-ui,sans-serif;
  direction:{dirn}}}
.sheet:last-child{{break-after:auto}}
.sheet > .hand{{height:{cell_h:.3f}mm;display:flex;flex-direction:column;align-items:center;
  overflow:hidden;flex:none}}
.sheet > .hand > .frame{{width:{sw}mm;height:{sh:.3f}mm;position:relative;overflow:hidden;contain:strict;
  flex:none}}
.sheet > .hand > .frame .slide{{position:absolute!important;inset:auto!important;
  width:1920px!important;height:1080px!important;transform:scale({k:.6f})!important;
  transform-origin:top left!important;left:0!important;top:0!important;
  right:auto!important;bottom:auto!important;direction:{dirn}!important}}
.sheet > .hand > .frame > img{{width:100%;height:100%;display:block}}
.sheet > .hand > .hsrc{{width:{sw}mm;height:7.5mm;font-size:8pt;line-height:1.3;color:#333;
  margin-top:1.5mm;overflow:hidden;flex:none;text-align:start}}
.sheet > .hand > .hsrc b{{font-weight:600}}
.sheet > .hand > .lines{{width:{sw}mm;flex:1;display:flex;flex-direction:column;
  justify-content:space-evenly;min-height:0}}
.sheet > .hand > .lines i{{display:block;border-bottom:0.25mm solid #c8c8c8}}
"""
    labels = text_labels(data)
    parts = []
    for start in range(0, len(items), 2):
        cells = []
        for k_index in range(start, min(start + 2, len(items))):
            item = items[k_index]
            if k_index in bad:
                frame = (f'<img alt="{slide_alt(item)}" '
                         f'src="data:image/png;base64,{b64_png(item["png"])}">')
            else:
                frame = item["html"]
            source = html.escape(item['source'])
            source_label = html.escape(labels['source'])
            source_html = f'<b>{source_label}:</b> {source}' if source else ''
            cells.append(
                '<div class="hand">'
                f'<div class="frame">{frame}</div>'
                f'<div class="hsrc">{source_html}</div>'
                '<div class="lines"><i></i><i></i><i></i></div>'
                '</div>'
            )
        parts.append(f'<section class="sheet">{"".join(cells)}</section>')
    return html_document(data, f'{data["title"]} - handout', ''.join(parts), css)


NOTES_COL_MM = 120.0
NOTES_GAP_MM = 6.0
NOTES_PAD_MM = 10.0
NOTES_HEAD_MM = 8.0
NOTES_VGAP_MM = 3.0
NOTES_HEADING_MM = 7.0


def notes_layout(paper):
    pw, ph = NOTES_PAPERS[paper]
    sw = pw - 2 * NOTES_PAD_MM - NOTES_COL_MM - NOTES_GAP_MM
    body_h = ph - 2 * NOTES_PAD_MM - NOTES_HEAD_MM - NOTES_VGAP_MM
    return {'pw': pw, 'ph': ph, 'sw': sw, 'sh': sw * 9 / 16,
            'body_h': body_h, 'p_h': body_h - NOTES_HEADING_MM}


async def paginate_notes(browser, data, items, paper):
    """Split each slide's notes into page-sized chunks measured in Chromium."""
    layout = notes_layout(paper)
    dirn = deck_dir(data)
    css = (f"width:{NOTES_COL_MM}mm;height:{layout['p_h']:.3f}mm;"
           f"font:14pt/1.32 system-ui,sans-serif;white-space:pre-wrap;overflow:hidden;"
           f"margin:0;padding:0;box-sizing:border-box;direction:{dirn}")
    html = ('<!DOCTYPE html><html><head><meta charset="utf-8"></head><body '
            'style="margin:0"><div id="probe" style="' + css + '"></div></body></html>')
    context = await browser.new_context(viewport={'width': 800, 'height': 1200})
    try:
        page = await context.new_page()
        await page.set_content(html)
        script = r"""text => {
          const box = document.getElementById('probe');
          const words = String(text || '').trim().split(/\s+/).filter(Boolean);
          if (!words.length) return [''];
          const fits = (a, b) => {
            box.textContent = words.slice(a, b).join(' ');
            return box.scrollHeight <= box.clientHeight + 0.5;
          };
          const out = [];
          let i = 0;
          while (i < words.length) {
            let lo = i + 1, hi = words.length, best = i;
            while (lo <= hi) {
              const mid = (lo + hi) >> 1;
              if (fits(i, mid)) { best = mid; lo = mid + 1; } else hi = mid - 1;
            }
            if (best <= i) best = i + 1;
            out.push(words.slice(i, best).join(' '));
            i = best;
          }
          box.textContent = '';
          return out;
        }"""
        return [await page.evaluate(script, item.get('notes') or '') for item in items]
    finally:
        await context.close()

def notes_sheet(data, items, bad, paper, chunks=None):
    """Return the HTML for landscape pages with the notes beside each slide."""
    layout = notes_layout(paper)
    pw, ph, sw = layout['pw'], layout['ph'], layout['sw']
    sh, body_h, p_h = layout['sh'], layout['body_h'], layout['p_h']
    k = (sw * 96 / 25.4) / 1920.0
    dirn = deck_dir(data)
    labels = text_labels(data)
    chunks = chunks or [[item.get('notes') or ''] for item in items]
    css = BASE_PRINT_CSS + f"""
@page{{size:{pw}mm {ph}mm;margin:0}}
.sheet{{width:{pw}mm;height:{ph}mm;padding:{NOTES_PAD_MM}mm;box-sizing:border-box;background:#fff;
  color:#111;display:flex;flex-direction:column;gap:{NOTES_VGAP_MM}mm;break-after:page;
  overflow:hidden;font-family:system-ui,sans-serif;direction:{dirn}}}
.sheet:last-child{{break-after:auto}}
.sheet > .nhead{{height:{NOTES_HEAD_MM}mm;display:flex;justify-content:space-between;align-items:center;
  border-bottom:0.4mm solid #222;box-sizing:border-box;font-size:11pt;flex:none}}
.sheet > .nhead b{{font-size:12pt}}
.sheet > .nbody{{height:{body_h:.3f}mm;display:flex;gap:{NOTES_GAP_MM}mm;align-items:flex-start;
  flex:none}}
.sheet > .nbody > .nleft{{width:{sw:.3f}mm;flex:none;display:flex;flex-direction:column}}
.sheet > .nbody > .nleft > .frame{{width:{sw:.3f}mm;height:{sh:.3f}mm;position:relative;
  overflow:hidden;contain:strict;flex:none}}
.sheet > .nbody > .nleft > .frame .slide{{position:absolute!important;inset:auto!important;
  width:1920px!important;height:1080px!important;
  transform:scale({k:.6f})!important;transform-origin:top left!important;left:0!important;
  top:0!important;right:auto!important;bottom:auto!important;direction:{dirn}!important}}
.sheet > .nbody > .nleft > .frame > img{{width:100%;height:100%;display:block}}
.sheet > .nbody > .nleft > .hsrc{{width:{sw:.3f}mm;font-size:8pt;line-height:1.3;color:#333;
  margin-top:2mm;overflow:hidden;max-height:9mm;text-align:start}}
.sheet > .nbody > .notes{{width:{NOTES_COL_MM}mm;flex:none;display:flex;flex-direction:column}}
.sheet > .nbody > .notes h2{{height:5mm;line-height:5mm;font-size:10pt;text-transform:uppercase;
  letter-spacing:.04em;color:#555;margin:0 0 2mm}}
.sheet > .nbody > .notes p{{margin:0;height:{p_h:.3f}mm;font-size:14pt;line-height:1.32;
  white-space:pre-wrap;overflow:hidden}}
"""
    parts = []
    for ci, item in enumerate(items):
        if ci in bad:
            frame = (f'<img alt="{slide_alt(item)}" '
                     f'src="data:image/png;base64,{b64_png(item["png"])}">')
        else:
            frame = item["html"]
        source = html.escape(item['source'])
        source_label = html.escape(labels['source'])
        source_html = f'<b>{source_label}:</b> {source}' if source else ''
        num = item.get('number') or (item['i'] + 1)
        header = html.escape(slide_label(data, num, item['kind'] == 'before'))
        speaker_label = html.escape(labels['speaker_notes'])
        notes_label = html.escape(labels['notes'])
        for chunk in chunks[ci]:
            notes = html.escape(chunk)
            parts.append(
                '<section class="sheet">'
                f'<header class="nhead"><b>{speaker_label}</b><span>{header}</span></header>'
                '<div class="nbody">'
                '<div class="nleft">'
                f'<div class="frame">{frame}</div>'
                f'<div class="hsrc">{source_html}</div>'
                '</div>'
                f'<aside class="notes"><h2>{notes_label}</h2><p>{notes}</p></aside>'
                '</div></section>'
            )
    return html_document(data, f'{data["title"]} - {labels["speaker_notes"]}',
                         ''.join(parts), css)

def to_image(value):
    from PIL import Image
    if isinstance(value, Image.Image):
        return value.convert('RGB')
    if isinstance(value, (bytes, bytearray)):
        return Image.open(io.BytesIO(value)).convert('RGB')
    return Image.open(value).convert('RGB')


def diff_images(a, b):
    """Return (share of changed pixels, mean difference) between two pictures."""
    from PIL import Image, ImageChops
    a = to_image(a).resize((480, 270), Image.BILINEAR)
    b = to_image(b).resize((480, 270), Image.BILINEAR)
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    big = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = big.histogram()
    total = big.size[0] * big.size[1]
    changed = sum(hist[33:]) / total
    mean = sum(i * n for i, n in enumerate(hist)) / total
    return changed, mean


def diff_score(png_a, page_path):
    return diff_images(png_a, page_path)


CHECK_GRID = (12, 7)
CHECK_BLUR = 0.0025
CHECK_LIMIT = 14.0


def block_diffs(png_a, page_path):
    """Compare at frame size in softened blocks, not single pixels."""
    from PIL import Image, ImageFilter
    ref = to_image(png_a)
    page = to_image(page_path)
    w, h = page.size
    ref = ref.resize((w, h), Image.LANCZOS)
    radius = max(0.8, w * CHECK_BLUR)
    a = ref.convert('L').filter(ImageFilter.GaussianBlur(radius))
    b = page.convert('L').filter(ImageFilter.GaussianBlur(radius))
    a = a.resize(CHECK_GRID, Image.BOX)
    b = b.resize(CHECK_GRID, Image.BOX)
    return [abs(x - y) for x, y in zip(a.tobytes(), b.tobytes())]


def page_matches(png_a, page_path):
    changed, mean = diff_images(png_a, page_path)
    return changed <= 0.04 and mean <= 8.0


def page_matches_final(png_a, page_path):
    return max(block_diffs(png_a, page_path)) <= CHECK_LIMIT


def page_checks(png_a, page_path):
    """Return (loose, strict) match results using the reference picture once."""
    from PIL import Image, ImageChops, ImageFilter
    ref = to_image(png_a)
    page = to_image(page_path)
    a = ref.resize((480, 270), Image.BILINEAR)
    b = page.resize((480, 270), Image.BILINEAR)
    diff = ImageChops.difference(a, b)
    r, g, bl = diff.split()
    big = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    hist = big.histogram()
    total = big.size[0] * big.size[1]
    changed = sum(hist[33:]) / total
    mean = sum(i * n for i, n in enumerate(hist)) / total
    loose = changed <= 0.04 and mean <= 8.0
    w, h = page.size
    if ref.size != (w, h):
        ref = ref.resize((w, h), Image.LANCZOS)
    radius = max(0.8, w * CHECK_BLUR)
    ga = ref.convert('L').filter(ImageFilter.GaussianBlur(radius))
    gb = page.convert('L').filter(ImageFilter.GaussianBlur(radius))
    ga = ga.resize(CHECK_GRID, Image.BOX)
    gb = gb.resize(CHECK_GRID, Image.BOX)
    strict = max(abs(x - y) for x, y in zip(ga.tobytes(), gb.tobytes())) <= CHECK_LIMIT
    return loose, strict


def check_slide_pages(items, pages):
    """Return (loose bad indexes, strict bad indexes) for slide page pictures."""
    from concurrent.futures import ThreadPoolExecutor
    def one(pair):
        k, page = pair
        return k, page_checks(items[k]['png'], page)
    pairs = list(enumerate(pages))
    workers = min(4, max(1, len(pairs) // 8))
    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(one, pairs))
    else:
        results = [one(pair) for pair in pairs]
    loose = {k for k, (ok, _) in results if not ok}
    strict = {k for k, (_, ok) in results if not ok}
    return loose, strict


def rasterizer():
    return shutil.which('pdftoppm') or shutil.which('pdftocairo')


def pdf_page_count(pdf_path):
    tool = shutil.which('pdfinfo')
    if not tool:
        return 0
    try:
        result = subprocess.run([tool, str(pdf_path)], capture_output=True, text=True,
                                timeout=30)
    except (OSError, subprocess.SubprocessError):
        return 0
    match = re.search(r'^Pages:\s+(\d+)', result.stdout, re.M)
    return int(match.group(1)) if result.returncode == 0 and match else 0


def rasterize_pdf(tool, pdf_path, tmp, dpi=96):
    """Rasterize every PDF page into small PNG files and return them in order."""
    stem = Path(tool).name
    folder = tmp / f'raster-{len(list(tmp.glob("raster-*")))}'
    folder.mkdir()
    prefix = folder / 'page'

    def run(first=None, last=None):
        cmd = [tool, '-png', '-r', str(dpi)]
        if first is not None:
            cmd += ['-f', str(first), '-l', str(last)]
        cmd += [str(pdf_path), str(prefix)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise KitError(f'Could not read the PDF pages back with {stem}',
                           hint=(result.stderr or result.stdout).strip()[:200])

    count = pdf_page_count(pdf_path)
    workers = min(4, count // 8) if count else 1
    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        size = (count + workers - 1) // workers
        ranges = [(first, min(count, first + size - 1))
                  for first in range(1, count + 1, size)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda pair: run(*pair), ranges))
    else:
        run()
    files = sorted(folder.glob('page-*.png'),
                   key=lambda p: int(re.findall(r'\d+', p.stem)[-1]))
    return files


async def compare_pdf_pages(browser, pdf_path, doc_html, items, tmp, pages=None):
    """Compare every PDF page with the picture of its slide; return the bad indexes."""
    tool = rasterizer()
    if pages is None and tool:
        try:
            pages = rasterize_pdf(tool, pdf_path, tmp, dpi=144)
        except KitError:
            pages = []
    if pages and len(pages) == len(items):
        return {k for k, item in enumerate(items)
                if not page_matches(item['png'], pages[k])}
    # No PDF reader on this machine: compare the print rendering in Chromium instead.
    src = tmp / 'compare.html'
    src.write_text(doc_html, encoding='utf-8')
    context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
    try:
        page = await context.new_page()
        await page.goto(src.resolve().as_uri())
        await page.evaluate('document.fonts.ready.then(() => true)')
        await page.emulate_media(media='print')
        bad = set()
        for k, item in enumerate(items):
            shot = await page.locator('.page').nth(k).screenshot()
            if not page_matches(item['png'], io.BytesIO(shot)):
                bad.add(k)
        return bad
    finally:
        await context.close()


def fallback_message(items, bad):
    names = []
    for k in sorted(bad):
        name = item_name(items[k])
        if name not in names:
            names.append(name)
    return ('Print did not match the picture for: ' + ', '.join(names)
            + '. Those pages are pictures in the PDF, so their text cannot be selected or copied.')


async def sheet_frames(browser, doc_html, tmp):
    """Return the slide frame boxes as fractions of each sheet page."""
    src = tmp / 'frames.html'
    src.write_text(doc_html, encoding='utf-8')
    context = await browser.new_context(viewport={'width': 1600, 'height': 1200})
    try:
        page = await context.new_page()
        await page.goto(src.resolve().as_uri())
        await page.evaluate('document.fonts.ready.then(() => true)')
        await page.emulate_media(media='print')
        return await page.evaluate("""() => [...document.querySelectorAll('.sheet')].map(sheet => {
          const sr = sheet.getBoundingClientRect();
          const frames = sheet.querySelectorAll(
            ':scope > .hand > .frame, :scope > .nbody > .nleft > .frame');
          return [...frames].map(frame => {
            const r = frame.getBoundingClientRect();
            return [(r.left - sr.left) / sr.width, (r.top - sr.top) / sr.height,
                    r.width / sr.width, r.height / sr.height];
          });
        })""")
    finally:
        await context.close()


async def verify_final(browser, pdf_path, doc_html, items, mode, tmp, page_items=None):
    """Compare every finished PDF page with its slide picture; return bad names."""
    tool = rasterizer()
    if mode == 'slides':
        if tool:
            try:
                pages = rasterize_pdf(tool, pdf_path, tmp, dpi=144)
            except KitError:
                pages = []
            if len(pages) != len(items):
                return unique_names(items)
            return [item_name(item) for item, page in zip(items, pages)
                    if not page_matches_final(item['png'], page)]
        src = tmp / 'final.html'
        src.write_text(doc_html, encoding='utf-8')
        context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
        try:
            page = await context.new_page()
            await page.goto(src.resolve().as_uri())
            await page.evaluate('document.fonts.ready.then(() => true)')
            await page.emulate_media(media='print')
            bad = []
            for k, item in enumerate(items):
                shot = await page.locator('.page').nth(k).screenshot()
                if not page_matches_final(item['png'], shot):
                    bad.append(item_name(item))
            return bad
        finally:
            await context.close()
    frames = await sheet_frames(browser, doc_html, tmp)
    flat = [box for sheet in frames for box in sheet]
    if page_items is None:
        page_items = list(range(len(items)))
    if len(flat) != len(page_items):
        return unique_names(items)
    if tool:
        try:
            pages = rasterize_pdf(tool, pdf_path, tmp, dpi=144)
        except KitError:
            pages = []
        if len(pages) != len(frames):
            return unique_names(items)
        from PIL import Image
        bad = []
        at = 0
        for page_path, boxes in zip(pages, frames):
            image = Image.open(page_path).convert('RGB')
            width, height = image.size
            for box in boxes:
                item = items[page_items[at]]
                at += 1
                crop = image.crop((
                    max(0, round(box[0] * width)), max(0, round(box[1] * height)),
                    min(width, round((box[0] + box[2]) * width)),
                    min(height, round((box[1] + box[3]) * height))))
                if not page_matches_final(item['png'], crop):
                    bad.append(item_name(item))
        return list(dict.fromkeys(bad))
    src = tmp / 'final.html'
    src.write_text(doc_html, encoding='utf-8')
    context = await browser.new_context(viewport={'width': 1600, 'height': 1200})
    try:
        page = await context.new_page()
        await page.goto(src.resolve().as_uri())
        await page.evaluate('document.fonts.ready.then(() => true)')
        await page.emulate_media(media='print')
        bad = []
        for k, item_index in enumerate(page_items):
            item = items[item_index]
            shot = await page.locator(
                '.sheet > .hand > .frame, .sheet > .nbody > .nleft > .frame'
            ).nth(k).screenshot()
            if not page_matches_final(item['png'], shot):
                bad.append(item_name(item))
        return list(dict.fromkeys(bad))
    finally:
        await context.close()


def discard_pdf(path):
    try:
        path.unlink()
    except FileNotFoundError:
        pass


async def make_pdf(data, deck_path, mode, paper, want_before):
    """Make the slide PDF, handout or notes PDF; return (path, warnings)."""
    out_dir = deck_path.parent
    stem = deck_path.stem
    items = data['items']
    warnings = []
    with tempfile.TemporaryDirectory(prefix='slides-kit-export-') as tmp_name:
        tmp = Path(tmp_name)
        async with open_browser() as browser:
            tool = rasterizer()
            test_html = slide_document(data, items, set())
            test_pdf = tmp / 'test.pdf'
            await render_pdf(browser, test_html, test_pdf, **SLIDE_PDF, tmp=tmp)
            pages = None
            if tool:
                try:
                    pages = rasterize_pdf(tool, test_pdf, tmp, dpi=144)
                except KitError:
                    pages = []
            if mode == 'slides' and pages and len(pages) == len(items):
                loose_bad, strict_bad = check_slide_pages(items, pages)
                out = out_dir / f'{stem}.pdf'
                if not loose_bad:
                    if strict_bad:
                        discard_pdf(out)
                        raise PrintMismatch([item_name(items[k]) for k in sorted(strict_bad)])
                    shutil.copyfile(test_pdf, out)
                    return out, warnings
                warnings.append(fallback_message(items, loose_bad))
                final_doc = slide_document(data, items, loose_bad)
                final_pdf = tmp / 'final.pdf'
                await render_pdf(browser, final_doc, final_pdf, **SLIDE_PDF, tmp=tmp)
                still_bad = await verify_final(browser, final_pdf, final_doc, items,
                                               mode, tmp)
                if still_bad:
                    discard_pdf(out)
                    raise PrintMismatch(still_bad)
                shutil.copyfile(final_pdf, out)
                return out, warnings
            bad = await compare_pdf_pages(browser, test_pdf, test_html, items, tmp, pages=pages)
            if bad:
                warnings.append(fallback_message(items, bad))
            final_pdf = tmp / 'final.pdf'
            page_items = None
            if mode == 'slides':
                out = out_dir / f'{stem}.pdf'
                if bad:
                    final_doc = slide_document(data, items, bad)
                    await render_pdf(browser, final_doc, final_pdf, **SLIDE_PDF, tmp=tmp)
                else:
                    final_doc = test_html
                    final_pdf = test_pdf
            elif mode == 'handout':
                out = out_dir / f'{stem}-handout.pdf'
                pw, ph = PAPERS[paper]
                final_doc = page_sheet(data, items, bad, paper)
                await render_pdf(browser, final_doc, final_pdf,
                                 width=f'{pw}mm', height=f'{ph}mm', scale=1, tmp=tmp)
            else:
                out = out_dir / f'{stem}-notes.pdf'
                pw, ph = NOTES_PAPERS[paper]
                chunks = await paginate_notes(browser, data, items, paper)
                final_doc = notes_sheet(data, items, bad, paper, chunks)
                page_items = [ci for ci, parts in enumerate(chunks) for _ in parts]
                await render_pdf(browser, final_doc, final_pdf,
                                 width=f'{pw}mm', height=f'{ph}mm', scale=1, tmp=tmp)
            still_bad = await verify_final(browser, final_pdf, final_doc, items, mode, tmp,
                                           page_items=page_items)
            if still_bad:
                discard_pdf(out)
                raise PrintMismatch(still_bad)
            shutil.copyfile(final_pdf, out)
    return out, warnings

def write_pngs(data, deck_path):
    """Write one picture per slide into <name>-pictures/ and clear old kit pictures."""
    folder = deck_path.parent / f'{deck_path.stem}-pictures'
    folder.mkdir(parents=True, exist_ok=True)
    expected = set()
    for item in data['items']:
        name = f'{item["i"] + 1:02d}-{safe_id(item["id"])}'
        if item['kind'] == 'before':
            name += '-before'
        name += '.png'
        expected.add(name)
        (folder / name).write_bytes(item['png'])
    for old in folder.iterdir():
        if old.is_file() and PICTURE.match(old.name) and old.name not in expected:
            old.unlink()
    return folder


def resolve_rel(rels_name, target):
    base = posixpath.dirname(posixpath.dirname(rels_name))
    full = posixpath.normpath(posixpath.join(base, target))
    return full.lstrip('/')


def check_relationships(parts):
    """Every relationship must point at a part that is in the package."""
    ns = '{http://schemas.openxmlformats.org/package/2006/relationships}'
    for name, raw in parts.items():
        if not name.endswith('.rels'):
            continue
        root = ET.fromstring(raw)
        seen = set()
        for rel in root.findall(ns + 'Relationship'):
            rid = rel.get('Id')
            if not rid or rid in seen:
                raise KitError(f'PowerPoint file has a bad relationship in {name}')
            seen.add(rid)
            if rel.get('TargetMode') == 'External':
                continue
            target = resolve_rel(name, rel.get('Target', ''))
            if target not in parts:
                raise KitError(f'PowerPoint relationship {rid} in {name} points at missing {target}')


def check_references(parts):
    """Every r:id, r:embed and r:link attribute must name a relationship in its part."""
    r_ns = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
    rel_ns = '{http://schemas.openxmlformats.org/package/2006/relationships}'
    for name, raw in parts.items():
        if not name.endswith('.xml') or name == '[Content_Types].xml' or name.startswith('docProps/'):
            continue
        root = ET.fromstring(raw)
        used = [value for el in root.iter() for key, value in el.attrib.items()
                if key.startswith(r_ns)]
        if not used:
            continue
        folder = posixpath.dirname(name)
        rels_name = posixpath.join(folder, '_rels', posixpath.basename(name) + '.rels')
        if rels_name not in parts:
            raise KitError(f'PowerPoint part {name} uses a relationship but has no {rels_name}')
        known = {rel.get('Id') for rel in ET.fromstring(parts[rels_name]).findall(
            rel_ns + 'Relationship')}
        for rid in used:
            if rid not in known:
                raise KitError(f'PowerPoint part {name} refers to missing relationship {rid}')


def check_content_types(parts):
    """Every part must have a content type and no entry may point at a missing part."""
    ns = '{http://schemas.openxmlformats.org/package/2006/content-types}'
    root = ET.fromstring(parts['[Content_Types].xml'])
    defaults = {el.get('Extension', '').lower(): el.get('ContentType')
                for el in root.findall(ns + 'Default')}
    overrides = {el.get('PartName', '').lstrip('/'): el.get('ContentType')
                 for el in root.findall(ns + 'Override')}
    for part in overrides:
        if part not in parts:
            raise KitError(f'PowerPoint content types name missing part /{part}')
    for name in parts:
        if name == '[Content_Types].xml':
            continue
        ext = name.rsplit('.', 1)[-1].lower()
        if name not in overrides and ext not in defaults:
            raise KitError(f'PowerPoint content types miss {name}')


def check_pptx(path, data):
    """Check the PowerPoint package and XML against what PowerPoint needs."""
    forbidden = ('python-pptx', 'steve canny', 'microsoft macintosh powerpoint',
                 'printersettings', '2013-01-27')
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise KitError(f'PowerPoint file is not a zip: {path}') from None
    with z:
        if z.testzip():
            raise KitError(f'PowerPoint file has a broken zip entry: {path}')
        parts = {name: z.read(name) for name in z.namelist()}
    if 'docProps/thumbnail.jpeg' in parts or any(n.startswith('ppt/printerSettings/') for n in parts):
        raise KitError('PowerPoint file still has a template thumbnail or printer settings')
    for name, raw in parts.items():
        if name.endswith(('.xml', '.rels')):
            try:
                ET.fromstring(raw)
            except ET.ParseError as error:
                raise KitError(f'PowerPoint XML is not well formed in {name}: {error}') from None
            if name.startswith(('ppt/slides/', 'ppt/notesSlides/')):
                continue
            low = raw.decode('utf-8', 'ignore').lower()
            for word in forbidden:
                if word in low:
                    raise KitError(f'PowerPoint file still contains template text "{word}" in {name}')
    for required in ('[Content_Types].xml', '_rels/.rels', 'docProps/core.xml',
                     'docProps/app.xml', 'ppt/presentation.xml', 'ppt/_rels/presentation.xml.rels'):
        if required not in parts:
            raise KitError(f'PowerPoint file is missing {required}')
    check_content_types(parts)
    check_relationships(parts)
    check_references(parts)
    core = ET.fromstring(parts['docProps/core.xml'])
    dc = '{http://purl.org/dc/elements/1.1/}'
    cp = '{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}'
    if (core.findtext(cp + 'lastModifiedBy') not in (None, '')
            or core.findtext(dc + 'creator') not in (None, '')
            or core.findtext(dc + 'title') != data['title']):
        raise KitError('PowerPoint core properties have the wrong author or title')
    for tag in ('created', 'modified'):
        value = core.findtext('{http://purl.org/dc/terms/}' + tag)
        if not value or not value.startswith(str(datetime.now(timezone.utc).year)):
            raise KitError(f'PowerPoint core property {tag} is not a present date')
    pres = ET.fromstring(parts['ppt/presentation.xml'])
    p_ns = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
    size = pres.find(p_ns + 'sldSz')
    if size is None or size.get('cx') != '12192000' or size.get('cy') != '6858000':
        raise KitError('PowerPoint slide size is not 16:9')
    app = ET.fromstring(parts['docProps/app.xml'])
    e_ns = '{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}'
    slides_n = sum(1 for n in parts if re.fullmatch(r'ppt/slides/slide\d+\.xml', n))
    notes_n = sum(1 for n in parts if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml', n))
    if slides_n != len(data['items']) or app.findtext(e_ns + 'Slides') != str(slides_n):
        raise KitError('PowerPoint slide count does not match the deck')
    if app.findtext(e_ns + 'Notes') != str(notes_n):
        raise KitError('PowerPoint notes count does not match the notes slides')
    if app.findtext(e_ns + 'PresentationFormat') != 'Widescreen':
        raise KitError('PowerPoint application properties do not name a widescreen show')
    for n in range(slides_n):
        slide = ET.fromstring(parts[f'ppt/slides/slide{n + 1}.xml'])
        descrs = slide.findall('.//' + p_ns + 'pic/' + p_ns + 'nvPicPr/' + p_ns + 'cNvPr')
        if not descrs or any(not el.get('descr', '').strip() for el in descrs):
            raise KitError(f'PowerPoint slide {n + 1} has no text description for screen readers')
    return True


def add_core_properties(pr, data, now):
    cp = pr.core_properties
    cp.author = ''
    cp.last_modified_by = ''
    cp.title = data['title']
    cp.subject = ''
    cp.comments = ''
    cp.keywords = ''
    cp.category = ''
    cp.revision = 1
    cp.created = now.replace(tzinfo=None)
    cp.modified = now.replace(tzinfo=None)


def xml_text(root):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            + ET.tostring(root, encoding='unicode'))


def rewrite_package(tmp_pptx, out_path, data, now):
    """Remove template traces and rewrite core, application and relationship XML."""
    removed = {'docProps/thumbnail.jpeg', 'ppt/printerSettings/printerSettings1.bin'}
    with zipfile.ZipFile(tmp_pptx) as z:
        parts = {n: z.read(n) for n in z.namelist()
                 if n not in removed and not n.startswith('ppt/printerSettings/')}
    rel_ns = 'http://schemas.openxmlformats.org/package/2006/relationships'
    ET.register_namespace('', rel_ns)
    for name in list(parts):
        if not name.endswith('.rels'):
            continue
        root = ET.fromstring(parts[name])
        for rel in list(root):
            kind = rel.get('Type', '')
            target = rel.get('Target', '')
            if (kind.endswith('/thumbnail') or kind.endswith('/printerSettings')
                    or resolve_rel(name, target) in removed):
                root.remove(rel)
        parts[name] = xml_text(root).encode('utf-8')
    ct_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    ET.register_namespace('', ct_ns)
    ct = ET.fromstring(parts['[Content_Types].xml'])
    extensions = {n.rsplit('.', 1)[-1].lower() for n in parts if '.' in n}
    for child in list(ct):
        tag = child.tag.split('}')[-1]
        if tag == 'Default' and child.get('Extension', '').lower() not in extensions:
            ct.remove(child)
        elif tag == 'Override' and child.get('PartName', '').lstrip('/') not in parts:
            ct.remove(child)
    parts['[Content_Types].xml'] = xml_text(ct).encode('utf-8')
    stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    parts['docProps/core.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{escape(data["title"])}</dc:title><dc:subject></dc:subject><dc:creator></dc:creator>'
        '<cp:keywords></cp:keywords><dc:description></dc:description><cp:lastModifiedBy></cp:lastModifiedBy>'
        '<cp:revision>1</cp:revision>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{stamp}</dcterms:modified>'
        '<cp:category></cp:category></cp:coreProperties>'
    ).encode('utf-8')
    slides_n = len(data['items'])
    notes_n = sum(1 for n in parts if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml', n))
    titles = []
    for item in data['items']:
        title = item.get('label') or item['id'] or 'Slide'
        titles.append(f'<vt:lpstr>{escape(title)}</vt:lpstr>')
    parts['docProps/app.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<TotalTime>0</TotalTime><Words>0</Words><Application>slides-kit</Application>'
        '<PresentationFormat>Widescreen</PresentationFormat><Paragraphs>0</Paragraphs>'
        f'<Slides>{slides_n}</Slides><Notes>{notes_n}</Notes><HiddenSlides>0</HiddenSlides>'
        '<MMClips>0</MMClips><ScaleCrop>false</ScaleCrop>'
        '<HeadingPairs><vt:vector size="4" baseType="variant">'
        '<vt:variant><vt:lpstr>Theme</vt:lpstr></vt:variant><vt:variant><vt:i4>1</vt:i4></vt:variant>'
        '<vt:variant><vt:lpstr>Slide Titles</vt:lpstr></vt:variant>'
        f'<vt:variant><vt:i4>{slides_n}</vt:i4></vt:variant></vt:vector></HeadingPairs>'
        f'<TitlesOfParts><vt:vector size="{slides_n + 1}" baseType="lpstr">'
        '<vt:lpstr>Office Theme</vt:lpstr>' + ''.join(titles) +
        '</vt:vector></TitlesOfParts>'
        '<Manager></Manager><Company></Company><LinksUpToDate>false</LinksUpToDate>'
        '<SharedDoc>false</SharedDoc><HyperlinkBase></HyperlinkBase>'
        '<HyperlinksChanged>false</HyperlinksChanged>'
        f'<AppVersion>{escape(VERSION)}</AppVersion></Properties>'
    ).encode('utf-8')
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(parts):
            z.writestr(name, parts[name])


def write_pptx(data, path):
    """Write pictures with notes and features for screen readers, then clean it up."""
    from pptx import Presentation
    from pptx.util import Emu
    pr = Presentation()
    pr.slide_width, pr.slide_height = Emu(12192000), Emu(6858000)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for item in data['items']:
        slide = pr.slides.add_slide(pr.slide_layouts[6])
        pic = slide.shapes.add_picture(io.BytesIO(item['png']), 0, 0,
                                       pr.slide_width, pr.slide_height)
        desc = item['desc'] or item['label'] or item['id'] or page_label(item)
        c_nv_pr = pic._element.nvPicPr.cNvPr
        c_nv_pr.set('descr', desc)
        pic.name = page_label(item)
        slide.notes_slide.notes_text_frame.text = item['notes'] or ''
    add_core_properties(pr, data, now)
    with tempfile.TemporaryDirectory(prefix='slides-kit-pptx-') as tmp_name:
        tmp = Path(tmp_name) / 'base.pptx'
        pr.save(tmp)
        rewrite_package(tmp, path, data, now)
    check_pptx(path, data)


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck')
    a.add_argument('--pdf', action='store_true', help='slide PDF, one page for each slide')
    a.add_argument('--pptx', action='store_true', help='PowerPoint pictures with notes')
    a.add_argument('--png', action='store_true', help='one picture for each slide')
    a.add_argument('--handout', action='store_true',
                   help='PDF with two slides per page, visible sources and writing space')
    a.add_argument('--notes', action='store_true',
                   help='PDF with the speaker notes beside each slide (contains notes)')
    a.add_argument('--paper', choices=('a4', 'letter'), default='a4',
                   help='paper size for --handout and --notes (default: a4)')
    a.add_argument('--backup', action='store_true',
                   help='include backup slides (left out by default)')
    a.add_argument('--before', action='store_true',
                   help='also export the state before the answer on question slides')
    args = a.parse_args()
    if args.handout and args.notes:
        raise KitError('Choose either --handout or --notes, not both.')
    if (args.handout or args.notes) and (args.pptx or args.png):
        raise KitError('Use --handout or --notes with --pdf only.')
    want_pdf = args.pdf or args.handout or args.notes
    if not (want_pdf or args.pptx or args.png):
        sys.exit('Choose --pdf, --pptx or --png')
    mode = 'handout' if args.handout else 'notes' if args.notes else 'slides'
    f = need_file(args.deck, 'Deck file')
    require_playwright('Exporting a deck')
    require('PIL.Image', 'Pillow', 'Exporting a deck')
    if args.pptx:
        require('pptx', 'python-pptx', 'Exporting to PowerPoint')
    data = asyncio.run(collect(f, args.backup, args.before))
    if data['backup_count'] and not args.backup:
        n = data['backup_count']
        print(f'{n} backup slide{"s" if n != 1 else ""} left out. Add --backup to include them.')
    if want_pdf:
        try:
            out, warnings = asyncio.run(make_pdf(data, f, mode, args.paper, args.before))
        except PrintMismatch as error:
            print('Final PDF page still differs from the slide picture: '
                  + ', '.join(error.names) + '. No PDF was saved. Fix the print '
                  'difference (check @media print rules in custom.css) and run export again.',
                  file=sys.stderr)
            raise SystemExit(1)
        for warning in warnings:
            print(warning, file=sys.stderr)
        if mode == 'notes':
            print(f'{out} (contains speaker notes)')
        else:
            print(out)
    if args.png:
        folder = write_pngs(data, f)
        print(folder)
    if args.pptx:
        out = f.with_suffix('.pptx')
        write_pptx(data, out)
        print(f'{out} (contains speaker notes)')


if __name__ == '__main__':
    run(main)
