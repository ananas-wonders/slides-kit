# Workshop

A board game on a table: bright, round and friendly.

- **Good for**: classes, training, team days, young audiences, first-time speakers.
- **Type**: Rubik for Latin and numbers, then Baloo Bhaijaan 2 for Arabic (both SIL Open Font
  License, packed into the file). Heavy 800 headings, 500 to 700 body text. Arabic decks get
  zero letter spacing, looser leading and room for diacritics.
- **Colour**: Yellow table (`#FFC933`), white cards with a solid ink lower edge (`#1D1B45`),
  and four cheerful colours: the brand (blue `#2F55E8` by default), coral (`#F45B43`), white
  and ink. Small print is at least 24 px; body text is 26 px or more.
- **Drawings**: Thick flat game pieces with two tones and round corners. Game pieces stand for
  people, and the rows mirror in right-to-left decks.
- **Motion**: Things pop in and land with a small overshoot; a new slide comes up from below. Vote bars grow from the start side.
  With reduced motion all animation and transitions stop.
- **Watch out**: It makes serious news look cheerful. Do not use it for layoffs, illness or
  complaints.

## Colour

The token block at the top of `style.css` defines `--bg --ink --sub --line --hi --hit --onhi
--bar --panel --focus`, the four chart pairs `--c1` to `--c4` and `--ct1` to `--ct4`, and the
drawing palette (`--ink2`, `--bg2`, `--wh`, `--wh2`). Nothing else in `style.css`, `types.css`,
`brand.css` or `style.js` holds a colour outside that block.

The brand colour is optional. The build sets `--brand`, `--brand-ink` (on light grounds),
`--brand-lit` (on dark grounds), `--brand-on` (text on the brand fill), plus the per-style
`-workshop` variants; each has its own fallback so a deck without a brand keeps the blue and
white defaults.

What the brand replaces: every blue place. What it never replaces: coral.

| Role | Variable | Places |
|---|---|---|
| Fill and ground | `--brand` | section ground; first point icon; first step marker; first quiz option; non-winning vote bars; slider knob; non-highlighted chart bars; table highlight row or column; break clock; callout pins; first pawns |
| On a light ground | `--brand-ink` | ticket number on the white ticket; timeline pawn on the yellow table; first chart line and its label; code keywords; darker tone on the first pawn |
| On the brand fill | `--brand-on` | section title and speaker; text on the first quiz option, first point icon, table highlight, break clock and callout pins; slider knob arrow; first step number |
| On a dark ground | `--brand-lit` | icon or number on the dark ink icon, quiz option and step marker |
| Text on coral | `--onhi` | the check badge on the chosen quiz answer |

Coral is the highlight, kept apart from the brand on purpose: `--hi: #F45B43`, `--hit: #AF200B`.
It marks the one thing that matters: a highlighted chart bar, line, point or label (the bar
also has a dashed ink outline, the line is thicker and never dashed, the label is underlined);
the winning vote card (ink outline, coral bar and the "Most votes" pill); the correct quiz
answer (ink outline, coral check badge and the word "Answer"); and the marked side of a compare
slide. The four quiz answer colours and the cycling point icons and step markers are part of
the cheerful board-game look, not a highlight: the answer is always marked by shape and word
too, and wrong quiz options keep full contrast.

Compare colours only by the class `hi` (default side `b`): the marked side is coral, the other
is a white card. `hi: "none"` leaves both white.

Chart colours are `--c1` (brand ink, for the first line), teal `#007C99`, ink `#1D1B45` and
berry `#B02E68`. The four differ from each other and from coral under every brand, and each
reaches at least 3:1 on white for the mark and 4.5:1 for the label (`--ct1` to `--ct4`). The
four-line fallback never repeats ink.

Text contrast: ink on the yellow table is 10.5:1, secondary text 6:1; white on the default
blue is 5.9:1; ink on coral is 5.0:1; the ticket number uses brand ink on white. Vote
percentages sit in an outlined white pill, so ink on white stays readable at every share from
0% to 100% and under any brand fill.

