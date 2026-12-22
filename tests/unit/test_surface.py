"""What a Surface tells the app that hosts it, and that it gives the terminal back."""

import pytest

from painted.tui import Layer, Pop, Quit, Stay, Surface


def test_what_is_emitted_reaches_the_callback_if_there_is_one():
    heard = []
    Surface(on_emit=lambda kind, data: heard.append((kind, data))).emit("app.saved", item="foo")
    Surface().emit("app.saved", item="foo")
    assert heard == [("app.saved", {"item": "foo"})]


@pytest.mark.parametrize(
    ("answer", "result", "emitted"),
    [
        (Stay(), (False, None), {"action": "stay"}),
        (Quit(), (True, None), {"action": "quit"}),
        (Pop(result="yes"), (False, "yes"), {"action": "pop", "result": "yes"}),
        (Pop(result=None), (False, None), {"action": "stay"}),
    ],
)
def test_handling_a_key_tells_what_the_top_layer_answered(answer, result, emitted):
    def layer(answer):
        return Layer("any", None, lambda key, own, app: (own, app, answer), lambda *_: None)

    heard = []
    surface = Surface(on_emit=lambda kind, data: heard.append((kind, data)))
    layers = (layer(Stay()), layer(answer))
    left, *got = surface.handle_key("j", layers, lambda app: app, lambda app, layers: layers)
    assert tuple(got) == result
    assert left == (layers[:1] if isinstance(answer, Pop) else layers)
    assert heard == [("ui.action", emitted)]


class TestRunSetupFailureRestoresTerminal:
    """Surface.run must restore the terminal even when setup fails.

    Regression: enter_alt_screen/hide_cursor ran before the try/finally,
    so a failure in sizing or user layout() wedged the terminal.
    """

    class _FailingSizeWriter:
        def __init__(self):
            self.calls = []

        def enter_alt_screen(self):
            self.calls.append("enter_alt_screen")

        def exit_alt_screen(self):
            self.calls.append("exit_alt_screen")

        def hide_cursor(self):
            self.calls.append("hide_cursor")

        def show_cursor(self):
            self.calls.append("show_cursor")

        def enable_mouse(self, *, all_motion=False):
            self.calls.append("enable_mouse")

        def disable_mouse(self):
            self.calls.append("disable_mouse")

        def size(self):
            raise OSError("not a tty")

    def test_setup_failure_exits_alt_screen(self):
        import asyncio

        import pytest

        surface = Surface()
        writer = self._FailingSizeWriter()
        surface._writer = writer

        with pytest.raises(OSError):
            asyncio.run(surface.run())

        assert "exit_alt_screen" in writer.calls
        assert "show_cursor" in writer.calls
        # Restore runs after the failed setup, not before
        assert writer.calls.index("exit_alt_screen") > writer.calls.index("enter_alt_screen")
