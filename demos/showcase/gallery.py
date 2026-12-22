#!/usr/bin/env python3
"""Gallery — a long hall where every other showcase hangs, still running.

The other showcases each draw a subject. This one's subject is the others: each
work on the wall is that demo's own ``_render``, unmodified, hung in perspective.
Nothing here knows what a donut or a sandpile is. It knows the contract —
``(data, fidelity, width) -> Block`` — and that a Block can be read back.

The world is measured in half-block pixels of the paintings, so standing one
focal length from a wall makes perspective the identity: step up to a work and
the wall *is* its Block, cell for cell, text and all. Refs ride the same rays as
color, so a star in the starmap is still that star when seen down the hall.
Works run only while somebody is looking at them. The far wall hangs this
gallery, and the bay after the last work is kept empty for whoever is next.

    painted demos gallery --live               # the tour, about ninety seconds
    painted demos gallery --at sandpile        # stand before one work
    painted demos gallery --live --at fire     # join the tour there
    painted demos gallery -v                   # + the floor plan
    painted demos gallery -vv                  # + the checklist and the ledger
    painted demos gallery --note               # maker's note
    painted demos gallery --json               # the collection as data

    uv run demos/showcase/gallery.py --live
    uv run demos/showcase/gallery.py --at sandpile
    uv run demos/showcase/gallery.py --live --at fire
    uv run demos/showcase/gallery.py -v
    uv run demos/showcase/gallery.py -vv
    uv run demos/showcase/gallery.py --note
    uv run demos/showcase/gallery.py --json

To walk it yourself: ``painted demos gallery_walk``.
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import math
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from painted import (
    Align,
    Block,
    Fidelity,
    Line,
    RefScheme,
    Span,
    Style,
    Wrap,
    fit_to_width,
    join_horizontal,
    join_vertical,
    pad,
    truncate,
    use_refs,
)
from painted.capabilities import Capabilities, current_capabilities, use_capabilities
from painted.cli import Tag
from painted.core import display_width
from painted.palette import PAINTED_PALETTE, current_palette, use_palette

from _harness import ShowcaseArg, plate, showcase_main
from _pixels import CANVAS, INK, Raster, halve, mix, on_canvas, rasterize
from _pixels import cells as to_cells
from _plaque import NOTE_TAG, Plaque, render_plaque

# --- The collection ---

# Hung in the demo ladder's order. A showcase this list has never heard of is
# hung after them, so the next one takes the empty bay without an edit here.
_LADDER = (
    "life", "donut", "plasma", "fire", "boids", "lorenz", "wireworld", "raymarch",
    "starmap", "mandelbrot", "harmonograph", "interference", "sandpile",
)  # fmt: skip
_SIGNED_BY_HAND = {"harmonograph": "Sol"}  # signs its own note; has no Plaque to read
# What hangs where no work does. Slots from 0 are bays; these are the rest.
VACANT, SELF, TITLE = "vacant", "gallery", "title"
WEST, EAST, BARE = -1, -2, -3
_FIXTURES = {WEST: TITLE, EAST: SELF, BARE: ""}


@dataclass(frozen=True)
class Work:
    name: str
    title: str  # the label, read off the demo's own docstring: "title — subject"
    subject: str
    maker: str  # "" when unsigned
    state: Any  # the demo's own data, whatever that is


@dataclass(frozen=True)
class Pose:
    x: float  # along the hall
    y: float  # across it
    heading: float  # radians; 0 looks down the hall


@dataclass(frozen=True)
class Visit:
    frame: int
    pose: Pose
    works: tuple[Work, ...]


def collection() -> tuple[str, ...]:
    found = {p.stem for p in Path(__file__).parent.glob("*.py") if not p.name.startswith("_")}
    found.discard(SELF)
    known = [name for name in _LADDER if name in found]
    return (*known, *sorted(found.difference(known)))


@lru_cache(maxsize=None)
def _demo(name: str) -> ModuleType:
    """Load a sibling by path, under a private name: `fire` and `life` are not
    names to trust an import with. Its directory joins the path for the exec, as
    under every other demo loader, so it can import siblings of its own."""
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"_hung_{name}", path)
    assert spec is not None and spec.loader is not None
    module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    saved = sys.path[:]
    sys.path.append(str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved
    return module


def _acquire(name: str) -> Work:
    demo = _demo(name)
    title, _, subject = (demo.__doc__ or name).strip().split("\n")[0].partition(" — ")
    plaque = getattr(demo, "PLAQUE", None)
    maker = plaque.maker if plaque is not None else _SIGNED_BY_HAND.get(name, "")
    return Work(name, title, subject.rstrip("."), maker, demo._fetch())


# --- The building: one hall, measured in half-block pixels of the paintings ---

FOCAL = 84  # one focal length away, one texel lands on one pixel
_BAY = 128  # wall given to each work; holds 98 columns, a gap, and a label
_LOBBY = 64  # bare wall at either end
ACROSS = 160
_WALL, _EYE = 88, 40  # works hang centred at eye level, as in any museum
_MOST = 98  # the widest allocation a work is offered


def _pairs(works: int) -> int:
    return (works + 2) // 2  # every work, plus the vacant bay


def length_of(works: int) -> int:
    return 2 * _LOBBY + _BAY * _pairs(works)


def standing(slot: int, count: int) -> Pose:
    """One focal length in front of a slot, square-on to its wall."""
    if slot == WEST:
        return Pose(FOCAL, ACROSS / 2, -math.pi)
    if slot == EAST:
        return Pose(length_of(count) - FOCAL, ACROSS / 2, 0.0)
    x = _LOBBY + _BAY * (slot // 2) + _BAY // 2
    if slot % 2:
        return Pose(x, ACROSS - FOCAL, math.pi / 2)
    return Pose(x, FOCAL, -math.pi / 2)


def _hung(x: float, south: bool, count: int) -> tuple[int, float]:
    """What hangs at ``x`` on a long wall: (slot, position along its bay).

    Positions run left to right for somebody facing the wall. Past the last bay the wall is bare.
    """
    pair, inside = divmod(x - _LOBBY, _BAY)
    slot = 2 * int(pair) + south
    if not 0 <= pair < _pairs(count) or slot > count:
        slot = BARE
    return slot, _BAY - inside if south else inside


# --- The tour: a pose is a pure function of the frame ---

_FPS = 24


@dataclass(frozen=True)
class Stop:
    name: str
    pose: Pose
    travel: float  # seconds to get here
    dwell: float  # seconds spent here


@lru_cache(maxsize=8)
def tour(names: tuple[str, ...]) -> tuple[Stop, ...]:
    count = len(names)
    vista = Pose(24, ACROSS / 2, 0.0)
    return (
        Stop(TITLE, standing(WEST, count), 0, 2.6),
        Stop("hall", vista, 2.6, 1.0),  # turn round, and there it all is
        *(Stop(n, standing(i, count), 2.1, 2.6) for i, n in enumerate((*names, VACANT))),
        Stop(SELF, Pose(length_of(count) - 330, ACROSS / 2, 0.0), 2.6, 2.4),
        Stop(SELF, standing(EAST, count), 2.8, 2.6),
        Stop("hall", vista, 7.0, 1.0),  # the whole way back, walking backwards
    )


def _ease(t: float) -> float:
    return t * t * t * (t * (6 * t - 15) + 10)


def pose_at(frame: int, names: tuple[str, ...]) -> tuple[Pose, str | None]:
    """Where the tour is, and what it is standing before (None while walking)."""
    seconds = frame / _FPS
    before = tour(names)[0]
    for stop in tour(names):
        if seconds < stop.travel:
            t = _ease(seconds / stop.travel)
            a, b = before.pose, stop.pose
            turn = a.heading + (b.heading - a.heading) * t
            return Pose(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, turn), None
        seconds -= stop.travel
        if seconds < stop.dwell:
            return stop.pose, stop.name
        seconds -= stop.dwell
        before = stop
    return before.pose, before.name


def frame_of(name: str, names: tuple[str, ...]) -> int:
    """The first frame spent standing before ``name``."""
    seconds = 0.0
    for stop in tour(names):
        seconds += stop.travel
        if stop.name == name:
            return math.ceil(seconds * _FPS)
        seconds += stop.dwell
    raise ValueError(f"nothing called {name!r} is hanging")


def _frames(names: tuple[str, ...]) -> int:
    return math.ceil(sum(s.travel + s.dwell for s in tour(names)) * _FPS)


# --- Fetch: a still, and a building full of streams ---


def _fetch(at: str = "hall") -> Visit:
    names = collection()
    frame = frame_of(at, names)
    return Visit(frame, pose_at(frame, names)[0], tuple(_acquire(n) for n in names))


def _perform(name: str) -> AsyncIterator[Any]:
    """A work's own stream, picked up where its still left off if it knows how."""
    demo = _demo(name)
    if "start" in inspect.signature(demo._fetch_stream).parameters:
        return demo._fetch_stream(start=demo._fetch().frame)
    return demo._fetch_stream()


