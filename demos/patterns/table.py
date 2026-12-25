#!/usr/bin/env python3
"""Table — a row for each of your records, grown from fixed columns to a responsive layout.

``Table(services)`` has a column for each field. ``columns=`` picks and orders them, and a
``Column`` says more where a name isn't enough: a width that is a number, ``AUTO`` (what is
in it) or ``Fill()`` (a share of the room that's left), with ``min_width`` and ``max_width``.
The last step is yours: pick the columns that are worth their room at this width.

    uv run demos/patterns/table.py -q     # fixed columns are cut off; chosen ones fit
    uv run demos/patterns/table.py        # fixed → AUTO → Fill → responsive
    uv run demos/patterns/table.py -v     # the responsive table at several widths
    uv run demos/patterns/table.py -vv    # + clamps, weights, ellipsis side, wide chars

Interactive — press ←/→ to resize and watch columns come and go:

    uv run demos/patterns/table.py -i
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass

from painted import (
    ROUNDED,
    Block,
    Fidelity,
    Style,
    border,
    join_horizontal,
    join_vertical,
    print_block,
)
from painted.cli import CliContext, OutputMode, run_cli
from painted.meaning import Bytes, Words, bad, good, loud, quiet, warn
from painted.tui import Surface
from painted.views import AUTO, Column, EllipsisSide, Fill, Table, current_palette


# =============================================================================
# Sample data — a service inventory with a story (one failure, one blocked job)
# =============================================================================


class Status(Words):
    success = good
    running = loud
    failed = bad
    degraded = warn
    queued = quiet


@dataclass(frozen=True)
class Service:
    name: str
    status: Status
    kind: str
    size: Bytes
    notes: str


SAMPLE: list[Service] = [
    Service("api-gateway", Status.success, "service", Bytes(13_000_000), "2 of 3 replicas ready"),
    Service("auth", Status.success, "service", Bytes(8_500_000), "healthy"),
    Service("worker-scheduler", Status.running, "daemon", Bytes(31_500_000), "queue depth 142"),
    Service(
        "payments-api",
        Status.failed,
        "service",
        Bytes(19_600_000),
        "rollout timed out: ImagePullBackOff",
    ),
    Service(
        "cache",
        Status.degraded,
        "store",
        Bytes(262_144),
        "evicting cold keys; hit rate 71%",
    ),
    Service("cron-billing", Status.queued, "job", Bytes(0), "blocked on payments-api deploy"),
]


# =============================================================================
# The responsive table — columns by priority, Fill columns for the slack
# =============================================================================

# Name and status are always there. The others appear once there is room for them.
_COLUMNS: list[tuple[int, Column]] = [
    (0, Column("name", width=Fill(1))),
    (0, Column("status")),
    (48, Column("kind")),
    (44, Column("size")),
    (64, Column("notes", width=Fill(2))),
]


def _active(width: int) -> list[Column]:
    return [column for least, column in _COLUMNS if width >= least]


def _names(width: int) -> str:
    return " ".join(column.name for column in _active(width))


def render_adaptive(data: list[Service], width: int) -> Block:
    return Table(data, columns=_active(width)).block(width)


def _label(text: str) -> Block:
    return Block.text(text, Style(bold=True))


def _caption(text: str) -> Block:
    return Block.text(text, Style(dim=True))


def _spacer() -> Block:
    return Block.text("", Style())


def _section(title: str, caption: str, *bodies: Block) -> Block:
    return join_vertical(_label(title), _caption(caption), _spacer(), *bodies)


# =============================================================================
# The ladder — one table, four steps, each only adding to the columns
# =============================================================================

_FIXED = [
    Column("name", width=18),
    Column("status", width=8),
    Column("size", width=7),
    Column("notes", width=24),
]


def _step_fixed(data: list[Service], width: int) -> Block:
    return _section(
        "0 · fixed widths",
        "every column a number: too narrow a budget cuts columns off",
        Table(data, columns=_FIXED).block(width),
    )


def _step_auto(data: list[Service]) -> Block:
    return _section(
        "1 · AUTO",
        "names alone: each column as wide as what is in it",
        Table(data, columns=["name", "status", "size", "notes"]).block(),
    )


def _step_fill(data: list[Service], width: int) -> Block:
    columns = ["name", "status", "size", Column("notes", width=Fill())]
    return _section(
        "2 · Fill",
        "notes = Fill() takes the room that is left",
        Table(data, columns=columns).block(width),
    )


def _step_responsive(data: list[Service], wide: int, narrow: int) -> Block:
    return _section(
        "3 · responsive",
        "leave out what matters least before it gets cramped",
        _caption(f"width = {wide}    columns: {_names(wide)}"),
        render_adaptive(data, wide),
        _spacer(),
        _caption(f"width = {narrow}    columns: {_names(narrow)}"),
        render_adaptive(data, narrow),
    )


# =============================================================================
# More of Column (deep zoom)
# =============================================================================


def _ref_clamps(data: list[Service], width: int) -> Block:
    columns = [
        Column("name", width=AUTO, max_width=8),
        Column("notes", width=Fill(), min_width=14),
    ]
    return _section(
        "min_width / max_width",
        "name is capped at 8; notes has at least 14",
        Table(data, columns=columns).block(width),
    )


def _ref_weights(width: int) -> Block:
    columns = [Column("one", width=Fill(1)), Column("two", width=Fill(2))]
    return _section(
        "weights",
        "two Fill columns share what is left 1 : 2",
        Table([["one share", "two shares"]], columns=columns).block(width),
    )


def _ref_ellipsis(width: int) -> Block:
    path = "/var/log/painted/deploys/payments-api/rollout.log"
    columns = [
        Column("end", width=Fill()),
        Column("start", width=Fill(), ellipsis_side=EllipsisSide.START),
    ]
    return _section(
        "ellipsis_side",
        "the end that is cut: START keeps the end of a path",
        Table([[path, path]], columns=columns).block(width),
    )


def _ref_wide_chars() -> Block:
    rows = [["api-gateway", "ok"], ["日本語サービス", "ok"], ["café-utils", "ok"], ["cache", "ok"]]
    return _section(
        "wide characters",
        "widths are columns of the terminal, not len()",
        Table(rows, columns=["name", "status"]).block(),
    )


# =============================================================================
# run_cli integration — one dataset, zoom selects how much of the ladder
# =============================================================================


def _fetch() -> list[Service]:
    return SAMPLE


# The width the ladder is shown at when none is offered, as in a pipe.
_NATURAL_BUDGET = 64


def _render(data: list[Service], fidelity: Fidelity, width: int | None) -> Block:
    z = fidelity.depth
    budget = _NATURAL_BUDGET if width is None else min(_NATURAL_BUDGET, width)
    narrow = min(34, budget)

    if z <= 0:
        return _section(
            "fixed widths and chosen columns",
            f"the same records, both at width {narrow}",
            _caption("fixed"),
            Table(data, columns=_FIXED).block(narrow),
            _spacer(),
            _caption("responsive"),
            render_adaptive(data, narrow),
        )

    sections = [
        _step_fixed(data, narrow),
        _step_auto(data),
        _step_fill(data, budget),
        _step_responsive(data, budget, narrow),
    ]
    if z >= 2:
        sections.append(
            _section(
                "the width ladder",
                "watch columns go, then text give way",
                *_width_ladder(data, (budget, 48, 36, 24)),
            )
        )
    if z >= 3:
        sections += [
            _ref_clamps(data, narrow),
            _ref_weights(narrow),
            _ref_ellipsis(budget),
            _ref_wide_chars(),
        ]
    return join_vertical(*sections, gap=2)


def _width_ladder(data: list[Service], widths: tuple[int, ...]) -> list[Block]:
    out: list[Block] = []
    for w in widths:
        out += [_caption(f"width = {w:>3}    columns: {_names(w)}"), render_adaptive(data, w)]
        out.append(_spacer())
    return out[:-1]


# =============================================================================
# Interactive surface — press ←/→ to resize and watch the table reflow
# =============================================================================

_MIN_W = 16


class TableSurface(Surface):
    """Resize the budget with ←/→ and watch columns drop and the Fill reflow."""

    def __init__(self, data: list[Service]):
        super().__init__()
        self._data = data
        self._term_w = 80
        self._term_h = 24
        self._sim_w = 56

    def layout(self, width: int, height: int) -> None:
        self._term_w = width
        self._term_h = height
        self._sim_w = max(_MIN_W, min(self._sim_w, width - 4))

    def _ruler(self) -> Block:
        bar_len = 36
        ref = max(self._sim_w, self._term_w - 4, 1)
        filled = max(0, min(bar_len, round(self._sim_w / ref * bar_len)))
        return join_horizontal(
            Block.text(f"  width {self._sim_w:>3}  ", Style(bold=True)),
            Block.text("█" * filled, current_palette().accent),
            Block.text("░" * (bar_len - filled), Style(dim=True)),
            Block.text(f"  {len(_active(self._sim_w))} cols", Style(dim=True)),
        )

    def render(self) -> None:
        if self._buf is None:
            return
        self._buf.fill(0, 0, self._term_w, self._term_h, " ", Style())
        active = _names(self._sim_w)
        body = join_vertical(
            Block.text(
                " table widths — resize live ", current_palette().accent.merge(Style(bold=True))
            ),
            _spacer(),
            self._ruler(),
            Block.text(f"  columns: {active}", Style(dim=True)),
            _spacer(),
            border(
                render_adaptive(self._data, self._sim_w),
                chars=ROUNDED,
                style=Style(dim=True),
                title="services",
                title_style=current_palette().accent,
            ),
            _spacer(),
            Block.text("  ←/→ resize    q quit", Style(dim=True)),
        )
        body.paint(self._buf, 0, 0)

    def on_key(self, key: str) -> None:
        if key == "q":
            self.quit()
        elif key in ("left", "-", "h"):
            self._sim_w = max(_MIN_W, self._sim_w - 2)
            self.mark_dirty()
        elif key in ("right", "+", "l"):
            self._sim_w = min(self._term_w - 4, self._sim_w + 2)
            self.mark_dirty()


def _handle_interactive(ctx: CliContext) -> int:
    data = SAMPLE
    if not ctx.is_tty:
        print_block(_render(data, ctx.fidelity, None), use_ansi=ctx.use_ansi)
        return 0
    asyncio.run(TableSurface(data).run())
    return 0


def main() -> int:
    return run_cli(
        sys.argv[1:],
        renderer=_render,
        fetch=_fetch,
        handlers={OutputMode.INTERACTIVE: _handle_interactive},
        description=__doc__,
        prog="table.py",
    )


if __name__ == "__main__":
    sys.exit(main())
