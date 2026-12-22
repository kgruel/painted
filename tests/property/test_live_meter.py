"""The delivery gauge under a live frame, on a clock the test turns."""

from __future__ import annotations

from statistics import median
from unittest import mock

from hypothesis import example, given
from hypothesis import strategies as st

from painted import Block, Style
from painted.cli import live_meter

from tests.helpers import block_to_text

KEPT = 60


@given(st.lists(st.tuples(st.integers(1, 50), st.integers(0, 90)), max_size=8), st.integers(1, 90))
@example([(5, 1)] * 70 + [(50, 9)] * 40, 80)
def test_the_gauge_is_one_row_of_what_was_measured(frames, width):
    """Each frame: half the milliseconds since the last one began, and its cost. The
    budget is the median gap, so that one slow fetch can't move it."""
    now = [0.0]
    frame = Block.text("x" * width, Style())
    with mock.patch.object(live_meter, "perf_counter", lambda: now[0] / 1000):
        meter = live_meter.LiveMeter()
        meter.stop()
        began = 0
        for n, (half, cost) in enumerate(frames, 1):
            began += 2 * half
            now[0] = began
            meter.start()
            now[0] += cost
            meter.stop()
            dressed = meter.dress(frame)
            assert (dressed.width, dressed.height) == (width, 2)
            row = block_to_text(dressed).splitlines()[1]
            if n == 1:
                assert row.strip() == ""
            elif width > 40:
                budget = median(2 * half for half, _ in frames[1:n][-KEPT:])
                assert f" {cost}.0ms / {budget:.0f}ms budget" in row
        empty = live_meter.LiveMeter().dress(frame)
        assert (empty.width, empty.height) == (width, 2)
