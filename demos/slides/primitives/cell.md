---
id: cell
title: Cell
group: primitives
order: 1
align: center
---

# Cell

[spacer]

[zoom:0]

the atomic unit: one `character` + one `style`

[spacer]

```python
cell = Cell("A", Style(fg="red", bold=True))
```

[spacer]

↓ for more detail

[zoom:1]

`Cell` is a frozen dataclass - **immutable** by design

[spacer]

```python
@dataclass(frozen=True)
class Cell:
    char: str
    style: Style

EMPTY_CELL = Cell(" ", Style())
```

[spacer]

`EMPTY_CELL` is the default for unfilled buffer positions

[zoom:2]

from `painted/core/cell.py`

[spacer]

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
