# Review: BL-B154 amendment 15 build (card 12's fix, D15-1 to D15-7)

DCS World video game add-on; the simulated Mi-24P. Reviewed diff `12e180d8..95b36c95` on
`feature/bl-b154-one-law` against `plans/flight-law-one-law/plan.md` 1.26 (D15-1 to D15-7, tests
(cx) to (dd)), `diagnosis-card12.md`, `alignment.md` (amendment 15, ALIGNED), and the build record
appended to `implementation-stage1.md`.

### Review Summary

The build closes card 12's exact failure (frozen collective, unbounded sink, no speed-up, no
plan recovery on a reversed goal) and matches the plan's seven decisions. Every new constant is
bounded, sourced and an in-flight key; every new/changed read of a possibly-missing value goes
through `finite`/`valid` before use, so no NaN/inf can reach a control output — "sane values,
always" is respected, and D15-3 states and builds to the root `CLAUDE.md` rank (controllability,
then protective, then routine) explicitly. Tests are not decorative: (cy)'s ladder and (dc)'s
"seed also removed" case directly re-fly card 12's exact state (pedal stop unknown, slow descent)
and assert the height stays in band — this is the regression test for the failure that matters
most, and it passes for the right reason (traced through `M.pedal_stop`/`M.line_ped`, not a
tautology). Mutation testing is used appropriately (D15-5 out, D15-4 out, the fast clock out,
clause (d) out, the floor's margin out, the blend off, etc.), and one mutation (the take left
reading the un-blended rest) caught a real gap no existing test watched, which is exactly the
discipline the project asks for.

The six disclosed departures are all reasonable and well-reasoned: clause (c) dropping its
`line_ped <= 0` gate is consistent with Diagram 18 (the floor's margin exception and the
speed-up firing are concurrent, not conditional on each other); the take reading `beta_use` is a
correct completion of "one value for every reader" caught only by mutation; the (cy)/(cz)/(db)
timing and toy-fidelity notes are disclosed with numbers, not hand-waved.

One undisclosed departure was found (below) — low risk today, but outside what D15-1 names and
not reported among the six.

### Required Fixes

1. **`pedal_ceiling_gate` and `learn_pedal_ceiling` (`flight_control.lua:5683`–`:5729`) were
   changed to read `flight_profile.ACTIVE.pedal_ceiling_seed_positive`/`_negative` directly,
   in place of the `profile` parameter's own fields, even though both functions keep taking
   `profile` and still read `profile.pedal_ceiling_margin`/`write_bias_settle_band`/etc. from
   it.** D15-1 names exactly two lines for this change (`:5893`, `:5894`, the `measured.*`
   seam) — "the same expression `pedal_ceiling_gate` already uses," not a change to
   `pedal_ceiling_gate` itself. This reads as an unintended effect of a text search/replace run
   too broadly, and it is not among the six departures the implementer reported. It is harmless
   today only because the sole call site (`:5751`, `local profile = flight_profile.ACTIVE`)
   always passes `ACTIVE` in — so every existing and new test passes regardless. But the two
   functions now silently ignore part of their own `profile` argument, which is exactly the kind
   of hidden coupling a future test (or a future reader passing a scratch profile to test the
   gate/learner in isolation, as the bench already does for other pedal-ceiling functions) would
   be surprised by. Revert these two sites to read `profile.pedal_ceiling_seed_positive`/
   `_negative` as before, so the only change in `flight_control.lua` is the one D15-1 specifies.

### Optional Refinements

- The reflowed `or` continuation lines introduced in this diff (e.g. `learn_pedal_ceiling`'s
  `local cur = fc_pedal_ceiling.positive\n        or flight_profile.ACTIVE...`) lose the
  indentation the surrounding code uses for a wrapped boolean expression (compare the new
  `pedal_ceiling_gate` lines, which do indent the continuation, against `learn_pedal_ceiling`'s,
  which do not). Cosmetic only — no Lua formatter is run on this project — but worth a pass if
  required fix 1 is addressed by hand anyway.
- `step_yaw_out`'s new sink clause (`sink = -inp.w > -height_row(...).v_lo`) relies on Lua's
  NaN/inf comparison semantics (a NaN comparison is always false, so a non-finite `inp.w` safely
  defaults the clause to not-firing) rather than an explicit `finite()` guard the way
  `M.pedal_stop`/`M.line_ped`/`M.beta_rest_used` do. The result is correct and matches "a missing
  reading makes its own clause false," but it is implicit where the rest of this amendment's new
  code is explicit; an explicit `finite(inp.w)` guard would read the same to a future maintainer
  without relying on remembering Lua's comparison-with-NaN behaviour.

