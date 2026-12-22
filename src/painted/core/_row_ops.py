"""Rows of cells: built from text, cut, and checked.

A wide character takes two cells: its own, then its right half, whose character is ``""``.
No row holds one half without the other.
"""

from __future__ import annotations

from collections.abc import Sequence

from ._text_width import clusters, display_width
from .cell import Cell, Style
from .errors import ContractError

# Style → character → Cell. Styles are few and characters repeat, except where colors are
# computed: then every frame brings new styles, so it starts again when it is full.
_style_cell_maps: dict[Style, dict[str, Cell]] = {}
_STYLES_KEPT = 1024
_CHARS_KEPT = 4096


def _cells_in(style: Style) -> dict[str, Cell]:
    cells = _style_cell_maps.get(style)
    if cells is None:
        if len(_style_cell_maps) >= _STYLES_KEPT:
            _style_cell_maps.clear()
        cells = _style_cell_maps[style] = {}
    return cells


def cell_of(char: str, style: Style) -> Cell:
    """The one cell shared by everything that shows this character in this style."""
    cells = _cells_in(style)
    cell = cells.get(char)
    if cell is None:
        cell = Cell(char, style)
        if len(cells) < _CHARS_KEPT:
            cells[char] = cell
    return cell


def blank_cell(style: Style) -> Cell:
    return cell_of(" ", style)


def ascii_cells(text: str, style: Style) -> list[Cell]:
    cells = _cells_in(style)
    try:
        return list(map(cells.__getitem__, text))
    except KeyError:
        return [cell_of(ch, style) for ch in text]


def cells_from_text(text: str, style: Style, *, max_width: int | None = None) -> list[Cell]:
    """One line of text as cells, no more than ``max_width`` of them: one for each cluster,
    and a right half for each wide one. A wide one that does not fit ends the row.
    """
    if text.isascii():
        return ascii_cells(text if max_width is None else text[: max(max_width, 0)], style)

    seen = _cells_in(style)
    room = len(text) * 2 if max_width is None else max_width
    cells: list[Cell] = []
    for cluster, width, _ in clusters(text, max_width):
        room -= width
        if room < 0:
            break
        cells.append(seen.get(cluster) or cell_of(cluster, style))
        if width == 2:
            cells.append(seen.get("") or cell_of("", style))
    return cells


def char_cells(char: str, style: Style) -> list[Cell]:
    """The cells of one character: two if it is wide."""
    cell = cell_of(char, style)
    if not char:
        raise ContractError("the right half of a wide character can't be put down by itself")
    return [cell, cell_of("", style)] if display_width(cell.char) == 2 else [cell]


def tiled(char: str, columns: int, style: Style) -> list[Cell]:
    """``char`` over and over, ``columns`` wide. A column that half of it would fill is blank."""
    cells = char_cells(char, style)
    columns = max(columns, 0)
    return cells * (columns // len(cells)) + [blank_cell(style)] * (columns % len(cells))


def pad_row(cells: list[Cell], width: int, style: Style) -> list[Cell]:
    """Pad a row to ``width`` with blanks."""
    return cells + [blank_cell(style)] * (width - len(cells))


def cut_row(row: Sequence[Cell], start: int, stop: int) -> Sequence[Cell]:
    """Columns ``start`` to ``stop``. Half of a wide character that is cut there is a blank
    in its own style."""
    cut = row[start:stop]
    head = start < stop and row[start].char == ""
    tail = start < stop < len(row) and row[stop].char == ""
    if not (head or tail):
        return cut
    cut = list(cut)
    if head:
        cut[0] = blank_cell(cut[0].style)
    if tail:
        cut[-1] = blank_cell(cut[-1].style)
    return cut


def row_prefix(row: Sequence[Cell], max_width: int) -> Sequence[Cell]:
    """The characters that fit whole in the first ``max_width`` columns."""
    if 0 < max_width < len(row) and row[max_width].char == "":
        max_width -= 1
    return row[: max(max_width, 0)]


def ellipsized(
    row: Sequence[Cell], refs: Sequence[str | None] | None, width: int, marker: str
) -> tuple[list[Cell], list[str | None] | None]:
    """A row that is too wide, cut to ``width``, with ``marker`` right after what is kept.

    The marker stands for what it hides, so it has the style and the ref of the first
    character that is not shown, and so has a column left after it. It is cut itself if it
    does not fit, and never left out. Proved in ``model/Laws/Text.lean`` (``ellipsize_cuts``).
    """
    if width <= 0:
        return [], None if refs is None else []
    room = max(width - display_width(marker), 0)
    kept, hidden = list(row_prefix(row, room)), row[room].style
    rest = width - len(kept)
    cells = kept + pad_row(cells_from_text(marker, hidden, max_width=rest), rest, hidden)
    return cells, None if refs is None else [*refs[: len(kept)], *[refs[room]] * rest]


def row_text(row: Sequence[Cell]) -> str:
    return "".join([cell.char for cell in row])


def check_row(row: Sequence[Cell], refs: Sequence[str | None] | None = None) -> None:
    """Refuse half of a wide character without the other, which no width makes right."""
    text = row_text(row)
    if text.isascii() and len(text) == len(row):
        return
    left: Cell | None = None  # a wide character whose right half comes next
    for x, cell in enumerate(row):
        if cell.char == "":
            if left is None or cell.style != left.style:
                raise _half(x, cell)
            if refs is not None and refs[x] != refs[x - 1]:
                raise ContractError(f"the two halves of {left.char!r} have different refs")
            left = None
        elif left is not None:
            raise _half(x - 1, left)
        elif display_width(cell.char) == 2:
            left = cell
    if left is not None:
        raise _half(len(row) - 1, left)


def _half(x: int, cell: Cell) -> ContractError:
    return ContractError(
        f"column {x} holds half of a wide character, {cell.char!r}. One takes two cells: "
        'Cell("日", style), then Cell("", style)'
    )


def paired(
    row: Sequence[Cell], refs: Sequence[str | None] | None
) -> tuple[tuple[Cell, ...], tuple[str | None, ...] | None]:
    """A row that was pickled, and its refs, holding whole characters.

    Up to painted 0.15 the right half of a wide character was a space, or whatever had been
    written there since. Half a character that is left without the other is a blank.
    """
    cells, lane = list(row), None if refs is None else list(refs)
    owed = False  # whether the next cell is the right half of the character before it
    for x, cell in enumerate(cells):
        if cell.char == "":
            if not owed:
                cells[x] = blank_cell(cell.style)
            owed = False
        elif display_width(cell.char) == 2:
            if x + 1 < len(cells) and cells[x + 1].char in ("", " "):
                cells[x + 1] = cell_of("", cell.style)
                owed = True
                if lane is not None:
                    lane[x + 1] = lane[x]
            else:
                cells[x] = blank_cell(cell.style)
    return tuple(cells), None if lane is None else tuple(lane)
