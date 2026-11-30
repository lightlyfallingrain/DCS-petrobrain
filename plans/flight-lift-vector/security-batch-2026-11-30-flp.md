## Security Deep Analysis: BL-16 "Fly it like the pilot" plus fix round (b0afed44..685c0c4a)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation **video game** (Mi-24P,
AI copilot "Petrovich"). Nothing in this batch controls real hardware. Threat model per user
direction: single-user, LAN-only; the only realistic attackers are (1) malicious code in a
dependency and (2) an infected LAN peer scanning ports / sending packets. A LAN peer sending
Petrobrain commands is explicitly *not* a threat per prior user direction.

### Branch state

Worktree started from an unrelated `origin/HEAD` base (`7b7919df`). Per the orchestrator's
fallback instruction, checked out a new local branch `sec-fly-like-pilot` directly at the stated
tip `685c0c4a315e99c81213c1009ec370eaed01b865` (verified: `git cat-file -t` = `commit`, `git log`
head matches). Tree clean.

### Scope

Range `b0afed44..685c0c4a` — two feature commits (`817ea5fd` plan-check, `a plan/implementation
commit for the main "fly it like the pilot" change`) plus the fix round
(`148b8df9`: U31 trigger-decoupling test + pedal NaN guard) and the re-review approval
(`685c0c4a`). Code touched: `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` (+457/-),
`flight_profile.lua` (+112, all new tuning constants — plain numeric literals, no new division by
a literal 0), `aircraft-layer/tests/test_flight_control_law.py` (+955), `test_flight_control_lua.py`
(+29), plus plan/alignment/review docs and agent-memory files. No file under any `pyproject.toml`,
`package.json`, or Lua `require` set changed.

### Dependency Status

No dependency change.

### LAN / port-scanner surface

No new listening socket, no new HTTP endpoint, no new wire field parsed from the network in this
batch. The new `dbg_*` trace fields (`break_hold_w`, `u_c_hold`, `s_turn`, `s_h`, `one_way`,
`stick_ff_rate`, `pedal_speed_ff`, `w_yaw`, `vff_target`, `u_c_vff`, `vff_gate`) are appended to
`format_trace_line`'s own `FLIGHT_TRACE_ENABLED`-gated log line, written to a local file only, never
sent over any socket. Verified the format-string placeholder count against the argument list at
the call site (`flight_control.lua:4085-4155`): 11 new `%s` placeholders added at the end of the
format string, 11 new `tostring(l.dbg_*)` arguments added at the end of the argument list, in the
same order — no mismatch, no injection (every value is `tostring()`-wrapped Lua number/boolean,
never interpolated as a format directive itself).

### LLM prompt injection

