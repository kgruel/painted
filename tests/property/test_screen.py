"""The bytes painted sends, played on the reference terminal, show what it was given.

Screens are drawn so that a blank never takes the place of a wide character's right half in
the same style. painted leaves that half to the terminal, which is known and has its
vectors: "writes nothing to the other half" in ``tests/integration/test_vectors.py``. Here
every wide character is italic and no blank is.
"""

from __future__ import annotations

import io
import os
import re
from unittest.mock import patch
from urllib.parse import unquote

from hypothesis import given
from hypothesis import strategies as st

from painted import Block, ColorDepth, Line, Span, Style, join_vertical, print_block
from painted.core import Buffer, Cell, CellWrite, Writer, display_width
from painted.core.writer import ScrollOp, render_block_ansi
from painted.inplace import InPlaceRenderer
from painted.refs import RefScheme, use_refs
from painted.tui import Surface, TestSurface
from tests.vt import Look, Row, Shown, Terminal

LOOKS = {
    Style(): Look(),
    Style(fg="red", bold=True): Look(fg=1, marks=frozenset({"bold"})),
    Style(bg=200, dim=True, underline=True): Look(bg=200, marks=frozenset({"dim", "underline"})),
    Style(fg="#0a141e", reverse=True): Look(fg=(10, 20, 30), marks=frozenset({"reverse"})),
    Style(italic=True): Look(marks=frozenset({"italic"})),
    Style(bg=0, italic=True): Look(bg=0, marks=frozenset({"italic"})),
}
UPRIGHT = [style for style in LOOKS if not style.italic]
ITALIC = [style for style in LOOKS if style.italic]

LINKS = {"doc:a": "https://x/a", "doc:b": "https://x/b?q=a%20b&r=2"}
REFS = [None, *LINKS, "doc:declined", "doc:empty", "undeclared:a", "sidebar"]
SCHEME = RefScheme("doc", {"a": LINKS["doc:a"], "b": LINKS["doc:b"], "empty": ""}.get)

# A terminal that knows these markers shows nothing until the frame is complete.
WHOLE_FRAME = re.compile(r"\x1b\[\?2026h((?!\x1b\[\?2026).)+\x1b\[\?2026l", re.DOTALL)

Run = tuple[str, Style, str | None]
Rows = tuple[tuple[Run, ...], ...]

refs = st.sampled_from(REFS)
runs = st.one_of(
    st.tuples(st.text("ab é─", min_size=1, max_size=4), st.sampled_from(UPRIGHT), refs),
    st.tuples(st.text("漢語", min_size=1, max_size=3), st.sampled_from(ITALIC), refs),
)
rows = st.lists(runs, max_size=3).map(tuple)


def shown(at: int, row: list[tuple[Cell, str | None]]) -> Shown:
    (cell, ref), before = row[at], row[at - 1][0].char if at else ""
    char = "" if display_width(before) == 2 else cell.char
    if display_width(char) == 2:
        assert row[at + 1] == (Cell(" ", cell.style), ref), "half a wide character"
    return Shown(char, LOOKS[cell.style], LINKS.get(ref or ""))


def meant(buffer: Buffer) -> list[Row]:
    lines = [
        [(buffer.get(x, y), buffer.hit(x, y)) for x in range(buffer.width)]
        for y in range(buffer.height)
    ]
    return [[shown(at, line) for at in range(buffer.width)] for line in lines]


def changed(new: Buffer, old: Buffer) -> set[tuple[int, int]]:
    """The columns that differ, and the right half of a wide character that does."""
    places = [(y, x) for y in range(new.height) for x in range(new.width)]
    differ = {
        (y, x)
        for y, x in places
        if (new.get(x, y), new.hit(x, y)) != (old.get(x, y), old.hit(x, y))
    }
    return differ | {(y, x + 1) for y, x in differ if display_width(new.get(x, y).char) == 2}


class Screen(Surface):
    rows: Rows = ()

    def render(self) -> None:
        self._buf.fill(0, 0, self._buf.width, self._buf.height, " ", Style())
        for y, row in enumerate(self.rows):
            x = 0
            for text, style, ref in row:
                self._buf.put_text(x, y, text, style, ref)
                x += display_width(text)


