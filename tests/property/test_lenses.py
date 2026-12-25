"""Nested data as a tree or a transcription: every leaf is shown, or what hides it is marked."""

from __future__ import annotations

import enum
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import ASCII_ICONS, Block, Cell, Fidelity, IconSet, Span, Style, Zoom, use_icons
from painted.core import Line, display_width
from painted.core.cell import EMPTY_CELL
from painted.core.errors import ContractError
from painted.views import (
    chart_lens,
    flame_lens,
    record_map,
    record_timeline,
    render_traceback,
    shape_lens,
    table_lens,
    tree_lens,
)
from painted.views.lens.shape import transcribe
from tests.helpers import assert_blocks_equal
from tests.helpers import visible_lines as lines
from tests.property.nested import children_of, deep_data, leaves_of, nested_data
from tests.property.strategies import styles

UNEVEN = IconSet(
    tree_branch="├──────── ", tree_last="└ ", tree_indent="│         ", tree_space="  "
)
icon_sets = st.sampled_from([IconSet(), ASCII_ICONS, UNEVEN])
MARK = re.compile(r"…|\.\.\.|\[\d{1,6}\]")


def text(block: Block) -> str:
    return "\n".join(lines(block))


def shown(block: Block) -> list[int]:
    return sorted(map(int, re.findall(r"\d{7,}", text(block))))


# --- tree_lens ----------------------------------------------------------------------


def nodes(block: Block, icons: IconSet) -> list[tuple[int, str]]:
    """Each row's branch columns and what stands after them."""
    branches = [icons.tree_branch, icons.tree_last, icons.tree_indent, icons.tree_space]
    prefix = re.compile(f"(?:{'|'.join(map(re.escape, branches))})*")
    return [(prefix.match(line).end(), line[prefix.match(line).end() :]) for line in lines(block)]


@given(data=nested_data, zoom=st.integers(1, 7), icons=icon_sets)
def test_a_tree_shows_each_leaf_or_counts_the_children_it_keeps_closed(data, zoom, icons) -> None:
    with use_icons(icons):
        block, deeper = tree_lens(data, zoom, 200), tree_lens(data, zoom + 1, 200)
        assert shown(tree_lens(data, 99, 200)) == sorted(leaves_of(data))
        rows, below = nodes(block, icons), nodes(deeper, icons)
    closed = [int(n) for _, row in rows for n in re.findall(r" \[(\d+)\]$", row)]
    assert len(below) == len(rows) + sum(closed)
    opened = [re.sub(r" \[\d+\]$", "", row) for _, row in rows]
    remaining = iter(re.sub(r" \[\d+\]$", "", row) for _, row in below)
    assert all(row in remaining for row in opened)


@given(data=deep_data, zoom=st.integers(2, 9), width=st.integers(20, 34), icons=icon_sets)
def test_a_tree_counts_the_nodes_its_width_has_no_room_for(data, zoom, width, icons) -> None:
    with use_icons(icons):
        block = tree_lens(data, zoom, width)
        wide, narrow = nodes(tree_lens(data, zoom, 200), icons), nodes(block, icons)
    assert block.width == width
    remaining = iter(wide)
    was_mark = False
    for at, row in narrow:
        found = re.fullmatch(rf"{re.escape(icons.ellipsis)} (\d+) nodes? hidden", row)
        if found:
            assert not was_mark
            for _ in range(int(found[1])):
                assert next(remaining)[0] >= width
        else:
            column, whole = next(remaining)
            assert column == at
            cut = row.endswith(icons.ellipsis) and whole.startswith(row[: -len(icons.ellipsis)])
            assert row == whole or cut or width - at <= len(icons.ellipsis)
        was_mark = bool(found)
    assert not list(remaining)


def test_a_dropped_cycle_is_counted_as_often_as_it_would_be_drawn() -> None:
    loop: dict = {}
    loop["self"] = loop
    data = {"a": {"b": {"c": {"d": {"e": {"f": loop}}}}}}
    assert lines(tree_lens(data, 10, 18))[-1] == "… 5 nodes hidden"
    assert lines(tree_lens(data, 6, 18))[-1] == "… 1 node hidden"


