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

from archpin import ALL, Allow, Exempt, Matcher, Report, Scope, Tree, imports, layers, sites

_REPO = Path(__file__).resolve().parents[2]
_SRC = _REPO / "src"


@pytest.fixture(scope="module")
def tree() -> Tree:
    return Tree.load(_SRC / "painted", repo=_REPO)


# --- Layers -------------------------------------------------------------------------
#
# Every module belongs to one layer, root modules included, and imports only the layers
# listed for it. ``cli`` is on top of the library: it may use all of painted, and nothing
# in painted may use it (docs/LIVE_DELIVERY_DESIGN.md §9, amended 2026-12-21).
_LAYERS = {
    "core": [
        "painted.core.*",
        "painted.icon_set",
        "painted.meaning",
        "painted.palette",
        "painted.refs",
    ],
    "library": [
        "painted",  # the root facade: renderer names only
        "painted.views.*",
        "painted._sparkline_core",
        "painted._terminal",
        "painted._timer",
        "painted.capabilities",
        "painted.cursor",
        "painted.diagnostics",
        "painted.display",
        "painted.host",
        "painted.inplace",
        "painted.keyboard",
        "painted.mouse",
        "painted.publish",
        "painted.theme",
        "painted.viewport",
        "painted.vocabulary",
    ],
    "tui": ["painted.tui.*", "painted.focus", "painted.search"],
    "cli": ["painted.cli.*"],
    # painted's own command, docs and demo launcher.
    "app": [
        "painted.__main__",
        "painted._demo_cli",
        "painted._demo_discovery",
        "painted._doc_pages",
        "painted._docs_cli",
    ],
}
_MAY_IMPORT = {
    "core": [],
    "library": ["core"],
    "tui": ["core", "library"],
    "cli": ["core", "library", "tui"],
    "app": ["core", "library", "tui", "cli"],
}
_FACADE = Exempt("lazy facade: resolves names from its own table of painted modules")
_RENDERER_FACADES = {
    "painted.core::<module>[import_module]": _FACADE,
    "painted.views::__getattr__[import_module]": _FACADE,
    "painted.views.lens::__getattr__[import_module]": _FACADE,
}
_COMPUTED_IMPORTS = Allow(
    pin=7,
    entries={
        "painted::<module>[import_module]": _FACADE,
        "painted.cli::<module>[import_module]": _FACADE,
        **_RENDERER_FACADES,
        "painted.__main__::_tour_dispatch[spec_from_file_location]": Exempt(
            "loads the demo tour by path"
        ),
        "painted._demo_cli::run_demo[spec_from_file_location]": Exempt("loads a demo by path"),
    },
)


def layer_order(tree: Tree) -> Report:
    return layers(
        tree,
        rule="core < library < tui < cli < app",
        groups=_LAYERS,
        may_import=_MAY_IMPORT,
        kinds=ALL,
        allow_computed=_COMPUTED_IMPORTS,
    )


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


def meaning_alone(tree: Tree) -> Report:
    """An app's data classes say what they mean without loading a renderer, and all of
    painted may read it (THINGS_DESIGN §5)."""
    return imports(
        tree,
        rule="painted.meaning imports nothing of painted but its errors",
        within=["painted.meaning"],
        only=["painted.core.errors"],
        kinds=ALL,
        fix="keep what draws a meaning in vocabulary.py or the lenses",
    )


def runtime_deps(tree: Tree) -> Report:
    return imports(
        tree,
        rule="wcwidth is the only third-party runtime import",
        within=["painted.*"],
        only=["painted", "wcwidth"],
        allow_computed=_COMPUTED_IMPORTS,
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


# --- One way into a buffer ----------------------------------------------------------
#
# A wide character is two cells, and writing over one has to blank the other. `_put_row` is
# where that is done, so nothing else may put a cell in a buffer. The rule finds assignments
# to `cells` or `_cells`; it can't see one made through another name.
_READS_CELLS = {
    "painted.tui.surface::Surface._try_flush_scroll_optimized[._cells]": Exempt(
        "reads rows to send"
    ),
    "painted.tui.testing::buffer_to_lines[._cells]": Exempt("reads rows to compare"),
}
_WRITES_CELLS = {
    "painted.core.buffer::Buffer._put_row[cells[...] =]": Exempt("the one way in", count=3),
    "painted.core.buffer::Buffer.scroll_region_in_place[cells[...] =]": Exempt(
        "moves whole rows", count=5
    ),
}


def buffer_cells(tree: Tree) -> Report:
    return sites(
        tree,
        lambda node, _scope: (
            "._cells" if isinstance(node, ast.Attribute) and node.attr == "_cells" else None
        ),
        rule="a buffer's cells are reached only in core/buffer.py",
        exclude=["painted.core.buffer"],
        allow=Allow(pin=2, entries=_READS_CELLS),
        fix="use Buffer.get, or paint a Block",
    )


def _cell_write(node: ast.AST, _scope: Scope) -> str | None:
    targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else []
    for target in targets:
        held = target.value if isinstance(target, ast.Subscript) else None
        if getattr(held, "id", getattr(held, "attr", None)) in {"cells", "_cells"}:
            return "cells[...] ="
    return None


def one_write(tree: Tree) -> Report:
    return sites(
        tree,
        _cell_write,
        rule="cells go into a buffer through _put_row",
        within=["painted.core.buffer"],
        allow=Allow(pin=8, entries=_WRITES_CELLS),
        fix="call _put_row, which keeps the two halves of a wide character together",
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
            pin=5,
            entries={
                f"{_TEXT_INPUT}.insert[len(ch)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.delete_forward[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.move_right[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.move_end[len(self.text)]": Exempt(_CURSOR),
                f"{_TEXT_INPUT}.set_text[len(text)]": Exempt(_CURSOR),
            },
        ),
        fix="measure with painted.core._text_width",
    )


