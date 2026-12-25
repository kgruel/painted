---
title: CLI Harness and Fidelity
summary: Compile disclosure, format, and delivery choices around one renderer contract.
slug: cli-harness-fidelity
order: 2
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

## What the flags set

| Flag | Sets | Without it |
|------|------|------------|
| `-q`, `-v`, `-vv` | `Zoom` 0, 2, 3: how much to show (`fidelity.depth`) | 1 |
| `--static`, `--live`, `-i` | `OutputMode`: how it is delivered | live at a terminal, static off one |
| `--plain`, `--json` | `Format`: how it is written | styled at a terminal, plain off one |

`--live` exists only when you declare `fetch_stream`. Every argument `run_cli` takes is in
its docstring; the consumer guide shows streaming, several commands, exit codes and tests.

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
