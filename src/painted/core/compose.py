"""Composition functions for Block: join, pad, border, truncate, vslice."""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import NamedTuple

from ._row_ops import cell_of, cells_from_text, ellipsized
from ._text_width import display_width, truncate_ellipsis
from .block import Block, _ALIAS_UNSET, _resolve_ref_alias
from .borders import ROUNDED, BorderChars
from .cell import Cell, Style
from .errors import ContractError
from ..icon_set import current_icons


class Align(Enum):
    START = "start"  # top or left
    CENTER = "center"
    END = "end"  # bottom or right


# Cached default-style space cell for gap/pad operations.
_SPACE_CELL = Cell(" ", Style())


def _made(
    rows: Sequence[Sequence[Cell]],
    width: int,
    *,
    ref: str | None = None,
    refs: Sequence[Sequence[str | None]] | None = None,
) -> Block:
    """A Block of rows put together here out of whole characters, so there is nothing to check."""
    lanes = None if refs is None else tuple(map(tuple, refs))
    return Block._create(tuple(map(tuple, rows)), width, ref=ref, refs=lanes)


def join_horizontal(*blocks: Block, gap: int = 0, align: Align = Align.START) -> Block:
    """Join blocks left-to-right with optional gap and vertical alignment."""
    if not blocks:
        return Block.empty(0, 0)

    height, gap = max(b.height for b in blocks), max(gap, 0)
    rows: list[list[Cell]] = [[] for _ in range(height)]
    refs: list[list[str | None]] | None = [[] for _ in range(height)] if _linked(blocks) else None

    for i, block in enumerate(blocks):
        offset = _valign_offset(block.height, height, align)
        blank = [_SPACE_CELL] * block.width
        between = gap if i < len(blocks) - 1 else 0
        for y in range(height):
            inside = 0 <= y - offset < block.height
            rows[y] += block.row(y - offset) if inside else blank
            if refs is not None:
                refs[y] += (block.ref_row(y - offset) if inside else None) or [None] * block.width
            if between:
                rows[y] += [_SPACE_CELL] * between
                if refs is not None:
                    refs[y] += [None] * between

    return _made(rows, sum(b.width for b in blocks) + gap * (len(blocks) - 1), refs=refs)


def _linked(blocks: Sequence[Block]) -> bool:
    return any(b.ref is not None or b._refs is not None for b in blocks)


def join_vertical(*blocks: Block, gap: int = 0, align: Align = Align.START) -> Block:
    """Join blocks top-to-bottom with optional gap and horizontal alignment."""
    if not blocks:
        return Block.empty(0, 0)

    width = max(b.width for b in blocks)
    rows: list[tuple[Cell, ...]] = []
    refs: list[tuple[str | None, ...]] | None = [] if _linked(blocks) else None

    for i, block in enumerate(blocks):
        left = _halign_offset(block.width, width, align)
        right = width - left - block.width
        before, after = (_SPACE_CELL,) * left, (_SPACE_CELL,) * right
        rows += [before + block.row(y) + after for y in range(block.height)]
        between = max(gap, 0) if i < len(blocks) - 1 else 0
        rows += [(_SPACE_CELL,) * width] * between
        if refs is not None:
            none = (None,) * block.width
            refs += [
                ((None,) * left + (block.ref_row(y) or none) + (None,) * right)
                for y in range(block.height)
            ]
            refs += [(None,) * width] * between

    return _made(rows, width, refs=refs)


def pad(
    block: Block,
    *,
    left: int = 0,
    right: int = 0,
    top: int = 0,
    bottom: int = 0,
    style: Style = Style(),
) -> Block:
    """Add empty cell padding around a block. Less than none is none."""
    left, right, top, bottom = max(left, 0), max(right, 0), max(top, 0), max(bottom, 0)
    width = left + block.width + right
    space = cell_of(" ", style)
    before, after, blank = (space,) * left, (space,) * right, (space,) * width
    rows = [blank] * top
    rows += [before + block.row(y) + after for y in range(block.height)]
    rows += [blank] * bottom
    if block._refs is None:
        return Block._create(tuple(rows), width, ref=block.ref)

    none = (None,) * width
    refs = [none] * top
    refs += [(None,) * left + row + (None,) * right for row in block._refs]
    refs += [none] * bottom
    return Block._create(tuple(rows), width, refs=tuple(refs))


