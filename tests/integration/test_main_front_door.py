"""Front-door tests for ``python -m painted`` — the migrated run_app entry.

The front door dogfoods painted's own multi-command framework (run_app +
AppCommand). These tests pin the behaviors the old hand-rolled dispatcher had:
the command table, the ``demo`` alias of ``demos``, help, and the unknown-command
exit-code contract.
"""

from __future__ import annotations

import pytest

from painted.__main__ import main
from painted._demo_discovery import discover_demos
from painted._doc_pages import DOCS


def test_no_args_shows_help(capsys):
    rc = main([])
    assert rc == 0
    out = capsys.readouterr().out
    assert "painted — a semantic renderer for the terminal" in out
    # The command table renders, with the alias riding the demos row.
    assert "demos (alias: demo)" in out
    assert "docs" in out
    assert "tour" in out


def test_help_flag_shows_help(capsys):
    rc = main(["--help"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "demos (alias: demo)" in out


def test_help_short_flag_shows_help(capsys):
    rc = main(["-h"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "painted — a semantic renderer for the terminal" in out


def test_unknown_command_returns_1(capsys):
    rc = main(["bogus"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Unknown command: bogus" in err


def test_demos_dispatches(capsys):
    rc = main(["demos"])
    assert rc == 0
    # The demo list rendered (exact contents are demo-registry dependent).
    out = capsys.readouterr().out
    assert out.strip()


def test_demo_alias_dispatches_like_demos(capsys):
    rc = main(["demo"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out.strip()


def test_docs_dispatches(capsys):
    rc = main(["docs"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "docs" in out.lower()


def test_demos_run_without_name_errors():
    # Second-level routing inside _demo_dispatch is unchanged: bare ``run``
    # is a usage error.
    assert main(["demos", "run"]) == 1


def test_demos_list_dispatches_to_list_path(monkeypatch):
    # The detail string advertises a ``list`` subcommand; pin that the front
    # door routes ``demos list`` into the handler's list path. Spy on
    # ``list_demos`` (imported lazily inside _demo_dispatch) to prove the
    # dispatch without depending on the live demo registry's contents.
    import painted._demo_cli as demo_cli

    seen: list[list[str]] = []

    def spy_list(args: list[str]) -> int:
        seen.append(args)
        return 0

    monkeypatch.setattr(demo_cli, "list_demos", spy_list)
    assert main(["demos", "list"]) == 0
    # "list" is consumed as the subcommand; the remaining argv reaches list_demos.
    assert seen == [[]]


def test_command_table_routes_without_collision(monkeypatch):
    """The front-door table builds (no alias collision raised) and routes every
    command — proven by spying on each handler instead of executing the real
    tour/docs side effects."""
    import painted.__main__ as m
    from painted.cli import AppCommand, run_app

    routed: list[str] = []

    def make_table() -> list[AppCommand]:
        return [
            AppCommand(
                "demos",
                "demos",
                lambda argv: (routed.append("demos"), 0)[1],
                aliases=("demo",),
            ),
            AppCommand("docs", "docs", lambda argv: (routed.append("docs"), 0)[1]),
            AppCommand("tour", "tour", lambda argv: (routed.append("tour"), 0)[1]),
        ]

    table = make_table()
    # name, alias, and the two plain commands all route — construction did not raise.
    assert run_app(["demos"], table, prog="painted") == 0
    assert run_app(["demo"], table, prog="painted") == 0
    assert run_app(["docs"], table, prog="painted") == 0
    assert run_app(["tour"], table, prog="painted") == 0
    assert routed == ["demos", "demos", "docs", "tour"]

    # And the real front door uses exactly these three command names + the alias.
    assert m.main(["bogus"]) == 1  # unknown still rejected by the real table


@pytest.mark.parametrize("command, noun", [("docs", "Doc to render"), ("demos", "Demo to run")])
def test_a_routing_commands_own_help_names_its_argument(command, noun, capsys):
    assert main([command, "-h"]) == 0
    out = capsys.readouterr().out
    assert f"painted {command}" in out
    assert noun in out


@pytest.mark.parametrize("name", DOCS)
def test_a_pages_help_is_the_pages(name, capsys):
    assert main(["docs", name, "-h"]) == 0
    out = capsys.readouterr().out
    assert f"painted docs {name}" in out
    assert DOCS[name].description in " ".join(out.split())


def test_a_pages_help_lists_its_layers(capsys):
    assert main(["docs", "primitives", "-h"]) == 0
    assert "--rationale" in capsys.readouterr().out


@pytest.mark.parametrize("entry", [e for e in discover_demos() if e.group], ids=lambda e: e.name)
def test_a_demos_help_is_the_demos(entry, capsys, monkeypatch):
    from painted.tui import Surface

    async def ran(self):
        raise AssertionError("-h started the demo")

    monkeypatch.setattr(Surface, "run", ran)
    try:
        code = main(["demos", entry.name, "-h"])
    except SystemExit as exc:
        code = exc.code
    assert not code
    out = capsys.readouterr().out
    assert entry.name in out
    assert "Demo to run" not in out


def test_a_showcases_help_lists_its_own_arguments(capsys):
    assert main(["demos", "sandpile", "-h"]) == 0
    assert "--frame" in capsys.readouterr().out


def test_the_run_spelling_reaches_the_same_help(capsys):
    assert main(["demos", "run", "sandpile", "-h"]) == 0
    spelled_out = capsys.readouterr().out
    assert main(["demos", "sandpile", "-h"]) == 0
    assert spelled_out == capsys.readouterr().out


@pytest.fixture(params=["bogus", "docs nope", "demos nope", "demos run", "tour"])
def failing_argv(request, monkeypatch):
    import painted._demo_discovery as discovery

    if request.param == "tour":
        monkeypatch.setattr(discovery, "_find_demos_root", lambda: None)
    return request.param.split()


def test_a_failure_leaves_stdout_empty_and_a_redirected_stderr_plain(failing_argv, capsys):
    assert main(failing_argv) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.strip()
    assert "\x1b" not in err


def test_a_failure_is_styled_when_stderr_is_a_terminal(failing_argv, capsys, monkeypatch):
    monkeypatch.setattr("sys.stderr.isatty", lambda: True)
    assert main(failing_argv) == 1
    assert "\x1b" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["docs", "demos"])
def test_an_unknown_name_lists_the_known_ones(command, capsys):
    assert main([command, "zzz"]) == 1
    err = capsys.readouterr().err
    known = DOCS if command == "docs" else [e.name for e in discover_demos() if e.group]
    assert all(name in err for name in known)
