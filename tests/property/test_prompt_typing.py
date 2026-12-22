"""What a person types at a prompt, and what is made of it."""

from __future__ import annotations

import re
import unicodedata

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from painted import Block, Style
from painted.cli import Confirm, Danger, Input, Select

from tests.cli_run import INTERRUPTED, run, text
from tests.property.strategies import fewer_examples
from tests.vt import Terminal

_CHARS = st.characters(codec="utf-8", categories=["L", "M", "N", "P", "S"]) | st.just(" ")
_WORDS = st.text(_CHARS, min_size=1, max_size=8)

AT_LINE = {"stdin": "dumb terminal", "at": "?"}
AT_KEYS = {"stdin": "terminal", "stderr": "terminal", "at": "?"}


def _ask(prompt, typed="", argv=(), **streams):
    return run(
        argv,
        typed=typed,
        renderer=lambda data, fidelity, width: Block.text(repr(data), Style()),
        fetch=lambda ctx: ctx.ask(prompt.name),
        prompts=[prompt],
        **streams,
    )


@st.composite
def _attempts(draw):
    """A challenge, and something like it."""
    challenge = draw(_WORDS.filter(str.strip))
    near = [
        challenge,
        f" {challenge}",
        f"{challenge} ",
        challenge.strip(),
        challenge.swapcase(),
        challenge[:-1],
        challenge * 2,
        unicodedata.normalize("NFD", challenge),
        unicodedata.normalize("NFC", challenge),
        "",
        "y",
    ]
    return challenge, draw(st.sampled_from(near) | _WORDS)


@fewer_examples
@given(_attempts())
@example(("prod", "  prod "))
def test_only_the_exact_challenge_approves(typed):
    challenge, attempt = typed
    prompt = Confirm("wipe", "Wipe?", danger=Danger.HARD, challenge=challenge)
    approved = attempt == challenge

    flag = _ask(prompt, argv=[f"--wipe={attempt}"])
    assert (flag.code, flag.out) == ((0, "True\n") if approved else (1, ""))
    assert approved or "does not match" in flag.err

    assert _ask(prompt, argv=["--no-wipe"]).out == "False\n"

    line = _ask(prompt, f"{attempt}\n{challenge}\n", **AT_LINE)
    assert (line.code, line.out) == (0, f"{approved}\n")
    assert line.unread == f"{challenge}\n"  # a wrong one isn't asked again
    assert ("nothing done" in line.err) == (not approved)

    keys = _ask(prompt, f"{attempt}\r", **AT_KEYS)
    assert (keys.code, keys.out) == (0, f"{approved}\n")


# A prompt, what answers it, and what doesn't: as lines, and as single keys.
_HOME = "\x1b[H"
ASKED_AGAIN = {
    "confirm": (
        Confirm("it", "Go?"),
        ({"y": True, " YES ": True, "n": False, "No": False}, ["", " ", "maybe", "1", "yy"]),
        ({"y": True, "Y": True, "n": False}, ["\r", " ", "1", "\x1b[A"]),
    ),
    "soft": (
        Confirm("it", "Go?", danger=Danger.SOFT),
        ({"y": True, "n": False}, ["", "yep"]),
        ({"y": True, "n": False}, ["\r", "x"]),
    ),
    "select": (
        Select("it", "Which?", values=("a", "b", "c")),
        ({"1": "a", " 2": "b", "3 ": "c"}, ["", "0", "4", "a", "-1", "1.0", "²"]),
        ({f"{_HOME}\r": "a", f"{_HOME}jk\x1b[B\r": "b", "\x1b[Fjk\x1b[Bk\r": "b"}, ["x", "5"]),
    ),
    "number": (
        Input("it", "How many?", parse=int),
        ({"7": 7, " 08 ": 8}, ["", "x", "7.5"]),
        ({"7\r": 7, "8\r": 8}, ["x\r\x7f", "-\r\x7f"]),
    ),
}


