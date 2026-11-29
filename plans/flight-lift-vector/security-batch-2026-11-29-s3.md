## Security Deep Analysis: BL-16 sortie-3 fix batch (`32cb4eb6..9040ddc8`)

Mode 2 (`AGENTS.md` "Recommended Role Sequences" / root `CLAUDE.md` "Agents" -- once per batch of
stages actually built together, after Reviewer, before DoD). Video game add-on context: DCS
World Mi-24P/Petrobrain, nothing here controls real hardware; single-user, LAN-only.

Scope as given: diff `32cb4eb6..9040ddc8` over `aircraft-layer/dcs-export/Petrobrain/
flight_control.lua`/`flight_profile.lua` (climb-scoped pedal limit, speed-up trigger, two-tier
VRS, per-axis anti-windup split), `aircraft-layer/src/api/server.py` (new VRS wire fields
`vrs_tight_ias_kmh`/`vrs_tight_max_descent_mps`), body-layer's `belief/flight_control.py` and
`body.py` (60 s SAU retry removed), and the SAU sequence files (`controls-to-petrovich.md`/
`controls-to-player.md` press/wait/release rows).

Threat model restated (user direction, 2026-11-28/2026-11-27): single-user, LAN-only; a LAN peer
sending Petrobrain *commands*, or a well-formed-but-false value, is explicitly not a finding --
only OWASP-style network/parsing flaws count (non-finite/malformed wire values, unbounded input,
injection, listener exposure).

### Dependency Status

No dependency change. No new package in any `pyproject.toml`/requirements file in either touched
subproject.

### New wire fields: `vrs_tight_ias_kmh` / `vrs_tight_max_descent_mps`

This is the `[[AC-B14]]`-shaped question (does the Lua side independently re-check what the
Python side validated, or trust it blindly): both ends check, independently, with matching
bounds.

- **Python side** (`aircraft-layer/src/api/server.py:668-674`): both fields added to
  `_FLIGHT_CONTROL_LIMITS_BOUNDS` with `(0.0, 200.0)` / `(0.0, 50.0)`. The one consumer of this
  table, `POST /command/flight_lease`'s handler (`server.py:1999-2031`), rejects the **whole**
  `limits` message on any field that is a `bool`, not `int`/`float`, non-finite
  (`math.isfinite`), or outside its own `[lo, hi]` -- same posture as every other limit field on
  this endpoint, not a new code path.
