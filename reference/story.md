# Building the story

## From time to slides

About one slide a minute by cues, plus the moments where the audience takes part. A calm speaker reads a written script at about 125 words a minute. Set `"notes_style"` to `"cues"` or `"script"` when the deck needs to say which one it uses; short notes are counted as cues, long notes as a script.

How lint estimates the time:

- **Cues**: 45 seconds for each main slide. A `break` slide counts its `minutes` instead. A quiz adds its `seconds` (default 20); a vote or explore slide adds 20 seconds. Each automatic section title slide adds 15 seconds.
- **Script**: the notes words at `words_per_minute` (default 125), plus the same quiz, vote, explore and break times. An automatic section title slide adds its handover words at that pace, or 15 seconds, whichever is longer.
- Without `notes_style`, an average of 50 or more words of notes on slides that have notes is script; fewer is cues. The summary line says `timing cues` or `timing script`.
- `minutes` is the slot. Lint warns when the estimate is more than 10% over it or under half of it. If every section has `minutes`, lint warns when they do not add up to the deck slot, and the presenter and practice plan use them for each section. Set section `minutes` only when the person gave them or the talk has several speakers; without them the slot is shared by what each slide needs. A break always keeps its own minutes.
- Mark slides you can drop with `"optional": true` and set `short_minutes`. The short version (`?short` or `KIT.setShort(true)`) leaves those slides out; with `short_minutes` set, lint checks its time and that at least one slide is optional.
- `lint`, `check`, `changes`, `notes.md` and the presenter plan in the page use this one plan (`scripts/kit/timing.py`). The plan table in notes.md gives each slide's planned time and the running time; notes.md is written in the deck's language, with its words and digits.

| Minutes | Slides | Moments for the audience |
|---|---|---|
| 5 | 5 to 6 | 1 |
| 10 | 9 to 12 | 1 or 2 |
| 15 | 12 to 16 | 2 or 3 |
| 20 | 16 to 20 | 3 or 4 |
| 45 | 30 to 38 | one for each five to seven minutes |
| 60 class | 28 to 36 plus 2 activities of 5 to 10 min | 2 or 3; 1 break of 10 min |
| 90 class | 42 to 54 plus 3 activities of 5 to 10 min | 3 or 4; 2 breaks of 5 to 10 min |
| 120 class | 58 to 70 plus 4 activities of 5 to 10 min | 4 or 5; 3 breaks of 5 to 10 min |

For a class, build blocks of about 25 minutes. Put each long activity and each break on a `break` slide with its `minutes` and what to do in `text`; lint counts the timer minutes. Use a quiz, vote or explore for a quick question. Put the class slot in `minutes` and section minutes that add up to it.

If it does not fit, cut content. Do not ask the speaker to talk faster. Cut slides go to `backup`, where they help with questions.

## Shapes that work

Choose one, then change it for the material. Each line is a section or a slide.

- **Pitch**: the problem as one person feels it · what it costs · your answer · proof · what it needs · the ask
- **Research**: the question · why nobody knew · what you did · what you found, one finding for each slide · what it does not show · what follows
- **Class or case study**: what the case is about · the tools you use on it · the findings · what decides it · conclusion · one question for the class
- **Lesson**: something they get wrong · the idea · an example · they try it · the usual mistake · they try again · one line to keep
- **Status update**: the result first · what changed · why · what happens next · the decision you need
- **Conference talk**: a moment or a surprise · the question it raises · three steps to the answer · what it changes · the line to repeat
- **Teaching a process**: what you get at the end · the steps · where it goes wrong · they do one step
- **Thank-you or ceremony**: why we are here · one story · the names · what comes next

## Making it hold together

- Write the last slide first. Everything that does not lead there can go.
- Read only the titles, one after the other. They have to tell the whole story.
- Start with something the audience knows, then move one step further.
- Put the strongest slide second to last, not in the middle.
- Let one thing carry the eye from slide to slide: first the big number alone, then the same number in a comparison; a ranking before, then after. Put such slides next to each other and the kit moves the shared part across. Two or three times in a talk is enough.
- A question to the audience belongs *before* the answer, while they can still be wrong.
- Groups: give each person one whole section, about the same speaking time, and one spoken line that hands over to the next. The kit adds a title slide between sections and waits there for the change.

