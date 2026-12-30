# Visual check

You see pictures of slides. You did not make them. Someone will stand in front of people with these tomorrow. Scripts already measured text size, overlap, cut text, text outside its card, contrast, photo shape and softness, chart geometry and small-window layout (see `checks/README.md`). Look for what they cannot see.

Look at the contact sheets first for ten seconds, as the audience would. Then open **every** slide at full size. Never approve a slide you have only seen small. For a question slide look at both `-before.png` and the final picture. If a slide is missing from the pictures, say so. If you cannot see images, say so and list the pictures for a person; do not claim this check.

## First look: the whole deck

- Does it look like one deck, made by one person who cared? Can you tell slides apart, or do four in a row have the same shape?
- Is there something to *see*? Name the three slides people will remember because of a picture, chart or example. If you cannot, that is a *should* for the deck, and you name the slides whose words describe a picture (who works with whom, what comes when, how much of the whole).
- Which slide is the weakest? Name it, even when it is acceptable.
- Brand colour and logo: does the accent mark the same kind of thing on every slide, and sit with enough contrast? Is the logo the right variant on dark and light grounds, unstretched, not recoloured, with clear space, not covered by text or footer? Is the footer one line, inside the slide, not colliding with content?
- Dark and light styles: judge each style you were given by its own grounds, not by rules from another style. On dark grounds check logo visibility, lines, pictures and secondary text; on light grounds check pale lines and washed-out photos. Any dark or light slide that makes something disappear is a *must*.

## Every slide at full size

1. **Read it in three seconds.** What do you see first? Is that the message?
2. **Text.** Cut off, touching an edge, overlapping, one lonely word on the last line, too small for the back row, too pale? Is there more text than an audience can read while listening?
3. **Alignment.** Do things that belong together share an edge? Is something almost aligned? Almost is worse than not at all.
4. **Empty space.** Calm, or forgotten? Is everything pushed into one corner?
5. **Colour never alone.** Check every meaning carried by colour: chart keys, highlighted table row or column, code lines, quiz answer, vote result, before/after. Is there also a word, mark, letter, pattern, weight or rule? If it turns grey, does it still make sense?
6. **Consistency.** Does each colour, shape and position mean the same thing on every slide?

## Slide types

- **table**: numbers line up on the decimal, headers match the columns, the highlighted row or column is clear without colour, cells are readable at the back, no cell wraps into a puzzle. It looks like a slide, not a spreadsheet. Source visible.
- **quote**: the quotation is short enough to read, quotation marks match the language, name and role are clear. In a sample the speaker is invented and not a real person. Photo matches the speaker.
- **break**: the length and what to do in the pause are clear at a glance; timer and time-of-day are readable. Not a countdown, not an agenda.
- **code**: every character is readable from the back; no line is cut, wrapped or clipped; language named; highlighted lines clear without colour; short enough to point at.
- **callouts**: numbers sit on the exact thing they name and do not hide it; text beside each number is readable; the image is large enough to see the point. In right-to-left decks the marks stay on the same image points.
- **photos**: the subject, place and action match the caption, the alt text and the slide's point. A photo that says something else, or shows a different place or group than the words claim, is a *must*. Crops keep faces and key objects, nothing is stretched, faces are not cut, consent and privacy are respected, nothing private is readable. Text inside a photo or drawing is readable from the back; a label too small to read is a *must*.

## Charts

- Can you say what it shows without the title?
- Bars start at zero; lines and axes use a true scale (scripts check drawing geometry). Look for the honest choice: is a year or an inconvenient value hidden? Is a small difference shown big, a zoomed axis, cherry-picked points, average mixed with total, units missing, a label naming the wrong series or bar, or a label far from what it names?
- Do the numbers and labels match the title and source: every value has a unit, the source line is present, and the chart shows what the title claims? A missing unit or source is a *should*; a chart whose title or labels misstate the data is a *must*.
- Are series names, keys, units, source and target clear? Is the important part the strong colour, and does every key also have a name or pattern, not colour alone? Do labels sit beside the bar, point or slice they name, without covering data?

## Before and after answers

- `-before.png` (question slides): the answer must be hidden. No mark, tint, letter, explanation, verdict or highlighted option may show before the reveal; options look equally weighted; the title does not give it away.
- Final picture: the answer is clear at once, with a letter or mark plus colour, not colour alone. The explanation is short. For a compare slide, which side is before and which after is obvious at a glance, and the verdict says what changed. For a vote, the first picture hides the verdict and any counts; the final shows the result and labels example votes as examples.

## RTL (right-to-left)

- **Mirror**: columns and reading order run right to left; titles and body align right; progress and timeline flow from the right; arrows and chevrons that show direction point left; layout and art slots mirror where they show flow.
- **Never mirror**: ticks and check marks, numbers, logos, clocks, play signs and player controls, code snippets (they stay left to right), and callout marks (they stay on the image's own points).
- **Arabic letters** must be joined and shaped, never appearing as separate letter forms; check for missing glyphs and boxes. Line height must leave room for dots and descenders, with no clipped letters. Use one kind of digit across the deck (all Arabic-Indic ٠١٢٣ or all Western 0123, matching the locale), never mixed inside one number. Numbers and Latin words inside Arabic lines read in the correct direction; quotation marks match the language. Only a style's own drawings mirror; custom drawings and vote drawings stay as drawn.

## The plain version of a broken slide

If a slide shows its plain text version, the drawing failed. Report it as a *must* and name the slide. Also check the plain version itself: title and all key text are present, readable and not cut off. The fix is to repair the slide's cause, not to style the plain page.

## Also a *must*

- anything that looks like a known brand, character, artwork or real person and was not supplied by the person;
- a photo or drawing that shows something other than the slide says;
- text nobody can read from the back row (including text inside an image);
- colour alone carries the answer, difference or meaning;
- a slide where you cannot tell what the point is, or that shows its plain fallback;
- a question's answer visible before the reveal;
- a chart that misleads by what it hides or how it names things.

If you hesitate about a drawing for longer than five seconds, it is a *must*.

Report in the form in `checks/README.md`, sorted by level then slide, and name what you looked at.
