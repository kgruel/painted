"""What a value means is read the same everywhere, without changing the value or the layout."""

from __future__ import annotations

import json
import pickle
import re
from dataclasses import make_dataclass
from datetime import timedelta
from math import isinf, isnan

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


class Coined(Words):
    """Words no other text here has a letter of. All short, since a list cuts a long string."""

    quxz = good
    q_xzzzzzq = warn
    zq = bad
    xqz = loud
    zx = quiet
    qx = plain
    zq4500 = bad  # a number is never cut, so this can leave room behind it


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


@given(share=st.one_of(st.floats(), st.floats(-2, 2), st.floats(0, 0.01), st.floats(0.99, 1.01)))
@example(share=1e308)
def test_a_share_reads_as_nothing_or_all_only_when_it_is(share) -> None:
    text = str(reads(Percent(share)))
    assert (text.lstrip("-") == "0%") == (share == 0)
    assert (text.lstrip("-") == "100%") == (abs(share) == 1)
    assert ("inf" in text, "nan" in text) == (isinf(share), isnan(share))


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
    assert f"{word}" == reads(word) == word.name == word.value
    assert json.loads(json.dumps({word: word})) == {word.name: word.name}
    assert len(State) == 7 and State.ok is not State.fine


@pytest.mark.parametrize(
    "body", [{"green": "green"}, {"pair": (1, 2)}, {"n": 1}, {"sense": good}], ids=str
)
def test_a_word_that_doesnt_say_how_its_meant_is_refused_where_its_declared(body) -> None:
    with pytest.raises(DeclarationError, match=f"Light.*{[*body][0]}"):
        Words("Light", body)  # ty: ignore


@pytest.mark.parametrize("other", ["exploded", "", 0, False, None, 1.0])
def test_a_word_a_class_doesnt_have_is_no_word(other) -> None:
    with pytest.raises(ValueError, match="is not a valid State"):
        State(other)


def test_how_a_word_is_meant_cant_be_changed_later() -> None:
    with pytest.raises(AttributeError):
        State.down.sense = warn  # ty: ignore


plain_values = st.one_of(
    states, st.text(), st.integers(), st.floats(allow_nan=False), st.none(), st.booleans()
)


@given(value=plain_values, declared=st.sampled_from([State, Bytes, Count, Percent, None]))
@example(value=2**53 + 1, declared=Percent)  # no float is this number
def test_understanding_a_value_never_loses_any_of_it(value, declared) -> None:
    result = understood(value, declared)
    assert result is value or (type(result) is declared and result == value)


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


def saying(block: Block, word: str) -> list[tuple[int, int, int]]:
    """Every place the block says this word, or starts to and is cut: (row, first, last + 1).
    No text around it has a letter of it. A cut has an ellipsis, except where a table runs out
    of room and counts the columns instead."""
    cut = "|".join(f"{word[:n]}…?" for n in range(len(word) - 1, 0, -1))
    return [
        (y, display_width(text[: found.start()]), display_width(text[: found.end()]))
        for y in range(block.height)
        for text in [row_text(block, y)]
        for found in re.finditer(f"{word}|{cut}", text)
    ]


@pytest.mark.parametrize("lens", LENSES.values(), ids=LENSES)
@given(
    word=st.sampled_from(Coined),
    before=st.text("ab漢🎉\n", max_size=6),
    key=st.sampled_from(["f", "漢", "f\nf", "f\r\nf"]),
    width=st.integers(1, 60),
    theme=themes,
)
@example(word=Coined.zq4500, before="", key="f", width=13, theme=Theme())  # zq…, then blank
def test_every_lens_gives_a_word_its_style_and_nothing_else_any(
    lens, word, before, key, width, theme
) -> None:
    if lens is LENSES["table"]:  # which refuses a line break
        before, key = before.replace("\n", ""), "f"
    with use_theme(theme):
        meant = lens({"b": before, key: word, "n": 7}, width)
        said = lens({"b": before, key: str(word.value), "n": 7}, width)
        style = meant_style(word)
    places = saying(meant, word.name)
    for y in range(meant.height):
        for x, (cell, was) in enumerate(zip(meant.row(y), said.row(y), strict=True)):
            inside = any(row == y and first <= x < last for row, first, last in places)
            assert cell.char == was.char
            if lens is LENSES["table"] and cell.char == "…":
                break  # a table gives its own mark, `… +2c`, the style of the cell it cuts
            if cell.char == "…" and not inside:  # what it stands for can start with the word
                assert cell.style in (was.style, was.style.merge(style))
                continue
            assert cell.style == (was.style.merge(style) if inside else was.style)


@pytest.mark.parametrize("lens", LENSES.values(), ids=LENSES)
@given(word=st.sampled_from(Coined), size=st.integers(0, 10**12), width=st.integers(1, 60))
def test_a_plain_value_is_drawn_as_the_field_it_is_in(lens, word, size, width) -> None:
    Job = make_dataclass("Job", [("state", Coined), ("size", Bytes | None)])
    said = lens(Job(word.name, size), width)
    meant = lens(Job(word, Bytes(size)), width)
    assert [said.row(y) for y in range(said.height)] == [meant.row(y) for y in range(meant.height)]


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
        ("_Private", "private"),
        ("disk_state", "disk-state"),
        ("DiskState", "disk-state"),
        ("HTTPState", "http-state"),
        ("S3Tier", "s3-tier"),
    ],
)
def test_a_vocabulary_is_named_after_its_class(name, called) -> None:
    assert Vocabulary.of(Words(name, {"ok": good})).name == called  # ty: ignore
