#!/usr/bin/env python3
"""Play a finished deck the way a presenter would and report what breaks.

  python scripts/rehearse.py deck.html              -> readable report, exit 1 on a must
  python scripts/rehearse.py deck.html --json r.json
  python scripts/rehearse.py deck.html --only cover quiz
  python scripts/rehearse.py deck.html --pictures shots/ --json r.json
  python scripts/rehearse.py deck.html --times      -> time for each part

It checks what the audience sees: text, contrast over pictures and bars, charts against
their data, votes, quizzes, sliders, keys, backup, jump, help, presenter, short version,
small projectors, reduced motion, and that the deck works offline without storing data.
"""
import argparse
import asyncio
import base64
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote_to_bytes

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit import measure  # noqa: E402
from kit.browser import open_browser, open_deck, require_playwright, still  # noqa: E402
from kit.errors import KitError, need_file, require, run  # noqa: E402

MEASURE_JS = Path(__file__).with_name('kit').joinpath('measure.js').read_text(encoding='utf-8')
SLIDE_W, SLIDE_H = 1920, 1080


class Findings:
    """Collect findings, keep the place on the slide and save small pictures for musts."""

    def __init__(self, picture_dir=None):
        self.items = []
        self.keys = set()
        self.problem_keys = set()
        self.shots = {}
        self.picture_dir = Path(picture_dir) if picture_dir else None
        self.picture_count = 0
        if self.picture_dir:
            self.picture_dir.mkdir(parents=True, exist_ok=True)

    def add(self, level, where, text, box=None, action=None, image=None, meta=None):
        clean = text.rstrip(' .')
        b = None
        if box:
            x1, y1, x2, y2 = (float(v) for v in box)
            b = (x1, y1, x2, y2)
            place = {'x': round(x1, 1), 'y': round(y1, 1),
                     'w': round(x2 - x1, 1), 'h': round(y2 - y1, 1)}
            clean += f' (at x {round(x1)}-{round(x2)}, y {round(y1)}-{round(y2)})'
        else:
            place = {'x': 0.0, 'y': 0.0, 'w': 1920.0, 'h': 1080.0}
        if action:
            clean += f'; {action}'
        if not clean.endswith(('.', '!', '?')):
            clean += '.'
        key = (where, clean)
        if key in self.keys:
            return None
        self.keys.add(key)
        finding = {'level': level, 'slide': where, 'problem': clean}
        if place:
            finding['place'] = place
        self.items.append(finding)
        if self.picture_dir and level == 'must':
            if image is not None and place:
                self._save_picture(finding, image, meta, place)
            elif image is not None:
                self._save_picture(finding, image, meta, None)
        return finding

    def remember(self, where, image, meta):
        if image is not None:
            self.shots[where] = (image, meta)

    def _crop(self, image, meta, place):
        from PIL import Image
        if meta and meta.get('stage'):
            stage = meta['stage']
            vp = meta.get('viewport') or {'w': image.width, 'h': image.height}
            sx = image.width / float(vp['w'])
            sy = image.height / float(vp['h'])
            scale = stage['scale']
            if place:
                pad = 70
                left = (stage['x'] + (place['x'] - pad) * scale) * sx
                top = (stage['y'] + (place['y'] - pad) * scale) * sy
                right = (stage['x'] + (place['x'] + place['w'] + pad) * scale) * sx
                bottom = (stage['y'] + (place['y'] + place['h'] + pad) * scale) * sy
            else:
                left, top = 0, 0
                right, bottom = image.width, image.height
        elif place:
            left = max(0, place['x'] - 90)
            top = max(0, place['y'] - 70)
            right = min(image.width, place['x'] + place['w'] + 90)
            bottom = min(image.height, place['y'] + place['h'] + 70)
        else:
            left, top, right, bottom = 0, 0, image.width, image.height
        left = max(0, min(image.width - 1, int(left)))
        top = max(0, min(image.height - 1, int(top)))
        right = max(left + 1, min(image.width, int(right)))
        bottom = max(top + 1, min(image.height, int(bottom)))
        crop = image.crop((left, top, right, bottom)).convert('RGB')
        max_w = 640 if place else 480
        if crop.width > max_w:
            ratio = max_w / float(crop.width)
            crop = crop.resize((max_w, max(1, int(crop.height * ratio))), Image.LANCZOS)
        return crop

    def _save_picture(self, finding, image, meta, place):
        try:
            crop = self._crop(image, meta, place)
            self.picture_count += 1
            safe = re.sub(r'[^A-Za-z0-9_-]+', '-', str(finding['slide'])).strip('-') or 'deck'
            path = self.picture_dir / f'{self.picture_count:02d}-{safe}.png'
            crop.save(path, optimize=True)
            finding['picture'] = str(path.resolve())
        except Exception:
            pass

    def finalize_pictures(self):
        if not self.picture_dir:
            return
        fallback = next(iter(self.shots.values()), None)
        for finding in self.items:
            if finding['level'] != 'must' or finding.get('picture'):
                continue
            shot = self.shots.get(finding['slide']) or fallback
            if shot:
                image, meta = shot
                self._save_picture(finding, image, meta, finding.get('place'))
            else:
                self._placeholder(finding)

    def _placeholder(self, finding):
        try:
            from PIL import Image, ImageDraw
            image = Image.new('RGB', (520, 150), '#FAFAF8')
            draw = ImageDraw.Draw(image)
            text = f"[{finding['slide']}] {finding['problem'][:120]}"
            lines = [text[i:i + 72] for i in range(0, len(text), 72)][:3]
            for k, line in enumerate(lines):
                draw.text((14, 16 + k * 22), line, fill='#17181A')
            self.picture_count += 1
            path = self.picture_dir / f'{self.picture_count:02d}-note.png'
            image.save(path, optimize=True)
            finding['picture'] = str(path.resolve())
        except Exception:
            pass

    def collect_problems(self, problems, broken_ids, image=None, meta=None, allowed=None):
        broken = set(broken_ids or [])
        for item in problems or []:
            slide = str(item.get('slide') if item.get('slide') is not None else '-')
            if allowed is not None and not allowed(slide):
                continue
            what = str(item.get('what') or 'slide')
            error = str(item.get('error') or 'unknown error')
            key = (slide, what, error)
            if key in self.problem_keys:
                continue
            self.problem_keys.add(key)
            index = item.get('index')
            if index is not None and int(index) in broken:
                self.add('must', slide,
                         f'Slide "{slide}" shows its plain version because {what} failed: {error}',
                         action=f'fix the {what} or the deck data so the slide draws normally.',
                         image=image, meta=meta)
            else:
                where = slide if slide != '-' else '-'
                self.add('must', where,
                         f'The deck reported a problem in {what}: {error}',
                         action=f'fix the {what} so nothing falls back to a plain slide.',
                         image=image if where != '-' else None, meta=meta)


async def install_measure(page):
    await page.evaluate('(js) => { window.__measure = (new Function("return (" + js + ")"))(); }',
                        MEASURE_JS)


async def eval_measure(page, method, *args):
    payload = ', '.join(json.dumps(a, ensure_ascii=False) for a in args)
    return await page.evaluate(f'window.__measure.{method}({payload})')


async def two_frames(page):
    await page.evaluate('() => new Promise(r => requestAnimationFrame(() => '
                        'requestAnimationFrame(() => r())))')


def _flat_paths(path):
    """Image paths whose picture has few colours (a drawing, not a photograph)."""
    from PIL import Image
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return set()
    match = re.search(r'<script[^>]*\bid=["\']deck-source["\'][^>]*>(.*?)</script>',
                      text, re.S)
    if not match:
        return set()
    try:
        data = json.loads(match.group(1))
    except (ValueError, TypeError):
        return set()
    out = set()
    for asset in data.get('assets') or []:
        if not isinstance(asset, dict):
            continue
        ref, uri = asset.get('path'), asset.get('data')
        if not isinstance(ref, str) or not isinstance(uri, str) or not uri.startswith('data:'):
            continue
        try:
            head, payload = uri.split(',', 1)
            if 'svg' in head.lower():
                continue
            raw = base64.b64decode(payload) if ';base64' in head.lower() \
                else unquote_to_bytes(payload)
            if not raw:
                continue
            with Image.open(io.BytesIO(raw)) as image:
                colours = image.convert('RGB').getcolors(maxcolors=257)
            if colours is not None and len(colours) <= 256:
                out.add(ref)
        except Exception:
            continue
    return out


async def capture_state(page, i, flat=None):
    m = await eval_measure(page, 'slide', i)
    if flat:
        for img in (m.get('misc') or {}).get('imgs') or []:
            if img.get('file') in flat:
                img['flat'] = True
    from PIL import Image
    normal = Image.open(io.BytesIO(await page.screenshot())).convert('RGB')
    await eval_measure(page, 'setTextHidden', True)
    textless = Image.open(io.BytesIO(await page.screenshot())).convert('RGB')
    await eval_measure(page, 'setTextHidden', False)
    masked = None
    try:
        if measure.needs_glyph_mask(m, normal, textless):
            await eval_measure(page, 'setTextMask', True)
            masked = Image.open(io.BytesIO(await page.screenshot())).convert('RGB')
            await eval_measure(page, 'setTextMask', False)
    except Exception:
        masked = None
    return m, normal, textless, masked


