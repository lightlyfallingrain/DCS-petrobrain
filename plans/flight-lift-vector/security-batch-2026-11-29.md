## Security Deep Analysis: BL-16 batch, 2026-11-29 (terrain gate split, protective caps,
controllability-first pedal scaling, trace label fix, `measured_ground_speed` from `fc_est_v_g`,
`blind_write` registry field)

Mode 2 (`AGENTS.md` "Recommended Role Sequences" / root `CLAUDE.md` "Agents" -- once per batch of
stages actually built together, after Reviewer, before DoD). Video game add-on context: DCS
World Mi-24P/Petrobrain, nothing here controls real hardware; single-user, LAN-only.

Scope as given: the 2026-11-29 fix batch, diff `7c55310d..53924c79` over
`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`/`flight_profile.lua`, body-layer's
`belief/flight_authority.py`, `belief/flight_control.py`, `belief/effector_registry.py`,
`belief/effector_engine.py`, `config/defaults.toml`, `config/sequences/mi-24p/effectors.toml`
(plus their own tests). One more fix round is in flight in parallel but touches only test
fixtures and docs per the dispatch brief, so this diff is treated as final.

Threat model restated (user direction, 2026-11-28/2026-11-27): single-user, LAN-only; a LAN peer
able to send Petrobrain *commands*, or a well-formed-but-false value, is explicitly not a
finding -- only OWASP-style network/parsing flaws count (non-finite/malformed wire values,
unbounded input, injection, listener exposure).

### Dependency Status

No dependency change. No new package in any `pyproject.toml`/requirements file in either touched
subproject.

### New wire field traced: `fc_est_v_g` -> `measured_ground_speed`

`body-layer/src/belief/flight_control.py` adds `_as_optional_ground_speed_kmh` (lines ~425-434)
as the parser for the new `fc_est_v_g` (m/s) sample field, converting to km/h for
`FlightControlState.measured_ground_speed`:

```python
def _as_optional_ground_speed_kmh(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value) * 3.6
    if not math.isfinite(result):
        return None
    return result
```

Checked against this project's own recurring finding category (the `json.loads`
NaN/Infinity-at-the-LAN-boundary pattern,
`.claude/agent-memory/security/project_nan_infinity_int_conversion_at_lan_boundary.md`, and this
branch's own prior instance,
`.claude/agent-memory/security/project_bl16_flight_authority_nan_int_crash.md`):

- `bool` excluded before the numeric `isinstance` check (Python's `bool` is an `int` subclass;
  other call sites on this same module, e.g. `_as_optional_float`, follow the identical pattern).
- `math.isfinite` is applied **after** the `* 3.6` multiply, not before -- correct order: a `NaN`
  or `inf` input multiplied by a finite constant stays non-finite, so the gate still catches it;
  there is no scaling step that could turn a non-finite input into something that passes
  `isfinite` by accident.
