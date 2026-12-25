---
title: CLI Harness and Fidelity
summary: Compile disclosure, format, and delivery choices around one renderer contract.
slug: cli-harness-fidelity
order: 3
source: docs/guides/04-cli-harness-fidelity.md
prerequisite:
  label: Learn the CLI rung
  href: /learn/cli/
altitudes:
  - cli
  - live
relatedDemos:
  - patterns/fidelity
  - patterns/live
---

# CLI Harness (fidelity)

The fidelity layer standardizes a common CLI UI spectrum:

- **STATIC**: print once and exit (scrolls away)
- **LIVE**: in-place updates with cursor control
- **INTERACTIVE**: full screen, to scroll through (`?` lists the keys)

It also standardizes:
- **Zoom** (`-q`, `-v`, `-vv`) as “detail level”
- **Format** (`--plain`, `--json`) as “serialization”

See also:
- `src/painted/README.md`: the consumer guide, Level 2 (`../../src/painted/README.md`)
- `docs/MODE_RESOLUTION.md`: how the delivery mode is chosen (`../MODE_RESOLUTION.md`)

---

## The renderer

You write two functions. `fetch()` returns your data; `renderer(data, fidelity, width)`
turns it into a `Block`. `fidelity` says how much to show and `width` is the room on
offer (`None` off a terminal).

```python
import sys

from painted import Block, Fidelity
from painted.cli import run_cli

def fetch() -> dict:
    return {"status": "ok", "replicas": 3}

def renderer(data: dict, fidelity: Fidelity, width: int | None) -> Block:
    text = data["status"]
    if fidelity.depth >= 2:
        text += f"  {data['replicas']} replicas"
    return Block.text(text, width=width)

run_cli(sys.argv[1:], renderer=renderer, fetch=fetch)
```

The older `render=(ctx, data)` form, which reads a `CliContext`, is deprecated and
removed at 1.0.

## Core types

<!-- docgen:begin py:painted.core.zoom:Zoom#definition -->
```python
class Zoom(IntEnum):
    """Detail level for rendering."""

    MINIMAL = 0  # One-liner, counts only
    SUMMARY = 1  # Key information, tree structure
    DETAILED = 2  # Everything visible, nested expansion
    FULL = 3  # All fields, full depth
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.cli.types:OutputMode#definition -->
```python
class OutputMode(Enum):
    """Delivery mechanism."""

    AUTO = "auto"  # Detect from TTY/pipe
    STATIC = "static"  # print_block, scrolls away
    LIVE = "live"  # InPlaceRenderer, cursor control
    INTERACTIVE = "interactive"  # Surface, alt screen
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.cli.types:Format#definition -->
```python
class Format(Enum):
    """Serialization format."""

    AUTO = "auto"  # Detect from TTY
    ANSI = "ansi"  # Styled terminal output
    PLAIN = "plain"  # No escape codes
    JSON = "json"  # Machine-readable
```
<!-- docgen:end -->

## Entry point

`run_cli()` is the intended “one call” entry point.

<!-- docgen:begin py:painted.cli.runner:run_cli#signature -->
```python
def run_cli(
    args: list[str],
    render: Callable[[CliContext, T], Block] | None = None,
    fetch: Callable[..., T] | None = None,
    *,
    renderer: Renderer[T] | None = None,
    height_renderer: HeightRenderer[T] | None = None,
    fetch_stream: Callable[..., AsyncIterator[T]] | None = None,
    handlers: dict[OutputMode, Callable[[CliContext], R]] | None = None,
    default_zoom: Zoom = Zoom.SUMMARY,
    default_mode: OutputMode = OutputMode.LIVE,
    live_delivery: str = "inplace",
    live_meter: bool = False,
    description: str | None = None,
    prog: str | None = None,
    add_args: Callable[[argparse.ArgumentParser], None] | None = None,
    help_args: list[HelpArg] | None = None,
    tags: list[Tag] | None = None,
    depth_aliases: dict[str, int] | None = None,
    prompts: list[Prompt] | None = None,
    budgets: bool = False,
    build_fidelity: Callable[[argparse.Namespace, Fidelity], Fidelity] | None = None,
    ref_schemes: Sequence[RefScheme] | Callable[[T], Sequence[RefScheme]] | None = None,
    on_host_event: HostEventSink | None = None,
) -> int:
```
<!-- docgen:end -->

---

## Pattern: state → Block, decoupled from I/O

The harness keeps a strict separation:

- your code owns *state fetching* (`fetch` / `fetch_stream`)
- your code owns *rendering* (`renderer(data, fidelity, width) -> Block`)
- painted owns *delivery* (static/live/interactive formatting and terminal behavior)

## Demo output (fidelity.py)

### Zoom.MINIMAL

<!-- outputgen:begin name="fidelity_minimal" -->
<pre class="painted-output">67% used (134.0G/200.0G)
</pre>
<!-- outputgen:end -->

### Zoom.DETAILED

<!-- outputgen:begin name="fidelity_detailed" -->
<pre class="painted-output">╭─ Disk: /home ─────────────────────────────────────────╮
│<span style="color: #00c000"> 67.0% ████████████████████░░░░░░░░░░</span><span style="opacity: 0.6"> 134.0G/200.0G</span>    │
╰───────────────────────────────────────────────────────╯
                                                         
╭─ By Directory ────────────────────────────────────────╮
│<span style="font-weight: bold"> 45.0G</span> <span style="color: #c0c000">▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6"> 33.6%</span>  projects │
│<span style="font-weight: bold"> 28.0G</span> <span style="color: #c0c000">▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6"> 20.9%</span>  downloads│
│<span style="font-weight: bold"> 22.0G</span> <span style="color: #00c0c0">▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6"> 16.4%</span>  .cache   │
│<span style="font-weight: bold"> 18.0G</span> <span style="color: #00c0c0">▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6"> 13.4%</span>  documents│
│<span style="font-weight: bold"> 12.0G</span> <span style="color: #00c0c0">▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6">  9.0%</span>  pictures │
│<span style="font-weight: bold">  9.0G</span> <span style="color: #00c0c0">▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░░</span> <span style="opacity: 0.6">  6.7%</span>  .local   │
╰───────────────────────────────────────────────────────╯
                                                         
<span style="color: #00c000; font-weight: bold">  Free: 66.0G  </span>                                          
<span style="opacity: 0.6">  2026-06-11T09:30:00</span>                                    
</pre>
<!-- outputgen:end -->