def watch(page, sink):
    def on_error(error):
        sink.add('must', '-', f'Script error on the deck: {error}',
                 action='fix the script error in the deck or custom.js.')

    def on_console(message):
        if message.type == 'error':
            sink.add('must', '-', f'Console error on the deck: {message.text}',
                     action='fix the error so the deck runs without console errors.')

    def on_request(request):
        scheme = request.url.split(':', 1)[0].lower()
        if scheme in ('http', 'https', 'ws', 'wss'):
            sink.add('must', '-',
                     f'The file asks the internet for {request.url[:100]}; it has to work offline',
                     action='remove the link or embed the file in the deck folder.')

    page.on('pageerror', on_error)
    page.on('console', on_console)
    page.on('request', on_request)


async def open_page(browser, path, sink, **options):
    """Open a deck page, turning a failed start into a finding instead of a crash."""
    cm = open_deck(path, browser=browser, on_page=lambda p: watch(p, sink), **options)
    try:
        deck = await cm.__aenter__()
    except KitError as error:
        if str(error).startswith(('The deck did not start', 'Could not open the deck')):
            sink.add('must', '-',
                     f'The deck did not open: {error.message}',
                     action='fix the error shown and build the deck again.')
            return None, None
        raise
    try:
        await deck.page.evaluate("""() => document.fonts && document.fonts.ready
          ? document.fonts.ready.then(() => true) : true""")
    except Exception:
        pass
    return deck, cm


async def close_page(deck, cm):
    if cm is not None:
        try:
            await cm.__aexit__(None, None, None)
        except Exception:
            pass


async def problems_now(page, sink, image=None, meta=None, allowed=None):
    try:
        await install_measure(page)
        problems = await eval_measure(page, 'problems')
        broken = await eval_measure(page, 'brokenSlides')
    except Exception:
        return
    sink.collect_problems(problems, broken, image, meta, allowed)


async def storage_now(page, sink):
    try:
        stored = await page.evaluate("""(() => {
          const out = {local: [], session: []};
          try { for (let i = 0; i < localStorage.length; i++)
            out.local.push(localStorage.key(i)); } catch (_) {}
          try { for (let i = 0; i < sessionStorage.length; i++)
            out.session.push(sessionStorage.key(i)); } catch (_) {}
          return out;
        })()""")
    except Exception:
        return
    if stored['local'] or stored['session']:
        parts = []
        if stored['local']:
            parts.append('localStorage: ' + ', '.join(f'"{k}"' for k in stored['local'][:4]))
        if stored['session']:
            parts.append('sessionStorage: ' + ', '.join(f'"{k}"' for k in stored['session'][:4]))
        sink.add('must', '-',
                 f'The deck stores something between runs ({"; ".join(parts)})',
                 action='remove the storage call so every run starts fresh.')


