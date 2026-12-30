"""Built-in cockpit triggers and validated effector-table payloads."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final, Literal

from belief.effector_registry import EffectorDef


class EffectorTrigger(Enum):
    """Built-in cockpit events available to Lua trigger rules."""

    TAKEOFF = "takeoff"
    OBSERV_ON = "observ-on"
    OBSERV_OFF = "observ-off"
    WEAPONS_ARM = "weapons-arm"
    WEAPONS_SAFE = "weapons-safe"
    #: `mission-start` fires once at every mission start;
    #: `mission-start-in-air` fires once at mission start only if airborne
    #: (AGL > 10 m) (user's rule). Fired from `body.py`'s own
    #: mission-(re)start handling, once the first *fresh* post-restart
    #: ownship sample is in hand -- see that module's `_run_crew_text_
    #: poll_loop` for why a fresh sample cannot be assumed on the same
    #: poll the restart is detected.
    MISSION_START = "mission-start"
    #: Fires immediately after `MISSION_START` (same poll), only when that
    #: first fresh sample is airborne (AGL > `crew_console.
    #: ON_GROUND_AGL_THRESHOLD_M`). An air start never also fires
    #: `TAKEOFF` -- see `body.py`'s poll-block comment on why. **May not
    #: fire at all** if no fresh ownship sample arrives within
    #: `body.MISSION_START_RESOLVE_FALLBACK_S` of the mission (re)start
    #: (a long load, or a mission that starts paused) -- `body.py`'s
    #: bounded-fallback comment has the full account of why that case
    #: cannot be classified from the stale sample it has instead.
    MISSION_START_IN_AIR = "mission-start-in-air"
    #: The player changed to the pilot / copilot seat. Fired from `body.py`
    #: on a change of the player's seat as `Export.lua` reads it from the
    #: camera (`belief.ai_pilot_wheel.seat_change`) -- a change between two
    #: known seats only, never the first reading of a mission, and never
    #: while a mission (re)start is still resolving.
    SEAT_PILOT = "seat-pilot"
    SEAT_COPILOT = "seat-copilot"
    #: Fired from `body.py` on the edges of `runner.attack_run_state`
    #: (`attack_run_trigger_edges`): a start only when no run was active
    #: (re-engaging during a run fires nothing), the missiles variant
    #: *instead of* the plain one when the engage carried `missiles`, and
    #: a stop on every way a run ends -- disengage, drop target, cancel,
    #: lost contact. Not on a mission (re)start: that drops every effector
    #: run anyway. Missile launch/impact are the `atgm-*` triggers below.
    ATTACK_RUN_START = "attack-run-start"
    ATTACK_RUN_START_MISSILES = "attack-run-start-missiles"
    ATTACK_RUN_STOP = "attack-run-stop"
    #: Handover to the player (mode off). Fired from `body.py`'s own `belief.
    #: flight_authority` neighbourhood, on the same `fd_mode` edge
    #: `decide_flight_speech` watches into `"off"` from `"m1"`/`"m2"`/
    #: `"taking"` -- but for *every* cause, not just the ones that get the
    #: urgent line. The SAU, stops and dampers are not a rule's:
    #: `belief.mode1_switch_hold` (BL-B183) switches them on the same edge.
    CONTROLS_TO_PLAYER = "controls-to-player"
    #: Entering mode 1 (the SAU, stops and dampers: `belief.mode1_switch_hold`,
    #: BL-B183, on the same edge). Fired from
    #: `body.py`'s own `belief.flight_authority` neighbourhood, on
    #: `controls_to_petrovich_edge` -- `fd_mode` moving into `"m1"` from
    #: anything else, whichever path got him there (a voice take or the
    #: unpark mode 2 -> mode 1 path). The twin of `CONTROLS_TO_PLAYER`
    #: above, read the other direction; never fires on entering mode 2.
    CONTROLS_TO_PETROVICH = "controls-to-petrovich"
    #: BL-B144. Fired from `body.py` on `hover_stop_edge`: a mode-1 hover
    #: goal ended without a command; the rule reads why with
    #: `param.hover_end()`.
    HOVER_STOP = "hover-stop"
    #: Fired from `body.py` on `ped_notice_edge`: a move up already
    #: running cannot climb on the right pedal left -- once per
    #: accepted "move up", the move itself keeps running.
    HOVER_PED_NOTICE = "hover-ped-notice"
    #: `[[BL-B67]]`. Fired from `body.py` on the ATGM run's own
    #: InFlight -> Resetting transition (the tracked missile's own
    #: flight ending, confirmed or backstop) -- the code cannot tell hit
    #: from miss, so there is no separate `missile-hit` trigger.
    ATGM_IMPACT = "atgm-impact"
    #: Fired on the ATGM run's own end, by any exit except a mission
    #: (re)start (which drops every running sequence anyway) --
    #: disengage, drop target, cancel, lost contact (the same edges
    #: `ATTACK_RUN_STOP` fires on, while an ATGM run is the one that
    #: ends), **and** an `engage <target>` that switches weapon away
    #: from missiles mid-run, which `ATTACK_RUN_STOP` alone does not
    #: catch (the overall attack run never stops in that case, only the
    #: ATGM half of it does).
    ATGM_RUN_END = "atgm-run-end"
    #: BL-W19. Fired from `body.py` (`_fire_route_progress_triggers`) when
    #: `param.mission_phase()` takes a new non-`nil` value; the rule reads
    #: it inside the handler.
    MISSION_PHASE_CHANGE = "mission-phase-change"
    #: BL-W19. Same site: `param.waypoint_reached()` takes a new non-`nil`
    #: index on Petrovich's held waypoint list.
    WAYPOINT_REACHED = "waypoint-reached"
    #: Fired from `body.py` when the collector pushes that the 9K113 LAUNCH
    #: PERMITTED lamp (arg 962) has been lit for `Export.lua`'s
    #: `LAUNCH_AUTHORIZED_HOLD_S`, timed per frame
    #: (`sight_effector.launch_authorized_fires`) -- once per lit interval.
    LAUNCH_AUTHORIZED = "launch-authorized"


@dataclass(frozen=True, slots=True)
class TriggerInfo:
    """One `EffectorTrigger` member's pilot-facing documentation --
    `render_triggers.py`'s only input besides the enum itself.
    `description` is one line, from the pilot's point of view, naming
    *when* the trigger fires -- on the transition into the state, never
    "while" it holds (`body.py` fires each of these from an edge
    detection or a one-shot command signal, not a level check).
    `cardinality` is `"every_time"` for a trigger with no per-mission
    latch (the original five) or `"once"` for one that may only ever
    fire once per mission (`MISSION_START`/`MISSION_START_IN_AIR`)."""

    description: str
    cardinality: Literal["every_time", "once"]


#: Canonical, pilot-facing documentation for every `EffectorTrigger`
#: member -- the single source `render_triggers.py` reads to produce
#: `config/sequences/triggers.md`. Sourced from `body.py`'s own
#: fire-site comments and `crew_console.py`'s handler docstrings
#: (`_handle_observ_on`/`_handle_observ_off`/`_handle_weapons_armed`/
#: `_handle_weapons_safe`), not re-derived independently.
TRIGGER_INFO: Final[Mapping[EffectorTrigger, TriggerInfo]] = {
    EffectorTrigger.TAKEOFF: TriggerInfo(
        description=(
            "Every time the aircraft leaves the ground on a real observed "
            "ground -> air transition (on-ground true -> false). Never on "
            "an air start -- that fires MISSION_START/MISSION_START_IN_AIR "
            "instead. No per-mission latch: a repeat takeoff re-fires it, "
            "and the engine's own implicit self-check -- a row does not "
            "write if its switch is already observed at the target value "
            "-- makes an already-satisfied repeat a no-op, with no "
            "extra condition needed in the rule itself."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.OBSERV_ON: TriggerInfo(
        description=(
            'The pilot commands "Observ on", and the guidance unit is '
            "ready (refused outright, without firing this trigger, if it "
            "is not)."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.OBSERV_OFF: TriggerInfo(
        description=(
            'The pilot commands "Observ off". A violent manoeuvre can '
            "also force OBSERV off automatically, but that path does not "
            "fire this trigger -- it is the pilot-commanded path only."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.WEAPONS_ARM: TriggerInfo(
        description=(
            'The pilot commands "weapons armed", or starts an attack run '
            '("engage"), which arms the weapons safety bar automatically.'
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.WEAPONS_SAFE: TriggerInfo(
        description='The pilot commands "weapons safe".',
        cardinality="every_time",
    ),
    EffectorTrigger.MISSION_START: TriggerInfo(
        description=(
            "Fires exactly once at every DCS mission (re)start, whether "
            "the aircraft spawns on the ground or in the air -- once the "
            "mission clock runs (DCS starts paused on its briefing screen, "
            "so this can be minutes after the load), so param.light() is "
            "known. Without a running clock (no firing-events Hook) it "
            "fires after MISSION_START_CLOCK_WAIT_S of unpaused sim time."
        ),
        cardinality="once",
    ),
    EffectorTrigger.MISSION_START_IN_AIR: TriggerInfo(
        description=(
            "Fires exactly once at a DCS mission (re)start, only when the "
            "aircraft is already airborne at that moment -- never on a "
            "ground start. Fires right after MISSION_START, same poll, but may "
            "not fire at all if no fresh telemetry arrives within "
            "MISSION_START_RESOLVE_FALLBACK_S (30s default) of the "
            "mission start, e.g. a long load or a mission that starts "
            "paused."
        ),
        cardinality="once",
    ),
    EffectorTrigger.SEAT_PILOT: TriggerInfo(
        description=(
            "The player moves from the copilot seat to the pilot seat. "
            "Read from where the cockpit camera sits, so it fires on the "
            "seat change itself, not on any switch. Never on the seat the "
            "mission starts in, and not while a mission (re)start is still "
            "resolving."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.SEAT_COPILOT: TriggerInfo(
        description=(
            "The player moves from the pilot seat to the copilot "
            "(operator) seat. Same reading and the same exclusions as "
            "seat-pilot."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.ATTACK_RUN_START: TriggerInfo(
        description=(
            'The pilot starts an attack run ("engage ...") with guns, '
            "rockets or no weapon named, while no attack run is active. "
            "Re-engaging during a run fires nothing. An engage naming "
            "missiles fires attack-run-start-missiles instead, never both."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.ATTACK_RUN_START_MISSILES: TriggerInfo(
        description=(
            'The pilot starts an ATGM attack run ("engage ... missiles") '
            "while no attack run is active. Fires instead of "
            "attack-run-start, never with it."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.ATTACK_RUN_STOP: TriggerInfo(
        description=(
            "An attack run ends, however it ends: the pilot says "
            '"disengage", drops the target or cancels, or the contact is '
            "lost. Not on a mission (re)start, which drops every running "
            "sequence anyway."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.CONTROLS_TO_PLAYER: TriggerInfo(
        description=(
            "The controls go to the player: fd_mode moves from m1, m2 or "
            "taking into off, for any cause -- a voice release, a forced "
            "release (an unpark mode 1 cannot fly, Lua's own envelope "
            "self-release), or a reset. Not fired at mission start, since "
            "that is not a change of who holds the controls."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.CONTROLS_TO_PETROVICH: TriggerInfo(
        description=(
            "Petrovich takes the raw axes: fd_mode moves into m1 from "
            "anything else, for any cause -- a voice take, or the unpark "
            "mode 2 -> mode 1 path. Not fired on entering mode 2."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.HOVER_STOP: TriggerInfo(
        description=(
            "A mode-1 move up or down ends: a move down reaching its stop "
            "height, the stop word itself, a resulting speed goal above "
            "the hover boundary, the speed-up for control, or a park, "
            "unpark or handover. param.hover_end() names which (floor, "
            "hold, speed, pedal or mode)."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.HOVER_PED_NOTICE: TriggerInfo(
        description=(
            "A move up already running cannot climb on the right pedal "
            "left -- once per accepted move up, the move itself keeps "
            "running."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.ATGM_IMPACT: TriggerInfo(
        description=(
            "The ATGM run's tracked missile flight ends -- confirmed gone, "
            "or the backstop timer, whichever comes first. The code cannot "
            "tell a hit from a miss, so this fires either way."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.ATGM_RUN_END: TriggerInfo(
        description=(
            "The ATGM run ends, however it ends: disengage, drop target, "
            "cancel, lost contact, or an engage that switches weapon away "
            "from missiles mid-run. Not on a mission (re)start, which drops "
            "every running sequence anyway."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.MISSION_PHASE_CHANGE: TriggerInfo(
        description=(
            "The mission phase changes (read it with param.mission_phase()): "
            '"departure" on reaching the takeoff waypoint, "return" on '
            "reaching the landing waypoint after leaving the start. The "
            "first phase of a mission fires it too. Never on an air start "
            "or adopted mission, which have no phases."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.WAYPOINT_REACHED: TriggerInfo(
        description=(
            "Ownship comes within the capture radius of a later waypoint "
            "on the list Petrovich holds (read it with "
            "param.waypoint_reached()). WP0 at the start fires it too; a "
            "new list from the pilot's Send starts counting again."
        ),
        cardinality="every_time",
    ),
    EffectorTrigger.LAUNCH_AUTHORIZED: TriggerInfo(
        description=(
            "The 9K113 LAUNCH PERMITTED lamp has been lit for 1 s without a "
            "single dark frame -- once per lit interval; it fires again only "
            "after the lamp goes dark and then stays lit for 1 s again. Timed "
            "every frame by Export.lua and pushed by the collector, so it "
            "needs the current Export.lua and the collector's "
            "--body-events-url. Only on an aircraft with the 9K113."
        ),
        cardinality="every_time",
    ),
}


@dataclass(frozen=True, slots=True)
class SwitchRow:
    effector: str
    value: str
    petrovich_says: str = ""


@dataclass(frozen=True, slots=True)
class WaitRow:
    wait_s: float


Row = SwitchRow | WaitRow

# The wire limit for one-shot cockpit arg reads.
_MAX_READ_ARGS = 64


@dataclass(frozen=True, slots=True)
class EffectorTable:
    """A validated sequence and its optional host-assigned trigger origin.

    `label` names the rule file for logging. `origin` tracks work submitted
    during a built-in effector trigger dispatch until its last row completes.
    """

    rows: tuple[Row, ...]
    read_args: frozenset[int]
    step_delay_s: float | None
    label: str
    origin: EffectorTrigger | None = None


def make_effector_table(
    rows: list[Row],
    step_delay_s: float | None,
    label: str,
    registry: Mapping[str, EffectorDef],
    *,
    origin: EffectorTrigger | None = None,
) -> EffectorTable:
    """Validate switch names, values and the snapshot's wire arg limit."""
    args: set[int] = set()
    for row in rows:
        if isinstance(row, SwitchRow):
            effector = registry.get(row.effector)
            if effector is None:
                raise ValueError(f"unknown effector {row.effector!r}")
            if row.value not in effector.values:
                raise ValueError(
                    f"effector {row.effector!r} has no value {row.value!r}"
                )
            args.add(effector.arg)
    if len(args) > _MAX_READ_ARGS:
        raise ValueError(
            f"table's switches exceed the {_MAX_READ_ARGS}-arg wire bound "
            f"({len(args)} distinct args)"
        )
    return EffectorTable(tuple(rows), frozenset(args), step_delay_s, label, origin)
