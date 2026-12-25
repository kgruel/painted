"""CLI framework vocabulary: types, context detection, and argument parsing.

This module consolidates the small vocabulary for CLI tools built on painted:

  - Enums: OutputMode, Format
  - Types: CliContext (with the rung-1 ctx.zoom porthole), Tag
  - Context: detect_context(), resolve_mode()
  - Args: add_cli_args(), parse_zoom(), parse_mode(), parse_format(), parse_fidelity()

Zoom and Fidelity live in core/ as shared rendering vocabulary. The disclosure
grammar (Tag declarations, depth aliases, budget gating) lives here beside the
parsing it configures — spec in core, grammar in cli. See
docs/FIDELITY_DESIGN.md.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..core._names import is_kebab_case
from ..core.errors import DeclarationError
from ..core.fidelity import Fidelity
from ..core.zoom import Zoom

if TYPE_CHECKING:
    from .prompts import Prompt

__all__ = [
    "Fidelity",
    "Zoom",
    "Tag",
    "OutputMode",
    "Format",
    "CliContext",
    "ArgsView",
    "resolve_mode",
    "detect_context",
    "add_cli_args",
    "build_parser",
    "parse_zoom",
    "parse_mode",
    "parse_format",
    "parse_fidelity",
    "implied_visible",
]


# =============================================================================
# Enums
# =============================================================================


class OutputMode(Enum):
    """Delivery mechanism."""

    AUTO = "auto"  # Detect from TTY/pipe
    STATIC = "static"  # print_block, scrolls away
    LIVE = "live"  # InPlaceRenderer, cursor control
    INTERACTIVE = "interactive"  # Surface, alt screen


# What every run_cli command delivers, whatever it declares.
BASE_MODES = frozenset({OutputMode.STATIC, OutputMode.INTERACTIVE})


class Format(Enum):
    """Serialization format."""

    AUTO = "auto"  # Detect from TTY
    ANSI = "ansi"  # Styled terminal output
    PLAIN = "plain"  # No escape codes
    JSON = "json"  # Machine-readable


# =============================================================================
# ArgsView — the shared parsed-args substrate
# =============================================================================


class ArgsView:
    """Read-only attribute view over the consumer's parsed CLI args.

    What ``ctx.args`` is (``ctx.args.frame``). Attribute access over a frozen
    snapshot — assignment
    raises (honoring the frozen-state invariant), and an unknown name raises
    ``AttributeError`` rather than fabricating a value (the honesty rule).
    """

    __slots__ = ("_data",)

    _data: Mapping[str, object]

    def __init__(self, data: Mapping[str, object] | None = None) -> None:
        object.__setattr__(self, "_data", MappingProxyType(dict(data or {})))

    def __getattr__(self, name: str) -> object:
        try:
            return self._data[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("ArgsView is read-only")

    def __getitem__(self, name: str) -> object:
        return self._data[name]

    def __contains__(self, name: object) -> bool:
        return name in self._data

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def get(self, name: str, default: object = None) -> object:
        return self._data.get(name, default)

    def __repr__(self) -> str:
        return f"ArgsView({dict(self._data)!r})"


# =============================================================================
# CliContext
# =============================================================================


def _empty_session() -> Any:
    """A non-interactive, prompt-free PromptSession — the ``CliContext`` default.

    Imported lazily so ``cli.types`` stays render-free at module load
    (``prompts`` pulls the mark channel). ``detect_context`` overrides this with a session carrying
    the real stream state and declared prompts; a directly-constructed
    ``CliContext`` gets this empty, stdin-not-a-TTY session, so ``ctx.ask`` there
    resolves by flag/default or refuses — it never tries to prompt.
    """
    from .prompts import PromptSession

    return PromptSession()


@dataclass(frozen=True)
class CliContext:
    """Resolved runtime context.

    ``fidelity`` is the compiled disclosure spec — the canonical field.
    ``ctx.zoom`` is the rung-1 view of it, blessed permanently.
    ``args`` is the read-only view of the consumer's parsed args; empty when no ``add_args`` were declared.

    ``is_tty``/``use_ansi`` are stdout-derived (they govern how the program's
    *output* renders). ``stdin_is_tty`` is the prompt gate — "is a human
    driving?" is a question about stdin (design §3) — and ``stderr_is_tty``
    governs a prompt's own render fidelity, since prompt UI draws on stderr
    (design §8). Both are added for the inline-prompt subsystem and leave the
    stdout-derived rendering path untouched.
    """

    fidelity: Fidelity
    mode: OutputMode  # Resolved (never AUTO)
    use_ansi: bool  # Writer fidelity — True for styled, False for plain
    is_tty: bool
    width: int
    height: int
    args: ArgsView = field(default_factory=ArgsView)
    stdin_is_tty: bool = False
    stderr_is_tty: bool = False
    # The --plain *request* (not the resolved stdout format): the stderr
    # plane's plainness input. Read through ``stderr_use_ansi`` below.
    plain_requested: bool = False
    # The memoized prompt resolver behind ctx.ask. A plain object (not a
    # dataclass), referenced by one field, so the frozen-collection invariant
    # sees an opaque holder, not a mutable dict. Excluded from eq/repr — it is
    # runtime resolution state, not part of the context's identity.
    _session: Any = field(default_factory=_empty_session, repr=False, compare=False)

    def ask(self, prompt: object) -> Any:
        """Resolve a declared prompt — the single door (design §6, Q3).

        ``prompt`` is a declared prompt *name* (str) or a runtime declaration
        object. Resolution is memoized by name (a prompt fires at most once) and
        follows the ladder argv flag → interactive at a TTY → declared default →
        ``ContractError``. An undeclared name raises ``DeclarationError``.
        """
        return self._session.ask(prompt)

    @property
    def stderr_use_ansi(self) -> bool:
        """The stderr plane's one ANSI rule: its own TTY-ness, overridden by
        the ``--plain`` request — never the resolved stdout format (design §8).

        The single home of the rule prompt refusals and error emission share;
        derived, not stored, so it can never desync from its inputs.
        """
        return self.stderr_is_tty and not self.plain_requested

    @property
    def zoom(self) -> Zoom:
        """The rung-1 view of the spec: fidelity.depth as Zoom.

        Not a compat shim — the honest name for the first axis; day-one code
        that reads it stays load-bearing forever. depth is an open int in the
        spec; the porthole is bounded by the enum, hence the two-sided clamp
        (a build_fidelity hook can hand back any int).
        """
        return Zoom(min(max(self.fidelity.depth, 0), 3))


# =============================================================================
# Context detection
# =============================================================================

_ENV_SIZE_CACHE: tuple[str | None, str | None, tuple[int, int] | None] = (None, None, None)


def resolve_mode(
    requested: OutputMode,
    is_tty: bool,
    is_pipe: bool,
    default_mode: OutputMode = OutputMode.LIVE,
) -> OutputMode:
    """Resolve AUTO to concrete mode.

    When requested is AUTO, pipes always get STATIC. TTYs get default_mode
    (LIVE by default, but callers can override to STATIC for run-and-exit
    commands that support --live as opt-in).
    """
    if requested != OutputMode.AUTO:
        return requested
    if is_pipe:
        return OutputMode.STATIC
    if is_tty:
        return default_mode
    return OutputMode.STATIC


def _env_terminal_size() -> tuple[int, int] | None:
    """Return terminal size from COLUMNS/LINES when both are valid positive ints."""
    global _ENV_SIZE_CACHE

    cols = os.environ.get("COLUMNS")
    lines = os.environ.get("LINES")
    cached_cols, cached_lines, cached_size = _ENV_SIZE_CACHE
    if cols == cached_cols and lines == cached_lines:
        return cached_size

    size: tuple[int, int] | None
    if cols is None or lines is None:
        size = None
    else:
        try:
            width = int(cols)
            height = int(lines)
        except ValueError:
            size = None
        else:
            size = (width, height) if width > 0 and height > 0 else None

    _ENV_SIZE_CACHE = (cols, lines, size)
    return size


def detect_context(
    fidelity: Fidelity,
    mode: OutputMode,
    *,
    force_plain: bool = False,
    default_mode: OutputMode = OutputMode.LIVE,
    args: ArgsView | None = None,
    prompts: Sequence[Prompt[Any]] | None = None,
    parked: Mapping[str, object] | None = None,
    no_input: bool = False,
    plain_requested: bool | None = None,
) -> CliContext:
    """Detect and resolve full runtime context.

    JSON is not a context concern — callers handle it before reaching here.
    ``force_plain`` suppresses ANSI on *stdout* (the rendered output) when the
    resolved format is PLAIN. ``args`` carries the consumer's parsed args onto
    ``ctx.args``.

    ``prompts``/``parked``/``no_input`` seed the prompt session behind
    ``ctx.ask`` (design §6, §8): stdin's TTY-ness is the gate (never stdout's),
    stderr's is the prompt render fidelity, and ``no_input`` makes every prompt
    behave as if stdin were not a TTY. Omitted, the context still carries an
    empty session — a runtime ``ctx.ask(Select(...))`` always sees the stream
    policy.

    ``plain_requested`` is the prompt UI's plainness — the ``--plain`` *request*
    itself, a different plane from ``force_plain`` (§8: stdout is data, stderr is
    where prompts draw). It must not derive from the resolved format, because
    ``--json --plain`` resolves fmt=JSON (so ``force_plain`` is False) yet the
    user still asked for a plain prompt UI. Defaults to ``force_plain`` when
    unset, so direct callers that pass only the one flag keep today's behavior.
    """
    if plain_requested is None:
        plain_requested = force_plain
    stdout = sys.stdout
    stdin = sys.stdin
    stderr = sys.stderr
    is_tty = hasattr(stdout, "isatty") and stdout.isatty()
    stdin_is_tty = hasattr(stdin, "isatty") and stdin.isatty()
    stderr_is_tty = hasattr(stderr, "isatty") and stderr.isatty()

    resolved_mode = resolve_mode(mode, is_tty, not is_tty, default_mode)
    # ANSI capability is CONTEXT-derived, never mode-granted: explicit `-i` on a
    # pipe must not manufacture ANSI the destination can't render. The mode may
    # still degrade off-TTY (INTERACTIVE → LIVE fallback in dispatch), but the
    # degraded route produces the same clean, non-ANSI output the context would
    # otherwise get. On a real TTY the interactive alt-screen path gets `use_ansi`
    # via `is_tty` like every other delivery — no INTERACTIVE special case needed
    # (HOST_RUNG_DESIGN §1; the host rung only runs on a usable TTY).
    use_ansi = not force_plain and is_tty

    size = _env_terminal_size()
    if size is None:
        ts = shutil.get_terminal_size()
        width, height = ts.columns, ts.lines
    else:
        width, height = size

    from .prompts import PromptSession

    session = PromptSession(
        tuple(prompts or ()),
        parked or {},
        stdin_tty=stdin_is_tty,
        stderr_tty=stderr_is_tty,
        no_input=no_input,
        force_plain=plain_requested,
        stdin=stdin,
    )

    return CliContext(
        fidelity=fidelity,
        mode=resolved_mode,
        use_ansi=use_ansi,
        is_tty=is_tty,
        width=width,
        height=height,
        args=args if args is not None else ArgsView(),
        stdin_is_tty=stdin_is_tty,
        stderr_is_tty=stderr_is_tty,
        plain_requested=bool(plain_requested),
        _session=session,
    )


# =============================================================================
# Disclosure grammar: Tag declarations and depth aliases
# =============================================================================


@dataclass(frozen=True)
class Tag:
    """A named, toggleable layer of a view — the rung-2 disclosure declaration.

    Declaring a tag buys the ``--{name}`` flag, its help entry, and its
    compilation into ``Fidelity.visible`` in one move. ``implied_at`` turns
    the tag on implicitly at that depth and above (``-vv`` ⇒ depth 3), so the
    bundle convenience survives without smuggling the facet into depth.

    Depth is anonymous detail; tags are named facets. Declare a tag when a
    user would want the layer by name at low depth (``--thinking`` at brief);
    keep "only ever more of the same" on the depth axis.
    """

    name: str  # the noun; generates --{name}
    help: str  # one-line help text
    implied_at: int | None = None  # depth at which the tag turns on implicitly


# Long-form names of every flag the framework itself may register. Declared
# names are checked against the full set regardless of modes=/budgets=
# filtering, so a declaration that works in one configuration cannot break in
# another.
_FRAMEWORK_FLAG_NAMES = frozenset(
    {
        "help",
        "quiet",
        "verbose",
        "interactive",
        "static",
        "live",
        "json",
        "plain",
        "no-input",
        "max-chars",
        "max-lines",
    }
)

# Prompts generate spelling pairs (``Confirm("input")`` makes ``--no-input``), so
# they are checked against spellings, short ones included (docs/PROMPTS_DESIGN.md §6).
_RESERVED_FLAG_SPELLINGS = frozenset(f"--{name}" for name in _FRAMEWORK_FLAG_NAMES) | {
    "-h",
    "-q",
    "-v",
    "-i",
}


def _dest(name: str) -> str:
    """argparse dest for a declared flag name (kebab → snake)."""
    return name.replace("-", "_")


# check_declarations / declared_dests / depth_alias_help below are package
# internals shared with the sibling runner/help/app_runner modules. They are
# public-named (the arch gate forbids cross-module private imports) but
# deliberately not in __all__ — not part of the consumer surface.


def check_declarations(
    tags: Sequence[Tag] | None,
    depth_aliases: Mapping[str, int] | None,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> None:
    """Validate declarations at parser construction.

    Declarations are promises: a malformed name, a colliding name, or an
    out-of-domain alias depth raises here, not at runtime. Collisions are
    checked tag↔framework, alias↔framework, tag↔tag, and tag↔alias.

    ``prompts`` (the fourth reflection, docs/PROMPTS_DESIGN.md §6) generate flag
    *spellings*, not a single ``--{name}``, so they are checked against the
    reserved-spelling registry and against every tag/alias/prompt spelling
    claimed so far — ``Confirm("input")`` → ``--no-input`` collides with the
    framework flag here, not as an argparse conflict at dispatch. Prompt name
    discipline itself is enforced at ``Prompt`` construction; this is purely the
    cross-declaration collision half.
    """
    seen: set[str] = set()
    declared = [t.name for t in tags or ()] + list(depth_aliases or ())
    for name in declared:
        if not is_kebab_case(name):
            raise DeclarationError(
                f"Declared flag name {name!r} must be lowercase kebab-case "
                "(it becomes both the --flag and the visible-set key)"
            )
        if name in _FRAMEWORK_FLAG_NAMES:
            raise DeclarationError(f"Declared flag name {name!r} collides with a framework flag")
        if name in seen:
            raise DeclarationError(f"Declared flag name {name!r} collides with another declaration")
        seen.add(name)
    for alias_name, alias_depth in (depth_aliases or {}).items():
        if alias_depth < 0:
            raise DeclarationError(
                f"Depth alias {alias_name!r} maps to {alias_depth}: depth is a "
                "non-negative int (0=minimal; open above 3)"
            )

    if prompts:
        claimed: set[str] = set(_RESERVED_FLAG_SPELLINGS)
        claimed.update(f"--{t.name}" for t in tags or ())
        claimed.update(f"--{a}" for a in depth_aliases or {})
        for prompt in prompts:
            for spelling in prompt.flag_spellings():
                if spelling in claimed:
                    raise DeclarationError(
                        f"Prompt {prompt.name!r} generates {spelling!r}, which "
                        "collides with a framework flag or another declaration"
                    )
                claimed.add(spelling)


def implied_visible(tags: Sequence[Tag] | None, depth: int) -> frozenset[str]:
    """The tags a depth turns on implicitly — the implication half of
    compilation, shared so non-CLI harnesses (capture, tests) can resolve a
    depth into the same visible set the compiler would."""
    return frozenset(
        t.name for t in tags or () if t.implied_at is not None and depth >= t.implied_at
    )


def declared_dests(
    tags: Sequence[Tag] | None,
    depth_aliases: Mapping[str, int] | None,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> frozenset[str]:
    """The argparse dests the declarations own — what compilation reads back
    off the namespace. Exposed so the runner can keep add_args from landing
    a custom arg on a declared dest.

    Prompt dests are owned too: a prompt's answer rides ``ctx.ask``, never
    ``ctx.args``, so its dest(s) are stripped from the consumer view (a HARD
    Confirm owns two — the value-carrying yes and the bare no)."""
    owned = frozenset(_dest(t.name) for t in tags or ()) | frozenset(
        _dest(a) for a in depth_aliases or ()
    )
    for prompt in prompts or ():
        owned |= frozenset(prompt.dests())
    return owned


def depth_alias_help(depth: int) -> str:
    """Generated help text for a depth alias flag — pure spelling, so the
    help says only what depth it sets."""
    try:
        label = f"{depth} ({Zoom(depth).name.lower()})"
    except ValueError:
        label = str(depth)
    return f"Set detail depth to {label}"


# =============================================================================
# Argument parsing
# =============================================================================


# Namespace dests the framework itself owns, so ctx.args leaves them out.
_FRAMEWORK_DESTS = frozenset(_dest(name) for name in _FRAMEWORK_FLAG_NAMES - {"help"})


def _check_add_args_dests(
    added: Sequence[argparse.Action],
    tags: Sequence[Tag] | None,
    depth_aliases: Mapping[str, int] | None,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> None:
    """Custom args must not land on a framework, tag, alias or prompt dest.

    argparse raises only on duplicate option strings, not duplicate dests: a
    positional named ``live`` would switch delivery and vanish from ``ctx.args``.
    Framework dests are reserved whatever ``budgets=`` and ``modes=`` say, like
    framework flag names.
    """
    declared = declared_dests(tags, depth_aliases, prompts)
    for action in added:
        if action.dest in _FRAMEWORK_DESTS:
            raise DeclarationError(
                f"add_args registers dest {action.dest!r}, which collides with a "
                "framework flag; pass a different name or dest="
            )
        if action.dest in declared:
            raise DeclarationError(
                f"add_args registers dest {action.dest!r}, which collides "
                "with a declared tag, depth alias, or prompt"
            )


def build_parser(
    *,
    add_args: Callable[[argparse.ArgumentParser], None] | None = None,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
    budgets: bool = False,
    prompts: Sequence[Prompt[Any]] | None = None,
    modes: Collection[OutputMode] | None = None,
    prog: str | None = None,
    description: str | None = None,
) -> argparse.ArgumentParser:
    """Build a painted CLI parser without render/fetch.

    PARSE dispatches it, and anything that reads argparse parsers can read it:
    ``argcomplete.autocomplete(build_parser(...))`` completes a single-command
    tool. For a ``run_app`` command list, see ``app_parser``.

    ``modes`` selects which mode flags exist (``-i``/``--live``/``--static``).
    ``CliRunner.modes`` is the set a ``run_cli`` command supports: ``BASE_MODES``,
    plus LIVE when it declares a stream.
    """
    parser = argparse.ArgumentParser(description=description, prog=prog, add_help=False)
    populate_parser(
        parser,
        add_args=add_args,
        tags=tags,
        depth_aliases=depth_aliases,
        budgets=budgets,
        prompts=prompts,
        modes=modes,
    )
    if add_args is not None and parser.usage is None and (own := own_actions(parser)):
        # What argparse prints with a mistake: the arguments it can be in, not every flag
        # that painted adds.
        parser.usage = usage(parser, own).replace("%", "%%")
    return parser


class _ByName(argparse.HelpFormatter):
    """An argument by its name, where argparse has its choices: ``--to ENV``."""

    def __init__(self, prog: str) -> None:
        super().__init__(prog, width=10_000)  # one row, for whoever prints it to wrap

    def _metavar_formatter(self, action: argparse.Action, default_metavar: str) -> Any:
        named = default_metavar != argparse.SUPPRESS  # subcommands may have no name
        if action.choices is not None and action.metavar is None and named:
            return lambda count: (default_metavar,) * count
        return super()._metavar_formatter(action, default_metavar)

    def term(self, action: argparse.Action) -> str:
        if not action.option_strings:
            if isinstance(action.metavar, tuple):
                return " ".join(action.metavar)
            return str(self._metavar_formatter(action, action.dest)(1)[0])
        flags = ", ".join(action.option_strings)
        if action.nargs == 0:
            return flags
        return (
            f"{flags} {self._format_args(action, self._get_default_metavar_for_optional(action))}"
        )


def term(action: argparse.Action) -> str:
    """An argument as its row in help is headed: ``-n, --limit LIMIT``, or ``env``."""
    return _ByName("").term(action)


def own_actions(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    """The arguments the app declared itself. painted's own are in its groups, before them."""
    names = [action.dest for action in parser._actions]
    return parser._actions[names.index("help") + 1 :] if "help" in names else parser._actions


