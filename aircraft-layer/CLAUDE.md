# aircraft-layer/CLAUDE.md

Subproject instructions for the Aircraft Layer. Augments root `CLAUDE.md` — read that first for overall Petrobrain architecture; this file adds stack/testing/structure specifics that apply only within `aircraft-layer/`.

See `WORKFLOW.md` in this directory for deploy/run steps (Export.lua deployment, collector invocation, firewall, LAN query). See `plans/aircraft-layer/plan.md` and `plans/aircraft-layer/implementation.md` for design rationale and stage-by-stage history.

## What this is

Live, LAN-reachable telemetry pipeline (read path: DCS → `Export.lua` → collector → LAN API) plus write-adjacent channels: a Petrovich AI-Wheel search trigger (`POST /command/petrovich_search` → collector → loopback UDP → `Export.lua`'s inbound listener, BL-6), spoken-audio playback (`POST /audio/play` → collector → `winsound`, playing directly on this box — BL-10 first slice, `plans/tts-voice-output/plan.md` — the first write path with no DCS-side listener at all; `POST /audio/stop` is its interrupt-only sibling, `plans/inbound-speech/plan.md` Stage 3 follow-up — no body, forwards straight to `AudioPlaybackSender.interrupt`, clears the queue and stops in-flight playback without enqueueing anything new), and a mission-start signal (a DCS Hook script's `onSimulationStart` → collector loopback UDP → `GET /mission_start/latest`, `plans/bl15-mission-start/plan.md`, BL-15 Stage 1) — one event per mission (re)start, not per poll, carrying a sequence counter and a best-effort theatre string so body-layer can detect a genuine restart, plus (`[[BL-B118]]`) a best-effort mission QNH and `atmosphere_type` so body-layer can sync the operator altimeter (the F10 radio-menu command channel that was once the first channel running the opposite direction was removed by `plans/default-crew-pipeline/plan.md`, BL-B96 — voice commands are the only player-command surface now). **BL-15 Stage 2** (`plans/bl15-mission-start/plan-stage2.md`, Stage 4) adds the mission file itself to this channel: the Hook's best-effort `mission_path`/`temp_mission_path` let the collector read and cache the temp copy DCS actually flies from, compute a reuse key from the original file's zip entries (U1 REVISED — content from the temp copy, key from the original, falling back to the temp copy's own entries when the original is unreadable), and serve those cached bytes read-only from `GET /mission_start/miz?key=<key>` (`400`/`404`/`409` on a missing/absent/stale key) — the one endpoint on this API that answers `application/zip` rather than JSON. Kinematic state, world objects, and Petrovich's indication text remain read-only; every write path carries only a small, fixed vocabulary (a search mode or a base64 WAV blob) — no aircraft state, no free-form commands, no code, no general-purpose remote-exec surface. **One deliberate exception, user direction 2026-10-21 (`BL-B66`, `plans/9k113-effectors/plan.md`):** the `cockpit_switch` op writes *any* clickable cockpit control (`performClickableAction(device, cmd, value)`, shape-validated only) — *"Allow any cockpit switch. That gives us much more freedom later and even now with experimenting. This is LAN only and switch behaviour is limited to DCS."* It is a cockpit-control write, not code execution; the command socket stays loopback-only. Switches, contacts, and aircraft commanding remain out of scope, deferred to follow-on milestones (`plans/aircraft-layer/plan.md` "Follow-on Milestones").

This is a **live-process/networked service, not an offline batch pipeline** — different testing shape from `world-model/`: no fixture-replayable DCS state, correctness of the live path is validated by hand against a running mission and the cockpit, not by unit tests alone.

## Tech stack

- Python 3.11+, fully type-hinted, `mypy --strict` (`pyproject.toml`). No dependencies — stdlib only (`http.server`, `socket`, `json`, `argparse`), consistent with `world-model/`'s dependency policy.
- Formatter/linter: `ruff format` / `ruff check`.
- Test runner: `pytest`.
- **Wire protocol: newline-delimited JSON, no library on the Lua side.** `Export.lua` hand-rolls its own minimal JSON encoder (LuaSocket has no JSON codec) and pushes one line per sample over a loopback TCP socket to the collector. Collector→LAN hop is a stdlib `http.server` JSON polling API. No WebSocket/push transport — polling is sufficient for crew-cognition-rate consumption, not a flight-control loop (plan decision 4).
- **Export throttle lives in `Export.lua`, not the collector.** `LuaExportAfterNextFrame` fires every DCS frame regardless of the `LuaExportActivityNextEvent` return value (contrary to the DCS-documented mechanism — see `plans/aircraft-layer/implementation.md` stage 5 part 1); the actual 5 Hz gate is a `last_export_t` check at the top of `LuaExportAfterNextFrame` itself. Do not rely on `LuaExportActivityNextEvent`'s return value to throttle anything.
- **Every sample carries both `dcs_model_time_s` (DCS's own sim clock, stops/resets across pause/restart) and `received_wall_clock_s`** (collector's wall-clock at parse time) — required by the project's provenance/timestamp invariant. DCS's model clock keeps advancing while the mission is paused; Export.lua keeps exporting throughout pause too (confirmed live, see implementation.md).
- **No delta/since-query endpoint** — `GET /telemetry/since/<t>` was implemented then dropped post-stage-5: its receipt-time cursor returned every motionless sample as "new" during a live pause test, and the body/brain consumer can just poll `/latest` on its own schedule. Only `GET /telemetry/latest` exists. Don't reintroduce a ring buffer/delta endpoint without a concrete consumer need for gap-free history (episodic memory might eventually be that need — not yet).
- **`GET /world_objects/latest`** (`plans/pb1-perception-logger/plan.md` stage 3) is `LoGetWorldObjects`'s raw, global, unfiltered ground truth — no coalition filter, no detection/interpretation logic. It exists so body-layer's `HybridPerceptionSource` has candidate positions to associate a real detection against (`perception.association`); this layer does not do that filtering or association itself. Position is lat/lon/altitude (not DCS x/y/z, unlike `/telemetry/latest`) since that's what `LoGetWorldObjects` itself returns — DCS x/z conversion happens on the consumer side (world-model's `coordinates` module), not here. **Own-aircraft identity is flagged, not filtered here**: each object carries `is_ownship` (`bool | None` — `None` only when `LoGetPlayerPlaneId()` itself failed that poll, never coerced to `False`), set in `Export.lua` by comparing the object's `LoGetWorldObjects` key against `LoGetPlayerPlaneId()`. The player's own aircraft is still present in the snapshot; body-layer filters on the flag (`todo/todo.md` backlog item, replacing an earlier 50 m proximity heuristic that had a false-negative window during troop insertion/close formation).
- **`GET /petrovich_indication/latest`** (`plans/pb1-perception-logger/plan.md` stage 4) is `list_indication(HELPERAI_DEVICE_ID)`'s parsed classification text — the real, live-confirmed Petrovich detection-existence signal body-layer's `HybridPerceptionSource` gates on. `Export.lua` pushes the raw recursive `-----...-----\n<name>\n<value-if-any>\nchildren are {...}` dump verbatim (zero Lua-side tree parsing); `aircraft-layer/src/schema/petrovich_indication.py` flattens it into a `{leaf_name: text}` record (at minimum `middle_list_text`/`lower_list_text`/`lower_lower_list_text`) server-side. No numeric field exists anywhere in this feed — confirmed live across ~4000 samples; bearing/range are never derivable from Petrovich's own systems, only from `/world_objects/latest` via association.
- **`winsound` is Windows-only stdlib — the first Windows-only import this codebase has needed**
  (`collector/audio_sender.py`, BL-10 first slice, `plans/tts-voice-output/plan.md`). Guarded with
  a static `if sys.platform == "win32":`/`else:` split, not a runtime `try`/`except
  ImportError`: mypy specially recognizes `sys.platform` comparisons and skips type-checking the
  branch that's statically unreachable for the platform it runs on, so `mypy --strict` passes on
  the Mac dev machine with no `# type: ignore` needed — confirmed live; the `try`/`except
  ImportError` alternative does **not** get this treatment, since `winsound`'s typeshed stub
  exists on every platform but reports every member as "no attribute" outside
  `sys.platform == "win32"`, so referencing `winsound.PlaySound` inside a bare `try` still fails
  `--strict` on the Mac. On non-Windows, the fallback `_WinsoundPlayer` raises `RuntimeError` from
  both methods — caught and logged by the caller like any other playback failure, never crashing
  the process.
