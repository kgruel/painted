"""A table read back cell by cell, and what a width too small for it leaves out."""

from __future__ import annotations

import re

from hypothesis import given
from hypothesis import strategies as st

from painted import ASCII_ICONS, Align, Block, IconSet, Line, use_icons
from painted.core import display_width
from painted.core.borders import HEAVY, BorderChars
from painted.views import Column, EllipsisSide, Fill, Overflow, TableState, table
from tests.helpers import assert_blocks_equal, row_text

icon_sets = st.sampled_from([IconSet(), ASCII_ICONS])
cells = st.text("ab漢", max_size=9)
columns = st.builds(
    Column,
    st.just(Line.plain("head")),
    st.integers(4, 9),
    align=st.sampled_from(Align),
    ellipsis=st.booleans(),
    ellipsis_side=st.sampled_from(EllipsisSide),
)


def check_cell(shown: str, whole: str, column: Column, mark: str) -> None:
    assert display_width(shown.replace("漢 ", "漢")) == column.width
    kept = shown.replace("漢 ", "漢").strip()
    if display_width(whole) <= column.width:
        assert kept == whole
        left = len(shown) - len(shown.lstrip())
        right = len(shown.replace("漢 ", "漢")) - len(shown.replace("漢 ", "漢").rstrip())
        assert (
            whole == ""
            or {
                Align.START: left == 0,
                Align.END: right == 0,
                Align.CENTER: 0 <= right - left <= 1,
            }[column.align]
        )
    elif not column.ellipsis:
        assert whole.startswith(kept)
    elif column.ellipsis_side is EllipsisSide.END:
        assert kept.endswith(mark) and whole.startswith(kept.removesuffix(mark).strip())
    else:
        assert kept.startswith(mark) and whole.endswith(kept.removeprefix(mark).strip())


@given(shape=st.lists(columns, min_size=1, max_size=4), data=st.data(), icons=icon_sets)
def test_each_cell_is_in_its_column_aligned_or_cut_as_declared(shape, data, icons) -> None:
    texts = data.draw(st.lists(st.lists(cells, max_size=len(shape)), min_size=1, max_size=3))
    with use_icons(icons):
        lines = [[Line.plain(text) for text in row] for row in texts]
        block = table(TableState(), shape, lines, len(texts))
    assert block.width == sum(column.width for column in shape) + len(shape) - 1
    assert row_text(block, 1) == "┼".join("─" * column.width for column in shape)
    for y, row in enumerate([["head"] * len(shape), *texts]):
        shown = row_text(block, y + (y > 0)).split("│")
        for text, column, cell in zip([*row, *[""] * len(shape)], shape, shown, strict=False):
            check_cell(cell, text, column, icons.ellipsis)


@given(
    sizes=st.lists(st.integers(1, 9), min_size=1, max_size=5),
    width=st.integers(1, 40),
    icons=icon_sets,
    rows=st.integers(1, 5),
)
def test_a_table_wider_than_asked_counts_the_columns_that_are_gone(
    sizes, width, icons, rows
) -> None:
    shape = [Column(Line.plain("h"), size) for size in sizes]
    data = [[Line.plain("abcdefghi"[:size]) for size in sizes]] * rows
    with use_icons(icons):
        whole = table(TableState(), shape, data, 3)
        block = table(TableState(), shape, data, 3, width=width)
    if whole.width <= width:
        assert_blocks_equal(block, whole)
        return
    starts = [sum(sizes[:i]) + i for i in range(len(sizes))]
    mark = re.escape(icons.ellipsis)
    for y in range(block.height):
        found = re.fullmatch(rf"(.*?)({mark}(?: \+(\d+)c)?)?", row_text(block, y))
        kept, counted = found[1], int(found[3] or 0)
        assert len(row_text(block, y)) == width
        assert row_text(whole, y).startswith(kept) or width < len(icons.ellipsis)
        gone = sum(start >= len(kept) for start in starts)
        if counted:
            assert counted == gone
        elif found[2]:
            assert not gone or len(f"{icons.ellipsis} +{gone}c") > width
        else:
            assert width <= len(icons.ellipsis)


def test_a_column_that_starts_where_the_cut_does_is_counted() -> None:
    shape, row = [Column(Line.plain(h), 5) for h in "ABC"], [[Line.plain("aaaaa")] * 3]
    assert row_text(table(TableState(), shape, row, 1, width=5), 0) == "… +3c"
    assert row_text(table(TableState(), shape, row, 1, width=3), 0)[-1:] == "…"


def fit(texts: list[str], width: int) -> Block:
    shape = [
        Column(Line.plain("id")),
        Column(
            Line.plain("path"), Fill(), min_width=8, ellipsis=True, ellipsis_side=EllipsisSide.START
        ),
    ]
    row = [[Line.plain(text) for text in texts]]
    return table(TableState(), shape, row, 1, width=width, overflow=Overflow.FIT)


def test_fit_shrinks_the_filling_column_and_never_drops_one() -> None:
    assert fit(["7", "a/b"], 80).width == len("id│    path")
    assert row_text(fit(["7", "src/painted/views"], 14), 2) == "7 │…nted/views"
    wide = fit(["x" * 30, "src/painted/views"], 20)
    assert wide.width == 30 + 1 + 8
    assert row_text(wide, 0).split("│")[1].strip() == "path"


def test_a_separator_may_be_two_columns_wide() -> None:
    wide = BorderChars("+", "+", "+", "+", "-", "｜", "+")
    shape = [Column(Line.plain("A"), 3), Column(Line.plain("B"), 3)]
    row = [[Line.plain("a1"), Line.plain("b1")]]
    block = table(TableState(), shape, row, 1, borders=wide)
    assert block.width == 8
    assert row_text(block, 2) == "a1 ｜ b1 "
    assert row_text(table(TableState(), shape, row, 1, borders=HEAVY), 1) == "━━━╋━━━"
