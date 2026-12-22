"""Records at any depth and width: one record, a timeline, and a map of groups."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from math import inf, nan
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import (
    ASCII_ICONS,
    Block,
    IconSet,
    Style,
    Thresholds,
    Vocabulary,
    Zoom,
    current_palette,
    join_horizontal,
    use_icons,
    use_palette,
    vslice,
)
from painted.core import display_width
from painted.core.errors import DeclarationError
from painted.palette import MONO_PALETTE
from painted.views import (
    apply_gutter,
    attention_blocked,
    attention_novelty,
    attention_relevance,
    attention_staleness,
    gutter_freshness,
    gutter_lifecycle,
    gutter_pass_fail,
    record_gutter,
    record_line,
    record_line_composed,
    record_map,
    record_timeline,
)
from tests.helpers import assert_blocks_equal, row_text
from tests.helpers import visible_lines as lines
from tests.property.strategies import MIXED_ALPHABET, no_ref_blocks

NOON = datetime(2026, 1, 2, 12, 5, tzinfo=timezone.utc)
FIELDS = ["topic", "message", "name", "status", "summary", "fold", "prompt", "response", "output"]
KINDS = ["decision", "thread", "task", "exchange", "tick", "error", "log", "漢字"]

naive = st.datetimes()
aware = st.datetimes(
    timezones=st.builds(
        lambda minutes: timezone(timedelta(minutes=minutes)),
        st.sampled_from([0, 60, 330, -480]) | st.integers(-1439, 1439),
    )
)
stamps = naive | aware
kinds = st.sampled_from(KINDS)
zooms = st.sampled_from(Zoom)
widths = st.integers(1, 80)
texts = (  # nothing but blanks and marks would be marked as cut with nothing gone
    st.text(MIXED_ALPHABET + "\n", max_size=60)
    .map(str.strip)
    .filter(lambda text: not text or display_width(text.splitlines()[0]))
)
payloads = st.dictionaries(st.sampled_from(FIELDS), texts, max_size=5)
anything = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | texts,
    lambda inner: (
        st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=3), inner, max_size=2)
    ),
    max_leaves=4,
)
gutters = st.sampled_from([gutter_lifecycle, gutter_freshness, gutter_pass_fail])
scores = st.sampled_from([0.1, 0.3, 0.5, 0.7, 1.0])


def squeezed(text: str) -> str:
    """Without blanks: a wide character's second half, padding and wrapping are all blanks."""
    return re.sub(r"\s", "", text)


def cells_of(text: str) -> str:
    return squeezed("".join(lines(Block.text("\n".join(text.splitlines()), Style()))))


@given(
    ts=stamps,
    kind=kinds,
    payload=payloads,
    zoom=zooms,
    width=st.integers(1, 30) | widths,
    icons=st.sampled_from([IconSet(), ASCII_ICONS]),
)
@example(NOON, "log", {"message": "abcdef"}, Zoom.MINIMAL, 4, IconSet())
def test_a_record_is_as_wide_as_asked_and_marks_each_cut(
    ts, kind, payload, zoom, width, icons
) -> None:
    with use_icons(icons):
        block = record_line(ts, kind, payload, zoom, width)
    whole = lines(record_line(ts, kind, payload, zoom, None))
    meta = display_width(f"00:00 [{kind}] ")
    assert block.width == width
    if zoom == Zoom.FULL:
        return
    assert block.height == len(whole)
    for line, natural in zip(lines(block), whole):
        if display_width(natural) < width or squeezed(line) == squeezed(natural):
            assert squeezed(line) == squeezed(natural)
        elif width > len(icons.ellipsis) and (
            zoom == Zoom.MINIMAL or not 0 <= width - meta <= len(icons.ellipsis)
        ):
            assert line.endswith(icons.ellipsis)
            assert squeezed(natural).startswith(squeezed(line.removesuffix(icons.ellipsis)))


@given(ts=stamps, kind=kinds, payload=payloads, width=st.none() | st.integers(8, 80))
def test_the_last_zoom_shows_every_field_in_full(ts, kind, payload, width) -> None:
    text = squeezed("".join(lines(record_line(ts, kind, payload, Zoom.FULL, width))))
    for key, value in payload.items():
        assert not value or cells_of(f"{key}: {value}") in text


