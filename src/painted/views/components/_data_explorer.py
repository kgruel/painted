"""Data explorer: interactive tree navigation for nested data structures."""

from __future__ import annotations

from sys import maxsize
from dataclasses import dataclass, field, replace
from typing import Any

from ...core._normalize import freeze_fields
from ...core._text_width import truncate_count, truncate_ellipsis
from ...core.block import Block
from ...core.cell import Style
from ...core.compose import join_vertical
from ...cursor import Cursor
from ...meaning import understood
from ...viewport import Viewport, _scroll_into_capacity, frame_capacity
from .._frame import evidence_row
from ..lens._records import child_count, child_items, format_value, styled_words

_MAX_CHILDREN = 50


@dataclass(frozen=True, slots=True)
class DataNode:
    """Single visible node in the flattened tree."""

    key: str
    value: Any
    depth: int
    path: tuple[str, ...]
    expandable: bool
    expanded: bool
    # What the field it came from says it is, for drawing. `value` is what the data holds.
    declared: type | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        freeze_fields(self, "path")


def flatten(
    data: Any,
    expanded: frozenset[tuple[str, ...]] = frozenset(),
    *,
    max_children: int = _MAX_CHILDREN,
    _path: tuple[str, ...] = (),
    _depth: int = 0,
) -> list[DataNode]:
    """Convert nested data + expansion state into a flat visible list.

    A container past ``max_children`` ends in a "... +N more" node that does not
    expand. ``DataExplorerState`` sets no limit, so every item can be reached.
    """
    items = child_items(data)
    hidden = len(items) - max_children

    nodes: list[DataNode] = []
    for key, value, declared in items[:max_children]:
        path = _path + (key,)
        expandable = child_count(value) > 0
        is_expanded = path in expanded
        nodes.append(DataNode(key, value, _depth, path, expandable, is_expanded, declared))
        if is_expanded and expandable:
            nodes += flatten(
                value, expanded, max_children=max_children, _path=path, _depth=_depth + 1
            )

    if hidden > 0:
        path = _path + (f"__more_{hidden}__",)
        nodes.append(DataNode(f"... +{hidden} more", None, _depth, path, False, False))

    return nodes


@dataclass(frozen=True, slots=True)
class DataExplorerState:
    """Immutable state for data explorer navigation."""

    data: Any
    cursor: Cursor = Cursor()
    expanded: frozenset[tuple[str, ...]] = frozenset()
    viewport: Viewport = Viewport()
    # init=False, so replace() starts without it and new data or expansion is re-read.
    _nodes: tuple[DataNode, ...] | None = field(default=None, init=False, compare=False, repr=False)

    @property
    def cursor_index(self) -> int:
        return self.cursor.index

    @property
    def nodes(self) -> tuple[DataNode, ...]:
        """Current visible nodes, flattened once and kept across cursor moves."""
        if self._nodes is None:
            nodes = tuple(flatten(self.data, self.expanded, max_children=maxsize))
            object.__setattr__(self, "_nodes", nodes)
        nodes = self._nodes
        assert nodes is not None
        return nodes

    def _moved(self, cursor: Cursor, viewport: Viewport) -> DataExplorerState:
        moved = replace(self, cursor=cursor, viewport=viewport)
        object.__setattr__(moved, "_nodes", self._nodes)
        return moved

    def toggle_expand(self) -> DataExplorerState:
        """Toggle expansion of the node at cursor."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        if not nodes:
            return self._moved(cursor, viewport)

        node = nodes[cursor.index]
        if not node.expandable:
            return self._moved(cursor, viewport)
        if node.expanded:
            new_expanded = self.expanded - {node.path}
        else:
            new_expanded = self.expanded | {node.path}

        # After expansion change, re-sync cursor + viewport to the new node list.
        new_state = replace(self, expanded=new_expanded)
        new_nodes = new_state.nodes
        new_cursor = cursor.with_count(len(new_nodes))
        new_viewport = _scroll_into_capacity(
            viewport.with_content(len(new_nodes)), new_cursor.index
        )
        return new_state._moved(new_cursor, new_viewport)

    def move_up(self) -> DataExplorerState:
        """Move cursor up by one."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        new_cursor = cursor.prev()
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def move_down(self) -> DataExplorerState:
        """Move cursor down by one."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        new_cursor = cursor.next()
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def page_up(self) -> DataExplorerState:
        """Move cursor up by one page — one *displayed* page, not the allocation.

        The page delta is the content *capacity* (``frame_capacity`` — ``F − 1``
        under overflow, since one row is the reserved evidence row), so a page step
        lands where the eye expects. At capacity 0 (``F = 0``, or ``F = 1`` under
        overflow) the delta is 0: no content is displayed, so paging is a no-op —
        ``move_up`` still advances by one.
        """
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        delta = frame_capacity(viewport.visible, len(nodes))
        new_cursor = cursor.move(-delta)
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def page_down(self) -> DataExplorerState:
        """Move cursor down by one page — one *displayed* page (see ``page_up``)."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        delta = frame_capacity(viewport.visible, len(nodes))
        new_cursor = cursor.move(delta)
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def home(self) -> DataExplorerState:
        """Move cursor to first item."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        new_cursor = cursor.home()
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def end(self) -> DataExplorerState:
        """Move cursor to last item."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        viewport = self.viewport.with_content(len(nodes))
        new_cursor = cursor.end()
        new_vp = _scroll_into_capacity(viewport, new_cursor.index)
        return self._moved(new_cursor, new_vp)

    def with_visible(self, height: int) -> DataExplorerState:
        """Update viewport visible height, keeping the cursor in view."""
        nodes = self.nodes
        cursor = self.cursor.with_count(len(nodes))
        new_vp = self.viewport.with_visible(height).with_content(len(nodes))
        new_vp = _scroll_into_capacity(new_vp, cursor.index)
        return self._moved(cursor, new_vp)


