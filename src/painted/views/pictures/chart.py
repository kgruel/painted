"""Numbers beside each other, drawn as long as they are large."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, nan
from typing import Any, NamedTuple

from ..._sparkline_core import fraction, sparkline_text
from ...core._row_ops import row_text, tiled
from ...core._text_width import display_width, truncate_count, truncate_ellipsis
from ...core.block import Block
from ...core.cell import Style
from ...core.compose import join_vertical
from ...core.errors import ContractError
from ...core.fidelity import Fidelity
from ...core.zoom import Zoom
from ...icon_set import current_icons
from ._picture import Picture
from ._records import (
    amount,
    child_items,
    format_value,
    meant_fields,
    number,
    record_fields,
    text_of,
)


@dataclass(frozen=True)
class Chart(Picture):
    """``data`` as bars, or as one line of them for a series.

        Chart({"api": Bytes(512_000_000), "billing": Bytes(1_900_000_000)})
        Chart(services, "memory")       # each one's memory, beside its first field
        Chart([3, 1, 4, 1, 5])          # a series: its range, and its shape

    ``value`` is the field of your records to compare, and ``label`` the one to call them by,
    if that isn't the first. Amounts have their units: ``1.8G``, ``340ms``.

    Bars start at zero on one shared scale, so a negative one goes left. A series is drawn from
    its lowest value to its highest, and where there are more values than columns, each column
    has the one in its stretch furthest from the mean, so a lone spike is still there. A value
    that isn't a number, or is ``nan`` or infinite, is written but not drawn.

    ``-q`` leaves how many there are and their range. ``-v`` gives a series its bars, and
    ``-vv`` writes every amount exactly.

    A chart is as wide as the room it's given, so without a ``width`` it's 80 columns.
    """

    data: Any
    value: str | None = None
    label: str | None = None

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        width = 80 if width is None else width
        if width <= 0:
            return Block.empty(0, 1)
        labels, values = self._read()
        if not values:
            return Block.text(truncate_ellipsis("(no data)", width), width=width)
        marks = [_mark(value, fidelity) for value in values]
        if fidelity.depth <= Zoom.MINIMAL:
            return _range(marks, width)
        if labels is None:
            if fidelity.depth < Zoom.DETAILED:
                return join_vertical(_range(marks, width), _line([m.at for m in marks], width))
            labels = [str(n) for n in range(len(marks))]
        return _bars(labels, marks, width)

    def _read(self) -> tuple[list[str] | None, list[Any]]:
        """The labels, if the data has any, and the values."""
        data = self.data
        if isinstance(data, (list, tuple)) and data and record_fields(data) is None:
            rows = [row for item in data if (row := meant_fields(item)) is not None]
            if len(rows) == len(data):
                return self._fields(rows)
        if self.value is not None:
            if data in ([], ()):
                return None, []
            raise ContractError(
                f"value={self.value!r} names a field of your records, and this is a "
                f"{type(data).__name__}. Pass a list of them, or leave value= out"
            )
        items = child_items(data)
        if not items and number(data) is not None:
            return None, [data]
        values = [child.meant for child in items]
        labeled = record_fields(data) is not None
        return [" ".join(child.key.splitlines()) for child in items] if labeled else None, values

    def _fields(self, rows: list[dict[Any, Any]]) -> tuple[list[str], list[Any]]:
        names = list(dict.fromkeys(name for row in rows for name in row))
        if not names:
            return [], []
        known = ", ".join(map(text_of, names))
        if self.value is None:
            raise ContractError(
                "a Chart of records needs the field to compare: Chart(data, "
                f"{text_of(names[-1])!r}). They have {known}"
            )
        label = names[0] if self.label is None else self.label
        for asked in (self.value, label):
            if asked not in names:
                raise ContractError(f"no record has a field {asked!r}. They have {known}")
        labels = [" ".join(format_value(row.get(label, "")).splitlines()) for row in rows]
        return labels, [row.get(self.value) for row in rows]


class _Mark(NamedTuple):
    at: float  # nan for what has no place on the scale
    text: str


def _mark(value: Any, fidelity: Fidelity) -> _Mark:
    at = number(value)
    if at is None:
        return _Mark(nan, "-")
    return _Mark(at, amount(value, fidelity))


def _range(marks: list[_Mark], width: int) -> Block:
    """How many there are, and between what."""
    n = len(marks)
    finite = [mark for mark in marks if isfinite(mark.at)]
    values = f"{n} value" if n == 1 else f"{n} values"
    if not finite:
        text = f"{values}, none of them a number"
    else:
        low, high = min(finite), max(finite)
        spread = low.text if low.at == high.at else f"{low.text} to {high.text}"
        if low.at == high.at and n > 1:
            spread = f"all {spread}"
        rest = f", {n - len(finite)} not a number" if len(finite) < n else ""
        text = f"{values}, {spread}{rest}"
    return Block.text(truncate_count(text, width), Style(), width=width)


def _line(values: Sequence[float], width: int) -> Block:
    text = sparkline_text(
        values,
        width,
        chars=current_icons().sparkline,
        sampling="uniform",
        range_source="all",
        pad_left=False,
        pad_char=" ",
    )
    return Block.text(text, Style(), width=width)


def _bars(labels: list[str], marks: list[_Mark], width: int) -> Block:
    icons = current_icons()
    bar_filled, bar_empty = icons.bar_fill, icons.bar_empty
    values = [mark.at for mark in marks]
    texts = [mark.text for mark in marks]
    # Calculate column widths
    max_label = max(display_width(lbl) for lbl in labels)
    label_col = min(max_label + 1, width // 3)  # cap at 1/3 of width

    value_col = max(6, max(map(display_width, texts)) + 1)
    bar_width = width - label_col - value_col

    if bar_width < 2:
        # Not enough room for bars, just show values
        rows = []
        for lbl, val_text in zip(labels, texts):
            text = f"{lbl}: {val_text}"
            rows.append(Block.text(truncate_ellipsis(text, width), Style(), width=width))
        return join_vertical(*rows)

    scale = [0.0, *(val for val in values if isfinite(val))]
    lo, hi = min(scale), max(scale)
    zero = round(fraction(0.0, lo, hi) * bar_width)

    rows = []
    for lbl, val, val_text in zip(labels, values, texts):
        # Label column (right-padded)
        truncated = truncate_ellipsis(lbl, label_col - 1)
        pad_needed = label_col - display_width(truncated)
        lbl_text = truncated + " " * max(0, pad_needed)

        if isfinite(val):
            end = round(fraction(val, lo, hi) * bar_width)
            left, right = min(zero, end), max(zero, end)
            parts = (bar_empty, left), (bar_filled, right - left), (bar_empty, bar_width - right)
            bar = "".join([row_text(tiled(char, columns, Style())) for char, columns in parts])
        else:
            bar = " " * bar_width

        text = lbl_text + bar + val_text.rjust(value_col)
        # Block.text truncates width-aware to `width`; a codepoint slice here
        # ([:width]) would drop trailing content for emoji/combining-mark labels
        # where len(text) > display width.
        rows.append(Block.text(text, Style(), width=width))

    return join_vertical(*rows)
