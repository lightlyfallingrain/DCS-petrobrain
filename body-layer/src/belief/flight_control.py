"""Mode 1 -- Petrovich flies on the raw cyclic/collective/pedal axes while
the controls are unparked. The control law itself lives in `Export.lua`
(its own flight-control modules); this module is the body-layer side of the
seam.

`FlightControlState` is a read-only mirror of `Export.lua`'s own per-frame
`flight_control` status: measured telemetry, handover diagnostics, the
tolerance bands and the slip-ball readout. Single construction site,
`advance_flight_control_state` (`replace()` never constructs fresh) -- the
same shape `belief.ai_pilot_wheel.ParkedFlightState`/
`advance_parked_flight_state` use. The mode authority ("who has the
controls", one state across park and unpark) is
`belief.flight_authority.FlightAuthorityState.fd_mode`, derived in Lua.

`take_controls`/`release_controls` are the two handover actions, as pure
request *builders* with no `FlightControlState` parameter (root
`CLAUDE.md`, "Behaviour as actions and params"). The voice-take's own
confirm/timeout handshake is `belief.flight_authority`'s ack-matching
against `fd_acks` (one numbered channel carries both handover kinds).
`belief.crew_console.CrewConsole.take_controls`/`release_controls` are the
rule-callable wrappers that supply the live context (`has_controls`/
`on_ground`/IAS/attack-run) these functions need and queue the resulting
wire request (`CrewConsole.flight_control_transition`).

**Mode-1 goal actions (`increment_heading`/`set_heading`/...) are NOT pure
functions here** -- unlike mode 2's `AiPilotWheelGoal`/rotation mechanism,
mode 1's wire carries every goal field in one message with no shared
physical button to arbitrate over (no rotation needed), so each
`CrewConsole.axes_*` method builds its own `FlightControlGoalRequest`
directly and the one-shot field it sets is applied by `body.py`'s
`_apply_flight_requests`. `clamp_altitude`/`clamp_speed` below are the one
piece of that shared logic worth a pure function (the clamps every
altitude/speed action needs identically)."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Final, Literal

import tuning
from aircraft_client import AircraftLayerClient
from belief.effector_registry import aircraft_key

AltitudeRef = Literal["agl", "baro"]
#: A hover slide's direction, on the nose (BL-B144).
HoverDirection = Literal["left", "right", "forward", "back"]
HOVER_DIRECTIONS: Final[tuple[str, ...]] = ("left", "right", "forward", "back")

#: At takeover, |bank| under this holds heading; at or above it, the
#: turn in progress continues (user's rule: "<5 deg bank gets level
#: flight"). Sent to `Export.lua` in
#: every message's `limits` -- it is the one value the takeover-mode
#: snapshot needs, computed there rather than here (the live bank angle
#: at the instant of take is a Lua-side read, not a body-layer one).
TAKEOVER_LEVEL_BANK_DEG: Final[float] = tuning.real(
    "belief.flight_control.TAKEOVER_LEVEL_BANK_DEG",
    5.0,
    lo=0.0,
    hi=45.0,
    status="agreed-guess",
)

#: The one effective floor mode 1 holds above bare ground, lowered only
#: by an AGL height the pilot explicitly commanded (the AGL goal itself,
#: when it is lower -- `Export.lua`'s own `flight_control.lua`). User's
#: rule: "one floor is better, use 50 m" -- a single ordinary-flight floor,
#: no separate break floor.
FLOOR_AGL_M: Final[float] = tuning.real(
    "belief.flight_control.FLOOR_AGL_M",
    50.0,
    lo=0.0,
    hi=500.0,
    status="agreed-guess",
)

#: No minimum IAS: there is no takeover refusal/self-release on low speed
#: and no commanded-speed floor (user's rule: "Any speed. What does not
#: work, I will bring back and we fix"). What protects low speed is
#: `Export.lua`'s own gain schedule (`flight_profile.lua`'s
#: `schedule_gain_min`), not a wire value.

#: The ceiling `set_speed`/`step_speed`/`set_speed_max` clamp to -- mode
#: 2's own Q5 ceiling (280 km/h), reused as a judgement call the same way
#: `belief.ai_pilot_wheel.AI_PILOT_ALTITUDE_RADAR_CAP_AGL_M`'s docstring
#: already reuses a mode-2 figure elsewhere. Declared fresh here (not
#: imported from a mode-2 module) since that module does not declare it
#: either.
MAX_IAS_KMH: Final[float] = tuning.real(
    "belief.flight_control.MAX_IAS_KMH",
    280.0,
    lo=100.0,
    hi=500.0,
    status="judgement",
)

#: BL-21 stage 3, point 5: the wire's own `max_ias_kmh` field (consumed
#: by `Export.lua`'s law, `flight_control_limits` below), keyed by DCS
#: type name, its "Mi-24P" default deliberately mirroring `MAX_IAS_KMH`
#: above (kept separate, bare, for `clamp_speed`'s own type-agnostic
#: Python-side pre-clamp) rather than importing it, so the two can
#: never silently diverge unseen. An aircraft with no entry (including
#: one not yet latched) gets that same "Mi-24P" value, never a
#: guessed-at number -- `_by_type` below is the one place every
#: per-type limit table in this module resolves that fallback.
MAX_IAS_KMH_BY_TYPE: Final[dict[str, float]] = tuning.table(
    "belief.flight_control.MAX_IAS_KMH_BY_TYPE",
    # "Mi-8MT": the flown ceiling, not the manual's own top speed (250,
    # plan.md's Limits table) -- lowered by review (BL-21 stage 3, point
    # 2) once the bench showed a goal at or above the retreating-blade-
    # stall line (`RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE` 250 minus its
    # 20 km/h margin, 230) pulls the collective down without end, with
    # no recovery, at every response variant and under either cyclic
    # law; 229 still ran away, 226 held height to within 0.3 m. 220
    # keeps a 10 km/h margin below the line -- this is the one bound
    # `speed_goal_bounded` applies to every goal source every step
    # (`step_references`, `init_at_take`), so a goal commanded above it,
    # or a speed already flown above it at the take, is pulled back the
    # same way.
    # "SA342": just above the fastest trim flown (177).
    {"Mi-24P": 280.0, "Mi-8MT": 220.0, "SA342": 180.0},
    lo=100.0,
    hi=500.0,
    status="judgement",
)

#: The bank for a commanded continuous turn ("turn left/right")
#: and for the heading channel's own rate-limit while converging to a
#: spoken heading -- `Export.lua`'s `law_turn_rate_at_bank(this, V_t)`
#: is the turn rate either channel's shaper rate-limits to. 20 deg is
#: the reference manoeuvre's own bank ("20° bank turns both ways"),
#: reused as a judgement call rather than measured for this purpose.
MAX_TURN_BANK_DEG: Final[float] = tuning.real(
    "belief.flight_control.MAX_TURN_BANK_DEG",
    20.0,
    lo=5.0,
    hi=45.0,
    status="judgement",
)

#: BL-21 stage 3, point 6: the wire's own `max_turn_bank_deg` (consumed
#: by the continuous law's own bank solve), keyed by DCS type name like
#: `MAX_IAS_KMH_BY_TYPE` above -- "Mi-24P" kept equal to `MAX_TURN_BANK_
#: DEG` (unchanged) so the two never silently diverge; "Mi-8MT" lowered
#: to 22 (flown at that bank with a 23.5 deg peak), the owner's own
#: figure for normal turns on this aircraft ("Mi-8 could aim for 20-25
#: degree bank in normal turns") -- a flown choice, not a measurement.
#: "SA342": the owner's nimble scout, about 30 deg; its break banks no further.
MAX_TURN_BANK_DEG_BY_TYPE: Final[dict[str, float]] = tuning.table(
    "belief.flight_control.MAX_TURN_BANK_DEG_BY_TYPE",
    {"Mi-24P": 20.0, "Mi-8MT": 22.0, "SA342": 30.0},
    lo=5.0,
    hi=45.0,
    status="judgement",
)

#: No climb-rate limit (user's rule: "no number limit, limit comes from
#: available power"). A power governor inside `Export.lua`'s law bounds it
#: (`w_ref_lead_max_mps`, a `flight_profile.lua` loop constant, never
#: wire-carried); the VRS guard (below 50 km/h) is wire-carried below.

#: Tolerance band for the speed channel: what "good enough" means as a
#: fraction of the commanded IAS, used by `Export.lua` only for the status
#: feed's `in_band_speed` and the settle test before a Trimmer press --
#: never a deadband.
SPEED_BAND_FRAC: Final[float] = tuning.fraction(
    "belief.flight_control.SPEED_BAND_FRAC", 0.10, status="judgement"
)
#: Tolerance band for the altitude channel, as a fraction of the
#: commanded altitude -- see `ALT_BAND_MIN_M` for the floor that
#: applies alongside it at low altitude. Status-feed only, never a
#: deadband.
ALT_BAND_FRAC: Final[float] = tuning.fraction(
    "belief.flight_control.ALT_BAND_FRAC", 0.10, status="judgement"
)
#: The floor `ALT_BAND_FRAC` is clamped above, so a low-altitude hold
#: is not held to an unrealistically tight absolute band (50 m AGL is not
#: held to ±5 m -- 10 m clears that bar, 5 m would not).
ALT_BAND_MIN_M: Final[float] = tuning.real(
    "belief.flight_control.ALT_BAND_MIN_M",
    10.0,
    lo=1.0,
    hi=50.0,
    status="judgement",
)
#: Tolerance band for the turn-rate channel, as a fraction of the
#: commanded turn rate. Not read by any body-layer action (the bands feed
#: only the status field and the settle test).
TURN_RATE_BAND_FRAC: Final[float] = tuning.fraction(
    "belief.flight_control.TURN_RATE_BAND_FRAC", 0.10, status="judgement"
)
#: No natural "10%" reading for a heading -- 5° is a judgement default.
HEADING_BAND_DEG: Final[float] = tuning.real(
    "belief.flight_control.HEADING_BAND_DEG",
    5.0,
    lo=1.0,
    hi=30.0,
    status="judgement",
)

#: The lease: Lua takes at an unpark only if body-layer has re-sent
#: `arm` within this many seconds (a safety margin; keep it at or below
#: 10 s, the ceiling `Export.lua` and the HTTP layer also enforce, or the
#: whole flight-control message is rejected at the wire). About three
#: missed ~1 Hz polls, closing the park-then-unpark escape route a
#: same-frame unpark take would otherwise remove from a dead Petrobrain
#: (this is what keeps the *armed* escape open). `hi` is deliberately
#: narrow: this value is itself a safety margin, not an ordinary
#: flight-behaviour knob, and
#: must stay at or below `Export.lua`'s own `FC_LIMIT_BOUNDS.arm_
#: lease_s` and the HTTP layer's `_FLIGHT_CONTROL_LIMITS_BOUNDS` (both
#: 10.0) -- a user override above either would be silently rejected
#: whole-message at the wire rather than applied.
ARM_LEASE_S: Final[float] = tuning.real(
    "belief.flight_control.ARM_LEASE_S",
    3.0,
    lo=0.5,
    hi=10.0,
    status="judgement",
)

#: "Slow down"/"speed up"'s own step size -- judgement call; mode 2's
#: wheel step is ~50 km/h. Revisit after flight.
SPEED_STEP_KMH: Final[float] = tuning.real(
    "belief.flight_control.SPEED_STEP_KMH",
    20.0,
    lo=1.0,
    hi=100.0,
    status="judgement",
)

#: How long a take request waits for `Export.lua`'s own ack (`fd_acks`)
#: before giving up, kept at least one poll plus `Export.lua`'s own push cadence
#: above `belief.flight_authority.FLIGHT_REQUEST_ACCEPT_WINDOW_S`, the
#: Lua-side half of the same deadline pair
#: (`test_handover_ack_timeout_exceeds_accept_window_with_margin` pins
#: the inequality). Judgement call -- this one bounds a network round
#: trip (voice command -> HTTP POST -> the next `GET /flight_desired/
#: latest` poll). 3.0 bounds two body-layer polls: the request is applied
#: within one Lua frame, but is only read back on body-layer's next ~1 Hz
#: poll after that, occasionally two.
HANDOVER_ACK_TIMEOUT_S: Final[float] = tuning.real(
    "belief.flight_control.HANDOVER_ACK_TIMEOUT_S",
    3.0,
    lo=0.5,
    hi=30.0,
    status="judgement",
)

#: At or above this IAS, the same collective-rate guard caps a further
#: increase, to stay clear of retreating blade stall. Not lower: 230 km/h
#: is well within operating range (user's rule,
#: `docs/acceptance/2026-11-27-sortie-feedback.md`). Based on the DCS
#: Mi-24P V_NE table (`aircraft-layer/research/2026-11-27-mi24p-rotor-
#: engine-limits.md`): V_NE is altitude- and weight-dependent, but this field
#: is a single number sent once as part of `flight_control_limits()`,
#: with no altitude/weight channel of its own. Set flat to 335 km/h --
#: the normal-weight (<= 11 200 kg) V_NE up to 1 000 m barometric --
#: rather than plumbing altitude through this wire field: Petrovich's
#: operating band is 50-800 m AGL normal, 1-2 km rare, which the 335 figure
#: covers exactly at the low end and still only overstates by 15 km/h
#: at the top of the "rare" band (320 km/h at 1 000-2 000 m) -- a
#: smaller error than the guard's own 20 km/h margin already carries.
#: Weight is unknown to this module, so the normal-weight column is
#: used unconditionally (a heavier aircraft's true V_NE is lower; this
#: guard would not catch that case, same posture as every other
#: feedback-only guard).
RETREATING_BLADE_STALL_IAS_KMH: Final[float] = tuning.real(
    "belief.flight_control.RETREATING_BLADE_STALL_IAS_KMH",
    335.0,
    lo=100.0,
    hi=400.0,
    status="derived",
)

#: BL-21 stage 3, point 5: per-type (same posture as `MAX_IAS_KMH_BY_
#: TYPE` above, including the "Mi-24P" fallback for an unrecognised or
#: not-yet-latched type and the deliberate, non-imported mirroring of
#: the bare constant's own default).
RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE: Final[dict[str, float]] = tuning.table(
    "belief.flight_control.RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE",
    # "Mi-8MT": the manual gives no separate stall figure -- plan.md's
    # Limits table carries it at the top-speed bound itself (250),
    # stage 2f review point 5.
    # "SA342": keeps the law's own line (20 km/h under it) 10 km/h above
    # the top speed; not flown.
    {"Mi-24P": 335.0, "Mi-8MT": 250.0, "SA342": 210.0},
    lo=100.0,
    hi=400.0,
    status="derived",
)

#: Below this IAS, vortex ring state risk caps the descent rate (every
#: mode-1 state, not only a break). The user's number: "helicopters are prone to Vortex Ring State at slow speeds.
#: When speed is < 50 km/h, limit descent rate..." Not per-type (BL-21
#: stage 3, U4): the Mi-8's own breakpoint is the same 50 km/h, only its
#: two descent-rate ceilings below differ.
VRS_IAS_THRESHOLD_KMH: Final[float] = tuning.real(
    "belief.flight_control.VRS_IAS_THRESHOLD_KMH",
    50.0,
    lo=20.0,
    hi=100.0,
    status="agreed-guess",
)

#: The descent-rate ceiling below `VRS_IAS_THRESHOLD_KMH`. The user's
#: number, explicitly "configurable": "limit descent rate to 4 m/s."
VRS_MAX_DESCENT_MPS: Final[float] = tuning.real(
    "belief.flight_control.VRS_MAX_DESCENT_MPS",
    4.0,
    lo=1.0,
    hi=10.0,
    status="agreed-guess",
)

#: BL-21 stage 3, point 5: per-type, same posture as `MAX_IAS_KMH_BY_
#: TYPE` above.
VRS_MAX_DESCENT_MPS_BY_TYPE: Final[dict[str, float]] = tuning.table(
    "belief.flight_control.VRS_MAX_DESCENT_MPS_BY_TYPE",
    # "Mi-8MT": U4's own number ("1.5 m/s in the hover rising to 3 m/s
    # at 50 km/h"), stage 2f review point 5.
    # "SA342": the Mi-8's, unmeasured.
    {"Mi-24P": 4.0, "Mi-8MT": 3.0, "SA342": 3.0},
    lo=1.0,
    hi=10.0,
    status="agreed-guess",
)

#: The vortex-ring descent-rate ceiling at 0 km/h IAS, m/s: higher lets him sink faster in a slow descent or the hover; 2 rises linearly to `VRS_MAX_DESCENT_MPS` at `VRS_IAS_THRESHOLD_KMH`.
#: The user's number: "4 m/s should be safe down to 25 km/h, 2 m/s between 0-25 km/h. You can
#: make it a gradual transition." The law tapers over 0 to `VRS_IAS_THRESHOLD_KMH`
#: (`flight_law_one.lua`, the height plan's sink bound).
VRS_TIGHT_MAX_DESCENT_MPS: Final[float] = tuning.real(
    "belief.flight_control.VRS_TIGHT_MAX_DESCENT_MPS",
    2.0,
    lo=0.5,
    hi=10.0,
    status="agreed-guess",
)

#: BL-21 stage 3, point 5: per-type, same posture as `MAX_IAS_KMH_BY_
#: TYPE` above.
VRS_TIGHT_MAX_DESCENT_MPS_BY_TYPE: Final[dict[str, float]] = tuning.table(
    "belief.flight_control.VRS_TIGHT_MAX_DESCENT_MPS_BY_TYPE",
    # "Mi-8MT": U4's own number, the hover end of the same ramp as
    # `VRS_MAX_DESCENT_MPS_BY_TYPE` above.
    {"Mi-24P": 2.0, "Mi-8MT": 1.5, "SA342": 1.5},
    lo=0.5,
    hi=10.0,
    status="agreed-guess",
)


#: BL-21 stage 3, point 5: one entry's value for `aircraft_type`, or the
#: "Mi-24P" entry for any type the table has no entry for -- including
#: `None` (not yet latched) and an aircraft this project has never heard
#: of. An unrecognised aircraft flies exactly as the Mi-24P always has,
#: never a guessed-at number.
def _by_type(table: dict[str, float], aircraft_type: str | None) -> float:
    key = aircraft_key(aircraft_type) if aircraft_type is not None else None
    if key is not None and key in table:
        return table[key]
    return table["Mi-24P"]


@dataclass(frozen=True)
class FlightControlGoalRequest:
    """One `set`-kind wire request's worth of fields, built by a
    `CrewConsole.axes_*` action and carried by the one-shot `flight_
    control_goal_transition` field until `body.py`'s `_apply_flight_
    requests` sends it on the numbered `flight` channel. Every field `None` means
    "omit it" on the wire (`Export.lua`'s own "a null field means keep
    yours").

    `turn_rate_deg_s` is the signed rate
    override the break actions carry alongside `heading_deg` -- never
    meaningful alone, since a rate with no heading target is nothing to
    rate-limit. `None` means "use the ordinary `max_turn_bank_deg`-
    derived rate," the same "omit = keep the default" convention every
    other field here has."""

    heading_deg: float | None = None
    turn: Literal[-1, 0, 1] | None = None
    level_off: bool = False
    altitude_m: float | None = None
    altitude_ref: AltitudeRef | None = None
    ias_kmh: float | None = None
    turn_rate_deg_s: float | None = None
    #: The hover part (BL-B144, mode 1 at hover): `hover_h` a slide
    #: direction on the nose (`left`/`right`/`forward`/`back`, at
    #: `hover_kmh` over the ground) or `hold` (come to rest, keep the spot);
    #: `hover_v` `up`/`down` at `hover_mps`, a move down ending by itself at
    #: `hover_stop_m` AGL when given.
    hover_h: HoverDirection | Literal["hold"] | None = None
    hover_kmh: float | None = None
    hover_v: Literal["up", "down"] | None = None
    hover_mps: float | None = None
    hover_stop_m: float | None = None


@dataclass(frozen=True)
class FlightControlState:
    """Petrovich's belief about mode 1's own diagnostics -- a read-only
    mirror of `Export.lua`'s per-frame `flight_control` status line.

    No handover phase lives here (the mode authority is
    `belief.flight_authority.FlightAuthorityState.fd_mode`, derived in
    Lua), and no commanded-value mirror (the commanded heading/altitude/
    speed is `FlightAuthorityState`'s own desired-state fields). The
    voice-take confirm/timeout handshake is `belief.flight_authority`'s
    ack-matching against `fd_acks` (`PendingTake`/`resolve_pending_take`).

    What this holds is genuinely mode-1-specific and has no other home:
    measured telemetry (`measured_heading`/`measured_altitude`/
    `measured_speed`/`measured_ground_speed`, the fallback "current"
    value `_axes_current_*` reads when `FlightAuthorityState` has
    nothing yet), the handover-diagnostics fields (`lua_mode`/`lua_
    take_origin`/`lua_release_reason`/`lua_refuse_cause`/`lua_takeover_
    mode`), the tolerance bands (`in_band_*`, no body-layer consumer),
    and the slip-ball calibration readout (`aircraft-layer/research/
    2026-11-20-slip-ball-recon.md`, not read by any action or by `K_beta`,
    unmeasured sign/scale)."""

    measured_heading: float | None = None
    measured_altitude: float | None = None
    measured_speed: float | None = None
    #: Horizontal ground speed (km/h), mirrored from `fc_est_v_g` (m/s, the estimator's own
    #: shadow field, `aircraft-layer/src/schema/flight_control.py`), not indicated airspeed --
    #: `measured_speed` above is IAS (`measured_ias_mps * 3.6`), which diverges from ground
    #: speed under wind. `belief.flight_authority.decide_pedal_binding_speech` gates on this
    #: field, not `measured_speed`, because the hover boundary it compares against
    #: (`PEDAL_BINDING_SPEECH_MAX_KMH`, mirroring `flight_profile.lua`'s `lambda_hover_kmh`) is
    #: itself a ground-speed boundary -- a hover with a meaningful headwind would otherwise read
    #: a materially higher IAS than ground speed and stay silent while genuinely stationary over
    #: the ground with the pedal pinned, the opposite of what the gate is for.
    measured_ground_speed: float | None = None
    lua_mode: str | None = None
    lua_take_origin: str | None = None
    lua_release_reason: str | None = None
    lua_refuse_cause: str | None = None
    lua_takeover_mode: str | None = None
    in_band_heading: bool | None = None
    in_band_altitude: bool | None = None
    in_band_speed: bool | None = None
    slip_ball_pilot_raw: float | None = None
    slip_ball_operator_raw: float | None = None
    slip_ball_lo_api: float | None = None
    #: Mirrors `Export.lua`'s own `fc_reset_epoch` echo -- a diagnostic
    #: only (the staleness floor is `flight_desired`'s own
    #: `fd_epoch`/`fd_last_seq`).
    lua_reset_epoch: int | None = None
    #: Low-speed yaw authority -- mirrors `Export.lua`'s
    #: `fc_pedal_binding`, the one law's speed-up for control. `belief.flight_
    #: authority.decide_pedal_binding_speech` watches this field's own
    #: rising edge for the "Unable to maintain hover." line.
    pedal_binding: bool | None = None
    #: Mirrors `Export.lua`'s `fc_ped_margin_blocked`: whether the right
    #: pedal has been pinned at or under its margin for a moment
    #: while he is not climbing. `rules.actions._param_pedal_margin_blocked`
    #: reads this for the rule's own synchronous refusal of "move up".
    ped_margin_blocked: bool | None = None
    #: Mirrors `Export.lua`'s `fc_ped_notice_n`: how many times a move
    #: up already running has been told it cannot climb on the right
    #: pedal left -- once per accepted "move up", not once per frame it
    #: stays stuck. `belief.flight_authority.ped_notice_edge` watches
    #: this count move.
    ped_notice_n: int | None = None


