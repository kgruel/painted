"""Blocks as pixels — the half-block carrier, read in both directions.

Showcases that draw have always gone one way: compute colours, stack two per
cell as ``▀``. The gallery also needs the way back, because the things it draws
*are* Blocks. ``rasterize`` reads any Block as pixels (half-blocks exactly,
Braille by its dots, other glyphs by how much ink they lay down) and ``cells``
turns pixels into whatever marks the destination can carry.

A pixel is a packed ``0xRRGGBB`` int. A Raster is columns, not rows: everything
that projects a wall wants one vertical strip of it at a time.

Private to ``demos/showcase/``, like ``_plaque``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from typing import Any

from painted import Block, Cell, Style
from painted.capabilities import Capabilities

__all__ = ["CANVAS", "INK", "Raster", "cells", "halve", "mix", "on_canvas", "rasterize"]

Raster = tuple[tuple[int, ...], ...]  # columns of packed colour, top to bottom

CANVAS, INK = 0x0C0D12, 0xC4C8D0  # what an unset bg and fg look like from afar


def mix(a: int, b: int, t: float) -> int:
    """``a`` toward ``b``, channel-wise on packed colour (red and blue share a word)."""
    k = int(t * 256)
    j = 256 - k
    red_blue = (a & 0xFF00FF) * j + (b & 0xFF00FF) * k >> 8 & 0xFF00FF
    return red_blue | ((a & 0xFF00) * j + (b & 0xFF00) * k >> 8 & 0xFF00)


# --- Block to pixels ---

# How much of its half-cell a glyph fills, seen from too far away to read it.
_COVERAGE = {" ": 0.0}
_COVERAGE |= dict.fromkeys(".,'`·", 0.2) | dict.fromkeys("-~:─│╭╮╰╯┄", 0.35)
_COVERAGE |= dict.fromkeys(";=+*!✧", 0.55) | dict.fromkeys("#$%✦", 0.85) | dict.fromkeys("@█", 1.0)


def _hex(color: Any, default: int) -> int:
    # The gallery hangs works under PAINTED_PALETTE, which is hex throughout. An
    # ANSI name has no pixel value of its own, so it reads as the default.
    return int(color[1:], 16) if isinstance(color, str) and color[0] == "#" else default


@lru_cache(maxsize=1 << 15)
def _halves(char: str, fg: Any, bg: Any, dim: bool, reverse: bool) -> tuple[int, int]:
    """One cell as its top and bottom pixel."""
    ink, ground = _hex(fg, INK), _hex(bg, CANVAS)
    if reverse:
        ink, ground = ground, ink
    if dim:
        ink = mix(ink, ground, 0.45)
    if char == "▀":
        return ink, ground
    if char == "▄":
        return ground, ink
    # The right half of a wide character is "", and inked like its left.
    code = ord(char) - 0x2800 if len(char) == 1 else -1
    if 0 <= code < 256:  # Braille: dots 1 2 4 5 fill the top half, 3 6 7 8 the bottom
        return (
            mix(ground, ink, (code & 0x1B).bit_count() / 4),
            mix(ground, ink, (code & 0xE4).bit_count() / 4),
        )
    both = mix(ground, ink, _COVERAGE.get(char, 0.5))
    return both, both


def rasterize(block: Block) -> Raster:
    rows: list[list[int]] = []
    for y in range(block.height):
        halves = [
            _halves(c.char, c.style.fg, c.style.bg, c.style.dim, c.style.reverse)
            for c in block.row(y)
        ]
        rows += [[top for top, _ in halves], [bottom for _, bottom in halves]]
    return tuple(zip(*rows))


def halve(raster: Raster) -> Raster:
    """The next mip level: every 2x2 pixels averaged into one, still packed."""
    keep = 0xFEFEFE
    out = []
    for left, right in zip(raster[::2], raster[1::2]):
        pairs = [((a ^ b) & keep) // 2 + (a & b) for a, b in zip(left, right)]
        out.append(tuple(((a ^ b) & keep) // 2 + (a & b) for a, b in zip(pairs[::2], pairs[1::2])))
    return tuple(out)


# --- Pixels to cells ---

_RAMP = " .:-=+*#%@"


class _Carrier(dict[tuple[int, int], Cell]):
    """Memo from a (top, bottom) pixel pair to the cell that shows it."""

    def __init__(self, caps: Capabilities) -> None:
        self.color, self.half_blocks = caps.color, caps.color and caps.glyph

    def __missing__(self, pair: tuple[int, int]) -> Cell:
        if len(self) >= 1 << 16:
            self.clear()
        top, bottom = pair
        if self.half_blocks:
            cell = Cell("▀", Style(fg=f"#{top:06x}", bg=f"#{bottom:06x}"))
        else:  # two colours do not fit in one mark, so the mark is their brightness
            both = mix(top, bottom, 0.5)
            light = (2 * (both >> 16) + 5 * (both >> 8 & 255) + (both & 255)) / 2040
            mark = _RAMP[min(len(_RAMP) - 1, int(math.sqrt(light) * len(_RAMP)))]
            cell = Cell(mark, Style(fg=f"#{both:06x}") if self.color else Style())
        self[pair] = cell
        return cell


_carrier = lru_cache(maxsize=None)(_Carrier)


def cells(columns: Sequence[Sequence[int]], caps: Capabilities) -> list[list[Cell]]:
    """Columns of pixels as rows of cells, two pixels to a cell."""
    show = _carrier(caps).__getitem__
    rows = list(zip(*columns))
    return [list(map(show, zip(top, bottom))) for top, bottom in zip(rows[::2], rows[1::2])]


@lru_cache(maxsize=1 << 12)
def on_canvas(cell: Cell) -> Cell:
    """The same cell, with the canvas behind it where it had no background."""
    return Cell(cell.char, Style(bg=f"#{CANVAS:06x}").merge(cell.style))
