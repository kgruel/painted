"""The floor's promises, as cases worked out by the Lean model in ``model/``.

``vectors/README.md`` says what each case means. Every case runs through each public
way of doing what it describes, so two ways that disagree can't both pass.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from painted import IconSet, RefScheme, use_icons, use_refs
from painted.core import (
    Block,
    Buffer,
    BufferView,
    Cell,
    ColorDepth,
    Line,
    Span,
    Style,
    Wrap,
    Writer,
    display_width,
    fit_to_width,
)
from painted.core._text_width import clusters
from tests.vt import Look, Row, Shown, Terminal

ROOT = Path(__file__).resolve().parents[2]
VECTORS, MODEL = ROOT / "vectors", ROOT / "model"

LINK, URI = "doc:a", "https://x/a"
STYLES = {
    "plain": Style(),
    "bold": Style(bold=True),
    "reverse": Style(reverse=True),
    "red": Style(fg="red"),
    "blue": Style(fg="blue"),
    "link": Style(),
}
REFS = {"link": LINK}
STYLE_NAMES = {(style, REFS.get(name)): name for name, style in STYLES.items()}
LOOKS = {
    "plain": Look(),
    "bold": Look(marks=frozenset({"bold"})),
    "reverse": Look(marks=frozenset({"reverse"})),
    "red": Look(fg=1),
    "blue": Look(fg=4),
    "link": Look(),
}

Case = dict[str, Any]
Check = Callable[[Case], None]


# --- Between vectors and painted ---------------------------------------------


def line_of(runs: list[dict[str, Any]], style: str = "plain") -> Line:
    widths = [width for run in runs for width in run["widths"]]
    found = [0 if width is not None else None for width in widths]
    for _, columns, start in clusters("".join(run["text"] for run in runs)):
        found[start] = columns
    assert found == widths, "wcwidth no longer divides or measures this case as the model does"
    spans = [Span(run["text"], STYLES[run["style"]], REFS.get(run["style"])) for run in runs]
    return Line(tuple(spans), STYLES[style])


def cells(row: list[tuple[Cell, str | None]]) -> list[list[str]]:
    return [[cell.char, STYLE_NAMES[cell.style, ref]] for cell, ref in row]


def rows_of(block: Block) -> list[list[list[str]]]:
    return [
        cells([(cell, block.cell_ref(x, y)) for x, cell in enumerate(block.row(y))])
        for y in range(block.height)
    ]


def read(buffer: Buffer) -> list[list[list[str]]]:
    return [
        cells([(buffer.get(x, y), buffer.hit(x, y)) for x in range(buffer.width)])
        for y in range(buffer.height)
    ]


def buffer_of(rows: list[list[list[str]]]) -> Buffer:
    buffer = Buffer(len(rows[0]) if rows else 0, len(rows))
    for y, row in enumerate(rows):
        spans = [Span(char, STYLES[style], REFS.get(style)) for char, style in row]
        Line(tuple(spans)).to_block(None).paint(buffer, 0, y)
    assert read(buffer) == rows
    return buffer


def shown(rows: list[list[list[str] | None]]) -> list[Row]:
    links = {"link": URI}
    return [
        [
            None if cell is None else Shown(cell[0], LOOKS[cell[1]], links.get(cell[1]))
            for cell in row
        ]
        for row in rows
    ]


def terminal_showing(rows: Any) -> Terminal:
    terminal = Terminal(len(rows[0]) if rows else 0, len(rows))
    terminal.grid = shown(rows)
    return terminal


def replay(terminal: Terminal, old: Buffer, new: Buffer) -> str:
    with use_refs(RefScheme("doc", {"a": URI}.get)):
        Writer(terminal, color_depth=ColorDepth.BASIC).write_frame(new.diff(old))
    return terminal.getvalue()


def answers(case: Case, got: object, form: Callable[[Any], object] = lambda rows: rows) -> None:
    assert got == form(case["expect"])


# --- Text --------------------------------------------------------------------


def one_style(case: Case) -> tuple[str, Style] | None:
    """The text and its style, if it is one run in the line's own style. That is all a
    ``Block`` can be asked for: it pads, and marks a cut, in the style of its text."""
    line = case["line"]
    if len(case["text"]) != 1 or case["text"][0]["style"] not in ("plain", line):
        return None
    return case["text"][0]["text"], STYLES[line]


def only_row(case: Case, make: Callable[[], Block]) -> Check:
    def check(case: Case) -> None:
        (row,) = rows_of(make())
        answers(case, row)

    return check


def text_paths(case: Case) -> Iterator[tuple[str, Check]]:
    line, width = line_of(case["text"], case["line"]), case["width"]
    yield "Line.to_block", only_row(case, lambda: line.to_block(width))
    if width is not None:

        def shorter(case: Case) -> None:
            (row,) = rows_of(line.truncate(width).to_block(None))
            assert row == case["expect"][: len(row)]
            assert all(char == " " for char, _ in case["expect"][len(row) :])

        yield "Line.truncate", shorter
    if one := one_style(case):
        yield "Block.text", only_row(case, lambda: Block.text(*one, width=width))
        yield "Block.column", only_row(case, lambda: Block.column([one], width=width))


def ellipsis_paths(case: Case) -> Iterator[tuple[str, Check]]:
    line, width = line_of(case["text"], case["line"]), case["width"]
    ways: dict[str, Callable[[], Block]] = {
        "Line.wrap": lambda: line.wrap(width, wrap=Wrap.ELLIPSIS)
    }
    if one := one_style(case):
        ways["Block.text"] = lambda: Block.text(*one, width=width, wrap=Wrap.ELLIPSIS)
        ways["fit_to_width"] = lambda: fit_to_width(Block.text(*one), width)

    def marked(make: Callable[[], Block]) -> Callable[[], Block]:
        def block() -> Block:
            with use_icons(IconSet(ellipsis=case["marker"]["text"])):
                return make()

        return block

    for name, make in ways.items():
        yield name, only_row(case, marked(make))


def wrap_paths(case: Case) -> Iterator[tuple[str, Check]]:
    line, width = line_of(case["text"], case["line"]), case["width"]
    wrap = {"character": Wrap.CHAR, "word": Wrap.WORD}[case["break"]]
    yield "Line.wrap", lambda case: answers(case, rows_of(line.wrap(width, wrap=wrap)))
    if one := one_style(case):
        yield (
            "Block.text",
            lambda case: answers(case, rows_of(Block.text(*one, width=width, wrap=wrap))),
        )


# --- Paint -------------------------------------------------------------------


def paint_paths(case: Case) -> Iterator[tuple[str, Check]]:
    lines = [line_of(runs, case["line"]) for runs in case["block"]]
    y, x = case["at"]
    made = [line.to_block(None) for line in lines]
    refs = [[row.cell_ref(column, 0) for column in range(row.width)] for row in made]
    linked = {ref for row in refs for ref in row}
    block = Block(
        [row.row(0) for row in made], made[0].width, refs=refs if linked - {None} else None
    )
    region = case.get("region")

    def view(buffer: Buffer) -> BufferView:
        top, left, height, width = region or (0, 0, buffer.height, buffer.width)
        return buffer.region(left, top, width, height)

    def target(buffer: Buffer) -> Buffer | BufferView:
        return view(buffer) if region else buffer

    def painted(paint: Callable[[Buffer], None]) -> Check:
        def check(case: Case) -> None:
            buffer = buffer_of(case["before"])
            paint(buffer)
            answers(case, read(buffer))

        return check

    def line_paint(buffer: Buffer) -> None:
        for i, line in enumerate(lines):
            line.paint(view(buffer), x, y + i)

    def put_text(buffer: Buffer) -> None:
        for i, line in enumerate(lines):
            (span,) = line.spans
            style = line.style.merge(span.style)
            target(buffer).put_text(x, y + i, span.text, style, span.ref)

    def on_screen(case: Case) -> None:
        old = buffer_of(case["before"])
        new = old.clone()
        block.paint(target(new), x, y)
        terminal = terminal_showing(case["before"])
        replay(terminal, old, new)
        answers(case, terminal.grid, shown)

    def first_frame(case: Case) -> None:
        new = buffer_of(case["before"])
        block.paint(target(new), x, y)
        blank = Buffer(new.width, new.height)
        terminal = terminal_showing(read(blank))
        replay(terminal, blank, new)
        answers(case, terminal.grid, shown)

    on = "BufferView" if region else "Buffer"
    if not region:
        yield "Block.paint", painted(lambda buffer: block.paint(buffer, x, y))
    yield "Block.paint on a view", painted(lambda buffer: block.paint(view(buffer), x, y))
    if linked == {LINK}:
        whole = Block([block.row(i) for i in range(block.height)], block.width, ref=LINK)
        yield "Block.paint, one link", painted(lambda buffer: whole.paint(target(buffer), x, y))
    yield "Line.paint", painted(line_paint)
    yield "Block.paint, then the diff", on_screen
    yield "Block.paint, in a first frame", first_frame
    if all(len(line.spans) == 1 for line in lines):
        yield f"{on}.put_text", painted(put_text)
    # `put` and `fill` are given one character.
    if len(lines) == 1 and len(lines[0].spans) == 1 and len(clusters(lines[0].spans[0].text)) == 1:
        (span,) = lines[0].spans
        char, style, ref = span.text, lines[0].style.merge(span.style), span.ref

        def put(buffer: Buffer) -> None:
            if ref is None:
                target(buffer).put(x, y, char, style)
            else:
                target(buffer).put_ref(x, y, char, style, ref)

        yield f"{on}.put", painted(put)
        if ref is None:
            width = display_width(char)
            yield (
                f"{on}.fill",
                painted(lambda buffer: target(buffer).fill(x, y, width, 1, char, style)),
            )


# --- Diff and the terminal ---------------------------------------------------


def diff_paths(case: Case) -> Iterator[tuple[str, Check]]:
    def check(case: Case) -> None:
        terminal = terminal_showing(case["before"])
        output = replay(terminal, buffer_of(case["before"]), buffer_of(case["after"]))
        assert terminal.grid == shown(case["after"])
        may_touch = {(y, x) for y, x in case["expect"]["touches"]}
        # What a character of several code points could be drawn over is written again.
        again = {
            (y, x + n)
            for y, x in may_touch
            if len(char := case["after"][y][x][0]) > 1
            for n in range(2 * len(char))
        }
        assert terminal.touched <= may_touch | again
        assert not terminal.rewritten
        assert may_touch or output == ""

    yield "Buffer.diff and Writer", check


def terminal_paths(case: Case) -> Iterator[tuple[str, Check]]:
    def check(case: Case) -> None:
        terminal = terminal_showing(case["before"])
        for write in case["writes"]:
            y, x = write["at"]
            terminal.put(y, x, *shown([write["cells"]]))
        assert terminal.grid == shown(case["expect"])

    yield "the reference terminal", check


# --- Running them ------------------------------------------------------------

KINDS = {
    "text": text_paths,
    "ellipsis": ellipsis_paths,
    "wrap": wrap_paths,
    "paint": paint_paths,
    "diff": diff_paths,
    "terminal": terminal_paths,
}

FILES = {
    path.relative_to(VECTORS): json.loads(path.read_text()) for path in VECTORS.rglob("*.json")
}
RUNS = {
    f"{file.with_suffix('')}: {case['name']}: {way}": (case, check)
    for file, cases in sorted(FILES.items())
    for case in cases
    for way, check in KINDS[case["kind"]](case)
}


@pytest.mark.parametrize(("case", "check"), [pytest.param(*RUNS[name], id=name) for name in RUNS])
def test_vector(case: Case, check: Check) -> None:
    check(case)


def test_every_vector_is_read() -> None:
    ran = {id(case) for case, _ in RUNS.values()}
    unread = [
        f"{file}: {case['name']}"
        for file, cases in FILES.items()
        for case in cases
        if id(case) not in ran
    ]
    assert not unread
    assert all(FILES.values()), "a vector file holds no cases"
    assert {case["kind"] for case, _ in RUNS.values()} == set(KINDS)
    # The model names each file it writes, so one that is lost is missed here.
    written = re.search(r"def files .*?\n\n", (MODEL / "Gen/Cases.lean").read_text(), re.DOTALL)
    assert written and set(re.findall(r'\("(\w+)", ', written[0])) == {f.stem for f in FILES}
