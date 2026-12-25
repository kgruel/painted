"""What painted draws by itself: every value is there, or what hides it is marked."""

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

from painted import (
    ASCII_ICONS,
    Block,
    Chart,
    Fidelity,
    Flame,
    IconSet,
    Style,
    Table,
    Tree,
    Zoom,
    draw,
    use_icons,
)
from painted.core import display_width
from painted.views import record_map, record_timeline, render_traceback
from tests.helpers import assert_blocks_equal
from tests.helpers import visible_lines as lines
from tests.property.nested import leaves_of, nested_data

MARK = re.compile(r"…|\.\.\.|\[\d{1,6}\]|\d (row|node)s?$")


def text(block: Block) -> str:
    return "\n".join(lines(block))


def shown(block: Block) -> list[int]:
    return sorted(map(int, re.findall(r"\d{7,}", text(block))))


COUNTED = {
    "tree root": lambda width: Tree(("root", MANY)).block(width, Fidelity(0)),
    "forest": lambda width: Tree(MANY).block(width, Fidelity(0)),
    "list": lambda width: draw([1] * 32, width, Fidelity(0)),
    "dict": lambda width: draw({"k": MANY}, width, Fidelity(0, lines=1)),
    "set": lambda width: draw(set(MANY), width, Fidelity(0)),
    "table": lambda width: Table([{"a": 1}] * 32).block(width, Fidelity(0)),
    "chart": lambda width: Chart([1.5] * 32).block(width, Fidelity(0)),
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


@pytest.mark.parametrize(
    ("data", "depth", "count"),
    [
        ({"n": 1, "items": ["ab"] * 140}, 1, "120"),
        (["ab"] * 140, 1, "120"),
        ({f"k{i}": "ab" for i in range(140)}, 0, "120"),
        ({f"k{i}": "ab" for i in range(140)}, 1, "120"),
        ("word " * 60, 1, "300"),
    ],
)
def test_a_count_of_what_is_left_out_is_never_cut(data, depth: int, count: str) -> None:
    """Half of ``... +120 more`` would be another number."""
    found = set()
    for width in range(1, 260):
        shown = "\n".join(lines(draw(data, width, Fidelity(depth, lines=20, chars=200))))
        found |= {*re.findall(r"[+\[](\d+)", shown)}
        assert found <= {count}, width
    assert found == {count}


@pytest.mark.parametrize("icons", [IconSet(), ASCII_ICONS], ids=["unicode", "ascii"])
@pytest.mark.parametrize(
    "data", [{"a": "x", "b": "y", "c": "z"}, ["a", "b", "c", "d"], {*map(str, range(32))}], ids=type
)
@pytest.mark.parametrize("depth", [0, 1])
def test_what_a_budget_leaves_out_leaves_a_mark_at_any_width(data, depth: int, icons) -> None:
    with use_icons(icons):
        for width in range(1, 30):
            shown = lines(draw(data, width, Fidelity(depth, lines=1)))
            text = "\n".join(shown)
            marked = any(mark in text for mark in (icons.ellipsis[:width], "..."[:width]))
            assert marked or shown == [f"{type(data).__name__}[{len(data)}]"], width
            assert "set[" not in text or "set[32]" in text or not re.search(r"\d", text), width


@pytest.mark.parametrize("name", COUNTED)
def test_a_count_is_whole_or_left_out(name: str) -> None:
    assert any("32" in row for row in lines(COUNTED[name](60)))
    for width in range(1, 60):
        rows = COUNTED[name](width)
        assert not re.search(r"\b3(?!2)", text(rows)), width
        assert "…" in text(rows) or lines(rows) == lines(COUNTED[name](60))


@pytest.mark.parametrize("width", [None, *range(1, 30)])
def test_what_a_budget_left_out_never_comes_back(width: int | None) -> None:
    two = draw({"a", "b"}, width, Fidelity(lines=1))
    assert "b" not in text(two)
    deep = {"a": [[[[[[["long"]]]]]]]}  # deeper than it looks for a budget
    assert "lon" not in text(draw(deep, width, Fidelity(0, chars=1)))


def test_one_list_in_many_places_is_looked_at_once() -> None:
    many: list = []
    many.extend([many] * 10)
    for fidelity in (Fidelity(0), Fidelity(0, lines=20)):
        block, events = None, 0

        def count(*_: Any) -> Any:
            nonlocal events
            events += 1
            return count

        sys.settrace(count)
        try:
            block = draw({"a": many}, 40, fidelity)
        finally:
            sys.settrace(None)
        assert block.width == 40 and events < 20_000


@pytest.mark.parametrize("items", [["1", "2", "3"], ["ab"], ["abcdef", "x"], ["漢字", "b", "c"]])
def test_the_items_of_a_list_are_whole_or_marked(items: list[str]) -> None:
    whole, before = ", ".join(items), 0
    for width in range(3, 16):
        (row, _) = (line[3:].rstrip() for line in lines(draw({"a": items, "b": 1}, width + 3)))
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


def test_a_text_budget_is_for_text() -> None:
    budget = Fidelity(chars=5)
    assert lines(draw(12345678901, 10, budget)) == ["123456789…"]
    assert lines(draw("abcdefghijkl", 10, budget)) == ["abcd…"]


@given(
    data=nested_data,
    depth=st.integers(0, 3),
    width=st.none() | st.integers(40, 120),
    limit=st.integers(0, 3),
)
def test_a_leaf_that_is_not_shown_left_a_mark(data, depth, width, limit) -> None:
    block = draw(data, width, Fidelity(depth, lines=limit))
    assert width is None or block.width == width
    if set(leaves_of(data)) - set(shown(block)):
        assert MARK.search(text(block))


@given(data=nested_data, depth=st.integers(0, 3))
def test_without_a_width_everything_is_as_in_a_very_wide_one(data, depth: int) -> None:
    fidelity = Fidelity(depth)
    assert lines(draw(data, None, fidelity)) == lines(draw(data, 10_000, fidelity))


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
    depth=st.integers(1, 3),
    limit=st.none() | st.integers(1, 30),
)
def test_items_past_the_limit_are_counted(make, size: int, depth: int, limit: int | None) -> None:
    data = make([10**6 + i for i in range(size)])
    block = draw(data, None, Fidelity(depth, lines=limit or 0))
    counted = re.search(r"\+(\d+) more", text(block))
    assert len(shown(block)) + (int(counted[1]) if counted else 0) == size
    if limit:
        assert len(shown(block)) == min(size, limit)


