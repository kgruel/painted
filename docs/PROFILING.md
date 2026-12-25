# Profiling painted Apps

Profile your app's rendering pipeline and visualize the results as flame graphs — all within painted.

## Quick Start

Wrap any code block in `profile()`, draw the result as a `Flame`:

```python
import asyncio

from painted import Flame, paint
from painted.views import profile

with profile() as result:
    asyncio.run(app.run())  # app is your Surface

paint(Flame(result[0].flame_dict))
```

The flame graph shows where CPU time goes: the call tree, widths proportional to time. `paint()` draws the first two levels; `depth=2` draws three and `depth=3` all.

## The profile() Context Manager

```python
from painted.views import profile

with profile(module="myapp", top_n=30) as result:
    do_work()

r = result[0]  # ProfileResult available after the block exits
r.flame_dict    # nested dict ready for Flame
r.total_time    # cumulative seconds across all functions
r.call_count    # total function calls recorded
```

**`module`** — Filter to functions whose filename contains this string. Use `module="painted"` to see only painted internals, or `module="myapp"` to focus on your code. Omit for everything (including stdlib and C builtins).

**`top_n`** — Keep only the N most expensive functions by cumulative time. Keeps the flame graph readable. Default 20.

**`result[0]` pattern** — The result isn't available until profiling completes (after the block exits), but `yield` must provide something at entry. The yielded list gets populated on exit.

## Rendering Options

```python
from painted import Fidelity, Flame

# Horizontal flame graph (call tree, one row per depth level)
block = Flame(r.flame_dict).block(80, Fidelity(depth=2))

# Vertical columns (per-function comparison)
block = Flame(r.flame_dict, height=12).block(80)
```

`fidelity.depth`:
- **0**: the total
- **1**: two levels of the call tree
- **2**: three
- **3**: all

## External Profiler Data

`parse_collapsed()` handles Brendan Gregg's collapsed-stack format — the interchange format that py-spy, perf, and most profiling tools emit.

```python
from painted import Flame, paint
from painted.views import parse_collapsed

# From py-spy:  py-spy record -f folded -o profile.folded -- python myapp.py
text = Path("profile.folded").read_text()
d = parse_collapsed(text)
paint(Flame(d))
```

The collapsed format is one stack per line, semicolon-separated frames, space + sample count:

```
main;handle_request;parse_json 150
main;render_response;serialize 42
main;handle_request;validate 80
```

## What to Look For

The flame graph answers "where does time go?" at a glance:

- **Wide segments** = expensive functions. If `diff` dominates, your state changes are touching too many cells.
- **Deep stacks** = long call chains. If `style.merge` appears deep under `render`, style computation may be redundant.
- **`[self]` entries** = time spent in a function's own code (not in subcalls). Large `[self]` next to small children means the function itself is the bottleneck.

## Background: Why This Exists

`Flame` draws a nested dict, but without an intake path you had to hand-build the nested dict. `views/_profile.py` closes that gap: cProfile data in, a dict for `Flame` out.

`_timer.py` (FrameTimer) is complementary — it captures per-frame phase timing within the render loop. `views/_profile.py` wraps arbitrary code via cProfile's instrumentation profiler. Use FrameTimer for live performance monitoring, `profile()` for post-hoc analysis.

## Example: Profiling a Surface App

```python
from painted.tui import Surface, TestSurface
from painted import Flame, paint
from painted.views import profile

app = MyApp()
harness = TestSurface(app, width=120, height=40, input_queue=inputs)

with profile(module="painted") as result:
    harness.run_to_completion()

# Where did painted spend time?
paint(Flame(result[0].flame_dict))
```

See `demos/patterns/profiler.py` for a complete working example.
