# Test fixture decks

These decks are for tests only. They are built with the same
`scripts/build.py` as real decks. Other lanes may add their own fixture
folders here too.

Known failures are marked in `tests/browser/test_decks.py` with
`@helpers.expected_failure(<file>, ...)`, naming the file that must change.
A fix makes the test pass and the runner reports `XPASS` with that file name;
remove the marker then.

| Folder | What it holds |
|---|---|
| `charts/` | Chart edge cases: years, decimals, negatives, all zero, one point, four lines, zero bar, long labels. |
| `rare/`, `rare-ar/` | Allowed combinations the other decks leave out: a source on every slide type, points without icons, steps without text, votes without drawings, a highlighted first side, a list in custom html. |
| `arabic/` | Arabic deck: `dir: rtl`, `lang: ar`, `locale: ar-EG`, translated `words`, mixed names, Arabic-Indic fact values. |
| `everything/` | Every slide type, two sections with the automatic section slide, awkward text, a long number unit, a fractional explore step, a tied vote, a custom drawing and custom live part. |

Known failures marked now, by file:

- `styles/bureau/style.css`: long number unit overflows its box.
