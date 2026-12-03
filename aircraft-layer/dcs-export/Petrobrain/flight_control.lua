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
comparing its per-part stamps against what this module last applied --
`law_apply_goal`/`law_init_at_take`/`law_update`/
`law_outputs`, a handful of pure functions over an explicit state
table (never the module's own flat locals) so a toy-plant test can
drive them with no DCS mock at all (`plans/flight-control/plan.md`:
"the law above, as pure functions over a state table so luajit can
test them"). Output is the law's own shaped command, still through the
same per-frame write stage M1 built (rate-limit, saturate, the always-
on wobble, `LoSetCommand`) -- at the instant of a take, every law
integrator is solved so the first frame's output equals the captured
value exactly ("the output is continuous at take, bit-exact",
Decision 24), and only diverges from there as the shaper and lift-
vector corrections converge the aircraft onto its goal. **Every gain in
the law is a first-cut placeholder** -- M0-E (the deliberate step-
response probe) was never flown; see the "M2 control law constants"
block below for what each one would want measured and why it is not
yet. M3 (terrain floor) and M4 (SAU) are not built here.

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
    break_max_height_loss_m = 100.0,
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
    break_max_height_loss_m = { lo = 0.0, hi = 1000.0 },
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
-- Debug 2026-11-30 (sortie 12, Cause B): the smallest vertical lift
-- component, as a fraction of g, the tilt feed-forwards may divide by
-- (`law_tilt_ff_up`). First cut, from the diagnosis: 0.7 g, i.e. a
-- vertical demand of at most -0.3 g -- the same number as `profile.
-- a_u_d_down_max_g`, so inside `law_update` this floor never binds on
-- its own; it is the guard for every other caller (the take path reads
-- MEASURED acceleration) and for any future unbounded demand.
local TILT_FF_MIN_UP_G = 0.7
-- Sortie 12 design batch, item 1: the routine sink wall's own upward
-- contribution to `a_u_d` is clamped at this fraction of g. The plan's
-- number ("clamped to +0.3 g"), the mirror of step 1's -0.3 g bound
-- (`profile.a_u_d_down_max_g`).
local SINK_WALL_MAX_G = 0.3

-- "Fly it like the pilot" (2026-11-30), section C(a) -- the speed-
-- feed-forward's own glitch bound: a per-step blended-speed change past
-- this (~1 g, well beyond any level-flight speed change) is treated as
-- a sensor glitch and contributes nothing, never a plausible default.
-- A shape literal (the bound is about what a glitch looks like, not a
-- gain Petrovich flies with), same posture as `GRAVITY_MPS2` above.
local PEDAL_SPEED_GLITCH_MPS2 = 10.0

-- BL-B150 Stage 1: lever travel stop to stop, in `u_c` units (-1..+1).
local LEVER_TRAVEL = 2.0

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
-- read) -- not a new, unverified Lua call pattern, only a new arg id
-- with unconfirmed calibration. One flag flips the source; nothing
-- else in the law changes. Ships with `"dummy"` -- the swap to
-- `"arg_proxy"` is a one-line flip once a flight confirms arg 42
-- tracks rotor RPM and resolves its calibration.
-- Calibrated 2026-11-25 (fifth re-fly, RPM calibration flight,
-- `docs/acceptance/2026-11-24-sortie-feedback.md`): "gauge % = arg x
-- 110" fit all six of the user's three reference-state readings
-- (engine and rotor) within 1.1%, confirming the dial's top mark is
-- 110%, not 100% -- the 2026-11-19 guess corrected. Flips the source
-- to live.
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
    return raw * ROTOR_RPM_ARG_SCALE_MAX_PCT, true -- calibration unconfirmed -- owed by the next flight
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

local function law_wrap180(deg)
    local r = law_wrap360(deg + 180.0) - 180.0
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

-- BL-16 lift-vector law, Stage LV-1 (`plans/flight-lift-vector/
-- plan.md`, sections D/E): the lift-vector feed-forward helpers,
-- shared by `law_init_at_take` (evaluated against the *measured*
-- acceleration, so the take's own target equals the measured attitude
-- exactly -- section I) and `law_update` (evaluated against the
-- *desired* acceleration each frame -- section D). `a_u` is the
-- vertical component only (no gravity in it, the estimator's own `a_u`
-- -- gravity is added back here, once, which is what makes `g + a_u`
-- the lift vector's own vertical component).
--
-- Debug 2026-11-30 (sortie 12, Cause B, `plans/flight-lift-vector/
-- debug-2026-11-30-s12.md`; "sane values, always"): the denominator
-- `g + a_u` is floored at `TILT_FF_MIN_UP_G` of g. Unfloored, a large
-- negative `a_u` (sortie 12: -7 m/s^2) amplified both tilt feed-
-- forwards 3.5x, and the form is 0/0 or flips sign at/through -1 g.
-- `law_tilt_ff_up` is that floored vertical component, shared by both.
-- A non-finite `a_u` reads as level flight (1 g up), never propagated.
local function law_tilt_ff_up(a_u)
    if not law_is_finite(a_u) then
        return GRAVITY_MPS2
    end
    return GRAVITY_MPS2 + math.max(a_u, -(1.0 - TILT_FF_MIN_UP_G) * GRAVITY_MPS2)
end

local function law_phi_ff_deg(a_r, a_u)
    return math.deg(math.atan(a_r / law_tilt_ff_up(a_u)))
end

local function law_theta_ff_deg(a_f, a_u, c_theta)
    return -c_theta * math.deg(math.atan(a_f / law_tilt_ff_up(a_u)))
end

-- Debug 2026-11-30 (sortie 12, Cause B) -- the largest bank TARGET
-- (`phi_d`) the law may ask for. Built only from the plan's existing
-- numbers: the bank limit in force -- `limits.max_turn_bank_deg` in
-- ordinary flight, `profile.break_max_bank_deg` in a break (never
-- below the ordinary limit), and never below a held bank's own
-- magnitude (`bank_hold_deg`, a take mid-turn holds THAT bank) -- plus
-- the trim's own bound, `profile.phi_i_bound_deg`.
--
-- The allowance is there on purpose. The shapers cap the turn RATE at
-- the bank limit, but the heading-tracking term rides on top, so a
-- turn flown as designed asks for a few degrees more than the limit
-- (an ordinary 90 deg heading change peaks at 22.8 deg against a 20
-- deg limit, pinned by `TestLV2BreakShaperBandwidth`; sortie 6's
-- breaks peaked at 49 deg against 40). Clamping at the bare limit
-- would change turns and breaks that passed. This bound is for the
-- runaway case, not for shaping a turn.
local function law_bank_target_limit_deg(state, limits, profile, is_break)
    local limit = limits.max_turn_bank_deg
    if is_break then
        limit = math.max(limit, profile.break_max_bank_deg)
    end
    if law_is_finite(state.bank_hold_deg) then
        limit = math.max(limit, math.abs(state.bank_hold_deg))
    end
    return limit + profile.phi_i_bound_deg
end

-- Debug 2026-11-30 (sortie 12, issue 6) -- how much the slip ball may
-- drive the pedals, from the MEASURED load factor: 1 at/above `ball_
-- load_full_g`, 0 at/below `ball_load_zero_g`, linear between. The
-- ball is lateral over normal specific force; unloaded it saturates
-- and means nothing (sortie 12: ball 0.99 at 0.03 g added +0.40 right
-- pedal into a right yaw). Missing accelerations read as 1 g (today's
-- behaviour); a non-finite one reads as "unknown", weight 1.
local function law_ball_weight(measured, profile)
    local a_f = measured.a_f or 0.0
    local a_r = measured.a_r or 0.0
    local a_u = measured.a_u or 0.0
    if not (law_is_finite(a_f) and law_is_finite(a_r) and law_is_finite(a_u)) then
        return 1.0
    end
    local span = profile.ball_load_full_g - profile.ball_load_zero_g
    if span <= 0.0 then
        return 1.0
    end
    local up = GRAVITY_MPS2 + a_u
    local n = math.sqrt(a_f * a_f + a_r * a_r + up * up) / GRAVITY_MPS2
    return law_clamp((n - profile.ball_load_zero_g) / span, 0.0, 1.0)
end

-- `n_d` -- the lift length (in g) the acceleration `(a_f, a_r, a_u)`
-- needs: 1 in level flight, 2 in a level 60 deg turn (section E).
local function law_lift_length_g(a_f, a_r, a_u)
    local up = GRAVITY_MPS2 + a_u
    return math.sqrt(a_f * a_f + a_r * a_r + up * up) / GRAVITY_MPS2
end

-- "Fly it like the pilot" (2026-11-30), section D -- the vertical
-- feed-forward's own target, before the rate-limited follower: `lambda
-- * (k_w(w_ref)*w_ref + k_vff_a*a_u_goal_s)`, clamped to `[vff_min,
-- vff_max]`. `k_w` is `k_vff_climb` for a climbing reference, `k_vff_
-- descent` for a descending one -- the pilot's measured collective per
-- m/s of vertical speed differs by direction (climbing costs more
-- power than descending holds back). A non-finite `w_ref`/`a_u_goal_s`/
-- `lambda` reads as the "missing" path (target 0.0, the follower left
-- where it is -- `law_update`'s own caller is the one that leaves the
-- follower unmoved on a non-finite target, this function only has to
-- avoid propagating NaN/inf into what it returns).
local function law_vff_target(w_ref, a_u_goal_s, lambda, profile)
    if not law_is_finite(w_ref) or not law_is_finite(a_u_goal_s) or not law_is_finite(lambda) then
        return 0.0
    end
    local k_w = w_ref >= 0.0 and profile.k_vff_climb or profile.k_vff_descent
    local target = lambda * (k_w * w_ref + profile.k_vff_a * a_u_goal_s)
    return law_clamp(target, profile.vff_min, profile.vff_max)
end

-- "Fly it like the pilot" (2026-11-30), sections B/C(a) -- one helper
-- for the collective->pedal torque feed-forward (lambda-blended between
-- `k_pedal_from_collective_rate` at hover and `k_pedal_from_collective_
-- rate_fast` in forward flight) plus the speed-driven anti-torque term
-- (C(a)), read at BOTH sites that need it (`d_t_y` and the `pedal_
-- hover_ref` nudge, section B) so the two can never drift apart.
-- `u_c_rate` is the APPLIED collective rate (after every guard) -- the
-- collective part keys on the rate the aircraft actually gets. `dv_m_
-- kmh_dt` is the per-frame finite difference of the law's own blended
-- speed `v_m`, in km/h per second (the SAME domain `pedal_v_prev_kmh`
-- is stored in) -- not a filtered/differentiated signal, so IAS noise
-- only ever adds `k * that frame's noise`, never an accumulating bias.
--
-- F-addendum (main loop, 2026-11-30): the speed term applies on
-- SLOWING only (`dv_m_kmh_dt < 0.0`) -- while the blended speed is
-- rising (accelerating out of a hover, say) it contributes exactly 0,
-- so it can never take right pedal away during a departure while the
-- collective term is adding it.
--
-- Non-finite guards (sane values, always): a non-finite `lambda` falls
-- back to the forward-flight coefficient (`law_lambda`'s own "unknown
-- ground speed" default is `1.0` -- same posture `law_update`'s own
-- `lambda = measured.lambda or 1.0` already uses, kept consistent
-- here); a non-finite or glitch-sized `dv_m_kmh_dt` (more than ~1 g,
-- `PEDAL_SPEED_GLITCH_MPS2`) contributes 0 from the speed term rather
-- than a plausible default.
--
-- `collective_enabled`: the COLLECTIVE part alone is gated by it (same
-- guard the old torque feed-forward already needed), never the speed
-- part -- plan Tests, item 2: "collective_enabled = false -> neither
-- collective term (the speed term still acts)."
--
-- Sortie 12 design batch, item 4 (cause E): two slopes, one position map
-- (`law_pedal_from_collective`), knee at `pedal_collective_knee_u_c`.
-- `u_c_before` is the collective at the start of the step and `dt` the
-- step (trailing, optional arguments of `law_pedal_feedforward_rate`:
-- without them, or with a non-finite one, the single below-knee slope --
-- the law before this item). A step on one side of the knee uses that
-- side's slope times the rate (exactly the single-slope term when both
-- slopes are equal); a step that crosses it uses
-- `(f(after) - f(before)) / dt`, so crossings leave no residue (plan,
-- finding 10). `law_pedal_from_collective` returns `f(u_c)` and the two
-- slopes and the knee it used. Pure.
local function law_pedal_from_collective(u_c, lambda, profile)
    local k_down = profile.k_pedal_from_collective_rate_fast
    local k_up = law_profile_num(profile.k_pedal_from_collective_rate_fast_up, k_down)
    if law_is_finite(lambda) then
        k_down = lambda * profile.k_pedal_from_collective_rate_fast
            + (1.0 - lambda) * profile.k_pedal_from_collective_rate
        k_up = lambda * law_profile_num(
                profile.k_pedal_from_collective_rate_fast_up, profile.k_pedal_from_collective_rate_fast)
            + (1.0 - lambda) * profile.k_pedal_from_collective_rate
    end
    local knee = law_profile_num(profile.pedal_collective_knee_u_c, 0.0)
    return k_down * math.min(u_c - knee, 0.0) + k_up * math.max(u_c - knee, 0.0), k_down, k_up, knee
end

local function law_pedal_feedforward_rate(u_c_rate, lambda, dv_m_kmh_dt, collective_enabled, profile, u_c_before, dt)
    local rate = 0.0
    -- Sane values, always: `0 * NaN` is NaN, not 0 -- a non-finite
    -- `u_c_rate` (from an upstream non-finite reading, never this
    -- term's own doing) must not leak through, the same guard
    -- `law_update`'s own stick-feedforward term takes on `u_c_rate`.
    if collective_enabled and law_is_finite(u_c_rate) then
        local f_before, k_down, k_up, knee = law_pedal_from_collective(
            law_profile_num(u_c_before, 0.0), lambda, profile)
        local u_c_after = law_profile_num(u_c_before, 0.0) + u_c_rate * law_profile_num(dt, 0.0)
        if k_up == k_down or not law_is_finite(u_c_before) or not law_is_finite(dt)
            or (u_c_before <= knee and u_c_after <= knee)
        then
            rate = k_down * u_c_rate * profile.rotor_dir
        elseif u_c_before >= knee and u_c_after >= knee then
            rate = k_up * u_c_rate * profile.rotor_dir
        elseif dt > 0.0 then
            rate = (law_pedal_from_collective(u_c_after, lambda, profile) - f_before) / dt
                * profile.rotor_dir
        end
    end
    if law_is_finite(dv_m_kmh_dt) and dv_m_kmh_dt < 0.0
        and math.abs(dv_m_kmh_dt) / 3.6 <= PEDAL_SPEED_GLITCH_MPS2
    then
        rate = rate - profile.k_pedal_from_speed * dv_m_kmh_dt * profile.rotor_dir
    end
    return rate
end

-- BL-B150 Stage 1 (`plans/flight-lift-vector/plan.md`, "The lever is
-- countered, in all flight"): the stick counter at `ias_kmh`, per 1.0 of
-- lever raised, from the profile's table -- linear between knots, flat
-- outside. Returns the part that stays, the part that fades, and the
-- largest of each over the whole table (the bounds on the two states they
-- feed, times the lever's travel). A non-finite speed or table entry gives
-- 0 ("missing"), never a plausible default. Pure.
local function law_stick_counter(ias_kmh, profile)
    local kmh, total, stay = profile.stick_counter_kmh, profile.stick_counter_total,
        profile.stick_counter_stay
    local k_stay, k_fade, max_stay, max_fade = 0.0, 0.0, 0.0, 0.0
    if type(kmh) ~= "table" or type(total) ~= "table" or type(stay) ~= "table" then
        return k_stay, k_fade, max_stay, max_fade
    end
    local prev_kmh, prev_stay, prev_fade = nil, nil, nil
    local found = not law_is_finite(ias_kmh)
    for i = 1, #kmh do
        local knot, knot_stay = kmh[i], math.max(law_profile_num(stay[i], 0.0), 0.0)
        if not law_is_finite(knot) then
            return 0.0, 0.0, 0.0, 0.0
        end
        local knot_fade = math.max(law_profile_num(total[i], 0.0) - knot_stay, 0.0)
        max_stay, max_fade = math.max(max_stay, knot_stay), math.max(max_fade, knot_fade)
        if not found then
            -- Past the last knot these keep its values (flat).
            k_stay, k_fade = knot_stay, knot_fade
            if ias_kmh <= knot then
                found = true
                if prev_kmh ~= nil and knot > prev_kmh then
                    local frac = (ias_kmh - prev_kmh) / (knot - prev_kmh)
                    k_stay = prev_stay + frac * (knot_stay - prev_stay)
                    k_fade = prev_fade + frac * (knot_fade - prev_fade)
                end
            end
        end
        prev_kmh, prev_stay, prev_fade = knot, knot_stay, knot_fade
    end
    return k_stay, k_fade, max_stay, max_fade
end

-- BL-B150 Stage 1: the lag, s, the lever follows a raise through at
-- `ias_kmh`. 0 for a non-finite speed. Pure.
local function law_raise_lag_s(ias_kmh, profile)
    local lag_s = law_profile_num(profile.collective_raise_smooth_s, 0.0)
    local zero = law_profile_num(profile.collective_raise_smooth_zero_kmh, 0.0)
    local full = law_profile_num(profile.collective_raise_smooth_full_kmh, 0.0)
    if not law_is_finite(ias_kmh) or lag_s <= 0.0 or full <= zero then
        return 0.0
    end
    return lag_s * law_clamp((ias_kmh - zero) / (full - zero), 0.0, 1.0)
end

-- BL-B150 Stage 1: one step of the lever behind the rate the law asked for
-- (`rate`, after every guard). `lag` is the lever travel asked for and not
-- yet made (>= 0). A raise goes in through `lag_s`; a lowering first takes
-- off what is still owed and then moves the lever at once, so no travel is
-- made up or lost whatever the sign of the steps (dropping the owed part on
-- a lowering would make every reversal a net lowering). While a rank-1 guard
-- holds the lever (`no_raise`) the owed part is dropped. Returns the new
-- lever and the new owed travel. Pure.
local function law_lever_follow(u_c, lag, rate, dt, lag_s, no_raise)
    if not law_is_finite(rate) or lag_s <= 0.0 then
        return law_clamp(u_c + rate * dt, -1.0, 1.0), 0.0
    end
    if no_raise then
        lag = 0.0
    end
    local want = law_clamp(u_c + lag + rate * dt, -1.0, 1.0)
    if want <= u_c then
        return want, 0.0
    end
    if rate < 0.0 then
        return u_c, want - u_c
    end
    local lever = u_c + (want - u_c) * (1.0 - math.exp(-dt / lag_s))
    return lever, want - lever
end

-- BL-B150 Stage 2 (`plans/flight-lift-vector/plan.md`, "The nose comes
-- first"): the pitch stick, unclamped, law domain (positive = aft), for
-- the nose target `theta_d`. One helper, so the written output, the
-- anti-windup estimate and the nose guard read the same stick.
--
-- The proportional term asks for `k_theta / k_q` deg/s per degree of error.
-- A POSITIVE (nose-up) error is clamped so that rate stays at most
-- `nose_up_rate_max_*` at this speed. Nothing else is touched: a nose above
-- its target, or rising, still gets all the forward stick it asks for. A
-- non-finite speed reads as the slow-speed rate; a missing, non-finite or
-- non-positive rate is no bound. Pure.
local function law_pitch_stick(state, theta_d, measured, profile)
    local err = theta_d - measured.pitch_deg
    local fast = law_profile_num(profile.nose_up_rate_max_deg_s, 0.0)
    local rate = law_profile_num(profile.nose_up_rate_max_slow_deg_s, 0.0)
    if fast > 0.0 and rate > 0.0 and profile.k_theta > 0.0 then
        local slow_kmh = law_profile_num(profile.nose_up_rate_max_slow_kmh, 0.0)
        local span = law_profile_num(profile.nose_up_rate_max_full_kmh, 0.0) - slow_kmh
        if law_is_finite(measured.ias_mps) and span > 0.0 then
            rate = rate + (fast - rate)
                * law_clamp((measured.ias_mps * 3.6 - slow_kmh) / span, 0.0, 1.0)
        end
        local err_max = rate * profile.k_q / profile.k_theta
        if err > err_max then
            err = err_max
        end
    end
    -- BL-B150 Stage 1: plus the fading lead of a lever raise, 0 at take.
    return state.t_p + profile.k_theta * err
        - profile.k_q * (measured.theta_dot_deg_s or measured.q_deg_s)
        + (state.stick_lead or 0.0)
end

-- BL-B150 Stage 2, the nose guard: 0 = the lever is free, 1 = it may not
-- rise, 2 = it eases down. Reads the nose's rate against the horizon (never
-- the body rate, about 8 deg/s in a steady 50 deg banked turn) and the
-- stick as it stands at the start of this step, what `law_outputs` writes.
-- Off below `nose_guard_min_kmh`, and on a missing or non-finite speed or
-- Euler rate (before the estimator primes); a missing or non-finite
-- threshold is never reached. Pure.
local function law_nose_guard(state, measured, ias_kmh, profile)
    local rate = measured.theta_dot_deg_s
    if not law_is_finite(ias_kmh) or not law_is_finite(rate)
        or ias_kmh < law_profile_num(profile.nose_guard_min_kmh, math.huge)
    then
        return 0
    end
    local forward = -law_pitch_stick(state, state.theta_d, measured, profile)
    forward = law_is_finite(forward) and law_clamp(forward, -1.0, 1.0) or 0.0
    if rate > law_profile_num(profile.nose_guard_rate_ease_deg_s, math.huge)
        or forward > law_profile_num(profile.nose_guard_stick_ease, math.huge)
    then
        return 2
    end
    if rate > law_profile_num(profile.nose_guard_rate_hold_deg_s, math.huge)
        or forward > law_profile_num(profile.nose_guard_stick_hold, math.huge)
    then
        return 1
    end
    return 0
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
    -- Sortie 12 design batch, item 6: in HOLD `h_ref` is a height above
    -- the frozen ground datum; the break entry height and the climb test
    -- below need the AGL (`tf_offset` is the last step's datum drift).
    local h_ref_agl = state.h_ref
    if state.tf_mode == "hold" then
        h_ref_agl = state.h_ref - law_profile_num(state.tf_offset, 0.0)
    end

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
        next_state.break_entry_h_m = nil
        -- LV-2 rework (2026-11-28), Co-moving Fields -- `break_entry_
        -- ias_kmh` travels with `break_entry_h_m` at every site that
        -- field already has: a continuous turn ends any break, this
        -- field included.
        next_state.break_entry_ias_kmh = nil
        -- "Fly it like the pilot" (2026-11-30), Co-moving Fields -- same
        -- posture as `break_entry_ias_kmh` above.
        next_state.break_entry_u_c = nil
        next_state.break_s_turn_peak = nil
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
        -- command that set it" (F-M2). Only when an override is
        -- present does this snapshot the break's own entry height
        -- (Decision 29's own input); an ordinary heading command needs
        -- no height budget of its own.
        next_state.rate_override_deg_s = goal.turn_rate_deg_s
        if goal.turn_rate_deg_s ~= nil then
            next_state.break_entry_h_m = h_ref_agl
            -- LV-2 rework (2026-11-28), section D, Co-moving Fields --
            -- the IAS at the moment the break's heading goal is
            -- applied, snapshotted the same frame/condition as `break_
            -- entry_h_m` above (from the cached-from-measured field,
            -- never read live here -- `law_apply_goal` has no access
            -- to `measured`, the same reason `measured_v_t_mps` exists).
            next_state.break_entry_ias_kmh = state.measured_ias_kmh
            -- "Fly it like the pilot" (2026-11-30), section A -- the
            -- collective at the instant of the break, snapshotted the
            -- same frame/condition as `break_entry_h_m` above. A break
            -- commanded while a break is ALREADY active (`state.rate_
            -- override_deg_s ~= nil` -- the previous frame's value,
            -- before this branch overwrote it above) carries `break_
            -- entry_u_c` forward unchanged: `state.u_c` is already
            -- lowered by the standing break, so re-snapshotting it here
            -- would stack a second drop on top of the first. `break_
            -- entry_h_m` re-snapshots on a re-break regardless (not
            -- changed here) -- it shrinks the height-to-spare scale
            -- below, which is the right way for a re-break.
            if state.rate_override_deg_s == nil then
                next_state.break_entry_u_c = state.u_c
            else
                next_state.break_entry_u_c = state.break_entry_u_c
            end
            -- The largest `s_turn` seen so far this break (`law_
            -- update`'s own one-way window) -- re-peaks at 0 whenever
            -- `break_entry_u_c` is set fresh OR carried forward (a
            -- re-break re-peaks against its own shaper), same condition
            -- as the field above.
            next_state.break_s_turn_peak = 0.0
        else
            next_state.break_entry_h_m = nil
            next_state.break_entry_ias_kmh = nil
            next_state.break_entry_u_c = nil
            next_state.break_s_turn_peak = nil
        end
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
        -- Fixed by deriving the flag from the goal's own direction, same
        -- "`state.h_ref` stands in for the current height, `measured` is
        -- not available here" pattern `break_entry_h_m` already uses
        -- just above. Correct for an AGL goal (`state.h_ref` is always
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

-- `law_init_at_take(measured, limits, command, seed, profile)` -- Decision 24's
-- "At take" section. `command` is the captured axis value for every
-- axis in the **law domain** (`LAW_DIR`: collective positive = up,
-- pedals positive = right), i.e. `law_domain` of the SIGN-mapped
-- command -- so `law_outputs` on this very state, with zero
-- attitude/rate error, reproduces `command` exactly, and the output
-- stage's `law_domain` maps it back to the captured command ("the
-- output is continuous at take, bit-exact"; the pedal write bias is
-- added on top of that, `command_for`).
--
-- `seed` (BL-16 sortie 2026-11-20, `plans/flight-control/debug.md`) is
-- an optional table -- `{heading_deg, alt_m, alt_ref, speed_kmh}`, any
-- subset present -- carrying mode 2's own *set* targets (the AI-wheel
-- overlay's held course/altitude/speed, read live off `ai_pilot_wheel`
-- by the unpark-take call site below; `nil` for every other take,
-- voice included). Decision 24's own "fall back to current measured
-- state when not known" governs every field independently: a field
-- `seed` omits (or that fails `tonumber`) falls back to the bank-at-
-- capture heading/turn-mode heuristic, the stopping-height formula, or
-- the measured IAS, exactly as before `seed` existed.
--
-- The debug report's own finding: without this, an unpark mid-break
-- (still banked, still turning) read that transient bank as "the pilot
-- is deliberately holding a turn" (the bank-at-capture heuristic below,
-- still the right call for a *voice* take, where the player really did
-- just roll into a bank on the raw stick) and held its momentary rate
-- forever, with nothing to roll it back out -- compounding as the
-- mode-2 speed command already in flight kept raising the kinematic
-- bank `phi_kinematic = atan(V_t*r/g)` needs for that same rate, with
-- no corrective pressure the pilot could see. A known mode-2 heading
-- target takes heading mode unconditionally (never turn mode), since
-- the dial is the deliberate state to resume, not the bank the AI
-- wheel happened to be at the instant of the unpark.
local function law_init_at_take(measured, limits, command, seed, profile)
    seed = seed or {}
    -- LV-1 amendment (2026-11-24, fourth re-fly), section A, E11/E12 --
    -- the take rule: a known mode-2 heading target (`seed.heading_deg`)
    -- takes heading mode unconditionally, same as before (the dial is
    -- the deliberate state to resume, never the bank the AI wheel
    -- happened to be at). Otherwise the AVERAGED bank at the take
    -- (`measured.phi_bar`, the estimator's own running mean -- a raw
    -- single frame can flip a wobbly 5-6 deg bank across the line,
    -- falling back to the raw `bank_deg` only when the estimator has
    -- not primed yet) against `limits.takeover_level_bank_deg` decides:
    -- below it holds heading (unchanged); at or above it now HOLDS
    -- THAT BANK directly (`bank_hold_deg`), replacing the old "hold the
    -- measured turn rate forever" mechanism below -- a 45 deg take no
    -- longer rolls out to `max_turn_bank_deg` (finding 2).
    -- `limits.takeover_level_bank_deg` is reused rather than a new
    -- profile constant -- `body-layer`'s own `TAKEOVER_LEVEL_BANK_DEG`
    -- already states exactly this rule ("at takeover, |bank| under this
    -- holds heading; at or above it, the turn in progress continues"),
    -- confirmed by the user's own 2026-11-24 answer (U3/Decision 3), so
    -- a second wire-independent threshold would only duplicate it.
    local bank_for_take = measured.phi_bar or measured.bank_deg
    local lambda_at_take = measured.lambda or 1.0
    local heading_mode = math.abs(bank_for_take) < limits.takeover_level_bank_deg
    local bank_hold_deg = nil
    if not heading_mode then
        bank_hold_deg = bank_for_take
    end
    -- LV-3 amendment, section F (U15): at hover (lambda = 0) a bank is
    -- a sideways slide, not a turn -- a banked take holds heading, not
    -- the bank, even past `takeover_level_bank_deg`.
    if lambda_at_take <= 0.0 and bank_hold_deg ~= nil then
        heading_mode = true
        bank_hold_deg = nil
    end
    local heading_goal_deg = measured.psi_deg
    if type(seed.heading_deg) == "number" then
        heading_mode = true
        heading_goal_deg = seed.heading_deg
        bank_hold_deg = nil
    end
    -- `A_v` in the plan's own "h + w*|w|/(2*A_v)" is the channel's
    -- deceleration capability (`profile.alt_accel_cap_mps2`), not the
    -- velocity ceiling `max_climb_vs_mps` -- confirmed a real bug
    -- here by the toy-plant suite, which drove an actual climb
    -- through this formula and found the shaper overshoot-then-
    -- reverse the velocity-ceiling version produces (the wrong
    -- stopping height asks for more deceleration than the channel
    -- can deliver).
    local alt_goal_m = law_stopping_height(measured.h_m, measured.w_mps, profile.alt_accel_cap_mps2)
    local alt_goal_ref = "agl"
    if type(seed.alt_m) == "number" then
        alt_goal_m = seed.alt_m
        -- `ai_pilot_wheel`'s own "R"/"B" letters (radar/AGL,
        -- barometric/MSL) map onto this module's own "agl"/"baro" --
        -- any other value (including nil) is read as "agl", the same
        -- default as no seed at all.
        if seed.alt_ref == "B" then
            alt_goal_ref = "baro"
        end
    end
    -- LV-3 amendment, section B (U12): the blended measured speed --
    -- IAS in forward flight, ground speed along the nose near hover
    -- (so "speed 0" means stopped over the ground, in wind too). Seeds
    -- both `v_ref` (the tracking reference) and the default `speed_
    -- goal_mps` (no seed given) -- an explicit `seed.speed_kmh` is
    -- still taken verbatim, the deliberately commanded value.
    local v_m_at_take = lambda_at_take * measured.ias_mps
        + (1.0 - lambda_at_take) * (measured.v_g_f or measured.ias_mps)
    local speed_goal_mps = v_m_at_take
    if type(seed.speed_kmh) == "number" then
        speed_goal_mps = seed.speed_kmh / 3.6
    end
    -- BL-16 lift-vector law, section I ("Take"): the trim/integrator
    -- state starts where the *measured* state puts it -- evaluated
    -- against the estimator's own measured acceleration, never the
    -- desired state (which does not exist yet) -- so `phi_d`/`theta_d`
    -- below equal the measured attitude exactly and `u_c` equals the
    -- captured collective exactly: "every target equals the measured
    -- attitude and the collective equals the captured one on the first
    -- frame." `measured.a_f`/`a_r`/`a_u` are absent (nil) only when the
    -- estimator has not primed yet (a mission-start-instant take) --
    -- falls back to zero acceleration, which still keeps every
    -- guarantee below (`u_c` is set directly to `command.collective`
    -- regardless of `n_d`; see `law_outputs`' own comment).
    local a_f = measured.a_f or 0.0
    local a_r = measured.a_r or 0.0
    local a_u = measured.a_u or 0.0
    local phi_ff_at_take = law_phi_ff_deg(a_r, a_u)
    local phi_i = measured.bank_deg - phi_ff_at_take
    local theta_i = measured.pitch_deg
    local n_d_at_take = law_lift_length_g(a_f, a_r, a_u)
    local u_c_ff_at_take = profile.k_lift_ff * (n_d_at_take - 1.0)
    -- LV-1 amendment, section D (Q5) -- `t_y` stays a pure integral
    -- accumulator, same as before; the new proportional ball term is
    -- added only at `law_outputs` (never integrated, same "position
    -- overlay" shape `turn_coord_pedal` already has). Bit-exact at take
    -- is kept the same way `u_c_i` already backs `u_c_ff` out of the
    -- captured collective: the proportional term's own take-instant
    -- value is subtracted out of the seed here, so `law_outputs` adding
    -- it straight back (against the same `measured.ball`, same frame)
    -- reproduces `command.pedals` exactly.
    -- LV-3 amendment, section D -- the ball's share of the proportional
    -- pedal term is lambda-weighted (it reads nothing near hover,
    -- finding 1).
    local ball_at_take = measured.ball or profile.ball_centre
    -- Debug 2026-11-30 (sortie 12, issue 6): load-factor weighted, the
    -- same factor `law_outputs` applies, so the take stays bit-exact.
    local t_y_p_at_take = lambda_at_take * law_ball_weight(measured, profile)
        * profile.k_ball_pedal_p * (ball_at_take - profile.ball_centre)
    -- "psi replaces -ang.y as the turn rate the shapers ... read"
    -- (section A) -- seeds the turn-rate reference from the Euler yaw
    -- rate when the estimator has it, falling back to the body rate
    -- only when it does not (same priming gap as above). A bank-hold
    -- take seeds it from the held bank itself instead, at the current
    -- speed -- the rate that bank actually produces, not whatever
    -- transient rate the estimator happened to measure at the instant
    -- of the take (the two agree once the turn is steady, but a take
    -- mid-wobble should seed the rate the HELD bank implies, not a
    -- noisy sample of it).
    local turn_rate_at_take
    if bank_hold_deg ~= nil then
        turn_rate_at_take = law_turn_rate_at_bank(bank_hold_deg, measured.v_t_mps)
    else
        turn_rate_at_take = measured.psi_dot_deg_s or measured.r_deg_s
    end
    -- LV-3 amendment, section D ("Bit-exact at take"): the yaw damper's
    -- own take-instant value, computed from the same measured frame and
    -- backed out of `t_y`'s seed alongside the (now lambda-weighted)
    -- ball P term above, so `law_outputs` adding both straight back
    -- reproduces `command.pedals` exactly.
    local v_t_for_yaw_at_take = math.max(measured.v_t_mps or 0.0, profile.yaw_damp_v_floor_mps)
    local psi_dot_exp_at_take = lambda_at_take
            * law_turn_rate_at_bank(measured.bank_deg, v_t_for_yaw_at_take)
        + (1.0 - lambda_at_take) * (turn_rate_at_take or 0.0)
    local psi_dot_at_take = measured.psi_dot_deg_s or measured.r_deg_s or 0.0
    local yaw_e_at_take = psi_dot_at_take - psi_dot_exp_at_take
    local yaw_damp_at_take = law_clamp(
        -profile.k_yaw_damp * yaw_e_at_take, -profile.yaw_damp_max, profile.yaw_damp_max)
    -- LV-2 rework (2026-11-28), section D, Co-moving Fields -- the
    -- cached-from-measured field `measured_ias_kmh` is seeded at take
    -- the same way `measured_v_t_mps` already is, so `law_apply_goal`
    -- (which has no access to `measured`) can snapshot it into `break_
    -- entry_ias_kmh` on the very first break commanded after a take.
    local ias_kmh_at_take = measured.ias_mps * 3.6
    -- "Fly it like the pilot" (2026-11-30), section D -- the vertical
    -- feed-forward's own take-instant target (`w_ref = measured.w_mps`,
    -- `a_u_goal_s = 0.0`, same as the fresh state's own seeds above),
    -- so the first `law_update` frame's own change (this frame's
    -- follower minus last frame's) is exactly zero ("Bit-exact at
    -- take").
    local u_c_vff_at_take = law_vff_target(measured.w_mps, 0.0, lambda_at_take, profile)
    return {
        -- `turn_mode` (the old commanded-continuous-turn/measured-rate-
        -- hold mechanism) is never set true by a take any more --
        -- `bank_hold_deg` replaces that role entirely (above). It stays
        -- live for an actual "turn left/right" command, applied later
        -- via `law_apply_goal`.
        turn_mode = false,
        bank_hold_deg = bank_hold_deg,
        heading_goal_deg = heading_goal_deg,
        turn_goal_deg_s = turn_rate_at_take,
        psi_ref = measured.psi_deg,
        r_ref = turn_rate_at_take,
        alt_goal_m = alt_goal_m,
        alt_goal_ref = alt_goal_ref,
        h_ref = measured.h_m,
        w_ref = measured.w_mps,
        speed_goal_mps = speed_goal_mps,
        v_ref = v_m_at_take,
        dv_ref = 0.0,
        phi_i = phi_i,
        theta_i = theta_i,
        phi_d = measured.bank_deg,
        theta_d = measured.pitch_deg,
        t_p = command.pitch + profile.k_q * (measured.theta_dot_deg_s or measured.q_deg_s),
        t_r = command.roll + profile.k_p * (measured.phi_dot_deg_s or measured.p_deg_s),
        t_y = command.pedals - t_y_p_at_take - yaw_damp_at_take,
        u_c = command.collective,
        u_c_i = command.collective - u_c_ff_at_take,
        -- BL-B150 Stage 1, Co-moving: nothing owed to the stick or the
        -- lever at take, so the take stays bit-exact.
        stick_lead = 0.0,
        stick_trim_pending = 0.0,
        u_c_lag = 0.0,
        measured_v_t_mps = measured.v_t_mps,
        -- LV-2 rework (2026-11-28), section D, Co-moving Fields.
        measured_ias_kmh = ias_kmh_at_take,
        in_band_heading = false,
        in_band_altitude = false,
        in_band_speed = false,
        -- Co-moving row B5 (mode-1 batch) -- a fresh activation never
        -- inherits a stale break from a previous session.
        rate_override_deg_s = nil,
        break_entry_h_m = nil,
        -- LV-2 rework (2026-11-28), section D, Co-moving Fields -- same
        -- posture as `break_entry_h_m` above.
        break_entry_ias_kmh = nil,
        -- "Fly it like the pilot" (2026-11-30), Co-moving Fields -- same
        -- posture as `break_entry_h_m` above: a fresh activation never
        -- inherits a stale break hold/one-way window.
        break_entry_u_c = nil,
        break_s_turn_peak = nil,
        -- "Fly it like the pilot" (2026-11-30), section D -- seeded from
        -- the take frame's own state (`measured.w_mps`, `a_u_goal_s =
        -- 0.0`, `lambda_at_take`) so the first `law_update` step's own
        -- change (`u_c_vff` this frame minus last frame's) is exactly
        -- zero -- "Bit-exact at take."
        u_c_vff = u_c_vff_at_take,
        -- Sortie 14 design pass, item 2 (a): no protective closure before the take.
        vff_rebase = false,
        -- Item 1: no early climb before the first step reads the grid.
        w_tf = 0.0,
        -- "Fly it like the pilot" (2026-11-30), section C(a) -- seeded
        -- from the take frame's own blended speed, so the first step's
        -- own finite difference is exactly zero.
        pedal_v_prev_kmh = v_m_at_take * 3.6,
        -- M3 Co-moving -- a fresh activation never inherits a stale
        -- terrain-driven ease-down from a previous session.
        terrain_return = false,
        terrain_binding = false,
        -- Floor protection -- needed means needed (2026-11-28) -- same
        -- "a fresh activation never inherits a stale binding" posture
        -- as `terrain_binding` above.
        floor_binding = false,
        -- Sortie 12 design batch, item 2: no shortfall has lasted yet.
        shortfall_s = 0.0,
        -- Item 6: a take starts in FOLLOW, with no ground datum.
        tf_mode = "follow",
        ground_ref_asl = nil,
        tf_offset = 0.0,
        dbg_terrain_w_floor = nil,
        -- Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29-
        -- s3.md`, defect 1 of the sortie-3 batch): a fresh activation
        -- never inherits a stale "climbing toward a higher goal" flag --
        -- same posture as `terrain_binding`/`floor_binding` above.
        climb_commanded = false,
        -- Low-speed yaw authority amendment, section B -- same "a fresh
        -- activation never inherits a stale binding" posture as
        -- `terrain_binding` above. `pedal_total` is left unset (`state.
        -- pedal_total or 0.0` is every reader's own fallback, the same
        -- "nil before the first step reads as 0.0" Co-moving posture).
        pedal_binding = false,
        -- Section F -- the turn-entry pedal nudge, zero until the first
        -- `law_update` recomputes it from `r_d`, same "bit-exact at
        -- take" reasoning as every other field above: nothing is added
        -- to `t_y` before the first `law_update` frame.
        turn_coord_pedal = 0.0,
        -- LV-3 amendment, section D -- the yaw damper's own take-
        -- instant value (backed out of `t_y` above), so `law_outputs`
        -- adding it straight back is bit-exact.
        yaw_damp_pedal = yaw_damp_at_take,
        -- LV-3 amendment, section E -- the take frame is inside the
        -- hover pedal band by construction (the band is not applied at
        -- all while no heading change is running).
        pedal_hover_ref = command.pedals,
        heading_change_active = false,
        -- LV-3 amendment, section G -- no goal-driven acceleration has
        -- been commanded yet; both start at zero so the first `law_
        -- update` frame's slew begins from rest, never a step.
        a_f_goal_s = 0.0,
        a_u_goal_s = 0.0,
        -- Debug-2026-11-24 diagnostic-only fields (same posture as
        -- `turn_coord_pedal` above): zero at take, nothing has run yet.
        dbg_r_d = 0.0,
        dbg_a_f_d = 0.0,
        dbg_a_r_d = 0.0,
        dbg_a_u_d = 0.0,
        dbg_u_c_rate = 0.0,
        -- "Fly it like the pilot" (2026-11-30) -- same "zero/false at
        -- take, nothing has run yet" posture as the fields above.
        dbg_s_h = 0.0,
        dbg_s_turn = 0.0,
        dbg_break_hold_w = 0.0,
        dbg_u_c_hold = command.collective,
        dbg_one_way = false,
        dbg_vff_target = u_c_vff_at_take,
        dbg_u_c_vff = u_c_vff_at_take,
        dbg_vff_gate = false,
        dbg_w_yaw = 1.0 - lambda_at_take,
        dbg_pedal_speed_ff = 0.0,
        dbg_stick_ff_rate = 0.0,
    }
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

-- BL-16 M3 (`plans/flight-lift-vector/plan.md`, section B, Q1 -> A): the
-- vertical-speed floor a fresh terrain grid demands, from `measured.
-- terrain` (`run_active_frame`'s own projection, a list of `{d, T}`
-- pairs -- along-nose distance and bare-ground ASL height -- or `nil`
-- when stale/absent/ASL invalid). `c` is the clearance height to hold
-- over each point; `baseline_asl` is the ASL height a point's own
-- required clearance (`r = t + c`) is compared against -- a point
-- whose requirement does not exceed it says nothing. `v_f` is ground
-- speed along the nose (`nil`/below `terrain_min_speed_mps` disarms
-- the whole grid -- E8: nothing ahead is urgent at hover or in a pedal
-- turn), `a_asl` is the current ASL altitude. Returns `nil` (never
-- `0.0`, which the caller would read as "level off here") when
-- nothing ahead demands a climb or bounds a descent. Pure.
--
-- Two callers, two questions (U21 revision, 2026-11-29, `explore-
-- notes.md` "Ground avoidance is ground avoidance -- U21 revised",
-- answer "a"; `plans/flight-lift-vector/debug-2026-11-29.md` defect 1):
--
-- 1. **Ground avoidance (protective)**: `c = f_eff`, `baseline_asl =
--    ground_asl + f_eff` (the gate reduces to `t > ground_asl` -- pure
--    terrain-elevation comparison, the commanded altitude goal never
--    enters it at all). This is what feeds the uncapped-but-sane
--    `terrain_binding` branch below.
-- 2. **HOLD's rise-ahead test** (`law_terrain_follow_rise_ahead`, item 6).
--
-- The routine early climb over rising ground is not this helper's: since
-- the sortie 14 design pass it is `law_terrain_rise_rate` (below), which
-- never reads the goal. "A goal altitude is not terrain" (user,
-- 2026-11-29).
local function law_terrain_w_floor(terrain, c, baseline_asl, v_f, a_asl, profile)
    if terrain == nil or not profile.terrain_lookahead_enabled then
        return nil
    end
    if type(v_f) ~= "number" or v_f ~= v_f or v_f < profile.terrain_min_speed_mps then
        return nil
    end
    local w_floor = nil
    for _, point in ipairs(terrain) do
        local d = point[1]
        local t = point[2]
        if type(d) == "number" and type(t) == "number" and d > 0.0 then
            local r = t + c
            if r > baseline_asl then
                local tau = math.max(d / v_f - profile.terrain_lead_s, profile.terrain_tau_min_s)
                local w_i = (r - a_asl) / tau
                if w_floor == nil or w_i > w_floor then
                    w_floor = w_i
                end
            end
        end
    end
    return w_floor
end

-- Sortie 14 design pass, item 1 (`plans/flight-lift-vector/plan.md`): the ground's mean rise
-- rate over the next `terrain_follow_window_s` seconds of flight along the track, m/s -- the
-- vertical rate that holds an AGL over rising ground, so the routine law climbs with the slope
-- instead of after it. `terrain` is `measured.terrain` (`{d, T, lateral}` per point; a point
-- without `lateral` counts as on the track), `ground_asl` the ground beneath now (distance 0).
-- Only points within `terrain_follow_half_width_m` of the track count (U49: the track only).
-- The ground at the window's end is interpolated between the counting points around it; a
-- grid that ends sooner uses its farthest point and that point's own distance. Rises only.
-- 0 (no early climb, the same as a missing grid) with the window off (<= 0), no grid, the
-- look-ahead disabled, below `terrain_min_speed_mps`, or any non-finite speed, ground or point
-- value. Never reads the goal. Pure.
local function law_terrain_rise_rate(terrain, ground_asl, v_f, profile)
    local window_s = law_profile_num(profile.terrain_follow_window_s, 0.0)
    if window_s <= 0.0 or terrain == nil or not profile.terrain_lookahead_enabled
        or not law_is_finite(v_f) or v_f < profile.terrain_min_speed_mps
        or not law_is_finite(ground_asl)
    then
        return 0.0
    end
    local half_width = math.max(law_profile_num(profile.terrain_follow_half_width_m, 0.0), 0.0)
    local reach = v_f * window_s
    local lo_d, lo_t = 0.0, ground_asl
    local hi_d, hi_t, far_d, far_t = nil, nil, nil, nil
    for _, point in ipairs(terrain) do
        local d, t, lateral = point[1], point[2], point[3] or 0.0
        if not law_is_finite(d) or not law_is_finite(t) or not law_is_finite(lateral) then
            return 0.0
        end
        if d > 0.0 and math.abs(lateral) <= half_width then
            if d <= reach and d > lo_d then lo_d, lo_t = d, t end
            if d >= reach and (hi_d == nil or d < hi_d) then hi_d, hi_t = d, t end
            if far_d == nil or d > far_d then far_d, far_t = d, t end
        end
    end
    local rise = 0.0
    if hi_d ~= nil then
        local t_at = lo_t
        if hi_d > lo_d then
            t_at = lo_t + (hi_t - lo_t) * (reach - lo_d) / (hi_d - lo_d)
        end
        rise = (t_at - ground_asl) / window_s
    elseif far_d ~= nil then
        rise = v_f * (far_t - ground_asl) / far_d
    end
    -- Not `math.max(rise, 0.0)`: in Lua 5.1 that returns a NaN `rise` unchanged.
    return rise > 0.0 and rise or 0.0
end

-- Sortie 12 design batch, item 6 -- the terrain-follow deadband `D` for
-- this step, metres: `terrain_follow_deadband_frac` of an AGL goal; 0 (off,
-- always FOLLOW) for a barometric or non-finite goal or a fraction <= 0.
local function law_terrain_follow_deadband(state, profile)
    if state.alt_goal_ref ~= "agl" or not law_is_finite(state.alt_goal_m) then
        return 0.0
    end
    local frac = law_profile_num(profile.terrain_follow_deadband_frac, 0.0)
    if frac <= 0.0 then
        return 0.0
    end
    return frac * state.alt_goal_m
end

-- Item 6: true when a fresh point ahead would leave him more than `d_m`
-- below the AGL goal if he flew on level -- the existing look-ahead
-- helper with the goal as clearance and `asl_m + d_m` as baseline.
local function law_terrain_follow_rise_ahead(state, measured, d_m, profile)
    return law_terrain_w_floor(measured.terrain, state.alt_goal_m, measured.asl_m + d_m,
        measured.v_g_f, measured.asl_m, profile) ~= nil
end

-- Item 6 -- stay in HOLD or leave it, this step. Returns `hold`, the
-- tracking `offset` (ground beneath now minus the frozen datum: the height
-- above the datum is `h_m + offset`), and the `h_ref` `shift` that keeps
-- `h_ref - measured` continuous on leaving (`-offset`). Not in HOLD:
-- `false, 0, 0`. Leaves when the AGL is more than `d_m` off the goal, a
-- rise ahead would take it there, `exit_now` (a break), the deadband is
-- off, or a height is non-finite or the ASL read failed -- then the shift
-- falls back to the last step's offset. A failed ASL read (`asl_valid ==
-- false`) leaves `asl_m = h_m`, which is finite, so the finite check alone
-- would let the offset read as minus the ground elevation (review
-- 2026-12-01, finding 5: a full-power climb over 300 m ground). `== false`,
-- not `not`: `read_measured` always sets the flag, and a `measured` without
-- it (no ASL source to doubt) keeps HOLD. Entry is decided at the end of
-- `law_altitude_shaper`, with the same test. Pure.
local function law_terrain_follow(state, measured, d_m, exit_now, profile)
    if state.tf_mode ~= "hold" then
        return false, 0.0, 0.0
    end
    local offset = (measured.asl_m - measured.h_m) - (state.ground_ref_asl or 0.0)
    if measured.asl_valid == false or not law_is_finite(offset)
        or not law_is_finite(state.ground_ref_asl)
    then
        return false, 0.0, -law_profile_num(state.tf_offset, 0.0)
    end
    if exit_now or d_m <= 0.0 or math.abs(measured.h_m - state.alt_goal_m) > d_m
        or law_terrain_follow_rise_ahead(state, measured, d_m, profile)
    then
        return false, 0.0, -offset
    end
    return true, offset, 0.0
end

-- `law_update(state, dt, measured, limits, profile)` -- one frame of the
-- lift-vector law (`plans/flight-lift-vector/plan.md`, sections B-H):
-- advances the heading/altitude/speed shapers (B, kept), derives the
-- desired 3D acceleration (C), steers the lift vector's direction (D)
-- and length (E) toward it against the estimator's own measured
-- acceleration, flies the pedals on the slip ball alone (F), hands the
-- ordinary chain's shortfall down speed/turn/height when the lift
-- length is capped (G), and anti-winds-up every integrator (H). Pure:
-- returns a new state, never mutates `state`. `law_outputs` (below)
-- reads the result out; this function does not itself produce an axis
-- command.
-- Sortie 12 design batch, item 1 -- the routine vertical rate band
-- `[w_lo, w_hi]` for `w_ref`, plus the sink target and ceiling it came
-- from (the sink wall needs both). Pure.
--
-- `w_lo` is also bounded close above the floor by
-- `-sqrt(2 * floor_approach_cap_frac * alt_accel_cap * (h_m - f_eff))`,
-- so a routine descent never plans a sink the floor trigger (which
-- stops at the unscheduled `alt_accel_cap`) would call too fast for the
-- height left. A non-finite height skips that bound.
--
-- Fallbacks for a broken profile value: the sink target and ceiling
-- fall back to the user's 10 m/s ceiling, the climb target to the
-- plan's 8 m/s, the approach fraction to its conservative end, 0.5.
local function law_routine_rate_band(h_m, f_eff, alt_accel_cap, profile)
    local desc_max = law_profile_num(profile.routine_descent_rate_max_mps, 10.0)
    if desc_max <= 0.0 then
        desc_max = 10.0
    end
    local desc = law_profile_num(profile.routine_descent_rate_mps, desc_max)
    if desc <= 0.0 or desc > desc_max then
        desc = desc_max
    end
    local climb = law_profile_num(profile.routine_climb_rate_mps, 8.0)
    if climb <= 0.0 then
        climb = 8.0
    end
    local w_lo = -desc
    if law_is_finite(h_m) and law_is_finite(f_eff) and law_is_finite(alt_accel_cap) then
        local frac = law_profile_num(profile.floor_approach_cap_frac, 0.5)
        if frac <= 0.0 then
            frac = 0.5
        end
        w_lo = math.max(w_lo, -math.sqrt(
            2.0 * frac * math.max(alt_accel_cap, 0.0) * math.max(h_m - f_eff, 0.0)))
    end
    return w_lo, climb, desc, desc_max
end

-- U43 (2026-12-01, review Q2), user, verbatim: "ramp, please". The routine
-- sink limit in force at `ias_kmh`: the VRS cap (`limits.vrs_max_descent_mps`)
-- at `limits.vrs_ias_threshold_kmh` rising linearly to the routine target
-- `desc` at `profile.routine_descent_full_ias_kmh`, so the limit no longer
-- steps from 8 to 4 m/s at 50 km/h. Below the threshold it returns `desc`:
-- the VRS block in `law_altitude_shaper` rules there, unchanged. Off (the
-- step) when the ramp's end is not above the threshold. A non-finite IAS
-- gives the ramp's tight end. Pure.
local function law_routine_sink_cap(ias_kmh, desc, limits, profile)
    local lo_kmh = limits.vrs_ias_threshold_kmh
    local hi_kmh = law_profile_num(profile.routine_descent_full_ias_kmh, 0.0)
    if not (hi_kmh > lo_kmh) then
        return desc
    end
    local vrs = limits.vrs_max_descent_mps
    if not law_is_finite(ias_kmh) then
        return math.min(desc, vrs)
    end
    if ias_kmh < lo_kmh then
        return desc
    end
    local frac = law_clamp((ias_kmh - lo_kmh) / (hi_kmh - lo_kmh), 0.0, 1.0)
    return math.min(desc, vrs + frac * (desc - vrs))
end

-- Sortie 12 design batch, item 2 -- the routine power balance. Returns
-- `accel_scale`, the share of its own rate the speed channel's
-- ACCELERATION may use: 1 unless the collective is out of power in
-- routine flight; otherwise the share of the wanted climb (`w_target`,
-- signed) the aircraft is getting (`w_m`), leaned by
-- `routine_power_share_accel`, never below `routine_accel_min_share`.
-- In level flight (`w_target` 0) a sink counts as climb not got, so an
-- acceleration that makes him sink eases the nose up (E6). A
-- non-finite input while out of power gives the minimum share.
--
-- Sortie 14 fix 2 (U46): `power_frac` is how far out of power, 0..1 --
-- 1 on the stop (or a lasting shortfall), easing in from
-- `routine_power_soft_collective` below it -- and the share eases
-- from 1 toward the balance in proportion, so the allowed acceleration
-- no longer steps when the collective touches or leaves its stop
-- (`debug-2026-12-01-s14.md`, observation 2). At `power_frac` 1 it is
-- the item-2 balance exactly, so the relay (soft start 1.0) is
-- unchanged bit for bit. A non-finite `power_frac` gives 1. Pure.
local function law_power_balance(power_frac, routine_vertical, w_target, w_m, profile)
    if not (power_frac > 0.0) or not routine_vertical then
        return 1.0
    end
    local min_share = law_clamp(law_profile_num(profile.routine_accel_min_share, 0.2), 0.0, 1.0)
    local balance = min_share
    if law_is_finite(w_target) and law_is_finite(w_m) then
        local share = law_clamp(law_profile_num(profile.routine_power_share_accel, 0.5), 0.2, 0.8)
        local min_span = law_profile_num(profile.routine_balance_min_span_mps, 4.0)
        if min_span <= 0.0 then
            min_span = 4.0
        end
        local deficit = math.max(0.0, w_target - w_m)
        local span = math.max(math.abs(w_target), min_span)
        local f = law_clamp(1.0 - deficit / span, 0.0, 1.0)
        balance = law_clamp(f * share / (1.0 - share), min_share, 1.0)
    end
    if power_frac >= 1.0 then
        return balance
    end
    return 1.0 - power_frac * (1.0 - balance)
end

-- Sortie 12 design batch, item 5 -- the speed integral's contribution to
-- the nose trim's rate (`d_theta_i`, deg/s): `-lambda * k_speed_i *
-- clamp(err_v, +-speed_i_err_clamp_mps)`, `err_v = v_ref - v_m` (IAS
-- above hover speed). Returns the rate and whether it is frozen. Frozen
-- (adds 0): the speed reference moving faster than
-- `speed_i_dv_ref_max_mps2`; `law_frozen` (speed yielding for
-- protection, the power balance below 1, a break); the previous nose
-- target at its clamp with the term pushing further; a non-finite error.
-- `k_speed_i` 0 or `lambda` 0 is off: exactly 0, never frozen. Pure.
local function law_speed_trim_rate(err_v, dv_ref, lambda, theta_d_prev, law_frozen, profile)
    local k = law_profile_num(profile.k_speed_i, 0.0)
    if k <= 0.0 or not law_is_finite(lambda) or lambda <= 0.0 then
        return 0.0, false
    end
    if not law_is_finite(err_v) or not law_is_finite(dv_ref) or law_frozen
        or math.abs(dv_ref) > law_profile_num(profile.speed_i_dv_ref_max_mps2, 0.2)
    then
        return 0.0, true
    end
    local e_max = math.max(law_profile_num(profile.speed_i_err_clamp_mps, 3.0), 0.0)
    local rate = -lambda * k * law_clamp(err_v, -e_max, e_max)
    if law_is_finite(theta_d_prev)
        and ((theta_d_prev >= profile.theta_max_deg and rate > 0.0)
            or (theta_d_prev <= profile.theta_min_deg and rate < 0.0))
    then
        return 0.0, true
    end
    return rate, false
end

-- `law_pedal_margin(state, measured, profile, ias_kmh)` -- BL-B147 split: the pedal-ceiling/
-- margin block `law_update` used to run inline (the low-speed yaw authority amendment's own
-- domain-corrected ceiling read, E8). Pure, no mutation; every comment below is unchanged from
-- where it used to sit in `law_update` itself.
local function law_pedal_margin(state, measured, profile, ias_kmh)
    -- Low-speed yaw authority amendment (2026-11-28), sections A-C/E8,
    -- "Pedal-ceiling domain correction" -- derived once per step,
    -- before the heading shaper (E8 needs it there) and reused by the
    -- vertical channel (B) and the speed channel (C) further down.
    -- `measured.pedal_ceiling_positive`/`_negative` is `run_active_
    -- frame`'s own merge of the module-level learner, same "unknown
    -- is the safe seed/zero" fallback posture `lambda` above already
    -- has; a non-finite reading (the standing non-finite-at-the-
    -- boundary rule) falls back the same way a missing one does. The
    -- write bias is NOT read here any more (2026-11-30 fix below) --
    -- `fc_pedal_ceiling` and `state.pedal_total` are already the same
    -- domain, so no bias correction belongs in this comparison.
    local pedal_ceiling_positive = measured.pedal_ceiling_positive
    if not law_is_finite(pedal_ceiling_positive) then
        pedal_ceiling_positive = profile.pedal_ceiling_seed_positive
    end
    local pedal_ceiling_negative = measured.pedal_ceiling_negative
    if not law_is_finite(pedal_ceiling_negative) then
        pedal_ceiling_negative = profile.pedal_ceiling_seed_negative
    end
    -- `state.pedal_total` is last frame's own `pedal_output_now`
    -- (pre-arg, pre-bias, law/command domain -- cached further down,
    -- section F). `fc_pedal_ceiling` is learnt from `p_meas = SIGN *
    -- arg` (`learn_pedal_ceiling`/`pedal_ceiling_gate`), and `p_meas`
    -- is ALSO law-domain: `learn_write_bias` defines `bias = written -
    -- p_meas` where `written` already carries the bias (`command_for`
    -- adds it before the value reaches `fc_last_command`), so at
    -- convergence `p_meas = written - bias = law_pedal`, not the
    -- physical/post-bias write. So `state.pedal_total` and `fc_pedal_
    -- ceiling` are already the same domain -- 2026-11-28's "domain
    -- correction" had this backwards and added the write bias a
    -- second time here, which is what made a ~55% real margin read as
    -- ~7% (`plans/flight-lift-vector/debug-2026-11-30-s7.md`, defect
    -- 1). Compare `state.pedal_total` directly, no bias term.
    local pedal_law_last = state.pedal_total or 0.0
    local pedal_ceiling_for_last = pedal_law_last >= 0.0
        and pedal_ceiling_positive or math.abs(pedal_ceiling_negative)
    local pedal_margin_frac = 1.0
    if pedal_ceiling_for_last > 0.0 then
        pedal_margin_frac = law_clamp(
            (pedal_ceiling_for_last - math.abs(pedal_law_last)) / pedal_ceiling_for_last,
            0.0, 1.0)
    end
    local pedal_near_ceiling =
        math.abs(pedal_law_last) >= (pedal_ceiling_for_last - profile.pedal_ceiling_margin)
    -- Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29.md`,
    -- whole-plan-check finding 2; user's own answer, `explore-notes.md`
    -- "Pedal capped: speed first, then climb", then refined the same
    -- day against the hover "move up" case, `BL-B144`, verbatim:
    -- "Increase collective/climb slowly in hover. If there's enough
    -- pedal authority available, we can climb. Maybe not as fast as
    -- we'd like, but within limits of how much pedal authority is
    -- available"): below `pedal_recovery_speed_kmh` (60 km/h, the same
    -- speed section C already recovers toward), how much climb is
    -- allowed is GRADED by `pedal_margin_frac` (already computed
    -- above, 0 at the physical stop, 1 with full margin), not a binary
    -- cutoff at `pedal_near_ceiling` -- "at the cap: none [the climb-
    -- scaling below reaches 0], and the speed-up applies" is still
    -- true as the `margin_frac -> 0` limit of the same formula. `pedal_
    -- capped_low_speed` (near-ceiling AND low-speed) stays its own,
    -- narrower flag for the `h_ref`-follow/wind-up guard below.
    -- **Not** used for section C's speed-up trigger any more -- see
    -- that trigger's own comment (fix round 2026-11-29, user direction
    -- restoring the 2026-11-28 order).
    -- A non-finite IAS is not low speed: the slow-flight need is unproven,
    -- and every consumer of this flag takes something away (U42).
    local pedal_low_speed_regime = law_is_finite(ias_kmh)
        and ias_kmh < profile.pedal_recovery_speed_kmh
    local pedal_capped_low_speed = pedal_near_ceiling and pedal_low_speed_regime
    return pedal_ceiling_positive, pedal_ceiling_negative, pedal_margin_frac, pedal_near_ceiling, pedal_low_speed_regime, pedal_capped_low_speed
end

-- `law_heading_shaper(state, next_state, measured, limits, profile, dt, lambda,
-- heading_accel_cap, pedal_margin_frac)` -- BL-B147 split: the heading/turn-rate shaper
-- `law_update` used to run inline (step 1, section B). Writes `next_state.r_ref`/`psi_ref`/
-- `turn_mode`/`bank_hold_deg`/`heading_goal_deg` directly (same shape as `law_update`'s own
-- other co-moving-field writes); returns `r_d` (the yaw damper and the rest of `law_update`
-- read it below) and `break_rate_ceiling` (read later by `s_turn`, nil outside a break).
-- Every comment below is unchanged from where it used to sit in `law_update` itself.
local function law_heading_shaper(state, next_state, measured, limits, profile, dt, lambda, heading_accel_cap, pedal_margin_frac)
    -- Step 1: heading/turn-rate shaper (section B, kept).
    local r_max = law_turn_rate_at_bank(limits.max_turn_bank_deg, measured.v_t_mps)
    local r_d
    -- "Fly it like the pilot" (2026-11-30), section A -- the break's own
    -- rate ceiling (set only inside the break branch below, section A's
    -- `s_turn`'s own denominator), hoisted to function scope so the
    -- collective section further down can read it. `nil` outside a
    -- break (every reader of it is itself gated on `is_break`, derived
    -- further down).
    local break_rate_ceiling = nil
    if state.bank_hold_deg ~= nil then
        -- LV-1 amendment, section A -- hold the BANK, not a fixed rate:
        -- turn rate is whatever that bank and the *current, changing*
        -- speed produce (`r_d = law_turn_rate_at_bank(bank_hold_deg,
        -- V_t)`), recomputed fresh every frame -- the turn tightens as
        -- speed falls inside the held bank, the same way a real pilot
        -- holding a bank would fly it. Bypasses the turn-rate shaper
        -- entirely (no accel-limited roll-in, no heading-error tracking
        -- term below -- "heading free-runs, no psi_ref [target]"): the
        -- trig identity `V*rad(law_turn_rate_at_bank(b, V)) == g*tan(
        -- rad(b))` for any `V` is what makes section C's `a_r,d`
        -- resolve to `g*tan(bank_hold_deg)` directly once `r_d` is
        -- derived this way, not a second formula.
        next_state.r_ref = law_turn_rate_at_bank(state.bank_hold_deg, measured.v_t_mps)
        next_state.psi_ref = law_wrap360(state.psi_ref + next_state.r_ref * dt)
        next_state.turn_mode = false
        r_d = next_state.r_ref
        -- LV-3 amendment, section F (U15): a held bank ends once lambda
        -- reaches 0 (25 km/h and below) -- heading holds on the heading
        -- reached, no snap (the next frame's "else" branch decays `r_
        -- ref` to zero through the shaper, already blended to the hover
        -- bandwidth/rate cap by then).
        if lambda <= 0.0 then
            next_state.bank_hold_deg = nil
            next_state.heading_goal_deg = next_state.psi_ref
            next_state.turn_mode = false
        end
    elseif state.turn_mode then
        local r_goal = state.turn_goal_deg_s
        local accel_limit = heading_accel_cap
        if r_max > 0.0 then
            accel_limit = math.min(heading_accel_cap, r_max / profile.t_roll)
        end
        -- LV-3 fix pass (review-lv3.md, turn_mode gap): a continuous
        -- "turn left/right" command's own rate is blended toward
        -- `hover_yaw_rate_max_deg_s` the same way the ordinary heading
        -- branch's `rate_limit` is blended (C) -- `r_goal` comes from
        -- `law_turn_rate_at_bank(max_turn_bank_deg, v_t)`, which is
        -- speed-inverse and returns ~102 deg/s at 2 m/s with nothing
        -- else to scale it down; at `lambda = 1` this is a no-op
        -- (`rate_cap = |r_goal|`, bit-exact with LV-2).
        local rate_cap = lambda * math.abs(r_goal)
            + (1.0 - lambda) * profile.hover_yaw_rate_max_deg_s
        local r_goal_capped = law_clamp(r_goal, -rate_cap, rate_cap)
        local dr = law_clamp(r_goal_capped - state.r_ref, -accel_limit * dt, accel_limit * dt)
        next_state.r_ref = state.r_ref + dr
        next_state.psi_ref = law_wrap360(state.psi_ref + next_state.r_ref * dt)
        -- "level_off goes through turn mode at 0. When r_ref reaches 0,
        -- Lua switches to heading mode with psi_goal = psi_ref" --
        -- the stopping point, not the heading at the moment "level off"
        -- was spoken.
        if math.abs(r_goal) < 1e-6 and math.abs(next_state.r_ref) < profile.turn_settle_deg_s then
            next_state.turn_mode = false
            next_state.heading_goal_deg = next_state.psi_ref
        end
        r_d = next_state.r_ref
            + profile.k_heading_track * law_wrap180(next_state.psi_ref - measured.psi_deg)
    else
        -- Decision 27 -- while a break's rate override is active, the
        -- rate ceiling and accel-limit (roll-in time) both come from
        -- it instead of the ordinary `max_turn_bank_deg`-derived rate;
        -- the accel limit uses the same roll-in formula (`r_max /
        -- t_roll`) `turn_mode` above already uses, just against the
        -- override's own magnitude.
        --
        -- LV-2 amendment, section B: the override's own 40 deg/s
        -- (`BREAK_TURN_RATE_DEG_S`) is a ceiling, not a target -- at
        -- typical break-entry speeds a steady 40 deg/s needs a bank
        -- well past the break's own `break_max_bank_deg` cap (the one
        -- heading-rate path in this file that, before this amendment,
        -- commanded a rate with nothing capping the resulting bank).
        -- `law_turn_rate_at_bank` is reused, the same function the
        -- ordinary continuous-turn branch above already calls with a
        -- different bank argument -- not a new formula.
        --
        -- LV-2 fix pass (review-lv2.md required fix 1): the cap above
        -- was built correctly but, as shipped, almost never binds --
        -- the `a_ref` formula below is the SAME critically-damped
        -- shaper the ordinary (non-break) case uses, and at
        -- `omega_heading` (0.3) its own natural peak rate for a 90 deg
        -- step (`err*omega/e`, independent of any ceiling once the
        -- ceiling exceeds it) is ~9.95 deg/s at every speed -- well
        -- under the break_max_bank_deg-derived cap (~14-29 deg/s at
        -- 120-250 km/h), so nothing ever drove `r_ref` far enough to
        -- reach it. A break needs its own, faster shaper bandwidth so
        -- the cap this section builds has something to actually cap --
        -- `break_omega_heading`, used only while a break is active,
        -- `zeta` unchanged (still critically damped, no overshoot).
        local omega_heading = profile.omega_heading
        local rate_limit = r_max > 0.0 and r_max or 30.0
        local accel_limit = heading_accel_cap
        if state.rate_override_deg_s ~= nil then
            omega_heading = profile.break_omega_heading
            rate_limit = math.min(
                math.abs(state.rate_override_deg_s),
                law_turn_rate_at_bank(profile.break_max_bank_deg, measured.v_t_mps))
            -- LV-3 amendment, section C ("A break keeps LV-2's own
            -- bandwidth and caps; below 80 km/h its rate_limit is
            -- blended the same way") -- the break's own bandwidth is
            -- unchanged, only the rate ceiling blends toward the hover
            -- rate cap as lambda falls, so a break entered slow at
            -- hover-ish speed becomes a calm pedal turn.
            rate_limit = lambda * rate_limit + (1.0 - lambda) * profile.hover_yaw_rate_max_deg_s
            accel_limit = rate_limit / profile.t_roll
            -- "Fly it like the pilot" (2026-11-30), section A -- "the
            -- ceiling the heading step already computes," captured here
            -- (hoisted to function scope, below) for `s_turn`'s own use
            -- further down. Never zero by construction (`law_turn_rate_
            -- at_bank` only returns 0 at `v_t_mps = 0`, and `profile.
            -- hover_yaw_rate_max_deg_s` is a positive constant) -- the
            -- `s_turn` division below still guards it defensively.
            break_rate_ceiling = rate_limit
        else
            -- LV-1 amendment, section A, E12 -- an inherited rate from
            -- the instant of a take (an m2->m1 unpark mid-turn in
            -- particular: mode 2 flies its own AI-autopilot law, not
            -- this shaper, so the measured rate it hands over can
            -- exceed the ordinary `max_turn_bank_deg`-derived ceiling)
            -- must never be clamped down to that ceiling on the very
            -- first `law_update` frame -- that instant cut is what
            -- produced the "first goes level" transient (sortie
            -- 2026-11-24, "Mode 2 to Mode 1 mid turn"). The ceiling
            -- governs where the shaper steers TOWARD; it must never cut
            -- what the aircraft is already doing. The critically-
            -- damped heading-error term below still decays an
            -- above-ceiling rate smoothly as the goal heading is
            -- approached -- never "by snapping the rate reference to 0
            -- first" (the plan's own stated goal state). A no-op once
            -- `state.r_ref` is itself already within the ordinary
            -- ceiling (every ordinary frame, by construction of this
            -- same clamp one step earlier).
            rate_limit = math.max(rate_limit, math.abs(state.r_ref))
            -- LV-3 amendment, section C: "the heading shaper's
            -- bandwidth, rate cap... blend with lambda" -- the ordinary
            -- (non-break) case only; a break keeps its own bandwidth
            -- (above).
            omega_heading = lambda * profile.omega_heading + (1.0 - lambda) * profile.hover_omega_heading
            -- Low-speed yaw authority amendment, section C (E8) -- a
            -- commanded right hover turn consumes pedal margin through
            -- `turn_coord_pedal`/the hover yaw integral, not through
            -- collective, so section B's ease (below) does nothing for
            -- it. Instead the hover rate cap itself is scaled down by
            -- the fraction of pedal margin actually remaining, never
            -- below `pedal_turn_rate_floor_frac` of its nominal value
            -- (a hover turn never stops dead purely from pedal margin,
            -- only runs at 30% of its own rate, U25). No-op (scale = 1)
            -- the moment margin is ample.
            local hover_rate_cap = profile.hover_yaw_rate_max_deg_s
                * law_clamp(pedal_margin_frac, profile.pedal_turn_rate_floor_frac, 1.0)
            rate_limit = lambda * rate_limit + (1.0 - lambda) * hover_rate_cap
        end
        local err = law_wrap180(state.heading_goal_deg - state.psi_ref)
        local a_ref = omega_heading * omega_heading * err
            - 2.0 * profile.law_zeta * omega_heading * state.r_ref
        a_ref = law_clamp(a_ref, -accel_limit, accel_limit)
        next_state.r_ref = law_clamp(state.r_ref + a_ref * dt, -rate_limit, rate_limit)
        next_state.psi_ref = law_wrap360(state.psi_ref + next_state.r_ref * dt)
        r_d = next_state.r_ref
            + profile.k_heading_track * law_wrap180(next_state.psi_ref - measured.psi_deg)
    end
    return r_d, break_rate_ceiling
end

-- `law_altitude_shaper(...)` -- BL-B147 split: the altitude/terrain/floor-protection block
-- `law_update` used to run inline (step 1's altitude section, M3's terrain floor/look-ahead,
-- floor protection, the pedal-ceiling climb ease). Writes `next_state.w_ref`/`h_ref`/
-- `terrain_return`/`terrain_binding`/`floor_binding`/`pedal_binding`/the `dbg_*` trace fields
-- directly; returns the values the rest of `law_update` (the speed/collective/cyclic sections)
-- still reads. Every comment below is unchanged from where it used to sit in `law_update`
-- itself.
local function law_altitude_shaper(state, next_state, measured, limits, profile, dt, ias_kmh, alt_accel_cap, alt_accel_cap_routine, pedal_near_ceiling, pedal_capped_low_speed, pedal_margin_frac, pedal_low_speed_regime)
    -- BL-16 M3 (`plans/flight-lift-vector/plan.md`, section A): the one
    -- effective floor, derived fresh every step, never stored. An AGL
    -- goal floors at `min(limits.floor_agl_m, AGL goal)` (U18: every
    -- AGL goal in the system is "explicit" by construction); a
    -- barometric goal floors at `limits.floor_agl_m` outright ("the
    -- 40 m floor is especially for barometric mode").
    local f_eff = limits.floor_agl_m
    if state.alt_goal_ref == "agl" then
        f_eff = math.min(limits.floor_agl_m, state.alt_goal_m)
    end

    -- Step 1 (altitude, section B, kept): position+rate shaper towards
    -- the AGL-equivalent goal. A barometric goal is converted every
    -- frame via the currently-measured ASL-AGL offset.
    local alt_goal_agl = state.alt_goal_m
    if state.alt_goal_ref == "baro" then
        alt_goal_agl = state.alt_goal_m - (measured.asl_m - measured.h_m)
    end
    -- M3 section A ("The floor beneath"): a no-op for an AGL goal
    -- (its own floor is itself, or `f_eff` below it); for a barometric
    -- goal whose AGL equivalent falls below the floor, raised to it.
    alt_goal_agl = math.max(alt_goal_agl, f_eff)
    -- Decision 29 -- while a break's rate override is active, the
    -- shaper's own *effective* target is floored at the break's own
    -- height-loss budget below its entry height (never above the
    -- standing `alt_goal_m` itself, which a break never writes -- "a
    -- break replaces only the heading goal"). Stops applying the
    -- instant the break settles (the clearing below).
    --
    -- M3 amendment: `f_eff` replaces `profile.break_floor_agl_m`
    -- (removed) -- "one floor is better, use 50 m" (user), so the
    -- break shares the same effective floor every other command now
    -- uses, rather than a second one of its own. `break_max_height_
    -- loss_m` (100.0) is unchanged -- both budgets apply together via
    -- this same `max()`. `break_floor` is hoisted to the enclosing
    -- scope (declared just above this `if`) so the shortfall block
    -- (section C, below) can read the same computed value rather than
    -- re-deriving the formula.
    local break_floor = nil
    local is_break = state.rate_override_deg_s ~= nil and state.break_entry_h_m ~= nil
    if is_break then
        break_floor = math.max(f_eff, state.break_entry_h_m - limits.break_max_height_loss_m)
        alt_goal_agl = math.max(alt_goal_agl, break_floor)
    end
    -- LV-2 rework (2026-11-28), section D.1 -- the release fraction,
    -- hoisted here so both the collective/vertical-channel redesign
    -- below (D.2/D.3) and the shortfall block (D.4, further down) read
    -- the same computed value. `break_release = 1` (plenty of height)
    -- by default outside a break, since every reader below is also
    -- gated on `is_break`.
    local break_release = 1.0
    if is_break then
        local height_margin_m = measured.h_m - break_floor
        -- Sink signal correction (2026-11-28, plan check R2): `measured.
        -- w_mps` (`LoGetVerticalVelocity`, already read every frame, the
        -- same term `a_u_d`'s own error reads), not `state.w_ref` --
        -- the shaper's own second-order reference integrates toward
        -- the break floor on its own clock with no feedback from the
        -- real aircraft while RELEASED, so in a break longer than
        -- ~20 s it reaches ~0 before the real margin runs out, exactly
        -- when the lead is needed.
        local sink_lead_m = profile.break_recovery_lead_s * math.max(0.0, -measured.w_mps)
        local effective_band_m = math.max(profile.break_height_give_band_m, sink_lead_m)
        -- Division-safety guard (boundary-float standing rule), same
        -- posture as the pre-existing `height_available_frac` guard
        -- below: a non-positive band degrades to no height available
        -- at all, never a crash or a propagated non-finite value.
        if effective_band_m > 0.0 then
            break_release = law_clamp(height_margin_m / effective_band_m, 0.0, 1.0)
        else
            break_release = 0.0
        end
        -- "Fly it like the pilot" (2026-11-30), section A, U32 --
        -- "height to spare at entry": the collective-hold drop (below)
        -- shrinks continuously as the height available AT ENTRY shrinks
        -- toward the floor, folded into this SAME `break_release`
        -- fraction (so every existing reader -- the hold weight below,
        -- D.2's `a_u_d` blend, the shortfall routing, `recovery_phi_
        -- scale` -- gets the height-scaled behaviour with no separate
        -- plumbing). U32 (answered yes): the whole `break_max_height_
        -- loss_m` budget above the floor, linear. A non-finite `break_
        -- entry_h_m` or a non-positive budget is the safe side (no
        -- drop, height held) -- `s_h = 0.0`, never a plausible default.
        local s_h = 0.0
        if law_is_finite(state.break_entry_h_m) and limits.break_max_height_loss_m > 0.0 then
            s_h = law_clamp(
                (state.break_entry_h_m - f_eff) / limits.break_max_height_loss_m, 0.0, 1.0)
        end
        break_release = break_release * s_h
        next_state.dbg_s_h = s_h
    end
    -- Sortie 12 design batch, item 6 (the 10 % rule): in HOLD the height
    -- reference is in a frozen-datum frame and the routine feedback reads
    -- the height above that datum (`law_update`, `h_m + tf_offset`), so he
    -- flies level while the ground moves under him. Leaving HOLD shifts
    -- `h_ref` back to AGL before the shaper reads it, so nothing steps.
    -- Protection always reads the true AGL. `tf_shift` is 0 in FOLLOW.
    local tf_d = law_terrain_follow_deadband(state, profile)
    local tf_hold, tf_offset, tf_shift = law_terrain_follow(state, measured, tf_d, is_break, profile)
    local h_ref_base = state.h_ref + tf_shift
    local err_h = alt_goal_agl - h_ref_base

    -- M3 section B (Q1 -> A, the look-ahead): what each fresh grid
    -- point ahead asks of the vertical reference, from `measured.
    -- terrain` (`run_active_frame`'s own projection, `nil` when stale/
    -- absent/ASL invalid). `ground_asl` is the bare ground ASL height
    -- beneath the aircraft right now.
    local ground_asl = measured.asl_m - measured.h_m
    local w_lo, w_hi, routine_desc, routine_desc_max = law_routine_rate_band(
        measured.h_m, f_eff, alt_accel_cap, profile)
    local routine_sink_cap = law_routine_sink_cap(ias_kmh, routine_desc, limits, profile)
    w_lo = math.max(w_lo, -routine_sink_cap)

    -- Sortie 14 design pass, item 1 -- the just-in-time terrain climb. Holding an AGL over
    -- rising ground means flying the ground's own vertical rate, so `w_tf` (that rate, from
    -- `law_terrain_rise_rate`) is a term of the reference in its own right: `w_ref` is the
    -- AGL part plus `w_tf`, the shaper damps and `h_ref` integrates the AGL part, and the
    -- band, VRS caps, governor and feed-forward read the whole `w_ref`. `w_tf` rises only, is
    -- slewed at the routine cap inside the band, and aims at 0 in HOLD, in a break, for a
    -- barometric goal and with no trustworthy ground beneath. It replaces the routine
    -- look-ahead branch, whose goal-coupled rate had to be gated off as soon as its own climb
    -- made the shaper brake (finding 2: dipped to 72 m at "altitude 100" over a 30 m rise).
    -- Each `w_tf` term below is applied only when non-zero, so a flat-ground step is the
    -- shaper's bit for bit (`x + 0.0` turns `-0.0` into `0.0`).
    local w_tf_prev = law_profile_num(state.w_tf, 0.0)
    local w_tf_target = 0.0
    if not tf_hold and not is_break and state.alt_goal_ref == "agl" and measured.asl_valid ~= false then
        w_tf_target = law_terrain_rise_rate(measured.terrain, ground_asl, measured.v_g_f, profile)
    end
    local w_tf_band = math.max(w_hi, 0.0)
    local w_tf_step = alt_accel_cap_routine * dt
    local w_tf = law_clamp(
        law_clamp(law_clamp(w_tf_target, 0.0, w_tf_band), w_tf_prev - w_tf_step, w_tf_prev + w_tf_step),
        0.0, w_tf_band)
    local w_agl_prev = state.w_ref
    if w_tf_prev ~= 0.0 then
        w_agl_prev = state.w_ref - w_tf_prev
    end
    local a_ref_h = profile.omega_alt * profile.omega_alt * err_h
        - 2.0 * profile.law_zeta * profile.omega_alt * w_agl_prev
    if w_tf ~= w_tf_prev then
        a_ref_h = a_ref_h + (w_tf - w_tf_prev) / dt
    end
    a_ref_h = law_clamp(a_ref_h, -alt_accel_cap_routine, alt_accel_cap_routine)

    -- Ground avoidance (protective): `c = f_eff`, compared against
    -- `ground_asl + f_eff`, which cancels `f_eff` and reduces the gate
    -- to `t > ground_asl` -- a pure, goal-independent terrain-
    -- elevation comparison. "Ground avoidance is ground avoidance. My
    -- commanded altitude is something different" (user, 2026-11-29).
    -- This is what feeds `terrain_binding` below, uncapped past the
    -- routine caps but bounded sanely (`protective_accel_cap_mps2`),
    -- and ranked ABOVE the routine demand (`a_ref_h`, `w_tf`'s climb
    -- included) by the `math.max` below (the user's own
    -- priority order: "aircraft limits and controllability first, then
    -- the protective need ... then the routine profile").
    --
    -- Sortie 12 design batch, U38: the trigger ignores a point standing
    -- no more than `floor_relief_deadband_frac` x `f_eff` above the ground
    -- beneath (the baseline rises by that much); the demand, once it
    -- fires, still clears the point by the full `f_eff` (the clearance
    -- `c` is unchanged). Still a pure terrain-elevation test, never the
    -- goal. 0 is the gate as flown on the M3 card.
    local w_floor = law_terrain_w_floor(
        measured.terrain, f_eff,
        ground_asl + f_eff * (1.0 + math.max(law_profile_num(profile.floor_relief_deadband_frac, 0.0), 0.0)),
        measured.v_g_f, measured.asl_m, profile)

    -- Floor protection -- needed means needed (2026-11-28,
    -- `plans/flight-lift-vector/plan.md`, "Floor protection -- needed
    -- means needed"): the established-sink stopping-margin trigger
    -- (margin to `floor_for_arrest` less than the sink's own kinematic
    -- stopping distance at `alt_accel_cap`), evaluated every frame
    -- regardless of `is_break`, placed immediately before the terrain/
    -- pedal combination it joins -- one mechanism reconciling the
    -- break case, the general non-break case, and the pedal-ceiling-
    -- ease exit, rather than three independent fixes. `alt_accel_cap`
    -- decides only WHETHER ordinary tracking can make the margin (the
    -- trigger); once it says no, the demand itself (`a_required`) is
    -- never re-capped at the ORDINARY comfort cap -- "needed means
    -- needed" removes the `min(..., floor_binding_accel_cap_mps2)` an
    -- earlier, unbuilt design had.
    --
    -- Debug 2026-11-29 (defect 2; widened by the user the same day to
    -- "sane values, always... for any Petrovich action"): "needed
    -- means needed" removing the comfort cap is not removing every
    -- cap. The sortie measured `a_required` = 1458 m/s^2 and a one-
    -- frame `w_ref` of 59 m/s -- neither is a value the Mi-24P's
    -- collective/rotor system can produce, so passing it uncapped into
    -- `a_u_d` is itself an invariant violation, not a faithful
    -- "needed" demand. `protective_accel_cap_mps2`/`protective_w_cap_
    -- mps` (Tuning constants) are the physically-plausible emergency
    -- ceiling this and the terrain branch below are now bounded to --
    -- well above the ordinary comfort cap (so "needed means needed"
    -- still holds against it in every case this plan's own probes
    -- measured), but never past what the airframe could sanely be
    -- asked for.
    --
    -- Sortie 14 design pass, U48 (user, 2026-12-01: "OK for U48-50"): outside a break the arrest
    -- line is a little under the floor, `F_eff x (1 - floor_dip_tolerance_frac)`; the routine
    -- shaper still holds the floor itself, so the band between is the routine law's. At the
    -- floor, any sink at all used to call protection, with no real sink behind it. Held to
    -- 0..0.1, the user's "10% also for the floor, temporarily"; 0 (or a broken value) is the
    -- floor itself.
    local floor_for_arrest = f_eff
    if is_break then
        floor_for_arrest = break_floor
    else
        local dip = law_clamp(law_profile_num(profile.floor_dip_tolerance_frac, 0.0), 0.0, 0.1)
        if dip > 0.0 then
            floor_for_arrest = f_eff * (1.0 - dip)
        end
    end
    local sink_now = math.max(0.0, -measured.w_mps)
    local stopping_margin_m = (sink_now * sink_now) / (2.0 * math.max(alt_accel_cap, 1e-6))
    -- Deviation from the plan's own pseudocode (flagged, not silently
    -- folded in): the plan's own trigger reads `(measured.h_m - floor_
    -- for_arrest) < stopping_margin_m` alone. This mechanism is named,
    -- and derived, for an ESTABLISHED SINK (`sink_now`) -- the
    -- kinematic stopping-distance formula only means anything when
    -- something is actually descending. Without `sink_now > 0.0` the
    -- trigger also fires whenever already below `floor_for_arrest`
    -- with NO sink at all (`stopping_margin_m` is then exactly 0.0, so
    -- the trigger reduces to the trivial "h_m < floor_for_arrest"),
    -- which the plan's own text never names as a case this mechanism
    -- is meant to catch -- the ordinary shaper already handles it
    -- (`alt_goal_agl` is already floored at `f_eff`, so `a_ref_h`
    -- already asks to climb back out on its own). Binding there anyway
    -- would set `a_required = 0.0` (0^2 over anything) and -- via the
    -- `h_ref`-follows-measured branch below -- freeze the vertical
    -- reference at the floor forever, worse than doing nothing. Caught
    -- by two PRE-EXISTING, unrelated regression tests this amendment
    -- must not break (`TestM3FloorDerivation::test_baro_goal_whose_agl_
    -- equivalent_is_low_floors_at_the_floor`, `TestEngineRpmGatedColl
    -- ectiveSchedule::test_schedule_tapers_the_increase...`), both of
    -- which start below the floor at rest. `sink_now > 0.0` excludes
    -- exactly that degenerate case and nothing else -- at the trigger's
    -- own boundary (margin == stopping distance) `a_required` equals
    -- `alt_accel_cap` exactly, so the hand-off from the ordinary
    -- shaper to this mechanism is continuous, not a second guard
    -- layered on top of the first.
    local floor_binding = sink_now > 0.0 and (measured.h_m - floor_for_arrest) < stopping_margin_m
    local a_ref_final = a_ref_h
    if floor_binding then
        local margin_now = math.max(measured.h_m - floor_for_arrest, 0.1)
        local a_required = (sink_now * sink_now) / (2.0 * margin_now)
        -- Sortie 14 design pass, item 2 (b): a protective branch only raises, as the terrain
        -- branch below does -- the shaper's own climb out from under the floor is kept.
        a_ref_final = math.max(a_ref_h, law_clamp(
            a_required, -profile.protective_accel_cap_mps2, profile.protective_accel_cap_mps2))
    end

    -- M3 section C: "w_ref = max(w_shaper, w_floor), approached at the
    -- accel cap (no step)" -- implemented in acceleration space (the
    -- floor's own demand, as an acceleration that would reach it from
    -- `state.w_ref` by the time this step's `dt` has passed). The
    -- trigger is the capped-vs-capped comparison (so a well-warned,
    -- ordinary terrain climb is unaffected -- its own capped demand
    -- never exceeds the capped ordinary demand in the first place)
    -- OR, since the terrain trigger amendment (2026-12-01), a climb
    -- need the routine reference will not reach this step (the clause
    -- below); once either holds, the UNCAPPED terrain demand replaces
    -- the current `a_ref_final` (needed-means-needed, same posture as
    -- `floor_binding` above).
    -- Positive `w_floor` climbs him early; negative `w_floor` bounds a
    -- descent toward a ridge above the ground beneath him now.
    --
    -- Debug 2026-11-29 (defect 2, same "sane values" bound as `floor_
    -- binding` above): once genuinely binding, the uncapped demand is
    -- still clamped to `protective_accel_cap_mps2` -- "needed means
    -- needed" against the ordinary comfort cap, not against every
    -- cap. Without this, a bogus or merely large `w_floor` (defect 1,
    -- or a genuinely steep point close in) could still hand `a_u_d` an
    -- acceleration the real aircraft cannot produce.
    local terrain_binding = false
    if w_floor ~= nil then
        -- Debug 2026-11-30 (sortie 12, Cause A, `plans/flight-lift-
        -- vector/debug-2026-11-30-s12.md`): `w_floor` is a LOWER bound
        -- on vertical speed, so this branch may only ever RAISE the
        -- demand. After U31 the routine shaper clamps at `alt_accel_
        -- cap_routine` (up to 2.0) while this trigger stayed on `alt_
        -- accel_cap` (1.0): over ordinary ground (`w_floor` about
        -- -200 m/s) the capped terrain side was -1.0, "above" any
        -- routine descent or level-off demand past -1.0, and the
        -- branch then installed the uncapped demand TOWARD `w_floor`
        -- (-5 m/s^2 down to -12 m/s) -- a floor turned pull-down.
        -- Two changes: (1) both sides of the trigger are on the SAME
        -- unscheduled cap, which makes it exactly the pre-U31 trigger
        -- (`clamp(clamp(x, routine), cap) == clamp(x, cap)`), so a
        -- routine demand alone can never set it off and protection
        -- fires no later than before U31; (2) the installed demand is
        -- `max`-ed against the current one, so no cap arrangement can
        -- make this branch lower it again. Since the terrain trigger
        -- amendment (2026-12-01) a routine demand can no longer hold it
        -- off when the ground needs a climb (`w_floor > 0`): the clause
        -- below. A descent bound (`w_floor <= 0`) is still the capped
        -- comparison alone.
        --
        -- Terrain trigger amendment (2026-12-01, `plans/flight-lift-
        -- vector/plan.md`): the capped test alone locks out once the
        -- routine side sits on the 1.0 cap (`w_tf`'s slew, or a
        -- commanded climb pinning the shaper), and the ground then got
        -- no protection however far it outran the reference. The second
        -- clause binds when the ground needs a climb (`w_floor > 0`, a
        -- terrain-elevation fact that never reads the goal, U21 revised)
        -- that the routine reference will not have by the end of this
        -- step. `w_hi` is in it because routine's band caps that rate:
        -- without it protection lets go as soon as the reference catches
        -- `w_floor`, the band drops it back to its top, and protection
        -- binds again (toy plant, commanded climb toward a ridge: 52
        -- protection edges without it, 2 with it).
        local a_ref_terrain = law_clamp(
            (w_floor - state.w_ref) / dt,
            -profile.protective_accel_cap_mps2, profile.protective_accel_cap_mps2)
        if law_clamp(a_ref_terrain, -alt_accel_cap, alt_accel_cap)
            > law_clamp(a_ref_final, -alt_accel_cap, alt_accel_cap)
            or (w_floor > 0.0 and w_floor > math.min(state.w_ref + a_ref_final * dt, w_hi))
        then
            a_ref_final = math.max(a_ref_final, a_ref_terrain)
            terrain_binding = true
        end
    end
    -- Item 6: a protective binding leaves HOLD this step (its own branch
    -- snaps `h_ref` to the true AGL).
    if tf_hold and (terrain_binding or floor_binding) then
        tf_hold, tf_offset = false, 0.0
    end
    -- Low-speed yaw authority amendment, section B (E6, Finding 1/4) --
    -- a third contender in this same combination, strictly subordinate
    -- to both terrain and the floor (Finding 4: "ground/terrain safety
    -- never yields to the attitude manoeuvre" -- floor protection
    -- joins that same priority, needed-means-needed, "and not floor_
    -- binding" the only new condition) -- evaluated only when neither
    -- is already binding, only while the collective still wants more
    -- climb (`a_ref_h > 0`, nothing to ease against otherwise), and
    -- only while there is height to spare above `F_eff` -- past that
    -- point this section hands off to section C (the speed-up
    -- fallback, further down) rather than asking for more descent.
    --
    -- U42 (2026-12-01, review finding 1b), user, verbatim: "in very hard
    -- acceleration with full collective, yes. But we're not building
    -- that, so for Petrovich, slow speed only suffices." Only below
    -- `pedal_recovery_speed_kmh`: at speed a "pedal at the stop" reading
    -- is a wrong belief, and holding the collective back on it left a
    -- descent at 250 km/h unarrested in the review's toy plant.
    local pedal_binding = false
    next_state.dbg_a_ref_pedal = nil
    if not terrain_binding and not floor_binding and pedal_near_ceiling and a_ref_h > 0.0
        and pedal_low_speed_regime
        and measured.h_m > (f_eff + profile.pedal_no_height_margin_m)
    then
        local a_ref_pedal = -profile.pedal_ceiling_ease_accel_mps2
        if a_ref_pedal < a_ref_final then
            a_ref_final = a_ref_pedal
            pedal_binding = true
            -- Diagnostic-only (section D), same posture as `dbg_
            -- terrain_w_floor` -- never read by any `law_*` function.
            next_state.dbg_a_ref_pedal = a_ref_pedal
        end
    end
    -- Debug 2026-11-29 (whole-plan-check finding 2, user's own answer
    -- "Pedal capped: speed first, then climb", refined by `BL-B144`
    -- -- see `pedal_low_speed_regime`'s own comment above for the
    -- refinement's exact words). **Re-scoped 2026-11-29 (sortie-3 batch,
    -- `plans/flight-lift-vector/debug-2026-11-29-s3.md`, defects 1/2) --
    -- superseding the first cut's "every upward demand below 60 km/h,
    -- linear from zero pedal", which the sortie flew into a floor-
    -- crossing sink at 30 km/h.** The user's own words, after that
    -- sortie: "1 - as recommended [limit only a commanded climb; hold/
    -- arrest/floor/terrain/recovery keep full authority, speed up if
    -- the pedal is truly pinned and altitude cannot be held]. 2 -
    -- accepted [bite only near the stop, not linearly from zero]."
    --
    -- Two narrowings from the first cut, both required together:
    --
    -- (1) Scope: only the plain shaper's own positive demand, while a
    -- commanded climb toward a higher goal is actually in progress
    -- (`state.climb_commanded`, set by `law_apply_goal` on a new `alt_
    -- m`, cleared once `in_band_altitude`). Altitude hold, sink arrest
    -- under an UNCHANGED goal, floor/terrain protection
    -- and the pedal-ceiling ease (`pedal_binding`) all keep full
    -- authority unconditionally -- `a_ref_is_plain_shaper` excludes
    -- every one of those branches from ever landing here, regardless of
    -- `climb_commanded`.
    --
    -- (2) Grading: no longer linear from zero pedal. `climb_pedal_
    -- scale` is 1.0 (no reduction at all) until the remaining margin
    -- drops inside `pedal_climb_margin_band_frac` (0.1) of the stop,
    -- then ramps linearly to 0 exactly at the stop -- `margin_frac =
    -- pedal_climb_margin_band_frac` is the no-op boundary, `margin_frac
    -- = 0` is the same "no climb at all" the first cut's binary case
    -- gave. An ample-margin low-speed climb (hover "move up" with no
    -- yaw disturbance) is still unaffected either way.
    --
    -- This is deliberately the one place in the law where a genuinely
    -- uncapped, otherwise-winning demand could still be reduced for
    -- controllability -- but now it can only ever touch a COMMANDED
    -- climb, never the protective branches "aircraft limits and
    -- controllability first" was never meant to blunt.
    if tf_hold and pedal_binding then
        tf_hold, tf_offset = false, 0.0
    end
    local a_ref_is_plain_shaper = not floor_binding and not terrain_binding and not pedal_binding
    local climb_pedal_scale = 1.0
    if pedal_margin_frac < profile.pedal_climb_margin_band_frac then
        climb_pedal_scale = law_clamp(
            pedal_margin_frac / profile.pedal_climb_margin_band_frac, 0.0, 1.0)
    end
    if pedal_low_speed_regime and a_ref_final > 0.0 and a_ref_is_plain_shaper
        and state.climb_commanded
    then
        a_ref_final = a_ref_final * climb_pedal_scale
    end
    next_state.w_ref = state.w_ref + a_ref_final * dt
    -- Debug 2026-11-30 (sortie 8, vertical overshoot,
    -- `plans/flight-lift-vector/debug-2026-11-30-vertical-overshoot.md`):
    -- the braking-distance ceiling the SPEED channel's `dv_ref` got on
    -- 2026-11-25 (`debug-2026-11-25.md`, "fifth re-fly" -- `dv_ref_
    -- ceiling` below) was never mirrored here. `w_ref` plays exactly
    -- the same role for `h_ref` that `dv_ref` plays for `v_ref`: a
    -- reference RATE, driven by a critically-damped acceleration law
    -- (`a_ref_h`) whose only bound is the comfort cap (`alt_accel_
    -- cap`), so the identical saturation-windup mechanism applies. A
    -- large `err_h` keeps `a_ref_h` pinned at `alt_accel_cap` long
    -- enough that `w_ref` winds up past the speed that braking at
    -- `alt_accel_cap` could still arrest by the time `h_ref` reaches
    -- the goal -- confirmed in a toy-plant replay of this exact
    -- scenario (the shaper alone, no plant lag): a plain 128->265 m
    -- AGL climb at 150 km/h overshoots to 299 m (34 m past goal)
    -- before a single-sign-change settle, matching the sortie's own
    -- measured swing in kind (the real swing's larger size layers the
    -- real aircraft's own lag on top of this). Scoped to the plain
    -- shaper only (`a_ref_is_plain_shaper`, already computed above for
    -- the climb-pedal-scale guard) -- same posture as the goal-jerk
    -- ramp's own protective bypass (U27): a genuine floor/terrain/
    -- pedal-ceiling protective demand must reach its own uncapped,
    -- sane-value target without a ROUTINE braking-distance bound in
    -- its way; those branches already carry their own sane-value
    -- clamps (`protective_w_cap_mps`, the VRS cap, the power governor)
    -- further down, unaffected by this one.
    --
    -- Debug 2026-11-30 (sortie 11, `plans/flight-lift-vector/debug-2026-11-30-s11.md`): the
    -- sortie-11 overshoot came from the routine look-ahead branch overriding `a_ref_final`
    -- upstream of this ceiling, not from its scoping; that branch is gone since the sortie 14
    -- design pass (item 1).
    --
    -- Sortie 14 (`debug-2026-12-01-s14.md`, observation 1): when the ceiling moves `w_ref`,
    -- `a_ref_final` takes the reference's real acceleration, as the rate band below does.
    -- Otherwise, under 150 km/h (cap < 1), the raw shaper value stays negative for ~2 s while
    -- the ceiling is already braking a descent, and the feed-forward pushes the collective
    -- down. Bounded by the same routine cap the ceiling is built from.
    --
    -- Sortie 14 design pass, item 1: the ceiling bounds the AGL part (`w_ref - w_tf`); the
    -- ground's own rise rate rides on top of it.
    if a_ref_is_plain_shaper then
        local w_ref_ceiling = math.sqrt(2.0 * math.max(alt_accel_cap_routine, 1e-6) * math.abs(err_h))
        local w_agl = next_state.w_ref
        if w_tf ~= 0.0 then
            w_agl = next_state.w_ref - w_tf
        end
        local w_ceiled = law_clamp(w_agl, -w_ref_ceiling, w_ref_ceiling)
        if w_ceiled ~= w_agl then
            if w_tf ~= 0.0 then
                w_ceiled = w_ceiled + w_tf
            end
            a_ref_final = law_clamp((w_ceiled - state.w_ref) / dt,
                -alt_accel_cap_routine, alt_accel_cap_routine)
            next_state.w_ref = w_ceiled
        end
    end
    -- Sortie 12 design batch, item 1: "routine" is the mirror image of
    -- protective -- no floor, terrain or pedal binding and no break.
    -- Routine terrain following is routine. In routine flight the
    -- reference stays inside the rate band (climb at most
    -- `routine_climb_rate_mps`, sink at most `routine_descent_rate_mps`,
    -- slower close above the floor); the VRS caps below stay a separate,
    -- later clamp, so the slow-speed rules still override.
    --
    -- When the band clamps, `a_ref_final` becomes the reference's real
    -- acceleration this step, so `a_u_goal_s` never asks for +-2 m/s^2
    -- against a reference held still at the band edge (toy plant: a 100 m
    -- climb held `a_u_d` at +2.0 for 6 s with `w_ref` pinned at 8).
    -- Clamped to the routine cap: when `w_ref` starts outside the band (a
    -- take in a 12 m/s sink, a break's end, protection handing back) the
    -- reference snaps, but the raw `/ dt` would be 120 m/s^2 at 33 ms
    -- (review 2026-12-01, finding 4).
    local routine_vertical = not floor_binding and not terrain_binding
        and not pedal_binding and not is_break
    if routine_vertical then
        local w_band = law_clamp(next_state.w_ref, w_lo, w_hi)
        if w_band ~= next_state.w_ref then
            a_ref_final = law_clamp((w_band - state.w_ref) / dt,
                -alt_accel_cap_routine, alt_accel_cap_routine)
            next_state.w_ref = w_band
        end
    end
    -- The sink limit in force for the wall (item 1): the routine target
    -- (ramped between 50 and 80 km/h, U43), or the VRS cap where that is
    -- tighter (set in the VRS block below).
    local sink_limit = routine_sink_cap
    -- Debug 2026-11-29 (defect 2, "sane values, always"): belt-and-
    -- suspenders bound on the reference itself, not only on the
    -- acceleration that drives it -- a protective demand sustained
    -- for several frames could otherwise still integrate `w_ref` past
    -- a physically sane vertical speed even with `protective_accel_
    -- cap_mps2` in place. Scoped to `floor_binding`/`terrain_binding`
    -- (the uncapped-but-sane branches) only -- a large but ordinary
    -- player-commanded rate (e.g. a steep manual descent) is not this
    -- mechanism's business and must stay exactly as capped/uncapped
    -- as the rest of this law already leaves it.
    if floor_binding or terrain_binding then
        next_state.w_ref = law_clamp(
            next_state.w_ref, -profile.protective_w_cap_mps, profile.protective_w_cap_mps)
    end
    -- M3 section C ("Ease down past the crest", U20): on the return
    -- after a terrain-driven climb, the descent rate is capped --
    -- gentler than "no limit" but never tighter than Decision 31's VRS
    -- guard below, which still binds first at low speed.
    if state.terrain_return then
        next_state.w_ref = math.max(next_state.w_ref, -profile.terrain_ease_down_mps)
    end
    -- Decision 31 -- vortex ring state, every mode-1 state (not only a
    -- break): below the VRS IAS threshold, the descent-rate reference
    -- is capped regardless of how large the altitude error driving it
    -- is. Keyed on IAS (`ias_kmh`, not ground speed) -- VRS is a rotor/
    -- airspeed phenomenon, confirmed by the user, verbatim, 2026-11-29:
    -- "vortex ring protection on airspeed".
    --
    -- Debug 2026-11-29 (sortie-3 batch, item 3): two-tier, not one flat
    -- cap -- `vrs_max_descent_mps` (4 m/s) down to `vrs_tight_ias_kmh`
    -- (25 km/h), then a GRADUAL linear taper to the tighter `vrs_tight_
    -- max_descent_mps` (2 m/s) at zero IAS. User, verbatim: "4 m/s
    -- should be safe down to 25 km/h, 2 m/s between 0-25 km/h. You can
    -- make it a gradual transition." Sortie 3 flight 1's own failure
    -- (a commanded descent at 40-45 km/h, reference held at -4 m/s,
    -- actual sink running to -16 m/s) was defect 2's missing sane-value
    -- clamp on the REFERENCE, already fixed above (`floor_binding`/
    -- `terrain_binding`'s `protective_w_cap_mps`) -- this tier only
    -- changes the VRS cap's own two numbers/boundary, nothing else.
    if ias_kmh < limits.vrs_ias_threshold_kmh then
        local vrs_cap = limits.vrs_max_descent_mps
        if ias_kmh < limits.vrs_tight_ias_kmh and limits.vrs_tight_ias_kmh > 0.0 then
            local tight_frac = law_clamp(ias_kmh / limits.vrs_tight_ias_kmh, 0.0, 1.0)
            vrs_cap = limits.vrs_tight_max_descent_mps
                + tight_frac * (limits.vrs_max_descent_mps - limits.vrs_tight_max_descent_mps)
        end
        next_state.w_ref = math.max(next_state.w_ref, -vrs_cap)
        sink_limit = math.min(sink_limit, vrs_cap)
    end
    -- Item 1, the sink wall: in routine flight a measured sink more than
    -- `routine_descent_rate_max_mps - routine_descent_rate_mps` (2 m/s)
    -- past the limit in force is "excess" -- `law_update` then lets the
    -- collective go no lower and adds an upward demand. It catches a sink
    -- the reference did not ask for, e.g. the nose going down for an
    -- acceleration. 0 outside routine flight and for a non-finite `w`.
    local sink_wall_excess = 0.0
    if routine_vertical and law_is_finite(measured.w_mps) then
        sink_wall_excess = math.max(
            0.0, -measured.w_mps - (sink_limit + routine_desc_max - routine_desc))
    end
    -- Item 1, the routine collective floor (`u_c`; -1 is the travel stop
    -- itself, which the anti-windup already owns). Outside routine flight
    -- the floor is the stop.
    local uc_floor = -1.0
    if routine_vertical then
        uc_floor = law_clamp(law_profile_num(profile.routine_collective_min, -0.5), -1.0, 1.0)
    end
    -- M3 section C (the power governor, "replaces the 5 m/s cap"): once
    -- the lift length was capped (feedback only, from LAST frame's own
    -- `dbg_shortfall`/saturated `u_c` -- this frame's own shortfall is
    -- not known yet, section G below), the reference is held within a
    -- lead of measured vertical speed so it tracks what the aircraft
    -- can actually do; the margin keeps the collective asking.
    --
    -- Sortie 12 design batch, item 2: under protection and in a break it
    -- reads the raw last-frame shortfall, as before. In routine flight it
    -- reads `power_limited` -- the collective on its stop, or a shortfall
    -- that has lasted `power_limited_persist_s` -- so an engine spool-up
    -- shortfall is not "out of power".
    local collective_was_capped = state.u_c >= 0.999 or (state.dbg_shortfall or 0.0) > 0.0
    local persist_s = math.max(law_profile_num(profile.power_limited_persist_s, 1.0), 0.0)
    local power_limited = state.u_c >= 0.999
        or ((state.shortfall_s or 0.0) > 0.0 and (state.shortfall_s or 0.0) >= persist_s)
    local collective_was_floored = state.u_c <= -0.999
    -- Item 1: in routine flight "floored" means at the routine collective
    -- floor, so the reference stays within reach of an aircraft held there.
    if uc_floor > -1.0 then
        collective_was_floored = state.u_c <= uc_floor + 0.001
    end
    -- Item 2: the climb the routine reference wants for the height still
    -- to go -- the braking ceiling, signed, plus the ground's rise rate
    -- `w_tf` (sortie 14 design pass, item 1), inside the band.
    -- The balance reads it, not `w_ref`, because the governor holds
    -- `w_ref` near what is achieved. "Still to go" is from the MEASURED
    -- height: under the governor's lead `h_ref` runs ahead of the
    -- aircraft (toy plant: 67 m ahead after a 30 s power-limited climb),
    -- and the balance would release the acceleration that early. In HOLD
    -- (item 6) it is the height above the datum, the frame he flies level in.
    local togo_m = alt_goal_agl - (measured.h_m + tf_offset)
    local w_target = math.sqrt(2.0 * math.max(alt_accel_cap_routine, 1e-6) * math.abs(togo_m))
    if togo_m < 0.0 then
        w_target = -w_target
    end
    if w_tf ~= 0.0 then
        w_target = w_target + w_tf
    end
    w_target = law_clamp(w_target, w_lo, w_hi)
    if (routine_vertical and power_limited) or (not routine_vertical and collective_was_capped) then
        -- Debug 2026-11-30 (sortie 12, issue 6): the governor exists
        -- to stop a CLIMBING reference running ahead of what the power
        -- can deliver. Its bound is floored at 0, so it can lower a
        -- climbing reference to level at most and leaves a level or
        -- descending one alone -- it used to follow a falling aircraft
        -- down (`w_ref` -12 -> -19.5 while sinking 21 m/s), asking for
        -- MORE sink in the middle of an upset.
        next_state.w_ref = math.min(
            next_state.w_ref, math.max(measured.w_mps + profile.w_ref_lead_max_mps, 0.0))
    elseif is_break and not floor_binding and not terrain_binding then
        -- Sortie 14 fix 3b (`debug-2026-12-01-s14.md`, observation 3): in a released break the
        -- collective is held, so a climbing reference cannot be flown either -- the governor's
        -- own reason. Unbounded, `w_ref` wound to +6 m/s while sinking 9 and floor protection
        -- inherited it at the next bind; only an engine-schedule shortfall (left break,
        -- 89.7 % RPM) happened to zero it. Bind frames keep integrating the floor's demand.
        -- Pedal-binding frames in a break are capped too: an ease, not protective.
        -- Placed before `collective_was_floored`, so a
        -- released break has no floored lower bound -- even though the hold can put the
        -- collective on its bottom stop (entered from the routine floor, -0.5 - 0.55 clamps
        -- to -1). That costs nothing: a
        -- reference below a sinking aircraft carries `h_ref` to the goal first and brakes on
        -- its own before the next bind (review-2026-12-01-s14-fixes.md, note 1: toy plant,
        -- bind `a_u_d` 3.3 m/s^2 without the bound, 1.5 with it).
        next_state.w_ref = math.min(
            next_state.w_ref, math.max(measured.w_mps + profile.w_ref_lead_max_mps, 0.0))
    elseif collective_was_floored then
        next_state.w_ref = math.max(next_state.w_ref, measured.w_mps - profile.w_ref_lead_max_mps)
    end
    -- M3 section C ("While the floor binds, h_ref follows measured.
    -- h_m"): without this, an AGL-frame reference integrating a world
    -- climb rate would run ahead of the measured AGL on every upslope
    -- (finding 2's frame trap, the other way round) and add a climb
    -- nobody asked for. When it releases, the shaper continues from the
    -- measured state: no step (the ordinary integration below picks up
    -- from wherever `h_ref` was left).
    --
    -- Low-speed yaw authority amendment, section B -- `pedal_binding`
    -- joins `terrain_binding` here (E6's "altitude hold not winding it
    -- back"): without this, the altitude PD would accumulate the full
    -- climb debt while easing and snap collective back up hard the
    -- instant pedal margin returned. Floor protection (2026-11-28)
    -- adds `floor_binding` the same way. `pedal_capped_
    -- low_speed` joins for the same reason: while it is suppressing a
    -- climb that would otherwise be winding up, `h_ref` must not run
    -- ahead of measured either, so the climb does not snap back the
    -- instant speed is regained.
    --
    -- Debug 2026-11-29 (sortie-3 batch, defect 1, second half): `pedal_
    -- capped_low_speed` must only pull `h_ref` down to measured while a
    -- CLIMB is actually the thing being suppressed (`state.climb_
    -- commanded`) -- the wind-up guard this comment describes. While the
    -- goal is a plain HOLD (no commanded climb in progress), there is no
    -- climb being suppressed, so snapping `h_ref` to a sinking measured
    -- height would erase the hold error every frame and the aircraft
    -- would never ask to climb back -- confirmed as sortie 3's own C1
    -- failure (`h_ref` tracked the sink down from 99 to 23 m, never
    -- recovering). Scoping to `climb_commanded` leaves `h_ref` tracking
    -- the UNCHANGED goal normally, so the ordinary shaper demands a
    -- genuine (now full-authority, per the scaling fix above) recovery.
    --
    -- Sortie 14 design pass, item 1: `h_ref` is an AGL height, so it integrates the AGL part
    -- (`w_ref - w_tf`); the routine early climb no longer snaps it to measured.
    if terrain_binding or floor_binding or pedal_binding
        or (pedal_capped_low_speed and state.climb_commanded)
    then
        next_state.h_ref = measured.h_m
    else
        local w_agl = next_state.w_ref
        if w_tf ~= 0.0 then
            w_agl = next_state.w_ref - w_tf
        end
        next_state.h_ref = h_ref_base + w_agl * dt
    end
    next_state.pedal_binding = pedal_binding
    next_state.w_tf = w_tf
    -- Diagnostic-only (regression test 2026-11-29, defect 1; trace `terrain_routine=`), added so
    -- the routine look-ahead branch's local `terrain_routine_binding` could be observed from
    -- outside `law_update`. Since the sortie 14 design pass that branch is gone and the field
    -- means `w_tf > 0`: the routine early climb is acting. Never read by any `law_*` function.
    next_state.dbg_terrain_routine_binding = w_tf > 0.0
    -- `floor_binding` (NEW, Co-moving) -- unlike `terrain_binding`,
    -- given no falling-edge "return" state: this pass's own scope is
    -- arresting the sink, not easing the climb-out afterward (plan,
    -- "Co-moving fields (revision)").
    next_state.floor_binding = floor_binding
    -- `terrain_return` (NEW, Co-moving) -- set the step the floor stops
    -- binding (a falling edge), cleared once altitude is back in band
    -- (below, after `in_band_altitude` is computed), on a new altitude
    -- goal (`law_apply_goal`), or by any `fc_law = nil`.
    if state.terrain_binding and not terrain_binding then
        next_state.terrain_return = true
    else
        next_state.terrain_return = state.terrain_return
    end
    next_state.terrain_binding = terrain_binding
    -- Diagnostic-only (status line/trace), same posture as `dbg_r_d`.
    next_state.dbg_terrain_w_floor = w_floor
    -- Item 6, FOLLOW -> HOLD: settled within `terrain_follow_release_frac`
    -- of the deadband (3 % of the set AGL) with the vertical speed under
    -- `terrain_follow_settle_mps`, no rise ahead past the deadband, routine
    -- flight on the plain shaper (no protective or pedal binding), no
    -- commanded climb in progress, and not the step it left HOLD. The
    -- datum is the ground beneath now, so nothing steps.
    -- `tf_offset` is stored for `law_apply_goal`, which has no `measured`
    -- and converts a HOLD-frame `h_ref` back to AGL with it.
    next_state.tf_offset = tf_offset
    if tf_hold then
        next_state.tf_mode = "hold"
    else
        next_state.tf_mode = "follow"
        next_state.ground_ref_asl = nil
        if tf_d > 0.0 and state.tf_mode ~= "hold" and routine_vertical and a_ref_is_plain_shaper
            and not state.climb_commanded
            and law_is_finite(measured.h_m) and law_is_finite(measured.asl_m)
            and measured.asl_valid ~= false and law_is_finite(measured.w_mps)
            and math.abs(measured.w_mps) <= law_profile_num(profile.terrain_follow_settle_mps, 1.0)
            and math.abs(measured.h_m - state.alt_goal_m)
                <= law_clamp(law_profile_num(profile.terrain_follow_release_frac, 0.3), 0.0, 1.0) * tf_d
            and not law_terrain_follow_rise_ahead(state, measured, tf_d, profile)
        then
            next_state.tf_mode = "hold"
            next_state.ground_ref_asl = measured.asl_m - measured.h_m
        end
    end
    next_state.dbg_routine_v = routine_vertical
    next_state.dbg_w_target = w_target
    next_state.dbg_power_limited = power_limited
    return f_eff, alt_goal_agl, is_break, break_release, a_ref_h, sink_now, floor_binding, a_ref_final, terrain_binding, pedal_binding, a_ref_is_plain_shaper, collective_was_capped, collective_was_floored, routine_vertical, sink_wall_excess, uc_floor, power_limited, w_target
end

-- `law_speed_shaper(...)` -- BL-B147 split: the speed shaper and its two speed-up triggers
-- `law_update` used to run inline (step 1's speed section, plus the low-speed yaw authority
-- amendment's own "no height to spare: speed up"/"cannot hold altitude" triggers). Writes
-- `next_state.dv_ref`/`v_ref` directly; returns `a_ref_v` (the goal-jerk ramp just below reads
-- it).
--
-- Sortie 12 design batch, item 2: `accel_scale` (`law_power_balance`) limits the ACCELERATING
-- side only -- `a_ref_v` and `dv_ref` together, so the nose and the speed reference agree --
-- and never while either pedal speed-up trigger below fires: that is controllability (rank 1),
-- which the routine balance (rank 3) must not scale.
local function law_speed_shaper(state, next_state, measured, limits, profile, dt, speed_accel_cap, pedal_near_ceiling, a_ref_h, f_eff, sink_now, collective_was_capped, pedal_margin_frac, accel_scale)
    local no_height_speed_up = pedal_near_ceiling and a_ref_h > 0.0
        and measured.h_m <= (f_eff + profile.pedal_no_height_margin_m)
    local pedal_truly_pinned = pedal_margin_frac <= profile.pedal_truly_pinned_margin_frac
    local altitude_cannot_be_held = sink_now > 0.0 and collective_was_capped
        and pedal_truly_pinned
    if no_height_speed_up or altitude_cannot_be_held then
        accel_scale = 1.0
    end
    next_state.dbg_accel_scale = accel_scale
    -- Step 1 (speed, section B, kept; braking-distance ceiling added
    -- 2026-11-25, fifth re-fly, `plans/flight-lift-vector/debug-2026-
    -- 11-25.md`). The critically-damped formula is unchanged -- what's
    -- new is `dv_ref_ceiling` below, which is why raising `omega_speed`
    -- (fourth/fifth re-fly: "way too slow", the shaper itself the
    -- bottleneck, not the pitch/collective channels under it) is now
    -- safe to do: without this ceiling, `a_ref_v` saturating at
    -- `speed_accel_cap` for several seconds lets `dv_ref` wind up past
    -- what the critically-damped feedback (sized for the *unsaturated*
    -- case) can brake back to zero in time, producing exactly the
    -- overshoot/hunting a faster `omega_speed` would otherwise cause
    -- (toy-plant measurement in the debug report: sign changes jump
    -- from 1 to 7 past `omega_speed` ~0.6-0.7 without this ceiling).
    -- `dv_ref` is never allowed to exceed the speed-reference rate that
    -- could still be braked to zero, braking at `speed_accel_cap`, by
    -- the time `err_v` reaches zero -- continuous, no mode switch, so
    -- no discontinuity to chatter across.
    local err_v = state.speed_goal_mps - state.v_ref
    local a_ref_v = profile.omega_speed * profile.omega_speed * err_v
        - 2.0 * profile.law_zeta * profile.omega_speed * state.dv_ref
    a_ref_v = law_clamp(a_ref_v, -speed_accel_cap, speed_accel_cap)
    local dv_ref_ceiling = math.sqrt(2.0 * math.max(speed_accel_cap, 1e-6) * math.abs(err_v))
    local dv_cap = math.min(limits.max_accel_mps2, dv_ref_ceiling)
    local dv_cap_up = dv_cap
    if accel_scale < 1.0 then
        a_ref_v = math.min(a_ref_v, speed_accel_cap * accel_scale)
        dv_cap_up = math.min(dv_cap, limits.max_accel_mps2 * accel_scale)
    end
    next_state.dv_ref = law_clamp(state.dv_ref + a_ref_v * dt, -dv_cap, dv_cap_up)
    next_state.v_ref = state.v_ref + next_state.dv_ref * dt

    -- Low-speed yaw authority amendment, section C (E7) -- "no height
    -- to spare: speed up." The same trigger family section B uses, just
    -- past the point easing is allowed (`measured.h_m` at or below
    -- `F_eff + pedal_no_height_margin_m`) -- one state machine, not two
    -- independently-triggered ones. `desired.ias_kmh`/`speed_goal_mps`
    -- are never touched -- only this step's own `v_ref` is pushed
    -- toward `pedal_recovery_speed_kmh`, bounded above by whatever was
    -- actually commanded (`math.min(state.speed_goal_mps, ...)`, so a
    -- "speed 0" hover command is never pushed FASTER than a genuinely
    -- higher commanded goal would already be); the terrain floor/look-
    -- ahead above stay in force unconditionally throughout (U17's own
    -- "needs its own look at obstacles and height", now answered by
    -- reusing M3's). Once the trigger clears, the ordinary shaper above
    -- pulls `v_ref` back down through its own S-curve -- no extra code
    -- to resume.
    --
    -- Debug 2026-11-29 (plan-aligner, "Whole-plan check -- 2026-11-29",
    -- finding 2, then overridden by the user's own answer, `explore-
    -- notes.md` "Pedal capped: speed first, then climb", verbatim:
    -- *"in state where pedal is capped and therefore acceleration is
    -- needed, there can be no significant climb before sufficient
    -- (50-60 km/h) forward speed is achieved. Commanding a climb
    -- would add collective when right pedal is already capped
    -- leading into uncontrollable left yaw and loss of control."*):
    -- NOT gated behind `terrain_binding`/`floor_binding` -- the
    -- opposite of the finding's own suggestion. Controllability ranks
    -- ABOVE the protective need here (root `CLAUDE.md`'s own order,
    -- "aircraft limits and controllability first, then the
    -- protective need"), so the speed-up must run even while ground/
    -- floor safety is asking for climb.
    --
    -- **Restored 2026-11-29 (fix round, user direction, "(a)": keep
    -- the 2026-11-28 order)**: the debug pass had widened this
    -- trigger to fire on `pedal_capped_low_speed` alone (near-ceiling
    -- AND low-speed, no height condition), dropping the original
    -- height-margin half entirely. The user's answer restores it:
    -- ease collective first (a slight sink, section B, unchanged --
    -- it already requires height to be available); speed up only
    -- when there is NO height to spare. So this trigger is once again
    -- exactly the height-margin condition alone, not `pedal_capped_
    -- low_speed` -- what keeps the climb itself suppressed while
    -- capped and slow (graded by `pedal_margin_frac`, below) no
    -- longer depends on this trigger at all.
    if no_height_speed_up then
        local recovery_mps = math.min(state.speed_goal_mps, profile.pedal_recovery_speed_kmh / 3.6)
        next_state.v_ref = math.max(next_state.v_ref, recovery_mps)
    end
    -- Debug 2026-11-29 (sortie-3 batch, item 2, user: "as recommended"):
    -- a SECOND, independent speed-up trigger, additive with the height-
    -- margin one above -- fires at ANY height, not only with no height
    -- to spare. "Cannot hold altitude" is read concretely: the aircraft
    -- is actually sinking (`sink_now > 0.0`, the same established-sink
    -- signal `floor_binding` already uses), the collective is already
    -- fully committed (`collective_was_capped`, this frame's own power-
    -- governor flag, computed above section C's vertical block), and
    -- the right pedal has genuinely reached its physical stop (`pedal_
    -- margin_frac` inside `pedal_truly_pinned_margin_frac`, tighter than
    -- the climb limit's own 0.1 band -- this is the last-resort case,
    -- not the graded taper). All three together is "full collective
    -- authority is already being asked for, cannot be increased
    -- further (pedal), and altitude is still being lost" -- translation
    -- lift from forward speed is the only remaining lever, so `v_ref`
    -- gets the same recovery-speed floor the height-margin trigger uses
    -- (never past the commanded speed), regardless of height.
    -- (`pedal_truly_pinned`/`altitude_cannot_be_held` are computed at the
    -- top of this function: the power balance needs them first.)
    if altitude_cannot_be_held then
        local recovery_mps = math.min(state.speed_goal_mps, profile.pedal_recovery_speed_kmh / 3.6)
        next_state.v_ref = math.max(next_state.v_ref, recovery_mps)
    end
    return a_ref_v
end

-- Testing aid, sortie 12 design batch U40(b): the collective-step
-- calibration. Not normal-flight behaviour -- it runs only when the take
-- seeded `cal_phase` (`COLLECTIVE_STEP_CAL_ARMED`, a flag file consumed at
-- load). Once he has held the altitude and speed goals for `CAL_SETTLE_S`
-- at or above `CAL_MIN_START_AGL_M`, the collective steps +`CAL_STEP` from
-- the trim it settled at, back, -`CAL_STEP`, back, `CAL_HOLD_S` each, with
-- the vertical loop frozen and speed/heading/pitch/pedal flying as usual:
-- the trace then shows the stick and pedal trim the aircraft needs per
-- unit collective, both directions (card block M1/U40). Once stepping it
-- ends for good on any protective binding, a break, leaving routine
-- flight, below `CAL_ABORT_AGL_M`, or a sink past `CAL_ABORT_SINK_MPS`;
-- while settling those only restart the settle clock. Literals, not
-- profile values: nothing in normal flight reads them.
local CAL_STEP = 0.3
local CAL_HOLD_S = 12.0
local CAL_SETTLE_S = 10.0
local CAL_MIN_START_AGL_M = 300.0
local CAL_ABORT_AGL_M = 200.0
local CAL_ABORT_SINK_MPS = 10.0
local CAL_RATE_PER_S = 1.0
local CAL_SEQUENCE = { "up", "trim", "down", "trim2" }

-- Advances the calibration's own phase on `next_state` and returns the
-- collective it wants this step, or nil (settling, finished, aborted).
local function law_collective_step_cal(state, next_state, measured, dt, abort)
    if state.cal_phase == "done" then
        return nil
    end
    if abort or not law_is_finite(measured.h_m) or measured.h_m < CAL_ABORT_AGL_M
        or not law_is_finite(measured.w_mps) or -measured.w_mps > CAL_ABORT_SINK_MPS
    then
        -- While still settling this only restarts the settle clock.
        if state.cal_phase == "settle" then
            next_state.cal_t = 0.0
        else
            next_state.cal_phase = "done"
        end
        return nil
    end
    if state.cal_phase == "settle" then
        if state.in_band_altitude and state.in_band_speed and measured.h_m >= CAL_MIN_START_AGL_M then
            next_state.cal_t = (state.cal_t or 0.0) + dt
        else
            next_state.cal_t = 0.0
        end
        if next_state.cal_t >= CAL_SETTLE_S then
            next_state.cal_phase = CAL_SEQUENCE[1]
            next_state.cal_t = 0.0
            next_state.cal_trim = state.u_c
        end
        return nil
    end
    next_state.cal_t = (state.cal_t or 0.0) + dt
    if next_state.cal_t >= CAL_HOLD_S then
        local next_phase = "done"
        for i, phase in ipairs(CAL_SEQUENCE) do
            if phase == state.cal_phase and CAL_SEQUENCE[i + 1] ~= nil then
                next_phase = CAL_SEQUENCE[i + 1]
            end
        end
        next_state.cal_phase = next_phase
        next_state.cal_t = 0.0
        if next_phase == "done" then
            return nil
        end
    end
    local trim = state.cal_trim or state.u_c
    if next_state.cal_phase == "up" then
        return law_clamp(trim + CAL_STEP, -1.0, 1.0)
    elseif next_state.cal_phase == "down" then
        return law_clamp(trim - CAL_STEP, -1.0, 1.0)
    end
    return trim
end

local function law_update(state, dt, measured, limits, profile)
    local next_state = {}
    for k, v in pairs(state) do next_state[k] = v end

    -- LV-3 amendment, section A: the hover/forward blend, derived once
    -- per step and read by every regime-aware term below. `measured.
    -- lambda` is nil only before the estimator primes; `1.0` (pure
    -- forward) is the same "unknown -> safe default" posture `law_
    -- lambda` itself uses for a non-finite ground speed.
    local lambda = measured.lambda or 1.0
    -- LV-3 amendment, section B (U12): the blended measured speed --
    -- replaces `measured.ias_mps` in the speed-error term and `in_
    -- band_speed` below.
    local v_m = lambda * measured.ias_mps + (1.0 - lambda) * (measured.v_g_f or measured.ias_mps)

    -- Section B: the gain schedule G(V) -- "about 0.3 at hover, 1.0
    -- from 150 km/h" (first cut). Scales every shaper's own accel cap
    -- so a slow command (or a sag) is flown gently -- with no
    -- commanded-speed floor any more (U1/U8), this schedule is the
    -- only thing that makes LV-1 gentle below 50 km/h.
    local ias_kmh = measured.ias_mps * 3.6
    local schedule_g = profile.schedule_gain_min
    -- Security ride-along (BL-B147, `security-batch-2026-11-30-flp.md`): `law_clamp` passes NaN
    -- through, so a non-finite `ias_kmh` (upstream telemetry, never this schedule's own doing)
    -- used to reach `schedule_g` -- and from it `alt_accel_cap`/`alt_accel_cap_routine` -- as NaN,
    -- which `floor_binding`/`terrain_binding`'s own trigger math would then skip (any comparison
    -- against NaN is false), silently dropping the vertical-accel cap for that frame. Non-finite
    -- stays at `schedule_gain_min`, the gentlest schedule this law already has -- the same
    -- "unknown -> safe default" posture every other non-finite-at-the-boundary guard in this
    -- function uses, never a plausible default.
    if law_is_finite(ias_kmh) and profile.schedule_full_speed_kmh > 0.0 then
        local frac = law_clamp(ias_kmh / profile.schedule_full_speed_kmh, 0.0, 1.0)
        schedule_g = profile.schedule_gain_min + (1.0 - profile.schedule_gain_min) * frac
    end
    local heading_accel_cap = profile.heading_accel_cap_deg_s2 * schedule_g
    local alt_accel_cap = profile.alt_accel_cap_mps2 * schedule_g
    local speed_accel_cap = profile.speed_accel_cap_mps2 * schedule_g

    -- "Fly it like the pilot" (2026-11-30), section D, U31 -- the
    -- ROUTINE shaper's own brisker cap at speed, decoupled from `alt_
    -- accel_cap` above (plan-check resolution, 2026-11-30: `alt_accel_
    -- cap` is read by `floor_binding`/`terrain_binding`'s own trigger
    -- formulas too, and a routine-comfort schedule must never move a
    -- protective trigger's own threshold -- those two keep reading the
    -- unscheduled `alt_accel_cap` above, unchanged). Blends linearly
    -- from `alt_accel_cap` (schedule_g already 1.0 by `schedule_full_
    -- speed_kmh`, 150) to `alt_accel_cap_fast_mps2` at `alt_accel_cap_
    -- fast_kmh` (200) -- continuous with `alt_accel_cap` below 150 and
    -- bit-identical to it everywhere once `alt_accel_cap_fast_mps2 ==
    -- alt_accel_cap_mps2` (`test_cap_at_speed_bit_identical_when_off`).
    -- Used ONLY by the routine shaper's own clamp (`a_ref_h`) and the
    -- braking-distance ceiling (`w_ref_ceiling`, both already scoped to
    -- `a_ref_is_plain_shaper`) -- never by `floor_binding`/`terrain_
    -- binding`'s trigger math.
    local alt_accel_cap_routine = alt_accel_cap
    -- Security ride-along (BL-B147), same boundary as `schedule_g` above: a non-finite `ias_kmh`
    -- stays at the unwidened `alt_accel_cap` -- the routine cap's own safe default -- rather than
    -- `fast_frac` resolving from a NaN numerator.
    if law_is_finite(ias_kmh) and profile.alt_accel_cap_fast_kmh > profile.schedule_full_speed_kmh then
        local fast_frac = law_clamp(
            (ias_kmh - profile.schedule_full_speed_kmh)
                / (profile.alt_accel_cap_fast_kmh - profile.schedule_full_speed_kmh),
            0.0, 1.0)
        alt_accel_cap_routine = alt_accel_cap
            + fast_frac * (profile.alt_accel_cap_fast_mps2 - profile.alt_accel_cap_mps2)
    end

    local pedal_ceiling_positive, pedal_ceiling_negative, pedal_margin_frac, pedal_near_ceiling,
        pedal_low_speed_regime, pedal_capped_low_speed = law_pedal_margin(
            state, measured, profile, ias_kmh)

    local r_d, break_rate_ceiling = law_heading_shaper(
        state, next_state, measured, limits, profile, dt, lambda, heading_accel_cap,
        pedal_margin_frac)

    -- LV-3 amendment, section D: the unexplained yaw -- the all-speed
    -- yaw damper's own input, and the hover yaw-rate loop's own
    -- reference. `psi_dot_exp` is the rate the bank implies in forward
    -- flight (lambda-weighted) blended with the commanded rate `r_d`
    -- near hover -- the yaw damper has no heading reference of its own
    -- and no rate goal, so it reads zero in any coordinated turn
    -- (finding 2's own reason for "never a heading loop in forward
    -- flight" still holds).
    local v_t_for_yaw = math.max(measured.v_t_mps or 0.0, profile.yaw_damp_v_floor_mps)
    local psi_dot_exp = lambda * law_turn_rate_at_bank(measured.bank_deg, v_t_for_yaw)
        + (1.0 - lambda) * r_d
    local psi_dot = measured.psi_dot_deg_s or measured.r_deg_s or 0.0
    local yaw_e = psi_dot - psi_dot_exp
    next_state.yaw_damp_pedal = law_clamp(
        -profile.k_yaw_damp * yaw_e, -profile.yaw_damp_max, profile.yaw_damp_max)

    local f_eff, alt_goal_agl, is_break, break_release, a_ref_h, sink_now, floor_binding,
        a_ref_final, terrain_binding, pedal_binding, a_ref_is_plain_shaper, collective_was_capped,
        collective_was_floored, routine_vertical, sink_wall_excess, uc_floor, power_limited,
        w_target = law_altitude_shaper(
            state, next_state, measured, limits, profile, dt, ias_kmh, alt_accel_cap,
            alt_accel_cap_routine, pedal_near_ceiling, pedal_capped_low_speed, pedal_margin_frac,
            pedal_low_speed_regime)

    -- Testing aid U40(b): the collective-step calibration, only when the
    -- take armed it. While it steps, the vertical references follow the
    -- aircraft (nothing winds up; it hands back from where it is).
    local cal_u_c = nil
    if state.cal_phase ~= nil then
        cal_u_c = law_collective_step_cal(state, next_state, measured, dt, not routine_vertical)
        if cal_u_c ~= nil then
            next_state.h_ref = measured.h_m + next_state.tf_offset
            next_state.w_ref = measured.w_mps
        end
    end

    -- Sortie 12 design batch, item 2: routine flight shares the power
    -- between the climb and the acceleration (`law_power_balance`);
    -- under protection and in a break speed yields instead (below).
    -- Sortie 14 fix 2 (U46): the share eases in over the collective's
    -- last travel, from `routine_power_soft_collective` to the stop;
    -- `power_limited` stays a flag for the governor and the feed-forward
    -- gate. The soft start is held to 0.5 and above ("sane range
    -- 0.5-0.95", the note) so a bad profile value cannot throttle every
    -- acceleration; 0.999 and above is the relay.
    local power_frac = power_limited and 1.0 or 0.0
    if not power_limited then
        local soft = law_profile_num(profile.routine_power_soft_collective, 1.0)
        if soft < 0.999 then
            soft = math.max(soft, 0.5)
            power_frac = law_clamp((state.u_c - soft) / (0.999 - soft), 0.0, 1.0)
        end
    end
    local accel_scale = law_power_balance(
        power_frac, routine_vertical, w_target, measured.w_mps, profile)
    local a_ref_v = law_speed_shaper(
        state, next_state, measured, limits, profile, dt, speed_accel_cap, pedal_near_ceiling,
        a_ref_h, f_eff, sink_now, collective_was_capped, pedal_margin_frac, accel_scale)
    accel_scale = next_state.dbg_accel_scale

    -- LV-3 amendment, section G: low-speed gentleness -- "it's not the
    -- pitch/bank angles themselves but how fast they change" (user).
    -- Only the shapers' own GOAL-DRIVEN accelerations are slewed; the
    -- feedback below (`k_speed_error`/`k_vs_error`/`k_alt_error`) is
    -- added after the slew, untouched.
    --
    -- Debug 2026-11-30 (sortie 11): `a_f_goal_s`'s own `lambda >= 1.0`
    -- bypass (`a_f_goal_s = a_ref_v`, this ramp skipped entirely) used
    -- to apply above `lambda_forward_kmh` (80 km/h) -- i.e. for every
    -- ordinary cruise speed command, not only near-hover ones. `a_ref_
    -- v` is itself a pure, unintegrated function of the current speed
    -- error, so a stepped speed command makes it jump to its own cap
    -- in ONE frame -- and with the ramp bypassed, that step reached
    -- `theta_d`'s own feed-forward (`a_f_d`) with no rate limit at all
    -- above 80 km/h, producing a 10-16 degree single-frame pitch step
    -- the trace confirms (`theta_d` -0.22 -> -9.07 in one sample at the
    -- 150->250 km/h accel). `goal_jerk` at `lambda = 1.0` is already
    -- `goal_jerk_edge_mps3` (5.0 m/s^3, the plan's own existing cruise-
    -- briskness cap, not a new tunable) -- removing the bypass simply
    -- lets the SAME already-sized ramp apply at every speed, continuous
    -- with the hover-regime behaviour it already had (no `if`/special
    -- case needed at all). Scoped to `a_f_goal_s` only -- `a_u_goal_s`
    -- below keeps its own `lambda >= 1.0` bypass; see its own comment
    -- for why widening it too is a separate, unproven change.
    local goal_jerk = profile.goal_jerk_hover_mps3
        + lambda * (profile.goal_jerk_edge_mps3 - profile.goal_jerk_hover_mps3)
    -- Sortie 12 design batch, item 3 (U36): toward LESS acceleration (the
    -- nose coming up) the ramp uses `goal_jerk_nose_up_mps3`, blended to
    -- the hover jerk by lambda the same way; toward more it keeps
    -- `goal_jerk`, so 150 -> 250 is unchanged. No protective path goes
    -- through this ramp (a protective pitch-back is `theta_speed_give`
    -- and the `v_ref` yield).
    local goal_jerk_nose_up = profile.goal_jerk_hover_mps3
        + lambda * (law_profile_num(profile.goal_jerk_nose_up_mps3, profile.goal_jerk_edge_mps3)
            - profile.goal_jerk_hover_mps3)
    -- The goal is `dv_ref`, the speed reference's own acceleration (plan
    -- section C, `a_f,d = dV_ref + ...`), not `a_ref_v`, its rate of
    -- change: on `a_ref_v` the nose ran opposite to a still-decelerating
    -- reference for 6 s of 250 -> 150 (review 2026-12-01, finding 3).
    local prev_a_f_goal_s = state.a_f_goal_s or 0.0
    local a_f_goal_s = prev_a_f_goal_s
        + law_clamp(next_state.dv_ref - prev_a_f_goal_s, -goal_jerk_nose_up * dt, goal_jerk * dt)
    next_state.a_f_goal_s = a_f_goal_s
    -- U27 (floor protection -- needed means needed, settled 2026-11-28,
    -- against the plan's own recommendation): "any situation" includes
    -- near hover, exactly where this ramp would otherwise blunt a
    -- protective demand -- so every protective demand (`floor_
    -- binding`, `terrain_binding`, and the pedal-ceiling ease's own
    -- arrest, `pedal_binding`) bypasses the ramp outright and tracks
    -- `a_ref_final` immediately; a routine goal change keeps the ramp.
    -- `a_ref_final` already equals `a_ref_h` whenever none of the
    -- three is binding, so this is bit-identical to the old `a_ref_h`
    -- read in every unbound frame, including every `lambda >= 1.0`
    -- one.
    --
    -- Debug 2026-11-30 (sortie 11): the `lambda >= 1.0` bypass is kept
    -- here, UNLIKE `a_f_goal_s` above -- the sortie's own evidence
    -- (`theta_d` stepping on a SPEED command) implicates the forward
    -- channel specifically; widening this vertical-channel bypass too
    -- changes the ordinary climb/descent collective response at every
    -- commanded altitude step (confirmed by running the existing suite:
    -- `TestEngineRpmGatedCollectiveSchedule`'s own spooled-down-vs-
    -- spooled-up comparison collapsed to equal rates, both now bounded
    -- by the SAME jerk ramp instead of each by its own engine-RPM cap)
    -- -- a wider change than this pass's own evidence supports. Left
    -- for a follow-up pass if the vertical channel needs the same
    -- gentling, sized against its own evidence.
    local a_u_goal_s
    if lambda >= 1.0 or terrain_binding or floor_binding or pedal_binding then
        a_u_goal_s = a_ref_final
    else
        local prev_a_u_goal_s = state.a_u_goal_s or 0.0
        a_u_goal_s = prev_a_u_goal_s
            + law_clamp(a_ref_final - prev_a_u_goal_s, -goal_jerk * dt, goal_jerk * dt)
    end
    next_state.a_u_goal_s = a_u_goal_s

    -- Section C: desired acceleration, in the heading frame. The speed
    -- term reads the blended measured speed `v_m` (B), never bare IAS,
    -- so "speed 0" means stopped over the ground near hover too.
    -- Sortie 12 design batch, item 6: in HOLD the position feedback reads
    -- the height above the frozen ground datum (`tf_offset`, 0 in FOLLOW);
    -- this is the one place it replaces the radar AGL.
    local a_u_d_ordinary = a_u_goal_s + profile.k_vs_error * (next_state.w_ref - measured.w_mps)
        + profile.k_alt_error * (next_state.h_ref - (measured.h_m + next_state.tf_offset))
    -- LV-2 rework (2026-11-28), section D.2 -- `a_u_d` is blended
    -- toward 0 (no climb/descent demand) as `break_release` falls from
    -- 1 to 0, so the aircraft is actually allowed to sink during a
    -- break rather than fight to hold a sinking reference (the
    -- sortie's root cause). `terrain_binding` (M3) overrides the
    -- release outright -- ground/terrain safety never yields to the
    -- attitude manoeuvre (E8's "envelope first"); floor protection
    -- (2026-11-28) joins it the same way (`or floor_binding` is the
    -- only edit to this line); outside a break this is a no-op
    -- (`a_u_d == a_u_d_ordinary`, unchanged).
    local a_u_d
    if terrain_binding or floor_binding then
        a_u_d = a_u_d_ordinary
    elseif is_break then
        a_u_d = (1.0 - break_release) * a_u_d_ordinary
    else
        a_u_d = a_u_d_ordinary
    end
    -- Sortie 12 design batch, item 1, the sink wall: 2 m/s of sink past
    -- the routine ceiling asks for `k_sink_ceiling` x 2 m/s^2 up, at most
    -- `SINK_WALL_MAX_G`. Zero outside routine flight. Added before the
    -- bound below, so the total stays inside it.
    next_state.dbg_sink_wall = 0.0
    if sink_wall_excess > 0.0 then
        next_state.dbg_sink_wall = math.min(
            law_profile_num(profile.k_sink_ceiling, 1.0) * sink_wall_excess,
            SINK_WALL_MAX_G * GRAVITY_MPS2)
        a_u_d = a_u_d + next_state.dbg_sink_wall
    end
    -- Debug 2026-11-30 (sortie 12, Cause B; "sane values, always"):
    -- the vertical demand itself is bounded, whatever produced it.
    -- Downward at `a_u_d_down_max_g` (0.3 g, the diagnosis's first
    -- cut): no branch -- routine or protective -- ever NEEDS a large
    -- negative vertical acceleration, and -6.5 m/s^2 is what dumped
    -- the collective and pushed the nose over. Upward at `a_u_d_up_
    -- max_g` (1 g, i.e. 2 g of lift; above every value flown in
    -- sorties 11-12, max 7.3 m/s^2), so protective demands keep
    -- `protective_accel_cap_mps2` plus their feedback terms.
    a_u_d = law_clamp(
        a_u_d, -profile.a_u_d_down_max_g * GRAVITY_MPS2, profile.a_u_d_up_max_g * GRAVITY_MPS2)
    local a_f_d = a_f_goal_s + profile.k_speed_error * (next_state.v_ref - v_m)
    -- LV-3 amendment, section B: the drift hold -- lateral cyclic
    -- against sideways ground speed near hover (crosswind countering,
    -- U15's own note: "bank needed to counter crosswind drift... is not
    -- ended or limited by this"), blended against the ordinary
    -- centripetal term `a_r,turn` the same way every other channel is.
    local a_r_turn = measured.v_t_mps * math.rad(r_d)
    local v_g_r = measured.v_g_r or 0.0
    local a_r_d = lambda * a_r_turn + (1.0 - lambda) * (-profile.k_drift_hold * v_g_r)

    -- Debug-2026-11-24 (`plans/flight-lift-vector/debug-2026-11-24.md`):
    -- `r_d`/`a_f_d`/`a_r_d`/`a_u_d` are locals, never persisted, so a
    -- flight trace could not see them -- the gap this pass's own task
    -- named ("the trace carries no law internals"). `dbg_*` fields
    -- below are diagnostic-only, same posture as `fc_debug_estimator_
    -- sample_count` above: never read by any `law_*`/`est_*` function,
    -- never sent on any wire, only for `format_trace_line`.
    next_state.dbg_r_d = r_d
    next_state.dbg_a_f_d = a_f_d
    next_state.dbg_a_r_d = a_r_d
    next_state.dbg_a_u_d = a_u_d

    -- The estimator's own measured acceleration (section A) -- never
    -- `LoGetAccelerationUnits`, never an IAS/VS derivative any more
    -- (the old `a_x_f`/`a_z_f`/`TAU_ACCEL_FILTER_S` channel, replaced).
    local a_f = measured.a_f or 0.0
    local a_r = measured.a_r or 0.0
    local a_u = measured.a_u or 0.0

    -- Section E / G: the lift length the desired acceleration needs,
    -- and the collective-rate step. Computed before the pitch/bank
    -- steps below so they can read how much of it collective could not
    -- actually deliver this frame (the "speed/turn gives" chain, G).
    -- Decision 30 -- the rotor-RPM floor and the retreating-blade-
    -- stall margin widen the existing "collective is limited" flag,
    -- reactively -- no RPM-vs-collective or stall-vs-collective model,
    -- a feedback cap only.
    local n_d = law_lift_length_g(a_f_d, a_r_d, a_u_d)
    local e_u = a_u_d - a_u
    local c_dot_nominal = profile.k_collective * e_u
    local collective_saturated = state.u_c >= 0.999 or state.u_c <= -0.999
    local blade_stall_limited = ias_kmh
        >= (limits.retreating_blade_stall_ias_kmh - profile.retreating_blade_stall_margin_kmh)
    -- The feed-forward (`u_c_ff`, recomputed fresh from the desired
    -- state every frame, section E) is not itself an integrator, so
    -- the guards below cap the *combined* candidate rate -- feed-
    -- forward's own frame-to-frame change plus the integrator's own
    -- nominal step -- never only the integrator's slice of it. Capping
    -- the integrator alone would let a sudden `n_d` jump (e.g. a big
    -- climb goal) walk straight through the RPM-floor/blade-stall/
    -- pedal-limit guards via the feed-forward term instead.
    local u_c_ff = profile.k_lift_ff * (n_d - 1.0)
    -- LV-2 rework (2026-11-28), section D.3 -- the explicit collective
    -- drop below level-flight trim ("collective visibly goes down
    -- ~20-30%", BE1), in command-domain units, not solved from a
    -- trajectory. `break_drop` fades to 0 the same way `a_u_d` fades
    -- back to the ordinary value (D.2) -- one release fraction, not
    -- two independently-tuned ones -- and is suppressed outright by
    -- `terrain_binding`, same as D.2. Speed-scaled (D.3): at/below
    -- `break_drop_speed_low_kmh` the drop is floored at `break_drop_
    -- speed_scale_min` of its full value; at/above `break_drop_speed_
    -- high_kmh` it is the full drop.
    local break_drop = 0.0
    if is_break and state.break_entry_ias_kmh ~= nil then
        local speed_span = profile.break_drop_speed_high_kmh - profile.break_drop_speed_low_kmh
        local speed_scale = 1.0
        if speed_span > 0.0 then
            speed_scale = law_clamp(
                (state.break_entry_ias_kmh - profile.break_drop_speed_low_kmh) / speed_span,
                profile.break_drop_speed_scale_min, 1.0)
        end
        break_drop = profile.break_collective_drop_frac * speed_scale
    end
    -- "Fly it like the pilot" (2026-11-30), section A -- SUPERSEDES the
    -- continuous `u_c_ff = u_c_ff - break_release*break_drop` subtraction
    -- this replaced (LV-2 rework's own D.3): that mechanism re-derived
    -- the drop from `break_release` every frame, so it tracked every
    -- swing in the height margin and the bank-driven lift feed-forward
    -- through the whole turn -- the sortie-6 ringing's own mechanism
    -- (finding 1). This amendment instead SETS the collective once at
    -- roll-in and HOLDS it (one-way) until roll-out -- "I lower it,
    -- leave it and then bring back when levelling off" (the user,
    -- verbatim).
    --
    -- `s_turn`: how far into the break's own roll-in/roll-out the
    -- shaper's reference rate (`next_state.r_ref`, already computed
    -- above) has progressed, against the break's own rate ceiling
    -- (`break_rate_ceiling`, captured in the heading step above) --
    -- ramps in over the roll-in, winds down as the heading goal nears,
    -- and never reads measured bank or heading error, so the sortie-6
    -- swing in `r_d`/`phi_d` cannot reach the collective.
    local s_turn = 0.0
    if is_break and break_rate_ceiling ~= nil and break_rate_ceiling > 0.0 then
        s_turn = law_clamp(math.abs(next_state.r_ref) / break_rate_ceiling, 0.0, 1.0)
    end
    next_state.dbg_s_turn = s_turn
    -- The largest `s_turn` seen so far this break -- `law_apply_goal`
    -- resets this to 0 whenever `break_entry_u_c` is set fresh or
    -- carried forward (Co-moving Fields); every `law_update` frame in a
    -- break only ever grows it.
    local break_s_turn_peak = state.break_s_turn_peak or 0.0
    if is_break and s_turn > break_s_turn_peak then
        break_s_turn_peak = s_turn
    end
    next_state.break_s_turn_peak = break_s_turn_peak
    -- `u_c_hold`: the collective the break SETS, from the entry value
    -- snapshotted at roll-in, shaped by `s_turn` (not `break_release`)
    -- so it ramps in with the roll-in and comes back out with the
    -- roll-out, never with the mid-turn bank/height swings.
    --
    -- BL-B150 Stage 1: `u_c_want` is where the law has the lever going --
    -- the lever plus the raise it still owes (`law_lever_follow`). Everything
    -- below that asks for a lever POSITION measures from it, so a lagged
    -- raise is neither asked for twice nor taken for a shortage.
    local u_c_want = state.u_c + (state.u_c_lag or 0.0)
    local u_c_hold = u_c_want
    if is_break and state.break_entry_u_c ~= nil then
        u_c_hold = law_clamp(state.break_entry_u_c - break_drop * s_turn, -1.0, 1.0)
    end
    -- `w_hold`: the break-release fraction (A, now including `s_h`),
    -- zeroed whenever a protective demand (rank 2) or the pedal-ceiling
    -- ease is active -- the attitude manoeuvre never outranks ground/
    -- floor safety or controllability ("Sane values, always").
    local w_hold = 0.0
    if is_break and not terrain_binding and not floor_binding and not pedal_binding then
        w_hold = break_release
    end
    next_state.dbg_break_hold_w = w_hold
    next_state.dbg_u_c_hold = u_c_hold
    -- Kept (not removed) across this amendment: the speed-scaled drop
    -- fraction itself, now ZERO whenever `w_hold` is (terrain/floor/
    -- pedal-binding closes the hold outright, same posture the old
    -- `applied_break_drop` field had under `terrain_binding` alone --
    -- widened here to the same three flags `w_hold` itself reads) --
    -- "the drop actually in effect", not the raw unscoped schedule.
    if w_hold > 0.0 then
        next_state.dbg_break_drop = break_drop
    else
        next_state.dbg_break_drop = 0.0
    end
    -- Sortie 2026-11-20, user, verbatim: "Slowing down is always pitch
    -- back and also less collective" -- a rule for the speed channel
    -- generally, not only while the lift length is capped (section G).
    -- Debug-2026-11-27 (`plans/flight-lift-vector/debug-2026-11-27.md`):
    -- this used to bias `c_dot_nominal`, a RATE, so it integrated into
    -- `state.u_c_i` for as long as a deceleration was commanded --
    -- several seconds -- and outweighed the vertical loop's own `e_u`
    -- term, which only grows once altitude has already sagged (a
    -- commanded decel was losing ~100 m). It is now a bounded, value-
    -- level feed-forward nudge recomputed fresh every frame from the
    -- *current* deceleration demand (capped, so a feedback spike in
    -- `a_f_d` cannot push it past its own bound) rather than integrated,
    -- added alongside `u_c_ff` the same way `u_c_ff` itself already is:
    -- the vertical loop's `e_u` integrator (`u_c_i`) still fully holds
    -- altitude by adding on top of this nudge, exactly the way it
    -- already overrides `u_c_ff`.
    -- LV-3 amendment, U14: below the minimum-power speed, slowing
    -- further needs MORE power, not less, so this nudge fades with
    -- lambda (full at/above `lambda_forward_kmh`, gone at/below `lambda_
    -- hover_kmh`) -- the vertical loop's `e_u` integrator is what
    -- supplies the growing collective need near hover instead.
    local u_c_speed_give_ff = 0.0
    if a_f_d < 0.0 then
        local capped_decel = math.min(math.abs(a_f_d), profile.collective_speed_give_max_a_f_d_mps2)
        u_c_speed_give_ff = -profile.k_collective_speed_give * capped_decel * lambda
    end
    local u_c_ff_total = u_c_ff + u_c_speed_give_ff

    -- "Fly it like the pilot" (2026-11-30), section D -- the vertical
    -- kick-then-settle feed-forward. The follower (`u_c_vff`) always
    -- tracks `vff_target` at up to `collective_ff_rate_max_per_s`,
    -- whatever the gate below says; only its CHANGE this frame is added
    -- to the candidate, and only while the routine shaper flies
    -- (`a_ref_is_plain_shaper`, already computed above), not a break
    -- (the held collective is the break's own feed-forward), and not
    -- while the collective was capped/floored last frame (the power
    -- governor's own province) -- every gate change is bumpless because
    -- the change lands in `u_c_i` below, never a step.
    --
    -- Sortie 14 design pass, item 2 (a): across a protective closure (floor, terrain or pedal
    -- binding) the follower is RE-BASED -- set to its target, nothing added -- on the closed
    -- step and on the first step after. Tracking-but-dropping there kept a bind's rise out of
    -- the collective and then added the release's fall, so every bind and release lowered the
    -- lever a little (toy plant: stuck at 47 m holding "altitude 50"). Power-limited, floored
    -- and break closures keep tracking as before; re-basing on every closure was prototyped and
    -- failed `test_power_limited_climb_shares_the_power`.
    local vff_target = law_vff_target(next_state.w_ref, a_u_goal_s, lambda, profile)
    local prev_u_c_vff = state.u_c_vff or 0.0
    local vff_rebase = not a_ref_is_plain_shaper
    local vff_rebased = vff_rebase or state.vff_rebase == true
    local u_c_vff = vff_target
    if not vff_rebased then
        local vff_rate_cap = profile.collective_ff_rate_max_per_s * dt
        u_c_vff = prev_u_c_vff + law_clamp(vff_target - prev_u_c_vff, -vff_rate_cap, vff_rate_cap)
    end
    next_state.u_c_vff = u_c_vff
    next_state.vff_rebase = vff_rebase
    -- Item 2: in routine flight the gate reads `power_limited`, the same
    -- "out of power" the routine governor reads (the gate is closed
    -- outside the plain shaper anyway).
    local vff_gate = a_ref_is_plain_shaper and not is_break
        and not power_limited and not collective_was_floored
    local delta_u_c_vff = 0.0
    if vff_gate and not vff_rebased then
        delta_u_c_vff = u_c_vff - prev_u_c_vff
    end
    next_state.dbg_vff_target = vff_target
    next_state.dbg_u_c_vff = u_c_vff
    next_state.dbg_vff_gate = vff_gate

    -- "Fly it like the pilot" (2026-11-30), section A -- the collective
    -- candidate blends the break's own set-and-hold value against the
    -- ordinary (height-tracking) one by `w_hold`. At `w_hold = 0` (every
    -- non-break frame, and every protective/pedal-binding frame during
    -- a break) this is bit-identical to the ordinary candidate alone --
    -- neither the integrator nor the lift feed-forward contributes at
    -- `w_hold = 1`.
    local u_c_candidate_ordinary = u_c_ff_total + state.u_c_i + c_dot_nominal * dt + delta_u_c_vff
    local u_c_candidate = w_hold * u_c_hold + (1.0 - w_hold) * u_c_candidate_ordinary
    local u_c_rate_nominal = (u_c_candidate - u_c_want) / dt
    -- Sortie 14 fix 3a (`debug-2026-12-01-s14.md`, observation 3): while the hold has weight
    -- the collective never falls faster than `collective_ff_rate_max_per_s` (0.8 /s, the
    -- fastest feed-forward lever movement the profile names; the pilot's fastest measured
    -- drop was 1.1 /s, sortie 9). Without it, a collective that floor protection raised
    -- stepped back to the hold the frame the one-way window closed (s14c: 0.96 -> 0.00 in one
    -- step). Downward only: bind frames (`w_hold` 0) and every raise are untouched.
    if w_hold > 0.0 and u_c_rate_nominal < -profile.collective_ff_rate_max_per_s then
        u_c_rate_nominal = -profile.collective_ff_rate_max_per_s
    end
    -- "Fly it like the pilot" (2026-11-30), section A -- "I don't
    -- oscillate it": the one-way window. Open once the roll-in's own
    -- `s_turn` has peaked (>= 0.95 of the break's rate ceiling) -- a
    -- shape threshold on a smooth shaper reference, a literal with a
    -- comment, not a behaviour constant (a break too short for `r_ref` to
    -- reach 0.95 of its ceiling never opens a hold phase at all) -- and
    -- until the break ends (sortie 14 design pass, item 3; user: "If need
    -- be, I may raise it during the break turn to avoid sinking too much,
    -- but I don't oscillate it"). It used to close at the start of the
    -- roll-out, and the hold then lowered a collective floor protection had
    -- raised while still near the floor. The hold's own return at roll-out
    -- is a raise and needs no window. Inside the window a
    -- NEGATIVE candidate rate is clamped to 0, applied immediately here
    -- -- before every guard below -- so: rank 1 (RPM-warning ease,
    -- blade-stall cap, engine-RPM schedule) still LOWERS it afterward;
    -- rank 2 (`terrain_binding`/`floor_binding`/`pedal_binding`) closes
    -- the window outright (via `w_hold` above) so the ordinary law runs
    -- unclamped; and the clamp adds no shortfall (`max(0, nominal -
    -- rate)` with `nominal < 0` and `rate = 0` is 0, confirmed by the
    -- shortfall formula below, not special-cased).
    local one_way_window = is_break and not terrain_binding and not floor_binding
        and not pedal_binding and break_s_turn_peak >= 0.95
    next_state.dbg_one_way = one_way_window
    local u_c_rate = u_c_rate_nominal
    if one_way_window and u_c_rate < 0.0 then
        u_c_rate = 0.0
    end
    -- Sortie 12 design batch, item 1 -- the routine collective floor and
    -- the sink wall's "no lower", at the same place as the one-way clamp
    -- above and for the same reasons: every rank-1 guard below still
    -- lowers through it, it adds no shortfall (it only raises a negative
    -- rate), and a collective already below the floor (after a break) is
    -- stopped, never pushed up. Above the floor the rate is cut so this
    -- step lands on it exactly.
    next_state.dbg_uc_floor = false
    if routine_vertical and u_c_rate < 0.0 then
        if sink_wall_excess > 0.0 or u_c_want <= uc_floor then
            u_c_rate = 0.0
            next_state.dbg_uc_floor = true
        elseif uc_floor > -1.0 and u_c_want + u_c_rate * dt < uc_floor then
            u_c_rate = (uc_floor - u_c_want) / dt
            next_state.dbg_uc_floor = true
        end
    end
    -- Testing aid U40(b): the calibration sets the collective itself;
    -- every rank-1 guard below still acts on it, and only those count as
    -- a shortfall.
    if cal_u_c ~= nil then
        u_c_rate_nominal = law_clamp((cal_u_c - u_c_want) / dt, -CAL_RATE_PER_S, CAL_RATE_PER_S)
        u_c_rate = u_c_rate_nominal
    end
    -- BL-B150 Stage 1: at speed the lever never falls faster than the
    -- fastest feed-forward move (fix 3a above, made general). Before the
    -- rank-1 guards, which are not bound by it. A non-finite speed: no bound.
    if law_is_finite(ias_kmh)
        and ias_kmh >= law_profile_num(profile.collective_lower_bound_kmh, math.huge)
        and u_c_rate < -profile.collective_ff_rate_max_per_s
    then
        u_c_rate = -profile.collective_ff_rate_max_per_s
    end
    -- Rotor-RPM warning (2026-11-25, user, verbatim: "The Mi-24 has an
    -- audio warning when rotor RPM drops to near the limit... that is
    -- a cue for the human pilot to ease on the collective. Petrovich
    -- won't get that audio cue, so we'll use [the rotor RPM] reading
    -- instead"): Petrovich's stand-in for that audio cue is the rotor
    -- gauge itself, never engine RPM (the anticipatory schedule below
    -- already owns engine RPM, Q1's own correction box). Below
    -- `rotor_rpm_warning_pct` he does what the cue tells a human pilot
    -- to do -- not merely hold, actively **ease** -- so rotor is meant
    -- to never reach `limits.rotor_rpm_floor_pct` (85%, the generator
    -- trip) at all. Applied unconditionally, before the increase-only
    -- guards below, because easing is a decrease: gating it behind
    -- `u_c_rate > 0.0` (as the superseded freeze-only guard was) would
    -- never trigger it. Replaces the margin-based freeze-only guard
    -- (`rotor_rpm_near_floor_margin_pct`/`collective_rate_cap_near_
    -- rpm_floor`, debug-2026-11-24b) entirely -- this is the warning
    -- the real aircraft gives, not an arbitrary margin band.
    -- Sortie 12 design batch, item 7: `dbg_shortfall_src` records which
    -- guard below lowered the rate this step, as bit flags -- 1 RPM ease,
    -- 2 blade stall, 4 engine schedule, 8 travel stop, 16 nose guard.
    -- Trace-only.
    next_state.dbg_shortfall_src = 0
    if measured.rotor_rpm_pct < profile.rotor_rpm_warning_pct then
        if profile.collective_ease_rate_near_rpm_warning < u_c_rate then
            next_state.dbg_shortfall_src = next_state.dbg_shortfall_src + 1
        end
        u_c_rate = math.min(u_c_rate, profile.collective_ease_rate_near_rpm_warning)
    end
    -- BL-B150 Stage 2: the lever gives way to the nose -- rank 1, beside the
    -- RPM ease and like it: through the one-way window, unbound by the
    -- lowering bound, and a shortfall, so the ordinary chain hands the need on.
    next_state.dbg_nose_guard = law_nose_guard(state, measured, ias_kmh, profile)
    if next_state.dbg_nose_guard > 0 then
        local ceiling = 0.0
        if next_state.dbg_nose_guard > 1 then
            ceiling = -math.max(law_profile_num(profile.nose_guard_ease_rate_per_s, 0.0), 0.0)
        end
        if ceiling < u_c_rate then
            next_state.dbg_shortfall_src = next_state.dbg_shortfall_src + 16
        end
        u_c_rate = math.min(u_c_rate, ceiling)
    end
    if u_c_rate > 0.0 then
        -- Low-speed yaw authority amendment (2026-11-28) -- the old
        -- near-pedal-limit guard that used to sit here (`pedal_near_
        -- limit_margin`/`collective_rate_cap_near_pedal_limit`) is
        -- superseded entirely, same posture as the 2026-11-25 rotor-
        -- RPM-warning fix above superseding its own margin-based
        -- freeze-only guard: it only ever capped a *rising* collective
        -- rate, it read `state.t_y` (the integrator alone) rather than
        -- the total commanded pedal, and it compared against `profile.
        -- pedal_limit_positive`/`_negative` -- U13's full axis range,
        -- so it never actually tripped at the aircraft's real ceiling
        -- (`alignment.md`, "Goal check", Finding 1). Section B above
        -- (the pedal-ceiling ease, against the live-learned ceiling)
        -- replaces it -- an active ease that forces collective down,
        -- not a rate cap that only slows the rise.
        if blade_stall_limited then
            if profile.collective_rate_cap_near_blade_stall < u_c_rate then
                next_state.dbg_shortfall_src = next_state.dbg_shortfall_src + 2
            end
            u_c_rate = math.min(u_c_rate, profile.collective_rate_cap_near_blade_stall)
        end
        -- LV-1 amendment, section C (Q1, correction box) -- the
        -- anticipatory engine-RPM-gated schedule, above the rotor-RPM
        -- warning above (the two are independent: engine RPM here,
        -- rotor RPM there, per the user's own 2026-11-25 instruction
        -- "not engine RPM for this"). Read fresh every frame off
        -- current engine RPM, never a manoeuvre-class special case: a
        -- level-cruise acceleration finds the engines already near
        -- 100 % (no taper), a deceleration's own roll-out collective-up
        -- finds them drooped from several seconds of low demand
        -- (gentle) -- one formula produces both E14 and E15's outcomes.
        -- Calibrated and live since 2026-11-25 (`ENGINE_RPM_SOURCE =
        -- "arg_proxy"`) -- `measured.engine_rpm_pct` now tracks the
        -- real engines rather than always resolving to the dummy's
        -- at-or-above-`spooled_rpm_pct` value.
        local engine_rpm = measured.engine_rpm_pct or profile.spooled_rpm_pct
        if engine_rpm < profile.spooled_rpm_pct then
            local span = profile.spooled_rpm_pct - profile.engine_rpm_gentle_floor_pct
            local frac = 1.0
            if span > 0.0 then
                frac = law_clamp((engine_rpm - profile.engine_rpm_gentle_floor_pct) / span, 0.0, 1.0)
            end
            local gentle = profile.collective_rate_gentle_min_per_s
            local engine_cap = gentle + frac * math.max(0.0, u_c_rate_nominal - gentle)
            if math.max(gentle, engine_cap) < u_c_rate then
                next_state.dbg_shortfall_src = next_state.dbg_shortfall_src + 4
            end
            u_c_rate = math.min(u_c_rate, math.max(gentle, engine_cap))
        end
    end
    -- Section H (anti-windup): stop integrating in the direction that
    -- pushes `u_c` further into saturation.
    if (u_c_want >= 1.0 and u_c_rate > 0.0) or (u_c_want <= -1.0 and u_c_rate < 0.0) then
        if u_c_rate > 0.0 then
            next_state.dbg_shortfall_src = next_state.dbg_shortfall_src + 8
        end
        u_c_rate = 0.0
    end
    -- BL-B150 Stage 1: `u_c_rate` is what the law asks of the lever, after
    -- every guard -- the shortfall and the stick counter read it. The lever
    -- itself follows a raise through a short lag; `lever_rate` is how it
    -- actually moves, read by the pedals and the trace's `u_c_rate`. Off
    -- (lag 0) the two are the same number.
    local lag_s = law_raise_lag_s(ias_kmh, profile)
    next_state.u_c, next_state.u_c_lag = law_lever_follow(
        state.u_c, state.u_c_lag or 0.0, u_c_rate, dt, lag_s,
        blade_stall_limited or measured.rotor_rpm_pct < profile.rotor_rpm_warning_pct
            or next_state.dbg_nose_guard > 0)
    local lever_rate = u_c_rate
    if lag_s > 0.0 and law_is_finite(u_c_rate) then
        lever_rate = (next_state.u_c - state.u_c) / dt
    end
    next_state.dbg_u_c_rate = lever_rate
    next_state.dbg_u_c_rate_want = u_c_rate
    next_state.dbg_u_c_lag_s = lag_s
    -- Section G: how much of the nominal collective rate the envelope
    -- would not allow this frame -- the shortfall the ordinary chain
    -- hands down to speed, then turn rate. Height gives last, by
    -- construction: nothing below forces it, the vertical integrator
    -- just stops tracking `a_u_d` once collective cannot rise further
    -- (goal-check finding 1).
    local shortfall = math.max(0.0, u_c_rate_nominal - u_c_rate)
    -- LV-2 amendment, section C: class-aware shortfall routing -- a
    -- break's own absorber order is height, then speed, then turn rate
    -- (U3), the opposite of the ordinary chain's speed/turn/height.
    -- `class` is derived fresh every frame from `rate_override_deg_s`,
    -- never stored (G's own stated design, now actually read); this is
    -- the "too much pull back" fix (plan, "What reading the code turned
    -- up" item 3) -- a break's fast roll-in asks collective to rise
    -- faster than its own rate guards allow even momentarily, and
    -- before this amendment that transient `shortfall` was converted
    -- immediately into pitch-back and bank-easing regardless of class.
    -- LV-2 rework (2026-11-28), section D.4 -- `height_available_frac`
    -- is now simply `break_release` (D.1, computed once above) rather
    -- than a second, independently-derived margin fraction -- same
    -- formula, same effect, one release fraction feeding both the
    -- attitude manoeuvre (D.2/D.3) and this near-floor safety net.
    local effective_shortfall = shortfall
    if is_break then
        effective_shortfall = shortfall * (1.0 - break_release)
    end
    -- Debug-2026-11-27, LV-2 amendment -- diagnostic-only, same posture
    -- as `dbg_r_d`/`dbg_u_c_rate` above: never read by any `law_*`
    -- function, only so a flight trace or a toy-plant test can see the
    -- class-aware routing actually engaging (or not).
    next_state.dbg_shortfall = shortfall
    next_state.dbg_effective_shortfall = effective_shortfall
    -- LV-2 rework (2026-11-28) -- diagnostic-only, added beyond the
    -- plan's own text (not implementing a plan Implementation Plan
    -- step): same posture as `dbg_shortfall`/`dbg_a_u_d` above, so a
    -- flight trace or a toy-plant test can see D.1's release fraction
    -- directly rather than re-deriving it from `measured.h_m`/`break_
    -- entry_h_m`/`measured.w_mps` by hand.
    next_state.dbg_break_release = break_release
    -- M3 section D ("Speed gives first, then resumes"): the SAME
    -- shortfall that drives `theta_speed_give`/`phi_scale` below also
    -- lets the speed reference itself yield. `speed_goal_mps`/`desired.
    -- ias_kmh` are never touched -- what he read back is still the
    -- goal; once the shortfall ends (next frame, no override here), the
    -- ordinary speed shaper above already pulls `v_ref` back toward it
    -- through its own S-curve, no extra code needed to "resume."
    --
    -- R1-a (2026-11-28, user, verbatim): "Trade speed for lift when
    -- necessary, but slowing to 100 km/h is overkill. Instead slow down
    -- enough to get lift, but speed delta should typically not exceed
    -- 50 km/h." So the give is bounded two ways: `speed_give_max_delta_
    -- kmh` below the commanded speed (the "typically ~50" part, a
    -- tunable default, not a hard law), floored by the absolute
    -- `speed_give_floor_kmh` (100, main-loop assumption: below roughly
    -- the minimum-power speed slowing further costs climb rather than
    -- giving it). A commanded speed at or below the absolute floor
    -- gives none, since `v_floor_mps` then sits at or above the
    -- commanded speed itself.
    --
    -- Sortie 12 design batch, item 2 (reverses U22 for routine flight,
    -- user: "in terrain avoidace case, yes. But there was no terrain to
    -- avoid here. In normal flight law, both."): the yield and
    -- `theta_speed_give` act only while floor or terrain protection binds
    -- and in a break. Routine flight shares the power instead
    -- (`accel_scale`, above). The bank ease (`phi_scale`) is unchanged.
    local speed_yields = terrain_binding or floor_binding or is_break
    if shortfall > 0.0 and speed_yields then
        local v_floor_mps = math.max(
            state.speed_goal_mps - profile.speed_give_max_delta_kmh / 3.6,
            profile.speed_give_floor_kmh / 3.6)
        next_state.v_ref = math.min(next_state.v_ref, math.max(v_m, v_floor_mps))
        next_state.dv_ref = math.min(next_state.dv_ref, 0.0)
    end
    -- Item 2: how long the shortfall has lasted -- `power_limited`'s
    -- persistence input next step.
    if shortfall > 0.0 then
        next_state.shortfall_s = (state.shortfall_s or 0.0) + dt
    else
        next_state.shortfall_s = 0.0
    end
    local theta_speed_give = 0.0
    if speed_yields then
        theta_speed_give = profile.k_theta_speed_give * effective_shortfall
    end
    local phi_scale = 1.0
    if effective_shortfall > profile.speed_give_capacity then
        local excess = effective_shortfall - profile.speed_give_capacity
        phi_scale = law_clamp(1.0 - profile.k_phi_give * excess, profile.phi_ff_min_scale, 1.0)
    end
    -- LV-2 rework -- BE6 amendment (2026-11-28), section D.4a -- eases
    -- bank in proportion to the sink rate ACTUALLY being arrested,
    -- scaled by how far recovery has progressed (`1 - break_release`)
    -- -- NOT by margin alone, so BE7 (a break called with no margin
    -- from the first frame, where `a_u_d` is already the ordinary,
    -- height-tracking value and no sink ever develops) stays flat at
    -- `break_max_bank_deg`, and RELEASED (sinking by design, `break_
    -- release = 1`) is untouched too. Combined with D.4's own `phi_
    -- scale` by `math.min` -- D.4's own formula and the M3 terrain-
    -- binding override are not touched by a single character. Floored
    -- at the ordinary turn-rate cap's own share of the break's bank
    -- target, never eased further than that by this term alone (D.4's
    -- own safety net, unchanged, can still ease it more if collective
    -- genuinely cannot keep up).
    --
    -- Sink signal correction (2026-11-28, plan check R2): `measured.
    -- w_mps`, not `state.w_ref` -- same reasoning as D.1's `sink_lead_
    -- m` above (the shaper's own reference settles on its own clock
    -- and would read "sink arrested" well before a long break's real
    -- margin recovers).
    local sink_being_arrested_mps = math.max(0.0, -(measured.w_mps or 0.0))
    local recovery_phi_scale = 1.0
    if is_break then
        recovery_phi_scale = law_clamp(
            1.0 - profile.k_phi_recovery_ease * sink_being_arrested_mps * (1.0 - break_release),
            limits.max_turn_bank_deg / profile.break_max_bank_deg,
            1.0)
    end
    phi_scale = math.min(phi_scale, recovery_phi_scale)
    -- BE6 amendment -- diagnostic-only, added beyond the plan's own
    -- text, same posture as `dbg_break_release` above.
    next_state.dbg_recovery_phi_scale = recovery_phi_scale
    -- The integrator's own share of the (possibly capped) combined
    -- output -- backed out of the clamped `u_c`, not re-derived from
    -- `c_dot_nominal`, so a clamp at +-1 (rather than a guard cap) is
    -- also reflected in what `u_c_i` carries into the next frame.
    -- Backed out against `u_c_ff_total` (feed-forward plus the speed-
    -- give nudge), not `u_c_ff` alone, so the speed-give nudge is never
    -- double-counted: it is a value recomputed fresh every frame, like
    -- `u_c_ff` itself, never something for `u_c_i` to carry forward.
    -- The raise still owed counts as made (BL-B150 Stage 1): it is on its
    -- way, and is not for the integrator to ask for again.
    next_state.u_c_i = next_state.u_c + next_state.u_c_lag - u_c_ff_total

    -- Section D: lift-vector direction -- a feed-forward nudge (scaled
    -- down by `phi_scale` when turn rate is giving, G) plus a slow trim
    -- learnt from the estimator's own measured acceleration, never a
    -- trusted model of the lift vector (the user's own "the lift
    -- vector can never be known, only steered").
    local phi_ff = law_phi_ff_deg(a_r_d, a_u_d) * phi_scale
    local delta_theta_ff = law_theta_ff_deg(a_f_d, a_u_d, profile.c_theta)
    local e_r = a_r_d - a_r
    local e_f = a_f_d - a_f

    -- Section H (anti-windup): the trim loops hold while the inner
    -- attitude loop is not following its own last target (last frame's
    -- `phi_d`/`theta_d`) -- the trajectory error says nothing about
    -- trim then -- and stop integrating in the direction that would
    -- push them past their own bound.
    --
    -- Debug 2026-11-30 (`BL-B146`, `plans/flight-lift-vector/
    -- debug-2026-11-29-s3.md`): `phi_i`/`theta_i` used to share ONE
    -- combined gate (`attitude_not_following`, either axis's own error
    -- past `trim_hold_attitude_err_deg` froze BOTH trims) -- found from
    -- the sortie 3 right-break trace (`s4-break-aircraft_layer_flight_
    -- trace.log`): `theta_i` sat frozen at a single value for 1-2 s
    -- stretches throughout the whole break, including moments the
    -- pitch error itself (`theta_d - pitch`) was under 1 deg, because
    -- `phi_d` -- which a break deliberately drives fast, by design --
    -- was still 5-10+ deg away from the real, lagging bank. Pitch lost
    -- its slow trim correction for the entire active roll, left with
    -- only the feed-forward/rate terms to hold it against whatever
    -- disturbance was present, which the trace's own pitch-vs-theta_d
    -- divergence (actual pitch swinging +-10 deg about a theta_d that
    -- itself only drifts a few degrees) matches. The reverse direction
    -- (a large PITCH error freezing `phi_i`, unrelated to bank) is the
    -- same coupling bug on the other axis, and plausibly contributes
    -- to the bank's own 56->30->46 deg swing once pitch itself is
    -- swinging. Each axis's trim now holds on its OWN attitude error
    -- only -- a genuinely large ROLL excursion no longer blocks PITCH
    -- trim, and vice versa. **Not closing the right/left asymmetry
    -- (pitch wobble ~3x larger to the right) by itself** -- the gate
    -- bug is symmetric between break directions; the toy plant has no
    -- torque-to-pitch/collective coupling to test whether DCS's own
    -- real torque reaction (asymmetric by rotor direction) explains the
    -- remaining difference, so a re-flown right/left break is the real
    -- check for that part, per the user's own direction.
    local phi_not_following =
        math.abs(state.phi_d - measured.bank_deg) > profile.trim_hold_attitude_err_deg
    local theta_not_following =
        math.abs(state.theta_d - measured.pitch_deg) > profile.trim_hold_attitude_err_deg
    local d_phi_i = profile.k_phi_trim * e_r
    if phi_not_following
        or (state.phi_i >= profile.phi_i_bound_deg and d_phi_i > 0.0)
        or (state.phi_i <= -profile.phi_i_bound_deg and d_phi_i < 0.0)
    then
        next_state.phi_i = state.phi_i
    else
        next_state.phi_i = law_clamp(
            state.phi_i + d_phi_i * dt, -profile.phi_i_bound_deg, profile.phi_i_bound_deg)
    end
    local d_theta_i = -profile.k_theta_trim * e_f + theta_speed_give
    -- Sortie 12 design batch, item 5: a real integral on the speed error
    -- (IAS above hover speed), into the same nose trim; the gates just
    -- below still apply after it. Fades out with lambda near hover.
    local speed_i_rate
    speed_i_rate, next_state.dbg_speed_i_frozen = law_speed_trim_rate(
        next_state.v_ref - v_m, next_state.dv_ref, lambda, state.theta_d,
        (speed_yields and shortfall > 0.0) or accel_scale < 1.0 or is_break, profile)
    next_state.dbg_speed_i_rate = speed_i_rate
    if speed_i_rate ~= 0.0 then
        d_theta_i = d_theta_i + speed_i_rate
    end
    if theta_not_following
        or (state.theta_i >= profile.theta_max_deg and d_theta_i > 0.0)
        or (state.theta_i <= profile.theta_min_deg and d_theta_i < 0.0)
    then
        next_state.theta_i = state.theta_i
    else
        next_state.theta_i = law_clamp(
            state.theta_i + d_theta_i * dt, profile.theta_min_deg, profile.theta_max_deg)
    end
    -- Debug 2026-11-30 (sortie 12, Cause B; "sane values, always"):
    -- the bank target is bounded (`law_bank_target_limit_deg`). It had
    -- no clamp at all and reached -67 deg from a routine altitude
    -- command.
    next_state.phi_d = law_clamp(
        phi_ff + next_state.phi_i,
        -law_bank_target_limit_deg(state, limits, profile, is_break),
        law_bank_target_limit_deg(state, limits, profile, is_break))
    -- `theta_i` alone is bounded to [theta_min_deg, theta_max_deg]
    -- above; `delta_theta_ff` is not (it is a feed-forward from `a_f_d`,
    -- which `k_speed_error`'s own tracking-error term can push well
    -- past the kinematic tilt for the capped acceleration -- the exact
    -- mechanism that now closes the real aircraft's drag deficit, fifth
    -- re-fly). The user's own ceiling ("-15 is about the max") is
    -- therefore enforced on the *sum*, here, once -- never assumed to
    -- fall out of the two bounded parts on their own.
    next_state.theta_d = law_clamp(
        next_state.theta_i + delta_theta_ff, profile.theta_min_deg, profile.theta_max_deg)

    -- Step 4: inner tilt-loop integrators (kept, section D) -- same
    -- anti-windup shape, freezing at the output's own +-1 ceiling.
    --
    -- LV-2 rework (2026-11-28), section F -- all regimes, not break-
    -- specific (a generic law fix): the freeze condition used to check
    -- only `t_p`'s/`t_r`'s own bound, but the value actually clamped at
    -- write time (`law_outputs`) is the COMBINED output (`t_p +
    -- k_theta*(theta_d - pitch) - k_q*rate`), which can saturate at +-1
    -- while `t_p` itself is still well inside [-1, 1] -- the sortie's
    -- second failure: full forward cyclic from t=63.3 while `t_p` kept
    -- integrating toward -1 because its own bound had not been hit yet
    -- -- by the time it got there (wound up), bank had come off and the
    -- nose had fallen to -52 deg. Estimated with the SAME terms `law_
    -- outputs` uses, OR'd with the own-bound check below (unchanged):
    -- the new check only ever freezes earlier, never later.
    local u_pitch_est = law_pitch_stick(state, next_state.theta_d, measured, profile)
    -- Sortie 12 design batch, item 3 (cause C): the stick trim integrates
    -- a nose error clamped to `pitch_i_err_clamp_deg`; the proportional
    -- term in `law_outputs` still sees all of it. Not applied to `t_r`
    -- (turns and breaks passed; nothing in sortie 12 points at roll).
    local d_t_p = profile.k_theta_i * law_clamp(
        next_state.theta_d - measured.pitch_deg,
        -law_profile_num(profile.pitch_i_err_clamp_deg, 3.0),
        law_profile_num(profile.pitch_i_err_clamp_deg, 3.0))
    -- BL-B150 Stage 1: the lever is countered with stick, in all flight
    -- (law-domain pitch positive = aft; lever up -> stick forward), sized by
    -- speed (`law_stick_counter`) and keyed to the rate the law ASKS of the
    -- lever, so the stick leads it. A raise puts its lasting part into the
    -- trim here and the rest into `stick_lead` (added in `law_outputs`, fades
    -- by itself). A lowering puts no stick in with the lever, either way:
    -- what its first seconds do to the nose depends on the state it starts
    -- from. Its lasting trim waits in `stick_trim_pending` while the lever is
    -- being lowered, then comes in over `stick_lead_fade_s`. A non-finite
    -- rate adds nothing.
    local k_stay, k_fade, max_stay, max_fade = law_stick_counter(ias_kmh, profile)
    local lead_fade_s = law_profile_num(profile.stick_lead_fade_s, 0.0)
    local lead_keep = lead_fade_s > 0.0 and math.exp(-dt / lead_fade_s) or 0.0
    local counter_rate = 0.0
    if measured.collective_enabled and law_is_finite(u_c_rate) then
        counter_rate = u_c_rate
    end
    local stick_lead = (state.stick_lead or 0.0) * lead_keep
    local trim_pending = state.stick_trim_pending or 0.0
    local trim_give = 0.0
    local stick_ff_rate = 0.0
    if counter_rate < 0.0 then
        trim_pending = math.min(
            trim_pending - k_stay * counter_rate * dt, LEVER_TRAVEL * max_stay)
    else
        trim_give = trim_pending * (1.0 - lead_keep)
        stick_ff_rate = trim_give / dt - k_stay * counter_rate
        if lead_fade_s > 0.0 then
            stick_lead = stick_lead - k_fade * counter_rate * dt
        end
    end
    next_state.stick_lead = law_clamp(stick_lead, -LEVER_TRAVEL * max_fade, 0.0)
    next_state.dbg_stick_ff_rate = stick_ff_rate
    next_state.dbg_k_stick_stay = k_stay
    next_state.dbg_k_stick_fade = k_fade
    -- Before the anti-windup check, so a saturated stick does not wind this
    -- term up.
    d_t_p = d_t_p + stick_ff_rate
    if (state.t_p >= 1.0 and d_t_p > 0.0) or (state.t_p <= -1.0 and d_t_p < 0.0)
        or (u_pitch_est >= 1.0 and d_t_p > 0.0) or (u_pitch_est <= -1.0 and d_t_p < 0.0)
    then
        next_state.t_p = state.t_p
        -- Not taken by the trim: still owed.
        trim_give = 0.0
    else
        next_state.t_p = law_clamp(state.t_p + d_t_p * dt, -1.0, 1.0)
    end
    next_state.stick_trim_pending = trim_pending - trim_give
    local phi_rate_for_windup = measured.phi_dot_deg_s or measured.p_deg_s
    local u_roll_est = state.t_r + profile.k_phi * (next_state.phi_d - measured.bank_deg)
        - profile.k_p * phi_rate_for_windup
    local d_t_r = profile.k_phi_i * (next_state.phi_d - measured.bank_deg)
    if (state.t_r >= 1.0 and d_t_r > 0.0) or (state.t_r <= -1.0 and d_t_r < 0.0)
        or (u_roll_est >= 1.0 and d_t_r > 0.0) or (u_roll_est <= -1.0 and d_t_r < 0.0)
    then
        next_state.t_r = state.t_r
    else
        next_state.t_r = law_clamp(state.t_r + d_t_r * dt, -1.0, 1.0)
    end

    -- Section F: pedals fly the slip ball, always -- never a heading or
    -- yaw-rate loop in forward flight (finding 2), and no deliberate
    -- extra pedal in a turn or break (U5 reverted, `K_BREAK_PEDAL_BIAS`
    -- and its own unwind bookkeeping are gone entirely). `profile.
    -- k_ball_pedal`/`k_pedal_from_collective_rate`*`rotor_dir`/`k_turn_
    -- coord_pedal` carry the command-domain sign: positive pedal
    -- command = RIGHT pedal (`plans/flight-lift-vector/debug-2026-11-
    -- 24b.md`, which reverted the first 2026-11-24 pass's flip).
    -- LV-3 amendment, section D: the ball's share is lambda-weighted
    -- (it reads nothing near hover, finding 1); the hover yaw-rate
    -- integral (`k_yaw_rate_i`) takes over the rest, learning the
    -- anti-torque pedal and the extra pedal a steady yaw rate needs.
    -- "Fly it like the pilot" (2026-11-30), section C(b) -- "hold the
    -- nose while slowing": widens the hover yaw-rate integral's own
    -- weight so it also acts in forward flight while holding a heading,
    -- not only at hover. `band(IAS)` is 1 at/below `yaw_hold_full_kmh`
    -- (the user's own band top), falling linearly to 0 at `yaw_hold_
    -- off_kmh`; a non-finite IAS reads as `band = 0` (never a plausible
    -- default). `holding` is 1 only while the law holds a heading: the
    -- SHAPER's own reference rate (`next_state.r_ref`, not `r_d`, which
    -- includes the track-error term) is inside `turn_settle_deg_s`, no
    -- `turn_mode`, no `bank_hold_deg`, no active break -- in any
    -- commanded turn `w_yaw` falls back to `(1 - lambda)`, today's.
    local yaw_hold_band = 0.0
    if law_is_finite(ias_kmh) and profile.yaw_hold_off_kmh > profile.yaw_hold_full_kmh then
        yaw_hold_band = 1.0 - law_clamp(
            (ias_kmh - profile.yaw_hold_full_kmh)
                / (profile.yaw_hold_off_kmh - profile.yaw_hold_full_kmh),
            0.0, 1.0)
    end
    local yaw_holding_heading = (not state.turn_mode) and state.bank_hold_deg == nil
        and not is_break and math.abs(next_state.r_ref) < profile.turn_settle_deg_s
    local w_yaw = (1.0 - lambda)
    if yaw_holding_heading then
        w_yaw = (1.0 - lambda) + lambda * yaw_hold_band
    end
    next_state.dbg_w_yaw = w_yaw
    local ball = measured.ball or profile.ball_centre
    -- Debug 2026-11-30 (sortie 12, issue 6): the ball's I and P shares
    -- are both weighted by measured load factor (`law_ball_weight`).
    -- Kept on `next_state` (trace field `ball_w`) rather than a local.
    next_state.dbg_ball_weight = law_ball_weight(measured, profile)
    local d_t_y = lambda * next_state.dbg_ball_weight * profile.k_ball_pedal
            * (ball - profile.ball_centre)
        + w_yaw * profile.k_yaw_rate_i * (-yaw_e)
    -- Item 7 (trace-only): the ball integral's own share of this step's
    -- pedal increment, before the `t_y` clamp below.
    next_state.dbg_ped_ball_i = lambda * next_state.dbg_ball_weight * profile.k_ball_pedal
        * (ball - profile.ball_centre) * dt
    -- "Fly it like the pilot" (2026-11-30), section C(a) -- the law's
    -- own blended speed, differenced per frame (never filtered), in the
    -- SAME km/h domain `pedal_v_prev_kmh` is stored in. Seeded at take
    -- (`law_init_at_take`) so the first step's own difference is zero.
    local v_m_kmh = v_m * 3.6
    local dv_m_kmh_dt = nil
    if law_is_finite(state.pedal_v_prev_kmh) then
        dv_m_kmh_dt = (v_m_kmh - state.pedal_v_prev_kmh) / dt
    end
    next_state.pedal_v_prev_kmh = v_m_kmh
    next_state.dbg_pedal_speed_ff = 0.0
    -- Torque feed-forward: the COLLECTIVE part is only meaningful while
    -- the collective axis is actually written to the aircraft
    -- (`measured.collective_enabled`, same guard the old coupling term
    -- already needed -- see `read_measured`'s own comment); the SPEED
    -- part (C(a)) is independent of it -- "the speed term still acts"
    -- (plan Tests, item 2). Sections B/C(a) -- one helper, read at both
    -- this site and the `pedal_hover_ref` nudge below, so the two can
    -- never drift apart.
    local pedal_ff_rate = law_pedal_feedforward_rate(
        lever_rate, lambda, dv_m_kmh_dt, measured.collective_enabled, profile, state.u_c, dt)
    d_t_y = d_t_y + pedal_ff_rate
    next_state.dbg_ped_ff = pedal_ff_rate * dt
    if law_is_finite(dv_m_kmh_dt) and dv_m_kmh_dt < 0.0
        and math.abs(dv_m_kmh_dt) / 3.6 <= PEDAL_SPEED_GLITCH_MPS2
    then
        next_state.dbg_pedal_speed_ff = -profile.k_pedal_from_speed * dv_m_kmh_dt
            * profile.rotor_dir
    end
    -- Low-speed yaw authority amendment, "Pedal-ceiling domain
    -- correction" -- "clamp the law at the reachable ceiling": the
    -- integrator is bounded at `fc_pedal_ceiling`, in place of U13's
    -- bare +-1.0, whenever the live-learned ceiling is tighter -- so
    -- the integrator can never wind up past a stop it can never
    -- physically reach. No bias term here: `fc_pedal_ceiling` is
    -- learnt from `p_meas`, which is the same law/command domain as
    -- `state.t_y` (see the top-of-function comment by `pedal_law_
    -- last` for why `p_meas` is law-domain, not physical) --
    -- subtracting the write bias here was the same domain error,
    -- fixed 2026-11-30 (`debug-2026-11-30-s7.md`). `pedal_ceiling_
    -- positive`/`_negative` were already derived near the top of this
    -- function (E8's own read).
    local pedal_limit_pos_eff = math.min(
        profile.pedal_limit_positive, pedal_ceiling_positive)
    local pedal_limit_neg_eff = math.max(
        profile.pedal_limit_negative, pedal_ceiling_negative)
    if (state.t_y >= pedal_limit_pos_eff and d_t_y > 0.0)
        or (state.t_y <= pedal_limit_neg_eff and d_t_y < 0.0)
    then
        next_state.t_y = state.t_y
    else
        next_state.t_y = law_clamp(state.t_y + d_t_y * dt, pedal_limit_neg_eff, pedal_limit_pos_eff)
    end
    -- Turn-entry feed-forward nudge (section F) -- a position overlay,
    -- not integrated, added only at `law_outputs`: its only job is to
    -- help the ball-centring integrator above catch up at turn entry,
    -- never a standing deliberate ball offset (U5). Zero below `profile.
    -- turn_settle_deg_s` (step 1's own "effectively stopped turning"
    -- threshold, reused here) rather than a bare `~= 0.0` check -- a
    -- critically-damped heading error asymptotically approaches zero
    -- and never quite bit-exactly reaches it.
    if math.abs(r_d) >= profile.turn_settle_deg_s then
        next_state.turn_coord_pedal = profile.k_turn_coord_pedal * r_d
    else
        next_state.turn_coord_pedal = 0.0
    end

    -- LV-3 amendment, section E (corrected 2026-11-28: binds only
    -- during a commanded heading change) -- `pedal_hover_ref` tracks
    -- the would-be pedal output while holding heading, so it is "the
    -- value where hover is stable"; it freezes once a heading change
    -- starts, moved only by the torque feed-forward lead, so the band
    -- never cuts the pedal lead on collective.
    local t_y_p_now = lambda * next_state.dbg_ball_weight * profile.k_ball_pedal_p
        * (ball - profile.ball_centre)
    next_state.dbg_ped_ball_p = t_y_p_now
    local pedal_output_now = next_state.t_y + t_y_p_now
        + next_state.turn_coord_pedal + next_state.yaw_damp_pedal
    -- Low-speed yaw authority amendment, section B -- cached for NEXT
    -- frame's own near-ceiling test (`state.pedal_total`, read near the
    -- top of this function), same one-frame-lag pattern `collective_
    -- was_capped` already uses against `state.dbg_shortfall`. Pre-arg,
    -- pre-bias (law/command domain) -- the domain correction's own
    -- fix adds the live write bias back in at the read site, not here.
    next_state.pedal_total = pedal_output_now
    next_state.heading_change_active = math.abs(r_d) >= profile.turn_settle_deg_s
    if next_state.heading_change_active then
        -- Sections B/C(a) -- the same value `d_t_y` took above, computed
        -- once (sortie 12 design batch, item 4), so the lead never drifts
        -- from what was actually added there.
        next_state.pedal_hover_ref = (state.pedal_hover_ref or 0.0) + pedal_ff_rate * dt
    else
        next_state.pedal_hover_ref = pedal_output_now
    end

    next_state.measured_v_t_mps = measured.v_t_mps
    -- LV-2 rework (2026-11-28), section D, Co-moving Fields -- cached
    -- every frame the same way `measured_v_t_mps` is, from the local
    -- already computed above (B).
    next_state.measured_ias_kmh = ias_kmh
    -- Debug 2026-11-30 (sortie 12, "Instrumentation"): trace-only, never
    -- read by any `law_*` function. Measured AGL and measured load
    -- factor (lift length, in g).
    next_state.dbg_h_m = measured.h_m
    next_state.dbg_n_meas = law_lift_length_g(a_f, a_r, a_u)

    -- Status-feed `in_band_*` (A9's only consumers this stage: the
    -- status field, and M4's own settle test). A held bank has no
    -- heading to be "in band" of either -- same `false` posture
    -- `turn_mode` already gets, not a stale comparison against
    -- whatever `heading_goal_deg` happened to hold before the take.
    next_state.in_band_heading = (not next_state.turn_mode) and (next_state.bank_hold_deg == nil)
        and math.abs(law_wrap180(measured.psi_deg - next_state.heading_goal_deg)) <= limits.heading_band_deg
    local alt_band = math.max(limits.alt_band_frac * math.abs(alt_goal_agl), limits.alt_band_min_m)
    next_state.in_band_altitude = math.abs(measured.h_m - alt_goal_agl) <= alt_band
    -- M3 section C ("cleared ... when altitude is back in band") --
    -- the other clearing edges (a new altitude goal, `fc_law = nil`)
    -- are handled at `law_apply_goal`/every reset site respectively.
    if next_state.terrain_return and next_state.in_band_altitude then
        next_state.terrain_return = false
    end
    -- Debug 2026-11-29 (sortie-3 batch, defect 1): the goal has been
    -- reached -- any later positive `a_ref_h` is the ordinary altitude-
    -- hold/sink-arrest/recovery case, not a still-in-progress commanded
    -- climb, so the pedal-margin climb limit must stop applying.
    if next_state.climb_commanded and next_state.in_band_altitude then
        next_state.climb_commanded = false
    end
    -- LV-3 amendment, section B: `v_m` (blended) replaces bare IAS, and
    -- a floor (finding 7) lets a "speed 0" goal be in band.
    local speed_band = math.max(limits.speed_band_frac * state.speed_goal_mps, profile.speed_band_min_mps)
    next_state.in_band_speed = math.abs(v_m - state.speed_goal_mps) <= speed_band

    -- Decision 27 -- "settling clears it." Once the heading goal is
    -- actually reached while a break's rate override is still set,
    -- both it and `break_entry_h_m` are cleared this same frame --
    -- without this, a break that finished rolling out long ago would
    -- still be clamping a *later, unrelated* altitude command to the
    -- stale break-floor (Decision 29), a cross-command leak the "a
    -- rate belongs to its own command" rule would otherwise miss once
    -- the command's own goal is *reached* rather than superseded.
    if next_state.in_band_heading and next_state.rate_override_deg_s ~= nil then
        next_state.rate_override_deg_s = nil
        next_state.break_entry_h_m = nil
        -- LV-2 rework (2026-11-28), section D, Co-moving Fields -- same
        -- clearing condition as `break_entry_h_m` above.
        next_state.break_entry_ias_kmh = nil
        -- "Fly it like the pilot" (2026-11-30), Co-moving Fields -- same
        -- clearing condition as `break_entry_h_m` above.
        next_state.break_entry_u_c = nil
        next_state.break_s_turn_peak = nil
        -- LV-2 rework (2026-11-28), section E -- "Decision 29 REVISED":
        -- the height reached becomes the new standing goal, so the
        -- shaper drives back to wherever the break settled rather than
        -- climbing back to the pre-break height. Either branch makes
        -- `alt_goal_agl` evaluate to the current height at this instant
        -- (the baro branch's `asl_m - h_m` cancels), so there is no
        -- step in the reference, only a redefinition of "home."
        if next_state.alt_goal_ref == "agl" then
            next_state.alt_goal_m = measured.h_m
        else
            next_state.alt_goal_m = measured.asl_m
        end
        -- Sortie 12 design batch, item 6 (Co-moving): a new standing goal
        -- starts in FOLLOW. A break has already left HOLD; this keeps the
        -- invariant explicit.
        next_state.tf_mode = "follow"
        next_state.ground_ref_asl = nil
    end

    return next_state
end

-- `law_outputs(state, measured, profile)` -- reads the four axis
-- commands out of `state`, in the law domain (`LAW_DIR`; the output
-- stage, `command_for`, maps them to what is written) (clamped defensively; `law_update`'s own saturation
-- already keeps `u_c`/`t_y` in range, but the pitch/roll inner-loop
-- terms below are not themselves saturated upstream). Pure, no
-- mutation.
--
-- `pedals` adds `state.turn_coord_pedal` (section F) on top of `t_y` --
-- the one deliberate exception to "every output comes straight from an
-- integrator in `state`": this term is recomputed fresh each `law_
-- update` frame and never itself integrated, so adding it here rather
-- than folding it into `t_y` is what keeps it from needing its own
-- "unwind" bookkeeping (see `law_update`'s own comment). `law_init_at_
-- take` sets it to `0.0`, so Decision 24's bit-exact-at-take guarantee
-- is untouched: calling this on a take state (before any `law_update`
-- has run) adds exactly zero. `collective` reads `state.u_c` directly
-- (never recomputed from `u_c_i`/the feed-forward here) for the same
-- reason -- `law_init_at_take` sets it to the captured value exactly,
-- bit-exact regardless of what the feed-forward/integrator split would
-- have produced.
--
-- **LV-1 damps on Euler rates** (`measured.theta_dot_deg_s`/`phi_dot_
-- deg_s`, from the estimator's own kinematic transform) rather than
-- the body rates `q_deg_s`/`p_deg_s` a rate gyro reads directly --
-- "What reading the code turned up": a steady turn's own body pitch
-- rate `q = psi_dot*sin(phi)` is not zero, so damping on it fights
-- every coordinated turn. Falls back to the body rate only when the
-- estimator has not primed yet (same priming gap `law_init_at_take`
-- falls back for).
--
-- **Called every frame, unlike `law_update` (review-lv1.md, required
-- fix 1)** -- this is the one piece of the law that stays per-frame on
-- purpose: it is a cheap attitude-feedback combination (`u = T +
-- k*(target - attitude) - k_d*rate`, each term already in `state`/
-- `measured`, no integrator and no new trig of its own beyond what
-- `write_outputs`' own wobble already does), not the shapers/chain/
-- trig `law_update` owns, and `run_active_frame` must write an axis
-- value every frame regardless (`LuaExportBeforeNextFrame`, the user's
-- own confirmation: "the axis write itself may have to stay every
-- frame -> this is true").
local function law_outputs(state, measured, profile)
    local lambda = measured.lambda or 1.0
    local phi_rate = measured.phi_dot_deg_s or measured.p_deg_s
    local u_pitch = law_pitch_stick(state, state.theta_d, measured, profile)
    local u_roll = state.t_r + profile.k_phi * (state.phi_d - measured.bank_deg)
        - profile.k_p * phi_rate
    -- LV-1 amendment, section D (Q5) -- the proportional ball term,
    -- recomputed fresh every call (never integrated), same posture as
    -- `turn_coord_pedal` below. `law_init_at_take` backs this same
    -- quantity out of `t_y`'s own seed, so calling this on a take state
    -- (same `measured.ball`, same frame) adds exactly zero net change.
    -- LV-3 amendment, section D -- lambda-weighted, same as `law_
    -- update`'s own `d_t_y` ball share.
    local ball = measured.ball or profile.ball_centre
    -- Debug 2026-11-30 (sortie 12, issue 6): load-factor weighted, same
    -- as `law_update`'s own `t_y_p_now` and the take seed.
    local t_y_p = lambda * law_ball_weight(measured, profile) * profile.k_ball_pedal_p
        * (ball - profile.ball_centre)
    local pedal_sum = state.t_y + t_y_p + (state.turn_coord_pedal or 0.0) + (state.yaw_damp_pedal or 0.0)
    -- LV-3 amendment, section E (corrected 2026-11-28) -- the hover
    -- pedal band binds only while a commanded heading change is
    -- running (`state.heading_change_active`); holding heading, any
    -- pedal is allowed (the absolute limits, U13, still apply via the
    -- final clamp below).
    local pedal = pedal_sum
    if state.heading_change_active then
        local w = profile.hover_pedal_band
            + lambda * (profile.hover_pedal_band_forward - profile.hover_pedal_band)
        local ref = state.pedal_hover_ref or 0.0
        pedal = law_clamp(pedal_sum, ref - w, ref + w)
    end
    return {
        pitch = law_clamp(u_pitch, -1.0, 1.0),
        roll = law_clamp(u_roll, -1.0, 1.0),
        pedals = law_clamp(pedal, -1.0, 1.0),
        collective = law_clamp(state.u_c, -1.0, 1.0),
    }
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
    if not law_is_finite(w_mps) then w_mps = 0.0 end
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local radar_dist, radar_valid = safe_call(LoGetRadarAltimeter)
    local h_m = agl
    if radar_valid and law_is_finite(radar_dist) then h_m = radar_dist end
    if not law_is_finite(h_m) then h_m = 0.0 end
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

-- Testing aid, sortie 12 design batch U40(b): the collective-step
-- calibration (`law_collective_step_cal`). Armed for this DCS session only
-- when `Scripts\aircraft_layer_collective_step.flag` exists AND renaming it
-- to `...flag.used` succeeds -- the file is spent on reading, so it cannot
-- be left on by accident for the next mission; if the rename fails it is
-- not armed at all. Off by default: no file, no calibration, and the law
-- never sees a `cal_phase`. Same load-time `pcall` posture as the trace
-- flag above.
local collective_step_cal_ok, collective_step_cal_check = pcall(function()
    local path = lfs.writedir() .. "Scripts\\aircraft_layer_collective_step.flag"
    local f = io.open(path, "r")
    if f == nil then
        return false
    end
    f:close()
    return os.rename(path, path .. ".used") == true
end)
local COLLECTIVE_STEP_CAL_ARMED = collective_step_cal_ok and collective_step_cal_check == true

local flight_trace_file = nil

local function flight_trace_log(line)
    if not FLIGHT_TRACE_ENABLED then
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

    -- Logged only, trace-gated (plan, section A: "Logged only... None
    -- of them closes a loop"). `LoGetAccelerationUnits`'s own return
    -- shape is undocumented (`Sim_ControlAPI.md` lists the name with no
    -- args/results); read defensively the same way `LoGetAngularVelocity`
    -- already is, expecting an `{x,y,z}` table -- a wrong guess here
    -- shows up as an always-nil trace field, never a crash.
    if FLIGHT_TRACE_ENABLED then
        local accel_units = safe_call(LoGetAccelerationUnits)
        if type(accel_units) == "table" then
            raw.accel_units_x = accel_units.x
            raw.accel_units_y = accel_units.y
            raw.accel_units_z = accel_units.z
        end
        raw.aoa = safe_call(LoGetAngleOfAttack)
        raw.aoss = safe_call(LoGetAngleOfSideSlip)
        -- LV-1 amendment, section C correction box ("log args 40, 41,
        -- 42 (and 838/839/845) in the flight trace so that flight can
        -- calibrate them") -- read directly here, independent of
        -- `ROTOR_RPM_SOURCE`/`ENGINE_RPM_SOURCE` (both "dummy" until
        -- U9), so a calibration flight sees the real raw values even
        -- while the schedule/guard stay off.
        raw.eng_rpm_40 = safe_call(function() return GetDevice(0):get_argument_value(40) end)
        raw.eng_rpm_41 = safe_call(function() return GetDevice(0):get_argument_value(41) end)
        raw.eng_rpm_838 = safe_call(function() return GetDevice(0):get_argument_value(838) end)
        raw.eng_rpm_839 = safe_call(function() return GetDevice(0):get_argument_value(839) end)
        raw.rotor_rpm_42 = safe_call(function() return GetDevice(0):get_argument_value(42) end)
        raw.rotor_rpm_845 = safe_call(function() return GetDevice(0):get_argument_value(845) end)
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
    return string.format(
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
        -- keeps working. Items 1, 2/C(a), 3(b), 4 respectively.
        .. "break_hold_w=%s u_c_hold=%s s_turn=%s s_h=%s one_way=%s "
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
        .. "k_stick_stay=%s k_stick_fade=%s u_c_lag_s=%s u_c_rate_want=%s "
        -- BL-B150 Stage 2, appended at the END: the nose guard's level
        -- (0 free, 1 lever may not rise, 2 lever eases; `shortfall_src` 16).
        .. "nose_guard=%s",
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
        -- routine early climb acting) was never logged; `measured_ias_kmh` gates three
        -- branches (VRS cap, low-speed pedal regime, break drop) and
        -- every debug pass had to infer it from ground speed.
        tostring(l.dbg_terrain_routine_binding), tostring(l.measured_ias_kmh),
        tostring(l.dbg_break_hold_w), tostring(l.dbg_u_c_hold), tostring(l.dbg_s_turn),
        tostring(l.dbg_s_h), tostring(l.dbg_one_way),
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
        tostring(l.dbg_u_c_lag_s), tostring(l.dbg_u_c_rate_want),
        tostring(l.dbg_nose_guard))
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

-- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 1) --
-- "mode 1 applies desired by stamp", replacing `apply_goal_fields`'s own
-- push-at-receipt shape. Called once every active, non-paused,
-- non-just-took frame (`run_active_frame` below): reads `flight_
-- desired.get()` and applies, via `law_apply_goal`, only the parts whose
-- stamp changed since this module last applied them -- "latest wins" by
-- construction, since a newer numbered request always carries a higher
-- stamp than whatever this module last saw. `measured_true_deg` is this
-- frame's own measured heading (`read_measured()`'s `psi_deg`), reused
-- rather than re-read, for the heading-reference conversion.
local function apply_desired_changes_to_law(measured_true_deg)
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
    if changed then
        fc_law = law_apply_goal(fc_law, goal, fc_limits, flight_profile.ACTIVE)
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
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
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
    local ceiling_positive = fc_pedal_ceiling.positive or profile.pedal_ceiling_seed_positive
    local ceiling_negative = fc_pedal_ceiling.negative or profile.pedal_ceiling_seed_negative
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
        local cur = fc_pedal_ceiling.positive or profile.pedal_ceiling_seed_positive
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
-- `law_update` itself may run this frame, never read by the `just_
-- took`/paused branches, which never call `law_update` at all.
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
    -- so the law's pure functions (which only ever read `measured`,
    -- never the module-level `fc_est` directly) see it. `nil` here
    -- (never a fabricated zero) is each `law_*` function's own cue
    -- that the estimator has not primed yet (`law_init_at_take`/`law_
    -- outputs`'s own fallbacks to the body rate; `law_update`'s own
    -- `or 0.0` on the acceleration fields).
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
    end
    -- Low-speed yaw authority amendment, section A -- `fc_pedal_
    -- ceiling`/`fc_write_bias.pedals`'s own merge into `measured`, the
    -- same spot `measured.lambda` already is, so `law_update` stays
    -- pure (reads only `measured`, never these module locals directly).
    -- Set unconditionally, NOT gated on `fc_est.primed` above -- the
    -- ceiling is seeded from the profile the moment the module loads,
    -- never `nil`, unlike the estimator fields.
    measured.pedal_ceiling_positive = fc_pedal_ceiling.positive
    measured.pedal_ceiling_negative = fc_pedal_ceiling.negative
    measured.write_bias_pedals = fc_write_bias.pedals
    -- M3 (`plans/flight-lift-vector/plan.md`, section E) -- project the
    -- fresh grid into `{d, T}` (along-nose distance, bare-ground ASL
    -- height) pairs, against the CURRENT position and heading (never
    -- the position at compose time): age then only shortens the reach,
    -- it never bends the geometry. `nil` (never an empty table) when
    -- stale, absent, or `asl_valid`/`pos_valid` is false, so `law_
    -- update` stays pure and the toy plant can feed `measured.terrain`
    -- directly.
    --
    -- R1-b (performance-m3.md finding 1): only `law_update` (gated to
    -- `law_hz`, ~30 Hz) ever reads this, but `run_active_frame` itself
    -- runs every DCS frame (~140 Hz) -- projecting unconditionally
    -- threw away ~4.5 of every 5 allocations the same frame they were
    -- built. Gated on the SAME `law_due` test `run_active_frame`'s own
    -- call to `law_update` uses below, so the grid is always fresh on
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
        fc_law = law_init_at_take(
            measured, fc_limits, law_domain(command), seed, flight_profile.ACTIVE)
        -- Testing aid U40(b): every take in an armed session runs one
        -- calibration sequence once settled.
        if COLLECTIVE_STEP_CAL_ARMED then
            fc_law.cal_phase = "settle"
            fc_law.cal_t = 0.0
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
                "flight take t=%.3f origin=%s player_seat=%s source=%s "
                .. "captured p=%s r=%s c=%s y=%s command p=%s r=%s c=%s y=%s args %s",
                t, tostring(fc_take_origin), tostring(seat), tostring(fc_capture_source),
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
        -- uses, so the rate override/break-entry-height/pedal-bias
        -- bookkeeping it sets up is identical either way.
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
        -- the just-seeded rate-override/break bookkeeping above).
        if type(desired_at_take) == "table" then
            fc_applied_stamp_hdg = desired_at_take.stamp_hdg
            fc_applied_stamp_alt = desired_at_take.stamp_alt
            fc_applied_stamp_spd = desired_at_take.stamp_spd
        end
        write_outputs(command_for(law_outputs(fc_law, measured, flight_profile.ACTIVE), t, dt, false), nil)
        return
    end
    apply_desired_changes_to_law(measured.psi_deg)
    -- BL-16 lift-vector law (plan, section A): "the law must not feed
    -- un-primed values... if the estimator is not primed, the law
    -- holds its last outputs / does not act on derivatives." Only
    -- reachable in the first fraction of a second after a mission
    -- start/reset (the estimator runs in every mode, so it is already
    -- warm long before an ordinary take) -- the shapers/integrators
    -- stay frozen this frame; `law_outputs` still reacts to the
    -- current measured attitude against last frame's own target
    -- (never a literally frozen axis value).
    if not fc_est.primed then
        write_outputs(command_for(law_outputs(fc_law, measured, flight_profile.ACTIVE), t, dt, true), dt)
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
    -- true"). `law_update` itself (shapers, integrators, the chain,
    -- every trig call) now runs only when due at `profile.law_hz`, with
    -- its own `dt` = time since `law_update` last actually ran (DCS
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
    -- `law_outputs` below still runs and writes every frame regardless
    -- -- it is only the cheap attitude-feedback combination (`u = T +
    -- k*(target - attitude) - k_d*rate`, no integrator of its own),
    -- never the shapers/chain/trig this fix moves off the per-frame
    -- path, and the per-frame axis write the DCS export hook requires
    -- (`LuaExportBeforeNextFrame`) stays every frame by the user's own
    -- confirmation above.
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
        fc_law = law_update(fc_law, law_dt, measured, fc_limits, flight_profile.ACTIVE)
        fc_law_last_update_t = t
        fc_debug_law_update_count = fc_debug_law_update_count + 1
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
    write_outputs(command_for(law_outputs(fc_law, measured, flight_profile.ACTIVE), t, dt, true), dt)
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
            flight_trace_log(format_trace_line(t, fc_est, raw, fc_law, fc_mode, fc_last_command)
                .. " " .. trace_axis_args() .. " " .. trace_write_bias())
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
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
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

-- The control law's own pure functions, exported for the toy-plant
-- suite (`tests/test_flight_control_law.py`) to call directly -- none
-- of these five reads or writes a module-level local, so a test can
-- drive them with a synthetic state/measured/limits table and no DCS
-- mock at all (the plan's own "as pure functions over a state table
-- so luajit can test them").
M.law_init_at_take = law_init_at_take
M.law_apply_goal = law_apply_goal
M.law_update = law_update
M.law_outputs = law_outputs
M.law_turn_rate_at_bank = law_turn_rate_at_bank
-- LV-2 rework (2026-11-28), added beyond the plan's own text -- exported
-- for the same reason `law_turn_rate_at_bank` above is: a toy-plant test
-- reads the lift length the law itself settled on (from the persisted
-- `dbg_a_f_d`/`dbg_a_r_d`/`dbg_a_u_d` fields) via the SAME formula,
-- rather than re-deriving it by hand.
M.law_lift_length_g = law_lift_length_g
-- LV-3 amendment, section A -- exported for the toy-plant suite's own
-- unit test on the helper itself (`lambda_hover_kmh`/`lambda_forward_
-- kmh` breakpoints, non-finite input).
M.law_lambda = law_lambda
-- "Fly it like the pilot" (2026-11-30) -- exported for the same reason
-- `law_lambda` above is: a direct unit test on each helper itself.
M.law_vff_target = law_vff_target
M.law_pedal_feedforward_rate = law_pedal_feedforward_rate
-- Sortie 12 design batch -- pure helpers, exported for direct tests.
M.law_routine_rate_band = law_routine_rate_band
M.law_routine_sink_cap = law_routine_sink_cap
M.law_power_balance = law_power_balance
M.law_speed_trim_rate = law_speed_trim_rate
-- BL-B150 Stage 1 -- pure helpers, exported for direct tests.
M.law_stick_counter = law_stick_counter
M.law_raise_lag_s = law_raise_lag_s
M.law_lever_follow = law_lever_follow
M.law_pitch_stick = law_pitch_stick
M.law_nose_guard = law_nose_guard
-- Sortie 14 design pass, item 1 -- pure helper, exported for direct tests.
M.law_terrain_rise_rate = law_terrain_rise_rate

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
