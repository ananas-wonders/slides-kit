# Night Line

A dark room and one glowing line that leads through the talk.

- **Good for**: technology, launches, science at night, big dim halls.
- **Type**: Outfit for titles, Figtree for text. Cairo follows both for Arabic, with taller line height and no tight tracking in right-to-left decks. All free fonts (SIL Open Font License), packed into the file.
- **Colour**: The highlight is the lit path, the answer and the winner. It is gold (`#FFC845`), or the deck's brand-lit colour when a brand accent is set. Sky blue (`#8DBBFF`) is everything else that is drawn. White reads; the ground is dark. Chart series use four distinct colours that stay apart from the highlight: blue `#75C2FF`, orange `#FF9857`, lime `#BCE873`, indigo `#8B6FFF`, with matching text colours (`--ct1` to `--ct4`).
- **Highlight fill**: text on a highlight fill uses the dark `--onhi`, never white. Vote buttons are at least 56 px; drawings keep their size when the result appears, and the count row keeps its space.
- **Drawings**: Thin outlines with round ends. Bars are translucent plates with an outline; a highlighted bar adds a diagonal hatch, and a highlighted line is thicker and ends in a diamond with a bold label. The glowing rope may connect things; it should lead somewhere. In compare, only the side with class `hi` (from the deck's `hi` field) carries the highlight.
- **Not colour alone**: a highlighted bar is hatched, a highlighted line ends in a diamond, the correct quiz option gets a check mark and the word "Answer", and the winning vote card gets a "Most votes" pill, a stronger outline and a hatched bar. The vote percentage sits in a dark pill so it stays readable over the track or over any share of the bar. "Example votes", "Tie" and "No votes counted" sit above the verdict, under the cards.
- **Number**: the number is the hero and fills the free width; short numbers go larger. The unit sits whole below it, over a soft halo and one lit underline. There is no ring or arc that could be read as a value.
- **Statement**: words, the glowing underline and the optional note are centred together as one block; the mark stays under short sentences.
- **Focus**: a white ring in a dark band, visible on dark and light grounds. Controls keep a clear gap around them so the ring never sits on text.
- **Motion**: Slow and soft. Lines draw themselves; the marker on the timeline stretches as it moves.
- **Right to left**: cover, section, closing and statement art mirror to the other side; the section number stays readable and follows the deck locale. Arabic text has zero letter-spacing and Cairo.
- **Brand**: the footer and small logo sit in the strip above the timeline; `--foot` reserves their height in the content box.
- **Watch out**: Not for bright rooms or weak projectors. Keep drawings to thin lines: large filled shapes look heavy.

The tokens are at the top of `style.css`. Drawing helpers for people, desks, covers, section slides and chart cues are in `style.js`. Vote rules are in `vote.css`, slide types in `types.css`, and the brand strip in `brand.css`.
