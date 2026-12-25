"""AppRunner: app-level command routing through painted.

Mirrors the CliRunner + run_cli pattern one level up. CliRunner handles
a single command with zoom/mode/format; AppRunner routes between multiple
commands and renders top-level help through painted.

Usage:
    from painted.cli import run_app, AppCommand

    commands = [
        AppCommand("status", "Show store status", _run_status),
        AppCommand("log", "Show recent facts", _run_log),
    ]
    run_app(sys.argv[1:], commands, prog="myapp")
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..core.errors import DeclarationError
from ._closed_pipe import quiet_when_closed
from .types import (
    BASE_MODES,
    Format,
    Tag,
    Zoom,
    check_declarations,
    help_requested,
    populate_parser,
)

if TYPE_CHECKING:
    from ..core.block import Block
    from ..core.doc import Doc, Node
    from .help import HelpArg
    from .prompts import Prompt

# core.doc and .help are imported lazily inside the render methods below, never
# at module top: declaring commands and building app_parser must not pull the
# renderer, because a TAB press pays for whatever they load. The render path pays the import only
# when -h / no-args actually renders help — mirroring how _render_doc already
# defers core.fidelity.


def _render_doc(doc: Doc, zoom: Zoom, width: int) -> "Block":
    """Project a help Doc to a Block at the given zoom (Format strips styles)."""
    from ..core.doc import doc_lens
    from ..core.fidelity import Fidelity

    return doc_lens(doc, fidelity=Fidelity(depth=int(zoom)), width=width)


def _command_term(cmd: AppCommand) -> str:
    """The command row's term — its name, plus its aliases parenthesized.

    Aliases ride on the term (``demos (alias: demo)``) rather than a separate
    row: one routable concept, one definition entry. The label pluralizes so the
    single common case reads naturally."""
    if not cmd.aliases:
        return cmd.name
    label = "alias" if len(cmd.aliases) == 1 else "aliases"
    return f"{cmd.name} ({label}: {', '.join(cmd.aliases)})"


@dataclass(frozen=True)
class AppCommand:
    """A routable command with name, description, and handler.

    The handler receives argv (remaining args after command name) and
    returns an exit code. ``tags`` mirrors the handler's own declarations so
    the intercepted ``-h`` path renders the same Layers group the handler's
    run_cli would — declare in one place and pass the same list to both.

    ``add_args`` is the same convention-single-source mirror for the command's
    own arguments: the author passes the *same* callback to both this field and
    the handler's ``run_cli(add_args=...)`` call (cf. ``tags``). Declaring it
    here lets one callback serve three consumers — the parse (the handler's
    run_cli), the intercepted ``-h`` (derived via ``command_nodes``), and
    ``app_parser``, which shell completion reads — without the handler ceasing
    to be opaque. It supersedes ``help_args``: where
    ``help_args`` re-describes args already declared in code, ``add_args`` *is*
    the declaration, introspected directly. The callback must be a pure parser
    builder (it is invoked to introspect the args; it must only call
    ``parser.add_argument`` and never act on them).

    ``prompts`` is the same mirror again, for the fourth reflection
    (docs/PROMPTS_DESIGN.md §6, §12 step 4): the author passes the *same* list
    to both this field and the handler's ``run_cli(prompts=...)`` call. Without
    the mirror, a declared prompt's flag would exist inside the handler's own
    parser but stay invisible to the intercepted ``-h`` and to ``app_parser`` — the
    two surfaces that never construct or run the handler.
    """

    name: str  # "status"
    description: str  # "Show store status"
    handler: Callable[[list[str]], int]  # receives argv[1:], returns exit code
    detail: str | None = None  # shown at DETAILED+ zoom, e.g. usage hint
    help_args: Sequence[HelpArg] | None = None  # when set, AppRunner intercepts -h
    tags: Sequence[Tag] | None = None  # declared layers, shown in intercepted help
    add_args: Callable[[argparse.ArgumentParser], None] | None = (
        None  # declared args; intercepts -h
    )
    prompts: Sequence[Prompt] | None = None  # declared inline prompts (mirrors run_cli)
    aliases: tuple[str, ...] = ()  # alternate spellings that route to this command

    def __post_init__(self) -> None:
        # Defensively coerce a caller-owned sequence to a tuple so this frozen
        # value cannot be mutated through a retained reference (cf. Block).
        if self.help_args is not None and not isinstance(self.help_args, tuple):
            object.__setattr__(self, "help_args", tuple(self.help_args))
        if self.tags is not None and not isinstance(self.tags, tuple):
            object.__setattr__(self, "tags", tuple(self.tags))
        if self.prompts is not None and not isinstance(self.prompts, tuple):
            object.__setattr__(self, "prompts", tuple(self.prompts))
        if not isinstance(self.aliases, tuple):
            object.__setattr__(self, "aliases", tuple(self.aliases))
        # Declarations are promises — validate here, same as parser construction.
        # Alias↔command collisions need every command's full name set, so they
        # are checked at AppRunner construction (see _check_alias_collisions),
        # not here where only this command is in view.
        check_declarations(self.tags, None, self.prompts)


@dataclass(frozen=True)
class AppRunner:
    """App-level command router with painted help rendering.

    Routes argv[0] to the matching AppCommand handler. When no args
    or --help/-h is given, renders help through painted (zoom-aware).

    ``default`` lifts the "primary-noun shorthand" into the framework: when
    argv[0] matches no command and is not a flag, it routes to the default
    handler with the *full* argv (the token is positional data, not a consumed
    command name). This is ``loops <vertex>`` ⇒ ``read <vertex>`` — a CLI whose
    primary noun is a bare token, without a hand-rolled pre-router in front of
    the runner. Omitted (``None``), an unmatched token is an error, unchanged.
    """

    commands: tuple[AppCommand, ...]
    prog: str | None = None
    description: str | None = None
    default: AppCommand | None = None

    def __post_init__(self) -> None:
        # The command table is the place where every name and alias is in view,
        # so cross-command collisions are validated here — the alias analogue of
        # check_declarations. A spelling that routes to two commands, or an alias
        # shadowed by a real command name, is a broken promise, caught at wiring
        # time rather than silently shadowing at dispatch.
        self._check_alias_collisions()

    def _check_alias_collisions(self) -> None:
        """Validate names and aliases route unambiguously — no spelling claimed twice.

        Declarations are promises (cf. check_declarations): a command name
        repeated across commands, an alias that duplicates its own command's
        name, collides with another command's name, or collides with another
        command's alias all raise here, at runner construction. Names and
        aliases share one dispatch namespace (``run`` matches either), so a
        duplicate name is the same broken promise as a duplicate alias — caught
        here rather than silently shadowing at dispatch (first handler wins, the
        rest is dead code).
        """
        names: set[str] = set()
        for cmd in self.commands:
            if cmd.name in names:
                raise DeclarationError(
                    f"Command name {cmd.name!r} is declared by more than one command"
                )
            names.add(cmd.name)
        seen_aliases: dict[str, str] = {}  # alias → owning command name
        for cmd in self.commands:
            own_aliases: set[str] = set()  # this command's aliases, for intra-command dups
            for alias in cmd.aliases:
                if alias == cmd.name:
                    raise DeclarationError(
                        f"Command {cmd.name!r} lists {alias!r} as an alias of itself"
                    )
                if alias in own_aliases:
                    # A single command listing the same alias twice is its own
                    # error class — reporting it through the alias↔alias branch
                    # below would name this very command as the "other" owner,
                    # which reads as self-referential nonsense.
                    raise DeclarationError(
                        f"Command {cmd.name!r} lists alias {alias!r} more than once"
                    )
                if alias in names:
                    raise DeclarationError(
                        f"Alias {alias!r} of command {cmd.name!r} collides with command {alias!r}"
                    )
                if alias in seen_aliases:
                    raise DeclarationError(
                        f"Alias {alias!r} of command {cmd.name!r} collides with "
                        f"the same alias of command {seen_aliases[alias]!r}"
                    )
                own_aliases.add(alias)
                seen_aliases[alias] = cmd.name

    @quiet_when_closed
    def run(self, argv: list[str]) -> int:
        """Route argv to command handler, or show help."""
        # No args → painted help
        if not argv:
            return self._handle_help([])

        name = argv[0]

        # Command name (or alias) first → dispatch (or intercept -h for action commands)
        rest = argv[1:]
        for cmd in self.commands:
            if name == cmd.name or name in cmd.aliases:
                # Any declaration mirror opts the command into interception:
                # a declared prompt's flag must reach the intercepted -h even
                # when it is the command's only declaration (§12 step 4 — the
                # mirror exists exactly for the surfaces that never run the
                # handler). tags joined at 0.10 (the last asymmetric mirror):
                # a tags-only command's declared layers reach -h the same way.
                intercepts = (
                    cmd.help_args is not None
                    or cmd.add_args is not None
                    or cmd.prompts is not None
                    or cmd.tags is not None
                )
                if intercepts and help_requested(rest):
                    return self._handle_subcommand_help(cmd, rest)
                return cmd.handler(rest)

        # No command matched, but a declared default claims an unmatched
        # non-flag token: route to it with the *full* argv — the token is the
        # primary noun (positional data), not a consumed command name. Note the
        # deliberate slicing asymmetry: matched commands above get ``rest``
        # (argv[1:], name consumed); the default gets ``argv`` (name kept). The
        # ``startswith("-")`` guard keeps ``-h``/``--help`` (and any leading
        # flag) falling through to top-level help below, never to the default.
        if self.default is not None and not name.startswith("-"):
            return self.default.handler(argv)

        # No command matched — check for --help/-h (top-level help)
        if help_requested(argv):
            return self._handle_help(argv)

        # Unknown command → error + help to stderr
        from ..core.block import Block
        from ..core.cell import Style
        from ..core.writer import print_block

        try:
            from ..palette import current_palette

            error_style = current_palette().error
        except Exception:
            error_style = Style(fg="red")

        kind = "option" if name.startswith("-") else "command"
        error_block = Block.text(f"Unknown {kind}: {name}", error_style)
        print_block(error_block, sys.stderr)
        print(self._instead(name), file=sys.stderr)
        return 1

    def _instead(self, name: str) -> str:
        """What to type, for someone whose first word is no command."""
        from difflib import get_close_matches

        prog = f"{self.prog} " if self.prog else ""
        if name.startswith("-"):
            parser = argparse.ArgumentParser(add_help=False)
            populate_parser(parser, modes=BASE_MODES)
            if name in parser._option_string_actions and self.commands:
                return f"It goes after the command: {prog}{self.commands[0].name} {name}"
        # Each spelling, for the command it is: `demo` finds demos.
        spelled = {word: cmd.name for cmd in self.commands for word in (cmd.name, *cmd.aliases)}
        near = dict.fromkeys(spelled[word] for word in get_close_matches(name, spelled))
        if near:
            return f"Did you mean {' or '.join(prog + each for each in near)}?"
        return f"{prog or 'It '}has: {', '.join(cmd.name for cmd in self.commands)}"

    def _handle_help(self, args: list[str]) -> int:
        """Render zoom-aware help and return 0."""
        return self._emit_help(self._help_doc(), args)

    def _handle_subcommand_help(self, cmd: AppCommand, args: list[str]) -> int:
        """Render zoom-aware help for a subcommand and return 0."""
        return self._emit_help(self._subcommand_help_doc(cmd), args)

    def _emit_help(self, doc: Doc, args: list[str]) -> int:
        """Project a help Doc to the active format and print it."""
        from ..core.writer import print_block

        from .help import scan_help_args

        zoom, fmt = scan_help_args(args)

        if fmt == Format.JSON:
            from dataclasses import asdict

            print(json.dumps(asdict(doc), default=str))
            return 0

        use_ansi = fmt != Format.PLAIN
        if fmt == Format.AUTO:
            use_ansi = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

        width = shutil.get_terminal_size().columns
        print_block(_render_doc(doc, zoom, width), use_ansi=use_ansi)
        return 0

    def _subcommand_help_doc(self, cmd: AppCommand) -> Doc:
        """Help Doc for a subcommand — its own args plus the Help group.

        Args come from either declaration mirror: ``help_args`` (re-described)
        or ``add_args`` (introspected). command_nodes merges both, so a command
        migrating help_args → add_args renders the same arg list throughout.
        A prompt-only (or tags-only) command has no arguments at all — its help
        is the Prompts (or Layers) group, rendered at MINIMAL regardless of
        depth, plus Help.
        """
        from ..core.doc import Doc, Prose
        from .help import command_nodes, framework_sections

        assert (
            cmd.help_args is not None
            or cmd.add_args is not None
            or cmd.prompts is not None
            or cmd.tags is not None
        )

        prog = f"{self.prog} {cmd.name}" if self.prog else cmd.name
        own = command_nodes(prog, cmd.help_args, cmd.add_args)
        # Help subordinates only when the command has its own args to lead with.
        framework_depth = Zoom.SUMMARY if own else Zoom.MINIMAL

        body: list[Node] = []
        if cmd.description:
            body.append(Prose(cmd.description))
        body.extend(own)
        # Every command accepts the framework's flags, and app_parser holds them, so the
        # intercepted -h documents them too: terse under a default -h when the command's
        # own args lead, expanded under -vv.
        body.extend(framework_sections(framework_depth, tags=cmd.tags, prompts=cmd.prompts))

        return Doc(title=prog, body=tuple(body))

    def _help_doc(self) -> Doc:
        """Top-level help Doc — the command list leads, framework groups follow."""
        from ..core.doc import Def, Defs, Doc, Prose, Section
        from .help import framework_sections

        body: list[Node] = []
        if self.description:
            body.append(Prose(self.description))
        commands = Defs(
            tuple(
                Def(term=_command_term(cmd), summary=cmd.description, detail=cmd.detail)
                for cmd in self.commands
            )
        )
        body.append(Section("Commands", body=(commands,)))  # min_depth 0 — always expanded
        body.extend(framework_sections(Zoom.SUMMARY))
        return Doc(title=self.prog, body=tuple(body))


def run_app(
    argv: list[str],
    commands: list[AppCommand] | tuple[AppCommand, ...],
    *,
    prog: str | None = None,
    description: str | None = None,
    default: AppCommand | None = None,
) -> int:
    """Run an app with command routing and painted help.

    Convenience function that creates an AppRunner and runs it.

    Each command's handler receives the remaining argv and returns an exit
    code; the expected shape is a function that calls ``run_cli`` with that
    argv, so every subcommand gets the framework flags (zoom, format, mode,
    declared tags). Per-subcommand ``-h`` is intercepted when the AppCommand
    sets any declaration mirror — ``help_args``, ``add_args``, ``prompts``, or
    ``tags``, each mirroring the handler's own declarations — without any of
    them, ``-h`` falls through to the handler. A command that routes further
    (``docs <page>``) declares none, so ``docs <page> -h`` is the page's own help.
    Prefer ``add_args`` (the same
    callback the handler passes to ``run_cli``): one declaration introspected
    for help and ``app_parser`` alike.

    Args:
        argv: Command-line arguments (sys.argv[1:])
        commands: Available commands
        prog: Program name for help
        description: Program description for help
        default: Command for an unmatched non-flag argv[0] (the primary-noun
            shorthand). Its handler receives the *full* argv. Often the same
            AppCommand also appears in ``commands`` so it stays in help; omitted,
            an unmatched token is an error.

    Returns:
        Exit code (0 for success)
    """
    return AppRunner(
        commands=tuple(commands),
        prog=prog,
        description=description,
        default=default,
    ).run(argv)


def app_parser(
    commands: Sequence[AppCommand], *, prog: str | None = None
) -> argparse.ArgumentParser:
    """One argparse parser for a ``run_app`` command list.

    ``run_app`` routes by hand and never builds this. It is for tools that read
    parsers, shell completion above all::

        argcomplete.autocomplete(app_parser(COMMANDS, prog="hlab"))
        sys.exit(run_app(sys.argv[1:], COMMANDS, prog="hlab"))

    Every command is a subparser holding what its ``AppCommand`` declares
    (``add_args``, ``tags``, ``prompts``) plus the flags every ``run_cli`` command
    takes. Building it loads no renderer and runs no handler.

    A handler is opaque, so the parser can differ from what the handler accepts:

    - ``--live``, depth aliases and ``--max-chars``/``--max-lines`` are left out: an
      ``AppCommand`` has no field that says its handler declares them. ``help_args``
      are left out too, since they describe arguments without declaring them.
    - A handler that never calls ``run_cli`` still gets the framework's flags here.
    - Nothing checks that ``add_args``, ``tags`` and ``prompts`` are the ones the
      handler passes to ``run_cli``.
    - A ``default`` command's bare arguments are left out: argparse can't spell "a
      command name, or else that command's first argument".
    """
    root = argparse.ArgumentParser(prog=prog, add_help=False)
    root.add_argument("-h", "--help", action="help", help=argparse.SUPPRESS)
    subparsers = root.add_subparsers(dest="command", metavar="COMMAND")
    for cmd in commands:
        sub = subparsers.add_parser(
            cmd.name,
            aliases=cmd.aliases,
            help=cmd.description.replace("%", "%%"),
            add_help=False,
        )
        populate_parser(
            sub,
            add_args=cmd.add_args,
            tags=cmd.tags,
            prompts=cmd.prompts,
            modes=BASE_MODES,
        )
    return root
