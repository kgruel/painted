"""Tests for the data_explorer component."""

from collections import namedtuple
from dataclasses import dataclass, replace

import pytest

from painted.views import (
    DataExplorerState,
    data_explorer,
    flatten,
)
from tests.helpers import block_to_text


class TestFlatten:
    """Tests for the flatten function."""

    def test_dict_root_produces_nodes(self):
        """Dict keys become top-level nodes."""
        data = {"a": 1, "b": 2, "c": 3}
        nodes = flatten(data)
        assert len(nodes) == 3
        assert [n.key for n in nodes] == ["a", "b", "c"]

    def test_expanded_children_visible(self):
        """Expanding a dict node reveals its children."""
        data = {"outer": {"inner1": 1, "inner2": 2}}
        nodes = flatten(data, expanded=frozenset({("outer",)}))
        keys = [n.key for n in nodes]
        assert "outer" in keys
        assert "inner1" in keys
        assert "inner2" in keys
        assert len(nodes) == 3  # outer + 2 children

    def test_collapsed_hides_children(self):
        """Collapsed node hides children."""
        data = {"outer": {"inner1": 1, "inner2": 2}}
        nodes = flatten(data, expanded=frozenset())
        assert len(nodes) == 1
        assert nodes[0].key == "outer"
        assert nodes[0].expandable is True
        assert nodes[0].expanded is False

    def test_large_collection_truncated(self):
        """Collection exceeding max_children gets sentinel node."""
        data = {f"k{i}": i for i in range(100)}
        nodes = flatten(data, max_children=10)
        assert len(nodes) == 11  # 10 items + sentinel
        assert "+90 more" in nodes[-1].key
        assert nodes[-1].expandable is False

    def test_list_indexing(self):
        """List items use integer index as key."""
        data = {"items": ["a", "b", "c"]}
        nodes = flatten(data, expanded=frozenset({("items",)}))
        # items node + 3 children
        assert len(nodes) == 4
        assert nodes[1].key == "0"
        assert nodes[2].key == "1"
        assert nodes[3].key == "2"

    def test_nested_depth(self):
        """Nested expansion sets correct depth."""
        data = {"a": {"b": {"c": 1}}}
        expanded = frozenset({("a",), ("a", "b")})
        nodes = flatten(data, expanded=expanded)
        assert nodes[0].depth == 0  # a
        assert nodes[1].depth == 1  # b
        assert nodes[2].depth == 2  # c

    def test_empty_dict(self):
        """Empty dict produces no nodes."""
        assert flatten({}) == []

    def test_empty_list(self):
        """Empty list produces no nodes."""
        assert flatten([]) == []

    def test_leaf_not_expandable(self):
        """Scalar values are not expandable."""
        data = {"name": "Alice", "age": 30}
        nodes = flatten(data)
        assert all(not n.expandable for n in nodes)


class TestDataExplorerState:
    """Tests for DataExplorerState."""

    def test_toggle_expand_adds_path(self):
        """Toggling a collapsed node adds it to expanded set."""
        data = {"a": {"b": 1}}
        state = DataExplorerState(data=data)
        state = state.toggle_expand()
        assert ("a",) in state.expanded

    def test_toggle_expand_removes_path(self):
        """Toggling an expanded node removes it from expanded set."""
        data = {"a": {"b": 1}}
        state = DataExplorerState(data=data, expanded=frozenset({("a",)}))
        state = state.toggle_expand()
        assert ("a",) not in state.expanded

    def test_move_down_clamps_at_end(self):
        """Move down past last item clamps to last."""
        data = {"a": 1, "b": 2}
        state = DataExplorerState(data=data).move_down()
        state = state.move_down()
        assert state.cursor_index == 1  # stays at last

    def test_move_up_clamps_at_zero(self):
        """Move up past first item clamps to 0."""
        data = {"a": 1}
        state = DataExplorerState(data=data)
        state = state.move_up()
        assert state.cursor_index == 0

    def test_move_down_increments(self):
        """Move down increments cursor."""
        data = {"a": 1, "b": 2, "c": 3}
        state = DataExplorerState(data=data)
        state = state.move_down()
        assert state.cursor_index == 1

    def test_home_goes_to_zero(self):
        """Home moves cursor to 0."""
        data = {"a": 1, "b": 2, "c": 3}
        state = DataExplorerState(data=data).end()
        state = state.home()
        assert state.cursor_index == 0

    def test_end_goes_to_last(self):
        """End moves cursor to last item."""
        data = {"a": 1, "b": 2, "c": 3}
        state = DataExplorerState(data=data).end()
        assert state.cursor_index == 2

    def test_toggle_leaf_is_noop(self):
        """Toggling a non-expandable node is a no-op."""
        data = {"a": 1}
        state = DataExplorerState(data=data)
        new_state = state.toggle_expand()
        assert new_state.expanded == state.expanded

    def test_page_down_moves_by_displayed_capacity(self):
        # 10 nodes overflow a height-3 frame, so one row is the reserved evidence
        # row: a page moves by the displayed capacity (2), not the allocation (3).
        data = {f"k{i}": i for i in range(10)}
        state = DataExplorerState(data=data).with_visible(3)

        state = state.page_down()
        assert state.cursor_index == 2

        state = state.page_down()
        assert state.cursor_index == 4

    def test_page_up_moves_by_displayed_capacity(self):
        data = {f"k{i}": i for i in range(10)}
        state = DataExplorerState(data=data).with_visible(3)

        state = state.end()
        assert state.cursor_index == 9

        state = state.page_up()  # capacity 2
        assert state.cursor_index == 7

        state = state.page_up()
        assert state.cursor_index == 5

        state = state.page_up()
        assert state.cursor_index == 3

    def test_page_delta_is_full_allocation_when_content_fits(self):
        # No overflow → capacity == allocation, so a page is the whole frame.
        data = {f"k{i}": i for i in range(3)}
        state = DataExplorerState(data=data).with_visible(5)
        state = state.page_down()
        assert state.cursor_index == 2  # 0 + 5, clamped to the last node

    def test_page_is_noop_at_degenerate_heights(self):
        # F=0 (no viewport) and F=1 under overflow (the single row *is* the
        # evidence row, capacity 0) both give a page delta of 0 — paging cannot
        # move, though move_down still advances by one.
        data = {f"k{i}": i for i in range(10)}
        for height in (0, 1):
            state = DataExplorerState(data=data).with_visible(height)
            assert state.page_down().cursor_index == 0, f"F={height} page moved"
            assert state.move_down().cursor_index == 1, f"F={height} move_down stuck"

    def test_page_down_clamps_at_end(self):
        data = {f"k{i}": i for i in range(5)}
        state = DataExplorerState(data=data).with_visible(3).end()
        assert state.cursor_index == 4

        state = state.page_down()
        assert state.cursor_index == 4


