"""``paint()``: what it writes, and what it reads of where it writes. And ``show()``,
which it replaces."""

from __future__ import annotations

import io
import itertools
from dataclasses import dataclass
from enum import Enum, Flag, IntEnum, auto
from types import MappingProxyType
from typing import NamedTuple

import pytest

from painted import (
    ASCII_ICONS,
    Block,
    Capabilities,
    RefScheme,
    Style,
    current_capabilities,
    current_icons,
    paint,
    show,
    use_refs,
)
from painted.views import chart_lens, shape_lens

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


def test_low_zoom_names_what_it_leaves_out():
    subjects = {"tuple[3]": (1, 2, 3), "list[3]": [1, 2, 3], "dict[1]": {"a": 1}}
    assert all(_painted(subject, zoom=0) == f"{name}\n" for name, subject in subjects.items())
    assert _painted([(1, 2), frozenset({3})], zoom=1) == "tuple[2], set[1]\n"
    assert _painted({"a": 1, "b": 2}, zoom=1) == "a: 1, b: 2\n"


def test_nothing_is_a_blank_line_and_a_format_is_refused():
    assert _painted() == "\n"
    with pytest.raises(TypeError):
        paint({"a": 1}, format="json")  # type: ignore[call-arg]


def test_a_lens_interprets_anything_but_a_block():
    asked = []

    def lens(data, zoom, width):
        asked.append((data, zoom))
        return Block.text(f"[{data}]", Style())

    assert _painted("hi", lens=lens) == "[hi]\n"
    assert _painted([1], zoom=1, lens=lens) == "[[1]]\n"
    assert _painted(Block.text("drawn", Style()), lens=lens) == "drawn\n"
    assert asked == [("hi", 2), ([1], 1)]
    for charts in (chart_lens, shape_lens):
        assert "values" in _painted([1, 2, 3], lens=charts)


def test_what_a_lens_is_told_of_the_destination_is_so(monkeypatch):
    """Of the file, not of stdout; ``show()`` still reads stdout."""

    def lens(data, zoom, width):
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
            paint([1], lens=lens, file=out)
        ((can, icons),) = told
        ansi = kind == "terminal"
        assert can == Capabilities(
            color=ansi and not no_color, glyph=encoding == "utf-8", link=ansi
        )
        assert len(colours(out.getvalue())) == 2 * can.color
        assert ("https://x/1" in out.getvalue()) == can.link
        assert (icons is ASCII_ICONS) == (not can.glyph)
        assert current_capabilities() == Capabilities() and current_icons() is not ASCII_ICONS

        out = _to(kind)
        with pytest.warns(DeprecationWarning):
            show([1], lens=lens, file=out)
        assert ("\x1b[" in out.getvalue()) == (stdout == "terminal")


def test_show_warns_infers_and_ignores_format():
    def shown(*subject, **options):
        out = io.StringIO()
        with pytest.warns(DeprecationWarning, match="paint"):
            show(*subject, file=out, **options)
        return out.getvalue()

    assert shown() == "\n"
    assert "values" in shown([1, 2, 3])
    assert shown({"a": 1}, format="json") == shown({"a": 1}) != '{"a": 1}\n'
    assert shown(Level.HIGH) == "Level.HIGH\n"
