#!/usr/bin/env python3
"""Rebuild a deck when its files change and refresh a preview on the same slide.

  python scripts/watch.py my-deck [--style bureau] [-o out/file.html]

Keep this running while editing deck.json, facts.json, custom files or images.
Open the printed http://127.0.0.1:PORT/ address in a browser. A build error is shown
in the terminal and above the last good deck; the finished HTML file stays clean.
Stop with Ctrl+C.
"""
import argparse
import errno
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import KitError, need_folder, run  # noqa: E402

POLL = 0.15
SETTLE = 0.12
IGNORE_DIRS = {'out', 'shots', 'style-picker', '__pycache__', '.git'}

WRAPPER = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Deck preview</title>
<style>
html,body{margin:0;height:100%}
body{font:14px/1.4 system-ui,sans-serif;display:flex;flex-direction:column;background:#111}
[hidden]{display:none!important}
#error{background:#7a1f1f;color:#fff;padding:10px 14px;white-space:pre-wrap;flex:none}
#deck{flex:1;width:100%;border:0;background:#000}
#empty{padding:36px;color:#333;background:#fff;flex:1}
</style></head><body>
<div id="error" hidden></div>
<iframe id="deck" title="Deck preview" allowfullscreen hidden></iframe>
<div id="empty">Waiting for a good build.</div>
<script>
(() => {
  const frame = document.getElementById('deck');
  const bar = document.getElementById('error');
  const empty = document.getElementById('empty');
  let version = 0;
  let place = location.hash || '';
  let lastError = '';
  function readPlace() {
    try { const h = frame.contentWindow.location.hash; if (h) place = h; } catch (e) {}
  }
  function showDeck() {
    readPlace();
    frame.hidden = false;
    empty.hidden = true;
    frame.src = '/deck.html?v=' + version + place;
  }
  frame.addEventListener('load', () => setTimeout(() => {
    readPlace();
    try { if (place) history.replaceState(null, '', place); } catch (e) {}
  }, 80));
  async function poll() {
    try {
      const r = await fetch('/status', {cache: 'no-store'});
      const d = await r.json();
      if (d.error) {
        if (d.error !== lastError) {
          lastError = d.error;
          bar.textContent = 'Build failed:\\n' + d.error;
        }
        bar.hidden = false;
        if (d.has_deck) {
          empty.hidden = true;
          if (frame.hidden) { frame.hidden = false; frame.src = '/deck.html?v=' + d.version + place; }
        } else {
          frame.hidden = true;
          empty.hidden = false;
          empty.textContent = 'The deck has not built yet. Fix the problem above and save.';
        }
      } else {
        if (lastError) { lastError = ''; bar.hidden = true; }
        if (d.version !== version) {
          readPlace();
          version = d.version;
          showDeck();
        } else if (d.has_deck && frame.hidden) {
          showDeck();
        }
      }
    } catch (e) {}
    setTimeout(poll, 250);
  }
  poll();
})();
</script></body></html>
"""


def snapshot(folder, ignore):
    """Return a map of file names to (mtime, size), skipping output folders."""
    out = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith('.')]
        for name in files:
            if name.startswith('.'):
                continue
            path = Path(root) / name
            try:
                if path.resolve() in ignore:
                    continue
                stat = path.stat()
            except OSError:
                continue
            out[path.relative_to(folder).as_posix()] = (stat.st_mtime_ns, stat.st_size)
    return out


_FONT_CACHE = {}
_FONT_ORIGINAL = None


def _fast_fonts():
    """Cache the embedded font CSS per style and character set inside watch.

    A typical text edit uses the same characters, so the CSS is unchanged and the
    rebuild takes a fraction of the time. New characters still run the real subsetter.
    """
    global _FONT_ORIGINAL
    import kit.page as page
    if _FONT_ORIGINAL is None:
        _FONT_ORIGINAL = page.font_css
    original = _FONT_ORIGINAL
    if getattr(page.font_css, '_watch_cached', False):
        return

    def chars_key(text):
        # font_css always includes printable ASCII, so ASCII edits keep the same key
        chars = set(text) | set(text.upper()) | set(map(chr, range(32, 127)))
        chars |= set('\u2212\u2019\u2018\u201c\u201d\u2013\u2026\u00a0\u00d7\u00b7%')
        return frozenset(c for c in chars if ord(c) > 31)

    def cached(style, text):
        key = (style, chars_key(text))
        if key not in _FONT_CACHE:
            if len(_FONT_CACHE) >= 12:
                _FONT_CACHE.pop(next(iter(_FONT_CACHE)))
            _FONT_CACHE[key] = original(style, text)
        return _FONT_CACHE[key]

    cached._watch_cached = True
    page.font_css = cached


def rebuild(folder, style, out, state, lock):
    import build as build_mod
    _fast_fonts()
    started = time.monotonic()
    try:
        path = Path(build_mod.build(folder, style=style, out=out))
        elapsed = time.monotonic() - started
        with lock:
            state['html'] = path
            state['version'] += 1
            state['error'] = None
            state['built'] = time.strftime('%H:%M:%S')
        size = path.stat().st_size // 1024 if path.exists() else 0
        print(f'Built {path} ({size} KB) in {elapsed:.2f}s', flush=True)
    except KitError as error:
        message = str(error)
        with lock:
            state['error'] = message
        print(f'Build failed: {message}', file=sys.stderr, flush=True)
    except Exception as error:
        message = f'{type(error).__name__}: {error}'
        with lock:
            state['error'] = message
        print(f'Build failed: {message}', file=sys.stderr, flush=True)


def watch_loop(folder, style, out, state, lock, stop, ignore):
    last = snapshot(folder, ignore)
    while not stop.is_set():
        time.sleep(POLL)
        if stop.is_set():
            break
        current = snapshot(folder, ignore)
        if current == last:
            continue
        deadline = time.monotonic() + SETTLE
        while time.monotonic() < deadline:
            time.sleep(0.04)
            newest = snapshot(folder, ignore)
            if newest != current:
                current = newest
                deadline = time.monotonic() + SETTLE
        if stop.is_set():
            break
        last = current
        rebuild(folder, style, out, state, lock)


def make_handler(state, lock):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def _send(self, code, content_type, body):
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            path = urlparse(self.path).path
            if path == '/':
                self._send(200, 'text/html; charset=utf-8', WRAPPER.encode('utf-8'))
                return
            if path == '/status':
                with lock:
                    html_path = state.get('html')
                    has_deck = bool(html_path and Path(html_path).is_file())
                    payload = {
                        'version': state['version'],
                        'error': state.get('error') or '',
                        'has_deck': has_deck,
                        'built': state.get('built') or '',
                    }
                self._send(200, 'application/json; charset=utf-8',
                           json.dumps(payload).encode('utf-8'))
                return
            if path == '/deck.html':
                with lock:
                    html_path = state.get('html')
                    error = state.get('error')
                if html_path and Path(html_path).is_file():
                    self._send(200, 'text/html; charset=utf-8', Path(html_path).read_bytes())
                else:
                    text = f'Build failed: {error}' if error else 'Waiting for the first build.'
                    self._send(503, 'text/plain; charset=utf-8', text.encode('utf-8'))
                return
            self._send(404, 'text/plain; charset=utf-8', b'Not found')

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('deck')
    parser.add_argument('--style')
    parser.add_argument('-o', '--out')
    parser.add_argument('--port', type=int, default=0, help='default: a free port')
    args = parser.parse_args(argv)
    folder = need_folder(args.deck, 'Deck folder')
    state = {'version': 0, 'html': None, 'error': None, 'built': ''}
    lock = threading.Lock()
    ignore = set()
    if args.out:
        out_path = Path(args.out)
        ignore.add(out_path.resolve())
        ignore.add((out_path.parent / 'notes.md').resolve())
        ignore.add((out_path.parent / 'open.md').resolve())
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(state, lock))
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            raise KitError(
                f'Port {args.port} is already in use.',
                hint='Omit --port for a free port or choose another.') from None
        raise KitError(
            f'Could not start the preview server on port {args.port}: '
            f'{error.strerror or error}') from None
    server.daemon_threads = True
    port = server.server_address[1]
    rebuild(folder, args.style, args.out, state, lock)
    stop = threading.Event()
    watcher = threading.Thread(
        target=watch_loop,
        args=(folder, args.style, args.out, state, lock, stop, ignore),
        daemon=True)
    watcher.start()
    print(f'Watching {folder}', flush=True)
    print(f'Preview: http://127.0.0.1:{port}/', flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print('', flush=True)
    finally:
        stop.set()
        server.server_close()
        print('Stopped.', flush=True)
    return 0


if __name__ == '__main__':
    run(main)
