---
name: project_rc3_harppi_implementation_log_gap_recurrence
description: plans/rc3-chart-measuring/implementation.md went stale a second time -- its Harppi-stage entry documents only the first harppi commit (H1-H8); eleven later commits (H9-H16, U28-U32, 2026-12-09) landed real user-approved behaviour with no implementation.md entry at all. Same failure shape as project_rc3_direct_commits_skip_docs, same plan file, not fixed after that backfill.
metadata:
  type: project
---

Reviewing `feature/rc3-harppi` (`plans/rc3-chart-measuring/review-harppi.md`, 2026-12-09): a plain
grep of `implementation.md` for `H9`...`H16`/`U28`...`U32` returns nothing, even though all of it
is built, tested, and listed in `harppi-spec.md`'s own Approval section as what the user
live-tested. `implementation.md`'s "Harppi stage" section stops at the first commit (`18aff72f`,
H1-H8, "51 tests... total 170") and was never extended for the eleven commits that followed on the
same day/branch (the hinge-axis swap, bow-tick configurability, both Shift-drag free-adjust modes,
the ruler's U28-U32, Cmd-Z undo).

**This is the same shape `project_rc3_direct_commits_skip_docs.md` already found and backfilled on
this exact plan file** (a batch of quick, iterative commits — several driven by short live-test
feedback loops rather than a single Architect→Implementer pass — leaves `implementation.md`
behind). That memory's backfill (review-4.md's "Fifth pass" section) did not make the pattern stop
recurring on later batches of the same plan; it only fixed that one batch.

**How to apply:** on `plans/rc3-chart-measuring/` specifically (and by extension, any plan whose
workflow is "ship a small change, get live feedback, ship the next small change" rather than one
planned stage per Implementer pass), do not infer from `implementation.md` having *a* section for
the feature that it covers the *whole* branch. Grep the plan's own spec file for every decision id
(`H[0-9]+`/`U[0-9]+` here) and cross-check each one against `implementation.md` by hand — the
mechanical ledger does not reach this plan at all (see
`feedback_ledger_script_misses_inline_answered_plans.md`), so this cross-check is entirely manual,
every time, on this plan.
