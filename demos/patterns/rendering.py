#!/usr/bin/env python3
"""Pictures — the same records as a table, a chart, a tree, and one of your own.

The types say how each value reads: ``degraded`` in the warning color, ``488M``, ``12ms``.
A picture says how they are arranged, and takes the width and the depth it is offered.

    uv run demos/patterns/rendering.py -q     # what there is, a line for each picture
    uv run demos/patterns/rendering.py        # all four
    uv run demos/patterns/rendering.py -v     # the table and the cards add latency
    uv run demos/patterns/rendering.py -vv    # every amount exactly
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import timedelta

from painted import (
    ROUNDED,
    Block,
    Chart,
    Fidelity,
    Picture,
    Style,
    Table,
    Tree,
    border,
    draw,
    join_responsive,
    join_vertical,
)
from painted.cli import run_cli
from painted.meaning import Bytes, Words, bad, good, warn


class State(Words):
    ok = good
    degraded = warn
    down = bad


@dataclass(frozen=True)
class Service:
    name: str
    region: str
    state: State
    memory: Bytes
    latency: timedelta


SERVICES = [
    Service("api-gateway", "eu", State.ok, Bytes(512_000_000), timedelta(milliseconds=12)),
    Service("billing", "eu", State.degraded, Bytes(1_900_000_000), timedelta(milliseconds=340)),
    Service("search", "us", State.ok, Bytes(910_000_000), timedelta(milliseconds=48)),
    Service("mailer", "us", State.down, Bytes(64_000_000), timedelta(seconds=72)),
]


@dataclass(frozen=True)
class Cards(Picture):
    """A picture of your own: a card for each service, as many to a row as fit."""

    data: list[Service]

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        if fidelity.depth == 0:
            up = sum(service.state is State.ok for service in self.data)
            return Block.text(f"{up} of {len(self.data)} ok", width=width)
        room = 80 if width is None else width
        cards = [_card(service, fidelity) for service in self.data]
        return join_responsive(*cards, available_width=room, gap=1)


def _card(service: Service, fidelity: Fidelity) -> Block:
    # draw() gives a value the words, units and colors the other pictures give it.
    facts = [draw(service.state, fidelity=fidelity), draw(service.memory, fidelity=fidelity)]
    if fidelity.depth >= 2:
        facts.append(draw(service.latency, fidelity=fidelity))
    content = join_vertical(Block.text(service.name, Style(bold=True)), *facts)
    return border(content, ROUNDED, Style(dim=True))


def _by_region(services: list[Service]) -> Tree:
    regions: dict[str, dict[str, State]] = {}
    for service in services:
        regions.setdefault(service.region, {})[service.name] = service.state
    return Tree(regions, name="regions")


def _fetch() -> list[Service]:
    return SERVICES


def _render(data: list[Service], fidelity: Fidelity, width: int | None) -> Block:
    pictures = [
        ("Table(services, more=['latency'])", Table(data, more=["latency"])),
        ("Chart(services, 'memory')", Chart(data, "memory")),
        ("Tree(by_region, name='regions')", _by_region(data)),
        ("Cards(services)", Cards(data)),
    ]
    return join_vertical(
        *(
            join_vertical(
                Block.text(title, Style(dim=True), width=width),
                picture.block(width, fidelity),
            )
            for title, picture in pictures
        ),
        gap=1,
    )


def main() -> int:
    return run_cli(
        sys.argv[1:],
        renderer=_render,
        fetch=_fetch,
        description=__doc__,
        prog="rendering.py",
    )


if __name__ == "__main__":
    sys.exit(main())
