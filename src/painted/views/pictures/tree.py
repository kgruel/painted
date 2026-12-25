"""Things inside things, a branch for each."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, NamedTuple

from ...core._row_ops import ellipsized, row_prefix
from ...core._text_width import display_width, truncate_count
from ...core.block import Block
from ...core.cell import EMPTY_CELL, Cell, Style
from ...core.compose import join_vertical, pad
from ...core.errors import ContractError
from ...core.fidelity import Fidelity
from ...core.span import Line, Span
from ...core.zoom import Zoom
from ...icon_set import current_icons
from ...meaning import KINDS, Words
from ...palette import current_palette
from ...viewport import frame_capacity
from ...vocabulary import current_role_overrides
from .._frame import evidence_row
from ..components._line_ellipsis import Amount, ellipsize_line
from ..components._list_view import ListState
from ._picture import Picture
from ._records import (
    Child,
    child_items,
    holds_its_kind,
    inline,
    meant_fields,
    record_fields,
    text_of,
)

NodeRenderer = Callable[[str, Any, int], Block]


# Which child of which child: the way to a node.
Way = tuple[int, ...]


@dataclass(frozen=True)
class TreeState(ListState):
    """Where someone is in a ``Tree``, and the nodes they opened or closed since it was drawn.
    It moves as a ``ListState`` does, and ``Tree.toggled`` opens and closes."""

    changed: frozenset[Way] = frozenset()


@dataclass(frozen=True)
class Tree(Picture):
    """``data`` with what is inside it, and inside that, on branches.

        Tree({"eu": {"api": State.ok}, "us": {"billing": State.down}})
        Tree(folder)        # a Folder whose `folders` are more of them

    It takes dicts, records, lists and sets inside each other. A record that holds more of its
    own kind is a node with its first field for a name, its other fields beside it, and the
    ones it holds as branches. ``("name", children)`` is a node too, and so is any object with
    ``.children``.

    Data with no name of its own, such as a dict, is as many trees as it has items, and
    ``name`` puts them under one. The default opens two levels under the first, ``-v`` three
    and ``-vv`` all of them. A node left closed says how many are inside.

    ``node`` draws a node yourself: it's given the key, the value and how deep it is, and
    returns a ``Block`` of one row, without the branch.
    """

    data: Any
    name: str | None = None
    node: NodeRenderer | None = None
    _drawn: dict[Any, _Drawing] = field(default_factory=dict, init=False, repr=False, compare=False)

    def block(self, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
        if width is not None and width <= 0:
            return Block.empty(0, 1)
        return join_vertical(*self._draw(width, fidelity).rows)

    def window(
        self,
        state: TreeState,
        width: int,
        height: int,
        fidelity: Fidelity = Fidelity(),
        *,
        selected_style: Style = Style(reverse=True),
    ) -> Block:
        """The part of the tree that ``state`` is at, its node in ``selected_style``, exactly
        ``width`` by ``height``. For an app of your own that has the keys: keep the ``Tree`` for
        as long as the data is the same, and the state that ``scrolled`` gives you."""
        if width <= 0 or height <= 0:
            return Block.empty(max(width, 0), max(height, 0))
        rows = self._kept(width, fidelity, state.changed).rows
        state = self.scrolled(state, height, fidelity)
        start, shown = state.scroll_offset, frame_capacity(height, len(rows))
        part = [
            _restyled(row, selected_style) if start + n == state.selected else row
            for n, row in enumerate(rows[start : start + shown])
        ]
        if len(rows) > height:
            part.append(evidence_row(start, len(rows) - start - shown, width))
        block = join_vertical(*part)
        return pad(block, bottom=height - block.height)

    def scrolled(self, state: TreeState, height: int, fidelity: Fidelity = Fidelity()) -> TreeState:
        """``state`` over the rows there are now, with its node in a ``window`` this high."""
        rows = self._kept(None, fidelity, state.changed).rows
        return state.with_count(len(rows)).with_visible(max(0, height))

    def toggled(self, state: TreeState, fidelity: Fidelity = Fidelity()) -> TreeState:
        """``state`` with its node opened, or closed if it was open. One with nothing in it
        stays as it is."""
        found = self._selected(state, fidelity)
        if found is None or not found[1].inside:
            return state
        return replace(state, changed=state.changed ^ {found[0]})

    def selected(self, state: TreeState, fidelity: Fidelity = Fidelity()) -> Any:
        """The value ``state`` is at, None where that is only a count of what isn't drawn."""
        found = self._selected(state, fidelity)
        return None if found is None else found[1].child.value

    def _selected(self, state: TreeState, fidelity: Fidelity) -> tuple[Way, _Node] | None:
        nodes = self._kept(None, fidelity, state.changed).nodes
        return nodes[state.selected] if 0 <= state.selected < len(nodes) else None

    def _kept(self, width: int | None, fidelity: Fidelity, changed: frozenset[Way]) -> _Drawing:
        # Moving asks for the same rows again and again. How a value looks can change with
        # the theme.
        theme = (current_palette(), current_icons(), tuple(current_role_overrides().items()))
        asked = (width, fidelity, changed, theme)
        if asked not in self._drawn:
            if len(self._drawn) > 3:
                self._drawn.clear()
            self._drawn[asked] = self._draw(width, fidelity, changed)
        return self._drawn[asked]

    def _draw(
        self, width: int | None, fidelity: Fidelity, changed: frozenset[Way] | None = None
    ) -> _Drawing:
        if fidelity.depth >= Zoom.FULL:
            try:
                return self._opened(width, fidelity, changed, _EVERY_LEVEL)
            except _TooMany:
                pass
        return self._opened(
            width, fidelity, changed, fidelity.depth + 1 if fidelity.depth > 0 else 0
        )

    def _opened(
        self, width: int | None, fidelity: Fidelity, changed: frozenset[Way] | None, levels: int
    ) -> _Drawing:
        root = _read(Child(self.name or "", self.data), (), None if self.node else fidelity)
        drawing = _Drawing(width, fidelity, self.node, changed, every=levels == _EVERY_LEVEL)
        if root.label:
            drawing.add(root, "", "", levels, 0, (), ())
        elif levels <= 0 and changed is None:
            n = len(root.inside)
            text = truncate_count("1 node" if n == 1 else f"{n} nodes", width)
            drawing.rows.append(Block.text(text, Style(), width=width))
            drawing.nodes.append(None)
        else:
            drawing.add_inside(root, None, levels + 1, 0, (), ())
        return drawing


