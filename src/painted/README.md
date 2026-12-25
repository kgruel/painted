# painted — API Guide

A semantic renderer for the terminal, built on cell buffers: declare what your output means, and rendering decisions derive from it. Start at Level 0. Only escalate when you hit a trigger.

**You are here** in the abstraction chain:

<!-- docgen:begin frag:abstraction-chain -->
```
atoms (data)  →  engine (runtime)  →  painted (surface)  →  apps (CLI)
Fact, Spec        Tick, Vertex         Block, Lens          loops/hlab/strange-loops
```

painted is a library of its own: `atoms`, `engine` and the apps (`loops`, `hlab`, `strange-loops`) live outside this repository. painted renders whatever comes out of them — it doesn't know about loops concepts, just declared meaning (roles, tags, severities), zoom levels, and terminal cells.
<!-- docgen:end -->

**Two concerns, one contract.** painted has a rendering library (Block, Style, compose, lenses, writer) and a CLI framework (run_cli, CliRunner, context detection, mode dispatch). The contract between them is `Block` — your lens produces Blocks, the framework delivers them. Levels 0-1 below are pure renderer. Level 2 is the CLI framework. Levels 3-4 are specialized delivery mechanisms.

---

## Level 0 — Explore data (Renderer)

**Trigger**: I have unfamiliar data and want a quick first look.

```python
from painted import Zoom, paint

data = {"status": "ok", "items": 42}
paint(data)                               # transcribes its declared shape
paint(data, zoom=Zoom.FULL)               # nested values in detail too
paint(data, zoom=Zoom.MINIMAL)            # one-liner
```

`paint()` transcribes what a value declares — dict → key/value, list → items, a
dataclass/Enum → its fields — recursively, and never invents a shape a value
didn't declare (a bare list is items, not a chart; that claim needs
`lens=chart_lens`). It's the recurring verb the whole stack renders through,
from this one-liner up to a full TUI — the same call, more fidelity at each
level. The right starting point 80% of the time.

**Don't reach for yet**: Block, join, border, run_cli.

---

## Level 1 — Compose layout (Renderer)

**Trigger**: I need custom layout — columns, borders, padding.

```python
from painted import Block, Style, join_horizontal, border, pad, print_block

left = Block.text("Name: Alice", Style(bold=True))
right = Block.text("Score: 98", Style(fg="green"))
row = join_horizontal(left, Block.text("  "), right)
print_block(border(pad(row, left=1, right=1)))
```

Key types:
- `Block` — immutable rectangle of cells. `Block.text()`, `Block.empty(w, h)`.
- `join_vertical`, `join_horizontal` — compose Blocks.
- `border`, `pad`, `truncate` — transform Blocks.
- `Style` — `fg`, `bg`, `bold`, `italic`, `underline`, `reverse`, `dim`. Composable.
- `Span` — text + style, width-aware. `Line` — tuple of Spans.

All immutable. All return new Blocks. Still just printing — no state, no framework.

**Don't reach for yet**: run_cli, Surface, Layer.

---

## Level 2 — CLI tool (Framework)

**Trigger**: I need `-v`/`-q`, `--json`, pipe detection, help text. This is where you cross from the rendering library into the CLI framework.

```python
import sys

from painted import Block, Fidelity
from painted.cli import run_cli

def renderer(data: dict, fidelity: Fidelity, width: int | None) -> Block:
    text = data["status"] if fidelity.depth < 2 else f"status: {data['status']}"
    return Block.text(text, width=width)

def fetch() -> dict:
    return {"status": "ok"}

run_cli(sys.argv[1:], renderer=renderer, fetch=fetch)
```

