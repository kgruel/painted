"""painted's structural rules, held by archpin.

Each rule parses ``src/painted`` and compares what it finds to what is declared here.
Nothing in this file imports or runs painted. Permitted sites are an ``Allow`` ledger:
its ``pin`` must equal the number of sites, so adding one takes two visible edits, and
fixing one fails until its entry is deleted.

Repo-level checks and rules that need painted at runtime live next door, in
``test_architecture_invariants.py``.

archpin needs Python 3.12 and painted supports 3.11, so this module is skipped on 3.11.
On any newer Python a missing archpin is an error, never a skip.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Callable
from importlib.util import resolve_name
from pathlib import Path

import pytest

if sys.version_info < (3, 12):
    pytest.skip("archpin needs Python 3.12", allow_module_level=True)

from archpin import ALL, Allow, Exempt, Matcher, Report, Scope, Tree, imports, sites

_REPO = Path(__file__).resolve().parents[2]
_SRC = _REPO / "src"


@pytest.fixture(scope="module")
def tree() -> Tree:
    return Tree.load(_SRC / "painted", repo=_REPO)


# --- Layers -------------------------------------------------------------------------
#
# Each layer may use core/ and the modules at the package root. The rules select modules
# inside a layer, so they say nothing about what a root module imports.
#
# TRIPWIRE (ratified 2026-06-10, docs/LIVE_DELIVERY_DESIGN.md §9): this ledger never
# grows past two. A third seam means a delivery layer exists and wants a name; the
# response is to extract it, never to add an entry.
_CLI_SEAMS = Allow(
    pin=2,
    entries={
        "painted.cli.stream_surface -> painted.tui.surface": Exempt(
            "StreamSurface hosts a fetch_stream on tui's Surface",
            ref="docs/LIVE_DELIVERY_DESIGN.md",
        ),
        "painted.cli.live_meter -> painted.views": Exempt(
            "both live tiers dress their frames with views' cost_meter",
            ref="docs/LIVE_DELIVERY_DESIGN.md",
        ),
    },
)


def _layer(tree: Tree, name: str, *forbid: str, allow: Allow = Allow()) -> Report:
    return imports(
        tree,
        rule=f"{name}/ stays below {', '.join(forbid)}",
        within=[f"painted.{name}.*"],
        forbid=[f"painted.{layer}" for layer in forbid],
        kinds=ALL,
        allow=allow,
        fix="move the shared piece below the boundary",
    )


def core_layer(tree: Tree) -> Report:
    return _layer(tree, "core", "views", "cli", "tui")


def views_layer(tree: Tree) -> Report:
    return _layer(tree, "views", "cli", "tui")


def cli_layer(tree: Tree) -> Report:
    return _layer(tree, "cli", "tui", "views", allow=_CLI_SEAMS)


def tui_layer(tree: Tree) -> Report:
    return _layer(tree, "tui", "views", "cli")


def flag_free(tree: Tree) -> Report:
    """Vocabularies and ref schemes classify data; they are not user grammar
    (VOCABULARIES_DESIGN §1, REFS_DESIGN §4)."""
    return imports(
        tree,
        rule="vocabulary and refs generate no CLI flags",
        within=["painted.vocabulary", "painted.refs"],
        forbid=["painted.cli", "argparse"],
        kinds=ALL,
        fix="keep flag grammar in cli/",
    )


# --- Runtime dependencies -----------------------------------------------------------
_FACADE = Exempt("lazy facade: resolves names from its own table of painted modules")
_COMPUTED_IMPORTS = Allow(
    pin=7,
    entries={
        "painted::<module>[import_module]": _FACADE,
        "painted.cli::<module>[import_module]": _FACADE,
        "painted.core::<module>[import_module]": _FACADE,
        "painted.views::__getattr__[import_module]": _FACADE,
        "painted.views.lens::__getattr__[import_module]": _FACADE,
        "painted.__main__::_tour_dispatch[spec_from_file_location]": Exempt(
            "loads the demo tour by path"
        ),
        "painted._demo_cli::run_demo[spec_from_file_location]": Exempt("loads a demo by path"),
    },
)


def runtime_deps(tree: Tree) -> Report:
    return imports(
        tree,
        rule="wcwidth is the only third-party runtime import",
        within=["painted.*"],
        only=["painted", "wcwidth"],
        unresolved=_COMPUTED_IMPORTS,
        fix="defer a type-only import under TYPE_CHECKING, or vet the dependency",
    )


# --- Private names ------------------------------------------------------------------
def _private_import(node: ast.AST, scope: Scope) -> list[str] | None:
    file = scope.path.rpartition("/")[2]
    if not isinstance(node, ast.ImportFrom) or (file.startswith("_") and file != "__init__.py"):
        return None
    package = scope.module if file == "__init__.py" else scope.module.rpartition(".")[0]
    try:
        base = resolve_name("." * node.level + (node.module or ""), package)
    except (ImportError, ValueError):  # archpin reports it as UNRESOLVABLE
        return None
    return [f"{base}:{a.name}" for a in node.names if a.name.startswith("_")] or None


def private_symbols(tree: Tree) -> Report:
    """Modules inside core/ may share privates; ``_name.py`` modules are internal already."""
    return sites(
        tree,
        _private_import,
        rule="public modules import no private name from a sibling",
        per="module",
        exclude=["painted.core.*"],
        allow=Allow(
            pin=1,
            entries={
                "painted.cli.completion_shell[painted.cli.complete:_tolerant_split]": Exempt(
                    "the shell transport and complete_line share one tokenizer"
                ),
            },
        ),
        fix="use the sibling's public name, or move the helper into a shared _module",
    )


def block_rows(tree: Tree) -> Report:
    return sites(
        tree,
        lambda node, _scope: (
            "._rows" if isinstance(node, ast.Attribute) and node.attr == "_rows" else None
        ),
        rule="Block._rows is read only in core/block.py",
        exclude=["painted.core.block"],
        fix="use Block's public API",
    )


# --- Dataclasses are frozen ---------------------------------------------------------
def _mutable_dataclass(node: ast.AST, _scope: Scope) -> str | None:
    if not isinstance(node, ast.ClassDef):
        return None
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = call.func if call else decorator
        if getattr(target, "id", getattr(target, "attr", None)) != "dataclass":
            continue
        frozen = call is not None and any(
            k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True
            for k in call.keywords
        )
        return None if frozen else node.name
    return None


def frozen_dataclasses(tree: Tree) -> Report:
    return sites(
        tree,
        Matcher(_mutable_dataclass, descend=True),
        rule="dataclasses are frozen",
        per="module",
        allow=Allow(
            pin=2,
            entries={
                "painted._timer[FrameRecord]": Exempt("per-frame timing, mutated in place"),
                "painted.cli.runner[CliRunner]": Exempt("holds the parser cache and handlers"),
            },
        ),
        fix="add frozen=True",
    )


# --- Raise sites name a painted exception class (ERRORS_DESIGN §6) ------------------
def _bare_raise(node: ast.AST, _scope: Scope) -> str | None:
    exc = node.exc if isinstance(node, ast.Raise) else None
    name = getattr(getattr(exc, "func", exc), "id", None)
    return name if name in {"ValueError", "RuntimeError"} else None


def raise_sites(tree: Tree) -> Report:
    return sites(
        tree,
        _bare_raise,
        rule="no bare ValueError or RuntimeError",
        per="module",
        allow=Allow(
            pin=1,
            entries={
                "painted._doc_pages[RuntimeError]": Exempt(
                    "dev-only docs server: an environment failure, not a painted contract"
                )
            },
        ),
        fix="raise DeclarationError, ContractError or LifecycleError (ERRORS_DESIGN §4)",
    )


# --- len() is not display width -----------------------------------------------------
#
# A heuristic: in the modules that lay text out, len() of something named like text is
# probably a width bug. The exemptions are codepoint cursor bounds.
_TEXT_LIKE = re.compile(r"\b(text|title|content|word|keys?|prefix|placeholder|summary|leaf|ch)\b")


def _len_of_text(node: ast.AST, scope: Scope) -> str | None:
    if not (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "len"):
        return None
    if len(node.args) != 1 or node.keywords:
        return None
    if not _TEXT_LIKE.search(ast.get_source_segment(scope.source, node.args[0]) or ""):
        return None
    return ast.get_source_segment(scope.source, node)


_CURSOR = "codepoint cursor bound, not a width"
_TEXT_INPUT = "painted.views.components._text_input::TextInputState"


def len_guardrail(tree: Tree) -> Report:
    return sites(
        tree,
        Matcher(_len_of_text, descend=True),
        rule="len() is not display width",
        within=[
            "painted.core.block",
            "painted.core.compose",
            "painted.views.lens.shape",
            "painted.views.components._text_input",
            "painted.views.components._data_explorer",
        ],
        allow=Allow(
            pin=11,
            entries={
                "painted.core.block::_take_runs_prefix[len(text)]": Exempt(_CURSOR, count=2),
                "painted.core.block::_rest_runs[len(text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.insert[len(ch)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.delete_forward[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.move_right[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.move_end[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.set_text[len(text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}._ensure_visible[len(text)]": Exempt(_CURSOR, count=3),
            },
        ),
        fix="measure with painted.core._text_width",
    )


# --- The rules, held against the real tree ------------------------------------------
#
# One named test per rule: the design docs cite these names.


def test_core_is_self_contained(tree: Tree) -> None:
    core_layer(tree).check()


def test_views_do_not_import_cli_or_tui(tree: Tree) -> None:
    views_layer(tree).check()


def test_cli_does_not_import_tui(tree: Tree) -> None:
    cli_layer(tree).check()


def test_tui_does_not_import_views_or_cli(tree: Tree) -> None:
    tui_layer(tree).check()


def test_vocabulary_and_refs_do_not_import_cli_or_argparse(tree: Tree) -> None:
    flag_free(tree).check()


def test_runtime_imports_are_stdlib_or_allowlisted(tree: Tree) -> None:
    runtime_deps(tree).check()


def test_public_modules_do_not_import_private_symbols_from_siblings(tree: Tree) -> None:
    private_symbols(tree).check()


def test_block_rows_private_not_accessed_outside_block(tree: Tree) -> None:
    block_rows(tree).check()


def test_dataclasses_frozen_unless_allowlisted(tree: Tree) -> None:
    frozen_dataclasses(tree).check()


def test_raise_sites_use_painted_exception_classes(tree: Tree) -> None:
    raise_sites(tree).check()


def test_no_len_on_text_in_display_modules(tree: Tree) -> None:
    len_guardrail(tree).check()


# --- The rules, tested --------------------------------------------------------------
#
# Plant one violation per rule, all in one copy of the real source. Each rule must report
# exactly the key its own plant adds, so a rule that misses its plant fails, and so does
# one that objects to a plant belonging to another rule.
_RULES: tuple[Callable[[Tree], Report], ...] = (
    core_layer,
    views_layer,
    cli_layer,
    tui_layer,
    flag_free,
    runtime_deps,
    private_symbols,
    block_rows,
    frozen_dataclasses,
    raise_sites,
    len_guardrail,
)

_PLANTS: dict[Callable[[Tree], Report], tuple[str, str, str]] = {
    core_layer: (
        "painted/core/borders.py",
        "from painted.views import lens",
        "painted.core.borders -> painted.views.lens",
    ),
    views_layer: (
        "painted/views/lens/shape.py",
        "def late():\n    from ...cli import runner",
        "painted.views.lens.shape -> painted.cli.runner",
    ),
    cli_layer: (
        "painted/cli/help.py",
        "from ..tui.surface import Surface",
        "painted.cli.help -> painted.tui.surface",
    ),
    tui_layer: (
        "painted/tui/region.py",
        "if TYPE_CHECKING:\n    from painted.cli import runner",
        "painted.tui.region -> painted.cli.runner",
    ),
    flag_free: ("painted/refs.py", "import argparse", "painted.refs -> argparse"),
    runtime_deps: (
        "painted/tui/region.py",
        "def late():\n    import requests",
        "painted.tui.region -> requests",
    ),
    private_symbols: (
        "painted/cli/help.py",
        "from painted._timer import _clock",
        "painted.cli.help[painted._timer:_clock]",
    ),
    block_rows: (
        "painted/views/lens/shape.py",
        "def peek(block):\n    return block._rows",
        "painted.views.lens.shape::peek[._rows]",
    ),
    frozen_dataclasses: (
        "painted/tui/region.py",
        "@dataclass(frozen=False)\nclass Loose:\n    n: int = 0",
        "painted.tui.region[Loose]",
    ),
    raise_sites: (
        "painted/core/compose.py",
        "def bad():\n    raise ValueError('x')",
        "painted.core.compose[ValueError]",
    ),
    len_guardrail: (
        "painted/core/compose.py",
        "def width(title):\n    return len(title)",
        "painted.core.compose::width[len(title)]",
    ),
}


@pytest.fixture(scope="module")
def planted() -> Tree:
    files = (_SRC / "painted").rglob("*.py")
    sources = {f.relative_to(_SRC).as_posix(): f.read_text(encoding="utf-8") for f in files}
    for path, code, _key in _PLANTS.values():
        sources[path] += f"\n{code}\n"
    return Tree.from_sources(sources)


def test_every_rule_has_a_plant() -> None:
    assert set(_PLANTS) == set(_RULES)


@pytest.mark.parametrize("rule", _RULES, ids=lambda rule: rule.__name__)
def test_rule_reports_its_planted_violation_and_nothing_else(
    rule: Callable[[Tree], Report], planted: Tree
) -> None:
    _path, _code, key = _PLANTS[rule]
    assert rule(planted).keys() == {key}
