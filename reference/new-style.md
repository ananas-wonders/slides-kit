# Adding a style

A style is a folder `styles/<name>/` with `style.css`, `types.css`, `brand.css`, `style.js`, `DESIGN.md` and `fonts/` (`fonts.json`, `scripts.json`, the font files and the licences). `vote.css` is optional; some styles have it. The build finds any folder that has `style.css`. Copy the closest style, rename the folder, set `KIT.style.name` to the new name and update `DESIGN.md`.

## 1. Tokens and the brand colour

Define these tokens on `#stage`:

| Token | Use |
|---|---|
| `--bg` | Ground. |
| `--ink` | Main text. |
| `--sub` | Secondary text, captions and sources. |
| `--line` | Rules, borders and dividers. |
| `--hi` | Highlight fill, written as `var(--brand, <fallback>)`. |
| `--hit` | Highlight text and outline on light grounds, `var(--brand-ink, <fallback>)`. |
| `--onhi` | Text and icons on a highlight fill, `var(--brand-on, <fallback>)`. |
| `--bar` | Neutral chart bar. |
| `--panel` | Panels, cards and the reading surface. |
| `--focus` | Focus ring. |
| `--focus-halo` | Contrasting halo around the focus ring. |
| `--mono` | Monospace face for code slides. |
| `--foot` | Footer band: `0px`, `56px` for one line or `88px` for a long footer, set by the engine on `#stage`. Add it to every bottom edge and the timeline. Cover, thanks and section slides set it to 0. |
| `--c1` to `--c4` | Four chart series colours, clearly different from each other and from `--hi`. |
| `--ct1` to `--ct4` | The same four colours, dark or light enough for text (4.5:1 on the grounds). |

