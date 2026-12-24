"""What a value means is read the same everywhere, without changing the value or the layout."""

from __future__ import annotations

import json
import pickle
import re
from dataclasses import make_dataclass
from datetime import timedelta

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import Block, Palette, Style, Theme, use_theme
from painted.core import display_width
from painted.core.errors import DeclarationError
from painted.meaning import (
    Bytes,
    Count,
    Percent,
    Words,
    bad,
    good,
    loud,
    plain,
    quiet,
    reads,
    understood,
    warn,
)
from painted.palette import DEFAULT_PALETTE, MONO_PALETTE
from painted.views import DataExplorerState, data_explorer, table_lens, tree_lens
from painted.views.lens.shape import transcribe
from painted.vocabulary import Thresholds, Vocabulary, meant_style, vocab_style
from tests.helpers import row_text


class State(Words):
    ok = good
    fine = good
    not_ready = warn
    down = bad
    idle = plain
    urgent = loud
    done = quiet


states = st.sampled_from(State)
palettes = st.sampled_from([DEFAULT_PALETTE, MONO_PALETTE, Palette(text=Style(fg="white"))])
themes = st.builds(
    lambda palette, role, style: Theme(palette=palette, roles={role: style}),
    palettes,
    st.sampled_from(["success", "error", "loud", "text"]),
    st.sampled_from([Style(fg="cyan"), Style(underline=True)]),
)
UNITS = {unit: 1024**power for power, unit in enumerate("BKMGTPE")}
SPANS = {"ms": 1_000, "s": 1_000_000, "m": 60_000_000, "h": 3_600_000_000, "d": 86_400_000_000}
lengths = st.one_of(
    st.timedeltas(),
    st.timedeltas(timedelta(days=-3), timedelta(days=3)),
    st.timedeltas(timedelta(0), timedelta(minutes=2)),
    st.integers(0, 20_000).map(lambda us: timedelta(microseconds=us)),
)


# --- Amounts ----------------------------------------------------------------------------


def size_of(text: str) -> float:
    number, unit = text[:-1].replace(",", ""), text[-1]
    return float(number) * UNITS[unit]


@given(size=st.one_of(st.integers(-(2**20), 2**20), st.integers(-(2**80), 2**80)))
@example(size=1_048_064)  # 1023.5K: not "1024K"
@example(size=-1_900_000_000)
def test_a_size_is_read_to_within_a_twentieth_and_never_as_1024_of_a_unit(size) -> None:
    text = reads(Bytes(size))
    assert text is not None and abs(size_of(text) - size) <= abs(size) / 20
    assert abs(float(text[:-1].replace(",", ""))) < 1024 or text.endswith("E")


@given(a=st.integers(0, 2**45), b=st.integers(0, 2**45))
def test_a_bigger_size_never_reads_smaller(a, b) -> None:
    a, b = sorted((a, b))
    assert size_of(str(reads(Bytes(a)))) <= size_of(str(reads(Bytes(b))))


def length_of(text: str) -> tuple[float, int]:
    """(how long that is, and what its smallest part is worth), in microseconds."""
    parts = re.findall(r"([\d.]+)(ms|[smhd])", text)
    total = sum(float(number) * SPANS[unit] for number, unit in parts)
    return (-total if text.startswith("-") else total), SPANS[parts[-1][1]]


@given(length=lengths)
@example(length=timedelta(seconds=59.7))  # not "60s"
@example(length=timedelta(seconds=3599.7))  # not "59m 60s"
@example(length=timedelta(hours=23, minutes=59, seconds=45))
@example(length=timedelta(microseconds=999_700))
def test_a_length_of_time_is_read_to_within_its_last_part(length) -> None:
    text = reads(length)
    assert text is not None
    said, last = length_of(text)
    exact = length // timedelta(microseconds=1)
    # A part that came out as nothing isn't written, so `2d` can stand for `2d 0h`.
    below = {"d": 3_600_000_000, "h": 60_000_000, "m": 1_000_000}.get(text[-1], last)
    assert abs(said - exact) <= max(below, last if " " in text else 0) / 2 + 1e-3
    assert re.fullmatch(
        r"-?(\d+(\.\d+)?ms|\d+(\.\d)?s|\d+m( \d+s)?|\d+h( \d+m)?|\d+d( \d+h)?)", text
    )
    most = {"ms": 1000, "s": 60, "m": 60, "h": 24}
    for number, unit in re.findall(r"([\d.]+)(ms|[smh])", text):
        assert float(number) < most[unit]


@given(share=st.one_of(st.floats(-2, 2), st.floats(0, 0.01), st.floats(0.99, 1.01)))
def test_a_share_reads_as_nothing_or_all_only_when_it_is(share) -> None:
    text = str(reads(Percent(share)))
    assert (text.lstrip("-") == "0%") == (share == 0)
    assert (text.lstrip("-") == "100%") == (abs(share) == 1)


@given(number=st.integers(-(10**12), 10**12))
def test_a_count_is_exact(number) -> None:
    assert str(reads(Count(number))).replace(",", "") == str(number)


@given(number=st.integers())
def test_an_amount_is_still_its_number(number) -> None:
    for amount in (Bytes(number), Count(number)):
        assert str(amount) == json.dumps(amount) == str(number)
        assert amount + 1 == number + 1


@given(value=st.one_of(st.integers(), st.floats(), st.text(), st.none(), st.booleans()))
def test_a_plain_value_has_no_reading_of_its_own(value) -> None:
    assert reads(value) is None


