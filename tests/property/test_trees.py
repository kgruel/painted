"""A tree shows every leaf, or marks what hides it."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import ASCII_ICONS, Block, Cell, Fidelity, IconSet, Span, Style, Tree, use_icons
from painted.core import Line, display_width
from painted.core.cell import EMPTY_CELL
from painted.core.errors import ContractError
from painted.meaning import Bytes
from tests.helpers import visible_lines as lines
from tests.property.nested import children_of, deep_data, leaves_of, nested_data
from tests.property.strategies import styles

UNEVEN = IconSet(
    tree_branch="├──────── ", tree_last="└ ", tree_indent="│         ", tree_space="  "
)
icon_sets = st.sampled_from([IconSet(), ASCII_ICONS, UNEVEN])


def text(block: Block) -> str:
    return "\n".join(lines(block))


def shown(block: Block) -> list[int]:
    return sorted(map(int, re.findall(r"\d{7,}", text(block))))


def drawn(data: Any, depth: int, width: int | None, **given: Any) -> Block:
    return Tree(data, **given).block(width, Fidelity(depth))


def nodes(block: Block, icons: IconSet) -> list[tuple[int, str]]:
    """Each row's branch columns and what stands after them."""
    branches = [icons.tree_branch, icons.tree_last, icons.tree_indent, icons.tree_space]
    prefix = re.compile(f"(?:{'|'.join(map(re.escape, branches))})*")
    return [(prefix.match(line).end(), line[prefix.match(line).end() :]) for line in lines(block)]


@given(data=nested_data, icons=icon_sets)
def test_a_tree_shows_each_leaf_or_counts_the_children_it_keeps_closed(data, icons) -> None:
    with use_icons(icons):
        block, deeper = drawn(data, 1, 200, name="all"), drawn(data, 2, 200, name="all")
        assert shown(drawn(data, 3, 200)) == sorted(leaves_of(data))
        rows, below = nodes(block, icons), nodes(deeper, icons)
    closed = [int(n) for _, row in rows for n in re.findall(r" \[(\d+)\]$", row)]
    assert len(below) == len(rows) + sum(closed)
    opened = [re.sub(r" \[\d+\]$", "", row) for _, row in rows]
    remaining = iter(re.sub(r" \[\d+\]$", "", row) for _, row in below)
    assert all(row in remaining for row in opened)


@given(data=nested_data.filter(children_of), deep=st.booleans())
def test_without_a_name_the_first_nodes_have_no_branches(data, deep: bool) -> None:
    named = lines(drawn(data, 3 if deep else 2, None, name="all"))[1:]
    assert lines(drawn(data, 3 if deep else 1, None)) == [line[3:].rstrip() for line in named]


@given(data=deep_data, depth=st.integers(1, 3), width=st.integers(20, 34), icons=icon_sets)
def test_a_tree_counts_the_nodes_its_width_has_no_room_for(data, depth, width, icons) -> None:
    with use_icons(icons):
        block = drawn(data, depth, width)
        wide, narrow = nodes(drawn(data, depth, 200), icons), nodes(block, icons)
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


@given(data=nested_data.filter(children_of))
def test_without_depth_a_tree_is_its_number_of_nodes(data) -> None:
    count = len(children_of(data))
    assert lines(drawn(data, 0, 40)) == [f"{count} node{'s' * (count != 1)}"]
    assert lines(drawn(data, 0, 40, name="all")) == [f"all [{count}]"]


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
        block = drawn(("label", None), 1, width, node=lambda key, value, depth: node)
    given_ = [(cell, node.cell_ref(x, 0)) for x, cell in enumerate(node.row(0))]
    seen = [(cell, block.cell_ref(x, 0)) for x, cell in enumerate(block.row(0))]
    blank = (EMPTY_CELL, None)
    if all(cell == blank for cell in given_[width:]):
        assert seen == (given_ + [blank] * width)[:width]
        return
    marker = icons.ellipsis[:width]
    hidden, ref = given_[width - len(marker)]
    mark = [(Cell(char, hidden.style), ref) for char in marker]
    assert seen == given_[: width - len(marker)] + mark


def test_a_callers_node_is_one_row_and_is_told_its_key_value_and_depth() -> None:
    asked: list = []

    def node(key: str, value: Any, depth: int) -> Block:
        asked.append((key, value, depth))
        return Block.text(f"<{key}>", Style())

    data = {"a": {"b": 1}}
    assert lines(drawn(data, 2, 40, node=node)) == ["<a>", "└─ <b>"]
    assert asked == [("a", {"b": 1}, 0), ("b", 1, 1)]
    whole = drawn(data, 1, None, name="all", node=node)
    assert lines(whole) == ["<all>", "└─ <a>", "   └─ <b>"] and whole.width == 9
    with pytest.raises(ContractError, match="height 2.*one row"):
        drawn(data, 1, 40, node=lambda *_: Block.empty(3, 2))


class Node:
    def __init__(self, name: str, *children: Any) -> None:
        self.name, self.children = name, list(children)

    def __str__(self) -> str:
        return self.name


@dataclass
class Folder:
    name: str
    size: Bytes
    folders: list[Folder] = field(default_factory=list)


@dataclass
class Link:
    to: list[str]
    links: tuple[Link, ...] | None = None


@pytest.mark.parametrize(
    ("data", "rows"),
    [
        (("env", {"prod": None, "eu": None}), ["env", "├─ prod: None", "└─ eu: None"]),
        (("env", ["a", "b"]), ["env", "├─ a", "└─ b"]),
        (("env", None), ["env"]),
        ({"env": ("prod", ["eu"])}, ["env: prod", "└─ eu"]),
        ([{"a": 1}, "x"], ["0", "└─ a: 1", "x"]),
        (Node("top", Node("leaf"), "x"), ["top", "├─ leaf", "└─ x"]),
        ({"b", "a"}, ["a", "b"]),
        ({"at": date(2026, 1, 2), "no": []}, ["at: 2026-01-02", "no: []"]),
        ({"log": "one\ntwo"}, ["log: one two"]),
        ({"a\nb": ("c\nd", ["e"])}, ["a b: c d", "└─ e"]),
        ("just text", ["just text"]),
        ({}, ["{}"]),
        (Folder("a", Bytes(1024), [Folder("b", 2048)]), ["a  1K", "└─ b  2K"]),
        ([Folder("a", Bytes(1024))], ["a  1K"]),
        ({"disk": Folder("a", Bytes(1024))}, ["disk: a  1K"]),
        (
            Link(["x"], (Link(["y"]),)),
            ["['x']", "└─ 0", "   ├─ to", "   │  └─ y", "   └─ links: None"],
        ),
    ],
)
def test_what_a_tree_takes_for_a_node(data, rows: list[str]) -> None:
    assert lines(drawn(data, 3, 40)) == rows


def test_a_tree_that_is_in_itself_ends_in_a_mark() -> None:
    folder = Folder("a", Bytes(1))
    folder.folders.append(folder)
    assert lines(drawn(folder, 3, None))[-1] == "└─ ↻ <cycle>"
    loop: dict = {}
    loop["self"] = loop
    assert lines(drawn(loop, 3, None)) == ["self: ↻ <cycle>"]
    twice: list = []
    for _ in range(40):
        twice = [twice, twice]
    assert len(lines(drawn(twice, 3, None))) < 100


def test_items_past_the_limit_are_counted() -> None:
    data = {"a": list("abcde"), "b": 1, "c": 2}
    rows = lines(Tree(data).block(None, Fidelity(1, lines=2)))
    assert rows == ["a", "├─ a", "├─ b", "└─ ... +3 more", "b: 1", "... +1 more"]
