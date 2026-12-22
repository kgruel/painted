"""How a ``run_cli`` command ends, and what it hands its renderer, on every route."""

from __future__ import annotations

import asyncio
import itertools
import os
import re
import shutil
import signal
from collections.abc import Callable
from typing import Any
from unittest import mock

import pytest

from painted import ASCII_ICONS, Block, Capabilities, HostQuitEvent, RefScheme, Style, use_refs
from painted import current_capabilities, current_icons, current_ref_schemes
from painted.cli import CliRunner, Confirm, OutputMode, run_cli

from tests.cli_run import INTERRUPTED, Result, colours, run, text

# Each way a command reaches the person: argv, its stdout, and what it declares.
ROUTES: dict[str, tuple[list[str], str, dict[str, Any]]] = {
    "pipe": ([], "pipe", {}),
    "terminal": (["--static"], "terminal", {}),
    "live": ([], "terminal", {}),
    "plain": (["--plain"], "terminal", {}),
    "json": (["--json"], "terminal", {}),
    "stream, pipe": (["--live"], "pipe", {"fetch_stream": ...}),
    "stream, plain": (["--live", "--plain"], "terminal", {"fetch_stream": ...}),
    "stream, in place": ([], "terminal", {"fetch_stream": ...}),
    "stream, surface": ([], "terminal", {"fetch_stream": ..., "live_delivery": "surface"}),
    "host": (["-i"], "terminal", {}),
}
LOUD = Style(fg="red", bg="blue", bold=True)


def go(
    route: str,
    fetch: Callable[[Any, int], object] = lambda ctx, n: f"state-{n}",
    argv: tuple[str, ...] = (),
    states: int = 2,
    **options: Any,
) -> Result:
    """Run on ``route``. ``fetch(ctx, n)`` makes the stream's n-th state, or the only one.
    The live screen may skip a state, so its stream waits until each one is drawn."""
    route_argv, stdout, declared = ROUTES[route]
    drawn = 0

    async def stream(ctx):
        for n in range(states):
            before = drawn
            yield fetch(ctx, n)
            while route == "stream, surface" and drawn == before:
                await asyncio.sleep(0.001)

    def counted(renderer):
        def draw(*args, **offered):
            nonlocal drawn
            drawn += 1
            return renderer(*args, **offered)

        return draw

    if "fetch_stream" in declared:
        declared = {**declared, "fetch_stream": stream}
    if "render" not in options and "height_renderer" not in options:
        options.setdefault("renderer", lambda data, fidelity, width: Block.text(str(data), LOUD))
    for form in {"render", "renderer", "height_renderer"} & options.keys():
        options[form] = counted(options[form])
    options = {"stdout": stdout, "stderr": "terminal", "stdin": "terminal", "typed": "q", **options}
    return run(
        [*route_argv, *argv], fetch=lambda ctx: fetch(ctx, states - 1), **declared, **options
    )


def _fail(message: str) -> Callable[..., Any]:
    def fail(*args: object) -> Any:
        raise OSError(message)

    return fail


def _ask(ctx, *_):
    ctx.ask("wipe")


def _late(fetch: Callable[..., Any]) -> Callable[..., Any]:
    """The first state of a stream is good."""
    return lambda ctx, n: "good" if n == 0 else fetch(ctx, n)


def _ask_to_draw(ctx, data):
    ctx.ask("wipe")


WIPE = {"prompts": [Confirm("wipe", "Wipe?")]}

# code, what the person is told, and how to make it end so
ENDINGS: dict[str, tuple[int, str, dict[str, Any]]] = {
    "it works": (0, "", {}),
    "the fetch fails": (1, "no disk", {"fetch": _late(_fail("no disk"))}),
    "the renderer fails": (2, "OSError: bad pen", {"renderer": _fail("bad pen")}),
    "the ref schemes fail": (2, "OSError: no map", {"ref_schemes": _fail("no map")}),
    "the ref schemes are wrong": (2, "not a RefScheme", {"ref_schemes": lambda state: [1]}),
    "the ref schemes have no order": (2, "a Sequence", {"ref_schemes": lambda state: {1}}),
    "a prompt refuses": (1, "--wipe", {"fetch": _late(_ask), "argv": ("--no-input",), **WIPE}),
    "a prompt is aborted": (
        INTERRUPTED,
        "Wipe?",
        {"fetch": _late(_ask), "typed": "\x04", "at": "Wipe?", **WIPE},
    ),
    "the renderer's prompt refuses": (
        1,
        "--wipe",
        {"render": _ask_to_draw, "argv": ("--no-input",), **WIPE},
    ),
    "the renderer's prompt is aborted": (
        INTERRUPTED,
        "Wipe?",
        {"render": _ask_to_draw, "typed": "\x04", "at": "Wipe?", **WIPE},
    ),
}


