"""A table is its records: every declared field a column, every record a row."""

from __future__ import annotations

from collections import UserDict
from dataclasses import dataclass, field, replace
from enum import IntEnum
from types import MappingProxyType
from typing import Any, NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Align, Block, Line, Span, Style
from painted.core import ContractError, display_width, fit_to_width
from painted.views import AUTO, Column, EllipsisSide, Fill, TableState, table, table_lens

from tests.helpers import row_text
from tests.property.strategies import grid, styles


class Level(IntEnum):
    WARN = 2


@dataclass
class Host:
    name: str
    cores: int
    secret: str = field(default="hidden\nvalue", repr=False)

    def __iter__(self):
        return iter((self.name, self.cores))


@dataclass
class Suppressed:
    secret: str = field(default="hidden", repr=False)


class Pair(NamedTuple):
    left: object
    right: object


one_line = st.text(alphabet="ab 世─\t\x00\x1b\x7f\x85\x9f", max_size=6)
numbers = st.integers(-99, 999) | st.sampled_from([0.5, -2.25])
values = numbers | one_line | st.sampled_from([True, None, Level.WARN])
keys = st.sampled_from(["a", "bb", "世", "a\tb", 1, "1"])
records = st.lists(st.dictionaries(keys, values, max_size=4), max_size=4)
depths = st.integers(1, 3)


def names_of(rows: list[dict]) -> list:
    return list(dict.fromkeys(name for row in rows for name in row))


def written(value: Any) -> str:
    text = "Level.WARN" if value is Level.WARN else str(value)
    return "".join(ch if ch.isprintable() else " " for ch in text)


def aligned(text: str, width: int, *, right: bool) -> str:
    gap = " " * (width - display_width(text))
    return gap + text if right else text + gap


@given(rows=records.filter(names_of), zoom=depths, slack=st.none() | st.integers(0, 9))
def test_a_table_is_a_header_a_rule_and_a_row_for_each_record(
    rows: list[dict], zoom: int, slack: int | None
) -> None:
    names = names_of(rows)
    texts = [[written(name) for name in names]]
    texts += [[written(row[name]) if name in row else "" for name in names] for row in rows]
    widths = [max(map(display_width, column)) for column in zip(*texts, strict=True)]
    is_number = [all(type(row[n]) in (int, float) for row in rows if n in row) for n in names]
    lines = [
        "│".join(aligned(*cell, right=right) for *cell, right in zip(row, widths, is_number))
        for row in texts
    ]
    lines.insert(1, "┼".join("─" * width for width in widths))

    natural = sum(widths) + len(widths) - 1
    block = table_lens(rows, zoom, None if slack is None else natural + slack)
    assert block.width == natural + (slack or 0)
    assert [row_text(block, y) for y in range(block.height)] == [
        row_text(Block.text(line, width=block.width), 0) for line in lines
    ]
    assert {cell.style for y in range(2, block.height) for cell in block.row(y)} <= {Style()}


@given(rows=records, zoom=st.integers(-1, 3), width=st.none() | st.integers(1, 30))
def test_without_depth_or_fields_a_table_is_its_counts(
    rows: list[dict], zoom: int, width: int | None
) -> None:
    fields = len(names_of(rows))
    block = table_lens(rows, zoom, width)
    assert width is None or block.width == width
    if zoom > 0 and fields:
        assert block.height == 2 + len(rows)
        return
    counts = f"{len(rows)} row{'s' * (len(rows) != 1)} x {fields} column{'s' * (fields != 1)}"
    assert grid(block) == grid(Block.text(counts if rows else "0 rows", width=width))


@given(
    rows=records.filter(names_of),
    width=st.none() | st.integers(1, 40),
    data=st.data(),
)
def test_given_columns_are_used_as_they_are(rows: list[dict], width: int | None, data) -> None:
    """What `table` would draw from the same text, with the caller's columns untouched."""
    names = names_of(rows)
    columns = data.draw(st.lists(given_columns, min_size=len(names), max_size=len(names)))
    before = [replace(column) for column in columns]
    block = table_lens(rows, 1, width, columns=columns)
    assert columns == before

    clean = [
        replace(
            column,
            header=replace(
                column.header,
                spans=tuple(replace(s, text=written(s.text)) for s in column.header.spans),
            ),
        )
        for column in columns
    ]
    cells = [[Line.plain(written(r[n]) if n in r else "") for n in names] for r in rows]
    state = TableState().with_count(len(rows))
    drawn = table(state, clean, cells, len(rows), width=width, selected_style=Style())
    assert grid(block) == grid(drawn if width is None else fit_to_width(drawn, width))


given_columns = st.builds(
    Column,
    st.lists(st.builds(Span, one_line, styles()), max_size=2).map(lambda s: Line(tuple(s))),
    st.just(AUTO) | st.integers(0, 9) | st.just(Fill()),
    st.sampled_from(Align),
    ellipsis=st.booleans(),
    ellipsis_side=st.sampled_from(EllipsisSide),
)


