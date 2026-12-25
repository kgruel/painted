"""The components that show a window of many rows: list_view, Table and data_explorer.

Whatever the user does and however the size or the content changes, the selected row is on
screen, no row is skipped, and what is left out is counted.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any, NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import (
    ASCII_ICONS,
    Block,
    Cursor,
    CursorMode,
    IconSet,
    Line,
    Span,
    Style,
    Table,
    Viewport,
    use_icons,
    vslice,
)
from painted.views import (
    DataExplorerState,
    ListState,
    data_explorer,
    flatten,
    list_view,
)
from tests.helpers import assert_blocks_equal, row_text
from tests.property.nested import children_of, leaves_of, nested_data
from tests.property.strategies import lines as styled_lines


class Component(NamedTuple):
    start: Callable[[int], Any]
    resize: Callable[[Any, int], Any]
    recount: Callable[[Any, int, int], Any]
    draw: Callable[[Any, int, int], Block]
    chrome: int = 0
    scrolls_itself: bool = False
    where: Callable[[Any], tuple[int, int, int]] = lambda state: (0, 0, 0)


def item(i: int) -> str:
    return f"item {i} of the content"


LIST = Component(
    lambda n: ListState().with_count(n),
    lambda state, height: state.with_visible(height),
    lambda state, n, height: state.with_count(n).scroll_into_view(height),
    lambda state, n, height: list_view(state, [Line.plain(item(i)) for i in range(n)], height),
    where=lambda state: (state.selected, state.item_count, state.scroll_offset),
)
TABLE = Component(
    lambda n: ListState().with_count(n),
    lambda state, height: state.with_visible(height),
    lambda state, n, height: state.with_count(n).scroll_into_view(height),
    lambda state, n, height: Table([{"name": item(i)} for i in range(n)]).window(
        state, 30, height + 2
    ),
    chrome=2,
    where=lambda state: (state.selected, state.item_count, state.scroll_offset),
)
EXPLORER = Component(
    lambda n: DataExplorerState(data=[item(i) for i in range(n)]),
    lambda state, height: state.with_visible(height),
    lambda state, n, height: replace(state, data=[item(i) for i in range(n)]),
    lambda state, n, height: data_explorer(state, 30, height),
    scrolls_itself=True,
)

heights = st.integers(0, 6)
counts = st.integers(1, 9)
steps = st.lists(
    st.tuples(st.sampled_from(["move_down", "move_up"]), st.none())
    | st.tuples(
        st.sampled_from(["move_to", "page_down", "page_up", "home", "end"]), st.integers(-2, 11)
    )
    | st.tuples(st.just("resize"), heights)
    | st.tuples(st.just("recount"), counts),
    max_size=20,
)


@pytest.mark.parametrize(
    "component",
    [
        pytest.param(LIST, id="list"),
        pytest.param(TABLE, id="table"),
        pytest.param(EXPLORER, id="explorer"),
    ],
)
@given(n=counts, height=heights, session=steps, icons=st.sampled_from([IconSet(), ASCII_ICONS]))
def test_the_selection_is_on_screen_and_what_is_hidden_is_counted(
    component: Component, n: int, height: int, session, icons: IconSet
) -> None:
    state, at, shown, settled = component.resize(component.start(n), height), 0, range(0), False
    for op, value in [("recount", n), *session]:
        settled = False
        if op == "resize":
            height = value
            state = component.resize(state, height)
        elif op == "recount":
            n = value
            state = component.recount(state, n, height)
        elif op == "move_to" or not (op.startswith("move") or component.scrolls_itself):
            if component.scrolls_itself:
                continue
            at = value
            state = state.move_to(at).scroll_into_view(height)
        else:
            page = len(shown)
            at = max(0, min(at, n - 1))
            by = {"move_down": 1, "move_up": -1, "page_down": page, "page_up": -page}
            at = {"home": 0, "end": n}.get(op, at + by.get(op, 0))
            state = getattr(state, op)()
            if not component.scrolls_itself:
                state = state.scroll_into_view(height)
            settled = True
        kept, at = at, max(0, min(at, n - 1))
        if not component.scrolls_itself:
            assert component.where(state) == (at, n, state.viewport.offset)

        before = repr(state)
        with use_icons(icons):
            block = component.draw(state, n, height)
            assert_blocks_equal(component.draw(state, n, height), block)
        assert repr(state) == before
        assert block.height == height + component.chrome
        body = vslice(block, component.chrome, height)
        lines = [row_text(body, y).rstrip() for y in range(height)]

        rows = [
            int(found[1])
            for line in lines
            if (found := re.search(r"item (\d+) of the content$", line))
        ]
        was, shown = shown, range(rows[0], rows[-1] + 1) if rows else range(0)
        assert rows == list(shown)
        assert len(rows) == (n if n <= height else max(0, height - 1))
        selected = [y for y in range(height) if body.row(y)[0].style.reverse]
        assert selected == ([rows.index(at)] if rows else [])
        if settled and at in was:
            assert abs(shown.start - was.start) <= 1
        if op == "recount" and component.scrolls_itself:
            at = kept  # new data arrives by replace(), so the state still has the old index

        rest = lines[len(rows) :]
        if n > height > 0:
            mark = rf"{re.escape(icons.ellipsis)} (\S+) {n - len(rows)} more rows"
            (found,) = [re.fullmatch(mark, line) for line in rest]
            assert found
            if rows:
                above, below = shown[0] > 0, shown[-1] < n - 1
                assert found[1] == icons.scroll_up * above + icons.scroll_down * below
        else:
            assert not any(rest)


@given(data=nested_data.filter(children_of), height=st.integers(2, 6))
def test_walking_down_and_opening_everything_reads_every_leaf_once(data, height: int) -> None:
    state, read = DataExplorerState(data).with_visible(height), []
    while True:
        block = data_explorer(state, 80, height)
        (at,) = [y for y in range(height) if block.row(y)[0].style.reverse]
        line, before = row_text(block, at), len(state.nodes)
        if found := re.search(r"> \w+ \[(\d+)\]", line):
            opened = state.toggle_expand()
            assert len(opened.nodes) == before + int(found[1])
            assert opened.toggle_expand() == state
            state = opened
        elif found := re.search(r"\d{7,}", line):
            read.append(int(found[0]))
            assert state.toggle_expand().nodes == state.nodes
        if state.move_down().cursor_index == state.cursor_index:
            break
        state = state.move_down()
    assert sorted(read) == sorted(leaves_of(data))


@given(size=st.integers(0, 12), limit=st.integers(0, 12))
def test_children_past_the_limit_are_counted(size: int, limit: int) -> None:
    nodes = flatten(list(range(size)), max_children=limit)
    more = re.fullmatch(r"\.\.\. \+(\d+) more", nodes[-1].key) if nodes else None
    assert (len(nodes) - 1 + int(more[1]) if more else len(nodes)) == size
    assert not any(node.expandable for node in nodes)


words = st.text("ab漢字é", min_size=1, max_size=12)
rows_of_text = st.lists(words, min_size=1, max_size=4)


def is_cut(shown: str, whole: str) -> bool:
    """Whether ``shown`` is a cut ``whole``, marked as such right after what is kept."""
    shown = shown.rstrip()
    return shown.endswith("…") and whole.startswith(shown[:-1])


@given(texts=rows_of_text, width=st.integers(5, 30), at=st.integers(0, 3))
def test_a_list_row_is_whole_or_marked_as_cut(texts: list[str], width: int, at: int) -> None:
    state = ListState().with_count(len(texts)).move_to(at)
    lines = [Line.plain(text) for text in texts]
    block = list_view(state, lines, len(texts), width=width)
    assert block.width <= width
    for y, line in enumerate(lines):
        shown = row_text(block, y)
        assert shown.startswith("▸ " if y == state.selected else "  ")
        if line.width + 2 <= width:
            assert shown[2:].replace(" ", "") == texts[y]
        else:
            assert is_cut(shown[2:], texts[y])


@given(data=st.dictionaries(words, words, min_size=1, max_size=4), width=st.integers(6, 40))
def test_an_explorer_row_is_whole_or_marked_as_cut(data: dict[str, str], width: int) -> None:
    block = data_explorer(DataExplorerState(data), width, len(data))
    assert (block.width, block.height) == (width, len(data))
    for y, (key, value) in enumerate(data.items()):
        shown, whole = row_text(block, y), f"{key}: {value}"
        fits = Line.plain(whole).width + 2 <= width
        assert shown[:2] == "  "
        assert shown[2:].rstrip() == whole if fits else is_cut(shown[2:], whole)


def test_what_the_caller_gives_wins_over_the_defaults() -> None:
    bold = Style(bold=True)
    row = list_view(
        ListState().with_count(1), [Line.plain("a")], 1, selected_style=bold, cursor_char=">"
    ).row(0)
    assert "".join(cell.char for cell in row) == "> a"
    assert {cell.style for cell in row} == {bold}


@pytest.mark.parametrize("height", [0, 3])
def test_nothing_to_show_is_a_blank_or_says_so(height: int) -> None:
    blank = list_view(ListState(), [], height)
    assert (blank.width, blank.height) == (1, height)
    assert Table([]).window(ListState(), 9, height).height == height
    empty = data_explorer(DataExplorerState({}), 20, height)
    assert (empty.width, empty.height) == (20, height)
    assert [row_text(empty, y).strip() for y in range(height)] == ["(empty)", "", ""][:height]


@given(
    items=st.lists(styled_lines(alphabet="ab漢"), min_size=1, max_size=5),
    data=st.data(),
    height=st.integers(1, 5),
)
def test_each_row_of_a_list_keeps_the_refs_of_its_line(items, data, height) -> None:
    at = data.draw(st.integers(0, len(items) - 1))
    state = ListState().with_count(len(items)).move_to(at).scroll_into_view(height)
    block = list_view(state, items, height)
    shown = height if len(items) <= height else height - 1
    for y, line in enumerate(items[state.scroll_offset : state.scroll_offset + shown]):
        pointer = Span("▸ " if state.scroll_offset + y == at else "  ")
        whole = Line((pointer, *line.spans)).to_block(block.width)
        drawn = [(cell.char, block.cell_ref(x, y)) for x, cell in enumerate(block.row(y))]
        assert drawn == [(cell.char, whole.cell_ref(x, 0)) for x, cell in enumerate(whole.row(0))]


def test_equal_explorers_stay_equal_once_drawn() -> None:
    drawn, fresh = DataExplorerState({"k": 1}), DataExplorerState({"k": 1})
    data_explorer(drawn, 30, 3)
    assert drawn == fresh and repr(drawn) == repr(fresh)


moves = st.sampled_from(["scroll", "scroll_to", "scroll_into_view", "with_content", "with_visible"])
jumps = st.sampled_from(["page_up", "page_down", "home", "end"])


@given(
    session=st.lists(
        st.tuples(moves, st.integers(-15, 30)) | st.tuples(jumps, st.none()), max_size=15
    )
)
def test_a_viewport_never_leaves_its_content(session) -> None:
    view = Viewport(visible=4, content=20)
    for op, value in session:
        if op.startswith("with_"):
            value = abs(value)
        before, view = view, getattr(view, op)(*[] if value is None else [value])
        assert view.is_at_top == (view.offset == 0)
        rows = range(view.offset, view.offset + view.visible)
        assert view.offset == 0 or rows.stop <= view.content
        assert view.is_at_bottom == (rows.stop >= view.content)
        assert view.can_scroll == (view.visible < view.content)
        last = max(0, view.content - view.visible)
        wanted = {
            "scroll": before.offset + (value or 0),
            "scroll_to": value,
            "page_up": before.offset - before.visible,
            "page_down": before.offset + before.visible,
            "home": 0,
            "end": last,
        }.get(op, before.offset)
        if op != "scroll_into_view":
            assert view.offset == sorted([0, wanted, last])[1]
        elif view.visible and 0 <= value < view.content:
            assert value in rows
            if value in range(before.offset, before.offset + before.visible):
                assert view == before


cursor_moves = st.lists(
    st.tuples(st.sampled_from(["move", "move_to", "with_count"]), st.integers(-9, 9))
    | st.tuples(st.sampled_from(["next", "prev", "home", "end"]), st.none())
)


@given(session=cursor_moves, mode=st.sampled_from(CursorMode))
def test_a_cursor_is_on_an_item_or_at_zero(session, mode: CursorMode) -> None:
    cursor, at, size = Cursor(count=3, mode=mode), 0, 3
    for op, value in session:
        size = max(0, value) if op == "with_count" else size
        at = {
            "move": at + (value or 0),
            "move_to": value,
            "next": at + 1,
            "prev": at - 1,
            "home": 0,
            "end": size - 1,
        }.get(op, at)
        if mode is CursorMode.WRAP:
            at = at % size if size else 0
        else:
            at = max(0, min(at, size - 1))
        cursor = getattr(cursor, op)(*[] if value is None else [value])
        assert (cursor.index, cursor.count, cursor.is_empty) == (at, size, size == 0)
