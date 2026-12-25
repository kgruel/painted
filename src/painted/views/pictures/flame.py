"""Parts of a whole, each as wide as its share."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import accumulate
from math import inf, isfinite
from typing import Any, NamedTuple

from ...core._normalize import freeze_fields
from ...core._text_width import display_width, truncate, truncate_ellipsis
from ...core.block import Block
from ...core.cell import Style
from ...core.compose import Align, join_horizontal, join_vertical, pad
from ...core.errors import ContractError
from ...core.fidelity import Fidelity
from ...core.span import Line, Span
from ...core.zoom import Zoom
from ...icon_set import current_icons
from ...palette import current_palette, series_index
from ..components._line_ellipsis import Amount, ellipsize_line
from ._picture import Picture
from ._records import amount, is_amount, meant_fields, number, text_of


@dataclass(frozen=True)
class Flame(Picture):
    """``data`` as parts of a whole: each as wide as its share, with its own parts under it.

        Flame({"parse": timedelta(milliseconds=120), "render": {"diff": ..., "write": ...}})

    It takes dicts and records inside each other, and amounts at the ends: numbers, ``Bytes``,
    a ``timedelta``. All of them are of one kind, since they're added up. Anything else in a
    record, such as its name, is no part of the whole. Parts too small for a column, and those
    that are no amount (``nan``, or less than nothing), are one at the end that says how many.

    ``-q`` leaves the total. The default has two levels, ``-v`` one more and ``-vv`` all.

    With ``height`` it's columns instead of rows, that many rows tall, each part as high as
    its amount. ``colors`` are used in place of the palette's ``series``.

    A flame is as wide as the room it's given, so without a ``width`` it's 80 columns.
    """

    data: Any
    height: int | None = None
    colors: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.colors is not None:
            freeze_fields(self, "colors")

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        width = 80 if width is None else width
        if width <= 0:
            return Block.empty(0, 1)
        amounts: list[Any] = []
        whole = _part("", self.data, _largest(self.data, ()), amounts, ())
        unit = _unit(amounts)
        # Columns stand even where all of them are nothing; rows have only shares.
        drawn = whole.size or (self.height and any(not part.unsized for part in whole.parts))
        if fidelity.depth <= Zoom.MINIMAL or not whole.parts or not drawn:
            return ellipsize_line(_summary(amounts, unit, fidelity), width).to_block(width)
        colors = current_palette().series
        if self.colors is not None:
            colors = tuple(Style(fg=color) for color in self.colors)
        if self.height is not None:
            return _columns(whole, width, self.height, colors or (Style(),))
        levels = _EVERY_LEVEL if fidelity.depth >= Zoom.FULL else fidelity.depth + 1
        return join_vertical(*_rows(whole, width, levels, colors or (Style(),)))


_EVERY_LEVEL = 100


# --- What there is ----------------------------------------------------------------------


class _Part(NamedTuple):
    label: str
    size: float  # as a share of the largest amount there is, so that adding up can't overflow
    parts: tuple[_Part, ...]
    unsized: int = 0  # how many more there are in it that are no amount


def _inside(data: Any) -> dict[Any, Any] | None:
    return None if is_amount(data) else meant_fields(data)


def _largest(data: Any, above: tuple[int, ...]) -> Any:
    """The largest amount in ``data``, as a number that can be as large as it likes."""
    if (inside := _inside(data)) is None:
        size = _size(data)
        return size if size is not None and size > 0 else 0
    if id(data) in above:
        return 0
    return max((_largest(value, (*above, id(data))) for value in inside.values()), default=0)


def _size(value: Any) -> Any:
    """An amount as a number, None if it is none that a part can have."""
    if not is_amount(value):
        return None
    if isinstance(value, int):
        return int(value) if value >= 0 else None
    at = number(value)
    return at if at is not None and isfinite(at) and at >= 0 else None


def _part(label: str, data: Any, largest: Any, amounts: list[Any], above: tuple[int, ...]) -> _Part:
    """``data`` as a part of the whole, and every amount in it added to ``amounts``."""
    if (inside := _inside(data)) is None:
        size = _size(data)
        if size is None:
            return _Part(label, 0.0, (), int(is_amount(data)))  # itself
        amounts.append(data)
        return _Part(label, size / largest if largest else 0.0, ())
    if id(data) in above:
        return _Part(label, 0.0, ())
    above = (*above, id(data))
    parts = [
        _part(" ".join(text_of(name).splitlines()), value, largest, amounts, above)
        for name, value in inside.items()
    ]
    parts.sort(key=lambda part: part.label)
    sized = tuple(part for part in parts if part.size or not part.unsized)
    return _Part(label, sum(part.size for part in parts), sized, len(parts) - len(sized))


def _unit(amounts: list[Any]) -> Any:
    """What the amounts are, None for numbers. A number among sizes is taken for one."""
    units = [type(value) for value in amounts if type(value) not in (int, float)]
    if any(unit is not units[0] for unit in units):
        names = " and ".join(dict.fromkeys(unit.__name__ for unit in units))
        raise ContractError(f"the parts of a Flame are added up, and these are {names}")
    if units and units[0] is timedelta and len(units) != len(amounts):
        raise ContractError(
            "the parts of a Flame are added up, and these are timedelta and numbers"
        )
    return units[0] if units else None


def _summary(amounts: list[Any], unit: Any, fidelity: Fidelity) -> Line:
    """What it all comes to, in the unit its parts have."""
    if not amounts:
        return Line.plain("(no data)")
    try:
        total = sum(amounts[1:], amounts[0])
        total = total if unit in (None, timedelta) else unit(total)
    except (OverflowError, TypeError, ValueError):
        total = inf
    if number(total) == inf and not isinstance(total, int):
        return Line.plain("more than can be added up")
    return Line((Amount(amount(total, fidelity)), Span(" in all")))


# --- Rows, a level in each ----------------------------------------------------------------


def _shares(whole: _Part, width: int) -> tuple[list[tuple[_Part, int]], tuple[int, int] | None]:
    """The parts there is a column for, each with as many as its share, and at the end the
    ``(columns, how many)`` of all the others."""
    sized = [part for part in whole.parts if part.size]
    shown = [part for part in sized if part.size * width >= whole.size]
    while True:
        others = len(sized) - len(shown) + whole.unsized
        shown_size = sum(part.size for part in shown)
        rest = 0
        if others:
            rest = min(width, max(1, round(width * (whole.size - shown_size) / whole.size)))
        # Rounding where each one ends, and not how wide it is, leaves no column over.
        ends = [
            round((width - rest) * at / shown_size)
            for at in accumulate(part.size for part in shown)
        ]
        widths = [end - start for start, end in zip([0, *ends], ends)]
        if all(widths):
            return list(zip(shown, widths)), (rest, others) if others else None
        shown = [part for part, wide in zip(shown, widths) if wide]


def _segment(part: _Part, width: int, style: Style) -> Block:
    text = truncate_ellipsis(part.label, width)
    return Block.text(text, style, width=width)


def _others(count: int, width: int) -> str:
    """How many there was no room for: ``+3``, or the ellipsis where that doesn't fit."""
    text = f"+{count}"
    return text if len(text) <= width else truncate(current_icons().ellipsis, width)


