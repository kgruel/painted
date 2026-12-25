"""A table is its records: a column for each field, a row for each record, and what a width too
small for it leaves out is marked."""

from __future__ import annotations

import re
from collections import UserDict
from dataclasses import dataclass, field, replace
from datetime import timedelta
from enum import IntEnum
from typing import Any, NamedTuple

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st

from painted import (
    ASCII_ICONS,
    Align,
    Block,
    Fidelity,
    IconSet,
    Line,
    Span,
    Style,
    Table,
    Tree,
    fit_to_width,
    truncate,
    use_borders,
    use_icons,
)
from painted.core import ContractError, DeclarationError, display_width
from painted.core.borders import HEAVY, BorderChars
from painted.meaning import Bytes, Words, bad
from painted.views import AUTO, Column, EllipsisSide, Fill, ListState, TreeState
from painted.vocabulary import use_role_overrides
from tests.helpers import assert_blocks_equal, row_text
from tests.helpers import visible_lines as rows_of
from tests.property.strategies import lines


class State(Words):
    down = bad


class Level(IntEnum):
    WARN = 2


@dataclass
class Host:
    name: str
    cores: int
    secret: str = field(default="hidden\nvalue", repr=False)

    def __iter__(self):
        return iter((self.name, self.cores))


@dataclass
class Suppressed:
    secret: str = field(default="hidden", repr=False)


class Pair(NamedTuple):
    left: object
    right: object


one_line = st.text(alphabet="ab 世─\t\x00\x1b\x7f\x85\x9f", max_size=6)
numbers = st.integers(-99, 999) | st.sampled_from([0.5, -2.25])
values = numbers | one_line | st.sampled_from([True, None, Level.WARN])
keys = st.sampled_from(["a", "bb", "世", "a\tb", 1, "1"])
records = st.lists(st.dictionaries(keys, values, max_size=4), max_size=4)
icon_sets = st.sampled_from([IconSet(), ASCII_ICONS])


def names_of(rows: list[dict]) -> list:
    return list(dict.fromkeys(name for row in rows for name in row))


def written(value: Any) -> str:
    text = "Level.WARN" if value is Level.WARN else str(value)
    text = " ".join(text.splitlines()) if "\n" in text else text
    return "".join(ch if ch.isprintable() else " " for ch in text)


def aligned(text: str, width: int, *, right: bool) -> str:
    gap = " " * (width - display_width(text))
    return gap + text if right else text + gap


@given(rows=records.filter(names_of), depth=st.integers(1, 3), slack=st.none() | st.integers(0, 9))
def test_a_table_is_a_header_a_rule_and_a_row_for_each_record(rows, depth, slack) -> None:
    names = names_of(rows)
    texts = [[written(name) for name in names]]
    texts += [[written(row[name]) if name in row else "" for name in names] for row in rows]
    widths = [max(map(display_width, column)) for column in zip(*texts, strict=True)]
    is_amount = [all(type(row[n]) in (int, float) for row in rows if n in row) for n in names]
    expected = [
        "│".join(aligned(*cell, right=right) for *cell, right in zip(row, widths, is_amount))
        for row in texts
    ]
    expected.insert(1, "┼".join("─" * width for width in widths))

    natural = sum(widths) + len(widths) - 1
    block = Table(rows).block(None if slack is None else natural + slack, Fidelity(depth))
    assert block.width == natural + (slack or 0)
    assert [row_text(block, y) for y in range(block.height)] == [
        row_text(Block.text(line, width=block.width), 0) for line in expected
    ]
    assert {cell.style for y in range(2, block.height) for cell in block.row(y)} <= {Style()}


def test_without_depth_or_fields_a_table_is_how_many_rows() -> None:
    for data, said in (([], "0 rows"), ([{"a": 1}], "1 row"), ([{"a": 1}, {}], "2 rows")):
        assert rows_of(Table(data).block(20, Fidelity(0))) == [said]
    for depth in range(4):
        assert rows_of(Table([{}, Suppressed()]).block(None, Fidelity(depth))) == ["2 rows"]


