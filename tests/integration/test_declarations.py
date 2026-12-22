"""A broken declaration raises as the command starts, before it fetches anything."""

from __future__ import annotations

import argparse
import functools
import itertools
from typing import Any

import pytest

from painted import Block, RefScheme, Style
from painted.cli import (
    MISSING,
    AppCommand,
    CliRunner,
    Confirm,
    Danger,
    Fidelity,
    Input,
    OutputMode,
    Select,
    Tag,
    add_cli_args,
    build_parser,
    detect_context,
    resolve_mode,
    run_cli,
)
from painted.core.errors import DeclarationError
from painted.vocabulary import Vocabulary

from tests.cli_run import run

NAMES = Vocabulary("names", values=("a", "b"), roles={"a": "accent", "b": "muted"})


def _never():
    raise AssertionError("fetched")


def _draw(data, fidelity, width):
    return Block.text(str(data), Style())


# Each way to declare a flag ``--{name}``.
CLAIMS: dict[str, Any] = {
    "tag": lambda name: {"tags": [Tag(name, "x")]},
    "alias": lambda name: {"depth_aliases": {name: 0}},
    "confirm": lambda name: {"prompts": [Confirm(name, "x")]},
    "hard confirm": lambda name: {
        "prompts": [Confirm(name, "x", danger=Danger.HARD, challenge="x")]
    },
    "select": lambda name: {"prompts": [Select(name, "x", values=("a", "b"))]},
    "input": lambda name: {"prompts": [Input(name, "x")]},
    "add_args": lambda name: {"add_args": lambda p: p.add_argument("--other", dest=name)},
}


@pytest.mark.parametrize("argv", [[], ["-h"]], ids=["run", "help"])
def test_two_declarations_cannot_claim_one_name(argv):
    def merged(first, second):
        both = dict(first)
        for key, value in second.items():
            both[key] = first[key] + value if key in ("tags", "prompts") and key in first else value
        return both

    for one, two in itertools.combinations_with_replacement(CLAIMS, 2):
        if one == two and one in ("alias", "add_args"):
            continue  # a dict and a callback: neither can be given twice
        declared = merged(CLAIMS[one]("scope"), CLAIMS[two]("scope"))
        with pytest.raises(DeclarationError, match="collides"):
            run_cli(argv, renderer=_draw, fetch=_never, **declared)
        with pytest.raises(DeclarationError, match="collides"):
            _command(**declared)


def _command(depth_aliases=None, add_args=None, **declared):
    """An ``AppCommand`` can't see an alias or run ``add_args`` as it is made."""
    if depth_aliases or add_args:
        raise DeclarationError("collides, but not for AppCommand to know")
    AppCommand("go", "Go", lambda argv: 0, **declared)


def test_a_prompt_cannot_generate_one_of_the_frameworks_flags():
    spelled = {
        option.removeprefix("--").removeprefix("no-")
        for action in build_parser(budgets=True)._actions
        for option in action.option_strings
        if option.startswith("--")
    }
    assert {"input", "json", "max-lines", "help"} <= spelled
    for name in spelled:
        with pytest.raises(DeclarationError, match="collides"):
            run_cli([], renderer=_draw, fetch=_never, prompts=[Confirm(name, "x")])


@pytest.mark.parametrize("name", ["Raw", "show_refs", "-refs", "refs-", "a b", "", "refs\n"])
@pytest.mark.parametrize("kind", ["tag", "alias", "confirm", "select", "input"])
def test_a_name_is_lowercase_words_joined_by_dashes(kind, name):
    with pytest.raises(DeclarationError, match="kebab-case"):
        run_cli([], renderer=_draw, fetch=_never, **CLAIMS[kind](name))


def _scheme(name="fact"):
    return RefScheme(name, str)


BROKEN = {
    "no fetch": ("fetch", {"fetch": None}),
    "render and renderer": ("not both", {"render": _draw}),
    "render and height_renderer": (
        "not both",
        {"render": _draw, "renderer": None, "height_renderer": _draw},
    ),
    "renderer and height_renderer": ("not both", {"height_renderer": _draw}),
    "tags nobody draws": ("tags= requires", {"renderer": None, "tags": [Tag("raw", "x")]}),
    "an unknown live_delivery": ("live_delivery", {"live_delivery": "surfce"}),
    "AUTO that resolves to AUTO": ("default_mode", {"default_mode": OutputMode.AUTO}),
    "an alias below zero": ("non-negative", {"depth_aliases": {"silent": -1}}),
    "schemes that share a name": ("declared twice", {"ref_schemes": [_scheme(), _scheme()]}),
    "a scheme that isn't one": ("not a RefScheme", {"ref_schemes": ["fact"]}),
    "schemes in no order": ("Sequence", {"ref_schemes": {_scheme()}}),
}


@pytest.mark.parametrize("fault", BROKEN)
def test_what_painted_cannot_honour_raises(fault):
    message, declared = BROKEN[fault]
    with pytest.raises(DeclarationError, match=message):
        run_cli([], **{"renderer": _draw, "fetch": _never, **declared})


HARD = {"danger": Danger.HARD}
SOFT = {"danger": Danger.SOFT}
AB = {"values": ("a", "b")}

