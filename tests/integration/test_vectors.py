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

from painted import IconSet, use_icons
from painted.core import (
    Block,
    Buffer,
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

VECTORS = Path(__file__).resolve().parents[2] / "vectors"

# What today's code gets wrong: why, in which case, and which ways of doing it. Only
# ever remove from this. A run that starts to pass fails until it is taken off.
EXPECTED_FAILURES: dict[str, dict[str, list[str]]] = {
    "writes nothing to the other half of a wide character, and counts on the terminal to blank it": {
        "diff: a wide character moves left by one": ["Buffer.diff and Writer"],
        "diff: a wide character over halves of two others": ["Buffer.diff and Writer"],
        "diff: a wide character is cleared": ["Buffer.diff and Writer"],
        "diff: a letter and a blank where a wide character was": ["Buffer.diff and Writer"],
        "diff: a letter and a blank in the wide character's style": ["Buffer.diff and Writer"],
        "diff: a panel opens over wide text": ["Buffer.diff and Writer"],
        "paint: over the left half of a wide character": ["Block.paint, then the diff"],
        "questions: right half of a styled wide character is left over": [
            "Block.paint, then the diff"
        ],
    },
    "leaves the left half of a wide character standing when its right half is painted over": {
        "paint: over the right half of a wide character": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
            "Buffer.put",
            "Buffer.fill",
        ],
        "paint: a wide character over halves of two others": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
        ],
        "paint: a blank over the right half of a wide character": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
            "Buffer.put",
            "Buffer.fill",
        ],
        "paint: a panel over wide text loses neither border": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
        ],
        "paint: a panel of several rows over wide text": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
        ],
        "questions: left half of a styled wide character is left over": [
            "Block.paint",
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "Buffer.put_text",
            "Buffer.put",
            "Buffer.fill",
        ],
    },
    "puts down the left half of a wide character without the right": {
        "paint: a wide character over halves of two others": ["Buffer.put"],
        "paint: a wide character cut by the right edge": ["Buffer.put"],
        "paint: a cut half keeps the style it was painted in": ["Buffer.put"],
    },
    "skips a control character, so what was under it shows through": {
        "paint: a tab covers what was under it": ["Line.paint", "Buffer.put_text"],
        "paint: a tab between two styles": ["Line.paint"],
        "paint: a carriage return covers what was under it": ["Line.paint", "Buffer.put_text"],
    },
}

STYLES = {"plain": Style(), "bold": Style(bold=True), "reverse": Style(reverse=True)}
STYLE_NAMES = {style: name for name, style in STYLES.items()}

Case = dict[str, Any]
Check = Callable[[Case], None]


# --- Between vectors and painted ---------------------------------------------


def spans(runs: list[dict[str, Any]]) -> Line:
    for run in runs:
        measured = [display_width(ch) for ch in run["text"]]
        assert measured == run["widths"], "wcwidth's tables no longer agree with this case"
    return Line(tuple(Span(run["text"], STYLES[run["style"]]) for run in runs))


def cells(row: tuple[Cell, ...] | list[Cell]) -> list[list[str]]:
    """A row as vectors write it. painted stores a right half as a space in the
    same style, so that is what one looks like; a half without it reads as alone."""
    out: list[list[str]] = []
    for cell in row:
        style = STYLE_NAMES[cell.style]
        after_left = bool(out) and out[-1][0] != "" and display_width(out[-1][0]) == 2
        is_right = after_left and cell.char == " " and style == out[-1][1]
        out.append(["" if is_right else cell.char, style])
    return out


def read(buffer: Buffer) -> list[list[list[str]]]:
    return [cells([buffer.get(x, y) for x in range(buffer.width)]) for y in range(buffer.height)]


def buffer_of(rows: list[list[list[str]]]) -> Buffer:
    buffer = Buffer(len(rows[0]) if rows else 0, len(rows))
    for y, row in enumerate(rows):
        Line(tuple(Span(char, STYLES[style]) for char, style in row)).to_block(None).paint(
            buffer, 0, y
        )
    if read(buffer) != rows:  # Not an assertion: no expected failure may cover it.
        raise RuntimeError(f"could not build the buffer {rows}")
    return buffer


class Terminal:
    """A terminal that shows ``rows``, and forgets the other half of any wide
    character it writes over."""

    def __init__(self, rows: list[list[list[str]]]) -> None:
        self.rows: list[list[list[str] | None]] = [[*row] for row in rows]
        self.touched: set[tuple[int, int]] = set()

    def write(self, y: int, x: int, new: list[list[str]]) -> None:
        row, end = self.rows[y], x + len(new)
        if x > 0 and (right := row[x]) is not None and right[0] == "":
            row[x - 1] = None
        if end < len(row) and (right := row[end]) is not None and right[0] == "":
            row[end] = None
        row[x:end] = new
        self.touched |= {(y, column) for column in range(x, end)}

    def feed(self, output: str) -> None:
        sgr = {Writer(io.StringIO()).apply_style(style): name for name, style in STYLES.items()}
        y, x, style = 0, 0, "plain"
        for code, char in re.findall(r"(\x1b\[[?\d;]*[A-Za-z])|(.)", output, re.DOTALL):
            if char:
                new = [[char, style], ["", style]][: display_width(char)]
                self.write(y, x, new)
                x += len(new)
            elif code.endswith("H"):
                y, x = (int(n) - 1 for n in code[2:-1].split(";"))
            elif code == "\x1b[0m":
                style = "plain"
            elif code not in ("\x1b[?2026h", "\x1b[?2026l"):
                style = sgr[code]


def replay(terminal: Terminal, old: Buffer, new: Buffer) -> str:
    out = io.StringIO()
    Writer(out, color_depth=ColorDepth.NONE).write_frame(new.diff(old))
    terminal.feed(out.getvalue())
    return out.getvalue()


