---
name: feedback-scratch-variant-of-the-law-not-the-working-file
description: BL-16 / BL-B154 flight laws -- measure before/after against a commit by pointing the test harness at scratch copies (BL-16 _FLIGHT_CONTROL_LUA; the one law's paths are baked into _PREAMBLE, replace them there), never by editing the working file; write git-show copies from Python (worktree refuses git+redirect)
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

**The one law (BL-B154) differs:** `test_flight_law_one_lua.py` bakes the law and profile paths
into the string `_PREAMBLE` at import, so setting `_LAW_LUA` afterwards does nothing; replace the
two path strings inside `t._PREAMBLE` instead (`t._PREAMBLE.replace(t._LAW_LUA.as_posix(), copy)`,
same for `_PROFILE_LUA` -- a commit's profile matters as much as its law). Write the base copies
from Python (`subprocess.run(["git", "-C", wt, "show", f"{rev}:{path}"])` then `write_text`): on
2026-12-06 the worktree guard refused even `git show ... > file` once a `cd` or `&&` was in the
line. That gave a before/after table of amendment 6's whole bench in two commands, and the
attribution of an un-xfailed case to one commit of three.

**Why:** 2026-12-01 review fixes. Editing the working file and restoring it by checksum works
for a one-line counterfactual, but a reverting `git checkout -- <file>` on a dirty path is
blocked by a hook and in one case still discarded the edit (the attempt survived only because a
scratch copy existed). Four scratch variants (floor `w_ref` follow, two terrain-following
readings, the nose feed-forward before/after) each took one command against unmodified tree state.

**How to apply:** for any "measured before/after" number or "tried in scratch, not committed"
claim on this module, run it against scratch copies; keep the working tree only for what will be
committed. Save an abandoned attempt as a scratch copy (or a WIP commit) *before* reverting.