def _as_optional_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_optional_ground_speed_kmh(value: object) -> float | None:
    """`fc_est_v_g` is m/s; this field is km/h, matching `measured_speed`'s own unit and
    `PEDAL_BINDING_SPEECH_MAX_KMH`'s. Finite-checked at the boundary (root `CLAUDE.md`'s
    standing rule) -- unlike `_as_optional_float` above, which this module's other fields still
    use unguarded (a pre-existing gap, out of scope for this fix)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value) * 3.6
    if not math.isfinite(result):
        return None
    return result


def _as_optional_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _as_optional_bool(value: object) -> bool | None:
    if not isinstance(value, bool):
        return None
    return value


def advance_flight_control_state(
    state: FlightControlState, client: AircraftLayerClient
) -> FlightControlState:
    """Advances `state` from the aircraft layer's `GET /flight_control/
    latest` feed, once per poll -- same "replace wholesale, never
    mutate, a `None` sample leaves `state` unchanged" shape `belief.
    ai_pilot_wheel.advance_parked_flight_state` already uses. Every
    field on `state` is a `lua_*`/`measured_*`/`in_band_*`/slip-ball
    mirror -- nothing on this dataclass is body-layer's own authoritative
    state."""
    sample = client.get_flight_control_latest()
    if sample is None:
        return state
    return replace(
        state,
        measured_heading=_as_optional_float(sample.get("fc_measured_heading")),
        measured_altitude=_as_optional_float(sample.get("fc_measured_altitude")),
        measured_speed=_as_optional_float(sample.get("fc_measured_speed")),
        measured_ground_speed=_as_optional_ground_speed_kmh(sample.get("fc_est_v_g")),
        lua_mode=sample.get("fc_mode")
        if isinstance(sample.get("fc_mode"), str)
        else None,
        lua_take_origin=(
            sample.get("fc_take_origin")
            if isinstance(sample.get("fc_take_origin"), str)
            else None
        ),
        lua_release_reason=(
            sample.get("fc_release_reason")
            if isinstance(sample.get("fc_release_reason"), str)
            else None
        ),
        lua_refuse_cause=(
            sample.get("fc_refuse_cause")
            if isinstance(sample.get("fc_refuse_cause"), str)
            else None
        ),
        lua_takeover_mode=(
            sample.get("fc_takeover_mode")
            if isinstance(sample.get("fc_takeover_mode"), str)
            else None
        ),
        in_band_heading=_as_optional_bool(sample.get("fc_in_band_heading")),
        in_band_altitude=_as_optional_bool(sample.get("fc_in_band_altitude")),
        in_band_speed=_as_optional_bool(sample.get("fc_in_band_speed")),
        slip_ball_pilot_raw=_as_optional_float(sample.get("fc_slip_ball_pilot_raw")),
        slip_ball_operator_raw=_as_optional_float(
            sample.get("fc_slip_ball_operator_raw")
        ),
        slip_ball_lo_api=_as_optional_float(sample.get("fc_slip_ball_lo_api")),
        lua_reset_epoch=_as_optional_int(sample.get("fc_reset_epoch")),
        pedal_binding=_as_optional_bool(sample.get("fc_pedal_binding")),
        ped_margin_blocked=_as_optional_bool(sample.get("fc_ped_margin_blocked")),
        ped_notice_n=_as_optional_int(sample.get("fc_ped_notice_n")),
    )


def take_controls(
    *,
    overlay_flying: bool,
    on_ground: bool,
    attack_run_engaged: bool,
) -> dict[str, object]:
    """`flight.take_controls` -- a pure request builder with no state of
    its own (the voice-take confirm/timeout handshake is
    `belief.flight_authority.PendingTake`/`resolve_pending_take`, driven
    by the numbered channel's own `fd_acks`). `overlay_flying` wins first
    (user's rule: "'you have controls' is no-op, say nothing" -- not an
    error, `acted=False` only). The two refusals that follow are in a
    fixed order; neither is more authoritative than the other, the order
    is simply deterministic. A take is accepted at any airspeed.

    On success: `{"ok": True, "acted": True}` -- the caller
    (`CrewConsole.take_controls`) queues the wire `take` request and
    holds the confirmation text until it is acked."""
    if overlay_flying:
        return {"ok": True, "acted": False}
    if on_ground:
        return {"ok": False, "reason": "ON_GROUND"}
    if attack_run_engaged:
        return {"ok": False, "reason": "ATTACK_RUN_ENGAGED"}
    return {"ok": True, "acted": True}


def release_controls(*, overlay_flying: bool, flying_axes: bool) -> dict[str, object]:
    """`flight.release_controls` -- a pure request builder. `flying_axes`
    is the caller's `flight_authority_state.fd_mode in ("taking", "m1")`,
    the one mode authority. `overlay_flying` (user's rule: *"respond
    'unable' when in AI overlay mode. Don't remember, Player will
    handle."*) raises unable `AI_OVERLAY` -- nothing here is remembered;
    the next unpark still takes regardless of this call. `acted=False` (silent, the player
    already has the controls) only when `flying_axes` is already
    `False`."""
    if overlay_flying:
        return {"ok": False, "reason": "AI_OVERLAY"}
    if flying_axes:
        return {"ok": True, "acted": True}
    return {"ok": True, "acted": False}


def clamp_altitude(m: float, ref: AltitudeRef) -> float:
    """No AGL floor clamp here (user's rule: "allow player to command any
    altitude and then accept it"). An AGL goal is clamped only to `>= 0`
    (a negative height is not an altitude); the floor itself
    (`FLOOR_AGL_M`) is applied inside `Export.lua`'s law, against the
    goal, never here. A barometric target passes through unclamped."""
    if ref == "agl" and m < 0.0:
        return 0.0
    return m


def max_ias_kmh_for(aircraft_type: str | None) -> float:
    """The speed ceiling `clamp_speed`/the mode-1 axes commands apply for
    `aircraft_type` -- `MAX_IAS_KMH_BY_TYPE`'s own per-type number, or the
    Mi-24P's (== `MAX_IAS_KMH`) for `None`/an unrecognised type, the same
    fallback `_by_type` resolves everywhere else in this module."""
    return _by_type(MAX_IAS_KMH_BY_TYPE, aircraft_type)


def clamp_speed(kmh: float, aircraft_type: str | None = None) -> float:
    """The `set_speed`/`step_speed` clamp: `[0, max_ias_kmh_for(aircraft_
    type)]` (review, BL-21 stage 3: a Mi-8 goal above 220 was silently
    pulled back in `Export.lua` while the spoken read-back and `is_max`
    still used the type-agnostic `MAX_IAS_KMH`/280 -- every caller should
    now pass the latched type), never a floor above the commanded value."""
    return max(0.0, min(max_ias_kmh_for(aircraft_type), kmh))


def flight_control_limits(
    on_ground_agl_threshold_m: float, aircraft_type: str | None = None
) -> dict[str, float]:
    """The `limits` bundle sent in every `flight_control` wire message --
    `on_ground_agl_threshold_m` is `belief.crew_console.
    ON_GROUND_AGL_THRESHOLD_M`, reused rather than re-declared; passed in
    by the caller (`body.py`) rather than imported here, since
    `belief.crew_console` imports *this* module for `FlightControlState`
    and the reverse import would cycle. **No bank limit and no minimum
    IAS on the wire** (user's rule: no bank limit) -- absent, not
    widened, so a consumer never finds a number that means nothing.

    `aircraft_type` (BL-21 stage 3, point 5) is the latched DCS type name
    (`belief.aircraft_config.AircraftConfig.type_name`), or `None` before
    one has latched -- `_by_type` resolves either to the Mi-24P's own
    values for the limits a type can override (top speed, blade stall,
    VRS sink, tight-sink, and the turn bank limit). The wire field names
    are unchanged; only which aircraft's number fills each one differs."""
    return {
        "takeover_level_bank_deg": TAKEOVER_LEVEL_BANK_DEG,
        "floor_agl_m": FLOOR_AGL_M,
        "max_ias_kmh": _by_type(MAX_IAS_KMH_BY_TYPE, aircraft_type),
        "on_ground_agl_threshold_m": on_ground_agl_threshold_m,
        "arm_lease_s": ARM_LEASE_S,
        # The shaper's own rate limits and the tolerance bands, read by
        # `Export.lua`'s control law, never acted on here.
        "max_turn_bank_deg": _by_type(MAX_TURN_BANK_DEG_BY_TYPE, aircraft_type),
        "speed_band_frac": SPEED_BAND_FRAC,
        "alt_band_frac": ALT_BAND_FRAC,
        "alt_band_min_m": ALT_BAND_MIN_M,
        "turn_rate_band_frac": TURN_RATE_BAND_FRAC,
        "heading_band_deg": HEADING_BAND_DEG,
        # Mode-1 batch additions -- the retreating-blade-stall IAS and
        # the VRS descent-rate cap, read by `Export.lua`'s law, never
        # acted on here.
        "retreating_blade_stall_ias_kmh": _by_type(
            RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE, aircraft_type
        ),
        "vrs_ias_threshold_kmh": VRS_IAS_THRESHOLD_KMH,
        "vrs_max_descent_mps": _by_type(VRS_MAX_DESCENT_MPS_BY_TYPE, aircraft_type),
        # The VRS cap's ceiling at 0 km/h, read by `Export.lua`'s law,
        # never acted on here.
        "vrs_tight_max_descent_mps": _by_type(
            VRS_TIGHT_MAX_DESCENT_MPS_BY_TYPE, aircraft_type
        ),
    }


def goal_request_fields(request: FlightControlGoalRequest) -> dict[str, Any]:
    """The `goal` object's own fields for the wire -- `level_off=False`
    (the dataclass default, "nothing to say about it") omits the field
    entirely rather than sending a meaningless `false` (`Export.lua`
    only ever checks `level_off == true`)."""
    fields: dict[str, Any] = {}
    if request.heading_deg is not None:
        fields["heading_deg"] = request.heading_deg
    if request.turn is not None:
        fields["turn"] = request.turn
    if request.level_off:
        fields["level_off"] = True
    if request.altitude_m is not None:
        fields["alt_m"] = request.altitude_m
    if request.altitude_ref is not None:
        fields["alt_ref"] = request.altitude_ref
    if request.ias_kmh is not None:
        fields["ias_kmh"] = request.ias_kmh
    if request.turn_rate_deg_s is not None:
        fields["turn_rate_deg_s"] = request.turn_rate_deg_s
    for name in ("hover_h", "hover_kmh", "hover_v", "hover_mps", "hover_stop_m"):
        value = getattr(request, name)
        if value is not None:
            fields[name] = value
    return fields
