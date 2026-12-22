"""Composition functions for Block: join, pad, border, truncate, vslice."""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import NamedTuple

from ._row_ops import blank_cell, cell_of, cells_from_text, row_prefix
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

    max_height = max(b.height for b in blocks)
    total_width = sum(b.width for b in blocks) + gap * (len(blocks) - 1)

    has_refs = any((b.ref is not None) or (b._refs is not None) for b in blocks)
    gap_cell = _SPACE_CELL
    if not has_refs:
        if gap == 0 and align is Align.START and all(b.height == max_height for b in blocks):
            n = len(blocks)
            if n == 2:
                b0, b1 = blocks
                return Block._create(
                    tuple(b0.row(i) + b1.row(i) for i in range(max_height)),
                    total_width,
                )
            if n == 3:
                b0, b1, b2 = blocks
                return Block._create(
                    tuple(b0.row(i) + b1.row(i) + b2.row(i) for i in range(max_height)),
                    total_width,
                )
            rows: list[tuple[Cell, ...]] = []
            for row_idx in range(max_height):
                row = tuple()
                for block in blocks:
                    row += block.row(row_idx)
                rows.append(row)
            return Block._create(tuple(rows), total_width)

        rows: list[tuple[Cell, ...]] = [tuple() for _ in range(max_height)]
        gap_cells = (gap_cell,) * gap
        for i, block in enumerate(blocks):
            # Calculate vertical offset for alignment
            offset = _valign_offset(block.height, max_height, align)
            blank_row = (gap_cell,) * block.width

            for row_idx in range(max_height):
                src_row = row_idx - offset
                if 0 <= src_row < block.height:
                    rows[row_idx] += block.row(src_row)
                else:
                    rows[row_idx] += blank_row

                # Add gap cells between blocks (not after the last)
                if i < len(blocks) - 1 and gap > 0:
                    rows[row_idx] += gap_cells

        return Block._create(tuple(rows), total_width)

    rows: list[list[Cell]] = [[] for _ in range(max_height)]
    refs_rows: list[list[str | None]] = [[] for _ in range(max_height)]

    for i, block in enumerate(blocks):
        # Calculate vertical offset for alignment
        offset = _valign_offset(block.height, max_height, align)

        for row_idx in range(max_height):
            src_row = row_idx - offset
            if 0 <= src_row < block.height:
                rows[row_idx].extend(block.row(src_row))
                if block._refs is not None:
                    refs_rows[row_idx].extend(block._refs[src_row])
                elif block.ref is not None:
                    refs_rows[row_idx].extend([block.ref] * block.width)
                else:
                    refs_rows[row_idx].extend([None] * block.width)
            else:
                rows[row_idx].extend([gap_cell] * block.width)
                refs_rows[row_idx].extend([None] * block.width)

            # Add gap cells between blocks (not after the last)
            if i < len(blocks) - 1 and gap > 0:
                rows[row_idx].extend([gap_cell] * gap)
                refs_rows[row_idx].extend([None] * gap)

    return _made(rows, total_width, refs=refs_rows)