@pytest.mark.parametrize("single_keys", [True, False])
@pytest.mark.parametrize("name", ASKED_AGAIN)
def test_what_is_no_answer_is_asked_again(name, single_keys):
    prompt, *ways = ASKED_AGAIN[name]
    answers, junk = ways[single_keys]
    for wrong in ([], *([each] for each in junk), junk):
        for right, answer in answers.items():
            if single_keys:
                ran = _ask(prompt, "".join([*wrong, right]), **AT_KEYS)
            else:
                lines = [*wrong, right, "left"]
                ran = _ask(prompt, "".join(f"{line}\n" for line in lines), **AT_LINE)
                assert ran.unread == "left\n"
                assert ran.err.count("⚠") == len(wrong), "each is told what was wrong"
            assert (ran.code, ran.out) == (0, f"{answer!r}\n"), (wrong, right)


_EDITS = {"\x1b[D": "left", "\x1b[C": "right", "\x1b[H": "home", "\x1b[F": "end"}
_EDITS |= {"\x7f": "backspace", "\x1b[3~": "delete", "\x1b[5~": "page up", "\t": "tab"}


@fewer_examples
@given(st.lists(_CHARS | st.sampled_from([*_EDITS]), max_size=12), st.booleans())
def test_a_line_is_edited_as_anywhere_else(keys, dangerous):
    before, after = "", ""  # the cursor
    for key in keys:
        match _EDITS.get(key):
            case "left":
                before, after = before[:-1], before[-1:] + after
            case "right":
                before, after = before + after[:1], after[1:]
            case "home":
                before, after = "", before + after
            case "end":
                before, after = before + after, ""
            case "backspace":
                before = before[:-1]
            case "delete":
                after = after[1:]
            case None:
                before += key
    typed = before + after
    if dangerous:
        prompt = Confirm("it", "Go?", danger=Danger.HARD, challenge=typed.strip() and typed or "x")
        want = bool(typed.strip())
    else:
        prompt, want = Input("it", "Go?"), typed
    assert _ask(prompt, "".join(keys) + "\r", **AT_KEYS).out == f"{want!r}\n"


PROMPTS = [
    Confirm("it", "Go?", default=True),
    Confirm("it", "Go?", danger=Danger.HARD, challenge="x"),
    Select("it", "Which?", values=("a", "b"), default="a"),
    Input("it", "Name?", default="bob"),
]


@fewer_examples
@given(st.sampled_from(PROMPTS), st.sampled_from(["\x04", "x\x04"]))
def test_the_end_of_input_is_no_answer(prompt, keys):
    assert (_ask(prompt, "", **AT_LINE).code, _ask(prompt, keys, **AT_KEYS).code) == (
        INTERRUPTED,
        INTERRUPTED,
    )


@fewer_examples
@given(st.integers(12, 60), st.integers(0, 90), st.integers(1, 14), st.sampled_from("jk"))
def test_an_answered_question_leaves_one_line(columns, length, choices, move):
    """Every frame fits the terminal, however long the question, and all of it is cleared.
    The line is printed whole, so a narrow terminal wraps it like any other."""
    question = "?" + "x" * length
    prompt = Select("it", question, values=tuple(f"choice-{n}" for n in range(choices)))
    ran = _ask(prompt, move * 3 + "\r", **AT_KEYS, env={"COLUMNS": str(columns)})
    drawn, done, record = ran.err.rpartition("\x1b[?25h")
    screen = Terminal(columns, 24)
    screen.feed(drawn + done)
    assert not any(screen.screen) and not screen.scrollback
    assert re.fullmatch(r"✓ it: choice-\d+\n", text(record))


@fewer_examples
@given(st.sampled_from(PROMPTS), st.booleans(), st.sampled_from(["\x1b[2J", "\x07", "\x9b1m"]))
def test_a_question_cannot_drive_the_terminal(prompt, single_keys, hostile):
    asked = type(prompt)(**{**prompt.__dict__, "question": f"Go?{hostile}"})
    if single_keys:
        ran = _ask(asked, "\r", **AT_KEYS)
    else:
        ran = _ask(asked, "\n", **AT_LINE)
        assert "\x1b" not in ran.err
    assert ran.code == 0 and hostile not in ran.err and "Go?" in text(ran.err)
