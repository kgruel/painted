# painted Architecture

Data-flow reference for painted — a semantic renderer for the terminal, built on cell buffers.

Subordinate to [RENDER_MODEL.md](RENDER_MODEL.md), the ratified conceptual
model (the semantic-renderer ladder, the dual allocation contract, the eight
laws). This page describes implementation structure and data flow; where
vocabulary differs, the model's glossary governs.

## The Stack

```
┌─────────────────────────────────────────────────────────────┐
│  Terminal                                                   │
│  ANSI escape sequences in, keyboard bytes out               │
├─────────────────────────────────────────────────────────────┤
│  Writer                                                     │
│  Translates Cell changes → ANSI sequences                   │
│  Detects terminal size, controls mouse mode                 │
├─────────────────────────────────────────────────────────────┤
│  Buffer (diff engine)                                       │
│  2D grid of Cells                                           │
│  Compares current vs previous, emits only changes           │
├─────────────────────────────────────────────────────────────┤
│  Block / Compose                                            │
│  Immutable rectangles of Cells                              │
│  join_vertical, join_horizontal, pad, border, truncate      │
├─────────────────────────────────────────────────────────────┤
│  Span / Line                                                │
│  Styled text primitives                                     │
│  Span: text + style, Line: sequence of Spans                │
├─────────────────────────────────────────────────────────────┤
│  Cell / Style                                               │
│  Atomic unit: one character + one style                     │
└─────────────────────────────────────────────────────────────┘
```

## Data Flow

### Render Path (State → Terminal)

```
AppState
    │
    ▼
render(state) ─────────────► Blocks
    │                           │
    │                           ▼
    │                      compose (join, pad, border)
    │                           │
    │                           ▼
    │                      Block.paint(buffer, x, y)
    │                           │
    ▼                           ▼
Buffer (current)           Cells written to grid
    │
    ▼
diff(previous, current)
    │
    ▼
Writer.write_frame(writes) ────► ANSI sequences
    │
    ▼
Terminal
```

### Input Path (Terminal → State)

```
Terminal
    │
    ▼
KeyboardInput.get_input() ─► key: str (or MouseEvent → on_mouse)
    │
    ▼
Surface.on_key(key)
    │
    ▼
process_key(key, state, ...) ─► Layer stack routing
    │                              │
    │                              ▼
    │                         top_layer.handle(key, layer_state, app_state)
    │                              │
    │                              ▼
    │                         (new_layer_state, new_app_state, action)
    │                              │
    ▼                              ▼
new AppState ◄──────────────── apply action (Stay/Pop/Push/Quit)
```

## Design Principles

**Capabilities resolve at boundaries, not in pipelines.** Views express
rendering intent via Style objects. The terminal boundary (Writer) resolves
intent against detected capability — automatically downgrading colors when
terminal color depth is limited. Don't thread detection results through
intermediate layers.

The two delivery axes:

| Axis | Mechanism | Examples | Why |
|------|-----------|----------|-----|
| Layout parameter | Explicit function arg | width, zoom | Parent allocates to children; varies per call site |
| Ambient default | ContextVar + kwarg | Palette, IconSet | Set per frame; consistent unless overridden |
| Terminal capability | Boundary resolution | Color depth | Writer resolves at output; views never branch on it |

## Layer Stack

Layers handle input routing and render ordering for modal UI.

```
┌─────────────────────┐
│   Help Layer        │  ← top: handles input first, renders last (on top)
│   state: ()         │
├─────────────────────┤
│   Search Layer      │
│   state: SearchState│
├─────────────────────┤
│   Nav Layer         │  ← base: handles if above pass, renders first
│   state: ()         │
└─────────────────────┘
```

**Input:** Top-down. Top layer handles. Returns action (Stay/Pop/Push).

**Render:** Bottom-up. Base renders, then overlays paint on top.

**Lifecycle:**
- Push: create layer with initial state, add to stack
- Stay: layer continues, state may change
- Pop: remove from stack, optionally return result

## App Loop

```python
class Surface:
    async def run(self):
        # Take the alternate screen (given back however run() ends),
        # size the buffers, call layout(width, height)

        while self._running:
            if self._resized:
                self._on_resize()                     # new buffers, layout()

            while (inp := self._keyboard.get_input()) is not None:
                ...                                   # on_key(inp) or on_mouse(inp)

            self.update()                             # animations, timers

            if self._dirty:
                self.render()                         # state → buffer
                self._flush()                         # diff → Writer.write_frame

            await asyncio.sleep(...)                  # to the frame cap
```

## Component Pattern

All stateful elements follow one pattern:

<!-- docgen:begin frag:frozen-state#full -->
All state types are frozen — immutable dataclasses. State is created through its
constructor and updated with `dataclasses.replace()`, which returns *new* state; it is
never mutated in place. Rendering is a pure function of that state —
`render_fn(state, ...) → Block`: same inputs, same output, no side effects.
<!-- docgen:end -->

