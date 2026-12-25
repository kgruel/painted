"""What a value declares, and how it's written: the one reader of values every picture uses.

The table that puts records in columns, the fields of a single one, a tree and a chart ask the
same questions here, so the same data has the same names, words and units in all of them.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import fields as fields_of
from dataclasses import is_dataclass
from datetime import timedelta
from decimal import Decimal
from enum import Enum
from math import inf, isfinite
from re import fullmatch
from sys import modules
from types import MappingProxyType, ModuleType, NoneType, UnionType
from typing import Annotated, Any, ForwardRef, NamedTuple, Optional, Union, get_args, get_origin
from weakref import ref

from ...core._text_width import display_width, truncate_ellipsis
from ...core.fidelity import Fidelity
from ...core.span import Span
from ...core.zoom import Zoom
from ...meaning import KINDS, Words, exactly, reads, understood
from ...palette import current_palette
from ...vocabulary import meant_style
from ..components._line_ellipsis import Amount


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


def said(value: Any) -> Span:
    """A value as it's shown, in the style it declares for itself."""
    kind = Amount if is_amount(value) else Span
    return kind(format_value(value), meant_style(value))


def is_amount(value: Any) -> bool:
    """How much or how many there is of something: a number, and not a flag or a name."""
    return isinstance(value, (int, float, timedelta, Decimal)) and not isinstance(
        value, (bool, Enum)
    )


def whole_items(
    items: Sequence[str], sep: str, width: int, more: int = 0
) -> tuple[int, str] | None:
    """How many items fit on one row, and the count of those that do not, with ``more`` that
    were left out before; None if none fit."""
    used, shown, end = 0, 0, ""
    for n, item in enumerate(items, 1):
        used += display_width(item) + (len(sep) if n > 1 else 0)
        hidden = len(items) - n + more
        count = f" ... +{hidden} more" if hidden else ""
        if used + len(count) <= width:
            shown, end = n, count
        elif used > width:
            break
    return (shown, end) if shown else None


def record_fields(item: Any) -> dict[Any, Any] | None:
    """Project one item to its declared field mapping, or None if it declares none.

    Three shapes declare a schema (PAINT_DESIGN §3): a
    mapping declares key->value; a dataclass and a NamedTuple each declare named
    fields. Nothing is inferred — an object declaring no field schema is not
    coaxed into one. The values are the ones the record holds; ``meant_fields``
    has them as its class says they are.
    """
    if isinstance(item, dict):
        return dict(item)
    if is_namedtuple(item):
        return dict(item._asdict())
    if is_dataclass(item) and not isinstance(item, type):
        # repr=False is the class keeping a field to itself.
        return {f.name: getattr(item, f.name) for f in fields_of(item) if f.repr}
    return None


def meant_fields(item: Any) -> dict[Any, Any] | None:
    """``record_fields``, each value as the type its field was declared with. Only for what
    painted draws itself: anything handed back to an app has the value the app put in."""
    values = record_fields(item)
    if values is None or isinstance(item, dict):
        return values
    for name, kind in record_kinds(type(item)).items():
        if name in values:
            values[name] = understood(values[name], kind)
    return values


class Child(NamedTuple):
    """One value inside another."""

    key: str
    value: Any  # as its container holds it
    declared: type | None = None  # what its field says it is, if painted has a reading for it
    numbered: bool = False  # the key is only its place in a list

    @property
    def meant(self) -> Any:
        return understood(self.value, self.declared)


def child_items(value: Any) -> list[Child]:
    """A container's children; empty for a leaf.

    Declared fields go by name, sequence items by index, set items by index in
    sorted order.
    """
    declared = record_fields(value)
    if declared is not None:
        kinds = {} if isinstance(value, dict) else record_kinds(type(value))
        return [Child(text_of(key), child, kinds.get(key)) for key, child in declared.items()]
    if isinstance(value, (set, frozenset)):
        value = sorted(value, key=text_of)
    elif not isinstance(value, (list, tuple)):
        return []
    return [Child(str(i), child, numbered=True) for i, child in enumerate(value)]


