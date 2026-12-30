# Commands

Run from the kit folder with `python3 scripts/<name>.py ...`. A deck folder holds `deck.json` and, when needed, `facts.json`,
`brand.json`, `custom.js`, `custom.css`, `images/`. Fields are in `reference/deck.md`; the talk handover is `reference/presenting.md`.

| I want to ... | Command |
|---|---|
| check what is installed | `python3 scripts/doctor.py` |
| make a starter deck | `python3 scripts/build.py --new my-deck` |
| build the HTML and notes | `python3 scripts/build.py my-deck` |
| build another style or path | `python3 scripts/build.py my-deck --style stage --readable -o out/deck.html` |
| build despite must findings | `python3 scripts/build.py my-deck --force` |
| recover source from a built HTML | `python3 scripts/build.py --extract out/deck.html -o recovered` |
| rebuild while editing | `python3 scripts/watch.py my-deck [--style stage] [-o out/deck.html]` |
| choose a style by looking | `python3 scripts/picker.py my-deck -o style-picker` |
| choose a style before a deck exists | `python3 scripts/picker.py --title "Our budget" --subtitle "Short talk" --accent "#0A6E5C" -o style-picker` |
| check everything once | `python3 scripts/check.py my-deck [--quick] [--json report.json] [--style NAME]` |
| check words and numbers only | `python3 scripts/lint.py my-deck [--json lint.json]` |
| play through a built deck | `python3 scripts/rehearse.py out/deck.html [--json r.json] [--only quiz] [--pictures pics] [--times]` |
| take slide pictures | `python3 scripts/shots.py out/deck.html -o shots [--only quiz 3 cover] [--motion]` |
| make PDF files | `python3 scripts/export.py out/deck.html --pdf [--handout \| --notes] [--paper a4\|letter] [--backup] [--before]` |
| make PowerPoint or PNG files | `python3 scripts/export.py out/deck.html --pptx` or `--png` (both take `--backup`, `--before`) |
| make a clean copy to send | `python3 scripts/share.py my-deck [--backup] [--no-names] [--with-notes] [-o file]` |
| list changes for approval | `python3 scripts/changes.py old-deck new-deck [--md] [--html review.html]` |
| pack the skill | `python3 scripts/package.py -o folder` |

## What check.py already runs

`check.py` runs settings schema, `lint`, `build`, `rehearse` and `shots` in that order. After a full check, do not run `lint`,
`build`, `rehearse` or `shots` again for the same question; use `check.py --quick` after edits. Run `lint` alone for a fast
text-only check without a browser, `rehearse` or `shots` alone for their own options (`--only`, `--pictures`, `--times`,
`--motion`, `--json`), and `build` alone for `--force`, `--readable`, `--new`, `--extract`, another `-o` path, or no Chromium.
`check.py` does not run `export`, `share`, `changes`, `picker`, `watch`, `package` or `doctor`.

One time model: `lint`, `check`, `changes`, `notes.md` and the presenter plan in the page use the same plan (`scripts/kit/timing.py`); its rules are in `reference/story.md`.

## Scripts

### doctor
- Use first, or when another script names a missing package. Writes nothing. Exit 0 when this Python (3.9 or later) can build, 1 when too old.
- Needs nothing. Reports Playwright, Chromium, Pillow, python-pptx, fontTools and brotli, with install lines for this Python. Uses Chrome, Chromium or Edge when one is already installed and Playwright's own is missing. Tests this Python only; installs nothing.

### build
- Use to make one offline HTML file and its notes, or to create/recover a deck folder. `--new FOLDER` makes a starter `deck.json` only; `--extract HTML -o FOLDER` recovers deck files, pictures and custom code (`--force` moves old files to `before-extract`).
- Options: `--style NAME` (default deck style, else bureau), `-o FILE`, `--force` (build despite schema musts), `--readable` (unminified, larger).
- Writes `my-deck/out/my-deck-<style>.html` by default and always `notes.md` in the HTML folder. Refuses a path not made by slides-kit; warns when the output file was built from another deck. Exit 0 ok, 2 error (musts without `--force`, missing/invalid files, unknown style, bad output path).
- Needs Python only; fontTools and brotli optional (smaller fonts), Pillow optional for images. Limits: built HTML embeds all private source (last section), never send it; `--extract` refuses a share copy.

