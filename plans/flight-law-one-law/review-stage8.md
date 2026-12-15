# Review: BL-B154 Stage 8 (amendment 17) — removal of today's flight law

DCS World video game add-on; the simulated Mi-24P. Reviewed `e167bb94..d4d78bd1` (12 commits)
against `plans/flight-law-one-law/plan.md` section 1.28 and
`plans/flight-law-one-law/implementation-stage8.md`, on `feature/bl-b154-one-law` at `d4d78bd1`.

## What was checked

- **Call-graph verification, by grep, of every "goes" function** (`law_init_at_take`, `law_update`,
  `law_outputs`, the three shapers, the ground/routine/pedal helpers, the collective-step aid, the
  seam) in `flight_control.lua`: every remaining hit is a comment (historical references, e.g. the
  debug counter key literally named `"law_update"` at line 3680, which is a diagnostic counter
  incremented at the one law's own scheduling slot — not a call to the deleted function). No
  production call site survives.
- **Call-graph verification of every "stays" function** (`law_apply_goal`, `law_break_goal`,
  `law_break_roll_out`, `seam_break_roll_out`, `apply_desired_changes_to_law`, `build_take_seed`,
  `law_h_ref_agl`, `law_turn_rate_at_bank`, `law_stopping_height`, `parse_terrain_relay`,
  `law_domain`, `command_for`, `write_outputs`, `output_hold_axis`, `law_due`, `law_clamp`,
  `law_is_finite`, `law_profile_num`, `law_wrap360`): all present and live.
- **The bench gate** (`test_flight_control_one_law_gate.py`): read in full. It drives the real
  `run_flight_control` frame loop (take, height/speed/heading changes, a break, release, a hover
  take and turn, a nose hand-back, a second take) with the shipped profile and real `flight_law_one`,
  captures every `written[...]` value per frame and hashes the sequence. It is not a tautology: a
  dedicated test (`test_the_digest_tells_a_changed_law_apart`) perturbs `one_law.t_stop_s` by 10%
  and asserts the digest *does* move. A second test shows the trace build-and-discard changes
  nothing. This satisfies the "verify by mutation" standing check for the gate itself.
- **The 19 reclassified frame-guard tests** (Deviation 2 / `test_flight_control_frame_guards.py`,
  `TestReadMeasuredGuards` and the estimator-read parametrised tests): read the mutation table and
  the test code. The claim is backed by an actual mutation harness (`module._run(driver)` with the
  guard reverted inline), not an assertion by description — e.g.
  `test_the_envelope_releases_on_a_nan_bank_read` literally reverts the guard in a copy and shows it
  stays red; the docstrings name which reads still matter under the one law and which do not. The
  reasoning ("the one law re-validates every `measured` field through its own `valid()`") is
  consistent with `read_measured`'s own fail-soft structure, which was also read.
- **Diagram 25** (take → capture → envelope → init → first-frame hold → fly → hand-back → off):
  matches `check_unpark_preconditions`'s new third clause (`"no_law"`, refused before any control is
  captured) and the unconditional `flight_law_one.init_at_take`/`update`/`outputs` calls at the only
  remaining take/frame sites.
- **Co-moving fields**: `fc_law_kind` — grepped every `fc_law = nil` site (5: release-by-request,
  `release_take`, the two mode-change resets in `run_flight_control`, `on_stop`) plus the take-site
  set; none carries an orphaned `fc_law_kind` read or write. Removed consistently from
  `aircraft-layer/src/schema/flight_control.py` and `body-layer/src/belief/flight_control.py`
  (`FlightControlState.law_kind`, `from_dict`, `to_dict`) — no stale consumer.
- **Docs**: `aircraft-layer/CLAUDE.md`'s seam paragraph is rewritten to say the law was removed at
  Stage 8 and point at the new sole module and the bench gate, rather than being silently dropped;
  the BL-B154 entry gets its own "Since Stage 8" paragraph. No remaining doc describes the flag file
  or `min_take_ias_kmh` as live.
- **`defaults.toml`**: diffed and read as rendered (not the `#:` source). `MAX_ACCEL_MPS2`,
  `ROTOR_RPM_FLOOR_PCT`, `VRS_TIGHT_IAS_KMH` entries are gone; `VRS_TIGHT_MAX_DESCENT_MPS`'s
  rendered first sentence now correctly describes the new (0 to `VRS_IAS_THRESHOLD_KMH`) taper with
  no truncation or corrupted markup — matches the source docstring's first sentence exactly.
