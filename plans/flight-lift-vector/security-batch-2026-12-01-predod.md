## Security Deep Analysis: BL-16 mode 1 batch, sortie-12 through Q-b (19c8b7a7..ae7272d2)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation **video game** (Mi-24P,
AI copilot "Petrovich"). Nothing in this batch controls real hardware. Threat model per user
direction (2026-11-28): single-user, LAN-only; a LAN peer sending Petrobrain commands is explicitly
*not* a threat. The realistic attackers are (1) malicious code in a dependency and (2) an infected
LAN peer scanning ports/sending packets. Also in scope under root `CLAUDE.md` "Sane values, always":
a NaN/inf or unbounded value from a DCS read or a profile value reaching an aircraft output.

### Branch state

Worktree started from `main`, not an ancestor of the feature tip. Checked out
`sec-batch-2026-12-01-predod` directly at the stated tip; `git rev-parse HEAD` =
`ae7272d2cec6f856d61d299fb7a095f9146d41d1`, matching the orchestrator's stated sha exactly. Tree
clean before this report's own commit.

### Scope

`git diff 19c8b7a7..ae7272d2 -- aircraft-layer body-layer` — 23 files, ~7189/-436 lines. ~55 commits
(sortie-12 safety fixes, s12 design batch, full mode-1 law review + fix round, U42–U44, sortie-14
diagnosis and fixes, the sortie-14 design pass with the terrain-trigger amendment, the Q-b
finite-read fix). Code touched: `flight_control.lua` (the mode 1 law, +1738/-), `flight_desired.lua`
(+7/-, a cause-vocabulary label), `flight_profile.lua` (+241/- tuning), `collector/cache.py` (+78/-,
three new `clear()` methods), `collector/server.py` (+17, wires those three `clear()`s into the
`export_version` reconnect branch), `belief/flight_control.py` (+21/-, one tuning constant lowered,
2.0 → 1.4), plus ~5900 lines of new/changed tests, ROADMAP entries and plan docs. This batch covers
the sortie-14 design-pass fix the user waived a separate pass for; it is included here, not
separately.

No file under any `pyproject.toml`, `package.json`, or Lua `require` set changed. No dependency
change.

### Dependency Status

No dependency change.

### LAN / port-scanner surface

