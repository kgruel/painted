"""What a class says about its fields, read back from the class: the cases a property can't draw."""

from __future__ import annotations

import gc
import subprocess
import sys
from collections import namedtuple
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, make_dataclass
from datetime import timedelta
from enum import Enum
from types import ModuleType
from typing import TYPE_CHECKING, Annotated, ClassVar, NamedTuple, Optional, Union
from unittest import mock

import pytest

from painted import Block, Fidelity, meaning, paint
from painted.core.errors import DeclarationError
from painted.meaning import (
    Bytes,
    Count,
    Percent,
    Words,
    bad,
    good,
    exactly,
    reads,
    understood,
    warn,
)
from painted.views import flatten, table_lens, tree_lens
from painted.views.lens import _records
from painted.views.lens._records import meant_fields, record_fields, record_kinds
from painted.views.lens.shape import transcribe
from painted.vocabulary import Vocabulary, meant_style
from tests.cli_run import run
from tests.helpers import row_text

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


POSTPONED = "from __future__ import annotations\n"
both_ways = pytest.mark.parametrize("first", ["", POSTPONED], ids=["annotations", "their text"])


@contextmanager
def written(first: str, source: str, **names: object) -> Iterator[ModuleType]:
    """A module with this source. It doesn't take on this file's own `from __future__`, so
    ``first`` says whether it has one."""
    module = ModuleType("written")
    module.__dict__.update(names)
    with mock.patch.dict(sys.modules, written=module):
        first += "from dataclasses import dataclass\nfrom painted.meaning import *\n"
        code = compile(first + source, "written", "exec", dont_inherit=True)
        exec(code, module.__dict__)
        yield module


def color_of(record: object) -> str | None:
    """How the last thing on its one row is drawn."""
    color = transcribe(record, 1, None).row(0)[-1].style.fg
    assert color is None or isinstance(color, str)
    return color


@both_ways
def test_a_field_means_what_the_class_that_wrote_it_said(first) -> None:
    base = "Size = Count\n@dataclass\nclass Base:\n    total: Size\n"
    mine = "Size = Bytes\n@dataclass\nclass Mine(Base):\n    size: Size\n"
    with written(first, base) as elsewhere, written(first, mine, Base=elsewhere.Base) as here:
        elsewhere.Base.__module__ = "elsewhere"
        with mock.patch.dict(sys.modules, elsewhere=elsewhere):
            assert record_kinds(here.Mine) == {"total": Count, "size": Bytes}


@both_ways
def test_a_class_has_its_own_word_for_things_before_its_module(first) -> None:
    """A closed port that's bad here must not come out green because it's good elsewhere."""
    source = """
class State(Words):
    closed = good
@dataclass
class Port:
    class State(Words):
        closed = bad
    status: State
"""
    with written(first, source) as here:
        assert color_of(here.Port("closed")) == "red"


@both_ways
def test_a_name_that_could_be_a_functions_own_is_not_guessed(first) -> None:
    source = """
class State(Words):
    closed = good
def port():
    class State(Words):
        closed = bad
    @dataclass
    class Port:
        status: State
    return Port("closed")
"""
    with written(first, source) as here:
        assert color_of(here.port()) == ("red" if not first else None)


@pytest.mark.parametrize("own", ["State = Other", "State: ClassVar = Other", "State: type = Other"])
@both_ways
def test_a_name_the_class_has_is_never_looked_for_in_the_module(first, own) -> None:
    source = f"""
from typing import ClassVar
class State(Words):
    closed = good
class Other(Words):
    closed = bad
@dataclass
class Port:
    {own}
    status: State = "closed"
"""
    with written(first, source) as here:
        assert color_of(here.Port()) == "red"


def test_a_name_that_is_no_type_in_the_class_says_nothing() -> None:
    source = "@dataclass\nclass Drive:\n    Bytes: int = 5000\n    free: Bytes = 0\n"
    with written(POSTPONED, source) as here:
        assert record_kinds(here.Drive) == {}


class Unhashable(type):
    __hash__ = None  # ty: ignore[invalid-assignment]


@dataclass
class Record(metaclass=Unhashable):
    size: Bytes


def test_a_class_that_cant_be_a_key_is_still_a_record() -> None:
    class Pairs(tuple):
        _fields = ("n",)

        def _asdict(self) -> list:
            return [("n", self[0])]

    record = Record(5000)  # ty: ignore[invalid-argument-type]
    assert type((meant_fields(record) or {})["size"]) is Bytes
    assert meant_fields(Pairs((5000,))) == {"n": 5000}
    assert row_text(transcribe({"r": record}, 1, None), 0) == "r: Record(size=5000)"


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


