# painted

Tell painted what your data is, and it works out how to show it in a terminal: a table or
a tree, the colors, the units, how much detail, plain text in a pipe, JSON, and the help.
One dependency.

## Say what your data is

Here's a deploy-status tool. It says that `degraded` is a warning, that memory is a size,
and how to fetch the services. It mentions no table, color, flag or pipe.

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

That's the whole program, and everything below is its real output. Several services are a
table. In a terminal `ok` is green and `degraded` is yellow:

```console
$ deploys
name       │state   │memory│latency
───────────┼────────┼──────┼───────
api-gateway│ok      │  488M│   12ms
billing    │degraded│  1.8G│  340ms
```

`-vv` leaves nothing out:

```console
$ deploys -vv
name       │state   │                    memory│latency
───────────┼────────┼──────────────────────────┼───────
api-gateway│ok      │  488M (512,000,000 bytes)│   12ms
billing    │degraded│1.8G (1,900,000,000 bytes)│  340ms
```

A pipe gets plain text, and another program can have JSON, where a size is still a number:

```console
$ deploys | grep degraded
billing    │degraded│  1.8G│  340ms
```

```console
$ deploys --json
[{"name": "api-gateway", "state": "ok", "memory": 512000000, ...
```

## Make the picture yourself

A `Table` is something you can make too, from your own classes or from plain dicts. This one
leaves latency for whoever asks for more:

```python
from painted import Table

def overview(services: list[Service]) -> Table:
    return Table(services, more=["latency"])

run_cli(sys.argv[1:], fetch=fetch, picture=overview, prog="deploys")
```

```console
$ deploys
name       │state   │memory
───────────┼────────┼──────
api-gateway│ok      │  488M
billing    │degraded│  1.8G
```

```console
$ deploys -v
name       │state   │memory│latency
───────────┼────────┼──────┼───────
api-gateway│ok      │  488M│   12ms
billing    │degraded│  1.8G│  340ms
```

`Tree` is for things inside things, and `Chart` compares one number. They read your values
the same way, so a size is a size in all of them:

```python
from painted import Chart, Tree, paint

paint(Chart(fetch(), "memory"))
paint(Tree({"eu": {"api-gateway": State.ok}, "us": {"billing": State.degraded}}))
```

`paint()` shows anything, and it's how you look at a value without making a tool:
`paint(fetch())` is the table above.

## Draw what painted doesn't have

Under every picture is a `Block`, a rectangle of styled text. You put blocks together with
functions, and a picture gives you its block. `draw()` gives you the block of any value, so
your own drawing has the same words, units and colors:

```python
from painted import Block, Style, border, draw, join_horizontal, join_vertical, print_block

def card(service: Service) -> Block:
    title = Block.text(f"{service.name}  ", Style(bold=True))
    return border(join_vertical(
        join_horizontal(title, draw(service.state)),
        join_horizontal(draw(service.memory), Block.text(" of memory")),
    ))

billing = fetch()[1]
print_block(join_horizontal(card(billing), Table(fetch(), columns=["name", "state"]).block(), gap=2))
```

```text
╭─────────────────╮  name       │state   
│billing  degraded│  ───────────┼────────
│1.8G of memory   │  api-gateway│ok      
╰─────────────────╯  billing    │degraded
```

`picture=` takes a function that returns a `Block` as well.

## Show it anywhere

What you've made stays the same. What changes is where it's shown:

| | |
|---|---|
| `paint(services)` | once, in a script |
| `run_cli(argv, fetch=…)` | a command: `-q`, `-v`, `-vv`, `--json`, `-h`, and plain text in a pipe |
| the same, with `-i` | full screen: move through the rows, and Enter opens one |
| the same, with `fetch_stream=` | live, redrawn in place |
| `run_app(argv, commands)` | several commands under one name |
| `Surface` | an app of your own with keys, layers and focus, drawing the same blocks |

The [guide](src/painted/README.md) has each of them, with how to test a tool and what it
exits with. And to see painted at work:

```bash
painted tour          # an interactive walk through the parts
painted demos         # small programs to run and read
painted docs          # these documents, in the terminal
```

## Install

```bash
pip install painted
```

One dependency: [wcwidth](https://pypi.org/project/wcwidth/) (wide character display width).

## API

Before 1.0 a minor version can still remove a name, and the changelog says what to write
instead, so pin the minor version. From 1.0 there are two stability tiers: `painted.core` +
`painted.views` + `painted.display` + `painted.publish` are semver-stable (removing or renaming
a public name is a major version), and `painted.cli` + `painted.tui` are the evolving framework
surface, which may change across minor versions. Names found only on the `painted` root
(`Fidelity`, `InPlaceRenderer`, the host viewport, diagnostics, capabilities)
have not been given a tier yet; `tests/unit/test_public_api.py` lists them.

### Data and pictures

| Export | Purpose |
|--------|---------|
| `Words`, `Bytes`, `Count`, `Percent` (`painted.meaning`) | What a value is, said on your own classes |
| `Table` / `Column` | A row for each of several things |
| `Tree` | Things inside things |
| `Chart` | Numbers to compare, or a series |
| `Flame` | Parts of a whole |
| `Picture` | What those are, to make your own |
| `draw(value, width, fidelity)` | The `Block` of any value or picture |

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
| `paint(value)` | Show any value or picture |
| `print_block(block)` | Print a Block to stdout (TTY-aware) |
| `run_cli(args, fetch=, picture=, ...)` | A command: depth, live, full screen, JSON and help, plus declared `tags=`, `depth_aliases=`, `budgets=`, `fetch_stream=`, `live_delivery=` |
| `run_app(argv, commands)` | Multi-command routing; each `AppCommand` handler calls `run_cli` |

### Views (`painted.views`)

| Export | Purpose |
|--------|---------|
| `list_view` / `text_input` | Components with a state you keep |
| `record_line` / `record_timeline` | Log records and events |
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
