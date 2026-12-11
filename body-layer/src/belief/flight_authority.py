"""BL-16 (`plans/flight-desired-state/plan.md`, Stages 1-2) -- the body-
layer mirror of `Export.lua`'s `flight_desired` module: one desired
flight state and one mode authority (`fd_mode`), derived in Lua, never
here. `FlightAuthorityState` (single construction site, `advance_flight_
authority`) is a pure read-only mirror of `GET /flight_desired/latest`,
same "replace wholesale, never mutate, a missing sample leaves state
unchanged" shape `belief.ai_pilot_wheel.advance_parked_flight_state`/
`belief.flight_control.advance_flight_control_state` already use.

**Stage 1**: logged on the flight-control status line, read by nothing
else. **Stage 2**: `CrewConsole.flight_mode()`/`current_crew_state()`'s
`has_controls`/`held_*` read this mirror instead of `ParkedFlightState.
parked_active`/`FlightControlState.phase` (section 2 of the plan: "Lua
derives the mode every frame; nothing sets it directly" -- body-layer
never states the mode, it only reads what Lua already decided).
`decide_flight_speech` is the one place a forced loss of the stick
(`fd_mode` moving to `"off"` for a cause that is not the player's own
"I have controls"/a mission stop/a body-layer reset) becomes the urgent
"You have controls!" line -- everything else about a mode change stays
silent (U5/E8). It speaks only on a mode-authority edge (`fd_mode_n`
incrementing); request-level acks/refusals are Stage 3's own one
channel, not built here."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Final

import tuning
from aircraft_client import AircraftLayerClient
from belief.flight_control import (
    HANDOVER_ACK_TIMEOUT_S,
    MAX_IAS_KMH,
    FlightControlState,
    clamp_altitude,
    clamp_speed,
)
from belief.speech import render_unable

#: How old a `flight` request may be when `Export.lua` applies it (BL-16
#: Stage 3, `plans/flight-desired-state/plan.md`, section 3a) -- must
#: stay at least one body-layer poll plus `Export.lua`'s own push cadence below
#: `belief.flight_control.HANDOVER_ACK_TIMEOUT_S`, which bounds the
#: whole round trip this deadline is the Lua-side half of
#: (`test_handover_ack_timeout_exceeds_accept_window_with_margin` pins
#: `HANDOVER_ACK_TIMEOUT_S >= FLIGHT_REQUEST_ACCEPT_WINDOW_S + 1.0 +
#: 0.2`). A request is carried as `until = send time + this window`;
#: `Export.lua` refuses it stale once its own model-time clock passes
#: that deadline.
FLIGHT_REQUEST_ACCEPT_WINDOW_S: Final[float] = tuning.real(
    "belief.flight_authority.FLIGHT_REQUEST_ACCEPT_WINDOW_S",
    1.5,
    lo=0.5,
    hi=10.0,
    status="judgement",
)

#: `fd_mode_cause` values that mean the player (or a system reset) let
#: go on purpose -- none of these get the urgent line, because nothing
#: was taken from him without warning (E8's own "losing the stick is
#: urgent; a mode change the player caused is silent").
_SILENT_OFF_CAUSES: frozenset[str] = frozenset({"release", "stop", "reset"})

#: Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29.md`,
#: defect 3), **lowered 80.0 -> 25.0 on review** (review-2026-11-29.md
#: required fix 1; user, verbatim, mid-review: "'Unable to maintain
#: hover', Silent above 80 km/h -> make it silent above 25 km/h"): the
#: ground speed above which `decide_pedal_binding_speech` stays silent
#: on a `pedal_binding` rising edge -- the sortie spoke "Unable to
#: maintain hover." twice at ~188 km/h cruise, a regime the low-speed
#: yaw authority amendment was never meant to run in (user: "3 -
#: nothing" when asked what Petrovich should say at the pedal stop at
#: cruise). This is the **hover** boundary, not the forward-law
#: boundary the old 80.0 value mirrored -- `flight_profile.lua`'s own
#: `lambda_hover_kmh` (25.0) is the Lua-side constant that actually
#: names it, and `BL-B144`'s own spec text agrees ("Hover state is
#: ground speed < 25 km/h," `body-layer/ROADMAP/BL-B144.md`). Compared
#: against `FlightControlState.measured_ground_speed` (km/h, mirrored
#: from `fc_est_v_g`), not `measured_speed` (IAS) -- see that field's
#: own docstring for why IAS is the wrong quantity at a threshold this
#: tight against the hover boundary.
PEDAL_BINDING_SPEECH_MAX_KMH: Final[float] = tuning.real(
    "belief.flight_authority.PEDAL_BINDING_SPEECH_MAX_KMH",
    25.0,
    lo=20.0,
    hi=150.0,
    status="judgement",
)


#: How many km/h above the speed limit (`MAX_IAS_KMH`, 280 km/h by default)
#: you must be flying when you hand him the controls for him to tell you the
#: speed he will slow to ("Speed two eight zero"); larger keeps him quiet on
#: more takes, 0 makes him say it on any take above the limit. BL-B154
#: amendment 13 (`plans/flight-law-one-law/plan.md` 1.23 (3), D13-3; U103
#: answered "yes" 2026-12-11): a first cut, 5 km/h -- under it the difference
#: is inside a hold's own wander and the line would be noise.
TAKE_OVER_CAP_SAID_KMH: Final[float] = tuning.real(
    "belief.flight_authority.TAKE_OVER_CAP_SAID_KMH",
    5.0,
    lo=0.0,
    hi=20.0,
    status="judgement",
)


def _as_optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return value


def _as_optional_float(value: object) -> float | None:
    """A non-finite wire value (`NaN`/`Infinity`/`-Infinity`) degrades
    to `None` -- "nothing received yet this part" -- rather than
    carrying forward a value that later comparisons/`int()` calls
    cannot handle (root `CLAUDE.md`'s standing finite-float rule; this
    boundary's own case, `[[BL-16]] security review`: an unguarded
    `NaN` reaching `decide_carried_value_speech`'s `int(flown_alt)`
    raised `ValueError` and skipped the rest of that poll)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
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


