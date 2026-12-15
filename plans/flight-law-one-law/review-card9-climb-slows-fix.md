### Review Summary

DCS World video game add-on review: BL-B154 card 9 fix ("a commanded climb slows to 100 km/h")
and the `routine_climb_rate_mps` in-flight key, commits `f3e47d9e..7c41dd58` on
`feature/bl-b154-one-law` (tip `7c41dd58f28b76dd04249eaa301000bc11079443`, reached here by
fast-forward from `6c7b8d6f`).

Scope: `flight_law_one.lua` (`step_references`, D9-6's set-height clearance),
`debug_api.lua` (`ONE_LAW_SHARED_KEYS`), `tools/replay_one_law.py` (`--ground` parity),
`Export.lua`/`collector/server.py` version bump, `plan.md` (D9-6 corrected, superseded marks
kept), `debug-card9-climb-slows.md`, new tests (bp), two re-recorded digests.

**Root cause and fix read correctly.** D9-6's set-height line used the set height itself as
clearance: `T_i + (set_height·0.9) − asl`. With a goal above the aircraft this is positive over
flat ground, so a commanded climb was read as steep terrain. The fix clamps the clearance to
`min(set height·0.9, inp.h)` — `inp.h` being the AGL under him right now — so under the set
height the line reduces to `T_i − ground_under_him`: the ground's own rise, nothing of the goal.
At or above the set height the clamp is a no-op (unchanged behaviour). The floor's line
(protective, all points) is untouched, correctly: "a goal is not terrain" only applies to the
routine/goal-following line, never to the protective floor line — rank preserved
(aircraft/controllability limits → protective need → routine).

**NaN/inf safety verified structurally, not just by test.** `step_references`'s ground block only
runs when `g.ok`, which `step_ground` only sets after `inp.asl ~= nil and inp.h ~= nil` (line
1637) and `inp.h` itself comes from `valid(measured, "h_m", "h_valid")` (line 179), which rejects
non-finite values via `finite()`. So by the time the fixed line's `math.min(..., inp.h)` runs,
`inp.h` is guaranteed a finite number — a missing or NaN radar height cannot reach this line, let
alone create a bogus bound or propagate a NaN. The replay tool's parallel line
(`tools/replay_one_law.py`) adds its own explicit `finite(asl)` guard for the same case.

**Cases checked, below/at/above set height, plus descent and real ground:**
- New tests (bp) (`test_flight_law_one_lua.py`) cover climbs to 900 m from 300 m at 250/200/140
  km/h over the sea (goal above him), "altitude 80" from 50 m at 200 km/h (card 8 row 2's small
  case), and a descent 900→300 m — all assert the speed goal flown never drops below the
  commanded speed, D9-6 gives no bound (`ol_v_allow`/`st.dbg_v_allow` absent), and the goal height
  is reached.
- A second (bp) test re-uses the existing 15% flank (`FLANK15`, the same shape as (bb)) with a
  commanded climb into real rising ground and confirms D9-6 still binds (`slowed`/`bound` both
  `"true"`) and the aircraft never drops below its starting height — the protective purpose of
  D9-6 against genuine terrain is kept, not just disabled.
- (bb), (bg), (bi), (bj), (bk) and the rest of the real-ground test suite are untouched in the
  diff (confirmed by `git diff --stat`: only two digest constants and the new (bp) block changed
  in `test_flight_law_one_lua.py`) — they fly at or near the set height, where the clamp is a
  no-op, so their pass/fail is unaffected by construction, not merely "still green."

**Digest re-recording is justified.** `_DIGEST9_LAW_119` and `_DIGEST9_AMENDMENT10` both changed.
Their shared scenario (`_DIGEST9`, unchanged in this diff) climbs from 100 m to 150 m over a real
ridge profile (rising to 60 m) at step 1000 — exactly the ascending-goal case the fix changes:
before the fix, clearance was `150·0.9 = 135` regardless of his then-current height (100 m),
which is the same "goal read as ground" defect the sea case exposed, just smaller; after the fix,
clearance is `min(135, 100) = 100`, changing the line and hence the recorded trace. The debug
report's claim that removing that one command (as a side check, not landed in the test file)
reproduces identical digests before/after the fix is consistent with this reading — the fix is a
no-op everywhere the old and new clearance values coincide (at/above goal, or no ascent through
the 10%-margin band), and this scenario is the one case in (bd)'s suite that isn't. I did not
re-run that side check myself, but the mechanism and the unchanged ground-test suite both support
the claim; this is a spot-check on that one point, not a full read.

**`routine_climb_rate_mps` in-flight key.** `debug_api.lua`'s `profile_slot` now special-cases
`ONE_LAW_SHARED_KEYS` so `one_law__routine_climb_rate_mps` resolves to `profile.routine_climb_rate_mps`
(the top-level field the height plan, ground line, floor line, D9-6 and D10-1 all read) rather than
`profile.one_law.routine_climb_rate_mps` (which doesn't exist and silently created a dead field
before body-layer's `flight_test.py law KEY VALUE` — which always sends the `one_law__` prefix —
could ever reach it). The bound (4–15 m/s) is checked for finiteness and range before being
applied, matching the existing `ONE_LAW_KEYS` pattern; `restore_profile()` round-trips correctly
because it re-derives `(tbl, field)` from the same `key` string it stored under. New test
(`test_card_9s_climb_is_settable_as_a_one_law_key_inside_its_bounds`) exercises set, two
out-of-range values, a non-finite value (`1e999`), and reset, and asserts
`one_law.routine_climb_rate_mps` is never created. The bound's provenance is stated in both
`debug_api.lua`'s comment and `debug-card9-climb-slows.md`: 4 is half the shipped 8, 15 is above
the 8.5–10.5 m/s flown and under the 25 m/s sane ceiling — each number sourced, as the "sane
values, always" rule requires.

**Scope.** No body-layer changes in this commit range, correctly — `flight_test.py` already always
sent the `one_law__` prefix; only the Lua-side key resolution needed to change. `Export.lua`'s
`EXPORT_SCRIPT_VERSION` and `collector/server.py`'s `EXPECTED_EXPORT_VERSION` both bumped to
`2026-12-07e` with a reason comment, consistent with the project's version-parity convention.
`CLAUDE.md`'s subproject doc and `plan.md`'s D9-6 entry both describe the fix; the superseded text
is kept and marked (`*Superseded 2026-12-07 (card 9)*: ~~...~~`), not deleted, per
`docs/PROCESS.md`'s supersession convention.

**Comment pruning.** The one touched comment block in `flight_law_one.lua` (above the fixed line)
had new explanatory lines added; nothing durable was removed. No boundary case silently dropped
from a comment into nothing — the one new boundary case (goal above current height) is both
commented and tested.

**Not flown.** `debug-card9-climb-slows.md` and `docs/acceptance/2026-12-07-bl-b154-card9-flight.md`
both say card 9 row 3 has not been re-flown with the fix. This stays `#needs-flight`: the branch
to fly is `feature/bl-b154-one-law` (now at `7c41dd58`), and the acceptance step is `ol_v_allow`
staying absent through a commanded climb over the sea.

### Required Fixes

None.

### Optional Refinements

- None of substance. The accepted-items-ledger (`plans/flight-law-one-law` has no
  `implementation.md`, so the script reports every `U<n>` "unaccounted for") is a standing,
  whole-plan gap predating this change and out of this narrow fix's scope — not re-litigated here.

### Verdict
APPROVED

### Review Confidence
Full read of the diff (10 files, 259 insertions/13 deletions) and the two input documents. The
"digests move for the stated reason" claim is spot-checked by mechanism and by confirming no other
test in the file changed, rather than by independently re-running the side-by-side comparison the
debug report describes — a low-risk area since the mechanism (ascending goal crossing the
10%-margin band on real terrain) is the only place old/new clearance can differ, and it is exactly
what the two changed digests' shared scenario does. All commands run and passed: `ruff format
--check`, `ruff check`, `mypy src`, `mypy --strict tools/replay_one_law.py`, `luac5.1 -p` on every
`dcs-export/**/*.lua`, `.claude/scripts/fast-tests.sh aircraft-layer` (2170 passed, 16 xfailed).