@given(
    text=st.tuples(one_line, st.sampled_from(["\n", "\r", "\r\n"]), one_line),
    place=st.sampled_from(["cell", "derived header", "explicit header"]),
    zoom=st.integers(-1, 3),
    width=st.none() | st.integers(1, 40),
)
def test_a_line_break_anywhere_is_refused_at_every_depth(
    text: tuple[str, str, str], place: str, zoom: int, width: int | None
) -> None:
    broken = "".join(text)
    rows = [{"ok": 1}, {broken if place == "derived header" else "ok": broken}]
    if place == "derived header":
        rows[1][broken] = 1
    spans = tuple(map(Span, broken if place == "explicit header" else "ok"))
    columns = [Column(Line.plain("ok"))] * (place == "derived header") + [Column(Line(spans))]
    where = r"row 1, field 'ok'" if place == "cell" else f"{place} at column"
    with pytest.raises(ContractError, match=f"{where}.*single-line.*multiline layout"):
        table_lens(rows, zoom, width, columns=None if place == "cell" else columns)


@given(
    subject=st.sampled_from([object(), [42], [{"a": "x\ny"}], [{"x\ny": 1}], []]),
    zoom=st.integers(-1, 3),
    width=st.integers(-2, 0),
)
def test_no_width_shows_nothing_and_checks_nothing(subject: object, zoom: int, width: int) -> None:
    block = table_lens(subject, zoom, width, columns=[Column(Line.plain("x\ny"))] * 3)
    assert (block.width, block.height) == (0, 1)


@pytest.mark.parametrize("zoom", [0, 1])
def test_every_kind_of_record_declares_its_fields(zoom: int) -> None:
    rows = [Host("api", 8), Pair(1, None), {"cores": 2}, {}, Suppressed()]
    same = [{"name": "api", "cores": 8}, {"left": 1, "right": None}, {"cores": 2}, {}, {}]
    assert grid(table_lens(rows, zoom)) == grid(table_lens(tuple(same), zoom))


@pytest.mark.parametrize("zoom", [0, 1])
@pytest.mark.parametrize("record", [{}, {"a": 1}, Pair(1, 2), Host("a", 1), Suppressed()])
def test_a_bare_record_is_refused_with_the_way_to_write_it(record: object, zoom: int) -> None:
    with pytest.raises(ContractError, match=r"\[record\].*paint"):
        table_lens(record, zoom)


def _unread():
    pytest.fail("read an iterable it should refuse")
    yield


@pytest.mark.parametrize("zoom", [0, 1])
@pytest.mark.parametrize(
    "subject", ["", b"", bytearray(), memoryview(b""), set(), {}.keys(), 5, _unread()], ids=repr
)
def test_only_a_sequence_is_a_table(subject: object, zoom: int) -> None:
    with pytest.raises(ContractError, match="ordered Sequence of records"):
        table_lens(subject, zoom)


@pytest.mark.parametrize("bad", [42, "a", None, (2,), MappingProxyType({"a": 2}), UserDict(a=2)])
def test_a_row_that_is_not_a_record_is_named(bad: object) -> None:
    for zoom in (0, 1):
        with pytest.raises(ContractError, match=rf"row 1 .*{type(bad).__name__}.*NamedTuple"):
            table_lens([{"a": 1}, bad, {"a": 3}], zoom)


@pytest.mark.parametrize("zoom, width", [(0, 1), (1, None)])
def test_columns_must_match_the_fields_and_the_refusal_is_safe_to_print(zoom, width) -> None:
    broken = Column(Line.plain("x\ny"))
    end = "; the explicit list must match the derived order"
    with pytest.raises(ContractError) as refused:
        table_lens([{"a\x1b\n": "x\ny", 42: 0}, {"42": 0}], zoom, width, columns=[broken])
    assert str(refused.value) == (
        r"table_lens was given 1 columns but the data declares 3 ('a\x1b\n', '42', '42')" + end
    )
    for nothing in ([], [{}]):
        with pytest.raises(ContractError) as refused:
            table_lens(nothing, zoom, width, columns=[broken])
        assert str(refused.value) == (
            "table_lens was given 1 columns but the data declares 0" + end
        )


def test_a_header_reaches_table_with_its_refs_and_styles(monkeypatch) -> None:
    """Only visible on the way in: `table` draws headers in its own style, with no refs."""
    seen = []

    def spy(state, columns, rows, **options):
        seen.append(columns[0].header)
        return table(state, columns, rows, **options)

    monkeypatch.setattr("painted.views.lens.table.table", spy)
    header = Line((Span("a\tb", Style(fg="red"), ref="x"), Span("c", ref="y")), Style(italic=True))
    table_lens([{"v": 1}], 1, columns=[Column(header)])
    assert seen == [replace(header, spans=(replace(header.spans[0], text="a b"), header.spans[1]))]