def _as_optional_degrees_0_360(value: object) -> float | None:
    """Same parse as `_as_optional_float`, wrapped into `[0, 360)` --
    `fd_hdg_true_deg`/`fd_hdg_mag_deg` are degree fields (`Export.lua`'s
    `flight_desired.lua` module docstring: `LoGetMagneticYaw` itself
    returns radians, converted and wrapped on that side), and this
    mirror wraps again defensively at the one boundary body-layer
    actually reads the wire at -- so a value arriving at exactly 360 or
    a hair negative (float rounding across the `math.deg`/`%` pair on
    the Lua side) still reads as this project's own canonical compass
    range, the same posture every other wrap in this subsystem takes at
    its own boundary rather than trusting the sender's own rounding."""
    degrees = _as_optional_float(value)
    if degrees is None:
        return None
    wrapped = degrees % 360.0
    return wrapped


@dataclass(frozen=True)
class FlightAuthorityState:
    """Petrovich's belief about the one desired flight state and the one
    mode authority, both derived in `Export.lua`'s `flight_desired`
    module -- every field here is a read-only mirror of `GET /
    flight_desired/latest` (`aircraft-layer/src/schema/
    flight_desired.py`'s `FlightDesiredState.to_api_dict`). Defaults are
    the "nothing received yet this process" state, same as every other
    `fd_mode == "off"`-shaped start."""

    fd_mode: str = "off"
    mode_cause: str | None = None
    mode_n: int | None = None
    has_m2: bool = False
    hdg_mode: str | None = None
    heading_deg: float | None = None
    hdg_ref: str | None = None
    turn_dir: int | None = None
    turn_rate_deg_s: float | None = None
    turn_style: str | None = None
    alt_m: float | None = None
    alt_ref: str | None = None
    ias_kmh: float | None = None
    manoeuvre: str | None = None
    manoeuvre_seq: int | None = None
    stamp_hdg: int | None = None
    stamp_alt: int | None = None
    stamp_spd: int | None = None
    hdg_true_deg: float | None = None
    hdg_mag_deg: float | None = None
    measured_agl_m: float | None = None
    measured_msl_m: float | None = None
    measured_ias_kmh: float | None = None
    overlay_course_deg: float | None = None
    reset_epoch: int | None = None
    #: BL-16 Stage 3 -- the acceptance epoch/floor/ack-ring for the
    #: numbered `flight` channel (section 5). `acks` is `Export.lua`'s
    #: own semicolon-joined ring string ("N:a:m1;N+1:r:wrong_mode;..."),
    #: parsed by `parse_acks` below rather than here (a pure mirror
    #: refresh never interprets the payload it carries).
    epoch: int | None = None
    last_seq: int | None = None
    acks: str | None = None


