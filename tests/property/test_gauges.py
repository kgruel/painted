"""Numbers drawn as lengths and heights: sparklines, charts, the cost meter and the spinner."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from fractions import Fraction
from math import inf, isfinite, nan
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import (
    ASCII_ICONS,
    Block,
    Chart,
    ContractError,
    Fidelity,
    IconSet,
    Style,
    current_palette,
    use_icons,
)
from painted.meaning import Bytes
from painted.palette import MONO_PALETTE, use_palette
from painted.views import (
    ProgressState,
    SpinnerFrames,
    SpinnerState,
    cost_meter,
    progress_bar,
    sparkline,
    sparkline_with_range,
    spinner,
)
from tests.helpers import row_text
from tests.helpers import visible_lines as rows
from tests.helpers import visible_lines as lines

numbers = (
    st.integers(-1000, 1000) | st.floats() | st.sampled_from([nan, inf, -inf, 1.7e308, -1.7e308])
)
series = st.lists(numbers, min_size=1, max_size=30)
icon_sets = st.sampled_from([IconSet(), ASCII_ICONS])
widths = st.integers(1, 40)


def chart(data: Any, depth: int, width: int, *fields: str) -> Block:
    return Chart(data, *fields).block(width, Fidelity(depth))


def place(value: float, lo: float, hi: float) -> Fraction:
    """How far up from ``lo`` to ``hi``, exactly."""
    value, lo, hi = (Fraction(v) for v in (value, lo, hi))
    return max(Fraction(0), min(Fraction(1), (value - lo) / (hi - lo))) if hi > lo else Fraction(0)


def check_heights(text: str, values: list[float], ramp, lo: float, hi: float) -> None:
    assert len(text) == len(values)
    for char, value in zip(text, values):
        if isfinite(value):
            level = place(value, lo, hi) * (len(ramp) - 1)
            assert level - 1 <= ramp.index(char) <= level + Fraction(1, 10**9)
        else:
            assert char == "?"


@given(values=series, width=widths, icons=icon_sets, data=st.data())
@example([-1.7e308, 0, 1.7e308], 3, IconSet(), None)
def test_a_sparkline_shows_the_last_values_at_their_height(values, width, icons, data) -> None:
    finite = [v for v in values if isfinite(v)] or [0]
    block = sparkline(values, width, icons=icons, empty_char=".")
    assert (block.width, block.height) == (width, 1)
    shown = min(width, len(values))
    text = row_text(block, 0)
    assert text.startswith("." * (width - shown))
    check_heights(text[-shown:], values[-shown:], icons.sparkline, min(finite), max(finite))

    if data is not None:
        lo, hi = data.draw(st.tuples(st.none() | numbers, st.none() | numbers))
        ranged = sparkline_with_range(values, width, min_val=lo, max_val=hi, icons=icons)
        lo = lo if lo is not None and isfinite(lo) else min(finite)
        hi = hi if hi is not None and isfinite(hi) else max(finite)
        if lo < hi:
            check_heights(row_text(ranged, 0)[-shown:], values[-shown:], icons.sparkline, lo, hi)


@pytest.mark.parametrize("draw", [sparkline, sparkline_with_range])
def test_a_sparkline_of_nothing_is_blank(draw) -> None:
    assert row_text(draw([], 3, empty_char="."), 0) == "..."
    assert (draw([1], 0).width, draw([1], 0).height) == (0, 1)
    assert row_text(draw([1], 3, icons=IconSet(sparkline=())), 0) == "───"


def test_a_gap_does_not_hide_the_lowest_value() -> None:
    assert lines(chart([10, 0, 10, 10, 10, None, None, None], 1, 2))[1:] == ["▁?"]


@pytest.mark.parametrize("fill, empty", [("日", "░"), ("█", "日"), ("日", "語")])
def test_a_wide_bar_never_cuts_the_number_after_it(fill: str, empty: str) -> None:
    for width in range(1, 30):
        with use_icons(IconSet(bar_fill=fill, bar_empty=empty)):
            rows = lines(chart([1234, 617], 2, width))
        plain = lines(chart([1234, 617], 2, width))
        assert [row.split()[-1] for row in rows] == [row.split()[-1] for row in plain], width


def test_a_flat_series_is_drawn_low() -> None:
    assert row_text(sparkline([5, 5], 2), 0) == "▁▁"


@given(
    length=st.integers(2, 90),
    width=st.integers(2, 40),
    at=st.integers(0, 89),
    odd=st.sampled_from([(0, 1000, "█"), (1000, 0, "▁"), (1, nan, "?"), (1, inf, "?")]),
)
def test_one_odd_value_survives_however_long_the_series(length, width, at, odd) -> None:
    usual, value, char = odd
    values = [usual] * length
    values[at % length] = value
    text = rows(chart(values, 1, width))[-1]
    assert text.count(char) == 1
    assert len(text) == min(width, length)


labels = st.text("abc漢é", min_size=1, max_size=9)
chart_data = series | st.dictionaries(labels, numbers, min_size=1, max_size=9)


def is_label(shown: str, label: str) -> bool:
    cut = shown.endswith("…") and label.startswith(shown[:-1])
    return cut or shown == label or (len(shown) <= 1 and label.startswith(shown))


@given(data=chart_data, width=st.integers(40, 80))
def test_a_bar_is_as_long_as_its_value_on_one_scale_from_zero(data, width: int) -> None:
    named = data if isinstance(data, dict) else {str(i): v for i, v in enumerate(data)}
    block = chart(data, 2, width)
    assert (block.width, block.height) == (width, len(named))
    lo = min([0, *(v for v in named.values() if isfinite(v))])
    hi = max([0, *(v for v in named.values() if isfinite(v))])
    zeros = []
    for text, (label, value) in zip(rows(block), named.items()):
        shown, bar, number = re.fullmatch(r"(\S+) *?([█░]+|) +(\S+)", text).groups()
        assert is_label(shown, label)
        if abs(value) < 1.79e308:  # the most a float holds, which 4 digits can go over
            assert float(number) == pytest.approx(value, rel=1e-3)
        if not isfinite(value):
            assert not bar
            continue
        full = place(value, lo, hi) - place(0, lo, hi)
        assert abs(bar.count("█") - abs(full) * len(bar)) <= 1
        left, right = len(bar) - len(bar.lstrip("░")), len(bar.rstrip("░"))
        if "█" in bar:
            zeros.append(left if value > 0 else right)
    assert len(set(zeros)) <= 1


@given(data=chart_data, depth=st.integers(0, 3), width=st.integers(1, 80), icons=icon_sets)
def test_a_chart_counts_every_value(data, depth: int, width: int, icons: IconSet) -> None:
    with use_icons(icons):
        block = chart(data, depth, width)
    values = list(data.values() if isinstance(data, dict) else data)
    finite = [v for v in values if isfinite(v)]
    assert block.width == width
    if depth > 1 or (depth and isinstance(data, dict)):
        assert block.height == len(values)
    elif width >= 60:
        said = rows(block)[0]
        counted = re.match(
            r"(?:(\d+) of )?(\d+) values?(?: \w+ \w+ \w+:| are numbers:|,) (.*)$", said
        )
        assert counted and int(counted[2]) == len(values)
        if not finite:
            assert counted[3] == "none of them a number"
            return
        assert int(counted[1] or counted[2]) == len(finite)
        ends = [float(end) for end in counted[3].removeprefix("all ").split(" to ")]
        assert ends == pytest.approx([min(finite), max(finite)][-len(ends) :], rel=1e-3)


@dataclass
class Probe:
    host: str
    took: timedelta | None
    size: Bytes = Bytes(0)


def test_a_chart_reads_as_what_its_values_are() -> None:
    assert rows(chart({"down": -10, "flat": 0, "up": 20}, 1, 41)) == [
        "down " + "█" * 10 + "░" * 20 + "   -10",
        "flat " + "░" * 30 + "     0",
        "up   " + "░" * 10 + "█" * 20 + "    20",
    ]
    assert rows(chart({"cpu": 70, "mem": None}, 1, 10)) == ["cpu: 70", "mem: -"]
    assert rows(chart([5, 5, 5], 0, 40)) == ["3 values, all 5"]
    assert rows(chart(5, 0, 40)) == ["1 value, 5"]
    assert rows(chart([None, 1], 0, 40)) == ["1 of 2 values is a number: 1"]
    # Compared as what they are, since two of them can be one float.
    assert rows(chart([2**60, 2**60 + 1], 0, 60)) == [f"2 values, {2**60} to {2**60 + 1}"]
    narrow = {"memory": 123456}
    shown = [rows(chart(narrow, 1, width))[0] for width in (5, 6, 8, 9, 10)]
    assert shown == ["memo…", "123456", "123456", "…: 123456", "m…: 123456"]
    assert rows(Chart([3, 1, 2]).block(12, Fidelity(2, lines=1)))[1:] == ["... +2 more"]
    assert rows(chart({"huge": 10**400}, 1, 12)) == ["huge: …"]
    probes = [
        Probe("api", timedelta(milliseconds=250), 1_000_000),  # ty: ignore[invalid-argument-type]
        Probe("db", timedelta(seconds=1)),
        Probe("mail", None),
    ]
    assert rows(chart(probes, 1, 19, "took")) == [
        "api  ██░░░░░░ 250ms",
        "db   ████████    1s",
        "mail              -",
    ]
    assert rows(chart(probes, 0, 60, "took")) == ["2 of 3 values are numbers: 250ms to 1s"]
    assert rows(chart(probes[:1], 3, 60, "size", "took"))[0].split()[0] == "250ms"
    assert rows(chart(probes[:1], 3, 60, "size"))[0].endswith(" 1,000,000 bytes")
    assert rows(chart(Probe("api", timedelta(seconds=1)), 1, 30))[0].split() == ["host", "-"]


@pytest.mark.parametrize("nothing", [[], {}, "text", None])
def test_a_chart_of_nothing_says_so(nothing) -> None:
    for depth in range(4):
        assert rows(chart(nothing, depth, 20)) == ["(no data)"]


def test_a_chart_of_records_is_told_which_field() -> None:
    probes = [Probe("api", None)]
    with pytest.raises(ContractError, match=r"field to compare.*They have host, took, size"):
        chart(probes, 1, 20)
    for fields in (["speed"], ["took", "speed"]):
        with pytest.raises(ContractError, match="no record has a field 'speed'"):
            chart(probes, 1, 20, *fields)
    with pytest.raises(ContractError, match="'took' names a field.*this is a dict"):
        chart({"a": 1}, 1, 20, "took")
    assert rows(chart([], 1, 20, "took")) == ["(no data)"]


@given(
    samples=st.lists(st.floats(0, 900) | st.just(nan), min_size=1, max_size=70),
    width=st.integers(45, 90),
    budget=st.integers(1, 99),
)
def test_the_meter_keeps_its_width_and_judges_the_last_sample(samples, width, budget) -> None:
    meter = cost_meter(samples, width, budget_ms=budget, label="write")
    assert (meter.width, meter.height) == (width, 1)
    text, last = row_text(meter, 0), samples[-1]
    assert text.startswith("write ") and text.endswith(f"/ {budget}ms budget")
    if isfinite(last):
        assert f" {last:.1f}ms " in text
        palette = current_palette()
        share = last / budget
        role = palette.success if share < 0.45 else palette.error if share > 0.95 else None
        role = palette.warning if 0.55 < share < 0.85 else role
        assert role in (None, meter.row(0)[text.index("ms ")].style)


def test_no_samples_no_meter() -> None:
    assert cost_meter([], 60, budget_ms=33) is None


@given(frames=st.lists(st.sampled_from("abcd"), min_size=1).map(tuple), ticks=st.integers(0, 20))
def test_a_spinner_goes_round_its_frames(frames: tuple[str, ...], ticks: int) -> None:
    state, seen = SpinnerState(frames=SpinnerFrames(frames)), ""
    for _ in range(ticks):
        seen += row_text(spinner(state), 0)
        state = state.tick()
    assert seen == ("".join(frames) * ticks)[:ticks]


def test_a_spinner_without_frames_can_tick() -> None:
    assert SpinnerState(frames=SpinnerFrames(())).tick().frame == 0


def test_defaults_come_from_the_ambient_icons_and_palette() -> None:
    with use_icons(ASCII_ICONS), use_palette(MONO_PALETTE):
        assert row_text(spinner(SpinnerState()), 0) == "-"
        assert spinner(SpinnerState()).row(0) == spinner(SpinnerState(), icons=ASCII_ICONS).row(0)
        assert sparkline([1], 1).row(0)[0].style == MONO_PALETTE.muted
        bar = progress_bar(ProgressState(0.5), 4).row(0)
    assert "".join(cell.char for cell in bar) == "##--"
    assert (bar[0].style.bold, bar[0].style.fg) == (True, None)
    red = Style(fg="red")
    assert spinner(SpinnerState(), style=red).row(0)[0].style == red
    assert sparkline([1], 1, style=red).row(0)[0].style == red
    assert progress_bar(ProgressState(1), 1, filled_style=red).row(0)[0].style == red


def test_progress_that_is_not_a_number_is_a_row_of_question_marks() -> None:
    assert row_text(progress_bar(ProgressState().set(nan), 4), 0) == "????"