@given(ts=stamps, kind=kinds, payload=payloads)
def test_more_depth_never_shows_less(ts, kind, payload) -> None:
    gist, line, detailed, full = (
        lines(record_line(ts, kind, payload, zoom, None)) for zoom in Zoom
    )
    assert len(gist) == len(line) == 1
    assert line[0].endswith(gist[0]) and line[0].startswith(f"{ts:%H:%M} [")
    assert detailed[0] == line[0]
    shown = [squeezed(row) for row in full]
    assert shown[0].endswith(squeezed(gist[0]))
    assert all(squeezed(row) in "".join(shown) for row in detailed[1:])


@given(ts=stamps)
def test_the_full_timestamp_is_the_time_given(ts: datetime) -> None:
    stamp = lines(record_line(ts, "log", {}, Zoom.FULL, 80))[0].split()[0]
    shown = datetime.fromisoformat(stamp)
    assert shown.replace(tzinfo=None) == ts.replace(microsecond=0, tzinfo=None)
    assert shown.utcoffset() == ts.utcoffset()
    assert stamp.endswith("Z") == (ts.utcoffset() == timedelta(0))


@given(
    ts=stamps,
    kind=kinds,
    payload=st.dictionaries(st.sampled_from([*FIELDS, "_age_days"]), anything),
    zoom=zooms,
    width=widths,
    gutter=gutters,
    score=scores,
)
def test_any_payload_renders(ts, kind, payload, zoom, width, gutter, score) -> None:
    for records in (record_timeline, record_map):
        assert records([(ts, kind, payload)], zoom, width).width == width
    block = record_line_composed(
        ts, kind, payload, zoom, width, gutter_fn=gutter, attention_fn=lambda k, p: score
    )
    assert block.width == width


# --- the gutter and the attention marker ----------------------------------------------


@given(
    ts=stamps,
    kind=kinds,
    payload=payloads,
    zoom=zooms,
    width=st.none() | st.integers(5, 80),
    gutter=st.none() | gutters,
    score=st.none() | scores,
)
def test_a_gutter_and_a_marker_stand_beside_the_record(
    ts, kind, payload, zoom, width, gutter, score
) -> None:
    asked: list[str] = []

    def attention(kind: str, payload: dict) -> float:
        asked.append(kind)
        return score

    block = record_line_composed(
        ts, kind, payload, zoom, width, gutter_fn=gutter, attention_fn=attention if score else None
    )
    assert len(asked) == (score is not None)
    left = 2 * (gutter is not None)
    if gutter:
        rail = [row_text(block, y)[:2] for y in range(block.height)]
        assert all(not glyph[0].isspace() and glyph[1] == " " for glyph in rail)
        assert len(set(rail[1:])) <= 1
    if score is not None and score < 0.3:
        assert block.height == 1
        assert lines(block)[0][left:].startswith("· ")
        return
    if score is not None:
        assert row_text(block, 0)[left] == ("◆" if score >= 0.7 else " ")
        left += 2
    inner = record_line(ts, kind, payload, zoom, None if width is None else width - left)
    assert (block.height, block.width) == (inner.height, inner.width + left)
    assert [block.row(y)[left:] for y in range(block.height)] == [
        inner.row(y) for y in range(inner.height)
    ]


@given(block=no_ref_blocks(max_h=5), gutter=gutters, status=anything, age=anything)
def test_a_rail_is_unbroken_whatever_the_payload(block, gutter, status, age) -> None:
    railed = apply_gutter(block, "task", {"status": status, "_age_days": age}, gutter)
    assert_blocks_equal(railed, join_horizontal(railed_part(railed), block))
    assert all(railed.row(y)[0].char in "█▐│·" for y in range(railed.height))


def railed_part(block: Block) -> Block:
    return Block([block.row(y)[:2] for y in range(block.height)], 2)


STATUSES = {
    "█ error": ["blocked", "errored", "failed"],
    "▐ warning": ["stalled", "waiting", "pending"],
    "│ success": ["running", "active", "in-progress", "completed", "done", "decided", "healthy"],
    "│ muted": ["sideways", None, 3, ["blocked"], {}],
}
OUTCOMES = {
    "█ error": ["failed", "error"],
    "▐ warning": ["warning", "warn"],
    "│ success": ["passed", "success", "ok"],
    "│ muted": ["skipped", None],
}
AGES = {
    "│ accent": [0, 1, -inf],
    "│ text": [2, 7],
    "│ muted": [8, 30, "old", None, [3], nan],
    "· muted": [31, 400, inf],
}


