---
id: span
title: Span
group: primitives
order: 3
align: center
---

# Span

[spacer]

[zoom:0]

a run of text with one style

[spacer:2]

```python
span = Span("hello", Style(fg="green", bold=True))
# span.text = "hello"
# span.width = 5
```

[spacer]

↓ for more detail

[zoom:1]

`Span` handles wide characters via **wcwidth**

[spacer]

```python
@dataclass(frozen=True)
class Span:
    text: str
    style: Style = Style()
    ref: str | None = None      # what the text refers to

    @property
    def width(self) -> int:
        # accounts for CJK double-width chars
        return display_width(self.text)
```

[spacer]

`span.width` is display width, not `len(text)`

[zoom:2]

from `painted/core/span.py`

[spacer]

<!-- docgen:begin py:painted.core.span:Span#definition -->
```python
@dataclass(frozen=True, slots=True)
class Span:
    """A run of text with a single style — and optionally a single denotation.

    ``ref`` is the per-cell denotation channel (see ``docs/REFS_DESIGN.md``)
    stamped at the text-primitive rung: every cell this span's characters
    produce carries it, through ``to_block``, ``wrap`` (across line breaks),
    and ``paint`` alike — the same way the span's style rides its characters.
    """

    text: str
    style: Style = Style()
    ref: str | None = None

    @property
    def width(self) -> int:
        """Display width, accounting for wide characters.

        Cell-accurate via `display_width`: it measures exactly the cells this
        span materializes to (non-printables scrub to one space cell each), so
        `Line.width` always agrees with `Line.to_block(None).width`.
        """
        return display_width(self.text)
```
<!-- docgen:end -->