You provide `renderer(data, fidelity, width) → Block` — the renderer contract
(docs/RENDERER_CONTRACT_DESIGN.md): given only the fetched data, the compiled
disclosure spec, and the width offered at delivery time (`None` off a TTY —
natural sizing, never a fabricated column count) — and `fetch() → data`. The
framework handles zoom/format/mode automatically. Declaring neither `renderer=`
nor `render=` installs the framework's own transcription default, so
`run_cli(argv, fetch=fetch)` alone still renders something honest. The older
`render(ctx, data) → Block` shape (reading `ctx.width`/`ctx.zoom` off a full
`CliContext`) is still accepted as `render=` — a compatibility window, not a
capability tier: mode, TTY state, and lifecycle are host-selection material
that a semantic renderer never consumes (behavior that varies by destination
belongs in handlers and hosts, not the renderer). New code should reach for
`renderer=` first.

**The disclosure ladder** (`docs/FIDELITY_DESIGN.md`) — each rung additive; climbing never rewrites the rung below:

| Rung | You need | You write |
|------|----------|-----------|
| 0 | decent defaults | `paint(data)` — no fidelity at all |
| 1 | detail levels | `if fidelity.depth >= Zoom.DETAILED:` — `-q`/`-v`/`-vv` come free |
| 2 | a named facet | declare `tags=[Tag("thinking", "Show reasoning", implied_at=3)]`; gate with `fidelity.shows("thinking")` — the `--thinking` flag, its help entry, and the depth implication are generated |
| 3 | density control | pass `budgets=True`; read `fidelity.chars`/`fidelity.lines` — only now do `--max-chars`/`--max-lines` exist |
| 4 | structural disclosure | build a `Doc`; `doc_lens` applies the whole spec |

