## Security Deep Analysis: BL-16 batch, 2026-11-28 (mode-2 slow-down, SAU-take retry, SAU/SPUU sequences, LV-2 break rework, low-speed yaw authority + `fc_pedal_binding`, floor protection, branch-rule hook `cwd` fix)

Mode 2 (per `AGENTS.md` "Recommended Role Sequences" / root `CLAUDE.md` "Agents" — once per
batch of stages actually built together, after Reviewer, before DoD). Video game add-on
context: DCS World Mi-24P/Petrobrain, nothing here controls real hardware.

Base `aa9dc4e0` (the prior batch's own security-review record commit) .. tip `c7f3d2ef` on
`fix/bl16-flight-epoch-bound` (= `feature/bl16-lift-vector-law`), checked out as `sec-batch`.
Scope as given: `aircraft-layer body-layer/src body-layer/config .claude/settings.json`.
Diffstat: 21 files, +3936/-283.

Threat model restated (user direction, 2026-11-28/2026-11-27): single-user, LAN-only; a LAN
peer able to send Petrobrain *commands* is explicitly not a finding
(`.claude/agent-memory/security/project_lan_commands_not_a_threat.md` /
`docs/security-lan-command-threat-model` per the recent merge) — only OWASP-style
network/parsing flaws count (non-finite/malformed wire values, unbounded input, shell
injection).

### Dependency Status

No dependency change. No new package in any `pyproject.toml`/requirements file in either
touched subproject.

### Prior finding, confirmed fixed, not reopened

The previous batch's security review (`plans/flight-lift-vector/security.md`, base `bbddd80b`)
blocked on one Required Fix: an unguarded `int()` on `flight_authority.decide_carried_value_
speech` reachable from a non-finite `fd_alt`/`fd_ias`. Checked against this batch's base
(`aa9dc4e0`, i.e. already in `main` before this batch started): `flight_authority.py`'s own
`_as_optional_float` (lines 71-84) now does `if not math.isfinite(result): return None` before
any value reaches that function, and this batch's diff to `flight_authority.py` (the new
`decide_pedal_binding_speech` only) does not touch that guard. **Verified fixed, not re-opened.**

### New wire field traced: `fc_pedal_binding`

