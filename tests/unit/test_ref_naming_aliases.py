"""The old names for refs still work, and each says so where it was called.

Removed at 1.0 with the aliases themselves.
"""

from __future__ import annotations

import copy
import pickle
import warnings

import pytest

from painted import Block, Cell, Style, border
from painted.core import Buffer, Code, ContractError

from tests.property.strategies import grid

S = Style()
HI = Block.text("hi", ref="r")
ROW = [Cell("a", S), Cell("b", S)]


def put(method: str, *, in_view: bool) -> list[str | None]:
    buffer = Buffer(2, 1)
    getattr(buffer.region(0, 0, 2, 1) if in_view else buffer, method)(1, 0, "x", S, "r")
    return [buffer.hit(0, 0), buffer.hit(1, 0)]


ALIASES = {
    "Block.text(id=)": (lambda: Block.text("hi", id="r"), lambda: HI),
    "Block.column(id=)": (
        lambda: Block.column([("hi", S)], id="r"),
        lambda: Block.column([("hi", S)], ref="r"),
    ),
    "Block.empty(id=)": (lambda: Block.empty(3, 2, id="r"), lambda: Block.empty(3, 2, ref="r")),
    "border(id=)": (lambda: border(HI, id="f"), lambda: border(HI, ref="f")),
    "Block(id=": (lambda: Block([ROW], 2, id="r"), lambda: Block([ROW], 2, ref="r")),
    "Block(id=, ids=)": (
        lambda: Block([ROW], 2, ids=[["x", None]]),
        lambda: Block([ROW], 2, refs=[["x", None]]),
    ),
    "Block.id": (lambda: HI.id, lambda: HI.ref),
    "Block.cell_id": (lambda: HI.cell_id(1, 0), lambda: HI.cell_ref(1, 0)),
    "Buffer.put_id": (lambda: put("put_id", in_view=False), lambda: put("put_ref", in_view=False)),
    "BufferView.put_id": (
        lambda: put("put_id", in_view=True),
        lambda: put("put_ref", in_view=True),
    ),
    "Code(ref=)": (lambda: Code(ref="py:x"), lambda: Code(src="py:x")),
}


@pytest.mark.parametrize("name", ALIASES)
def test_the_old_name_does_the_same_and_warns_its_caller(name: str) -> None:
    old, new = ALIASES[name]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        wanted = new()
    with pytest.warns(DeprecationWarning) as warned:
        got = old()
    assert [str(w.message).startswith(name) for w in warned] == [True]
    assert warned[0].filename == __file__
    if isinstance(wanted, Block):
        assert (grid(got), got.ref) == (grid(wanted), wanted.ref)
    else:
        assert got == wanted


@pytest.mark.parametrize(
    "both",
    [
        lambda: Block.text("hi", ref="new", id="old"),
        lambda: Block([[]], 0, ref="new", id="old"),
        lambda: Block([[]], 0, refs=[[]], ids=[[]]),
        lambda: border(HI, ref="new", id="old"),
        lambda: Code(src="new", ref="old"),
    ],
)
def test_both_names_at_once_are_refused(both) -> None:
    with pytest.raises(ContractError, match="not both"):
        both()


RED = Style(fg="red")


@pytest.mark.parametrize(
    "before, after",
    [  # rows as painted 0.15 could hold them, and the character of each cell once loaded
        ([("日", S, "r"), (" ", S, "r"), (" ", S, None), ("a", S, None)], ["日", "", " ", "a"]),
        ([("日", RED, "r"), (" ", S, None), ("a", S, None), ("b", S, None)], ["日", "", "a", "b"]),
        ([("日", RED, "r"), ("x", S, None), ("本", S, None), (" ", S, None)], [" ", "x", "本", ""]),
        ([(" ", S, None), ("b", S, None), ("c", S, None), ("日", RED, "r")], [" ", "b", "c", " "]),
        ([("", RED, "r"), ("a", S, None), ("", S, None), ("b", S, None)], [" ", "a", " ", "b"]),
        ([("日", RED, "r"), ("", RED, "r"), ("", S, None), ("b", S, None)], ["日", "", " ", "b"]),
    ],
)
def test_an_old_pickle_loads_whole_characters(before, after: list[str]) -> None:
    cells = [Cell(char, style) for char, style, _ in before]
    refs = [ref for *_, ref in before]
    block = object.__new__(Block)
    slots = {"width": 4, "height": 2, "ref": None}
    block.__setstate__((None, {**slots, "_rows": (tuple(cells),) * 2, "_refs": (tuple(refs),) * 2}))
    buffer = object.__new__(Buffer)
    size = {"width": 4, "height": 2}
    buffer.__setstate__((None, {**size, "_cells": cells * 2, "_refs": refs * 2}))

    painted = Buffer(4, 2)
    Block([block.row(0), block.row(1)], 4, refs=block._refs).paint(painted)  # it is a valid row
    for x, char in enumerate(after):
        # A right half goes with its left; everything else is as it was.
        kept = before[x - 1 if char == "" else x]
        for y in (0, 1):
            assert buffer.get(x, y) == painted.get(x, y) == Cell(char, kept[1])
            assert buffer.hit(x, y) == painted.hit(x, y) == kept[2]


def test_a_copy_of_a_buffer_shares_nothing_with_it() -> None:
    buffer = Buffer(2, 1)
    buffer.put_ref(0, 0, "a", S, "r")
    other = copy.copy(buffer)
    other.put(0, 0, "z", S)
    assert (buffer.get(0, 0).char, buffer.hit(0, 0)) == ("a", "r")


def test_pickles_load_with_the_old_names_and_the_new() -> None:
    buffer = Buffer(2, 1)
    buffer.put_ref(0, 0, "x", S, "r")
    block = Block([ROW], 2, ref="r", refs=[["x", None]])
    for value in (block, buffer):
        _, slots = value.__reduce_ex__(2)[2]
        renamed = {{"ref": "id", "_refs": "_ids"}.get(k, k): v for k, v in slots.items()}
        old = object.__new__(type(value))
        old.__setstate__((None, renamed))
        for loaded in (old, pickle.loads(pickle.dumps(value))):
            for name in type(value).__slots__:
                assert getattr(loaded, name) == getattr(value, name)
