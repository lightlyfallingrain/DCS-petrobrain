---
name: finite-guard-is-not-a-sanity-bound
description: Reviewing a law_is_finite/isfinite fix in BL-16's flight law — mutate the brief's literal version too, and look past finiteness for finite-but-huge paths (tan near 90 deg, math.deg overflow) that clamp to a hard-over stick just like inf did.
metadata:
  type: feedback
---

When reviewing a non-finite guard fix on a control path (Q-b, `read_estimator_raw`, 2026-12-01):

1. **Run the brief's literal wording as a mutant, not only the reverted-guard mutants.**
   The implementer departed from the brief (vector velocity all-or-none instead of per component).
   Running the per-component version against the new test showed it *raises* for `vec_y`/`vec_z`
   (nil into `est_ring_push`'s `sum_v`), so the departure fixed a real defect and the test holds
   it. Reading alone would have left "agree" as an opinion.
2. **A finiteness check is not a sanity bound.** ±inf on a rate clamps to a finite hard-over stick
   that no output hold or U44 release sees. The same shape survives for any *finite* huge value:
   `est_euler_rates`' `phi_dot` uses `tan(theta)` with no `cos` floor (psi_dot has one), and
   `math.deg` overflows a finite read above ~3e306. Ask "what finite value produces the same
   clamp?" after every isfinite fix.

**Why:** "Sane values, always" (root CLAUDE.md, 2026-11-29) is about plausibility, and the
dangerous failure is the finite-but-wrong value no hold can see — the implementer's own finding.

**How to apply:** for a guard review, mutate per guard × {NaN, +inf, −inf} plus the brief's
literal form; then list finite-but-implausible paths to the same output as optional/backlog.

Related: [[nan-and-inf-take-different-paths-in-the-law]].
