---
title: What your data is, and pictures
summary: Say what your values are once, then choose how to arrange them.
slug: data-and-pictures
order: 1
source: docs/guides/03-data-and-pictures.md
prerequisite:
  label: Start with paint()
  href: /learn/paint/
altitudes:
  - paint
  - picture
relatedDemos:
  - patterns/rendering
  - patterns/table
---

Two things decide what you see. The types of your values say how each one reads. A picture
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

## What you get without choosing

`run_cli` and `paint()` show several of one of your classes as a table:

```python
import sys

from painted.cli import run_cli

services = [billing, search]

run_cli(sys.argv[1:], fetch=lambda: services)
```

```console
$ deploys
name   │state   │memory│ requests│cpu│latency
───────┼────────┼──────┼─────────┼───┼───────
billing│degraded│  1.8G│   48,210│83%│  340ms
search │ok      │  512M│1,200,345│<1%│ 1m 12s
$ deploys -q
2 rows
$ deploys -vv
name   │state   │                    memory│ requests│       cpu│latency
───────┼────────┼──────────────────────────┼─────────┼──────────┼───────
billing│degraded│1.8G (1,900,000,000 bytes)│   48,210│       83%│  340ms
search │ok      │                      512M│1,200,345│<1% (0.4%)│ 1m 12s
```

One that holds more of its own kind, such as a folder with folders in it, is a tree. Everything
else is written as what it is: one record or a dict as its fields, a list as its items. A list
of numbers isn't a chart, and a list of dicts isn't a table, until you say so.

The flags ask for more or less of the same thing:

| | Depth | Shows |
|---|---|---|
| `-q` | 0 | one row: how many there are, or the value itself |
| | 1 | the picture |
| `-v` | 2 | what was hidden: `more=` columns, one more level, a table that didn't fit |
| `-vv` | 3 | everything, with each amount exactly |

`paint(services, depth=2)` is what `-v` shows.

## Choose a picture

| You have | Use |
|----------|-----|
| several of the same thing | `Table` |
| things inside things | `Tree` |
| numbers to compare | `Chart` |
| parts of a whole | `Flame` |

Each takes your data, and draws itself once it knows how much room there is. Paint one, or
give `run_cli` a function that makes one: `picture=lambda services: Table(services, …)`.
`picture=Table` is enough where there's nothing to say about it.

### Table

Plain dicts, NamedTuples, and lists of values make a table too. `columns` picks the fields and
their order, and `more` are those that wait for `-v`:

```python
from painted import Column, Table

paint(Table(services, columns=["name", "state", Column("memory", "RSS")], more=["latency"]))
paint(Table([("Oslo", 3), ("Rome", 0)], columns=["city", "rain"]))
```

```console
name   │state   │ RSS
───────┼────────┼────
billing│degraded│1.8G
search │ok      │512M
city│rain
────┼────
Oslo│   3
Rome│   0
```

A `Column` says what the name of a field can't: a title, a `width`, how it's aligned, which end
is cut. A list of values needs a column for each. Where there isn't room, text gives way first
and amounts never do. If it still doesn't fit, the last columns go and the edge says how many. `-v` then shows every row as its fields.
`Column("id", min_width=AUTO)` keeps text whole too, where part of it says nothing.

### Tree

```python
from painted import Tree

paint(Tree({
    "api": {"replicas": 3, "regions": {"eu": State.ok, "us": State.down}},
    "worker": {"replicas": 1},
}))
```

```console
api
├─ replicas: 3
└─ regions
   ├─ eu: ok
   └─ us: down
worker
└─ replicas: 1
```

A node left closed says how many are inside, and each `-v` opens a level. A class of yours that
holds more of its own kind is a node with its first field as the name, and its others beside it:

```python
from dataclasses import field

@dataclass
class Folder:
    name: str
    size: Bytes
    folders: list["Folder"] = field(default_factory=list)

home = Folder("home", Bytes(9 * 1024**3), [
    Folder("music", Bytes(6 * 1024**3)),
    Folder("work", Bytes(3 * 1024**3), [Folder("old", Bytes(2 * 1024**3))]),
])
paint(home)
```

```console
home  9G
├─ music  6G
└─ work  3G
   └─ old  2G
```

### Chart

```python
from painted import Chart

paint(Chart(services, "latency"))
paint(Chart([12, 15, 23, 45, 67, 30]))
```

```console
billing ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░  340ms
search  █████████████████████████████████████████████████████████████████ 1m 12s
6 values, 12 to 67
▁▁▂▅█▃
```

Bars are for things with names: records and the field to compare, or a dict. A plain list of
numbers is a series, so you get its range and its shape, and its bars with `-v`.

### Flame

```python
from painted import Flame

ms = timedelta(milliseconds=1)
paint(Flame({"parse": 120 * ms, "render": {"diff": 80 * ms, "write": 40 * ms}}), depth=0)
```

```console
240ms in all
```

At any other depth it's a row for each level, each part as wide as its share. The parts are
told apart by color, so it's for a terminal more than a file. Parts too small to see are one
at the end that says how many. They're added up, so they all have to be of one kind.

## Draw your own

A function from your data to a `Block` is all it takes. `draw(value)` is the block of any
value as painted shows it, so your drawing has the same words, units and colors:

```python
from painted import Block, Style, draw, join_horizontal

def headline(services: list[Service]) -> Block:
    worst = max(services, key=lambda service: service.cpu)
    return join_horizontal(
        Block.text(worst.name, Style(bold=True)), draw(worst.cpu), draw(worst.state), gap=2
    )

run_cli(sys.argv[1:], fetch=lambda: services, picture=headline)
```

```console
$ deploys
billing  83%  degraded
```

To draw differently for `-v`, or for a narrow terminal, make a `Picture`. It's told how much
room there is and how much to show, and it works wherever a `Table` does:

```python
from painted import Fidelity, Picture, join_vertical

@dataclass(frozen=True)
class Health(Picture):
    data: list[Service]

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        ok = sum(service.state is State.ok for service in self.data)
        summary = Block.text(f"{ok} of {len(self.data)} ok", width=width)
        if fidelity.depth == 0:
            return summary
        return join_vertical(summary, Table(self.data, columns=["name", "state"]).block(width))

run_cli(sys.argv[1:], fetch=lambda: services, picture=Health)
```

```console
$ deploys -q
1 of 2 ok
$ deploys
1 of 2 ok
name   │state
───────┼────────
billing│degraded
search │ok
```

A width you're given is exact, and `None`, which is what a pipe gives, means as wide as the
content.

`Table.block()` and the others return a `Block`, so any of them can be part of something
larger. In an app of your own, with keys, `Table.window()` and `Tree.window()` draw the part
someone is at. `run_cli`'s `-i` is that already.