def advance_flight_authority(
    state: FlightAuthorityState, client: AircraftLayerClient
) -> FlightAuthorityState:
    """Advances `state` from `GET /flight_desired/latest`, once per
    poll. A missing sample (nothing received yet) leaves `state`
    unchanged -- same convention as `advance_flight_control_state`."""
    sample = client.get_flight_desired_latest()
    if sample is None:
        return state
    fd_mode_raw = sample.get("fd_mode")
    fd_mode = fd_mode_raw if isinstance(fd_mode_raw, str) else state.fd_mode
    return replace(
        state,
        fd_mode=fd_mode,
        mode_cause=_as_optional_str(sample.get("fd_mode_cause")),
        mode_n=_as_optional_int(sample.get("fd_mode_n")),
        has_m2=bool(sample.get("fd_has_m2")) if "fd_has_m2" in sample else state.has_m2,
        hdg_mode=_as_optional_str(sample.get("fd_hdg_mode")),
        heading_deg=_as_optional_float(sample.get("fd_heading")),
        hdg_ref=_as_optional_str(sample.get("fd_hdg_ref")),
        turn_dir=_as_optional_int(sample.get("fd_turn_dir")),
        turn_rate_deg_s=_as_optional_float(sample.get("fd_turn_rate")),
        turn_style=_as_optional_str(sample.get("fd_turn_style")),
        alt_m=_as_optional_float(sample.get("fd_alt")),
        alt_ref=_as_optional_str(sample.get("fd_alt_ref")),
        ias_kmh=_as_optional_float(sample.get("fd_ias")),
        manoeuvre=_as_optional_str(sample.get("fd_manoeuvre")),
        manoeuvre_seq=_as_optional_int(sample.get("fd_manoeuvre_seq")),
        stamp_hdg=_as_optional_int(sample.get("fd_stamp_hdg")),
        stamp_alt=_as_optional_int(sample.get("fd_stamp_alt")),
        stamp_spd=_as_optional_int(sample.get("fd_stamp_spd")),
        hdg_true_deg=_as_optional_degrees_0_360(sample.get("fd_hdg_true_deg")),
        hdg_mag_deg=_as_optional_degrees_0_360(sample.get("fd_hdg_mag_deg")),
        measured_agl_m=_as_optional_float(sample.get("fd_measured_agl")),
        measured_msl_m=_as_optional_float(sample.get("fd_measured_msl")),
        measured_ias_kmh=_as_optional_float(sample.get("fd_measured_ias")),
        overlay_course_deg=_as_optional_float(sample.get("fd_overlay_course")),
        reset_epoch=_as_optional_int(sample.get("fd_reset_epoch")),
        epoch=_as_optional_int(sample.get("fd_epoch")),
        last_seq=_as_optional_int(sample.get("fd_last_seq")),
        acks=_as_optional_str(sample.get("fd_acks")),
    )


@dataclass(frozen=True)
class FlightAuthorityDecision:
    """What `decide_flight_speech` found this poll -- `None` when
    nothing happened. Always the urgent "You have controls!" line today
    (Stage 2 speaks only on a forced mode-authority edge); kept as its
    own type, not a bare string, so a later stage can add a non-urgent
    decision without reshaping every call site."""

    says: str
    urgent: bool


