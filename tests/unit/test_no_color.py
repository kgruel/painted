"""NO_COLOR takes the colours away and leaves the rest. https://no-color.org"""

from __future__ import annotations

import io
import itertools
import logging

from painted import Style
from painted.core.writer import ColorDepth, Writer
from painted.diagnostics import PaintedHandler

from tests.cli_run import colours


def test_who_decides(monkeypatch):
    """What the caller says, and else the variable, if it isn't empty. A colour depth the
    caller forces decides nothing: a log handler forces the one it detected."""
    for env, says, depth in itertools.product(
        (None, "", "1", "0"),
        (None, True, False),
        (ColorDepth.BASIC, ColorDepth.EIGHT_BIT, ColorDepth.TRUECOLOR),
    ):
        monkeypatch.delenv("NO_COLOR", raising=False)
        if env is not None:
            monkeypatch.setenv("NO_COLOR", env)
        writer = Writer(io.StringIO(), no_color=says, color_depth=depth)
        off = bool(env) if says is None else says
        for style in (Style(fg="red"), Style(bg="red"), Style(fg="#ff0000", bg=9)):
            assert bool(colours(writer.apply_style(style))) == (not off)
        assert writer.apply_style(Style(fg="red", bold=True)).startswith("\x1b[1")
        assert writer.no_color == off


def test_a_log_keeps_its_weight_and_loses_its_colours(monkeypatch):
    out = {}
    for env in ("", "1"):
        monkeypatch.setenv("NO_COLOR", env)
        out[env] = io.StringIO()
        handler = PaintedHandler(stream=out[env], color_depth=ColorDepth.TRUECOLOR)
        handler.handle(logging.LogRecord("app", logging.ERROR, "", 0, "it broke", None, None))
    assert colours(out[""].getvalue()) and not colours(out["1"].getvalue())
    assert "it broke" in out["1"].getvalue() and "\x1b[" in out["1"].getvalue()
