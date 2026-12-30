# Bureau

An exact, quiet page. Off-white, black, and one mark that matters.

- **Good for**: reports, research, juries, boards, anything that has to look trustworthy.
- **Type**: Archivo for titles, Inter for text. Arabic text falls through to IBM Plex Sans Arabic
  after the Latin faces, with looser line height, weight 500 for running text and no Latin
  tracking. All free fonts (SIL Open Font License), packed into the file.
- **Colour**: black, white and grey do the work. One highlight colour marks one thing on each
  slide: the first point, the marked bar or line, the winning vote, the right answer, the last
  step, or one figure on a cover or section. It is brick red (`#D23B22`) by default and follows
  the deck's brand colour when one is set. Text uses the readable brand ink on light grounds;
  dark grounds use the lit brand. A comparison colours only the chosen side (`hi`, side b by
  default), the other side and the area beside it stay black. The four chart series are black,
  navy, slate and stone, each with a darker text tone, and none is the highlight colour.
- **Shape as well as colour**: the winning vote carries the words "Most votes" across its top
  rule and a filled highlight bar; the right answer carries a tick, the word "Answer" and a
  highlight rule; wrong options fade as a group. A marked bar is outlined, a marked line is
  heavier and its label underlined, and a marked point is ringed. Keyboard focus uses the brand
  ink on light grounds and the lit brand on dark grounds.
- **Layout**: everything stands on one grid of rules, 96 px from each side. Judged slides follow
  their content: the question sits directly under its label, options fill the space above the
  answer, and a vote without drawings keeps heading and counts together: no track shows before
  the result, and with no votes the options sit just above the sentence. Six points step down
  in size so their body text keeps 30 px and air above the row edge; a long unit balances over
  two lines and starts at the ink of the figures. Percentage labels keep clear air under the
  drawings, chart marks stop short of line names, and the slider handle keeps 24 px from its
  label at both ends. A statement carries its subline just above the timeline; a brand cover
  puts the names beside the logo in the bottom band. Source lines and the timeline hold
  their own bands, long section names wrap beside the page counter, and the Arabic section
  title pulls in to align its ink with the right margin.
- **Drawings**: flat solid silhouettes on a strict grid. Round heads and shoulders, square
  corners on blocks and bars, no outlines on the figures.
- **Motion**: things slide in quickly and stop, one after another. A new slide wipes in from the side. Nothing bounces.
- **Right to left**: the layout mirrors through logical properties and the cover art stays on
  the free side of the title. Charts keep left-to-right axes and isolate their labels. Arabic
  resets Latin tracking everywhere, hides no line behind its box, and keeps the timeline
  counter on the left, on the side the reading ends.
- **Watch out**: very little text looks empty here; give it a number or a comparison. Do not add
  a second accent colour, and do not write a highlight colour as hex outside the token block.

The tokens are at the top of `style.css`: `--bg --ink --sub --line --hi --hit --onhi --bar
--panel --focus`, `--c1` to `--c4` and `--ct1` to `--ct4`. The highlight tokens read the brand
variables, and `--onhi` is the text colour on a highlight fill. Drawing helpers for people,
desks, covers and section slides (`person`, `desk`, `cover`, `section`) are in `style.js`.
