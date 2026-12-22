"""Collapsed stacks and Python profiles become nested costs that add up."""

from __future__ import annotations

from collections import Counter
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from painted.views import parse_collapsed, profile

stacks = st.lists(st.sampled_from("abc"), min_size=1, max_size=4)
counts = st.integers(0, 99)
noise = st.sampled_from(["", "   ", "main;render abc", "42"])


def total(costs: Any) -> int:
    return sum(map(total, costs.values())) if isinstance(costs, dict) else costs


def at(costs: Any, path: list[str]) -> Any:
    for name in path:
        costs = costs[name]
    return costs


@given(samples=st.lists(st.tuples(stacks, counts), max_size=9), junk=st.lists(noise))
def test_every_sample_is_counted_in_each_of_its_callers(samples, junk) -> None:
    text = "\n".join([f"  {';'.join(stack)} {count}  " for stack, count in samples] + junk)
    costs, expected = parse_collapsed(text), Counter()
    for stack, count in samples:
        for depth in range(len(stack) + 1):
            expected[tuple(stack[:depth])] += count
    assert total(costs) == expected[()]
    for path, cost in expected.items():
        assert total(at(costs, [*path])) == cost


def test_a_frame_that_is_also_a_caller_keeps_its_own_cost_apart() -> None:
    tree = {"main": {"render": {"[self]": 10, "flush": 5}}}
    assert parse_collapsed("main;render 10\nmain;render;flush 5") == tree
    assert parse_collapsed("main;render;flush 5\nmain;render 10") == tree


def program(source: str, filename: str) -> dict[str, Any]:
    scope: dict[str, Any] = {}
    exec(compile(source, filename, "exec"), scope)
    return scope


SPIN = "sum(range(300))"


def names(costs: Any) -> set[str]:
    if not isinstance(costs, dict):
        return set()
    return {*costs}.union(*map(names, costs.values())) - {"[self]"}


def test_a_profile_nests_each_function_under_its_caller() -> None:
    source = f"""
def leaf(): return {SPIN}
def loop(n): return n and loop(n - 1)
def top(): return leaf() + leaf() + loop(3) + {SPIN}
"""
    with profile(module="spin.py") as result:
        program(source, "spin.py")["top"]()
    (found,) = result
    assert found.total_time > 0 and found.call_count >= 7
    top = found.flame_dict["top"]
    assert set(top) == {"leaf", "loop", "[self]"}
    assert isinstance(top["leaf"], float) and top["loop"].keys() == {"[self]"}


def test_a_profile_keeps_the_costliest_and_tells_namesakes_apart() -> None:
    inner = program(f"def run(): return {SPIN}", "/x/a.py")["run"]
    outer = program(f"def run(inner): return inner() + {SPIN}", "/x/b.py")["run"]
    with profile(module="/x/") as result:
        outer(inner)
    assert names(result[0].flame_dict) == {"a.py:run", "b.py:run"}
    with profile(module="/x/", top_n=1) as result:
        outer(inner)
    assert names(result[0].flame_dict) == {"run"}
    with profile(module="no such file") as result:
        outer(inner)
    assert result[0].flame_dict == {}
