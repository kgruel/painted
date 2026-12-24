"""What a class says about its fields, read back from the class: the cases a property can't draw."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from datetime import timedelta
from types import ModuleType
from typing import TYPE_CHECKING, Annotated, ClassVar, NamedTuple, Optional
from unittest import mock

import pytest

from painted import Block, meaning, paint
from painted.core.errors import DeclarationError
from painted.meaning import Bytes, Count, Percent, Words, bad, good, understood, warn
from painted.views import flatten, tree_lens
from painted.views.lens._records import meant_fields, record_fields, record_kinds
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
    assert meant_fields(BILLING) == {
        "name": "billing",
        "state": State.degraded,
        "memory": Bytes(1_900_000_000),
        "latency": timedelta(milliseconds=340),
        "used": Percent(0.83),
        "owner": None,
    }
    shown = meant_fields(BILLING) or {}
    assert shown["state"] is State.degraded and type(shown["used"]) is Percent
    assert (meant_fields(Probe("db", "down")) or {})["state"] is State.down  # ty: ignore[invalid-argument-type]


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


# --- What an annotation can be ----------------------------------------------------------

ran: list[str] = []


def tick() -> type:
    ran.append("tick")
    return int


Size = Bytes
Maybe = State | None


class Holder:
    class Inner(Words):
        up = good
        gone = bad


@dataclass
class Odd:
    alias: Size
    maybe: Maybe
    nested: Holder.Inner
    dotted: meaning.Bytes
    old: Optional[Bytes]  # noqa: UP045
    quoted: "Bytes"  # noqa: UP037
    ran: tick()  # ty: ignore[invalid-type-form]
    fails: 1 / 0  # ty: ignore[invalid-type-form]
    missing: Unknowable.Thing
    either: Bytes | Percent
    many: list[Bytes]
    last: Bytes


ODD = Odd(5000, "down", "gone", 5000, 5000, 5000, 5000, 5000, 5000, 5000, [5000], 5000)  # ty: ignore[invalid-argument-type]


def test_an_annotation_is_looked_up_and_never_run() -> None:
    assert record_kinds(Odd) == {
        "alias": Bytes,
        "maybe": State,
        "nested": Holder.Inner,
        "dotted": Bytes,
        "old": Bytes,
        "quoted": Bytes,
        "last": Bytes,
    }
    paint(ODD)
    assert not ran


def test_a_field_means_what_the_class_that_wrote_it_said() -> None:
    elsewhere = ModuleType("elsewhere")
    base = (
        "from __future__ import annotations\n"
        "from dataclasses import dataclass\n"
        "from painted.meaning import Count as State\n"
        "@dataclass\nclass Base:\n    total: State\n"
    )
    with mock.patch.dict(sys.modules, elsewhere=elsewhere):
        exec(base, elsewhere.__dict__)

        @dataclass
        class Mine(elsewhere.Base):  # ty: ignore[unsupported-base]
            state: State

        assert record_kinds(Mine) == {"total": Count, "state": State}


def test_a_class_that_cant_be_a_key_is_still_a_record() -> None:
    class Unhashable(type):
        __hash__ = None  # ty: ignore[invalid-assignment]

    @dataclass
    class Record(metaclass=Unhashable):
        size: Bytes

    class Pairs(tuple):
        _fields = ("n",)

        def _asdict(self) -> list:
            return [("n", self[0])]

    assert meant_fields(Record(5000)) == {"size": 5000}  # ty: ignore[invalid-argument-type]
    assert type((meant_fields(Record(5000)) or {})["size"]) is Bytes  # ty: ignore[invalid-argument-type]
    assert meant_fields(Pairs((5000,))) == {"n": 5000}


# --- An app gets its own values back ----------------------------------------------------


def test_what_an_app_is_handed_is_what_it_put_in() -> None:
    assert [node.value for node in flatten(BILLING)] == list(
        (record_fields(BILLING) or {}).values()
    )
    assert type(flatten(BILLING)[1].value) is str

    given: list[object] = []

    def draw(key: str, value: object, depth: int) -> Block:
        given.append(value)
        return Block.text(key)

    tree_lens(BILLING, 2, 40, node_renderer=draw)
    assert [type(value) for value in given[1:4]] == [str, str, int]


def test_an_apps_own_amount_that_changes_a_value_or_refuses_it_is_not_used() -> None:
    class Rounded(Bytes):
        def __new__(cls, value: int) -> Rounded:
            return super().__new__(cls, value // 1000 * 1000)

    class Fussy(Bytes):
        def __new__(cls, value: int) -> Fussy:
            raise RuntimeError("no")

    assert understood(5001, Rounded) == 5001 and type(understood(5000, Rounded)) is Rounded
    assert understood(5001, Fussy) == 5001


def test_a_vocabulary_can_have_a_name_of_its_own() -> None:
    assert Vocabulary.of(State, name="health").name == "health"
