"""One cell: one character that takes a column, or the right half of one, and a style."""

from __future__ import annotations

import unicodedata
from dataclasses import fields

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Cell, Style, Wrap
from painted.core import ContractError, display_width

from tests.property.strategies import any_styles

LOW = "".join(map(chr, range(0x180)))


@given(char=st.characters(), style=any_styles())
def test_a_control_character_becomes_a_space_and_nothing_else_changes(
    char: str, style: Style
) -> None:
    for ch in LOW + char:
        expected = " " if unicodedata.category(ch) == "Cc" else ch
        if display_width(ch):
            assert (Cell(ch, style).char, Cell(ch, style).style) == (expected, style)


@given(text=st.text(max_size=3) | st.sampled_from(["\u0301", "\u200b"]))
def test_a_cell_holds_one_character_that_takes_a_column_or_a_right_half(text: str) -> None:
    if text == "" or (len(text) == 1 and display_width(text)):
        Cell(text, Style())
    else:
        with pytest.raises(ContractError, match="single character"):
            Cell(text, Style())


@given(
    text=st.text(alphabet="ab \t\r\n\x00\x1b\x7f\x9f中\u200d─", max_size=40),
    width=st.none() | st.integers(1, 20),
    wrap=st.sampled_from(Wrap),
)
def test_no_control_character_gets_past_text(text: str, width: int | None, wrap: Wrap) -> None:
    block = Block.text(text, width=width, wrap=wrap)
    shown = {ch for y in range(block.height) for cell in block.row(y) for ch in cell.char}
    assert not {ch for ch in shown if unicodedata.category(ch) == "Cc"}


@given(one=any_styles(), two=any_styles(), over=any_styles())
def test_merging_keeps_each_field_the_overlay_leaves_unset(
    one: Style, two: Style, over: Style
) -> None:
    for base in (one, two):
        merged = base.merge(over)
        for field in fields(Style):
            theirs = getattr(over, field.name)
            unset = theirs is None or theirs is False
            assert getattr(merged, field.name) == (getattr(base, field.name) if unset else theirs)
