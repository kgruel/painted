"""Consumer additions keep their return types through the taught lazy facades.

Checked by ty, never executed. List normalization is a runtime defense; the
existing tuple annotations still describe stored state, not a widened constructor.
"""

from typing import assert_type

from painted import Chart, Flame, Table, Tree, draw
from painted.core.block import Block
from painted.core.span import Line, Span
from painted.views import Table as ViewsTable


def _typecheck() -> None:
    assert_type(Block.text("hi"), Block)
    assert_type(Line((Span("hi"),)), Line)
    assert_type(Table([{"a": 1}]), Table)
    assert_type(Table([{"a": 1}], columns=["a"], more=["b"]).block(20), Block)
    assert_type(ViewsTable([{"a": 1}]).block(), Block)
    assert_type(Tree({}).block(), Block)
    assert_type(Chart([1]).block(), Block)
    assert_type(Flame({}).block(), Block)
    assert_type(draw(1), Block)
