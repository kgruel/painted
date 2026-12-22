"""Giving the terminal back, however the program ends.

A ``Hold`` is one change to the terminal and the way back from it. The way back is noted
before the change is made, so execution can stop anywhere: by an exception, by a signal
that kills, or by Ctrl-Z. ``specs/terminal.spock`` is the model of that order.

SIGKILL can't be caught, and Python runs a handler only between bytecodes, so a kill
waits for a long call into C to return.
"""

from __future__ import annotations

import atexit
import contextlib
import os
import select
import signal
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .core.writer import Writer

__all__ = ["Hold", "foreground", "handling"]

_KILLS = [
    getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGQUIT") if hasattr(signal, name)
]
_WRITE_LIMIT = 1.0  # seconds to wait for a terminal that is taking no output

_held: list[Hold] = []  # oldest first


class Hold:
    """``take`` makes a change to the terminal; ``give_back`` undoes it.

    ``change`` and ``undo`` get a ``Writer`` on the terminal, or None for a hold that has
    no ``writer`` because it changes the input settings. They may run in a signal handler,
    where the ``Writer`` is not the caller's: so they write to the one they are given.
    ``resumed`` runs when a job that Ctrl-Z stopped goes on, once the change is made again.
    """

    def __init__(
        self,
        change: Callable[[Any], None],
        undo: Callable[[Any], None],
        *,
        writer: Writer | None = None,
        resumed: Callable[[Any], None] | None = None,
    ) -> None:
        self._change = change
        self._undo = undo
        self._resumed = resumed
        self._writer = writer
        self._made = False
        self._leaving = False

    def take(self) -> None:
        self._leaving = False
        _held.append(self)
        _watch()
        self._made = True
        try:
            self._change(self._writer)
        except BaseException:
            self.give_back()
            raise

    def give_back(self) -> None:
        if self not in _held:
            return
        self._leaving = True
        if self._made:
            with contextlib.suppress(Exception):
                _end_cut_frame(self._writer)
            try:
                self._undo(self._writer)
            except Exception:
                self._let_go()  # the terminal is gone, so trying again won't help
                raise
            self._made = False
        self._let_go()

    def _let_go(self) -> None:
        _held.remove(self)
        if not _held:
            _unwatch()

    def _suspend(self) -> None:
        if self._made:
            with contextlib.suppress(Exception), _direct(self._writer) as writer:
                self._undo(writer)
                self._made = False

    def _resume(self) -> None:
        if self._leaving:
            return
        with contextlib.suppress(Exception), _direct(self._writer) as writer:
            if writer is None or foreground(writer.stream.fileno()):
                self._made = True
                self._change(writer)
            if self._resumed is not None:
                self._resumed(writer)


def _end_cut_frame(writer: Writer | None) -> None:
    """Ctrl-C makes the terminal drop what it hasn't shown yet, so a frame may never end."""
    if writer is not None and os.isatty(writer.stream.fileno()):
        writer.stream.write(writer.end_frame())


@contextlib.contextmanager
def _direct(writer: Writer | None) -> Iterator[Writer | None]:
    """The same terminal through a buffer of its own.

    A signal can land inside a write, and a buffered stream refuses to be re-entered. The
    frame it cut short is closed first.
    """
    if writer is None:
        yield None
        return
    from .core.writer import Writer

    fd = writer.stream.fileno()
    if not os.isatty(fd) or not select.select([], [fd], [], _WRITE_LIMIT)[1]:
        raise OSError("not a terminal, or not one that is reading")
    encoding, errors = writer.stream.encoding, writer.stream.errors
    with open(fd, "w", encoding=encoding, errors=errors, closefd=False) as stream:
        direct = Writer(stream)
        _end_cut_frame(direct)
        yield direct


def foreground(fd: int) -> bool:
    """Whether this process may change ``fd``, which the shell lends to one job at a time."""
    try:
        return os.tcgetpgrp(fd) == os.getpgrp()
    except OSError:  # not our controlling terminal, so no shell is lending it
        return True


def _suspend_all() -> None:
    for hold in reversed(_held):
        hold._suspend()


def _killed(signum: int, frame: object) -> None:
    signal.signal(signum, signal.SIG_DFL)  # first: a second one ends a restore that is stuck
    _suspend_all()
    signal.raise_signal(signum)
    os._exit(128 + signum)  # only as PID 1, in a container, which no default action kills


def _stopped(signum: int, frame: object) -> None:
    signal.signal(signum, signal.SIG_IGN)
    _suspend_all()
    signal.signal(signum, signal.SIG_DFL)
    signal.raise_signal(signum)
    signal.signal(signum, _stopped)
    # Input settings first: the system holds a job resumed by `bg` there, before it draws.
    for hold in sorted(_held, key=lambda hold: hold._writer is not None):
        hold._resume()


_HANDLERS = dict.fromkeys(_KILLS, _killed)
if hasattr(signal, "SIGTSTP"):
    _HANDLERS[signal.SIGTSTP] = _stopped


def _watch() -> None:
    """Handle only what nobody else does: a handler the app installed stays."""
    with contextlib.suppress(ValueError):  # not the main thread
        for signum, handler in _HANDLERS.items():
            if signal.getsignal(signum) == signal.SIG_DFL:
                signal.signal(signum, handler)


def _unwatch() -> None:
    with contextlib.suppress(ValueError):
        for signum, handler in _HANDLERS.items():
            if signal.getsignal(signum) is handler:
                signal.signal(signum, signal.SIG_DFL)


@contextlib.contextmanager
def handling(signum: int, handler: Callable[[int, Any], Any]) -> Iterator[None]:
    """Handle ``signum`` here, then put the previous handler back.

    Off the main thread, where Python allows no handler, this does nothing.
    """
    previous = signal.getsignal(signum)
    installed = False
    try:
        if previous is not None:  # None: installed from C, so it couldn't be put back
            with contextlib.suppress(ValueError):
                signal.signal(signum, handler)
                installed = True
        yield
    finally:
        if installed and signal.getsignal(signum) == handler:
            signal.signal(signum, previous)


atexit.register(_suspend_all)
if hasattr(os, "register_at_fork"):
    # The terminal stays the parent's. The handlers go before the fork, not after: Python
    # drops a signal that reaches a new child before it is ready to run a handler.
    os.register_at_fork(
        before=_unwatch,
        after_in_parent=lambda: _watch() if _held else None,
        after_in_child=_held.clear,
    )
