---
id: block
title: Block
group: composition
order: 1
align: center
---

# Block

[spacer]

[zoom:0]

immutable rectangle of Cells - the composition unit

[spacer:2]

```python
block = Block.text("hello", Style(fg="cyan"))
# block.width = 5, block.height = 1

block.paint(buf, x=10, y=5)  # copy into buffer
```

[spacer]

↓ for more detail

[zoom:1]

`Block` stores rows of `Cells` - **immutable**

[spacer]

```python
block = Block.text("hello", Style(fg="cyan"), width=8)
block.width, block.height   # 8, 1
block.row(0)                # a row of Cells

blank = Block.empty(8, 2)   # space-filled
```

[spacer]

compose via `join`, `pad`, `border`

[zoom:2]

from `painted/core/block.py`

[spacer]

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

<!-- docgen:begin py:painted.core.block:Block.paint#signature -->
```python
    def paint(self, buffer: Buffer | BufferView, x: int = 0, y: int = 0) -> None:
```
<!-- docgen:end -->
