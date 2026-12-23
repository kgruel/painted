"""Buffer: 2D grid of Cells with diff and region support."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

from ._row_ops import blank_cell, cells_from_text, char_cells, check_row, cut_row, paired, tiled
from ._text_width import reach
from .cell import EMPTY_CELL, Cell, Style


@dataclass(frozen=True, slots=True)
class CellWrite:
    """A single cell change: position + new cell value (+ optional denotation ref)."""

    x: int
    y: int
    cell: Cell
    ref: str | None = None


_Clip = tuple[int, int, int, int]
"""Left, top, right and bottom of what may be written; right and bottom are outside it."""


class Buffer:
    """2D grid of Cells, row-major flat list for cache efficiency."""

    __slots__ = ("width", "height", "_cells", "_refs")

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self._cells: list[Cell] = [EMPTY_CELL] * (width * height)
        self._refs: list[str | None] | None = None

    def __setstate__(self, state: tuple[object, dict[str, object]]) -> None:
        # Pickles written by painted <= 0.6 carry the pre-rename slot name
        # (_ids); remap so they restore into the renamed slot. Removed at 1.0
        # with the rest of the id= alias surface.
        _, slots = state
        if "_ids" in slots:
            slots["_refs"] = slots.pop("_ids")
        for name, value in slots.items():
            object.__setattr__(self, name, value)
        cells, refs, w = self._cells, self._refs, self.width
        self._cells, self._refs = [], None if refs is None else []
        for i in range(0, len(cells), w or 1):
            row, lane = paired(cells[i : i + w], refs and refs[i : i + w])
            self._cells.extend(row)
            if self._refs is not None:
                self._refs.extend(lane or ())

    def _ensure_refs(self) -> list[str | None]:
        if self._refs is None:
            self._refs = cast(list[str | None], [None] * (self.width * self.height))
        return self._refs

    def _index(self, x: int, y: int) -> int | None:
        if 0 <= x < self.width and 0 <= y < self.height:
            return y * self.width + x
        return None

    def get(self, x: int, y: int) -> Cell:
        idx = self._index(x, y)
        if idx is None:
            return EMPTY_CELL
        return self._cells[idx]

    def put(self, x: int, y: int, char: str, style: Style) -> None:
        """Set one character. What falls outside the buffer is silently ignored; a wide
        character that is cut there is a blank."""
        self._put_row(x, y, char_cells(char, style), None, None, self._bounds)

    def put_ref(self, x: int, y: int, char: str, style: Style, ref: str) -> None:
        """Set one character and record a semantic ref for hit-testing."""
        self._put_row(x, y, char_cells(char, style), ref, None, self._bounds)

    def put_id(self, x: int, y: int, char: str, style: Style, id: str) -> None:
        """Deprecated alias for :meth:`put_ref` (removed at 1.0)."""
        warnings.warn(
            "Buffer.put_id is deprecated; use Buffer.put_ref",
            DeprecationWarning,
            stacklevel=2,
        )
        self.put_ref(x, y, char, style, id)

    def put_text(self, x: int, y: int, text: str, style: Style, ref: str | None = None) -> None:
        """Write a string horizontally, respecting wide characters.

        ``ref`` stamps the denotation channel on every cell the text covers; ``None``
        clears it — a write always wins, so a ref-less write over a linked cell un-links it.
        """
        self._put_text(x, y, text, style, ref, self._bounds)

    def fill(self, x: int, y: int, w: int, h: int, char: str, style: Style) -> None:
        """Fill a rectangular region with a character+style."""
        self._fill(x, y, w, h, char, style, self._bounds)

    # Everything that writes comes through `_put_row`, so it is the one place that keeps the
    # two halves of a wide character together, and the one place that clips.

    @property
    def _bounds(self) -> _Clip:
        return (0, 0, self.width, self.height)

    def _put_text(
        self, x: int, y: int, text: str, style: Style, ref: str | None, clip: _Clip
    ) -> None:
        if not clip[1] <= y < clip[3]:
            return
        # One column over, so that a wide character the edge cuts is there to be cut.
        room = clip[2] - x + 1
        self._put_row(x, y, cells_from_text(text, style, max_width=room), ref, None, clip)

    def _fill(self, x: int, y: int, w: int, h: int, char: str, style: Style, clip: _Clip) -> None:
        row = tiled(char, w, style)
        for by in range(max(y, clip[1]), min(y + h, clip[3])):
            self._put_row(x, by, row, None, None, clip)

    def _put_row(
        self,
        x: int,
        y: int,
        row: Sequence[Cell],
        ref: str | None,
        refs: Sequence[str | None] | None,
        clip: _Clip,
    ) -> None:
        """Lay whole characters on one row, inside ``clip``, which must lie on the buffer.

        ``refs`` has one for each cell; without it, all have ``ref``. Half of a wide
        character left by a cut, or by what is laid over the other half, becomes a blank
        that keeps its style and its ref.
        """
        left, top, right, bottom = clip
        start, stop = max(left - x, 0), min(right - x, len(row))
        if start >= stop or not top <= y < bottom:
            return
        if start or stop < len(row):
            row, refs = cut_row(row, start, stop), refs and refs[start:stop]
        first = y * self.width + x + start
        end = first + len(row)

        cells = self._cells
        if cells[first].char == "":
            cells[first - 1] = blank_cell(cells[first - 1].style)
        if end < len(cells) and cells[end].char == "":
            cells[end] = blank_cell(cells[end].style)
        cells[first:end] = row

        if refs is not None:
            self._ensure_refs()[first:end] = refs
        elif ref is not None:
            self._ensure_refs()[first:end] = [ref] * len(row)
        elif self._refs is not None:
            self._refs[first:end] = [None] * len(row)

    def region(self, x: int, y: int, w: int, h: int) -> BufferView:
        """Return a view that translates coordinates to a sub-region."""
        return BufferView(self, x, y, w, h)

    def hit(self, x: int, y: int) -> str | None:
        """Return the semantic ref at (x, y), if any."""
        idx = self._index(x, y)
        if idx is None or self._refs is None:
            return None
        return self._refs[idx]

    def _rows(
        self,
    ) -> tuple[tuple[tuple[Cell, ...], ...], tuple[tuple[str | None, ...], ...] | None]:
        """The cells of each row, and the refs of each row if anything here has one."""
        cells, refs, w = self._cells, self._refs, self.width
        starts = [y * w for y in range(self.height)]
        return (
            tuple(tuple(cells[at : at + w]) for at in starts),
            None if refs is None else tuple(tuple(refs[at : at + w]) for at in starts),
        )

    def diff(self, other: Buffer) -> list[CellWrite]:
        """Compare with another buffer, return list of cells that differ.

        ``self`` is the new buffer; every emitted write carries ``self``'s ref
        for its cell. Ref slots are compared whenever *either* buffer has a ref
        grid allocated, so a same-glyph/same-style cell whose only change is its
        ref still emits a write — the stale-hyperlink blind spot (design §5).
        When neither side has a ref grid — the common case — the fast
        list-equality short-circuit stays.

        A terminal may draw a character of several code points wider than it is,
        over the cells after it. Those are written again even if they are unchanged.
        """
        width = self.width
        cells = self._cells
        self_refs = self._refs

        if width != other.width or self.height != other.height:
            # Dimension mismatch: treat every cell as changed. This avoids IndexError
            # and ensures coordinates are computed against `self`'s stride. Refs come
            # from the new buffer (self).
            return [
                CellWrite(
                    i % width,
                    i // width,
                    cell,
                    self_refs[i] if self_refs is not None else None,
                )
                for i, cell in enumerate(cells)
            ]

        other_cells = other._cells
        other_refs = other._refs
        has_refs = self_refs is not None or other_refs is not None
        if not has_refs and cells == other_cells:
            return []

        writes: list[CellWrite] = []
        append = writes.append
        covered = 0
        for i, cell in enumerate(cells):
            other_cell = other_cells[i]
            ref = self_refs[i] if self_refs is not None else None
            if (
                i >= covered
                and (cell is other_cell or cell == other_cell)
                and (not has_refs or ref == (other_refs[i] if other_refs is not None else None))
            ):
                continue
            append(CellWrite(i % width, i // width, cell, ref))
            if len(cell.char) > 1:
                covered = max(covered, min(i + reach(cell.char), i - i % width + width))
        return writes

    def line_hashes(self, *, include_style: bool = True) -> list[int]:
        """Return a hash for each line.

        This is used for fast line-level comparison (e.g. scroll detection).
        Hashes are only meaningful within the current process and should not be
        persisted.

        The full hash (``include_style=True``) also mixes in the ref grid —
        it feeds repaint selection, and a line whose only change is a ref must
        not hash equal or the scroll-optimized flush leaves a stale hyperlink.
        The content hash (``include_style=False``) stays cells-only: it feeds
        scroll *detection*, and moved content is the same scroll regardless of
        its refs. A row of all-``None`` refs hashes identically to no grid.
        """
        w, h = self.width, self.height
        refs = self._refs if include_style else None
        out: list[int] = [0] * h
        idx = 0
        for y in range(h):
            v = 0x345678
            for _ in range(w):
                c = self._cells[idx]
                if include_style:
                    hv = hash(c)
                    if refs is not None:
                        r = refs[idx]
                        if r is not None:
                            hv ^= hash(r)
                else:
                    hv = hash(c.char)
                idx += 1
                v = (v * 1000003) ^ hv
            out[y] = v
        return out

    def scroll_region_in_place(
        self,
        top: int,
        bottom: int,
        n: int,
        *,
        fill: Cell = EMPTY_CELL,
    ) -> None:
        """Scroll a vertical region in-place by n lines.

        top/bottom are 0-based inclusive. Positive n scrolls up (content moves up),
        negative n scrolls down. Newly uncovered lines are filled with `fill`.
        """
        check_row((fill,))
        if n == 0:
            return

        top = max(0, top)
        bottom = min(self.height - 1, bottom)
        if top > bottom:
            return

        height = bottom - top + 1
        if abs(n) >= height:
            # Entire region becomes blank.
            for y in range(top, bottom + 1):
                start = y * self.width
                self._cells[start : start + self.width] = [fill] * self.width
                if self._refs is not None:
                    self._refs[start : start + self.width] = [None] * self.width
            return

        w = self.width

        if n > 0:
            # Scroll up: copy rows downwards in index space.
            for y in range(top, bottom - n + 1):
                dst = y * w
                src = (y + n) * w
                self._cells[dst : dst + w] = self._cells[src : src + w]
                if self._refs is not None:
                    self._refs[dst : dst + w] = self._refs[src : src + w]
            for y in range(bottom - n + 1, bottom + 1):
                start = y * w
                self._cells[start : start + w] = [fill] * w
                if self._refs is not None:
                    self._refs[start : start + w] = [None] * w
        else:
            m = -n
            # Scroll down: copy rows upwards in index space (descending y).
            for y in range(bottom, top + m - 1, -1):
                dst = y * w
                src = (y - m) * w
                self._cells[dst : dst + w] = self._cells[src : src + w]
                if self._refs is not None:
                    self._refs[dst : dst + w] = self._refs[src : src + w]
            for y in range(top, top + m):
                start = y * w
                self._cells[start : start + w] = [fill] * w
                if self._refs is not None:
                    self._refs[start : start + w] = [None] * w

    def clone(self) -> Buffer:
        """Deep copy for diff comparison."""
        buf = object.__new__(Buffer)
        buf.width = self.width
        buf.height = self.height
        buf._cells = self._cells.copy()  # Cells are frozen, shallow copy is fine
        buf._refs = self._refs.copy() if self._refs is not None else None
        return buf


class BufferView:
    """A clipped view into a Buffer with coordinate translation."""

    __slots__ = ("_buffer", "_ox", "_oy", "_w", "_h", "_bounds")

    def __init__(self, buffer: Buffer, ox: int, oy: int, w: int, h: int):
        self._buffer = buffer
        self._ox = ox
        self._oy = oy
        self._w = w
        self._h = h
        # The one place that says where a view may write: a view can hang off its buffer.
        self._bounds: _Clip = (
            max(ox, 0),
            max(oy, 0),
            min(ox + w, buffer.width),
            min(oy + h, buffer.height),
        )

    @property
    def width(self) -> int:
        return self._w

    @property
    def height(self) -> int:
        return self._h

    def put(self, x: int, y: int, char: str, style: Style) -> None:
        row = char_cells(char, style)
        self._buffer._put_row(self._ox + x, self._oy + y, row, None, None, self._bounds)

    def put_ref(self, x: int, y: int, char: str, style: Style, ref: str) -> None:
        row = char_cells(char, style)
        self._buffer._put_row(self._ox + x, self._oy + y, row, ref, None, self._bounds)

    def put_id(self, x: int, y: int, char: str, style: Style, id: str) -> None:
        """Deprecated alias for :meth:`put_ref` (removed at 1.0)."""
        warnings.warn(
            "BufferView.put_id is deprecated; use BufferView.put_ref",
            DeprecationWarning,
            stacklevel=2,
        )
        self.put_ref(x, y, char, style, id)

    def put_text(self, x: int, y: int, text: str, style: Style, ref: str | None = None) -> None:
        """Write text, clipping characters that fall outside the view.

        ``ref`` mirrors ``Buffer.put_text``: stamped on every covered cell,
        cleared by a ref-less write."""
        self._buffer._put_text(self._ox + x, self._oy + y, text, style, ref, self._bounds)

    def fill(self, x: int, y: int, w: int, h: int, char: str, style: Style) -> None:
        """Fill a region, clipping to view bounds."""
        self._buffer._fill(self._ox + x, self._oy + y, w, h, char, style, self._bounds)

    def hit(self, x: int, y: int) -> str | None:
        """Return the semantic ref at a local coordinate (or None)."""
        left, top, right, bottom = self._bounds
        x, y = self._ox + x, self._oy + y
        return self._buffer.hit(x, y) if left <= x < right and top <= y < bottom else None
