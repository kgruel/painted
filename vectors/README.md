# Vectors

What painted promises at its floor, as cases any implementation can run: text
becoming cells, lines wrapped into rows, blocks painted onto a buffer, and the writes that bring a terminal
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
| `kind` | `text`, `ellipsis`, `wrap`, `paint`, `diff` or `terminal`: which section below |
| `law` | The theorem in `model/Laws` that the case is an instance of |
| `expect` | The one right answer |

**A cell** is `[character, style]`, one for each column. A wide character takes two:
its left half `["日", "plain"]`, then its right half, whose character is the empty
string, `["", "plain"]`. A right half is not a blank, `[" ", "plain"]`: a diff that can't
tell them apart leaves half of a character on the screen. **A character** is everything shown together: a letter with its marks (`"x\u0301"`), a
syllable with its vowel signs (`"हि"`), a flag (`"🇺🇸"`). In Unicode's terms it is a
grapheme cluster. Where a letter and its mark have one composed character, as `e` and
U+0301 have `é`, compose them before you start: no case here has such a pair. Two marks a
run apart still make one character, in the style and with the link of the run it starts in.

**A row** is a list of cells, and **a buffer** is a list of rows of one width.

**A style** is one of six names. `plain` is text with no style, `bold` and `reverse` are
marks, and `red` and `blue` are colors. `link` is text with no style that carries a link:
if you keep links apart from styles, compare both. Colors matter here because two cells
can differ in nothing else.

**A line's own style** is `line`, where a case has it. The line's padding takes it, and so
does any run that is `plain`. A run with a style of its own keeps that.

**A run** is `{"text", "widths", "style"}`. `widths` has one entry for each code point: 1
or 2, the columns of the character it starts, 0 if it joins the one before, or null if it is
never shown. Never shown are skin tones, the variation selectors U+FE00 to U+FE0F, and format
characters without a column, such as the joiner in `👩‍💻` and the marks that reverse text; and a mark
with no character before it. Use these widths, or check that yours agree before you run the
case, so that a different table of widths is not mistaken for a broken promise. A
control character (U+0000 to U+001F, U+007F to U+009F) has width 1 here, because it
becomes one space.

**A place** is `[row, column]`, from zero at the top left. It can be negative.

Text is always one line. Splitting at line breaks comes first and is not covered, so
no case has a newline.

## What an implementation must never send

**Never send a wide character that starts in the last column of the screen, or half of a
wide character at all.** A terminal wraps what doesn't fit onto the next row, and on the
last row it scrolls everything up. Nothing on the screen can be counted on after that, and
no later diff puts it right.

The model proves that a diff never does this (`diff_fits`), on one condition: no buffer
holds half of a wide character. So whatever writes into a buffer has to keep that
condition, for a block that hangs off an edge as much as for one that fits.

**Terminals differ on the width of a character of several code points.** The widths here are
wcwidth's. Vim's terminal, for one, gives a flag four columns. So move the cursor after such
a character, write again what it could have been drawn over, and turn wrapping off
(`ESC[?7l`) while you write it, or a flag in the bottom right corner scrolls the screen.
Then such a terminal is wrong only in the character's own columns. The model takes the
widths as given, and says nothing about this.

## The kinds

### `text`

Turn the runs in `text` into one row. If `width` is a number, clip or pad to exactly
that many columns. If it is null, use as many as the text takes. Padding is in the line's
own style. A column that is left because a wide character was cut there is a blank with
that character's style and link. Compare the row with `expect`.

### `ellipsis`

The same with a `width`, but text that doesn't fit ends in `marker`, right after the last
character that is kept. The marker stands for what it hides: it has the style and link of
the first character that is not shown, and so has a column left after it. A marker that
doesn't fit is cut too, but it is never left out to show text. Compare the row with
`expect`.

### `wrap`

Break the line in `text` into rows of exactly `width` columns, and compare the rows with
`expect`. `break` says where a row may end:

- `character`: anywhere. A row ends where the next character doesn't fit.
- `word`: at spaces, which are left out where a row ends. A row ends where the next word
  doesn't fit. A word wider than a whole row starts a row of its own and is broken at
  characters. Spaces that start the text are kept, unless the first word doesn't fit after
  them: then all of them are left out, and there is no blank row.

A character wider than a whole row is left out. A control character is a space, so a tab
ends a word.

### `paint`

Start from the buffer `before`. Paint `block`, a list of lines of runs, with its top
left corner at `at`. What falls outside the buffer is cut. Compare the whole buffer
with `expect`.

If there is a `region`, `[row, column, height, width]`, paint through it. `at` then counts
from the region's top left corner, and what falls outside the region is cut too. A region
can hang off the buffer. Half of a wide character that is left, by a cut at the region's
edge or the buffer's or because something was painted over the other half, is a blank in
its own style, with its own link.

### `diff`

Ask for the writes that take a terminal from the buffer `before` to the buffer
`after`. Play them on a terminal that shows `before`. Then:

1. The terminal shows exactly `after`, with nothing unknown.
2. The writes touched no place that is not in `expect.touches`, and none twice. A wide
   character touches two. Writing less is fine, if the first point still holds. You may
   also write again the places right after a character of several code points: see below.
3. If `expect.touches` is empty, nothing at all was written.

If you send bytes, read them back from the bytes: a cell can be lost between the diff
and what is sent. Your terminal must add styles up as a real one does: a new style adds to
the one before it until a reset.

### `terminal`

These check the terminal your runner plays writes on, not your implementation. Start
from `before`, do each of `writes` in order (put `cells` with the first one at `at`),
and compare with `expect`. `null` is a place whose contents are not known.

The terminal is as wide as `before`. It has two rules beyond putting cells where it is
told, both for where real terminals differ:

- **When a write covers one half of a wide character, the other half becomes unknown.**
  Some terminals blank it and some leave it, so an implementation that needs either one is
  wrong on the other. A later write makes the place known again.
- **When a character doesn't fit on its row, the whole screen becomes unknown.**