def child_count(value: Any) -> int:
    """``len(child_items(value))`` without reading the items."""
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        return len(value)
    return len(record_fields(value) or ())


# --- A value on one row -----------------------------------------------------------------

# The most values one row writes out, and the most containers it writes inside each other.
_ROW_VALUES = 10_000
_ROW_DEPTH = 50
_MAX_DEPTH = 6


def cut_text(text: str, fidelity: Fidelity) -> str:
    """A string inside the ``chars`` budget."""
    if not fidelity.has_char_limit:
        return text
    return truncate_ellipsis(text, fidelity.chars)


def joined(items: Sequence[Sequence[Span]]) -> list[Span]:
    return [span for item in items for span in (Span(", "), *item)][1:]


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


def values_in(value: Any, known: dict[int, int]) -> int:
    """How many values it takes to write all of ``value``. A list in two places is written
    twice, so a small one can take more than there is room for."""
    if not any(type(value) is kind for kind in (dict, list, tuple, set, frozenset)):
        return 1  # an app's own is written by itself
    if id(value) not in known:
        known[id(value)] = 1  # for one that is inside itself
        try:
            inside = [values_in(child.value, known) for child in child_items(value)]
            known[id(value)] = 1 + sum(inside)
        except RecursionError:
            pass
    return known[id(value)]


def whole_amount(value: Any) -> str | None:
    try:
        return exactly(value)
    except Exception:  # an int too long to write in decimal
        return None


# How Python writes each container around what's in it.
_AROUND = ((dict, "{", "}"), (list, "[", "]"), (tuple, "(", ")"), (set, "{", "}"))


def inline(value: Any, fidelity: Fidelity) -> list[Span]:
    """A value on its container's one row. A nested container has no row of its own to cut, so
    one that goes over a budget becomes its count, and one that doesn't is written as Python
    writes it, except that what's in it reads as it does anywhere: words, sizes, lengths of
    time. A record is its fields, and several of them are how many."""
    if isinstance(value, str) and not isinstance(value, Enum):
        return [Span(cut_text(" ".join(value.splitlines()) if "\n" in value else value, fidelity))]
    limited = fidelity.has_char_limit or fidelity.has_line_limit
    if (limited and not _fits(value, fidelity)) or values_in(value, {}) > _ROW_VALUES:
        return [Amount(f"{type(value).__name__}[{child_count(value)}]")]
    if _unwritten(value):
        spans = [Span("{")]
        for name, held in (meant_fields(value) or {}).items():
            spans.append(Span(f"{', ' if len(spans) > 1 else ''}{text_of(name)}: "))
            # A record in a record in a row is more than a row is for.
            spans += [Span("{\u2026}")] if _unwritten(held) else inline(held, fidelity)
        return [*spans, Span("}")]
    if any(type(value) is kind for kind, _, _ in _AROUND):
        return _written(value, ())
    if asked_for_all(fidelity) and (exact := whole_amount(value)) is not None:
        return [said(value), Amount(f" ({exact})", current_palette().muted)]
    return [said(value)]


def _written(value: Any, above: tuple[int, ...]) -> list[Span]:
    """A value in a container in a row. An app's own container is written as it says itself."""
    # `is`, because an app's own class can refuse to be a key, or be read at all.
    around = next(((a, b) for kind, a, b in _AROUND if type(value) is kind), None)
    if around is None:
        if isinstance(value, (Enum, *KINDS)) or is_amount(value):
            return [said(value)]
        try:
            return [Span(repr(value))]
        except Exception:
            return [Span("<unrepresentable>")]
    start, end = around
    if not value:
        return [Span("()" if type(value) is tuple else "{}" if start == "{" else "[]")]
    if id(value) in above or len(above) > _ROW_DEPTH:
        return [Span(f"{start}\u2026{end}")]
    above = (*above, id(value))
    if type(value) is dict:
        keys = [(*_written(key, above), Span(": ")) for key in value]
        items = [[*key, *_written(held, above)] for key, held in zip(keys, value.values())]
        return [Span(start), *joined(items), Span(end)]
    if any(_unwritten(item) for item in value):
        return [Amount(f"[{len(value)}]")]
    held = sorted(value, key=text_of) if type(value) is set else value
    end = f",{end}" if type(value) is tuple and len(value) == 1 else end
    return [Span(start), *joined([_written(item, above) for item in held]), Span(end)]


