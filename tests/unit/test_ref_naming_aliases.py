"""The old names for refs still work, and each says so where it was called.

Removed at 1.0 with the aliases themselves.
"""

from __future__ import annotations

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


def test_a_right_half_pickled_as_a_space_loads_as_one() -> None:
    wide = Block.text("日 a", S, ref="r")
    buffer = Buffer(4, 1)
    wide.paint(buffer)
    for value, held in ((wide, "_rows"), (buffer, "_cells")):
        _, slots = value.__reduce_ex__(2)[2]
        row = [Cell("日", S), Cell(" ", S), Cell(" ", S), Cell("a", S)]
        old = object.__new__(type(value))
        old.__setstate__((None, {**slots, held: (tuple(row),) if held == "_rows" else row}))
        assert getattr(old, held) == getattr(value, held)


def test_pickles_load_with_the_old_names_and_the_new() -> None:
    buffer = Buffer(2, 1)
    buffer.put_ref(0, 0, "x", S, "r")
    block = Block([ROW], 2, ref="r", refs=[["x", None]])
    for value in (block, buffer):
        _, slots = value.__reduce_ex__(2)[2]
        renamed = {{"ref": "id", "_refs": "_ids"}.get(k, k): v for k, v in slots.items()}
        old = object.__new__(type(value))
        old.__setstate__((None, renamed))
        for copy in (old, pickle.loads(pickle.dumps(value))):
            for name in type(value).__slots__:
                assert getattr(copy, name) == getattr(value, name)