# --- Words ------------------------------------------------------------------------------


@given(a=st.one_of(states, st.text()), b=states, c=st.one_of(states, st.text()))
def test_a_word_equals_what_names_it(a, b, c) -> None:
    assert (a == b) == (str(a) == b.name) == (b == a)
    if a == b and b == c:
        assert a == c and hash(a) == hash(b) == hash(c)


@pytest.mark.parametrize("word", State)
def test_a_word_is_found_by_name_and_two_can_be_meant_alike(word) -> None:
    assert State(word.name) is State(word.name.replace("_", "-")) is word
    assert pickle.loads(pickle.dumps(word)) is word
    assert f"{word}" == reads(word) == word.name
    assert len(State) == 7 and State.ok is not State.fine


def test_a_word_that_doesnt_say_how_its_meant_is_refused_where_its_declared() -> None:
    with pytest.raises(DeclarationError, match="Light.green = 'green' doesn't say"):

        class Light(Words):
            green = "green"  # ty: ignore[invalid-assignment]

    with pytest.raises(ValueError, match="'exploded' is not a valid State"):
        State("exploded")


@given(
    value=st.one_of(
        states, st.text(), st.integers(), st.floats(allow_nan=False), st.none(), st.booleans()
    ),
    declared=st.sampled_from([State, Bytes, Count, Percent, int, str, None, "State", list[int]]),
)
def test_understanding_a_value_never_loses_any_of_it(value, declared) -> None:
    result = understood(value, declared)
    assert result is value or (result == value or State(value) is result)
    assert result is value or type(result) is declared


# --- Shown the same everywhere ----------------------------------------------------------


@pytest.mark.parametrize("word", State)
@given(theme=themes)
def test_a_word_looks_the_same_from_its_class_and_from_its_vocabulary(word, theme) -> None:
    vocabulary = Vocabulary.of(State)
    with use_theme(theme):
        assert vocab_style(vocabulary, word.name) == meant_style(word)


LENSES = {
    "paint": lambda data, width: transcribe(data, 2, width),
    "paint, on one row": lambda data, width: transcribe(data, 1, width),
    "paint, in a list": lambda data, width: transcribe([data], 2, width),
    "table": lambda data, width: table_lens([data], 1, width),
    "tree": lambda data, width: tree_lens(data, 2, width),
    "explorer": lambda data, width: data_explorer(DataExplorerState(data=data), width, 6),
}


def cells_saying(block: Block, word: str) -> list[list[Style]]:
    """The styles under each place the block says this word."""
    found = []
    for y in range(block.height):
        text = row_text(block, y)
        for match in re.finditer(rf"(?<!\w){word}(?!\w)", text):
            start = display_width(text[: match.start()])
            found.append([cell.style for cell in block.row(y)[start : start + len(word)]])
    return found


@pytest.mark.parametrize("lens", LENSES.values(), ids=LENSES)
@given(
    state=states,
    before=st.text("ab漢🎉", max_size=6),
    width=st.one_of(st.none(), st.integers(1, 60)),
    theme=themes,
)
def test_every_lens_shows_a_word_in_its_own_style_and_changes_nothing_else(
    lens, state, before, width, theme
) -> None:
    Job = make_dataclass("Job", [("name", str), ("state", State), ("size", int)])
    width = 80 if width is None and lens in (LENSES["tree"], LENSES["explorer"]) else width
    with use_theme(theme):
        meant = lens(Job(before, state, 7), width)
        text = lens(
            Job(before, state.name, 7), width
        )  # a plain string, and the class says what it is
        nothing = lens({"name": before, "state": state.name, "size": 7}, width)
        style = meant_style(state)
    assert [meant.row(y) for y in range(meant.height)] == [text.row(y) for y in range(text.height)]
    assert [row_text(meant, y) for y in range(meant.height)] == [
        row_text(nothing, y) for y in range(nothing.height)
    ]
    said, unsaid = cells_saying(meant, state.name), cells_saying(nothing, state.name)
    for styles, usual in zip(said, unsaid, strict=True):
        assert styles == [was.merge(style) for was in usual]
    changed = sum(
        a != b
        for y in range(meant.height)
        for a, b in zip(meant.row(y), nothing.row(y), strict=True)
    )
    if said and width is not None and width >= 60:
        assert changed in (0, len(state.name)), "the word has the style, and nothing around it"


def test_thresholds_and_gutters_take_a_class_of_words() -> None:
    class Room(Words):
        fine = good
        tight = warn
        full = bad

    class Backwards(Words):
        full = bad
        fine = good

    room = Vocabulary.of(Room, ordered=True)
    assert Thresholds(room, {0: "fine", 0.8: "tight", 0.95: "full"}).resolve(0.9) == "tight"
    assert room.at_least("tight") == ("tight", "full") and room.attention == "last"
    assert Vocabulary.of(Backwards).attention == "first"
    assert not Vocabulary.of(Room).ordered


@pytest.mark.parametrize(
    ("name", "called"),
    [
        ("State", "state"),
        ("DiskState", "disk-state"),
        ("HTTPState", "http-state"),
        ("S3Tier", "s3-tier"),
    ],
)
def test_a_vocabulary_is_named_after_its_class(name, called) -> None:
    assert Vocabulary.of(Words(name, {"ok": good})).name == called  # ty: ignore
