"""How a table shares its width out, read back from the rule under its header."""

from __future__ import annotations

from dataclasses import replace
from itertools import combinations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Align, Line
from painted.core import display_width
from painted.views import AUTO, Column, Fill, Overflow, TableState, table

from tests.helpers import row_text

words = st.just("nine wide") | st.text(alphabet="ab世", max_size=8)
slacks = st.integers(-15, 12)


def _column(header: str, track, align: Align, least: int | None, more: int | None) -> Column:
    most = None if more is None else max(least or 0, 1) + more
    return Column(Line.plain(header), track, align, min_width=least, max_width=most)


tracks = st.sampled_from([Fill(1), Fill(2), Fill(3), AUTO, 0, 5])
columns_st = st.builds(
    _column,
    words,
    tracks,
    st.sampled_from(Align),
    st.none() | st.integers(0, 6),
    st.none() | st.integers(0, 8),
)
rows_st = st.lists(st.lists(words.map(Line.plain), max_size=4), max_size=3)
layouts = st.tuples(st.lists(columns_st, min_size=1, max_size=4), rows_st)


def widths(columns, rows, budget: int | None, overflow: Overflow = Overflow.CLIP) -> list[int]:
    block = table(TableState(), columns, rows, len(rows), width=budget, overflow=overflow)
    rule = row_text(block, 1)
    assert set(rule) <= set("─┼"), "the table was cut"
    return [len(part) for part in rule.split("┼")]


def content(columns, rows, at: int) -> int:
    texts = [columns[at].header, *(row[at] for row in rows if at < len(row))]
    return max(display_width(line.spans[0].text) for line in texts)


def within(size: int, column: Column) -> int:
    return min(max(size, column.min_width or 0), column.max_width or size + 9)


@given(layout=layouts)
def test_with_no_budget_a_column_is_as_wide_as_its_content_or_as_declared(layout) -> None:
    columns, rows = layout
    assert widths(columns, rows, None) == [
        within(c.width if isinstance(c.width, int) else content(columns, rows, at), c)
        for at, c in enumerate(columns)
    ]


@given(layout=layouts, slack=slacks)
def test_fill_columns_share_what_the_others_leave(layout, slack: int) -> None:
    columns, rows = layout
    natural = widths(columns, rows, None)
    budget = max(0, sum(natural) + len(columns) - 1 + slack)
    fills = [at for at, c in enumerate(columns) if isinstance(c.width, Fill)]
    least = {at: columns[at].min_width or 0 for at in fills}
    others = sum(size for at, size in enumerate(natural) if at not in fills) + len(columns) - 1
    room = budget - others - sum(least.values())
    if room < 0:
        assert table(TableState(), columns, rows, len(rows), width=budget).width == budget
        return

    shared = widths(columns, rows, budget)
    assert [size for at, size in enumerate(shared) if at not in fills] == [
        size for at, size in enumerate(natural) if at not in fills
    ]
    total = sum(columns[at].width.weight for at in fills)
    for at in fills:
        share = room * columns[at].width.weight / total
        capped = columns[at].max_width is not None and shared[at] == columns[at].max_width
        assert least[at] + share - 1 < shared[at] or capped
        assert shared[at] < least[at] + share + 1
    if fills:
        uncapped = [
            replace(c, max_width=None if at in fills else c.max_width)
            for at, c in enumerate(columns)
        ]
        assert sum(widths(uncapped, rows, budget)) + len(columns) - 1 == budget
    for one, other in combinations(fills, 2):
        if columns[one] == replace(columns[other], header=columns[one].header):
            assert shared[one] >= shared[other], "a spare column goes to the first"


@given(layout=layouts, over=st.integers(1, 15), under=st.integers(0, 9))
def test_fit_shrinks_only_the_fills_and_never_drops_anything(layout, over: int, under: int) -> None:
    columns, rows = layout
    fills = [at for at, c in enumerate(columns) if isinstance(c.width, Fill)]
    if len(fills) > 1:
        columns = [replace(c, min_width=None) for c in columns]  # see the next test
    natural = widths(columns, rows, None)
    seps = len(columns) - 1
    assert widths(columns, rows, sum(natural) + seps + under, Overflow.FIT) == natural

    budget = max(0, sum(natural) + seps - over)
    fitted = widths(columns, rows, budget, Overflow.FIT)
    least = [columns[at].min_width or 0 if at in fills else n for at, n in enumerate(natural)]
    assert all(a <= b <= c for a, b, c in zip(least, fitted, natural, strict=True))
    if sum(least) + seps > budget:
        assert fitted == least
    else:
        assert sum(fitted) + seps <= budget
        assert fitted == [*map(min, natural, widths(columns, rows, budget))]


@pytest.mark.xfail(strict=True, reason="what one Fill takes for its min_width, no other gives up")
def test_fit_stays_in_the_budget_when_one_of_two_fills_is_at_its_least() -> None:
    columns = [
        Column(Line.plain("a" * 9), Fill(), min_width=6),
        Column(Line.plain("a" * 9), Fill()),
    ]
    assert sum(widths(columns, [], 9, Overflow.FIT)) + 1 <= 9


@given(count=st.integers(0, 9), height=st.integers(1, 6), selected=st.integers(0, 9))
def test_a_scrolled_table_counts_every_row_it_hides(count: int, height: int, selected: int) -> None:
    names = [f"r{n}" for n in range(count)]
    state = TableState().with_count(count).move_to(selected).scroll_into_view(height)
    block = table(state, [Column(Line.plain(" " * 20))], [[Line.plain(n)] for n in names], height)
    body = [row_text(block, y).strip() for y in range(2, block.height)]
    shown = [text for text in body if text in names]
    assert len(body) == height
    if len(shown) < count:
        assert body[-1].endswith(f" {count - len(shown)} more rows")
        assert names[min(selected, count - 1)] in shown or height == 1
