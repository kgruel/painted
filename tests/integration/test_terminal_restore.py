"""The terminal is given back however a program ends, on real pseudo-terminals.

The order is modelled in ``specs/terminal.spock``, and each ``bug_`` model there has a test
in the first part of this file.
"""

from __future__ import annotations

import io
import signal
import textwrap

import pytest

from painted import InPlaceRenderer, _terminal

from tests.pty_job import Job, modes_left

_SURFACE = """
import asyncio, signal, sys, time
from painted import Block, Style
from painted.core.writer import Writer
from painted.tui import Surface

class App(Surface):
    pressed = "none"

    def render(self):
        text = f"READY-{self._buf.width}x{self._buf.height}-pressed={self.pressed}"
        Block.text(text, Style()).paint(self._buf, 0, 0)

    def on_key(self, key):
        if key == "q":
            self.quit()
        self.pressed = key
"""
_RUN = """
asyncio.run(App(enable_mouse=True).run())
print("FINISHED")
"""
SURFACE = _SURFACE + _RUN

IN_PLACE = """
import itertools, time
from painted import Block, InPlaceRenderer, Style

with InPlaceRenderer() as renderer:
    for i in itertools.count():
        renderer.render(Block.text(f"READY-{i}", Style()))
        time.sleep(0.01)
"""

KEYBOARD = """
import os, tty
real_setcbreak = tty.setcbreak
def setcbreak(fd):
    real_setcbreak(fd)
    os.write(1, b"READY")
tty.setcbreak = setcbreak

from painted.tui import KeyboardInput

with KeyboardInput() as keyboard:
    while (key := keyboard.read_key()) != "q":
        print(f"pressed={key}", flush=True)
"""

PROMPT = """
import sys
from painted import Block, Style
from painted.cli import Input, run_cli

sys.exit(run_cli(
    [],
    renderer=lambda data, fidelity, width: Block.text(f"answered={data}", Style()),
    fetch=lambda ctx: ctx.ask("name"),
    prompts=[Input("name", "READY?")],
))
"""

PROGRAMS = {"surface": SURFACE, "in-place": IN_PLACE, "keyboard": KEYBOARD, "prompt": PROMPT}
KILLS = [signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT]


def _given_back(notice: dict) -> bool:
    return notice["settings_kept"] and not notice["modes_left"]


# --- One per bug_ model -------------------------------------------------------------


@pytest.mark.parametrize("signum", KILLS, ids=lambda s: s.name)
@pytest.mark.parametrize("program", PROGRAMS)
def test_kill_leaves_the_terminal_as_found(program: str, signum: signal.Signals) -> None:
    with Job(PROGRAMS[program]) as job:
        job.wait_for("READY")
        job.kill(signum)
        end = job.notice()
    assert _given_back(end), end
    assert end["killed"] == signum


_AT_STEP = {
    "layout": "def layout(self, w, h): stop_here()",
    "update": "def update(self): stop_here()",
    "teardown": """
    def __init__(self, **kwargs):
        async def stop(): stop_here()
        super().__init__(on_stop=stop, **kwargs)
    def update(self): self.quit()
""",
}


@pytest.mark.parametrize("step", _AT_STEP)
def test_kill_leaves_the_terminal_as_found_at_any_step(step: str) -> None:
    source = f"""{SURFACE.replace(_RUN, "")}
def stop_here():
    print("HERE", flush=True)
    while True:
        time.sleep(0.01)

class Stopping(App):
    {_AT_STEP[step]}

asyncio.run(Stopping(enable_mouse=True).run())
"""
    with Job(source) as job:
        job.wait_for("HERE")
        job.kill(signal.SIGTERM)
        end = job.notice()
    assert _given_back(end), end
    assert end["killed"] == signal.SIGTERM


FINISH = {"surface": "q", "in-place": "", "keyboard": "q", "prompt": "k\r"}


@pytest.mark.parametrize("ending", ["finished", "interrupted"])
@pytest.mark.parametrize("program", PROGRAMS)
def test_the_terminal_is_back_as_soon_as_the_call_returns(program: str, ending: str) -> None:
    """While the program goes on, so not thanks to the hook that runs as it exits."""
    source = PROGRAMS[program]
    if program == "in-place" and ending == "finished":
        source = source.replace("itertools.count()", "range(3)")
    source = f"""
try:
{textwrap.indent(source, "    ")}
except BaseException:
    pass
import signal, time
assert signal.getsignal(signal.SIGWINCH) == signal.SIG_DFL
print("AFTER", flush=True)
while True:
    time.sleep(0.01)
"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press(FINISH[program] if ending == "finished" else "\x03")
        job.wait_for("AFTER")
        assert _given_back(job.left_now()), job.left_now()


def test_a_frame_that_ctrl_c_cut_short_is_ended() -> None:
    """The terminal drops what it hasn't shown yet, here the end of a frame."""
    source = """
from painted import InPlaceRenderer

with InPlaceRenderer():
    print("\\x1b[?2026h\\x1b[31mCUT", flush=True)
    raise KeyboardInterrupt
"""
    with Job(source) as job:
        end = job.notice()
        output = job.output
    assert _given_back(end), end
    assert "\x1b[0m" in output[output.index("CUT") :]