# Deeper than any tree that can be read. One that is inside itself ends sooner.
_EVERY_LEVEL = 100


class _TooMany(Exception):
    """What is in more than one place makes many more nodes than there are values: a few
    lists, each in the next one twice, are more than there is room for."""


class _Node(NamedTuple):
    child: Child
    label: tuple[Span, ...]  # what it is called and what it is
    inside: list[Child]


def _read(child: Child, above: tuple[int, ...], fidelity: Fidelity | None) -> _Node:
    """A value as a node of the tree. ``above`` is the containers it is in. Without a
    ``fidelity`` it's for an app's own drawing, which gets the app's own values."""
    value = child.value
    named = (Span(" ".join(child.key.splitlines())),) if child.key else ()

    def written(value: Any) -> list[Span]:
        if fidelity is None:
            return [Span(" ".join(text_of(value).splitlines()))]
        return inline(value, fidelity)

    def node(own: list[Span], inside: list[Child]) -> _Node:
        if inside and id(value) in above:
            own, inside = [Span("↻ <cycle>", current_palette().muted)], []
        if child.numbered and own:
            return _Node(child, tuple(own), inside)
        between = (Span(": "),) if named and own else ()
        return _Node(child, (*named, *between, *own), inside)

    # A node by its shape: (label, children)
    is_record = record_fields(value) is not None
    is_pair = isinstance(value, tuple) and len(value) == 2 and not is_record
    if is_pair and not isinstance(value[0], Words):
        label, children = value
        if isinstance(label, str) and (children is None or isinstance(children, (list, dict))):
            return node([Span(" ".join(label.splitlines()))], child_items(children))
    if not is_record and isinstance(held := _children(value), (list, tuple)):
        return node([Span(" ".join(text_of(value).splitlines()))], child_items(held))

    if (kind := holds_its_kind(value)) is not None:
        fields = record_fields(value) if fidelity is None else meant_fields(value)
        own: list[Span] = []
        kinds = [type(field) for field in (fields or {}).values()]
        for name, field in (fields or {}).items():
            if name == kind.name:
                continue
            if own:
                # A size or a word says what it is, if it's the only one here.
                alone = isinstance(field, KINDS) and kinds.count(type(field)) == 1
                own.append(Span("  " if alone else f"  {text_of(name)}: "))
            own += written(field)
        return node(own, child_items(list(kind.held)))

    children = child_items(value)
    if children:
        return node([], children)
    return node(written(value if fidelity is None else child.meant), children)


