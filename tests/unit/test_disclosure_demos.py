"""The two demos that teach the command line, and the docs command, keep what they say."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from dataclasses import replace
from pathlib import Path
from unittest import mock

from painted._doc_pages import DOCS
from painted._docs_cli import run_doc
from painted.views import DOTS

from tests.cli_run import run
from tests.helpers import block_to_text

_PATTERNS = Path(__file__).resolve().parents[2] / "demos" / "patterns"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"_disclosure_{name}", _PATTERNS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _disk(*argv: str, env: str | None = None) -> str:
    demo = _load("fidelity")
    disk = replace(demo.SAMPLE_DISK, timestamp="2026-06-10T12:00:00")

    def main(argv):
        with mock.patch.object(sys, "argv", ["fidelity.py", *argv]):
            return demo.main()

    with mock.patch.object(demo, "_fetch", lambda: disk):
        ran = run(argv, main=main, env={"FIDELITY_DEPTH": env} if env else {})
    assert (ran.code, ran.err) == (0, "")
    return ran.out


def test_the_disk_demos_spellings_mean_what_its_page_says():
    assert _disk("--brief") == _disk("-q") == _disk("--brief", env="full")
    assert _disk("--full") == _disk("-vv") == _disk(env="full") == _disk(env=" FULL ")
    assert _disk() == _disk(env="nonsense") == _disk(env="summary")
    assert len({_disk(*argv) for argv in ([], ["-q"], ["-v"], ["-vv"])}) == 4


def test_the_disk_demos_layer_and_budgets_change_what_is_shown():
    stamp = "2026-06-10T12:00:00"
    for argv in ([], ["-q"], ["-v"], ["-vv"]):
        assert (stamp in _disk(*argv)) == (argv in (["-v"], ["-vv"]))
        assert stamp in _disk(*argv, "--timestamp")
    entries = sorted(_load("fidelity").SAMPLE_DISK.entries, key=lambda e: -e.size_bytes)
    few = _disk("-v", "--max-lines", "2")
    assert [entry.name in few for entry in entries] == [True, True] + [False] * (len(entries) - 2)
    assert f"{entries[0].name[:2]}…" in _disk("-v", "--max-chars", "3")


def test_the_live_demo_goes_from_all_waiting_to_the_static_report():
    demo = _load("live")
    demo.OUTCOMES.update({name: (t / 50, *rest) for name, (t, *rest) in demo.OUTCOMES.items()})

    async def collect():
        return [report async for report in demo._fetch_stream()]

    reports = asyncio.run(collect())
    waiting = [[c.name for c in r.checks if c.status is demo.Status.PENDING] for r in reports]
    assert len(waiting[0]) == len(demo.SERVICES) and waiting[-1] == []
    assert all(set(less) <= set(more) for more, less in zip(waiting, waiting[1:], strict=False))
    assert [r.spinner_frame for r in reports] == list(range(len(reports)))
    settled = {c.name: c.status for c in demo._fetch().checks}
    assert {c.name: c.status for c in reports[-1].checks} == settled

    for frame in range(len(DOTS.frames) + 1):
        icons = {s: block_to_text(demo._status_icon(s, frame)).strip() for s in demo.Status}
        assert icons.pop(demo.Status.PENDING) == DOTS.frames[frame % len(DOTS.frames)]
        assert len({*icons.values()}) == 3 and not {*icons.values()} & {*DOTS.frames}


def test_a_docs_page_shows_a_layer_with_its_flag():
    def show(name: str, *argv: str):
        return run([*argv, "--plain"], main=lambda argv: run_doc(name, argv))

    layered = [name for name in DOCS if "--rationale" in show(name, "-h").out]
    assert layered
    for name in layered:
        assert len(show(name, "--rationale").out) > len(show(name).out)
        assert show(name, "--show", "rationale").code == 2
