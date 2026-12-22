"""What painted raises, and that an ``except`` for the stdlib's type still catches it:
the promise that made the change a minor release (docs/ERRORS_DESIGN.md section 3)."""

from __future__ import annotations

import io

import pytest

import painted
import painted.core
from painted import Block, Style
from painted.cli import Tag, run_cli
from painted.core.cell import Cell
from painted.inplace import InPlaceRenderer

from tests.cli_run import run

RAISED = [
    (
        "DeclarationError",
        ValueError,
        "framework flag",
        lambda: run_cli([], fetch=int, renderer=lambda *_: None, tags=[Tag("json", "x")]),
    ),
    ("ContractError", ValueError, "single character", lambda: Cell("ab", Style())),
    (
        "ContractError",
        ValueError,
        "row 0 width 1 != block width 3",
        lambda: Block([[Cell("a", Style())]], 3),
    ),
    (
        "LifecycleError",
        RuntimeError,
        "outside of a context manager",
        lambda: InPlaceRenderer(io.StringIO()).render(Block.text("x", Style())),
    ),
]


@pytest.mark.parametrize("name, stdlib, message, broken", RAISED)
def test_each_fault_is_painteds_and_the_stdlibs(name, stdlib, message, broken):
    with pytest.raises(stdlib, match=message) as caught:
        broken()
    assert type(caught.value) is getattr(painted, name) is getattr(painted.core, name)
    assert isinstance(caught.value, painted.PaintedError)


def test_a_command_names_the_type_that_ended_its_renderer():
    ran = run([], fetch=int, renderer=lambda *_: Cell("ab", Style()))
    assert (ran.code, ran.err.startswith("ContractError: ")) == (2, True)


def test_an_error_with_nothing_to_say_is_named():
    def fail(*_):
        raise TimeoutError

    assert run([], fetch=fail, renderer=lambda *_: None).err == "TimeoutError\n"
    assert run([], fetch=int, renderer=fail).err == "TimeoutError\n"