@given(data=nested_data.filter(children_of))
def test_a_closed_root_is_its_number_of_children(data) -> None:
    assert lines(tree_lens(data, 0, 40)) == [f"root [{len(children_of(data))}]"]


runs = st.builds(
    Span,
    st.text("ab ", min_size=1, max_size=4),
    styles() | st.just(Style()) | st.just(Style(bg="blue")),
    ref=st.sampled_from([None, "fact:1"]),
)


@given(spans=st.lists(runs, min_size=1, max_size=4), width=st.integers(1, 20), icons=icon_sets)
def test_a_callers_node_keeps_its_cells_and_refs_and_only_blanks_go_unmarked(
    spans: list[Span], width: int, icons: IconSet
) -> None:
    node = Line(tuple(spans)).to_block(None)
    with use_icons(icons):
        block = tree_lens(("label", None), 1, width, node_renderer=lambda key, value, depth: node)
    given_ = [(cell, node.cell_ref(x, 0)) for x, cell in enumerate(node.row(0))]
    drawn = [(cell, block.cell_ref(x, 0)) for x, cell in enumerate(block.row(0))]
    blank = (EMPTY_CELL, None)
    if all(cell == blank for cell in given_[width:]):
        assert drawn == (given_ + [blank] * width)[:width]
        return
    marker = icons.ellipsis[:width]
    hidden, ref = given_[width - len(marker)]
    mark = [(Cell(char, hidden.style), ref) for char in marker]
    assert drawn == given_[: width - len(marker)] + mark


@pytest.mark.parametrize(
    ("data", "zoom", "count"),
    [
        (["ab"] * 140, 1, "120"),
        (["ab"] * 140, 2, "120"),
        ({f"k{i}": "ab" for i in range(140)}, 1, "120"),
        ({f"k{i}": "ab" for i in range(140)}, 2, "120"),
        ("word " * 60, 2, "300"),
    ],
)
def test_a_count_of_what_is_left_out_is_never_cut(data, zoom: int, count: str) -> None:
    """Half of ``... +120 more`` would be another number."""
    found = set()
    for width in range(1, 260):
        shown = "\n".join(
            lines(shape_lens(data, zoom, width, fidelity=Fidelity(zoom, lines=20, chars=200)))
        )
        found |= {*re.findall(r"[+\[](\d+)", shown)}
        assert found <= {count}, width
    assert found == {count}


@pytest.mark.parametrize("icons", [IconSet(), ASCII_ICONS], ids=["unicode", "ascii"])
@pytest.mark.parametrize(
    "data", [{"a": "x", "b": "y", "c": "z"}, ["a", "b", "c", "d"], {*map(str, range(32))}], ids=type
)
@pytest.mark.parametrize("zoom", [1, 2])
def test_what_a_budget_leaves_out_leaves_a_mark_at_any_width(data, zoom: int, icons) -> None:
    with use_icons(icons):
        for width in range(1, 30):
            shown = lines(shape_lens(data, zoom, width, fidelity=Fidelity(zoom, lines=1)))
            text = "\n".join(shown)
            marked = any(mark in text for mark in (icons.ellipsis[:width], "..."[:width]))
            assert marked or shown == [f"set[{len(data)}]"], width
            assert "set[" not in text or "set[32]" in text or not re.search(r"\d", text), width


COUNTED = {
    "tree root": lambda width: tree_lens(("root", MANY), 0, width),
    "tree node": lambda width: tree_lens(("root", {"node": MANY}), 1, width),
    "list": lambda width: transcribe([1] * 32, 0, width),
    "dict": lambda width: transcribe(MANY, 0, width),
    "set": lambda width: transcribe(set(MANY), 0, width),
    "table": lambda width: table_lens([{"a": 1}] * 32, 0, width),
    "chart": lambda width: chart_lens([1.5] * 32, 0, width),
    "timeline": lambda width: record_timeline(RECORDS, Zoom.MINIMAL, width),
    "groups": lambda width: record_map(RECORDS, Zoom.MINIMAL, width),
    "group headers": lambda width: record_map(RECORDS, Zoom.SUMMARY, width),
    "folded frames": lambda width: render_traceback(deep(32), Zoom.SUMMARY, width, suppress=("",)),
}
MANY = dict.fromkeys(map(str, range(32)))
RECORDS = [(datetime(2026, 1, 1), "note/a", {"text": "x"})] * 32