def decide_flight_speech(
    prev: FlightAuthorityState, new: FlightAuthorityState
) -> FlightAuthorityDecision | None:
    """The one "when" for the mode authority (root `CLAUDE.md`,
    "Behaviour as actions and params") -- speaks only on an `fd_mode_n`
    edge (section 2's own `fd_mode_n`, incremented once per change in
    `Export.lua`), never on every poll. `mode_n` absent on either side
    (nothing received yet, or the very first sample this process) is
    treated as "no edge to observe" -- there is nothing to compare
    against.

    Urgent "You have controls!" exactly when the new mode is `"off"`
    and `mode_cause` is not one of `_SILENT_OFF_CAUSES` (E8): an unpark
    Lua refused (`unpark_refused`/`unpark_unarmed`), or Lua's own
    envelope/NaN/dead self-release (`envelope`/`nan`/`dead`). Every
    other edge -- taking, a successful unpark into `m1`, any park into
    `m2` -- is silent (U5): the player set the mode himself, or Lua
    handed him the controls back on request, neither of which he needs
    told."""
    if prev.mode_n is None or new.mode_n is None or prev.mode_n == new.mode_n:
        return None
    if new.fd_mode == "off" and new.mode_cause not in _SILENT_OFF_CAUSES:
        return FlightAuthorityDecision(says="You have controls!", urgent=True)
    return None


def decide_pedal_binding_speech(
    prev: FlightControlState,
    new: FlightControlState,
    speed_goal_kmh: float | None = None,
) -> FlightAuthorityDecision | None:
    """Low-speed yaw authority amendment (2026-11-28,
    `plans/flight-lift-vector/plan.md`, section E) -- the one explicit
    exception to the 2026-11-20 "the aircraft just does less ...
    silently" rule (E10): speaks "Unable to maintain hover." exactly
    once per episode, on a `False -> True` rising edge of `Export.lua`'s
    own `fc_pedal_binding` (mirrored here as `FlightControlState.
    pedal_binding`) -- never on every poll it stays `True`, never on the
    falling edge. `urgent=False`: this is Petrovich narrating his own
    flying, not a forced loss of the player's stick the way `decide_
    flight_speech`'s line is -- it does not pre-empt whatever else is
    queued.

    Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29.md`,
    defect 3): the sortie spoke this line twice at ~188 km/h cruise, a
    regime `pedal_binding` (near-ceiling, no height to spare) was never
    meant to run in -- the user's own answer, on what Petrovich should
    say when the pedal hits the stop at cruise, was "nothing". Gated on
    `new.measured_ground_speed` (`fc_est_v_g`, km/h) against
    `PEDAL_BINDING_SPEECH_MAX_KMH` -- the hover boundary, a GROUND-speed
    quantity, not `measured_speed` (IAS), which a headwind can read
    materially higher than ground speed at exactly the hover case this
    gate exists to catch (review-2026-11-29.md required fix 1b; see
    `PEDAL_BINDING_SPEECH_MAX_KMH`'s own docstring for the full
    citation). `None` (no telemetry yet) is read the same "unknown is
    the safe default" way as a missing sample below -- silence, not a
    guess at whether this is the low-speed regime.

    `None` on either side (no sample yet, same "nothing to compare
    against" posture `decide_flight_speech` has for `mode_n`) is "no
    edge to observe," not a rising edge -- `bool(None) is False` would
    otherwise read a `None -> True` first sample as a real edge.

    BL-B154 amendment 14 (`plans/flight-law-one-law/plan.md` 1.25 D14-8, U104): with the one
    law flying (`new.law_kind == "one"`) the rising edge is the speed-up for control, which
    changed the speed goal; the line carries the speed it now flies, `speed_goal_kmh` (the
    mirrored `fd_ias`, read after this poll's desired-state refresh): *"Unable to maintain
    hover. Speed six zero."* under the hover boundary, *"Unable. Speed six zero."* above it (the
    law fires it only under 60 km/h IAS, so it is never the cruise case above). A missing or
    non-finite speed goal says the first sentence alone. Like the urgent line (amendment 11) it
    needs the link: with the link down he hands back after 5 s and says nothing."""
    if prev.pedal_binding is None or new.pedal_binding is None:
        return None
    ground = new.measured_ground_speed
    if ground is None or not math.isfinite(ground):
        return None
    if prev.pedal_binding or not new.pedal_binding:
        return None
    if new.law_kind == "one":
        said = (
            "Unable to maintain hover."
            if ground < PEDAL_BINDING_SPEECH_MAX_KMH
            else "Unable."
        )
        if speed_goal_kmh is not None and math.isfinite(speed_goal_kmh):
            said += f" Speed {_digit_readback(max(0, round(speed_goal_kmh)))}."
        return FlightAuthorityDecision(says=said, urgent=False)
    if ground >= PEDAL_BINDING_SPEECH_MAX_KMH:
        return None
    return FlightAuthorityDecision(says="Unable to maintain hover.", urgent=False)


