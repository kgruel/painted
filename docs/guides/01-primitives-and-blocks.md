---
title: Primitives and Blocks
summary: Build terminal output from immutable styles, cells, spans, lines, and blocks.
slug: primitives-and-blocks
order: 1
source: docs/guides/01-primitives-and-blocks.md
prerequisite:
  label: Start with paint()
  href: /learn/paint/
altitudes:
  - paint
  - compose
relatedDemos:
  - primitives/cell
  - primitives/span_line
---

# Primitives and Blocks

painted is built from a small set of immutable “render layer” value types:

- **Primitives**: `Style`, `Cell`, `Span`, `Line`
- **Rectangles**: `Block`

These are the *inputs* to every higher-level feature (composition, buffers, TUI, widgets).

See also:
- `docs/ARCHITECTURE.md`: stack + data flow (`../ARCHITECTURE.md`)
- `docs/PRIMITIVES.md`: quick reference (`../PRIMITIVES.md`)

---

## Style

`Style` is an immutable bundle of attributes (colors, bold/underline/etc). Styles combine via `merge()` (overlay wins).

<!-- docgen:begin py:painted.core.cell:Style#definition -->
```python
@dataclass(frozen=True, slots=True)
class Style:
    """Immutable text style with color and attribute flags."""

    fg: Color = None
    bg: Color = None
    bold: bool = False
    italic: bool = False
    underline: bool = False
    reverse: bool = False
    dim: bool = False

    def merge(self, other: Style) -> Style:
        """Combine styles. `other` overrides non-None/non-False fields."""
        key = (self, other)
        cached = _merge_cache.get(key)
        if cached is not None:
            return cached
        result = Style(
            fg=other.fg if other.fg is not None else self.fg,
            bg=other.bg if other.bg is not None else self.bg,
            bold=other.bold or self.bold,
            italic=other.italic or self.italic,
            underline=other.underline or self.underline,
            reverse=other.reverse or self.reverse,
            dim=other.dim or self.dim,
        )
        if len(_merge_cache) < 1024:
            _merge_cache[key] = result
        return result
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.cell:Style.merge#signature -->
```python
    def merge(self, other: Style) -> Style:
```
<!-- docgen:end -->

## Cell

`Cell` is the atom: one character + one style. A character is all that is shown together, such as a letter with its accents or a flag, and a wide one takes two cells. Most code manipulates `Block`s rather than individual cells.

<!-- docgen:begin py:painted.core.cell:Cell#definition -->
```python
@dataclass(frozen=True, slots=True)
class Cell:
    """One column of the screen: a character and its style.

    A character is all that is shown together: a letter with its accents, a syllable with
    its vowel signs, a flag. A control character is a space. A wide character takes two
    columns. The second is a cell of its own, its right half, with ``""`` for a character
    and the same style.
    """

    char: str
    style: Style

    def __post_init__(self):
        if self.char == "" or (len(self.char) == 1 and " " <= self.char <= "~"):
            return
        found = clusters(self.char)
        if len(found) != 1:
            raise ContractError(
                "Cell char must be a single character that takes a column, or "
                f'"" for the right half of a wide one, got {self.char!r}'
            )
        object.__setattr__(self, "char", found[0][0])
```
<!-- docgen:end -->

## Span and Line

`Span` is “text + style” with **display width** (wide-char aware). `Line` is a tuple of spans that can paint into a `BufferView` or convert into a `Block`.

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

<!-- docgen:begin py:painted.core.span:Line#signature -->
```python
@dataclass(frozen=True, slots=True)
class Line:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.plain#signature -->
```python
    @classmethod
    def plain(cls, text: str, style: Style = Style()) -> Line:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.width#signature -->
```python
    @property
    def width(self) -> int:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.paint#signature -->
```python
    def paint(self, view: BufferView, x: int, y: int) -> None:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.truncate#signature -->
```python
    def truncate(self, max_width: int) -> Line:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.wrap#signature -->
```python
    def wrap(self, width: int, *, wrap: Wrap | None = None) -> Block:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.span:Line.to_block#signature -->
```python
    def to_block(self, width: int | None) -> Block:
```
<!-- docgen:end -->

## Block

`Block` is an immutable rectangle of styled cells with known width/height. It’s the unit of composition.

Instead of embedding the full `Block` implementation here (it’s larger than the other primitives), the guide pins the public construction surface:

<!-- docgen:begin py:painted.core.block:Wrap#definition -->
```python
class Wrap(Enum):
    NONE = "none"  # single line, truncate at width
    CHAR = "char"  # break at any character
    WORD = "word"  # break at word boundaries
    ELLIPSIS = "ellipsis"  # truncate with "…"
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.block:Block#signature -->
```python
class Block:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.block:Block.text#signature -->
```python
    @staticmethod
    def text(
        content: str,
        style: Style = Style(),
        *,
        width: int | None = None,
        wrap: Wrap = Wrap.NONE,
        ref: str | None = None,
        id: object = _ALIAS_UNSET,
    ) -> Block:
```
<!-- docgen:end -->

<!-- docgen:begin py:painted.core.block:Block.empty#signature -->
```python
    @staticmethod
    def empty(
        width: int | None,
        height: int,
        style: Style = Style(),
        *,
        ref: str | None = None,
        id: object = _ALIAS_UNSET,
    ) -> Block:
```
<!-- docgen:end -->

---

## Why this matters

painted deliberately pushes complexity *up* the stack:

- These types are immutable values → safe to share and cache.
- Higher-level systems (buffers, layers, widgets) can treat rendering as pure transformation: state → blocks.

## Demo output

<!-- outputgen:begin name="cell_demo" -->
<pre class="painted-output">                            
<span style="opacity: 0.6">  attributes</span>                
                            
<span style="font-weight: bold">  bold             deploy OK</span>
<span style="font-style: italic">  italic           deploy OK</span>
<span style="text-decoration: underline">  underline        deploy OK</span>
<span style="opacity: 0.6">  dim              deploy OK</span>
<span style="color: var(--painted-bg, var(--code-bg)); background-color: var(--painted-fg, var(--text))">  reverse          deploy OK</span>
                            
<span style="opacity: 0.6">  foreground</span>                
                            
<span style="color: #c00000">  red       </span>                
<span style="color: #00c000">  green     </span>                
<span style="color: #0000c0">  blue      </span>                
<span style="color: #c0c000">  yellow    </span>                
<span style="color: #00c0c0">  cyan      </span>                
<span style="color: #c000c0">  magenta   </span>                
                            
<span style="opacity: 0.6">  background</span>                
                            
<span style="color: #c0c0c0; background-color: #c00000">  red       </span>                
<span style="color: #000000; background-color: #00c000">  green     </span>                
<span style="color: #c0c0c0; background-color: #0000c0">  blue      </span>                
<span style="color: #000000; background-color: #c0c000">  yellow    </span>                
<span style="color: #000000; background-color: #00c0c0">  cyan      </span>                
<span style="color: #c0c0c0; background-color: #c000c0">  magenta   </span>                
                            
<span style="opacity: 0.6">  combinations</span>              
                            
<span style="color: #00c000; font-weight: bold">  bold + green     deploy OK</span>
<span style="font-style: italic; opacity: 0.6">  dim + italic     deploy OK</span>
<span style="color: var(--painted-bg, var(--code-bg)); background-color: #00c0c0">  reverse + cyan   deploy OK</span>
<span style="color: #c0c000; font-weight: bold; text-decoration: underline">  bold + underline deploy OK</span>
<span style="color: #c0c0c0; background-color: #0000c0; font-weight: bold">  bg + bold        deploy OK</span>
                            
<span style="opacity: 0.6">  merge</span>                     
                            
<span style="color: #0000c0; font-weight: bold">  base             deploy OK</span>
<span style="color: #c00000; font-style: italic">  + overlay        deploy OK</span>
<span style="color: #c00000; font-weight: bold; font-style: italic">  = merged         deploy OK</span>
                            
</pre>
<!-- outputgen:end -->
