# Vectors

What painted promises at its floor, as cases any implementation can run: text
becoming cells, blocks painted onto a buffer, and the writes that bring a terminal
from one buffer to the next. The Lean model in [`../model`](../model) works out every
answer. Nothing here knows about Python.

Don't edit the JSON. Change the model or `model/Gen/Cases.lean`, then:

```bash
cd model && lake build && lake exe gen ../vectors   # the same bytes every time
```

painted's own runner is `tests/integration/test_vectors.py`.

## Reading a file

Each `.json` file is a list of cases. A runner must read every file and run every
case. All cases have:

| Key | Meaning |
|---|---|
| `name` | Unique within its file |
| `kind` | `text`, `ellipsis`, `paint`, `diff` or `terminal`: which section below |
| `law` | The theorem in `model/Laws` that the case is an instance of |
| `expect` | The one right answer |

A case in `questions.json` has `question` and `answers` in place of `law` and
`expect`. Nobody has ruled on it yet. Accept any of its answers, and nothing else.

**A cell** is `[character, style]`, one for each column. A wide character takes two:
its left half `["日", "plain"]`, then its right half, whose character is the empty
string, `["", "plain"]`. A right half is not a blank, `[" ", "plain"]`. If your cells
store the two alike, work out which is which from the cell to the left. A character
that carries marks is one string, such as `"x\u0301"`. Where a letter and its mark have
one composed character, as `e` and U+0301 have `é`, compose them before you start: no
case here has such a pair.

**A row** is a list of cells, and **a buffer** is a list of rows of one width.

**A style** is one of three names, `plain`, `bold` and `reverse`. Map them to any
three styles you can tell apart, with `plain` for text that has none.

**A run** is `{"text", "widths", "style"}`. `widths` has the columns each character
takes: 0, 1 or 2. Use these widths, or check that yours agree before you run the
case, so that a different table of widths is not mistaken for a broken promise. A
control character (U+0000 to U+001F, U+007F to U+009F) has width 1 here, because it
becomes one space.

**A place** is `[row, column]`, from zero at the top left. It can be negative.

Text is always one line. Splitting at line breaks comes first and is not covered, so
no case has a newline.

## The kinds

### `text`

Turn the runs in `text` into one row. If `width` is a number, clip or pad to exactly
that many columns. If it is null, use as many as the text takes. Padding is blanks in
the style `pad`. Compare the row with `expect`.

### `ellipsis`

The same with a `width`, but text that doesn't fit ends in the run `marker`. Compare
the row with `expect`.

### `paint`

Start from the buffer `before`. Paint `block`, a list of lines of runs, with its top
left corner at `at`. What falls outside the buffer is cut. Compare the whole buffer
with `expect`.

### `diff`

Ask for the writes that take a terminal from the buffer `before` to the buffer
`after`. Play them on a terminal that shows `before`. Then:

1. The terminal shows exactly `after`, with nothing unknown.
2. The writes touched no place that is not in `expect.touches`. A wide character
   touches two. Writing less is fine, if the first point still holds.
3. If `expect.touches` is empty, nothing at all was written.

If you send bytes, read them back from the bytes: a cell can be lost between the diff
and what is sent.

### `terminal`

These check the terminal your runner plays writes on, not your implementation. Start
from `before`, do each of `writes` in order (put `cells` with the first one at `at`),
and compare with `expect`. `null` is a place whose contents are not known.

The terminal has one rule beyond putting cells where it is told. **When a write
covers one half of a wide character, the other half becomes unknown.** Real terminals
differ here. Some blank it and some leave it, so an implementation that needs either
one is wrong on the other. A later write makes the place known again.
