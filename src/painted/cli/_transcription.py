"""The framework's default renderer: transcription behind the contract.

``run_cli`` renders by **transcription** when neither ``render=`` nor
``renderer=`` is declared (docs/RENDERER_CONTRACT_DESIGN.md §4) — "optional
renderer" dissolves: there is always a renderer; the default one transcribes.
The renderer contract is ``(data, fidelity, width) → Block``; painted's
transcription lens is ``(content, zoom, width, *, fidelity)``. This module is
the small bridge between the two.

The renderer stays private (§4): a public "reference renderer" name waits for a
composing consumer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..core.block import Block
    from ..core.fidelity import Fidelity


def transcription_renderer(state: object, fidelity: Fidelity, width: int | None) -> Block:
    """``run_cli``'s default renderer (§4): transcribe the fetched data through
    the ``(data, fidelity, width)`` contract.

    It is a *default renderer, not a ``paint()`` call*: ``paint()`` re-derives
    its own width and ANSI from ambient state, which would discard the compiled
    Fidelity and the offered width — painted fabricating facts against itself
    (§4). This does fidelity adaptation only: it passes the compiled spec through
    the existing ``fidelity=`` keyword *intact* (§1) and picks the zoom.

    Each depth opens one more level of the data. The default shows what ``paint()``
    does, ``-v`` a level more, and ``-vv`` every level. ``-q`` is one row: how many
    there are of a collection, and anything else itself.

    ``transcribe`` already carries the ``width: int | None`` law, so a ``None``
    offer (a pipe) transcribes natural. The import is lazy so ``import painted.cli``
    never pays for the views layer on this account."""
    from ..core.zoom import Zoom
    from ..views.lens.shape import EVERY_LEVEL, transcribe

    if fidelity.depth <= Zoom.MINIMAL:
        zoom = 0 if type(state) in (list, tuple, set, frozenset) else 1
    elif fidelity.depth < Zoom.FULL:
        zoom = fidelity.depth + 1
    else:
        zoom = max(fidelity.depth, EVERY_LEVEL)
    return transcribe(state, zoom, width, fidelity=fidelity)