### watch
- Use while editing. Rebuilds on any change in the deck folder and serves a preview at the printed `http://127.0.0.1:PORT/`; keeps the slide after each rebuild; shows build errors above the last good deck; the HTML file stays clean. Stop with Ctrl+C.
- Options: `--style NAME`, `-o FILE`, `--port N` (default a free port). Writes the built HTML and `notes.md` next to it. Exit 2 on start error; Ctrl+C stops normally.
- Needs no browser package to run; open the printed local address in your browser. Same optional packages as `build`.
- Limits: local address only, no login; does not run `check` or `rehearse`; a build error stays in the terminal and page until fixed.

### picker
- Use to let the person choose by looking. Deck mode shows the cover plus up to two different own slide types (fills from a sample if fewer); title-only mode works before a deck exists.
- Options: `-o FOLDER` (default `style-picker`), `--styles NAME ...` (bureau, night-line, editorial, stage, workshop, control-room; empty or unknown is exit 2), and for title-only `--title`, `--subtitle`, `--event`, `--names ...`, `--accent HEX`, `--accent-text HEX`, `--lang CODE`, `--dir ltr|rtl`.
- Writes `styles.png` (one picture for chat) and `styles.html` (click through styles) only after every style is rendered. Drafts go in a temporary folder that is removed on success and on error; an error leaves nothing new in the output folder and no private deck text in the message. Exit 0 ok, 2 error (no title/sections, empty styles, missing packages).
- Needs Playwright, Chromium and Pillow; fontTools optional for picture labels. Limits: six fixed styles, cover plus two slides only, half-scale screenshots; it shows style, not the whole deck.

### check
- Use as the main check after edits. Runs settings schema, `lint`, `build`, `rehearse` and `shots`. Options: `--quick`, `--json FILE` (`--json` alone prints JSON), `--style NAME` (check another style).
- Writes `out/<deck>-<style>.html`, `out/notes.md`, `out/open.md`, `out/shots/` (slide PNGs, before pictures on question slides, `sheet-N.png` sheets) and `out/.last-checked.json`. Clears old `out/shots/*.png` when it takes pictures. Exit 0 no must, 1 any must, 2 setup error; should findings do not fail.
- `out/.last-checked.json` holds fingerprints (hashes) of deck fields, slides, facts and files, not the deck text or notes. It is saved when the build worked and no stage was left unchecked.
- Needs Playwright, Chromium and Pillow for play-through and pictures. Without Chromium the text checks and build still run and the report lists what was not checked. No python-pptx needed.
- `--quick` compares the deck, facts, custom files and images with `out/.last-checked.json` and checks changed, new and moved slides plus slides sharing a changed fact; a changed style, kit version, file, deck field (other than notes, open, qa, timing fields and `x_`), section title or short name, or a fact used outside the slides checks every slide; with no state it checks all. If nothing changed it still builds and writes notes/open, then skips play-through and pictures. Quick checks update the saved state.
- Play-through checks the slide fits five window sizes: 1024x768, 1366x768, 1280x720, 1200x900 and 1600x1200. Table, chart, explore, callouts and number slides are laid out again at 1366x768 and 1024x768.
- Limits: Chromium only; checks fit, contrast, keys, charts and text, not taste or whether a fact is true; `--quick` trusts the saved state; does not run export, share or package.