_CUT = """
import sys
class Cut:
    def __init__(self, stream, after):
        self.stream, self.after = stream, after
    def __getattr__(self, name):
        return getattr(self.stream, name)
    def write(self, text):
        at = text.find(self.after)
        if at < 0:
            return self.stream.write(text)
        self.stream.write(text[: at + len(self.after)])
        self.stream.flush()
        self.after = "never again"
        raise KeyboardInterrupt
"""


def test_ctrl_c_inside_a_frame_with_a_flag_leaves_the_terminal_wrapping() -> None:
    source = f"""{_SURFACE}{_CUT}
class Flag(App):
    def render(self):
        Block.text("\U0001f1fa\U0001f1f8", Style()).paint(self._buf, 0, 0)

sys.stdout = Cut(sys.stdout, "\\x1b[?7l")
asyncio.run(Flag().run())
"""
    with Job(source) as job:
        end = job.notice()
        output = job.output
    assert "\x1b[?7l" in output and _given_back(end), end


def test_ctrl_c_inside_a_link_closes_it() -> None:
    source = f"""{_CUT}
from painted import Block, InPlaceRenderer, RefScheme, use_refs
sys.stdout = Cut(sys.stdout, "CUT")
with use_refs(RefScheme("doc", lambda name: "https://x/" + name)), InPlaceRenderer() as live:
    live.render(Block.text("CUT HERE", ref="doc:a"))
"""
    with Job(source) as job:
        end = job.notice()
        output = job.output
    assert "https://x/a" in output and _given_back(end), end
    assert "\x1b]8;;\x1b\\" in output[output.index("CUT") :]


def test_a_terminal_that_is_gone_is_let_go_of() -> None:
    """Its restore fails for good, so the signals are the program's again."""

    class Gone(io.StringIO):
        def write(self, text: str) -> int:
            if "?25h" in text:
                raise OSError("gone")
            return super().write(text)

    before = signal.getsignal(signal.SIGTERM)
    with pytest.raises(OSError, match="gone"), InPlaceRenderer(Gone()):
        assert _terminal._held
    assert not _terminal._held and signal.getsignal(signal.SIGTERM) == before


def test_failing_teardown_does_not_skip_the_restore() -> None:
    source = f"""{_SURFACE}
async def broken():
    raise RuntimeError("teardown broke")

asyncio.run(App(enable_mouse=True, on_stop=broken).run())
"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press("q")
        end = job.notice()
        output = job.output
    assert _given_back(end), end
    assert end["exited"] == 1
    assert output.index("teardown broke") > output.rindex("\x1b[?1049l")


# The signal lands as the first call to owner.name returns.
_SIGNAL_AFTER = """
import signal
def signal_after(owner, name, signum, times=1):
    real = getattr(owner, name)
    def wrapped(*args, **kwargs):
        setattr(owner, name, real)
        real(*args, **kwargs)
        for _ in range(times):
            signal.raise_signal(signum)
    setattr(owner, name, wrapped)
"""


@pytest.mark.parametrize("program", ["keyboard", "prompt"])
def test_ctrl_c_as_raw_input_is_set_still_gives_it_back(program: str) -> None:
    source = f'{_SIGNAL_AFTER}\nimport tty\nsignal_after(tty, "setcbreak", signal.SIGINT)\n{PROGRAMS[program]}'
    with Job(source) as job:
        end = job.notice()
    assert _given_back(end), end
    assert end.get("exited") != 0


@pytest.mark.parametrize("program", ["in-place", "prompt"])
def test_ctrl_c_as_the_cursor_is_hidden_still_gives_it_back(program: str) -> None:
    source = f"""{_SIGNAL_AFTER}
from painted.core.writer import Writer
signal_after(Writer, "hide_cursor", signal.SIGINT)
{PROGRAMS[program]}"""
    with Job(source) as job:
        end = job.notice()
    assert _given_back(end), end
    assert end.get("exited") != 0


def test_interrupted_restore_is_finished_at_exit() -> None:
    # Twice: asyncio takes the first as a request to cancel.
    source = f"""{_SIGNAL_AFTER}{_SURFACE}