Depth is anonymous detail (the user's word is "verbose"); a tag is a named facet a user would ask for at low depth (`--thinking` at `-q`). `ctx.zoom` (on the legacy `render=` shape) is the rung-1 view of `ctx.fidelity` — not a compat shim, blessed permanently; under `renderer=` the same view is `fidelity.depth`. `depth_aliases={"brief": 0, "full": 3}` adds app-local depth spellings. The honesty rule: a flag exists only because a capability was declared, and a declared capability must change output.

The other two axes:
- **Format** (`--json`/`--plain`): ANSI (TTY default), PLAIN (pipe default), JSON
- **Mode** (`-i`/`--static`/`--live`): AUTO detects from TTY

Streaming: add `fetch_stream` for live updates. Mode flags follow the honesty rule too: `--live` exists only when `fetch_stream` is declared. `-i` is universal since 0.13 — without a stream, the **host rung** (`docs/HOST_RUNG_DESIGN.md`) mounts *any* renderer binding into an interactive alt-screen `Surface`, so `-i` always delivers on a TTY (falling back to LIVE off one). With a `fetch_stream`, `-i` is the live delivery, on the alt screen under `live_delivery="surface"`. A custom INTERACTIVE handler overrides all of it.

### Streaming

`fetch_stream` is an async generator. Each value it yields is the whole state and replaces
the last frame. Keep `fetch` beside it: it answers off a terminal and under `--static`,
`--plain`, `--json` or `-q`.

```python
import asyncio
import sys

from painted import Block, Fidelity
from painted.cli import run_cli

def progress(shipped: int, fidelity: Fidelity, width: int | None) -> Block:
    return Block.text(f"{shipped}/3 shipped", width=width)

def shipped_now() -> int:
    return 1

async def shipping():
    for shipped in range(1, 4):
        yield shipped
        await asyncio.sleep(0.5)

def ship(argv: list[str]) -> int:
    return run_cli(
        argv, renderer=progress, fetch=shipped_now, fetch_stream=shipping, prog="deploys ship"
    )

if __name__ == "__main__":
    sys.exit(ship(sys.argv[1:]))
```

At a terminal the line counts up and stays at `3/3 shipped`. Piped:

```console
$ python ship.py | cat          # fetch, once
1/3 shipped
$ python ship.py --live | cat   # the stream, printed where it ended
3/3 shipped
```

### Several commands

`run_app` picks the command from the first word and hands its handler the rest. Each
handler calls `run_cli` or does its own work, and returns the exit code. This goes on from
the sample above, in place of its last two lines.

```python
from painted.cli import AppCommand, run_app

def status(argv: list[str]) -> int:
    services = {"api": "ok", "worker": "down"}
    return run_cli(argv, fetch=lambda: services, prog="deploys status")

def check(argv: list[str]) -> int:
    return 3  # your own code, for a script to act on

COMMANDS = [
    AppCommand("status", "Show each service", status),
    AppCommand("ship", "Ship the release", ship),
    AppCommand("check", "Fail when a service is down", check),
]

def main(argv: list[str]) -> int:
    return run_app(argv, COMMANDS, prog="deploys")

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

```console
$ python deploys.py status
api:    ok
worker: down
$ python deploys.py shpi
Unknown command: shpi
Did you mean deploys ship?
```

With no arguments, or `-h`, it lists the commands. `deploys status -h` is `run_cli`'s own
help. A command that declares `add_args`, `tags` or `prompts` should give its `AppCommand`
the same ones, so the command list's help and `app_parser` (shell completion) know them.

### What it exits with

`run_cli` and `run_app` return the code and don't exit: pass it to `sys.exit`, or the
program ends with 0 after a failure. (A `[project.scripts]` entry point does that with
what `main` returns.)

| Code | When |
|------|------|
| 0 | It ran. Also help, `q` under `-i`, and Ctrl-C under a live stream |
| 1 | `fetch` or `fetch_stream` raised (under `--json` too); a prompt got no answer; `run_app` got an unknown command or option |
| 2 | The renderer raised; or a mistake in the arguments, which raises `SystemExit` rather than returning |
| 130 | Ctrl-C while `fetch` runs with no live stream: not caught, so Python prints its traceback |
| 141 | The reader of stdout stopped before the end (`\| head` on long output). Nothing more is printed |
| yours | What a `run_app` handler, or a `handlers=` one that returns an `int`, returns |

A state that says something is down is still 0. Errors go to stderr, except under a live
view at a terminal, where the error is the last frame.

### Testing it

Call `main` with stdout redirected. That is a pipe to painted: plain text, no width, no
animation unless you pass `--live`. pytest's `capsys` does the same, and keeps tree
branches and bars as they are: a `StringIO` names no encoding, so painted draws those in
ASCII. This goes on from the samples above.

```python
import json
from contextlib import redirect_stdout
from io import StringIO

from painted import Fidelity, print_block

def run(*argv: str) -> tuple[int, str]:
    out = StringIO()
    with redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()

assert run("status") == (0, "api:    ok\nworker: down\n")
assert run("ship") == (0, "1/3 shipped\n")
assert run("ship", "--live") == (0, "3/3 shipped\n")
assert json.loads(run("status", "--json")[1]) == {"api": "ok", "worker": "down"}
assert run("check") == (3, "")

try:
    run("status", "--nope")
except SystemExit as stop:  # a mistake in the arguments is raised, not returned
    assert stop.code == 2

# The renderer alone, at the width and depth you choose.
out = StringIO()
print_block(progress(2, Fidelity(depth=1), 20), out, use_ansi=False)
assert out.getvalue() == "2/3 shipped\n"
```

A tool with prompts should be tested with `--no-input`, so it never waits for a key.
A full-screen app is driven by `painted.tui.TestSurface`, which replays keys and keeps the
frames: see `tui/CLAUDE.md`, Testing.

**Don't reach for yet**: Surface, Layer, InPlaceRenderer (unless you need custom animation outside the CLI harness).

---

## Level 3 — Live animation (Delivery)

**Trigger**: I need progress updates without alt-screen, outside the CLI harness.

```python
from painted import InPlaceRenderer, Block, Style
import time

with InPlaceRenderer() as r:
    for i in range(100):
        r.render(Block.text(f"Progress: {i}%", Style()))
        time.sleep(0.05)
    r.finalize(Block.text("Done!", Style(fg="green")))
```

Cursor-controlled in-place rewriting. Note: `run_cli` with `fetch_stream` already does this — only use `InPlaceRenderer` directly for custom animation outside the CLI harness.

**Don't reach for yet**: Surface, Layer.

---

## Level 4 — Interactive TUI (Delivery)

**Trigger**: I need keyboard input, full-screen, modal dialogs.

**Most tools don't need this.** Exhaust levels 0–3 first.

See `tui/CLAUDE.md` for the interactive app subsystem.

---

## Key invariants

- **Frozen types**: all types are immutable. Create new instances, don't mutate.
<!-- docgen:begin frag:stability-tiers#summary -->
`painted.core` + `painted.views` + `painted.display` + `painted.publish` are the **semver-stable** library surface (removing or renaming an `__all__` name is semver-MAJOR, guarded by `tests/unit/test_public_api.py`); `painted.cli` + `painted.tui` are the **evolving** framework surface that may change across minor versions, and so may `painted.meaning` while it is new.
<!-- docgen:end -->
<!-- docgen:begin frag:width-contract#summary -->
width is a two-part contract: *width-aware* — wcwidth counts display columns, so a block's display width is not `len()`; and *honors-width* — a passed `width` is *exact*, clipping or padding by default (pass `wrap=Wrap.CHAR`/`Wrap.WORD` to reflow), omitted for natural sizing.
<!-- docgen:end -->
- **Style is composable**: `Style(fg="green", bold=True)`.
- **Zoom propagates**: render functions receive zoom level, bifurcate detail.
- **Format auto-detects**: TTY → ANSI, pipe → PLAIN.

## Diagnostics

Render the two surfaces every program already emits — log records and uncaught
tracebacks — instead of printing format strings. Both are opt-in and live at the
package root (not the CLI framework — a log handler and an excepthook aren't
argv-driven). See `docs/DIAGNOSTICS_DESIGN.md`.

```python
import logging, painted

logging.getLogger().addHandler(painted.PaintedHandler())  # records → styled Blocks
painted.install()                                          # uncaught tracebacks render too
```

- **`PaintedHandler`** — a `logging.Handler` that renders each record (timestamp,
  severity-styled level, logger, message, `extra` fields, `exc_info` traceback)
  disclosed by `zoom`. A renderer, not a formatter: `setFormatter` shapes the
  message string only; the structure stays painted's. Palette + color depth are
  snapshotted at construction, so worker-thread logs render identically. A log
  level is a *declared severity* — `DEFAULT_THRESHOLDS` maps `levelno` floors onto
  the closed `Severity` vocabulary; pass your own to change where lines fall.
- **`install()`** — routes `sys.excepthook` through `render_traceback`;
  `threads=True` also sets `threading.excepthook`. `KeyboardInterrupt` passes
  through untouched.
- **`render_traceback(exc, zoom, width, *, suppress=…)`** (from `painted.views`) —
  the underlying renderer, usable directly. An exception as a record tree: frames
  on a gutter rail, cause/context chains and groups as the tree. See the views
  guide.

## Data rendering

### Say what your data is

`painted.meaning` puts it on your own classes, once, and `paint()`, `table_lens`,
`tree_lens` and `data_explorer` read it from there.

```python
from dataclasses import dataclass
from datetime import timedelta

from painted import paint
from painted.meaning import Bytes, Words, bad, good, warn

class State(Words):
    ok = good
    degraded = warn
    down = bad

@dataclass
class Service:
    name: str
    state: State
    memory: Bytes
    latency: timedelta

paint(Service("billing", State.degraded, Bytes(1_900_000_000), timedelta(milliseconds=340)))
```

```console
name:    billing
state:   degraded
memory:  1.8G
latency: 340ms
```

- **`Words`**: the words a field can hold, each meant as `good`, `warn`, `bad`, `plain`,
  `loud` or `quiet`. The palette decides how that looks. It's a `StrEnum`, so
  `State.down == "down"` and `State("down")` finds it.
- **`Bytes`**, **`Count`**, **`Percent`**: amounts. `Bytes` counts in powers of 1024.
  `Percent` is a share, so `Percent(0.83)` is 83% and `Percent(83)` is 8300%. A `timedelta`
  needs no type of its own.
- **Records you load can hold plain values.** `Service(**row)` with `"degraded"` from JSON is
  fine: the dataclass says what it is, and the word is shown the way the data writes it. In
  code you write yourself, say `State.degraded` and `Bytes(n)`, as a type checker will want.
  A value the class has no reading for (`"exploded"`) is shown as it is, unstyled.
- **Only a dataclass says what its plain values are.** A dict or a NamedTuple shows what it
  holds, so give it `State.degraded`, not `"degraded"`. With `from __future__ import
  annotations`, a class made inside a function can't be read either: put it in the module.
- **Only the showing changes, and it rounds.** Two sizes can both read `954M`. At
  zoom 3, which is `-vv`, the whole amount is there too: `1.8G (1,900,000,000 bytes)`. `str()`,
  `--json`, arithmetic and your own callbacks see what you put in, never the rounded one.
- **`Vocabulary.of(State, ordered=True)`** gives the same words to whatever takes a vocabulary:
  `Thresholds`, `record_gutter`, `mark_style`. Those know a word by its own name, so look up
  `State(text)` where the text may say `not-ready` for `not_ready`.

`painted.meaning` loads no renderer, so a module of data classes can import it freely.

### Show it

Everything here lives in `painted.views`. Reach for it by the problem, not the
name — that is the order this list is in.

**I have data to show, and I know what it means** — a *lens*, `fn(data, zoom, width) → Block`:

```python
from painted.views import table_lens, tree_lens, chart_lens, flame_lens, shape_lens
```

| I have… | Use | Gives you |
|---|---|---|
| rows of records (dicts, dataclasses, NamedTuples) | **`table_lens`** | aligned columns derived from declared fields; int, float and `timedelta` columns right-align (excluding bool/Enum) |
| nested/hierarchical data | **`tree_lens`** | indented tree with branch glyphs, one level for each step of `zoom` and a count (`deploy [3]`) where it stops; `node_renderer` for custom node content |
| numbers to compare | **`chart_lens`** | sparkline at zoom 1–2, labeled horizontal bars from zoom 3 |
| proportions of a whole, nested | **`flame_lens`** | flame-graph segments |
| no idea yet — exploring | **`shape_lens`** | dispatch by shape. The *inference* lens: use it to explore, never as the spine |

`table_lens` accepts ordered `Sequence`s of those records, not bare records,
sets or generators. Wrap a single record in `[record]`. Unsupported rows and
multiline cells/headers (LF/CR) raise `ContractError`; nothing is silently flattened.
Other C0/C1 controls, including DEL, become one space each, matching transcription.
Enum names align left unless `columns=` explicitly overrides alignment.
Zero-visible-field records show counts at every zoom (`repr=False` remains
suppressed). `columns=` is a positional override with matching cardinality,
even at count zoom or on empty input. See the [views guide](views/README.md)
for the full boundary and `docs/PAINT_DESIGN.md` §3 for its contract.

**I have a stream of events, logs, or an audit trail** — the record layer:

```python
from painted.views import record_line, record_timeline, record_map, PayloadLens
```

- **`record_line(...)`** — one event as a line: a continuous gutter rail, zoom-aware
  timestamps, kind coloring, and continuation lines at DETAILED/FULL. Write a
  `PayloadLens` to interpret your domain's payload; `record_line` owns the structure.
  This is what to reach for *before* writing an ad-hoc log printer.
- **`record_timeline`** / **`record_map`** — many records as a time axis or a grid.
- Gutter and attention factories (`gutter_lifecycle`, `gutter_freshness`,
  `attention_staleness`, …) encode ONE dimension on the rail. Pick one.

**I need something that holds state across frames** — a *component*,
`render_fn(state, …) → Block` over frozen state you own:

```python
from painted.views import spinner, progress_bar, list_view, table, text_input, data_explorer
```

- **`table`** — the scrolling, selectable table. `table_lens` above is its lens rung:
  if you are rendering a *static* table, use the lens and skip the state setup.
- **`list_view`**, **`data_explorer`** — scrollable list / interactive data browser.
- **`spinner`**, **`progress_bar`** — animation over `InPlaceRenderer` (Level 3).
- **`text_input`** — single-line input with a cursor.

**Odds and ends**: `sparkline` / `sparkline_with_range` (inline mini-charts),
`callout` (severity-tagged message line), `render_big` / `BigTextFormat` (banner text).

Multi-command CLIs have their own front door — `run_app` / `AppCommand` (Level 2),
not `run_cli` per command.

See `views/CLAUDE.md` for the full contracts.

## Aesthetic customization

```python
from painted import use_palette, NORD_PALETTE, use_icons, ASCII_ICONS

use_palette(NORD_PALETTE)   # set globally
use_icons(ASCII_ICONS)      # set globally

with use_palette(NORD_PALETTE):  # or scoped override
    paint(data)
```

`Palette` — 5 semantic Style roles (success, warning, error, accent, muted), plus a `series` categorical ramp for visually separating N peers.
`IconSet` — named glyph slots (spinner, progress, tree, sparkline).
Both use ContextVar — scoped overrides via context manager.
`Capabilities` (`current_capabilities()`) is a sibling ambient channel for destination carriers — color/glyph/link — read by a renderer choosing between carriers (e.g. truecolor portrait vs. luminance glyph ramp), never for glyph fallback or color downsampling (those stay `IconSet`/`ColorDepth`'s job).

## Refs — denotation becomes a link

A **ref** is an opaque per-cell annotation: what a cell *refers to*, never how
it looks. Stamp it at construction (`Block.text("deploy ok", style,
ref="fact:01JQ8F")`); it survives every compose op and paint. Deliveries read
it: the TUI resolves clicks (`Surface.hit(x, y) → ref`), and a declared
`RefScheme` turns `scheme:value` refs into links — OSC 8 hyperlinks in ANSI,
`<a href>` in HTML:

```python
from painted import RefScheme, use_refs

use_refs(RefScheme("fact", lambda value: f"https://loops.dev/f/{value}"))
```

No declared scheme → refs stay inert in every delivery (painted never invents
URIs); scheme-less refs (`ref="sidebar"`) are the hit-testing idiom and stay
inert in link deliveries by design. See `docs/REFS_DESIGN.md`.

## Prompts — conversation as CLI grammar

`--force` and `Are you sure? [y/N]` are the same declaration at different
fidelities: one resolves from argv, one resolves interactively at a TTY.
Declare a prompt beside your tags and `run_cli` generates its flag, its
question at a terminal, and its `-h` entry.

```python
from painted.cli import Confirm, Danger, Select, run_cli

def fetch(ctx):
    scope = ctx.ask("scope")
    if scope == "all" and not ctx.ask("force"):
        return {"status": "nothing written"}
    return {"status": f"wrote {scope}"}

run_cli(
    sys.argv[1:], renderer=renderer, fetch=fetch,
    prompts=[
        Confirm("force", "Force overwrite?", danger=Danger.SOFT),
        Select("scope", "Which store?", values=("local", "config", "all"),
               default="local"),
    ],
)
```

- **`Confirm`/`Select`/`Input`** — three domain shapes over one `Prompt[T]`
  primitive: a yes/no, a choice over an enumerable domain (`values=` or a
  declared `Vocabulary`), and free text (`parse=` maps `str → T`;
  `completer=` is an argcomplete completer for its flag).
- **`ctx.ask(name)`** — the single door an answer comes through, memoized
  (fires at most once per run). One sentence: an `add_args` answer is in
  `ctx.args`; a Prompt's answer is behind `ctx.ask`.
- **`--no-input`** — one framework flag, disabling all interactivity: every
  prompt resolves as if stdin were not a terminal (flag, then declared
  `default=`, then an honest refusal naming the flag).
- **`danger=`** — an ordered ceremony tier: `NONE` (Enter accepts the
  default), `SOFT` (an explicit key, no Enter-default), `HARD`
  (`Confirm`-only; type the declared `challenge=` to proceed — anything
  else resolves `False`, fail-closed).

Resolution never hangs and never invents an answer: a script with no flag
and no default gets a `ContractError` naming the exact flag that would
resolve it, not a silent default or a stalled pipe. See
`docs/PROMPTS_DESIGN.md`.