#: `fd_mode` values that mean Petrovich held the controls (`"taking"` is
#: mid-capture, which already counts -- same set `CrewConsole.has_
#: controls` uses).
_HAS_CONTROLS_MODES: frozenset[str] = frozenset({"taking", "m1", "m2"})


def controls_to_player_edge(
    prev: FlightAuthorityState, new: FlightAuthorityState
) -> bool:
    """`True` exactly when this poll's `fd_mode` moved from one of
    `_HAS_CONTROLS_MODES` into `"off"` -- the controls going to the
    player, **for any cause**, not only the ones `decide_flight_speech`
    speaks urgently about (`plans/flight-lift-vector/explore-notes.md`,
    "SAU in mode 1" -- user, verbatim: "On handover to player (mode
    off), set pitch, bank and heading channels ON" -- the SAU channels
    need to be on for the player regardless of why he got the controls
    back).

    Compares `fd_mode` directly rather than gating on a `mode_n` edge
    like `decide_flight_speech` does: the values this checks for can
    only differ across a real Lua-side mode change in the first place
    (the default/no-sample-yet state is `"off"`, which is never itself
    in `_HAS_CONTROLS_MODES`), so there is no "no edge to observe" case
    to guard against here."""
    return prev.fd_mode in _HAS_CONTROLS_MODES and new.fd_mode == "off"


def controls_to_petrovich_edge(
    prev: FlightAuthorityState, new: FlightAuthorityState
) -> bool:
    """`True` exactly when this poll's `fd_mode` moved into `"m1"` from
    anything else -- Petrovich taking the raw axes, whichever path got
    him there: a voice take (`"off"`/`"taking"` -> `"m1"`) or the unpark
    mode 2 -> mode 1 path (`"m2"` -> `"m1"`) alike
    (`plans/flight-lift-vector/explore-notes.md`, "M4 SAU explore
    (2026-11-28)" -- settled: "on entering mode 1 ... SAU H, K, T OFF,
    B ON"). The twin of `controls_to_player_edge` above, read the other
    direction.

    Fires exactly once per entry: `new.fd_mode == "m1"` is false on every
    poll `fd_mode` merely stays `"m1"`, so a re-take (m1 -> off -> taking
    -> m1 again) fires once on the poll that lands back in `"m1"`, not
    on every poll it holds there. Never assumes the channel state the
    player left (same direction as the comment on `prev.fd_mode in
    _HAS_CONTROLS_MODES` above): the engine's own implicit self-check
    already makes a redundant write a no-op, not this function's job.

    Compares `fd_mode` directly, same as `controls_to_player_edge`: the
    default/no-sample-yet state is `"off"`, never `"m1"` itself, so
    there is no "no edge to observe" case to guard against here either."""
    return prev.fd_mode != "m1" and new.fd_mode == "m1"


def _digit_readback(value: int) -> str:
    """Spells a non-negative integer digit by digit, space-separated --
    `CrewConsole._digit_readback`'s own algorithm, copied rather than
    imported: `crew_console.py` imports this module (`PendingTake`/
    `resolve_pending_take` etc.), so the reverse import would be
    circular. One line; keep the two in sync by hand if the convention
    ever changes."""
    return " ".join(str(int(value)))