def test_every_kind_of_record_says_what_its_fields_are() -> None:
    rows = [Host("api", 8), Pair(1, None), {"cores": 2}, {}, Suppressed()]
    same = [{"name": "api", "cores": 8}, {"left": 1, "right": None}, {"cores": 2}, {}, {}]
    assert_blocks_equal(Table(rows).block(), Table(tuple(same)).block())
    values = Table([("api", 8), ["db"]], columns=["name", "cores"])
    assert rows_of(values.block()) == ["name│cores", "────┼─────", "api │    8", "db  │"]


def test_columns_pick_and_order_and_more_is_for_whoever_asks() -> None:
    rows = [{"a": 1, "b": "x", "c": 3}, {"a": 2, "b": "y", "d": 4}]
    head = lambda table, depth: rows_of(table.block(None, Fidelity(depth)))[0]  # noqa: E731
    assert head(Table(rows), 1) == "a│b│c│d"
    assert head(Table(rows, columns=["c", "a"]), 1) == "c│a"
    for table in (Table(rows, more=["b"]), Table(rows, columns=["a", "b", "c", "d"], more=["b"])):
        assert (head(table, 1), head(table, 2)) == ("a│c│d", "a│c│d│b")
    titled = Table(rows, columns=[Column("a", "first"), Column("b", Line.plain("then"))])
    assert head(titled, 1) == "first│then"
    unnamed = Table([(1, "x", 9)], columns=["a", "b"], more=["c"])
    assert (head(unnamed, 1), head(unnamed, 3)) == ("a│b", "a│b│c")


def test_a_cell_can_be_styled_by_whoever_makes_it() -> None:
    red = Style(fg="red")
    rows = [{"a": Span("x", red), "b": Line((Span("y", red), Span("z")))}]
    block = Table(rows).block()
    assert [(cell.char, cell.style.fg) for cell in block.row(2)] == [
        ("x", "red"),
        ("│", None),
        ("y", "red"),
        ("z", None),
    ]


# --- What a value holds, and what doesn't fit -------------------------------------------


@dataclass
class Region:
    name: str
    hosts: list[Host]


def test_what_a_table_hides_is_open_with_more_depth() -> None:
    regions = [Region("eu", [Host("api", 8), Host("db", 4)]), Region("us", [])]
    assert rows_of(Table(regions).block()) == ["name│hosts", "────┼─────", "eu  │[2]", "us  │[]"]
    assert rows_of(Table(regions).block(None, Fidelity(2))) == [
        "- name:  eu",
        "  hosts: name│cores",
        "         ────┼─────",
        "         api │    8",
        "         db  │    4",
        "- name:  us",
        "  hosts: []",
    ]
    wide = [{"id": n, "text": "word " * 9} for n in range(3)]
    assert Table(wide).block(20).height == 5
    opened = Table(wide).block(20, Fidelity(2, lines=2))
    assert rows_of(opened)[0] == "- id:   0" and rows_of(opened)[-1] == "... +1 more"
    assert Table(wide).block(60, Fidelity(2)).height == 5, "nothing is hidden"
    assert "id" not in rows_of(Table(wide, columns=["text"]).block(20, Fidelity(2)))[0]


def test_full_has_every_amount_exactly_and_the_limit_counts_rows() -> None:
    rows = [{"size": Bytes(1_000_000)}] * 3
    assert rows_of(Table(rows).block(None, Fidelity(3)))[2] == "977K (1,000,000 bytes)"
    limited = rows_of(Table(rows).block(None, Fidelity(1, lines=1)))
    assert limited[2:] == ["977K", "... +2 more"]
    assert rows_of(Table(rows).block(20, Fidelity(1, lines=1))) == limited