- **Lua side** (`flight_control.lua:334-337`, `FC_LIMIT_BOUNDS`): the same two keys, the same
  `(0.0, 200.0)`/`(0.0, 50.0)` bounds, consumed by `apply_limits_bounds_checked`
  (`flight_control.lua:4002-4018`) -- `extract_json_number_field` itself already discards a value
  that parses to NaN or `+-math.huge` (`core.lua:269-280`, confirmed by reading it: `value ~= value`
  and the two `math.huge` checks, same shape as the function's own docstring describes), and
  `apply_limits_bounds_checked` then rejects the whole message if any present field is outside
  `[lo, hi]`, never partially applying. **This is the fix shape `[[AC-B14]]` was filed because
  `handle_ai_pilot_goal_command` lacked** -- here the Lua side does not trust the Python-side
  validation at all; it re-derives from the raw JSON text and re-bounds independently. No gap.
- **Value's actual consumer**: `law_update`'s VRS taper (`flight_control.lua:1748-1753`) divides
  by `limits.vrs_tight_ias_kmh` only inside `if ias_kmh < limits.vrs_tight_ias_kmh and
  limits.vrs_tight_ias_kmh > 0.0 then` -- the zero-divisor case is excluded by the same
  conditional that guards entry, not a separate check bolted on after a crash. No new division-
  by-zero path.

### IAS validity hardening (`read_measured`, `flight_control.lua:3074-3076`)

```lua
local ias_mps = safe_call(LoGetIndicatedAirSpeed)
local ias_valid = law_is_finite(ias_mps) and ias_mps >= 0.0
if not ias_valid then ias_mps = 0.0 end
```

replacing the old `type(ias_mps) == "number" and ias_mps == ias_mps` (a hand-rolled NaN check
only -- `nan ~= nan` is the only thing that test catches; `+-math.huge` and a negative reading
both pass it unchanged). `law_is_finite` (`flight_control.lua:597-599`) is `type(v) == "number"
and v == v and v ~= math.huge and v ~= -math.huge` -- catches NaN and both infinities, and the
new `>= 0.0` floor rejects a negative reading too, degrading to `0.0` (parked/zero-speed, the
project's own "non-finite-at-the-boundary -> safe default" pattern) rather than letting a
negative value reach the VRS taper's `ias_kmh < limits.vrs_ias_threshold_kmh` comparison (which
would read as "well inside VRS territory" for a negative number, a wrong-but-not-exploitable
reading the old code already permitted and this change closes as a side effect). This input is
`LoGetIndicatedAirSpeed()`, a direct DCS scripting-engine call -- not LAN-sourced -- so this is
hardening of an internal sensor read, not a new wire boundary; recorded because it is exactly the
project's own recurring finite-at-the-boundary category, applied correctly.

### SAU sequence files: `wait_s(0.5)` rows and the removed 60 s retry

`controls-to-petrovich.md`/`controls-to-player.md` gain explicit press/`wait_s(0.5)`/release row
triples per channel button, parsed by `effector_sequences._WAIT_ROW_RE`
(`r"^wait_s\(\s*([0-9]+(?:\.[0-9]+)?)\s*\)$"`) into a `WaitRow(wait_s=0.5)` consumed by
`effector_engine.advance` as `next_due_sim = now_sim + row.wait_s`.

- **Not LAN-reachable.** These rows come from `config/sequences/mi-24p/*.md`, a curated file
  shipped with the project and loaded at startup (`effector_sequences.load_sequences`) --
  the same posture the prior pass (`security-batch-2026-11-29.md`) already established for
  `blind_write` in `effectors.toml`. No runtime input reaches this regex or this file.
  `_WAIT_ROW_RE` also only matches unsigned digits (no `-`, no exponent), so even a hand-edit
  cannot encode a negative or absurdly-scaled wait through this specific regex; the column is a
  plain decimal written by the pilot.
  magnitude from this file is bounded only by human judgement, same as every other number in a
  curated sequence row (a `value` cell, a `condition` cell) -- not a new category of risk this
  batch introduces.
- **Does a wait row create a write storm?** No: `advance` processes at most one step (a press, a
  wait, or a release) per poll per trigger once a run is active, gated by `next_due_sim`; a wait
  row's only effect is to delay the *next* row's own write by `wait_s`, never to loop or repeat a
  write. The specific defect this batch fixes (debug-2026-11-29-s3.md item 4, the removed `SAU_
  TAKEOVER_RETRY_WINDOW_S`) was itself the one path in this codebase that *could* repeat a whole
  trigger's writes on a schedule (re-firing `EffectorTrigger.CONTROLS_TO_PETROVICH` every poll for
  60 s) -- and this batch removes that mechanism outright, closing the one write-repetition path
  that existed, not introducing one. `fire_effector_trigger`'s own guard
  (`EffectorTrigger.CONTROLS_TO_PETROVICH not in runner.effector_state.runs`) also meant a repeat
  while already running was already a no-op; the removed code's cost was restarting the run from
  row 1 against an already-correct cockpit state (a correctness question, not an unbounded-write
  one), per the batch's own comment.
- **Does a wait row create an unbounded wait?** No: `wait_s` is a fixed literal read once at
  parse time (`float(wait_match.group(1))`), not a value that can grow at runtime, and the engine
  has no retry/reschedule path that could compound it. The field has no declared `lo`/`hi` bound
  the way a `tuning.real` constant would (it is sequence-file data, not a behaviour-affecting
  constant per root `CLAUDE.md`'s tuning rule), but the only source for it is the curated file
  itself.

### Broader diff sweep

- `flight_control.lua`'s other new logic this batch (the climb-scoped pedal-margin limit
  `pedal_margin_frac / profile.pedal_climb_margin_band_frac`, the second speed-up trigger, the
  per-axis `phi_not_following`/`theta_not_following` anti-windup split) reads only internal
  telemetry/state (`measured.*`, `state.*`, `profile.*` -- the latter two are compile-time Lua
  profile literals, not wire-sourced) and divides only by `profile.pedal_climb_margin_band_frac`
  (a fixed non-zero literal, `0.1`, in `flight_profile.lua`) -- no new external input, no new
  non-finite-propagation path, no new division by a value that can reach zero from outside the
  file.