def deep(frames: int) -> Exception:
    """An exception raised below so many frames, this one and the helper's among them."""

    def fall(n: int) -> None:
        if n:
            fall(n - 1)
        raise ValueError("x")

    try:
        fall(frames - 2)
    except ValueError as error:
        return error
    raise AssertionError


@pytest.mark.parametrize("name", COUNTED)
def test_a_count_is_whole_or_left_out(name: str) -> None:
    assert any("32" in row for row in lines(COUNTED[name](60)))
    for width in range(1, 60):
        rows = COUNTED[name](width)
        assert not re.search(r"\b3(?!2)", text(rows)), width
        assert "…" in text(rows) or lines(rows) == lines(COUNTED[name](60))


@pytest.mark.parametrize("width", [None, *range(1, 30)])
def test_what_a_budget_left_out_never_comes_back(width: int | None) -> None:
    two = transcribe({"a", "b"}, 1, width, fidelity=Fidelity(1, lines=1))
    assert "b" not in text(two)
    deep = {"a": [[[[[[["long"]]]]]]]}  # deeper than it looks for a budget
    assert "lon" not in text(transcribe(deep, 1, width, fidelity=Fidelity(1, chars=1)))


def test_one_list_in_many_places_is_looked_at_once() -> None:
    many: list = []
    many.extend([many] * 10)
    for fidelity in (Fidelity(), Fidelity(1, lines=20)):
        block, events = None, 0

        def count(*_: Any) -> Any:
            nonlocal events
            events += 1
            return count

        sys.settrace(count)
        try:
            block = transcribe({"a": many}, 1, 40, fidelity=fidelity)
        finally:
            sys.settrace(None)
        assert block.width == 40 and events < 20_000


@pytest.mark.parametrize("items", [["1", "2", "3"], ["ab"], ["abcdef", "x"], ["漢字", "b", "c"]])
def test_the_items_of_a_list_are_whole_or_marked(items: list[str]) -> None:
    whole, before = ", ".join(items), 0
    for width in range(1, 16):
        (row,) = lines(transcribe(items, 1, width))
        if display_width(whole) <= width:
            assert row == whole
        elif row.endswith(", …"):  # after whole items, and as many as leave room for it
            kept = [n for n in range(1, len(items)) if row == ", ".join([*items[:n], "…"])]
            assert kept and display_width(", ".join([*items[: kept[0] + 1], "…"])) > width
        else:
            assert row.endswith("…") and whole.startswith(row[:-1])
        letters = sum(ch.isalnum() for ch in row)
        assert letters >= before, "a wider row shows less"
        before = letters


def test_labels_that_do_not_fit_are_counted_and_the_count_is_whole_or_marked() -> None:
    labelled = {f"label {i}": i for i in range(32)}
    for width in range(1, 12):
        names = lines(chart_lens(labelled, 2, width))[-1]
        assert names == "32 labels" if width >= 9 else names.endswith("…"), width
        assert "3" not in names or "32" in names, width


def test_a_text_budget_is_for_text() -> None:
    budget = Fidelity(2, chars=5)
    assert lines(shape_lens(12345678901, 2, 10, fidelity=budget)) == ["123456789…"]
    assert lines(shape_lens("abcdefghijkl", 2, 10, fidelity=budget)) == ["abcd…"]


