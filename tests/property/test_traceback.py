"""An exception as a tree of records, whatever its message, its chain and its locals."""

from __future__ import annotations

import linecache
import re
from traceback import TracebackException
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Zoom
from painted.core import display_width
from painted.views import render_traceback
from tests.helpers import assert_blocks_equal, row_text
from tests.property.strategies import text_st

CAUSE, CONTEXT = "The above exception was the direct cause", "During handling of the above"
zooms = st.sampled_from(Zoom)
widths = st.none() | st.integers(1, 100)


class Boom(Exception):
    """Named with its module by the standard library, and without it here."""


def raised(error: BaseException) -> BaseException:
    try:
        raise error
    except type(error) as caught:
        caught.__context__ = None
        return caught


@st.composite
def errors(draw: st.DrawFn) -> tuple[list[BaseException], BaseException]:
    """Raised exceptions with messages ``e0``, ``e1``, …, linked at random, and one of them."""
    kinds = draw(st.lists(st.sampled_from([ValueError, Boom, "group"]), min_size=1, max_size=5))
    made: list[BaseException] = []
    for i, kind in enumerate(kinds):
        if kind == "group" and made:
            members = draw(st.lists(st.sampled_from(made), min_size=1, max_size=2, unique=True))
            made.append(raised(ExceptionGroup(f"e{i}", members)))
        else:
            made.append(raised((ValueError if kind == "group" else kind)(f"e{i}")))
    for error in made:
        error.__cause__ = draw(st.none() | st.sampled_from(made))
        error.__context__ = draw(st.none() | st.sampled_from(made))
        error.__suppress_context__ = draw(st.booleans())
    return made, draw(st.sampled_from(made))


def said(error: BaseException, above: tuple[int, ...] = ()) -> list[str]:
    """The messages and links a full account holds. A loop ends where it closes."""
    if id(error) in above:
        return ["cycle"]
    above = *above, id(error)
    out = [re.match(r"e\d", str(error))[0]]
    if error.__cause__ is not None:
        out += ["cause", *said(error.__cause__, above)]
    elif error.__context__ is not None and not error.__suppress_context__:
        out += ["context", *said(error.__context__, above)]
    for member in getattr(error, "exceptions", ()):
        out += said(member, above)
    return out


def text(block: Block) -> str:
    return "\n".join(row_text(block, y).rstrip() for y in range(block.height))


@given(chain=errors(), zoom=st.sampled_from([Zoom.DETAILED, Zoom.FULL]))
def test_every_exception_in_the_chain_is_named_once_per_place(chain, zoom: Zoom) -> None:
    shown = text(render_traceback(chain[1], zoom, None, redact=lambda name: True))
    links = {CAUSE: "cause", CONTEXT: "context", "↻ <cycle>": "cycle"}
    found = re.findall(rf"(?:ValueError|Boom|ExceptionGroup): (e\d)|({'|'.join(links)})", shown)
    assert sorted(name or links[link] for name, link in found) == sorted(said(chain[1]))


@given(chain=errors(), zoom=zooms, width=widths)
def test_a_captured_exception_reads_as_the_live_one(chain, zoom: Zoom, width: int | None) -> None:
    live = render_traceback(chain[1], zoom, width)
    assert width is None or live.width == width
    assert zoom > Zoom.MINIMAL or live.height == 1
    links = [(e.__cause__, e.__context__, *getattr(e, "exceptions", ())) for e in chain[0]]
    ends = [id(chain[1]), *(id(end) for link in links for end in link if end)]
    if zoom < Zoom.FULL and len(ends) == len({*ends}):  # a capture keeps each exception once
        captured = render_traceback(TracebackException.from_exception(chain[1]), zoom, width)
        assert_blocks_equal(captured, live)


@given(message=text_st(max_size=40) | st.text(max_size=20), zoom=zooms, width=widths)
def test_any_message_renders_at_the_width_asked(message, zoom, width) -> None:
    captured = TracebackException.from_exception(raised(Boom(message)), capture_locals=True)
    for error in (raised(Boom(message)), captured):
        block = render_traceback(error, zoom, width)
        assert width is None or block.width == width


