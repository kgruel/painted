"""Which command an app's arguments reach, and what its ``-h`` says."""

from __future__ import annotations

import argparse
import itertools
import json

import pytest

from painted import Block, Style
from painted.cli import AppCommand, AppRunner, Confirm, Danger, HelpArg, Select, Tag, run_app
from painted.core.errors import DeclarationError

from tests.cli_run import run, text


class App:
    """Commands that note who was called, and each end with a code of their own."""

    def __init__(self, *, default: bool = False) -> None:
        self.called: list[tuple[str, list[str]]] = []
        self.commands = [
            self._command("log", 3, aliases=("l", "history")),
            self._command("emit", 4),
            AppCommand("remote", "Remotes", AppRunner((self._command("add", 5),)).run),
        ]
        self.default = self._command("read", 6) if default else None

    def _command(self, name, code, **declared):
        def handler(argv):
            self.called.append((name, argv))
            return code

        return AppCommand(name, f"About {name}", handler, **declared)

    def run(self, *argv: str):
        self.called.clear()
        return run(argv, main=run_app, commands=self.commands, prog="tool", default=self.default)


ROUTES = [
    (["log"], ("log", []), 3),
    (["l", "x", "-v"], ("log", ["x", "-v"]), 3),
    (["history", "log"], ("log", ["log"]), 3),
    (["emit", "--", "-h"], ("emit", ["--", "-h"]), 4),
    (["emit", "-h"], ("emit", ["-h"]), 4),  # it declares nothing, so it answers itself
    (["remote", "add", "x"], ("add", ["x"]), 5),
]


@pytest.mark.parametrize("default", [False, True])
def test_a_command_gets_what_follows_its_name(default):
    app = App(default=default)
    for argv, called, code in ROUTES:
        ran = app.run(*argv)
        assert (app.called, ran.code, ran.out, ran.err) == ([called], code, "", "")


@pytest.mark.parametrize("argv", [["nope"], ["lo"], ["nope", "log", "-v"], ["nope", "-h"]])
def test_an_unknown_word_is_the_defaults_or_an_error(argv):
    app = App(default=True)
    assert (app.run(*argv).code, app.called) == (6, [("read", argv)])  # all of it is data
    ran = App().run(*argv)
    if "-h" in argv:
        assert ran.code == 0 and "emit" in ran.out
    else:
        assert (ran.code, ran.out) == (1, "")
        instead = "Did you mean tool log?" if argv == ["lo"] else "tool has: log, emit"
        assert ran.err.startswith(f"Unknown command: {argv[0]}\n{instead}")


@pytest.mark.parametrize(
    ("typed", "instead"),
    [
        ("statsu", "Did you mean ops status?"),
        ("lgo", "Did you mean ops log?"),
        ("jrnal", "Did you mean ops log?"),  # an alias, for the command it is
        ("--json", "It goes after the command: ops status --json"),
        ("--version", "ops has: status, log"),
        ("zzz", "ops has: status, log"),
    ],
)
def test_an_unknown_word_says_what_to_type_instead(typed, instead):
    commands = [
        AppCommand("status", "Now", lambda argv: 0),
        AppCommand("log", "Before", lambda argv: 0, aliases=("journal",)),
    ]
    ran = run([typed], main=run_app, commands=commands, prog="ops")
    kind = "option" if typed.startswith("-") else "command"
    assert (ran.code, ran.out, ran.err) == (1, "", f"Unknown {kind}: {typed}\n{instead}\n")


@pytest.mark.parametrize("default", [False, True])
@pytest.mark.parametrize("argv", [[], ["-h"], ["--help", "--plain"], ["-hvv"], ["-q", "-h"]])
def test_help_lists_the_commands_and_runs_none(argv, default):
    app = App(default=default)
    ran = app.run(*argv)
    assert (ran.code, ran.err, app.called) == (0, "", [])
    for shown in ("tool", "log (aliases: l, history)", "remote"):
        assert shown in ran.out
    for shown in ("About emit", "--json"):
        assert (shown in ran.out) == ("-q" not in argv)
    assert "read" not in ran.out  # a default is listed where it is also a command


