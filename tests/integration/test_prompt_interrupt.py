"""Ctrl-C at a prompt, pressed on a real pseudo-terminal.

Raising ``KeyboardInterrupt`` from a fake reader can't show whether the key raises at
all. Under ``fetch_stream`` it didn't: asyncio's handler only cancels the task, the
read restarts, and the next Enter accepted the default.
"""

from __future__ import annotations

import fcntl
import io
import os
import pty
import signal
import subprocess
import sys
import termios
import threading

import pytest

from painted.cli import Confirm
from painted.cli.prompts import PromptAbort, PromptSession

_APP = """
import sys
from painted import Block, Style
from painted.cli import Confirm, run_cli

async def stream(ctx):
    yield f"answered={ctx.ask('wipe')}"

def fetch(ctx):
    return f"answered={ctx.ask('wipe')}"

streaming = "--live" in sys.argv
sys.exit(run_cli(
    sys.argv[1:],
    renderer=lambda data, fidelity, width: Block.text(str(data), Style()),
    fetch=fetch,
    fetch_stream=stream if streaming else None,
    prompts=[Confirm("wipe", "Wipe?", default=True)],
))
"""


def _press(argv: list[str], keys: bytes) -> tuple[int, str, bool]:
    """Run the app on a pty, press ``keys`` at the prompt: exit code, output, echo on."""
    parent, child = pty.openpty()

    def own_terminal() -> None:
        os.setsid()
        fcntl.ioctl(child, termios.TIOCSCTTY, 0)

    app = subprocess.Popen(
        [sys.executable, "-c", _APP, *argv],
        stdin=child,
        stdout=child,
        stderr=child,
        preexec_fn=own_terminal,
    )
    output = bytearray()
    asked = threading.Event()

    def drain() -> None:
        while True:
            try:
                chunk = os.read(parent, 4096)
            except OSError:
                return
            if not chunk:
                return
            output.extend(chunk)
            if b"Wipe?" in output:
                asked.set()

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        assert asked.wait(20), output
        os.write(parent, keys)
        code = app.wait(20)
        echo = bool(termios.tcgetattr(child)[3] & termios.ECHO)
    finally:
        app.kill()
        app.wait()
        os.close(child)
        reader.join(5)
        os.close(parent)
    return code, output.decode(errors="replace"), echo


@pytest.mark.parametrize(
    "argv",
    [["--live"], ["--live", "--plain"], [], ["--plain"]],
    ids=["stream-cell", "stream-line", "fetch-cell", "fetch-line"],
)
def test_enter_after_ctrl_c_never_answers(argv: list[str]) -> None:
    code, output, echo = _press(argv, b"\x03\r")
    assert "answered=True" not in output
    assert code != 0
    assert echo


def test_enter_alone_accepts_the_default() -> None:
    """The control: the same keys without Ctrl-C do answer."""
    code, output, _echo = _press(["--live"], b"\r")
    assert "answered=True" in output
    assert code == 0


class _Interrupting:
    """A stdin whose reader is interrupted by a real SIGINT."""

    def isatty(self) -> bool:
        return True

    def readline(self) -> str:
        signal.raise_signal(signal.SIGINT)
        return "\n"


def _ask() -> object:
    session = PromptSession(
        [Confirm("wipe", "Wipe?", default=True)],
        stdin_tty=True,
        stdin=_Interrupting(),  # type: ignore[arg-type]
    )
    return session.ask("wipe")


def test_the_callers_sigint_handler_is_replaced_only_while_asking() -> None:
    calls: list[int] = []

    def handler(signum: int, frame: object) -> None:
        calls.append(signum)

    previous = signal.signal(signal.SIGINT, handler)
    try:
        with pytest.raises(PromptAbort):
            _ask()
        assert signal.getsignal(signal.SIGINT) is handler
        assert calls == []
    finally:
        signal.signal(signal.SIGINT, previous)


class _InterruptedWhileDrawing(io.StringIO):
    def write(self, text: str) -> int:
        if "Wipe?" in text:
            signal.raise_signal(signal.SIGINT)
        return super().write(text)


def test_ctrl_c_while_the_question_is_drawn_is_an_abort_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bare ``KeyboardInterrupt`` would read as a graceful stop: exit 0."""
    monkeypatch.setattr(sys, "stderr", _InterruptedWhileDrawing())
    with pytest.raises(PromptAbort):
        _ask()


def test_an_ignored_sigint_stays_ignored() -> None:
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        assert _ask() is True
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, previous)
