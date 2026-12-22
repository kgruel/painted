"""A program run as the foreground job of a small shell, on a pseudo-terminal of its own.

``Job`` is the test's side: press keys, send signals, read what reached the screen. This
file run as a script is the shell: it starts the job, notices it stop or end, and takes
the terminal back or hands it over as ``fg`` and ``bg`` do. After each notice the shell
writes a marker to the terminal, so the test knows it has read everything before it.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import pty
import re
import resource
import select
import signal
import struct
import subprocess
import sys
import termios
import threading
from pathlib import Path

_LIMIT = 30  # seconds before a wait is a failure; no test passes by waiting

# Private modes, and which way each is in a terminal nobody has changed.
_MODES = {"7": "h", "25": "h", "1002": "l", "1003": "l", "1006": "l", "1049": "l", "2026": "l"}
_MODE_CHANGE = re.compile(r"\x1b\[\?(\d+)([hl])")


def modes_left(output: str) -> set[str]:
    """The modes that ``output`` leaves other than it found them, such as ``?25l``."""
    last = dict(_MODE_CHANGE.findall(output))
    return {f"?{mode}{way}" for mode, way in last.items() if way != _MODES[mode]}


class Job:
    """``with Job(source, *argv) as job``: python running ``source`` on a new terminal."""

    def __init__(
        self,
        source: str,
        *argv: str,
        stdin: str | None = None,
        ignore: tuple[signal.Signals, ...] = (),
    ) -> None:
        self._parent, child = pty.openpty()
        self._found = termios.tcgetattr(child)
        self.resize(80, 24)
        spec = json.dumps(
            {
                "argv": [sys.executable, "-c", source, *argv],
                "stdin": stdin,
                "ignore": [int(s) for s in ignore],
            }
        )
        self._shell = subprocess.Popen(
            [sys.executable, str(Path(__file__)), os.ttyname(child), spec],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        self._child = child
        self._closing, self._close = os.pipe()
        self._output = bytearray()
        self._arrived = threading.Condition()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        self._notices = 0
        self._ended = False
        self.pid = int(self._notice()["pid"])

    def __enter__(self) -> Job:
        return self

    def __exit__(self, *exc: object) -> None:
        if not self._ended:
            with contextlib.suppress(ProcessLookupError):
                self.kill(signal.SIGKILL)
        self._shell.kill()
        self._shell.communicate()
        self.close_terminal()

    def _read(self) -> None:
        while True:
            ready, _, _ = select.select([self._parent, self._closing], [], [])
            try:
                chunk = b"" if self._closing in ready else os.read(self._parent, 65536)
            except OSError:
                chunk = b""
            with self._arrived:
                self._output += chunk
                self._arrived.notify_all()
            if not chunk:
                return

    @property
    def output(self) -> str:
        with self._arrived:
            return self._output.decode(errors="replace")

    @property
    def mark(self) -> int:
        """How much has reached the terminal, for ``after=``."""
        with self._arrived:
            return len(self._output)

    def wait_for_frame(self, text: str, *, after: int = 0) -> None:
        """Wait for ``text`` and the rest of the frame it is in."""
        self.wait_for("\x1b[?2026l", after=self.wait_for(text, after=after))

    def wait_for(self, text: str, *, after: int = 0) -> int:
        """Wait until ``text`` is on the terminal past ``after``; where it ends."""
        want = text.encode()
        with self._arrived:
            found = self._arrived.wait_for(lambda: self._output.find(want, after) >= 0, _LIMIT)
            assert found, f"{text!r} never came: {bytes(self._output[after:])!r}"
            return self._output.find(want, after) + len(want)

    def press(self, keys: str) -> None:
        os.write(self._parent, keys.encode())

    def kill(self, signum: signal.Signals) -> None:
        os.kill(self.pid, signum)

    def resize(self, columns: int, rows: int) -> None:
        fcntl.ioctl(self._parent, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))

    def close_terminal(self) -> None:
        if self._parent < 0:
            return
        os.close(self._close)
        self._reader.join()
        for fd in (self._child, self._parent, self._closing):
            os.close(fd)
        self._parent = -1

    def _notice(self) -> dict:
        timer = threading.Timer(_LIMIT, self._shell.kill)
        timer.start()
        try:
            assert self._shell.stdout is not None
            line = self._shell.stdout.readline()
        finally:
            timer.cancel()
        assert line, f"the job neither stopped nor ended: {self.output!r}"
        return json.loads(line)

    def left_now(self) -> dict:
        """What a program that is still running has not given back."""
        kept = termios.tcgetattr(self._child) == self._found
        return {"settings_kept": kept, "modes_left": modes_left(self.output)}

    def notice(self, *, on_screen: bool = True) -> dict:
        """Wait for the job to stop or end. ``stopped``, ``killed`` or ``exited`` holds the
        signal or status; ``settings_kept`` compares the terminal's settings with those
        before the job; ``modes_left`` does the same for its escape sequences."""
        notice = self._notice()
        self._notices += 1
        self._ended = "stopped" not in notice
        if on_screen:
            self.wait_for(f"<notice {self._notices}>")
        return {**notice, "modes_left": modes_left(self.output)}

    def shell(self, command: str) -> None:
        """``fg`` or ``bg``."""
        assert self._shell.stdin is not None
        self._shell.stdin.write(command + "\n")
        self._shell.stdin.flush()


def _shell(terminal: str, spec: dict) -> None:
    for signum in (signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP, signal.SIGTTOU, signal.SIGHUP):
        signal.signal(signum, signal.SIG_IGN)
    tty_fd = os.open(terminal, os.O_RDWR)
    fcntl.ioctl(tty_fd, termios.TIOCSCTTY, 0)
    found = termios.tcgetattr(tty_fd)

    pid = os.fork()
    if pid == 0:
        os.setpgid(0, 0)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # SIGQUIT dumps one
        os.tcsetpgrp(tty_fd, os.getpid())
        for signum in signal.valid_signals() - {signal.SIGKILL, signal.SIGSTOP}:
            ignored = signum in spec["ignore"]
            signal.signal(signum, signal.SIG_IGN if ignored else signal.SIG_DFL)
        for fd in (0, 1, 2):
            os.dup2(tty_fd, fd)
        if spec["stdin"] is not None:
            os.dup2(os.open(spec["stdin"], os.O_RDONLY), 0)
        env = {**os.environ, "TERM": "xterm-256color"}
        env.pop("COLUMNS", None)
        env.pop("LINES", None)
        os.execve(spec["argv"][0], spec["argv"], env)

    print(json.dumps({"pid": pid}), flush=True)
    notices = 0
    while True:
        _, status = os.waitpid(pid, os.WUNTRACED)
        notice: dict[str, object] = {}
        if os.WIFSTOPPED(status):
            notice["stopped"] = os.WSTOPSIG(status)
        elif os.WIFSIGNALED(status):
            notice["killed"] = os.WTERMSIG(status)
        else:
            notice["exited"] = os.WEXITSTATUS(status)
        notices += 1
        with contextlib.suppress(OSError, termios.error):  # the terminal may be gone
            notice["settings_kept"] = termios.tcgetattr(tty_fd) == found
            os.tcsetpgrp(tty_fd, os.getpid())
            termios.tcsetattr(tty_fd, termios.TCSANOW, found)
        print(json.dumps(notice), flush=True)
        with contextlib.suppress(OSError):
            os.write(tty_fd, f"<notice {notices}>".encode())
        if "stopped" not in notice:
            return
        command = sys.stdin.readline().strip()
        if command == "fg":
            os.tcsetpgrp(tty_fd, pid)
        os.killpg(pid, signal.SIGCONT)


if __name__ == "__main__":
    _shell(sys.argv[1], json.loads(sys.argv[2]))
