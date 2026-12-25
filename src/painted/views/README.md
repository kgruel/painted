# painted.views — Data Rendering

Pictures arrange data, and components hold state across frames. Import everything from here.

## Pictures

A picture is data and how it's arranged. It draws itself once it knows its width:
`picture.block(width, fidelity) → Block`. Without a width it's as wide as it needs to be.
`Table`, `Tree`, `Chart`, `Flame`, `Picture` and `draw` are on the `painted` root too.

```python
from painted.views import Chart, Flame, Picture, Table, Tree, draw
```

How a value reads (a word's color, `1.8G`, `340ms`) comes from what the value is, so it's the
same in every picture: see `painted.meaning`. `fidelity.depth` is how much to show: 0 for
`-q`, 1 without a flag, 2 for `-v`, 3 for `-vv`.

- **`Table(data, columns=None, more=())`**: a row for each record (your classes, NamedTuples,
  dicts, or lists of values in the order of `columns`). A cell can also be a `Span` or a `Line`
  you styled, and its refs stay. `more` are fields shown from `-v` on. From `-v` on, a table
  that would hide something (too wide, or a value with records of its own) shows each row as
  its fields instead. `-q` is the number of rows.
- **`Column(name, title=None, width=AUTO, align=None, min_width=None, max_width=None,
  ellipsis_side=EllipsisSide.END)`**: for where a field name isn't enough. `width` is `AUTO`,
  `Fill()` or a number of columns. Amounts align right. Where there isn't room, text is cut and
  an amount isn't: its column is left out, and the edge says so. `min_width=AUTO` does the same
  for text that says nothing in part, such as an id.
- **`Tree(data, name=None, node=None)`**: things inside things. Dicts, records, lists, sets,
  `(label, children)` tuples and objects with `.children`. The default opens two levels, `-v`
  three, `-vv` all; a node left closed says how many are inside. `node=` draws a node yourself:
  it gets the key, the value and the depth, and returns a `Block` of one row (a taller one
  raises `ContractError`; for more, put it inside the node).
- **`Chart(data, value=None, label=None)`**: bars for named numbers, or a range and one line
  for a series. `value` is the field of your records to compare. Bars start at zero on one
  shared scale. A chart fills its width, and is 80 columns without one.
- **`Flame(data, height=None, colors=None)`**: parts of a whole, each as wide as its share,
  with their own parts under them. Amounts are of one kind, since they're added up. With
  `height` it's columns that many rows tall.
- **`Table.window(state, width, height)`** and **`Tree.window(…)`**: the part someone is at, in
  exactly that much room, with their row marked. It's for an app that has the keys itself;
  `run_cli`'s `-i` does it for you. A table's state is a `ListState` and a tree's a `TreeState`,
  and both move alike (`move_down()`, `move_to(i)`). `scrolled(state, height)` keeps the row in
  the window, `selected(state)` is the record or value it's at, and a tree's `toggled(state)`
  opens or closes it. A table's window has all of its rows, whatever limit `fidelity` has on
  lines. Keep the picture for as long as the data is the same: it reads all of it
  once.
- **`Picture`**: subclass it, with your data as `data`, to make your own.
- **`draw(value, width=None, fidelity=Fidelity())`**: the `Block` of any value, as `paint()` and
  `run_cli` draw it: several of one of your classes are a table, one that holds more of its own
  kind is a tree, and anything else is written as what it is.

## Stateless views

- **`sparkline`** / **`sparkline_with_range`** — inline mini-charts from numeric sequences. NaN and infinity show as `?`, here; a `Chart` writes them but draws no bar.
- **`cost_meter`** — one-row gauge of observed per-frame costs against a time budget; returns `None` when there are no observations, so static output stays undressed.
- **`callout`** — severity-tagged message line (`callout(subject, *, severity, detail, hint, box, width)`); `severity` is a `Severity` enum driving glyph + color, with optional muted detail / `↳ hint` lines and an optional box (width-exact, border included).
- **`render_traceback`** — an exception as a record tree: `render_traceback(exc, zoom, width, *, suppress=(), redact=default_redact) → Block`. Accepts a live `BaseException` (captured internally) or a pre-captured `TracebackException`. Frames are records on a continuous gutter rail (the rail encodes ONE dimension — frame origin: app vs suppressed/library); cause/context chains and `ExceptionGroup`s are the tree. The zoom ladder is additive: MINIMAL (type + message + innermost frame) → SUMMARY (frame stack, chains summarized, suppressed folded) → DETAILED (source ±1 with a display-column-correct caret, chains fully rendered) → FULL (source ±3, redacted + budgeted locals, groups expanded). `suppress` folds frames whose module path matches a substring; `redact` masks sensitive local names at FULL. This is the renderer `painted.install()` and `PaintedHandler` deliver — see the API guide's Diagnostics section and `docs/DIAGNOSTICS_DESIGN.md`.

## Components

Frozen state + pure render function. Pattern: `State + render_fn(state, ...) → Block`.

```python
from painted.views import SpinnerState, spinner, DOTS
from painted.views import ProgressState, progress_bar
from painted.views import ListState, list_view
from painted.views import TextInputState, text_input
```

- **`spinner(state) → Block`** — animated spinner. Frames: `DOTS`, `LINE`, `BRAILLE`.
- **`progress_bar(state, width) → Block`** — horizontal progress bar. `ProgressState` holds its value to 0.0–1.0; NaN draws a bar of `?`.
- **`list_view(state, items, visible_height) → Block`** — scrollable list with selection. `items` are `Line`s, and a `Span`'s `ref` stays on the cells it draws, so `Surface.hit` finds it. Start from `ListState().with_count(len(items))`, move with `move_down()` / `move_up()` / `move_to(i)`, and follow the selection with `scroll_into_view(visible_height)`.
- **`text_input(state, width) → Block`** — single-line input with cursor.

<!-- docgen:begin frag:frozen-state#full -->
All state types are frozen — immutable dataclasses. State is created through its
constructor and updated with `dataclasses.replace()`, which returns *new* state; it is
never mutated in place. Rendering is a pure function of that state —
`render_fn(state, ...) → Block`: same inputs, same output, no side effects.
<!-- docgen:end -->

## Host rung — the frame vocabulary (law-6 evidence)

The host half of the dual allocation contract (`docs/HOST_RUNG_DESIGN.md` §6):
when a renderer is *not* offered height it returns natural-height content and the
host applies a viewport. The **frame vocabulary** lives here; the stateful host
adapter that drives it (`ViewportAdapter`) is host orchestration, not a view, so
it lives at the package root — `from painted import ViewportAdapter`.

```python
from painted.views import evidence_row, assemble_frame   # the frame vocabulary (S2)
```

- **`evidence_row` / `assemble_frame`** — the law-6 scroll-evidence *row* and the
  F-conditional frame builder. `assemble_frame(content, F, offset)` slices to
  exactly `F` rows, appending one evidence row when content overflows (waived at
  `F=0`). Both the root `ViewportAdapter` and offered-arm final renderers that
  reserve their own body viewport consume this builder rather than inventing
  evidence twice.

## Aesthetic

Contextual defaults via ContextVar — set globally or scoped via context manager.

```python
from painted.views import Palette, use_palette, current_palette, DEFAULT_PALETTE, NORD_PALETTE, MONO_PALETTE, PAINTED_PALETTE
from painted.views import IconSet, use_icons, current_icons, ASCII_ICONS
```

- **`Palette`** — 5 semantic Style roles (`success`, `warning`, `error`, `accent`, `muted`), plus a `series` categorical ramp (consumed by `Flame`).
- **`IconSet`** — named glyph slots: spinner, progress, tree, sparkline.
- `use_palette()` / `use_icons()` — setter (no arg = get current) or context manager (scoped override).

## Visual effects

```python
from painted.views import render_big, BigTextFormat, BIG_GLYPHS
```

`render_big(text, style)` — large block-character text.

## Profile bridge

```python
from painted.views import profile, parse_collapsed, ProfileResult
```

Flamegraph-compatible profiling utilities.
