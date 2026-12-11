---
name: hq-chart-layers-stage2-3-clicks-review
description: RC-4 Stage 2.3 (clicks/undo/--watch/crossing-dot-rework) review outcome -- approved with one minor mypy fix; flags Stage 2.4's off-grid-seam data-model gap.
metadata:
  type: project
---

Reviewed `e8344f68..dddb86f0` on `feature/hq-chart-layers` (full review:
`plans/hq-chart-layers/review-stage2-3.md`). Verdict: APPROVED WITH MINOR FIXES.

**What held up well**: click validation/caps/revision semantics, `decideTap`'s structural
flagged-dot-beats-seam precedence (never a special case, `hit.kind` literally never re-read while
flagged), `--watch`'s override-beats-automation guarantee, and the `parseResults`-before-`results`
early-return fix the implementer self-flagged.

**Required fix found**: `tests/test_chartlines.py:364` -- a new test's bare
`overrides = {"p36:35": "seam"}` infers `dict[str, str]` under `mypy --strict` (no bidirectional
inference since the dict isn't passed inline, unlike the pre-existing sibling test that is), so
it fails `build_results`'s `dict[str, Override]` param. Not caught by `commit-quality-gate.sh`
(which only runs `mypy src`, never `tests/`), but a real strict-mode regression in a file the
*prior* Stage 2.1/2.2 review had explicitly held to this bar. **Lesson: when a prior review
explicitly checked `mypy --strict` on specific test files beyond the committed gate's own scope,
re-run it on those same files next round too -- the gate won't, and the bar silently erodes if
Reviewer doesn't keep applying it.**

**Flagged for Stage 2.4, not a 2.3 defect**: the user's border report measured a real seam that
is *not* on a whole-degree graticule line (~36.19-36.24N, non-degree-aligned). `CLICK_KINDS`'s
`seam_toggle` can only toggle an edge matching `_EDGE_KEY_RE` (whole-degree only); the off-grid
measurement was captured entirely outside the schema, in an ad hoc gitignored
`*.user-borders.json` file no code reads. The plan's own "Risks & Unknowns" already named this
risk and said "do not build a free-form seam tool unasked" -- correct restraint at the time, but
the risk has now materialized, so Stage 2.4 needs an explicit, numbered plan decision for how a
non-degree-aligned seam enters the click/results data model before it is built on top of the
current whole-degree assumption baked into `_EDGE_KEY_RE`/`paper_sheets.py`/`segments[].id`.

See also [[provenance_confidence_pattern]], [[project_hq_chart_layers_stage2_1_2_review]].