def answers(case: Case, got: object) -> None:
    """An open question takes either answer, but nothing else."""
    if "answers" in case:
        assert got in case["answers"].values()
    else:
        assert got == case["expect"]


# --- Text --------------------------------------------------------------------


def text_paths(case: Case) -> Iterator[tuple[str, Check]]:
    line, width = spans(case["text"]), case["width"]

    def block_text(case: Case) -> None:
        (span,) = line.spans
        answers(case, cells(Block.text(span.text, span.style, width=width).row(0)))

    def truncate_first(case: Case) -> None:
        answers(case, cells(line.truncate(width).to_block(width).row(0)))

    yield "Line.to_block", lambda case: answers(case, cells(line.to_block(width).row(0)))
    if len(line.spans) == 1 and case["text"][0]["style"] == case["pad"]:
        yield "Block.text", block_text
    if width is not None:
        yield "Line.truncate", truncate_first


def ellipsis_paths(case: Case) -> Iterator[tuple[str, Check]]:
    line, width = spans(case["text"]), case["width"]
    (span,) = line.spans

    def marked(make: Callable[[], Block]) -> Check:
        def check(case: Case) -> None:
            with use_icons(IconSet(ellipsis=case["marker"]["text"])):
                answers(case, cells(make().row(0)))

        return check

    ways = {
        "Block.text": lambda: Block.text(span.text, width=width, wrap=Wrap.ELLIPSIS),
        "Line.wrap": lambda: line.wrap(width, wrap=Wrap.ELLIPSIS),
        "fit_to_width": lambda: fit_to_width(Block.text(span.text), width),
    }
    for name, make in ways.items():
        yield name, marked(make)


# --- Paint -------------------------------------------------------------------


def paint_paths(case: Case) -> Iterator[tuple[str, Check]]:
    lines = [spans(runs) for runs in case["block"]]
    y, x = case["at"]
    rows = [line.to_block(None).row(0) for line in lines]
    block = Block(rows, len(rows[0]))

    def painted(paint: Callable[[Buffer], None]) -> Check:
        def check(case: Case) -> None:
            buffer = buffer_of(case["before"])
            paint(buffer)
            answers(case, read(buffer))

        return check

    def line_paint(buffer: Buffer) -> None:
        for i, line in enumerate(lines):
            line.paint(buffer.region(0, 0, buffer.width, buffer.height), x, y + i)

    def put_text(buffer: Buffer) -> None:
        for i, line in enumerate(lines):
            buffer.put_text(x, y + i, line.spans[0].text, line.spans[0].style)

    def on_screen(case: Case) -> None:
        old = buffer_of(case["before"])
        new = old.clone()
        block.paint(new, x, y)
        terminal = Terminal(case["before"])
        replay(terminal, old, new)
        answers(case, terminal.rows)

    def first_frame(case: Case) -> None:
        new = buffer_of(case["before"])
        block.paint(new, x, y)
        blank = Buffer(new.width, new.height)
        terminal = Terminal(read(blank))
        replay(terminal, blank, new)
        answers(case, terminal.rows)

    yield "Block.paint", painted(lambda buffer: block.paint(buffer, x, y))
    yield (
        "Block.paint on a view",
        painted(lambda buffer: block.paint(buffer.region(0, 0, buffer.width, buffer.height), x, y)),
    )
    yield "Line.paint", painted(line_paint)
    yield "Block.paint, then the diff", on_screen
    yield "Block.paint, in a first frame", first_frame
    if all(len(line.spans) == 1 for line in lines):
        yield "Buffer.put_text", painted(put_text)
    # `put` and `fill` place one cell, and say they ignore a place off the buffer.
    if x >= 0 and len(lines) == 1 and len(lines[0].spans) == 1 and len(lines[0].spans[0].text) == 1:
        char, style = lines[0].spans[0].text, lines[0].spans[0].style
        yield "Buffer.put", painted(lambda buffer: buffer.put(x, y, char, style))
        if display_width(char) == 1:
            yield "Buffer.fill", painted(lambda buffer: buffer.fill(x, y, 1, 1, char, style))


# --- Diff and the terminal ---------------------------------------------------


def diff_paths(case: Case) -> Iterator[tuple[str, Check]]:
    def check(case: Case) -> None:
        terminal = Terminal(case["before"])
        output = replay(terminal, buffer_of(case["before"]), buffer_of(case["after"]))
        assert terminal.rows == case["after"]
        may_touch = {(y, x) for y, x in case["expect"]["touches"]}
        assert terminal.touched <= may_touch
        assert may_touch or output == ""

    yield "Buffer.diff and Writer", check


def terminal_paths(case: Case) -> Iterator[tuple[str, Check]]:
    def check(case: Case) -> None:
        terminal = Terminal(case["before"])
        for write in case["writes"]:
            y, x = write["at"]
            terminal.write(y, x, write["cells"])
        assert terminal.rows == case["expect"]

    yield "this file's terminal", check


# --- Running them ------------------------------------------------------------

KINDS = {
    "text": text_paths,
    "ellipsis": ellipsis_paths,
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

FAILING = {
    f"{case}: {way}": why
    for why, cases in EXPECTED_FAILURES.items()
    for case, ways in cases.items()
    for way in ways
}


def param(name: str) -> object:
    marks = []
    if name in FAILING:
        marks = [pytest.mark.xfail(reason=FAILING[name], raises=AssertionError, strict=True)]
    return pytest.param(*RUNS[name], id=name, marks=marks)


@pytest.mark.parametrize(("case", "check"), [param(name) for name in RUNS])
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


def test_expected_failures_name_runs_that_exist() -> None:
    assert not FAILING.keys() - RUNS.keys()
