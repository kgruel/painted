# Things — one front door

**Status: PLANNED (drafted 2026-12-23, not ratified), except slice 0 of §10, which is built.**
Nothing else here ships today. What it
says about "the spike" was measured on a throwaway engine outside this repo; everything
else is a proposal.

Amends, if ratified: `VOCABULARIES_DESIGN.md` §1 rule 4, `FIDELITY_DESIGN.md` rungs 1–2.
Adds nothing to `RENDER_MODEL.md` and has to hold its laws (§6).

## 1. The proposal

painted's promise is *declare what your output means*. Today you declare it around the
edges (a tag, a severity, a zoom level) and then draw the output by hand. This proposes
declaring the thing itself:

```python
class Status(Words):
    healthy = good
    degraded = warn
    down = bad

@dataclass
class Check:
    service: Service
    status: Status
    took: timedelta

def checks(service: Service) -> Iterable[Check]:
    ...

run(checks)
```

An ordinary dataclass says what one is. An ordinary function finds them, and its return
type says so. That is the whole declaration. The command line is made of the words
already in it: `checks down`, `checks took over 1s`, `checks by status`.

**One question goes in, and one answer comes out.** The words become a `Question`. The
finders are asked, and what they find is decided once into an `Answer`. The terminal,
`--json`, `-i`, a browser and a plan for doing something all read that same `Answer`, so
they can't disagree.

## 2. What the runner has, and what it is here

`run_cli` takes 19 keyword-only arguments. Most of them turn out to be things already.

| In `run_cli` | Here |
|---|---|
| `fetch` | the function that finds them |
| `renderer(data, fidelity, width)`, `picture=` | a **picture** (§4) |
| `fetch_stream`, spinners | an answer that isn't finished: whoever is still being asked is a blank |
| Ctrl-C while live | whoever hadn't answered is unknown: "you didn't wait for this" |
| progress | what's being done is a list of steps, and that's a list of things |
| `prompts`, `ctx.ask` | a sentence you haven't finished: `move` asks "move to?", and offers the values its type declares |
| a dashboard | one thing with lists inside it |
| `tags`, `--timings` | a part you can say: `deploys latency` |
| `-q`, `-v`, `-vv` | only what it comes to; every part; also the parts that cost a call |
| `add_args` that choose | words |
| `add_args` that tune | what else the finder takes: `timeout: timedelta = …` is `--timeout` |
| `AppCommand` | another function: `run(services, disks)`, and `house attic` is everything about `attic` |

Two more came out of real use, and `run_cli` has neither:

- **`--wait 60s`** asks again until the answer is fine or the time is up.
- **A verb's receipt.** What a verb does can give back a thing, so the outcome is drawn,
  counted and judged like any other answer.

**Interactive, not captured.** `-i` leaves the answer open *where it is*. What was above it
stays above it, the mouse still selects text, and what you did with it stays in the history.
It's the rung between live output and a `Surface`. `-ii` takes the whole screen.

**An open answer can be placed.** It has no terminal in it: it draws a `Block` of the size
it's given, and it's handed the keys. `-i` and `-ii` are two small hosts for it, and a
`Surface` of your own is a third:

```python
run(jobs, verbs=[retry, drop], every=1, top=pace, keys={"r": "retry", "f": "failed"})

self.queue = opened(jobs, verbs=[retry, drop], every=1)   # on your own Surface:
self.queue.block(width, height)                           # draw it
self.queue.key(key)                                       # False if it had no use for it
```

A key is only a short way to say words, so it can do nothing a sentence can't. A verb's key
is about what you're pointing at, and still shows what it would do before it does it. With
keys declared, letters are keys until you press `/`. `top` is a picture (§4).

## 3. Words and flags

> **Words say what you want to know. Flags say how to go about it.**

`down`, `over 1s` and `by status` change the answer. `--json`, `-i`, `--wait` and
`--timeout` don't: they change how it's fetched or delivered.

This is why rule 4 of `VOCABULARIES_DESIGN.md` has to change. It says a vocabulary is not
user grammar, because a mark only classifies. That's right about *flags*, and it stays:
a vocabulary still generates none. But once `down` is declared as a word for how a check
is doing, `checks down` is the most natural thing anyone could type.

**Proposed rule 4:** *Vocabularies generate no CLI flags. In a things tool, a declared
word is something you can say, and it means exactly what it was declared to mean.*

## 4. Pictures

