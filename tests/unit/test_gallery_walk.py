"""Behavioral tests for the walkable gallery.

The showcase owns the room and what is on its walls. These pin what the example
adds: a pose that belongs to the visitor, clicks that mean something, and the
step from a wall into the work on it.
"""

from pathlib import Path

import pytest

from painted import Fidelity, resolve_ref, use_refs
from painted.mouse import MouseAction, MouseButton, MouseEvent
from painted.tui import TestSurface
from tests.helpers import block_to_text
from tools.capture import import_module_by_path

_ROOT = Path(__file__).resolve().parents[2]
W = import_module_by_path(
    _ROOT / "demos" / "examples" / "gallery_walk.py", module_name="_gallery_walk"
)
_WAIT = ["f12"] * 70  # an unbound key: each one is a frame spent walking


def _run(keys, app=None, width=100, height=32):
    app = app or W.GalleryWalk()
    frames = TestSurface(app, width=width, height=height, input_queue=keys).run_to_completion()
    return app, frames


def _click(x, y):
    return MouseEvent(MouseAction.PRESS, MouseButton.LEFT, x, y)


def _find(frame, ref):
    buf = frame.buffer
    spots = [(x, y) for y in range(buf.height) for x in range(buf.width) if buf.hit(x, y) == ref]
    assert spots, f"{ref!r} is not on screen"
    return spots[len(spots) // 2]


def test_tab_walks_to_a_work_and_enter_goes_inside_it():
    app, _ = _run(["tab", *_WAIT])
    assert app.walk.pose == W.g.standing(0, len(app.works))  # exactly, so its text resolves
    app, frames = _run(["enter"], app)
    assert app.walk.inside == "life"
    own = block_to_text(W.g.up_close("life", app.works[0].state, Fidelity(), 100))
    assert all(line.strip() in frames[-1].text for line in own.splitlines())
    app, _ = _run(["escape"], app)
    assert app.walk.inside is None


def test_clicking_a_work_across_the_hall_walks_there():
    app, frames = _run([])
    app, _ = _run([_click(*_find(frames[0], "plasma")), *_WAIT], app)
    assert app.works[W.g.facing(app.visit)].name == "plasma"


def test_clicking_a_star_names_it():
    app, _ = _run([])
    slot = [work.name for work in app.works].index("starmap")
    app.walk = W.step_to(app.walk, slot)
    app, frames = _run(_WAIT, app)
    buf = frames[-1].buffer
    refs = {buf.hit(x, y) for y in range(buf.height) for x in range(buf.width)}
    star = min(ref for ref in refs if ref and ref.startswith("star:"))
    with use_refs(*W.g.schemes()):
        app, frames = _run([_click(*_find(frames[-1], star))], app)
        assert resolve_ref(star) in frames[-1].text
    assert app.walk.goal is None  # it answered; it did not walk off


def test_taking_a_step_cancels_being_taken_somewhere():
    app, _ = _run(["tab", "f12", "up"])
    assert app.walk.goal is None and app.walk.speed > 0


@pytest.mark.parametrize("speed", [4.0, -4.0])
def test_the_walls_hold(speed):
    app = W.GalleryWalk()
    walk, count = app.walk, len(app.works)
    for _ in range(200):
        walk = W.tick(W.push(walk, speed=speed), count)
        assert 0 < walk.pose.x < W.g.length_of(count) and 0 < walk.pose.y < W.g.ACROSS


def test_standing_still_draws_nothing():
    walk = W.Walk(W.g.Pose(100, 80, 0.3))
    assert W.tick(walk, 13) is walk


def test_the_route_is_a_loop_through_every_stop():
    slot, seen = None, []
    for _ in range(5):
        slot = W.neighbour(slot, 1, 3)
        seen.append(slot)
    assert seen == [0, 1, 2, 3, W.g.EAST]
    assert W.neighbour(slot, 1, 3) == 0
    assert W.neighbour(0, -1, 3) == W.g.EAST


def test_a_note_is_offered_only_where_there_is_one():
    app = W.GalleryWalk()
    app.walk = W.replace(app.walk, inside="donut")
    app, frames = _run(["n"], app)
    assert "n note" not in frames[-1].text and not app.walk.note
    app.walk = W.replace(app.walk, inside="sandpile")
    app, frames = _run(["n"], app, height=60)
    assert "n note" in frames[-1].text and "What the pile forgets" in frames[-1].text


def test_a_tiny_terminal_is_told_so():
    _, frames = _run([], width=40, height=8)
    assert "more room" in frames[0].text
