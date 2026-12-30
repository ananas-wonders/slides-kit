# Control Room

One screen with clear panels, each with one job.

- **Good for**: status updates, operations, dashboards explained aloud, reports with many
  numbers.
- **Type**: IBM Plex Sans Condensed for Latin; IBM Plex Sans Arabic directly after it in the
  stack for right-to-left decks, with looser line-height and no letter-spacing. Cover and section
  titles take a line height of 1.12 (Arabic cover 1.24) so descenders clear the next line. All free
  fonts (SIL Open Font License), packed into the file.
- **Colour**: dark teal frames (`--dk`), blue-teal data (`--te`, `--bar`), and the brand colour
  for the one thing to look at. The brand colour takes the place of the orange highlight
  everywhere: `--brand` fills, `--brand-ink` (`--hit`) for text on light grounds, `--brand-lit`
  (`--hi-lit`) for marks on dark grounds, `--brand-on` (`--onhi`) for text on a brand fill.
  Without a brand colour the defaults are the original orange values. The blue data colour stays
  blue with every brand.
- **Chart series**: four fixed colours: `--c1` #0878B0 blue, `--c2` wine, `--c3` #401694 violet,
  `--c4` dark green, each with a text-safe `--ct` twin. They stay apart in colour-blind checks
  and do not change with the brand colour.
- **Compare**: only the side with the engine's `hi` class takes the brand colour; the other side
  stays in the blue data colour.
- **Marks without colour**: a highlighted chart bar is hatched and its value is underlined; a
  highlighted line is much thicker; a quiz's correct answer adds a tick and the word "Answer"; a
  winning vote gets an outline, a hatched bar and the words "Most votes". Example, tie and
  no-votes labels sit inside the verdict bar.
- **Drawings**: a wall of control-room equipment, not charts: switches, a patch bay, operators
  at a console, lamps, a keypad and a vent grille. Section slides show a rack of switches, keys
  and grille slots. No numbers, axes or readings, so nobody reads the wall as data.
- **Layout**: panels stop above the footer strip; the source line sits there, outside every
  panel. The dark header is 168 px high so one-, two- and three-line titles fit with air below
  them (the third line shrinks to about 46 px, never cut); panels start at 228 px. The header
  timeline reads on the dark header, sits centred on title slides, and turns dark on a light
  slide without a title. A chart with a sentence gives the chart the width and the sentence a
  panel sized to its words. A vote without drawings keeps its heading, counter and verdict
  together in the middle; drawings in a vote keep one size and place before and after the result.
  Equal points and steps share one weight; six steps align their text and six points use the card
  room. Two-item cards follow their content. A vote without drawings lines its bars along the
  bottom of equal cards, even when one name wraps; three short quiz options sit in one row.
  A break fits the body above the footer; a break without a title starts at 180 px below the
  shorter timeline. A table fills its panel; small tables stay centred. Cover meta, title,
  subtitle and names flow below a brand logo, so long event lines and long names keep their
  distance. On a thanks slide with a source the source sits inside the dark panel at the foot,
  with the names above it. Titles keep clear of the timeline.
- **Focus**: a dark ring with a light inner ring, visible on light, teal, brand and dark
  grounds.
- **Motion**: short and quick; panels and their parts appear in reading order.
- **Watch out**: Fine for numbers, cold for stories. Two panels say more than six. Keep titles
  short: three lines fit, a fourth would shrink below the readable size.

Tokens are at the top of `style.css`: `--bg --ink --sub --line --hi --hit --onhi --bar --panel
--focus`, `--c1` to `--c4` and `--ct1` to `--ct4`. Drawing helpers for people, desks, covers and
section slides are in `style.js`.