def test_a_callers_node_is_one_row_and_is_told_its_key_value_and_depth() -> None:
    asked: list = []

    def node(key: str, value: Any, depth: int) -> Block:
        asked.append((key, value, depth))
        return Block.text(f"<{key}>", Style())

    data = {"a": {"b": 1}}
    assert lines(tree_lens(data, 2, 40, node_renderer=node)) == ["<root>", "└─ <a>", "   └─ <b>"]
    assert asked == [("root", data, 0), ("a", {"b": 1}, 1), ("b", 1, 2)]
    with pytest.raises(ContractError, match="height 2.*nest the detail as child nodes"):
        tree_lens(data, 1, 40, node_renderer=lambda *_: Block.empty(3, 2))


class Node:
    def __init__(self, name: str, *children: Any) -> None:
        self.name, self.children = name, list(children)

    def __str__(self) -> str:
        return self.name


@pytest.mark.parametrize(
    ("data", "rows"),
    [
        (("env", {"prod": None, "eu": None}), ["env", "├─ prod: None", "└─ eu: None"]),
        (("env", ["a", "b"]), ["env", "├─ 0: a", "└─ 1: b"]),
        (("env", None), ["env"]),
        ({"env": ("prod", ["eu"])}, ["root", "└─ env: prod", "   └─ 0: eu"]),
        (Node("top", Node("leaf"), "x"), ["top", "├─ 0: leaf", "└─ 1: x"]),
        ({"b", "a"}, ["root", "├─ 0: a", "└─ 1: b"]),
        ({"at": date(2026, 1, 2), "no": []}, ["root", "├─ at: 2026-01-02", "└─ no: []"]),
        ({"log": "one\ntwo"}, ["root", "└─ log: one two"]),
        ("just text", ["just text"]),
        ({}, ["{}"]),
    ],
)
def test_what_a_tree_takes_for_a_node(data, rows: list[str]) -> None:
    assert lines(tree_lens(data, 3, 40)) == rows


# --- transcribe and shape_lens --------------------------------------------------------

lenses = st.sampled_from([transcribe, shape_lens])


@given(
    lens=lenses,
    data=nested_data,
    zoom=st.integers(1, 9),
    width=st.none() | st.integers(40, 120),
    limit=st.integers(0, 3),
)
def test_a_leaf_that_is_not_shown_left_a_mark(lens, data, zoom, width, limit) -> None:
    block = lens(data, zoom, width, fidelity=Fidelity(depth=zoom, lines=limit))
    assert width is None or block.width == width
    if set(leaves_of(data)) - set(shown(block)):
        charted = lens is shape_lens and re.search("[▁-█░]| values, ", text(block))
        assert MARK.search(text(block)) or charted


@given(data=nested_data, zoom=st.integers(0, 4))
def test_without_a_width_everything_is_as_in_a_very_wide_one(data, zoom: int) -> None:
    natural = transcribe(data, zoom, None)
    assert lines(natural) == lines(transcribe(data, zoom, 10_000))
    assert_blocks_equal(shape_lens(data, zoom, None), natural)


COLLECTIONS: list[Any] = [
    list,
    tuple,
    set,
    frozenset,
    lambda items: {f"k{i}": item for i, item in enumerate(items)},
]


@given(
    make=st.sampled_from(COLLECTIONS),
    size=st.integers(0, 45),
    zoom=st.integers(1, 3),
    limit=st.none() | st.integers(1, 30),
)
def test_items_past_the_limit_are_counted(make, size: int, zoom: int, limit: int | None) -> None:
    data = make([10**6 + i for i in range(size)])
    block = transcribe(data, zoom, None, fidelity=limit and Fidelity(depth=zoom, lines=limit))
    counted = re.search(r"\+(\d+) more", text(block))
    assert len(shown(block)) + (int(counted[1]) if counted else 0) == size
    if limit:
        assert len(shown(block)) == min(size, limit)
    name = (
        "set"
        if make is frozenset
        else "dict"
        if callable(make) and not isinstance(make, type)
        else make.__name__
    )
    assert lines(transcribe(data, 0, None)) == [f"{name}[{size}]"]


