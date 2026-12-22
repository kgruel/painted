"""The host viewport beside a model of it, over any order of calls (HOST_RUNG_DESIGN section 6).

The model is written from what a reader may see: which rows can be on top without leaving a
gap below the content, and which of those is nearest to the one asked for. Every state stays
usable, since they are values, so a session also goes back to old ones and publishes old
plans.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from itertools import count
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from painted import ASCII_ICONS, Block, IconSet, Style, join_vertical, use_icons
from painted.core import display_width
from painted.core.errors import ContractError
from painted.host import Frame, FrameRegion, Hit, Plan, RenderAction, RenderKey, ViewportAdapter
from painted.views import assemble_frame
from tests.helpers import assert_blocks_equal, row_text

WIDTH = 24
EVIDENCE = "host:more"


@dataclass(frozen=True)
class Model:
    height: int
    generation: int = 0
    refs: tuple[str | None, ...] = ()
    key: RenderKey | None = None
    top: int = 0
    following: bool = False
    cursor: int | None = None

    @property
    def rows(self) -> int:
        return len(self.refs)

    @property
    def overflows(self) -> bool:
        return self.rows > self.height

    @property
    def room(self) -> int:
        return max(0, self.height - 1) if self.overflows else self.height

    @property
    def shown(self) -> range:
        return range(self.top, min(self.top + self.room, self.rows))

    @property
    def at_end(self) -> bool:
        return self.top + self.room >= self.rows

    @property
    def mapping(self) -> tuple[int, int, int]:
        return self.generation, self.top, self.height

    def near(self, wanted: int) -> Model:
        """The top nearest to ``wanted`` that leaves no gap below the content."""
        tops = [t for t in range(self.rows + 1) if t == 0 or t + self.room <= self.rows]
        return replace(self, top=min(tops, key=lambda t: abs(t - wanted)))

    def end(self) -> Model:
        return replace(self.near(self.rows), following=True, cursor=None)

    def moved(self, op: str, by: int = 0) -> Model:
        if op == "scroll" and by == 0:
            return self
        if op == "end":
            return self.end()
        wanted = {
            "scroll": self.top + by,
            "scroll_to": by,
            "page_up": self.top - self.room,
            "page_down": self.top + self.room,
            "home": 0,
        }[op]
        view = self.near(wanted)
        down = op in ("scroll_to", "page_down") or (op == "scroll" and by > 0)
        return replace(view, following=down and view.at_end, cursor=None)

    def lines(self) -> list[str]:
        lines = [f"row {row}" for row in self.shown]
        if self.overflows and self.height:
            arrows = "▲" * (self.top > 0) + "▼" * (not self.at_end)
            lines.append(f"… {arrows} {self.rows - len(lines)} more rows")
        return lines + [""] * (self.height - len(lines))


@cache
def row(text: str, ref: str | None, width: int) -> Block:
    return Block.text(text, Style(), width=width, ref=ref)


def block(refs: tuple[str | None, ...], width: int = WIDTH) -> Block:
    rows = [row(f"row {i}", ref, width) for i, ref in enumerate(refs)]
    return join_vertical(*rows) if rows else Block.empty(width, 0)


heights = st.sampled_from([0, 1, 2, 3, 4, 5, 6, 12])


@st.composite
def documents(draw: st.DrawFn) -> tuple[str | None, ...]:
    """Rows without refs, or with one each, or one for two rows. They shift, as they do when
    content is wrapped to another width."""
    shift, kind = draw(st.integers(0, 3)), draw(st.sampled_from(["none", "each", "pairs"]))
    names = {"none": None, "each": "fact:{0}", "pairs": "plain{1}"}
    name = names[kind]
    rows = [
        i + shift
        for i in range(draw(st.sampled_from([*range(6), 7, 8, 9, 10, 11, 12, 13, 14, 10, 11, 12])))
    ]
    return tuple(name and name.format(i, i // 2) for i in rows)


keys = st.builds(RenderKey, st.sampled_from("aab"), st.integers(0, 1), st.sampled_from([24, 30]))
any_of = st.integers(0, 99)
publishes = st.tuples(st.just("publish"), documents(), keys, st.none() | heights)
moves = st.one_of(
    st.tuples(st.just("resize"), heights),
    st.tuples(st.just("scroll"), st.sampled_from([-9, -1, 0, 1, 1, 2, 3, 9])),
    st.tuples(st.sampled_from(["scroll_to", "track"]), st.integers(-1, 14)),
    st.tuples(st.sampled_from(["page_up", "page_down", "home", "end"])),
)
rare = st.one_of(
    st.tuples(st.just("publish_late"), documents(), any_of),
    st.tuples(st.just("go_back"), any_of),
)
steps = st.one_of(publishes, publishes, moves, moves, rare)


class Beside:
    """The adapter and its model, given the same calls."""

    def __init__(self) -> None:
        self.adapter, self.model = ViewportAdapter(frame_height=4, evidence_ref=EVIDENCE), Model(4)
        self.numbers = count(1)
        self.plans: list[tuple[Plan, Model]] = []
        self.past: list[tuple[ViewportAdapter, Model, Frame]] = []

    def publish(self, refs, key: RenderKey, height: int | None) -> None:
        plan = self.adapter.plan(key)
        same = key == self.model.key
        assert plan.action is (RenderAction.RE_SLICE if same else RenderAction.RE_RENDER)
        self.plans.append((plan, self.model))
        self.install(refs, plan, self.model, height)

    def publish_late(self, refs, which: int) -> None:
        self.install(refs, *self.plans[which % len(self.plans)], None)

    def install(self, refs, plan: Plan, planned: Model, height: int | None) -> None:
        old, number = self.model, next(self.numbers)
        content = block(refs)
        published = self.adapter.publish(content, plan, frame_height=height)
        if planned.generation != old.generation:
            assert published is None
            return
        assert published is not None and published.content is content
        self.adapter = published

        new = Model(old.height if height is None else height, number, refs, plan.key)
        same_document = old.key is not None and old.key.content_id == plan.key.content_id
        known = {*refs} - {None}
        anchors = [refs.index(old.refs[row]) for row in old.shown if old.refs[row] in known]
        if old.following:
            self.model = new.end()
        elif old.cursor is not None and same_document:
            self.model = self.tracking(new, old.cursor)
        elif anchors:
            self.model = new.near(anchors[0])
        else:
            self.model = new.near(old.top if same_document else 0)

    def tracking(self, model: Model, row: int) -> Model:
        """A tracked row is in sight. Where in the window is the adapter's to choose."""
        row = max(0, min(row, model.rows - 1))
        view = replace(model.near(self.adapter.viewport.offset), following=False, cursor=row)
        assert row in view.shown or not (view.room and view.rows)
        return view

    def resize(self, height: int) -> None:
        old, new = self.model, replace(self.model, height=height)
        content = self.adapter.content
        self.adapter = self.adapter.resize(height)
        assert self.adapter.content is content
        if old.following:
            self.model = new.end()
        elif old.cursor is not None:
            self.model = self.tracking(new, old.cursor)
        else:
            self.model = new.near(old.top)

    def track(self, row: int) -> None:
        old, self.adapter = self.model, self.adapter.scroll_into_view(row)
        self.model = self.tracking(old, row)
        assert self.model.cursor not in old.shown or self.model.top == old.top

    def go_back(self, which: int) -> None:
        self.adapter, self.model, frame = self.past[which % len(self.past)]
        again = self.adapter.frame()
        assert again.token == frame.token
        assert_blocks_equal(again.block, frame.block)

    def step(self, op: str, *arguments: Any) -> None:
        if hasattr(self, op):
            getattr(self, op)(*arguments)
        else:
            self.adapter = getattr(self.adapter, op)(*arguments)
            self.model = self.model.moved(op, *arguments)
        self.check()

    def check(self) -> None:
        adapter, model, frame = self.adapter, self.model, self.adapter.frame()
        rows = [row_text(frame.block, y).rstrip() for y in range(frame.block.height)]
        assert rows == model.lines()
        assert (adapter.following, adapter.cursor) == (model.following, model.cursor)
        assert (adapter.viewport.offset, adapter.viewport.is_at_bottom) == (model.top, model.at_end)
        self.past.append((adapter, model, frame))
        for _, other, seen in self.past:
            same = other.mapping == model.mapping
            assert (seen.token == adapter.token()) == same
            assert adapter.resolve(0, 0, seen.token).stale == (not same)


