"""Text becomes rows of cells: what is kept, where it is cut, and what rides along.

What a character is, with its marks, is `clusters`' to say, and has its own properties.
"""

from __future__ import annotations

import unicodedata
from dataclasses import replace

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import Block, Column, IconSet, Line, Span, Style, Table, Wrap, border, draw, use_icons
from painted.core import Buffer, display_width
from painted.core import truncate as truncate_block
from painted.core._text_width import (
    clusters,
    fit_marker,
    fits_to,
    truncate,
    truncate_ellipsis,
)
from painted.views.components._line_ellipsis import Amount, ellipsize_line
from painted.views.components._line_ellipsis import EllipsisSide as Side
from painted.views import (
    EllipsisSide,
    TextInputState,
    text_input,
)

from tests.property.strategies import (
    any_styles,
    CellSeen,
    grid,
    lines,
    styles,
    text_st,
)

widths = st.integers(1, 9)
MARK = "\u0315"  # has no composed form with anything
ZWJ = "\U0001f469\u200d\U0001f4bb"


def source(line: Line) -> list[CellSeen]:
    """The characters a line declares, each with the style and ref of the span it starts in."""
    owner = [span for span in line.spans for _ in span.text]
    return [
        (char, line.style.merge(owner[at].style), owner[at].ref)
        for char, _, at in clusters("".join(span.text for span in line.spans))
    ]


def shown(row: list[CellSeen]) -> list[CellSeen]:
    """The characters a row shows. After a wide one comes its right half, just like it."""
    out, cells = [], iter(row)
    for char, style, ref in cells:
        out.append((char, style, ref))
        if display_width(char) == 2:
            assert next(cells, None) == ("", style, ref)
    return out


def refs_of(line: Line) -> list[str | None]:
    block = line.to_block(None)
    return [block.cell_ref(x, 0) for x in range(block.width)]


def width_of(text: list[CellSeen]) -> int:
    return sum(display_width(char) for char, _, _ in text)


def start_that_fits(text: list[CellSeen], width: int) -> list[CellSeen]:
    return next(text[:n] for n in range(len(text), -1, -1) if width_of(text[:n]) <= width)


def padded(text: list[CellSeen], width: int, style: Style) -> list[CellSeen]:
    return text + [(" ", style, None)] * (width - width_of(text))


@given(line=lines(), width=widths)
def test_a_cut_line_is_its_longest_start_that_fits(line: Line, width: int) -> None:
    """A column that a wide character leaves keeps its style and ref."""
    (row,) = grid(line.wrap(width, wrap=Wrap.NONE))
    whole = source(line)
    kept = start_that_fits(whole, width)
    if kept == whole:
        assert shown(row) == padded(kept, width, line.style)
    else:
        left = [(" ", *whole[len(kept)][1:])] * (width - width_of(kept))
        assert shown(row) == kept + left
    assert grid(line.to_block(width)) == [row]

    shorter = line.truncate(width)
    assert shorter.width == width_of(kept) and shorter.style == line.style
    assert grid(shorter.to_block(None)) == [row[: width_of(kept)]]


def test_the_column_a_wide_character_leaves_is_linked_like_the_marker_before_it() -> None:
    block = Line((Span("日本", ref="r"),)).wrap(2, wrap=Wrap.ELLIPSIS)
    assert [(cell.char, block.cell_ref(x, 0)) for x, cell in enumerate(block.row(0))] == [
        ("…", "r"),
        (" ", "r"),
    ]


def test_a_wide_marker_with_no_room_leaves_a_blank_not_a_letter() -> None:
    """The same everywhere: a letter alone would look like the whole text."""
    with use_icons(IconSet(ellipsis="日")):
        assert truncate_ellipsis("ab", 1) == ""
        assert Block.text("ab", width=1, wrap=Wrap.ELLIPSIS).row(0)[0].char == " "
        for side in EllipsisSide:
            (cell,) = ellipsize_line(Line.plain("ab"), 1, side).to_block(1).row(0)
            assert cell.char == " "


