"""One command run in this process, and what came out of it.

A terminal for output is a buffer that says it is one. A terminal for input is a real
pseudo-terminal, because painted reads single keys from it.
"""

from __future__ import annotations

import contextlib
import gc
import io
import os
import pty
import re
import signal
import tempfile
import termios
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from unittest import mock

from painted.cli import run_cli
from painted.core.writer import Writer
from painted.inplace import InPlaceRenderer

INTERRUPTED = 128 + signal.SIGINT  # what a shell reports for KeyboardInterrupt
_LIMIT = 10  # seconds before a run is stuck; no test passes by waiting
_MODES = {"25": "h", "1049": "l", "1002": "l", "1003": "l", "1006": "l", "2026": "l"}
_ESCAPE = re.compile(r"\x1b(?:\[[?0-9;]*[A-Za-z]|\][^\x1b]*\x1b\\)")


class Stuck(BaseException):
    """The command was still running, waiting for something nobody will do."""


class Output(io.StringIO):
    def __init__(self, kind: str, encoding: str | None, watch: Callable[[str], None]) -> None:
        super().__init__()
        self._terminal = kind == "terminal"
        self._encoding = encoding
        self._watch = watch

    def write(self, written: str) -> int:
        size = super().write(written)
        self._watch(self.getvalue())
        return size

    @property
    def encoding(self) -> str | None:  # type: ignore[override]
        return self._encoding

    def isatty(self) -> bool:
        return self._terminal


@dataclass(frozen=True)
class Result:
    code: int
    out: str
    err: str
    unread: str  # what the command left in its standard input

    @property
    def delivery(self) -> str:
        """How the output reached the person."""
        if "\x1b[?1049h" in self.out:
            return "screen"
        return "in place" if "\x1b[?25l" in self.out else "printed"


def text(output: str) -> str:
    """``output`` without its escapes."""
    return _ESCAPE.sub("", output)


def colours(output: str) -> set[str]:
    """The colour parameters ``output`` sets."""
    codes = {c for run in re.findall(r"\x1b\[([0-9;]*)m", output) for c in run.split(";")}
    return codes - {"", "0", "1", "2", "3", "4", "7"}


class _Dumb(io.StringIO):
    """A terminal that only gives whole lines."""

    def isatty(self) -> bool:
        return True


_type: Callable[[str], None] | None = None


def press(keys: str) -> None:
    """Type ``keys`` on the terminal of the command that is running."""
    assert _type is not None
    _type(keys)


@contextlib.contextmanager
def _standard_input(kind: str, data: str) -> Iterator[Any]:
    global _type
    if kind == "none":
        yield None
    elif kind == "dumb terminal":
        yield _Dumb(data)
    elif kind == "pipe":
        with tempfile.TemporaryFile("w+") as stream:
            stream.write(data)
            stream.seek(0)
            yield stream
    else:
        hand, terminal = pty.openpty()
        _type = lambda keys: (os.write(hand, keys.encode()), None)[1]  # noqa: E731
        try:
            with open(terminal, encoding="utf-8") as stream:
                yield stream
        finally:
            os.close(hand)
            _type = None


@contextlib.contextmanager
def _environment(env: Mapping[str, str]) -> Iterator[None]:
    """painted's own variables, the same whoever runs the tests, and ``env``."""
    ours = {"COLUMNS": "80", "LINES": "24", "TERM": "xterm-256color", **env}
    names = {"COLORTERM", "NO_COLOR", *ours}
    found = {name: os.environ.pop(name) for name in names if name in os.environ}
    os.environ.update(ours)
    try:
        yield
    finally:
        for name in names:
            os.environ.pop(name, None)
        os.environ.update(found)


def _reads_single_keys(terminal: Any) -> bool:
    return not termios.tcgetattr(terminal)[3] & termios.ICANON


def _stuck(signum: int, frame: object) -> None:
    raise Stuck


def run(
    argv: Sequence[str],
    *,
    stdin: str = "pipe",
    stdout: str = "pipe",
    stderr: str = "pipe",
    typed: str | list[tuple[str, str]] = "",
    at: str = "",
    encoding: str | None = "utf-8",
    env: Mapping[str, str] = {},
    main: Callable[..., int] = run_cli,
    to_the_last: bool = False,
    **declared: Any,
) -> Result:
    """``main(argv, **declared)`` as a program started with these streams.

    ``stdout`` and ``stderr`` are "terminal" or "pipe"; ``stdin`` is also "dumb terminal"
    or "none". A pipe holds ``typed`` as its data. At a terminal it is typed once ``at`` is
    shown, or else once the command reads single keys, which drops anything typed before;
    a list holds several such steps.
    With ``to_the_last``, what is left is collected too: only then does asyncio report a
    failed task that nobody asked about.

    However it ends, it gives the terminal back as it was.
    """
    data = typed if isinstance(typed, str) else ""
    steps = [(at, data)] * bool(data) if isinstance(typed, str) else list(typed)

    def watch(shown: str) -> None:
        if steps and stdin == "terminal":
            shows, keys = steps[0]
            if shows in text(shown) if shows else _reads_single_keys(given):
                press(steps.pop(0)[1])

    out, err = Output(stdout, encoding, watch), Output(stderr, encoding, watch)
    with (
        _standard_input(stdin, data) as given,
        _environment(env),
        mock.patch.multiple("sys", stdin=given, stdout=out, stderr=err),
        # Both take the stdout their module was imported under.
        mock.patch.object(Writer.__init__, "__defaults__", (out,)),
        mock.patch.object(InPlaceRenderer.__init__, "__defaults__", (out,)),
    ):
        previous = signal.signal(signal.SIGALRM, _stuck)
        signal.setitimer(signal.ITIMER_REAL, _LIMIT)
        try:
            code = main(list(argv), **declared)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
        except KeyboardInterrupt:
            code = INTERRUPTED
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
        if to_the_last:
            gc.collect(1)
        assert stdin != "terminal" or not _reads_single_keys(given)
        unread = "" if stdin in ("terminal", "none") else given.read()
    for shown in (out.getvalue(), err.getvalue()):
        for mode, normal in _MODES.items():
            assert dict(re.findall(rf"\x1b\[\?({mode})([hl])", shown)).get(mode, normal) == normal
    return Result(code, out.getvalue(), err.getvalue(), unread)