def _take_over_cap_speech(new: FlightAuthorityState) -> list[FlightAuthorityDecision]:
    """D13-3's half of `decide_carried_value_speech`, on a take's edge."""
    measured = new.measured_ias_kmh
    if measured is None or not math.isfinite(measured):
        return []
    if new.ias_kmh is not None and new.ias_kmh <= MAX_IAS_KMH:
        return []
    if measured <= MAX_IAS_KMH + TAKE_OVER_CAP_SAID_KMH:
        return []
    return [
        FlightAuthorityDecision(
            says=f"Speed {_digit_readback(int(MAX_IAS_KMH))}.", urgent=False
        )
    ]


def decide_carried_value_speech(
    prev: FlightAuthorityState, new: FlightAuthorityState
) -> list[FlightAuthorityDecision]:
    """U2 (`plans/flight-desired-state/plan.md`, section 3, answered
    yes): "a carried value the new mode cannot fly exactly is announced
    once, not urgent" -- the m2->m1 half (first needed in Stage 3; the
    m1->m2 half, `m2_flown`, is Stage 4). Fires on the same `fd_mode_n`
    edge `decide_flight_speech` watches (same "no edge to observe"
    guard), only when the edge lands in `m1` with cause `unpark` --
    every other edge carries nothing new to announce.

    Compares each of ias/altitude against mode 1's own clamp
    (`belief.flight_control.clamp_speed`/`clamp_altitude`, the body-side
    twins of the `fc_limits.max_ias_kmh`/`floor_agl_m` values `Export.
    lua`'s `build_take_seed` now clamps the unpark seed to -- BL-16
    lift-vector law, Stage LV-1, U8: `clamp_speed` lost its lower bound
    entirely, so this fires for a carried speed only above the ceiling
    now, never below) and returns one non-urgent decision per part that
    differs.
    `new.ias_kmh`/`alt_m` -- the exact commanded value `fd_ias`/`fd_alt`
    carries -- is never written here; only what mode 1 will actually
    fly is clamped, in this comparison and in `build_take_seed`. Spoken
    after the mode-change check above (section 3a's own speech order:
    mode-change lines first, then U2's carried-value lines).

    BL-B154 amendment 13 (`plans/flight-law-one-law/plan.md` 1.23 (3),
    D13-3, U103 answered yes 2026-12-11): the same speed line on an edge
    into `m1` by a take (cause `take`), when the measured speed is more
    than `TAKE_OVER_CAP_SAID_KMH` above `MAX_IAS_KMH` and no speed was
    commanded with the take -- the one law slows him to the bound, and a
    nose that rises with nothing said reads as a fault. A commanded speed
    is always at or under `MAX_IAS_KMH` (`clamp_speed`), so `fd_ias`
    above it is the take's own reseed from the speed flown, not a command.
    A missing measured speed says nothing. Like the urgent line (amendment
    11), it needs the link to body-layer: with the link down he hands back
    after 5 s and says nothing."""
    if prev.mode_n is None or new.mode_n is None or prev.mode_n == new.mode_n:
        return []
    if new.fd_mode != "m1":
        return []
    if new.mode_cause == "take":
        return _take_over_cap_speech(new)
    if new.mode_cause != "unpark":
        return []
    out: list[FlightAuthorityDecision] = []
    if new.ias_kmh is not None:
        flown_ias = clamp_speed(new.ias_kmh)
        if flown_ias != new.ias_kmh:
            out.append(
                FlightAuthorityDecision(
                    says=f"Speed {_digit_readback(int(flown_ias))}.", urgent=False
                )
            )
    if new.alt_m is not None:
        flown_alt: float | None = None
        is_baro = False
        if new.alt_ref == "agl":
            flown_alt = clamp_altitude(new.alt_m, "agl")
        elif new.alt_ref == "baro":
            flown_alt = clamp_altitude(new.alt_m, "baro")
            is_baro = True
        if flown_alt is not None and flown_alt != new.alt_m:
            suffix = " barometric" if is_baro else ""
            out.append(
                FlightAuthorityDecision(
                    says=f"{int(flown_alt)} meters{suffix}.", urgent=False
                )
            )
    return out


