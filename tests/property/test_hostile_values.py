"""No value stops a view: whatever it holds, a block of the asked width comes back."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from math import inf, nan
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Chart, Fidelity, Flame, Table, Tree, Zoom, draw
from painted.views import DataExplorerState, data_explorer, record_line, record_map
from tests.helpers import assert_blocks_equal, visible_lines


class Silent:
    def __str__(self) -> str:
        raise RuntimeError("nothing to say")

    __repr__ = __str__


loop: list[Any] = []
loop.append(loop)
own: dict[str, Any] = {}
own["self"] = [own]
ODD = [Silent(), {Silent(): 1}, {Silent(), 1}, 10**400, 10**5000, -(10**400), nan, inf, loop, own]
ODD += ["a\x1b[2J\x00b\tc", "a\r\n\x0b\x85\u2028b", "漢字", "\u0301e\u0301", "👨\u200d👩", "\ud800"]
ODD += [b"\xff", {}, [], (), None, object]
# By index: Hypothesis prints what it samples from, and these don't print.
odd = st.integers(0, len(ODD) - 1).map(lambda i: ODD[i])
hostile = st.recursive(
    odd,
    lambda inner: (
        st.lists(inner, max_size=3)
        | st.dictionaries(st.sampled_from(["a", "b\nc", "漢", ""]), inner, max_size=3)
    ),
    max_leaves=5,
)


def shown(picture: Callable[[Any], Any]) -> Callable[[Any, int, int], Block]:
    return lambda value, zoom, width: draw(picture(value), width, Fidelity(zoom, lines=zoom // 4))


VIEWS = {
    "draw": shown(lambda value: value),
    "table": shown(lambda value: Table([{"a": value, "b": 1}])),
    "tree": shown(Tree),
    "chart": shown(lambda value: Chart([value, 1])),
    "flame": shown(Flame),
}


def explore(value: Any, zoom: int, width: int) -> Block:
    state = DataExplorerState(value)
    for _ in range(zoom):
        state = state.toggle_expand().move_down()
    block = data_explorer(state, width, 5)
    assert block.height == 5
    return block


def record(value: Any, zoom: int, width: int) -> Block:
    keys = ["topic", "message", "name", "status", "fold", "prompt", "response", "other"]
    kinds = ["decision", "task", "tick", "exchange", "log"]
    payload, at = dict.fromkeys(keys, value), datetime(2026, 1, 2)
    lines = [record_line(at, kind, payload, Zoom(min(zoom, 3)), width) for kind in kinds]
    assert {line.width for line in lines} == {width}
    return record_map([(at, "log", payload), (at, "log", {"other": value})], Zoom.FULL, width)


@pytest.mark.parametrize(
    "view", [*VIEWS.values(), explore, record], ids=[*VIEWS, "explorer", "record"]
)
@given(value=hostile, zoom=st.integers(0, 6), width=st.integers(1, 8) | st.just(40))
def test_any_value_renders_the_same_twice_at_the_width_asked(view, value, zoom, width) -> None:
    block = view(value, zoom, width)
    assert block.width == width
    assert_blocks_equal(view(value, zoom, width), block)


def test_a_value_that_cannot_print_says_so() -> None:
    assert visible_lines(Tree({"a": Silent()}).block(40)) == ["a: <unrepresentable>"]
    assert visible_lines(draw({"a": Silent()}, 40)) == ["a: <unrepresentable>"]
