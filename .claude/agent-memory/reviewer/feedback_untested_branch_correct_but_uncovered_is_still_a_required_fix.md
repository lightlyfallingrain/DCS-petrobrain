---
name: feedback_untested_branch_correct_but_uncovered_is_still_a_required_fix
description: A deliberately-designed, documented branch of logic (not a corner case stumbled into) with zero automated test coverage is a required fix even when hand-verification shows it currently behaves correctly -- found in raster-chart-viewer's sheets.py reload/refit recompute-vs-fallback path (HQ chart layers, RC-4 Stage 3), where every existing persistence test reloads with the *same* fit object, so the fallback branch the module's own docstring calls out as intentional was never exercised by anything.
metadata:
  type: feedback
---

Reviewing Stage 3 of `plans/hq-chart-layers/plan.md` (`sheets.py`'s `SheetStore._mark_from_disk`):
the module docstring explicitly describes a design decision -- on load, re-derive a mark's chart
px from its stored DCS x/z under *whatever fit is active now*, falling back to the originally
stored px only if that point is off-chart under the newly-loaded fit ("a mark is never silently
dropped for it"). This is real, intentional logic (`recompute_point`/`recompute_size` helpers,
~115 lines), not dead code or a defensive afterthought.

Every test that exercises reload (`test_persistence_across_restart` in both `test_sheets.py` and
`test_server.py`) constructs the reloaded `SheetStore` with the *exact same* `ChartFit` object or
file the sheet was created under. So the "recompute succeeds" branch is trivially exercised
thousands of times, and the "recompute fails, fall back to stored px" branch -- the entire reason
this logic exists, per the module's own docstring -- has never once run under test.

I did not take the docstring's word for it. Wrote a short probe (construct a `SheetStore`, publish
a mark under fit A, then construct two *fresh* `SheetStore`s pointed at the same state file under
fit B (point goes off-chart) and fit C (point stays on-chart, different scale)) and ran it
directly. Confirmed both branches behave exactly as documented: fit B keeps the stale px, fit C
recomputes with the new scale. The logic is correct today.

**Still called it a required fix**, not optional, because: (1) it is provenance-sensitive code --
the whole point of storing raw x/z alongside px is so a later refit (Stage 2, not yet built) can
re-derive positions correctly, and that is precisely the moment this untested branch will matter
for real; (2) the fix is cheap (the probe script I wrote for verification is directly adaptable
into two `test_sheets.py` cases); (3) "I checked it by hand and it's fine" does not survive the
next person who touches this file without knowing the fallback branch exists, because nothing red
would tell them they broke it.

**How to apply:** when a module's own docstring names a deliberate branch ("falls back to X only
if Y fails", "the else-branch exists because...") and that reasoning doesn't match a scenario any
existing test actually sets up (here: "a different fit" vs. every test's "the same fit"), treat it
the same as a guard or exemption with no test defending it (`.claude/agents/reviewer.md`'s "Verify
by mutation" section) -- confirm by hand if there's time, but flag the missing automated coverage
as required regardless of what hand-verification finds, because hand-verification is this review's
finding, not a standing guarantee for the next change.
