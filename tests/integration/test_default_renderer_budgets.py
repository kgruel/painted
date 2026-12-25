"""``--max-chars`` and ``--max-lines`` limit the default renderer's output at every
depth that shows values or items, and nothing else does."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import NamedTuple

import pytest

from painted.cli import run_cli

LONG = "x" * 60
WIDE = [f"item{i}" for i in range(9)]


@dataclass
class Row:
    name: str = LONG
    tags: list[str] = field(default_factory=lambda: list(WIDE))


class Region(StrEnum):
    NORTH = LONG


class Point(NamedTuple):
    label: str = LONG


LONG_STRINGS: dict[str, Callable[[], object]] = {
    "str": lambda: LONG,
    "dict": lambda: {"a": LONG, "b": LONG},
    "one-key dict": lambda: {"a": LONG},
    "list": lambda: [LONG, LONG],
    "set": lambda: {LONG},
    "records": lambda: [{"n": LONG}, {"n": LONG}],
    "nested": lambda: {"a": {"b": LONG}, "c": 1},
    "deep": lambda: {"a": {"b": {"c": {"d": LONG}}}},
    "dataclass": lambda: Row(tags=[]),
    "dataclass in a dict": lambda: {"row": Row(tags=[]), "c": 1},
    "namedtuple in a dict": lambda: {"p": Point(), "c": 1},
}

LONG_COLLECTIONS: dict[str, Callable[[], object]] = {
    "dict": lambda: {name: i for i, name in enumerate(WIDE)},
    "list": lambda: list(WIDE),
    "tuple": lambda: tuple(WIDE),
    "set": lambda: set(WIDE),
    "nested": lambda: {"a": list(WIDE), "b": 1},
    "one-key nested": lambda: {"a": {"b": list(WIDE)}},
    "deep": lambda: {"a": {"b": {"c": {"d": list(WIDE)}}}},
    "dataclass": lambda: Row(name=""),
    "dataclass in a dict": lambda: {"row": Row(name=""), "c": 1},
}

DEPTHS = [[], ["-v"], ["-vv"]]


def _output(argv, fetch, capsys) -> str:
    assert run_cli(["--plain", *argv], fetch=fetch, budgets=True) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("depth", DEPTHS, ids=["default", "-v", "-vv"])
@pytest.mark.parametrize("shape", LONG_STRINGS)
def test_max_chars_limits_every_string(shape, depth, capsys):
    out = _output([*depth, "--max-chars", "20"], LONG_STRINGS[shape], capsys)
    assert max(map(len, re.findall("x+", out)), default=0) <= 20


@pytest.mark.parametrize("depth", DEPTHS, ids=["default", "-v", "-vv"])
@pytest.mark.parametrize("shape", LONG_COLLECTIONS)
def test_max_lines_limits_every_collection(shape, depth, capsys):
    out = _output([*depth, "--max-lines", "3"], LONG_COLLECTIONS[shape], capsys)
    assert len(re.findall(r"item\d", out)) <= 3
    assert re.search(r"\+6 more|\w\[\d+\]", out), "says how many there are"


@pytest.mark.parametrize("depth", DEPTHS, ids=["default", "-v", "-vv"])
@pytest.mark.parametrize("shape", [*LONG_STRINGS, *LONG_COLLECTIONS])
def test_a_budget_the_data_fits_changes_nothing(shape, depth, capsys):
    fetch = {**LONG_STRINGS, **LONG_COLLECTIONS}[shape]
    unbudgeted = _output(depth, fetch, capsys)
    assert _output([*depth, "--max-chars", "60", "--max-lines", "9"], fetch, capsys) == unbudgeted


def test_a_string_under_max_chars_keeps_it_all_in_an_inline_list(capsys):
    out = _output(["--max-chars", "60"], lambda: {"a": [LONG], "b": 1}, capsys)
    assert out == f"a: {LONG}\nb: 1\n"


def test_an_enum_is_its_name_whatever_its_value(capsys):
    fetch = lambda: {"region": Region.NORTH, "n": 1}  # noqa: E731
    assert _output(["-v", "--max-chars", "5"], fetch, capsys).startswith("region: Region.NORTH")


def test_a_limited_row_still_fits_the_terminal():
    from painted.core.fidelity import Fidelity
    from painted.views.lens.shape import transcribe
    from tests.helpers import row_text

    budget = Fidelity(depth=1, lines=3, chars=4)
    for fetch in LONG_COLLECTIONS.values():
        for width in (1, 5, 12, 20, 40):
            block = transcribe(fetch(), 1, width, fidelity=budget)
            assert (block.width, block.height) == (width, 1), row_text(block, 0)


class Records(list):
    """An app's own list."""


@pytest.mark.parametrize(
    ("data", "row"),
    [
        ([{"n": 1}, {"n": 2}], "list[2]"),
        (Records([{"n": 1}, {"n": 2}]), "list[2]"),
        ({"n": 1, "tags": ["a", "b"]}, "n: 1, tags: ['a', 'b']"),
        ({"error": "one\ntwo"}, "error: one two"),
        ("one\ntwo", "one two"),
        (Point("here"), "label: here"),
        (None, "None"),
    ],
)
def test_q_is_one_row(data, row, capsys):
    assert _output(["-q"], lambda: data, capsys) == f"{row}\n"
