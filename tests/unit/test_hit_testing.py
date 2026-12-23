"""A ref follows what it names through layout, so a click finds what was drawn there."""

import pytest

from painted import Block, Line, Span, border, join_horizontal, join_vertical, pad, truncate, vslice
from painted.tui import Buffer
from painted.views import Column, ListState, TableState, list_view, table

A, B = Block.text("AA", ref="a"), Block.text("BB", ref="b")
LINE_A, LINE_B = Line((Span("AA", ref="a"),)), Line((Span("BB", ref="b"),))


@pytest.mark.parametrize(
    ("block", "refs"),
    [
        (join_horizontal(A, B, gap=1), ["aa bb"]),
        (pad(A, left=1, right=1, top=1), ["aaaa", "aaaa"]),
        (border(A), ["aaaa", "aaaa", "aaaa"]),
        (border(A, ref="b"), ["bbbb", "baab", "bbbb"]),
        (truncate(A, 1), ["a"]),
        (vslice(join_vertical(A, B), 1, 1), ["bb"]),
        (list_view(ListState(), [LINE_A, LINE_B], 2), ["  aa", "  bb"]),
        (
            table(TableState(), [Column(LINE_A, 3), Column(LINE_B)], [[LINE_B, LINE_A]], 1),
            ["aa  bb", " " * 6, "bb  aa"],
        ),
    ],
    ids=["join", "pad", "border", "border with its own ref", "truncate", "vslice", "list", "table"],
)
def test_each_place_answers_with_the_ref_drawn_there(block: Block, refs: list[str]) -> None:
    buffer = Buffer(block.width + 1, block.height + 1)
    block.paint(buffer.region(1, 1, block.width, block.height), 0, 0)
    hits = [[buffer.hit(x, y) or " " for x in range(buffer.width)] for y in range(buffer.height)]
    assert ["".join(row) for row in hits] == [" " * buffer.width, *(" " + row for row in refs)]
