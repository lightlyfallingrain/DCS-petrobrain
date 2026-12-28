"""Parses the startup-loaded sequence files (`config/sequences/
<aircraft-dir>/*.md`), one directory per aircraft.

**Pure, startup-time parsing. No engine, no poll-loop wiring**
(`belief.effector_engine` consumes what this returns) -- this
module's only job is to turn a directory of per-aircraft markdown-table
files into `dict[(aircraft, role, trigger), SequenceFile]`, each
validated against its *own* aircraft directory's already-resolved
`effector_registry.EffectorDef` mapping (a sequence file resolves
effectors only against its own aircraft's registry).

**A bad file is never fatal**: each file is validated alone and a
bad one is dropped with every error collected (not just the first);
every other file still loads. `load_sequences` never raises on bad
*content*. **Each aircraft directory is independent**: a bad
registry (or a missing one -- no subdirectory loaded for it) only drops
the sequences that live under that one directory.

Two tables per file: a 2-column header table naming exactly
`aircraft` / `petrovich-role` / `run-on-trigger` (the key for duplicate
detection, not the filename) plus, optionally, `step-delay-s`
(`_OPTIONAL_HEADER_KEYS`'s own docstring has why), and a 5-column data
table `condition | effector | value | petrovich-says | comment`. Each
data row is one of:

- a **switch row** -- `effector`/`value` name a registry entry and one
  of its `values`; `condition`, if present, is `<effector> = <value>`
  or `<effector> != <value>`, checked against the same registry;
- a **wait row** -- `condition` is `wait_s(<n>)`, every other cell
  blank;
- a **say-only row** (effector blank, `petrovich-says` set) -- reserved
  and rejected (reserved for a guidance-unit-ready trigger).

`EffectorTrigger` (below) is this module's own source of truth for which
`run-on-trigger` values are recognised, and the single place a trigger's
pilot-facing description and cardinality are recorded --
`body-layer/tools/render_triggers.py` renders both into `config/
sequences/triggers.md`. `effector_engine.py` imports this enum rather
than declaring its own, so there is exactly one declaration.
`KNOWN_TRIGGERS` is derived from it, never spelled out a second time."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final, Literal

from belief.effector_registry import EffectorDef, aircraft_dir_name


class EffectorTrigger(Enum):
    """The trigger names a sequence file's `run-on-trigger` header cell
    may name. `.value` is the exact `run-on-trigger`
    header string. See `TRIGGER_INFO` for each member's pilot-facing
    description and cardinality."""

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
            "explicit condition needed in the sequence file itself."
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

#: The trigger names a sequence file's `run-on-trigger` header cell may
#: name -- derived from `EffectorTrigger`, never spelled out separately.
KNOWN_TRIGGERS: Final[frozenset[str]] = frozenset(t.value for t in EffectorTrigger)

_REQUIRED_HEADER_KEYS: Final[tuple[str, ...]] = (
    "aircraft",
    "petrovich-role",
    "run-on-trigger",
)
#: Optional header params a file may add beside the three required ones
#: above -- present only when a file needs to say something the required
#: three cannot. `step-delay-s` (user's rule: SAU channel on/off changes
#: do not wait between them) overrides `belief.effector_engine.
#: EFFECTOR_SEQUENCE_STEP_DELAY_S` for every write in *this* file only --
#: the global ~1s spacing stays the default for every other sequence.
#: A file that omits it keeps the engine's own default unchanged.
_OPTIONAL_HEADER_KEYS: Final[tuple[str, ...]] = ("step-delay-s",)
_DATA_COLUMNS: Final[tuple[str, ...]] = (
    "condition",
    "effector",
    "value",
    "petrovich-says",
    "comment",
)

_WAIT_ROW_RE = re.compile(r"^wait_s\(\s*([0-9]+(?:\.[0-9]+)?)\s*\)$")
_CONDITION_RE = re.compile(r"^(\S+)\s*(!=|=)\s*(\S+)$")
_SEPARATOR_CELL_RE = re.compile(r"^:?-+:?$")


def _strip_petrovich_says(raw: str) -> str:
    """Strips surrounding whitespace, then one matching pair of quote
    characters, from a `petrovich-says` cell -- the
    pilot writes these cells quoted (`"observ on"`) so the markdown
    table reads cleanly; the quoting itself is not part of what
    `belief.effector_engine` speaks. Case/punctuation normalisation
    happens there, not here -- this is parse-time cell cleanup only."""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1].strip()
    return text


@dataclass(frozen=True, slots=True)
class Condition:
    """One row's gate, evaluated against the observed cockpit readback
    at the moment the row is reached -- `belief.effector_engine`'s job,
    not this module's; this module only validates that `effector`/`value`
    are names the registry actually knows."""

    effector: str
    op: Literal["=", "!="]
    value: str


@dataclass(frozen=True, slots=True)
class SwitchRow:
    condition: Condition | None
    effector: str
    value: str
    petrovich_says: str
    comment: str


@dataclass(frozen=True, slots=True)
class WaitRow:
    wait_s: float


Row = SwitchRow | WaitRow


#: The wire bound every one-shot `read_args` request shares with the
#: continuous `watch_args` feed (`aircraft-layer/src/schema/watched_args.py`'s
#: `MAX_WATCHED_ARGS`) -- stated again here (no cross-subproject import)
#: since this is the load-time check that ties a sequence file's own
#: `read_args` set to that runtime bound (a file whose set exceeds 64 is a
#: file error).
_MAX_READ_ARGS = 64


@dataclass(frozen=True, slots=True)
class SequenceFile:
    aircraft: str
    petrovich_role: str
    trigger: str
    rows: tuple[Row, ...]
    source_path: Path
    #: Every switch row's effector `.arg` union every explicit
    #: `condition`'s effector `.arg` -- computed once at load
    #: time, read once per run start and once after each `WaitRow`
    #: (`belief.effector_engine.advance`'s one-shot snapshot read). A
    #: condition that names another switch is included, deliberately.
    read_args: frozenset[int]
    #: The optional `step-delay-s` header param, parsed and range-checked
    #: already (`_parse_header`) -- `None` when the file did not set it,
    #: meaning "use `belief.effector_engine.
    #: EFFECTOR_SEQUENCE_STEP_DELAY_S`, like every other file."
    step_delay_s: float | None = None


@dataclass(frozen=True, slots=True)
class SequenceError:
    """One loader finding, collected rather than raised. `line` is
    the 1-indexed source line of the markdown table row that triggered
    it when known, `None` for a file-level or header-level problem."""

    file: str
    line: int | None
    reason: str


def _parse_tables(text: str) -> list[list[list[str]]]:
    """Splits a markdown document into its pipe-delimited tables. Each
    table is a list of rows, each row a list of trimmed cell strings; a
    separator row (`| --- | --- |`, optionally with alignment colons) is
    dropped, not returned as a row. Anything outside a `|...|` line (an
    HTML comment, blank lines, prose) ends the current table."""
    tables: list[list[list[str]]] = []
    current: list[list[str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("|") and line.endswith("|") and len(line) >= 2:
            cells = [c.strip() for c in line[1:-1].split("|")]
            if all(_SEPARATOR_CELL_RE.fullmatch(c) for c in cells):
                continue
            current.append(cells)
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def _parse_header(
    filename: str, table: list[list[str]]
) -> tuple[list[SequenceError], dict[str, str]]:
    if not table:
        return [
            SequenceError(file=filename, line=None, reason="header table is empty")
        ], {}
    head_row = [c.lower() for c in table[0]]
    if head_row != ["file-param", "for"]:
        return [
            SequenceError(
                file=filename,
                line=None,
                reason=f"header table must start with 'file-param | for', got {table[0]!r}",
            )
        ], {}

    values: dict[str, str] = {}
    for row in table[1:]:
        if len(row) != 2:
            return [
                SequenceError(
                    file=filename, line=None, reason=f"malformed header row: {row!r}"
                )
            ], {}
        key, value = row
        values[key] = value

    missing = [k for k in _REQUIRED_HEADER_KEYS if k not in values]
    extra = [
        k
        for k in values
        if k not in _REQUIRED_HEADER_KEYS and k not in _OPTIONAL_HEADER_KEYS
    ]
    if missing or extra:
        return [
            SequenceError(
                file=filename,
                line=None,
                reason=(
                    f"header must have exactly {_REQUIRED_HEADER_KEYS}, "
                    f"optionally {_OPTIONAL_HEADER_KEYS}; "
                    f"missing={missing}, extra={extra}"
                ),
            )
        ], {}

    if "step-delay-s" in values:
        raw_step_delay = values["step-delay-s"]
        try:
            step_delay_value = float(raw_step_delay)
        except ValueError:
            return [
                SequenceError(
                    file=filename,
                    line=None,
                    reason=f"step-delay-s must be a number, got {raw_step_delay!r}",
                )
            ], {}
        if not math.isfinite(step_delay_value) or step_delay_value < 0:
            return [
                SequenceError(
                    file=filename,
                    line=None,
                    reason=(
                        "step-delay-s must be a finite number >= 0, got "
                        f"{raw_step_delay!r}"
                    ),
                )
            ], {}

    trigger = values["run-on-trigger"]
    if trigger not in KNOWN_TRIGGERS:
        return [
            SequenceError(
                file=filename,
                line=None,
                reason=f"unknown trigger {trigger!r}; known triggers: {sorted(KNOWN_TRIGGERS)}",
            )
        ], {}

    return [], values


def _parse_data_table(
    filename: str, table: list[list[str]], registry: Mapping[str, EffectorDef]
) -> tuple[list[SequenceError], list[Row]]:
    if not table:
        return [
            SequenceError(file=filename, line=None, reason="data table is empty")
        ], []
    head_row = [c.lower() for c in table[0]]
    if head_row != list(_DATA_COLUMNS):
        return [
            SequenceError(
                file=filename,
                line=None,
                reason=f"data table header must be {_DATA_COLUMNS}, got {table[0]!r}",
            )
        ], []

    errors: list[SequenceError] = []
    rows: list[Row] = []
    for line_no, cells in enumerate(table[1:], start=2):
        if len(cells) != len(_DATA_COLUMNS):
            errors.append(
                SequenceError(
                    file=filename,
                    line=line_no,
                    reason=f"malformed row: expected {len(_DATA_COLUMNS)} cells, got {cells!r}",
                )
            )
            continue
        condition_s, effector_s, value_s, says_s, comment_s = cells
        says_s = _strip_petrovich_says(says_s)

        wait_match = _WAIT_ROW_RE.match(condition_s)
        if wait_match is not None:
            if effector_s or value_s or says_s:
                errors.append(
                    SequenceError(
                        file=filename,
                        line=line_no,
                        reason=f"wait row must leave effector/value/petrovich-says blank: {cells!r}",
                    )
                )
                continue
            rows.append(WaitRow(wait_s=float(wait_match.group(1))))
            continue

        if not effector_s and says_s:
            errors.append(
                SequenceError(
                    file=filename,
                    line=line_no,
                    reason="say-only rows arrive with the guidance-unit-ready trigger",
                )
            )
            continue

        if not effector_s or not value_s:
            errors.append(
                SequenceError(
                    file=filename,
                    line=line_no,
                    reason=f"malformed row: a switch row needs both effector and value: {cells!r}",
                )
            )
            continue

        effector_def = registry.get(effector_s)
        if effector_def is None:
            errors.append(
                SequenceError(
                    file=filename,
                    line=line_no,
                    reason=f"unknown effector {effector_s!r}",
                )
            )
            continue
        if value_s not in effector_def.values:
            errors.append(
                SequenceError(
                    file=filename,
                    line=line_no,
                    reason=f"unknown value {value_s!r} for effector {effector_s!r}",
                )
            )
            continue

        condition: Condition | None = None
        if condition_s:
            cond_match = _CONDITION_RE.match(condition_s)
            if cond_match is None:
                errors.append(
                    SequenceError(
                        file=filename,
                        line=line_no,
                        reason=f"malformed condition: {condition_s!r}",
                    )
                )
                continue
            cond_effector, op, cond_value = cond_match.groups()
            cond_effector_def = registry.get(cond_effector)
            if cond_effector_def is None:
                errors.append(
                    SequenceError(
                        file=filename,
                        line=line_no,
                        reason=f"unknown effector {cond_effector!r} in condition",
                    )
                )
                continue
            if cond_value not in cond_effector_def.values:
                errors.append(
                    SequenceError(
                        file=filename,
                        line=line_no,
                        reason=f"unknown value {cond_value!r} for effector {cond_effector!r} in condition",
                    )
                )
                continue
            assert op in ("=", "!=")
            op_literal: Literal["=", "!="] = "!=" if op == "!=" else "="
            condition = Condition(
                effector=cond_effector, op=op_literal, value=cond_value
            )

        rows.append(
            SwitchRow(
                condition=condition,
                effector=effector_s,
                value=value_s,
                petrovich_says=says_s,
                comment=comment_s,
            )
        )

    if errors:
        return errors, []
    return [], rows


def _compute_read_args(
    rows: list[Row], registry: Mapping[str, EffectorDef]
) -> frozenset[int]:
    """Every switch row's effector `.arg`, union every explicit
    `condition`'s effector `.arg`. Every name here already
    resolved against `registry` in `_parse_data_table`, so a direct
    index is safe."""
    args: set[int] = set()
    for row in rows:
        if isinstance(row, SwitchRow):
            args.add(registry[row.effector].arg)
            if row.condition is not None:
                args.add(registry[row.condition.effector].arg)
    return frozenset(args)


@dataclass(frozen=True, slots=True)
class EffectorTable:
    """A table built by a Lua rule (`effector.sequence()`) -- the same rows a `.md` file
    loads into, run by the same `belief.effector_engine` row runner, so
    nothing downstream can tell where the rows came from. No `condition`
    column (Lua `if` does it), so every `SwitchRow.condition` is
    `None`. `label` names the rule file, for log lines only."""

    rows: tuple[Row, ...]
    read_args: frozenset[int]
    step_delay_s: float | None
    label: str


def make_effector_table(
    rows: list[Row],
    step_delay_s: float | None,
    label: str,
    registry: Mapping[str, EffectorDef],
) -> EffectorTable:
    """Builds an `EffectorTable`, computing `read_args` the way a `.md`
    file's load does. Raises `ValueError` for an effector or value
    `registry` does not know, or a row set past the `read_args` wire
    bound -- the checks a `.md` file fails to load on."""
    for row in rows:
        if isinstance(row, SwitchRow):
            effector = registry.get(row.effector)
            if effector is None:
                raise ValueError(f"unknown effector {row.effector!r}")
            if row.value not in effector.values:
                raise ValueError(
                    f"effector {row.effector!r} has no value {row.value!r}"
                )
            if row.condition is not None:
                raise ValueError("a Lua table row has no condition (U3)")
    read_args = _compute_read_args(rows, registry)
    if len(read_args) > _MAX_READ_ARGS:
        raise ValueError(
            f"table's switches exceed the {_MAX_READ_ARGS}-arg wire bound "
            f"({len(read_args)} distinct args)"
        )
    return EffectorTable(
        rows=tuple(rows),
        read_args=read_args,
        step_delay_s=step_delay_s,
        label=label,
    )


def _load_one_file(
    path: Path, registry: Mapping[str, EffectorDef]
) -> tuple[list[SequenceError], SequenceFile | None]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [
            SequenceError(file=path.name, line=None, reason=f"cannot read file: {exc}")
        ], None

    tables = _parse_tables(text)
    if len(tables) != 2:
        return [
            SequenceError(
                file=path.name,
                line=None,
                reason=f"expected exactly 2 markdown tables (header, data), found {len(tables)}",
            )
        ], None
    header_table, data_table = tables

    header_errors, header = _parse_header(path.name, header_table)
    if header_errors:
        return header_errors, None

    data_errors, rows = _parse_data_table(path.name, data_table, registry)
    if data_errors:
        return data_errors, None

    read_args = _compute_read_args(rows, registry)
    if len(read_args) > _MAX_READ_ARGS:
        return [
            SequenceError(
                file=path.name,
                line=None,
                reason=(
                    f"file's switches exceed the {_MAX_READ_ARGS}-arg wire "
                    f"bound after dedupe ({len(read_args)} distinct args)"
                ),
            )
        ], None

    step_delay_s = float(header["step-delay-s"]) if "step-delay-s" in header else None

    return [], SequenceFile(
        aircraft=header["aircraft"],
        petrovich_role=header["petrovich-role"],
        trigger=header["run-on-trigger"],
        rows=tuple(rows),
        source_path=path,
        read_args=read_args,
        step_delay_s=step_delay_s,
    )


def load_sequences(
    sequences_dir: Path,
    registries: Mapping[str, Mapping[str, EffectorDef]],
) -> tuple[dict[tuple[str, str, str], SequenceFile], list[SequenceError]]:
    """Returns `(sequences_by_key, errors)`, keyed by
    `(aircraft, petrovich_role, trigger)` -- the key for duplicate
    detection (not the filename).

    `sequences_dir` holds one subdirectory per aircraft, e.g.
    `config/sequences/mi-24p/`; `registries` is `effector_registry.
    load_registries_by_aircraft`'s own return shape, keyed by that same
    directory name. A sequence file is validated against *only* its own
    aircraft directory's registry -- if that directory has no entry in
    `registries` at all (its registry failed to load, or was never
    loaded), every file under it fails its own "unknown effector" check
    against an empty mapping, the same cascade `effector_registry.
    load_registry`'s own docstring describes for a single bad file.

    `switch-reference.md` (the generated human-readable control list,
    not a sequence file) is skipped by extension-and-name rather than by
    content sniffing. Every `*.md` file is read regardless of load order
    (subdirectories and files both sorted, for determinism); a duplicate
    `(aircraft, role, trigger)` key across two or more files -- whether
    in the same aircraft directory or, in principle, two different ones
    whose headers happen to agree -- drops every file sharing it, with
    one error per dropped file (neither silently wins). A file whose own
    `aircraft` header does not map
    (via `aircraft_dir_name`) to the directory it was actually found in
    is its own, separate file error -- it is never silently
    resolved against the directory it happens to sit in, nor against the
    directory its header names."""
    errors: list[SequenceError] = []
    parsed: list[tuple[Path, SequenceFile]] = []

    if not sequences_dir.is_dir():
        return {}, errors

    for aircraft_dir in sorted(p for p in sequences_dir.iterdir() if p.is_dir()):
        registry = registries.get(aircraft_dir.name, {})
        for path in sorted(aircraft_dir.glob("*.md")):
            if path.name == "switch-reference.md":
                continue
            file_errors, sequence_file = _load_one_file(path, registry)
            if file_errors:
                errors.extend(file_errors)
                continue
            assert sequence_file is not None
            expected_dir = aircraft_dir_name(sequence_file.aircraft)
            if expected_dir != aircraft_dir.name:
                errors.append(
                    SequenceError(
                        file=path.name,
                        line=None,
                        reason=(
                            f"aircraft {sequence_file.aircraft!r} maps to "
                            f"directory {expected_dir!r}, but this file is "
                            f"under {aircraft_dir.name!r}"
                        ),
                    )
                )
                continue
            parsed.append((path, sequence_file))

    by_key: dict[tuple[str, str, str], list[tuple[Path, SequenceFile]]] = defaultdict(
        list
    )
    for path, sequence_file in parsed:
        key = (
            sequence_file.aircraft,
            sequence_file.petrovich_role,
            sequence_file.trigger,
        )
        by_key[key].append((path, sequence_file))

    result: dict[tuple[str, str, str], SequenceFile] = {}
    for key, entries in by_key.items():
        if len(entries) > 1:
            names = sorted(path.name for path, _ in entries)
            for path, _ in entries:
                others = [n for n in names if n != path.name]
                errors.append(
                    SequenceError(
                        file=path.name,
                        line=None,
                        reason=f"duplicate (aircraft, role, trigger) {key} also defined in {others}",
                    )
                )
            continue
        ((path, sequence_file),) = entries
        result[key] = sequence_file

    return result, errors