@given(chain=errors())
def test_each_zoom_shows_what_the_one_before_it_did(chain) -> None:
    shown = [text(render_traceback(chain[1], zoom, None, redact=lambda _: True)) for zoom in Zoom]
    names = [set(re.findall(r"\w+: e\d", rung)) for rung in shown]
    assert names[0] <= names[1] <= names[2] <= names[3]
    assert len(shown[2]) < len(shown[3])


def nested(depth: int) -> BaseException:
    def down(n: int) -> None:
        if not n:
            raise ValueError("deep")
        down(n - 1)

    try:
        down(depth)
    except ValueError as error:
        return error
    raise AssertionError


@given(depth=st.integers(0, 9), zoom=st.sampled_from([Zoom.SUMMARY, Zoom.DETAILED, Zoom.FULL]))
def test_folded_frames_are_counted(depth: int, zoom: Zoom) -> None:
    error = nested(depth)
    shown = text(render_traceback(error, zoom, None))
    assert len(re.findall(r"test_traceback\.py:\d+ in ", shown)) == depth + 2
    folded = text(render_traceback(error, zoom, None, suppress=["no such file", "test_traceback"]))
    assert re.findall(r"… (\d+) frames in test_traceback …", folded) == [str(depth + 2)]
    assert "in down" not in folded and "ValueError: deep" in folded


class Unprintable:
    def __repr__(self) -> str:
        raise RuntimeError("no repr")

    __str__ = __repr__


def failing(**values: Any) -> BaseException:
    names = ", ".join(values)
    scope: dict[str, Any] = {}
    exec(f"def fail({names}):\n    raise KeyError('gone')", scope)
    fail = scope["fail"]
    try:
        fail(**values)
    except KeyError as error:
        error.__traceback__ = error.__traceback__.tb_next
        return error
    raise AssertionError


secrets = st.sampled_from(["api_key", "PASSWORD", "access_token", "my_secret"])
plain = st.sampled_from(["count", "user", "path"])
locals_ = st.sets(secrets | plain, min_size=1).map(
    lambda names: {name: 10**8 + i for i, name in enumerate(names)}
)


@given(values=locals_, zoom=zooms, width=st.none() | st.integers(60, 100), captured=st.booleans())
def test_a_secret_is_never_shown_and_other_locals_are_at_the_last_zoom(
    values: dict[str, int], zoom: Zoom, width: int | None, captured: bool
) -> None:
    error: Any = failing(**values)
    if captured:
        error = TracebackException.from_exception(error, capture_locals=True)
    masked = text(render_traceback(error, zoom, width))
    everything = text(render_traceback(error, zoom, width, redact=None))
    for name, value in values.items():
        secret = re.search("key|password|token|secret", name, re.IGNORECASE)
        assert (str(value) in masked) == (zoom == Zoom.FULL and not secret)
        assert (f"{name} = {value}" in everything) == (zoom == Zoom.FULL)
    assert "redacted" not in everything


def test_a_local_that_cannot_be_printed_does_not_stop_the_rest() -> None:
    loop: list = []
    loop.append(loop)
    shown = text(render_traceback(failing(bad=Unprintable(), loop=loop, n=7), Zoom.FULL, 80))
    assert "bad = <unrepresentable>" in shown and "n = 7" in shown


@given(before=st.text("ab漢é\u0301", max_size=6), width=st.none() | st.just(60))
def test_the_caret_is_under_the_failing_code(before: str, width: int | None) -> None:
    source = f"text = '{before}'; 1 / 0"
    name = f"<{source}>"
    linecache.cache[name] = (len(source), None, [source + "\n"], name)
    try:
        exec(compile(source, name, "exec"))
    except ZeroDivisionError as error:
        rows = text(render_traceback(error, Zoom.DETAILED, width)).splitlines()
    caret = [row for row in rows if set(row) == {"│", " ", "^"}][-1]
    assert caret.index("^") == len("│   ") + display_width(f"text = '{before}'; ")
    assert caret.count("^") == len("1 / 0")


def test_a_syntax_error_is_headed_by_its_message() -> None:
    with pytest.raises(SyntaxError) as caught:
        compile("def broken(:", "<fixture>", "exec")
    for error in (caught.value, TracebackException.from_exception(caught.value)):
        assert text(render_traceback(error, Zoom.MINIMAL, None)).startswith("SyntaxError: invalid")
