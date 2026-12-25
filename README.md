# painted

Tell painted what your data is, and it works out how to show it in a terminal: the
colors, the units, how much detail, plain text in a pipe, JSON, and the help. One
dependency.

## Say what your data is

Here's a deploy-status tool. It says that `degraded` is a warning, that memory is a size,
and how to fetch the services. It mentions no color, flag, pipe or terminal.

```python
import sys
from dataclasses import dataclass
from datetime import timedelta

from painted.cli import run_cli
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

def fetch() -> list[Service]:
    return [
        Service("api-gateway", State.ok, Bytes(512_000_000), timedelta(milliseconds=12)),
        Service("billing", State.degraded, Bytes(1_900_000_000), timedelta(milliseconds=340)),
    ]

run_cli(sys.argv[1:], fetch=fetch, prog="deploys", description="Deployment status")
```

That's the whole program, and everything below is its real output. In a terminal `ok` is
green and `degraded` is yellow:

```console
$ deploys
- name: api-gateway, state: ok, memory: 488M, latency: 12ms
- name: billing, state: degraded, memory: 1.8G, latency: 340ms
```

`-v` opens it up, and `-vv` leaves nothing out:

```console
$ deploys -vv
- name:    api-gateway
  state:   ok
  memory:  488M (512,000,000 bytes)
  latency: 12ms
- name:    billing
  state:   degraded
  memory:  1.8G (1,900,000,000 bytes)
  latency: 340ms
```

A pipe gets plain text, and another program can have JSON, where a size is still a number:

```console
$ deploys | grep degraded
- name: billing, state: degraded, memory: 1.8G, latency: 340ms
```

```console
$ deploys --json
[{"name": "api-gateway", "state": "ok", "memory": 512000000, ...
```

## Say what matters

When you want a say in the picture, write a function from your data to a `Block`. This one
makes a table, and calls latency something a reader asks for by name:

```python
from painted import Block, Fidelity
from painted.cli import Tag
from painted.views import table_lens

def renderer(services: list[Service], fidelity: Fidelity, width: int | None) -> Block:
    rows = [vars(service) for service in services]
    if not fidelity.shows("latency"):
        rows = [{k: v for k, v in row.items() if k != "latency"} for row in rows]
    return table_lens(rows, fidelity.depth, width)

run_cli(
    sys.argv[1:], fetch=fetch, renderer=renderer,
    prog="deploys", description="Deployment status",
    tags=[Tag("latency", "How long each takes to answer", implied_at=2)],
)
```

```console
$ deploys
name       │state   │memory
───────────┼────────┼──────
api-gateway│ok      │  488M
billing    │degraded│  1.8G
```

`--latency` exists because the tag was declared, and `-v` turns it on because you said it
belongs at that depth. The help has it too:

```console
$ deploys --latency
name       │state   │memory│latency
───────────┼────────┼──────┼───────
api-gateway│ok      │  488M│   12ms
billing    │degraded│  1.8G│  340ms
```

```console
$ deploys -h
deploys

Deployment status

Layers (named facets)
  --latency  How long each takes to answer

Zoom (what to show)
  -q, --quiet    Minimal output
  -v, --verbose  Detailed (-v) or full (-vv)

Mode (how to deliver)
  -i, --interactive  Full screen, to scroll through
  --static           Static output, no animation

Format (serialization)
  --json   JSON output
  --plain  Plain text, no ANSI codes
...
```

