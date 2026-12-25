# Generated panels — do not edit by hand

The `.html` files under `panels/` are **real painted output** — captured from the
library by `tools/outputgen.py` and rendered through `render_html` (cells → HTML).
They are committed artifacts the Astro build imports via `?raw`, not hand-written
markup. This is the load-bearing dogfood: the site shows what painted actually
produces, not a recreation of it. Two sets live here:

- **The panels** are the monitor walkthrough and disclosure ladder (`/walkthrough`), one real
  specimen per reference card (`/reference`, from `tools/reference_specimens.py`), the front
  door's cards (`tools/landing_specimens.py`) and the refs demo.

Beside `panels/`, the same command writes `docs/` (the `painted docs` pages as HTML),
`catalog.json` (the demos), `reference_coverage.json` and `media.json`.

## Regenerate

`web/` lives in the monorepo, so regeneration is one in-repo command from the
repo root — this directory is the default target:

```sh
./dev panels        # rewrites web/src/generated/panels in place
```

`./dev check` then verifies these fragments match a fresh render — the **same**
`outputgen --check` that gates the doc sentinels also checks the panels, so a
renderer change that forgets to regenerate fails the gate. Internal docs and the
external site regenerate from one library and can't silently drift.

Re-run whenever any of these change (or the gate will flag it):

- the demo (`demos/patterns/monitor.py`) or the specimens (`tools/reference_specimens.py`),
- the panel set (`PANELS` in `tools/outputgen.py`),
- the palette (`PAINTED_PALETTE` / `Palette.series`),
- the renderer (`render_html`, `_color`).

The panel **set** (which demos/specimens, which zoom/format/palette) is defined by
`PANELS` in the library, not here — this directory only holds the rendered output.
