"""``-i`` on a table or a tree: there is always a row someone is at, Enter opens it, and
Escape goes back to where they were."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Chart, Fidelity, Table, Tree
from painted.meaning import Bytes
from painted.mouse import MouseAction, MouseButton, MouseEvent
from painted.tui import TestSurface
from painted.tui._browse import BrowseSurface
from tests.cli_run import run, text

WIDTH, HEIGHT = 40, 8


@dataclass
class Host:
    name: str
    size: Bytes
    note: str = ""


@dataclass
class Folder:
    name: str
    folders: list[Folder] = field(default_factory=list)


HOSTS = [Host(f"host-{n}", Bytes(1_000_000), "x" * 60) for n in range(20)]
TREE = Folder("top", [Folder("a", [Folder("a1"), Folder("a2")]), Folder("b")])


def click(y: int) -> MouseEvent:
    return MouseEvent(MouseAction.PRESS, MouseButton.LEFT, 1, y)


def wheel(down: bool) -> MouseEvent:
    button = MouseButton.SCROLL_DOWN if down else MouseButton.SCROLL_UP
    return MouseEvent(MouseAction.SCROLL, button, 1, 1)


def screens(picture: Any, keys: list, height: int = HEIGHT) -> list[tuple[list[str], str | None]]:
    """Each frame's lines, and the text of the row that is marked."""
    surface = BrowseSurface(picture, Fidelity())
    found = []
    for frame in TestSurface(
        surface, width=WIDTH, height=height, input_queue=keys
    ).run_to_completion():
        cells = [frame.buffer.get(0, y) for y in range(height)]
        marked = [line for line, cell in zip(frame.lines, cells) if cell.style.reverse]
        assert len(marked) <= 1
        found.append(([line.rstrip() for line in frame.lines], marked[0] if marked else None))
    return found


steps = st.sampled_from(
    ["up", "down", "j", "k", "page_up", "page_down", "home", "end", "g", "G", "x"]
) | st.booleans().map(wheel)


@given(keys=st.lists(steps, max_size=12), height=st.integers(4, 9))
def test_every_key_leaves_one_row_marked_and_moves_it_as_far_as_it_says(keys, height) -> None:
    at, page = 0, height - 3
    ways = {"up": -1, "k": -1, "down": 1, "j": 1, "page_up": -page, "page_down": page}
    ways |= {"home": -99, "g": -99, "end": 99, "G": 99, "x": 0}
    for key, (_, marked) in zip(keys, screens(Table(HOSTS), keys, height)[1:], strict=True):
        by = (
            ways[key]
            if isinstance(key, str)
            else 3
            if key.button is MouseButton.SCROLL_DOWN
            else -3
        )
        at = max(0, min(19, at + by))
        assert marked is not None and marked.split("│")[0].strip() == f"host-{at}"


def test_enter_opens_a_row_whole_and_escape_goes_back_to_it() -> None:
    frames = screens(Table(HOSTS, columns=["name"]), ["down", "enter", "down", "escape", "q"])
    (before, row), (opened, none) = frames[1], frames[2]
    assert row and row.startswith("host-1 ") and none is None
    assert opened[:2] == ["name: host-1", "size: 977K (1,000,000 bytes)"]
    assert opened[-1].endswith("escape back  ? keys")
    assert frames[4] == (before, row)


def test_enter_opens_and_closes_what_is_in_a_node() -> None:
    frames = [lines for lines, _ in screens(Tree(TREE), ["down", "enter", "enter", "end", "enter"])]
    whole = ["top", "+-- a", "|   +-- a1", "|   `-- a2", "`-- b"]
    assert frames[1][:5] == whole and frames[2][:3] == ["top", "+-- a [2]", "`-- b"]
    assert frames[3][:5] == frames[4][:5] == frames[5][:5] == whole


def test_a_click_goes_to_a_row_and_a_second_one_opens_it() -> None:
    frames = screens(Table(HOSTS), [click(3), click(0), click(HEIGHT - 1), click(3)])
    assert [marked and marked[:6] for _, marked in frames] == [
        "host-0",
        "host-1",
        "host-1",
        "host-1",
        None,
    ]
    assert frames[-1][0][0] == "name: host-1"