def _safe_num(text):
    s = str(text or '').translate(str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789'))
    s = s.replace('\u066b', '.').replace('\u066c', ',').replace('\u2212', '-')
    match = re.search(r'-?\d[\d.,]*', s)
    if not match:
        return None
    token = match.group(0).replace(',', '')
    try:
        return float(token.rstrip('.'))
    except ValueError:
        return None


_WEIRD_GLYPH_RE = re.compile(
    r'[^\u0000-\u024F\u0250-\u02AF\u0300-\u036F\u0600-\u06FF\u0750-\u077F'
    r'\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\u2000-\u206F\u20A0-\u20CF'
    r'\u2190-\u27BF\uFE00-\uFE0F\uFFFD\s]')


def _box4(box):
    if not box:
        return None
    if isinstance(box, dict):
        x = float(box.get('x') or 0)
        y = float(box.get('y') or 0)
        return (x, y, x + float(box.get('w') or 0), y + float(box.get('h') or 0))
    return tuple(float(v) for v in box[:4])


async def check_foreign_fonts(page, m, add):
    texts = m.get('texts') or []
    if not any(_WEIRD_GLYPH_RE.search(item.get('full') or item.get('t') or '')
               and not item.get('code') for item in texts):
        return
    try:
        suspects = await page.evaluate('window.__measure.fontSuspects()')
    except Exception:
        return
    if not suspects:
        return
    info = {int(item['key']): item for item in suspects}
    client = None
    try:
        client = await page.context.new_cdp_session(page)
        await client.send('DOM.enable')
        await client.send('CSS.enable')
        doc = await client.send('DOM.getDocument', {'depth': 0})
        found = await client.send('DOM.querySelectorAll', {
            'nodeId': doc['root']['nodeId'], 'selector': '[data-fc]'})
        for node in found.get('nodeIds') or []:
            attrs = (await client.send('DOM.getAttributes', {'nodeId': node}))['attributes']
            pairs = dict(zip(attrs[0::2], attrs[1::2]))
            try:
                key = int(pairs.get('data-fc', '-1'))
            except ValueError:
                continue
            fonts = (await client.send('CSS.getPlatformFontsForNode',
                                       {'nodeId': node})).get('fonts') or []
            non = [f for f in fonts if not f.get('isCustomFont')]
            if not non or key not in info:
                continue
            fam = ', '.join(sorted(set(str(f.get('familyName') or '') for f in non)))
            item = info[key]
            add('must', m.get('id') or '-',
                f'"{item.get("text", "")[:60]}" is drawn in a font that is not '
                f'embedded ({fam})', box=_box4(item.get('box')),
                action='embed a font that has these letters, or change the text to letters the deck font has.')
    except Exception:
        pass
    finally:
        if client is not None:
            try:
                await client.detach()
            except Exception:
                pass


async def gate_flags(page, slides):
    try:
        return await page.evaluate(
            '(L) => L.map((s, i) => !!(KIT.parts[i] && KIT.parts[i].gate))', slides)
    except Exception:
        return [False] * len(slides)


async def signature(page):
    return await page.evaluate("""(() => {
      const s = KIT.state(), el = KIT.els[s.i];
      return JSON.stringify([s.i, s.id, s.rev, s.shown, s.all, s.says,
        el ? el.className : '', el ? (el.innerText || '') : '',
        el ? (el.innerHTML || '').length : 0,
        el ? (el.getAttribute('style') || '') : '']);
    })()""")


async def wait_idle(page, fast_clock):
    if fast_clock:
        for step in (8000, 8000, 8000):
            state = await page.evaluate('KIT.state()')
            if not state.get('playing'):
                return True
            await page.clock.run_for(step)
        return not (await page.evaluate('KIT.state()')).get('playing')
    try:
        await page.wait_for_function('!KIT.state().playing', timeout=60000)
        return True
    except Exception:
        return False


async def collect_notes(page, sink):
    try:
        hits = await eval_measure(page, 'notesVisible')
    except Exception:
        return
    for hit in hits or []:
        box = hit.get('box')
        b = None
        if box:
            b = (box['x'], box['y'], box['x'] + box['w'], box['y'] + box['h'])
        sink.add('must', '-',
                 f'Speaker notes appear on the audience screen ({hit.get("kind", "notes")}: '
                 f'"{hit.get("text", "")[:60]}")',
                 box=b, action='remove notes from the deck screen; notes belong only in the '
                 'presenter window.')


async def rehearse(path, only=None, pictures_dir=None, fast_clock=True, part_times=None):
    file = need_file(path, 'Deck file')
    require_playwright('Rehearsing a deck')
    require('PIL.Image', 'Pillow', 'Rehearsing a deck')
    flat_paths = _flat_paths(file)
    sink = Findings(pictures_dir)
    times = part_times if part_times is not None else []
    started = time.monotonic()
    only_ids = None
    if only:
        only_ids = []
        for item in only:
            only_ids.extend(part.strip() for part in str(item).split(',') if part.strip())
        if not only_ids:
            only_ids = None
    selected = None
    info = None
    abort = asyncio.Event()

    async def timed(name, coro):
        t0 = time.monotonic()
        try:
            await coro
        except Exception as error:
            import os, traceback
            detail = str(error).splitlines()[0] if str(error) else type(error).__name__
            if os.environ.get('REHEARSE_DEBUG'):
                traceback.print_exc()
            sink.add('must', '-',
                     f'The {name} check could not finish ({type(error).__name__}: {detail[:120]})',
                     action='fix the deck so the rehearsal can finish this check.')
        finally:
            times.append((name, round(time.monotonic() - t0, 2)))

    async with open_browser() as browser:
        initial, initial_cm = await open_page(browser, file, sink)
        if initial is None:
            await sink.finalize_pictures()
            times.append(('total', round(time.monotonic() - started, 2)))
            return sorted(sink.items, key=lambda f: (
                f['level'] != 'must', f['slide'], f['problem']))
        page = initial.page
        try:
            await install_measure(page)
            info = await eval_measure(page, 'info')
            ids = info['ids']
            main = info['main']
            slides = info['slides']
            facts = info['facts']
            all_ids = list(ids)
            if only_ids:
                missing = [s for s in only_ids if s not in all_ids]
                if missing:
                    raise KitError(
                        'No slide has the id ' + ', '.join(f'"{s}"' for s in missing) + '.',
                        hint='Slide ids are: ' + ', '.join(all_ids))
                selected = set(only_ids)
            main_ids = all_ids[:main]
            selected_indices = [i for i, sid in enumerate(all_ids)
                                if selected is None or sid in selected]
        except Exception:
            await close_page(initial, initial_cm)
            raise

        def allowed(where):
            return selected is None or where == '-' or where in selected

        sem = asyncio.Semaphore(2)

        async def measure_part():
            digit_seen = {}

            async def measure_slides(pg, indices):
                await install_measure(pg)
                for i in indices:
                    w = all_ids[i]
                    has_gate = await pg.evaluate(
                        f'!!(KIT.parts[{i}] && KIT.parts[{i}].gate)')
                    states = []
                    if has_gate:
                        states.append(f'KIT.show({i}); KIT.finish()')
                    states.append(f'KIT.show({i}, {{full: true}})')
                    for js in states:
                        await pg.evaluate(js)
                        await still(pg)
                        m, normal, textless, masked = await capture_state(pg, i, flat_paths)
                        _, meta = m, m
                        sink.remember(w, normal, meta)

                        def state_add(level, where, text, box=None, action=None):
                            if not allowed(where):
                                return None
                            return sink.add(level, where, text, box=box, action=action,
                                            image=normal, meta=meta)
                        measure.analyse(m, normal, textless,
                                        slides[i] if i < len(slides) else {},
                                        facts, state_add, masked=masked)
                        await check_foreign_fonts(pg, m, state_add)
                        for widget in (m.get('misc') or {}).get('widgets') or []:
                            for script in measure._digit_scripts(widget.get('text')):
                                if script not in digit_seen:
                                    digit_seen[script] = (
                                        w, widget.get('what', 'label'),
                                        widget.get('text', ''), widget.get('box'))
                        focusers = await eval_measure(pg, 'focusables', i)
                        if focusers:
                            measure.analyse_focus(focusers, w, textless, m, state_add)
                        await problems_now(pg, sink, normal, meta, allowed)

            if len(selected_indices) >= 4:
                half = len(selected_indices) // 2
                extra_deck, extra_cm = await open_page(browser, file, sink)
                if extra_deck is not None:
                    try:
                        await asyncio.gather(
                            measure_slides(page, selected_indices[:half]),
                            measure_slides(extra_deck.page, selected_indices[half:]))
                    finally:
                        await close_page(extra_deck, extra_cm)
                else:
                    await measure_slides(page, selected_indices)
            else:
                await measure_slides(page, selected_indices)

            small_types = ('table', 'chart', 'explore', 'callouts', 'number')
            small_indices = [i for i in selected_indices
                             if i < len(slides) and slides[i].get('type') in small_types]
            if small_indices:
                await page.evaluate("""() => {
                  if (document.getElementById('__measure-freeze')) return;
                  const s = document.createElement('style');
                  s.id = '__measure-freeze';
                  s.textContent = '#stage *{transition:none!important;animation:none!important}';
                  document.head.append(s);
                }""")
                for width, height in ((1366, 768), (1024, 768)):
                    await page.set_viewport_size({'width': width, 'height': height})
                    await two_frames(page)
                    for i in small_indices:
                        w = all_ids[i]
                        m = await page.evaluate("""(i) => {
                          KIT.show(i, {full: true});
                          return window.__measure.layout(i);
                        }""", i)
                        if not m:
                            continue

                        def layout_add(level, where, text, box=None, action=None,
                                       _w=w, _i=i):
                            if not allowed(where):
                                return None
                            return sink.add(level, where, text, box=box, action=action)
                        measure.analyse(m, None, None,
                                        slides[i] if i < len(slides) else {},
                                        facts, layout_add, layout_only=True)

            await page.set_viewport_size({'width': 1920, 'height': 1080})
            await two_frames(page)
            for width, height in ((1024, 768), (1366, 768), (1280, 720),
                                  (1200, 900), (1600, 1200)):
                await page.set_viewport_size({'width': width, 'height': height})
                await two_frames(page)
                box = await page.evaluate("""(() => {
                  const r = document.getElementById('stage').getBoundingClientRect();
                  return {l: r.left, t: r.top, r: r.right, b: r.bottom,
                    w: r.width, h: r.height};
                })()""")
                bad = (box['l'] < -1 or box['t'] < -1 or box['r'] > width + 1
                       or box['b'] > height + 1)
                ratio = box['h'] / box['w'] if box['w'] else 0
                if bad or abs(ratio - 9 / 16) > .02:
                    sink.add('must', '-',
                             f'The slide does not fit a {width}x{height} window '
                             f'(stage is {box["w"]:.0f}x{box["h"]:.0f} at '
                             f'{box["l"]:.0f},{box["t"]:.0f})',
                             action='keep the whole 16:9 slide scaled inside the '
                             'window at every size.')
            await page.set_viewport_size({'width': 1920, 'height': 1080})
            await two_frames(page)
            if 'arabic-indic' in digit_seen and 'latin' in digit_seen:
                a = digit_seen['arabic-indic']
                l = digit_seen['latin']
                sink.add('must', '-',
                         f'The deck uses both Arabic-Indic and Latin digits in its own labels: '
                         f'Arabic-Indic {a[1]} "{a[2]}" on slide "{a[0]}", Latin {l[1]} '
                         f'"{l[2]}" on slide "{l[0]}"',
                         box=_box4(l[3]),
                         action='use one digit system for every clock, counter, percentage '
                                'and callout number in the deck.')
            await problems_now(page, sink, allowed=allowed)
            await storage_now(page, sink)

        async def calm_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink)
                if deck is None:
                    return
                try:
                    p = deck.page
                    if fast_clock:
                        await p.clock.install()
                    await p.keyboard.press('Home')
                    seen = []
                    presses = 0
                    passed_gate = set()
                    flags = await gate_flags(p, slides)
                    idx_of = {sid: k for k, sid in enumerate(all_ids)}
                    while True:
                        if not await wait_idle(p, fast_clock):
                            s = await p.evaluate('KIT.state()')
                            if allowed(s.get('id')):
                                sink.add('must', s.get('id') or '-',
                                         'The slide animation did not finish by itself',
                                         action='stop the repeating animation or make the '
                                         'part settle so the talk can move on.')
                            break
                        s = await p.evaluate('KIT.state()')
                        sid = s.get('id')
                        if not seen or seen[-1] != sid:
                            seen.append(sid)
                        if allowed(sid) and s.get('shown', 0) < s.get('all', 0):
                            sink.add('must', sid,
                                     f'Only {s.get("shown")} of {s.get("all")} parts appear '
                                     'by themselves',
                                     action='make the remaining parts appear on the press, '
                                     'or mark the part gate: true.')
                        idx = idx_of.get(sid, -1)
                        last_main = sid == (main_ids[-1] if main_ids else None)
                        pending = (idx >= 0 and idx < len(flags) and flags[idx]
                                   and not s.get('rev') and sid not in passed_gate)
                        if last_main and not pending:
                            break
                        before = await signature(p)
                        await p.keyboard.press('Space')
                        presses += 1
                        if not await wait_idle(p, fast_clock):
                            s2 = await p.evaluate('KIT.state()')
                            if allowed(s2.get('id')):
                                sink.add('must', s2.get('id') or '-',
                                         'The slide animation did not finish after a press',
                                         action='make the slide settle so the talk can move on.')
                            break
                        s2 = await p.evaluate('KIT.state()')
                        if s2.get('id') == sid:
                            after = await signature(p)
                            changed = (s2.get('rev') != s.get('rev')
                                       or s2.get('shown') != s.get('shown')
                                       or after != before)
                            if changed:
                                passed_gate.add(sid)
                                continue
                            if last_main and sid in passed_gate:
                                break
                            if allowed(sid):
                                sink.add('must', sid, 'Next does nothing here',
                                         action='make the next press reveal the rest of the '
                                         'slide or go to the next slide.')
                            break
                        if presses > len(main_ids) * 4 + 8:
                            break
                    if seen != main_ids:
                        missing = [x for x in main_ids if x not in seen]
                        extra = [x for x in seen if x not in main_ids]
                        detail = ''
                        if missing:
                            detail += ' missing: ' + ', '.join(missing)
                        if extra:
                            detail += ' extra: ' + ', '.join(extra)
                        if not missing and not extra:
                            detail = ' wrong order'
                        sink.add('must', '-',
                                 'The calm run did not visit every slide in order'
                                 + detail, action='make Space or Enter move through every main '
                                 'slide once, in order.')
                    if main_ids:
                        await p.keyboard.press('Space')
                        if fast_clock:
                            await p.clock.run_for(100)
                        else:
                            await p.wait_for_timeout(30)
                        s2 = await p.evaluate('KIT.state()')
                        if s2.get('id') != main_ids[-1]:
                            sink.add('must', '-',
                                     'Pressing next on the last slide leaves it',
                                     action='keep the last slide on screen at the end of '
                                     'the talk.')
                    await problems_now(p, sink, allowed=allowed)
                finally:
                    await close_page(deck, cm)

        async def nav_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink)
                if deck is None:
                    return
                try:
                    p = deck.page
                    await install_measure(p)
                    main_n = len(main_ids)
                    rtl = bool(info.get('rtl'))
                    back_key = 'ArrowRight' if rtl else 'ArrowLeft'
                    # arrow keys follow the reading direction; PageDown is always next
                    if main_n > 1:
                        next_arrow = 'ArrowLeft' if rtl else 'ArrowRight'
                        back_arrow = 'ArrowRight' if rtl else 'ArrowLeft'
                        await p.evaluate('KIT.show(0, {full: true})')
                        await p.keyboard.press(next_arrow)
                        idx = (await p.evaluate('KIT.state()'))['i']
                        if idx != 1:
                            sink.add('must', '-',
                                     f'{next_arrow} does not move to the next slide in this '
                                     f'{"right-to-left" if rtl else "left-to-right"} deck',
                                     action='swap the left and right arrows in right-to-left '
                                     'decks, and keep PageDown as next.')
                        await p.keyboard.press(back_arrow)
                        if (await p.evaluate('KIT.state()'))['i'] != 0:
                            sink.add('must', '-',
                                     f'{back_arrow} does not go back a slide in this '
                                     f'{"right-to-left" if rtl else "left-to-right"} deck',
                                     action='swap the left and right arrows in right-to-left '
                                     'decks, and keep PageUp as back.')
                        if (await p.evaluate('KIT.state()'))['i'] == 0:
                            await p.evaluate('KIT.show(0, {full: true})')
                            await p.keyboard.press('PageDown')
                            if (await p.evaluate('KIT.state()'))['i'] != 1:
                                sink.add('must', '-',
                                         'PageDown does not go to the next slide',
                                         action='keep PageDown as next in both directions.')
                            await p.keyboard.press('PageUp')
                            if (await p.evaluate('KIT.state()'))['i'] != 0:
                                sink.add('must', '-',
                                         'PageUp does not go back a slide',
                                         action='keep PageUp as back in both directions.')
                    # impatient presses land while things are still moving
                    await p.evaluate('KIT.show(0, {full: true})')
                    fast = []
                    same = 0
                    fast_gate = set()
                    flags = await gate_flags(p, slides)
                    idx_of = {sid: k for k, sid in enumerate(all_ids)}
                    for _ in range(main_n * 6 + 4):
                        s = await p.evaluate('KIT.state()')
                        sid = s.get('id')
                        if not fast or fast[-1] != sid:
                            fast.append(sid)
                        idx = idx_of.get(sid, -1)
                        gate = idx >= 0 and idx < len(flags) and flags[idx]
                        last_main = sid == (main_ids[-1] if main_ids else None)
                        if last_main and not s.get('playing') and (
                                not gate or s.get('rev') or sid in fast_gate):
                            break
                        before = await signature(p)
                        await p.keyboard.press('Space')
                        await p.wait_for_timeout(35)
                        s2 = await p.evaluate('KIT.state()')
                        if s2.get('id') == sid:
                            after = await signature(p)
                            if after != before:
                                fast_gate.add(sid)
                            else:
                                same += 1
                            if last_main and after == before and not s2.get('playing'):
                                break
                            if same > 2:
                                break
                        else:
                            same = 0
                    if fast != main_ids:
                        missing = [x for x in main_ids if x not in fast]
                        extra = [x for x in fast if x not in main_ids]
                        detail = ''
                        if missing:
                            detail += ' missing: ' + ', '.join(missing)
                        if extra:
                            detail += ' extra: ' + ', '.join(extra)
                        if not missing and not extra:
                            detail = ' wrong order or repeats'
                        sink.add('must', '-',
                                 'Fast presses skip or repeat slides' + detail,
                                 action='make a fast press finish the current animation and '
                                 'the next press move to the next slide once.')
                    # back through the talk
                    if main_ids:
                        await p.evaluate('(i) => KIT.show(i, {full: true})', 0)
                        if len(main_ids) > 1:
                            await p.evaluate('(i) => KIT.show(i, {full: true})',
                                             len(main_ids) - 1)
                        await still(p)
                        back = [(await p.evaluate('KIT.state()'))['id']]
                        for _ in range(len(main_ids) * 2 + 4):
                            before = await signature(p)
                            await p.keyboard.press(back_key)
                            s = await p.evaluate('KIT.state()')
                            if s.get('id') == back[-1]:
                                if await signature(p) == before:
                                    break
                                continue
                            back.append(s.get('id'))
                            if s.get('shown', 0) < s.get('all', 0) and allowed(s.get('id')):
                                sink.add('must', s.get('id'),
                                         'Going back shows a half-finished slide',
                                         action='show every part of the slide when going back.')
                        if back != main_ids[::-1]:
                            sink.add('must', '-',
                                     'Going back does not return through every slide',
                                     action=f'make {back_key} go back one slide at a time to '
                                     'the first slide.')
                    # reload keeps the place, then replay finishes with a fast clock
                    if main_ids:
                        mid = len(main_ids) // 2
                        await p.evaluate('(i) => KIT.show(i, {full: true})', mid)
                        await still(p)
                        await p.reload()
                        await p.wait_for_function('document.documentElement.dataset.ready',
                                                  timeout=10000)
                        await install_measure(p)
                        await still(p)
                        s = await p.evaluate('KIT.state()')
                        if s.get('id') != main_ids[mid]:
                            sink.add('must', main_ids[mid],
                                     'Reloading the page loses the place in the talk',
                                     action='keep the current slide id in the address and '
                                     'open that slide after a reload.')
                        await p.clock.install()
                        await p.keyboard.press('r')
                        ok = await wait_idle(p, True)
                        s = await p.evaluate('KIT.state()')
                        if (not ok or s.get('id') != main_ids[mid]
                                or s.get('shown', 0) < s.get('all', 0)):
                            sink.add('must', main_ids[mid], 'Replay does not finish',
                                     action='make R replay the current slide and settle on '
                                     'its last state.')
                    await problems_now(p, sink, allowed=allowed)
                    await storage_now(p, sink)
                finally:
                    await close_page(deck, cm)

        async def live_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink)
                if deck is None:
                    return
                try:
                    p = deck.page
                    await install_measure(p)
                    for i in selected_indices:
                        w = all_ids[i]
                        sdata = slides[i] if i < len(slides) else {}
                        stype = sdata.get('type')
                        if stype not in ('vote', 'explore', 'quiz'):
                            continue
                        broken = await p.evaluate(
                            f'KIT.els[{i}] && KIT.els[{i}].classList.contains("broken")')
                        if broken:
                            continue
                        await p.evaluate(f'KIT.show({i}); KIT.finish()')
                        await still(p)
                        el = f'KIT.els[{i}]'
                        if stype == 'vote':
                            await live_vote(p, i, w, el, sink, info, slides, facts, flat_paths)
                        elif stype == 'explore':
                            await live_explore(p, i, w, el, sink)
                        elif stype == 'quiz':
                            await live_quiz(p, i, w, el, sink)
                    await problems_now(p, sink, allowed=allowed)
                    await storage_now(p, sink)
                finally:
                    await close_page(deck, cm)

        async def keys_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink)
                if deck is None:
                    return
                try:
                    p = deck.page
                    await install_measure(p)
                    await p.evaluate('KIT.show(0, {full: true})')
                    await still(p)
                    await collect_notes(p, sink)
                    before_hits = await eval_measure(p, 'notesVisible')
                    before_count = len(before_hits or [])
                    before_i = (await p.evaluate('KIT.state()'))['i']
                    await p.keyboard.press('n')
                    await p.wait_for_timeout(40)
                    after_i = (await p.evaluate('KIT.state()'))['i']
                    if after_i != before_i:
                        sink.add('must', '-', 'N moves the talk',
                                 action='leave N without an action on the deck.')
                    hits = await eval_measure(p, 'notesVisible')
                    if hits and len(hits) > before_count:
                        for hit in hits:
                            box = hit.get('box')
                            b = (box['x'], box['y'], box['x'] + box['w'],
                                 box['y'] + box['h']) if box else None
                            sink.add('must', '-',
                                     f'Pressing N shows speaker notes on the audience screen '
                                     f'({hit.get("text", "")[:60]})', box=b,
                                     action='remove notes from the audience screen; N must do '
                                     'nothing.')
                    await check_typing(p, sink, selected_indices)
                    await check_black(p, sink)
                    await check_backup(p, sink, all_ids, main_ids, selected_indices)
                    await check_jump(p, sink, main_ids)
                    await check_help(p, sink)
                    await collect_notes(p, sink)
                    await check_short(p, file, info, slides, main_ids, selected, sink)
                    await collect_notes(p, sink)
                    await problems_now(p, sink, allowed=allowed)
                    await storage_now(p, sink)
                finally:
                    await close_page(deck, cm)

        async def presenter_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink)
                if deck is None:
                    return
                try:
                    p = deck.page
                    await install_measure(p)
                    await p.evaluate('KIT.show(0, {full: true})')
                    await still(p)
                    await check_presenter(p, sink, info, slides, main_ids)
                    await collect_notes(p, sink)
                    await problems_now(p, sink, allowed=allowed)
                    await storage_now(p, sink)
                finally:
                    await close_page(deck, cm)

        async def reduced_part():
            async with sem:
                deck, cm = await open_page(browser, file, sink, reduced_motion=True)
                if deck is None:
                    return
                try:
                    p = deck.page
                    await install_measure(p)
                    reached = False
                    red_gate = set()
                    flags = await gate_flags(p, slides)
                    idx_of = {sid: k for k, sid in enumerate(all_ids)}
                    for _ in range(len(main_ids) * 5 + 5):
                        s = await p.evaluate('KIT.state()')
                        sid = s.get('id')
                        idx = idx_of.get(sid, -1)
                        gate = idx >= 0 and idx < len(flags) and flags[idx]
                        at_last = sid == (main_ids[-1] if main_ids else None)
                        if at_last and not s.get('playing') and (
                                not gate or s.get('rev') or sid in red_gate):
                            reached = True
                            break
                        before = await signature(p)
                        await p.keyboard.press('Space')
                        await p.wait_for_timeout(25)
                        s2 = await p.evaluate('KIT.state()')
                        if s2.get('id') == sid:
                            after = await signature(p)
                            if after != before:
                                red_gate.add(sid)
                            elif at_last and not s2.get('playing'):
                                reached = True
                                break
                    if not reached:
                        sink.add('must', '-',
                                 'With reduced motion the talk cannot reach the end',
                                 action='let every slide move on when reduced motion is on.')
                    for i, w in enumerate(all_ids):
                        if not allowed(w):
                            continue
                        await p.evaluate('(i) => KIT.show(i, {full: true})', i)
                        await two_frames(p)
                        running = await p.evaluate("""() => document.getAnimations
                          ? document.getAnimations().filter(a => a.playState === 'running').length : 0""")
                        if running:
                            sink.add('must', w,
                                     f'{running} animation(s) keep running with reduced motion',
                                     action='turn off transitions and animations under '
                                     'prefers-reduced-motion.')
                    await problems_now(p, sink, allowed=allowed)
                finally:
                    await close_page(deck, cm)

        tasks = [
            timed('measure', measure_part()),
            timed('calm run', calm_part()),
            timed('fast run and back', nav_part()),
            timed('live parts', live_part()),
            timed('keys', keys_part()),
            timed('presenter', presenter_part()),
            timed('reduced motion', reduced_part()),
        ]
        await asyncio.gather(*tasks)
        try:
            await close_page(initial, initial_cm)
        except Exception:
            pass
    sink.finalize_pictures()
    order = {'-': 0}
    for k, sid in enumerate(info['ids']):
        order[sid] = k + 1
    items = sorted(sink.items, key=lambda f: (
        f['level'] != 'must', order.get(f['slide'], 999), f['problem']))
    if part_times is not None:
        part_times.append(('total', round(time.monotonic() - started, 2)))
    return items


