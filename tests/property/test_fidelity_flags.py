"""What the flags of a command line ask its renderer to show."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Fidelity, Style, Zoom
from painted.cli import Tag

from tests.cli_run import run
from tests.property.strategies import fewer_examples, nested_data

DEPTH_FLAGS = {"-q": 0, "-v": 2, "-vv": 3, "-vvv": 3, "--brief": 0, "--full": 3, "--forensic": 5}
ALIASES = {"brief": 0, "full": 3, "forensic": 5}


@st.composite
def _tags(draw):
    names = draw(st.lists(st.sampled_from(["raw", "march-stats", "refs", "x2"]), unique=True))
    return [Tag(name, "help", draw(st.none() | st.integers(0, 6))) for name in names]


@fewer_examples
@given(st.data(), _tags(), st.none() | st.sampled_from([*DEPTH_FLAGS]), st.sampled_from(Zoom))
def test_flags_compile_to_what_they_say(data, tags, depth_flag, default):
    named = data.draw(st.lists(st.sampled_from(tags), unique=True) if tags else st.just([]))
    budgets = {
        flag: data.draw(st.none() | st.integers(1, 99)) for flag in ("--max-chars", "--max-lines")
    }
    since = data.draw(st.none() | st.sampled_from(["7d", "-q", "raw"]))
    words = [[f"--{tag.name}"] for tag in named] + [[depth_flag]] * bool(depth_flag)
    words += [[flag, str(n)] for flag, n in budgets.items() if n] + [[f"--since={since}"]] * bool(
        since
    )
    argv = [word for group in data.draw(st.permutations(words)) for word in group]
    seen: dict = {}

    def fetch(ctx):
        seen.update(args={name: ctx.args[name] for name in ctx.args}, zoom=ctx.zoom)

    def renderer(_, fidelity, width):
        seen["fidelity"] = fidelity
        return Block.text("x", Style())

    ran = run(
        argv,
        renderer=renderer,
        fetch=fetch,
        tags=tags,
        depth_aliases=ALIASES,
        budgets=True,
        default_zoom=default,
        add_args=lambda p: p.add_argument("--since"),
    )
    assert (ran.code, ran.err) == (0, "")
    asked: Fidelity = seen["fidelity"]
    assert asked.depth == (DEPTH_FLAGS[depth_flag] if depth_flag else int(default))
    assert seen["zoom"] == min(asked.depth, 3)
    assert (asked.chars or None, asked.lines or None) == tuple(budgets.values())
    for tag in tags:
        implied = tag.implied_at is not None and tag.implied_at <= asked.depth
        assert asked.shows(tag.name) == (tag in named or implied), tag
    assert len(asked.visible) == sum(asked.shows(tag.name) for tag in tags)
    assert seen["args"] == {"since": since}


@fewer_examples
@given(st.integers(-9, 9), _tags())
def test_the_apps_own_hook_has_the_last_word(depth, tags):
    seen = []

    def hook(parsed, compiled):
        seen.append((parsed.verbose, compiled))
        return replace(compiled, depth=depth, visible=frozenset({"extra"}))

    def renderer(data, fidelity, width):
        seen.append(fidelity)
        return Block.text(data, Style())

    ran = run(
        ["-vv"], renderer=renderer, fetch=lambda ctx: ctx.zoom.name, tags=tags, build_fidelity=hook
    )
    (verbose, compiled), rendered = seen
    assert (verbose, compiled.depth) == (2, 3)
    assert compiled.visible == {t.name for t in tags if t.implied_at in (0, 1, 2, 3)}
    assert rendered == Fidelity(depth=depth, visible=frozenset({"extra"}))
    assert ran.out == f"{Zoom(sorted((0, depth, 3))[1]).name}\n"


DEEPER = [["-q"], [], ["-v"], ["-vv"]]


def _words_shown(data):
    return [set(re.findall(r"w\d+w", run(argv, fetch=lambda: data).out)) for argv in DEEPER]


@fewer_examples
@given(nested_data(flat_lists=True))  # test_a_record_in_a_list_is_shown_at_v
def test_more_depth_never_shows_less_of_the_data(data):
    shown = _words_shown(data)
    for less, more in zip(shown, shown[1:], strict=False):
        assert less <= more
    assert shown[-1] == set(re.findall(r"w\d+w", repr(data)))


@pytest.mark.xfail(strict=True, reason="-v prints `w1w: dict[1]`; no flag prints its value")
def test_a_record_in_a_list_is_shown_at_v():
    _, default, detailed, _ = _words_shown({"w1w": [{"w2w": "w3w"}]})
    assert default <= detailed


@fewer_examples
@given(_tags(), st.booleans())
def test_more_depth_never_shows_less_help(tags, app_args):
    def add_args(parser):
        parser.add_argument("file", help="Input file")
        parser.add_argument("--since", help="How far back")

    def words(*argv):
        ran = run(
            ["-h", *argv],
            fetch=lambda: 1,
            renderer=lambda *_: Block.text("", Style()),
            tags=tags,
            depth_aliases=ALIASES,
            add_args=add_args if app_args else None,
            env={"COLUMNS": "200"},
        )
        return set(re.findall(r"[\w-]+", ran.out))

    shown = [words(*argv) for argv in DEEPER]
    for less, more in zip(shown, shown[1:], strict=False):
        assert less <= more
    assert shown[0] < shown[-1]
    assert [
        words(flag) for flag in ("--quiet", "--brief", "--verbose", "--full", "--forensic")
    ] == [
        shown[0],
        shown[0],
        shown[2],
        shown[3],
        shown[3],
    ]