def border(
    block: Block,
    chars: BorderChars = ROUNDED,
    style: Style = Style(),
    title: str | None = None,
    title_style: Style | None = None,
    ref: str | None = None,
    id: object = _ALIAS_UNSET,
) -> Block:
    """Wrap a block with a 1-cell border, optionally with a title in the top row."""
    ref = _resolve_ref_alias(ref, id, spelling="border(id=)")
    for part, char in vars(chars).items():
        # `crossing` is drawn by tables, whose separators may be wider.
        if part != "crossing" and display_width(char) != 1:
            raise ContractError(f"a border is one column wide, and {char!r} is not")
    new_width = block.width + 2
    rows: list[list[Cell] | tuple[Cell, ...]] = []
    has_refs = (ref is not None) or (block._refs is not None)
    refs_rows: list[list[str | None]] | None = [] if has_refs else None
    border_ref: str | None = ref
    if border_ref is None and block._refs is None:
        border_ref = block.ref

    # Top border
    horizontal_cell = cell_of(chars.horizontal, style)
    top_row: list[Cell] | tuple[Cell, ...]
    if refs_rows is None and title is None:
        top_row = (
            (cell_of(chars.top_left, style),)
            + (horizontal_cell,) * block.width
            + (cell_of(chars.top_right, style),)
        )
    else:
        top_row = (
            [cell_of(chars.top_left, style)]
            + [horizontal_cell] * block.width
            + [cell_of(chars.top_right, style)]
        )

    if title:
        # After the corner and one cell of the edge, and up to the other corner. A space
        # goes before a title that isn't whole.
        room = block.width - 1
        spaced = (text for text in (f" {title} ", f" {title}") if display_width(text) <= room)
        text = next(spaced, truncate_ellipsis(title, room))
        run = cells_from_text(text, style if title_style is None else title_style)
        top_row = [*top_row[:2], *run, *top_row[2 + len(run) :]]

    if refs_rows is None and isinstance(top_row, list):
        top_row = tuple(top_row)
    rows.append(top_row)
    if refs_rows is not None:
        refs_rows.append([border_ref] * new_width)

    # Content rows with vertical borders
    vertical_cell = cell_of(chars.vertical, style)
    if refs_rows is None:
        for row_idx in range(block.height):
            rows.append((vertical_cell, *block.row(row_idx), vertical_cell))
    else:
        for row_idx in range(block.height):
            rows.append([vertical_cell] + list(block.row(row_idx)) + [vertical_cell])
            inner_refs: list[str | None]
            if block._refs is not None:
                inner_refs = list(block._refs[row_idx])
            elif block.ref is not None:
                inner_refs = [block.ref] * block.width
            else:
                inner_refs = [None] * block.width
            refs_rows.append([border_ref] + inner_refs + [border_ref])

    # Bottom border
    if refs_rows is None:
        bottom_row = (
            (cell_of(chars.bottom_left, style),)
            + (horizontal_cell,) * block.width
            + (cell_of(chars.bottom_right, style),)
        )
    else:
        bottom_row = (
            [cell_of(chars.bottom_left, style)]
            + [horizontal_cell] * block.width
            + [cell_of(chars.bottom_right, style)]
        )
    rows.append(bottom_row)
    if refs_rows is not None:
        refs_rows.append([border_ref] * new_width)

    if refs_rows is None:
        return Block._create(tuple(rows), new_width, ref=block.ref)
    return _made(rows, new_width, refs=refs_rows)