@given(
    sizes=st.lists(st.integers(1, 9), min_size=1, max_size=5),
    width=st.integers(1, 40),
    icons=icon_sets,
    rows=st.integers(1, 5),
)
def test_a_table_wider_than_asked_counts_the_columns_that_are_gone(
    sizes, width, icons, rows
) -> None:
    columns = [Column(n, "h", size) for n, size in enumerate(sizes)]
    table = Table([["abcdefghi"[:size] for size in sizes]] * rows, columns)
    with use_icons(icons):
        whole, block = table.block(), table.block(width)
    if whole.width <= width:
        assert_blocks_equal(block, fit_to_width(whole, width))
        return
    ellipsis = icons.ellipsis
    rule = row_text(block, 1)
    found = re.fullmatch(rf"([─┼]*) *({re.escape(ellipsis)}(?: \+(\d+)c)?)?", rule)
    shown = [len(part) for part in found[1].split("┼")] if found and found[1] else []
    gone = len(sizes) - len(shown)
    if shown:
        least = 1 if len(sizes) == 1 else min(3, sizes[len(shown) - 1])
        assert shown[:-1] == sizes[: len(shown) - 1] and least <= shown[-1] <= sizes[len(shown) - 1]
    if gone and width >= len(ellipsis):
        assert found[2] and int(found[3] or gone) == gone
    if gone and found and found[3]:  # one more, and the count of one less, had no room
        rest = f" {ellipsis} +{gone - 1}c" if gone > 1 else ""
        more = [*sizes[: len(shown)], min(3, sizes[len(shown)])]
        assert sum(more) + len(more) - 1 + len(rest) > width
    for y in range(block.height):
        row = row_text(block, y)
        assert len(row) == width
        assert [at for at, char in enumerate(row) if char in "│┼"] == [
            at for at, char in enumerate(rule) if char == "┼"
        ]
        assert y == 1 or not gone or row.endswith(rule.split("─")[-1].strip() if shown else rule)


def test_the_columns_there_is_room_for_are_decided_before_any_is_drawn() -> None:
    table = Table([["aaaaa", "b" * 10_000, "ccccc"]], [Column("A"), Column("B"), Column("C")])
    shown = {width: row_text(table.block(width), 2) for width in (1, 3, 5, 9, 11, 17, 18)}
    assert shown == {
        1: "…",
        3: "  …",
        5: "aa… …"[:5],
        9: "aa… … +2c",
        11: "aaaaa … +2c",
        17: "aaaaa│bbbb… … +1c",
        18: "aaaaa│bbbbbbb…│cc…",
    }


def test_an_amount_is_whole_or_its_column_is_gone() -> None:
    row = {"name": "x" * 8, "size": 123456, "n": 1}
    assert row_text(Table([row]).block(16), 2) == "xxxxxxxx   … +2c"
    row["size"] = 1234567890
    assert row_text(Table([row]).block(20), 2) == "xxxxxxxx       … +2c"


def test_text_that_says_nothing_in_part_is_whole_or_its_column_is_gone() -> None:
    columns = [Column("id", min_width=AUTO), "path"]
    table = Table([["01ABCDEFGH12", "/home/kay/code"]], columns)
    shown = {width: row_text(table.block(width), 2) for width in (21, 16, 15, 12)}
    assert shown == {
        21: "01ABCDEFGH12│/home/k…",
        16: "01ABCDEFGH12│/h…",
        15: "01ABCDEFGH12  …",
        12: " " * 7 + "… +2c",
    }


def test_a_heading_is_cut_at_its_end_whichever_end_of_the_values_is_kept() -> None:
    column = Column("path", "workspace", 6, ellipsis_side=EllipsisSide.START)
    block = Table([["code/siftd"]], [column]).block()
    assert [row_text(block, 0), row_text(block, 2)] == ["works…", "…siftd"]