@given(line=lines(), width=widths, marker=st.sampled_from(["~", "~~~"]))
def test_an_ellipsis_marks_a_cut_and_only_a_cut(line: Line, width: int, marker: str) -> None:
    with use_icons(IconSet(ellipsis=marker)):
        block = line.wrap(width, wrap=Wrap.ELLIPSIS)
    if line.width <= width:
        assert grid(block) == grid(line.to_block(width))
    else:
        whole = Block([line.to_block(None).row(0)], line.width, refs=[refs_of(line)])
        assert grid(block) == grid(truncate_block(whole, width, ellipsis=marker))


@given(line=lines(), width=widths, marker=st.sampled_from(["~", "~~~"]))
def test_either_end_of_a_line_can_be_kept(line: Line, width: int, marker: str) -> None:
    """The marker is on the other side, and stands for the character it is next to."""
    if line.width <= width:
        assert (
            ellipsize_line(line, width, Side.END) == ellipsize_line(line, width, Side.START) == line
        )
        return
    whole, room = source(line), width - len(marker)
    with use_icons(IconSet(ellipsis=marker)):
        start, end = (
            shown(grid(ellipsize_line(line, width, side).to_block(None))[0]) for side in Side
        )
    kept = start_that_fits(whole, room) if room > 0 else []
    mark = f"{marker[:width]:<{width - width_of(kept)}}"
    assert start == kept + [(ch, *whole[len(kept)][1:]) for ch in mark]
    kept = start_that_fits(whole[::-1], room)[::-1] if room > 0 else []
    mark = f"{marker[:width]:>{width - width_of(kept)}}"
    assert end == [(ch, *whole[-len(kept) - 1][1:]) for ch in mark] + kept


@pytest.mark.parametrize("side", Side)
def test_an_amount_in_a_line_is_whole_or_left_out(side: Side) -> None:
    """And the line ends there, since a blank in its style would look like it."""
    size = Amount("12345", Style(reverse=True))
    line = Line((Span("size "), size) if side is Side.END else (size, Span(" size")))
    for width in range(1, 12):
        cut = ellipsize_line(line, width, side)
        said = "".join(span.text for span in cut.spans)
        if width >= 10:
            assert cut == line
        elif width >= 6:
            assert said == ("size …" if side is Side.END else "… size")
        else:
            assert len(said) == width and not set(said) & set("12345")


@given(line=lines(), width=widths)
@example(Line.plain(f"a{MARK}世"), 1).via("left a blank row at the end")
@example(Line((Span("a"), Span(MARK))), 1).via("left a blank row at the end")
@example(Line.plain(ZWJ), 2).via("raised: the joined emoji measured 2 columns, not 4")
def test_char_wrap_fills_each_row_before_the_next(line: Line, width: int) -> None:
    text = [c for c in source(line) if display_width(c[0]) <= width]
    for y, row in enumerate(grid(line.wrap(width, wrap=Wrap.CHAR))):
        assert text or y == 0, "a row with nothing on it"
        fits = start_that_fits(text, width)
        assert shown(row) == padded(fits, width, line.style)
        text = text[len(fits) :]
    assert not text


