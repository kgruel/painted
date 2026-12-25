"""Shape lens: auto-dispatching renderer based on data shape."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import timedelta
from enum import Enum
from typing import Any, TypeGuard

from ...core._text_width import (
    display_width,
    fit_marker,
    truncate,
    truncate_count,
    truncate_ellipsis,
)
from ._records import (
    child_count,
    child_items,
    format_value,
    meant_fields,
    record_fields,
    said,
    text_of,
    whole_items,
)

from ...core.block import Block, Wrap
from ...core.cell import Style
from ...core.compose import fit_to_width, join_horizontal, join_vertical
from ...core.fidelity import Fidelity
from ...core.span import Line, Span
from ...core.zoom import Zoom
from ...icon_set import current_icons
from ...meaning import Words, exactly
from ...palette import current_palette
from ...vocabulary import meant_style
from ..components._line_ellipsis import ellipsize_line

# How much of large data a caller gets who asks for no `fidelity` and less than FULL. A
# `Fidelity` has its own limits, and says 0 is none.
_SAMPLE_ITEMS = 20
_SAMPLE_CHARS = 200

# The most values one row writes out, and the most cells a list is drawn with before its long
# rows are folded. Every row of a block is as wide as the widest.
_ROW_VALUES = 10_000
_LIST_CELLS = 20_000_000
_FOLDED = 200

# Absolute recursion floor for the built-in path. Zoom-decrement already bounds
# recursion for well-behaved data, but a high zoom on a deep (or cyclic) structure
# defeats it — this is the hard stop. What is below it is written on one row.
_MAX_DEPTH = 6
EVERY_LEVEL = _MAX_DEPTH + 1  # the zoom that opens all of them

# Container markers, rendered in the palette's muted role.
_CYCLE_MARKER = "↻ <cycle>"


def _muted_marker(text: str, width: int | None) -> Block:
    """A marker in the palette's muted role (cycle/depth sentinels), width-exact
    when a width is offered and natural when it is ``None``."""
    style = current_palette().muted
    if width is not None and display_width(text) > width:
        text = truncate_ellipsis(text, width)
    return Block.text(text, style, width=width)


def _is_numeric_sequence(data: Any) -> bool:
    """Check if data is a non-empty list/tuple of all numbers."""
    if not isinstance(data, (list, tuple)) or not data:
        return False
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in data)


def shape_lens(
    content: Any, zoom: int, width: int | None, *, fidelity: Fidelity | None = None
) -> Block:
    """Auto-dispatching renderer: picks the best strategy based on data shape.

    Dispatch rules:
    - Numeric sequences (list/tuple of numbers) -> chart_lens
    - Labeled numeric dicts (all values are numbers) -> chart_lens
    - Hierarchical dicts (nested dict/list values) -> tree_lens
    - Everything else -> built-in shape rendering

    Zoom levels (for built-in rendering):
    - 0: minimal (type/count)
    - 1: summary (keys or truncated values)
    - 2: one row for each thing in it, the first 20
    - 3: all of it, and amounts exactly: ``1.8G (1,900,000,000 bytes)``

    For nested structures, each nesting level reduces effective zoom by 1, except a dict
    whose one value holds records, which is only a label for them. At zoom 1 a
    record is one row, so a list of records is a row for each. ``fidelity`` has limits of
    its own (``lines``, ``chars``), in place of the 20.

    ``width`` follows the library-wide contract: an ``int`` is exact, ``None`` is
    natural (unconstrained) sizing (the 0.10.1 width law, RENDERER_CONTRACT §4).
    Inference needs a column budget — chart bars and tree indents are
    width-consuming arrangements — so a ``None`` width renders the built-in
    transcription of the declared shape rather than a guessed chart/tree; the
    guess resumes the moment a width is offered.

    This is the *interpreting* renderer: it infers arrangement (chart/tree) from
    shape. paint() takes it only via an explicit ``lens=shape_lens``; paint()'s
    no-lens default is ``transcribe`` (below), which never infers.
    """
    return _shape_lens(content, zoom, width, _asked(zoom, fidelity), frozenset(), 0, infer=True)


def transcribe(
    content: Any, zoom: int, width: int | None, *, fidelity: Fidelity | None = None
) -> Block:
    """Transcribe a subject by the shape it *declares* — never inferring one.

    paint()'s no-lens default (PAINT_DESIGN §3) and run_cli's default renderer
    (RENDERER_CONTRACT §4). Identical to ``shape_lens`` except the three
    inference stanzas are dropped: a numeric sequence stays items (not a chart),
    a numeric or nested dict stays a key/value table (not a chart or tree).
    Declared schemas still transcribe their declared structure (dataclass /
    NamedTuple -> fields, Enum -> ``Type.MEMBER``). The refusal is recursive:
    nested values transcribe as transcription, so inference never re-enters at
    depth.

    ``width`` follows the library-wide contract: an ``int`` is exact, ``None`` is
    natural (unconstrained) sizing (the 0.10.1 width law reaching the transcription
    core, RENDERER_CONTRACT §4) — ``None`` propagates recursively so nested values
    size to content too.
    """
    return _shape_lens(content, zoom, width, _asked(zoom, fidelity), frozenset(), 0, infer=False)


def _asked(zoom: int, fidelity: Fidelity | None) -> Fidelity | None:
    """What the caller asked for, which zoom, going down with each level, can't say any more."""
    return Fidelity(depth=zoom) if fidelity is None and zoom >= Zoom.FULL else fidelity


