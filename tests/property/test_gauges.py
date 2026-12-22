"""Numbers drawn as lengths and heights: sparklines, charts, the cost meter and the spinner."""

from __future__ import annotations

import re
from fractions import Fraction
from math import inf, isfinite, nan

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import ASCII_ICONS, IconSet, Style, current_palette, use_icons
from painted.palette import MONO_PALETTE, use_palette
from painted.views import (
    ProgressState,
    SpinnerFrames,
    SpinnerState,
    chart_lens,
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
    assert lines(chart_lens([10, 0, 10, 10, 10, None, None, None], 1, 2)) == ["▁?"]


@pytest.mark.parametrize("fill, empty", [("日", "░"), ("█", "日"), ("日", "語")])
def test_a_wide_bar_never_cuts_the_number_after_it(fill: str, empty: str) -> None:
    for width in range(1, 30):
        rows = lines(
            chart_lens([1234, 617], 3, width, icons=IconSet(bar_fill=fill, bar_empty=empty))
        )
        plain = lines(chart_lens([1234, 617], 3, width))
        assert [row.split()[-1] for row in rows] == [row.split()[-1] for row in plain], width


def test_a_flat_series_is_drawn_low() -> None:
    assert row_text(sparkline([5, 5], 2), 0) == "▁▁"


@given(
    length=st.integers(2, 90),
    width=st.integers(2, 40),
    at=st.integers(0, 89),
    odd=st.sampled_from([(0, 1000, "█"), (1000, 0, "▁"), (1, nan, "?"), (1, inf, "?")]),
    zoom=st.sampled_from([1, 2]),
)
def test_one_odd_value_survives_however_long_the_series(length, width, at, odd, zoom) -> None:
    usual, value, char = odd
    values = [usual] * length
    values[at % length] = value
    text = rows(chart_lens(values, zoom, width))[-1]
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
    block = chart_lens(data, 3, width)
    assert (block.width, block.height) == (width, len(named))
    lo = min([0, *(v for v in named.values() if isfinite(v))])
    hi = max([0, *(v for v in named.values() if isfinite(v))])
    zeros = []
    for text, (label, value) in zip(rows(block), named.items()):
        shown, bar, number = re.fullmatch(r"(\S+) *?([█░]+|) +(\S+)", text).groups()
        assert is_label(shown, label)
        assert number == f"{value:.4g}"
        if not isfinite(value):
            assert not bar
            continue
        full = place(value, lo, hi) - place(0, lo, hi)
        assert abs(bar.count("█") - abs(full) * len(bar)) <= 1
        left, right = len(bar) - len(bar.lstrip("░")), len(bar.rstrip("░"))
        if "█" in bar:
            zeros.append(left if value > 0 else right)
    assert len(set(zeros)) <= 1


@given(data=chart_data, zoom=st.integers(0, 3), width=st.integers(1, 80), icons=icon_sets)
def test_a_chart_counts_every_value(data, zoom: int, width: int, icons: IconSet) -> None:
    with use_icons(icons):
        block = chart_lens(data, zoom, width)
    values = list(data.values() if isinstance(data, dict) else data)
    finite = [v for v in values if isfinite(v)]
    assert block.width == width
    if zoom in (0, 2) and width >= 60:
        stats = rows(block)[0]
        assert int(re.match(r"\[(\d+) values", stats)[1]) == len(values)
        odd = re.search(r"(\d+) not finite", stats)
        assert (
            int(odd[1])
            if odd
            else ("none finite" in stats) * len(values) == len(values) - len(finite)
        )
        if finite:
            ends = re.findall(r"-?[\d.]+(?:e[+-]\d+)?", stats)[1:3]
            assert {float(e) for e in ends} >= {float(f"{max(finite):.4g}")}
    if zoom == 2 and isinstance(data, dict):
        names = rows(block)[-1]
        if found := re.fullmatch(r"(?:(.+) \.\.\. \+)?(\d+) (?:more|labels)", names):
            shown = found[1].split(", ") if found[1] else []
            assert len(shown) + int(found[2]) == len(data)
            assert shown == list(data)[: len(shown)]
        elif len(names) < width - 1:
            assert names == ", ".join(data)


def test_a_chart_reads_as_numbers_with_no_unit_added() -> None:
    assert rows(chart_lens({"down": -10, "flat": 0, "up": 20}, 3, 41)) == [
        "down " + "█" * 10 + "░" * 20 + "   -10",
        "flat " + "░" * 30 + "     0",
        "up   " + "░" * 10 + "█" * 20 + "    20",
    ]
    assert rows(chart_lens({"cpu": 70, "mem": None}, 3, 10)) == ["cpu: 70", "mem: nan"]
    assert rows(chart_lens([5, 5, 5], 0, 40)) == ["[3 values, all 5]"]


@pytest.mark.parametrize("nothing", [[], {}, "text", None, ["a", "b"]])
def test_a_chart_of_no_numbers_says_so(nothing) -> None:
    for zoom in range(4):
        assert rows(chart_lens(nothing, zoom, 20)) == ["(no data)"]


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
