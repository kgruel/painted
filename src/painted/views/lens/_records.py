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

import ast
from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from enum import Enum
from sys import modules
from types import MappingProxyType, ModuleType, NoneType, UnionType
from typing import Annotated, Any, ForwardRef, NamedTuple, Optional, Union, get_args, get_origin
from weakref import ref

from ...core._text_width import display_width
from ...core.block import Block
from ...core.cell import Cell, Style
from ...icon_set import current_icons
from ...meaning import KINDS, Words, reads, understood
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


def styled_words(block: Block, text: str, pieces: Sequence[tuple[str, Any]]) -> Block:
    """``Block.text(text)`` with the words in it in their own style.

    ``pieces`` is what the text was put together from, in order, each with the value it
    says, or None for what only stands between. The text can have been cut since: a cut
    word keeps its style as far as it goes, its ellipsis included.
    """
    if not any(isinstance(value, Words) for _, value in pieces):
        return block
    marks: list[tuple[int, int, int, Style]] = []  # row, first column, last + 1, style
    at = row = column = 0
    for piece, value in pieces:
        whole = text.startswith(piece, at)
        shown = piece if whole else text[at:]
        end = column + display_width(shown)
        if isinstance(value, Words) and (whole or _begins(piece, shown)):
            marks.append((row, column, end, meant_style(value)))
        if not whole:
            break
        at += len(piece)
        lines = piece.replace("\r\n", "\n").split("\n")  # as Block.text breaks them
        if len(lines) > 1:
            row, end = row + len(lines) - 1, display_width(lines[-1])
        column = end
    if all(style == Style() for *_, style in marks):
        return block
    rows = [list(block.row(y)) for y in range(block.height)]
    for y, start, end, style in marks:
        for x in range(start, min(end, block.width)):
            cell = rows[y][x]
            rows[y][x] = Cell(cell.char, cell.style.merge(style))
    return Block(rows, block.width)


def _begins(word: str, shown: str) -> bool:
    """Whether this is a word cut short: some of it, and an ellipsis."""
    mark = current_icons().ellipsis
    kept = shown.removesuffix(mark)
    return kept != shown and kept != "" and word.startswith(kept)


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
    coaxed into one. The values are the ones the record holds; ``meant_fields``
    has them as its class says they are.
    """
    if isinstance(item, dict):
        return dict(item)
    if is_namedtuple(item):
        return dict(item._asdict())
    if is_dataclass(item) and not isinstance(item, type):
        # repr=False is declared suppression, as in transcribe().
        return {f.name: getattr(item, f.name) for f in fields(item) if f.repr}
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
    return [Child(str(i), child) for i, child in enumerate(value)]


def child_count(value: Any) -> int:
    """``len(child_items(value))`` without reading the items."""
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        return len(value)
    return len(record_fields(value) or ())


# --- What a class says about its fields ----------------------------------------------------
#
# An annotation that's still text is looked up, never run: it can be any expression, and
# drawing a value is no time to find out what it does. So a name has to be in the module (or the class) that wrote
# it. One imported for type checkers only, or made inside a function, isn't there; its field
# is shown as it is, and the other fields don't notice.


_kinds_of: dict[int, tuple[ref[type], Mapping[str, type]]] = {}


def record_kinds(cls: type) -> Mapping[str, type]:
    """The shown fields of a record class that say what they mean, and the type from
    ``painted.meaning`` each is declared with. Found once for a class, when one is first
    shown, and kept as long as the class is."""
    # By identity: a metaclass can say its classes are equal, or that they have no hash.
    known = _kinds_of.get(at := id(cls))
    if known is not None and known[0]() is cls:
        return known[1]
    kinds = {name: _kind(annotation, owner) for name, annotation, owner in _annotations(cls)}
    found = MappingProxyType({name: kind for name, kind in kinds.items() if kind is not None})
    _kinds_of[at] = ref(cls, lambda _: _kinds_of.pop(at, None)), found
    return found


def _annotations(cls: type) -> list[tuple[str, Any, type]]:
    """(field, its annotation, the class that wrote it)."""
    if is_dataclass(cls):
        return [(f.name, f.type, _wrote(cls, f)) for f in fields(cls) if f.repr]
    owner = next((base for base in cls.__mro__ if "_fields" in vars(base)), cls)
    try:
        # Python 3.14 keeps no annotations of a NamedTuple, only what works them out. This is
        # its own way of asking, and a name it can't find comes back as a ForwardRef.
        import annotationlib  # ty: ignore[unresolved-import]

        declared = annotationlib.get_annotations(owner, format=annotationlib.Format.FORWARDREF)
    except ImportError:
        declared = vars(owner).get("__annotations__", {})
    except Exception:  # a class can have an __annotate__ of its own, and that can fail
        return []
    return [(name, annotation, owner) for name, annotation in declared.items()]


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
        module = modules.get(owner.__module__)
        for names in (vars(module) if module else {}, vars(owner)):
            if node.id in names:
                return names[node.id]
    elif isinstance(node, ast.Attribute):
        inside = _look_up(node.value, owner)
        if isinstance(inside, (type, ModuleType)):
            return vars(inside).get(node.attr)
    return None