- The only consumer this batch adds, `flight_authority.decide_pedal_binding_speech`, compares the
  result only with `is None` and `>=` against `PEDAL_BINDING_SPEECH_MAX_KMH` (a tuning float) --
  no `int()`, no indexing, no division. A `NaN` on this specific comparison path is not actually
  reachable (the `isfinite` guard already rejects it before it is stored), but even a
  hypothetical`NaN` here would just make `>=` evaluate `False` (Python's IEEE-754 behaviour) and
  fall through to silence -- not a crash, not a wrong action taken, matching this project's
  "non-issue, LAN peer sending a false value" scoping even in the counterfactual.
- Negative values are not separately rejected (ground speed is physically non-negative), but
  nothing on this path divides, indexes, or converts to `int` by a negative magnitude -- it is a
  `>=` comparison only. A negative value simply reads as "well below the hover threshold," which
  is a correctness question (passed to Reviewer below), not an exploit.

**No gap.** This is the correctly-applied version of the pattern this project has now hit five
times on this one mirror; it is the fix, not a new instance.

### `effector_registry.py` / `effector_engine.py`: new `blind_write` field

`EffectorDef.blind_write: bool = False` is parsed in `_resolve_entry` with a strict
`isinstance(blind_write, bool)` check that returns a `RegistryError` (loud failure, matching every
other field validator on this entry) rather than coercing a non-bool silently. The field's only
source is `body-layer/config/sequences/mi-24p/effectors.toml` -- a curated file shipped with the
project, not a value that arrives over the LAN or from any runtime input. There is no path here
from untrusted network data to this flag.

Asked the OWASP-shaped question the standing scope calls for anyway: could a malformed or hostile
*value* here cause a crash or wedge the poll loop? No -- `entry.get("blind_write", False)` on a
TOML table either returns a `bool` (accepted) or something else (rejected with a typed error, same
as `unverified`'s existing handling two lines above). No exception propagates uncaught.

`effector_engine.py`'s change wraps the existing R12 self-check block in
`if not effector_def.blind_write:` -- when true, the row's self-check and "unknown readback" skip
are both bypassed and the write fires unconditionally. This changes *when a physical control gets
written*, which is this project's stated out-of-scope ("what the player experiences in DCS" /
"a switch thrown at the wrong time") unless it also constitutes a new way for hostile network
input to reach `LoSetCommand` with an unsafe value -- it does not: the six entries given
`blind_write = true` in this batch (`p_sau_b/h/k/t_channel_off`, `p_sau_h/k_channel_on`) all write
a fixed `{on = 1.0, off = 0.0}` literal from the TOML table, the same two constants every other
momentary-button entry already writes; `blind_write` changes only whether the self-check runs
first, never what value is written or where it comes from. No new numeric value, no new field
path, reaches `LoSetCommand` through this change.

### Lua control-law changes (`flight_control.lua`/`flight_profile.lua`)

Pure internal flight-law code: no new wire boundary, no new external input. Every new division
site introduced in this batch is already finite/guarded by construction or inherited from an
existing guard:
- `law_terrain_w_floor`'s `baseline_asl` rename/split is a pure refactor of an existing formula
  (two call sites instead of one), not a new division.
- `a_required = (sink_now * sink_now) / (2.0 * math.max(alt_accel_cap, 1e-6))` -- pre-existing
  `math.max(..., 1e-6)` guard, unchanged by this batch.
- The new `protective_accel_cap_mps2`/`protective_w_cap_mps` clamps (`law_clamp`) are applied to
  already-computed values, introduce no new division, and only ever *narrow* a previously
  completely uncapped ("needed means needed") quantity -- the batch's whole purpose here is
  closing an unbounded-magnitude gap the user measured directly (1458 m/s^2, a 59 m/s single-frame
  `w_ref`), which is exactly the "unbounded/malformed value that could wedge or misbehave a
  control loop" category this role is asked to check. Confirmed narrowing, not widening: both new
  tuning constants are finite literals (`5.0`, `12.0`) with `lo`/`hi` bounds in the Python-side
  `tuning.real` declarations, so a config-file edit cannot reintroduce non-finite values here
  either (`defaults.toml`'s generated entries carry the same `20.0 .. 150.0` style range checks
  the project's tuning loader already enforces elsewhere).
- `pedal_margin_frac` scaling (`a_ref_final = a_ref_final * pedal_margin_frac`) multiplies by a
  value already computed and clamped to `[0, 1]` earlier in the same function (pre-existing code,
  not touched by this batch) -- no new non-finite-propagation path.

No `net.dostring_in`, `loadstring`, `dofile`, or any dynamic-code path appears in this diff
(confirmed by grep over the batch's changed hunks for `eval|exec|loadstring|dostring|subprocess|
os\.system|pickle|yaml\.load|shell=True`; zero hits). No new file path is built from any
externally-sourced string.

### Trace label fix (`format_trace_line`, defect 6)

Reorders label strings to match an existing argument order; no new value is added to the log line,
no secret-shaped field is introduced. `aircraft_layer_debug.log` remains a local file written by
the aircraft-layer process, not reachable over the network. Not a finding.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer/src/belief/flight_control.py` `_as_optional_ground_speed_kmh` | `float(value) * 3.6` then `math.isfinite` | Correctly applies the finite-check-after-scaling pattern at a LAN-mirrored wire field; excludes `bool`; matches this project's established fix shape for the recurring NaN/Infinity category. | None. |
| `body-layer/src/belief/effector_registry.py` `blind_write` field parse | `entry.get("blind_write", False)`, strict `isinstance(..., bool)`, typed `RegistryError` on mismatch | Config-file-only input (curated TOML, not LAN-reachable); malformed value fails loud, not silently coerced; no crash path. | None. |
| `body-layer/src/belief/effector_engine.py` R12 bypass under `blind_write` | Skips self-check/unknown-readback skip; writes a fixed TOML literal unconditionally | Changes *when* a momentary button fires, never *what value* is written or its provenance -- no new value reaches `LoSetCommand`. Correctness question (could the flag be set on a non-momentary shape by a future curator) passed to Reviewer below, not a security gap as configured today. | None (security). |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` `law_terrain_w_floor` split, `protective_accel_cap_mps2`/`protective_w_cap_mps` clamps | New caps narrow a previously-uncapped physical demand to a finite, bounded range; no new division introduced | This is the fix for an unbounded-magnitude issue the user measured directly, not a new risk. | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` `pedal_margin_frac` scaling, trace-label reorder | Multiplies by a pre-existing `[0,1]`-clamped value; reorders log labels only | No new external input, no new non-finite path. | None. |
| `net.dostring_in`/`eval`/`exec`/`loadstring`/`dofile`/shell/pickle/yaml sweep over this batch's diff | grep over changed hunks | Zero hits in this batch. Pre-existing sandboxed-rule-interpreter and probe-hook instances (outside this diff) already on record from the 2026-11-28 batch review. | None. |

### Passed to Reviewer

- Whether `blind_write = true` could ever be set, by a future curator, on an entry whose shape is
  not actually momentary (the field's own docstring states the invariant it relies on --
  "momentary button whose own arg is the click pulse" -- but `_resolve_entry` does not itself
  cross-check `blind_write` against `shape`/`absolute_write`). This is a config-correctness /
  design-invariant question (what Petrovich does to a physical switch), not a network-security
  one under the current six entries, all of which are confirmed-momentary OFF/ON buttons sharing
  `shape = default_square_button` with the project's other `absolute_write`-excluded entries. No
  verdict given here.
- `measured_ground_speed` not rejecting a negative value (ground speed is physically non-negative)
  -- purely a comparison (`>=` against a threshold), not exploitable, but worth Reviewer's
  attention if a future consumer does more with the field than this gate does.
- `break_max_bank_deg` 30 -> 40, `PEDAL_BINDING_SPEECH_MAX_KMH` 80 -> 25, the pedal-margin-graded
  climb scaling, and the routine-vs-protective terrain-gate split are all calibration/behaviour
  questions (what Petrovich does in the cockpit), not security -- no verdict given here.

### Verdict

**APPROVED**

No findings require a fix before DoD. This batch's primary security-relevant content --
unbounded-magnitude protective demands reaching the control law, and a new wire field parsed from
`fc_est_v_g` -- are both handled correctly: the former is newly *capped* (closing a gap, not
opening one), and the latter follows this project's own established finite-at-the-boundary
pattern precisely. The `blind_write` registry field is config-file-scoped and does not create any
new path from external/LAN input to a physical-control write.
