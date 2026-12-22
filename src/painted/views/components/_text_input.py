"""Text input component: single-line editable field."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, replace

from ...core._row_ops import blank_cell, cells_from_text, char_cells, pad_row
from ...core._text_width import clusters
from ...core.block import Block
from ...core.cell import Cell, Style


@dataclass(frozen=True)
class TextInputState:
    """Immutable text input state with cursor and scroll tracking."""

    text: str = ""
    cursor: int = 0
    scroll_offset: int = 0

    def insert(self, ch: str) -> TextInputState:
        """Insert character(s) at cursor position."""
        new_text = self.text[: self.cursor] + ch + self.text[self.cursor :]
        return replace(self, text=new_text, cursor=self.cursor + len(ch))

    def delete_back(self) -> TextInputState:
        """Delete character before cursor (backspace)."""
        if self.cursor == 0:
            return self
        new_text = self.text[: self.cursor - 1] + self.text[self.cursor :]
        return replace(self, text=new_text, cursor=self.cursor - 1)

    def delete_forward(self) -> TextInputState:
        """Delete character at cursor (delete key)."""
        if self.cursor >= len(self.text):
            return self
        new_text = self.text[: self.cursor] + self.text[self.cursor + 1 :]
        return replace(self, text=new_text)

    def move_left(self) -> TextInputState:
        """Move cursor left."""
        if self.cursor == 0:
            return self
        return replace(self, cursor=self.cursor - 1)

    def move_right(self) -> TextInputState:
        """Move cursor right."""
        if self.cursor >= len(self.text):
            return self
        return replace(self, cursor=self.cursor + 1)

    def move_home(self) -> TextInputState:
        """Move cursor to start."""
        return replace(self, cursor=0)

    def move_end(self) -> TextInputState:
        """Move cursor to end."""
        return replace(self, cursor=len(self.text))

    def set_text(self, text: str) -> TextInputState:
        """Replace text and move cursor to end."""
        return replace(self, text=text, cursor=len(text))


def text_input(
    state: TextInputState,
    width: int,
    *,
    focused: bool = True,
    style: Style = Style(),
    cursor_style: Style = Style(reverse=True),
    placeholder: str = "",
) -> Block:
    """Render a single-line text input field."""
    if not state.text and not focused and placeholder:
        dim = cells_from_text(placeholder, Style(dim=True), max_width=width)
        return Block([pad_row(dim, width, style)], width)

    shown = clusters(state.text)
    # The cursor marks a cell, so inside a character it is on the next one.
    starts = [start for _, _, start in shown]
    cursor = bisect_left(starts, state.cursor)
    # Scroll as little as keeps the cursor in the field, which takes a column.
    first, room = cursor, width - 1
    while first and (room := room - shown[first - 1][1]) >= 0:
        first -= 1
    first = max(first, min(bisect_left(starts, state.scroll_offset), cursor))

    cells: list[Cell] = []
    for i, (char, columns, _) in enumerate(shown[first:], first):
        if len(cells) + columns > width:
            break
        cells += char_cells(char, cursor_style if focused and i == cursor else style)
    else:
        i = len(shown)
    # At the end of the text, or on a wide character with one column left, it is a blank.
    if focused and i == cursor and len(cells) < width:
        cells.append(blank_cell(cursor_style))

    return Block([pad_row(cells, width, style)], width)
