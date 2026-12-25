"""Several of the same thing, a row for each."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from enum import Enum
from functools import cached_property
from typing import TYPE_CHECKING, Any

from ...core._normalize import freeze_fields
from ...core._text_width import display_width, truncate_count
from ...core.block import Block
from ...core.borders import current_borders
from ...core.buffer import Buffer
from ...core.cell import Style
from ...core.compose import Align, fit_to_width, join_vertical, pad, truncate
from ...core.errors import ContractError
from ...core.fidelity import Fidelity
from ...core.span import Line, Span
from ...core.zoom import Zoom
from ...palette import current_palette
from ...viewport import frame_capacity
from .._frame import evidence_row
from ..components._line_ellipsis import EllipsisSide, ellipsize_line
from ._picture import Picture
from ._records import child_count, holds_records, inline, meant_fields, text_of

if TYPE_CHECKING:
    from ..components._list_view import ListState

__all__ = ["AUTO", "Column", "Fill", "Table"]


class _Auto:
    def __repr__(self) -> str:
        return "AUTO"


AUTO = _Auto()
"""As wide as what's in the column. Text gives way if there isn't room; an amount doesn't."""


@dataclass(frozen=True)
class Fill:
    """A column that takes the room that's left, shared with others by ``weight``."""

    weight: float = 1.0


@dataclass(frozen=True)
class Column:
    """One column, where its name alone doesn't say enough.

    ``name`` is the field it shows. ``title`` heads it, if that's to be something else.
    ``width`` is ``AUTO``, ``Fill()`` or a number of columns, and ``min_width`` and
    ``max_width`` limit it. Amounts align right unless ``align`` says otherwise.
    ``ellipsis_side`` is the end that is cut when there isn't room: ``START`` keeps the end
    of a path.
    """

    name: Any
    title: str | Line | None = None
    width: int | _Auto | Fill = AUTO
    align: Align | None = None
    min_width: int | None = None
    max_width: int | None = None
    ellipsis_side: EllipsisSide = EllipsisSide.END

    def clamped(self, width: int) -> int:
        if self.max_width is not None:
            width = min(width, self.max_width)
        return max(width, self.min_width or 0, 0)


