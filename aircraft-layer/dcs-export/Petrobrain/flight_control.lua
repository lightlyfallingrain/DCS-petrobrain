--[[
Petrobrain / flight_control -- BL-16 mode 1 (unparked, raw axes):
Petrovich holds the cyclic/collective/pedal axes from where the pilot
left them, overpowering the player's physical stick with a per-frame
write (`LoSetCommand` 2001/2002/2003/2087), the same mechanism the
9K113 sight override already uses (`sight.lua`'s `SERVO_WOBBLE`).
`AC-B12` (`plans/ac-b12-export-modules/plan.md`): one of the `dofile`-
loaded module chunks `Export.lua` (the loader) composes, own 200-local
budget.

`plans/flight-control/plan.md`, "Revised 2026-11-18 -- mode 1 (unparked,
raw axes) re-cut", Stage **M2** (the controller) on top of M1's own seam
and handover. **BL-16 Stage 3** (`plans/flight-desired-state/plan.md`)
replaced the `fc_goal_*` wire-echo locals and the `flight_control` op's
own `cmd="goal"` handler with `apply_desired_changes_to_law`: the goal
now lives in `flight_desired`'s own `desired` table, applied here by
comparing its per-part stamps against what this module last applied
(`law_apply_goal`, pure over an explicit state table). **Since BL-B154
Stage 8 (`plans/flight-law-one-law/plan.md` 1.28) the law itself is
`flight_law_one.lua`**, the only one, reached through the
`flight_law_one` global; this file is its frame: take, hand-back, park,
lease, goals, the measured state and estimator, the terrain relay and the
output stage. Output is the law's command through the per-frame write
stage M1 built (rate-limit, saturate, the always-on wobble,
`LoSetCommand`); a take's first frame writes the captured controls back
exactly ("the output is continuous at take, bit-exact", Decision 24).

Depends on `core` (loaded first, `safe_call`/`debug_log`/the JSON
extract helpers) and, read-only, `ai_pilot_wheel.is_parked`/`stick_park_
raw` -- never writes into that module's own state. If `ai_pilot_wheel`
itself failed to load, `is_parked()` is unknown and this module never
takes (named in the plan so the Implementer cannot pick the wrong
default): a park/unpark edge can only be detected by comparing against
a known previous state, so "unknown" is treated the same as "stay off",
never as a licence to assume unparked. **`held_targets()` is no longer
read here** (BL-16 Stage 3) -- the unpark-take seed comes from `flight_
desired.get()` instead (`build_take_seed`), which is itself seeded from
the overlay by `flight_desired.lua`'s own `reseed_from_overlay` at the
earlier off->m2 edge; `ai_pilot_wheel` stays a dependency only for `is_
parked`/`stick_park_raw`.

**Capture source, corrected after M0-J (flight 9,
`aircraft-layer/research/2026-11-18-bl16-m0-flight-axes-findings.md`)**:
neither a voice take nor an unpark take reads the camera seat
(`ai_pilot_wheel.player_seat`) at all any more -- Decision 25's own
"the player's seat set" wording for a voice take is wrong (the camera
seat can read a seat whose arg set is all zero, while the other seat's
args hold the live inputs, before an explicit handover). A voice take
captures whichever seat's args are actually non-zero, falling back to
the last steady (non-cross-faded) set if both are; an unpark take
captures the pilot set from the last frame `stick_park_raw()` read
fully stowed, tracked continuously while `armed`, since the two arg
sets have already begun a ~1.5 s cross-fade by the time `is_parked()`'s
own edge fires.

**Revised 2026-11-24 (user rule, `plans/flight-lift-vector/debug-2026-
11-24b.md`): "controls must be read and written from which ever seat
player is in".** A voice take now reads the player's own seat
(`ai_pilot_wheel.player_seat`) first whenever that seat's set reads
live; the live-set rule above is only the fallback, for an unknown seat
or a player's seat that reads idle (M0-J's explicit-handover state).

**The Mi-24P arg/cmd/sign table below is partly measured, partly still
unverified.** 1100-1103/1110-1113 are read-only cockpit animation args
(not a write channel); `LoSetCommand` 2001/2002/2003/2087 are the real
control-function channel for pitch/roll/pedal/collective, confirmed
against the user's own DCS binding file (scaffold probe `Export.probe-
control-command-hold.lua` v2, flown 2026-11-01, for the mechanism; the
binding file for the exact ids). **M0-B, flown 2026-11-18, confirmed on
a second flight** (`aircraft-layer/research/2026-11-18-bl16-m0-flight-
axes-findings.md`): the pedal write works at `SIGN.pedals = -1.0`, scale
1 -- command 2003 = `-arg 1103` holds the arg exactly at the commanded
value (±0.05/±0.10 both confirmed), arg 1103 reads the full -1..+1
range, and the arg's own response to a step is first-order (not rate-
limited): τ ≈ 0.25 s with the pedal damper on (≈ 0.2 s off), 98-99%
settled by 1 s for every step size tried; the adjustable stops do not
limit the write. Pedal is enabled below on that measurement. **M0-C,
flown 2026-11-18 (flight 5): command 2004 does NOT move the
collective** -- arg 1102 stayed at -0.1728 for 11 s of writes, because
2004 is `Throttle (Collective)`, the engine throttle, not the flight-
control collective axis; the real id is 2087 (`iCommandPlaneCollective`,
the same binding file). **M0-C re-flown (flight 6, 2026-11-18) against
the corrected id: `SIGN.collective = -1.0`, scale 1, same shape as
pedal** (command = `-arg 1102`). Entered below. **`FC_AXES_ENABLED.
collective` is now `true`** (sortie 2026-11-20, `docs/acceptance/
2026-11-20-sortie-feedback.md`, user: "absolutely yes. Now." -- its
step-response lag and VS behaviour are still unmeasured, the same two
figures M0-B needed before pedal was enabled, but the user's own
direction overrides the judgement call that previously kept it off).
**Flight 6 also measured M0-F (plan, Decision 4): once a write stops,
the arg holds Petrovich's last-commanded value until the player
physically moves that control** -- arg 1102 sat 16+ s with the lever
untouched after `release`. Confirmed for collective; pitch/roll/pedals
are still owed. This matches Decision 4 exactly ("the release jump is
not handled, the pilot matches his controls") and needs no code change
-- `request_release`'s own effect already just
stops calling `write_outputs()`, it never writes a last value or reads
the physical stick. M0-D (the stirred-control go/no-go) is still owed
for the whole mode -- this module is built and tested ahead of it per
the plan's own instruction, not flown until it passes (U7).
--]]

local M = {}

-- Cockpit draw args per seat: pitch, roll, collective, pedals (read
-- only -- these track the *physical* controls, they are never written).
-- Copied verbatim from the scaffold probe's `SEAT_ARGS` rather than
-- re-guessed.
local SEAT_ARGS = {
    pilot = { pitch = 1100, roll = 1101, collective = 1102, pedals = 1103 },
    operator = { pitch = 1110, roll = 1111, collective = 1112, pedals = 1113 },
}

-- Slip-ball ADI draw args per seat (read-only, same class as `SEAT_ARGS`
-- above -- a gauge, never written). Sourced from `DCS-Skunkworks/dcs-bios`
-- (`aircraft-layer/research/2026-11-20-slip-ball-recon.md` finding (b)),
-- not yet cross-checked against this project's own installed tree.
-- Read-only readout for calibration (sortie 2026-11-20, user: "we need a
-- to read the slip ball ... since it guides pedal adjustmens.") -- the
-- values below feed only the status line, never `law_*`; sign/scale is
-- unmeasured (the recon note's own Reproducible Test).
local SLIP_BALL_ARGS = { pilot = 943, operator = 784 }

-- DCS control functions (`Scripts/Export.lua`, `iCommandPlane*`) -- the
-- actual write channel, confirmed against the user's own DCS binding
-- file for all four axes (module header). 2004 ("Throttle (Collective)",
-- the engine throttle) is deliberately not here -- it was tried in M0-C
-- and confirmed to do nothing to the flight-control collective axis;
-- 2087 (`iCommandPlaneCollective`) is the real one.
local CMD = { pitch = 2001, roll = 2002, pedals = 2003, collective = 2087 }

-- command = SIGN * captured-arg. pitch/roll are probe v2's own unverified
-- guesses, flip once M0-E reports; pedals = -1.0 is measured (M0-B,
-- 2026-11-18); collective = -1.0 is measured too (M0-C re-fly, flight 6,
-- 2026-11-18, module header) and now actually written, per `FC_AXES_
-- ENABLED.collective` below.
local SIGN = { pitch = 1.0, roll = 1.0, pedals = -1.0, collective = -1.0 }

-- The law's own axis directions, against the command domain above:
-- `law value = LAW_DIR[axis] * command`, and back again on output
-- (`LAW_DIR` is +-1, its own inverse). The law (`law_update`/`law_
-- outputs`) reasons in physical terms -- **collective: positive = more
-- lift** (its vertical-acceleration integrator raises `u_c` to climb;
-- the RPM, blade-stall and pedal-limit guards cap a *rising* `u_c`;
-- the torque feed-forward adds right pedal for a rising `u_c`);
-- **pedals: positive = right**; **pitch: positive = nose up** (`t_p`/
-- `theta_d`/`theta_i`/the `k_q` rate damping/the speed-give chain in
-- `law_update` and `u_pitch` in `law_outputs` are all written against
-- this). Command 2087 runs the other way for the collective: `SIGN.
-- collective = -1` and arg 1102 positive is collective up (M0 A3,
-- +0.89 against VS), so a positive command is collective DOWN. Before
-- this table existed the law's `u_c` was the command itself, so every
-- collective term had the wrong sign -- the 2026-11-24 data flight
-- drove the lever to full up within ~3 s of every take while the law
-- asked to descend (`plans/flight-lift-vector/debug-2026-11-24c.md`,
-- finding 2). Pitch agrees with the law already: arg 1100/command 2001
-- positive is stick AFT/nose UP, not forward (the 2026-11-24-c "positive
-- = forward" reading was a one-off instrument misread, superseded by
-- the third re-fly, `docs/acceptance/2026-11-24-sortie-feedback.md`:
-- `LAW_DIR.pitch = -1` made the pitch loop positive feedback -- `t_p`
-- rising while pitch sat below `theta_d` drove `out_pitch`/arg 1100
-- toward -1 (full forward) and pitched the nose further down, -0.5 deg
-- to -86 deg in 8 s). `SIGN.pitch = 1.0` and the law domain already
-- matches it, so `LAW_DIR.pitch = 1.0` (no conversion). Pedals already
-- agree (command positive = right, debug-2026-11-24b), roll is
-- unchanged (+1) -- not re-derived here.
local LAW_DIR = { pitch = 1.0, roll = 1.0, pedals = 1.0, collective = -1.0 }

-- Per-axis enable flags (plan, M1 bullet: "a per-axis enable flag that
-- defaults off for pedal and collective until M0-B and M0-C" -- each
-- axis gated on its own probe). Pitch/roll are the axes probe v2
-- actually exercised; pedals is enabled on M0-B's own measurement
-- (module header, both sign/scale AND the step-response lag). **Collective
-- enabled, sortie 2026-11-20** (`docs/acceptance/2026-11-20-sortie-
-- feedback.md`, user: "absolutely yes. Now.") -- sign/scale is measured
-- (flight 6) but its own lag/VS response is still unmeasured (the same
-- bar pedal cleared before being enabled); the user's direction accepts
-- that gap rather than waiting for M0-E. An unmapped/unmeasured axis is
-- left entirely with the player (safe), never written with a guessed
-- sign/scale.
local FC_AXES_ENABLED = { pitch = true, roll = true, pedals = true, collective = true }

-- `UNPARK_TAKE_ENABLED` -- on by default now that M0-J passes with the
-- last-fully-stowed capture fix below (flight 9). While off, an unpark
-- from `armed` always refuses (`fc_refuse_cause = "disabled"`) and the
-- player keeps the stick, exactly as before M0-J -- kept as a flag, not
-- removed, so a live regression can still be switched off without a
-- redeploy.
local UNPARK_TAKE_ENABLED = true

-- An arg reading at or above this is "fully stowed" -- the threshold
-- the unpark-take capture tracks against (M0-J, flight 9), distinct
-- from `ai_pilot_wheel`'s own, lower `AI_PILOT_PARK_THRESHOLD` (0.9)
-- that decides `is_parked()` itself. The two arg sets are already
-- cross-fading for ~1.5 s by the time the lower threshold's edge fires,
-- so capturing at the edge reads a partly-faded pilot set; this
-- threshold is deliberately close to fully stowed (1.0) so the tracked
-- capture is taken well before the fade starts. Behaviour-affecting (set
-- too low, it reproduces flight 9's mid-fade capture) but this subproject
-- has no `tuning.py`-equivalent loader -- would want the X-T26 mechanism.
local STOWED_THRESHOLD = 0.99

-- Below this, a seat's summed axis magnitude reads as "centred/idle",
-- not "live" -- the voice-take capture rule (M0-J, flight 9) uses it to
-- tell a genuinely-flown seat from one reading exact/near-zero because
-- nobody has requested control there yet. Behaviour-affecting (it picks
-- the seat a take copies from) but this subproject has no
-- `tuning.py`-equivalent loader -- would want the X-T26 mechanism.
local LIVE_SEAT_ZERO_EPS = 0.01

-- The 9K113's own invisibility bound (`plans/9k113-sight-pointing/
-- plan.md`, `SERVO_WOBBLE`), reused here per the plan's own Decision 6
-- REVISED/amended-2026-10-31 instruction: every flight-axis write
-- carries this from the first frame, unconditionally. Behaviour-
-- affecting (a visible twitch would be a real defect) but this
-- subproject has no `tuning.py`-equivalent loader (root `CLAUDE.md`:
-- "outside body-layer the loader does not exist yet") -- would want the
-- X-T26 mechanism if one existed here.
local FLIGHT_WOBBLE = 0.001

-- A pause (or a huge frame-time jump, e.g. a mission load stall) freezes
-- everything except the wobble write itself (plan's own pause row).
local DT_CAP = 2.0

-- BL-16 lift-vector law, Stage LV-1 (`plans/flight-lift-vector/plan.md`,
-- U1/U8): no low-IAS envelope release and no commanded-speed floor any
-- more -- `ENV_IAS_MARGIN_KMH`/`ENV_HOLD_S` and `fc_limits.min_ias_kmh`
-- are gone entirely (removed, not widened), along with `check_envelope`'s
-- own IAS-release branch and `check_unpark_preconditions`'s `too_slow`
-- cause. What protects low speed now is the gain schedule `G(V)`
-- (`flight_profile.lua`'s `schedule_gain_min`/`schedule_full_speed_kmh`)
-- and the envelope guards that remain (RPM floor, blade stall, VRS,
-- the 40 m AGL floor) -- the user's own informed choice (Q1, verbatim:
-- "remove the limit. Any speed. What does not work, I will bring back
-- and we fix").

-- Hard-coded startup defaults, overwritten by the first `flight_control`
-- message's own `limits` (every message carries them, per the plan's
-- "Wire" section) -- these only matter for the handful of frames before
-- body-layer's first send, and are deliberately conservative.
local fc_limits = {
    takeover_level_bank_deg = 5.0,
    -- M3 (`plans/flight-lift-vector/plan.md`, section A): raised 40 ->
    -- 50 -- "one floor is better, use 50 m" (user). This is now THE
    -- floor (`F_eff = min(this, AGL goal)`, derived every `law_update`
    -- step), not only the unpark seed clamp it used to be.
    floor_agl_m = 50.0,
    max_ias_kmh = 280.0,
    on_ground_agl_threshold_m = 10.0,
    arm_lease_s = 3.0,
    -- BL-B154 amendment 11 (D11-1, user 2026-12-08: "if connection to body
    -- layer is lost (for more than ~5 s), hand back immediately"): a take
    -- with no lease for this long hands back. Body-layer does not send it,
    -- so this default is the value in flight.
    link_lost_handback_s = 5.0,
    -- M2 additions (plan: "Behaviour constants -- where each lives" --
    -- body-layer `tuning.py`, sent in every message's `limits`). Startup
    -- defaults only, deliberately conservative/narrow until body-layer's
    -- own first send; `belief.flight_control.flight_control_limits`
    -- carries the real (tunable) values. No `max_bank_deg` any more
    -- (mode-1 batch, F-M1).
    -- M3 section C: `max_climb_vs_mps` is REMOVED entirely, not
    -- widened -- "no number limit, limit comes from available power"
    -- (user). A power governor (`w_ref_lead_max_mps`, `flight_
    -- profile.lua`) replaces it inside `law_update`.
    max_turn_bank_deg = 20.0,
    max_accel_mps2 = 1.0,
    speed_band_frac = 0.10,
    alt_band_frac = 0.10,
    alt_band_min_m = 10.0,
    turn_rate_band_frac = 0.10,
    heading_band_deg = 5.0,
    -- Mode-1 batch additions (plan, "Revised 2026-11-19", Decisions
    -- 29-31) -- same "conservative startup default, body-layer's own
    -- `tuning.py` carries the real value" posture as the M2 additions
    -- above.
    rotor_rpm_floor_pct = 85.0,
    -- Corrected 2026-11-27 -- was 250.0, the user's original agreed-
    -- guess; re-based on the DCS V_NE table after the sixth re-fly's
    -- "that's well within operating range" finding (`plans/flight-
    -- lift-vector/debug-2026-11-27.md`, round 3) -- see body-layer
    -- `belief.flight_control.RETREATING_BLADE_STALL_IAS_KMH`'s own
    -- docstring for the altitude/weight reasoning behind 335.0.
    retreating_blade_stall_ias_kmh = 335.0,
    vrs_ias_threshold_kmh = 50.0,
    vrs_max_descent_mps = 4.0,
    -- Debug 2026-11-29 (sortie-3 batch, item 3) -- the tighter inner
    -- tier, below which the VRS cap tapers further toward hover. See
    -- this module's own "Decision 31" comment at the application site.
    vrs_tight_ias_kmh = 25.0,
    vrs_tight_max_descent_mps = 2.0,
}

-- `limits` fields this module actually reads, with the hard hard
-- ceilings `Export.lua` checks a received value against before ever
-- trusting it (the plan's own `AC-B14` lesson: body-layer's own API
-- layer validates too, but this module does not trust that alone).
local FC_LIMIT_BOUNDS = {
    takeover_level_bank_deg = { lo = 0.0, hi = 90.0 },
    floor_agl_m = { lo = 0.0, hi = 2000.0 },
    max_ias_kmh = { lo = 0.0, hi = 500.0 },
    on_ground_agl_threshold_m = { lo = 0.0, hi = 100.0 },
    -- security-m1-m2.md Finding B, change-request round: this limit IS
    -- a safety margin (U10's park-then-unpark escape window for a dead
    -- Petrobrain), not a flight-behaviour tuning knob like every other
    -- entry here -- it gets its own tight ceiling rather than sharing
    -- the generous 60 s sanity bound, so any accepted message (LAN or
    -- body-layer's own restart-time resend) can widen the 3 s default
    -- by at most ~3x, never to a full minute. Must match body-layer's
    -- own `tuning.py` `ARM_LEASE_S` `hi` bound exactly, or a legitimate
    -- user override there would be silently rejected whole-message at
    -- this layer instead of applied.
    arm_lease_s = { lo = 0.0, hi = 10.0 },
    link_lost_handback_s = { lo = 2.0, hi = 30.0 },
    -- No `max_bank_deg` entry any more (mode-1 batch, F-M1: "remove the
    -- 30 degree limit") -- removed from the wire entirely, not
    -- widened, so a stale sender's value finds nothing here to accept.
    -- No `max_climb_vs_mps` entry any more (M3, section C) -- removed
    -- from the wire entirely, same posture as `max_bank_deg` above.
    max_turn_bank_deg = { lo = 0.0, hi = 60.0 },
    max_accel_mps2 = { lo = 0.0, hi = 10.0 },
    speed_band_frac = { lo = 0.0, hi = 1.0 },
    alt_band_frac = { lo = 0.0, hi = 1.0 },
    alt_band_min_m = { lo = 0.0, hi = 100.0 },
    turn_rate_band_frac = { lo = 0.0, hi = 1.0 },
    heading_band_deg = { lo = 0.0, hi = 90.0 },
    -- Mode-1 batch additions, same hard-ceiling posture as the M2 ones
    -- above.
    rotor_rpm_floor_pct = { lo = 0.0, hi = 100.0 },
    retreating_blade_stall_ias_kmh = { lo = 0.0, hi = 500.0 },
    vrs_ias_threshold_kmh = { lo = 0.0, hi = 200.0 },
    vrs_max_descent_mps = { lo = 0.0, hi = 50.0 },
    vrs_tight_ias_kmh = { lo = 0.0, hi = 200.0 },
    vrs_tight_max_descent_mps = { lo = 0.0, hi = 50.0 },
}

-- M2 control law constants -- **moved to `flight_profile.lua`'s
-- `PROFILES["Mi-24P"]` table, BL-16 lift-vector law Stage LV-0**
-- (`plans/flight-lift-vector/plan.md`): every gain/time-constant the
-- five pure law functions below read is now a `profile` field, values
-- unchanged (confirmed bit-identical by the toy-plant and whole-module
-- test suites). `flight_profile.lua`'s own header carries what each one
-- is owed/unmeasured against -- not duplicated here. `GRAVITY_MPS2`
-- stays a plain local (physics, not a tunable gain).
local GRAVITY_MPS2 = 9.81
-- Rotor-RPM-floor/retreating-blade-stall margins and the pedal-bias
-- gains (`K_BREAK_PEDAL_BIAS`/`K_TURN_COORD_PEDAL`) -- **moved to
-- `flight_profile.lua`** (LV-0, same move as the block above; the RPM-
-- floor/stall *thresholds* themselves stay wire-carried in `limits`,
-- body-layer's `tuning.py`, a different mechanism from this profile).

-- Rotor RPM proxy (mode-1 batch, explore-notes 2026-11-18/19, Q-M1-1).
-- "dummy": a fixed stand-in value, the user's own fallback. "arg_
-- proxy": reads the live cockpit draw arg recon found (`aircraft-
-- layer/research/2026-11-19-mi24p-readable-args-recon.md`) via the
-- same `GetDevice(0):get_argument_value` already used for other
-- draw-arg reads in this codebase (`ai_pilot_wheel.lua`'s stick-park
-- read) -- not a new, unverified Lua call pattern. One flag flips the
-- source; nothing else in the law changes.
-- Calibrated 2026-11-25 (fifth re-fly, RPM calibration flight,
-- `docs/acceptance/2026-11-24-sortie-feedback.md`; recorded in
-- `aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md`):
-- "gauge % = arg x 110" fit all six of the user's three reference-state
-- readings (engine and rotor) within 1.1%, confirming the dial's top
-- mark is 110%, not 100% -- the 2026-11-19 guess corrected. The source
-- has shipped live (`"arg_proxy"`) since.
local ROTOR_RPM_SOURCE = "arg_proxy" -- "dummy" | "arg_proxy"
local ROTOR_RPM_ARG_PILOT = 42
local ROTOR_RPM_DUMMY_PCT = 90.0
local ROTOR_RPM_ARG_SCALE_MAX_PCT = 110.0

local function read_rotor_rpm_pct()
    if ROTOR_RPM_SOURCE == "dummy" then
        return ROTOR_RPM_DUMMY_PCT, true
    end
    local raw = safe_call(function() return GetDevice(0):get_argument_value(ROTOR_RPM_ARG_PILOT) end)
    if type(raw) ~= "number" or raw ~= raw or math.abs(raw) == math.huge then
        return ROTOR_RPM_DUMMY_PCT, false
    end
    return raw * ROTOR_RPM_ARG_SCALE_MAX_PCT, true -- gauge % = arg x 110, calibrated 2026-11-25
end

-- LV-1 amendment (2026-11-24, fourth re-fly, section C correction box):
-- the collective-rate schedule gates on ENGINE RPM, not rotor RPM --
-- the user's own cockpit readings show the two move oppositely (a fast
-- descent reads engine ~74%, rotor ~100%), so a rotor-RPM gate would
-- allow a fast increase exactly when the engines are spooled down.
-- Same "dummy"/"arg_proxy" shape as `read_rotor_rpm_pct` above --
-- ships `"dummy"` (U9: the schedule stays off, always "fast", today's
-- behaviour, until one flight calibrates args 40/41/838/839 against the
-- user's three reference states). Pilot args 40/41 (left/right engine);
-- operator cross-reference 838/839 is read only for the flight trace
-- (format_trace_line below), not by this function, until calibrated.
-- Calibrated 2026-11-25 (same RPM calibration flight as rotor's own
-- comment above): the engine-RPM-gated collective-rate schedule
-- (section C of the plan) goes live with this flip -- U9 is now
-- resolved, so the schedule stops always resolving to "spooled up."
local ENGINE_RPM_SOURCE = "arg_proxy" -- "dummy" | "arg_proxy"
local ENGINE_RPM_ARG_PILOT_L = 40
local ENGINE_RPM_ARG_PILOT_R = 41
-- The dummy value is chosen at/above `flight_profile.lua`'s own
-- `spooled_rpm_pct` (97.0) so the schedule, even if accidentally read
-- while on "dummy", always resolves to "engines already spooled up" --
-- never narrower than today's behaviour.
local ENGINE_RPM_DUMMY_PCT = 100.0
local ENGINE_RPM_ARG_SCALE_MAX_PCT = 110.0 -- calibrated, same scale as rotor's

local function read_engine_rpm_pct()
    if ENGINE_RPM_SOURCE == "dummy" then
        return ENGINE_RPM_DUMMY_PCT, true
    end
    local raw_l = safe_call(function() return GetDevice(0):get_argument_value(ENGINE_RPM_ARG_PILOT_L) end)
    local raw_r = safe_call(function() return GetDevice(0):get_argument_value(ENGINE_RPM_ARG_PILOT_R) end)
    if type(raw_l) ~= "number" or raw_l ~= raw_l or math.abs(raw_l) == math.huge
        or type(raw_r) ~= "number" or raw_r ~= raw_r or math.abs(raw_r) == math.huge
    then
        return ENGINE_RPM_DUMMY_PCT, false
    end
    -- "the lower of the two" (correction box) -- the engine further from
    -- normal output is the one that matters for the gate.
    return math.min(raw_l, raw_r) * ENGINE_RPM_ARG_SCALE_MAX_PCT, true
end

-- `TAU_ACCEL_FILTER_S` (the `a_x`/`a_z` fallback-derivative filter
-- constant) -- **moved to `flight_profile.lua`** (LV-0).

-- Output-stage rate limit (axis units per second) -- a defensive cap
-- on how fast any written axis value may move frame to frame, on top
-- of whatever the law's own integrators already produce; not itself
-- behaviour the pilot would tune (it only guards against a shaper bug
-- producing a jump), so kept generous.
local OUTPUT_RATE_LIMIT_PER_S = 4.0

-- `TURN_SETTLE_DEG_S` -- **moved to `flight_profile.lua`** (LV-0; read
-- inside `law_update`, a pure function, so it travels with `profile`).

-- Mode-1 law state, nil whenever `fc_mode` is not "active" (created at
-- `law_init_at_take`, discarded on release/self-release/park). A plain
-- table, not the module's own flat locals, per the plan's own
-- instruction ("the law above, as pure functions over a state table so
-- luajit can test them") -- every function below that reads/writes it
-- takes it as an explicit parameter and returns a new one, so the
-- toy-plant tests can drive it with no DCS mock at all.
local fc_law = nil

-- BL-B154 (`plans/flight-law-one-law/plan.md`, section 5): which law
-- flies this take, "rules" (today's) or "one", chosen once at the take
-- and never swapped in the air. Cleared with `fc_law` at every site that
-- clears it, so a state of one kind never reaches the other kind's
-- functions (Co-moving Fields).
local fc_law_kind = nil

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix 1)
-- -- the model-time `law_update` last actually ran, in DCS model time
-- (never wall clock), so `law_update` can be gated to `profile.law_hz`
-- the same way the estimator already is, with its own `dt` = time since
-- its own last run rather than a per-frame `dt`. `nil` means "due
-- immediately" -- set there by every site that resets `fc_law` to `nil`
-- (a stale value from a previous active session must never seed a
-- later `law_update`'s `dt` across a take/release/park/stop/reset
-- boundary) and at `law_init_at_take` itself (the take frame seeds
-- `fc_law` directly and never calls `law_update`, so the first ordinary
-- frame after a take must see "due immediately", not a stale time from
-- a previous session).
local fc_law_last_update_t = nil

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix 1)
-- -- `true` for exactly one frame: the previous frame wanted to run
-- `law_update` (it was due) but deferred because the estimator step
-- ran that same frame. Without this, a caller whose own step size sits
-- at or above `1/profile.law_hz` (every toy-plant/whole-module test
-- below that steps `run_flight_control` in such coarse jumps, and in
-- principle a DCS session running at or below `law_hz` frames/second)
-- would see `law_update` due on EVERY call and the estimator due on
-- every call too, so the defer-on-collision rule would defer forever
-- and starve the law completely -- confirmed: every per-stage test in
-- this file that steps at 0.05 s intervals (`law_hz = 30` -> period
-- ~0.033 s, already below the step) failed outright before this flag
-- was added, with `law_update` never running at all after the take.
-- Deferring **at most once in a row** keeps the "never the same frame"
-- guarantee for the realistic 140 Hz case (where a collision is rare
-- and one deferral always finds a free frame before the next is due)
-- while guaranteeing the law is never starved under a coarser step.
local fc_law_deferred_last_frame = false

-- BL-16 M3 (`plans/flight-lift-vector/plan.md`, section E) -- the
-- fresh terrain grid, parsed from the `flight_lease`'s own `terrain`
-- field. Lives OUTSIDE `fc_law`, like the estimator (Co-moving table):
-- it is received and projected in every mode, never reset by an
-- ordinary mode change, only by `on_stop`/`reset(epoch)`. `points` is a
-- list of `{x, z, h}` triples (world coordinates, as sent -- re-
-- projected against the CURRENT position every `law_update` step, so
-- age only shortens the reach, never bends the geometry); `received_t`
-- is the DCS model time this grid's `seq` was parsed, for `terrain_
-- max_age_s` staleness.
local fc_terrain = { seq = nil, points = {}, received_t = nil }

-- R1-c (`security-m3.md` finding 2) -- the documented/intended cap on
-- the relayed grid, matching the Hook's own `MAX_TERRAIN_POINTS`
-- (`petrobrain-line-of-sight-hook.lua`) and `schema.line_of_sight.
-- MAX_TERRAIN_POINTS`. Not behaviour: the user's own default geometry
-- (16 points) never reaches it; this only truncates an over-count
-- string from an unauthenticated `POST /command/flight_lease`, the
-- same way the Hook's own `_applyTerrainPoints` already truncates `n`.
local TERRAIN_RELAY_MAX_POINTS = 32
-- R1-c (`security-m3.md` finding 1) -- the magnitude bound `x`/`z`
-- previously lacked (only `h` had one): a sufficiently long all-digit
-- string is a valid decimal literal under the relay's own wire regex
-- but overflows IEEE-754 double parsing to `+-math.huge`, a mechanism
-- the pre-existing `h == h` finite check alone does not catch (`+-inf`
-- passes it). Same value the channel's OTHER direction (`terrain_
-- points`/`probe_points` request validation) already uses.
local TERRAIN_RELAY_COORD_ABS_MAX = 2000000

-- BL-16 M3 (`plans/flight-lift-vector/plan.md`, section E) -- parses
-- `"<seq>|x,z,h;x,z,h;..."` into `{x, z, h}` triples. A malformed
-- string, or one whose `seq` does not advance, leaves `fc_terrain`
-- unchanged -- same "no error path leaves a stale value worse off"
-- posture as every other wire parse in this module; the grid simply
-- ages out via `terrain_max_age_s` if nothing fresher ever arrives.
local function parse_terrain_relay(raw, t)
    if type(raw) ~= "string" or raw == "" then
        return
    end
    local seq_str, rest = raw:match("^(%-?%d+)|(.*)$")
    if seq_str == nil then
        return
    end
    local seq = tonumber(seq_str)
    if seq == nil or seq ~= seq or seq == fc_terrain.seq then
        return
    end
    local points = {}
    for entry in rest:gmatch("[^;]+") do
        -- R1-c finding 2: truncate rather than carry an over-count
        -- string unbounded -- stop collecting once the cap is
        -- reached (`break`, not `return`: `seq`/`fc_terrain` below
        -- are still assigned from whatever this entry's `seq` was,
        -- just with the point list capped).
        if #points >= TERRAIN_RELAY_MAX_POINTS then
            break
        end
        local x_str, z_str, h_str = entry:match("^([^,]+),([^,]+),([^,]+)$")
        if x_str ~= nil then
            local x, z, h = tonumber(x_str), tonumber(z_str), tonumber(h_str)
            -- Non-finite standing rule: a point with any non-finite
            -- coordinate or height is dropped, never carried as a
            -- plausible-looking value. The height also carries the
            -- plan's own magnitude bound (section E: "each height
            -- re-checked `h == h` and `|h| < 1e5`"); `x`/`z` now carry
            -- the same kind of bound (R1-c finding 1, `TERRAIN_RELAY_
            -- COORD_ABS_MAX`) -- a parse that somehow produced a
            -- wildly-out-of-range but finite number is dropped the
            -- same way a non-finite one is, never carried as a
            -- plausible point.
            if x ~= nil and x == x and math.abs(x) < TERRAIN_RELAY_COORD_ABS_MAX
                and z ~= nil and z == z and math.abs(z) < TERRAIN_RELAY_COORD_ABS_MAX
                and h ~= nil and h == h and math.abs(h) < 1e5
            then
                points[#points + 1] = { x, z, h }
            end
        end
    end
    fc_terrain = { seq = seq, points = points, received_t = t }
end

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix 1)
-- -- diagnostic-only call counters, never read by any `law_*`/`est_*`
-- function and never sent on any wire (`push_flight_control_state`'s
-- own line is unchanged). `M.debug_scheduling_counts` below exports
-- them so `test_flight_control_lua.py`'s own scheduling test can
-- observe the real decision `run_flight_control`/`run_active_frame`
-- made each actual frame, rather than inferring it indirectly from a
-- wire-level side effect.
local fc_debug_estimator_sample_count = 0
local fc_debug_law_update_count = 0

local function law_wrap360(deg)
    local r = deg % 360.0
    if r < 0 then r = r + 360.0 end
    return r
end

local function law_clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end

-- Low-speed yaw authority amendment (2026-11-28): the shared non-finite
-- guard the pedal-ceiling fields need wherever they cross from `fc_
-- pedal_ceiling`/`fc_write_bias` (module state, learnt online) into
-- `measured`/`law_update` -- the project's standing "every float that
-- crosses a boundary is checked for finite where it enters" rule.
local function law_is_finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

-- Sortie 12 design batch: a Lua-edited profile number, or `fallback`
-- when it is missing or non-finite. No loader exists outside body-layer.
local function law_profile_num(v, fallback)
    if law_is_finite(v) then
        return v
    end
    return fallback
end

-- BL-16 lift-vector law, Stage LV-3 (`plans/flight-lift-vector/
-- plan.md`, "LV-3 amendment (2026-11-27)", section A): the hover/
-- forward blend, from a ground-speed component `v_g_mps` -- 0 at/below
-- `profile.lambda_hover_kmh`, 1 at/above `profile.lambda_forward_kmh`,
-- linear between. A non-finite or missing input returns 1.0 -- the
-- forward law, today's behaviour, never a plausible-looking hover (the
-- project's standing non-finite-at-the-boundary rule). Which ground-
-- speed component the caller passes is the caller's own choice (`est_
-- sample` passes `v_g_f`, forward only, since the low-speed yaw
-- authority amendment -- see its own call site).
local function law_lambda(v_g_mps, profile)
    if type(v_g_mps) ~= "number" or v_g_mps ~= v_g_mps
        or v_g_mps == math.huge or v_g_mps == -math.huge
    then
        return 1.0
    end
    local span = profile.lambda_forward_kmh - profile.lambda_hover_kmh
    if span <= 0.0 then
        return 1.0
    end
    local v_g_kmh = v_g_mps * 3.6
    local frac = (v_g_kmh - profile.lambda_hover_kmh) / span
    return law_clamp(frac, 0.0, 1.0)
end

-- Turn rate (deg/s) for a coordinated turn at `bank_deg`, at true
-- airspeed `v_t_mps` -- `g*tan(bank)/V`, converted from rad/s to deg/s.
-- Guards a near-zero/absent airspeed (returns 0 -- "no rate" is the
-- safe default, never a division blow-up).
local function law_turn_rate_at_bank(bank_deg, v_t_mps)
    if type(v_t_mps) ~= "number" or v_t_mps < 1.0 then
        return 0.0
    end
    local rate_rad_s = GRAVITY_MPS2 * math.tan(math.rad(bank_deg)) / v_t_mps
    return math.deg(rate_rad_s)
end

-- Stopping-height formula (plan: "Altitude goal = the stopping height,
-- `h + w*|w|/(2*A_v)`, in AGL. So a climb levels off where it naturally
-- stops, rather than reversing back to the height at capture.").
local function law_stopping_height(h, w, max_accel_mps2)
    if max_accel_mps2 <= 0.0 then
        return h
    end
    return h + w * math.abs(w) / (2.0 * max_accel_mps2)
end

-- The height reference as an AGL. In HOLD (sortie 12 design batch, item 6)
-- `h_ref` is a height above the frozen ground datum; `tf_offset` is the last
-- step's datum drift.
local function law_h_ref_agl(state)
    if state.tf_mode == "hold" then
        return state.h_ref - law_profile_num(state.tf_offset, 0.0)
    end
    return state.h_ref
end

--[[ `law_apply_goal(state, goal, limits, profile)` -- Decision 21/the
plan's "Wire" section's own one-shot goal application, called once when
a `goal` command is applied or a take/unpark-take happens (never
re-applied every frame from the wire echo -- that would re-trigger
`level_off`'s own turn-mode request every poll and undo the internal
settle-to-heading transition below). `goal` fields mirror the wire's
own shape (`heading_deg`/`turn`/`alt_m`/`alt_ref`/`ias_kmh`, any subset
present). Returns a new state; never mutates `state` in place (every
`law_*` function in this module follows that convention, so the toy-
plant tests can hold a reference to the state before a call and compare
it against the state after). `profile` (BL-16 lift-vector law, LV-0,
`flight_profile.lua`) carries this function's own gains -- currently
only `law_turn_rate_at_bank` (unchanged signature, reads the plain
`GRAVITY_MPS2` local) is called from here, so `profile` is accepted for
signature consistency with the other four `law_*` functions but not yet
read directly. ]]--
local function law_apply_goal(state, goal, limits, profile)
    local next_state = {}
    for k, v in pairs(state) do next_state[k] = v end
    local h_ref_agl = law_h_ref_agl(state)

    if goal.turn ~= nil then
        next_state.turn_mode = true
        -- LV-1 amendment, section A, Co-moving Fields -- a heading-type
        -- command (this one included) is the only thing that ends a
        -- held bank (Q3); unconditional, the same way `apply_set`'s own
        -- wire branches already clear it.
        next_state.bank_hold_deg = nil
        -- Decision 27/F-M2: "a rate belongs to the command that set
        -- it" -- a continuous turn is a new command too, so any
        -- override still standing from an earlier break is cleared
        -- here, the same way an ordinary heading command clears it
        -- below.
        next_state.rate_override_deg_s = nil
        if goal.turn == 0 then
            next_state.turn_goal_deg_s = 0.0
        else
            local sign = goal.turn > 0 and 1.0 or -1.0
            next_state.turn_goal_deg_s =
                sign * law_turn_rate_at_bank(limits.max_turn_bank_deg, state.measured_v_t_mps or 0.0)
        end
    end
    if goal.heading_deg ~= nil then
        next_state.turn_mode = false
        -- LV-1 amendment, section A, Co-moving Fields -- same as the
        -- `goal.turn` branch above (Q3).
        next_state.bank_hold_deg = nil
        next_state.heading_goal_deg = goal.heading_deg
        -- Decision 27 -- `goal.turn_rate_deg_s` is the break's own
        -- signed rate override, carried on this same message (never
        -- alone: a rate with no heading target is meaningless). `nil`
        -- (every ordinary heading command) clears any override still
        -- standing from an earlier break -- "a rate belongs to the
        -- command that set it" (F-M2).
        next_state.rate_override_deg_s = goal.turn_rate_deg_s
    end
    if goal.alt_m ~= nil then
        next_state.alt_goal_m = goal.alt_m
        -- M3 Co-moving: "an ordinary command flies ordinarily" -- a new
        -- altitude goal clears any standing terrain-return ease-down,
        -- the same unconditional-clear shape `bank_hold_deg`/`rate_
        -- override_deg_s` already get from a heading-type command.
        next_state.terrain_return = false
        -- Debug 2026-11-29 (sortie-3 batch, defect 1): marks "a commanded
        -- climb toward a higher goal is in progress" -- the one signal
        -- that distinguishes a fresh altitude command (which the pedal-
        -- margin limit below may graze) from the ordinary shaper simply
        -- holding/recovering an UNCHANGED goal (which must always keep
        -- full authority). Cleared by `law_update` once `in_band_
        -- altitude` is reached (below), the same edge `terrain_return`
        -- already clears on.
        --
        -- Debug 2026-11-30 (`plans/flight-lift-vector/debug-2026-11-30-
        -- vertical.md`, sortie 8, defect 2): the "set unconditionally"
        -- posture above was wrong -- "a lower/unchanged goal never
        -- produces a positive `a_ref_h`" does not hold. A critically-
        -- damped shaper's own braking phase (`-2*zeta*omega*w_ref`) goes
        -- positive WHILE DESCENDING, to arrest the sink before the
        -- (lower) goal is reached -- completely ordinary, not a defect
        -- on its own. With `climb_commanded` wrongly left true for the
        -- whole of a commanded DESCENT, every frame that braking phase
        -- coincided with `pedal_capped_low_speed` (own cause, not this
        -- mechanism's business -- sortie 8 flew into it at ~73 km/h
        -- IAS) snapped `h_ref` to `measured.h_m`, erasing the shaper's
        -- own position error each time and leaving only the real
        -- aircraft's own collective-lagged sink rate to work with --
        -- measured directly as the "first-order creep" the user
        -- reported (`w_ref` decaying toward 0 over ~45 s while the
        -- height error stayed near 100 m, not the VRS cap -- 85 km/h is
        -- above `vrs_ias_threshold_kmh`, confirmed not the cause).
        --
        -- Fixed by deriving the flag from the goal's own direction:
        -- `state.h_ref` stands in for the current height (`measured` is
        -- not available here). Correct for an AGL goal (`state.h_ref` is always
        -- AGL-denominated, M3 section C) -- the only frame this project
        -- commands in (`docs/acceptance/2026-11-30-sortie-feedback.md`,
        -- every sortie-8 card row is AGL). A barometric goal cannot be
        -- compared against an AGL `h_ref` without the ASL-AGL offset,
        -- unavailable here (no `measured` argument) -- kept at the old,
        -- always-true behaviour for that case rather than guessing a
        -- direction from mismatched units, a narrower exposure than
        -- this fix closes (inert-if-wrong only on an as-yet-unused
        -- baro-descent command, never on the measured AGL defect).
        local effective_alt_ref = goal.alt_ref or state.alt_goal_ref or "agl"
        if effective_alt_ref == "agl" then
            next_state.climb_commanded = goal.alt_m > h_ref_agl
        else
            next_state.climb_commanded = true
        end
        -- Item 6 (Co-moving): a new altitude goal starts in FOLLOW, with
        -- `h_ref` back in the AGL frame.
        if state.tf_mode == "hold" then
            next_state.h_ref = h_ref_agl
        end
        next_state.tf_mode = "follow"
        next_state.ground_ref_asl = nil
        next_state.tf_offset = 0.0
    end
    if goal.alt_ref ~= nil then
        next_state.alt_goal_ref = goal.alt_ref
    end
    if goal.ias_kmh ~= nil then
        next_state.speed_goal_mps = goal.ias_kmh / 3.6
    end
    return next_state
end

-- BL-B150 simple break (2026-12-03): a break is three ordinary goals set at
-- once. `goal` carries the heading and the turn rate; this returns a copy
-- with the other two parts added, each only if `goal` does not already have
-- it:
-- - the height he has now (the height reference as an AGL), never under the
--   floor in force. Without that floor a break called during a dip under it
--   would lower it, since `law_altitude_shaper` takes `min(floor, AGL goal)`;
-- - the speed goal (amendment 16, plan 1.27 D16-1, as revised by U110's
--   answer "keep the current set speed goal"): the standing speed goal,
--   raised to `break_speed_goal_kmh` when it is lower -- unchanged from
--   before this amendment. `ias_now` (km/h, optional) is read only when
--   there is **no** standing speed goal at all (`state.speed_goal_mps` not
--   finite), giving `max(break_speed_goal_kmh, ias_now)`: the one case the
--   stored goal cannot answer.
-- A non-finite input leaves that part out and the standing goal stands. Here
-- and not in body-layer: a height measured there is 1-3 s old. Pure.
local function law_break_goal(state, goal, limits, profile, ias_now)
    local out = {}
    for k, v in pairs(goal) do out[k] = v end
    if out.alt_m == nil then
        local h_agl, floor_m = law_h_ref_agl(state), limits.floor_agl_m
        local finite = law_is_finite(h_agl) and law_is_finite(floor_m)
        if finite and state.alt_goal_ref == "agl" then
            finite = law_is_finite(state.alt_goal_m)
            floor_m = finite and math.min(floor_m, state.alt_goal_m) or nil
        end
        if finite then
            out.alt_m = math.max(h_agl, floor_m)
            out.alt_ref = "agl"
        end
    end
    local speed_kmh = profile.break_speed_goal_kmh
    if out.ias_kmh == nil and law_is_finite(speed_kmh) and speed_kmh > 0.0 then
        if law_is_finite(state.speed_goal_mps) then
            if state.speed_goal_mps * 3.6 < speed_kmh then
                out.ias_kmh = speed_kmh
            end
        elseif law_is_finite(ias_now) then
            out.ias_kmh = math.max(speed_kmh, ias_now)
        end
    end
    return out
end

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix 1
-- -- the user's own direction, plan.md section A "Update rate, not
-- every frame": "many of the flight control calculations (including
-- estimator) don't really need to run every frame... 30Hz would be
-- plenty... interleave calculations so that not everything is
-- calculated in a single frame"). Cheap pre-check, same shape as `est_
-- due` above: due once `law_hz` seconds (DCS model time, never wall
-- clock) have passed since `law_update` itself last ran. `last_t ==
-- nil` means due immediately -- the state right after a fresh `law_
-- init_at_take` (which never calls `law_update` itself, bit-exact) or
-- after any `fc_law = nil` reset, never a stale time from a previous
-- session (every such site also clears `fc_law_last_update_t`, next to
-- `fc_law`).
local function law_due(t, last_t, profile)
    return last_t == nil or (t - last_t) >= (1.0 / profile.law_hz)
end


-- `SIGN`-mapped command value for one axis of a raw captured-arg table
-- (`fc_captured`-shaped); `0.0` when that axis was never captured (any
-- axis with its `FC_AXES_ENABLED` flag off) -- internal law state
-- still needs a number for every axis even when nothing will ever be
-- written for it.
local function axis_command(values, axis)
    local v = values[axis]
    if v == nil then
        return 0.0
    end
    return SIGN[axis] * v
end

-- Command domain <-> law domain (`LAW_DIR`, its own comment). The same
-- function both ways, since every `LAW_DIR` entry is +-1. A take's
-- `law_init_at_take` receives `law_domain(command)`; every write sends
-- `law_domain(law_outputs(...))` -- so the take stays bit-exact (the
-- two flips cancel) while the law's own collective terms point the
-- right way.
local function law_domain(values)
    local out = {}
    for axis, v in pairs(values) do
        out[axis] = (LAW_DIR[axis] or 1.0) * v
    end
    return out
end

-- Mode-1 own state. `fc_mode`: "off" | "taking" | "active" | "armed".
local fc_mode = "off"
local fc_take_seq = nil
local fc_pending_take_seq = nil
local fc_take_origin = nil
local fc_arm_last_t = nil

-- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 1,
-- "who reads it") -- which `desired` stamp (the wire request `seq` that
-- last wrote that part, or `flight_desired`'s own internal-write floor)
-- this module has already applied into `fc_law`. `apply_desired_
-- changes_to_law` below compares `flight_desired.get()`'s own stamps
-- against these every active frame and applies only the parts that
-- changed -- "mode 1 applies desired by stamp" (plan, "Affected
-- modules"). `nil` means "nothing applied yet this activation" (cleared
-- on every mode change away from active, same as `fc_last_command`).
local fc_applied_stamp_hdg = nil
local fc_applied_stamp_alt = nil
local fc_applied_stamp_spd = nil
-- Amendment 16 (plan 1.27 D16-5, breaks), the one law only: the stamp of
-- the height a break itself wrote (`law_break_goal`'s `alt_m`), so the
-- roll-out re-aim (below) only replaces a height goal still the break's
-- own -- a height spoken during the break (a newer stamp) is left alone.
-- Cleared everywhere `fc_applied_stamp_alt` is (take, every `fc_law = nil`,
-- the two stamp resets), and the moment the break itself ends.
local fc_break_stamp_alt = nil

-- The park/unpark edge tracker for the off->armed self-arm clause
-- (Stage 2 review-s12.md Required Fix 2) -- `fc_was_parked` is `is_
-- parked()`'s own raw value from the previous frame, physical state
-- only, never reset by `on_stop`/`reset` (a body-layer restart does not
-- change whether the player is actually parked). `fc_off_armable_
-- since_edge` is the derived "may self-arm from off" window: set true
-- only on a genuine rising edge (`not fc_was_parked and is_parked`)
-- while `fc_mode == "off"`, so a lease that only becomes fresh a few
-- frames after the edge still gets to arm (the ordinary "every park
-- gives him the overlay" case), and cleared on unpark and by `on_stop`/
-- `reset` -- Q6: "after `reset(epoch)` while parked, armed is cleared
-- and nothing re-arms it until the next park edge." Without this, the
-- old level-triggered check (`is_parked == true and fc_mode == "off"`
-- alone) re-armed the instant a fresh lease arrived, even with no
-- unpark/re-park in between, which is exactly what Q6 forbids.
local fc_was_parked = nil
local fc_off_armable_since_edge = false
local fc_release_reason = nil
local fc_refuse_cause = nil
local fc_takeover_mode = nil

-- BL-16 sortie 2026-11-20, `docs/acceptance/2026-11-20-sortie-feedback.
-- md` -- the body-layer process-start reset's own generation counter,
-- echoed on every status line so body-layer can confirm this exact
-- epoch landed. Only ever written by `reset()` below.
local fc_reset_epoch = nil

-- The frozen, captured raw per-axis values (`fc_captured.pitch` etc).
local fc_captured = {}
-- Which capture branch produced `fc_captured` (`resolve_capture_values`'
-- own `source`, or the unpark path's) -- diagnostic only, read by the
-- take's own trace-gated debug line (`debug-2026-11-24b.md`, question 4).
local fc_capture_source = nil
-- The seat `fc_captured` was read from ("pilot"/"operator", nil when
-- unknown) -- the seat whose args the write-bias learner reads back
-- (`learn_write_bias`). Not the camera seat: on the 2026-11-24 data
-- flight the player sat in the operator seat, the operator set read 0
-- throughout and the pilot set carried both the capture and the write.
local fc_capture_seat = nil

-- Per-axis write bias, command domain (`plans/flight-lift-vector/debug-
-- 2026-11-24c.md`, finding 1): `written = intended + bias`, so the
-- actual axis lands where the law means it to. Only axes listed in
-- `flight_profile`'s `write_bias_seed` take part -- today the pedals,
-- whose write lands a near-constant 0.32 left of the command in flight
-- (cause in DCS unknown). Seeded from that table on first use, learnt
-- online while active, kept across takes; cleared only by `on_stop`
-- (mission stop/restart, and `reset(epoch)`, which reuses it).
local fc_write_bias = {}
-- Per-axis "written value steady since" anchor for the learner:
-- `{value, t}`, re-anchored whenever the written value leaves
-- `write_bias_settle_band` of it. Cleared at every take.
local fc_write_bias_anchor = {}

-- Low-speed yaw authority amendment (2026-11-28), section A -- the
-- live-corrected pedal ceiling, `{ positive, negative }`, physical/
-- post-bias command domain (the same domain `p_meas = SIGN.pedals *
-- arg` lives in -- both are measured off the arg). Seeded lazily from
-- `profile.pedal_ceiling_seed_positive`/`_negative` (the stops-off
-- probe reading) the first time either is read; learnt online from the
-- observed pin while active, kept across takes -- the physical stop is
-- a property of the aircraft/mission, not the take, so (unlike `fc_
-- write_bias_anchor`) this is NOT cleared there. Cleared only by `on_
-- stop`/`reset(epoch)`, the same sites `fc_write_bias` itself is.
local fc_pedal_ceiling = {}

-- M0-J (flight 9) capture fixes -- never consulted as an active control
-- source, only snapshotted at a take.
--
-- The pilot set from the last frame `armed` saw `stick_park_raw() >=
-- STOWED_THRESHOLD` -- the unpark-take's own capture source, tracked
-- continuously while armed (reset to `nil` on entering `armed` fresh
-- and on leaving it, so a stale snapshot from a previous park session
-- never survives into the next one -- the same leak class as `fc_goal_*`
-- across a release/re-take, review-m1.md Required Fix 1).
local fc_last_stowed_pilot_capture = nil

-- The most recent captured values read while exactly one seat's axis
-- magnitude was live and the other read idle -- the voice-take capture
-- rule's fallback for a cross-fade in progress (both seats live at
-- once). Tracked every frame regardless of `fc_mode`, since a take can
-- be commanded on any frame.
local fc_last_steady_values = nil
-- Which seat `fc_last_steady_values` came from.
local fc_last_steady_seat = nil

local fc_wobble_parity = false
local fc_last_frame_t = nil

-- The last *pre-wobble* command written per axis (`pitch`/`roll`/
-- `pedals`/`collective`), used both to rate-limit a fresh law output
-- (`OUTPUT_RATE_LIMIT_PER_S`) and to re-issue an unchanged write on a
-- paused/huge-jump frame without re-running the law (plan's own pause
-- row). Reset to `nil` on every mode change away from active (a stale
-- previous session's command must not seed a later rate limit).
local fc_last_command = nil

-- U44: seconds each axis has had a non-finite target in a row (live frames
-- only), so a held output releases the take (`output_hold_axis`). Cleared
-- at every take.
local fc_output_hold_s = {}

local function read_axis(seat, axis)
    local arg = SEAT_ARGS[seat][axis]
    return safe_call(function() return GetDevice(0):get_argument_value(arg) end)
end

-- Testing aid (`plans/flight-lift-vector/debug-2026-11-24b.md`, question
-- 4): the actual cockpit axis args of both seats, as trace text -- the
-- flight trace showed only the *commanded* values, so a pedal that went
-- somewhere other than where the command says could not be seen. Read
-- only when the flight-trace flag is on; never consulted by the law.
local function trace_axis_args()
    local parts = {}
    for _, seat in ipairs({ "pilot", "operator" }) do
        for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
            local v = read_axis(seat, axis)
            parts[#parts + 1] = "a" .. SEAT_ARGS[seat][axis] .. "="
                .. ((type(v) == "number") and string.format("%.4f", v) or "nil")
        end
    end
    return table.concat(parts, " ")
end

-- Sum of |value| across every *enabled* axis for one seat -- the "which
-- seat is actually being touched" signal Decision 25's finding 5 names:
-- the live seat shows non-zero deflection, the idle one centred/zero.
local function axis_magnitude(seat)
    local total = 0.0
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        if enabled then
            local v = read_axis(seat, axis)
            if type(v) == "number" and v == v then
                total = total + math.abs(v)
            end
        end
    end
    return total
end

-- Reads every enabled axis from one seat's arg set. `nil` on any read
-- failure (NaN or a failed `get_argument_value`) -- the caller decides
-- what that means (stay "taking" and retry, or refuse the unpark take).
local function capture_from_seat(seat)
    local values = {}
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        if enabled then
            local v = read_axis(seat, axis)
            if type(v) ~= "number" or v ~= v then
                return nil
            end
            values[axis] = v
        end
    end
    return values
end

-- Updates `fc_last_steady_values` -- called every frame regardless of
-- `fc_mode` (M0-J, flight 9: a take can land on any frame, so the "last
-- steady" snapshot must already be current by then). A seat is
-- "steady" exactly when its own magnitude reads live and the other
-- seat's reads idle -- during an actual cross-fade both read live at
-- once, and this function leaves the previous snapshot alone rather
-- than overwriting it with a now-ambiguous read.
local function update_live_seat_tracking()
    local mag_pilot = axis_magnitude("pilot")
    local mag_operator = axis_magnitude("operator")
    local pilot_live = mag_pilot > LIVE_SEAT_ZERO_EPS
    local operator_live = mag_operator > LIVE_SEAT_ZERO_EPS
    if pilot_live and not operator_live then
        fc_last_steady_values = capture_from_seat("pilot")
        fc_last_steady_seat = "pilot"
    elseif operator_live and not pilot_live then
        fc_last_steady_values = capture_from_seat("operator")
        fc_last_steady_seat = "operator"
    end
end

-- The voice-take capture rule (M0-J, flight 9, correcting Decision 25's
-- own "the player's seat set" wording): the camera seat is not read at
-- all -- the operator set can read all-zero while the player sits
-- there, before an explicit handover, with the pilot set holding the
-- live inputs throughout. Captures whichever seat currently reads live
-- and the other idle; if both read live at once (a cross-fade already
-- in progress), uses the last steady snapshot instead of either set's
-- current, partly-faded values; if neither has ever been steady, falls
-- back to the higher-magnitude seat (the old Decision-25 default) so a
-- take is never refused outright on this account.
--
-- **The player's own seat comes first** (user rule, 2026-11-24, `plans/
-- flight-lift-vector/debug-2026-11-24b.md`: "controls must be read and
-- written from which ever seat player is in"). When `ai_pilot_wheel.
-- player_seat()` knows the seat and that seat's set reads live, it is
-- captured fresh on this frame -- never the other seat, never the last-
-- steady snapshot. The rule above is now only the fallback, for an
-- unknown seat or a player's seat that reads idle (M0-J's explicit-
-- handover state: the player sits there without having requested
-- control, so that set holds no inputs and capturing it would write
-- zeros -- the J1 incident). Returns `values, source, seat`; `source`
-- names the branch taken, for the take's own debug line; `seat` is the
-- set the values came from (the write-bias learner reads it back).
local function resolve_capture_values()
    local seat = nil
    if ai_pilot_wheel ~= nil and ai_pilot_wheel.player_seat ~= nil then
        seat = safe_call(ai_pilot_wheel.player_seat)
    end
    if (seat == "pilot" or seat == "operator") and axis_magnitude(seat) > LIVE_SEAT_ZERO_EPS then
        return capture_from_seat(seat), "player_seat_" .. seat, seat
    end
    local mag_pilot = axis_magnitude("pilot")
    local mag_operator = axis_magnitude("operator")
    local pilot_live = mag_pilot > LIVE_SEAT_ZERO_EPS
    local operator_live = mag_operator > LIVE_SEAT_ZERO_EPS
    if pilot_live and not operator_live then
        return capture_from_seat("pilot"), "live_pilot", "pilot"
    end
    if operator_live and not pilot_live then
        return capture_from_seat("operator"), "live_operator", "operator"
    end
    if fc_last_steady_values ~= nil then
        return fc_last_steady_values, "last_steady", fc_last_steady_seat
    end
    if mag_operator > mag_pilot then
        return capture_from_seat("operator"), "larger_operator", "operator"
    end
    return capture_from_seat("pilot"), "larger_pilot", "pilot"
end

-- Decision 1 REVISED/24's takeover-mode pick, snapshotted once at take
-- (never recomputed -- there is no shaper to keep it current against).
local function snapshot_takeover_mode()
    local _, bank_rad = safe_call(LoGetADIPitchBankYaw)
    if type(bank_rad) ~= "number" then
        return nil
    end
    local bank_deg = math.abs(math.deg(bank_rad))
    if bank_deg < fc_limits.takeover_level_bank_deg then
        return "heading"
    end
    return "turn"
end

-- The unpark-take's own preconditions (Decision 24's "Lua checks the
-- take preconditions itself... because body-layer is a second away"):
-- AGL (on-ground floor), no NaN. Returns `true` or `false, cause`. A
-- failed read fails safe (towards "refuse"): an unreadable AGL reads
-- as "on ground" (cannot confirm altitude, so assume none) -- see
-- `plans/flight-control/implementation.md`.
--
-- BL-16 lift-vector law, Stage LV-1 (U1/U8): **no IAS check any more**
-- -- `too_slow` is gone entirely. A take is accepted at any airspeed
-- from LV-1 on; only on-ground still refuses (plan, section I: "A take
-- is accepted at any airspeed from LV-1 on; only on-ground still
-- refuses").
local function check_unpark_preconditions()
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    if type(agl) ~= "number" or agl ~= agl then
        return false, "on_ground"
    end
    if agl <= fc_limits.on_ground_agl_threshold_m then
        return false, "on_ground"
    end
    -- BL-B154 Stage 8 (plan 1.28 (2)): with no law to fly (the module did
    -- not load, or the profile has no `one_law` block) the take is refused
    -- before any control is captured; there is no second law to fall back to.
    if type(flight_law_one) ~= "table"
        or type(flight_law_one.init_at_take) ~= "function"
        or type(flight_law_one.update) ~= "function"
        or type(flight_law_one.outputs) ~= "function"
        or type(flight_profile.ACTIVE.one_law) ~= "table"
    then
        return false, "no_law"
    end
    return true, nil
end

-- The per-frame envelope check (plan, "Envelope release") -- run only
-- while `fc_mode == "active"`. A failed read is `"nan"`; `"dead"` is
-- reserved for `LoGetSelfData()` itself coming back empty, the
-- established "ownship not healthy" signal this codebase's telemetry
-- feed already relies on (`telemetry.lua`'s own `ok_to_continue` gate) --
-- the closest proxy available to a real weight-on-wheels/death sensor,
-- which does not exist anywhere in this codebase (see `ON_GROUND_AGL_
-- THRESHOLD_M`'s own docstring on body-layer's side for the same gap).
--
-- Takes `measured` -- `read_measured()`'s own result for this frame --
-- instead of reading `LoGetSelfData`/`LoGetIndicatedAirSpeed`/
-- `LoGetADIPitchBankYaw` a second time (perf-m1-m2.md finding 1: both
-- functions independently crossed the Lua->DCS-engine boundary for the
-- same three values, every active frame). `measured.self_data_ok`/
-- `ias_valid`/`bank_valid` are `read_measured`'s own liveness/NaN flags
-- from *before* its fail-soft zeroing -- using `measured.ias_mps`/
-- `bank_deg` directly would silently swallow a bad read as a stale
-- zero instead of this function's own distinct "nan" cause.
--
-- BL-16 lift-vector law, Stage LV-1 (U1/U8): **no low-IAS release any
-- more** -- `ENV_IAS_MARGIN_KMH`/`ENV_HOLD_S`/`fc_env_low_ias_since_t`
-- are gone entirely, along with the hand-back they produced. "Dead"/
-- "nan" are the only remaining release causes; the rotor envelope
-- (Decision 30), retreating-blade-stall margin and VRS cap stay the
-- real protection under load, and the gain schedule `G(V)` is what
-- keeps a slow command gentle rather than refused.
local function check_envelope(t, measured)
    if not measured.self_data_ok then
        return false, "dead"
    end
    if not measured.ias_valid or not measured.bank_valid then
        return false, "nan"
    end
    return true, nil
end

-- Per-axis value-change (always on, from the first write -- Decision 6
-- REVISED), clamped to the `LoSetCommand` range. `command` is already
-- in the sign-mapped domain (`law_outputs`'s own output, or `fc_last_
-- command` re-issued unchanged on a pause/huge-jump frame, `dt=nil`)
-- -- no `SIGN` multiply here any more, M2's law applies it once, at
-- capture (`axis_command`), and carries it through every state field.
-- One flicker parity flip shared by every axis this frame, same
-- reasoning as `sight.lua`'s own `sight_flicker_parity`.
-- A non-finite target holds the previous written value (none yet: the
-- axis is not written): `law_clamp` passes NaN through, so it would
-- otherwise reach `LoSetCommand` (review 2026-12-01, finding 7). How long
-- it has held is counted on live frames (`dt` given) and reset by the
-- first finite target; a paused or take frame leaves the count alone.
local function write_outputs(command, dt)
    fc_wobble_parity = not fc_wobble_parity
    local wobble_sign = 1.0
    if fc_wobble_parity then wobble_sign = -1.0 end
    local d = FLIGHT_WOBBLE * wobble_sign
    local new_last = {}
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        local target = command[axis]
        local prev = fc_last_command and fc_last_command[axis]
        local held = target ~= nil and not law_is_finite(target)
        if dt ~= nil and dt > 0.0 then
            if held then
                fc_output_hold_s[axis] = (fc_output_hold_s[axis] or 0.0) + dt
            else
                fc_output_hold_s[axis] = nil
            end
        end
        if held then
            target = prev
        end
        if target ~= nil then
            local limited = target
            if prev ~= nil and dt ~= nil and dt > 0.0 then
                local max_delta = OUTPUT_RATE_LIMIT_PER_S * dt
                if limited - prev > max_delta then
                    limited = prev + max_delta
                elseif limited - prev < -max_delta then
                    limited = prev - max_delta
                end
            end
            limited = law_clamp(limited, -1.0, 1.0)
            new_last[axis] = limited
            if enabled then
                local value = limited + d
                if value > 1.0 then value = 1.0 end
                if value < -1.0 then value = -1.0 end
                safe_call(function() LoSetCommand(CMD[axis], value) end)
            end
        end
    end
    fc_last_command = new_last
end

-- U44 (2026-12-01, re-review R3), user: "agreed" -- an axis held for a
-- non-finite target longer than `output_hold_release_s` releases the take,
-- instead of holding it while the status reads "active". Returns the first
-- such axis, or nil.
local function output_hold_axis(profile)
    local limit = law_profile_num(profile.output_hold_release_s, 1.0)
    for axis, held_s in pairs(fc_output_hold_s) do
        if held_s > limit then
            return axis
        end
    end
    return nil
end

-- Current telemetry, gathered once per active frame and handed to
-- every `law_*` function identically (the plan's own "measured
-- inputs" table). Every reader fails soft to 0.0/the previous value's
-- own domain default on a bad read -- a control law that stalls on a
-- single missing sample is worse than one that briefly runs on a stale
-- zero (the envelope check, run separately, is what actually stops the
-- override on real trouble).
--
-- `self_data_ok`/`ias_valid`/`bank_valid` are kept alongside the fail-
-- soft values for `check_envelope`'s own use (perf-m1-m2.md finding
-- 1) -- recorded *before* `ias_mps` is zeroed below, since the law's
-- own "stale zero is fine" tolerance and the envelope's own "a bad
-- read means release" are different policies over the same read.
-- `bank_deg` needs no separate capture: a non-finite `bank_rad` stays
-- non-finite through `math.deg` and `bank_valid` (finite, not only a
-- number) releases the envelope on it.
--
-- Every other numeric read is `law_is_finite`-checked (NaN and +-inf)
-- and falls soft like a missing one (review 2026-12-01, finding 7: a NaN
-- pitch and an infinite `w`/`h` passed the old NaN-only checks).
local function read_measured()
    local pitch_rad, bank_rad = safe_call(LoGetADIPitchBankYaw)
    local bank_valid = law_is_finite(bank_rad)
    local pitch_deg = law_is_finite(pitch_rad) and math.deg(pitch_rad) or 0.0
    local bank_deg = (type(bank_rad) == "number") and math.deg(bank_rad) or 0.0
    local self_data = safe_call(LoGetSelfData)
    local self_data_ok = type(self_data) == "table"
    local psi_deg = 0.0
    if self_data_ok and law_is_finite(self_data.Heading) then
        psi_deg = law_wrap360(math.deg(self_data.Heading))
    end
    -- M3 (`plans/flight-lift-vector/plan.md`, section E) -- world x/z
    -- position, needed to project `fc_terrain`'s own world-coordinate
    -- points into along-nose distance each `run_active_frame` call.
    -- `pos_valid = false` (never a fabricated `0, 0`) disarms the
    -- look-ahead the same way `asl_valid = false` does.
    local pos_valid = self_data_ok and type(self_data.Position) == "table"
        and law_is_finite(self_data.Position.x) and law_is_finite(self_data.Position.z)
    local pos_x = pos_valid and self_data.Position.x or 0.0
    local pos_z = pos_valid and self_data.Position.z or 0.0
    -- Debug 2026-11-29 (sortie-3 batch, VRS-by-IAS keying): `law_is_
    -- finite` (NaN AND +-inf, not just the hand-rolled NaN check this
    -- used to be) plus a non-negative floor -- `law_update`'s VRS guard
    -- now reads this value directly (`ias_kmh`), and "sane values,
    -- always" (root `CLAUDE.md`) means the one IAS reading feeding a
    -- safety cap must itself be sane near zero, not only non-NaN.
    local ias_mps = safe_call(LoGetIndicatedAirSpeed)
    local ias_valid = law_is_finite(ias_mps) and ias_mps >= 0.0
    if not ias_valid then ias_mps = 0.0 end
    local v_t_mps = safe_call(LoGetTrueAirSpeed)
    if not law_is_finite(v_t_mps) then v_t_mps = ias_mps end
    local w_mps = safe_call(LoGetVerticalVelocity)
    local w_valid = law_is_finite(w_mps)
    if not w_valid then w_mps = 0.0 end
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local radar_dist, radar_valid = safe_call(LoGetRadarAltimeter)
    local h_m = agl
    if radar_valid and law_is_finite(radar_dist) then h_m = radar_dist end
    local h_valid = law_is_finite(h_m)
    if not h_valid then h_m = 0.0 end
    -- M3 (`plans/flight-lift-vector/plan.md`, section E): `asl_valid`
    -- tells the law whether `asl_m` is a genuine ASL read this frame or
    -- the AGL fallback below -- the look-ahead needs the real datum
    -- (`A` in its own `w_i` formula) and must not run against a value
    -- that is silently the wrong one (today a failed ASL read falls
    -- back to AGL, the wrong frame for comparing against `land.
    -- getHeight`'s ASL-referenced terrain heights).
    local asl_m = safe_call(LoGetAltitudeAboveSeaLevel)
    local asl_valid = law_is_finite(asl_m)
    if not asl_valid then asl_m = h_m end
    local ang = safe_call(LoGetAngularVelocity)
    local p_deg_s, q_deg_s, r_deg_s = 0.0, 0.0, 0.0
    if type(ang) == "table" then
        -- M0-A (`aircraft-layer/research/2026-11-18-bl16-m0-flight-
        -- axes-findings.md`): x is roll rate (+correlates with d(bank)/
        -- dt directly), z is pitch rate (+correlates with d(pitch)/
        -- dt), y is yaw rate "positive when heading decreases" -- so
        -- the heading-rate sign is the negative of the raw y reading.
        if law_is_finite(ang.x) then p_deg_s = math.deg(ang.x) end
        if law_is_finite(ang.z) then q_deg_s = math.deg(ang.z) end
        if law_is_finite(ang.y) then r_deg_s = -math.deg(ang.y) end
    end
    -- Decision 28's rotor RPM seam. `rotor_rpm_valid = false` (a
    -- failed `arg_proxy` read) does not release the envelope -- it
    -- fails soft to the dummy value, same posture as every other
    -- `read_measured()` field; `law_update`'s own guards just read
    -- `rotor_rpm_pct` and never look at `rotor_rpm_valid` at all.
    local rotor_rpm_pct, rotor_rpm_valid = read_rotor_rpm_pct()
    -- LV-1 amendment, section C -- read every active frame, same
    -- cadence as the rotor-RPM read above; `law_update`'s own schedule
    -- just reads `engine_rpm_pct` and never looks at `engine_rpm_valid`
    -- (same fail-soft posture as every other field here).
    local engine_rpm_pct, engine_rpm_valid = read_engine_rpm_pct()
    -- BL-B154 (`plans/flight-law-one-law/plan.md`, 1.14 (3)): sideslip, deg,
    -- + with the speed vector right of the nose (the trace's `aoss`). Only
    -- the one law reads it; non-finite is missing, never "no sideslip".
    local sideslip_deg = safe_call(LoGetAngleOfSideSlip)
    local sideslip_valid = law_is_finite(sideslip_deg)
    if not sideslip_valid then sideslip_deg = nil end
    return {
        pitch_deg = pitch_deg,
        bank_deg = bank_deg,
        psi_deg = psi_deg,
        ias_mps = ias_mps,
        v_t_mps = v_t_mps,
        w_mps = w_mps,
        h_m = h_m,
        asl_m = asl_m,
        asl_valid = asl_valid,
        pos_x = pos_x,
        pos_z = pos_z,
        pos_valid = pos_valid,
        p_deg_s = p_deg_s,
        q_deg_s = q_deg_s,
        r_deg_s = r_deg_s,
        self_data_ok = self_data_ok,
        ias_valid = ias_valid,
        bank_valid = bank_valid,
        rotor_rpm_pct = rotor_rpm_pct,
        rotor_rpm_valid = rotor_rpm_valid,
        engine_rpm_pct = engine_rpm_pct,
        engine_rpm_valid = engine_rpm_valid,
        -- BL-16 sortie 2026-11-20 (`plans/flight-control/debug.md`) --
        -- `law_update`'s own pedal step reads this to decide whether
        -- the collective-coupling feedforward is meaningful: `FC_AXES_
        -- ENABLED` is a module-level local the law's own pure
        -- functions never read directly (module docstring, "pure
        -- functions over a state table"), so it rides in on `measured`
        -- instead, the same way every other config-derived fact this
        -- loop needs reaches the law.
        collective_enabled = FC_AXES_ENABLED.collective,
        -- BL-B154 (`plans/flight-law-one-law/plan.md`, 1.1): which of the
        -- fail-soft zeros above were real reads. Today's law reads none of
        -- these; the one law treats a `false` as a missing signal.
        pitch_valid = law_is_finite(pitch_rad),
        w_valid = w_valid,
        h_valid = h_valid,
        p_valid = type(ang) == "table" and law_is_finite(ang.x),
        q_valid = type(ang) == "table" and law_is_finite(ang.z),
        r_valid = type(ang) == "table" and law_is_finite(ang.y),
        sideslip_deg = sideslip_deg,
        sideslip_valid = sideslip_valid,
    }
end

-- ============================================================
-- BL-16 lift-vector law, Stage LV-0 (`plans/flight-lift-vector/
-- plan.md`, section A): the estimator. Runs every frame, in every
-- mode (warm at a take), gated internally to `profile.law_hz` on DCS
-- model time (never wall clock -- user, 2026-11-20: "DCS may be paused
-- by user"). Lives OUTSIDE `fc_law` -- reset by a model-time gap,
-- `on_stop`/`reset`, and the first sample, never by a mode change.
-- Nothing in `law_*` reads its output yet (LV-1's own job) -- it only
-- writes the new `fc_est_*` status fields and the per-frame trace, so
-- it cannot change today's flying behaviour (the "shadow" half of
-- LV-0's "instruments and shadow").
--
-- **Mutates its own state table in place, unlike `law_*`'s "always
-- return a new state" convention** -- a deliberate departure: the ring
-- buffers below are fixed-size, preallocated arrays, and a `law_*`-
-- style full copy every tick would itself be the O(window) allocation
-- this design exists to avoid (perf-plan-review: "ring buffers are
-- fixed size, preallocated once... never a per-frame `table.insert`").
-- Tests call `est_sample`/`est_ring_*` repeatedly on one state table
-- and read the fields back after each call.
-- ============================================================

-- Ring capacity: generous headroom over any window this profile uses
-- today (`w_v_s`/`w_a_s`/`w_a2_s`/`w_b` are all <= 0.2 s; at `law_hz`
-- = 30 that is <= 6 samples) -- fixed, never resized, so a later
-- profile change within this bound needs no code change.
local EST_RING_CAPACITY = 64

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix
-- 2; `review-lv0.md`'s own "re-check before LV-1 closes the loop on
-- it"). `est_ring_push`'s own `rt = t - ring.t0` grows unboundedly
-- across a long session (`ring.t0` rebases once, at the ring's first
-- sample since the last reset, never again) -- the least-squares
-- denominator `n*sum_t2 - sum_t*sum_t` is mathematically shift-
-- invariant, but the two terms being subtracted both grow as
-- `O((n*rt)^2)` while the true difference stays `O(n*window_s^2)`, so
-- floating-point cancellation error in the slope grows with session
-- length. Periodically re-basing `rt` back to a small value (rather
-- than a one-time rebase at start) keeps that error bounded
-- indefinitely instead of merely small at today's realistic sortie
-- lengths -- see the long-run test (`test_flight_control_estimator.py`,
-- `TestRingRebasing`) this interval is sized against.
local EST_RING_REBASE_INTERVAL_S = 600.0

-- A fixed-size ring buffer of (t, value) samples plus the incremental
-- least-squares sums (sum_t, sum_t2, sum_v, sum_tv) that let
-- `est_ring_slope`/`est_ring_mean` read the current window's slope/
-- mean in O(1), without ever refitting over the stored samples.
local function est_ring_new()
    local t_arr, v_arr = {}, {}
    for i = 1, EST_RING_CAPACITY do
        t_arr[i] = 0.0
        v_arr[i] = 0.0
    end
    return {
        t = t_arr, v = v_arr, head = 0, count = 0,
        sum_t = 0.0, sum_t2 = 0.0, sum_v = 0.0, sum_tv = 0.0, t0 = nil,
    }
end

-- Re-primes a ring from empty -- used on a `dt > DT_CAP` gap, the
-- first sample ever, and `on_stop`/`reset` (plan, "Reset/priming": "a
-- stall must never produce an acceleration spike").
local function est_ring_reset(ring)
    ring.head = 0
    ring.count = 0
    ring.sum_t = 0.0
    ring.sum_t2 = 0.0
    ring.sum_v = 0.0
    ring.sum_tv = 0.0
    ring.t0 = nil
end

-- Shifts every live sample's own stored `rt` by `-shift` and
-- recomputes the incremental least-squares sums directly from those
-- samples (at most `EST_RING_CAPACITY`, in practice a handful) rather
-- than carrying the cancellation error forward -- the one place this
-- ring ever revisits stored samples instead of only adding/evicting at
-- the edges (`EST_RING_REBASE_INTERVAL_S`'s own declaration comment,
-- required fix 2). `sum_v`/`count`/`head`/the stored `v` values are
-- untouched -- a time shift, never a value change.
local function est_ring_rebase(ring, shift)
    ring.sum_t, ring.sum_t2, ring.sum_tv = 0.0, 0.0, 0.0
    for back = 0, ring.count - 1 do
        local idx = ((ring.head - back - 1) % EST_RING_CAPACITY) + 1
        local new_t = ring.t[idx] - shift
        ring.t[idx] = new_t
        ring.sum_t = ring.sum_t + new_t
        ring.sum_t2 = ring.sum_t2 + new_t * new_t
        ring.sum_tv = ring.sum_tv + new_t * ring.v[idx]
    end
    ring.t0 = ring.t0 + shift
end

-- Pushes one (t, value) sample and evicts whatever has aged out of
-- `window_s`, updating the incremental sums in O(1) amortized (add the
-- newest sample, subtract each sample that ages out this call -- never
-- a refit over the stored window). `ring.t0` rebases timestamps to the
-- ring's first sample since the last reset AND periodically thereafter
-- (`EST_RING_REBASE_INTERVAL_S`, required fix 2) -- the one-time rebase
-- alone removes only the absolute model-time offset, so `rt` would
-- still grow unboundedly over a long session; the periodic rebase below
-- keeps it bounded to at most one interval's worth, keeping the slope's
-- cancellation error bounded for the life of a session rather than
-- merely small at today's realistic sortie lengths.
local function est_ring_push(ring, t, value, window_s)
    if ring.t0 == nil then
        ring.t0 = t
    end
    local rt = t - ring.t0
    if rt > EST_RING_REBASE_INTERVAL_S then
        est_ring_rebase(ring, rt)
        rt = t - ring.t0
    end
    ring.head = (ring.head % EST_RING_CAPACITY) + 1
    ring.t[ring.head] = rt
    ring.v[ring.head] = value
    ring.count = math.min(ring.count + 1, EST_RING_CAPACITY)
    ring.sum_t = ring.sum_t + rt
    ring.sum_t2 = ring.sum_t2 + rt * rt
    ring.sum_v = ring.sum_v + value
    ring.sum_tv = ring.sum_tv + rt * value

    while ring.count > 1 do
        -- The oldest live sample sits `count - 1` slots behind `head`
        -- (`head` itself, 0 back, is the newest): index =
        -- `((head - 1 - (count - 1)) % CAPACITY) + 1`, i.e.
        -- `((head - count) % CAPACITY) + 1`.
        local oldest_idx = ((ring.head - ring.count) % EST_RING_CAPACITY) + 1
        local oldest_t = ring.t[oldest_idx]
        if rt - oldest_t <= window_s then
            break
        end
        ring.sum_t = ring.sum_t - oldest_t
        ring.sum_t2 = ring.sum_t2 - oldest_t * oldest_t
        ring.sum_v = ring.sum_v - ring.v[oldest_idx]
        ring.sum_tv = ring.sum_tv - oldest_t * ring.v[oldest_idx]
        ring.count = ring.count - 1
    end
end

-- Least-squares slope (dv/dt) of the ring's current window -- 0.0 with
-- fewer than 2 samples or a degenerate (zero-span) window.
local function est_ring_slope(ring)
    if ring.count < 2 then
        return 0.0
    end
    local n = ring.count
    local denom = n * ring.sum_t2 - ring.sum_t * ring.sum_t
    if denom == 0.0 then
        return 0.0
    end
    return (n * ring.sum_tv - ring.sum_t * ring.sum_v) / denom
end

-- Running mean of the ring's current window -- 0.0 with no samples.
local function est_ring_mean(ring)
    if ring.count < 1 then
        return 0.0
    end
    return ring.sum_v / ring.count
end

-- Debug-2026-11-23 (`plans/flight-lift-vector/debug-2026-11-23.md`,
-- problem 2b): a ring with fewer than two samples, or two samples
-- sharing the identical timestamp (`est_ring_slope`'s own
-- `denom == 0.0` guard -- the live LV-0 sortie trace showed exactly
-- this: `v` reading precisely 0.000 on all three axes for one sample,
-- mid-flight, while the raw `LoGetVectorVelocity` channel stayed
-- smooth), is not "the velocity/acceleration is zero" -- it is "not
-- known yet". Deliberately **not** a full-window-span check: that was
-- tried and found to turn problem 2a's gradual least-squares warm-up
-- (already converging smoothly from sample 2 onward) into a worse,
-- single-step jump once the span threshold was finally crossed. Only
-- the genuinely degenerate (duplicate-timestamp) case is withheld
-- here; the ordinary short-window convergence at a reset/mission
-- start is left to the least-squares fit itself, which already damps
-- it (plan, section A: "Total lag about 0.15-0.2s", an accepted
-- warm-up, not a defect this debugger pass can remove without
-- reseeding `v` from a getter that returns it directly -- see the
-- debug report's "not fixed" note on problem 2a).
local function est_ring_primed(ring)
    if ring.count < 2 then
        return false
    end
    local n = ring.count
    local denom = n * ring.sum_t2 - ring.sum_t * ring.sum_t
    return denom ~= 0.0
end

local function est_ring_update_slope(ring, t, value, window_s)
    est_ring_push(ring, t, value, window_s)
    return est_ring_slope(ring)
end

local function est_ring_update_mean(ring, t, value, window_s)
    est_ring_push(ring, t, value, window_s)
    return est_ring_mean(ring)
end

-- Standard kinematic Euler-rate transform from body rates (deg/s,
-- `p`/`q`/`r` already in the project's own roll/pitch/yaw convention --
-- `read_measured()`'s own `p_deg_s`/`q_deg_s`/`r_deg_s`) and attitude
-- (deg) -- the rates an attitude indicator would show, as opposed to
-- the body rates a rate gyro reads, which differ whenever the aircraft
-- is banked (plan's own worked example: a steady 60 deg bank turn
-- reads `q ~= psi_dot*sin(phi)` in body rates, `~= 0` in Euler rates --
-- `TestEulerRateTransform` below pins exactly this). The `cos(theta)`
-- division (near-vertical pitch) is guarded the same fail-soft way the
-- rest of this module guards divisions -- returns `0.0` for `psi_dot`
-- rather than a NaN/inf blow-up.
local function est_euler_rates(p_deg_s, q_deg_s, r_deg_s, phi_deg, theta_deg)
    local p = math.rad(p_deg_s)
    local q = math.rad(q_deg_s)
    local r = math.rad(r_deg_s)
    local phi = math.rad(phi_deg)
    local theta = math.rad(theta_deg)
    local cos_theta = math.cos(theta)
    local tan_theta = math.tan(theta)
    local phi_dot = p + q * math.sin(phi) * tan_theta + r * math.cos(phi) * tan_theta
    local theta_dot = q * math.cos(phi) - r * math.sin(phi)
    local psi_dot = 0.0
    if math.abs(cos_theta) > 1e-3 then
        psi_dot = (q * math.sin(phi) + r * math.cos(phi)) / cos_theta
    end
    return math.deg(phi_dot), math.deg(theta_dot), math.deg(psi_dot)
end

-- Module-level estimator state -- lives for the whole Lua session, not
-- reset by a mode change (it runs in every mode). `est_reset` (below)
-- is the only thing that re-primes it.
local fc_est = {
    sample_t = nil,
    last_law_t = nil,
    rings = {
        pos_n = est_ring_new(), pos_u = est_ring_new(), pos_e = est_ring_new(),
        vec_n = est_ring_new(), vec_u = est_ring_new(), vec_e = est_ring_new(),
        acc1_n = est_ring_new(), acc1_u = est_ring_new(), acc1_e = est_ring_new(),
        acc2_n = est_ring_new(), acc2_u = est_ring_new(), acc2_e = est_ring_new(),
        ball = est_ring_new(),
        -- LV-1 amendment, section A -- the averaged bank, same window
        -- as the velocity rings (`w_v_s`, reused per the plan's own
        -- "reuse the existing velocity window's time constant" rather
        -- than inventing a second one).
        bank = est_ring_new(),
    },
    v = { n = 0.0, u = 0.0, e = 0.0 },
    v_unselected = { n = 0.0, u = 0.0, e = 0.0 },
    a = { n = 0.0, u = 0.0, e = 0.0, f = 0.0, r = 0.0 },
    euler = { phi_dot = 0.0, theta_dot = 0.0, psi_dot = 0.0 },
    ball = 0.0,
    phi_bar = 0.0,
    v_g = 0.0, v_g_f = 0.0, v_g_r = 0.0,
    lambda = 0.0,
    -- BL-16 lift-vector law, Stage LV-1 (plan, section A: "the law must
    -- not feed un-primed values... if the estimator is not primed, the
    -- law holds its last outputs / does not act on derivatives") --
    -- `true` once both the velocity and acceleration rings have a real
    -- (non-degenerate) window, set at the end of `est_sample`. `run_
    -- active_frame` reads this before calling `law_update`.
    primed = false,
}

-- Re-primes every ring and derived field -- `dt > DT_CAP` (pause,
-- stall), `on_stop`/`reset`, and the first sample ever (Co-moving
-- Fields: "estimator ring buffers and running averages... re-primed
-- from the current sample; next `a` is finite and near zero").
local function est_reset(est)
    est.sample_t = nil
    est.last_law_t = nil
    for _, ring in pairs(est.rings) do
        est_ring_reset(ring)
    end
    est.v = { n = 0.0, u = 0.0, e = 0.0 }
    est.v_unselected = { n = 0.0, u = 0.0, e = 0.0 }
    est.a = { n = 0.0, u = 0.0, e = 0.0, f = 0.0, r = 0.0 }
    est.euler = { phi_dot = 0.0, theta_dot = 0.0, psi_dot = 0.0 }
    est.ball = 0.0
    est.phi_bar = 0.0
    est.v_g = 0.0
    est.v_g_f = 0.0
    est.v_g_r = 0.0
    -- LV-3 amendment, section A -- `nil` (never a fabricated `0.0`,
    -- which used to read as "hover" the instant the estimator reset).
    -- Every `law_*` function reads `measured.lambda or 1.0` (the
    -- forward law) until the estimator primes and this is overwritten.
    est.lambda = nil
    est.primed = false
    -- BL-B154 Stage 0: the added signals start again from "missing".
    est.sig = nil
end

-- Cheap pre-check, no `LoGet*` reads -- the caller (`run_flight_
-- control`) calls this BEFORE `read_estimator_raw` so an off-due frame
-- (most of them, at ~140 Hz DCS frames against `law_hz`'s 30) never
-- even builds the raw-reading table (perf-plan-review: "gate the
-- read, not only the use").
local function est_due(est, t, profile)
    return est.last_law_t == nil or (t - est.last_law_t) >= (1.0 / profile.law_hz)
end

-- Separate from `core.lua`'s own `aircraft_layer_debug.flag`/`DEBUG`
-- -- the plan names a distinct flag for this per-frame trace
-- (`aircraft_layer_flight_debug.flag` -> `aircraft_layer_flight_
-- trace.log`), checked far more often than the general debug log.
-- Wrapped in a bare `pcall` (not `core.lua`'s own `safe_call` global --
-- this line runs at module-load time, before `safe_call` is guaranteed
-- to exist as a global in every harness that loads this file whole,
-- e.g. the toy-plant suite, which never mocks a single DCS/cross-
-- module global by design) so a test harness with no `lfs` global
-- never crashes at load time -- `lfs` always exists inside a real DCS
-- process. `pcall` only catches an error raised *inside* the function
-- it is given, and `lfs.writedir()` is evaluated as part of building
-- that function's body here, not as a bare top-level expression, so
-- the index-of-nil error (if any) happens inside the pcall, not
-- before it. Checked once at load time, not per-frame, same posture
-- as `DEBUG`.
local flight_trace_ok, flight_trace_check = pcall(function()
    local f = io.open(lfs.writedir() .. "Scripts\\aircraft_layer_flight_debug.flag", "r")
    if f == nil then
        return false
    end
    f:close()
    return true
end)
local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true
-- Debug API (`debug_api.lua`, testing aid, 2026-12-04): its flag turns the
-- trace on too, so the trace can be read over the LAN; the log file is
-- still written only with the trace flag above.
local FLIGHT_TRACE_FILE = FLIGHT_TRACE_ENABLED
if debug_api ~= nil and debug_api.ENABLED == true then
    FLIGHT_TRACE_ENABLED = true
end


local flight_trace_file = nil

local function flight_trace_log(line)
    if not FLIGHT_TRACE_ENABLED then
        return
    end
    if debug_api ~= nil then
        safe_call(function() debug_api.forward_trace(line) end)
    end
    if not FLIGHT_TRACE_FILE then
        return
    end
    if flight_trace_file == nil then
        local ok, f = pcall(io.open, lfs.writedir() .. "Logs\\aircraft_layer_flight_trace.log", "a")
        if not ok or f == nil then
            return
        end
        flight_trace_file = f
    end
    flight_trace_file:write(line .. "\n")
    flight_trace_file:flush()
end

-- Every `LoGet*` read the estimator needs for one step -- called only
-- when `est_due` says a step is actually due, so an off-due frame
-- costs nothing here. `velocity_source` decides whether the vector-
-- velocity getter is read at all; the trace flag (not passed in,
-- `FLIGHT_TRACE_ENABLED` is a module-level local, same as every other
-- trace-gated read in this function) decides whether the *other*
-- source, and the logged-only channels, are read too (perf-plan-
-- review: the unselected source and the logged-only channels must not
-- cost a read forever once LV-0 settles `velocity_source`).
local function read_estimator_raw(t, velocity_source)
    local self_data = safe_call(LoGetSelfData)
    local pos_n, pos_u, pos_e = 0.0, 0.0, 0.0
    local psi_deg = 0.0
    -- Debug-2026-11-23 (`plans/flight-lift-vector/debug-2026-11-23.md`,
    -- problem 2, "not fixed" note turned up during the retest): the
    -- retest trace shows the aircraft departing controlled flight and
    -- being destroyed around t=115s (`phidot` running away to 536 deg/s,
    -- then `LoGetVectorVelocity` turning `nil`); a few frames later
    -- `LoGetSelfData` itself stops returning a valid `Position` too, and
    -- without this flag the `0.0, 0.0, 0.0` fallback above was fed into
    -- the position ring as if it were a real sample -- against ~115s of
    -- real accumulated position, that reads as a multi-million-m/s^2
    -- "velocity", not the finite-near-zero value a priming gap gives.
    -- `pos_valid` lets `est_sample` tell "no information this frame"
    -- apart from "the aircraft is genuinely at the origin".
    local pos_valid = false
    if type(self_data) == "table" then
        if type(self_data.Position) == "table" then
            local p = self_data.Position
            if law_is_finite(p.x) and law_is_finite(p.y) and law_is_finite(p.z) then
                pos_n, pos_u, pos_e = p.x, p.y, p.z
                pos_valid = true
            end
        end
        if law_is_finite(self_data.Heading) then
            psi_deg = law_wrap360(math.deg(self_data.Heading))
        end
    end
    local pitch_rad, bank_rad = safe_call(LoGetADIPitchBankYaw)
    local theta_deg = law_is_finite(pitch_rad) and math.deg(pitch_rad) or 0.0
    local phi_deg = law_is_finite(bank_rad) and math.deg(bank_rad) or 0.0
    local ang = safe_call(LoGetAngularVelocity)
    local p_deg_s, q_deg_s, r_deg_s = 0.0, 0.0, 0.0
    if type(ang) == "table" then
        if law_is_finite(ang.x) then p_deg_s = math.deg(ang.x) end
        if law_is_finite(ang.z) then q_deg_s = math.deg(ang.z) end
        if law_is_finite(ang.y) then r_deg_s = -math.deg(ang.y) end
    end
    local ball_raw = safe_call(function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.pilot) end)
    if not law_is_finite(ball_raw) then
        ball_raw = nil
    end

    local raw = {
        pos_n = pos_n, pos_u = pos_u, pos_e = pos_e, pos_valid = pos_valid,
        psi_deg = psi_deg, phi_deg = phi_deg, theta_deg = theta_deg,
        p_deg_s = p_deg_s, q_deg_s = q_deg_s, r_deg_s = r_deg_s,
        ball_raw = ball_raw,
        vec_n = nil, vec_u = nil, vec_e = nil,
    }

    if velocity_source == "vector" or FLIGHT_TRACE_ENABLED then
        local vv = safe_call(LoGetVectorVelocity)
        -- All three or none: `est_sample` takes the vector once `vec_n`
        -- is set and pushes `vec_u`/`vec_e` into ring sums, where a nil
        -- raises and a NaN stays until the estimator next resets.
        if type(vv) == "table" and law_is_finite(vv.x) and law_is_finite(vv.y)
            and law_is_finite(vv.z)
        then
            raw.vec_n, raw.vec_u, raw.vec_e = vv.x, vv.y, vv.z
        end
    end

    -- BL-B154 Stage 0 (`plans/flight-law-one-law/plan.md`, 1.1): the
    -- inputs of the estimator's added signals (`flight_signals.lua`),
    -- read every step in every mode. `LoGetAccelerationUnits`'s return
    -- shape is undocumented (`Sim_ControlAPI.md` lists the name with no
    -- args/results); read defensively, expecting an `{x,y,z}` table -- a
    -- wrong guess shows up as a missing signal, never a crash. The RPM
    -- reads carry their validity, so a stand-in value is never a sample.
    -- The control positions are the seat being flown, in the command
    -- domain (`SIGN * arg`), comparable with what is written.
    raw.ang_ok = type(ang) == "table"
    local accel_units = safe_call(LoGetAccelerationUnits)
    if type(accel_units) == "table" then
        raw.accel_units_x = accel_units.x
        raw.accel_units_y = accel_units.y
        raw.accel_units_z = accel_units.z
    end
    raw.aoa = safe_call(LoGetAngleOfAttack)
    raw.rotor_rpm_pct, raw.rotor_rpm_valid = read_rotor_rpm_pct()
    raw.engine_rpm_pct, raw.engine_rpm_valid = read_engine_rpm_pct()
    local ctl_seat = (fc_mode == "active" and fc_capture_seat) or fc_last_steady_seat or "pilot"
    for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
        local arg = read_axis(ctl_seat, axis)
        if law_is_finite(arg) then
            raw["ctl_" .. axis] = SIGN[axis] * arg
        end
    end

    -- Logged only, trace-gated: nothing reads these but the trace.
    if FLIGHT_TRACE_ENABLED then
        raw.aoss = safe_call(LoGetAngleOfSideSlip)
        -- LV-1 amendment, section C correction box ("log args 40, 41,
        -- 42 (and 838/839/845) in the flight trace so that flight can
        -- calibrate them"): the raw args, beside the calibrated reads.
        raw.eng_rpm_40 = safe_call(function() return GetDevice(0):get_argument_value(40) end)
        raw.eng_rpm_41 = safe_call(function() return GetDevice(0):get_argument_value(41) end)
        raw.eng_rpm_838 = safe_call(function() return GetDevice(0):get_argument_value(838) end)
        raw.eng_rpm_839 = safe_call(function() return GetDevice(0):get_argument_value(839) end)
        raw.rotor_rpm_42 = safe_call(function() return GetDevice(0):get_argument_value(42) end)
        raw.rotor_rpm_845 = safe_call(function() return GetDevice(0):get_argument_value(845) end)
        -- BL-B154 Stage 0: what a hand-flown flight needs and the law's
        -- own fields leave `nil` while off (the approach of the BL-B150
        -- reference-flight trace, `chore/ref-flight-telemetry`).
        raw.m_ias = safe_call(LoGetIndicatedAirSpeed)
        raw.m_tas = safe_call(LoGetTrueAirSpeed)
        raw.m_agl = safe_call(LoGetAltitudeAboveGroundLevel)
    end

    return raw
end

-- Debug-2026-11-24 (`plans/flight-lift-vector/debug-2026-11-24.md`): the
-- 2026-11-24 sortie's own trace carried no law internals at all (`mode`,
-- `phi_d`/`theta_d`, `t_r`/`t_p`/`t_y`, `turn_coord_pedal`, `u_c`/
-- `u_c_rate`, `r_d`, `a_r_d`/`a_f_d`/`a_u_d`, `phi_i`/`theta_i`, the
-- written axis values) -- "which loop drives it cannot be read from
-- these logs" was the sortie report's own finding. `law`/`last_command`
-- are `nil` whenever `fc_mode ~= "active"` (no take yet this session) --
-- every added field prints `"nil"` via `tostring` rather than erroring.
-- `out_pitch`/`out_roll`/`out_pedals`/`out_collective` are `last_
-- command` (`fc_last_command`, write/command domain -- what `write_
-- outputs` is about to send to `LoSetCommand`, before the per-frame
-- wobble), never the law domain `t_p`/`u_pitch` reason in; `out_pitch`
-- positive is nose UP (arg 1100, `SIGN.pitch = 1.0`) -- the `LAW_DIR.
-- pitch = -1` fix this read drove was itself reverted 2026-11-24 by the
-- third re-fly (module header above).
local function format_trace_line(t, est, raw, law, mode, last_command)
    local l = law or {}
    local c = last_command or {}
    local line = string.format(
        "t=%.3f v_n=%.3f v_u=%.3f v_e=%.3f a_f=%.4f a_r=%.4f a_u=%.4f vg=%.3f vgf=%.3f vgr=%.3f "
        .. "phidot=%.3f thetadot=%.3f psidot=%.3f ball=%.4f lambda=%.3f "
        .. "vec_n=%s vec_u=%s vec_e=%s au_x=%s au_y=%s au_z=%s aoa=%s aoss=%s "
        .. "mode=%s phi_d=%s bank=%.3f theta_d=%s pitch=%.3f t_r=%s t_p=%s t_y=%s "
        .. "turn_coord_pedal=%s u_c=%s u_c_rate=%s r_d=%s a_f_d=%s a_r_d=%s a_u_d=%s "
        .. "phi_i=%s theta_i=%s out_pitch=%s out_roll=%s out_pedals=%s out_collective=%s "
        .. "phi_bar=%.3f bank_hold=%s eng40=%s eng41=%s eng838=%s eng839=%s rot42=%s rot845=%s "
        -- Debug 2026-11-29 (defect 6): the label order below now
        -- matches the argument order further down (`p_ceil+`/`p_ceil-
        -- `/`pedal_total`/`pedal_binding`/`a_ref_pedal`, THEN `terrain_
        -- return`/`terrain_w_floor`) -- it used to list the terrain
        -- pair first while the args passed the pedal block first, so
        -- seven labels printed the wrong value (verified against the
        -- 2026-11-29 sortie trace, which is why its own analysis had
        -- to apply a correction table before reading it).
        .. "v_ref=%s h_ref=%s w_ref=%s "
        .. "p_ceil+=%s p_ceil-=%s pedal_total=%s pedal_binding=%s a_ref_pedal=%s "
        .. "terrain_return=%s terrain_w_floor=%s "
        .. "floor_binding=%s terrain_routine=%s ias=%s "
        -- "Fly it like the pilot" (2026-11-30) -- new fields appended at
        -- the END of the line (after `ias=`), so an existing parser
        -- keeps working. Items 2/C(a), 3(b), 4 respectively.
        .. "stick_ff_rate=%s pedal_speed_ff=%s w_yaw=%s "
        .. "vff_target=%s u_c_vff=%s vff_gate=%s "
        -- Debug 2026-11-30 (sortie 12) -- appended at the END again:
        -- measured AGL, the protective terrain flag (Cause A had to be
        -- inferred from four side effects), measured load factor and
        -- the ball's load-factor weight.
        .. "h_m=%s terrain_binding=%s n_meas=%s ball_w=%s "
        -- Sortie 12 design batch, item 7 -- appended at the END again.
        -- `nil` until the item that sets a field is built.
        .. "alt_goal_m=%s alt_ref=%s speed_goal=%s a_u_goal_s=%s dv_ref=%s "
        .. "shortfall=%s shortfall_src=%s "
        .. "ped_ball_p=%s ped_ball_i=%s ped_ff=%s ped_yaw_damp=%s "
        .. "routine_v=%s w_target=%s power_limited=%s accel_scale=%s "
        .. "sink_wall=%s uc_floor=%s "
        .. "speed_i_rate=%s speed_i_frozen=%s "
        .. "tf_mode=%s tf_offset=%s "
        -- Testing aid U40(b), appended at the END: the calibration's phase
        -- and the collective trim it stepped from (nil unless armed).
        .. "cal_phase=%s cal_trim=%s "
        -- Sortie 14 design pass, item 1, appended at the END: the ground's rise rate the
        -- routine early climb flies (`terrain_routine=` above reads it as `w_tf > 0`).
        .. "w_tf=%s "
        -- BL-B150 Stage 1, appended at the END: the three states, the two
        -- stick coefficients and the raise lag in use, and the lever rate
        -- the law asked for (`u_c_rate=` above is how the lever moved).
        .. "stick_lead=%s stick_trim_pending=%s u_c_lag=%s "
        .. "k_stick_stay=%s k_stick_fade=%s u_c_lag_s=%s u_c_rate_want=%s",
        t, est.v.n, est.v.u, est.v.e, est.a.f, est.a.r, est.a.u, est.v_g, est.v_g_f, est.v_g_r,
        est.euler.phi_dot, est.euler.theta_dot, est.euler.psi_dot, est.ball, est.lambda,
        tostring(raw.vec_n), tostring(raw.vec_u), tostring(raw.vec_e),
        tostring(raw.accel_units_x), tostring(raw.accel_units_y), tostring(raw.accel_units_z),
        tostring(raw.aoa), tostring(raw.aoss),
        tostring(mode), tostring(l.phi_d), raw.phi_deg, tostring(l.theta_d), raw.theta_deg,
        tostring(l.t_r), tostring(l.t_p), tostring(l.t_y),
        tostring(l.turn_coord_pedal), tostring(l.u_c), tostring(l.dbg_u_c_rate),
        tostring(l.dbg_r_d), tostring(l.dbg_a_f_d), tostring(l.dbg_a_r_d), tostring(l.dbg_a_u_d),
        tostring(l.phi_i), tostring(l.theta_i),
        tostring(c.pitch), tostring(c.roll), tostring(c.pedals), tostring(c.collective),
        est.phi_bar, tostring(l.bank_hold_deg),
        tostring(raw.eng_rpm_40), tostring(raw.eng_rpm_41),
        tostring(raw.eng_rpm_838), tostring(raw.eng_rpm_839),
        tostring(raw.rotor_rpm_42), tostring(raw.rotor_rpm_845),
        -- M3 (`plans/flight-lift-vector/plan.md`, Implementation Plan
        -- item 4) -- the law's own vertical-channel internals.
        tostring(l.v_ref), tostring(l.h_ref), tostring(l.w_ref),
        -- Low-speed yaw authority amendment, section D -- the two
        -- learned ceilings read off module state directly (same
        -- posture `trace_write_bias` already has for `fc_write_bias`),
        -- never read by any `law_*` function, trace/diagnostic only.
        tostring(fc_pedal_ceiling.positive), tostring(fc_pedal_ceiling.negative),
        tostring(l.pedal_total), tostring(l.pedal_binding), tostring(l.dbg_a_ref_pedal),
        tostring(l.terrain_return), tostring(l.dbg_terrain_w_floor),
        -- Floor protection -- needed means needed (2026-11-28) -- beyond
        -- the plan's own text (not asked for there), added here only
        -- so the live cards (which explicitly ask to watch this
        -- mechanism engage) have something to read it from, same
        -- posture as `pedal_binding`/`terrain_return` above.
        tostring(l.floor_binding),
        -- Review 2026-11-30 (`plans/flight-lift-vector/review-2026-11-30-s7s8.md`):
        -- `terrain_routine` (since the sortie 14 design pass: `w_tf > 0`, the
        -- routine early climb acting) was never logged; IAS gates two
        -- branches (VRS cap, low-speed pedal regime) and
        -- every debug pass had to infer it from ground speed.
        tostring(l.dbg_terrain_routine_binding), tostring(l.measured_ias_kmh),
        tostring(l.dbg_stick_ff_rate), tostring(l.dbg_pedal_speed_ff), tostring(l.dbg_w_yaw),
        tostring(l.dbg_vff_target), tostring(l.dbg_u_c_vff), tostring(l.dbg_vff_gate),
        tostring(l.dbg_h_m), tostring(l.terrain_binding), tostring(l.dbg_n_meas),
        tostring(l.dbg_ball_weight),
        tostring(l.alt_goal_m), tostring(l.alt_goal_ref), tostring(l.speed_goal_mps),
        tostring(l.a_u_goal_s), tostring(l.dv_ref),
        tostring(l.dbg_shortfall), tostring(l.dbg_shortfall_src),
        tostring(l.dbg_ped_ball_p), tostring(l.dbg_ped_ball_i), tostring(l.dbg_ped_ff),
        tostring(l.yaw_damp_pedal),
        tostring(l.dbg_routine_v), tostring(l.dbg_w_target), tostring(l.dbg_power_limited),
        tostring(l.dbg_accel_scale),
        tostring(l.dbg_sink_wall), tostring(l.dbg_uc_floor),
        tostring(l.dbg_speed_i_rate), tostring(l.dbg_speed_i_frozen),
        tostring(l.tf_mode), tostring(l.tf_offset),
        tostring(l.cal_phase), tostring(l.cal_trim),
        tostring(l.w_tf),
        tostring(l.stick_lead), tostring(l.stick_trim_pending), tostring(l.u_c_lag),
        tostring(l.dbg_k_stick_stay), tostring(l.dbg_k_stick_fade),
        tostring(l.dbg_u_c_lag_s), tostring(l.dbg_u_c_rate_want))
    -- BL-B154 Stage 0 (`plans/flight-law-one-law/plan.md`, section 7),
    -- appended at the END again: which law flies (`nil` with none), the
    -- last frame's dt and the frames since the previous line (the frame
    -- rate), the measured speeds and heights, body rates (deg/s, `pb`
    -- roll, `qb` pitch, `rb` yaw, heading-increasing positive), the
    -- cockpit position of the seat being flown in the command domain
    -- (`ck_*`, beside the written `out_*` above), the estimator's added
    -- signals (`flight_signals.lua`), and the written-step aid's phase,
    -- axis and step. A missing or non-finite value prints `nil`.
    local function num(v)
        return law_is_finite(v) and string.format("%.4f", v) or "nil"
    end
    local sig = est.sig or {}
    local ctl = sig.ctl or {}
    local sa_phase, sa_axis, sa_off = "nil", "nil", "nil"
    if law ~= nil and flight_step_aid ~= nil and flight_step_aid.trace_fields ~= nil then
        sa_phase, sa_axis, sa_off = flight_step_aid.trace_fields()
    end
    local ang_ok = raw.ang_ok == true
    line = line .. " " .. string.format(
        "law=%s fdt=%s nfr=%s m_ias=%s m_tas=%s m_agl=%s m_alt=%s psi=%s pb=%s qb=%s rb=%s "
        .. "ck_p=%s ck_r=%s ck_c=%s ck_y=%s "
        .. "qd=%s pd=%s rd=%s au_lift=%s n_hat=%s aoa_hat=%s "
        .. "cf_p=%s cf_r=%s cf_c=%s cf_y=%s rpm=%s rpm_rate=%s eng=%s "
        .. "sa=%s sa_axis=%s sa_off=%s",
        tostring(fc_law_kind), num(est.frame_dt), tostring(est.trace_frames),
        num(raw.m_ias), num(raw.m_tas), num(raw.m_agl),
        raw.pos_valid and num(raw.pos_u) or "nil", num(raw.psi_deg),
        ang_ok and num(raw.p_deg_s) or "nil", ang_ok and num(raw.q_deg_s) or "nil",
        ang_ok and num(raw.r_deg_s) or "nil",
        num(raw.ctl_pitch), num(raw.ctl_roll), num(raw.ctl_collective), num(raw.ctl_pedals),
        num(sig.q_dot), num(sig.p_dot), num(sig.r_dot), num(sig.a_u_lift),
        num(sig.load), num(sig.aoa),
        num(ctl.pitch), num(ctl.roll), num(ctl.collective), num(ctl.pedals),
        num(sig.rpm), num(sig.rpm_rate), num(sig.eng),
        tostring(sa_phase), tostring(sa_axis), tostring(sa_off))
    -- BL-B154 Stage 1, appended at the END while the one law flies: its own
    -- fields (`flight_law_one.trace_fields`).
    if fc_law_kind == "one" and law ~= nil and flight_law_one ~= nil
        and type(flight_law_one.trace_fields) == "function"
    then
        local ok, fields = pcall(flight_law_one.trace_fields, law)
        if ok and type(fields) == "string" then
            line = line .. " " .. fields
        end
    end
    return line
end

-- Runs one estimator step (plan, section A). `raw` is `read_estimator_
-- raw`'s own table -- this function makes no `LoGet*` call of its
-- own. Mutates `est` in place (module header above) and returns
-- whether a step actually ran -- `false` only when the reset/priming
-- branch itself decided there is nothing yet to compute from (never
-- happens in practice since the caller only invokes this when `est_
-- due` already said yes, but kept as an honest return value rather
-- than assuming the caller got it right).
local function est_sample(est, t, raw, profile)
    local dt_since_last = nil
    if est.sample_t ~= nil then
        dt_since_last = t - est.sample_t
    end
    -- Reset/priming (plan, "Reset/priming"): a pause/stall gap, a
    -- clock that went backwards, or the very first sample re-primes
    -- every ring from here rather than differencing across the gap --
    -- "a stall must never produce an acceleration spike."
    if dt_since_last == nil or dt_since_last > DT_CAP or dt_since_last < 0 then
        est_reset(est)
    end
    est.sample_t = t
    est.last_law_t = t

    local selected_n, selected_u, selected_e
    if profile.velocity_source == "vector" and raw.vec_n ~= nil then
        selected_n = est_ring_update_mean(est.rings.vec_n, t, raw.vec_n, profile.w_v_s)
        selected_u = est_ring_update_mean(est.rings.vec_u, t, raw.vec_u, profile.w_v_s)
        selected_e = est_ring_update_mean(est.rings.vec_e, t, raw.vec_e, profile.w_v_s)
        if FLIGHT_TRACE_ENABLED and raw.pos_valid ~= false then
            est.v_unselected.n = est_ring_update_slope(est.rings.pos_n, t, raw.pos_n, profile.w_v_s)
            est.v_unselected.u = est_ring_update_slope(est.rings.pos_u, t, raw.pos_u, profile.w_v_s)
            est.v_unselected.e = est_ring_update_slope(est.rings.pos_e, t, raw.pos_e, profile.w_v_s)
        end
    elseif raw.pos_valid == false then
        -- Debug-2026-11-23, problem 2 ("not fixed" note, confirmed by
        -- the retest trace): `LoGetSelfData` failing (aircraft
        -- destroyed/unloaded) must never push its `0.0, 0.0, 0.0`
        -- fallback into a ring that already holds ~100s of real
        -- position history -- that reading as a real sample is what
        -- produced the retest's multi-million-m/s^2 `a_f` once the
        -- aircraft was gone. Hold `est.v` and skip the ring entirely
        -- (same posture as the duplicate-timestamp case below, one
        -- level earlier: this is "not known this frame", not "the
        -- position is exactly zero").
        selected_n, selected_u, selected_e = est.v.n, est.v.u, est.v.e
    else
        -- Debug-2026-11-23, problem 2: push first, then only accept the
        -- slope once the ring has actually spanned `w_v_s` -- two
        -- samples a frame apart (just re-primed, or mission start) or
        -- two samples sharing one timestamp (`est_ring_slope`'s own
        -- `denom == 0.0` guard) both give a slope of 0.0 that is not a
        -- measured "velocity is zero", it is "not known yet". Holding
        -- `est.v` at its last value instead of overwriting it with that
        -- 0.0 is what keeps a lone bad/degenerate sample from reading
        -- as a real velocity discontinuity one `w_a_s` window later.
        est_ring_push(est.rings.pos_n, t, raw.pos_n, profile.w_v_s)
        est_ring_push(est.rings.pos_u, t, raw.pos_u, profile.w_v_s)
        est_ring_push(est.rings.pos_e, t, raw.pos_e, profile.w_v_s)
        if est_ring_primed(est.rings.pos_n) then
            selected_n = est_ring_slope(est.rings.pos_n)
            selected_u = est_ring_slope(est.rings.pos_u)
            selected_e = est_ring_slope(est.rings.pos_e)
        elseif raw.vec_n ~= nil then
            -- Debug-2026-11-23, problem 2a: while the position ring is
            -- still priming (mission start, or just after a reset),
            -- holding at the last value is right for a *resumed*
            -- estimator but wrong for the very first one -- there is
            -- no last value, so held-at-0 reads as a fabricated
            -- velocity and the first real sample a step later becomes
            -- an acceleration spike (the sortie's own 350-700 m/s^2 at
            -- t=0). `LoGetVectorVelocity` needs no differentiation and
            -- bridges exactly this gap when it is being read this
            -- frame (trace on, or `velocity_source == "vector"`) --
            -- available for every LV-0 card flight, which is run with
            -- the trace flag on. Still falls through to held-at-last
            -- when it is not (trace off, default profile): a narrower,
            -- documented residual rather than a silent one.
            selected_n, selected_u, selected_e = raw.vec_n, raw.vec_u, raw.vec_e
        else
            selected_n, selected_u, selected_e = est.v.n, est.v.u, est.v.e
        end
        if FLIGHT_TRACE_ENABLED and raw.vec_n ~= nil then
            est.v_unselected.n = est_ring_update_mean(est.rings.vec_n, t, raw.vec_n, profile.w_v_s)
            est.v_unselected.u = est_ring_update_mean(est.rings.vec_u, t, raw.vec_u, profile.w_v_s)
            est.v_unselected.e = est_ring_update_mean(est.rings.vec_e, t, raw.vec_e, profile.w_v_s)
        end
    end
    est.v.n = selected_n
    est.v.u = selected_u
    est.v.e = selected_e

    est.v_g = math.sqrt(est.v.n * est.v.n + est.v.e * est.v.e)
    local psi_rad = math.rad(raw.psi_deg)
    local sin_psi, cos_psi = math.sin(psi_rad), math.cos(psi_rad)
    est.v_g_f = est.v.n * cos_psi + est.v.e * sin_psi
    est.v_g_r = -est.v.n * sin_psi + est.v.e * cos_psi

    -- Acceleration: least-squares slope of `v` over `w_a_s`, then one
    -- more running mean over `w_a2_s` (plan, section A). `a_u` is the
    -- slope of `v_u` directly -- no gravity, no body frame, so it reads
    -- zero in a level turn exactly as the altimeter says.
    -- Debug-2026-11-23, problem 2: same "withhold until primed" guard
    -- as the position-velocity ring above, one stage further down --
    -- `est.v` is now held-not-fabricated (above), but the acceleration
    -- ring itself still needs its own span before its slope is trusted
    -- (e.g. right after `est_reset`, where it starts over empty).
    est_ring_push(est.rings.acc1_n, t, est.v.n, profile.w_a_s)
    est_ring_push(est.rings.acc1_u, t, est.v.u, profile.w_a_s)
    est_ring_push(est.rings.acc1_e, t, est.v.e, profile.w_a_s)
    local accel_ring_primed = est_ring_primed(est.rings.acc1_n)
    if accel_ring_primed then
        local a1_n = est_ring_slope(est.rings.acc1_n)
        local a1_u = est_ring_slope(est.rings.acc1_u)
        local a1_e = est_ring_slope(est.rings.acc1_e)
        est.a.n = est_ring_update_mean(est.rings.acc2_n, t, a1_n, profile.w_a2_s)
        est.a.u = est_ring_update_mean(est.rings.acc2_u, t, a1_u, profile.w_a2_s)
        est.a.e = est_ring_update_mean(est.rings.acc2_e, t, a1_e, profile.w_a2_s)
    end
    est.a.f = est.a.n * cos_psi + est.a.e * sin_psi
    est.a.r = -est.a.n * sin_psi + est.a.e * cos_psi

    -- LV-1 amendment, section A -- the averaged bank (`raw.phi_deg`,
    -- the per-frame measured bank `read_estimator_raw` already reads),
    -- same running-mean mechanism every other smoothed channel here
    -- uses, reusing `w_v_s` (plan, "Tuning constants": "reuse the
    -- existing velocity window's time constant").
    est.phi_bar = est_ring_update_mean(est.rings.bank, t, raw.phi_deg, profile.w_v_s)
    -- BL-16 lift-vector law, Stage LV-1 (plan, section A) -- "primed"
    -- once the acceleration ring itself has a real window; that implies
    -- the velocity ring upstream already primed too (the acceleration
    -- ring is pushed from `est.v`, never raw position/vector samples
    -- directly), so this one flag covers both.
    est.primed = accel_ring_primed

    local phi_dot, theta_dot, psi_dot = est_euler_rates(
        raw.p_deg_s, raw.q_deg_s, raw.r_deg_s, raw.phi_deg, raw.theta_deg)
    est.euler.phi_dot = phi_dot
    est.euler.theta_dot = theta_dot
    est.euler.psi_dot = psi_dot

    est.ball = est_ring_update_mean(est.rings.ball, t, raw.ball_raw or profile.ball_centre, profile.w_b)

    -- LV-3 amendment, section A -- the real hover/forward blend, from
    -- the profile's own `lambda_hover_kmh`/`lambda_forward_kmh`
    -- breakpoints (replacing this function's own former placeholder
    -- curve, hard-coded 25/50 km/h, which nothing read).
    --
    -- Low-speed yaw authority amendment (2026-11-28), Stage 2: `est.
    -- v_g_f` (forward ground speed only), not `est.v_g` (the full
    -- vector, U12's original answer) -- `alignment.md` Finding 2: a
    -- sideways slide kept sortie 2's total ground speed above 76 km/h
    -- while the aircraft slid backwards, so lambda never left 1.0 and
    -- the hover yaw-rate loop/all-speed damper never engaged in the
    -- one case that needed them (E9). A reversed-flight `v_g_f` is
    -- negative, so `law_lambda`'s own clamp already floors lambda at
    -- 0 (full hover law) rather than letting a negative speed read as
    -- "fast forward."
    est.lambda = law_lambda(est.v_g_f, profile)

    -- BL-B154 Stage 0: the one law's signals (`flight_signals.lua`, its
    -- header lists them). Nothing above reads them, so a missing or
    -- failing module costs those signals only.
    if flight_signals ~= nil then
        safe_call(function()
            if est.sig == nil then
                est.sig = flight_signals.new()
            end
            flight_signals.sample(est.sig, t, raw, profile.one_law)
        end)
    end

    return true
end

-- `heading_ref_to_true`/`heading_ref_from_true` -- thin call-throughs to
-- `flight_desired.lua`'s own conversion (that module owns `HEADING_REF`,
-- section 1: "Lua owns the choice"). A missing `flight_desired` (load
-- failure) or a missing/non-finite input is a no-op pass-through --
-- never a reason to crash the law.
local function heading_ref_to_true(ref_heading_deg, measured_true_deg)
    if flight_desired == nil or type(ref_heading_deg) ~= "number" then
        return ref_heading_deg
    end
    local converted = safe_call(
        function() return flight_desired.to_true_heading(ref_heading_deg, measured_true_deg) end)
    if type(converted) ~= "number" then
        return ref_heading_deg
    end
    return converted
end

local function heading_ref_from_true(true_heading_deg, measured_true_deg)
    if flight_desired == nil or type(true_heading_deg) ~= "number" then
        return true_heading_deg
    end
    local converted = safe_call(
        function() return flight_desired.from_true_heading(true_heading_deg, measured_true_deg) end)
    if type(converted) ~= "number" then
        return true_heading_deg
    end
    return converted
end

-- Amendment 16 (plan 1.27 D16-5, breaks), the one law only: a break's
-- roll-out, a pure function over an explicit state table (no module
-- local, same posture as every other `law_*` function in this file). The
-- goal becomes the stopping height above ground -- the take's own formula
-- (`law_stopping_height`), never under the floor in force -- so the plan
-- levels off where the sink he has stops rather than climbing back to the
-- entry height (explore answer 4, revising U62 for the height only; the
-- speed goal stands, untouched here). Carried by `law_apply_goal`, the
-- same mechanism an ordinary altitude command uses, so the height plan
-- itself is kept, only its goal moves. Missing or non-finite `h` or `w`:
-- no height is written, the goal stands (`state` returned unchanged). The
-- caller decides WHEN to call this (the "still the break's own" check,
-- `fc_break_stamp_alt == fc_applied_stamp_alt`) and writes the result to
-- `flight_desired`; this function only computes the goal.
local function law_break_roll_out(state, measured, limits, profile)
    local h, w = measured.h_m, measured.w_mps
    if not (law_is_finite(h) and law_is_finite(w)) then
        return state
    end
    local stopping = law_stopping_height(h, w, profile.alt_accel_cap_mps2)
    local floor_m = limits.floor_agl_m
    local alt_m = law_is_finite(floor_m) and math.max(stopping, floor_m) or stopping
    return law_apply_goal(state, { alt_m = alt_m, alt_ref = "agl" }, limits, profile)
end

-- The seam's own call to `law_break_roll_out` above: gated on "still the
-- break's own" (`fc_break_stamp_alt` still equals `fc_applied_stamp_alt`,
-- i.e. no height was spoken during the break), and on reaching this
-- call at all, the one law only. Writes the result to both `fc_law` and
-- `flight_desired`, in the same frame, stamp taken as applied; clears
-- `fc_break_stamp_alt` either way, since the break is ending regardless
-- of whether the re-aim itself fires.
local function seam_break_roll_out(measured)
    if fc_law_kind ~= "one" or fc_law == nil then
        return
    end
    local still_ours = fc_break_stamp_alt ~= nil and fc_break_stamp_alt == fc_applied_stamp_alt
    fc_break_stamp_alt = nil
    if not still_ours then
        return
    end
    local next_state = law_break_roll_out(fc_law, measured, fc_limits, flight_profile.ACTIVE)
    if next_state.alt_goal_m == fc_law.alt_goal_m then
        return
    end
    fc_law = next_state
    safe_call(function()
        flight_desired.write_internal({ alt_m = fc_law.alt_goal_m, alt_ref = "agl" })
    end)
    local written = safe_call(flight_desired.get)
    if type(written) == "table" then
        fc_applied_stamp_alt = written.stamp_alt
    end
end

-- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 1) --
-- "mode 1 applies desired by stamp", replacing `apply_goal_fields`'s own
-- push-at-receipt shape. Called once every active, non-paused,
-- non-just-took frame (`run_active_frame` below): reads `flight_
-- desired.get()` and applies, via `law_apply_goal`, only the parts whose
-- stamp changed since this module last applied them -- "latest wins" by
-- construction, since a newer numbered request always carries a higher
-- stamp than whatever this module last saw. `measured_true_deg` is this
-- frame's own measured heading (`read_measured()`'s `psi_deg`), reused
-- rather than re-read, for the heading-reference conversion. `ias_now_kmh`
-- is amendment 16's D16-1 fallback (the one law only, nil otherwise);
-- `measured` (full) is amendment 16's D16-5 roll-out (`h_m`/`w_mps`).
local function apply_desired_changes_to_law(measured_true_deg, ias_now_kmh, measured)
    if flight_desired == nil or fc_law == nil then
        return
    end
    local desired = safe_call(flight_desired.get)
    if type(desired) ~= "table" then
        return
    end
    local goal = {}
    local changed = false
    if desired.stamp_hdg ~= fc_applied_stamp_hdg then
        fc_applied_stamp_hdg = desired.stamp_hdg
        changed = true
        if desired.hdg_mode == "turn" then
            goal.turn = (desired.turn_dir == nil) and 0 or desired.turn_dir
        elseif desired.hdg_mode == "heading" and type(desired.heading_deg) == "number" then
            goal.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
            goal.turn_rate_deg_s = desired.turn_rate_deg_s
        end
    end
    if desired.stamp_alt ~= fc_applied_stamp_alt then
        fc_applied_stamp_alt = desired.stamp_alt
        if type(desired.alt_m) == "number" then
            changed = true
            goal.alt_m = desired.alt_m
            goal.alt_ref = desired.alt_ref
        end
    end
    if desired.stamp_spd ~= fc_applied_stamp_spd then
        fc_applied_stamp_spd = desired.stamp_spd
        if type(desired.ias_kmh) == "number" then
            changed = true
            goal.ias_kmh = desired.ias_kmh
        end
    end
    if not changed then
        return
    end
    -- A break (the one goal with a turn rate) brings a height and a speed
    -- goal of its own (`law_break_goal`). They are written to the desired
    -- state on the same frame, so "speed up", "descend 30" and a park/unpark
    -- step from what he flies, and their stamps are taken as applied here, so
    -- the next frame does not apply them again.
    if goal.turn_rate_deg_s ~= nil then
        local full = law_break_goal(fc_law, goal, fc_limits, flight_profile.ACTIVE, ias_now_kmh)
        local added_alt = goal.alt_m == nil and full.alt_m ~= nil
        local added_spd = goal.ias_kmh == nil and full.ias_kmh ~= nil
        goal = full
        if added_alt or added_spd then
            safe_call(function()
                flight_desired.write_internal({
                    alt_m = added_alt and full.alt_m or nil,
                    alt_ref = added_alt and full.alt_ref or nil,
                    ias_kmh = added_spd and full.ias_kmh or nil,
                })
            end)
            local written = safe_call(flight_desired.get)
            if type(written) == "table" then
                if added_alt then
                    fc_applied_stamp_alt = written.stamp_alt
                    -- Amendment 16 (plan 1.27 D16-5): the height the break
                    -- itself wrote; a break called during a break takes the
                    -- height he has now the same way, never climbing back
                    -- to an earlier one.
                    fc_break_stamp_alt = written.stamp_alt
                end
                if added_spd then fc_applied_stamp_spd = written.stamp_spd end
            end
        end
    end
    -- Amendment 16 (plan 1.27 D16-5): a heading or turn command ends a
    -- standing break the same way the in-band settle does (below) --
    -- unless this same command is itself a break (`goal.turn_rate_deg_s`
    -- set), which takes the height he has now via the branch above
    -- instead. Read before `law_apply_goal` clears `rate_override_deg_s`.
    local break_ending_by_command = fc_law_kind == "one" and fc_law.rate_override_deg_s ~= nil
        and (goal.turn ~= nil or goal.heading_deg ~= nil) and goal.turn_rate_deg_s == nil
    fc_law = law_apply_goal(fc_law, goal, fc_limits, flight_profile.ACTIVE)
    if break_ending_by_command then
        seam_break_roll_out(measured)
    end
end

-- The take seed (Decision 24/32, Q4, section 2's handover table) --
-- built from `flight_desired.get()`, never from `ai_pilot_wheel.held_
-- targets()` any more (that call site, and the module docstring's own
-- "held_targets()" deletion, were specific to this function). Two
-- shapes:
--
-- - **Unpark** (`fc_take_origin == "unpark"`): carries every part
--   `desired` holds (Decision 32/Q4), converted to true heading, speed/
--   altitude clamped to `fc_limits` (U2, below) since mode 1 cannot fly
--   every value mode 2 can hold -- `desired` itself stays exact, only
--   the seed is clamped. A standing break (`turn_rate_deg_s`/`turn_
--   style ~= "normal"`) is layered on top by the caller via a second
--   `law_apply_goal`, since `law_init_at_take` has no rate-override
--   field of its own.
-- - **Voice take**: the ordinary bank-based/stopping-height/measured
--   defaults (`law_init_at_take`'s own fallback, `seed` fields left
--   `nil`) for every part, **except** one `desired` stamped strictly
--   after this take's own `seq` (`take_seq`) -- a command given in the
--   same breath as "you have controls" (the Stage 3 test: "a set during
--   taking survives the seed").
local function build_take_seed(measured_true_deg)
    if flight_desired == nil then
        return nil
    end
    local desired = safe_call(flight_desired.get)
    if type(desired) ~= "table" then
        return nil
    end
    local seed = {}
    if fc_take_origin == "unpark" then
        if desired.hdg_mode == "heading" and type(desired.heading_deg) == "number" then
            seed.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
        end
        if type(desired.alt_m) == "number" then
            -- M3 (`plans/flight-lift-vector/plan.md`, section A, E10):
            -- the floor clamp here is REMOVED -- a mode-2 height is
            -- carried as given, no jump at the unpark ("allow player to
            -- command any altitude and then accept it"). `seed.alt_m`
            -- now equals `desired.alt_m` exactly, same as every other
            -- part of this seed; `F_eff` (`law_update`) follows the
            -- carried goal the very next step, the same way it follows
            -- any other altitude goal.
            seed.alt_m = desired.alt_m
            seed.alt_ref = (desired.alt_ref == "baro") and "B" or "R"
        end
        if type(desired.ias_kmh) == "number" then
            -- BL-16 lift-vector law, Stage LV-1 (U8, no floor): only the
            -- ceiling clamp remains, mirroring `belief.flight_control.
            -- clamp_speed`'s own `[0, max_ias_kmh]` range -- the lower
            -- bound (`min_ias_kmh`) is gone entirely, not widened.
            seed.speed_kmh = desired.ias_kmh
            if seed.speed_kmh > fc_limits.max_ias_kmh then
                seed.speed_kmh = fc_limits.max_ias_kmh
            end
        end
        return seed, desired
    end
    local take_seq = fc_take_seq
    if take_seq == nil then
        return seed, desired
    end
    if desired.stamp_hdg ~= nil and desired.stamp_hdg > take_seq
        and desired.hdg_mode == "heading" and type(desired.heading_deg) == "number"
    then
        seed.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
    end
    if desired.stamp_alt ~= nil and desired.stamp_alt > take_seq
        and type(desired.alt_m) == "number"
    then
        seed.alt_m = desired.alt_m
        seed.alt_ref = (desired.alt_ref == "baro") and "B" or "R"
    end
    if desired.stamp_spd ~= nil and desired.stamp_spd > take_seq
        and type(desired.ias_kmh) == "number"
    then
        seed.speed_kmh = desired.ias_kmh
    end
    return seed, desired
end

-- `handle_flight_lease_command`'s own bounds check (BL-16 Stage 3: the
-- numbered `flight` op carries no `limits` of its own any more --
-- `limits` travels only on the unnumbered lease now) -- every field
-- present in `data`'s own `limits`-shaped top level is bounds-checked
-- against `FC_LIMIT_BOUNDS`; an out-of-bounds value rejects the WHOLE
-- message (`AC-B14`: never a partial apply), a field the message omits
-- keeps its previous value rather than reverting to the startup
-- default. Returns `true` on success (and has already applied `fc_
-- limits`), `false` on a rejected message (and has applied nothing).
local function apply_limits_bounds_checked(data, log_label)
    local new_limits = {}
    for key, bound in pairs(FC_LIMIT_BOUNDS) do
        local v = extract_json_number_field(data, key)
        if v ~= nil then
            if v < bound.lo or v > bound.hi then
                debug_log("rejecting " .. log_label .. " message: limits." .. key .. " out of bounds")
                return false
            end
            new_limits[key] = v
        end
    end
    for key, v in pairs(new_limits) do
        fc_limits[key] = v
    end
    return true
end

-- Stage 2 (`plans/flight-desired-state/plan.md`, refinement 3) --
-- `{"op":"flight_lease","epoch":E,"limits":{...}}`, unnumbered (no
-- `seq`, never rejected as stale) and sent every poll while body-layer
-- is up -- the one thing it does is refresh `fc_arm_last_t` (the
-- self-arm freshness clock, `run_flight_control`'s own self-arm
-- branches above) and carry the `limits` block, the only wire message
-- on this module that does any more (Stage 3's own numbered `flight`
-- op carries goal/handover fields only, never `limits`). `epoch` is
-- accepted but not yet gated on -- carried only so a future stage can
-- add that check without a wire reshape.
local function handle_flight_lease_command(data, t)
    -- The `AC-B14` lesson: an out-of-bounds `limits` field rejects the
    -- WHOLE message, including the freshness refresh below -- a
    -- malformed lease must not be allowed to keep the self-arm window
    -- open regardless of what it actually asked for.
    if not apply_limits_bounds_checked(data, "flight_lease") then
        return
    end
    -- M3 (`plans/flight-lift-vector/plan.md`, section E): the `terrain`
    -- relay field is validated on its own -- a bad/absent/empty one
    -- drops terrain only, never the lease or its limits (the
    -- whole-message-reject posture above is deliberately NOT extended
    -- to this field).
    parse_terrain_relay(extract_json_raw_string_field(data, "terrain", 4096), t)
    fc_arm_last_t = t
end

-- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 5) --
-- called from `flight_desired.handle_flight_command`'s own `kind ==
-- "take"` branch, replacing the old `flight_control` op's `cmd ==
-- "take"`. Returns one of: `"accepted_active"` (already flying mode 1,
-- idempotent -- acked immediately), `"pending"` (off -> taking, not yet
-- resolved -- the caller defers the ack until `flight_desired.tick`
-- sees this module report `active`), or `{refused = <reason>}` (a
-- closed-vocabulary reason, acked immediately, nothing changed).
local function request_take(seq, t)
    if fc_mode == "active" then
        fc_take_seq = seq
        return "accepted_active"
    end
    if fc_mode == "taking" then
        fc_pending_take_seq = seq
        return "pending"
    end
    if fc_mode ~= "off" then
        -- `armed` (flying mode 2) -- "you have controls" said while he
        -- already has them through the overlay does not fit this
        -- table; body-layer's own gate is expected to catch this first
        -- (U9's "Unable, AI overlay." posture), this is the defensive
        -- fallback.
        return { refused = "wrong_mode" }
    end
    -- Stage 2: a voice take re-checks AGL itself, reusing `check_
    -- unpark_preconditions` (the same function the unpark-take branch
    -- below already calls; LV-1, U1/U8, dropped its own IAS check). A
    -- refusal changes nothing (`fc_mode` stays `off`) -- "an unable
    -- never writes the desired state" (Q2). `fc_refuse_cause` keeps the
    -- specific diagnostic (`"on_ground"`) on the status line even
    -- though the ack itself always says the closed-vocabulary
    -- `"precondition"` (section 3a).
    local ok, cause = check_unpark_preconditions()
    if not ok then
        fc_release_reason = "refused"
        fc_refuse_cause = cause
        return { refused = "precondition" }
    end
    fc_mode = "taking"
    fc_pending_take_seq = seq
    fc_take_origin = "voice"
    return "pending"
end

-- BL-16 Stage 3, `kind == "release"`'s own call-through, replacing the
-- old `flight_control` op's `cmd == "release"`. Returns `"accepted"` or
-- `{refused = <reason>}`.
local function request_release(seq)
    if fc_mode == "armed" then
        return { refused = "wrong_mode" }
    end
    if fc_mode ~= "active" and fc_mode ~= "taking" then
        return { refused = "not_flying" }
    end
    fc_mode = "off"
    fc_captured = {}
    fc_release_reason = "stop"
    fc_refuse_cause = nil
    fc_pending_take_seq = nil
    fc_take_seq = nil
    -- Same "no stale leak across a session boundary" reasoning as
    -- `on_stop`/the self-arm branches below.
    fc_last_stowed_pilot_capture = nil
    fc_law = nil
    fc_law_kind = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
    fc_break_stamp_alt = nil
    return "accepted"
end

-- One learning step of the write bias for `axis` (`fc_write_bias`'s own
-- comment; `plans/flight-lift-vector/debug-2026-11-24c.md`, finding 1).
-- Observes `written - p_meas`, where `written` is last frame's pre-wobble
-- command (`fc_last_command`) and `p_meas = SIGN * arg` is where the axis
-- actually is, in the command domain, on the captured seat. Learns only
-- once the written value has stayed within `write_bias_settle_band` for
-- `write_bias_settle_s` (longer than the pedal's own ~0.25 s lag, M0-B),
-- so a moving command's lag is never mistaken for an offset; never at a
-- saturated write or arg, where the offset relation cannot show. Slow
-- (`write_bias_tau_s`, seconds) and bounded (`write_bias_bound`).
local function learn_write_bias(axis, b, t, dt, profile)
    local written = fc_last_command and fc_last_command[axis]
    if written == nil then
        return b
    end
    local anchor = fc_write_bias_anchor[axis]
    if anchor == nil or math.abs(written - anchor.value) > profile.write_bias_settle_band then
        fc_write_bias_anchor[axis] = { value = written, t = t }
        return b
    end
    if (t - anchor.t) < profile.write_bias_settle_s or math.abs(written) >= 0.999 then
        return b
    end
    local arg = read_axis(fc_capture_seat or "pilot", axis)
    if type(arg) ~= "number" or arg ~= arg or math.abs(arg) >= 0.999 then
        return b
    end
    local observed = written - SIGN[axis] * arg
    local k = math.min(1.0, dt / profile.write_bias_tau_s)
    return law_clamp(b + k * (observed - b), -profile.write_bias_bound, profile.write_bias_bound)
end

-- Low-speed yaw authority amendment (2026-11-28), section A -- the
-- shared "at the real stop?" gate (diagram 3) that decides whether this
-- frame's pedal sample updates the live-corrected ceiling (`fc_pedal_
-- ceiling`) rather than the ordinary write bias. `p_meas`, `intended`
-- (the law's pedal, pre-bias) and `fc_pedal_ceiling` are all law domain
-- (see `law_pedal_margin`), so no bias term belongs here.
--
-- Evidence of a pin (review 2026-12-01, finding 1a): the pedal must be
-- short of what the law intends, outward, by more than `write_bias_
-- settle_band` -- commanded more than he got. Near the belief alone is
-- not a stop: a steady unpinned pedal just under it walked the belief
-- down (0.68 -> 0.40 from steady pedal, no stop in the plant).
--
-- Reuses `fc_write_bias_anchor`'s own settle mechanism against the SAME
-- anchor key ("one anchor per axis is enough since the two learners are
-- mutually exclusive per frame") -- duplicated rather than factored out
-- of `learn_write_bias`, which this amendment leaves otherwise untouched.
local function pedal_ceiling_gate(p_meas, intended, t, profile)
    local ceiling_positive = fc_pedal_ceiling.positive
        or profile.pedal_ceiling_seed_positive
    local ceiling_negative = fc_pedal_ceiling.negative
        or profile.pedal_ceiling_seed_negative
    local ceiling = p_meas >= 0.0 and ceiling_positive or math.abs(ceiling_negative)
    if math.abs(p_meas) < (ceiling - profile.pedal_ceiling_margin) then
        return false
    end
    if not law_is_finite(intended) then
        return false
    end
    local shortfall = intended - p_meas
    if p_meas < 0.0 then
        shortfall = -shortfall
    end
    if shortfall <= profile.write_bias_settle_band then
        return false
    end
    local written = fc_last_command and fc_last_command.pedals
    if written == nil then
        return false
    end
    local anchor = fc_write_bias_anchor.pedals
    if anchor == nil or math.abs(written - anchor.value) > profile.write_bias_settle_band then
        fc_write_bias_anchor.pedals = { value = written, t = t }
        return false
    end
    return (t - anchor.t) >= profile.write_bias_settle_s
end

-- One learning step of the live-corrected pedal ceiling: bounded EMA
-- toward the observed physical pin `p_meas`, same shape `learn_write_
-- bias` already uses for the write-bias relation, slower (`pedal_
-- ceiling_tau_s` vs `write_bias_tau_s`) and bounded separately (`pedal_
-- ceiling_bound_lo`/`_hi`). Mutates `fc_pedal_ceiling` directly (module
-- state, same posture as `fc_write_bias` itself).
local function learn_pedal_ceiling(p_meas, dt, profile)
    local k = math.min(1.0, dt / profile.pedal_ceiling_tau_s)
    if p_meas >= 0.0 then
        local cur = fc_pedal_ceiling.positive
        or profile.pedal_ceiling_seed_positive
        fc_pedal_ceiling.positive = law_clamp(
            cur + k * (p_meas - cur),
            profile.pedal_ceiling_bound_lo, profile.pedal_ceiling_bound_hi)
    else
        local cur = math.abs(fc_pedal_ceiling.negative or profile.pedal_ceiling_seed_negative)
        local mag = math.abs(p_meas)
        fc_pedal_ceiling.negative = -law_clamp(
            cur + k * (mag - cur),
            profile.pedal_ceiling_bound_lo, profile.pedal_ceiling_bound_hi)
    end
end

-- The command actually written for a law output: the law's intended
-- axis positions (`law_outputs`, law domain) mapped to the command
-- domain (`law_domain`), plus the per-axis write bias. The law's own
-- limits (`pedal_limit_*`) therefore bound the *intended* position, not
-- the biased write; `write_outputs` still clamps the write to +-1. On a
-- take frame (`learn` false) the bias is applied but not learnt, so the
-- first write is `captured + bias` and the axis stays where it was.
--
-- Low-speed yaw authority amendment, section A -- the `pedals` axis is
-- special-cased: a sample claimed by `pedal_ceiling_gate` above updates
-- the live ceiling instead of the ordinary bias (Finding 3's own fix --
-- a non-saturated pin short of the physical stop must never be misread
-- as a write-bias drift). Every other axis is unchanged.
local function command_for(law_out, t, dt, learn)
    local profile = flight_profile.ACTIVE
    local command = law_domain(law_out)
    local seeds = profile.write_bias_seed
    if type(seeds) ~= "table" then
        return command
    end
    for axis, seed in pairs(seeds) do
        if command[axis] ~= nil then
            local b = fc_write_bias[axis]
            if b == nil then
                b = seed
            end
            if learn and dt ~= nil and dt > 0.0 then
                local claimed_by_ceiling = false
                if axis == "pedals" then
                    local arg = read_axis(fc_capture_seat or "pilot", "pedals")
                    if type(arg) == "number" and arg == arg and math.abs(arg) < 0.999 then
                        local p_meas = SIGN.pedals * arg
                        if pedal_ceiling_gate(p_meas, command.pedals, t, profile) then
                            learn_pedal_ceiling(p_meas, dt, profile)
                            claimed_by_ceiling = true
                        end
                    end
                end
                if not claimed_by_ceiling then
                    b = learn_write_bias(axis, b, t, dt, profile)
                end
            end
            fc_write_bias[axis] = b
            command[axis] = command[axis] + b
        end
    end
    return command
end

-- Testing aid: the current write bias per axis, as trace text (same
-- flag as the flight trace).
local function trace_write_bias()
    local parts = {}
    for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
        local b = fc_write_bias[axis]
        if b ~= nil then
            parts[#parts + 1] = "bias_" .. axis .. "=" .. string.format("%.4f", b)
        end
    end
    return table.concat(parts, " ")
end

-- Lua's own self-release mid-take, with its cause on the status line
-- (`fc_release_reason`; `flight_desired`'s `derive_cause` turns it into
-- `fd_mode_cause`, on which body-layer speaks "You have controls!").
-- Shared by the envelope check and the held-output check (U44).
local function release_take(reason)
    fc_mode = "off"
    fc_captured = {}
    fc_release_reason = reason
    fc_refuse_cause = nil
    fc_law = nil
    fc_law_kind = nil
    fc_break_stamp_alt = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_output_hold_s = {}
end

-- The output half of an "active" frame -- shared by the ordinary
-- per-frame path below and by a fresh take/unpark-take transition,
-- which must write from the very first frame it is active ("the output
-- is continuous at take, bit-exact" -- Decision 24), never wait for the
-- next call to `run_flight_control`.
--
-- `estimator_due_this_frame` (review-lv1.md, required fix 1) is `run_
-- flight_control`'s own `est_due` result for this same frame -- the
-- ordinary (non-`just_took`) path below uses it only to decide whether
-- the law's step (`flight_law_one.update`) may run this frame, never read
-- by the `just_took`/paused branches, which never step the law at all.
local function run_active_frame(t, dt, just_took, estimator_due_this_frame)
    if not just_took and (dt <= 0 or dt > DT_CAP) then
        -- Paused frame (or a huge jump): rewrite unchanged with wobble,
        -- freezing every shaper reference and integrator (plan's own
        -- pause row: "the last outputs are written again with wobble.
        -- Shapers and integrators are frozen"). `fc_last_command` is
        -- re-issued verbatim (`dt=nil` so `write_outputs` applies no
        -- rate limit -- there is nothing to limit against, the value
        -- is unchanged by construction), `fc_law` untouched. A frame
        -- that just transitioned into "active" is never treated as
        -- paused -- `dt` there measures time since the last frame
        -- `run_flight_control` ran at all, which says nothing about
        -- this take.
        write_outputs(fc_last_command, nil)
        return
    end
    local measured = read_measured()
    -- BL-16 lift-vector law (`plans/flight-lift-vector/plan.md`,
    -- section A) -- the estimator's own output, merged onto `measured`
    -- so the law (which only ever reads `measured`, never the
    -- module-level `fc_est` directly) sees it. `nil` here (never a
    -- fabricated zero) is the law's cue that the estimator has not primed
    -- yet: it reads such an input as missing.
    if fc_est.primed then
        measured.a_f = fc_est.a.f
        measured.a_r = fc_est.a.r
        measured.a_u = fc_est.a.u
        measured.phi_dot_deg_s = fc_est.euler.phi_dot
        measured.theta_dot_deg_s = fc_est.euler.theta_dot
        measured.psi_dot_deg_s = fc_est.euler.psi_dot
        measured.ball = fc_est.ball
        -- LV-1 amendment, section A -- the averaged bank at a take
        -- (E11's own "the 5 deg rule's input" answer): a raw single
        -- frame can flip a wobbly 5-6 deg bank across the line.
        measured.phi_bar = fc_est.phi_bar
        -- LV-3 amendment, section A/B -- the hover/forward blend and
        -- the ground-speed components every regime-aware `law_*`
        -- function reads (`measured.lambda or 1.0` is each one's own
        -- "not primed yet" fallback).
        measured.lambda = fc_est.lambda
        measured.v_g = fc_est.v_g
        measured.v_g_f = fc_est.v_g_f
        measured.v_g_r = fc_est.v_g_r
        -- BL-B154: the estimator's added signals (`flight_signals.lua`),
        -- read only by the one law.
        measured.sig = fc_est.sig
    end
    -- Low-speed yaw authority amendment, section A -- `fc_pedal_
    -- ceiling`/`fc_write_bias.pedals`'s own merge into `measured`, the
    -- same spot `measured.lambda` already is, so the law stays
    -- pure (reads only `measured`, never these module locals directly).
    -- Set unconditionally, NOT gated on `fc_est.primed` above. The learnt
    -- ceiling is empty until the pedal has once been pinned, so the
    -- profile's seed stands in here (plan 1.26 D15-1; card 12 flew a whole
    -- flight on an empty one), the same expression `pedal_ceiling_gate`
    -- uses. The trace's `p_ceil+` still reads the learner itself.
    measured.pedal_ceiling_positive = fc_pedal_ceiling.positive
        or flight_profile.ACTIVE.pedal_ceiling_seed_positive
    measured.pedal_ceiling_negative = fc_pedal_ceiling.negative
        or flight_profile.ACTIVE.pedal_ceiling_seed_negative
    measured.write_bias_pedals = fc_write_bias.pedals
    -- M3 (`plans/flight-lift-vector/plan.md`, section E) -- project the
    -- fresh grid into `{d, T}` (along-nose distance, bare-ground ASL
    -- height) pairs, against the CURRENT position and heading (never
    -- the position at compose time): age then only shortens the reach,
    -- it never bends the geometry. `nil` (never an empty table) when
    -- stale, absent, or `asl_valid`/`pos_valid` is false, so the law
    -- stays pure and the toy plant can feed `measured.terrain` directly.
    --
    -- R1-b (performance-m3.md finding 1): only the law's step (gated to
    -- `law_hz`, ~30 Hz) ever reads this, but `run_active_frame` itself
    -- runs every DCS frame (~140 Hz) -- projecting unconditionally
    -- threw away ~4.5 of every 5 allocations the same frame they were
    -- built. Gated on the SAME `law_due` test `run_active_frame`'s own
    -- step of the law uses below, so the grid is always fresh on
    -- the frame that actually consumes it and is simply skipped
    -- (`measured.terrain` stays `nil`, the existing stale/absent
    -- fallback) on every frame that doesn't.
    measured.terrain = nil
    if fc_terrain.received_t ~= nil and measured.asl_valid and measured.pos_valid
        and (t - fc_terrain.received_t) <= flight_profile.ACTIVE.terrain_max_age_s
        and law_due(t, fc_law_last_update_t, flight_profile.ACTIVE)
    then
        local heading_rad = math.rad(measured.psi_deg)
        local nose_x, nose_z = math.cos(heading_rad), math.sin(heading_rad)
        local terrain = {}
        -- Sortie 14 design pass, item 1: the third element is the lateral offset from the nose
        -- line (right positive), so the routine early climb reads only the ground on the track.
        for _, point in ipairs(fc_terrain.points) do
            local dx = point[1] - measured.pos_x
            local dz = point[2] - measured.pos_z
            local d = dx * nose_x + dz * nose_z
            terrain[#terrain + 1] = { d, point[3], dz * nose_x - dx * nose_z }
        end
        measured.terrain = terrain
    end
    local ok, reason = check_envelope(t, measured)
    if not ok then
        release_take(reason)
        return
    end
    if just_took then
        fc_output_hold_s = {}
        local command = {
            pitch = axis_command(fc_captured, "pitch"),
            roll = axis_command(fc_captured, "roll"),
            pedals = axis_command(fc_captured, "pedals"),
            collective = axis_command(fc_captured, "collective"),
        }
        -- BL-16 Stage 3 -- the seed now comes from `flight_desired`'s
        -- own `desired` table (`build_take_seed` above), never `ai_
        -- pilot_wheel.held_targets()` directly: an unpark carries
        -- `desired` verbatim (Decision 32/Q4), a voice take only the
        -- parts stamped after this take's own seq.
        local seed, desired_at_take = build_take_seed(measured.psi_deg)
        -- BL-B154 Stage 8 (plan 1.28 (2)): every take is the one law's; a
        -- take with no law to fly was refused by `check_unpark_preconditions`.
        fc_law_kind = "one"
        local one_cfg = flight_profile.ACTIVE.one_law
        -- The testing aid `one_law.ped_stop_test` (plan 1.25 D14-11) never
        -- outlives a take.
        if type(one_cfg) == "table" and type(one_cfg.ped_stop_test) == "number" then
            one_cfg.ped_stop_test = 0.0
        end
        -- Amendment 16 (plan 1.27 D16-7): the testing aid
        -- `one_law.lift_short_test` never outlives a take either.
        if type(one_cfg) == "table" and type(one_cfg.lift_short_test) == "number" then
            one_cfg.lift_short_test = 0.0
        end
        fc_law = flight_law_one.init_at_take(
            measured, fc_limits, law_domain(command), seed, flight_profile.ACTIVE)
        -- Testing aid, BL-B154 Stage 0: the written-step aid starts its
        -- sequence again on every take of an armed session.
        if flight_step_aid ~= nil then
            safe_call(flight_step_aid.on_take)
        end
        fc_write_bias_anchor = {}
        -- Testing aid (`debug-2026-11-24b.md`, question 4): one line per
        -- take -- which seat the player is in, which capture branch ran,
        -- what it captured, the command written, and both seats' raw args
        -- on this frame. Same flag as the flight trace.
        if FLIGHT_TRACE_ENABLED then
            local seat = nil
            if ai_pilot_wheel ~= nil and ai_pilot_wheel.player_seat ~= nil then
                seat = safe_call(ai_pilot_wheel.player_seat)
            end
            debug_log(string.format(
                "flight take t=%.3f law=%s origin=%s player_seat=%s source=%s "
                .. "captured p=%s r=%s c=%s y=%s command p=%s r=%s c=%s y=%s args %s",
                t, tostring(fc_law_kind),
                tostring(fc_take_origin), tostring(seat), tostring(fc_capture_source),
                tostring(fc_captured.pitch), tostring(fc_captured.roll),
                tostring(fc_captured.collective), tostring(fc_captured.pedals),
                tostring(command.pitch), tostring(command.roll),
                tostring(command.collective), tostring(command.pedals),
                trace_axis_args()))
        end
        -- The take frame seeds `fc_law` directly and never calls `law_
        -- update` (bit-exact-at-take) -- the first ordinary frame after
        -- this one must see "due immediately", never a stale time left
        -- over from a previous active session.
        fc_law_last_update_t = nil
        fc_law_deferred_last_frame = false
        -- A standing break carried into the unpark (`desired.turn_
        -- rate_deg_s`/`turn_style`) has no field of its own on `law_
        -- init_at_take`'s seed -- layered on top via an ordinary `law_
        -- apply_goal` call, the same mechanism a live break command
        -- uses, so the rate override it sets up is identical either way.
        if fc_take_origin == "unpark" and type(desired_at_take) == "table"
            and desired_at_take.turn_rate_deg_s ~= nil
            and desired_at_take.turn_style ~= "normal"
            and seed.heading_deg ~= nil
        then
            fc_law = law_apply_goal(fc_law, {
                heading_deg = seed.heading_deg,
                turn_rate_deg_s = desired_at_take.turn_rate_deg_s,
            }, fc_limits, flight_profile.ACTIVE)
        end
        -- This take's own law state already reflects every part of
        -- `desired` the seed above considered -- record those stamps
        -- now so the very next frame's `apply_desired_changes_to_law`
        -- does not immediately re-apply the thing it was just seeded
        -- with (it would be a no-op in value, but would also clobber
        -- the just-seeded rate override above).
        if type(desired_at_take) == "table" then
            fc_applied_stamp_hdg = desired_at_take.stamp_hdg
            fc_applied_stamp_alt = desired_at_take.stamp_alt
            fc_applied_stamp_spd = desired_at_take.stamp_spd
        end
        -- Amendment 16 (plan 1.27 D16-5): a fresh take never carries a
        -- break's own height stamp forward.
        fc_break_stamp_alt = nil
        write_outputs(command_for(flight_law_one.outputs(
            fc_law, measured, flight_profile.ACTIVE), t, dt, false), nil)
        return
    end
    -- Amendment 16 (plan 1.27 D16-1): the IAS fallback, read only when
    -- there is no stored speed goal at all.
    apply_desired_changes_to_law(measured.psi_deg,
        (fc_law_kind == "one" and measured.ias_valid) and measured.ias_mps * 3.6 or nil,
        measured)
    -- BL-16 lift-vector law (plan, section A): "the law must not feed
    -- un-primed values... if the estimator is not primed, the law
    -- holds its last outputs / does not act on derivatives." Only
    -- reachable in the first fraction of a second after a mission
    -- start/reset (the estimator runs in every mode, so it is already
    -- warm long before an ordinary take) -- the shapers/integrators
    -- stay frozen this frame; the law's outputs are still written.
    if not fc_est.primed then
        write_outputs(command_for(flight_law_one.outputs(
            fc_law, measured, flight_profile.ACTIVE), t, dt, true), dt)
        if output_hold_axis(flight_profile.ACTIVE) ~= nil then
            release_take("output_hold")
        end
        return
    end
    -- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required
    -- fix 1 -- plan.md section A "Update rate, not every frame", the
    -- user's own direction, verbatim: "many of the flight control
    -- calculations... 30Hz would be plenty... interleave calculations
    -- so that not everything is calculated in a single frame" and
    -- "the axis write itself may have to stay every frame -> this is
    -- true"). The law's step (`flight_law_one.update`) runs only when due
    -- at `profile.law_hz`, with its own `dt` = time since it last ran (DCS
    -- model time, never a per-frame `dt`) -- deferred one frame on any
    -- frame the estimator step also ran (`estimator_due_this_frame`),
    -- so the two most expensive pieces of this module land on different
    -- frames at the realistic ~140 Hz DCS rate (confirmed: zero
    -- collisions over a simulated second in `test_flight_control_lua.
    -- py`'s own scheduling test). **The deferral itself only ever
    -- lasts one frame** (`fc_law_deferred_last_frame`, its own
    -- declaration comment) -- at a caller step size at or above `1/
    -- profile.law_hz` (every coarse-stepped test below, and in
    -- principle DCS running at or below `law_hz` frames/second) both
    -- would be due on every single call, and deferring unconditionally
    -- would starve the law completely rather than merely delay it.
    -- `flight_law_one.outputs` below still runs and writes every frame
    -- regardless, and the per-frame axis write the DCS export hook
    -- requires (`LuaExportBeforeNextFrame`) stays every frame by the
    -- user's own confirmation above.
    local law_is_due = law_due(t, fc_law_last_update_t, flight_profile.ACTIVE)
    if law_is_due and estimator_due_this_frame and not fc_law_deferred_last_frame then
        -- Collision: both are due this frame, and the law has not
        -- already given way once in a row -- defer the law one frame
        -- rather than let it run alongside the estimator step.
        fc_law_deferred_last_frame = true
    elseif law_is_due then
        fc_law_deferred_last_frame = false
        -- Plan amendment ("Pause... no integrator step on the resume
        -- frame beyond the existing DT_CAP rule"): every site that sets
        -- `fc_law`/`fc_law_last_update_t` to `nil` already prevents a
        -- *stale* value surviving a take/release/park/stop/reset
        -- boundary -- this guard is the one gap that leaves, a model-
        -- time jump (DCS paused/resumed, or a mission-time
        -- discontinuity) landing on an already-active session, where
        -- the top-level `dt > DT_CAP` branch above already caught the
        -- jump itself (freezing everything that frame, including
        -- `fc_law_last_update_t`) -- the frame right AFTER it has a
        -- small, ordinary frame `dt`, but `t - fc_law_last_update_t`
        -- would still span the whole gap. Falls back to this frame's
        -- own small `dt`, the same "treat it as a fresh start" posture
        -- `fc_law_last_update_t == nil` already gets.
        local law_dt = dt
        if fc_law_last_update_t ~= nil and (t - fc_law_last_update_t) <= DT_CAP then
            law_dt = t - fc_law_last_update_t
        end
        local prev_turn_mode = fc_law.turn_mode
        local prev_rate_override = fc_law.rate_override_deg_s
        local prev_bank_hold = fc_law.bank_hold_deg
        fc_law = flight_law_one.update(fc_law, law_dt, measured, fc_limits, flight_profile.ACTIVE)
        fc_law_last_update_t = t
        fc_debug_law_update_count = fc_debug_law_update_count + 1
        -- BL-B154 (plan section 3, U71, U73): the one law's hand-back, in
        -- the same step, through the existing release and its urgent line.
        if fc_law_kind == "one" and fc_law.handback_reason ~= nil then
            release_take(fc_law.handback_reason)
            return
        end
        -- BL-B154 amendment 14 (plan 1.25 D14-8, Co-moving Fields): the one
        -- law's speed-up for control changed the stored speed goal this step.
        -- The same value goes to the desired state in the same frame (the
        -- status, the readback and an unpark carry it), its stamp taken as
        -- applied so the next frame does not apply it back.
        if fc_law_kind == "one" and fc_law.speed_up_now and flight_desired ~= nil
            and law_is_finite(fc_law.speed_goal_mps)
        then
            safe_call(function()
                flight_desired.write_internal({ ias_kmh = fc_law.speed_goal_mps * 3.6 })
            end)
            local written = safe_call(flight_desired.get)
            if type(written) == "table" then
                fc_applied_stamp_spd = written.stamp_spd
            end
        end
        -- BL-16 Stage 3 (section 1, "Heading reference" / Co-moving
        -- table) -- the roll-out settle (turn -> heading) and the break
        -- settle (the rate override clearing) each write the settled
        -- heading back into `desired`, converted into `HEADING_REF`'s
        -- own reference, so a later unpark (or the status line) reports
        -- what the law actually settled on rather than a stale
        -- pre-settle value. Guarded on `flight_desired` existing, same
        -- posture as every other cross-module call in this file.
        if flight_desired ~= nil then
            if prev_turn_mode and not fc_law.turn_mode then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                    })
                end)
            elseif prev_rate_override ~= nil and fc_law.rate_override_deg_s == nil then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                        clear_turn_rate = true,
                    })
                end)
                -- Amendment 16 (plan 1.27 D16-5): the break's own
                -- roll-out, the heading settled in band (never at a
                -- hand-back or a park, since this branch only runs while
                -- the law keeps flying); `seam_break_roll_out` itself
                -- gates on the one law.
                seam_break_roll_out(measured)
            -- LV-3 amendment, section F -- a held bank ending at lambda
            -- = 0 writes the settled heading back the same way, so a
            -- later unpark (or the status line) sees "heading", never
            -- a stale "bank" mode (`write_internal`'s own heading
            -- branch also clears `bank_hold_deg`, finding 6).
            elseif prev_bank_hold ~= nil and fc_law.bank_hold_deg == nil then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                    })
                end)
            end
        end
    end
    local command = command_for(flight_law_one.outputs(
        fc_law, measured, flight_profile.ACTIVE), t, dt, true)
    -- Testing aid, BL-B154 Stage 0 (`flight_step_aid.lua`): while armed,
    -- the written step goes on top of the law's command, outside the law.
    if flight_step_aid ~= nil and flight_step_aid.ARMED then
        local offsets = safe_call(function()
            return flight_step_aid.offsets(dt, {
                in_band = fc_law.in_band_altitude == true and fc_law.in_band_speed == true,
                agl_m = measured.h_m,
                sink_mps = -measured.w_mps,
                protective = fc_law.floor_binding == true or fc_law.terrain_binding == true
                    or fc_law.pedal_binding == true,
            }, command)
        end)
        if type(offsets) == "table" then
            for axis, off in pairs(offsets) do
                if law_is_finite(command[axis]) and law_is_finite(off) then
                    command[axis] = command[axis] + off
                end
            end
        end
    end
    -- Debug API (`debug_api.lua`, testing aid): a single control movement
    -- or a held control goes on top of the law's command, outside the law.
    if debug_api ~= nil and debug_api.ENABLED then
        safe_call(function() debug_api.apply(t, measured.h_m, command) end)
    end
    write_outputs(command, dt)
    if output_hold_axis(flight_profile.ACTIVE) ~= nil then
        release_take("output_hold")
    end
end

-- Every frame, from `LuaExportBeforeNextFrame` (Decision 23).
local function run_flight_control(t)
    local dt = 0.0
    if fc_last_frame_t ~= nil then
        dt = t - fc_last_frame_t
    end
    fc_last_frame_t = t
    -- BL-B154 Stage 0, trace only: the frame rate, as the last frame's dt
    -- and the frames since the previous trace line.
    if FLIGHT_TRACE_ENABLED then
        fc_est.frame_dt = dt
        fc_est.trace_frames = (fc_est.trace_frames or 0) + 1
    end

    -- BL-16 lift-vector law, Stage LV-0 (`plans/flight-lift-vector/
    -- plan.md`): the estimator runs here, every frame, in every mode
    -- (so it is warm at a take) -- unlike everything below this point,
    -- which is gated on `fc_mode`. `est_due` is checked BEFORE any of
    -- the estimator's own `LoGet*` reads (`read_estimator_raw`) so an
    -- off-due frame (most of them, at ~140 Hz against `law_hz`'s 30)
    -- costs only the two comparisons inside `est_due` -- the
    -- perf-plan-review's own "gate the read, not only the use."
    local flight_profile_active = flight_profile.ACTIVE
    -- Captured for `run_active_frame` below (review-lv1.md, required
    -- fix 1): the frame the estimator step actually consumed must never
    -- also carry `law_update`'s own step, so the flag that gates the
    -- estimator's `LoGet*` reads is the same flag that defers the law.
    local estimator_due_this_frame = est_due(fc_est, t, flight_profile_active)
    if estimator_due_this_frame then
        local raw = read_estimator_raw(t, flight_profile_active.velocity_source)
        local ran = est_sample(fc_est, t, raw, flight_profile_active)
        if ran and FLIGHT_TRACE_ENABLED then
            local dbg_axis, dbg_off, dbg_hold = nil, nil, nil
            if debug_api ~= nil and debug_api.ENABLED then
                dbg_axis, dbg_off = debug_api.pulse_state()
                dbg_hold = debug_api.hold_state()
            end
            flight_trace_log(format_trace_line(t, fc_est, raw, fc_law, fc_mode, fc_last_command)
                .. " " .. trace_axis_args() .. " " .. trace_write_bias()
                .. " dbg_axis=" .. tostring(dbg_axis) .. " dbg_off=" .. tostring(dbg_off)
                .. " dbg_hold=" .. tostring(dbg_hold))
            fc_est.trace_frames = 0
        end
        fc_debug_estimator_sample_count = fc_debug_estimator_sample_count + 1
    end

    -- `is_parked()` unknown (ai_pilot_wheel failed to load) is treated
    -- the same as "stay off" -- never a licence to assume unparked
    -- (module docstring; this is the one place that default is made).
    local is_parked = nil
    if ai_pilot_wheel ~= nil then
        is_parked = safe_call(ai_pilot_wheel.is_parked)
    end

    -- Required Fix 2 (review-s12.md) -- the off->armed self-arm edge
    -- tracker. A rising edge (not parked last frame, parked this one)
    -- while `fc_mode == "off"` opens the self-arm window; unparking
    -- closes it again. `fc_was_parked` itself is never reset by `on_
    -- stop`/`reset`, so a reset that happens while still parked is not
    -- mistaken for a fresh edge on the very next frame. `is_parked ==
    -- nil` (unknown) is folded into "not parked" here, same as the
    -- module's own "unknown == off" default above.
    local is_parked_now = is_parked == true
    if not is_parked_now then
        fc_off_armable_since_edge = false
    elseif fc_was_parked ~= true and fc_mode == "off" then
        fc_off_armable_since_edge = true
    end
    fc_was_parked = is_parked_now

    -- M0-J (flight 9): track the voice-take capture's "last steady"
    -- fallback every frame, regardless of mode -- a take can land on
    -- any frame.
    update_live_seat_tracking()

    -- M0-J (flight 9): while armed (parked), track the unpark-take's
    -- own capture source -- the pilot set from the last frame the stow
    -- arg read fully stowed, before the two sets' cross-fade begins.
    -- Left untouched on every other frame, including the unpark frame
    -- itself (by then the arg has already fallen well below the
    -- threshold), so it keeps the last good snapshot through the fade.
    if fc_mode == "armed" then
        local stowed_raw = nil
        if ai_pilot_wheel ~= nil then
            stowed_raw = safe_call(ai_pilot_wheel.stick_park_raw)
        end
        if type(stowed_raw) == "number" and stowed_raw >= STOWED_THRESHOLD then
            local tracked = capture_from_seat("pilot")
            if tracked ~= nil then
                fc_last_stowed_pilot_capture = tracked
            end
        end
    end

    -- Self-arm on the park edge while he already has the controls
    -- (Decision 24: a mode-1 active/taking Lua goes to armed by itself).
    if is_parked == true and (fc_mode == "active" or fc_mode == "taking") then
        fc_captured = {}
        fc_pending_take_seq = nil
        fc_mode = "armed"
        fc_arm_last_t = t
        -- Fresh armed session: forget whatever the previous one tracked
        -- (the same "stale leak across a session boundary" the `fc_goal_
        -- *` fix above guards against). The unpark-take rebuilds `fc_
        -- law` from scratch at `law_init_at_take` -- never resumes this
        -- session's shaper/integrator state.
        fc_last_stowed_pilot_capture = nil
        fc_law = nil
        fc_law_kind = nil
        fc_break_stamp_alt = nil
        fc_law_last_update_t = nil
        fc_law_deferred_last_frame = false
        fc_last_command = nil
        return
    end

    -- Stage 2 (`plans/flight-desired-state/plan.md`, refinement 3) --
    -- the second self-arm clause: he was `off` (the player flying) and
    -- parks. Every park now gives him the overlay as long as body-
    -- layer's lease is fresh, replacing the old `arm` message's own
    -- `off -> armed` row. Lease NOT fresh (body-layer down, or never
    -- sent one) leaves him `off` -- the player keeps the controls, same
    -- as today when no `arm` had ever arrived. **Edge-triggered, not
    -- level-triggered (review-s12.md Required Fix 2, Q6):**
    -- `fc_off_armable_since_edge` is only true from a genuine park
    -- rising edge onward (set above) and is cleared by `on_stop`/
    -- `reset` -- a reset while still parked leaves `fc_mode == "off"`
    -- and `is_parked == true` indefinitely, which the bare level check
    -- this replaces re-armed the instant a fresh lease next arrived,
    -- with no unpark/re-park having happened.
    if is_parked == true and fc_mode == "off" and fc_off_armable_since_edge then
        local lease_fresh = fc_arm_last_t ~= nil
            and (t - fc_arm_last_t) <= fc_limits.arm_lease_s
        if lease_fresh then
            fc_mode = "armed"
            fc_last_stowed_pilot_capture = nil
            fc_law = nil
            fc_law_kind = nil
            fc_break_stamp_alt = nil
            fc_law_last_update_t = nil
            fc_law_deferred_last_frame = false
            fc_last_command = nil
        end
        return
    end

    -- Unpark-take, while armed and the park signal has fallen.
    if is_parked == false and fc_mode == "armed" then
        local lease_fresh = fc_arm_last_t ~= nil
            and (t - fc_arm_last_t) <= fc_limits.arm_lease_s
        if not UNPARK_TAKE_ENABLED then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "disabled"
            fc_last_stowed_pilot_capture = nil
            return
        end
        if not lease_fresh then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "lease"
            fc_last_stowed_pilot_capture = nil
            return
        end
        local ok, cause = check_unpark_preconditions()
        if not ok then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = cause
            fc_last_stowed_pilot_capture = nil
            return
        end
        -- Decision 24, capture source corrected by M0-J (flight 9): the
        -- pilot set (1100-1103) from the last frame it read fully
        -- stowed, tracked above while armed -- never a fresh read at
        -- the edge itself, which is already partway through the two
        -- sets' cross-fade. Falls back to a fresh read only if armed
        -- was entered and exited again before any frame ever reached
        -- the threshold (should not happen outside a test harness).
        local values = fc_last_stowed_pilot_capture
        fc_capture_source = "stowed_pilot"
        fc_capture_seat = "pilot"
        if values == nil then
            values = capture_from_seat("pilot")
            fc_capture_source = "fresh_pilot"
        end
        fc_last_stowed_pilot_capture = nil
        if values == nil then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "on_ground"
            return
        end
        fc_captured = values
        fc_mode = "active"
        fc_take_origin = "unpark"
        -- Stage 2 (`plans/flight-desired-state/plan.md`): the `arm`
        -- message (and its own `seq`) is gone -- the lease that self-
        -- arms this session is unnumbered (`handle_flight_lease_
        -- command` below). There is no seq to echo back as `fc_take_
        -- seq`; `decide_flight_control`'s own unpark branch never
        -- compares it against anything (it only *adopts* it when not
        -- nil), so `nil` here is exactly as meaningful as the arm
        -- message's own seq was.
        fc_take_seq = nil
        fc_takeover_mode = snapshot_takeover_mode()
        fc_release_reason = nil
        fc_refuse_cause = nil
        run_active_frame(t, dt, true)
        return
    end

    if fc_mode == "taking" then
        local values, source, seat = resolve_capture_values()
        if values == nil then
            -- else: stays "taking", retries next frame.
            return
        end
        fc_captured = values
        fc_capture_source = source
        fc_capture_seat = seat
        fc_mode = "active"
        fc_take_seq = fc_pending_take_seq
        fc_pending_take_seq = nil
        fc_takeover_mode = snapshot_takeover_mode()
        fc_release_reason = nil
        fc_refuse_cause = nil
        run_active_frame(t, dt, true)
        return
    end

    if fc_mode == "active" then
        -- D11-1 (plan 1.21): the lease is the take's precondition for the
        -- whole take, either law. Lost, the Mac can neither change a goal
        -- nor send a hand-back, so the rule lives here. Model time keeps
        -- running in a pause, and so does the lease channel, so a pause
        -- does not age the lease.
        if fc_arm_last_t == nil or (t - fc_arm_last_t) > fc_limits.link_lost_handback_s then
            release_take("link_lost")
            return
        end
        run_active_frame(t, dt, false, estimator_due_this_frame)
        return
    end

    -- "off" or "armed" with no edge this frame: nothing to write.
end

-- 5 Hz status push, same cadence as every other per-frame feed
-- (`telemetry`/`sight_servo`/`ai_pilot_wheel`). `fc_in_band_*` reads
-- `fc_law`'s own fields (`law_update`'s A9 computation), `null` while
-- `fc_law` is `nil` (off/taking/armed -- nothing to be "in band" of
-- yet). `fc_limit_hit` is still always `false` -- no consumer needs it
-- this stage (A9: the bands feed only `in_band` and M4's settle test).
local function push_flight_control_state(t)
    if client == nil then
        return
    end
    -- `json_escape_string` already returns a quoted literal (`core.
    -- lua`: `return "\"" .. escaped .. "\""`) -- `ai_pilot_wheel.lua`'s
    -- own `push_ai_pilot_wheel_state` wraps its result in a second pair
    -- of quotes (`'"' .. json_escape_string(value) .. '"'`), which
    -- double-quotes every non-null string field on that wire and
    -- produces invalid JSON (confirmed: `json.loads` rejects it) --
    -- found while building this function from the same idiom and
    -- actually running the output through a Lua interpreter, which
    -- nothing exercising that sibling function does today. Not fixed
    -- here (out of scope for this module); see `plans/flight-control/
    -- implementation.md`'s "Mode 1, Stage M1" section.
    local function text_or_null(value)
        if value == nil then
            return "null"
        end
        return json_escape_string(value)
    end
    local function bool_or_null(value)
        if value == nil then
            return "null"
        end
        if value then
            return "true"
        end
        return "false"
    end

    local measured_heading = nil
    local self_data = safe_call(LoGetSelfData)
    if type(self_data) == "table" and type(self_data.Heading) == "number" then
        measured_heading = math.deg(self_data.Heading)
    end

    -- Plain telemetry passthrough, same reasoning as `measured_heading`
    -- above: body-layer's own `_axes_current_*` helpers fall back to
    -- this when `flight_authority_state`'s own desired-state mirror
    -- (`fd_alt`/`fd_ias`) has nothing yet -- there is no AI pilot here
    -- reporting its own held value the way mode 2's overlay readback
    -- does.
    local measured_agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local radar_dist, radar_valid = safe_call(LoGetRadarAltimeter)
    local agl_source = nil
    local measured_altitude = nil
    if radar_valid then
        agl_source = "radar"
        measured_altitude = radar_dist
    elseif measured_agl ~= nil then
        agl_source = "dcs"
        measured_altitude = measured_agl
    end
    local measured_ias_mps = safe_call(LoGetIndicatedAirSpeed)
    local measured_speed = nil
    if type(measured_ias_mps) == "number" then
        measured_speed = measured_ias_mps * 3.6
    end

    -- Slip-ball calibration readout (sortie 2026-11-20, `aircraft-layer/
    -- research/2026-11-20-slip-ball-recon.md`) -- read every status push,
    -- in every `fc_mode`, so a pilot-flown calibration flight (Petrovich
    -- never holding the controls) can still read these. Read-only: not
    -- consulted by `law_*` at all yet (sign/scale unmeasured).
    local slip_ball_pilot_raw = safe_call(
        function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.pilot) end)
    local slip_ball_operator_raw = safe_call(
        function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.operator) end)
    -- Cross-check only (finding (a)'s own unresolved-nil-return risk) --
    -- `LoGetSlipBallPosition` may not exist/return nil on this module;
    -- `safe_call` reports that the same way it reports any other failed
    -- read, as `nil`, which `fmt_num_or_null` already turns into `null`.
    local slip_ball_lo_api = safe_call(LoGetSlipBallPosition)

    -- M3 (`plans/flight-lift-vector/plan.md`, Implementation Plan item
    -- 4) -- the status line's own terrain/floor fields, `nil` whenever
    -- there is no active law (`fc_law == nil`) to read them off.
    local fc_floor_eff_m = nil
    if fc_law ~= nil then
        fc_floor_eff_m = fc_limits.floor_agl_m
        if fc_law.alt_goal_ref == "agl" then
            fc_floor_eff_m = math.min(fc_limits.floor_agl_m, fc_law.alt_goal_m)
        end
    end
    local fc_terrain_n = #fc_terrain.points
    local fc_terrain_age_s = nil
    if fc_terrain.received_t ~= nil then
        fc_terrain_age_s = t - fc_terrain.received_t
    end

    local ok, err = client:send('{"t":' .. string.format("%.3f", t)
        .. ',"fc_mode":"' .. fc_mode .. '"'
        -- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`) --
        -- `fc_take_seq`/`fc_goal_seq`/`fc_last_cmd_seq`/`fc_goal_*` are
        -- gone from this line. The ack a take/release/set needs now
        -- rides `flight_desired`'s own `fd_acks` (one numbered channel,
        -- section 5); the commanded heading/altitude/speed Petrovich is
        -- holding is `flight_desired`'s own `fd_*` desired-state fields
        -- (section 1), not a second copy here.
        .. ',"fc_take_origin":' .. text_or_null(fc_take_origin)
        .. ',"fc_takeover_mode":' .. text_or_null(fc_takeover_mode)
        -- BL-B154: which law flies this take, "rules" or "one"; null with none.
        .. ',"fc_law_kind":' .. text_or_null(fc_law_kind)
        .. ',"fc_measured_heading":' .. fmt_num_or_null(measured_heading)
        .. ',"fc_measured_altitude":' .. fmt_num_or_null(measured_altitude)
        .. ',"fc_measured_speed":' .. fmt_num_or_null(measured_speed)
        .. ',"fc_in_band_heading":' .. bool_or_null(fc_law and fc_law.in_band_heading)
        .. ',"fc_in_band_altitude":' .. bool_or_null(fc_law and fc_law.in_band_altitude)
        .. ',"fc_in_band_speed":' .. bool_or_null(fc_law and fc_law.in_band_speed)
        .. ',"fc_agl_source":' .. text_or_null(agl_source)
        .. ',"fc_release_reason":' .. text_or_null(fc_release_reason)
        .. ',"fc_refuse_cause":' .. text_or_null(fc_refuse_cause)
        .. ',"fc_reset_epoch":' .. fmt_int_or_null(fc_reset_epoch)
        .. ',"fc_limit_hit":false'
        .. ',"fc_axes_pitch":' .. tostring(FC_AXES_ENABLED.pitch)
        .. ',"fc_axes_roll":' .. tostring(FC_AXES_ENABLED.roll)
        .. ',"fc_axes_pedal":' .. tostring(FC_AXES_ENABLED.pedals)
        .. ',"fc_axes_collective":' .. tostring(FC_AXES_ENABLED.collective)
        .. ',"fc_slip_ball_pilot_raw":' .. fmt_num_or_null(slip_ball_pilot_raw)
        .. ',"fc_slip_ball_operator_raw":' .. fmt_num_or_null(slip_ball_operator_raw)
        .. ',"fc_slip_ball_lo_api":' .. fmt_num_or_null(slip_ball_lo_api)
        -- BL-16 lift-vector law, LV-0 (`plans/flight-lift-vector/
        -- plan.md`, Implementation Plan item 1) -- the estimator's own
        -- shadow fields, in every `fc_mode` (the estimator runs
        -- unconditionally, same reasoning as the slip-ball readout
        -- above). Never `null` in practice -- `fc_est`'s fields start
        -- at `0.0` and only ever get overwritten with a finite number
        -- (`fmt_num_or_null` only matters here for a stray NaN).
        .. ',"fc_est_a_f":' .. fmt_num_or_null(fc_est.a.f)
        .. ',"fc_est_a_r":' .. fmt_num_or_null(fc_est.a.r)
        .. ',"fc_est_a_u":' .. fmt_num_or_null(fc_est.a.u)
        .. ',"fc_est_v_g":' .. fmt_num_or_null(fc_est.v_g)
        .. ',"fc_est_v_g_f":' .. fmt_num_or_null(fc_est.v_g_f)
        .. ',"fc_est_phi_dot":' .. fmt_num_or_null(fc_est.euler.phi_dot)
        .. ',"fc_est_theta_dot":' .. fmt_num_or_null(fc_est.euler.theta_dot)
        .. ',"fc_est_psi_dot":' .. fmt_num_or_null(fc_est.euler.psi_dot)
        .. ',"fc_est_ball":' .. fmt_num_or_null(fc_est.ball)
        .. ',"fc_est_lambda":' .. fmt_num_or_null(fc_est.lambda)
        -- M3 status fields (Implementation Plan item 4).
        .. ',"fc_floor_eff_m":' .. fmt_num_or_null(fc_floor_eff_m)
        .. ',"fc_terrain_n":' .. tostring(fc_terrain_n)
        .. ',"fc_terrain_age_s":' .. fmt_num_or_null(fc_terrain_age_s)
        .. ',"fc_terrain_w_floor":' .. fmt_num_or_null(fc_law and fc_law.dbg_terrain_w_floor)
        .. ',"fc_terrain_binding":' .. bool_or_null(fc_law and fc_law.terrain_binding)
        -- Floor protection -- needed means needed (2026-11-28) --
        -- beyond the plan's own text, same posture as `fc_terrain_
        -- binding`/`fc_pedal_binding` below, added so the live cards
        -- can watch the new mechanism without reading the trace log.
        .. ',"fc_floor_binding":' .. bool_or_null(fc_law and fc_law.floor_binding)
        .. ',"fc_speed_giving":' .. bool_or_null(fc_law and ((fc_law.dbg_shortfall or 0.0) > 0.0))
        -- Low-speed yaw authority amendment, section D -- `fc_pedal_
        -- binding` (same `bool_or_null` wiring as `fc_terrain_binding`)
        -- and the two live-learned ceilings, so a flight can be checked
        -- against the probe's own measured ceiling without re-reading
        -- the trace.
        .. ',"fc_pedal_binding":' .. bool_or_null(fc_law and fc_law.pedal_binding)
        .. ',"fc_pedal_ceiling_positive":' .. fmt_num_or_null(fc_pedal_ceiling.positive)
        .. ',"fc_pedal_ceiling_negative":' .. fmt_num_or_null(fc_pedal_ceiling.negative)
        .. '}\n')
    if not ok then
        debug_log("flight-control send failed: " .. tostring(err))
        client:close()
        client = nil
    end
end

-- Mission restart / `LuaExportStop` / ownship death all reset to "off"
-- (Decision, Co-moving row 15) -- `run_flight_control`'s own envelope
-- check already covers a live "dead" edge; this covers the other two.
local function on_stop()
    fc_mode = "off"
    fc_captured = {}
    fc_take_seq = nil
    fc_pending_take_seq = nil
    fc_take_origin = nil
    fc_arm_last_t = nil
    -- Required Fix 2 (review-s12.md, Q6) -- the self-arm edge window
    -- itself, not `fc_was_parked` (the raw physical state, which this
    -- reset must NOT touch -- see its own declaration comment above).
    fc_off_armable_since_edge = false
    fc_release_reason = nil
    fc_refuse_cause = nil
    fc_takeover_mode = nil
    fc_last_frame_t = nil
    fc_last_stowed_pilot_capture = nil
    fc_last_steady_values = nil
    fc_last_steady_seat = nil
    -- The learnt write bias lives for the mission (kept across takes);
    -- a stop/restart -- or a body-layer `reset(epoch)`, which reuses
    -- this -- starts again from `write_bias_seed`.
    fc_write_bias = {}
    fc_write_bias_anchor = {}
    -- Low-speed yaw authority amendment, section A -- `fc_pedal_
    -- ceiling` is module state like `fc_write_bias` above, same reset
    -- edges.
    fc_pedal_ceiling = {}
    fc_capture_seat = nil
    fc_law = nil
    fc_law_kind = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
    fc_break_stamp_alt = nil
    -- BL-16 lift-vector law, LV-0 (Co-moving Fields: "estimator ring
    -- buffers and running averages... dt > DT_CAP, mission stop,
    -- reset(epoch), first frame") -- the estimator lives outside `fc_
    -- law` and is never reset by an ordinary mode change (it runs in
    -- every mode), but a mission stop/restart is a genuine discontinuity
    -- the same way a model-time gap inside `est_sample` is.
    est_reset(fc_est)
    -- M3 Co-moving: `fc_terrain` lives outside `fc_law`, like the
    -- estimator -- same "mission stop/restart, reset(epoch)" reset
    -- edges, never an ordinary mode change.
    fc_terrain = { seq = nil, points = {}, received_t = nil }
end

-- Body-layer process-start reset (BL-16 sortie 2026-11-20, `docs/
-- acceptance/2026-11-20-sortie-feedback.md` -- user: "if body layer
-- resets, it could send a reset signal ... then body and collector
-- would match", and on the stick: "yes let go. A service reset is
-- error situation"). Reuses `on_stop` above. **BL-16 Stage 3**: the
-- staleness floor this used to reconcile (`fc_last_cmd_seq`) is gone
-- from this module -- it is `flight_desired`'s own `fd_epoch`/`fd_
-- last_seq` now (one channel, one floor, reset by `commands.lua`'s
-- `handle_reset_command` calling `flight_desired.reset` directly), so
-- this function only clears its own diagnostic echo. Idempotent and
-- safely re-sendable, same posture as every other `reset(epoch)`.
local function reset(epoch)
    on_stop()
    fc_reset_epoch = epoch
end

M.request_take = request_take
M.request_release = request_release
M.handle_flight_lease_command = handle_flight_lease_command
M.run_flight_control = run_flight_control
M.push_flight_control_state = push_flight_control_state
M.on_stop = on_stop
M.reset = reset

-- `plans/flight-desired-state/plan.md`, section 2 -- the one read-only
-- getter `flight_desired.lua` needs to derive `fd_mode`/`fd_mode_cause`
-- without this module's own locals (`dofile`-loaded chunks share no
-- locals, only `_G`/`M`). Same "read-only mirror" posture as `ai_pilot_
-- wheel.lua`'s own `is_parked`/`player_seat`/`held_targets` getters.
M.mode_info = function()
    return {
        mode = fc_mode,
        release_reason = fc_release_reason,
        refuse_cause = fc_refuse_cause,
    }
end

-- LV-1 amendment, section A -- `flight_desired.lua`'s own `reseed_from_
-- measured` needs the estimator's averaged bank (the take rule's own
-- "5 deg rule" input) and the same takeover threshold `law_init_at_
-- take` uses, so its status-line mirror picks the same `hdg_mode` the
-- law itself just chose. Same read-only-getter posture as `mode_info`
-- above.
M.get_phi_bar = function()
    return fc_est.phi_bar
end

M.takeover_level_bank_deg = function()
    return fc_limits.takeover_level_bank_deg
end

-- LV-3 amendment, section F -- `flight_desired.lua`'s own `reseed_
-- from_measured` mirrors the take rule's own lambda = 0 override (a
-- banked take holds heading, not the bank, at hover); `nil` only
-- before the estimator primes, same posture as `get_phi_bar`.
M.get_lambda = function()
    return fc_est.lambda
end

-- LV-3 amendment, section B -- the blended measured speed `V_m`, for
-- `flight_desired.lua`'s own `reseed_from_measured` (so a reseed's
-- `desired.ias_kmh` means "ground speed along the nose" near hover too,
-- not bare IAS). `nil` whenever either input is unavailable (not
-- primed yet, or `LoGetIndicatedAirSpeed` itself failed this poll) --
-- the caller's own existing IAS fallback covers that case.
M.get_take_speed_kmh = function()
    if not fc_est.primed then
        return nil
    end
    local ias_mps = safe_call(LoGetIndicatedAirSpeed)
    if type(ias_mps) ~= "number" then
        return nil
    end
    local lambda = fc_est.lambda or 1.0
    local v_g_f_kmh = (fc_est.v_g_f or 0.0) * 3.6
    return lambda * (ias_mps * 3.6) + (1.0 - lambda) * v_g_f_kmh
end

-- BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required fix
-- 1) -- diagnostic-only, never on any wire (see the counters' own
-- declaration comment). `test_flight_control_lua.py`'s own scheduling
-- test is the only reader.
M.debug_scheduling_counts = function()
    return {
        estimator_sample = fc_debug_estimator_sample_count,
        law_update = fc_debug_law_update_count,
    }
end

-- The goal functions the frame applies to the one law's state, pure over
-- an explicit state table, exported for `tests/test_flight_control_goals.py`
-- to call directly with no DCS mock.
M.law_apply_goal = law_apply_goal
M.law_break_goal = law_break_goal
M.law_break_roll_out = law_break_roll_out
M.law_turn_rate_at_bank = law_turn_rate_at_bank
M.law_lambda = law_lambda

-- Decision 28's rotor RPM seam, exported for the same reason -- a
-- dedicated unit test (`tests/test_flight_control_lua.py`'s own
-- `TestReadRotorRpmPct`) needs to call it directly rather than only
-- indirectly through `read_measured()`/the full per-frame loop.
M.read_rotor_rpm_pct = read_rotor_rpm_pct
M.read_engine_rpm_pct = read_engine_rpm_pct

-- BL-16 lift-vector law, LV-0 -- the estimator's own ring-buffer math
-- and Euler-rate transform, exported for a dedicated real-Lua suite
-- (`tests/test_flight_control_estimator.py`) to drive directly, no DCS
-- mock needed (none of these read a `LoGet*` global).
M.est_ring_new = est_ring_new
M.est_ring_push = est_ring_push
M.est_ring_slope = est_ring_slope
M.est_ring_mean = est_ring_mean
M.est_euler_rates = est_euler_rates
M.est_reset = est_reset
M.est_sample = est_sample

-- Low-speed yaw authority amendment (2026-11-28), section A -- a test-
-- only accessor for `fc_write_bias.pedals` (the module-private write-
-- bias learner's own state), same posture as the `est_*` exports
-- above: production code never calls this (it reads the module state
-- `command_for`/`learn_write_bias` already mutate directly), it exists
-- so a real-Lua test can observe the Finding-3 mutual-exclusion gate's
-- own effect (a sustained pin against the pedal ceiling must leave
-- this value where it was, never read as a write-bias drift) without
-- the flag-gated flight trace, whose own `FLIGHT_TRACE_ENABLED` is
-- computed once at module-load time from `lfs.writedir()` -- a real
-- DCS-only global no test harness mocks, so no test driver can turn it
-- on after the fact.
M.debug_get_write_bias_pedals = function()
    return fc_write_bias.pedals
end

return M
