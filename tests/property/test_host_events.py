"""What a host tells the application, over any order of input, resizes and new content
(HOST_RUNG_DESIGN sections 6 and 7).

Several inputs may arrive between two frames. Each event names the frame the user was looking
at and the one that is due now.
"""

from __future__ import annotations

import asyncio
import re
from unittest.mock import MagicMock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from painted import (
    Block,
    ColorDepth,
    CursorFollowChange,
    FollowChange,
    HostHitEvent,
    HostQuitEvent,
    HostViewportEvent,
    ResizeChange,
    ScrollChange,
    Style,
    current_capabilities,
    join_vertical,
)
from painted.core.errors import ContractError
from painted.icon_set import ASCII_ICONS, use_icons
from painted.host import HostViewport
from painted.mouse import MouseAction, MouseButton, MouseEvent
from painted.tui import HostSurface, TestSurface

KEYS = ["up", "k", "down", "j", "page_up", "page_down", "home", "g", "end", "G"]
WHEEL = [MouseButton.SCROLL_UP, MouseButton.SCROLL_DOWN]
IGNORED = ["x", MouseButton.SCROLL_LEFT]


def rows(n: int, width: int = 20) -> Block:
    lines = [Block.text(f"row {i}", Style(), width=width, ref=f"fact:{i}") for i in range(n)]
    return join_vertical(*lines) if lines else Block.empty(width, 0)


points = st.tuples(st.just("click"), st.tuples(st.integers(-1, 21), st.integers(-1, 7)))
sizes = st.tuples(st.sampled_from([20, 30]), st.integers(0, 7))
inputs = (
    st.tuples(st.just("draw"), st.none())
    | st.tuples(st.just("key"), st.sampled_from([*KEYS, *IGNORED[:1]]))
    | st.tuples(st.just("wheel"), st.sampled_from([*WHEEL, *IGNORED[1:]]))
    | points
    | st.tuples(st.just("resize"), sizes)
)
hosted = inputs | st.tuples(st.sampled_from(["stream", "track", "quit"]), st.integers(0, 30))


@given(session=st.lists(hosted, max_size=30), follow=st.booleans())
def test_each_input_is_told_once_with_the_frame_it_was_aimed_at(session, follow: bool) -> None:
    told: list = []
    host = HostViewport(content_id="doc", on_event=told.append, follow_start=follow)
    host.set_geometry(20, 5)
    host.install(rows(12), reason=None)
    shown = None
    for op, value in [*session, ("draw", None), ("resize", (20, 3)), ("quit", 0)]:
        followed = host.adapter.following
        told.clear()
        if op == "draw":
            shown = host.frame()
        elif op == "key":
            assert host.route_key(value) == (value not in IGNORED)
        elif op == "wheel":
            assert host.route_wheel(value) == (value not in IGNORED)
        elif op == "click":
            hit = host.route_click(*value)
            assert (hit is None) == (shown is None)
        elif op == "resize":
            if host.set_geometry(*value):
                host.install(rows(12, value[0]), reason=ResizeChange())
            else:
                host.reslice(reason=ResizeChange())
        elif op == "stream":
            host.publish_stream(rows(value, host.width))
        elif op == "track":
            host.cursor_to(value)
        else:
            host.route_quit()

        adapter = host.adapter
        follows = followed or adapter.following
        reason = {
            "key": FollowChange() if follows else ScrollChange(),
            "wheel": FollowChange() if follows else ScrollChange(),
            "resize": ResizeChange(),
            "stream": FollowChange(),
            "track": CursorFollowChange(),
        }
        silent = op == "draw" or value in IGNORED or (op == "stream" and not adapter.following)
        if shown is None or silent:
            assert not told
            continue
        (event,) = told
        assert (event.observed, event.current) == (shown.token, adapter.token())
        if op == "click":
            assert isinstance(event, HostHitEvent) and event.hit == hit
            x, y = value
            assert hit.stale == (event.observed != event.current)
            on_frame = 0 <= x < shown.block.width and 0 <= y < shown.block.height
            aimed_at = shown.block.cell_ref(x, y) if on_frame else None
            assert hit.ref == (None if hit.stale else aimed_at)
        elif op == "quit":
            assert isinstance(event, HostQuitEvent)
        else:
            assert isinstance(event, HostViewportEvent) and event.reason == reason[op]
            assert (event.following, event.cursor_row) == (adapter.following, adapter.cursor)
            assert event.offset == adapter.viewport.offset
            assert event.is_at_bottom == adapter.viewport.is_at_bottom


