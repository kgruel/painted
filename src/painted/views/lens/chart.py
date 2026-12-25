"""Chart lens: text-based visualizations for numeric data."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from math import inf, isfinite, nan
from typing import TYPE_CHECKING, Any

from ..._sparkline_core import fraction, sparkline_text
from ...core._row_ops import row_text, tiled
from ...core._text_width import display_width, truncate_count, truncate_ellipsis
from ...core.block import Block
from ...core.cell import Style
from ...core.compose import join_vertical
from ._records import text_of, whole_items

if TYPE_CHECKING:
    from ...core.fidelity import Fidelity
    from ...icon_set import IconSet


def _get_chart_icons(icons: IconSet | None) -> tuple[str | tuple[str, ...], str, str]:
    """Get chart characters from icons or ambient defaults."""
    from ...icon_set import current_icons

    ic = icons or current_icons()
    return ic.sparkline, ic.bar_fill, ic.bar_empty


def chart_lens(
    data: Any,
    zoom: int,
    width: int | None = None,
    *,
    icons: IconSet | None = None,
    fidelity: Fidelity | None = None,
) -> Block:
    """Render numeric data as text-based charts.

    Supports:
    - List of numbers: sequence chart (sparkline or bars)
    - Dict {label: number}: labeled chart
    - Single number: a sequence of one

    Zoom levels:
    - 0: Summary stats (count, range)
    - 1: Inline sparkline
    - 2: Stats + sparkline, then the labels in order if the data has them
    - 3+: One labeled horizontal bar per value

    Bars are drawn from zero on one shared scale: a negative value extends left of
    the zero column, a positive one right. Sparklines run from the lowest value to
    the highest; with more values than columns, each column shows the value in its
    stretch furthest from the mean, so a lone spike survives. Values print without a
    unit; put one in the label.

    A NaN, an infinity, or an entry that is not a number has no height: it shows as
    "?" in a sparkline and as an empty stretch beside ``nan`` or ``inf`` among bars,
    and the stats count it.

    Args:
        data: Numeric data in supported format.
        zoom: Zoom level (0-3).
        width: Columns to fill exactly. A chart has no width of its own, so None is 80.
        icons: Optional IconSet override (uses ambient if None).

    Returns:
        Block with rendered chart.
    """
    width = 80 if width is None else width
    if width <= 0:
        return Block.empty(0, 1)

    values, labels = _chart_extract(data)
    spark_chars, bar_filled, bar_empty = _get_chart_icons(icons)

    if not values:
        return Block.text("(no data)", Style(), width=width)

    if zoom <= 0:
        # Stats only
        return _chart_stats(values, width)

    if zoom == 1:
        # Sparkline only
        return _chart_sparkline_themed(values, width, spark_chars)

    if zoom == 2:
        # Stats + sparkline
        stats = _chart_stats(values, width)
        sparkline = _chart_sparkline_themed(values, width, spark_chars)
        if labels is None:
            return join_vertical(stats, sparkline)
        count = f"{len(labels)} labels"
        fit = whole_items(labels, ", ", width)
        names = ", ".join(labels[: fit[0]]) + fit[1] if fit else ""
        return join_vertical(
            stats, sparkline, Block.text(names or truncate_count(count, width), width=width)
        )

    # zoom >= 3: labeled bars
    return _chart_bars_themed(values, labels, width, bar_filled, bar_empty)


def _chart_extract(data: Any) -> tuple[list[float], list[str] | None]:
    """Extract (values, labels) from various data formats."""
    # Dict with numeric values
    if isinstance(data, dict):
        labels = []
        values = []
        for k, v in data.items():
            labels.append(text_of(k))
            values.append(_number(v))
        return (values, labels) if _any_number(data.values()) else ([], None)

    # List/tuple of numbers
    if isinstance(data, (list, tuple)):
        values = [_number(item) for item in data]
        return (values if _any_number(data) else []), None

    # Single number
    if isinstance(data, (int, float)):
        return [_number(data)], None

    return [], None


def _number(value: Any) -> float:
    try:
        return float(value) if isinstance(value, (int, float)) else nan
    except OverflowError:
        return inf if value > 0 else -inf


def _any_number(items: Iterable[Any]) -> bool:
    return any(isinstance(item, (int, float)) for item in items)


def _chart_stats(values: list[float], width: int) -> Block:
    """Render summary statistics."""
    n = len(values)
    finite = [v for v in values if isfinite(v)]
    if not finite:
        text = f"[{n} values, none finite]"
    else:
        lo, hi = min(finite), max(finite)
        spread = f"all {lo:.4g}" if lo == hi else f"{lo:.4g}\u2013{hi:.4g}"
        rest = f", {n - len(finite)} not finite" if len(finite) < n else ""
        text = f"[{n} values, {spread}{rest}]"

    return Block.text(truncate_count(text, width), Style(), width=width)


def _chart_sparkline_themed(values: list[float], width: int, spark_chars: Sequence[str]) -> Block:
    """Render an inline sparkline with themed characters."""
    if not values:
        return Block.empty(width, 1)

    text = sparkline_text(
        values,
        width,
        chars=spark_chars,
        sampling="uniform",
        range_source="all",
        pad_left=False,
        pad_char=" ",
    )
    return Block.text(text, Style(), width=width)


def _chart_bars_themed(
    values: list[float],
    labels: list[str] | None,
    width: int,
    bar_filled: str,
    bar_empty: str,
) -> Block:
    """Render horizontal bars with themed characters."""
    if not values:
        return Block.empty(width, 1)

    # Generate labels if not provided
    if labels is None:
        labels = [str(i) for i in range(len(values))]

    # Calculate column widths
    max_label = max(display_width(lbl) for lbl in labels)
    label_col = min(max_label + 1, width // 3)  # cap at 1/3 of width

    texts = [f"{val:.4g}" for val in values]
    value_col = max(6, max(map(len, texts)) + 1)
    bar_width = width - label_col - value_col

    if bar_width < 2:
        # Not enough room for bars, just show values
        rows = []
        for lbl, val_text in zip(labels, texts):
            text = f"{lbl}: {val_text}"
            rows.append(Block.text(truncate_ellipsis(text, width), Style(), width=width))
        return join_vertical(*rows)

    scale = [0.0, *(val for val in values if isfinite(val))]
    lo, hi = min(scale), max(scale)
    zero = round(fraction(0.0, lo, hi) * bar_width)

    rows = []
    for lbl, val, val_text in zip(labels, values, texts):
        # Label column (right-padded)
        truncated = truncate_ellipsis(lbl, label_col - 1)
        pad_needed = label_col - display_width(truncated)
        lbl_text = truncated + " " * max(0, pad_needed)

        if isfinite(val):
            end = round(fraction(val, lo, hi) * bar_width)
            left, right = min(zero, end), max(zero, end)
            parts = (bar_empty, left), (bar_filled, right - left), (bar_empty, bar_width - right)
            bar = "".join([row_text(tiled(char, columns, Style())) for char, columns in parts])
        else:
            bar = " " * bar_width

        text = lbl_text + bar + val_text.rjust(value_col)
        # Block.text truncates width-aware to `width`; a codepoint slice here
        # ([:width]) would drop trailing content for emoji/combining-mark labels
        # where len(text) > display width.
        rows.append(Block.text(text, Style(), width=width))

    return join_vertical(*rows)
