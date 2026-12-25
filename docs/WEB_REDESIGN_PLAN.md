# Painted web redesign plan

Status: Waves 1 to 4 merged to main in 0.15.0 (`7aa60ed`, 2026-09-28); Wave 5 not started
Scope: `web/`, its generated inputs, and the documentation/demo metadata needed to publish it  
Execution model: root agent owns judgment and integration; Sol and Terra agents implement bounded work packages

## Outcome

Rebuild the public site around Painted's strongest proof: one semantic rendering
model can produce static terminal output, progressive CLI disclosure, live output,
interactive applications, semantic web documentation, and recorded motion without
rewriting the underlying meaning.

The finished site should be useful in four distinct ways:

1. A new visitor understands Painted's purpose and sees genuine output quickly.
2. A learner can follow a progressive path from `paint()` through `Surface`.
3. An experienced user can enter through an orthogonal, task-shaped guide.
4. A prospective adopter can browse the full capability and demo catalog.

The site itself remains evidence. It should use Painted output wherever Painted
owns the representation, semantic HTML where the document tree owns the content,
and real recordings where time or interaction is the claim.

## Decisions held for the redesign

These are defaults for implementation. The root agent may amend them after seeing
working prototypes.

### Public information architecture

The primary navigation becomes:

- **Learn** — progressive paths through the library.
- **Guides** — orthogonal, task-shaped explanations.
- **Demos** — runnable curriculum, examples, and recorded showcase pieces.
- **Reference** — capability and API lookup.

`/walkthrough` becomes the conceptual foundation of `/learn`; it should not remain
a competing top-level content type. Existing `/docs/{slug}` pages are incorporated
into Learn or Guides rather than remaining orphan routes.

### Two progressive paths

Learn exposes two related spines:

1. The user-facing altitude path:

   `paint → compose → lens → CLI → live → Surface`

2. The implementation mental model:

   `Cell → Style → Span → Line → Block → Buffer → Lens → Surface`

The altitude path is the default. The implementation path explains the machinery
and cross-links to the matching altitude. Neither should be expanded into one
undifferentiated mega-tutorial.

### Orthogonal guide families

Initial guide taxonomy:

- Fidelity and disclosure
- Responsive width and composition
- Themes, palettes, icons, marks, and vocabularies
- Refs, denotation, mouse, and hit testing
- Live delivery and host behavior
- Focus, layers, cursor, and search
- Diagnostics and logging
- Prompts, help, and completion
- Testing, replay, and profiling
- Extending components, lenses, publishers, and hosts

Each guide declares which altitude rungs it applies to. Each Learn page links
sideways to relevant guides; each guide links back to the minimal prerequisite
point on a learning spine.

### Honest media lanes

The website uses four presentation lanes with explicit ownership:

| Claim being shown | Published form | Source of truth |
|---|---|---|
| Terminal cells and styling | `render_html` fragment | Painted `Block` |
| Document structure and prose | semantic HTML | Painted `Doc` tree |
| Time, animation, terminal delivery | MP4/WebM or GIF with poster | real demo recording |
| Navigation and browser behavior | Astro/HTML/CSS, minimal islands | website shell |

The cosmetic `PaintedSurface.jsx` recreation is removed from the public product
story once a real recording replaces it. Recordings complement generated HTML;
they never replace it as the drift-gated representation of static output.

Recording recipes should be reproducible. Generated media may be treated as
deploy artifacts or curated website assets, but the recipe, demo command, viewport,
duration, and poster-frame selection must be recorded in metadata.

### Provenance language

"Real output" remains a site-wide promise, but individual pages should not repeat
"real, not mock" on every card. Provenance belongs in a concise methodology note,
an unobtrusive specimen badge or tooltip, and the build/drift gates. User-facing
copy should lead with what a capability does.

## Target routes

The exact slugs may change during root review, but the first implementation should
target this shape:

```text
/
/learn/
/learn/altitude/
/learn/internals/
/learn/<step>/
/guides/
/guides/<slug>/
/demos/
/demos/<slug>/
/reference/
/reference/<capability-or-module>/   (optional in the first release)
/about/rendered-by-painted/
```

Legacy `/walkthrough` and useful `/docs/{slug}` URLs should redirect or remain as
compatible aliases when the deployment platform permits it.

## Homepage narrative

The homepage should fit the following sequence, with the first three sections
carrying the initial redesign:

1. A concise promise, install command, and Learn/GitHub actions.
2. A genuine short recording that moves one dataset through disclosure and
   delivery modes.
3. A compact monotonic-enhancement continuum made from real HTML specimens.
4. A capability map grouped by user problem rather than design-system category.
5. Selected demo films: a pattern, an interactive app, and showcase pieces.
6. Entry cards for Learn, Guides, Demos, and Reference.

