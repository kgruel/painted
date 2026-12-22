#!/usr/bin/env python3
"""Gallery Walk — the long gallery, at your own pace.

The companion to the gallery showcase. The showcase is a tour: its pose is a
function of the frame. Here the pose belongs to you, and nothing else changes —
the hall, the light and every work in it come from the same ``view``.

Because each cell of a painting keeps the ref it was hung with, clicking one
means something from anywhere in the room: click a work across the hall and you
walk to it; click a star in the starmap and it tells you which star. Press enter
in front of a work to step inside it, where the wall falls away and the same
renderer gets your whole terminal and as much fidelity as you ask for.

    uv run demos/examples/gallery_walk.py

Keys:
  up/down or w/s     walk
  left/right or a/d  turn
  tab / shift-tab    walk to the next or previous work
  enter              walk up to what is ahead; again to step inside
  click              walk to a work, or name the star you clicked
  m                  floor plan
  v                  inside a work: more detail
  n                  inside a work: its maker's note, if it has one
  esc                step back out
  q                  quit
"""

from __future__ import annotations

import asyncio
import importlib.util
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType

from painted import Block, Fidelity, Style, join_vertical, pad, resolve_ref, use_refs, vslice
from painted.mouse import MouseEvent
from painted.palette import current_palette
from painted.tui import Surface


