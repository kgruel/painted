"""Docs command: render in-code documents to the terminal via the doc lens.

The terminal front door for the doc-IR (``docs/DOC_IR_DESIGN.md``). The pages
themselves live in ``_doc_pages.py`` — authored node trees shared with the site
publisher — and render through ``run_cli``, so ``-v``/``-vv`` map to
``Fidelity.depth`` and each page's tagged layers surface as declared flags:
``--rationale`` exists exactly on pages that have rationale nodes. (The generic
``--show TAG`` spelling retired with the declaration grammar — one spelling per
facet; see docs/FIDELITY_DESIGN.md §7d.) This module is dispatch only.

Render one: ``painted docs primitives -v --rationale``.
"""

from __future__ import annotations

import sys

from painted import Block, Fidelity, Style, print_block
from painted.cli import HelpArg, OutputMode, Tag, run_cli
from painted.core.doc import Def, Defs, Doc, Node, Prose, Section, doc_lens
from painted._doc_pages import DOCS


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def _collect_tags(doc: Doc) -> list[Tag]:
    """The page's tagged layers as declarations — the doc is built before
    run_cli, so its node tags are the flag surface."""
    names: set[str] = set()

    def walk(nodes: tuple[Node, ...]) -> None:
        for node in nodes:
            if node.tag is not None:
                names.add(node.tag)
            if isinstance(node, Section):
                walk(node.body)

    walk(doc.body)
    return [Tag(name, f"Reveal the {name} layer") for name in sorted(names)]


def _doc_renderer(doc: Doc, fidelity: Fidelity, width: int | None) -> Block:
    return doc_lens(doc, fidelity=fidelity, width=width)


def list_docs(args: list[str]) -> int:
    listing = Doc(
        title="Available docs",
        body=(
            Defs(tuple(Def(entry.name, entry.description) for entry in DOCS.values())),
            Prose("Run painted docs <name> [-v|-vv]; each page's layers appear in its -h"),
        ),
    )
    return run_cli(
        args,
        renderer=_doc_renderer,
        fetch=lambda: listing,
        default_mode=OutputMode.STATIC,
        description="List available docs, or render one by name",
        prog="painted docs",
        help_args=[HelpArg("name", "Doc to render (omit to list)", positional=True)],
    )


def run_doc(name: str, args: list[str]) -> int:
    entry = DOCS.get(name)
    if entry is None:
        message = f"Unknown doc: {name}\n\nAvailable: {', '.join(DOCS)}"
        print_block(Block.text(message, Style(fg="red")), sys.stderr)
        return 1

    doc = entry.build()
    return run_cli(
        args,
        renderer=_doc_renderer,
        fetch=lambda: doc,
        default_mode=OutputMode.STATIC,
        description=entry.description,
        prog=f"painted docs {name}",
        tags=_collect_tags(doc),
    )
