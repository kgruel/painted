"""The reference terminal: what is on the screen once it has read painted's bytes.

It knows only the escapes painted sends and refuses any other, so it can't show something
a real terminal wouldn't. It gives each character the columns wcwidth does; ``PerCodePoint``
does not. These rules are stricter than any one real terminal:

- Writing over one half of a wide character leaves the other half unknown (``None``).
  Some terminals blank it and some don't.
- A character that doesn't fit on its row leaves nothing on the screen known. A terminal
  wraps it, over whatever the next row had, and on the last row scrolls everything up.
- After a character of several code points, such as a flag, the cursor is only where it
  should be if it is moved there. Terminals differ on how wide those are, so whatever is
  drawn without a move is counted in ``guesses``.
- Clearing the rest of a full row leaves its last column unknown. The cursor is still on
  it, so GNU screen, for one, clears it.
- Colors and links are off when a line or a frame ends, and a link is closed before the
  cursor moves.
"""

from __future__ import annotations

import io
import re
from typing import NamedTuple
from unicodedata import category

from wcwidth import iter_graphemes, wcswidth, wcwidth

Color = int | tuple[int, int, int] | None


class Look(NamedTuple):
    fg: Color = None
    bg: Color = None
    marks: frozenset[str] = frozenset()


class Shown(NamedTuple):
    """One column. The right half of a wide character has "" for its character, which can
    be several code points."""

    char: str
    look: Look = Look()
    link: str | None = None


BLANK = Shown(" ")
Row = list[Shown | None]

_TOKEN = re.compile(r"\x1b\[([?\d;]*)([A-Za-z])|\x1b\]8;;([!-~]*)\x1b\\|(\n|[^\x1b\n]+)")
_MARKS = {1: "bold", 2: "dim", 3: "italic", 4: "underline", 7: "reverse"}
_FIRST_COLOR = {30: ("fg", 0), 90: ("fg", 8), 40: ("bg", 0), 100: ("bg", 8)}


def look(sgr: str, before: Look = Look()) -> Look:
    """The look after one SGR sequence. It adds to the look before it, unless it resets."""
    now = before
    codes = iter([int(code) for code in (sgr or "0").split(";")])
    for code in codes:
        if code == 0:
            now = Look()
        elif code in _MARKS:
            now = now._replace(marks=now.marks | {_MARKS[code]})
        elif code in (38, 48):
            kind = next(codes)
            color = next(codes) if kind == 5 else (next(codes), next(codes), next(codes))
            now = now._replace(**{"fg" if code == 38 else "bg": color})
        elif code % 10 < 8 and code - code % 10 in _FIRST_COLOR:
            plane, first = _FIRST_COLOR[code - code % 10]
            now = now._replace(**{plane: first + code % 10})
        else:
            raise ValueError(f"no such SGR code: {code} in {sgr!r}")
    return now


def _joins(char: str) -> bool:
    """Whether some terminal could take it for a part of the character before or after it."""
    return len(char) > 1 or len(list(iter_graphemes(f"a{char}{char}a"))) < 4