def usage(parser: argparse.ArgumentParser, actions: list[argparse.Action]) -> str:
    """How a command is written, on one row: ``deploys [--limit LIMIT] env``."""
    formatter = _ByName(parser.prog)
    set_color: Any = getattr(formatter, "_set_color", None)  # Python 3.14
    if set_color is not None:
        set_color(False)
    formatter.add_usage(parser.usage, actions, parser._mutually_exclusive_groups, prefix="")
    return formatter.format_help().strip()


def populate_parser(
    parser: argparse.ArgumentParser,
    *,
    add_args: Callable[[argparse.ArgumentParser], None] | None = None,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
    budgets: bool = False,
    prompts: Sequence[Prompt[Any]] | None = None,
    modes: Collection[OutputMode] | None = None,
) -> None:
    """Declare the framework's flags, then the consumer's, on ``parser``."""
    add_cli_args(
        parser,
        modes=modes,
        tags=tags,
        depth_aliases=depth_aliases,
        budgets=budgets,
        prompts=prompts,
    )
    parser.add_argument_group("Help").add_argument(
        "-h", "--help", action="help", help="Show this help"
    )
    # Tag descriptions and prompt questions are plain text; argparse reads help as a
    # %-format string, and argcomplete expands it.
    for action in parser._actions:
        if action.help:
            action.help = action.help.replace("%", "%%")

    if add_args is not None:
        framework_actions = len(parser._actions)
        try:
            add_args(parser)
        except argparse.ArgumentError as exc:
            raise DeclarationError(
                f"add_args collides with a flag already declared: {exc}"
            ) from exc
        _check_add_args_dests(parser._actions[framework_actions:], tags, depth_aliases, prompts)