def click(x: int, y: int) -> MouseEvent:
    return MouseEvent(MouseAction.PRESS, MouseButton.LEFT, x, y)


@settings(max_examples=60)
@given(session=st.lists(inputs, max_size=12), n=st.integers(0, 12))
def test_a_surface_shows_a_window_of_what_was_rendered_once_for_its_width(session, n: int) -> None:
    asked: list = []

    def render(width: int, height: int | None) -> Block:
        asked.append((width, height))
        return rows(n, width)

    told: list = []
    app = HostSurface(render=render, on_host_event=told.append, evidence_label="more")
    harness = TestSurface(app, width=20, height=5)
    size, widths, lines, moved = (20, 5), [20], None, False
    for op, value in [*session, ("draw", None)]:
        if op == "draw":
            (frame,) = harness.run_to_completion()
            lines, moved = [line.rstrip() for line in frame.lines], False
            assert (frame.buffer.width, len(lines)) == size
            hint = re.search(r"(^|\s\s)(q quit  )?\? keys$", lines[-1]) if lines else None
            if hint:  # on a row with no content
                assert n != size[1] and hint.end() == size[0]
                lines[-1] = lines[-1][: hint.start()].rstrip()
            shown = [int(line.split()[1]) for line in lines if line.startswith("row")]
            start = shown[0] if shown else 0
            assert shown == list(range(start, start + len(shown)))
            whole = n <= size[1]
            assert len(shown) == (n if whole else max(0, size[1] - 1))
            rest = [""] * (size[1] - n) if whole else [lines[-1]] if lines else []
            assert lines == [f"row {i}" for i in shown] + rest
            assert whole or not lines or re.fullmatch(r"\S+ [v^]+ more", lines[-1])
        elif op == "resize":
            widths += [value[0]] if value[0] != size[0] else []
            moved |= value != size
            size = value
            harness.resize(*size)
        elif op == "click":
            before = len(app.hits)
            app.on_mouse(click(*value))
            assert len(app.hits) == before + (lines is not None)
            if lines is not None:
                assert moved <= app.hits[-1].stale
        elif op == "wheel":
            app.on_mouse(MouseEvent(MouseAction.SCROLL, value, 0, 0))
        else:
            app.on_key(value)
        assert lines is not None or not told
    assert asked == [(width, None) for width in widths]


def screen(app: HostSurface, harness: TestSurface) -> list[str]:
    app.mark_dirty()
    return [line.rstrip() for line in harness.run_to_completion()[-1].lines]


def test_the_keys_are_shown_until_the_next_one() -> None:
    told: list = []
    app = HostSurface(render=lambda w, h: rows(50, w), on_host_event=told.append)
    harness = TestSurface(app, width=60, height=12)
    before = screen(app, harness)
    assert before[-1].endswith("  q quit  ? keys")
    app.on_key("?")
    shown = screen(app, harness)
    assert [line for line in shown if "a page" in line] and "? keys" not in shown[-1]
    assert [line for line in shown if "q, escape" in line and "quit" in line]
    app.on_key("?")
    wheel = MouseEvent(MouseAction.SCROLL, MouseButton.SCROLL_DOWN, 30, 5)
    for close in ("j", "q", "escape", "?", click(30, 5), wheel):  # and does nothing else
        app.on_key("?")
        app.on_key(close) if isinstance(close, str) else app.on_mouse(close)
        assert screen(app, harness) == before
    assert not app.hits and not told
    app.on_key("j")
    assert screen(app, harness) != before
    assert len(told) == 1


