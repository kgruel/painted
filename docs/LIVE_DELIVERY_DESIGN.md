# Live Delivery — the two-tier contract and the alt-screen LIVE path

**Status: IMPLEMENTED 2026-06-10** (branch `stream-surface`). The contract
below is realized by `cli/stream_surface.py` (the `StreamSurface` adapter) and
the `live_delivery` knob on `run_cli`/`CliRunner`. The §5 open questions are
settled in §7. This document remains the rationale of record.

## 1. The contract

Two delivery tiers for live output, discriminated by *where the output lives*:

| Tier | Mechanism | Lives in | For |
|------|-----------|----------|-----|
| **Ephemeral liveness** | `InPlaceRenderer` (normal screen, relative cursor) | the scrollback | spinners, progress bars, short-lived status — anything where the final state belonging to terminal history is the point, and nobody scrolls mid-run |
| **Sustained animation** | Surface machinery (alt screen, absolute addressing, per-cell diff) | its own screen | long-running animated views — anything a user might watch, background, scroll past, or split around |

`run_cli`'s LIVE mode currently always uses InPlaceRenderer. The change: give
LIVE an alt-screen delivery path for sustained streams, with a **final-frame
deposit** — on finish or `q`, the last frame is printed to the normal screen
as static output. Smoothness of the alt screen, scrollback persistence of
in-place. Both halves are already proven in the codebase (see §3).

## 2. Why (the evidence trail, compressed)

Four field rounds against flickering `--live` demos (ghostty, macOS), each
fix measured and insufficient until the mechanism was found:

1. **Blank-phase clear+redraw** — InPlace erased the whole region before
   redrawing; line-buffered stdout flushed per newline (h+ partial writes per
   frame). Fixed (`49ae3da`): overwrite-in-place, one atomic write, DEC 2026
   sync wrap. Flicker reduced, not gone.
2. **Full-frame rewrites** — every row rewritten every frame. Fixed
   (`0b515f7`): row-diffing, unchanged rows become cursor hops. Life frames
   dropped ~45% in bytes. Flicker *still* largely unchanged.
3. **Renderer differential** (`ae3f3e1`): the same `_render` delivered via
   Surface (`life.py -i` / `donut.py -i`) is glass-smooth, foreground and
   background. Delivery indicted.