@given(size=st.integers(1, 30), width=st.integers(8, 200))
def test_the_tags_of_a_set_are_shown_or_counted(size: int, width: int) -> None:
    (row,) = lines(draw(set(range(size)), width))
    if row != f"set[{size}]":
        counted = re.search(r" \.\.\. \+(\d+) more$", row)
        assert row.count("[") + (int(counted[1]) if counted else 0) == size


@given(size=st.integers(0, 400), limit=st.integers(0, 60))
def test_a_long_string_says_how_long_it_was(size: int, limit: int) -> None:
    row = text(draw("x" * size, None, Fidelity(chars=limit)))
    most = limit or size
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
        (Login, ["<class 'tests.property.test_draw.Login'>"]),
        ({"a": None, "b": True}, ["a: None", "b: True"]),
        (["a", ["b", "c"]], ["- a", "- b, c"]),
        ([], ["[]"]),
        ({}, ["{}"]),
        (set(), ["{}"]),
        (date(2026, 1, 2), ["2026-01-02"]),
    ],
)
def test_a_value_is_written_as_what_it_declares(value: Any, rows: list[str]) -> None:
    assert lines(draw(value, 60)) == rows


def test_a_value_in_its_containers_row_is_still_itself() -> None:
    items = [None, True, 2.5, Color.RED, (), {}, [], "a string of some length", object]
    row = "None, True, 2.5, Color.RED, (), {}, [], a string of some length, <class 'object'>"
    assert lines(draw({"a": items, "b": 1}))[0] == f"a: {row}"
    within = Fidelity(0, lines=5, chars=4)
    assert lines(draw({"k": Color.RED, "s": "longer"}, None, within)) == ["k: Color.RED, s: lon…"]
    assert lines(draw(Color.RED, 6)) == ["Color…"]


@dataclass
class Team:
    lead: Login
    size: Size
    all: list[Login]

    def __post_init__(self) -> None:
        self.all = [self.lead, *self.all]


@dataclass
class Money:
    cents: int

    def __str__(self) -> str:
        return f"${self.cents / 100}"


def test_a_record_in_a_row_is_its_fields_and_several_are_how_many() -> None:
    team = Team(Login("ann", "hunter2"), Size(1, 2), [])
    row = "lead: {user: ann}, size: {w: 1, h: 2}, all: [1]"
    assert lines(draw(team, None, Fidelity(0))) == [row]
    assert lines(draw({"team": team}, None, Fidelity(0))) == [
        "team: {lead: {…}, size: {…}, all: [1]}"
    ]
    # A class that says how to write one is asked.
    assert lines(draw({"a": Money(50), "b": [Money(1)]}, None, Fidelity(0)))[0].startswith(
        "a: $0.5"
    )


