---
id: table
title: Table
group: components
order: 5
align: center
---

# Table

[spacer]

`Table` + `ListState`

[spacer]

[demo:table]

[spacer]

```python
table = Table(rows, columns=["name", "type"])
state = ListState().with_count(len(rows))

block = table.window(state, width=32, height=5)
```
