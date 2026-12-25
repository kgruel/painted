"""Block: immutable rectangle of styled cells with known dimensions."""

from __future__ import annotations

import re
import warnings
from collections.abc import Sequence
from enum import Enum
from itertools import accumulate
from typing import cast

from ._row_ops import (
    ascii_cells,
    blank_cell,
    cell_of,
    cells_from_text,
    check_row,
    cut_row,
    ellipsized,
    pad_row,
    paired,
    row_text,
)
from ._text_width import clusters, display_width
from .buffer import Buffer, BufferView
from .cell import Cell, Style
from .errors import ContractError


def _split_lines(text: str) -> list[str]:
    """Split text on declared line breaks — the str sibling of
    ``_split_runs_newlines``: ``\\n`` breaks, a ``\\r\\n`` pair is one break."""
    return text.replace("\r\n", "\n").split("\n")


class Wrap(Enum):
    NONE = "none"  # single line, truncate at width
    CHAR = "char"  # break at any character
    WORD = "word"  # break at word boundaries
    ELLIPSIS = "ellipsis"  # truncate with "…"


def _freeze_cell_rows(rows: Sequence[Sequence[Cell]]) -> tuple[tuple[Cell, ...], ...]:
    n = len(rows)
    if n == 1:
        r = rows[0]
        return (cast(tuple[Cell, ...], r) if isinstance(r, tuple) else tuple(r),)
    frozen: list[tuple[Cell, ...]] = []
    for row in rows:
        frozen.append(cast(tuple[Cell, ...], row) if isinstance(row, tuple) else tuple(row))
    return tuple(frozen)


def _freeze_ref_rows(
    rows: Sequence[Sequence[str | None]],
) -> tuple[tuple[str | None, ...], ...]:
    frozen: list[tuple[str | None, ...]] = []
    for row in rows:
        frozen.append(cast(tuple[str | None, ...], row) if isinstance(row, tuple) else tuple(row))
    return tuple(frozen)


# Sentinel for the deprecated ``id=``/``ids=`` alias kwargs: distinguishes "not
# passed" from an explicit ``None`` so the alias only warns when actually used.
_ALIAS_UNSET: object = object()


def _resolve_ref_alias(ref: str | None, id: object, *, spelling: str) -> str | None:
    """Fold the deprecated ``id=`` kwarg into ``ref``, warning at the caller."""
    if id is _ALIAS_UNSET:
        return ref
    if ref is not None:
        raise ContractError(f"pass ref=, not both ref= and the deprecated id= ({spelling})")
    warnings.warn(
        f"{spelling} is deprecated; use ref= (removed at 1.0)",
        DeprecationWarning,
        stacklevel=3,
    )
    return cast("str | None", id)