class Shows:
    """A Surface and the terminal it draws on."""

    def __init__(self, columns: int, lines: int, *, scroll_optimization: bool = False) -> None:
        self.app = Screen(scroll_optimization=scroll_optimization)
        self.terminal = Terminal(columns, lines)
        self.harness = TestSurface(
            self.app,
            width=columns,
            height=lines,
            color_depth=ColorDepth.TRUECOLOR,
            stream=self.terminal,
            write_ansi=True,
        )

    def resize(self, columns: int, lines: int) -> None:
        self.terminal.resize(columns, lines)
        self.harness.resize(columns, lines)

    def draw(self, rows: Rows) -> tuple[Buffer, str]:
        self.app.rows = rows
        self.terminal.touched.clear()
        sent = len(self.terminal.getvalue())
        with use_refs(SCHEME):
            (frame,) = self.harness.run_to_completion()
        assert self.terminal.grid == meant(frame.buffer)
        assert self.terminal.idle_moves == 0
        bytes_ = self.terminal.getvalue()[sent:]
        assert not bytes_ or WHOLE_FRAME.fullmatch(bytes_)
        return frame.buffer, bytes_


sizes = st.tuples(st.integers(1, 9), st.integers(1, 4))
screens = st.lists(rows, max_size=4).map(tuple)


@st.composite
def sessions(draw: st.DrawFn) -> list[tuple[tuple[int, int], bool, Rows]]:
    """Sizes and screens, both from a few, so that much stays the same, and whether the
    terminal was resized first. It may be to the size it had."""
    few_rows = st.sampled_from([(), *draw(screens)])
    few_screens = draw(st.lists(st.lists(few_rows, max_size=4).map(tuple), min_size=1, max_size=3))
    size, session = draw(sizes), []
    for screen in draw(st.lists(st.sampled_from(few_screens), min_size=1, max_size=5)):
        if resized := draw(st.booleans()):
            size = draw(st.just(size) | sizes)
        session.append((size, resized, screen))
    return session


@given(session=sessions())
def test_the_terminal_shows_each_frame_and_only_changes_are_sent(session) -> None:
    shows, before = Shows(*session[0][0]), Buffer(*session[0][0])
    for size, resized, screen in session:
        if resized:
            shows.resize(*size)
        now, sent = shows.draw(screen)
        if not resized:
            assert shows.terminal.touched <= changed(now, before)
            assert not sent or now.diff(before)
        before = now


def relinked(row: tuple[Run, ...]) -> tuple[Run, ...]:
    return tuple((text, style, "doc:b" if ref == "doc:a" else "doc:a") for text, style, ref in row)


def restyled(row: tuple[Run, ...]) -> tuple[Run, ...]:
    (text, style, ref), *rest = row
    return ((text, Style(fg="red", bold=True) if style == Style() else Style(), ref), *rest)


@st.composite
def scrolling(draw: st.DrawFn) -> list[Rows]:
    """Screens of rows that all differ, where a region moves and a row or two changes."""
    tails = draw(st.lists(rows, min_size=1, max_size=3))
    fresh = iter([((chr(0x100 + n), Style(), None), *tails[n % len(tails)]) for n in range(99)])
    screen = [next(fresh) for _ in range(draw(st.integers(8, 11)))]
    screens = [tuple(screen)]
    for _ in range(draw(st.integers(1, 4))):
        last = len(screen) - 1
        top, bottom = draw(st.integers(0, 1)), draw(st.integers(last - 2, last))
        by = draw(st.integers(-3, 3))
        region, new = screen[top : bottom + 1], [next(fresh) for _ in range(abs(by))]
        screen[top : bottom + 1] = [*region[by:], *new] if by >= 0 else [*new, *region[:by]]
        for y in draw(st.lists(st.integers(0, last), max_size=2)):
            edit = draw(st.sampled_from([relinked, restyled, lambda row: next(fresh)]))
            screen[y] = edit(screen[y])
        screens.append(tuple(screen))
    return screens


@given(session=scrolling(), columns=st.integers(1, 6))
def test_scrolling_the_terminal_shows_the_same_as_drawing(
    session: list[Rows], columns: int
) -> None:
    shows = Shows(columns, len(session[0]), scroll_optimization=True)
    for screen in session:
        shows.draw(screen)


def test_a_scrolled_screen_sends_only_its_new_row() -> None:
    lines: Rows = tuple(((f"row {n}", Style(), None),) for n in range(10))
    shows = Shows(5, 8, scroll_optimization=True)
    shows.draw(lines[:8])
    shows.draw(lines[1:9])
    assert shows.terminal.scrolls == 1
    assert shows.terminal.touched == {(7, x) for x in range(5)}
    shows.draw(lines[:8])
    assert shows.terminal.touched == {(0, x) for x in range(5)}