def join_vertical(*blocks: Block, gap: int = 0, align: Align = Align.START) -> Block:
    """Join blocks top-to-bottom with optional gap and horizontal alignment."""
    if not blocks:
        return Block.empty(0, 0)

    max_width = max(b.width for b in blocks)
    pad_cell = _SPACE_CELL

    rows: list[list[Cell] | tuple[Cell, ...]] = []
    has_refs = any((b.ref is not None) or (b._refs is not None) for b in blocks)
    refs_rows: list[list[str | None]] | None = [] if has_refs else None

    if refs_rows is None:
        gap_row = (pad_cell,) * max_width
        for i, block in enumerate(blocks):
            offset = _halign_offset(block.width, max_width, align)
            pad_left = (pad_cell,) * offset
            pad_right = (pad_cell,) * (max_width - offset - block.width)
            for row_idx in range(block.height):
                rows.append(pad_left + block.row(row_idx) + pad_right)
            if i < len(blocks) - 1 and gap > 0:
                for _ in range(gap):
                    rows.append(gap_row)
        return Block._create(tuple(rows), max_width)

    for i, block in enumerate(blocks):
        offset = _halign_offset(block.width, max_width, align)

        for row_idx in range(block.height):
            row: list[Cell] = []
            row_refs: list[str | None] = []
            # Left padding
            if offset > 0:
                row.extend([pad_cell] * offset)
                row_refs.extend([None] * offset)
            # Block content
            row.extend(block.row(row_idx))
            if block._refs is not None:
                row_refs.extend(block._refs[row_idx])
            elif block.ref is not None:
                row_refs.extend([block.ref] * block.width)
            else:
                row_refs.extend([None] * block.width)
            # Right padding
            right_pad = max_width - offset - block.width
            if right_pad > 0:
                row.extend([pad_cell] * right_pad)
                row_refs.extend([None] * right_pad)
            rows.append(row)
            refs_rows.append(row_refs)

        # Insert gap rows between blocks (not after the last)
        if i < len(blocks) - 1 and gap > 0:
            for _ in range(gap):
                rows.append([pad_cell] * max_width)
                refs_rows.append([None] * max_width)

    if refs_rows is None:
        return _made(rows, max_width)
    return _made(rows, max_width, refs=refs_rows)


def pad(
    block: Block,
    *,
    left: int = 0,
    right: int = 0,
    top: int = 0,
    bottom: int = 0,
    style: Style = Style(),
) -> Block:
    """Add empty cell padding around a block."""
    new_width = block.width + left + right
    space = cell_of(" ", style)

    rows: list[list[Cell] | tuple[Cell, ...]] = []
    refs_rows: list[list[str | None]] | None = [] if block._refs is not None else None

    if refs_rows is None:
        pad_left = (space,) * left
        pad_right = (space,) * right
        pad_row = (space,) * new_width
        for _ in range(top):
            rows.append(pad_row)
        for row_idx in range(block.height):
            rows.append(pad_left + block.row(row_idx) + pad_right)
        for _ in range(bottom):
            rows.append(pad_row)
        return Block._create(tuple(rows), new_width, ref=block.ref)

    # Top padding
    for _ in range(top):
        rows.append([space] * new_width)
        refs_rows.append([None] * new_width)

    # Content rows with left/right padding
    for row_idx in range(block.height):
        row: list[Cell] = []
        row_refs: list[str | None] = []
        if left > 0:
            row.extend([space] * left)
            row_refs.extend([None] * left)
        row.extend(block.row(row_idx))
        row_refs.extend(block._refs[row_idx])
        if right > 0:
            row.extend([space] * right)
            row_refs.extend([None] * right)
        rows.append(row)
        refs_rows.append(row_refs)

    # Bottom padding
    for _ in range(bottom):
        rows.append([space] * new_width)
        refs_rows.append([None] * new_width)

    return _made(rows, new_width, refs=refs_rows)