- **The `cockpit_switch` channel (`plans/9k113-effectors/plan.md`, BL-B66 Stage 1)** is the one write path with no fixed vocabulary — see the "What this is" section above for the invariant it departs from. `POST /command/cockpit_switch` (`{"device", "cmd", "value"}`) forwards to `Export.lua`'s `handle_cockpit_switch_command`, which writes via `GetDevice(device):performClickableAction(cmd, value)` after shape validation only. **Its own readback, `GET /cockpit_switch/latest` (`schema.cockpit_switch.CockpitSwitchState`), is removed** (`plans/effector-sequences/plan.md` Stage 4, "readback by need" option B, decided "remove") — replaced by two generic cockpit-arg read paths, neither of which is specific to the six switches that feed used to carry:
  - **Continuous**: `GET /watched_args/latest` (`schema.watched_args.WatchedArgsState`, wire key `"watch_id"`) serves a small, body-layer-declared set of args `Export.lua` polls at its own export tick and sends only on change; `POST /command/watch_args` (`{"watch_id", "args"}`) installs that set, replacing it whole.
  - **One-shot**: `POST /query/read_args` (`{"args"}`) is this layer's first **synchronous** write path — it blocks the HTTP worker thread while the collector's `ArgReadBroker` round-trips a `read_args` command through `Export.lua`'s `handle_read_args_command`, answered on the same frame it arrives (wire key `"read_id"`), and returns `{"t", "values"}` or `504` on timeout/`503` when unconfigured or at capacity (`collector.arg_read_broker.MAX_OUTSTANDING_READS`).

  `Export.lua`'s own `parse_arg_list` bounds both ops identically (≤ 64 args, each 0..4095, whole-op reject on any bad token) — the same bound `schema.watched_args.MAX_WATCHED_ARGS`/`MAX_WATCHED_ARG_NUMBER` state on the Python side, held equal by `tests/test_export_lua_constants_parity.py`. An old deployed `Export.lua`'s cockpit-switch line (wire key `"missl_pw"`) is dropped at DEBUG by the collector rather than parsed — that feed no longer exists on this side.
