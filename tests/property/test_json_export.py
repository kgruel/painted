"""``--json`` prints what was fetched, whatever its shape, or an error in the same form."""

from __future__ import annotations

import json
import threading

from hypothesis import given
from hypothesis import strategies as st

from tests.cli_run import run
from tests.property.strategies import Row, fewer_examples, nested_data


def _plain(value):
    if isinstance(value, Row):
        return {"left": _plain(value.left), "right": _plain(value.right)}
    if isinstance(value, dict):
        return {key: _plain(each) for key, each in value.items()}
    return [_plain(each) for each in value] if isinstance(value, (list, tuple)) else value


@fewer_examples
@given(nested_data())
def test_records_are_objects_at_any_depth(data):
    ran = run(["--json"], fetch=lambda: data)
    assert (ran.code, json.loads(ran.out), ran.err) == (0, _plain(data), "")


@fewer_examples
@given(nested_data(), st.sampled_from(["lock", "tuple key", "cycle"]))
def test_what_json_cannot_hold_never_leaves_half_an_answer(data, kind):
    lock = threading.Lock()
    cycle: dict = {}
    cycle["self"] = cycle
    odd = {"lock": lock, "tuple key": {(1, 2): 3}, "cycle": cycle}[kind]
    ran = run(["--json"], fetch=lambda: [data, Row(data, odd)])
    if kind == "lock":  # it is shown as text, and hides nothing beside it
        shown = {"left": _plain(data), "right": str(lock)}
        assert (ran.code, json.loads(ran.out)) == (0, [_plain(data), shown])
    else:
        assert (ran.code, ran.out, [*json.loads(ran.err)]) == (1, "", ["error"])
