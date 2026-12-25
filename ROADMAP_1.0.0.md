# painted 1.0.0 roadmap

## What 1.0 promises

1. **Tell painted what your data is, and you get the command line.** A dataclass and a
   function that finds them are the whole declaration (`docs/THINGS_DESIGN.md`).
2. **A renderer you write is written once.** It returns a `Block`, and it's the same one
   printed, live, and full screen (`docs/RENDER_MODEL.md`).

The second came first and has shipped. The first was found while using it, and two parts of
it are built: `painted.meaning`, and the pictures that read it (`docs/PICTURES_DESIGN.md`).
1.0 waits for the first
three slices of the rest: freezing the API before them would freeze the wrong front door.

What stays outside 1.0 is the TUI application spine: keymap grammar, gesture maps,
composition batteries. 1.0 proves that a renderer *survives* every delivery; 1.x makes
interactive *applications* pleasant to build.

## How to read this

- **Milestones are changes of contract; versions are checkpoints.** The numbers are targets.
  They stretch, so that releases don't swell.
- **Tools that use painted set the pace.** Evidence from them moves a milestone. A tool that
  prints today, one with commands, and one that streams or takes keys are each needed before
  the freeze.
- **No build without a ratified design doc.** Where one exists, it's amended. A new one waits
  for its evidence.
- `CHANGELOG.md` says what shipped. This says what's next.

## Shipped

| Milestone | Release |
|---|---|
| 0. Ratify the render model | docs only (2026-07-11) |
| 1. Make its laws executable | 0.10 |
| 2. The semantic tree: `Doc` and its publisher | 0.10 |
| 3. Try it in a real tool | evidence only |
| 4. The renderer contract, `(data, fidelity, width) → Block` | 0.11 |
| 5. The capability vocabulary | 0.12 |
| 6. The interactive host rung | 0.13 |
| 7. Nothing is left out without saying so | 0.14 |
| Usability, demos and the site | 0.15 |

## Next: release what main has — **0.16**

Main holds the rebuilt text and layout floor, argcomplete, `painted.meaning`, `Table`, `Tree`,
`Chart` and `Flame` in place of the lenses, and help that says what to type. Several of these break something,
and each says how to migrate. It goes out before `run` starts, so that real tools use
`painted.meaning` first.

From the site, none of which blocks it: a 404 page, social preview tags, a real surface on
`/walkthrough` where there is a mock, `prototypes/home` out of the build, and a homepage
recording with no shell prompt in its first and last frames (accept it or record again).

## Milestone 8: `run` — **0.17 to 0.19**

Slices 1 to 3 of `docs/THINGS_DESIGN.md` §10. Each is reviewed and gated by itself.

1. **Ask.** `services degraded over 100ms`: the words, one answer, unknowns, JSON and
   pictures. Before it starts, §8 is settled: a quiet word never hides a failure, and *not
   finished* isn't *unknown*. So is rule 4 of `VOCABULARIES_DESIGN.md` (§9).
2. **Watch.** Live, waiting, and `-q`/`-v`/`-vv`.
3. **Do.** Verbs: look, plan, approve, do, receipt.

Done when two real tools have a front door that is only their dataclasses and finders, and
neither needed `run_cli` for more than a picture.

Slices 4 and 5 (`-i`, keys, an answer placed in your own app; money, trees, lists you keep,
logs, the browser) add to it without changing it. They can come before or after 1.0.

## Milestone 9: Baselines and boundaries — **0.20**

Measure the stable pipeline and enforce the package structure that adoption
revealed — before the teaching pass describes either.

