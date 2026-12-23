# painted.views — Data Rendering

Lenses (stateless) and components (frozen state + pure render). Import everything from here.

## Lenses

Stateless functions: `fn(data, zoom, width) → Block`.

```python
from painted.views import shape_lens, table_lens, tree_lens, chart_lens, flame_lens, sparkline
```

- **`shape_lens`** — auto-dispatch by data shape: the explicit *inference* lens (`lens=shape_lens`). Dict → key-value, list → items, numeric → chart, nested → tree. `paint()`'s no-lens default *transcribes* declared shape — it never infers arrangement; `shape_lens` is what you reach for when you want the guess.
- **`table_lens`** — an ordered `Sequence` of records (dicts, dataclass instances, NamedTuples) as aligned columns, without selection. Columns are the first-seen union of declared fields (dict keys retain identity); missing fields are blank and `repr=False` stays suppressed. Columns containing only int/float values right-align, excluding bool and all Enum values (including IntEnum/IntFlag); explicit alignment wins. Zoom `<=0` shows counts, positive zoom shows the table; zero-visible-field records show counts at **every** zoom, and an empty sequence shows `0 rows`. Refuses bare records (wrap in `[record]`), text/binary containers, sets, generators and unsupported rows, including non-dict mappings, with index/type guidance. Formatted cells and derived/explicit headers containing LF or CR are refused at every zoom: supply single-line text or use a multiline layout, never silent flattening. Other C0/C1 controls, including DEL, become one space each, matching Cell/transcription. Explicit headers retain styles, refs and column settings at the `table()` input boundary without mutating caller values; `table()` still draws headers in its own base style. Enum cells preserve transcription's named spelling/fallback. `columns=` overrides widths/headers positionally and must match the derived count even at low zoom or on empty input; header spelling may differ. Width is exact; nonpositive width collapses before validation. `fidelity` budgets/tags are not consumed. Use `table()` for scrolling or selection. Contract: `docs/PAINT_DESIGN.md` §3, consumer amendment.
- **`tree_lens`** — hierarchical data, containers of any kind expanding into child nodes (list, tuple and set items are numbered from 0); a node the zoom leaves closed shows its child count. A node slot is an offer of height 1: `node_renderer` must return exactly one row (a taller Block raises `ContractError`, never a silent crop). For multi-line node detail, nest it as child nodes.
- **`chart_lens`** — numeric data: count and range at zoom 0, a sparkline at 1, both plus the labels at 2, one labeled bar per value at 3. Bars are drawn from zero, negative values to its left; values print without a unit, so put one in the label.
- **`flame_lens`** — proportional visualization (flame graph style).
- **`sparkline`** / **`sparkline_with_range`** — inline mini-charts from numeric sequences. NaN and infinity show as `?`, here and in `chart_lens`.
- **`cost_meter`** — one-row gauge of observed per-frame costs against a time budget; returns `None` when there are no observations, so static output stays undressed.
- **`callout`** — severity-tagged message line (`callout(subject, *, severity, detail, hint, box, width)`); `severity` is a `Severity` enum driving glyph + color, with optional muted detail / `↳ hint` lines and an optional box (width-exact, border included).
- **`render_traceback`** — an exception as a record tree: `render_traceback(exc, zoom, width, *, suppress=(), redact=default_redact) → Block`. Accepts a live `BaseException` (captured internally) or a pre-captured `TracebackException`. Frames are records on a continuous gutter rail (the rail encodes ONE dimension — frame origin: app vs suppressed/library); cause/context chains and `ExceptionGroup`s are the tree. The zoom ladder is additive: MINIMAL (type + message + innermost frame) → SUMMARY (frame stack, chains summarized, suppressed folded) → DETAILED (source ±1 with a display-column-correct caret, chains fully rendered) → FULL (source ±3, redacted + budgeted locals, groups expanded). `suppress` folds frames whose module path matches a substring; `redact` masks sensitive local names at FULL. This is the renderer `painted.install()` and `PaintedHandler` deliver — see the API guide's Diagnostics section and `docs/DIAGNOSTICS_DESIGN.md`.
- **`NodeRenderer`** — callback protocol for custom tree node rendering.

## Components

Frozen state + pure render function. Pattern: `State + render_fn(state, ...) → Block`.

```python
from painted.views import SpinnerState, spinner, DOTS
from painted.views import ProgressState, progress_bar
from painted.views import ListState, list_view
from painted.views import TableState, Column, table
from painted.views import TextInputState, text_input
from painted.views import DataExplorerState, data_explorer
```

- **`spinner(state) → Block`** — animated spinner. Frames: `DOTS`, `LINE`, `BRAILLE`.
- **`progress_bar(state, width) → Block`** — horizontal progress bar. `ProgressState` holds its value to 0.0–1.0; NaN draws a bar of `?`.
- **`list_view(state, items, visible_height) → Block`** — scrollable list with selection. `items` are `Line`s, and a `Span`'s `ref` stays on the cells it draws, so `Surface.hit` finds it. Start from `ListState().with_count(len(items))`, move with `move_down()` / `move_up()` / `move_to(i)`, and follow the selection with `scroll_into_view(visible_height)`.
- **`table(state, columns, rows, visible_height) → Block`** — scrollable table with headers and selection. Cells and headers are `Line`s, and keep their refs the same way. For a *static* table, reach for `table_lens` instead.
- **`text_input(state, width) → Block`** — single-line input with cursor.
- **`data_explorer(state, width, height) → Block`** — interactive data browser. Dicts, dataclasses, lists, tuples and sets open, and every item is reachable. The tree is read once per `data`/`expanded` pair, not per frame; pass new data with `replace(state, data=...)`.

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

- **`Palette`** — 5 semantic Style roles (`success`, `warning`, `error`, `accent`, `muted`), plus a `series` categorical ramp (consumed by `flame_lens`).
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
