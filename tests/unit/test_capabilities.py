"""The ambient capabilities: set until changed, or for the length of a ``with``."""

from __future__ import annotations

import pytest

from painted.capabilities import (
    Capabilities,
    current_capabilities,
    reset_capabilities,
    use_capabilities,
)


def test_a_bracket_gives_back_what_it_found():
    everything = Capabilities(color=True, glyph=True, link=True)
    assert current_capabilities() == everything
    outer, inner = Capabilities(color=False), Capabilities(link=False)

    use_capabilities(Capabilities(glyph=False))
    use_capabilities(outer)
    with use_capabilities(inner):
        assert current_capabilities() == inner
        with pytest.raises(RuntimeError), use_capabilities(everything):
            assert current_capabilities() == everything
            raise RuntimeError
        assert current_capabilities() == inner
    assert current_capabilities() == outer

    reset_capabilities()
    assert current_capabilities() == everything
