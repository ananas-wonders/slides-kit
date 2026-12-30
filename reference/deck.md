# Fields of deck.json, facts.json and brand.json

Everything a person can write in the three files. Check it with `python3 scripts/lint.py my-deck`.
The checks report a **must** (fix it) or a **should** (fix it or have a reason); both words are used that way below.
Types: text, number, whole number, true/false, list, object; a choice is written `a | b`.
Text shown on slides takes `**bold**`, `\n` and `{{fact}}` from facts.json (the fact's `show`, else its `value`); `code`, `html` and formulas take `{{fact}}`, without bold or line breaks.
Fields starting `x_` are private: allowed in every object, ignored by checks and the engine.

## Smallest deck

```json
{
  "title": "One shared queue",
  "subtitle": "A small change that shortens every wait",
  "event": "Team day 2026",
  "names": ["Mira Hollis"],
  "style": "bureau",
  "lang": "en",
  "minutes": 10,
  "notes_style": "cues",
  "sections": [
    {"title": "The question", "speaker": "Mira Hollis", "short": "Question",
     "handover_line": "Now to the numbers.",
     "slides": [
       {"id": "cover", "type": "cover", "right": "10 minutes", "notes": "Welcome everyone."},
       {"id": "why", "type": "points", "title": "Two reasons sharing wins",
        "items": [{"icon": "check", "head": "Faster", "text": "No idle counter."},
                  {"icon": "scale", "head": "Fair", "text": "First in, first served."}],
        "notes": "Two reasons sharing wins."}
     ]}
  ],
  "qa": [{"q": "What does it cost?", "a": "Nothing."}]
}
```

## The deck

| Field | Type | Notes |
|---|---|---|
| `title` | text, required | Deck title; cover and thanks heading and page title. |
| `subtitle` | text | Cover subtitle when the cover slide has none. |
| `event` | text | Small line on cover and thanks; cover uses it when `left` is missing. |
| `names` | list of text | Speaker names on cover and thanks. |
| `style` | `bureau \| control-room \| editorial \| night-line \| stage \| workshop` | Style folder; default `bureau`. |
| `lang` | text | Language code such as `en`, `de-DE`, `ar`. Sets quotes, quiz letters, direction and UI words; see Languages. |
| `dir` | `ltr \| rtl` | Page direction. `rtl` is required for a right-to-left `lang`; filled as `rtl` for Arabic and `ltr` for the other table languages. |
| `locale` | text | Number format and digits, such as `de-DE` or `ar-EG-u-nu-latn`. Without it the language's locale is used; see Languages. |
| `digits` | `arabic \| latin` | Digit system for numbers, counters and clocks when `locale` is not set; default from the language. |
| `minutes` | number > 0 | Time slot; lint compares its estimate against it. |
| `sections` | list of 1 or more sections | The talk in order; more than 6 is a should (crowded timeline). |
| `backup` | list of slides | Slides opened with X; not part of the main flow. |
| `qa` | list of `{q, a}` (both text, required) | Prepared questions and answers; written to notes.md and shown in the presenter's Questions and answers tab (kept in the built HTML source, never on the audience screen or default share copy). |
| `open` | list of text or `{text, guess, slide}` | Open points for the person: `text` (required) is the question or claim, `guess` a value used meanwhile, `slide` a slide id; written to `out/open.md` and notes.md. |
| `accent`, `accent_text` | hex colour or `""` | Highlight colour and its text colour. `brand` wins over these. |
| `words` | object | Overrides UI words. Full key list: `engine/words.json` plus `script_words` in `scripts/kit/languages.json`. Unknown keys are a must. |
| `handover` | true/false | Default true. `false` leaves out the automatic section slides between sections. |
| `brand` | object or file path | Brand settings (see Brand); a path is relative to deck.json. |
| `notes_style` | `script \| cues` | Lint timing model. Unset guesses from note length (50 words a slide or more is script). |
| `short_minutes` | number > 0 | Time slot for the short version (`?short`), leaving out `optional` slides. |
| `formal_room` | true/false | Set to true when votes and quizzes do not suit the room; the check then stops asking for a moment for the audience. |
| `words_per_minute` | number > 0 | Speaking pace for script timing and practice; default 125. |
| `lint_ok` | list of text | Numbers that are not claims, such as years; allowed here and on a slide. |

| Section field | Type | Notes |
|---|---|---|
| `title` | text, required | Section name on the timeline and automatic section slide. |
| `speaker` | text | Speaker name on the section slide; used in notes and timing. |
| `short` | text | Shorter name for the timeline; defaults to `title`. |
| `handover_line` | text | Spoken handover: notes of the section slide after this section, and notes.md. |
| `handover` | text | Old name for `handover_line`; read only as a fallback. |
| `minutes` | number > 0 | Planned section time; if all sections have it, lint checks they sum to deck `minutes`. |
| `slides` | list of 1 or more slides | Slides in order. |

The kit adds a `section` slide before each section after the first, unless `handover` is false.
It shows the new section's `title` and `speaker`, and its notes are the previous section's `handover_line`.
A `section` slide may also be written in `slides`.

## Every slide

| Slide field | Type | Notes |
|---|---|---|
| `id` | text | Short unique id for the address `#id`. Leave out for automatic ids; avoid `s<number>`, `note`, `tl`, `stage` and `panel`. |
| `type` | text, required | One of the 19 types below. |
| `notes` | text | Speaker notes; presenter, practice and notes.md only, never the audience slide. |
| `source` | text | Small source line at the bottom of the slide. |
| `class` | text | Extra class on the slide element for custom.css. |
| `pace` | number >= 0 | Milliseconds between reveal steps; default 900 or the style's pace; `0` shows everything at once. |
| `lint_ok` | list of text | Numbers on this slide that are not claims. |
| `optional` | true/false | Default false. `true` leaves the slide out of the short version (`?short`, KIT.setShort). |
| `image` | text | Path beside deck.json, such as `images/photo.jpg`. Shown on cover, statement, picture, thanks, quote and callouts (callouts requires it). On another type it is ignored and the check gives a should. |
| `image_alt` | text | Required when `image` is set (must): what the picture shows. |
| `image_fit` | `cover \| contain` | `cover` forces a crop to fill; `contain` shows the whole picture in a frame that follows it. Without it, a picture is cropped only when at most about a fifth is lost; otherwise the whole picture is shown. Used by cover, statement, picture, thanks and quote. |

Build packs `image` files into the HTML: turns EXIF rotation straight, shrinks the long side to 1920 px,
removes metadata, keeps PNG for few colours or transparency and JPEG at quality 85 otherwise, and
removes scripts, outside links, comments and hidden program data from SVG, and gives an SVG without `width` and `height` the size of its `viewBox` (one with neither is a must). Clean files stay byte for byte. A missing file is a must.
`art` on cover, statement, picture, thanks and vote options names a drawing in custom.js (`KIT_ART`);
`part` on custom names a live part in custom.js (`KIT_PARTS`). See `reference/drawing.md`.

In the entries below, fields are text unless another type is given; required rules and limits are stated.
Most slides reveal their parts in steps. A press while a reveal is running shows every step; the next
press moves on. Special presses are noted under the type.

Two neighbouring slides can share something, and it then moves across instead of starting again:
- the same `{{fact}}` as the whole value of a `number`, a `compare` side or a chart bar: the number travels to its new place;
- two bar charts with the same labels: every bar moves to its new rank and length;
- the same photo, or a drawing part with the same `data-morph` (see `reference/drawing.md`).

**`cover`** (first slide). Fields: `title`, `subtitle`, `left`, `right`, `art` (text). Title and subtitle fall back to the deck; `left` falls back to deck `event`; names come from deck `names`.
```json
{"type":"cover","title":"One shared queue","subtitle":"A small change that shortens every wait","right":"10 minutes"}
```
**`section`** (a section title slide; the kit adds these itself). Fields: `title` (required), `speaker` (text).
```json
{"type":"section","title":"The question","speaker":"Mira Hollis"}
```
**`statement`** (one sentence worth a whole slide). Fields: `text` (text, or `title` as fallback), `sub`, `art` (text). Needs `text` or `title`.
```json
{"type":"statement","text":"Don't add a counter. Remove two lines.","sub":"Same staff, same customers."}
```
**`points`** (reasons, parts, features). Fields: `title` (required); `items` (list of 2 to 6 objects: `head` text required, `text` text, `icon` icon name).
```json
{"type":"points","title":"Two reasons sharing wins","items":[{"icon":"check","head":"Faster","text":"No idle counter."},{"icon":"scale","head":"Fair","text":"First in, first served."}]}
```
**`number`** (one number that matters). Fields: `title`, `number` (number or text, required; a `{{fact}}` works), `unit`, `text` (text).
```json
{"type":"number","title":"Customer time saved","number":136,"unit":"hours","text":"in one 8-hour day"}
```
**`compare`** (before and after, us and them). Fields: `title` (required); `a` and `b` (required objects: `head` text required, `value` number or text required, `unit` text, `text` text); `hi` (`a | b | none`, default `b`: only this side takes the highlight colour; `none` colours neither); `verdict` (text). A value with three or more letters is set smaller as a word.
```json
{"type":"compare","title":"Sharing cuts the wait","a":{"head":"Three lines","value":27,"unit":"min"},"b":{"head":"One line","value":8,"unit":"min"},"verdict":"No one works faster."}
```
**`chart`** (bars or lines). Fields: `title` (required), `caption`, `say`, `unit` (text); exactly one of `data` (bars) or `series` (lines); details in Charts.
```json
{"type":"chart","title":"Customers per hour","unit":"people","data":[{"label":"Before","value":54},{"label":"After","value":61,"hi":true}],"say":"A small change brings more people in.","source":"Door count"}
```
**`explore`** (a slider that changes a chart live). Fields: `title` (required), `caption`, `x` (required object), `series` (required, 1 or more lines), `say` (required text); details in Explore. Next press: while the handle moves from `start` to `end`, a press jumps it to the end without moving on; the next press moves on.
```json
{"type":"explore","title":"When does the shop pay for itself?","caption":"Euros a month","x":{"label":"Members","min":0,"max":400,"start":40,"end":180,"step":10},"series":[{"name":"Money in","expr":"6*x"},{"name":"Costs","points":[[0,720],[400,1520]]}],"say":"With {x} members we take in {a} euros and spend {b}."}
```
**`quiz`** (one right answer). Fields: `title` (text, optional label); `question` (text, required); `options` (list of 2 to 4 non-empty text, required); `answer` (whole number from 0, required); `why` (text, required); `seconds` (whole number >= 0, default 20, `0` hides the clock). Next press: the first shows answer marks and `why` and stops the clock; the second moves on. The clock runs once the slide settles; click it or press Enter/Space on it to pause; zero stops without revealing.
```json
{"type":"quiz","question":"What makes a shared line faster?","options":["Faster staff","No idle counter","Fewer customers"],"answer":1,"why":"The work is the same. Waiting is shared.","seconds":15}
```
**`vote`** (an opinion, before you show the answer). Fields: `title` (required); `options` (list of 2 to 4, each text or an object with `head` (required) and `art`); `example` (list of numbers >= 0, one per option); `verdict` (text, required). Next press: the first shows percentages, the winner ("Most votes") and `verdict`; the second moves on. Keys 1 to 4 add a hand, Shift with 1 to 4 removes one (0 to 999 per option); the keys work only while counting, not after the result, under the black screen or with a panel open. Click the + and - buttons or a count to type it. With no count, `example` appears with `words.example`; with neither, `words.novotes`. Counts are forgotten when the slide reopens; back from a result returns to counting.
```json
{"type":"vote","title":"Which queue would you join?","options":[{"head":"Three lines","art":"threeLines"},{"head":"One shared line"}],"example":[14,6],"verdict":"Most pick three lines."}
```
**`steps`** (a plan, a process, a timeline). Fields: `title` (required); `items` (list of 2 to 6 objects: `when` number or text, `head` text required, `text` text); `when` defaults to the step number.
```json
{"type":"steps","title":"Switch in one afternoon","items":[{"when":13,"head":"Mark one entry","text":"Put a clear start point."},{"when":14,"head":"Guide the line","text":"Use floor tape."}]}
```
**`picture`** (a drawing or photo that explains). Fields: `title`, `say` (needs `title` or `say`), `art` (drawing name; needs `art` or `image`).
```json
{"type":"picture","title":"One slow customer blocks a line","art":"stuck","say":"In a shared line the next free counter takes the next person."}
```
**`thanks`** (last slide). Fields: `title` (default `words.thanks`), `text`, `art` (text); names and event come from the deck.
```json
{"type":"thanks","title":"Thank you","text":"Questions?"}
```
**`table`** (exact figures, a rubric, a short comparison). Fields: `title` (required); `columns` (list of 1 to 6 text, required); `rows` (list of 1 to 8 rows, required; each row has one cell per column); `hi` (object: `row` or `column`, whole number >= 0 from 0, only one). Cells are text or number. Next press: rows reveal one by one; a press during the reveal shows all rows. Over 6 columns, 8 rows or still too dense sets `data-over` (a rehearsal must).
```json
{"type":"table","title":"Wait by number of lines","columns":["Type","Minutes"],"rows":[["Three lines",27],["One line",8]],"hi":{"column":1}}
```
**`quote`** (one quotation with attribution; marks follow `lang`). Fields: `text` (text, or `title` as fallback; needs `text` or `title`), `who` (text, required), `role` (text), `title` (text, fallback for `text`), `image` common. Over 320 characters is a should.
```json
{"type":"quote","text":"The queue was never the problem. The waiting was.","who":"Mira Hollis","role":"Operations lead"}
```
**`break`** (a real pause with a timer). Fields: `minutes` (number > 0, required; fractions round to whole seconds, over 60 is a should), `title`, `text` (text; what to do). Next press: the first starts the clock and is used up; later presses move on. Buttons: Start/Pause/Resume/Start again and +1 minute. The clock shows the time left and the time of day the room continues (deck locale); at zero only the label changes and the talk never moves; the clock keeps running if you leave the slide and come back.
```json
{"type":"break","title":"Five-minute pause","minutes":5,"text":"Stretch and refill your cup."}
```
**`code`** (a short snippet to point at). Fields: `title` (text), `code` (text, required; over 14 lines or 80 characters a line is a should), `language` (text; `py`/`python`, `sql` and dialects, default JavaScript keywords; html, css, json, xml, yaml, markdown, text get none), `lines` (list of whole numbers >= 1, counted from 1; must exist in the code, up to 3 should).
```json
{"type":"code","title":"Double a score","language":"py","code":"def score(x):\n    return x * 2","lines":[2]}
```
**`callouts`** (a screenshot or diagram with numbered points; `x`/`y` are percent from the image's top-left in both directions). Fields: `title` (text); `image` (required, common) and `image_alt` (required with image); `items` (list of 1 to 6 objects: `x` and `y` numbers 0 to 100 and `text` text, all required). Next press: marks and texts reveal in order; a press during the reveal shows all. Text over 140 characters or two points within 6 percent are shoulds.
```json
{"type":"callouts","title":"The counter layout","image":"images/counter.png","image_alt":"Plan of a shared queue","items":[{"x":20,"y":72,"text":"One entry point"},{"x":76,"y":38,"text":"Free counter lights up"}]}
```
**`custom`** (anything else). Fields: `title`, `html` (raw HTML inside the slide), `part` (name of a live part in custom.js); needs `html` or `part`. A `part` may define `draw`, `reset`, `gate`, `next`, `full`, `leave`, `key` and `says`; its `next` decides what a press does; see `reference/drawing.md`.
```json
{"type":"custom","title":"Map","html":"<p>Press the pin.</p>","part":"map"}
```

## Charts

**Bars** (`data`):
- One object for each bar: `label` (text, required), `value` (number or `{{fact}}`, required unless stacked or grouped), `show` (number or text; label override, also takes `{{fact}}`), `hi` (true highlights the bar). `highlight` (text matching a bar label or a line name) highlights that bar or line too.
- Zero has no height; negative values go below the axis. `unit` follows each value. `decimals` (whole number >= 0) is a minimum; automatic precision raises it when the data needs more.
- **Percent:** keep the number in `value`, the sign in the fact's `show`, and write `"unit":"%"` on the chart. With `{"rate":{"value":62,"show":"62%",...}}`, the bar `{"label":"Before","value":"{{rate}}"}` shows 62%, and `{{rate}}` in a sentence also reads 62%.
- A long `unit` that would make the labels much smaller is written once above the chart. `sideways: true` forces horizontal bars; more than 7 bars, a label over 13 characters or a wide label turns them sideways by itself.
- `stack: true` or `group: true` (use one): each bar has `values` (a list, or an object `{name: value}` of numbers or `{{fact}}`), and `keys` names the values (up to 4; needed unless every bar uses object `values`, then keys come from the first bar). A bar may still have `show` for its total. More than 4 keys is a must.

**Lines** (`series`):
- 1 or more lines (more than 4 is a should). Each has `name` (text, required), `points` (1 or more `[x, y]` pairs; numbers or `{{fact}}`; x unique per line), `hi`, and `dots` (true draws a dot at each point).
- On the slide: `xunit` (the unit of x, written once under the axis), `xlabels` (`[value, "text"]` pairs), `max` (at least the largest y, else a chart error), `ticks: false` hides y numbers, `xformat: "year"` (or all x whole numbers 1000 to 2999) drops thousands separators, `mirror_time: true` reverses time, `dots: true` draws dots on every line.
- The y axis includes zero; the x axis runs from first to last x. Time stays left to right in RTL decks unless `mirror_time` is true.

**Both**:
- `unit` is the y value unit; `decimals` is a floor for axis and value labels.
- `target` is `{value, label}`: `value` (number or `{{fact}}`, required) draws a dashed guide line and extends the scale; `label` is text. On lines, `marker` is `{x, label}`: `x` (number or `{{fact}}`, required, within the x data) draws a dashed vertical line; `label` is text; outside the data is a chart error.
- Errors (empty data, non-number, missing keys, `max` too low, marker outside) show a plain broken slide naming the slide and field. The engine adds a hidden table of the numbers for screen readers; only the current slide's table is read.

```json
{"type":"chart","title":"Wait falls with counters","caption":"Average wait in minutes","xunit":"counters","series":[{"name":"Shared line","points":[[1,27],[2,13],[3,8]],"hi":true},{"name":"Three lines","points":[[1,27],[2,27],[3,27]]}],"target":{"value":15,"label":"Target"},"source":"Queue model"}
```
```json
{"type":"chart","title":"Where the hours go","keys":["Work","Waiting"],"stack":true,"unit":"min","data":[{"label":"Before","values":[20,40]},{"label":"After","values":[50,10]}],"source":"Time study"}
```

## Explore

- `title` (required), `caption`, `say` (required text, shows the current values) and `x` (required object).
- `x`: `min` and `max` (numbers, required, min < max), `start` (default `min`), `end` (default `max`), `step` (number > 0, default `(max - min) / 20`), `label`, `unit` (text on the readout), `decimals` (whole number >= 0, default from `min` and `step`). The handle snaps to `min + k * step`; `start` and `end` snap too; a value outside the range is a should.
- `series` has 1 or more lines (more than 4 is a should). Each line has `name` (required), `expr` (formula in `x`) or `points` (`[x, y]` pairs; points wins when both are given, which is a should), `let` (object of named string formulas evaluated in order before `expr`), `decimals`, `unit` (shown on the readout), `hi` and `dots` (true draws a dot at each point).
- Formulas take numbers, `x`, `+ - * / ^ **`, brackets, comparisons, `? :`, functions `min, max, abs, sqrt, exp, log, pow, round, floor, ceil`, and `{{fact}}` for a numeric fact value. A `let` name must be letters, digits or `_`, starting with a letter or `_`, not `x` or a function name. Old JavaScript bodies with `=>` or `function` still run through a deprecated fallback; do not use them in new decks.
- `say` uses `{x}` for the handle and `{a}`, `{b}`, ... for the lines in order (letters skip x). A non-finite value shows `no value` and leaves a gap in the line. Lint warns when a series `unit` is written again in `say`. The handle moves from `start` to `end` after 0.9 s over 2.2 s; a press during the movement finishes it without moving on.
- With focus on the handle, the arrow keys move one step (right or up raises the value in every direction) and Home/End go to the ends. PageUp and PageDown always turn the page. `+` and `-` also move the handle without focus.
- A wrong formula gives a plain error naming slide, series, formula and position.

## facts.json

- Every fact is an object named by a key of letters, digits, `_` or `-`, used as `{{name}}`; keys starting `x_` are private.
- A fact needs `value` or `show`; either may be a number or text.
- In text, `{{name}}` prints `show` if present, else `value`; a plain number of 10,000 or more gets the separators of the locale, so give a postcode or another code as text or in `show`. Chart values, explore formulas and `calc` use `value`.
- `{{name}}` with no such fact is a must at the place used. An unused fact that is not `background` is a should.

| Fact field | Type | Notes |
|---|---|---|
| `value` | number or text | The real figure; used by calc, charts and numeric fields. |
| `show` | number or text | What appears on slides, with its percent or currency sign; lint must match `value` within rounding (must when used, should when unused). |
| `claim` | text | One line saying what the number is; shown in notes.md and out/open.md open points. |
| `source` | text | Where it comes from. Lint requires it: must when used, should when unused. |
| `url` | text | Link to the source, for people and checkers. |
| `date` | text | Date or period of the source, such as `2026`. |
| `status` | `checked \| given \| unchecked \| conflict \| sample \| background` | See statuses below; missing is a should. |
| `calc` | text | Safe arithmetic (`+ - * / % **`, brackets, `{{fact}}` refs) that must equal `value` (must if wrong or uncomputable); a `%` show compares both raw result and result times 100. |

```json
{"wait":{"value":27,"show":"27","claim":"Average wait with three lines, minutes","source":"Queue model","url":"https://example.org/queue-model","date":"2026","status":"checked"}}
```

Statuses and what lint does:
- `checked`: checked against the source; passes. `given`: from the person's material; passes, and is listed as open in notes.md and out/open.md.
- `unchecked`: not verified yet; a must if used on a slide, a should if unused. `conflict`: sources disagree; a must if used, and is listed as open.
- `sample`: invented example figure; passes, but lint warns (should) unless the slide's title or source says sample, example or demo. `background`: kept for reference; may stay unused without the "never used" should.
- Old names are shoulds: `confirmed` gives `checked`, `assumption` gives `given` or `sample`. Any other status is a must.

## Brand

`brand` is an object or a path to a brand.json file relative to deck.json. A brand file's logo paths are relative to that file; for an object they are relative to deck.json. Keep brand.json inside the deck folder so extract can restore it.

| Brand field | Type | Notes |
|---|---|---|
| `accent` | hex colour or `""` | Highlight colour; hue is kept and light/dark variants are computed for contrast. |
| `accent_text` | hex colour or `""` | The accent as text on light grounds; the kit makes it darker where it would be hard to read. |
| `logo` | text | Logo image path; PNG, JPG, JPEG, WebP or SVG. Cover and thanks show a large logo. |
| `logo_dark` | text | Logo for dark grounds; otherwise a light plate is put behind `logo`. |
| `logo_alt` | text | Description for screen readers; a warning if missing with a logo. |
| `logo_everywhere` | true/false | Default false. True adds a small logo on every slide except cover and thanks. |
| `footer` | text | One line on every slide except cover, `section` and thanks; warns past 70 characters. |

Top-level `accent` and `accent_text` still work; the brand wins when both set them. Brand colours come from `accent` with derived light/dark text colours; missing logo file, bad colour or a non-object brand file stops the build with a clear error.
```json
{"brand":{"accent":"#0A6E5C","accent_text":"#07493D","logo":"images/logo.svg","logo_dark":"images/logo-light.svg","logo_alt":"North Shop","footer":"North Shop, 2026","logo_everywhere":true}}
```

## Languages, right to left, words and icons

- `lang` is a known language code such as `en`, `ar`, `de-DE`. Quote marks follow `lang`: `ar` `«»`, `fr` `« »`, `de` `„“`, `ja`/`zh` `「」`, otherwise `“”`. Quiz letters are `أبجد` for Arabic and `ABCD` otherwise; `words.letters` overrides them.
- `scripts/kit/languages.json` holds nine translations: ar, de, es, fr, it, nl, pl, pt, tr. They are not reviewed by native speakers. It fills `dir`, `locale` and UI words; deck `words` win.
- `locale` sets grouping, decimal separator and digits for the engine, lint, notes.md, changes and the share copy. Without it, `lang` gives the locale: ar `ar-EG`, de `de-DE`, en `en-US`, es `es-ES`, fr `fr-FR`, it `it-IT`, nl `nl-NL`, pl `pl-PL`, pt `pt-PT`, tr `tr-TR`; another language uses its code. `locale` may end in `-u-nu-latn` or `-u-nu-arab`.
- `digits` is `arabic` or `latin`: the digit system for numbers, counters and clocks when `locale` is not set; the default comes from the language. It does not change digits you typed yourself in a `show`, a text or a note: write those in the same system.
- `dir` sets `<html dir>` and the layout direction. `rtl` is required for a right-to-left `lang`; it is filled as `rtl` for Arabic and `ltr` for the other table languages. The right-to-left codes are ar, arc, azb, ckb, dv, fa, he, iw, khw, ks, lrc, mzn, nqo, pnb, prs, ps, sd, syr, ug, ur, yi.
- In RTL, panels, bar categories and value sides, and the talk's left and right arrows mirror. PageUp and PageDown never swap. The explore slider keeps right/up as higher and its chart stays left to right. Line charts keep time left to right unless `mirror_time` is true. Code lines stay left to right, callout `x`/`y` stay from the top left, and the slide counter is read like the language: the present slide first, then the total.
- `words` overrides any UI label the kit and the engine write. The full key list is in `engine/words.json` and the `script_words` list in `scripts/kit/languages.json`; unknown keys get a spelling suggestion (must). How the talk is timed is in `reference/story.md`.
- Fonts cover Latin and Arabic letters in all six styles. Arabic Extended-A/B, some extended Arabic letters in night-line and workshop, and a few Vietnamese letters in night-line and workshop have no glyphs: the build warns, naming the letter and slide.
- Persian: letters and digits have a font, but the kit's own words and quiz letters stay English (give `words` to change them) and quotation marks stay `“”`.
- Urdu: letters have a font; digits are Latin unless `digits` or `locale` says otherwise.
- Hebrew, Greek, Cyrillic and East Asian scripts have no font: the build warns and they show in a system font.
- Icons: `engine/icons.json` holds 169 line icon names. Only `points[].icon` uses one; an unknown name is a must with a suggestion, and leaving `icon` out is fine. An icon marks a point; it does not replace an explanation.