- `flight_profile.lua`'s two new fields (`pedal_climb_margin_band_frac = 0.1`,
  `pedal_truly_pinned_margin_frac = 0.02`) are Lua table literals in a per-aircraft profile file,
  never sent or received over any wire.
- Full-diff grep for `eval|exec|loadstring|dostring|os\.system|subprocess|pickle|yaml\.load|
  shell=True|password|secret|api_key|token`: zero hits across the whole `32cb4eb6..9040ddc8`
  diff.
- `body.py`'s 101-line diff is entirely the `SAU_TAKEOVER_RETRY_WINDOW_S` removal addressed above
  (constant, docstring, the `elif`-branch retry logic, and its own test updates) -- no new wire
  field, no new file path, no new external-input handling.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `aircraft-layer/src/api/server.py:668-674`, `:1999-2031` | New `_FLIGHT_CONTROL_LIMITS_BOUNDS` entries, existing `isinstance`/`isfinite`/range-check loop | Same validated path every other limit field already uses; whole-message reject on failure. | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua:334-337`, `:4002-4018` | `FC_LIMIT_BOUNDS` mirrors the Python bounds; `apply_limits_bounds_checked` re-derives from raw text via `extract_json_number_field` (which itself drops NaN/`+-huge`) and re-bounds independently | Correctly applies the `[[AC-B14]]` fix shape -- Lua does not trust the Python-side check. | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua:1748-1753` | `ias_kmh / limits.vrs_tight_ias_kmh` | Division guarded by the same conditional's own `limits.vrs_tight_ias_kmh > 0.0` clause; zero-divisor case is excluded by construction, not caught after the fact. | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua:3074-3076` | `law_is_finite(ias_mps) and ias_mps >= 0.0` replacing a NaN-only hand check | Closes the `+-math.huge`/negative gap the old check left open on an internal (non-LAN) sensor read; degrades to `0.0`, the project's own safe-default pattern. | None. |
| `body-layer/src/belief/effector_sequences.py:310` `_WAIT_ROW_RE` / `effector_engine.advance`'s `next_due_sim` | New `wait_s(0.5)` rows in curated `.md` sequence files | Config-file-only (not LAN-reachable); regex accepts only unsigned decimals; no write-repetition or unbounded-wait path -- the one mechanism that *could* repeat writes on a schedule (the SAU retry) is removed by this same batch. | None. |
| Full-diff `eval\|exec\|loadstring\|dostring\|os\.system\|subprocess\|pickle\|yaml\.load\|shell=True\|password\|secret\|api_key\|token` sweep | grep over the whole `32cb4eb6..9040ddc8` diff | Zero hits. | None. |

### Passed to Reviewer

- `pedal_climb_margin_band_frac` (0.1) and `pedal_truly_pinned_margin_frac` (0.02) are both
  "first cut, unmeasured against a real flight" per the batch's own comments -- a calibration
  question, not security.
- The per-axis anti-windup split (`phi_not_following`/`theta_not_following` replacing the shared
  `attitude_not_following` gate) is a control-law correctness fix (a break's large bank error no
  longer freezes pitch trim) -- what Petrovich does in the cockpit, not a security question. No
  verdict given here.
- The removed `SAU_TAKEOVER_RETRY_WINDOW_S`/retry window's replacement reasoning ("a single fire
  is reliable now that presses are followed by releases") rests on the sequence files' new
  press/wait/release shape actually being flown and confirmed -- a behaviour question for the
  test card, not a security one.

### Verdict

**APPROVED**

Both new wire fields (`vrs_tight_ias_kmh`/`vrs_tight_max_descent_mps`) follow this project's own
established double-validation pattern precisely: Python rejects the whole message on an
out-of-bounds or non-finite value, and `Export.lua` independently re-derives and re-bounds from
the raw text rather than trusting the sender -- the exact gap `[[AC-B14]]` was filed for on a
different endpoint is closed here by construction. The IAS-validity hardening closes a real
`+-math.huge`/negative gap on an internal sensor read. The SAU sequence `wait_s` rows are
config-file-only, regex-bounded to unsigned decimals, and introduce no write-repetition or
unbounded-wait path -- if anything, this batch removes the one mechanism in this diff's history
that could have repeated writes on a schedule. No finding in this pass requires filing a backlog
ID; none met the bar.