### Review Confidence

Full read of the diff (all 15 touched files), the plan's 1.26 section in full, the diagnosis, the
alignment amendment-15 section, and the implementer's build record. Ran `ruff format --check`,
`ruff check`, `mypy --strict` (`src` and `tools/replay_one_law.py`), `luajit -bl` syntax checks on
every touched Lua module, and the full `not slow` test selection for `aircraft-layer` (2547
passed, 18 xfailed) plus the amendment's own four test files directly (621 passed, 16 xfailed) —
all green. Spot-verified the two ≥80 km/h bench cases the implementer named as moved by D15-5
pass, and confirmed `_DIGEST14`'s slow-flight scenario is unchanged by this diff (pre-existing).
Did not re-fly card 12 live (that is the DoD/acceptance step, not this review's).

## Verdict

**CHANGES REQUIRED** — one required fix (above), mechanical and small: revert
`pedal_ceiling_gate`/`learn_pedal_ceiling` to read the `profile` parameter instead of
`flight_profile.ACTIVE` directly. No behavioural change is expected once reverted (the sole call
site already passes `ACTIVE`); this is a correctness-of-scope fix, not a correctness-of-behaviour
one. Once addressed, the build is APPROVED as the implementation of plan 1.26.

## Re-review (2026-12-14)

Diff `ad576d23..96a509ec` (also checked out as `rerev15`, from a diverged worktree, clean tree).

**Required fix 1, confirmed**: both sites in `flight_control.lua` (`pedal_ceiling_gate`'s
`ceiling_positive`/`ceiling_negative` locals, and `learn_pedal_ceiling`'s `cur` local, now in
`profile.pedal_ceiling_seed_positive`/`_negative`) read the `profile` parameter again, not
`flight_profile.ACTIVE`. The seam the fix must leave untouched — `measured.pedal_ceiling_positive`/
`_negative` at `:5899`/`:5901`, D15-1's own two lines — still reads `flight_profile.ACTIVE.*`
directly, unchanged. `command_for`'s call site (`:5751`, `local profile = flight_profile.ACTIVE`)
is also unchanged, so the fix is behaviour-neutral exactly as the review predicted.

**Scope**: `git diff --stat` shows only the two required lines (3 occurrences, +/-6) in
`flight_control.lua`, the optional-refinement's `finite(inp.w)` guard (+/-1) in
`flight_law_one.lua`, the new test file, and the implementation note — nothing else moved. The
optional refinement (explicit `finite()` guard on `step_yaw_out`'s sink clause, replacing the
NaN-comparison-semantics reliance) was also applied; `finite` is the module's existing
nil/NaN/inf helper (`flight_law_one.lua:67`), so this is in keeping with the rest of the
amendment's explicit-guard style and was correctly optional, not required.

**New test** (`test_flight_control_pedal_ceiling_profile_lua.py`): extracts both functions
textually and runs them against a chunk where `flight_profile.ACTIVE`'s seed (1.0) and the
passed `profile`'s seed (0.5) deliberately disagree, so a function reading the wrong one produces
a different, wrong number — this is a real discriminating test, not a tautology; the
implementation note records it was run red against the pre-fix code and green against the fix.
Both assertions (`pedal_ceiling_gate`'s true/false split at the two seeds, `learn_pedal_ceiling`'s
stepped value, `0.504` vs. the `0.999` ACTIVE would give) are checkable arithmetic, not a vacuous
pass/no-crash check.

**Checks run** (aircraft-layer, this worktree, main checkout's `.venv` since this worktree has
none — no symlink committed):
- `ruff format --check src tests tools`: 108 files already formatted.
- `ruff check src tests tools`: all checks passed.
- `mypy src` and `mypy tools/replay_one_law.py` (run from inside `aircraft-layer/`): success, no
  issues, both.
- `luac5.1 -p` on both touched Lua files: both OK.
- `pytest tests -q -m "not slow"` (full fast selection, not just the touched files): **2549
  passed, 18 xfailed**, 0 failed — up from the original review's 2547/18 by the two new tests.

Nothing else in the diff changed; the two sites the reviewer named are the only two sites fixed,
and the optional note was addressed the same way the review suggested.

### Verdict

**APPROVED** — the required fix matches exactly what was asked, nothing else in scope changed,
all aircraft-layer checks pass. The build is the implementation of plan 1.26 (amendment 15, D15-1
to D15-7).

### Review Confidence

Full read: the whole diff (4 files), the original review's required fix and optional-refinement
text, the seam call sites (`:5751`, `:5899`, `:5901`) by hand, the new test file in full, and the
implementation note's own entry for this fix. All stated checks run directly in this pass, not
taken on report.
