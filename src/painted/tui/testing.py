"""Deterministic, non-TTY Surface test harness.

This module provides a small runner that exercises a Surface's render loop
without touching the real terminal (no alt screen, no cbreak/raw mode, no
signals). It is intended for pytest/CI usage.
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TextIO

from ..mouse import MouseEvent
from .surface import Surface
from ..core.buffer import Buffer, CellWrite
from ..core.writer import ColorDepth, RenderOp, Writer

InputItem = str | MouseEvent


def buffer_to_lines(buf: Buffer) -> list[str]:
    """Return the buffer as a list of text lines (characters only)."""
    width = buf.width
    cells = buf._cells
    out: list[str] = []
    append = out.append
    row_start = 0
    for _ in range(buf.height):
        row_end = row_start + width
        append("".join(cell.char for cell in cells[row_start:row_end]))
        row_start = row_end
    return out


@dataclass(frozen=True, slots=True)
class CapturedFrame:
    """A captured render result from a single flush."""

    buffer: Buffer
    writes: tuple[CellWrite, ...]
    _lines_cache: list[str] | None = field(default=None, init=False, repr=False)
    _text_cache: str | None = field(default=None, init=False, repr=False)

    @property
    def lines(self) -> list[str]:
        cached = self._lines_cache
        if cached is None:
            cached = buffer_to_lines(self.buffer)
            object.__setattr__(self, "_lines_cache", cached)
        return cached

    @property
    def text(self) -> str:
        cached = self._text_cache
        if cached is None:
            cached = "\n".join(self.lines)
            object.__setattr__(self, "_text_cache", cached)
        return cached


class _CapturingWriter(Writer):
    """Keeps the cells that are written, and passes the bytes on only when told to."""

    def __init__(self, stream: TextIO, *, color_depth: ColorDepth):
        # no_color=False keeps the harness hermetic: a Writer resolves NO_COLOR from the
        # environment, and the frames must be a function of the harness's inputs alone.
        super().__init__(stream, color_depth=color_depth, no_color=False)
        self.write_ansi = False
        self.cells: list[CellWrite] = []

    def write_ops(self, ops: list[RenderOp], *, clear_first: bool = False) -> None:
        self.cells += [op for op in ops if isinstance(op, CellWrite)]
        if self.write_ansi:
            super().write_ops(ops, clear_first=clear_first)


class TestSurface:
    """Deterministic Surface runner for tests.

    Example:
        app = MySurface()
        harness = TestSurface(app, width=20, height=5, input_queue=["j", "q"])
        frames = harness.run_to_completion()
        assert "hello" in frames[0].text
    """

    # Prevent pytest from trying to collect this as a test case when imported.
    __test__ = False

    def __init__(
        self,
        surface: Surface,
        *,
        width: int,
        height: int,
        color_depth: ColorDepth = ColorDepth.BASIC,
        input_queue: Iterable[InputItem] = (),
        stream: TextIO | None = None,
        write_ansi: bool = False,
        capture_writes: bool = True,
    ):
        self.surface = surface
        self.width = width
        self.height = height
        self.input_queue = list(input_queue)
        self.stream = stream if stream is not None else io.StringIO()
        self.write_ansi = write_ansi
        self.capture_writes = capture_writes
        self.emissions: list[tuple[str, dict]] = []

        original_emit = self.surface._on_emit

        def _capture_emit(kind: str, data: dict) -> None:
            self.emissions.append((kind, data))
            if original_emit is not None:
                original_emit(kind, data)

        self.surface._on_emit = _capture_emit

        # Ensure the Surface has deterministic dimensions and no TTY dependency.
        self._writer = _CapturingWriter(self.stream, color_depth=color_depth)
        self.surface._writer = self._writer
        self.surface._buf = Buffer(width, height)
        self.surface._prev = Buffer(width, height)
        self.surface.layout(width, height)

    def run_to_completion(self) -> list[CapturedFrame]:
        """Run initial render + each queued input, capturing frames after flushes."""
        self.surface._running = True
        self.surface._dirty = True

        frames: list[CapturedFrame] = []

        # Initial frame (matches production loop: update() then render if dirty).
        self.surface.update()
        self._render_and_capture(frames)

        for item in self.input_queue:
            if not self.surface._running:
                break

            if isinstance(item, MouseEvent):
                self.surface.on_mouse(item)
                self.surface.emit(
                    "ui.mouse",
                    action=item.action.name,
                    button=item.button.name,
                    x=item.x,
                    y=item.y,
                    shift=item.shift,
                    meta=item.meta,
                    ctrl=item.ctrl,
                )
            else:
                self.surface.on_key(item)
                self.surface.emit("ui.key", key=item)

            # Production loop always renders after any input.
            self.surface._dirty = True

            self.surface.update()
            self._render_and_capture(frames)

        return frames

    def resize(self, width: int, height: int) -> None:
        """Simulate a terminal resize (SIGWINCH) for the harness dimensions."""
        self.width = width
        self.height = height
        self.surface._resize(width, height)

    def _render_and_capture(self, frames: list[CapturedFrame]) -> None:
        if not self.surface._dirty:
            return
        self.surface._dirty = False

        # Mirrors the production loop's bracket (Surface.run()): render and
        # flush happen inside one _frame_scope(), so a StreamSurface under
        # test exercises its ref_schemes= bracket exactly as it would live.
        with self.surface._frame_scope():
            self.surface.render()

            buf = self.surface._buf
            if buf is None or self.surface._prev is None:
                return

            self._writer.write_ansi = self.write_ansi
            self._writer.cells.clear()
            self.surface._flush()

        kept = self._writer.cells if self.capture_writes or self.write_ansi else ()
        frames.append(CapturedFrame(buffer=buf.clone(), writes=tuple(kept)))