The Painted wordmark remains part of the identity but no longer consumes most of
the first viewport. Motion or the monotonic continuum should supply the primary
visual payoff.

## Generated content model

The redesign should reduce hand-maintained imports and duplicate catalogs.

Create one website-facing manifest or generated index that can describe:

- stable slug and title
- content kind: primitive, pattern, app, example, showcase, guide, doc, specimen
- summary and capability tags
- progression/altitude position, when applicable
- related guide, API, demo, and source links
- runnable command
- static specimen identifier
- recording recipe and published media paths, when applicable
- provenance/source module

The manifest may be authored in Python beside demo/specimen discovery and emitted
as JSON for Astro. Do not make Astro parse Python source or infer pedagogy from
directory names alone. Existing demo discovery and `tools/outputgen.py` should be
extended or adapted rather than replaced by an unrelated registry.

The first implementation need not model every possible relationship. It must,
however, establish one authoritative route for demo/catalog metadata so the web
catalog and `painted demos` cannot silently become separate inventories.

## Capability coverage target

The reference redesign should account for at least these families, whether through
a specimen card, guide link, API entry, or explicitly documented omission:

- core cells, spans, lines, blocks, buffers, composition, borders, width, wrapping
- lenses and views
- tables, records, progress, meters, spinners, callouts, inputs, and lists
- palette, theme, icons, semantic marks, and vocabularies
- fidelity, budgets, formats, help, completion, and prompts
- refs, links, hit testing, mouse, cursor, focus, search, and layers
- static, live, stream-surface, and interactive delivery
- diagnostics, logging, traceback rendering, profiling, and testing
- document IR and HTML publishing

This is a coverage audit, not a requirement to produce a large bespoke panel for
every public name in the first pass.

## Wave 0 contract

Frozen by root review on 2026-08-13. Additive optional fields may be proposed by
an implementation package, but agents must not change these identities, ownership
boundaries, or route decisions without root review.

### Baseline evidence

- `npm run build` succeeds under Astro 6.4.3 and emits eight static pages:
  `/`, `/reference/`, `/walkthrough/`, `/walkthrough/fidelity/`, and four
  `/docs/{slug}/` pages (`completion`, `diagnostics`, `primitives`, `prompts`).
- `uv run python -m tools.outputgen --check` succeeds with the committed panels
  and Doc-IR fragments unchanged.
- Demo discovery finds 49 entries: 48 tiered demos (8 primitives, 16 patterns,
  8 apps, 5 examples, 11 showcase pieces) plus the root `tour`.
- The current reference registry contains 21 genuine Painted specimens; the
  Doc-IR registry contains four published documents.
- Desktop (1440×1000) and mobile (390×844) screenshots of the homepage,
  walkthrough, reference, and `/docs/primitives/` are captured under
  `/tmp/painted-web-wave0-baseline/`. They are local review evidence, not
  repository or release artifacts.

The visual baseline confirms the redesign targets: the homepage wordmark dominates
the first viewport; provenance copy is repeated; the reference is organized as an
old design-system gallery; and narrow layouts squeeze the global navigation and
clip wide code/specimen content. The existing semantic Doc-IR output remains a
strong foundation and should be restyled rather than flattened or rewritten.

### First-release routes

The new information architecture is canonical, but the first release uses rendered
compatibility pages rather than deployment-specific redirects:

```text
/
/learn/
/learn/altitude/
/learn/internals/
/learn/{step}/                 step = paint | compose | lens | cli | live | surface
/guides/
/guides/{slug}/
/demos/
/demos/{tier}/{name}/          tier = primitives | patterns | apps | examples | showcase
/reference/
/about/rendered-by-painted/
```

`/reference/{capability}/` remains optional and is not a Wave 1 dependency.
`/walkthrough/`, `/walkthrough/fidelity/`, and `/docs/{slug}/` remain buildable
compatibility routes in the first release. The new shell should point primary
navigation and progression links at the canonical routes. Host redirects can
replace compatibility pages only after the deployment platform is known; until
then, preserving useful URLs is more reliable than assuming redirect support.

Demo identity is always tier-qualified. The stable public identity is
`{tier}/{name}`, and the public route mirrors it. This avoids route instability
when two tiers contain the same filename. It also exposes an existing CLI defect:
`patterns/layers.py` and `apps/layers.py` both discover as `layers`, while the
current unqualified runner selects the first. The manifest must not claim an
installed command uniquely runs the app entry until discovery/dispatch provides a
unique selector; its checkout command remains publishable meanwhile.

### Website catalog schema v1

The generated website catalog lives at `web/src/generated/catalog.json`. It is a
deterministic build artifact: no timestamp, machine-specific absolute path, or
hand-authored HTML belongs in it.

