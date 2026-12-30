# slides-kit

slides-kit is a skill for AI agents. It turns your notes, report or lesson into a presentation: one HTML file that works offline, moves with one key and is checked before you present.

> **Work in progress:** This is a side project and is still in development. Results may still need some work or manual tweaks, so if something breaks or looks off, please feel free to open an issue.

![All six styles moving at once: a number travels to the next slide, bars change their rank, one person joins a team, and a quiz answer turns over](docs/styles-moving.gif)

## What makes it different

- **One offline file.** The finished deck is one HTML file. It opens from disk in a modern browser with no network, and one key moves it forward. A second press while something moves finishes the animation.
- **Facts with sources.** Numbers and claims live in one list with their source. Slides show a fact with `{{id}}`, and the word and number check compares every number on slides, charts, notes and table cells with that list.
- **Checks before you present.** One command checks the fields, words and numbers, builds the deck, plays the talk slowly and quickly, and measures every slide for contrast, overlaps, text that is too small or missing, and charts that do not match their data.
- **A presenter window.** Press P for notes, time left, the budget for each section, a short version button, what the next press will do and a small picture of the next slide. Notes stay off the audience slide; the edit panel hides them behind a button.
- **Works in Arabic and Latin-script languages.** Every style has Arabic fonts, right-to-left layouts, Arabic or Latin digits and kit words translated into nine languages.

## Six styles

The same talk in every style: cover, comparison, drawing, chart and quiz.

### Bureau

Calm and exact: black and white with one red mark. For reports, research, boards.

![Bureau: cover with rows of people and one in red, and four more slides of the same talk](docs/styles/bureau.png)

### Night Line

Dark, with thin glowing lines. For technology, launches, science.

![Night Line: dark cover with people on a glowing line, and four more slides of the same talk](docs/styles/night-line.png)

### Editorial

A magazine in deep green, with people cut from paper. For stories, culture, history, teaching.

![Editorial: cover with a paper-cut audience in front of a screen, and four more slides of the same talk](docs/styles/editorial.png)

### Stage

Giant words, and few of them. For keynotes, pitches, large halls.

![Stage: orange cover filled with giant black words, and four more slides of the same talk](docs/styles/stage.png)

### Workshop

Bright, round and friendly. For classes, training, team days, young audiences.

![Workshop: yellow cover with a row of game pieces, and four more slides of the same talk](docs/styles/workshop.png)

### Control Room

Clear panels and condensed type. For status updates, operations, many numbers.

![Control Room: cover made of panels with charts and people, and four more slides of the same talk](docs/styles/control-room.png)

Every style has its own fonts, colours, motion and drawings. A deck can set a brand colour, a logo and a footer, or keep the brand in a `brand.json` file.

## Install it as a skill

> **Just hand it to your agent.** You do not need to set everything up or run the commands below yourself: give this repository (or `slides-kit.skill`) to your AI agent and tell it what talk you need, and it will handle setup, building and checking for you.

The kit needs Python 3.9 or later. Python alone builds a deck. Playwright with Chromium adds style previews, checks, rehearsal and exports; Pillow is needed for contact sheets, photo shrinking, rehearsal and exports; fontTools and brotli make embedded fonts smaller; python-pptx writes PowerPoint. Run `python3 scripts/doctor.py` to see what is installed and the exact install line for anything missing.

```
python3 scripts/package.py -o .
```

This writes two files in the kit folder. Both are also on the release page:

- **`slides-kit.skill`** for agents on your computer.
- **`slides-kit-upload.zip`** for assistants in the browser, such as Gemini, that accept only 100 files and no fonts or `.skill` files. It holds the same kit and needs no internet to build a deck.

Add the one that fits to your agent as a skill. **Then open a new chat to make your presentation:** some assistants block scripts in the same chat that installed them. In Claude Code you can also put this folder at `~/.claude/skills/slides-kit`.

Then say what you need, for example:

> Make a 10 minute presentation from this report for our city council.

The agent reads your material, asks only what is missing with ready answers to pick from, agrees the story and style with you, then builds and checks the deck.

## Use it by hand

If you are using an AI agent, you can skip this section and let your agent run everything for you. To run the kit yourself, a deck is a folder with `deck.json`, and when needed `facts.json`, `brand.json`, `custom.js`, `custom.css` and `images/`. Run these from the kit folder:

