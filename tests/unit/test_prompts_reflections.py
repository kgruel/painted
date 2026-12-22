"""Slice 4 — the reflections beyond parse (docs/PROMPTS_DESIGN.md §12 step 4).

Two deliverables, one theme: a declared prompt is real argparse grammar, so
everything that already reads a parser's actions reads a prompt's for free.

* The run_app mirror — ``AppCommand.prompts`` (§6's "run_app mirrors the
  declaration" paragraph): the same collision rules ``build_parser`` enforces
  for a single ``run_cli``, at construction and at first real parse build.
* Help (the second reflection) — a prompt's flag(s) render in both plain
  ``run_cli``'s own ``-h`` and ``AppRunner``'s intercepted subcommand help,
  built the same way ``add_args`` already is: register on a throwaway parser,
  walk it, project to ``Def`` — no new help machinery.

Completion of a prompt's flags is pinned in ``tests/integration/test_app_parser.py``.
"""

from __future__ import annotations

import pytest

from painted import Block, Style
from painted.cli import (
    AppCommand,
    Confirm,
    Danger,
    Input,
    Select,
    app_parser,
    Tag,
    build_parser,
    run_app,
    run_cli,
)
from painted.cli.help import framework_sections
from painted.core.doc import Defs, Section
from painted.core.errors import DeclarationError
from painted.vocabulary import Vocabulary


def _section_headings(nodes):
    return [n.heading for n in nodes if isinstance(n, Section)]


def _terms(section: Section) -> list[str]:
    return [d.term for defs in section.body if isinstance(defs, Defs) for d in defs.items]


def _render(data, _fidelity, _width):
    return Block.text(str(data), Style())


# =============================================================================
# 1. The run_app mirror — AppCommand.prompts
# =============================================================================


class TestAppCommandPromptsMirror:
    def test_prompts_field_coerced_to_tuple(self):
        cmd = AppCommand("go", "Go", handler=lambda argv: 0, prompts=[Confirm("force", "Force?")])
        assert isinstance(cmd.prompts, tuple)

    def test_prompt_colliding_with_framework_flag_raises_at_construction(self):
        with pytest.raises(DeclarationError, match="collides"):
            AppCommand("go", "Go", handler=lambda argv: 0, prompts=[Confirm("input", "Force?")])

    def test_prompt_colliding_with_tag_raises_at_construction(self):
        with pytest.raises(DeclarationError, match="collides"):
            AppCommand(
                "go",
                "Go",
                handler=lambda argv: 0,
                tags=[Tag("scope", "the scope")],
                prompts=[Select("scope", "Which?", values=("a", "b"))],
            )

    def test_two_prompts_same_name_collide_at_construction(self):
        with pytest.raises(DeclarationError, match="collides"):
            AppCommand(
                "go",
                "Go",
                handler=lambda argv: 0,
                prompts=[Select("s", "a", values=("x",)), Input("s", "b")],
            )

    def test_prompt_construction_rules_still_apply(self):
        # AppCommand doesn't re-validate a Prompt's own construction rules —
        # they already fired at Prompt.__post_init__, before the AppCommand
        # ever sees the object. Confirming the plumbing doesn't swallow them.
        with pytest.raises(DeclarationError, match="Confirm-only"):
            AppCommand(
                "go",
                "Go",
                handler=lambda argv: 0,
                prompts=[Select("s", "q", values=("a",), danger=Danger.HARD)],
            )

    def test_add_args_prompt_dest_collision_surfaces_when_parser_is_built(self):
        # AppCommand construction alone doesn't build a real parser (mirrors
        # tags' existing behavior: TestAddArgsDestCollision in
        # test_tag_grammar.py is a run_cli-level test for the identical
        # reason) — the collision surfaces the first time a real parser is
        # built from the declarations. app_parser is that moment at the app
        # level: the same declarations run_cli itself parses.
        cmd = AppCommand(
            "go",
            "Go",
            handler=lambda argv: 0,
            prompts=[Select("scope", "Which?", values=("a", "b"))],
            add_args=lambda p: p.add_argument("--other", dest="scope"),
        )
        with pytest.raises(DeclarationError, match="collides"):
            app_parser([cmd], prog="myapp")


# =============================================================================
# 2. Help — the second reflection
# =============================================================================


