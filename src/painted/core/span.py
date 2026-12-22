"""Span and Line: styled text primitives for the render layer."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ._text_width import display_width, fits_to, shown
from ._normalize import freeze_fields
from .buffer import BufferView
from .cell import Style

if TYPE_CHECKING:
    from .block import Block, Wrap


@dataclass(frozen=True, slots=True)
class Span:
    """A run of text with a single style — and optionally a single denotation.

    ``ref`` is the per-cell denotation channel (see ``docs/REFS_DESIGN.md``)
    stamped at the text-primitive rung: every cell this span's characters
    produce carries it, through ``to_block``, ``wrap`` (across line breaks),
    and ``paint`` alike — the same way the span's style rides its characters.
    """

    text: str
    style: Style = Style()
    ref: str | None = None

    @property
    def width(self) -> int:
        """Display width, accounting for wide characters.

        Cell-accurate via `display_width`: it measures exactly the cells this
        span materializes to (non-printables scrub to one space cell each), so
        `Line.width` always agrees with `Line.to_block(None).width`.
        """
        return display_width(self.text)


@dataclass(frozen=True, slots=True)
class Line:
    """A sequence of spans forming a single line of styled text.

    ``spans`` is a tuple *after* construction — the annotation states the
    invariant, and ``__post_init__`` normalizes any other sequence into one.
    This follows ``Block.__init__``, which likewise accepts a ``Sequence`` and
    freezes it internally: a public constructor normalizes, and the tuple-only
    fast path stays private (``Block._create``). Without it a ``Line`` built
    from a list behaves correctly through ``width``/``to_block``/``wrap`` and
    then fails several frames away, where the list first meets a tuple
    concatenation — a declaration violation surfacing far from its cause.
    """

    spans: tuple[Span, ...] = ()
    style: Style = Style()

    def __post_init__(self) -> None:
        freeze_fields(self, "spans")

    @classmethod
    def plain(cls, text: str, style: Style = Style()) -> Line:
        """Create a Line from a single unstyled (or uniformly styled) string."""
        return cls((Span(text, style),))

    @property
    def width(self) -> int:
        """Total display width across all spans."""
        return display_width(self._text)

    def paint(self, view: BufferView, x: int, y: int) -> None:
        """Render spans into a BufferView, merging base style onto each span.

        A span's ``ref`` is stamped on every cell it writes (and cleared where
        a ref-less span overwrites). Single-row by contract: a ``\\n`` in a
        span is a space on this delivery path —
        build multi-line content through ``to_block``/``wrap`` instead."""
        texts = shown([span.text for span in self.spans])
        for text, span in zip(texts, self.spans, strict=True):
            view.put_text(x, y, text, self.style.merge(span.style), ref=span.ref)
            x += display_width(text)

    def truncate(self, max_width: int) -> Line:
        """Return a new Line truncated to max_width display columns."""
        return self._between(0, fits_to(self._text, max_width))

    @property
    def _text(self) -> str:
        return "".join([span.text for span in self.spans])

    def _between(self, start: int, stop: int) -> Line:
        """The part of the line from one place in its text to another."""
        kept: list[Span] = []
        for span in self.spans:
            end = len(span.text)
            if start < end and stop > 0:
                whole = start <= 0 and stop >= end
                text = span.text[max(start, 0) : stop]
                kept.append(span if whole else replace(span, text=text))
            start, stop = start - end, stop - end
        return Line(spans=tuple(kept), style=self.style)

    def wrap(self, width: int, *, wrap: Wrap | None = None) -> Block:
        """Reflow this multi-style Line to `width`, returning a multi-row Block.

        The reflowing generalization of `to_block` (which is `Wrap.NONE`,
        one row per declared line): each span's style is merged onto the Line style and rides
        with its characters across line breaks. `wrap` mirrors `Block.text`'s
        modes exactly — the same operation `Block.text(..., wrap=...)` gives a
        single-style `str`, one rung up in style richness. Defaults to
        `Wrap.WORD`. Pad cells are in the Line's base style. The ELLIPSIS marker is
        in the style of what it hides, and has its ref.
        """
        from .block import Wrap, _wrap_runs

        if wrap is None:
            wrap = Wrap.WORD

        return _wrap_runs(self._styled_runs(), width, wrap=wrap, pad_style=self.style)

    def _styled_runs(self) -> list[tuple[str, Style, str | None]]:
        """Project spans into the styled-run stream the wrap engine consumes."""
        return [(span.text, self.style.merge(span.style), span.ref) for span in self.spans]

    def to_block(self, width: int | None) -> Block:
        """Convert this Line to a Block of the given width.

        Builds cells directly from spans, merging Line style onto each span.
        Pads with empty cells if Line is shorter than width.
        Truncates if Line is longer than width.
        ``width=None`` sizes naturally (the width contract: absent is natural) —
        the Block takes the Line's own display width.

        A newline inside a span is declared line structure: the row splits
        there (each segment clipped/padded per this method's single-line
        contract), so `to_block` of a multi-line Line is as tall as its line
        count. `Line.width` remains the single-line measure; natural sizing of
        a multi-line Line takes the widest segment.
        """
        from .block import Wrap, _wrap_runs

        return _wrap_runs(self._styled_runs(), width, wrap=Wrap.NONE, pad_style=self.style)