4. **Mechanism isolated (field repro)**: `--live` + *scrolling during the
   run* reproduces tearing/banding on demand; window arrangement is
   irrelevant. Normal-screen relative addressing ("cursor up N from where I
   was") breaks when the viewport moves: writes land on wrong visual rows
   and disturbed regions repaint. Stacked ghost frames in scrollback are the
   same failure (cursor-up can't reach over scrolled content; the renderer
   reprints). The alt screen is **structurally immune** — no scrollback, no
   relative anchor.

Conclusions that bound the design: write *content* was never the lever
(rounds 1–2); per-cell granularity in InPlace would not fix the repro (the
coordinate system is the defect, not the byte count); the DEC 2026 wrap is
kept (free, correct) but is not load-bearing for this problem.

## 3. What already exists

- `demos/showcase/life.py` / `donut.py` `_run_interactive()` — hand-rolled
  versions of exactly this delivery: a `Surface` subclass whose `update()`
  advances pure state, `render()` paints `_render(ctx, state)` at (0,0),
  `q` quits / space pauses. The generic path replaces these hand-rolled
  handlers; they are the acceptance fixture.
- `CliRunner._run_live` (`src/painted/cli/runner.py`) — the current LIVE
  dispatch: streams `fetch_stream` through InPlaceRenderer (TTY) or prints
  the final frame (non-TTY). The non-TTY branch is untouched by this design.
- `tui/Surface` — alt screen, keyboard, per-cell diff render, `fps_cap`.
- `finalize()` semantics on InPlaceRenderer — the deposit concept already
  exists there; the alt-screen path generalizes it ("leave the last frame
  behind on the normal screen").

## 4. The design

A generic stream-consuming Surface (working name `StreamSurface`), private to
the cli package:

- Hosts the app's `fetch_stream()` as an asyncio task alongside `Surface.run()`.
  Each yielded state is stored and `mark_dirty()` is called; `render()` paints
  `render(ctx, state)` at (0,0). The *stream* paces state (it already sleeps);
  `fps_cap` only bounds repaint.
- Keys: `q`/ctrl-c stop; `space` pause is nearly free (stop consuming the
  iterator) — include it.
- On exit (stream exhausted or quit): leave the alt screen, then
  `print_block(render(ctx, last_state))` to the normal screen — the deposit.
  Exhausted-stream behavior should match today's `--live` end state.
- `CliRunner._run_live` chooses delivery per §5(a); everything else
  (`detect_context`, JSON short-circuit, plain pipes) is unchanged.

**The single-renderer substrate (deferred, separate refactor):** Surface's
buffer diff and InPlace's row diff are two implementations of one damage
engine. Unifying them (damage computation in core; deliveries translate
damage to absolute-alt-screen vs relative-scrollback writes) is real but is
NOT required for this change and should not ride along. *(Buried 2026-06-10
— see §9; the dissolution test failed on inspection.)*

## 5. Open questions for the implementer

(a) **How does LIVE choose its delivery?** The discriminator is exclusivity:
    in-place liveness composes with other stdout (logs above a status line);
    alt screen takes the terminal over. Duration can't be known a priori.
    Recommendation: an explicit knob on `run_cli` (e.g.
    `live_delivery="inplace" | "surface"`, default `"inplace"` for
    back-compat), demos opt in. A `--live=surface` CLI spelling or similar
    is possible but probably over-exposed. Settle with the user.
(b) **Deposit fidelity** — deposit the last frame at the *current* zoom and
    width? (Recommendation: yes, exactly what was on screen.)
(c) **live.py (health checks)** — short stream; works fine on either path.
    Leave it on inplace unless the user wants otherwise; it is the canonical
    "ephemeral" citizen.
(d) **Does Surface want the DEC 2026 wrap too?** Cheap to add at its flush
    point; orthogonal, do it if trivial.

## 6. Acceptance

- `life.py --live` / `donut.py --live` (opted into surface delivery): smooth
  under backgrounding AND under the scroll repro (structurally — alt screen
  cannot be scrolled into); final frame present in scrollback after exit.
- The demos' hand-rolled `-i` handlers replaced by (or reimplemented over)
  the generic path — `-i` and `--live` may well converge to the same
  delivery, differing only in default interactivity affordances.
- `tests/smoke/test_demo_liveness.py` untouched and green (it exercises
  `_fetch`/`_render`, not delivery).
- Existing InPlaceRenderer laws (`tests/unit/test_inplace_renderer.py`)
  untouched and green — InPlace itself does not change.
- Full `./dev check` green.

## 7. Resolutions (implementation)

- **(a) Delivery selector** → an API knob, `run_cli(live_delivery="inplace" |
  "surface")`, default `"inplace"`. No end-user CLI spelling — the app author
  knows whether a stream is ephemeral or sustained; the user shouldn't have to.
  `_run_live` takes the surface path only on a real TTY (`is_tty and use_ansi`);
  pipes / forced-plain fall through to the in-place non-TTY branch unchanged.
- **(b) Deposit fidelity** → the last frame is rendered at the current ctx
  (zoom + width) on the normal screen after the alt screen is torn down.
- **(c) `live.py` (health checks)** → left on inplace; the canonical ephemeral
  citizen. `life.py` / `donut.py` opt into `"surface"`.
- **(d) DEC 2026 wrap on Surface** → already present, and always was: the
  writer's `write_ops` has wrapped every op batch in `?2026h`/`?2026l` since
  the initial commit, and both of Surface's flush paths (cell diff via
  `write_frame`, scroll-optimized via `write_ops` directly) go through it.
  The round-1 fix (§2) only caught InPlace up to what Surface's writer
  already did. Nothing to add; the open question was answered before it was
  asked. (Corrected 2026-06-10 — the original resolution said "deferred"
  without checking.)
- **Placement** → `StreamSurface` subclasses `tui.Surface` and lives in `cli/`.
  The CLI framework orchestrates both live tiers, and it sits above `tui` (§8,
  amended 2026-12-21). The import is lazy (inside `_run_live_surface`), so
  `import painted` never pays for tui.
- **`-i` / `--live` convergence (§6)** → realized. With `live_delivery=
  "surface"`, INTERACTIVE falls through to the alt-screen live path, so `-i`
  and `--live` deliver identically. The demos' hand-rolled `LifeSurface` /
  `DonutSurface` handlers are deleted. (This also fixed a latent bug: those
  handlers bound pause to `"space"`, but the keyboard reports the spacebar as
  `" "`, so pause never worked; `StreamSurface` binds `" "`.)

## 8. The delivery gauge (follow-up, ratified)

Moving sustained streams onto `StreamSurface` broke the demos' frame-cost
meter: it measured the stream's yield→resume gap, which equals render+write
only while delivery is *synchronous* with consumption. The surface tier
decouples them (the consumer stores state and marks dirty; the render loop
repaints), so the gap honestly reads ~0 — the structural win of the tier,
and the death of that vantage point.

Resolution: **the framework owns the measurement** (`cli/live_meter.py`,
`LiveMeter`), behind an author knob: `run_cli(live_meter=True)`, default
off. Like `live_delivery`, instrumentation is the app author's choice — it
changes the output, so it is never implied, and downstream apps' live
output is byte-stable across the upgrade. When opted in, both tiers dress
every outgoing live frame with a `cost_meter` row — the in-place loop
times render+write around each frame; `StreamSurface` times
`render()`→`_flush()`. Consequences of the dissolution:

- **The budget is measured, not declared**: the median inter-frame period.
  "Did delivery fit inside the frame it was delivering?" self-calibrates to
  any cadence — 30fps animation (~33ms) or a 2s-cadence status script.
- **The gauge row is reserved (blank) from frame one**, so the dressed
  height never shifts when samples arrive (the pinned-window lesson).
- **Demos/apps carry no measurement code** — no `frame_ms` state, no
  `perf_counter` choreography. Any `fetch_stream` app gets the gauge for
  one keyword; the final deposit carries the run's last reading.
- **The gauge renderer is views' public `cost_meter`**, imported lazily by
  `live_meter.py`. Pipes and static output are never dressed — there is no
  delivery being measured.

**Layering (amended 2026-12-21, ratified Kyle): `cli` is the top layer.** It may
import anything in painted, and nothing in painted may import it:

    core < library (views, delivery, diagnostics) < tui < cli < painted's own command

This replaces the seam tripwire of 2026-06-10, which forbade `cli → views` and
`cli → tui` with a two-entry allowlist (`_CLI_SEAMS`) and answered a third
crossing with "re-layer, never relax". Three more crossings did arrive, `host`,
`_transcription` and `_prompt_cell`, and each was placed at the package root,
where the check did not look. The allowlist stayed at two while the crossings
reached five. The order above has no exceptions and classifies every module,
root ones included, so a crossing has nowhere to hide. Gated by
`test_layers_import_only_downward`.

## 9. Deferred items closed (2026-06-10)

Both §4/§7 deferrals are resolved without code; recorded here so the debt
doesn't outlive its premise.

**DEC 2026 on Surface** — never deferred work, just an unverified fact. See
the corrected §7(d): the wrap has lived in `write_ops` since the initial
commit, so Surface frames were always synchronized.

**Single-renderer unification — BURIED (dissolution test failed).** The
"one damage engine, two deliveries" framing assumed the *diff* was the
shared substance. It isn't:

- The diff is already shared where it matters: `Buffer`, `CellWrite`,
  `Buffer.diff`, and the op→ANSI translation all live in *core*. InPlace's
  row-diff is ~25 law-pinned lines; that's all unification would delete.
- The translation discipline is the real substance, and it does not unify.
  `write_ops` positions absolutely (legal on the alt screen); the normal
  screen has only a relative anchor, so a unified InPlace would need a
  second translator (relative CUU/CUD motion, its own cursor tracking,
  wide-char and style-run edge cases, its own laws). Accretion wearing a
  dissolution costume.
- It fixes nothing: round 4 (§2) proved granularity was never the lever —
  the normal screen's coordinate system is the defect, and no damage engine
  repairs relative addressing under scroll. The two-tier contract already
  routes every high-churn stream to Surface; InPlace's remaining domain is
  spinners and short status, where row grain is the right grain (a cursor
  hop *is* a row operation).

What survives of the idea: if consistency between deliveries ever feels at
risk, the cheap unification is a shared *delivery-equivalence law* — same
frame sequence, same final screen content on both paths. Unify the spec,
not the implementation. Revisit trigger: InPlace growing sustained-composition ambitions
(multi-region dashboards on the normal screen), where per-cell damage
starts paying. Not on the roadmap.

## 10. Oversized frames — the declared behavior (0.10, ratified)

The render-model audit's tearing finding (RENDER_MODEL §7 Q2b): relative
cursor addressing cannot repaint rows already released to scrollback, so a
live frame that scrolls the viewport tears on the next redraw — and tearing
*silently* is the one answer the model forbids. The declaration, ratified
2026-07-11 (Kyle, rode roadmap Milestone 2):

**`InPlaceRenderer` clips with evidence.** On a TTY, `render()` fits each
frame to `rows − 1` lines, because the cursor rests on the row below the frame:
a taller frame scrolls the terminal by one, and the next redraw starts a row too
low. The top `rows − 2` frame rows survive and a dim evidence row — `… +N rows`
(ambient icon set, so it degrades to ASCII) — takes the frame's last line.
(Corrected 2026-12-22: this said the frame may fill all `rows`, and the code did
that, so every clipped frame lost a row and showed another twice.) The loss is marked, never silent, and a mid-run resize
degrades gracefully instead of tearing or crashing. Law-6 ownership holds:
the delivery is viewporting natural-height content, so the delivery owns the
evidence (primitives stay silent by contract).

Boundaries of the declaration:

- **`finalize()` deposits the Block it is handed, unclipped.** For
  natural-height input the final frame belongs to terminal history and nothing
  repaints after it, so there is no tearing hazard and no reason to lose content
  — the deposit is the point of this tier. Under the dual allocation contract's
  *offered* arm (HOST_RUNG_DESIGN §5), the renderer has already returned an
  `H`-row frame and owns evidence for what it omitted; finalize deposits that
  `H`-row Block unchanged and does **not** resurrect the semantically omitted
  content at deposit time. Either way `finalize()` deposits exactly the Block
  passed to it — the viewport clip in `render()` is never applied here. (No code
  change: `finalize()` already writes the Block it is handed verbatim; the "full
  height" phrasing only ever held because live frames are natural-height, and
  the offered arm makes that assumption explicit.)
- **Pipes are never clipped.** A non-TTY stream has no viewport and no
  repaint, so there is nothing to tear; the frame passes through whole.
- **Clipping keeps the head, evidence takes the tail** — reading-order loss,
  the same tail-drop every budget in painted applies (`capped`, `lines`).

Rejected alternatives, for the record: *upgrade to `StreamSurface`* is
structurally unavailable at this layer (`inplace.py` sits below the framework
and may not import `painted.cli` — the law-8 gate; a framework-level upgrade
would be a separate `run_cli` behavior and would swap delivery worlds
mid-run); *refuse* turns a terminal resize into a crash in exactly the
progress/spinner domain this tier exists for; *frame-must-fit as documented
contract* is the forbidden silence wearing prose.

## 11. Giving the terminal back (2026-12-22)

Both tiers borrow the terminal: `InPlaceRenderer` hides the cursor, `Surface` also takes
the alt screen, mouse reporting and raw input, and a prompt takes the cursor and raw
input. Whoever has the terminal next finds it as painted found it, wherever the program
stops. `specs/terminal.spock` is the model of the order; `_terminal.py` is the one
implementation, and `Surface`, `InPlaceRenderer` and `KeyboardInput` all use it.

- **The way back is noted before the change is made**, so no stop falls between them. What
  an interrupted restore leaves is given back as the interpreter exits.
- **A frame that was cut short is ended first**: synchronized output off, style reset. On
  Ctrl-C the terminal itself drops output it hasn't shown yet.
- **SIGTERM, SIGHUP and SIGQUIT restore, then kill.** The process still dies by the
  signal, at once: no `finally` runs, as before. painted handles a signal only while it
  holds the terminal and only if the disposition is the default. A handler the app
  installed runs instead, and one it installs meanwhile is left in place.
- **Ctrl-Z restores, then stops.** After `fg` the modes are taken again; a `Surface` lays
  out and repaints as after a resize, and an in-place region draws its last frame again
  below what the shell wrote. A full-screen job resumed by `bg` is stopped by the system
  before it draws; an in-place one goes on without hiding the shell's cursor.
- **The app's teardown runs before the restore and can't prevent it.** Its error is raised
  afterwards, on the normal screen.
- **A resize is applied inside the loop**, so an error in `layout` or a host-event sink
  ends the delivery like any other. asyncio only logs one raised in a signal callback.
- **A terminal that has closed ends the loop.** Without that, an app that ignores SIGHUP
  waits for ever for a key.
- **Off the main thread no signal is touched**, because Python allows it nowhere else. The
  restore on exit and on exceptions still holds there.

Out of reach: SIGKILL and SIGSTOP; a kill while the main thread is inside a long call into
C, which waits for the call to return; one that lands in the instant before the app itself
starts to wait, which Python handles when the wait ends (painted's own waits are short, and
a second kill always works); and a terminal paused by Ctrl-S, whose screen can't
be written to, so a kill gives up on it after a second.

**An interrupted stream delivers its last frame on every route.** The surface tier deposits
it (§4) and the in-place region keeps it. Piped or `--plain`, where only the last frame is
ever printed, Ctrl-C prints it instead of losing it. The exit code stays 0.

**A closed pipe ends quietly.** In `tool | head -1` the run returns 141, what a shell
reports for a program that SIGPIPE killed, and prints no traceback. After Ctrl-C, which
ends the reader as well, it is still 0.
