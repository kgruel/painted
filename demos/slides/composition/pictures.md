---
id: pictures
title: Pictures
group: composition
order: 5
align: center
---

# Pictures

[spacer]

[zoom:0]

a picture is data and how it's arranged: `Table`, `Tree`, `Chart`, `Flame`

[spacer]

a `Block` is drawn already; a picture draws itself once it knows its width

[spacer]

↓ for more detail

[zoom:1]

`picture.block(width, fidelity)` → `Block`

[spacer]

how a value reads (`1.8G`, `degraded` in yellow) comes from its type, in every picture

[spacer]

`fidelity.depth` is how much to show: 0 for `-q`, 1, 2 for `-v`, 3 for `-vv`

[zoom:2]

```python
from painted import Chart, Table, Tree, draw, paint

paint(Table(services, more=["latency"]))
paint(Chart(services, "memory"))
paint(Tree({"eu": {"api": "ok"}}))

block = Table(services).block(width)
word = draw(services[0].state)
```
