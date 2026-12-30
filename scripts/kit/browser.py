"""One way to open a finished deck in Chromium.

`open_deck` opens the file and waits for it to be ready, `slides` lists every slide
(index, id, type, main/backup), and `finished` shows a slide in its finished state and
returns when the page is truly still (no running animation, two frames drawn).
"""
import shutil
import sys
from contextlib import asynccontextmanager

from .errors import KitError, need_file, require

START_TIMEOUT = 8000
SYSTEM_BROWSERS = ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable',
                   'chrome', 'microsoft-edge')


def system_browser():
    """Return the path of a Chromium-like browser that is already installed, or None."""
    return next((path for path in map(shutil.which, SYSTEM_BROWSERS) if path), None)


def launch_choices():
    """Ways to start Chromium, best first: Playwright's own, then one already installed."""
    path = system_browser()
    return [{}] + ([{'executable_path': path}] if path else []) + [{'channel': 'chrome'},
                                                                   {'channel': 'msedge'}]

STILL_JS = """async () => {
  const frame = () => new Promise(resolve => requestAnimationFrame(() => resolve()));
  const settleAnims = () => {
    const anims = document.getAnimations ? document.getAnimations() : [];
    for (const anim of anims) {
      try {
        const timing = anim.effect && anim.effect.getTiming ? anim.effect.getTiming() : {};
        if (Number.isFinite(timing.iterations)) {
          if (anim.playState !== 'finished') anim.finish();
        } else if (anim.playState === 'running') {
          anim.pause();
        }
      } catch (_) {}
    }
  };
  await frame();
  await frame();
  for (let n = 0; n < 12; n++) {
    settleAnims();
    let playing = false;
    try { if (window.KIT && typeof KIT.state === 'function') playing = !!KIT.state().playing; }
    catch (_) {}
    const running = (document.getAnimations ? document.getAnimations() : [])
      .some(a => a.playState === 'running');
    if (!playing && !running) break;
    await frame();
  }
  settleAnims();
  await frame();
  await frame();
}"""


class Deck:
    """An open deck page and the page errors seen while it ran."""

    def __init__(self, page):
        self.page = page
        self.errors = []


def require_playwright(purpose='Opening a deck in a browser'):
    """Import Playwright, or stop with one clear install command."""
    return require('playwright.async_api', 'playwright', purpose)


@asynccontextmanager
async def open_browser():
    """Start Chromium, or explain how to install Playwright or Chromium."""
    api = require_playwright()
    async with api.async_playwright() as playwright:
        browser = first = None
        for choice in launch_choices():
            try:
                browser = await playwright.chromium.launch(**choice)
                break
            except Exception as error:
                first = first or error
        if browser is None:
            detail = str(first).splitlines()[0] if str(first) else type(first).__name__
            raise KitError(
                f'Chromium is not available for Playwright: {detail}',
                hint=('Install Chromium for this Python:\n'
                      f'  {sys.executable} -m playwright install chromium'),
            )
        try:
            yield browser
        finally:
            await browser.close()


@asynccontextmanager
async def open_deck(path, width=1920, height=1080, reduced_motion=False, scale=1,
                    browser=None, on_page=None):
    """Open a deck file and wait until it is ready to show slides."""
    file = need_file(path, 'Deck file')
    if browser is None:
        async with open_browser() as own:
            async with open_deck(file, width=width, height=height,
                                 reduced_motion=reduced_motion, scale=scale,
                                 browser=own, on_page=on_page) as deck:
                yield deck
        return
    options = {'viewport': {'width': width, 'height': height}}
    if scale != 1:
        options['device_scale_factor'] = scale
    if reduced_motion:
        options['reduced_motion'] = 'reduce'
    context = await browser.new_context(**options)
    try:
        page = await context.new_page()
        deck = Deck(page)
        page.on('pageerror', lambda error: deck.errors.append(str(error)))
        if on_page:
            on_page(page)
        try:
            await page.goto(file.resolve().as_uri())
        except Exception as error:
            detail = str(error).splitlines()[0] if str(error) else type(error).__name__
            raise KitError(f'Could not open the deck: {file.name}', hint=detail) from None
        try:
            await page.wait_for_function('document.documentElement.dataset.ready',
                                         timeout=START_TIMEOUT)
        except Exception:
            message = (f'The deck did not start within {START_TIMEOUT // 1000} seconds: '
                       f'{file.name}')
            if deck.errors:
                message += f'. First page error: {deck.errors[0]}'
            raise KitError(message,
                           hint='Open the file in a browser to see what stops it.') from None
        yield deck
    finally:
        await context.close()


async def slides(page):
    """Return every slide as a list of dicts: i, id, type, main, backup, auto, number."""
    rows = await page.evaluate("""(() => {
      const L = KIT.L || [], MAIN = KIT.MAIN, els = KIT.els || [];
      return L.map((slide, i) => ({
        i,
        id: (els[i] && els[i].id) || slide.id || '',
        type: slide.type || '',
        main: i < MAIN,
        backup: i >= MAIN,
        auto: !!slide.auto,
        number: slide.n || 0
      }));
    })()""")
    return rows


async def still(page):
    """Wait until the current slide has no running animation and two frames were drawn."""
    await page.evaluate(STILL_JS)


async def finished(page, i):
    """Show slide i in its finished state and return when it is truly still."""
    await page.evaluate('(i) => KIT.show(i, {full: true})', i)
    await still(page)