class Terminal(io.StringIO):
    """A stream to give to painted, or feed it bytes that were kept."""

    def __init__(self, columns: int, rows: int) -> None:
        super().__init__()
        self.columns, self.rows = columns, rows
        self.grid: list[Row] = [[BLANK] * columns for _ in range(rows)]
        self.scrollback: list[str] = []
        self.modes = {"25", "7"}  # the cursor is visible, and a full row wraps
        self.touched: set[tuple[int, int]] = set()
        self.rewritten: set[tuple[int, int]] = set()  # touched when it already had been
        self.scrolls = 0
        self.idle_moves = 0  # to where the cursor was, or away again with nothing drawn
        self.guesses = 0  # characters drawn where only some terminals have the cursor
        self._last = ""  # the character drawn last, if the cursor has not moved since
        self._moved_after = ""  # or if it was moved to where it already was
        self._moved = False  # moved, and nothing done there yet
        self._at: tuple[int, int] | None = (0, 0)
        self._look, self._link = Look(), None
        self._margins = (0, rows - 1)

    @property
    def screen(self) -> list[str]:
        return [self._text(row) for row in self.grid]

    @staticmethod
    def _text(row: Row) -> str:
        return "".join("?" if cell is None else cell.char for cell in row).rstrip()

    def resize(self, columns: int, rows: int) -> None:
        """Terminals differ in what they keep, so nothing on the screen is known."""
        self.columns, self.rows = columns, rows
        self.grid = [[None] * columns for _ in range(rows)]
        self._margins = (0, rows - 1)

    def put(self, y: int, x: int, new: Row) -> None:
        row, end = self.grid[y], x + len(new)
        if end > self.columns:
            self.grid = [[None] * self.columns for _ in range(self.rows)]
            return
        if x > 0 and (cut := row[x]) is not None and cut.char == "":
            row[x - 1] = None
        if end < len(row) and (cut := row[end]) is not None and cut.char == "":
            row[end] = None
        row[x:end] = new
        places = {(y, column) for column in range(x, end)}
        self.rewritten |= self.touched & places
        self.touched |= places

    def write(self, text: str) -> int:
        self.feed(text)
        return super().write(text)

    def feed(self, text: str) -> None:
        at = 0
        while at < len(text):
            if (token := _TOKEN.match(text, at)) is None:
                raise ValueError(f"no such escape: {text[at : at + 12]!r}")
            at = token.end()
            argument, final, uri, char = token.groups()
            if final is not None:
                self._control(argument, final)
            elif uri is not None:
                if not uri and self._link is None:
                    raise ValueError("closes a link when none is open")
                self._link = uri or None
            elif char == "\n":
                self._newline()
            else:
                self._print(char)

    def _print(self, text: str) -> None:
        for cluster in iter_graphemes(text):
            self._char(cluster)

    def _char(self, char: str) -> None:
        width = wcswidth(char)
        if not 1 <= width <= 2 or self._at is None:
            raise ValueError(f"can't place {char!r}")
        if self._last and len(list(iter_graphemes(self._last + char))) == 1:
            raise ValueError(f"{char!r} joins {self._last!r}, drawn just before it")
        self.guesses += len(self._last) > 1
        if self._moved_after and not _joins(self._moved_after) and not _joins(char[0]):
            self.idle_moves += 1
        y, x = self._at
        halves = [char, ""][:width]
        self.put(y, x, [Shown(half, self._look, self._link) for half in halves])
        self._at = (y, x + width) if x + width <= self.columns else None
        self._last, self._moved_after, self._moved = char, "", False

    def _newline(self) -> None:
        self._end("a line")
        assert self._at is not None
        y = self._at[0]
        if y == self.rows - 1:
            self.scrollback.append(self._text(self.grid.pop(0)))
            self.grid.append([BLANK] * self.columns)
        self._at = (min(y + 1, self.rows - 1), 0)
        self._last = ""

    def _end(self, what: str) -> None:
        if self._look != Look() or self._link is not None:
            raise ValueError(f"{what} ends with {self._look} and link {self._link} still on")

    def _control(self, argument: str, final: str) -> None:
        if final == "m":
            self._look = look(argument, self._look)
            return
        if final in "hl":
            if argument == "?2026":
                self._end("a frame")
                self._last = self._moved_after = ""
            (self.modes.add if final == "h" else self.modes.discard)(argument[1:])
            return
        if self._link is not None:
            raise ValueError("moves with a link open")
        if final != "H":
            self._moved = False
        last, self._last = self._last, ""
        count = int(argument) if argument.isdigit() else 1
        if final == "H":
            y, x = (int(n) - 1 for n in argument.split(";"))
            self.idle_moves += self._moved
            self._moved = True
            self._moved_after = last if (y, x) == self._at else ""
            self._at = (y, x)
        elif final in "AB":
            assert self._at is not None
            step = -max(1, count) if final == "A" else max(1, count)
            self._at = (min(max(0, self._at[0] + step), self.rows - 1), self._at[1])
        elif final == "r":
            top, bottom = (int(n) - 1 for n in argument.split(";")) if argument else (0, self.rows)
            self._margins = (top, min(bottom, self.rows - 1))
            if argument and self._margins[0] >= self._margins[1]:
                raise ValueError("terminals ignore a scroll region of less than two rows")
            self._at = None
        elif final in "ST":
            self._end("a scrolled line")
            self.scrolls += 1
            top, bottom = self._margins
            for _ in range(count):
                out, into = (top, bottom) if final == "S" else (bottom, top)
                self.grid.pop(out)
                self.grid.insert(into, [BLANK] * self.columns)
        elif final == "J" and argument == "2":
            self._end("a cleared screen")
            self.grid = [[BLANK] * self.columns for _ in range(self.rows)]
        elif final == "K":
            if self._look != Look():
                raise ValueError("clears a line in a color")
            assert self._at is not None
            y, x = (self._at[0], 0) if argument == "2" else self._at
            full = x == self.columns
            self.put(y, x - full, [None] if full else [BLANK] * (self.columns - x))
        else:
            raise ValueError(f"no such escape: {argument}{final}")


class PerCodePoint(Terminal):
    """A terminal that gives each code point columns of its own, two for half of a flag, as
    Vim's does. What it shows of a character of several code points is its own affair."""

    def _print(self, text: str) -> None:
        for ch in text:
            if category(ch) in ("Mn", "Me"):
                continue
            assert self._at is not None
            y, x = self._at
            columns = 2 if "\U0001f1e6" <= ch <= "\U0001f1ff" else max(wcwidth(ch), 1)
            if x + columns > self.columns and "7" not in self.modes:
                x = self.columns - columns
            self.put(y, x, [Shown(half, self._look, self._link) for half in [ch, ""][:columns]])
            self._at = (y, min(x + columns, self.columns))