- **Limit removal, key-for-key**: confirmed no remaining reference to `max_accel_mps2`,
  `rotor_rpm_floor_pct`, `vrs_tight_ias_kmh` in the Lua `fc_limits` default table, `FC_LIMIT_BOUNDS`,
  the body-layer `flight_control_limits()` dict, or the API server's bounds table — all four drop
  the keys together. One stale leftover found, below.
- **Checks run in this worktree** (not only read from the log): aircraft-layer and body-layer
  `ruff format --check`, `ruff check`, `mypy src` all pass; `luac5.1 -p` on every Lua file passes.
  `fast-tests.sh aircraft-layer`: 1856 passed, 16 xfailed. `fast-tests.sh body-layer`: one failure
  on the first run (`test_mission_reading_client.py::test_finish_without_answers_is_sent_once_and_polling_continues`),
  reproduced as a parallel-load timing flake — passes alone, and passes on a second full parallel
  run (2977 passed, 4 xfailed). Unrelated to any file this stage touches; matches the implementer's
  own Discovery 5 (a different test in the same file, same mechanism).
- **Sane values, always**: no new constant and no new externally-parsed float is introduced by this
  stage (the plan says so and the diff confirms it); `"no_law"` is a fixed string. `read_measured`'s
  existing fail-soft structure (finite checks, safe defaults) is unchanged and still the only path.

## Required Fixes

None.

## Optional Refinements

- **`aircraft-layer/tests/one_law_toy.lua`'s `T.LIMITS` fixture still carries `rotor_rpm_floor_pct
  = 85.0` and `vrs_tight_ias_kmh = 25.0`** (lines ~743–745), labelled as "`flight_control.lua`'s own
  startup `fc_limits`". Neither key is read anywhere any more (`flight_law_one.lua` never reads
  them, and the production `fc_limits` default table dropped them in this stage) — confirmed by
  grep. Harmless today (an unused table key), but it is the one place that still tells a future
  reader these are live limits. Worth a one-line cleanup, not a blocker.
- **Commit 8's message undercounts by one**: it says "66 stay (48 the one law reads, 18 the frame
  alone)"; the implementation log (and the plan's own figure) says 19 frame-only survivors. The
  Implementer flagged this itself. Cosmetic — the code and the log are consistent with each other,
  only the commit message's own arithmetic is off by one — not worth a commit-history rewrite.
- **The vortex-ring taper discrepancy (Discovery 3)**: the one law's `vrs_tight_max_descent_mps`
  taper runs over 0–50 km/h rather than the user's 2026-11-29 words ("4 m/s down to 25 km/h, 2 m/s
  between 0–25 km/h"), which today's law flew exactly. The one law is *more* conservative between
  25 and 50 km/h, not less, so this is not a "sane values" violation — but it is a real divergence
  from stated intent, and before this stage it only applied to flights taken above `min_take_ias_kmh`
  or behind the flag; from this merge on it is the behaviour on every flight, always. This predates
  Stage 8 (the one law's own number, unchanged here) and is out of scope for this stage's review,
  but it is worth a line to the user alongside the merge — not a required fix here.
- **Dead state left in place** (`climb_commanded`, `terrain_return`, `measured.collective_enabled`):
  the plan explicitly scopes Stage 8 to remove nothing beyond today's law and flags these for the
  Reviewer by name (section 1.28, Discovery 1). Confirmed still unread by anything that writes a
  control. Correctly left alone; no action needed this stage.
- **`velocity_source = "position"` does not fly the one law in the test harness** (Discovery 2). The
  shipped default is `"vector"`, so this is a test-mock gap (missing `LoGetAngleOfSideSlip` mock),
  not a product defect, and it predates this stage. Flagged by the Implementer; not investigated
  here either, correctly deferred.

## Verdict

**APPROVED**

## Review Confidence

Full read of the plan's section 1.28, the implementation log, the bench gate test, the
frame-guard mutation tests, the co-moving-field removal, the doc and `defaults.toml` diffs, and the
limit-removal grep across all four sites (Lua default table, Lua bounds table, body-layer limits
dict, API server bounds). Checks (`ruff format/check`, `mypy --strict`, `fast-tests.sh`) run directly
in this worktree, not taken from the log. Spot-checked rather than fully read: the 272-test deletion
of `test_flight_control_law.py` and the other four fully-deleted toy-suite files (10092 + 866 + 997
+ 368 lines) — these are the Implementer's own sorted table (kept/moved/rewritten/deleted per file)
plus the call-graph confirmation above that nothing they guarded survives unreplaced; not read
line-by-line given their size and that they exercise a law already deleted in this same diff.
