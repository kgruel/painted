"""Primitives: Style, Cell, and EMPTY_CELL."""

from __future__ import annotations

from dataclasses import dataclass

from ._text_width import clusters
from .errors import ContractError

# Color can be:
#   - Named string: "red", "green", "blue", etc.
#   - 256-color int: 0-255
#   - Hex RGB string: "#ff0000"
Color = str | int | None

NAMED_COLORS = {
    "black": 0,
    "red": 1,
    "green": 2,
    "yellow": 3,
    "blue": 4,
    "magenta": 5,
    "cyan": 6,
    "white": 7,
}


@dataclass(frozen=True, slots=True)
class Style:
    """Immutable text style with color and attribute flags."""

    fg: Color = None
    bg: Color = None
    bold: bool = False
    italic: bool = False
    underline: bool = False
    reverse: bool = False
    dim: bool = False

    def merge(self, other: Style) -> Style:
        """Combine styles. `other` overrides non-None/non-False fields."""
        key = (self, other)
        cached = _merge_cache.get(key)
        if cached is not None:
            return cached
        result = Style(
            fg=other.fg if other.fg is not None else self.fg,
            bg=other.bg if other.bg is not None else self.bg,
            bold=other.bold or self.bold,
            italic=other.italic or self.italic,
            underline=other.underline or self.underline,
            reverse=other.reverse or self.reverse,
            dim=other.dim or self.dim,
        )
        if len(_merge_cache) < 1024:
            _merge_cache[key] = result
        return result


_merge_cache: dict[tuple[Style, Style], Style] = {}


@dataclass(frozen=True, slots=True)
class Cell:
    """One column of the screen: a character and its style.

    A character is all that is shown together: a letter with its accents, a syllable with
    its vowel signs, a flag. A control character is a space. A wide character takes two
    columns. The second is a cell of its own, its right half, with ``""`` for a character
    and the same style.
    """

    char: str
    style: Style

    def __post_init__(self):
        if self.char == "" or (len(self.char) == 1 and " " <= self.char <= "~"):
            return
        found = clusters(self.char)
        if len(found) != 1:
            raise ContractError(
                "Cell char must be a single character that takes a column, or "
                f'"" for the right half of a wide one, got {self.char!r}'
            )
        object.__setattr__(self, "char", found[0][0])


EMPTY_CELL = Cell(" ", Style())
