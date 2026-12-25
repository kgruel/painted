"""Internal sparkline implementation shared across view-layer APIs."""

from __future__ import annotations

from collections.abc import Sequence
from math import inf, isfinite
from typing import Literal

from .core.errors import ContractError

SamplingStrategy = Literal["tail", "uniform"]
RangeSource = Literal["all", "sampled"]

# Stands where a NaN or an infinity has no height. ASCII, and in neither shipped ramp.
GAP = "?"


def fraction(value: float, lo: float, hi: float) -> float:
    """Where a finite value falls between lo and hi, held to 0..1."""
    if not isfinite(hi - lo):
        value, lo, hi = value / 2, lo / 2, hi / 2
    span = hi - lo if hi > lo else 1.0
    return min(1.0, max(0.0, (value - lo) / span))


def sparkline_text(
    values: Sequence[float],
    width: int,
    *,
    chars: Sequence[str],
    sampling: SamplingStrategy,
    range_source: RangeSource = "sampled",
    lo: float | None = None,
    hi: float | None = None,
    pad_left: bool = False,
    pad_char: str = " ",
) -> str:
    """Render a sparkline string of exactly ``width`` characters.

    A non-finite value draws ``GAP`` and has no say in the range; a non-finite ``lo``
    or ``hi`` counts as not given.

    This is an internal helper used by both:
    - ``painted.views.components._sparkline`` (tail semantics + left padding)
    - ``painted.views.lens.chart.chart_lens`` at ``zoom=1`` (uniform sampling + right padding)
    """
    if width <= 0:
        return ""

    if not values:
        return pad_char * width

    sampled = _sample(values, width, sampling)

    src = [v for v in (values if range_source == "all" else sampled) if isfinite(v)]
    if lo is None or not isfinite(lo):
        lo = min(src, default=0.0)
    if hi is None or not isfinite(hi):
        hi = max(src, default=lo)

    text = _map_to_chars(sampled, chars, lo=lo, hi=hi)

    if pad_left:
        return text.rjust(width, pad_char)
    return text.ljust(width, pad_char)


def _sample(values: Sequence[float], width: int, sampling: SamplingStrategy) -> list[float]:
    """``tail`` keeps the last values; ``uniform`` splits the series into equal
    stretches and keeps the value in each that is furthest from the mean, or one
    that is not finite."""
    if len(values) <= width:
        return list(values)

    if sampling == "tail":
        return list(values[-width:])

    if sampling == "uniform":
        n = len(values)
        finite = [v for v in values if isfinite(v)]
        mean = sum(v / len(finite) for v in finite)  # a sum first could overflow
        return [
            max(
                values[i * n // width : (i + 1) * n // width],
                key=lambda v: abs(v - mean) if isfinite(v) else inf,
            )
            for i in range(width)
        ]

    raise ContractError(f"Unknown sampling strategy: {sampling}")


def _map_to_chars(values: Sequence[float], chars: Sequence[str], *, lo: float, hi: float) -> str:
    if not values:
        return ""

    num_levels = len(chars)
    if num_levels <= 0:
        return ""

    out: list[str] = []
    for v in values:
        if not isfinite(v):
            out.append(GAP)
            continue
        out.append(chars[int(fraction(v, lo, hi) * (num_levels - 1))])

    return "".join(out)
