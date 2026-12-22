"""What a Writer finds out about its terminal, and the modes it switches on and off."""

from __future__ import annotations

import io

import pytest

from painted import Block, ColorDepth, Style, Writer, print_block
from tests.vt import Terminal


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.mark.parametrize(
    ("term", "colorterm", "depth"),
    [
        ("xterm-256color", "truecolor", ColorDepth.TRUECOLOR),
        ("xterm", "24bit", ColorDepth.TRUECOLOR),
        ("xterm-256color", "", ColorDepth.EIGHT_BIT),
        ("xterm", "", ColorDepth.BASIC),
        ("", "", ColorDepth.BASIC),
    ],
)
def test_the_environment_says_how_many_colors_a_terminal_has(
    monkeypatch: pytest.MonkeyPatch, term: str, colorterm: str, depth: ColorDepth
) -> None:
    monkeypatch.setenv("TERM", term)
    monkeypatch.setenv("COLORTERM", colorterm)
    assert Writer(Tty()).detect_color_depth() == depth
    assert Writer(io.StringIO()).detect_color_depth() == ColorDepth.NONE
    assert Writer(io.StringIO(), color_depth=depth).detect_color_depth() == depth


def test_the_size_is_columns_then_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLUMNS", "91")
    monkeypatch.setenv("LINES", "17")
    assert Writer(io.StringIO()).size() == (91, 17)


@pytest.mark.parametrize(
    ("on", "off", "modes"),
    [
        (Writer.enter_alt_screen, Writer.exit_alt_screen, {"25", "7", "1049"}),
        (Writer.hide_cursor, Writer.show_cursor, {"7"}),
        (Writer.enable_mouse, Writer.disable_mouse, {"25", "7", "1002", "1006"}),
        (
            lambda writer: writer.enable_mouse(all_motion=True),
            Writer.disable_mouse,
            {"25", "7", "1003", "1006"},
        ),
    ],
)
def test_what_is_switched_on_is_switched_off(on, off, modes: set[str]) -> None:
    terminal = Terminal(1, 1)
    before = set(terminal.modes)
    on(Writer(terminal))
    assert terminal.modes == modes
    off(Writer(terminal))
    assert terminal.modes == before


def test_clear_screen_leaves_a_blank_screen() -> None:
    terminal = Terminal(2, 2)
    terminal.write("ab\ncd")
    Writer(terminal).clear_screen()
    assert terminal.screen == ["", ""]


def test_only_a_terminal_is_sent_escapes_unless_told_otherwise() -> None:
    class Bare:
        """Has no isatty()."""

        def __init__(self) -> None:
            self.text = ""

        def write(self, text: str) -> None:
            self.text += text

        def flush(self) -> None: ...

    def printed(stream, **kwargs) -> str:
        print_block(Block.text("hi", Style(bold=True)), stream, **kwargs)
        return stream.text if isinstance(stream, Bare) else stream.getvalue()

    styled = "\x1b[0m\x1b[1mhi\x1b[0m\n"
    assert printed(io.StringIO()) == printed(Bare()) == printed(Tty(), use_ansi=False) == "hi\n"
    assert printed(Tty()) == printed(io.StringIO(), use_ansi=True) == styled