def one_row(content: Any, width: int | None, fidelity: Fidelity | None) -> Block:
    """All that ``-q`` leaves: how many there are in a collection, anything else on its row."""
    if isinstance(content, (list, tuple, set, frozenset)) and record_fields(content) is None:
        return transcribe(content, 0, width, fidelity=fidelity)
    if isinstance(content, str) and not isinstance(content, Enum):
        content = " ".join(content.splitlines())
    return transcribe(content, 1, width, fidelity=fidelity)


def _asked_for_all(fidelity: Fidelity | None) -> TypeGuard[Fidelity]:
    return fidelity is not None and fidelity.depth >= Zoom.FULL


def _shape_lens(
    content: Any,
    zoom: int,
    width: int | None,
    fidelity: Fidelity | None,
    seen: frozenset[int],
    depth: int,
    *,
    infer: bool,
) -> Block:
    """The recursive worker, shared by `shape_lens` (infer=True) and `transcribe`
    (infer=False). Threads cycle state (`seen` = container ids on the current
    path), an absolute `depth` counter, and `infer` through the built-in path;
    the public entries seed all three. When `infer` is False the three inference
    stanzas (dict->chart, dict->tree, numeric-seq->chart) are skipped and `infer`
    is threaded into the container helpers so nested values transcribe too.
    Scalars are leaves and skip the guards; every container is guarded before it
    descends.

    `width` is `int | None`: an int is exact, `None` is natural sizing, threaded
    unchanged into every recursive call so nested values size to content. The
    zero-width fast path is an int-only concern — a `None` width has no budget to
    exhaust, so it skips the guard entirely."""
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
        line = Line(tuple(_inline(content, fidelity)))
        return (line if width is None else ellipsize_line(line, width)).to_block(width)
    seen = seen | {id(content)}
    depth += 1

    # Dict: infer chart (all-numeric) / tree (nested) only when inferring AND a
    # width is offered — chart_lens/tree_lens are int-only, width-consuming
    # arrangements (§4); a None width falls through to the key/value transcription.
    # Otherwise transcribe straight to the key/value table.
    if isinstance(content, dict):
        if content and infer and width is not None:
            values = content.values()
            all_numeric = True
            any_nested = False
            for v in values:
                is_numeric = isinstance(v, (int, float)) and not isinstance(v, bool)
                if not is_numeric:
                    all_numeric = False
                if isinstance(v, (dict, list)) and v:
                    any_nested = True
                if any_nested and not all_numeric:
                    break

            if all_numeric:
                from .chart import chart_lens

                return chart_lens(content, zoom, width, fidelity=fidelity)

            if any_nested:
                from .tree import tree_lens

                return tree_lens(content, zoom, width, fidelity=fidelity)

        return _render_dict(content, zoom, width, fidelity, seen, depth, infer=infer)

    # Declared schema: a dataclass instance or a NamedTuple renders its fields through
    # the dict machinery. Every value routes back through the budgeted recursive path.
    if (declared := meant_fields(content)) is not None:
        return _render_dict(declared, zoom, width, fidelity, seen, depth, infer=infer)

    # Auto-dispatch: numeric sequences -> chart (only when inferring and a width
    # is offered — see the dict stanza above; a None width transcribes as items).
    if infer and width is not None and _is_numeric_sequence(content):
        from .chart import chart_lens

        return chart_lens(content, zoom, width, fidelity=fidelity)

    # list / tuple both transcribe as items (a tuple declares order). A NamedTuple
    # was handled above; a bare tuple lands here. The type label keeps the
    # zoom<=0 count honest — a tuple must not report itself as "list[N]".
    if isinstance(content, (list, tuple)):
        label = "tuple" if isinstance(content, tuple) else "list"
        return _render_list(
            list(content), zoom, width, fidelity, seen, depth, infer=infer, label=label
        )

    # frozenset is not a subclass of set, so it must be named explicitly — both
    # declare an unordered collection and transcribe as tags.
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