A flag exists only because you declared something, and what you declared has to change the
output. painted calls that the honesty rule. Shell completion reads the same declarations:
hand [argcomplete](https://github.com/kislyuk/argcomplete) the parser from `build_parser`
or `app_parser`.

## Look at a value

`paint()` is the same thing without a tool around it. It shows what a value already says it
is, and guesses nothing: a list is a list until you ask for `lens=chart_lens`.

```python
from painted import paint

paint({"cpu": 67, "mem": 82, "disk": 45})
paint(Service("billing", State.degraded, Bytes(1_900_000_000), timedelta(milliseconds=340)))
```

And to see painted itself at work:

```bash
painted tour          # an interactive walk through the parts
painted demos         # small programs to run and read
painted docs          # these documents, in the terminal
```

## Enter anywhere

Every entry point uses the same building blocks. Pick the rung that fits
your problem — each rung is additive, and climbing never rewrites the rung
below. (The invariant is *monotonic enhancement*: day-one code stays
load-bearing forever.)

### Print styled output

Replace `print()` one call at a time. Auto-detects TTY — no ANSI garbage in pipes.

```python
from painted import Block, Style, print_block

block = Block.text("deploy OK", Style(fg="green", bold=True))
print_block(block)
```

<!-- TODO: tapes/styled.gif — print vs print_block contrast -->

### Compose

Blocks are immutable rectangles. Compose them with functions — no widget tree, no DOM.

```python
from painted import border, join_vertical, pad, ROUNDED

header = Block.text(" api-gateway ", Style(bold=True, reverse=True))
status = join_vertical(
    Block.text("  replicas: 2/3 ready", Style(fg="yellow")),
    Block.text("  /health:  200  12ms", Style(fg="green")),
)
card = border(join_vertical(header, status), chars=ROUNDED)
print_block(card)
```

<!-- TODO: tapes/compose.gif — bordered card output -->

### CLI harness

One render function, delivered three ways. A pipe or a terminal gets the output
printed once; `-i` opens it full screen, where you can scroll it; with a
`fetch_stream=` (below), a terminal gets live updates.

```python
from painted import Block, Fidelity
from painted.cli import run_cli

def renderer(data: dict, fidelity: Fidelity, width: int | None) -> Block:
    text = data["status"]
    if fidelity.depth >= 2:
        text += f"  {data['replicas']} replicas"
    return Block.text(text, width=width)

def fetch() -> dict:
    return {"status": "ok", "replicas": 3}

run_cli(sys.argv[1:], renderer=renderer, fetch=fetch)
```

```bash
myapp              # auto-detect
myapp -q           # quiet (zoom 0)
myapp -v           # verbose (zoom 2)
myapp --json       # JSON output
myapp | grep ok    # plain text, no ANSI
```

<!-- TODO: tapes/zoom.gif — quiet/default/verbose spectrum -->

The flag surface grows only as you declare — the honesty rule again:

```python
run_cli(
    sys.argv[1:], renderer=renderer, fetch=fetch,
    tags=[Tag("thinking", "Show reasoning", implied_at=3)],  # generates --thinking
    depth_aliases={"brief": 0, "full": 3},                   # --brief / --full
    budgets=True,                                            # --max-chars / --max-lines
)
```

Gate content with `fidelity.shows("thinking")`; read `fidelity.chars`
for budgets. Add `fetch_stream=` for live updates (`--live` appears), and
`live_delivery="surface"` to upgrade sustained streams to an alt-screen
render loop (`-i` opens the same loop as `--live`). Each rung is additive —
climbing never rewrites the rung below. For multi-command apps, `run_app`
routes subcommands through the same harness. The full consumer guide lives in
[`src/painted/README.md`](src/painted/README.md).

### Full TUI

Alt screen, keyboard input, async render loop, diff-flush. Subclass `Surface`,
override `render()` and `on_key()`.

```python
import asyncio
from painted import Block, Style, border
from painted.tui import Surface

class MyApp(Surface):
    def render(self):
        block = Block.text("Hello!", Style(fg="green"))
        border(block, title="Demo").paint(self._buf)

    def on_key(self, key: str):
        if key == "q":
            self.quit()

asyncio.run(MyApp().run())
```

<!-- TODO: tapes/tui.gif — alt screen flash with navigation -->

## Install

```bash
pip install painted
```

One dependency: [wcwidth](https://pypi.org/project/wcwidth/) (wide character display width).

## API

Two stability tiers: `painted.core` + `painted.views` + `painted.display` +
`painted.publish` are semver-stable (removing or renaming a public name is a major version —
`show()`'s removal at 1.0 is that pre-declared event); `painted.cli` +
`painted.tui` are the evolving framework surface and may change across minor
versions — pre-1.0, pin accordingly. Names found only on the `painted` root
(`Fidelity`, `InPlaceRenderer`, the host viewport, diagnostics, capabilities)
have not been given a tier yet; `tests/unit/test_public_api.py` lists them.

### Primitives

| Export | Purpose |
|--------|---------|
| `Cell` / `Style` | Atomic display unit (char + style, frozen) |
| `Span` / `Line` | Styled text with display-width awareness |
| `Block` | Immutable rectangle of cells for composition |

### Composition

| Export | Purpose |
|--------|---------|
| `join_horizontal` / `join_vertical` | Combine Blocks |
| `pad` / `border` / `truncate` | Transform Blocks |
| `BorderChars` | ROUNDED, HEAVY, DOUBLE, LIGHT, ASCII presets |

### Display

| Export | Purpose |
|--------|---------|
| `paint(data)` | Zero-config display; transcribes any value onto the surface |
| `print_block(block)` | Print a Block to stdout (TTY-aware) |
| `run_cli(args, renderer=, fetch=, ...)` | CLI harness: zoom/mode/format, plus declared `tags=`, `depth_aliases=`, `budgets=`, `fetch_stream=`, `live_delivery=` |
| `run_app(argv, commands)` | Multi-command routing; each `AppCommand` handler calls `run_cli` |

### Views (`painted.views`)

| Export | Purpose |
|--------|---------|
| `shape_lens` | Auto-dispatch for exploration (numeric → chart, hierarchical → tree) |
| `tree_lens` / `chart_lens` | Explicit tree and chart strategies |
| `list_view` / `table` / `text_input` | Stateful interactive components |
| `spinner` / `progress_bar` / `sparkline` | Animation and data viz |

### TUI (`painted.tui`)

| Export | Purpose |
|--------|---------|
| `Surface` | Alt screen, keyboard, resize, diff-flush render loop |
| `Layer` | Modal stack: `Stay` / `Pop` / `Push` / `Quit` |
| `Buffer` / `BufferView` | 2D cell grid with region clipping |

### Aesthetic

| Export | Purpose |
|--------|---------|
| `Palette` | 5 semantic Style roles (success, warning, error, accent, muted) + a `series` categorical ramp |
| `IconSet` | Glyph vocabulary with ASCII fallback |

## License

MIT