```text
CatalogV1
  schema_version: 1
  demo_tiers: DemoTier[]
  demos: DemoRecord[]
  specimens: SpecimenRecord[]

DemoTier
  id: "primitives" | "patterns" | "apps" | "examples" | "showcase"
  order: integer

DemoRecord
  id: "{tier}/{name}"                 # stable identity
  tier: DemoTier.id
  name: string                        # runner/source name
  slug: string                        # initially equal to name
  title: string                       # human-facing, deterministic
  summary: string                     # current first docstring line
  source: repo-relative POSIX path
  command: string | null              # only if it uniquely selects this demo
  checkout_command: string
  invocations: string[]               # declared docstring examples
  has_main: boolean

SpecimenRecord
  id: string                          # current PANELS key
  fragment: "panels/{id}.html"
  source: repo-relative POSIX path
  render_as: "block" | "plain" | "json"
  width: integer
```

`painted._demo_discovery` remains the authority for demo membership and tier
ordering. The catalog generator consumes `discover_demos()`; it does not rescan
the tree independently. `tools.outputgen.PANELS` and its focused specimen
registries remain the authority for specimen membership. The current
`generated/docs/index.json` remains the Doc-IR registry and is not duplicated in
`catalog.json`.

The v1 catalog deliberately omits guide relationships, capability tags,
progression rungs, and media recipes. Those fields require curated declarations,
not filename inference, and may be added as optional fields only when a page or
recording workflow consumes them. Breaking field or identity changes require a
schema version bump. The outputgen check must cover the catalog and reject stale,
missing, or extra generated records.

### Acceptance checklist for delegated packages

- Generated truth: every tiered discovery entry appears exactly once; every
  published specimen traces to `PANELS`; generation is deterministic and
  drift-gated.
- Honest commands: a non-null installed command uniquely selects its record;
  checkout commands point at existing source files.
- Route integrity: the canonical routes build, compatibility routes remain, and
  primary navigation contains no placeholder or orphan destination.
- Honest lanes: terminal claims use generated fragments, document prose remains
  semantic Doc-IR HTML, and motion claims use recordings with a static fallback.
- Responsive fidelity: review at 390px and 1440px; the document must not acquire
  horizontal overflow, while intentionally wide cell grids scroll within their
  own specimen container.
- Accessibility: landmarks and heading order are coherent, keyboard focus is
  visible, navigation is operable, and motion respects reduced-motion settings.
- Low-runtime shell: Astro/HTML/CSS is the default; client JavaScript requires a
  concrete behavior that cannot be expressed by the static shell.
- Verification: relevant focused Python tests, the outputgen drift check, and
  `npm run build` pass; visual packages hand back desktop and mobile screenshots.

## Wave 1 gate

Accepted by root review on 2026-08-13. Wave 2 may begin from these foundations,
but no Wave 2 routes or page migrations were implemented as part of this gate.

### Catalog and generation foundation

- `web/src/generated/catalog.json` implements the frozen CatalogV1 shape with
  five ordered tiers, 48 tiered demos, and 44 specimens sourced from `PANELS`.
- `painted._demo_discovery.DEMO_TIERS` now exposes the discovery-owned tier order
  to build tooling without creating a second inventory. The existing private
  `_GROUPS` name remains a compatibility alias for the runtime CLI.
- `tools/web_catalog.py` converts `discover_demos()` and `PANELS` into deterministic,
  repo-relative records. It does not infer guide, capability, progression, or
  media metadata.
- Installed commands are published only for globally unique unqualified demo
  names. Both `patterns/layers` and `apps/layers` therefore publish
  `command: null`; neither accidental first-match behavior nor the unreachable
  selector is presented as a stable command.
- Panel generation now emits the catalog, and outputgen's check exact-compares
  the committed artifact so stale, missing, or extra JSON records fail the
  existing drift gate.

### Shell and prototype foundation

- `/prototypes/home/` provides the reviewed shell without replacing `/` or
  changing compatibility routes. Its primary navigation uses the frozen Learn /
  Guides / Demos / Reference destinations.
- New page-header, specimen, media-placeholder, feature-card, and cross-link
  components establish the Wave 1 composition vocabulary. The shell remains
  Astro and CSS only; no client runtime was added.
- The prototype imports existing generated monitor fragments for every terminal
  claim. The recording area is explicitly labeled as planned media and points to
  genuine static fragments as its fallback; it does not simulate terminal motion.
- The accepted visual direction uses a compact wordmark, strong editorial type,
  restrained cell-derived rules, and genuine Painted grids rather than a generic
  terminal-window treatment. The first mobile pass was rejected because
  document-level overflow clipping hid over-wide content. The corrected pass
  removes that mask, wraps ordinary content, and confines horizontal scrolling
  to fixed cell-grid specimen containers.
