# BL-B154 amendment 16 (Stage 5, breaks): review

DCS World video game add-on; the simulated Mi-24P. Reviewed `90443027..81f0d377` on
`feature/bl-b154-one-law` against `plans/flight-law-one-law/plan.md` section 1.27 (D16-0 to
D16-7, with the U110 revision of D16-1 and the "Amendment 16 answered 2026-12-14" block),
`explore-stage5.md`, `alignment.md`'s amendment-16 section, `implementation-stage5.md`'s log and
its four declared deviations, and root `CLAUDE.md` (sane values, tunables, actions/params/when).
Review done directly in the feature's own worktree, no code changed by this pass.

## What was re-run, not just read

- **(cl) digest**: re-built the base copy (`git show 90443027:...flight_law_one.lua`) and re-ran
  `plans/flight-law-one-law/bench/stage5_digest.lua` myself. Reproduced the log's numbers exactly
  (same 6 bit-for-bit cases, same 3 `DIFFERS` cases at the same steps, same values down to the
  9th decimal). Then mutated the working copy twice to confirm the harness is not vacuous: (1)
  mutated a line always exercised in level flight (`a_f`'s own formula) — every "no break" case
  immediately read `DIFFERS at step 1`; (2) mutated `floor_in_force`'s non-break branch — no
  visible difference, because none of the digest's cases ever bind the floor (expected, not a
  defect). Reverted both mutations; `git status --porcelain` clean throughout.
- **(dm) gate**: re-ran `test_o4_the_bench_gate` for the amendment's new 250/280 km/h break cases
  and reproduced the log's `min_left`/nose-range numbers. Then mutated `break_max_bank_deg` from
  40 to 60 in `flight_profile.lua` and re-ran: 6 of the 8 new parametrizations failed
  (hand-back, `min_left` 0.58), confirming the gate actually fails on a real regression rather
  than passing by construction. Reverted; clean tree confirmed after.
- Re-ran `fast-tests.sh` for both subprojects (aircraft-layer: 2360 passed/18 xfailed;
  body-layer: 2980 passed/4 xfailed — both match the log exactly), `mypy src` in both
  subprojects (clean), the new test files directly, and `luac5.1 -p` over every touched `.lua`
  file (clean).
- Re-ran `ruff format --check` and `ruff check` per touched file rather than trusting the log's
  "pass" — this is where Required Fix 1 was found (below).

## Plan/code tracing

D16-1 to D16-7 were each traced against the corresponding code:

- **D16-1 (speed goal, U110-revised)**: `law_break_goal`'s pre-existing stored-goal branch is
  untouched; the new `ias_now` parameter is read only when `state.speed_goal_mps` is non-finite,
  exactly as the "Amendment 16 answered" paragraph requires. The alignment.md Finding 1 (stale
  IAS-based wording in Diagram 19 and the Decisions-block preamble) was already fixed at the base
  commit (`90443027`, "plan check... carried into the diagram, decisions, co-moving row and test
  (dk)") — confirmed by reading both preamble sites and Diagram 19 as they stand now; all read
  the stored-goal formula.
- **D16-2 (`M.break_spare`)**: matches the formula in the plan field for field (firm line, `L`,
  `need`, `s_h`, `spare`); every non-finite/zero-config case returns 0, matches "unknown height is
  never read as height to spare."
- **D16-3 (slack row)**: `slack_targets`'s `in_break` branch sets `t.f = 0` unconditionally
  (correctly revising the pre-amendment "zero only while accelerating under 200" rule), and
  `t.u = s + (1-s)*ordinary`, `t.r = 1-s`, exactly as D16-3's table. The floor-binding early
  return is untouched, matching "a protection is an input, never a break rule."
- **D16-4 (both floors)**: `floor_in_force` gains the break term gated on `rate_override_deg_s`
  and `alt_goal_ref == "agl"`, raising (never lowering) the floor; both one-law call sites
  (`floor_line`, `step_ground`'s `g.f_eff`) now pass `profile.one_law`, so the ground-ahead need
  reads the raised floor too, as the plan's second-order note requires.
- **D16-5 (roll-out)**: `law_break_roll_out` is a pure function (the Implementer's own documented
  deviation — refactored off the module-local read before writing a test, matching this project's
  "show the red" convention and `test_flight_control_law.py`'s stated posture for `law_*`
  functions). `seam_break_roll_out` correctly gates on "still the break's own"
  (`fc_break_stamp_alt == fc_applied_stamp_alt`) and is called from both break-ending paths
  (in-band settle, and an ordinary heading/turn command via the new `break_ending_by_command`
  check, read before `law_apply_goal` clears the marker — matches the plan's explicit ordering
  note).
- **D16-6/D16-7**: constants and bounds match the plan's own numbers and ranges; `lift_short_test`
  is cleared at every take alongside `ped_stop_test`, matching the existing testing-aid
  convention (not a second mechanism).
- **Co-moving fields**: `fc_break_stamp_alt` is cleared at all five `fc_law = nil` sites, at the
  take, and inside `seam_break_roll_out` itself — verified by grep, not the table's own say-so.

## Required Fixes

1. **D16-6's trace requirement ("Trace: `ol_spare`, `ol_floor_f`...") was not built, and
   `implementation-stage5.md` states it was.** `step_wanted` writes `nx.dbg_spare` and
   `nx.dbg_floor_f` (`flight_law_one.lua:2402`, `:2449`), but `M.trace_fields`
   (`flight_law_one.lua:2862`) was never touched in this amendment — confirmed by `git diff
   90443027..81f0d377 -- .../flight_law_one.lua | grep trace_fields` (no hits) and by running the
   toy through `L.trace_fields(r.state)` directly: neither `ol_spare` nor `ol_floor_f` appears in
   the output. This breaks three things downstream, none of which any test in this batch
   exercises: (a) the plan's own D16-7(2) requirement that card 13's debug tool print "`ol_spare`'s
   lowest"; (b) `body-layer/tools/flight_test.py`'s new `_break_poll`, which reads
   `r.get("ol_spare")` at line 760 and will print `spare_lo=n/a` on every real break, silently; (c)
   the replay tool's ability to show these fields at all (its parser is generic, as claimed, but
   there is nothing for it to parse). The control-left guard (`ol_left`) is unaffected — that
   field was already in `trace_fields` before this amendment. **Fix**: add `ol_spare` and
   `ol_floor_f` to `M.trace_fields`'s format string and argument list (reading
   `state.dbg_spare`/`state.dbg_floor_f`, the same pattern every other `ol_*` field uses), and add
   a one-line regression test (a break run through the toy, grep the trace string for both keys)
   so this class of gap cannot recur silently — nothing in (dh)/(di)/(dj)/(dm)/(dn)/(do) exercises
   `trace_fields`'s wire format at all, which is how this shipped with every test green.