def parse_acks(acks: str | None) -> list[tuple[int, str, str]]:
    """Parses `Export.lua`'s own ack-ring string ("N:a:m1;N+1:r:
    wrong_mode;...", section 5) into `(seq, status, detail)` triples.
    `status` is `"a"`/`"r"`; `detail` the mode letter or refusal reason.
    A malformed entry is skipped (never raises) -- the ring is a best-
    effort diagnostic feed, not a channel `match_acks`-style callers can
    afford to crash on."""
    if not acks:
        return []
    out: list[tuple[int, str, str]] = []
    for entry in acks.split(";"):
        parts = entry.split(":", 2)
        if len(parts) != 3:
            continue
        seq_text, status, detail = parts
        try:
            seq = int(seq_text)
        except ValueError:
            continue
        if status not in ("a", "r"):
            continue
        out.append((seq, status, detail))
    return out


@dataclass(frozen=True)
class PendingTake:
    """BL-16 Stage 3 -- a voice take's own deferred ack (section 3a),
    replacing `belief.flight_control.FlightControlState.took_at_sim`/
    `pending_take_says`/`take_seq`. `says` is the confirmation text
    (`"I have controls."`), held unspoken until `resolve_pending_take`
    finds this `seq` accepted in `fd_acks`."""

    seq: int
    says: str
    sent_at_sim: float


def resolve_pending_take(
    pending: PendingTake | None, acks: str | None, now_sim: float
) -> tuple[PendingTake | None, FlightAuthorityDecision | None]:
    """The voice-take confirm/timeout handshake (`plans/
    flight-desired-state/plan.md`, section 3a), replacing `belief.
    flight_control.decide_flight_control`'s own `TAKING` branch --
    driven by `fd_acks` rather than polling `fc_take_seq`/`fc_mode`.

    - **Accepted** (`"N:a:m1"` for this `seq`): speaks `pending.says`
      urgently (Decision 13's handover contract), clears `pending`.
    - **Refused** (`"N:r:<reason>"` for this `seq`): speaks "Unable,
      not ready.", clears `pending` -- the refusal reason is not spoken
      verbatim (U1/3a names no new wording for this path; every refusal
      reason here reduces to "not ready" from the player's seat).
    - **Timeout** (`now_sim - sent_at_sim >= HANDOVER_ACK_TIMEOUT_S`,
      no ack either way yet): same "Unable, not ready." line, cleared.
    - **Still waiting**: `pending` unchanged, no decision."""
    if pending is None:
        return None, None
    for seq, status, _detail in parse_acks(acks):
        if seq != pending.seq:
            continue
        if status == "a":
            return None, FlightAuthorityDecision(says=pending.says, urgent=True)
        return None, FlightAuthorityDecision(says="Unable, not ready.", urgent=False)
    if now_sim - pending.sent_at_sim >= HANDOVER_ACK_TIMEOUT_S:
        return None, FlightAuthorityDecision(says="Unable, not ready.", urgent=False)
    return pending, None


@dataclass(frozen=True)
class PendingFlightReadback:
    """BL-16 Stage 3b (`plans/flight-desired-state/plan.md`, section 3a)
    -- one flight-category command's own readback, held unspoken from
    the moment its numbered `set` request is sent until `fd_acks`
    resolves that `seq`. `lines` is already the fully-rendered readback
    text, computed by the rule at dispatch time (mode-aware, via
    `CrewConsole.flight_mode()`/`rules.actions._by_mode`) -- 3a's ack
    mode letter is read only to decide *whether* to speak the text,
    never to re-render it, since U1's own "the readback is the
    request's own absolute value in m1, or `m2_flown` of it in m2" is
    already true of `lines` by construction (the action computed it in
    whichever mode was live at send time, which agrees with the ack's
    mode barring the rare mode-change-mid-flight race the suppression
    rules below exist for)."""

    seq: int
    lines: tuple[str, ...]
    sent_at_sim: float


