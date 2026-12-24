"""What a class says its fields mean, as `paint()` and a table draw it: the word has the style
its sense stands for, and the padding, the separators and a word the class doesn't have have none."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from painted import Block, join_vertical
from painted.meaning import Bytes, Words, bad, good, loud, plain, quiet, warn
from painted.views import table_lens
from painted.views.lens.shape import transcribe


class State(Words):
    ok = good
    degraded = warn
    down = bad
    idle = plain
    draining = loud
    retired = quiet


@dataclass
class Service:
    name: str
    state: State | str
    memory: Bytes
    latency: timedelta


_FOUND = [
    Service(name, state, Bytes(memory), timedelta(milliseconds=ms))
    for name, state, memory, ms in [
        ("api", State.ok, 412_000_000, 12),
        ("billing", State.degraded, 1_900_000_000, 340),
        ("search", State.down, 0, 65_000),
        ("cron", State.idle, 5_000, 0),
        ("queue", State.draining, 96_000_000, 1_200),
        ("legacy", State.retired, 1_024, 7_500_000),
        ("odd", "exploded", 1, 1),
    ]
]


def test_what_a_class_means(appearance) -> None:
    gap = Block.empty(1, 1)
    blocks = [transcribe(_FOUND[1], 2, 40), gap, transcribe(_FOUND, 2, 70), gap]
    appearance.assert_block(join_vertical(*blocks, table_lens(_FOUND, 1, 50)), "service")
