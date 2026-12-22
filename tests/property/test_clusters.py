"""Text divided into characters: what is kept, how wide each is, and where it starts."""

from __future__ import annotations

import os
import unicodedata

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st
from wcwidth import iter_graphemes, wcswidth, wcwidth

from painted import Block, Line, Span, Style
from painted.core import display_width
from painted.core._text_width import clusters, shown, stands_alone
from painted.views import flame_lens

from tests.property.strategies import MIXED_ALPHABET

SCRIPTS = [
    range(0x900, 0xE00),  # India: marks, vowel signs with columns, letters that join
    [*range(0xE00, 0x10A0), *range(0x1780, 0x1800)],  # Thai to Myanmar, and Khmer
    [*range(0x1100, 0x1200), 0xAC00, 0xAC01],  # Korean letters, joined and not
    [0x304B, 0x3099, 0xFF76, 0xFF9E, 0xFF9F, 0x65E5],  # half-width sound marks have a column
    [0x600, 0x6DD, 0x110BD, 0x41, 0x65E5, 0x301],  # signs that join what comes after them
    [*map(ord, "👩💻👍🏽🇺🇸🇫1 \t")] + [0x200D, 0xFE0F, 0x20E3, 0x202E, 0x2028],
]
texts = st.one_of(
    st.text(alphabet=MIXED_ALPHABET, max_size=8),
    st.text(max_size=6),
    *[st.text(alphabet=st.sampled_from([*map(chr, script)]), max_size=6) for script in SCRIPTS],
)


def never_shown(ch: str) -> bool:
    """The ruling: selectors, skin tones, and what formats text without a column."""
    return (
        "\ufe00" <= ch <= "\ufe0f"
        or "\U0001f3fb" <= ch <= "\U0001f3ff"
        or (unicodedata.category(ch) in ("Cf", "Zl", "Zp") and wcwidth(ch) < 1)
    )


def nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


@given(text=texts)
@example("日\u093e").via("measured 3 columns before wcwidth 0.8.4")
@example("日\u0e33").via("measures 3 columns still")
@example("\u3099\uff9e\uff9e").via("left a character with no column")
def test_characters_are_the_text_without_what_is_never_shown(text: str) -> None:
    found = clusters(text)
    assert all(columns in (1, 2) and columns == wcswidth(char) for char, columns, _ in found)
    assert sum(columns for _, columns, _ in found) == display_width(text)

    # A control character is a space, here a line break so as to find it again.
    instead = {"Cc": "\n", "Cs": "\ufffd"}
    kept = "".join(instead.get(unicodedata.category(ch), ch) for ch in text if not never_shown(ch))
    is_control = {at for at, ch in enumerate(text) if unicodedata.category(ch) == "Cc"}
    assert all(char == " " for char, _, at in found if at in is_control)
    joined = "".join("\n" if at in is_control else char for char, _, at in found)
    # Marks with nothing before them have nowhere to go, and nothing joins a control character.
    for whole, piece in zip(kept.split("\n"), joined.split("\n"), strict=True):
        lost = nfd(whole)[: len(nfd(whole)) - len(nfd(piece))]
        assert nfd(whole) == lost + nfd(piece)
        assert all(wcwidth(ch) == 0 or unicodedata.category(ch) == "Mc" for ch in lost)


@given(text=texts, at=st.integers(0, 8))
@example("🇯🇵ﾞ", 2).via("measured 5 columns as a line, and 3 as a block")
@example("\u0e01\u0e33\u0e33", 1).via("lost what the second span started with")
@example("\u094d\u0e33\u0e33\u0e01", 0).via("was cut to 2 columns and measured 3")
@example("\u094d\uff9e\uff9e\u0915", 0).via("a cell held two characters")
@example("e\u0301\u0301\u094d\u0939\u093f", 0).via("raised: composed, it was wider")
@example("\u304b\u094d\u3099\u1019\u304b", 0).via("composed, it joined the next letter")
@example("\u0b92\u0bd7\u0e33\u094d\u0915\u093f", 3).via("composed, it was narrower")
def test_text_divided_again_is_the_same(text: str, at: int) -> None:
    """Also when it is divided in two spans, each of which is then divided by itself."""
    assume(not any(unicodedata.category(ch) == "Cc" for ch in text))  # a space is joined
    found = [char for char, _, _ in clusters(text)]
    assert [char for char, _, _ in clusters("".join(found))] == found
    assert all([char for char, _, _ in clusters(one)] == [one] for one in found)
    apart = [char for part in shown([text[:at], text[at:]]) for char, _, _ in clusters(part)]
    assert apart == found
    line = Line((Span(text[:at]), Span(text[at:])))
    assert line.width == line.to_block(None).width == display_width(text)