def help_requested(args: Sequence[str]) -> bool:
    """Whether argv asks for help: ``-h``, ``--help``, or ``-h`` clustered with
    painted's other short flags (``-vh``), before any ``--``."""
    for arg in args:
        if arg == "--":
            return False
        if arg == "--help" or re.fullmatch(r"-[qvi]*h[hqvi]*", arg):
            return True
    return False


def consumer_args(
    parsed: argparse.Namespace,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> ArgsView:
    """The add_args-declared args on a parsed namespace, as a read-only view.

    Framework flags and declared tag/alias/prompt dests are the framework's own
    carriers (tags/aliases compile into fidelity; prompt answers ride
    ``ctx.ask``); everything else came from the consumer's add_args, and that is
    what ``ctx.args`` exposes. A prompt's dest never appears in ``ctx.args`` —
    one door for a prompt's answer (design Q3).
    """
    owned = _FRAMEWORK_DESTS | declared_dests(tags, depth_aliases, prompts)
    return ArgsView({k: v for k, v in vars(parsed).items() if k not in owned})


def add_cli_args(
    parser: argparse.ArgumentParser,
    *,
    modes: Collection[OutputMode] | None = None,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
    budgets: bool = False,
    prompts: Sequence[Prompt[Any]] | None = None,
) -> None:
    """Add standard zoom/mode/format arguments.

    Args:
        parser: ArgumentParser to add arguments to.
        modes: Supported output modes. When provided, only adds flags for
            modes in the set. When None, adds all mode flags.
        tags: Declared disclosure layers. Each generates a ``--{name}`` flag
            grouped under "Layers".
        depth_aliases: App-local depth spellings (``{"brief": 0, "full": 3}``
            generates ``--brief``/``--full``). Pure spelling: an alias sets
            depth, mutually exclusive with ``-q``/``-v``.
        budgets: Whether the app honors density budgets. Only when True do
            ``--max-chars``/``--max-lines`` exist — a flag exists only because
            a capability was declared, and a declared capability must change
            output (the honesty rule).
        prompts: Declared inline prompts (docs/PROMPTS_DESIGN.md §6). Each
            generates its flag(s) — a Confirm's boolean (or HARD value-carrying)
            pair, a Select's choices-validated flag, an Input's typed value —
            grouped under "Prompts".
    """
    check_declarations(tags, depth_aliases, prompts)

    # painted's -h renders these groups as they stand: titles, order and help text.
    if tags:
        layers = parser.add_argument_group("Layers")
        for tag in tags:
            layers.add_argument(f"--{tag.name}", action="store_true", help=tag.help)

    if prompts:
        prompt_group = parser.add_argument_group("Prompts")
        for prompt in prompts:
            prompt.add_to_parser(prompt_group)

    # Depth aliases join -q/-v: mutually exclusive spellings of the same axis
    zoom_group = parser.add_argument_group("Zoom").add_mutually_exclusive_group()
    zoom_group.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Minimal output",
    )
    zoom_group.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Detailed (-v) or full (-vv)",
    )
    for alias_name, alias_depth in (depth_aliases or {}).items():
        zoom_group.add_argument(
            f"--{alias_name}",
            action="store_true",
            help=depth_alias_help(alias_depth),
        )

    # Mode group — only add flags for supported modes
    has_live = modes is None or OutputMode.LIVE in modes
    has_interactive = modes is None or OutputMode.INTERACTIVE in modes
    if has_live or has_interactive:
        mode_group = parser.add_argument_group("Mode").add_mutually_exclusive_group()
        if has_interactive:
            streams = modes is not None and has_live
            mode_group.add_argument(
                "-i",
                "--interactive",
                action="store_true",
                help="The same as --live" if streams else "Full screen, to scroll through",
            )
        # --static is the "force no animation" escape hatch
        mode_group.add_argument(
            "--static",
            action="store_true",
            help="Static output, no animation",
        )
        if has_live:
            mode_group.add_argument(
                "--live",
                action="store_true",
                help="Live output with in-place updates",
            )

    format_group = parser.add_argument_group("Format")
    format_group.add_argument(
        "--json",
        action="store_true",
        help="JSON output",
    )
    format_group.add_argument(
        "--plain",
        action="store_true",
        help="Plain text, no ANSI codes",
    )

    # Interactivity — clig-standard --no-input: disable every prompt (design
    # §6, Q4). Orthogonal to --plain's no *style*; this is no *interactivity*.
    # Wired like every other framework flag so a future framework-flag opt-out
    # suppresses it with the rest (thread/framework-flags-optout).
    parser.add_argument_group("Input").add_argument(
        "--no-input",
        action="store_true",
        help="Never prompt; answer by flag or default, or fail",
    )

    # Density — only when the app declared it honors budgets
    if budgets:
        density = parser.add_argument_group("Density")
        density.add_argument(
            "--max-chars",
            type=int,
            default=None,
            metavar="N",
            help="Max display width for string values",
        )
        density.add_argument(
            "--max-lines",
            type=int,
            default=None,
            metavar="N",
            help="Max items to show for collections",
        )