### lint
- Use for a fast words-and-numbers check before browser work. Option `--json FILE` writes findings (`level`, `slide`, `path`, `problem`, `fix`). Exit 0 clean or should-only, 1 must, 2 deck/facts cannot be read. Runs the schema check too.
- Checks numbers against facts, calculations, chart labels, timing, placeholders and language rules. Also warns (should) on mixed digit systems, a sample fact without a sample or example word in the slide title or source, a series unit written again in `say`, and a footer over 70 characters. Needs Python only.
- Limits: cannot tell whether a fact is true; spelled-out numbers above twelve are checked in English only; CJK word counts are not counted; chart x values and line x coordinates are positions, not claims; raw table/line data with no fact gives a should unless in `lint_ok`.

### rehearse
- Use to play a built HTML like a presenter: fit, contrast, charts, votes, quizzes, sliders, keys, backup, jump, help, presenter, short version, small projectors, reduced motion, no network or storage.
- Options: `--json FILE`, `--only ID ...` (slide ids, space or comma separated, repeatable; unknown id exits 2 listing ids), `--pictures [DIR]` (small PNG crop for each must; default `<deck>-pictures` beside the HTML), `--times` (part timings).
- Writes only requested JSON (`level`, `slide`, `problem`, optional `place`, `picture`) and pictures. Exit 0 no must, 1 must, 2 error. Needs Playwright, Chromium and Pillow. Reads the finished HTML only.
- Limits: Chromium only; deck-wide checks still run with `--only`; parts overlap, so `--times` adds up to more than the total; calm run uses a fast clock by default (`REHEARSE_REAL_CLOCK=1` uses real timers); no real clicker, projector or human judgement; up to four pages at once.

