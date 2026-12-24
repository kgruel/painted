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

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from enum import Enum
from functools import lru_cache
from types import MappingProxyType
from typing import Any, get_args, get_type_hints

from ...core._text_width import display_width
from ...core.block import Block
from ...core.cell import Cell, Style
from ...meaning import reads, understood
from ...vocabulary import meant_style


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
    A value whose type says what it means (``painted.meaning``) is read that way.
    Enum identity precedes scalar subclasses (IntEnum/StrEnum); an unnamed
    Flag keeps its own str() fallback rather than inventing TypeName.None.
    """
    try:
        said = reads(value)
    except Exception:  # an int too long to write in decimal
        said = None
    if said is not None:
        return said
    if isinstance(value, Enum):
        name = value.name
        return f"{type(value).__name__}.{name}" if name is not None else text_of(value)
    return text_of(value)


def styled(block: Block, start: int, end: int, style: Style) -> Block:
    """A block with these columns of its first row in ``style``: where a word ended up,
    once the text around it has been laid out and cut."""
    if style == Style() or start >= min(end, block.width):
        return block
    first = [
        Cell(cell.char, cell.style.merge(style)) if start <= x < end else cell
        for x, cell in enumerate(block.row(0))
    ]
    rows = [first, *(block.row(y) for y in range(1, block.height))]
    refs = [[block.cell_ref(x, y) for x in range(block.width)] for y in range(block.height)]
    return Block(rows, block.width, refs=refs if any(map(any, refs)) else None)


def styled_items(block: Block, text: str, items: Sequence[tuple[str, Any]], sep: str) -> Block:
    """A row of ``items``, each a (shown, value) after its ``sep``, with the words among the
    values in their own style. ``text`` is what the row says, which can be less than all of
    them: what was cut, or stands after a line break, is left alone."""
    whole = ""
    for shown, value in items:
        before = whole + sep if whole else ""
        whole = before + shown
        if not text.startswith(whole) or "\n" in whole or "\r" in whole:
            break
        if (style := meant_style(value)) != Style():
            said = format_value(value)
            start = display_width(before + shown[: shown.rindex(said)])
            block = styled(block, start, start + display_width(said), style)
    return block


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
        return _understood(type(item), item._asdict())
    if is_dataclass(item) and not isinstance(item, type):
        # repr=False is declared suppression: honor it by dropping the field.
        shown = {f.name: getattr(item, f.name) for f in fields(item) if f.repr}
        return _understood(type(item), shown)
    return None


def _understood(cls: type, values: Mapping[str, Any]) -> dict[Any, Any]:
    """Each value as the type its field was declared with, where that says what it means."""
    declared = _declared(cls)
    return {name: understood(value, declared.get(name)) for name, value in values.items()}


@lru_cache(maxsize=256)
def _declared(cls: type) -> Mapping[str, Any]:
    """Each field's type, ``State`` for a ``State | None``. A name that can't be looked up
    (imported for type checkers only) hides its own field's type and no other."""
    unknown: dict[str, Any] = {}
    while True:
        try:
            hints = get_type_hints(cls, localns=unknown or None)
            break
        except NameError as error:
            if not error.name or error.name in unknown:
                return MappingProxyType({})
            unknown[error.name] = Any
        except Exception:  # an annotation can be any expression, and raise anything
            return MappingProxyType({})
    found = {}
    for name, hint in hints.items():
        given = [each for each in get_args(hint) if each is not type(None)]
        found[name] = given[0] if len(given) == 1 and type(None) in get_args(hint) else hint
    return MappingProxyType(found)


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
