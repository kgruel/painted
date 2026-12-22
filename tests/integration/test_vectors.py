"""The floor's promises, as cases worked out by the Lean model in ``model/``.

``vectors/README.md`` says what each case means. Every case runs through each public
way of doing what it describes, so two ways that disagree can't both pass.
"""

from __future__ import annotations

import io
import json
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
from tests.vt import Look, Row, Shown, Terminal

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
        "regions: a region: it ends inside a wide character, and cuts another there": [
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
        "regions: a region: it starts inside a wide character": [
            "Block.paint on a view",
            "Line.paint",
            "Block.paint, then the diff",
            "Block.paint, in a first frame",
            "BufferView.put_text",
            "BufferView.put",
            "BufferView.fill",
        ],
    },
    "puts down the left half of a wide character without the right": {
        "paint: a wide character over halves of two others": ["Buffer.put"],
        "paint: a wide character cut by the right edge": ["Buffer.put"],
        "paint: a cut half keeps the style it was painted in": ["Buffer.put"],
        "regions: a region: it ends inside a wide character, and cuts another there": [
            "BufferView.put"
        ],
    },
    "skips a control character, so what was under it shows through": {
        "paint: a tab covers what was under it": ["Line.paint", "Buffer.put_text"],
        "paint: a tab between two styles": ["Line.paint"],
        "paint: a carriage return covers what was under it": ["Line.paint", "Buffer.put_text"],
    },
    "word wrap drops the spaces that start a text, though no row ends there": {
        "wrap: words: spaces that start the text are kept": ["Line.wrap", "Block.text"],
    },
}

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
    for run in runs:
        measured = [display_width(ch) for ch in run["text"]]
        assert measured == run["widths"], "wcwidth's tables no longer agree with this case"
    spans = [Span(run["text"], STYLES[run["style"]], REFS.get(run["style"])) for run in runs]
    return Line(tuple(spans), STYLES[style])


def cells(row: list[tuple[Cell, str | None]]) -> list[list[str]]:
    """A row as vectors write it. painted stores a right half as a space in the
    same style, so that is what one looks like; a half without it reads as alone."""
    out: list[list[str]] = []
    for cell, ref in row:
        style = STYLE_NAMES[cell.style, ref]
        after_left = bool(out) and out[-1][0] != "" and display_width(out[-1][0]) == 2
        is_right = after_left and cell.char == " " and style == out[-1][1]
        out.append(["" if is_right else cell.char, style])
    return out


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
    if read(buffer) != rows:  # Not an assertion: no expected failure may cover it.
        raise RuntimeError(f"could not build the buffer {rows}")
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
    """An open question takes either answer, but nothing else."""
    if "answers" in case:
        assert got in [form(answer) for answer in case["answers"].values()]
    else:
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
        yield "Line.truncate", only_row(case, lambda: line.truncate(width).to_block(width))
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
    # `put` and `fill` place one cell, and say they ignore a place off the buffer.
    if x >= 0 and len(lines) == 1 and len(lines[0].spans) == 1 and len(lines[0].spans[0].text) == 1:
        char, style = lines[0].spans[0].text, lines[0].style.merge(lines[0].spans[0].style)
        yield f"{on}.put", painted(lambda buffer: target(buffer).put(x, y, char, style))
        if display_width(char) == 1:
            yield (
                f"{on}.fill",
                painted(lambda buffer: target(buffer).fill(x, y, 1, 1, char, style)),
            )


# --- Diff and the terminal ---------------------------------------------------


def diff_paths(case: Case) -> Iterator[tuple[str, Check]]:
    def check(case: Case) -> None:
        terminal = terminal_showing(case["before"])
        output = replay(terminal, buffer_of(case["before"]), buffer_of(case["after"]))
        assert terminal.grid == shown(case["after"])
        may_touch = {(y, x) for y, x in case["expect"]["touches"]}
        assert terminal.touched <= may_touch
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
