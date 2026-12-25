"""Flame rows read back as segments: what is drawn, how wide, and what the tail counts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from itertools import groupby
from typing import Any, NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import (
    ASCII_ICONS,
    Block,
    ContractError,
    Fidelity,
    Flame,
    IconSet,
    Palette,
    Style,
    current_palette,
    use_icons,
    use_palette,
)
from painted.meaning import Bytes
from painted.palette import MONO_PALETTE, NORD_PALETTE, PAINTED_PALETTE
from tests.helpers import assert_blocks_equal, row_text, visible_lines

names = st.sampled_from("abcdefghijklmnopqrstuvwxyz")
values = st.integers(0, 50)
flat = st.dictionaries(names, values, min_size=1, max_size=26)
trees = st.dictionaries(
    names,
    values | st.recursive(flat, lambda below: st.dictionaries(names, values | below, max_size=4)),
    min_size=1,
    max_size=6,
)


def flame(data: Any, depth: int, width: int, **given: Any) -> Block:
    return Flame(data, **given).block(width, Fidelity(depth))


def total(value: Any) -> int:
    return sum(map(total, value.values())) if isinstance(value, dict) else value


class Segment(NamedTuple):
    text: str
    start: int
    width: int


class Row(NamedTuple):
    segments: list[Segment]
    remainder: Segment | None


def read(block: Block, y: int, start: int, stop: int) -> Row:
    """Neighbours never share a colour, so a run of one style is one segment."""
    row, muted = block.row(y), current_palette().muted
    segments, remainder, x = [], None, start
    for style, run in groupby(row[start:stop], key=lambda cell: cell.style):
        cells = list(run)
        segment = Segment("".join([cell.char for cell in cells]).rstrip(), x, len(cells))
        if style == muted:
            remainder = segment
        elif style != Style():
            segments.append(segment)
        x += len(cells)
    return Row(segments, remainder)


def check(block: Block, y: int, start: int, stop: int, data: dict[str, Any], levels: int) -> None:
    row, width = read(block, y, start, stop), stop - start
    drawn = {segment.text: segment for segment in row.segments}
    assert list(drawn) == sorted(drawn) and set(drawn) <= set(data)
    missing = [name for name, value in data.items() if total(value) > 0 and name not in drawn]
    if missing:
        share = width * sum(total(data[name]) for name in missing) // total(data)
        assert row.remainder and row.remainder.width >= max(1, share)
        count = f"+{len(missing)}"
        assert row.remainder.text == (count if len(count) <= row.remainder.width else "…")
    else:
        assert row.remainder is None
    if levels == 1:
        return
    if y + 1 == block.height:
        assert not any(isinstance(data[name], dict) and data[name] for name in drawn)
        return
    for name, segment in drawn.items():
        below = segment.start, segment.start + segment.width
        if isinstance(data[name], dict) and data[name]:
            check(block, y + 1, *below, data[name], levels - 1)
        else:
            assert {s.text for s in read(block, y + 1, *below).segments} <= {name}


@given(data=trees | flat, depth=st.integers(1, 3), width=st.integers(1, 60))
def test_every_cost_is_a_segment_under_its_parent_or_counted_in_the_tail(
    data, depth, width
) -> None:
    block = flame(data, depth, width)
    assert block.width == width
    check(block, 0, 0, width, data, 99 if depth == 3 else depth + 1)
    assert_blocks_equal(block, flame(dict(reversed(data.items())), depth, width))


@given(
    costs=st.lists(st.integers(0, 50), min_size=1, max_size=9).filter(any),
    names=st.permutations("abcdefghi"),
    longest=st.sampled_from("abcdefghi"),
    width=st.integers(1, 90),
)
def test_a_segment_is_as_wide_as_its_share(costs, names, longest: str, width: int) -> None:
    """Whatever its label is, and whatever the others are."""
    data = {name * (30 if name == longest else 1): cost for name, cost in zip(names, costs)}
    rows = read(flame(data, 1, width), 0, 0, width)
    shares = {name[0]: width * cost / sum(costs) for name, cost in data.items()}
    drawn = {}
    for segment in rows.segments:
        name = segment.text[0]
        if name == "…":  # one column of a longer one
            name = longest
        drawn[name] = segment.width
    slack = 1 + (len(shares) - len(drawn) if rows.remainder else 0)
    for name, wide in drawn.items():
        assert abs(wide - shares[name]) <= slack
    for name, share in shares.items():
        assert name in drawn or share < 2


def test_what_is_nothing_has_no_segment_and_a_huge_amount_is_still_one() -> None:
    assert row_text(flame({"a": 1, "b": 0, "c": 1}, 1, 4), 0) == "a c "
    assert row_text(flame({"a": 1, "b": 99}, 1, 20), 0) == "b" + " " * 18 + "…"
    for huge in (1e308, 10**400):
        assert row_text(flame({"a": huge, "b": huge}, 1, 4), 0) == "a b "
    assert row_text(flame({"a": 1e308, "b": 1e308}, 0, 40), 0).startswith("more than can be added")
    assert row_text(flame({"a": 12345}, 0, 4), 0) == "…   "
    for exact in (2**60 + 1, 10**30 + 1):
        assert row_text(flame({"a": exact, "b": 0}, 0, 60), 0).split()[0] == str(exact)


def test_what_is_no_amount_is_counted_where_it_is() -> None:
    lost = {"a": 3, "b": float("nan"), "c": {"d": float("inf"), "e": -1}}
    assert row_text(flame(lost, 1, 12), 0) == "a          …"
    lost |= {"f": 1, "g": {"h": float("nan"), "i": 1}}
    assert row_text(flame(lost, 1, 24), 1)[-6:].split() == ["i", "…"]
    assert row_text(flame({"a": 0, "b": 0}, 2, 20), 0).rstrip() == "0 in all"


@given(
    data=st.dictionaries(
        st.text("abc漢", min_size=1, max_size=9), st.integers(1, 9), min_size=1, max_size=5
    ),
    width=st.integers(1, 40),
    height=st.none() | st.integers(1, 5),
    icons=st.sampled_from([IconSet(), ASCII_ICONS]),
)
def test_a_label_is_whole_or_marked_as_cut(data, width, height, icons) -> None:
    with use_icons(icons):
        block = flame(data, 1, width, height=height)
    assert (block.width, block.height) == (width, height or 1)
    labels = visible_lines(block)[-1]
    for label in data:
        fits = label in labels or icons.ellipsis in labels or "+" in labels
        assert fits or width < sum(data.values()) * len(icons.ellipsis) + len(data)


@given(data=flat, width=st.integers(1, 40), height=st.integers(2, 8))
def test_columns_are_as_tall_as_their_cost_and_the_unseated_are_counted(
    data, width, height
) -> None:
    block = flame(data, 1, width, height=height)
    assert (block.width, block.height) == (width, height)
    seats = re.findall(r"[a-z]", row_text(block, height - 1))
    missing = [name for name, value in data.items() if value > 0 and name not in seats]
    assert not missing or re.search(r"\+\d+|…", row_text(block, height - 1))
    tops = {}
    for x, char in enumerate(row_text(block, height - 1)):
        if char in seats:
            column = [block.row(y)[x].style.reverse for y in range(height - 1)]
            assert column == sorted(column)
            tops[data[char]] = sum(column)
    assert [tops[value] for value in sorted(tops)] == sorted(tops.values())
    if data and not missing and max(data.values()):
        assert tops[max(data.values())] == height - 1


@pytest.mark.parametrize("nothing", [{}, [], "text", None])
def test_no_costs_say_so(nothing) -> None:
    assert row_text(flame(nothing, 1, 20), 0).rstrip() == "(no data)"


def test_only_numbers_cost_anything() -> None:
    data = {"a": 5, "on": True, "note": "text"}
    assert row_text(flame(data, 1, 1), 0) == "a"
    assert row_text(flame(data, 0, 9), 0) == "5 in all "


def test_the_first_zoom_is_the_total_of_the_numbers() -> None:
    data = {"a": 30, "b": {"c": 10, "on": True, "note": "text"}}
    assert row_text(flame(data, 0, 20), 0).rstrip() == "40 in all"
    assert row_text(flame(data, 0, 5), 0) == "40 i…"


@dataclass
class Time:
    parse: timedelta
    draw: dict[str, timedelta]


def test_amounts_have_their_unit_when_they_are_all_the_same() -> None:
    second = timedelta(seconds=1)
    spent = Time(second, {"diff": 2 * second, "write": second})
    assert row_text(flame(spent, 0, 20), 0).rstrip() == "4s in all"
    assert row_text(flame(spent, 1, 24), 1).split() == ["diff", "write", "parse"]
    assert row_text(flame({"a": Bytes(1024), "b": Bytes(1024)}, 0, 20), 0).rstrip() == "2K in all"
    assert row_text(flame({"a": Bytes(1024), "b": 1024}, 0, 20), 0).rstrip() == "2K in all"
    for mixed, kinds in (
        ({"a": Bytes(1024), "b": {"c": second}}, "Bytes and timedelta"),
        ({"a": second, "b": 3}, "timedelta and numbers"),
    ):
        for depth in (0, 1):
            with pytest.raises(ContractError, match=f"added up, and these are {kinds}"):
                flame(mixed, depth, 20)


def test_parts_that_are_in_themselves_end() -> None:
    loop: dict = {"a": 1}
    loop["b"] = loop
    assert row_text(flame(loop, 3, 9), 0) == "a        "


@pytest.mark.parametrize("palette", [NORD_PALETTE, PAINTED_PALETTE, MONO_PALETTE])
def test_segments_take_the_palettes_series(palette: Palette) -> None:
    data = {"main": {"render": 45, "diff": 30, "flush": 25}}
    with use_palette(palette):
        block = flame(data, 1, 60)
    colors = {cell.style.fg for y in range(2) for cell in block.row(y)}
    assert colors <= {style.fg for style in palette.series}
    assert colors == {None} if palette is MONO_PALETTE else None not in colors


def test_the_callers_colors_win_and_none_at_all_still_draws() -> None:
    row = flame({"a": 1, "b": 1}, 1, 4, colors=("green", "blue")).row(0)
    assert {cell.style.fg for cell in row} == {"green", "blue"}
    assert row_text(flame({"a": 1}, 1, 3, colors=()), 0) == "a  "
    with use_palette(Palette(series=())):
        assert row_text(flame({"a": 1}, 1, 3), 0) == "a  "


def test_a_wide_label_is_as_wide_as_its_columns() -> None:
    assert read(flame({"日": 1}, 1, 2), 0, 0, 2).segments == [Segment("日", 0, 2)]


def test_nothing_has_no_bar_and_a_label_is_one_row() -> None:
    block = flame({"a": 0, "b": 1}, 1, 2, height=2)
    assert [cell.style.reverse for cell in block.row(0)] == [False, True]
    assert flame({"a\nb": 1}, 1, 5, height=2).height == 2
    assert row_text(flame({"a\nb": 1}, 1, 5), 0) == "a b  "
