"""Where a prompt's answer comes from: the flag, then the person, then the default. With
none of them it is refused, naming the flag. ``docs/PROMPTS_DESIGN.md`` section 3."""

from __future__ import annotations

import itertools
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from painted import Block, Role, Span, Style
from painted.cli import CliContext, Confirm, Danger, Fidelity, Input, OutputMode, Select
from painted.cli._prompt_line import _render
from painted.core.errors import ContractError
from painted.vocabulary import Vocabulary

from tests.cli_run import colours, run, text

ASKED = "Which one?"
SCOPES = Vocabulary(
    "scopes",
    values=("a", "b", "c"),
    roles={v: Role(f"role-{v}", Style(underline=True)) for v in "abc"},
)


@dataclass(frozen=True)
class Question:
    """A declaration, and an answer from each source."""

    shape: Callable[..., Any]
    declared: dict[str, Any]
    flag: tuple[list[str], object]
    typed: tuple[str, str, object]  # as a line, as single keys, the answer
    default: tuple[object, object] | None = None
    flags: tuple[str, ...] = ("`--it`",)

    def make(self, with_default: bool) -> Any:
        extra = {"default": self.default[0]} if with_default and self.default else {}
        return self.shape("it", ASKED, **self.declared, **extra)


YES_NO = {"typed": ("y\n", "y", True), "flags": ("`--it`", "`--no-it`")}
PICK = {"flag": (["--it", "a"], "a"), "typed": ("2\n", "\x1b[Hj\r", "b")}
WRITE = {"flag": (["--it=1"], "1"), "typed": ("2\n", "2\r", "2")}
QUESTIONS = {
    "confirm": Question(Confirm, {}, (["--no-it"], False), default=(False, False), **YES_NO),
    "confirm, soft": Question(Confirm, {"danger": Danger.SOFT}, (["--no-it"], False), **YES_NO),
    "confirm, hard": Question(
        Confirm,
        {"danger": Danger.HARD, "challenge": "win-1"},
        (["--it", "win-1"], True),
        typed=("win-1\n", "win-1\r", True),
        flags=("`--it`", "`--no-it`"),
    ),
    "select": Question(Select, {"values": ("a", "b", "c")}, default=("c", "c"), **PICK),
    "select, vocabulary": Question(Select, {"vocabulary": SCOPES}, default=("c", "c"), **PICK),
    "select, soft": Question(Select, {"values": ("a", "b", "c"), "danger": Danger.SOFT}, **PICK),
    "select, one choice": Question(
        Select,
        {"values": ("a",)},
        (["--it", "a"], "a"),
        typed=("1\n", "\r", "a"),
        default=("a", "a"),
    ),
    "input": Question(Input, {}, default=("3", "3"), **WRITE),
    "input, soft": Question(Input, {"danger": Danger.SOFT}, **WRITE),
    "input, parsed": Question(
        Input, {"parse": int}, (["--it=1"], 1), ("2\n", "2\r", 2), default=("3", 3)
    ),
    "input, parsed to None": Question(
        Input, {"parse": lambda s: None}, (["--it=1"], None), ("2\n", "2\r", None), ("3", None)
    ),
}


def _record(answer: object, note: str) -> str:
    spelled = {True: "yes", False: "no"}[answer] if isinstance(answer, bool) else str(answer)
    return f"✓ it: {spelled}{note}\n"


def _cases():
    for name, question in QUESTIONS.items():
        for case in itertools.product(
            ("declared", "at runtime"),
            (True, False),  # the flag is given
            (True, False),  # a default is declared
            ("terminal", "dumb terminal", "pipe", "none"),
            ("terminal", "pipe"),
            ([], ["--no-input"]),
            ([], ["--json"], ["--json", "--plain"]),
        ):
            where, by_flag, by_default, stdin, *rest = case
            if (by_flag and where == "at runtime") or (by_default and not question.default):
                continue
            if stdin == "none" and rest != ["pipe", [], []]:
                continue
            yield (name, *case)


def _check(name, where, by_flag, by_default, stdin, stderr, no_input, fmt) -> None:
    question = QUESTIONS[name]
    prompt = question.make(by_default)
    declared = where == "declared"
    single_keys = (stdin, stderr) == ("terminal", "terminal") and "--plain" not in fmt
    line, keys, by_person = question.typed
    sources = {
        "flag": (by_flag, question.flag[1]),
        "person": ("terminal" in stdin and not no_input, by_person),
        "default": (by_default, question.default and question.default[1]),
        "only choice": (name == "select, one choice" and not declared, "a"),
        "nobody": (True, None),
    }
    source, answer = next((s, answer) for s, (has, answer) in sources.items() if has)

    def fetch(ctx):
        first = ctx.ask("it" if declared else prompt)
        assert ctx.ask("it" if declared else prompt) is first
        assert "it" not in ctx.args
        return {"answer": first}

    ran = run(
        [*(question.flag[0] if by_flag else []), *no_input, *fmt],
        stdin=stdin,
        stderr=stderr,
        typed=keys if single_keys else line,
        at=ASKED,
        renderer=lambda data, fidelity, width: Block.text(f"drawn {json.dumps(data)}", Style()),
        fetch=fetch,
        prompts=[prompt] if declared else [],
    )
    told = text(ran.err)
    if source == "nobody":
        assert (ran.code, ran.out) == (1, "")
        why = "--no-input was given" if "terminal" in stdin else "stdin is not a terminal"
        assert why in told
        assert all(way in told for way in (question.flags if declared else ("'it'", "default=")))
    else:
        drawn = "" if "--json" in fmt else "drawn "
        assert (ran.code, ran.out) == (0, f"{drawn}{json.dumps({'answer': answer})}\n")
    if source == "flag":
        assert told == ""
    elif source in ("default", "only choice"):
        assert told == _record(answer, f" ({source})")
    elif source == "person":
        assert ASKED in told and told.endswith(_record(answer, ""))
        assert told.count("✓") == 1

    assert ("\x1b[?25l" in ran.err) == (source == "person" and single_keys)
    styled = told != "" and stderr == "terminal" and "--plain" not in fmt
    assert ("\x1b[" in ran.err) == styled
    if name == "select, vocabulary" and styled and source != "nobody":
        assert "\x1b[4m" in ran.err.splitlines()[-1]  # the answer wears its mark
    if stdin == "pipe":
        assert ran.unread == line  # what is piped in is data