def truncate(block: Block, width: int, ellipsis: str | None = None) -> Block:
    """Truncate a block to width, appending ellipsis if truncated.

    ``ellipsis=None`` (the default) reads the ambient ``IconSet.ellipsis`` so the
    marker degrades to ASCII under ``use_icons(ASCII_ICONS)``; pass an explicit
    string to override.
    """
    width = max(width, 0)
    if block.width <= width:
        return block

    if ellipsis is None:
        ellipsis = current_icons().ellipsis
    lanes = block._refs or [None] * block.height
    cut = [ellipsized(block.row(y), refs, width, ellipsis) for y, refs in enumerate(lanes)]
    refs_rows = None if block._refs is None else [refs or [] for _, refs in cut]
    return _made([row for row, _ in cut], width, ref=block.ref, refs=refs_rows)


def rule(width: int, *, char: str | None = None, style: Style | None = None) -> Block:
    """A horizontal divider: one row of ``char`` exactly ``width`` columns wide.

    ``char=None`` (the default) reads the ambient ``IconSet.rule`` so the divider
    degrades to ASCII (``-``) under ``use_icons(ASCII_ICONS)``; ``style=None``
    reads ``current_palette().muted``. Honors the width contract exactly (clipped
    or padded to ``width``); ``width <= 0`` yields an empty block.

    Consumers were hand-drawing ``char * n`` plus a fallback; this is the general
    form (a second consumer beyond siftd justified graduating it into painted).
    """
    if width <= 0:
        return Block.empty(0, 0)
    if char is None:
        from ..icon_set import current_icons

        char = current_icons().rule
    if style is None:
        from ..palette import current_palette

        style = current_palette().muted
    return Block.text(char * width, style, width=width)


def fit_to_width(block: Block, width: int) -> Block:
    """Resize a block to EXACTLY ``width`` columns.

    Truncate (with ellipsis) if wider, pad with spaces on the right if narrower,
    identity if already exact. The block-level realization of painted's width
    contract — a passed width is exact (see docs/PRIMITIVES.md). Height is
    unchanged: this is a horizontal-only fit, so it clips rather than reflows. To
    grow height instead of clipping, wrap the content first via
    ``Block.text(..., width=width, wrap=...)`` (which pads each wrapped row to
    width), then this is a no-op. Dissolves to ``compose(truncate, pad)``.
    """
    if width < 0:
        width = 0
    if block.width == width:
        return block
    if block.width > width:
        return truncate(block, width)
    return pad(block, right=width - block.width)


class BudgetFit(NamedTuple):
    """Result of fitting labelled fields into a width budget (``budget_fields``).

    ``text`` is the kept fields, each truncated to fit, joined by the separator.
    ``dropped`` is the number of display columns of field *content* that did not
    appear — from both per-field truncation and whole-field drops, separators
    excluded. The caller turns it into an overflow hint (e.g. ``[+Nc]``) and owns
    that badge's layout; this owns only the allocation.
    """

    text: str
    dropped: int


