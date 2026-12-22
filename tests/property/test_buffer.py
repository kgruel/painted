"""What each operation leaves in a Buffer, through a view or not, and what a diff reports."""

from __future__ import annotations

from typing import NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Cell, Style
from painted.core import Buffer, BufferView, ContractError, display_width
from painted.core._row_ops import _CHARS_KEPT, _STYLES_KEPT, _style_cell_maps

Held = tuple[Cell, str | None]
Place = tuple[int, int]

styles = st.sampled_from([Style(), Style(fg="red")])
refs = st.sampled_from([None, "a", "b"])
sizes = st.tuples(st.integers(1, 4), st.integers(1, 2))


def put(on: Buffer | BufferView, x: int, y: int, cell: Cell, ref: str | None) -> None:
    if ref is None:
        on.put(x, y, cell.char, cell.style)
    else:
        on.put_ref(x, y, cell.char, cell.style, ref)


class Op(NamedTuple):
    name: str
    x: int
    y: int
    text: str
    style: Style
    ref: str | None
    size: tuple[int, int]

    def do(self, on: Buffer | BufferView) -> None:
        _, x, y, text, style, ref, size = self
        if self.name == "text":
            on.put_text(x, y, text, style, ref)
        elif self.name == "fill":
            on.fill(x, y, *size, text[0], style)
        else:
            put(on, x, y, Cell(text[0], style), ref)

    def leaves(self, width: int, height: int) -> dict[Place, Held]:
        """What is new in an area of this size."""
        text, (columns, rows), ref = self.text, self.size, self.ref
        if self.name == "fill":
            each = display_width(text[0])
            text, ref = text[0] * (columns // each) + " " * (columns % each), None
        else:
            text, rows = text if self.name == "text" else text[0], 1
        halves = [half for char in text for half in (char, "")[: display_width(char)]]
        start, stop = max(0, -self.x), min(len(halves), width - self.x)
        if start < stop and halves[start] == "":
            halves[start] = " "
        if start < stop < len(halves) and halves[stop] == "":
            halves[stop - 1] = " "
        return {
            (self.x + at, y): (Cell(halves[at], self.style), ref)
            for y in range(self.y, self.y + rows)
            for at in range(start, stop)
            if 0 <= y < height
        }


ops = st.builds(
    Op,
    st.sampled_from(["text", "text", "fill", "cell"]),
    st.integers(-2, 4),
    st.integers(-1, 2),
    st.text("#漢", min_size=1, max_size=4),
    styles,
    refs,
    st.tuples(st.integers(1, 3), st.integers(1, 2)),
)


def holds(buffer: Buffer) -> dict[Place, Held]:
    return {
        (x, y): (buffer.get(x, y), buffer.hit(x, y))
        for x in range(buffer.width)
        for y in range(buffer.height)
    }


def covered(width: int, height: int) -> Buffer:
    """Every cell stands for something, so that what an operation clears can be seen."""
    buffer = Buffer(width, height)
    for x in range(width):
        for y in range(height):
            buffer.put_ref(x, y, ".", Style(), "under")
    return buffer


@st.composite
def areas(draw: st.DrawFn) -> tuple[int, int, int, int]:
    """Somewhere inside a buffer of 4 by 2."""
    x, y = draw(st.integers(0, 2)), draw(st.integers(0, 1))
    return x, y, draw(st.integers(1, 4 - x)), draw(st.integers(1, 2 - y))


@given(before=st.lists(ops, max_size=3), op=ops, area=areas())
def test_an_operation_leaves_what_fits_in_its_area_and_nothing_else(
    before: list[Op], op: Op, area: tuple[int, int, int, int]
) -> None:
    """Except that half of a wide character it wrote over the other half of is a blank, with
    all else that the character had."""

    def drawn() -> Buffer:
        buffer = covered(4, 2)
        for earlier in before:
            earlier.do(buffer)
        return buffer

    was = holds(drawn())
    for x in range(-2, 4):
        op = op._replace(x=x)
        for region in (None, area):
            buffer = drawn()
            op.do(buffer.region(*region) if region else buffer)
            left, top, width, height = region or (0, 0, 4, 2)
            new = {(left + x, top + y): h for (x, y), h in op.leaves(width, height).items()}
            expected = was | new
            for (column, y), (cell, ref) in was.items():
                other = {0: column - 1, 2: column + 1}.get(display_width(cell.char), column)
                if (column, y) not in new and (other, y) in new:
                    expected[column, y] = Cell(" ", cell.style), ref
            assert holds(buffer) == expected


@given(area=areas())
def test_a_view_finds_a_ref_inside_it_and_none_outside(area: tuple[int, int, int, int]) -> None:
    left, top, width, height = area
    buffer = Buffer(4, 2)
    for x, y in holds(buffer):
        buffer.put_ref(x, y, ".", Style(), f"{x},{y}")
    view = buffer.region(*area)
    assert (view.width, view.height) == (width, height)
    for x in range(-1, width + 1):
        for y in range(-1, height + 1):
            inside = 0 <= x < width and 0 <= y < height
            assert view.hit(x, y) == (f"{left + x},{top + y}" if inside else None)


def test_a_new_buffer_is_blank_and_so_is_everything_around_it() -> None:
    buffer = Buffer(2, 1)
    assert [buffer.get(x, 0) for x in (-1, 0, 1, 2)] == [Cell(" ", Style())] * 4
    assert buffer.get(0, 1) == Cell(" ", Style())
    assert buffer.hit(0, 0) is buffer.hit(2, 0) is None


@st.composite
def two_buffers(draw: st.DrawFn) -> tuple[Buffer, Buffer]:
    """A buffer, and one like it but for an operation or what a cell stands for, or one of
    another size."""
    size = draw(sizes)
    one = covered(*size) if draw(st.booleans()) else Buffer(*size)
    for op in draw(st.lists(ops, max_size=2)):
        op.do(one)
    if draw(st.integers(0, 3)) == 0:
        return one, covered(*draw(sizes))
    other = one.clone()
    for op in draw(st.lists(ops, max_size=1)):
        op.do(other)
    for x, y, ref in draw(st.lists(st.tuples(st.integers(0, 3), st.integers(0, 1), refs))):
        if (cell := other.get(x, y)).char:
            put(other, x, y, cell, ref)
    return one, other


@given(pair=two_buffers())
def test_a_diff_holds_each_changed_cell_once_or_every_cell_if_the_size_changed(
    pair: tuple[Buffer, Buffer],
) -> None:
    for new, old in (pair, pair[::-1]):
        writes = new.diff(old)
        same_size = (new.width, new.height) == (old.width, old.height)
        unchanged = holds(old).items() if same_size else set()
        assert {(w.x, w.y): (w.cell, w.ref) for w in writes} == dict(holds(new).items() - unchanged)
        assert len(writes) == len({(w.x, w.y) for w in writes})


@given(pair=two_buffers(), op=ops, to_the_clone=st.booleans())
def test_a_clone_is_equal_and_then_goes_its_own_way(
    pair: tuple[Buffer, Buffer], op: Op, to_the_clone: bool
) -> None:
    buffer, _ = pair
    before, clone = holds(buffer), buffer.clone()
    assert holds(clone) == before and clone.diff(buffer) == []
    written, other = (clone, buffer) if to_the_clone else (buffer, clone)
    op.do(written)
    assert holds(other) == before


def test_a_scroll_fills_the_rows_it_uncovers() -> None:
    buffer, fill = covered(1, 3), Cell("~", Style(fg="red"))
    buffer.scroll_region_in_place(0, 2, 2, fill=fill)
    assert holds(buffer) == {
        (0, 0): (Cell(".", Style()), "under"),
        (0, 1): (fill, None),
        (0, 2): (fill, None),
    }


def test_half_a_character_is_refused_wherever_it_is_put() -> None:
    buffer = Buffer(4, 2)
    for half_put in (
        lambda: buffer.put(0, 0, "", Style()),
        lambda: buffer.put_ref(9, 9, "", Style(), "r"),
        lambda: buffer.fill(0, 0, 2, 1, "", Style()),
        lambda: buffer.scroll_region_in_place(0, 1, 1, fill=Cell("日", Style())),
        lambda: buffer.scroll_region_in_place(0, 1, 1, fill=Cell("", Style())),
    ):
        with pytest.raises(ContractError, match="half"):
            half_put()
    assert holds(buffer) == holds(Buffer(4, 2))


def test_styles_that_never_come_back_are_not_kept() -> None:
    buffer = Buffer(4, 1)
    for shade in range(3 * _STYLES_KEPT):
        buffer.put(0, 0, "x", Style(fg=f"#{shade:06x}"))
    assert len(_style_cell_maps) <= _STYLES_KEPT


def test_characters_made_of_marks_are_not_all_kept() -> None:
    marks, style = range(0x300, 0x34E), Style(fg="#0a0b0c")
    shown = set()
    for one in marks:
        text = "".join(f"a{chr(one)}{chr(two)}" for two in marks)
        shown |= {cell.char for cell in Block.text(text, style).row(0)}
    assert len(_style_cell_maps[style]) <= _CHARS_KEPT < len(shown)


def test_an_accent_typed_apart_is_kept_and_takes_no_column() -> None:
    """`e` and a combining acute, as macOS writes file names, once came out as a bare `e`."""
    buffer = Buffer(3, 1)
    for on in (buffer, buffer.region(0, 0, 3, 1)):
        buffer.fill(0, 0, 3, 1, " ", Style())
        on.put_text(0, 0, "e\u0301\u0315x", Style())  # U+0315 composes with nothing
        assert buffer.get(0, 0).char[0] == "\u00e9"
        assert buffer.get(1, 0).char == "x"
