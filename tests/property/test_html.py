"""HTML is read back with the standard library's parser, as a browser would, and shows the
block: each character with its look and its link."""

from __future__ import annotations

from html.parser import HTMLParser

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Block, Line, Span, Style, join_vertical
from painted.core.html import render_html
from painted.refs import RefScheme, use_refs

INK, PAPER = "var(--painted-fg, var(--text))", "var(--painted-bg, var(--code-bg))"
CSS = {
    Style(): {},
    Style(fg="red", bold=True): {"color": "#c00000", "font-weight": "bold"},
    Style(fg=67, bg="#0a141e"): {"color": "#5f87af", "background-color": "#0a141e"},
    Style(italic=True, underline=True): {
        "font-style": "italic",
        "text-decoration": "underline",
    },
    Style(fg="mauve", dim=True): {"opacity": "0.6"},  # not a name painted knows
    Style(reverse=True): {"color": PAPER, "background-color": INK},
    Style(fg="red", bg="cyan", reverse=True): {"color": "#00c0c0", "background-color": "#c00000"},
}
URIS = {"a": 'https://x/?a=1&b="><script>', "also-a": 'https://x/?a=1&b="><script>', "b": "/b"}
SCHEME = RefScheme("doc", {**URIS, "empty": ""}.get)
LINKS = {f"doc:{value}": uri for value, uri in URIS.items()}
REFS = [None, *LINKS, "doc:declined", "doc:empty", "undeclared:a", "sidebar"]

spans = st.builds(
    Span,
    st.text("ab <>&\"'é漢", min_size=1, max_size=3) | st.sampled_from(["<b>", "&lt;"]),
    st.sampled_from(list(CSS)),
    st.sampled_from(REFS),
)
lines = st.lists(st.lists(spans, max_size=4).map(tuple), min_size=1, max_size=3)


class Browser(HTMLParser):
    """The rows of one ``<pre>``: for each character, its look and link. An anchor must be
    outside its spans, and neither may be open where a row ends."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, dict[str, str], str | None]]] = [[]]
        self.anchors: list[str] = []
        self.open: list[tuple[str, str | None]] = []
        self.feed(html)
        self.close()
        assert self.open == [] and self.rows.pop() == []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        inside = [name for name, _ in self.open]
        assert (tag, inside) in [
            ("pre", []),
            ("a", ["pre"]),
            ("span", ["pre"]),
            ("span", ["pre", "a"]),
        ]
        ((name, value),) = attrs
        assert name == {"pre": "class", "a": "href", "span": "style"}[tag]
        self.open.append((tag, value))
        if tag == "a":
            assert value
            self.anchors.append(value)

    def handle_endtag(self, tag: str) -> None:
        assert self.open.pop()[0] == tag

    def handle_data(self, data: str) -> None:
        now = dict(self.open)
        if data == "\n" and "pre" not in now:
            return
        css = dict(rule.split(": ", 1) for rule in (now.get("span") or "").split("; ") if rule)
        for char in data:
            if char == "\n":
                assert list(now) == ["pre"]
                self.rows.append([])
            else:
                self.rows[-1].append((char, css, now.get("a")))


@given(lines=lines)
def test_html_shows_each_character_with_its_look_and_link(lines: list[tuple[Span, ...]]) -> None:
    asked: list[str] = []
    scheme = RefScheme("doc", lambda value: asked.append(value) or SCHEME.resolve(value))
    block = join_vertical(*[Line(line).to_block(None) for line in lines])
    with use_refs(scheme):
        page = Browser(render_html(block))
    for row, line in zip(page.rows, lines, strict=True):
        want = [(char, CSS[s.style], LINKS.get(s.ref or "")) for s in line for char in s.text]
        assert row[: len(want)] == want
        assert all(rest == (" ", {}, None) for rest in row[len(want) :])
    runs = [
        LINKS[s.ref]
        for line in lines
        for before, s in zip([Span(""), *line], line)
        if s.ref in LINKS and s.ref != before.ref
    ]
    assert page.anchors == runs
    assert len(asked) == len(set(asked)), "a resolver may be slow, so it is asked once a ref"


def test_the_whole_text_of_a_page() -> None:
    block = Block.text("x < 漢", Style(fg="red"), ref="doc:b")
    with use_refs(SCHEME):
        assert render_html(block) == (
            '<pre class="painted-output"><a href="/b">'
            '<span style="color: #c00000">x &lt; 漢</span></a>\n</pre>\n'
        )


def test_an_error_in_a_resolver_reaches_the_app() -> None:
    def broken(value: str) -> str:
        raise RuntimeError("no database")

    with use_refs(RefScheme("doc", broken)), pytest.raises(RuntimeError, match="no database"):
        render_html(Block.text("x", ref="doc:1"))
