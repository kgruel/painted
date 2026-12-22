"""The cursor never leaves the field, wherever it moves."""

from __future__ import annotations

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from painted.core import display_width
from painted.views import TextInputState, text_input


def under_the_cursor(text: str, cursor: int, scroll_offset: int, width: int) -> str:
    block = text_input(TextInputState(text, cursor, scroll_offset), width)
    assert block.width == width
    return "".join(cell.char for cell in block.row(0) if cell.style.reverse)


@given(
    text=st.text(alphabet="ab", max_size=12) | st.text(alphabet="ab世", max_size=5),
    cursor=st.integers(0, 12),
    scroll_offset=st.integers(0, 12),
    width=st.integers(1, 6),
)
def test_the_cursor_is_always_on_its_character_or_a_blank(
    text: str, cursor: int, scroll_offset: int, width: int
) -> None:
    cursor %= len(text) + 1
    if "世" in text:
        scroll_offset = 0
        assume(display_width(text[:cursor]) < width)
    char = text[cursor : cursor + 1].replace("世", "世 ")
    assert under_the_cursor(text, cursor, scroll_offset, width) in {char or " ", " "}


@pytest.mark.xfail(strict=True, reason="scrolling stops before a wide character it would split")
def test_the_cursor_stays_in_view_after_wide_text() -> None:
    assert under_the_cursor("世", cursor=1, scroll_offset=0, width=2) == " "