- Reviewed screenshots live at `/tmp/painted-web-wave1-terra/home-desktop.png`
  (1440×1000) and `/tmp/painted-web-wave1-terra/home-mobile.png` (390×844).
  They are review evidence, not repository artifacts.

### Gate verification and open edges

- `./dev check` passes all repository tiers.
- Focused demo-completion and website-catalog tests pass (15 tests).
- `uv run python -m tools.outputgen --check`, `npm run build`, and
  `git diff --check` pass.
- Canonical Learn, Guides, and Demos destinations are intentionally not yet
  published; their prototype navigation targets become buildable in Wave 2.
- The media placeholder remains a placeholder until the recording workflow and
  real assets land in Wave 4. The existing homepage and cosmetic React surface
  remain untouched until an accepted replacement is ready.

## Wave 2 gate

Accepted by root review on 2026-08-13. Wave 2 publishes the primary learning and
guide experiences and promotes the accepted shell to `/`; it does not begin the
Wave 3 demo gallery or reference redesign.

### Learn and guide publishing

- The canonical Learn routes now build: `/learn/`, `/learn/altitude/`,
  `/learn/internals/`, and the six altitude rungs from `paint` through `surface`.
  The altitude and internal spines remain separate, with explicit cross-links
  rather than one merged tutorial.
- The direct lens contract is described as `(data, zoom, width) → Block`; the CLI
  rung separately explains the framework renderer seam
  `(data, fidelity, width) → Block`. The site does not claim those signatures are
  identical merely because they form a continuous progression.
- Four authored Markdown guides load directly from `docs/guides/` through an
  external Astro content collection. Their frontmatter is the declared source
  for slug, order, prerequisite, applicable altitudes, and related demo IDs;
  their prose is not copied into website files.
- Related guide demos resolve through `catalog.json` and currently link to source
  rather than nonexistent Wave 3 detail routes. The duplicate `layers` records
  remain distinct by their tier-qualified IDs.
- The guide index derives its Published documents group from
  `generated/docs/index.json` and preserves the existing semantic Doc-IR routes.
  `/about/rendered-by-painted/` records the four honest media lanes in the
  accepted shell.

### Homepage implementation

- `/` now uses the accepted responsive shell with a compact wordmark, concise
  promise, install/GitHub/Learn actions, a genuine monitor specimen, generated
  disclosure continuum, problem-shaped capability preview, and the four primary
  destination cards.
- The homepage no longer imports the cosmetic React surface. The component file
  remains for compatibility pages until later cleanup.
- With no committed recording asset, the media component renders a generated
  later-tick fallback. Its copy claims only continuity of the renderer across
  another state; timing and input remain explicitly reserved for a real
  recording.
- The first guide-detail facts grid and the first mobile capture method were
  rejected during review. The accepted grid uses balanced columns with full-width
  related/source rows, and final mobile evidence uses exact DevTools emulation
  rather than a cropped desktop viewport.

### Gate verification and open edges

- Astro builds 24 static pages, including every Wave 2 canonical route and all
  compatibility pages. The only missing internal destination is `/demos/`, which
  belongs to Wave 3 and is not disguised with a placeholder page.
- `./dev check`, `./dev docs --check`, `npm run build`, and `git diff --check`
  pass. Reviewed screenshots live under `/tmp/painted-web-wave2-terra/` and
  `/tmp/painted-web-wave2-sol/`.
- All reviewed 390px pages report document `scrollWidth === clientWidth`; fixed
  cell grids and the altitude rail own their local horizontal scrolling.
- The source-backed guide structure is accepted, but its inherited prose requires
  a later editorial/API-currentness pass. Known debt includes outdated primitive
  excerpts, the old `truncate` ellipsis default, and a materially stale CLI guide
  centered on the legacy renderer and `CliContext` shapes. The TUI guide remains
  broadly current.
- A real recording and poster remain Wave 4 work. Demo detail links remain Wave 3
  work.

## Wave 3 gate

Accepted by root review on 2026-08-13. Wave 3 publishes the catalog-backed demo
experience and replaces the old design-system reference with a checked capability
index. It does not add recording metadata or assets, infer undeclared media
relationships, or begin Wave 4 cleanup.

### Demo catalog and command honesty

- `/demos/` presents the five discovery-owned tiers as public learning roles:
  foundations, reusable workflows, interactive behavior, complete small
  applications, and visual spectacle. The page imports `catalog.json`; it does
  not rescan demo sources or maintain a second inventory.