def _unwritten(value: Any) -> bool:
    """Whether ``value`` is a record whose class doesn't say how to write one in a row."""
    declares = is_namedtuple(value) or (is_dataclass(value) and not isinstance(value, type))
    return declares and type(value).__str__ is object.__str__


def holds_records(value: Any) -> bool:
    """Whether there is anything in ``value`` that has something in it."""
    return any(child_count(child.value) for child in child_items(value))


def asked_for_all(fidelity: Fidelity) -> bool:
    return fidelity.depth >= Zoom.FULL


def number(value: Any) -> float | None:
    """What a value is on a scale: bytes, seconds, or the number itself. None for what has no
    place on one."""
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, (str, bytes)) or not hasattr(type(value), "__float__"):
        return None
    try:
        return float(value)
    except OverflowError:
        return inf if value > 0 else -inf
    except Exception:  # an array of several
        return None


def amount(value: Any, fidelity: Fidelity) -> str:
    """A number as a chart writes it beside its mark: with its unit, and short."""
    if asked_for_all(fidelity):
        return whole_amount(value) or format_value(value)
    if type(value) is not float or not isfinite(value):
        return format_value(value)
    return f"{value:.0f}" if 1e4 <= abs(value) < 1e15 else f"{value:.4g}"


class Kind(NamedTuple):
    """The field a record holds more of its own kind in, and those it holds."""

    name: Any
    held: Sequence[Any]


def holds_its_kind(value: Any) -> Kind | None:
    """A folder's folders. None for a record whose class has no such field, or more than one.

    A dataclass says so in the field's annotation, so it holds for every one of the class. A
    NamedTuple, or a field that is only a ``list``, is known by what is in it."""
    if isinstance(value, dict) or (fields := record_fields(value)) is None:
        return None
    cls = type(value)
    said_so = _about(cls).own_kind
    if len(said_so) == 1:
        held = fields.get(said_so[0])
        return Kind(said_so[0], held or ()) if isinstance(held, (list, tuple, NoneType)) else None
    if said_so:
        return None
    found = [
        Kind(name, held)
        for name, held in fields.items()
        if isinstance(held, (list, tuple)) and held and all(type(item) is cls for item in held)
    ]
    return found[0] if len(found) == 1 else None


def _several(annotation: Any, name: str) -> bool:
    """Whether an annotation such as ``list[Folder]``, or the text of it, is several of the
    class called ``name``."""
    if isinstance(annotation, ForwardRef):
        annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        return fullmatch(rf"(\w+\.)*(list|tuple|List|Tuple|Sequence)\[[\"']?(\w+\.)*{name}[\"']?(, \.\.\.)?\]( \| None)?", annotation) is not None  # fmt: skip
    if get_origin(annotation) in (Union, UnionType):
        return any(_several(part, name) for part in get_args(annotation))
    if get_origin(annotation) not in (list, tuple, Sequence):
        return False
    given = get_args(annotation)[0]
    given = getattr(given, "__forward_arg__", given)
    return given == name if isinstance(given, str) else getattr(given, "__name__", None) == name