@pytest.mark.parametrize(
    ("gutter", "key", "table"),
    [
        (gutter_lifecycle, "status", STATUSES),
        (gutter_pass_fail, "status", OUTCOMES),
        (gutter_freshness, "_age_days", AGES),
    ],
)
def test_the_glyph_and_colour_of_each_value(gutter, key: str, table: dict[str, list[Any]]) -> None:
    for palette in (current_palette(), MONO_PALETTE):
        with use_palette(palette):
            for look, values in table.items():
                glyph, role = look.split()
                for value in values:
                    expected = glyph, getattr(palette, role) or Style()
                    assert gutter("task", {key: value}) == expected, value
    missing = gutter("task", {})
    assert missing == gutter("task", {key: 0 if key == "_age_days" else None})


def test_a_rail_is_lighter_below_its_first_row() -> None:
    three = Block.text("a\nb\nc", Style())
    steps = {"blocked": "█▐▐", "stalled": "▐││", "running": "│││"}
    for status, rail in steps.items():
        railed = apply_gutter(three, "task", {"status": status}, gutter_lifecycle)
        assert "".join(row_text(railed, y)[0] for y in range(3)) == rail


def ordered(name: str = "level", *, order: bool = True, attention: str = "last") -> Vocabulary:
    return Vocabulary(
        name,
        values=("low", "mid", "high"),
        roles={"low": "success", "mid": "warning", "high": "error"},
        ordered=order,
        attention=attention,
    )


LEVEL = ordered()


@pytest.mark.parametrize(
    ("vocabulary", "options", "reason"),
    [
        (ordered(order=False), {}, "ordered"),
        (LEVEL, {"aliases": {"x": "low"}, "thresholds": Thresholds(LEVEL, {0: "low"})}, "not both"),
        (LEVEL, {"thresholds": Thresholds(ordered("other"), {0: "low"})}, "same vocabulary"),
        (LEVEL, {"aliases": {"x": "nonmember"}}, "not a member"),
        (LEVEL, {"glyphs": ()}, "ramp glyph"),
        (LEVEL, {"glyphs": ("🟥",)}, "display columns"),
        (LEVEL, {"unknown": ("🟥", "muted")}, "display columns"),
        (LEVEL, {"unknown": ("│", "typo")}, "core role"),
    ],
)
def test_a_gutter_that_cannot_be_drawn_is_refused_when_declared(
    vocabulary, options, reason
) -> None:
    with pytest.raises(DeclarationError, match=reason):
        record_gutter(vocabulary, "level", **options)


def test_a_declared_ramp_starts_at_the_end_that_needs_attention() -> None:
    for attention, ramp in {"last": "ZYX", "first": "XYZ"}.items():
        gutter = record_gutter(ordered(attention=attention), "level", glyphs=("X", "Y", "Z"))
        assert "".join(gutter("k", {"level": v})[0] for v in ("low", "mid", "high")) == ramp
    unstyled = record_gutter(LEVEL, "level", unknown=("?", "text"))
    assert unstyled("k", {"level": "other"}) == ("?", Style())


@pytest.mark.parametrize(
    ("attention", "key", "table"),
    [
        (attention_staleness, "_age_days", {0: 1.0, 1: 1.0, 5: 0.7, 20: 0.3, 365: 0.1}),
        (attention_novelty, "occurrences", {1: 1.0, 3: 0.6, 50: 0.2}),
        (attention_novelty, "_count", {1: 1.0, 50: 0.2}),
        (attention_relevance, "_relevance", {0.95: 0.95, 0.5: 0.5}),
        (
            attention_blocked,
            "status",
            {"blocked": 1.0, "waiting": 0.8, "active": 0.5, "done": 0.2, "other": 0.5},
        ),
    ],
)
def test_attention_scores(attention, key: str, table: dict[Any, float]) -> None:
    assert {value: attention("task", {key: value}) for value in table} == table
    assert attention("task", {}) == (0.5 if key in ("status", "_relevance") else 1.0)


# --- the caller's own reading of a payload ----------------------------------------------