- **`flight_control` (`plans/flight-control/plan.md`, BL-16 mode 1) derives `LoSetCommand` writes locally from the desired state** — `Export.lua`'s own `Petrobrain/flight_control.lua` module reads its goal from `flight_desired`'s own `desired` table (by stamp, "mode 1 applies desired by stamp") and derives every write from a per-frame captured cockpit arg plus the always-on wobble; body-layer never computes or sends an axis value. **BL-16 Stage 3** (`plans/flight-desired-state/plan.md`) retires this module's own `flight_control` op and `POST /command/flight_control` entirely — the handover/goal channel moved to the one numbered `flight` op below; `GET /flight_control/latest` is now a diagnostics-only status line (measured telemetry, handover-diagnostics fields, the A9 bands, slip-ball) with no goal/take-seq fields of its own. `POST /command/flight_lease` (`{"epoch", "limits", "terrain"}`, unnumbered, sent every poll): `Export.lua` self-arms on a park edge while it is fresh, body-layer never states the mode. **M3 adds `terrain`** (`"<seq>|x,z,h;x,z,h;..."`, the relayed grid) — validated on its own (length, pattern, finite numbers); a bad `terrain` drops terrain only, never the lease or its `limits`, whose whole-message rejection stays a safety property of its own. **BL-16 lift-vector law** (`plans/flight-lift-vector/plan.md`, branch `feature/bl16-lift-vector-law`) is replacing the law itself, in stages, on top of this seam (**the law this paragraph describes from LV-1 on, "today's law", was removed at BL-B154 Stage 8, 2026-12-15**; what still holds of it is the frame: the profile file, the estimator and its velocity source, `law_hz` gating, the lease, the terrain relay and `F_eff`'s floor; the law is `flight_law_one.lua`, below) — `Petrobrain/flight_profile.lua` (new) holds every per-aircraft loop gain `flight_control.lua`'s law reads; an estimator (velocity/acceleration/Euler-rates/ground-speed/slip-ball from raw telemetry, running every frame in every mode) feeds the law from LV-1 on; the velocity source is `flight_profile.lua`'s own `velocity_source` field, `"vector"` (`LoGetVectorVelocity`) by default from LV-1 on — decided from the LV-0 sortie trace (`docs/acceptance/2026-11-23-sortie-feedback.md`, "Row (e) answered": same axes/signs as the position-slope source across every row flown, the only offsets being the position slope's own window lag in steep turns) — with `"position"` (least-squares slope of `LoGetSelfData().Position`) kept selectable. **LV-1** flies a desired-3D-acceleration law (cyclic tilts the lift vector, collective sets its length, pedals fly the slip ball always), gates `law_update` itself (not just the estimator's reads) to `flight_profile.lua`'s own `law_hz` — never the same frame as the estimator step — while the axis write stays every frame, and removes the 80 km/h takeover hand-back and every commanded-speed floor entirely (`min_ias_kmh` is gone from `limits`) — `MIN_IAS_KMH` is also gone from `flight_control_limits()` on the body-layer side. **M3** (`plans/flight-lift-vector/plan.md`, "M3 amendment") adds the terrain floor and look-ahead: `F_eff` (derived fresh each `law_update` step, never stored) is `min(limits.floor_agl_m, AGL goal)` for an AGL goal or `limits.floor_agl_m` outright for barometric — the one effective floor every command, the unpark seed and a break now share (`limits.floor_agl_m` raised 40 → 50; `profile.break_floor_agl_m` and the unpark seed's own floor clamp are both removed, not widened). A new Hook op on the LOS Hook's existing 7797 listener, `terrain_points` (`land.getHeight` only, fail-closed, its own `"\2"`-delimited sub-wire and `"terrain"` envelope key, mirroring `probe_points`), feeds a grid of 1 + 5×3 points ahead of the nose (body-layer's `belief.terrain_ahead`, composed every poll) into `Export.lua`'s own `fc_terrain` module state (outside `fc_law`, like the estimator) via the `flight_lease`'s new `terrain` relay field; `run_active_frame` re-projects it against the CURRENT position every step into `measured.terrain`. The look-ahead's own vertical-speed floor (`law_terrain_w_floor`, a new pure helper) raises or bounds `w_ref` (`max(w_shaper, w_floor)`, approached at the accel cap); while it binds, `h_ref` follows measured AGL; a terrain-driven climb eases down afterward (`terrain_ease_down_mps`, capped further by the VRS guard at low speed). The routine early climb with an AGL goal is not a look-ahead branch since the sortie 14 design pass (2026-12-01): it is `w_tf`, the ground's mean rise rate on the track over the next `terrain_follow_window_s` (4 s) of flight (`law_terrain_rise_rate`; only points within `terrain_follow_half_width_m` of the track, U49; rises only), added to `w_ref` while the shaper damps and `h_ref` integrates the AGL part; 0 in HOLD and for a barometric goal. `max_climb_vs_mps` is REMOVED entirely (not widened) — "no number limit, limit comes from available power" — replaced by a feedback-only power governor (`w_ref_lead_max_mps`, keyed off last frame's own shortfall/saturated `u_c`) that also lets the speed reference yield to a shortfall — since the sortie 12 design batch only under floor/terrain protection (U22 reversed for routine flight, below). **M3 revision R1** (2026-11-28, user, verbatim: *"slowing to 100 km/h is overkill. Instead slow down enough to get lift, but speed delta should typically not exceed 50 km/h"*) bounds how far: `v_floor = max(speed_goal_mps − speed_give_max_delta_kmh, speed_give_floor_kmh)` — at most ~50 km/h below the commanded speed (`speed_give_max_delta_kmh`, new, 50), never below the absolute 100 km/h floor (`speed_give_floor_kmh`, unchanged); a commanded speed at or below 100 gives no speed at all. **Sortie 12 design batch** (`plans/flight-lift-vector/plan.md`, "Sortie 12 design batch", 2026-11-30; `plans/flight-lift-vector/implementation-s12-design-batch.md`): routine flight (no floor/terrain/pedal binding; a break is routine) flies a vertical rate band — climb and sink at most 8 m/s (`routine_climb_rate_mps`/`routine_descent_rate_mps`), slower within ~36 m of the floor, a sink wall past 10 m/s and a collective floor at `u_c` −0.5 (25 % lever) — and shares the power between climb and acceleration (`law_power_balance`, out of power = collective on its stop or a shortfall lasting `power_limited_persist_s`); the stick trim integrates a clamped nose error and the nose comes up for a deceleration at `goal_jerk_nose_up_mps3`; a speed integral (`k_speed_i`) holds the commanded speed, which is **IAS above hover speed and ground speed near hover** (the λ blend, unchanged); the collective→pedal feed-forward has two slopes (0.35 below collective 0, 0.6 above); and an AGL goal flies level over a frozen ground datum while the AGL stays within 10 % (HOLD, `terrain_follow_deadband_frac`, 0 = off), with ground avoidance ignoring relief under 10 % of the floor clearance (U38). Every new behaviour has an off value in `flight_profile.lua`. **BL-B150 Stage 1** (`plans/flight-lift-vector/plan.md`, "BL-B150 — fast breaks", 2026-12-03; `implementation-bl-b150-s1.md`) replaces the collective→stick feed-forward and its drop rule, in all flight: a lever raise puts in forward stick by speed (`stick_counter_*` table), part staying in the trim `t_p` and part fading (`stick_lead`, added in `law_outputs`); the lever follows a raise through a short lag above 100 km/h (`collective_raise_smooth_s`; `u_c_lag` is the raise still owed, so lever positions are measured from `u_c + u_c_lag`, and the shortfall is taken before the lag); a lowering puts in no stick with the lever, its trim arriving late (`stick_trim_pending`), and never runs faster than 0.8 /s from 150 km/h outside rank 1. In the trace `u_c_rate` is how the lever moved, `u_c_rate_want` what was asked. **BL-B150 simple break** (`plans/flight-lift-vector/plan.md`, "BL-B150 — simple break", 2026-12-03; `implementation-bl-b150-simple-break.md`): a break is three ordinary goals set at once and flown by the ordinary law — heading, the height he has (`law_break_goal`: the height reference as an AGL, never under the floor in force) and 200 km/h if his goal is lower (`break_speed_goal_kmh`) — with two things of its own, 40° of bank (`break_max_bank_deg`) and a faster roll-in (`break_omega_heading`); `state.rate_override_deg_s ~= nil` is all that marks it. `apply_desired_changes_to_law` fills the two parts in on the frame it applies the break, writes them to `flight_desired` (`write_internal`) and takes those stamps as applied; the unpark carry does not. All three goals stand after the break (U62). Everything else a break had of its own (entry height budget and floor, released and lowered collective, one-way window, sink-driven bank ease, the height adopted at its end, limit `break_max_height_loss_m`) is removed; a shortage eases the bank through the ordinary `phi_scale`.
- **`flight_desired` (`plans/flight-desired-state/plan.md`, BL-16 Stage 3) owns the one desired flight state and the one numbered command channel** — `GET /flight_desired/latest` (wire key `"fd_mode"`) mirrors `Export.lua`'s own `Petrobrain/flight_desired.lua` module: the desired heading/turn, altitude+reference and speed, the mode authority (`fd_mode`: off/taking/m1/m2), and the channel's own acceptance epoch/floor/ack ring (`fd_epoch`/`fd_last_seq`/`fd_acks`). `POST /command/flight` (`{"epoch", "seq", "until", "kind": "set"|"take"|"release"|"align"|"align_for_launch"|"recover"|"translate"|"hover_hold"|"hover_step", ...fields}`) replaces `flight_control`'s own op: `set`/`take`/`release` are live (mode 1 flies `set` by stamp; `take`/`release` dispatch into `flight_control.lua`'s own `request_take`/`request_release`), the six mode-2-only kinds are refused `wrong_mode` until Stage 4 wires them up. Whether `Export.lua` actually applied a request rides the next poll's own `fd_acks`, never the `POST`'s own response.