- All 48 catalog records build at tier-qualified
  `/demos/{tier}/{name}/` routes. Detail pages publish the declared summary,
  source, checkout command, non-null installed command, and verbatim invocation
  examples without exposing discovery flags or internal test-shape language.
- Both `patterns/layers` and `apps/layers` publish only their distinct source and
  checkout command. Root rejected an initial explanatory "installed command
  unavailable" panel because the frozen contract requires the ambiguous command
  to be omitted, not dramatized.
- Root also rejected an absent-media/provenance section on every detail page. No
  demo-to-specimen or demo-to-recording relationship is inferred, and missing
  media is not represented with a placeholder or "coming soon" treatment.

### Capability reference and generated coverage

- `/reference/` now uses nine problem-shaped capability families instead of the
  old Components / Colors / Spacing / Type / Brand organization.
- `tools/reference_specimens.py` keeps `CATALOG` as the specimen authority and
  adds an explicit pedagogical coverage declaration beside it. The declaration
  accounts for all 49 frozen capability terms exactly once in 39 entries: 12
  specimen entries, 27 precise guide/demo/API-source links, and zero omissions.
- `tools/reference_coverage.py` validates family identity and ordering, exact
  per-capability coverage, evidence-mode fields, and every static specimen ID
  against `tools.outputgen.PANELS`. It emits the deterministic
  `web/src/generated/reference_coverage.json`, which `outputgen --check` now
  drift-gates.
- Nineteen existing PANELS specimens support the static entries. No new specimen
  registry or bespoke panel was added, and CatalogV1 remains unchanged. Live,
  StreamSurface, interactive, hit-testing, mouse, cursor, focus, search, and
  layers behavior stays link-backed rather than being claimed by a static frame.
  The spinner specimen claims only its frame inventory and selected frame.
- Root rejected a help link to an unrelated primitives document and public copy
  that exposed the redesign process. The accepted links resolve to semantically
  relevant guides, demos, published documents, or current source files.

### Visual, route, and verification gate

- The accepted demo gallery is dense but navigable without client JavaScript;
  its first viewport establishes the five roles before entering the 48-card
  catalog. Detail pages stay useful without constructing fake media chrome.
- The accepted reference leads with a bounded coverage claim, exposes evidence
  modes, and renders genuine Painted fragments in capability-shaped groups.
  Wide border and view specimens scroll inside their own containers.
- Exact Chromium DevTools captures report document `clientWidth === scrollWidth`
  at 1440×1000 and 390×844 for the demo gallery, both ambiguous `layers` pages,
  and the reference. Demo evidence is under `/tmp/painted-web-wave3-terra/`;
  reference and scrolled-specimen evidence is under
  `/tmp/painted-web-wave3-sol/`.
- Focused catalog/reference/completion tests pass (86 tests). `./dev check`,
  `uv run python -m tools.outputgen --check`, `npm run build`, and
  `git diff --check` pass. Astro builds 73 pages: the prior 24 plus the demo index
  and 48 detail routes. An integrated generated-site audit checks 875 internal
  links across all 73 routes with no missing page or fragment destination.
- Wave 4 is ready. Its work remains deliberately explicit: select and record a
  small media set, add only consumed recording metadata, integrate real assets,
  and remove dead cosmetic assets after import checks. The inherited guide
  currentness debt recorded in the Wave 2 gate also remains; Wave 3 did not hide
  it behind broader reference claims.

## Wave 4 gate — historical implementation notes

The preserved pending snapshot recorded root acceptance on 2026-08-14. The
notes below retain that historical evidence, not a fresh review of this isolated
branch. In particular, the screenshot paths, browser probes, and test counts are
historical claims; they have not been re-established merely by copying the work.
The 2026-09-26 checkpoint requires a separate Fable 5.1 HIGH review against `main`
(including the inherited Waves 2/3). It is **ready for review, not redesign
completion**. Fresh preparation evidence is recorded in the workstream handoff.

Wave 4 adds a deliberately small first recording set, a reproducible media build
path, and manifest-driven presentation. It does not begin the Wave 5
editorial/API-currentness pass or deployment.

### Recording selection and production

- The initial published set contains exactly two recordings. `homepage/continuum`
  moves one fixed health-check dataset through quiet, live pending, expanded,
  and final detailed states. `apps/focus_form` replays genuine keyboard focus,
  capture, text entry, navigation, and submission on the tier-qualified demo.
- The responsive-width candidate was rejected because its 120-column state was
  clipped by the candidate viewport and its sequence did not yet prove enough
  beyond the existing static width examples. Harmonograph and Mandelbrot were
  rejected because the 520px candidate viewport clipped their mandatory live
  cost meters; either requires a new capture at least 620px high before it can
  be considered for publication.