def test_text_has_the_room_of_the_columns_that_are_gone() -> None:
    row = ["a name to read", 1234567890, 1234567890]
    table = Table([row], ["name", "a", "b"])
    assert row_text(table.block(19), 2) == "a name to re… … +2c"


# --- Widths, read back from the rule ----------------------------------------------------

words = st.just("nine wide") | st.text(alphabet="ab世", max_size=30)


def _column(name: int, title: str, width, least: int | None, more: int | None) -> Column:
    most = None if more is None else max(least or 0, 1) + more
    return Column(name, title, width, min_width=least, max_width=most)


@st.composite
def layouts(draw) -> tuple[list[Column], list[list[Any]]]:
    tracks = st.sampled_from([Fill(1), Fill(2), Fill(3), AUTO, AUTO, 5])
    limits = st.none() | st.integers(0, 8)
    count = draw(st.integers(1, 4))
    columns = [_column(n, *draw(st.tuples(words, tracks, limits, limits))) for n in range(count)]
    kinds = [draw(st.sampled_from([words, st.integers(0, 10**9)])) for _ in columns]
    size = draw(st.integers(1, 3))
    return columns, [[draw(kind) for kind in kinds] for _ in range(size)]


def widths(columns, rows, budget: int | None) -> list[int] | None:
    """Each column's, or None if the table was cut."""
    rule = row_text(Table(rows, columns).block(budget), 1).rstrip()
    return [len(part) for part in rule.split("┼")] if set(rule) <= set("─┼") else None


def within(size: int, column: Column) -> int:
    return max(min(size, column.max_width or size), column.min_width or 0)


@given(layout=layouts())
def test_with_no_budget_a_column_is_as_wide_as_its_content_or_as_declared(layout) -> None:
    columns, rows = layout
    texts = [[c.title for c in columns], *([str(value) for value in row] for row in rows)]
    content = [max(map(display_width, column)) for column in zip(*texts)]
    assert widths(columns, rows, None) == [
        c.width if isinstance(c.width, int) else within(size, c)
        for size, c in zip(content, columns)
    ]


@given(layout=layouts(), slack=st.integers(0, 12))
@example(layout=([Column(n, "h", Fill()) for n in range(3)], [["x"] * 3]), slack=5)
def test_fill_columns_share_what_is_left(layout, slack: int) -> None:
    columns, rows = layout
    natural = widths(columns, rows, None)
    assume(sum(natural) + slack)
    shared = widths(columns, rows, sum(natural) + len(columns) - 1 + slack)
    fills = {at: c.width.weight for at, c in enumerate(columns) if isinstance(c.width, Fill)}
    for at, (before, after) in enumerate(zip(natural, shared, strict=True)):
        capped = columns[at].max_width is not None and after == within(after, columns[at])
        share = slack * fills.get(at, 0) / (sum(fills.values()) or 1)
        assert abs(after - before - share) < 1.5 or (at in fills and capped)
    if fills and all(columns[at].max_width is None for at in fills):
        assert sum(shared) == sum(natural) + slack


@given(layout=layouts(), over=st.integers(1, 40))
def test_the_widest_text_gives_way_first_and_an_amount_never_does(layout, over: int) -> None:
    columns, rows = layout
    natural = widths(columns, rows, None)
    budget = max(1, sum(natural) + len(columns) - 1 - over)
    fitted = widths(columns, rows, budget)
    is_text = [
        not isinstance(c.width, int) and any(isinstance(row[at], str) for row in rows)
        for at, c in enumerate(columns)
    ]
    least = [
        (
            min(n, max(8, display_width(c.title)) if c.min_width is None else c.min_width)
            if text
            else n
        )
        for c, n, text in zip(columns, natural, is_text)
    ]
    if fitted is None or any(a > b for a, b in zip(least, fitted)):  # and then the last is cut
        assert sum(least) + len(columns) - 1 > budget
        return
    assert all(a <= b <= c for a, b, c in zip(least, fitted, natural, strict=True))
    given_way = [b for b, c in zip(fitted, natural) if b < c]
    kept = [b for a, b, text in zip(least, fitted, is_text) if text and b > a]
    assert not kept or max(kept) <= max([*given_way, *kept])
    assert sum(fitted) + len(columns) - 1 >= budget - len(columns)