A dataclass says what something is, never how it looks. How it looks is handed to `run`,
at one of three sizes:

```python
run(checks, pictures={
    "used": bar,        # a value: value -> Line, beside the value, never instead of it
    Release: dashboard, # one of them: (thing, fidelity, width) -> Block
    checks: board,      # all it found: (things, fidelity, width) -> Block
})
```

> **Amended (2026-12-24).** `Table`, `Tree`, `Chart` and `Flame` are built, and `run_cli` takes
> one with `picture=` (`PICTURES_DESIGN.md`). So the two larger ones are what `picture=` takes
> already: a function from the thing, or from all of them, to a picture or a `Block`. The table
> below is that `Table`.

The two larger ones are also the ratified renderer contract (`RENDERER_CONTRACT_DESIGN.md` §1),
unchanged. So a renderer written today works as it stands, and it gains the words: it is
handed only the things you asked for.

A picture is how things look when you haven't said how. Asking for a part, or grouping,
gets the table. A picture that shows only some of them is followed by a line that says so.

**Components** keep their place: a table, sparkline, spinner or progress bar is what
pictures, and the built-in drawing, are made of.

## 5. What happens to `run_cli`

Nothing at first. It is a special case: one thing, one picture, no words.

The spike checked that. All 15 demos in `demos/patterns` that have their own `_fetch` and
`_render` were run both ways, at four depths, in a pipe and on terminals 60, 100 and 160
columns wide. The 13 that don't time themselves came out identical, escape codes included.

So `run` covers what `run_cli` does, and not the other way round. There is one door with a
lower rung under it, and one sentence to choose by: *if there are things in it, say what they
are; if it's only a picture, draw it.*

The two should share a host: capability detection, the in-place renderer, the alt screen,
JSON on stdout and errors on stderr. Whether `run_cli` ends up written in terms of this,
or is retired, is a 1.0 question and not this one.

### Where it lives

In two places, because it's two ideas (ruled, §9):

- **`painted.meaning`, at the very bottom.** What your data is: `Words`, `good`, `warn`,
  `bad`, `Name`, `Bytes`, unknown. It imports nothing of painted but its errors, so everything in
  painted may read it, and so may an app's data classes without pulling in a renderer.
- **`run`, in `painted.cli`, beside `run_cli`.**

Meaning goes at the bottom so that it isn't only for the command line. That was tried in a
copy of painted: the spike's meaning files went in unchanged, and about 40 changed lines made
`paint()` and `table_lens` print `degraded` and `340ms` where they print `State.degraded` and
`0:00:00.340000` today. Of the tests run (paint, tables, lenses, vocabularies, hostile values,
JSON, architecture), 235 passed and 6 failed, all six of them architecture rules.

What's already here goes under it, and none of it is thrown away:

| Today | Then |
|---|---|
| `Vocabulary` | What a `Words` class turns into. Gutters, `Thresholds`, `mark_style` and `at_least` took one made that way, unchanged. |
| `Thresholds` | Stays. It's the short way to say "over 80% is `tight`", which things lacks. |
| `Tag` | Stays with `run_cli`. In a things tool it's a part you don't see until you say it. |
| refs | What makes a cell something you can point at. |
| `Fidelity` | Handed to pictures, as it is to renderers. |

## 6. The laws

| Law | Holds? |
|---|---|
| 1 determinism | **Not yet.** The spike's spinner reads the clock while drawing, and so does "3h ago". The frame and the time have to come in as state. |
| 2 depth elaborates | Yes: each depth shows the parts of the one before, and more. |
| 4 destination independence | Yes: a `Question` never sees the terminal. |
| 5 exact width | Pictures, yes. The built-in drawing is offered a width but isn't tested for exactness yet. |
| 6 omission evidence | Yes, and it goes further: `no room for x`, `3 finished not shown`, `412G + ?`. |
| 7 host independence | Yes: five deliveries, one drawing function. |

**Unknown is a value.** This is the new idea, and most of §2 falls out of it. A finder that
fails, times out or isn't finished leaves a `Blank` that says why. It is never dropped,
never counted as fine, and never acted on. The exit code is 0 only if everything you asked
about is fine and known.

## 7. The evidence

- **Size.** The spike is about 2,700 lines of code (docstrings, comments, blanks and imports
  not counted). `painted.cli` is about 2,600, counted the same way.
- **Rewritten demos.** `live.py`, 343 lines, became 45. `monitor.py`, 141, became 31. Neither
  has any drawing or animation code left. They don't show everything the originals do at
  each depth.