@given(size=st.integers(1, 30), width=st.integers(8, 200))
def test_the_tags_of_a_set_are_shown_or_counted(size: int, width: int) -> None:
    (row,) = lines(transcribe(set(range(size)), 2, width))
    if row != f"set[{size}]":
        counted = re.search(r" \.\.\. \+(\d+) more$", row)
        assert row.count("[") + (int(counted[1]) if counted else 0) == size


@given(size=st.integers(0, 400), limit=st.integers(0, 60))
def test_a_long_string_says_how_long_it_was(size: int, limit: int) -> None:
    """No ``Fidelity`` is a sample of it, and a limit of 0 is none."""
    for fidelity, most in ((Fidelity(chars=limit), limit or size), (None, 200)):
        row = text(transcribe("x" * size, 2, None, fidelity=fidelity))
        assert row == ("x" * size if size <= most else "x" * most + f"... [{size} chars]")


class Color(enum.IntEnum):
    RED = 1


class Size(NamedTuple):
    w: int
    h: int


@dataclass
class Login:
    user: str
    password: str = field(repr=False)


@dataclass
class Sealed:
    code: str = field(repr=False)


@pytest.mark.parametrize(
    ("value", "rows"),
    [
        (Color.RED, ["Color.RED"]),
        (Size(4, 8), ["w: 4", "h: 8"]),
        (Login("ann", "hunter2"), ["user: ann"]),
        (Sealed("x"), ["{}"]),
        (Login, ["<class 'tests.property.test_lenses.Login'>"]),
        ({"a": None, "b": True}, ["a: None", "b: True"]),
        (["a", ["b", "c"]], ["- a", "- b, c"]),
        ([], ["[]"]),
        ({}, ["{}"]),
        (set(), ["{}"]),
        (date(2026, 1, 2), ["2026-01-02"]),
    ],
)
def test_both_lenses_keep_what_a_value_declares(value: Any, rows: list[str]) -> None:
    for lens in (transcribe, shape_lens):
        assert lines(lens(value, 2, 60)) == rows


def test_a_value_in_its_containers_row_is_still_itself() -> None:
    items = [None, True, 2.5, Color.RED, (), {}, [], "a string of some length", object]
    row = "None, True, 2.5, Color.RED, (), {}, [], a string of some length, <class 'object'>"
    assert lines(transcribe(items, 1, None)) == [row]
    within = Fidelity(depth=1, lines=5, chars=4)
    assert lines(transcribe({"k": Color.RED, "s": "longer"}, 1, None, fidelity=within)) == [
        "k: Color.RED, s: lon…"
    ]
    assert lines(transcribe(Color.RED, 2, 6)) == ["Color…"]


def test_a_list_of_records_is_a_row_for_each() -> None:
    people = [Login("ann", "hunter2"), {"user": "bob", "groups": ["a", "b"]}, Size(1, 2)]
    rows = ["- user: ann", "- user: bob, groups: ['a', 'b']", "- w: 1, h: 2"]
    assert lines(transcribe(people, 1, None)) == rows
    indented = [("people: " if n == 0 else " " * 8) + row for n, row in enumerate(rows)]
    assert lines(transcribe({"people": people, "n": 3}, 2, None)) == [*indented, "n:      3"]
    # The one name for all of it doesn't use up the depth asked for.
    opened = lines(transcribe(people, 2, None))
    assert opened == rows and lines(transcribe({"people": people}, 2, None)) == indented
    assert lines(shape_lens([{"n": 1}, {"n": 2}], 1, 6)) == ["- n: 1", "- n: 2"]


def test_full_leaves_nothing_out() -> None:
    many = list(range(99))
    assert len(lines(transcribe(many, 2, None))) == 21
    assert len(lines(transcribe(many, 3, None))) == 99
    assert len(lines(transcribe(many, 2, None, fidelity=Fidelity(2)))) == 99
    assert len(lines(transcribe(many, 3, None, fidelity=Fidelity(3, lines=5)))) == 6