def _restyled(row: Block, style: Style) -> Block:
    cells = [Cell(cell.char, style.merge(cell.style)) for cell in row.row(0)]
    refs = row.ref_row(0)
    return Block([cells], row.width, refs=None if refs is None else [refs])


def _children(value: Any) -> Any:
    try:
        return getattr(value, "children", None)
    except Exception:  # an app's own property, which has nothing to do with drawing it
        return None


class _Drawing:
    def __init__(
        self,
        width: int | None,
        fidelity: Fidelity,
        own_node: NodeRenderer | None,
        changed: frozenset[Way] | None,
        every: bool,
    ) -> None:
        self.width, self.fidelity, self.own_node = width, fidelity, own_node
        # In a window every node has its row, however narrow it is, so that the rows are the
        # same ones at any width.
        self.keeps_all = changed is not None
        self.changed = changed or frozenset()
        self.every, self.opened, self.values = every, 0, dict[int, Any]()
        self.rows: list[Block] = []
        self.nodes: list[tuple[Way, _Node] | None] = []  # what each row is of

    def read(self, child: Child, above: tuple[int, ...]) -> _Node:
        node = _read(child, above, None if self.own_node else self.fidelity)
        if self.every and node.inside:
            self.opened += 1
            self.values[id(child.value)] = child.value
            if self.opened > 10_000 + 10 * len(self.values):
                raise _TooMany
        return node

    def add(
        self,
        node: _Node,
        branch: str,
        below: str,
        levels: int,
        depth: int,
        above: tuple[int, ...],
        way: Way,
    ) -> None:
        """Draw ``node`` after ``branch``, and what is inside it after ``below``."""
        if way in self.changed:
            levels = 1 if levels <= 0 else 0
        self.rows.append(self._row(node, branch, depth, closed=levels <= 0))
        self.nodes.append((way, node))
        if levels > 0:
            self.add_inside(node, below, levels, depth + 1, above, way)

    def add_inside(
        self,
        node: _Node,
        below: str | None,
        levels: int,
        depth: int,
        above: tuple[int, ...],
        way: Way,
    ) -> None:
        """The nodes inside ``node``, on branches after ``below``, or on none if it's None."""
        icons = current_icons()
        above = (*above, id(node.child.value))
        shown = node.inside[: self.fidelity.lines] if self.fidelity.has_line_limit else node.inside
        hidden = 0  # nodes there was no room to draw
        for n, child in enumerate(shown):
            last = n == len(node.inside) - 1
            branch = indent = ""
            if below is not None:
                branch = below + (icons.tree_last if last else icons.tree_branch)
                indent = below + (icons.tree_space if last else icons.tree_indent)
            read = self.read(child, above)
            no_room = self.width is not None and display_width(branch) >= self.width
            if no_room and not self.keeps_all:
                hidden += self._nodes(read, levels - 1, above)
                continue
            hidden = self._note(hidden)
            self.add(read, branch, indent, levels - 1, depth, above, (*way, n))
        self._note(hidden)
        if left_out := len(node.inside) - len(shown):
            start = "" if below is None else below + icons.tree_last
            line = Line((Span(f"{start}... +{left_out} more", current_palette().muted),))
            self.rows.append(self._fitted(line).to_block(self.width))
            self.nodes.append(None)

    def _fitted(self, line: Line) -> Line:
        if self.width is None:
            return line
        return ellipsize_line(line, self.width)

    def _row(self, node: _Node, branch: str, depth: int, *, closed: bool) -> Block:
        if self.own_node is not None:
            return self._own_row(node, branch, depth)
        spans = [Span(branch), *node.label] if branch else [*node.label]
        if closed and node.inside:
            spans.append(Amount(f" [{len(node.inside)}]"))
        room = None if self.width is None else self.width - display_width(branch)
        if room is None:
            return Line(tuple(spans)).to_block(None)
        if room <= 0:
            return ellipsize_line(Line(tuple(spans)), self.width or 0).to_block(self.width)
        label = Line(tuple(spans[1:] if branch else spans))
        label = ellipsize_line(label, room)
        return Line((Span(branch), *label.spans)).to_block(self.width)

    def _own_row(self, node: _Node, branch: str, depth: int) -> Block:
        """The app's own drawing of a node, after its branch. Its cells and refs are kept."""
        assert self.own_node is not None
        key = node.child.key or "".join(span.text for span in node.label)
        content = self.own_node(key, node.child.value, depth)
        if content.height != 1:
            raise ContractError(
                f"node= returned a Block of height {content.height}; a tree node is one row. "
                "For more of it, put it inside the node"
            )
        room = None if self.width is None else self.width - display_width(branch)
        if room is not None and room <= 0:
            return ellipsize_line(Line.plain(branch), self.width or 0).to_block(self.width)
        cells, refs = _fit_callback_row(content, room)
        branch_cells = Block.text(branch, Style(), width=display_width(branch)).row(0)
        cells = [*branch_cells, *cells]
        refs = [*([None] * len(branch_cells)), *refs]
        while self.width is not None and len(cells) < self.width:
            cells.append(EMPTY_CELL)
            refs.append(None)
        return Block([cells], len(cells), refs=[refs] if any(refs) else None)

    def _nodes(self, node: _Node, levels: int, above: tuple[int, ...]) -> int:
        """How many rows ``node`` would have been."""
        if levels <= 0:
            return 1
        above = (*above, id(node.child.value))
        return 1 + sum(
            self._nodes(self.read(child, above), levels - 1, above) for child in node.inside
        )

    def _note(self, hidden: int) -> int:
        """Say how many nodes had no room, where they would have been."""
        if hidden and self.width is not None:
            noun = "node" if hidden == 1 else "nodes"
            self.rows.append(evidence_row(0, 0, self.width, label=f"{hidden} {noun} hidden"))
            self.nodes.append(None)
        return 0