- **Checked against other programs**: `aws`, `uv`, `npm`, `hledger`, `journalctl` and
  Taskwarrior, on fixtures.
- **Read by strangers.** Seven agents built a tool each from the documentation alone. Their
  numbers were right. Most of their trouble was with the documentation.
- **Real call sites.** 32 `run_cli` calls in two applications were read, not rebuilt. An
  adversarial reviewer found that 12 needed no drawing code and 7 needed one picture.
  13 didn't fit. The spike has since grown the shape that five of those 13 were missing
  (live fill-in, waiting, receipts) and part of what five more need. That's from reading
  them again, not from rebuilding them. Three still don't fit at all.

## 8. What it isn't for

It covers the common cases, and doesn't try to cover the rest (Kyle, 2026-12-23): making a
pretty CLI should be easy, without thinking about JSON or whether there's a terminal. For
everything else you make a `Block` and do what you like with it. The showcase is what that
looks like.

- **Animation, and drawing for its own sake.** The showcase stays on `run_cli` and `Surface`.
- **An application with its own screens.** That's `Surface`.
- **A transaction** with its own approval, rollback and resume. A verb can start one. It
  shouldn't pretend to be one.
- **Documents.** That's the doc IR.
- **Reshaping data.** `jq` and SQL do that.

**What to settle before slice 1**, both found by an outside review (2026-12-24):

- **`quiet` must not decide what's left out.** In the spike it did two things: a quiet word
  was dim, and the things that had it weren't shown until you asked. Those were left out
  before the verdict was worked out, so with one finished job whose check had failed:

  ```console
  $ jobs failed
  Nothing.

  0 of 1 · 1 running · 1 finished not shown
  $ echo $?
  0
  ```

  A word's sense says how it's meant, and nothing about which records you see. So: what an
  answer leaves out until it's asked for is declared by itself, it's still counted in the
  verdict, and the line that says `1 finished not shown` says if one of them is bad.
- **Not finished isn't unknown.** A check that's pending or was skipped is known, it's neither
  good nor bad, and it can matter a lot. A finder that never answered is something else.
  `--wait` has to tell them apart: it waits for the first, and it can't be talked into
  calling the second fine.

Known gaps, not settled here:

- A failed step stops the rest. Some batches should carry on.
- `-f` asks again on a timer; it doesn't hold a connection open.
- A picture can't be asked to add a facet by name, the way `--timestamp` does. `-v` can.
- There is no `or` across different parts, and no brackets.
- Shell completion has no parser to read. The next words are already worked out for `-i`.

## 9. For Kyle to rule on

1. **Rule 4**, as proposed in §3.
2. **The tier** of `painted.meaning`. Recommended: evolving, like `painted.cli`, until it has
   been through a release.

Ruled (Kyle, 2026-12-24): `painted.meaning` at the bottom, and `run` in `painted.cli` beside
`run_cli`.

Ruled (Kyle, 2026-12-23): money, trees, lists you keep, logs and the browser stay in.
Keeping that kind of promise is the point.

## 10. If it's ratified

0. `painted.meaning`, read by `paint()`, the pictures and `Vocabulary`. Useful by itself, before
   there is a `run`. **Built** (go-ahead: Kyle, 2026-12-24). It has only what something in
   painted reads today: `Words` and the six senses, `Bytes`, `Count`, `Percent`, and lengths
   of time. `Words` is a `StrEnum`, so data, JSON and the class agree on what a word is. A
   sense is only how a word is meant and drawn; what to show and what to exit with are not
   its business (§8).
   Held back, each until its reader exists:
   - `Name`, `Text`, `Money` and deadlines, which only `run` tells apart.
   - *Unknown*, because what it is in JSON and what it does to a verdict belong to slice 1.
   - "3h ago", because drawing may not look at the clock (§6, law 1).
1. The words, one answer, unknowns, JSON and pictures.
2. Live, waiting, and `-q`/`-v`/`-vv`.
3. Verbs: looking, planning, approving, steps and receipts.
4. `-i`, keys, and an open answer you can place.
5. What particular kinds of things need: money, trees, lists you keep, logs (`-f`), and the
   browser.
6. The README and a cookbook, with every output real.

Each slice is reviewed and gated as usual. The spike is evidence, not the code: it breaks
four architecture rules (layer order, frozen dataclasses, exception classes, mutable fields)
and has type errors, so it gets rewritten on the way in.
