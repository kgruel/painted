"""How ``run_cli`` ends when it can't be steered, on real pseudo-terminals."""

from __future__ import annotations

import os

from tests.pty_job import Job

_CLI = """
import asyncio, sys
from painted import Block, Style
from painted.cli import run_cli

async def ticks():
    for i in range(10**9):
        yield f"tick-{i}"
        if i == 3:
            print("STREAMING", file=sys.stderr, flush=True)
            while True:
                await asyncio.sleep(0.01)

sys.exit(run_cli(
    sys.argv[1:],
    renderer=lambda data, fidelity, width: Block.text(str(data), Style()),
    fetch=lambda: "\\n".join(f"line-{i}" for i in range(50_000)),
    fetch_stream=ticks if "--live" in sys.argv else None,
))
"""


def test_interactive_without_a_keyboard_prints_instead() -> None:
    source = _CLI.replace("50_000", "3")
    with Job(source, "-i", stdin=os.devnull) as job:
        end = job.notice()
        output = job.output
    assert end["exited"] == 0
    assert "line-2" in output
    assert "\x1b[?1049h" not in output


def test_interactive_with_a_keyboard_still_takes_the_screen() -> None:
    with Job(_CLI, "-i") as job:
        job.wait_for("\x1b[?1049h")
        job.wait_for("line-1")
        job.press("q")
        end = job.notice()
    assert end["exited"] == 0
