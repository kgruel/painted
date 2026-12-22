"""Executable gates for the render model's laws (docs/RENDER_MODEL.md §4).

Milestone 1 of ROADMAP_1.0.0.md: the laws the 2026-07-10 audit verified by
*reading* are pinned here by *test*, so every later milestone is measured
against pinned law rather than discipline. Gate specs come from
RENDER_MODEL.md §8 ("Gates specified by the audit"); the full evidence
tables live in docs/RENDER_MODEL_AUDIT.md and serve as the regression
reference for what each pin covers.

Pinned here:
- Law 4 (destination independence) — behavioral + static gates.
- Law 6 (omission evidence) is a property of each view that leaves something out,
  in tests/property/; one case that needs its own example is here.
- Law 8 (no downstream policy) — import gate over the delivery modules,
  with ``core/doc.py`` as the one named exception.

Law 1's cross-host harness is integration-tier:
tests/integration/test_cross_host_content.py. Laws 2/3 are editorial /
per-app by design (RENDER_MODEL §4) and deliberately have no universal
gate. Law 5's height arm and law 7's signature wait on their milestones.
"""

from __future__ import annotations

import ast

from tests.helpers import PAINTED_SRC, _assert_no_imports, _iter_imported_modules, row_text

_PAINTED = PAINTED_SRC / "painted"


# =============================================================================
# Law 4 — Destination independence
#
# No destination capability or terminal geometry participates in fidelity
# resolution. The audit confirmed this by reading every Fidelity construction
# site; these two tests make the reading a regression gate.
# =============================================================================


def test_law4_fidelity_compiles_identically_across_destinations(monkeypatch, capsys):
    """Identical declarations + argv → identical Fidelity, whatever the terminal.

    Runs the full run_cli compile path (parse → parse_fidelity →
    detect_context) under opposed destination conditions. ctx.width MUST
    differ (proof the environment change was real, and that geometry lives in
    CliContext); ctx.fidelity MUST NOT.
    """
    from painted import Block, Style
    from painted.cli import CliContext, run_cli, Tag

    argv = ["-v", "--thinking", "--max-chars", "40"]
    declarations = dict(
        tags=[Tag("thinking", "Show reasoning", implied_at=3)],
        depth_aliases={"brief": 0, "full": 3},
        budgets=True,
    )

    def renderer(data: str, fidelity, width) -> Block:
        return Block.text("x", Style())

    def run_under(*, isatty: bool, columns: str) -> CliContext:
        monkeypatch.setattr("sys.stdout.isatty", lambda: isatty)
        monkeypatch.setenv("COLUMNS", columns)
        monkeypatch.setenv("LINES", "50" if isatty else "8")
        seen: dict[str, CliContext] = {}

        def fetch(ctx: CliContext) -> str:
            seen["ctx"] = ctx
            return "d"

        assert run_cli(argv, renderer=renderer, fetch=fetch, **declarations) == 0
        return seen["ctx"]

    tty_ctx = run_under(isatty=True, columns="200")
    pipe_ctx = run_under(isatty=False, columns="34")
    capsys.readouterr()  # swallow the two deliveries

    assert tty_ctx.width != pipe_ctx.width, (
        "test setup failed: the two runs saw the same geometry, so the "
        "destination-independence assertion below would be vacuous"
    )
    assert tty_ctx.fidelity == pipe_ctx.fidelity, (
        "law 4 violated: fidelity resolution read a destination fact "
        f"({tty_ctx.fidelity} under a TTY vs {pipe_ctx.fidelity} under a pipe)"
    )


def _destination_reads(node: ast.AST) -> list[str]:
    """Names/attributes that would read a destination fact."""
    forbidden = {"environ", "isatty", "get_terminal_size"}
    hits = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id in forbidden:
            hits.append(f"{sub.id} (line {sub.lineno})")
        elif isinstance(sub, ast.Attribute) and sub.attr in forbidden:
            hits.append(f".{sub.attr} (line {sub.lineno})")
    return hits


def test_law4_fidelity_compilation_reads_no_destination_facts():
    """Static arm: core/fidelity.py and parse_fidelity never reference
    os.environ / isatty / get_terminal_size. detect_context is *supposed* to
    read those — into CliContext fields, never into a Fidelity — so the scan
    scopes to the compilation code, not the whole of cli/types.py.
    """
    fidelity_hits = _destination_reads(
        ast.parse((_PAINTED / "core" / "fidelity.py").read_text(encoding="utf-8"))
    )
    assert not fidelity_hits, f"core/fidelity.py reads destination facts: {fidelity_hits}"

    types_tree = ast.parse((_PAINTED / "cli" / "types.py").read_text(encoding="utf-8"))
    parse_fidelity_def = next(
        node
        for node in ast.walk(types_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "parse_fidelity"
    )
    compile_hits = _destination_reads(parse_fidelity_def)
    assert not compile_hits, f"parse_fidelity reads destination facts: {compile_hits}"


# =============================================================================
# Law 8 — No downstream policy
#
# Block, composition, Buffer, Writer, and the delivery surfaces carry no
# disclosure policy. The audit found this held by discipline, not
# construction; this gate is the construction. core/doc.py is the ONE
# sanctioned exception (the shared disclosure walk lives there for
# import-order reasons — see its docstring and DOC_IR_DESIGN.md). The
# exception is named, not a relaxation: it is asserted
# *real* below, so a stale allowlist fails too.
# =============================================================================

_LAW8_DOWNSTREAM_FILES = (
    "core/cell.py",
    "core/span.py",
    "core/block.py",
    "core/compose.py",
    "core/buffer.py",
    "core/writer.py",
    "inplace.py",
    "tui/surface.py",
    "tui/layer.py",
)
_DISCLOSURE_POLICY_PREFIXES = {"painted.core.fidelity", "painted.cli"}


def test_law8_downstream_modules_carry_no_disclosure_policy():
    for rel in _LAW8_DOWNSTREAM_FILES:
        _assert_no_imports(_PAINTED / rel, _DISCLOSURE_POLICY_PREFIXES)


def test_law8_named_exception_is_real():
    """core/doc.py must actually import the disclosure spec it is exempted
    for — if the disclosure walk ever moves out, the exemption comment in
    this file and the law-8 status note in RENDER_MODEL.md are stale and
    should be swept in the same change.
    """
    imported = _iter_imported_modules(PAINTED_SRC, _PAINTED / "core" / "doc.py")
    assert any(mod.startswith("painted.core.fidelity") for mod in sorted(imported)), (
        "core/doc.py no longer imports core.fidelity — remove its law-8 "
        "exemption here and update RENDER_MODEL.md §4"
    )


def test_law6_a_border_title_with_nothing_to_show_leaves_no_mark():
    """A leading accent has no cell of its own, so beside a mark it is still nothing."""
    from painted import Block, border

    title = "\u0301世界"
    assert row_text(border(Block.empty(3, 1), title=title), 0) == "╭───╮"
    assert row_text(border(Block.empty(4, 1), title=title), 0) == "╭─世 …╮"
