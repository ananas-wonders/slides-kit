# Drawings, photos and special parts

## Should there be a picture?
Yes, whenever the material describes one of these. A list of words is the weaker answer.

| The material says | Show |
|---|---|
| who reports to whom, who works with whom | people and lines; mark the one who matters |
| several views of one thing | the thing in the middle, the views around it |
| how much, what share, how many of ten | `chart`, or rows of small people or squares |
| a share of a whole in two or more groups | `chart` with `stack` |
| what comes when, and how long it takes | bars on a time line; mark the decision |
| a cycle that starts again | a ring with stops |
| a rule or a border | the two sides and the wall between them |
| too few or enough | the same group twice: one hidden, one shown |
| a tool nobody has seen yet | a simple sketch of its screen, with `example` on it |
| better wording, a better way | before and after with a real sentence (`compare` or `custom`) |

Decoration is not a picture: an icon in a corner, a skyline, people who only stand there. The styles already bring their own cover and section art; give the cover your own drawing when one image can carry the whole talk.

Facts stay true in a picture: draw counts and lengths from the numbers, and write "example" on anything invented.

## Make it in custom.js
Put drawings in `custom.js`:

```js
KIT_ART.shelf = (w, h, slide) => {
  const p = KIT.style.person, d = KIT.style.desk;
  return `<svg viewBox="0 0 700 760" width="${w}" height="${h}" role="img" aria-label="A person chooses a tool from a shared shelf">` +
    `<rect x="60" y="600" width="580" height="10" fill="var(--line)"/>` +
    d(90, 600, 120) +
    p(210, 600, 250, 'var(--ink)') +
    p(370, 600, 250, 'var(--hi)') +
    `<rect x="470" y="230" width="150" height="280" fill="var(--panel)" stroke="var(--ink)" stroke-width="6"/>` +
    `<path class="fx dr" data-s="2" pathLength="1" d="M545 230V150" stroke="var(--hit)" stroke-width="8" fill="none"/>` +
    `</svg>`;
};
```

Use `"art": "shelf"` on a `cover`, `statement`, `picture` or `thanks` slide, or on a vote option. `w` and `h` are the engine's space: 1100 by 1080 on cover and thanks, 640 by 700 on statement, the measured figure on picture, the option box on vote. Draw in a `viewBox` that fits and check the slide at full size.

- Use the style tokens so the drawing works in every style and follows the brand: `var(--ink)`, `var(--sub)`, `var(--line)`, `var(--bg)`, `var(--panel)`, `var(--hi)` for a brand fill, `var(--hit)` for brand text or an outline, `var(--onhi)` for text on a brand fill, and `var(--c1)` to `var(--c4)` for series. Never write a highlight hex anywhere: the build sets `--brand`, `--brand-ink`, `--brand-lit` and `--brand-on` from the deck accent, and the style points its tokens at them.
- `KIT.style.person(x, y, height, colour)` draws a person in the current style; `y` is the ground. **Always use it for people. Never draw your own, and never add arms, legs or faces:** they go wrong easily and do not match the style. Leave about 0.75 of the height between two people. Without a colour, people never take the highlight colour, so `var(--hi)` marks the one who matters. `KIT.style.desk(x, y, size)` draws a counter.
- Other `KIT.style` hooks the engine reads: `name` (style folder), `pace` (milliseconds between steps), `motion {gap, ms, far, ease, turn}` (time between two parts, length, distance in pixels, curve, and how a slide leaves: `fade`, `side` or `up`), `stroke` and `cap` (icon strokes), `knob` (explore handle HTML), `bar(x, y, w, h, colour, dir, delay, row)` with `dir` `"y"` or `"x"`, `glow` (chart line glow), `chart {size, stroke, dot, width, axis}`, `ownNumbers`, `ownCards`, `fit(el)`, `each(el, slide, i, L)`, `enter(el, slide, stage)`, `cover(slide, D, end)`, `section(slide, D)`, `mark(slide)` and `art` (named drawings checked after `KIT_ART`).
- An element with `class="fx" data-s="2"` appears at step 2. A path with `class="fx dr" data-s="2" pathLength="1"` appears and draws itself.
- Parts of one step arrive one after another by themselves, in the order you draw them, and open lines draw themselves. Draw a box first and then what is inside it: they arrive together. Use one step for each thing you say, and do not add delays of your own.
- **Let a thing travel.** Give the same person, box or shape the same `data-morph="name"` on two neighbouring slides, once on each: it moves from its old place and size to the new one. Use it when it really is the same thing: one person joins a team, a part grows out of the whole.
- Alt text: put `role="img" aria-label="..."` on the root `<svg>`, or `aria-hidden="true"` when it is decoration. Drawings have no deck field for alt; `image_alt` is for photos.
- When an `art` name is missing, the slide shows `art "name" not found`. A throw in a drawing or part turns that slide into its plain words and records `{slide, index, what, error}` in `KIT.problems`; the talk moves on.

## Photos
Use the photo fields, with no custom code:

```json
{"type": "picture", "title": "The workshop", "image": "images/team/photo one.jpg",
 "image_alt": "Six people around a workbench", "image_fit": "cover"}
```

`image`, `image_alt` and `image_fit` work on `picture`, `statement`, `cover`, `thanks` and `quote`; `callouts` needs `image` and `image_alt`. `image_alt` is a must whenever `image` is set. `image_fit` is `cover` (crop to fill) or `contain` (whole picture in a frame that follows it); without it, a picture is cropped only when at most about a fifth is lost, otherwise the whole picture is shown. The photo stays in the style's art slot, never full-bleed behind words. Use only photos the person owns or may use, and check faces and permission.

The build packs the photo into the HTML. It reads any file name and subfolder inside the deck folder, including spaces, brackets, accents and Arabic names, and refuses paths that leave the folder. It turns EXIF rotation upright, shrinks the long side to 1920 px (never enlarges), keeps PNG for transparency or 256 colours or fewer, saves other photos as JPEG at quality 85, converts colour profiles to sRGB and removes EXIF, GPS, XMP, IPTC, comments, text chunks, thumbnails and trailing data. A clean file stays byte for byte. SVG scripts and outside links are removed with a warning; comments, titles, metadata and editor data in an SVG are removed too, and an SVG without `width` and `height` gets the size of its `viewBox`. Without Pillow, JPEG and PNG metadata is still removed, but photos are not resized and rotation is not turned (with a warning); GIF and WebP are cleaned where possible and warn when hidden details remain; HEIC, AVIF and TIFF need converting or Pillow. The build prints a line such as `1 photo, 104 KB became 40 KB; location data removed from photo one.jpg`.

## Special parts
When no slide type fits (a small game, a map with places to press, a puzzle), use `"type": "custom"` with a `part`:

```js
KIT_PARTS.map = (slide, el) => {
  const pins = [...el.querySelectorAll('[data-pin]')];
  let at = 0;
  const show = () => pins.forEach((pin, i) => {
    pin.style.outline = i === at ? '6px solid var(--hit)' : 'none';
    pin.setAttribute('aria-pressed', i === at);
  });
  pins.forEach((pin, i) => pin.addEventListener('click', () => { at = i; show(); }));
  return {
    draw() { show(); },              // every layout pass
    reset() { at = 0; show(); },     // every time the slide opens
    next() {                         // Next, Space or Enter
      if (at >= pins.length - 1) return false;
      at += 1; show(); return true;
    },
    full() { at = pins.length - 1; show(); }, // returning to the slide
    key(event) {                     // runs before the talk keys
      if (event.key !== 'm' && event.key !== 'M') return false;
      at = (at + 1) % pins.length; show(); return true;
    }
  };
};
```

Hooks a part may return: `draw`, `reset`, `ready` (once when the reveal settles), `intro(done)` (after the steps; call `done()`), `end` (finish motion at once), `next` (return true when the press was used), `full`, `leave` (stop clocks and listeners), `nudge(d)` (the `+` and `-` keys, `d` is 1 or -1), `key(event)` and `says()` (a word key or text for what the next press will do, shown in the presenter window; return `''` when it moves to the next slide). `gate: true` marks a slide whose next press reveals an answer or result; add `rev` to `el` when revealed. `key(event)` runs before the talk keys, also for held keys, and never for keys typed in a field, in an open panel, or with Ctrl, Meta or Alt; return true only for keys you used. Custom names join the engine's part registry before slides build, so do not reuse a built-in type name such as `chart` or `picture`. A part that throws during setup or a hook turns its slide into plain words, records the error in `KIT.problems` and the talk moves on; `leave` still runs.

Rules: it has to work with the mouse, with touch, and with **Space** alone. A presenter who never touches it must still be able to finish the talk. Mark areas that take clicks with `data-live`, so that a click there does not turn the page. Store nothing.

## Right to left, and what never to mirror
The art slot moves to the free side in an RTL deck through logical properties. The engine does not flip your drawing: only a style's own drawings (marked `svg.art-own`) may mirror, and custom drawings and vote drawings are kept as drawn. Never mirror text, numbers, clocks, ticks, logos, photos, screenshots or callout points. Mirror only a shape that points or leaves room for text.

## Make it good
1. **Write down real sizes first.** Look them up. If a lorry is 12 metres and a person 1.7, the person is one seventh of the lorry.
2. **Start from two or three big simple shapes**, then add only the details that tell people what it is.
3. **Use one light, one line width, one kind of corner.** Shadows and gradients rarely help.
4. **Connect things properly.** Cables have two ends. Hands touch what they hold. Everything stands on something.
5. **People have no faces.** Calm figures, all the same family, different heights are enough.
6. **Look at it at full size, alone**, and ask: what would a stranger call this? If the answer takes longer than a second, draw it again from another side, or use a chart, an icon or words.
7. **Two bad tries mean the idea is wrong**, not the details. Change the idea.

Avoid: logos, brand products, mascots, film or game characters, copies of artworks, real people. Draw a generic console, phone or car with your own shape. Things that repeat in a row, such as memory chips, easily look like teeth. Look twice.
