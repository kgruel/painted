"""A stream that has the screen: what its keys do, and what it owes the app."""

from __future__ import annotations

import asyncio
import os
import signal
from collections import Counter

import pytest

from painted import Block, HostHitEvent, HostQuitEvent, HostViewportEvent, Style, join_vertical

from tests.cli_run import press, run, text
from tests.vt import Terminal

SCREEN = {"stdin": "terminal", "stdout": "terminal", "live_delivery": "surface"}


def _never():
    raise AssertionError("fetched")


def _draw(data, fidelity, width):
    return Block.text(str(data), Style())


def _go(stream, renderer=_draw, **options):
    options = {**SCREEN, **options}
    return run(["--live"], fetch=_never, fetch_stream=stream, renderer=renderer, **options)


def _parts(out: str) -> tuple[str, str]:
    """What was on the alt screen, and what stays on the normal one."""
    screen, _, left = out.rpartition("\x1b[?1049l")
    return text(screen), text(left)


def _left(out: str, rows: int = 24) -> list[str]:
    """What the person can read once the command has ended, scrolled away or not."""
    terminal = Terminal(80, rows)
    terminal.feed(out.rpartition("\x1b[?1049l")[2])
    lines = [line.rstrip() for line in [*terminal.scrollback, *terminal.screen]]
    while lines and not lines[-1]:
        lines.pop()
    return lines


async def _until(done, polls=200) -> None:
    for _ in range(polls):
        if done():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("it never came")


@pytest.mark.parametrize(
    "ending, delivery", [("q", "surface"), ("Ctrl-C", "surface"), ("Ctrl-C", "inplace")]
)
def test_stopping_a_stream_leaves_its_last_state(ending, delivery):
    class Endless:
        """Not an async generator, which asyncio would close by itself."""

        n = 0
        closed = False

        def __aiter__(self):
            return self

        async def __anext__(self):
            await asyncio.sleep(0.001)
            self.n += 1
            if self.n == 3:
                press("q") if ending == "q" else signal.raise_signal(signal.SIGINT)
            return f"state-{self.n}"

        async def aclose(self):
            self.closed = True

    stream = Endless()
    ran = _go(lambda: stream, live_delivery=delivery)
    assert _left(ran.out) == [f"state-{stream.n}"]
    assert stream.closed or delivery == "inplace"


def test_space_stops_the_stream_until_space_again():
    pulled = [0]
    paused_at = []

    async def go_on_once_it_stops():
        still = 0
        while still < 5:
            before = pulled[0]
            await asyncio.sleep(0.02)
            still = still + 1 if pulled[0] == before else 0
        paused_at.append(pulled[0])
        press(" ")

    async def stream():
        waiting = asyncio.create_task(go_on_once_it_stops())
        while not waiting.done() and pulled[0] < 1000:
            pulled[0] += 1
            if pulled[0] == 3:
                press(" ")
            yield pulled[0]
            await asyncio.sleep(0.001)

    assert _go(stream).code == 0
    assert paused_at and pulled[0] < 1000


@pytest.mark.parametrize("resized", [(100, 24), (80, 10)], ids=["wider", "shorter"])
@pytest.mark.parametrize("pending", [True, False])
def test_a_state_is_drawn_once_at_each_width(resized, pending):
    """Even one that arrives as the terminal changes size."""
    drawn = Counter()

    def renderer(data, fidelity, width):
        drawn[data, width] += 1
        return Block.text(str(data), Style())

    async def stream():
        yield 0
        await _until(lambda: drawn)
        if not pending:
            yield 1
            await _until(lambda: (1, 80) in drawn)
        os.environ["COLUMNS"], os.environ["LINES"] = map(str, resized)
        signal.raise_signal(signal.SIGWINCH)
        if pending:
            yield 1
        await _until(lambda: (1, resized[0]) in drawn)
        await asyncio.sleep(0.05)
        yield 2

    assert _go(stream, renderer).code == 0
    del drawn[2, resized[0]]  # and again as it is left on the normal screen
    states = {(0, 80), (1, resized[0])} | (set() if pending else {(1, 80)})
    assert drawn == dict.fromkeys(states, 1)


@pytest.mark.parametrize("resized", [True, False], ids=["a resize", "the last frame"])
def test_a_renderer_may_fail_long_after_its_first_frame(resized):
    drawn = 0

    def renderer(data, fidelity, width):
        nonlocal drawn
        drawn += 1
        if drawn == 2:
            raise OSError("bad pen")
        return _draw(data, fidelity, width)

    async def stream():
        yield 0
        await _until(lambda: drawn)
        if resized:
            os.environ["COLUMNS"] = "60"
            signal.raise_signal(signal.SIGWINCH)
            await asyncio.sleep(60)

    ran = _go(stream, renderer)
    assert (ran.code, text(ran.err)) == (2, "OSError: bad pen\n")