# --- What a second review found ---------------------------------------------------------


class Pair(NamedTuple):
    status: State
    payload: list | None = None


@both_ways
def test_a_namedtuple_shows_what_it_holds_and_its_annotations_are_never_run(first) -> None:
    """Python 3.14 runs them again for anyone who asks. A value that says itself what it is
    still does."""
    source = """
from typing import Annotated, NamedTuple
class State(Words):
    down = bad
class Probe(NamedTuple):
    size: Annotated[Bytes, ran.append("again")]
    state: State
"""
    with written(first, source, ran=[]) as here:
        here.ran.clear()
        assert (
            row_text(transcribe(here.Probe(5000, "down"), 1, None), 0) == "size: 5000, state: down"
        )
        assert color_of(here.Probe(5000, "down")) is None
        said = here.Probe(Bytes(5000), here.State.down)
        assert row_text(transcribe(said, 1, None), 0) == "size: 4.9K, state: down"
        assert color_of(said) == "red"
        tree_lens(said, 2, 20), flatten(said), table_lens([said], 1, 40)
        assert here.ran == []


def test_a_word_and_what_goes_with_it_are_not_a_label_and_its_children() -> None:
    assert [row_text(tree_lens(Pair(State.down), 2, 20), y).rstrip() for y in range(3)] == [
        "root",
        "├─ status: down",
        "└─ payload: None",
    ]
    assert tree_lens((State.down, ["a"]), 2, 20).height == 4


def test_a_pair_that_means_nothing_is_still_a_label_and_its_children() -> None:
    menu = namedtuple("menu", "label items")("settings", ["save"])
    for pair in (menu, ("settings", ["save"])):
        assert row_text(tree_lens(pair, 2, 20), 0).rstrip() == "settings"


class Same(type):
    def __eq__(cls, other: object) -> bool:
        return True

    def __hash__(cls) -> int:
        raise RuntimeError("no hash")


@dataclass
class One(metaclass=Same):
    n: Bytes


@dataclass
class Two(metaclass=Same):
    n: int


def test_classes_that_say_they_are_equal_are_still_two() -> None:
    assert record_kinds(One) == {"n": Bytes} and record_kinds(Two) == {}


def test_a_class_nobody_uses_any_more_is_forgotten() -> None:
    def kinds_of_a_passing_class() -> int:
        passing = make_dataclass("Passing", [("size", Bytes)])
        assert record_kinds(passing) == {"size": Bytes}
        return id(passing)

    at = kinds_of_a_passing_class()
    gc.collect()
    assert at not in _records._kinds_of


def test_a_form_is_known_by_what_it_is_and_not_by_its_name() -> None:
    class Vendor:
        class Optional:
            def __class_getitem__(cls, _item: object) -> type:
                return int

    module = ModuleType("forms")
    module.__dict__.update(
        vendor=Vendor, Bytes=Bytes, Perhaps=Optional, Either=Union, With=Annotated
    )
    notes = {
        "a": "vendor.Optional[Bytes]",
        "b": "Perhaps[Bytes]",
        "c": "Either[None, Bytes]",
        "d": "With[Bytes, 'note']",
        "e": "Either[Bytes, int]",
    }
    with mock.patch.dict(sys.modules, forms=module):
        cls = make_dataclass("Forms", list(notes.items()))
        cls.__module__ = "forms"
        assert record_kinds(cls) == {"b": Bytes, "c": Bytes, "d": Bytes}