The focus ring is a 4 px ink outline with a panel-coloured halo, so it stays visible on the
yellow table, white cards, coral, the brand fill and dark ink grounds.

## Shape cues and layout

- **Vote**: the winning card gets an ink outline, a coral bar and the engine's "Most votes"
  label in a yellow pill (26 px). The percentage pill carries the number only; there is no
  star or tick. Round plus and minus buttons (72 px with drawings, 80 px without) sit in a row
  under the never-broken hands label. With drawings, the heading, label, drawing and bar share
  one height in every card, before and after the result. Text-only vote cards have no art gap:
  the cards are taller (about 295 px), the type is larger (64 px headings), the heading, "Most
  votes" badge and bar keep at least 12 px between them, the cards follow their content, and
  the group (cards plus verdict) centres in the free height above the timeline; the card
  height stays the same before and after the result, so nothing jumps. After the result
  every bar sits at the lower end of its card on one height, whatever the heading lines.
- **Quiz**: the correct option is outlined in ink and shows a coral check badge and the word
  "Answer". Wrong options keep their full colour. The clock shows the number with its unit
  under it (32 px) in its own circle. Two options fill two full-width rows; three options use
  two columns with the third spanning the row below; four use a 2x2 grid. The explanation sits
  below the cards, never on them.
- **Chart highlight**: a highlighted bar has a dashed ink outline; a highlighted line is much
  thicker (never dashed: a dashed line reads as a forecast); a highlighted point gets an ink
  ring; a highlighted value label is underlined. Line charts keep all category labels.
- **Points and steps**: the icon or number sits above its text with a fixed gap, never pinned
  to the top and bottom of a tall card. Two or three points and two steps follow their content
  and sit centred; two steps are the same height and on one line. Five and six points use
  compact cards in rows with a 36 px row gap, so one row's ink shadow never meets the next row
  and the cards stay above the timeline; six steps use larger headings and body text. Steps
  without a text line set their card to the height of the heading.
- **Mostly empty cards**: a quote without a picture is a card sized to its text, centred; a
  small table or short code block is a card sized to its content; cards never stretch to leave
  a hole below the words.
- **Number**: long numbers and units sit centred on the ticket with 96 px inner margins,
  clear of the notches.
- **Cover, thanks and statement**: game pieces are 390 px tall at the foot, so the subtitle
  card and name chips stay clear of them. The event line sits at 60 px and the title starts at
  150 px (section titles at 208 px, the Next pill at 92 px and the speaker at 652 px), with air
  for Arabic letter tops. A source on the cover or closing slide sits above the name chips,
  clear of the game pieces. A statement with a source stacks message card, source line and
  then the game timeline on the start side, so the source never lies under the pawn or the
  dotted rail.
- **Footer, source and timeline**: the brand footer sits in the bottom strip at the inline end,
  opposite the source line; the mini logo is 40 px high, the full height the strip allows. The
  timeline rail leaves room for the counter, so the moving piece never covers the slide number
  on the last slide.
- **Charts in RTL**: chart labels stay in a left-to-right coordinate system inside the SVG so
  Arabic labels do not cross the bars. The counter reads left to right (`3 / 14`) in every
  direction.
- **Photos and callouts**: the style keeps its round white card around the photo; the engine
  sizes whole photos and callout figures to follow the picture, and the list fits beside them.

## Fonts and direction

The stack is `Rubik, "Baloo Bhaijaan 2", sans-serif`, also on the timeline and step markers.
Positions use logical properties. The cover, section and statement game art flips horizontally
in `dir="rtl"` decks; deck custom art is never mirrored. Arabic text has zero letter spacing
everywhere, looser line heights (about 1.14 to 1.55), room for diacritics in the quiz header
and custom slots, and the spec's digit system. The timeline counter reads left to right.
