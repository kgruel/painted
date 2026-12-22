"""``-h`` and the parser agree: every flag a command takes, help lists."""

from __future__ import annotations

import itertools
import json

import pytest

from painted.cli import (
    AppCommand,
    CliRunner,
    Confirm,
    Danger,
    Select,
    Tag,
    app_parser,
    run_app,
    run_cli,
)
from painted.core.block import Block
from painted.core.cell import Style


def _renderer(data, fidelity, width):
    return Block.text(str(data), Style())


async def _stream():
    yield "x"


def _spellings(parser) -> set[str]:
    return {s for action in parser._actions for s in action.option_strings}


def _listed(node) -> set[str]:
    """Every flag spelled in a ``-h --json`` document."""
    if isinstance(node, dict):
        spelled = {s for s in node.get("term", "").split(", ") if s.startswith("-")}
        return spelled.union(*map(_listed, node.values()))
    return set().union(*map(_listed, node)) if isinstance(node, list) else set()


_OPTIONS = {
    "stream": {"fetch_stream": _stream},
    "budgets": {"budgets": True},
    "tags": {"tags": [Tag("raw", "50% of it", implied_at=2)]},
    "aliases": {"depth_aliases": {"brief": 0}},
    "prompts": {
        "prompts": [
            Confirm("force", "Force?"),
            Confirm("reseal", "Reseal?", danger=Danger.HARD, challenge="win-1"),
            Select("scope", "Which?", values=("a", "b")),
        ]
    },
    "args": {"add_args": lambda p: p.add_argument("--since", help="How far back")},
}


@pytest.mark.parametrize(
    "names",
    [c for n in range(len(_OPTIONS) + 1) for c in itertools.combinations(_OPTIONS, n)],
    ids="+".join,
)
def test_help_lists_exactly_the_flags_that_parse(names, capsys):
    options = {key: value for name in names for key, value in _OPTIONS[name].items()}
    runner = CliRunner(renderer=_renderer, fetch=lambda: "x", **options)
    assert runner.run(["-h", "--json"]) == 0
    listed = _listed(json.loads(capsys.readouterr().out))
    assert listed == _spellings(runner._get_parser())
    assert {"-i", "--interactive", "--static", "--no-input"} <= listed


def test_an_app_commands_help_lists_exactly_what_app_parser_holds(capsys):
    command = AppCommand(
        "log",
        "Show the log",
        lambda argv: 0,
        tags=[Tag("raw", "Raw")],
        prompts=[Confirm("force", "Force?")],
        add_args=lambda p: p.add_argument("--since", help="How far back"),
    )
    assert run_app(["log", "-h", "--json"], [command]) == 0
    listed = _listed(json.loads(capsys.readouterr().out))
    subparsers = app_parser([command])._subparsers
    assert subparsers is not None
    assert listed == _spellings(subparsers._group_actions[0].choices["log"])
    assert {"-i", "--static", "--no-input"} <= listed


def test_what_app_parser_leaves_out_is_what_an_app_command_cannot_say():
    shared = {**_OPTIONS["tags"], **_OPTIONS["prompts"], **_OPTIONS["args"]}
    subparsers = app_parser([AppCommand("log", "Log", lambda argv: 0, **shared)])._subparsers
    assert subparsers is not None
    held = _spellings(subparsers._group_actions[0].choices["log"])
    everything = {key: value for option in _OPTIONS.values() for key, value in option.items()}
    accepted = _spellings(
        CliRunner(renderer=_renderer, fetch=lambda: "x", **everything)._get_parser()
    )
    assert accepted - held == {"--live", "--brief", "--max-chars", "--max-lines"}
    assert held <= accepted


def _help(argv, capsys, **options):
    code = run_cli(argv, renderer=_renderer, fetch=lambda: "x", prog="tool", **options)
    return code, capsys.readouterr().out


@pytest.mark.parametrize("short, spelled_out", [("-vh", "-v"), ("-hvv", "-vv"), ("-qh", "-q")])
def test_h_in_a_cluster_is_help_at_the_clusters_depth(short, spelled_out, capsys):
    assert _help([short], capsys) == _help(["-h", spelled_out], capsys)


def test_h_clustered_with_the_apps_own_flag_is_help(capsys):
    args = {"add_args": lambda p: p.add_argument("-x", action="store_true", help="X")}
    assert _help(["-xh"], capsys, **args) == _help(["-h"], capsys, **args)


@pytest.mark.parametrize("abbreviated", ["--hel", "--he"])
def test_abbreviated_help_is_painteds(abbreviated, capsys):
    assert _help([abbreviated], capsys) == _help(["--help"], capsys)


def test_long_verbose_deepens_help_like_v(capsys):
    assert _help(["-h", "--verbose"], capsys) == _help(["-h", "-v"], capsys)


def test_h_after_a_double_dash_is_an_argument(capsys):
    seen = {}

    def fetch(ctx):
        seen["name"] = ctx.args.name
        return "ran"

    code = run_cli(
        ["--", "-h"], renderer=_renderer, fetch=fetch, add_args=lambda p: p.add_argument("name")
    )
    assert (code, seen) == (0, {"name": "-h"})


def test_a_clustered_h_is_help_for_the_whole_app(capsys):
    commands = [AppCommand("log", "Show the log", lambda argv: 0)]
    assert run_app(["-vh"], commands) == 0
    clustered = capsys.readouterr().out
    run_app(["-h", "-v"], commands)
    assert clustered == capsys.readouterr().out