cells = st.text("ab漢", max_size=9)
shapes = st.builds(
    lambda width, align, side: Column("head", None, width, align, ellipsis_side=side),
    st.integers(4, 9),
    st.sampled_from(Align),
    st.sampled_from(EllipsisSide),
)


def check_cell(shown: str, whole: str, column: Column, mark: str) -> None:
    assert display_width(shown) == column.width
    kept = shown.strip()
    if display_width(whole) <= column.width:
        assert kept == whole
        left = len(shown) - len(shown.lstrip())
        right = len(shown) - len(shown.rstrip())
        placed = {Align.START: left == 0, Align.END: right == 0, Align.CENTER: right - left <= 1}
        assert whole == "" or placed[column.align]
    elif column.ellipsis_side is EllipsisSide.END:
        assert kept.endswith(mark) and whole.startswith(kept.removesuffix(mark).strip())
    else:
        assert kept.startswith(mark) and whole.endswith(kept.removeprefix(mark).strip())


@given(shape=st.lists(shapes, min_size=1, max_size=4), data=st.data(), icons=icon_sets)
def test_each_cell_is_in_its_column_aligned_or_cut_as_declared(shape, data, icons) -> None:
    named = [replace(column, name=n, title="head") for n, column in enumerate(shape)]
    texts = data.draw(st.lists(st.lists(cells, max_size=len(shape)), min_size=1, max_size=3))
    with use_icons(icons):
        block = Table(texts, named).block()
    assert row_text(block, 1) == "┼".join("─" * column.width for column in shape)
    for y, row in enumerate([["head"] * len(shape), *texts]):
        shown = row_text(block, y + (y > 0)).split("│")
        for text, column, cell in zip([*row, *[""] * len(shape)], shape, shown, strict=False):
            check_cell(cell, text, column, icons.ellipsis)


def test_a_separator_may_be_two_columns_wide() -> None:
    table = Table([["a1", "b1"]], [Column("A", width=3), Column("B", width=3)])
    with use_borders(BorderChars("+", "+", "+", "+", "-", "｜", "+")):
        assert table.block().width == 8 and row_text(table.block(), 2) == "a1 ｜b1 "
    with use_borders(HEAVY):
        assert row_text(table.block(), 1) == "━━━╋━━━"


def links(block: Block, y: int, start: int, width: int) -> list[tuple[str, str | None]]:
    """The character and the ref of each cell in part of a row."""
    cells = block.row(y)[start : start + width]
    return [(cell.char, block.cell_ref(start + i, y)) for i, cell in enumerate(cells)]


@given(head=st.lists(lines(), min_size=1, max_size=3), data=st.data())
def test_each_cell_of_a_table_keeps_the_refs_of_its_line(head, data) -> None:
    sizes = [data.draw(st.integers(1, 9)) for _ in head]
    row = st.lists(lines(), min_size=len(head), max_size=len(head))
    rows = data.draw(st.lists(row, min_size=1, max_size=4))
    columns = [Column(n, line, width) for n, (line, width) in enumerate(zip(head, sizes))]
    block = Table(rows, columns).block()
    for y, drawn in [(0, head), *enumerate(rows, start=2)]:
        start = 0
        for line, width in zip(drawn, sizes, strict=True):
            whole = line.to_block(None)
            cell = truncate(whole, width) if whole.width > width else line.to_block(width)
            assert links(block, y, start, width) == links(cell, 0, 0, width)
            start += width + 1