def _format_leaf_value(value: Any) -> str:
    """Format a leaf value for inline display."""
    if isinstance(value, dict):
        return "dict[0]"
    if isinstance(value, list):
        return "list[0]"
    return format_value(value)


def data_explorer(
    state: DataExplorerState,
    width: int,
    height: int,
    *,
    cursor_style: Style = Style(reverse=True),
    key_style: Style = Style(bold=True),
    dim_style: Style = Style(dim=True),
) -> Block:
    """Render the data explorer as a Block.

    Shows an indented tree with expand indicators, inline value previews,
    and cursor highlight.
    """
    n = len(state.nodes)
    if height <= 0:
        return Block.empty(width, 0)
    nodes = state.nodes
    # Reserve the last row for law-6 scroll evidence when nodes overflow: the
    # window clamps against the content *capacity* (one row fewer than the frame
    # under overflow), so a selected final node lands above the evidence row.
    cap = frame_capacity(height, n)
    overflow = n > height
    # New data arrives by replace(), so the selection may be outside the state's window.
    cursor_index = state.cursor.with_count(n).index
    vp = _scroll_into_capacity(
        state.viewport.with_visible(height).with_content(n), cursor_index
    ).with_visible(cap)
    start = vp.offset
    end = min(start + cap, n)

    rows: list[Block] = []
    if not nodes:
        rows.append(Block.text("(empty)", dim_style, width=width))
    for i in range(start, end):
        node = nodes[i]
        is_cursor = i == cursor_index

        # Build line: indent + indicator + key + value
        indent = "  " * node.depth
        if node.expandable:
            indicator = "v " if node.expanded else "> "
        else:
            indicator = "  "

        lead = label = ""
        value = understood(node.value, node.declared)
        line_text = indent + indicator + node.key
        if not node.expandable:
            lead = " ".join(f"{line_text}: ".splitlines())
            label = " ".join(_format_leaf_value(value).splitlines())
            line_text = lead + label
        elif not node.expanded:
            line_text += f" [{child_count(node.value)}]"
        line_text = truncate_count(" ".join(line_text.splitlines()), width)

        row_style = cursor_style if is_cursor else Style()
        row = Block.text(line_text, row_style, width=width)
        rows.append(styled_words(row, line_text, [(lead, None), (label, value)]))

    # Law-6 scroll evidence: the last row marks the nodes the window omits (counts
    # rows, matches the width so it never perturbs it). Waived at height 0 above.
    if overflow:
        rows.append(evidence_row(start, n - end, width))

    # Fill remaining height with empty rows
    while len(rows) < height:
        rows.append(Block.text(" " * width, Style(), width=width))

    return join_vertical(*rows)
