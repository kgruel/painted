"""Nested data whose leaves can be found again in rendered text."""

from __future__ import annotations

from collections import namedtuple
from dataclasses import dataclass
from typing import Any

from hypothesis import strategies as st


@dataclass
class Point:
    x: Any
    y: Any


Pair = namedtuple("Pair", "a b")

# Leaves too long to be taken for an index, a count or a key, so rendered text can be
# searched for them.
marked_leaves = st.integers(10**6, 10**9)
nested_data = st.recursive(
    marked_leaves,
    lambda children: st.one_of(
        st.dictionaries(st.sampled_from("abcd"), children, min_size=1),
        st.lists(children, max_size=4),
        st.lists(children, max_size=4).map(tuple),
        st.frozensets(marked_leaves, max_size=4),
        st.builds(Point, children, children),
        st.builds(Pair, children, children),
    ),
    max_leaves=12,
)


def _buried(data: Any, beside: list[int]) -> Any:
    for leaf in beside:
        data = {"a": data, "b": leaf}
    return data


deep_data = st.builds(_buried, nested_data, st.lists(marked_leaves, min_size=2, max_size=7))


def children_of(value: Any) -> list[Any]:
    match value:
        case int():
            return []
        case Point():
            return [value.x, value.y]
        case dict():
            return list(value.values())
        case _:
            return list(value)


def leaves_of(value: Any) -> list[int]:
    if isinstance(value, int):
        return [value]
    return [leaf for child in children_of(value) for leaf in leaves_of(child)]