signal_after(Writer, "disable_mouse", signal.SIGINT, times=2)
{_RUN}"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press("q")
        end = job.notice()
    assert _given_back(end), end


def test_ctrl_z_during_the_restore_does_not_undo_it() -> None:
    source = f"""{_SIGNAL_AFTER}{_SURFACE}
signal_after(Writer, "disable_mouse", signal.SIGTSTP)
{_RUN}"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press("q")
        assert _given_back(job.notice())
        job.shell("fg")
        end = job.notice()
    assert _given_back(end), end
    assert end["exited"] == 0


@pytest.mark.parametrize("program", PROGRAMS)
def test_ctrl_z_gives_the_shell_the_terminal_as_found(program: str) -> None:
    with Job(PROGRAMS[program]) as job:
        job.wait_for("READY")
        job.press("\x1a")
        stop = job.notice()
        assert _given_back(stop), stop
        assert stop["stopped"] == signal.SIGTSTP
        # `kill %1` on a stopped job: it wakes only to die, and must not wait for the terminal.
        job.kill(signal.SIGTERM)
        job.shell("bg")
        end = job.notice()
        assert _given_back(end), end
        assert end["killed"] == signal.SIGTERM


@pytest.mark.parametrize(
    ("program", "modes", "quit_keys", "last"),
    [
        ("surface", {"?25l", "?1002h", "?1006h", "?1049h"}, "q", "FINISHED"),
        ("keyboard", set(), "q", "pressed=k"),
        ("prompt", {"?25l"}, "\r", "answered=k"),
    ],
)
def test_fg_takes_the_modes_again(program: str, modes: set[str], quit_keys: str, last: str) -> None:
    """The key is pressed without Enter, so it arrives only if input is raw again."""
    with Job(PROGRAMS[program]) as job:
        job.wait_for("READY")
        for _ in range(2):  # twice: the handler has to be there the second time too
            job.press("\x1a")
            assert "stopped" in job.notice()
            stopped_at = job.mark
            job.shell("fg")
            if program == "keyboard":  # which draws no frame
                job.wait_for("READY", after=stopped_at)
            else:
                job.wait_for_frame("READY", after=stopped_at)
        assert modes_left(job.output) == modes
        job.press("k")
        job.wait_for("k", after=stopped_at)
        job.press(quit_keys)
        end = job.notice()
        job.wait_for(last)
    assert _given_back(end), end
    assert end["exited"] == 0


def test_fg_redraws_an_in_place_frame_below_the_shells_text() -> None:
    source = IN_PLACE.replace("time.sleep(0.01)", "while True: time.sleep(0.01)")
    with Job(source) as job:
        job.wait_for("READY-0")
        job.press("\x1a")
        job.notice()
        stopped_at = job.mark
        job.shell("fg")
        job.wait_for("READY-0", after=stopped_at)
        assert "\x1b[1A" not in job.output[stopped_at:]


def test_bg_leaves_the_shells_terminal_alone() -> None:
    """A full-screen job can't run in the background: the system stops it before it draws."""
    with Job(SURFACE) as job:
        job.wait_for("READY")
        job.press("\x1a")
        job.notice()
        job.shell("bg")
        again = job.notice()
        assert again["stopped"] == signal.SIGTTOU
        assert _given_back(again), again
        stopped_at = job.mark
        job.shell("fg")
        job.wait_for("\x1b[?1049h", after=stopped_at)
        job.press("q")
        end = job.notice()
    assert _given_back(end), end
    assert end["exited"] == 0


def test_kill_ends_a_job_that_waits_in_the_background_for_the_terminal() -> None:
    with Job(SURFACE) as job:
        job.wait_for("READY")
        job.press("\x1a")
        job.notice()
        job.shell("bg")
        assert job.notice()["stopped"] == signal.SIGTTOU
        job.kill(signal.SIGTERM)
        job.shell("bg")
        end = job.notice()
    assert _given_back(end), end
    assert end["killed"] == signal.SIGTERM


def test_bg_leaves_the_shells_cursor_alone() -> None:
    with Job(IN_PLACE) as job:
        job.wait_for("READY")
        job.press("\x1a")
        job.notice()
        stopped_at = job.mark
        job.shell("bg")
        job.wait_for("READY", after=stopped_at)
        assert "?25l" not in modes_left(job.output)


# --- The app's own handlers ---------------------------------------------------------