def _fit_callback_row(content: Block, budget: int | None) -> tuple[list[Cell], list[str | None]]:
    """Fit a callback's one-row content to ``budget`` columns (law 6).

    The callback owns its cells — we render them, never substitute the label —
    and its refs travel with them. Returns ``(cells, refs)`` of display width
    ``<= budget`` (the parallel ref lane, one entry per cell); the caller lays
    the row down with the branch prefix and padding.

    A callback commonly returns a width-padded row, so a cut that discards only
    *semantically neutral* blanks is no loss and marks nothing. "Neutral" is
    conservative: a cell equal to ``EMPTY_CELL`` carrying no ref. Background /
    underline / reverse styling on a blank is visible on the HTML and buffer
    surfaces (even where the ANSI writer trims trailing spaces), and a ref on a
    blank is a denotation — both are content, and cutting them owes the ambient
    ellipsis.
    """
    row = content.row(0)
    # The parallel ref lane, one entry per cell — cell_ref folds a uniform
    # block ref and a per-cell grid into the same read. Kept cells slice their
    # refs from it (a prefix stays a prefix), so refs travel with their cells.
    refs = [content.cell_ref(x, 0) for x in range(content.width)]
    if budget is None or content.width <= budget:
        return list(row), refs  # fits — nothing discarded

    kept = row_prefix(row, budget)
    if all(cell == EMPTY_CELL for cell in row[len(kept) :]) and all(
        r is None for r in refs[len(kept) :]
    ):
        return list(kept), refs[: len(kept)]  # only neutral padding — a mark would be false

    from ...icon_set import current_icons

    cells, marked_refs = ellipsized(row, refs, budget, current_icons().ellipsis)
    return cells, marked_refs or []
