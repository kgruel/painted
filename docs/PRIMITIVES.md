# Primitives Reference

Quick reference for painted primitives. See ARCHITECTURE.md for data flow, DATA_PATTERNS.md for patterns.

---

## paint()

**`paint(subject, *, zoom=None, lens=None, file=None)`** — the single entry point. With no lens it transcribes what a value declares (dict → key/value, list → items, a dataclass/NamedTuple/Enum → its fields); a lens is taken only to *interpret* — arrangement that reinterprets the subject as something other than itself.

```python
from painted import paint

paint({"status": "ok", "items": 42})   # transcribes its declared shape
paint([1, 2, 3], lens=chart_lens)      # interpret as a chart (explicit)
```

`paint()` is not a one-off call — it's a recurring verb, the same shape at every altitude:

| Altitude | Verb | Surface |
|---|---|---|
| module | `paint(x)` | the terminal (one shot) |
| block | `block.paint(buffer)` | a `Buffer` (one frame) |
| arrangement | a lens paints | structure → a `Block` |
| atom | a `Block` paints | cells → a rectangle |

Script, tool, and TUI reuse the identical lens (`subject → Block`); only the deliverer around it changes — `paint()` direct, `run_cli` over argv, `Surface` over keyboard events. See `docs/PAINT_DESIGN.md` for the full design.

**Connects to:** `Block.paint(buffer, x, y)` below is the buffer altitude in this table. `paint()` itself lives in `painted.display`.

---

## Cell / Style

**Style** — Immutable text attributes (fg, bg, bold, italic, underline, reverse, dim).

```python
style = Style(fg="cyan", bold=True)
merged = base_style.merge(overlay_style)  # overlay wins non-None
```

**Cell** — One column: a character + style. Atomic unit. A wide character takes two cells,
its own and then its right half, `Cell("", style)`. A control character is a space, and
more than one character raises `ContractError`.

```python
cell = Cell("x", style)
# Cells are the leaf data; you rarely create them directly
```

**Connects to:** Buffer stores Cells. Block contains rows of Cells.

---

## Buffer / BufferView

**Buffer** — Mutable 2D grid of Cells with diff support.

| Method | Description |
|--------|-------------|
| `put(x, y, char, style)` | Set one character |
| `put_text(x, y, text, style)` | Write string |
| `fill(x, y, w, h, char, style)` | Fill rectangle |
| `region(x, y, w, h)` | Get clipped BufferView |
| `diff(other)` | List of CellWrites: what changed, and what a flag or an accent could be drawn over |
| `clone()` | Deep copy for diffing |

A buffer never holds half of a wide character. Where an edge cuts one, or something is
written over one half, what is left is a blank with the same style and ref.

```python
buf = Buffer(80, 24)
buf.put_text(0, 0, "Hello", Style(fg="green"))
changes = new_buf.diff(old_buf)  # not the whole screen
```

**BufferView** — Clipped, translated window into a Buffer. Same API as Buffer for put/put_text/fill.

```python
view = buf.region(10, 5, 40, 10)  # x=10, y=5, 40x10
view.put(0, 0, "X", style)        # writes to buf[10,5]
```

**Connects to:** Surface owns Buffer. Blocks paint to Buffer/BufferView. Layers receive BufferView.

---

## Block

**Block** — Immutable rectangle of Cells with known dimensions.

| Method | Description |
|--------|-------------|
| `Block.text(s, style, width=, wrap=, ref=)` | Create from string |
| `Block.empty(w, h, style=)` | Space-filled block |
| `paint(buffer, x, y)` | Transfer cells to buffer |
| `row(y)` | Access row by index |

```python
block = Block.text("Status: OK", Style(fg="green"), width=20)
block.paint(buf, 5, 3)
```

**Wrap modes:** `Wrap.NONE`, `Wrap.CHAR`, `Wrap.WORD`, `Wrap.ELLIPSIS`

**Width contract.**

