"""What a terminal shows after the bytes painted writes to it on the normal screen."""

from __future__ import annotations

import re

_ESCAPE = re.compile(r"\x1b\[([?0-9;]*)([A-Za-z])")
_NOT_DRAWING = {"m", "h", "l"}  # colours and modes


class Terminal:
    """Rows, a cursor and scrollback. It rejects an escape it doesn't know, so it can't
    show something a real terminal wouldn't."""

    def __init__(self, columns: int, rows: int) -> None:
        self._columns, self._rows = columns, rows
        self._grid = [[" "] * columns for _ in range(rows)]
        self._x = self._y = 0
        self.scrollback: list[str] = []

    @property
    def screen(self) -> list[str]:
        return ["".join(row).rstrip() for row in self._grid]

    def feed(self, text: str) -> None:
        at = 0
        while at < len(text):
            if escape := _ESCAPE.match(text, at):
                self._escape(*escape.groups())
                at = escape.end()
                continue
            self._put(text[at])
            at += 1

    def _escape(self, argument: str, final: str) -> None:
        if final == "A":
            self._y = max(0, self._y - int(argument or 1))
        elif final == "B":
            self._y = min(self._rows - 1, self._y + int(argument or 1))
        elif final == "K":
            start = 0 if argument == "2" else self._x
            self._grid[self._y][start:] = [" "] * (self._columns - start)
        else:
            assert final in _NOT_DRAWING, f"unknown escape: {argument}{final}"

    def _put(self, char: str) -> None:
        if char == "\n":
            self._x = 0
            if self._y < self._rows - 1:
                self._y += 1
            else:
                self.scrollback.append(self.screen[0])
                self._grid = [*self._grid[1:], [" "] * self._columns]
        elif self._x < self._columns:
            self._grid[self._y][self._x] = char
            self._x += 1
