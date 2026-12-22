"""A block is a frozen rectangle, and painting it moves its cells and nothing else."""

from __future__ import annotations

import io
from itertools import product

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Cell, Line, Style, print_block
from painted.core import Buffer, ContractError, display_width

from tests.property.strategies import any_styles, blocks, grid, lines, refs

lengths = st.lists(st.integers(1, 3), max_size=3)


@given(rows=lengths, ref_rows=st.none() | lengths, width=st.integers(1, 3))
def test_only_a_rectangle_can_be_a_block(
    rows: list[int], ref_rows: list[int] | None, width: int
) -> None:
    def make() -> Block:
        return Block(
            [[Cell("a", Style())] * n for n in rows],
            width,
            refs=None if ref_rows is None else [["r"] * n for n in ref_rows],
        )

    square = [width] * len(rows)
    if rows == square and ref_rows in (None, square):
        assert (make().width, make().height) == (width, len(rows))
    else:
        with pytest.raises(ContractError, match="width|height"):
            make()


@given(block=blocks())
def test_a_block_cannot_be_changed(block: Block) -> None:
    before = grid(block)
    rows = [list(block.row(y)) for y in range(block.height)]
    links = [[ref for _, _, ref in row] for row in before]
    copy = Block(rows, block.width, refs=links)
    for given_list in (*rows, *links, rows, links):
        given_list.clear()
    assert copy.height == block.height and grid(copy) == before

    for name in ("width", "height", "ref", "other"):
        with pytest.raises(AttributeError):
            setattr(block, name, 99)
    assert grid(block) == before


@given(
    width=st.none() | st.integers(0, 4), height=st.integers(0, 3), style=any_styles(), ref=refs()
)
def test_an_empty_block_is_blanks_and_has_no_width_unless_given_one(
    width: int | None, height: int, style: Style, ref: str | None
) -> None:
    block = Block.empty(width, height, style, ref=ref)
    assert (block.width, block.height) == (width or 0, height)
    assert grid(block) == [[(" ", style, ref)] * (width or 0)] * height


W, H = 5, 3


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("edge", [0, 1], ids=["buffer", "view"])
@given(block=blocks(max_w=6), x=st.integers(-3, 4), y=st.integers(-2, 3))
def test_painting_changes_only_the_cells_the_block_covers(
    edge: int, linked: bool, block: Block, x: int, y: int
) -> None:
    painted = _paint(block, x, y, edge=edge, linked=linked)
    cells = grid(block)
    for by, bx in product(range(H + 2 * edge), range(W + 2 * edge)):
        column, row = bx - edge, by - edge
        inside = 0 <= column < W and 0 <= row < H
        if not (inside and 0 <= row - y < block.height and 0 <= column - x < block.width):
            assert painted[by][bx] == (".", Style(bg="blue"), "under" if linked else None)
            continue
        char, style, ref = cells[row - y][column - x]
        if x + _other_half(cells[row - y], column - x) in (-1, W):
            assert painted[by][bx] == (" ", style, ref)  # cut by the edge
        else:
            assert painted[by][bx] == (char, style, ref)


@given(line=lines(), x=st.integers(0, 4), linked=st.booleans())
def test_painting_a_line_is_painting_its_block(line: Line, x: int, linked: bool) -> None:
    line = line.truncate(W - x)
    block = line.to_block(None)
    assert _paint(line, x, 1, edge=1, linked=linked) == _paint(block, x, 1, edge=1, linked=linked)


def _paint(subject: Block | Line, x: int, y: int, *, edge: int, linked: bool) -> list:
    """Paint over dots, on a buffer or on a view with an edge of dots around it."""
    buffer = Buffer(W + 2 * edge, H + 2 * edge)
    for row in range(buffer.height):
        buffer.put_text(0, row, "." * buffer.width, Style(bg="blue"), "under" if linked else None)
    subject.paint(buffer.region(1, 1, W, H) if edge else buffer, x, y)
    return [
        [
            (buffer.get(bx, by).char, buffer.get(bx, by).style, buffer.hit(bx, by))
            for bx in range(buffer.width)
        ]
        for by in range(buffer.height)
    ]


def _other_half(row: list, x: int) -> int:
    """The column of the other half of a wide character, or this one."""
    if display_width(row[x][0]) == 2:
        return x + 1
    return x - 1 if x and display_width(row[x - 1][0]) == 2 else x


@given(
    pieces=st.lists(
        st.sampled_from([["a"], [" "], ["世", ""], ["世", ""], ["世"], [""]]), max_size=3
    ),
    red=st.sets(st.integers(0, 5), max_size=2),
    apart=st.sets(st.integers(0, 5), max_size=2),
)
def test_a_row_holds_whole_characters_and_reads_as_them(
    pieces: list[list[str]], red: set[int], apart: set[int]
) -> None:
    """A right half follows its left, in the same style and with the same ref."""
    chars = [char for piece in pieces for char in piece]
    row = [Cell(char, Style(fg="red") if x in red else Style()) for x, char in enumerate(chars)]
    refs = ["r" if x in apart else None for x in range(len(row))]
    halves = [
        x + 1 < len(row) and row[x + 1] == Cell("", row[x].style) and refs[x + 1] == refs[x]
        for x, char in enumerate(chars)
        if char == "世"
    ]
    if all(halves) and len(halves) == chars.count(""):
        out = io.StringIO()
        print_block(Block([row], len(row), refs=[refs]), out, use_ansi=False)
        assert out.getvalue() == "".join(chars).rstrip() + "\n"
    else:
        with pytest.raises(ContractError, match="half|halves"):
            Block([row], len(row), refs=[refs])