@settings(max_examples=300, report_multiple_bugs=False)
@given(first=publishes, session=st.lists(steps, min_size=4, max_size=12))
def test_the_viewport_does_what_the_model_does(first, session) -> None:
    beside = Beside()
    for step in [first, *session]:
        beside.step(*step)


@given(
    refs=documents(), height=heights, offset=st.integers(0, 14), evidence=st.none() | st.just("r")
)
def test_a_point_is_what_the_frame_shows_there(refs, height, offset, evidence) -> None:
    adapter = ViewportAdapter(frame_height=height, evidence_ref=evidence)
    adapter = adapter.publish(block(refs), adapter.plan(RenderKey("a", 0, WIDTH)))
    adapter, frame = adapter.scroll_to(offset), adapter.scroll_to(offset).frame()
    model = Model(height, 1, refs).near(offset)
    for x in (-1, 0, WIDTH - 1, WIDTH):
        for y in range(-1, height + 1):
            hit = adapter.resolve(x + 5, y + 2, frame.token, origin_x=5, origin_y=2)
            if not (0 <= x < WIDTH and 0 <= y < height):
                assert hit == Hit(FrameRegion.OUTSIDE)
                continue
            if y < len(model.shown):
                row = model.top + y
                assert hit == Hit(FrameRegion.CONTENT, refs[row], (x, row))
            elif model.overflows:
                assert hit == Hit(FrameRegion.EVIDENCE, evidence)
            else:
                assert hit == Hit(FrameRegion.PADDING)
            assert hit.ref == frame.block.cell_ref(x, y)


