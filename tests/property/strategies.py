"""Shared Hypothesis strategies for painted's property tier.

Two cornerstones, both load-bearing — see the invariant-audit arc:

`mixed_printable` / `text_st()` — an alphabet that is *heavily non-ASCII* so the
width-aware slow paths actually run. Pure-ASCII text never reaches the wide-char
or combining-mark logic (those paths are gated on ``text.isascii()``), so a
default ``st.text()`` would silently skip the very code these properties guard.

The alphabet deliberately spans every display-width regime painted handles:
ASCII (width 1) · width-1 non-ASCII (em-dash, arrow) · wide CJK/emoji (width 2,
stored as lead cell + space placeholder) · combining marks (width 0, composed
into the character before them or dropped when building cells) · Hangul jamo (the
vowel and final consonant are width 0 too).

It deliberately INCLUDES the zero-width joiner (U+200D). This alphabet once
excluded it because ``display_width`` used sequence-aware ``wcswidth``, whose
emoji-ZWJ-join heuristic measured "x\\u200dy" as one glyph while painted keeps
x and y as two cells — making ``len(cells) == display_width`` falsely fail.
The wrap-engine-unification arc inverted that: ``display_width`` now measures
in the cell model (per-char, summed), the exact divergence that once forced
the exclusion is the P1 bug class these laws exist to catch (a sequence-aware
measure under-counting the per-char grid crashed the wrap engine on ZWJ
emoji), so the joiner is load-bearing here, not a quirk to dodge.

`no_ref_blocks()` — Blocks with NO ``ref`` and NO ``refs``. This is what forces the
compose ops (join/pad/border) onto their ``Block._create`` fast path, which SKIPS
the constructor's row-width validation. A "every row has block.width cells"
assertion only has teeth there; on the slow-constructor (refs-present) path a
ragged-row bug raises ValueError inside the op instead.
"""

from __future__ import annotations

from collections import namedtuple
from dataclasses import dataclass

from hypothesis import settings
from hypothesis import strategies as st

from painted import Block, Line, Span, Style, Wrap
from painted.core._text_width import char_width
from painted.core.cell import Cell