async def live_vote(p, i, w, el, sink, info, slides, facts, flat=None):
    plus = f'{el}.querySelector(".vo button[data-d=\\"1\\"]")'
    if not await p.evaluate(f'!!({plus})'):
        return
    count_sel = ('(v) => { const c = v.querySelector(".tal .cnt") '
                 '|| v.querySelector(".tal span b") || v.querySelector(".tal b"); '
                 'return c ? c.textContent.trim() : ""; }')
    await p.evaluate(f'(() => {{ const b = {plus}; if (b) {{ b.click(); b.click(); }} }})()')
    text = await p.evaluate(f'(() => {{ const v = {el}.querySelector(".vo"); '
                            f'return v ? ({count_sel})(v) : ""; }})()')
    if _safe_num(text) != 2:
        sink.add('must', w, 'The hand counter does not count',
                 box=await element_slide_box(p, i, '.vo'),
                 action='make the + button add one hand each time it is pressed.')
    await p.keyboard.press('Space')
    try:
        await p.wait_for_function(f'KIT.els[{i}].classList.contains("rev")', timeout=3000)
    except Exception:
        sink.add('must', w, 'Next does not show the vote result',
                 box=await element_slide_box(p, i, '.vo'),
                 action='make the next press show the percentages.')
    if await p.evaluate(f'{el}.classList.contains("ex")'):
        sink.add('must', w, 'Real votes are shown as example votes',
                 box=await element_slide_box(p, i, '.vo'),
                 action='show the labelled example only when no hands were counted.')
    pcts = await p.evaluate(f'[...{el}.querySelectorAll(".vo .bar b")]'
                            '.map(n => n.textContent.trim())')
    nums = [_safe_num(x) for x in pcts if str(x).strip()]
    if nums and all(n is not None for n in nums):
        if abs(sum(nums) - 100) > .01 or abs(nums[0] - 100) > .01:
            sink.add('must', w,
                     'The result does not match the counted hands: '
                     + ' + '.join(f'{n:g}%' for n in nums),
                     box=await element_slide_box(p, i, '.vo'),
                     action='show the counted hands as percentages that add up to 100%.')
    # a lopsided vote: the label crosses the end of the filling bar
    await p.evaluate('i => KIT.show(i)', i)
    await p.keyboard.press('Space')
    await still(p)
    await p.evaluate(f"""(() => {{
      const v = {el}.querySelectorAll('.vo');
      if (v.length > 1 && v[1]) {{
        const b = v[1].querySelector('button[data-d="1"]'); if (b) b.click();
      }}
      if (v[0]) {{
        const b = v[0].querySelector('button[data-d="1"]');
        if (b) for (let k = 0; k < 18; k++) b.click();
      }}
    }})()""")
    await p.keyboard.press('Space')
    try:
        await p.wait_for_function(f'KIT.els[{i}].classList.contains("rev")', timeout=3000)
    except Exception:
        pass
    before_state = await p.evaluate('KIT.state()')
    if before_state.get('i') == i:
        await still(p)
        m, normal, textless, masked = await capture_state(p, i, flat)
        sink.remember(w, normal, m)

        def state_add(level, where, text, box=None, action=None):
            return sink.add(level, where, text, box=box, action=action,
                            image=normal, meta=m)
        measure.analyse(m, normal, textless, slides[i] if i < len(slides) else {}, facts,
                        state_add, masked=masked)
    await p.evaluate('i => KIT.show(i)', i)
    await p.keyboard.press('Space')
    await still(p)
    await p.evaluate('window.__vote_left = ""')
    await p.evaluate(f"""(() => {{
      const v = {el}.querySelector('.vo');
      if (!v) return;
      const c = v.querySelector('.tal .cnt') || v.querySelector('.tal span b')
        || v.querySelector('.tal b');
      if (c && c.textContent.trim() !== '0') window.__vote_left = c.textContent;
    }})()""")
    left = await p.evaluate('window.__vote_left || ""')
    if left and _safe_num(left) != 0:
        sink.add('must', w, 'Votes from the last run are still there',
                 box=await element_slide_box(p, i, '.vo'),
                 action='reset the hands when the slide is shown again.')


