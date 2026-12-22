"""A callout is one row for each thing said, in the color of its severity."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, use_icons
from painted.core import ContractError
from painted.icon_set import ASCII_ICONS
from painted.palette import DEFAULT_PALETTE as PALETTE
from painted.views import Severity, callout

from tests.helpers import row_text
from tests.property.strategies import grid

LOOKS = {
    Severity.SUCCESS: ("✓", PALETTE.success),
    Severity.INFO: ("ℹ", PALETTE.muted),
    Severity.WARNING: ("⚠", PALETTE.warning),
    Severity.ERROR: ("✗", PALETTE.error),
}

said = st.text(alphabet="ab 世\t\n\x1b", min_size=1, max_size=10)
severities = st.sampled_from(Severity)


@given(severity=severities, subject=said, detail=st.none() | said, hint=st.none() | said)
def test_each_part_is_one_row(
    severity: Severity, subject: str, detail: str | None, hint: str | None
) -> None:
    glyph, color = LOOKS[severity]
    block = callout(subject, severity=severity, detail=detail, hint=hint)
    parts = [(f"{glyph} ", subject), ("  ", detail), ("  ↳ ", hint)]
    wanted = [start + " ".join(text.splitlines()) for start, text in parts if text]
    assert block.height == len(wanted)
    for y, text in enumerate(wanted):
        assert row_text(block, y) == row_text(Block.text(text, width=block.width), 0)
        if y:
            assert {cell.style for cell in block.row(y) if cell.char not in " "} <= {PALETTE.muted}
    assert block.row(0)[0].style == color


@given(severity=severities, subject=said, hint=st.none() | said, width=st.integers(0, 24))
def test_a_box_goes_round_the_callout_and_counts_toward_the_width(
    severity: Severity, subject: str, hint: str | None, width: int
) -> None:
    plain = callout(subject, severity=severity, hint=hint)
    boxed = callout(subject, severity=severity, hint=hint, box=True)
    cells = grid(boxed)
    assert [row[2:-2] for row in cells[1:-1]] == grid(plain)
    assert (boxed.width, boxed.height) == (plain.width + 4, plain.height + 2)
    assert {style for row in (cells[0], cells[-1]) for _, style, _ in row} == {LOOKS[severity][1]}
    for box, natural in ((False, plain), (True, boxed)):
        block = callout(subject, severity=severity, hint=hint, box=box, width=width)
        assert (block.width, block.height) == (width, natural.height)
        if width >= natural.width and not box:
            assert [row[: natural.width] for row in grid(block)] == grid(natural)


def test_ascii_icons_reach_the_glyph_and_the_arrow() -> None:
    with use_icons(ASCII_ICONS):
        block = callout("no", severity=Severity.ERROR, hint="do x")
    assert [row_text(block, y).rstrip() for y in range(2)] == ["x no", "  -> do x"]


def test_a_severity_that_is_not_one_is_refused() -> None:
    """The name of a severity once fell through to INFO."""
    assert set(LOOKS) == set(Severity)
    assert grid(callout("a")) == grid(callout("a", severity=Severity.INFO))
    with pytest.raises(ContractError, match="severity"):
        callout("oops", severity="error")  # ty: ignore[invalid-argument-type]