#: 3a's own refusal-wording map: "Each Lua reason maps onto an existing
#: `render_unable` token ... No new spoken wording." `wrong_mode` is the
#: one reason that is not simply `NOT_READY` (U9's "AI overlay" wording,
#: `belief.speech._UNABLE_TEMPLATES["AI_OVERLAY"]`); every other closed
#: reason `Export.lua`'s `flight` channel can answer with (section 5's
#: own closed set, plus `bounds`) reduces to `NOT_READY` from the
#: player's seat, the same posture `resolve_pending_take` already takes
#: for the handover's own refusal. A reason not in this table (there is
#: none today; defensive against a future Lua reason this map has not
#: been extended for) falls back to `NOT_READY` too, per 3a's own "uses
#: NOT_READY and flags it, rather than writing a new line."
_FLIGHT_REFUSAL_UNABLE_TOKENS: dict[str, str] = {
    "wrong_mode": "AI_OVERLAY",
}


def resolve_pending_flight_readbacks(
    pending: list[PendingFlightReadback],
    acks: str | None,
    now_sim: float,
    *,
    suppress_accepted: bool = False,
) -> tuple[list[PendingFlightReadback], list[FlightAuthorityDecision]]:
    """3a's own ack-driven readback resolver, generalised from `resolve_
    pending_take` to every ordinary flight-channel command -- U1's own
    decision: *"Readback on acting on command -> wait for lua."*

    **Strict FIFO by `seq`, never arrival order** (3a: "ack outcomes in
    seq order, never arrival order"): only the *front* of `pending` is
    ever checked against `acks`; an unresolved front entry blocks every
    later one this poll, even if a later one's own ack already arrived
    (a UDP re-order, or two sends landing inside one poll's push
    window) -- the only way to guarantee seq order against a ring that
    can resolve out of order.

    Each resolved front entry yields decisions, never urgent (3a names
    no urgent flight-channel readback -- the handover's own "You have
    controls!"/"I have controls." stays `resolve_pending_take`'s own
    urgent path):

    - **accepted** (`"N:a:<mode>"`) -- every one of `lines`, verbatim,
      in order.
    - **refused** (`"N:r:<reason>"`) -- one `unable(reason)` line via
      `_FLIGHT_REFUSAL_UNABLE_TOKENS`.
    - **no ack within `belief.flight_control.HANDOVER_ACK_TIMEOUT_S`**
      of `sent_at_sim` -- one "Unable, not ready." line (3a: "a timeout
      is always the truth" -- `Export.lua` refuses anything past its
      own `until` deadline, so this can never contradict a late Lua
      accept; 3a's own "clock anomaly" case, a late-accepted ack for an
      already-timed-out `seq`, is left unhandled here exactly as
      `plans/flight-desired-state/implementation.md`'s Stage 3
      deviation (3) already flags for the handover's own equivalent).

    `suppress_accepted=True` (3a's own mode-off-edge suppression,
    `CrewConsole.drain_flight_control`'s own caller) still resolves
    (and removes) an accepted entry -- its `seq` is consumed from the
    ring exactly as if it had spoken -- it just yields no decision for
    it, since the value it would have named was already cleared with
    the mode. A refusal or timeout is never suppressed either way (3a
    names only the accepted case)."""
    acks_by_seq = {seq: (status, detail) for seq, status, detail in parse_acks(acks)}
    remaining = list(pending)
    decisions: list[FlightAuthorityDecision] = []
    while remaining:
        head = remaining[0]
        found = acks_by_seq.get(head.seq)
        if found is not None:
            remaining.pop(0)
            status, detail = found
            if status == "a":
                if not suppress_accepted:
                    decisions.extend(
                        FlightAuthorityDecision(says=line, urgent=False)
                        for line in head.lines
                    )
            else:
                reason = _FLIGHT_REFUSAL_UNABLE_TOKENS.get(detail, "NOT_READY")
                decisions.append(
                    FlightAuthorityDecision(
                        says=render_unable(reason).text, urgent=False
                    )
                )
            continue
        if now_sim - head.sent_at_sim >= HANDOVER_ACK_TIMEOUT_S:
            remaining.pop(0)
            decisions.append(
                FlightAuthorityDecision(says="Unable, not ready.", urgent=False)
            )
            continue
        break
    return remaining, decisions