async def element_slide_box(page, i, selector):
    try:
        return await page.evaluate("""(args) => {
          const [i, sel] = args;
          const el = KIT.els[i];
          const target = el && el.querySelector(sel);
          if (!target) return null;
          const stage = document.getElementById('stage').getBoundingClientRect();
          const k = stage.width / 1920 || 1;
          const r = target.getBoundingClientRect();
          return [(r.left - stage.left) / k, (r.top - stage.top) / k,
            (r.right - stage.left) / k, (r.bottom - stage.top) / k];
        }""", [i, selector])
    except Exception:
        return None


async def live_explore(p, i, w, el, sink):
    try:
        before = await p.evaluate(f'({el}.querySelector(".sv") || {{}}).textContent || ""')
        box = await p.locator(f'[data-i="{i}"] .trk').bounding_box()
        if box:
            await p.mouse.move(box['x'] + box['width'] * .8, box['y'] + box['height'] / 2)
            await p.mouse.down()
            await p.mouse.move(box['x'] + box['width'] * .15, box['y'] + box['height'] / 2,
                               steps=6)
            await p.mouse.up()
        after = await p.evaluate(f'({el}.querySelector(".sv") || {{}}).textContent || ""')
        if before == after:
            sink.add('must', w, 'Dragging the handle does nothing',
                     box=await element_slide_box(p, i, '.sl'),
                     action='make the slider follow the pointer along its track.')
        if (await p.evaluate('KIT.state()'))['i'] != i:
            sink.add('must', w, 'Dragging the handle changes the slide',
                     box=await element_slide_box(p, i, '.sl'),
                     action='keep pointer drags on the slider from moving the talk.')
        await p.keyboard.press('+')
        plus = await p.evaluate(f'({el}.querySelector(".sv") || {{}}).textContent || ""')
        if plus == after:
            sink.add('must', w, 'The plus key does not move the handle',
                     box=await element_slide_box(p, i, '.sl'),
                     action='make + move the slider one step forward.')
    except Exception as error:
        sink.add('must', w, f'The slider could not be checked ({type(error).__name__})',
                 box=await element_slide_box(p, i, '.sl'),
                 action='fix the slider so the rehearsal can drag and step it.')
    await p.evaluate(f'(i) => KIT.show(i, {{full: true}})', i)
    await still(p)


async def live_quiz(p, i, w, el, sink):
    count = await p.evaluate(f'(() => {{ const b = {el}.querySelector(".cd b"); '
                             f'return b ? b.textContent.trim() : ""; }})()')
    s0 = _safe_num(count)
    if s0:
        try:
            await p.wait_for_function(
                f'(() => {{ const b = KIT.els[{i}].querySelector(".cd b"); '
                f'return b && b.textContent.trim() !== {json.dumps(count)}; }})()',
                timeout=min(4000, int(s0 * 1000) + 1500))
        except Exception:
            sink.add('must', w, 'The countdown does not start',
                     box=await element_slide_box(p, i, '.cd'),
                     action='start the countdown when the quiz slide settles.')
        await p.keyboard.press('Space')
        await p.wait_for_timeout(150)
        if not (await p.evaluate('KIT.state().rev')):
            sink.add('must', w, 'Next does not show the answer',
                     box=await element_slide_box(p, i, '.opts'),
                     action='make the next press reveal the correct answer.')
        s2 = _safe_num(await p.evaluate(
            f'(() => {{ const b = KIT.els[{i}].querySelector(".cd b"); '
            f'return b ? b.textContent.trim() : ""; }})()'))
        await p.wait_for_timeout(1100)
        s3 = _safe_num(await p.evaluate(
            f'(() => {{ const b = KIT.els[{i}].querySelector(".cd b"); '
            f'return b ? b.textContent.trim() : ""; }})()'))
        if s2 is not None and s3 is not None and s3 != s2:
            sink.add('must', w, 'The countdown keeps running after the answer',
                     box=await element_slide_box(p, i, '.cd'),
                     action='stop the countdown when the answer is shown.')
    else:
        await p.keyboard.press('Space')
        await p.wait_for_timeout(100)
        if not (await p.evaluate('KIT.state().rev')):
            sink.add('must', w, 'Next does not show the answer',
                     box=await element_slide_box(p, i, '.opts'),
                     action='make the next press reveal the correct answer.')
    await p.evaluate(f'(i) => KIT.show(i, {{full: true}})', i)
    await still(p)