def test_deep_data_is_all_there_on_the_last_row() -> None:
    deep: object = {"leaf": "found"}
    for _ in range(12):
        deep = {"a": deep, "b": 2}
    for zoom in (2, 3, 9):
        assert "found" in text(transcribe(deep, zoom, None))


def test_a_list_in_itself_many_times_is_counted_and_not_written() -> None:
    node: list = []
    for _ in range(40):
        node = [node, node]
    assert lines(transcribe([{"value": node}], 2, None)) == ["- value: list[2]"]
    assert len(text(transcribe([{"value": node}], 9, None))) < 100_000


def test_one_long_value_does_not_widen_a_hundred_thousand_rows() -> None:
    long = "x" * 3_000 + "界" * 2_000
    rows = transcribe([{"n": 1}] * 9_999 + [{"n": long}], 2, None, fidelity=Fidelity(2))
    assert rows.width == 2_000 and rows.height == 10_003
    last = "".join(line.rstrip() for line in lines(rows)[9_999:])
    assert last == f"- n: {long}"


def test_full_wraps_what_it_has_no_room_for() -> None:
    said = lines(transcribe({"id": "one two three four", "n": 1}, 3, 12))
    assert [line.rstrip() for line in said] == ["id: one two", "    three", "    four", "n:  1"]


def test_only_shape_lens_guesses() -> None:
    numbers, tree = [1, 5, 9], {"a": {"b": "c"}}
    assert lines(shape_lens(numbers, 3, 30)) == lines(chart_lens(numbers, 3, 30))
    assert lines(shape_lens({"x": 1, "y": 2}, 3, 30)) == lines(chart_lens({"x": 1, "y": 2}, 3, 30))
    assert lines(shape_lens(tree, 3, 30)) == lines(tree_lens(tree, 3, 30))
    assert lines(transcribe(numbers, 2, 30)) == ["- 1", "- 5", "- 9"]
    assert lines(transcribe(tree, 2, 30)) == ["a: b: c"]
    for plain in ([True, False], [1, "two"], {"a": [], "b": {}}, 42):
        assert lines(shape_lens(plain, 2, 30)) == lines(transcribe(plain, 2, 30))


def test_a_cycle_ends_in_a_mark_and_depth_in_one_row() -> None:
    loop: list = []
    loop.append(loop)
    deep: Sequence = ["leaf"]
    for _ in range(12):
        deep = [deep]
    for lens in (transcribe, shape_lens):
        assert lines(lens(loop, 99, 40)) == ["- ↻ <cycle>"]
        assert lines(lens(deep, 99, 40)) == ["- - - - - - [[[[[[['leaf']]]]]]]"]


@given(data=nested_data, zoom=st.integers(0, 5))
def test_a_lens_without_a_width_leaves_nothing_out(data, zoom: int) -> None:
    """As in a pipe. A tree is as wide as its widest row, and a chart is 80 columns."""
    tree = tree_lens(data, zoom, None)
    assert lines(tree) == [line.rstrip() for line in lines(tree_lens(data, zoom, 500))]
    assert tree.width == max(map(display_width, lines(tree)))
    for chart in (chart_lens, flame_lens):
        numbers = {"a": 3, "b": 5}
        assert lines(chart(numbers, zoom, None)) == lines(chart(numbers, zoom, 80))


def test_a_callback_in_a_tree_without_a_width_is_whole() -> None:
    def own(key: str, value: Any, depth: int) -> Block:
        return Block.text(f"<{key}>", Style(), width=9)

    drawn = tree_lens({"a": {"b": 1}}, 2, None, node_renderer=own)
    assert (drawn.width, drawn.height) == (15, 3)
    assert lines(drawn)[1:] == ["└─ <a>", "   └─ <b>"]


@pytest.mark.parametrize("lens", [transcribe, shape_lens, tree_lens, chart_lens, flame_lens])
def test_no_width_is_one_empty_row(lens) -> None:
    for width in (0, -1):
        assert (lens({"a": 1}, 2, width).width, lens({"a": 1}, 2, width).height) == (0, 1)