def test_the_answer_is_the_first_source_that_has_one():
    wrong = {}
    for case in _cases():
        try:
            _check(*case)
        except AssertionError as exc:
            wrong[repr(case)] = str(exc).splitlines()[0]
    assert not wrong, "\n".join(f"{case}: {what}" for case, what in wrong.items())


HARD = Confirm("it", ASKED, danger=Danger.HARD, challenge="win-1")


@pytest.mark.parametrize(
    "prompt, line, keys",
    [
        (Confirm("it", ASKED), "[y/n]", "[y/n]"),
        (Confirm("it", ASKED, default=True), "[Y/n]", "[Y/n]"),
        (Confirm("it", ASKED, default=False), "[y/N]", "[y/N]"),
        (HARD, "Type win-1 to proceed", "type win-1 to proceed"),
        (Select("it", ASKED, values=("a", "b")), "1) a 2) b Enter 1-2:", "▸ a b"),
        (
            Select("it", ASKED, values=("a", "b"), default="b"),
            "1) a 2) b (default) Enter 1-2 [2]:",
            "a ▸ b (default)",
        ),
        (Input("it", ASKED, default="bob"), f"{ASKED} [bob]:", f"{ASKED} [bob]:"),
    ],
    ids=["y or n", "yes", "no", "challenge", "select", "select, default", "input"],
)
def test_the_question_shows_what_answers_it(prompt, line, keys):
    for stderr, offer, typed in (("pipe", line, "\x04"), ("terminal", keys, "\x04")):
        ran = run(
            [],
            stdin="terminal",
            stderr=stderr,
            typed=typed,
            at=ASKED,
            fetch=lambda ctx: ctx.ask("it"),
            prompts=[prompt],
        )
        shown = " ".join(text(ran.err).split())
        assert ASKED in shown and offer in shown


@pytest.mark.parametrize("stdin", ["terminal", "dumb terminal"])
def test_no_color_is_decided_before_the_question(stdin):
    for at_first in ("1", ""):

        def fetch(ctx):
            os.environ["NO_COLOR"] = "" if at_first else "1"
            return ctx.ask("it")

        ran = run(
            [],
            stdin=stdin,
            stderr="terminal",
            typed="nope\n" if stdin == "dumb terminal" else "\r",
            at=ASKED,
            env={"NO_COLOR": at_first},
            fetch=fetch,
            prompts=[HARD],
        )
        assert text(ran.err).endswith("✓ it: no\n")
        assert bool(colours(ran.err)) == (not at_first)


def test_a_prompt_prints_what_cells_would_show():
    spans = (Span("Go\x1b[2J\u202e"), Span("\u0301\u200b?"))
    assert _render(spans, None) == "Go [2J\u0301?"


def test_a_name_asked_for_is_one_that_was_declared():
    def told(asked):
        ran = run(["--it"], fetch=lambda ctx: ctx.ask(asked), prompts=[Confirm("it", ASKED)])
        assert (ran.code, ran.out) == (1, "")
        return " ".join(ran.err.split())

    assert "no prompt named 'nope'" in told("nope") and "['it']" in told("nope")
    assert "already declared at parse time" in told(Select("it", ASKED, values=("a",)))


def test_a_context_of_the_apps_own_making_asks_nobody():
    ctx = CliContext(Fidelity(), OutputMode.STATIC, False, True, 80, 24, stdin_is_tty=True)
    assert ctx.ask(Confirm("it", ASKED, default=True)) is True
    with pytest.raises(ContractError, match="'other'"):
        ctx.ask(Confirm("other", ASKED))


@pytest.mark.parametrize("prompt, keys", [(Confirm("it", ASKED), "y"), (HARD, "\x04")])
def test_an_error_on_the_way_out_still_gives_the_keyboard_back(prompt, keys):
    """``run`` checks that it was, and that the cursor is shown."""

    def fetch(ctx):
        write, left = sys.stderr.write, ["the clear"]

        def broken(written):
            if "\x1b[2K" in written and left:
                raise OSError(left.pop())
            return write(written)

        sys.stderr.write = broken  # type: ignore[method-assign]
        return ctx.ask("it")

    ran = run(
        [], stdin="terminal", stderr="terminal", typed=keys, at=ASKED, fetch=fetch, prompts=[prompt]
    )
    assert (ran.code, text(ran.err).endswith("the clear\n")) == (1, True)
