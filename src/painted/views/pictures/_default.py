"""How painted shows a value nobody has made a picture of.

What a value is decides its picture, and only when it says so itself: several of one of your
classes are a ``Table``, and one that holds more of its own kind is a ``Tree``. Everything else
is written out as what it is: a dict or one record as its fields, a list as its items. A list
of numbers isn't a chart, and dicts that look alike aren't a table, until you say so.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import timedelta
from enum import Enum
from typing import Any

from ...core._text_width import (
    display_width,
    fit_marker,
    truncate,
    truncate_count,
    truncate_ellipsis,
)
from ._picture import Picture
from ._records import (
    asked_for_all,
    child_count,
    child_items,
    cut_text,
    format_value,
    holds_its_kind,
    holds_records,
    inline,
    is_namedtuple,
    joined,
    meant_fields,
    record_fields,
    said,
    text_of,
    whole_items,
)
from .table import Table
from .tree import Tree

from ...core.block import Block, Wrap
from ...core.cell import Style
from ...core.compose import fit_to_width, join_horizontal, join_vertical
from ...core.fidelity import Fidelity
from ...core.span import Line, Span
from ...core.zoom import Zoom
from ...icon_set import current_icons
from ...palette import current_palette
from ...vocabulary import meant_style
from ..components._line_ellipsis import ellipsize_line

# The most cells a list is drawn with before its long rows are folded. Every row of a block is
# as wide as the widest.
_LIST_CELLS = 20_000_000
_FOLDED = 200

# Absolute recursion floor for the built-in path. Zoom-decrement already bounds
# recursion for well-behaved data, but a high zoom on a deep (or cyclic) structure
# defeats it — this is the hard stop. What is below it is written on one row.
_MAX_DEPTH = 6
_EVERY_LEVEL = _MAX_DEPTH + 1  # the zoom that opens all of them

# Container markers, rendered in the palette's muted role.
_CYCLE_MARKER = "↻ <cycle>"


def _muted_marker(text: str, width: int | None) -> Block:
    """A marker in the palette's muted role (cycle/depth sentinels), width-exact
    when a width is offered and natural when it is ``None``."""
    style = current_palette().muted
    if width is not None and display_width(text) > width:
        text = truncate_ellipsis(text, width)
    return Block.text(text, style, width=width)


def draw(value: Any, width: int | None = None, fidelity: Fidelity = Fidelity()) -> Block:
    """The block of any value, drawn as ``paint()`` and ``run_cli`` do.

        draw(service.state)         # `degraded`, in the warning color
        draw(services, 60)          # a table, 60 columns wide

    ``width`` is exact, and None is as wide as it needs to be. A ``Block`` is itself, and a
    ``Table`` or another picture draws itself. For anything else, each depth opens one more
    level of it: ``-v`` one more than the default, ``-vv`` all of them, with amounts exactly.
    At depth 0 (``-q``) it's one row.
    """
    if isinstance(value, Block):
        return value
    if isinstance(value, Picture):
        return value.block(width, fidelity)
    if fidelity.depth <= Zoom.MINIMAL:
        return _one_row(value, width, fidelity)
    full = fidelity.depth >= Zoom.FULL
    zoom = max(fidelity.depth, _EVERY_LEVEL) if full else fidelity.depth + 1
    return _shown(value, zoom, width, fidelity, frozenset(), 0)


def arranged(value: Any) -> Picture | None:
    """The picture a value asks for by what it is, if any."""
    if _has_its_kind(value):
        return Tree(value)
    if isinstance(value, (list, tuple)) and value and not is_namedtuple(value):
        kind = type(value[0])
        declared = record_fields(value[0]) and not isinstance(value[0], dict)
        if declared and all(type(item) is kind for item in value):
            return Tree(value) if any(map(_has_its_kind, value)) else Table(value)
    return None


def _has_its_kind(value: Any) -> bool:
    kind = holds_its_kind(value)
    return kind is not None and bool(kind.held)


def opened(
    records: list[dict[Any, Any]],
    width: int | None,
    fidelity: Fidelity,
    seen: frozenset[int],
    depth: int,
    left_out: int,
) -> Block:
    """The rows of a table that hides something, each as its fields."""
    zoom = _EVERY_LEVEL if fidelity.depth >= Zoom.FULL else fidelity.depth + 1
    block = _shown(records, zoom, width, fidelity, seen, depth)
    if left_out:
        block = join_vertical(block, _footer(f"... +{left_out} more", width))
    return block


def _one_row(content: Any, width: int | None, fidelity: Fidelity) -> Block:
    """All that ``-q`` leaves: how many there are in a collection, anything else on its row."""
    if picture := arranged(content):
        return picture.block(width, fidelity)
    if isinstance(content, (list, tuple, set, frozenset)) and record_fields(content) is None:
        return _shown(content, 0, width, fidelity, frozenset(), 0)
    if isinstance(content, str) and not isinstance(content, Enum):
        content = " ".join(content.splitlines())
    return _shown(content, 1, width, fidelity, frozenset(), 0)


def _shown(
    content: Any,
    zoom: int,
    width: int | None,
    fidelity: Fidelity,
    seen: frozenset[int],
    depth: int,
) -> Block:
    """A value at ``zoom`` levels: 0 is a count, 1 is one row, and each one more opens a level
    of what is in it. ``seen`` holds the containers it is inside of, and ``depth`` how many.
    ``width`` is exact, or None for as wide as the content."""
    if width is not None and width <= 0:
        return Block.empty(0, 1)

    if content is None:
        return _render_scalar(content, zoom, width, fidelity)

    # Declared schema: an Enum renders as the scalar `TypeName.MEMBER` (checked
    # before the numeric/str scalar branch so IntEnum/StrEnum honor the name).
    if isinstance(content, Enum):
        return _render_enum(content, width)

    if isinstance(content, bool):
        # Check bool before int since bool is subclass of int
        return _render_scalar(content, zoom, width, fidelity)

    if isinstance(content, (str, int, float, timedelta)):
        return _render_scalar(content, zoom, width, fidelity)

    # From here down every branch recurses into children. A self-referential or
    # pathologically deep structure would otherwise blow the stack — guard both
    # before descending: cycle first (tighter), then the absolute floor.
    if id(content) in seen:
        return _muted_marker(_CYCLE_MARKER, width)
    if depth >= _MAX_DEPTH:
        line = Line(tuple(inline(content, fidelity)))
        return (line if width is None else ellipsize_line(line, width)).to_block(width)
    seen = seen | {id(content)}
    depth += 1
    if zoom >= 1 and (picture := arranged(content)):
        if isinstance(picture, Table):  # its rows can open, and hold this again
            return picture._block(width, fidelity, seen, depth)
        return picture.block(width, fidelity)

    if isinstance(content, dict):
        return _render_dict(content, zoom, width, fidelity, seen, depth)

    # Declared schema: a dataclass instance or a NamedTuple renders its fields through
    # the dict machinery. Every value routes back through the budgeted recursive path.
    if (declared := meant_fields(content)) is not None:
        return _render_dict(declared, zoom, width, fidelity, seen, depth)

    # list / tuple both are written as items (a tuple declares order). A NamedTuple
    # was handled above; a bare tuple lands here. The type label keeps the
    # zoom<=0 count honest — a tuple must not report itself as "list[N]".
    if isinstance(content, (list, tuple)):
        label = "tuple" if isinstance(content, tuple) else "list"
        return _render_list(list(content), zoom, width, fidelity, seen, depth, label=label)

    # frozenset is not a subclass of set, so it must be named explicitly — both
    # declare an unordered collection and are written as tags.
    if isinstance(content, (set, frozenset)):
        return _render_set(content, zoom, width, fidelity)

    # Fallback: treat as string representation
    return _render_scalar(text_of(content), zoom, width, fidelity)


def _render_enum(value: Enum, width: int | None) -> Block:
    """Render an Enum member as the scalar `TypeName.MEMBER`, width-exact when a
    width is offered and natural when it is ``None``. One of an app's ``Words`` is
    the word itself, in the style it declares.

    Named Flag combinations retain their name; values with `.name is None`
    fall back to the enum's own str() — never the misleading `TypeName.None`.
    The shared leaf formatter owns spelling; zoom and clipping remain here.
    """
    line = Line((said(value),))
    return (line if width is None else ellipsize_line(line, width)).to_block(width)


def _render_scalar(value: Any, zoom: int, width: int | None, fidelity: Fidelity) -> Block:
    """Render scalar values (str, int, float, bool, None) at zoom levels."""
    style = Style()

    if zoom <= 0:
        # Type name only
        type_name = type(value).__name__
        return Block.text(type_name, style, width=width)

    if asked_for_all(fidelity) and not (isinstance(value, str) and fidelity.has_char_limit):
        if isinstance(value, str):
            return Block.text(value, style, width=width, wrap=Wrap.WORD)
        line = Line(tuple(inline(value, fidelity)))
        return line.to_block(None) if width is None else line.wrap(width, wrap=Wrap.WORD)

    if zoom == 1:
        # Truncated value
        text = cut_text(value, fidelity) if isinstance(value, str) else format_value(value)
        if width is not None and display_width(text) > width:
            text = truncate_ellipsis(text, width)
        return Block.text(text, style, width=width)

    # zoom >= 2: full value (with length indicator for long strings). The
    # `max_str` cap is a char budget (fidelity.chars), not a width — it applies
    # under natural sizing too; only the final display-width clip is width-gated.
    max_str = fidelity.chars
    whole = text = format_value(value)
    if isinstance(value, str) and 0 < max_str < display_width(text):
        text = truncate(whole, max_str) + f"... [{len(value)} chars]"
    if width is not None and display_width(text) > width:
        # Without the count: cut, it would be a wrong one. Only text has a budget.
        limit = min(width, max_str) if isinstance(value, str) and max_str else width
        text = truncate_ellipsis(whole, limit)
    return Block.text(text, style, width=width)


def _render_dict(
    d: dict,
    zoom: int,
    width: int | None,
    fidelity: Fidelity,
    seen: frozenset[int],
    depth: int,
) -> Block:
    """A dict or a record as its fields."""
    style = Style()

    if zoom <= 0:
        # Count only
        text = truncate_count(f"dict[{len(d)}]", width)
        return Block.text(text, style, width=width)

    if zoom == 1:
        # Compact key: value pairs, comma-separated
        if not d:
            return Block.text("{}", style, width=width)
        shown, more = _within_lines(d.items(), fidelity)
        spans: list[Span] = []
        for k, v in shown:
            spans.append(Span(f"{', ' if spans else ''}{text_of(k)}: "))
            spans += inline(v, fidelity)
        return _with_count(spans, more, width).to_block(width)

    # zoom >= 2: key-value table
    if not d:
        return Block.text("{}", style, width=width)

    if len(d) == 1:
        ((key, value),) = d.items()
        key_style = Style(bold=True)
        key_text = f"{text_of(key)}:"
        # Natural sizing: the key column is its own content plus the single gap
        # column; the value renders natural (None). An int budget splits in half.
        key_col_width = (
            display_width(key_text) + 1
            if width is None
            else min(display_width(key_text) + 1, width // 2)
        )
        if display_width(key_text) > key_col_width:
            key_text = truncate_ellipsis(key_text, key_col_width)
        val_col_width = None if width is None else max(1, width - key_col_width)
        key_block = Block.text(key_text, key_style, width=key_col_width)
        # The one name for what are records is no level of its own.
        nested_zoom = zoom if holds_records(value) else max(1, zoom - 1)
        val_block = _shown(value, nested_zoom, val_col_width, fidelity, seen, depth)
        return join_horizontal(key_block, val_block)

    rows: list[Block] = []
    key_style = Style(bold=True)

    items, left_out = _limited(list(d.items()), fidelity)

    # Calculate key column width (max key length + 2 for ": "). Natural sizing
    # keeps the whole key column (no half-budget cap) and renders values natural.
    max_key_len = max((display_width(text_of(k)) for k, _ in items), default=0)
    key_col_width = max_key_len + 2 if width is None else min(max_key_len + 2, width // 2)
    val_col_width = None if width is None else max(1, width - key_col_width)

    for key, value in items:
        key_text = text_of(key) + ":"
        if display_width(key_text) > key_col_width:
            key_text = truncate_ellipsis(key_text, key_col_width)
        key_block = Block.text(key_text, key_style, width=key_col_width)

        # Render value recursively with reduced zoom
        nested_zoom = max(0, zoom - 1)
        val_block = _shown(value, nested_zoom, val_col_width, fidelity, seen, depth)

        row = join_horizontal(key_block, val_block)
        rows.append(row)

    if left_out:
        footer = _footer(f"... +{left_out} more", width)
        rows.append(footer)

    if not rows:
        return Block.text("{}", style, width=width)

    return join_vertical(*rows)


def _render_list(
    lst: list,
    zoom: int,
    width: int | None,
    fidelity: Fidelity,
    seen: frozenset[int],
    depth: int,
    label: str = "list",
) -> Block:
    """A list as its items. ``label`` says what it is where only a count is shown."""
    style = Style()

    if zoom <= 0:
        # Count only
        text = truncate_count(f"{label}[{len(lst)}]", width)
        return Block.text(text, style, width=width)

    if not lst:
        return Block.text("[]", style, width=width)

    # One row, unless there are records in it: those are a row each.
    if zoom == 1 and not holds_records(lst):
        shown, more = _within_lines(lst, fidelity)
        items: list[Span] = []
        columns = 0
        for item in shown:
            items += inline(item, fidelity)
            columns += items[-1].width + 2 * (len(items) > 1)  # ", "
            if width is not None and columns > width:
                return _whole_items(items, width).to_block(width)
        return _with_count(joined(items), more, width).to_block(width)

    # A vertical list
    visible, left_out = _limited(lst, fidelity)

    rows: list[Block] = []
    prefix_width = 2  # "- "
    item_width = None if width is None else max(1, width - prefix_width)

    for item in visible:
        # Render item recursively with reduced zoom
        nested_zoom = max(1, zoom - 1)
        item_block = _shown(item, nested_zoom, item_width, fidelity, seen, depth)

        # Prefix with "- "
        prefix_block = Block.text("- ", Style(dim=True))

        # Join prefix with first row of item, keep remaining rows aligned
        if item_block.height == 1:
            row = join_horizontal(prefix_block, item_block)
            rows.append(row)
        else:
            # Multi-row item: prefix first row, indent remaining
            from ...core.cell import Cell

            first_row_cells = [Cell("-", Style(dim=True)), Cell(" ", Style())]
            first_row_cells.extend(item_block.row(0))
            rows.append(Block([first_row_cells], len(first_row_cells)))

            for row_idx in range(1, item_block.height):
                indent_cells = [Cell(" ", Style()), Cell(" ", Style())]
                indent_cells.extend(item_block.row(row_idx))
                rows.append(Block([indent_cells], len(indent_cells)))

    if left_out:
        footer = _footer(f"... +{left_out} more", width)
        rows.append(footer)

    # Fit to exact width: the "- " prefix can push a row past its budget at narrow
    # widths; this clamps every row (and, via recursion, nested lists) to the
    # contract. Natural sizing has no width to fit to — rows already size to
    # content, so join and return them as-is.
    if width is None:
        return join_vertical(*_folded(rows))
    return fit_to_width(join_vertical(*rows), width)


def _folded(rows: list[Block]) -> list[Block]:
    """The rows, the longest of them on several, if as they are they'd fill the memory: one
    value of 20,000 characters would make each of 100,000 rows that wide."""
    height = sum(row.height for row in rows)
    if height * max(row.width for row in rows) <= _LIST_CELLS:
        return rows
    most = max(_FOLDED, _LIST_CELLS // height)
    folded: list[Block] = []
    for block in rows:
        if block.width <= most:
            folded.append(block)
            continue
        for y in range(block.height):
            cells = block.row(y)
            while cells:
                end = most
                while 0 < end < len(cells) and not cells[end].char:  # half of a wide one
                    end -= 1
                folded.append(Block([cells[:end]], len(cells[:end])))
                cells = cells[end:]
    return folded


def _render_set(s: set | frozenset, zoom: int, width: int | None, fidelity: Fidelity) -> Block:
    """Render set/frozenset at zoom levels. Natural sizing (width None) keeps
    every tag the budget allows; an int width counts the tags it has no room for."""
    style = Style()

    if zoom <= 0:
        # Count only
        text = truncate_count(f"set[{len(s)}]", width)
        return Block.text(text, style, width=width)

    # zoom >= 1: inline tags [a] [b] [c]
    if not s:
        return Block.text("{}", style, width=width)

    tags = [(Span("["), *inline(item, fidelity), Span("]")) for item in sorted(s, key=text_of)]
    shown, more = _within_lines(tags, fidelity)
    if width is not None:
        texts = ["".join([span.text for span in tag]) for tag in shown]
        fit = whole_items(texts, " ", width, len(s) - len(shown))
        if fit is None:
            return Block.text(truncate_count(f"set[{len(s)}]", width), style, width=width)
        shown, more = shown[: fit[0]], fit[1]
    spans = [span for tag in shown for span in (Span(" "), *tag)]
    return Line((*spans[1:], Span(more))).to_block(width)


def _whole_items(items: list[Span], width: int) -> Line:
    """The items that fit whole with an ellipsis after them, or the first, cut."""
    for n in range(len(items) - 1, 0, -1):
        line = Line(tuple(joined([*items[:n], Span(current_icons().ellipsis)])))
        if line.width <= width:
            return line
    return ellipsize_line(Line(tuple(joined(items))), width, whole_numbers=True)


def _with_count(spans: list[Span], more: str, width: int | None) -> Line:
    """What there is to say and the count of what was left out of it. If the count does not
    fit, it goes as a whole, since half of it would be another number, and a mark stands for it."""
    line = Line((*spans, Span(more)))
    if width is None or line.width <= width:
        return line
    if more:
        line = Line((*spans, Span(" ...")))
        if line.width <= width:
            return line
        line = Line((*spans, Span(f" {current_icons().ellipsis}")))
    return ellipsize_line(line, width, whole_numbers=True)


def _limited(items: list[Any], fidelity: Fidelity) -> tuple[list[Any], int]:
    """The items that are shown, and how many are not."""
    most = fidelity.lines
    return (items[:most], len(items) - most) if 0 < most < len(items) else (items, 0)


def _footer(marker: str, width: int | None) -> Block:
    """The row that counts what is left out."""
    text = marker if width is None else fit_marker(marker, width)
    return Block.text(text, Style(dim=True), width=width)


def _within_lines(items: Collection[Any], fidelity: Fidelity) -> tuple[list[Any], str]:
    """The items the ``lines`` budget keeps, and the count of those it leaves out."""
    if not fidelity.has_line_limit or len(items) <= fidelity.lines:
        return list(items), ""
    return list(items)[: fidelity.lines], f" ... +{len(items) - fidelity.lines} more"