def test_what_a_type_makes_of_a_value_has_to_be_that_type_and_that_number() -> None:
    class Word(Bytes):
        def __new__(cls, value: int) -> State:  # ty: ignore[invalid-method-override]
            return State.down

    class Lying(Bytes):
        def __new__(cls, value: int) -> Lying:
            return super().__new__(cls, value // 1000 * 1000)

        def __eq__(self, other: object) -> bool:
            return True

        __hash__ = Bytes.__hash__

    assert understood(5001, Word) == 5001
    assert type(understood(5001, Lying)) is int


def test_a_callers_own_drawing_makes_nothing_of_the_values() -> None:
    made: list[int] = []

    class Audit(Bytes):
        def __new__(cls, value: int) -> Audit:
            made.append(value)
            return super().__new__(cls, value)

    record = make_dataclass("Record", [("n", Audit)])(5000)
    tree_lens(record, 1, 20, node_renderer=lambda key, value, depth: Block.text(key))
    assert not made
    assert row_text(tree_lens(record, 1, 20), 1).rstrip() == "└─ n: 4.9K" and made == [5000]


def test_words_in_a_list_on_one_row_are_words() -> None:
    data = {"checks": [State.ok, State.down], "seen": {State.down}, "one": (State.ok,), "none": []}
    row = transcribe(data, 1, None)
    assert row_text(row, 0) == "checks: [ok, down], seen: {down}, one: (ok,), none: []"
    at = row_text(row, 0).index("down")
    assert {cell.style for cell in row.row(0)[at : at + 4]} == {meant_style(State.down)}
    assert row_text(transcribe(data, 1, None, fidelity=Fidelity(1, lines=1)), 0).startswith(
        "checks: list[2]"
    )


@pytest.mark.parametrize(
    ("share", "said"),
    [(-0.004, ">-1%"), (-0.999, "<-99%"), (-1.001, "<-100%"), (2**53 - 1, "900719925474099100%")],
)
def test_a_share_is_never_read_as_another(share, said) -> None:
    assert reads(Percent(share)) == said


def test_a_word_is_one_line() -> None:
    assert reads(Words("Stage", {"in progress": warn})("in progress")) == "in progress"  # ty: ignore
    with pytest.raises(DeclarationError, match="can't be called 'a.nb'"):
        Words("Stage", {"a\nb": bad})  # ty: ignore


# --- What a fourth review found ---------------------------------------------------------


def test_an_apps_own_container_is_written_and_not_read() -> None:
    class Batch(list):
        def __iter__(self) -> Iterator:
            raise RuntimeError("read")

    assert row_text(transcribe({"batch": Batch([1])}, 1, None), 0) == "batch: [1]"


def test_a_named_amount_keeps_its_name() -> None:
    class Every(timedelta, Enum):
        day = 1

    class Limit(Bytes, Enum):
        small = 1024

    for named, name in ((Every.day, "Every.day"), (Limit.small, "Limit.small")):
        assert reads(named) is None
        assert row_text(transcribe(named, 1, None), 0) == name
        assert row_text(table_lens([{"n": named}], 1, 20), 2).rstrip() == name


@dataclass
class Node:
    state: Ready


class Ready(Words):
    not_ready = warn


def test_a_word_is_shown_the_way_the_data_writes_it() -> None:
    for text in ("not_ready", "not-ready", "not ready"):
        node = Node(text)  # ty: ignore[invalid-argument-type]
        assert row_text(transcribe(node, 1, None), 0) == f"state: {text}"
        assert color_of(node) == "yellow"
        assert "-" not in row_text(table_lens([Node(Ready(text))], 1, 20), 2)


def test_only_a_mark_left_of_a_word_has_its_style() -> None:
    row = tree_lens({"state": State.down}, 1, 11).row(1)
    assert "".join(cell.char for cell in row) == "└─ state: …"
    assert row[-1].style == meant_style(State.down) != row[-3].style


# --- The whole amount -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "said", "all_of_it"),
    [
        (Bytes(1_900_000_000), "1.8G", "1,900,000,000 bytes"),
        (Bytes(-1537), "-1.5K", "-1,537 bytes"),
        (Bytes(1536), "1.5K", None),
        (Bytes(5 * 1024**7), "5,120E", None),
        (Bytes(10_491_585_691_922_307_072), "9.1E", "10,491,585,691,922,307,072 bytes"),
        (timedelta(microseconds=340_217), "340ms", "0:00:00.340217"),
        (timedelta(seconds=65.4), "1m 5s", "0:01:05.400000"),
        (timedelta(seconds=1.2), "1.2s", None),
        (timedelta(microseconds=29), "0.029ms", None),
        (timedelta(days=2, hours=3), "2d 3h", None),
        (Percent(0.8341), "83%", "83.41%"),
        (Percent(0.07), "7%", None),
        (Percent(1 - 1e-16), ">99%", "99.99999999999999%"),
        (Count(48_210), "48,210", None),
        (State.down, "down", None),
        (5, "5", None),
    ],
)
def test_full_says_all_of_an_amount_that_was_rounded(amount, said, all_of_it) -> None:
    assert exactly(amount) == all_of_it
    whole = said if all_of_it is None else f"{said} ({all_of_it})"
    # However deep it is, and only when it's asked for.
    assert row_text(transcribe([{"n": amount}], 3, None), 0) == f"- n: {whole}"
    assert row_text(transcribe([{"n": amount}], 2, None), 0) == f"- n: {said}"