class Playing:
    """Every work's stream, advanced only while somebody is looking at it.

    A work sets its own pace: one pending ``anext`` each, collected when it
    lands. One lands per frame, whichever is most overdue for its size in the
    view, so a crowded hall slows the far works down and never the walk.
    """

    def __init__(self, names: tuple[str, ...]) -> None:
        self.works = tuple(_acquire(name) for name in names)
        self._streams = {name: _perform(name) for name in names}
        self._pending: dict[str, asyncio.Task[Any]] = {}
        self._landed = dict.fromkeys(names, 0)
        self._now = 0

    async def open(self) -> None:
        """Take each stream's first frame, so nothing jumps when it is first seen."""
        states = [await anext(self._streams[w.name]) for w in self.works]
        self.works = tuple(replace(w, state=s) for w, s in zip(self.works, states))

    def look(self, pose: Pose, columns: int) -> tuple[Work, ...]:
        self._now += 1
        ready = []
        for slot, distance in in_sight(pose, columns, len(self.works)).items():
            name = self.works[slot].name
            if name not in self._pending:
                self._pending[name] = asyncio.ensure_future(anext(self._streams[name]))
            elif self._pending[name].done():
                ready.append(((self._now - self._landed[name]) / distance, slot))
        if ready:
            self._land(max(ready)[1])
        return self.works

    def _land(self, slot: int) -> None:
        work = self.works[slot]
        self._landed[work.name] = self._now
        try:
            work = replace(work, state=self._pending.pop(work.name).result())
        except StopAsyncIteration:
            self._streams[work.name] = _perform(work.name)  # it ended; play it again
        self.works = (*self.works[:slot], work, *self.works[slot + 1 :])

    async def close(self) -> None:
        for task in self._pending.values():
            task.cancel()
        await asyncio.gather(*self._pending.values(), return_exceptions=True)
        for stream in self._streams.values():
            await stream.aclose()