No new text surface read by a model in this batch. Not applicable.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `flight_control.lua`, `law_pedal_feedforward_rate` (fix-round commit `148b8df9`) | `if collective_enabled and law_is_finite(u_c_rate) then` | The required fix itself: guards the collective term against a non-finite `u_c_rate` leaking through `0 * NaN = NaN` into `d_t_y` (pedal channel) and the `pedal_hover_ref` nudge. Confirmed red/green per the commit message (removing the guard makes the new NaN-pedal test fail, `t_y` goes NaN) and independently verified `law_is_finite` itself (`type(v)=="number" and v==v and v~=huge and v~=-huge`) correctly rejects NaN and both infinities. | None — fix is correct and tested. |
| `flight_control.lua`, `law_vff_target` | `if not law_is_finite(w_ref) or not law_is_finite(a_u_goal_s) or not law_is_finite(lambda) then return 0.0 end` | New vertical feed-forward target function; guards all three inputs before any arithmetic, returns the safe "missing" value (0.0) rather than a plausible default, consistent with "sane values, always". `target` is then `law_clamp`-ed, and since inputs are already finite the clamp behaves correctly (no NaN bypasses it). | None. |
| `flight_control.lua`, stick-coupling term (section B) and `yaw_hold_band` (section C(b)) | `if law_is_finite(ias_kmh) and profile.X > profile.Y then …` | Both new terms guard `ias_kmh` before dividing, and guard the denominator's sign before dividing (`stick_coupling_ref_kmh > stick_coupling_zero_kmh`, `yaw_hold_off_kmh > yaw_hold_full_kmh`) — no div-by-zero, no NaN propagation. Both default to 0 (the coefficient, not a plausible speed) when `ias_kmh` is non-finite. | None. |
| `flight_control.lua:~1355` (`alt_accel_cap_routine`'s `fast_frac`), new in this batch | `local fast_frac = law_clamp((ias_kmh - profile.schedule_full_speed_kmh) / (profile.alt_accel_cap_fast_kmh - profile.schedule_full_speed_kmh), 0.0, 1.0)` — no `law_is_finite(ias_kmh)` guard, unlike the two siblings above in the same diff | Traced the consequence: `law_clamp` does not reject NaN (`v < lo`/`v > hi` are both false for NaN, so it returns `v` unclamped) — if `ias_kmh` is non-finite, `fast_frac` is NaN, `alt_accel_cap_routine` is NaN, and the two clamps that read it (`a_ref_h`'s cap and `w_ref_ceiling`'s `math.max(alt_accel_cap_routine, 1e-6)`) become no-ops for that frame, silently defeating the routine shaper's own protective cap rather than falling back to a safe bound — exactly the "sane values, always" shape this rule exists to catch. **However this is not a new gap**: `alt_accel_cap` itself (computed two lines above, pre-existing code unchanged by this diff, via `schedule_g`/`frac = law_clamp(ias_kmh / profile.schedule_full_speed_kmh, 0.0, 1.0)`) already has the identical unguarded NaN path and already defeats the very same two downstream clamps today. The new `alt_accel_cap_routine` is a second value inheriting the same pre-existing defect, not a newly-introduced one — and `ias_kmh` is derived from `measured.ias_mps`, DCS's own in-process telemetry, never LAN input, so there is no externally-reachable attack path either way. | None from Security (pre-existing, not reachable from the LAN/dependency threat model) — see "Passed to Reviewer" below. |
| `flight_profile.lua` (all additions) | New tuning constants (`k_pedal_from_collective_rate_fast`, `k_pedal_from_speed`, `k_stick_from_collective`, `stick_coupling_ref_kmh`/`_zero_kmh`/`_max_scale`, `yaw_hold_full_kmh`/`_off_kmh`, `k_vff_climb`/`_descent`/`_a`, `vff_max`/`_min`, `collective_ff_rate_max_per_s`, `alt_accel_cap_fast_mps2`/`_kmh`) | Plain numeric literals, no division by a literal zero anywhere in the file, no network/file/process I/O. | None. |
| Full diff | grep for `eval(`, `exec(`, `loadstring`, `dostring`, `os.execute`, `os.system`, `subprocess.`, `pickle.load`, `yaml.load(`, hardcoded secret/token/key/password patterns | Zero hits in the added/changed lines (checked both the Lua and the test-file diffs). | None. |
| `aircraft-layer/tests/test_flight_control_law.py`, `test_flight_control_lua.py` | New tests reuse the pre-existing `_run()` harness (subprocess over a locally-authored Lua driver string) | Pre-existing test infrastructure, not touched by this diff's logic; driver strings are test-authored, not external/untrusted input. | None. |

### Passed to Reviewer

- `alt_accel_cap_routine`'s `fast_frac` (`flight_control.lua`, new in this batch) has no
  `law_is_finite(ias_kmh)` guard, unlike its two siblings added in the same diff (stick-coupling,
  yaw-hold-band) — it mirrors a pre-existing gap in `alt_accel_cap` itself rather than introducing a
  new one, and `ias_kmh` is internal telemetry, not LAN input, so it carries no security verdict.
  Worth a one-line consistency fix under "sane values, always" at the Reviewer's discretion.

### Verdict

APPROVED

### Required Fixes (if any)

None.