@given(text=texts, more=texts, tab=st.sampled_from("\t\x00\x7f\x85"))
@example("a", "\u0301b", "\t").via("a mark joined the space of a tab")
def test_nothing_joins_a_control_character(text: str, more: str, tab: str) -> None:
    """It is a space of its own, and ends a word, whatever comes after it."""
    before, found, after = ([c[:2] for c in clusters(t)] for t in (text, text + tab + more, more))
    assert found == [*before, (" ", 1), *after]


@given(text=texts, more=texts, width=st.integers(-1, 6))
def test_a_part_of_the_list_is_its_start(text: str, more: str, width: int) -> None:
    text = text + "a" * (4 * max(width, 0) + 12) + more
    for whole in (text, more * 20):
        part = clusters(whole, width)
        assert part == clusters(whole)[: len(part)]
        assert part == clusters(whole) or sum(columns for _, columns, _ in part) > width


def test_nothing_that_is_never_shown_gets_a_cell() -> None:
    tones, selectors = map(chr, range(0x1F3FB, 0x1F400)), map(chr, range(0xFE00, 0xFE10))
    for ch in [*tones, *selectors, "\u200b", "\u200d", "\u202e", "\u2028", "\u2029", "\ufeff"]:
        assert [char for char, _, _ in clusters(f"a{ch}日{ch}")] == ["a", "日"], ascii(ch)
    # A file name that is not UTF-8, as Python gives it.
    name = os.fsdecode(b"caf\xe9")
    assert Block.text(name, Style()).row(0)[-1].char == "\ufffd"
    assert "\ufffd" in [cell.char for cell in flame_lens({name: 1, "b": 1}, 1, 20).row(0)]


@given(text=texts)
def test_only_what_is_wider_than_two_columns_is_split(text: str) -> None:
    found = [char for char, _, _ in clusters(text)]
    breaks = {len("".join(found[:n])) for n in range(len(found) + 1)}
    at = 0
    for grapheme in iter_graphemes("".join(found)):
        within = set(range(at + 1, at + len(grapheme)))
        assert not breaks & within or wcswidth(grapheme) > 2
        at += len(grapheme)


@given(text=texts)
def test_each_character_starts_where_it_says(text: str) -> None:
    starts = [start for _, _, start in clusters(text)]
    assert starts == sorted(set(starts))
    for (char, _, start), end in zip(clusters(text), [*starts, len(text)][1:], strict=True):
        assert [char] == [again for again, _, _ in clusters(text[start:end])]


@given(parts=st.lists(texts, max_size=4))
def test_a_character_is_whole_in_the_text_it_starts_in(parts: list[str]) -> None:
    now = shown(parts)
    found = clusters("".join(parts))
    assert "".join(now) == "".join(char for char, _, _ in found)
    end, ends = 0, []
    for part in parts:
        end += len(part)
        ends.append("".join(char for char, _, start in found if end - len(part) <= start < end))
    assert now == ends


@given(ch=st.characters(), other=st.sampled_from("a日é가ก"))
def test_a_character_that_stands_alone_joins_no_letter(ch: str, other: str) -> None:
    if stands_alone(ch):
        assert [char for char, _, _ in clusters(other + ch + ch + other)] == [other, ch, ch, other]


@pytest.mark.parametrize(
    "text, characters",
    [
        ("हिन्दी", ["हि", "न्दी"]),
        ("ที่นี่", ["ที่", "นี่"]),
        ("🇺🇸🇫🇷", ["🇺🇸", "🇫🇷"]),
        ("👩\u200d💻👍🏽", ["👩", "💻", "👍"]),
        ("e\u0301\u0315x", ["é\u0315", "x"]),
        ("a\u202eb\u200b", ["a", "b"]),
        ("\u0301a", ["a"]),
        ("日\u0e33a", ["日", "\u0e33", "a"]),
    ],
)
def test_what_text_is_divided_into(text: str, characters: list[str]) -> None:
    assert [char for char, _, _ in clusters(text)] == characters
