"""Final fix round, lane styles-c (bureau, night-line).

Browser checks for the two confirmed faults:
- bureau number slide with a source: the huge number line descends onto the source;
- bureau cover/thanks with a square brand logo: the names float far from the logo, small.
"""
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import helpers

STYLES = ('bureau', 'night-line')


def square_logo_png():
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise unittest.SkipTest('Pillow is not installed')
    im = Image.new('RGBA', (600, 600), (20, 40, 90, 255))
    draw = ImageDraw.Draw(im)
    draw.ellipse((80, 80, 520, 520), outline=(240, 220, 140, 255), width=40)
    draw.rectangle((220, 250, 380, 420), fill=(240, 220, 140, 255))
    buf = io.BytesIO()
    im.save(buf, format='PNG')
    return buf.getvalue()


def number_deck(style, arabic=False):
    if arabic:
        slide = {'id': 'ask', 'type': 'number', 'title': 'ما نطلبه من المجلس',
                 'number': '€9,000', 'unit': '',
                 'text': 'يشتري الرف الأول وسنة من التصليحات وباباً أمامياً يُغلق.',
                 'source': 'رقم تجريبي لهذا العرض'}
        return {'title': 'المطلب', 'style': style, 'lang': 'ar', 'dir': 'rtl',
                'locale': 'ar-EG',
                'sections': [{'title': 'القسم', 'slides': [slide]}]}
    slide = {'id': 'ask', 'type': 'number', 'title': 'What we need from you',
             'number': '€9,000', 'unit': '',
             'text': 'buys the first shelf, a year of repairs and a front door that locks',
             'source': 'Invented for this sample deck'}
    return {'title': 'The ask', 'style': style, 'lang': 'en',
            'sections': [{'title': 'One', 'slides': [slide]}]}


def cover_deck(style, arabic=False):
    brand = {
        'accent': '#214E8A', 'logo': 'images/logo.png', 'logo_alt': 'Square sample mark',
        'footer': 'Hollowbrook Town Council',
    }
    if arabic:
        data = {'title': 'أبقِ الحافلة الليلية\nتعمل', 'subtitle': 'ما أظهرته أربعة أشهر من التجربة.',
                'event': 'لجنة النقل', 'names': ['سميرة العلي', 'دانا عمر'], 'style': style,
                'lang': 'ar', 'dir': 'rtl', 'locale': 'ar-EG', 'brand': 'brand.json',
                'sections': [{'title': 'القسم', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'right': 'الخميس'},
                    {'id': 'thanks', 'type': 'thanks', 'title': 'شكراً', 'text': 'أسئلة؟'}]}]}
    else:
        data = {'title': 'Keep the N14\nnight bus running',
                'subtitle': 'What four months of trial showed, and what we ask of the council',
                'event': 'Hollowbrook Town Council · Transport Committee',
                'names': ['Sam Ellery', 'Dan Okafor'], 'style': style,
                'brand': 'brand.json',
                'sections': [{'title': 'The ask', 'slides': [
                    {'id': 'cover', 'type': 'cover', 'right': 'Thursday'},
                    {'id': 'thanks', 'type': 'thanks', 'title': 'Thank you', 'text': 'Questions?'}]}]}
    files = {'brand.json': json.dumps(brand),
             'images/logo.png': square_logo_png()}
    return data, files


class FinalStylesCTest(unittest.TestCase):
    def test_number_and_source_keep_a_clear_gap(self):
        for style in STYLES:
            for arabic in (False, True):
                with self.subTest(style=style, arabic=arabic):
                    with helpers.built(number_deck(style, arabic), style=style) as html:
                        with helpers.opened(html) as deck:
                            index = deck.page.evaluate(
                                'KIT.L.findIndex(s => s.id === "ask")')
                            deck.page.evaluate('(i) => KIT.show(i, {full: true})', index)
                            deck.page.wait_for_timeout(250)
                            boxes = deck.page.evaluate("""() => {
                              const el = document.querySelector('.slide.on');
                              const k = document.getElementById('stage')
                                .getBoundingClientRect().width / 1920;
                              const rect = e => {
                                const r = e.getBoundingClientRect();
                                return {t: r.top / k, b: r.bottom / k};
                              };
                              const num = el.querySelector('.one .big b');
                              return {num: rect(num), big: rect(el.querySelector('.one .big')),
                                src: rect(el.querySelector('.src'))};
                            }""")
                            gap = boxes['src']['t'] - boxes['num']['b']
                            self.assertGreaterEqual(
                                gap, 12,
                                f'{style} number ink reaches its source: gap {gap:.1f}px {boxes}')
                            self.assertGreater(boxes['num']['b'], boxes['big']['t'])

    def test_square_logo_names_sit_beside_and_are_large(self):
        for arabic in (False, True):
            with self.subTest(arabic=arabic):
                data, files = cover_deck('bureau', arabic)
                with helpers.built(data, files=files, style='bureau') as html:
                    with helpers.opened(html) as deck:
                        for sid in ('cover', 'thanks'):
                            index = deck.page.evaluate(
                                '(sid) => KIT.L.findIndex(s => s.id === sid)', sid)
                            deck.page.evaluate('(i) => KIT.show(i, {full: true})', index)
                            deck.page.wait_for_timeout(350)
                            info = deck.page.evaluate("""() => {
                              const el = document.querySelector('.slide.on');
                              const k = document.getElementById('stage')
                                .getBoundingClientRect().width / 1920;
                              const rect = s => {
                                const e = el.querySelector(s);
                                if (!e) return null;
                                const r = e.getBoundingClientRect();
                                return {l: r.left / k, t: r.top / k,
                                  r: r.right / k, b: r.bottom / k};
                              };
                              const names = el.querySelector('.names');
                              return {names: rect('.names'), logo: rect('.brand-logo-hero'),
                                fs: parseFloat(getComputedStyle(names).fontSize),
                                dir: getComputedStyle(el).direction};
                            }""")
                            names, logo = info['names'], info['logo']
                            self.assertIsNotNone(names, f'{sid}: no names')
                            self.assertIsNotNone(logo, f'{sid}: no logo')
                            self.assertGreaterEqual(
                                info['fs'], 32, f'{sid}: names are still small {info}')
                            # the two share the bottom band and sit close beside each other
                            self.assertGreater(
                                min(names['b'], logo['b']) - max(names['t'], logo['t']), 0,
                                f'{sid}: names and logo are not on the same band {info}')
                            if info['dir'] == 'rtl':
                                gap = logo['l'] - names['r']
                            else:
                                gap = names['l'] - logo['r']
                            self.assertGreaterEqual(gap, 16, f'{sid}: names touch the logo {info}')
                            self.assertLessEqual(
                                gap, 140, f'{sid}: names float far from the square logo {info}')
                            self.assertGreaterEqual(names['l'], -2)
                            self.assertLessEqual(names['r'], 1922)
                            self.assertGreaterEqual(names['t'], 0)
                            self.assertLessEqual(names['b'], 1082)


if __name__ == '__main__':
    unittest.main()
