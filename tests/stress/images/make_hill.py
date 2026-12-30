"""Generate tests/stress/images/hill.jpg, a 1200 by 700 test picture.

The drawing is made in-house for slides-kit tests and is covered by the project
licence (MIT). It has no camera data and no hidden metadata.

Run: python tests/stress/images/make_hill.py [output.jpg]
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def make_hill(path):
    width, height = 1200, 700
    image = Image.new('RGB', (width, height), (148, 178, 198))
    draw = ImageDraw.Draw(image)
    draw.ellipse((860, 70, 1020, 230), fill=(245, 230, 170))
    draw.polygon([(140, 470), (470, 190), (800, 470)], fill=(74, 92, 112))
    draw.polygon([(560, 470), (850, 250), (1120, 470)], fill=(52, 70, 90))
    draw.rectangle((0, 470, width, height), fill=(126, 140, 96))
    draw.ellipse((60, 520, 240, 620), fill=(108, 122, 82))
    image.save(path, 'JPEG', quality=88, optimize=True)


if __name__ == '__main__':
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('hill.jpg')
    make_hill(target)
    print(target)
