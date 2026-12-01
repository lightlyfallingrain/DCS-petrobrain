---
name: feedback_moved_fixture_compare_mutation_red_sets
description: when an implementer moves existing test fixtures to satisfy a new gate (e.g. BL-16 U42 moved TestPedalCeilingEase 144 -> 40 km/h), drop each other gate condition on BASE and TIP and compare the red sets -- that, not "all tests still pass", proves the move kept coverage; also counter/reset paths of a new hold mechanism are the usual unpinned part
metadata:
  type: feedback
---

When a change moves existing tests into a new regime because a new gate would otherwise make them
pass vacuously, check the move by mutation on both trees: drop each *other* condition of the gate
one at a time, run the moved class on base (old fixture) and on tip (new fixture), and compare
which conditions go red. Identical red sets = the move lost nothing; a condition red on base but
green on tip = coverage silently lost. Conditions green on both are a pre-existing gap, reported
as such, not charged to the change.

**Why:** BL-16 U42 review (2026-12-01). The implementer's reason for the move was sound, but
"all six still pass" cannot distinguish a kept check from a vacuous one. The comparison showed
identical sets (height margin, near-ceiling red on both; terrain/floor/a_ref_h green on both).

**How to apply:** any diff that edits a fixture's operating point (speed, height, mode) alongside
a new gate. Swap base files in with `git checkout <base> -- <paths>`, mutate, then restore — the
destructive-checkout hook may object to the restore; a tagged stash or a clean `git status`
check after is the safe path.

Companion lesson from the same review: for a new "held for N seconds -> act" counter, mutate
each reset/skip path separately (finite reset, take reset, paused-frame skip, each call site).
In U44 the finite reset and the ordinary call site were pinned, the take reset, paused-frame
skip and the not-primed call site were not. See [[project_output_hold_masks_read_guards_in_finite_tests]].