async def check_typing(page, sink, selected_indices):
    found = await page.evaluate("""() => {
      for (let i = 0; i < KIT.els.length; i++) {
        const el = KIT.els[i];
        const fields = [...el.querySelectorAll(
          'input:not([type="hidden"]):not([type="number"]):not([type="checkbox"]):' +
          'not([type="radio"]):not([type="button"]):not([type="submit"]):not([disabled]),' +
          'textarea:not([disabled]),[contenteditable="true"]')];
        for (const f of fields) {
          if (f.classList.contains('cnt')) continue;
          const sel = f.tagName.toLowerCase() === 'textarea' ? 'textarea'
            : f.tagName.toLowerCase() === 'input' ? 'input' : '[contenteditable="true"]';
          return {i, sel};
        }
      }
      return null;
    }""")
    if not found:
        return
    i, sel = found['i'], found['sel']
    await page.evaluate('(i) => KIT.show(i, {full: true})', i)
    await still(page)
    await page.locator(f'[data-i="{i}"] {sel}').first.focus()
    before = (await page.evaluate('KIT.state()'))['i']
    pages_before = len(page.context.pages)
    await page.keyboard.type('ab cd')
    for key in ('b', 'x', 'g', '?', 'p', 'r', 'n', 'Space', 'ArrowRight', 'ArrowLeft',
                'PageDown'):
        await page.keyboard.press(key)
        await page.wait_for_timeout(15)
        state = await page.evaluate('KIT.state()')
        panel = await page.evaluate('!!(KIT.panelOpen && KIT.panelOpen())')
        curtain = await page.evaluate('!!(KIT.curtainUp && KIT.curtainUp())')
        pages = len(page.context.pages)
        if state.get('i') != before:
            sink.add('must', '-', f'Typing "{key}" in a field moved the talk',
                     action='keep the deck shortcuts out of text fields; keys typed in a '
                     'field belong to the field.')
            await page.evaluate('(i) => KIT.show(i, {full: true})', before)
            await still(page)
            await page.locator(f'[data-i="{i}"] {sel}').first.focus()
        if panel:
            sink.add('must', '-', f'Typing "{key}" in a field opened a panel',
                     action='keep deck shortcuts out of text fields.')
            await page.evaluate('KIT.closePanel && KIT.closePanel()')
        if curtain:
            sink.add('must', '-', f'Typing "{key}" in a field showed the black screen',
                     action='keep deck shortcuts out of text fields.')
            await page.evaluate('KIT.revealCurtain && KIT.revealCurtain()')
        if pages != pages_before:
            sink.add('must', '-', f'Typing "{key}" in a field opened the presenter window',
                     action='keep deck shortcuts out of text fields.')
            for extra in page.context.pages[pages_before:]:
                try:
                    await extra.close()
                except Exception:
                    pass
    value = await page.evaluate("""(args) => {
      const [i, sel] = args;
      const f = KIT.els[i].querySelector(sel);
      if (!f) return '';
      return f.tagName === 'INPUT' || f.tagName === 'TEXTAREA'
        ? f.value : (f.innerText || f.textContent || '');
    }""", [i, sel])
    if 'ab cd' not in value:
        sink.add('must', '-',
                 f'Typing in the field lost characters (expected "ab cd", got "{value[:40]}")',
                 action='leave typed characters in the field.')
    await page.evaluate('(i) => KIT.show(i, {full: true})', before)
    await page.evaluate('() => { const a = document.activeElement; '
                        'if (a && a.blur) a.blur(); }')
    await still(page)


async def check_black(page, sink):
    before = (await page.evaluate('KIT.state()'))['i']
    for key in ('b', '.'):
        await page.keyboard.press(key)
        await page.wait_for_timeout(120)
        info = await page.evaluate("""() => {
          const c = document.querySelector('#curtain');
          const cs = c ? getComputedStyle(c) : null;
          const on = !!(c && c.classList.contains('on') && cs
            && cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity > .05);
          return {on, i: KIT.state().i, id: KIT.state().id};
        }""")
        if info['i'] != before:
            sink.add('must', '-',
                     f'{key} does not show a black screen; it moves to slide "{info["id"]}"',
                     action='make B and . show a black screen without changing the slide.')
            await page.evaluate('(i) => KIT.show(i, {full: true})', before)
            await still(page)
        elif not info['on']:
            sink.add('must', '-', f'{key} does not show a black screen',
                     action='make B and . cover the stage with a black screen.')
        if info['i'] == before:
            await page.keyboard.press(key)
            await page.wait_for_timeout(80)
            back = await page.evaluate("""() => {
              const c = document.querySelector('#curtain');
              return !(c && c.classList.contains('on'));
            }""")
            if not back or (await page.evaluate('KIT.state()'))['i'] != before:
                sink.add('must', '-',
                         f'Pressing {key} again does not bring the slide back',
                         action='make B and . toggle the black screen off again.')
                await page.evaluate('(i) => KIT.show(i, {full: true})', before)
                await still(page)
                await page.evaluate("""() => {
                  const c = document.querySelector('#curtain');
                  if (c) c.classList.remove('on');
                }""")
    await page.evaluate('(i) => KIT.show(i, {full: true})', before)
    await still(page)


async def check_backup(page, sink, all_ids, main_ids, selected_indices):
    if len(all_ids) <= len(main_ids):
        return
    await page.evaluate('KIT.show(1, {full: true})' if len(main_ids) > 1
                        else 'KIT.show(0, {full: true})')
    await still(page)
    origin = (await page.evaluate('KIT.state()'))['i']
    await page.keyboard.press('x')
    try:
        await page.wait_for_function(f'KIT.state().i >= {len(main_ids)}', timeout=1500)
    except Exception:
        sink.add('must', '-', 'X does not open the backup slides',
                 action='make X open the first backup slide and return to the slide you '
                 'left.')
        return
    sid = (await page.evaluate('KIT.state()'))['id']
    await page.keyboard.press('x')
    try:
        await page.wait_for_function(f'KIT.state().i === {origin}', timeout=1500)
    except Exception:
        sink.add('must', '-',
                 'X does not return to the same slide after the backup',
                 action='make the second X press return to the slide you left before the '
                 'backup.')
    await page.evaluate('(i) => KIT.show(i, {full: true})', origin)
    await still(page)


async def check_jump(page, sink, main_ids):
    await page.evaluate('KIT.show(0, {full: true})')
    await still(page)
    origin = (await page.evaluate('KIT.state()'))['id']
    await page.keyboard.press('g')
    try:
        await page.wait_for_selector('#panel[data-panel="jump"]', timeout=1200)
    except Exception:
        sink.add('must', '-', 'G does not open the jump list',
                 action='make G open a list of slides with a way back.')
        return
    text = (await page.locator('#panel').inner_text()).strip()
    if not text:
        sink.add('must', '-', 'The jump list is empty',
                 action='list the slides in the jump card.')
    await page.keyboard.press('Escape')
    await page.wait_for_timeout(60)
    if not await page.evaluate('KIT.panelOpen && KIT.panelOpen()'):
        pass
    else:
        sink.add('must', '-', 'Escape does not close the jump list',
                 action='make Escape close the jump card without moving.')
    target = len(main_ids) - 1
    if target <= 0 or origin == (await page.evaluate('KIT.state()'))['id']:
        return
    await page.evaluate('(i) => KIT.show(i, {full: true})', 0)
    await page.keyboard.press('g')
    try:
        await page.wait_for_selector('#panel[data-panel="jump"]', timeout=1200)
        await page.locator(f'#panel .jump-row[data-i="{target}"]').first.click()
        await page.wait_for_function(f'KIT.state().i === {target}', timeout=1500)
    except Exception:
        sink.add('must', '-', 'Choosing a slide in the jump list does not go there',
                 action='make the jump rows open the slide you choose.')
        return
    await page.keyboard.press('g')
    await page.wait_for_selector('#panel[data-panel="jump"]', timeout=1200)
    if await page.locator('#panel [data-jump-back]').count():
        await page.locator('#panel [data-jump-back]').first.click()
    else:
        await page.keyboard.press('g')
    try:
        await page.wait_for_function(f'KIT.state().i === 0', timeout=1500)
    except Exception:
        sink.add('must', '-', 'Jumping does not go back to the slide you left',
                 action='keep a way back to the slide you jumped from.')


