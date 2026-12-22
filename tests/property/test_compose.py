"""Composing blocks: every piece can be cut back out of the result, unchanged."""

from __future__ import annotations

from dataclasses import fields, replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import (
    Align,
    Block,
    Style,
    border,
    join_horizontal,
    join_responsive,
    join_vertical,
    pad,
    truncate,
    use_icons,
    vslice,
)
from painted.core import DOUBLE, ROUNDED, ContractError, display_width, fit_to_width, rule
from painted.icon_set import ASCII_ICONS, IconSet
from painted.palette import current_palette

from tests.property.strategies import CellSeen, any_styles, blocks, grid, styles

BLANK: CellSeen = (" ", Style(), None)
gaps = st.integers(0, 2)
several = st.lists(blocks(max_w=5, max_h=3), max_size=4)


def lift(cells: list[list], x: int, y: int, block: Block) -> list[list]:
    """Take a block's cells back out, leaving None where they were."""
    taken = [cells[row][x : x + block.width] for row in range(y, y + block.height)]
    for row in range(y, y + block.height):
        cells[row][x : x + block.width] = [None] * block.width
    return taken


def before(spare: int, align: Align) -> int:
    """How much of the spare room goes above or left. An odd cell goes after."""
    return {Align.START: 0, Align.CENTER: spare // 2, Align.END: spare}[align]


def left_over(cells: list[list]) -> set:
    return {cell for row in cells for cell in row} - {None}


@given(parts=several, gap=gaps, align=st.sampled_from(Align))
def test_a_row_of_blocks_holds_each_one_and_blanks(
    parts: list[Block], gap: int, align: Align
) -> None:
    joined = join_horizontal(*parts, gap=gap, align=align)
    height = max((b.height for b in parts), default=0)
    assert joined.height == height
    assert joined.width == sum(b.width for b in parts) + gap * max(0, len(parts) - 1)
    cells, x = grid(joined), 0
    for block in parts:
        assert lift(cells, x, before(height - block.height, align), block) == grid(block)
        x += block.width + gap
    assert left_over(cells) <= {BLANK}


@given(parts=several, gap=gaps, align=st.sampled_from(Align))
def test_a_stack_of_blocks_holds_each_one_and_blanks(
    parts: list[Block], gap: int, align: Align
) -> None:
    joined = join_vertical(*parts, gap=gap, align=align)
    width = max((b.width for b in parts), default=0)
    assert joined.width == width
    assert joined.height == sum(b.height for b in parts) + gap * max(0, len(parts) - 1)
    cells, y = grid(joined), 0
    for block in parts:
        assert lift(cells, before(width - block.width, align), y, block) == grid(block)
        y += block.height + gap
    assert left_over(cells) <= {BLANK}


@given(parts=several, gap=gaps, align=st.sampled_from(Align), room=st.integers(-1, 1))
def test_blocks_sit_side_by_side_if_they_fit_and_stack_if_not(
    parts: list[Block], gap: int, align: Align, room: int
) -> None:
    beside = join_horizontal(*parts, gap=gap, align=align)
    joined = join_responsive(*parts, available_width=beside.width + room, gap=gap, align=align)
    stacked = join_vertical(*parts, gap=gap, align=align)
    assert grid(joined) == grid(stacked if room < 0 else beside)


@given(block=blocks(), sides=st.tuples(*[st.integers(0, 3)] * 4), style=any_styles())
def test_padding_surrounds_the_block(
    block: Block, sides: tuple[int, int, int, int], style: Style
) -> None:
    left, right, top, bottom = sides
    padded = pad(block, left=left, right=right, top=top, bottom=bottom, style=style)
    assert padded.width == left + block.width + right
    assert padded.height == top + block.height + bottom
    cells = grid(padded)
    assert lift(cells, left, top, block) == grid(block)
    assert left_over(cells) <= {(" ", style, block.ref)}


@given(
    block=blocks(),
    chars=st.sampled_from([ROUNDED, DOUBLE]),
    style=styles(),
    ref=st.none() | st.just("frame"),
)
def test_a_border_is_one_cell_all_round(block: Block, chars, style: Style, ref: str | None) -> None:
    cells = grid(border(block, chars, style, ref=ref))
    assert lift(cells, 1, 1, block) == grid(block)
    across, down = [chars.horizontal] * block.width, [chars.vertical]
    frame = [
        [chars.top_left, *across, chars.top_right],
        *[down + [None] * block.width + down] * block.height,
        [chars.bottom_left, *across, chars.bottom_right],
    ]
    mark = (style, ref or block.ref)
    assert cells == [[ch and (ch, *mark) for ch in row] for row in frame]


@pytest.mark.parametrize("field", [f.name for f in fields(ROUNDED)])
def test_a_border_two_columns_wide_is_refused(field: str) -> None:
    chars, block = replace(ROUNDED, **{field: "世"}), Block.empty(2, 1)
    if field == "crossing":  # a table draws it; a border has none
        assert grid(border(block, chars)) == grid(border(block, ROUNDED))
        return
    with pytest.raises(ContractError, match="one column wide"):
        border(block, chars)


@given(
    title=st.text(alphabet="ab世é", max_size=8),
    to_spare=st.integers(-6, 4),
    title_style=st.none() | styles(),
    marker=st.sampled_from(["~", "~~~"]),
)
def test_a_title_is_whole_or_marked_or_not_there(
    title: str, to_spare: int, title_style: Style | None, marker: str
) -> None:
    style = Style(fg="red")
    width = max(0, display_width(title) + to_spare)
    with use_icons(IconSet(ellipsis=marker)):
        framed = border(Block.empty(width, 1), style=style, title=title, title_style=title_style)

    room = max(0, width - 1)  # one cell of line stays before the title
    starts = [title[:n] + marker for n in range(len(title), 0, -1)]
    choices = [f" {title} ", f" {title}", title, *starts] if title else []
    text = next((choice for choice in choices if display_width(choice) <= room), "")
    if text in starts and display_width(text) < room:
        return  # the spare column beside a cut wide character: see the next test
    (drawn,) = grid(Block.text(text, title_style or style))
    line = ("─", style, None)
    assert grid(framed)[0] == [
        ("╭", style, None),
        *[line] * min(width, 1),
        *drawn,
        *[line] * (room - len(drawn)),
        ("╮", style, None),
    ]


@given(block=blocks(max_w=8), width=st.integers(-1, 9), marker=st.sampled_from(["~", "~~~", ""]))
def test_truncating_keeps_the_start_and_marks_the_cut(
    block: Block, width: int, marker: str
) -> None:
    """A cut wide character leaves a spare column, before or after the marker: that is
    not settled (``vectors/questions.json``), nor is what to show with no room for both."""
    short = truncate(block, width, ellipsis=marker)
    if width >= block.width:
        assert short is block
        return
    assert (short.width, short.height) == (max(width, 0), block.height)
    rows = grid(short)
    if width <= len(marker):
        return
    budget = width - len(marker)
    for row, whole in zip(rows, grid(block), strict=True):
        cut_wide = display_width(whole[budget - 1][0]) == 2
        kept = budget - cut_wide
        assert row[:kept] == whole[:kept]
        assert sorted(char for char, _, _ in row[kept:]) == sorted(" " * cut_wide + marker)
        assert {(style, ref) for _, style, ref in row[kept:]} <= {whole[budget][1:]}


@given(block=blocks(), width=st.integers(-1, 12))
def test_fitting_pads_or_truncates_to_the_width(block: Block, width: int) -> None:
    fitted = fit_to_width(block, width)
    if width >= block.width:
        assert grid(fitted) == grid(pad(block, right=width - block.width))
    else:
        assert grid(fitted) == grid(truncate(block, width))


@given(block=blocks(max_h=6), offset=st.integers(-2, 7), height=st.integers(0, 7))
def test_a_slice_is_those_rows(block: Block, offset: int, height: int) -> None:
    rows = grid(block)[max(offset, 0) :][:height]
    piece = vslice(block, offset, height)
    assert (piece.width, piece.ref) == (block.width, block.ref)
    assert grid(piece) == rows


@given(width=st.integers(-1, 20), style=st.none() | styles())
def test_a_rule_fills_its_width(width: int, style: Style | None) -> None:
    drawn = style or current_palette().muted
    for char, given_char in (("─", None), ("=", "=")):
        row = [(char, drawn, None)] * width
        assert grid(rule(width, char=given_char, style=style)) == ([row] if row else [])
    with use_icons(ASCII_ICONS):
        assert {char for row in grid(rule(width)) for char, _, _ in row} <= {"-"}