def _paint_title_run(top_row: list[Cell], text: str, style: Style, pos: int, limit: int) -> int:
    """Paint ``text`` into ``top_row`` starting at ``pos``, stopping at ``limit`` (inclusive).

    Returns the position just past the last painted cell, so the caller can
    place a trailing space when room remains.
    """
    cells = cells_from_text(text, style, max_width=limit - pos + 1)
    top_row[pos : pos + len(cells)] = cells
    return pos + len(cells)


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

    # Paint title into top row if provided
    title_width = display_width(title) if title else 0
    # Title is painted starting at index 2 (leaving one horizontal cell intact).
    # Ensure we don't overwrite the top_right corner.
    if title and block.width >= title_width + 3:
        ts = title_style if title_style is not None else style
        pos = 2  # start after top_left + 1 padding cell
        # Space before title
        space_cell = cell_of(" ", ts)
        top_row[pos] = space_cell
        pos += 1
        pos = _paint_title_run(top_row, title, ts, pos, block.width)
        # Space after title
        if pos <= block.width:
            top_row[pos] = space_cell
    elif title:
        # Both chrome spaces don't fit (that's the branch above) — a supplied
        # title is declared content, so silence here would be a knowing drop
        # (law 6). Degrade by title_width against the same interior capacity
        # (positions 2..block.width, one horizontal cell always left intact
        # before it) the full-fit branch uses, never by how much room the
        # marker needs — a chrome space must never be kept at the cost of a
        # real title cell when the complete title would otherwise fit whole.
        ts = title_style if title_style is not None else style
        capacity = block.width - 1
        if capacity >= title_width + 1:
            # The complete title fits with a leading space, just not a
            # trailing one.
            pos = 2
            top_row[pos] = cell_of(" ", ts)
            pos += 1
            _paint_title_run(top_row, title, ts, pos, block.width)
        elif capacity >= title_width:
            # The complete title fits, but there's no room for any chrome.
            _paint_title_run(top_row, title, ts, 2, block.width)
        else:
            # The title itself must be cut — no chrome to spare either, so
            # ellipsize into the full remaining capacity. The physical-space
            # waiver applies when not even one title cell + the mark fits —
            # but "one title cell" isn't always one column: a wide (2-col)
            # leading character needs two, and truncate_ellipsis silently
            # drops a glyph it can't fit half of, returning the bare marker
            # with no title content behind it (evidence of nothing). A
            # leading zero-width combiner defeats a plain string-inequality
            # check the same way: truncate_ellipsis keeps the combiner (it
            # occupies zero display columns, so it always "fits"), producing
            # a result that differs from the marker as a string while still
            # painting no visible title glyph. So measure the *display width*
            # of the non-marker portion, not string equality.
            marker = current_icons().ellipsis
            marker_w = display_width(marker)
            if capacity >= 1 + marker_w:
                ellipsized = truncate_ellipsis(title, capacity, ellipsis=marker)
                content = ellipsized[: -len(marker)] if marker else ellipsized
                if display_width(content) > 0:
                    _paint_title_run(top_row, ellipsized, ts, 2, block.width)
                # else: the cut left no paintable title glyph — waive rather
                # than paint a mark with nothing visible behind it.
            # else: bare border — the physical-space waiver.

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
        from ..icon_set import current_icons

        ellipsis = current_icons().ellipsis
    ellipsis_width = display_width(ellipsis)
    rows: list[list[Cell]] = []
    refs_rows: list[list[str | None]] | None = [] if block._refs is not None else None
    for row_idx in range(block.height):
        src_row = block.row(row_idx)
        src_refs = block._refs[row_idx] if block._refs is not None else None
        if width == 0:
            rows.append([])
            if refs_rows is not None:
                refs_rows.append([])
        else:
            if ellipsis_width <= 0:
                prefix_budget = width
            elif ellipsis_width >= width:
                prefix_budget = 0
            else:
                prefix_budget = width - ellipsis_width

            prefix_cells = list(row_prefix(src_row, prefix_budget))
            used = len(prefix_cells)
            prefix_refs = None if src_refs is None else list(src_refs[:used])
            style_idx = min(len(src_row) - 1, prefix_budget) if src_row else 0
            fill_style = src_row[style_idx].style if src_row else Style()
            while used < prefix_budget:
                prefix_cells.append(blank_cell(fill_style))
                if prefix_refs is not None and src_refs is not None:
                    prefix_refs.append(src_refs[used])
                used += 1

            ell_style = src_row[style_idx].style if src_row else Style()
            ell_cells = cells_from_text(ellipsis, ell_style, max_width=width - used)
            if not ell_cells and width > used:
                ell_cells = [blank_cell(ell_style)] * (width - used)

            new_row = prefix_cells + ell_cells
            if len(new_row) < width:
                new_row.extend([blank_cell(ell_style)] * (width - len(new_row)))
            rows.append(new_row)
            if refs_rows is not None:
                if prefix_refs is None:
                    prefix_refs = []
                ell_ref_idx = min(len(src_refs) - 1, prefix_budget) if src_refs else 0
                ell_ref = src_refs[ell_ref_idx] if src_refs else None
                new_refs = list(prefix_refs)
                new_refs.extend([ell_ref] * (width - len(new_refs)))
                refs_rows.append(new_refs)

    if refs_rows is None:
        return _made(rows, width, ref=block.ref)
    return _made(rows, width, refs=refs_rows)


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
