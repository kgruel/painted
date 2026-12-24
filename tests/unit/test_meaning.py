"""What a class says about its fields, read back from the class: the cases a property can't draw."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING, Annotated, ClassVar, NamedTuple

import pytest

from painted import paint
from painted.core.errors import DeclarationError
from painted.meaning import Bytes, Percent, Words, bad, good, warn
from painted.views.lens._records import record_fields
from painted.vocabulary import Vocabulary
from tests.cli_run import run

if TYPE_CHECKING:
    from somewhere import Unknowable  # ty: ignore[unresolved-import]


class State(Words):
    ok = good
    degraded = warn
    down = bad


@dataclass
class Service:
    name: str
    state: State
    memory: Bytes
    latency: timedelta | None = None
    used: Annotated[Percent, "of its limit"] | None = None
    owner: Unknowable | None = None
    kind: ClassVar[str] = "service"
    note: str = field(default="", repr=False)


class Probe(NamedTuple):
    host: str
    state: State


BILLING = Service("billing", "degraded", 1_900_000_000, timedelta(milliseconds=340), 0.83)  # ty: ignore[invalid-argument-type]


def test_a_plain_value_is_what_its_field_says_it_is() -> None:
    assert record_fields(BILLING) == {
        "name": "billing",
        "state": State.degraded,
        "memory": Bytes(1_900_000_000),
        "latency": timedelta(milliseconds=340),
        "used": Percent(0.83),
        "owner": None,
    }
    shown = record_fields(BILLING) or {}
    assert shown["state"] is State.degraded and type(shown["used"]) is Percent
    assert (record_fields(Probe("db", "down")) or {})["state"] is State.down  # ty: ignore[invalid-argument-type]


def test_painting_it_changes_nothing_in_it() -> None:
    paint(BILLING)
    assert type(BILLING.state) is str and type(BILLING.memory) is int


def test_paint(capsys) -> None:
    paint(BILLING)
    assert capsys.readouterr().out.splitlines() == [
        "name:    billing",
        "state:   degraded",
        "memory:  1.8G",
        "latency: 340ms",
        "used:    83%",
        "owner:   None",
    ]
    for value, said in [
        (Bytes(5000), "4.9K"),
        (State.down, "down"),
        (timedelta(seconds=65), "1m 5s"),
        ([State.ok, Bytes(0)], "- ok\n- 0B"),
        ({"states": [State.ok, State.down]}, "states: ok, down"),
    ]:
        paint(value)
        assert capsys.readouterr().out == said + "\n"


def test_a_value_the_class_has_no_reading_for_is_shown_as_it_is(capsys) -> None:
    paint(Service("billing", "exploded", 1.5, used="most"))  # ty: ignore[invalid-argument-type]
    shown = capsys.readouterr().out.splitlines()
    assert shown[1:3] == ["state:   exploded", "memory:  1.5"] and shown[4] == "used:    most"


def test_json_has_the_whole_value() -> None:
    result = run(["--json"], fetch=lambda: Service("billing", State.degraded, Bytes(1_900_000_000)))
    assert '"state": "degraded", "memory": 1900000000' in result.out


def test_an_empty_class_of_words_is_no_vocabulary() -> None:
    class Nothing(Words):
        pass

    with pytest.raises(DeclarationError, match="'nothing' declares no values"):
        Vocabulary.of(Nothing)


def test_a_data_class_says_what_it_means_without_loading_a_renderer() -> None:
    code = (
        "import sys, painted.meaning; print(*(m for m in sys.modules if m.startswith('painted')))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == [
        "painted",
        "painted.core",
        "painted.core.errors",
        "painted.meaning",
    ]
