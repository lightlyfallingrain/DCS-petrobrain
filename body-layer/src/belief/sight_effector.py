"""The 9K113 guidance unit's own observed cockpit state (lamps/switch
readback) plus the sight-slew wire.

**Sequencing lives elsewhere.** The guidance-unit power-up sequence and
the single OBSERV/weapons-safety writes are data
(`config/sequences/mi-24p/*.md`) walked by `belief.effector_engine`,
which knows device/cmd/arg numbers only via the curated registry it
loads, not as constants in this file. **What lives here**:
`GuidanceUnitState`'s *readback* fields (the `SightHead`/`home_phase`
derivation and `sight_ready()` read them directly, and
`sight_trace_writer` reads `observ_observed` from here), `sight_ready()`
itself, `refresh_readback`, and the slew/pointing wire
(`write_sight_target`).

**The pointing channel.** `write_sight_target` sends a **world** goal
direction plus rate and `t_sim` straight through in degrees -- no raw
command-unit conversion on this side (`Export.lua`'s own per-frame servo
owns that conversion, since the wire itself carries degrees). The
gyro-alignment window is not a timer: `GuidanceUnitState` carries
`align_observed`/`ready_observed`/`launch_perm_observed`, the real
898/960/962 lamp readbacks, and `belief.sight_head.SightHead`'s own
`mode` (driven by `align_observed`) is what gates perception -- see that
module's own docstring. The per-frame rate-limiting/servo loop itself
lives in `Export.lua`, not here."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

import tuning
from aircraft_client import AircraftLayerClient

#: The continuous (polled) set's own code-required args -- always unioned
#: into `effector_registry.load_polled_config`'s result, with a warning
#: (never a load error) if `polled.toml` omits one. Declared
#: beside its readers: `"home_phase"`/`"SightHead.mode"`/`"sight_ready"`
#: each name the one consumer that needs this arg every poll regardless
#: of what any sequence file does (`body.py`'s `home_phase` derivation,
#: `belief.sight_head.SightHead.mode`, and `sight_ready()` below).
REQUIRED_POLLED_ARGS: Final[dict[int, str]] = {
    886: "home_phase",
    898: "SightHead.mode",
    960: "sight_ready",
}

#: How long the 9K113 LAUNCH PERMITTED lamp (arg 962) must stay lit before
#: `launch_authorized_edge` fires `launch-authorized`. `Export.lua` times
#: the lit interval every frame (`sight.lua`'s `sample_launch_permission`)
#: and reports it on the sight-servo line. The user's 1 s figure.
LAUNCH_AUTHORIZED_HOLD_S: Final[float] = tuning.real(
    "belief.sight_effector.LAUNCH_AUTHORIZED_HOLD_S",
    1.0,
    lo=0.0,
    hi=10.0,
    status="agreed-guess",
)

#: A sight-servo sample further than this from the poll's own model time
#: belongs to another export tick or another mission (the collector keeps
#: its last sample across a restart). One 0.2 s export tick either way,
#: with margin.
_LAUNCH_SAMPLE_MAX_SKEW_S: Final = 0.5

#: Two interval starts this close are one interval: the wire rounds `t` to
#: 1 ms and the elapsed time to 10 us.
_LAUNCH_INTERVAL_MATCH_S: Final = 0.01


@dataclass(frozen=True, slots=True)
class GuidanceUnitState:
    """The 9K113 guidance unit's own *observed* state, carried on
    `logger.ConsolePerceptionRunner` the same way `OpticState`/
    `AttackRunState` are -- replaced wholesale each poll via `replace()`,
    never mutated. **One construction site only** (`ConsolePerceptionRunner`'s
    `field(default_factory=GuidanceUnitState)` and mission-reset's
    re-run `__init__`) -- every function in this module returns
    `replace(state, ...)`, never constructs this class fresh.

    `guidance_unit_ready_prev_observed` carries `ready_observed`'s own
    value as of the end of the *previous* poll, so `CrewConsole.drain_
    guidance_unit_ready` can tell an observed off->on edge (speak) from
    an already-lit lamp (stay silent) or a first-ever sample that
    already reads lit, as a warm air start's does (also stay silent --
    there is no prior `False` reading to rise from). Speak only on change:
    a one-shot latch would speak on a warm air start's first sample and
    then never again for the rest of the mission, even across a power
    cycle.

    `observ_observed`/`weapon_safety_observed` are the cockpit's own
    telemetry readback for OBSERV. and the weapons safety bar.
    `observ_observed` is a `REQUIRED_POLLED_ARGS` member (`body.py`'s
    poll loop derives `OpticState.home_phase` from it every poll).
    `weapon_safety_observed` **has no reader**: arg 673 is not polled by
    any code -- it stays whatever it last was until `BL-B67` decides
    whether 673 joins `polled.toml` or is read at need.

    **`align_observed`/`ready_observed` are the real
    898 (Л5 gyro alignment)/960 (guidance-unit READY) lamp readbacks**,
    both `REQUIRED_POLLED_ARGS` members -- `belief.sight_head.SightHead.
    mode` reads `align_observed` directly (its `caged` -> `free`
    transition); `sight_ready()` below reads `ready_observed`. `None`
    whenever no lamp sample has arrived yet -- absence is never read as
    `False`, same posture every other `*_observed` field in this class
    already takes. **`launch_perm_observed` (962) has no reader**, same
    posture as `weapon_safety_observed` above; the lamp's timed interval
    arrives on the sight-servo line instead (`launch_authorized_edge`).
    `launch_authorized_start_t` is the model time the lamp interval that
    last fired `launch-authorized` began."""

    guidance_unit_ready_prev_observed: bool | None = None
    observ_observed: bool | None = None
    weapon_safety_observed: bool | None = None
    align_observed: bool | None = None
    ready_observed: bool | None = None
    launch_perm_observed: bool | None = None
    launch_authorized_start_t: float | None = None


def sight_ready(state: GuidanceUnitState) -> bool:
    """The readiness predicate -- the real 960 (guidance-unit READY)
    lamp: `True` exactly when `ready_observed is True` (an
    absent or `False` reading is not ready)."""
    return state.ready_observed is True


def write_sight_target(
    aircraft_client: AircraftLayerClient,
    goal_azimuth_deg: float,
    goal_elevation_deg: float,
    rate_azimuth_deg_s: float,
    rate_elevation_deg_s: float,
    t_sim: float,
) -> None:
    """Sends the simulated sight head's current **world** goal direction,
    rate, and the sim time it was computed at, to `Export.lua`'s per-
    frame servo. **No raw command-unit conversion here** -- the wire
    carries degrees, and `Export.lua`'s own servo converts internally.
    Called once per poll by `body.py` while the sight head is `free`,
    **not** rate-limited here -- Export.lua's setpoint tracks the head via
    the same rate-limit function, from the same start, so it needs no
    resync (which is why the goal, not the head position, is on the wire).
    Raises `AircraftLayerError` on a dropped write, same posture as
    every other write in this codebase."""
    aircraft_client.write_sight_target(
        goal_azimuth_deg,
        goal_elevation_deg,
        rate_azimuth_deg_s,
        rate_elevation_deg_s,
        t_sim,
    )


def launch_authorized_edge(
    state: GuidanceUnitState,
    servo_sample: Mapping[str, object] | None,
    t_sim: float,
) -> tuple[GuidanceUnitState, bool]:
    """`True` on the first poll whose sight-servo sample shows the LAUNCH
    PERMITTED lamp lit for `LAUNCH_AUTHORIZED_HOLD_S` -- once per lit
    interval. An interval is identified by its start (sample `t` minus
    `launch_permission_lit_s`), so a dark frame between two polls still
    makes the next one a new interval. A missing, malformed or stale
    sample changes nothing."""
    if servo_sample is None:
        return state, False
    sample_t = servo_sample.get("t")
    lit_s = servo_sample.get("launch_permission_lit_s")
    if not (
        isinstance(sample_t, (int, float))
        and isinstance(lit_s, (int, float))
        and not isinstance(sample_t, bool)
        and not isinstance(lit_s, bool)
        and math.isfinite(sample_t)
        and math.isfinite(lit_s)
        and abs(sample_t - t_sim) <= _LAUNCH_SAMPLE_MAX_SKEW_S
        and lit_s >= LAUNCH_AUTHORIZED_HOLD_S
    ):
        return state, False
    start_t = float(sample_t) - float(lit_s)
    fired = state.launch_authorized_start_t
    if fired is not None and abs(start_t - fired) <= _LAUNCH_INTERVAL_MATCH_S:
        return state, False
    return replace(state, launch_authorized_start_t=start_t), True


def _threshold_or_none(raw: float | None) -> bool | None:
    """`raw >= 0.5`, or `None` when `raw` is absent or non-finite --
    `>= 0.5` is the lamp-lit threshold. A non-finite `raw` (NaN)
    is treated the same as absent, never as a value -- `AircraftLayerClient.
    read_args`/`get_watched_args_latest` already reject a NaN before it
    reaches here, but this function does not assume that upstream guard
    is the only caller."""
    if raw is None or not math.isfinite(raw):
        return None
    return raw >= 0.5


def refresh_readback(
    state: GuidanceUnitState,
    readback_args: Mapping[str, float] | None,
) -> GuidanceUnitState:
    """Refreshes `observ_observed`/`align_observed`/`ready_observed` from
    the continuous watched-args feed's own `"886"`/`"898"`/`"960"`
    (`REQUIRED_POLLED_ARGS`'s own three args). `weapon_safety_
    observed`/`launch_perm_observed` (673/962) are **not** touched here
    (see `GuidanceUnitState`'s own docstring); they stay whatever they
    last were.

    `readback_args` is the `"args"` map `GET /watched_args/latest`
    carries. `None` (no sample
    yet, or the latest sample's `watch_id` does not match what body-layer
    currently wants installed -- `body.py`'s own check, not this
    function's) leaves every field unchanged, same posture every field
    in this class already takes."""
    if readback_args is None:
        return state
    observe = _threshold_or_none(readback_args.get("886"))
    align = _threshold_or_none(readback_args.get("898"))
    ready = _threshold_or_none(readback_args.get("960"))
    return replace(
        state,
        observ_observed=observe if observe is not None else state.observ_observed,
        align_observed=align if align is not None else state.align_observed,
        ready_observed=ready if ready is not None else state.ready_observed,
    )