2. **`ruff format --check` fails on `aircraft-layer/tests/test_flight_law_one_lua.py`**, a file
   this amendment touched, contradicting `implementation-stage5.md`'s "pass (after `ruff format`
   passes on the touched/new test files...)". Re-run directly: `ruff format --check
   tests/test_flight_law_one_lua.py` reports 1 file would be reformatted — a double blank line at
   line 986 and the new `_PITCH_UPS` entries (lines ~1009-1034, the five break cases at 250/280
   km/h) written as single-line tuples where ruff's formatter wants them expanded, same shape as
   the neighbouring `P1`/`P2` entries already in the file. Mechanical: `ruff format
   tests/test_flight_law_one_lua.py` and commit the result; this does not touch any assertion.
   (The unrelated `research/2026-10-06-unit-id-join-reduce.py` finding from the same `ruff format
   --check .` run is pre-existing debt, not touched by this diff, and out of scope here.)

## Optional Refinements

- `mypy tests/test_flight_control_break_roll_out_2026_12_14.py` (run by name, since the project's
  own gate is `mypy src` and does not cover `tests/`) reports 3 `attr-defined` errors: importing
  `law` from `test_flight_control_law_simple_break_2026_12_03` as `simple_break.law` is an
  implicit re-export mypy objects to. Not a required fix — the project's defined Verification
  command for this subproject is `mypy src`, which is clean, and no prior test file in this
  codebase uses (or needed) an explicit `__all__`/import-alias to suppress this. Worth a
  `from test_flight_control_law_simple_break_2026_12_03 import law as simple_break_law`-style
  cleanup if the file is touched again, not on its own.
- (dj)'s "within 10% of 60 m at 20 s after the end" is checked at the end of the test's full 40 s
  run rather than at exactly roll-out+20s (the 90°-break band time at 60 m/150-200 km/h is
  ~12.5-14.3 s per D16-0, so the run comfortably covers the 20 s window and more). This is a
  stricter check than the plan's literal wording (longer settling time required), not a weaker
  one — fine as is, noting only because a future reader comparing wording to code might wonder.
- `implementation-stage5.md`'s "(cl) the digest" section and the plan's own test list could note,
  for the next reader, that the digest script takes two positional arguments
  (`ROOT`, `<base_copy_path>`) — the usage comment at the top of `stage5_digest.lua` has this
  correctly, but a first-time run with only `$PWD` fails with an unhelpful Lua traceback rather
  than a usage message. Cosmetic.

## Design/plan-alignment notes (confirmed, not new findings)

- Finding 1 from `alignment.md`'s amendment-16 CONCERNS pass (U110's revision left stale in
  Diagram 19 / the Decisions-block preamble / test (dk)) was fixed at the dispatched base commit
  (`90443027`) before any Stage 5 code was written — confirmed by reading the current plan text
  at all three sites named in that finding, and by test (dk)'s own cases, which are written to the
  stored-goal formula throughout (`230 km/h with 250 km/h stored -> 250`, not `230`).
- The declared deviations in `implementation-stage5.md` (D16-5's pure-function refactor; no
  separate toy `c_top`; D16-7's main-loop pieces first reported as "not built, out of this task's
  scope" and then built anyway in the log's own later "D16-7's main-loop aids" section, once the
  main loop picked them up) are each accounted for, consistent with the plan's own "do not
  reinvent the wheel" and "actions/params/when" shaping, and the code matches the later, final
  account in every case checked above.
- Sane values, always: the ranking (collective's lines, then protective floors/ground-ahead, then
  the break's own routine row) is kept by construction in `slack_targets`/`floor_in_force`/
  `break_spare`, matches (8)'s own account, and every new constant names its source in
  `flight_profile.lua`'s comments (D16-6). No new unbounded or unsourced number found.
- Today's law is provably untouched: the seam tests (`test_without_ias_now_todays_call_shape_is_
  unchanged`) and the digest's 6 bit-for-bit non-break cases both confirm this directly rather
  than by the plan's say-so.

## Verdict

**APPROVED WITH MINOR FIXES.**

Required Fixes 1 and 2 above must be addressed before this batch goes to Security/DoD: Fix 1
because it is a real functional gap that the plan explicitly asked for and the implementation log
explicitly (and incorrectly) claims was done — card 13's low-break rows and the main-loop's own
debug tool depend on `ol_spare` to read "height to spare" live, and currently cannot. Fix 2 is
mechanical (`ruff format`) but is a hard gate per root `CLAUDE.md` "Verification" and currently
fails on a touched file. Neither requires new design work or a return to Architect; both are
narrow, same-file fixes that Reviewer can re-check quickly once applied.

## Re-check (2026-12-14, commit `dcfef625` on top of `b8aa3c86`)

Both required fixes applied in one commit. `git rev-parse HEAD` matched the dispatched sha,
`git status --porcelain` clean, before and after this re-check.

- **Fix 1 (trace fields)**: `M.trace_fields` now appends `ol_spare=%s ol_floor_f=%s` to its
  format string and the matching `n(state.dbg_spare), n(state.dbg_floor_f)` to its argument list
  — same append-at-the-end pattern every prior `ol_*` field uses. Re-ran a break through the toy
  directly (not via any test) and regex-matched the live trace line myself:
  `ol_spare=0.9993`, `ol_floor_f=100.0000` — both present, both sane values (spare near 1 at
  level flight well clear of any line; floor in force at the break's 100 m clearance). The new
  regression test (`test_the_trace_carries_ol_spare_and_ol_floor_f_in_a_break`) greps the real
  trace line for both keys, not just that the upstream `dbg_*` locals exist — I independently
  reproduced the commit's own claimed red/green check by removing the two appended tokens from
  `M.trace_fields` (format string and argument list) and re-running that one test: it failed
  (`has_spare == 'false'`), confirming it is not vacuous; restored the file and confirmed
  `git status --porcelain` clean again.
- **The four shifted-offset tests** (lift/open-end, speed-goal-flown, slow-flight,
  sideslip-at-rest-in-use) each assert the field *name* at the new offset before reading its
  value (e.g. `assert out[n - 3].split("=", 1)[0] == "ol_beta_use"`), so a wrong shift would fail
  outright rather than silently reading the wrong column — this is self-checking, not just
  corrected arithmetic trusted on faith. Ran the full `test_flight_law_one_lua.py` directly:
  **607 passed, 16 xfailed** (606 + the one new regression test, matching the corrected log).
- **`ruff format --check`**: re-ran on `tests/test_flight_law_one_lua.py` directly — "1 file
  already formatted." Re-ran the whole-tree `ruff format --check .` in `aircraft-layer`: only the
  pre-existing, untouched `research/2026-10-06-unit-id-join-reduce.py` remains flagged (confirmed
  by `git diff` showing no change to that file in this branch) — not a regression, not newly in
  scope.
- **`fast-tests.sh aircraft-layer`**: re-ran directly — **2361 passed, 18 xfailed** (2360 + the
  new regression test), matching the corrected log exactly.
- **Implementation log's corrections**: `implementation-stage5.md` now states plainly that the
  first pass's two claims (trace fields added; format check passed) were wrong, names Required
  Fix 1/2 by number, and describes the red/green check and the offset-shift maintenance
  accurately — matches what the diff actually shows, not a softened account.

**Verdict: APPROVED.** Both required fixes are genuinely built, independently re-verified (not
re-read from the commit message), and the log now matches the code. Clear to proceed to
Security/DoD for this batch.

## Review Confidence

Full read of section 1.27 (all ten subsections), `explore-stage5.md`, the amendment-16 section of
`alignment.md` (including its whole-plan check), and `implementation-stage5.md` in full. Full
diff read for `flight_law_one.lua`, `flight_control.lua`, `flight_profile.lua`, `debug_api.lua`,
`body-layer/tools/flight_test.py`, and the new/changed test files. Every check in the Verification
section was re-run directly in this worktree, not read from the log; the (cl) digest and (dm)
gate were each additionally mutation-tested to confirm they can fail. Not independently re-derived
by hand: the Lua-side numeric formulas in D16-2/D16-4 (checked against the code and the toy's
output, not against a fresh hand calculation) and the toy's own left/right asymmetry fit used by
test (dn) (accepted as a documented first cut, per the log's own disclosure).
