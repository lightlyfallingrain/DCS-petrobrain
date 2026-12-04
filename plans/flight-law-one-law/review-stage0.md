# BL-B154 Stage 0 ("Measure") — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the "law" is the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing
here touches real hardware.

Reviewed `7ac8f05c` on `feature/bl-b154-one-law` (the implementer's commit, tip confirmed against an
isolated snapshot — the branch's own worktree holds the live checkout). Against `plans/flight-law-one-
law/plan.md` sections 1.1, 1.11, 5, 6, 7, "Affected Modules", "Co-moving Fields", and
`implementation-stage0.md`.

### Review Summary

Stage 0 does what it says: it adds a dormant seam, estimator signals and trace fields, a testing-aid
written-step generator, and a replay tool, and **does not change what today's law writes**. I checked
this beyond the implementer's own pinned digest (see "Independent bit-identity check" below) and it
holds. The `fc_law`/`fc_law_kind` co-moving-field pairing, the take-time selection condition (U66), the
non-finite/"missing" discipline in the new signals, and the written-step aid's abort/one-shot logic all
match the plan and hold up under direct inspection of the committed Lua, not just the diff.

One thing needs the user's decision before the Stage 0 card can be flown as written (not a code
defect): card item (c) needs a 45° banked turn, which today's law cannot produce by itself (routine
turns cap at `MAX_TURN_BANK_DEG` = 20°, a break at 40°). Everything else is optional or already
correctly flagged as a deferred/accepted deviation by the implementer.

### Independent bit-identity check

The implementer's own digest (`_RULES_DIGEST`) covers one 600-step/5 s, 200 km/h scenario with a
height and heading change, across four variants (flag absent; flag present with no `one_law` block;
flag present with an empty `flight_law_one` table; new modules loaded + trace on), plus one
counterfactual (a changed output-rate limit flips the digest, proving the digest is sensitive). That
is the right set of combinations, but it is one scenario. Per the review brief (and the precedent set
on the BL-B150 review, which was criticised for skipping this), I reused the real test harness
(`test_flight_control_lua.py`'s `_run`/`_PREAMBLE`/`_CORE_HELPERS`) pointed at `563f1e0a`'s
`flight_control.lua` (the digest's recorded base — confirmed unchanged between `563f1e0a` and
`7ac8f05c~1`) and at `7ac8f05c`'s, and ran **24 randomised flights** (speed 60–270 km/h at entry,
random heading, 0–3 random goals among altitude/heading/speed at random times, random pitch/bank/yaw
rate sinusoids, gusts, varying AGL, 400–1200 steps each, ≈20,800 steps total): **24/24 identical**,
every `LoSetCommand` write at full `%.17g` precision. A further 10 randomised flights checked the
"flag present, no new law" and "new modules + trace on" variants against the unpatched run on the new
file: **10/10 identical** both ways. This is a materially wider check than the implementer's single
scenario and it does not surface a difference.

Scripts used: `/tmp/bl154fuzz/fuzz_compare.py`, `/tmp/bl154fuzz/fuzz_compare_flagged.py` (scratch,
not part of this repo).

### Required Fixes

None. No code defect found.

### Needs a decision before the Stage 0 card is flown (not a code fix)

- **Card item (c)** (`plan.md` section 7, Stage 0 row, amendment 1) asks for the written cyclic steps
  repeated in a steady 45° banked turn. Today's law (the only law that flies in Stage 0) cannot hold
  45°: `belief.flight_control.MAX_TURN_BANK_DEG` is 20° for a routine turn (tuning bound 5–45°) and
  40° for a break. The implementer flagged this and did not resolve it, correctly — it's a card/tuning
  decision, not something Stage 0's code should silently work around. Options: hand-fly the bank
  instead of commanding a turn, raise the tuning value to its own upper bound (45°) for the flight, or
  accept a lower bank angle and say so in the card. Needs the user's word before the flight, not before
  merge.

### Optional Refinements

- **`fc_law_kind` not in `schema/flight_control.py`** — confirmed absent (`GET /flight_control/latest`
  cannot show it yet). The implementer's reasoning for deferring this to Stage 1 (when `"one"` can
  actually occur; extending `test_to_api_dict_carries_every_field` without being asked to) is sound.
  The trace and the take debug line already carry it, so nothing observable is lost in the meantime.
- **`EXPORT_SCRIPT_VERSION` not bumped** though the deployed module set grows by two (now 14
  `load_module` calls in `Export.lua`, not the eight `WORKFLOW.md` still names). The AC-B12 rule asks
  for a bump on every file-set change precisely so a half-updated deploy is caught; this has already
  lapsed once (since `flight_profile.lua`) and the user's deploy script copies the whole folder
  atomically, so the practical risk is low. Cheap to fix (one line) whenever this file is next touched
  for a reason — not blocking.
- **Effect-matrix constants duplicated in `replay_one_law.py`** (`_A_P`, `_B_P`, `_A_R`, `_B_R`,
  `_K_V`, `_PEDAL`, `_LIFT`) rather than read from `flight_profile.lua` — correctly can't be otherwise
  until Stage 1 puts them in the `one_law` block (the tool is plain Python, it cannot read Lua). The
  implementer flagged the hand-sync risk; worth a Stage 1 reminder to keep them equal, not a Stage 0
  fix.
- **`aircraft-layer/WORKFLOW.md` still says "eight module files"**; it's fourteen now (confirmed via
  `grep -c load_module Export.lua`). One-word-class doc fix, not Stage 0's to make per the
  implementer's own note, but cheap whenever convenient.

### Checklist evidence

- **Co-moving fields.** All five `fc_law = nil` clear sites (`grep -n 'fc_law = nil'`:
  5574/5769/6226/6254/6560 in the committed file) pair with `fc_law_kind = nil` on the very next line —
  matches the plan's stated transition exactly; no site clears one without the other.
- **Selection condition** (`run_active_frame`, around line 5900–5912) matches U66/section 5 verbatim:
  `fc_law_kind = "one"` only with the flag, a `flight_law_one` table with all three functions, a
  present `one_law` profile block with a finite `min_take_ias_kmh`, and measured IAS at or above it;
  otherwise `"rules"`. Chosen once at take, never re-evaluated mid-take (confirmed by
  `test_the_flag_and_a_new_law_fly_the_new_law_for_the_whole_take`, which slows from 200 to 50 km/h
  mid-take and shows the kind does not flip).
- **Non-finite/"missing" rule.** `flight_signals.lua`'s `hist_push` stores `false` (never a value) for
  anything `finite()` rejects, and every `hist_box`/`hist_diff`/`hist_rate_over` returns `nil` (not a
  stand-in) if any sample in its span is missing. In `flight_control.lua`'s `read_estimator_raw`, the
  rotor/engine RPM stand-in values (`ROTOR_RPM_DUMMY_PCT` 90.0, `ENGINE_RPM_DUMMY_PCT` 100.0) are gated
  out before they reach the signals module — `flight_signals.sample` is fed
  `raw.rotor_rpm_valid == true and raw.rotor_rpm_pct or nil`, so an invalid read is `nil` going in, not
  the dummy value; the dummy's `valid=true` branch only fires when `ROTOR_RPM_SOURCE`/
  `ENGINE_RPM_SOURCE` are literally set to `"dummy"` in source, and both are `"arg_proxy"` (live) —
  unchanged by this stage. Confirmed by `tests/test_flight_signals_lua.py`'s nan/inf/nil cases and the
  2000-step random-bad-input run (per the implementation notes; test file read and passing).
- **Written-step aid.** Read `flight_step_aid.lua` in full. The one-shot flag is read once at load
  (`M.ARMED`, set by a `pcall`'d rename-on-read) and is session-persistent; per-take state
  (`M.on_take`) resets every take of an armed session, matching "every take... runs the sequence
  once." Abort conditions (`protective`, non-finite/low AGL, non-finite/high sink) only end the
  sequence "for good" during `"rest"`/`"step"` — during `"settle"` the same conditions just make
  `ready` false and restart the settle clock, which is the documented, deliberate behaviour (the
  module's own header says so) and matches a "protective need outranks a testing aid" posture. A
  non-finite written command, or a step that would land within `STOP_MARGIN` (0.1) of a travel stop,
  ends the sequence inside the `"step"` phase itself. Once `phase == "done"`, `M.advance` returns `nil`
  offsets unconditionally — a step cannot be left "stuck" applied after an abort. The step is bounded
  to ±0.05, applied once per `STEP_S` and never re-applied. All 36 tests in
  `test_flight_step_aid_lua.py` pass against this file (ran directly, not taken on trust).
- **Sane values at the parse boundary.** `tools/replay_one_law.py`'s one external-float parse site
  (`_value`) checks `math.isfinite` before returning a number, rejecting non-finite as `None`; it is
  the sole entry point every trace field goes through. `mypy --strict` clean on this file.
- **Checks run independently** (not just taken from the implementation notes): `ruff format --check`
  and `ruff check` on `src tests tools` — pass; `mypy src` (29 files) and `mypy --strict
  tools/replay_one_law.py` — pass; `luac5.1 -p` on every `dcs-export/*.lua` file — pass; the four new
  Stage 0 test files (51 tests) — pass; a wider subset matching `flight_control`/`flight_signals`/
  `flight_step_aid`/`replay_one_law`/`export_lua` (980 tests, 2 xfailed) — pass. Did not re-run the
  full 1868-test suite (see Review Confidence).
- **Lua budget.** Spot-checked with `luac5.1 -p -l -l`: main chunk reports 178 locals, matching the
  implementer's claimed 175→178. Did not re-derive the `run_active_frame` upvalue count independently.
- **Scope.** No code outside the stated files touched. No new flying behaviour anywhere I could find —
  `flight_law_one` does not exist yet, and nothing calls into a path that would change today's law's
  outputs other than the (session-scoped, flag-gated, off-by-default) written-step aid, which is
  correctly treated as a testing aid in the plan and in the code's own comments, not shipped as
  normal-flight behaviour.
- **Comment pruning.** The two pruned blocks (`read_rotor_rpm_pct`'s "unconfirmed calibration" and the
  "both dummy until U9" note above the raw RPM args) are both superseded, dated facts
  (calibration confirmed 2026-11-25, recorded in `aircraft-layer/research/2026-11-27-mi24p-rotor-
  engine-limits.md`) — nothing durable was lost; the dated record moved into the file's own research
  note rather than being deleted outright.

### Verdict

**APPROVED WITH MINOR FIXES** — "minor fixes" here is the card decision above (not a code change) and
the four optional refinements, none of which block Stage 0 landing. No required code fix.

### Review Confidence

Full read of `flight_signals.lua`, `flight_step_aid.lua`, the seam/selection/trace additions in
`flight_control.lua`, `flight_profile.lua`'s `one_law` block, `Export.lua`'s load lines, and the four
new test files. Ran format/lint/mypy/Lua-syntax directly against the commit (not taken from the
implementation notes), ran the new test files and a ~980-test subset directly, and ran an independent
24+10-flight randomised bit-identity check beyond the implementer's own digest. **Not** independently
re-run: the full 1868-test suite, and the `run_active_frame` upvalue count (178-local main-chunk count
was spot-checked and matches; the upvalue claim was not re-derived). `replay_one_law.py`'s internal
delay/effect-matrix arithmetic was read but not independently re-derived against a synthetic signal —
its own test file passing was taken as sufficient given low risk (it's a reporting tool outside the
flown path, not flight-affecting code).