async def check_help(page, sink):
    await page.evaluate('KIT.show(0, {full: true})')
    await still(page)
    before = (await page.evaluate('KIT.state()'))['i']
    await page.keyboard.press('?')
    try:
        await page.wait_for_selector('#panel[data-panel="help"]', timeout=1200)
    except Exception:
        sink.add('must', '-', '? does not open the help card',
                 action='make ? open a help card with the keys and a clicker test.')
        return
    text = (await page.locator('#panel').inner_text()).strip()
    if not text:
        sink.add('must', '-', 'The help card is empty',
                 action='list the keys and their actions in the help card.')
    if (await page.evaluate('KIT.state()'))['i'] != before:
        sink.add('must', '-', '? changes the slide',
                 action='keep the current slide on screen under the help card.')
    await page.keyboard.press('Escape')
    await page.wait_for_timeout(80)
    if await page.evaluate('KIT.panelOpen && KIT.panelOpen()'):
        sink.add('must', '-', 'Escape does not close the help card',
                 action='make Escape close the help card.')


async def check_short(page, file, info, slides, main_ids, selected, sink):
    if not (info.get('has') or {}).get('setShort'):
        sink.add('must', '-', 'The deck has no short version (KIT.setShort is missing)',
                 action='add short version support so ?short skips optional slides.')
        return
    await page.goto(file.resolve().as_uri() + '?short')
    await page.wait_for_function('document.documentElement.dataset.ready', timeout=10000)
    await install_measure(page)
    await still(page)
    state = await page.evaluate('KIT.state()')
    if not state.get('short'):
        sink.add('must', '-', 'Opening the deck with ?short does not turn on the short '
                 'version', action='read ?short from the address and skip optional slides.')
    optional = [i for i, s in enumerate(slides[:len(main_ids)])
                if i < len(slides) and s.get('optional')]
    if optional:
        short_count = sum(1 for i, s in enumerate(slides[:len(main_ids)])
                          if not s.get('optional') and not s.get('auto'))
        total = state.get('total')
        if total is not None and int(total) != short_count:
            sink.add('must', '-',
                     f'The short version counts {total} slides, not {short_count} '
                     'without the optional slides',
                     action='leave optional slides out of the short version count.')
        first_opt = optional[0]
        prev = first_opt - 1
        while prev >= 0 and slides[prev].get('optional'):
            prev -= 1
        if prev >= 0:
            await page.evaluate('(i) => KIT.show(i, {full: true})', prev)
            await still(page)
            await page.keyboard.press('Space')
            await page.wait_for_timeout(80)
            if (await page.evaluate('KIT.state()'))['i'] == first_opt:
                sink.add('must', '-',
                         f'The short version still visits the optional slide '
                         f'"{slides[first_opt].get("id", first_opt)}"',
                         action='skip optional slides in the short version.')
    await page.reload()
    await page.wait_for_function('document.documentElement.dataset.ready', timeout=10000)
    state = await page.evaluate('KIT.state()')
    if not state.get('short'):
        sink.add('must', '-', 'A reload loses the short version',
                 action='keep ?short in the address so reloading stays in short mode.')

async def _presenter_says(pop):
    try:
        return (await pop.evaluate(
            '(document.getElementById("nextSays") || {}).textContent || ""')).strip()
    except Exception:
        return ''


async def _wait_presenter_says(pop, expected, tries=40):
    expected = str(expected or '').strip()
    last = ''
    for _ in range(tries):
        last = await _presenter_says(pop)
        if last == expected:
            return last
        await asyncio.sleep(0.01)
    return last


async def _presenter_snapshot(page):
    try:
        state = await page.evaluate("""() => {
          const s = KIT.state(), el = KIT.els[s.i];
          const brk = el && el.querySelector('.brk, .bclock');
          return {i: s.i, id: s.id, type: s.type || '', rev: !!s.rev, shown: s.shown || 0,
            playing: !!s.playing, cls: el ? el.className : '',
            text: el ? (el.innerText || '') : '',
            brk: brk ? String(brk.dataset.state || brk.className || '') : ''};
        }""")
    except Exception:
        state = {}
    return state


def _describe_press(before, after):
    if after.get('i') != before.get('i'):
        return f'goes to slide "{after.get("id")}"'
    if before.get('brk') != after.get('brk'):
        return 'starts the break timer' if str(after.get('brk')) == 'running' \
            else 'changes the timer'
    if not before.get('rev') and after.get('rev'):
        return 'shows the result'
    if before.get('shown') != after.get('shown'):
        return 'shows another part of the slide'
    if before.get('playing') and not after.get('playing'):
        return 'finishes the animation'
    if before.get('cls') != after.get('cls') or before.get('text') != after.get('text'):
        return 'changes the slide'
    return 'does nothing'


async def check_presenter_walk(page, pop, sink, info, slides, main_ids):
    main_n = len(main_ids)
    if not main_n:
        return
    try:
        titles = await page.evaluate("""(n) => {
          const out = [];
          for (let i = 0; i < n; i++) {
            const s = KIT.L[i] || {};
            out.push(KIT.plain(s.title || s.question || s.text || KIT.D.title || ''));
          }
          return out;
        }""", main_n)
        words = await page.evaluate("""() => {
          try { if (typeof W !== 'undefined') return W; } catch (_) {}
          return (KIT.W || {});
        }""")
    except Exception:
        return
    reveal = set(x for x in (
        words.get('showRevealAnswer'), words.get('showRevealResult'),
        'show the answer', 'show the result') if x)
    end_words = set(x for x in (
        words.get('showEndTalk'), words.get('showEndBackup'),
        'end of the talk', 'end of the backup slides') if x)
    section_prefix = words.get('showSectionNext') or 'section title: '
    await page.evaluate('KIT.show(0, {full: true})')
    presses = 0
    guard = main_n * 6 + 12
    while presses < guard:
        before = await _presenter_snapshot(page)
        if before.get('playing'):
            await page.evaluate('if (KIT.finish) KIT.finish()')
            before = await _presenter_snapshot(page)
        i = before.get('i', 0)
        sid = before.get('id') or (main_ids[i] if i < main_n else '-')
        says = await _wait_presenter_says(
            pop, await page.evaluate('(KIT.state().says || "").trim()'))
        says = (says or '').strip()
        next_i = i + 1
        next_title = str(titles[next_i] if next_i < len(titles) else '').strip()
        candidates = set()
        if next_title and next_i < main_n:
            candidates.add(next_title)
            candidates.add((section_prefix + next_title).strip())
        is_next = bool(says) and (says in candidates or (
            next_title and says.endswith(next_title)
            and says.startswith(section_prefix)))
        is_reveal = says in reveal or (
            before.get('type') in ('quiz', 'vote') and not before.get('rev'))
        at_end = next_i >= len(titles) or next_i >= main_n
        is_end = says in end_words or (
            at_end and not is_reveal and not is_next
            and not (before.get('type') == 'break' and not before.get('rev')))
        await page.keyboard.press('Space')
        await page.evaluate('if (KIT.state().playing && KIT.finish) KIT.finish()')
        after = await _presenter_snapshot(page)
        moved = after.get('i') != before.get('i')
        if is_next:
            if not moved:
                what = _describe_press(before, after)
                sink.add('must', sid,
                         f'The presenter says the next press goes to "{says}", '
                         f'but the press {what}',
                         action='make the presenter Next press text match what the next '
                         'press really does on this slide.')
                if after == before:
                    break
            elif after.get('i') != next_i:
                sink.add('must', sid,
                         f'The presenter says the next press goes to "{says}", '
                         f'but the press goes to slide "{after.get("id")}"',
                         action='make the next press go to the slide the presenter names.')
        elif is_reveal:
            if moved:
                sink.add('must', sid,
                         f'The presenter says "{says}", but the press moves to slide '
                         f'"{after.get("id")}"',
                         action='show the result or answer on the slide before moving on.')
            elif not after.get('rev'):
                sink.add('must', sid,
                         f'The presenter says "{says}", but the press {_describe_press(before, after)}',
                         action='make the next press reveal the result or answer the '
                         'presenter promises.')
        elif is_end:
            if moved:
                sink.add('must', sid,
                         f'The presenter says "{says}", but the press moves to slide '
                         f'"{after.get("id")}"',
                         action='keep the last slide on screen at the end of the talk.')
            else:
                break
        else:
            if not moved and after == before:
                sink.add('must', sid,
                         f'The presenter says "{says}", but the next press does nothing',
                         action='make the presenter Next press text match what the next '
                         'press really does.')
                break
        presses += 1
        if after.get('i', 0) >= main_n:
            break
    try:
        await page.evaluate('KIT.show(0, {full: true})')
    except Exception:
        pass