# docs/PROMPTS_DESIGN.md: section 6 for the domains, section 9 for the dangers.
BROKEN_PROMPTS = [
    ("domain", Confirm, {"default": None}),
    ("domain", Confirm, {"default": "yes"}),
    ("domain", Select, {**AB, "default": "z"}),
    ("domain", Input, {"parse": int, "default": "bad"}),
    ("domain", Input, {"default": 7}),
    ("forbids default", Confirm, {**SOFT, "default": True}),
    ("forbids default", Confirm, {**HARD, "challenge": "x", "default": False}),
    ("forbids default", Select, {**AB, **SOFT, "default": "a"}),
    ("forbids default", Input, {**SOFT, "default": "a"}),
    ("requires challenge", Confirm, HARD),
    ("non-empty token", Confirm, {**HARD, "challenge": ""}),
    ("non-empty token", Confirm, {**HARD, "challenge": " \t"}),
    ("on the screen", Confirm, {**HARD, "challenge": "👍🏽"}),
    ("on the screen", Confirm, {**HARD, "challenge": "e\u0301"}),
    ("only meaningful", Confirm, {"challenge": "x"}),
    ("only meaningful", Confirm, {**SOFT, "challenge": "x"}),
    ("Confirm-only", Select, {**AB, **HARD}),
    ("Confirm-only", Input, HARD),
    ("neither", Select, {}),
    ("both", Select, {**AB, "vocabulary": NAMES}),
    ("no values", Select, {"values": ()}),
    ("duplicate", Select, {"values": ("a", "a")}),
    ("non-empty strings", Select, {"values": ("a", "")}),
    ("non-empty strings", Select, {"values": (1, 2)}),
]


@pytest.mark.parametrize("message, shape, declared", BROKEN_PROMPTS)
def test_a_prompt_that_could_not_be_answered_honestly_raises(message, shape, declared):
    with pytest.raises(DeclarationError, match=message):
        shape("name", "Question?", **declared)


def test_dangers_are_ordered_and_only_against_each_other():
    assert sorted([Danger.HARD, Danger.NONE, Danger.SOFT]) == [
        Danger.NONE,
        Danger.SOFT,
        Danger.HARD,
    ]
    with pytest.raises(TypeError):
        Danger.SOFT < 1  # noqa: B015


async def _stream():
    yield "data"


async def _stream_with_context(ctx):
    yield ctx.args.name


@pytest.mark.parametrize(
    "fetch, want",
    [
        (lambda: "data", "data"),
        (lambda ctx: ctx.args.name, "data"),
        (lambda *args: args[0].args.name, "data"),
        (functools.partial(lambda name, ctx: ctx.args.name, "x"), "data"),
        (str, ""),  # it has no signature to read
    ],
)
def test_a_fetch_is_given_the_context_if_it_takes_one(fetch, want):
    for argv in ([], ["--json"]):
        ran = run(
            [*argv, "data"],
            renderer=_draw,
            fetch=fetch,
            add_args=lambda p: p.add_argument("name"),
        )
        assert (ran.code, ran.out.strip().strip('"')) == (0, want)


@pytest.mark.parametrize("stream", [_stream, _stream_with_context])
def test_a_stream_is_too(stream):
    ran = run(
        ["--live", "data"],
        renderer=_draw,
        fetch=_never,
        fetch_stream=stream,
        add_args=lambda p: p.add_argument("name"),
    )
    assert (ran.code, ran.out) == (0, "data\n")


def test_the_apps_arguments_are_read_only_and_never_made_up():
    seen = []
    run(
        ["7"],
        renderer=_draw,
        fetch=lambda ctx: seen.append(ctx.args),
        add_args=lambda p: p.add_argument("count", type=int),
    )
    (args,) = seen
    assert (args.count, args["count"], args.get("count"), len(args)) == (7, 7, 7, 1)
    assert "quiet" not in args and args.get("quiet", "none") == "none"
    assert "count" in repr(args)
    with pytest.raises(AttributeError):
        args.quiet
    with pytest.raises(AttributeError):
        args.count = 8


@pytest.mark.parametrize(
    "argv",
    [["-q", "-v"], ["-q", "--brief"], ["--brief", "--full"], ["--full", "-v"], ["--static", "-i"]]
    + [["--max-lines", "3"], ["--nope"], ["--json", "extra"]],
    ids=" ".join,
)
def test_flags_that_contradict_or_were_not_declared_are_refused(argv):
    ran = run(argv, renderer=_draw, fetch=_never, depth_aliases={"brief": 0, "full": 3})
    assert (ran.code, ran.out) == (2, "")
    assert "error:" in ran.err


def test_a_runner_parses_each_command_line_afresh():
    shown = []
    runner = CliRunner(
        renderer=lambda data, fidelity, width: shown.append(fidelity.visible) or _draw(1, 2, 3),
        fetch=lambda: 1,
        tags=[Tag("raw", "x")],
    )
    for argv in (["--raw"], [], ["--raw"]):
        assert run(argv, main=runner.run).code == 0
    assert shown == [{"raw"}, set(), {"raw"}]


def test_a_parser_offers_the_modes_the_app_has():
    """``--static`` is the way out of the other two."""
    live, interactive = OutputMode.LIVE, OutputMode.INTERACTIVE
    for modes in ({OutputMode.STATIC}, {live}, {interactive}, {live, interactive}, None):
        parser = argparse.ArgumentParser()
        add_cli_args(parser, modes=modes)
        has = {live, interactive} if modes is None else modes
        flags = {
            flag for flag in ("--live", "--interactive", "--static") if flag in parser.format_help()
        }
        want = {live: {"--live"}, interactive: {"--interactive"}, OutputMode.STATIC: set()}
        assert flags == set().union(*(want[mode] for mode in has)) | (
            {"--static"} if has & {live, interactive} else set()
        )


def test_an_app_can_work_out_its_context_by_itself():
    plain = detect_context(Fidelity(), OutputMode.AUTO, force_plain=True)
    assert (plain.mode, plain.plain_requested, plain.use_ansi) == (OutputMode.STATIC, True, False)
    assert resolve_mode(OutputMode.AUTO, is_tty=False, is_pipe=False) is OutputMode.STATIC
    assert not MISSING and repr(MISSING) == "MISSING"