```python
# 1. State: frozen dataclass
@dataclass(frozen=True, slots=True)
class FooState:
    field: type = default

# 2. Update: pure function, returns new state
def update(state: FooState, input: T) -> FooState:
    return replace(state, field=new_value)

# 3. Render: pure function, state → Block
def render(state: FooState, context: ...) -> Block:
    return Block.text(...)
```

In the primitives too, what can be worked out is a property (`Span.width`), never a stored
field, and values are combined by functions, not methods.

**The app owns all state.** Components and layers provide functions; the app holds the
instances in one frozen value (its own fields, each component's state, the layer stack), so
the whole of it can be read and printed.

**A new state type, or a field?** A type when the data is created and discarded on its own,
or there can be more than one (`Search`: a query and a selection). A field when it lives
exactly as long as its parent (`show_help: bool`).

## Layer Pattern

Layers extend the component pattern with stack participation:

```python
@dataclass(frozen=True, slots=True)
class Layer(Generic[S]):
    name: str
    state: S
    handle: Callable[[str, S, AppState], tuple[S, AppState, Action]]
    render: Callable[[S, AppState, BufferView], None]

# Actions
Stay()              # remain active
Pop()               # remove from stack
Pop(result=value)   # remove and return result
Push(layer)         # add new layer on top
Quit()              # end the app
```

A layer that has an answer either writes it into the app state and returns `Pop()`, or
returns `Pop(result=...)`. The first is simpler when the layer knows what the answer is
for; the second keeps it reusable.

```python
def handle(key, state, app):
    if key == "enter":
        return state, app, Pop(result=state.selected)
    return state, app, Stay()
```

## Module Map

Every module of `src/painted` but the `__init__.py` files, by path. A test in tier 0
(`test_module_map_lists_every_module`) fails when one is missing or a listed one is gone.

A module imports only its own layer and those before it: **core** (`core/`, and
`icon_set`, `meaning`, `palette`, `refs` at the root), **library** (`views/` and the rest of
the root), **tui** (`tui/`, `focus`, `search`), **cli** (`cli/`), **app** (painted's own
command, docs and demo launcher). Enforced by `test_layers_import_only_downward`; the
exact lists are `_LAYERS` in `tests/unit/test_architecture_rules.py`.

### core/

| Module | Holds |
|--------|-------|
| `core/cell.py` | `Style`, `Cell`, `EMPTY_CELL` |
| `core/span.py` | `Span`, `Line` |
| `core/block.py` | `Block`, `Wrap` |
| `core/compose.py` | `join_horizontal`, `join_vertical`, `join_responsive`, `pad`, `border`, `rule`, `truncate`, `fit_to_width`, `vslice`, `budget_fields`, `Align` |
| `core/buffer.py` | `Buffer`, `BufferView`, `CellWrite`: the grid and its diff |
| `core/writer.py` | `Writer`, `ColorDepth`, `print_block`: cells to ANSI |
| `core/html.py` | `render_html`: a Block to HTML |
| `core/doc.py` | The document tree (`Doc`, `Section`, `Def`, …) and `doc_lens`, which lays it out |
| `core/borders.py` | `BorderChars`, the presets, `use_borders` |
| `core/fidelity.py` | `Fidelity`, what to show: the vocabulary the renderer and the CLI share. The flags that compile into it are in `cli/` |
| `core/zoom.py` | `Zoom` |
| `core/renderer.py` | The `Renderer` and `HeightRenderer` types |
| `core/errors.py` | `PaintedError` and its kinds (`ERRORS_DESIGN.md`) |
| `core/_text_width.py` | Text measured in columns: clusters, `display_width`, the cuts |
| `core/_row_ops.py` | Rows of cells: built from text, cut, checked |
| `core/_color.py` | Color conversion |
| `core/_names.py` | The shape of a declared name (kebab-case) |
| `core/_normalize.py` | Container fields of frozen values made immutable |

### Package root

| Module | Holds |
|--------|-------|
| `meaning.py` | `Words` and senses, `Bytes`, `Count`, `Percent`, and how each reads. Imports only `core/errors.py`, so an app's data classes load no renderer; the pictures and `vocabulary.py` read it |
| `vocabulary.py` | `Role`, `Vocabulary`, `Thresholds`, `mark_style`: meaning to colour. Imports no CLI and makes no flags |
| `palette.py` | `Palette` (five roles and the `series` ramp) and the presets |
| `icon_set.py` | `IconSet`, the glyphs, and the ASCII set |
| `theme.py` | `Theme`: palette, icons and borders together |
| `capabilities.py` | `Capabilities`: which colour, glyph and link carriers a destination takes (`RENDERER_CONTRACT_DESIGN.md` §9) |
| `refs.py` | `RefScheme`, `use_refs`, `resolve_ref`: a ref to a link |
| `display.py` | `paint`, and the deprecated `show` |
| `publish.py` | `to_html`: a document tree to semantic HTML |
| `inplace.py` | `InPlaceRenderer`: repainting in the scrollback |
| `host.py` | The interactive rung where painted owns the viewport: `ViewportAdapter`, frames, hit testing, the host events (`HOST_RUNG_DESIGN.md` §6–7) and `HostViewport`, which both interactive surfaces use. It knows nothing of `tui/`, so `cli/` reaches it without a private import; it imports `views` |
| `viewport.py` | `Viewport`: scroll position |
| `cursor.py` | `Cursor`, `CursorMode`: a bounded index |
| `focus.py` | `Focus` and ring or linear movement |
| `search.py` | `Search` and the filters |
| `keyboard.py` | `KeyboardInput`, `read_key`, `cbreak_supported`: the one place keys are read. `tui/` re-exports it |
| `mouse.py` | `MouseEvent` and SGR mouse parsing. `tui/` re-exports it |
| `diagnostics.py` | `PaintedHandler`, `install`: logging and uncaught tracebacks as renders; imports `views` |
| `_terminal.py` | `Hold`: one change to the terminal and its way back, through exceptions, kills and Ctrl-Z. **Every module that changes a terminal mode uses it** (`specs/terminal.spock`) |
| `_sparkline_core.py` | The sparkline drawing shared by `views/` |
| `_timer.py` | `FrameTimer`: time per phase of a render loop |
| `__main__.py` | The `painted` command |
| `_demo_cli.py` | `painted demos`: listing and running them |
| `_demo_discovery.py` | Finding demo files and reading their docstrings |
| `_docs_cli.py` | `painted docs` |
| `_doc_pages.py` | The pages `painted docs` and the site show |

### views/

| Module | Holds |
|--------|-------|
| `views/pictures/_picture.py` | `Picture`: data, and how it is arranged |
| `views/pictures/table.py` | `Table`, `Column`, `AUTO`, `Fill` |
| `views/pictures/tree.py` | `Tree` |
| `views/pictures/chart.py` | `Chart` |
| `views/pictures/flame.py` | `Flame` |
| `views/pictures/_default.py` | `draw`, and the picture a value gets when nobody chose one (`paint`, `run_cli`) |
| `views/pictures/_records.py` | What fields a value declares and how it is written, shared by the pictures |
| `views/record.py` | `record_line`, `record_timeline`, `record_map`, `PayloadLens`, gutters |
| `views/big_text.py` | `render_big`, `BigTextFormat` |
| `views/_traceback.py` | `render_traceback` |
| `views/_profile.py` | `profile`, `parse_collapsed`: input for `Flame` |
| `views/_frame.py` | `evidence_row`, `assemble_frame`: the row that says more is scrolled off |
| `views/components/_list_view.py` | `ListState`, `list_view` |
| `views/components/_text_input.py` | `TextInputState`, `text_input` |
| `views/components/_data_explorer.py` | `DataExplorerState`, `data_explorer` |
| `views/components/_spinner.py` | `SpinnerState`, `spinner` |
| `views/components/progress.py` | `ProgressState`, `progress_bar` |
| `views/components/_sparkline.py` | `sparkline`, `sparkline_with_range` |
| `views/components/_meter.py` | `cost_meter` |
| `views/components/_callout.py` | `callout`, `Severity` |
| `views/components/_line_ellipsis.py` | `ellipsize_line`: the mark on a cut row |

### tui/

| Module | Holds |
|--------|-------|
| `tui/surface.py` | `Surface`, the app loop, and `HostSurface` |
| `tui/layer.py` | `Layer`, its actions, `process_key`, `render_layers` |
| `tui/region.py` | `Region`: a named rectangle of the buffer |
| `tui/testing.py` | `TestSurface`, `CapturedFrame` |

### cli/

| Module | Holds |
|--------|-------|
| `cli/runner.py` | `CliRunner`, `run_cli`: parse, compile fidelity, dispatch by mode |
| `cli/types.py` | `Tag`, `OutputMode`, `Format`, `CliContext`, the parser, context detection |
| `cli/app_runner.py` | `AppCommand`, `run_app`, `app_parser` |
| `cli/help.py` | `HelpArg`, `help_doc`: help as a document |
| `cli/prompts.py` | `Prompt`, `Confirm`, `Select`, `Input`, `PromptSession`, behind `ctx.ask` |
| `cli/_prompt_line.py` | The cooked-mode prompt |
| `cli/_prompt_cell.py` | The raw-mode prompt, over `ListState` and `TextInputState`; imported lazily |
| `cli/stream_surface.py` | `StreamSurface`: a stream, or the host rung, on the alternate screen |
| `cli/live_meter.py` | `LiveMeter`: what a live frame costs |
| `cli/_closed_pipe.py` | Ending quietly with 141 when stdout's reader is gone |

## Quick Reference

| Primitive | Purpose | Pattern |
|-----------|---------|---------|
| Cell/Style | Atomic styled character | Immutable value |
| Span/Line | Styled text | Immutable value |
| Block | Rectangle of cells | Immutable, composable |
| Buffer | 2D canvas + diff | Mutable (paint target) |
| BufferView | Clipped region | Mutable (delegates to Buffer) |
| Component | Stateful widget | State dataclass + pure functions |
| Layer | Modal input scope | State + handle + render + stack |
| Surface | Main loop | Owns state, orchestrates flow |
