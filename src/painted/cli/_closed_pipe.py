"""``tool | head -1``: the reader has what it wanted, so stop without a word."""

from __future__ import annotations

import functools
import os
import select
import sys
from collections.abc import Callable
from typing import Concatenate, ParamSpec, TypeVar

P = ParamSpec("P")
S = TypeVar("S")

# What a shell reports for a program that SIGPIPE killed: 128 + 13.
CLOSED_PIPE = 141


def give_up_on_stdout() -> bool:
    """After a ``BrokenPipeError``: was it stdout's? If so stdout goes to the null device
    from here on, because Python writes what is left in the buffer again as it exits."""
    try:
        stdout = sys.stdout.fileno()
    except (AttributeError, OSError, ValueError):
        return False
    poll = select.poll()
    poll.register(stdout, 0)
    if not poll.poll(0):
        return False
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, stdout)
    os.close(null)
    return True


def quiet_when_closed(run: Callable[Concatenate[S, P], int]) -> Callable[Concatenate[S, P], int]:
    """Make a ``run`` method return ``CLOSED_PIPE`` when stdout's reader has gone."""

    @functools.wraps(run)
    def wrapped(self: S, /, *args: P.args, **kwargs: P.kwargs) -> int:
        try:
            code = run(self, *args, **kwargs)
            if sys.stdout is not None:
                sys.stdout.flush()
            return code
        except BrokenPipeError:
            if give_up_on_stdout():
                return CLOSED_PIPE
            raise

    return wrapped
