# Primitives Reference

Quick reference for painted primitives. See ARCHITECTURE.md for data flow and patterns.

---

## paint()

**`paint(subject, *, depth=1, file=None)`** — show any value. What it looks like comes from what it is: a dict is its fields, a list its items, several of one of your classes a table. To choose another arrangement, paint a picture.

```python
from painted import Chart, paint

paint({"status": "ok", "items": 42})   # its fields
paint(Chart([1, 2, 3]))                # a picture you chose
```

| Altitude | Verb | Surface |
|---|---|---|
| module | `paint(x)` | the terminal (one shot) |
| block | `block.paint(buffer)` | a `Buffer` (one frame) |
| picture | `picture.block(width, fidelity)` | data → a `Block` |
| atom | a `Block` paints | cells → a rectangle |

A script, a tool and a TUI draw the same picture; only what delivers it changes: `paint()` directly, `run_cli` over argv, `Surface` over keyboard events.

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

## Pictures

A picture is data and how it's arranged: `picture.block(width, fidelity) -> Block`. Without a width it's as wide as it needs to be. All are importable from `painted` and `painted.views`.

- **Table** — a row for each record (dataclass instances, NamedTuples, dicts, or lists of values named by `columns=`). `Column` sets a title, a width (`AUTO`, `Fill()`, a number), alignment and which end is cut; `more=` are fields from `-v` on. `.window(ListState, width, height)` is the part a cursor is at.
- **Tree** — things inside things, on branches: dicts, records, lists, sets, `(label, children)` tuples and objects with `.children`. A node left closed shows how many are inside; `node=` draws a node yourself.
- **Chart** — bars from zero on one scale for named numbers or `value=` a field of your records; a range and one line for a series. 80 columns without a width.
- **Flame** — parts of a whole, each as wide as its share; `height=` makes columns.
- **Picture** — subclass it for your own.

**`draw(value, width, fidelity)`** is the `Block` of any value, as `paint()` draws it.

```python
from painted.views import Chart, Flame, Table, Tree, draw

block = Table([{"name": "Alice", "age": 30}]).block(40)        # table
block = Tree({"src": {"main.py": None}}).block(40)             # tree
block = Chart({"cpu": 70, "mem": 50}).block(40)                # bars
block = Flame({"parse": 3, "render": {"diff": 5}}).block(80)   # flame graph
block = draw({"name": "Alice", "age": 30}, 40)                 # fields
```

**Sparklines** — stateless inline mini-charts, distinct from `Chart`:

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

**Connects to:** Produces Blocks. Source modules: `views/pictures/`, `views/components/_sparkline.py`, `views/components/_meter.py`.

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