@dataclass(frozen=True)
class Table(Picture):
    """A row for each of ``data``.

        Table(services)
        Table(services, columns=["name", "state"], more=["latency"])
        Table([("Oslo", 3), ("Rome", 0)], columns=["city", "rain"])

    A row is one of your classes, a NamedTuple, a dict, or plain values in the order of
    ``columns``. A value can also be a ``Span`` or a ``Line`` you styled yourself.

    ``columns`` picks and orders the fields; without it there is one for each. ``more`` are
    fields to show from ``-v`` on. Where a table hides something, ``-v`` shows each row as its
    fields instead: if it's too wide, or a value has records of its own.
    """

    data: Sequence[Any]
    columns: Sequence[Any] | None = None
    more: Sequence[Any] = ()
    _grids: dict[Any, _Grid] = field(default_factory=dict, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if isinstance(self.data, (str, bytes, bytearray, memoryview, Mapping)) or not isinstance(
            self.data, Sequence
        ):
            raise ContractError(
                f"a Table needs a list of rows, not a {type(self.data).__name__}"
                + ("; put it in a list for one row" if meant_fields(self.data) is not None else "")
            )
        freeze_fields(self, "data", "more")
        if self.columns is not None:
            freeze_fields(self, "columns")

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        return self._block(width, fidelity, frozenset(), 0)

    def _block(
        self, width: int | None, fidelity: Fidelity, seen: frozenset[int], depth: int
    ) -> Block:
        if width is not None and width <= 0:
            return Block.empty(0, 1)
        if fidelity.depth <= Zoom.MINIMAL:
            count = len(self.data)
            text = f"{count} row{'' if count == 1 else 's'}"
            return Block.text(truncate_count(text, width), Style(), width=width)
        columns, records = self._read(fidelity)
        if not columns:
            return self.block(width, fidelity.with_depth(Zoom.MINIMAL))
        shown = records[: fidelity.lines] if fidelity.has_line_limit else records
        grid = _Grid.of(columns, shown, fidelity)
        if fidelity.depth >= Zoom.DETAILED and grid.hides_something(shown, width):
            from ._default import opened

            kept = [{c.name: r[c.name] for c in columns if c.name in r} for r in shown]
            return opened(kept, width, fidelity, seen, depth, len(records) - len(shown))
        block = grid.block(width)
        if left_out := len(records) - len(shown):
            note = f"... +{left_out} more"
            if width is not None:
                note = truncate_count(note, width)
            block = join_vertical(block, Block.text(note, current_palette().muted))
        return block if width is None else fit_to_width(block, width)

    def window(
        self,
        state: ListState,
        width: int,
        height: int,
        fidelity: Fidelity = Fidelity(),
        *,
        selected_style: Style = Style(reverse=True),
    ) -> Block:
        """The part of the table that ``state`` is at, its row in ``selected_style``, exactly
        ``width`` by ``height``. For an app of your own that has the keys: keep the state that
        ``scrolled`` gives you between frames, so that it moves only as far as it has to.

        Every row is read once to find how wide the columns are, so keep the ``Table`` for as
        long as its rows are the same, and make a new one when they change."""
        if width <= 0 or height <= 0:
            return Block.empty(max(width, 0), max(height, 0))
        # What is said about a value can change with the palette.
        asked = (fidelity, current_palette())
        if (grid := self._grids.get(asked)) is None:
            self._grids.clear()
            grid = self._grids[asked] = _Grid.of(*self._read(fidelity), fidelity)
        rows = height - 2
        if not grid.columns or rows < 1:
            return pad(evidence_row(0, len(self.data), width), bottom=height - 1)
        state = self.scrolled(state, height)
        start = state.scroll_offset
        shown = frame_capacity(rows, len(grid.cells))
        block = grid.block(
            width, start=start, height=shown, selected=(state.selected, selected_style)
        )
        below = len(grid.cells) - start - shown
        if rows > shown and below + start > 0:
            block = join_vertical(block, evidence_row(start, max(below, 0), width))
        return fit_to_width(pad(block, bottom=height - block.height), width)

    def scrolled(self, state: ListState, height: int) -> ListState:
        """``state`` over these rows, with the one it's at in a ``window`` of this height."""
        return state.with_count(len(self.data)).with_visible(max(0, height - 2))

    def selected(self, state: ListState) -> Any:
        """The record ``state`` is at, None if there are no rows. A row that is only values has
        them by the names of its columns."""
        if not self.data:
            return None
        value = self.data[state.with_count(len(self.data)).selected]
        if meant_fields(value) is not None:
            return value
        return dict(zip(self._order(), value))

    def _order(self) -> list[Any]:
        """The names that ``columns`` and ``more`` give the values of a row, in order."""
        return [_column(c).name for c in (*(self.columns or ()), *self.more)]

    def _read(self, fidelity: Fidelity) -> tuple[list[Column], list[dict[Any, Any]]]:
        """The columns to show, and each row by the names of its fields."""
        given = None if self.columns is None else [_column(c) for c in self.columns]
        more = [_column(c) for c in self.more]
        order = self._order()
        records: list[dict[Any, Any]] = []
        for index, row in enumerate(self.data):
            record = meant_fields(row)
            if record is None:
                if given is None or isinstance(row, str) or not isinstance(row, Sequence):
                    raise ContractError(
                        f"row {index} of the Table is a {type(row).__name__}: a row is a record, "
                        "or a list of values when columns= names them"
                    )
                record = dict(zip(order, row))
            records.append(record)
        if given is None:
            names = dict.fromkeys(name for record in records for name in record)
            extra = {c.name for c in more}
            given = [_column(name) for name in names if name not in extra]
        else:
            extra = {c.name for c in more}
            given = [c for c in given if c.name not in extra]
        if fidelity.depth >= Zoom.DETAILED:
            given += more
        return given, records


def _column(given: Any) -> Column:
    return given if isinstance(given, Column) else Column(given)


def _is_amount(value: Any) -> bool:
    return isinstance(value, (int, float, timedelta)) and not isinstance(value, (bool, Enum))


def _one_line(text: str) -> str:
    return " ".join(text.splitlines()) if "\n" in text or "\r" in text else text


def _cell(value: Any, fidelity: Fidelity) -> Line:
    if isinstance(value, Line):
        return value
    if isinstance(value, Span):
        return Line((value,))
    if holds_records(value):
        return Line.plain(f"[{child_count(value)}]", current_palette().muted)
    spans = inline(value, fidelity)
    return Line(tuple(Span(_one_line(s.text), s.style, ref=s.ref) for s in spans))


# How far a column of text gives way before a column is left out.
_LEAST = 8


@dataclass(frozen=True)
class _Grid:
    """The rows of a table as text, before anything is measured against a width."""

    columns: tuple[Column, ...]
    heads: tuple[Line, ...]
    cells: tuple[tuple[Line, ...], ...]
    amounts: tuple[bool, ...]

    @classmethod
    def of(cls, columns: list[Column], records: list[dict[Any, Any]], fidelity: Fidelity) -> _Grid:
        heads = tuple(
            c.title
            if isinstance(c.title, Line)
            else Line.plain(_one_line(text_of(c.name if c.title is None else c.title)))
            for c in columns
        )
        nothing = Line(())
        cells = tuple(
            tuple(_cell(r[c.name], fidelity) if c.name in r else nothing for c in columns)
            for r in records
        )
        amounts = tuple(
            bool(present := [r[c.name] for r in records if c.name in r])
            and all(map(_is_amount, present))
            for c in columns
        )
        return cls(tuple(columns), heads, cells, amounts)

    @cached_property
    def natural(self) -> list[int]:
        """Each column's width with all the room there is."""
        return [
            c.width
            if isinstance(c.width, int)
            else c.clamped(max([self.heads[i].width, *(row[i].width for row in self.cells)]))
            for i, c in enumerate(self.columns)
        ]

    def hides_something(self, records: list[dict[Any, Any]], width: int | None) -> bool:
        gaps = display_width(current_borders().vertical) * (len(self.columns) - 1)
        if width is not None and sum(self.natural) + gaps > width:
            return True
        return any(holds_records(r.get(c.name)) for r in records for c in self.columns)

    def widths(self, available: int | None) -> list[int]:
        """Each column's width: what is in it, with what's left over for ``Fill``. Too wide,
        the widest text gives way first."""
        widths = list(self.natural)
        if available is None:
            return widths
        room = available - sum(widths)
        if room >= 0:
            fills = {
                i: c.width.weight for i, c in enumerate(self.columns) if isinstance(c.width, Fill)
            }
            total = sum(fills.values())
            for i, weight in fills.items():
                part = room if weight == total else int(room * weight / total)
                widths[i] = self.columns[i].clamped(widths[i] + part)
                room, total = room - part, total - weight
            return widths
        least = [
            w
            if isinstance(c.width, int) or self.amounts[i]
            else min(w, max(_LEAST, self.heads[i].width) if c.min_width is None else c.min_width)
            for i, (c, w) in enumerate(zip(self.columns, widths))
        ]
        low, high = 0, max(widths)  # the width that no column of text goes over
        while low < high:
            most = (low + high + 1) // 2
            if sum(min(w, max(most, m)) for w, m in zip(widths, least)) <= available:
                low = most
            else:
                high = most - 1
        return [min(w, max(low, m)) for w, m in zip(widths, least)]

    def block(
        self,
        width: int | None,
        *,
        start: int = 0,
        height: int | None = None,
        selected: tuple[int, Style] | None = None,
    ) -> Block:
        borders, palette = current_borders(), current_palette()
        bar = borders.vertical
        gap = display_width(bar)
        gaps = gap * (len(self.columns) - 1)
        widths = self.widths(None if width is None else width - gaps)
        if height is None:
            height = len(self.cells)
        rows = self.cells[start : start + height]
        buf = Buffer(sum(widths) + gaps, 2 + len(rows))

        def draw(y: int, cells: Sequence[Line], style: Style) -> None:
            x = 0
            for i, (cell, wide) in enumerate(zip(cells, widths)):
                if i:
                    buf.put_text(x - gap, y, bar, style)
                buf.fill(x, y, wide, 1, " ", style)
                side = self.columns[i].ellipsis_side
                if cell.width > wide:
                    cell = ellipsize_line(cell, wide, side, whole_numbers=self.amounts[i])
                align = self.columns[i].align or (Align.END if self.amounts[i] else Align.START)
                free = wide - cell.width
                left = {Align.START: 0, Align.END: free}.get(align, free // 2)
                line = Line(cell.spans, style.merge(cell.style))
                line.paint(buf.region(x + left, y, wide - left, 1), 0, 0)
                x += wide + gap

        heading = palette.accent.merge(Style(bold=True))
        draw(0, self.heads, heading)
        x = 0
        for i, wide in enumerate(widths):
            if i:
                buf.put_text(x - gap, 1, borders.crossing * gap, palette.muted)
            buf.put_text(x, 1, borders.horizontal * wide, palette.muted)
            x += wide + gap
        for n, row in enumerate(rows):
            draw(2 + n, row, selected[1] if selected and start + n == selected[0] else Style())
        block = Block._painted(buf)
        if width is not None and block.width > width:
            block = truncate(block, width, ellipsis=_clip_marker(width, widths, gap, self.amounts))
        return block


def _clip_marker(width: int, resolved: list[int], sep_width: int, amounts: Sequence[bool]) -> str:
    """The right-edge clip marker for an table that is too wide.

    Plain ambient ellipsis when the cut merely shortens the last visible
    column; ``"{ellipsis} +Nc"`` when the cut drops N columns, counted exactly:
    those with no cell left, and the amounts, of which a part says nothing (RENDER_MODEL law 6: a table dropping
    semantic columns owes an exposed count). A wider marker reserves more
    space, which can itself push another column past the cutoff, so the count
    is found by fixed point. When even the badge alone can't fit inside
    ``width``, the ambient ellipsis is the physical-space waiver — the
    minimal resolution-loss mark still applies.
    """
    from ...icon_set import current_icons

    ellipsis = current_icons().ellipsis

    starts: list[int] = []
    col_x = 0
    for i, cw in enumerate(resolved):
        starts.append(col_x)
        col_x += cw
        if i < len(resolved) - 1:
            col_x += sep_width

    def prefix_budget(marker_width: int) -> int:
        if marker_width <= 0:
            return width
        if marker_width >= width:
            return 0
        return width - marker_width

    def hidden_count(cutoff: int) -> int:
        return sum(
            start >= cutoff or (amount and start + wide > cutoff)
            for start, wide, amount in zip(starts, resolved, amounts)
        )

    n = hidden_count(prefix_budget(display_width(ellipsis)))
    if n == 0:
        return ellipsis

    for _ in range(len(resolved) + 1):
        candidate = f"{ellipsis} +{n}c"
        cw = display_width(candidate)
        if cw > width:
            return ellipsis  # degenerate: the badge itself can't fit — waive it
        new_n = hidden_count(prefix_budget(cw))
        if new_n == n:
            return candidate
        n = new_n
    return ellipsis