def _colored(labels: Sequence[str], colors: Sequence[Style]) -> list[Style]:
    """The color of each: always the same for a label, and never that of the one before."""
    found, before = [], -1
    for label in labels:
        at = series_index(label, len(colors))
        before = (at + 1) % len(colors) if at == before else at
        found.append(colors[before].merge(Style(reverse=True)))
    return found


def _rows(whole: _Part, width: int, levels: int, colors: Sequence[Style]) -> list[Block]:
    """A row of the parts of ``whole``, and under each the rows of its own."""
    shown, others = _shares(whole, width)
    styles = _colored([part.label for part, _ in shown], colors)
    segments = [_segment(part, wide, style) for (part, wide), style in zip(shown, styles)]
    tail = (
        []
        if others is None
        else [Block.text(_others(others[1], others[0]), current_palette().muted, width=others[0])]
    )
    first = join_horizontal(*segments, *tail)
    if levels <= 1 or not any(part.parts for part, _ in shown):
        return [first]
    # One with no parts stands under itself, so that a row down is still the whole.
    below = [
        _rows(part, wide, levels - 1, colors) if part.parts else [segment]
        for (part, wide), segment in zip(shown, segments)
    ]
    rows = [first]
    for at in range(max(map(len, below))):
        under = [
            rows_[at] if at < len(rows_) else Block.empty(wide, 1)
            for rows_, (_, wide) in zip(below, shown)
        ]
        rows.append(pad(join_horizontal(*under), right=0 if others is None else others[0]))
    return rows


# --- Columns ------------------------------------------------------------------------------


def _columns(whole: _Part, width: int, height: int, colors: Sequence[Style]) -> Block:
    """The first level as columns of one width, each as high as its amount."""
    if height <= 0:
        return Block.empty(width, 0)
    parts, others = list(whole.parts), whole.unsized
    if len(parts) + bool(others) > width:
        others += len(parts) - (width - 1)
        parts = parts[: width - 1]
    seats = len(parts) + bool(others)
    ends = [round(width * at / seats) for at in range(seats + 1)]
    largest = max((part.size for part in whole.parts), default=0.0) or 1.0
    styles = _colored([part.label for part in parts], colors)
    columns = []
    for part, style, start, end in zip(parts, styles, ends, ends[1:]):
        bar = max(1, round(part.size / largest * (height - 1))) if part.size and height > 1 else 0
        columns.append(_column(part.label, end - start, bar, height, style, Style(dim=True)))
    if others:
        wide, muted = width - ends[len(parts)], current_palette().muted
        columns.append(_column(_others(others, wide), wide, 0, height, muted, muted))
    return join_horizontal(*columns)


def _column(label: str, width: int, bar: int, height: int, style: Style, under: Style) -> Block:
    text = Block.text(truncate_ellipsis(label, width), under)
    spare = width - text.width
    foot = pad(text, left=spare // 2, right=spare - spare // 2)
    return join_vertical(Block.empty(width, height - 1 - bar), Block.empty(width, bar, style), foot)
