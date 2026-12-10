---
name: feedback-color-threshold-reuse-needs-visual-check
description: Reusing a prior session's color-threshold search box for a chart symbol still needs a by-eye check before trusting the centroid
metadata:
  type: feedback
---

A prior session's (or your own earlier) color-threshold pixel search (e.g. an `is_navy`/`is_dark`
classifier over a fixed `(x0,y0,x1,y1)` box) can silently match the wrong feature when reused
without re-verifying visually. On `hq-chart-layers` Stage 2c, the Stage 2a investigator's own
`find_blobs.py` had an "ALEPPO_navaid" search box that actually matched a teal aqueduct line, not
the intended dark-ink navaid circle — both pass a loose "dark, blue-leaning" RGB threshold on a
JOG-A-style chart. It was only caught because the resulting gate residual (17 km) was a visible
outlier even against an already-large error floor; a quieter context (smaller baseline error, or no
independent cross-check) would have let it through.

**Why:** a reused search box encodes "where I looked last time," not "what the feature actually
is" — it has no memory of *why* that box was chosen, and chart symbols placed close together (a
leader-line circle near a text box, near a river/boundary line) can collide in a narrow window.

**How to apply:** before trusting any color-threshold centroid pulled from a previous session's
script (your own or another agent/role's), render the exact search box as an image and look at it.
If the matched-pixel count is implausibly low/high for the symbol's known size, or the resulting
residual is an outlier relative to sibling points measured the same way, re-derive the box from a
fresh crop rather than trusting the inherited one. This is the same discipline a fresh pick already
gets — reuse doesn't exempt it.