- Hidden setup frames are removed explicitly at raw frame 20. The homepage MP4
  is 702×468, 60fps, 472 frames, and 7.866667 seconds; its poster selects encoded
  frame 420. The focus-form MP4 is 766×450, 60fps, 278 frames, and 4.633333
  seconds; its poster selects encoded frame 230. The historical inspection of
  first, middle, last, and poster frames reported no shell noise, clipping,
  illegible color, or cell/glyph defect. **2026-09-26 correction (WEB-001):**
  preparation evidence, confirmed by the Fable 5.1 HIGH review of checkpoint
  `5ae9062`, shows a visible `>` shell prompt in homepage encoded frames 0 and
  471 and in the published poster. The historical blanket "no shell noise"
  claim is therefore incorrect. All MP4/PNG bytes are preserved; accepting the
  prompt or authorizing a re-recording remains an owner decision, not new media
  acceptance. Native H.264 browser playback remains unverified.

### Recipe, manifest, and drift boundary

- `tools/recording_recipes.py` is the explicit curation boundary. Demo targets
  must use CatalogV1's tier-qualified identity; homepage targets use an explicit
  `homepage/{slug}` identity. No demo/media/specimen relationship is inferred
  from filenames or source equality, and CatalogV1 remains unchanged.
- `tools/record_media.py` reuses the repository's VHS workflow honestly: VHS
  emits text frames at the declared viewport and frame rate, then ffmpeg encodes
  MP4/WebM/GIF output. This avoids VHS's direct-video 25fps cap. The builder
  validates a contiguous raw-frame inventory, applies the declared trim, caps
  the encoded frame count, and extracts the poster from the exact declared
  post-trim frame.
- `web/src/generated/media.json` is a separate deterministic MediaManifestV1.
  Drafts are validated but not published. Published records require real recipe,
  video/GIF, and poster files; their duration must agree with frame count and
  frame rate. Optional static fallback IDs are checked against `PANELS` when
  present. Both accepted records deliberately use `fallback_specimen_id: null`:
  the homepage retains its nearby generated continuum, while the focus detail
  retains its poster, behavior description, source, and runnable commands.
- Media emission and exact comparison are part of `tools.outputgen.py`, so stale
  metadata, missing assets, invalid identities, invalid curated specimens, or a
  mismatched generated manifest fail the existing output-generation gate.

### Website integration, cleanup, and accessibility

- The homepage consumes only the explicit `homepage/continuum` manifest record.
  The focus-form detail consumes only the exact `apps/focus_form` record; the
  other 47 demo details contain no recording placeholder or inferred media.
  Related guide demos now link to canonical tier-qualified detail routes while
  retaining separately labeled source links.
- `Recording.astro` uses native controls with `muted`, `playsinline`, and
  `preload="metadata"`; it never autoplays. The manifest description is visible,
  the poster remains useful without playback, no audio track means no fabricated
  captions, and visible fallback guidance points to the page's remaining static
  evidence. Reduced-motion emulation stays paused on the poster.
- Keyboard replay reaches both video controls, and `:focus-visible` produces a
  2px yellow outline. Heading/figure semantics use a direct-child `figcaption`.
  Exact 1440×1000 and DevTools-emulated 390×844 probes report document
  `clientWidth === scrollWidth` on the homepage and focus detail; intentionally
  wide homepage specimens retain only local scrolling.
- The now-unimported `MediaFallback.astro` and its dead CSS were removed after
  `rg` and a successful build. `PaintedSurface.jsx` remains because the
  compatibility walkthrough imports it, `MediaPlaceholder.astro` remains for
  the prototype route, and the shared color/type CSS remains part of the shell.

### Gate verification and open edges

- The full `./dev check` staircase passes, including 3,363 tests in the
  single-process cohesion tier, output generation, and docs checks. Focused
  media/catalog/reference tests pass (29 tests), `npm run build` emits all 73
  routes, `git diff --check` passes, and a generated-site audit resolves 1,031
  internal `href`/`src` references with zero missing pages, fragments, or assets.
- The media identity/asset audit finds exactly two unique declared records and
  all four published assets. Built markup contains two videos, no autoplay, and
  no fabricated caption tracks. Compatibility `/walkthrough/*` and `/docs/*`
  routes remain buildable.
- Reviewed production frames live under `/tmp/painted-web-wave4-sol/`. Exact
  page, scrolled recording, keyboard-focus, and reduced-motion/no-video evidence
  lives under `/tmp/painted-web-wave4-terra/`. These are review artifacts, not
  repository assets.
- No pattern or showcase recording is published in this first set; the rejected
  candidates above are explicit omissions. The inherited Wave 2 guide/API
  currentness debt remains open for Wave 5: outdated primitive excerpts, the old
  `truncate` ellipsis default, and the legacy renderer/`CliContext` guide shapes.
  Wave 5 is not started or authorized by this checkpoint; deployment remains a
  separate user-approved action.

