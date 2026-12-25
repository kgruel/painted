"""``paint()``: what it writes, and what it reads of where it writes. And ``show()``,
which it replaces."""

from __future__ import annotations

import io
import itertools
import shutil
from dataclasses import dataclass
from enum import Enum, Flag, IntEnum, auto
from types import MappingProxyType
from typing import NamedTuple

import pytest

from painted import (
    ASCII_ICONS,
    Block,
    Capabilities,
    Fidelity,
    Picture,
    RefScheme,
    Style,
    Table,
    current_capabilities,
    current_icons,
    paint,
    show,
    use_refs,
)

from tests.cli_run import Output, colours


def _to(kind: str = "pipe", encoding: str | None = "utf-8") -> Output:
    return Output(kind, encoding, lambda shown: None)


def _painted(*subject: object, **options) -> str:
    out = _to()
    paint(*subject, file=out, **options)
    return out.getvalue()


class Status(Enum):
    DOWN = "down"


class Level(IntEnum):
    HIGH = 9


class Colour(str, Enum):
    RED = "red"


class Perm(Flag):
    R = auto()
    W = auto()


class Point(NamedTuple):
    x: int
    y: int


@dataclass
class Server:
    name: str
    ports: list[int]


# docs/PAINT_DESIGN.md section 3. The last four are deferred there, not mistakes.
WRITTEN = [
    ({"host": "prod-1", "ok": True}, "host: prod-1\nok:   True\n"),
    ((10, 20), "- 10\n- 20\n"),
    (Point(3, 4), "x: 3\ny: 4\n"),
    (Server("api", [80, 443]), "name:  api\nports: 80, 443\n"),
    ({"outer": {"inner": "v"}}, "outer: inner: v\n"),
    (Status.DOWN, "Status.DOWN\n"),
    (Level.HIGH, "Level.HIGH\n"),
    (Colour.RED, "Colour.RED\n"),
    (Perm.R | Perm.W, "Perm.R|W\n"),
    (Perm(0), "Perm(0)\n"),
    (ValueError("boom"), "boom\n"),
    (MappingProxyType({"a": 1}), "{'a': 1}\n"),
    (range(3), "range(0, 3)\n"),
]


@pytest.mark.parametrize("subject, written", WRITTEN, ids=lambda v: type(v).__name__)
def test_a_subject_is_written_as_what_it_declares(subject, written):
    assert _painted(subject) == written


def test_depth_is_how_much():
    counted = {"tuple[3]": (1, 2, 3), "list[3]": [1, 2, 3], "2 rows": [Point(1, 2)] * 2}
    assert all(_painted(subject, depth=0) == f"{said}\n" for said, subject in counted.items())
    assert _painted({"a": 1, "b": 2}, depth=0) == "a: 1, b: 2\n"
    server = Server("api", [80, 443])
    assert _painted(server) == _painted(server, depth=1) != _painted(server, depth=2)


def test_nothing_is_a_blank_line_and_a_format_is_refused():
    assert _painted() == "\n"
    with pytest.raises(TypeError):
        paint({"a": 1}, format="json")  # type: ignore[call-arg]


def test_a_picture_is_drawn_as_it_says_and_a_block_as_it_is():
    asked = []

    @dataclass(frozen=True)
    class Own(Picture):
        data: object

        def block(self, width=None, fidelity=Fidelity()):
            asked.append((width, fidelity.depth))
            return Block.text(f"[{self.data}]", Style())

    assert _painted(Own("hi"), depth=2) == "[hi]\n"
    assert asked == [(shutil.get_terminal_size().columns, 2)]
    assert _painted(Block.text("drawn", Style()), depth=0) == "drawn\n"
    assert _painted(Table([{"a": 1}])) == "a\n─\n1\n"


def test_what_a_picture_is_told_of_the_destination_is_so(monkeypatch):
    """Of the file, not of stdout."""

    @dataclass(frozen=True)
    class Own(Picture):
        data: object = None

        def block(self, width=None, fidelity=Fidelity()):
            told.append((current_capabilities(), current_icons()))
            return Block.text("x", Style(fg="red", bg="blue"), ref="fact:1")

    for kind, stdout, encoding, no_color in itertools.product(
        ("terminal", "pipe"), ("terminal", "pipe"), ("utf-8", "ascii", None), ("", "1")
    ):
        monkeypatch.setenv("NO_COLOR", no_color)
        monkeypatch.setattr("sys.stdout", _to(stdout))
        told: list = []
        out = _to(kind, encoding)
        with use_refs(RefScheme("fact", lambda v: f"https://x/{v}")):
            paint(Own(), file=out)
        ((can, icons),) = told
        ansi = kind == "terminal"
        assert can == Capabilities(
            color=ansi and not no_color, glyph=encoding == "utf-8", link=ansi
        )
        assert len(colours(out.getvalue())) == 2 * can.color
        assert ("https://x/1" in out.getvalue()) == can.link
        assert (icons is ASCII_ICONS) == (not can.glyph)
        assert current_capabilities() == Capabilities() and current_icons() is not ASCII_ICONS


def test_show_is_paint_and_warns():
    for subject in ((), ([1, 2, 3],), (Level.HIGH,), (Server("api", [80]),)):
        out = io.StringIO()
        with pytest.warns(DeprecationWarning, match="use paint"):
            show(*subject, file=out)
        assert out.getvalue() == _painted(*subject)