@pytest.mark.parametrize("zoom", Zoom)
@pytest.mark.parametrize("as_block", [False, True])
def test_a_lens_speaks_for_the_payload_even_when_collapsed(zoom: Zoom, as_block: bool) -> None:
    def lens(kind: str, payload: dict, zoom: Zoom) -> str | Block:
        said = f"zoom {int(zoom)}"
        return Block.text(said, Style()) if as_block else said

    def line(score: float) -> str:
        return lines(
            record_line_composed(
                NOON,
                "login",
                {"message": "pw=x"},
                zoom,
                60,
                payload_lens=lens,
                attention_fn=lambda k, p: score,
            )
        )[0]

    assert line(0.1) == f"· 12:05 login: zoom {min(zoom, Zoom.SUMMARY)}"
    if zoom > Zoom.MINIMAL:
        assert line(0.5).endswith(f"[login] zoom {int(zoom)}")
    elif not as_block:
        assert line(0.5) == "  zoom 0"


@pytest.mark.parametrize("lens", [None, lambda kind, payload, zoom: payload["message"]])
def test_a_collapsed_record_marks_a_cut_and_uses_its_whole_row(lens) -> None:
    def render(message: str) -> str:
        payload = {"message": message}
        return row_text(
            record_line_composed(
                NOON,
                "deployment-event",
                payload,
                Zoom.SUMMARY,
                40,
                payload_lens=lens,
                attention_fn=lambda k, p: 0.1,
            ),
            0,
        )

    assert render("abcdefghijklmn") == "· 12:05 deployment-event: abcdefghijklmn"
    assert render("abcdefghijklmno") == "· 12:05 deployment-event: abcdefghijklm…"


@pytest.mark.parametrize(
    ("kind", "payload", "gist"),
    [
        ("decision", {"topic": "store", "message": "use files"}, "store: use files"),
        ("decision", {"message": "use files"}, "use files"),
        ("task", {"name": "ship", "status": "active", "summary": "soon"}, "ship [active] soon"),
        ("exchange", {"prompt": "why", "response": "so"}, "→ why ← so"),
        ("tick", {"name": "n", "status": "ok", "fold": "3 kept"}, "n ok 3 kept"),
        ("custom", {"x": 0, "title": "Hello"}, "Hello"),
        ("custom", {"x": 1, "y": 2, "z": None}, "x=1 y=2"),
    ],
)
def test_the_gist_of_each_kind(kind: str, payload: dict, gist: str) -> None:
    assert lines(record_line(NOON, kind, payload, Zoom.MINIMAL, 60)) == [gist]


# --- many records -----------------------------------------------------------------------

simple = st.dictionaries(st.sampled_from(["message", "output"]), st.text("abc ", max_size=50))


def records_of(times: st.SearchStrategy[datetime]) -> st.SearchStrategy[list]:
    near = times.map(lambda ts: ts.replace(year=2026, month=1, day=ts.day % 3 + 1))
    record = st.tuples(near, st.sampled_from(["log", "a/b", "a/c"]), simple)
    return st.lists(record, max_size=6)


# Naive and aware times do not order, so never in one list.
many = records_of(naive) | records_of(aware)
zoomed_in = st.sampled_from([Zoom.SUMMARY, Zoom.DETAILED, Zoom.FULL])


def stack(rows: list[Block], width: int) -> list[tuple]:
    """The rows of blocks below each other, each inset to end at the right edge."""
    out = []
    for block in rows:
        inset = width - block.width
        out += [(inset, block.row(y)) for y in range(block.height)]
    return out


def body(block: Block, wanted: list[tuple]) -> list[tuple]:
    return [(inset, block.row(y)[inset:]) for y, (inset, _) in enumerate(wanted)]


@given(records=many, zoom=zoomed_in, width=st.integers(3, 80))
def test_a_timeline_is_each_record_once_under_its_day(records, zoom, width) -> None:
    block = record_timeline(records, zoom, width)
    assert block.width == width
    if not records:
        assert lines(block) == [
            "(no records)" if width >= 12 else "(no records)"[: width - 1] + "…"
        ]
        return
    y = 0
    for day in dict.fromkeys(ts.date() for ts, _, _ in records):
        header = lines(vslice(block, y, 1))[0]
        assert header == (f"{day}:" if width >= 11 else f"{day}:"[: width - 1] + "…")
        same_day = [record for record in records if record[0].date() == day]
        wanted = stack([record_line(*record, zoom, width - 2) for record in same_day], width)
        assert body(vslice(block, y + 1, len(wanted)), wanted) == wanted
        y += 1 + len(wanted)
    assert y == block.height


