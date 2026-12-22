"""Declared-schema vocabulary, shared by the lenses that read records.

Two lenses ask the same question of a subject — *what fields does this value
declare?* — and must answer it identically: ``shape.py`` (transcription, the
``paint()`` base case) walks one record's fields, and ``table.py`` projects a
sequence of them into columns. Were they to disagree, the same data would name
different fields depending on which lens you reached for.

The module is private; its names are not, so public siblings may import them
(``painted/views/_frame.py`` sets the precedent). The rule enforcing that is
``test_public_modules_do_not_import_private_symbols_from_siblings``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from ...core._text_width import display_width


def is_namedtuple(x: Any) -> bool:
    """A tuple carrying the NamedTuple protocol (declared field schema)."""
    return isinstance(x, tuple) and hasattr(x, "_fields") and hasattr(x, "_asdict")


def text_of(value: Any) -> str:
    """``str(value)``, also when the value's own ``__str__`` raises."""
    try:
        return str(value)
    except Exception:
        return "<unrepresentable>"


def format_value(value: Any) -> str:
    """Format a scalar for display — the shared leaf spelling.

    Shares leaf spelling, not recursive container rendering or zoom policy.
    Enum identity precedes scalar subclasses (IntEnum/StrEnum); an unnamed
    Flag keeps its own str() fallback rather than inventing TypeName.None.
    """
    if isinstance(value, Enum):
        name = value.name
        return f"{type(value).__name__}.{name}" if name is not None else text_of(value)
    return text_of(value)


def counted_items(items: Sequence[str], sep: str, width: int, more: int = 0) -> str | None:
    """Join items on one row, counting those that do not fit, and ``more`` that were left
    out before; None if none fit."""
    used, shown, end = 0, 0, ""
    for n, item in enumerate(items, 1):
        used += display_width(item) + (len(sep) if n > 1 else 0)
        hidden = len(items) - n + more
        count = f" ... +{hidden} more" if hidden else ""
        if used + len(count) <= width:
            shown, end = n, count
        elif used > width:
            break
    return sep.join(items[:shown]) + end if shown else None


def record_fields(item: Any) -> dict[Any, Any] | None:
    """Project one item to its declared field mapping, or None if it declares none.

    The three declared-schema shapes ``transcribe`` honors (PAINT_DESIGN §3): a
    mapping declares key->value; a dataclass and a NamedTuple each declare named
    fields. Nothing is inferred — an object declaring no field schema is not
    coaxed into one.
    """
    if isinstance(item, dict):
        return dict(item)
    if is_namedtuple(item):
        return dict(item._asdict())
    if is_dataclass(item) and not isinstance(item, type):
        # repr=False is declared suppression, as in transcribe().
        return {f.name: getattr(item, f.name) for f in fields(item) if f.repr}
    return None


def child_items(value: Any) -> list[tuple[str, Any]]:
    """A container's children as (key, child); empty for a leaf.

    Declared fields go by name, sequence items by index, set items by index in
    sorted order.
    """
    declared = record_fields(value)
    if declared is not None:
        return [(text_of(key), child) for key, child in declared.items()]
    if isinstance(value, (set, frozenset)):
        value = sorted(value, key=text_of)
    elif not isinstance(value, (list, tuple)):
        return []
    return [(str(i), child) for i, child in enumerate(value)]


def child_count(value: Any) -> int:
    """``len(child_items(value))`` without reading the items."""
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        return len(value)
    return len(record_fields(value) or ())