`Export.lua`'s `flight_control.lua` law sets `fc_pedal_binding` (bool), relayed through
`aircraft-layer/src/schema/flight_control.py`'s `_optional_bool` (strict `isinstance(raw, bool)`,
raises `FlightControlParseError` — not a silent coercion — on anything else, matching every
other `fc_in_band_*` bool field on this schema) and mirrored on the body-layer side by
`belief/flight_control.py`'s new `_as_optional_bool` (`if not isinstance(value, bool): return
None` — degrades to "unknown" rather than raising, matching the mirror's own established
posture for every other field). `belief.flight_authority.decide_pedal_binding_speech` reads it
only through a `prev.pedal_binding is None or new.pedal_binding is None -> return None` guard
before any edge comparison, so a missing/malformed reading on either schema side never reaches a
boolean truth-table decision with a `None` standing in for `False`. **No gap**: both the
aircraft-layer parse and the body-layer mirror reject (loud) or degrade (quiet-to-`None`)
exactly per this codebase's own established two conventions for a schema field vs. a mirror
field — never silently misparsed as a usable value.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `.claude/settings.json` branch-rule hook | `cwd=$(echo "$input" \| jq -r '.cwd // empty')` then `git -C "${cwd:-$CLAUDE_PROJECT_DIR}" rev-parse --show-toplevel` | The new `cwd` value (from the hook's own JSON payload, not LAN/network input) is extracted via `jq -r` and used only inside double quotes, in `-C "..."` and later only in `[ "$top" = "$root" ]`/printf argument position — never concatenated unquoted into a command string, never `eval`'d. Embedded shell metacharacters or `$(...)` in a payload value cannot execute: bash does not re-parse a variable's *contents* as a command on ordinary `"$var"` expansion, only on an explicit `eval`, which this script does not use. Also out of the stated LAN threat surface — `cwd` is harness-local tool-call metadata, not something a LAN peer can set. | None. |
| `body-layer/src/belief/ai_pilot_wheel.py` `_parse_held_speed`/`_parse_float` (`apw_speed_text`) | `float(value)` on a string from the LAN-facing aircraft-layer mirror; Python's `float()` accepts `"nan"`/`"inf"`/`"-inf"` without raising, so a string of that shape is **not** rejected by the existing `except ValueError` | **Pre-existing, not introduced by this batch** — `_parse_float` itself (and its call sites for `apw_course_text`/`apw_alt_text`) predates this diff; this batch only adds `_parse_held_speed`'s `"MAX"` special case on top of the same unchanged `_parse_float`. Traced the one new consumer anyway: `nearest_speed_step`'s `value > AI_PILOT_SPEED_STEPS_KMH[-1]` is `False` for `NaN` (falls through), and `min(AI_PILOT_SPEED_STEPS_KMH, key=lambda step: abs(step - value))` with a `NaN` key never raises — Python's `min` keeps the first candidate whenever every comparison is `False`, so the result is deterministic (the lowest step), not a crash. No `int()`/division/index-out-of-range on this path. Confirmed: this is a **silent wrong-step** outcome under a hostile aircraft-layer impersonator, not a crash, and it is bounded by the existing poll-cycle-wide `except Exception` in `body.py` regardless. Same category as the fixed `decide_carried_value_speech` finding, but no crash, so not a Required Fix; noted for the record rather than blocking. | Not filed, intentionally — pre-existing pattern shared by every other `_parse_float` call site on this mirror (`apw_course_text`, `apw_alt_text`), not something this batch introduced or made newly reachable; filing one ID for a pre-existing, non-crashing, already-poll-isolated behaviour this batch didn't touch would scope-creep this review past its own diff. If a future batch adds a crash-capable consumer of `_parse_float`'s output, raise it there. |
| `body-layer/src/belief/crew_console.py` speed-step action | `assert stepped is not None` replaced with `if stepped is None: return {"ok": False, "reason": "NOT_READY"}` | This batch **removes** a crash (an `AssertionError` on a state-gap the gate didn't actually guarantee, per the 2026-11-28 sortie's "Action file error.") and replaces it with a graceful `NOT_READY`. Security-positive, not a regression. | None. |
| `body-layer/src/body.py` SAU-takeover retry (`sau_takeover_retry_until_sim`) | New bounded (`SAU_TAKEOVER_RETRY_WINDOW_S`, tuning-bounded `[5, 120]`) re-fire of `EffectorTrigger.CONTROLS_TO_PETROVICH` while `fd_mode == "m1"` | Keyed on an enum-valued dict (`runner.effector_state.runs`), not externally-indexable; guarded against re-firing once already running, cleared on window elapse or mode change, never arms outside `fd_mode == "m1"`. No unbounded growth, no new write vocabulary (same trigger the existing handover already fires). Falls under the standing "LAN peer sending valid commands is not a threat" scoping even if `fd_mode` could be spoofed by an impersonating aircraft-layer. | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`/`flight_profile.lua` (LV-2 break rework, floor protection, low-speed yaw authority law) | New `law_is_finite` guard, used at every new module-state-to-measured boundary (`pedal_ceiling_positive/negative`, `write_bias_pedals`); new division sites (`pedal_margin_frac`, `break_release`, `stopping_margin_m`) all guarded against a non-positive/zero denominator before dividing | Pure flight-law/physics code, no new wire boundary, no new external input — the law reads only already-validated `measured`/`fc_terrain`/`limits` state (the `terrain` relay's own bounds, `TERRAIN_RELAY_COORD_ABS_MAX`/point cap/non-finite rejection, predate this batch — `security-m3.md`, not touched by this diff). Every new non-finite/division-by-zero site this batch adds is explicitly guarded, matching the project's own standing non-finite-at-the-boundary rule cited in the diff's own comments. | None. |
| `aircraft-layer/dcs-export/Export.probe-pedal-stops.lua` (new) | Testing-aid probe: fixed log path (`Logs\aircraft_layer_probe_pedal_stops.log`), `pcall(io.open, ...)`, `os.date` for a log timestamp, no network/dynamic-code calls | Same shape as every other `Export.probe-*.lua` in this tree (manual deploy over `Export.lua`, restore afterward, Petrovich does not run while deployed) — a local testing aid, not pipeline code. | None. |
| `net.dostring_in` / `eval`/`exec`/`loadstring`/`dofile` sweep (`/security-grep`) | Full-tree scan | Every hit is pre-existing: the sandboxed `lupa` rule interpreter (`body-layer/src/rules/sandbox.py`, `BL-17`-reviewed) and the probe-hook `net.dostring_in` bridges (all outside this batch's diff, all fixed-string/literal payloads per their own docstrings). None in the touched files. | None. |
| `aircraft-layer/src/api/server.py` unbounded `Content-Length`/`rfile.read` | Full-tree scan hit | **Pre-existing, not touched by this batch's diff** (`git diff aa9dc4e0..c7f3d2ef -- aircraft-layer/src/api/server.py` is empty) — already on record (`aircraft-layer/research/2026-09-26-security-review.md` Finding 3, RECOMMENDED, not blocking). Not this batch's finding. | None (not reopened). |

### Passed to Reviewer

- `break_max_bank_deg` 60→30, `break_collective_drop_frac`, `break_drop_speed_*_kmh` and the
  other LV-2/floor-protection calibration constants are behaviour/calibration questions (what
  the aircraft should do in a break/near the floor), not security — no verdict given here.
- The SAU/SPUU effector-sequence rewires (`p_sau_b_channel_off`/`p_spuu_power` replacing the
  earlier misidentified `p_sau_b_channel_on` mapping) are a correctness fix (which real cockpit
  device is being toggled), not a security question.

### Verdict

**APPROVED**

No findings require a fix before DoD. One finding (non-finite string parsing in
`ai_pilot_wheel._parse_float`, pre-existing and not crash-capable on this batch's own new call
site) is recorded above as "not filed, intentionally," per the closing-step rule, with the
reason stated inline rather than minting an ID for a pre-existing pattern this batch did not
make newly reachable.