@dataclass
class _Point:
    x: int
    y: int


class TestEveryItemIsReachable:
    @pytest.mark.parametrize("size", [51, 1000])
    def test_end_reaches_the_last_item(self, size):
        for data in (list(range(size)), {f"k{i}": i for i in range(size)}):
            state = DataExplorerState(data=data).with_visible(10).end()
            assert f"{size - 1}: {size - 1}\n" in block_to_text(data_explorer(state, 30, 10))

    def test_nested_container_is_whole(self):
        state = DataExplorerState(data={"rows": list(range(1000))}).toggle_expand().end()
        assert state.nodes[state.cursor_index].path == ("rows", "999")

    @pytest.mark.parametrize(
        ("value", "keys"),
        [
            ((7, 8), ["0", "1"]),
            ({7, 8}, ["0", "1"]),
            (frozenset({7, 8}), ["0", "1"]),
            (_Point(7, 8), ["x", "y"]),
            (namedtuple("P", "x y")(7, 8), ["x", "y"]),
        ],
    )
    def test_every_container_opens(self, value, keys):
        assert [(n.key, n.value) for n in flatten(value)] == list(zip(keys, (7, 8)))
        state = DataExplorerState(data={"v": value})
        assert "> v [2]" in block_to_text(data_explorer(state, 30, 5))
        assert [n.key for n in state.toggle_expand().nodes] == ["v", *keys]

    def test_scrolling_reads_the_data_once(self):
        class Counted(list):
            reads = 0

            def __iter__(self):
                Counted.reads += 1
                return super().__iter__()

        state = DataExplorerState(data=Counted(range(1000))).with_visible(10)
        for move in ("move_down", "page_down", "end", "move_up", "page_up", "home"):
            state = getattr(state, move)().with_visible(10)
            data_explorer(state, 30, 10)
        assert Counted.reads == 1


class TestStateIsItsInputs:
    def test_replaced_data_is_shown(self):
        state = DataExplorerState(data={"old": 1}).with_visible(3).move_down()
        shown = block_to_text(data_explorer(replace(state, data={"new": 2}), 30, 3))
        assert "new: 2" in shown
        assert "old" not in shown

    def test_replaced_expansion_is_shown(self):
        state = DataExplorerState(data={"a": {"b": 1}}).with_visible(3)
        opened = replace(state, expanded=frozenset({("a",)}))
        assert "b: 1" in block_to_text(data_explorer(opened, 30, 3))

    def test_none_is_shown_as_a_value(self):
        state = DataExplorerState(data={"owner": None})
        assert "owner: None" in block_to_text(data_explorer(state, 30, 3))

    def test_shorter_data_keeps_the_cursor_in_sight(self):
        state = DataExplorerState(data=list(range(100))).with_visible(5).end()
        block = data_explorer(replace(state, data=[1, 2]), 30, 5)
        assert [block.row(y)[0].style.reverse for y in range(3)] == [False, True, False]

    def test_equal_inputs_compare_equal_after_rendering(self):
        a, b = DataExplorerState(data={"k": 1}), DataExplorerState(data={"k": 1})
        data_explorer(a, 30, 3)
        assert a == b
        assert repr(a) == repr(b)


class TestDataExplorerRender:
    """Tests for the data_explorer render function."""

    def test_output_fits_dimensions(self):
        """Rendered block fits within specified width and height."""
        data = {"a": 1, "b": {"c": 2}, "d": [1, 2, 3]}
        state = DataExplorerState(data=data).with_visible(10)
        block = data_explorer(state, width=40, height=10)
        assert block.width == 40
        assert block.height == 10

    def test_empty_data_shows_placeholder(self):
        """Empty data shows (empty) message."""
        state = DataExplorerState(data={})
        block = data_explorer(state, width=40, height=5)
        text = block_to_text(block)
        assert "empty" in text

    def test_expand_indicator_shown(self):
        """Expandable nodes show > indicator."""
        data = {"nested": {"a": 1}}
        state = DataExplorerState(data=data)
        block = data_explorer(state, width=40, height=5)
        text = block_to_text(block)
        assert ">" in text

    def test_expanded_indicator_shown(self):
        """Expanded nodes show v indicator."""
        data = {"nested": {"a": 1}}
        state = DataExplorerState(data=data, expanded=frozenset({("nested",)}))
        block = data_explorer(state, width=40, height=5)
        text = block_to_text(block)
        assert "v " in text

    def test_leaf_values_shown(self):
        """Leaf nodes show key: value."""
        data = {"name": "Alice"}
        state = DataExplorerState(data=data)
        block = data_explorer(state, width=40, height=5)
        text = block_to_text(block)
        assert "name" in text
        assert "Alice" in text
