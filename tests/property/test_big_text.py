"""Big text is the public font, pixel for pixel, one glyph after another."""

from __future__ import annotations

import string

from hypothesis import given
from hypothesis import strategies as st

from painted import Style, join_horizontal
from painted.views import BIG_GLYPHS, BigTextFormat, render_big

from tests.helpers import row_text
from tests.property.strategies import any_styles, grid

HALVES = {" ": (0, 0), "▀": (1, 0), "▄": (0, 1), "█": (1, 1)}
WHOLES = {" ": (0,), "█": (1,)}

messages = st.text(alphabet=string.printable + "§日", max_size=5)


@given(text=messages, style=any_styles(), size=st.sampled_from([1, 2]))
def test_filled_text_shows_the_pixels_of_the_font(text: str, style: Style, size: int) -> None:
    glyphs = [
        BIG_GLYPHS.get(" " if ch in "\t\n\r" else ch.lower(), BIG_GLYPHS["\x00"]) for ch in text
    ]
    font = [
        [glyph[y] >> x & 1 for glyph in glyphs for x in range(9)][: 9 * len(text) - 1]
        for y in range(8)
    ]
    cells = grid(render_big(text, style, size=size))
    pixels = [
        [({1: HALVES, 2: WHOLES}[size][char])[part] for char, _, _ in row]
        for row in cells
        for part in range(3 - size)
    ]
    assert pixels == font
    assert {drawn for row in cells for char, drawn, _ in row if char != " "} <= {style}


@given(text=messages, style=any_styles(), size=st.sampled_from([1, 2]))
def test_outlined_text_is_its_letters_side_by_side(text: str, style: Style, size: int) -> None:
    def outline(text: str):
        return render_big(text, style, size=size, format=BigTextFormat.OUTLINE)

    whole = outline(text)
    letters = [outline(ch) for ch in text]
    assert whole.height == (3 if size == 1 else 5)
    assert {(b.width, b.height) for b in letters} <= {(whole.height, whole.height)}
    assert grid(whole) == (grid(join_horizontal(*letters, gap=1)) if text else [[]] * whole.height)
    assert grid(whole) == grid(outline(text.upper())) == grid(outline(text.replace("\t", " ")))


def test_an_unknown_character_is_outlined_as_a_box() -> None:
    block = render_big("t§", format=BigTextFormat.OUTLINE)
    assert [row_text(block, y) for y in range(3)] == ["─── ┌─┐", " │  │ │", " │  └─┘"]


def test_the_font_has_every_letter_and_digit_and_each_is_different() -> None:
    letters = string.ascii_lowercase + string.digits
    assert set(letters + " .,!?-:") <= set(BIG_GLYPHS)
    assert all(len(glyph) == 8 and max(glyph) < 256 for glyph in BIG_GLYPHS.values())
    assert len({BIG_GLYPHS[ch] for ch in letters}) == len(letters)
