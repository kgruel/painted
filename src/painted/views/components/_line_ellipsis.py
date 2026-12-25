"""Styled-``Line`` ellipsis truncation — the shared row-tail mark (law 6).

When a component cuts a styled row to fit an allotted width, the cut is the
component's own choice, so it owes the mark (RENDER_MODEL law 6: whoever decides
what is not shown marks it). This is the ``Line`` analogue of
``core._text_width.truncate_ellipsis`` / ``core.compose.truncate``: it preserves
each span's style across the cut and stamps the ambient ``IconSet.ellipsis`` (so
it degrades to ASCII under ``use_icons(ASCII_ICONS)`` like every other glyph).

``table`` (cell ellipsis) and ``list_view`` (row-tail ellipsis) share it rather
than inventing the mark twice.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from ...core._text_width import clusters, display_width, fits, fits_to, truncate
from ...core.span import Line, Span
from ...icon_set import current_icons


class EllipsisSide(Enum):
    """Which end of a truncated cell the ``…`` marker sits on (and thus which
    end of the content survives).

    A dedicated two-valued type rather than a reuse of ``Align``: the choice is
    *which content is kept*, not how a short value is positioned, and ``Align``
    would admit a meaningless ``CENTER``.

    - ``END`` (default): marker on the right, keep the head — ``"long descrip…"``.
    - ``START``: marker on the left, keep the tail — ``"…Code/siftd"`` (so a path
      leaf survives).
    """

    END = "end"
    START = "start"


@dataclass(frozen=True)
class Amount(Span):
    """Text that is there whole or not at all: part of an amount, or of a count, is another."""


def ellipsize_line(
    line: Line,
    max_width: int,
    side: EllipsisSide = EllipsisSide.END,
    marker: str | None = None,
) -> Line:
    """Cut a line to exactly ``max_width`` columns, with a ``…`` where it was cut, if it is
    wider.

    ``EllipsisSide.END`` keeps the start of the line, and ``START`` its end. The marker is
    the ambient ``IconSet.ellipsis`` unless one is given, in the style and with the ref of
    the hidden character beside it, and so is the column that a wide character leaves, on
    the marker's other side. With no room for both, the marker is what shows.

    An ``Amount`` that doesn't fit whole is left out, and the line is that much shorter.
    """
    text = "".join([span.text for span in line.spans])
    if fits(text, max_width):
        return line
    marker = current_icons().ellipsis if marker is None else marker
    room = max(max_width - display_width(marker), 0)
    marker = truncate(marker, max_width)
    left_out = 0  # columns of an amount there was only room for a part of
    if side is EllipsisSide.END:
        cut = fits_to(text, room)
        for start, end in _amounts(line):
            if start < cut < end:
                left_out += display_width(text[start:cut])
                cut = start
        hidden = cut
        kept = line._between(0, cut)
    else:
        hidden, cut = 0, len(text)
        for _, columns, start in reversed(clusters(text)):
            if columns > room:
                hidden = start
                break
            room -= columns
            cut = start
        for start, end in _amounts(line):
            if start < cut < end:
                left_out += display_width(text[cut:end])
                hidden, cut = start, end
        kept = line._between(cut, len(text))
    spare = " " * (max_width - display_width(marker) - kept.width - left_out)
    mark = marker + spare if side is EllipsisSide.END else spare + marker
    marked = [replace(span, text=mark) for span in line._between(hidden, hidden + 1).spans if mark]
    both = (*kept.spans, *marked) if side is EllipsisSide.END else (*marked, *kept.spans)
    return Line(both, line.style)


def _amounts(line: Line) -> list[tuple[int, int]]:
    """Where each ``Amount`` starts and ends in the line's text."""
    found, at = [], 0
    for span in line.spans:
        if isinstance(span, Amount):
            found.append((at, at + len(span.text)))
        at += len(span.text)
    return found
