# painted demos

Demonstrations of the painted library, organized by complexity. `painted demos` lists
every one with a line about it, and `painted demos <name>` runs it. From a checkout:

```bash
uv run painted tour                        # the interactive teaching platform
uv run python demos/primitives/cell.py     # prints and exits
uv run python demos/apps/minimal.py        # full screen
```

## Structure

| Folder | What is in it |
|--------|---------------|
| `tour.py` | The interactive teaching platform; its slides are in `slides/` |
| `primitives/` | One type or idea each: print and exit |
| `patterns/` | Workflows with CLI flags: one pure render function |
| `apps/` | Interactive `Surface` apps: keys and state |
| `examples/` | Small complete applications |
| `showcase/` | Full-screen, animated |

The rules for each tier, and what each demo teaches, are in [`CLAUDE.md`](CLAUDE.md).

A good place to start: `primitives/cell.py`, `primitives/span_line.py`,
`primitives/compose.py`, then `patterns/fidelity.py` (`-q`, `-v`, `-vv`) and
`patterns/live.py`.

## Teaching Platform

`tour.py` is the primary entry point for learning painted. It provides:
- 2D slide navigation (←→ topics, ↑↓ zoom levels)
- Interactive widget demos
- Source code exploration
- Help overlay (press `?`)
- Search/jump (press `/`)

```bash
uv run painted tour
```

## Interference showcase

An animated gallery piece with static, plain-text, and JSON deliveries.

```bash
uv run painted demos interference --live
uv run painted demos interference --phase opposed --note
uv run painted demos interference -vv
```

`interference.py` draws two radial wave sources in cyan and amber. Switch to
`--phase opposed` to hold a line of cancellation through the moving field.
`--frame` selects a reproducible still or the starting frame of a live run.

## Fieldwork: investigating recorded evidence

```bash
uv run painted demos fieldwork -i
uv run painted demos fieldwork --match journald -v --checks
```

Search real historical incidents from gruel.network, follow references to
practices and later deployments, and retrace your reading. The same depth and
named facets work in the CLI and interactive view. A local loops SQLite store
can replace the bundled excerpt. See [the walkthrough](examples/FIELDWORK.md).