@given(records=many, zoom=zoomed_in, order=st.sampled_from(["alpha", "count", "recent"]))
def test_a_map_counts_each_group_and_shows_its_latest_or_all(records, zoom, order) -> None:
    block = record_map(records, zoom, 80, sort_groups=order, gutter_fn=gutter_lifecycle)
    assert block.width == 80
    if not records:
        assert lines(block) == ["(no records)"]
        return
    counts = re.findall(r"^( +)(\S+) \((\d+)\)$", "\n".join(lines(block)), re.M)
    groups = {kind: [r for r in records if r[1] == kind] for _, kind, _ in records}
    top = {name: int(n) for inset, name, n in counts if len(inset) == 2}
    assert top == {
        name: sum(len(g) for kind, g in groups.items() if kind.split("/")[0] == name)
        for name in {kind.split("/")[0] for kind in groups}
    }
    y, name = 0, ""
    for line in lines(block):
        found = re.fullmatch(r"( +)(\S+) \((\d+)\)", line)
        y += 1
        if not found:
            continue
        name = found[2] if len(found[1]) == 2 else f"a/{found[2]}"
        if name not in groups:
            continue
        group = sorted(groups[name], key=lambda record: record[0])
        assert int(found[3]) == len(group)
        inset = 6 if "/" in name else 4
        wanted = stack(
            [
                record_line_composed(*record, zoom, 80 - inset, gutter_fn=gutter_lifecycle)
                for record in (group[-1:] if zoom == Zoom.SUMMARY else group)
            ],
            80,
        )
        assert body(vslice(block, y, len(wanted)), wanted) == wanted


@given(records=many.filter(len), width=st.integers(1, 40))
def test_the_first_zoom_counts_the_records_or_marks_the_cut(records, width) -> None:
    for block in (
        record_timeline(records, Zoom.MINIMAL, width),
        record_map(records, Zoom.MINIMAL, width),
    ):
        (line,) = lines(block)
        counted = [int(a or b) for a, b in re.findall(r"(?:^|, )(\d+) |\((\d+)\)", line)]
        assert sum(counted) == len(records) or line.endswith("…") or width == 1


def test_groups_come_in_the_order_asked_for() -> None:
    later = NOON + timedelta(hours=1)
    records = [(NOON, "b", {}), (NOON, "b", {}), (later, "c", {}), (NOON, "a", {})]
    orders = {"alpha": "a (1)  b (2)  c (1)", "count": "b (2)  c (1)  a (1)", "recent": "c (1)"}
    for order, start in orders.items():
        assert lines(record_map(records, Zoom.MINIMAL, 40, sort_groups=order))[0].startswith(start)
    by_topic = record_map(
        [(NOON, "log", {"topic": "x"})], Zoom.MINIMAL, 40, group_key=lambda kind, p: p["topic"]
    )
    assert lines(by_topic) == ["x (1)"]


@pytest.mark.parametrize(
    ("draw", "width", "icons", "row"),
    [
        (record_timeline, 3, IconSet(), "  …"),
        (record_timeline, 2, IconSet(), "…"),
        (record_timeline, 1, IconSet(), "…"),
        (record_timeline, 2, ASCII_ICONS, ".."),
        (record_map, 5, IconSet(), "    …"),
        (record_map, 4, IconSet(), "…"),
        (record_map, 3, ASCII_ICONS, "..."),
        (record_map, 2, ASCII_ICONS, ".."),
    ],
)
def test_a_record_with_no_room_beside_its_indent_leaves_one_mark(draw, width, icons, row) -> None:
    with use_icons(icons):
        block = draw([(NOON, "log", {"message": "hello"})], Zoom.SUMMARY, width)
        assert block.width == width
        assert lines(block)[1:2] == [row]
        assert len([line for line in lines(block) if line]) == 2


def test_false_and_zero_are_told_and_what_is_empty_is_not() -> None:
    payload = {"ok": False, "count": 0, "note": "", "more": None, "tags": []}
    assert lines(record_line(NOON, "log", payload, Zoom.SUMMARY, None)) == [
        "12:05 [log] ok=False count=0"
    ]


@pytest.mark.parametrize("score, asked", [(0.0, [Zoom.SUMMARY]), (0.5, [Zoom.FULL])])
def test_a_lens_is_asked_once_for_what_is_shown(score: float, asked: list[Zoom]) -> None:
    seen: list[Zoom] = []

    def lens(kind: str, payload: dict, zoom: Zoom) -> str:
        seen.append(zoom)
        return "X"

    record_line_composed(
        NOON, "a", {}, Zoom.FULL, 40, attention_fn=lambda *_: score, payload_lens=lens
    )
    assert seen == asked
