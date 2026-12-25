"""Tree lens: hierarchical data with branch characters."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...core.fidelity import Fidelity

from ...core._row_ops import ellipsized, row_prefix
from ...core._text_width import display_width, truncate_count, truncate_ellipsis
from ...core.block import Block
from ...core.cell import EMPTY_CELL, Cell, Style
from ...core.compose import join_vertical
from ...core.errors import ContractError
from ...core.span import Line, Span
from ...meaning import Words
from ...vocabulary import meant_style
from ..components._line_ellipsis import ellipsize_line
from ._records import Child, child_items, format_value, text_of

if TYPE_CHECKING:
    from ...icon_set import IconSet

# Type alias for node renderer callback
NodeRenderer = Callable[[str, Any, int], Block]


def _get_tree_icons(icons: IconSet | None) -> tuple[str, str, str, str]:
    """Get tree branch characters from icons or ambient defaults."""
    from ...icon_set import current_icons

    ic = icons or current_icons()
    return ic.tree_branch, ic.tree_last, ic.tree_indent, ic.tree_space


def tree_lens(
    data: Any,
    zoom: int,
    width: int | None = None,
    *,
    node_renderer: NodeRenderer | None = None,
    icons: IconSet | None = None,
    fidelity: Fidelity | None = None,
) -> Block:
    """Render hierarchical data as an indented tree with branch characters.

    Supports:
    - Nested dicts, dataclasses and NamedTuples: keys as nodes, values as children
    - Lists, tuples and sets: items as children, numbered from 0 (a set in sorted order)
    - Tuples (label, children), children a list, dict or None: explicit tree structure
    - Objects with .children attribute: node protocol

    Any other value is a leaf, shown as ``key: value``.

    Zoom levels:
    - 0: Root label + child count
    - 1: Root + immediate children (single line each)
    - 2+: Full tree, depth expands with zoom; a node left closed shows its child count

    Args:
        data: Tree data in supported format.
        zoom: Zoom level (0-4).
        width: Columns to fill exactly, or None for as many as the tree takes.
        node_renderer: Optional (key, value, depth) -> Block for custom node formatting.
            Branch characters are added automatically; return content only. The
            returned Block must be exactly one row (height 1) — a node slot is an
            offer of height 1; a taller Block raises ContractError (it is not
            silently cropped to its first row). For multi-line node detail, nest
            it as child nodes rather than growing the slot.
        icons: Optional IconSet override (uses ambient if None).

    Returns:
        Block with rendered tree.
    """
    if width is not None and width <= 0:
        return Block.empty(0, 1)

    own_label, children = _tree_extract(data)
    label = "root" if own_label is None else own_label
    tree_branch, tree_last, tree_indent, tree_space = _get_tree_icons(icons)

    if zoom <= 0:
        # Root label + count only
        count = len(children) if children else 0
        if count:
            return Block.text(truncate_count(f"{label} [{count}]", width), Style(), width=width)
        return _tree_root(label, data, width)

    # Build tree rows
    rows: list[Block] = []

    # Root node
    if node_renderer is not None:
        # No branch prefix at the root; the callback owns the full width. Same
        # content-aware fitting as every child — never substitute the label.
        rows.append(_node_row(node_renderer, label, data, 0, "", width, width))
    else:
        rows.append(_tree_root(label, data, width))

    if children:
        _tree_render_children_themed(
            children,
            zoom - 1,
            width,
            "",
            rows,
            1,  # depth
            tree_branch,
            tree_last,
            tree_indent,
            tree_space,
            node_renderer,
        )

    return join_vertical(*rows)


def _tree_extract(data: Any) -> tuple[str | None, list[Child] | None]:
    """Extract (label, children); a container that names no label of its own has None."""
    # Tuple form: (label, children)
    if isinstance(data, tuple) and len(data) == 2 and not isinstance(data[0], Words):
        label, children = data
        if isinstance(label, str) and (children is None or isinstance(children, (list, dict))):
            return label, None if children is None else child_items(children)

    # Node protocol: has .children attribute
    if hasattr(data, "children") and not isinstance(data, dict):
        if isinstance(data.children, (list, tuple)):
            return text_of(data), child_items(data.children) or None
        return text_of(data), None

    children = child_items(data)
    if children:
        return None, children
    return " ".join(format_value(data).splitlines()), None


def _tree_render_children_themed(
    children: list[Child],
    remaining_zoom: int,
    width: int | None,
    prefix: str,
    rows: list[Block],
    depth: int,
    tree_branch: str,
    tree_last: str,
    tree_indent: str,
    tree_space: str,
    node_renderer: NodeRenderer | None,
) -> None:
    """Recursively render children with themed branch characters."""
    # Nodes dropped because indentation exhausts the width budget owe evidence
    # (RENDER_MODEL law 6): a muted ``… N nodes hidden`` line. Dropped siblings
    # are accumulated into the *current contiguous run* and flushed before the
    # next rendered sibling (and at parent exit), so the evidence sits where the
    # dropped group was — correct even when an unequal-width IconSet lets some
    # siblings drop while a later one fits (no equal-prefix-width assumption).
    skipped = 0  # nodes in the pending contiguous run of width-dropped siblings

    def flush_dropped() -> None:
        nonlocal skipped
        if skipped and width is not None:
            rows.append(_subtree_drop_evidence(skipped, width))
            skipped = 0

    for i, child in enumerate(children):
        key, value = child.key, child.value  # what a node_renderer is given: the app's own value
        is_last = i == len(children) - 1
        branch = tree_last if is_last else tree_branch
        continuation = tree_space if is_last else tree_indent

        own_label, grandchildren = _tree_extract(value)

        # Calculate available width for content
        branch_prefix = prefix + branch
        content_width = None if width is None else width - display_width(branch_prefix)

        if content_width is not None and content_width <= 0:
            # This node and every descendant the current zoom would render are
            # dropped; count them (no recursion below, so a skip nested in a
            # skipped subtree is folded into this one count, never re-emitted).
            skipped += _count_visible_nodes([child], remaining_zoom)
            continue

        # A sibling renders — close out any pending dropped run at its position.
        flush_dropped()

        if remaining_zoom <= 0 or grandchildren is None:
            # Leaf or zoom exhausted
            if node_renderer is not None:
                rows.append(
                    _node_row(node_renderer, key, value, depth, branch_prefix, content_width, width)
                )
            else:
                # Default formatting
                meant = child.meant
                own_label = own_label if meant is value else _tree_extract(meant)[0]
                spans = [Span(key)]
                if own_label is not None:
                    spans += [Span(": "), Span(own_label, meant_style(meant))]
                if grandchildren:
                    spans.append(Span(f" [{len(grandchildren)}]"))
                line = Line(tuple(spans))
                if content_width is not None:
                    line = ellipsize_line(line, content_width, whole_numbers=bool(grandchildren))
                rows.append(Line((Span(branch_prefix), *line.spans)).to_block(width))
        else:
            # Expand this branch
            if node_renderer is not None:
                rows.append(
                    _node_row(node_renderer, key, value, depth, branch_prefix, content_width, width)
                )
            else:
                text = key if own_label is None else f"{key}: {own_label}"
                if content_width is not None:
                    text = truncate_ellipsis(text, content_width)
                rows.append(Block.text(branch_prefix + text, Style(), width=width))

            _tree_render_children_themed(
                grandchildren,
                remaining_zoom - 1,
                width,
                prefix + continuation,
                rows,
                depth + 1,
                tree_branch,
                tree_last,
                tree_indent,
                tree_space,
                node_renderer,
            )

    flush_dropped()  # trailing run of dropped siblings at parent exit


def _render_node(node_renderer: NodeRenderer, key: str, value: Any, depth: int) -> Block:
    """Call ``node_renderer`` and enforce the one-row node-slot contract.

    A tree node slot is an offer of height 1 — the host-rung exactness precedent
    (a frame offer is honored exactly, never cropped or padded into compliance)
    carried to the lens seam. A returned Block of any other height is a contract
    violation raised loudly (ERRORS_DESIGN — ContractError, contract-time), never
    a silent crop to its first row.
    """
    block = node_renderer(key, value, depth)
    if block.height != 1:
        raise ContractError(
            f"node_renderer returned a Block of height {block.height}; a tree node "
            "slot is an offer of height 1 (return exactly one row). For multi-line "
            "node detail, nest the detail as child nodes — the tree already has a "
            "rung for depth"
        )
    return block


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


def _node_row(
    node_renderer: NodeRenderer,
    key: str,
    value: Any,
    depth: int,
    branch_prefix: str,
    content_width: int | None,
    width: int | None,
) -> Block:
    """Assemble one node row: branch prefix + fitted callback content, padded to
    ``width``. Shared by the root (empty prefix, full width) and every child, so
    the one-row contract and content-aware fitting apply through one path. The
    fitted content's refs are carried into the row; branch glyphs, and
    padding carry none (the ref lane stays ``None`` when nothing does).
    """
    content = _render_node(node_renderer, key, value, depth)
    branch_cells = list(
        Block.text(branch_prefix, Style(), width=display_width(branch_prefix)).row(0)
    )
    fitted_cells, fitted_refs = _fit_callback_row(content, content_width)
    row_cells = branch_cells + fitted_cells
    row_refs: list[str | None] = [None] * len(branch_cells) + fitted_refs
    while width is not None and len(row_cells) < width:
        row_cells.append(EMPTY_CELL)
        row_refs.append(None)
    refs = [row_refs] if any(r is not None for r in row_refs) else None
    return Block([row_cells], len(row_cells), refs=refs)


def _count_visible_nodes(children: list[Child], remaining_zoom: int) -> int:
    """Count the nodes the current zoom/expansion would render for ``children``.

    Mirrors the render exactly: a node is one row, and its children render only
    while ``remaining_zoom > 0`` — width-agnostic, because this is the count owed
    when *width* (not zoom) drops a subtree, so it reflects what the zoom would
    have shown rather than the raw subtree. A skip nested inside a skipped
    subtree is folded into this one count, never re-emitted.

    A cyclic node is redrawn by the renderer at every level until the zoom budget
    runs out, so the count must too. The walk is iterative by zoom level, keyed
    by container identity with a multiplicity (a big int): identity keeps a cycle
    frontier bounded to its distinct containers, while the multiplicity preserves
    every occurrence the renderer would draw — a finite, exact count with no
    unbounded recursion. Repro: a self-referential value dropped at
    ``remaining_zoom=4`` owes 5 (the node redrawn at zoom levels 4,3,2,1,0).
    """
    if remaining_zoom < 0 or not children:
        return 0
    total = 0
    # id(value) -> (value, occurrences) at the current zoom level.
    frontier: dict[int, tuple[Any, int]] = {}
    for _key, value, _declared in children:
        v, m = frontier.get(id(value), (value, 0))
        frontier[id(value)] = (v, m + 1)
    rz = remaining_zoom
    while frontier:
        total += sum(mult for _v, mult in frontier.values())
        if rz <= 0:
            break
        nxt: dict[int, tuple[Any, int]] = {}
        for value, mult in frontier.values():
            _, grandchildren = _tree_extract(value)
            if grandchildren is None:
                continue
            for _key, child, _declared in grandchildren:
                v, m = nxt.get(id(child), (child, 0))
                nxt[id(child)] = (v, m + mult)
        frontier = nxt
        rz -= 1
    return total


def _subtree_drop_evidence(count: int, width: int) -> Block:
    """A muted ``… N nodes hidden`` line for a width-dropped sibling group.

    Reuses the shared law-6 evidence-row vocabulary (``views._frame.evidence_row``)
    through its caller-wording seam — the same ambient ellipsis + ``muted`` role
    every other omission mark degrades through, width-exact — rather than
    inventing a second evidence idiom in the lens.
    """
    from .._frame import evidence_row

    noun = "node" if count == 1 else "nodes"
    return evidence_row(0, 0, width, label=f"{count} {noun} hidden")


def _tree_root(label: str, data: Any, width: int | None) -> Block:
    """A one-row block, marked if the label is cut."""
    line = Line((Span(label, meant_style(data)),))
    return (line if width is None else ellipsize_line(line, width)).to_block(width)