# --- Rendering is a function of what it is given ------------------------------------
_RENDERS = [
    "painted.core.*",
    "painted.views.*",
    "painted._sparkline_core",
    "painted.cursor",
    "painted.host",
    "painted.icon_set",
    "painted.meaning",
    "painted.palette",
    "painted.publish",
    "painted.refs",
    "painted.theme",
    "painted.viewport",
    "painted.vocabulary",
]
_WRITER = "painted.core.writer"  # the one module of the renderer that meets the terminal
_PURE = """
    __future__ annotationlib ast bisect collections contextlib contextvars dataclasses datetime.timedelta enum functools hashlib html
    importlib itertools math os.path.basename re sys.maxsize types typing unicodedata urllib.parse warnings wcwidth weakref
    painted.mouse
""".split()
_LOOKS_INTO_PYTHON = Allow(
    pin=5,
    entries={
        "painted.views.lens._records -> sys.modules": Exempt("the names a class's module has"),
        "painted.views._traceback -> linecache": Exempt("shows the source of a frame"),
        "painted.views._traceback -> traceback": Exempt("reads the exception it is given"),
        "painted.views._profile -> cProfile": Exempt("runs the profile it then draws"),
        "painted.views._profile -> pstats": Exempt("reads the profile it is given"),
    },
)


def pure_render(tree: Tree) -> Report:
    return imports(
        tree,
        rule="rendering reaches no environment, clock, file or terminal",
        within=_RENDERS,
        exclude=[_WRITER],
        only=[name.removesuffix(".*") for name in _RENDERS] + _PURE,
        forbid=[_WRITER],
        stdlib=False,
        allow=_LOOKS_INTO_PYTHON,
        allow_computed=Allow(pin=3, entries=_RENDERER_FACADES),
        fix="take the value as an argument, and read it in the writer or the host",
    )


def silent_render(tree: Tree) -> Report:
    return sites(
        tree,
        lambda node, _scope: (
            node.func.id
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"print", "input", "open", "breakpoint"}
            else None
        ),
        rule="rendering returns a Block and prints nothing",
        within=_RENDERS,
        exclude=[_WRITER],
        fix="return a Block",
    )


# --- The rules, held against the real tree ------------------------------------------
#
# One named test per rule: the design docs cite these names.


def test_layers_import_only_downward(tree: Tree) -> None:
    layer_order(tree).check()


def test_vocabulary_and_refs_do_not_import_cli_or_argparse(tree: Tree) -> None:
    flag_free(tree).check()


def test_meaning_imports_nothing_of_painted_but_its_errors(tree: Tree) -> None:
    meaning_alone(tree).check()


def test_runtime_imports_are_stdlib_or_allowlisted(tree: Tree) -> None:
    runtime_deps(tree).check()


def test_public_modules_do_not_import_private_symbols_from_siblings(tree: Tree) -> None:
    private_symbols(tree).check()


def test_block_rows_private_not_accessed_outside_block(tree: Tree) -> None:
    block_rows(tree).check()


def test_only_a_buffer_reaches_its_cells(tree: Tree) -> None:
    buffer_cells(tree).check()


def test_cells_go_into_a_buffer_one_way(tree: Tree) -> None:
    one_write(tree).check()


def test_dataclasses_frozen_unless_allowlisted(tree: Tree) -> None:
    frozen_dataclasses(tree).check()


def test_raise_sites_use_painted_exception_classes(tree: Tree) -> None:
    raise_sites(tree).check()


def test_no_len_on_text_in_display_modules(tree: Tree) -> None:
    len_guardrail(tree).check()


def test_rendering_reaches_nothing_outside_its_arguments(tree: Tree) -> None:
    pure_render(tree).check()


def test_rendering_prints_nothing(tree: Tree) -> None:
    silent_render(tree).check()


