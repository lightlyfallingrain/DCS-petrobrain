## Security Deep Analysis: BL-B154 (the one flight law, Stages 0-8)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the control law reviewed here flies the simulated Mi-24P. Nothing here controls real
hardware.

**Batch:** all of BL-B154 (Stages 0-8, including amendments 5-16 and the break manoeuvre),
one security pass before merge, per user direction (`feedback_security_once_before_merge`).
Commit range `main...HEAD` on `feature/bl-b154-one-law`, tip `582f2986`.

### Dependency Status

No dependency change. No new package, no new install-time script. `replay_one_law.py`'s `--law`
path shells out to a Lua interpreter already required by this project (`luajit`/`lua5.1`/`lua`
on `PATH`) — not a new dependency, and it is invoked with an argument list (`subprocess.run([...],
...)`), never through a shell.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `aircraft-layer/dcs-export/Petrobrain/debug_api.lua` `handle_profile_command`/`profile_slot` (~L395-515) | New `one_law__NAME` debug-profile keys, gated by an unauthenticated collector op | Fails closed correctly: `profile_slot` returns `tbl=nil`/`bounds=nil` for any name not in `ONE_LAW_KEYS`/`ONE_LAW_SHARED_KEYS`, which the caller checks before touching `tbl[field]`; `finite(value)` (NaN- and ±Inf-safe: `v==v`, `v~=math.huge`, `v~=-math.huge`) is checked before the numeric-range comparison, so a NaN value cannot bypass the bound by making `value < bounds[1]` false. Reached only when `M.ENABLED` (the `Scripts\aircraft_layer_debug_api.flag` file is present) — a testing aid, off by default, and the op itself (an unauthenticated LAN peer setting a flight-law gain) is accepted per this project's rule that a LAN peer issuing a command is not a threat. | None |
| `aircraft-layer/src/collector/server.py` `EXPORT_SCRIPT_VERSION`, `aircraft-layer/src/api/server.py` `_FLIGHT_CONTROL_LIMITS_BOUNDS` | Version bump + removal of three bound entries (`max_accel_mps2`, `rotor_rpm_floor_pct`, `vrs_tight_ias_kmh`) | Clean bound removal: these three limits were read only by the retired "today's law", removed everywhere at once (`Export.lua`, `flight_control.lua`, `body-layer/src/belief/flight_control.py`, `defaults.toml`) alongside the mechanism they bounded — confirmed by grep, no live reference survives. Same pattern already approved for BL-B150 (`bl-b150-simple-break-security-approved`). | None |
| `body-layer/src/belief/flight_authority.py` `decide_pedal_binding_speech`, `_take_over_cap_speech` | New/changed speech-decision functions reading `measured_ground_speed`, `speed_goal_kmh`, `measured_ias_kmh` from the wire-mirrored `FlightControlState`/`FlightAuthorityState` | Both now guard with `math.isfinite` before any comparison or `round()`/`int()` — exactly the fix pattern this project's recurring "unguarded non-finite float at a LAN-JSON boundary" category calls for (`project_bl16_flight_authority_nan_int_crash`). `new.ias_kmh` in `_take_over_cap_speech` is compared (`<= MAX_IAS_KMH`) without an explicit `isfinite` check, but a NaN there only fails that comparison (never True) and falls through to the already-finite-checked `measured` path — no crash, no bypass of a safety bound. | None |
| `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`, `flight_signals.lua`, `flight_step_aid.lua`, and the bulk of `flight_control.lua`'s diff | ~6,600 lines touched, no `src/api/`, `src/schema/`, or `body-layer/` files among them except the three above | Pure intra-process Lua module boundary (`dofile`-composed inside one `Export.lua` process), not a LAN-HTTP boundary — same reasoning already recorded for BL-16 LV-3 (`project_bl16_lv3_pure_lua_internal_no_wire_surface`). `Export.lua`'s own version-bump log (L259-368) confirms stage-by-stage "no wire field change" for every amendment except Stage 8, whose only wire change is three status-line fields being *dropped* (never a new or widened one). | None |
| `body-layer/tools/flight_test.py`, `aircraft-layer/tools/replay_one_law.py` | New/extended operator-run tools: a LAN HTTP client polling the collector (`flight_test.py`), an offline log-replay CLI that shells out to a local Lua interpreter (`replay_one_law.py`) | Neither is a listener. `flight_test.py` is a client the operator runs against their own collector; every numeric field it reads off the wire is `isinstance`/`math.isfinite`-guarded before use (`with_ias`, `_break_poll`). `replay_one_law.py` parses trace lines with `tonumber`/`string.gmatch` into a Lua driver script, never `load`/`loadstring` on untrusted content, and feeds the Lua subprocess through `subprocess.run([...], input=...)` (argument list, not a shell) with files the operator names on the command line, not attacker-controlled. | None |
| Full diff | Secrets/credentials/LAN addresses in tracked files (repo is public since 2026-12-11) | Grepped the diff for IPs, `api_key`/`secret`/`password`/`token`; no hits besides the words "secret"/"token" appearing in unrelated prose/variable-name contexts (e.g. "token" as a Lua parse token). | None |

### Passed to Reviewer

(Player-experience/correctness, not a security verdict)
- The many `one_law__*` bound tables in `debug_api.lua` are explicitly documented as "first cut"
  for several keys (`k_ball_pedal`, `routine_climb_rate_mps`, `k_yaw_rate_i`, `k_drift_hold`) —
  whether those ranges are the *right* flight envelope is a "sane values" / Reviewer question, not
  a security one; the guard mechanism itself (finite + range check, fail-closed on an unknown
  name) is sound.

### Verdict

**APPROVED**

### Required Fixes (if any)

None.