Performance (baseline, not optimization — the model's §6 defers budgets):

- Scenario baselines: cold imports, help, completion; domain state → content
  Block at multiple Fidelity levels; realistic composition trees; plain /
  ANSI / HTML / structured serialization; sparse and full Buffer diffs; host
  viewport composition; key input → flushed frame; representative large
  table, tree, traceback, dashboard.
- Record median and p95 latency, peak allocations, output bytes and write
  counts, changed-cell counts, frames over the live budget.
- Deterministic structural gates where timing gates would be unstable:
  completion imports no renderer or TUI modules (pinned);
  unchanged frames emit no cell writes; one-shot delivery uses a bounded
  write count; live delivery does not accumulate obsolete frames; lower
  Fidelity avoids optional computation where the application permits.

Boundaries (coupling observed during adoption, not a speculative layout):

- Classify every package-root module by architectural responsibility.
- Replace the unrestricted root-layer exemption with explicit dependency
  rules.
- Extract a delivery subsystem only if host work created another sanctioned
  cross-layer seam.
- Preserve public facades; update the architecture module map and validate
  it against the filesystem.

If schedule pressure forces a cut, the scenario-baseline half trails to the
RC; the structural gates and dependency rules do not.

Exit criteria:

- 1.0 has a recorded scenario baseline and a repeatable comparison process.
- Inappropriate dependencies cannot hide in package-root modules.
- No representation rewrite is undertaken for speculative performance.

## Milestone 10: Teach it — **0.21**

The docs edition, and slice 6 of `docs/THINGS_DESIGN.md`: the README and a cookbook start
at `run`, with every output real.

Work:

- One progressive guide: say what your data is → ask for it → draw it your way → watch it
  → act on it. The renderer in it stays the same throughout.
- Teach semantic renderer, content Block, host, and delivery frame before
  subsystem vocabulary.
- Single-source or generate the glossary (RENDER_MODEL §7 Q6) to prevent
  drift between the model, the consumer guide, and the site.
- Document the structured-format fork from the Block path, the doc-IR
  sibling-realization path, and the dual allocation contract with static,
  dashboard, and scrolling examples.
- Component height semantics declared per component by docstring convention
  (§7 Q4, the cheap resolution — a typed vocabulary stays deferred).
- Revisit every existing design doc with the same thoroughness that produced
  it — FIDELITY, COMPLETION, DIAGNOSTICS, ERRORS, VOCABULARIES, REFS, PAINT,
  PROMPTS, LIVE_DELIVERY, MOUSE, and the pattern docs — reconciled to the
  ratified model's vocabulary. The docs' job is prose that describes the
  library; provenance lives in the store.

Exit criteria:

- A fresh reader identifies the progressive renderer model without
  prompting.
- The tools that use painted reuse renderers across delivery levels.
- Consumer feedback no longer exposes an unmodeled host or renderer input.

## Milestone 11: Freeze the public contract — **1.0.0rc**

Audit every exported and documented name before the release candidate.

Decide and document:

- Stable public names and canonical import paths, `painted.meaning` and `run` included; whether any CLI or TUI
  APIs remain experimental, and whether unstable APIs move under an explicit
  experimental namespace.
- Removal of deprecated `show()` at the pre-declared 1.0 boundary.
- Removal of the pre-declared **id→ref deprecation aliases** from 0.7.
- Exception, exit-code, stream-discipline (stdout/stderr, closing the open
  thread), and terminal-restoration contracts.
- Typing guarantees and `py.typed` coverage.
- Supported Python versions, wheel contents, installation behavior.
- Compatibility policy for documented CLI and TUI APIs — a conventional 1.0
  does not remove or rename documented public APIs in a minor; any namespace
  retaining weaker compatibility is narrow and explicit.

Exit criteria:

- Every documented public name has an owner and stability classification.
- Both pre-declared removals are complete; grep loops/siftd/hlab first
  (consumers pin published painted).
- Public signatures match the progressive renderer model.
- No alpha-era compatibility language contradicts the 1.0 policy.

## Milestone 12: Release candidate and release — **1.0.0**

Ship at least one release candidate and exercise it in painted, loops, and
the external-style reference applications.

Release gates:

- The complete `./dev check` gate passes; built-wheel installation and
  import tests pass in clean environments; supported Python versions pass
  CI.
- Cross-host renderer equivalence tests pass.
- Terminal restoration, resize, and viewport tests pass.
- No silent in-place tearing remains.
- Performance baselines reviewed and recorded.
- README, guides, API reference, compatibility policy, and changelog agree.
- No unresolved 1.0-blocking deprecations remain.

After the RC has been exercised by the reference consumers, publish 1.0.0.
From then on, changes to the render model are explicit amendments to its
laws.

## Explicitly deferred beyond 1.0

The following do not block 1.0 without additional consumer evidence:

- The TUI application spine: keymap-as-data grammar, gesture maps,
  composition batteries (sectioned lists, suspend/resume).
- A public `RenderContext` type.
- Programmatic achieved-Fidelity reporting or a `RenderResult` type.
- A typed universal component-height vocabulary.
- General virtualization for unbounded subjects.
- A bidirectional replacement for `Surface.emit()`.
- Mark-persistence (marks surviving into artifacts as refs do — pressure
  toward one general cell-annotation channel; dissolution-test when it
  lands).
- `to_markdown` and further doc-IR publishers.
- Comprehensive namespace or package reorganization beyond enforced
  boundaries.
- Native acceleration, packed Cell storage, or other speculative
  representation changes; a universal 60 fps guarantee.
