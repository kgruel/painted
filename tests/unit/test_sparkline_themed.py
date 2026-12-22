"""Sparkline rendering with Palette and IconSet."""

from __future__ import annotations

from math import inf, nan

import pytest

from painted.views import cost_meter, sparkline, sparkline_with_range
from painted.core.cell import Style
from painted.icon_set import ASCII_ICONS, reset_icons, use_icons
from painted.palette import MONO_PALETTE, reset_palette


def test_sparkline_default():
    reset_palette()
    reset_icons()
    block = sparkline([1, 2, 3], width=3)
    assert block.width == 3
    assert block.height == 1


def test_sparkline_explicit_palette():
    block = sparkline([1, 2, 3], width=3, palette=MONO_PALETTE)
    # MONO_PALETTE.muted is Style(dim=True) — default sparkline style
    assert block.row(0)[0].style.dim is True
    assert block.row(0)[0].style.fg is None


def test_sparkline_explicit_icons():
    block = sparkline([0, 50, 100], width=3, icons=ASCII_ICONS)
    row = block.row(0)
    # ASCII sparkline chars: ("_", ".", "-", "~", "^", "*", "#", "@")
    # All chars should be from ASCII set
    for cell in row:
        assert ord(cell.char) < 128


def test_sparkline_ambient_icons():
    reset_icons()
    use_icons(ASCII_ICONS)
    block = sparkline([0, 50, 100], width=3)
    row = block.row(0)
    for cell in row:
        assert ord(cell.char) < 128
    reset_icons()


def test_sparkline_with_range_palette():
    block = sparkline_with_range(
        [10, 50, 90],
        width=3,
        min_val=0,
        max_val=100,
        palette=MONO_PALETTE,
    )
    assert block.row(0)[0].style.dim is True


def test_sparkline_with_range_empty_values_uses_empty_char():
    block = sparkline_with_range([], width=4, empty_char=".")
    assert "".join(c.char for c in block.row(0)) == "...."


def test_sparkline_with_range_zero_width_returns_empty_block():
    block = sparkline_with_range([1, 2, 3], width=0)
    assert block.width == 0
    assert block.height == 1


def test_sparkline_with_range_explicit_range_affects_output():
    class FakeIcons:
        sparkline = ("0", "1")

    values = [0.0, 10.0]
    full_scale = sparkline_with_range(
        values,
        width=2,
        min_val=0.0,
        max_val=10.0,
        style=Style(),
        icons=FakeIcons(),  # type: ignore[arg-type]
    )
    half_scale = sparkline_with_range(
        values,
        width=2,
        min_val=0.0,
        max_val=20.0,
        style=Style(),
        icons=FakeIcons(),  # type: ignore[arg-type]
    )

    assert "".join(c.char for c in full_scale.row(0)) == "01"
    assert "".join(c.char for c in half_scale.row(0)) == "00"


def test_sparkline_style_overrides_palette():
    custom = Style(fg="magenta")
    block = sparkline([1, 2, 3], width=3, style=custom, palette=MONO_PALETTE)
    assert block.row(0)[0].style.fg == "magenta"


def _row(block) -> str:
    return "".join(cell.char for cell in block.row(0))


@pytest.mark.parametrize("render", [sparkline, sparkline_with_range])
@pytest.mark.parametrize("icons", [None, ASCII_ICONS])
@pytest.mark.parametrize("missing", [nan, inf, -inf])
def test_non_finite_value_is_a_gap_and_leaves_the_others_alone(render, icons, missing):
    whole = _row(render([1, 2, 3, 4], 6, icons=icons))
    assert _row(render([1, missing, 3, 4], 6, icons=icons)) == whole[:3] + "?" + whole[4:]


def test_all_non_finite_is_all_gap():
    assert _row(sparkline([nan, inf], 3)) == "─??"


def test_non_finite_bound_is_taken_from_the_values():
    assert _row(sparkline_with_range([1, 3], 2, min_val=nan, max_val=inf)) == "▁█"


def test_range_wider_than_a_float_still_scales():
    assert _row(sparkline([-1.7e308, 0, 1.7e308], 3)) == "▁▄█"


def test_cost_meter_survives_a_missing_sample():
    assert "?" in _row(cost_meter([1.0, nan], 60, budget_ms=16.0))