def _render_scalar(
    value: Any, zoom: int, width: int | None, fidelity: Fidelity | None = None
) -> Block:
    """Render scalar values (str, int, float, bool, None) at zoom levels."""
    style = Style()

    if zoom <= 0:
        # Type name only
        type_name = type(value).__name__
        return Block.text(type_name, style, width=width)

    if _asked_for_all(fidelity) and not (isinstance(value, str) and fidelity.has_char_limit):
        if isinstance(value, str):
            return Block.text(value, style, width=width, wrap=Wrap.WORD)
        line = Line(tuple(_inline(value, fidelity)))
        return line.to_block(None) if width is None else line.wrap(width, wrap=Wrap.WORD)

    if zoom == 1:
        # Truncated value
        text = _cut(value, fidelity) if isinstance(value, str) else format_value(value)
        if width is not None and display_width(text) > width:
            text = truncate_ellipsis(text, width)
        return Block.text(text, style, width=width)

    # zoom >= 2: full value (with length indicator for long strings). The
    # `max_str` cap is a char budget (fidelity.chars), not a width — it applies
    # under natural sizing too; only the final display-width clip is width-gated.
    max_str = _SAMPLE_CHARS if fidelity is None else fidelity.chars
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
    fidelity: Fidelity | None,
    seen: frozenset[int],
    depth: int,
    *,
    infer: bool,
) -> Block:
    """Render dict at zoom levels. `infer` is threaded to the recursive value
    render so nested values follow the same transcribe/interpret discipline.
    `width` is `int | None`: an int splits into exact key/value columns, `None`
    sizes each column to its content (natural key column + natural values)."""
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
            spans += _inline(v, fidelity)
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
        nested_zoom = zoom if _holds_records(value) else max(1, zoom - 1)
        val_block = _shape_lens(
            value, nested_zoom, val_col_width, fidelity, seen, depth, infer=infer
        )
        return join_horizontal(key_block, val_block)

    rows: list[Block] = []
    key_style = Style(bold=True)

    items, left_out = _sampled(list(d.items()), fidelity)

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
        val_block = _shape_lens(
            value, nested_zoom, val_col_width, fidelity, seen, depth, infer=infer
        )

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
    fidelity: Fidelity | None,
    seen: frozenset[int],
    depth: int,
    *,
    infer: bool,
    label: str = "list",
) -> Block:
    """Render list at zoom levels. `infer` is threaded to the recursive item
    render so nested items follow the same transcribe/interpret discipline.
    `label` names the sequence type for the zoom<=0 count (bare tuples pass
    "tuple" so the count doesn't misreport them as a list). `width` is
    `int | None`: natural sizing (None) renders every item to its own width and
    skips the exact-width fit."""
    style = Style()

    if zoom <= 0:
        # Count only
        text = truncate_count(f"{label}[{len(lst)}]", width)
        return Block.text(text, style, width=width)

    if not lst:
        return Block.text("[]", style, width=width)

    # One row, unless there are records in it: those are a row each.
    if zoom == 1 and not _holds_records(lst):
        shown, more = _within_lines(lst, fidelity)
        items: list[Span] = []
        columns = 0
        for item in shown:
            items += _inline(item, fidelity)
            columns += items[-1].width + 2 * (len(items) > 1)  # ", "
            if width is not None and columns > width:
                return _whole_items(items, width).to_block(width)
        return _with_count(_joined(items), more, width).to_block(width)

    # A vertical list
    visible, left_out = _sampled(lst, fidelity)

    rows: list[Block] = []
    prefix_width = 2  # "- "
    item_width = None if width is None else max(1, width - prefix_width)

    for item in visible:
        # Render item recursively with reduced zoom
        # A record in its one row is what it says. A chart of it would be a guess.
        infer = infer and zoom > 1
        nested_zoom = max(1, zoom - 1)
        item_block = _shape_lens(item, nested_zoom, item_width, fidelity, seen, depth, infer=infer)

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


def _render_set(
    s: set | frozenset, zoom: int, width: int | None, fidelity: Fidelity | None
) -> Block:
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

    tags = [(Span("["), *_inline(item, fidelity), Span("]")) for item in sorted(s, key=text_of)]
    shown, more = _within_lines(tags, fidelity)
    if width is not None:
        texts = ["".join([span.text for span in tag]) for tag in shown]
        fit = whole_items(texts, " ", width, len(s) - len(shown))
        if fit is None:
            return Block.text(truncate_count(f"set[{len(s)}]", width), style, width=width)
        shown, more = shown[: fit[0]], fit[1]
    spans = [span for tag in shown for span in (Span(" "), *tag)]
    return Line((*spans[1:], Span(more))).to_block(width)


def _cut(text: str, fidelity: Fidelity | None) -> str:
    """A string inside the ``chars`` budget."""
    if fidelity is None or not fidelity.has_char_limit:
        return text
    return truncate_ellipsis(text, fidelity.chars)