## Writing for the screen

- Say it the way you would tell a colleague. Short words, short sentences.
- Titles carry the message, in under 75 characters.
- One number that matters beats five that are correct.
- Keep the same word for the same thing.
- No long dashes, no "not only but also", no three adjectives in a row, no show host lines.
- Compare a number with something people know: "136 hours is seventeen working days".

## When to use the newer slide types

- **table**: exact figures, a rubric or a short options comparison where the numbers must line up. Highlight one row or column with `hi` and add one `source`. Not for a trend (use `chart`), prose (use `points`), or more than 6 columns and 8 rows; cut or move the rest to `backup`.
- **quote**: one quotation with its speaker in `who`, and optionally `role` and a photo. Not for your own summary dressed as a quote, or for a long passage; use `statement` for a paraphrase. Quote marks follow `lang`.
- **break**: a real pause or exercise in a class or workshop. Put what to do in `text` and the length in `minutes`; it shows the time left and the time of day the room continues. It never moves the talk on by itself. Not a countdown to rush a speaker, and not an agenda slide.
- **code**: a short snippet the presenter can point at: up to 80 characters wide and 14 lines tall at readable size, with 1 to 3 highlighted `lines` and its `language`. Not a full source file or a configuration dump; split it or use a picture.
- **callouts**: a screenshot, diagram or drawing with 1 to 6 numbered points and short explanations. Not decoration, not more than 6 points, and not where a chart or table shows the same numbers more honestly. `x` and `y` count from the image's top left in both directions.
- **Photos** on `picture`, `statement`, `cover`, `thanks` and `quote`: a photo-led slide uses `picture`, a quiet photo beside a line uses `statement`, and the opening or closing photo uses `cover` or `thanks`. Always give `image_alt`; `image_fit` is `cover` (crop) or `contain` (whole picture). Keep photos in the art slot, never behind words.

## Right-to-left languages

- For Arabic set `"lang": "ar"`; the build fills `"dir": "rtl"` and `"locale": "ar-EG"`. Quote marks, Arabic-Indic digits (or `"digits": "latin"`), quiz letters and interface words follow the language.
- For another known language the build fills its locale, direction and UI words; the translations are not read by native speakers. For Persian, Urdu or another right-to-left language, set `"dir": "rtl"`; the kit's own words and quiz letters stay English unless the deck gives `words`, and quotation marks stay English.
- Persian and Urdu letters and digits have a font; Urdu digits are Latin by default. Hebrew, Greek, Cyrillic and East Asian scripts have no font: the build warns and they show in a system font.
- Write slide text and notes in the language the room reads. Write names and numbers the way people say them.
- Let the layout mirror. A style's own drawings may mirror; your custom drawings, text, numbers, clocks, ticks, logos, photos and callout points stay as drawn. Charts keep time running left to right unless `mirror_time` is true.
- Text copied out of an exported PDF has swapped Arabic letters in every style except editorial.
- Read the Arabic sample and check an RTL deck in the browser before the talk.

## Speaker notes

Two to four sentences for each slide, in spoken words. Start with what to say when the slide appears. Add what to do: "Wait for the hands", "Drag it to the right". Explain anything on the slide that someone could ask about. Write numbers the way they are spoken. If the speaker talks in another language than the slides, write the notes in the language they speak.

Two to four sentences a slide is a cue card, not a script. A ten-minute talk written as cues has 9 to 12 slides; a ten-minute talk written as a full script needs about 1,250 words of notes at 125 words a minute. Set `"notes_style": "script"` and optionally `"words_per_minute"` when the notes are the whole script. Without `notes_style`, the check guesses from note length: 50 words a slide or more counts as script, fewer as cues.

Write a slide so the notes have something to add: the slide carries the claim, the short list and the number the room reads; the notes carry what the room cannot read, such as what to point at, why it matters, one example, a question to ask and what happens next. Do not copy the title or the bullets into the notes. Lint flags notes under three words and notes that only repeat the title. Notes appear in the presenter window, practice, the edit panel behind Show speaker notes, and `notes.md`, never on the audience slide.
