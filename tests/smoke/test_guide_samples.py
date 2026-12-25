"""The Python in README.md, ``docs/guides`` and the guides under ``src/painted`` runs.

Each guide runs top to bottom as one program, as a reader would paste it, so a sample
may lean on the ones above it. A sample fails by raising, by warning (it uses something
deprecated), or by a ``run_cli`` that exits nonzero. Nothing is exempt: a sketch that isn't
meant to run goes in a fence that doesn't say ``python``.
"""

from __future__ import annotations

import inspect
import logging
import re
import sys
import time
import warnings
from pathlib import Path

import pytest

import painted
import painted.cli
import painted.tui
import painted.views
from painted.cli import CliRunner
from painted.tui import Surface, TestSurface
from tests.helpers import REPO_ROOT

GUIDES = sorted(
    str(path.relative_to(REPO_ROOT))
    for path in [
        REPO_ROOT / "README.md",
        *(REPO_ROOT / "docs/guides").glob("*.md"),
        *(REPO_ROOT / "src/painted").rglob("*.md"),
    ]
    if not path.is_symlink()
)


def _samples(guide: str) -> list[tuple[int, str]]:
    text = (REPO_ROOT / guide).read_text(encoding="utf-8")
    return [
        (text.count("\n", 0, match.start(1)) + 1, match[1])
        for match in re.finditer(r"^```python\n(.*?)^```", text, re.S | re.M)
    ]


@pytest.fixture
def at_a_desk(monkeypatch):
    """Full-screen apps replay one key, nothing sleeps, and process hooks are put back."""

    async def replay(self: Surface) -> None:
        TestSurface(self, width=80, height=24, input_queue=["q"]).run_to_completion()

    run = CliRunner.run

    def checked(self: CliRunner, args: list[str]) -> int:
        code = run(self, args)
        assert code == 0, f"run_cli exited {code}"
        return code

    monkeypatch.setattr(Surface, "run", replay)
    monkeypatch.setattr(CliRunner, "run", checked)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(sys, "argv", ["guide"])
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(logging.getLogger(), "handlers", [])


@pytest.mark.parametrize("guide", GUIDES)
def test_every_sample_runs(guide, at_a_desk):
    namespace: dict[str, object] = {"__name__": "guide"}
    failed = []
    for line, source in _samples(guide):
        code = compile("\n" * (line - 1) + source, guide, "exec", dont_inherit=True)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                exec(code, namespace)
        except Exception as exc:
            failed.append(f"{guide}:{line}: {type(exc).__name__}: {exc}")
    assert failed == []


_MODULES = (painted, painted.views, painted.tui, painted.cli)
_SIGNATURE = re.compile(r"`(\w+)\(([^`]*)\) → \w+`")


@pytest.mark.parametrize("guide", GUIDES)
def test_a_signature_in_prose_is_the_real_one(guide):
    """``name(a, b, *, c) → Block``: every argument exists, in order, and no required one
    is missing unless ``…`` stands for it."""
    text = (REPO_ROOT / guide).read_text(encoding="utf-8")
    wrong = []
    for name, written in _SIGNATURE.findall(text):
        function = next((vars(m)[name] for m in _MODULES if hasattr(m, name)), None)
        if not inspect.isfunction(function):
            continue
        arguments = [part.strip().split("=")[0] for part in written.split(",")]
        named = [a for a in arguments if a.isidentifier()]
        real = inspect.signature(function).parameters
        required = [
            p.name for p in real.values() if p.default is p.empty and p.kind is not p.VAR_KEYWORD
        ]
        in_order = [p for p in real if p in named]
        if named != in_order or not ({"…", "..."} & set(arguments) or set(required) <= set(named)):
            wrong.append(f"{name}({written}) is {name}({', '.join(real)})")
    assert wrong == []


def _output(guide: str, line: int, arguments: list[str], capsys, monkeypatch) -> str:
    """What the last sample above ``line`` prints. It goes on from those before it."""
    namespace: dict[str, object] = {"__name__": "guide"}
    out = ""
    for at, source in _samples(guide):
        if at < line:
            monkeypatch.setattr(sys, "argv", ["deploys", *arguments])
            try:
                exec(compile(source, guide, "exec", dont_inherit=True), namespace)
            except SystemExit:
                pass  # a flag that only a later sample declares
            out = capsys.readouterr().out
    return out


def _shown() -> list[tuple[str, int, str, str]]:
    """The output these two show under a sample: the guide, its line, what follows ``deploys``
    if it's a command, and what it says is printed."""
    found = []
    for guide in ("README.md", "docs/guides/03-data-and-pictures.md"):
        text = (REPO_ROOT / guide).read_text(encoding="utf-8")
        for block in re.finditer(r"^```(?:console|text)\n(.*?)^```", text, re.S | re.M):
            line = text.count("\n", 0, block.start()) + 1
            runs = re.split(r"^\$ deploys(.*)\n", "\n" + block[1], flags=re.M)
            pairs = zip(runs[1::2], runs[2::2]) if len(runs) > 1 else [("", block[1])]
            found += [(guide, line, command, shown) for command, shown in pairs]
    return found


_SHOWN = _shown()


@pytest.mark.parametrize(
    "guide, line, command, shown",
    _SHOWN,
    ids=[f"{Path(guide).stem}:{line}{command}" for guide, line, command, _ in _SHOWN],
)
def test_the_output_shown_is_real(guide, line, command, shown, capsys, monkeypatch):
    """What a guide says is printed is what the sample above it prints."""
    monkeypatch.setenv("COLUMNS", "80")
    arguments, _, pattern = command.partition(" | grep ")
    out = _output(guide, line, arguments.split(), capsys, monkeypatch)
    if pattern:
        out = "".join(line for line in out.splitlines(keepends=True) if pattern in line)
    out, start = "\n".join(line.rstrip() for line in out.splitlines()), 0
    for piece in shown.split("..."):
        piece = "\n".join(line.rstrip() for line in piece.strip("\n").splitlines())
        found = out.find(piece, start)
        assert found >= 0, f"not in the output:\n{piece}\n--- output:\n{out}"
        start = found + len(piece)