@given(session=st.lists(moves, max_size=4))
def test_before_the_first_content_the_frame_is_blank(session) -> None:
    adapter = ViewportAdapter(frame_height=4)
    for op, *arguments in session:
        op = {"track": "scroll_into_view"}.get(op, op)
        adapter = getattr(adapter, op)(*arguments)
    frame = adapter.frame()
    assert (frame.block.width, frame.block.height) == (0, adapter.frame_height)
    assert adapter.resolve(0, 0, frame.token) == Hit(FrameRegion.OUTSIDE)


def test_a_click_after_growing_with_a_tracked_row() -> None:
    adapter = ViewportAdapter(frame_height=4)
    adapter = adapter.publish(block(("fact:1",) * 10), adapter.plan(RenderKey("a", 0, WIDTH)))
    grown = adapter.scroll_to(6).scroll_into_view(8).resize(8)
    frame = grown.frame()
    row = grown.resolve(0, 0, frame.token).content_xy[1]
    assert row_text(frame.block, 0).rstrip() == f"row {row}"


@given(
    rows=st.integers(0, 12),
    height=heights,
    offset=st.integers(-3, 20),
    width=st.integers(0, WIDTH),
    label=st.sampled_from([None, "older ticks", "漢字の行"]),
    ascii_only=st.booleans(),
)
def test_a_frame_is_its_height_and_says_how_much_it_leaves_out(
    rows: int, height: int, offset: int, width: int, label: str | None, ascii_only: bool
) -> None:
    model = Model(height, 1, (None,) * rows).near(offset)
    with use_icons(ASCII_ICONS if ascii_only else IconSet()):
        frame = assemble_frame(block(model.refs, width), height, offset, ref="r", label=label)
        lines = model.lines()
        if model.overflows and height:
            if label:
                lines[-1] = lines[-1].rpartition(f"{rows - model.room} more rows")[0] + label
            if ascii_only:
                lines[-1] = lines[-1].replace("…", "...").replace("▲", "^").replace("▼", "v")
        if model.overflows and height:
            # What does not fit is left out by the word, so the number is never cut.
            words = lines[-1].split(" ")
            starts = [" ".join(words[:n]) for n in range(len(words), 1, -1)]
            lines[-1] = next((s for s in starts if display_width(s) <= width), words[0])
        expected = [Block.text(line, Style(), width=width) for line in lines]
    assert (frame.width, frame.height) == (width, height)
    assert [row_text(frame, y) for y in range(height)] == [row_text(row, 0) for row in expected]
    marked = model.overflows and height > 0 and width > 0
    assert [frame.cell_ref(0, y) for y in range(height) if width] == [
        "r" if marked and y == height - 1 else None for y in range(height) if width
    ]


@pytest.mark.parametrize(
    "ask",
    [
        lambda adapter: adapter.resize(-1),
        lambda adapter: adapter.publish(
            block(()), adapter.plan(RenderKey("a", 0, 1)), frame_height=-1
        ),
        lambda adapter: assemble_frame(block(()), -1),
    ],
)
def test_a_negative_height_is_refused(ask) -> None:
    with pytest.raises(ContractError):
        ask(ViewportAdapter())
