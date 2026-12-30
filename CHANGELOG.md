# Changelog

## 0.2.3

- **New movement in every deck, without extra work.** The parts of a step arrive one after another, lines draw themselves, big numbers roll into place, and slides change with a short wipe or fade. Each style moves in its own way.
- **Things travel from slide to slide.** The same fact, the same photo or a marked part of a drawing (`data-morph`) moves to its new place and size. Bars with the same label move to their new rank.
- **Quiz answers turn over** like a card, and the marker on the timeline stretches as it moves.
- **New people in Editorial, Stage and Night Line:** cut paper, a ball on a wedge, and a lit head over an arc. They are simple shapes that stay clear at every size.
- **The agent must ask for the style** and wait for the answer. Before, it could skip the question and choose by itself.
- **Every talk gets an end slide,** and the check says when it is missing.
- **Shorter speaker notes:** "Still open" lists only what you have to decide. Numbers from your own files are one line; `open.md` has the list.
- **Fixed:** in some text bars the spaces around words with a hyphen or in bold were lost.
- One press still finishes every movement at once, and "less motion" still shows calm slides.
- **Fixed:** when a deck cannot start, `rehearse.py` now says why; it crashed before.

## 0.2.2

- **Upload package for assistants in the browser.** `slides-kit-upload.zip` has 63 text files instead of 233, keeps all six styles and their fonts, and needs no internet to build.
- **Chat route.** In a browser assistant the agent asks once, with story, style and care in one message, then builds, checks and hands over.
- **Fixed: works on Python 3.9 to 3.11 again.** One line needed Python 3.12, so no deck could be built on older versions, such as the one in Gemini.
- **Early test.** In a sandbox the agent builds a tiny deck first and says at once when the app refuses scripts. A package with missing files names them.
- **Uses the browser you have.** Checks and exports start Chrome, Chromium or Edge when Playwright has no Chromium of its own.
- Question rounds have at most 3 questions, because some apps refuse more. Helpers without a shared folder return their findings in their answer.

## 0.2.1

This version is newer than 2.0.0: the numbering went down to 0.2.1.

- **More to see.** The agent now plans what the room *sees* on every slide, not only what it says. `reference/drawing.md` has a table from idea to picture, and the check warns when more than half of a longer deck is only text.
- **Shorter guide.** `SKILL.md` is half as long; the limits moved to `reference/limits.md`.
- **Slow work asks first.** Helpers, looking up studies and made photos need a yes, with a word about the extra time.
- **When a helper fails** or stays silent, `checks/README.md` says what to do.
- **Fixed:** parts of a drawing that should appear one after the other never appeared on `picture` slides.
- **Fixed:** the header of `SKILL.md` was not valid YAML, so some apps could not read it.

## 2.0.0

Still one offline HTML file and one key. Decks made for 1.0.0 still build.

### New

- **Five slide types:** table, quote, break with a timer, code, and a picture with numbered points. Photos need no code any more.
- **Charts** take their numbers from your fact list. Bars can be stacked or grouped, and charts can show a target.
- **A share copy** for the audience, without your notes. It reads well on a phone and prints.
- **The notes window** shows the time left, the next slide and what the next press will do. One button switches to a shorter version of the talk.
- **Practice run (`T`)** measures the time of each slide and suggests what to cut.
- **Edit in the browser (`E`):** correct a word or a number and save a new file.
- **Jump (`G`), help with a clicker test (`?`), black screen (`B`).**
- **Arabic in all six styles,** from right to left, with its own fonts. The kit's own words exist in nine languages besides English.
- **Your brand:** colour, logo and footer, also shared by several decks.
- **One check command** looks at settings, numbers, layout and pictures, and plays the whole talk.
- **Better PDFs** with real text, handouts, and notes beside the slides.
- **Helpers:** live preview while you edit, a list of changes between two versions, and a report of what is installed.

### Changed for decks made with 1.0.0

- **Keys:** `B` is now the black screen, and backup slides moved to `X`. `N` does nothing. In right-to-left decks the arrow keys swap.
- **Facts:** the statuses `confirmed` and `assumption` still work, but the check suggests `checked`, `given` or `sample`. A fact marked `unchecked` or `conflict` may not be used on a slide.
- **Unknown fields** are now an error, with a spelling suggestion. `build.py` stops when a slide is broken; `--force` builds it anyway.
- **Pictures** need a description in `image_alt`.
- **Comparisons** highlight the second side in every style. Choose with `"hi": "a"`, `"b"` or `"none"`.
- **Numbers** follow the language of the deck. `locale` and `digits` change that.
- **`export.py --pdf`** prints text instead of pictures. Without `--backup` it says how many backup slides it left out.

### Fixed

- Speaker notes can no longer appear on the audience screen because of a key, an error or a blocked window.
- One broken slide no longer stops the talk. It shows a plain version, and the talk goes on.
- Charts are right for years, decimals, negative numbers and zeros, and names are never cut off.
- Votes add up to 100, a tie is called a tie, and a vote without hands shows no invented result.
- Photos lose hidden location data, keep their shape and are no longer cut to a strip.
- Long titles, full tables, six points and small screens fit in all six styles.
- Keyboard, screen reader, reduced motion and contrast were repaired throughout.

## 1.0.0

First version.

- 14 slide types, six styles, one offline HTML file
- interview that asks only what the material does not answer
- style previews with the person's own title and slides
- word and number check, automatic rehearsal, guides for a visual and an information checker
- export to PDF, PNG and PowerPoint pictures with notes
- Latin alphabets, including Central European and Turkish letters