async def check_presenter_keys(pop, page, sink, info):
    ids = info.get('ids') or []
    main = int(info.get('main') or len(ids))
    slides = info.get('slides') or []
    start = 0
    for i in range(min(main, len(slides))):
        notes = slides[i].get('notes') if isinstance(slides[i], dict) else ''
        if isinstance(notes, str) and len(notes.strip()) >= 12:
            start = i
            break
    existing_pages = len(page.context.pages)
    try:
        await install_measure(page)
        await page.evaluate("""(i) => {
          KIT.show(i, {full: true});
          if (KIT.closePanel) KIT.closePanel();
          if (KIT.curtainUp && KIT.curtainUp() && KIT.revealCurtain) KIT.revealCurtain();
          window.__keyProbe = {leaks: []};
          if (window.__keyProbeBound) return;
          window.__keyProbeBound = true;
          const startIndex = i;
          document.addEventListener('keydown', (ev) => {
            const key = ev.key;
            queueMicrotask(() => {
              const probe = window.__keyProbe;
              if (!probe) return;
              const panel = !!(KIT.panelOpen && KIT.panelOpen());
              let hits = [];
              try { hits = window.__measure ? window.__measure.notesVisible() : []; }
              catch (_) {}
              if (panel || hits.length) {
                probe.leaks.push({key, panel,
                  notes: hits.length ? String(hits[0].text || '').slice(0, 80) : '',
                  box: hits.length ? hits[0].box : null});
              }
              if (panel && KIT.closePanel) KIT.closePanel();
              if (KIT.curtainUp && KIT.curtainUp() && KIT.revealCurtain) KIT.revealCurtain();
              let st = null;
              try { st = KIT.state(); } catch (_) {}
              if (st && st.i !== startIndex) {
                KIT.show(startIndex, {full: true});
                if (KIT.closePanel) KIT.closePanel();
                if (KIT.curtainUp && KIT.curtainUp() && KIT.revealCurtain)
                  KIT.revealCurtain();
              }
            });
          }, true);
        }""", start)
    except Exception:
        return
    keys = []
    for code in range(32, 127):
        ch = chr(code)
        keys.append({'key': ' ' if ch == ' ' else ch})
    try:
        await pop.evaluate("""async (keys) => {
          for (const item of keys) {
            const ev = new KeyboardEvent('keydown', {key: item.key, bubbles: true,
              cancelable: true, shiftKey: /[A-Z]/.test(item.key)});
            window.dispatchEvent(ev);
            const jp = document.getElementById('jumpPanel');
            if (jp && jp.classList.contains('on')) {
              window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape',
                bubbles: true, cancelable: true}));
            }
            if (document.activeElement && document.activeElement.blur)
              document.activeElement.blur();
            await Promise.resolve();
          }
        }""", keys)
        await page.wait_for_timeout(60)
        leaks = await page.evaluate('(window.__keyProbe && window.__keyProbe.leaks) || []')
    except Exception:
        leaks = []
    seen = set()
    for leak in leaks:
        key = str(leak.get('key') or '')
        if key in seen:
            continue
        seen.add(key)
        box = leak.get('box')
        b = (box['x'], box['y'], box['x'] + box['w'], box['y'] + box['h']) if box else None
        if leak.get('panel'):
            sink.add('must', '-',
                     f'Pressing "{key}" in the presenter window opens a panel on the '
                     'audience screen',
                     action='only send talk keys from the presenter window; show tool '
                     'panels in the presenter window or ignore the key.')
        if leak.get('notes'):
            sink.add('must', '-',
                     f'Pressing "{key}" in the presenter window shows speaker notes on '
                     f'the audience screen ({leak.get("notes", "")[:60]})', box=b,
                     action='never show speaker notes on the audience screen; panels and '
                     'notes belong to the presenter window.')
    for extra in list(page.context.pages)[existing_pages:]:
        try:
            await extra.close()
        except Exception:
            pass
    try:
        await page.evaluate("""(i) => {
          window.__keyProbe = null;
          KIT.show(i, {full: true});
          if (KIT.closePanel) KIT.closePanel();
          if (KIT.curtainUp && KIT.curtainUp() && KIT.revealCurtain) KIT.revealCurtain();
        }""", start)
        await still(page)
    except Exception:
        pass


async def check_presenter(page, sink, info, slides, main_ids):
    title = await page.evaluate("""() => {
      const s = KIT.L[KIT.state().i] || {};
      return KIT.plain(s.title || s.question || s.text || KIT.D.title || '');
    }""")
    try:
        async with page.expect_popup(timeout=5000) as pinfo:
            await page.keyboard.press('p')
        pop = await pinfo.value
    except Exception as error:
        sink.add('must', '-',
                 f'The presenter window does not open ({type(error).__name__})',
                 action='open a presenter window on P and allow pop-ups for this file.')
        return
    try:
        await pop.wait_for_function('document.body && document.body.innerText.trim().length > 0',
                                    timeout=4000)
    except Exception:
        sink.add('must', '-', 'The presenter window is empty',
                 action='fill the presenter window with the current slide, notes and next press.')
        return
    body = (await pop.locator('body').inner_text()).strip()
    if len(body) < 10:
        sink.add('must', '-', 'The presenter window is empty',
                 action='fill the presenter window with the current slide, notes and next press.')
    if title and title not in body:
        await page.wait_for_timeout(400)
        body = (await pop.locator('body').inner_text()).strip()
    if title and title not in body and 'Next press' not in body:
        sink.add('must', '-',
                 'The presenter window does not show the current slide',
                 action='show the current slide, its notes and the next press in the '
                 'presenter window.')
    await check_presenter_walk(page, pop, sink, info, slides, main_ids)
    await check_presenter_keys(pop, page, sink, info)
    if len(main_ids) > 1:
        last_index = int(await page.evaluate('KIT.MAIN')) - 1
        await pop.keyboard.press('End')
        try:
            await page.wait_for_function(
                f'KIT.state().i === {last_index}', timeout=2000)
        except Exception:
            sink.add('must', '-',
                     'Keys in the presenter window do not move the slides',
                     action='make key presses in the presenter window move the deck.')
    mid = 0 if len(main_ids) <= 2 else len(main_ids) // 2
    target_id = await page.evaluate("""(i) => {
      KIT.show(i, {full: true});
      const s = KIT.L[i] || {};
      return KIT.plain(s.title || s.question || s.text || KIT.D.title || '');
    }""", mid)
    try:
        await page.wait_for_function('!KIT.state().playing', timeout=3000)
    except Exception:
        pass
    await still(page)
    try:
        await pop.wait_for_function(
            '(t) => document.body && document.body.innerText.includes(t)',
            arg=target_id, timeout=2500)
    except Exception:
        pass
    await page.reload()
    await page.wait_for_function('document.documentElement.dataset.ready', timeout=10000)
    await install_measure(page)
    await still(page)
    state = await page.evaluate('KIT.state()')
    if state.get('i') != mid:
        sink.add('must', main_ids[mid] if mid < len(main_ids) else '-',
                 'Reloading the page loses the place in the talk',
                 action='keep the current slide id in the address and open that slide '
                 'after a reload.')
    survived = False
    try:
        if len(main_ids) > 1:
            next_mid = (mid + 1) % len(main_ids)
            if next_mid == 0:
                next_mid = 1
            title2 = await page.evaluate("""(i) => {
              KIT.show(i, {full: true});
              const s = KIT.L[i] || {};
              return KIT.plain(s.title || s.question || s.text || KIT.D.title || '');
            }""", next_mid)
            await still(page)
            await pop.wait_for_function(
                '(t) => document.body && document.body.innerText.includes(t)',
                arg=title2, timeout=3500)
            survived = not pop.is_closed()
            if survived:
                await pop.keyboard.press('Home')
                try:
                    await page.wait_for_function('KIT.state().i === 0', timeout=2000)
                except Exception:
                    survived = False
        else:
            survived = not pop.is_closed()
    except Exception:
        survived = False
    if not survived:
        sink.add('must', '-', 'The presenter window does not survive a reload',
                 action='make the presenter window reconnect after the deck reloads, or '
                 'open a fresh one when P is pressed.')
    try:
        await pop.close()
    except Exception:
        pass
    # popup blocked: no notes on the audience screen
    await page.evaluate('KIT.show(0, {full: true})')
    await still(page)
    await page.evaluate('window.open = () => null')
    await page.keyboard.press('p')
    await page.wait_for_timeout(250)
    hits = await eval_measure(page, 'notesVisible')
    for hit in hits or []:
        box = hit.get('box')
        b = (box['x'], box['y'], box['x'] + box['w'], box['y'] + box['h']) if box else None
        sink.add('must', '-',
                 f'Speaker notes appear on the audience screen when the presenter window is '
                 f'blocked ({hit.get("text", "")[:60]})', box=b,
                 action='show a short notice instead of the notes; notes never appear on '
                 'the audience screen.')


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck')
    a.add_argument('--json')
    a.add_argument('--only', nargs='+', action='extend', metavar='SLIDE_ID',
                   help='check only these slide ids (space or comma separated)')
    a.add_argument('--pictures', nargs='?', const='', metavar='DIR',
                   help='write a small picture for each must (default: <deck>-pictures)')
    a.add_argument('--times', action='store_true', help='print the time for each part')
    a = a.parse_args()
    pictures = None
    if a.pictures is not None:
        if a.pictures:
            pictures = Path(a.pictures)
        else:
            pictures = Path(str(Path(a.deck).with_suffix('')) + '-pictures')
    times = []
    fast_clock = os.environ.get('REHEARSE_REAL_CLOCK', '') in ('', '0', 'false', 'no')
    f = asyncio.run(rehearse(a.deck, only=a.only, pictures_dir=pictures,
                             fast_clock=fast_clock, part_times=times))
    must = [x for x in f if x['level'] == 'must']
    for x in f:
        print(f"{'MUST  ' if x['level'] == 'must' else 'should'} [{x['slide']}] {x['problem']}")
    if a.times:
        for name, seconds in times:
            print(f'time  {name}: {seconds:.2f}s')
    print(f"\n{Path(a.deck).name}: {len(must)} must be fixed, {len(f) - len(must)} should be looked at.")
    if a.json:
        clean = [{k: v for k, v in x.items() if not k.startswith('_')} for x in f]
        Path(a.json).write_text(json.dumps(clean, ensure_ascii=False, indent=2),
                                encoding='utf-8')
    sys.exit(1 if must else 0)


if __name__ == '__main__':
    run(main)