## Implementation waves

Only the root agent merges judgment-heavy decisions. Agents should not concurrently
edit the same files. Each work package ends in a clean handoff with changed files,
commands run, unresolved choices, and screenshots or generated artifacts where
visual review is required.

### Wave 0 — baseline and contracts

Owner: root agent

- Re-read this plan after compaction and inspect current git status.
- Capture desktop and mobile screenshots of the existing homepage, walkthrough,
  reference, and one doc-IR page.
- Record baseline build output and route list.
- Decide whether route migration uses redirects, compatibility pages, or preserves
  old slugs for the first release.
- Establish a short acceptance checklist and freeze shared types/JSON fields before
  delegating implementation.

Gate: no implementation begins until the manifest boundary and first-release route
set are explicit.

### Wave 1 — parallel foundations

#### Sol package A: catalog and generation architecture

Likely files: `src/painted/_demo_discovery.py`, `tools/outputgen.py`, new focused
tooling modules, generated JSON under `web/src/generated/`, relevant tests/docs.

Deliver:

- A proposed and implemented website manifest schema.
- Generation from existing first-party demo/specimen declarations.
- Stable relationships for tier, command, description, source, and available
  specimen/media fields.
- Drift checking integrated into the existing outputgen tier.
- Unit or cohesion tests that prevent demo inventory divergence.

Constraints:

- Do not redesign page markup or global CSS.
- Do not create a second demo-discovery authority.
- Keep generated files deterministic and reviewable.

Root review: schema semantics, ownership boundary, compatibility with future guides,
and whether every field is earned by a current consumer.

#### Terra package A: site shell and design prototype

Likely files: `web/src/layouts/`, `web/src/styles/`, new reusable Astro components,
and a prototype route that does not replace the live homepage yet.

Deliver:

- Responsive shell with Learn / Guides / Demos / Reference navigation.
- Shared page-header, specimen, media, card, and cross-link primitives.
- A homepage prototype using existing generated specimens and a media placeholder.
- Desktop and mobile screenshots.

Constraints:

- Do not edit generator or discovery code.
- Keep JavaScript optional; use Astro and CSS unless behavior requires an island.
- Preserve JetBrains Mono glyph coverage and exact cell-grid rendering.
- Do not permanently remove the current homepage before root visual review.

Root review: hierarchy, density, visual tone, mobile overflow, and whether the design
feels like a website made with Painted rather than a terminal-themed template.

### Wave 2 — navigation and primary experiences

Starts only after root accepts the Wave 1 schema and shell.

#### Sol package B: Learn and guide publishing

Deliver:

- `/learn` landing and the two progressive spine representations.
- A guide index driven by declared metadata.
- A reusable guide layout with prerequisites, applicable altitude, related demos,
  and next/previous progression.
- Migration of existing guide content without duplicating its source of truth.
- Incorporation or routing of the existing generated doc-IR pages.

Constraints:

- Preserve semantic HTML for prose.
- Figures that claim Painted output must use generated fragments.
- Avoid rewriting all guide prose during the structural pass; flag stale content
  for root editorial judgment.

Root review: pedagogy, naming, sequencing, cross-links, and conceptual accuracy.

#### Terra package B: homepage implementation

Deliver:

- Final homepage using the accepted shell.
- Smaller wordmark and concise first-screen product statement.
- Real-media component with poster, motion preference, accessible fallback, and
  no autoplay behavior that harms usability.
- Monotonic continuum from actual generated fragments.
- Capability preview and four destination entries.
- Removal of the cosmetic React surface from homepage usage after the recording
  path is functional.

Constraints:

- Reuse shared components accepted in Wave 1.
- Do not hand-copy generated terminal markup.
- Keep the page useful when video is unavailable or reduced motion is requested.

Root review: final copy, choice of hero recording, viewport composition, and removal
of any repeated provenance/apology language.

### Wave 3 — demos and reference

#### Terra package C: demo gallery and detail pages

Deliver:

- `/demos` grouped by learning role: primitives, patterns, apps, examples, showcase.
- Filters or compact navigation only if the catalog size demonstrates a need.
- Detail pages with command, source, related concepts, static output, recording,
  and controls where metadata exists.
- Responsive media presentation and poster loading.

Root review: which demos deserve recordings, editorial ordering, and whether the
gallery teaches the tier distinctions without exposing test-infrastructure jargon.

#### Sol package C: reference coverage and generation

Deliver:

- Capability-oriented reference taxonomy replacing Components/Colors/Spacing/Type/
  Brand as the primary grouping.