- **BL-B154, the one law** (`plans/flight-law-one-law/plan.md`). **Since Stage 8 (plan 1.28, 2026-12-15) it is
  the only law**: `Petrobrain/flight_law_one.lua` flies every take, at any speed; `flight_control.lua` is its frame
  (take, hand-back, park, lease, goals, the measured state and estimator, the terrain relay, the output stage) and
  calls `flight_law_one.init_at_take`/`update`/`outputs` directly. There is no flag file, no `law_call`, no
  `fc_law_kind` and no `min_take_ias_kmh`: a take with no law to fly (the module missing a function, or the profile
  without its `one_law` block) is refused by `check_unpark_preconditions` before any control is captured, with
  `fc_refuse_cause` `"no_law"`. The trace still says `law=one` while he flies (`nil` with none; older logs also
  `rules`). Today's law (`law_init_at_take`, `law_update`, `law_outputs` and their 26 helpers), the collective-step
  calibration aid, the profile's 88 values only it read and the `slow` switch are gone; every "today's law keeps
  ..." below is history. The bench gate for the removal is `tests/test_flight_control_one_law_gate.py` (the one
  law's writes through the frame loop, bit for bit since before the first deletion). Until Stage 8 the one law was
  built beside today's law behind that seam (the flag file `Scripts\aircraft_layer_one_law.flag`, a take at or
  above `min_take_ias_kmh`). **Stage 0** adds
  `Petrobrain/flight_signals.lua` (the estimator's added signals: angular and lift-row acceleration, filtered and
  lag-shifted control positions, load, angle of attack, boxed rotor and engine RPM, the rotor RPM's rate; finite or
  missing, never a stand-in), `Petrobrain/flight_step_aid.lua` (a testing aid: +-0.05 written steps on all four
  controls, one-shot flag `Scripts\aircraft_layer_written_step.flag`), the trace fields after `u_c_rate_want=`, and
  `tools/replay_one_law.py` (offline: timing, written-step delay and effect beside the matrix, movements by size).
  **Stage 1** adds the law itself, `Petrobrain/flight_law_one.lua` (constants in `flight_profile.lua`'s `one_law`
  block; it also reads today's existing gains where the plan says "existing"). It reads the estimator's signals from
  `measured.sig` and the new `*_valid` flags `read_measured` carries (a `false` is a missing signal); a missing signal
  makes its control output NaN, so the existing output hold keeps the last write and hands back if it lasts. Its
  hand-back (`handback_nose`/`_bank`/`_vrs`/`_yaw`) goes through `release_take`, and `flight_desired.lua`'s
  `derive_cause` passes those reasons through so body-layer speaks "You have controls!". While it flies, its own
  `ol_*` fields close the trace's law part. Bench: `tests/one_law_toy.lua` (toy plant, sanity only) and
  `tests/test_flight_law_one_lua.py`; `tools/replay_one_law.py --law` steps it one step ahead over a trace (luajit).
  **Amendment 4** (plan 1.14): every reference waits by slowing its own clock and never takes the aircraft's value or
  rate; the bank steers the nose heading plus the sideslip (`read_measured`'s `sideslip_deg`/`sideslip_valid`, from
  `LoGetAngleOfSideSlip`) less the sideslip at rest, while the in-band flag and readback stay on the nose; the
  references are in the trace (`ol_ref_*`, `ol_psi_s`, `ol_wait*`, `ol_beta_rest`). `debug_api.lua`'s `debug_profile`
  takes `one_law__NAME` for a short bounded list (`ONE_LAW_KEYS`), set in flight with `flight_test.py law KEY VALUE`.
  **Amendment 5** (plan 1.15): the pedals carry the turn's pedal (`turn_pedal`, from the bank 0.5 s ahead), the bank
  leads the roll-out (`bank_lead`), the sideslip at rest is learnt only with the nose at rest, and the one law reads its
  own `one_law.speed_accel_cap_mps2` (U80) while today's law keeps the shared one; trace `ol_turn_ped`, `ol_phi_lead`.
  The toy has two more options, off by default: a nose the pedals move (`yaw`, `T.YAW_FIT`) and lift that falls with
  the rotor RPM (`rpm_lift`). `tools/replay_one_law.py` prints, per height change, the lift row's delivery and, per
  speed change, the lowest nose.
  **Amendment 6** (plan 1.16): the one law has no fixed collective floor (its lower bound is the travel stop and the
  pace; today's law keeps `routine_collective_min`, U71), the height plan's clock waits on the height
  (`one_law.lead_height_m`), and the lift row asks for the lift the vertical speed is about to take
  (`lift_per_vs`, `lift_per_vs_scale`, `lift_ahead_s`; 1.21 x the wanted acceleration at 200 km/h); trace
  `ol_gap_h`, `ol_lift_ahead`; in-flight keys `lead_height_m`, `lift_per_vs_scale` (0 is off), `lift_ahead_s`. The toy
  loses 0.5 m/s² of upward acceleration per m/s of vertical speed by default (`lift_per_vs`). The replay tool adds,
  per height change, the lift cell and the lift lost per m/s as the aircraft gave them, the collective's lowest and
  fastest, the largest vertical speed, inside 2 m for good, the lowest height clock and, where it slowed, the time
  of the plan drawn for the rate held (`height_plan_row`).
  **Amendment 7** (plan 1.17) and the main-loop addition of 2026-12-06: the sideslip at rest has no bound of its
  own (the input's `beta_max_deg` 20°), the wanted nose counts from the nose of the acceleration's own moment
  (`nose_then`, `one_law.accel_age_s`, shift at most `nose_rate_max_deg_s` x the age), the speed correction reads
  the plan `speed_trail_s` x its acceleration behind (`speed_trail`), and the lift lost per m/s of vertical speed is
  a bounded line in IAS (`lift_per_vs`: `lift_per_vs_rotor` + `lift_per_vs_wing_per_kmh` x km/h, within
  `lift_per_vs_min`..`lift_per_vs_max`, fitted to cards 2 to 4) instead of a table; trace `ol_spd_trail`; in-flight
  keys `accel_age_s`, `speed_trail_s` (0 is the law of 1.16). The replay tool adds, per speed change, the early nod
  (`early_nod`: how far the nose comes back from its first turning point in the first 12 s).
  **Amendment 8** (plan 1.18): the sideslip at rest is a function of speed plus a learnt trim (`beta_rest_fn`:
  `beta_rest_a` / V² + `beta_rest_b`, V the IAS taken inside `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`, so +7.08
  to −1.80°; held at its last value while the speed is missing); the trim follows the sideslip less the function
  through the same rest gate with the same 5 s. A take at rest (`beta_at_rest`) measures; a take with the ball out
  starts the trim at 0, so the heading plan flies the nose back onto the take's heading (U87). Trace `ol_beta_trim`
  (`ol_beta_rest` is the sum); no new in-flight key. The toy's pedal-moved nose takes `rest_of` (a sideslip at rest
  that follows its speed) and `beta0` (the ball out at the take), both off by default. The replay tool adds the
  nose against the heading reference per speed change and per roll-out, and the trim per hold.
  **Amendment 9** (plan 1.19, Stage 4, ground): the relayed grid (`measured.terrain`, unchanged) is turned onto the
  direction of flight by the measured sideslip; one ground line (`ground_line`: the lowest ground height from which
  a climb at `ground_rise_share` x 8 m/s passes over every track point `terrain_lead_s` early); with an AGL goal and
  a line the height plan flies sea-level height toward the line plus the set height, the line's rate read
  `ground_rate_ahead_s` ahead (a fall 1 s at most), and the 10 % rule is hold (frozen `ground_ref_asl`) or follow on
  the line; the floor's need takes the larger of the present sink and the floor line ahead (`need_ahead`, each
  point `ground_need_lag_s` x the engine factor early); the speed goal flown comes down for ground steeper than the
  climb (`speed_allowed`), never under `one_law.speed_give_floor_kmh` 100 (U90, U91, answered again 2026-12-07; today's law keeps its 100 and
  its 50 km/h delta); a height plan whose rate points away from its goal does not wait. All behind
  `one_law.ground_ahead` (1; 0 is the law as built, digest-pinned). Trace `ol_ground`, `ol_gline`, `ol_gdatum`,
  `ol_grate`, `ol_tf`, `ol_need_now`, `ol_need_ahead`, `ol_v_allow`, `ol_gpts`; in-flight keys `ground_ahead`,
  `ground_rise_share`, `ground_rate_ahead_s`, `ground_need_lag_s`. The toy takes `ground(x, z)` with a grid relayed
  as `run_active_frame` builds it, `eng`, and `lend` (a speed that lends height when it slows), all off by
  default. `tools/replay_one_law.py --ground` replays a recorded leg through the ground functions.
  **Amendment 10** (plan 1.20, U95 to U97 answered; D10-6, stale cockpit readings, parked by U94): two switches.
  `one_law.ground_perf` (1; 0 is the law of 1.19): with an AGL goal and a ground line the height plan's climb
  bound is the climb the ground needs (`ground_climb`: the steepest rise to a track point, each `terrain_lead_s`
  early), at least `routine_climb_rate_mps`, capped only by `climb_sane_max_mps` 25, a sane-values ceiling and not
  a performance limit (U95); while D9-6 holds the speed goal flown under the commanded one and the speed flown,
  the speed plan slows at `slow_pace` (speed over the goal flown / `ground_slow_time_s`, 0.8 to
  `perf_slow_accel_mps2` 1.5 m/s²) and that deceleration is not shared away (D10-3); both return to their routine
  ends as the ground's need falls, with nothing stored (U97). `one_law.slip_pedals` (1; 0 is the yaw before
  amendment 10): `rho_d_table` 0.45 at 150 to 250 km/h (`rho_d_table_ball` keeps the old one), the pedals close on
  the sideslip off rest in degrees (`k_slip_pedal`, `k_slip_pedal_p`; the ball only when the sideslip is missing
  or both are 0), and the trim learns only in level flight with the collective still (`beta_rest_vs_mps`,
  `beta_rest_c_still`). Both 0 is the law of 1.19, digest-pinned. Trace `ol_perf_h`, `ol_climb_top`,
  `ol_perf_v`, `ol_slow_pace`, `ol_slip_p`; in-flight keys `ground_perf`, `perf_slow_accel_mps2`,
  `ground_slow_time_s`, `slip_pedals`, `k_slip_pedal`, `k_slip_pedal_p`. The toy takes `ball_c` (the ball
  centring at a sideslip that moves with the collective) and `T.CARD8B_ROW10` (card 8b's recorded ground); the
  replay tool prints the performance ends' use.
  **Amendment 10a** (plan 1.20 (8), D10-8): with `slip_pedals` on, the trim learns from the ball's offset in degrees
  (`ball_per_deg`: `ball_per_deg_k` x V², the ball centring at `sideslip − (ball − ball_centre) / g`), at most
  `beta_rest_rate_deg_s`, only while the ball's reading changed within `beta_rest_ball_live_s` (state `ball_seen`,
  `ball_age`), through the same level-flight gate; `ball_per_deg_k` 0 is amendment 10's learner, digest-pinned.
  Trace `ol_ball_deg`; no new in-flight key; export `2026-12-07d`.
  **Card 9 fix** (2026-12-07, `plans/flight-law-one-law/debug-card9-climb-slows.md`): D9-6's set-height line asks
  for the set height less 10 % over the ground ahead, but never more than the height he has over the ground under
  him, so a goal above him is not ground (before, "altitude 900" from 300 m over the sea slowed him to 100 km/h);
  the floor's line is unchanged. In-flight key `routine_climb_rate_mps` (`flight_test.py law routine_climb_rate_mps
  12`; 4 to 15 m/s): it sets the profile's top-level value, which the height plan's climb, the ground line, the
  floor's line, D9-6 and D10-1's routine end all read (and today's law). Export `2026-12-07e`.
  **Amendment 11** (plan 1.21, D11-1): while a take is active (either law), no `flight_lease` for
  `limits.link_lost_handback_s` (5 s, 2 to 30; body-layer does not send it, so the Lua default stands) hands back
  through `release_take`, reason `link_lost`; a take with no lease ever seen counts as lost; model time (it runs on in a pause, as does the lease channel, so a pause does not hand back). The
  reason is on the status line only: `derive_cause` reads it as `release`, so nothing is spoken when the link
  returns. The Lua test harness sends a bare lease before every active frame (`harness_link_up`). Export
  `2026-12-08a`.
  **Amendment 12a** (plan 1.22 (8) to (13), D12-8 to D12-12; D12-1 to D12-7, the pedal and rotor protections,
  are parked): full climbs are flown at one best-climb speed, `one_law.best_climb_kmh` 135, which replaces
  `one_law.speed_give_floor_kmh` (today's law keeps its own top-level 100). D9-6 slows no goal under it (D12-9);
  with `one_law.speed_lift` a goal under it is lifted toward it while the ground asks more than the routine climb
  at the *commanded* speed (`speed_lift`: full at `lift_span_mps` 2 m/s over, D12-10; the ask is
  `ground_climb` over the track from the ground under him for an AGL goal and over every point from the floor
  line); with `one_law.climb_by_speed` D10-1's climb bound opens with speed, the routine end at
  `min_take_ias_kmh` to the full end at `best_climb_kmh` (`climb_open`, D12-11). Both switches 0 with
  `best_climb_kmh` 100 is the law of 1.21, digest-pinned. Trace `ol_lift_w`, `ol_lift`, `ol_open`; in-flight keys
  `speed_lift`, `climb_by_speed`, `best_climb_kmh` (120 to 150), `lift_span_mps` (0.5 to 4). The replay tool prints
  the three and, per climb over 3 m/s, the seconds with the collective near its top under 125 km/h and the
  pedal's largest deflection. Export `2026-12-08b`.
  **Amendment 13** (plan 1.23 (3), D13-1 to D13-3, Stage 6, 250 to 280 km/h): one function holds the speed goal's
  bound, `speed_goal_bounded` (the stored goal inside `min_take_ias_kmh` to `limits.max_ias_kmh`; nil for a
  non-finite goal or bound), read by `step_references` every step (no goal: the speed plan's present value is
  flown), `init_at_take` (a take at 290 km/h stores 280 km/h; the speed plan still starts at the speed flown) and
  `in_band_speed` (no goal: the flag keeps its value). Trace `ol_goal_spd` (the speed goal flown, m/s); no new
  in-flight key. The replay tool prints its range beside the highest speed flown. The toy's `run_case` takes
  `plant_opts.seed`. Body-layer says *"Speed two eight zero."* once on a take more than
  `TAKE_OVER_CAP_SAID_KMH` above the bound (D13-3). Export `2026-12-11a`.
  **Amendment 14** (plan 1.25, D14-1 to D14-12, Stage 7, slow flight and hover): today's law's slow-flight content
  in the one law, each piece blended by the estimator's lambda (`measured.lambda`, 25 to 80 km/h of forward ground
  speed; missing reads 1, the forward content), behind `one_law.slow` (1; 0 is the law of 1.23, digest-pinned).
  The speed goal's lower bound is 0 km/h (`min_take_ias_kmh` is the take seam's alone, 100 until card 12 part B;
  the climb's open end has its own foot, `climb_open_lo_kmh` 100); "speed" is `v_m` (IAS blended toward the
  forward ground speed) with the speed plan's cap blended toward today's 1.4 m/s²; the sideways ask blends toward
  the drift hold (bounded by `drift_bank_max_deg`); the heading plan's bounds blend toward the hover turn (8 °/s,
  slower to the right as right pedal runs short, `hover_yaw_accel_deg_s2`, `hover_yaw_jerk_deg_s3`); the
  sideslip's offset weighs lambda and its trim learns at lambda 1 only; the pedals blend toward today's hover yaw
  loop (`k_yaw_rate_i`; a missing yaw rate holds the pedal axis); a take at lambda 0 holds the heading. The pedal
  line (`k_ped`, faded out to `ped_fade_to_kmh`) bounds the collective's raise by right pedal left and may lower it
  only inside the height band and while the sink the collective is heading for is under the sink bound by speed
  (`ped_sink_fade_mps`). The speed-up for control (`yaw_out_s`, `yaw_out_heading_deg`): pedal short under 60 km/h
  with the nose getting away, the height under its band and sinking, or the floor binding with the line shut,
  makes the stored speed goal 60 km/h once, sets `pedal_binding`, and flies it at `yaw_up_accel_mps2` unscheduled
  and unshared; `flight_control.lua` writes the 60 km/h to `flight_desired` in the same frame, and body-layer says
  *"Unable to maintain hover. Speed 6 0."* (*"Unable. Speed 6 0."* above 25 km/h of ground speed), reading the law
  kind from `fc_law_kind`, which the schema now carries. Trace `ol_lam`, `ol_vm`, `ol_ped_left`, `ol_line_ped`,
  `ol_yaw_star`, `ol_yaw_out`, `ol_drift`; in-flight keys `min_take_ias_kmh` (0 or 100), `k_ped`, `ped_fade_to_kmh`,
  `yaw_out_s`, `yaw_out_heading_deg`, `yaw_up_accel_mps2`, `hover_yaw_accel_deg_s2`, the testing aid
  `ped_stop_test` (the right stop read nearer, 0 to 0.15, reset by a take) and today's top-level `k_yaw_rate_i`,
  `k_drift_hold`. The toy takes `slow` (a ground velocity apart from the nose, wind, a tail that loses its effect
  under 60 km/h, a pedal stop, the collective's torque) and hands lambda and the ground speeds in every case. The
  replay tool prints the slow-flight fields. Export `2026-12-11b`.
  **Amendment 15** (plan 1.26, D15-1 to D15-7, card 12's fix): the learnt right pedal stop is empty until the
  pedal has once been pinned, so the seam hands the profile's seed (`pedal_ceiling_seed_positive`, 0.678) and the
  one law reads the stop through `pedal_stop` (learnt, else seed, else nil); a stop still unknown is no pedal
  content (no line, no trigger), never "pedal on its stop". The speed-up for control has a fourth clause, the
  sink past its bound by speed, and fires after `yaw_out_fast_s` (0.2 s) on the height, sink or floor clause
  (`yaw_out_s` stays for the nose alone); while the floor's or the ground's need binds the pedal line closes at
  `ped_margin_floor` (0.0, U107: the pedal's last 0.05, never past the stop) instead of 0.05. A speed-up keeps its
  forward share while the pedal line is the collective's limit, whoever asked; the speed and heading plans do not
  wait while their own rate points away from their goal (D9-7's release, `slow` on). One sideslip at rest for the
  steered heading, the pedals, the drift hold and the take: lambda x the learnt one (`beta_rest_used`, behind
  `slip_rest_blend` 1, U108; 0 is amendment 14), the drift hold asking for the drift that sideslip gives. Trace
  `ol_beta_use`; in-flight keys `yaw_out_fast_s` (0 to 1), `ped_margin_floor` (0 to 0.05), `slip_rest_blend` (0 or
  1). The toy takes `slow.learnt = false` (no learnt stop handed); the replay tool prints `ol_beta_use` beside
  `ol_beta_rest`. Export `2026-12-11c`.
  **Stage 8** (plan 1.28, the removal; above): the speed goal's lower bound is 0 km/h and the climb's open end's
  foot `climb_open_lo_kmh` with no switch; the debug API refuses `one_law__min_take_ias_kmh` as an unknown key;
  `max_accel_mps2`, `rotor_rpm_floor_pct` and `vrs_tight_ias_kmh` leave the lease's `limits` (U116); the status line
  loses `fc_law_kind`, `fc_terrain_w_floor` and `fc_speed_giving`, the trace the 55 fields only today's law
  filled; the replay tool replays every step with a readable speed; `flight_test.py` takes the speed from `m_ias`.
  The stage switches inside the one law stay (U117, `[[BL-B162]]`). Export `2026-12-15`.

## Commands

```sh
ruff format aircraft-layer/src aircraft-layer/tests   # format
ruff check aircraft-layer/src aircraft-layer/tests    # lint
cd aircraft-layer && .venv/bin/mypy src                 # type check (strict) -- CWD-only config discovery, see below
pytest aircraft-layer/tests -q                           # test
for f in aircraft-layer/dcs-export/*.lua; do luac5.1 -p "$f" || echo "FAIL $f"; done   # Lua syntax
```

**`mypy` must run from inside the subproject.** Its config discovery is CWD-only, so
`mypy aircraft-layer/src` from the repo root silently drops `strict` and the CWD-relative `mypy_path`
(root `CLAUDE.md`, "Subprojects"). Measured on world-model, 2026-10-09: the root form reports a
phantom `scipy-stubs` import error on a tree that `cd world-model && .venv/bin/mypy src` calls
clean. All five subprojects carried the broken form until then; `brain-layer/CLAUDE.md` did not,
which is the shape to match.

Run a single test: `pytest aircraft-layer/tests/test_file.py::test_name -q`.

**In `Export.lua`, a function that uses a `local` must be defined *below* that local's
declaration.** Lua has no hoisting: a name referenced before its `local` appears compiles as a
**global** lookup, which is `nil` at call time. `push_ptt_state` was written above `safe_call` and
therefore called `nil` on every frame — the trigger published nothing at all, and from the capture
process's side that is indistinguishable from a talk control nobody pressed (2026-09-23). **The
syntax is valid, so `luac5.1 -p` passes it**; this is precisely the failure that check cannot see.
`luacheck` would catch it as an undefined-global access, and is not currently installed.

**But it IS mechanically detectable without `luacheck`, found and verified independently
2026-10-06**: the bug has an exact bytecode signature, because a name referenced before its `local`
compiles to a `GETGLOBAL`.

```sh
luac5.1 -l -p <file> | grep -oE 'GETGLOBAL.*; [A-Za-z_]+' | awk '{print $NF}' | sort -u
```

That lists every global the chunk reads. **A name in that list that is one of the script's own
helpers is the bug.** A clean result is exclusively Lua stdlib (`pcall`, `string`, `table`,
`ipairs`, `type`, `tostring`, `math`) plus genuine DCS APIs — `log`, `net`, `require` in Hook state;
`coalition`, `coord`, `Unit`, `StaticObject`, `Object`, `world`, `timer` in the scripting state.
A mechanical ruling-out rather than an eyeball, for one command.

**Two caveats, the first of which matters more than the technique:**

- **`luac -p` on the outer file proves nothing about the half that actually runs.** A
  `dostring_in`-bridged chunk lives inside a string literal, and `luac` does not look inside
  strings — so that half has been going unchecked entirely. Extract the literal to its own file and
  check it separately (in `petrobrain-unit-id-join-probe-hook.lua` the bridged `PROBE_CODE` is
  lines 197-398, between `[==[` and `]==]`).
- A global that *should* be read (a real DCS API) and one that should not (your own helper) look
  identical to the tool. The check is only as good as knowing which names belong.

**Lua syntax check (`luac5.1 -p`)** parses without executing — it catches syntax errors in `Export.lua`, the Hook scripts, and probes before a DCS launch, and nothing more (`DCS`/`net`/`log`/`Lo*` exist only inside DCS, so behaviour still needs a live run). Must be **Lua 5.1** specifically, the version DCS embeds; a newer `luac` accepts syntax DCS rejects. Install: `sudo apt install lua5.1` (WSL/Debian).

## Testing

- `tests/test_schema.py`, `tests/test_cache.py` — fixture-based unit tests, no live DCS needed (schema parsing/validation, cache bookkeeping).
- `tests/test_api.py` — spins up a real `TelemetryAPIServer` on an OS-assigned port in a background thread, queries it with stdlib `urllib.request`.
- `tests/test_audio_sender.py` — `AudioPlaybackSender`'s queue/preempt logic (BL-10 first slice, `plans/tts-voice-output/plan.md`) against a fake `WavPlayer` double, never the real `winsound` call: FIFO ordering, urgent-preemption (queued routine lines dropped, in-flight playback interrupted via `stop()`), a failing `play()` call not killing the worker loop, temp-file write/cleanup, plus (`plans/inbound-speech/plan.md` Stage 3 follow-up) `interrupt()` directly: queued lines dropped and in-flight playback stopped with nothing new enqueued, and a clean no-op when nothing is playing/queued.
- `tests/test_audio_play_api.py` — `POST /audio/play` against a real `TelemetryAPIServer` with a recording `AudioPlaybackSender` double (valid push + urgent-flag threading, missing/invalid/empty `audio_b64`, invalid base64, non-bool `urgent`, non-JSON body, unconfigured `audio_sender` → 503).
- `tests/test_audio_stop_api.py` (`plans/inbound-speech/plan.md` Stage 3 follow-up) — `POST /audio/stop` against a real `TelemetryAPIServer` with a recording `AudioPlaybackSender` double: forwards to `interrupt()`, no request body read; unconfigured `audio_sender` → 503. Simpler than `test_audio_play_api.py` since this endpoint takes no body.
- `Export.lua` and the live Export.lua↔collector↔API path have **no automated test** — correctness there depends on a real DCS process and socket peer, validated manually against a running mission (procedure in `WORKFLOW.md`) and cross-checked against cockpit instrument readings. Mirrors `world-model/`'s `WM-M4`/`WM-M5` pattern of real-fixture-only validation for anything requiring a live DCS instance.
- **Always include a paused-state check alongside any moving-aircraft check** when testing a new DCS-interfacing feature live — the export-rate bug (stage 5 part 1) and the dropped delta-query endpoint (post-stage-5) were both real bugs invisible to in-flight-only testing and caught only by pausing the mission mid-test.

## Structure

- `dcs-export/Export.lua` — canonical, version-controlled Windows Export.lua script. Deployed by copying to `Saved Games\DCS\Scripts\Export.lua` on the Windows box; never edit the deployed copy in place. A synced copy lives at `win-mac-sync/to-windows/aircraft-layer/Export.lua` for machines using that sync folder instead of a direct repo checkout.
- `src/schema/` — the telemetry wire format and typed record (`TelemetrySample`), including parsing/validation. Single source of truth for field names/units. `world_objects.py` is the `LoGetWorldObjects` sibling schema (`WorldObjectSample`/`WorldObjectsSnapshot`); `petrovich_indication.py` is the `list_indication(HELPERAI_DEVICE_ID)` sibling (`PetrovichIndicationSample`, plus its own from-scratch recursive-descent tree parser, `parse_indication_text`). Re-exported from `schema/__init__.py`.
- `src/collector/` — loopback TCP listener receiving the Export.lua feed (`server.py`), most-recent-sample caches (`cache.py`: `TelemetryCache`/`WorldObjectsCache`/`PetrovichIndicationCache`/`PetrovichWheelCache`/`AiPilotWheelCache`/`FlightControlCache`), `command_sender.py` (collector-to-Hook/Export.lua UDP sender), process entrypoint wiring every server/sender/receiver together (`__main__.py`).
- `src/api/` — the LAN-facing API: `GET /telemetry/latest`, `GET /world_objects/latest`, `GET /petrovich_indication/latest`, `GET /petrovich_wheel/latest`, `POST /command/petrovich_search` (BL-6, forwards to `collector.command_sender.CommandSender`), `POST /audio/play` (BL-10 first slice, `plans/tts-voice-output/plan.md` — forwards to `collector.audio_sender.AudioPlaybackSender.play_audio`, `{"audio_b64", "urgent"}`, `503` when unconfigured, never propagates a `500` since `play_audio` never raises), `POST /audio/stop` (`plans/inbound-speech/plan.md` Stage 3 follow-up — no request body, forwards to `AudioPlaybackSender.interrupt`, same `503`-when-unconfigured/never-`500` posture as `/audio/play`), `GET /watched_args/latest` + `POST /command/watch_args` (`plans/effector-sequences/plan.md` Stage 4 — the continuous cockpit-arg readback, replacing `GET /cockpit_switch/latest`), `POST /query/read_args` (same plan/stage — the one *synchronous* endpoint on this API, blocking on `collector.arg_read_broker.ArgReadBroker.read`), `POST /command/ai_pilot_goal` (`[[BL-16]]` Stage P2, `plans/flight-control/plan.md` — heading/altitude/speed goal, `hvrt_direction` and one-shot `hvrt_step`, keyed by `goal_seq`; closed vocabularies and `math.isfinite` bounds are checked here, but `Export.lua`'s `handle_ai_pilot_goal_command` does not re-check them, `[[AC-B14]]`), `GET /flight_control/latest` (`[[BL-16]]` mode 1 — diagnostics-only since Stage 3, see the "What this is" section's own bullet above), `POST /command/flight_lease` (`[[BL-16]]` Stage 2, `plans/flight-desired-state/plan.md` — the unnumbered lease replacing `flight_control`'s old `"arm"` cmd; M3 adds its own `terrain` field, see the "What this is" section's own bullet above), `GET /flight_desired/latest` + `POST /command/flight` (same plan, Stage 3 — the one desired-state/mode-authority feed and its numbered command channel, replacing `POST /command/flight_control` entirely), `POST /command/terrain_points` (`[[BL-16]]` M3, `plans/flight-lift-vector/plan.md` — "a sibling op on the same mechanism" as `probe_points`, forwards to the same `LookDirectionSender`).
- `src/collector/audio_sender.py` (BL-10 first slice, `plans/tts-voice-output/plan.md`) — `AudioPlaybackSender`: a background worker thread draining a `queue.Queue` of temp `.wav` paths, playing each one via a `WavPlayer` (`_WinsoundPlayer` on Windows, a `RuntimeError`-raising stand-in elsewhere — see the Tech stack note above). Unlike `CommandSender`, this has no UDP/DCS-side listener at all — it plays audio directly on this box. `play_audio(audio, urgent)` never raises (Decision 5's never-raises posture); `urgent=True` clears any queued routine lines and interrupts in-flight playback (`_interrupt_playback`, one small function so the still-unverified `SND_PURGE` mechanism can change after a live test without touching queue logic) before enqueueing its own file. `interrupt()` (`plans/inbound-speech/plan.md` Stage 3 follow-up, `POST /audio/stop`'s collaborator) is that same `_clear_queue`/`_interrupt_playback` pair with the enqueue dropped — `play_audio`'s own `urgent=True` branch now just calls `self.interrupt()` rather than duplicating the two calls. `play_audio`/`/audio/play` also take an optional `correlation_id` (`plans/voice-latency-instrumentation/plan.md` Stage 4) — this is the one piece of the whole voice chain with no prior observability at all, so the worker thread logs `enqueue`/`playback-start`/`playback-finish` at `INFO` (existing stdlib `logging`, no new file) against it when supplied; `None` (no id given) logs nothing extra.
- `dcs-export/petrobrain-line-of-sight-hook.lua` — canonical Hook-state DCS-driven line-of-sight script (`plans/dcs-driven-los/plan.md`, X-B29), deployed to `Saved Games\DCS\Scripts\Hooks\`. Polls `net.dostring_in("scripting", ...)` at 1 Hz, and **enumerates both AI units (`coalition.getGroups()` → `grp:getUnits()`) and static objects (`coalition.getStaticObjects()`)** across all three coalition sides — the statics half added 2026-10-06 (`BL-11` Stage 4; before it, 278 of 404 objects in the measured sortie's mission, 68.8%, could never receive a verdict, "static" in DCS meaning placed without AI or waypoints rather than decorative). Both populations go through one shared `considerCandidate` filter (10 km bubble → commanded look-direction wedge → not ownship) into one nearest-first-sorted candidate list, so **a static is indistinguishable from a unit on the wire** and the body-layer join (by `unit_name`) needs no change. The join key is `getName()` and must stay so: `Unit:getObjectID()` does not exist on `StaticObject`, so no integer key spans both. Two independent engine calls per sightline, published as two never-pre-ANDed fields (`world.searchObjects`/`SEGMENT` for buildings, `land.isVisible` for terrain). Sends to the collector on loopback UDP 7796 (`src/schema/line_of_sight.py`); listens on 7797 for inbound look-direction commands. **A second inbound op on the same 7797 listener, `probe_points` (`plans/expected-area-look/plan.md` Stage 1, `BL-B111`):** `{"op": "probe_points", "seq", "points": [[x,z], ...]}`, at most `MAX_PROBE_POINTS` (6) points, coalesced to one setter call per frame (last wins), pushed on change and cleared by `N = 0`. Evaluated in the same LOS chunk, after the unit loop: for each point, `land.getHeight` then `land.isVisible(observerPoint, {x, y: height + PROBE_TARGET_HEIGHT_M, z})` — a *terrain point*, not a unit, the one thing new to the Hook here. **Fails closed, unlike `terrainClear`'s own unit sightlines:** a failed `getHeight`/`isVisible` pcall emits an empty field ("unknown"), never `1` — right for a unit gate, wrong for "was this remembered place visible". The answer rides in the envelope as a new optional `"probes"` key (`"<seq>|<i>:<0|1|>;..."`), never inside the existing pipe-delimited payload, so an old collector with a new Hook (and the reverse) both keep working. Building visibility is not computed for probes — a town is masked on the body side instead (`perception.forest.ForestOcclusion`, two instances). Unverified against a live DCS session as of the statics change — live behaviour needs Windows and a running mission. **A third inbound op on the same 7797 listener, `terrain_points` (BL-16 M3, `plans/flight-lift-vector/plan.md`, section E):** `{"op": "terrain_points", "seq", "points": [[x,z], ...]}`, at most `MAX_TERRAIN_POINTS` (32) points, same coalescing. `land.getHeight` only — no `land.isVisible`, this op asks only "how high is the ground here." Same fail-closed posture as `probe_points`: a failed or non-finite height emits an empty token ("unknown"), never `0` (which would read as low ground and suppress a climb). The answer rides as its own `"terrain"` envelope key (`"<seq>|<i>:<h>;..."`), carried on a second `"\2"`-delimited segment of the same `dostring_in` return (the probes segment stays `"\1"`-delimited) — `pollAndSend` splits on both in order.
- `tests/` — automated tests per "Testing" above.
- `tools/` — development tools outside the test suite's inputs (BL-B154: `replay_one_law.py`, reads flight traces
  from the command line; its parser and report are tested on a synthetic trace, `tests/test_replay_one_law_tool.py`).
  Checked with `ruff format`/`ruff check` like `src`, and `mypy --strict tools/replay_one_law.py` by name.
- `WORKFLOW.md` — deploy/run/firewall/query steps for the live cross-machine path, including the mission-start Hook script deploy (`plans/bl15-mission-start/plan.md`, BL-15 Stage 1 — including its `autoexec.cfg` opt-in, now that bullet's canonical home since `BL-B96` removed the F10-commands and overlay Hook scripts that originally carried it/used the channel, and its own no-DCS-required manual UDP-send check).
