"""paint(): show any Python value, the way ``run_cli`` would. See docs/PICTURES_DESIGN.md.

A ``Block`` or a ``Table`` is drawn as it is, text and plain numbers are printed whole, and
anything else is drawn as ``draw()`` does. ``paint()`` alone prints a blank line, as ``print()``
does.

An ``Exception`` is its message here. ``install()`` and ``PaintedHandler`` draw whole
tracebacks, and so does ``render_traceback``.
"""

from __future__ import annotations

import sys
from enum import Enum
from typing import Any, TextIO

# paint()'s closed kwarg surface is a public ABI; show goes at 1.0. Both are semver-stable
# and guarded by test_public_api.py.
__all__ = ["paint", "show"]

_MISSING = object()


def paint(subject: Any = _MISSING, *, depth: int = 1, file: TextIO | None = None) -> None:
    """Show any value: ``paint(services)``.

    What it looks like comes from what it is. Several of a class of yours are a table, a
    ``Bytes`` is ``1.8G``, and a dict is its fields. To choose, paint a picture:
    ``paint(Tree(data))``. ``draw()`` gives you the ``Block`` instead of printing it.

    ``depth`` is how much of it: 0 is one row, 1 is the default, 2 opens a level more, and 3
    all of it, with every amount exactly. They are what ``-q``, ``-v`` and ``-vv`` ask for.

    ``file`` is where to, stdout if you don't say. A terminal gets color and anything else
    plain text. There is no JSON here: that's ``run_cli``'s ``--json``.
    """
    out: TextIO = sys.stdout if file is None else file
    if subject is _MISSING:
        out.write("\n")
        out.flush()
        return

    from .meaning import reads

    # An Enum can be a str or an int too, and is drawn as a name.
    if subject is None or (
        isinstance(subject, (str, int, float)) and not isinstance(subject, Enum)
    ):
        out.write((reads(subject) or str(subject)) + "\n")
        out.flush()
        return

    import shutil
    from contextlib import ExitStack

    from .capabilities import resolve_host_capabilities, resolve_no_color, use_capabilities
    from .core.fidelity import Fidelity
    from .core.writer import print_block
    from .icon_set import ASCII_ICONS, use_icons
    from .views.pictures._default import draw

    # Color is the destination's, and the width is the terminal's wherever this goes.
    # NO_COLOR is read once, for the drawing and the writing both.
    use_ansi = hasattr(out, "isatty") and out.isatty()
    no_color = resolve_no_color()
    capabilities = resolve_host_capabilities(out, use_ansi=use_ansi, no_color=no_color)
    with ExitStack() as stack:
        stack.enter_context(use_capabilities(capabilities))
        if not capabilities.glyph:
            stack.enter_context(use_icons(ASCII_ICONS))
        block = draw(subject, shutil.get_terminal_size().columns, Fidelity(depth=depth))
    print_block(block, out, use_ansi=use_ansi, no_color=no_color)


def show(data: Any = _MISSING, *, file: TextIO | None = None) -> None:
    """``paint()``'s old name. Removed in painted 1.0."""
    import warnings

    warnings.warn(
        "painted.show() is deprecated and will be removed in 1.0; use paint()",
        DeprecationWarning,
        stacklevel=2,
    )
    paint(data, file=file)
