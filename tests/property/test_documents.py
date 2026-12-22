"""A document shows what its depth, its tags and its budget allow, in order, on both sinks."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Fidelity, Style
from painted.core import (
    Code,
    Def,
    Defs,
    Doc,
    Figure,
    Items,
    Link,
    Prose,
    Section,
    display_width,
    doc_lens,
)
from painted.publish import to_html
from tests.helpers import row_text, visible_lines
from tests.property.strategies import grid

# A stand-in for a text: replaced by a word that occurs once in the document.
WORD = "?"
LINK = Link("?", "?")

inline = st.just(WORD) | st.just((WORD, " and ", LINK))
gates = {"min_depth": st.integers(0, 2), "tag": st.sampled_from([None, None, "why", "how"])}
leaf = st.one_of(
    st.builds(Prose, inline, **gates),
    st.builds(Items, st.lists(inline, max_size=3).map(tuple), st.booleans(), **gates),
    st.builds(Code, text=st.just(WORD), **gates),
    st.builds(Code, src=st.just(WORD), **gates),
    st.builds(Figure, st.just(Block.text(WORD, Style())), st.sampled_from([None, WORD]), **gates),
    st.builds(
        Defs,
        st.lists(st.builds(Def, st.just(WORD), inline, st.none() | inline), max_size=3).map(tuple),
        **gates,
    ),
)
bodies = st.recursive(
    st.lists(leaf, max_size=3).map(tuple),
    lambda below: st.lists(
        leaf
        | st.builds(
            Section, st.sampled_from([None, WORD]), below, st.sampled_from([None, WORD]), **gates
        ),
        max_size=3,
    ).map(tuple),
    max_leaves=6,
)


class Writer:
    """Names every text, and says at which depth, tags and position in a list it shows."""

    def __init__(self) -> None:
        self.words: list[tuple[str, int, frozenset, int]] = []
        self.links: dict[str, str] = {}

    def word(self, depth: int, tags: frozenset, at: int = 0) -> str:
        word = f"w{len(self.words)}w"
        self.words.append((word, depth, tags, at))
        return word

    def inline(self, content, *where):
        if content is None or isinstance(content, str):
            return content and self.word(*where)
        first, word = self.word(*where), self.word(*where)
        self.links[word] = f"fact:{word}"
        return (first, " and ", Link(word, f"fact:{word}"))

    def body(self, nodes: tuple, depth: int = 0, tags: frozenset = frozenset()) -> tuple:
        return tuple(
            self.node(node, depth + node.min_depth, tags | {node.tag} - {None}) for node in nodes
        )

    def node(self, node, depth: int, tags: frozenset):
        match node:
            case Section():
                heading = node.heading and self.word(depth, tags)
                hint = node.hint and self.word(depth + 1, tags)
                return replace(
                    node, heading=heading, hint=hint, body=self.body(node.body, depth, tags)
                )
            case Prose():
                return replace(node, content=self.inline(node.content, depth, tags))
            case Items():
                entries = [self.inline(e, depth, tags, i) for i, e in enumerate(node.entries)]
                return replace(node, entries=tuple(entries))
            case Code():
                word = self.word(depth, tags)
                return Code(
                    text=node.text and word,
                    src=node.src and word,
                    min_depth=node.min_depth,
                    tag=node.tag,
                )
            case Figure():
                block = Block.text(self.word(depth, tags), Style())
                return replace(node, block=block, caption=node.caption and self.word(depth, tags))
            case Defs():
                return replace(
                    node,
                    items=tuple(self.define(d, depth, tags, i) for i, d in enumerate(node.items)),
                )

    def define(self, item: Def, depth: int, tags: frozenset, at: int) -> Def:
        return Def(
            self.word(depth, tags, at),
            self.inline(item.summary, depth + 1, tags, at),
            self.inline(item.detail, depth + 2, tags, at),
        )

    def shown(self, fidelity: Fidelity) -> list[str]:
        return [
            word
            for word, depth, tags, at in self.words
            if depth <= fidelity.depth
            and tags <= fidelity.visible
            and (not fidelity.lines or at < fidelity.lines)
        ]


fidelities = st.builds(
    Fidelity,
    st.integers(0, 4),
    st.frozensets(st.sampled_from(["why", "how"])),
    lines=st.integers(0, 2),
)


def linked(block: Block) -> Iterator[tuple[str, str]]:
    for y in range(block.height):
        row = row_text(block, y)
        for found in re.finditer(r"w\d+w", row):
            refs = {block.cell_ref(x, y) for x in range(*found.span())}
            for ref in refs - {None}:
                yield found[0], ref


@given(title=st.booleans(), body=bodies, fidelity=fidelities, width=st.none() | st.integers(20, 90))
def test_a_document_shows_what_was_asked_for_and_links_only_its_links(
    title: bool, body: tuple, fidelity: Fidelity, width: int | None
) -> None:
    writer = Writer()
    doc = Doc(writer.word(0, frozenset()) if title else None, writer.body(body))
    wanted = writer.shown(fidelity)
    natural = doc_lens(doc, fidelity=fidelity)
    text = "\n".join(row_text(natural, y) for y in range(natural.height))
    # Terms stand alone at the lowest depth, so there a list comes out in another order.
    assert sorted(re.findall(r"w\d+w", text)) == sorted(wanted)
    assert dict(linked(natural)) == {w: ref for w, ref in writer.links.items() if w in wanted}
    assert set(re.findall(r"w\d+w", to_html(doc, fidelity=fidelity))) >= set(wanted)

    if width is not None:
        block = doc_lens(doc, fidelity=fidelity, width=width)
        assert block.width == width if title else block.width <= width
        assert set(linked(block)) <= set(writer.links.items())
        if width >= 90:
            assert visible_lines(block) == visible_lines(natural)


def lines(doc: Doc, width: int | None = 40, **fidelity) -> list[str]:
    block = doc_lens(doc, fidelity=Fidelity(**{"depth": 1, **fidelity}), width=width)
    return visible_lines(block)


def test_how_each_node_is_laid_out() -> None:
    flags = Defs((Def("-q, --quiet", "Say less", detail="Implies --static"), Def("-v", "Say more")))
    group = Section("Zoom", hint="(what to show)", body=(flags,))
    assert lines(Doc("Title", (group,)), depth=2) == [
        "Title",
        "",
        "Zoom (what to show)",
        "  -q, --quiet  Say less",
        "               Implies --static",
        "  -v           Say more",
    ]
    assert lines(Doc(None, (group, group)), depth=0) == ["Zoom", "  -q, --quiet  -v"] * 2
    steps = Items(("one", "two"), ordered=True)
    assert lines(Doc(None, (steps, Items(("bare",))))) == ["1. one", "2. two", "", "- bare"]
    assert lines(Doc(None, (Code(src="py:x"), Code()))) == ["[code: py:x]", "", "[code]"]
    assert lines(Doc(None, ())) == []
    linked = doc_lens(Doc(None, (Items(((Link("x", "fact:1"),),)),)))
    assert grid(linked)[0][:2] == [("-", Style(), None), (" ", Style(), None)]
    assert linked.cell_ref(2, 0) == "fact:1"


def test_text_wraps_to_the_page_and_a_link_goes_with_it() -> None:
    caption = "wider than the small block above it"
    figure = Figure(Block.text("x", Style()), caption=caption)
    assert lines(Doc(None, (figure,))) == ["x", caption]
    block = doc_lens(Doc(None, (Prose((Link("linked words", "fact:1"),)),)), width=6)
    assert [block.cell_ref(0, y) for y in range(2)] == ["fact:1", "fact:1"]
    # A break inside a text is a new row, not a column.
    broken = doc_lens(Doc(None, (Prose(("a\n", Link("bc", "fact:1"))),)))
    assert (broken.width, broken.height) == (2, 2)
    assert display_width(caption) == len(caption)
