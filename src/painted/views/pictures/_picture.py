"""What every picture is: something that can draw itself, once it knows the room it has."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ...core.fidelity import Fidelity

if TYPE_CHECKING:
    from ...core.block import Block


class Picture:
    """Data, and how it's arranged. ``Table``, ``Tree``, ``Chart`` and ``Flame`` are pictures.

    A ``Block`` is drawn already. A picture isn't yet, so the same one fits any terminal, and
    ``-v`` can still ask it for more. ``paint()`` and ``run_cli`` do both for you; ``block()``
    is for putting one together with other blocks.

    Make your own by subclassing it, with the data it's a picture of as ``data``::

        @dataclass(frozen=True)
        class Gauge(Picture):
            data: Percent

            def block(self, width=None, fidelity=Fidelity()):
                ...

    A function from your data to a ``Block`` is one as well, wherever ``picture=`` is asked for.
    """

    data: Any

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        """This picture, exactly ``width`` columns wide, or as wide as it needs to be.

        ``fidelity`` is how much to show. Its ``depth`` is 0 for ``-q``, 1 without a flag, 2
        for ``-v`` and 3 for ``-vv``.
        """
        raise NotImplementedError(f"{type(self).__name__} has to say how it's drawn, in block()")