@given(line=lines(alphabet="ab   \té世\u0301"), width=widths)
@example(Line.plain("a 中"), 1).via("left a blank row at the end")
@example(Line.plain(f"世a{MARK}"), 1).via("left a blank row at the end")
@example(Line.plain(f" {MARK} a"), 1).via("left a blank row in the middle")
@example(Line((Span("hel"), Span("lo world", Style(bold=True)))), 6)
def test_word_wrap_breaks_at_spaces_and_only_when_the_next_word_does_not_fit(
    line: Line, width: int
) -> None:
    """And an indent is kept, or all of it dropped when the first word does not fit after it."""
    text = [c for c in source(line) if display_width(c[0]) <= width]
    indent = run(text, of_spaces=True)
    first = run(text[indent:], of_spaces=False)
    at = indent if first and width_of(text[: indent + first]) > width else 0
    for y, row in enumerate(shown(cells) for cells in grid(line.wrap(width))):
        if y:
            at += run(text[at:], of_spaces=True)
        assert at < len(text) or y == 0, "a row with nothing on it"
        start = at
        while row and row[:1] == text[at : at + 1]:
            row, at = row[1:], at + 1
        assert row == padded([], width_of(row), line.style)

        gap = run(text[at:], of_spaces=True)
        rest = run(text[at + gap :], of_spaces=False)
        if at and rest and not gap and text[at - 1][0] != " ":
            word = run(text[:at][::-1], of_spaces=False) + rest
            assert width_of(text[at + rest - word : at + rest]) > width, "cut a word that fits"
            rest = 1
        if rest:
            assert width_of(text[start : at + gap + rest]) > width, "the next word would fit"
    assert all(char == " " for char, _, _ in text[at:])


def run(text: list[CellSeen], *, of_spaces: bool) -> int:
    return next((n for n, c in enumerate(text) if (c[0] == " ") != of_spaces), len(text))


@given(
    parts=st.lists(lines(max_size=5), min_size=1, max_size=3),
    line_break=st.sampled_from([("\n",), ("\r\n",), ("\r", "\n")]),
    style=styles(),
    width=st.none() | widths,
    mode=st.sampled_from(Wrap),
)
@example([Line.plain("a"), Line.plain("b")], ("\r", "\n"), Style(), None, Wrap.NONE).via(
    "a CRLF split across spans left a blank column"
)
def test_a_newline_starts_a_row_and_wrapping_starts_again(
    parts: list[Line], line_break: tuple[str, ...], style: Style, width: int | None, mode: Wrap
) -> None:
    spans = list(parts[0].spans)
    for part in parts[1:]:
        spans += [*map(Span, line_break), *part.spans]
    whole = Line(tuple(spans), style)
    apart = [Line(part.spans, style) for part in parts]
    if width is None:
        widest = max(part.width for part in apart)
        assert grid(whole.to_block(None)) == [grid(part.to_block(widest))[0] for part in apart]
    else:
        assert grid(whole.wrap(width, wrap=mode)) == [
            row for part in apart for row in grid(part.wrap(width, wrap=mode))
        ]


@given(
    text=st.text(alphabet="ab", max_size=4)
    | st.lists(st.sampled_from([*"ab 世é\u0301\u200d\t\n", "\r\n"]), max_size=12).map("".join),
    style=any_styles(),
    width=st.none() | st.integers(-1, 9),
)
def test_every_way_to_turn_text_into_a_block_agrees(
    text: str, style: Style, width: int | None
) -> None:
    line = Line((Span(text),), style)
    cut = grid(Block.text(text, style, width=width))
    assert cut == grid(line.to_block(width))
    if width is None or width > 0:
        assert cut == grid(Block.column([(text, style)], width=width))
    if width is None and "\n" not in text:
        assert len(cut[0]) == line.width == display_width(text)
    for mode in Wrap:
        block = grid(Block.text(text, style, width=width, wrap=mode))
        assert block == (cut if width is None else grid(line.wrap(width, wrap=mode)))
        assert mode is not Wrap.NONE or block == cut
        named = grid(Block.text(text, style, width=width, wrap=mode, ref="r"))
        assert named == [[(char, style, "r") for char, style, _ in row] for row in block]
    if width is not None and width <= 0:
        assert cut == [[]]
    assert grid(Block.text(text, width=width)) == grid(Block.text(text, Style(), width=width))


@given(
    rows=st.lists(st.tuples(text_st(max_size=6), styles()), max_size=4), width=st.none() | widths
)
def test_a_column_pads_each_row_in_its_own_style(
    rows: list[tuple[str, Style]], width: int | None
) -> None:
    widest = max((display_width(text) for text, _ in rows), default=0)
    each = [Block.text(text, style, width=width or widest) for text, style in rows]
    assert grid(Block.column(rows, width=width)) == [grid(block)[0] for block in each]


