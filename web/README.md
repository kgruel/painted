# web — the painted public site

The public site for **painted**, built on **Astro**: a front page, Learn, Guides,
Demos and a capability Reference.

**This is a separate publish pipeline.** It has its own Node toolchain, `./dev check`
doesn't build it, and the library never imports it — the package keeps its
zero-runtime-dependency invariant and this directory never touches it. `web/` and the
library meet at the generated files (below), and that seam is gated.

## The one load-bearing invariant

Anywhere the site shows painted's **actual output**, that output is **real library
output** — captured by `tools/outputgen.py` through `render_html` (cells → HTML) and
committed under `src/generated/`. The site shows what painted *actually renders*, not a
recreation. The one exception is the `PaintedSurface` island on `/walkthrough`, a
cosmetic mock that must never claim "this is what painted renders."

## Layout — authored vs generated

| Path | Kind | Notes |
|------|------|-------|
| `src/pages/` | **authored** | `index`, `learn/`, `guides/`, `demos/`, `reference`, `about/`, `docs/[slug]`, `walkthrough`; `prototypes/home` is a leftover design draft |
| `../docs/guides/` | **authored** | the guide pages' prose, loaded as a content collection (`src/content.config.ts`) |
| `src/layouts/`, `src/components/`, `src/data/` | **authored** | shell, parts and the learning paths |
| `src/components/PaintedSurface.jsx`, `src/styles/colors_and_type.css` | **vendored** | from the Design kit; the ANSI-16 block is byte-exact to `core/_color.py` |
| `src/styles/fonts.css` | **authored** | self-hosted JetBrains Mono (see fonts, below) |
| `public/media/` | **recorded** | the recordings, rebuilt with `python -m tools.record_media` |
| `src/generated/` | **generated — do not hand-edit** | panels, doc pages, and the demo, reference and media manifests; see `src/generated/README.md` |

## Fixing / regenerating a panel

Panels are committed real output, not markup you edit by hand. To change one, change
its source (the demo or specimen) and regenerate:

```sh
./dev panels        # rewrites src/generated in place (outputgen → committed HTML)
```

`./dev check`'s **outputgen tier** then verifies the committed files match a fresh
render — a renderer change that forgets to regenerate fails the gate, so internal docs
and the site can't silently drift. The panel **set** (which demos/specimens, which
zoom / format / palette) is `PANELS` in `tools/outputgen.py`, not here.

## Fonts

JetBrains Mono is **self-hosted** (full glyph coverage) via `src/styles/fonts.css`
serving `public/fonts/*.woff2`. The Google Fonts CDN `<link>` is intentionally gone:
its `css2` endpoint serves language subsets that **drop** box-drawing (U+2500–257F)
and block-elements (U+2580–259F) — exactly the glyphs painted's borders and wordmark
are built from — which broke alignment. See the rationale header in `fonts.css`.

## The Design kit (provenance)

Vendored from Claude Design (`painted-design-kit/`, "painted Design System-6.zip",
2026-06-02): `colors_and_type.css` and the `PaintedSurface` hero. When Design
re-iterates, re-vendor those two from the kit.

## Commands

```sh
npm run dev       # dev server, localhost:4321
npm run build     # static build → ./dist/ (gitignored)
npm run preview   # serve ./dist/ locally
```

## Not yet built

API tables, search. What the redesign planned and hasn't done is Wave 5 in
`../docs/WEB_REDESIGN_PLAN.md`.
