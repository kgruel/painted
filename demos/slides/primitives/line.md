---
id: line
title: Line
group: primitives
order: 4
align: center
---

# Line

[spacer]

[zoom:0]

a sequence of Spans - styled inline text

[spacer:2]

```python
line = Line(spans=(
    Span("error: ", Style(fg="red", bold=True)),
    Span("file not found", Style(fg="white")),
))
# line.width = 21
```

[spacer]

↓ for more detail

[zoom:1]

`Line` is a sequence of `Spans`

[spacer]

```python
@dataclass(frozen=True)
class Line:
    spans: tuple[Span, ...] = ()
    style: Style = Style()      # merged under each span

    @property
    def width(self) -> int:
        return sum(s.width for s in self.spans)

    def paint(self, view: BufferView, x: int, y: int):
        for span in self.spans:
            # paint each span, advancing x
```

[spacer]

`Line.plain(text, style)` - convenience constructor

[zoom:2]

from `painted/core/span.py`

[spacer]

<!-- docgen:begin py:painted.core.span:Line#signature -->
```python
@dataclass(frozen=True, slots=True)
class Line:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.paint#definition -->
```python
    def paint(self, view: BufferView, x: int, y: int) -> None:
        """Render spans into a BufferView, merging base style onto each span.

        A span's ``ref`` is stamped on every cell it writes (and cleared where
        a ref-less span overwrites). Single-row by contract: a ``\\n`` in a
        span is a space on this delivery path —
        build multi-line content through ``to_block``/``wrap`` instead."""
        texts = shown([span.text for span in self.spans])
        for text, span in zip(texts, self.spans, strict=True):
            view.put_text(x, y, text, self.style.merge(span.style), ref=span.ref)
            x += display_width(text)
```
<!-- docgen:end -->
