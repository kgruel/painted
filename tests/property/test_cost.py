"""What an operation costs, counted and not timed.

The count is executed lines of Python, which is the same on a busy machine as on an idle
one. So these can hold a promise a stopwatch can't: work follows what is shown, not what
exists, and nothing grows faster than its input. Work inside one call to C, such as copying
a row that is a tuple, isn't counted.
"""

from __future__ import annotations

import io
import sys
from collections.abc import Callable

import pytest

from painted import Block, Line, Span, Style, border, join_horizontal, join_vertical, vslice
from painted.core.block import Wrap
from painted.core.buffer import Buffer
from painted.core.writer import Writer
from painted.views import (
    Column,
    DataExplorerState,
    Fill,
    ListState,
    TableState,
    chart_lens,
    data_explorer,
    list_view,
    shape_lens,
    table,
    table_lens,
    tree_lens,
)

N = 200
WINDOW = 20

Operation = Callable[[], object]


def lines_run(operation: Operation) -> int:
    count = 0

    def trace(frame: object, event: str, arg: object) -> object:
        nonlocal count
        count += event == "line"
        return trace

    operation()  # caches fill on the first run
    before = sys.gettrace()
    sys.settrace(trace)
    try:
        operation()
    finally:
        sys.settrace(before)
    return count


def text(rows: int) -> Block:
    return Block.text("\n".join(f"line {i}" for i in range(rows)), Style(), width=40)


def items(n: int) -> list[Line]:
    return [Line.plain(f"row {i} of some text") for i in range(n)]


def scrolled_list(n: int) -> Operation:
    state = ListState().with_count(n).move_to(n // 2).scroll_into_view(WINDOW)
    rows = items(n)
    return lambda: list_view(state, rows, WINDOW, width=40)


def scrolled_table(*columns: Column, width: int | None = None) -> Callable[[int], Operation]:
    def make(n: int) -> Operation:
        state = TableState().with_count(n).move_to(n // 2).scroll_into_view(WINDOW)
        rows = [[line] * len(columns) for line in items(n)]
        return lambda: table(state, list(columns), rows, WINDOW, width=width)

    return make


def scrolled_explorer(n: int) -> Operation:
    state = DataExplorerState(data=list(range(n))).with_visible(WINDOW)
    return lambda: data_explorer(state.move_down(), 40, WINDOW)


def painted_window(n: int) -> Operation:
    block, screen = text(n), Buffer(40, WINDOW)
    return lambda: block.paint(screen, 0, -n // 2)


def sliced(n: int) -> Operation:
    block = text(n)
    return lambda: vslice(block, n // 2, WINDOW)


HEAD = Line.plain("name")


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(scrolled_list, id="list_view"),
        pytest.param(scrolled_table(Column(HEAD, width=9)), id="table, fixed columns"),
        pytest.param(
            scrolled_table(Column(HEAD, width=9), Column(HEAD, width=Fill()), width=40),
            id="table, a column that fills",
        ),
        pytest.param(scrolled_explorer, id="data_explorer, scrolling"),
        pytest.param(painted_window, id="Block.paint into a window"),
        pytest.param(sliced, id="vslice"),
    ],
)
def test_a_window_costs_the_window(make: Callable[[int], Operation]) -> None:
    assert lines_run(make(10 * N)) <= 1.2 * lines_run(make(N))


def mapping(n: int) -> dict[str, object]:
    return {f"key {i}": {"value": i} for i in range(n)}


def records(n: int) -> list[dict[str, object]]:
    return [{"id": i, "name": f"row {i}"} for i in range(n)]


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda n: lambda: text(n), id="Block.text"),
        pytest.param(
            lambda n: lambda: Block.text("some words " * n, Style(), width=40, wrap=Wrap.WORD),
            id="word wrap",
        ),
        pytest.param(lambda n: lambda: join_vertical(*[text(1)] * n), id="join_vertical"),
        pytest.param(lambda n: lambda: join_horizontal(*[text(1)] * n), id="join_horizontal"),
        pytest.param(lambda n: lambda: border(text(n)), id="border"),
        pytest.param(scrolled_table(Column(HEAD)), id="table, sized to its content"),
        pytest.param(lambda n: lambda: tree_lens(mapping(n), 3, 60), id="tree_lens"),
        pytest.param(
            lambda n: lambda: chart_lens({f"k{i}": i for i in range(n)}, 3, 60), id="chart_lens"
        ),
        pytest.param(lambda n: lambda: shape_lens(records(n), 3, 60), id="shape_lens"),
        pytest.param(lambda n: lambda: table_lens(records(n), 2, 60), id="table_lens"),
    ],
)
def test_nothing_grows_faster_than_its_input(make: Callable[[int], Operation]) -> None:
    assert lines_run(make(10 * N)) <= 12 * lines_run(make(N))


@pytest.mark.parametrize("text", ["हिन्दी में ", "é la carte ", "some words "])
@pytest.mark.parametrize("wrap", [Wrap.NONE, Wrap.ELLIPSIS])
@pytest.mark.parametrize("spans", [1, 2])
def test_a_cut_costs_what_is_shown(text: str, wrap: Wrap, spans: int) -> None:
    """However long the line is that it cuts."""

    def cut(n: int) -> int:
        line = Line((Span("log "), Span(text * n, Style(bold=True)))[-spans:])
        return lines_run(lambda: line.wrap(40, wrap=wrap))

    assert cut(10 * N) <= cut(N)


def bytes_written(new: Buffer, old: Buffer) -> int:
    out = io.StringIO()
    Writer(out).write_ops(new.diff(old))
    return len(out.getvalue())


@pytest.mark.parametrize("rows", [24, 240])
def test_one_changed_cell_writes_one_cell(rows: int) -> None:
    old, new = Buffer(80, rows), Buffer(80, rows)
    new.put(40, rows // 2, "x", Style())
    assert bytes_written(new, old) <= 40


def test_a_full_screen_in_one_style_writes_little_more_than_its_text() -> None:
    width, height = 80, 24
    new = Buffer(width, height)
    Block.text("\n".join(["x" * width] * height), Style(bold=True)).paint(new, 0, 0)
    assert bytes_written(new, Buffer(width, height)) <= width * height + 16 * height
