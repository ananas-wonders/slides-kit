# Running the checks

The builder is bad at seeing their own deck's faults. A fresh checker did not build it and does not know the excuses. Scripts are cheap and repeatable; use them first. Spend checker eyes on what scripts cannot see.

## Order

1. From the kit folder run one command:
   `python3 scripts/check.py my-deck`
   Replace `my-deck` with the deck folder. It runs settings, words and numbers, build, play-through and pictures. Fix every **must**, then run it again. Exit 0 means no must; 1 means a must; 2 means a setup error.
   - The report prints to the terminal: Must be fixed, Should be looked at, Pictures to look at, What was not checked, Checked.
   - Pictures are in `<deck>/out/shots/`: `sheet-N.png` contact sheets, `NN-id.png` for every slide at full size, and `NN-id-before.png` for each question slide before its answer.
   - `<deck>/out/notes.md` has the speaking notes, plan and still-open list. `<deck>/out/open.md` has numbered points for the person to answer.
   - `Checked:` names only the stages that ran. A stage under `What was not checked` (for example without Chromium or Pillow) was not checked.
2. Visual check with `checks/visual.md`, on the pictures in `out/shots/`.
3. Information check with `checks/info.md`, on the deck files and source material.
4. Fix, then run `python3 scripts/check.py my-deck` again. After a small fix use `python3 scripts/check.py my-deck --quick`: it checks changed, new and moved slides, slides sharing a fact, and deck-wide findings; the report says how many of how many. `--style NAME` builds another style.
5. Send back to the checkers every slide that changed or that a fix could have touched.

## What a script can see

`check.py` covers these, so checkers do not repeat them:
- settings: required and unknown fields, types, enum values, duplicate ids, `image_alt` with an image, `image` on a type that ignores it (should), table/code/callout/quote/break rules, missing fact references and image files;
- words and numbers: placeholders, cheesy lines, long dashes (not French), long English titles and very long titles, numbers against facts, hand-typed numbers, bar `show` and fact `show` against value, `calc` arithmetic, timing and short-version minute estimates, speaker split, mixed digit systems, a sample fact without sample or example in the slide title or source (should), a series unit repeated in `say` (should), a footer over 70 characters (should);
- play-through: visible `undefined`/`NaN`/unfilled `{{...}}`; text cut with `...` or cut off, out of its card or off the slide, on top of other text or a card, behind a drawing or box, or under the back-row size; contrast over real pixels; focus rings; squashed, badly cropped (over a fifth without `image_fit: cover`) or strip-like pictures and soft photos (should); chart geometry, labels, bars, lines, target and marker against the data; vote counts and percentages, quiz clock, slider drag and step; keys and typing in fields, black screen, backup, jump, help, presenter window, `?short`; table, chart, explore, callout and number slides at 1366x768 and 1024x768; the 16:9 slide inside 1024x768, 1366x768, 1280x720, 1200x900 and 1600x1200 windows; reduced motion; Arabic letter-spacing and mixed digits in labels; unembedded fonts and English kit words in a deck of another language; a slide that falls back to its plain version; internet requests, console errors and stored data;
- pictures: it takes the pictures and contact sheets; it does not judge them.

## What a script cannot see

- truth: whether a source says the number, whether a sum or formula is the right one, whether sources disagree, whether a chart hides a year or an inconvenient value, whether a claim is only a guess;
- meaning: a wrong conclusion, a term used for two things, a leading quiz, a quiz with no single right answer;
- pictures: what a photo or drawing really shows, a label baked into an image that is too small, a crop that loses a fifth or less but cuts the subject, a face, consent, brand look (scripts check contrast and crop size, not taste);
- fit: the brief, the share copy and whether anything private leaked, whether the short version still makes sense, whether the open list is complete;
- audience: how it lands in the room, the words read aloud, the hard questions.

## Starting a separate checker

If your app can start helpers (subagents), start one for each check. Give each helper only these files:
- both helpers: `checks/README.md` (finding form, levels, when to stop) and its own instructions file below;
- visual helper: `checks/visual.md`; the folder `<deck>/out/shots/` with all its pictures; `<deck>/deck.json` (for captions and `image_alt`); the style name; `styles/<name>/DESIGN.md`. Not the code, not `facts.json`, not your opinion;
- information helper: `checks/info.md`, and whether the person said yes to looking up the studies; `<deck>/deck.json`; `<deck>/facts.json`; `<deck>/out/notes.md`; `<deck>/out/open.md`; the brief (file or written task); the person's original material; and the share copy `<deck>/out/<deck>-share.html`. It searches the web for outside facts only when the person said yes to that.

Add to each brief: "Report what you find. Do not fix anything."
Which model a helper runs on is set by the app, not by this kit. If the person chose a model and your app can pass one, pass it. Otherwise use the model you run on yourself, when your app lets you choose. The visual check needs a model that sees pictures.

Before you start a helper, copy `checks/README.md`, `checks/visual.md`, `checks/info.md`, `styles/<name>/DESIGN.md` and the person's material into `<deck>/checks/` and give it only paths inside the deck folder. Many apps ask for permission when a helper reads outside the project, and nobody may see that question. Run `python3 scripts/share.py <deck>` yourself first, so it needs no script. Tell it to write each finding to `<deck>/checks/findings-<visual or info>.md` as soon as it has one.

Some apps give helpers no shared folder, or let them only read. Then put the instructions in the brief, attach the pictures and files, and let the helper return its findings in its answer; write them down yourself.

## When a helper fails or stays silent

- It does not start (a missing key, an unknown model): tell the person at once and ask with the question tool: try again on your own model, or you check it yourself.
- It stays silent: look whether it waits for a permission or a question, and tell the person what it waits for. Do not end your turn with only "still running".
- Before you stop a helper, and after it failed, read its findings file and everything it wrote. A finding counts even when the helper never finished.
- Never say "nothing is wrong" about a part whose check did not finish.

If the helper or you cannot see images, say so plainly. Do not claim a visual check. Measure what scripts measure, and list the exact files in `out/shots/` that a person must look at. If you can see them, still list any picture you could not judge.

## No helpers

Do the checks yourself in a separate pass. Finish building, open `checks/visual.md` and go through the full-size pictures from the last slide to the first, then `checks/info.md`. Tell the person that you checked your own work.

## Form of a finding

```
slide: compare
level: must | should | idea
what: The label "After" touches the edge of the box
where: right side, top
why it matters: it looks broken from the back row
fix: a shorter label, or a smaller number
```

- **must**: wrong, unreadable, broken, misleading, or embarrassing in front of people
- **should**: clearly weaker than it could be
- **idea**: taste; collect, use the good ones, never loop on them

A checker that finds nothing says "nothing found" and names what it looked at. It does not invent problems. It names what it could not check (no web, no eyes for images).

## When to stop

- a round without any *must*, or three rounds;
- a finding that comes back twice needs a different idea, not a third small repair: change the slide type, cut the text, or remove the drawing;
- what is still open after three rounds goes to the person, one sentence each.

## What "checked" may mean

Say "checked" only when `check.py` exited 0 with `Checked:` naming settings, words and numbers, build, play-through and pictures (or you name the skipped stage), both checks ran on the final deck, no *must* is open, and every remaining finding is listed for the person. Say "self-checked" when you did both yourself. A `--quick` run covers only the slides it lists; old pictures, skipped stages or a check before the last edit do not count.
