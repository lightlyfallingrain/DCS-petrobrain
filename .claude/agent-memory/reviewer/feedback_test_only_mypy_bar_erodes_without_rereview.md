---
name: test-only-mypy-bar-erodes-without-rereview
description: commit-quality-gate.sh only runs `mypy src`; a prior review that extra-checked test/tools files for mypy --strict must be re-applied every subsequent round, or the bar silently erodes.
metadata:
  type: feedback
---

On raster-chart-viewer (and likely every subproject with the same gate shape): the committed
`commit-quality-gate.sh` runs `mypy <subproject> src` only -- never `tests/` or `tools/`. The
Stage 2.1/2.2 review of RC-4 (hq-chart-layers) went further on its own initiative and ran
`mypy --strict` against `tools/chartlines.py` and all four new test files, reporting them clean.
The very next round (Stage 2.3) added a new test with a real `mypy --strict` regression
(`tests/test_chartlines.py:364`, a bare dict literal losing its `Literal` narrowing) that the
mechanical gate could never have caught, and that round's own implementation log never claimed to
have checked (`mypy --strict src` only).

**Why:** a self-imposed bar that isn't mechanically enforced decays the moment nobody re-applies
it. The previous reviewer's diligence bought exactly one round of coverage, not a standing
guarantee.

**How to apply:** whenever a previous review extended `mypy --strict` checking beyond what the
subproject's own committed gate runs (grep `commit-quality-gate.sh`'s `run_in "$sub" "$sub mypy"`
line to see what it actually covers), re-run that same wider check on this round's new/changed
files too -- don't assume the extension carried forward. This is a different failure mode from
"trust but verify the implementer's reported log" ([[feedback_rerun_mypy_dont_trust_log]],
[[feedback_verify_mypy_cwd_claims_by_reproduction]]): there the implementer's own claimed scope
was wrong; here the implementer's claimed scope (`mypy --strict src`) was accurate and honestly
narrower than the previous round's self-imposed bar, and only re-running the wider check myself
caught the gap.
