"""Help as a doc-IR document.

Help *is* a document — a title, a description, a definition list of the command's
own args, and the framework's option groups. So it is built as a ``Doc`` node tree
(``core/doc.py``) and rendered through ``doc_lens``, the same projector the
``painted docs`` command uses. There is no bespoke help renderer: the four help
tiers (compact names → expanded columns → +detail) fall out of the doc-IR
disclosure tier ``eff = depth - min_depth`` (see the doc lens module docstring).

What this dissolves, relative to the old hand-rolled renderer:

* ``HelpData`` / ``HelpGroup`` / ``HelpFlag`` → ``Doc`` / ``Section`` / ``Def``.
* ``help_args_to_flags`` (which dropped ``short`` and jammed ``default`` into a
  string) → ``_args_to_defs``, which keeps the whole term intact.
* the ``min_zoom`` single-int shadow of three-axis ``Fidelity`` → ``min_depth`` +
  the cascade (a group consumes its ``min_depth`` and passes the rest down).
* the ``use_ansi`` bool jammed into the render signature → a Format concern; the
  writer strips styles for plain output, so the doc is always built styled.

``HelpArg`` (the authoring DTO for pre-parsed command args) and ``scan_help_args``
(the quick arg pre-scan) survive — they are inputs to help, not the renderer.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..core.zoom import Zoom
from ..core.doc import Def, Defs, Doc, Node, Prose, Section
from .types import BASE_MODES, Format, OutputMode, Tag, build_parser

if TYPE_CHECKING:
    from .prompts import Prompt


@dataclass(frozen=True)
class HelpArg:
    """Describes a command argument for help rendering.

    For commands that pre-parse their own args before calling run_cli,
    use this to describe those args so they appear in --help output.
    """

    name: str  # "--since" or "vertex"
    description: str = ""
    default: str | None = None
    positional: bool = False


# =============================================================================
# Arg → Def adapters (term kept intact — no lossy downcast)
# =============================================================================


def _arg_def(arg: HelpArg) -> Def:
    """A pre-parsed command arg as a Def. ``default`` becomes a summary suffix."""
    summary = arg.description
    if arg.default is not None:
        suffix = f"(default: {arg.default})"
        summary = f"{summary} {suffix}" if summary else suffix
    return Def(term=arg.name, summary=summary)


def _action_defs(
    parser: argparse.ArgumentParser,
    actions: Sequence[argparse.Action],
    details: Mapping[str, str] = {},
) -> tuple[Def, ...]:
    """Argparse actions as Defs, ``details`` keyed by dest.

    ``%(default)s`` and ``%%`` expand as they would in argparse. A string argparse
    could not expand is shown as written.
    """
    formatter = parser._get_formatter()

    def summary(action: argparse.Action) -> str:
        try:
            return formatter._expand_help(action) if action.help else ""
        except (ValueError, TypeError, KeyError):
            return action.help or ""

    return tuple(
        Def(
            term=", ".join(a.option_strings) or a.dest,
            summary=summary(a),
            detail=details.get(a.dest),
        )
        for a in actions
        if a.help is not argparse.SUPPRESS
    )


def command_defs(
    help_args: Sequence[HelpArg] | None,
    add_args_fn: Callable[[argparse.ArgumentParser], None] | None,
) -> tuple[Def, ...]:
    """The command's own args as Defs, from declared HelpArgs and/or add_args.

    Public so the sibling app_runner can build subcommand help from the same
    adapter (run_cli and run_app share one HelpArg → Def path)."""
    defs: list[Def] = []
    if help_args is not None:
        defs.extend(_arg_def(a) for a in help_args)
    if add_args_fn is not None:
        parser = argparse.ArgumentParser(add_help=False)
        add_args_fn(parser)
        defs.extend(_action_defs(parser, parser._actions))
    return tuple(defs)


# =============================================================================
# Framework flags, read back off the parser (shared by run_cli and run_app)
# =============================================================================


# What help says about a group beyond the parser's own rows: a hint beside the
# heading, and prose revealed at the group's tier 2.
_GROUP_PROSE: dict[str | None, tuple[str, str | None]] = {
    "Layers": ("(named facets)", "Toggleable layers of this view, independent of depth."),
    "Prompts": (
        "(interactive questions)",
        "Answered at a TTY; these flags resolve them non-interactively "
        "(for scripts, CI, and --no-input).",
    ),
    "Zoom": (
        "(what to show)",
        "Controls how much detail is rendered. Stackable: -v for detailed, -vv for full.",
    ),
    "Mode": (
        "(how to deliver)",
        "Delivery mechanism. AUTO selects LIVE for TTY, STATIC for pipes.",
    ),
    "Format": (
        "(serialization)",
        "Output serialization. ANSI is default for TTY, PLAIN for pipes.",
    ),
    "Input": ("(when to ask)", None),
    "Density": (
        "(how much per item)",
        "Budgets applied per value or collection. 0 means unlimited.",
    ),
}

_FLAG_DETAILS = {
    "quiet": "Also implies --static (no animation).",
    "json": "Implies --static.",
    "plain": "Implies --static.",
    "help": "Add -v for more detail.",
}

# App-declared content, not universal grammar: it never steps back behind args.
_CONTENT_GROUPS = ("Layers", "Prompts")


def framework_sections(
    depth: int,
    *,
    modes: Collection[OutputMode] = BASE_MODES,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
    budgets: bool = False,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> list[Node]:
    """The framework's flags as help sections: the groups ``build_parser`` makes of
    the same declarations, in its order and with its help text.

    ``depth`` gates the universal grammar (Zoom, Mode, Format, ...): flags that mean
    the same on every tool, safe to render terse when command args lead. Layers and
    Prompts are the app's own vocabulary and questions, so they render in full at
    default ``--help`` whatever ``depth`` is (docs/PROMPTS_DESIGN.md §12 step 4).
    """
    parser = build_parser(
        modes=modes, tags=tags, depth_aliases=depth_aliases, budgets=budgets, prompts=prompts
    )
    details = _FLAG_DETAILS | {
        t.name.replace("-", "_"): f"Implied at depth {t.implied_at}+."
        for t in tags or ()
        if t.implied_at is not None
    }
    sections: list[Node] = []
    for group in parser._action_groups:
        if not group._group_actions:
            continue
        hint, prose = _GROUP_PROSE.get(group.title, ("", None))
        body: list[Node] = [Prose(prose, min_depth=2)] if prose else []
        body.append(Defs(_action_defs(parser, group._group_actions, details)))
        sections.append(
            Section(
                group.title or "Options",
                body=tuple(body),
                hint=hint,
                min_depth=Zoom.MINIMAL if group.title in _CONTENT_GROUPS else depth,
            )
        )
    return sections


# =============================================================================
# Doc construction
# =============================================================================


def _header(prog: str | None, description: str | None) -> tuple[str | None, list[Node]]:
    """A doc title (prog) and an optional leading description Prose."""
    body: list[Node] = []
    if description:
        first_line = description.strip().split("\n")[0].strip()
        if first_line:
            body.append(Prose(first_line))
    return prog, body


def help_doc(runner) -> Doc:  # runner: CliRunner (avoid import cycle)
    """Build the help document for a ``run_cli`` tool.

    The command's own args (if any) are the primary content and stay expanded;
    the framework groups subordinate to ``min_depth=SUMMARY`` so they collapse to
    a terse line at the default view while the command args lead.
    """
    cmd_defs = command_defs(runner.help_args, runner.add_args)
    # When the command has its own args, the framework options step back one tier.
    framework_depth = Zoom.SUMMARY if cmd_defs else Zoom.MINIMAL

    title, body = _header(runner.prog, runner.description)
    if cmd_defs:
        body.append(Defs(cmd_defs))

    body.extend(
        framework_sections(
            framework_depth,
            modes=runner.modes,
            tags=runner.tags,
            depth_aliases=runner.depth_aliases,
            budgets=runner.budgets,
            prompts=runner.prompts,
        )
    )
    return Doc(title=title, body=tuple(body))


# =============================================================================
# Help arg pre-scan (zoom + format, before the real parse)
# =============================================================================


def scan_help_args(
    args: list[str],
    depth_aliases: Mapping[str, int] | None = None,
) -> tuple[Zoom, Format]:
    """Quick-scan args for zoom and format when --help is present.

    ``depth_aliases`` keeps the help path honest to "an alias is pure
    spelling": ``-h --full`` renders help at the same tier ``-h -vv`` would.
    """
    zoom = Zoom.SUMMARY
    fmt = Format.AUTO
    alias_flags = {f"--{name}": depth for name, depth in (depth_aliases or {}).items()}

    v_count = 0
    for arg in args:
        if arg == "--":
            break
        if re.fullmatch(r"-[hqvi]+", arg):
            v_count += arg.count("v")
            if "q" in arg:
                zoom = Zoom.MINIMAL
        elif arg == "--quiet":
            zoom = Zoom.MINIMAL
        elif arg == "--verbose":
            v_count += 1
        elif arg in alias_flags:
            # Intentional lossy clamp: alias depths are open ints in the spec,
            # but the help path renders at a Zoom rung, so >3 reads as FULL.
            zoom = Zoom(min(max(alias_flags[arg], 0), 3))
        elif arg == "--json":
            fmt = Format.JSON
        elif arg == "--plain":
            fmt = Format.PLAIN

    if zoom == Zoom.SUMMARY and v_count > 0:
        zoom = Zoom.FULL if v_count >= 2 else Zoom.DETAILED

    return zoom, fmt
