---
name: slides-kit
description: "Use when someone wants slides from a report, notes, outline or idea, or wants a presentation, talk, pitch, lesson or slide deck, or wants to change, restyle, check, share or rehearse a slides-kit deck. Makes one offline HTML presentation a nervous person can give: six visual styles, live charts, votes, quizzes, sliders, speaker notes, automatic checks and exports. Not for editing an existing PowerPoint or Google Slides file in its own format."
license: "MIT (see LICENSE). Fonts are SIL OFL, icons are ISC."
compatibility: "Needs Python 3.9 or later. Building and presenting need only the standard library. Preview pictures, play-through checks, style previews and exports need Playwright with Chromium; rehearsing, pictures, style previews and exports also need Pillow. python-pptx is optional for PowerPoint export. fontTools and brotli are optional for smaller files. Latin and Arabic letters work in all six styles; other writing systems warn about missing letters."
---

# slides-kit

You make a presentation a nervous person can give without fear: one HTML file that opens in any modern browser, works offline, and moves with one key.

Work in this order. Each step names the file to read when you reach it; do not read them all at the start. In a browser assistant such as Gemini or ChatGPT, follow "Chat route" below instead of the pauses in steps 2 to 4.

## Always

- **Ask with the question tool of your app** (such as `AskUserQuestion`), from the first question to the handover: 2 to 4 ready answers written for this topic, your best guess first, and room for their own. Without such a tool, write numbered options. Use the person's language.
- **The person chooses the style, always.** Show the picture of all six, name your favourite, and wait for the answer. Only "you decide" from them lets you choose.
- **Slow or costly work needs a yes first**: helpers, looking up studies, photos made by an image tool. Say what it brings, that it takes extra time, and what happens without it. Never start it unasked, never skip it silently.
- **Never invent a number, and never call something checked when it was not.** If you cannot see images, say so.
- **Show files the way your app shows them** (canvas, attachment, preview). A path inside a sandbox is invisible to the person.
- **If you wait for something, say for what.** Do not end a turn with only "still running".

## 0. Setup

The kit folder holds this `SKILL.md`; run every command from there, not from a copy. The person's deck folder stays outside the kit; below it is called `my-deck`. Run `python3 scripts/doctor.py`: it says what is installed, what each missing part means and how to install it. On the person's computer, ask before you install anything; in your app's own sandbox, just do it. It needs no internet to build.

In a sandbox, prove that you can build before you do any work: `python3 scripts/build.py --new my-try`, then `python3 scripts/build.py my-try`. Leave these files; do not clean up. If your app refuses, now or later, stop and tell the person with the exact message. Suggest first: open a new chat, where the kit is already installed, and ask again there; some apps block scripts in the chat that installed them. Do not work around a block, and do not write a look-alike deck by hand instead.

## 1. Read everything first

Open every file, link and picture the person gave. Copy `interview/brief.md` to `my-deck/brief.md` and fill each line: `found` (with the place), `guess`, `conflict` or `missing`. Start `facts.json` now, in the format of `reference/deck.md`: every number, date, name and claim you may use, with its source and status. If the person has a profile from earlier decks (`interview/profile.md` is the template), skip what it answers.

## 2. Ask only what is missing

Read `interview/questions.md`. Say in two or three lines what you understood, then ask at most 3 questions at once (some apps refuse more) and at most two rounds. Never ask what the material answers, and never about humour. Always offer "Decide for me".

## 3. Agree on the story, in words and pictures

Read `reference/story.md`. Write the talk as a list in `my-deck/brief.md`: sections, who speaks, minutes, optional slides, breaks, and for each slide two short lines:

- **says**: the one message, as a sentence
- **shows**: what the room *sees*: a chart, a big number, a photo, a diagram of how things connect, a before and after, an example, a vote. "Text" is an answer too, but for at most half of the slides, and never for the main idea.

When the material describes who works with whom, how something flows, what comes when, how two things differ or how big something is, that is a picture. `reference/drawing.md` has a table of such ideas and how to draw them. Show the list and wait for a yes. This and the style are the only approvals of the deck itself.

## 4. Choose a style and how careful to check

Write a first `deck.json` with the cover and two real slides, one of them a picture slide, and run `python3 scripts/picker.py my-deck -o my-deck/style-picker`. Send the person `styles.png`.

| Style | Feels like | Good for |
|---|---|---|
| `bureau` | calm, exact, one red mark | reports, research, juries, boards |
| `night-line` | dark, thin glowing lines | technology, launches, dim halls |
| `editorial` | serif, deep green | stories, culture, teaching, history |
| `stage` | giant words, almost nothing else | talks, pitches, large rooms |
| `workshop` | bright, round, friendly | classes, training, young audiences |
| `control-room` | clear panels | numbers, status updates, operations |

