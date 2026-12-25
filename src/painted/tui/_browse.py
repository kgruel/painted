"""``-i`` on a table or a tree: a row at a time, and Enter opens it."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..core.block import Block
from ..core.compose import fit_to_width, join_vertical, pad, vslice
from ..core.fidelity import Fidelity
from ..core.zoom import Zoom
from ..host import SCROLL_KEYS, WHEEL_ROWS, key_hints, keys_over
from ..mouse import MouseButton, MouseEvent
from ..viewport import Viewport, frame_capacity
from ..views._frame import evidence_row
from ..views.components._list_view import ListState
from ..views.pictures._default import draw
from ..views.pictures.table import Table
from ..views.pictures.tree import Tree, TreeState
from .surface import Surface


class _Page(ABC):
    """One thing on the screen, and where someone is in it."""

    keys: tuple[tuple[str, str], ...] = ()

    @abstractmethod
    def draw(self, width: int, height: int) -> Block:
        """Exactly ``width`` by ``height``."""

    @abstractmethod
    def full(self) -> bool:
        """Whether it fills the last frame to its last row, and no more."""

    @abstractmethod
    def move(self, by: int) -> None: ...

    @abstractmethod
    def page(self) -> int:
        """How many rows the last frame showed."""

    def open(self) -> _Page | None:
        """What Enter does, and the page it opens if that's one."""
        return None

    def click(self, y: int) -> bool:
        """Go to the row that was clicked, and say whether that was the one it's at."""
        return False


# As far as it goes. No one has this many rows.
_FAR = 1 << 40


class _TablePage(_Page):
    keys = (("enter", "open the row"),)

    def __init__(self, table: Table, fidelity: Fidelity) -> None:
        self.table, self.fidelity, self.state, self.height = table, fidelity, ListState(), 0

    def draw(self, width: int, height: int) -> Block:
        self.height = height
        self.state = self.table.scrolled(self.state, height)
        return self.table.window(self.state, width, height, self.fidelity)

    def full(self) -> bool:
        return len(self.table.data) == self.height - 2

    def move(self, by: int) -> None:
        self.state = self.table.scrolled(
            self.state.move_to(max(0, self.state.selected + by)), self.height
        )

    def page(self) -> int:
        return frame_capacity(self.height - 2, len(self.table.data))

    def open(self) -> _Page | None:
        if not self.table.data:
            return None
        return page_of(self.table.selected(self.state), Fidelity(Zoom.FULL))

    def click(self, y: int) -> bool:
        at = self.state.scroll_offset + y - 2
        if not 0 <= y - 2 < self.page() or at >= len(self.table.data):
            return False
        was, self.state = self.state, self.state.move_to(at)
        return was.selected == at


class _TreePage(_Page):
    keys = (("enter", "open or close it"),)

    def __init__(self, tree: Tree, fidelity: Fidelity) -> None:
        self.tree, self.fidelity, self.state, self.height = tree, fidelity, TreeState(), 0

    def _settle(self, state: TreeState) -> None:
        self.state = self.tree.scrolled(state, self.height, self.fidelity)

    def draw(self, width: int, height: int) -> Block:
        self.height = height
        self._settle(self.state)
        return self.tree.window(self.state, width, height, self.fidelity)

    def full(self) -> bool:
        return self.state.item_count == self.height

    def move(self, by: int) -> None:
        self._settle(self.state.move_to(max(0, self.state.selected + by)))

    def page(self) -> int:
        return frame_capacity(self.height, self.state.item_count)

    def open(self) -> None:
        self._settle(self.tree.toggled(self.state, self.fidelity))

    def click(self, y: int) -> bool:
        at = self.state.scroll_offset + y
        if not 0 <= y < self.page() or at >= self.state.item_count:
            return False
        was, self.state = self.state, self.state.move_to(at)
        return was.selected == at


class _DrawnPage(_Page):
    """Anything else, scrolled."""

    def __init__(self, value: Any, fidelity: Fidelity) -> None:
        self.value, self.fidelity = value, fidelity
        self.view, self.width, self.drawn = Viewport(), -1, Block.empty(0, 0)

    def draw(self, width: int, height: int) -> Block:
        if width != self.width:
            self.width, self.drawn = width, draw(self.value, width, self.fidelity)
        rows = self.drawn.height
        shown = frame_capacity(height, rows)
        self.view = self.view.with_visible(shown).with_content(rows)
        start = self.view.offset
        block = fit_to_width(vslice(self.drawn, start, min(shown, rows)), width)
        if rows > height > 0:
            block = join_vertical(block, evidence_row(start, rows - start - shown, width))
        return pad(block, bottom=height - block.height)

    def full(self) -> bool:
        return self.drawn.height == self.view.visible

    def move(self, by: int) -> None:
        self.view = self.view.scroll(by)

    def page(self) -> int:
        return self.view.visible


def page_of(value: Any, fidelity: Fidelity) -> _Page:
    if isinstance(value, Table):
        return _TablePage(value, fidelity)
    if isinstance(value, Tree):
        return _TreePage(value, fidelity)
    return _DrawnPage(value, fidelity)


class BrowseSurface(Surface):
    """A ``Table`` or a ``Tree`` with a row it's at. Enter opens a table's row on a page of its
    own, and Escape goes back from there."""

    def __init__(
        self, picture: Table | Tree, fidelity: Fidelity, *, no_color: bool | None = None
    ) -> None:
        super().__init__(enable_mouse=True, no_color=no_color)
        self._pages = [page_of(picture, fidelity)]
        self._keys_open = False
        self._size = (0, 0)

    def layout(self, width: int, height: int) -> None:
        self._size = (width, height)

    def render(self) -> None:
        if self._buf is None:
            return
        width, height = self._size
        page = self._pages[-1]
        frame = page.draw(width, height)
        frame.paint(self._buf, 0, 0)
        inside = len(self._pages) > 1
        keys = (
            *SCROLL_KEYS,
            *page.keys,
            *([("escape", "back"), ("q", "quit")] if inside else [("q, escape", "quit")]),
        )
        hints = (["escape back  ? keys"] if inside else []) + key_hints("q")
        for over, x, y in keys_over(frame, keys, hints, listed=self._keys_open, full=page.full()):
            over.paint(self._buf, x, y)

    def on_key(self, key: str) -> None:
        was_open, self._keys_open = self._keys_open, False
        if was_open:
            return
        page = self._pages[-1]
        steps = {
            **dict.fromkeys(("up", "k"), -1),
            **dict.fromkeys(("down", "j"), 1),
            "page_up": -page.page(),
            "page_down": page.page(),
            **dict.fromkeys(("home", "g"), -_FAR),
            **dict.fromkeys(("end", "G"), _FAR),
        }
        if key == "?":
            self._keys_open = True
        elif key == "q" or (key == "escape" and len(self._pages) == 1):
            self.quit()
        elif key == "escape":
            self._pages.pop()
        elif key == "enter":
            self._open()
        elif key in steps:
            page.move(steps[key])

    def _open(self) -> None:
        if (opened := self._pages[-1].open()) is not None:
            self._pages.append(opened)

    def on_mouse(self, event: MouseEvent) -> None:
        if not (event.is_scroll or event.is_click):
            return
        was_open, self._keys_open = self._keys_open, False
        if was_open:
            return
        if event.is_scroll:
            by = {MouseButton.SCROLL_UP: -WHEEL_ROWS, MouseButton.SCROLL_DOWN: WHEEL_ROWS}
            self._pages[-1].move(by.get(event.button, 0))
        elif self._pages[-1].click(event.y):
            self._open()
