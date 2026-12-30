# Editorial

A good magazine: large serif titles, a deep green field, flat people.

- **Good for**: stories, culture, history, teaching, talks about people.
- **Type**: Newsreader for titles and numbers, Libre Franklin for text. Arabic titles
  use Amiri, Arabic text uses Noto Naskh Arabic. All free fonts (SIL Open Font
  License), packed into the file. Arabic is set upright, with taller lines, no
  italics and no letter spacing.
- **Colour**: warm paper (#F1F2EC) with almost black text. Deep green is the field
  for section, statement and number slides. Amber is the one thing to look at.
  A brand colour replaces amber through `--brand`, `--brand-ink` (highlight text),
  `--brand-lit` (big numbers, clock and the lit screen on the green field) and
  `--brand-on` (text on the highlight). The amber person, screen, desk tops,
  numbers on green, timeline fill, slider knob, vote winner, quiz kicker and chart
  highlight all follow those tokens. The green field never changes with a brand
  colour, so the accent keeps its contrast. Small print (`src`) is 24 px.
- **Charts**: four line colours, ink, blue, copper and dark olive, all clear of the
  highlight colour. `--ct3` is a darker copper so chart text keeps 4.5:1. A chart
  with no `hi` series has no series in the highlight colour. The highlighted bar
  has an ink outline, the highlighted line is heavier with a dark edge, the marker
  has an ink ring, and its value and name are underlined. Explore markers sit 4 px
  clear of the line names; the slider label sits 72 px from the track.
- **Vote and quiz**: before the result, options with drawings show them on a pale
  plate beside the heading and the count controls; after the result the drawings
  step back and the rows close up: heading and full width bar sit together and
  centre in each row, so every bar keeps the full row width and there are no
  empty drawing columns or holes. The winner's "Most votes" label sits in the
  bar's line at the inline end, not over the heading. Percentage labels sit on a
  solid plate in the bar colour with 5 px of air above and below the digits, so
  a short bar never puts text on the track. The winner has the highlight bar and
  the label, not a tick. No votes shows the verdict and "No votes counted" with
  no bars. Options without drawings centre their title and controls in each row
  before the result, with the same compact result rows after it. The quiz marks
  the right answer with the kit's check badge and word, weight and edge. Answers
  and verdicts are hidden until the reveal.
- **Compare**: the chosen side (class `hi`) takes the green field; the other side
  stays on the plate. In Arabic the values are slightly smaller so both sides fit
  above the footer.
- **Pages**: the cover keeps event and duration inside the 640 px text column on one
  line when they fit, otherwise the duration drops to its own line; there is a clear
  gap after the title and the names keep their own band. With a brand logo on the
  cover or closing slide, the Arabic heading gets a top pad of 0.46 em so the event
  line never touches the letters. A source on the cover or closing slide sits above
  the names rule. A break without a title starts below the timeline and runs clock
  and instructions side by side. Whole pictures keep the same margin left, right and
  below. A picture with a sentence ends 24 px above it, and a source line sits under
  the sentence with 20 px of air; the figure height follows the text bands. Points
  start at 40 percent of the slide and points without an icon use the full width
  instead of the empty icon column; five points put the fifth across both columns.
  Steps start at 40 percent of the slide, with room under the last line before the
  next rule; six points use the height down to 950 px and six steps keep 16 px above
  the rule. Tables span the full body width; tables of up to four rows set a little
  larger, with numeric cells capped at 54 px. Callouts with up to three points set
  larger list text. Two points or two steps centre as compact rows.
- **Focus**: a two tone ring, ink inside a white halo, so it shows on paper, on the
  green field and on the highlight.
- **Drawings**: flat shapes in greens and the highlight colour, people without
  faces. Cover and closing show the hall from the back; section slides show two
  people, with the small logo in the foot. In right to left decks only the built
  in art (`svg.art-own`) mirrors and text stays in its logical column. Custom
  drawings should use the tokens, not fixed colours.
- **Typography and layout**: the brand footer keeps its reserved band (`--foot`)
  and the strip logo uses 40 px. Cover and closing titles use a line height of 1.04
  and section titles 1.06, so ascenders and descenders never touch; a title whose
  last line holds one word keeps its last two words together when they fit, so no
  heading ends on a lonely word. Highlighted code line keywords use the brand soft
  ink; the code language label sits above the plate. A quote block sits at least
  48 px below the header and centres in the free height. The number panel uses
  nearly its full width. Arabic table headers and cells keep enough padding for
  descending letters.
- **Motion**: calm fades with wide pauses between the parts.
- **Watch out**: Titles sit in the left column, so keep them under about 45
  characters. Dense tables do not suit it.

The tokens are at the top of `style.css`. Drawing helpers for the hall, section
art, people and desks are in `style.js`.