class Block:
    """Immutable rectangle of styled cells with known dimensions.

    Each row holds one cell for each column. A wide character takes two: its own, then
    ``Cell("", style)`` for its right half, which has the same ref.
    """

    __slots__ = ("width", "height", "ref", "_rows", "_refs", "_frozen")

    def __init__(
        self,
        rows: Sequence[Sequence[Cell]],
        width: int,
        *,
        ref: str | None = None,
        refs: Sequence[Sequence[str | None]] | None = None,
        id: object = _ALIAS_UNSET,
        ids: object = _ALIAS_UNSET,
    ):
        if id is not _ALIAS_UNSET or ids is not _ALIAS_UNSET:
            if (id is not _ALIAS_UNSET and ref is not None) or (
                ids is not _ALIAS_UNSET and refs is not None
            ):
                raise ContractError(
                    "pass ref=/refs=, not both the new and the deprecated id=/ids= spellings"
                )
            warnings.warn(
                "Block(id=, ids=) is deprecated; use ref=, refs= (removed at 1.0)",
                DeprecationWarning,
                stacklevel=2,
            )
            if id is not _ALIAS_UNSET:
                ref = cast("str | None", id)
            if ids is not _ALIAS_UNSET:
                refs = cast("Sequence[Sequence[str | None]] | None", ids)

        frozen_rows = _freeze_cell_rows(rows)
        frozen_refs = _freeze_ref_rows(refs) if refs is not None else None
        for row_idx, row in enumerate(frozen_rows):
            if len(row) != width:
                raise ContractError(f"Block row {row_idx} width {len(row)} != block width {width}")
        if frozen_refs is not None:
            if len(frozen_refs) != len(frozen_rows):
                raise ContractError(
                    f"Block refs height {len(frozen_refs)} != block height {len(frozen_rows)}"
                )
            for row_idx, row in enumerate(frozen_refs):
                if len(row) != width:
                    raise ContractError(
                        f"Block refs row {row_idx} width {len(row)} != block width {width}"
                    )
        for row, row_refs in zip(frozen_rows, frozen_refs or [None] * len(frozen_rows)):
            check_row(row, row_refs)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", len(frozen_rows))
        object.__setattr__(self, "ref", ref)
        object.__setattr__(self, "_rows", frozen_rows)
        object.__setattr__(self, "_refs", frozen_refs)
        object.__setattr__(self, "_frozen", True)

    @staticmethod
    def _create(
        rows: tuple[tuple[Cell, ...] | Sequence[Cell], ...],
        width: int,
        ref: str | None = None,
        refs: tuple[tuple[str | None, ...], ...] | None = None,
    ) -> Block:
        """Internal fast constructor — rows must be frozen tuples of correct width."""
        b = object.__new__(Block)
        object.__setattr__(b, "width", width)
        object.__setattr__(b, "height", len(rows))
        object.__setattr__(b, "ref", ref)
        object.__setattr__(b, "_rows", rows)
        object.__setattr__(b, "_refs", refs)
        object.__setattr__(b, "_frozen", True)
        return b

    def __setattr__(self, name: str, value: object) -> None:
        if getattr(self, "_frozen", False):
            raise AttributeError(f"{type(self).__name__} is immutable")
        object.__setattr__(self, name, value)

    @staticmethod
    def text(
        content: str,
        style: Style = Style(),
        *,
        width: int | None = None,
        wrap: Wrap = Wrap.NONE,
        ref: str | None = None,
        id: object = _ALIAS_UNSET,
    ) -> Block:
        """Create a block from text content with optional wrapping.

        A newline (``\\n``, or a ``\\r\\n`` pair) in ``content`` is declared
        line structure, honored as a hard break: segments split first, the
        wrap mode applies *within* each segment, and the segment blocks stack
        vertically (decision practice/block-text-honors-newlines). Without
        this split the control chars would reach ``Cell`` and be scrubbed to
        spaces — the renderer silently rewriting declared meaning. The
        ``width <= 0`` degenerate case keeps its empty-block contract and
        collapses before the split.

        ``style`` defaults to an unstyled ``Style()``, matching ``Span``,
        ``Line.plain`` and ``Cell`` — the text factories one rung down. The
        asymmetry cost every layout caller a literal ``Style()`` argument.
        """
        ref = _resolve_ref_alias(ref, id, spelling="Block.text(id=)")
        if width is not None and width <= 0:
            return Block([[]], 0, ref=ref)

        if width is None:
            if "\n" in content:
                return _wrap_runs(
                    [(content, style, None)], None, wrap=Wrap.NONE, pad_style=style, ref=ref
                )
            cells = cells_from_text(content, style)
            return Block._create((tuple(cells),), len(cells), ref=ref)

        if wrap == Wrap.NONE and content.isascii() and "\n" not in content:
            # The hot path: single-line ASCII clip/pad through the cached
            # tuple map, no list intermediates (the engine's degenerate case,
            # kept inline — Block.text is the hottest constructor in the tree).
            cells = pad_row(ascii_cells(content[:width], style), width, style)
            return Block._create((tuple(cells),), width, ref=ref)

        return _wrap_runs([(content, style, None)], width, wrap=wrap, pad_style=style, ref=ref)

    @staticmethod
    def column(
        rows: Sequence[tuple[str, Style]],
        *,
        width: int | None = None,
        ref: str | None = None,
        id: object = _ALIAS_UNSET,
    ) -> Block:
        """Create a block from per-row (text, style) pairs.

        Each entry becomes one row. Width is inferred from the first row's
        display width if not given explicitly; all rows are padded/truncated
        to match. A newline (or CRLF pair) inside an entry's text is declared
        line structure: the entry splits into one row per line, each carrying
        the entry's style (decision practice/block-text-honors-newlines).
        """
        ref = _resolve_ref_alias(ref, id, spelling="Block.column(id=)")
        if any("\n" in text for text, _style in rows):
            rows = [(segment, style) for text, style in rows for segment in _split_lines(text)]
        if not rows:
            return Block([], 0, ref=ref)

        if width is None:
            width = max(display_width(text) for text, _style in rows)

        cell_rows: list[list[Cell]] = []
        for text, style in rows:
            cells = cells_from_text(text, style, max_width=width)
            cells = pad_row(cells, width, style)
            cell_rows.append(cells)

        return Block._create(tuple(map(tuple, cell_rows)), width, ref=ref)

    @staticmethod
    def empty(
        width: int | None,
        height: int,
        style: Style = Style(),
        *,
        ref: str | None = None,
        id: object = _ALIAS_UNSET,
    ) -> Block:
        """Create a block filled with space cells.

        ``width=None`` sizes naturally (the width contract: absent is natural) —
        empty content has no width, so the rows are zero-width. The idiom for
        vertical spacing when drawing without a width: ``Block.empty(None, 1)``.
        """
        ref = _resolve_ref_alias(ref, id, spelling="Block.empty(id=)")
        if width is None:
            width = 0
        return Block._create(((blank_cell(style),) * width,) * height, width, ref=ref)

    def paint(self, buffer: Buffer | BufferView, x: int = 0, y: int = 0) -> None:
        """Transfer cells into a buffer or a view of one. Clips to both."""
        clip = buffer._bounds
        if isinstance(buffer, BufferView):
            x, y, buffer = x + buffer._ox, y + buffer._oy, buffer._buffer
        for by in range(max(y, clip[1]), min(y + self.height, clip[3])):
            refs = None if self._refs is None else self._refs[by - y]
            buffer._put_row(x, by, self._rows[by - y], self.ref, refs, clip)

    @staticmethod
    def _painted(buffer: Buffer) -> Block:
        """All that a buffer holds, refs too: the way back from ``paint``."""
        rows, refs = buffer._rows()
        return Block._create(rows, buffer.width, refs=refs)

    def row(self, y: int) -> tuple[Cell, ...]:
        """Access a row by index."""
        return self._rows[y]

    @property
    def id(self) -> str | None:
        """Deprecated alias for :attr:`ref` (removed at 1.0)."""
        warnings.warn(
            "Block.id is deprecated; use Block.ref",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.ref

    def ref_row(self, y: int) -> tuple[str | None, ...] | None:
        """The ref of each cell in a row, or None if the block has none."""
        if self._refs is not None:
            return self._refs[y]
        return None if self.ref is None else (self.ref,) * self.width

    def cell_ref(self, x: int, y: int) -> str | None:
        """Return the semantic ref at a local coordinate (or None)."""
        if self._refs is not None:
            return self._refs[y][x]
        return self.ref

    def cell_id(self, x: int, y: int) -> str | None:
        """Deprecated alias for :meth:`cell_ref` (removed at 1.0)."""
        warnings.warn(
            "Block.cell_id is deprecated; use Block.cell_ref",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.cell_ref(x, y)

    def __setstate__(self, state: tuple[object, dict[str, object]]) -> None:
        # Pickles written by painted <= 0.6 carry the pre-rename slot names
        # (id, _ids); remap so they restore into the renamed slots. The default
        # slot restore would also trip the read-only ``id`` property, so slots
        # are assigned directly. Removed at 1.0 with the rest of the id= alias
        # surface.
        _, slots = state
        for old, new in (("id", "ref"), ("_ids", "_refs")):
            if old in slots:
                slots[new] = slots.pop(old)
        for name, value in slots.items():
            object.__setattr__(self, name, value)
        lanes = self._refs or [None] * len(self._rows)
        pairs = [paired(row, lane) for row, lane in zip(self._rows, lanes, strict=True)]
        object.__setattr__(self, "_rows", tuple(row for row, _ in pairs))
        if self._refs is not None:
            object.__setattr__(self, "_refs", tuple(lane for _, lane in pairs))


# --- Wrapping ---------------------------------------------------------------
#
# A line of text becomes cells first, and then a row is a slice of them. A cell says what
# its column shows, in what style and with what ref, so nothing is measured or divided
# again, and a link or a style rides across a break by itself. The rules are proved in
# ``model/Laws/Wrap.lean``.

_StyledRuns = list[tuple[str, Style, str | None]]
"""One (text, style, ref) for each stretch of a line that shares them, as in a ``Span``."""


def _cells_from_runs(
    runs: _StyledRuns, *, max_width: int | None = None
) -> tuple[list[Cell], list[str | None] | None]:
    """One line as cells, no more than ``max_width`` of them, and the ref of each. There is
    no list of refs if no run has one, which is the common case.

    A character that goes on in the next run is whole in the one it starts in: an accent
    that starts a run takes the style and ref of the letter before it.
    """
    cells: list[Cell] = []
    refs: list[str | None] | None = None
    if any([ref is not None for _, _, ref in runs]):
        refs = []
    if len(runs) == 1 or all([text.isascii() for text, _, _ in runs]):
        for text, style, ref in runs:
            room = None if max_width is None else max_width - len(cells)
            made = cells_from_text(text, style, max_width=room)
            cells += made
            if refs is not None:
                refs += [ref] * len(made)
        return cells, refs

    texts = [text for text, _, _ in runs]
    each = zip(accumulate(map(len, texts)), runs, strict=True)
    end, (_, style, ref) = next(each)
    for cluster, width, start in clusters("".join(texts), max_width):
        while start >= end:
            end, (_, style, ref) = next(each)
        if max_width is not None and len(cells) + width > max_width:
            break
        cells.append(cell_of(cluster, style))
        if width == 2:
            cells.append(cell_of("", style))
        if refs is not None:
            refs += [ref] * width
    return cells, refs


def _char_rows(cells: list[Cell], width: int) -> list[tuple[int, int]]:
    """The slices to show, where a row may end at any character."""
    rows: list[tuple[int, int]] = []
    start = 0
    while len(cells) - start > width:
        stop = _whole(cells, start + width)
        rows.append((start, stop))
        start = stop
    return [*rows, (start, len(cells))]


def _whole(cells: list[Cell], stop: int) -> int:
    """``stop``, or one less where it would split a wide character."""
    return stop - (stop < len(cells) and cells[stop].char == "")


_WORD = re.compile(r"[^ ]+")


def _word_rows(cells: list[Cell], width: int) -> list[tuple[int, int]]:
    """The slices to show, where a row ends between words, and only a word wider than a row
    is broken. No slice has the spaces of a break, or an indent its first word doesn't fit
    after."""
    columns = row_text(cells)
    if not columns.isascii():  # then a cell may be any number of code points
        columns = "".join([" " if cell.char == " " else "x" for cell in cells])
    rows: list[tuple[int, int]] = []
    start = stop = 0  # the row being filled, up to the end of its last word
    for word in _WORD.finditer(columns):
        begin, end = word.span()
        if end - start > width:
            if stop > start:
                rows.append((start, stop))
            start = begin
            while end - start > width:
                stop = _whole(cells, start + width)
                rows.append((start, stop))
                start = stop
        stop = end
    return [*rows, (start, stop)]


def _split_runs_newlines(runs: _StyledRuns) -> list[_StyledRuns]:
    """Split a styled-run stream on newlines — declared line structure.

    A ``\\n`` is a hard break; a ``\\r`` immediately before it (even at the
    end of the previous run) is part of the same break (CRLF), not content.
    Mirrors ``_split_lines`` one rung up in style richness (decision
    practice/block-text-honors-newlines).
    """
    segments: list[_StyledRuns] = [[]]
    for text, style, ref in runs:
        if "\n" not in text:
            if text:
                segments[-1].append((text, style, ref))
            continue
        for i, part in enumerate(text.split("\n")):
            if i:
                seg = segments[-1]
                if seg and seg[-1][0].endswith("\r"):
                    last_text, last_style, last_ref = seg[-1]
                    if len(last_text) > 1:
                        seg[-1] = (last_text[:-1], last_style, last_ref)
                    else:
                        seg.pop()
                segments.append([])
            if part:
                segments[-1].append((part, style, ref))
    return segments


def _wrap_runs(
    runs: _StyledRuns,
    width: int | None,
    *,
    wrap: Wrap = Wrap.WORD,
    pad_style: Style = Style(),
    ref: str | None = None,
) -> Block:
    """Wrap a styled-run stream into a Block — the seam behind `Line.wrap`,
    `Line.to_block`, and `Block.text`'s width-honoring modes.

    `pad_style` styles the trailing pad cells. A newline in any run is a hard break: lines
    split first, the wrap mode applies within each, and their rows stack (decision
    practice/block-text-honors-newlines). `ref` is the block-level denotation
    (`Block.text(ref=)`); per-run refs ride beside the cells.

    ``width=None`` sizes naturally (the width contract: absent is natural) —
    the widest declared line sets the width, nothing reflows or clips, and
    all-blank lines keep their zero-width rows (structure survives natural
    zero width). An explicitly nonpositive ``width`` keeps the empty-block
    contract and collapses before the split.
    """
    if width is not None and width <= 0:
        return Block([[]], 0, ref=ref)

    if any("\n" in run[0] for run in runs):
        from .compose import join_vertical

        lines = _split_runs_newlines(runs)
        if width is None:
            width = max([display_width("".join([text for text, _, _ in line])) for line in lines])
            if width <= 0:
                return Block([[] for _ in lines], 0, ref=ref)
        stacked = join_vertical(
            *(_wrap_runs(line, width, wrap=wrap, pad_style=pad_style) for line in lines)
        )
        if ref is None:
            return stacked
        return Block._create(stacked._rows, stacked.width, ref=ref, refs=stacked._refs)

    if width is None:
        wrap = Wrap.NONE  # nothing to cut
    elif not isinstance(wrap, Wrap):
        raise ContractError(f"Unknown wrap mode: {wrap}")

    # To cut a line, two columns over is enough to tell that it is wider, whatever is there.
    reflow = wrap is Wrap.CHAR or wrap is Wrap.WORD
    enough = None if width is None or reflow else width + 2
    cells, refs = _cells_from_runs(runs, max_width=enough)
    if width is None:
        width = len(cells)
    elif not reflow and len(cells) > width:
        if wrap is Wrap.ELLIPSIS:
            from ..icon_set import current_icons

            cells, refs = ellipsized(cells, refs, width, current_icons().ellipsis)
        else:
            cells, refs = list(cut_row(cells, 0, width)), refs and refs[:width]
    elif reflow and width == 1:  # no row has room for a wide character
        narrow = [x for x in range(len(cells)) if cells[x].char and _whole(cells, x + 1) > x]
        cells, refs = [cells[x] for x in narrow], refs and [refs[x] for x in narrow]

    rows = (_word_rows if wrap is Wrap.WORD else _char_rows)(cells, width)
    grid = None
    if refs is not None and any([any(refs[a:b]) for a, b in rows]):
        blank = [None] * width  # padding has no ref
        grid = tuple([(*refs[a:b], *blank[b - a :]) for a, b in rows])
    padded = tuple([tuple(pad_row(cells[a:b], width, pad_style)) for a, b in rows])
    return Block._create(padded, width, ref=ref, refs=grid)
