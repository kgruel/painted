"""Laws the Gallery showcase claims.

At one focal length perspective is the identity; refs survive the projection;
works run only while seen; the room hangs in itself a finite number of times;
and the next showcase is hung without anybody editing the gallery.
"""

import asyncio
import json
import math
from dataclasses import replace
from pathlib import Path

import pytest

from painted import Block, Cell, Fidelity, Style, resolve_ref, use_refs
from painted._demo_discovery import discover_demos
from painted.capabilities import Capabilities, use_capabilities
from tests.helpers import block_to_text
from tools.capture import import_module_by_path

_ROOT = Path(__file__).resolve().parents[2]
D = import_module_by_path(_ROOT / "demos" / "showcase" / "gallery.py", module_name="_gallery_demo")
import _pixels as P  # noqa: E402  (resolves through the path tests/conftest.py sets)

_COLOR = Capabilities(color=True, glyph=True)
_NAMES = D.collection()


@pytest.fixture(scope="module")
def visit():
    return D._fetch()


def _at(visit, pose):
    return replace(visit, pose=pose)


def test_checkout_invocations_reach_discovery_and_catalog():
    entry = next(d for d in discover_demos() if d.group == "showcase" and d.name == "gallery")
    expected = tuple(
        f"uv run demos/showcase/gallery.py {args}"
        for args in (
            "--live", "--at sandpile", "--live --at fire", "-v", "-vv", "--note", "--json",
        )
    )  # fmt: skip
    assert entry.invocations == expected
    catalog = json.loads((_ROOT / "web/src/generated/catalog.json").read_text())
    published = next(d for d in catalog["demos"] if d["id"] == "showcase/gallery")
    assert published["invocations"] == list(expected)


# --- At the right distance, perspective does nothing ---


@pytest.mark.parametrize("name", _NAMES)
@pytest.mark.parametrize("columns", [98, 101])  # even and odd views centre differently
def test_one_focal_length_away_the_wall_is_the_works_own_block(visit, name, columns):
    slot = _NAMES.index(name)
    with use_capabilities(_COLOR):
        hung = D.shown(name, visit.works[slot].state, len(_NAMES), replace(_COLOR, link=False))
        seen = D.view(_at(visit, D.standing(slot, len(_NAMES))), columns, 30)
    left, top = columns // 2 - hung.width // 2, 15 - hung.height // 2
    for y in range(hung.height):
        for x in range(hung.width):
            cell = seen.row(top + y)[left + x]
            source = hung.row(y)[x]
            assert cell.char == source.char
            assert cell.style == Style(bg="#0c0d12").merge(source.style)
            assert seen.cell_ref(left + x, top + y) == (hung.cell_ref(x, y) or name)


def test_the_identity_holds_without_color_so_a_pipe_can_read_the_wall(visit):
    text = block_to_text(D._render(_at(visit, D.standing(1, len(_NAMES))), Fidelity(), None))
    donut = block_to_text(D.up_close("donut", visit.works[1].state, Fidelity(), 98))
    for line in donut.splitlines():
        assert line.rstrip() in text


def test_from_anywhere_else_the_wall_is_only_pixels(visit):
    """The other half of the claim: text does not survive resampling, so it is
    never copied as if it had."""
    pose = D.standing(1, len(_NAMES))
    with use_capabilities(_COLOR):
        near = D.view(_at(visit, replace(pose, y=pose.y - 6)), 98, 28)
    assert {cell.char for y in range(28) for cell in near.row(y)} == {"▀"}


# --- What a cell refers to survives the trip ---


def test_a_star_seen_at_an_angle_is_still_that_star(visit):
    slot = _NAMES.index("starmap")
    stand = D.standing(slot, len(_NAMES))
    aslant = replace(stand, x=stand.x - 90, y=stand.y + 30, heading=stand.heading + 0.9)
    seen = D.view(_at(visit, aslant), 98, 28)
    hung = D.shown("starmap", visit.works[slot].state, len(_NAMES), Capabilities())
    on_wall = {hung.cell_ref(x, y) for y in range(hung.height) for x in range(hung.width)}
    in_view = {seen.cell_ref(x, y) for y in range(28) for x in range(98)}
    stars = {ref for ref in in_view if ref and ref.startswith("star:")}
    assert stars and stars <= on_wall
    with use_refs(*D.schemes()):
        assert all(resolve_ref(star).startswith("https://en.wikipedia.org/") for star in stars)


def test_pictures_are_clickable_but_only_labels_are_links(visit):
    with use_refs(*D.schemes()):
        assert resolve_ref("sandpile") is None
        assert resolve_ref("demo:sandpile").endswith("/demos/showcase/sandpile.py")
    label = D.caption(_at(visit, D.standing(12, len(_NAMES))), 100)
    assert "demo:sandpile" in {label.cell_ref(x, 0) for x in range(100)}
    assert "Fable" in block_to_text(label)


# --- The gallery hangs in itself ---


