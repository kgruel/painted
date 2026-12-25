---
title: What your data is, and lenses
summary: Say what your values are once, then choose how to arrange them.
slug: data-and-lenses
order: 1
source: docs/guides/03-data-and-lenses.md
prerequisite:
  label: Start with paint()
  href: /learn/paint/
altitudes:
  - paint
  - lens
relatedDemos:
  - patterns/rendering
  - patterns/table
  - examples/lenses
---

Two things decide what you see. The types of your values say how each one reads. A lens
says how they are arranged.

The samples go top to bottom as one program. The output shown is the plain text, 80 columns
wide; at a terminal the words are in colour too.

## Say what a value is

`painted.meaning` goes on your own dataclasses:

```python
from dataclasses import dataclass
from datetime import timedelta

from painted import paint
from painted.meaning import Bytes, Count, Percent, Words, bad, good, warn

class State(Words):
    ok = good
    degraded = warn
    down = bad

@dataclass
class Service:
    name: str
    state: State
    memory: Bytes
    requests: Count
    cpu: Percent
    latency: timedelta

billing = Service(
    "billing", State.degraded, Bytes(1_900_000_000), Count(48_210), Percent(0.83),
    timedelta(milliseconds=340),
)
search = Service(
    "search", State.ok, Bytes(512 * 1024**2), Count(1_200_345), Percent(0.004),
    timedelta(seconds=72),
)

paint(billing)
```

```console
name:     billing
state:    degraded
memory:   1.8G
requests: 48,210
cpu:      83%
latency:  340ms
```

| Type | Is | Reads as |
|------|----|----------|
| `Words` | the words a field can hold | the word, styled by its sense |
| `Bytes` | an `int` of bytes | `1.8G`, in powers of 1024 |
| `Count` | an `int` that counts something | `48,210`. A port or a year stays an `int` |
| `Percent` | a `float` share, where 1.0 is all of it | `83%`, and `<1%` rather than `0%` |
| `timedelta` | a length of time, from the standard library | `340ms`, `1m 12s`, `2d 3h` |

Each word of a `Words` class has a sense, and the palette decides how a sense looks:

| Sense | Looks like |
|-------|------------|
| `good`, `warn`, `bad` | success, warning, error |
| `loud` | bold |
| `quiet` | muted |
| `plain` | ordinary text |

`Words` is a `StrEnum`: `State.down == "down"`, and `State("down")` finds it. Only the
showing changes. Arithmetic, `str()` and `--json` see the value you put in.

A dataclass says what its fields are, so records you load can hold plain values:
`Service(**row)` with `"degraded"` and `1900000000` reads the same as above. A dict says
nothing of the kind: give it `State.degraded` and `Bytes(n)`.

## What `-q`, `-v` and `-vv` show

Under `run_cli` with no renderer of your own, each `-v` opens one more level:

```python
import sys

from painted.cli import run_cli

services = [billing, search]

run_cli(sys.argv[1:], fetch=lambda: services)
```

```console
$ deploys
- name: billing, state: degraded, memory: 1.8G, requests: 48,210, cpu: 83%, latency: 340ms
- name: search, state: ok, memory: 512M, requests: 1,200,345, cpu: <1%, latency: 1m 12s
$ deploys -q
list[2]
$ deploys -v
- name:     billing
  state:    degraded
  memory:   1.8G
  requests: 48,210
  cpu:      83%
  latency:  340ms
- name:     search
  state:    ok
  memory:   512M
  requests: 1,200,345
  cpu:      <1%
  latency:  1m 12s
$ deploys -vv
- name:     billing
  state:    degraded
  memory:   1.8G (1,900,000,000 bytes)
  requests: 48,210
  cpu:      83%
  latency:  340ms
- name:     search
  state:    ok
  memory:   512M
  requests: 1,200,345
  cpu:      <1% (0.4%)
  latency:  1m 12s
```

`-q` is one row: how many there are in a collection, and anything else itself. `-vv` also
gives the whole amount wherever the short form rounded it. With your own renderer, the
flags mean what it does with `fidelity.depth` (0 for `-q`, 1, then 2 and 3).

`paint(value)` is the same view at `zoom=2`, which `run_cli` shows with no flag.

## Choose a lens

With no lens, painted writes out the shape your value declares and arranges nothing else:
a list of numbers stays a list. A lens is how you ask for an arrangement.