@given(
    text=text_st(max_size=12),
    width=st.integers(-1, 12),
    marker=st.sampled_from(["…", "...", "日"]),
)
def test_measuring_finds_the_longest_start_that_fits(text: str, width: int, marker: str) -> None:
    starts = [text[:at] for at in [*(at for _, _, at in clusters(text)), len(text)]]

    def longest(columns: int) -> str:
        return max((s for s in starts if display_width(s) <= max(columns, 0)), key=len)

    assert text[: fits_to(text, width)] == truncate(text, width) == longest(width)
    short = truncate_ellipsis(text, width, ellipsis=marker)
    if display_width(text) <= width:
        assert short == text
    else:
        mark = truncate(marker, width)
        assert short == longest(width - display_width(marker)) + mark
    assert truncate_ellipsis(text, width, ellipsis="") == longest(width)


@given(words=st.lists(st.sampled_from(["…", "▼", "+12", "1234", "more", "行"]), min_size=1))
def test_a_marker_is_cut_after_a_whole_word(words: list[str]) -> None:
    marker = " ".join(words)
    for width in range(display_width(marker) + 1):
        short = fit_marker(marker, width)
        starts = [" ".join(words[:n]) for n in range(len(words), 0, -1)]
        whole = [start for start in starts if display_width(start) <= width]
        assert short == (whole[0] if whole else truncate(words[0], width))


@given(text=st.text(alphabet="a\u212b\u0958\uf900", max_size=5), marked=st.booleans())
def test_a_character_with_no_mark_beside_it_is_never_replaced(text: str, marked: bool) -> None:
    """Unicode's composed form (NFC) would replace each of these three."""
    row = Block.text(text + "e\u0301" * marked).row(0)
    assert [cell.char for cell in row if cell.char.strip()] == [*text, *"\u00e9" * marked]


def _put_text(text: str, width: int) -> Block:
    whole, view = Buffer(width, 1), Buffer(width, 1)
    whole.put_text(0, 0, text, Style())
    view.region(0, 0, width, 1).put_text(0, 0, text, Style())
    return Block([[buf.get(x, 0) for x in range(width)] for buf in (whole, view)], width)


def _table_cut_at_start(text: str, width: int) -> Block:
    column = Column("h", width=width, ellipsis_side=EllipsisSide.START)
    return Table([[text]], [column]).block()


_TEXT_RENDERERS = {
    "natural": lambda text, width: Block.text(text),
    **{
        f"text-{wrap.name}": lambda text, width, wrap=wrap: Block.text(text, width=width, wrap=wrap)
        for wrap in Wrap
    },
    "column": lambda text, width: Block.column([(text, Style())], width=width),
    "line-to-block": lambda text, width: Line.plain(text).to_block(width),
    "line-truncate": lambda text, width: Line.plain(text).truncate(width).to_block(width),
    "line-wrap": lambda text, width: Line((Span("ab"), Span(text))).wrap(width),
    "put-text": _put_text,
    "border-title": lambda text, width: border(Block.empty(width, 1), title=text),
    "draw": lambda text, width: draw(text, width),
    "table-start-ellipsis": _table_cut_at_start,
    "text-input": lambda text, width: text_input(TextInputState(text=text), width),
    "placeholder": lambda text, width: text_input(
        TextInputState(), width, focused=False, placeholder=text
    ),
}


@pytest.mark.parametrize("render", _TEXT_RENDERERS.values(), ids=_TEXT_RENDERERS)
@given(
    text=st.text(alphabet="ab \u00e9\u1ead\u2260\u304c\ud55c\u4e16", max_size=12),
    width=st.integers(min_value=1, max_value=14),
)
def test_separate_marks_render_as_the_composed_character(render, text: str, width: int) -> None:
    apart = unicodedata.normalize("NFD", text)
    assert grid(render(apart, width)) == grid(render(text, width))
