"""TestSurface: what an app's test may rely on."""

from __future__ import annotations

from typing import Any

import pytest

from painted import Cell, Style
from painted.core import CellWrite
from painted.tui import MouseAction, MouseButton, MouseEvent, Surface, TestSurface
from tests.vt import Look, Terminal

RED = Style(fg="red")


class App(Surface):
    """Shows the last key, or where the last click was."""

    shows = "-"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.sizes: list[tuple[int, int]] = []

    def layout(self, width: int, height: int) -> None:
        self.sizes.append((width, height))

    def render(self) -> None:
        self._buf.put_text(0, 0, self.shows, RED)

    def on_key(self, key: str) -> None:
        self.shows = key
        if key == "q":
            self.quit()

    def on_mouse(self, event: MouseEvent) -> None:
        self.shows = str(event.x)


def test_each_input_gives_a_frame_until_the_app_quits() -> None:
    heard: list[tuple[str, dict[str, Any]]] = []
    click = MouseEvent(MouseAction.PRESS, MouseButton.LEFT, x=2, y=1)
    app = App(on_emit=lambda kind, data: heard.append((kind, data)))
    harness = TestSurface(app, width=2, height=2, input_queue=["x", "x", click, "q", "never"])
    frames = harness.run_to_completion()

    assert [frame.lines for frame in frames] == [[f"{char} ", "  "] for char in "-xx2q"]
    assert frames[0].text == "- \n  "
    written = [[(write.x, write.y, write.cell.char) for write in f.writes] for f in frames]
    assert written == [[(0, 0, "-")], [(0, 0, "x")], [], [(0, 0, "2")], [(0, 0, "q")]]
    assert frames[1].writes == (CellWrite(0, 0, Cell("x", RED)),)

    keys = [("ui.key", {"key": key}) for key in "xxq"]
    mouse = {"action": "PRESS", "button": "LEFT", "x": 2, "y": 1}
    mouse |= {"shift": False, "meta": False, "ctrl": False}
    assert harness.emissions == heard == [*keys[:2], ("ui.mouse", mouse), keys[2]]


def test_after_several_resizes_the_app_is_drawn_once_at_the_last_size() -> None:
    app, terminal = App(), Terminal(4, 2)
    harness = TestSurface(app, width=4, height=2, stream=terminal, write_ansi=True)
    harness.run_to_completion()
    assert "\x1b[2J" not in terminal.getvalue()

    for size in [(9, 9), (3, 1)]:
        terminal.resize(*size)
        harness.resize(*size)
    (frame,) = harness.run_to_completion()
    assert app.sizes == [(4, 2), (9, 9), (3, 1)]
    assert harness.emissions[-1] == ("ui.resize", {"width": 3, "height": 1})
    assert (harness.width, harness.height) == (frame.buffer.width, frame.buffer.height) == (3, 1)
    assert len(frame.lines) == 1 and terminal.screen == ["-"]
    assert terminal.getvalue().count("\x1b[2J") == 1


def test_a_frame_does_not_depend_on_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    terminal = Terminal(1, 1)
    TestSurface(App(), width=1, height=1, stream=terminal, write_ansi=True).run_to_completion()
    assert terminal.grid[0][0].look == Look(fg=1)


def test_bytes_are_sent_and_writes_are_kept_only_if_asked() -> None:
    terminal = Terminal(1, 1)
    harness = TestSurface(App(), width=1, height=1, stream=terminal, capture_writes=False)
    (frame,) = harness.run_to_completion()
    assert frame.writes == () and terminal.getvalue() == "" and frame.lines == ["-"]
