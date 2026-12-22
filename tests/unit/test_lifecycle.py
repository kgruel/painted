"""A ``Surface`` runs ``on_start`` and ``on_stop`` once each, however it ends."""

from __future__ import annotations

import asyncio

import pytest

from painted.tui import Surface

from tests.cli_run import press, run

ENDINGS = ["quit in on_start", "quit in update", "a key", "on_start", "update", "render", "on_key"]


@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize("hooked", [True, False])
def test_the_hooks_run_once_around_the_loop(ending, hooked):
    order = []

    def at(step):
        order.append(step)
        if ending == f"quit in {step}":
            app.quit()
        if ending == step:
            raise RuntimeError(step)

    class App(Surface):
        def update(self):
            at("update")

        def render(self):
            press("x") if "render" not in order else None
            at("render")

        def on_key(self, key):
            at("on_key")
            self.quit()

    async def on_start():
        at("on_start")

    async def on_stop():
        at("on_stop")

    if not hooked and "on_start" in ending:
        return
    app = None

    def main(argv):
        nonlocal app
        app = App(fps_cap=1000, **({"on_start": on_start, "on_stop": on_stop} if hooked else {}))
        asyncio.run(app.run())
        return 0

    try:
        run([], main=main, stdin="terminal", stdout="terminal")
    except RuntimeError as exc:
        assert str(exc) == ending
    else:
        assert "quit" in ending or ending == "a key"
    if hooked:
        assert order[0] == "on_start" and order[-1] == "on_stop"
    assert [order.count("on_start"), order.count("on_stop")] == [hooked, hooked]
