---
name: verify-host-adapter
description: Model-check the host viewport adapter's ticket and frame-token protocol with Spock. Use when a change touches `ViewportAdapter.plan`, `publish`, `resize`, the scroll ops, `_token`/`token`/`frame`, `resolve`, `_GenerationId`, `Plan`, or `FrameToken` in `src/painted/host.py`, or `HostViewport._install_generation`/`frame`/`route_click` — or when asked whether the host adapter model is still true to the code.
---

# Verify the host adapter protocol

`specs/host_adapter.spock` is a [Spock](https://github.com/leostera/spock) model of
how a host drives `ViewportAdapter` (`src/painted/host.py`, HOST_RUNG_DESIGN §6). Spock explores
every interleaving of the adapter's method calls, across two pure forks, up to
the bounds below. Tests check the orders someone wrote; this checks all of them.

## The two properties

| Property | In plain words | Harm if it breaks |
|---|---|---|
| `no_regress` | A publish that lost the race never installs older renderer inputs over newer ones. | The screen settles on a stale render with nothing outstanding to replace it. |
| `stale_hits_drop` | `resolve` returns a non-stale hit only against an adapter that maps coordinates exactly as the painted frame did, on any fork. | A click selects a row the user was not shown. |

## Run it

```bash
./dev spec
```

About ten seconds, and cached until the model changes. It is the last tier of
`./dev check`, which skips it when `spock` isn't installed
(`cargo install --locked spock-cli`).

Four models, and exit 0 means each ended as its `expect` says:

- `any_caller` passes — the protocol under any caller its types allow, ticket
  reuse included (the shipped hosts are a subset of these runs).
- three `bug_` models, each with one guard turned off, each fail the invariant
  that guard protects.

To read a shortest failing behavior step by step:
`spock check specs/host_adapter.spock --model bug_token_omits_the_offset`.

## What the model covers

Each model action is one method call on the frozen adapter. The adapter is
pure, so one call is one indivisible step.

| Model | Code (`src/painted/host.py`) |
|---|---|
| `plan(b)` — ticket `Plan { key, base }`, `base` = current generation; mints nothing | `ViewportAdapter.plan` → `Plan(action, key, base)` |
| `plans` never shrinks — any ticket may be published any number of times | `Plan` is a frozen value; nothing consumes it |
| `publish` guard `p.base == old.gid` | `publish`: `if plan.base is not current: return None` |
| `publish` stamp `gid: next_gid, key: p.key`, then `next_gid + 1` | `publish`: `_Generation(key=plan.key, gid=_GenerationId(), …)` — a fresh identity per accepted publish |
| `scroll(b)` — offset moves, generation does not | `scroll`, `page_up`, `page_down`, `home`, `end`, `scroll_to`, `scroll_into_view` |
| `resize(b)` — height moves, generation does not | `resize` |
| `token(a)` — gid, offset, height | `_token` → `FrameToken(generation, offset, height)` |
| `frame(b)` records the painted token | `ViewportAdapter.frame`; `HostViewport.frame` sets `last_token` |
| `stale_hits_drop` compares tokens | `resolve`: `if token != self._token(): return Hit(…, stale=True)` |
| `fork` — a second reference to a frozen value | frozen dataclass; no code |
| `any_caller` — the only passing model | any caller the types allow. `HostViewport._install_generation` (plan and publish in one step, each ticket once) is a subset of these runs, so it needs no model of its own |

**The sync record is `specs/host_adapter.sync.json`**: the covered symbols and a
hash of their ASTs (docstrings and comments excluded). Tier 0 of `./dev check`
fails when the covered code no longer matches it. Run `./dev spec --sync` to
move it forward — only after you have confirmed every row above still describes
the code. A new method that writes the same state belongs in `covered` too.

**Bounds:** 2 forks, 3 renderer-input versions, 3 distinct `Plan` tickets,
4 accepted publishes, 2 distinct Blocks, offsets {0,1}, heights {1,2} — about
7.1 million states.

**Left out, deliberately:**

- The anchor policy and all clamping. `publish` and `resize` may land on any
  offset, a superset of what the code picks, so the two properties hold for any
  anchor policy — but nothing here says the policy picks the *right* offset.
- Region resolution inside `resolve` (content / evidence / padding).
- The `HostEvent` seam (`observed` / `current` tokens).
- Liveness: nothing checks that a host re-plans after a rejected publish.
- `evidence_ref` is not in the token; changing it between paint and click is
  not modelled.

## When your change touches a row in the table

1. Change the model to describe the code as you are leaving it — from the code,
   not from what makes the check pass. If one method now does two things a host could
   interleave, it becomes two actions.
2. Run the check.
3. If `any_caller` fails, replay the behavior it prints against the real code. A step the code cannot take means the model is wrong: fix the
   model. If every step can happen, the code has a bug: report the steps in the
   code's words. Never weaken an invariant or a bound to get a pass.
4. Give a new guard its own `bug_` model that turns it off and expects the
   invariant to fail — a check that can't fail proves nothing.
5. Update the table in this file, then `./dev spec --sync`, in the same change.

## Closed finding: a ticket published twice

A `Plan` is a frozen value nothing consumes, so a caller can publish one plan
twice from the same base. The model (then in TLA+) found:

1. `plan = a.plan(key)` on an empty adapter `a`.
2. `x = a.publish(block_one, plan)` and `y = a.publish(block_two, plan)` — both
   accepted, because `a` is frozen and still sits on the plan's base.
3. `x.token() == y.token()`, so a frame painted from `x` resolved non-stale
   against `y`, through different content.

The identity was minted in `plan()` and carried on the ticket (`Plan.proposed`),
so every publish of one plan stamped the same identity. Fixed by minting the
`_GenerationId` in `publish`, once per accepted publish; `Plan` no longer carries
an identity. Reuse is now harmless. `test_the_viewport_does_what_the_model_does` in
`tests/property/test_host_adapter.py` publishes old plans again.