inside = st.tuples(st.integers(-1, 2), st.integers(1, 5)).filter(lambda r: max(r[0], 0) < r[1])


@given(screen=screens, region=inside | st.just((2, 1)), n=st.integers(-5, 5))
def test_a_buffer_scrolls_as_a_terminal_does(screen: Rows, region: tuple[int, int], n: int) -> None:
    buffer, terminal = Shows(4, 4).draw(screen)[0], Terminal(4, 4)
    with use_refs(SCHEME):
        Writer(terminal, color_depth=ColorDepth.TRUECOLOR).write_ops(
            [*buffer.diff(Buffer(4, 4)), ScrollOp(*region, n)]
        )
    buffer.scroll_region_in_place(*region, n)
    assert terminal.grid == meant(buffer)


def test_after_a_scroll_a_frame_draws_where_it_did_before() -> None:
    def write(x: int, char: str) -> CellWrite:
        return CellWrite(x, 1, Cell(char, Style()))

    terminal = Terminal(3, 2)
    Writer(terminal).write_ops(
        [write(1, "漢"), write(0, "a"), ScrollOp(0, 1, 1), write(1, "b"), write(2, "c")]
    )
    assert terminal.screen == ["a漢", " bc"]


def to_block(screen: Rows, width: int) -> Block:
    lines = [Line(tuple(Span(*run) for run in row)) for row in screen]
    return join_vertical(*[line.to_block(width) for line in lines])


def trimmed(row: Row) -> Row:
    end = len(row)
    while end and (cell := row[end - 1]) is not None and cell.char == " ":
        end -= 1
    return row[:end]


@given(screen=screens, width=st.integers(1, 9), whole=st.booleans(), hyperlinks=st.booleans())
def test_a_printed_block_is_read_back_without_the_blanks_at_line_ends(
    screen: Rows, width: int, whole: bool, hyperlinks: bool
) -> None:
    block = to_block(screen, width)
    if whole:
        block = Block([block.row(y) for y in range(block.height)], block.width, ref="doc:a")
    on = Buffer(block.width, block.height)
    block.paint(on, 0, 0)
    terminal = Terminal(block.width, block.height + 1)
    writer = Writer(terminal, color_depth=ColorDepth.TRUECOLOR, hyperlinks=hyperlinks)
    with use_refs(SCHEME):
        terminal.write(render_block_ansi(block, writer))

    lines = [trimmed(row) for row in meant(on)]
    if not hyperlinks:
        lines = [[cell and cell._replace(link=None) for cell in row] for row in lines]
    assert [trimmed(row) for row in terminal.grid] == [*lines, []]
    assert terminal.touched == {(y, x) for y, line in enumerate(lines) for x in range(len(line))}

    plain = io.StringIO()
    print_block(block, plain, use_ansi=False)
    assert plain.getvalue().split("\n") == terminal.screen


def colorless(grid: list[Row]) -> list[Row]:
    return [trimmed([cell and cell._replace(look=Look()) for cell in row]) for row in grid]


@given(frames=st.lists(st.none() | screens, max_size=5))
def test_in_place_the_terminal_shows_the_last_frame_or_nothing_once_cleared(
    frames: list[Rows | None],
) -> None:
    terminal = Terminal(9, 5)
    size = patch.dict(os.environ, COLUMNS="9", LINES="5")
    with size, use_refs(SCHEME), InPlaceRenderer(terminal) as live:
        for frame in frames:
            block = to_block(frame or (), 9)
            live.clear() if frame is None else live.render(block)
            on = Buffer(9, 5)
            block.paint(on, 0, 0)
            assert colorless(terminal.grid) == colorless(meant(on))


@given(uri=st.text(min_size=1))
def test_no_uri_ends_its_link_early_or_changes_where_it_goes(uri: str) -> None:
    terminal = Terminal(2, 1)
    with use_refs(RefScheme("doc", lambda value: uri)):
        Writer(terminal).write_ops(
            [CellWrite(0, 0, Cell("a", Style()), "doc:a"), CellWrite(1, 0, Cell("b", Style()))]
        )
    linked, after = terminal.grid[0]
    assert linked.char == "a" and unquote(linked.link) == unquote(uri)
    assert after == Shown("b")