def test_copies_of_the_room_end_where_the_pixels_do(visit):
    def copies(pose):
        return D._trace(_at(visit, pose), 98, 56, D.FOCAL)[2]

    def down_the_hall(x):
        return D.Pose(x, D.ACROSS / 2, 0.0)

    count = len(_NAMES)
    assert copies(D.standing(0, count)) == 0  # facing a work, there is no far wall
    assert 1 <= copies(down_the_hall(24)) < copies(D.standing(D.EAST, count))
    # Closer than this each copy would be as big as the last: the true infinite
    # regress, which has to end anyway.
    assert copies(down_the_hall(D.length_of(count) - 2)) <= D._COARSEST + 1


# --- The next one hangs itself ---


def test_a_showcase_the_gallery_never_heard_of_is_hung_last(tmp_path, monkeypatch):
    for name in ("donut", "life", "zoetrope", "_private", "gallery"):
        (tmp_path / f"{name}.py").touch()
    monkeypatch.setattr(D, "__file__", str(tmp_path / "gallery.py"))
    assert D.collection() == ("life", "donut", "zoetrope")


@pytest.mark.parametrize("count", range(1, 18))
def test_every_work_has_a_bay_and_one_more_is_always_empty(count):
    slots = [*range(count + 1), D.EAST, D.WEST]
    for slot in slots:
        assert D.look(D.standing(slot, count), 1, D.FOCAL, count)[0].slot == slot
    beyond = D.standing(count + 1, count)
    assert D.look(beyond, 1, D.FOCAL, count)[0].slot in (D.BARE, D.EAST)


# --- Works run while somebody is looking ---


def test_only_the_works_in_sight_advance():
    async def stand_before_life():
        playing = D.Playing(("life", "donut", "sandpile"))
        await playing.open()
        before = playing.works
        for _ in range(12):
            playing.look(D.standing(0, 3), 98)
            await asyncio.sleep(0.03)
        after = playing.works
        await playing.close()
        return before, after, len(asyncio.all_tasks())

    before, after, tasks = asyncio.run(stand_before_life())
    assert after[0].state.generation > before[0].state.generation
    assert after[1:] == before[1:]
    assert tasks == 1  # nothing left running once the doors close


def test_a_stream_picks_up_where_its_still_left_off():
    async def opening():
        playing = D.Playing(("sandpile", "raymarch"))
        stills = [work.state.frame for work in playing.works]
        await playing.open()
        await playing.close()
        return stills, [work.state.frame for work in playing.works]

    stills, opened = asyncio.run(opening())
    assert opened == stills


# --- The tour ---


def test_the_tour_visits_every_work_and_never_teleports():
    poses = [D.pose_at(frame, _NAMES)[0] for frame in range(D._frames(_NAMES))]
    for slot, name in enumerate(_NAMES):
        assert D.pose_at(D.frame_of(name, _NAMES), _NAMES) == (D.standing(slot, len(_NAMES)), name)
    for a, b in zip(poses, poses[1:]):
        assert math.hypot(a.x - b.x, a.y - b.y) < 16
        assert abs(a.heading - b.heading) < 0.13
        assert 0 < b.x < D.length_of(len(_NAMES)) and 0 < b.y < D.ACROSS


# --- Fidelity and width ---


@pytest.mark.parametrize("width", [0, 1, 8, 12, 41, 80, 100, 133])
def test_width_is_exact(visit, width):
    for depth in range(4):
        assert D._render(visit, Fidelity(depth=depth), width).width == width


def test_eighty_columns_fit_a_24_row_terminal(visit):
    assert D._render(visit, Fidelity(), 80).height + 1 <= 24  # and the live meter's row


@pytest.mark.parametrize(
    "facet, implied_at, evidence",
    [("plan", 2, "11          13"), ("checklist", 3, "12  Interference"), ("stats", 3, "rays 98")],
)
@pytest.mark.parametrize("depth", range(4))
@pytest.mark.parametrize("named", [False, True])
def test_facets_show_when_named_or_implied(visit, facet, implied_at, evidence, depth, named):
    fidelity = Fidelity(depth=depth, visible=frozenset({facet} if named else ()))
    text = block_to_text(D._render(visit, fidelity, None))
    assert (evidence in text) == (named or depth >= implied_at)


# --- Blocks as pixels, both ways ---


def test_half_blocks_survive_the_round_trip():
    pixels = tuple(tuple((x * 40 << 16) | (y * 30 << 8) | 7 for y in range(6)) for x in range(5))
    block = Block(P.cells(pixels, _COLOR), 5)
    assert P.rasterize(block) == pixels


def test_braille_is_read_by_its_dots_and_a_mip_averages():
    white = Style(fg="#ffffff", bg="#000000")
    ((top, bottom),) = P.rasterize(Block([[Cell("⠛", white)]], 1))  # the four upper dots
    assert (top, bottom) == (0xFFFFFF, 0x000000)
    assert P.halve(((0x000000, 0x000000), (0xFEFEFE, 0xFEFEFE))) == ((0x7F7F7F,),)