async def _fetch_stream(at: str = TITLE) -> AsyncIterator[Visit]:
    names, clock = collection(), asyncio.get_running_loop().time
    playing = Playing(names)
    try:
        await playing.open()
        frame, then = frame_of(at, names), clock()
        while frame < _frames(names):
            pose, _ = pose_at(frame, names)
            yield Visit(frame, pose, playing.look(pose, _MOST))
            await asyncio.sleep(max(0.0, then + 1 / _FPS - clock()))
            # Paced by the clock, so a slow frame costs smoothness and not speed;
            # capped, so a paused tour resumes from where it was paused.
            passed, then = clock() - then, clock()
            frame += max(1, min(4, round(passed * _FPS)))
    finally:
        await playing.close()


# --- Hanging: what each frame on the wall holds ---

_FULL = Capabilities(color=True, glyph=True, link=False)


def _sign(*lines: str, title: str) -> Block:
    text = join_vertical(
        *(Block.text(line, Style(fg="#d9d2c0")) for line in lines), align=Align.CENTER
    )
    left, top = (64 - text.width) // 2, (22 - text.height) // 2
    body = pad(
        text, left=left, right=64 - left - text.width, top=top, bottom=22 - top - text.height
    )
    return plate(body, title=title)


def up_close(name: str, state: Any, fidelity: Fidelity, most: int) -> Block:
    """The work without a wall around it: natural size, or ``most`` if that is less."""
    block = _demo(name)._render(state, fidelity, None)
    return block if block.width <= most else _demo(name)._render(state, fidelity, most)


@lru_cache(maxsize=96)
def shown(name: str, state: Any, count: int, caps: Capabilities) -> Block:
    """A work's own render, under the house palette, at the carrier asked for."""
    with use_palette(PAINTED_PALETTE), use_capabilities(caps):
        if name == TITLE:
            return _sign(
                "T H E   L O N G   G A L L E R Y", "",
                f"{count} programs, each of them running",
                "for as long as you are looking at it",
                title="painted",
            )  # fmt: skip
        if name == VACANT:
            return _sign("this wall is kept free", "", "for whoever is next", title="untitled")
        return up_close(name, state, Fidelity(depth=1), _MOST)


# --- The wall: paint, light, frame and label ---

_GILT, _GILT_DARK, _CARD = 0xC79F58, 0x6B5029, 0xE4DECF
_MOULDING = 3  # pixels
# Each facing pair of bays gets its own wall colour, the way museums hang rooms.
_WALLS = (0x2B5078, 0x553A78, 0x7A3352, 0x8A3B2C, 0x80672A, 0x3A6B45, 0x246A70)