def test_the_keys_are_listed_and_whatever_closes_them_does_only_that() -> None:
    frames = screens(Table(HOSTS), ["?", "down", "down"], 12)
    listed = "\n".join(frames[1][0])
    assert "enter" in listed and "open the row" in listed and "q, escape" in listed
    assert frames[2] == frames[0] and frames[3][1] != frames[0][1]
    assert frames[0][0][-1].endswith("q quit  ? keys")


@pytest.mark.parametrize("size", [(0, 5), (5, 0), (1, 1), (9, 2)])
def test_any_size_of_screen_does(size) -> None:
    for picture in (Table(HOSTS), Table([]), Tree(TREE), Tree({})):
        keys = ["down", "enter", "end", "page_up", "enter", "?", "x", "escape"]
        surface = BrowseSurface(picture, Fidelity())
        frames = TestSurface(
            surface, width=size[0], height=size[1], input_queue=keys
        ).run_to_completion()
        assert (frames[-1].buffer.width, frames[-1].buffer.height) == size


def pages(fetch, flags: Sequence[str] = (), **options: Any) -> list[Any]:
    """What ``-i`` at a terminal gives someone to browse, or the ordinary scrolling screen."""
    shown: list[Any] = []

    async def seen(self) -> None:
        shown.append(self._pages[0] if isinstance(self, BrowseSurface) else type(self).__name__)

    with mock.patch("painted.tui.surface.Surface.run", seen):
        result = run(["-i", *flags], stdin="terminal", stdout="terminal", fetch=fetch, **options)
    assert result.code == 0, result.err
    return shown


def test_a_table_and_a_tree_are_browsed_and_anything_else_is_scrolled() -> None:
    assert pages(lambda: HOSTS)[0].table == Table(HOSTS)
    more = pages(lambda: HOSTS, picture=lambda hosts: Table(hosts, more=["note"]))
    assert more[0].table.more == ("note",)
    assert pages(lambda: TREE)[0].tree == Tree(TREE)
    for fetch, options in (
        (lambda: {"a": 1}, {}),
        (lambda: HOSTS, {"on_host_event": print}),
        # A window has no limit on its lines, so what is asked for is scrolled instead.
        (lambda: HOSTS, {"flags": ["--max-lines", "3"], "budgets": True}),
        (lambda: HOSTS, {"flags": ["-q"]}),
        (lambda: HOSTS, {"renderer": lambda data, fidelity, width: Table(data).block(width)}),
    ):
        assert pages(fetch, **options) == ["HostSurface"]


@pytest.mark.parametrize(
    ("picture", "said"),
    [(lambda hosts: None, "picture= returned None"), (lambda hosts: Table([1]), "row 0 of the")],
)
def test_a_picture_that_cant_be_drawn_is_said_once_the_screen_is_back(picture, said) -> None:
    result = run(["-i"], stdin="terminal", stdout="terminal", fetch=lambda: HOSTS, picture=picture)
    assert result.code == 2 and said in " ".join(text(result.err).split())


def test_a_picture_is_made_once_however_often_it_is_drawn() -> None:
    made = []

    def picture(hosts: list[Host]) -> Any:
        made.append(1)
        return Chart(hosts, "size")

    result = run(
        ["-i"], stdin="terminal", stdout="terminal", fetch=lambda: HOSTS, picture=picture,
        typed="jjq",
    )  # fmt: skip
    assert result.code == 0 and made == [1]


@pytest.mark.parametrize("arm", ["renderer", "height_renderer"])
def test_a_renderer_returns_a_block_and_not_a_picture(arm: str) -> None:
    own: Any = {arm: lambda data, fidelity, width, height=None: Table(data)}
    result = run([], fetch=lambda: HOSTS, **own)
    assert result.code == 2 and "returned Table, not a Block" in " ".join(text(result.err).split())


def test_a_session_at_a_terminal_ends_with_the_screen_given_back() -> None:
    result = run(
        ["-i"],
        stdin="terminal",
        stdout="terminal",
        fetch=lambda: HOSTS,
        typed=[("", "j\r"), ("1,000,000 bytes", "q")],
    )
    assert (result.code, result.delivery) == (0, "screen")
    assert "1,000,000 bytes" in text(result.out)