@pytest.mark.parametrize("states, left", [([], ""), ([None], "None\n"), (["a", None], "None\n")])
def test_nothing_is_not_the_same_as_none(states, left):
    async def stream():
        for state in states:
            yield state

    assert _parts(_go(stream).out)[1] == left


@pytest.mark.parametrize("delivery", ["surface", "inplace"])
@pytest.mark.parametrize("height", [1, 9, 10, 30])
def test_the_meter_is_on_the_screen_however_tall_the_frame(delivery, height):
    drawn = []

    def renderer(data, fidelity, width):
        drawn.append(data)
        return Block.text("\n".join([str(data).ljust(70, ".")] * height), Style())

    async def stream():
        for n in range(5):
            yield n
            await _until(lambda: n in drawn)
            await asyncio.sleep(0.02)

    env = {"LINES": "10"}
    metered = _go(stream, renderer, live_delivery=delivery, live_meter=True, env=env)
    screen, _ = _parts(metered.out)
    left = _left(metered.out, 10)[-1]
    assert ("budget" in screen) == (delivery == "surface")
    assert "budget" in left
    assert "budget" not in text(_go(stream, renderer, live_delivery=delivery, env=env).out)


@pytest.mark.parametrize("route", ["stream", "host"])
def test_the_app_hears_where_the_person_went(route):
    heard = []
    rows = [Block.text(f"row {n} ", Style(), ref=f"row:{n}") for n in range(50)]

    def renderer(data, fidelity, width):
        return join_vertical(*rows)

    async def stream():
        yield 1
        await asyncio.sleep(60)

    click, wheel, home, end = "\x1b[<0;2;2M", "\x1b[<65;1;1M", "\x1b[H", "\x1b[F"
    click = "\x1b[<0;2;99M" + click  # the first is below the screen
    there = [("row 30", home), ("row 5 ", click + wheel + "q")]  # a stream opens at its end
    if route == "host":
        there = [("row 5 ", end), ("row 49", click + wheel + "q")]
    options = {"on_host_event": heard.append, "typed": there}
    if route == "stream":
        ran = _go(stream, renderer, **options)
    else:
        ran = run(["-i"], fetch=lambda: 1, renderer=renderer, **{**SCREEN, **options})
    assert ran.code == 0
    outside, hit = [event for event in heard if isinstance(event, HostHitEvent)]
    assert outside.hit.ref is None
    moves = [event for event in heard if isinstance(event, HostViewportEvent)]
    assert moves and isinstance(heard[-1], HostQuitEvent)
    assert hit.hit.ref == f"row:{hit.hit.content_xy[1]}"


@pytest.mark.parametrize("delivery", ["surface", "inplace"])
def test_what_is_left_is_what_a_static_run_prints(delivery):
    """Whole, even when it is taller than the terminal and could only be shown in part."""
    for height in range(1, 14):

        def renderer(data, fidelity, width):
            return Block.text("\n".join(f"{data} {row}" for row in range(height)), Style())

        async def stream():
            yield "one"
            yield "two"

        ran = _go(stream, renderer, live_delivery=delivery, env={"LINES": "8"})
        printed = run([], fetch=lambda: "two", renderer=renderer)
        assert _left(ran.out, 8) == printed.out.splitlines()


@pytest.mark.parametrize("argv", [["-i"], ["--live"]])
def test_a_fault_in_the_apps_own_listener_is_never_lost(argv):
    def broken(event):
        raise RuntimeError("mine")

    async def stream():
        yield "x"
        await asyncio.sleep(60)

    streamed = {"fetch_stream": stream} if argv == ["--live"] else {}
    options = {"typed": "q", "on_host_event": broken, **SCREEN, **streamed}
    try:
        ran = run(argv, fetch=lambda: "x", renderer=_draw, **options)
    except RuntimeError as exc:
        assert str(exc) == "mine"
    else:
        assert (ran.code, ran.err) == (1, "mine\n")


@pytest.mark.parametrize("delivery", ["surface", "inplace"])
def test_a_stream_that_cannot_be_opened_is_an_error_and_not_a_blank_screen(delivery):
    def stream():
        raise ValueError("boom")

    result = _go(stream, live_delivery=delivery)
    assert result.code == 1 and "boom" in (result.err or result.out)