def _load_showcase() -> ModuleType:
    """Load the sibling showcase in dev checkouts and installed wheels."""
    path = Path(__file__).resolve().parent.parent / "showcase" / "gallery.py"
    name = "_painted_gallery_showcase"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"gallery_walk needs the sibling showcase: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    saved_path = sys.path[:]
    sys.path.append(str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved_path
    return module


g = _load_showcase()

# --- State: where you are, and what you are doing about it ---

_FPS = 24
_STRIDE, _TURN = 16.0, 0.16  # the most one tick may move you, when walking to a goal
_MARGIN = 14.0  # how close you may get to a wall


@dataclass(frozen=True)
class Walk:
    pose: g.Pose
    speed: float = 0.0
    turn: float = 0.0
    goal: int | None = None  # the slot being walked to
    inside: str | None = None  # the work stepped into
    depth: int = 1
    note: bool = False
    plan: bool = False
    said: str = ""  # what the last click found out


def push(walk: Walk, *, speed: float = 0.0, turn: float = 0.0) -> Walk:
    """A step or a turn. Taking the wheel cancels wherever you were being taken."""
    return replace(
        walk,
        speed=max(-9.0, min(9.0, walk.speed + speed)),
        turn=max(-0.09, min(0.09, walk.turn + turn)),
        goal=None,
        said="",
    )


def tick(walk: Walk, count: int) -> Walk:
    """One frame of motion. Returns ``walk`` itself when nothing moved."""
    pose = walk.pose
    if walk.goal is not None:
        there = g.standing(walk.goal, count)
        dx, dy = there.x - pose.x, there.y - pose.y
        away, angle = math.hypot(dx, dy), math.remainder(there.heading - pose.heading, math.tau)
        if away < 0.3 and abs(angle) < 3e-3:
            return replace(walk, pose=there, goal=None)  # exactly there, so the text resolves
        t = min(0.24, _STRIDE / max(away, 1e-9))
        angle = max(-_TURN, min(_TURN, angle * 0.24))
        return replace(walk, pose=g.Pose(pose.x + dx * t, pose.y + dy * t, pose.heading + angle))
    if abs(walk.speed) < 0.05 and abs(walk.turn) < 5e-4:
        return walk if not (walk.speed or walk.turn) else replace(walk, speed=0.0, turn=0.0)
    heading = pose.heading + walk.turn
    x = pose.x + walk.speed * math.cos(heading)
    y = pose.y + walk.speed * math.sin(heading)
    return replace(
        walk,
        pose=g.Pose(
            max(_MARGIN, min(g.length_of(count) - _MARGIN, x)),
            max(_MARGIN, min(g.ACROSS - _MARGIN, y)),
            heading,
        ),
        speed=walk.speed * 0.8,
        turn=walk.turn * 0.7,
    )


def step_to(walk: Walk, slot: int) -> Walk:
    return replace(walk, goal=slot, speed=0.0, turn=0.0, said="")


def neighbour(slot: int | None, direction: int, count: int) -> int:
    """The next stop along: every work, the vacant bay, then the far wall."""
    route = [*range(count + 1), g.EAST]
    if slot not in route:
        return route[0 if direction > 0 else -1]
    return route[(route.index(slot) + direction) % len(route)]


# --- The app ---


class GalleryWalk(Surface):
    def __init__(self) -> None:
        super().__init__(fps_cap=_FPS, enable_mouse=True, on_start=self._open, on_stop=self._close)
        visit = g._fetch()
        self.works = visit.works
        self.walk = Walk(replace(visit.pose, x=60.0))
        self._playing: g.Playing | None = None  # stills until the loop is running

    async def _open(self) -> None:
        self._playing = g.Playing(tuple(work.name for work in self.works))
        await self._playing.open()

    async def _close(self) -> None:
        if self._playing is not None:
            await self._playing.close()

    @property
    def visit(self) -> g.Visit:
        return g.Visit(0, self.walk.pose, self.works)

    def update(self) -> None:
        walk, works = tick(self.walk, len(self.works)), self.works
        if self._playing is not None:
            works = self._playing.look(walk.pose, self._buf.width if self._buf else 98)
        if walk is not self.walk or works is not self.works:
            self.walk, self.works = walk, works
            self.mark_dirty()

    # --- Input ---

    def on_key(self, key: str) -> None:
        if key == "q":
            self.quit()
        elif self.walk.inside is not None:
            self._key_inside(key)
        else:
            self._key_walking(key)

    def _key_inside(self, key: str) -> None:
        walk = self.walk
        if key in {"escape", "backspace", "enter"}:
            self.walk = replace(walk, inside=None, depth=1, note=False)
        elif key == "v":
            self.walk = replace(walk, depth=walk.depth % 3 + 1)
        elif key == "n" and g.has_note(walk.inside):
            self.walk = replace(walk, note=not walk.note)

    def _key_walking(self, key: str) -> None:
        walk, count = self.walk, len(self.works)
        if key in {"up", "w"}:
            self.walk = push(walk, speed=4.0)
        elif key in {"down", "s"}:
            self.walk = push(walk, speed=-4.0)
        elif key in {"left", "a"}:
            self.walk = push(walk, turn=-0.05)
        elif key in {"right", "d"}:
            self.walk = push(walk, turn=0.05)
        elif key in {"tab", "shift_tab"}:
            at = walk.goal if walk.goal is not None else g.facing(self.visit)
            self.walk = step_to(walk, neighbour(at, 1 if key == "tab" else -1, count))
        elif key == "enter":
            ahead = g.look(walk.pose, 1, g.FOCAL, count)[0].slot
            self._approach(ahead)
        elif key == "m":
            self.walk = replace(walk, plan=not walk.plan)

    def _approach(self, slot: int) -> None:
        """Walk up to a slot, or into it when already standing there."""
        if slot == g.BARE:
            return
        if self.walk.pose != g.standing(slot, len(self.works)):
            self.walk = step_to(self.walk, slot)
        elif 0 <= slot < len(self.works):
            self.walk = replace(self.walk, inside=self.works[slot].name, said="")

    def on_mouse(self, event: MouseEvent) -> None:
        if not event.is_click:
            return
        ref = self.hit(event.x, event.y)
        if ref is None:
            return
        uri = resolve_ref(ref)
        names = {work.name: slot for slot, work in enumerate(self.works)}
        names |= {g.VACANT: len(self.works), g.SELF: g.EAST, g.TITLE: g.WEST}
        slot = names.get(ref.removeprefix("demo:"))
        if slot is not None and self.walk.inside is None:
            self._approach(slot)
        elif uri is not None:  # a ref the work brought with it
            self.walk = replace(self.walk, said=f"{ref.partition(':')[2]}  {uri}")

    # --- Drawing ---

    def _keys(self) -> str:
        walk = self.walk
        if walk.inside is not None:
            note = "  n note" if g.has_note(walk.inside) else ""
            return f"v detail ({walk.depth} of 3){note}  esc step back  q quit"
        at = walk.goal is None and walk.pose == g.standing(
            slot := g.look(walk.pose, 1, g.FOCAL, len(self.works))[0].slot, len(self.works)
        )
        enter = "step inside" if at and 0 <= slot < len(self.works) else "walk up"
        return f"arrows walk  tab next work  enter {enter}  click anything  m plan  q quit"

    def _inside(self, width: int, height: int) -> Block:
        walk = self.walk
        state = next(work.state for work in self.works if work.name == walk.inside)
        shown = frozenset({g.NOTE_TAG.name}) if walk.note else frozenset()
        work = g.up_close(walk.inside, state, Fidelity(walk.depth, shown), width)
        work = vslice(work, 0, height)
        return pad(work, left=(width - work.width) // 2, top=(height - work.height) // 2)

    def frame(self, width: int, height: int) -> Block:
        """The whole screen: a view or a work, its label, and the keys."""
        p, visit = current_palette(), self.visit
        room = max(0, height - 2)
        if self.walk.inside is not None:
            body = self._inside(width, room)
        else:
            plan = g.floor_plan(visit, width) if self.walk.plan else Block.empty(width, 0)
            if plan.height > room // 2:
                plan = Block.empty(width, 0)
            rows = (room - plan.height) // 2 * 2  # even, so a work's cells land on ours
            body = join_vertical(g.view(visit, width, rows), plan)
        body = pad(body, bottom=max(0, room - body.height))
        said = Block.text(self.walk.said, p.accent, width=width)
        label = said if self.walk.said else g.caption(visit, width)
        return join_vertical(body, label, Block.text(self._keys(), p.muted, width=width))

    def render(self) -> None:
        buf = self._buf
        buf.fill(0, 0, buf.width, buf.height, " ", Style())
        if buf.width < 24 or buf.height < 10:
            Block.text("the gallery needs a little more room", width=buf.width).paint(buf, 0, 0)
            return
        self.frame(buf.width, buf.height).paint(buf, 0, 0)


async def main() -> int:
    with use_refs(*g.schemes()):
        await GalleryWalk().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
