"""A text field beside the two halves of its text, before and after the cursor."""

from __future__ import annotations

from dataclasses import replace
from unicodedata import normalize

from hypothesis import example, given
from hypothesis import strategies as st

from painted import Block, Style
from painted.core import display_width
from painted.views import TextInputState, text_input

CURSOR = Style(reverse=True)

texts = st.lists(
    st.sampled_from(["a", "b", " ", "漢", "語", "é", "e\u0301", "\n"]), max_size=8
).map("".join)
edits = st.one_of(
    st.tuples(st.sampled_from(["insert", "set_text"]), texts),
    st.tuples(
        st.sampled_from(
            ["delete_back", "delete_forward", "move_left", "move_right", "move_home", "move_end"]
        ),
        st.none(),
    ),
)


def letters(text: str) -> str:
    """What the cells of ``text`` hold: marks joined to their letter, a blank for a break."""
    return normalize("NFC", text).replace("\n", " ").replace("\u0301", "")


def read(block: Block) -> tuple[str, str, str]:
    """The characters before the cursor, under it, and after it."""
    parts, cells = ["", "", ""], iter(block.row(0))
    for cell in cells:
        at = 1 if cell.style == CURSOR else 2 if parts[1] else 0
        parts[at] += cell.char
        if display_width(cell.char) == 2:
            assert next(cells) == replace(cell, char="")
    return parts[0], parts[1], parts[2]


@given(session=st.lists(edits, max_size=15), width=st.integers(1, 9), offset=st.integers(0, 20))
@example([("insert", "漢語漢"), ("move_left", None)], 2, 0)
@example([("insert", "漢語漢")], 2, 0)
@example([("insert", "e\u0301a"), ("move_left", None), ("move_left", None)], 5, 0)
def test_the_cursor_is_in_the_field_between_what_is_before_and_after_it(
    session, width: int, offset: int
) -> None:
    state, before, after = TextInputState(), "", ""
    for op, text in session:
        before, after = {
            "insert": lambda: (before + text, after),
            "set_text": lambda: (text, ""),
            "delete_back": lambda: (before[:-1], after),
            "delete_forward": lambda: (before, after[1:]),
            "move_left": lambda: (before[:-1], before[-1:] + after),
            "move_right": lambda: (before + after[:1], after[1:]),
            "move_home": lambda: ("", before + after),
            "move_end": lambda: (before + after, ""),
        }[op]()
        state = getattr(state, op)(*[] if text is None else [text])
        assert (state.text, state.cursor) == (before + after, len(before))

        scrolled = replace(state, scroll_offset=offset)
        block = text_input(scrolled, width, cursor_style=CURSOR)
        assert (block.width, block.height) == (width, 1)
        assert text_input(scrolled, width, cursor_style=CURSOR).row(0) == block.row(0)
        left, under, right = read(block)
        assert len(under) == 1
        if after.startswith("\u0301"):
            continue  # inside a character: before or after it, but in the field
        assert letters(before).endswith(left)
        ahead = letters(after)
        if display_width(ahead[:1]) > width - display_width(left):
            assert (under, right) == (" ", "")
        else:
            assert under == (ahead or " ")[0]
            assert ahead.startswith((under + right).rstrip())


@given(text=texts, width=st.integers(0, 9), hint=texts)
def test_without_focus_there_is_no_cursor_and_an_empty_field_shows_its_hint(
    text: str, width: int, hint: str
) -> None:
    block = text_input(TextInputState(text), width, focused=False, placeholder=hint)
    assert (block.width, block.height) == (width, 1)
    shown, under, right = read(block)
    assert not under and not right
    assert letters(text or hint).startswith(shown.rstrip())
    dim = {cell.style for cell in block.row(0)[: display_width(shown.rstrip())]}
    assert text or dim <= {Style(dim=True)}


def test_a_field_with_no_columns_shows_nothing_and_no_cursor() -> None:
    for text in ("", "ab"):
        assert text_input(TextInputState(text), 0).width == 0


def test_the_hint_goes_when_the_field_has_focus() -> None:
    block = text_input(TextInputState(), 5, placeholder="name", cursor_style=CURSOR)
    assert read(block) == ("", " ", "    ")