def test_several_dicts_are_a_row_for_each() -> None:
    people = [Login("ann", "hunter2"), {"user": "bob", "groups": ["a", "b"]}, Size(1, 2)]
    rows = ["- user: ann", "- user: bob, groups: ['a', 'b']", "- w: 1, h: 2"]
    indented = [("people: " if n == 0 else " " * 8) + row for n, row in enumerate(rows)]
    assert lines(draw({"people": people, "n": 3})) == [*indented, "n:      3"]
    # The one name for all of it doesn't use up the depth asked for.
    opened = lines(draw(people))
    assert opened == rows and lines(draw({"people": people})) == indented


def test_several_of_a_class_are_a_table_and_of_its_own_kind_a_tree() -> None:
    sizes = [Size(1, 2), Size(30, 4)]
    assert lines(draw(sizes)) == [" w│h", "──┼─", " 1│2", "30│4"]
    assert lines(draw({"n": 1, "sizes": sizes}))[1:3] == ["sizes:  w│h", "       ──┼─"]
    assert lines(draw([Size(1, 2), Login("a", "b")]))[0].startswith("- w: 1")
    assert lines(draw([Sealed("x")])) == ["- {}"]
    page = Page("top", [Page("one", []), Page("two", [Page("in", [])])])
    tree = ["top", "├─ one", "└─ two", "   └─ in"]
    assert lines(draw(page)) == tree and lines(draw([page])) == tree
    assert lines(draw(Page("top", []))) == ["name:  top", "pages: []"]
    assert lines(draw([Page("a", []), Page("b", [])]))[0] == "name│pages"


@dataclass
class Page:
    name: str
    pages: list[Page]


def test_a_picture_and_a_block_are_themselves() -> None:
    block = Block.text("drawn", Style())
    assert draw(block, 3, Fidelity(0)) is block
    table = Table([{"a": 1}])
    assert_blocks_equal(draw(table, 9), table.block(9))


def test_deep_data_is_all_there_on_the_last_row() -> None:
    deep: object = {"leaf": "found"}
    for _ in range(12):
        deep = {"a": deep, "b": 2}
    for depth in (1, 2, 3):
        assert "found" in text(draw(deep, None, Fidelity(depth)))


def test_a_list_in_itself_many_times_is_counted_and_not_written() -> None:
    node: list = []
    for _ in range(40):
        node = [node, node]
    assert lines(draw([{"value": node}])) == ["- value: list[2]"]
    assert len(text(draw([{"value": node}], None, Fidelity(3)))) < 100_000


def test_one_long_value_does_not_widen_a_hundred_thousand_rows() -> None:
    long = "x" * 3_000 + "界" * 2_000
    rows = draw([{"n": 1}] * 9_999 + [{"n": long}])
    assert rows.width == 2_000 and rows.height == 10_003
    last = "".join(line.rstrip() for line in lines(rows)[9_999:])
    assert last == f"- n: {long}"


def test_full_wraps_what_it_has_no_room_for() -> None:
    said = lines(draw({"id": "one two three four", "n": 1}, 12, Fidelity(3)))
    assert [line.rstrip() for line in said] == ["id: one two", "    three", "    four", "n:  1"]


def test_numbers_and_dicts_are_not_a_chart_or_a_table_until_you_say_so() -> None:
    assert lines(draw([1, 5, 9], 30)) == ["- 1", "- 5", "- 9"]
    assert lines(draw({"a": {"b": "c"}}, 30)) == ["a: b: c"]
    assert lines(draw([{"n": 1}, {"n": 2}], 6)) == ["- n: 1", "- n: 2"]


def test_a_cycle_ends_in_a_mark_and_depth_in_one_row() -> None:
    loop: list = []
    loop.append(loop)
    deep: Sequence = ["leaf"]
    for _ in range(12):
        deep = [deep]
    assert lines(draw(loop, 40, Fidelity(3))) == ["- ↻ <cycle>"]
    assert lines(draw(deep, 40, Fidelity(3))) == ["- - - - - - [[[[[[['leaf']]]]]]]"]


@pytest.mark.parametrize("picture", [None, Table, Tree, Chart, Flame])
def test_no_width_is_one_empty_row(picture) -> None:
    for width in (0, -1):
        for depth in range(4):
            data = [{"a": 1}] if picture is Table else {"a": 1}
            block = draw(picture(data) if picture else data, width, Fidelity(depth))
            assert (block.width, block.height) == (0, 1)
