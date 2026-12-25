"""Data that says nothing of itself is written out: no chart or tree stands in for it."""

from __future__ import annotations

import io
import re

from hypothesis import given
from hypothesis import strategies as st

from painted import paint

from tests.property.strategies import fewer_examples, nested_data


@fewer_examples
@given(nested_data(numbers=True))
def test_every_number_is_written_out(data):
    out = io.StringIO()
    paint(data, depth=3, file=out)
    assert sorted(re.findall(r"\d+", out.getvalue())) == sorted(re.findall(r"\d+", repr(data)))


@fewer_examples
@given(st.none() | st.booleans() | st.integers() | st.floats() | st.text(), st.integers(0, 3))
def test_a_value_with_no_structure_is_printed_as_print_would(value, depth):
    ours, theirs = io.StringIO(), io.StringIO()
    paint(value, depth=depth, file=ours)
    print(value, file=theirs)
    assert ours.getvalue() == theirs.getvalue()
