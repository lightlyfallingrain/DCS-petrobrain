---
name: feedback_adjacency_set_built_from_wrong_cell_not_wrong_vertex
description: When a function computes "the cells adjacent to this specific vertex/corner" from the owning cell's own coordinates plus a fixed +-1 offset instead of from the corner/offset actually passed in, check whether it silently includes a value that is correct for the *sibling* corner but not this one -- cheap to verify by calling the function directly with a minimal fake, no real data needed.
metadata:
  type: feedback
---

`tools/graticule.py`'s `_Reader._at_border(cell, corner)` (RC-4, U20 correction 6) computes the
cells across a vertex's parallel as:

```python
row = cell[0] + (1 if corner[0] else -1)
across = [(row, lon) for lon in (cell[1] - 1, cell[1], cell[1] + 1)]
```

The two cells actually incident on *this* vertex are at `cell[1] + corner[1] - 1` and
`cell[1] + corner[1]` -- values that depend on `corner[1]` (which corner of the cell this is), not
on `cell[1]` alone. Using `cell[1] - 1, cell[1], cell[1] + 1` unconditionally is the union of both
corners' own correct pairs plus one value belonging to neither. At an interior vertex this never
changes the answer (the real neighbour, if present, is always in the over-broad set too). At the
edge of the surveyed data, where the real neighbour is genuinely absent, the extra irrelevant value
can still exist elsewhere in the dataset and get read as "another sheet's cells lie across" --
a false positive that only a chart-edge case can trigger, which is exactly why no existing test
(all built as small, fully-interior synthetic grids) caught it.

**How to apply:** when a function takes a `(cell, corner)`-shaped argument and then builds an
adjacency/neighbour set using only `cell`'s own coordinates plus a fixed offset range (not
`corner`'s own component), re-derive by hand which two (or four) neighbours are *actually* incident
on that specific corner, and compare against what the code computes. Verify by calling the private
method directly with a minimal fake object (no synthetic chart image needed) -- this one reproduced
in under a dozen lines once the geometry was worked out by hand, far cheaper than trying to trigger
it through a rendered-chart test.