<!-- docgen:begin frag:width-contract#full -->
width is a two-part contract, and the two guarantees are distinct and easy to conflate.

**Width-aware**: wcwidth measures display columns, so a block's display width is not
`len()`. What is measured, and what a cell holds, is a *character*: everything shown
together, such as a letter with its accents (`é`), a syllable with its vowel signs (`हि`) or
a flag. Each takes one column, or two if it is wide, as CJK and many emoji are. Some code
points are never shown, because terminals disagree about them: skin tones, the variation
selectors U+FE00–U+FE0F, the joiner inside emoji such as 👩‍💻 (its parts are shown side by side), and
the marks that reverse text.

**Honors width**: a passed `width` is *exact* — `block.width == width`. Shorter content is padded, too-wide content is clipped by default (it never overflows horizontally); pass `wrap=Wrap.CHAR`/`Wrap.WORD` to reflow into more rows instead. Omit `width` and the block sizes to its content (natural). Exactness is what lets composition carve up a width budget and trust the pieces tile with no gap or overflow, at any terminal size. `fit_to_width(block, width)` is the block-level realization: truncate if wide, pad if narrow, identity if exact — horizontal-only, so it clips rather than reflows.

Why *exact* is the only workable contract: width is an **input the block conforms to**, never an output read off after rendering. Under exactness, layout is arithmetic — a 124-column budget split 60+4+60 tiles cleanly at any terminal size, because each piece is trusted to be precisely its share; a "max-width" contract can't compose this way, since every join would have to re-measure and re-pad its inputs. And a cap never earned a place in the signature anyway — it dissolves: cap-at-*n* is `truncate(render(width=None), n)`, natural sizing composed with an explicit cut.
<!-- docgen:end -->

Concretely, a 124-column row carves as `60 + gutter + 60`, and the pieces tile with no gap or overflow.

**Connects to:** Composed via `join_horizontal`, `join_vertical`, `pad`, `border`, `truncate`, `fit_to_width`. Paints to Buffer/BufferView.

**Text that isn't a Block yet** is measured and cut the same way:

```python
from painted.core import display_width, truncate_ellipsis

display_width("日本")                       # 4, where len() is 2
truncate_ellipsis("billing-service", 8)    # "billing…"
```

---

## Span / Line

**Span** — Text run with single style. Immutable. `Span(text, style, ref=…)` puts the ref
on every cell it makes, through `to_block`, `wrap` and `paint`.

```python
span = Span("error", Style(fg="red", bold=True))
print(span.width)  # display width (wide-char aware)
```

**Line** — Sequence of Spans forming one line.

| Method | Description |
|--------|-------------|
| `Line.plain(text, style)` | Single-span line |
| `paint(view, x, y)` | Render to BufferView |
| `truncate(max_width)` | Return truncated Line |
| `to_block(width)` | Convert to Block |
| `wrap(width, wrap=)` | Reflow into a Block of rows |
| `width` | Display width |

```python
line = Line((Span("Name: "), Span("Alice", Style(bold=True))))
line.paint(view, 0, 0)
```

**Connects to:** Can convert to Block via `to_block()`. Paints directly to BufferView.

---

## Layer

**Layer** — Bundles state + handle + render for modal stacking.

```python
@dataclass(frozen=True, slots=True)
class Layer(Generic[S]):
    name: str
    state: S
    handle: Callable[[str, S, AppState], tuple[S, AppState, Action]]
    render: Callable[[S, AppState, BufferView], None]
```

**Actions:** `Stay()`, `Pop(result=)`, `Push(layer)`, `Quit()`

| Function | Description |
|----------|-------------|
| `process_key(key, state, get_layers, set_layers)` | Route key through stack |
| `render_layers(state, buf, get_layers)` | Render bottom-to-top |

```python
def handle(key, state, app):
    if key == "q":
        return state, app, Pop()
    return replace(state, query=state.query + key), app, Stay()

search_layer = Layer("search", SearchState(), handle, render)
```

**Connects to:** Surface uses process_key/render_layers. Layers contain their own state, receive app state.