@pytest.mark.parametrize(
    ("n", "width", "last"),
    [
        (3, 40, " " * 26 + "q quit  ? keys"),
        (5, 40, "row 4"),  # a full screen, and all of it content
        (9, 40, "... v 5 more rows" + " " * 9 + "q quit  ? keys"),
        (9, 25, "... v 5 more rows  ? keys"),
        (9, 24, "... v 5 more rows"),
    ],
)
def test_the_hint_takes_only_room_that_is_free(n: int, width: int, last: str) -> None:
    with use_icons(ASCII_ICONS):
        app = HostSurface(render=lambda w, h: rows(n, w))
        shown = screen(app, TestSurface(app, width=width, height=5))[-1]
    assert shown == last


def test_a_click_names_the_row_under_it_and_q_quits() -> None:
    told: list = []
    app = HostSurface(render=lambda w, h: rows(20, w), on_host_event=told.append)
    keys = ["down", click(0, 2), "q", "never seen"]
    harness = TestSurface(app, width=20, height=5, input_queue=keys)
    assert harness.run_to_completion()[1].lines[2].rstrip() == "row 3"
    assert app.hits[-1].ref == "fact:3"
    assert [type(event) for event in told] == [HostViewportEvent, HostHitEvent, HostQuitEvent]
    hits = [data for name, data in harness.emissions if name == "host.hit"]
    assert [(hit["ref"], hit["region"]) for hit in hits] == [("fact:3", "CONTENT")]


@given(session=st.lists(inputs, max_size=8), extra=st.integers(-1, 1))
def test_a_renderer_that_takes_a_height_owns_the_frame(session, extra: int) -> None:
    asked: list = []

    def render(width: int, height: int | None) -> Block:
        asked.append((width, height))
        return Block.empty(width, max(0, (height or 0) + extra))

    told: list = []
    app = HostSurface(render=render, accepts_height=True, on_host_event=told.append)
    harness = TestSurface(app, width=20, height=5)
    size, drawn = (20, 5), []
    for op, value in session:
        if op == "draw":
            drawn.append(size)
            if max(0, size[1] + extra) == size[1]:
                harness.run_to_completion()
            else:
                with pytest.raises(ContractError):
                    harness.run_to_completion()
        elif op == "resize":
            size = value
            harness.resize(*size)
        elif op == "key":
            app.on_key(value)
        elif op == "click":
            app.on_mouse(click(*value))
    app.on_key("q")
    assert asked == drawn
    assert not told and not app.hits


def test_an_error_in_the_applications_sink_is_raised_and_the_terminal_given_back() -> None:
    told: list = []

    def fail(event: object) -> None:
        told.append(event)
        if isinstance(event, HostViewportEvent):
            raise RuntimeError("sink")

    app = HostSurface(render=lambda w, h: rows(20, w), on_host_event=fail)
    harness = TestSurface(app, width=20, height=5)
    app._writer.size = lambda: (20, 5)
    keyboard = MagicMock(ended=False, **{"__exit__.return_value": False})
    keyboard.get_input.side_effect = [None, click(0, 1), None, "down"]
    app._keyboard = keyboard
    with pytest.raises(RuntimeError, match="sink"):
        asyncio.run(app.run())
    assert [type(event) for event in told] == [HostHitEvent, HostViewportEvent]
    assert {"\x1b[?1049l", "\x1b[?25h"} <= set(
        re.findall(r"\x1b\[\?\d+[hl]", harness.stream.getvalue())
    )
    keyboard.__exit__.assert_called_once()


def test_rendering_while_laying_out_knows_what_the_terminal_can_show() -> None:
    colors: list[bool] = []

    def render(width: int, height: int | None) -> Block:
        colors.append(current_capabilities().color)
        return rows(3, width)

    app = HostSurface(render=render)
    TestSurface(app, width=20, height=5, color_depth=ColorDepth.NONE).resize(30, 5)
    assert colors == [False, False]
    assert current_capabilities().color
