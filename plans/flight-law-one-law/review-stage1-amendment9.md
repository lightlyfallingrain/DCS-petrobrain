## Review — BL-B154 amendment 9 (Stage 4: ground ahead and radar-altitude following)

DCS World video game add-on: Petrobrain, Mi-24P simulated in DCS World. Nothing here controls
real hardware.

Reviewed commits `3e243591..2a5b59bc` on `feature/bl-b154-one-law` (tip
`2a5b59bc4d2fde4962fcdbfbbf788862310648cc`, fast-forwarded into this worktree). Scope: amendment
9 only (`flight_law_one.lua`, `flight_profile.lua`, `debug_api.lua`, `Export.lua`/`server.py`
version bump, the toy, the three test files, the replay tool, and the plan/implementation-record
docs). No body-layer or world-model file is touched, matching the plan's own claim.

### Review Summary

Design (plan.md 1.19, D9-1–D9-7) is built faithfully, including the same-day U90/U91 answer
(140 km/h, single floor for both the set-height and floor cases). The plan-aligner CONCERNS
recorded in `alignment.md` (the 140 km/h answer not backpropagated out of the Decisions note into
D9-6's own formula, Diagram 11, the values lists, test (bb), the Co-moving row, the Risks entry,
and card 8 rows 4/7/10/11) was closed by commit `b42f5906`, *before* the law code was written —
checked directly: every place the alignment check named now carries 140 km/h, with the
superseded 50/100 km/h text marked `*Superseded 2026-12-07 (U90, U91)*` and struck through, never
deleted. The code built from that updated text matches it: `flight_profile.lua`'s
`one_law.speed_give_floor_kmh` is 140, the one law's own copy (today's law keeps its 100 and its
50 km/h delta, confirmed unchanged), and test (bb) and the debug-API key bounds all read 140, not
the superseded figures.

`ground_ahead = 0` reproduces the pre-amendment law bit for bit: test (bd) pins a SHA-256 digest
over a scenario with a ridge, a speed change, a turn and a reversed height change against an
independently-produced digest (`git show 3e243591`'s law and profile run through the same harness,
not derived from the new code), and the build matches it. Every new quantity is guarded with
`finite()` at every function boundary (`track_points`, `ground_line`, `need_ahead`,
`speed_allowed`, `speed_for_ground` all return `nil`/unchanged-input on any non-finite operand,
never a stand-in); `need_ahead`'s and `speed_allowed`'s denominators are floored
(`terrain_tau_min_s`, `v * terrain_tau_min_s`) so a point near `d ≈ 0` cannot divide toward
infinity; a missing/stale/non-finite grid point drops the whole grid for the step
(`g.ok = false`), never reads it in part. `need_ahead` and `speed_allowed` are zero/unbounded on
flat ground and on a climb that already clears — "a need is real or it is zero" is both stated
and tested ((ax), (ay) counterfactual-then-cure). The priority order holds: `collective_rates`/
`collective_ceiling` (rank 1, untouched by this amendment) still bound the final output after
`a_need_binds` raises `a_u` to the floor bound; the engine-RPM line independently refuses a raise
when RPM is missing regardless of the lag estimate's fallback. The new in-flight debug-API keys
(`ground_ahead`, `ground_rise_share`, `ground_rate_ahead_s`, `ground_need_lag_s`) are checked with
`finite()` and clamped to their declared bounds before being written, matching `ONE_LAW_KEYS`'
ranges. Trace fields (`ol_ground`, `ol_gline`, `ol_gdatum`, `ol_grate`, `ol_tf`, `ol_need_now`,
`ol_need_ahead`, `ol_v_allow`, `ol_gpts`) render through the same `finite()`-gated formatter as
every other field — `nil` on missing/false, never `nan`/`inf`.

Checks: `ruff format --check`, `ruff check`, `mypy --strict src` and `mypy --strict
tools/replay_one_law.py` all pass; `luac5.1 -p` passes on every deployed Lua file with no
unexpected globals; `fast-tests.sh aircraft-layer` reproduces the implementation record's own
count exactly (**2048 passed, 14 xfailed**). The Export version bump (`2026-12-07a`, `Export.lua`
and `server.py`) matches the three modules actually touched.

### Required Fixes

None.

### Optional Refinements

- **D9-1's plan text still names `psi_s − psi` as the angle turned; the code uses the measured
  sideslip (`inp.beta`, clamped to `beta_max_deg`), with the nose as fallback when it is
  missing.** The implementer's own deviation note explains this correctly — `psi_s − psi` is
  `beta_off` (sideslip *less* sideslip at rest), which is near 0 at rest and would not turn the 7°
  at 150 km/h D9-1 exists to correct — so the build is the right reading of the design intent, not
  a misreading of it. But `plan.md`'s D9-1 formula itself is never corrected to say so; a future
  reader of the plan alone (not the implementation record) would reasonably expect
  `psi_s − psi`. Worth a short superseded-marked note in 1.19 D9-1, the same convention already
  used throughout this amendment for the 140 km/h change — mechanical, not a design change
  (optional).
- **`alignment.md`'s amendment-9 whole-plan check states test (bc) "pins against every existing
  height case so it cannot move a result that already passed," but three cases did move** (D9-7's
  own target cases: a plan reversing or starting against its goal while sinking/climbing), recorded
  as three strict, well-explained `xfail`s rather than silently passing. The implementation record
  is the accurate account; `alignment.md` itself is not corrected. Since that document is this
  plan's own decision log, a one-line addendum noting the three moved cases (by number, as the
  implementation record already does) would keep it from misleading a reader who trusts it over the
  code (optional, documentation accuracy only — not a behavioural gap).
- **Card 8 rows 7 and 11 are now expected to miss their original go criteria** (the 140 km/h answer
  makes more of the mountain legs ground the aircraft cannot out-climb than amendment 9 was sized
  for, per the plan's own "What the answer moved" note and the implementation record's "Notable
  Discoveries"). This is already disclosed in both documents and the card rows themselves say the
  pilot's hand should be ready (U93) — nothing to fix, just worth the user's attention before flying
  card 8, since it is the first card over real, varied mountain terrain.

### Verdict

APPROVED

### Review Confidence

Full read. Read the plan's full 1.19 design section (D9-1 to D9-7, the bench tables, card 8 and its
go rows), `alignment.md`'s last two sections (plan check + whole-plan check for amendment 9),
`implementation-stage1.md`'s amendment 9 section in full (including every listed deviation and
xfail), the backpropagation commit `b42f5906` in full diff, and the amendment's own Lua source
(`flight_law_one.lua`'s new functions and their two call sites in `step_ground`/
`step_references`/`step_wanted`) and `debug_api.lua`'s new key bounds. Sampled (not exhaustively
read line-by-line) the ~730 new lines in `test_flight_law_one_lua.py` and the toy/replay-tool
diffs, but read enough of each test group ((ax) non-finite inputs, (bb) the 140 km/h floor
on/off, (bc) the moved-case xfails, (bd) the independent digest) to confirm the tests assert what
the implementation record and plan claim, not merely that something passes. Ran every mechanical
check myself rather than trusting the implementation record's own numbers (they matched). No
agent-memory record existed yet for this amendment beyond the plan-aligner's CONCERNS memory,
which this review traced to its close.