def test_the_apps_own_handlers_run_and_are_put_back() -> None:
    source = f"""{_SURFACE}
app = App(enable_mouse=True)
seen = []
def mine(signum, frame):
    seen.append(signal.Signals(signum).name)
    app.pressed = "+".join(seen)
    app.mark_dirty()
    if signum == signal.SIGTERM:
        app.quit()
for signum in (signal.SIGTERM, signal.SIGWINCH):
    signal.signal(signum, mine)
asyncio.run(app.run())
for signum in (signal.SIGTERM, signal.SIGWINCH):
    assert signal.getsignal(signum) is mine
for signum in (signal.SIGHUP, signal.SIGQUIT, signal.SIGTSTP):
    assert signal.getsignal(signum) == signal.SIG_DFL
print("CHECKED")
"""
    with Job(source) as job:
        job.wait_for("READY")
        job.resize(70, 20)
        job.wait_for("READY-70x20-pressed=SIGWINCH")
        job.kill(signal.SIGTERM)
        end = job.notice()
        output = job.output
    assert _given_back(end), end
    assert end["exited"] == 0
    assert "CHECKED" in output


def test_a_handler_the_app_installs_while_running_stays() -> None:
    source = f"""{_SURFACE}
def mine(signum, frame): pass
async def start():
    signal.signal(signal.SIGTERM, mine)
asyncio.run(App(on_start=start).run())
assert signal.getsignal(signal.SIGTERM) is mine
print("CHECKED")
"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press("q")
        end = job.notice()
        output = job.output
    assert end["exited"] == 0, output
    assert "CHECKED" in output


def test_off_the_main_thread_no_signal_is_touched() -> None:
    source = f"""{_SURFACE}
import threading
before = {{s: signal.getsignal(s) for s in signal.valid_signals()}}
during = {{}}
class Threaded(App):
    def render(self):
        super().render()
        during.update({{s: signal.getsignal(s) for s in signal.valid_signals()}})
thread = threading.Thread(target=lambda: asyncio.run(Threaded(enable_mouse=True).run()))
thread.start(); thread.join()
assert before == during == {{s: signal.getsignal(s) for s in signal.valid_signals()}}
print("CHECKED")
"""
    with Job(source) as job:
        job.wait_for("READY")
        job.press("q")
        end = job.notice()
        output = job.output
    assert _given_back(end), end
    assert "CHECKED" in output


@pytest.mark.parametrize("ending", ["signal.pause()", "sys.exit()"])
def test_a_forked_child_leaves_its_parents_terminal_alone(ending: str) -> None:
    source = f"""
import os, signal, sys, time
from painted import InPlaceRenderer

with InPlaceRenderer():
    child = os.fork()
    if child == 0:
        {ending}
    if "{ending}" == "signal.pause()":
        os.kill(child, signal.SIGTERM)
    os.waitpid(child, 0)
    print("CHILD ENDED", flush=True)
    while True:
        time.sleep(0.01)
"""
    with Job(source) as job:
        job.wait_for("CHILD ENDED")
        assert modes_left(job.output) == {"?25l"}
        job.press("\x03")
        assert _given_back(job.notice())


# --- An error, a closed terminal, a terminal that isn't reading ---------------------


def test_an_error_while_resizing_is_raised() -> None:
    source = SURFACE.replace(
        "    def on_key",
        """    def layout(self, width, height):
        if width != 80:
            raise RuntimeError("layout broke")

    def on_key""",
    )
    with Job(source) as job:
        job.wait_for("READY")
        job.resize(60, 24)
        end = job.notice()
        output = job.output
    assert _given_back(end), end
    assert end["exited"] == 1
    assert output.index("layout broke") > output.rindex("\x1b[?1049l")


def test_an_app_ends_when_its_terminal_closes_and_hangup_is_ignored() -> None:
    with Job(SURFACE, ignore=(signal.SIGHUP,)) as job:
        job.wait_for("READY")
        job.close_terminal()
        assert "exited" in job.notice(on_screen=False)


def test_a_kill_inside_a_write_still_restores() -> None:
    """A buffered stream refuses to be written to from a handler that interrupted it."""
    source = f"""
import io, signal, sys

class Terminal(io.FileIO):
    def write(self, data):
        if b"READY" in bytes(data):
            signal.raise_signal(signal.SIGTERM)
        return super().write(data)

terminal = io.BufferedWriter(Terminal(1, "w", closefd=False))
sys.stdout = io.TextIOWrapper(terminal, encoding="utf-8")
{IN_PLACE}"""
    with Job(source) as job:
        end = job.notice()
    assert _given_back(end), end
    assert end["killed"] == signal.SIGTERM


def test_kill_works_while_output_is_paused() -> None:
    """After Ctrl-S the terminal takes nothing, so the restore can't be written."""
    with Job(IN_PLACE) as job:
        job.wait_for("READY")
        job.press("\x13")
        job.kill(signal.SIGTERM)
        assert job.notice(on_screen=False)["killed"] == signal.SIGTERM
