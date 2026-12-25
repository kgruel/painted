"""One record at each depth: its fields, what they hold a level at a time, and never the one
its class keeps to itself."""

from __future__ import annotations

import dataclasses

from painted import Fidelity, draw, join_vertical

_WIDTH = 32


@dataclasses.dataclass
class _Account:
    user: str
    roles: list
    secret: str = dataclasses.field(repr=False)  # declared suppression
    active: bool = True


_FIXTURE = _Account(user="alice", roles=["admin", "ops"], secret="hunter2", active=True)


def test_a_record_at_each_depth(appearance) -> None:
    blocks = [draw(_FIXTURE, _WIDTH, Fidelity(depth)) for depth in range(4)]
    appearance.assert_block(join_vertical(*blocks), "depths")