# For a property whose every example runs a command, which takes about 2 ms.
fewer_examples = settings(max_examples=settings.default.max_examples // 3)

# ASCII + width-1 non-ASCII + wide CJK + wide emoji + combining marks + jamo + ZWJ.
_ASCII = "ab Z9.#"
_NARROW_NONASCII = "—→±"  # — → ±
_WIDE = "世界日本\U0001f600\U0001f389"  # 世 界 日 本 😀 🎉
_COMBINING = "́̈"  # combining acute, combining diaeresis
_JAMO = "\u1112\u1161\u11ab"  # the separate letters of U+D55C
_JOINER = "‍"  # ZWJ — zero-width, splices emoji into clusters
MIXED_ALPHABET = _ASCII + _NARROW_NONASCII + _WIDE + _COMBINING + _JAMO + _JOINER

# Wide-heavy alphabet: forces 2-column chars against small width boundaries.
WIDE_ALPHABET = "ab世界\U0001f600"  # a b 世 界 😀


def text_st(*, max_size: int = 30) -> st.SearchStrategy[str]:
    """Text drawn from the mixed (heavily non-ASCII) alphabet."""
    return st.text(alphabet=MIXED_ALPHABET, max_size=max_size)


def wide_text_st(*, max_size: int = 30) -> st.SearchStrategy[str]:
    """Text biased toward wide chars, to stress small-width boundaries."""
    return st.text(alphabet=WIDE_ALPHABET, max_size=max_size)


def word_text_st(*, max_words: int = 6, max_word: int = 8) -> st.SearchStrategy[str]:
    """Space-separated words for exercising Wrap.WORD."""
    return st.lists(
        st.text(alphabet=MIXED_ALPHABET, min_size=1, max_size=max_word),
        min_size=1,
        max_size=max_words,
    ).map(" ".join)


def styles() -> st.SearchStrategy[Style]:
    """Small but varied Style space (color + a couple of attribute flags)."""
    return st.sampled_from(_STYLES)


_STYLES = [
    Style(fg=fg, bold=bold, italic=italic)
    for fg in (None, "red", "green", "blue")
    for bold in (False, True)
    for italic in (False, True)
]


@st.composite
def no_ref_blocks(
    draw: st.DrawFn,
    *,
    min_w: int = 1,
    max_w: int = 20,
    max_h: int = 6,
) -> Block:
    """A Block with no ref/refs, built so compose ops take the _create fast path.

    Stacks single-row ``Block.text`` blocks (all the same width, no ref) with
    ``join_vertical`` — itself a no-ref _create path — yielding a multi-row block
    of known width whose rows carry real wide-char content.
    """
    from painted.core.compose import join_vertical

    w = draw(st.integers(min_value=min_w, max_value=max_w))
    n = draw(st.integers(min_value=1, max_value=max_h))
    style = draw(styles())
    lines = draw(st.lists(text_st(max_size=max_w + 4), min_size=n, max_size=n))
    parts = [Block.text(line, style, width=w, wrap=Wrap.NONE) for line in lines]
    block = join_vertical(*parts)
    assert block.ref is None and block._refs is None  # invariant of this strategy
    return block


def has_orphan_wide(row: tuple[Cell, ...]) -> bool:
    """True if any wide (2-column) cell lacks a following placeholder in the row.

    The cell-buffer model stores a display-width-2 glyph as the lead cell plus a
    trailing space placeholder. A truncation/composition bug that cuts between
    them leaves an "orphan" wide lead — which `iter_row_spans` cannot pair, so
    the glyph mis-renders. This is the wide-char-safety invariant the public
    constructor does NOT check.
    """
    for i, cell in enumerate(row):
        if char_width(cell.char) == 2:
            if i + 1 >= len(row) or row[i + 1].char != " ":
                return True
    return False


@dataclass
class Row:
    """A record a caller declared."""

    left: object
    right: object


Pair = namedtuple("Pair", "left right")


@st.composite
def nested_data(draw: st.DrawFn, *, numbers: bool = False, flat_lists: bool = False) -> object:
    """Dicts, lists, tuples and records of values found nowhere else in the data: words
    such as ``w7w``, or ``numbers``. With ``flat_lists``, a list holds only values."""
    count = 100

    def value(depth: int) -> object:
        nonlocal count
        kind = draw(st.sampled_from(["leaf", "leaf", "dict", "list", "tuple", "row", "pair"]))
        if kind == "leaf" or depth == 0:
            count += 1
            return count if numbers else f"w{count}w"
        if kind in ("list", "tuple"):
            items = [value(0 if flat_lists else depth - 1) for _ in range(draw(st.integers(1, 4)))]
            return items if kind == "list" else tuple(items)
        if kind == "dict":
            keys = [value(0) for _ in range(draw(st.integers(1, 3)))]
            return {key: value(depth - 1) for key in keys}
        return (Row if kind == "row" else Pair)(value(depth - 1), value(depth - 1))

    return value(3)


def any_styles() -> st.SearchStrategy[Style]:
    """Every field of Style, and every form a color takes. Color 0 is black, not unset."""
    colors = st.sampled_from([None, "red", "blue", 0, 7, 255, "#0a141e"])
    flag = st.booleans()
    return st.builds(Style, colors, colors, flag, flag, flag, flag, flag)


def refs() -> st.SearchStrategy[str | None]:
    return st.sampled_from([None, "doc:x", "row"])


def lines(*, alphabet: str = MIXED_ALPHABET, max_size: int = 8) -> st.SearchStrategy[Line]:
    """One line cut into spans, each with a style and a ref of its own."""
    span = st.builds(Span, st.text(alphabet=alphabet, max_size=max_size), styles(), refs())
    return st.builds(Line, st.lists(span, max_size=4).map(tuple), styles())


def blocks(*, max_w: int = 8, max_h: int = 4) -> st.SearchStrategy[Block]:
    """Any rectangle, with no refs, one ref for the whole, or a ref for each cell."""
    rows = st.lists(lines(max_size=5), max_size=max_h)
    return st.builds(_block, rows, st.integers(0, max_w), st.sampled_from(["", "whole", "cells"]))


def _block(lines: list[Line], width: int, ref: str) -> Block:
    rows = [line.to_block(width) for line in lines]
    cells = [row.row(0) for row in rows]
    if ref == "cells":
        return Block(cells, width, refs=[[r.cell_ref(x, 0) for x in range(width)] for r in rows])
    return Block(cells, width, ref=ref or None)


CellSeen = tuple[str, Style, str | None]


def grid(block: Block) -> list[list[CellSeen]]:
    """All that a block shows: the character, style and ref of each cell."""
    rows = [block.row(y) for y in range(block.height)]
    assert all(len(row) == block.width for row in rows)
    return [
        [(cell.char, cell.style, block.cell_ref(x, y)) for x, cell in enumerate(row)]
        for y, row in enumerate(rows)
    ]
