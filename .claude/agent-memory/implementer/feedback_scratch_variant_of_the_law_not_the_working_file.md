---
name: feedback-scratch-variant-of-the-law-not-the-working-file
description: BL-16 flight law -- measure before/after and prototype variants by pointing the test harness's _FLIGHT_CONTROL_LUA at a scratch copy, never by editing and restoring the working file (a hook can discard the working copy; a worktree refuses compound git+redirect commands)
metadata:
  type: feedback
---

`test_flight_control_law.py`'s `_run`/`_s12_run` (and `test_flight_control_lua.py`'s `_run`) read
the law from the module-level `_FLIGHT_CONTROL_LUA` Path at call time, so a tiny runner
(`sys.path.insert(0, "tests")`, plus `"src"` for the lua-harness file, which imports `schema`)
can set `law._FLIGHT_CONTROL_LUA = Path(<scratch copy>)` and run any snippet or digest against
any version of the law. Base copies: one plain `git show <sha>:aircraft-layer/... > <scratch>`
per command (the worktree guard refuses git combined with other commands or redirections in
one line). Variants: a small Python script doing asserted `str.replace` on a copy.

**Why:** 2026-12-01 review fixes. Editing the working file and restoring it by checksum works
for a one-line counterfactual, but a reverting `git checkout -- <file>` on a dirty path is
blocked by a hook and in one case still discarded the edit (the attempt survived only because a
scratch copy existed). Four scratch variants (floor `w_ref` follow, two terrain-following
readings, the nose feed-forward before/after) each took one command against unmodified tree state.

**How to apply:** for any "measured before/after" number or "tried in scratch, not committed"
claim on this module, run it against scratch copies; keep the working tree only for what will be
committed. Save an abandoned attempt as a scratch copy (or a WIP commit) *before* reverting.