@pytest.mark.filterwarnings("ignore:render=:DeprecationWarning")
@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("ending", ENDINGS)
def test_how_it_ends(ending, route, caplog):
    code, told, how = ENDINGS[ending]
    if route == "json" and ("renderer" in ending or "ref schemes" in ending):
        code, told = 0, ""  # nothing is rendered
    ran = go(route, to_the_last=True, **how)
    left = text(ran.out.rpartition("\x1b[?1049l")[2])  # on the normal screen
    if route == "host" and not code:
        left = text(ran.out)
    assert ran.code == code
    if not code:
        assert "state-1" in left and ran.err == ""
    elif route == "stream, in place" and "prompt" not in ending:
        assert told in left and ran.err == ""  # the error is the last frame
    else:
        assert told in text(ran.err) and told not in left
    assert "Traceback" not in ran.err and not caplog.records


@pytest.mark.parametrize("route", ROUTES)
def test_no_color_is_decided_once(route):
    """Colour reaches a terminal unless NO_COLOR was set as the run began, whatever the
    app does to the variable since."""

    def flip():
        os.environ["NO_COLOR"] = "" if no_color == "1" else "1"

    def fetch(ctx, n):
        if flips:
            flip()
        ctx.ask("scope")
        return how.get("fetch", lambda ctx, n: n)(ctx, n)

    def renderer(data, fidelity, width):
        if flips:
            flip()
        return Block.text(str(data), LOUD)

    argv, stdout, _ = ROUTES[route]
    for ending, stderr, no_color, flips in itertools.product(
        ("it works", "the fetch fails", "a prompt refuses"),
        ("terminal", "pipe"),
        ("", "1", None),
        (False, True),
    ):
        _, _, how = ENDINGS[ending]
        ran = go(
            route,
            fetch,
            argv=("--no-input",),
            renderer=renderer,
            stderr=stderr,
            env={} if no_color is None else {"NO_COLOR": no_color},
            prompts=[Confirm("wipe", "Wipe?"), Confirm("scope", "Scope?", default=True)],
        )
        case = (ending, stderr, no_color, flips)
        assert ran.code == ENDINGS[ending][0], case
        allowed = no_color != "1" and "--plain" not in argv
        drawn = route != "json" and (ending == "it works" or route == "stream, in place")
        told = [line for line in ran.err.splitlines() if route != "json" or line[0] != "{"]
        assert {bool(colours(line)) for line in told} == {allowed and stderr == "terminal"}, case
        if drawn:
            assert len(colours(ran.out)) == 2 * (allowed and stdout == "terminal"), case
            assert ("\x1b[1" in ran.out) == ("--plain" not in argv and stdout == "terminal"), case


@pytest.mark.parametrize("encoding", ["utf-8", "latin-1", "ascii", None])
@pytest.mark.parametrize("route", ROUTES)
def test_what_the_renderer_is_told_of_the_output_is_so(route, encoding):
    told = []

    def renderer(data, fidelity, width):
        told.append((current_capabilities(), current_icons()))
        return Block.text("link", LOUD, ref="fact:1")

    for env in ({}, {"NO_COLOR": "1"}):
        with use_refs(RefScheme("fact", lambda v: f"https://x/{v}")):
            ran = go(route, renderer=renderer, encoding=encoding, env=env)
        for can, icons in told:
            assert can.color == bool(colours(ran.out))
            assert can.link == ("\x1b]8;;https://x/1" in ran.out)
            assert can.glyph == (encoding == "utf-8")
            assert (icons is ASCII_ICONS) == (not can.glyph)
        assert bool(told) == (route != "json")
        assert current_capabilities() == Capabilities() and current_icons() is not ASCII_ICONS
        told.clear()


@pytest.mark.parametrize("route", ROUTES)
def test_each_frame_is_offered_the_terminal_as_it_is_now(route):
    def fetch(ctx, n):
        os.environ["COLUMNS"] = str(50 + n)
        signal.raise_signal(signal.SIGWINCH)
        return 50 + n

    offers = []

    def renderer(data, fidelity, width, *, height):
        offers.append((data, width, height))
        return Block.text("\n".join("x" * (height or 3)), LOUD)

    ran = go(route, fetch, states=3, height_renderer=renderer)
    assert ran.code == 0
    if route == "host":
        assert set(offers) == {(52, 52, 24)}
    elif ROUTES[route][1] == "pipe":
        assert offers and all(offer[1:] == (None, None) for offer in offers)
    elif not route.startswith("stream"):
        assert offers == ([] if route == "json" else [(52, 80, None)])
    else:
        assert offers and all(width == columns for columns, width, _ in offers)
        assert {height for *_, height in offers} == {None}


