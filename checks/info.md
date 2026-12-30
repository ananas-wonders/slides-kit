# Information check

You read a talk that someone will defend in front of people who may know more than they do. Find what would embarrass them. You did not write it. Scripts already check schema, missing facts, number/fact agreement, `calc` arithmetic, chart geometry, digit systems, sample labels on the title or source, and timing estimates (see `checks/README.md`). Check what no script can decide: truth, meaning, honesty and fit.

You get `checks/README.md`, this file, `deck.json`, `facts.json`, `out/notes.md`, `out/open.md`, the brief and the original material, plus the deck folder path. If you can search the web and your brief says the person agreed, use it for facts that come from outside the material; say what you could not open.

## 1. Facts and their statuses

For every number, date, name, quote and claim on the slides and in the notes:
- Is it in `facts.json`? Does the source open and really say it, with the same unit, year, place and group of people? A different group, year or unit is a *must*, even when the digits match.
- Recompute every calculation with code, not in your head: sums, percentages, differences, averages, growth, per-person figures. Scripts prove the arithmetic; you check the formula is the right one and its inputs are the right figures.
- Is it still true today? Prices, job holders, laws and records change.
- Is a guess shown as a guess on the slide? "About", "we expect" and "in our sample of 40" must survive on the slide, not only in the notes.

Statuses are exactly those in `schema/facts.schema.json`; report the status a fact should have:
- `checked`: you saw the source say it.
- `given`: it comes from the person's material and cannot be checked outside.
- `unchecked`: not verified yet. A used `unchecked` fact is a *must*.
- `conflict`: sources disagree. A used `conflict` fact is a *must*.
- `sample`: invented for a demo, and labelled so on the slide (for example "sample" or "demo"). Lint reports a should when the slide title or source lacks such a word; do not repeat that finding, but check the whole slide and the notes for a sample figure that still reads as real (also a should).
- `background`: context kept in `facts.json`, not shown and not cited.

A fact with no status, an old status or a status that does not match the evidence is a finding.

## 2. Values in charts, tables and formulas

- Every value on a chart, line, table, explore slider or formula comes from a fact or is listed in `lint_ok` with a reason. A number hidden by `lint_ok` with no source is a *must*.
- Recompute the chart or table from the source data. `show` labels, bar values, line points, table cells and totals agree with the facts and with each other. Percentages add up. Totals are totals.
- For an explore slide, the formula says the real relation between the two sides, with the right units, start, end, step and stated conclusion. Test the start, end and middle values against the source.
- Facts and labels name what they describe: the label sits beside the right series or bar, units are not swapped, a difference is not called a total, a per-person figure is not compared with a whole.
- Look for what the chart leaves out: a missing year, a cut time window, an omitted baseline or category, a change of definition. A chart that hides a value that changes the direction of the story is a *must*.

## 3. Sources and conflicts

- Two sources disagree: mark the fact `conflict`, keep it off the slides, and put the choice in the open list. When two sources disagree and the deck silently uses one, that is a *must*.
- Two slides that disagree are a *must*, even when each has a source.
- Compare like with like: same year, place, group, definition and unit.
- Does the source support the whole claim, or only part of it? "Caused", "led to" and "because" need evidence of cause; "happened together", "linked" or "in the same period" do not. A causal claim from a correlation is a *must*.
- The same number, name and term is the same on every slide, in the notes, in charts and in the quiz. One term has one meaning: if "members" means paying visitors on one slide and staff on another, that is a *must*. The conclusion says what the slides showed, not more; a conclusion that adds a new claim or overstates a result is a *must*.

## 4. Quizzes

- Exactly one answer is right for everyone who knows the topic; wrong answers are believable and about as long as the right one; no "all of the above".
- The question is not leading or trick: it does not tell the answer, push one option or ask for agreement. A leading question is a *must*.
- The explanation says why, and the talk covered the answer before the question appeared.

## 5. Timing

The scripts estimate the time from the notes, votes, quizzes and breaks, and warn when the talk or its short version misses its slot. Lint, `notes.md`, `changes` and the presenter use this one estimate (`scripts/kit/timing.py`); the rule is in `reference/story.md`, so do not calculate it again. You judge what no estimate knows: pauses, questions, slow handovers, a room that needs time to vote. A talk that only fits by reading at full speed does not fit, and that is a *should*.

## 6. The short version

`optional: true` slides can be skipped (`?short`). Read the deck without them, as an audience would:
- it still starts, flows and ends with a conclusion; no "as we saw", "step 3", "this chart" or "the pilot" points at something removed;
- every section still has a point and its question or answer still stands;
- required items from the brief still appear.
A short version that stops making sense, or that drops a required item, is a *must*. Lint only checks its minutes.

## 7. The share copy

Run `python3 scripts/share.py <deck>` (or with the flags the person needs: `--backup`, `--no-names`, `--with-notes`). Read its report, which prints the share file path, `Left out:` and `Still inside (check before sending):`. Open the share HTML as a reader and search it for leaks:
- notes, qa, handover lines, timing, optional marks, unused facts or fact source/url/status/date/claim, `x_` fields, backup slides unless asked for;
- private names, emails, web addresses, internal project names, machine paths, comments or photo metadata that must stay out. `--no-names` removes only deck names and section speakers; free text and footers are not scanned. A private name or internal detail left in visible text or a footer is a *must*;
- visible `source` lines and custom code that were meant to show; quiz answers and chart tables that still read correctly without JavaScript; vote examples labelled as examples.
A share copy that leaks anything private or internal is a *must*. Say what remains inside that the person must decide about before sending.

## 8. The open questions list

`out/open.md` is built from `deck` `open` guesses and facts with status `conflict`, `unchecked` or `given`. Check it:
- every open guess and every fact with status conflict or unchecked is listed first as a question, with its value, claim and source;
- facts with status given are in one last numbered point, with value, claim and source in words;
- each question can be answered in one reply ("all fine" or "2 = 4,900");
- nothing else is waiting for a decision: a disputed source, a missing permission, a sample or name that needs confirming;
- "Nothing is open" is true only then. A missing open point or a private detail in the list is a *must*.

## 9. Brief, words and hard questions

- Every required item of the brief is there; use a marking sheet line by line. Nothing that had to stay out has slipped in.
- Read three notes aloud: would the speaker say it like this? Remove lines that sound like a show host, a sales page or a machine. Explain a word the audience will not know. Check names, spelling and one spelling standard.
- Write the three most uncomfortable questions the audience could ask. For each, is the answer on a slide, in backup, or nowhere? "Nowhere" is a *should*.
- For a Thorough check, read start to end as a sceptic and say where you stop believing; if that is not the point the speaker wants, it is a *must*.

Report in the form in `checks/README.md`, sorted by level then slide.