def test_a_window_is_drawn_again_when_the_theme_is_another() -> None:
    table, tree = Table([{"at": State.down}]), Tree({"at": State.down})
    for picture, state, y in ((table, ListState(), 2), (tree, TreeState(), 0)):
        styles = []
        for style in (None, Style(fg="blue"), Style(fg="green")):
            with use_role_overrides({} if style is None else {"error": style}):
                window = picture.window(state, 20, 4, selected_style=Style())
                styles.append({cell.style.fg for cell in window.row(y)} - {None})
        assert styles[1:] == [{"blue"}, {"green"}] and styles[0] not in styles[1:]


def test_values_without_a_name_and_impossible_columns_are_refused() -> None:
    with pytest.raises(ContractError, match="row 1 of the Table has 3 values and columns= names 2"):
        Table([(1, 2), (1, 2, 3)], ["a", "b"]).block()
    assert row_text(Table([(1,)], ["a", "b"]).block(), 2) == "1│ "
    # Named once in all, whether it's shown or in what opens.
    both = Table([(1, 2)], ["a"], more=["a", "b"])
    assert both.selected(ListState().with_count(1)) == {"a": 1, "b": 2}
    for bad in ({"width": -1}, {"min_width": -1}, {"max_width": -2}):
        with pytest.raises(DeclarationError, match="less than nothing"):
            Column("a", **bad)
    for weight in (0, -1, float("nan"), float("inf")):
        with pytest.raises(DeclarationError, match="share of the room"):
            Fill(weight)


# --- A window ---------------------------------------------------------------------------


def test_a_window_is_part_of_the_table_with_its_row_marked() -> None:
    table = Table([{"n": n, "text": "x" * n} for n in range(9)])
    state = ListState().with_count(9).move_to(5)
    window = table.window(state, 30, 6)
    assert (window.width, window.height) == (30, 6)
    whole = table.block(30)
    marked = [y for y in range(6) if window.row(y)[0].style.reverse]
    assert len(marked) == 1 and row_text(window, marked[0]) == row_text(whole, 2 + 5)
    assert row_text(window, 0) == row_text(whole, 0)
    assert "6 more rows" in row_text(window, 5)
    plain = table.window(state, 30, 6, selected_style=Style())
    assert not any(plain.row(y)[0].style.reverse for y in range(6))
    # Going back up moves the mark and not the rows, for whoever keeps the state.
    kept = table.scrolled(state, 6)
    up = table.window(kept.move_up(), 30, 6)
    assert [row_text(up, y) for y in range(6)] == [row_text(window, y) for y in range(6)]
    for width, height in ((0, 5), (5, 0), (9, 1), (9, 2)):
        small = table.window(state, width, height)
        assert (small.width, small.height) == (width, height)


# --- What isn't a table -----------------------------------------------------------------


def _unread():
    pytest.fail("read an iterable it should refuse")
    yield


@pytest.mark.parametrize(
    "data",
    ["", b"", memoryview(b""), set(), {}.keys(), 5, _unread(), {"a": 1}, Host("a", 1)],
    ids=lambda v: type(v).__name__,
)
def test_only_a_list_is_a_table(data: Any) -> None:
    with pytest.raises(ContractError, match=f"needs a list of rows, not a {type(data).__name__}"):
        Table(data)


@pytest.mark.parametrize("bad", [42, "a", None, (2,), UserDict(a=2)], ids=repr)
def test_a_row_that_is_not_a_record_is_named(bad: object) -> None:
    with pytest.raises(ContractError, match=rf"row 1 .*{type(bad).__name__}.*columns="):
        Table([{"a": 1}, bad, {"a": 3}]).block()
    if not isinstance(bad, tuple):
        with pytest.raises(ContractError, match="row 0"):
            Table([bad], columns=["a"]).block()


def test_a_length_of_time_is_an_amount() -> None:
    rows = [{"took": timedelta(seconds=n), "ok": True} for n in (5, 65)]
    assert rows_of(Table(rows).block())[2:] == ["   5s│True", "1m 5s│True"]
