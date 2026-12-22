"""``app_parser`` and ``build_parser``, completed by the real argcomplete.

Shell completion is argcomplete's job. What painted owes it is a parser that holds
every declaration, so these tests press TAB on one and read what comes back.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from painted.cli import AppCommand, Confirm, Input, Tag, app_parser
from painted.cli.app_runner import AppRunner

_APP = """
import io, json, os, sys
import argcomplete
from painted.cli import AppCommand, Confirm, Danger, Input, Select, Tag, app_parser, build_parser

def host_args(p):
    p.add_argument("host", help="Which host").completer = lambda prefix, parsed_args, **_: {
        "web-1": "the web box", f"since-{parsed_args.since}": "sees earlier flags"}
    p.add_argument("--since", choices=["1h", "1d"], help="How far back (default: %(default)s)")

NOOP = lambda argv: 0
APP = app_parser([
    AppCommand("status", "Show 100% of it", NOOP, add_args=host_args, tags=[Tag("raw", "50% of disk")]),
    AppCommand("deploy", "Deploy", NOOP, aliases=("ship",), prompts=[
        Confirm("force", "Force?"),
        Confirm("reseal", "Reseal?", danger=Danger.HARD, challenge="win-1"),
        Select("scope", "Which?", values=("local", "all")),
        Input("reason", "Why?", completer=lambda **_: ["typo", "late"]),
    ]),
], prog="app")
ONE = build_parser(add_args=host_args, prog="one")

class Done(BaseException): pass
def stop(code): raise Done

def tab(line):
    os.environ.update(COMP_LINE=line, COMP_POINT=str(len(line)), COMP_TYPE="9", _ARGCOMPLETE="1",
        _ARGCOMPLETE_SHELL="zsh", _ARGCOMPLETE_IFS="\\n", _ARGCOMPLETE_SUPPRESS_SPACE="1",
        _ARGCOMPLETE_COMP_WORDBREAKS=" ")
    out = io.StringIO()
    try: argcomplete.autocomplete(ONE if line.startswith("one") else APP, exit_method=stop, output_stream=out)
    except Done: pass
    return dict(l.partition(":")[::2] for l in out.getvalue().split("\\n") if l)

result = {line: tab(line) for line in json.loads(sys.argv[1])}
print(json.dumps([result, sorted(m for m in sys.modules if m.startswith("painted."))]))
"""

_LINES = [
    "app ",
    "app status ",
    "app status --",
    "app status -v --",
    "app status --since ",
    "app status --since 1d ",
    "app ship --",
    "app deploy --scope ",
    "app deploy --reason ",
    "app deploy --reseal ",
    "one --",
]


@pytest.fixture(scope="module")
def pressed() -> tuple[dict[str, dict[str, str]], list[str]]:
    out = subprocess.run(
        [sys.executable, "-c", _APP, json.dumps(_LINES)], capture_output=True, text=True, check=True
    )
    tabs, modules = json.loads(out.stdout)
    return tabs, modules


@pytest.fixture(scope="module")
def tabs(pressed) -> dict[str, dict[str, str]]:
    return pressed[0]


def test_commands_and_aliases_with_their_descriptions(tabs):
    assert tabs["app "] == {"status": "Show 100% of it", "deploy": "Deploy", "ship": "Deploy"}


def test_a_command_offers_its_own_flags_and_the_frameworks(tabs):
    flags = tabs["app status --"]
    assert flags["--raw"] == "50% of disk"
    assert flags["--since"] == "How far back (default: None)"
    assert {"--verbose", "--json", "--plain"} <= set(flags)


def test_live_is_the_one_mode_flag_left_out(tabs):
    """An AppCommand doesn't say whether its handler streams; the rest every run_cli has."""
    flags = set(tabs["app status --"])
    assert {"--interactive", "--static"} <= flags
    assert "--live" not in flags


def test_exclusive_flags_drop_out_once_a_sibling_is_typed(tabs):
    assert "--quiet" in tabs["app status --"]
    assert "--quiet" not in tabs["app status -v --"]


def test_choices_complete(tabs):
    assert set(tabs["app status --since "]) == {"1h", "1d"}


def test_a_completer_sees_the_flags_already_typed(tabs):
    assert tabs["app status --since 1d "]["since-1d"] == "sees earlier flags"
    assert tabs["app status "]["web-1"] == "the web box"


def test_prompts_complete_like_any_flag(tabs):
    assert {"--force", "--no-force", "--scope", "--reason"} <= set(tabs["app ship --"])
    assert set(tabs["app deploy --scope "]) == {"local", "all"}
    assert set(tabs["app deploy --reason "]) == {"typo", "late"}


def test_a_hard_challenge_is_never_offered(tabs):
    """Typing it is the ceremony (PROMPTS_DESIGN §9)."""
    assert "win-1" not in json.dumps(tabs)


def test_a_single_command_tool_completes_from_build_parser(tabs):
    assert {"--since", "--json"} <= set(tabs["one --"])


def test_pressing_tab_never_loads_the_renderer(pressed):
    """Each TAB is a fresh process that pays for whatever the parser imports."""
    _tabs, modules = pressed
    assert "painted.cli.app_runner" in modules
    assert not [m for m in modules if m.startswith(("painted.views", "painted.tui"))]
    assert not {"painted.core.block", "painted.core.doc", "painted.core.writer"} & set(modules)


def test_every_command_and_alias_parses():
    commands = [
        AppCommand("read", "Read", lambda argv: 0, aliases=("r",), tags=[Tag("raw", "Raw")])
    ]
    AppRunner(commands=tuple(commands))
    parser = app_parser(commands, prog="app")
    for spelling in ("read", "r"):
        assert parser.parse_args([spelling, "--raw"]).raw is True


def test_input_completer_lands_on_the_generated_flag():
    completer = lambda **_: ["typo"]  # noqa: E731
    parser = app_parser(
        [
            AppCommand(
                "go",
                "Go",
                lambda a: 0,
                prompts=[Input("why", "Why?", completer=completer), Confirm("ok", "OK?")],
            )
        ]
    )
    sub = parser._subparsers._group_actions[0].choices["go"]
    assert next(a for a in sub._actions if "--why" in a.option_strings).completer is completer