def _joined(items: Sequence[Span]) -> list[Span]:
    return [span for item in items for span in (Span(", "), item)][1:]


def _whole_items(items: list[Span], width: int) -> Line:
    """The items that fit whole with an ellipsis after them, or the first, cut."""
    for n in range(len(items) - 1, 0, -1):
        line = Line(tuple(_joined([*items[:n], Span(current_icons().ellipsis)])))
        if line.width <= width:
            return line
    return ellipsize_line(Line(tuple(_joined(items))), width, whole_numbers=True)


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


def _holds_records(value: Any) -> bool:
    """Whether there is anything in ``value`` that has something in it."""
    return any(child_count(child.value) for child in child_items(value))


def _sampled(items: list[Any], fidelity: Fidelity | None) -> tuple[list[Any], int]:
    """The items that are shown, and how many are not."""
    most = _SAMPLE_ITEMS if fidelity is None else fidelity.lines
    return (items[:most], len(items) - most) if 0 < most < len(items) else (items, 0)


def _footer(marker: str, width: int | None) -> Block:
    """The row that counts what is left out."""
    text = marker if width is None else fit_marker(marker, width)
    return Block.text(text, Style(dim=True), width=width)


def _within_lines(items: Collection[Any], fidelity: Fidelity | None) -> tuple[list[Any], str]:
    """The items the ``lines`` budget keeps, and the count of those it leaves out."""
    if fidelity is None or not fidelity.has_line_limit or len(items) <= fidelity.lines:
        return list(items), ""
    return list(items)[: fidelity.lines], f" ... +{len(items) - fidelity.lines} more"


def _fits(value: Any, fidelity: Fidelity, level: int = 0, seen: dict | None = None) -> bool:
    """Whether every string and collection in ``value`` is inside the budgets. What is too
    deep to look at is not."""
    if isinstance(value, Enum):
        return True
    if isinstance(value, str):
        return not fidelity.has_char_limit or display_width(value) <= fidelity.chars
    if fidelity.has_line_limit and child_count(value) > fidelity.lines:
        return False
    if not child_count(value):
        return True
    if level >= _MAX_DEPTH:
        return False
    # One list can be in many places, itself included. Keeping it keeps its id its own.
    seen = {} if seen is None else seen
    if (id(value), level) in seen:
        return True
    seen[id(value), level] = value
    return all([_fits(child.meant, fidelity, level + 1, seen) for child in child_items(value)])


def _values_in(value: Any, known: dict[int, int]) -> int:
    """How many values it takes to write all of ``value``. A list in two places is written
    twice, so a small one can take more than there is room for."""
    if not any(type(value) is kind for kind in (dict, list, tuple, set, frozenset)):
        return 1  # an app's own is written by itself
    if id(value) not in known:
        known[id(value)] = 1  # for one that is inside itself
        try:
            inside = [_values_in(child.value, known) for child in child_items(value)]
            known[id(value)] = 1 + sum(inside)
        except RecursionError:
            pass
    return known[id(value)]


def _whole_amount(value: Any) -> str | None:
    try:
        return exactly(value)
    except Exception:  # an int too long to write in decimal
        return None


# How Python writes each container around what's in it.
_AROUND = ((list, "[", "]"), (tuple, "(", ")"), (set, "{", "}"))


def _inline(value: Any, fidelity: Fidelity | None) -> list[Span]:
    """A value on its container's one row. A nested container has no row of its own
    to cut, so one that goes over a budget becomes its count, and one that doesn't is written
    as Python writes it, except that words in it are the words and not ``State.ok``."""
    if isinstance(value, str) and not isinstance(value, Enum):
        return [Span(_cut(" ".join(value.splitlines()) if "\n" in value else value, fidelity))]
    limited = fidelity is not None and (fidelity.has_char_limit or fidelity.has_line_limit)
    if fidelity is not None and limited and not _fits(value, fidelity):
        return [Span(f"{type(value).__name__}[{child_count(value)}]")]
    for kind, start, end in _AROUND:
        # `is`, because an app's own class can refuse to be a key, or be read at all.
        if type(value) is kind and value and all(isinstance(item, Words) for item in value):
            words = sorted(value) if kind is set else value
            end = f",{end}" if kind is tuple and len(value) == 1 else end
            return [Span(start), *_joined([said(word) for word in words]), Span(end)]
    if _values_in(value, {}) > _ROW_VALUES:
        return [Span(f"{type(value).__name__}[{child_count(value)}]")]
    if _asked_for_all(fidelity) and (exact := _whole_amount(value)) is not None:
        return [said(value), Span(f" ({exact})", current_palette().muted)]
    return [said(value)]