def test_a_renderer_that_ignores_the_height_it_is_offered_has_failed():
    ran = go("host", height_renderer=lambda *_, height: Block.empty(9, height - 1))
    assert (ran.code, "exactly H rows" in " ".join(text(ran.err).split())) == (2, True)


def _link(data, fidelity, width):
    return Block.text(str(data), LOUD, ref="fact:1")


@pytest.mark.parametrize("route", ROUTES)
def test_links_follow_the_commands_own_schemes(route):
    """``ref_schemes`` stands in for the ambient ones, and a callable is asked once for
    each state, in order."""
    asked = []

    def by_state(state):
        asked.append(state)
        return [RefScheme("fact", lambda v: f"https://{state}/{v}")]

    schemes = [RefScheme("fact", lambda v: f"https://own/{v}")]
    with use_refs(RefScheme("fact", lambda v: f"https://ambient/{v}")):
        outs = {
            "ambient": go(route, renderer=_link).out,
            "own": go(route, renderer=_link, ref_schemes=schemes).out,
            "none": go(route, renderer=_link, ref_schemes=[]).out,
            "state-1": go(route, renderer=_link, ref_schemes=by_state).out,
        }
        assert set(current_ref_schemes()) == {"fact"}
    linked = ROUTES[route][1] == "terminal" and not {"--plain", "--json"} & set(ROUTES[route][0])
    for host, out in outs.items():
        links = set(re.findall(r"https://([\w-]+)/1", out))
        assert links - {"state-0"} == ({host} if linked and host != "none" else set())
    if route == "json":
        assert asked == []
    else:
        assert asked == (["state-0", "state-1"] if "stream" in route else ["state-1"])


def test_schemes_given_as_a_list_are_the_ones_it_held_then():
    schemes = [RefScheme("fact", lambda v: f"https://own/{v}")]
    runner = CliRunner(renderer=_link, fetch=lambda: 1, ref_schemes=schemes)
    schemes.append(schemes[0])
    ran = run([], main=runner.run, stdout="terminal")
    assert (ran.code, "https://own/1" in ran.out) == (0, True)


@pytest.mark.parametrize("answer, code", [(None, 0), (0, 0), (42, 42), ("text", 0)])
def test_an_apps_own_handler_takes_the_mode_over(answer, code):
    """painted renders nothing there, so it narrows nothing and fetches nothing."""
    seen = []

    def handler(ctx):
        seen.append((ctx.mode, current_capabilities(), set(current_ref_schemes())))
        return answer

    for stdin, schemes in itertools.product(("terminal", "pipe"), ([], _fail("asked"))):
        ran = go(
            "host",
            _fail("fetched"),
            handlers={OutputMode.INTERACTIVE: handler},
            ref_schemes=[RefScheme("own", str)] if schemes == [] else schemes,
            stdin=stdin,
            encoding="ascii",
            typed="",
        )
        assert (ran.code, ran.out, ran.err) == (code, "", "")
        own = {"own"} if schemes == [] else set()
        assert seen.pop() == (OutputMode.INTERACTIVE, Capabilities(), own)


@pytest.mark.parametrize("route", ROUTES)
def test_the_app_hears_of_the_viewport_only_where_painted_has_one(route):

    def draw(data, fidelity, width, *, height=None):
        return Block.text("\n".join("x" * (height or 40)), LOUD)

    for renderer in ("renderer", "height_renderer"):
        events: list[object] = []
        assert go(route, on_host_event=events.append, **{renderer: draw}).code == 0
        if route == "host" and renderer == "renderer":
            assert isinstance(events[-1], HostQuitEvent)
        elif route != "stream, surface":
            assert events == []


def test_the_size_offered_is_the_environments_if_it_gives_a_whole_one():
    """Each run reads it again: neither variable may be remembered without the other."""
    seen = []

    def fetch(ctx):
        seen.append((ctx.width, ctx.height))

    sizes = [None, "", "x", "0", "-3", "50", "90"]
    for columns, lines in itertools.product(sizes, sizes):

        def main(argv, **declared):
            for name, value in (("COLUMNS", columns), ("LINES", lines)):
                os.environ.pop(name) if value is None else os.environ.update({name: value})
            with mock.patch.object(
                shutil, "get_terminal_size", lambda *_: os.terminal_size((70, 20))
            ):
                return run_cli(argv, **declared)

        run([], main=main, fetch=fetch, renderer=_link, stdout="terminal")
        whole = {columns, lines} <= {"50", "90"}
        assert seen.pop() == ((int(columns), int(lines)) if whole else (70, 20)), (columns, lines)
