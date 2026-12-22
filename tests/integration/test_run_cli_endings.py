"""How ``run_cli`` ends when it can't be steered, read, or finished.

Real processes: a closed pipe also fails again as the interpreter exits, and asyncio
handles a real SIGINT as a cancellation.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys

import pytest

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


@pytest.mark.parametrize("argv", [[], ["--json"], ["--help"]], ids=["static", "json", "help"])
def test_a_closed_output_pipe_ends_quietly(argv: list[str]) -> None:
    read, write = os.pipe()
    os.close(read)
    app = subprocess.run(
        [sys.executable, "-c", _CLI, *argv], stdout=write, stderr=subprocess.PIPE, timeout=30
    )
    os.close(write)
    assert app.stderr == b""
    assert app.returncode == 128 + signal.SIGPIPE


def test_a_broken_pipe_of_the_apps_own_is_not_mistaken_for_output() -> None:
    source = """
import sys
from painted import Block, Style
from painted.cli import CliRunner, OutputMode, run_cli

def handler(ctx):
    raise BrokenPipeError("my own socket")

sys.exit(run_cli(
    ["-i"],
    renderer=lambda d, f, w: Block.text("", Style()),
    fetch=lambda: 1,
    handlers={OutputMode.INTERACTIVE: handler},
))
"""
    app = subprocess.run([sys.executable, "-c", source], capture_output=True, timeout=30)
    assert app.returncode == 1
    assert b"my own socket" in app.stderr


def _interrupt_piped_stream(*, close_reader: bool = False) -> tuple[int, bytes, bytes]:
    app = subprocess.Popen(
        [sys.executable, "-c", _CLI, "--live"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        assert app.stdout is not None and app.stderr is not None
        assert app.stderr.readline() == b"STREAMING\n"
        if close_reader:
            app.stdout.close()
        app.send_signal(signal.SIGINT)
        output = b"" if close_reader else app.stdout.read()
        errors = app.stderr.read()
        return app.wait(30), output, errors
    finally:
        app.kill()
        app.wait()


def test_ctrl_c_on_a_piped_stream_prints_the_last_frame() -> None:
    assert _interrupt_piped_stream() == (0, b"tick-3\n", b"")


def test_ctrl_c_that_ends_the_whole_pipeline_is_still_a_clean_stop() -> None:
    assert _interrupt_piped_stream(close_reader=True) == (0, b"", b"")


def test_ctrl_c_on_a_plain_stream_prints_the_last_frame() -> None:
    with Job(_CLI, "--live", "--plain") as job:
        job.wait_for("STREAMING")
        job.press("\x03")
        end = job.notice()
        output = job.output
    assert end["exited"] == 0
    assert "tick-3" in output