---

## Focus

**Focus** — Two-tier focus state (navigation vs captured).

| Method | Description |
|--------|-------------|
| `focus(id)` | Move focus to id, release capture |
| `capture()` | Widget takes keyboard |
| `release()` | Return to navigation |
| `toggle_capture()` | Toggle capture state |

```python
focus = Focus(id="sidebar")
focus = focus.capture()      # sidebar has keyboard
focus = focus.focus("main")  # move to main, released
```

**Navigation functions:** `ring_next`, `ring_prev`, `linear_next`, `linear_prev`

```python
items = ("sidebar", "main", "footer")
next_id = ring_next(items, focus.id)  # wraps around
```

**Connects to:** Lives in app state. Checked by components to style/behavior.

---

## Search

**Search** — Filtered selection state: query + selected index.

| Method | Description |
|--------|-------------|
| `type(char)` | Append to query, reset selection |
| `backspace()` | Remove last char |
| `clear()` | Empty query |
| `select_next(count)` | Move selection down (wrapping) |
| `select_prev(count)` | Move selection up (wrapping) |
| `selected_item(matches)` | Get current selection |

```python
search = Search()
search = search.type("f").type("o")  # query="fo"
matches = filter_contains(items, search.query)
search = search.select_next(len(matches))
item = search.selected_item(matches)
```

**Filter functions:** `filter_contains`, `filter_prefix`, `filter_fuzzy`

**Connects to:** Used by search layers. Filter functions are standalone utilities.

---

## Lens Functions

Lenses are plain functions `(data, zoom, width) -> Block`. These data-arrangement lenses are importable from `painted.views`.

