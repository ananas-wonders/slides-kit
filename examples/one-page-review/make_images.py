#!/usr/bin/env python3
"""Draw the two pictures for this example with the standard library only.

Run: python3 examples/one-page-review/make_images.py
It rewrites images/page.png (640x360, the one-page review with three parts)
and images/wall.png (640x360, the same page pinned to the wall before a meeting).
The three coloured parts match the callout points in deck.json.
"""
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
W, H = 640, 360
PAPER = (250, 248, 242)
TABLE = (66, 72, 80)
GREEN = (48, 118, 96)
AMBER = (194, 120, 40)
BLUE = (52, 86, 154)
INK = (32, 36, 42)
MUTED = (176, 180, 182)


def write_png(path, width, height, pixels):
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(pixels[x + y * width])

    def chunk(kind, data):
        body = kind + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 0xffffffff)

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + chunk(b'IEND', b''))
    path.write_bytes(png)


def canvas(width, height, colour):
    return [colour] * (width * height)


def rect(px, width, height, x0, y0, x1, y1, colour):
    x0, x1 = max(0, int(x0)), min(width, int(x1))
    y0, y1 = max(0, int(y0)), min(height, int(y1))
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            px[row + x] = colour


def ellipse(px, width, height, cx, cy, rx, ry, colour):
    for y in range(max(0, int(cy - ry)), min(height, int(cy + ry) + 1)):
        for x in range(max(0, int(cx - rx)), min(width, int(cx + rx) + 1)):
            dx = (x - cx) / rx
            dy = (y - cy) / ry
            if dx * dx + dy * dy <= 1:
                px[x + y * width] = colour


def draw_page_sheet(px, width, height, x0, y0, x1, y1, compact=False):
    rect(px, width, height, x0, y0, x1, y1, PAPER)
    rect(px, width, height, x0 + 6, y0 + 6, x1 - 6, y0 + 10, MUTED)
    inner_x0, inner_x1 = x0 + 18, x1 - 18
    span = y1 - y0
    bands = [
        (GREEN, y0 + span * 0.12, y0 + span * 0.37),
        (AMBER, y0 + span * 0.43, y0 + span * 0.68),
        (BLUE, y0 + span * 0.74, y0 + span * 0.91),
    ]
    for colour, top, bottom in bands:
        rect(px, width, height, inner_x0, top, inner_x1, bottom, colour)
        line_y = top + (bottom - top) * 0.34
        while line_y < bottom - 5:
            left = inner_x0 + 12
            right = inner_x1 - (40 if compact else 80)
            rect(px, width, height, left, line_y, right, line_y + 3, PAPER)
            line_y += 9 if compact else 12


def make_page(path):
    px = canvas(W, H, TABLE)
    draw_page_sheet(px, W, H, 44, 20, 596, 340)
    write_png(path, W, H, px)


def make_wall(path):
    px = canvas(W, H, (214, 214, 206))
    rect(px, W, H, 0, 300, W, H, (164, 154, 138))
    # whiteboard with frame and tray
    rect(px, W, H, 96, 28, 544, 306, (72, 78, 86))
    rect(px, W, H, 108, 40, 532, 294, (248, 249, 246))
    rect(px, W, H, 150, 296, 490, 306, (72, 78, 86))
    draw_page_sheet(px, W, H, 140, 58, 500, 278, compact=True)
    # pin at the top of the sheet
    ellipse(px, W, H, 320, 58, 8, 8, INK)
    # clock on the wall to the right
    ellipse(px, W, H, 580, 82, 30, 30, INK)
    ellipse(px, W, H, 580, 82, 24, 24, PAPER)
    rect(px, W, H, 579, 64, 583, 84, INK)
    rect(px, W, H, 580, 80, 598, 84, INK)
    # a table edge and two mugs below the board
    rect(px, W, H, 40, 312, W - 40, 326, (120, 96, 72))
    rect(px, W, H, 66, 292, 104, 312, (188, 76, 60))
    rect(px, W, H, 536, 292, 574, 312, (72, 114, 166))
    write_png(path, W, H, px)


if __name__ == '__main__':
    make_page(HERE / 'images' / 'page.png')
    make_wall(HERE / 'images' / 'wall.png')
    print('wrote images/page.png and images/wall.png')