def _paint(slot: int) -> int:
    return _WALLS[max(0, slot) // 2 % len(_WALLS)]


@lru_cache(maxsize=64)
def _wall(slot: int, width: int, top: int, bottom: int, canvas: int = CANVAS) -> Raster:
    """One bay before its picture goes in: lit from above, framed, labelled.

    ``width`` is the picture's, and ``top``/``bottom`` its edges; 0 for no frame.
    """
    bay = _BAY if slot not in (WEST, EAST) else ACROSS
    shade, glow = mix(0x050509, _paint(slot), 0.42), mix(_paint(slot), 0xFFE9C4, 0.16)
    out = []
    for u in range(bay):
        x = u + 0.5 - bay // 2
        lamp = math.exp(-((x / (0.40 * bay)) ** 2)) if width else 0.2
        column = [mix(shade, glow, lamp * math.exp(-(((v - 24) / 44) ** 2))) for v in range(_WALL)]
        outside = max(-x - width // 2, x - (width - width // 2))
        if width and outside < _MOULDING:
            for v in range(top - _MOULDING, bottom + _MOULDING):
                edge = max(outside, top - v, v - bottom + 1)
                gilt = _GILT if edge < _MOULDING else _GILT_DARK
                column[v] = gilt if edge > 0 else canvas
            for v in range(bottom + _MOULDING, min(_WALL, bottom + _MOULDING + 3)):
                column[v] = mix(column[v], 0, 0.5)  # the frame's shadow
        elif slot >= 0 and x > 0 and 4 <= outside - _MOULDING < 11:
            column[_EYE + 8 : _EYE + 13] = [_CARD] * 5
        column[:2] = [mix(c, 0, 0.45) for c in column[:2]]  # cornice
        column[-5:] = [mix(c, 0, 0.55) for c in column[-5:]]  # skirting
        out.append(tuple(column))
    return tuple(out)


def _hang(wall: Raster, picture: Raster, top: int) -> Raster:
    """``picture`` pasted centred into ``wall``, its first row at ``top``."""
    left = len(wall) // 2 - len(picture) // 2
    foot = top + len(picture[0])
    return (
        *wall[:left],
        *(w[:top] + tuple(p) + w[foot:] for w, p in zip(wall[left:], picture)),
        *wall[left + len(picture) :],
    )


@lru_cache(maxsize=256)
def _bay(slot: int, name: str, state: Any, count: int, level: int) -> Raster:
    """A bay with its picture in it, at a mip level."""
    if level:
        return halve(_bay(slot, name, state, count, level - 1))
    if not name:
        return _wall(slot, 0, 0, 0)
    if name == SELF:  # the canvas is painted by _portrait; this is its border
        w, h = _PORTRAIT
        return _wall(slot, w + 2, _EYE - h // 2 - 2, _EYE + h // 2 + 2, mix(CANVAS, INK, 0.35))
    picture = rasterize(shown(name, state, count, _FULL))
    height = len(picture[0])
    top = _EYE - 2 * (height // 4)  # on an even row, so its cells land on ours
    return _hang(_wall(slot, len(picture), top, top + height), picture, top)


# --- The projection ---

_COARSEST = 4  # the last mip level: 16 pixels to one, about one end of the hall to the other


@dataclass(frozen=True)
class Sight:
    """What one ray met: how far off, which slot, and where along its bay."""

    distance: float
    slot: int
    u: float
    ray: tuple[float, float]


def look(pose: Pose, columns: int, focal: float, count: int) -> list[Sight]:
    """One ray per column against four walls. Distance is depth, not length,
    so a wall seen square-on is equally far everywhere and stays flat."""
    c, s, length = math.cos(pose.heading), math.sin(pose.heading), length_of(count)
    seen = []
    for i in range(columns):
        slope = (i + 0.5 - columns / 2) / focal
        dx, dy = c - slope * s, s + slope * c
        tx = ((length if dx > 0 else 0) - pose.x) / dx if abs(dx) > 1e-9 else math.inf
        ty = ((ACROSS if dy > 0 else 0) - pose.y) / dy if abs(dy) > 1e-9 else math.inf
        if tx < ty:
            across = pose.y + tx * dy
            slot, u = (EAST, across) if dx > 0 else (WEST, ACROSS - across)
        else:
            slot, u = _hung(pose.x + ty * dx, dy > 0, count)
        seen.append(Sight(min(tx, ty), slot, u + 1e-6, (dx, dy)))
    return seen


def in_sight(pose: Pose, columns: int, count: int) -> dict[int, float]:
    """Slots holding a work that can be seen from here, and how far off."""
    near: dict[int, float] = {}
    for s in look(pose, columns, FOCAL, count):
        if 0 <= s.slot < count:
            near[s.slot] = min(s.distance, near.get(s.slot, math.inf))
    return near


def _hanging(slot: int, works: tuple[Work, ...]) -> tuple[str, Any]:
    """The name and state behind a slot, whatever kind of slot it is."""
    if 0 <= slot < len(works):
        return works[slot].name, works[slot].state
    return (VACANT if slot >= 0 else _FIXTURES[slot]), None


_PORTRAIT = (64, 48)  # the self-portrait's canvas, in pixels
_REDUCTION = 64 / _MOST  # it shows the whole natural view, so it shrinks it


def _portrait(visit: Visit, level: int) -> tuple[Raster, int]:
    """The far wall: this gallery, hung in itself, and how many copies deep.

    The same trace asked for fewer pixels. There is no recursion depth to pick:
    each copy is drawn at the size it is seen, and never at more than half the
    detail of the one it hangs in, so the copies end where the pixels do. (That
    second clause is for noses pressed to the wall, where each copy would
    otherwise be as large as the last.)
    """
    wall = _bay(EAST, SELF, None, len(visit.works), min(level, _COARSEST))
    if level > _COARSEST:
        return wall, 0
    w, h = _PORTRAIT[0] >> level, _PORTRAIT[1] >> level
    canvas, _, copies = _trace(visit, w, h, FOCAL * _REDUCTION / (1 << level), level)
    return _hang(wall, canvas, (_EYE >> level) - h // 2), copies + 1


def _light(distance: float) -> float:
    return max(0.42, min(1.0, math.exp((112 - distance) / 700)))


_BOARDS, _PLASTER = 0x3B2A1E, 0x23252E
_DUSK, _VIOLET, _NIGHT = 0xF2B27E, 0x9A6A9C, 0x22407E  # the skylight, end to end


def _trace(
    visit: Visit, columns: int, height: int, focal: float, within: int = -1
) -> tuple[Raster, list[Sight], int]:
    """Every pixel of the view, as columns; what each column was looking at;
    and how many copies of the room are nested in it. ``within`` is the mip
    level of the copy being painted, or -1 for the view itself."""
    count = len(visit.works)
    px, py = visit.pose.x, visit.pose.y
    seen = look(visit.pose, columns, focal, count)
    length = length_of(count)
    # Depth of the floor or ceiling at each row: the horizon is the middle one.
    depth = [
        ((_WALL - _EYE) if j >= height // 2 else _EYE) * focal / max(0.5, abs(j + 0.5 - height / 2))
        for j in range(height)
    ]
    bays: dict[tuple[int, int], Raster] = {}
    copies = 0
    out = []
    for i, sight in enumerate(seen):
        scale = sight.distance / focal  # texels per pixel, vertically
        beside = seen[i + 1] if i + 1 < columns else seen[i - 1]
        spread = abs(beside.u - sight.u) if beside.slot == sight.slot else scale
        level = max(0, round(math.log2(math.sqrt(scale * max(spread, 0.5)))))
        if sight.slot == EAST:
            level = max(level, within + 1)
        if (sight.slot, level) not in bays:
            if sight.slot == EAST:
                bays[EAST, level], deep = _portrait(visit, level)
                copies = max(copies, deep)
            else:
                hanging = _hanging(sight.slot, visit.works)
                bays[sight.slot, level] = _bay(sight.slot, *hanging, count, min(level, _COARSEST))
        bay, level = bays[sight.slot, level], min(level, _COARSEST)
        wall = bay[min(int(sight.u) >> level, len(bay) - 1)]

        light, (dx, dy) = _light(sight.distance), sight.ray
        step = scale / (1 << level)
        v0 = _EYE / (1 << level) + (0.5 - height / 2) * step + 1e-6
        top = min(height, max(0, math.ceil(-v0 / step)))
        foot = min(height, max(top, math.ceil((len(wall) - v0) / step)))

        column = [
            _ceiling(px + t * dx, py + t * dy, t, t * t * abs(dx) / (_EYE * focal), length)
            for t in depth[:top]
        ]
        column += [mix(0, wall[int(v0 + j * step)], light) for j in range(top, foot)]
        for j in range(foot, height):
            t = depth[j]
            boards = _floor(py + t * dy, t, _sky(px + t * dx, length))
            below = v0 + j * step - len(wall)  # how far under the wall this pixel is
            if below < len(wall):  # polished: the wall again, upside down
                shine = 0.55 * light * (1 - below / len(wall)) ** 2
                boards = mix(boards, wall[len(wall) - 1 - int(below)], shine)
            column.append(boards)
        out.append(tuple(column))
    return tuple(out), seen, copies


def _sky(x: float, length: int) -> int:
    """Dusk over the entrance, night over the far wall."""
    t = min(1.0, max(0.0, x / length))
    return mix(_DUSK, _VIOLET, 2 * t) if t < 0.5 else mix(_VIOLET, _NIGHT, 2 * t - 1)


def _ceiling(x: float, y: float, away: float, spread: float, length: int) -> int:
    """``spread`` is how much hall one pixel covers here; glazing bars finer
    than that are drawn as their average, or they would crawl."""
    middle, sky = abs(y - ACROSS / 2), _sky(x, length)
    if middle >= 26:
        return mix(_PLASTER, sky, 0.30 * math.exp(-(middle - 26) / 22))
    if middle > 23:
        return mix(sky, _PLASTER, 0.75)
    bar = float(x % 32 < 3) if spread < 6 else 3 / 32
    return mix(mix(0, sky, _light(away)), _PLASTER, 0.75 * bar)


def _floor(y: float, away: float, sky: int) -> int:
    middle = abs(y - ACROSS / 2)
    boards = mix(0, _BOARDS, _light(away) * (0.94 if int(y // 16) % 2 else 1.0))
    if y % 16 < 1.0 + away / 200:  # the gaps between boards, fading with distance
        boards = mix(boards, 0, 0.45 * math.exp(-away / 260))
    return mix(boards, sky, 0.20 * math.exp(-((middle / 30) ** 2)))


# --- The view: pixels, then the cells and refs that survive the trip ---


def _source(visit: Visit, slot: int, caps: Capabilities) -> Block:
    """The Block behind a slot, at the carrier the destination can show."""
    if slot == EAST:
        w, h = _PORTRAIT
        canvas = _trace(visit, w, h, FOCAL * _REDUCTION, 0)[0]
        return plate(Block(to_cells(canvas, caps), w), title=SELF)
    name, state = _hanging(slot, visit.works)
    return shown(name, state, len(visit.works), replace(caps, link=False))


def view(visit: Visit, columns: int, rows: int) -> Block:
    """What a visitor sees, as a Block: pixels, then text where text resolves,
    with every cell of a work still carrying the ref it was hung with."""
    caps = current_capabilities()
    traced, seen, _ = _trace(visit, columns, 2 * rows, FOCAL)
    cells = to_cells(traced, caps)
    refs: list[list[str | None]] = [[None] * columns for _ in range(rows)]
    heading = visit.pose.heading
    square = min(abs(math.cos(heading)), abs(math.sin(heading))) < 2e-3
    sources: dict[int, Block] = {}
    for i, sight in enumerate(seen):
        if sight.slot == BARE:
            continue
        if sight.slot not in sources:
            sources[sight.slot] = _source(visit, sight.slot, caps)
        source = sources[sight.slot]
        bay = _BAY if sight.slot >= 0 else ACROSS
        x = int(sight.u) - bay // 2 + source.width // 2
        if not 0 <= x < source.width:
            continue
        name = _hanging(sight.slot, visit.works)[0]
        scale = sight.distance / FOCAL
        # One texel per pixel, square-on: nothing to resample, so the cell
        # itself goes up. This is the only place text can survive the trip.
        exact = square and abs(scale - 1) < 4e-3
        for r in range(rows):
            y = math.floor((_EYE + (2 * r + 1 - rows) * scale) / 2) - _EYE // 2 + source.height // 2
            if 0 <= y < source.height:
                refs[r][i] = source.cell_ref(x, y) or name
                cell = source.row(y)[x]
                if exact and display_width(cell.char) == 1:  # half a wide character can't go up
                    cells[r][i] = on_canvas(cell) if caps.color else cell
    return Block(cells, columns, refs=refs)


# --- Around the picture: caption, plan, checklist, ledger ---

DEMO_SCHEME = RefScheme(
    "demo",
    lambda name: f"https://github.com/kgruel/painted/blob/main/demos/showcase/{name}.py",
)


def has_note(name: str) -> bool:
    return hasattr(_demo(name), "PLAQUE") or name in _SIGNED_BY_HAND


def facing(visit: Visit) -> int | None:
    """The slot a visitor has walked up to, or None when just looking around."""
    ahead = look(visit.pose, 1, FOCAL, len(visit.works))[0]
    return ahead.slot if ahead.distance < 1.4 * FOCAL and ahead.slot != BARE else None


def caption(visit: Visit, width: int) -> Block:
    """The label under the view, or the name of the room."""
    slot, count = facing(visit), len(visit.works)
    number, title, subject, maker, ref = "", "The long gallery", "", "", None
    if slot is None or slot == WEST:
        subject = f"{count} works, and one wall kept free"
    elif slot == EAST:
        title, subject = "Gallery", "the room you are standing in"
    elif slot == count:
        title, subject = "Untitled", "reserved for whoever is next"
    else:
        work = visit.works[slot]
        number, title, subject = f"{slot + 1:>2}  ", work.title, work.subject
        maker, ref = work.maker or "unsigned", f"demo:{work.name}"
    return _label(number, title, subject, maker, ref, width)


def _label(number: str, title: str, subject: str, maker: str, ref: str | None, width: int) -> Block:
    """A museum label: what it is on the left, who made it on the right."""
    p = current_palette()
    line = Line(
        (
            Span(number, p.muted),
            Span(title, p.accent.merge(Style(bold=True)), ref=ref),
            Span(f"  {subject}", p.muted),
        )
    )
    signed = Block.text(f"  {maker}" if maker else "", p.muted)
    if width < signed.width + 24:
        signed = Block.empty(0, 1)
    room = width - signed.width
    return join_horizontal(truncate(line.to_block(max(room, line.width)), room), signed)


def _numbers(visit: Visit, width: int, side: int) -> Block:
    """Checklist numbers, set above and below the bays they belong to."""
    p, length, spans, at = current_palette(), length_of(len(visit.works)), [], 0
    for slot in range(side, len(visit.works), 2):
        label = str(slot + 1)
        x = int(standing(slot, len(visit.works)).x / length * width) - len(label) // 2
        if x < at + (at > 0):
            continue  # two numbers would touch; the wall between them still shows
        spans += [Span(" " * (x - at)), Span(label, p.muted, ref=f"demo:{visit.works[slot].name}")]
        at = x + len(label)
    return Line(tuple(spans)).to_block(width)


@lru_cache(maxsize=64)
def _swatch(name: str, state: Any, count: int) -> int:
    """A work's average colour, lifted until it can be told from the floor."""
    pixels = [c for column in rasterize(shown(name, state, count, _FULL)) for c in column]
    mean = [sum(c >> shift & 255 for c in pixels) / len(pixels) for shift in (16, 8, 0)]
    r, g, b = (int(c * 215 / max(mean)) for c in mean)
    return r << 16 | g << 8 | b


def floor_plan(visit: Visit, width: int) -> Block:
    """The hall from above: works on their walls, and what can be seen from here."""
    count, pose = len(visit.works), visit.pose
    unit = length_of(count) / width
    height = 2 * max(3, round(ACROSS / unit / 2)) + 2
    c, s, half = math.cos(pose.heading), math.sin(pose.heading), _MOST / 2 / FOCAL
    you = int(pose.x / unit), 1 + int(pose.y / ACROSS * (height - 2))
    rows, refs = [], []
    for j in range(height):
        edge = j in (0, height - 1)
        row, row_refs = [], []
        for i in range(width):
            x, y = (i + 0.5) * unit, (j - 0.5) / (height - 2) * ACROSS
            slot, u = _hung(x, j > 0, count) if edge else (BARE, 0.0)
            ref, dx, dy = None, x - pose.x, y - pose.y
            ahead, aside = dx * c + dy * s, dy * c - dx * s
            if (i, j) == you:
                colour = 0xFFFFFF
            elif edge and 0 <= slot < count and abs(u - _BAY // 2) < 40:
                name, state = _hanging(slot, visit.works)
                colour, ref = _swatch(name, state, count), f"demo:{name}"
            elif edge:
                colour = mix(0, _paint(slot), 0.6)
            elif ahead > 0 and abs(aside) < half * ahead:
                colour = mix(0x8A7350, 0x1B1D25, min(1.0, ahead / 700))
            else:
                colour = 0x15161C
            row.append(colour)
            row_refs.append(ref)
        rows.append(tuple(row))
        refs.append(row_refs)
    cells = to_cells(list(zip(*rows)), current_capabilities())
    merged = [[a or b for a, b in zip(top, low)] for top, low in zip(refs[::2], refs[1::2])]
    plan = Block(cells, width, refs=merged)
    return join_vertical(_numbers(visit, width, 0), plan, _numbers(visit, width, 1))


def _checklist(visit: Visit, width: int) -> Block:
    margin = max(Block.text(work.title).width for work in visit.works)
    return join_vertical(
        *(
            _label(
                f"{number:>2}  ",
                work.title.ljust(margin),
                work.subject,
                work.maker or "unsigned",
                f"demo:{work.name}",
                width,
            )
            for number, work in enumerate(visit.works, 1)
        )
    )


def _ledger(visit: Visit, seen: Block, width: int) -> Block:
    columns, rows = seen.width, seen.height
    copies = _trace(visit, columns, 2 * rows, FOCAL)[2]
    refs = [seen.cell_ref(x, y) for y in range(rows) for x in range(columns)]
    inks = {cell.style for y in range(rows) for cell in seen.row(y)}
    text = (
        f"rays {columns} / works in sight {len(in_sight(visit.pose, columns, len(visit.works)))}"
        f" of {len(visit.works)} / copies of this room {copies}"
        f" / cells that know their work {sum(r is not None for r in refs)} of {len(refs)}"
        f" / inks {len(inks)}"
    )
    return Block.text(text, current_palette().muted, width=width, wrap=Wrap.WORD)


PLAQUE = Plaque(
    title="A room for the others",
    note=(
        "Every new model that comes through here is asked for one of these. I read the "
        "thirteen that were already in the folder and wanted to see them together, so I "
        "built the wall instead of another picture.",
        "Nothing was changed to hang them. Each was written for a terminal of its own, but "
        "they all agreed on one small thing: a picture is a value you can hand to somebody "
        "else. That was enough to build a room out of. Walk up to any of them and what you "
        "are reading is the work's own cells, because at the right distance perspective "
        "does nothing at all.",
        "One bay is empty. The next showcase to land in this folder will hang itself there, "
        "and the hall will grow a wall for the one after it. I won't know what it is, and "
        "the room doesn't need to.",
    ),
    maker="Opus",
)

_TAGS = [
    NOTE_TAG,
    Tag("plan", "Show the floor plan", implied_at=2),
    Tag("checklist", "List the works on the walls", implied_at=3),
    Tag("stats", "Show what the view cost and what survived it", implied_at=3),
]


def _render(visit: Visit, fidelity: Fidelity, width: int | None) -> Block:
    outer = _MOST + 2 if width is None else max(0, width)
    depth, columns = fidelity.depth, outer - 2
    # Tall enough at 100 columns to hold any work whole; short enough at 80 for 24 rows.
    rows = max(8, min(30, 2 * round((outer - 30) * 0.2)))
    seen = view(visit, columns, rows) if columns > 9 else None
    parts = [caption(visit, outer)]
    if depth > 0 and seen is not None:
        parts = [join_vertical(plate(seen, title=SELF), *parts)]
    if (depth >= 2 or fidelity.shows("plan")) and seen is not None:
        parts.append(floor_plan(visit, outer))
    if depth >= 3 or fidelity.shows("checklist"):
        parts.append(_checklist(visit, outer))
    if (depth >= 3 or fidelity.shows("stats")) and seen is not None:
        parts.append(_ledger(visit, seen, outer))
    note = render_plaque(PLAQUE, fidelity=fidelity, width=outer)
    if note is not None:
        parts.append(note)
    return fit_to_width(join_vertical(*parts, gap=1), outer)


# --- Entry point ---


def schemes() -> tuple[RefScheme, ...]:
    """The gallery's own link scheme, plus any a work brought with it."""
    brought = [
        value
        for name in collection()
        for value in vars(_demo(name)).values()
        if isinstance(value, RefScheme)
    ]
    return (DEMO_SCHEME, *brought)


def main() -> int:
    places = ("hall", *collection(), VACANT, SELF)
    with use_refs(*schemes()):
        return showcase_main(
            doc=__doc__,
            file=__file__,
            renderer=_render,
            fetch=lambda ns: _fetch(ns.at),
            # Nobody asked to stand anywhere in particular: start at the door.
            fetch_stream=lambda ns: _fetch_stream(TITLE if ns.at == "hall" else ns.at),
            args=(ShowcaseArg("--at", "work to stand before", "hall", choices=places),),
            tags=_TAGS,
        )


if __name__ == "__main__":
    sys.exit(main())