- **table_lens** — Static aligned columns from an ordered `Sequence` of dicts, dataclass instances or NamedTuples. Zoom `<=0` shows counts; positive zoom shows all declared columns. Ordinary int/float columns right-align; bool and Enum values do not. Refuses unsupported rows and LF/CR in cells or headers; other C0/C1 controls become spaces. `columns=` overrides positionally with matching cardinality, even for empty input. See the [views guide](../src/painted/views/README.md) and [consumer contract](PAINT_DESIGN.md#explicit-table-arrangement--consumer-contract-amendment-2026-09-26). Use `table()` for scrolling or selection.
- **shape_lens** — Auto-dispatches by data shape. Numeric sequences → chart_lens. Hierarchical dicts → tree_lens. Everything else uses built-in shape rendering (zoom 0: type/count, zoom 1: summary, zoom 2: full).
- **tree_lens** — Hierarchical data with branch characters. Dicts, dataclasses, lists, tuples and sets expand into child nodes, as do `(label, children)` tuples and objects with `.children`; a node the zoom leaves closed shows its child count.
- **chart_lens** — Numeric data. Zoom 0: count and range. Zoom 1: sparkline. Zoom 2: both, plus the labels of a dict. Zoom 3: one labeled bar per value, drawn from zero (negative values extend left of it). Values print without a unit; put one in the label. NaN and infinity show as a gap.
- **flame_lens** — Proportional width visualization. Nested dicts → flame graph rows.

```python
from painted.views import table_lens, shape_lens, tree_lens, chart_lens, flame_lens

block = table_lens([{"name": "Alice", "age": 30}], zoom=1, width=40)  # table
block = shape_lens({"name": "Alice", "age": 30}, zoom=1, width=40)  # keys
block = shape_lens([10, 20, 30], zoom=1, width=40)                  # sparkline
block = tree_lens({"src": {"main.py": None}}, zoom=2, width=40)     # tree
block = chart_lens({"cpu": 70, "mem": 50}, zoom=3, width=40)        # bars
block = flame_lens(profile_dict, zoom=2, width=80)                  # flame graph
```

**Sparklines** — stateless inline mini-charts, distinct from chart_lens:

```python
from painted.views import sparkline, sparkline_with_range

block = sparkline([12, 15, 23, 45, 67], width=20)
block = sparkline_with_range([12, 15, 23, 45, 67], width=20, min_val=0, max_val=100)
```

**Cost meter** — a one-row gauge of observed per-frame costs against a time budget
(sparkline + latest cost, role-colored by headroom). Returns `None` when there are
no observations: the live dress follows the data, so static output stays undressed.

```python
from painted.views import cost_meter

block = cost_meter(frame_ms, width=60, budget_ms=1000 / 30)
```

**Connects to:** Produces Blocks. Nested structures reduce zoom at each level. Source modules: `views/lens/chart.py`, `views/lens/flame.py`, `views/lens/shape.py`, `views/lens/tree.py`, `views/components/_sparkline.py`, `views/components/_meter.py`.

---

## Components

Stateful view elements, all importable from `painted.views`.

<!-- docgen:begin frag:frozen-state#full -->
All state types are frozen — immutable dataclasses. State is created through its
constructor and updated with `dataclasses.replace()`, which returns *new* state; it is
never mutated in place. Rendering is a pure function of that state —
`render_fn(state, ...) → Block`: same inputs, same output, no side effects.
<!-- docgen:end -->

| Import | State | Purpose |
|--------|-------|---------|
| `spinner, SpinnerState` | `SpinnerState(frame)` | Animated spinner |
| `progress_bar, ProgressState` | `ProgressState(value)`, held to 0.0–1.0 | Horizontal progress bar |
| `list_view, ListState` | `ListState(cursor, viewport)` — `.selected` property | Scrollable list with selection |
| `table, TableState, Column` | `TableState(cursor, viewport)` — `.selected_row` property | Scrollable table with headers |
| `text_input, TextInputState` | `TextInputState(text, cursor, scroll_offset)` | Single-line input with cursor |
| `data_explorer, DataExplorerState` | `DataExplorerState(...)` | Interactive data browser for nested structures |

```python
from painted.views import spinner, SpinnerState, DOTS
from painted.views import progress_bar, ProgressState
from painted.views import data_explorer, DataExplorerState

state = SpinnerState(frames=DOTS, frame=0)
block = spinner(state)

state = ProgressState(value=0.42)  # 0.0-1.0
block = progress_bar(state, width=40)
```

State is owned by the caller.

**Visual effects:**

```python
from painted.views import render_big, BigTextFormat

block = render_big("OK", Style(fg="green"))           # size=1: compact, packed at half density
block = render_big("DONE", format=BigTextFormat.OUTLINE)
```

Source modules: `views/components/`, `views/big_text.py`.

---

## Composition Functions

Not a primitive, but essential for combining Blocks.

| Function | Description |
|----------|-------------|
| `join_horizontal(*blocks, gap=, align=)` | Left-to-right |
| `join_vertical(*blocks, gap=, align=)` | Top-to-bottom |
| `join_responsive(*blocks, available_width, gap=)` | Horizontal if blocks fit in available_width, else vertical |
| `pad(block, left=, right=, top=, bottom=, style=)` | Add spacing |
| `border(block, chars=, style=, title=, title_style=)` | Wrap with border, `ROUNDED` by default |
| `truncate(block, width, ellipsis=)` | Clip with an ellipsis, in the style and with the ref of what it hides |
| `fit_to_width(block, width)` | Resize to exactly width (clip or pad) |
| `vslice(block, offset, height)` | Rows `offset` onward: build the whole block, then window it |
| `budget_fields(fields, width, *, min_field=, sep=)` | Fit ordered labelled fields into a width budget, shrink-then-drop → `BudgetFit(text, dropped)` |

```python
panel = border(pad(content, left=1, right=1), title="Info")
layout = join_horizontal(sidebar, main, gap=1)
```

**Align:** `Align.START`, `Align.CENTER`, `Align.END` — top or left, middle, bottom or right.

Each returns a new Block and keeps no layout: make blocks from state, compose them, then
`print_block` the result or `paint` it into a buffer.

All composition functions are importable directly from `painted`.