# --- What a class says about its fields ----------------------------------------------------
#
# Only a dataclass says it here. It has its annotations ready, where Python 3.14 has to run
# those of a NamedTuple again for anyone who asks, and drawing a value is no time for that.
#
# For the same reason an annotation that's still text is looked up, never run. A name stands
# for what it does in the class that wrote it, and then in its module. One imported for type
# checkers only isn't there, and one made inside a function can't be told from the module's,
# so those fields are shown as they are, and the others don't notice.


class _About(NamedTuple):
    kinds: Mapping[str, type]
    own_kind: tuple[str, ...]  # the fields that hold several of the class itself


_found: dict[int, tuple[ref[type], _About]] = {}


def record_kinds(cls: type) -> Mapping[str, type]:
    """The shown fields of a record class that say what they mean, and the type from
    ``painted.meaning`` each is declared with."""
    return _about(cls).kinds


def _about(cls: type) -> _About:
    """Found once for a class, when one is first shown, and kept as long as the class is."""
    # By identity: a metaclass can say its classes are equal, or that they have no hash.
    known = _found.get(at := id(cls))
    if known is not None and known[0]() is cls:
        return known[1]
    wrote = [(f, _wrote(cls, f)) for f in fields_of(cls) if f.repr] if is_dataclass(cls) else []
    kinds = {f.name: kind for f, owner in wrote if (kind := _kind(f.type, owner)) is not None}
    own_kind = tuple(f.name for f, owner in wrote if _several(f.type, owner.__name__))
    found = _About(MappingProxyType(kinds), own_kind)
    _found[at] = ref(cls, lambda _: _found.pop(at, None)), found
    return found


def _wrote(cls: type, field: Any) -> type:
    for base in reversed(cls.__mro__):
        if vars(base).get("__dataclass_fields__", {}).get(field.name) is field:
            return base
    return cls


def _kind(annotation: Any, owner: type) -> type | None:
    """The type of ``painted.meaning`` an annotation stands for: ``State``, ``State | None``,
    ``Annotated[State, ...]``, or the text of any of these."""
    if isinstance(annotation, ForwardRef):
        annotation = annotation.__forward_arg__
    if isinstance(annotation, str):
        try:
            return _kind_named(ast.parse(annotation.strip(), mode="eval").body, owner)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return None
    if isinstance(annotation, type):
        return annotation if issubclass(annotation, KINDS) else None
    given = get_args(annotation)
    if get_origin(annotation) in (Union, UnionType):
        given = [each for each in given if each is not NoneType]
        return _kind(given[0], owner) if len(given) == 1 else None
    return _kind(given[0], owner) if get_origin(annotation) is Annotated else None


def _kind_named(node: ast.expr, owner: type) -> type | None:
    match node:
        case ast.Constant(value=str(text)):
            return _kind(text, owner)
        case ast.BinOp(left=left, op=ast.BitOr(), right=right):
            return _only([left, right], owner)
        case ast.Subscript(value=form, slice=inner):
            given = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            called = _look_up(form, owner)
            if called is Annotated:
                return _kind_named(given[0], owner) if given else None
            return _only(given, owner) if called is Optional or called is Union else None
        case ast.Name() | ast.Attribute():
            found = _look_up(node, owner)
            return None if isinstance(found, str) else _kind(found, owner)
    return None


def _only(given: Sequence[ast.expr], owner: type) -> type | None:
    """The one of these that isn't None, if there is just one."""
    given = [node for node in given if not (isinstance(node, ast.Constant) and node.value is None)]
    return _kind_named(given[0], owner) if len(given) == 1 else None


def _look_up(node: ast.expr, owner: type) -> Any:
    if isinstance(node, ast.Name):
        own = vars(owner)
        if node.id in own:  # also if it's no type: the module's would be a guess
            return own[node.id]
        module = modules.get(owner.__module__)
        if module is not None and "<locals>" not in owner.__qualname__:
            return vars(module).get(node.id)
    elif isinstance(node, ast.Attribute):
        inside = _look_up(node.value, owner)
        if isinstance(inside, (type, ModuleType)):
            return vars(inside).get(node.attr)
    return None