DECLARED = {
    "add_args": lambda p: p.add_argument("-s", "--since", default="1h", help="From %(default)s"),
    "help_args": [HelpArg("vertex", "Which one", positional=True), HelpArg("--to", default="now")],
    "tags": [Tag("raw", "50% of it", implied_at=2)],
    "prompts": [
        Confirm("force", "Force it?"),
        Confirm("reseal", "Reseal?", danger=Danger.HARD, challenge="win-1"),
        Select("scope", "Which store?", values=("a", "b")),
    ],
}
SHOWN = {
    "add_args": ["-s, --since", "From 1h"],
    "help_args": ["vertex", "Which one", "--to", "(default: now)"],
    "tags": ["--raw", "50% of it"],
    "prompts": ["--force, --no-force", "Force it?", "--no-reseal", "--scope", "Which store?"],
}


@pytest.mark.parametrize(
    "names",
    [c for n in range(1, 5) for c in itertools.combinations(DECLARED, n)],
    ids="+".join,
)
def test_a_commands_help_is_what_running_it_would_show(names):
    """It is drawn without running the command, from the same declarations."""
    declared = {name: DECLARED[name] for name in names}
    command = AppCommand("log", "Show the log", lambda argv: 17, **declared)
    for argv in ([], ["-q"], ["-v"], ["-vv"], ["--json"]):
        for stdout in ("terminal", "pipe"):
            ran = run(
                ["log", "-h", *argv], main=run_app, commands=[command], prog="tool", stdout=stdout
            )
            own = run(
                ["-h", *argv],
                fetch=lambda: 1,
                renderer=lambda *_: Block.text("", Style()),
                prog="tool log",
                description="Show the log",
                stdout=stdout,
                **declared,
            )
            assert ran == own
            assert ran.code == 0
            assert ("\x1b[" in ran.out) == (stdout == "terminal" and argv != ["--json"])
            if argv == ["--json"]:
                assert json.loads(ran.out)["title"] == "tool log"
            elif argv != ["-q"]:  # the app's own words are never folded away
                assert all(word in text(ran.out) for name in names for word in SHOWN[name])
                assert ran.out.index(SHOWN[names[0]][0]) < ran.out.index("--quiet")
            assert "win-1" not in ran.out  # typing it is the ceremony


def test_help_keeps_the_apps_strings_as_argparse_would():
    def add_args(parser):
        parser.add_argument("--fill", help="Stop at 90%% full")
        # argparse refuses this one from 3.14; older versions let it in.
        parser.add_argument("--raw").help = "Up to 50% of disk"
        parser.add_argument("--internal", help=argparse.SUPPRESS)

    ran = run(["-h"], fetch=lambda: 1, add_args=add_args, description="First line\nSecond line")
    assert "Stop at 90% full" in ran.out and "Up to 50% of disk" in ran.out
    assert "--internal" not in ran.out
    assert "First line" in ran.out and "Second line" not in ran.out


def _named(name, *aliases, **declared):
    return AppCommand(name, "x", lambda argv: 0, aliases=aliases, **declared)


@pytest.mark.parametrize(
    "message, commands",
    [
        ("more than one command", [_named("a"), _named("a")]),
        ("collides with command 'b'", [_named("a", "b"), _named("b")]),
        ("same alias of command 'a'", [_named("a", "x"), _named("b", "x")]),
        ("alias of itself", [_named("a", "a")]),
        ("more than once", [_named("a", "x", "x")]),
    ],
)
def test_two_commands_cannot_answer_to_one_word(message, commands):
    with pytest.raises(DeclarationError, match=message):
        run_app(["a"], commands)


def test_a_command_keeps_the_declarations_it_was_given():
    given = {"tags": [Tag("raw", "x")], "prompts": [Confirm("go", "Go?")], "aliases": ["a"]}
    command = AppCommand("log", "x", lambda argv: 0, help_args=[HelpArg("n")], **given)
    for each in given.values():
        each.clear()
    assert (len(command.tags), len(command.prompts), command.aliases) == (1, 1, ("a",))