| You have | Use |
|----------|-----|
| records with the same fields | `table_lens` |
| things inside things | `tree_lens` |
| numbers to compare | `chart_lens` |
| something you don't know yet | `shape_lens` |

Each is `lens(data, zoom, width) → Block`. Hand it to `paint()`, or call it from your
renderer. `tree_lens` and `chart_lens` need a real width, so a renderer passes
`width or 80`: off a terminal `width` is `None`.

### `table_lens`: records

```python
from painted.views import table_lens

paint(services, lens=table_lens)
```

```console
name   │state   │memory│ requests│cpu│latency
───────┼────────┼──────┼─────────┼───┼───────
billing│degraded│  1.8G│   48,210│83%│  340ms
search │ok      │  512M│1,200,345│<1%│ 1m 12s
```

The columns are the fields, and amounts align right. At zoom 0 it is only the count,
`2 rows x 6 columns`; from 1 up it is the whole table. It takes a sequence, so one record
goes in a list.

### `tree_lens`: nesting

```python
from painted.views import tree_lens

deploy = {
    "api": {"replicas": 3, "regions": {"eu": State.ok, "us": State.down}},
    "worker": {"replicas": 1},
}

paint(deploy, lens=tree_lens, zoom=2)
```

```console
root
├─ api
│  ├─ replicas: 3
│  └─ regions [2]
└─ worker
   └─ replicas: 1
```

Each step of zoom opens one level, and a closed node says how many are inside. `zoom=3`
opens `regions` to `eu: ok` and `us: down`.

### `chart_lens`: numbers

```python
from painted.views import chart_lens

cpu = {"api": 61, "billing": 83, "search": 12, "web": 35}

paint(cpu, lens=chart_lens, zoom=1)
paint(cpu, lens=chart_lens, zoom=3)
```

```console
▅█▁▃
api     █████████████████████████████████████████████████░░░░░░░░░░░░░░░░░    61
billing ██████████████████████████████████████████████████████████████████    83
search  ██████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░    12
web     ████████████████████████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░    35
```

| Zoom | Shows |
|------|-------|
| 0 | count and range |
| 1 | a sparkline |
| 2 | both, and the labels |
| 3 | a labelled bar for each value |

A renderer that passes `fidelity.depth` shows the sparkline by default and the bars only
under `-vv`. Pass your own zoom if the bars are the point.

### `shape_lens`: a first look

```python
from painted.views import shape_lens

paint([12, 15, 23, 45, 67, 30], lens=shape_lens)
```

```console
[6 values, 12–67]
▁▁▂▅█▃
```

It guesses: numbers become a chart, a nested dict a tree, and the rest reads as `paint()`
writes it. Use it to look at data. Once you know what the data is, name the lens, so that
a change in the data doesn't change the view.

## Write your own

A lens is a function, so write one when your data has an arrangement of its own. Draw a
single value with `shape_lens(value, 1, None)` to get the same words, units and colour
painted would use:

```python
from painted import Align, Block, Style, fit_to_width, join_horizontal, join_vertical

def fleet_lens(services: list[Service], zoom: int, width: int | None) -> Block:
    if zoom <= 0:
        ok = sum(service.state is State.ok for service in services)
        return Block.text(f"{ok} of {len(services)} ok", width=width)
    columns = [
        join_vertical(*(Block.text(s.name, Style(bold=True)) for s in services)),
        join_vertical(*(shape_lens(s.state, 1, None) for s in services)),
    ]
    if zoom >= 2:
        memory = (shape_lens(s.memory, 1, None) for s in services)
        columns.append(join_vertical(*memory, align=Align.END))
    rows = join_horizontal(*columns, gap=2)
    return rows if width is None else fit_to_width(rows, width)

paint(services, lens=fleet_lens, zoom=0)
paint(services, lens=fleet_lens, zoom=2)
```

```console
1 of 2 ok
billing  degraded  1.8G
search   ok        512M
```

A width you are given is exact, and `None` means as wide as the content.
`fit_to_width` does the first, and leaving the Block alone does the second.

Behind a CLI, pass it the depth:

```python
def renderer(data, fidelity, width):
    return fleet_lens(data, fidelity.depth, width)

run_cli(sys.argv[1:], renderer=renderer, fetch=lambda: services)
```

```console
$ deploys
billing  degraded
search   ok
$ deploys -v
billing  degraded  1.8G
search   ok        512M
$ deploys -q
1 of 2 ok
```
