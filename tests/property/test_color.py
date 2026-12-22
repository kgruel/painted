"""The color a terminal is sent, at each depth. The expected values are xterm's
published 256 colors and the SGR codes of ECMA-48, written out here by hand."""

from __future__ import annotations

import io
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, ColorDepth, Style, Writer
from painted.core.html import render_html
from tests.vt import Look, look

CUBE = (0, 95, 135, 175, 215, 255)
XTERM = {
    16 + 36 * r + 6 * g + b: (CUBE[r], CUBE[g], CUBE[b])
    for r in range(6)
    for g in range(6)
    for b in range(6)
} | {232 + step: (8 + 10 * step,) * 3 for step in range(24)}

# painted's red to white are brighter than xterm's, so that they read on black.
SIXTEEN = [
    ("#000000", "30", "40"),
    ("#c00000", "31", "41"),
    ("#00c000", "32", "42"),
    ("#c0c000", "33", "43"),
    ("#0000c0", "34", "44"),
    ("#c000c0", "35", "45"),
    ("#00c0c0", "36", "46"),
    ("#c0c0c0", "37", "47"),
    ("#808080", "90", "100"),
    ("#ff0000", "91", "101"),
    ("#00ff00", "92", "102"),
    ("#ffff00", "93", "103"),
    ("#0000ff", "94", "104"),
    ("#ff00ff", "95", "105"),
    ("#00ffff", "96", "106"),
    ("#ffffff", "97", "107"),
]
MARKS = ("bold", "dim", "italic", "underline", "reverse")
NAMES = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")

RGB = tuple[int, int, int]


def hex_of(rgb: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


rgbs = st.tuples(*[st.integers(0, 255)] * 3)
colors = st.none() | st.sampled_from(NAMES) | st.integers(0, 255) | rgbs.map(hex_of)
styles = st.builds(Style, colors, colors, *[st.booleans()] * 5)


def sent(style: Style, depth: ColorDepth, *, no_color: bool = False) -> str:
    return Writer(io.StringIO(), color_depth=depth, no_color=no_color).apply_style(style)


def distance(a: RGB, b: RGB) -> int:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True))


@pytest.mark.parametrize(
    ("color", "index"),
    [
        ("#5f87af", 67),
        ("#5f0000", 52),
        ("#ff5733", 203),
        ("#808080", 244),
        ("#303030", 236),
        ("#010203", 16),
        ("#ffffff", 231),
    ],
)
def test_a_hex_color_becomes_its_xterm_index(color: str, index: int) -> None:
    assert sent(Style(fg=color), ColorDepth.EIGHT_BIT) == f"\x1b[38;5;{index}m"
    assert sent(Style(bg=color), ColorDepth.EIGHT_BIT) == f"\x1b[48;5;{index}m"


def test_every_xterm_color_is_sent_and_shown_as_itself() -> None:
    for index, rgb in XTERM.items():
        color = hex_of(rgb)
        assert sent(Style(fg=color), ColorDepth.EIGHT_BIT) == f"\x1b[38;5;{index}m"
        assert f"color: {color}" in render_html(Block.text("x", Style(fg=index)))


@given(rgb=rgbs)
def test_no_xterm_color_is_nearer_than_the_one_sent(rgb: RGB) -> None:
    sgr = sent(Style(fg=hex_of(rgb)), ColorDepth.EIGHT_BIT)
    index = int(sgr.removeprefix("\x1b[38;5;").removesuffix("m"))
    assert distance(rgb, XTERM[index]) == min(distance(rgb, other) for other in XTERM.values())


@pytest.mark.parametrize(("index", "row"), enumerate(SIXTEEN))
def test_sixteen_colors_have_these_codes(index: int, row: tuple[str, str, str]) -> None:
    color, fg, bg = row
    for same in [color, index, *NAMES[index : index + 1]]:
        assert sent(Style(fg=same), ColorDepth.BASIC) == f"\x1b[{fg}m"
        assert sent(Style(bg=same), ColorDepth.BASIC) == f"\x1b[{bg}m"
        assert f'"color: {color}"' in render_html(Block.text("x", Style(fg=same)))


@given(rgb=rgbs)
def test_no_basic_color_is_nearer_than_the_one_sent(rgb: RGB) -> None:
    palette = {fg: tuple(bytes.fromhex(color[1:])) for color, fg, _ in SIXTEEN}
    code = sent(Style(fg=hex_of(rgb)), ColorDepth.BASIC)[2:-1]
    assert distance(rgb, palette[code]) == min(distance(rgb, other) for other in palette.values())


def test_on_sixteen_colors_an_index_is_sent_as_the_color_it_stands_for() -> None:
    for index, rgb in XTERM.items():
        by_index, by_hex = Style(fg=index, bg=index), Style(fg=hex_of(rgb), bg=hex_of(rgb))
        assert sent(by_index, ColorDepth.BASIC) == sent(by_hex, ColorDepth.BASIC)


@pytest.mark.parametrize("depth", [ColorDepth.EIGHT_BIT, ColorDepth.TRUECOLOR])
def test_a_terminal_with_more_colors_gets_indexes_and_names_unchanged(depth: ColorDepth) -> None:
    assert sent(Style(fg=1, bg=108), depth) == "\x1b[38;5;1;48;5;108m"
    assert sent(Style(fg="red", bg="cyan"), depth) == "\x1b[31;46m"


def test_truecolor_gets_the_rgb_itself() -> None:
    style = Style(fg="#ff8040", bg="#010203")
    assert sent(style, ColorDepth.TRUECOLOR) == "\x1b[38;2;255;128;64;48;2;1;2;3m"


@given(style=styles)
def test_without_color_only_the_color_goes(style: Style) -> None:
    colorless = sent(replace(style, fg=None, bg=None), ColorDepth.TRUECOLOR)
    assert sent(style, ColorDepth.NONE) == colorless
    for depth in ColorDepth:
        assert sent(style, depth, no_color=True) == colorless


@given(style=styles, depth=st.sampled_from(ColorDepth))
def test_a_terminal_reads_back_the_marks_and_only_colors_it_has(
    style: Style, depth: ColorDepth
) -> None:
    sgr = sent(style, depth)
    seen = look(sgr[2:-1]) if sgr else Look()
    assert seen.marks == {mark for mark in MARKS if getattr(style, mark)}
    for asked, color in ((style.fg, seen.fg), (style.bg, seen.bg)):
        assert (color is not None) == (asked is not None and depth != ColorDepth.NONE)
        if depth == ColorDepth.BASIC:
            assert color is None or color in range(16)
        if depth == ColorDepth.EIGHT_BIT:
            assert color is None or color in range(256)


def test_a_name_painted_does_not_know_sends_nothing() -> None:
    assert sent(Style(fg="mauve"), ColorDepth.TRUECOLOR) == ""