- Coverage report against the families listed above.
- Generated data feeding reference cards and links.
- Static specimens for high-value missing capabilities where the existing tooling
  can produce them honestly.
- Explicit omissions for capabilities that require motion, events, or prose rather
  than fabricated static output.

Root review: public API boundaries, completeness claims, grouping, and which missing
specimens are worth maintaining.

### Wave 4 — recording set and integration

Owner: root agent with bounded Terra/Sol follow-ups as needed.

- Choose a small initial recording set; do not record every demo.
- Produce the homepage continuum recording first, then selected pattern/app/showcase
  recordings.
- Inspect representative frames for color, clipping, dimensions, and meaningful
  motion.
- Wire actual media metadata into the manifest.
- Remove dead React/CSS assets once nothing imports them.
- Resolve legacy routes and internal links.
- Run full visual, accessibility, generated-output, and build review.

Suggested initial media set:

1. Homepage: one dataset across quiet/default/verbose/live/interactive modes.
2. Pattern: responsive or fidelity.
3. App: focus form, layers, or widgets.
4. Showcase: harmonograph plus one of starmap/raymarch/mandelbrot.

Gate: recordings must show a capability that static HTML cannot. Decorative motion
alone does not justify an asset.

### Wave 5 — polish and release readiness

Owner: root agent

- Editorial pass for terminology shared with README and public API.
- Verify install commands, demo commands, source links, and API names.
- Audit keyboard navigation, landmarks, focus visibility, captions, reduced motion,
  and contrast.
- Test at representative narrow, tablet, and desktop widths.
- Confirm no fixed cell specimen silently overflows its intended container.
- Check route metadata, titles, descriptions, favicon, social preview, and 404.
- Run the repository's relevant Python gates plus `npm run build` in `web/`.
- Review generated diffs and ensure no hand-edited generated artifact exists.

Deployment is a separate user-approved action and is not implied by this plan.

## Orchestration protocol

After compaction, the root agent should use agents in waves rather than opening all
work at once.

1. Root restores context from this file, inspects the worktree, and completes Wave 0.
2. Spawn Sol A and Terra A concurrently with narrow file ownership.
3. Review both outputs locally; root makes or requests corrections before integration.
4. Spawn Sol B and Terra B concurrently only after shared contracts are stable.
5. Continue through Waves 3–5, reusing an existing agent for follow-up when its
   context is valuable and its file ownership remains coherent.

Agent prompts must include:

- the exact work package and non-goals
- files or directories the agent owns
- files it must not edit
- required verification commands
- expected handoff format
- instruction to preserve unrelated user changes

The root agent retains:

- information architecture and naming decisions
- public product claims and editorial voice
- visual acceptance and choice among prototypes
- schema approval and source-of-truth boundaries
- cross-package integration
- final tests, cleanup, and completion judgment

Sol should preferentially receive work involving Python architecture, generation,
schema invariants, drift gates, and cross-layer integration. Terra should
preferentially receive Astro components, layouts, responsive styling, page assembly,
and bounded content presentation. Either model may receive a corrective task when
the work is concrete and the root supplies the judgment already made.

## Verification matrix

| Area | Required evidence |
|---|---|
| Generated truth | `outputgen --check` or the repository command that contains it |
| Python changes | focused tests plus the relevant `./dev check` tiers |
| Web compilation | `npm run build` from `web/` |
| Routes | generated route list and internal-link check |
| Desktop visuals | screenshots of home, Learn, Guides, Demos, Reference |
| Mobile visuals | the same key routes at a narrow viewport |
| Cell fidelity | box drawing, wide glyphs, fills, wrapping, and horizontal overflow inspected |
| Media | poster, fallback, reduced motion, dimensions, color, and meaningful frame progression inspected |
| Accessibility | landmarks, heading order, keyboard operation, visible focus, captions/labels |
| Content integrity | commands and API names verified against current code |

## Completion criteria

The redesign is complete when:

- The first viewport communicates the product and shows genuine Painted behavior.
- No public page relies on the cosmetic PaintedSurface recreation.
- Learn, Guides, Demos, and Reference are all reachable and meaningfully populated.
- The two learning spines and orthogonal guides cross-link coherently.
- Demo and reference catalogs consume generated authoritative metadata.
- Static output, semantic docs, and recordings use their appropriate honest lanes.
- The capability audit has no silent omissions; deferred items are recorded.
- Desktop/mobile visual review and relevant build/test gates pass.
- The root agent has completed a final editorial and architectural review.

## Deliberate non-goals for the first release

- Running a true interactive terminal emulator in the browser.
- Recording every demo.
- Building a bespoke API page for every exported symbol.
- Rewriting all existing documentation before the new structure is proven.
- Adding search before route structure and content metadata stabilize.
- Deploying the site without an explicit deployment request.