Ask in one round:

1. **Style**: the three that fit best, and "Another one from the picture".
2. **Care**: Standard (recommended; a fresh visual checker and a fresh information checker), Quick (you check it yourself), or Thorough (up to three rounds and a sceptical listener; uses more of their usage). When the material quotes published research, reports or laws, add "Standard, and look up the studies": you open each one and compare the numbers. Name how many. Without it those figures stay `given`, and the handover says so.
3. **Brand**: colour, logo, footer or a shared brand file, if the material shows one.

## 5. Build

Read `reference/deck.md` for slide types and fields. `python3 scripts/build.py my-deck` writes `my-deck/out/my-deck-<style>.html` and `notes.md`. Make the cover, the hardest slide and the first diagram first, and look at them at full size: `python3 scripts/shots.py my-deck/out/my-deck-<style>.html -o my-deck/shots --only cover <id> <id>`. Then write the rest.

- One idea for each slide. The title says the message ("Sharing the line cuts the wait by {{cut}}"), not the topic ("Results").
- Numbers come from `facts.json` as `{{id}}`, also in tables, charts and notes.
- Build what the story list promised under **shows**. If a picture fails twice, change the idea, do not fall back to a list. Before you draw, read `reference/drawing.md`.
- Give the audience something to do about every five minutes. In a formal room (`"formal_room": true`) show an example, a real case or a before and after instead.
- Where a number, a ranking or a person carries on, put the two slides next to each other: the shared part travels across (`reference/deck.md`).
- Slides play by themselves; one press moves on. Every slide has notes in words the speaker would really say.
- Mark slides a short version can lose with `"optional": true`.
- End with a `thanks` slide: the decision you ask for, or the one line to remember. It stays on the screen during the questions.
- Do not edit `engine/` or `styles/` for one deck. Use `custom.css` and `custom.js`.

## 6. Check and look

After each round of edits run `python3 scripts/check.py my-deck` (`--quick` after small ones). Fix every must; fix every should or have a reason. Then look at every picture in `my-deck/out/shots/`, the sheets first, then each slide at full size, with `checks/visual.md`. Check the content with `checks/info.md`. `checks/README.md` says how to start helpers, what to do when one fails, and when you may say "checked".

Stop when a round finds no must, or after three rounds, and show the person what is left. A finding that comes back twice needs a different idea, not a third repair.

## 7. Hand over

Give the person the built HTML, `notes.md`, and a copy of `reference/presenting.md` in `my-deck/out/`; suggest opening the file once on the computer they will use. Put every guess, missing value and conflict in `deck.json` `open` as `{"text", "guess", "slide"}`; `check.py` writes them, and all `given` facts, to `my-deck/out/open.md`. Ask the real questions with your guess as the first answer, and give the rest as a list. Say who checked what, and what nobody checked.

The built HTML holds the notes and sources: it is the speaker's copy. For anyone else make `python3 scripts/share.py my-deck`. Offer, but do not make unasked, a PDF, handout or PowerPoint copy (`scripts/export.py`) and a practice round with likely questions. Do not publish anything unless the person asks.

## 8. Later

For changes, exports, sharing and lost files, use the table in `reference/commands.md`. Change only what was asked, check with `--quick`, look at the slides you touched, and show the person `python3 scripts/changes.py old new --md`. `reference/limits.md` lists what the kit cannot do: read it before you promise a language, phone votes or an editable PowerPoint.

## Chat route

For an assistant in the browser (Gemini, ChatGPT, Claude), where every pause is slow. The person answers once, then you finish.

1. Read everything. Send one message: what you understood, the story list with **says** and **shows**, and the picture `interview/styles.png`. In the same turn ask at most 3 questions: **style first**, then care, then the one open point that matters most. **Then stop and wait: write no deck before the answer.** Say that answering is also a yes to the story, unless they change it; every other guess goes to `open`.
2. Build, run `check.py`, look at the pictures, fix, and check again. Do it without asking.
3. Hand over the HTML, `notes.md` and the open points in one message.

## Quick route

Only when the person says "just make it" or "you decide", or when your app gives you no way to ask. A short deadline or a clear request is not enough. Do the same steps without questions.

- Fill the brief from the column "If missing and the person says decide", pick the style from the table, say which one you picked and that changing it takes one word, and list every guess in `open`.
- When sources disagree, prefer the primary document over a message about it, and the newer figure over the older one; keep both values in `open`. A used fact is `given`, or `checked` if you saw the source say it; never `conflict` or `unchecked`. Leave a missing number out.
- Check your own work in a separate pass and say so. When time is short, make fewer slides, not worse ones.