def parse_zoom(args: argparse.Namespace, default: Zoom = Zoom.SUMMARY) -> Zoom:
    """Parse zoom level from args."""
    if getattr(args, "quiet", False):
        return Zoom.MINIMAL
    verbose = getattr(args, "verbose", 0)
    if verbose >= 2:
        return Zoom.FULL
    if verbose == 1:
        return Zoom.DETAILED
    return default


def parse_mode(args: argparse.Namespace) -> OutputMode:
    """Parse output mode from args."""
    if getattr(args, "interactive", False):
        return OutputMode.INTERACTIVE
    if getattr(args, "static", False):
        return OutputMode.STATIC
    if getattr(args, "live", False):
        return OutputMode.LIVE
    return OutputMode.AUTO


def parse_format(args: argparse.Namespace) -> Format:
    """Parse format from args."""
    if getattr(args, "json", False):
        return Format.JSON
    if getattr(args, "plain", False):
        return Format.PLAIN
    return Format.AUTO


def parse_fidelity(
    args: argparse.Namespace,
    zoom: Zoom = Zoom.SUMMARY,
    *,
    tags: Sequence[Tag] | None = None,
    depth_aliases: Mapping[str, int] | None = None,
) -> Fidelity:
    """Compile parsed args into a Fidelity.

    depth comes from the zoom level (parsed separately), overridden by a
    passed depth alias — the alias is just another spelling of the same axis,
    so argparse's exclusive group guarantees at most one source.

    visible = tags whose flag was passed ∪ tags implied by the resolved depth
    (``implied_at is not None and depth >= implied_at``). Implications resolve
    here, at compile time — the spec stays dumb, consumers just call
    ``shows()``.

    chars/lines come from --max-chars/--max-lines (0 means unlimited).
    """
    depth = int(zoom)
    for alias_name, alias_depth in (depth_aliases or {}).items():
        if getattr(args, _dest(alias_name), False):
            depth = alias_depth

    visible: set[str] = set(implied_visible(tags, depth))
    for tag in tags or ():
        if getattr(args, _dest(tag.name), False):
            visible.add(tag.name)

    max_chars = getattr(args, "max_chars", None)
    max_lines = getattr(args, "max_lines", None)
    return Fidelity(
        depth=depth,
        visible=frozenset(visible),
        chars=max_chars if max_chars is not None else 0,
        lines=max_lines if max_lines is not None else 0,
    )
