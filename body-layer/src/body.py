"""The crew session's poll loop and CLI entrypoint. Polls ownship telemetry
from the aircraft layer plus whatever `PerceptionSource`s it is given,
feeds every `Observation` into a `belief.contacts.ContactStore`
(`ConsolePerceptionRunner`), and drives `belief.crew_console.CrewConsole` --
the player-facing crew session -- on top of it. `main()` is the one place
that plugs in concrete tiers (`perception.hybrid_source.
HybridPerceptionSource` and `perception.naked_eye_source.
NakedEyePerceptionSource`) and drives the poll loop, kept as thin CLI
wiring, separate from `ConsolePerceptionRunner`'s own tier-agnostic logic.

**Two sources, no `CompositePerceptionSource`**: `main()` builds a plain
`list[PerceptionSource]`, polled every tick and concatenated before
ingestion -- `PerceptionSource.poll()` already returns `list[Observation]`,
so no new type is needed to combine multiple sources' output. Revisit only
if a third source or real fusion logic makes a composite class earn its
keep.

**The belief-consuming poll loop**: both sources are built at
`emit_mode="every_poll"` (source-level debounce would starve the belief
layer of the continuity `belief.decay`'s certainty ladder needs) and drive
`ConsolePerceptionRunner`, which ingests+ticks a `belief.contacts.
ContactStore` each poll, printing a periodic contact/observation-count
line.

`main()` runs `ConsolePerceptionRunner.run_once()` on a background daemon
thread (`_run_crew_text_poll_loop`) while the foreground thread drives
`CrewConsole`'s own REPL against the same `ContactStore` the poll loop is
filling. `ConsolePerceptionRunner.last_t_sim` is the seam between the two:
the poll thread updates it every poll, the REPL thread reads it as
`now_sim` for whatever command the user just typed.

**Thread-affine `sqlite3.Connection`**: `_run_crew_text_poll_loop` opens
its own `world_model_conn` (via `open_world_model`) and builds its own
`sources` (via `_build_sources`) *on the poll thread itself*, since
`sqlite3.Connection`s are thread-affine by default
(`check_same_thread=True`, and `open_world_model` never overrides that) --
a connection opened on one thread and queried from another raises
`sqlite3.ProgrammingError` on first use. `main()` still constructs
`ConsolePerceptionRunner` up front with an empty `sources` list -- its
`store`/`output`/`last_t_sim` fields are safe to share across threads, only
`sources` (and the connection it holds) needs to move. The same applies to
`ConsolePerceptionRunner.enrichment`, built on the poll thread and holding
*that thread's* `world_model_conn`: the REPL side builds its own REPL-
thread-local `sqlite3.Connection`/`EnrichmentContext` instead of reading
`runner.enrichment` at all.

**`mission_phase_tracker`**: `belief.mission_phase.MissionPhaseTracker`,
held alongside (not inside) `EnrichmentContext` -- mission phase isn't
world-model/ownship-shaped state, it has its own lifecycle.
`_advance_mission_briefing` rebuilds it whenever `runner.mission_reading`'s
route/phases actually change (its own docstring has the mechanism);
`main()` never builds one at startup. The *same* tracker instance is
threaded into `ConsolePerceptionRunner` (`.update()`, poll thread) and into
`get_situation`'s `mission_phase` fact (`.current_phase()`, REPL thread) --
the same write-thread/read-thread split `EnrichmentContext.ownship` uses,
deliberately, to avoid reproducing the sqlite thread-affinity defect class
in a new field. `None` until the first route/reading lands this mission: a
true no-op, `get_situation`'s `mission_phase` fact is absent entirely.

**The player-facing crew session**: runs `belief.crew_console.CrewConsole`.
After each `runner.run_once()`, it applies whatever `engage`/`disengage`
transition the previous poll's command dispatch left and calls
`crew_console.drain_attack_run(...)` **immediately before** the next call
(a guidance line wins the tick by being drained first), then
`crew_console.drain_events(runner.last_t_sim)` so newly ticked lifecycle
events get spoken through `belief.speech.route_event`, then
`crew_console.drain_pending_positional_replies(runner.last_t_sim)` so any
positional readback deferred while the channel was modeled busy gets
spoken once it clears, and `crew_console.drain_brain(runner.last_t_sim)`
right after it, so whatever the brain has decided since the last poll gets
drained, revalidated against current belief, and spoken.
`--brain-client http|debug|null` selects which `belief.escalation.
BrainClient` handles escalated utterances -- `http` (requires
`--brain-url`) talks to a real `brain-layer` instance and speaks its
replies; `debug`, the default, prints escalations to stderr for session
visibility; `null` is silent. `debug`/`null` never produce spoken output.

**Gaze steers the naked-eye channel**: `ConsolePerceptionRunner.run_once`
resolves whichever ownship-relative `scan_area` command is currently
pending (`_active_gaze`) and assigns the resulting `perception.gaze.
ScanPlan` onto whichever of `self.sources` is a `NakedEyePerceptionSource`
(`_apply_active_gaze`), every poll, before the sources are polled -- this
is what makes a spoken "scan left" command change what Petrovich can
actually see, not just register a belief-level attention area. No command
pending means `perception.gaze.FREE_SCAN_PLAN` (the default o'clock scan
loop, not "no restriction") -- see `perception.gaze`'s own module
docstring for the free-scan/commanded-scan split. `ConsolePerceptionRunner.
scan_plan` keeps that same resolved value visible after `run_once` returns.

**Speech in and out are always on**: `main()` builds one
`belief.audio_client.AudioAdapterClient` from the required
`--audio-adapter-url` and passes it as `CrewConsole.speech_client`, so
every line `CrewConsole` speaks is synthesized and made audible via
`audio-adapter`'s `POST /speak`. The poll loop also polls/dispatches
recognised speech transcripts via the same client's
`GET /transcripts/poll`, through `CrewConsole.handle_transcript`. If
`audio-adapter` is unreachable, start-up and the poll loop continue
regardless -- see `ConnectionReporter` and the "Audio adapter unreachable"
note below; Petrovich simply stays silent until it answers.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import itertools
import logging
import math
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final, Literal, TextIO, cast

import tuning
from aircraft_client import AircraftLayerClient, AircraftLayerError
from audio_events_api import DEFAULT_PORT as AUDIO_EVENTS_DEFAULT_PORT
from audio_events_api import AudioEventInbox, AudioEventsApiServer
from belief import template_pick, voice_clarify, voice_repair
from belief.ai_pilot_wheel import (
    CBTM_BREAK_ACTIONS,
    AiPilotWheelGoal,
    ParkedFlightState,
    advance_parked_flight_state,
    altitude_ref_from_letter,
    cbtm_apply_align,
    cbtm_apply_align_for_launch,
    clear_hvrt_direction,
    decide_ai_pilot_wheel,
    goal_param_for_wire,
    payload_count_dropped,
    seat_change,
    seed_recovery_goal,
    set_hvrt_direction,
    set_parked_altitude,
    set_parked_heading,
    set_parked_speed,
)
from belief.aircraft_config import (
    EQUIPMENT_9K113,
    EQUIPMENT_AI_PILOT_WHEEL,
    EQUIPMENT_FLIGHT_MODE1,
    AircraftConfig,
    equipment_in_dir,
    known_aircraft_types,
    load_aircraft_config,
)
from belief.altimeter_qnh_sync import (
    AltimeterQnhSyncState,
    advance_altimeter_qnh_sync,
    start_altimeter_qnh_sync,
)
from belief.area_picture import AreaPicture
from belief.atgm_config import default_atgm_config_path, load_atgm_config
from belief.atgm_run import AtgmInputs, AtgmPhase, AtgmRunState
from belief.atgm_run import Fire as AtgmFire
from belief.atgm_run import SelectStation as AtgmSelectStation
from belief.atgm_run import decide as decide_atgm_run
from belief.attack_run import AttackRunState, remembered_target_alt_m
from belief.attention import (
    _SECTOR_CENTER_DEG,
    _SECTOR_HALF_WIDTH_DEG,
    effective_attention,
)
from belief.audio_client import AudioAdapterClient, AudioAdapterError
from belief.brain_client import BrainLayerClient
from belief.briefing import (
    MI_BUSY_PHASES,
    BriefingState,
    MissionReading,
    advance_briefing_state,
)
from belief.contacts import Contact, ContactStore
from belief.crew_console import HELP_TEXT as CREW_TEXT_HELP_TEXT
from belief.crew_console import (
    ON_GROUND_AGL_THRESHOLD_M,
    CrewConsole,
)
from belief.effector_engine import EffectorRunState, EffectorTrigger
from belief.effector_engine import advance as advance_effectors
from belief.effector_engine import drain_fired as drain_fired_effector_triggers
from belief.effector_engine import enqueue_table as enqueue_effector_table
from belief.effector_engine import fire_trigger as fire_effector_trigger
from belief.effector_engine import has_pending_trigger as has_pending_effector_trigger
from belief.effector_engine import request_write as request_effector_write
from belief.effector_registry import (
    EffectorDef,
    PolledSet,
    aircraft_dir_name,
    load_polled_config,
    load_registries_by_aircraft,
)
from belief.effector_sequences import (
    EffectorTable,
    Row,
    SwitchRow,
    WaitRow,
    make_effector_table,
)
from belief.enrichment import EnrichmentContext, relative_geometry
from belief.escalation import BrainClient, DebugPrintBrainClient, NullBrainClient
from belief.events import CONTACT_DETECTED, CONTACT_REACQUIRED
from belief.expected_area import (
    PROBE_POINTS_PER_CHECK,
    LookEvidence,
    area_fits_one_look,
    probe_points_for,
    relocation_warranted,
    resolve_checks,
)
from belief.flight_authority import (
    FLIGHT_REQUEST_ACCEPT_WINDOW_S,
    FlightAuthorityDecision,
    PendingFlightReadback,
    PendingTake,
    advance_flight_authority,
    controls_to_petrovich_edge,
    controls_to_player_edge,
    decide_carried_value_speech,
    decide_flight_speech,
    decide_pedal_binding_speech,
    hover_stop_edge,
    ped_notice_edge,
)
from belief.flight_control import (
    advance_flight_control_state,
    flight_control_limits,
    goal_request_fields,
)
from belief.iff import (
    Strength,
    briefed_callsigns,
    evaluate_iff,
    iff_context,
    judge_seen,
)
from belief.mission_phase import (
    HeldWaypointReachedTracker,
    MissionPhaseInfo,
    MissionPhaseTracker,
    MissionUnderstandingData,
    TaggedTheatre,
    value_arrived_edge,
)
from belief.mode1_switch_hold import (
    CORRECTION_LABEL as MODE1_HOLD_CORRECTION_LABEL,
)
from belief.mode1_switch_hold import ENTRY_LABEL as MODE1_HOLD_ENTRY_LABEL
from belief.mode1_switch_hold import HANDOVER_LABEL as MODE1_HOLD_HANDOVER_LABEL
from belief.mode1_switch_hold import correction_due as mode1_hold_correction_due
from belief.mode1_switch_hold import correction_rows as mode1_hold_correction_rows
from belief.mode1_switch_hold import enabled as mode1_hold_enabled
from belief.mode1_switch_hold import entry_rows as mode1_hold_entry_rows
from belief.mode1_switch_hold import handover_rows as mode1_hold_handover_rows
from belief.mode1_switch_hold import hold_table_queued as mode1_hold_table_queued
from belief.mode1_switch_hold import polled_args as mode1_hold_polled_args
from belief.optic_policy import (
    HANDS_BUSY_DURATION_S,
    SIGHT_SEARCH_FAR_M,
    SIGHT_SEARCH_NEAR_M,
    SIGHT_SEARCH_WIDE_FAR_M,
    SIGHT_SEARCH_WIDE_MID_M,
    SIGHT_STEADY_RATE_LIMIT_DEG_S,
    BoundedSightLook,
    LookTarget,
    OpticDecision,
    OpticPhase,
    OpticState,
    advance_sight_aim,
    angular_box_sweep,
    area_look_covers,
    deliberate_look_pending,
    is_steady,
    look_target_for,
    lower_binoculars,
    search_pattern,
)
from belief.optic_policy import decide as decide_optic
from belief.ptt_hold import PttHoldGate
from belief.sight_effector import (
    REQUIRED_POLLED_ARGS,
    GuidanceUnitState,
    launch_authorized_fires,
    write_sight_target,
)
from belief.sight_effector import refresh_readback as refresh_cockpit_switch_readback
from belief.sight_effector import sight_ready as guidance_unit_sight_ready
from belief.sight_head import SightHead, advance_sight_head, head_body_direction
from belief.speech_worker import SpeechWorker
from belief.tasks import TaskStore
from belief.terrain_ahead import (
    MAX_TERRAIN_POINTS,
    TerrainGrid,
    build_terrain_relay,
    compose_terrain_grid,
)
from belief.tool_api import (
    BRAIN_TOOLS_BY_NAME,
    ToolContext,
    ToolObservation,
    render_ref,
)
from belief.waypoints import WaypointList, waypoints_from_route
from belief_truth_log import BeliefTruthLogWriter
from connection_reporter import ConnectionReporter
from dcs_coords import dcs_to_wgs84, has_projection
from debug_api import DEFAULT_PORT as DEBUG_API_DEFAULT_PORT
from debug_api import DebugStateServer, SaidLog
from detection_trace_writer import DetectionTraceWriter
from expected_area_log import ExpectedAreaLogWriter
from eyesight_view import DEFAULT_MAX_LINES as EYESIGHT_DEFAULT_MAX_LINES
from eyesight_view import DEFAULT_RADIUS_M as EYESIGHT_DEFAULT_RADIUS_M
from eyesight_view import (
    believed_markers_from_contacts,
    ground_truth_markers_from_trace,
    relative_bearing_deg,
)
from eyesight_view import render_frame as render_eyesight_frame
from group_trace_log import GroupTraceLogWriter
from mission_memory import admission, marks
from mission_memory import query as mission_memory_query
from mission_memory.admission import FiredOnTracker, LostContactTracker
from mission_memory.entries import Entry, MarkPayload
from mission_memory.log import MissionMemoryLogWriter
from mission_memory.mark_geometry import (
    offset_from_mark,
    point_in_built_region,
    resolve_snail,
)
from mission_memory.store import MissionMemory
from mission_reading_client import MissionInterpreterClient
from perception.association import PLAYER_BUBBLE_RADIUS_M, SightCone
from perception.cockpit_mask import (
    STATION_CO_PILOT,
    cockpit_station,
    is_visible,
    mask_for,
)
from perception.detection_trace import DetectionTrace, DetectionTraceCollector
from perception.forest import ForestOcclusion
from perception.gaze import (
    FOCUS_CONE_HALF_WIDTH_DEG,
    FOCUS_DWELL_S,
    FREE_SCAN_PLAN,
    GLASS_BUDGET_PER_CYCLE_S,
    SCAN_CYCLE_PERIOD_S,
    SCAN_PLAN,
    SECTOR_WEDGE_DEG,
    SIGHT_AHEAD_LEGS,
    SIGHT_AHEAD_WINDOW_DWELL_S,
    SIGHT_SECTOR_WEDGE_DEG,
    AzimuthSweep,
    Gaze,
    ScanAzimuth,
    ScanBox,
    ScanPlan,
    SearchBox,
    _gaze_for_clock_hour,
    gaze_at,
    legs_within_wedge,
    scan_line_box,
    scan_point_box,
    sector_azimuth_span_deg,
    sector_legs_for,
)
from perception.geometry import (
    GeoPosition,
    alignment_direction,
    angular_delta_deg,
    heading_relative_to_body_relative,
    open_world_model,
    range_m,
    sector_runs_for_legs,
    world_direction_from_body,
)
from perception.hybrid_source import HybridPerceptionSource
from perception.light_level import MISSION_CLOCK_MAX_AGE_S, SIGHT_FULL_DARK_SUN_ELEV_DEG
from perception.light_level import light_factor as _optic_light_factor
from perception.light_level import sun_elevation_deg as _compute_sun_elevation_deg
from perception.naked_eye_source import FIRING_MAX_AGE_S as ATGM_OWN_FEED_MAX_AGE_S
from perception.naked_eye_source import NakedEyePerceptionSource
from perception.object_model import apparent_extent_m, distinctiveness_of, profile_for
from perception.optics import (
    BINOCULAR_OPTIC,
    SIGHT_NARROW_OPTIC,
    SIGHT_WIDE_OPTIC,
    UNAIDED_OPTIC,
    Optic,
    within_field_of_regard,
)
from perception.own_weapons import OwnWeaponTracker
from perception.source import Observation, OwnshipState, PerceptionSource
from perception.unit_sight import UnitSight
from perception.visibility import tier_ranges
from pov_view import DEFAULT_MAX_LINES as POV_DEFAULT_MAX_LINES
from pov_view import (
    pov_believed_markers_from_contacts,
    pov_ground_truth_markers_from_trace,
)
from pov_view import render_frame as render_pov_frame
from rules.actions import (
    ACTION_NAMESPACES,
    ActionContext,
    MarkActionOps,
    TableRowSpec,
    WaypointActionOps,
)
from rules.engine import FIRING_EVENTS_TRIGGER, RuleSet, run_rule, run_trigger_handlers
from rules.gates import active_modes
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from run_log_paths import per_run_log_path
from sight_trace_writer import SightTraceWriter
from speech_log import SpeechLogWriter
from store.reader import load_only_region
from store.theatre import is_theatre_name, same_theatre
from tuning import render_print_tuning, render_startup_block, validate_against_defaults
from waypoint_api import DEFAULT_PORT as WAYPOINT_API_DEFAULT_PORT
from waypoint_api import WaypointApiServer
from wingbrain.auto_status import AutomaticStatus
from wingbrain.commands import WingmanCommandError, parse_command
from wingbrain.contact_radio import ContactRadio
from wingbrain.flare_presenter import PRESENTATION_TIMEOUT_S, FlarePresenter
from wingbrain.manager import WingbrainManager
from wingbrain.mark_radio import MarkRadio
from wingbrain.radio import WingmanRadio, WingmanSpeech, callsign
from wingbrain.radio_client import (
    RADIO_CHECK_IN,
    RADIO_SAY_AGAIN,
    RadioAddressee,
    RadioClient,
    RadioRecoveryCall,
    valid_radio_addressee,
)
from wingbrain.radio_replies import WingmanReplies
from wingbrain.radio_worker import RadioWorker
from wingbrain.recovery_message import COCKPIT_RECOVERY_TRIGGER, RecoveryMessage
from wingbrain.recovery_radio import (
    SOURCE_MAX_AGE_S,
    AircraftPosition,
    RecoveryRadio,
    recovery_coordinates,
)
from wingbrain.triggers import WINGMAN_RECOVERY_UPDATE

logger = logging.getLogger(__name__)

#: Bounded fallback for the mission-start resolving window: how many
#: seconds of **wall clock** (not sim time, not a poll count -- see
#: `ConsolePerceptionRunner.mission_start_resolving_since_wall`'s own
#: docstring for why) `_run_crew_text_poll_loop` may wait for a fresh
#: ownship sample before giving up on `t_sim`-based freshness and firing
#: `MISSION_START` anyway, without `MISSION_START_IN_AIR` (the fallback
#: cannot tell a `t_sim` coincidence apart from no fresh sample at all,
#: and only the former is safe to classify airborne from). Two cases
#: reach this fallback. (1) The pathological coincidence: the restart
#: happens near `t_sim = 0` **and** the first fresh sample lands on the
#: exact same float as the baseline -- the `!=` check this backs up is
#: sound for the reason stated at its own call site -- the user,
#: confirming the underlying DCS fact: "Mission restart always resets the
#: mission elapsed timer in DCS" -- so this is rare and self-heals on the
#: next restart. (2) The far more ordinary case: no fresh sample has
#: arrived at all within the window -- a long mission-load screen, or
#: (common in DCS) a mission that starts paused and the pilot has not yet
#: un-paused. Case (2) does **not** self-heal: firing
#: `MISSION_START_IN_AIR` against `crew_console.on_ground` computed from
#: the stale previous-mission sample would classify this mission from the
#: wrong mission's data, uncorrected for the rest of the sortie -- so the
#: fallback fires `MISSION_START` (a one-shot setup hook that does not
#: depend on air state) but drops the `MISSION_START_IN_AIR` check
#: entirely rather than guess, and ends the takeoff-suppression window the
#: same way normal resolution does, so `on_ground`'s baseline is
#: re-established from the next sample without firing `TAKEOFF` on it.
#: 30 s is long enough that it is never reached by an ordinary restart
#: (which resolves on the very next poll, typically well under a second)
#: and short enough that case (1) still self-heals within the same sortie.
MISSION_START_RESOLVE_FALLBACK_S: Final[float] = tuning.real(
    "body.MISSION_START_RESOLVE_FALLBACK_S",
    30.0,
    lo=5.0,
    hi=120.0,
    status="judgement",
)

#: `[[BL-B184]]`: sim seconds `MISSION_START` waits, once the mission start has resolved and
#: its aircraft is latched, for the mission clock to run (two different readings) before firing
#: without it. Sim time, not wall time: DCS starts a mission paused on its briefing screen,
#: possibly for minutes, and the clock is not expected to run then. 15 s of flying time is many
#: of the Hook's 1 Hz readings, so only a missing or broken Hook reaches it.
MISSION_START_CLOCK_WAIT_S: Final[float] = tuning.real(
    "body.MISSION_START_CLOCK_WAIT_S",
    15.0,
    lo=3.0,
    hi=120.0,
    status="judgement",
)

#: How often body-layer re-sends its own process-start reset while
#: unconfirmed -- every seq-carrying send (mode 1's handover/goal
#: channel, mode 2's goal/CBTM channel) is held until `Export.lua`'s own
#: status lines echo back the epoch this process sent, so a longer
#: interval only ever delays how soon those channels can be used after a
#: body-layer (re)start, never changes what gets sent. 2 s is short
#: enough that an ordinary start (aircraft layer already up) confirms in
#: one or two resends, long enough that a resend storm never floods the
#: log while DCS/the collector is not up yet.
COMMAND_RESET_RESEND_INTERVAL_S: Final[float] = tuning.real(
    "body.COMMAND_RESET_RESEND_INTERVAL_S",
    2.0,
    lo=0.5,
    hi=30.0,
    status="judgement",
)

#: How long body-layer waits, once the aircraft layer's own flight-
#: control/AI-wheel status feed has produced at least one sample this
#: process, for its process-start reset to confirm before giving up on
#: silence and speaking up: a mismatched deployed
#: `Export.lua`/`Petrobrain/*.lua` (no `reset` op, so the epoch is never
#: echoed) otherwise holds every flight goal/take/break forever with no
#: trace but a DEBUG log line, while voice commands still sound
#: acknowledged. The clock starts only once a sample has arrived -- an
#: aircraft layer that is simply not up yet is not an error, and this
#: must never fire for that case (`_resolve_command_reset`'s own
#: docstring). 10 s is comfortably longer than an ordinary confirmation
#: (a couple of resends once the aircraft layer is up) and short enough
#: that a genuinely stale deployment is caught well inside the first
#: minute of a sortie.
COMMAND_RESET_CONFIRM_TIMEOUT_S: Final[float] = tuning.real(
    "body.COMMAND_RESET_CONFIRM_TIMEOUT_S",
    10.0,
    lo=2.0,
    hi=120.0,
    status="judgement",
)

#: The expected-area hold bound -- "the end of the glass step of B's
#: sector plus one poll: <= 4 + 12 + 1 ~ 17 s worst, ~ 5-8 s typical" --
#: `resolve_checks`'s own `deadline_s`: once this many real seconds have
#: passed with the look never completing *naturally*, the hold gives up
#: (`cannot_look`) rather than waiting forever. **A derived expression
#: over already-tunable constants, not a second tunable**
#: (`SCAN_CYCLE_PERIOD_S`/`GLASS_BUDGET_PER_CYCLE_S` are each already
#: `tuning.real` in `perception.gaze`, the same posture
#: `perception.gaze.WORST_REVISIT_S`/`body-layer/CLAUDE.md`'s own "I2"
#: coupling take for a bound built from several tunables rather than
#: inventing a new one). The "4" is one sector's worth of the free-scan
#: cycle under the *default* scan table; a commanded narrow sector's own
#: period can differ, so this is a stated approximation, not an exact
#: bound -- `resolve_checks`'s own fail-closed posture (a missed deadline
#: only ever makes a hold give up sooner/later, never wrong) is what
#: makes that an acceptable one.
_EXPECTED_AREA_HOLD_DEADLINE_S: Final[float] = (
    GLASS_BUDGET_PER_CYCLE_S + SCAN_CYCLE_PERIOD_S + 1.0
)


#: Mark elevation (user's rule) -- how long a mark keeps asking DCS for
#: its ground height before giving up (wall seconds). DCS answers about
#: once a second, so this is many tries; past it the mark simply stays
#: without a height rather than holding a terrain slot for the rest of
#: the mission. Bookkeeping, not a behaviour tunable: it does not change
#: what Petrovich sees, says or does.
MARK_ELEVATION_GIVE_UP_S = 30.0


@dataclass(frozen=True, slots=True)
class PendingMarkHeight:
    """One mark waiting for DCS's ground height: the mark entry as
    written, its point rounded to the wire's whole metres, and when it
    was first queued (wall clock, `MARK_ELEVATION_GIVE_UP_S`)."""

    mark: Entry
    point: tuple[int, int]
    queued_wall: float


@dataclass(frozen=True, slots=True)
class PendingWaypointHeight:
    """One waypoint waiting for DCS's ground height -- same relay as
    `PendingMarkHeight`. `generation` is the `WaypointList` generation the
    waypoint belongs to: a request from a list that has since been cleared
    or replaced is dropped, never written into the new one."""

    generation: int
    index: int
    point: tuple[int, int]
    queued_wall: float


PendingHeight = PendingMarkHeight | PendingWaypointHeight


@dataclass
class ConsolePerceptionRunner:
    """The crew session's belief-consuming poll loop. `sources` are expected
    to already be constructed at `emit_mode="every_poll"` (`main()`'s job,
    not this class's).

    `run_once` returns the poll's `Observation`s so a REPL/console can drive
    the same loop without re-deriving it.
    """

    aircraft_client: AircraftLayerClient
    #: Defaults to empty -- `main()` constructs this runner on the main
    #: thread before `sources` (and the sqlite connection they hold)
    #: exist, then has the poll thread populate this field with
    #: its own thread-local sources once it starts (see module docstring's
    #: thread-affinity note). Tests that don't care about thread-affinity still pass
    #: `sources` explicitly, same as before.
    sources: list[PerceptionSource] = field(default_factory=list)
    store: ContactStore = field(default_factory=ContactStore)
    #: `belief.tasks.TaskStore` -- ticked alongside `store` every poll (see
    #: `run_once`), the same hook point `ContactStore.tick` runs from.
    #: Shared with whichever `Console`/`CrewConsole` instance `main()`
    #: builds on top of this runner's `store`, since `scan-area`'s handler
    #: needs the same `TaskStore` the poll loop is ticking.
    tasks: TaskStore = field(default_factory=TaskStore)
    output: TextIO | None = None
    last_t_sim: float | None = None
    #: `--group-trace`. `None` (the default) is a true no-op -- `run_once`
    #: passes this straight through to `ContactStore.tick`'s own
    #: `group_trace_sink` keyword, which already defaults to `None`, so
    #: nothing changes for a run that never sets this field.
    group_trace_sink: Callable[[Mapping[str, object]], None] | None = None
    #: `--expected-area-log`. `None` (the default) is a true no-op --
    #: `_resolve_expected_area_checks` reads this field fresh each call,
    #: the same "plain field, no closure capturing it by value" shape
    #: `group_trace_sink` above has, so a mission-restart reroll
    #: (`_reroll_run_logs`) is simply reassigning it.
    expected_area_log_sink: Callable[[Mapping[str, object]], None] | None = None
    #: The world-model connection/theatre, set once by
    #: `_run_crew_text_poll_loop` at the same point it builds `sources` --
    #: both need the same thread-local `sqlite3.Connection` (see the module
    #: docstring's thread-affinity note), so `enrichment` cannot be
    #: constructed by `main()` on the main thread either.
    world_model_conn: sqlite3.Connection | None = None
    theatre: str | None = None
    #: `(theatre, store path)` behind `world_model_conn`, as one value so
    #: `_run_crew_text_repl` -- another thread, which opens its own
    #: connection -- always reads a matching pair, never a new theatre
    #: with the old path. `None` while no store is loaded (theatre not yet
    #: reported by DCS, or refusal mode).
    world_model_store: tuple[str, Path] | None = None
    #: Updated every poll (mirrors `last_t_sim`) -- not otherwise consumed
    #: by this class (`enrichment.ownship` below is the field
    #: `belief.enrichment.relative_geometry` actually reads), kept for
    #: parity with `last_t_sim`'s "latest telemetry snapshot" role and any
    #: future non-enrichment consumer.
    last_ownship_state: OwnshipState | None = None
    #: `(previous, latest)` ownship snapshots, replaced in one assignment so a
    #: rule on another thread never pairs samples from different polls;
    #: `param.ownship_velocity()` differences the two.
    ownship_pair: tuple[OwnshipState | None, OwnshipState | None] = (None, None)
    #: The player aircraft's configuration, latched by `latch_aircraft`
    #: from the first trustworthy ownship sample of the mission (BL-18:
    #: selected at mission start, held for the mission). `None` until
    #: then. Per-mission: a mission reset clears it.
    aircraft_config: AircraftConfig | None = None
    #: Set once a different type was seen after the latch, so the change
    #: is logged once per mission, not every poll.
    aircraft_change_logged: bool = False
    #: Live IAS, which `OwnshipState` does not carry. Set in `run_once`
    #: from the raw telemetry dict's own `"ias_mps"` field, alongside
    #: `last_ownship_state` above, since no other call site reads the raw
    #: dict at all. `None` before the first poll, same posture as
    #: `last_ownship_state`. Read by `belief.ai_pilot_wheel`'s own
    #: IAS-ceiling recovery check.
    last_ias_kmh: float | None = None
    #: The current telemetry sample's own `received_wall_clock_s` -- set in
    #: `run_once` from the same `GET /telemetry/latest` poll that fills
    #: `last_ownship_state`/`last_ias_kmh` above, so `PttHoldGate`'s
    #: staleness check reuses this poll rather than issuing a second
    #: request. Read from `SpeechWorker`'s own background thread (via the
    #: callable `main()` wires `PttHoldGate` with) -- a simple `float`
    #: read/write needs no lock here, unlike `speech_log_sink`'s own
    #: multi-field consistent-snapshot requirement (see that closure's
    #: docstring). `None` before the first poll, same posture as `last_
    #: ownship_state`.
    last_telemetry_received_wall_clock_s: float | None = None
    #: Built lazily on the first poll that has both real telemetry and a
    #: `world_model_conn`/`theatre` (i.e. always, once `_run_crew_text_poll_
    #: loop` has set those two), then updated in place every poll after --
    #: `EnrichmentContext.ownship` is mutable specifically so the same
    #: `WorldEnrichmentCache` persists across polls (see that dataclass's
    #: own docstring). Poll-thread-local -- `_run_crew_text_repl` never
    #: reads this field (it builds its own REPL-thread-local
    #: connection/cache instead, see that function's own docstring for why).
    enrichment: EnrichmentContext | None = None
    #: `belief.expected_area.area_visibility`'s `occluded` clause (forest
    #: at A's believed point), built lazily alongside `enrichment` above
    #: from the same `world_model_conn`/`theatre` (same
    #: lazy-build/invalidate-on-theatre-switch lifecycle; see `run_once`'s
    #: own build site and `_enter_refusal_mode`). Buildings are not here:
    #: the probe answers already test them.
    area_forest_occlusion: ForestOcclusion | None = None
    #: The mission-phase tracker, rebuilt by `_advance_mission_briefing`
    #: whenever the per-mission route/reading changes (there is no
    #: startup-time build), and shared as the *same* instance across the
    #: poll thread and the REPL/crew-text thread. `run_once` below is the
    #: only place that ever calls `.update()` on it (poll thread, write);
    #: `_run_console_repl`/`Console` only ever call `.current_phase()` on it
    #: (REPL thread, read) -- the same write-thread/read-thread split
    #: `last_t_sim`/`last_ownship_state` use, chosen deliberately to avoid
    #: reproducing the sqlite thread-affinity defect class. `None` (the
    #: default, before any route/reading has loaded this mission) is a true
    #: no-op: `run_once` never touches this field, `get_situation` reports
    #: no phase data.
    mission_phase_tracker: MissionPhaseTracker | None = None
    #: Per-mission briefing state, advanced once per poll by
    #: `belief.briefing.advance_briefing_state` (the one construction site
    #: besides this default; see that module's own docstring). **Not** in
    #: `reset_for_new_mission`'s preserved-field list below -- resets to
    #: this declared default on every mission (re)start, like
    #: `mission_phase_tracker` above; `_check_for_new_mission` captures this
    #: field's value *before* a reset fires (mirroring its own
    #: `pre_reset_t_sim` capture) so `advance_briefing_state` can still see
    #: what the previous mission's briefing state was, for exactly one
    #: purpose: deciding whether an in-flight MI run under the old key
    #: needs cancelling.
    briefing_state: BriefingState = field(default_factory=BriefingState)
    #: A take-off happened this mission and the brain's warm-up has not been
    #: asked for yet (`_warm_brain_when_due`). Resets with the mission.
    brain_warm_pending: bool = False
    #: The per-mission reading this briefing state has loaded so far --
    #: route-only once a cold/hot/air classification lands, replaced by
    #: the richer full reading once a cold start's MI run completes.
    #: `None` before anything has loaded, and again after every mission
    #: (re)start (same non-preserved shape as `briefing_state` above).
    #: `belief.mission_phase.MissionPhaseTracker` is rebuilt from this
    #: field's `route`/`phases` whenever it changes (`_advance_mission_
    #: briefing`'s own wiring, the sole source of `mission_phase_tracker`).
    mission_reading: MissionReading | None = None
    #: The mission waypoints Petrovich holds as reference points.
    #: **Preserved across a mission reset** (`reset_for_new_mission` passes
    #: it back in): the waypoint listener holds this same object, so a
    #: fresh one would leave the listener writing into a list nothing
    #: reads. A mission start clears it explicitly instead
    #: (`_clear_waypoints_for_mission_start`).
    waypoints: WaypointList = field(default_factory=WaypointList)
    #: Whether this mission's waypoint list has been set since the last
    #: mission start -- by the `.miz` route (`_load_route_waypoints`) or by
    #: MI's delete/set (`_on_waypoints_changed`, the listener thread; a
    #: single bool store). Once set, a later reading update never
    #: overwrites what the pilot sent. Not preserved: a reset makes it
    #: `False` again.
    waypoints_set_this_mission: bool = False
    #: Last waypoint reached on `waypoints` above (`param.waypoint_reached()`),
    #: updated beside `mission_phase_tracker`; resets with the mission and
    #: on every list replacement.
    held_waypoint_tracker: HeldWaypointReachedTracker = field(
        default_factory=HeldWaypointReachedTracker
    )
    #: The phase / held-list index the `mission-phase-change` /
    #: `waypoint-reached` triggers last saw (`value_arrived_edge`). Reset
    #: with the mission, so a new mission's first value fires again.
    trigger_seen_mission_phase: str | None = None
    trigger_seen_waypoint_reached: int | None = None
    #: The `perception.gaze.ScanPlan` this poll resolved (`_active_gaze`) --
    #: `FREE_SCAN_PLAN` until the first poll runs. A read, not new state:
    #: `run_once` already computes this every poll to hand it to
    #: `NakedEyePerceptionSource` (`_apply_active_gaze`); this field just
    #: keeps the same value visible to a poll loop that wants to show the
    #: pilot where Petrovich is currently looking without recomputing it or
    #: reaching into `self.sources` to find the naked-eye one back out.
    scan_plan: ScanPlan = field(default_factory=lambda: FREE_SCAN_PLAN)
    #: Replaced as one snapshot so rule handlers cannot mix poll directions and optics.
    rule_look: dict[str, str | float] | None = None
    rule_unit_sight: tuple[float, float, UnitSight] | None = None

    #: The binocular cycle's own state, carried across polls because the
    #: cycle spans them -- a glass phase begins at the end of one scan and
    #: ends several polls later. Replaced wholesale each poll rather than
    #: mutated, so the decision stays a pure function and a replay
    #: reproduces it exactly.
    optic_state: OpticState = field(default_factory=OpticState)

    #: `[[BL-B186]]`: the contacts Petrovich's open deliberate look covers,
    #: set by the poll loop from `CalloutScheduler.look_contact_ids` after
    #: each `drain_events`, read by the next poll's `decide_optic`.
    deliberate_look_ids: frozenset[str] = frozenset()
    #: Of those, the ones the optics are not done with after this poll's
    #: decision (`deliberate_look_pending`), for the next `drain_events`.
    #: `None` until the optics have decided once: a look then resolves at
    #: once.
    look_pending_ids: frozenset[str] | None = None

    #: The attack run's own phase, carried the same way `optic_state` is --
    #: replaced wholesale each poll, never mutated. `None` means "not
    #: engaged" (no standing selection, or selected but not yet
    #: `engage`d): `drain_attack_run` is a true no-op whenever this is
    #: `None`, and `_active_gaze` below only claims the gaze while it is
    #: not. Set to a fresh `AttackRunState()` by `_run_crew_text_poll_loop`
    #: the poll after `engage` is dispatched, and back to `None` the poll
    #: after `disengage` -- `CrewConsole` cannot replace this field
    #: directly (it lives on this class, not that one), so it leaves a
    #: one-shot `CrewConsole.attack_run_transition` signal for the poll
    #: loop to apply instead; see that field's own docstring.
    attack_run_state: AttackRunState | None = None

    #: The ATGM run's own companion state (`[[BL-B67]]`), carried the same
    #: way `attack_run_state` is -- replaced wholesale each poll, never
    #: mutated. `None` means "no ATGM run engaged" -- a bare
    #: `attack_run_state` (guns/rockets), no run at all, or a mission
    #: reset. Set by the same engage-apply block that sets
    #: `attack_run_state` (`_run_crew_text_poll_loop`'s own ordering
    #: comment there), from `crew_console.drain_atgm_engage`'s returned
    #: contact id; ended together with `attack_run_state` on
    #: disengage/drop target/lost contact/engage without `missiles` (see
    #: that method's own docstring). **Never** a field on `AttackRunState`
    #: itself -- see this module's own docstring for why.
    atgm_run_state: AtgmRunState | None = None

    #: The 9K113 guidance unit's own *observed* state, carried the same way
    #: `optic_state`/`attack_run_state` are -- replaced wholesale each poll
    #: via `replace()`, never mutated. `belief.sight_effector` carries only
    #: the readback; the *sequencing* state lives in `effector_state`
    #: below.
    guidance_unit_state: GuidanceUnitState = field(default_factory=GuidanceUnitState)

    #: Mode 2 -- Petrovich's belief about ED's AI-pilot wheel while the
    #: stick is parked. Same "replace wholesale, never mutate" shape as
    #: `guidance_unit_state` above; advanced every poll a real ownship
    #: state exists (`advance_parked_flight_state`,
    #: `belief.ai_pilot_wheel`). Activation is automatic; the goal channel
    #: is driven by `crew_console`'s one-shot transition fields
    #: (`ai_pilot_goal_transition`/`ai_pilot_level_flight_transition`/
    #: `ai_pilot_hvrt_transition`/`ai_pilot_hvrt_step_transition`).
    parked_flight_state: ParkedFlightState = field(default_factory=ParkedFlightState)

    #: The "send on change" cursor for the goal channel
    #: (`write_ai_pilot_goal`) -- the same `watch_args_last_sent_sim`
    #: shape just below, scoped to `ParkedFlightState.goal.goal_seq`
    #: instead of a sim-time resend timer: a message is sent only when
    #: the local `goal_seq` differs from the last one actually posted,
    #: never every poll. `None` before the first send or right after a
    #: mission reset, same "ordinary init field" reasoning `watch_args_
    #: last_sent_sim`'s own docstring gives.
    #: Holds the *internal* `AiPilotWheelGoal.goal_seq` version this
    #: process last sent for -- not the wire value, which is minted by
    #: `_next_command_seq` from the one shared counter below. Written only
    #: by `_apply_ai_pilot_wheel_goal`'s "set" branch; `hvrt_step` does not
    #: touch it (the wire value is decoupled from this internal version).
    ai_pilot_goal_last_sent_seq: int | None = None

    #: The body-layer process-start reset's own generation counter. A fresh
    #: value every process start (`default_factory`, never a bare
    #: module-level constant), deliberately **preserved** across a mission
    #: restart by `reset_for_new_mission`'s own pass-through list below --
    #: it names a fact about this process, not this mission, and
    #: regenerating it on every mission restart would force a pointless
    #: re-confirmation round trip for no benefit (`Export.lua`'s own echoed
    #: epoch is not reset by a mission restart either, see
    #: `flight_control.lua`'s/`ai_pilot_wheel.lua`'s own `reset()`).
    command_reset_epoch: int = field(default_factory=lambda: int(time.time() * 1000))
    #: The one body-layer counter minting the wire `seq` for every
    #: seq-carrying command to the aircraft layer: the `flight` channel's
    #: `seq`, `ai_pilot_goal`'s `goal_seq`, and the CBTM one-shot's
    #: `cbtm_seq` alike. Never reset across a mission restart (only a fresh
    #: process starts it at 0 again) and never reused -- `_next_command_seq`
    #: is the only writer.
    command_seq: int = 0
    #: Set once both mode 1's (`crew_console.flight_control_state.lua_
    #: reset_epoch`) and mode 2's (`parked_flight_state.lua_reset_
    #: epoch`) echo this process's own `command_reset_epoch` back --
    #: `_run_crew_text_poll_loop`'s own poll block is the one writer.
    #: Also preserved across a mission restart, same reasoning as the
    #: field above (and, once `True`, trivially true again on the very
    #: next poll even if it were not preserved, since Lua's own echo
    #: survives a mission restart too).
    command_reset_confirmed: bool = False
    #: `time.monotonic()` the reset was last (re)sent, or `None` before
    #: the first send this process -- the bounded-resend gate's own
    #: cursor (`COMMAND_RESET_RESEND_INTERVAL_S`). Preserved across a
    #: mission restart for the same reason as the two fields above,
    #: though in practice it is never read again once `command_reset_
    #: confirmed` is `True`.
    command_reset_last_sent_wall: float | None = None
    #: `time.monotonic()` the aircraft layer's own status feed was first
    #: seen with a sample while the reset was still unconfirmed, or
    #: `None` before that has happened this process -- `COMMAND_RESET_
    #: CONFIRM_TIMEOUT_S`'s own cursor (`_resolve_command_reset`).
    #: Preserved across a mission restart for the same reason as the
    #: three fields above.
    command_reset_unconfirmed_since_wall: float | None = None
    #: Set once `_resolve_command_reset` has logged/queued the "stale
    #: deployment" warning, so it fires at most once per process.
    #: Preserved across a mission restart, same reasoning.
    command_reset_warned: bool = False

    #: The effector-sequence engine's own run state (`belief.
    #: effector_engine.EffectorRunState`). Replaced wholesale each poll via
    #: `replace()`, same discipline as every other field here; **one
    #: construction site**, this `field(default_factory=...)` and
    #: mission-reset's re-run `__init__`.
    effector_state: EffectorRunState = field(default_factory=EffectorRunState)

    #: The sim time the continuous feed's `watch_args` install was last
    #: (re)sent, or `None` before the first poll or right after a mission
    #: reset. An **ordinary init field with a default**, not
    #: `field(default=..., init=False)` -- `reset_for_new_mission`'s re-run
    #: `__init__` does not reset the latter kind, so the first post-restart
    #: poll must re-send regardless of the resend timer.
    watch_args_last_sent_sim: float | None = None

    #: One-per-mission latches for the two startup/ops WARNINGs S4.5
    #: describes (feed unavailable; not confirmed after
    #: `WATCH_ARGS_UNCONFIRMED_WARN_S`) -- plain `bool`s, reset by the
    #: same mission-reset re-`__init__` as every other field here.
    watched_args_unavailable_warned: bool = False
    watch_args_unconfirmed_warned: bool = False

    #: `[[BL-B183]]`: the last sim time a mode-1 hold table was queued or still running, `None`
    #: before the first this mission (`belief.mode1_switch_hold.correction_due`).
    mode1_hold_last_busy_sim: float | None = None

    #: Petrovich's **simulated** 9K113 sight head (`[[BL-B80]]`) -- carried
    #: the same way `optic_state`/`guidance_unit_state` are, advanced once
    #: per poll by `advance_sight_head` inside `run_once`. This **is** his
    #: sight for perception; the real DCS sight is a best-effort slave of
    #: it.
    sight_head: SightHead = field(default_factory=SightHead)

    #: The `t_sim` of the most recent poll whose *applied* optic was
    #: sight-tier with `sight_head.mode == "free"` -- `None` until the
    #: first such poll. The one freshness stamp `belief.sight_head.
    #: select_sight_goal`'s "seen" row compares a look's own `t_look`
    #: against: a binocular/unaided look also produces an exact seen
    #: direction, and this is what keeps it from steering the sight. Set at
    #: the *end* of `run_once`, once this poll's percepts have actually been
    #: ingested -- the value `select_sight_goal` reads earlier in the *next*
    #: poll is therefore always one poll old, the same lag
    #: `observ_observed`'s own consumers accept.
    last_sight_look_sim: float | None = None

    #: Recent `(t_sim, pitch, bank, heading)` samples, oldest first -- the
    #: steadiness gate's only input. Bounded because it is a *rate*
    #: estimate: a longer history would let a manoeuvre a minute ago still
    #: forbid a look, which is the opposite of what the gate is for.
    attitude_history: deque[tuple[float, float, float, float]] = field(
        default_factory=lambda: deque(maxlen=ATTITUDE_HISTORY_LEN)
    )

    #: Recent `(t_wall, x, z)` ownship samples, oldest first, appended once
    #: per poll alongside the ownship sample (same shape as
    #: `_terrain_sent`'s own ring). `mark.here()`'s closure looks up the
    #: sample at or before a transcript's own PTT-release wall timestamp
    #: through `ownship_at_or_before` below, rather than reading this
    #: runner's live sample, so a mark taken during real recognition
    #: latency lands where the pilot actually was when he let go of the
    #: button, not where the aircraft has since moved to.
    ownship_history: deque[tuple[float, float, float]] = field(
        default_factory=lambda: deque(maxlen=OWNSHIP_HISTORY_DEPTH)
    )

    #: What this poll resolved to look through, kept visible for the same
    #: reason `scan_plan` is: a poll loop showing the pilot where Petrovich
    #: is looking should be able to say *through what* without recomputing
    #: the decision.
    optic: Optic = UNAIDED_OPTIC

    #: Which crew station's cockpit mask this poll's naked-eye source
    #: used, kept visible the same way `optic` is above -- `run_once`'s own
    #: `expected-area-look` evidence check and `--eyesight-view`'s
    #: rear-cutoff readout both read this rather than re-deriving it from
    #: `seat`.
    station: str = STATION_CO_PILOT

    #: The `(hour, fov_half_deg)` pair last actually pushed via
    #: `POST /command/look_direction`, or `None` before the first poll.
    #: "Pushed on change" is enforced here, one source of truth away from
    #: the Lua side's own `lastSentHour`/`lastSentFovHalfDeg` bookkeeping
    #: -- this field is this *process's* last push, the Hook script's is
    #: the mission-scripting state's last applied value; the two can
    #: legitimately differ for one push's worth of network/poll latency,
    #: which is why the join on the aircraft-layer side is tri-state, not
    #: an assumption that they always agree.
    _last_look_direction: tuple[int, int] | None = field(
        default=None, init=False, repr=False
    )

    #: The probe-points list last actually pushed via
    #: `POST /command/probe_points` ("on change", same posture as
    #: `_last_look_direction` above), and the `seq` it was pushed under
    #: (`ProbeAnswers.seq`-matched back against it). Empty list / `0`
    #: before the first push.
    _last_probe_points: tuple[tuple[int, int], ...] = field(
        default=(), init=False, repr=False
    )
    _last_probe_seq: int = field(default=0, init=False, repr=False)

    #: The terrain grid is composed and sent EVERY poll (never "on change",
    #: unlike the probe points above: position/heading change every poll
    #: by construction), so this is a small ring of recent `seq ->
    #: TerrainGrid` entries (the aircraft layer answers one poll behind at
    #: best) rather than a single "last sent" value -- `_apply_flight_
    #: requests` prunes it to `_TERRAIN_SENT_KEEP` entries each poll.
    #: `_terrain_seq` is the monotonic counter the next grid is sent under.
    _terrain_sent: dict[int, TerrainGrid] = field(
        default_factory=dict, init=False, repr=False
    )
    _terrain_seq: int = field(default=0, init=False, repr=False)

    #: Mark elevation (user's rule): marks still waiting for DCS's own
    #: ground height, oldest first. Each poll their points ride after the
    #: flight law's own grid on the same terrain-points send
    #: (`_compose_and_relay_terrain`); `_terrain_mark_sent` remembers which
    #: marks went out under which `seq` (same ring as `_terrain_sent`), and
    #: answered heights land in `_mark_heights_answered` until
    #: `_apply_mark_elevations` writes them into mission memory. All three
    #: are `default_factory` fields, so a mission reset's `__init__` re-run
    #: clears them -- a pending mark from the previous mission must never
    #: be written into the next one.
    _mark_heights_pending: list[PendingHeight] = field(
        default_factory=list, init=False, repr=False
    )
    #: Where `queue_mark_elevation` drops new requests. A mark can be set
    #: from the REPL thread as well as the poll thread, and only the poll
    #: thread touches `_mark_heights_pending`; `deque.append`/`popleft`
    #: are atomic, so this hand-off needs no lock.
    _mark_heights_incoming: deque[PendingHeight] = field(
        default_factory=deque, init=False, repr=False
    )
    _terrain_mark_sent: dict[int, tuple[PendingHeight, ...]] = field(
        default_factory=dict, init=False, repr=False
    )
    _mark_heights_answered: list[tuple[PendingHeight, float]] = field(
        default_factory=list, init=False, repr=False
    )

    #: `GET /line_of_sight/latest` is fetched by two independent call sites
    #: within one poll (`_resolve_expected_area_checks` and
    #: `_compose_and_relay_terrain`, both via `_get_line_of_sight_cached`
    #: below) for the identical cached collector snapshot. Keyed by the
    #: poll's own sim-time stamp (`ownship.t_sim`/`runner.last_t_sim`,
    #: the same value at both call sites this poll) rather than a
    #: separate "fetched this poll" flag, so a stale entry from a
    #: previous poll is simply a cache miss, never a correctness risk.
    #: Caches a failed fetch too (`None`) so the second call site does
    #: not retry a request the first one already found unreachable this
    #: poll.
    _los_cache: tuple[float, dict[str, object] | None] | None = field(
        default=None, init=False, repr=False
    )

    #: The previous poll's `ScanPlan.command_t_sim`, compared by identity
    #: change (`!=`) against this poll's own, never by heading-driven leg
    #: recomputation (which can change `commanded_legs`' own tuple value
    #: poll to poll for the *same* standing compass command without this
    #: changing). A genuinely new or cancelled scan command resets
    #: `optic_state.scan_sector_index`/`glass_recent_steps_s` -- a stale
    #: sector index from a different scan mode's own partition is
    #: meaningless under the new one. `None` before the first poll.
    _last_scan_command_t_sim: float | None = field(default=None, init=False, repr=False)

    #: The last `MissionStartEvent.sequence` this runner has seen, or `None`
    #: before the first poll of this process. `_check_for_new_mission`
    #: compares each poll's value against this field to detect a genuine
    #: DCS mission (re)start; `None` means "nothing has been checked yet",
    #: which is deliberately distinct from "sequence 0 was seen" -- the
    #: very first poll of a process must never reset (the process just
    #: started with clean state), even if the collector already holds a
    #: mission-start event from before body-layer connected. **Not** in
    #: `reset_for_new_mission`'s preserved-field list below (it resets to
    #: `None` along with every other per-mission field) -- `_check_for_new_
    #: mission` re-assigns it explicitly, after `_reset_mission_state`
    #: returns, to the sequence just processed, so a reset never leaves
    #: this field looking like "never checked" for the poll that follows.
    last_mission_start_sequence: int | None = None
    last_mission_start_receipt: float | None = None

    #: Whether `_check_for_new_mission` has seen the collector report *no*
    #: mission-start event at all (`GET /mission_start/latest` empty) while
    #: `last_mission_start_sequence` was still `None`. Once it has, the
    #: first event that then appears is a mission start this process
    #: watched arrive, not one that predates it, so it fires the
    #: mission-start triggers instead of being taken silently as the
    #: baseline (user: *"my mission-start-in-air effector sequence does not
    #: seem to run"* -- in the usual launch order, body-layer up, then the
    #: mission started, the first mission must fire too). An event already
    #: present at the first check -- body-layer started mid-mission -- still
    #: baselines silently, as does a first event marked as recovered.
    mission_start_absent_seen: bool = False

    #: Set together by `_check_for_new_mission` right after a genuine
    #: reset -- `True` means `EffectorTrigger.MISSION_START` has not fired
    #: yet for *this* mission (re)start. Resets to its declared default
    #: (`False`) on the next mission reset's re-run `__init__`, same as
    #: every other per-mission field -- a still-pending flag from a restart
    #: that is itself being superseded by another restart is replaced by
    #: this reset's own fresh `True`, assigned explicitly afterward, the
    #: same pattern `last_mission_start_sequence` uses.
    pending_mission_start_fire: bool = False

    #: Companion to `pending_mission_start_fire`: `True` means the
    #: airborne-or-not decision for `EffectorTrigger.MISSION_START_IN_AIR`
    #: (and whether `TAKEOFF` may fire at all) has not yet been made for
    #: this mission (re)start -- `_run_crew_text_poll_loop`'s poll block
    #: holds off firing *either* new trigger, and suppresses `TAKEOFF`
    #: entirely, for as long as this is `True`. Cleared one of two ways:
    #: the poll a fresh (non-stale) ownship sample is found -- also the
    #: poll `crew_console.on_ground`'s baseline is first established
    #: without a `TAKEOFF` edge -- or, if no fresh sample has arrived at
    #: all, the poll `MISSION_START_RESOLVE_FALLBACK_S` elapses, in which
    #: case the in-air classification is dropped rather than guessed (see
    #: that poll block's own comment, and `MISSION_START_RESOLVE_FALLBACK_S`'s
    #: declaration, for why the two cases cannot be told apart from body-layer's
    #: own telemetry).
    pending_mission_start_in_air_check: bool = False

    #: `True` once the mission start resolved (fresh sample or fallback) and
    #: `EffectorTrigger.MISSION_START` is still owed: it waits for this
    #: mission's aircraft latch (BL-18: late, never on the wrong aircraft)
    #: and for the mission clock to run (`[[BL-B184]]`: rules read the light
    #: at mission start; DCS starts paused on its briefing screen). See
    #: `_fire_owed_mission_start`. Per-mission, reset with every other such
    #: field.
    mission_start_awaiting: bool = False
    #: The `last_t_sim` when `mission_start_awaiting` was set, the anchor of
    #: `MISSION_START_CLOCK_WAIT_S` (sim time, so a pause does not count).
    mission_start_awaiting_since_t_sim: float | None = None
    #: `MISSION_START_IN_AIR` was decided while `MISSION_START` was still
    #: owed; it fires right after it, keeping the documented order.
    mission_start_in_air_owed: bool = False
    #: The mission-clock reading held immediately before the reset (`None`
    #: if none): the collector can keep serving it after a restart, so this
    #: mission never counts it as one of its own readings.
    mission_start_clock_baseline: tuple[float, int, int, int] | None = None
    #: Distinct mission-clock readings taken this mission. Two or more means
    #: the clock runs: a paused mission keeps reporting the same reading.
    light_level_clock_readings: int = 0

    #: The `last_t_sim` this runner held *immediately before* the reset
    #: that just set the two flags above -- `None` if no ownship sample
    #: had ever been read this process. `_run_crew_text_poll_loop` treats
    #: the first post-reset ownship sample whose own `t_sim` differs from
    #: this value as the first genuinely fresh one (mission-start
    #: detection can arrive a poll or more before `Export.lua` resumes
    #: sending, during which `GET /telemetry/latest` keeps serving the
    #: previous mission's last cached sample, bit-identical `t_sim` and
    #: all, every poll until a real one lands) -- see that poll block's
    #: own comment for why `!=` rather than `<` against this baseline.
    mission_start_fresh_sample_baseline_t_sim: float | None = None

    #: `time.monotonic()` at the poll `_check_for_new_mission` armed the
    #: two pending flags above -- `MISSION_START_RESOLVE_FALLBACK_S`'s own
    #: bounded-fallback clock. `None` whenever neither pending flag is set
    #: (the normal state outside a mission-start resolving window).
    #: Deliberately **wall-clock, not a poll count**: a poll-count bound
    #: would be relative to whatever `--poll-interval-s` happens to be
    #: (1.0 s default, but tests run it far faster to stay quick), so a
    #: count large enough to never mis-fire during this codebase's own
    #: fast-interval stale-cache tests (`test_stale_telemetry_at_mission_
    #: restart_does_not_decide_airborne` deliberately holds the resolving
    #: window open across several dozen such polls) would be too large to
    #: self-heal promptly at the real 1.0 s interval, and a count small
    #: enough to self-heal promptly there would misfire during those tests'
    #: fast polling. Wall-clock time has neither problem.
    mission_start_resolving_since_wall: float | None = None

    #: The current mission's operator-altimeter QNH closed-loop run, or
    #: `None` when there is nothing to sync (no `qnh` this mission, or not
    #: yet armed). Set by `_maybe_start_altimeter_qnh_sync`, called
    #: alongside `_maybe_switch_theatre` at both of `_check_for_new_
    #: mission`'s adoption sites -- QNH is the same kind of mission fact,
    #: learned at the same two moments, and (unlike `EffectorTrigger.
    #: MISSION_START`) needs no trusted ownship sample to act on.
    #: **Not** in `reset_for_new_mission`'s preserved-field list below --
    #: it resets to `None` on every mission (re)start like `last_
    #: mission_start_sequence`, and `_maybe_start_altimeter_qnh_sync`
    #: reassigns it explicitly afterward on both adoption sites, same
    #: pattern.
    altimeter_qnh_sync: AltimeterQnhSyncState | None = None

    #: The most recent `(abs_time_s, year, month, day)` this poll's `GET
    #: /firing/latest` `mission_clock` sub-wire actually reported, or
    #: `None` before any sample has ever been read this mission.
    #: `run_once` extrapolates `abs_time_s` forward between samples via
    #: `light_level_last_clock_model_time_s` below (the ownship model
    #: time the sample was captured at) rather than re-reading one every
    #: poll -- see `_resolve_sun_elevation_deg`'s own docstring for the
    #: full staleness/error handling this feeds.
    light_level_last_clock: tuple[float, int, int, int] | None = None
    #: The ownship `t_sim` (model time) at which `light_level_last_clock`
    #: above was captured -- the anchor `run_once` advances `abs_time_s`
    #: from on every later poll, until a fresher sample replaces both
    #: together.
    light_level_last_clock_model_time_s: float | None = None
    #: `time.monotonic()` the mission clock first became unreadable this
    #: mission (no sample has ever arrived, the most recent poll's read
    #: failed/was absent, **or** the most recent poll's read parsed fine
    #: but was byte-for-byte identical to `light_level_last_clock` -- a
    #: dead feed that keeps serving its last-ingested sample is not
    #: evidence of a new one), or `None` while the most recent poll read a
    #: genuinely new sample. Cleared the instant a genuinely new sample
    #: arrives; **not** cleared merely because a cached sample still exists
    #: to extrapolate from -- `run_once` reads the elapsed time against
    #: this to decide whether extrapolation is still trustworthy
    #: (`MISSION_CLOCK_MAX_AGE_S`) or whether to fail loud instead (user's
    #: rule: "mission should always have both readable. Error if not").
    light_level_unavailable_since_wall: float | None = None
    #: One-shot latch so the "mission clock unreadable" `logger.error`
    #: fires once per mission, not every poll -- same pattern as
    #: `command_reset_warned`/`watched_args_unavailable_warned` above.
    light_level_error_logged: bool = False
    #: This poll's own resolved sun elevation (`None` while no theatre is
    #: resolved -- the loud-refusal/not-yet-started state, where no
    #: source is polled anyway) -- cached here so `_run_crew_text_poll_
    #: loop`'s later `drain_attack_run` call (outside `run_once`) can
    #: reuse the exact value this poll's own `decide_optic`/naked-eye
    #: assignment already used, rather than recomputing it (and risking
    #: the two disagreeing because the ownship sample or clock moved on
    #: between the two calls).
    light_level_sun_elevation_deg: float | None = None
    #: `[[BL-B184]]`: whether this poll's `light_level_sun_elevation_deg` was computed from a
    #: mission-clock reading, not the full-dark placeholder used before the first reading and
    #: after the clock is lost. `param.light()` reads only a computed value.
    light_level_from_clock: bool = False

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start.
        Re-invokes `__init__` on this same object, passing through only the
        handful of fields that must survive the reset -- open
        network/sqlite handles and the shared `store`/`tasks` references
        (passed through **unchanged as objects** rather than cleared here:
        their own `reset_for_new_mission()` must already have run before
        this call, via `_reset_mission_state`'s explicit ordering).
        Everything else (`last_t_sim`, `last_ownship_state`, `enrichment`,
        `mission_phase_tracker`, `briefing_state`, `brain_warm_pending`,
        `mission_reading`, `scan_plan`, `optic_state`, `attack_run_state`,
        `atgm_run_state`,
        `guidance_unit_state`, `effector_state`, `watch_args_last_sent_sim`,
        `watched_args_unavailable_warned`, `watch_args_unconfirmed_warned`,
        `mode1_hold_last_busy_sim`,
        `sight_head`, `last_sight_look_sim`, `attitude_history`, `optic`,
        `_last_look_direction`, `last_mission_start_sequence`,
        `pending_mission_start_fire`, `pending_mission_start_in_air_check`,
        `mission_start_fresh_sample_baseline_t_sim`,
        `mission_start_resolving_since_wall`, `altimeter_qnh_sync`,
        `light_level_last_clock`, `light_level_last_clock_model_time_s`,
        `light_level_unavailable_since_wall`, `light_level_error_logged`,
        `light_level_sun_elevation_deg`, `light_level_from_clock`,
        `light_level_clock_readings`, `mission_start_awaiting`,
        `mission_start_awaiting_since_t_sim`, `mission_start_in_air_owed`,
        `mission_start_clock_baseline`) resets to its
        declared default (a mission (re)start drops every running/pending
        effector-sequence run with nothing carried over; the three
        mission-start-trigger fields reset to `False`/`False`/`None` here
        too -- `_check_for_new_mission` re-assigns them explicitly
        afterward, same pattern as `last_mission_start_sequence`).

        **`_last_look_direction` needs an explicit line, not just the
        re-invoked `__init__`.** It is declared `field(default=None,
        init=False, repr=False)` -- a plain `default`, not a
        `default_factory` -- and dataclasses only emits a `self.attr = ...`
        assignment inside the generated `__init__` for an `init=False`
        field when that field has a `default_factory`; a plain `default`
        on an `init=False` field is a class-level attribute, never
        reassigned per instance, so `self.__init__()` alone leaves a stale
        `_last_look_direction` untouched -- the exact silent-survivor class
        this method exists to prevent. Every other non-preserved field
        above is either an ordinary `init=True` field (reassigned as a
        constructor parameter) or a `default_factory` field (reassigned via
        a fresh factory call either way), so this is the one field this
        pattern does not cover for this class."""
        self.__init__(  # type: ignore[misc]
            aircraft_client=self.aircraft_client,
            sources=self.sources,
            store=self.store,
            tasks=self.tasks,
            output=self.output,
            group_trace_sink=self.group_trace_sink,
            world_model_conn=self.world_model_conn,
            theatre=self.theatre,
            world_model_store=self.world_model_store,
            command_reset_epoch=self.command_reset_epoch,
            command_reset_confirmed=self.command_reset_confirmed,
            command_reset_last_sent_wall=self.command_reset_last_sent_wall,
            command_reset_unconfirmed_since_wall=self.command_reset_unconfirmed_since_wall,
            command_reset_warned=self.command_reset_warned,
            command_seq=self.command_seq,
            # The listener holds this object; the mission start clears it
            # instead of replacing it.
            waypoints=self.waypoints,
        )
        self._last_look_direction = None
        self._last_scan_command_t_sim = None
        # Same `init=False` trap `_last_look_direction` above documents.
        self._last_probe_points = ()
        self._last_probe_seq = 0
        # `_terrain_sent` (a `default_factory=dict` field) is already
        # reassigned fresh by the `self.__init__()` re-invocation above;
        # `_terrain_seq` (a plain `default=0`, same trap as
        # `_last_probe_seq` above) needs this explicit line.
        self._terrain_seq = 0
        # `_los_cache` (a plain `default=None`, same `init=False` trap as
        # `_terrain_seq`/`_last_probe_seq` above) needs this explicit line
        # too: a cached snapshot from the mission that just ended must
        # never be read as this poll's answer under the new mission's own
        # sim-time stamps (which can coincide with the old ones after a
        # restart).
        self._los_cache = None

    def _refresh_iff(self) -> None:
        """Every contact's IFF belief and the pilot's areas onto
        `self.enrichment`, where every report's facts read them
        (`belief.tools._add_enrichment_facts`). Judged from belief and the
        briefing only (`belief.iff`): contacts seen since their last look
        are judged and held, then groups and the pilot's sides are combined
        over what is held."""
        if self.enrichment is None:
            return
        reading = self.mission_reading
        picture = reading.area_picture if reading is not None else AreaPicture()
        context = iff_context(
            reading.compact_artifact if reading is not None else None, picture
        )
        believed_enemy: dict[str, Strength] = {
            cid: "suspected" if facts.get("strength") == "suspected" else "plain"
            for cid, facts in self.enrichment.iff_facts.items()
            if facts.get("verdict") == "enemy"
        }
        judge_seen(
            context,
            self.store.contacts,
            self.store.groups,
            self.store.held_iff,
            self.store.iff_judged_at,
            believed_enemy,
        )
        beliefs = evaluate_iff(
            context,
            self.store.contacts,
            self.store.groups,
            self.store.pilot_iff,
            self.store.held_iff,
        )
        callsigns = briefed_callsigns(
            context, self.store.contacts, self.store.groups, beliefs
        )
        self.enrichment.iff_facts = {
            contact_id: {
                "verdict": belief.verdict,
                "strength": belief.strength,
                "basis": belief.basis,
                "friendly_position": belief.friendly_position,
                "hostile": belief.hostile,
                "pilot_set": belief.pilot_set,
                "contradicted_by": belief.contradicted_by,
                "callsign": callsigns.get(contact_id),
            }
            for contact_id, belief in beliefs.items()
        }
        self.enrichment.area_picture = picture

    def flown_aircraft_dir(self) -> str | None:
        """The latched aircraft's config directory name, `None` before the
        latch -- the key its effector registry and polled set are held by."""
        if self.aircraft_config is None:
            return None
        return aircraft_dir_name(self.aircraft_config.type_name)

    def equipped(self, flag: str) -> bool:
        """Whether this mission's latched aircraft has equipment `flag`
        (BL-18); false until the aircraft is latched."""
        return self.aircraft_config is not None and self.aircraft_config.has(flag)

    def latch_aircraft(self, ownship: OwnshipState) -> None:
        """Latch this mission's aircraft from `ownship` (BL-18). Skipped
        while `ownship` is still the previous mission's cached sample
        (`t_sim` equal to the pre-reset baseline) -- the same freshness
        test the mission-start triggers use, applied even after their
        fallback has given up waiting, so a restart into another aircraft
        never latches the old one. A different type later in the mission
        is logged once and ignored."""
        type_name = ownship.aircraft_type
        if type_name is None:
            return
        if self.aircraft_config is None:
            baseline = self.mission_start_fresh_sample_baseline_t_sim
            if baseline is not None and ownship.t_sim == baseline:
                return
            self.aircraft_config = load_aircraft_config(type_name)
            logger.info(
                "aircraft: %s, equipment: %s",
                type_name,
                ", ".join(sorted(self.aircraft_config.equipment)) or "none",
            )
            # The mission-start QNH sync is armed before the aircraft is
            # known and held until now: it belongs to the AI-pilot wheel's
            # aircraft (Mode 2's altimeter), and its time limit counts from
            # here, not from the hold.
            sync = self.altimeter_qnh_sync
            if sync is not None:
                if not self.equipped(EQUIPMENT_AI_PILOT_WHEEL):
                    self.altimeter_qnh_sync = None
                elif sync.iterations == 0:
                    self.altimeter_qnh_sync = replace(
                        sync, started_wall=time.monotonic()
                    )
            return
        if (
            type_name != self.aircraft_config.type_name
            and not self.aircraft_change_logged
        ):
            self.aircraft_change_logged = True
            logger.warning(
                "aircraft: type changed to %s mid-mission; keeping %s until "
                "the next mission start",
                type_name,
                self.aircraft_config.type_name,
            )

    def player_unit_sight(self) -> UnitSight:
        snapshot = self.rule_unit_sight
        ownship = self.last_ownship_state
        if (
            snapshot is not None
            and ownship is not None
            and snapshot[0] == self.last_mission_start_receipt
            and snapshot[1] == ownship.t_sim
        ):
            return snapshot[2]
        return UnitSight()

    def run_once(
        self, *, flying: bool = False, seat: Literal["pilot", "copilot"] = "copilot"
    ) -> list[Observation]:
        """Poll ownship telemetry once, poll every source for observations
        as of that telemetry's `t_sim`, ingest+tick them into `store`, and
        print one minimal contact/observation-count line. Returns an empty
        list (prints nothing) if the aircraft layer has no telemetry yet.

        `last_t_sim` is updated on every successful poll -- the REPL loop
        in `main()` reads it as the `now_sim` for whatever command the
        operator just typed, since the REPL has no telemetry feed of its
        own.

        `self.tasks.tick(self.store, ...)` runs immediately after
        `self.store.tick(...)`, the same poll-loop hook point -- a
        `scan_area` task's success check reads `self.store`'s freshly
        ticked contacts, so it must run after that tick, not before or
        independently scheduled.

        `flying` (user's rule: "no optics while Petrovich flies", both
        modes) is `CrewConsole.current_crew_state().has_controls`, read by
        the caller (`body.py`'s poll loop) since this runner has no
        `CrewConsole` reference of its own. Clamps `decide_optic`'s own
        chosen optic to `UNAIDED_OPTIC` below, the same external-clamp
        shape the sight-not-ready cap uses -- not a new
        `OpticState`/`decide_optic` parameter. Naked-eye
        scanning/contact/threat calls continue unaffected; only
        binoculars/the 9K113 are denied. Defaults `False`, a true no-op for
        a caller that does not pass it (test fixtures included).

        `seat` is `CrewConsole.current_crew_state().seat`, read by the
        caller the same way `flying` is. Widens the sight-not-ready cap
        just below (`not head_will_be_free`) to also fire whenever `seat !=
        "copilot"` -- caps a chosen sight tier to `BINOCULAR_OPTIC`, not
        `UNAIDED_OPTIC`, so binoculars stay available in the pilot seat
        when not flying. The `flying` clamp above still runs after this
        cap, so flying in either seat remains naked-eye only. Defaults
        `"copilot"`, a true no-op for a caller that does not pass it."""
        telemetry = self.aircraft_client.get_telemetry_latest()
        if telemetry is None:
            self.rule_unit_sight = None
            return []
        ownship = OwnshipState.from_telemetry_dict(telemetry)
        self.ownship_pair = (self.last_ownship_state, ownship)
        self.last_ownship_state = ownship
        self.latch_aircraft(ownship)
        ias_mps = telemetry.get("ias_mps")
        self.last_ias_kmh = (
            ias_mps * 3.6
            if isinstance(ias_mps, (int, float)) and not isinstance(ias_mps, bool)
            else None
        )
        received_wall_clock_s = telemetry.get("received_wall_clock_s")
        if isinstance(received_wall_clock_s, (int, float)) and not isinstance(
            received_wall_clock_s, bool
        ):
            self.last_telemetry_received_wall_clock_s = received_wall_clock_s
        # Ownship-anchored attention areas track the nose, and they must be
        # re-projected *before* this tick's `ingest`/`tick` so the contacts
        # ingested below are judged against this tick's heading rather than
        # the previous one. A no-op (returns 0, touches nothing) when no
        # relative area is registered, which is the usual case.
        self.store.reproject_relative_areas(
            GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m),
            ownship.heading_true_deg,
            ownship.pitch_deg,
            ownship.bank_deg,
        )
        ownship_position = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
        if self.mission_phase_tracker is not None:
            self.mission_phase_tracker.update(ownship_position)
        waypoint_generation, held_waypoints = self.waypoints.snapshot()
        self.held_waypoint_tracker.update(
            waypoint_generation, held_waypoints, ownship_position
        )
        if self.world_model_conn is not None and self.theatre is not None:
            if self.enrichment is None:
                self.enrichment = EnrichmentContext(
                    conn=self.world_model_conn, theatre=self.theatre, ownship=ownship
                )
                # Built alongside `enrichment` above, same lazy-build/
                # invalidate-on-theatre-switch lifecycle (both hold a
                # `conn` to this same connection).
                self.area_forest_occlusion = ForestOcclusion(
                    conn=self.world_model_conn, theatre=self.theatre
                )
            else:
                self.enrichment.ownship = ownship
            self._refresh_iff()
        # Resolve whatever scan sector is currently commanded and hand the
        # naked-eye source a frozen Gaze before it polls (`_active_gaze`'s
        # own docstring) -- a no-op for every other source, and when no
        # scan command is pending.
        # The PTT-release ring buffer's own append, wall-clock time (not
        # `ownship.t_sim`) since the lookup key this ring is built for (a
        # transcript's own PTT-release timestamp) is wall-clock too.
        self.ownship_history.append((time.time(), ownship.x, ownship.z))
        self.attitude_history.append(
            (
                ownship.t_sim,
                ownship.pitch_deg,
                ownship.bank_deg,
                ownship.heading_true_deg,
            )
        )
        commanded_scan_plan = _active_gaze(
            self.tasks,
            ownship.heading_true_deg,
            store=self.store,
            ownship=ownship,
            attack_run_engaged=self.attack_run_state is not None,
        )
        # A genuinely new or cancelled scan command (identified by
        # `command_t_sim` changing, never by heading-driven leg
        # recomputation) resets the sector bookkeeping: a stale index from
        # a different scan mode's own partition means nothing under the new
        # one.
        scan_changed = (
            commanded_scan_plan.command_t_sim != self._last_scan_command_t_sim
        )
        if scan_changed:
            self._last_scan_command_t_sim = commanded_scan_plan.command_t_sim
            self.optic_state = replace(
                self.optic_state,
                scan_sector_index=0,
                glass_recent_steps_s=(),
                glass_step_started_sim=None,
            )
        # One resolved plan, built once per poll from the *previous* poll's
        # `optic_state`, and handed to every `gaze_at` consumer below *and*
        # to `decide_optic` -- see `_resolve_sector_scan`'s own docstring
        # (where he actually looks).
        self.scan_plan, sector_period_s, sector_wedge_deg, n_sectors = (
            _resolve_sector_scan(commanded_scan_plan, self.optic_state, ownship.t_sim)
        )
        # Push the look-direction command only on change, from the same
        # `scan_plan` that is about to be handed to
        # `NakedEyePerceptionSource` -- one source of truth for gaze
        # (`perception.gaze.gaze_at`), the Lua side never re-derives it. A
        # push failure degrades to "the Hook script keeps querying whatever
        # wedge it last had" (or its own default), never stops the poll
        # loop.
        gaze_for_look_direction = gaze_at(ownship.t_sim, self.scan_plan)
        look_direction = (
            _hour_for_gaze(gaze_for_look_direction),
            LOOK_DIRECTION_FOV_HALF_DEG,
        )
        if look_direction != self._last_look_direction:
            try:
                self.aircraft_client.post_look_direction(*look_direction)
                self._last_look_direction = look_direction
            except AircraftLayerError:
                logger.warning("look-direction push failed (continuing)", exc_info=True)
        # `home_phase` follows the *observed* arg-886 edge rather than only
        # the pilot's own "Observ on"/"off" command -- `crew_console.
        # observ_transition`'s own drain block (`_run_crew_text_poll_
        # loop`) still drives the cockpit write and the hands-busy
        # suppression, which are about the pilot's hand moving to the
        # switch, not the observed edge. `self.guidance_unit_state.
        # observ_observed` here is the *previous* poll's readback
        # (`refresh_cockpit_switch_readback` runs after `run_once` in the
        # poll loop) -- the same one-poll lag `guidance_request` above
        # accepts. `None` (no readback yet, or an `Export.lua` predating
        # this field) leaves `home_phase` untouched rather than forcing a
        # phase from an unknown state.
        observ_observed = self.guidance_unit_state.observ_observed
        if (
            observ_observed is True
            and self.optic_state.home_phase is not OpticPhase.SIGHTING
        ):
            self.optic_state = replace(self.optic_state, home_phase=OpticPhase.SIGHTING)
        elif (
            observ_observed is False
            and self.optic_state.home_phase is not OpticPhase.SCANNING
        ):
            # User's rule: OBSERV on->off, whatever the cause, resets the
            # *believed* sight aim to boresight -- this is the one place
            # that transition is detected from the observed switch state
            # (pilot command, DCS AI, or a readback that simply changed),
            # rather than only `_force_observ_off`'s own manoeuvre-triggered
            # path inside `decide_optic` (which already nulls both fields
            # via `_back_to_home`'s non-SIGHTING branch). Without this,
            # OBSERV turning off while mid-glance-away (`phase is SCANNING`,
            # `home_phase` was `SIGHTING`) would leave the pre-glance aim
            # on `self.optic_state` untouched -- `decide_optic` never
            # revisits a `SCANNING` phase that is already `SCANNING` here
            # to null it -- and a later OBSERV-on would resume there
            # instead of boresight.
            #
            # OBSERV off also resets the free-scan sector to 0 with a
            # cleared budget window, the same reset a genuinely new scan
            # command gets above -- OBSERV was off (or this is the first
            # time it ever was), so whatever sector index/window had
            # accumulated belongs to a different home phase's own
            # bookkeeping.
            self.optic_state = replace(
                self.optic_state,
                home_phase=OpticPhase.SCANNING,
                look_azimuth_deg=None,
                look_elevation_deg=None,
                scan_sector_index=0,
                glass_recent_steps_s=(),
                glass_step_started_sim=None,
            )
        # This poll's own ambient sun elevation, from the firing-events
        # Hook's `mission_clock` sub-wire (already fetched for emitter
        # resolution by each `NakedEyePerceptionSource` itself, but that
        # fetch is source-internal and this runner has no access to it, so
        # this is a second, independent `GET /firing/latest` -- negligible
        # at 1 Hz, the same cost class as every other per-poll
        # aircraft-layer GET in this loop). Cached on `self` so
        # `_run_crew_text_poll_loop`'s later `drain_attack_run` call can
        # reuse the exact value this poll used, and so a mission restart
        # resets it like every other per-mission field
        # (`reset_for_new_mission`'s own docstring).
        sun_elevation_deg: float | None = None
        if self.theatre is not None:
            # No theatre resolved means no source is polled anyway
            # (loud-refusal/not-yet-started state) -- skip the extra `GET
            # /firing/latest` entirely rather than make every caller's
            # aircraft-layer double implement a method whose answer would
            # be discarded, same reasoning `_resolve_sun_elevation_deg`'s
            # own `theatre is None` early return gives.
            try:
                firing_for_light = self.aircraft_client.get_firing_latest()
            except AircraftLayerError:
                firing_for_light = None
            sun_elevation_deg = _resolve_sun_elevation_deg(
                self, ownship, firing_for_light
            )
        self.light_level_sun_elevation_deg = sun_elevation_deg
        # The sight's own search cycle legs (wide near-to-mid, wide far,
        # narrow far) over the commanded area, or the default full-regard
        # sector when no scan is commanded; a `scan_point` box (scan mark)
        # is the commanded area too.
        sight_wide_near = _sight_in_regard_sweep(
            self.scan_plan,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_NEAR_M,
            far_m=SIGHT_SEARCH_WIDE_MID_M,
        )
        sight_wide_far = _sight_in_regard_sweep(
            self.scan_plan,
            ownship,
            optic=SIGHT_WIDE_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_MID_M,
            far_m=SIGHT_SEARCH_WIDE_FAR_M,
        )
        sight_narrow_far = _sight_in_regard_sweep(
            self.scan_plan,
            ownship,
            optic=SIGHT_NARROW_OPTIC,
            near_m=SIGHT_SEARCH_WIDE_FAR_M,
            far_m=SIGHT_SEARCH_FAR_M,
        )
        # `[[BL-B80]]`: the head is `free` only with OBSERV on and the
        # Л5 gyro-alignment lamp (898) lit. Both are the *previous* poll's
        # readback (`refresh_cockpit_switch_readback` runs after
        # `run_once`); the head advanced below reaches the same mode from
        # the same inputs, so this prediction and that advance agree.
        align_observed = self.guidance_unit_state.align_observed is True
        head_will_be_free = observ_observed is True and align_observed
        # The sight serves the scan only once aligned, and -- with a scan
        # commanded -- only if it can reach some of the commanded area
        # ("one scan, all optics": no separate sight search elsewhere). A
        # running bounded `look` is its own question and keeps the sight.
        sight_usable = head_will_be_free and (
            not _scan_is_commanded(self.scan_plan)
            or bool(sight_wide_near or sight_wide_far or sight_narrow_far)
            or self.optic_state.bounded_look is not None
        )
        look_targets = _look_targets(
            self.store,
            ownship,
            self.enrichment.iff_facts if self.enrichment is not None else None,
        )
        sight_scan_goal = _sight_scan_goal(self.scan_plan)
        sweep = self.scan_plan.azimuth_sweep
        glass_scan_goal = (
            sweep.goal if sweep is not None else self.scan_plan.angular_box
        )
        self.optic_state, optic_decision = decide_optic(
            self.optic_state,
            now_sim=ownship.t_sim,
            scan_cycle_period_s=sector_period_s,
            targets=look_targets,
            steady=is_steady(list(self.attitude_history)),
            search=_search_sweep(self.scan_plan, ownship),
            # This poll's swept sector (`_resolve_sector_scan`, above) --
            # the glass step's own target filter, sector count (the rolling
            # budget's own window length) and binocular-time budget.
            sector_wedge_deg=sector_wedge_deg,
            sector_wedge_world=(
                self.scan_plan.azimuth_sweep is not None
                and self.scan_plan.azimuth_sweep.goal.world_relative
            ),
            refresh_search_pattern=(
                scan_changed
                or self.scan_plan.azimuth_sweep is not None
                or self.scan_plan.angular_box is not None
            ),
            n_sectors=n_sectors,
            glass_budget_per_cycle_s=GLASS_BUDGET_PER_CYCLE_S,
            # The sight's own, higher manoeuvre-tolerance threshold, read
            # from the same attitude history the binocular gate above
            # samples. A second call, not a shared one: `is_steady` is a
            # pure function of its own `rate_limit_deg_s`, and the two
            # thresholds answer different questions (hands vs. gyros) over
            # the same data.
            sight_steady=is_steady(
                list(self.attitude_history),
                rate_limit_deg_s=SIGHT_STEADY_RATE_LIMIT_DEG_S,
            ),
            # The sight's own active search cycle, computed fresh every poll
            # the same way `search` above is: a wide S-scan near-to-mid
            # (close threats/targets), then wide far (points of interest),
            # then a narrow far sweep for detection, then -- once per lap,
            # from the glance-away's own resume point rather than as a
            # fourth leg here -- a binocular excursion for whatever a
            # commanded sector left outside the sight's own field of
            # regard.
            sight_scan_goal=sight_scan_goal,
            sight_aim_allowed=_scan_aim_filter(sight_scan_goal, ownship),
            glass_aim_allowed=_scan_aim_filter(glass_scan_goal, ownship),
            sight_wide_near_search=sight_wide_near,
            sight_wide_far_search=sight_wide_far,
            sight_narrow_far_sweep_search=sight_narrow_far,
            sight_out_of_regard_search=_sight_out_of_regard_sweep(
                self.scan_plan, ownship
            ),
            # A bounded `look <o'clock>`/`look <compass>`'s own search
            # steps, computed fresh every poll from `self.optic_state.
            # bounded_look` (the *previous* poll's own decision, the same
            # one-poll-behind convention every other `sight_*_search`
            # argument here follows), empty when none is active.
            sight_point_search=_sight_point_sweep(
                self.optic_state.bounded_look, ownship
            ),
            # The attack run's own standing ladder request, from the
            # *previous* poll -- `drain_attack_run` (which recomputes
            # `AttackRunState.requested_optic` for *this* poll) runs later
            # in `_run_crew_text_poll_loop`, after `run_once` (and this
            # call) has already returned, the same one-poll lag `attack_
            # run_transition`/`observ_transition` accept elsewhere in this
            # file. `None` whenever no run is engaged -- a true no-op, same
            # posture as every other optional `decide_optic` keyword.
            guidance_request=(
                self.attack_run_state.requested_optic
                if self.attack_run_state is not None
                else None
            ),
            # `[[BL-B67]]` ("keeping the look through launch") -- the ATGM
            # run's own target, pinning the look and suppressing the dwell
            # break while engaged. `None` whenever no ATGM run is engaged, a
            # true no-op.
            sight_lock_contact_id=(
                self.atgm_run_state.contact_id
                if self.atgm_run_state is not None
                else None
            ),
            # Whether the locked contact was already resolved through the
            # sight as of the *previous* poll (read before
            # `advance_sight_head` below updates `self.sight_head` for this
            # one), so `_decide_sighting_locked` knows whether to stare at
            # the believed point (already seen) or sweep depression along
            # the believed bearing around it (not yet re-acquired). The same
            # one-poll lag `guidance_request`/`sight_lock_contact_id` above
            # accept.
            sight_lock_seen=_sight_lock_seen(self.sight_head, self.atgm_run_state),
            # `[[BL-B181]]`: whether the 9K113 can serve the lock at all
            # this poll (the head free, the copilot seat), and whether the
            # eyes or binoculars saw the locked contact last poll -- the
            # cue that brings the sight back after a hand-over to the eyes.
            sight_lock_head_free=head_will_be_free and seat == "copilot",
            sight_lock_eye_seen=_sight_lock_eye_seen(
                self.store, self.atgm_run_state, self.optic, self.last_t_sim
            ),
            # This poll's own ambient sun elevation (computed just above),
            # threaded through to every `tier_ranges()` call `decide_optic`'s
            # own call chain makes.
            sun_elevation_deg=sun_elevation_deg,
            sight_usable=sight_usable,
            deliberate_look_ids=self.deliberate_look_ids,
        )
        self.look_pending_ids = deliberate_look_pending(
            self.optic_state,
            look_targets,
            self.deliberate_look_ids,
            ownship.t_sim,
            sun_elevation_deg=sun_elevation_deg,
        )
        # `[[BL-B80]]`: Petrovich must not perceive through the sight
        # while the simulated head is not `free` yet -- capped to
        # `BINOCULAR_OPTIC` immediately after `decide_optic` returns,
        # before anything downstream reads `optic_decision.optic`, the
        # same cap value `_apply_guidance` uses for "home_phase is not
        # SIGHTING". Still needed beside `sight_usable`: an attack run's
        # guidance request and an ATGM lock bypass that mask.
        if (
            optic_decision.optic
            in (
                SIGHT_WIDE_OPTIC,
                SIGHT_NARROW_OPTIC,
            )
            # The sight is also unreachable outside the copilot seat, and
            # on an aircraft without one (BL-18) -- widened here, not a
            # second clamp, so binoculars (not naked-eye) remain the cap.
            and (
                not head_will_be_free
                or seat != "copilot"
                or (
                    self.aircraft_config is not None
                    and not self.aircraft_config.has(EQUIPMENT_9K113)
                )
            )
        ):
            optic_decision = replace(optic_decision, optic=BINOCULAR_OPTIC)
        # User's rule: "no optics while Petrovich flies", both modes -- the
        # same external-clamp shape the sight-not-ready cap immediately
        # above uses, not an `OpticState` field: naked-eye
        # scanning/contact/threat calls continue, only binoculars/the 9K113
        # are denied. Applied last so it overrides that cap too, regardless
        # of which optic either decision chose.
        if flying and optic_decision.optic is not UNAIDED_OPTIC:
            optic_decision = replace(optic_decision, optic=UNAIDED_OPTIC)
        self.optic = optic_decision.optic
        self.station = cockpit_station(
            self.aircraft_config.type_name if self.aircraft_config else None, seat
        )
        is_sight_tier = optic_decision.optic in (SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC)
        # `last_t_sim` still holds the *previous* poll's own `t_sim` here
        # (it is updated later in this method), so this is an ordinary
        # poll-to-poll delta, 0.0 on the first poll.
        dt_s = ownship.t_sim - (
            self.last_t_sim if self.last_t_sim is not None else ownship.t_sim
        )
        # `[[BL-B80]]`: the look target `decide_optic` just chose for
        # *this* poll (`None` while idle/searching, via `OpticState.
        # look_contact_id`) -- resolved before this poll's own `ingest`
        # below, so its `last_percept` still reflects the *previous*
        # poll's observation (this poll's own look, if any, has not
        # happened yet).
        look_contact = next(
            (
                contact
                for contact in self.store.contacts
                if contact.id == self.optic_state.look_contact_id
            ),
            None,
        )
        self.sight_head = advance_sight_head(
            self.sight_head,
            ownship=ownship,
            dt_s=dt_s,
            align_observed=align_observed,
            observ_observed=observ_observed is True,
            look_contact=look_contact,
            desired_body_az_deg=(
                optic_decision.look_azimuth_deg if is_sight_tier else None
            ),
            desired_body_el_deg=(
                optic_decision.look_elevation_deg if is_sight_tier else None
            ),
            last_sight_look_sim=self.last_sight_look_sim,
            # `[[BL-B67]]` ("single unit, never a cluster") -- the
            # one-member aim, not the cluster centroid, while an ATGM run is
            # engaged.
            single_unit=self.atgm_run_state is not None,
            # `[[BL-B181]]`: the previous poll, whatever its optic -- the
            # head's `cue` row points the sight at what the eyes saw then.
            last_look_sim=self.last_t_sim,
        )
        sight_head_body_direction = head_body_direction(self.sight_head, ownship)
        updated_optic_state = _apply_active_gaze(
            self.sources,
            self.tasks,
            scan_plan=self.scan_plan,
            decision=optic_decision,
            optic_state=self.optic_state,
            dt_s=dt_s,
            # `[[BL-B80]]`: the sight tier's actual aim is the simulated
            # head's own body direction, never a cockpit readback -- `None`
            # while the head is not `free`, or for a non-sight-tier optic
            # (`head_body_direction` already returns `None` in the first
            # case; the second is excluded here so a `free` head does not
            # leak into a binocular/unaided poll's own pass-through branch).
            sight_head_body_az_deg=(
                sight_head_body_direction[0]
                if is_sight_tier and sight_head_body_direction is not None
                else None
            ),
            sight_head_body_el_deg=(
                sight_head_body_direction[1]
                if is_sight_tier and sight_head_body_direction is not None
                else None
            ),
            # Resolves `source.light_factor` against *this* poll's
            # already-decided `optic_decision.optic`.
            sun_elevation_deg=sun_elevation_deg,
            station=self.station,
        )
        if updated_optic_state is not None:
            self.optic_state = updated_optic_state
        # Petrovich does not scan while on the ground -- every time, not
        # only before the first takeoff. No source is polled at all this
        # tick; `self.store.tick` (below) still runs unconditionally, so
        # existing belief keeps decaying/aging normally -- he just stops
        # adding anything new to it, he does not forget what he already
        # believed.
        rule_sight_source = next(
            (
                source
                for source in self.sources
                if isinstance(source, NakedEyePerceptionSource)
            ),
            None,
        )
        receipt = self.last_mission_start_receipt
        if rule_sight_source is not None:
            rule_sight_source.mission_receipt = receipt
        observations = (
            [
                observation
                for source in self.sources
                for observation in source.poll(ownship.t_sim, ownship)
            ]
            if ownship.alt_agl_m > ON_GROUND_AGL_THRESHOLD_M
            else []
        )
        self.store.ingest(observations, now_sim=ownship.t_sim)
        # `[[BL-B80]]`: stamp the "most recent sight-tier, head-free poll"
        # marker *after* this poll's own percepts have landed, so the
        # *next* poll's `select_sight_goal` reads a fully-settled value --
        # never this poll's own. `is_sight_tier`/`self.sight_head` were
        # both finalised earlier this same `run_once` call.
        if is_sight_tier and self.sight_head.mode == "free":
            self.last_sight_look_sim = ownship.t_sim
        # `ownship` is already in hand at this call site;
        # `ContactStore.tick`'s range-crossings block is a no-op without
        # it. The engagement block takes no `los_clear` callable: it reads
        # `Contact.live_los_clear`, a value carried on the contact itself
        # (set from `Percept` in `record()`/`from_percept()`), never a live
        # callback into world-model.
        self.store.tick(
            ownship.t_sim,
            ownship=ownship,
            station=self.station,
            group_trace_sink=self.group_trace_sink,
        )
        self.tasks.tick(self.store, ownship.t_sim)
        # Once per poll, after this poll's own `ingest`/`tick` (so a
        # just-opened check and this poll's own area-check
        # `LookTarget`/`decide_optic` pass are both reflected) and before
        # `last_t_sim` below, matching every other end-of-poll hook point
        # in this method.
        _resolve_expected_area_checks(self, ownship)
        self.last_t_sim = ownship.t_sim
        self.rule_unit_sight = (
            (receipt, ownship.t_sim, rule_sight_source.unit_sight)
            if receipt is not None
            and rule_sight_source is not None
            and ownship.alt_agl_m > ON_GROUND_AGL_THRESHOLD_M
            else None
        )
        self.rule_look = (
            _rule_look_snapshot(self.sources, ownship.t_sim)
            if ownship.alt_agl_m > ON_GROUND_AGL_THRESHOLD_M
            else None
        )
        if self.output is not None:
            print(
                f"t_sim={ownship.t_sim:.2f} "
                f"contacts={len(self.store.contacts)} "
                f"observations={len(self.store.observations)}",
                file=self.output,
            )
        return observations


def _resolve_angular_scan(
    goal: ScanAzimuth,
    created_sim: float,
    heading_true_deg: float,
    ownship: OwnshipState | None,
) -> ScanPlan:
    center = goal.center_deg
    half_width = goal.half_width_deg
    if goal.world_relative:
        center = (center - heading_true_deg + 180.0) % 360.0 - 180.0
    relative_wedge = (center, half_width)

    def airframe_direction(azimuth: float) -> tuple[float, float]:
        if not goal.world_relative or ownship is None:
            return azimuth, 0.0
        direction = heading_relative_to_body_relative(
            azimuth,
            0.0,
            heading_true_deg=heading_true_deg,
            pitch_deg=ownship.pitch_deg,
            bank_deg=ownship.bank_deg,
        )
        return direction.azimuth_deg, direction.elevation_deg

    cone = min(half_width, FOCUS_CONE_HALF_WIDTH_DEG)
    aims: tuple[float, ...]
    if half_width <= FOCUS_CONE_HALF_WIDTH_DEG:
        aims = (center,)
    else:
        hours = legs_within_wedge(center, half_width)
        if not goal.world_relative and center == 0.0 and half_width == 90.0:
            hours = tuple(hour for hour in SCAN_PLAN if hour in hours)
        elif not goal.world_relative and center + half_width <= 0.0:
            hours = tuple(reversed(hours))
        aims = tuple(_gaze_for_clock_hour(hour).center_azimuth_deg for hour in hours)

    gazes = []
    for aim in aims or (center,):
        az, el = airframe_direction(aim)
        gazes.append(
            Gaze(
                center_azimuth_deg=az,
                half_width_deg=cone,
                label="angular_scan",
                center_elevation_deg=el,
                azimuth_limit_deg=None if goal.world_relative else relative_wedge,
                world_azimuth_limit_deg=(goal.center_deg, half_width)
                if goal.world_relative
                else None,
            )
        )
    sight_wedge = relative_wedge
    if goal.sight_windows:
        now = ownship.t_sim if ownship is not None else created_sim
        window = int(now // SIGHT_AHEAD_WINDOW_DWELL_S) % len(goal.sight_windows)
        sight_wedge = goal.sight_windows[window]
    return ScanPlan(
        commanded_sector=None,
        command_t_sim=created_sim,
        azimuth_sweep=AzimuthSweep(
            goal,
            relative_wedge,
            sight_wedge,
            tuple(gazes),
        ),
    )


def _active_gaze(
    tasks: TaskStore,
    heading_true_deg: float = 0.0,
    *,
    store: ContactStore | None = None,
    ownship: OwnshipState | None = None,
    attack_run_engaged: bool = False,
) -> ScanPlan:
    """The `ScanPlan` implied by whatever scan is currently commanded --
    covering every directional field `AttentionArea` can carry -- or
    `FREE_SCAN_PLAN` (the o'clock scan loop, `perception.gaze`'s own module
    docstring) when no such command is pending.

    Reads `PendingIntent.area.relative_sector`/`relative_clock_hour`/
    `sector`/`created_sim` directly, never the store's live re-projected
    `AttentionArea` (`ContactStore.reproject_relative_areas`) -- a relative
    sector's or o'clock hour's *direction* is body-relative and invariant
    under reprojection; only its absolute world-bearing projection changes
    with ownship heading, which this function resolves itself via
    `heading_true_deg` rather than reading off a stale live projection.
    This also sidesteps `belief.tasks`'s own documented staleness caveat
    around `task.area` (its module docstring) entirely, since nothing here
    needs the live area at all. `task.created_sim` becomes `ScanPlan.
    command_t_sim` -- the sim time the scan was ordered, which is what a
    commanded scan's o'clock legs cycle from (`perception.gaze.gaze_at`'s
    own docstring).

    **A compass-absolute `AttentionArea.sector` (`scan north`/`scan
    bearing 320`) resolves here too**, converted to
    `ScanPlan.commanded_legs` via `perception.gaze.legs_within_wedge` using
    *this poll's* `heading_true_deg` -- skipping a `sector`-only task would
    register an attention area and speak a readback while Petrovich kept
    free-scanning. Because `_active_gaze` runs every poll (`run_once`), the
    conversion is naturally recomputed each tick as heading changes --
    `gaze_at` itself stays a pure function of `t_sim` alone, the legs it
    cycles are just refreshed by the caller before each poll. A single
    o'clock hour (`AttentionArea.relative_clock_hour`, for
    `scan_clock_1`..`scan_clock_12`) resolves to a one-leg `commanded_legs`
    tuple the same way `ahead` degenerates to a static gaze
    (`perception.gaze.ScanPlan`'s own docstring).

    The most recently created still-active `scan_area` task wins when more
    than one is active -- a later scan command is what a player issuing
    "scan left" then "scan right" would expect to take effect. A task
    carrying no directional field at all (`sector`, `relative_sector`, and
    `relative_clock_hour` all `None`) is skipped -- it has nothing for this
    function to steer by.

    **Unaffected by `watch_contact` tasks** -- the loop below steers only
    by `scan_area` and `scan_point` tasks and skips every other kind, so
    gaze and watch can be commanded independently and coexist.

    **A `scan_point` task** (look at one fixed world location, `belief.
    tasks.PendingIntent.point`) resolves to a `fixed_look_at` the same way
    the attack-run branch does, recomputed from this poll's ownship pose,
    plus a `search_box` (`perception.gaze.scan_point_box`) for the
    binocular sweep. It shares the "most recently created wins" rule with
    `scan_area`, so a newer scan of either kind supersedes an older one.

    **Honours any status except `"cancelled"`, not only `"pending"`.**
    `belief.tasks.TaskStore.tick` flips a `scan_area` task to
    `"succeeded"` the instant any contact is seen inside its area -- a
    `status == "pending"` check here would make a commanded scan silently
    revert to free scan on first contact ("commanded scan left, still got
    reports from 12 o'clock": free scan revisits 12 o'clock twice per
    cycle). A `scan_area` task is a standing *mode* (`belief.tasks.
    TaskStatus`'s own docstring, `docs/concept/STATE_TRANSITIONS.md`'s
    "Modes" section): finding something, or timing out
    (`DEFAULT_SCAN_DEADLINE_S`), is an event about what the search has
    (not) confirmed, never the end of the mode. Only an explicit cancel
    (`TaskStore.cancel`, which also reaches a resolved task) or a newer
    scan command (via this function's own "most recent" tie-break) ends
    it.

    **The attack run claims the gaze, checked before the `scan_area` loop
    below** (user's rule: *"an attack run fixes the look on the target.
    The cost is accepted: no scanning elsewhere for the run's
    duration."*). `attack_run_engaged` is `True` only while
    `ConsolePerceptionRunner.attack_run_state` is non-`None`, i.e. the run
    has been `engage`d, not merely selected -- the gaze claim tracks the
    run's *phase*, the same distinction `drain_attack_run` makes. This is
    what closes the `scan left` + `engage` case: `_SECTOR_LEGS["left"]`
    has no 12, so without this branch the target ahead would never be
    looked at and guidance would run silently against an ageing belief.
    `store`/`ownship` are optional only so a call site that has no attack
    run active keeps working (`attack_run_engaged` defaults `False`);
    `run_once` always supplies both. A one-leg `fixed_look` at the
    target's own *believed* bearing/elevation
    (`perception.geometry.alignment_direction`, bank removed, the attack
    run's own alignment frame) rather than a clock-hour `commanded_legs`
    -- continuous precision keeps the look cone tight on the target, which
    is what keeps the relative-direction channel populated reliably poll
    after poll, rather than discretising to a 30-degree bucket that might
    drift the target out of frame near a bucket edge."""
    if attack_run_engaged and store is not None and ownship is not None:
        target_task = next(
            (
                task
                for task in reversed(tasks.tasks)
                if task.kind == "attack_target" and task.status != "cancelled"
            ),
            None,
        )
        if target_task is not None and target_task.contact_id is not None:
            contact = store.contact(target_task.contact_id)
            if contact is not None:
                direction = alignment_direction(
                    GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m),
                    contact.last_position,
                    heading_true_deg=heading_true_deg,
                    pitch_deg=ownship.pitch_deg,
                )
                return ScanPlan.fixed_look_at(
                    azimuth_deg=direction.azimuth_deg,
                    elevation_deg=direction.elevation_deg,
                )
    for task in reversed(tasks.tasks):
        if task.status == "cancelled":
            continue
        if task.kind == "scan_point":
            # Look at one fixed world location: same conversion as the
            # attack-run branch above, recomputed every poll so the look
            # stays on the point while the aircraft turns. Competes with
            # `scan_area` on recency -- the newer scan command wins. No
            # ownship this poll -> nothing to steer by, skip it.
            if task.point is None or ownship is None:
                continue
            observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
            # A line scan: eyes on the line's midpoint, optics sweep the
            # corridor box. The ownship end is re-read every poll.
            line_start = task.line_start
            if task.line_from_ownship:
                line_start = GeoPosition(
                    x=ownship.x, z=ownship.z, alt_m=ownship.alt_m - ownship.alt_agl_m
                )
            look_point = task.point
            if line_start is not None:
                look_point = GeoPosition(
                    x=(line_start.x + task.point.x) / 2.0,
                    z=(line_start.z + task.point.z) / 2.0,
                    alt_m=(line_start.alt_m + task.point.alt_m) / 2.0,
                )
            direction = alignment_direction(
                observer,
                look_point,
                heading_true_deg=heading_true_deg,
                pitch_deg=ownship.pitch_deg,
            )
            look = ScanPlan.fixed_look_at(
                azimuth_deg=direction.azimuth_deg,
                elevation_deg=direction.elevation_deg,
            )
            box: SearchBox | None = None
            if task.radius_m is not None and line_start is not None:
                box = scan_line_box(
                    observer, line_start, task.point, task.radius_m, heading_true_deg
                )
            elif task.radius_m is not None:
                box = scan_point_box(
                    observer, task.point, task.radius_m, heading_true_deg
                )
            return replace(look, search_box=box)
        if task.kind != "scan_area" or task.area is None:
            continue
        area = task.area
        goal = area.scan_goal
        if isinstance(goal, ScanAzimuth):
            return _resolve_angular_scan(
                goal, task.created_sim, heading_true_deg, ownship
            )
        if isinstance(goal, ScanBox):
            center, half_width = goal.azimuth
            return ScanPlan(
                commanded_sector=None,
                command_t_sim=task.created_sim,
                fixed_look=Gaze(
                    center_azimuth_deg=center,
                    half_width_deg=half_width,
                    center_elevation_deg=(goal.down_deg + goal.up_deg) / 2,
                    elevation_limits_deg=(goal.down_deg, goal.up_deg),
                    label="angular_box",
                ),
                angular_box=goal,
            )
        if area.relative_sector is not None:
            return ScanPlan(
                commanded_sector=area.relative_sector,
                command_t_sim=task.created_sim,
            )
        if area.relative_clock_hour is not None:
            return ScanPlan(
                commanded_sector=None,
                commanded_legs=(area.relative_clock_hour,),
                command_t_sim=task.created_sim,
            )
        if area.sector is not None:
            absolute_center = _SECTOR_CENTER_DEG[area.sector]
            relative_center = (
                absolute_center - heading_true_deg + 180.0
            ) % 360.0 - 180.0
            legs = legs_within_wedge(relative_center, _SECTOR_HALF_WIDTH_DEG)
            return ScanPlan(
                commanded_sector=None,
                commanded_legs=legs,
                command_t_sim=task.created_sim,
            )
    return FREE_SCAN_PLAN


#: Half the binocular field of view -- the margin the swept sector's own
#: wedge is widened by before `optic_policy`'s glass step tests a
#: candidate's believed azimuth against it (the margin is there for body
#: rotation). No new constant: `Optic.fov_half_angle_deg` already exists
#: for this exact optic.
_SECTOR_MARGIN_DEG: Final[float] = BINOCULAR_OPTIC.fov_half_angle_deg or 0.0


def _resolve_sector_scan(
    scan_plan: ScanPlan, optic_state: OpticState, now_sim: float
) -> tuple[ScanPlan, float, tuple[float, float] | None, int]:
    """This poll's `(resolved_scan_plan, sector_period_s, sector_wedge_
    deg, n_sectors)` -- the one resolved plan, built once per poll and
    handed to every `gaze_at` consumer (the naked-eye source, the LOS
    look-direction push, the eyesight/POV debug views) *and* to
    `decide_optic`, so none of them can disagree about which sector is
    swept this poll.

    - **Free scan** (`scan_plan` is `FREE_SCAN_PLAN`): partitioned into
      the active table's own sectors (`perception.geometry.sector_runs_
      for_legs`), indexed by `optic_state.scan_sector_index` (the
      *previous* poll's own index -- `decide_optic` only advances it at
      a glass step's own end, so every poll within one step reads the
      same sector). `resolved_scan_plan` carries `sweep_legs`/`sweep_
      started_sim` -- the sweep anchor is `optic_state.phase_started_sim`
      while `SCANNING` (the sector's own real sweep-start clock), or,
      while `GLASSING`/`SEARCHING`/`SIGHTING`, an anchor far enough in
      the past that the sweep has already reached and holds at its last
      leg: physically, the eye is not free-sweeping while binoculars (or
      the sight) are up, so this freezes it at wherever it left off
      rather than letting it silently keep advancing by absolute time.
    - **Commanded** (a sector, a single o'clock hour, or compass-derived
      legs): treated as *one* sector spanning the whole commanded leg
      set -- `n_sectors=1`, `sector_period_s` is that set's own length (so
      a faster commanded scan brings binoculars round sooner).
      `gaze_at` cycles the commanded directions from `command_t_sim`.
      An explicit world sweep supplies a true-bearing wedge for the optic's
      candidate filter. Other wedges are aircraft-relative.
    - **Fixed look** (an attack run's own `fixed_look_at`): passed
      through unchanged, with no sector mechanism at all."""
    if scan_plan.fixed_look is not None:
        if scan_plan.angular_box is not None:
            angular_box = scan_plan.angular_box
            wedge = (
                angular_box.left_deg - _SECTOR_MARGIN_DEG,
                angular_box.right_deg + _SECTOR_MARGIN_DEG,
            )
            return scan_plan, SCAN_CYCLE_PERIOD_S, wedge, 1
        box = scan_plan.search_box
        if box is not None:
            # `scan_point`: only contacts inside the box (plus the usual
            # half-binocular-field margin) may pull the binoculars off the
            # box sweep. Heading-relative centre against body-relative
            # believed azimuth -- the same approximation every named
            # sector's wedge already makes.
            half = box.half_width_deg + _SECTOR_MARGIN_DEG
            wedge = (box.center_azimuth_deg - half, box.center_azimuth_deg + half)
            return scan_plan, SCAN_CYCLE_PERIOD_S, wedge, 1
        return scan_plan, SCAN_CYCLE_PERIOD_S, None, 1

    sweep = scan_plan.azimuth_sweep
    if sweep is not None:
        center, width = sweep.goal.center_deg, sweep.goal.half_width_deg
        half = width + _SECTOR_MARGIN_DEG
        return (
            scan_plan,
            len(sweep.gazes) * FOCUS_DWELL_S,
            (center - half, center + half),
            1,
        )

    if scan_plan.commanded_sector is not None:
        legs = sector_legs_for(scan_plan.commanded_sector)
    elif scan_plan.commanded_legs is not None:
        legs = scan_plan.commanded_legs
    else:
        legs = None  # free scan, resolved below

    if legs is not None:
        sector_period_s = len(legs) * FOCUS_DWELL_S
        lo, hi = sector_azimuth_span_deg(legs)
        sector_wedge_deg = (lo - _SECTOR_MARGIN_DEG, hi + _SECTOR_MARGIN_DEG)
        return scan_plan, sector_period_s, sector_wedge_deg, 1

    sectors = sector_runs_for_legs(SCAN_PLAN)
    n_sectors = len(sectors)
    sector_index = optic_state.scan_sector_index % n_sectors
    current_legs = sectors[sector_index]
    sector_period_s = len(current_legs) * FOCUS_DWELL_S
    lo, hi = sector_azimuth_span_deg(current_legs)
    sector_wedge_deg = (lo - _SECTOR_MARGIN_DEG, hi + _SECTOR_MARGIN_DEG)

    if optic_state.phase is OpticPhase.SCANNING:
        # Anchor at the sector's own real sweep-start clock -- or, on the
        # very first poll (`phase_started_sim is None`), at `now_sim`
        # itself, the identical convention `decide_optic`'s own first-
        # poll branch uses (`replace(state, phase_started_sim=now_sim)`).
        # Using the real anchor, never `now_sim` unconditionally, is what
        # keeps a second poll at the *same* `t_sim` (nothing elapsed)
        # resolve to the identical gaze as the first -- a bare `now_sim`
        # fallback here would otherwise disagree with the anchor `decide_
        # optic` commits a moment later this same poll.
        sweep_started_sim = (
            optic_state.phase_started_sim
            if optic_state.phase_started_sim is not None
            else now_sim
        )
    else:
        # GLASSING/SEARCHING/SIGHTING: freeze the sweep at its last leg
        # rather than let it advance by absolute time while the eye is
        # not actually free-sweeping.
        sweep_started_sim = now_sim - sector_period_s

    resolved_scan_plan = replace(
        scan_plan, sweep_legs=current_legs, sweep_started_sim=sweep_started_sim
    )
    return resolved_scan_plan, sector_period_s, sector_wedge_deg, n_sectors


def _look_target_position(contact: Contact) -> GeoPosition:
    """`contact.last_position`, with its altitude corrected when a better
    one is known.

    For a surface contact, `Contact.last_alt_m` is the unit's own real
    ground height, so `remembered_target_alt_m` simply returns it and this
    function is a no-op correction. For an air contact,
    `contact.last_position.alt_m` is the flat-projection altitude -- *the
    ownship's own altitude at the contact's most recent look*, not the
    target's -- and `remembered_target_alt_m` reconstructs a better one
    from the last tier-1 look's `relative_direction.up_m`. `None` (no
    tier-1 look has ever succeeded for this contact) leaves
    `contact.last_position` unchanged -- never a new guess."""
    better_alt_m = remembered_target_alt_m(contact)
    if better_alt_m is None:
        return contact.last_position
    return replace(contact.last_position, alt_m=better_alt_m)


def _look_targets(
    store: ContactStore,
    ownship: OwnshipState,
    iff_facts: Mapping[str, Mapping[str, object]] | None = None,
) -> list[LookTarget]:
    """Every live contact, as the binocular policy needs to see it.

    `watched` comes from `belief.attention.effective_attention` -- the same
    derived level the watched-only callouts and the eyesight view's orange
    read, so "why is he glassing that one" and "why is that one reporting
    to me" have the same answer. It orders which look happens first
    (`optic_policy.choose_look`); it never decides whether an unwatched
    contact gets identified at all.

    **Uses the contact's *believed* type, not ground truth** -- which for a
    presence-level contact is no type at all, and `object_model.profile_for`
    degrades to its default profile there. That is the honest model rather
    than a shortcoming: deciding whether a mark is worth a closer look is a
    judgement made from the mark, and a Petrovich who sized the window by
    what the thing really is would be deciding with knowledge he does not
    have.

    **`target_position` is `_look_target_position`, not `contact.
    last_position` directly** -- see that function's own docstring for why the altitude needs
    correcting before it reaches `body_relative_direction`'s elevation.

    `believed_enemy` is this poll's IFF verdict from
    `iff_facts` (`EnrichmentContext.iff_facts`); `None` means no verdicts.

    **`area_check` is set for A's own target** whenever this contact's own
    id is the `a_id` of a
    currently-open `ExpectedAreaCheck` -- A stays an ordinary live contact
    in `store.contacts` throughout the hold (only B is held/founded
    separately), so this is the one place A's target needs a different
    flag from every other contact's, not a different contact set.
    """
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    open_check_a_ids = {check.a_id for check in store.checks}
    return [
        look_target_for(
            contact.id,
            observer=observer,
            target_position=_look_target_position(contact),
            heading_true_deg=ownship.heading_true_deg,
            pitch_deg=ownship.pitch_deg,
            bank_deg=ownship.bank_deg,
            object_type=contact.last_class_raw,
            current_level=contact.classification.level.name.lower(),
            position=contact.position,
            watched=effective_attention(
                contact.attention, contact.last_position, store.areas
            )[0]
            in ("watch", "priority"),
            area_check=contact.id in open_check_a_ids,
            believed_enemy=(iff_facts or {}).get(contact.id, {}).get("verdict")
            == "enemy",
        )
        for contact in store.contacts
    ]


def _cannot_look_cause(evidence: LookEvidence | None) -> str:
    """A human/log-readable name for *which* of
    `belief.expected_area.area_visibility`'s clauses is why a check
    resolved `"cannot_look"`, for `--expected-area-log`/`logger.info` only
    -- it never feeds back into the verdict itself, which
    `area_visibility` already decided. Checked in the same order that
    function checks them; the first failing clause is reported, since
    `area_visibility` itself treats them as one conjunction and does not
    rank which one "mattered most" when several fail at once. `"none"`
    (every clause passed) only occurs for a `probe_clear` entry of exactly
    `False` -- `area_visibility`'s own second `if`, checked last here
    too."""
    if evidence is None:
        return "no_evidence"
    if not evidence.area_fits_one_look_now:
        return "area_too_wide"
    if not evidence.look_completed_naturally:
        return "look_not_completed"
    if not evidence.inside_cockpit_mask:
        return "outside_cockpit_mask"
    if not evidence.within_binocular_presence_range:
        return "out_of_presence_range"
    if evidence.occluded:
        return "occluded"
    if not evidence.probe_seq_matches:
        return "probe_seq_mismatch"
    if not evidence.probe_time_in_window:
        return "probe_stale"
    if any(answer is None for answer in evidence.probe_clear):
        return "probe_no_answer"
    return "probe_blocked"


def _get_line_of_sight_cached(
    runner: ConsolePerceptionRunner,
    aircraft_client: AircraftLayerClient,
    poll_stamp: float,
) -> dict[str, object] | None:
    """`GET /line_of_sight/latest` shared across this poll's two
    independent consumers (`_resolve_expected_area_checks`'s probe
    answers and `_compose_and_relay_terrain`'s terrain answer), rather
    than each issuing its own fetch of the identical cached collector
    snapshot. `poll_stamp` is the caller's own `ownship.t_sim`/`now_sim`
    for this poll -- the same value at both call sites a single poll
    ever runs with, so a cache entry from any OTHER poll is a plain
    miss, never read as this poll's answer. A failed fetch is cached as
    `None` too, so the second call site this poll does not repeat a
    request the first one already found unreachable."""
    if runner._los_cache is not None and runner._los_cache[0] == poll_stamp:
        return runner._los_cache[1]
    try:
        los = aircraft_client.get_line_of_sight_latest()
    except AircraftLayerError:
        los = None
    runner._los_cache = (poll_stamp, los)
    return los


def _resolve_expected_area_checks(
    runner: ConsolePerceptionRunner, ownship: OwnshipState
) -> None:
    """`belief.expected_area.resolve_checks`'s one production caller, run
    once per poll from `run_once` immediately after `self.store.tick()`:
    pushes/clears this poll's probe points, reads back whatever
    `LineOfSightSnapshot.probes` answer the aircraft layer last received,
    assembles every state param `resolve_checks` needs from real
    optic/world-model state, and calls it. A true no-op whenever no check
    is open (the trigger is off by default and `MAX_OPEN_CHECKS` caps it
    at 2 even when it is on).

    **Probe push/clear runs even with no checks open**, so a check that
    closed *this* poll has its own points cleared (`N = 0`) the very next
    poll rather than leaving a stale request standing -- `aircraft_
    client.post_probe_points` is only actually called "on change"
    (mirroring `post_look_direction`), so an all-checks-closed poll sends
    the empty list exactly once.

    **`a_was_announced`** is approximated as "A has ever had a
    `CONTACT_DETECTED`/`CONTACT_REACQUIRED` event appended to its own
    log" (`Contact.last_event_emitted_sim`) -- the belief layer has no
    narrower "was this ever actually *spoken*" bookkeeping; that is
    `CalloutScheduler`'s own gated/cooldown/mask decision, made per-event
    rather than per-contact. `record_relocation`/`record_absence` are
    both additive, speech-adjacent lines, so an occasional over- or
    under-fire here costs one extra or missing line, never a wrong fact
    -- this is why the approximation is taken rather than threading a new
    per-contact field through for this alone. Revisit if a flown sortie's
    `--speech-log` shows it misfiring often enough to matter.

    **`relocation_warranted_by_b`'s "after" state is B's own *current*
    believed position**, not the post-merge fused estimate `merge_
    contact` would produce -- computing that ahead of the very merge it
    is the precondition for would be circular. B's own percepts are what
    a relocation line is reporting, so this is the natural question to
    ask, not an approximation of a different one."""
    checks = runner.store.checks
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)

    points: list[tuple[int, int]] = []
    for check in checks:
        a_for_probe = runner.store.contact(check.a_id)
        if a_for_probe is not None:
            points.extend(probe_points_for(a_for_probe, ownship.t_sim, observer))
    points_t = tuple(points)
    if points_t != runner._last_probe_points:
        next_seq = runner._last_probe_seq + 1
        try:
            runner.aircraft_client.post_probe_points(next_seq, points_t)
            runner._last_probe_points = points_t
            runner._last_probe_seq = next_seq
        except AircraftLayerError:
            logger.warning("probe-points push failed (continuing)", exc_info=True)

    if not checks:
        return

    # Check open/verdict is belief-layer, has no ground truth of its own,
    # and so does not fit `--detection-trace`'s own
    # `DetectionTrace`/`GateOutcome` schema (no `belief/` import there, per
    # that module's own docstring) or `--belief-truth-log`'s
    # `BeliefTruthRow` (every row requires a matched ground-truth object).
    # `logger.debug`/`logger.info` below go to stderr, for a developer
    # watching live; `runner.expected_area_log_sink` (`--expected-area-log`)
    # is the structured, file-captured record `sortie-log-triage` reduces --
    # see `expected_area_log.py`'s own module docstring for why neither
    # existing sortie log fits and this is the closest existing pattern
    # instead (a per-run JSONL log, same shape as `--group-trace`'s).
    for check in checks:
        logger.debug(
            "expected-area check open: b=%s a=%s kind=%s age_s=%.1f released=%s",
            check.b_id,
            check.a_id,
            check.kind,
            ownship.t_sim - check.opened_sim,
            check.released,
        )
        if runner.expected_area_log_sink is not None:
            runner.expected_area_log_sink(
                {
                    "t_sim": ownship.t_sim,
                    "event": "open",
                    "b_id": check.b_id,
                    "a_id": check.a_id,
                    "kind": check.kind,
                    "age_s": ownship.t_sim - check.opened_sim,
                    "released": check.released,
                }
            )

    los = _get_line_of_sight_cached(runner, runner.aircraft_client, ownship.t_sim)
    probes = los.get("probes") if los is not None else None

    look_evidence: dict[str, LookEvidence] = {}
    a_observed: dict[str, bool] = {}
    relocation_warranted_by_b: dict[str, bool] = {}
    a_was_announced: dict[str, bool] = {}

    for index, check in enumerate(checks):
        a = runner.store.contact(check.a_id)
        b = runner.store.contact(check.b_id)
        if a is None or b is None:
            continue

        # The vignette rule: A's own `last_seen_sim` only ever advances via
        # a percept that genuinely resolved onto A (continuity or the gate)
        # -- B is founded fresh at trigger time and never folds into A
        # until `resolve_checks` itself does it, so this is exactly "A
        # recorded a percept not attributed to B since the check opened",
        # with no extra bookkeeping needed.
        a_observed[check.a_id] = a.last_seen_sim > check.opened_sim

        a_look = look_target_for(
            a.id,
            observer=observer,
            target_position=_look_target_position(a),
            heading_true_deg=ownship.heading_true_deg,
            pitch_deg=ownship.pitch_deg,
            bank_deg=ownship.bank_deg,
            object_type=a.last_class_raw,
            current_level=a.classification.level.name.lower(),
            position=a.position,
        )

        area_fits_now = area_fits_one_look(a, ownship.t_sim, observer)

        report = runner.optic_state.area_look_reports.get(check.a_id)
        look_completed_naturally = (
            report is not None
            and report.natural_end
            and report.steady
            and area_look_covers(report, a_look.azimuth_deg, a_look.elevation_deg)
        )

        inside_mask = is_visible(
            mask_for(runner.station), a_look.azimuth_deg, a_look.elevation_deg
        )

        profile = profile_for(a.last_class_raw)
        extent = apparent_extent_m(profile, None)
        distinctiveness = distinctiveness_of(profile)
        presence_m, _unused_class_m, _unused_type_m = tier_ranges(
            presence_size_m=profile.size_m,
            recognition_extent_m=extent,
            optic=BINOCULAR_OPTIC,
            distinctiveness=distinctiveness,
        )
        within_presence = a_look.range_m <= presence_m

        occluded = False
        if runner.area_forest_occlusion is not None:
            occluded = runner.area_forest_occlusion.occluded(a.position.x, a.position.z)

        base = index * PROBE_POINTS_PER_CHECK
        if probes is not None and isinstance(probes, dict) and report is not None:
            probe_seq_matches = probes.get("seq") == runner._last_probe_seq
            probe_time = probes.get("dcs_model_time_s")
            window_end_sim = (
                report.look_ended_sim
                if report.look_ended_sim is not None
                else ownship.t_sim
            )
            probe_time_in_window = isinstance(probe_time, (int, float)) and (
                report.look_started_sim - 2.0 <= probe_time <= window_end_sim + 2.0
            )
            clear_raw = probes.get("clear")
            clear_list = clear_raw if isinstance(clear_raw, list) else []
            probe_clear = cast(
                "tuple[bool | None, bool | None, bool | None]",
                tuple(
                    clear_list[base + i] if base + i < len(clear_list) else None
                    for i in range(PROBE_POINTS_PER_CHECK)
                ),
            )
        else:
            probe_seq_matches = False
            probe_time_in_window = False
            probe_clear = (None, None, None)

        look_evidence[check.b_id] = LookEvidence(
            area_fits_one_look_now=area_fits_now,
            look_completed_naturally=look_completed_naturally,
            inside_cockpit_mask=inside_mask,
            within_binocular_presence_range=within_presence,
            occluded=occluded,
            probe_seq_matches=probe_seq_matches,
            probe_time_in_window=probe_time_in_window,
            probe_clear=probe_clear,
        )

        before = relative_geometry(ownship, _look_target_position(check.a_snapshot))
        after = relative_geometry(ownship, _look_target_position(b))
        relocation_warranted_by_b[check.b_id] = relocation_warranted(
            before_clock=cast(int, before["clock_position"]),
            before_range_m=cast(float, before["range_m"]),
            before_bearing_deg=cast(float, before["bearing_deg"]),
            after_clock=cast(int, after["clock_position"]),
            after_range_m=cast(float, after["range_m"]),
            after_bearing_deg=cast(float, after["bearing_deg"]),
        )

        a_was_announced[check.a_id] = (
            CONTACT_DETECTED in a.last_event_emitted_sim
            or CONTACT_REACQUIRED in a.last_event_emitted_sim
        )

    paused = runner.attack_run_state is not None or runner.atgm_run_state is not None

    outcomes = resolve_checks(
        runner.store,
        checks,
        now_sim=ownship.t_sim,
        deadline_s=_EXPECTED_AREA_HOLD_DEADLINE_S,
        look_evidence=look_evidence,
        a_observed=a_observed,
        relocation_warranted_by_b=relocation_warranted_by_b,
        a_was_announced=a_was_announced,
        paused=paused,
    )
    # `check.kind` for the verdict row too (`sortie-log-triage`'s own
    # merge-echo-suppression count needs it without a cross-row join):
    # built from `checks` (this poll's own snapshot, captured above
    # before any of them closed), not re-read from `store` -- a closed
    # check is gone from `store.checks` by the time this loop runs.
    kind_by_b_id = {c.b_id: c.kind for c in checks}
    for outcome in outcomes:
        if outcome.verdict != "still_open":
            cause = (
                _cannot_look_cause(look_evidence.get(outcome.b_id))
                if outcome.verdict == "cannot_look"
                else None
            )
            logger.info(
                "expected-area check resolved: b=%s a=%s verdict=%s relocation=%s "
                "paused=%s cause=%s",
                outcome.b_id,
                outcome.a_id,
                outcome.verdict,
                outcome.relocation_line,
                paused,
                cause,
            )
            if runner.expected_area_log_sink is not None:
                runner.expected_area_log_sink(
                    {
                        "t_sim": ownship.t_sim,
                        "event": "verdict",
                        "b_id": outcome.b_id,
                        "a_id": outcome.a_id,
                        "kind": kind_by_b_id.get(outcome.b_id),
                        "verdict": outcome.verdict,
                        "relocation": outcome.relocation_line,
                        "paused": paused,
                        "cannot_look_cause": cause,
                    }
                )


def attack_run_trigger_edges(
    *,
    active_before: bool,
    engaged_missiles: bool | None,
    active_after_command: bool,
    active_after_drain: bool,
) -> tuple[EffectorTrigger, ...]:
    """The attack-run effector triggers one poll fires (user's rule), from
    whether a run was active before this poll's command, after it, and
    after `drain_attack_run`. `engaged_missiles` is `None` when no
    `engage` was applied this poll, else whether it carried `missiles`.

    A start fires only when no run was active before ("re-engaging
    during a run: no"), and the missiles variant replaces the plain one
    ("only the missile one"). A stop fires on any end ("all of them"):
    a disengage, or `drain_attack_run` returning `None` (drop target,
    cancel, lost contact) -- including a run that starts and ends in
    the same poll, which fires both, start first."""
    triggers: list[EffectorTrigger] = []
    if engaged_missiles is not None and not active_before:
        triggers.append(
            EffectorTrigger.ATTACK_RUN_START_MISSILES
            if engaged_missiles
            else EffectorTrigger.ATTACK_RUN_START
        )
    if (active_before and not active_after_command) or (
        active_after_command and not active_after_drain
    ):
        triggers.append(EffectorTrigger.ATTACK_RUN_STOP)
    return tuple(triggers)


def _sight_lock_seen(
    sight_head: SightHead, atgm_run_state: AtgmRunState | None
) -> bool:
    """Whether the ATGM run's locked contact is currently resolved
    *through the 9K113 sight itself* -- `sight_head.aim_source == "seen"`
    for that exact contact, never merely `sight_head.aim_source == "seen"`
    on its own, which can be `True` for an entirely different contact an
    ordinary (unlocked) `SIGHTING` look just admitted.

    One function so `run_once`'s `sight_lock_seen` keyword to
    `decide_optic` (the bearing-line depression search) and the poll
    loop's own "Tracking." edge detector
    (`crew_console.drain_sight_lock_tracking`) never disagree about what
    "seen" means for this feature. `False` whenever no ATGM run is
    engaged."""
    return (
        atgm_run_state is not None
        and sight_head.aim_source == "seen"
        and sight_head.seen_contact_id == atgm_run_state.contact_id
    )


def _sight_lock_eye_seen(
    store: ContactStore,
    atgm_run_state: AtgmRunState | None,
    previous_optic: Optic,
    previous_poll_sim: float | None,
) -> bool:
    """Whether the ATGM run's locked contact was admitted on the previous
    poll through the naked eye or binoculars (`[[BL-B181]]`) -- the poll
    the eyes found it, so the lock can hand the look back to the 9K113,
    pointed at those angles. One optic per poll, so the previous poll's
    optic is the one that saw it. `False` whenever no ATGM run is
    engaged."""
    if atgm_run_state is None or previous_poll_sim is None:
        return False
    if previous_optic not in (UNAIDED_OPTIC, BINOCULAR_OPTIC):
        return False
    contact = store.contact(atgm_run_state.contact_id)
    return contact is not None and contact.last_seen_sim == previous_poll_sim


#: The band a binocular search sweeps: from where the naked eye runs out
#: to where the binoculars do, for a mid-sized vehicle. Sweeping nearer
#: re-covers ground the scan phase alternating with this one has already
#: covered; sweeping further covers ground the instrument cannot resolve
#: anyway. Stated as a constant rather than computed per contact because a
#: search has no contact yet -- that is what it is looking for.
_SEARCH_BAND_M: tuple[float, float] = (2_333.0, 5_647.0)


def _to_body_relative_steps(
    steps: Sequence[tuple[float, float]],
    ownship: OwnshipState,
    *,
    preserve_azimuth: bool = False,
) -> list[tuple[float, float]]:
    """Rotate `search_pattern`'s ground-anchored (heading-relative azimuth,
    horizon-relative depression) steps into true body-relative directions,
    using the current pitch and bank: the 9K113's mechanical limits rotate
    with the airframe, not with the ground, so a step generated from
    altitude/range alone must be rotated into the airframe frame before it
    is tested against `within_field_of_regard` or used as a look aim.
    Shared by every sweep generator below (`_search_sweep`/`_sight_in_
    regard_sweep`/`_sight_out_of_regard_sweep`) so the one conversion lives
    in one place."""
    body_steps: list[tuple[float, float]] = []
    for azimuth_deg, elevation_deg in steps:
        direction = heading_relative_to_body_relative(
            azimuth_deg,
            elevation_deg,
            heading_true_deg=ownship.heading_true_deg,
            pitch_deg=ownship.pitch_deg,
            bank_deg=ownship.bank_deg,
        )
        body_steps.append(
            (
                azimuth_deg if preserve_azimuth else direction.azimuth_deg,
                direction.elevation_deg,
            )
        )
    return body_steps


def _search_sweep(
    scan_plan: ScanPlan, ownship: OwnshipState
) -> list[tuple[float, float]]:
    """The binocular sweep for the currently-commanded sector, or empty.

    **Empty for a free scan, deliberately**: searching is something the
    player asks for by naming a place to look. A free scan is Petrovich
    deciding where to look for himself, and turning that into a binocular
    sweep would spend most of every minute glassed for no one's reason.

    The band swept starts where the naked eye runs out and ends where the
    binoculars do -- sweeping nearer than that re-covers ground the scan
    phase alternating with this one has already covered.

    **Gated on `commanded_sector` alone, not `commanded_legs`**: a bare
    o'clock hour or a converted compass-sector scan gets no binocular
    search band. `SECTOR_WEDGE_DEG` has no entry for either -- there is no
    named sector to look up a half-width for.

    **Swept around the commanded sector's own centre, not dead ahead**
    (user: *"fix the binocular search sector"*): a commanded
    `left`/`right`/`full` scan must sweep its own sector, not around 0 deg
    -- only `ahead`'s own centre happens to be 0.

    **Rotated into body-relative before being returned**: `search_
    pattern`'s own steps are heading/horizon-relative (level-flight
    geometry), but a binocular aim is a body-relative direction like any
    other (`perception.gaze.Gaze.center_azimuth_deg`'s own convention), so
    pitch and bank have to be applied before this leaves the function --
    `_to_body_relative_steps`'s own docstring has the conversion.

    **A `scan_point` box (`ScanPlan.search_box`) is swept the same way**,
    with the box's own centre, half-width and range band in place of a
    named sector's, and the height above the point (not AGL under
    ownship) setting each band's depression."""
    fov_full_width_deg = (BINOCULAR_OPTIC.fov_half_angle_deg or 0.0) * 2.0
    if fov_full_width_deg <= 0.0:
        return []
    if scan_plan.angular_box is not None:
        return angular_box_sweep(BINOCULAR_OPTIC, scan_plan.angular_box)
    sweep = scan_plan.azimuth_sweep
    box = scan_plan.search_box
    if box is not None:
        center_deg, half_width_deg = box.center_azimuth_deg, box.half_width_deg
        near_m, far_m, height_m = box.near_m, box.far_m, box.height_m
    elif sweep is not None and sweep.goal.glass_search:
        center_deg, half_width_deg = sweep.relative_wedge
        near_m, far_m = _SEARCH_BAND_M
        height_m = max(ownship.alt_agl_m, 0.0)
    elif scan_plan.commanded_sector is not None:
        center_deg, half_width_deg = SECTOR_WEDGE_DEG[scan_plan.commanded_sector]
        near_m, far_m = _SEARCH_BAND_M
        height_m = max(ownship.alt_agl_m, 0.0)
    else:
        return []
    steps = search_pattern(
        center_azimuth_deg=center_deg,
        sector_half_width_deg=half_width_deg,
        near_m=near_m,
        far_m=far_m,
        altitude_agl_m=height_m,
        fov_full_width_deg=fov_full_width_deg,
    )
    return _to_body_relative_steps(
        steps,
        ownship,
        preserve_azimuth=sweep is not None and not sweep.goal.world_relative,
    )


def _split_sector_by_regard(
    center_deg: float, half_width_deg: float, regard_half_deg: float
) -> tuple[tuple[float, float] | None, list[tuple[float, float]]]:
    """Splits a sector's full span into its in-regard sub-span (a single
    `(center, half_width)`, or `None` if the span and the regard do not
    overlap at all -- never actually reached by any of the four named
    `RelativeSector` values, every one of which straddles or contains
    azimuth 0) and zero, one, or two out-of-regard sub-spans (two only
    for `full`, whose span strictly contains the whole regard band). Pure
    geometry, no DCS/ownship dependency.

    Worked against `SECTOR_WEDGE_DEG` and `regard_half_deg=60.0`: `ahead`
    (0,30) -> in-span (0,30), no out-spans (fully inside). `left` (-60,30)
    -> in-span (-45,15), one out-span (-75,15). `right` (60,30) -> in-span
    (45,15), one out-span (75,15). `full` (0,90) -> in-span (0,60), two
    out-spans, (-75,15) and (75,15).

    **Each out-span is clamped to the original span's own far edge**
    (`min(span_high, -regard_half_deg)` / `max(span_low, regard_half_deg)`)
    -- not fixed at the regard boundary unconditionally -- so a span that
    lies *entirely* outside the regard on one side (never reached by any
    of the four named sectors, which all straddle or contain azimuth 0)
    still returns its own true extent as the out-span, rather than one
    stretched to include ground between the regard boundary and the span
    that was never actually part of the sector."""
    span_low, span_high = center_deg - half_width_deg, center_deg + half_width_deg
    in_low, in_high = max(span_low, -regard_half_deg), min(span_high, regard_half_deg)
    in_span = (
        ((in_low + in_high) / 2.0, (in_high - in_low) / 2.0)
        if in_low < in_high
        else None
    )
    out_spans: list[tuple[float, float]] = []
    if span_low < -regard_half_deg:
        lo, hi = span_low, min(span_high, -regard_half_deg)
        out_spans.append(((lo + hi) / 2.0, (hi - lo) / 2.0))
    if span_high > regard_half_deg:
        lo, hi = max(span_low, regard_half_deg), span_high
        out_spans.append(((lo + hi) / 2.0, (hi - lo) / 2.0))
    return in_span, out_spans


def _scan_aim_filter(
    goal: ScanAzimuth | ScanBox | None, ownship: OwnshipState
) -> Callable[[float, float], bool] | None:
    if goal is None:
        return None

    def inside(azimuth: float, elevation: float) -> bool:
        if isinstance(goal, ScanBox):
            return (
                goal.left_deg <= azimuth <= goal.right_deg
                and goal.down_deg <= elevation <= goal.up_deg
            )
        if goal.world_relative:
            azimuth, _ = world_direction_from_body(
                azimuth,
                elevation,
                heading_true_deg=ownship.heading_true_deg,
                pitch_deg=ownship.pitch_deg,
                bank_deg=ownship.bank_deg,
            )
        return angular_delta_deg(azimuth, goal.center_deg) <= goal.half_width_deg

    return inside


def _sight_scan_goal(scan_plan: ScanPlan) -> ScanAzimuth | ScanBox | None:
    """The live 9K113 search bounds, in the frame used by the scan order."""
    sweep = scan_plan.azimuth_sweep
    if sweep is None:
        return scan_plan.angular_box
    if sweep.goal.world_relative:
        return sweep.goal
    center, half_width = sweep.sight_wedge
    return replace(sweep.goal, center_deg=center, half_width_deg=half_width)


def _sight_commanded_sector(
    scan_plan: ScanPlan, ownship: OwnshipState
) -> tuple[float, float] | None:
    """The sight's own view of a *commanded* sector, or `None` when
    nothing is commanded (free scan). Reads `SIGHT_SECTOR_WEDGE_DEG`/
    `SIGHT_AHEAD_LEGS` (the sight's own, wider sector widths), never
    `SECTOR_WEDGE_DEG` (the naked eye's/binoculars' own narrower
    convention, read by `_search_sweep`) -- the sight's sector widths
    diverge from the naked eye's, so these are two tables, not one.

    `"ahead"` alternates between `SIGHT_AHEAD_LEGS`'s two windows, toggled
    by `ownship.t_sim` on `SIGHT_AHEAD_WINDOW_DWELL_S` -- user: *"could
    well be alternating sequence -30 to +10 deg and -10 to +30 deg"*.
    `left`/`right`/`full` are a plain table lookup.

    A commanded single o'clock hour (`ScanPlan.commanded_legs`, exactly
    one entry) resolves to its own 30 deg wedge via `_gaze_for_clock_
    hour`'s azimuth formula -- *"one o'clock sector such scan is
    comanded"* -- the same geometry a named sector gets. A multi-leg
    `commanded_legs` (a compass-absolute scan) spans its legs. A
    `scan_point` box is not a sector: `_sight_in_regard_sweep` and
    `_sight_out_of_regard_sweep` read `ScanPlan.search_box` themselves."""
    if scan_plan.azimuth_sweep is not None:
        return scan_plan.azimuth_sweep.sight_wedge
    if scan_plan.commanded_sector == "ahead":
        index = int(ownship.t_sim // SIGHT_AHEAD_WINDOW_DWELL_S) % len(SIGHT_AHEAD_LEGS)
        return SIGHT_AHEAD_LEGS[index]
    if scan_plan.commanded_sector is not None:
        return SIGHT_SECTOR_WEDGE_DEG[scan_plan.commanded_sector]
    if scan_plan.commanded_legs is not None and len(scan_plan.commanded_legs) == 1:
        gaze = _gaze_for_clock_hour(scan_plan.commanded_legs[0])
        return gaze.center_azimuth_deg, gaze.half_width_deg
    if scan_plan.commanded_legs is not None:
        # A compass-absolute scan (several o'clock legs, ordered left to
        # right by `legs_within_wedge`) is a commanded area too -- the span
        # from the first leg's left edge to the last leg's right edge,
        # never the default sector.
        first = _gaze_for_clock_hour(scan_plan.commanded_legs[0])
        last = _gaze_for_clock_hour(scan_plan.commanded_legs[-1])
        left_deg = first.center_azimuth_deg - first.half_width_deg
        right_deg = last.center_azimuth_deg + last.half_width_deg
        span_deg = (right_deg - left_deg) % 360.0
        center_deg = (left_deg + span_deg / 2.0 + 180.0) % 360.0 - 180.0
        return center_deg, span_deg / 2.0
    return None


def _scan_is_commanded(scan_plan: ScanPlan) -> bool:
    """Whether the pilot commanded a scan area (a sector, o'clock,
    compass/bearing, or a `scan_point` box such as "scan mark") rather
    than the default full scan -- with one commanded, the sight searches
    only there or is not used."""
    return (
        scan_plan.commanded_sector is not None
        or scan_plan.commanded_legs is not None
        or scan_plan.search_box is not None
        or scan_plan.azimuth_sweep is not None
        or scan_plan.angular_box is not None
    )


def _commanded_or_default_sector(
    scan_plan: ScanPlan, ownship: OwnshipState, regard_half_deg: float
) -> tuple[float, float]:
    """The sector the sight's own search cycle should cover -- a commanded
    sector at its own commanded width if one exists (never widened: `ahead`
    stays its own 40 deg window), else the sight's full field of regard
    centred on flight direction (user: "flight direction as normal
    default") -- there is no commanded width to respect in the default
    case, and the regard is a genuine physical bound, not an invented UX
    cap (the reason `MAX_SEARCH_SECTOR_HALF_WIDTH_DEG` is deliberately
    *not* applied here). Centre `0.0` is the same convention
    `_back_to_home`'s own dead-ahead fallback uses."""
    commanded = _sight_commanded_sector(scan_plan, ownship)
    if commanded is not None:
        return commanded
    return 0.0, regard_half_deg


def _sight_in_regard_sweep(
    scan_plan: ScanPlan,
    ownship: OwnshipState,
    *,
    optic: Optic,
    near_m: float,
    far_m: float,
) -> list[tuple[float, float]]:
    """One leg of the sight's own search cycle (wide, or either of
    narrow's near/far bands) over whatever sub-span of the commanded-or-
    default sector the sight can actually reach.

    **Rotated into body-relative, then filtered through `within_field_of_
    regard`.** `search_pattern`'s azimuth is already kept inside `regard`
    by construction (`max_half_width_deg=regard` below), but its elevation
    is pure range/altitude geometry (`atan2(altitude_agl_m, range_m)`,
    unbounded below) with no awareness of pitch, bank, or this optic's own
    `regard_elevation_down_deg` -- the mount's actual limit is relative to
    the airframe's boresight, not to the ground (user: *"nose low position
    at high altitude would allow a near scan... it is not about distance,
    but angles relative to boresight"*), so a step generated from altitude
    alone has to be rotated into the body frame (`_to_body_relative_steps`)
    before the regard check means anything. Rejecting (not clamping) the
    offending steps here is the same choice `look_sweep` makes for the
    sight's look-sweep path -- a step the mount cannot physically reach is
    dropped, not pointed at the envelope edge and attributed to ground
    that was never validated. A leg that filters down to empty is handled
    by the leg-advance/`_idle_sight_rest` fallback, and is recomputed
    fresh every poll from the current attitude -- so a leg emptied by a
    transient nose-up attitude is reachable again the moment the nose
    comes back down, with no extra state to reset."""
    regard = SIGHT_WIDE_OPTIC.regard_azimuth_half_deg or 0.0
    if scan_plan.angular_box is not None:
        return angular_box_sweep(optic, scan_plan.angular_box)
    sweep = scan_plan.azimuth_sweep
    world = sweep is not None and sweep.goal.world_relative
    box = scan_plan.search_box
    if box is not None:
        # A `scan_point` box (scan mark) -- this leg covers the part of its
        # own range band that falls inside the box, aimed at the box's
        # ground (`height_m` is ownship height above the mark, not above
        # the ground below ownship).
        center_deg, half_width_deg = box.center_azimuth_deg, box.half_width_deg
        near_m, far_m = max(near_m, box.near_m), min(far_m, box.far_m)
        if near_m >= far_m:
            return []
        height_m = max(box.height_m, 0.0)
    else:
        center_deg, half_width_deg = _commanded_or_default_sector(
            scan_plan, ownship, regard
        )
        height_m = max(ownship.alt_agl_m, 0.0)
    in_span: tuple[float, float] | None
    if world:
        # Gimbal limits apply after the ground direction rotates into the
        # airframe. Clipping in the heading frame can discard reachable aim.
        in_span = (center_deg, half_width_deg)
    else:
        in_span, _ = _split_sector_by_regard(center_deg, half_width_deg, regard)
    if in_span is None:
        return []
    in_center_deg, in_half_width_deg = in_span
    fov_full_width_deg = (optic.fov_half_angle_deg or 0.0) * 2.0
    if fov_full_width_deg <= 0.0:
        return []
    steps = search_pattern(
        center_azimuth_deg=in_center_deg,
        sector_half_width_deg=in_half_width_deg,
        near_m=near_m,
        far_m=far_m,
        altitude_agl_m=height_m,
        fov_full_width_deg=fov_full_width_deg,
        max_half_width_deg=half_width_deg if world else regard,
    )
    body_steps = _to_body_relative_steps(
        steps, ownship, preserve_azimuth=sweep is not None and not world
    )
    return [
        step for step in body_steps if within_field_of_regard(optic, step[0], step[1])
    ]


def _sight_out_of_regard_sweep(
    scan_plan: ScanPlan, ownship: OwnshipState
) -> list[tuple[float, float]]:
    """Binoculars, for the portion of a *commanded* sector the sight
    cannot reach -- empty when nothing is commanded (the synthesized
    default sector is exactly the regard width, by construction, so it
    never has an out-of-regard remainder). With the sight's own wider
    sector table (`_sight_commanded_sector`), `left`/`right`/`full`/`ahead`
    are all [subset of] the regard by construction too, so this is empty
    for every named sector -- only a commanded single o'clock hour
    straddling or outside +-60 deg (4-8 o'clock) produces a remainder.
    `full`'s two out-spans (were it ever to have any) are concatenated
    into one list -- `OpticPhase.SEARCHING`'s own dispatch just steps
    through whatever sequence it is given, so two remainder pieces need no
    new state, only a longer list.

    **Rotated into body-relative before being returned**, same as
    `_sight_in_regard_sweep`'s own aim -- binoculars have no field of
    regard to filter against, but the binocular aim frame still has to
    agree with every other optic's, or a step generated here would point
    at the wrong patch of ground whenever the aircraft is not level."""
    box = scan_plan.search_box
    commanded: tuple[float, float] | None
    if box is not None:
        # The part of a scan-mark box the sight cannot reach is the
        # binoculars', at the box's own range and ground.
        commanded = (box.center_azimuth_deg, box.half_width_deg)
        near_m, far_m = box.near_m, box.far_m
        height_m = max(box.height_m, 0.0)
    else:
        commanded = _sight_commanded_sector(scan_plan, ownship)
        near_m, far_m = (
            _SEARCH_BAND_M  # the binocular band; narrow bands are the sight's own
        )
        height_m = max(ownship.alt_agl_m, 0.0)
    if commanded is None:
        return []
    regard = SIGHT_WIDE_OPTIC.regard_azimuth_half_deg or 0.0
    center_deg, half_width_deg = commanded
    sweep = scan_plan.azimuth_sweep
    world = sweep is not None and sweep.goal.world_relative
    if world and half_width_deg <= FOCUS_CONE_HALF_WIDTH_DEG:
        out_spans = [(center_deg, half_width_deg)]
    else:
        _, out_spans = _split_sector_by_regard(center_deg, half_width_deg, regard)
    fov_full_width_deg = (BINOCULAR_OPTIC.fov_half_angle_deg or 0.0) * 2.0
    if fov_full_width_deg <= 0.0:
        return []
    steps: list[tuple[float, float]] = []
    for out_center_deg, out_half_width_deg in out_spans:
        steps.extend(
            search_pattern(
                center_azimuth_deg=out_center_deg,
                sector_half_width_deg=out_half_width_deg,
                near_m=near_m,
                far_m=far_m,
                altitude_agl_m=height_m,
                fov_full_width_deg=fov_full_width_deg,
            )
        )
    body_steps = _to_body_relative_steps(
        steps, ownship, preserve_azimuth=sweep is not None and not world
    )
    if world:
        return [step for step in body_steps if abs(step[0]) > regard]
    return body_steps


def _sight_point_sweep(
    bounded_look: BoundedSightLook | None, ownship: OwnshipState
) -> list[tuple[float, float]]:
    """A `look <o'clock>`/`look <compass>`'s own search steps, or empty
    when none is active. `bounded_look`'s wedge/band is fed straight to
    `search_pattern`, the sibling of `_sight_in_regard_sweep` above but
    driven directly by a given `(center_deg, half_width_deg, near_m,
    far_m)` rather than derived from a commanded sector -- a bounded look
    is not a `ScanPlan` command (no exact aim line, a wedge expressed the
    same way a commanded sector is), so there is no `ScanPlan` to read it
    from.

    Filtered through the same `within_field_of_regard` + body-relative
    rotation `_sight_in_regard_sweep` applies -- a wedge that straddles
    the sight's own field of regard (never reached for an o'clock hour,
    possible for a compass bearing behind the regard) yields an empty
    in-span and this returns `[]`, same defensive handling `_advance_
    bounded_look` gives an empty `steps` sequence."""
    if bounded_look is None:
        return []
    if bounded_look.point is not None and bounded_look.radius_m is not None:
        # Ground-point box (`BoundedSightLook.point`): rebuilt every poll
        # from the current pose, the same box `_search_sweep` gives the
        # binoculars for a `scan_point` task.
        box = scan_point_box(
            GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m),
            bounded_look.point,
            bounded_look.radius_m,
            ownship.heading_true_deg,
        )
        center_deg, half_width_deg = box.center_azimuth_deg, box.half_width_deg
        near_m, far_m, height_m = box.near_m, box.far_m, box.height_m
    else:
        center_deg, half_width_deg = (
            bounded_look.center_azimuth_deg,
            bounded_look.half_width_deg,
        )
        near_m, far_m = bounded_look.near_m, bounded_look.far_m
        height_m = max(ownship.alt_agl_m, 0.0)
    regard = SIGHT_WIDE_OPTIC.regard_azimuth_half_deg or 0.0
    in_span, _ = _split_sector_by_regard(center_deg, half_width_deg, regard)
    if in_span is None:
        return []
    in_center_deg, in_half_width_deg = in_span
    fov_full_width_deg = (SIGHT_WIDE_OPTIC.fov_half_angle_deg or 0.0) * 2.0
    if fov_full_width_deg <= 0.0:
        return []
    steps = search_pattern(
        center_azimuth_deg=in_center_deg,
        sector_half_width_deg=in_half_width_deg,
        near_m=near_m,
        far_m=far_m,
        altitude_agl_m=height_m,
        fov_full_width_deg=fov_full_width_deg,
        max_half_width_deg=regard,
    )
    body_steps = _to_body_relative_steps(steps, ownship)
    return [
        step
        for step in body_steps
        if within_field_of_regard(SIGHT_WIDE_OPTIC, step[0], step[1])
    ]


def _parse_mission_clock_dict(raw: object) -> tuple[float, int, int, int] | None:
    """Parse `GET /firing/latest`'s `"mission_clock"` sub-dict (`{"abs_
    time_s", "year", "month", "day"}`, `aircraft_client.get_firing_
    latest`'s own docstring) into `(abs_time_s, year, month, day)`, or
    `None` for anything else -- absent, not a dict, or a field missing/
    wrong-typed, **or `abs_time_s` non-finite (NaN/Infinity)** --
    defence in depth alongside `schema.firing.MissionClockSample.
    from_wire`'s own wire-boundary guard: this dict comes from
    `GET /firing/latest`'s JSON body, a second boundary a stale or
    unpatched aircraft-layer collector could still cross. `bool` is
    explicitly excluded from the numeric checks (`isinstance(x, bool)` is
    also `isinstance(x, int)` in Python) the same way every other
    wire-parsing function in this codebase does."""
    if not isinstance(raw, dict):
        return None
    abs_time_s = raw.get("abs_time_s")
    year = raw.get("year")
    month = raw.get("month")
    day = raw.get("day")
    if (
        isinstance(abs_time_s, (int, float))
        and not isinstance(abs_time_s, bool)
        and math.isfinite(abs_time_s)
        and isinstance(year, int)
        and not isinstance(year, bool)
        and isinstance(month, int)
        and not isinstance(month, bool)
        and isinstance(day, int)
        and not isinstance(day, bool)
    ):
        return float(abs_time_s), year, month, day
    return None


def _resolve_sun_elevation_deg(
    runner: ConsolePerceptionRunner,
    ownship: OwnshipState,
    firing: dict[str, Any] | None,
) -> float | None:
    """This poll's own ambient sun elevation, or `None` only while no
    theatre is resolved (the loud-refusal/not-yet-started state,
    `runner.sources` already empty there, so nothing downstream reads this
    value meaningfully).

    **Once a theatre is resolved, this always returns a real `float`,
    never `None`** -- `None` would read as the "no dimming" no-op through
    `belief.optic_policy._light_factor_for`/`perception.light_level.
    light_factor`, i.e. full daylight, which is exactly the fallback the
    user's rule forbids (*"mission should always have both readable. Error
    if not."*). A sample counts as fresh only when it **differs** from
    `runner.light_level_last_clock`, not merely when `GET /firing/latest`
    parses -- `EmitterTracker.snapshot()` (aircraft-layer) keeps serving
    its last-ingested `MissionClockSample` verbatim once the Hook/collector
    feed dies, so a well-formed dict is not on its own evidence of a new
    one; treating it as fresh would leave a feed that died at noon
    reasoning as if it were permanently noon, never reaching the
    grace/error path below. A genuinely new sample updates `runner.light_
    level_last_clock`/`_model_time_s` and clears the unavailable-since
    timer; a repeated or absent sample starts that timer (if not already
    running) and the cached sample -- if any -- is extrapolated forward
    via the ownship model-time delta from the *last genuinely new*
    sample's capture time (sun elevation moves ~0.004 deg/s, so this stays
    accurate well past one poll, and keeps advancing correctly through a
    run of repeated/dead polls rather than freezing). Once the clock has
    been unreadable for longer than `MISSION_CLOCK_MAX_AGE_S` (covers both
    "never read one yet, right after mission load" and "the feed died or
    froze mid-mission" -- the same timer, the same bound, so "the first
    second after load" is simply this bound's ordinary grace window, not a
    separate case), or the ownship position cannot be projected to lat/lon
    for this theatre (`dcs_to_wgs84` raising `ValueError`), or the sun-
    elevation computation itself raises `ValueError` on a non-finite
    `abs_time_s`/intermediate (should not happen once
    `_parse_mission_clock_dict` has already rejected a non-finite stored
    sample, but the `abs_time_s` passed below is extrapolated fresh every
    poll and never passes back through that guard) -- none of these
    three should happen for an already-validated theatre/sample, but all
    are treated the same way rather than silently defaulting: this logs
    one `ERROR` for the
    mission (`runner.light_level_error_logged`) and returns `SIGHT_FULL_
    DARK_SUN_ELEV_DEG` -- forcing every optic's light factor to `(0.0,
    0.0, 0.0)` via the existing flat-floor clamp in `light_factor()`, the
    safe direction for the no-omniscience goal this whole feature exists
    for (better Petrovich sees too little than something no real crewman
    could). **The grace window stays wall-clock** (`time.monotonic()`),
    not sim-time: the Hook polls `GET /firing/latest` on its own 1 Hz
    wall-clock cadence regardless of DCS pause state, so wall time is the
    correct unit to bound *its* responsiveness against -- a paused mission
    legitimately reporting the same sample is a known, accepted gap, to
    be checked live rather than guarded in the unit suite."""
    runner.light_level_from_clock = False
    if runner.theatre is None:
        return None
    now_wall = time.monotonic()
    fresh = _parse_mission_clock_dict(
        firing.get("mission_clock") if firing is not None else None
    )
    if (
        fresh is not None
        and fresh != runner.light_level_last_clock
        and fresh != runner.mission_start_clock_baseline
    ):
        runner.light_level_clock_readings += 1
        runner.light_level_last_clock = fresh
        runner.light_level_last_clock_model_time_s = ownship.t_sim
        runner.light_level_unavailable_since_wall = None
        runner.light_level_error_logged = False
    elif runner.light_level_unavailable_since_wall is None:
        runner.light_level_unavailable_since_wall = now_wall

    stale_s = (
        now_wall - runner.light_level_unavailable_since_wall
        if runner.light_level_unavailable_since_wall is not None
        else 0.0
    )
    if runner.light_level_last_clock is not None and stale_s <= MISSION_CLOCK_MAX_AGE_S:
        abs_time_s0, year, month, day = runner.light_level_last_clock
        model_time_at_capture = (
            runner.light_level_last_clock_model_time_s
            if runner.light_level_last_clock_model_time_s is not None
            else ownship.t_sim
        )
        try:
            lat_deg, lon_deg = dcs_to_wgs84(runner.theatre, ownship.x, ownship.z)
        except ValueError:
            lat_deg, lon_deg = None, None
        if lat_deg is not None and lon_deg is not None:
            try:
                elevation = _compute_sun_elevation_deg(
                    year=year,
                    month=month,
                    day=day,
                    abs_time_s=abs_time_s0 + (ownship.t_sim - model_time_at_capture),
                    lat_deg=lat_deg,
                    lon_deg=lon_deg,
                )
            except ValueError:
                # Non-finite `abs_time_s`/intermediate --
                # `_parse_mission_clock_dict` already guards the stored
                # sample itself, but the extrapolated `abs_time_s` above
                # is computed fresh every poll and never passes back
                # through that guard, so it is checked here too. Treated
                # the same as the coordinate-projection failure below:
                # beyond-grace, never a silent daylight fallback.
                pass
            else:
                runner.light_level_from_clock = True
                return elevation
        # Coordinate projection failed for an already-validated theatre, or
        # the sun-elevation computation itself produced a non-finite value
        # -- should not happen, but treated as beyond-grace (always surfaced)
        # rather than silently falling back to the quiet "still within
        # grace" path below, which exists for the ordinary "no sample yet"
        # case, not a genuine anomaly.
        stale_s = MISSION_CLOCK_MAX_AGE_S + 1.0

    if stale_s <= MISSION_CLOCK_MAX_AGE_S:
        # Still within grace -- either the very first poll(s) of a mission
        # (no sample has ever arrived) or one/a few dropped Hook polls with
        # a cached sample still trusted above. Neither is "error if not
        # readable" yet; forced dark, logged nothing.
        return SIGHT_FULL_DARK_SUN_ELEV_DEG

    if not runner.light_level_error_logged:
        logger.error(
            "BL-B124: mission date/clock unreadable for %.1fs -- forcing "
            "Petrovich's ambient light factor to full dark (never a daylight "
            "fallback) until the firing-events Hook's mission_clock reads "
            "again",
            stale_s,
        )
        runner.light_level_error_logged = True
    return SIGHT_FULL_DARK_SUN_ELEV_DEG


def _apply_active_gaze(
    sources: list[PerceptionSource],
    tasks: TaskStore,
    *,
    scan_plan: ScanPlan | None = None,
    decision: OpticDecision | None = None,
    optic_state: OpticState | None = None,
    dt_s: float = 0.0,
    sight_head_body_az_deg: float | None = None,
    sight_head_body_el_deg: float | None = None,
    sun_elevation_deg: float | None = None,
    station: str = STATION_CO_PILOT,
) -> OpticState | None:
    """Assigns the resolved scan plan and optic onto whichever `sources`
    entry is a `NakedEyePerceptionSource` -- a true no-op for every other
    source, and for a `sources` list (e.g. in tests) that holds no
    naked-eye source at all. The same write-thread/single-assignment
    pattern `last_t_sim` uses safely (`run_once`'s only caller).

    `sun_elevation_deg` (default `None`, a true no-op) is resolved to
    `(1.0, 1.0, 1.0)`, or to `optic`'s own measured factor at this sun
    elevation, and assigned onto `source.light_factor` in the same loop as
    `source.optic` below -- deliberately *after* `decision` (this poll's
    already-resolved optic) is known, since `perception.light_level.
    light_factor`'s curve is per-optic (binoculars and the 9K113's orange
    filter dim differently from the naked eye at the same sun elevation):
    assigning it alongside the optic it was computed for, rather than
    threading a precomputed value from further up the call chain, is what
    keeps the two from ever disagreeing about which optic a given factor
    belongs to.

    Both are applied here rather than in two places because they are one
    act -- *where he is looking and through what* -- and splitting the
    application would let a gaze and an optic from different polls be used
    for the same evaluation.

    `scan_plan`/`decision` default to `None` so the two-argument call
    shape (`_apply_active_gaze(sources, tasks)`) still works and still
    resolves the scan plan itself: several tests construct sources and call
    this directly, and none of them care about the optic.

    **A glass phase overrides the scan plan with a fixed look.** The look
    is a `ScanPlan` holding one direction rather than a special case in
    the source: the source already resolves `gaze_at(now_sim, scan_plan)`
    every poll, so a plan whose every leg is the same direction *is* a
    fixed stare, and no branch is needed anywhere downstream.

    **`[[BL-B80]]`: "actual aim" splits by tier.** For a sight-tier optic,
    `sight_head_body_az_deg`/`sight_head_body_el_deg` (the simulated
    `SightHead`'s own body direction, `None` while it is not `free`) are
    the *only* source of `actual_aim_*` -- `advance_sight_aim` is never
    consulted for this tier. For every other optic (naked eye,
    binoculars), `advance_sight_aim`'s pass-through applies. `optic_state`
    is optional (`None` for a caller with no decision, including several
    tests that call this directly) -- when given, the returned
    `OpticState` (or `None` if nothing changed) is what the caller must
    persist back onto its own `optic_state` field, the same way `run_once`
    persists `decide_optic`'s return value.

    Also assigns `source.gaze_centre_elevation_deg` --
    `sight_cone.azimuth_deg`'s own elevation sibling, from the same
    `actual_aim_elevation_deg` read, same `sight_cone is not None` guard.

    `station` is assigned onto `source.station` in the same loop as
    `source.optic` below -- which crew station's cockpit mask the
    naked-eye channel's `check_visibility` call applies this poll.
    Defaults to `STATION_CO_PILOT`, a true no-op for a caller that does not
    pass one."""
    resolved_plan = scan_plan if scan_plan is not None else _active_gaze(tasks)
    optic = decision.optic if decision is not None else UNAIDED_OPTIC
    updated_state = optic_state
    is_sight_tier = optic in (SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC)
    if is_sight_tier:
        if sight_head_body_az_deg is not None and sight_head_body_el_deg is not None:
            if optic_state is not None:
                updated_state = replace(
                    optic_state,
                    actual_aim_azimuth_deg=sight_head_body_az_deg,
                    actual_aim_elevation_deg=sight_head_body_el_deg,
                )
            resolved_plan = ScanPlan.fixed_look_at(
                azimuth_deg=sight_head_body_az_deg,
                elevation_deg=sight_head_body_el_deg,
            )
        elif optic_state is not None and (
            optic_state.actual_aim_azimuth_deg is not None
            or optic_state.actual_aim_elevation_deg is not None
        ):
            # The head is not `free` yet -- no aim to perceive through.
            updated_state = replace(
                optic_state,
                actual_aim_azimuth_deg=None,
                actual_aim_elevation_deg=None,
            )
    elif (
        decision is not None
        and decision.look_azimuth_deg is not None
        and decision.look_elevation_deg is not None
    ):
        prior_azimuth = (
            optic_state.actual_aim_azimuth_deg if optic_state is not None else None
        )
        prior_elevation = (
            optic_state.actual_aim_elevation_deg if optic_state is not None else None
        )
        actual_azimuth_deg, actual_elevation_deg = advance_sight_aim(
            prior_azimuth,
            prior_elevation,
            decision.look_azimuth_deg,
            decision.look_elevation_deg,
            dt_s=dt_s,
        )
        # Both desired values are non-`None` on this branch (checked
        # above), and `advance_sight_aim` is a pure pass-through -- so
        # `actual` cannot be `None` here either way.
        assert actual_azimuth_deg is not None
        assert actual_elevation_deg is not None
        if optic_state is not None:
            updated_state = replace(
                optic_state,
                actual_aim_azimuth_deg=actual_azimuth_deg,
                actual_aim_elevation_deg=actual_elevation_deg,
            )
        resolved_plan = ScanPlan.fixed_look_at(
            azimuth_deg=actual_azimuth_deg,
            elevation_deg=actual_elevation_deg,
        )
    elif optic_state is not None and (
        optic_state.actual_aim_azimuth_deg is not None
        or optic_state.actual_aim_elevation_deg is not None
    ):
        # No fixed look is commanded this poll -- actual aim goes back to
        # `None` too, mirroring `OpticState.look_azimuth_deg`'s own
        # None-while-not-glassing contract, rather than holding a stale
        # direction from the last glass phase.
        updated_state = replace(
            optic_state,
            actual_aim_azimuth_deg=None,
            actual_aim_elevation_deg=None,
        )
    # The directional player-bubble exemption, pointed at the sight's own
    # *actual* aim (never desired, same reasoning as the `ScanPlan` above).
    # `optic.regard_azimuth_half_deg is not None` is the general test for
    # "this optic can be pointed/slewed" rather than naming the two sight
    # optics -- only they set it (`optics.py`'s own docstring) -- so a
    # future optic with a field of regard picks this up automatically.
    # `None` whenever no actual aim is committed this poll (idle-wide
    # sighting, or any other optic), which is the whole of
    # `association.filter_player_bubble`'s own "guard the whole branch"
    # contract.
    sight_cone: SightCone | None = None
    if (
        optic.regard_azimuth_half_deg is not None
        and updated_state is not None
        and updated_state.actual_aim_azimuth_deg is not None
    ):
        sight_cone = SightCone(
            azimuth_deg=updated_state.actual_aim_azimuth_deg,
            half_angle_deg=optic.fov_half_angle_deg or 0.0,
            depth_m=(
                optic.range_cap_m
                if optic.range_cap_m is not None
                else PLAYER_BUBBLE_RADIUS_M
            ),
        )
    # The 1 s hand movement. `None` (the default) on an `OpticState` that
    # never set it, so this is a true no-op until the pilot's "Observ
    # on"/"Observ off" command sets it (`body.py`'s poll loop).
    suppressed_until_sim = (
        optic_state.hands_busy_until_sim if optic_state is not None else None
    )
    # `[[BL-B67]]` ("single unit, never a cluster") -- `sight_cone`'s
    # elevation sibling, assigned from the same actual-aim read, same guard
    # (`None` whenever `sight_cone` is also `None`).
    gaze_centre_elevation_deg: float | None = None
    if sight_cone is not None and updated_state is not None:
        gaze_centre_elevation_deg = updated_state.actual_aim_elevation_deg
    light_factor = (
        _optic_light_factor(optic, sun_elevation_deg)
        if sun_elevation_deg is not None
        else (1.0, 1.0, 1.0)
    )
    for source in sources:
        if isinstance(source, NakedEyePerceptionSource):
            source.scan_plan = resolved_plan
            source.optic = optic
            source.sight_cone = sight_cone
            source.gaze_centre_elevation_deg = gaze_centre_elevation_deg
            source.suppressed_until_sim = suppressed_until_sim
            source.light_factor = light_factor
            source.station = station
    return updated_state


def _rule_look_snapshot(
    sources: list[PerceptionSource], t_sim: float
) -> dict[str, str | float] | None:
    """Read the visual source's resolved body-relative look for this poll."""
    for source in sources:
        if not isinstance(source, NakedEyePerceptionSource):
            continue
        if (
            source.suppressed_until_sim is not None
            and t_sim < source.suppressed_until_sim
        ):
            return None
        gaze = gaze_at(t_sim, source.scan_plan)
        optic = {
            UNAIDED_OPTIC.name: "eye",
            BINOCULAR_OPTIC.name: "binoculars",
            SIGHT_WIDE_OPTIC.name: "9k113",
            SIGHT_NARROW_OPTIC.name: "9k113",
        }[source.optic.name]
        return {
            "azimuth_deg": gaze.center_azimuth_deg,
            "elevation_deg": gaze.center_elevation_deg,
            "optic": optic,
        }
    return None


def _warn_live_los_coverage_gap_once(
    sources: list[PerceptionSource], already_warned: bool
) -> bool:
    """Reads the naked-eye source's `LiveLosCoverage` counter and logs a
    one-time warning via the standing `logging.getLogger(__name__)`
    channel the first time `no_verdict` becomes nonzero -- called from
    `_run_crew_text_poll_loop`.

    **An edge trigger, not log-on-change, deliberately.** Log-on-change
    works for a value that can hold steady at a repeating value, so
    "changed since last call" is a real steady-state guard there.
    `no_verdict` is cumulative for the process lifetime, so under a
    continuously dead feed it is strictly greater than whatever was last
    logged on every single poll -- there is no steady state for a
    monotonically increasing counter to settle into, so a "log when it
    grew" guard would log every poll for the rest of the sortie, which is
    backwards from this function's whole purpose (one line, not a flood).
    So it logs once on the zero-to-nonzero transition, and never again
    regardless of how much further `no_verdict` grows. That one line
    carries all the actionable information ("a gap exists");
    `_log_live_los_coverage_summary` below is where the magnitude lives,
    because it is only known at the end of the run.

    On by default, with no `--flag` to gate it (unlike `--detection-
    trace`) -- this is the regression guard, not an opt-in diagnostic: a
    dead feed must be observable on an ordinary sortie with no debugging
    flags set at all. A true no-op for a `sources` list holding no
    naked-eye source (same guard `_apply_active_gaze` uses).

    Returns `True` once the warning has fired (unchanged from
    `already_warned=True` on every later call), so the caller's local
    carries the already-fired state forward to the next poll."""
    if already_warned:
        return True
    for source in sources:
        if isinstance(source, NakedEyePerceptionSource):
            coverage = source.live_los_coverage
            if coverage.no_verdict > 0:
                logger.warning(
                    "live LOS coverage gap: naked-eye gate-4 evaluations "
                    "started receiving no live verdict this sortie "
                    "(world-model's offline LOS primitive is no longer "
                    "used as a fallback -- affected candidates are "
                    "rejected, not approximated); see the end-of-run "
                    "summary for the final totals"
                )
                return True
            return False
    return False


def _log_live_los_coverage_summary(sources: list[PerceptionSource]) -> None:
    """Unconditional end-of-run totals for the naked-eye source's
    `LiveLosCoverage` counter -- logged exactly once, from each poll
    loop's own `finally:` block, regardless of whether
    `_warn_live_los_coverage_gap_once` ever fired (user's rule).

    **Logged even when `no_verdict` is zero.** A `0/N` line is the guard
    visibly passing; without one, a silent log is indistinguishable from
    a guard that never ran at all -- the same reasoning
    `detection_trace.py`'s `static_enum_failures` counter applies on the
    Hook side. The transition warning above tells the pilot *that* a gap
    started; this tells whoever reads the log afterward *how big* it ended
    up, which the transition warning cannot know at the moment it fires --
    this counter is a post-flight regression guard, and the magnitude is
    the number that guard exists to report.

    Must never raise: this runs during teardown that still has to close
    `trace_writer`/`belief_truth_writer`/`world_model_conn` after it, so
    a failure here is logged and swallowed rather than allowed to skip
    that teardown -- the same non-negotiable `finally:` has for every
    other resource it closes. A true no-op for a `sources` list holding
    no naked-eye source (same guard `_apply_active_gaze` and
    `_warn_live_los_coverage_gap_once` use)."""
    try:
        for source in sources:
            if isinstance(source, NakedEyePerceptionSource):
                coverage = source.live_los_coverage
                logger.info(
                    "live LOS coverage: %d/%d gate-4 evaluations had no "
                    "live verdict this sortie",
                    coverage.no_verdict,
                    coverage.evaluated,
                )
                return
    except Exception:
        logger.exception("live LOS coverage summary failed (ignoring)")


def _resolve_active_gaze(runner: ConsolePerceptionRunner) -> Gaze:
    """Where Petrovich is actually looking, and how wide, this poll -- the
    one resolved value both `--eyesight-view` and `--pov-view` must read
    (user: *"both should show what Petrovich is really looking at and with
    what optic. Scan plan is useless data unless he actually looks
    there."*).

    **Why not just read `runner.scan_plan` directly**: `runner.scan_plan`
    is the *commanded* plan `_active_gaze` resolves before `run_once` calls
    `_apply_active_gaze`, which may override it with a fixed look (a glass
    phase, or the 9K113 sight) -- that override lands on the naked-eye
    source's own private `scan_plan` copy (`_apply_active_gaze`'s
    `source.scan_plan = resolved_plan`), never back onto
    `runner.scan_plan`. Reading `runner.scan_plan` is therefore only ever
    correct while Petrovich is actually free-scanning; while on a fixed
    look it still shows the sector that was commanded *before* the look
    took over (e.g. `3_oclock` while the 9K113 holds `az=+6`).

    **Per-optic resolution, mirroring `_apply_active_gaze`'s own inputs
    rather than its output:**

    - `SIGHT_WIDE_OPTIC`/`SIGHT_NARROW_OPTIC`: the simulated `SightHead`'s
      own world-true direction, converted to heading-relative azimuth --
      never `runner.scan_plan`, even after `_apply_active_gaze` resolves
      it, because that resolution uses the sight head's *body*-relative
      direction (pitch/bank included, `head_body_direction`), which is not
      the display frame for this canvas.
    - A fixed look on any other optic (binoculars, or any future optic
      that gets one): `OpticState.actual_aim_azimuth_deg/elevation_deg`,
      which is the same resolved value `_apply_active_gaze` computed for
      the naked-eye source's `scan_plan.fixed_look`, read directly rather
      than through a field that does not carry it.
    - Otherwise (free-scanning, `actual_aim_*` both `None`): `runner.
      scan_plan` is correct as-is -- `gaze_at` indexes the live scan cycle,
      `_active_gaze` already resolved it for this poll, and no override
      applies.

    `gaze.label` is deliberately the optic's own name (`"sight_wide"`,
    `"binocular"`) while on a fixed look, not a stale scan-plan o'clock
    label -- a debug view's header must never claim a scanning direction
    that is not what is actually happening."""
    optic = runner.optic
    if optic in (SIGHT_WIDE_OPTIC, SIGHT_NARROW_OPTIC):
        assert runner.sight_head.world_az_true_deg is not None
        assert runner.sight_head.world_el_deg is not None
        assert optic.fov_half_angle_deg is not None
        assert runner.last_ownship_state is not None
        azimuth_deg = relative_bearing_deg(
            runner.sight_head.world_az_true_deg,
            runner.last_ownship_state.heading_true_deg,
        )
        return Gaze(
            center_azimuth_deg=azimuth_deg,
            half_width_deg=optic.fov_half_angle_deg,
            label=optic.name,
            center_elevation_deg=runner.sight_head.world_el_deg,
        )
    actual_azimuth_deg = runner.optic_state.actual_aim_azimuth_deg
    actual_elevation_deg = runner.optic_state.actual_aim_elevation_deg
    if actual_azimuth_deg is not None and actual_elevation_deg is not None:
        assert optic.fov_half_angle_deg is not None
        return Gaze(
            center_azimuth_deg=actual_azimuth_deg,
            half_width_deg=optic.fov_half_angle_deg,
            label=optic.name,
            center_elevation_deg=actual_elevation_deg,
        )
    assert runner.last_t_sim is not None
    return gaze_at(runner.last_t_sim, runner.scan_plan)


def _render_eyesight_frame(
    runner: ConsolePerceptionRunner,
    trace_records: list[DetectionTrace],
    radius_m: float,
    max_lines: int | None = None,
) -> str | None:
    """One `--eyesight-view` frame for the poll that just ran -- `None`
    before the first successful poll (`runner.last_ownship_state`/
    `last_t_sim` still unset).

    `trace_records` must be a snapshot taken *before* `--detection-trace`'s
    own `DetectionTraceWriter.write_poll` clears the shared
    `DetectionTraceCollector` this poll fed into `NakedEyePerceptionSource`
    -- the poll loop calls this ahead of that write, never after, so a
    frame always reflects this poll's own ground truth, not an empty
    collector. Only the naked-eye channel is traced at all (`--detection-
    trace`'s own module docstring), so the ground-truth half of a frame is
    naked-eye-only by the same limit; believed markers come from the full
    `ContactStore`, not the trace, so a scope/hybrid contact still appears
    there.

    `max_lines` defaults to `None`, meaning "read the real terminal"
    (`_eyesight_max_lines()`) -- the poll loop passes an explicit, halved
    budget instead when `--pov-view` is also on, so the two frames share
    one terminal's worth of lines rather than each assuming it owns the
    whole thing.

    **Gaze comes from `_resolve_active_gaze`, not `gaze_at(runner.
    scan_plan)` directly** -- see that function's own docstring for why
    reading `runner.scan_plan` alone is wrong whenever a fixed look
    (glassing, or the 9K113 sight) is in force."""
    if runner.last_ownship_state is None or runner.last_t_sim is None:
        return None
    ownship = runner.last_ownship_state
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    gaze = _resolve_active_gaze(runner)
    rear_cutoff_deg = mask_for(runner.station).widest_rear_cutoff_deg
    return render_eyesight_frame(
        gaze=gaze,
        optic_name=runner.optic.name,
        rear_cutoff_deg=rear_cutoff_deg,
        ground_truth=ground_truth_markers_from_trace(
            trace_records, heading_true_deg=ownship.heading_true_deg
        ),
        believed=believed_markers_from_contacts(
            runner.store.contacts,
            observer,
            ownship.heading_true_deg,
            areas=runner.store.areas,
        ),
        radius_m=radius_m,
        max_lines=max_lines if max_lines is not None else _eyesight_max_lines(),
    )


def _render_pov_frame(
    runner: ConsolePerceptionRunner,
    trace_records: list[DetectionTrace],
    max_lines: int | None = None,
) -> str | None:
    """One `--pov-view` frame for the poll that just ran -- mirrors
    `_render_eyesight_frame`'s own `None` guard and `max_lines` posture.

    **Boresight comes from `_resolve_active_gaze`**, the same resolved
    value `_render_eyesight_frame` reads; see that function's own
    docstring for the full per-optic account, including why a fixed look
    on a non-sight optic reads `OpticState.actual_aim_*`, not
    `runner.scan_plan`, which `_apply_active_gaze` never updates."""
    if runner.last_ownship_state is None or runner.last_t_sim is None:
        return None
    ownship = runner.last_ownship_state
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    optic = runner.optic
    gaze = _resolve_active_gaze(runner)
    boresight_azimuth_deg = gaze.center_azimuth_deg
    boresight_elevation_deg = gaze.center_elevation_deg
    half_angle_deg = gaze.half_width_deg
    return render_pov_frame(
        optic_name=optic.name,
        boresight_azimuth_deg=boresight_azimuth_deg,
        boresight_elevation_deg=boresight_elevation_deg,
        half_angle_deg=half_angle_deg,
        ground_truth=pov_ground_truth_markers_from_trace(
            trace_records, heading_true_deg=ownship.heading_true_deg
        ),
        believed=pov_believed_markers_from_contacts(
            runner.store.contacts,
            observer,
            ownship.heading_true_deg,
            areas=runner.store.areas,
        ),
        max_lines=max_lines if max_lines is not None else POV_DEFAULT_MAX_LINES,
    )


def _speech_log_sink(
    writer: BeliefTruthLogWriter, runner: ConsolePerceptionRunner
) -> Callable[
    [
        str,
        bool,
        dict[str, object] | None,
        str | None,
        float | None,
        float | None,
        float | None,
    ],
    None,
]:
    """Build `CrewConsole.speech_log_sink` -- every spoken line becomes a
    `kind: "speech"` row in the belief-truth log, carrying the gaze and
    optic **as they are at the moment of speech**.

    That timing is the point. The defect this catches is a callout naming
    10 o'clock while a commanded `scan right` is in force, and the only
    way to see it in a log is to record where he was looking when the
    words came out, not where he was looking when the poll started.

    Reads `runner` live rather than capturing values, for the same reason:
    `scan_plan`/`optic` are reassigned every poll, and a closure over the
    runner sees the current ones. Failures are swallowed by the caller --
    a debug log must never be why Petrovich stops talking.

    `gaze_label`/`gaze_center_deg` come from `_resolve_active_gaze`, not
    `gaze_at(now_sim, runner.scan_plan)` directly (user: "I need to know
    where he is looking" -- applies to this log the same way it applies to
    `--eyesight-view`/`--pov-view`; see that function's own docstring for
    why `runner.scan_plan` alone is wrong whenever a fixed look is in
    force).

    `attack_run_fields` is `_print`'s third argument, threaded straight
    through to `write_speech`'s own four attack-run keyword arguments --
    `None` for every line but `drain_attack_run`'s own, which is the only
    caller that ever supplies it.

    Also carries `runner.last_ownship_state`'s pitch/bank/heading/altitude
    through to `write_speech`'s own ownship fields (see `write_speech`'s
    own docstring). `None` for all four when no poll has completed yet
    (`last_ownship_state` still unset), the same "nothing to report yet"
    case `_render_eyesight_frame` guards against -- never a fabricated
    `0.0`, which would read as "level, unbanked" rather than "unknown".

    `correlation_id`/`push_sent_wall`/`push_acked_wall`/`push_duration_s`
    are `_print`'s own four latest arguments, carried straight through to
    `write_speech`'s identically-named fields -- this function only relays
    them, the measurement happens in `_print` itself."""

    def sink(
        line: str,
        urgent: bool,
        attack_run_fields: dict[str, object] | None,
        correlation_id: str | None,
        push_sent_wall: float | None,
        push_acked_wall: float | None,
        push_duration_s: float | None,
    ) -> None:
        now_sim = runner.last_t_sim
        if now_sim is None:
            return
        gaze = _resolve_active_gaze(runner)
        ownship = runner.last_ownship_state
        extra = attack_run_fields or {}
        target_contact_id = extra.get("attack_run_target_contact_id")
        tier = extra.get("attack_run_tier")
        azimuth_deg = extra.get("attack_run_azimuth_deg")
        elevation_deg = extra.get("attack_run_elevation_deg")
        writer.write_speech(
            t_sim=now_sim,
            text=line,
            urgent=urgent,
            gaze_label=gaze.label,
            gaze_center_deg=gaze.center_azimuth_deg,
            optic_name=runner.optic.name,
            ownship_pitch_deg=ownship.pitch_deg if ownship is not None else None,
            ownship_bank_deg=ownship.bank_deg if ownship is not None else None,
            ownship_heading_true_deg=(
                ownship.heading_true_deg if ownship is not None else None
            ),
            ownship_alt_m=ownship.alt_m if ownship is not None else None,
            attack_run_target_contact_id=(
                target_contact_id if isinstance(target_contact_id, str) else None
            ),
            attack_run_tier=tier if isinstance(tier, int) else None,
            attack_run_azimuth_deg=(
                azimuth_deg if isinstance(azimuth_deg, float) else None
            ),
            attack_run_elevation_deg=(
                elevation_deg if isinstance(elevation_deg, float) else None
            ),
            correlation_id=correlation_id,
            push_sent_wall=push_sent_wall,
            push_acked_wall=push_acked_wall,
            push_duration_s=push_duration_s,
        )

    return sink


def _eyesight_max_lines() -> int:
    """Lines one eyesight frame may occupy, read from the real terminal so
    the canvas is never scrolled off the top by a long beyond-radius list
    (raising the radius instead would trade away resolution to shrink the
    list).

    Falls back to `eyesight_view.DEFAULT_MAX_LINES` when there is no tty,
    which is the redirected-output and test case."""
    try:
        return max(shutil.get_terminal_size().lines - 1, 12)
    except OSError:  # pragma: no cover - no tty, platform-dependent
        return EYESIGHT_DEFAULT_MAX_LINES


def _print_frames(frames: Sequence[str]) -> None:
    """Clears the terminal and prints one or more debug-view frames,
    separated by a blank line -- the one place `--eyesight-view`/
    `--pov-view` touch the terminal, kept separate from
    `_render_eyesight_frame`/`_render_pov_frame`'s pure string-building so
    the geometry stays testable and this side effect needs no test of its
    own, the same live-process-entrypoint posture `main()` itself has.
    Takes any number of frames, so both views share one clear-and-print
    cycle when both are on."""
    sys.stdout.write("\x1b[2J\x1b[H")
    sys.stdout.write("\n\n".join(frames))
    sys.stdout.write("\n")
    sys.stdout.flush()


def _build_sources(
    aircraft_client: AircraftLayerClient,
    theatre: str,
    world_model_conn: sqlite3.Connection,
    emit_mode: Literal["on_change", "every_poll"],
    trace_sink: DetectionTraceCollector | None = None,
    forest_occlusion: bool = False,
    own_weapon_object_names: frozenset[str] = frozenset(),
) -> list[PerceptionSource]:
    """Construct both concrete tiers at a given `emit_mode` --
    `main()`'s crew-text poll loop always builds at `"every_poll"`
    (`"on_change"` remains a tested capability of this function, not
    currently used by any production caller).

    `trace_sink` (`--detection-trace`) is additive, defaults to `None`,
    and is only ever wired into `NakedEyePerceptionSource` -- the
    scope/hybrid channel has no geometric gate chain to trace.

    `forest_occlusion` (`--forest-occlusion`) defaults to `False` -- a
    true no-op, same additive posture as `trace_sink` above. When `True`,
    constructs one `ForestOcclusion` against `world_model_conn`/`theatre`
    and wires it into `NakedEyePerceptionSource` only, for the same reason
    `trace_sink` is naked-eye-only: the scope/hybrid channel has no
    geometric gate chain for a forest gate to join.

    `own_weapon_object_names` (`[[BL-B67]]`) defaults to `frozenset()` (a
    true no-op) and is wired into `NakedEyePerceptionSource` only, same
    reasoning -- own missiles are a naked-eye-channel world-object, never
    something the scope/hybrid channel's own detection feed reports."""
    forest = (
        ForestOcclusion(conn=world_model_conn, theatre=theatre)
        if forest_occlusion
        else None
    )
    return [
        HybridPerceptionSource(
            aircraft_client=aircraft_client, theatre=theatre, emit_mode=emit_mode
        ),
        NakedEyePerceptionSource(
            aircraft_client=aircraft_client,
            theatre=theatre,
            world_model_conn=world_model_conn,
            emit_mode=emit_mode,
            trace_sink=trace_sink,
            forest=forest,
            own_weapon_object_names=own_weapon_object_names,
        ),
    ]


#: How many attitude samples the steadiness gate looks back over. Three at
#: the default one-second poll interval is a few seconds of history: long
#: enough to catch a manoeuvre in progress, short enough that a bank a
#: minute ago cannot still forbid a look.
ATTITUDE_HISTORY_LEN = 3

#: How many `ownship_history` samples the PTT-release mark lookup keeps.
#: Sized from `_DEFAULT_POLL_INTERVAL_S` below (1.0 s): 10 samples is 10 s
#: of history at the default poll rate, comfortably covering a few seconds
#: of poll-rate samples plus a real recognition-plus-match round trip
#: (whisper's `small.en` plus the rule-match pass) before the oldest
#: sample would ever be evicted.
OWNSHIP_HISTORY_DEPTH: int = tuning.whole(
    "body.OWNSHIP_HISTORY_DEPTH", 10, lo=3, hi=60, status="agreed-guess"
)

_DEFAULT_POLL_INTERVAL_S = 1.0


def ownship_at_or_before(
    history: deque[tuple[float, float, float]], t_wall: float
) -> tuple[float, float] | None:
    """The newest `(x, z)` in `history` (a
    `ConsolePerceptionRunner.ownship_history` ring, `(t_wall, x, z)`
    triples oldest first) sampled at or before `t_wall`, or the *oldest*
    sample if every sample is newer than it (a transcript whose
    PTT-release timestamp predates this process's own history, e.g. right
    after a mission restart cleared it) -- never fails outright for a
    short history, matching the forgiving posture other decay/staleness
    logic in this codebase takes. `None` only when `history` is empty (no
    ownship sample has ever been taken)."""
    if not history:
        return None
    best: tuple[float, float] | None = None
    for sample_t_wall, x, z in history:
        if sample_t_wall <= t_wall:
            best = (x, z)
        else:
            break
    if best is not None:
        return best
    # Every sample is newer than `t_wall` -- fall back to the oldest.
    _, x, z = history[0]
    return (x, z)


def _wait_for_next_tick(
    stop_event: threading.Event,
    deadline: float,
    poll_interval_s: float,
    wake: threading.Event | None = None,
) -> float:
    """Sleep until `deadline`, then return the next poll's deadline.

    **Sleeping the full interval *after* the work would make the realised
    period `work + interval`, never `interval`.** With work measured at a
    median ~330 ms at sortie scale, a 1.0 s setting realised 1.33 s that
    way (`body-layer/research/2026-10-05-performance-review.md`, "The
    headline correction"). Sleeping to a deadline makes the configured
    number mean what it says.

    **Overrun policy: drop the missed ticks, do not queue them.** When the
    work takes longer than `poll_interval_s` the remaining wait clamps to
    zero and the *next* deadline is re-based on the clock now, so a slow
    poll costs exactly the ticks it overran and nothing afterwards. The
    alternative -- advancing the deadline by one interval regardless --
    accumulates debt, and the loop would then run back-to-back with no
    sleep at all for as long as it takes to repay it, which is the worst
    possible behaviour on a thread that is already behind. There is nothing
    to catch up on in any case: each poll reads the *latest* telemetry, so
    a skipped tick has no backlog, only a gap.

    **The cost that statement does not cover: sustained overrun means zero
    voluntary yield.** "Exactly the ticks it overran and nothing afterwards"
    is about tick debt. While the work keeps exceeding `poll_interval_s`,
    `stop_event.wait` is never called at all and this thread runs
    back-to-back, pinning a core on a Mac that also hosts Ollama and the
    brain layer. Deliberately left as a bare clamp rather than floored at
    ~50 ms: each iteration does real interval-scale work (this is not a
    busy-spin), shutdown stays prompt because `stop_event.is_set()` is
    checked at the top of every iteration, and a floor would silently
    extend every realised period in the one regime where the loop is
    already behind -- a smaller version of the `work + interval` problem.
    If core pressure is ever observed in flight, the fix is a longer
    `--poll-interval-s`, which is the knob that already means this.

    **`wake` ends the wait early** (`[[AA-B10]]`): a pushed voice command
    sets it, the poll runs at once, and the next deadline is re-based on
    now -- the same rule as an overrun. The pilot hears the readback up to
    one interval sooner; polls are irregular only while commands arrive.
    Whoever sets `stop_event` must also set `wake`, since this then waits on
    `wake` alone."""
    remaining = deadline - time.monotonic()
    if remaining > 0.0:
        if wake is None:
            stop_event.wait(remaining)
            return deadline + poll_interval_s
        if not wake.wait(remaining):
            return deadline + poll_interval_s
        # Cleared here, not only by the drain: a poll that fails before
        # draining must not leave the loop running back-to-back.
        wake.clear()
    return time.monotonic() + poll_interval_s


#: The LOS query cone body-layer pushes for an ordinary naked-eye scan:
#: three o'clock hours (the one being scanned plus one either side), wide
#: enough that a poll straddling a dwell change still covers the gaze, so
#: command lag never has to be reasoned about (geometry instead of
#: timing). The Lua side's own `FOV_DEFAULT_DEG` (45) is only the fallback
#: for "no directive has arrived yet" -- this is what gets sent once
#: body-layer starts pushing.
LOOK_DIRECTION_FOV_HALF_DEG = 90


def _hour_for_gaze(gaze: Gaze) -> int:
    """The o'clock hour (`0`..`11`) nearest `gaze.center_azimuth_deg`
    (body-relative, `perception.gaze`'s own convention: `12` o'clock = 0
    degrees, positive clockwise, one hour = 30 degrees) -- the inverse of
    `perception.gaze._gaze_for_clock_hour`'s own formula. Used only to pick
    which wedge to ask the LOS Hook script to query; it is not itself a
    detectability decision."""
    return round(gaze.center_azimuth_deg / 30.0) % 12


def _is_connection_loss(exc: BaseException) -> bool:
    """Whether `exc` is the aircraft layer being unreachable, as opposed to
    a defect in our own poll cycle.

    `AircraftLayerError` covers both -- `aircraft_client` raises it for a
    dead socket *and* for a reply that is not valid JSON -- so the cause
    chain is what separates them. A `URLError`/`OSError` underneath means
    the collector is not answering (DCS not running, the Windows box
    asleep, the cable out); anything else is ours and still deserves a
    traceback.
    """
    if not isinstance(exc, AircraftLayerError):
        return False
    return isinstance(exc.__cause__, (urllib.error.URLError, OSError))


def _mission_memory_step(
    memory: MissionMemory,
    runner: ConsolePerceptionRunner,
    now_sim: float,
    theatre: str,
    phase: MissionPhaseInfo | None,
    fired_on_tracker: FiredOnTracker,
    lost_contact_tracker: LostContactTracker,
) -> None:
    """The mission-memory writer, called once per poll from the
    crew-session poll loop, **after** `runner.run_once()` (belief is
    settled; `ContactStore.tick()` has already materialised this poll's
    events) and **before** `crew_console.drain_events` --
    `mission_memory.admission`'s module docstring states the same
    ordering, and this is the one call site responsible for keeping it.

    `fired_on_tracker`/`lost_contact_tracker` are owned by the calling
    poll loop and live for its whole run -- `FiredOnTracker`/
    `LostContactTracker`'s own docstrings on why neither is state on
    `MissionMemory` itself.

    **Never propagates.** A memory write must never kill the poll loop.
    `admission.step` itself only ever raises from a genuine programming
    error (a malformed `strikes`, a TOML/tuning misread would already have
    failed at import) -- this guard exists for exactly the cases nobody
    predicted, the same posture `run_once`'s own callers take around
    perception/belief failures elsewhere in these loops."""
    try:
        admission.step(
            memory,
            runner.store,
            now_sim,
            theatre=theatre,
            phase=phase,
            enrichment=runner.enrichment,
            fired_on_tracker=fired_on_tracker,
            lost_contact_tracker=lost_contact_tracker,
        )
    except Exception:
        logger.exception("mission-memory step failed; continuing")


def _reset_mission_state(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    mission_memory: MissionMemory,
    fired_on_tracker: FiredOnTracker | None = None,
    lost_contact_tracker: LostContactTracker | None = None,
    speech_worker: SpeechWorker | None = None,
    own_weapon_tracker: OwnWeaponTracker | None = None,
) -> None:
    """Give every piece of belief/mission-memory state a clean slate on a
    genuine DCS mission (re)start. Theatre/world-model are **not** touched
    here -- `runner.theatre`/`runner.world_model_conn` are in
    `ConsolePerceptionRunner.reset_for_new_mission`'s preserved-field list,
    so this call is a true no-op for them; `_maybe_switch_theatre`
    re-resolves the theatre separately.

    **Shared-reference ordering is the one real hazard here, not a defect
    in the pattern.** `runner.store`/`crew_console.store` are the same
    `ContactStore` object (and `tasks` likewise) -- deliberately, per
    `belief.crew_console.CrewConsole.store`'s own field docstring. Resetting
    that object happens exactly once, *before* `runner.reset_for_new_mission`/
    `crew_console.reset_for_new_mission` are called -- those two calls pass
    the (now-cleared) same objects straight through, they do not clear them
    a second time. Get this order backwards and `runner.reset_for_new_
    mission`'s own re-run `__init__` would hand back the *same*, still-
    stale `store`/`tasks` objects -- reassigning the field, not clearing
    its contents.

    `crew_console` is `Optional` so a caller with no production command
    surface to reset can pass `None` for a true no-op -- same "optional
    collaborator, None is a no-op" shape as every other optional field in
    this codebase. `main()`'s own poll loop always has a real
    `CrewConsole` and never takes this branch.

    `fired_on_tracker`/`lost_contact_tracker` default to `None` so a test
    calling this with the three-argument shape is unaffected (same
    reasoning `_check_for_new_mission`'s own `world_model_dir`/
    `trace_sink`/`forest_occlusion` defaults give, see that function's
    docstring) -- `body.py`'s own poll loop always builds one of each.
    Leaving `FiredOnTracker` out silently stalls `fired_on` mission-memory
    writes after a restart (its own `reset_for_new_mission` docstring);
    `LostContactTracker` needs the same reset. `speech_worker` is the same
    "optional collaborator, `None` is a no-op" shape --
    `CrewConsole.reset_for_new_mission` preserves `speech_worker` as the
    same object across a restart (it is not rebuilt), so this call site,
    not that one, is where a stuck `held=True` cached PTT sample from the
    mission that just ended gets cleared. `own_weapon_tracker`
    (`[[BL-B67]]`) is the same shape again --
    `perception.own_weapons.OwnWeaponTracker` is a standalone object, not
    a field on `runner`, same construction pattern as
    `fired_on_tracker`/`lost_contact_tracker`."""
    runner.store.reset_for_new_mission()  # shared with crew_console.store
    runner.tasks.reset_for_new_mission()  # shared with crew_console.tasks
    for source in runner.sources:
        source.reset_for_new_mission()
    runner.reset_for_new_mission()
    if crew_console is not None:
        crew_console.reset_for_new_mission()
    mission_memory.reset_for_new_mission()
    if fired_on_tracker is not None:
        fired_on_tracker.reset_for_new_mission()
    if lost_contact_tracker is not None:
        lost_contact_tracker.reset_for_new_mission()
    if speech_worker is not None:
        speech_worker.reset_for_new_mission()
    if own_weapon_tracker is not None:
        own_weapon_tracker.reset_for_new_mission()


def _enter_refusal_mode(
    runner: ConsolePerceptionRunner, crew_console: CrewConsole | None
) -> None:
    """User's rule: *"wrong terrain model is as useless as not terrain
    model ... On failure to load world model, log error. Have Petrovich
    respond to every player command with 'system error, world model not
    loaded'. On error loud refusal is better."*

    Drops whatever store was running -- a store for the wrong theatre is
    not retained -- and stops perception entirely rather than leaving
    `NakedEyePerceptionSource` running with no terrain line-of-sight gate
    at all (rewiring the eyesight source to tolerate a missing store is not
    worth the cost against a loud refusal). `runner.enrichment` is also
    cleared: it would otherwise keep holding a `WorldEnrichmentCache` built
    over the connection just closed, and the next successful switch must
    rebuild it against the *new* connection, not silently keep serving
    stale enrichment computed from a closed one.

    `crew_console` is `Optional`, same shape as `_reset_mission_state`'s
    own -- `None` is a true no-op for a caller with no production command
    surface to refuse on. `main()`'s own poll loop always has a real
    `CrewConsole` and never takes this branch."""
    if runner.world_model_conn is not None:
        runner.world_model_conn.close()
    runner.world_model_conn = None
    runner.world_model_store = None
    runner.enrichment = None
    # Same staleness `runner.enrichment` above is cleared for: both hold a
    # `conn` to the connection just closed.
    runner.area_forest_occlusion = None
    runner.sources = []
    runner.rule_unit_sight = None
    if crew_console is not None:
        crew_console.refused = True


def _maybe_start_altimeter_qnh_sync(
    runner: ConsolePerceptionRunner,
    event_qnh: object,
    event_atmosphere_type: object,
) -> None:
    """Called alongside `_maybe_switch_theatre` at both of
    `_check_for_new_mission`'s adoption sites (the first-event-adopted case
    and a genuine reset): QNH is the same kind of mission fact, learned at
    the same two moments, and (unlike `EffectorTrigger.MISSION_START`)
    needs no trusted ownship sample to act on, so there is no reason to
    wait for one.

    A valid numeric `qnh` arms a fresh closed-loop run
    (`start_altimeter_qnh_sync`), replacing whatever run this runner
    already held -- `runner.altimeter_qnh_sync` is **not** in
    `ConsolePerceptionRunner.reset_for_new_mission`'s preserved-field
    list, so a genuine reset has already cleared it back to `None` by the
    time this runs; the first-event-adopted call site has no prior reset
    at all, so this is simply the first assignment. Missing or
    non-numeric `qnh` clears it to `None` instead -- there is nothing to
    sync this mission, and advancing a stale run against a new mission's
    belief state would be wrong.

    `event_atmosphere_type` plays no part in the loop itself -- logged
    alongside the resolved target purely for the record (dynamic weather
    is not special-cased: the static `qnh` is used either way; this log
    line is what a dynamic-weather flight's wrong-reading report would cite
    as evidence)."""
    if isinstance(event_qnh, bool) or not isinstance(event_qnh, (int, float)):
        runner.altimeter_qnh_sync = None
        return
    runner.altimeter_qnh_sync = start_altimeter_qnh_sync(
        float(event_qnh), now_wall=time.monotonic()
    )
    logger.info(
        "mission-start altimeter QNH sync armed: qnh=%r atmosphere_type=%r "
        "target_mmhg=%r",
        event_qnh,
        event_atmosphere_type,
        runner.altimeter_qnh_sync.target_mmhg,
    )


def _dispatch_briefing_events(
    client: MissionInterpreterClient,
    crew_console: CrewConsole | None,
    events: Any,
) -> None:
    """Forwards one `belief.briefing.BriefingEvents`' commands to
    `client` (the action-with-explicit-params side -- `belief.briefing`
    decided *when*, this is pure mechanical dispatch) and sets whichever
    `CrewConsole` pending-line flag it asks for. Shared by both of
    `advance_briefing_state`'s call sites (`_maybe_start_mission_
    briefing`'s reset-transition call and `_advance_mission_briefing`'s
    per-poll call) so neither duplicates this plumbing."""
    if events.start_route_key is not None:
        client.ensure_route(events.start_route_key)
    if events.request_full_key is not None:
        client.request_full(events.request_full_key)
    if events.airborne_key is not None:
        client.mark_airborne(events.airborne_key, events.areas_since)
    if events.fetch_areas_key is not None:
        client.fetch_areas(events.fetch_areas_key, events.areas_since)
    if events.cancel_key is not None:
        client.cancel(events.cancel_key)
    if crew_console is not None:
        if events.say_ready:
            crew_console.briefing_ready_pending = True
        if events.say_unable:
            crew_console.briefing_unable_pending = True


def briefing_link_text(base_url: str) -> str:
    """BL-B182: the DCS on-screen text shown with "Briefing ready." --
    the mission-interpreter service serves the brief page at its root."""
    return f"Open briefing at {base_url}/"


def _drain_briefing_ready(
    crew_console: CrewConsole,
    aircraft_client: AircraftLayerClient,
    mission_reading_client: MissionInterpreterClient | None,
    now_sim: float,
    *,
    intercom_open: bool,
) -> None:
    """Speaks "Briefing ready." when its gates pass and, that same poll,
    shows `briefing_link_text` as DCS on-screen text. The text is
    display-equivalent output: a failed post is logged and dropped, never
    retried and never stops the poll loop."""
    spoken = crew_console.drain_briefing_ready(now_sim, intercom_open=intercom_open)
    if not spoken or mission_reading_client is None:
        return
    try:
        aircraft_client.post_screen_message(
            briefing_link_text(mission_reading_client.base_url)
        )
    except AircraftLayerError as exc:
        logger.warning("briefing link text not shown: %s", exc)


def _show_startup_message(aircraft_client: AircraftLayerClient, text: str) -> None:
    try:
        aircraft_client.post_screen_message(text)
    except AircraftLayerError as exc:
        logger.warning("startup message %r not shown: %s", text, exc)


def _maybe_start_mission_briefing(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    previous_briefing_state: BriefingState,
    event: dict[str, Any],
    mission_reading_client: MissionInterpreterClient | None,
    *,
    adopted: bool,
) -> None:
    """The "reset" half of `belief.briefing.advance_briefing_state`, called
    from both of `_check_for_new_mission`'s own adoption sites with
    `reset=True`. The "quiet poll" half (the give-up timer) runs
    separately, every poll regardless of whether a reset fired this poll --
    see `_advance_mission_briefing` below, called from
    `_run_crew_text_poll_loop`'s own poll block.

    `previous_briefing_state` is the caller's own pre-reset capture (the
    genuine-reset call site) or simply `runner.briefing_state` as it
    already stands (the first-event-adopted call site, where nothing has
    reset it) -- see `_check_for_new_mission`'s own `pre_reset_briefing_
    state` comment for why the distinction matters.

    `adopted` is the *other* half of that same distinction, forwarded
    straight to `advance_briefing_state` -- `True` only from the
    first-event-adopted call site, so `belief.briefing._apply_route_
    result`'s cold branch can suppress `request_full_key` for this key (an
    adopted mid-mission event never starts a model run).

    A no-op when `mission_reading_client is None` (`--mission-
    interpreter-url` omitted) -- `runner.briefing_state`/`mission_
    reading` are left exactly as whatever already set them (`_reset_
    mission_state`'s `__init__` re-run, or the process-start default).

    The waypoint list is cleared first, with or without an MI client:
    before the route fetch this call starts, so the `.miz` route that
    fetch returns is what loads next."""
    _clear_waypoints_for_mission_start(runner)
    if mission_reading_client is None:
        return
    event_key_raw = event.get("mission_key")
    event_key = event_key_raw if isinstance(event_key_raw, str) else None
    event_theatre_raw = event.get("theatre")
    event_theatre = event_theatre_raw if isinstance(event_theatre_raw, str) else None
    on_ground = crew_console.on_ground if crew_console is not None else False
    # One line per mission start, whichever way it goes: both the key-less
    # failure and a successful hand-off would otherwise be silent (an old
    # collector that sends no key would go unnoticed).
    if event_key is not None:
        logger.info(
            "mission briefing: key %s (theatre %r, adopted=%s) -- asking MI service",
            event_key,
            event_theatre,
            adopted,
        )
    elif "mission_key" not in event:
        logger.warning(
            "mission briefing: mission-start event has no 'mission_key' field -- "
            "collector or mission-start Hook predates BL-15 Stage 2; update both "
            "(Hook: copy to Saved Games\\DCS\\Scripts\\Hooks, restart DCS)"
        )
    else:
        logger.warning(
            "mission briefing: no mission key (mission_file_error=%r, mission_path=%r)",
            event.get("mission_file_error"),
            event.get("mission_path"),
        )
    new_state, new_reading, events = advance_briefing_state(
        previous_briefing_state,
        None,
        reset=True,
        adopted=adopted,
        event_key=event_key,
        event_theatre=event_theatre,
        on_ground=on_ground,
        route_result=None,
        status_result=None,
        lifted_off=False,
        now_wall=time.monotonic(),
    )
    runner.briefing_state = new_state
    runner.mission_reading = new_reading
    _dispatch_briefing_events(mission_reading_client, crew_console, events)


def _advance_mission_briefing(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    mission_reading_client: MissionInterpreterClient | None,
    lifted_off: bool,
) -> None:
    """The per-poll, non-reset half of `belief.briefing.
    advance_briefing_state` (the give-up timer) -- called unconditionally,
    every poll, from `_run_crew_text_poll_loop`'s own poll block, after
    this poll's own lift-off edge is known. A no-op when
    `mission_reading_client is None`.

    Also rebuilds `runner.mission_phase_tracker` whenever the loaded
    reading's route/phases actually changed -- the sole source of a
    `belief.mission_phase.MissionPhaseTracker`. Rebuilt wholesale (cheap:
    at most a few dozen points/phases), only on a genuine change;
    `MissionPhaseTracker.rebuilt` keeps progress when the route is the same
    (phases arriving after the route-only reading)."""
    if mission_reading_client is None:
        return
    results = mission_reading_client.drain_results()
    on_ground = crew_console.on_ground if crew_console is not None else False
    new_state, new_reading, events = advance_briefing_state(
        runner.briefing_state,
        runner.mission_reading,
        reset=False,
        event_key=None,
        event_theatre=None,
        on_ground=on_ground,
        route_result=results.route,
        status_result=results.status,
        lifted_off=lifted_off,
        now_wall=time.monotonic(),
        areas_result=results.areas,
    )
    bingo = results.bingo
    key, run_token = new_state.key, new_state.run_token
    if key is not None and run_token is not None:
        if bingo is not None and (bingo.key, bingo.run_token) == (key, run_token):
            new_state = replace(new_state, bingo_fuel_kg=bingo.fuel_kg)
        mission_reading_client.fetch_bingo(key, run_token, time.monotonic())
    runner.briefing_state = new_state
    runner.mission_reading = new_reading
    _dispatch_briefing_events(mission_reading_client, crew_console, events)
    _load_route_waypoints(runner, new_reading)
    _rebuild_mission_phase_tracker(runner, new_reading)


def _rebuild_mission_phase_tracker(
    runner: ConsolePerceptionRunner, new_reading: MissionReading | None
) -> None:
    if new_reading is not None and (
        runner.mission_phase_tracker is None
        or runner.mission_phase_tracker.data.route != new_reading.route
        or runner.mission_phase_tracker.data.phases != new_reading.phases
    ):
        data = MissionUnderstandingData(
            phases=new_reading.phases,
            route=new_reading.route,
            theatre=TaggedTheatre(
                value=new_reading.theatre, epistemic_status="FACT", basis=()
            ),
        )
        runner.mission_phase_tracker = (
            MissionPhaseTracker(data=data)
            if runner.mission_phase_tracker is None
            else runner.mission_phase_tracker.rebuilt(data)
        )


def _mission_phase_name(runner: ConsolePerceptionRunner) -> str | None:
    """`param.mission_phase()`'s value: the tracker's phase, lower-case
    (`"departure"`/`"return"`), or `None` before one is reached or without
    a full reading (an air start or adopted mission has no phases)."""
    tracker = runner.mission_phase_tracker
    phase = tracker.current_phase() if tracker is not None else None
    return None if phase is None else phase.name.lower()


def _fire_route_progress_triggers(runner: ConsolePerceptionRunner) -> None:
    """`mission-phase-change` / `waypoint-reached`: once per arriving or
    changed value, never on a reset to `None`."""
    assert runner.last_t_sim is not None
    phase = _mission_phase_name(runner)
    if value_arrived_edge(runner.trigger_seen_mission_phase, phase):
        runner.effector_state = fire_effector_trigger(
            runner.effector_state,
            EffectorTrigger.MISSION_PHASE_CHANGE,
        )
    runner.trigger_seen_mission_phase = phase
    reached = runner.held_waypoint_tracker.reached()
    if value_arrived_edge(runner.trigger_seen_waypoint_reached, reached):
        runner.effector_state = fire_effector_trigger(
            runner.effector_state,
            EffectorTrigger.WAYPOINT_REACHED,
        )
    runner.trigger_seen_waypoint_reached = reached


def _maybe_switch_theatre(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    event_theatre: object,
    world_model_dir: Path | None,
    trace_sink: DetectionTraceCollector | None,
    forest_occlusion: bool,
    own_weapon_object_names: frozenset[str] = frozenset(),
) -> None:
    """Re-resolve `runner.theatre`/`runner.world_model_conn`/
    `runner.sources` against the live mission's own theatre, called by
    `_check_for_new_mission` immediately after `_reset_mission_state`, only
    when a mission (re)start was just detected (never on an unchanged
    sequence -- `_check_for_new_mission`'s own gating).

    **`event_theatre is None`** (the Hook could not read `env.mission.
    theatre`) is not evidence the live theatre is wrong -- keep the current
    store, log once, do nothing else (a `None` theatre means "unknown," not
    "mismatch").

    **Same theatre as `runner.theatre`**: no-op, no log line -- this is the
    overwhelmingly common case (a mission restart that does not change
    theatre) and would otherwise print on every single restart.

    **`world_model_dir is None`**: there is nothing to resolve a new store
    from even if the theatre did change (this needs `--world-model-dir`
    regardless of whether `--theatre`/`--world-model-db` supplied the
    *initial* theatre) -- enters refusal mode, logging that
    `--world-model-dir` was not given.

    **Security ordering, same as `main()`'s own startup guard**: the
    theatre-name check (`store.theatre.is_theatre_name`) runs *before* `world_model_dir /
    f"{theatre.lower()}-full.sqlite"` is ever built, and before
    `open_world_model` is ever called on it -- an externally-sourced
    `theatre` string (from a DCS Hook read of the live mission, exactly as
    untrusted as the `.miz`-derived one `main()` guards) must never reach
    path construction or a sqlite URI unvalidated.

    On any failure past that point (store not built, fails to open, or
    fails the built-region mismatch guard): `_enter_refusal_mode` -- a loud
    refusal, not a reduced crew member.

    On success: builds the new sources at this runner's own emit mode
    (`"every_poll"`, the only mode the poll loop builds a runner
    against), closes the *old* connection only after the new one is
    confirmed open and sources are already pointed at it, and clears
    `crew_console.refused` if it was set -- the next successful mission
    start is the only path out of refusal mode."""
    if event_theatre is None:
        logger.info("mission-start event carries no theatre; keeping current store")
        return
    if not isinstance(event_theatre, str):
        logger.warning(
            "mission-start event theatre is not a string: %r; keeping current store",
            event_theatre,
        )
        return
    if event_theatre == runner.theatre:
        return
    if world_model_dir is None:
        logger.error(
            "mission theatre changed to %r but --world-model-dir was not "
            "given at startup -- cannot resolve a store for it; refusing "
            "player commands until the next mission (re)start",
            event_theatre,
        )
        _enter_refusal_mode(runner, crew_console)
        return
    # Security (carried over from main()'s own startup guard, see this
    # function's docstring): membership check before any path is built.
    if not is_theatre_name(event_theatre):
        logger.error(
            "mission theatre %r is not a theatre name; refusing player "
            "commands until the next mission (re)start",
            event_theatre[:64],
        )
        _enter_refusal_mode(runner, crew_console)
        return
    candidate_db = world_model_dir / f"{event_theatre.lower()}-full.sqlite"
    try:
        new_conn = open_world_model(candidate_db)
    except (sqlite3.Error, OSError) as exc:
        logger.error(
            "world model for %r not built: %s (%s); refusing player "
            "commands until the next mission (re)start",
            event_theatre,
            candidate_db,
            exc,
        )
        _enter_refusal_mode(runner, crew_console)
        return
    except ValueError as exc:
        # Built at another `SCHEMA_VERSION`: the store exists but cannot be
        # read -- same refusal, own wording.
        logger.error(
            "world model for %r is unusable: %s (%s); refusing player "
            "commands until the next mission (re)start",
            event_theatre,
            candidate_db,
            exc,
        )
        _enter_refusal_mode(runner, crew_console)
        return
    try:
        built_region = load_only_region(new_conn)
    except sqlite3.Error as exc:
        new_conn.close()
        logger.error(
            "failed to read built region for %s (%s); refusing player "
            "commands until the next mission (re)start",
            candidate_db,
            exc,
        )
        _enter_refusal_mode(runner, crew_console)
        return
    if built_region is not None and not same_theatre(
        built_region.theatre, event_theatre
    ):
        new_conn.close()
        logger.error(
            "world model %s was built for theatre %r, but the mission "
            "theatre is %r; refusing player commands until the next "
            "mission (re)start",
            candidate_db,
            built_region.theatre,
            event_theatre,
        )
        _enter_refusal_mode(runner, crew_console)
        return
    if not has_projection(event_theatre):
        new_conn.close()
        logger.error(
            "theatre %r has no projection: not registered and none in %s; "
            "refusing player commands until the next mission (re)start",
            event_theatre,
            candidate_db,
        )
        _enter_refusal_mode(runner, crew_console)
        return

    old_conn = runner.world_model_conn
    runner.sources = _build_sources(
        runner.aircraft_client,
        event_theatre,
        new_conn,
        emit_mode="every_poll",
        trace_sink=trace_sink,
        forest_occlusion=forest_occlusion,
        own_weapon_object_names=own_weapon_object_names,
    )
    runner.world_model_conn = new_conn
    runner.theatre = event_theatre
    runner.world_model_store = (event_theatre, candidate_db)
    # `runner.enrichment` was built (if at all) over `old_conn` -- clear it
    # so `run_once`'s lazy build rebuilds fresh against `new_conn` on the
    # next poll, rather than a stale `WorldEnrichmentCache` silently
    # continuing to query a connection this function is about to close.
    runner.enrichment = None
    if old_conn is not None:
        old_conn.close()
    if crew_console is not None:
        crew_console.refused = False
    logger.info("mission theatre switched to %r (%s)", event_theatre, candidate_db)


def _resolve_command_reset(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: AircraftLayerClient,
) -> None:
    """Body-layer's own process-start command reset. Called once per poll,
    before `_apply_ai_pilot_wheel_goal`/`_apply_flight_requests` (both
    gated on `runner.command_reset_confirmed`, set here): while
    unconfirmed, this (re)sends the reset itself, bounded by
    `COMMAND_RESET_RESEND_INTERVAL_S` so a DCS/collector not yet up never
    spams the log.

    Reads `runner.parked_flight_state.lua_reset_epoch`/`crew_console.
    flight_control_state.lua_reset_epoch` as they stand *this* call --
    the caller places this before both channels' own refresh runs each
    poll, so a confirmation landing this exact poll is only ever noticed
    one poll later, not lost.

    **Re-checked every poll, not a one-shot latch.** A DCS mission
    (re)start re-runs `Export.lua`'s module-level init code ("connected to
    collector"/"command listener bound" logged again mid-sortie, the exact
    lines `core.lua` logs on first load), which re-nils every seq-carrying
    channel's own echoed epoch (`flight_control.lua`'s/
    `ai_pilot_wheel.lua`'s/`flight_desired.lua`'s own
    `local ..._reset_epoch = nil`). A one-shot latch would never notice the
    echo going stale and would keep gating `_apply_flight_requests`/
    `_apply_ai_pilot_wheel_goal` open: every later numbered send would
    still carry `runner.command_reset_epoch`, which no longer matches Lua's
    own (now-nil) `fd_epoch`, so `flight_desired.lua`'s
    `handle_flight_command` would refuse every one of them `r:epoch` --
    "unable, not ready" on "you have controls" after a mission restart.
    So it is checked on *every* call: a confirmed epoch that stops echoing
    flips `command_reset_confirmed` back to `False` and restarts the
    resend/warning clocks from this mismatch (not from whatever stale
    cursor the original startup handshake left behind), so an ordinary
    mission restart confirms again within one or two resends exactly as a
    fresh process start does, and the slow-confirm warning does not fire
    merely because the *first* handshake happened a long time ago.

    **The gap before it reconfirms is not silently lost.** While
    unconfirmed, `_apply_flight_requests`/`_apply_ai_pilot_wheel_goal`
    stay gated off, so nothing is ever sent carrying the stale epoch -- a
    dispatched handover/goal's one-shot transition field simply waits,
    staged, until the next poll finds the epoch reconfirmed and sends it
    with the *right* epoch, which is either acted on or truthfully
    refused/timed out once Lua actually answers. No readback is ever
    spoken for a request that was not actually applied. (Known gap: an
    unrelated command dispatched in that same narrow gap still clears the
    one-shot field at the top of `handle_command`, same as while the very
    first startup handshake is pending; `[[BL-B134]]` would give the
    player something to hear during it.)

    **Loud when it cannot confirm.** Once either status feed has produced
    at least one sample this process -- the aircraft layer is up -- but the
    epoch still has not echoed after `COMMAND_RESET_CONFIRM_TIMEOUT_S` of
    that, this logs one `WARNING` naming the likely cause and queues one
    spoken system-error line (`CrewConsole.command_reset_slow_pending`,
    drained once the SPU-8 intercom gate opens, same shape as
    `drain_config_error`) -- once per mismatch window, and cancelled,
    unspoken, if the reset confirms before that drain ever runs. Stays
    quiet for as long as neither feed has produced a sample at all: the
    aircraft layer simply not being up yet is not an error, and starting
    the clock from process start instead of first-sample would fire this
    on every ordinary slow DCS launch."""
    now_wall = time.monotonic()
    # An aircraft without ED's AI pilot has no wheel feed to echo from; until
    # the aircraft is latched, both echoes are required.
    wheel_echoes = runner.aircraft_config is None or runner.equipped(
        EQUIPMENT_AI_PILOT_WHEEL
    )
    if (
        not wheel_echoes
        or runner.parked_flight_state.lua_reset_epoch == runner.command_reset_epoch
    ) and (
        crew_console.flight_control_state.lua_reset_epoch == runner.command_reset_epoch
    ):
        runner.command_reset_confirmed = True
        crew_console.command_reset_slow_pending = False
        runner.command_reset_unconfirmed_since_wall = None
        runner.command_reset_warned = False
        return
    if runner.command_reset_confirmed:
        # The echo just went stale after having been confirmed -- a
        # genuine Export.lua reload, not the original startup
        # handshake. Flip back and restart both clocks from here.
        runner.command_reset_confirmed = False
        runner.command_reset_unconfirmed_since_wall = None
        runner.command_reset_warned = False
    aircraft_layer_up = (
        crew_console.flight_control_state.lua_mode is not None
        or runner.parked_flight_state.ai_mode is not None
    )
    if aircraft_layer_up:
        if runner.command_reset_unconfirmed_since_wall is None:
            runner.command_reset_unconfirmed_since_wall = now_wall
        elif (
            not runner.command_reset_warned
            and now_wall - runner.command_reset_unconfirmed_since_wall
            >= COMMAND_RESET_CONFIRM_TIMEOUT_S
        ):
            logger.warning(
                "command reset not confirmed %.0fs after the aircraft "
                "layer came up -- aircraft-layer Lua out of date? reset "
                "epoch not echoed; redeploy Petrobrain/*.lua",
                COMMAND_RESET_CONFIRM_TIMEOUT_S,
            )
            crew_console.command_reset_slow_pending = True
            runner.command_reset_warned = True
    if (
        runner.command_reset_last_sent_wall is not None
        and now_wall - runner.command_reset_last_sent_wall
        < COMMAND_RESET_RESEND_INTERVAL_S
    ):
        return
    try:
        aircraft_client.write_reset(runner.command_reset_epoch)
    except AircraftLayerError:
        logger.debug("command reset send failed (will retry)", exc_info=True)
    runner.command_reset_last_sent_wall = now_wall


def _apply_ai_pilot_wheel_goal(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: AircraftLayerClient,
    previous_payload_counts: Mapping[int, int] | None = None,
) -> None:
    """Mode 2 (AI pilot wheel): applies `crew_console`'s one-shot
    transition fields to `runner.parked_flight_state.goal`/`align_phase`/
    `pre_align_snapshot`, runs the rotation mechanism
    (`decide_ai_pilot_wheel`), and sends `Export.lua` a fresh
    `ai_pilot_goal` message whenever the internal `goal_seq` has moved
    since the last one actually sent for
    (`runner.ai_pilot_goal_last_sent_seq`) -- the same "send on change"
    posture `write_sight_target`'s own call site note describes. The wire
    value sent is never this internal version directly: it is minted fresh
    from `_next_command_seq` every send, on every channel (the ordinary
    goal "set" send, `hvrt_step`, and the CBTM one-shot alike). Called
    once per poll, right after `advance_parked_flight_state` has refreshed
    `runner.parked_flight_state` this poll, before
    `crew_console.drain_ai_pilot_wheel_speech` (which reads the same state
    this leaves behind). `previous_payload_counts` is the caller's own
    copy of `runner.parked_flight_state.payload_station_counts_last_seen`
    taken *before* that same refresh -- this function cannot recover it
    itself, since by the time it runs the field already holds this poll's
    fresh read.

    **Unpark drops everything, nothing resumes on the next park**: while
    not parked, `goal` is forced back to `None` and the send cursors
    cleared, so a park that follows starts from a clean goal exactly as
    the Lua side does on its own unpark branch. The same holds for
    `align_phase`/`pre_align_snapshot`/`cbtm_action_sent` -- an unpark
    ends an alignment/break/recovery exactly as it ends a goal -- and for
    `command_order_seq`/`cbtm_action_order`.

    The three `ai_pilot_*` one-shot transition fields
    (`ai_pilot_goal_transition`/`ai_pilot_level_flight_transition`/
    `ai_pilot_hvrt_transition`) are also cleared in this same unparked
    branch: `CrewState.has_controls` includes mode 1's axes phase, so an
    overlay command spoken just before an unpark could otherwise strand
    one, to fire on the next park."""
    if not runner.parked_flight_state.parked_active:
        if (
            runner.parked_flight_state.goal is not None
            or runner.parked_flight_state.align_phase != "none"
            or runner.parked_flight_state.cbtm_action_sent is not None
        ):
            runner.parked_flight_state = replace(
                runner.parked_flight_state,
                goal=None,
                align_phase="none",
                pre_align_snapshot=None,
                cbtm_action_sent=None,
                cbtm_break_entry_heading_deg=None,
                command_order_seq=0,
                cbtm_action_order=None,
            )
        runner.ai_pilot_goal_last_sent_seq = None
        crew_console.ai_pilot_goal_transition = None
        crew_console.ai_pilot_level_flight_transition = False
        crew_console.ai_pilot_hvrt_transition = None
        crew_console.ai_pilot_cbtm_transition = None
        return
    if runner.last_t_sim is None:
        # No ownship sample yet this session -- nothing this function
        # does needs a sim-time stamp badly enough to guess one; wait
        # for the next poll, same as every other `last_t_sim`-gated
        # block in this loop.
        return
    now_sim = runner.last_t_sim
    agl_m = (
        runner.last_ownship_state.alt_agl_m
        if runner.last_ownship_state is not None
        else None
    )

    state = runner.parked_flight_state
    goal = state.goal if state.goal is not None else AiPilotWheelGoal()
    align_phase = state.align_phase
    pre_align_snapshot = state.pre_align_snapshot
    # "Latest wins": a local monotonic stamp, bumped once per heading
    # request or break send, in the order this function processes them --
    # the body-side "command order" `decide_ai_pilot_wheel`'s own rule
    # compares against, in place of `Export.lua`'s own running/done status.
    # Read from state (not reset to 0 each poll) and written back once at
    # the end.
    order_seq = state.command_order_seq
    cbtm_action_order = state.cbtm_action_order

    if crew_console.ai_pilot_level_flight_transition:
        if state.held_heading is not None:
            order_seq += 1
            goal = set_parked_heading(goal, now_sim, state.held_heading, order_seq)
        # Stage P3+P4, F-P8/Q0: "level off"/"level flight" is the
        # spoken abort of an alignment -- while `"launch_aligned"`, it
        # enters `"recovering"` and seeds the recovery queue (altitude/
        # speed head to the pre-align snapshot, never the current held
        # values below); while `"aligning"`, there is nothing to
        # recover from (Q1's own reasoning), so it simply ends and the
        # ordinary freeze below still applies.
        if align_phase == "launch_aligned" and pre_align_snapshot is not None:
            align_phase = "recovering"
            goal = seed_recovery_goal(goal, pre_align_snapshot, now_sim)
        else:
            if align_phase == "aligning":
                align_phase = "none"
                pre_align_snapshot = None
            if state.held_altitude is not None:
                current_ref = altitude_ref_from_letter(state.held_altitude_ref)
                goal, _ = set_parked_altitude(
                    goal,
                    now_sim,
                    state.held_altitude,
                    current_ref,
                    current_ref,
                )
            if state.held_speed is not None:
                goal, _ = set_parked_speed(goal, now_sim, state.held_speed)
        crew_console.ai_pilot_level_flight_transition = False

    request = crew_console.ai_pilot_goal_transition
    if request is not None:
        # Stage P3+P4, F-P6: any voice heading/altitude/speed command
        # always ends whichever `align_phase` is running and is always
        # flown -- never queued behind it. `"recovering"` is
        # deliberately **not** included here: a fresh command for one
        # of its own two parameters just replaces that parameter's
        # target via the ordinary "latest wins" path below (Q6), and
        # the other recovering parameter keeps recovering untouched.
        if align_phase in ("aligning", "launch_aligned"):
            align_phase = "none"
            pre_align_snapshot = None
        if request.param == "heading" and request.heading_deg is not None:
            order_seq += 1
            goal = set_parked_heading(goal, now_sim, request.heading_deg, order_seq)
        elif request.param == "altitude" and request.altitude_m is not None:
            goal, _ = set_parked_altitude(
                goal,
                now_sim,
                request.altitude_m,
                request.altitude_ref,
                request.altitude_ref,
            )
        elif request.param == "speed" and request.speed_kmh is not None:
            goal, _ = set_parked_speed(goal, now_sim, request.speed_kmh)
        crew_console.ai_pilot_goal_transition = None

    hvrt_request = crew_console.ai_pilot_hvrt_transition
    if hvrt_request is not None:
        goal = (
            clear_hvrt_direction(goal)
            if hvrt_request == "hold"
            else set_hvrt_direction(goal, hvrt_request)
        )
        crew_console.ai_pilot_hvrt_transition = None

    # The CBTM one-shot trigger -- `cbtm_align`/`cbtm_align_for_launch`
    # decide `align_phase`/`pre_align_snapshot` directly here (the
    # external voice writer, same division of labour
    # `ai_pilot_level_flight_transition` above has); the heading-drop/
    # align-clear logic lives in `decide_ai_pilot_wheel` below, keyed off
    # `cbtm_action_sent`, so a break's own "when" is never duplicated here.
    # The two breaks DO carry one piece of state captured here --
    # `state.held_heading` at this exact instant, before anything below
    # can move it, is "the held heading at the break press" the eventual
    # unpark-take's own heading goal seeds from
    # (`cbtm_break_target_heading_deg`, read by
    # `CrewConsole.drain_flight_control`).
    cbtm_transition = crew_console.ai_pilot_cbtm_transition
    cbtm_break_entry_heading_deg = (
        runner.parked_flight_state.cbtm_break_entry_heading_deg
    )
    if cbtm_transition in CBTM_BREAK_ACTIONS:
        cbtm_break_entry_heading_deg = state.held_heading
        # Stamped here, not inside `decide_ai_pilot_wheel`: this is the
        # "when" a break is actually commanded, which only this
        # function's caller (`crew_console`'s one-shot transition)
        # knows -- see the "latest wins" note on `order_seq` above.
        order_seq += 1
        cbtm_action_order = order_seq
    if cbtm_transition is not None:
        if cbtm_transition == "align":
            new_state = cbtm_apply_align(
                replace(
                    state,
                    align_phase=align_phase,
                    pre_align_snapshot=pre_align_snapshot,
                )
            )
        elif cbtm_transition == "align_for_launch":
            new_state = cbtm_apply_align_for_launch(
                replace(
                    state,
                    align_phase=align_phase,
                    pre_align_snapshot=pre_align_snapshot,
                ),
                goal,
                agl_m,
            )
        else:
            new_state = replace(
                state, align_phase=align_phase, pre_align_snapshot=pre_align_snapshot
            )
        align_phase = new_state.align_phase
        pre_align_snapshot = new_state.pre_align_snapshot

    runner.parked_flight_state = replace(
        runner.parked_flight_state,
        goal=goal,
        align_phase=align_phase,
        pre_align_snapshot=pre_align_snapshot,
        cbtm_action_sent=(
            cbtm_transition
            if cbtm_transition is not None
            else runner.parked_flight_state.cbtm_action_sent
        ),
        cbtm_break_entry_heading_deg=cbtm_break_entry_heading_deg,
        command_order_seq=order_seq,
        cbtm_action_order=cbtm_action_order,
    )

    # The rotation mechanism reads `Export.lua`'s own goal_progress
    # report to know when the active parameter has settled, or when an
    # open HVRT press has released on its own safety timeout -- both
    # are Lua-reported facts, never decided here. Stage P3+P4 adds the
    # three recovery triggers (payload count drop, the Q-P3-2 AGL-
    # relative floor, the absolute IAS ceiling) -- `payload_count_
    # dropped` is this poll's own comparison, taken here rather than
    # inside `decide_ai_pilot_wheel` (which has no "previous poll's
    # reading" to compare against once `advance_parked_flight_state`
    # has already overwritten it this poll).
    lua_progress = runner.parked_flight_state.lua_goal_progress
    settled_param = (
        goal.active_param
        if lua_progress == "settled" and goal.active_param is not None
        else None
    )
    dropped = payload_count_dropped(
        previous_payload_counts,
        runner.parked_flight_state.payload_station_counts_last_seen or {},
    )
    runner.parked_flight_state = decide_ai_pilot_wheel(
        runner.parked_flight_state,
        now_sim,
        settled_param=settled_param,
        hvrt_released_timeout=(lua_progress == "released_timeout"),
        payload_count_dropped=dropped,
        agl_m=agl_m,
        ias_kmh=runner.last_ias_kmh,
    )

    # Whether Export.lua should treat this activation's altitude/speed
    # ticks as a recovery, needing a one-step "wake" kick if the displayed
    # value already matches the target (see `write_ai_pilot_goal`'s own
    # docstring for why) -- read once per poll, after
    # `decide_ai_pilot_wheel` above has had its chance to end a finished
    # recovery this same poll, and reused by every send below.
    wake = runner.parked_flight_state.align_phase == "recovering"

    final_goal = runner.parked_flight_state.goal
    if (
        final_goal is not None
        and final_goal.goal_seq != runner.ai_pilot_goal_last_sent_seq
    ):
        # The gate above compares the *internal* version counter, but the
        # wire value is minted fresh from the one shared counter every
        # channel draws from -- it is not `final_goal.goal_seq` itself.
        wire_seq = _next_command_seq(runner)
        try:
            aircraft_client.write_ai_pilot_goal(
                wire_seq,
                goal_param_for_wire(final_goal),
                final_goal.heading_target_deg,
                final_goal.altitude_target_m,
                final_goal.altitude_target_ref,
                final_goal.speed_target_kmh,
                final_goal.hvrt_direction,
                wake=wake,
            )
        except AircraftLayerError:
            logger.warning("ai-pilot-goal write failed (continuing)", exc_info=True)
        runner.ai_pilot_goal_last_sent_seq = final_goal.goal_seq
        # Every mode-2 voice goal also writes a `set`: the exact commanded
        # value, dual-written onto the numbered `flight` channel alongside
        # the `ai_pilot_goal` send above, so `desired` stays accurate for a
        # later m2->m1 carry.
        set_fields: dict[str, object] = {}
        if final_goal.heading_target_deg is not None:
            set_fields["heading_deg"] = final_goal.heading_target_deg
        if final_goal.altitude_target_m is not None:
            set_fields["alt_m"] = final_goal.altitude_target_m
            set_fields["alt_ref"] = (
                "baro" if final_goal.altitude_target_ref == "barometric" else "agl"
            )
        if final_goal.speed_target_kmh is not None:
            set_fields["ias_kmh"] = final_goal.speed_target_kmh
        if set_fields and runner.last_t_sim is not None:
            dual_write_seq = _next_command_seq(runner)
            try:
                aircraft_client.write_flight(
                    runner.command_reset_epoch,
                    dual_write_seq,
                    runner.last_t_sim + FLIGHT_REQUEST_ACCEPT_WINDOW_S,
                    "set",
                    set_fields,
                )
            except AircraftLayerError:
                logger.warning(
                    "flight set (mode-2 dual-write) failed (continuing)",
                    exc_info=True,
                )
            # Same deferral as mode 1's own `set` send: the ordinary mode-2
            # voice goal's readback (heading/altitude/speed/level-flight,
            # staged by `handle_command`) speaks only once `fd_acks`
            # accepts this exact `seq`. Mode-2 HVRT/CBTM one-shots are not
            # dual-written onto this channel, so
            # `take_pending_flight_readback_lines` returns `None` for those
            # and they keep speaking immediately, through
            # `rules/engine.py`'s own ordinary `_print` path.
            readback_lines = crew_console.take_pending_flight_readback_lines()
            if readback_lines:
                crew_console.pending_flight_readbacks.append(
                    PendingFlightReadback(
                        seq=dual_write_seq,
                        lines=tuple(readback_lines),
                        sent_at_sim=runner.last_t_sim,
                    )
                )

    # `hvrt_step` (see `AircraftLayerClient.write_ai_pilot_goal`'s
    # docstring) is a one-shot trigger: always its own send with a
    # freshly-minted wire `goal_seq`, even when nothing else in the
    # message changed, since `Export.lua` acts on it exactly once per
    # distinct `goal_seq`. Minted from the one shared counter -- the wire
    # value and the internal version counter are decoupled, so there is no
    # internal version to bump or write back.
    step = crew_console.ai_pilot_hvrt_step_transition
    if step is not None:
        wire_seq = _next_command_seq(runner)
        try:
            aircraft_client.write_ai_pilot_goal(
                wire_seq,
                goal_param_for_wire(final_goal) if final_goal is not None else None,
                final_goal.heading_target_deg if final_goal is not None else None,
                final_goal.altitude_target_m if final_goal is not None else None,
                final_goal.altitude_target_ref if final_goal is not None else None,
                final_goal.speed_target_kmh if final_goal is not None else None,
                final_goal.hvrt_direction if final_goal is not None else None,
                step,
                wake=wake,
            )
        except AircraftLayerError:
            logger.warning(
                "ai-pilot-goal hvrt_step write failed (continuing)", exc_info=True
            )
        crew_console.ai_pilot_hvrt_step_transition = None

    # The CBTM wire send -- a one-shot trigger, same "always its own send
    # with a freshly-minted seq" shape `hvrt_step` above has. `cbtm_seq` is
    # minted from the one shared counter every channel draws from; the
    # `goal_seq` argument just below is unrelated to this mint (it just
    # echoes the current internal goal version, or `0` with no goal yet).
    if cbtm_transition is not None:
        wire_cbtm_seq = _next_command_seq(runner)
        try:
            aircraft_client.write_ai_pilot_goal(
                final_goal.goal_seq if final_goal is not None else 0,
                goal_param_for_wire(final_goal) if final_goal is not None else None,
                final_goal.heading_target_deg if final_goal is not None else None,
                final_goal.altitude_target_m if final_goal is not None else None,
                final_goal.altitude_target_ref if final_goal is not None else None,
                final_goal.speed_target_kmh if final_goal is not None else None,
                final_goal.hvrt_direction if final_goal is not None else None,
                None,
                cbtm_transition,
                wire_cbtm_seq,
                wake=wake,
            )
        except AircraftLayerError:
            logger.warning(
                "ai-pilot-goal cbtm_action write failed (continuing)", exc_info=True
            )
        crew_console.ai_pilot_cbtm_transition = None


#: How many recent `seq -> TerrainGrid` entries `ConsolePerceptionRunner.
#: _terrain_sent` keeps, so the aircraft layer's own answer (which lags
#: by at least one poll) can still be joined back to the points it was
#: computed against. Generous relative to the one-poll lag this project
#: measures elsewhere on the same Hook (`ATTACK_RUN_RELATIVE_MAX_AGE_S`
#: is 2 polls); not a behaviour tunable (bounds a bookkeeping dict, same
#: posture as `MAX_PROBE_POINTS`'s own protocol-constant status).
_TERRAIN_SENT_KEEP = 8

#: `aircraft-layer`'s `POST /command/terrain_points` coordinate bound
#: (`api.server._TERRAIN_POINTS_COORD_ABS_MAX`) -- a protocol constant,
#: duplicated across the subproject boundary like `MAX_TERRAIN_POINTS`.
_TERRAIN_COORD_ABS_MAX = 2_000_000


def queue_mark_elevation(runner: ConsolePerceptionRunner, mark: Entry) -> None:
    """Ask DCS for a just-written mark's ground height (user's rule). The
    mark is already in mission memory and already read back; its height is
    added later, when DCS answers (`_apply_mark_elevations`). Does nothing
    for an entry without a position."""
    if mark.pos is None:
        return
    runner._mark_heights_incoming.append(
        PendingMarkHeight(
            mark=mark,
            point=(round(mark.pos.x), round(mark.pos.z)),
            queued_wall=time.time(),
        )
    )


def queue_waypoint_elevations(runner: ConsolePerceptionRunner) -> None:
    """Ask DCS for the ground height of every waypoint in the list as it
    now stands -- same relay as marks, tagged with the list's generation so
    an answer for a replaced list is never written into the new one. Safe
    from the listener thread: it only appends to `_mark_heights_incoming`
    (see that field)."""
    generation, points = runner.waypoints.snapshot()
    now_wall = time.time()
    for point in points:
        runner._mark_heights_incoming.append(
            PendingWaypointHeight(
                generation=generation,
                index=point.index,
                point=(round(point.x), round(point.z)),
                queued_wall=now_wall,
            )
        )


def _clear_waypoints_for_mission_start(runner: ConsolePerceptionRunner) -> None:
    """A DCS mission (re)start (user's rule: *"clear at restart"*): empty
    the list before the route fetch starts, so a slow or absent MI never
    leaves the previous mission's waypoints in place. The `.miz` route is
    loaded again when it arrives (`_load_route_waypoints`)."""
    runner.waypoints.clear()
    runner.waypoints_set_this_mission = False
    logger.info("waypoints: cleared at mission start")


def _load_route_waypoints(
    runner: ConsolePerceptionRunner, reading: MissionReading | None
) -> None:
    """Load the `.miz` route as WP0..n once per mission start, when the
    reading first carries one. Never after the pilot's Send has set the
    list, and never twice: a full reading that arrives after the route must
    not overwrite a sent list."""
    if runner.waypoints_set_this_mission or reading is None or not reading.route:
        return
    runner.waypoints.set_all(waypoints_from_route(reading.route))
    runner.waypoints_set_this_mission = True
    queue_waypoint_elevations(runner)
    logger.info(
        "waypoints: %d loaded from the mission route (key %s)",
        runner.waypoints.count(),
        reading.key,
    )


def _on_waypoints_changed(
    runner: ConsolePerceptionRunner,
    op: str,
    generation: int,
    count: int,
    *,
    console: CrewConsole | None = None,
) -> None:
    """`WaypointApiServer.on_change` -- runs on the listener thread after
    MI's delete or set (the pilot's Send). Marks the list as set for this
    mission, so the `.miz` route never overwrites it, and asks DCS for the
    new points' ground heights. After the set (the second half of a Send)
    it queues "Commander, new waypoints received." on `console`, spoken
    by the poll thread once the intercom is open.

    Only when `generation` is still the list's own: a mission start that
    cleared the list between MI's write and this callback has already
    moved on, and marking that new mission as "set" would stop its `.miz`
    route from ever loading."""
    current_generation, _ = runner.waypoints.snapshot()
    if generation != current_generation:
        logger.info("waypoints: %s from MI superseded by a mission start, ignored", op)
        return
    runner.waypoints_set_this_mission = True
    if op == "set":
        queue_waypoint_elevations(runner)
        if console is not None:
            console.waypoints_received_pending = True
    logger.info(
        "waypoints: %s from MI, %d point(s), generation %d", op, count, generation
    )


def _pending_mark_heights_to_send(
    runner: ConsolePerceptionRunner, free_slots: int, now_wall: float
) -> tuple[PendingHeight, ...]:
    """Drops marks and waypoints that have asked longer than
    `MARK_ELEVATION_GIVE_UP_S`, and waypoints whose list has since been
    cleared or replaced, then returns the oldest pending requests that fit
    in `free_slots`. A request stays pending (and is re-sent every poll)
    until its answer is written or it gives up -- one send can be lost, the
    next one carries it."""
    incoming = runner._mark_heights_incoming
    while incoming:
        request = incoming.popleft()
        x, z = request.point
        # The collector refuses the WHOLE terrain-points post if any one
        # point is out of bounds -- a bad mark must never cost the flight
        # law its grid.
        if abs(x) > _TERRAIN_COORD_ABS_MAX or abs(z) > _TERRAIN_COORD_ABS_MAX:
            continue
        runner._mark_heights_pending.append(request)
    pending = runner._mark_heights_pending
    current_generation, _ = runner.waypoints.snapshot()
    kept: list[PendingHeight] = []
    for request in pending:
        if (
            isinstance(request, PendingWaypointHeight)
            and request.generation != current_generation
        ):
            continue
        if now_wall - request.queued_wall > MARK_ELEVATION_GIVE_UP_S:
            logger.info(
                "%s: no DCS ground height within %.0f s, left without one",
                _pending_height_name(request),
                MARK_ELEVATION_GIVE_UP_S,
            )
            continue
        kept.append(request)
    runner._mark_heights_pending = kept
    return tuple(kept[: max(free_slots, 0)])


def _pending_height_name(request: PendingHeight) -> str:
    if isinstance(request, PendingWaypointHeight):
        return f"waypoint {request.index}"
    return f"mark {getattr(request.mark.payload, 'index', '?')}"


def _collect_mark_heights(
    runner: ConsolePerceptionRunner,
    sent: tuple[PendingHeight, ...],
    heights: list[object],
) -> None:
    """Joins the answer's heights past the flight grid back to the marks
    sent under the same `seq`, index by index. A missing or non-finite
    height (the Hook's "unknown") leaves that mark pending for the next
    try. An answered mark leaves the pending list and is queued for
    `_apply_mark_elevations`."""
    for request, height in zip(sent, heights):
        if request not in runner._mark_heights_pending:
            continue
        if (
            height is None
            or isinstance(height, bool)
            or not isinstance(height, (int, float))
            or not math.isfinite(height)
        ):
            continue
        runner._mark_heights_pending.remove(request)
        runner._mark_heights_answered.append((request, float(height)))


def _apply_mark_elevations(
    runner: ConsolePerceptionRunner, memory: MissionMemory
) -> None:
    """Writes every answered mark height into mission memory
    (`marks.add_mark_elevation`: a replacement mark, same index, that
    strikes the original), and every answered waypoint height into
    `runner.waypoints` (`WaypointList.set_ground_height`, which refuses a
    stale generation or an implausible height). Runs on the poll thread,
    after the terrain answer was read."""
    answered = runner._mark_heights_answered
    runner._mark_heights_answered = []
    for request, height in answered:
        if isinstance(request, PendingWaypointHeight):
            if not runner.waypoints.set_ground_height(
                request.generation, request.index, height
            ):
                logger.info(
                    "waypoint %d: DCS ground height %.1f m not written "
                    "(list changed or height implausible)",
                    request.index,
                    height,
                )
            continue
        if marks.add_mark_elevation(memory, request.mark, height) is None:
            logger.warning(
                "mark %s: DCS ground height %.1f m not written",
                getattr(request.mark.payload, "index", "?"),
                height,
            )


def _compose_and_relay_terrain(
    runner: ConsolePerceptionRunner,
    aircraft_client: AircraftLayerClient,
    now_sim: float,
) -> str:
    """Composes this poll's own terrain grid from the current ownship
    position/heading, sends it (every poll, never "on change": position and
    heading change every poll by construction), reads back the aircraft
    layer's latest `terrain` answer, joins it against whichever grid it was
    sent under, and returns the encoded relay string for this poll's own
    `flight_lease` (`""` when there is nothing to relay --
    `aircraft_client.write_flight_lease`'s own default).

    A dropped send/read degrades to "nothing relayed this poll" --
    `Export.lua`'s own `terrain_max_age_s` already treats a missing/
    stale grid as "floor beneath only," never a crash or a guessed
    value, the same fail-soft posture every other best-effort push in
    this loop has.

    `now_sim` is this poll's own sim-time stamp (`runner.last_t_sim`,
    the caller's own `_apply_flight_requests` argument), passed through
    to `_get_line_of_sight_cached` so this call shares the one
    `GET /line_of_sight/latest` fetch with `_resolve_expected_area_checks`'s
    own call this same poll, rather than issuing a second, independent
    request for the identical snapshot."""
    ownship = runner.last_ownship_state
    if ownship is None:
        return ""

    runner._terrain_seq += 1
    grid = compose_terrain_grid(
        ownship.x, ownship.z, ownship.heading_true_deg, runner._terrain_seq
    )
    runner._terrain_sent[grid.seq] = grid
    while len(runner._terrain_sent) > _TERRAIN_SENT_KEEP:
        del runner._terrain_sent[min(runner._terrain_sent)]

    # Pending mark elevations ride AFTER the flight law's own points, in
    # the slots the grid leaves free. `grid` itself keeps only the law's
    # points, so `build_terrain_relay`'s index-wise zip stops before them
    # and the law never reads a mark as ground ahead.
    mark_requests = _pending_mark_heights_to_send(
        runner, MAX_TERRAIN_POINTS - len(grid.points), time.time()
    )
    runner._terrain_mark_sent[grid.seq] = mark_requests
    while len(runner._terrain_mark_sent) > _TERRAIN_SENT_KEEP:
        del runner._terrain_mark_sent[min(runner._terrain_mark_sent)]

    try:
        aircraft_client.post_terrain_points(
            grid.seq, grid.points + tuple(r.point for r in mark_requests)
        )
    except AircraftLayerError:
        logger.warning("terrain-points push failed (continuing)", exc_info=True)

    los = _get_line_of_sight_cached(runner, aircraft_client, now_sim)
    if los is None:
        return ""
    terrain_answer = los.get("terrain")
    if not isinstance(terrain_answer, dict):
        return ""
    answer_seq = terrain_answer.get("seq")
    if isinstance(answer_seq, bool) or not isinstance(answer_seq, int):
        return ""
    answered_grid = runner._terrain_sent.get(answer_seq)
    heights = terrain_answer.get("heights")
    if not isinstance(heights, list):
        return ""
    if answered_grid is not None:
        _collect_mark_heights(
            runner,
            runner._terrain_mark_sent.get(answer_seq, ()),
            heights[len(answered_grid.points) :],
        )
    received_wall = los.get("received_wall_clock_s")
    if (
        isinstance(received_wall, bool)
        or not isinstance(received_wall, (int, float))
        or not math.isfinite(received_wall)
    ):
        return ""
    return build_terrain_relay(
        answered_grid,
        tuple(heights),
        received_wall_clock_s=float(received_wall),
        now_wall_clock_s=time.time(),
    )


def _next_command_seq(runner: ConsolePerceptionRunner) -> int:
    """`ConsolePerceptionRunner.command_seq` is the one mission-wide
    counter every seq-carrying command channel shares (the `flight`
    channel's take/release/set, `ai_pilot_goal`'s "set"/`hvrt_step`, and
    the CBTM one-shot alike), never reset across a mission restart (only
    a fresh body-layer process starts it at 0) and never reused. Each
    Lua module still dedupes only against values it has itself received
    on its own channel (one *source* of numbers, not one shared Lua-side
    comparison)."""
    runner.command_seq += 1
    return runner.command_seq


def _apply_flight_requests(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: AircraftLayerClient,
    epoch: int,
    now_sim: float,
) -> None:
    """Sends `crew_console.flight_control_transition` (a pending
    "take"/"release") and `flight_control_goal_transition` (a pending
    `FlightControlGoalRequest`) each exactly once, on the one numbered
    `flight` channel, then clears it. Called once per poll, right after
    `crew_console.flight_authority_state` has been refreshed this poll,
    before `crew_console.drain_flight_control`.

    **A take request is also queued as a `PendingTake`** (`crew_console.
    flight_pending_take`), using `crew_console.pending_take_says` (set
    synchronously by `CrewConsole.take_controls`) as the confirmation
    text -- `drain_flight_control` resolves it against `fd_acks` on a
    later poll. A release is queued the same way.

    A `set`-kind goal request's readback is staged by `handle_command`
    and spoken only once `fd_acks` accepts its `seq` (see below).

    **The lease**: sent every poll this function runs, regardless of
    either request above."""
    limits = flight_control_limits(
        ON_GROUND_AGL_THRESHOLD_M,
        runner.aircraft_config.type_name if runner.aircraft_config else None,
    )

    if crew_console.flight_mode() == "overlay":
        crew_console.flight_control_transition = None
        crew_console.flight_control_goal_transition = None
        crew_console.pending_take_says = None
        crew_console.pending_release_says = None
        # A mode-1 command's own readback was staged (`handle_command`) but
        # the mode flipped to overlay before this poll's send ran, so the
        # request above it was just dropped unsent, never queued as a
        # `PendingFlightReadback`: speak the one fixed "not ready" line for
        # it now rather than leaking the staged lines into a later,
        # unrelated dispatch.
        dropped_lines = crew_console.take_pending_flight_readback_lines()
        if dropped_lines is not None:
            crew_console.speak_flight_authority_decision(
                FlightAuthorityDecision(says="Unable, not ready.", urgent=False),
                now_sim,
            )

    transition = crew_console.flight_control_transition
    if transition is not None:
        crew_console.flight_control_transition = None
        seq = _next_command_seq(runner)
        until = now_sim + FLIGHT_REQUEST_ACCEPT_WINDOW_S
        try:
            aircraft_client.write_flight(epoch, seq, until, transition, {})
        except AircraftLayerError:
            logger.warning(
                "flight %s write failed (continuing)", transition, exc_info=True
            )
        if transition == "take":
            says = crew_console.pending_take_says or "I have controls."
            crew_console.pending_take_says = None
            crew_console.flight_pending_take = PendingTake(
                seq=seq, says=says, sent_at_sim=now_sim
            )
        elif transition == "release":
            # The `take` branch above, mirrored: "You have controls." waits
            # for this release's own ack rather than being spoken the
            # instant `release_controls` queued the request.
            release_says = crew_console.pending_release_says or "You have controls."
            crew_console.pending_release_says = None
            crew_console.flight_pending_release = PendingTake(
                seq=seq, says=release_says, sent_at_sim=now_sim
            )

    goal_request = crew_console.flight_control_goal_transition
    if goal_request is not None:
        crew_console.flight_control_goal_transition = None
        seq = _next_command_seq(runner)
        until = now_sim + FLIGHT_REQUEST_ACCEPT_WINDOW_S
        fields = goal_request_fields(goal_request)
        try:
            aircraft_client.write_flight(epoch, seq, until, "set", fields)
        except AircraftLayerError:
            logger.warning("flight set write failed (continuing)", exc_info=True)
        # Wait for Lua: the rule's own readback (`config/rules/flight.lua`'s
        # `say(...)` calls, already computed and staged by
        # `handle_command`) speaks only once `fd_acks` accepts this exact
        # `seq` -- `drain_flight_control`/`resolve_pending_flight_readbacks`.
        readback_lines = crew_console.take_pending_flight_readback_lines()
        if readback_lines:
            crew_console.pending_flight_readbacks.append(
                PendingFlightReadback(
                    seq=seq, lines=tuple(readback_lines), sent_at_sim=now_sim
                )
            )

    # Compose/send/relay the terrain grid before the lease it rides on.
    # Never raises on its own (every failure degrades to `""`, "nothing to
    # relay").
    terrain_relay = _compose_and_relay_terrain(runner, aircraft_client, now_sim)

    # The lease. Sent every poll this function runs.
    try:
        aircraft_client.write_flight_lease(epoch, limits, terrain_relay)
    except AircraftLayerError:
        logger.warning("flight-lease write failed (continuing)", exc_info=True)


def _check_for_new_mission(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    mission_memory: MissionMemory,
    aircraft_client: AircraftLayerClient,
    world_model_dir: Path | None = None,
    trace_sink: DetectionTraceCollector | None = None,
    forest_occlusion: bool = False,
    fired_on_tracker: FiredOnTracker | None = None,
    lost_contact_tracker: LostContactTracker | None = None,
    rule_runtime: RuleRuntime | None = None,
    audio_client: AudioAdapterClient | None = None,
    speech_worker: SpeechWorker | None = None,
    own_weapon_object_names: frozenset[str] = frozenset(),
    own_weapon_tracker: OwnWeaponTracker | None = None,
    mission_reading_client: MissionInterpreterClient | None = None,
) -> bool:
    """Poll `GET /mission_start/latest` and, if its `sequence` has moved
    since the last poll, reset belief/mission memory via
    `_reset_mission_state`, then re-resolve the theatre/store via
    `_maybe_switch_theatre`. Returns whether a reset was performed this
    call -- callers use this to decide whether to re-roll per-run log files
    too (`_reroll_run_logs`).

    `fired_on_tracker`/`lost_contact_tracker`/`speech_worker` are passed
    straight through to `_reset_mission_state` -- see that function's own
    docstring for why they default to `None` and what leaving any of them
    out would silently break.

    **A genuine reset also arms `runner.pending_mission_start_fire`/
    `pending_mission_start_in_air_check`**, with `mission_start_fresh_
    sample_baseline_t_sim` set to whatever `last_t_sim` held immediately
    before the reset -- `_run_crew_text_poll_loop`'s poll block is what
    actually fires `EffectorTrigger.MISSION_START`/`MISSION_START_IN_AIR`,
    once it has a ownship sample it trusts is not the previous mission's
    stale cached one -- or, if no such sample arrives before
    `MISSION_START_RESOLVE_FALLBACK_S` elapses, once that bounded fallback
    fires instead (dropping the in-air classification rather than guessing
    it from a stale sample; see that poll block's own comment). Not done
    here: this function has no ownship sample of its own to decide
    freshness or airborne-ness from.

    **Resets nothing for an event already present at the first check**
    (body-layer started mid-mission: the collector already holds that
    mission's event) -- `runner.last_mission_start_sequence is None` is this
    function's own signal for "never checked before," distinct from
    "sequence 0 was seen"; the process just started with clean state, so
    there is nothing to reset, and firing the mission-start triggers then
    would throw switches mid-flight. **It does adopt that event's theatre**,
    via `_maybe_switch_theatre` -- the event is the live mission's, and
    `--world-model-dir` alone has no other source for one.

    **A start push that appears after the collector reported none fires**
    (`runner.mission_start_absent_seen`). In the usual launch order,
    body-layer starts first and the first mission must fire `mission-start`/
    `mission-start-in-air` too, not only a restart. That path resolves the
    theatre like any other mission start. A recovered first event adopts
    the already-running mission even if the collector previously reported
    none. With an established sequence, recovery follows the normal
    sequence comparison.

    **`runner.last_mission_start_sequence` is re-assigned *after*
    `_reset_mission_state` returns, not before.** That field is not in
    `ConsolePerceptionRunner.reset_for_new_mission`'s preserved-field list
    (deliberately -- it is per-mission state, same as every other field
    that resets), so a reset wipes it back to `None`; assigning it here
    afterward is what leaves it holding the sequence just processed rather
    than looking like "never checked" for the very next poll.

    **`world_model_dir`/`trace_sink`/`forest_occlusion` default to no-op
    values** (`None`/`None`/`False`) so a test calling this with the
    four-argument shape is unaffected -- `_maybe_switch_theatre` itself is
    the only thing that reads them, and it is only ever invoked below,
    after a reset actually fires.

    **`mission_reading_client`** defaults to `None`, a true no-op --
    `_maybe_start_mission_briefing` is only ever invoked below, at the
    same two adoption points `_maybe_switch_theatre` has, and is itself a
    no-op when this is `None`.

    A transport failure degrades to "skip this poll, try again next
    cycle," never stops the poll loop -- same posture as every other
    aircraft-layer call in this file's poll loops (e.g. `post_look_
    direction`'s own try/except).

    **An unreachable collector is skipped silently, not logged here.**
    This is the one aircraft-layer call that runs *before* `run_once()`
    in the poll loop, so with the collector down a traceback here would
    print every poll -- the exact spew `ConnectionReporter` exists to
    prevent. `run_once()`'s own telemetry read hits the same dead host a
    moment later and reports the transition once ("aircraft layer
    disconnected"), so a second message here would only repeat it.
    Anything that is *not* a connection loss (`_is_connection_loss`:
    invalid JSON, a defect of ours) keeps its traceback."""
    try:
        event = aircraft_client.get_mission_start_latest()
    except AircraftLayerError as exc:
        if not _is_connection_loss(exc):
            logger.warning("mission-start poll failed (continuing)", exc_info=True)
        return False
    if event is None:
        if runner.last_mission_start_sequence is None:
            runner.mission_start_absent_seen = True
        return False

    sequence = event.get("sequence")
    if isinstance(sequence, bool) or not isinstance(sequence, int):
        logger.warning("mission-start event missing/invalid 'sequence': %r", event)
        return False

    raw_receipt = event.get("received_wall_clock_s")
    receipt = (
        float(raw_receipt)
        if isinstance(raw_receipt, (int, float))
        and not isinstance(raw_receipt, bool)
        and 0 < raw_receipt < math.inf
        else None
    )
    previously_received = runner.last_mission_start_receipt
    if runner.last_mission_start_sequence is None and (
        not runner.mission_start_absent_seen or event.get("recovered") is True
    ):
        runner.last_mission_start_sequence = sequence
        runner.last_mission_start_receipt = receipt
        # No reset (the process has just started with clean state), but
        # the latest event's theatre is still the live mission's own --
        # adopt it now rather than waiting for the next mission (re)start.
        # This is how `--world-model-dir` alone gets its first store, and
        # how an initial theatre given on the command line (`--theatre`)
        # is corrected if DCS disagrees.
        _maybe_switch_theatre(
            runner,
            crew_console,
            event.get("theatre"),
            world_model_dir,
            trace_sink=trace_sink,
            forest_occlusion=forest_occlusion,
            own_weapon_object_names=own_weapon_object_names,
        )
        # Same reasoning as the theatre adoption just above: QNH is the live
        # mission's own fact too, learned at this same first-event-adopted
        # moment.
        _maybe_start_altimeter_qnh_sync(
            runner, event.get("qnh"), event.get("atmosphere_type")
        )
        # Same reasoning as the two calls just above: the briefing state's
        # own "mission start, adopt this key" transition happens at this
        # same first-event-adopted moment too. `runner.briefing_state` here
        # is still the process-start default (nothing has reset it yet).
        # `adopted=True` -- this is the adopted-first-event call site, so a
        # cold classification must never request a full MI run.
        _maybe_start_mission_briefing(
            runner,
            crew_console,
            runner.briefing_state,
            event,
            mission_reading_client,
            adopted=True,
        )
        return False
    if (
        sequence == runner.last_mission_start_sequence
        and receipt == previously_received
    ):
        return False

    logger.info(
        "mission (re)start detected (sequence %s -> %s) -- resetting belief/mission memory",
        runner.last_mission_start_sequence,
        sequence,
    )
    # Captured *before* `_reset_mission_state` wipes `last_t_sim` back to
    # `None` (it is not in `reset_for_new_mission`'s preserved-field list)
    # -- `_run_crew_text_poll_loop`'s poll block uses this as the baseline
    # to recognise the first post-restart ownship sample that is actually
    # fresh, not the previous mission's last cached one (explore-notes,
    # "Two new triggers: mission start").
    pre_reset_t_sim = runner.last_t_sim
    pre_reset_clock = runner.light_level_last_clock
    # Captured for the same reason as `pre_reset_t_sim` above:
    # `_reset_mission_state` below wipes `runner.briefing_state` back to its
    # declared default before `_maybe_start_mission_briefing` ever runs, so
    # whatever key/phase was active a moment ago (needed to decide whether
    # an in-flight MI run under the *old* key must be cancelled) must be
    # read now, not after.
    pre_reset_briefing_state = runner.briefing_state
    _reset_mission_state(
        runner,
        crew_console,
        mission_memory,
        fired_on_tracker,
        lost_contact_tracker,
        speech_worker,
        own_weapon_tracker,
    )
    _maybe_switch_theatre(
        runner,
        crew_console,
        event.get("theatre"),
        world_model_dir,
        trace_sink=trace_sink,
        forest_occlusion=forest_occlusion,
        own_weapon_object_names=own_weapon_object_names,
    )
    # Same reasoning as the theatre switch just above: QNH is the live
    # mission's own fact too, learned at this same genuine-reset moment.
    # `_reset_mission_state` has already cleared `runner.altimeter_qnh_sync`
    # back to `None` (not in `reset_for_new_mission`'s preserved-field
    # list); this call arms this mission's own run.
    _maybe_start_altimeter_qnh_sync(
        runner, event.get("qnh"), event.get("atmosphere_type")
    )
    # Same reasoning as the two calls just above: the briefing state's own
    # "mission start, adopt this key" transition (and, if the previous
    # mission's own run was still `"running"` under a *different* key,
    # cancelling it) happens at this same genuine-reset moment.
    # `pre_reset_briefing_state`, not `runner.briefing_state` (already
    # wiped by `_reset_mission_state` above) -- see that capture's own
    # comment. `adopted=False` -- this is a genuine mission (re)start, so a
    # cold classification is free to request a full run (the no-full-run
    # rule applies only to the adopted-first-event case above).
    _maybe_start_mission_briefing(
        runner,
        crew_console,
        pre_reset_briefing_state,
        event,
        mission_reading_client,
        adopted=False,
    )
    # Rule files reload at mission restart, so the pilot's edit-and-retry
    # loop needs no body-layer restart. Reloads from disk, re-arms
    # `action_file_error_pending` from the fresh load's own failures (a
    # reload's own failure set is what matters, not a stale one), then
    # re-pushes to the adapter -- `_push_rules` may OR the flag true again
    # if the adapter rejects something the reload itself did not catch
    # (its collision check).
    if rule_runtime is not None:
        rule_runtime.rule_set = _load_rules(
            rule_runtime.rules_dir,
            rule_runtime.sandbox,
            rule_runtime.ctx,
            debug_log=rule_runtime.rule_set.debug_log,
        )
        if crew_console is not None:
            crew_console.action_file_error_pending = bool(
                rule_runtime.rule_set.failures
            )
            crew_console.set_enabled_rule_ids(
                frozenset(rule_runtime.rule_set.rules),
                _rule_categories(rule_runtime.rule_set),
                _rule_patterns(rule_runtime.rule_set),
            )
        if audio_client is not None and crew_console is not None:
            _push_rules(rule_runtime, audio_client, crew_console)
    # Assigned explicitly after the reset, same pattern as `runner.
    # last_mission_start_sequence` just below -- `reset_for_new_mission`'s
    # re-run `__init__` has already put all three back to their declared
    # defaults (False/False/None), which would otherwise leave this
    # mission (re)start with no record that `MISSION_START`/
    # `MISSION_START_IN_AIR` are still owed.
    runner.pending_mission_start_fire = True
    runner.pending_mission_start_in_air_check = True
    runner.mission_start_fresh_sample_baseline_t_sim = pre_reset_t_sim
    runner.mission_start_clock_baseline = pre_reset_clock
    # Starts the bounded-fallback clock the resolving block below checks
    # against `MISSION_START_RESOLVE_FALLBACK_S` -- see that field's own
    # docstring for why this is wall-clock time, not a poll count.
    runner.mission_start_resolving_since_wall = time.monotonic()
    runner.last_mission_start_sequence = sequence
    runner.last_mission_start_receipt = receipt
    return True


def _reroll_run_logs(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole | None,
    mission_memory: MissionMemory,
    *,
    trace_writer: DetectionTraceWriter | None,
    belief_truth_writer: BeliefTruthLogWriter | None,
    detection_trace_base: Path | None,
    belief_truth_log_base: Path | None,
    speech_log_base: Path | None,
    group_trace_base: Path | None,
    mission_memory_base: Path | None,
    slew_trace_writer: SightTraceWriter | None = None,
    slew_trace_base: Path | None = None,
    expected_area_log_base: Path | None = None,
    when: float | None = None,
) -> tuple[
    DetectionTraceWriter | None, BeliefTruthLogWriter | None, SightTraceWriter | None
]:
    """Logs roll per mission, not per marker line in whatever log
    happened to be open: called once from the poll loop, immediately after
    `_check_for_new_mission` reports it performed a reset, re-stamps every
    per-run log that is actually enabled to a fresh filename
    (`run_log_paths.per_run_log_path`, the same mechanism `main()`'s own CLI
    boundary applies once at process start) and re-wires every writer this
    poll loop and `CrewConsole`/`ConsolePerceptionRunner` hold onto,
    including the closures that captured one by value.

    **The `*_base` paths are each log's pre-stamp path**, i.e. what
    `main()` resolved (default/`~`-expansion applied) *before* calling
    `_per_run_log_paths`/`_resolve_group_trace_log_path`/`_resolve_
    mission_memory_log_path` -- re-stamping the *already-stamped* path
    `main()` passed into the poll loop as this log's working filename
    would double-stamp it (`trace-20261019-120000-20261019-130500.jsonl`),
    so the caller threads the pre-stamp base through separately rather
    than this function trying to strip a stamp back off. `None` means that
    log was never enabled at all -- this function's own no-op for it,
    mirroring `_per_run_log_paths`'s `None`-passes-through convention.

    **Four distinct re-wiring shapes, enumerated because each is a
    different trap, not because the count matters:**

    - `trace_writer`/`belief_truth_writer` hold an **open file handle**
      (`DetectionTraceWriter`/`BeliefTruthLogWriter.__init__` both
      `open(..., "a")` once) -- closed here before the replacement is
      constructed, the only two of the five per-run logs that need this
      (`GroupTraceLogWriter`/`SpeechLogWriter`/`MissionMemoryLogWriter`
      each `open(..., "a")` fresh per write, so simply constructing a new
      instance pointed at the new path is enough -- no handle to leak).
    - **`belief_truth_writer` is also captured by value inside a closure**
      (`_speech_log_sink(belief_truth_writer, runner)`, built once at poll-
      loop startup and assigned to `crew_console.speech_log_sink`) --
      rerolling the local variable alone would leave that closure writing
      to the *old*, now-closed file forever. Re-building the closure over
      the new writer is this function's job, not an incidental extra step;
      missed, this would be a silent write-to-closed-file failure with no
      exception (the `OSError` guard inside `write_speech`'s own try/except
      would simply disable belief-truth logging for the rest of the sortie
      the first time anything tried to speak).
    - `runner.group_trace_sink`, `runner.expected_area_log_sink` and
      `crew_console.transcript_log` are **plain fields read fresh every
      call** (no closure capturing the writer by value anywhere else), so
      reassigning them here is the whole of the fix.
    - `mission_memory._sink` is the one case `_reset_mission_state` itself
      already touches -- `MissionMemory.reset_for_new_mission` preserves
      the *old* sink across the belief reset (its own docstring: "the one
      field that must survive"), and this function's job is to immediately
      overwrite that just-restored old sink with a new one pointed at the
      new file, which only makes sense once a reset has actually happened
      (this function is never called otherwise).

    `crew_console` is `Optional`: a caller with no `CrewConsole` has no
    `speech_log_sink`/`transcript_log` to re-wire, so `None` skips
    `_reroll_one`'s `speech-log` branch entirely, same "None is a no-op"
    shape as `_reset_mission_state`'s own `crew_console` handling.
    `main()`'s own poll loop always has a real `CrewConsole`.

    `slew_trace_writer`/`slew_trace_base` are the same "open file handle,
    close before replacing" shape `trace_writer` is.

    A directory that has since become unwritable degrades that one log to
    "stop writing it for the rest of this mission" with a line on stderr
    -- mirrors `_per_run_log_paths`'s own startup-time degrade policy
    (never crash the sortie over a log)."""
    stamp_at = time.time() if when is None else when

    def _reroll_one(base: Path | None, label: str) -> Path | None:
        if base is None:
            return None
        stamped = per_run_log_path(base, stamp_at)
        try:
            stamped.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(
                f"{label}: could not create log directory {stamped.parent} "
                f"({exc}); keeping the previous sortie's log open",
                file=sys.stderr,
            )
            return None
        print(f"{label}: writing {stamped} (mission restart)", file=sys.stderr)
        return stamped

    new_detection_trace = _reroll_one(detection_trace_base, "detection-trace")
    if new_detection_trace is not None:
        if trace_writer is not None:
            trace_writer.close()
        trace_writer = DetectionTraceWriter(new_detection_trace)

    new_belief_truth_log = _reroll_one(belief_truth_log_base, "belief-truth-log")
    if new_belief_truth_log is not None:
        if belief_truth_writer is not None:
            belief_truth_writer.close()
        belief_truth_writer = BeliefTruthLogWriter(new_belief_truth_log)
        if crew_console is not None:
            crew_console.speech_log_sink = _speech_log_sink(belief_truth_writer, runner)
            crew_console.playback_log_sink = belief_truth_writer.write_playback

    new_speech_log = _reroll_one(speech_log_base, "speech-log")
    if new_speech_log is not None and crew_console is not None:
        crew_console.transcript_log = SpeechLogWriter(new_speech_log).write

    new_group_trace = _reroll_one(group_trace_base, "group-trace")
    if new_group_trace is not None:
        runner.group_trace_sink = GroupTraceLogWriter(new_group_trace).write

    new_expected_area_log = _reroll_one(expected_area_log_base, "expected-area-log")
    if new_expected_area_log is not None:
        runner.expected_area_log_sink = ExpectedAreaLogWriter(
            new_expected_area_log
        ).write

    new_mission_memory = _reroll_one(mission_memory_base, "mission-memory")
    if new_mission_memory is not None:
        mission_memory.set_sink(MissionMemoryLogWriter(new_mission_memory).write)

    new_slew_trace = _reroll_one(slew_trace_base, "slew-trace")
    if new_slew_trace is not None:
        if slew_trace_writer is not None:
            slew_trace_writer.close()
        slew_trace_writer = SightTraceWriter(new_slew_trace)

    return trace_writer, belief_truth_writer, slew_trace_writer


def _snail_letter(value: str) -> str | None:
    """`mark.snail`'s `letter1`/`letter2` as one upper-case A-Z letter,
    else `None`. The spoken spelling-alphabet word is mapped onto its
    letter by audio-adapter's `<name:IRSA>` named word set
    (`rule_patterns.NAMED_WORD_SETS`), so a rule passes `s.letter1`
    straight through; a rule may equally pass a literal letter."""
    letter = value.strip().upper()
    if len(letter) == 1 and "A" <= letter <= "Z":
        return letter
    return None


def _mark_now_sim(runner: ConsolePerceptionRunner) -> float:
    """The `now_sim` every `mark.*` closure below writes its entry
    under -- `runner.last_t_sim`, read live, same posture
    `_request_effector_write` already has for the identical problem
    (`main()`'s own docstring on that closure): these actions run on the
    REPL/brain/voice-dispatch thread, not the poll thread, and have no
    `now_sim` of their own passed down through the Lua call (`mark.
    here()` and friends take no Lua-visible arguments that could carry
    it). `0.0` before the first successful poll -- the same defensive
    fallback `_request_effector_write`'s own `last_t_sim is None` guard
    exists for, just folded into a shared value here since every mark
    closure needs it."""
    return runner.last_t_sim if runner.last_t_sim is not None else 0.0


def _mark_position_xz(memory: MissionMemory, index: int) -> tuple[float, float] | None:
    """Mark `index`'s position `(x, z)` -- its latest entry -- or `None`.
    Shared by the mark actions and "<compass> of mark N"."""
    for entry in reversed(memory.entries):
        if entry.kind == "mark":
            assert isinstance(entry.payload, MarkPayload)
            if entry.payload.index == index and entry.pos is not None:
                return entry.pos.x, entry.pos.z
    return None


def _mark_ops_fn(
    memory: MissionMemory,
    runner: ConsolePerceptionRunner,
    console: CrewConsole,
) -> MarkActionOps:
    """Builds `ActionContext.mark_ops` -- the closures
    `rules.actions.MARK_ACTIONS` calls, over the live
    `MissionMemory`/`ConsolePerceptionRunner` this poll thread owns, "read
    live, never capture" (`runner.enrichment`/`runner.theatre` can change
    under a mission restart/theatre switch; this console's own
    `ptt_release_wall` changes every dispatch)."""

    def _ptt_ownship_xz() -> tuple[float, float] | None:
        """Ownship where he was at PTT release, else live; `None` before
        the first poll."""
        if runner.enrichment is None:
            return None
        release_wall = console.ptt_release_wall
        sample = (
            ownship_at_or_before(runner.ownship_history, release_wall)
            if release_wall is not None
            else None
        )
        if sample is not None:
            return sample
        return runner.enrichment.ownship.x, runner.enrichment.ownship.z

    def here() -> dict[str, object]:
        position = _ptt_ownship_xz()
        if position is None or runner.theatre is None:
            return {"ok": False, "reason": "NOT_READY"}
        x, z = position
        entry = marks.mark_here(
            memory,
            x,
            z,
            _mark_now_sim(runner),
            theatre=runner.theatre,
            phase=None,
            enrichment=runner.enrichment,
        )
        assert isinstance(entry.payload, MarkPayload)
        queue_mark_elevation(runner, entry)
        return {"ok": True, "index": entry.payload.index}

    def _write_target(contact_id: str) -> dict[str, object]:
        if runner.theatre is None:
            return {"ok": False, "reason": "NOT_READY"}
        entry = marks.mark_target(
            memory,
            runner.store,
            contact_id,
            _mark_now_sim(runner),
            theatre=runner.theatre,
            phase=None,
            enrichment=runner.enrichment,
        )
        if entry is None:
            return {"ok": False, "reason": "NO_SUCH_CONTACT"}
        assert isinstance(entry.payload, MarkPayload)
        queue_mark_elevation(runner, entry)
        return {"ok": True, "index": entry.payload.index}

    def target() -> dict[str, object]:
        contact_id = console.mark_target_contact_id()
        if contact_id is None:
            return {"ok": False, "reason": "NO_SUCH_CONTACT"}
        return _write_target(contact_id)

    def target_referent(descriptor: str | None, clock: int | None) -> dict[str, object]:
        contact_id = console.mark_referent_target_id(
            _mark_now_sim(runner), descriptor, clock
        )
        if contact_id is None:
            return {"ok": False, "reason": "NO_REFERENT"}
        return _write_target(contact_id)

    def exists(index: int) -> dict[str, object]:
        found = False
        for entry in reversed(memory.entries):
            if entry.kind == "mark":
                assert isinstance(entry.payload, MarkPayload)
                if entry.payload.index == index:
                    found = True
                    break
        return {"ok": True, "found": found}

    def from_here(bearing_deg: int, distance_m: int) -> dict[str, object]:
        position = _ptt_ownship_xz()
        if position is None:
            return {"ok": False, "reason": "NOT_READY"}
        if runner.world_model_conn is None or runner.theatre is None:
            return {"ok": False, "reason": "OFF_MAP"}
        region = load_only_region(runner.world_model_conn)
        if region is None:
            return {"ok": False, "reason": "OFF_MAP"}
        origin_x, origin_z = position
        result = offset_from_mark(
            origin_x,
            origin_z,
            float(bearing_deg),
            float(distance_m),
            runner.theatre,
            region,
        )
        if result is None:
            return {"ok": False, "reason": "OFF_MAP"}
        return _write_location_mark(*result, None, "offset")

    def snail(letter1_in: str, letter2_in: str, digits: str) -> dict[str, object]:
        letter1 = _snail_letter(letter1_in)
        letter2 = _snail_letter(letter2_in)
        if (
            letter1 is None
            or letter2 is None
            or runner.enrichment is None
            or runner.world_model_conn is None
            or runner.theatre is None
        ):
            return {"ok": False, "reason": "NOT_ON_MAP"}
        region = load_only_region(runner.world_model_conn)
        if region is None:
            return {"ok": False, "reason": "NOT_ON_MAP"}
        result = resolve_snail(
            runner.theatre,
            letter1,
            letter2,
            digits,
            runner.enrichment.ownship.x,
            runner.enrichment.ownship.z,
            region,
        )
        if result is None:
            return {"ok": False, "reason": "NOT_ON_MAP"}
        x, z = result
        entry = marks.mark_snail(
            memory,
            x,
            z,
            _mark_now_sim(runner),
            theatre=runner.theatre,
            phase=None,
            enrichment=runner.enrichment,
        )
        assert isinstance(entry.payload, MarkPayload)
        queue_mark_elevation(runner, entry)
        return {"ok": True, "index": entry.payload.index}

    def _write_location_mark(
        x: float, z: float, label: str | None, anchor: Literal["rule", "offset"]
    ) -> dict[str, object]:
        write = marks.mark_offset if anchor == "offset" else marks.mark_point
        entry = write(
            memory,
            x,
            z,
            _mark_now_sim(runner),
            theatre=runner.theatre,
            enrichment=runner.enrichment,
            label=label,
        )
        assert isinstance(entry.payload, MarkPayload)
        queue_mark_elevation(runner, entry)
        return {"ok": True, "index": entry.payload.index}

    def _add_location(
        x: float, z: float, label: str | None, anchor: Literal["rule", "offset"]
    ) -> dict[str, object]:
        if runner.world_model_conn is None or runner.theatre is None:
            return {
                "ok": False,
                "reason": "OFF_MAP" if anchor == "offset" else "NOT_READY",
            }
        region = load_only_region(runner.world_model_conn)
        if region is None or not point_in_built_region(x, z, region):
            return {"ok": False, "reason": "OFF_MAP"}
        return _write_location_mark(x, z, label, anchor)

    def add(x: int, z: int, label: str | None) -> dict[str, object]:
        return _add_location(float(x), float(z), label, "rule")

    def add_offset(x: float, z: float, label: str | None) -> dict[str, object]:
        return _add_location(x, z, label, "offset")

    def get(index: int) -> dict[str, object]:
        # Newest first: a mark that has received its DCS ground height is
        # a replacement entry with the same index.
        for entry in reversed(memory.entries):
            if (
                entry.kind == "mark"
                and isinstance(entry.payload, MarkPayload)
                and entry.payload.index == index
                and entry.pos is not None
            ):
                return {
                    "ok": True,
                    "found": True,
                    "index": index,
                    "x": entry.pos.x,
                    "z": entry.pos.z,
                    "altitude": entry.pos.y,
                    "label": entry.payload.label,
                    "anchor": entry.payload.anchor,
                }
        return {"ok": True, "found": False}

    def count() -> dict[str, object]:
        indices = {
            entry.payload.index
            for entry in memory.entries
            if entry.kind == "mark" and isinstance(entry.payload, MarkPayload)
        }
        return {"ok": True, "count": len(indices)}

    return MarkActionOps(
        here=here,
        target=target,
        target_referent=target_referent,
        exists=exists,
        from_here=from_here,
        snail=snail,
        add=add,
        add_offset=add_offset,
        get=get,
        count=count,
    )


def _bind_mark_radio(
    ctx: ActionContext,
    runner: ConsolePerceptionRunner,
    console: CrewConsole,
    mark_radio: MarkRadio,
) -> None:
    def own_callsign() -> str | None:
        reading = runner.mission_reading
        artifact = reading.compact_artifact if reading is not None else None
        tagged = artifact.get("briefing_facts") if artifact is not None else None
        facts = tagged.get("value") if isinstance(tagged, Mapping) else None
        name = facts.get("own_callsign") if isinstance(facts, Mapping) else None
        return name if isinstance(name, str) else None

    def address(recipient: str) -> dict[str, object]:
        return mark_radio.address(
            runner.last_mission_start_sequence, recipient, own_callsign()
        )

    def transmit(speech: str, index: int, snail: str, recipient: str) -> str | None:
        send, error = mark_radio.prepare(
            runner.last_mission_start_sequence,
            index,
            snail,
            recipient,
            own_callsign(),
            speech,
        )
        if send is None:
            return error
        if not console.stage_mark_send(send):
            return "Unable, radio unavailable."
        return None

    ctx.radio_mark_address = address
    ctx.radio_transmit_mark = transmit


def _fly_to_location(
    runner: ConsolePerceptionRunner,
    console: CrewConsole,
    x: float,
    z: float,
    label: str,
) -> dict[str, object]:
    enrichment = runner.enrichment
    if enrichment is None:
        return {"ok": False, "reason": "NOT_READY"}
    return console.fly_to_location(
        (x, z), enrichment.ownship, _mark_now_sim(runner), label
    )


def _waypoint_ops_fn(runner: ConsolePerceptionRunner) -> WaypointActionOps:
    """Builds `ActionContext.waypoint_ops` -- read-only closures over
    `runner.waypoints`, read live on every call (the list is replaced by
    MI's Send and cleared at every mission start). No write closure exists:
    only MI sets waypoints."""

    def get(index: int) -> dict[str, object]:
        waypoint = runner.waypoints.get(index)
        if waypoint is None:
            return {"ok": True, "found": False}
        return {
            "ok": True,
            "found": True,
            "index": waypoint.index,
            "x": waypoint.x,
            "z": waypoint.z,
            # DCS ground height under the waypoint -- the height a look
            # aims at. The planned flight altitude is its own field.
            "altitude": waypoint.ground_y,
            "label": waypoint.label,
            "planned_altitude_m": waypoint.altitude_m,
            "planned_altitude_ref": waypoint.altitude_ref,
            "speed_mps": waypoint.speed_mps,
            "tot": waypoint.tot,
            "notes": waypoint.notes,
            "action": waypoint.action,
        }

    def count() -> dict[str, object]:
        return {"ok": True, "count": runner.waypoints.count()}

    return WaypointActionOps(get=get, count=count)


#: Bounds the place-handle cache `_brain_tool_fns` keeps across turns:
#: static world features, so clearing it only costs a re-lookup.
_BRAIN_PLACE_CACHE_MAX: Final[int] = 256


def _brain_tool_fns(
    memory: MissionMemory, runner: ConsolePerceptionRunner
) -> tuple[
    Callable[[str, dict[str, object], float], ToolObservation],
    Callable[[str, float], str | None],
]:
    """Builds `CrewConsole.run_brain_tool` (execute an already-validated
    tool call) and `CrewConsole.render_brain_ref` (speak one `say` ref,
    plan D8). `belief.tool_api.ToolContext` is built fresh **every call**,
    reading `runner.store`/`runner.enrichment` live (a captured reference
    would go stale the first time `run_once` rebuilds `enrichment`); only
    the place-handle cache persists, so a place found in one round
    resolves in a later round and when the answer is spoken."""
    places: dict[str, GeoPosition] = {}
    place_names: dict[str, str] = {}

    def context(now_sim: float) -> ToolContext:
        if len(places) > _BRAIN_PLACE_CACHE_MAX:
            places.clear()
            place_names.clear()
        return ToolContext(
            store=runner.store,
            enrichment=runner.enrichment,
            memory=memory,
            now_sim=now_sim,
            place_positions=places,
            place_names=place_names,
            waypoints=runner.waypoints.snapshot()[1],
            tasks=runner.tasks,
        )

    def run_brain_tool(
        tool_name: str, args: dict[str, object], now_sim: float
    ) -> ToolObservation:
        tool = BRAIN_TOOLS_BY_NAME.get(tool_name)
        if tool is None:
            return ToolObservation(summary=f"no such tool {tool_name!r}")
        return tool.invoke(context(now_sim), args)

    def render_brain_ref(ref: str, now_sim: float) -> str | None:
        return render_ref(context(now_sim), ref)

    return run_brain_tool, render_brain_ref


def _lookup_memory_entry_fn(
    memory: MissionMemory,
) -> Callable[[str], dict[str, object] | None]:
    """Builds `CrewConsole.lookup_memory_entry_fn` -- the `memory(refs)`
    answer final needs the entry's own raw position to re-render
    bearing/range against *current* ownship, which `belief.tool_api`'s
    compact `ToolObservation` text (cached from the tool-call round) does
    not carry. `"MARK_<index>"`/`"MEM_<seq>"` are exactly the two handle
    shapes `belief.tool_api._memory_entry_handle` mints -- a handle
    neither pattern matches (never minted by this process) returns
    `None`, same as an index/seq that no longer exists."""

    def lookup(handle: str) -> dict[str, object] | None:
        if handle.startswith("MARK_"):
            try:
                index = int(handle[len("MARK_") :])
            except ValueError:
                return None
            # Newest first: a mark that has received its DCS ground height
            # is a replacement entry with the same index (`marks.
            # add_mark_elevation`); the original it struck is history.
            for entry in reversed(memory.entries):
                if (
                    entry.kind == "mark"
                    and isinstance(entry.payload, MarkPayload)
                    and entry.payload.index == index
                ):
                    return mission_memory_query.entry_to_dict(entry, memory.struck_by)
            return None
        if handle.startswith("MEM_"):
            try:
                seq = int(handle[len("MEM_") :])
            except ValueError:
                return None
            for entry in memory.entries:
                if entry.seq == seq:
                    return mission_memory_query.entry_to_dict(entry, memory.struck_by)
            return None
        return None

    return lookup


#: A union slot's own tagged-table value (`speed_target`'s `{"kind":
#: "max"}` / `{"kind": "number", "value": N}`, `audio-adapter`'s
#: `rule_patterns._consume_speed_target`) never carries more than two
#: keys; this is generous headroom over that, not a tight fit -- bounding
#: an external process's own wire shape, never Petrovich's behaviour, so
#: a plain literal rather than a `tuning.*` declaration.
_MAX_SLOT_DICT_KEYS: Final[int] = 4


def _is_bounded_slot_dict(value: object) -> bool:
    """One level deep, `str` keys, `int`/`str` (`bool` excluded) values,
    at most `_MAX_SLOT_DICT_KEYS` keys -- exactly the tagged-table shape
    a union slot (`speed_target`, and the planned `direction`/`origin`)
    resolves to, never an arbitrary dict wholesale. `audio-adapter` is a
    separate process over this project's own named threat surfaces (a
    compromised dependency, or a malfunctioning process); bounding
    depth/shape at this validation boundary, rather than trusting the
    sender to keep producing only the tagged-table shape, is the cheaper
    place to hold the invariant."""
    if not isinstance(value, dict) or len(value) > _MAX_SLOT_DICT_KEYS:
        return False
    for key, inner in value.items():
        if not isinstance(key, str):
            return False
        if not isinstance(inner, (int, str)) or isinstance(inner, bool):
            return False
    return True


def _is_valid_slot_value(value: object) -> bool:
    """A scalar (`int`/`str`, `bool` excluded) or a union slot's own
    bounded tagged table (`_is_bounded_slot_dict`) -- anything else (an
    unbounded or nested dict, a list, ...) is rejected exactly like a
    malformed scalar value already was."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, str)):
        return True
    return _is_bounded_slot_dict(value)


#: Wire bounds for `partial`/`continuations` -- far above what a real
#: command produces; a row past them is treated as malformed.
_REPAIR_MAX_ITEMS = 64
_REPAIR_MAX_TEXT = 64


def _short_str(value: object) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= _REPAIR_MAX_TEXT:
        return value
    return None


def _str_tuple(
    value: object, max_items: int = _REPAIR_MAX_ITEMS
) -> tuple[str, ...] | None:
    if not isinstance(value, list) or len(value) > max_items:
        return None
    items = tuple(_short_str(item) for item in value)
    if any(item is None for item in items):
        return None
    return tuple(item for item in items if item is not None)


def _scalar_slots(value: object) -> dict[str, int | str] | None:
    """Repair slots: `int`/`str` only (no held command carries a union
    slot), bounded keys and text."""
    if not isinstance(value, dict) or len(value) > _REPAIR_MAX_ITEMS:
        return None
    slots: dict[str, int | str] = {}
    for key, inner in value.items():
        if _short_str(key) is None or isinstance(inner, bool):
            return None
        if not isinstance(inner, (int, str)) or (
            isinstance(inner, str) and _short_str(inner) is None
        ):
            return None
        slots[key] = inner
    return slots


def _parse_partial(raw: object) -> voice_repair.Partial | None:
    """A malformed `partial` is dropped (the transcript is still handled as
    if none came), never trusted in part."""
    if not isinstance(raw, dict):
        return None
    rule = _short_str(raw.get("rule"))
    holdable = raw.get("holdable")
    missing = _str_tuple(raw.get("missing"))
    held = _scalar_slots(raw.get("held"))
    label = _short_str(raw.get("label"))
    garbled = _str_tuple(raw.get("garbled", []))
    lead_raw = raw.get("lead")
    if (
        rule is None
        or not isinstance(holdable, bool)
        or not missing
        or held is None
        or label is None
        or garbled is None
        or not isinstance(lead_raw, list)
        or len(lead_raw) > _REPAIR_MAX_ITEMS
    ):
        return None
    lead: list[voice_repair.LeadItem] = []
    for item in lead_raw:
        if not isinstance(item, dict):
            return None
        kind = item.get("kind")
        text = _short_str(item.get("text"))
        if (
            not isinstance(kind, str)
            or not voice_repair.is_lead_kind(kind)
            or text is None
        ):
            return None
        if kind in ("number", "metres") and not text.isdigit():
            return None
        lead.append(voice_repair.LeadItem(kind=kind, text=text))  # type: ignore[arg-type]
    return voice_repair.Partial(
        rule=rule,
        holdable=holdable,
        missing=missing,
        held=held,
        label=label,
        lead=tuple(lead),
        garbled=garbled,
    )


def _parse_continuations(raw: object) -> tuple[voice_repair.Continuation, ...]:
    """Malformed entries are skipped one by one; `ratio` must be finite and
    in 0..1 (the boundary-float rule)."""
    if not isinstance(raw, list):
        return ()
    found: list[voice_repair.Continuation] = []
    for item in raw[:_REPAIR_MAX_ITEMS]:
        if not isinstance(item, dict):
            continue
        rule = _short_str(item.get("rule"))
        slots = _scalar_slots(item.get("slots"))
        covers = _str_tuple(item.get("covers"))
        ratio = item.get("ratio")
        if (
            rule is None
            or slots is None
            or not covers
            or not isinstance(ratio, (int, float))
            or isinstance(ratio, bool)
            or not math.isfinite(ratio)
            or not 0.0 <= ratio <= 1.0
        ):
            continue
        found.append(
            voice_repair.Continuation(
                rule=rule, slots=slots, covers=covers, ratio=float(ratio)
            )
        )
    return tuple(found)


def _parse_alternatives(raw: object) -> tuple[voice_clarify.Alternative, ...]:
    """All or nothing: a "which one?" over a partly malformed list could
    offer a command that was never tied."""
    if not isinstance(raw, list) or not 2 <= len(raw) <= voice_clarify.MAX_ALTERNATIVES:
        return ()
    found: list[voice_clarify.Alternative] = []
    for item in raw:
        if not isinstance(item, dict):
            return ()
        token = _short_str(item.get("token"))
        slots = _scalar_slots(item.get("slots"))
        word = _short_str(item.get("word"))
        if token is None or slots is None or word is None:
            return ()
        found.append(voice_clarify.Alternative(token=token, slots=slots, word=word))
    return tuple(found)


def _warm_brain_when_due(
    runner: ConsolePerceptionRunner, crew_console: CrewConsole
) -> None:
    """Warm the brain's shared Qwen once a take-off has happened **and** the
    mission interpreter is done with its own model
    (`plans/brain-tool-calls/plan.md` D7, U7): whichever comes second
    triggers it. User: *"Load small model on take off. MI is not needed
    after that."* An air start warms at once instead (`_warm_brain_now`,
    U8)."""
    if not runner.brain_warm_pending:
        return
    if runner.briefing_state.phase in MI_BUSY_PHASES:
        return
    runner.brain_warm_pending = False
    _warm_brain_now(crew_console)


def _warm_brain_now(crew_console: CrewConsole) -> None:
    """Ask brain-layer for the representative warm-up. Only the HTTP client
    has a model behind it; the stand-ins have nothing to load."""
    if isinstance(crew_console.brain_client, BrainLayerClient):
        crew_console.brain_client.warm_up(crew_console.brain_warm_up_payload())


def _parse_pick_candidates(raw: object) -> tuple[template_pick.PickCandidate, ...]:
    """All or nothing: a pick over a partly malformed list could act on a
    line nobody offered. A candidate's `partial` must parse too, or the
    whole list is dropped (an unheard value would otherwise read as
    heard)."""
    if (
        not isinstance(raw, list)
        or not 1 <= len(raw) <= template_pick.MAX_PICK_CANDIDATES
    ):
        return ()
    found: list[template_pick.PickCandidate] = []
    ids: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            return ()
        cid = _short_str(item.get("id"))
        line = item.get("line")
        token = _short_str(item.get("token"))
        slots = item.get("slots")
        if (
            cid is None
            or cid in ids
            or token is None
            or not isinstance(line, str)
            or not 0 < len(line) <= template_pick.MAX_LINE_CHARS
            or not isinstance(slots, dict)
            or len(slots) > _REPAIR_MAX_ITEMS
            or not all(
                isinstance(k, str) and _is_valid_slot_value(v) for k, v in slots.items()
            )
        ):
            return ()
        partial: voice_repair.Partial | None = None
        if "partial" in item:
            partial = _parse_partial(item["partial"])
            if partial is None:
                return ()
        ids.add(cid)
        found.append(
            template_pick.PickCandidate(
                id=cid, line=line, token=token, slots=dict(slots), partial=partial
            )
        )
    return tuple(found)


def _repair_kwargs(item: dict[str, Any]) -> dict[str, Any]:
    """The voice-repair and tie-question optional `handle_transcript`
    arguments, passed only when the row carries them -- the same "only when
    present" the adapter applies on the wire."""
    kwargs: dict[str, Any] = {}
    partial = _parse_partial(item.get("partial"))
    if partial is not None:
        kwargs["partial"] = partial
    continuations = _parse_continuations(item.get("continuations"))
    if continuations:
        kwargs["continuations"] = continuations
    match_step = item.get("match_step")
    if isinstance(match_step, str) and match_step in voice_clarify.MATCH_STEPS:
        kwargs["match_step"] = match_step
    alternatives = _parse_alternatives(item.get("alternatives"))
    if alternatives:
        kwargs["alternatives"] = alternatives
    pick_candidates = _parse_pick_candidates(item.get("pick_candidates"))
    if pick_candidates:
        kwargs["pick_candidates"] = pick_candidates
    return kwargs


def _poll_transcripts(
    audio_client: AudioAdapterClient, crew_console: CrewConsole, now_sim: float
) -> str | None:
    """Drains pending recognised-speech transcripts and dispatches each
    through `CrewConsole.handle_transcript`. Wrapped in its own
    `try`/`except AudioAdapterError` (log-and-continue), so one failed
    poll never stops the loop.

    Each item is validated field-by-field against `transcript_queue.
    TranscriptEvent.to_dict`'s shape before dispatch -- a malformed/partial
    item (a schema mismatch, not an expected runtime state) is skipped
    rather than raising. `t_wall` (wall-clock time the adapter recognised
    the clip) is intentionally not threaded into `handle_transcript` --
    `now_sim` is this poll's own DCS sim time, the same clock every other
    dispatch path in this loop uses. `slots` is threaded straight through,
    `None` allowed -- populated only for tokens that take a parsed slot.
    A slot value is either a scalar or a union slot's own bounded tagged
    table (`_is_valid_slot_value`); anything else drops the whole item.

    `correlation_id` is threaded through the same way, `None` allowed (an
    older capture process, or a direct `curl`, never supplied one).

    `addressed` is additive -- a missing key (an older `audio-adapter`)
    reads as `False` via `item.get("addressed", False)`, same posture as
    `correlation_id`'s own `None` default, not a schema-mismatch skip.

    A failed/successful poll reports through
    `crew_console.audio_adapter_reporter` (the same instance `CrewConsole.
    _print`'s push path reports through) instead of logging a full
    traceback every failed poll -- `audio-adapter` unreachable is the
    default-path case (speech is unconditional), not a rare opt-in
    failure, so an `exc_info=True` posture would flood the log the moment
    a sortie starts before `audio-adapter` does. `None` (every test that
    doesn't wire one) falls back to logging a traceback.

    **Returns the poll's own `X-Rules-Version` header**, or `None` on a
    failed poll (the caller may retry a push either way -- see
    `audio_client.get_transcripts`'s own docstring on the header's
    meaning) -- the caller compares it against `RuleRuntime.adapter_
    accepted_version` to decide whether to re-push the current rule set.

    Every poll reports Petrovich's current modes (`rules.gates.
    active_modes`, `[[BL-B175]]`), so the adapter's whisper prompt follows
    a handover within one poll."""
    try:
        transcripts, rules_version = audio_client.get_transcripts(
            modes=active_modes(crew_console.current_crew_state())
        )
    except AudioAdapterError as exc:
        if crew_console.audio_adapter_reporter is not None:
            crew_console.audio_adapter_reporter.report_failure(exc)
        else:
            logger.warning("transcript poll failed (continuing)", exc_info=True)
        return None
    if crew_console.audio_adapter_reporter is not None:
        crew_console.audio_adapter_reporter.report_success()
    _dispatch_transcripts(transcripts, crew_console, now_sim)
    return rules_version


def _dispatch_transcripts(
    transcripts: Sequence[dict[str, Any]],
    crew_console: CrewConsole,
    now_sim: float,
) -> None:
    """Validates and dispatches recognised transcripts, polled
    (`_poll_transcripts`) or pushed (`[[AA-B10]]`, `AudioEventInbox.
    drain_transcripts`) alike -- see `_poll_transcripts` for the field
    rules."""
    for item in transcripts:
        transcript = item.get("transcript")
        confidence = item.get("confidence")
        token = item.get("token")
        match_ratio = item.get("match_ratio")
        verb_anchored = item.get("verb_anchored")
        ambiguous = item.get("ambiguous")
        slots_raw = item.get("slots")
        correlation_id_raw = item.get("correlation_id")
        addressed_raw = item.get("addressed", False)
        # Additive: an older `audio-adapter` (or a clip posted with no
        # release timestamp) simply omits it, same `None`-allowed posture
        # as `correlation_id` above.
        ptt_release_wall_raw = item.get("t_ptt_release_wall")
        if not isinstance(transcript, str):
            continue
        if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
            continue
        if token is not None and not isinstance(token, str):
            continue
        if not isinstance(match_ratio, (int, float)) or isinstance(match_ratio, bool):
            continue
        if not isinstance(verb_anchored, bool):
            continue
        if not isinstance(ambiguous, bool):
            continue
        if correlation_id_raw is not None and not isinstance(correlation_id_raw, str):
            continue
        if not isinstance(addressed_raw, bool):
            continue
        if ptt_release_wall_raw is not None and (
            not isinstance(ptt_release_wall_raw, (int, float))
            or isinstance(ptt_release_wall_raw, bool)
            or not math.isfinite(ptt_release_wall_raw)
        ):
            continue
        # User: *"use 'close enough'. Timestamp of the transmission, etc. If
        # it's a few seconds off, that's ok."* The exact PTT-release
        # timestamp (`t_ptt_release_wall`) is used when the capture process
        # supplied one; otherwise this falls back to `t_wall` --
        # recognition-receipt time, the closest thing to "the transmission"
        # every real transcript always carries -- rather than skipping the
        # ring-buffer lookup entirely. A few seconds' difference between
        # release and recognition-receipt is the accepted error, not a
        # defect.
        t_wall_raw = item.get("t_wall")
        t_wall_fallback = (
            float(t_wall_raw)
            if isinstance(t_wall_raw, (int, float))
            and not isinstance(t_wall_raw, bool)
            and math.isfinite(t_wall_raw)
            else None
        )
        ptt_release_wall = (
            float(ptt_release_wall_raw)
            if ptt_release_wall_raw is not None
            else t_wall_fallback
        )
        slots: dict[str, int | str] | None = None
        if slots_raw is not None:
            # A dict value is admitted, but only in `_is_bounded_slot_dict`'s
            # own narrow shape -- an unbounded/nested dict is rejected exactly
            # like any other malformed value, not passed through wholesale.
            # Without it every union slot (`set_speed`'s `speed_target`)
            # would drop the whole transcript: "speed max" would do nothing
            # and say nothing.
            if not isinstance(slots_raw, dict) or not all(
                _is_valid_slot_value(value) for value in slots_raw.values()
            ):
                continue
            slots = slots_raw
        if item.get("channel", "ics") == "radio":
            # `[[WB-4]]`: a radio call is for the wingmen, never Petrovich.
            addressee = item.get("radio_addressee")
            if not valid_radio_addressee(addressee):
                continue
            logger.info('radio -> "%s", confidence %.2f', transcript, float(confidence))
            if crew_console.radio_rule_runner is None:
                logger.info("radio: simulated radio is disabled, dropped")
            elif crew_console.radio_rule_runner(
                transcript, token, ambiguous, slots, addressee
            ):
                crew_console.action_file_error_pending = True
            continue
        # Every incoming player utterance, in the normal log, always on --
        # `--speech-log` stays the full per-utterance record; this is the
        # line you read live. Here rather than in `CrewConsole.
        # handle_transcript` because only this module's logger is
        # configured to show INFO (`_configure_logger_for_main`).
        logger.info('-> "%s", confidence %.2f', transcript, float(confidence))
        crew_console.handle_transcript(
            transcript,
            float(confidence),
            token,
            float(match_ratio),
            verb_anchored,
            ambiguous,
            now_sim,
            slots=slots,
            correlation_id=correlation_id_raw,
            addressed=addressed_raw,
            ptt_release_wall=ptt_release_wall,
            **_repair_kwargs(item),
        )


#: How often an unconfirmed `watch_args` install is re-sent -- a transport
#: retry, not Petrovich behaviour, so a plain literal rather than a
#: tunable. Chosen so a lost first datagram recovers well inside
#: `belief.effector_engine.EFFECTOR_CONDITION_READBACK_WAIT_S` (5.0 s
#: default) -- see that tunable's own "cross-key coupling" comment if
#: lowering it.
WATCH_ARGS_RESEND_S: Final[float] = 2.0

#: How long the continuous feed may go unconfirmed before the one-per-
#: mission "is Export.lua current?" WARNING fires.
WATCH_ARGS_UNCONFIRMED_WARN_S: Final[float] = 10.0


def watch_id_for(args: Sequence[int]) -> str:
    """Content-derived id for a watched-arg set -- the first 12 hex digits
    of `sha1` over the sorted, comma-joined arg list. Not a counter: a
    restarted body-layer sending id 1 again could name a *different* set
    than the one `Export.lua` still has installed under that id if a
    sequence/`polled.toml` edit happened in between; a content hash means
    the same set always gets the same id, which is the property the
    confirmation check (`watch_args_due`) needs."""
    text = ",".join(str(a) for a in sorted(args))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def watch_args_due(
    latest: Mapping[str, object] | None,
    desired_id: str,
    last_sent_sim: float | None,
    now_sim: float,
) -> bool:
    """`True` when the continuous feed's own install should be (re)sent
    this poll: due when not confirmed (`latest` is `None`, or its own
    `"watch_id"` does not match `desired_id`) **and** (`last_sent_sim` is
    `None` -- never sent yet -- **or** at least `WATCH_ARGS_RESEND_S`
    sim-seconds have passed since the last send). A matching `watch_id` is
    never due, regardless of `last_sent_sim`."""
    confirmed = latest is not None and latest.get("watch_id") == desired_id
    if confirmed:
        return False
    return last_sent_sim is None or now_sim - last_sent_sim >= WATCH_ARGS_RESEND_S


def _load_effector_config(
    config_dir: Path = DEFAULT_RULES_DIR,
) -> tuple[
    dict[str, dict[str, EffectorDef]],
    bool,
    dict[str, PolledSet],
]:
    """Load each aircraft's registry and polled args, reporting invalid entries."""
    registries_by_aircraft = load_registries_by_aircraft(config_dir)

    banner_lines: list[str] = []
    for aircraft_dir_name_, (_, reg_errors) in sorted(registries_by_aircraft.items()):
        for err in reg_errors:
            where = f" {err.name!r}" if err.name is not None else ""
            banner_lines.append(
                f"registry[{aircraft_dir_name_}] ({err.scope}{where}): {err.reason}"
            )

    registries_only = {
        name: registry for name, (registry, _) in registries_by_aircraft.items()
    }
    polled_by_aircraft: dict[str, PolledSet] = {}
    polled_warnings: list[str] = []
    for dir_name, registry in sorted(registries_only.items()):
        equipment = equipment_in_dir(config_dir / dir_name)
        required: dict[int, str] = (
            dict(REQUIRED_POLLED_ARGS) if EQUIPMENT_9K113 in equipment else {}
        )
        # BL-B183: the mode-1 hold reads its switches and SAU lamps from the same feed.
        if EQUIPMENT_FLIGHT_MODE1 in equipment:
            for arg, reason in mode1_hold_polled_args(registry).items():
                required.setdefault(arg, reason)
        polled, polled_errors, dir_warnings = load_polled_config(
            config_dir / dir_name / "polled.toml", registry, required
        )
        polled_by_aircraft[dir_name] = polled
        polled_warnings.extend(f"[{dir_name}] {w}" for w in dir_warnings)
        for perr in polled_errors:
            where = f" {perr.name!r}" if perr.name is not None else ""
            banner_lines.append(
                f"polled[{dir_name}] ({perr.scope}{where}): {perr.reason}"
            )

    if banner_lines:
        banner = "\n".join(
            [
                "=" * 78,
                (
                    "EFFECTOR CONFIG ERROR -- one or more registry/polled "
                    "files failed to load."
                ),
                "Petrobrain will continue, but some functionality may not work.",
                *banner_lines,
                "=" * 78,
            ]
        )
        print(banner, file=sys.stderr)
        for line in banner_lines:
            logger.error("effector config: %s", line)

    # `EffectorDef.unverified`, surfaced here, once, at startup, so "this
    # write is not confirmed against a live sortie" (e.g. `cplr_distr`) is
    # visible without reading the curated TOML.
    unverified_names = sorted(
        f"{dir_name}:{name}"
        for dir_name, registry in registries_only.items()
        for name, entry in registry.items()
        if entry.unverified
    )
    if unverified_names:
        logger.info(
            "effector config: %d unverified effector(s), not confirmed "
            "against a live sortie: %s",
            len(unverified_names),
            ", ".join(unverified_names),
        )
    for warning_text in polled_warnings:
        logger.warning("effector config: %s", warning_text)
    for dir_name, polled in polled_by_aircraft.items():
        logger.info(
            "%s: polling %d args: %s",
            dir_name,
            len(polled.args),
            ", ".join(f"{polled.names[a]}({a})" for a in polled.args),
        )
    return registries_only, bool(banner_lines), polled_by_aircraft


@dataclass
class RuleRuntime:
    """Bundles what `main()` builds once and the poll loop reaches on every
    mission (re)start/version-mismatch re-push: the one shared
    `RuleSandbox`, the `ActionContext` every action wrapper closed over at
    rule-load time, the directory rules load from, and the current
    `RuleSet`. `rule_set` is reassigned (never mutated in place) on every
    reload -- `_load_rules` always returns a fresh one.

    `adapter_accepted_version` is `None` until the first successful
    `_push_rules` call; compared against each poll's own `X-Rules-Version`
    header to detect an adapter restart or a prior failed push."""

    sandbox: RuleSandbox
    ctx: ActionContext
    rules_dir: Path
    rule_set: RuleSet
    adapter_accepted_version: str | None = None
    adapter_callsign_flights: tuple[str, ...] = ()


def _print_rule_banner(heading: str, lines: list[str]) -> None:
    """Same stderr-banner-plus-`logger.error`-per-line shape `_load_
    effector_config` uses for its own config errors -- one unmissable
    console block at the moment it happens, one `logger.error` per finding
    for anyone grepping the log afterward. A true no-op when `lines` is
    empty (the common case: no failures)."""
    if not lines:
        return
    banner = "\n".join(
        [
            "=" * 78,
            f"{heading} -- see config/rules/README.md.",
            "Petrobrain will continue, but some rule-based commands may not work.",
            *lines,
            "=" * 78,
        ]
    )
    print(banner, file=sys.stderr)
    for line in lines:
        logger.error("rules: %s", line)


def _load_rules(
    rules_dir: Path,
    sandbox: RuleSandbox,
    ctx: ActionContext,
    *,
    debug_log: bool = False,
) -> RuleSet:
    """Loads/reloads `rules_dir` (`RuleSet.load`), printing the same
    banner shape as every other config loader in this file for each
    `RuleLoadError` found -- a file-level failure (`rule_id is None`) or a
    duplicate-id failure alike."""
    rule_set = RuleSet.load(
        rules_dir,
        sandbox,
        ACTION_NAMESPACES,
        ctx,
        known_aircraft_types(),
        debug_log=debug_log,
    )
    lines = [
        f"{failure.file}"
        + (f" (rule {failure.rule_id!r})" if failure.rule_id is not None else "")
        + f": {failure.reason}"
        for failure in rule_set.failures
    ]
    _print_rule_banner("RULE LOAD ERROR", lines)
    return rule_set


def _rule_categories(rule_set: RuleSet) -> dict[str, str]:
    """`rule_id -> category` for every rule this load accepted -- the one
    place that reads `CompiledLuaRule.category`, so both
    `set_enabled_rule_ids` call sites below pass the same map on every
    call this reload makes, never a half-updated one."""
    return {rule.id: rule.category for rule in rule_set.rules.values()}


def _rule_patterns(rule_set: RuleSet) -> dict[str, tuple[str, ...]]:
    """`rule_id -> patterns`, for the brain catalogue
    (`belief.brain_commands`), passed beside `_rule_categories` on every
    `set_enabled_rule_ids` call."""
    return {rule.id: rule.patterns for rule in rule_set.rules.values()}


def _push_rules(
    rule_runtime: RuleRuntime,
    audio_client: AudioAdapterClient,
    crew_console: CrewConsole,
    callsign_flights: tuple[str, ...] = (),
) -> None:
    """`PUT /rules` -- pushes `rule_runtime.rule_set`'s full `(id,
    patterns, category)` set (the gate check itself never reads `category`
    back off the wire) with the current briefing callsign prefixes. It
    updates `rule_runtime.adapter_accepted_version` and
    `crew_console.enabled_rule_ids`/`rule_categories` (loaded cleanly
    **and** accepted) from the response, and -- if the adapter rejected
    anything (a collision, bad grammar, an unknown slot type) -- prints the
    same banner shape `_load_rules` does and sets
    `crew_console.action_file_error_pending` (an adapter-side rejection is
    still a rule-file failure, even though it is caught a step later than a
    Lua-level one).

    A transport failure (`AudioAdapterError`) is logged and left for the
    next poll's version-mismatch check to retry -- same "warn and keep
    trying" posture every other audio-adapter call in this file has."""
    version = rule_runtime.rule_set.version
    rules = rule_runtime.rule_set.ids_and_pattern_lists()
    try:
        if callsign_flights:
            flights_digest = hashlib.sha256(
                " ".join(callsign_flights).encode()
            ).hexdigest()
            result = audio_client.put_rules(
                f"{version}:{flights_digest}", rules, callsign_flights=callsign_flights
            )
        else:
            result = audio_client.put_rules(version, rules)
    except AudioAdapterError as exc:
        logger.warning("PUT /rules failed (will retry): %s", exc)
        return
    rule_runtime.adapter_accepted_version = result.version
    rule_runtime.adapter_callsign_flights = callsign_flights
    rejected_ids = {rule_id for rule_id, _ in result.rejected}
    crew_console.set_enabled_rule_ids(
        frozenset(rule_runtime.rule_set.rules) - rejected_ids,
        _rule_categories(rule_runtime.rule_set),
        _rule_patterns(rule_runtime.rule_set),
    )
    if result.rejected:
        lines = [f"{rule_id}: {reason}" for rule_id, reason in result.rejected]
        _print_rule_banner("RULE REJECTED BY ADAPTER", lines)
        crew_console.action_file_error_pending = True
    if result.warnings:
        _print_rule_banner("RULE DIGIT HAZARD (loaded)", list(result.warnings))
    if result.prompt_truncated:
        # The loaded rules' words overflow whisper's prompt budget even
        # after the adapter left out the IRSA alphabet, so whisper silently
        # loses these words' bias. Same loud posture as a rejected rule:
        # banner plus the spoken action-file error.
        _print_rule_banner(
            "WHISPER PROMPT OVER BUDGET -- whisper drops these words",
            [" ".join(result.prompt_truncated)],
        )
        crew_console.action_file_error_pending = True


def _apply_point_request_transition(
    optic_state: OpticState,
    transition: Literal["clear"] | BoundedSightLook,
) -> OpticState:
    """Apply `CrewConsole.point_request_transition` (supersession) to
    `optic_state.bounded_look`, the one field `CrewConsole` cannot reach
    directly.

    `look_started_sim` is reset only when the transition actually concerns
    the bounded-look clock -- a bounded look was running before this change
    or `transition` is a fresh `BoundedSightLook` starting one. It is
    **not** reset for a superseding token (`cancel_scan`, `select_target`,
    `engage`, ...) that fires while `bounded_look` was already `None`: that
    token still clears `bounded_look` (a true no-op) but must leave `look_
    started_sim` alone, because the same field also doubles as the sight's
    own per-target look clock (`optic_policy._decide_sighting`'s mid-look
    continuation check) and the idle 3-leg search cycle's per-leg clock
    (`optic_policy._idle_sight_search`'s own docstring). Resetting it
    unconditionally would silently abandon an unrelated, in-progress
    contact look -- its `pending_attempted_at_range_m` entry would then
    never be committed or cleared, locking that contact out of every future
    look until the next OBSERV off->on cycle."""
    new_bounded_look = None if transition == "clear" else transition
    reset_clock = optic_state.bounded_look is not None or new_bounded_look is not None
    return replace(
        optic_state,
        bounded_look=new_bounded_look,
        look_started_sim=(None if reset_clock else optic_state.look_started_sim),
    )


def _fire_owed_mission_start(runner: ConsolePerceptionRunner) -> None:
    """Fires an owed `MISSION_START` (then an owed `MISSION_START_IN_AIR`)
    once this mission's aircraft is latched and the mission clock runs --
    two different readings this mission (`[[BL-B184]]`: a rule at mission
    start reads the light; DCS starts paused on its briefing screen, and the
    clock does not run until the player starts the mission). Without a
    running clock after `MISSION_START_CLOCK_WAIT_S` of sim time it fires
    anyway, loudly: a missing Hook must not swallow the mission start."""
    if (
        not runner.mission_start_awaiting
        or runner.aircraft_config is None
        or runner.last_t_sim is None
    ):
        return
    if runner.light_level_clock_readings < 2:
        since = runner.mission_start_awaiting_since_t_sim
        if since is None or runner.last_t_sim - since < MISSION_START_CLOCK_WAIT_S:
            return
        logger.warning(
            "mission-start: mission clock not running after %.0f s of sim time "
            "-- firing without it (firing-events Hook missing?)",
            MISSION_START_CLOCK_WAIT_S,
        )
    runner.effector_state = fire_effector_trigger(
        runner.effector_state,
        EffectorTrigger.MISSION_START,
    )
    if runner.mission_start_in_air_owed:
        runner.effector_state = fire_effector_trigger(
            runner.effector_state,
            EffectorTrigger.MISSION_START_IN_AIR,
        )
    runner.mission_start_awaiting = False
    runner.mission_start_in_air_owed = False


# A concurrent speech dispatch must never inherit the poll thread's event.
_effector_trigger_origin: ContextVar[EffectorTrigger | None] = ContextVar(
    "effector_trigger_origin", default=None
)


def _bind_rule_cockpit_reads(
    ctx: ActionContext,
    effector_registries: Mapping[str, Mapping[str, EffectorDef]],
    polled_by_aircraft: Mapping[str, PolledSet],
) -> None:
    """Bind the rule readers to the current aircraft and its observed state."""

    def _read_rule_effector(name: str) -> str | None:
        aircraft = ctx.console.aircraft_config
        key = aircraft_dir_name(aircraft.type_name) if aircraft is not None else ""
        return ctx.console.cockpit_readback.read_switch(
            aircraft, effector_registries.get(key, {}), name
        )

    def _read_rule_indicator(name: str) -> bool | float | None:
        aircraft = ctx.console.aircraft_config
        key = aircraft_dir_name(aircraft.type_name) if aircraft is not None else ""
        polled = polled_by_aircraft.get(key)
        return ctx.console.cockpit_readback.read_indicator(
            aircraft, polled.indicators if polled is not None else {}, name
        )

    ctx.read_effector = _read_rule_effector
    ctx.read_indicator = _read_rule_indicator


def _make_rule_effector_table(
    specs: list[TableRowSpec],
    step_delay_s: float | None,
    label: str,
    registry: Mapping[str, EffectorDef],
) -> EffectorTable:
    rows: list[Row] = [
        WaitRow(spec) if isinstance(spec, float) else SwitchRow(*spec) for spec in specs
    ]
    return make_effector_table(
        rows, step_delay_s, label, registry, origin=_effector_trigger_origin.get()
    )


def _enqueue_mode1_hold(
    runner: ConsolePerceptionRunner,
    effector_registries: Mapping[str, Mapping[str, EffectorDef]],
    rows: list[Row],
    label: str,
) -> bool:
    """`[[BL-B183]]`: queues one mode-1 hold table on the effector engine, for an aircraft with
    `flight_mode1` whose registry has every switch the hold writes. Returns whether it queued."""
    if runner.last_t_sim is None or not runner.equipped(EQUIPMENT_FLIGHT_MODE1):
        return False
    registry = effector_registries.get(runner.flown_aircraft_dir() or "", {})
    if not mode1_hold_enabled(registry):
        return False
    table = make_effector_table(rows, 0.0, label, registry)
    runner.effector_state = enqueue_effector_table(
        runner.effector_state, table, runner.last_t_sim
    )
    runner.mode1_hold_last_busy_sim = runner.last_t_sim
    logger.info("mode 1 hold: queued %s (%d rows)", label, len(rows))
    return True


def _run_crew_text_poll_loop(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
    aircraft_client: AircraftLayerClient,
    theatre: str | None,
    world_model_db: Path | None,
    poll_interval_s: float,
    stop_event: threading.Event,
    speech_client: AudioAdapterClient | None = None,
    speech_input_enabled: bool = False,
    detection_trace_path: Path | None = None,
    eyesight_view: bool = False,
    eyesight_view_radius_m: float = EYESIGHT_DEFAULT_RADIUS_M,
    pov_view: bool = False,
    belief_truth_log_path: Path | None = None,
    forest_occlusion: bool = False,
    mission_memory_path: Path | None = None,
    world_model_dir: Path | None = None,
    detection_trace_base: Path | None = None,
    belief_truth_log_base: Path | None = None,
    speech_log_base: Path | None = None,
    group_trace_base: Path | None = None,
    mission_memory_base: Path | None = None,
    slew_trace_path: Path | None = None,
    slew_trace_base: Path | None = None,
    effector_registry: Mapping[str, Mapping[str, EffectorDef]] | None = None,
    polled_args: Mapping[str, Sequence[int]] | None = None,
    expected_area_log_base: Path | None = None,
    rule_runtime: RuleRuntime | None = None,
    mission_reading_client: MissionInterpreterClient | None = None,
    wingbrain_manager: WingbrainManager | None = None,
    radio_worker: RadioWorker | None = None,
    wingman_radio: WingmanRadio | None = None,
    wingman_replies: WingmanReplies | None = None,
    automatic_status: AutomaticStatus | None = None,
    contact_radio: ContactRadio | None = None,
    mark_radio: MarkRadio | None = None,
    recovery_radio: RecoveryRadio | None = None,
) -> None:
    """The crew session's background poll thread: opens `world_model_conn`
    and builds `runner.sources` here, on this thread (`sqlite3.Connection`s
    are thread-affine -- see the module docstring's thread-affinity note),
    then keeps calling `runner.run_once()` (which fills `runner.store` and
    updates `runner.last_t_sim`) until `stop_event` is set, plus one extra
    call per poll: `crew_console.drain_events` speaks whatever lifecycle
    events this poll's `tick()` newly surfaced. `speech_input_enabled`
    (always `True` in `main()`'s own wiring; the parameter stays for tests
    that want it off) polls `speech_client.get_transcripts()` via
    `_poll_transcripts` -- `speech_client` is non-`None` whenever `main()`
    builds this loop, but both are still checked so this function has no
    implicit dependency on how its caller constructs them.
    `detection_trace_path` (`--detection-trace`), `eyesight_view`/
    `eyesight_view_radius_m` (`--eyesight-view`), `pov_view`
    (`--pov-view`), `belief_truth_log_path` (`--belief-truth-log`), and
    `forest_occlusion` (`--forest-occlusion`) are each additive and default
    to a true no-op when unset. When both `eyesight_view` and `pov_view`
    are on, the poll block below splits one terminal's line budget between
    the two frames and prints them together in one clear-and-print cycle;
    either one alone gets the full budget.

    `world_model_dir`/`detection_trace_base`/`belief_truth_log_base`/
    `group_trace_base`/`mission_memory_base` are each log's pre-stamp
    path, threaded through so a mission (re)start can re-roll them to a
    fresh per-mission filename (`_reroll_run_logs`) -- `None` for a log
    that was never enabled. `speech_log_base` is the pre-stamp path for
    `--speech-log`, so a mission (re)start also re-rolls
    `crew_console.transcript_log` to a fresh per-mission speech log.
    `slew_trace_path`/`slew_trace_base` (`--slew-trace`) are the same
    shape, for the takeoff/power-up/OBSERV wiring this writer reads, which
    only runs on this loop. `expected_area_log_base` (`--expected-area-log`)
    is the same "pre-stamp path, threaded through for a mission-restart
    reroll" shape as `group_trace_base` -- its *initial* sink is set once at
    `main()`'s `ConsolePerceptionRunner` construction, not inside this
    function, the same split `group_trace_sink` has.

    `effector_registry` and `polled_args` hold the startup-loaded, per-aircraft
    switch registry and continuous arg set. An aircraft without a registry
    or polled args starts with neither cockpit writes nor a watch install.

    `rule_runtime` is `main()`'s own `RuleRuntime`, threaded through to
    `_check_for_new_mission` so a genuine mission (re)start reloads
    `config/rules/*.lua` and re-pushes to the adapter. `None` (a test
    harness) means no rule engine is wired -- `crew_console.
    enabled_rule_ids` then stays whatever `main()` set it to (empty, if
    `main()` never built one either).

    `mission_reading_client` is `None` unless `--mission-interpreter-url`
    was given -- a true no-op then, same posture as every other optional
    collaborator here: the poll block's own `advance_briefing_state` call
    is skipped entirely."""
    # Per aircraft directory (BL-18); the poll uses the latched aircraft's,
    # and nothing before the latch or for an aircraft without one.
    effector_registries: Mapping[str, Mapping[str, EffectorDef]] = (
        effector_registry if effector_registry is not None else {}
    )
    polled_by_aircraft: Mapping[str, Sequence[int]] = (
        polled_args if polled_args is not None else {}
    )
    trace_collector = (
        DetectionTraceCollector()
        if (
            detection_trace_path is not None
            or eyesight_view
            or pov_view
            or belief_truth_log_path is not None
            # `--slew-trace`'s `sight_fov` column reads this poll's records.
            or slew_trace_path is not None
        )
        else None
    )
    trace_writer = (
        DetectionTraceWriter(detection_trace_path)
        if detection_trace_path is not None
        else None
    )
    belief_truth_writer = (
        BeliefTruthLogWriter(belief_truth_log_path)
        if belief_truth_log_path is not None
        else None
    )
    if belief_truth_writer is not None:
        crew_console.speech_log_sink = _speech_log_sink(belief_truth_writer, runner)
        crew_console.playback_log_sink = belief_truth_writer.write_playback
    slew_trace_writer = (
        SightTraceWriter(slew_trace_path) if slew_trace_path is not None else None
    )
    mission_memory = MissionMemory()
    if mission_memory_path is not None:
        mission_memory.set_sink(MissionMemoryLogWriter(mission_memory_path).write)
    # The commanded-mark path's own `mark.*` actions reach
    # `crew_console`/`rule_runtime.ctx` on the REPL/brain/voice-dispatch
    # thread, not this poll thread -- both must write into the same
    # `MissionMemory` instance this poll thread builds, so
    # `ActionContext.mark_ops` is set here, once this function's own
    # `mission_memory`/`runner`/`crew_console` all exist, rather than at
    # `main()`'s own earlier `ActionContext` construction time (which runs
    # before this function, and therefore before this `mission_memory`
    # exists at all) -- "assign the field late, read it live".
    # `belief/crew_console.py` never imports `mission_memory` itself --
    # `_mark_ops_fn`'s closures are the entire seam. `rule_runtime is None`
    # only in a test harness that never wires rules at all -- a true no-op
    # then, same posture every other `rule_runtime`-gated line in this
    # function has.
    # "<compass> of mark N" reads mark positions directly.
    crew_console.mark_position = functools.partial(_mark_position_xz, mission_memory)
    if rule_runtime is not None:
        rule_runtime.ctx.mark_ops = _mark_ops_fn(mission_memory, runner, crew_console)
        if mark_radio is not None:
            _bind_mark_radio(rule_runtime.ctx, runner, crew_console, mark_radio)
        rule_runtime.ctx.waypoint_ops = _waypoint_ops_fn(runner)
        rule_runtime.ctx.fly_to_location = functools.partial(
            _fly_to_location, runner, crew_console
        )
    # Same seam, same reason: the brain's tool loop reaches `crew_console`
    # on the REPL/brain thread, and `belief.tool_api.ToolContext` needs a
    # live `MissionMemory` for `recall_memory` without `crew_console.py`
    # importing `mission_memory` itself.
    crew_console.run_brain_tool, crew_console.render_brain_ref = _brain_tool_fns(
        mission_memory, runner
    )
    crew_console.lookup_memory_entry_fn = _lookup_memory_entry_fn(mission_memory)
    fired_on_tracker = FiredOnTracker()
    lost_contact_tracker = LostContactTracker()
    # `[[BL-B67]]` -- loaded once at startup, next to every other
    # per-aircraft config this loop loads read-only
    # (`effector_registry`/`polled_args`, both
    # `main()`'s own doing). A bad/missing `atgm.toml` is never fatal
    # (`load_atgm_config`'s own docstring) -- `atgm_config` is always a
    # usable `AtgmConfig`, falling back to its own code defaults.
    # The 9K113 is the Mi-24P's alone (BL-18, U3): a component only one
    # aircraft has keeps its own data and is switched on or off whole.
    atgm_config, atgm_config_errors = load_atgm_config(
        default_atgm_config_path(aircraft_dir_name("Mi-24P"))
    )
    for atgm_config_error in atgm_config_errors:
        logger.warning("atgm.toml: %s", atgm_config_error)
    own_weapon_tracker = OwnWeaponTracker(
        guided_category=atgm_config.guided_category,
        guided_guidance=atgm_config.guided_guidance,
    )
    #: Mints a fresh ad hoc write id per `SelectStation` action, mirroring
    #: `main()`'s own `_next_ad_hoc_request_id` -- a plain counter, not a
    #: random id, since nothing here needs unguessability, only
    #: uniqueness within this process's lifetime.
    _next_atgm_request_id = itertools.count()
    petrobrain_announced_mission: int | None = None
    wingbrain_announced_mission: int | None = None
    if wingbrain_manager is None:
        wingbrain_manager = WingbrainManager(
            aircraft_client,
            theatre=lambda: runner.theatre,
            sightline_feeds=aircraft_client,
        )
    try:
        if theatre is not None and world_model_db is not None:
            world_model_conn = open_world_model(world_model_db)
            runner.sources = _build_sources(
                aircraft_client,
                theatre,
                world_model_conn,
                emit_mode="every_poll",
                trace_sink=trace_collector,
                forest_occlusion=forest_occlusion,
                own_weapon_object_names=atgm_config.own_weapon_object_names,
            )
            runner.world_model_conn = world_model_conn
            runner.theatre = theatre
            runner.world_model_store = (theatre, world_model_db)
        else:
            # `--world-model-dir` alone: no store until DCS reports the
            # theatre (see this function's docstring).
            runner.sources = []
            crew_console.refused = True
        live_los_warned = False
        connection = ConnectionReporter(logger)
        # Sleep to a deadline, not for a fixed interval after the work --
        # see `_wait_for_next_tick`.
        next_tick = time.monotonic() + poll_interval_s
        while not stop_event.is_set():
            # One log-and-continue guard around the whole poll body, not
            # just the HTTP call inside `_poll_transcripts` (it catches its
            # own transport errors and nothing else -- the `CrewConsole`
            # dispatch that follows is outside its `try`).
            #
            # **The failure this prevents is silent and costs a whole
            # sortie.** This runs on a daemon thread, so an exception
            # escaping here kills the thread without killing the process:
            # the REPL keeps accepting input, and perception, belief and
            # speech are simply dead from
            # that moment on, with a stderr traceback as the only symptom.
            # Nothing in the cockpit says so. A skipped poll, by contrast,
            # costs one cycle at the configured poll rate
            # (`_DEFAULT_POLL_INTERVAL_S`, 1.0 s) and the next one recovers.
            # That is this consumer's rate, not `Export.lua`'s five-hertz
            # producer rate; decay half-lives and cadence constants are
            # tuned against this one.
            try:
                # Detect a genuine DCS mission (re)start and reset
                # belief/mission memory before this poll's `run_once()`
                # ingests anything against stale state, including the real
                # `CrewConsole`. Re-resolve theatre and re-roll the per-run
                # logs only when a reset actually fired.
                if _check_for_new_mission(
                    runner,
                    crew_console,
                    mission_memory,
                    aircraft_client,
                    world_model_dir=world_model_dir,
                    trace_sink=trace_collector,
                    forest_occlusion=forest_occlusion,
                    fired_on_tracker=fired_on_tracker,
                    lost_contact_tracker=lost_contact_tracker,
                    rule_runtime=rule_runtime,
                    audio_client=speech_client,
                    speech_worker=crew_console.speech_worker,
                    own_weapon_object_names=atgm_config.own_weapon_object_names,
                    own_weapon_tracker=own_weapon_tracker,
                    mission_reading_client=mission_reading_client,
                ):
                    if radio_worker is not None:
                        radio_worker.poll(None, (), initial_frequency_hz=None)
                    if wingman_replies is not None:
                        wingman_replies.refresh(None, {})
                    if contact_radio is not None:
                        contact_radio.refresh(None, {})
                    if mark_radio is not None:
                        mark_radio.refresh(None, {}, None)
                    if recovery_radio is not None:
                        recovery_radio.refresh(None, None, {})
                    trace_writer, belief_truth_writer, slew_trace_writer = (
                        _reroll_run_logs(
                            runner,
                            crew_console,
                            mission_memory,
                            trace_writer=trace_writer,
                            belief_truth_writer=belief_truth_writer,
                            detection_trace_base=detection_trace_base,
                            belief_truth_log_base=belief_truth_log_base,
                            speech_log_base=speech_log_base,
                            group_trace_base=group_trace_base,
                            mission_memory_base=mission_memory_base,
                            slew_trace_writer=slew_trace_writer,
                            slew_trace_base=slew_trace_base,
                            expected_area_log_base=expected_area_log_base,
                        )
                    )
                mission = runner.last_mission_start_sequence
                # A recovered or already-running mission also needs a notice.
                if mission is not None and mission != petrobrain_announced_mission:
                    petrobrain_announced_mission = mission
                    _show_startup_message(aircraft_client, "Petrobrain active")
                # One call per poll, unconditional on whether a mission
                # (re)start fired this poll (the common case is "no," every
                # poll of an already-running mission). A true no-op while
                # no run is armed (`runner.altimeter_qnh_sync is None`) or
                # the armed run has already reached a terminal phase
                # (`advance_altimeter_qnh_sync`'s own inert-once-terminal
                # contract). No ownship sample is needed, so this runs
                # regardless of whether `runner.last_ownship_state` exists
                # yet -- unlike `EffectorTrigger.MISSION_START`, there is no
                # reason to wait for one. It does wait for the aircraft
                # (`latch_aircraft` keeps it only with the AI-pilot wheel):
                # the knob it turns is the Mi-24P's.
                if (
                    runner.altimeter_qnh_sync is not None
                    and runner.aircraft_config is not None
                ):
                    previous_qnh_sync_phase = runner.altimeter_qnh_sync.phase
                    runner.altimeter_qnh_sync = advance_altimeter_qnh_sync(
                        runner.altimeter_qnh_sync, aircraft_client, time.monotonic()
                    )
                    if (
                        previous_qnh_sync_phase == "running"
                        and runner.altimeter_qnh_sync.phase
                        in ("failed_no_response", "failed_timeout")
                    ):
                        crew_console.altimeter_qnh_failed_pending = True
                # Captured *before* `run_once` advances `runner.sight_head`
                # for this poll, the same "diff across `run_once`" shape
                # `was_on_ground` below uses for the takeoff edge. The
                # "Tracking." callout (after `drain_attack_run` below has
                # settled this poll's `atgm_run_state`) compares this
                # against the post-`run_once` value.
                sight_lock_seen_before_poll = _sight_lock_seen(
                    runner.sight_head, runner.atgm_run_state
                )
                # The *previous* poll's own `CrewState.has_controls` (no
                # optics while Petrovich flies), the same one-poll lag
                # `sight_lock_seen_before_poll` above accepts: this poll's
                # own flight-control dispatch (which could change it) has
                # not run yet.
                _crew_state_before_poll = crew_console.current_crew_state()
                runner.run_once(
                    flying=_crew_state_before_poll.has_controls,
                    seat=_crew_state_before_poll.seat,
                )
                # WB-2: start/stop wingbrains for the current mission, after
                # `run_once` so they tick with the current mission and clock. Own
                # guard: a wingbrain fault must never cost Petrovich's poll.
                if recovery_radio is not None:
                    recovery_radio.refresh(
                        mission,
                        runner.last_mission_start_receipt,
                        {
                            member.number: member
                            for member in wingbrain_manager.wingbrains
                        },
                    )
                try:
                    wingbrains_ready = wingbrain_manager.poll(
                        mission,
                        time.monotonic(),
                        runner.last_t_sim,
                        mission_receipt=runner.last_mission_start_receipt,
                    )
                except Exception:
                    logger.warning("wingbrain poll failed (continuing)", exc_info=True)
                else:
                    if wingbrains_ready and mission != wingbrain_announced_mission:
                        wingbrain_announced_mission = mission
                        numbers = sorted(
                            brain.number for brain in wingbrain_manager.wingbrains
                        )
                        _show_startup_message(
                            aircraft_client,
                            "Wingbrain active for " + ",".join(map(str, numbers)),
                        )
                members = {
                    wingman.number: wingman for wingman in wingbrain_manager.wingbrains
                }
                if recovery_radio is not None:
                    recovery_radio.refresh(
                        mission, runner.last_mission_start_receipt, members
                    )
                if radio_worker is not None and wingman_radio is not None:
                    if automatic_status is not None:
                        automatic_status.observe(
                            mission,
                            members,
                            {
                                number: wingbrain_manager.status_fields(member)
                                for number, member in members.items()
                            },
                            bingo_fuel_kg=runner.briefing_state.bingo_fuel_kg,
                        )
                    if wingman_replies is not None:
                        wingman_replies.refresh(mission, members)
                    initial_hz = runner.briefing_state.radio_preset_hz("R-863", 0)
                    aircraft = runner.aircraft_config
                    calls = radio_worker.poll(
                        mission,
                        tuple(sorted(members)),
                        initial_frequency_hz=initial_hz,
                        identities=members,
                        mission_receipt=runner.last_mission_start_receipt,
                        player_startup_hz=(
                            initial_hz
                            if aircraft is not None and aircraft.type_name == "Mi-24P"
                            else None
                        ),
                        simulated_flight=(
                            aircraft is not None
                            and aircraft.type_name
                            in (
                                "Mi-8MT",
                                "SA342M",
                                "SA342L",
                                "SA342Minigun",
                            )
                        ),
                    )
                    if contact_radio is not None:
                        contact_radio.refresh(mission, members)
                    if mark_radio is not None:
                        mark_radio.refresh(
                            mission, members, wingbrain_manager.player_number
                        )
                    for call in calls:
                        if isinstance(call, RadioRecoveryCall):
                            if recovery_radio is not None:
                                recovery_radio.receive(call)
                        elif wingman_radio.receive(call):
                            crew_console.action_file_error_pending = True
                # WB-4: the wingman triggers of that poll run their rules
                # here, after every wingbrain has ticked.
                for (
                    wingman_trigger,
                    wingman_number,
                ) in wingbrain_manager.take_triggers():
                    if crew_console.wingman_trigger_runner is None:
                        continue
                    petrovich_lines, wingman_error = (
                        crew_console.wingman_trigger_runner(
                            wingman_trigger, wingman_number
                        )
                    )
                    if petrovich_lines and runner.last_t_sim is not None:
                        crew_console.drain_effector_speech(
                            runner.last_t_sim, tuple(petrovich_lines)
                        )
                    if wingman_error:
                        crew_console.action_file_error_pending = True
                if recovery_radio is not None:
                    recovery_radio.poll()
                if contact_radio is not None:
                    contact_radio.poll()
                if mark_radio is not None:
                    mark_radio.poll()
                if wingman_replies is not None:
                    wingman_replies.poll()
                if automatic_status is not None:
                    automatic_status.poll()
                if runner.optic_state.point_clear_label is not None:
                    # A bounded `look <o'clock>`/`look <compass>` just
                    # completed `POINT_SWEEP_COUNT` traversals with nothing
                    # found. One-shot, cleared the same poll it is read
                    # (`OpticState.point_clear_label`'s own docstring), so
                    # `crew_console.pending_point_clear` never sees the same
                    # label twice.
                    crew_console.pending_point_clear = (
                        runner.optic_state.point_clear_label
                    )
                    runner.optic_state = replace(
                        runner.optic_state, point_clear_label=None
                    )
                # Kept past the clear below for `--slew-trace`'s `sight_fov`,
                # which is written later in this poll.
                poll_detection_records = (
                    list(trace_collector.records) if trace_collector is not None else []
                )
                if trace_collector is not None:
                    if eyesight_view or pov_view:
                        # Split one terminal's line budget in half when
                        # both views are on; either alone gets the whole
                        # budget (module docstring).
                        view_max_lines = _eyesight_max_lines()
                        if eyesight_view and pov_view:
                            view_max_lines //= 2
                        trace_snapshot = list(trace_collector.records)
                        frames = []
                        if eyesight_view:
                            eyesight_frame = _render_eyesight_frame(
                                runner,
                                trace_snapshot,
                                eyesight_view_radius_m,
                                max_lines=view_max_lines,
                            )
                            if eyesight_frame is not None:
                                frames.append(eyesight_frame)
                        if pov_view:
                            pov_frame = _render_pov_frame(
                                runner, trace_snapshot, max_lines=view_max_lines
                            )
                            if pov_frame is not None:
                                frames.append(pov_frame)
                        if frames:
                            _print_frames(frames)
                    if (
                        belief_truth_writer is not None
                        and runner.last_ownship_state is not None
                    ):
                        belief_truth_writer.write_poll(
                            trace_collector,
                            runner.store,
                            runner.last_ownship_state,
                            attack_run_target_contact_id=(
                                runner.attack_run_state.last_contact_id
                                if runner.attack_run_state is not None
                                else None
                            ),
                        )
                    if trace_writer is not None:
                        trace_writer.write_poll(trace_collector, runner.store)
                    else:
                        trace_collector.records.clear()
                live_los_warned = _warn_live_los_coverage_gap_once(
                    runner.sources, live_los_warned
                )
                if runner.last_t_sim is not None:
                    crew_console.enrichment = runner.enrichment
                    # Refresh `on_ground` every poll a real ownship state is
                    # available, same as `enrichment` above, so a look
                    # command dispatched this same poll (below) sees the
                    # current ground/air state rather than a one-shot latch
                    # from mission start.
                    if runner.last_ownship_state is not None:
                        # Captured *before* `on_ground` is reassigned below,
                        # so the comparison just after sees the transition
                        # rather than the new value twice.
                        was_on_ground = crew_console.on_ground
                        crew_console.on_ground = (
                            runner.last_ownship_state.alt_agl_m
                            <= ON_GROUND_AGL_THRESHOLD_M
                        )
                        # Refreshed every poll, same as `on_ground` above,
                        # so a `look <where>` dispatched this same poll
                        # (below) sees whether a run is currently *engaged*
                        # (`runner.attack_run_state is not None`, the same
                        # test `_active_gaze`'s own `attack_run_engaged`
                        # parameter uses), not merely selected.
                        crew_console.attack_run_engaged = (
                            runner.attack_run_state is not None
                        )
                        # Refreshed every poll, same as
                        # `on_ground`/`attack_run_engaged` above: the
                        # ack-timeout clock a synchronous Lua-action
                        # dispatch needs has no other way to reach a
                        # sim-time reading (`CrewConsole.poll_now_sim`'s
                        # own field docstring on why).
                        crew_console.poll_now_sim = runner.last_t_sim
                        # Refreshed every poll, so
                        # `drain_pending_point_request` can wait for the
                        # phase cycle actually reaching `SIGHTING` (not
                        # merely the power-up lamp, already checked
                        # synchronously by the OBSERV-on rule) without
                        # reaching into `runner.optic_state` itself.
                        crew_console.sight_phase_is_sighting = (
                            runner.optic_state.home_phase is OpticPhase.SIGHTING
                        )
                        # Gyros aligned, so a deferred look can start its
                        # sweeps.
                        crew_console.sight_aligned = runner.sight_head.mode == "free"
                        # Poll-block ordering: refresh readback -> takeoff
                        # edge fires -> transitions fire -> advance ->
                        # ready edge -> drain_config_error. "Refresh
                        # readback" fetches only the continuous feed
                        # (polled.toml ∪ REQUIRED_POLLED_ARGS) -- the
                        # engine's own one-shot reads (`advance_effectors`
                        # -> `client.read_args`) are not sourced from here
                        # at all.
                        try:
                            watched_args_latest = (
                                aircraft_client.get_watched_args_latest()
                            )
                        except AircraftLayerError:
                            watched_args_latest = None
                        if (
                            watched_args_latest is None
                            and not runner.watched_args_unavailable_warned
                        ):
                            logger.warning(
                                "watched-args feed unavailable -- collector "
                                "older than this body-layer?"
                            )
                            runner.watched_args_unavailable_warned = True
                        # A line for a different set is never used -- it
                        # may lack args this set needs, which would read
                        # as "unknown" piecemeal rather than the honest
                        # "unconfirmed" state.
                        desired_watch_args = tuple(
                            polled_by_aircraft.get(
                                runner.flown_aircraft_dir() or "", ()
                            )
                        )
                        desired_watch_id = watch_id_for(desired_watch_args)
                        watched_args_confirmed = (
                            watched_args_latest is not None
                            and watched_args_latest.get("watch_id") == desired_watch_id
                        )
                        readback_args = (
                            watched_args_latest.get("args")
                            if watched_args_confirmed
                            and watched_args_latest is not None
                            else None
                        )
                        if readback_args is not None and not isinstance(
                            readback_args, Mapping
                        ):
                            readback_args = None
                        if watch_args_due(
                            watched_args_latest,
                            desired_watch_id,
                            runner.watch_args_last_sent_sim,
                            runner.last_t_sim,
                        ):
                            try:
                                aircraft_client.set_watch_args(
                                    desired_watch_id, list(desired_watch_args)
                                )
                            except AircraftLayerError:
                                logger.debug("set_watch_args failed", exc_info=True)
                            runner.watch_args_last_sent_sim = runner.last_t_sim
                        if (
                            not watched_args_confirmed
                            and runner.watch_args_last_sent_sim is not None
                            and not runner.watch_args_unconfirmed_warned
                            and (
                                runner.last_t_sim - runner.watch_args_last_sent_sim
                                >= WATCH_ARGS_UNCONFIRMED_WARN_S
                            )
                        ):
                            logger.warning(
                                "Export.lua has not confirmed the watched-arg "
                                "set after %.0fs -- is the deployed Export.lua "
                                "current? (collector log: VERSION MISMATCH)",
                                WATCH_ARGS_UNCONFIRMED_WARN_S,
                            )
                            runner.watch_args_unconfirmed_warned = True
                        cockpit_aircraft = runner.aircraft_config
                        if cockpit_aircraft is not None:
                            crew_console.cockpit_readback = (
                                crew_console.cockpit_readback.update(
                                    cockpit_aircraft, desired_watch_args, readback_args
                                )
                            )
                        runner.guidance_unit_state = refresh_cockpit_switch_readback(
                            runner.guidance_unit_state,
                            readback_args,
                        )
                        # The collector's pushed "LAUNCH PERMITTED lit for
                        # its hold" (its arrival woke this poll). Drained on
                        # every aircraft so none is left over for another.
                        launch_events = (
                            crew_console.audio_events.drain_launch_authorized()
                            if crew_console.audio_events is not None
                            else []
                        )
                        if launch_events and runner.equipped(EQUIPMENT_9K113):
                            runner.guidance_unit_state, launch_authorized = (
                                launch_authorized_fires(
                                    runner.guidance_unit_state,
                                    launch_events,
                                    runner.last_t_sim,
                                )
                            )
                            if launch_authorized:
                                runner.effector_state = fire_effector_trigger(
                                    runner.effector_state,
                                    EffectorTrigger.LAUNCH_AUTHORIZED,
                                )
                        _resolve_command_reset(runner, crew_console, aircraft_client)
                        # `rules.gates`' own flight-category check reads
                        # this fresh every poll (`CrewConsole.
                        # current_crew_state`), never cached, same shape
                        # `parked_flight_state`/`flight_control_state`
                        # below have.
                        crew_console.commands_ready = runner.command_reset_confirmed
                        # Mode 2 (AI pilot wheel) -- same "every poll a
                        # real ownship state exists" placement as
                        # `guidance_unit_state` immediately above; a
                        # separate aircraft-layer read
                        # (`GET /ai_pilot_wheel/latest`), not derived from
                        # `readback_args`.
                        previous_seat = runner.parked_flight_state.player_seat
                        # Stage P3+P4's own launch-detection input --
                        # captured before this poll's refresh overwrites
                        # it, so `_apply_ai_pilot_wheel_goal` can compare
                        # "last poll's reading" against "this poll's".
                        previous_payload_counts = (
                            runner.parked_flight_state.payload_station_counts_last_seen
                        )
                        # Only on an aircraft with the AI-pilot wheel
                        # (BL-18); elsewhere the per-mission default stays:
                        # no seat reading, Petrovich in the copilot seat.
                        wheel_equipped = runner.equipped(EQUIPMENT_AI_PILOT_WHEEL)
                        try:
                            if wheel_equipped:
                                runner.parked_flight_state = (
                                    advance_parked_flight_state(
                                        runner.parked_flight_state, aircraft_client
                                    )
                                )
                        except AircraftLayerError:
                            logger.debug(
                                "ai-pilot-wheel readback failed", exc_info=True
                            )
                        crew_console.parked_flight_state = runner.parked_flight_state
                        # Held while the process-start reset above is
                        # unconfirmed -- `apw_goal_seq`/`apw_cbtm_seq`
                        # must never see a send from this process before
                        # Lua's own high-water marks have been cleared
                        # to match.
                        if runner.command_reset_confirmed and wheel_equipped:
                            _apply_ai_pilot_wheel_goal(
                                runner,
                                crew_console,
                                aircraft_client,
                                previous_payload_counts,
                            )
                            crew_console.drain_ai_pilot_wheel_speech(runner.last_t_sim)
                        # Mode 1 -- same "refresh, apply pending
                        # transitions, speak" shape as mode 2's three
                        # calls immediately above, operating on
                        # `crew_console.flight_control_state` directly
                        # (that class's own authoritative copy, unlike
                        # `parked_flight_state`'s mirror-of-`runner`
                        # shape -- see that field's own docstring for
                        # why). `decide_flight_control` reads mode 2's
                        # freshly-refreshed `parked_active` from the
                        # call just above.
                        # Low-speed yaw authority: captured before this
                        # poll's own refresh overwrites it, same "capture
                        # previous, then compare" idiom as
                        # `previous_flight_authority` below, so
                        # `decide_pedal_binding_speech` sees this poll's
                        # own rising edge rather than one already
                        # overwritten.
                        previous_flight_control_state = (
                            crew_console.flight_control_state
                        )
                        try:
                            crew_console.flight_control_state = (
                                advance_flight_control_state(
                                    crew_console.flight_control_state,
                                    aircraft_client,
                                )
                            )
                        except AircraftLayerError:
                            logger.debug(
                                "flight-control readback failed", exc_info=True
                            )
                        # The one mode-authority/desired-state mirror,
                        # refreshed every poll regardless of the reset gate
                        # below. `previous_flight_authority` is captured
                        # first, same "capture previous, then compare"
                        # idiom as `previous_seat`/`previous_payload_
                        # counts` above, so `decide_flight_speech` below
                        # sees this poll's own edge rather than one already
                        # overwritten.
                        previous_flight_authority = crew_console.flight_authority_state
                        try:
                            crew_console.flight_authority_state = (
                                advance_flight_authority(
                                    crew_console.flight_authority_state,
                                    aircraft_client,
                                )
                            )
                        except AircraftLayerError:
                            logger.debug(
                                "flight-desired readback failed", exc_info=True
                            )
                        # The pedal-binding line reads the speed goal the
                        # one law's speed-up just set, so it waits for this
                        # poll's desired state; still spoken before the
                        # mode-change lines.
                        pedal_binding_decision = decide_pedal_binding_speech(
                            previous_flight_control_state,
                            crew_console.flight_control_state,
                            crew_console.flight_authority_state.ias_kmh,
                        )
                        if pedal_binding_decision is not None:
                            crew_console.speak_flight_authority_decision(
                                pedal_binding_decision, runner.last_t_sim
                            )
                        authority_decision = decide_flight_speech(
                            previous_flight_authority,
                            crew_console.flight_authority_state,
                        )
                        if authority_decision is not None:
                            crew_console.speak_flight_authority_decision(
                                authority_decision, runner.last_t_sim
                            )
                        # The controls going to the player, for *any* cause
                        # (unlike `authority_decision` above, which only speaks
                        # on the causes not in `_SILENT_OFF_CAUSES`): the
                        # trigger for rules, and BL-B183's handover table
                        # (SAU H/K/T, stops, dampers on), silently.
                        if controls_to_player_edge(
                            previous_flight_authority,
                            crew_console.flight_authority_state,
                        ):
                            # Any forced loss of the controls (an unpark
                            # mode 1 physically cannot fly, Lua's own
                            # envelope self-release) ends "fly to mark N"
                            # exactly like "I have controls" does, same
                            # reasoning.
                            crew_console.mark_flight_goal = None
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.CONTROLS_TO_PLAYER,
                            )
                            _enqueue_mode1_hold(
                                runner,
                                effector_registries,
                                mode1_hold_handover_rows(),
                                MODE1_HOLD_HANDOVER_LABEL,
                            )
                        # The twin of the edge above, the other
                        # direction: Petrovich taking the raw axes
                        # (`controls_to_petrovich_edge`), whichever path
                        # got him there -- the trigger for rules, and
                        # BL-B183's entry table (everything off).
                        assert runner.last_t_sim is not None
                        if controls_to_petrovich_edge(
                            previous_flight_authority,
                            crew_console.flight_authority_state,
                        ):
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.CONTROLS_TO_PETROVICH,
                            )
                            _enqueue_mode1_hold(
                                runner,
                                effector_registries,
                                mode1_hold_entry_rows(),
                                MODE1_HOLD_ENTRY_LABEL,
                            )
                        # BL-B183: in mode 1, whatever reads ON is switched OFF again,
                        # silently. The retry gap counts from the last hold table's end:
                        # the feed shows a switch a poll or two after its write.
                        elif crew_console.flight_authority_state.fd_mode == "m1":
                            if mode1_hold_table_queued(runner.effector_state):
                                runner.mode1_hold_last_busy_sim = runner.last_t_sim
                            elif mode1_hold_correction_due(
                                runner.mode1_hold_last_busy_sim, runner.last_t_sim
                            ):
                                correction = mode1_hold_correction_rows(
                                    readback_args,
                                    effector_registries.get(
                                        runner.flown_aircraft_dir() or "", {}
                                    ),
                                )
                                if correction:
                                    _enqueue_mode1_hold(
                                        runner,
                                        effector_registries,
                                        correction,
                                        MODE1_HOLD_CORRECTION_LABEL,
                                    )
                        # BL-B144: a hover goal ended without a command
                        # (the move down's stop, the speed-up for control,
                        # a mode change); the rule says what it means.
                        if hover_stop_edge(
                            previous_flight_authority,
                            crew_console.flight_authority_state,
                        ):
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.HOVER_STOP,
                            )
                        # A move up already running cannot climb on the
                        # right pedal left; the move itself keeps running,
                        # so this is its own edge, never the ending one
                        # above.
                        if ped_notice_edge(
                            previous_flight_control_state,
                            crew_console.flight_control_state,
                        ):
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.HOVER_PED_NOTICE,
                            )
                        # Carried-value lines (speech order: mode-change
                        # lines first, then these) -- the m2->m1 unpark
                        # carry; speaks once, not urgent, per part mode 1
                        # cannot fly exactly.
                        for carried_decision in decide_carried_value_speech(
                            previous_flight_authority,
                            crew_console.flight_authority_state,
                            crew_console.aircraft_config.type_name
                            if crew_console.aircraft_config
                            else None,
                        ):
                            crew_console.speak_flight_authority_decision(
                                carried_decision, runner.last_t_sim
                            )
                        # Same hold as mode 2's own gate above -- the
                        # `flight` channel's own `seq` must never see a
                        # send from this process before Lua's own reset
                        # confirms.
                        if runner.command_reset_confirmed:
                            _apply_flight_requests(
                                runner,
                                crew_console,
                                aircraft_client,
                                runner.command_reset_epoch,
                                runner.last_t_sim,
                            )
                            # Mark elevation -- DCS heights the terrain
                            # answer just carried for pending marks.
                            _apply_mark_elevations(runner, mission_memory)
                            # "A change into off in the same read"
                            # suppresses only the *accepted* half of this
                            # read's own flight-channel readbacks; the
                            # urgent line `authority_decision` just spoke
                            # above is the truth instead.
                            crew_console.drain_flight_control(
                                runner.last_t_sim,
                                suppress_accepted_readbacks=(
                                    authority_decision is not None
                                    and authority_decision.urgent
                                ),
                            )
                        # Same spot, after `parked_flight_state` has been
                        # refreshed this poll (just above), so
                        # `current_crew_state()` inside this call sees this
                        # poll's own state.
                        crew_console.drain_pending_rule_dispatch(runner.last_t_sim)
                        is_sight_ready = guidance_unit_sight_ready(
                            runner.guidance_unit_state
                        )
                        crew_console.sight_ready = is_sight_ready
                        crew_console.aircraft_config = runner.aircraft_config
                        # Mission-start triggers, and the one reason
                        # `TAKEOFF`'s own edge check below is skipped
                        # entirely while either flag is still pending.
                        #
                        # `_check_for_new_mission` cannot fire these
                        # itself -- it runs before `runner.run_once()`
                        # each poll and has no ownship sample of its own,
                        # and mission-start detection can arrive a poll or
                        # more before `Export.lua` resumes sending (the
                        # collector keeps serving the previous mission's
                        # last cached telemetry meanwhile). So it only
                        # arms `pending_mission_start_fire`/
                        # `pending_mission_start_in_air_check`, and this
                        # block waits for the first sample whose `t_sim`
                        # *differs* from `mission_start_fresh_sample_
                        # baseline_t_sim` (the value held immediately
                        # before the reset) -- `!=`, not `<`: DCS model
                        # time need not be smaller after a restart than
                        # whatever the previous mission's clock happened
                        # to reach (a restart moments into a short
                        # mission could easily have a *larger* baseline
                        # than the new mission's own early samples), so a
                        # strict-decrease check can wait forever; the
                        # stale cached sample, by contrast, is the exact
                        # same object every poll until a real one lands,
                        # so its `t_sim` is bit-identical and any
                        # genuinely new sample's `t_sim` differs from it.
                        # User, confirming the DCS fact this check leans on:
                        # "Mission restart always resets the mission
                        # elapsed timer in DCS" -- so a real restart's
                        # fresh samples almost always differ from the
                        # pre-reset baseline on the first poll; the
                        # coincidence this leaves open (a restart landing
                        # near `t_sim = 0` whose first fresh sample happens
                        # to match the baseline exactly) is covered by the
                        # bounded fallback below
                        # (`MISSION_START_RESOLVE_FALLBACK_S`).
                        _fire_owed_mission_start(runner)
                        mission_start_resolving = (
                            runner.pending_mission_start_fire
                            or runner.pending_mission_start_in_air_check
                        )
                        if mission_start_resolving:
                            baseline = runner.mission_start_fresh_sample_baseline_t_sim
                            fresh_sample_confirmed = (
                                baseline is None
                                or runner.last_ownship_state.t_sim != baseline
                            )
                            # Bounded fallback (`MISSION_START_RESOLVE_
                            # FALLBACK_S`'s own declaration comment and
                            # `mission_start_resolving_since_wall`'s own
                            # docstring for why this is wall-clock, not a
                            # poll count): reached either by the rare
                            # `t_sim`-coincidence case the `!=` check above
                            # cannot resolve on its own, *or* by no fresh
                            # sample having arrived at all within the
                            # window (a long mission-load screen, or a
                            # mission that starts paused) -- the two are
                            # indistinguishable from here, so `fallback_due`
                            # never fires `MISSION_START_IN_AIR` below:
                            # only `fresh_sample_confirmed` may.
                            resolving_since = runner.mission_start_resolving_since_wall
                            fallback_due = not fresh_sample_confirmed and (
                                resolving_since is not None
                                and time.monotonic() - resolving_since
                                >= MISSION_START_RESOLVE_FALLBACK_S
                            )
                            if fallback_due:
                                logger.warning(
                                    "mission-start resolving window hit its "
                                    "%.0fs fallback with no fresh t_sim "
                                    "(baseline=%r) -- firing MISSION_START "
                                    "anyway, but dropping the MISSION_START_"
                                    "IN_AIR check for this mission (re)start "
                                    "(a stale sample's on_ground cannot be "
                                    "trusted to classify it)",
                                    MISSION_START_RESOLVE_FALLBACK_S,
                                    baseline,
                                )
                            if fresh_sample_confirmed or fallback_due:
                                if runner.pending_mission_start_fire:
                                    # Owed on either path -- `MISSION_
                                    # START` is a one-shot setup hook that
                                    # does not depend on air state -- and
                                    # fired by `_fire_owed_mission_start`
                                    # below once the aircraft is latched
                                    # and the mission clock runs.
                                    runner.mission_start_awaiting = True
                                    runner.mission_start_awaiting_since_t_sim = (
                                        runner.last_t_sim
                                    )
                                    runner.pending_mission_start_fire = False
                                if runner.pending_mission_start_in_air_check:
                                    # `crew_console.on_ground` was just
                                    # reassigned above, from this same
                                    # fresh sample -- this *is* "decide it
                                    # on the first real ownship sample
                                    # after the mission start". Gated on
                                    # `fresh_sample_confirmed`, not just
                                    # `not crew_console.on_ground`: see the
                                    # comment below for why a fallback-
                                    # forced resolution must never reach
                                    # this fire at all.
                                    if (
                                        fresh_sample_confirmed
                                        and not crew_console.on_ground
                                    ):
                                        # Fires right after `MISSION_START`.
                                        runner.mission_start_in_air_owed = True
                                        # U8 (user, 2026-12-22): "air start -
                                        # warm model right away". MI only
                                        # reads the route on an air start.
                                        _warm_brain_now(crew_console)
                                    # fallback_due-only case: no fresh
                                    # sample ever arrived, so
                                    # `crew_console.on_ground` here is still
                                    # the *previous* mission's stale cached
                                    # value -- drop the check rather than
                                    # classify this mission from the wrong
                                    # mission's data; unlike the coincidence
                                    # case this would not self-heal, since
                                    # the pending flag is cleared either way.
                                    runner.pending_mission_start_in_air_check = False
                                runner.mission_start_resolving_since_wall = None
                                _fire_owed_mission_start(runner)
                            # `TAKEOFF` is suppressed for every poll this
                            # mission (re)start is still resolving,
                            # including the one that just resolved it --
                            # that poll establishes `crew_console.
                            # on_ground`'s own new-mission baseline
                            # without treating it as a transition (an air
                            # start must never also read as a takeoff).
                        # Fires on **every** real ground->air transition,
                        # no `takeoff_seen` latch -- the takeoff sequence
                        # file's own row conditions make a repeat takeoff
                        # a no-op. Never reached on an air start: that
                        # case is handled entirely by the
                        # `mission_start_resolving` branch above, which
                        # suppresses this `elif` for the whole resolving
                        # window.
                        elif was_on_ground and not crew_console.on_ground:
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.TAKEOFF,
                            )
                            runner.brain_warm_pending = True
                        # The per-poll briefing advance, run every poll
                        # regardless of whether this poll's own
                        # mission-start resolution/takeoff branches above
                        # fired. Same ground->air edge as
                        # `EffectorTrigger.TAKEOFF` just above, suppressed
                        # the same way during `mission_start_resolving` --
                        # `belief.briefing.advance_briefing_state`'s own
                        # `state.phase == "running"` guard would make an
                        # unsuppressed edge harmless anyway (an air start
                        # can never be `"running"` yet), but suppressing it
                        # here keeps this edge's meaning identical to
                        # `TAKEOFF`'s, not a second, slightly different
                        # reading of the same telemetry transition.
                        _advance_mission_briefing(
                            runner,
                            crew_console,
                            mission_reading_client,
                            lifted_off=(
                                not mission_start_resolving
                                and was_on_ground
                                and not crew_console.on_ground
                            ),
                        )
                        _warm_brain_when_due(runner, crew_console)
                        # Seat-change triggers (user's rule). Same
                        # suppression as `TAKEOFF`: while a mission
                        # (re)start resolves, the AI-wheel feed may still
                        # hold the previous mission's seat, so a change
                        # seen then only re-baselines `player_seat` --
                        # the move a fresh mission "starts in" is never a
                        # seat change.
                        moved_to = seat_change(
                            previous_seat, runner.parked_flight_state.player_seat
                        )
                        if moved_to is not None and not mission_start_resolving:
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.SEAT_PILOT
                                if moved_to == "pilot"
                                else EffectorTrigger.SEAT_COPILOT,
                            )
                        # Held back, not dropped, while a mission (re)start
                        # resolves: the first phase / WP0 then fires after
                        # `mission-start`.
                        if not mission_start_resolving:
                            _fire_route_progress_triggers(runner)
                        # Apply whatever `engage`/`disengage` the previous
                        # poll's command dispatch left as a one-shot
                        # signal (`CrewConsole.attack_run_transition`'s
                        # own docstring on why this class cannot replace
                        # `runner.attack_run_state` directly), then drain
                        # one tick of guidance **immediately before**
                        # `drain_events` -- a guidance line wins the tick
                        # by being drained first, deferring (never
                        # dropping) the scheduler's own candidates.
                        # Attack-run effector triggers (user's rule): the
                        # run's state is sampled here, after the command,
                        # and after `drain_attack_run` below;
                        # `attack_run_trigger_edges` turns the three into
                        # start/stop edges.
                        run_active_before = runner.attack_run_state is not None
                        # `[[BL-B67]]` -- captured before this poll's
                        # engage/disengage apply block, so the
                        # `atgm-run-end` trigger below can detect every
                        # way the ATGM run ends this poll, including an
                        # `engage <target>` that drops the `missiles`
                        # weapon mid-run (the one edge `attack_run_
                        # trigger_edges`'s own `ATTACK_RUN_STOP` does not
                        # catch, since the overall attack run never stops
                        # in that case -- `EffectorTrigger.ATGM_RUN_END`'s
                        # own docstring).
                        atgm_active_before_poll = runner.atgm_run_state is not None
                        engaged_missiles: bool | None = None
                        if crew_console.attack_run_transition == "engage":
                            runner.attack_run_state = AttackRunState()
                            crew_console.attack_run_transition = None
                            # `[[BL-B67]]` -- `drain_atgm_engage` reads
                            # `attack_run_weapon` (consuming it) and the
                            # just-registered attack-target task, and
                            # returns the contact id to run on, or `None`
                            # when this engage carried no `missiles`
                            # weapon slot. An engage without `missiles`
                            # while an ATGM run was active ends it here,
                            # same poll as `attack_run_state`'s own fresh
                            # re-point above.
                            atgm_contact_id = crew_console.drain_atgm_engage(
                                runner.last_t_sim,
                                observ_is_on=(
                                    runner.optic_state.home_phase is OpticPhase.SIGHTING
                                ),
                            )
                            # `[[BL-B67]]` -- a re-point while the ATGM run
                            # is already active must `replace()` the
                            # standing `AtgmRunState`, not rebuild a fresh
                            # one: `phase`/in-flight/`selected_step` all
                            # survive; only `contact_id` and the
                            # range-call latches reset. Building a fresh
                            # `AtgmRunState()` here would silently forget a
                            # missile is in flight the moment a re-point
                            # lands mid-run -- the recurring
                            # stale-state-on-transition defect shape.
                            if atgm_contact_id is not None:
                                if runner.atgm_run_state is not None:
                                    runner.atgm_run_state = replace(
                                        runner.atgm_run_state,
                                        contact_id=atgm_contact_id,
                                        range_out_called=False,
                                        in_range_call_pending=False,
                                        range_calls_done=False,
                                    )
                                else:
                                    runner.atgm_run_state = AtgmRunState(
                                        contact_id=atgm_contact_id
                                    )
                            else:
                                runner.atgm_run_state = None
                            engaged_missiles = atgm_contact_id is not None
                        elif crew_console.attack_run_transition == "disengage":
                            runner.attack_run_state = None
                            runner.atgm_run_state = None
                            crew_console.attack_run_transition = None
                        run_active_after_command = runner.attack_run_state is not None
                        # The same one-shot-signal shape
                        # `attack_run_transition` just used:
                        # `_handle_observ_on`/`_handle_observ_off` leave
                        # this for the poll loop rather than mutating
                        # `runner.optic_state` directly (`belief` has no
                        # reference to it -- the same division
                        # `drain_attack_run`'s own docstring states for
                        # `attack_run_state`). Entering OBSERV also starts
                        # the 1 s hand-movement suppression; leaving it
                        # does too -- the pilot's hand is on the switch
                        # either way.
                        #
                        # **`home_phase` itself does not change here** --
                        # `run_once` derives it every poll from the
                        # *observed* arg-886 edge instead, so it also
                        # follows DCS's own automatic OBSERV-off (a hard
                        # manoeuvre) and not only this command. This block
                        # still drives the hands-busy suppression, which is
                        # about the pilot's hand moving to the switch, not
                        # the observed edge -- the cockpit write itself is
                        # the engine's job, fired here and performed by
                        # `advance_effectors` below.
                        if crew_console.observ_transition == "on":
                            runner.optic_state = replace(
                                runner.optic_state,
                                hands_busy_until_sim=(
                                    runner.last_t_sim + HANDS_BUSY_DURATION_S
                                ),
                            )
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.OBSERV_ON,
                            )
                            crew_console.observ_transition = None
                        elif crew_console.observ_transition == "off":
                            runner.optic_state = replace(
                                runner.optic_state,
                                hands_busy_until_sim=(
                                    runner.last_t_sim + HANDS_BUSY_DURATION_S
                                ),
                            )
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.OBSERV_OFF,
                            )
                            crew_console.observ_transition = None
                        # The weapons safety bar (arg 673), same
                        # one-shot-signal shape as `observ_transition`
                        # above. Set by `_handle_weapons_armed`/
                        # `_handle_weapons_safe` or by `_handle_engage`'s
                        # own "any attack run start" trigger.
                        if crew_console.weapon_safety_transition == "armed":
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.WEAPONS_ARM,
                            )
                            crew_console.weapon_safety_transition = None
                        elif crew_console.weapon_safety_transition == "safe":
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.WEAPONS_SAFE,
                            )
                            crew_console.weapon_safety_transition = None
                        if rule_runtime is not None:
                            config = runner.aircraft_config
                            delayed = rule_runtime.rule_set.advance_delayed_triggers(
                                runner.last_t_sim,
                                rule_runtime.sandbox,
                                config.type_name if config is not None else None,
                            )
                            if delayed.lines:
                                crew_console.drain_effector_speech(
                                    runner.last_t_sim, tuple(delayed.lines)
                                )
                            if delayed.error:
                                crew_console.action_file_error_pending = True
                        # Every `effector.write` request queued since the
                        # last poll (`crew_console.pending_effector_
                        # writes`, appended to by `_request_effector_
                        # write`'s closure above, possibly from the REPL
                        # thread) is registered against `effector_state`
                        # here, on the poll thread -- the same place
                        # every other cross-thread effector signal above
                        # (`observ_transition`/`weapon_safety_transition`)
                        # is applied, and before `advance_effectors`
                        # below so a newly dispatched write starts
                        # progressing this same poll. Swap with a fresh
                        # list rather than iterate-then-clear, so a
                        # request appended during this exact swap lands
                        # in the next poll's batch instead of being lost
                        # to an unconditional `= []` after the loop.
                        # The rules bound to every trigger fired since the
                        # last poll run here, once per firing, role read
                        # fresh so a seat change is already seen -- before
                        # the drain below, so a table they execute starts
                        # this same poll. A trigger fired after this point
                        # (ATGM actions) runs next poll.
                        runner.effector_state, fired_triggers = (
                            drain_fired_effector_triggers(runner.effector_state)
                        )
                        if crew_console.trigger_rule_runner is not None:
                            for fired_trigger in fired_triggers:
                                token = _effector_trigger_origin.set(fired_trigger)
                                try:
                                    trigger_lines, trigger_error = (
                                        crew_console.trigger_rule_runner(
                                            fired_trigger.value,
                                            crew_console.current_crew_state().seat,
                                        )
                                    )
                                finally:
                                    _effector_trigger_origin.reset(token)
                                crew_console.drain_effector_speech(
                                    runner.last_t_sim, tuple(trigger_lines)
                                )
                                if trigger_error:
                                    crew_console.action_file_error_pending = True
                        pending_writes, crew_console.pending_effector_writes = (
                            crew_console.pending_effector_writes,
                            [],
                        )
                        for pending_write in pending_writes:
                            if isinstance(pending_write, EffectorTable):
                                runner.effector_state = enqueue_effector_table(
                                    runner.effector_state,
                                    pending_write,
                                    runner.last_t_sim,
                                )
                                continue
                            runner.effector_state = request_effector_write(
                                runner.effector_state,
                                pending_write.request_id,
                                pending_write.effector,
                                pending_write.value,
                                pending_write.says,
                                runner.last_t_sim,
                            )
                        runner.effector_state = advance_effectors(
                            runner.effector_state,
                            runner.last_t_sim,
                            aircraft_client,
                            effector_registries.get(
                                runner.flown_aircraft_dir() or "", {}
                            ),
                        )
                        # Whatever `advance_effectors` just reported as
                        # completed this poll (own rows written, or found
                        # already in position) -- the engine itself never
                        # speaks, this is the drain.
                        crew_console.drain_effector_speech(
                            runner.last_t_sim, runner.effector_state.spoken
                        )
                        # The "Guidance unit ready" edge, after the engine
                        # has had a chance to run this poll (the stated
                        # poll-block ordering) -- unaffected either way,
                        # since `ready_observed` is a readback field the
                        # engine never writes, but kept in the stated order
                        # rather than silently reordered. Called every
                        # poll, unconditionally -- not only while
                        # `is_sight_ready` -- so an observed unlit poll
                        # (power-down, or no lamp reading yet) is tracked
                        # too; otherwise a power cycle's falling edge would
                        # never update `guidance_unit_ready_prev_observed`,
                        # and the later rising edge would not be recognised
                        # as one.
                        runner.guidance_unit_state = replace(
                            runner.guidance_unit_state,
                            guidance_unit_ready_prev_observed=(
                                crew_console.drain_guidance_unit_ready(
                                    runner.last_t_sim,
                                    ready_observed=(
                                        runner.guidance_unit_state.ready_observed
                                    ),
                                    previously_observed=(
                                        runner.guidance_unit_state.guidance_unit_ready_prev_observed
                                    ),
                                )
                            ),
                        )
                        # The one-shot "bad sequence file" line, held until
                        # the SPU-8 intercom gate reads open. Only fetch
                        # `/spu8/state` while a flag it serves is still
                        # pending -- `drain_config_error` clears it after
                        # one successful speak, so this GET fires at most
                        # once per process lifetime in the common case (no
                        # bad file), not on every poll of every sortie. One
                        # `GET /spu8/state` serves every one-shot flag
                        # (`config_error_pending`, `altimeter_qnh_failed_
                        # pending`, `command_reset_slow_pending`, the
                        # action-file error and the briefing lines) rather
                        # than each fetching its own.
                        intercom_open = False
                        if (
                            crew_console.config_error_pending
                            or crew_console.altimeter_qnh_failed_pending
                            # Shares this same one-shot-flag `/spu8/state`
                            # fetch, same reasoning.
                            or crew_console.action_file_error_pending
                            or crew_console.command_reset_slow_pending
                            # Same reasoning, a further set of one-shot
                            # flags sharing this same fetch.
                            or crew_console.briefing_ready_pending
                            or crew_console.briefing_unable_pending
                        ):
                            spu8_latest = aircraft_client.get_spu8_state_latest()
                            intercom_open = (
                                spu8_latest is not None
                                and spu8_latest.get("gate_open") is True
                            )
                        crew_console.drain_config_error(
                            runner.last_t_sim, intercom_open=intercom_open
                        )
                        crew_console.drain_altimeter_qnh_failed(
                            runner.last_t_sim,
                            intercom_open=intercom_open,
                            phase=(
                                runner.altimeter_qnh_sync.phase
                                if runner.altimeter_qnh_sync is not None
                                else None
                            ),
                        )
                        crew_console.drain_action_file_error(
                            runner.last_t_sim, intercom_open=intercom_open
                        )
                        crew_console.drain_command_reset_slow(
                            runner.last_t_sim, intercom_open=intercom_open
                        )
                        _drain_briefing_ready(
                            crew_console,
                            aircraft_client,
                            mission_reading_client,
                            runner.last_t_sim,
                            intercom_open=intercom_open,
                        )
                        crew_console.drain_briefing_unable(
                            runner.last_t_sim, intercom_open=intercom_open
                        )
                        crew_console.drain_waypoints_received(
                            runner.last_t_sim, intercom_open=intercom_open
                        )
                        runner.attack_run_state = crew_console.drain_attack_run(
                            runner.attack_run_state,
                            runner.last_t_sim,
                            runner.last_ownship_state,
                            # `runner.optic`, not `runner.optic_state.
                            # guidance_optic` (user's rule: "actual
                            # behavior must measure by used optic"). The
                            # latter is the ladder's own standing *grant*
                            # and is `None` through ordinary glassing
                            # (`OpticPhase.GLASSING` with no guidance
                            # request at all), which would misattribute a
                            # live binocular look as "too far" against the
                            # naked eye's own narrower threshold. `runner.
                            # optic` is `optic_decision.optic` from this
                            # same poll's `decide_optic` call (inside
                            # `run_once`, earlier this poll, assigned at
                            # `self.optic = optic_decision.optic` and onto
                            # `source.optic` by `_apply_active_gaze`) --
                            # the exact optic `perception.visibility.
                            # check_visibility` resolved this tick's
                            # percepts against, so it is not one poll stale
                            # the way `self.attack_run_state.requested_
                            # optic` (read the other direction, into
                            # `decide_optic` above) deliberately is.
                            resolving_optic=runner.optic,
                            # `[[BL-B67]]` -- azimuth-only guidance for the
                            # ATGM run (the 9K113's own guidance has no
                            # elevation axis); unaffected when no ATGM run
                            # is engaged.
                            vertical=runner.atgm_run_state is None,
                            # `[[BL-B67]]` -- the guidance ladder's floor
                            # is sight tier for the whole ATGM run, never
                            # naked-eye/binoculars, since the 9K113's
                            # guidance is sight-only. Same granularity as
                            # `vertical` above, not narrowed to `home_phase
                            # is SIGHTING` -- see `attack_run.decide`'s own
                            # docstring.
                            guidance_floor=(
                                SIGHT_WIDE_OPTIC
                                if runner.atgm_run_state is not None
                                else UNAIDED_OPTIC
                            ),
                            # The same sun elevation `run_once` computed
                            # and used for this poll's own `decide_optic`/
                            # naked-eye assignment, cached on `runner`
                            # since this call happens later in the poll
                            # loop, after `run_once` has already returned.
                            sun_elevation_deg=runner.light_level_sun_elevation_deg,
                        )
                        # `[[BL-B67]]` -- the ATGM run ends with the
                        # attack run (drop target/cancel/lost contact, all
                        # of which `drain_attack_run` itself folds into
                        # returning `None`): it has nothing left to guide
                        # on either, the moment the standing attack run
                        # ends this way.
                        if runner.attack_run_state is None:
                            runner.atgm_run_state = None
                        for attack_run_trigger in attack_run_trigger_edges(
                            active_before=run_active_before,
                            engaged_missiles=engaged_missiles,
                            active_after_command=run_active_after_command,
                            active_after_drain=runner.attack_run_state is not None,
                        ):
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                attack_run_trigger,
                            )
                        # `[[BL-B67]]` -- every exit except mission restart
                        # fires atgm-run-end. Edge-detected against the
                        # `atgm_active_before_poll` snapshot taken before
                        # this poll's engage/disengage apply block, so it
                        # catches every way `runner.atgm_run_state` just
                        # became `None` this poll -- disengage, drop
                        # target, cancel, lost contact (all already
                        # folded into `attack_run_state is None` above),
                        # and an engage that dropped the `missiles` weapon
                        # mid-run (handled by the engage-apply block's own
                        # `else: runner.atgm_run_state = None` branch).
                        if atgm_active_before_poll and runner.atgm_run_state is None:
                            runner.effector_state = fire_effector_trigger(
                                runner.effector_state,
                                EffectorTrigger.ATGM_RUN_END,
                            )
                        # `[[BL-B67]]` -- the own-weapon channel's own
                        # per-poll tick: diffed against
                        # `GET /firing/latest`'s own `"own_weapons"` key
                        # unconditionally (not gated on an ATGM run being
                        # active), so the tracker's seen-set baseline is
                        # never stale the moment a run actually starts.
                        # Same independently-degradable-feed posture as
                        # every other aircraft-layer poll in this loop.
                        try:
                            firing_latest_for_atgm = aircraft_client.get_firing_latest()
                        except AircraftLayerError:
                            firing_latest_for_atgm = None
                        if (
                            firing_latest_for_atgm
                            and firing_latest_for_atgm.get("firing_records_available")
                            is True
                        ):
                            try:
                                firing_records = aircraft_client.read_firing_records()
                            except AircraftLayerError:
                                logger.debug("firing records unavailable this poll")
                            else:
                                firing_events = [
                                    record
                                    for records in firing_records.values()
                                    for record in records
                                ]
                                if firing_events and rule_runtime is not None:
                                    outcome = run_trigger_handlers(
                                        rule_runtime.rule_set,
                                        FIRING_EVENTS_TRIGGER,
                                        crew_console.current_crew_state().seat,
                                        rule_runtime.sandbox,
                                        runner.aircraft_config.type_name
                                        if runner.aircraft_config is not None
                                        else None,
                                        firing_events=firing_events,
                                    )
                                    crew_console.drain_effector_speech(
                                        runner.last_t_sim, tuple(outcome.lines)
                                    )
                                    if outcome.error:
                                        crew_console.action_file_error_pending = True
                        own_weapon_events = own_weapon_tracker.poll(
                            firing_latest_for_atgm,
                            runner.last_t_sim,
                            ATGM_OWN_FEED_MAX_AGE_S,
                        )
                        if own_weapon_events.failed_launch is not None:
                            logger.warning(
                                "ATGM failed launch (round 7 decision 4: "
                                "treated as not launched): %r",
                                own_weapon_events.failed_launch,
                            )
                        if runner.atgm_run_state is not None:
                            try:
                                payload_latest = aircraft_client.get_payload_latest()
                            except AircraftLayerError:
                                payload_latest = None
                            index_counts: dict[int, int] = {}
                            index_names: dict[int, str] = {}
                            if payload_latest is not None:
                                for station_raw in payload_latest.get("stations", []):
                                    if not isinstance(station_raw, dict):
                                        continue
                                    index = station_raw.get("index")
                                    count = station_raw.get("count")
                                    name = station_raw.get("name")
                                    if (
                                        isinstance(index, int)
                                        and not isinstance(index, bool)
                                        and isinstance(count, int)
                                        and not isinstance(count, bool)
                                    ):
                                        index_counts[index] = count
                                        if isinstance(name, str):
                                            index_names[index] = name
                            station_counts = {
                                step: index_counts.get(
                                    atgm_config.station_for_step(step), 0
                                )
                                for step in range(1, 9)
                            }
                            selected_station_type_name = None
                            if runner.atgm_run_state.selected_step is not None:
                                selected_station_type_name = index_names.get(
                                    atgm_config.station_for_step(
                                        runner.atgm_run_state.selected_step
                                    )
                                )
                            contact_for_atgm = runner.store.contact(
                                runner.atgm_run_state.contact_id
                            )
                            belief_range_m_for_atgm: float | None = None
                            if contact_for_atgm is not None:
                                observer_for_atgm = GeoPosition(
                                    x=runner.last_ownship_state.x,
                                    z=runner.last_ownship_state.z,
                                    alt_m=runner.last_ownship_state.alt_m,
                                )
                                belief_range_m_for_atgm = range_m(
                                    observer_for_atgm,
                                    contact_for_atgm.last_position,
                                )
                            atgm_run_state_before = runner.atgm_run_state
                            new_atgm_run_state, atgm_speech, atgm_actions = (
                                decide_atgm_run(
                                    runner.atgm_run_state,
                                    AtgmInputs(
                                        now_sim=runner.last_t_sim,
                                        observ_observed=(
                                            runner.optic_state.home_phase
                                            is OpticPhase.SIGHTING
                                        ),
                                        belief_range_m=belief_range_m_for_atgm,
                                        station_counts=station_counts,
                                        selected_station_type_name=(
                                            selected_station_type_name
                                        ),
                                        launch=own_weapon_events.launch,
                                        failed_launch=(own_weapon_events.failed_launch),
                                        missile_gone=(own_weapon_events.missile_gone),
                                        own_feed_fresh=(
                                            own_weapon_events.own_feed_fresh
                                        ),
                                        impact_sequence_running=has_pending_effector_trigger(
                                            runner.effector_state,
                                            EffectorTrigger.ATGM_IMPACT,
                                        ),
                                    ),
                                )
                            )
                            runner.atgm_run_state = new_atgm_run_state
                            if (
                                atgm_run_state_before.phase is AtgmPhase.IN_FLIGHT
                                and new_atgm_run_state.phase is AtgmPhase.RESETTING
                                and not own_weapon_events.missile_gone
                            ):
                                # Decision N1's own backstop -- a confirmed
                                # launch whose "gone" never arrived within
                                # `ATGM_MAX_FLIGHT_S`. No speech (round 8's
                                # own wording), ERROR logged only.
                                logger.error(
                                    "ATGM backstop: InFlight -> Resetting "
                                    "with no confirmed missile_gone "
                                    "(ATGM_MAX_FLIGHT_S elapsed)"
                                )
                            crew_console.drain_atgm_run_speech(
                                atgm_speech,
                                runner.last_t_sim,
                                contact_id=atgm_run_state_before.contact_id,
                            )
                            for atgm_action in atgm_actions:
                                if isinstance(atgm_action, AtgmFire):
                                    runner.effector_state = fire_effector_trigger(
                                        runner.effector_state,
                                        EffectorTrigger(atgm_action.trigger),
                                    )
                                elif isinstance(atgm_action, AtgmSelectStation):
                                    station_index = atgm_config.station_for_step(
                                        atgm_action.step
                                    )
                                    runner.effector_state = request_effector_write(
                                        runner.effector_state,
                                        f"atgm-select-station-{next(_next_atgm_request_id)}",
                                        "o_missile_pylon",
                                        f"pylon_{station_index}",
                                        None,
                                        runner.last_t_sim,
                                    )
                        # "Say 'Tracking.' when on target": fires exactly on
                        # the False->True edge of `_sight_lock_seen` across
                        # this one poll (not every poll the contact stays
                        # seen), and again after a later loss once it is
                        # re-acquired -- `drain_sight_lock_tracking`'s own
                        # edge check, mirroring `drain_guidance_unit_
                        # ready`'s shape. Placed after the run-ends fold-in
                        # above so a run that just ended this same poll
                        # reads as "not seen" rather than racing its own
                        # teardown.
                        crew_console.drain_sight_lock_tracking(
                            runner.last_t_sim,
                            previously_seen=sight_lock_seen_before_poll,
                            seen=_sight_lock_seen(
                                runner.sight_head, runner.atgm_run_state
                            ),
                        )
                        # "Where is it?"'s one-shot signal, consumed right
                        # beside `drain_attack_run` above with the same
                        # inputs (`runner.attack_run_state`/`runner.
                        # last_ownship_state`/`runner.optic`): a true no-op
                        # whenever `crew_console.where_is_it_requested` is
                        # `False`, since `drain_where_is_it` itself clears
                        # the flag inline (`_handle_where_is_it`'s own
                        # one-shot-signal shape).
                        if crew_console.where_is_it_requested:
                            crew_console.drain_where_is_it(
                                runner.attack_run_state,
                                runner.last_t_sim,
                                runner.last_ownship_state,
                                resolving_optic=runner.optic,
                            )
                            crew_console.where_is_it_requested = False
                            # The co-moving field, cleared alongside the
                            # flag above -- never left holding an
                            # already-answered request's slots.
                            crew_console.where_is_it_slots = None
                        # `[[BL-B80]]`: send the head's current world goal
                        # every poll while `sight_head.mode == "free"` --
                        # idle included, since the idle sight always
                        # carries a real in-regard aim, so there is always
                        # something valid to send (no special case
                        # needed). `t_sim` is the telemetry the decision
                        # used -- the look's own `last_seen_t_look` for a
                        # `seen`/`held` goal, this poll's own `t_sim`
                        # otherwise. A dropped write degrades to
                        # "Export.lua keeps re-asserting whatever goal it
                        # last received" -- never stops the poll loop.
                        # No optics while Petrovich flies (user's rule):
                        # skip the write outright rather than relying on
                        # `sight_head.mode` happening to follow from the
                        # `decide_optic`-output clamp above.
                        if runner.sight_head.mode == "free" and not (
                            crew_console.current_crew_state().has_controls
                        ):
                            goal_az = runner.sight_head.goal_world_az_deg
                            goal_el = runner.sight_head.goal_world_el_deg
                            if goal_az is not None and goal_el is not None:
                                goal_t_sim = (
                                    runner.sight_head.last_seen_t_look
                                    if runner.sight_head.aim_source
                                    in ("seen", "cue", "held")
                                    and runner.sight_head.last_seen_t_look is not None
                                    else runner.last_t_sim
                                )
                                try:
                                    write_sight_target(
                                        aircraft_client,
                                        goal_az,
                                        goal_el,
                                        runner.sight_head.goal_rate_az_deg_s,
                                        runner.sight_head.goal_rate_el_deg_s,
                                        goal_t_sim,
                                    )
                                except AircraftLayerError:
                                    logger.warning(
                                        "sight-target write failed (continuing)",
                                        exc_info=True,
                                    )
                        # The slew-trace row: every poll a real ownship
                        # state exists (the same guard the guidance-unit/
                        # OBSERV block above this is nested under), after
                        # that block has had its turn to update `optic_
                        # state`/`guidance_unit_state`/`sight_head` this
                        # poll -- never before, or the row would log last
                        # poll's values under this poll's timestamp.
                        if slew_trace_writer is not None:
                            try:
                                sight_servo_latest = (
                                    aircraft_client.get_sight_servo_latest()
                                )
                            except AircraftLayerError:
                                sight_servo_latest = None
                            slew_trace_writer.write_poll(
                                runner.last_t_sim,
                                runner.optic_state,
                                runner.guidance_unit_state,
                                runner.sight_head,
                                sight_servo_latest,
                                commanded_values=runner.effector_state.commanded_values,
                                ownship=runner.last_ownship_state,
                                detection_records=poll_detection_records,
                            )
                    # `[[BL-8]]`: after `run_once()` has settled this poll's
                    # belief, before `drain_events` -- a mark's seq exists
                    # before anything that might want to name it is
                    # drained.
                    phase = (
                        runner.mission_phase_tracker.current_phase()
                        if runner.mission_phase_tracker is not None
                        else None
                    )
                    # `runner.theatre`, not the closed-over `theatre`
                    # parameter -- a successful theatre switch
                    # (`_maybe_switch_theatre`) updates `runner.theatre` in
                    # place, and the local parameter above is only this
                    # poll loop's *initial* value, never reassigned.
                    # `None` until DCS has reported a theatre
                    # (`--world-model-dir` alone): nothing is perceived
                    # yet, so there is nothing to remember either.
                    if runner.theatre is not None:
                        _mission_memory_step(
                            mission_memory,
                            runner,
                            runner.last_t_sim,
                            runner.theatre,
                            phase,
                            fired_on_tracker,
                            lost_contact_tracker,
                        )
                    crew_console.drain_events(
                        runner.last_t_sim, look_pending_ids=runner.look_pending_ids
                    )
                    runner.deliberate_look_ids = (
                        crew_console.scheduler.look_contact_ids(
                            runner.store, runner.last_t_sim
                        )
                    )
                    # Speaks any positional readback deferred because the
                    # channel was modeled busy at command time, once it has
                    # cleared. Same per-poll hook point as `drain_events`/
                    # `drain_brain`.
                    crew_console.drain_pending_positional_replies(runner.last_t_sim)
                    # Speaks a bounded `look`'s "<where> clear." once set
                    # (above), same per-poll hook point as `drain_events`/
                    # `drain_pending_positional_replies`/`drain_brain`.
                    crew_console.drain_pending_point_clear(runner.last_t_sim)
                    # Drains a deferred `look <where>` queued while OBSERV
                    # was off and now confirmed on, once the sight phase
                    # actually reaches `SIGHTING`.
                    crew_console.drain_pending_point_request(runner.last_t_sim)
                    # completes a scan-first "target
                    # boresight" once a contact is known in the HUD box.
                    crew_console.drain_boresight_target(runner.last_t_sim)
                    # Advances "fly to mark N", same per-poll hook point.
                    crew_console.drain_mark_flight(runner.last_t_sim)
                    # Drains whatever `brain_client.poll_replies()` has
                    # decided since the last poll. A true no-op for
                    # NullBrainClient and DebugPrintBrainClient, both of
                    # which return [].
                    crew_console.drain_brain(runner.last_t_sim)
                    # Drains whatever `speech_worker` has finished pushing
                    # since the last poll and calls `speech_log_sink` for
                    # each, on this thread. Same per-poll hook point as
                    # `drain_events`/`drain_brain`; a true no-op when
                    # `speech_worker` is unset.
                    crew_console.drain_speech_results(runner.last_t_sim)
                    commands_before = crew_console.commands_handled
                    # Pushed commands first (`[[AA-B10]]`): their arrival
                    # is what woke this poll early.
                    if crew_console.audio_events is not None:
                        pushed = crew_console.audio_events.drain_transcripts()
                        if speech_input_enabled:
                            _dispatch_transcripts(
                                pushed, crew_console, runner.last_t_sim
                            )
                    if speech_input_enabled and speech_client is not None:
                        rules_version = _poll_transcripts(
                            speech_client, crew_console, runner.last_t_sim
                        )
                        # A differing (including absent) header means an
                        # adapter restart or a prior failed push; re-push on
                        # this same poll. A fresh briefing can also change the
                        # vocabulary without changing any rule patterns.
                        if rule_runtime is not None:
                            reading = runner.mission_reading
                            callsign_flights = (
                                reading.callsign_flights if reading is not None else ()
                            )
                            if (
                                rules_version != rule_runtime.adapter_accepted_version
                                or callsign_flights
                                != rule_runtime.adapter_callsign_flights
                            ):
                                _push_rules(
                                    rule_runtime,
                                    speech_client,
                                    crew_console,
                                    callsign_flights,
                                )
                    if crew_console.commands_handled != commands_before:
                        # Any command lowers the binoculars -- not per
                        # command kind: the pilot asking for something is
                        # itself evidence that what Petrovich is doing
                        # matters less than what was just asked for.
                        # Counted rather than inspected so this stays true
                        # for a command surface added later.
                        #
                        # (Reads "kind" rather than "type" because a
                        # comment line starting `# type:` is a *type
                        # comment* to mypy, not prose -- mypy reports a
                        # syntax error CPython's own parser accepts
                        # happily.)
                        #
                        # The one carve-out: `follow <target>` naming the
                        # contact already being glassed is a request to
                        # continue, not to stop -- lowering and
                        # immediately re-pointing at the same target would
                        # be strictly worse than doing nothing. Every other
                        # dispatched command keeps the unconditional-lower
                        # default above.
                        already_on_target = (
                            crew_console.last_command_target_contact_id is not None
                            and runner.optic_state.phase is OpticPhase.GLASSING
                            and runner.optic_state.look_contact_id
                            == crew_console.last_command_target_contact_id
                        )
                        if not already_on_target:
                            runner.optic_state = lower_binoculars(
                                runner.optic_state, runner.last_t_sim
                            )
                    # Supersession -- a one-shot signal `crew_console` sets
                    # (a new `look`/`scan`/cancel/task-changing command
                    # dispatched this poll, or `drain_pending_point_request`
                    # finally starting a deferred look), applied here to
                    # `runner.optic_state.bounded_look`, the one field
                    # `CrewConsole` cannot reach directly. `None` (the
                    # common case: nothing to apply) is a true no-op. See
                    # `_apply_point_request_transition`'s own docstring for
                    # what it does to `look_started_sim` and why.
                    if crew_console.point_request_transition is not None:
                        runner.optic_state = _apply_point_request_transition(
                            runner.optic_state,
                            crew_console.point_request_transition,
                        )
                        crew_console.point_request_transition = None
                connection.report_success()
            except Exception as exc:
                # Deliberately bare-ish: anything at all, because the
                # alternative is a dead crew member the pilot cannot see.
                # `logger.exception` keeps the traceback, so a real defect
                # is still diagnosable after the flight rather than hidden
                # -- but a dead collector is not a defect, and repeating
                # its traceback every poll buries the ones that are.
                if _is_connection_loss(exc):
                    connection.report_failure(exc)
                else:
                    logger.exception("crew-text poll cycle failed; continuing")
            next_tick = _wait_for_next_tick(
                stop_event,
                next_tick,
                poll_interval_s,
                wake=(
                    crew_console.audio_events.wake
                    if crew_console.audio_events is not None
                    else None
                ),
            )
    finally:
        if automatic_status is not None:
            automatic_status.observe(None, {}, {})
        if recovery_radio is not None:
            recovery_radio.refresh(None, None, {})
        wingbrain_manager.shutdown()
        _log_live_los_coverage_summary(runner.sources)
        if trace_writer is not None:
            trace_writer.close()
        if belief_truth_writer is not None:
            belief_truth_writer.close()
        if slew_trace_writer is not None:
            slew_trace_writer.close()
        if runner.world_model_conn is not None:
            runner.world_model_conn.close()


def _run_crew_text_repl(
    runner: ConsolePerceptionRunner,
    crew_console: CrewConsole,
) -> None:
    """The crew session's foreground REPL: reads one line at a time from
    stdin and dispatches it into `CrewConsole.handle_line`.

    **Never copies `runner.enrichment`**: `ConsolePerceptionRunner.
    enrichment` is built by the poll thread (a separate real thread from
    this REPL loop) and holds *that thread's* `sqlite3.Connection`, which is
    thread-affine. Any enrichment-aware command run from this thread would
    then query that connection and raise `sqlite3.ProgrammingError`.
    Instead this builds a REPL-thread-local `sqlite3.Connection`/
    `EnrichmentContext`, lazily, the first time `runner.last_ownship_state`
    is available, and refreshes its `ownship` from that field before every
    command. Two separate connections/caches (poll thread's and REPL
    thread's) rather than one shared one -- an accepted cost.

    **The store follows `runner.world_model_store`**, read before every
    command, rather than a theatre/path bound at startup: the poll thread
    switches it when DCS reports a different theatre (`_maybe_switch_
    theatre`), and with `--world-model-dir` alone there is none at all
    until DCS has reported one. A changed pair reopens this thread's own
    connection; `None` leaves no enrichment, which only refusal mode sees."""
    repl_conn: sqlite3.Connection | None = None
    repl_store: tuple[str, Path] | None = None
    repl_enrichment: EnrichmentContext | None = None
    try:
        for line in sys.stdin:
            now_sim = runner.last_t_sim if runner.last_t_sim is not None else 0.0
            store = runner.world_model_store
            if store != repl_store:
                if repl_conn is not None:
                    repl_conn.close()
                repl_conn = None
                repl_enrichment = None
                repl_store = store
            if store is not None and runner.last_ownship_state is not None:
                if repl_conn is None:
                    repl_conn = open_world_model(store[1])
                if repl_enrichment is None:
                    repl_enrichment = EnrichmentContext(
                        conn=repl_conn,
                        theatre=store[0],
                        ownship=runner.last_ownship_state,
                    )
                else:
                    repl_enrichment.ownship = runner.last_ownship_state
            crew_console.enrichment = repl_enrichment
            crew_console.handle_line(line, now_sim=now_sim)
    except KeyboardInterrupt:
        pass
    finally:
        if repl_conn is not None:
            repl_conn.close()


DEFAULT_SPEECH_LOG_PATH = Path("logs/speech.jsonl")


def _resolve_speech_log_path(
    *,
    speech_log: Path | None,
    no_speech_log: bool,
) -> Path | None:
    """Decide what `--speech-log` should end up pointing at, after
    argparse's own mutual-exclusivity check has already run.

    An ordinary sortie (no explicit `--speech-log`, no `--no-speech-log`)
    gets `DEFAULT_SPEECH_LOG_PATH` without the user having to remember a
    flag -- that is precisely when the garbled-transcript data this file
    exists for gets produced. `--no-speech-log` opts back out; an explicit
    `--speech-log` always wins. The crew session and speech input are both
    unconditional, so every run is "an ordinary sortie" in that sense.

    Directory creation happens at startup, once, rather than per write --
    so an unwritable location degrades to no log (reported on stderr)
    instead of crashing a sortie over a debug artifact. The `mkdir` below
    covers only the default path; `_per_run_log_paths` does the same for
    all three resolved logs, including an explicit `--speech-log`. So the
    policy is uniform: a missing parent is created wherever the path came
    from, and a parent that cannot be created costs that one log, reported
    once on stderr by `_per_run_log_paths`, not per write and not silently.
    `SpeechLogWriter.write`'s own per-call try/except
    (`CrewConsole._log_transcript`) still catches a path that goes bad
    mid-sortie; it is simply not the first thing a missing parent hits.

    The `mkdir` here is therefore a strictly earlier report of a condition
    `_per_run_log_paths` would also catch, and what it buys is cosmetic
    rather than structural: a speech-log-specific message, raised before
    the generic per-log one. It is **not** what keeps the "writing <path>"
    startup line honest -- `per_run_log_path` uses `Path.with_name`, so the
    parent is identical and `_per_run_log_paths`' own `resolve` mkdirs the
    same directory and returns `None` on any of `_RESOLVE_FAILURES`,
    `OSError` among them: with `logs` occupied by a regular file,
    `_per_run_log_paths` alone reports the failure and returns `(None,
    None, None)`.
    """
    if speech_log is not None:
        return speech_log
    if no_speech_log:
        return None
    try:
        DEFAULT_SPEECH_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(
            f"speech-log: could not create default log directory "
            f"{DEFAULT_SPEECH_LOG_PATH.parent} ({exc}); continuing without "
            f"a speech log",
            file=sys.stderr,
        )
        return None
    return DEFAULT_SPEECH_LOG_PATH


#: Every exception type a statement inside `_per_run_log_paths.resolve`
#: can raise, enumerated per statement rather than collected by symptom.
#: The tuple is named and sits here so that adding a fourth `pathlib`
#: call to that closure means extending a list that is visibly incomplete,
#: instead of adding a silent fourth way for `main()` to die before the
#: crew starts -- a guard that catches most statements' exception types
#: but misses one is exactly the failure this list exists to prevent.
#:
#: * `Path.expanduser()` -- `RuntimeError`, when the first component is
#:   `~<user>` and that user has no resolvable home (a mistyped `~sgotz`
#:   for `~sg`). Bare `~` with `HOME` unset does *not* raise: Python 3.14
#:   falls back to `pwd`.
#: * `per_run_log_path()` -> `run_stamp()` -> `time.localtime()` --
#:   `OverflowError` for a `when` outside the platform's `time_t`, and
#:   `ValueError` for a NaN. Not reachable from `argv` (there is no
#:   `--when` flag, only the keyword argument the tests pass), so this one
#:   is guarded rather than argued away: the closure's contract is about
#:   every statement in it, not only the argv-driven ones.
#: * `per_run_log_path()` -> `Path.with_name()` -- `ValueError`, when the
#:   final component is empty, e.g. `.`, `/` or an empty string.
#: * `Path.mkdir()` -- `OSError`, for every filesystem reason: a
#:   non-directory already in the way, a read-only mount, a permission
#:   denial. **Also `ValueError`**, for an embedded null byte -- this list
#:   is the next author's checklist, so it must not attribute that type to
#:   `with_name` alone.
_RESOLVE_FAILURES = (OSError, OverflowError, RuntimeError, ValueError)


def _per_run_log_paths(
    *,
    detection_trace: Path | None,
    belief_truth_log: Path | None,
    speech_log: Path | None,
    when: float | None = None,
) -> tuple[Path | None, Path | None, Path | None]:
    """Give each of the three JSONL logs this run's own filename -- see
    `run_log_paths.per_run_log_path` for why timestamping rather than
    truncating.

    **One stamp for all three**, taken once here rather than per writer, so
    a sortie's detection trace, belief-truth log and speech log carry the
    same name component and a reader can tell at a glance which three files
    belong to one flight. A run that straddled midnight, or three writers
    opened a second apart, would otherwise produce three unrelated-looking
    names.

    `None` passes through as `None` -- every one of these logs is off by
    default.

    **Expands `~` and creates each resolved path's parent directory**,
    which is the other half of applying path policy at the CLI boundary
    rather than inside the writers. The expansion is here, once, rather
    than on each of the three `argparse` flags: `pathlib.Path` does not
    expand `~`, so without it the `mkdir` below would create a directory
    literally named `~` in the working directory. Nothing else does
    either: `per_run_log_path` only
    renames, and `DetectionTraceWriter.__init__` /
    `BeliefTruthLogWriter.__init__` call `path.open("a")` with no guard --
    so a missing parent is a `FileNotFoundError` raised at construction,
    *before* either writer's own write-failure reporting can fire, and the
    crew does not start at all. The run scripts point at `logs/`, which is
    gitignored and therefore absent in a fresh clone, so this is the
    ordinary case rather than an edge one.

    A path that cannot be resolved to a writable file degrades that one log
    to `None` with a line on stderr, mirroring `_resolve_speech_log_path`
    above: an unwritable log should cost the sortie its trace, not its
    crew. The writers keep their "handed an exact path, writes exactly
    there" property either way.

    **Four exception types, from four statements**, because these three
    adjacent `pathlib` calls raise three unrelated types and `run_stamp`
    a fourth: see `_RESOLVE_FAILURES` above, which enumerates them per
    statement and is the only list of them. Every statement in `resolve`
    *that can fail* is inside the one guard -- the assignments are not, and
    `reported_parent = path.parent` is deliberately outside it (it is pure:
    no syscall, and it does not raise for `.`, `/`, `''`, `//`, an embedded
    null byte or `~nosuchuser/x`) -- because a `--detection-trace .` or
    `'~nosuchuser/trace.jsonl'` that killed `main()` with a traceback
    would escape this policy rather than apply it. The enumeration is
    written down next to the guard so a missing type is not rediscovered
    one round at a time."""
    stamp_at = time.time() if when is None else when

    def resolve(path: Path | None, flag: str) -> Path | None:
        if path is None:
            return None
        # Bound before the `try`, so that no statement inside it can leave
        # the handler reaching for a name that statement was supposed to
        # bind. Needing the expanded parent in the message is exactly what
        # pushed `expanduser()` outside the guard last round and let its
        # `RuntimeError` escape; one guard over every statement is what
        # makes the degrade policy total, so the message has to stop
        # depending on how far the body got. Re-pointed at the expanded
        # parent the moment it exists, because a failing `~/x.jsonl` wants
        # `/home/you` reported, not `~`.
        reported_parent = path.parent
        try:
            expanded = path.expanduser()
            reported_parent = expanded.parent
            stamped = per_run_log_path(expanded, stamp_at)
            stamped.parent.mkdir(parents=True, exist_ok=True)
        except _RESOLVE_FAILURES as exc:
            print(
                f"{flag}: could not create log directory {reported_parent} "
                f"({exc}); continuing without this log",
                file=sys.stderr,
            )
            return None
        return stamped

    return (
        resolve(detection_trace, "detection-trace"),
        resolve(belief_truth_log, "belief-truth-log"),
        resolve(speech_log, "speech-log"),
    )


def _resolve_group_trace_log_path(
    group_trace: Path | None, when: float | None = None
) -> Path | None:
    """Apply `_per_run_log_paths`'s own policy (stamp, expand `~`, create
    the parent directory, degrade to `None` on any of `_RESOLVE_FAILURES`
    rather than crash the sortie) to `--group-trace`, the fourth per-run
    JSONL log.

    **A sibling function, not a fifth parameter on `_per_run_log_paths`
    itself.** That function's four-exception guard and "one stamp for all
    three" framing are exercised by existing tests
    (`tests/test_run_log_paths.py`) written against a three-log arity;
    widening its signature and return tuple would require rewriting every
    one of those call sites' unpacking for a mechanical reason that has
    nothing to do with what they test. The policy itself -- the thing worth
    not duplicating by hand -- is the `resolve` closure's logic, reproduced
    here verbatim rather than factored out, since factoring it out from
    inside `_per_run_log_paths` would touch that function's body for the
    same reason widening its signature would.

    The one divergence from "one stamp for all three": this log gets its
    own `time.time()` call when `when` is `None`, a handful of
    nanoseconds away from `_per_run_log_paths`'s own default stamp rather
    than bit-for-bit identical. Both calls happen within the same `main()`
    invocation before the poll loop starts, so the two timestamps never
    disagree at the second resolution `RUN_STAMP_FORMAT` actually renders
    at, in practice -- and an explicit `when` (what every test above
    passes) makes the two identical by construction regardless."""
    if group_trace is None:
        return None
    stamp_at = time.time() if when is None else when
    reported_parent = group_trace.parent
    try:
        expanded = group_trace.expanduser()
        reported_parent = expanded.parent
        stamped = per_run_log_path(expanded, stamp_at)
        stamped.parent.mkdir(parents=True, exist_ok=True)
    except _RESOLVE_FAILURES as exc:
        print(
            f"group-trace: could not create log directory {reported_parent} "
            f"({exc}); continuing without this log",
            file=sys.stderr,
        )
        return None
    return stamped


def _resolve_mission_memory_log_path(
    mission_memory_path: Path | None, when: float | None = None
) -> Path | None:
    """`_resolve_group_trace_log_path`'s own sibling for `--mission-memory`
    -- same reasoning, same reproduced-rather-than-shared policy body, same
    "its own `time.time()` call" divergence. See that function's docstring
    for why this is a sibling rather than a fifth/sixth parameter on
    `_per_run_log_paths`."""
    if mission_memory_path is None:
        return None
    stamp_at = time.time() if when is None else when
    reported_parent = mission_memory_path.parent
    try:
        expanded = mission_memory_path.expanduser()
        reported_parent = expanded.parent
        stamped = per_run_log_path(expanded, stamp_at)
        stamped.parent.mkdir(parents=True, exist_ok=True)
    except _RESOLVE_FAILURES as exc:
        print(
            f"mission-memory: could not create log directory {reported_parent} "
            f"({exc}); continuing without this log",
            file=sys.stderr,
        )
        return None
    return stamped


def _resolve_slew_trace_log_path(
    slew_trace_path: Path | None, when: float | None = None
) -> Path | None:
    """`_resolve_group_trace_log_path`'s own sibling for `--slew-trace` --
    same reasoning, same reproduced-rather-than-shared policy body, same
    "its own `time.time()` call" divergence. See that function's docstring
    for why this is a sibling rather than a parameter on
    `_per_run_log_paths`."""
    if slew_trace_path is None:
        return None
    stamp_at = time.time() if when is None else when
    reported_parent = slew_trace_path.parent
    try:
        expanded = slew_trace_path.expanduser()
        reported_parent = expanded.parent
        stamped = per_run_log_path(expanded, stamp_at)
        stamped.parent.mkdir(parents=True, exist_ok=True)
    except _RESOLVE_FAILURES as exc:
        print(
            f"slew-trace: could not create log directory {reported_parent} "
            f"({exc}); continuing without this log",
            file=sys.stderr,
        )
        return None
    return stamped


def _resolve_expected_area_log_path(
    expected_area_log_path: Path | None, when: float | None = None
) -> Path | None:
    """`_resolve_group_trace_log_path`'s own sibling for
    `--expected-area-log` -- the seventh per-run JSONL log, same reasoning,
    same reproduced-rather-than-shared policy body, same "its own
    `time.time()` call" divergence. See that function's docstring for why
    this is a sibling rather than a parameter on `_per_run_log_paths`."""
    if expected_area_log_path is None:
        return None
    stamp_at = time.time() if when is None else when
    reported_parent = expected_area_log_path.parent
    try:
        expanded = expected_area_log_path.expanduser()
        reported_parent = expanded.parent
        stamped = per_run_log_path(expanded, stamp_at)
        stamped.parent.mkdir(parents=True, exist_ok=True)
    except _RESOLVE_FAILURES as exc:
        print(
            f"expected-area-log: could not create log directory "
            f"{reported_parent} ({exc}); continuing without this log",
            file=sys.stderr,
        )
        return None
    return stamped


def _configure_logger_for_main() -> None:
    """Give this module's own `logger` (`logging.getLogger(__name__)`,
    above) a level and a handler, so `_log_live_los_coverage_summary`'s
    end-of-run line and `_warn_live_los_coverage_gap_once`'s transition
    warning are actually visible on a real run.

    **Why this is needed at all**: nothing else in this codebase configures
    logging, so with no handler attached anywhere in the hierarchy, Python
    falls back to `logging.lastResort`, whose threshold is `WARNING` (30)
    -- `logger.warning(...)` calls would print by accident of that
    fallback, but every `logger.info(...)` call, including the coverage
    summary's unconditional `0/N` line, would be silently dropped on every
    real sortie. `_configure_logger_for_main()` runs once, unconditionally,
    at the top of `main()`, before any flag is read, so this covers the one
    entry point regardless of which flags are given.

    **Deliberately scoped to this module's own logger instance, never
    `logging.basicConfig`/the root logger.** `main()` is this subproject's
    own standalone entrypoint (`python -m body ...`), so touching
    logging configuration here is defensible -- but a global
    `basicConfig` call would do two things this does not want: clobber
    a host application's own logging setup if this module were ever
    imported into a larger process instead of run standalone, and raise
    *every other module's* logger to `INFO` as a side effect, which would
    turn on `perception.hybrid_source`'s per-dropped-detection `INFO` line
    globally -- a flood. Named loggers (`logging.getLogger(__name__)`) are
    independent of each other unless one's name is a dotted child of
    another's; `"logger"` (this module's `__name__` when run via `python
    -m body`) is not a parent of `"perception.hybrid_source"` or
    `"belief.crew_console"`, so this call cannot reach them.

    Clears and re-adds this logger's own handler on every call rather than
    checking `if not logger.handlers:` first -- idempotent in production
    (`main()` runs this exactly once per process), and correct under
    repeated in-process calls in tests, where a guard would bind the
    handler's `StreamHandler` to whichever `sys.stderr` was current on the
    *first* call and never see a later test's `capsys`-substituted stream
    again."""
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def main() -> None:
    """CLI entrypoint: `python -m body --aircraft-layer-url ... --theatre
    ... --world-model-db ...` -- polls `ConsolePerceptionRunner.run_once()`
    on a fixed interval against a real `HybridPerceptionSource` and
    (PB-1.5) `NakedEyePerceptionSource` until interrupted. Not exercised
    by automated tests (a live/replay-loop driver, same posture as
    `aircraft-layer/src/collector/__main__.py`'s own untested `main()`);
    `ConsolePerceptionRunner`'s, `HybridPerceptionSource`'s, and
    `NakedEyePerceptionSource`'s own logic is.

    First line is `_configure_logger_for_main()` -- see its own docstring
    for why logging needs configuring here at all."""
    _configure_logger_for_main()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--print-tuning",
        action="store_true",
        help=(
            "print every tuning.py-registered constant's resolved value, "
            "default, status, and (if rejected) the reason, then exit 0 -- "
            "plans/configurable-constants/plan.md, 'Verifying a changed "
            "value took effect'. The only flag that works without "
            "--aircraft-layer-url, since nothing else runs."
        ),
    )
    parser.add_argument(
        "--aircraft-layer-url",
        default=None,
        help=(
            "aircraft-layer LAN API base URL, e.g. http://192.168.1.50:7791 "
            "-- required unless --print-tuning is given"
        ),
    )
    parser.add_argument(
        "--theatre",
        default=None,
        help=(
            "DCS theatre name for world-object lat/lon -> DCS x/z conversion, "
            "e.g. Syria. Together with --world-model-db: a fixed store at "
            "startup (needed for small test regions like latakia-20km/"
            "gemerek-20km). Normally omitted -- give --world-model-dir and "
            "the theatre is read from DCS at mission start."
        ),
    )
    parser.add_argument(
        "--world-model-db",
        default=None,
        type=Path,
        help=(
            "path to a built world-model region .sqlite (see body-layer/CLAUDE.md's "
            "world-model seam note) -- NakedEyePerceptionSource's visibility filter "
            "needs it for the terrain line-of-sight gate. Only with --theatre; "
            "see --world-model-dir for the usual form."
        ),
    )
    parser.add_argument(
        "--world-model-dir",
        default=None,
        type=Path,
        help=(
            "directory holding per-theatre full-theatre world-model stores, named "
            "<theatre.lower()>-full.sqlite. The usual form, on its own: the "
            "theatre is read from DCS's mission-start event (the latest one at "
            "startup, then each mission (re)start) and the matching store is "
            "loaded then; until DCS has named a theatre, perception is off and "
            "every player command is answered 'system error, world model not "
            "loaded'. Also optional alongside --theatre/--world-model-db, "
            "which then only give the initial store: a mission-start event "
            "naming a different theatre switches to "
            "<dir>/<theatre.lower()>-full.sqlite (BL-15 Stage 3). Without it, "
            "a theatre DCS reports that differs from the initial one has "
            "nowhere to resolve a store from and enters that same refusal mode "
            "until the next mission (re)start resolves successfully."
        ),
    )
    parser.add_argument(
        "--poll-interval-s",
        type=float,
        default=_DEFAULT_POLL_INTERVAL_S,
        help="seconds between poll ticks",
    )
    parser.add_argument(
        "--mission-interpreter-url",
        default=None,
        help=(
            "mission-interpreter's MI service base URL, e.g. "
            "http://127.0.0.1:7802 (plans/bl15-mission-start/"
            "plan-stage2.md Stages 5-6) -- optional: omitted (default) "
            "means no per-mission route/reading is ever fetched, a true "
            "no-op, same as every other additive flag in this CLI. With "
            "it given but the MI service unreachable, body-layer still "
            "runs unaffected (perception/flight/everything else) -- "
            "only a cold start eventually says 'Unable briefing.' once "
            "MI_UNREACHABLE_GIVE_UP_S has elapsed."
        ),
    )
    parser.add_argument(
        "--brain-client",
        choices=("http", "debug", "null"),
        default="debug",
        help=(
            "which belief.escalation.BrainClient handles escalated "
            "utterances -- 'http' (plans/brain-layer/"
            "plan.md) talks to a running brain-layer instance over "
            "--brain-url and speaks real replies; 'debug' (default) "
            "prints escalations to stderr and never speaks; 'null' is "
            "silent. 'http' requires --brain-url."
        ),
    )
    parser.add_argument(
        "--brain-url",
        default=None,
        help=(
            "brain-layer base URL, e.g. http://127.0.0.1:7796 -- required "
            "together with --brain-client http, unused otherwise"
        ),
    )
    parser.add_argument(
        "--audio-adapter-url",
        default=None,
        help=(
            "audio-adapter base URL, e.g. http://127.0.0.1:7795 -- "
            "required (BL-B96: speech in/out are always on). If the "
            "adapter is unreachable at startup or at any point during the "
            "sortie, body-layer warns once and keeps trying -- everything "
            "else (perception, belief, voice-command dispatch, mission "
            "memory) runs unaffected; Petrovich simply stays silent until "
            "it answers."
        ),
    )
    parser.add_argument(
        "--rules-dir",
        type=Path,
        default=DEFAULT_RULES_DIR,
        help=(
            "directory of config/rules/*.lua rule files (plans/"
            "speech-rules/plan.md, [[BL-17]]) -- always on, not a debug "
            "flag; defaults to the shipped config/rules/. Reloaded at "
            "every mission (re)start, so editing a rule file needs only "
            "a mission restart, never a body-layer restart."
        ),
    )
    parser.add_argument(
        "--print-rules",
        action="store_true",
        help=(
            "load --rules-dir standalone and print every id/pattern/"
            "failure, then exit 0 -- works without --aircraft-layer-url, "
            "like --print-tuning. With --audio-adapter-url also pushes "
            "the loaded rules and prints the adapter's accepted/rejected "
            "verdict (D11: checking an edit without flying)."
        ),
    )
    parser.add_argument(
        "--speech-log",
        type=Path,
        default=None,
        help=(
            "write one JSON line per recognised transcript to this path -- "
            "what was heard, the seven recognition fields, and what was done "
            "about it (act/confirm/say_again/fallthrough). The answer to "
            "'why did nothing happen when I said that': an utterance matching "
            "no command otherwise reaches only the brain-layer stand-in, "
            f"which does nothing. Defaults on ({DEFAULT_SPEECH_LOG_PATH}, "
            "created if absent, appended across sorties) even without this "
            "flag -- pass it only to log somewhere else. See --no-speech-log "
            "to suppress the default instead."
        ),
    )
    parser.add_argument(
        "--no-speech-log",
        action="store_true",
        help=(
            "suppress --speech-log's default sink; mutually exclusive "
            "with --speech-log."
        ),
    )
    parser.add_argument(
        "--detection-trace",
        type=Path,
        default=None,
        help=(
            "write a per-poll, per-object naked-eye visibility gate trace "
            "(JSONL) to this path -- BL-9, plans/bl9-debug-visualization/"
            "plan.md. Answers 'why did Petrovich not see that' after a "
            "flight: reduce it with body-layer/tools/"
            "summarize_detection_trace.py. Defaults off, a true no-op "
            "when absent."
        ),
    )
    parser.add_argument(
        "--group-trace",
        type=Path,
        default=None,
        help=(
            "write one JSON line per belief.groups.GroupStore.reconcile "
            "resolution outcome (overlap/property/found/expired) to this "
            "path -- BL-12 amendment A4, plans/group-contact-identity/"
            "plan.md. Answers 'how often did a group survive by matching "
            "remembered properties rather than its own members' -- the "
            "only way D5's rarity claim and BL-B50's lapse condition "
            "(membership flipping on consecutive ticks) are checkable from "
            "an actual sortie rather than from a wrong spoken line in "
            "flight. Defaults off, a true no-op when absent."
        ),
    )
    parser.add_argument(
        "--slew-trace",
        type=Path,
        default=None,
        help=(
            "write one JSON line per poll to this path -- desired vs. "
            "actual sight aim (azimuth/elevation), the readback source "
            "('readback' or 'model'), the error, OBSERV commanded/"
            "observed, and optic mode -- BL-B66 Stage 4b, plans/"
            "9k113-effectors/plan.md. Data for BL-B80's rate-loop "
            "tuning; reduce with .claude/skills/sortie-log-triage. "
            "Defaults off, a true no-op when absent."
        ),
    )
    parser.add_argument(
        "--expected-area-log",
        type=Path,
        default=None,
        help=(
            "write one JSON line per belief.expected_area check opened "
            "and one per verdict resolve_checks reaches (verdict, "
            "relocation line, cannot-look cause) to this path -- "
            "plans/expected-area-look/plan.md Pass 3. Answers how often "
            "the trigger fires in flight (the plan's own top-listed open "
            "risk) and whether a busy scene crowds the hold out of the "
            "shared glass budget; reduce with .claude/skills/"
            "sortie-log-triage. Defaults off, a true no-op when absent."
        ),
    )
    parser.add_argument(
        "--eyesight-view",
        action="store_true",
        help=(
            "print a live top-down ASCII view of what Petrovich is looking "
            "at and with what, redrawn every poll -- a debug/calibration "
            "instrument (todo/todo.md's 'Added 2026-09-25 (user)' entry), "
            "deliberately allowed to show ground truth alongside belief "
            "(see eyesight_view.py's module docstring). Defaults off, a "
            "true no-op when absent. Offline: body-layer/tools/"
            "eyesight_replay.py replays a --detection-trace JSONL file "
            "with no live DCS session at all."
        ),
    )
    parser.add_argument(
        "--eyesight-view-radius-m",
        type=float,
        default=EYESIGHT_DEFAULT_RADIUS_M,
        help=(
            "--eyesight-view's display radius in metres (default 5000m, "
            "user direction -- a display-scale choice, not the naked-eye "
            "channel's own 10000m detection cap). A contact beyond this "
            "radius is never dropped: it is marked at the canvas rim and "
            "listed in the frame's trailing legend with its exact bearing/"
            "range."
        ),
    )
    parser.add_argument(
        "--pov-view",
        action="store_true",
        help=(
            "print a live forward-POV ASCII view of the current optic's "
            "field of view/boresight and what Petrovich detects through "
            "it, redrawn every poll -- the forward-looking twin of "
            "--eyesight-view, same debug/calibration posture (may show "
            "ground truth, see pov_view.py's module docstring). Ignores "
            "units outside the player bubble. Defaults off, a true no-op "
            "when absent. When combined with --eyesight-view, the two "
            "frames share one terminal's line budget and print together."
        ),
    )
    parser.add_argument(
        "--mission-memory",
        type=Path,
        default=None,
        help=(
            "write one JSON line per mission-memory entry (group/air-"
            "defence identifications, pilot-ordered marks, being-fired-"
            "on events) to this path -- BL-8, plans/bl8-mission-memory/"
            "plan.md. An append-only, per-sortie record of what Petrovich "
            "saw/marked/was shot at, written from settled belief after "
            "every poll's ContactStore.tick(); the in-flight read half is "
            "in-memory only and not wired by this flag. Defaults off, a "
            "true no-op when absent."
        ),
    )
    parser.add_argument(
        "--belief-truth-log",
        type=Path,
        default=None,
        help=(
            "write a per-poll, per-contact ground-truth/belief consistency "
            "log (JSONL) to this path -- catches drift between what "
            "Petrovich believes and what is actually there (position, "
            "cardinality, classification) automatically rather than "
            "relying on a pilot noticing, which is how the 2026-09-24 "
            "87.5km-callout defect went unnoticed for a whole sortie "
            "(plans/position-belief-runaway/debug.md). Prints a loud "
            "stderr tripwire line for the physically-impossible cases "
            "(believed range beyond the naked-eye channel's own detection "
            "cap, or a position error far beyond the contact's own stated "
            "uncertainty) -- see belief_truth_log.py's module docstring. "
            "Defaults off, a true no-op when absent."
        ),
    )
    parser.add_argument(
        "--forest-occlusion",
        action=argparse.BooleanOptionalAction,
        default=False,
        help=(
            "gate 5 of visibility.check_visibility: a ground unit inside a "
            "mapped forest landcover polygon is not detected -- flat and "
            "binary, no directionality, no altitude term -- plans/"
            "forest-occlusion/plan.md Stage 1-2, specification docs/"
            "acceptance/2026-10-13-tree-cover-direction.md. Defaults off, "
            "a true no-op when absent (--no-forest-occlusion makes that "
            "explicit)."
        ),
    )
    parser.add_argument(
        "--debug-log",
        action="store_true",
        help="log fired triggers and executed rule IDs to stdout",
    )
    parser.add_argument(
        "--debug-api",
        action="store_true",
        help=(
            "testing aid: serve GET /debug/state, GET /debug/said and POST "
            f"/debug/wingman on 127.0.0.1:{DEBUG_API_DEFAULT_PORT} -- "
            "debug_api.py. Petrovich's commands go in through "
            "audio-adapter's --debug-api (POST /debug/say). "
            "Defaults off, a true no-op when absent."
        ),
    )
    parser.add_argument(
        "--waypoint-api-host",
        default=None,
        help=(
            "serve the waypoint API (DELETE/POST /waypoints, waypoint_api.py) "
            "on this address, e.g. 0.0.0.0 for the LAN -- mission-interpreter's "
            "Send writes the mission waypoints there (plans/waypoints/plan.md). "
            "Default: off; Petrovich still loads the mission route's waypoints."
        ),
    )
    parser.add_argument(
        "--waypoint-api-port",
        type=int,
        default=WAYPOINT_API_DEFAULT_PORT,
        help=f"waypoint API port (default: {WAYPOINT_API_DEFAULT_PORT})",
    )
    parser.add_argument(
        "--audio-events-host",
        default=None,
        help=(
            "serve the audio-event listener (POST /audio/events, "
            "audio_events_api.py) on this address -- audio-adapter reports "
            "there when each spoken line ends (plans/ac-b6-playback-stopped/"
            "plan.md). Default: off; Petrovich paces speech on his estimate."
        ),
    )
    parser.add_argument(
        "--audio-events-port",
        type=int,
        default=AUDIO_EVENTS_DEFAULT_PORT,
        help=f"audio-event listener port (default: {AUDIO_EVENTS_DEFAULT_PORT})",
    )
    parser.add_argument("--radio-url", help="simulated radio service URL")
    args = parser.parse_args()

    # Validate the override file against the full config/defaults.toml
    # registry (independent of import order) and render the result --
    # before any other validation, since --print-tuning must work
    # standalone. This call also builds the live registry's final
    # classification: every tunable module above has already been imported
    # by the time this line runs.
    tuning_resolution = validate_against_defaults()
    if args.print_tuning:
        print(render_print_tuning(tuning_resolution))
        return
    if args.print_rules:
        # Standalone, like --print-tuning: no --aircraft-layer-url needed. A
        # throwaway `CrewConsole` is built only so the action registry has
        # something to close over (`ActionContext.console`); nothing is ever
        # dispatched through it here.
        rules_sandbox = RuleSandbox()
        rules_ctx = ActionContext(console=CrewConsole(store=ContactStore()))
        rule_set = _load_rules(args.rules_dir, rules_sandbox, rules_ctx)
        print(f"loaded {len(rule_set.rules)} rule(s) from {args.rules_dir}:")
        for rule_id, patterns, category in sorted(rule_set.ids_and_pattern_lists()):
            print(f"  {rule_id} [{category}]: {' | '.join(patterns)}")
        for failure in rule_set.failures:
            where = (
                f" (rule {failure.rule_id!r})" if failure.rule_id is not None else ""
            )
            print(f"  FAILED {failure.file}{where}: {failure.reason}")
        if args.audio_adapter_url is not None:
            push_client = AudioAdapterClient(base_url=args.audio_adapter_url)
            try:
                result = push_client.put_rules(
                    rule_set.version, rule_set.ids_and_pattern_lists()
                )
            except AudioAdapterError as exc:
                print(f"PUT /rules failed: {exc}")
            else:
                print(f"adapter accepted: {sorted(result.accepted)}")
                for rule_id, reason in result.rejected:
                    print(f"  REJECTED {rule_id}: {reason}")
                if result.prompt_truncated:
                    print(
                        "  WHISPER PROMPT OVER BUDGET, whisper drops: "
                        + " ".join(result.prompt_truncated)
                    )
        return
    print(render_startup_block(tuning_resolution))

    if args.aircraft_layer_url is None:
        parser.error(
            "--aircraft-layer-url is required (omit only together with "
            "--print-tuning/--print-rules)"
        )
    if args.audio_adapter_url is None:
        parser.error(
            "--audio-adapter-url is required (omit only together with "
            "--print-tuning/--print-rules) -- BL-B96: speech in/out are always on"
        )
    if args.speech_log is not None and args.no_speech_log:
        parser.error("--speech-log is mutually exclusive with --no-speech-log")
    if args.brain_client == "http" and args.brain_url is None:
        parser.error("--brain-client http requires --brain-url")

    # Two forms only. The theatre is never derived from a startup-loaded
    # artifact: that would leave a window from process start until the
    # first mission-start event in which `_maybe_switch_theatre`'s own
    # theatre-match check (body.py's own security ordering, below) was
    # bypassed entirely. `theatre`/`world_model_db` stay `None` for the
    # second, `--world-model-dir` alone: the theatre is not known until the
    # poll loop reads it from DCS's own mission-start event
    # (`_check_for_new_mission`), and the store is resolved from it then,
    # by the same `_maybe_switch_theatre` that handles a live theatre
    # change.
    theatre: str | None = None
    world_model_db: Path | None = None
    if args.theatre is not None and args.world_model_db is not None:
        theatre = args.theatre
        world_model_db = args.world_model_db
    elif args.world_model_dir is not None:
        if not args.world_model_dir.is_dir():
            parser.error(f"--world-model-dir {args.world_model_dir} is not a directory")
        print(
            "theatre: not given -- waiting for DCS to report it at mission start",
            file=sys.stderr,
        )
    else:
        parser.error(
            "give --world-model-dir (theatre is then read from DCS at mission "
            "start), or both --theatre and --world-model-db"
        )

    # Mismatch guard, independent of how theatre was resolved: the
    # resolved store's own built region must agree with the resolved
    # theatre -- catches "pointed --theatre Syria at an Afghanistan
    # store" before the first poll, rather than silently applying the
    # wrong projection and producing a plausible-looking, wrong position
    # for every contact. Nothing to guard yet when the theatre comes from
    # DCS: `_maybe_switch_theatre` runs the same guard at that point.
    if world_model_db is not None:
        try:
            guard_conn = open_world_model(world_model_db)
            try:
                built_region = load_only_region(guard_conn)
            finally:
                guard_conn.close()
        except (sqlite3.Error, OSError):
            parser.error(f"world model for {theatre} not built: {world_model_db}")
        except ValueError as exc:
            parser.error(f"world model {world_model_db} is unusable: {exc}")
        if built_region is not None and (
            theatre is None or not same_theatre(built_region.theatre, theatre)
        ):
            parser.error(
                f"--world-model-db {world_model_db} was built for theatre "
                f"{built_region.theatre!r}, but the resolved theatre is "
                f"{theatre!r}"
            )
        if theatre is None or not has_projection(theatre):
            parser.error(
                f"theatre {theatre!r} has no projection: not registered and "
                f"none in {world_model_db}"
            )

    args.speech_log = _resolve_speech_log_path(
        speech_log=args.speech_log,
        no_speech_log=args.no_speech_log,
    )

    # Logs roll per mission, not per marker line: capture each per-run
    # log's pre-stamp path now, before the stamping calls below overwrite
    # `args.*` with this run's own stamped filename. A later in-process
    # mission (re)start re-stamps from these, via `_reroll_run_logs`,
    # rather than double-stamping an already-stamped name -- see that
    # function's own docstring for why the pre-stamp path has to be
    # threaded through separately. `expanduser()` can raise `RuntimeError`
    # (no such user); degrading to `None` here is harmless, since the same
    # call inside `_per_run_log_paths`/`_resolve_group_trace_log_path`/
    # `_resolve_mission_memory_log_path` immediately below fails
    # identically and already reports it on stderr for the initial stamp --
    # a `None` base below then simply means this log gets no per-mission
    # reroll, not a second, silent failure.
    def _expand_log_base(path: Path | None) -> Path | None:
        if path is None:
            return None
        try:
            return path.expanduser()
        except RuntimeError:
            return None

    detection_trace_base = _expand_log_base(args.detection_trace)
    belief_truth_log_base = _expand_log_base(args.belief_truth_log)
    speech_log_base = _expand_log_base(args.speech_log)
    group_trace_base = _expand_log_base(args.group_trace)
    mission_memory_base = _expand_log_base(args.mission_memory)
    slew_trace_base = _expand_log_base(args.slew_trace)
    expected_area_log_base = _expand_log_base(args.expected_area_log)

    # Each run writes its own files rather than appending to one that grows
    # across sorties. Applied after the default resolution above, so
    # `--speech-log`'s default and an explicit path roll alike.
    args.detection_trace, args.belief_truth_log, args.speech_log = _per_run_log_paths(
        detection_trace=args.detection_trace,
        belief_truth_log=args.belief_truth_log,
        speech_log=args.speech_log,
    )
    # A fourth per-run log, resolved by its own sibling function rather
    # than a fifth `_per_run_log_paths` parameter -- see
    # `_resolve_group_trace_log_path`'s own docstring for why.
    args.group_trace = _resolve_group_trace_log_path(args.group_trace)
    # A fifth per-run log, resolved by its own sibling function for the
    # same reason `--group-trace` has one -- see
    # `_resolve_mission_memory_log_path`'s own docstring.
    args.mission_memory = _resolve_mission_memory_log_path(args.mission_memory)
    # A sixth per-run log, same sibling-function shape.
    args.slew_trace = _resolve_slew_trace_log_path(args.slew_trace)
    # A seventh per-run log, same sibling-function shape.
    args.expected_area_log = _resolve_expected_area_log_path(args.expected_area_log)
    for label, rolled in (
        ("detection-trace", args.detection_trace),
        ("belief-truth-log", args.belief_truth_log),
        ("speech-log", args.speech_log),
        ("group-trace", args.group_trace),
        ("mission-memory", args.mission_memory),
        ("slew-trace", args.slew_trace),
        ("expected-area-log", args.expected_area_log),
    ):
        if rolled is not None:
            print(f"{label}: writing {rolled}", file=sys.stderr)

    aircraft_client = AircraftLayerClient(base_url=args.aircraft_layer_url)

    # `None` (the default, `--mission-interpreter-url` omitted) is a true
    # no-op: `_run_crew_text_poll_loop`'s own poll block below never calls
    # `advance_briefing_state` at all when this is `None`.
    mission_reading_client: MissionInterpreterClient | None = None
    if args.mission_interpreter_url is not None:
        mission_reading_client = MissionInterpreterClient(
            base_url=args.mission_interpreter_url, aircraft_client=aircraft_client
        )

    # No startup-time build: `_advance_mission_briefing` is the sole source
    # of `mission_phase_tracker`, rebuilt from the per-mission
    # route/reading the first time one loads (see
    # `ConsolePerceptionRunner.mission_phase_tracker`'s own docstring for
    # the write-thread/read-thread split that instance then relies on).
    mission_phase_tracker: MissionPhaseTracker | None = None

    brain_client: BrainClient
    if args.brain_client == "http":
        brain_client = BrainLayerClient(base_url=args.brain_url)
    elif args.brain_client == "debug":
        brain_client = DebugPrintBrainClient()
    else:
        brain_client = NullBrainClient()
    crew_runner = ConsolePerceptionRunner(
        aircraft_client=aircraft_client,
        output=None,
        mission_phase_tracker=mission_phase_tracker,
        group_trace_sink=(
            GroupTraceLogWriter(args.group_trace).write
            if args.group_trace is not None
            else None
        ),
        expected_area_log_sink=(
            ExpectedAreaLogWriter(args.expected_area_log).write
            if args.expected_area_log is not None
            else None
        ),
        # The one production call site. `ContactStore`'s own default
        # (`expected_area_checks=False`) stays off for every other
        # construction site (tests, and `ConsolePerceptionRunner`'s own
        # dataclass default), per that constructor argument's own docstring
        # on why: object-permanence continuity across an optic change is
        # real here and never in a hand-built test fixture.
        store=ContactStore(expected_area_checks=True),
    )
    # Speech in (`get_transcripts`) and out (`push_speech`) are both always
    # on, so exactly one `AudioAdapterClient` is always built.
    audio_adapter_client = AudioAdapterClient(base_url=args.audio_adapter_url)
    # Warn and keep trying, as with a bad config file (user's rule): one
    # shared ConnectionReporter for the audio adapter, covering both
    # CrewConsole._print's push path and _poll_transcripts' poll path --
    # see CrewConsole.audio_adapter_reporter's own docstring for why this
    # must be the *same* instance, not one per path.
    audio_adapter_reporter = ConnectionReporter(logger, label="audio adapter")
    # Always built and opened, since speech is unconditional. Shares
    # `audio_adapter_reporter` with `_poll_transcripts`' own poll-path
    # reporting, same reasoning as the comment above: the
    # push-failure/push-success calls happen on this worker's own
    # background thread, but through the same reporter instance.
    # The PTT hold gate gets its own `ConnectionReporter` instance, not
    # `audio_adapter_reporter`: the aircraft-layer `/ptt/state` seam and
    # the audio-adapter `/speak` seam are two independent dependencies, and
    # sharing one reporter would mean an audio-adapter outage logging as an
    # aircraft-layer one (or vice versa).
    ptt_gate = PttHoldGate(
        aircraft_client,
        # Reuses `crew_runner`'s own telemetry poll (`run_once` sets this
        # every poll) rather than issuing a second request -- staleness is
        # keyed to the telemetry feed's own freshness, not the PTT sample's,
        # since `Export.lua` sends `ptt` only on change but telemetry every
        # tick.
        telemetry_received_wall_clock_s=lambda: (
            crew_runner.last_telemetry_received_wall_clock_s
        ),
        reporter=ConnectionReporter(logger, label="ptt feed"),
    )
    speech_worker = SpeechWorker(
        audio_adapter_client, reporter=audio_adapter_reporter, ptt_gate=ptt_gate
    )
    speech_worker.open()
    # Each spoken line's end, from audio-adapter (`AC-B6`). Opened before
    # the crew exists so a bind failure stops start-up with its own error.
    audio_events: AudioEventInbox | None = None
    if args.audio_events_host is not None:
        audio_events = AudioEventInbox()
        AudioEventsApiServer(
            audio_events, host=args.audio_events_host, port=args.audio_events_port
        ).open()
    # Loaded once here, before `CrewConsole` exists, so a bad
    # registry/polled file can set `config_error_pending` at
    # construction time rather than needing a second mutation after the
    # fact.
    (
        effector_registries,
        had_config_errors,
        polled_by_aircraft,
    ) = _load_effector_config()

    def flown_registry() -> Mapping[str, EffectorDef]:
        """The latched aircraft's effector registry (BL-18); empty before
        the latch and for an aircraft without one, so a rule's write to a
        name this aircraft does not map is refused like any unknown name."""
        return effector_registries.get(crew_runner.flown_aircraft_dir() or "", {})

    # Testing aid (`debug_api.py`): with `--debug-api`, the crew session's
    # printed lines also go to a ring the debug server reads.
    said_log = (
        SaidLog(sys.stdout, lambda: crew_runner.last_t_sim) if args.debug_api else None
    )
    crew_console = CrewConsole(
        store=crew_runner.store,
        brain_client=brain_client,
        output=cast(TextIO, said_log) if said_log is not None else sys.stdout,
        aircraft_client=aircraft_client,
        tasks=crew_runner.tasks,
        speech_client=audio_adapter_client,
        speech_worker=speech_worker,
        audio_events=audio_events,
        audio_adapter_reporter=audio_adapter_reporter,
        transcript_log=(
            SpeechLogWriter(args.speech_log).write
            if args.speech_log is not None
            else None
        ),
        config_error_pending=had_config_errors,
    )

    # `ActionContext.request_effector_write`'s own closure, built here (not
    # in `rules.actions`: keeps `rules.*` from importing
    # `belief.effector_engine`/`belief.effector_registry` directly, the
    # same reason `rule_runner` is built here). Validates `name`/`value`
    # against this runtime's own loaded registry and queues the request on
    # success -- it never mutates `crew_runner.effector_state` itself:
    # `handle_command` is reachable from both the poll thread (voice) and
    # the REPL thread (typed input), so a direct read-modify-write here
    # could race the poll loop's own `effector_state` assignments below.
    # The actual `effector_engine.request_write` call happens only on the
    # poll thread, once per poll, draining `crew_console.pending_effector_
    # writes` (see that field's own docstring) immediately before
    # `advance_effectors` runs.
    # `crew_runner.last_t_sim` is `None` only before the poll loop's first
    # successful poll -- a request that arrives that early (the REPL
    # thread, in principle, before telemetry exists) degrades to the same
    # generic `reason=None` every other precondition-not-yet-met failure
    # uses, rather than inventing a new reason for an edge no shipped rule
    # can reach.
    # Queues via `crew_console.queue_effector_write` -- never by building
    # the queued-write dataclass here directly -- so the entry lands in the
    # in-flight dispatch's own buffer and is committed or discarded with it
    # (`test_body_py_never_constructs_pending_effector_write_directly` pins
    # this).
    _next_ad_hoc_request_id = itertools.count()

    def _request_effector_write(
        name: str, value_name: str, says: str | None
    ) -> dict[str, object]:
        effector_def = flown_registry().get(name)
        if effector_def is None or value_name not in effector_def.values:
            return {"ok": False, "reason": "UNKNOWN_EFFECTOR"}
        if crew_runner.last_t_sim is None:
            return {"ok": False, "reason": None}
        request_id = f"rule-{next(_next_ad_hoc_request_id)}"
        crew_console.queue_effector_write(request_id, name, value_name, says)
        return {"ok": True, "reason": None}

    # Loaded/pushed once here, after `crew_console` exists (the action
    # registry's `ActionContext` needs a live reference to close over) but
    # before the poll thread starts, so the first poll already has a real
    # `enabled_rule_ids`/`rule_runner` rather than racing the loop's own
    # first iteration. `action_file_error_pending`/`enabled_rule_ids` are
    # set directly on `crew_console` here, not passed as constructor kwargs
    # above, for exactly this ordering reason.
    # `t.row`'s registry check and `effector.execute(t)`'s hand-off, built
    # here beside `_request_effector_write` for the same reason (the
    # registry lives here; `rules.*` never imports the engine). The table is
    # queued through `crew_console` (buffer-then-commit), not enqueued here,
    # so only the poll thread touches `effector_state`.
    def _validate_effector_row(name: str, value_name: str) -> str | None:
        effector_def = flown_registry().get(name)
        if effector_def is None:
            return f"unknown effector {name!r}"
        if value_name not in effector_def.values:
            return f"effector {name!r} has no value {value_name!r}"
        return None

    def _request_effector_table(
        specs: list[TableRowSpec], step_delay_s: float | None, label: str
    ) -> str | None:
        try:
            table = _make_rule_effector_table(
                specs, step_delay_s, label, flown_registry()
            )
        except ValueError as exc:
            return f"effector.execute: {exc}"
        crew_console.queue_effector_table(table)
        return None

    # WB-2/WB-3: polled on the poll thread; rule actions and the debug API
    # only queue commands into it.
    wingbrain_manager = WingbrainManager(
        aircraft_client,
        theatre=lambda: crew_runner.theatre,
        sightline_feeds=aircraft_client,
    )
    rules_sandbox = RuleSandbox()
    rules_ctx = ActionContext(
        console=crew_console,
        request_effector_write=_request_effector_write,
        validate_effector_row=_validate_effector_row,
        request_effector_table=_request_effector_table,
        now_sim=lambda: crew_runner.last_t_sim,
        theatre=lambda: crew_runner.theatre,
        mission_phase=lambda: _mission_phase_name(crew_runner),
        look=lambda: crew_runner.rule_look,
        player_unit_sight=crew_runner.player_unit_sight,
        wingman_unit_sight=lambda number: wingbrain_manager.rule_unit_sight(
            number,
            crew_runner.last_mission_start_sequence,
            crew_runner.last_mission_start_receipt,
            crew_runner.last_t_sim,
        ),
        ownship_pair=lambda: crew_runner.ownship_pair,
        waypoint_reached=lambda: crew_runner.held_waypoint_tracker.reached(),
        sun_elevation_deg=lambda: (
            crew_runner.light_level_sun_elevation_deg
            if crew_runner.light_level_from_clock
            else None
        ),
        radio_only_commands=True,
        wingman_command=lambda data: wingbrain_manager.submit_rule(
            data, crew_runner.last_mission_start_sequence
        ),
        wingman_radio_command=lambda data, recipients, four_heard: (
            wingbrain_manager.submit_rule(
                data, crew_runner.last_mission_start_sequence, recipients, four_heard
            )
        ),
        wingman_view=wingbrain_manager.rule_view,
        wingman_belief=wingbrain_manager.belief,
        wingman_has_target=wingbrain_manager.has_target,
        wingman_formation=lambda action, args, eligible: (
            wingbrain_manager.formation_rule(
                action,
                args,
                crew_runner.last_mission_start_sequence,
                crew_runner.last_t_sim,
                eligible,
            )
        ),
        wingman_flight=lambda number: wingbrain_manager.rule_flight(
            number,
            crew_runner.last_mission_start_sequence,
            crew_runner.last_t_sim,
            crew_runner.last_ownship_state,
        ),
        wingman_contacts=lambda number: wingbrain_manager.rule_contacts(
            number,
            crew_runner.last_mission_start_sequence,
            crew_runner.last_mission_start_receipt,
            crew_runner.last_t_sim,
        ),
        flight_unit_ids=lambda: wingbrain_manager.rule_unit_ids(
            crew_runner.last_mission_start_sequence
        ),
    )
    _bind_rule_cockpit_reads(rules_ctx, effector_registries, polled_by_aircraft)
    rule_runtime = RuleRuntime(
        sandbox=rules_sandbox,
        ctx=rules_ctx,
        rules_dir=args.rules_dir,
        rule_set=_load_rules(
            args.rules_dir, rules_sandbox, rules_ctx, debug_log=args.debug_log
        ),
    )
    crew_console.action_file_error_pending = bool(rule_runtime.rule_set.failures)
    crew_console.set_enabled_rule_ids(
        frozenset(rule_runtime.rule_set.rules),
        _rule_categories(rule_runtime.rule_set),
        _rule_patterns(rule_runtime.rule_set),
    )

    def flown_type() -> str | None:
        """The latched aircraft's type, for the rules' `aircraft` option."""
        config = crew_runner.aircraft_config
        return config.type_name if config is not None else None

    def _run_rule_token(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        outcome = run_rule(
            rule_runtime.rule_set,
            token,
            slots,
            rule_runtime.sandbox,
            flown_type(),
            role=crew_console.current_crew_state().seat,
        )
        return outcome.lines, outcome.error

    crew_console.rule_runner = _run_rule_token

    def _run_trigger_rules(trigger: str, role: str) -> tuple[list[str], bool]:
        outcome = run_trigger_handlers(
            rule_runtime.rule_set, trigger, role, rule_runtime.sandbox, flown_type()
        )
        return outcome.lines, outcome.error

    crew_console.trigger_rule_runner = _run_trigger_rules
    radio_client = RadioClient(args.radio_url) if args.radio_url else None
    radio_worker = (
        RadioWorker(
            radio_client,
            read_simulated_frequency=aircraft_client.get_simulated_flight_frequency_hz,
        )
        if radio_client is not None
        else None
    )
    if radio_worker is not None:
        radio_worker.open()
    wingman_speech = (
        WingmanSpeech(radio_client, ptt_gate=ptt_gate) if radio_client else None
    )
    if wingman_speech is None:
        logger.info("wingman radio disabled (no --radio-url)")
    else:
        wingman_speech.open()
    wingman_replies = (
        WingmanReplies(wingman_speech, tuned=radio_worker.tuned)
        if wingman_speech is not None and radio_worker is not None
        else None
    )
    contact_radio = (
        ContactRadio(
            radio_worker,
            wingman_replies,
            crew_runner.store,
            lambda: crew_runner.sources,
            lambda: crew_runner.enrichment.ownship if crew_runner.enrichment else None,
            lambda: crew_runner.last_t_sim,
            wingbrain_manager.submit,
        )
        if radio_worker is not None and wingman_replies is not None
        else None
    )

    mark_radio = (
        MarkRadio(radio_worker, wingman_replies)
        if radio_worker is not None and wingman_replies is not None
        else None
    )

    def _radio_playback(
        correlation_id: str, received_at: float, finished: bool
    ) -> None:
        if wingman_replies is not None:
            wingman_replies.playback_ended(correlation_id, received_at, finished)
        if mark_radio is not None:
            mark_radio.playback_ended(correlation_id, received_at, finished)

    if contact_radio is not None:
        crew_console.wingman_share_contact = contact_radio.share
    if wingman_replies is not None:
        crew_console.wingman_playback_ended = _radio_playback
    automatic_status = (
        AutomaticStatus(wingman_speech.queue_status, callsign)
        if wingman_speech is not None
        else None
    )

    def _wingman_scope_guard(
        recipients: frozenset[int] | None, actor: int | None
    ) -> Callable[[], bool]:
        if recipients is not None and radio_worker is not None:
            return radio_worker.scope_guard(recipients, actor)
        session = (
            crew_runner.last_mission_start_sequence,
            crew_runner.last_mission_start_receipt,
        )
        member = next(
            (brain for brain in wingbrain_manager.wingbrains if brain.number == actor),
            None,
        )

        def current() -> bool:
            return session == (
                crew_runner.last_mission_start_sequence,
                crew_runner.last_mission_start_receipt,
            ) and (
                actor is None
                or member is not None
                and member in wingbrain_manager.wingbrains
            )

        return current

    wingman_radio = WingmanRadio(
        lambda: rule_runtime.rule_set,
        rule_runtime.sandbox,
        rules_ctx.wingman_scope,
        wingman_speech.say if wingman_speech is not None else None,
        flown_type,
        wingman_replies,
        lambda radio, channel: crew_runner.briefing_state.radio_preset_hz(
            radio, channel
        ),
        radio_worker.retune if radio_worker is not None else None,
        status=wingbrain_manager.status,
        request_cover_me=aircraft_client.post_cover_me,
        request_formation=wingbrain_manager.request_formation,
        flight_numbers=lambda: (brain.number for brain in wingbrain_manager.wingbrains),
        wingman_type=wingbrain_manager.aircraft_type,
        contacts=contact_radio,
        receive_mark=mark_radio.receive if mark_radio is not None else None,
        typed_command=rules_ctx.wingman_radio_command,
        scope_guard=_wingman_scope_guard,
        acknowledge_bingo=automatic_status.acknowledge
        if automatic_status is not None
        else None,
    )

    def _recovery_actor_position(number: int) -> AircraftPosition | None:
        if number == wingbrain_manager.player_number:
            own = crew_runner.last_ownship_state
            aircraft_type = flown_type()
            if own is None or aircraft_type is None:
                return None
            unit_id, _ = wingbrain_manager.rule_unit_ids(
                crew_runner.last_mission_start_sequence
            )
            return AircraftPosition(
                ("player", unit_id if unit_id is not None else number),
                aircraft_type,
                own.x,
                own.z,
                own.alt_m,
                own.t_sim,
            )
        brain = next(
            (brain for brain in wingbrain_manager.wingbrains if brain.number == number),
            None,
        )
        state = brain.state if brain is not None else None
        if (
            brain is None
            or state is None
            or state.x_m is None
            or state.z_m is None
            or brain.gone
        ):
            return None
        return AircraftPosition(
            ("wingman", brain.unit_name),
            brain.unit_type,
            state.x_m,
            state.z_m,
            state.alt_m,
            state.dcs_model_time_s,
        )

    def _run_recovery_rules(actor: int | None) -> None:
        if actor is None:
            lines, error = _run_trigger_rules(
                COCKPIT_RECOVERY_TRIGGER, crew_console.current_crew_state().seat
            )
        else:
            lines, error = wingman_radio.trigger(WINGMAN_RECOVERY_UPDATE, actor)
        if lines and crew_runner.last_t_sim is not None:
            crew_console.drain_effector_speech(crew_runner.last_t_sim, tuple(lines))
        if error:
            crew_console.action_file_error_pending = True

    flare_transport = AircraftLayerClient(
        aircraft_client.base_url, timeout_s=PRESENTATION_TIMEOUT_S
    )
    flare_presenter = FlarePresenter(
        flare_transport.post_wingman_goal, lambda: crew_runner.last_t_sim
    )
    recovery_radio = RecoveryRadio(
        radio_worker,
        now=lambda: crew_runner.last_t_sim,
        player=lambda: wingbrain_manager.player_number,
        source=_recovery_actor_position,
        status=wingbrain_manager.recovery_status,
        move=wingbrain_manager.recovery_action,
        sighting=wingbrain_manager.recovery_flare_sighting,
        present=flare_presenter.submit,
        clear_presentations=flare_presenter.clear,
        dispatch=_run_recovery_rules,
        theatre=lambda: crew_runner.theatre,
    )
    wingbrain_manager.recovery_effects = recovery_radio.effects
    rules_ctx.wingman_recovery_state = recovery_radio.state
    rules_ctx.wingman_recovery_action = recovery_radio.action
    rules_ctx.wingman_recall_follower = recovery_radio.recall_follower

    def _player_recovery_order(
        transcript: str,
        token: str,
        slots: dict[str, int | str] | None,
        addressee: RadioAddressee,
    ) -> None:
        if radio_worker is None:
            return
        if token == "wingman_rejoin_here":
            own = crew_runner.last_ownship_state
            now = crew_runner.last_t_sim
            if (
                own is None
                or now is None
                or not -0.5 <= now - own.t_sim <= SOURCE_MAX_AGE_S
            ):
                return
            point = recovery_coordinates(own.x, own.z)
            code = "recall"
        else:
            index = slots.get("index") if slots is not None else None
            ops = (
                rules_ctx.mark_ops
                if token == "wingman_rendezvous_mark"
                else rules_ctx.waypoint_ops
            )
            if (
                ops is None
                or ops.get is None
                or type(index) is not int
                or not 0 <= index <= 9999
            ):
                return
            location = ops.get(index)
            point = (
                recovery_coordinates(location.get("x"), location.get("z"))
                if location.get("found")
                else None
            )
            code = "rendezvous"
        if point is not None:
            radio_worker.transmit_recovery(
                transcript, RecoveryMessage(code, addressee or "flight", 0, *point)
            )

    def _transmit_radio_command(
        transcript: str,
        token: str | None,
        ambiguous: bool,
        slots: dict[str, int | str] | None,
        addressee: RadioAddressee,
    ) -> bool:
        if token == RADIO_SAY_AGAIN:
            if (
                radio_worker is not None
                and not ambiguous
                and slots is None
                and addressee != "flight"
            ):
                radio_worker.transmit(transcript, token, None, addressee)
            return False
        token = wingman_radio.token_for(transcript, token, ambiguous)
        if token == RADIO_CHECK_IN and (addressee != "flight" or slots is not None):
            return False
        if token in {
            "wingman_rendezvous_mark",
            "wingman_rendezvous_waypoint",
            "wingman_rejoin_here",
        }:
            _player_recovery_order(transcript, token, slots, addressee)
            return False
        if token is not None and radio_worker is not None:
            radio_worker.transmit(transcript, token, slots, addressee)
        return False

    def _send_rule_command(
        speech: str,
        token: str,
        slots: dict[str, int | str],
        recipient: int | str,
        actor: int | None,
    ) -> bool:
        if radio_worker is None or not valid_radio_addressee(recipient):
            return False
        command = wingman_radio.token_for(speech, token, False)
        return bool(
            command is not None
            and command != RADIO_CHECK_IN
            and radio_worker.transmit(
                speech,
                command,
                slots or None,
                recipient,
                actor=actor,
                petrovich=actor is None,
            )
        )

    if radio_worker is not None:
        crew_console.radio_rule_runner = _transmit_radio_command
        rules_ctx.radio_send_command = _send_rule_command
    crew_console.wingman_trigger_runner = wingman_radio.trigger
    _push_rules(rule_runtime, audio_adapter_client, crew_console)
    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_run_crew_text_poll_loop,
        args=(
            crew_runner,
            crew_console,
            aircraft_client,
            theatre,
            world_model_db,
            args.poll_interval_s,
            stop_event,
            audio_adapter_client,
            True,  # speech_input_enabled -- always on
            args.detection_trace,
            args.eyesight_view,
            args.eyesight_view_radius_m,
            args.pov_view,
            args.belief_truth_log,
            args.forest_occlusion,
            args.mission_memory,
            args.world_model_dir,
            detection_trace_base,
            belief_truth_log_base,
            speech_log_base,
            group_trace_base,
            mission_memory_base,
            args.slew_trace,
            slew_trace_base,
            effector_registries,
            {name: polled.args for name, polled in polled_by_aircraft.items()},
            expected_area_log_base,
            rule_runtime,
            mission_reading_client,
            wingbrain_manager,
            radio_worker,
            wingman_radio,
            wingman_replies,
            automatic_status,
            contact_radio,
            mark_radio,
            recovery_radio,
        ),
        daemon=True,
    )
    # MI's Send writes the waypoint list here. Opened before the poll thread
    # so a bind failure stops start-up with its own error rather than
    # leaving a half-started crew.
    if args.waypoint_api_host is not None:
        WaypointApiServer(
            crew_runner.waypoints,
            host=args.waypoint_api_host,
            port=args.waypoint_api_port,
            on_change=lambda op, generation, count: _on_waypoints_changed(
                crew_runner, op, generation, count, console=crew_console
            ),
        ).open()
    if radio_worker is not None:
        flare_presenter.open()
    poll_thread.start()
    if said_log is not None:

        def _debug_state() -> dict[str, object]:
            crew = crew_console.current_crew_state()
            return {
                "t_sim": crew_runner.last_t_sim,
                "has_controls": crew.has_controls,
                "flight_mode": crew_console.flight_mode(),
                "refused": crew_console.refused,
                "commands_ready": crew.commands_ready,
                "flight_authority": crew_console.flight_authority_state,
                "wingmen": list(wingbrain_manager.view),
            }

        def _debug_wingman(data: dict[str, object]) -> dict[str, object]:
            command = parse_command(data)
            if command.kind == "set_target" and command.number is None:
                raise WingmanCommandError(
                    "'number' is required for a wingman's local contact"
                )
            admitted = radio_worker is not None and radio_worker.transmit_order(data)
            return (
                {"ok": True, "queued": True}
                if admitted
                else {"ok": False, "reason": "RADIO_UNAVAILABLE"}
            )

        DebugStateServer(_debug_state, said_log, wingman=_debug_wingman).open()
    print(CREW_TEXT_HELP_TEXT, file=sys.stdout)
    try:
        _run_crew_text_repl(crew_runner, crew_console)
    finally:
        stop_event.set()
        flare_presenter.close()
        if audio_events is not None:
            audio_events.wake.set()  # `_wait_for_next_tick` waits on it
        poll_thread.join()
        if radio_worker is not None:
            radio_worker.close()
        speech_worker.close()
        if wingman_speech is not None:
            wingman_speech.close()


if __name__ == "__main__":
    main()