- **`cache.py`/`server.py`**: the only LAN-adjacent code touched. Three existing "latest of one"
  caches (`AiPilotWheelCache`, `FlightControlCache`, `FlightDesiredCache`) gained a `clear()` that
  `server.py`'s existing `export_version`-reconnect branch now calls, mirroring the pattern
  `WatchedArgsCache.clear()` already used. This *removes* a stale-state bug (a previous mission's
  mode sample surviving into the new one and racing a fresh belief mirror) — it does not add a new
  endpoint, new parsed field, or new trust boundary. `test_cache.py`/`test_api.py` pass unchanged
  (ran live, 5/5 and all collector-API tests green).
  - `/flight_control/latest`, `/flight_desired/latest`, `POST /command/flight_lease`, `POST
    /command/flight` themselves are unchanged in this diff; their own input validation
    (`apply_limits_bounds_checked`, the `terrain` relay's own length/pattern/finite-number check)
    predates this batch and was reviewed in prior passes.
- No new listening socket, no new HTTP endpoint, no new wire field parsed from the network.
- `format_trace_line` (local-file trace only, never sent over any socket) gained several more
  `%s`-wrapped `tostring()` fields, appended at the end in the same pattern as the prior pass's
  already-reviewed additions. Ran the full Lua test suite that exercises this function
  end-to-end through a real interpreter (`test_flight_control_lua.py`,
  `test_flight_control_law.py`, the two new `test_flight_control_law_review_2026_12_01.py` /
  `_s14_2026_12_01.py` files): 735 tests, all pass — a placeholder/argument-count mismatch would
  fail at `string.format` call time, not just at parse time, so this is a real check, not a
  syntax-only one.

### LLM prompt injection

No new text surface read by a model in this batch. Not applicable.

### "Sane values, always" — NaN/inf and unbounded-value findings

This batch is largely *made of* fixes in exactly this category (sortie-12 causes A/B, the Q-b
finite-read gating, the PUC NaN-helper fix) — tracing them against the rule:

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `flight_control.lua`, `law_tilt_ff_up` (new, sortie-12 fix B) | Floors the tilt feed-forward denominator (`g + a_u`) at `TILT_FF_MIN_UP_G` (0.7 g); a non-finite `a_u` reads as level flight (1 g) rather than propagating. | Fixes a real 0/0-or-sign-flip hazard (sortie 12 measured a 3.5x amplification at -7 m/s² `a_u`). Both call sites (`law_phi_ff_deg`, `law_theta_ff_deg`) now route through it. Verified by reading; consistent with the finite-guard idiom used throughout this file. | None. |
| `flight_control.lua`, `law_ball_weight` (new) | Guards all three accelerations with `law_is_finite` before use; guards `span <= 0.0` before dividing; returns 1.0 (safe default) on either failure. | No div-by-zero, no NaN propagation. | None. |
| `flight_control.lua`, `law_bank_target_limit_deg` (new) | Pure addition/max of already-bounded quantities (`limits.max_turn_bank_deg`, `profile.break_max_bank_deg`, `state.bank_hold_deg` gated on `law_is_finite`, `profile.phi_i_bound_deg`); applied as a symmetric clamp on `next_state.phi_d`, which previously had no bound at all (sortie 12: reached -67°). | Correct, bounded. | None. |
| `flight_control.lua`, terrain-trigger fix (Cause A) | Both sides of the protective-terrain-vs-routine-shaper comparison are now put on the same unscheduled cap before comparing (`law_clamp(a_ref_terrain, -alt_accel_cap, alt_accel_cap) > law_clamp(a_ref_final, ...)`), and the installed value is `math.max`-ed against the prior one, so the branch is structurally raise-only. | Matches the commit's own stated algebraic identity (`clamp(clamp(x, routine), cap) == clamp(x, cap)`); the two new tests (`TestFlightControlLawReview2026_12_01` family) exercise this red/green per the commit message. Ran live: pass. | None. |
| `flight_control.lua`, power-governor fix (`collective_was_capped` branch) | `next_state.w_ref = math.min(next_state.w_ref, math.max(measured.w_mps + profile.w_ref_lead_max_mps, 0.0))` — floored at 0 so the governor can only pull a climbing reference down to level, never follow a sinking aircraft further down. | Fixes the sortie-12 "governor chased the aircraft into its own upset" defect (-12 → -19.5 m/s observed). Correctly bounded. | None. |
| `flight_control.lua`, `a_u_d` clamp (new, sortie-12 fix B) | `a_u_d = law_clamp(a_u_d, -profile.a_u_d_down_max_g * GRAVITY_MPS2, profile.a_u_d_up_max_g * GRAVITY_MPS2)` applied after every branch that can set `a_u_d`. | Bounds the vertical-acceleration demand itself regardless of which branch produced it — exactly the "sane values, always" posture (aircraft limits before routine shaping). | None. |
| `flight_control.lua`, `law_terrain_rise_rate` (new, sortie-14 item 1) | Every input (`v_f`, `ground_asl`, each point's `d`/`t`/`lateral`) is `law_is_finite`-gated before arithmetic; the one division (`v_f * (far_t - ground_asl) / far_d`) is only reached when `far_d ~= nil`, which the loop only sets from points already filtered to `d > 0.0`, so `far_d > 0` always holds when used — no div-by-zero. Final NaN-safety line commented explicitly: `return rise > 0.0 and rise or 0.0` rather than `math.max(rise, 0.0)`, because `math.max` in Lua 5.1 returns a NaN argument unchanged (the project's own PUC-review fix, `dabf235c`, caught this before this report did). | Correctly guarded end to end; the NaN-vs-`math.max` pitfall was caught and fixed inside the batch's own review cycle, not left for this pass. | None. |
| `flight_control.lua`, `fast_frac` (`alt_accel_cap_routine`) | The gap the **prior** security pass (`security-batch-2026-11-30-flp.md`) passed to Reviewer as a one-line consistency note (missing `law_is_finite(ias_kmh)` guard, mirroring a pre-existing gap in `alt_accel_cap`) is now fixed, explicitly labelled `-- Security ride-along (BL-B147)`: `if law_is_finite(ias_kmh) and ... then` gates the division, falling back to the unwidened `alt_accel_cap`. | Closes the item raised last pass. | None — closed, not re-opening as a new finding. |
| `flight_control.lua`, `read_estimator_raw` (Q-b, `ae7272d2`) | Every raw DCS read (position, heading, pitch/bank, angular rates, vector velocity, slip ball) now gated on `law_is_finite` rather than `type(x) == "number"` (which lets NaN/±inf through, since `type(NaN) == "number"`); the vector read is all-or-nothing (avoids a partial NaN/nil vector reaching the ring-sum estimator). 39 new recovery tests (13 reads × NaN/+inf/-inf), each verified red with its own guard reverted per the commit message. Ran live (`test_flight_control_law_review_2026_12_01.py`): pass. | This is precisely the boundary class flagged as the project's own recurring finding (parallel to the Python `isinstance(x, int\|float)` NaN/Infinity gap noted elsewhere in this role's method notes) — here on the Lua/DCS-telemetry side. Correctly closed. | None. |
| `flight_desired.lua` | New `output_hold` release-cause label, string literal, no new parsing. | Benign. | None. |
| `cache.py`/`server.py` | New `clear()` calls on reconnect (see LAN section above). | Benign, removes stale-state bug. | None. |
| `belief/flight_control.py` | `MAX_ACCEL_MPS2` tuning constant 2.0 → 1.4, `lo=0.1, hi=5.0` bounds unchanged; declared through `tuning.real` with a `#:` comment per the project's tunable-constant convention. | A number change within its declared bounds, not a new code path. | None. |
| Full diff | grep for `eval(`, `exec(`, `loadstring`, `dostring`, `os.execute`, `os.system`, `subprocess.`, `pickle.load`, `yaml.load(`, `io.open`/`io.popen`, hardcoded secret/token/key/password patterns | Two non-test hits: `io.open` in the pre-existing-pattern collective-step calibration flag read (`lfs.writedir() .. "Scripts\\aircraft_layer_collective_step.flag"`, hardcoded path, no external data influences it, same posture as the existing `FLIGHT_TRACE_ENABLED` flag) — a **testing aid** per root `CLAUDE.md`'s light-path category, not pipeline code. Two `subprocess.run` hits are both in `test_flight_control_law.py`, invoking `luac5.1 -p` on a fixed local path, pre-existing test-harness pattern. No `eval`/`exec`/`loadstring`/`dostring`/`os.execute`/secrets anywhere in the diff. | None. |

### Test verification

Ran live rather than relying on the commit messages' own claims:
- `aircraft-layer/tests/test_flight_control_lua.py`, `test_flight_control_law.py`: 449 passed.
- `test_flight_control_law_review_2026_12_01.py`, `test_flight_control_law_s14_2026_12_01.py`,
  `test_ai_pilot_wheel_api.py`, `test_flight_control_api.py`, `test_flight_desired_api.py`,
  `test_flight_desired_lua.py`: 286 passed, 1 xfailed (the user-decided gust overshoot, not a
  guard regression).
- `test_cache.py`, `test_api.py`: 5 passed.
- `body-layer` tests filtered on `flight_control`: 46 passed.

### Passed to Reviewer

None this pass — no player-experience/correctness-only finding surfaced that wasn't already a
code-level fix verified above. (The one item the prior pass passed to Reviewer, `fast_frac`, was
fixed in this batch — see the Code Findings table.)

### Verdict

APPROVED

### Required Fixes (if any)

None.
