"""`CrewState` -- the one state type shared between the rule-category
dispatch gate (`rules.gates`, dispatch-time) and the state-dependent
speech-to-text hint: one shared state type, read by both.

`CrewConsole.current_crew_state()` builds this fresh from fields the
console already holds (`parked_flight_state`) on every call, never a
second source of truth -- see that method's own docstring.

A leaf module: this imports nothing from `belief.crew_console`/
`rules.*`, so it can be imported from either side without creating a
cycle (`rules.gates`'s own docstring explains why that matters)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CrewState:
    """`has_controls` mirrors `belief.ai_pilot_wheel.ParkedFlightState.
    parked_active`. `held_heading`/`held_altitude`/`held_speed` mirror
    that same state's own `held_*` fields -- the AI's own current values,
    read-only here, same as there.

    **Per-parameter, not one shared `settling` bool**: the flight
    commands each check a *different* `held_*` field (or, for the
    absolute-set forms, none at all), so one proxy would be correct for
    only some of them. Carrying the three raw values lets each category's
    own gate function (`rules.gates`) decide which field it needs.

    `seat` is derived from `ParkedFlightState.player_seat` (`"pilot"` ->
    he is `"copilot"`; `"operator"` -> he is `"pilot"`; `None`, the
    pre-mission-start/unknown case -> `"copilot"`, the default).
    `hands_free`/`eyes_free` are the hands/eyes-busy model -- `eyes_free`
    is always `True` (naked-eye scanning stays available while flying);
    `hands_free` is derived -- `has_controls` already means his hands are
    on the stick, so flying implies `hands_free=False`.

    `commands_ready` (fail-loud command channel) mirrors `body.
    ConsolePerceptionRunner.command_reset_confirmed` -- `False` only for
    the brief process-start window (or the degenerate case where it
    never confirms at all) before `Export.lua`'s own seq-carrying
    channels have echoed this process's reset epoch back. Defaults
    `True` so a bare `CrewState(...)` with no opinion on reset state
    reads as ready."""

    has_controls: bool
    held_heading: float | None
    held_altitude: float | None
    held_speed: float | None
    seat: Literal["pilot", "copilot"]
    hands_free: bool
    eyes_free: bool
    commands_ready: bool = True
    #: `False` when the latched aircraft can fly by neither mechanism (no
    #: Mode 1, no AI-pilot wheel, BL-18): every flight command is then
    #: refused with a bare "Unable.". `True` by default and before the
    #: aircraft is latched.
    flight_equipped: bool = True
