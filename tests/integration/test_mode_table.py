"""What each command line does, against the tables of ``docs/MODE_RESOLUTION.md``."""

from __future__ import annotations

import itertools
import json
import re

from painted import Block, Style
from painted.cli import OutputMode

from tests.cli_run import colours, run, text

# "*" is anything. One row fits each command line, and no two rows fit the same one.
RUNS_AS = """
asked      format   depth   stdout    keys  | runs as
--static   *        *       *         *     | static
--live     *        *       *         *     | live
-i         *        *       pipe      *     | live
-i         *        *       terminal  no    | live
-i         --plain  *       terminal  yes   | live
-i         text     *       terminal  yes   | interactive
-i         --json   *       terminal  yes   | interactive
nothing    --json   *       *         *     | static
nothing    --plain  *       *         *     | static
nothing    text     least   *         *     | static
nothing    text     more    pipe      *     | static
nothing    text     more    terminal  *     | the default
"""

# How a mode reaches the person, by the command's stream. Without ANSI all are printed.
REACHES = """
runs as      stream   | source  delivery
static       *        | fetch   printed
live         no       | fetch   printed
live         inplace  | stream  in place
live         surface  | stream  screen
interactive  no       | fetch   screen
interactive  inplace  | stream  in place
interactive  surface  | stream  screen
"""

ASKED = {"nothing": [], "--static": ["--static"], "--live": ["--live"], "-i": ["-i"]}
FORMATS = {"text": [[]], "--json": [["--json"], ["--json", "--plain"]], "--plain": [["--plain"]]}
DEPTHS = {"more": [[]], "least": [["-q"], ["--brief"]]}


def _look_up(table: str, *facts: str) -> list[str]:
    found = []
    for row in table.strip().splitlines()[1:]:
        conditions, answer = (re.split(r"\s{2,}", half.strip()) for half in row.split("|"))
        if all(want in ("*", fact) for want, fact in zip(conditions, facts, strict=True)):
            found.append(answer)
    assert len(found) == 1, (facts, found)
    return found[0]


async def _stream(ctx):
    yield {"from": "stream", "mode": ctx.mode.value}


def _render(data, fidelity, width):
    return Block.text(f"{data['from']} {data['mode']}", Style(fg="red"))


def _expected(asked, fmt, depth, stdout, keys, stream, default) -> tuple:
    if asked == "--live" and stream == "no":
        return ("refused",)
    (mode,) = _look_up(RUNS_AS, asked, fmt, depth, stdout, keys)
    if mode == "the default":
        mode = "live" if default == "interactive" and keys == "no" else default
    if fmt == "--json":
        return ("fetch", "json", asked != "-i" and mode)
    source, delivery = _look_up(REACHES, mode, stream)
    ansi = stdout == "terminal" and fmt == "text"
    return (source, delivery if ansi else "printed", asked != "-i" and mode, ansi)


def _observed(asked, fmt, flags, stdout, keys, stream, default) -> tuple:
    declared = {} if stream == "no" else {"fetch_stream": _stream, "live_delivery": stream}
    ran = run(
        [*ASKED[asked], *flags],
        stdin="terminal" if keys == "yes" else "pipe",
        stdout=stdout,
        typed="q",
        renderer=_render,
        fetch=lambda ctx: {"from": "fetch", "mode": ctx.mode.value},
        depth_aliases={"brief": 0},
        default_mode=OutputMode(default),
        **declared,
    )
    if ran.code == 2:
        assert ran.out == "" and "unrecognized arguments: --live" in ran.err
        return ("refused",)
    assert (ran.code, ran.err) == (0, "")
    if fmt == "--json":
        data = json.loads(ran.out)
        return (data["from"], "json", asked != "-i" and data["mode"])
    source, mode = text(ran.out).replace("q quit  ? keys", "").split()[-2:]
    return (source, ran.delivery, asked != "-i" and mode, bool(colours(ran.out)))


def test_every_command_line_does_what_the_table_says():
    wrong = {}
    for case in itertools.product(
        ASKED,
        FORMATS,
        DEPTHS,
        ("terminal", "pipe"),
        ("yes", "no"),
        ("no", "inplace", "surface"),
        ("live", "static", "interactive"),
    ):
        asked, fmt, depth, *rest = case
        expected = _expected(*case)
        for how_format, how_deep in itertools.product(FORMATS[fmt], DEPTHS[depth]):
            flags = [*how_format, *how_deep]
            observed = _observed(asked, fmt, flags, *rest)
            if observed != expected:
                wrong[*case, *flags] = f"{observed}, not {expected}"
    assert not wrong, "\n".join(f"{case}: {what}" for case, what in wrong.items())