# --- The rules, tested --------------------------------------------------------------
#
# Plant violations in one copy of the real source. Each rule must report exactly the keys
# its own plants add, so a rule that misses a plant fails, and so does one that objects to
# a plant belonging to another rule.
_RULES: tuple[Callable[[Tree], Report], ...] = (
    layer_order,
    flag_free,
    meaning_alone,
    runtime_deps,
    private_symbols,
    block_rows,
    buffer_cells,
    one_write,
    frozen_dataclasses,
    raise_sites,
    len_guardrail,
    pure_render,
    silent_render,
)

# (rule, file, code appended to it, key the rule must report)
_PLANTS: tuple[tuple[Callable[[Tree], Report], str, str, str], ...] = (
    (
        layer_order,
        "painted/core/borders.py",
        "from painted.views import record_line",
        "painted.core.borders -> painted.views",
    ),
    (
        layer_order,
        "painted/host.py",
        "def late():\n    from .tui import Surface",
        "painted.host -> painted.tui",
    ),
    (
        layer_order,
        "painted/tui/region.py",
        "if TYPE_CHECKING:\n    from painted.cli import runner",
        "painted.tui.region -> painted.cli.runner",
    ),
    (
        layer_order,
        "painted/__init__.py",
        "if TYPE_CHECKING:\n    from .cli import run_cli",
        "painted -> painted.cli",
    ),
    (
        layer_order,
        "painted/cli/help.py",
        "from ..__main__ import main",
        "painted.cli.help -> painted.__main__",
    ),
    (flag_free, "painted/refs.py", "import argparse", "painted.refs -> argparse"),
    (
        meaning_alone,
        "painted/meaning.py",
        "def drawn():\n    from .palette import current_palette",
        "painted.meaning -> painted.palette",
    ),
    (
        pure_render,
        "painted/meaning.py",
        "from datetime import datetime",
        "painted.meaning -> datetime.datetime",
    ),
    (
        runtime_deps,
        "painted/tui/region.py",
        "def late():\n    import requests",
        "painted.tui.region -> requests",
    ),
    (
        private_symbols,
        "painted/cli/help.py",
        "from painted._timer import _clock",
        "painted.cli.help[painted._timer:_clock]",
    ),
    (
        block_rows,
        "painted/views/lens/shape.py",
        "def peek(block):\n    return block._rows",
        "painted.views.lens.shape::peek[._rows]",
    ),
    (
        buffer_cells,
        "painted/tui/region.py",
        "def poke(buffer, cell):\n    buffer._cells[0] = cell",
        "painted.tui.region::poke[._cells]",
    ),
    (
        one_write,
        "painted/core/buffer.py",
        "def poke(buffer, cell):\n    buffer._cells[0] = cell",
        "painted.core.buffer::poke[cells[...] =]",
    ),
    (
        frozen_dataclasses,
        "painted/tui/region.py",
        "@dataclass(frozen=False)\nclass Loose:\n    n: int = 0",
        "painted.tui.region[Loose]",
    ),
    (
        raise_sites,
        "painted/core/compose.py",
        "def bad():\n    raise ValueError('x')",
        "painted.core.compose[ValueError]",
    ),
    (
        len_guardrail,
        "painted/core/compose.py",
        "def width(title):\n    return len(title)",
        "painted.core.compose::width[len(title)]",
    ),
    (
        pure_render,
        "painted/views/big_text.py",
        "def now():\n    import time",
        "painted.views.big_text -> time",
    ),
    (
        pure_render,
        "painted/core/borders.py",
        "from os import environ",
        "painted.core.borders -> os.environ",
    ),
    (
        pure_render,
        "painted/theme.py",
        "from .core.writer import Writer",
        "painted.theme -> painted.core.writer",
    ),
    # Two plants above break this rule too.
    (pure_render, "painted/refs.py", "", "painted.refs -> argparse"),
    (pure_render, "painted/host.py", "", "painted.host -> painted.tui"),
    (
        silent_render,
        "painted/core/span.py",
        "def debug(line):\n    print(line)",
        "painted.core.span::debug[print]",
    ),
)


@pytest.fixture(scope="module")
def planted() -> Tree:
    files = (_SRC / "painted").rglob("*.py")
    sources = {f.relative_to(_SRC).as_posix(): f.read_text(encoding="utf-8") for f in files}
    for _rule, path, code, _key in _PLANTS:
        sources[path] += f"\n{code}\n"
    return Tree.from_sources(sources)


@pytest.mark.parametrize("rule", _RULES, ids=lambda rule: rule.__name__)
def test_rule_reports_its_planted_violations_and_nothing_else(
    rule: Callable[[Tree], Report], planted: Tree
) -> None:
    expected = {key for owner, _path, _code, key in _PLANTS if owner is rule}
    assert expected, f"{rule.__name__} has no planted violation"
    assert rule(planted).keys() == expected
