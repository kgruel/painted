#!/usr/bin/env python3
"""Host monitor — one dataset across the fidelity spectrum.

A host's vitals (cpu/mem/disk/net) rendered at every zoom through run_cli.
The same data and the same render function; the flag picks the surface — the
code never switches on a mode. Bars are colored by *severity* through the
ambient Palette, so the look follows `use_palette()` (DEFAULT → named colors,
PAINTED → vivid hues, MONO → modifiers). ``Vitals`` is a picture of them, so
``paint(Vitals(data))`` draws the same thing without a command line.

    uv run demos/patterns/monitor.py -q     # worst-first, one line
    uv run demos/patterns/monitor.py        # labeled severity bars
    uv run demos/patterns/monitor.py -vv    # bars + per-metric detail
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from painted import Block, Fidelity, Picture, Style, join_horizontal, join_vertical, truncate
from painted.cli import run_cli
from painted.views import current_palette


# --- Data: a host's vitals, as percentages ---

SAMPLE: dict[str, int] = {"cpu": 67, "mem": 82, "disk": 45, "net": 23}

# A later tick — a few metrics drifted. Used to show --live as a *different*
# frame from the one-shot print (only the changed cells repaint).
SAMPLE_LIVE: dict[str, int] = {"cpu": 73, "mem": 78, "disk": 45, "net": 41}


def _severity(value: int) -> str:
    """Map a 0–100 metric to a semantic Palette role name."""
    if value >= 80:
        return "error"
    if value >= 65:
        return "warning"
    if value >= 40:
        return "success"
    return "accent"


def _role(name: str) -> Style:
    return getattr(current_palette(), name)


# --- Zoom 0: worst-first, one line ---


def render_minimal(data: dict[str, int], width: int | None) -> Block:
    worst = max(data, key=lambda k: data[k])
    line = join_horizontal(
        Block.text(
            f"{worst} {data[worst]}%", _role(_severity(data[worst])).merge(Style(bold=True))
        ),
        Block.text("   ", Style()),
        Block.text(
            "  ".join(f"{k} {v}%" for k, v in data.items() if k != worst),
            Style(dim=True),
        ),
    )
    return truncate(line, width) if width is not None else line


# --- Zoom 1: labeled severity bars ---

# The bar cap: how wide a severity bar grows when no width is offered (a
# pipe's natural sizing) — the same ceiling the width-bounded case already
# clamps toward, not a resurrected terminal-fallback guess.
_BAR_CAP = 28


def _bar_row(label: str, value: int, label_w: int, bar_w: int) -> Block:
    filled = round(value / 100 * bar_w)
    return join_horizontal(
        Block.text(label.rjust(label_w) + " ", Style(dim=True)),
        Block.text("█" * filled, _role(_severity(value))),
        Block.text("░" * (bar_w - filled), Style(dim=True)),
        Block.text(f" {value:3d}%", Style(dim=True)),
    )


def render_standard(data: dict[str, int], width: int | None) -> Block:
    label_w = max(len(k) for k in data)
    bar_w = _BAR_CAP if width is None else max(8, min(_BAR_CAP, width - label_w - 8))
    block = join_vertical(*(_bar_row(k, v, label_w, bar_w) for k, v in data.items()))
    return truncate(block, width) if width is not None else block


# --- Zoom 2+: bars + per-metric detail ---

_STATUS = {"error": "critical", "warning": "elevated", "success": "nominal", "accent": "idle"}


def render_verbose(data: dict[str, int], width: int | None) -> Block:
    label_w = max(len(k) for k in data)
    bar_w = _BAR_CAP if width is None else max(8, min(_BAR_CAP, width - label_w - 12))
    rows: list[Block] = [Block.text("host vitals", Style(bold=True)), Block.text("", Style())]
    for k, v in data.items():
        role = _severity(v)
        rows.append(_bar_row(k, v, label_w, bar_w))
        rows.append(
            join_horizontal(
                Block.text(" " * (label_w + 1), Style()),
                Block.text(_STATUS[role], _role(role)),
                Block.text("  ·  threshold 80%  ·  sampled 60s", Style(dim=True)),
            )
        )
    block = join_vertical(*rows)
    return truncate(block, width) if width is not None else block


# --- The picture: what paint(), run_cli and a Surface all draw ---


@dataclass(frozen=True)
class Vitals(Picture):
    """A host's vitals as severity bars, one line at -q and with detail from -v."""

    data: dict[str, int]

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        if fidelity.depth <= 0:
            return render_minimal(self.data, width)
        if fidelity.depth >= 2:
            return render_verbose(self.data, width)
        return render_standard(self.data, width)


# --- run_cli integration ---


def _fetch() -> dict[str, int]:
    return dict(SAMPLE)


def _render(data: dict[str, int], fidelity: Fidelity, width: int | None) -> Block:
    return Vitals(data).block(width, fidelity)


def main() -> int:
    return run_cli(
        sys.argv[1:],
        picture=Vitals,
        fetch=_fetch,
        description=__doc__,
        prog="monitor.py",
    )


if __name__ == "__main__":
    sys.exit(main())