### shots
- Use for a visual pass at finished slides. Options: `-o DIR` (default `shots`), `--only id number type ...` (for example `--only quiz 3 cover`; empty or no match exits 2 and lists ids), `--motion` (also freeze animations at half the style's pace as `-midway.png`).
- Writes `NN-id.png` per picked slide, `-before.png` on question slides (quiz, vote and gated custom parts), `-midway.png` with `--motion`, and `sheet-N.png` contact sheets (3 by 4, 640 px tiles). Removes old kit-made numbered pictures and sheets for slides no longer in the deck; other files stay. Exit 0 ok, 2 error. Needs Playwright, Chromium and Pillow.
- Limits: mostly finished state pictures; no checks or analysis; long ids are shortened to safe file names.

### export
- Use on finished HTML. Pick one or more of `--pdf`, `--pptx`, `--png`. `--handout` and `--notes` go with `--pdf` only and not together; `--paper a4|letter` (default a4) serves them. `--backup` adds backup slides (without it the count left out is printed); `--before` also exports the state before the answer on question slides.
- Writes next to the HTML: `<stem>.pdf`, `<stem>-handout.pdf` (two slides a page, visible source lines, writing space), `<stem>-notes.pdf` (slides beside notes, long notes on more pages), `<stem>.pptx`, `<stem>-pictures/NN-id.png` (old kit numbered pictures removed). `--notes` and `--pptx` say `(contains speaker notes)` on stdout.
- PDF uses 13.333 x 7.5 in pages with selectable text; a slide that prints differently is replaced by its picture and named on stderr. Exit 0 ok, 1 when the final PDF page still differs from the slide picture after fallback (for example a custom print rule moves the page); no PDF is saved then; 2 error.
- PowerPoint is 16:9 slide pictures with speaker notes and alt text; checked by package structure only, not opened in PowerPoint itself; slides are not editable.
- Needs Playwright, Chromium and Pillow for all formats; python-pptx for `--pptx`; poppler `pdftoppm`/`pdftocairo` optional for comparing real PDF pages (without it it compares Chromium print-media screenshots). Limits: Chromium only; fallback PDF slides are pictures; PowerPoint is a picture safety copy; Arabic text copied out of a PDF has swapped letters in every style except editorial.

### share
- Use to make the file to send. Input is a deck folder or finished HTML. Options: `-o FILE|FOLDER`, `--style NAME`, `--backup` (include backup slides), `--no-names` (leave out cover names and section speakers; free text is not scanned), `--with-notes` (handout with notes under each slide).
- Writes `my-deck/out/my-deck-share.html` by default; a finished HTML in `out/` whose name starts with the folder name writes there too; another finished HTML writes `<stem>-share.html` beside it. Prints `Wrote ...`, `Left out: ...` and `Still inside (check before sending): ...` (names, emails/links, interactive slides, code, pictures, notes). Exit 0 ok, 2 error.
- Needs Python only; fontTools/brotli optional for smaller fonts. No browser needed.
- Limits: default and `--backup` leave out notes, qa, handover lines, timing, optional marks, unused facts, fact details, open guesses, `x_` fields and the deck source (so `--extract` refuses the file); visible source lines stay. `--with-notes` adds notes and warns not to send it, but still leaves out qa, handover, facts and `x_`. Image metadata is cleaned for JPEG, PNG and WebP only; custom code stays; unusual custom slides may need CSS for phone width; Chromium only was tested.

### changes
- Use to show an approver what changed between two versions (folder or finished HTML each). Options: `--md`, `--html FILE` (review page with old/new pictures side by side when Chromium works; default target `new-folder/out/changes.html` or `<new-stem>-changes.html`), `-o FILE` (write text/Markdown or pick the HTML target). Without `-o` text goes to stdout.
- The talk time line uses the shared time model (`reference/story.md`). Exit 0 ok, 2 error. Chromium/Playwright needed only for `--html` pictures; text and Markdown need Python only.
- Limits: the report quotes changed text and private fields: speaker notes, Q&A, handover lines and fact sources appear in text, Markdown and HTML; `x_` fields are left out. Keep it for the reviewer, not the audience. It lists changes, not what stayed equal.

### package
- Use to pack the kit as a skill. Option `-o FOLDER` (default `.`; folder must exist). Writes two files and prints path, KB and file count of each: `<name>.skill` (one top folder, every file as it is) and `<name>-upload.zip` (for apps that take uploads in the browser: at most 100 files, only text files and pictures, `SKILL.md` at the top). Entries are sorted, with fixed time and permissions.
- In the upload package `engine/`, `styles/` and `examples/` are inside `bundle/*.json`. The first command writes them out, without internet: next to `SKILL.md`, or in the temporary folder when the kit folder cannot be written (`doctor.py` says where).
- Checks the `SKILL.md` header (name, description, under 500 lines), that every kit path it names exists and is packed, and licence files including one in each `styles/*/fonts` folder. Leaves out caches, hidden paths, system files, `plan/`, `tests/`, `docs/`, `out/`, `shots/`, `style-picker/`, `*.skill` and `README.md`.
- Exit 0 ok, 2 error. Needs Python only. Limits: checks files only; does not run the commands or tests; excludes README and docs.

## Outputs that contain speaker notes

- **Contain speaker notes:** built HTML and saved edited HTML (inside `#deck-source`, with Q&A, handover, fact details, open guesses and `x_` fields; the audience screen never shows them), `notes.md` (also Q&A, handover, timing, open points with fact claim/source/status), PowerPoint (`--pptx`, notes slides plus the auto section slide's handover line; no qa, fact details or `x_`), `--notes` PDF (plus the auto section slide's handover line; no qa, fact details or `x_`), and `share --with-notes` (notes only; qa, handover, fact details, unused facts and `x_` still out). Presenter and practice windows also show notes.
- **Do not contain speaker notes:** `--pdf`, `--handout`, `--png` and `shots` pictures (no notes, qa, handover, open guesses, fact details or `x_`), and `share` without `--with-notes` (also with `--backup` or `--no-names`). `open.md` has no notes: real questions (open guesses and facts with status `conflict` or `unchecked`) come first, each with value, claim and source; facts with status `given` are one last numbered point with value, claim and source. Reports from `check`, `lint` and `rehearse` can quote deck text and findings; treat them as private working files.
- `changes` reports contain notes, qa, handover and fact sources when they change (`x_` fields are left out). Reports from `check`, `lint` and `rehearse` (including JSON) can quote deck text and findings; treat them as private working files.