```
python3 scripts/build.py --new my-deck
python3 scripts/build.py my-deck
python3 scripts/check.py my-deck
python3 scripts/share.py my-deck
```

`--new` writes a small starter deck. The build writes `my-deck/out/my-deck-<style>.html` and `my-deck/out/notes.md`. The check writes `my-deck/out/open.md` for questions to answer and pictures in `my-deck/out/shots/`; add `--quick` after small edits. The share command writes `my-deck/out/my-deck-share.html`, a clean copy for the audience.

Fields are in [reference/deck.md](reference/deck.md), every command and option in [reference/commands.md](reference/commands.md), and the keys and presenter window in [reference/presenting.md](reference/presenting.md).

## What goes to the audience and what stays private

The built HTML is the speaker copy. It contains your notes, questions and answers, handover lines, backup slides, facts with sources, the deck source and any custom code. Send the share copy or a PDF or PNG export to the audience instead.

`scripts/share.py` leaves out notes, Q&A, handover lines, timing, optional marks, unused facts, fact details, private `x_` fields, comments, local paths and hidden photo data. It prints what it left out and what is still inside. A deck from someone else can still run custom code, so open it as carefully as any HTML attachment.

## Honest limits

- Phones cannot vote because the deck is offline. You count hands with the buttons or keys 1 to 4, or show example votes.
- PowerPoint export is pictures with the speaker notes, not editable slides. Its structure is checked, not PowerPoint itself.
- Automatic tests use Chromium only. Safari, Firefox, real phones, clickers, projectors and screen readers are not tested.
- Latin and Arabic work in all six styles, with kit words in nine languages. Persian and Urdu work partly. There are no fonts for Hebrew, Greek, Cyrillic or East Asian scripts; missing letters warn and fall back to a system font. Some extended Arabic letters are missing, and Night Line and Workshop lack a few extended Arabic and Vietnamese letters. The nine translations were not read by native speakers.
- PDF export has real text, but Arabic text copied out of a PDF has swapped letters in every style except Editorial.
- The presenter window needs pop-ups. If a pop-up is blocked you see a short notice in the corner, not your notes. Its clock survives a reload only while the window is open.
- The edit panel changes text and numbers on a slide, not layouts or colours. A saved file keeps the original embedded font, so new letters fall back to a plain font until you rebuild with fontTools.
- Without Pillow, photos are not resized and rehearsal, pictures and exports are not available; `check.py` lists what it skipped. With Pillow, rehearsal reports a photo shown more than about 2.5 times its pixel size as a should, but the build still succeeds.
- A finished deck is about 350 to 550 KB, because the engine, fonts and features are inside every file. Arabic in the Editorial style takes up to 850 KB.

## References and tests

- [docs/features.md](docs/features.md): every feature with a picture, short notes and its limits.
- [SKILL.md](SKILL.md): the agent workflow.
- [reference/deck.md](reference/deck.md), [reference/commands.md](reference/commands.md), [reference/presenting.md](reference/presenting.md): fields, commands and the talk itself.
- [reference/story.md](reference/story.md), [reference/drawing.md](reference/drawing.md), [reference/new-style.md](reference/new-style.md): story and timing, drawings and custom parts, making a style.
- [reference/limits.md](reference/limits.md): what the kit cannot do, in short, for the agent.
- [checks/README.md](checks/README.md), [checks/visual.md](checks/visual.md), [checks/info.md](checks/info.md): how a visual checker and a fact checker work.
- [examples/borrow-shop](examples/borrow-shop), [examples/one-line-or-three](examples/one-line-or-three), [examples/water-week](examples/water-week), [examples/one-page-review](examples/one-page-review) and [examples/community-library-ar](examples/community-library-ar): sample decks. All people, places and numbers are invented.
- [CHANGELOG.md](CHANGELOG.md): what changed in each version.

Run `python3 tests/run.py --list` to see the tests; `--quick` and `--only TEXT` make shorter runs. See [reference/new-style.md](reference/new-style.md) for how to add a style.

## Licences

slides-kit is under the MIT licence, copyright (c) 2026 slides-kit contributors. See [LICENSE](LICENSE).
Fonts are under the SIL Open Font License, with the licence next to each font in `styles/<name>/fonts/`.
Icons are from Lucide under the ISC licence; some are derived from Feather under MIT. See [engine/ICONS-LICENSE.txt](engine/ICONS-LICENSE.txt).