The build sets on `#stage`: `--brand`, `--brand-ink` (readable on light grounds), `--brand-lit` (readable on dark grounds), `--brand-on` (text on the brand fill), `--brand-hi` and `--brand-on-hi` (the highlight pair), `--brand-soft-editorial` and `--brand-soft-ink`, and `--brand-series-1` to `--brand-series-4`. One set per style is also written: `--brand-lit-<name>` (dark grounds), `--brand-ink-<name>` (light grounds), `--brand-btn-<name>` and `--brand-btn-ink-<name>` (the Edit panel's main button), `--brand-mark-<name>` and `--brand-mark-ink-<name>` (the highlight mark). Point your tokens at them with your own default, for example `--hi:var(--brand,#D23B22)`, `--hit:var(--brand-ink,#D23B22)`, `--onhi:var(--brand-on,#FFFFFF)` and on dark grounds `--hi:var(--brand-lit-<name>,var(--brand-lit,#FF7A5C))`. Keep every highlight hex in the token defaults only, never elsewhere in `style.css` or in `style.js`.

Add your dark, light and panel grounds to `DARK_GROUNDS`, `LIGHT_GROUNDS`, `PANEL_GROUNDS`, `_GROUND_LABEL` and (when `--bg` is not a literal hex) `_GROUND_FALLBACK` in `scripts/kit/brand.py`. `tests/unit/test_brand.py` checks these tables against the token block at the top of `style.css` and requires `var(--brand-lit` in the style, so add the style and run that test after the first draft.

## 2. Layout, direction, contrast and focus

- Use logical properties: `inset-inline-start` and `inset-inline-end`, `margin-inline-start`, `padding-inline`, `border-inline-start`, `text-align:start` and `text-align:end`. Keep charts and code left to right and isolate their labels.
- Only a style's own drawings mirror in right-to-left decks. The engine marks them `svg.art-own` (cover, section, mark, style art, slider knob). Photos, custom drawings, vote drawings, text, numbers, clocks, ticks, logos and callout points never mirror. Write Arabic line heights and letter spacing rules for your fonts.
- Text contrast is 4.5:1, or 3:1 from 40 px. The four series must differ from each other and from `--hi` as marks and as labels. Never show state by colour alone: a winning vote, correct quiz option, highlighted bar, line or point needs a tick, outline, hatch, underline or weight too. Vote percentages must keep 4.5:1 at every share from 0 to 100% and under any brand fill.
- Focus ring: `#stage :focus-visible` must be visible on every ground, at least 3 px wide, and at least 3:1 against the ground. Use `--focus` for the outline and a contrasting halo (`--focus-halo`) in a `box-shadow`; check it on light, dark, brand and highlight grounds.
- `@media (prefers-reduced-motion: reduce)` stops your own transitions and animations; the engine stops its own. Check that the slide settles with no running animations.

## 3. Hooks in style.js

`KIT.style` is read by the engine:

- `name` (style folder name), `pace` (milliseconds between reveal steps, default 900), `stroke` and `cap` (icon line width and end), `knob` (explore handle HTML), `glow` (glow on chart lines).
- `bar(x, y, w, h, colour, dir, delay, row)`: optional custom chart bar; `dir` is `"y"` (up and down) or `"x"` (sideways), `colour` is `var(--hi)`, `var(--bar)` or `var(--c1)` to `var(--c4)`, and `row` is the data row. Use it to add a shape cue on highlighted bars.
- `chart`: `size` (base label size in px; bars default 30, lines default 28), `stroke` (line width px, default 6), `dot` (marker base; radius is `dot/2` clamped to 6 to 11 px, default 14), `width` (bar width as a fraction of the column, up to 260 px, default 0.62) and `axis` (axis stroke px, default 3).
- `ownNumbers`: set true when your `fit(el)` sizes `.val` and `.one .big b` itself; otherwise the engine shrinks them. `fit(el)` returns true when it handled an element.
- `ownCards`: a selector such as `'.pts'` when your style sizes the headings of these cards itself; the engine then shrinks only their text.
- `each(el, slide, i, L)` runs on every layout pass; `enter(el, slide, stage)` runs when a slide appears.
- `cover(slide, D, end)` draws cover art (`end` is true for thanks), `section(slide, D)` draws section art, `mark(slide)` draws the default statement art, and `art` is a named drawing map checked after `KIT_ART`.
- Drawing helpers decks call: `person(x, y, height, colour)` with `y` on the ground, and `desk(x, y, size)`.

## 4. Cover every slide type and feature

Lay out all 19 types: `cover`, `section`, `statement`, `points`, `number`, `compare`, `chart`, `explore`, `quiz`, `vote`, `steps`, `picture`, `custom`, `thanks`, `table`, `quote`, `break`, `code`, `callouts`. Also:
- photos: `.photo`, `.fit-auto`, `.fit-cover`, `.fit-contain`, `.whole`; and `.art-own` for your own drawings;
- compare and tables: the engine puts class `hi` on the chosen compare side (field `hi`: `a`, `b` or `none`, default `b`), on a highlighted table row (`tr.hi`) or column cells (`td.hi`, `th.hi`);
- quiz and vote marks: `.opts li.ok` and its marks, `.vo.win` and `.vwin` ("Most votes");
- brand markup: `.brand-logo-hero` (cover and thanks), `.brand-corner` with `.brand-corner-logo` or `.brand-corner-long`, `.brand-foot`, `.brand-logo-mini`, `.brand-plate`, `.brand-img`; the footer band `--foot` above;
- the explore slider and readout, quiz clock and marks, vote bars and verdict, table decimals and highlights, code in `--mono` with highlighted lines, break timer and buttons, callout frame and list, timeline `#tl`, the help, jump, edit and practice panels, and print.

The rules for the newer slide types are in the style's `types.css`, those for logo and footer in its `brand.css`; both are required. A `vote.css` is optional. The build loads `styles/<name>/<part>.css` right after `engine/css/NN-<part>.css` (for example `types.css` after `60-types.css`, `vote.css` after `44-vote.css`, `brand.css` after `70-brand.css`). Copy these files from your closest style and rename the selector `#stage.style-<name>` in them. Without them tables and callouts fall back to 16 px text and brand logos collide with text. `style.css` loads last, so its rules win.

## 5. Fonts and licences

- `fonts/fonts.json` lists the Latin faces: `file`, `family` and `weight` are required; `style` (default normal), `ext` (extended Latin file) and `extra` (raw CSS declarations such as `font-stretch:50% 150%;`) are optional. Include a mono face (for example Noto Sans Mono 400) and use it as `--mono` for code slides. Do not list Arabic files here.
- `fonts/scripts.json` holds `{"arabic": [{file, family, weight, style, range, extra?}]}` with Arabic-only woff2 files (no ASCII; include the Arabic block, Supplement where available, presentation forms, digits and punctuation). The build embeds these faces only when a deck has Arabic letters and cuts them to the characters used. `style:"normal"`; `range` is the CSS `unicode-range`.
- Keep a licence beside each family's fonts named `<family-lowercase-with-hyphens>-LICENSE.txt`, with the copyright line first. For the open fonts used here it contains the SIL Open Font License, Version 1.1. If a licence reserves a font name, add the family to `NEUTRAL_FAMILIES` and `NEUTRAL_POSTSCRIPT` in `scripts/kit/fonts.py`.
- Add the style's font ranges to `coverage` in `scripts/kit/languages.json` with `build_coverage` from `scripts/kit/languages.py`. Run `python3 -m scripts.kit.languages` from the kit folder where fontTools is installed to print it. Without this entry the build warns that every letter is missing.
- Without fontTools and brotli the whole fonts are embedded, so files are larger. Both are optional.

## 6. Register and prove it

Add the style to `scripts/picker.py` (`ABOUT`), `scripts/kit/brand.py` (`DARK_GROUNDS`, `LIGHT_GROUNDS`, `PANEL_GROUNDS`, `_GROUND_LABEL`, and `_GROUND_FALLBACK` when needed), `scripts/kit/languages.json` (`coverage`) and the style tables in `tests/` (`tests/unit/test_w1_fonts.py` `EXPECTED` fails until updated; several browser tests list the six styles by hand). Add `tests/browser/test_style_<name>.py` beside the other style tests.

The test decks are `tests/decks/full` (every type at the schema limits, with a brand), `tests/decks/full-ar` (the same in Arabic, right to left, with an Arabic brand) and `tests/decks/small` (every type with the smallest content). They are played in every style by `tests/browser/test_fix_rehearse.py`; each must have 0 findings. Build and rehearse them, and the older types and brand decks, from the kit folder:

```sh
python3 scripts/build.py tests/decks/full --style <name> -o out/full.html
python3 scripts/rehearse.py out/full.html
python3 scripts/build.py tests/decks/full-ar --style <name> -o out/full-ar.html
python3 scripts/rehearse.py out/full-ar.html
python3 scripts/build.py tests/decks/small --style <name> -o out/small.html
python3 scripts/rehearse.py out/small.html
python3 scripts/build.py tests/decks/types --style <name> -o out/types.html
python3 scripts/rehearse.py out/types.html
python3 scripts/build.py tests/decks/brand --style <name> -o out/brand.html
python3 scripts/rehearse.py out/brand.html
```

Each rehearsal must say `0 must be fixed, 0 should be looked at`. Run `python3 tests/run.py --only <name>` to play every example and the test decks in your style, plus `python3 tests/run.py --only test_repeated_marks`, `python3 tests/run.py --only test_focus_ring_has_focus_token_and_second_ring` and `python3 tests/run.py --only test_reduced_motion_finishes_at_once_in_every_style`. Run `python3 -m unittest tests.unit.test_brand tests.unit.test_fonts` too. A style is ready when the limits fit, in both directions, with and without a brand, these checks pass, and it looks like its own idea: a new colour on an old layout is an accent, not a style.