def budget_fields(
    fields: Sequence[str],
    width: int,
    *,
    min_field: int = 12,
    sep: str = " · ",
) -> BudgetFit:
    """Fit ordered labelled fields into a ``width`` budget, shrink-then-drop.

    A trailing-slot allocator. Render the longest contiguous *prefix* of the
    (non-empty) fields such that each one either fits whole or truncates to at
    least ``min_field`` display columns: the first field claims the full budget,
    each later field pays the separator cost, then takes whatever remains. The
    cutoff is the first field that can be shown as neither — order *is* priority,
    so once a field can't be shown, every field after it drops too (the dropped
    tail becomes the caller's overflow hint instead). ``min_field`` is a *nub*
    floor: it gates truncation only — a field that fits whole is always kept,
    even into a slot narrower than ``min_field`` (a complete short value is not a
    nub). Empty fields are skipped. Width is display columns (wcwidth), so the
    fit is correct for wide/combining characters — counting ``len()`` would
    mis-budget CJK and emoji.

    This is the *shrink-then-drop* track-sizer. It is deliberately distinct from
    ``resolve_column_widths`` (the table sizer): that one keeps every column and
    distributes slack to ``Fill`` columns proportionally, clamping (never
    dropping) at ``min_width`` and never shrinking over-budget content; this one
    keeps an ordered *prefix* of fields, shrinks each to fit, and drops the rest.
    They share only separator accounting — two contracts, not one. (When a second
    drop-style consumer appears, or ``resolve_column_widths`` grows its
    controlled-shrink follow-up, the two may unify under one prioritized
    track-sizer; today the policies are genuinely different.)

    Presentation stays with the caller: the overflow badge and any empty-field
    fallback (e.g. substitute the first non-label field) are the caller's, so
    this function pulls no palette/Style into a pure character-budget contract.

    Returns a :class:`BudgetFit`: ``text`` (kept fields joined by ``sep``) and
    ``dropped`` (Σ field columns − rendered columns; ``0`` iff every field fit
    whole — truncation and whole-field drops both contribute, separators excluded).
    """
    nonempty = [(f, w) for f in fields if (w := display_width(f)) > 0]
    total = sum(w for _, w in nonempty)
    sep_width = display_width(sep)
    parts: list[str] = []
    kept = 0
    remaining = width
    for field, field_width in nonempty:
        sep_cost = sep_width if parts else 0
        available = remaining - sep_cost
        if field_width <= available:
            rendered = field  # fits whole — kept even if available < min_field
        elif available >= min_field:
            rendered = truncate_ellipsis(field, available)  # room for a non-nub prefix
        else:
            break  # neither whole nor a ≥min_field truncation → drop this field and the rest
        rendered_width = display_width(rendered)
        parts.append(rendered)
        kept += rendered_width
        remaining -= sep_cost + rendered_width
    return BudgetFit(text=sep.join(parts), dropped=total - kept)


def vslice(block: Block, offset: int, height: int) -> Block:
    """Extract a vertical slice of rows [offset, offset+height) from a block.

    Clamps offset to [0, block.height]. If offset+height exceeds block height,
    returns fewer rows (no padding). If offset >= block height, returns an
    empty block preserving the original width.
    """
    offset = max(0, min(offset, block.height))
    end = min(offset + height, block.height)

    if offset >= end:
        return Block.empty(block.width, 0, ref=block.ref)

    rows = [list(block.row(r)) for r in range(offset, end)]
    if block._refs is None:
        return _made(rows, block.width, ref=block.ref)
    refs_rows = [list(block._refs[r]) for r in range(offset, end)]
    return _made(rows, block.width, refs=refs_rows)


def _valign_offset(block_height: int, container_height: int, align: Align) -> int:
    """Calculate vertical offset for alignment within a container."""
    diff = container_height - block_height
    if align == Align.START:
        return 0
    elif align == Align.CENTER:
        return diff // 2
    else:  # END
        return diff


def _halign_offset(block_width: int, container_width: int, align: Align) -> int:
    """Calculate horizontal offset for alignment within a container."""
    diff = container_width - block_width
    if align == Align.START:
        return 0
    elif align == Align.CENTER:
        return diff // 2
    else:  # END
        return diff


def join_responsive(
    *blocks: Block,
    available_width: int,
    gap: int = 0,
    align: Align = Align.START,
) -> Block:
    """Join blocks horizontally if they fit, vertically if not.

    Args:
        blocks: Blocks to compose
        available_width: Container width to fit within
        gap: Space between blocks
        align: Alignment for both orientations

    Returns:
        Horizontal join if total width fits, vertical join otherwise.
    """
    if not blocks:
        return Block.empty(0, 0)

    total_width = sum(b.width for b in blocks) + gap * (len(blocks) - 1)

    if total_width <= available_width:
        return join_horizontal(*blocks, gap=gap, align=align)
    else:
        return join_vertical(*blocks, gap=gap, align=align)
