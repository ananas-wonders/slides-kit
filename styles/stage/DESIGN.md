# Stage

The words are the picture. Each line is drawn wide or narrow to fill the wall by a font with a real width setting.

- **Good for**: keynotes, pitches, large halls, talks with a strong line.
- **Type**: Anybody for the giant words, Libre Franklin for text, then Noto Sans Arabic for Arabic (all SIL Open Font
  License, packed into the file). Arabic uses its own width axis (62.5 to 100) and is fitted by size too. A line
  break stays at wdth 65 or wider when another split does. Arabic titles prefer balanced two-line splits for short
  titles, avoid a lone short word line, and a single short word is centred. Long Arabic words with diacritics shrink
  in points. Letter spacing is 0 on Arabic. Arabic slide titles, vote options, step headings and option rows take
  extra leading (1.4 to 1.55) so marks and descenders never touch the next line; the quiz kick line stays tight.
- **Colour**: One brand colour (hot orange by default), black and white, changing from slide to slide. Brand tokens
  set the orange, the ink and the highlight tones read on the brand ground. On white the chart series are green
  #1A6B3A, ochre #9A4A00, blue #2424B0 and magenta #78086A; on black they are green #A6E3A1, sand #E0C9AE, blue
  #8FA4FF and pink #F09AE0. On white and black the highlight is the brand highlight colour (orange by default) on
  the bar, line, table row, code line, callout mark and quote marks, and the highlighted line is thickest; the
  other bars stay ink. Only on the orange or brand ground is the highlight the ground's own ink, the strongest
  shape, with the other bars a quieter ink tint of at least 3:1 and muted series tints with readable hints.
- **Drawings**: Solid blocks only. Icons are hidden. Vote drawings show before the result; the result replaces them
  with bars. Only the style's own drawings (svg.art-own) mirror in right-to-left decks; deck drawings stay as drawn.
- **Motion**: Fast and far. The words widen as they arrive, and a new slide wipes in from the side. Reduced motion stops that and every other transition.
- **Vote**: Options share the room equally; with no drawing the heading and counter sit together. Percentages sit in
  a ground-coloured block sized to their digits and fit from 0% to 100% with 2, 3 or 4 options on every ground.
  The winner has a solid bar and the engine's "Most votes" label (no triangle) with roomy padding; the others are
  striped. The verdict and its status note sit in their own band above the cards, with a clear gap under the title,
  so a long verdict never covers them. A source line takes the strip below the cards.
- **Compare**: The width of each side follows its value, read with the deck locale, including Arabic-Indic digits
  and grouping; negatives, words and different units use equal halves and the smaller side is never wider (min 20%).
  Compare slides stand on the white ground. Colour depends only on the `hi` class: that side gets the brand accent
  with its readable brand ink; the other side keeps the ink block with ground-coloured text. A short unit stands
  beside its number when both sides have room for it; a long unit or a long number puts the unit below. The verdict
  takes the colour of the side it sits over.
- **Quiz**: The question stays visible while the answer shows in its own padded strip above the timeline with a
  clear gap. The correct option is inverted with a tick and the word Answer; wrong options keep full contrast. Two or
  three options fill full width rows of equal height; four use a 2 by 2 grid.
- **Quote**: Giant Arabic quotes take a line height from the measured ink (at least 1.4, with room for
  diacritics) and shrink until the block fits. Poster lines in Arabic get extra air for marks.
- **Number**: The number and its unit flow one below the other; the unit starts on the figures' ink edge and
  is balanced so no word stands alone. Both fit the height left above the closing line and footer band.
- **Points and steps**: Points fit their own headings with the width axis; 2 items sit compact in the middle.
  Six rows keep the text inside the cards. Steps keep their footer band clear, and six steps use smaller padding.
  A slide with a source line gives it its own strip above the rail: points, steps, quiz options and answer, and
  vote cards all stop above it; on a thanks slide the event line moves above the source. A quiz with a source
  keeps the explanation above the strip; a vote with a source keeps its columns above it.
- **Titles and charts**: Number and compare show a small title. In charts the caption and the sentence beside the
  chart start at the same height; the sentence is not stranded low. A highlighted bar gets an outline and a
  highlighted line is thicker, not only a different colour; the highlight is solid ink, the strongest mark.
  A compare heading keeps 24 px above the figures, the verdict sits clear of them at the foot, and the source line
  stays 16 px or more above the timeline.
- **Brand**: The brand footer strip (`--foot`) is reserved in every bottom edge and the timeline. The strip logo is
  40 px high. On cover and thanks the title gives up height when the hero logo is present, so the subtitle (46 px)
  and the names (34 px row beside the logo) stay full size. On a dark brand ground the hero and strip logos sit on
  an ink plate so a light logo keeps its contrast; the cover event line stays 16 px or more above the timeline.
- **RTL**: Positions are logical, compare padding is logical, and Arabic leading leaves room for marks and
  descenders.
- **Access**: Text contrast is 4.5:1 (3:1 from 40 px); chart labels and shapes keep contrast on all grounds,
  including forced colours (CanvasText/Highlight). Focus ring is the ground's ink colour. Small print is 24 px.
- **Watch out**: Keep titles short and statements under about 12 words. Longer Arabic lines get smaller rather than
  overflowing. The edges follow the schema limits (6 points, 6 steps, 4 vote options, 14 code lines, 6 by 8 tables).

The tokens are at the top of `style.css`; brand tokens, cover layout and the footer strip are in `brand.css`;
table, quote, break, code and callout looks are in `types.css`; fitting, compare widths and Arabic breaks are in
`style.js`.
