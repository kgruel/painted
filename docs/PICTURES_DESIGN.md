# Pictures — data, and how it's arranged

**Status: IMPLEMENTED for 0.16** (go-ahead: Kyle, 2026-12-24). Takes the place of `lens=` in
`PAINT_DESIGN.md` §2–4 and of the transcription default in `RENDERER_CONTRACT_DESIGN.md` §4.

## 1. The rule

> **Meaning decides how a value reads. A picture decides how values are arranged. A `Block` is
> what's drawn.**

The lenses came before `painted.meaning`. A lens was handed bare data, so it had to do all
three jobs: guess what the values were, arrange them, and draw them. Now a value says itself
that it's 1.8G or a warning, and what's left of a lens is the arranging. That is a noun, not a
function you hand to `paint()`: a table of these services, a tree of these folders.

So there are three ways in, and each is made of the next:

1. **Say what your data is**, and painted chooses the picture: `paint(services)`.
2. **Make the picture**: `paint(Table(services, more=["latency"]))`. `Table`, `Tree`, `Chart`
   and `Flame` take your classes, and also plain dicts and lists.
3. **Make the block**: `Block.text`, `join_vertical`, `border`. A picture gives you its block
   with `.block(width)`, and `draw(value)` gives you the block of any value.

## 2. A picture

A frozen dataclass with `data`, and one method:

```python
def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block: ...
```

It's the renderer contract with the data already in it. `width` is exact, or None for natural
size. `fidelity.depth` is 0 to 3. Because a picture isn't drawn yet, the same one fits a pipe,
a narrow terminal and a wide one, and `-v` can still ask it for more. Your own subclass of
`Picture` is as good as painted's.

What each depth does is the picture's to say, inside one frame: 0 is one row, 1 is the
picture, 2 shows what 1 hid, and 3 leaves nothing out and has every amount exactly.

## 3. What painted chooses

Only what a class says of itself is enough to choose by:

| The value | Is shown as |
|---|---|
| several of one dataclass or NamedTuple | a `Table` |
| one whose class holds several of its own kind (`folders: list[Folder]`), or several of them | a `Tree`, also where it holds none |
| a `Picture` or a `Block` | itself |
| anything else | what it is: a record or a dict as its fields, a list as its items |

A list of numbers is not a chart and a list of dicts is not a table until you say so. That
is the line `PAINT_DESIGN.md` §3 drew, and it hasn't moved: arranging what nobody declared is
a guess. What has changed is that a list of `Service` *is* declared. A class is how its author
says these are the same kind of thing, and the same fields of the same kind of thing are
columns.

A class with two fields of its own kind, such as `left` and `right`, isn't a tree by itself,
because there's no telling which are the branches. It's shown as its fields, and `Tree` takes
it if you ask. A NamedTuple is known by what's in it, and a class made inside a function by the
name in its annotation.

`shape_lens`, which guessed, is gone, and nothing takes its place.

## 4. Where a picture goes

- `paint(x)` draws it at the terminal's width, and in a file as wide as it needs to be. Its
  `depth` has the numbers of the flags.
- `run_cli(…, picture=f)`: `f` gives a picture, a `Block` or a value. `picture=Table` works
  because a class is a function. It excludes `renderer=`, which draws everything itself, and
  `tags=`, which only an app's own drawing can use. A renderer returns a `Block`, and a
  picture from one is an error that says so: it was given the width and the depth to draw with.
- `-i` on a `Table` or a `Tree` has a row you're at. Enter opens a table's row as all its
  fields, and opens or closes a tree's node. Any other picture scrolls. An app that declared
  `on_host_event=` was promised its viewport's events, so there a table scrolls too, and so
  does one with `--max-lines` or `--max-chars`, since a window has all of its rows.
- `--json` is the data. A picture in it is its `data`.
- In an app with its own keys, `Table.window(state, width, height)` and `Tree.window(…)` draw
  the part someone is at.

## 5. Decided on the way

- **Text gives way before a column is lost, and an amount never gives way.** Half a name can
  still be read; half a number is another number. So a number, and a count such as `[12]`, is
  drawn whole or as `…`, in every picture. In a table that is too narrow, the columns that
  are shown are chosen before any is drawn, and the edge says how many are gone.
- **What is to be whole is said with the width.** Text can be a number the app has already
  written, or an id: nothing in it says so, and part of it is as wrong as part of an amount.
  `min_width=AUTO` is the least that column may be: what's in it.
- **A flame's widths are its shares, whatever the labels.** A part too small for a column is in
  the `+3` at the end, and so is one that is no amount, such as `nan`. Parts are added up, so
  sizes beside lengths of time are an error.
- **A row of values has a name for each**, or it's an error. Dropping the fourth value of three
  columns would hide it from everyone.
- **What is in many places isn't always drawn in all of them.** Twenty lists, each in the next
  one twice, are a million nodes. When a tree's nodes are far more than its values, `-vv` opens
  as many levels as its number says, and the closed ones are counted.
- **`-v` opens a table that hides something** as rows of fields, instead of drawing a wider
  table that doesn't fit either.
- **A dict isn't wrapped in a `root`.** Nothing in the data is called that. `name=` gives the
  tree one.
- **The samples are gone.** `paint()` stopped at 20 items and 200 characters, and `run_cli`
  didn't. Now nothing is left out unless a limit is asked for.
- **Errors at construction where they can be.** `Table({...})` says at once that it needs a
  list. What needs the rows is said when it's drawn.

## 6. What went, and what to write instead

| Was | Is |
|---|---|
| `paint(x, lens=table_lens)` | `paint(Table(x))` |
| `paint(x, zoom=2)`, `zoom=3` | `paint(x)`, `depth=2`; `depth=3` for exact amounts |
| `table_lens(x, zoom, width)` | `Table(x).block(width, fidelity)` |
| `tree_lens(x, zoom, width, node_renderer=f)` | `Tree(x, node=f).block(width, fidelity)`; with `name="root"` for the root it had |
| `chart_lens`, `flame_lens` | `Chart`, `Flame` |
| `shape_lens(value, 1, None)` | `draw(value)` |
| `table(TableState(), columns, rows, n, width=w)` | `Table(rows, columns=…).block(w)` |
| `table(state, …)` with a cursor | `Table(…).window(state, width, height)`, and `state` is a `ListState`; the height has the two rows of heading in it |
| `Column(Line.plain("CPU"), width=9)` | `Column("cpu", "CPU", 9)`: the field first |
| `Overflow.FIT`, `Column(ellipsis=True)` | how it always is; `min_width=AUTO` on a column that isn't to be cut |
| a table wider than its width on purpose | `Table(…).block()`, and your own viewport over it |
| `data_explorer(DataExplorerState(x), w, h)` | `Tree(x).window(TreeState(), w, h)`, with `Fidelity(0)` to start closed |
| `state.toggle_expand()` | `tree.toggled(state)` |

## 7. Not now

- **`record_line` and its family** draw log records with a gutter, and have a `PayloadLens`.
  They're a picture of a log, waiting for slice 5 of `THINGS_DESIGN.md`.
- **`doc_lens`** draws painted's own document tree. The name is all it shares.
- **A chart or a tree of what `-i` has selected**, sorting and filtering: `run` has the words
  for those (`THINGS_DESIGN.md` §2).
- **A cursor in a stream.** `-i` with `fetch_stream=` is still the live screen.
- **`print`ing a value's text without a `Block`.** One tool has wanted `1.8G` as a string so
  far.
