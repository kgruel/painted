"""A name the framework uses can't be declared again: it raises, naming the clash."""

from __future__ import annotations

import pytest

from painted.cli import AppCommand, Tag, app_parser, build_parser, run_cli
from painted.core.errors import DeclarationError

_FRAMEWORK = {
    option.removeprefix("--"): action.dest
    for action in build_parser(budgets=True)._actions
    for option in action.option_strings
    if option.startswith("--") and option != "--help"
}


def _never_fetched():
    raise AssertionError("fetched")


@pytest.mark.parametrize("dest", sorted(_FRAMEWORK.values()))
@pytest.mark.parametrize("argv", [[], ["-h"]])
def test_a_positional_on_a_framework_dest_raises(dest, argv):
    def add_args(parser):
        parser.add_argument(dest, nargs="?")

    with pytest.raises(DeclarationError, match=f"{dest!r}.*framework"):
        run_cli(argv, fetch=_never_fetched, add_args=add_args)


def test_the_apps_own_max_lines_raises_even_without_budgets():
    def add_args(parser):
        parser.add_argument("--max-lines", type=int)

    with pytest.raises(DeclarationError, match="'max_lines'.*framework"):
        run_cli(["--max-lines", "3"], fetch=_never_fetched, add_args=add_args)


def test_a_framework_flag_added_again_raises():
    def add_args(parser):
        parser.add_argument("--json")

    with pytest.raises(DeclarationError, match="--json"):
        run_cli([], fetch=_never_fetched, add_args=add_args)


def test_app_parser_refuses_it_too():
    command = AppCommand("log", "Log", lambda argv: 0, add_args=lambda p: p.add_argument("live"))
    with pytest.raises(DeclarationError, match="'live'.*framework"):
        app_parser([command])


@pytest.mark.parametrize("name", sorted(_FRAMEWORK))
def test_a_tag_named_like_a_framework_flag_raises(name):
    with pytest.raises(DeclarationError, match="framework"):
        build_parser(tags=[Tag(name, "x")])