class TestFrameworkSectionsPrompts:
    def test_prompts_section_when_declared(self):
        sections = framework_sections(0, prompts=[Confirm("force", "Force?")])
        assert "Prompts" in _section_headings(sections)

    def test_no_prompts_section_without_prompts(self):
        assert "Prompts" not in _section_headings(framework_sections(0))

    def test_prompts_leads_and_never_steps_back(self):
        # Prompts is app-declared content, like Layers: it renders first and
        # stays at MINIMAL even when the universal grammar steps back (depth=1).
        sections = framework_sections(1, prompts=[Confirm("force", "Force?")])
        headings = _section_headings(sections)
        assert headings[0] == "Prompts"
        prompts_section = next(
            n for n in sections if isinstance(n, Section) and n.heading == "Prompts"
        )
        assert prompts_section.min_depth == 0

    def test_layers_leads_prompts_when_both_declared(self):
        sections = framework_sections(
            0, tags=[Tag("stats", "x")], prompts=[Confirm("force", "Force?")]
        )
        headings = _section_headings(sections)
        assert headings[:2] == ["Layers", "Prompts"]

    def test_confirm_boolean_pair_is_one_row(self):
        sections = framework_sections(0, prompts=[Confirm("force", "Force overwrite?")])
        section = next(n for n in sections if isinstance(n, Section) and n.heading == "Prompts")
        assert _terms(section) == ["--force, --no-force"]

    def test_select_row_shows_question_as_summary(self):
        sections = framework_sections(
            0, prompts=[Select("scope", "Which store?", values=("local", "all"))]
        )
        section = next(n for n in sections if isinstance(n, Section) and n.heading == "Prompts")
        assert section.body
        defs = next(n for n in section.body if isinstance(n, Defs))
        row = next(d for d in defs.items if d.term == "--scope")
        assert row.summary == "Which store?"

    def test_hard_confirm_shows_two_asymmetric_rows(self):
        # HARD registers two distinct argparse actions (a value-carrying yes,
        # a bare no) — two actions, so two rows, honestly
        # reflecting the asymmetry rather than collapsing it like the boolean
        # pair (which really is one action).
        sections = framework_sections(
            0,
            prompts=[
                Confirm("reseal", "Re-seal the window?", danger=Danger.HARD, challenge="win-1")
            ],
        )
        section = next(n for n in sections if isinstance(n, Section) and n.heading == "Prompts")
        terms = _terms(section)
        assert "--reseal" in terms
        assert "--no-reseal" in terms
        defs = next(n for n in section.body if isinstance(n, Defs))
        yes_row = next(d for d in defs.items if d.term == "--reseal")
        # The help text names the ceremony without leaking the challenge value.
        assert "type the challenge" in yes_row.summary
        assert "win-1" not in yes_row.summary


class TestRunCliHelpRendersPrompts:
    def test_confirm_and_select_flags_render(self, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdout.isatty", lambda: False)
        result = run_cli(
            ["--help"],
            renderer=_render,
            fetch=lambda: "ok",
            prog="myapp",
            prompts=[
                Confirm("force", "Force overwrite?"),
                Select("scope", "Which store?", values=("local", "all")),
            ],
        )
        assert result == 0
        out = capsys.readouterr().out
        assert "Prompts" in out
        assert "--force" in out
        assert "--scope" in out
        assert "Force overwrite?" in out


class TestAppSubcommandHelpRendersPrompts:
    def test_declared_prompts_render_in_intercepted_help(self, capsys, monkeypatch):
        from painted.cli import HelpArg

        monkeypatch.setattr("sys.stdout.isatty", lambda: False)
        cmd = AppCommand(
            "reseal",
            "Reseal the window",
            handler=lambda argv: 0,
            help_args=[HelpArg("--dry-run", "preview only")],
            prompts=[
                Confirm("force", "Force reseal?"),
                Select("scope", "Which window?", values=("a", "b")),
            ],
        )
        assert run_app(["reseal", "-h"], [cmd], prog="myapp") == 0
        out = capsys.readouterr().out
        assert "Prompts" in out
        assert "--force" in out
        assert "--scope" in out
        assert "Force reseal?" in out

    def test_prompt_only_command_intercepts_help(self, capsys, monkeypatch):
        # prompts as the ONLY declaration mirror still intercepts -h: the
        # mirror exists exactly for the surfaces that never run the handler
        # (§12 step 4) — without interception the declared flag would be
        # invisible to help whenever the handler is opaque.
        monkeypatch.setattr("sys.stdout.isatty", lambda: False)
        cmd = AppCommand(
            "go",
            "Go",
            handler=lambda argv: 17,  # sentinel exit — interception must not run this
            prompts=[Confirm("force", "Force?")],
        )
        assert run_app(["go", "-h"], [cmd], prog="myapp") == 0
        out = capsys.readouterr().out
        assert "Prompts" in out
        assert "--force" in out
        assert "Force?" in out
