"""What each operation leaves in a Buffer, through a view or not, and what a diff reports."""

from __future__ import annotations

from typing import NamedTuple

from hypothesis import given
from hypothesis import strategies as st

from painted import Cell, Style
from painted.core import Buffer, BufferView, display_width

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
            on.fill(x, y, *size, "#", style)
        else:
            put(on, x, y, Cell("#", style), ref)

    def leaves(self, width: int, height: int) -> dict[Place, Held]:
        """What is new in an area of this size. A wide character that is cut is blank, and
        stands for nothing."""
        out: dict[Place, Held] = {}
        if self.name == "text":
            x = self.x
            for char in self.text:
                columns = range(x, x + display_width(char))
                cut = len(columns) == 2 and not (0 <= x and x + 1 < width)
                for column, half in zip(columns, "  " if cut else char + " "):
                    out[column, self.y] = Cell(half, self.style), None if cut else self.ref
                x = columns.stop
        else:
            columns, rows = self.size if self.name == "fill" else (1, 1)
            held = Cell("#", self.style), None if self.name == "fill" else self.ref
            out = {(self.x + x, self.y + y): held for x in range(columns) for y in range(rows)}
        return {(x, y): held for (x, y), held in out.items() if 0 <= x < width and 0 <= y < height}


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


@given(op=ops, area=areas())
def test_an_operation_leaves_what_fits_in_its_area_and_nothing_else(
    op: Op, area: tuple[int, int, int, int]
) -> None:
    for x in range(-2, 4):
        op = op._replace(x=x)
        on = covered(4, 2)
        op.do(on)
        assert holds(on) == holds(covered(4, 2)) | op.leaves(4, 2)

        left, top, width, height = area
        buffer = covered(4, 2)
        op.do(buffer.region(*area))
        new = {(left + x, top + y): held for (x, y), held in op.leaves(width, height).items()}
        assert holds(buffer) == holds(covered(4, 2)) | new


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
        put(other, x, y, other.get(x, y), ref)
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


def test_an_accent_typed_apart_is_kept_and_takes_no_column() -> None:
    """`e` and a combining acute, as macOS writes file names, once came out as a bare `e`."""
    buffer = Buffer(3, 1)
    for on in (buffer, buffer.region(0, 0, 3, 1)):
        buffer.fill(0, 0, 3, 1, " ", Style())
        on.put_text(0, 0, "e\u0301\u0315x", Style())  # U+0315 composes with nothing
        assert buffer.get(0, 0).char[0] == "\u00e9"
        assert buffer.get(1, 0).char == "x"
