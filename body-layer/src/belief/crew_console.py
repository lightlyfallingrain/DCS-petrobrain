"""`CrewConsole` -- the typed-input/printed-output crew session, simulating
the player-facing text channel a real SRS transport will eventually replace
(PB-7/PB-8).

It runs typed sentences through `belief.utterance.parse_utterance`'s
grammar instead of fixed verbs, and it speaks *proactively*
(`drain_events`).

**Dispatch** is by wake word first, then by
`belief.utterance.parse_utterance`. An **addressed** line ("Petrovich,
...") always becomes a brain turn (`_start_brain_turn`) --
`parse_utterance` still runs, but only as a hint carried in the escalation
payload, never acted on directly, even when it resolves cleanly. An
**unaddressed** line that `parse_utterance` resolves (`"handled"`) acts
directly (`belief.tools.set_attention`/`describe_contact`) and speaks a
body-written template -- no brain call. An unaddressed line
`parse_utterance` cannot resolve is answered deterministically by
`_handle_unaddressed_miss` -- "which one?" over whatever candidates the
grammar found, otherwise "say again" -- never a brain call either.

**`drain_events`.** Called once per poll, after each `ContactStore.tick()`,
it delegates to `self.scheduler.tick` (`belief.callouts.CalloutScheduler`)
rather than rendering every currently-unacknowledged event itself. The
scheduler picks **at most one** thing to say per call -- re-rendered from
current belief the instant it is chosen, never pre-rendered ahead of time
-- so nothing is ever spoken later than the moment it was decided true. See
`belief.callouts`' own module docstring for the full design (speech-time
scheduling, sim-time occupancy, report-space aggregation).

**`handle_command`.** The single dispatcher for every player command
token, through the same `_print` funnel `handle_line`/`drain_events` use --
there is no separate "what the transport says" path to keep in sync with
typed/spoken output.

**Watch is a cancellable standing mode, coexisting with scan.**
`_handle_watch_nearest` registers a `belief.tasks.PendingIntent` of kind
`"watch_contact"` (`belief.tools.watch_contact_task`) when `self.tasks` is
configured, so "cancel task" can find it. A `watch_contact` task has no
success/timeout lifecycle -- unlike `scan_area`, watching does not
"succeed" or "time out" -- it just persists until cancelled. It is
independent of `scan_area`'s own task, so scan and watch can be commanded
and cancelled without either disturbing the other (`body._active_gaze`
only ever reads `scan_area` tasks). Because a bare "cancel task" has no
vocabulary to say *which* standing mode to end, `_handle_cancel_task`
cancels every currently-governing kind at once (`_active_tasks_by_kind`)
rather than guessing -- see that method's own docstring for the full
reasoning.

**`!inject-urgent <contact_id> <text...>`.** A manual `bypass_gate` test
harness (no real threat-detection channel exists yet), not a production
intent or a detector. Constructs a `belief.speech.UrgentCall` and routes it
through the same `route_event` gate the proactive path uses, demonstrating
ordering/pre-emption without pretending a real missile-launch/tracer
detector exists.

**`silence`.** "Make Petrovich not talk until my next command" (user's
rule) -- **absolute**: nothing is spoken while silenced, not even an urgent
threat callout, a deliberate choice made after showing the user the
consequence in those terms. One fixed word acknowledges the command
(`speech.render_silence_ack`), then nothing else until a real command -- a
spoken token, or a free-text utterance the grammar actually resolves --
ends it; stray speech recognised as nothing does not. See
`_handle_silence`'s own docstring for the full account, including why
`self.silenced` gates `_print`'s `speech_client` push alone, never
`output`.

**One stated exception:** "say again" while silenced is answered with
"Unable, silence." spoken aloud, via `_print`'s `override_silence`
parameter -- the pilot's own direct answer to his own "say again", scoped
to that one call site. It does not end silence and no other line is let
through; see `_handle_say_again`'s and `_print`'s own docstrings.

**On the ground, Petrovich does not scan.** The gate itself lives in
`body.py`'s two poll loops (ownship AGL against
`ON_GROUND_AGL_THRESHOLD_M`, below), not here -- this class only answers
for it: `self.on_ground`, set every poll the same way `enrichment` is,
makes `handle_command` answer any `_LOOK_COMMAND_TOKENS` member with
"Unable, on the ground." (understood, not doable) rather than dispatching
it, while every other command -- including `radio_check`/`greeting` -- is
heard and answered normally."""

from __future__ import annotations

import functools
import logging
import math
import re
import threading
import time
import uuid
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, Literal, TextIO, cast

import tuning
from aircraft_client import AircraftLayerClient
from audio_events_api import AudioEventInbox
from belief.ai_pilot_wheel import (
    AI_PILOT_SPEED_MAX_SENTINEL_KMH,
    AiPilotAltitudeRef,
    AiPilotGoalRequest,
    AiPilotHvrtDirection,
    CbtmAction,
    ParkedFlightState,
    altitude_ref_from_letter,
    nearest_speed_step,
    resolve_altitude_reference,
    step_speed,
)
from belief.aircraft_config import (
    EQUIPMENT_9K113,
    EQUIPMENT_AI_PILOT_WHEEL,
    EQUIPMENT_FLIGHT_MODE1,
    AircraftConfig,
)
from belief.altimeter_qnh_sync import AltimeterQnhSyncPhase
from belief.attack_run import AttackRunState
from belief.attack_run import decide as decide_attack_run
from belief.attack_run import query as query_attack_run
from belief.attention import _SECTOR_CENTER_DEG, SECTORS, RelativeSector, Sector
from belief.audio_client import AudioAdapterClient, AudioAdapterError
from belief.boresight import (
    BORESIGHT_TARGET_SCAN_TIMEOUT_S,
    PendingBoresightTarget,
    contact_in_boresight_box,
)
from belief.brain_commands import (
    EMPTY_CATALOGUE,
    BrainCatalogue,
    BrainParam,
    build_catalogue,
)
from belief.brain_reply import (
    SAY_REF_RE,
    say_more,
    split_say,
    validate_brain_reply,
    validate_tool_call,
    validate_turn_final,
)
from belief.callouts import (
    CALLOUT_GROUP_CLOCK_SPAN_HOURS,
    INTER_UTTERANCE_GAP_S,
    CalloutScheduler,
    estimate_speech_duration_s,
    group_facts,
    report_priority,
)
from belief.classification import AIR_DEFENSE_OP_CLASSES, parent_class_of
from belief.contacts import ContactStore
from belief.crew_state import CrewState
from belief.decay import certainty_of
from belief.effector_sequences import EffectorTable
from belief.enrichment import EnrichmentContext, WorldEnrichmentCache
from belief.escalation import (
    BrainClient,
    BrainReply,
    DebugPrintBrainClient,
    EscalationPayload,
    handle_player_utterance,
)
from belief.flight_authority import (
    FlightAuthorityDecision,
    FlightAuthorityState,
    PendingFlightReadback,
    PendingTake,
    resolve_pending_flight_readbacks,
    resolve_pending_take,
)
from belief.flight_control import (
    SPEED_STEP_KMH,
    AltitudeRef,
    FlightControlGoalRequest,
    FlightControlState,
    HoverDirection,
    clamp_altitude,
    clamp_speed,
    max_ias_kmh_for,
    release_controls,
    take_controls,
)
from belief.mark_flight import MarkFlightGoal, decide_mark_flight
from belief.optic_policy import (
    POINT_DISTANCE_BAND_HALF_KM,
    POINT_READY_TIMEOUT_S,
    BoundedSightLook,
)
from belief.optic_policy import SIGHT_SEARCH_NEAR_M as _POINT_NEAR_M
from belief.optic_policy import SIGHT_SEARCH_WIDE_FAR_M as _POINT_FAR_M
from belief.range_bands import CLOSE_RANGE_M, FAR_RANGE_M
from belief.referent import Mention, ReferentMemory, resolve_referent
from belief.speech import (
    WINGMAN_NO_CONTACT_READBACK,
    OutgoingSpeech,
    UrgentCall,
    _contact_report_text,
    contact_line,
    render_attack_run_off,
    render_cancel_readback,
    render_clear,
    render_confirm_request,
    render_contact_answer,
    render_contact_report,
    render_disambiguation,
    render_engage_readback,
    render_group_full_disclosure,
    render_group_report,
    render_iff_readback,
    render_lost_contact,
    render_memory_entry,
    render_no_contact,
    render_no_target,
    render_no_view,
    render_nothing_seen,
    render_observ_on_wait,
    render_our_position_answer,
    render_point_readback,
    render_radio_target_data,
    render_readback,
    render_report,
    render_report_summary,
    render_say_again,
    render_scan_readback,
    render_silence_ack,
    render_stand_by,
    render_target_choice,
    render_target_readback,
    render_tracking,
    render_unable,
    render_watch_group_readback,
    render_watch_nearest_readback,
    route_event,
)
from belief.speech_worker import SpeechWorker
from belief.target_choice import (
    TARGET_MARK_RADIUS_M,
    TARGET_RANGE_TOLERANCE_FRAC,
    Choice,
    PendingTargetChoice,
    Selected,
    candidates_from,
    choose,
)
from belief.tasks import PendingIntent, TaskKind, TaskStore
from belief.template_pick import (
    PendingPick,
    PickCandidate,
    PickRequest,
    offered_on_wire,
    resolve_pick,
)
from belief.threat import envelope_for as _envelope_for
from belief.tool_api import (
    BRAIN_TOOL_LIST_CAP,
    BRAIN_TOOL_SPECS,
    ToolObservation,
)
from belief.tools import (
    _find_contact,
    attack_target_task,
    cancel_task,
    describe_contact,
    get_contacts,
    scan_area,
    scan_line_task,
    scan_point_task,
    set_attention,
    watch_contact_task,
)
from belief.utterance import (
    PartialParse,
    PlayerUtterance,
    ReferenceCandidate,
    opens_with_vocative,
    parse_utterance,
)
from belief.voice_clarify import (
    Alternative,
    PendingClarification,
    choose_alternative,
    is_pronoun_tie,
    render_clarify_ask,
)
from belief.voice_commands import (
    CONFIRM_FLOOR,
    CONFIRM_LATE_ANSWER_GRACE_S,
    CONFIRM_WINDOW_S,
    BandDecision,
    PendingConfirmation,
    classify_response,
    classify_yes_no,
)
from belief.voice_repair import (
    AMBIGUOUS,
    NEVER_GUESS_TOKENS,
    REPAIR_HEARD_BUFFER_S,
    REPAIR_HOLD_S,
    REPAIR_MAX_ASKS,
    Continuation,
    Merged,
    Partial,
    PendingRepair,
    choose_continuation,
    merge_attempts,
    render_repair_ask,
    spoken_name,
)
from connection_reporter import ConnectionReporter
from perception.cockpit_mask import cockpit_station, mask_for
from perception.gaze import (
    RELATIVE_SECTORS,
    SECTOR_WEDGE_DEG,
    clock_wedge_body_relative,
    compass_wedge_body_relative,
    scan_point_box,
)
from perception.geometry import (
    GeoPosition,
    angular_delta_deg,
    bearing_deg,
    signed_angular_delta_deg,
)
from perception.optics import UNAIDED_OPTIC, Optic
from perception.source import OwnshipState
from rules.gates import RADIO_CATEGORIES, check_gate

#: Below this altitude AGL in metres, Petrovich is treated as on the
#: ground: perception stops and a look command is refused rather than
#: dispatched -- too high false-grounds him during genuine low-level/NOE
#: flight, too low lets him scan while the aircraft is still sitting on
#: the ramp. Used by `body.py`'s two poll loops and by
#: `CrewConsole.on_ground`/`_LOOK_COMMAND_TOKENS` above. A guessed
#: placeholder pending live-flight calibration, since no weight-on-wheels
#: signal exists anywhere in this codebase; this is `alt_agl_m` against a
#: placeholder value, not a real ground-contact sensor. Do not treat as
#: validated.
ON_GROUND_AGL_THRESHOLD_M: Final[float] = tuning.real(
    "belief.crew_console.ON_GROUND_AGL_THRESHOLD_M",
    10.0,
    lo=0.5,
    hi=50.0,
    status="uncalibrated",
)

#: Spoken when "Cancel Task" finds nothing to cancel -- no task store wired
#: up, or no still-`pending` task. Deliberately not routed through
#: `speech.render_cancel_readback`: that template says "Copy, stopping",
#: which would claim an action that did not happen.
_NOTHING_TO_STOP: str = "nothing to stop"

#: Printed once at session startup (`body.py`'s `main()`), mirroring
#: `belief.console.HELP_TEXT`'s role for the debug console.
HELP_TEXT = """\
Petrovich crew session -- type naturally, e.g.:
  watch <id or description>       have Petrovich keep an eye on a contact
  priority <id or description>    mark a contact the main threat
  ignore <id or description>      tell Petrovich to disregard a contact
  unwatch <id or description>     return a contact to normal attention
  where is <id or description>    ask where a contact was last seen
  status <id or description>      ask for a contact report

  !inject-urgent <id> <text>      test harness: force an urgent bypass_gate
                                   call (no real threat detector exists yet)
  !voice <token|-> <ratio> <confidence> <verb_anchored:0|1> <ambiguous:0|1> <text...>
                                   test harness: drive handle_transcript with
                                   an already-matched result, as if audio-adapter's
                                   command_matcher had produced it (Stage 3
                                   wires the real thing; no audio here)

Anything else is escalated (there is no brain to answer it yet).
"""

_UTTERANCE_ID_PREFIX = "UTTERANCE"

#: Typed-crew-text recognition for "radio check" and the four greetings --
#: checked in `handle_line` before it falls through to
#: `_handle_utterance`/`parse_utterance`'s grammar, the same way
#: `!inject-urgent`/`!voice` are special-cased just above that call.
#: `parse_utterance`'s `_PatternRow` table is shaped around extracting and
#: resolving a contact *reference* (every row has a `ref` group); neither
#: of these commands references a contact, so they don't fit that grammar
#: and are matched here instead, directly against the two tokens
#: `handle_command` dispatches (`radio_check`/`greeting`).
_RADIO_CHECK_PATTERN = re.compile(r"^radio\s+check\.?$", re.IGNORECASE)
_GREETING_PATTERN = re.compile(
    r"^good\s+(morning|day|evening|night)\s+petrovich\.?$", re.IGNORECASE
)


def _match_radio_check_or_greeting(
    stripped: str,
) -> tuple[str, dict[str, int | str] | None] | None:
    """Returns `(token, slots)` for a typed "radio check" or greeting
    line, `None` for anything else -- `handle_line`'s own literal/regex
    check, kept as a plain function (no `self` needed) for the same
    reason `_describe_token_for_confirm` is one."""
    if _RADIO_CHECK_PATTERN.match(stripped):
        return "radio_check", None
    greeting_match = _GREETING_PATTERN.match(stripped)
    if greeting_match is not None:
        time_of_day = greeting_match.group(1).lower()
        return "greeting", {"time_of_day": time_of_day}
    return None


#: `scan_ahead`/`scan_left`/`scan_right`/`scan_full` -> `belief.attention.
#: RelativeSector` -- the ownship-relative half of the scan vocabulary.
#: Also doubles as the readback's spoken sector phrase.
_RELATIVE_SCAN_TOKENS: dict[str, RelativeSector] = {
    "scan_ahead": "ahead",
    "scan_left": "left",
    "scan_right": "right",
    "scan_full": "full",
}

#: Spoken phrasing for `_RELATIVE_SCAN_TOKENS`' sectors -- `render_scan_
#: readback`'s `sector_label` argument. `"full"` reads as "the full forward
#: arc" rather than the bare token, since "scanning full" alone reads oddly.
#: No articles ("scanning left", not "scanning to the left"; user's rule).
#: Radio brevity is the register, not a style preference -- an intercom is
#: a channel one person occupies at a time, and every article spends a
#: slice of it carrying nothing.
_RELATIVE_SCAN_LABELS: dict[RelativeSector, str] = {
    "ahead": "ahead",
    "left": "left",
    "right": "right",
    "full": "full arc",
}

#: `scan_bearing_n`/... -> `belief.attention.Sector` -- the compass-absolute
#: half of the scan vocabulary. Token suffixes match `Sector`'s own
#: literals lowercased, so this table is also how the token string is
#: parsed (no separate regex needed).
#:
#: Which classes a *crew command* treats as air defence is
#: `belief.classification.AIR_DEFENSE_OP_CLASSES`, the one copy: a
#: command-vocabulary question, not a property of the object model, so it
#: is resolved through `parent_class_of` in the lattice module. A future
#: `watch armour` would declare its own set there rather than reaching
#: into `object_model`. A set enumerated by hand against another module's
#: contents has no mechanism to notice when that module grows (a local
#: copy once silently missed `OP_LRSAM`, so "watch nearest air defence"
#: could not select an S-300); `tests/test_classification.py` carries the
#: drift guard.

#: The classification lattice levels at which an air-defence claim is
#: actually *known* rather than guessed -- `belief.classification.
#: SpecificityLevel`'s `CLASS` and `TYPE`, lowercased as
#: `tools._classification_facts` reports them.
_KNOWN_CLASS_LEVELS: frozenset[str] = frozenset({"class", "type"})

#: `_resolve_follow_target`'s descriptor -> `OP_*` class map --
#: `audio_adapter.vocabulary.DESCRIPTOR_WORDS`'s hand-synced mirror on
#: this side of the seam (module independence -- body-layer cannot import
#: `audio-adapter`). `"sam"` maps to all three tiers deliberately: the
#: descriptor vocabulary is deliberately coarser than
#: `speech._OP_CLASS_DISPLAY`'s three spoken SAM words (the `OP_SRSAM`
#: bucket alone spans a 4x range), since a pilot saying "follow SAM" has
#: not yet resolved which tier it is -- that is exactly what `follow` is
#: for. `"group"` is deliberately absent here -- it is not a
#: classification match at all, see `_descriptor_score`'s own `"group"`
#: branch.
_FOLLOW_DESCRIPTOR_OP_CLASSES: dict[str, frozenset[str]] = {
    "armor": frozenset({"OP_ARMORED"}),
    "truck": frozenset({"OP_TRUCK"}),
    "infantry": frozenset({"OP_INFANTRY"}),
    "sam": frozenset({"OP_SRSAM", "OP_MRSAM", "OP_LRSAM"}),
    "aaa": frozenset({"OP_SPAAG", "OP_ZU23"}),
    "ship": frozenset({"OP_SHIP"}),
}

#: **Every weight and both thresholds below are guesses, uncalibrated in
#: the same way `callouts.SPEECH_RATE_WPS` is.** `_resolve_follow_target`
#: is a stopgap for a brain-layer capability the user named explicitly --
#: when free-text targeting arrives, delete the resolver and these
#: constants with it; do not tune them as if they modelled anything real.
W_FOLLOW_DESC_UNKNOWN: Final[float] = 1.0
W_FOLLOW_DESC_WRONG: Final[float] = 10.0
W_FOLLOW_CLOCK: Final[float] = 0.6
W_FOLLOW_RANGE: Final[float] = 0.3
#: Sized so a *maximal* single-qualifier miss can clear it on its own --
#: `W_FOLLOW_CLOCK`'s worst case (opposite clock, delta 6) is `3.6`, just
#: over this floor, so "follow two o'clock" against a contact sitting at
#: eight o'clock alone is refused rather than matched on a coin flip. A
#: `W_FOLLOW_DESC_WRONG` mismatch (10.0) always refuses alone, by a wide
#: margin -- deliberately, since a known-wrong class is a hard signal,
#: unlike an uncertain clock estimate (a pilot's eyeball estimate of which
#: hour it sits in is routinely an hour out).
FOLLOW_MATCH_FLOOR: Final[float] = 3.0
FOLLOW_SEPARATION: Final[float] = 0.5

#: `_parse_follow_slots_for_harness`'s own small word tables -- a
#: dev-aid-only mirror of `audio_adapter.vocabulary`'s real
#: `_CLOCK_WORDS`/`_RANGE_NUMBER_WORDS`/unit-word set, narrower and
#: unexported: this harness exists to tune `_resolve_follow_target`'s
#: weights without a redeploy, not to reproduce recognition-grade parsing.
_FOLLOW_HARNESS_CLOCK_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_FOLLOW_HARNESS_RANGE_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}
_FOLLOW_HARNESS_RANGE_UNIT_WORDS: frozenset[str] = frozenset(
    {"km", "kilometre", "kilometres", "kilometer", "kilometers", "klick", "klicks"}
)


_BEARING_SCAN_TOKENS: dict[str, Sector] = {
    "scan_bearing_n": "N",
    "scan_bearing_ne": "NE",
    "scan_bearing_e": "E",
    "scan_bearing_se": "SE",
    "scan_bearing_s": "S",
    "scan_bearing_sw": "SW",
    "scan_bearing_w": "W",
    "scan_bearing_nw": "NW",
}

#: Spoken phrasing for `_BEARING_SCAN_TOKENS`' sectors -- full compass words,
#: not the two/three-letter literal, matching `_RELATIVE_SCAN_LABELS`'
#: register.
_SECTOR_SCAN_LABELS: dict[Sector, str] = {
    "N": "north",
    "NE": "northeast",
    "E": "east",
    "SE": "southeast",
    "S": "south",
    "SW": "southwest",
    "W": "west",
    "NW": "northwest",
}

#: Every scan command's fixed `belief.tools.scan_area` reason -- a scan
#: command supplies no free-text justification the way a typed
#: `scan-area` command's trailing `reason` argument does.
_SCAN_COMMAND_REASON = "F10 scan command"

#: `report_clock_<p>` -> the ownship-relative hour, for `handle_command`'s
#: dispatch and `_describe_token_for_confirm`'s fallback description. The
#: nine forward hours `audio-adapter/src/vocabulary.py`'s
#: `FORWARD_CLOCK_POSITIONS` recognises -- deliberately not all twelve,
#: for the same reason that table gives: Petrovich cannot see behind the
#: aircraft, so a report about an hour he has no honest answer for is not
#: worth wiring (the clock family is safe by construction, see
#: `_handle_report`'s own docstring).
_CLOCK_REPORT_TOKENS: dict[str, int] = {
    f"report_clock_{p}": p for p in (8, 9, 10, 11, 12, 1, 2, 3, 4)
}

#: Spoken number words for `_CLOCK_REPORT_TOKENS`' hours -- lowercase,
#: mirroring `_SECTOR_SCAN_LABELS`' register; `render_clear`/
#: `_describe_token_for_confirm` capitalize where the word is
#: sentence-initial, this table only supplies the bare word.
_CLOCK_REPORT_LABELS: dict[int, str] = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
}

#: `scan_clock_<p>` -> the ownship-relative hour to scan --
#: `_CLOCK_REPORT_TOKENS`'s direct sibling for the `scan` verb rather than
#: `report`, same nine forward hours for the same no-omniscience reason
#: (Petrovich cannot see behind the aircraft, so scanning an hour he has
#: no honest answer for is not worth wiring). This is the fine-grained
#: ownship-relative vocabulary `_RELATIVE_SCAN_TOKENS` lacks: `left` spans
#: three o'clock hours (11, 10, 9), so it cannot say "just there" relative
#: to the nose.
_CLOCK_SCAN_TOKENS: dict[str, int] = {
    f"scan_clock_{p}": p for p in (8, 9, 10, 11, 12, 1, 2, 3, 4)
}

#: the `reason` a `scan_boresight` task carries
#: (`tools.scan_area`'s reason parameter), which is how `body.
#: _active_gaze` tells a boresight scan (12 o'clock leg *plus* the HUD
#: search box) from a plain "scan twelve o'clock" (leg only).
BORESIGHT_SCAN_REASON = "scan boresight command"

#: The "look commands" -- tokens whose job is to direct a new visual
#: search, refused with "Unable, on the ground." while
#: `CrewConsole.on_ground` (`handle_command`, below). Every scan token
#: (all four families above plus `scan_bearing_deg`) plus `watch_nearest`/
#: `watch_nearest_air_defence`/`follow` -- the user's own two named
#: examples ("watch", "scan forward") plus the one other token that shares
#: their job exactly: `follow` is the one command that immediately raises
#: binoculars onto a target (`body.py`'s "any command lowers binoculars"
#: glue reads `CrewConsole.last_command_target_contact_id`, which only
#: `follow` sets). Deliberately **excludes** `select_target`/`engage`/
#: `step`/every `report*` token -- those only read *existing* belief
#: (attention/priority flags, attack-run slotting) rather than directing a
#: new look, and already degrade sensibly ("no such contact") when belief
#: is thin from not having scanned, so they need no special-casing here.
_LOOK_COMMAND_TOKENS: frozenset[str] = frozenset(
    {
        "watch_nearest",
        "watch_nearest_air_defence",
        "follow",
        # `look <where>` -- the explicit 9K113 request shares the same "on
        # the ground, perception is not running" refusal every other look
        # command gets.
        "point",
    }
)

#: Supersession -- every command class whose dispatch must replace or
#: cancel a pending-on-OBSERV or already-running `look <where>`.
#: `handle_command` sets `point_request_transition = "clear"` for any of
#: these *before* token-specific dispatch runs, so `_start_point`'s own
#: "start" write (for a second `look`) lands after it in the same call --
#: a clear immediately followed by a start, net effect "replace" (one
#: write).
#:
#: **Every scan/look token** (sector/bearing/clock families, `point`
#: itself) **plus the explicitly task-changing/destructive tokens**:
#: `cancel_task`/`cancel_scan`/`cancel_watch` (cancel outright),
#: `watch_nearest`/`watch_nearest_air_defence`/`follow`/`select_target`/
#: `engage`/`disengage`/`drop_target`/`step` (task-changing ->
#: replace/cancel). **Deliberately excludes**
#: `observ_on`/`observ_off`/`weapons_armed`/`weapons_safe` (run normally,
#: no dispatch-level cancel -- `observ_off` already tears a running
#: bounded look down as a side effect of `optic_policy._back_to_home`'s
#: own rule, not because this set says so), `report`/`describe`/
#: `where_is_it`/`mark_here`/`mark_target` (pure queries/mission-memory
#: writes, no task-state change), and `silence` (gates `_print` only; the
#: user's choice).
#:
#: **The `point.scan` Lua rule action clears it too** (`CrewConsole.
#: scan_point`), being a scan like the tokens above -- set inside the
#: action rather than via this set, since a rule's token is not a fixed
#: command token. A rule wanting both calls `point.scan` before
#: `point.sight`, so the sight's own start lands after the clear.
_POINT_LOOK_SUPERSEDING_TOKENS: frozenset[str] = frozenset(
    {
        "point",
        "cancel_task",
        "cancel_scan",
        "cancel_watch",
        "watch_nearest",
        "watch_nearest_air_defence",
        "follow",
        "select_target",
        "engage",
        "disengage",
        "drop_target",
        "step",
    }
)

#: `report_bearing_<compass>` -> `belief.attention.Sector` -- the
#: compass-absolute half of the report vocabulary, `_BEARING_SCAN_TOKENS`'
#: direct sibling for the `report` verb rather than `scan`.
_BEARING_REPORT_TOKENS: dict[str, Sector] = {
    "report_bearing_n": "N",
    "report_bearing_ne": "NE",
    "report_bearing_e": "E",
    "report_bearing_se": "SE",
    "report_bearing_s": "S",
    "report_bearing_sw": "SW",
    "report_bearing_w": "W",
    "report_bearing_nw": "NW",
}

#: `_SECTOR_SCAN_LABELS` inverted -- the compass *word* a slotted
#: `report`'s `sector` slot carries (`audio_adapter.vocabulary.
#: SECTOR_WORDS`, this seam's hand-synced mirror) back onto the `Sector`
#: literal everything here already speaks. Derived rather than written out
#: a second time, so the two cannot drift from each other on this side;
#: `test_crew_console.py` asserts its membership against the eight words
#: audio-adapter sends, which is what catches a drift across the seam.
_SECTOR_FOR_WORD: dict[str, Sector] = {
    word: sector for sector, word in _SECTOR_SCAN_LABELS.items()
}

#: The slotted query's `how far` slot -> `(lo, hi)` slant-range bounds in
#: metres (user's numbers): *near* < 2 km, *medium* 2-5 km, *far* 5 km+.
#:
#: **The band filters, it does not merely sort** (user: *"filter"*). A
#: tank at 2.1 km goes unmentioned to a pilot who asked about *near*; he
#: can ask a wider band, and shorter answers are the point.
#:
#: Hand-synced mirror of `audio_adapter.vocabulary.BAND_WORDS`' three band
#: names -- the spoken synonyms live on that side, since a recogniser has
#: no business knowing metres, and the numbers live here, since the
#: adapter has no business knowing ranges. Each side tests its own table's
#: membership.
_REPORT_BAND_BOUNDS_M: dict[str, tuple[float, float]] = {
    "near": (0.0, CLOSE_RANGE_M),
    "medium": (CLOSE_RANGE_M, FAR_RANGE_M),
    "far": (FAR_RANGE_M, float("inf")),
}

#: The spoken form of each band, for `speech.render_report_summary`'s
#: `band_label` -- *"inside 2 kilometres"* for a bounded band, *"beyond 5
#: kilometres"* for the open one. **Derived from `_REPORT_BAND_BOUNDS_M`
#: rather than written out**, so the number the summary says and the
#: number the filter applies cannot drift apart: a retuned boundary
#: changes both or neither. `crew_console` picking the label and `speech`
#: only formatting it is the division of labour `render_clear`/
#: `render_no_view` already follow.
_REPORT_BAND_LABELS: dict[str, str] = {
    band: (
        f"beyond {int(lo_m / 1000)} kilometres"
        if hi_m == float("inf")
        else f"inside {int(hi_m / 1000)} kilometres"
    )
    for band, (lo_m, hi_m) in _REPORT_BAND_BOUNDS_M.items()
}

#: Value domains of the slot fields a brain command may fill
#: (`belief.brain_commands`), taken from the tables that already validate
#: the same fields on the voice path, so the two cannot disagree.
_BRAIN_PARAM_FIELDS: dict[str, BrainParam] = {
    "descriptor": BrainParam(
        name="descriptor",
        kind="word",
        meaning="what kind of contact",
        choices=(*_FOLLOW_DESCRIPTOR_OP_CLASSES, "group"),
    ),
    "clock": BrainParam(
        name="clock",
        kind="int",
        meaning="forward clock hour",
        choices=tuple(sorted(_CLOCK_REPORT_LABELS)),
    ),
    "sector": BrainParam(
        name="sector",
        kind="word",
        meaning="compass direction",
        choices=tuple(_SECTOR_SCAN_LABELS.values()),
    ),
    "relative": BrainParam(
        name="relative",
        kind="word",
        meaning="side relative to the aircraft",
        choices=RELATIVE_SECTORS,
    ),
    "band": BrainParam(
        name="band",
        kind="word",
        meaning="how far",
        choices=tuple(_REPORT_BAND_BOUNDS_M),
    ),
    "range_km": BrainParam(
        name="range_km", kind="int", meaning="range in kilometres", lo=1, hi=20
    ),
    "identification": BrainParam(
        name="identification",
        kind="word",
        meaning="which side the pilot says it is",
        choices=("friendly", "enemy", "neutral"),
    ),
    "direction": BrainParam(
        name="direction",
        kind="word",
        meaning="which neighbouring contact to step to",
        choices=("left", "right", "near", "far"),
    ),
    "count": BrainParam(name="count", kind="int", meaning="how many steps", lo=1, hi=9),
}

#: At most this many groups are spoken in one report, joined into one
#: utterance -- an uncalibrated placeholder pending a live sortie's
#: judgment on whether three groups is useful or too long to sit through,
#: isolated here so retuning it never touches `_handle_report`'s own logic.
REPORT_MAX_GROUPS: Final[int] = 3


@dataclass(frozen=True, slots=True)
class ReportScope:
    """What one report is *about* -- `CrewConsole._report_scope`'s result.

    `facts` is the in-scope contacts' `belief.tools` fact dicts, in
    `get_contacts` order (most-recently-seen first). The other two answer
    the question an *empty* `facts` raises, which is not the same question:
    `direction_label` is the lowercase spoken phrase for the direction
    asked about (`None` for a query that named no direction), and
    `rear_hemisphere` says whether that direction is one the cockpit mask
    makes unseeable -- in which case the honest answer is `render_no_view`
    rather than `render_clear`. Absence of belief is not absence of
    things."""

    facts: list[dict[str, object]]
    direction_label: str | None
    rear_hemisphere: bool


@dataclass(frozen=True, slots=True)
class _PendingPositionalReply:
    """One positional readback deferred because the channel was modeled
    busy at command time -- a readback spoken several seconds late must
    state current belief, not old, for every command whose readback states
    current belief about a position (user: "all of them"): `select_target`,
    `mark_target`, `step`, `follow`,
    `watch_nearest`/`watch_nearest_air_defence`, and the `report` family.

    `render` is a closure built by the handler that deferred it, over
    whatever that handler alone knows how to re-derive (a contact id already
    resolved and acted on, a report's own clock/sector/descriptor/relative/
    band, a mark function) -- so this class and
    `CrewConsole.drain_pending_positional_replies` need not know the shape
    of any one command's readback, only that calling `render(now_sim)` at a
    later tick reproduces it against *that* tick's belief, never the
    original command's. Every command's own **immediate, unconditional**
    side effects (resolving a target, registering a task, writing a mission-
    memory mark) already happened at command time -- only the *speaking* of
    the readback is deferred."""

    correlation_id: str | None
    queued_since_sim: float
    render: Callable[[float], list[str]]
    #: The referent-worthy subject(s) this readback is about, captured here
    #: (not on `self._pending_mentions`, which the next dispatch would
    #: overwrite before this entry is ever drained) so
    #: `drain_pending_positional_replies`'s own `_print` call records the
    #: same mention it would have recorded had the channel been clear.
    mentions: list[Mention] | None = None
    #: Which brain turn (`BrainTurn`, keyed by `utterance_id` on
    #: `CrewConsole._brain_turns`) this readback belongs to, if any --
    #: set for a readback a brain `command` final's dispatch defers, `None`
    #: for a phrasebook command's. A new addressed utterance superseding
    #: that turn drops any readback still waiting here for it -- a stale
    #: position re-rendered for a question the pilot has already replaced
    #: must never be spoken.
    brain_turn_id: str | None = None
    #: `render` speaks its own lines (a `say` answer, one playback id per
    #: part, plan D12); the drain only collects what it returns.
    self_spoken: bool = False


@dataclass(frozen=True, slots=True)
class _SayAnswer:
    """A validated `say` waiting to be spoken or part-way spoken (plan
    D12): re-rendered from `text` whenever a part is spoken, so a part
    resumed after an urgent callout states belief as of then."""

    utterance_id: str
    text: str
    complete_lists: tuple[tuple[tuple[str, ...], int], ...]


@dataclass(frozen=True, slots=True)
class ToolStep:
    """One round of a brain turn's tool loop: `args` is the
    already-validated argument dict (the exact value
    `belief.tool_api.BrainTool.invoke` was called with, never the model's
    raw, unvalidated one), and `observation` is the plain-text result shown
    back to the model next round -- either a `ToolObservation.summary` or
    an `"invalid: <why>"` string. This is what rides the wire on every
    continuation POST (`EscalationPayload.steps`: brain-layer is stateless
    across rounds) and what `validate_tool_call`'s repeated-call check
    reads back against."""

    tool: str
    args: dict[str, object]
    observation: str


@dataclass
class BrainTurn:
    """One addressed utterance currently awaiting (or mid) a brain turn,
    keyed by `utterance_id` on `CrewConsole._brain_turns`. A new addressed
    utterance supersedes every older turn outright and silently
    (brain-layer itself holds only one job at a time) -- see
    `CrewConsole._pop_all_brain_turns`.

    `round`/`steps`/`offered`/`candidate_sets`/`header_refs` are the tool
    loop's state; `parse`/`transcript` are what an older-decider reply
    gets revalidated against."""

    started_sim: float
    transcript: str
    parse: PartialParse
    addressed: bool
    round: int = 0
    #: One entry per round that called a tool (valid or not), oldest first
    #: -- both the record `validate_tool_call`'s repeated-call check reads
    #: and the `steps` list re-sent on every continuation POST
    #: (brain-layer is stateless across rounds).
    steps: list[ToolStep] = field(default_factory=list)
    #: Every `*_ref` offered to the brain this turn (header refs plus each
    #: observation's own handles) -- the "every `*_ref` must be offered"
    #: check reads this.
    offered: set[str] = field(default_factory=set)
    #: Each entry is one `find_*` call's own `(handle, text)` pairs, for
    #: the ambiguity-evidence rule -- each candidate's identifying text, not
    #: just its id, since the evidence test needs it.
    candidate_sets: list[tuple[tuple[str, str], ...]] = field(default_factory=list)
    #: Each code-ordered list a tool showed this turn (plan D9): its
    #: handles in order and how many it left out.
    complete_lists: list[tuple[tuple[str, ...], int]] = field(default_factory=list)
    stand_by_spoken: bool = False
    correlation_id: str | None = None
    #: `(handle, text)` pairs for every contact `CrewConsole.
    #: _header_contact_refs` found in `_referent_memory`'s short window at
    #: the moment this turn started, fixed once rather than recomputed per
    #: round -- `offered`/`candidate_sets` above are seeded from this same
    #: value at turn start, so resending a *different* set on a later
    #: continuation round would disagree with what was already
    #: validated-offered. `_post_tool_continuation` resends this unchanged
    #: on every round's `situational_header`. When this set has >=2 members
    #: it is also pushed into `candidate_sets` at turn start
    #: (`_start_brain_turn`), so a final naming one of several
    #: header-offered contacts needs the same verbatim `because` evidence a
    #: tool-returned multi-candidate pick already needs -- a single header
    #: contact still gets the bare-pronoun no-evidence trust.
    header_refs: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class PendingPointRequest:
    """A `look <where>` queued while OBSERV was off, confirmed on, and now
    waiting for the sight to actually become usable -- `slots` are the
    original command's own parsed `where`/`distance_km` slots, carried
    across the wait exactly as `PendingConfirmation.slots` carries them
    across the confirm round trip. `requested_sim` is
    `POINT_READY_TIMEOUT_S`'s own clock."""

    slots: dict[str, int | str]
    requested_sim: float


@dataclass(frozen=True, slots=True)
class LastSpokenMessage:
    """The "say again" repeat target -- the latest message `_print`
    recorded (every call that produced at least one line is one logical message,
    the same granularity `_print`'s own `mentions` param uses): the latest
    *started* message, not "heard in full" (`[[BL-B158]]`).

    `confirm` carries a snapshot of the `PendingConfirmation` this
    message *was*, if it was a confirm question, captured once at the
    moment it was first spoken (`_handle_say_again`'s own docstring) --
    never read back from `self._pending_confirmation` at repeat time,
    since that field is already cleared by the time a "say again" reaches
    `handle_command` (any transcript inside the confirm window clears it
    unconditionally). Safe to hold a plain reference: nothing in this
    codebase mutates a `PendingConfirmation` object in place, only
    replaces or clears it wholesale."""

    lines: list[str]
    urgent: bool
    confirm: PendingConfirmation | None
    mentions: list[Mention] | None
    #: The held command this message asked to complete, so a "say again"
    #: repeats the ask and restarts its window.
    repair: PendingRepair | None = None
    #: The target question this message asked, so a "say again" repeats it
    #: and restarts its window.
    target_choice: PendingTargetChoice | None = None


#: `descriptor_verdict`'s three outcomes. Named rather than booleans
#: because the middle one is the whole point: an unclassified contact is
#: neither a match nor a mismatch, and collapsing it onto either is what
#: this verdict exists to stop.
DescriptorVerdict = Literal["match", "unclassified", "wrong"]


def descriptor_verdict(descriptor: str, facts: dict[str, object]) -> DescriptorVerdict:
    """Whether `facts` answers to the spoken `descriptor` -- the shared
    three-way verdict behind both `follow`'s scoring and the slotted
    query's filtering.

    `CrewConsole._descriptor_score` maps this verdict onto its weights and
    nothing else. **Both callers must read one predicate**: `report
    <descriptor>` and `follow <descriptor>` are the same resolution problem
    one step along -- same descriptor vocabulary, same lattice walk --
    differing only in filter-versus-score, so improving this function
    improves both at once instead of improving one and diverging from the
    other.

    - `"match"` -- the held classification resolves, through `belief.
      classification.parent_class_of`, into the `OP_*` set this descriptor
      names. `"group"` is not a classification at all and keeps its own
      meaning: `cardinality.lo > 1`.
    - `"unclassified"` -- presence-level or no classification claim held:
      *"he is pointing at a thing he believes is armour -- matching it is
      right"*. So `follow` penalises it only lightly and the report
      **includes** it, hedged in the wording.
    - `"wrong"` -- a different, *known* class. Only this verdict excludes.
    """
    if descriptor == "group":
        cardinality = facts.get("cardinality")
        if isinstance(cardinality, dict):
            lo = cardinality.get("lo")
            if isinstance(lo, int) and lo > 1:
                return "match"
        # Deliberately `"wrong"`, not `"unclassified"`: cardinality is
        # always held (the lattice's root stands in for "no claim"), so a
        # contact that is not plural is positively not a group rather than
        # merely unresolved.
        return "wrong"
    classification = facts.get("classification")
    if not isinstance(classification, dict):
        return "unclassified"
    level = classification.get("level")
    if not isinstance(level, str) or level not in _KNOWN_CLASS_LEVELS:
        return "unclassified"
    value = classification.get("value")
    if not isinstance(value, str):
        return "unclassified"
    if parent_class_of(value) in _FOLLOW_DESCRIPTOR_OP_CLASSES.get(
        descriptor, frozenset()
    ):
        return "match"
    return "wrong"


def _clock_delta(a: int, b: int) -> int:
    """Circular distance between two 1-12 clock positions, e.g.
    `_clock_delta(12, 1) == 1`, `_clock_delta(3, 9) == 6` --
    `belief.callouts._clock_diff`'s twin (that one is module-private to
    `callouts.py`), used by `_resolve_follow_target`'s clock scoring
    term."""
    diff = abs(a - b) % 12
    return min(diff, 12 - diff)


def _nearest_sector(degrees: int) -> Sector:
    """Quantises an absolute bearing onto the nearest of the eight
    compass `Sector`s -- `scan_bearing_deg(320)` reduces to
    `scan_bearing_nw`, `report_bearing_deg(5)` reduces to
    `report_bearing_n`. Per the user ("o'clock direction is enough, no need
    for x degrees granularity now"), the numeric bearing tokens act on
    exactly the same eight buckets `scan_bearing_*`/`report_bearing_*` do
    -- no new geometry, no `AttentionArea.wedge_deg` use. `degrees` is
    in compass degrees. Only the speech parser applies a five-degree checksum."""
    return min(
        SECTORS,
        key=lambda sector: angular_delta_deg(
            float(degrees), _SECTOR_CENTER_DEG[sector]
        ),
    )


#: Plain human phrase per non-scan legacy token, for `_describe_token_for_
#: confirm`'s fallback table -- `render_confirm_request`'s `description`
#: argument (`"watch nearest, confirm?"`). Scan tokens instead reuse
#: `_RELATIVE_SCAN_LABELS`/`_SECTOR_SCAN_LABELS` directly (see that
#: function), since those already carry the exact spoken sector phrase.
_TOKEN_DESCRIPTIONS: dict[str, str] = {
    "watch_nearest": "watch nearest",
    "watch_nearest_air_defence": "watch nearest air defence",
    "cancel_task": "cancel everything",
    "cancel_scan": "stop scan",
    "cancel_watch": "stop watch",
    "report_all": "report",
}


def _fact_range_m(facts: Mapping[str, object]) -> float:
    relative_now = facts.get("relative_now")
    assert isinstance(relative_now, dict)
    range_m = relative_now["range_m"]
    assert isinstance(range_m, float)
    return range_m


def _fact_xz(facts: Mapping[str, object]) -> tuple[float, float]:
    position = facts.get("position")
    assert isinstance(position, dict)
    dcs = position["dcs"]
    assert isinstance(dcs, dict)
    return float(dcs["x"]), float(dcs["z"])


def _is_bare_cancel(transcript: str) -> bool:
    """The transcript is just "cancel" (inside a repair hold it drops the
    held command only, never a standing task)."""
    words = [w.strip(".,!?").lower() for w in transcript.split()]
    return words == ["cancel"]


def _describe_token_for_confirm(
    token: str, slots: dict[str, int | str] | None = None
) -> str:
    """A plain human phrase for `token`, for `belief.speech.
    render_confirm_request`'s `description` argument. Reuses
    `handle_command`'s own token->label tables
    (`_describe_task_for_speech`'s sibling, same "one table, two readers"
    idea) for every token this module dispatches; anything outside that
    set falls back to the token name with underscores turned to spaces,
    which is honest rather than polished: there is no dispatch behind it
    for the confirm to be about.

    **`report_bearing_deg`/`scan_bearing_deg` say the quantised sector, not
    the number** (`"scan northwest, confirm?"`, never `"scan bearing 317,
    confirm?"`) -- the confirm prompt's job is to expose a
    misunderstanding, and repeating the raw number while the dispatch
    itself acts on a coarser bucket would hide the only discrepancy worth
    hearing, the same reasoning `render_scan_readback`'s own call site
    follows. `slots["bearing_degrees"]` is only consulted for those two
    tokens; every other token ignores it."""
    if token in _RELATIVE_SCAN_TOKENS:
        return f"scan {_RELATIVE_SCAN_LABELS[_RELATIVE_SCAN_TOKENS[token]]}"
    if token in _BEARING_SCAN_TOKENS:
        return f"scan {_SECTOR_SCAN_LABELS[_BEARING_SCAN_TOKENS[token]]}"
    if token in _BEARING_REPORT_TOKENS:
        return f"report {_SECTOR_SCAN_LABELS[_BEARING_REPORT_TOKENS[token]]}"
    if token in _CLOCK_REPORT_TOKENS:
        clock = _CLOCK_REPORT_TOKENS[token]
        return f"report {_CLOCK_REPORT_LABELS[clock]} o'clock"
    if token in _CLOCK_SCAN_TOKENS:
        clock = _CLOCK_SCAN_TOKENS[token]
        return f"scan {_CLOCK_REPORT_LABELS[clock]} o'clock"
    if token == "follow":
        parts: list[str] = []
        follow_descriptor = slots.get("descriptor") if slots is not None else None
        follow_clock = slots.get("clock") if slots is not None else None
        follow_range_km = slots.get("range_km") if slots is not None else None
        if isinstance(follow_descriptor, str):
            parts.append(follow_descriptor)
        if isinstance(follow_clock, int):
            parts.append(f"{_CLOCK_REPORT_LABELS[follow_clock]} o'clock")
        if isinstance(follow_range_km, int):
            parts.append(f"{follow_range_km} km")
        return f"follow {' '.join(parts)}" if parts else "follow"
    if token == "report":
        # The slotted crew query's readback, modelled on the `follow`
        # branch above: compose the heard slots back into the phrase the
        # pilot would recognise as his own -- *what*, *where*, *how far*.
        # A slot not yet filtered on is still read back, because the
        # confirm prompt's job is to expose a mishearing, and hiding a word
        # Petrovich heard would defeat it.
        report_parts: list[str] = []
        for slot_name in ("descriptor", "clock", "sector", "relative", "band"):
            value = slots.get(slot_name) if slots is not None else None
            if slot_name == "clock":
                if isinstance(value, int) and value in _CLOCK_REPORT_LABELS:
                    report_parts.append(f"{_CLOCK_REPORT_LABELS[value]} o'clock")
            elif isinstance(value, str):
                report_parts.append(value)
        return f"report {' '.join(report_parts)}" if report_parts else "report"
    if token == "select_target":
        # `select target <what> <where>` -- same composition shape as the
        # `report` branch above, for the identical reason: the confirm
        # prompt's job is to expose a mishearing, so every slot heard is
        # read back.
        select_parts: list[str] = []
        for slot_name in ("descriptor", "clock", "sector", "relative", "band"):
            value = slots.get(slot_name) if slots is not None else None
            if slot_name == "clock":
                if isinstance(value, int) and value in _CLOCK_REPORT_LABELS:
                    select_parts.append(f"{_CLOCK_REPORT_LABELS[value]} o'clock")
            elif isinstance(value, str):
                select_parts.append(value)
        if slots is not None and slots.get("boresight") is True:
            select_parts.append("boresight")
        return (
            f"select target {' '.join(select_parts)}"
            if select_parts
            else "select target"
        )
    if token == "set_identification":
        # `set identification` -- every heard slot read back, as above.
        heard: list[str] = []
        heard_slots = slots if slots is not None else {}
        what = heard_slots.get("descriptor")
        when = heard_slots.get("clock")
        side = heard_slots.get("identification")
        if isinstance(what, str):
            heard.append(what)
        if isinstance(when, int) and when in _CLOCK_REPORT_LABELS:
            heard.append(f"{_CLOCK_REPORT_LABELS[when]} o'clock")
        if isinstance(side, str):
            heard.append(side)
        return " ".join(["set identification", *heard])
    if token == "drop_target":
        return "drop target"
    if token == "step":
        # `step [<count>] left/right/near/far` -- read back the heard
        # direction and count, the same "expose a mishearing" job the other
        # slotted branches above serve.
        direction = slots.get("direction") if slots is not None else None
        count = slots.get("count") if slots is not None else None
        parts = []
        if isinstance(count, int) and count > 1:
            parts.append(str(count))
        if isinstance(direction, str):
            parts.append(direction)
        return f"step {' '.join(parts)}" if parts else "step"
    if token == "engage":
        # `engage [<what> <where>] [weapon]` -- same composition shape as
        # `select_target` above; the weapon slot is read back too.
        engage_parts: list[str] = []
        for slot_name in ("descriptor", "clock", "sector", "relative", "band"):
            value = slots.get(slot_name) if slots is not None else None
            if slot_name == "clock":
                if isinstance(value, int) and value in _CLOCK_REPORT_LABELS:
                    engage_parts.append(f"{_CLOCK_REPORT_LABELS[value]} o'clock")
            elif isinstance(value, str):
                engage_parts.append(value)
        if slots is not None and slots.get("boresight") is True:
            engage_parts.append("boresight")
        return f"engage {' '.join(engage_parts)}" if engage_parts else "engage"
    if token == "disengage":
        return "disengage"
    bearing_degrees = slots.get("bearing_degrees") if slots is not None else None
    if token in ("scan_bearing_deg", "report_bearing_deg") and isinstance(
        bearing_degrees, int
    ):
        sector = _nearest_sector(bearing_degrees)
        verb = "scan" if token == "scan_bearing_deg" else "report"
        return f"{verb} {_SECTOR_SCAN_LABELS[sector]}"
    return _TOKEN_DESCRIPTIONS.get(token, token.replace("_", " "))


#: The operator's "Fire Shturm" key binding: `devices.WEAP_SYS` (6),
#: `weapon_commands.Operator_LAUNCH_URS` (3036), from
#: `Mi-24P/Cockpit/Scripts/{devices,command_defs}.lua`. Binding-only (no
#: clickable element, no arg), so not in the effector registry.
_LAUNCH_DEVICE: Final = 6
_LAUNCH_CMD: Final = 3036
_LAUNCH_PRESS_S: Final = 0.5

#: Static commands only. Lua commands come from enabled_rule_ids. Excludes
#: `wake_petrovich`/`cancel_nevermind` (handled above `handle_command`
#: entirely, per the module docstring -- this method never even sees those
#: two tokens). `say_again` **is** a member -- it has real dispatch
#: behaviour here (an early branch, not the generic `elif` chain), via
#: `_handle_say_again`. Directional report IDs adapt typed and brain
#: requests to the installed slotted report rule. `test_crew_console.py`
#: asserts every member of this set either returns a non-empty result from
#: `handle_command`, or is one of the documented no-return exceptions.
DISPATCHED_COMMAND_TOKENS: frozenset[str] = frozenset(
    set(_CLOCK_REPORT_TOKENS)
    | set(_BEARING_REPORT_TOKENS)
    | {
        # An early branch in `handle_command`, ahead of the generic `elif`
        # chain (`_handle_say_again` always returns a non-empty line: the
        # repeat, "Unable, silence.", or "Unable.").
        "say_again",
        # Every other command is a rule id, dispatched through
        # `enabled_rule_ids`/`_handle_rule`. No Python fallback: a ported
        # rule that fails to load answers "Action file error.", never a
        # silent revert.
    }
)

#: `handle_command`'s "this token's call returns `[]`, by design, never a
#: silent dispatch gap" set -- `test_dispatched_command_tokens_all_return_
#: something`'s own exemption list, pulled out as a named constant so the
#: test and `handle_command`'s early-return branches read the same
#: definition rather than two independently-maintained lists.
NO_RETURN_VALUE_COMMAND_TOKENS: frozenset[str] = frozenset({"where_is_it"})


def _active_tasks_by_kind(tasks: list[PendingIntent]) -> list[PendingIntent]:
    """The single most-recently-created non-`"cancelled"` task per `kind`
    -- generalises `logger._active_gaze`'s own "most recent wins"
    selection (there, scoped to `scan_area` alone for gaze purposes) to
    any kind, for `_handle_cancel_task`'s "what is currently governing"
    question. `tasks` is already insertion order (`TaskStore.tasks`'s own
    docstring), so a plain left-to-right overwrite into a per-kind dict
    leaves each kind's *latest* active task as the final value -- an
    older, superseded task of the same kind (e.g. a since-replaced
    `scan_area` command) is real history but not currently active by this
    definition, even though its own `status` may still read
    `"pending"`/`"succeeded"` rather than `"cancelled"`."""
    latest_by_kind: dict[TaskKind, PendingIntent] = {}
    for task in tasks:
        if task.status == "cancelled":
            continue
        latest_by_kind[task.kind] = task
    return list(latest_by_kind.values())


def _join_task_descriptions(descriptions: list[str]) -> str | None:
    """Joins `_describe_task_for_speech`'s per-task phrases into one
    readback subject for `_handle_cancel_task` -- `None` when there is
    nothing to name, the phrase itself when there is exactly one, or an
    `"and"`-joined list when several kinds were cancelled at once
    (`"the scan ahead and the watch"`). Kept deliberately plain (no
    Oxford comma logic, no more than the two kinds this milestone has) --
    a fancier list formatter is not worth building for a set that can only
    ever hold two items today."""
    if not descriptions:
        return None
    if len(descriptions) == 1:
        return descriptions[0]
    return " and ".join(descriptions)


logger = logging.getLogger(__name__)


#: How long an outstanding brain turn waits for a reply before Petrovich
#: speaks "stand by" once, purely deterministically (no model
#: involvement). A round guess at human patience, tunable so a sortie can
#: adjust it without a redeploy.
STAND_BY_AFTER_S: Final[float] = tuning.real(
    "belief.crew_console.STAND_BY_AFTER_S", 2.0, lo=0.5, hi=10.0, status="agreed-guess"
)

#: How long an addressed utterance waits for a brain reply before
#: Petrovich gives up and speaks the turn's unable reason. Too low cuts
#: off a genuinely slow but still-coming answer; too high leaves the
#: pilot wondering whether he was heard at all. It is the turn's own
#: budget, checked every poll regardless of whether a reply ever comes;
#: the same constant also discards a reply whose own timestamp is already
#: old by the time it lands. `hi=60.0` is the user's own hard ceiling
#: ("no more than 1 minute"), enforced by the bound itself.
BRAIN_REPLY_MAX_AGE_S: Final[float] = tuning.real(
    "belief.crew_console.BRAIN_REPLY_MAX_AGE_S",
    20.0,
    lo=1.0,
    hi=60.0,
    status="agreed-guess",
)

#: The tool loop's own round cap. When exceeded, a turn degrades to
#: ask/unable rather than looping forever against a model that keeps
#: calling tools.
BRAIN_MAX_TOOL_ROUNDS: Final[int] = tuning.whole(
    "belief.crew_console.BRAIN_MAX_TOOL_ROUNDS", 4, lo=1, hi=8, status="agreed-guess"
)

#: The fixed line every player command gets while `CrewConsole.refused`
#: is set, i.e. while the live mission's theatre could not be resolved to
#: a loaded world-model store (user's rule: *"On error loud refusal is
#: better."*). Deliberately a single literal string, not a template: the
#: user's own wording, verbatim, so a pilot who hears it twice (voice,
#: text, overlay) hears exactly the same words each time.
WORLD_MODEL_NOT_LOADED_REFUSAL: Final[str] = "system error, world model not loaded"

#: The one-shot spoken line for "at least one effector registry/polled config
#: file failed to load at startup," held until the SPU-8 intercom gate
#: reads open (`drain_config_error`). Same "verbatim user wording" posture
#: as `WORLD_MODEL_NOT_LOADED_REFUSAL`; the console banner (`body.py`'s
#: startup) is the primary channel for the actual file/reason detail --
#: this line is only the pilot-facing heads-up that something is wrong.
CONFIG_ERROR_LINE: Final[str] = (
    "System error, bad sequence file, see the logs. Petrobrain will "
    "continue, but some functionality may not work."
)

#: The two fixed lines `drain_altimeter_qnh_failed` speaks once
#: `belief.altimeter_qnh_sync.advance_altimeter_qnh_sync` terminates in a
#: failed phase, held until the SPU-8 intercom gate reads open, same
#: deferral `CONFIG_ERROR_LINE` uses. "Unable, <because>" -- this
#: project's own convention for an action that is unavailable rather
#: than misheard.
ALTIMETER_QNH_NO_RESPONSE_LINE: Final[str] = (
    "Unable, operator altimeter not responding."
)
ALTIMETER_QNH_TIMEOUT_LINE: Final[str] = "Unable, altimeter pressure not set."

#: The one fixed phrase for **every** rule-file failure, load-time or
#: dispatch-time alike: a pattern clash, a Lua syntax error, a bad
#: `when.speech` call, a Lua error while a handler runs. User, verbatim:
#: *"Rule clash or lua error etc -> std error log and say aloud 'action
#: file error'"* -- one fixed phrase, not a per-cause description; the
#: stderr banner/log line `body.py` writes alongside it is the actual
#: file/reason detail, same split `CONFIG_ERROR_LINE`'s own docstring
#: describes for cockpit config.
ACTION_FILE_ERROR_LINE: Final[str] = "Action file error."

#: `body._resolve_command_reset`'s own one-shot spoken line for "the
#: aircraft layer is up but has not echoed this process's reset epoch
#: after `body.COMMAND_RESET_CONFIRM_TIMEOUT_S`," held until the SPU-8
#: intercom gate reads open, same deferral `CONFIG_ERROR_LINE` uses. The
#: likely cause (a stale deployed `Export.lua`/`Petrobrain/*.lua`) goes in
#: the `WARNING` log line, not here -- this is only the pilot-facing
#: heads-up.
COMMAND_RESET_STALE_LINE: Final[str] = "System error, aircraft scripts out of date."

#: The three proactive briefing-status lines, each held (never dropped)
#: while the SPU-8 intercom is closed, `silenced` is on, or the channel is
#: modeled busy (`drain_briefing_ready`/`drain_briefing_unable`'s own
#: shared gating), and spoken at most once per mission -- same deferral
#: `CONFIG_ERROR_LINE` uses, plus the channel-clear check neither that
#: line nor any of the other one-shot system lines above needs ("when
#: nothing else is being said"). Wording is free to change. "Unable, no
#: briefing yet." is not here -- it is
#: `speech._UNABLE_TEMPLATES["NO_BRIEFING_YET"]`, the `briefing` rule's
#: own fixed `unable(...)` reply, not a proactive one-shot.
BRIEFING_READY_LINE: Final[str] = "Briefing ready."
UNABLE_BRIEFING_LINE: Final[str] = "Unable briefing."
#: Spoken once after the brief page's "Send to Petrovich" has replaced
#: his waypoints, held until the intercom is open (user: *"queue
#: Petrovich to say "Commander, new waypoints received". (when ICS
#: channel is active)"*). Same gating as the briefing lines above, and
#: the same code-side exception to "wording lives in the rule file" (no
#: event rules yet, `[[BL-B95]]`).
WAYPOINTS_RECEIVED_LINE: Final[str] = "Commander, new waypoints received."

#: The forced-handover/self-release wording ("You have controls!", reused
#: for both the unpark-take refusal and Lua's envelope self-release)
#: lives in `belief.flight_control.decide_flight_control` -- that module
#: owns it, not this file, since it is the one place both of those code
#: paths meet. A code-side exception to "wording lives in the rule file"
#: (there are no event rules yet, `[[BL-B95]]`'s `when.event`) -- named
#: here so the exception is not mistaken for precedent, same posture
#: `ALTIMETER_QNH_NO_RESPONSE_LINE` has.


def _is_flight_bypass_category(category: str) -> bool:
    """The urgent-readback scope -- every `"flight_control*"` category
    plus `"flight_handover"`, never `"always"`. One function so
    `handle_command`'s immediate bypass check and
    `drain_pending_rule_dispatch`'s deferred one can never silently
    diverge."""
    return category.startswith("flight_control") or category == "flight_handover"


def _is_deferred_flight_readback_category(category: str) -> bool:
    """Every `"flight_control*"` category, **not** `"flight_handover"`
    (its own `says`-based deferral, `PendingTake`, already waits for Lua
    and must not be double-deferred by this mechanism too) and never
    `"always"`. `handle_command`'s own tail uses this to decide whether a
    dispatch's readback lines are a flight-channel readback to stage
    rather than speak immediately."""
    return category.startswith("flight_control")


#: How long Petrovich holds an understood but not yet actionable rule
#: command, such as a flight command caught by the takeover-settle
#: window, before giving up and speaking "unable" instead of flying it
#: once ready. Raising it risks the pilot waiting through a long silence
#: for a command that was never going to settle (a genuine fault, not a
#: settle delay); lowering it risks "unable" on an ordinary takeover that
#: would have settled a moment later. 5.0 s default: the ordinary settle
#: is expected well under a second (one status push after handover) -- a
#: generous margin that still fails fast, rather than leaving the pilot
#: wondering for the ~14 s worst-case barometric-target correction can
#: take. Unconfirmed against a real takeover.
RULE_GATE_HOLD_TIMEOUT_S: Final[float] = tuning.real(
    "belief.crew_console.RULE_GATE_HOLD_TIMEOUT_S",
    5.0,
    lo=1.0,
    hi=15.0,
    status="agreed-guess",
)


@dataclass(frozen=True)
class PendingRuleDispatch:
    """One rule matched while its category's gate said `HOLD` (the
    takeover-settle case: "hold and fly when ready") -- re-checked every
    poll by `CrewConsole.drain_pending_rule_dispatch` against the
    *current* `CrewState`, not the one at match time. A second command
    matched while one is already held replaces this outright
    (`_handle_rule`'s own assignment: "latest wins," the same convention
    `AiPilotGoalRequest` has for an outstanding flight goal) -- nothing
    here needs to track "there was an earlier one," because there never
    is more than one at a time."""

    rule_id: str
    slots: dict[str, int | str] | None
    category: str
    held_since_sim: float


@dataclass(frozen=True)
class PendingEffectorWrite:
    """One validated `effector.write` dispatch, queued on `CrewConsole.
    pending_effector_writes` for the poll loop to apply -- see that
    field's own docstring for why this is a queue rather than a single
    one-shot slot like `observ_transition`. `request_id` is minted by
    `body.py`'s closure at dispatch time (either thread --
    `itertools.count.__next__` is GIL-atomic, so concurrent dispatches
    still mint distinct ids), not here.

    No dispatch-identity field: a dispatch's own entries stay off the
    shared list entirely until the dispatch itself decides they stand
    (see `queue_effector_write`/`_dispatch_rule`), so nothing ever needs
    to be filtered back out of it -- filtering after an entry is already
    visible would race the poll loop's own unconditional drain."""

    request_id: str
    effector: str
    value: str
    says: str | None


#: Bounds `_pending_positional_replies` the same way audio-adapter's
#: `TranscriptQueue` bounds itself (same cap value, same drop-oldest
#: reasoning: a sustained flood of recognisable-command audio via the
#: network-reachable `/transcribe` path could otherwise grow this list
#: unboundedly in the live `CrewConsole` process's own memory, for the
#: whole sortie). A dropped entry is only a spoken echo, never an
#: unexecuted action -- every command's own immediate side effect
#: (resolving a target, writing a mission-memory mark) already ran
#: unconditionally at command time, before `_speak_or_defer` is ever
#: reached.
_MAX_PENDING_POSITIONAL_REPLIES: Final[int] = 64

#: Bounds `CrewConsole._say_parts_in_flight`: a part whose playback end is
#: never reported (the audio path gone) must not hold memory forever.
_MAX_SAY_PARTS_IN_FLIGHT: Final[int] = 32


@dataclass
class CrewConsole:
    """Holds the `ContactStore` every command reads/mutates through
    `belief.tools`/`belief.speech`, and the `BrainClient` escalations go to.
    `handle_line`/`drain_events` return the lines they spoke (mirroring
    `belief.console.Console.handle_line`'s return-what-was-produced shape)
    so tests can assert on output without capturing stdout."""

    store: ContactStore
    brain_client: BrainClient = field(default_factory=DebugPrintBrainClient)
    output: TextIO | None = None
    #: Mirrors `belief.console.Console.enrichment` -- `None` (the default)
    #: leaves every command's output byte-for-byte the no-enrichment shape,
    #: same guard as `belief.tools`'/`belief.console`'s own `enrichment`.
    enrichment: EnrichmentContext | None = None
    #: The aircraft-layer client, wired by `body.py`'s `main()`. Read by
    #: `_handle_launch` to press Fire Shturm -- `None` (the default) makes
    #: "launch" answer "Unable, no aircraft link."
    aircraft_client: AircraftLayerClient | None = None
    #: The `belief.tasks.TaskStore` -- `_handle_scan`'s registration call
    #: and `_handle_cancel_task` are this field's readers. `body.py`'s
    #: `main()` wires this to the same `ConsolePerceptionRunner.tasks`
    #: instance its poll loop ticks (`TaskStore.tick`). `None` (the
    #: default) means every `scan_*` token reports "no task store
    #: configured" and "Cancel Task" always reports "no pending task",
    #: rather than raising.
    tasks: TaskStore | None = None
    #: The one closure `_handle_brain_tool_call` calls to actually execute
    #: a validated tool call, built by `body.py`'s `_run_brain_tool_fn`
    #: the same "inject a callable over live state, this console never
    #: captures it" way `rules.actions.MarkActionOps` works for the mark
    #: commands (and for the same reason: `belief.tool_api.ToolContext` is
    #: bound to `runner.store`/`runner.enrichment`, read live, never to a
    #: value this console would otherwise have to re-import
    #: `mission_memory` to reach). `None` (every test double that does not
    #: wire it) means a tool call cannot be executed at all --
    #: `_handle_brain_tool_call` then reports it as an `"invalid: tool
    #: execution unavailable"` observation, costing a round rather than
    #: raising.
    run_brain_tool: (
        Callable[[str, dict[str, object], float], ToolObservation] | None
    ) = None
    #: One `say` ref (contact, waypoint, briefed area, place) in crew words
    #: as of now, `None` once it no longer resolves (plan D8). Built by
    #: `body.py`'s `_brain_tool_fns`; marks and memory entries are rendered
    #: here, through `lookup_memory_entry_fn`.
    render_brain_ref: Callable[[str, float], str | None] | None = None
    #: The `memory(refs)` answer final needs the entry's own raw position
    #: to re-render bearing/range against *current* ownship -- the turn's
    #: own cached observation text is not enough (it is a rendered string,
    #: not the position itself). Built by `body.py`'s
    #: `_lookup_memory_entry_fn` over the live `MissionMemory`, same
    #: injected-closure shape as `run_brain_tool` above, for the same
    #: `mission_memory` import-direction reason (`tool_api.py` is the one
    #: `belief/` file allowed to import it).
    lookup_memory_entry_fn: Callable[[str], dict[str, object] | None] | None = None
    #: How many player commands this console has dispatched -- typed free
    #: text and voice's `"fallthrough"` disposition alike ("not a special
    #: case per command"). Incremented from the two surface-level entry
    #: points that are each reached regardless of *how* the player phrased
    #: the request -- `handle_command`'s own top (token dispatch) and
    #: `_handle_utterance`'s top (every free-text utterance, typed or
    #: fallen-through from voice) -- never per-intent inside either one. A
    #: counter rather than a flag or a callback: the poll loop compares it
    #: across one iteration to learn "did the player ask for anything just
    #: now", which stays true for a command surface added later without
    #: this class knowing what the answer is used for. It is deliberately
    #: not reset -- a monotonic count is what makes the comparison safe
    #: across any number of commands in one poll.
    commands_handled: int = 0
    #: The contact id `_handle_follow` most recently resolved its target
    #: to. Reset to `None` at the top of every `handle_command` dispatch
    #: (the only surface `_handle_follow` is reachable from) so a stale
    #: value from an earlier `follow` can never leak into an unrelated
    #: later command's evaluation. `body.py`'s "any command lowers
    #: binoculars" glue block reads this alongside
    #: `OpticState.look_contact_id` to decide whether the just-dispatched
    #: `follow` named the contact already being glassed -- if so, the look
    #: continues rather than being lowered and immediately re-pointed at
    #: the same target.
    last_command_target_contact_id: str | None = None
    #: The dispatching transcript's own "close enough" release-adjacent
    #: wall-clock timestamp, set at the top of every `handle_command` call
    #: (voice-originated calls carry a real value; every other caller --
    #: typed console, confirm-band affirm, the brain's planted `Mention` --
    #: leaves it `None`). User: "use 'close enough'. Timestamp of the
    #: transmission, etc. If it's a few seconds off, that's ok."
    #: `body._poll_transcripts` (this field's one real producer) therefore
    #: fills it from the capture side's own `t_ptt_release_wall` when the
    #: clip carried one, falling back to `t_wall` (recognition-receipt
    #: time, the closest thing to "the transmission" every real transcript
    #: always carries) otherwise -- never the exact PTT-release instant
    #: alone. `mark.here()`'s closure (`body.py`) is the one reader: a real
    #: value means look up `ownship_at_or_before` in the ring buffer rather
    #: than the live sample, so a mark lands close to where the pilot was
    #: when he spoke, not necessarily where the aircraft has since moved to
    #: during recognition latency; `None` (every non-voice caller) falls
    #: back further still, to the live sample at command-handling time --
    #: the third link in the same fallback chain. A plain field rather than
    #: a `handle_command` parameter threaded all the way into the Lua
    #: action call because `mark.here()` takes no Lua-visible arguments at
    #: all (the grammar has nothing to carry it in) -- the closure built in
    #: `body.py` reads this console field live instead, the same way it
    #: reads `runner.theatre` live rather than capturing it at construction
    #: time.
    ptt_release_wall: float | None = None
    #: `engage`/`disengage`'s one-shot signal to `body.py`'s poll loop --
    #: `AttackRunState` itself lives on `logger.ConsolePerceptionRunner`
    #: (beside `optic_state`), not on this class, the same division
    #: `drain_attack_run`'s own docstring states; this class has no way to
    #: replace that state directly, so it leaves a narrow instruction here
    #: instead. Reset to `None` at the top of every `handle_command`
    #: dispatch (the same convention `last_command_target_contact_id`
    #: follows), and consumed-and-cleared by the poll loop the moment it is
    #: applied, so a command that is never repeated does not re-fire every
    #: poll thereafter.
    attack_run_transition: Literal["engage", "disengage"] | None = None
    #: `engage ... missiles`'s own one-shot weapon slot (`[[BL-B67]]`) --
    #: `_handle_engage`'s own `slots.get("weapon")` reading, set alongside
    #: `attack_run_transition` and consumed by `drain_atgm_engage` the
    #: same poll `body.py`'s engage-apply block applies that transition.
    #: `"missiles"` starts (or continues) an ATGM run; anything else
    #: (`"guns"`/`"rockets"`/`None`, a bare `engage`) ends any standing
    #: one. Reset to `None` at the top of every `handle_command` dispatch,
    #: the same convention `attack_run_transition` follows, so a stale
    #: weapon slot from an earlier dispatch this poll loop has not yet
    #: consumed cannot leak into an unrelated later command.
    attack_run_weapon: str | None = None
    #: "Observ on"/"Observ off"'s one-shot signal to `body.py`'s poll loop
    #: (`docs/concept/9K113.md`'s "Observ" glossary: *"Turn on OBSERV in
    #: guidance unit, tell pilot 'Observ on'"*). The same division
    #: `attack_run_transition` states just above: `OpticState.home_phase`
    #: lives on `logger.ConsolePerceptionRunner`, not here, so this class
    #: leaves a narrow instruction instead of mutating state it cannot
    #: reach. Reset to `None` at the top of every `handle_command`
    #: dispatch, same convention as `last_command_target_contact_id`/
    #: `attack_run_transition`, and consumed-and-cleared by the poll loop
    #: the moment it is applied.
    observ_transition: Literal["on", "off"] | None = None
    #: "weapons armed"/"weapons safe", plus `_handle_engage`'s own
    #: attack-run trigger -- the same one-shot signal shape
    #: `observ_transition` has, for the same reason: `GuidanceUnitState`
    #: lives on `logger.ConsolePerceptionRunner`, not here. Reset to `None`
    #: at the top of every `handle_command` dispatch, same convention as
    #: `observ_transition`, and consumed-and-cleared by the poll loop the
    #: moment it is applied.
    weapon_safety_transition: Literal["armed", "safe"] | None = None
    #: `effector.write`'s own cross-thread queue -- a **queue**, not a
    #: single one-shot slot like `observ_transition`/
    #: `weapon_safety_transition` above, because those two each carry
    #: exactly one domain fact at a time (OBSERV is on or off; the weapons
    #: bar is armed or safe), while an ad hoc write names an arbitrary
    #: effector and several *different* effectors can legitimately be
    #: requested before the poll loop next drains this field. Appended to
    #: only via `queue_effector_write` below -- never construct and append
    #: a `PendingEffectorWrite` directly outside a test. **Only ever holds
    #: entries from a dispatch that has already finished and succeeded**:
    #: while a `_dispatch_rule` call is in flight, any write its own Lua
    #: handler requests sits in that call's own thread-local buffer, not
    #: here -- `_dispatch_rule` extends this list with the buffer's
    #: contents on success, or drops the buffer untouched on error, only
    #: after `rule_runner` has already returned. This is what makes
    #: `list.extend`'s own GIL-atomicity sufficient (no lock, same as the
    #: plain `list.append` a write queued outside any dispatch uses): the
    #: poll loop's unconditional per-poll drain can only ever see a
    #: dispatch's writes in the all-or-nothing state its own rollback
    #: already decided, never a write it queued but has not yet decided to
    #: keep. Deliberately **not** reset by `_reset_one_shot_command_state`
    #: (same reasoning as `where_is_it_requested`): an entry committed by
    #: an earlier dispatch this poll has not yet drained must survive an
    #: unrelated later command in between, not just the next poll
    #: boundary. Resets to empty on a mission (re)start for free (not in
    #: `reset_for_new_mission`'s pass-through list) since `effector_state`
    #: itself is dropped wholesale then too -- a pre-restart request would
    #: otherwise apply against the wrong mission's state. Also carries
    #: Lua-built tables (`effector.execute(t)`), in request order with the
    #: writes, through the same buffer-then-commit path.
    pending_effector_writes: list[PendingEffectorWrite | EffectorTable] = field(
        default_factory=list
    )
    #: Thread-local holding the calling thread's own in-flight
    #: `_dispatch_rule` call's write buffer -- `None` outside any dispatch,
    #: else the `list[PendingEffectorWrite]` `_dispatch_rule` itself
    #: created for this call. `queue_effector_write` appends to this
    #: buffer when one is open, so a write requested mid-dispatch never
    #: reaches `pending_effector_writes` until `_dispatch_rule` commits it.
    #: Thread-local, not a plain field, because the poll thread and the
    #: REPL thread each run their own `_dispatch_rule` call independently
    #: and must never see or overwrite each other's buffer.
    _dispatch_write_buffer_local: threading.local = field(
        default_factory=threading.local, repr=False, compare=False
    )
    #: Mode 2's one-shot goal signal to `body.py`'s poll loop -- the same
    #: division `observ_transition`'s own docstring states:
    #: `ParkedFlightState.goal` lives on `logger.ConsolePerceptionRunner`,
    #: not here. Reset to `None` at the top of every `handle_command`
    #: dispatch, same convention as `observ_transition`, and
    #: consumed-and-cleared by the poll loop the moment it applies the
    #: matching action (`set_parked_heading`/`set_parked_altitude`/
    #: `set_parked_speed`).
    ai_pilot_goal_transition: AiPilotGoalRequest | None = None
    #: "Level flight"'s own one-shot signal -- freezes heading, altitude
    #: *and* speed at their current *held* values in one command, which
    #: `ai_pilot_goal_transition` above cannot carry (it is one request
    #: at a time, the same shape every other one-shot signal in this
    #: class takes). `body.py`'s poll loop reads `ParkedFlightState.
    #: held_heading`/`held_altitude`/`held_altitude_ref`/`held_speed`
    #: itself when this is `True` and queues whichever are known. Reset
    #: to `False` at the top of every `handle_command` dispatch, same
    #: convention as `ai_pilot_goal_transition`.
    ai_pilot_level_flight_transition: bool = False
    #: Stage P2b's own one-shot signal -- `"left"`/`"right"`/`"forward"`/
    #: `"back"` opens (or redirects) an HVRT translate press via `belief.
    #: ai_pilot_wheel.set_hvrt_direction`; `"hold"` clears it via `clear_
    #: hvrt_direction`. Same one-shot-signal/reset convention as `ai_
    #: pilot_goal_transition` above.
    ai_pilot_hvrt_transition: AiPilotHvrtDirection | Literal["hold"] | None = None
    #: The one-shot trigger for the 2 m HVRT altitude tap (`hvrt_step`) --
    #: deliberately **separate** from `ai_pilot_hvrt_transition` above: it
    #: is a momentary action, not sticky state
    #: (`AircraftLayerClient.write_ai_pilot_goal`'s own `hvrt_step`
    #: parameter -- see that client method's docstring). Reset to `None` at
    #: the top of every `handle_command` dispatch, same convention.
    ai_pilot_hvrt_step_transition: Literal["up", "down"] | None = None
    #: The CBTM one-shot signal -- which `CbtmAction` to send to
    #: `Export.lua`'s CBTM tick next. Same one-shot-signal/reset convention
    #: as `ai_pilot_hvrt_step_transition` above: `body.py`'s poll loop is
    #: where the actual `cbtm_seq` bump and wire send live, and
    #: `align_phase`/`pre_align_snapshot`'s own mutation (for
    #: `"align"`/`"align_for_launch"`) happens there too, via
    #: `belief.ai_pilot_wheel.cbtm_apply_align`/
    #: `cbtm_apply_align_for_launch` -- this field only ever carries the
    #: *intent*, never decides state.
    ai_pilot_cbtm_transition: CbtmAction | None = None
    #: `take_controls`/`release_controls`'s own one-shot signal to
    #: `body.py`'s poll loop (`_apply_flight_requests`), the same division
    #: `ai_pilot_goal_transition`'s own docstring states: the actual wire
    #: send (on the numbered `flight` channel) lives in the poll loop, not
    #: here. `"take"` or `"release"` -- never both at once, since each
    #: action sets this itself, synchronously, the instant it decides to
    #: act. Reset to `None` at the top of every `handle_command` dispatch,
    #: same convention as `ai_pilot_goal_transition`.
    flight_control_transition: Literal["take", "release"] | None = None
    #: The mode-1 goal-channel sibling of `ai_pilot_goal_transition` --
    #: one `FlightControlGoalRequest` per `axes_*` action call, sent by
    #: `body.py`'s `_apply_flight_requests` as a `set`-kind request on
    #: the numbered `flight` channel. **Not** a rotation/promotion
    #: structure like mode 2's `AiPilotWheelGoal` -- mode 1's wire carries
    #: every goal field in one message with no shared physical button to
    #: arbitrate over (`belief.flight_control`'s own module docstring).
    #: Reset to `None` at the top of every `handle_command` dispatch, same
    #: convention.
    flight_control_goal_transition: FlightControlGoalRequest | None = None
    #: The `says` text for a take request still waiting to be queued as a
    #: `PendingTake` (`_apply_flight_requests` builds the actual
    #: `PendingTake` once it knows the request's own wire `seq`; this field
    #: only carries the *text*, set synchronously by
    #: `CrewConsole.take_controls` alongside `flight_control_transition` so
    #: the two travel together without a second one-shot field).
    pending_take_says: str | None = None
    #: The take request's own deferred ack (`belief.flight_authority.
    #: PendingTake`/`resolve_pending_take`). **Known gap**: a late-accepted
    #: ack arriving after body-layer's own timeout should still be spoken
    #: (not silently swallowed); `resolve_pending_take` does not implement
    #: that -- it drops the pending take at the timeout and never re-checks
    #: that `seq`.
    flight_pending_take: PendingTake | None = None
    #: The release's own text, mirroring `pending_take_says` exactly:
    #: `release_controls` sets this instead of speaking "You have
    #: controls." immediately, so the line waits for Lua's own ack the same
    #: way the take's "I have controls." does. Speaking on `r.acted` alone
    #: would be wrong -- it is true the instant the request is *queued*,
    #: not once Lua has actually released, so the handover could be spoken
    #: before the axis writes had actually stopped.
    pending_release_says: str | None = None
    #: The release's own deferred ack, the exact `flight_pending_take` twin
    #: for the opposite handover direction.
    flight_pending_release: PendingTake | None = None
    #: The readback lines an ordinary `flight_control*`-category dispatch
    #: computed this call, staged here instead of being spoken
    #: immediately. Claimed exactly once, by whichever of `body.py`'s
    #: `_apply_flight_requests`/`_apply_ai_pilot_wheel_goal` actually
    #: sends the numbered request this same poll (`take_pending_flight_
    #: readback_lines`) -- `None` between a dispatch that queued one and
    #: that claim. **Never speak this field directly** -- it has not been
    #: accepted by Lua yet; `pending_flight_readbacks` below is what
    #: speaks.
    pending_flight_readback_lines: list[str] | None = None
    #: The FIFO of sent, not-yet-resolved flight-channel readbacks (ack
    #: outcomes in seq order), resolved against `fd_acks` by
    #: `drain_flight_control`/`belief.flight_authority.
    #: resolve_pending_flight_readbacks` every poll. Appended to in
    #: wire-send (`seq`) order, so the list is already in seq order by
    #: construction -- `resolve_pending_flight_readbacks` relies on that,
    #: not on sorting.
    pending_flight_readbacks: list[PendingFlightReadback] = field(
        default_factory=list, repr=False
    )
    #: "Where is it?"'s one-shot signal to `body.py`'s poll loop -- the
    #: same division `attack_run_transition`'s own docstring states:
    #: `AttackRunState`/`OwnshipState`/the resolving optic all live on
    #: `logger.ConsolePerceptionRunner`, not here, so this class leaves a
    #: narrow instruction instead of computing or speaking the answer
    #: synchronously (`_handle_where_is_it`'s own docstring). **Not** reset
    #: at the top of `handle_command` dispatch (unlike
    #: `attack_run_transition`/`observ_transition`): this signal's
    #: consumer, `drain_where_is_it`, runs at the top of the *next* poll
    #: rather than later in the same one, so an unrelated command
    #: dispatched in between (voice or brain) must not wipe it first. Only
    #: `_handle_where_is_it` sets it and only `drain_where_is_it`'s own
    #: consumption (or a mission reset) clears it.
    where_is_it_requested: bool = False
    #: The co-moving field alongside `where_is_it_requested` -- *this*
    #: dispatch's slots (`referent`/`descriptor`/`clock`, or `None` for a
    #: bare "where is target"), set together with the flag above by
    #: `_handle_where_is_it` and consumed together by `drain_where_is_it`,
    #: which resets both. Never left holding an already-answered request's
    #: slots.
    where_is_it_slots: dict[str, int | str] | None = None
    #: The short-window "what was Petrovich last talking about" ledger
    #: (`belief.referent.ReferentMemory`), recorded into by `_print`
    #: whenever a caller passes `mentions`, read by
    #: `_resolve_referent_target`. Not in `reset_for_new_mission`'s
    #: "survives" list, so a mission restart resets it to empty for free
    #: (`__init__`'s `default_factory` applies) -- a mention from a
    #: mission that just ended is not something "it"/"that" should still
    #: point at.
    _referent_memory: ReferentMemory = field(default_factory=ReferentMemory, repr=False)
    #: The current dispatch's referent-worthy subject(s), set by a handler
    #: before returning and read by `handle_command`'s/`handle_line`'s/
    #: `_handle_brain_reply`'s own tail `_print` call, the same "handler
    #: sets a narrow instruction, the caller applies it" shape
    #: `last_command_target_contact_id` uses. Reset to `None` at the top of
    #: every `handle_command`/`handle_line` dispatch so a stale value from
    #: an earlier command cannot leak into an unrelated later one's mention
    #: recording. A handler that defers its readback through
    #: `_speak_or_defer` passes `mentions` to that method directly instead
    #: (carried on the deferred entry, not through this field) -- see that
    #: method's own docstring.
    _pending_mentions: list[Mention] | None = field(default=None, repr=False)
    #: "Say again"'s repeat target: the latest message `_print` actually
    #: handed to speech (see `_print`'s own docstring for why recording is
    #: gated the same way the speech push itself is -- a line suppressed by
    #: `silenced` was never heard, so it must never become what a later
    #: "say again" repeats). `None` until the first qualifying `_print`
    #: call of a mission. Not in `reset_for_new_mission`'s "survives" list,
    #: so a mission restart resets it to `None` for free -- a message from
    #: the mission that just ended is not something "say again" should
    #: still reach for.
    last_message: LastSpokenMessage | None = field(default=None, repr=False)
    #: The brain turn (`BrainTurn.utterance_id`, i.e. `_brain_turns`' own
    #: key) currently dispatching through `handle_command`, if any. Set by
    #: `_handle_brain_command` for the duration of its one
    #: `handle_command(...)` call and reset to `None` immediately after
    #: (never through `handle_command`'s own reset-before-dispatch block --
    #: it must survive that reset, not be wiped by it); read by
    #: `_speak_or_defer` so a positional readback a brain command defers is
    #: tagged with this turn id, the same way `correlation_id` is threaded
    #: through. A later addressed utterance superseding this turn then
    #: drops the tagged entry (`_drop_positional_replies_for_turns`).
    _pending_brain_turn_id: str | None = field(default=None, repr=False)
    #: Optional sink for every recognised transcript and what was done
    #: about it (`--speech-log`). Same optional-collaborator shape as
    #: `speech_client`: `None` is a true no-op.
    #:
    #: **It exists because an unmatched utterance was previously
    #: unobservable.** A transcript that matched no command fell through to
    #: escalation, and the default brain client does nothing at all -- so
    #: the most interesting case for debugging recognition, "what did he
    #: hear that he could not act on", left no trace anywhere. Matched ones
    #: are logged too: false fires are only findable by seeing what he
    #: *did* act on.
    transcript_log: Callable[[dict[str, object]], None] | None = None
    #: Spoken-audio sink, `None`-means-no-op -- a second, separate optional
    #: field read by `_print` every time `CrewConsole` produces spoken
    #: text. `bypass_gate` (already computed for the overlay `"!! "`
    #: prefix) is threaded straight through as `push_speech`'s `urgent`
    #: argument -- no new signal invented. `body.py`'s `main()` always
    #: builds and wires one (speech in/out are unconditional), from a
    #: `belief.audio_client.AudioAdapterClient` built from the required
    #: `--audio-adapter-url`.
    speech_client: AudioAdapterClient | None = None
    #: Warn-and-keep-trying state machine for an unreachable audio adapter
    #: (user's rule: "warn and keep trying ... as with a bad config
    #: file"). `None` (the default, every test that doesn't care about
    #: this) falls back to a full traceback logged on every failed push.
    #: When `body.py`'s `main()` sets this, the *same*
    #: `connection_reporter.ConnectionReporter` instance is shared with
    #: `_poll_transcripts`'s own failure/success reporting (`main()`
    #: constructs exactly one, for exactly this reason) -- without that
    #: sharing, a push failure and a poll failure for the same underlying
    #: outage would each independently announce "disconnected", and a
    #: success on either path would silence the other's still-true
    #: "disconnected" state. See that class's own docstring for why state
    #: is tri-valued and transition-only.
    audio_adapter_reporter: ConnectionReporter | None = None
    #: The optional collaborator that moves `push_speech` off whichever
    #: thread calls `_print` and onto its own background worker thread.
    #: `None` (the default, every test that doesn't care about this) is a
    #: true no-op: `_print`'s speech branch falls back to a synchronous
    #: `speech_client.push_speech` call -- same optional-collaborator shape
    #: as every other additive field on this class. `body.py`'s `main()`
    #: always constructs and wires one, since speech is unconditional; the
    #: risk of `main()` ever forgetting to pass this alongside
    #: `speech_client=` is accepted, not guarded against structurally.
    speech_worker: SpeechWorker | None = None

    #: Optional callback invoked for every line this console speaks, with
    #: `(line, urgent)` -- `body` wires it to `belief_truth_log.
    #: BeliefTruthLogWriter.write_speech` so what Petrovich says lands on
    #: the same timeline as the belief-versus-truth rows (user: "then all
    #: the information would be in one log file").
    #:
    #: **A callback rather than the writer itself, deliberately.** This
    #: module lives in `belief/` and `belief_truth_log` imports *from*
    #: `belief/` -- holding the writer here would close that loop. The
    #: callback keeps the dependency pointing one way, and matches the
    #: optional-sink shape `output`/`speech_client`
    #: already use. `body` supplies a closure that can read the current
    #: gaze and optic at call time, which is the part that makes these
    #: rows answer "what was he looking at when he said that".
    #:
    #: **Third parameter** -- `attack_run_fields`, a plain dict (`None`
    #: for every non-attack-run line) carrying the attack-run target's
    #: contact id, tier, and current azimuth/elevation error, so a sortie's
    #: guidance lines are triaged from the log instead of recalled.
    #: `drain_attack_run` is the only caller that ever supplies it, and
    #: always for a single-line `_print` call -- see that method's own call
    #: site.
    #:
    #: **Four more parameters** -- `correlation_id` (the
    #: command/transcript that produced this line, `None` for typed
    #: dispatch and every line with no voice origin) and the `push_speech`
    #: call's own `time.monotonic()` bracket (`push_sent_wall`/
    #: `push_acked_wall`/`push_duration_s`, all `None` when nothing was
    #: pushed to `speech_client` at all) -- `_print` measures these for the
    #: fallback (no-`speech_worker`) path; `SpeechWorker` measures them for
    #: the worker path instead, and `CrewConsole.drain_speech_results` is
    #: what calls this callback for that path. Either way, this callback
    #: only carries them to `write_speech`.
    speech_log_sink: (
        Callable[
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
        ]
        | None
    ) = None
    #: Playback-ended events from the audio path (`audio_events_api.py`,
    #: `plans/ac-b6-playback-stopped/plan.md`), drained into `scheduler.
    #: playback` once per poll by `drain_speech_results`. `None`: no
    #: listener, so busy stays on the estimate.
    audio_events: AudioEventInbox | None = None
    #: Called with `(t_sim, correlation_id, outcome, reason)` for every
    #: playback event drained -- `body` wires it to `BeliefTruthLogWriter.
    #: write_playback`, next to the speech rows. A callback for the same
    #: reason `speech_log_sink` is one.
    playback_log_sink: Callable[[float, str, str, str], None] | None = None
    #: The speech-time scheduler `drain_events` delegates to. One scheduler
    #: per `CrewConsole` (per-session occupancy state), mirroring every
    #: other optional-sink field above in spirit though it is never
    #: `None`: unlike `speech_client`, scheduling applies to *every* sink
    #: ("One crew voice, one channel"), so there is no no-op state for this
    #: field to have.
    scheduler: CalloutScheduler = field(default_factory=CalloutScheduler)
    _next_utterance_number: int = field(default=0, repr=False)
    #: Confirm-band state -- set by `handle_transcript` when a matched
    #: command lands in the confirm band (or is ambiguous), cleared on the
    #: next call once it is answered, discarded, or expired
    #: (`CONFIRM_WINDOW_S`). `None` means no question is currently open.
    _pending_confirmation: PendingConfirmation | None = field(default=None, repr=False)
    #: A long command heard with a part missing, held while Petrovich
    #: waits for that part (`belief.voice_repair`). Expiry is checked
    #: lazily on the next transcript: a silent drop needs no tick.
    _pending_repair: PendingRepair | None = field(default=None, repr=False)
    #: The step-4 brain template pick in flight, if any.
    _pending_pick: PendingPick | None = field(default=None, repr=False)
    #: The open "Which one? Group 1, ..." question; cleared by any other
    #: command, "disregard", an addressed utterance or expiry.
    _pending_target_choice: PendingTargetChoice | None = field(default=None, repr=False)
    #: a scan-first "target boresight" waiting for a
    #: contact to appear in the HUD box (`drain_boresight_target`).
    _pending_boresight_target: PendingBoresightTarget | None = field(
        default=None, repr=False
    )
    #: The open "Scan or report?" question over a step-3 tie; cleared by
    #: its answer, any other input, "disregard" or expiry.
    _pending_clarification: PendingClarification | None = field(
        default=None, repr=False
    )
    #: Mark N's believed position `(x, z)`, or `None` when there is no
    #: mark N; set by `body.py` over the mission memory.
    mark_position: Callable[[int], tuple[float, float] | None] | None = field(
        default=None, repr=False
    )
    #: `now_sim` at which the last confirm question stopped being
    #: answerable -- set when one expires, so a yes/no word arriving just
    #: after the window can still be recognised as a *late answer* rather
    #: than escalated to the brain layer as free speech (see
    #: `CONFIRM_LATE_ANSWER_GRACE_S`, and `handle_transcript`'s own
    #: docstring for why that escalation was the defect the pilot heard).
    #: `None` means no question has ever expired on this console.
    _confirmation_expired_sim: float | None = field(default=None, repr=False)
    #: One `BrainTurn` per `utterance_id`. `_handle_brain_reply` pops a
    #: turn once its reply lands; `_expire_overdue_brain_turns` pops one
    #: that outlived its budget; `_start_brain_turn` pops *every* entry
    #: when a new addressed utterance supersedes them (brain-layer itself
    #: only ever holds one job in flight). `.pop`/`.get` on a dict degrade
    #: to `None` cleanly for a reply that arrives for a turn no longer
    #: tracked (raced by a newer escalation client-side,
    #: `belief.brain_client.BrainLayerClient`'s own newest-wins slot),
    #: rather than needing a separate "does this match what I'm tracking"
    #: branch.
    _brain_turns: dict[str, BrainTurn] = field(default_factory=dict, repr=False)
    #: Positional readbacks deferred because the channel was modeled busy
    #: at command time, drained once per poll by
    #: `drain_pending_positional_replies`. Not in `reset_for_new_mission`'s
    #: "survives" list, so a mission restart resets it to `[]` for free
    #: (`__init__`'s default applies) -- a deferred readback from a mission
    #: that just ended has nothing left to be current about.
    _pending_positional_replies: list[_PendingPositionalReply] = field(
        default_factory=list, repr=False
    )
    #: Playback id -> the `say` answer and part index that line spoke
    #: (plan D12), until its playback ends. An interrupted or dropped part
    #: resumes the answer from there (`_drain_playback`).
    _say_parts_in_flight: dict[str, tuple[_SayAnswer, int]] = field(
        default_factory=dict, repr=False
    )
    #: Whether the one-time overflow warning below has already fired.
    #: Logged once rather than once per drop (mirroring `body.py`'s
    #: `_warn_live_los_coverage_gap_once` edge-trigger shape): under a
    #: sustained flood this list sits at `_MAX_PENDING_POSITIONAL_REPLIES`
    #: continuously, so "log on every drop" would flood the log for the rest
    #: of the sortie instead of saying it once. Not in `reset_for_new_
    #: mission`'s "survives" list, so a mission restart resets it to `False`
    #: for free, same as `_pending_positional_replies` itself.
    _positional_reply_overflow_warned: bool = field(default=False, repr=False)
    #: Set by `_handle_silence` while `silence` is in effect; cleared the
    #: moment any *other* command reaches `handle_command` or `_act`
    #: (user's rule: "any subsequent command will end silence"). While
    #: `True`, `_print` never pushes to `speech_client` -- **absolute
    #: silence, including an injected urgent call** (`bypass_gate=True`),
    #: per the user's explicit choice: he was shown the risk in those terms
    #: (silenced near a friendly airbase, a Shilka opens up and says
    #: nothing) and chose absolute over "urgent still gets through" anyway.
    #: `output` (printed/crew-text) is deliberately **not** gated on this
    #: flag -- the use case is audio ("during radio traffic"), so the text
    #: surface keeps working; only spoken audio goes quiet.
    #: `self.scheduler` keeps ticking normally while this is `True`
    #: (`drain_events` is unconditional) so belief events are still chosen,
    #: rendered and consumed at the scheduler's own pace -- **suppressed,
    #: not deferred**: nothing is held back to be dumped the moment silence
    #: ends, it is simply never voiced. **One stated exception**:
    #: `_handle_say_again`'s own "Unable, silence." line, pushed via
    #: `_print`'s `override_silence=True` -- the pilot's direct answer to
    #: his own "say again", and nothing else. `silenced` itself is not
    #: cleared by it (`_handle_say_again` returns before `handle_command`'s
    #: own `self.silenced = False` reset would otherwise run).
    silenced: bool = field(default=False, repr=False)

    #: Loud-refusal mode -- set by `body._enter_refusal_mode` when a
    #: mission-start event's live theatre could not be resolved to a
    #: loaded world-model store (unknown theatre, missing/unbuilt store, a
    #: failed open, a mismatched built region, or no `--world-model-dir`
    #: to resolve one from at all). While `True`, every player command
    #: this class dispatches (`handle_command`, `handle_line`,
    #: `handle_transcript`) is answered with the fixed
    #: `WORLD_MODEL_NOT_LOADED_REFUSAL` line instead of being acted on --
    #: see `_refusal_response`. Cleared by `body._maybe_switch_theatre`
    #: the next time a mission (re)start resolves its theatre
    #: successfully; never cleared by `reset_for_new_mission` passing it
    #: through (it resets to `False` with the rest of per-mission state,
    #: same as every other non-preserved field -- `_check_for_new_mission`
    #: re-evaluates it immediately afterward via `_maybe_switch_theatre`,
    #: which sets it right back to `True` if the *new* mission's own
    #: theatre still fails to resolve).
    refused: bool = field(default=False, repr=False)

    #: Refreshed every poll (`body.py`, the same place `enrichment` is
    #: refreshed) from `ownship.alt_agl_m <= ON_GROUND_AGL_THRESHOLD_M`.
    #: Read by `handle_command` to refuse a `_LOOK_COMMAND_TOKENS` member
    #: with "Unable, on the ground." -- perception itself is gated in
    #: `body.py`'s poll loops, not here; this field only decides what
    #: `handle_command` answers. Defaults to `True`: before the first
    #: telemetry poll resolves this from real `OwnshipState`, "on the
    #: ground" is the safe assumption to refuse look commands under, the
    #: same direction `alt_agl_m`'s own `0.0` default takes.
    on_ground: bool = field(default=True, repr=False)

    #: Refreshed every poll (`body.py`, the same place
    #: `on_ground`/`enrichment` are refreshed) from
    #: `belief.sight_effector.sight_ready(runner.guidance_unit_state)`.
    #: Read by `_handle_observ_on` to refuse an OBSERV-on request with
    #: `render_unable("GUIDANCE_NOT_READY")` while the guidance unit has
    #: not finished powering up -- perception/the power-up sequencer itself
    #: is driven in `body.py`, not here; this field only decides what
    #: `_handle_observ_on` answers. Defaults to `False` (not `on_ground`'s
    #: `True`): before the first poll resolves this from real
    #: `GuidanceUnitState`, "not ready" is the safe assumption to refuse
    #: OBSERV-on under.
    sight_ready: bool = field(default=False, repr=False)

    #: The latched aircraft (BL-18, `belief.aircraft_config`), refreshed
    #: every poll by `body.py`; `None` until the aircraft is latched. Read
    #: through `lacks` and `petrovich_station`.
    aircraft_config: AircraftConfig | None = field(default=None, repr=False)

    #: Refreshed every poll (`body.py`, the same place
    #: `on_ground`/`sight_ready` are), from `runner.attack_run_state is not
    #: None` (the same test `_active_gaze`'s own `attack_run_engaged`
    #: uses). Read by `_start_point` to refuse a `look <where>` with
    #: `render_unable("ATTACK_RUN_ENGAGED")` while a run is engaged -- the
    #: attack run's own gaze claim already wins the sight once a decision
    #: is made (`optic_policy._apply_guidance`); this field only decides
    #: whether a new `look` command is *accepted* at all. Defaults to
    #: `False` (not `on_ground`'s `True`): before the first poll resolves
    #: this from real `AttackRunState`, no run can plausibly be engaged
    #: yet.
    attack_run_engaged: bool = field(default=False, repr=False)

    #: Refreshed every poll (`body.py`, the same place `sight_ready` is)
    #: from `runner.optic_state.home_phase is OpticPhase.SIGHTING`. Read by
    #: `drain_pending_point_request` alongside `sight_ready` -- "ready"
    #: means *both*: the lamp (`sight_ready`) is already checked
    #: synchronously, before a point request is ever queued, at
    #: `_handle_observ_on`; this field is the one poll of lag still
    #: outstanding once that lamp is lit (`decide()`'s own phase cycle
    #: moves `home_phase` into `SIGHTING` at its *next* phase boundary).
    #: Defaults to `False`, the safe "not yet" assumption before the first
    #: poll resolves it from real `OpticState`.
    sight_phase_is_sighting: bool = field(default=False, repr=False)

    #: Refreshed every poll (`body.py`, beside `sight_phase_is_sighting`)
    #: from `runner.sight_head.mode == "free"`: the gyros have aligned
    #: (lamp 898), 10-13 s after "observ on" in DCS
    #: (`aircraft-layer/research/2026-10-22-9k113-ai-axis-obedience-prior-
    #: art.md`). Every `look` waits for it, so its sweeps never run
    #: while the sight cannot point. `False` until the first poll.
    sight_aligned: bool = field(default=False, repr=False)

    #: Mode 2 (AI pilot overlay) state -- refreshed every poll (`body.py`,
    #: the same place `sight_ready`/`on_ground` are) from
    #: `runner.parked_flight_state`. Read-only state params for the
    #: handlers below (`ai_mode`/`held_heading`/`held_altitude`/
    #: `held_altitude_ref`/`held_speed`) -- never mutated here; `body.py`
    #: owns the real write via `decide_ai_pilot_wheel`/the actions in
    #: `belief.ai_pilot_wheel`.
    parked_flight_state: ParkedFlightState = field(
        default_factory=ParkedFlightState, repr=False
    )

    #: Mode 1 -- the same "refreshed every poll, never mutated here" shape
    #: as `parked_flight_state` immediately above, from
    #: `runner.flight_control_state` (`advance_flight_control_state`,
    #: `body.py`). A read-only diagnostics mirror only (measured telemetry,
    #: handover-diagnostics fields, A9 bands, slip-ball) -- it carries no
    #: handover phase; `flight_authority_state` below is the one mode
    #: authority and `flight_pending_take` the one in-flight handover
    #: request.
    flight_control_state: FlightControlState = field(
        default_factory=FlightControlState, repr=False
    )

    #: The one mode-authority/desired-state mirror, refreshed every poll by
    #: `body.py` (`advance_flight_authority`, never mutated here).
    #: `flight_mode()`/`current_crew_state()`'s `has_controls`/`held_*`
    #: read this field, not `parked_flight_state.parked_active`/anything
    #: on `flight_control_state` -- Lua is the one mode authority.
    flight_authority_state: FlightAuthorityState = field(
        default_factory=FlightAuthorityState, repr=False
    )

    #: A sim-time reading no existing path threads `now_sim` from
    #: `handle_command` down into a rule's own action invoke (`rules.
    #: actions`' `(ctx, args) -> dict` shape carries neither). Refreshed
    #: every poll by `body.py`, same place `on_ground`/`ias_kmh` are,
    #: rather than widening the rule-dispatch chain for one field: at
    #: most one poll interval (~1 s) stale against the actual moment the
    #: command was heard. `None` before the first poll.
    poll_now_sim: float | None = field(default=None, repr=False)

    #: `drain_ai_pilot_wheel_speech`'s own edge-trigger bookkeeping --
    #: `True` once "Unable, not ready." has been spoken for the current
    #: exhausted mode-cycle attempt, reset the instant `Export.lua`'s own
    #: `goal_progress` reports anything other than `"mode_blocked"` (a
    #: new attempt, or the goal resolved/changed) -- so a goal that stays
    #: blocked across many polls is announced once, per the pilot's own
    #: answer ("spoken once per exhausted attempt"), not every poll.
    _ai_pilot_mode_blocked_spoken: bool = field(default=False, repr=False)

    #: A `look <where>` queued while OBSERV was off, confirmed on, and now
    #: waiting for `sight_ready`/`sight_phase_is_sighting` both to hold.
    #: Drained once per poll by `drain_pending_point_request`, the same
    #: deferred-action shape `_pending_positional_replies` follows. At
    #: most one may be pending at a time -- a later `look` command
    #: supersedes it via the ordinary `point_request_transition` path, same
    #: as it would a running bounded look (at most one of
    #: `pending_point_request`/the active bounded-look state is set at a
    #: time).
    pending_point_request: PendingPointRequest | None = field(default=None, repr=False)

    #: The one-shot signal `body.py` sets (`OpticState.point_clear_label`,
    #: forwarded the same poll it is read) when a bounded `look` just
    #: completed `POINT_SWEEP_COUNT` traversals with nothing found. Drained
    #: (spoken) by `drain_pending_point_clear`, the same per-poll shape
    #: `drain_pending_positional_replies` has.
    pending_point_clear: str | None = field(default=None, repr=False)

    #: Supersession: a one-shot signal
    #: `handle_command`/`drain_pending_point_request` set for `body.py` to
    #: apply to `runner.optic_state.bounded_look`, the one field this class
    #: cannot reach directly (it is owned by `body.ConsolePerceptionRunner`,
    #: not `CrewConsole`). `None` (the default, and the common case) means
    #: "nothing to apply this poll" -- mirrors `attack_run_transition`/
    #: `observ_transition`/`weapon_safety_transition`'s own one-shot-signal
    #: shape. `"clear"` replaces `bounded_look` with `None` (a superseding
    #: command); a `BoundedSightLook` instance replaces it with that value
    #: (a new bounded look starting) -- the two are set from the same
    #: attribute because a *start* always implies a *clear* of whatever was
    #: running before it, so the last write in one dispatch is the only one
    #: that needs to reach `body.py`.
    point_request_transition: Literal["clear"] | BoundedSightLook | None = field(
        default=None, repr=False
    )

    #: Set at startup (by `body.py`'s config-loading step) when at least
    #: one effector registry or polled config file failed to load; drained by
    #: `drain_config_error` the first poll the SPU-8 intercom gate reads
    #: open. Passed through `reset_for_new_mission` deliberately ("a
    #: mission restart does not clear it"), since it describes this
    #: *process*'s own startup state, not per-mission state -- the opposite
    #: default from every other field this class resets on a mission
    #: (re)start.
    config_error_pending: bool = field(default=False, repr=False)

    #: Mirrors `body.ConsolePerceptionRunner.command_reset_confirmed`,
    #: refreshed every poll by `body.py` right after
    #: `_resolve_command_reset` runs (never cached beyond that one call
    #: site). Read by `current_crew_state()` and, through it, every
    #: `flight_control*` gate (`rules.gates._require_controls`): while
    #: `False`, a flight goal is refused `"unable, not ready"` immediately
    #: rather than accepted and held forever with no feedback. Defaults
    #: `True` -- a `CrewConsole` built without a poll loop driving it (the
    #: overwhelming majority of tests) is never gated by a reset it never
    #: runs.
    commands_ready: bool = field(default=True, repr=False)

    #: Set by `body._resolve_command_reset` once the aircraft layer is up
    #: but the reset has not confirmed after
    #: `body.COMMAND_RESET_CONFIRM_TIMEOUT_S`; drained by
    #: `drain_command_reset_slow` the first poll the SPU-8 intercom gate
    #: reads open. **Preserved across a mission restart**, same reasoning
    #: as `config_error_pending` above -- it describes this process's own
    #: reset state, not per-mission state.
    command_reset_slow_pending: bool = field(default=False, repr=False)

    #: Set by `body._run_crew_text_poll_loop`'s poll block on a `running ->
    #: failed_*` phase transition of `runner.altimeter_qnh_sync`; drained
    #: by `drain_altimeter_qnh_failed` the first poll the SPU-8 intercom
    #: gate reads open. **Not** preserved across a mission (re)start
    #: (unlike `config_error_pending` above): this condition describes
    #: *this mission's* sync attempt, not the process's own startup state,
    #: so it resets with everything else and is re-armed fresh by the next
    #: mission's own attempt if that one also fails.
    altimeter_qnh_failed_pending: bool = field(default=False, repr=False)

    #: The three proactive briefing-status one-shot flags, set by
    #: `body.py`'s poll loop from `belief.briefing.BriefingEvents.
    #: say_ready`/`say_questions`/`say_unable`, drained by
    #: `drain_briefing_ready`/`drain_briefing_questions`/
    #: `drain_briefing_unable`. **Not** preserved across a mission
    #: (re)start (unlike `config_error_pending`) -- each describes *this
    #: mission's* briefing attempt, and `advance_briefing_state` re-arms
    #: them fresh (or not) from the new mission's own transitions, never
    #: from whatever the previous mission left pending.
    briefing_ready_pending: bool = field(default=False, repr=False)
    briefing_unable_pending: bool = field(default=False, repr=False)
    #: Set by the waypoint listener thread after MI's Send (a single bool
    #: store), drained by `drain_waypoints_received` on the poll thread.
    #: Not preserved across a mission (re)start.
    waypoints_received_pending: bool = field(default=False, repr=False)

    #: `body.py`'s own closure over its `RuleSandbox`/current
    #: `RuleSet`/`ActionContext`; `(token, slots) -> (lines, error)`.
    #: Deliberately a plain tuple, not a `rules.engine.RuleOutcome`, so
    #: this module imports nothing from `rules.engine`/`rules.actions`/
    #: `rules.loader` -- those three import `CrewConsole`, so this module
    #: importing any of them back would be a real cycle. `rules.gates` is
    #: a leaf module (depends only on `belief.crew_state`) with no edge
    #: back here, so `_handle_rule`'s own category gate check imports it
    #: directly -- the concern is the handler/engine indirection, not every
    #: module under `rules/`. `None` is every test/caller that builds a
    #: `CrewConsole` with no rule engine wired -- `enabled_rule_ids` is
    #: then always empty too, so `handle_command` never reaches
    #: `_handle_rule` in that case.
    rule_runner: (
        Callable[[str, dict[str, int | str] | None], tuple[list[str], bool]] | None
    ) = field(default=None, repr=False)
    #: `(trigger, role) -> (lines, error)`, running every rule bound to
    #: that trigger. Built in `body.py` beside `rule_runner`; `None` when
    #: no rule engine is wired.
    trigger_rule_runner: Callable[[str, str], tuple[list[str], bool]] | None = field(
        default=None, repr=False
    )
    #: Radio commands: `(transcript, token, ambiguous, slots, addressee) ->
    #: rule failed`, run by the wingmen (`wingbrain.radio.WingmanRadio.
    #: command`), never by Petrovich. `None` drops radio transcripts.
    radio_rule_runner: (
        Callable[
            [
                str,
                str | None,
                bool,
                dict[str, int | str] | None,
                int | Literal["flight"] | None,
            ],
            bool,
        ]
        | None
    ) = field(default=None, repr=False)
    #: `[[WB-4]]` wingman triggers: `(trigger, flight number) -> (lines
    #: Petrovich speaks, rule failed)` (`WingmanRadio.trigger`).
    wingman_trigger_runner: Callable[[str, int], tuple[list[str], bool]] | None = field(
        default=None, repr=False
    )
    wingman_share_contact: Callable[[str, str, float], bool] | None = None
    wingman_playback_ended: Callable[[str, float, bool], None] | None = field(
        default=None, repr=False
    )
    # Present only during synchronous speech dispatch. Trigger actions use
    # their own simulation clock and have no speech correlation ID.
    rule_speech_context: tuple[float, str | None, str] | None = field(
        default=None, repr=False
    )
    #: The rule ids currently dispatchable -- loaded cleanly from
    #: `config/rules/*.lua` **and** accepted by the audio-adapter's own
    #: collision check. `DISPATCHED_COMMAND_TOKENS`'s own readers (this
    #: field's callers) check static tokens **or** membership here; a rule
    #: id the adapter has since rejected (or that a reload dropped) is
    #: removed from this set by `body.py`, so a stale transcript naming it
    #: answers `NO_SUCH_COMMAND` rather than running.
    enabled_rule_ids: frozenset[str] = field(default_factory=frozenset, repr=False)
    #: `rule_id -> category`, set alongside `enabled_rule_ids` by every
    #: `set_enabled_rule_ids` call (same lifecycle: reset to `{}` on
    #: mission restart, repopulated synchronously by `body.py`'s own reload
    #: handler, same as `enabled_rule_ids` above). `_handle_rule` falls
    #: back to `"always"` for a rule id this map does not carry -- every
    #: real load always sets it (`rules.engine` validates a rule's category
    #: at load time), so the fallback exists only for a hand-built test
    #: fake that enables a rule id without ever caring about gating.
    rule_categories: dict[str, str] = field(default_factory=dict, repr=False)
    #: Every rule id this process has ever had enabled, union across every
    #: `set_enabled_rule_ids` call -- grows, never shrinks, never reset by
    #: `reset_for_new_mission` (same reasoning as `config_error_pending`:
    #: this describes the process's own history, not per-mission state).
    #: What lets `handle_command`'s final `else` distinguish "a rule id
    #: the adapter just matched against a since-dropped rule" (speaks
    #: `NO_SUCH_COMMAND`, never silent) from "a token that was never a
    #: command at all" (silent + logged, `test_unknown_token_returns_
    #: nothing_and_logs_a_warning`'s own case). Written only by
    #: `set_enabled_rule_ids` -- never assign `enabled_rule_ids` directly.
    _ever_enabled_rule_ids: frozenset[str] = field(
        default_factory=frozenset, repr=False
    )
    #: The rules the brain may run (`belief.brain_commands`), rebuilt by
    #: `set_enabled_rule_ids` whenever it is given the rule patterns.
    brain_catalogue: BrainCatalogue = field(default=EMPTY_CATALOGUE, repr=False)
    #: "Fly to mark N"'s own standing, mode-agnostic goal. Written by
    #: `fly_to_mark` (creation) and `body.py`'s per-poll driver
    #: (`drain_mark_flight`, which calls `belief.mark_flight.
    #: decide_mark_flight` and writes the result back here); cleared by
    #: every rule-facing heading/turn/level-off method, every hover and
    #: break command, and both handover paths -- `None` whenever no
    #: fly-to-mark is standing, including the common case where none was
    #: ever asked for.
    mark_flight_goal: MarkFlightGoal | None = field(default=None, repr=False)
    #: Set (or re-set) by `body.py` every time a rule load/reload has at
    #: least one load-time failure. **Re-armed by every reload that has
    #: failures**, unlike `config_error_pending`: a reload is the user's
    #: edit-and-retry loop, so the next load's own failure set is what
    #: matters, not whatever an earlier, possibly already-fixed load left
    #: pending. Resets to its declared default here and is **not** passed
    #: through by `reset_for_new_mission` -- `body.py`'s mission-restart
    #: handler recomputes it synchronously from the fresh reload, the same
    #: shape `enabled_rule_ids` above has.
    action_file_error_pending: bool = field(default=False, repr=False)
    #: One rule held pending its category's gate (`PendingRuleDispatch`'s
    #: own docstring). `None` the overwhelming majority of the time (every
    #: category other than `flight_control`'s `settling` window resolves to
    #: `PASS`/`UNABLE` immediately, never `HOLD`). Reset to its declared
    #: default (`None`) on a mission (re)start, same as every other
    #: one-shot command-transition field -- a held command from the mission
    #: that just ended must never be flown into the new one.
    pending_rule_dispatch: PendingRuleDispatch | None = field(default=None, repr=False)

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start.
        Re-invokes `__init__` on this same object, passing through only the
        fields that must survive the reset -- the shared `store`/`tasks`
        references (their own `reset_for_new_mission()` must already have
        run before this call, via `_reset_mission_state`'s explicit
        ordering, the same reasoning as `body.ConsolePerceptionRunner.
        reset_for_new_mission`), the injected collaborators
        (`brain_client`, `output`, `aircraft_client`, `transcript_log`,
        `speech_client`, `speech_log_sink`, `speech_worker`,
        `audio_adapter_reporter`, `rule_runner`), and `silenced` --
        whether a pilot's deliberate mute should survive a mission restart
        is an open product question; until decided, this preserves it (the
        conservative default: don't change behaviour the pilot explicitly
        asked for). **`config_error_pending` is also preserved** ("a
        mission restart does not clear it") -- it describes this process's
        own startup state, not per-mission state.
        **`command_reset_slow_pending` is preserved for the same reason** --
        it names this process's own reset-confirmation state, not this
        mission's. `commands_ready` is deliberately **not** in this list: it
        resets to its declared default (`True`) and is refreshed by
        `body.py`'s poll loop the very next poll, same "resets to default,
        refreshed by the very next thing that runs" shape
        `enrichment`/`sight_ready` have below. Everything else
        (`scheduler`, `_pending_confirmation`, `_confirmation_expired_sim`,
        `_brain_turns`, `commands_handled`, `last_command_target_contact_
        id`, `attack_run_transition`, `observ_transition`,
        `weapon_safety_transition`, `where_is_it_slots`, `_referent_memory`,
        `_pending_mentions`, `last_message`, `on_ground`, `sight_ready`,
        `enrichment`, `refused`, `_positional_reply_overflow_warned`,
        `altimeter_qnh_failed_pending`, `pending_rule_dispatch`,
        `attack_run_weapon`) resets to its declared default -- see
        `refused`'s own field docstring for why resetting it here is correct
        even though a mission (re)start is exactly the event that might
        need to set it right back. `on_ground` resetting to `True` is
        harmless either way: `body._check_for_new_mission` re-evaluates it
        from live telemetry the very next poll, same as `enrichment`.

        **`speech_worker` survives** like `speech_client`/`brain_client` --
        the worker thread itself persists across a mission restart -- but
        its *queued content* must not: `self.speech_worker.interrupt()`
        (called below, before `__init__` re-runs, since it needs no state
        this call is about to reset) clears the queue first, so a stale
        pre-restart line (e.g. "contact lost" from the mission that just
        ended) is never spoken into the new one.
        **`audio_adapter_reporter` survives** too -- without it, a mission
        restart would silently drop back to the full-traceback push-failure
        path (the field's own default is `None`). Check this list
        field-by-field against the class's own fields when adding one.

        Speech and trigger runners survive. Both are wired once by
        `body.py` against the runtime whose rule set reloads each mission.
        `enabled_rule_ids` **and `rule_categories`** deliberately reset to
        their declared defaults (empty) and are **not** passed through --
        unlike `rule_runner`, they name *which* rules are currently enabled
        and what category each belongs to, and the rule files are reloaded
        at every mission (re)start; `body.py`'s mission-restart handler
        re-populates both synchronously, in the same `set_enabled_rule_ids`
        call, right after this reset -- the same "resets to default,
        refreshed by the very next thing that runs" shape
        `enrichment`/`sight_ready` have, not a window where a stale set
        could dispatch a rule that no longer exists."""
        if self.speech_worker is not None:
            self.speech_worker.interrupt()
        self.__init__(  # type: ignore[misc]
            store=self.store,
            tasks=self.tasks,
            brain_client=self.brain_client,
            output=self.output,
            aircraft_client=self.aircraft_client,
            transcript_log=self.transcript_log,
            speech_client=self.speech_client,
            speech_log_sink=self.speech_log_sink,
            speech_worker=self.speech_worker,
            audio_events=self.audio_events,
            playback_log_sink=self.playback_log_sink,
            audio_adapter_reporter=self.audio_adapter_reporter,
            silenced=self.silenced,
            config_error_pending=self.config_error_pending,
            command_reset_slow_pending=self.command_reset_slow_pending,
            rule_runner=self.rule_runner,
            trigger_rule_runner=self.trigger_rule_runner,
            # Radio callbacks are process wiring. Their owners expire
            # mission state against the new roster.
            radio_rule_runner=self.radio_rule_runner,
            wingman_trigger_runner=self.wingman_trigger_runner,
            wingman_share_contact=self.wingman_share_contact,
            wingman_playback_ended=self.wingman_playback_ended,
            _ever_enabled_rule_ids=self._ever_enabled_rule_ids,
        )

    def _refusal_response(
        self, now_sim: float, correlation_id: str | None = None
    ) -> list[str] | None:
        """Loud-refusal mode. `None` while `self.refused` is `False` -- the
        overwhelmingly common case -- so every caller's own dispatch logic
        runs unchanged; a non-`None` result is the fixed
        `WORLD_MODEL_NOT_LOADED_REFUSAL` line, already printed/pushed via
        `_print`, for the caller to return immediately without doing
        anything else.

        **Checked at the top of all three of this class's production
        entry points** (`handle_command`, `handle_line`,
        `handle_transcript`) rather than at one shared call site, because
        there is no single generic dispatcher all three funnel through: a
        committed voice "act" disposition reaches `handle_command`
        directly; typed crew-text and voice's "fallthrough" disposition
        reach `handle_line` directly (the latter via
        `_act_on_voice_decision`, not through `handle_command` first);
        voice itself enters through `handle_transcript`, which may act,
        confirm, say-again, or fall through without ever calling the other
        two. The same check, the same fixed string, at each, is the actual
        single source of truth here -- not a single call site."""
        if not self.refused:
            return None
        lines = [WORLD_MODEL_NOT_LOADED_REFUSAL]
        self._print(lines, now_sim, correlation_id=correlation_id)
        return lines

    def handle_line(
        self,
        line: str,
        now_sim: float,
        addressed: bool | None = None,
        *,
        pick: PickRequest | None = None,
    ) -> list[str]:
        """`addressed` is `None` for a typed console line -- this method's
        own entry point for that surface -- and computed here from
        `belief.utterance.opens_with_vocative`, the typed-console twin of
        audio-adapter's `opens_with_wake_word`. Voice's "fallthrough"
        disposition (`_act_on_voice_decision`) instead passes the wire's
        own `addressed` flag explicitly, since body-layer cannot re-derive
        audio-adapter's fuzzy wake-word match from text alone."""
        stripped = line.strip()
        if not stripped:
            return []
        refusal = self._refusal_response(now_sim)
        if refusal is not None:
            return refusal
        if stripped.startswith("!inject-urgent"):
            lines, bypass_gate = self._handle_inject_urgent(stripped, now_sim)
            self._print(lines, now_sim, bypass_gate=bypass_gate)
            return lines
        if stripped.startswith("!voice"):
            return self._handle_voice_test_command(stripped, now_sim)
        # Typed "radio check" / greeting routes straight to
        # `handle_command` -- the single dispatcher -- same as voice's
        # "act" disposition does, rather than through `_handle_utterance`'s
        # contact-reference grammar, which has no row shaped for a
        # reference-less command (see `_match_radio_check_or_greeting`'s
        # own docstring).
        radio_check_or_greeting = _match_radio_check_or_greeting(stripped)
        if radio_check_or_greeting is not None:
            token, slots = radio_check_or_greeting
            return self.handle_command(token, now_sim, slots=slots)
        # Reset before dispatch, same reason/convention as
        # `handle_command`'s own reset block: `_act` (via
        # `_handle_utterance`) sets this when it has a subject, and a stale
        # value from an earlier typed line must not leak into this one.
        self._pending_mentions = None
        if addressed is None:
            addressed = opens_with_vocative(stripped)
        lines = self._handle_utterance(stripped, now_sim, addressed, pick=pick)
        self._print(lines, now_sim, bypass_gate=False, mentions=self._pending_mentions)
        return lines

    def drain_events(
        self, now_sim: float, *, look_pending_ids: frozenset[str] | None = None
    ) -> list[str]:
        """Speak at most one currently-unacknowledged event, chosen and
        rendered fresh from current belief by `self.scheduler.tick`
        (`belief.callouts.CalloutScheduler`, see that module's docstring
        and `_print`'s docstring). Called once per poll from `body.py`'s
        poll loop, after `ContactStore.tick()`.

        Passes the current attack-run target's contact id, if any, so the
        scheduler can suppress `_WATCHED_ONLY_KINDS` events about that one
        contact -- the struck range countdown chief among them -- for the
        run's duration, without this method needing to know why.

        **No proactive speech while `self.refused`.** The call graph only
        reaches refusal mode immediately after a full reset (`ContactStore`
        empty, nothing to drain), which makes this guard incidental rather
        than load-bearing today -- kept so it does not depend on that
        ordering. `self.scheduler.tick` still runs (so any event does get
        consumed out of the store rather than piling up to be spoken stale
        once refusal clears), its result is just never reached by `_print`
        or returned to the caller -- drain and discard, not leave queued.

        `look_pending_ids` is passed straight to `tick` (`[[BL-B186]]`'s
        deliberate look): the covered contacts the optics are not done
        with, `None` when there are no optics."""
        target_task = self._active_attack_target_task()
        attack_run_target_contact_id = (
            target_task.contact_id if target_task is not None else None
        )
        spoken = self.scheduler.tick(
            self.store,
            now_sim,
            self.enrichment,
            attack_run_target_contact_id=attack_run_target_contact_id,
            look_pending_ids=look_pending_ids,
        )
        if self.refused:
            return []
        # A scheduler-drained line never carries `bypass_gate=True` (only an
        # injected `UrgentCall`, routed through `handle_line`'s
        # `!inject-urgent` branch, does) -- see `_print`'s docstring.
        # `scheduler.last_spoken_mention` is this same `tick()` call's own
        # subject, `None` when `spoken` is `[]`.
        mentions = (
            [self.scheduler.last_spoken_mention]
            if self.scheduler.last_spoken_mention is not None
            else None
        )
        self._print(spoken, now_sim, bypass_gate=False, mentions=mentions)
        return spoken

    def drain_guidance_unit_ready(
        self,
        now_sim: float,
        *,
        ready_observed: bool | None,
        previously_observed: bool | None,
    ) -> bool | None:
        """Speaks "Guidance unit ready." exactly on an observed off->on
        edge of the real 960 (guidance-unit READY) lamp (user's rule: "One
        callout: 'Guidance unit ready'. No per-switch narration.", spoken
        only on change).

        An edge is `previously_observed is False and ready_observed is
        True`. A first-ever sample that already reads lit --
        `previously_observed is None`, as on a warm air start -- is
        deliberately *not* an edge: there is no prior `False` reading to
        rise from, so Petrovich stays silent rather than narrating a
        state he never saw change. A power cycle (lit, then observed
        unlit, then lit again) speaks a second time, since the unlit
        poll in between resets `previously_observed` to `False`.

        `GuidanceUnitState` lives on `logger.ConsolePerceptionRunner`, not
        here -- the same division `attack_run_transition`'s own docstring
        states for `AttackRunState`, applied the other direction: the
        caller passes this method the two observed values it needs rather
        than this class holding or reaching into that state itself.
        Returns `ready_observed` unchanged, for the caller to store back
        onto `GuidanceUnitState.guidance_unit_ready_prev_observed` as the
        next poll's `previously_observed` -- called every poll,
        unconditionally, so the unlit state is tracked too and not only
        the lit one."""
        if previously_observed is False and ready_observed is True:
            self._print(["Guidance unit ready."], now_sim)
        return ready_observed

    def drain_sight_lock_tracking(
        self, now_sim: float, *, previously_seen: bool, seen: bool
    ) -> None:
        """Speaks "Tracking." exactly on the `False -> True` edge of the
        ATGM run's locked contact being resolved through the 9K113 sight
        itself (user: *"Say 'tracking' when on target."*) -- the same
        edge-only shape `drain_guidance_unit_ready` uses for the 960 lamp,
        read here from `body._sight_lock_seen` instead of a readback arg.

        Both `previously_seen`/`seen` are the caller's own values (`body.
        py`'s poll loop diffs `_sight_lock_seen` across `run_once`, the
        same "caller holds the state, this method only edge-detects" split
        `drain_guidance_unit_ready`'s own docstring states) -- this class
        holds neither the sight head nor the ATGM run state itself.

        **Never every poll the contact stays seen** -- only the rising
        edge -- and **spoken again after a later loss and re-acquisition**,
        since `seen` goes back to `False` the poll the sight loses it
        (past its own hold window) and the next rising edge fires this
        again, same as a power-cycled lamp speaks `"Guidance unit ready."`
        a second time."""
        if not previously_seen and seen:
            self._print([render_tracking().text], now_sim)

    def drain_config_error(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `CONFIG_ERROR_LINE` exactly once per process, the first
        poll `self.config_error_pending and intercom_open and not self.
        silenced`. Called every poll, unconditionally, same shape as
        `drain_guidance_unit_ready` above -- the flag only ever gets set
        once, at startup, so there is no "re-arm" case to track across
        polls the way the lamp edge needs.

        `intercom_open` is the caller's own `GET /spu8/state` `gate_open is
        True` reading -- `None` (no SPU-8 sample yet, or an `Export.lua`
        predating that feed) must never open the gate, the console banner
        at startup is this line's fallback channel. Silenced defers, not
        drops -- the flag stays set and this method tries again next poll,
        same posture `silenced`'s own field docstring describes for every
        other spoken line."""
        if not self.config_error_pending:
            return
        if not intercom_open:
            return
        if self.silenced:
            return
        self._print([CONFIG_ERROR_LINE], now_sim)
        self.config_error_pending = False

    def drain_command_reset_slow(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `COMMAND_RESET_STALE_LINE` exactly once per process, the
        first poll `self.command_reset_slow_pending and intercom_open and
        not self.silenced` -- same shape as `drain_config_error` above,
        including "silenced defers, never drops." `body._resolve_command_
        reset` clears the flag again, unspoken, if the reset confirms
        before this ever runs -- so a confirmation landing between the
        warning being queued and the SPU-8 gate opening is never spoken
        as an error that has since resolved itself."""
        if not self.command_reset_slow_pending:
            return
        if not intercom_open:
            return
        if self.silenced:
            return
        self._print([COMMAND_RESET_STALE_LINE], now_sim)
        self.command_reset_slow_pending = False

    def drain_action_file_error(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `ACTION_FILE_ERROR_LINE` the first poll `self.
        action_file_error_pending and intercom_open and not self.
        silenced` -- same shape as `drain_config_error` (called every
        poll, unconditionally), except `action_file_error_pending` can be
        set `True` again by a later reload (that field's own docstring),
        so unlike `drain_config_error` this can legitimately speak more
        than once per process -- just never twice for the same load."""
        if not self.action_file_error_pending:
            return
        if not intercom_open:
            return
        if self.silenced:
            return
        self._print([ACTION_FILE_ERROR_LINE], now_sim)
        self.action_file_error_pending = False

    def drain_altimeter_qnh_failed(
        self,
        now_sim: float,
        *,
        intercom_open: bool,
        phase: AltimeterQnhSyncPhase | None,
    ) -> None:
        """Mirrors `drain_config_error`'s shape exactly: speaks one of two
        fixed lines the first poll `self.altimeter_qnh_failed_pending and
        intercom_open and not self.silenced`, held (not dropped) while
        either gate is closed.

        `phase` is the sync run's own phase at drain time (the caller
        reads `runner.altimeter_qnh_sync.phase`, this class holds no
        reference to the run itself) -- `ALTIMETER_QNH_NO_RESPONSE_LINE`
        for `"failed_no_response"`, `ALTIMETER_QNH_TIMEOUT_LINE` for
        `"failed_timeout"`. `None` only if the flag is somehow pending
        with no run left to explain it (cannot happen on the one call
        site, since a mission reset clears both together), treated as
        "nothing to say yet" rather than guessing a line."""
        if not self.altimeter_qnh_failed_pending:
            return
        if phase is None:
            return
        if not intercom_open:
            return
        if self.silenced:
            return
        line = (
            ALTIMETER_QNH_NO_RESPONSE_LINE
            if phase == "failed_no_response"
            else ALTIMETER_QNH_TIMEOUT_LINE
        )
        self._print([line], now_sim)
        self.altimeter_qnh_failed_pending = False

    def _drain_briefing_line(
        self, now_sim: float, *, intercom_open: bool, pending: bool, line: str
    ) -> bool:
        """Shared gating for the three briefing lines -- held while `not
        pending`, the intercom is closed, `self.silenced`, `self.refused`
        (the loud-refusal mode, a fourth gate these three lines carry that
        `drain_config_error` does not), or the channel is modeled busy
        (`self.scheduler.busy_until_sim`, "when nothing else is being
        said"). Returns whether the line was actually spoken, so each
        public `drain_briefing_*` method only has to clear its own flag on
        `True`."""
        if not pending:
            return False
        if not intercom_open:
            return False
        if self.silenced:
            return False
        if self.refused:
            return False
        if now_sim < self.scheduler.busy_until_sim:
            return False
        self._print([line], now_sim)
        return True

    def drain_briefing_ready(self, now_sim: float, *, intercom_open: bool) -> bool:
        """Speaks `BRIEFING_READY_LINE` the first poll `self.briefing_
        ready_pending` and every gate in `_drain_briefing_line` passes.
        Returns whether it was spoken this call (BL-B182: the caller shows
        the briefing link as DCS text at that moment)."""
        if self._drain_briefing_line(
            now_sim,
            intercom_open=intercom_open,
            pending=self.briefing_ready_pending,
            line=BRIEFING_READY_LINE,
        ):
            self.briefing_ready_pending = False
            return True
        return False

    def drain_briefing_unable(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `UNABLE_BRIEFING_LINE` the first poll `self.briefing_
        unable_pending` and every gate in `_drain_briefing_line`
        passes."""
        if self._drain_briefing_line(
            now_sim,
            intercom_open=intercom_open,
            pending=self.briefing_unable_pending,
            line=UNABLE_BRIEFING_LINE,
        ):
            self.briefing_unable_pending = False

    def drain_waypoints_received(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `WAYPOINTS_RECEIVED_LINE` the first poll `self.
        waypoints_received_pending` and every gate in
        `_drain_briefing_line` passes (intercom open, not silenced, not
        refused, channel clear)."""
        if self._drain_briefing_line(
            now_sim,
            intercom_open=intercom_open,
            pending=self.waypoints_received_pending,
            line=WAYPOINTS_RECEIVED_LINE,
        ):
            self.waypoints_received_pending = False

    def drain_effector_speech(self, now_sim: float, spoken: tuple[str, ...]) -> None:
        """Speaks every effector-sequence row's own `petrovich-says` line
        that completed this poll -- `belief.effector_engine.
        EffectorRunState.spoken`, already in execution order (row order
        within a trigger, fire order across triggers; see that module's
        docstring), fed through this class's normal speech path. Called
        once per poll from `body.py`, right after `advance_effectors` --
        unconditionally, same "every poll" shape as `drain_config_error`;
        `_print` on an empty tuple is already a no-op, so no guard is
        needed here."""
        self._print(list(spoken), now_sim)

    def _speak_or_defer(
        self,
        now_sim: float,
        correlation_id: str | None,
        render: Callable[[float], list[str]],
        mentions: list[Mention] | None = None,
    ) -> list[str]:
        """Speak `render(now_sim)` now if the channel is modeled clear;
        otherwise defer it to `drain_pending_positional_replies`, to be
        re-rendered at *that* later tick's own `now_sim` -- the one piece
        shared by every positional readback (`select_target`,
        `mark_target`, `step`, `follow`,
        `watch_nearest`/`watch_nearest_air_defence`, the `report` family),
        so each only has to say *how* to re-render itself, never *whether*
        to.

        Returns `render`'s own lines when spoken now (the caller's
        `_print` call, via `handle_command`'s tail, is what actually speaks
        them -- this method only decides timing), or `[]` when deferred --
        indistinguishable, from `handle_command`'s own perspective, from any
        other command whose readback happens to be empty."""
        if now_sim >= self.scheduler.busy_until_sim:
            # Carried for `handle_command`'s/`handle_line`'s own tail
            # `_print` call to pick up, exactly as `render`'s own
            # closed-over `contact_id` is already known at this same
            # dispatch-time point; see `_pending_mentions`' field
            # docstring.
            self._pending_mentions = mentions
            return render(now_sim)
        self._queue_positional_reply(
            _PendingPositionalReply(
                correlation_id=correlation_id,
                queued_since_sim=now_sim,
                render=render,
                mentions=mentions,
                # R6 -- `None` for every phrasebook dispatch (the common
                # case); set only while `_handle_brain_command` is mid
                # `handle_command` call.
                brain_turn_id=self._pending_brain_turn_id,
            )
        )
        return []

    def _queue_positional_reply(self, entry: _PendingPositionalReply) -> None:
        if len(self._pending_positional_replies) >= _MAX_PENDING_POSITIONAL_REPLIES:
            self._pending_positional_replies.pop(0)
            if not self._positional_reply_overflow_warned:
                logger.warning(
                    "_pending_positional_replies at cap (%d); dropping oldest "
                    "deferred readback(s) -- the command itself already acted, "
                    "only its spoken readback is lost (BL-B87)",
                    _MAX_PENDING_POSITIONAL_REPLIES,
                )
                self._positional_reply_overflow_warned = True
        self._pending_positional_replies.append(entry)

    def drain_pending_positional_replies(self, now_sim: float) -> list[str]:
        """Speaks every deferred positional readback whose queueing
        command's channel-busy delay has now cleared -- current
        information, not old (user: *"current information, not old. Though
        the real problem here is the many second delay"*). Called once per
        poll from `body.py`, alongside `drain_events`/`drain_brain`.

        Entries are checked in queued order, and a spoken entry's own
        `_print` call can itself re-claim the channel (`note_reply`) --
        checked fresh on every iteration, not cached from the top of this
        method, so a later entry in the same poll correctly finds the
        channel busy again and keeps waiting rather than being spoken out
        of turn. No attempt is made to force every pending entry out in one
        poll regardless of occupancy; that would defeat the mechanism this
        method exists to serve.

        **Same posture as `drain_events`/`drain_brain`: no proactive speech
        while `self.refused`** -- every currently pending entry is dropped
        rather than held, since a readback about a world model that was
        just unloaded would be speech about nothing this console can still
        vouch for; a mission (re)start would have reset this list anyway."""
        if self.refused:
            self._pending_positional_replies = []
            return []
        still_pending: list[_PendingPositionalReply] = []
        spoken: list[str] = []
        for entry in self._pending_positional_replies:
            if now_sim < self.scheduler.busy_until_sim:
                still_pending.append(entry)
                continue
            lines = entry.render(now_sim)
            if entry.self_spoken:
                spoken.extend(lines)
                continue
            self._print(
                lines,
                now_sim,
                correlation_id=entry.correlation_id,
                mentions=entry.mentions,
            )
            spoken.extend(lines)
        self._pending_positional_replies = still_pending
        return spoken

    def drain_brain(self, now_sim: float) -> list[str]:
        """Drains `self.brain_client.poll_replies()`, revalidates each
        reply against *current* belief and speaks the result; first expires
        any brain turn that has outlived its budget
        (`_expire_overdue_brain_turns`), then speaks the deterministic
        "stand by" for any turn still outstanding past `STAND_BY_AFTER_S`.
        Called once per poll from `body.py`'s poll loop, alongside
        `drain_events`/`_poll_transcripts` -- the established pattern for
        pulling asynchronous input into this loop without ever blocking it
        (`belief.brain_client.BrainLayerClient.handle`'s own docstring is
        where the never-blocks guarantee actually lives; this method is a
        plain synchronous poll, like the other two).

        **No proactive speech while `self.refused`.**
        `self.brain_client.poll_replies()` is still drained -- a reply left
        queued in the brain client here would otherwise surface later, once
        refusal clears, as speech about a world model it was never computed
        against -- but each reply only pops its turn from `_brain_turns`,
        **not** run through `_handle_brain_reply`. That method calls
        `self._print` unconditionally and, via `_handle_brain_pick`/
        `_handle_brain_confirm`, can call `self._act` -- both real side
        effects discarding a return value does not undo, so it cannot be
        reused here without defeating the guard it is meant to enforce.
        `_expire_overdue_brain_turns`/`_speak_stand_by_if_due` are skipped
        entirely for the same reason (nothing is "overdue" or worth
        announcing while refused). Drain and discard, matching
        `drain_events`'s identical choice."""
        if self.refused:
            self._drop_pick(now_sim, "refused")
            try:
                replies = self.brain_client.poll_replies()
            except Exception:
                logger.warning("brain reply poll failed (continuing)", exc_info=True)
                return []
            for reply in replies:
                self._brain_turns.pop(reply.utterance_id, None)
            return []
        self._expire_overdue_brain_turns(now_sim)
        self._speak_stand_by_if_due(now_sim)
        try:
            replies = self.brain_client.poll_replies()
        except Exception:
            # division: a poll failure here degrades to log-and-continue,
            # the same per-call isolation `_poll_transcripts` (body.py)
            # already gives its own client, applied here to the one
            # client owned by this class instead of by the poll-loop
            # function.
            logger.warning("brain reply poll failed (continuing)", exc_info=True)
            return []
        lines: list[str] = []
        tool_executed_this_poll = False
        for reply in replies:
            if reply.kind == "template":
                lines.extend(self._handle_pick_reply(reply, now_sim))
                continue
            if reply.kind == "tool_call":
                # At most one tool execution per poll -- a second
                # `tool_call` reply landing in the same poll's batch (only
                # possible if more than one accumulated in the client's
                # reply buffer between polls) is simply not acted on this
                # poll; it is still sitting in `self.brain_client`'s own
                # buffer only if a fresh `poll_replies()` call would return
                # it again, which it would not (already drained above) --
                # so in practice this guards the same-poll-batch case only,
                # and a dropped extra tool_call here means that round's own
                # continuation is simply never posted, which the turn's
                # budget expiry already covers if it recurs.
                if tool_executed_this_poll:
                    continue
                tool_executed_this_poll = True
            lines.extend(self._handle_brain_reply(reply, now_sim))
        lines.extend(self._expire_pick(now_sim))
        return lines

    # -- The brain's template pick ------------------------------------------

    def _start_pick(self, request: PickRequest, now_sim: float) -> list[str]:
        """Post the offered lines and hold them. Nothing is spoken while the
        brain decides; with no brain, "say again". Returns the lines to
        speak -- the caller prints them."""
        if not self.brain_client.available():
            self._log_pick(request, now_sim, "no_brain")
            return [render_say_again().text]
        utterance_id = self._new_utterance_id()
        # Set before posting: a fast reply must find it (same reason as
        # `_start_brain_turn`).
        self._pending_pick = PendingPick(
            request=request, utterance_id=utterance_id, started_sim=now_sim
        )
        self.brain_client.handle(
            EscalationPayload(
                utterance_id=utterance_id,
                transcript=request.transcript,
                transcript_confidence=request.confidence,
                t_sim=now_sim,
                partial_parse=PartialParse(
                    matched_intent=None, confidence=0.0, disposition="escalated"
                ),
                situational_header={},
                mode="template_pick",
                candidates=offered_on_wire(request.candidates),
            )
        )
        return []

    def _drop_pick(self, now_sim: float, outcome: str) -> None:
        """End a pick silently (a newer transcript, a refusal)."""
        pending = self._pending_pick
        if pending is None:
            return
        self._pending_pick = None
        self._log_pick(pending.request, now_sim, outcome, pending=pending)

    def _expire_pick(self, now_sim: float) -> list[str]:
        """Past `TEMPLATE_PICK_TIMEOUT_S`: "say again", once."""
        pending = self._pending_pick
        if pending is None or now_sim < pending.deadline_sim:
            return []
        self._pending_pick = None
        self._log_pick(pending.request, now_sim, "timeout", pending=pending)
        lines = [render_say_again().text]
        self._print(lines, now_sim, correlation_id=pending.request.correlation_id)
        return lines

    def _handle_pick_reply(self, reply: BrainReply, now_sim: float) -> list[str]:
        """Act on the chosen line's own token and heard values, ask for an
        unheard value, or say again. A reply for any pick but the current
        one is dropped."""
        pending = self._pending_pick
        if pending is None or reply.utterance_id != pending.utterance_id:
            return []
        self._pending_pick = None
        request = pending.request
        outcome, candidate = resolve_pick(pending, reply.choice)
        self._log_pick(request, now_sim, outcome, pending=pending, chosen=candidate)
        if outcome == "act" and candidate is not None:
            return self.handle_command(
                candidate.token,
                now_sim,
                slots=cast(dict[str, int | str], dict(candidate.slots)),
                correlation_id=request.correlation_id,
                ptt_release_wall=request.ptt_release_wall,
            )
        if outcome == "ask" and candidate is not None and candidate.partial is not None:
            lines = self._open_repair(
                candidate.partial,
                request.transcript,
                request.confidence,
                now_sim,
                request.correlation_id,
            )
            if lines is not None:
                return lines
        lines = [render_say_again().text]
        self._print(lines, now_sim, correlation_id=request.correlation_id)
        return lines

    def _log_pick(
        self,
        request: PickRequest,
        now_sim: float,
        outcome: str,
        *,
        pending: PendingPick | None = None,
        chosen: PickCandidate | None = None,
    ) -> None:
        """One speech-log row per pick end: what was offered, what was
        chosen, how long it took -- the data for tuning the filter and the
        wait from flight."""
        self._log_transcript(
            transcript=request.transcript,
            confidence=request.confidence,
            now_sim=now_sim,
            disposition=f"pick_{outcome}",
            correlation_id=request.correlation_id,
            offered=[c.line for c in request.candidates],
            chosen=chosen.line if chosen is not None else None,
            acted_token=chosen.token
            if chosen is not None and outcome == "act"
            else None,
            match_step="brain" if outcome == "act" else None,
            wait_s=round(now_sim - pending.started_sim, 2)
            if pending is not None
            else None,
        )

    def _expire_overdue_brain_turns(self, now_sim: float) -> None:
        """The turn budget: an addressed utterance that has waited
        `BRAIN_REPLY_MAX_AGE_S` with no reply is popped and answered
        `unable NO_ANSWER` once, never silently discarded. A reply that
        arrives for a turn already popped here is simply untracked --
        `_handle_brain_reply`'s own `turn is None` branch discards it, the
        same as any other reply raced by a newer escalation."""
        overdue = [
            utterance_id
            for utterance_id, turn in self._brain_turns.items()
            if now_sim - turn.started_sim >= BRAIN_REPLY_MAX_AGE_S
        ]
        for utterance_id in overdue:
            self._brain_turns.pop(utterance_id, None)
            self._drop_positional_replies_for_turns((utterance_id,))
            self._print([render_unable("NO_ANSWER").text], now_sim)

    def _pop_all_brain_turns(self) -> tuple[str, ...]:
        """Supersede every currently outstanding brain turn at once -- a
        new addressed utterance (`_start_brain_turn`) pops every older turn
        silently. Returns the popped ids so the caller can drop any
        `_pending_positional_replies` entry tagged with one of them."""
        popped = tuple(self._brain_turns)
        self._brain_turns.clear()
        return popped

    def _drop_positional_replies_for_turns(self, turn_ids: Collection[str]) -> None:
        """Drop every deferred positional readback tagged
        (`_PendingPositionalReply.brain_turn_id`) with one of `turn_ids`
        -- a readback for a brain turn that has just been superseded or
        expired must never surface later as if it still answered the
        pilot's current question. `_handle_brain_command` tags the
        readbacks its dispatch defers."""
        if not turn_ids:
            return
        self._pending_positional_replies = [
            entry
            for entry in self._pending_positional_replies
            if entry.brain_turn_id not in turn_ids
        ]
        self._say_parts_in_flight = {
            cid: part
            for cid, part in self._say_parts_in_flight.items()
            if part[0].utterance_id not in turn_ids
        }

    def drain_speech_results(self, now_sim: float) -> None:
        """Pops every result `self.speech_worker` has deposited since the
        last drain and calls `self.speech_log_sink` for each, **on this
        (the poll) thread**. Called once per poll from `body.py`, same
        per-poll hook point as `drain_events`/`drain_brain`.

        This is the one place that closes the cross-thread read hazard
        named in `_print`'s own docstring: `body._speech_log_sink`'s
        closure reads `runner.last_t_sim`/`runner.scan_plan`/`runner.
        last_ownship_state` live, by that function's own design, and is
        only safe to call from the thread that mutates those fields --
        the poll thread this method runs on. A result the worker thread
        deposited is never handed to `speech_log_sink` from the worker
        thread itself.

        `now_sim` is accepted for the same per-poll-method signature
        every other `drain_*` method has, but is not needed here: each
        result already carries its own real `push_sent_wall`/
        `push_acked_wall`/`push_duration_s`, measured by the worker at the
        moment the push actually happened, not derived from this call's
        own timing. Speech logging is a true no-op when `speech_worker` is
        unset (the fallback path's lines are logged synchronously by
        `_print` itself, and never reach a worker's results list at all).

        **Also where playback ends reach the scheduler** (`AC-B6`): lines
        the worker discarded undelivered, then relayed playback events,
        each mapped onto sim time by how long ago it arrived, then timeouts
        (`PlaybackTracker.advance`). `now_sim` is used for this."""
        self._drain_playback(now_sim)
        if self.speech_worker is None:
            return
        for result in self.speech_worker.drain_results():
            if self.speech_log_sink is None:
                continue
            try:
                self.speech_log_sink(
                    result.line,
                    result.bypass_gate,
                    result.attack_run_fields,
                    result.correlation_id,
                    result.push_sent_wall,
                    result.push_acked_wall,
                    result.push_duration_s,
                )
            except Exception:
                # Same deliberately-broad posture as `_print`'s own sink
                # call: a debug log must never be the reason Petrovich
                # stops talking.
                logger.warning(
                    "speech log sink failed for a deferred speech result (continuing)",
                    exc_info=True,
                )

    def _drain_playback(self, now_sim: float) -> None:
        tracker = self.scheduler.playback
        #: `say` answers cut this drain -> the earliest part not heard.
        cut: dict[_SayAnswer, int] = {}
        if self.speech_worker is not None:
            for correlation_id in self.speech_worker.drain_dropped():
                tracker.ended(correlation_id, "dropped", now_sim, remote=False)
                self._note_say_part_end(correlation_id, "dropped", cut)
        if self.audio_events is not None:
            now_mono = time.monotonic()
            for event in self.audio_events.drain():
                if self.wingman_playback_ended is not None:
                    self.wingman_playback_ended(
                        event.correlation_id,
                        event.received_mono,
                        event.outcome == "finished",
                    )
                at_sim = now_sim - max(0.0, now_mono - event.received_mono)
                outcome = cast(
                    Literal["finished", "interrupted", "dropped"], event.outcome
                )
                tracker.ended(event.correlation_id, outcome, at_sim, remote=True)
                self._note_say_part_end(event.correlation_id, outcome, cut)
                if self.playback_log_sink is not None:
                    try:
                        self.playback_log_sink(
                            at_sim, event.correlation_id, event.outcome, event.reason
                        )
                    except Exception:
                        logger.warning(
                            "playback log sink failed (continuing)", exc_info=True
                        )
        for correlation_id in tracker.advance(now_sim):
            self._say_parts_in_flight.pop(correlation_id, None)
            logger.info(
                "no playback end reported for line %s; freed by timeout",
                correlation_id,
            )
        for answer, start in cut.items():
            self._resume_say(answer, start, now_sim)

    def _note_say_part_end(
        self, correlation_id: str, outcome: str, cut: dict[_SayAnswer, int]
    ) -> None:
        part = self._say_parts_in_flight.pop(correlation_id, None)
        if part is None or outcome == "finished":
            return
        answer, index = part
        cut[answer] = min(index, cut.get(answer, index))

    def _resume_say(self, answer: _SayAnswer, start: int, now_sim: float) -> None:
        """Plan D12: an urgent callout cut `answer` at part `start`. The
        rest waits for a free channel like any deferred positional reply,
        re-rendered then; a newer addressed question drops it
        (`_start_brain_turn`)."""
        self._say_parts_in_flight = {
            cid: part
            for cid, part in self._say_parts_in_flight.items()
            if part[0] is not answer
        }
        self._queue_say(answer, start, now_sim)

    def _queue_say(self, answer: _SayAnswer, start: int, now_sim: float) -> None:
        self._queue_positional_reply(
            _PendingPositionalReply(
                correlation_id=None,
                queued_since_sim=now_sim,
                render=functools.partial(self._speak_say, answer, start),
                brain_turn_id=answer.utterance_id,
                self_spoken=True,
            )
        )

    def _speak_stand_by_if_due(self, now_sim: float) -> None:
        """Speak "stand by" **once** for any brain turn that has been
        outstanding for at least `STAND_BY_AFTER_S` and has not already
        had it spoken (`BrainTurn.stand_by_spoken`). No model involvement
        -- body already knows how long it has been waiting."""
        for turn in self._brain_turns.values():
            if turn.stand_by_spoken:
                continue
            if now_sim - turn.started_sim >= STAND_BY_AFTER_S:
                turn.stand_by_spoken = True
                self._print([render_stand_by().text], now_sim)

    def _handle_brain_reply(self, reply: BrainReply, now_sim: float) -> list[str]:
        """The brain-reply revalidation table, in full -- with the
        validator (`belief.brain_reply.validate_brain_reply`) run first: a
        reply this class did not itself ask for a valid answer to (a `PICK`
        of an unoffered id, an ungrounded `BECAUSE` quote, an unknown
        `CONFIRM` token, an unrecognised `UNABLE` reason) is degraded to
        `ASK`/`UNABLE NO_MATCH` *before* the table applies -- revalidation
        checks a reply against *current* belief, the validator checks that
        it was ever a legal reply at all; the two are independent checks in
        sequence, not alternatives.

        `turn` is popped **unconditionally for every kind except
        `tool_call`** -- a `tool_call` reply keeps the turn alive (it is
        put back, updated, by `_handle_brain_tool_call`); every other
        kind ends the turn whether or not the reply turns out to be
        actionable, since a reply for it has now landed."""
        if reply.kind == "tool_call":
            turn = self._brain_turns.get(reply.utterance_id)
            if turn is None:
                return []
            return self._handle_brain_tool_call(reply, turn, now_sim)

        turn = self._brain_turns.pop(reply.utterance_id, None)
        if turn is None:
            # A reply for an utterance this session is no longer
            # tracking -- superseded client-side, or a duplicate poll, or
            # already expired by `_expire_overdue_brain_turns`. Nothing
            # to revalidate against; discard silently, same honest-
            # silence posture `NullBrainClient` already documents.
            return []

        if reply.kind in ("answer", "command", "ask", "unable", "say"):
            # Every addressed turn is the tool-loop mode (`_start_brain_turn`
            # always sends `mode="addressed"`), so `ToolLoopDecider` is the
            # only thing that ever answers one, and it only ever emits these
            # kinds plus `tool_call` (handled above). `pick`/`confirm`
            # below are the older decider's own kinds, kept for that
            # decider's own (unaddressed-only, in practice unreachable)
            # callers -- not a shape a tool-loop turn can produce.
            if (
                reply.t_sim is not None
                and now_sim - reply.t_sim > BRAIN_REPLY_MAX_AGE_S
            ):
                logger.info(
                    "discarding stale brain reply for %s (age %.1fs)",
                    reply.utterance_id,
                    now_sim - reply.t_sim,
                )
                return []
            return self._handle_brain_turn_final(reply, turn, now_sim)

        parse, transcript = turn.parse, turn.transcript
        reply = validate_brain_reply(
            reply,
            parse,
            transcript,
            # Static tokens union enabled rule ids -- even though this
            # older decider path is, per the comment below, unreachable in
            # practice.
            DISPATCHED_COMMAND_TOKENS | self.enabled_rule_ids,
        )

        if reply.t_sim is not None and now_sim - reply.t_sim > BRAIN_REPLY_MAX_AGE_S:
            logger.info(
                "discarding stale brain reply for %s (age %.1fs)",
                reply.utterance_id,
                now_sim - reply.t_sim,
            )
            return []

        # Reset before dispatch, same convention as `handle_command`'s/
        # `handle_line`'s own reset: only `_handle_brain_pick` (via `_act`)
        # ever sets this.
        self._pending_mentions = None
        if reply.kind == "unable":
            lines = [render_unable(reply.reason or "").text]
        elif reply.kind == "confirm":
            lines = self._handle_brain_confirm(reply, now_sim)
        elif reply.kind == "pick":
            lines = self._handle_brain_pick(reply, parse, now_sim)
        else:  # "ask"
            lines = self._handle_brain_ask(parse, now_sim)

        self._print(lines, now_sim, mentions=self._pending_mentions)
        return lines

    def _handle_brain_tool_call(
        self, reply: BrainReply, turn: BrainTurn, now_sim: float
    ) -> list[str]:
        """Validate the call, execute it **at most once** (the caller,
        `drain_brain`, already enforces "at most one tool execution per
        poll" across the whole batch), append the step, advance `round`,
        and either post the continuation or -- past
        `BRAIN_MAX_TOOL_ROUNDS` -- degrade and end the turn. A normal
        continuation round never calls `self._print`; only the round-cap
        degrade and the tool-execution-failure guard below do, both of
        which end the turn."""
        tool_name = reply.tool or ""
        args = reply.args or {}
        validated = validate_tool_call(tool_name, args, turn)
        if isinstance(validated, str):
            turn.steps.append(
                ToolStep(
                    tool=tool_name, args=dict(args), observation=f"invalid: {validated}"
                )
            )
        else:
            if self.run_brain_tool is None:
                observation = ToolObservation(summary="tool execution unavailable")
            else:
                try:
                    observation = self.run_brain_tool(tool_name, validated, now_sim)
                except Exception:
                    # A `BrainTool.invoke` raising must not propagate
                    # through `drain_brain` into body.py's poll loop --
                    # that thread also owns perception/belief/speech, same
                    # posture as `_poll_transcripts`'s own per-call
                    # isolation in `body.py`. Degrade this turn exactly like
                    # the round-cap path below, never a new reason.
                    logger.exception(
                        "brain tool %r raised for utterance %s; ending turn",
                        tool_name,
                        reply.utterance_id,
                    )
                    self._brain_turns.pop(reply.utterance_id, None)
                    lines = [render_unable("NO_ANSWER").text]
                    self._print(lines, now_sim)
                    return lines
            turn.offered.update(observation.handles)
            if observation.complete_list:
                turn.complete_lists.append(
                    (observation.complete_list, observation.more)
                )
            if len(observation.candidate_texts) >= 2:
                turn.candidate_sets.append(tuple(observation.candidate_texts.items()))
            turn.steps.append(
                ToolStep(
                    tool=tool_name, args=validated, observation=observation.summary
                )
            )
        turn.round += 1
        if turn.round > BRAIN_MAX_TOOL_ROUNDS:
            self._brain_turns.pop(reply.utterance_id, None)
            return self._speak_turn_degrade(turn, now_sim)
        self._post_tool_continuation(reply.utterance_id, turn)
        return []

    def _speak_turn_degrade(self, turn: BrainTurn, now_sim: float) -> list[str]:
        """The round-cap degrade: "which one?" (revalidated,
        `_render_turn_ask`) over the most recent candidate set this turn
        actually offered, else `unable NO_ANSWER` -- shared by the
        round-cap path above and by `validate_turn_final`'s own degrades
        (`_handle_brain_turn_final` renders whatever that validator
        returns instead, this method is only for the case nothing from
        the brain exists to validate)."""
        if turn.candidate_sets:
            lines = self._render_turn_ask(None, turn, now_sim)
        else:
            lines = [render_unable("NO_ANSWER").text]
        self._print(lines, now_sim)
        return lines

    def _render_turn_ask(
        self, refs: tuple[str, ...] | None, turn: BrainTurn, now_sim: float
    ) -> list[str]:
        """The `ask(refs)` final: "Which one, ...?" over the candidates --
        `refs` from the reply when it names a known candidate set,
        otherwise the turn's own most recently offered set, so a model
        that names no `refs` at all still gets a real question rather
        than a bare "Which one?" when candidates exist.

        **Revalidation applies here too**: a contact-shaped handle
        (`CONTACT_...`) no longer in the store by now is dropped from
        the survivors before asking -- `belief.crew_console`'s "ids are
        rechecked against current belief at speech time" rule, whichever
        wire generation produced the reply. Zero survivors -> "lost him";
        exactly one -> reported directly (there is nothing left to ask);
        two or more -> the question."""
        candidate_set = None
        if refs:
            for entry in reversed(turn.candidate_sets):
                if {cid for cid, _ in entry} & set(refs):
                    candidate_set = entry
                    break
        if candidate_set is None and turn.candidate_sets:
            candidate_set = turn.candidate_sets[-1]
        if candidate_set is None:
            return [render_say_again().text]
        survivors = [
            (cid, text)
            for cid, text in candidate_set
            if not cid.startswith("CONTACT_")
            or _find_contact(self.store, cid) is not None
        ]
        if not survivors:
            return [render_lost_contact().text]
        if len(survivors) == 1:
            cid, text = survivors[0]
            if cid.startswith("CONTACT_"):
                speech = render_contact_answer(
                    self.store, cid, now_sim, self.enrichment
                )
                if speech is not None:
                    return [speech.text]
            return [f"{text}."]
        # Each option by position and type, as of now (explore
        # 2026-11-16 answer 2) -- not the text the model was shown.
        candidates = tuple(
            ReferenceCandidate(id=cid, why=self._option_words(cid, text, now_sim))
            for cid, text in survivors
        )
        return [render_disambiguation(candidates).text]

    def _option_words(self, cid: str, fallback: str, now_sim: float) -> str:
        if not cid.startswith("CONTACT_"):
            return fallback
        result = describe_contact(self.store, cid, now_sim, self.enrichment)
        return fallback if result is None else contact_line(result["facts"])

    def _handle_brain_turn_final(
        self, reply: BrainReply, turn: BrainTurn, now_sim: float
    ) -> list[str]:
        """The validator first (`validate_turn_final`), the same "validate
        before acting" posture `_handle_brain_reply`'s older branch has --
        then the rendering per kind. `mentions` are planted only by a
        successfully rendered `contacts`/`memory` answer, same convention
        as every other successful readback in this class.

        **`command` is special-cased ahead of the shared tail `_print`
        call below**, not folded into it: `_handle_brain_command`
        dispatches through `handle_command`, which already calls
        `self._print` itself (its own tail, exactly as any
        voice/confirm-band dispatch does) -- calling it a second time
        here would double-speak every brain command's readback."""
        reply = validate_turn_final(
            reply, turn, turn.transcript, self.brain_catalogue.commands
        )
        if reply.kind == "command":
            return self._handle_brain_command(reply, now_sim)
        if reply.kind == "say":
            answer = _SayAnswer(
                reply.utterance_id, reply.text or "", tuple(turn.complete_lists)
            )
            if now_sim >= self.scheduler.busy_until_sim:
                return self._speak_say(answer, 0, now_sim)
            self._queue_say(answer, 0, now_sim)
            return []
        mentions: list[Mention] | None = None
        if reply.kind == "unable":
            lines = [render_unable(reply.reason or "CANNOT_ANSWER").text]
        elif reply.kind == "ask":
            lines = self._render_turn_ask(reply.refs, turn, now_sim)
        else:  # "answer"
            lines, mentions = self._render_turn_answer(reply, now_sim)
        self._print(lines, now_sim, mentions=mentions)
        return lines

    def _say_lines(
        self, answer: _SayAnswer, now_sim: float
    ) -> list[tuple[str, list[Mention] | None]]:
        """A `say` as spoken lines, one per part (plan D8, D12): the model's
        words, each `[REF]` replaced by its crew words as of `now_sim`;
        "and N more" for a code-ordered list it names closes the last (D9)."""
        lines: list[tuple[str, list[Mention] | None]] = []
        for part in split_say(answer.text):
            mentions: list[Mention] = []

            def words(match: re.Match[str], mentions: list[Mention] = mentions) -> str:
                ref = match.group(1)
                rendered = self._say_ref_words(ref, now_sim)
                if rendered is None:
                    if ref.startswith("CONTACT_"):
                        return "a contact now lost"
                    return "not known now"
                if self.store.contact(ref) is not None:
                    mentions.append(Mention(kind="contact", id=ref, t_sim=now_sim))
                return rendered

            spoken = " ".join(SAY_REF_RE.sub(words, part).split()).strip(" ,;:")
            if not spoken:
                continue
            spoken = spoken[0].upper() + spoken[1:]
            if spoken[-1] not in ".?!":
                spoken += "."
            lines.append((spoken, mentions or None))
        more = say_more(answer.text, answer.complete_lists)
        if more and lines:
            last, mentions_last = lines[-1]
            lines[-1] = (f"{last} And {more} more.", mentions_last)
        return lines or [(render_unable("CANNOT_ANSWER").text, None)]

    def _speak_say(self, answer: _SayAnswer, start: int, now_sim: float) -> list[str]:
        """Speaks `answer` from part `start`, each part its own line with
        its own playback id, so an urgent callout's cut shows which parts
        went unheard (plan D12). "Say again" repeats every part spoken."""
        lines = self._say_lines(answer, now_sim)[start:]
        voiced = self._voiced()
        all_mentions: list[Mention] = []
        for text, mentions in lines:
            correlation_id = uuid.uuid4().hex[:12] if voiced else None
            self._print(
                [text],
                now_sim,
                correlation_id=correlation_id,
                mentions=mentions,
                record_as_last_message=False,
            )
            all_mentions.extend(mentions or [])
            if correlation_id is not None:
                if len(self._say_parts_in_flight) >= _MAX_SAY_PARTS_IN_FLIGHT:
                    self._say_parts_in_flight.pop(next(iter(self._say_parts_in_flight)))
                self._say_parts_in_flight[correlation_id] = (answer, start)
            start += 1
        spoken = [text for text, _ in lines]
        if spoken and not self.silenced:
            self.last_message = LastSpokenMessage(
                lines=spoken,
                urgent=False,
                confirm=None,
                mentions=all_mentions or None,
            )
        return spoken

    def _say_ref_words(self, ref: str, now_sim: float) -> str | None:
        if ref.startswith(("MARK_", "MEM_")):
            if self.lookup_memory_entry_fn is None or self.enrichment is None:
                return None
            entry = self.lookup_memory_entry_fn(ref)
            if entry is None:
                return None
            text = render_memory_entry(entry, self.enrichment.ownship).text
            text = text.rstrip(".")
            return "your" + text[4:] if text.startswith("Your") else text
        if self.render_brain_ref is None:
            return None
        return self.render_brain_ref(ref, now_sim)

    def _handle_brain_command(self, reply: BrainReply, now_sim: float) -> list[str]:
        """A validated `command` final runs its Lua rule through the single
        `handle_command` dispatcher, with the slots `validate_turn_final`
        built from the model's parameters -- the voice path's own
        readback/task/marker/cancel semantics, by construction. A `target`
        is planted into `_referent_memory` (`handle_command` resets
        `_pending_mentions` on entry; the referent resolver reads the
        former), and the validator has already set `referent`, so the
        handler resolves it exactly as "follow it"/"mark that" do.

        `_pending_brain_turn_id` is set for the one `handle_command` call
        below so a positional readback it defers (`_speak_or_defer`) is
        tagged with this turn -- a later addressed utterance superseding
        this turn then drops it (`_drop_positional_replies_for_turns`)."""
        token = reply.token
        assert token is not None  # guaranteed by `_validate_turn_command`
        slots: dict[str, int | str] | None = {
            key: value
            for key, value in (reply.slots or {}).items()
            if isinstance(value, (int, str))
        } or None
        if reply.target is not None:
            self._referent_memory.record(
                [Mention(kind="contact", id=reply.target, t_sim=now_sim)], now_sim
            )
        self._pending_brain_turn_id = reply.utterance_id
        try:
            return self.handle_command(token, now_sim, slots=slots)
        finally:
            self._pending_brain_turn_id = None

    def _render_turn_answer(
        self, reply: BrainReply, now_sim: float
    ) -> tuple[list[str], list[Mention] | None]:
        """The four answer forms, rendered at speech time against
        *current* belief -- a contact named by `form == "contacts"` that is
        gone by now speaks "lost him", never a stale readback."""
        form = reply.form
        refs = reply.refs or ()
        if form == "our_position":
            if self.enrichment is None:
                return [render_unable("CANNOT_ANSWER").text], None
            return [render_our_position_answer(self.enrichment).text], None
        if form == "nothing_seen":
            return [render_nothing_seen().text], None
        if form == "contacts":
            lines: list[str] = []
            mentions: list[Mention] = []
            for contact_id in refs:
                speech = render_contact_answer(
                    self.store, contact_id, now_sim, self.enrichment
                )
                if speech is None:
                    lines.append(render_lost_contact().text)
                    continue
                lines.append(speech.text)
                mentions.append(Mention(kind="contact", id=contact_id, t_sim=now_sim))
            return lines, (mentions or None)
        if form == "memory":
            if self.lookup_memory_entry_fn is None or self.enrichment is None:
                return [render_unable("CANNOT_ANSWER").text], None
            lines = []
            for handle in refs:
                entry = self.lookup_memory_entry_fn(handle)
                if entry is None:
                    lines.append(render_lost_contact().text)
                    continue
                lines.append(render_memory_entry(entry, self.enrichment.ownship).text)
            return lines, None
        return [render_unable("CANNOT_ANSWER").text], None

    def _handle_brain_confirm(self, reply: BrainReply, now_sim: float) -> list[str]:
        """A `CONFIRM <token>` reply sets `_pending_confirmation`, reusing
        the exact mechanism the voice confirm-band built -- "there is not a
        second confirm mechanism." The membership check (`token` must be in
        `DISPATCHED_COMMAND_TOKENS` or an enabled rule id) is
        `belief.brain_reply.validate_brain_reply`'s job, run by
        `_handle_brain_reply` before this method is ever called -- a
        `reply.kind` that reaches here as `"confirm"` has already had its
        token validated. The inline check below is kept as a second, cheap
        line of defence, in case a future caller ever reaches this method
        without going through the validator first."""
        token = reply.token
        if token is None or (
            token not in DISPATCHED_COMMAND_TOKENS
            and token not in self.enabled_rule_ids
        ):
            return [render_unable("NO_SUCH_COMMAND").text]
        description = _describe_token_for_confirm(token)
        self._pending_confirmation = PendingConfirmation(
            token=token, description=description, pending_since_sim=now_sim
        )
        return [render_confirm_request(description).text]

    def _handle_brain_pick(
        self, reply: BrainReply, parse: PartialParse, now_sim: float
    ) -> list[str]:
        """`PICK <id>`, contact still present -> act and read back; contact
        gone -> "lost him"."""
        contact_id = reply.contact_id
        if contact_id is None or _find_contact(self.store, contact_id) is None:
            return [render_lost_contact().text]
        return self._act(replace(parse, referenced_contact_id=contact_id), now_sim)

    def _handle_brain_ask(self, parse: PartialParse, now_sim: float) -> list[str]:
        """`ASK` revalidates against *current* survivors among the
        candidates originally offered (`parse.
        referenced_contact_candidates`), not whatever the reply itself
        might claim -- the reply's whole point is "ask the pilot," it
        carries no new candidate list of its own. >=2 survivors -> ask,
        using them; exactly 1 -> confirm it rather than acting (see
        `PendingConfirmation.contact_pick`'s own docstring for why); 0 ->
        "lost him"."""
        survivors: list[ReferenceCandidate] = [
            candidate
            for candidate in parse.referenced_contact_candidates
            if _find_contact(self.store, candidate.id) is not None
        ]
        if len(survivors) >= 2:
            return [render_disambiguation(survivors).text]
        if len(survivors) == 1:
            candidate = survivors[0]
            description = candidate.why
            self._pending_confirmation = PendingConfirmation(
                token=None,
                description=description,
                pending_since_sim=now_sim,
                contact_pick=(candidate.id, parse),
            )
            return [render_confirm_request(description).text]
        return [render_lost_contact().text]

    def _note_player_command(self) -> None:
        """Record that the player asked for something. See
        `commands_handled`."""
        self.commands_handled += 1

    def _reset_one_shot_command_state(self) -> None:
        """Clears every one-shot dispatch-time signal before the next
        command is evaluated -- shared by `handle_command`'s preamble and
        the rule-dispatch error rollback (every one-shot transition field
        set during the failed dispatch is cleared), so the two never drift
        apart.

        See `last_command_target_contact_id`'s own docstring for why a
        stale value from an earlier `follow` must not leak into this
        command's evaluation -- the same reasoning applies to every field
        reset here. `where_is_it_requested`/`where_is_it_slots` are
        deliberately **not** reset here: they are consumed by
        `drain_where_is_it` on the poll loop, not by the dispatch that set
        them, and a rule dispatch never sets either field (no rule reaches
        `_handle_where_is_it`)."""
        self.last_command_target_contact_id = None
        self.attack_run_transition = None
        self.attack_run_weapon = None
        self.observ_transition = None
        self.weapon_safety_transition = None
        self.ai_pilot_goal_transition = None
        self.ai_pilot_level_flight_transition = False
        self.ai_pilot_hvrt_transition = None
        self.ai_pilot_hvrt_step_transition = None
        self.ai_pilot_cbtm_transition = None
        self.flight_control_transition = None
        self.flight_control_goal_transition = None
        self.pending_take_says = None
        self._pending_mentions = None

    def set_enabled_rule_ids(
        self,
        ids: frozenset[str],
        categories: Mapping[str, str] | None = None,
        patterns: Mapping[str, tuple[str, ...]] | None = None,
    ) -> None:
        """The one writer of `enabled_rule_ids`/`rule_categories` --
        `body.py` calls this instead of assigning either field directly,
        so `_ever_enabled_rule_ids` (that field's own docstring) always
        grows alongside `enabled_rule_ids`. `categories` is `None` only
        for a test that does not care about gating -- every real
        `body.py` call site passes the same `rule_id -> category` map,
        derived from the live `RuleSet`, on *every* call this reload
        makes (including `_push_rules`'s own later, narrower call), so
        the map is never half-updated between a reload's two calls.

        Radio rules (`rules.gates.RADIO_CATEGORIES`, `[[WB-4]]`) are the
        wingmen's and are left out: Petrovich and his brain never run them."""
        if categories is not None:
            self.rule_categories = dict(categories)
        ids = frozenset(
            rule_id
            for rule_id in ids
            if self.rule_categories.get(rule_id) not in RADIO_CATEGORIES
        )
        self.enabled_rule_ids = ids
        self._ever_enabled_rule_ids |= ids
        if patterns is not None:
            self.brain_catalogue = build_catalogue(
                (
                    (
                        rule_id,
                        patterns[rule_id],
                        self.rule_categories.get(rule_id, "always"),
                    )
                    for rule_id in sorted(ids)
                    if rule_id in patterns
                ),
                _BRAIN_PARAM_FIELDS,
            )
            for rule_id, reason in self.brain_catalogue.skipped:
                logger.warning("rule %s not offered to the brain: %s", rule_id, reason)

    def brain_warm_up_payload(self) -> dict[str, object]:
        """What a brain turn offers -- the query tools and the rule
        catalogue in force -- for the shared model's representative
        warm-up (`plans/brain-tool-calls/plan.md` D7)."""
        return {
            "tools": list(BRAIN_TOOL_SPECS),
            "commands": list(self.brain_catalogue.to_wire()),
        }

    def flight_mode(self) -> Literal["overlay", "axes"] | None:
        """The **one** place that decides which mode is live, read by
        `rules.actions._by_mode` for every flight action it wraps. Reads
        `flight_authority_state.fd_mode` alone -- `Export.lua`'s
        `flight_desired` module is the one mode authority ("Lua derives
        the mode every frame; nothing sets it directly"). `"overlay"` for
        `fd_mode == "m2"`; `"axes"` for `fd_mode == "m1"`; `None` otherwise
        (`"off"`/`"taking"`/no sample yet -- nobody flying through either
        mechanism, or still mid-capture).

        **Never returns `"overlay"` unless the mirror says `m2`**:
        `fd_has_m2=false` on an aircraft without mode 2 means `fd_mode` is
        never `"m2"` either, so this falls through to `None`/`"axes"` with
        no aircraft-type check needed here."""
        fd_mode = self.flight_authority_state.fd_mode
        if fd_mode == "m2":
            return "overlay"
        if fd_mode == "m1":
            return "axes"
        return None

    def lacks(self, flag: str) -> bool:
        """Whether the latched aircraft lacks equipment `flag` (BL-18). False
        until the aircraft is latched: before then the Lua side refuses
        what the aircraft cannot do."""
        return self.aircraft_config is not None and not self.aircraft_config.has(flag)

    def petrovich_station(self) -> str:
        """Petrovich's cockpit station (`perception.cockpit_mask.
        cockpit_station`): the latched aircraft and his current seat."""
        return cockpit_station(
            self.aircraft_config.type_name if self.aircraft_config else None,
            self.current_crew_state().seat,
        )

    def current_crew_state(self) -> CrewState:
        """Built fresh from `self.flight_authority_state` on every call,
        never cached: the category gate
        (`_handle_rule`/`drain_pending_rule_dispatch`) and the decision to
        push `PUT /crew_state` must read the same computed value within
        one poll. `seat` is derived from `self.parked_flight_state.
        player_seat`; `hands_free`/`eyes_free` remain named stubs -- see
        `CrewState`'s own docstring for why.

        **`has_controls`/`held_*` read the one `flight_authority_state`
        mirror** -- `has_controls` is true for `fd_mode` in `("taking",
        "m1", "m2")` (mid-capture counts: the recovery phrase must always
        act, and a command given the instant a voice take lands should not
        be refused for a poll it was in flight). `held_heading`/
        `held_altitude`/`held_speed` are `flight_authority_state.
        heading_deg`/`alt_m`/`ias_kmh` directly -- `Export.lua`'s own edge
        handler seeds these from the measured aircraft state at a take and
        from the overlay's set values at a park (`flight_desired.lua`'s
        `reseed_from_measured`/`reseed_from_overlay`), so the "fall back to
        measured when nothing commanded yet" merge is Lua's own job.

        **`commands_ready`** is passed straight through from
        `self.commands_ready` -- a plain field `body.py`'s poll loop
        refreshes, not a derivation this method computes, since it names a
        fact about this process's reset channel, not about
        `flight_authority_state`."""
        authority = self.flight_authority_state
        has_controls = authority.fd_mode in ("taking", "m1", "m2")
        player_seat = self.parked_flight_state.player_seat
        if player_seat == "operator":
            seat: Literal["pilot", "copilot"] = "pilot"
        else:
            # "pilot" (player in the rear seat) or None (unknown/pre-start)
            # both mean Petrovich is copilot -- today's long-standing default.
            seat = "copilot"
        return CrewState(
            has_controls=has_controls,
            held_heading=authority.heading_deg,
            held_altitude=authority.alt_m,
            held_speed=authority.ias_kmh,
            seat=seat,
            hands_free=not has_controls,
            eyes_free=True,
            commands_ready=self.commands_ready,
            flight_equipped=not (
                self.lacks(EQUIPMENT_FLIGHT_MODE1)
                and self.lacks(EQUIPMENT_AI_PILOT_WHEEL)
            ),
        )

    def queue_effector_write(
        self, request_id: str, effector: str, value: str, says: str | None
    ) -> None:
        """The one construction site for `PendingEffectorWrite`. Inside
        a `_dispatch_rule` call on the calling thread, appends to that
        call's own thread-local buffer (`_dispatch_write_buffer_local`)
        instead of `pending_effector_writes` directly -- the entry only
        reaches the shared list if and when `_dispatch_rule` itself
        commits the buffer, never before (appending straight to the shared
        list and rolling back afterward would race the poll loop's own
        unconditional drain). Outside any dispatch -- the one caller that
        reaches this with no open buffer is a test that calls `run_rule`
        directly rather than through `handle_command`/`_dispatch_rule` --
        there is no dispatch to commit against, and also none to roll back,
        so the entry is appended straight to the shared list."""
        write = PendingEffectorWrite(
            request_id=request_id, effector=effector, value=value, says=says
        )
        buffer = getattr(self._dispatch_write_buffer_local, "buffer", None)
        if buffer is not None:
            buffer.append(write)
        else:
            self.pending_effector_writes.append(write)

    def queue_effector_table(self, table: EffectorTable) -> None:
        """`effector.execute(t)`'s queue entry -- same buffer-then-commit
        path as `queue_effector_write`, so a speech rule that errors after
        `execute` queues nothing, as for `effector.write`."""
        buffer = getattr(self._dispatch_write_buffer_local, "buffer", None)
        if buffer is not None:
            buffer.append(table)
        else:
            self.pending_effector_writes.append(table)

    def _dispatch_rule(
        self, rule_id: str, slots: dict[str, int | str] | None
    ) -> list[str]:
        """The actual `rule_runner` call plus the Lua-error rollback --
        shared by `_handle_rule`'s immediate `PASS` and `drain_pending_
        rule_dispatch`'s later one, so the two dispatch paths can never
        disagree about what a Lua error does. `rule_runner` is only ever
        `None` in a test that builds a `CrewConsole` with no rule engine
        wired -- a category gate can only reach `PASS` for a `token`
        that is a member of `enabled_rule_ids` (empty by default), so
        this is unreachable in that case; the `assert` documents that
        rather than silently returning `[]`.

        Buffer-then-commit: opens a fresh thread-local buffer before
        calling `rule_runner`, so any `effector.write` the handler makes --
        possibly more than one -- lands in this call's own buffer via
        `queue_effector_write`, never directly on the shared
        `pending_effector_writes`. On success, the buffer's entries are
        extended onto the shared list in one `list.extend` call (GIL-
        atomic, same no-lock posture `list.append` relies on); on a Lua
        error, the buffer is simply discarded -- nothing it holds was ever
        visible on the shared list for the poll loop's own unconditional
        drain to pick up, so there is nothing left to roll back by the time
        this returns. Not covered, by design: an ad hoc write that commits
        cleanly here and only fails on a *later* poll, after this dispatch
        has already returned -- that is not a dispatch-time error at all,
        and is not rolled back."""
        buffer: list[PendingEffectorWrite | EffectorTable] = []
        self._dispatch_write_buffer_local.buffer = buffer
        try:
            assert self.rule_runner is not None
            lines, error = self.rule_runner(rule_id, slots)
        finally:
            self._dispatch_write_buffer_local.buffer = None
        if error:
            self._reset_one_shot_command_state()
            return [ACTION_FILE_ERROR_LINE]
        if buffer:
            self.pending_effector_writes.extend(buffer)
        return lines

    def _handle_rule(
        self, token: str, slots: dict[str, int | str] | None, now_sim: float
    ) -> list[str]:
        """Dispatches a rule id -- looks up the matched rule's category and
        runs its gate (`rules.gates.check_gate`) **before** the rule's
        handler ever runs:

        - `PASS` -- calls `_dispatch_rule`.
        - `UNABLE` -- speaks the gate's own reason and never calls the
          runner at all (a spy runner in a test can assert zero calls).
        - `HOLD` -- speaks nothing yet; records `pending_rule_dispatch`
          for `drain_pending_rule_dispatch` to re-check on a later poll
          (the takeover-settle case: "hold and fly when ready"). A rule id
          missing from `rule_categories` falls back to `"always"` -- see
          that field's own docstring."""
        category = self.rule_categories.get(token, "always")
        outcome = check_gate(category, self.current_crew_state())
        if outcome.verdict == "hold":
            self.pending_rule_dispatch = PendingRuleDispatch(
                rule_id=token,
                slots=slots,
                category=category,
                held_since_sim=now_sim,
            )
            return []
        if outcome.verdict == "unable":
            return [render_unable(outcome.reason or "NO_SUCH_COMMAND").text]
        return self._dispatch_rule(token, slots)

    def stage_mark_send(self, send: Callable[[str | None], None]) -> bool:
        """Bind the mark send to this speech dispatch's acknowledgement."""
        state = self._dispatch_write_buffer_local
        if not getattr(state, "mark_send_active", False):
            return False
        state.mark_send = send
        return True

    def drain_pending_rule_dispatch(self, now_sim: float) -> list[str]:
        """The hold-and-retry. Called once per poll from `body.py`, beside
        `drain_ai_pilot_wheel_speech`, after `advance_parked_flight_state`
        has refreshed `parked_flight_state` this poll -- so
        `current_crew_state()` here sees the same poll's state
        `_handle_rule` would have. Re-checks the held category's gate
        against the *current* `CrewState`, not the one at match time:

        - `PASS` -- the command happens now, exactly as if it had been
          said at this later moment (never narrated as delayed, matching
          this project's "never narrate settlement" posture).
        - still `HOLD`, timeout not yet elapsed -- does nothing, waits
          for the next poll.
        - `UNABLE` (the player unparked while holding), or the timeout
          elapsed while still `HOLD` -- speaks `render_unable(reason)`
          once and clears the field.

        A second rule matched while one is already held replaces it in
        `_handle_rule` (latest wins) -- this method only ever sees the most
        recently held one."""
        pending = self.pending_rule_dispatch
        if pending is None:
            return []
        outcome = check_gate(pending.category, self.current_crew_state())
        # Same scoping as `handle_command`'s own rule branch: a
        # flight-category rule's own readback may cut off an in-flight
        # routine callout, but only while he actually has controls (an
        # `UNABLE` verdict here means he lost them while held, so this
        # stays `False` for that line). `flight_handover` never reaches
        # `HOLD` (its gate always `PASS`es) so this branch is unreachable
        # for it in practice -- widened anyway to keep this check and
        # `handle_command`'s own identical one from silently diverging.
        bypass_gate = (
            _is_flight_bypass_category(pending.category)
            and self.current_crew_state().has_controls
        )
        if outcome.verdict == "hold":
            if now_sim - pending.held_since_sim < RULE_GATE_HOLD_TIMEOUT_S:
                return []
            self.pending_rule_dispatch = None
            lines = [render_unable(outcome.reason or "NOT_READY").text]
            self._print(lines, now_sim, bypass_gate=bypass_gate)
            return lines
        self.pending_rule_dispatch = None
        if outcome.verdict == "unable":
            lines = [render_unable(outcome.reason or "NO_SUCH_COMMAND").text]
        else:
            lines = self._dispatch_rule(pending.rule_id, pending.slots)
        self._print(lines, now_sim, bypass_gate=bypass_gate)
        return lines

    def handle_command(
        self,
        token: str,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        ptt_release_wall: float | None = None,
    ) -> list[str]:
        """Dispatches one player-issued command token -- the single
        dispatcher for every input surface that resolves to a token: a
        voice `"act"` disposition (`_act_on_voice_decision`), a committed
        confirm-band answer (`handle_transcript`), typed crew-text and a
        brain `command` final.

        **`DISPATCHED_COMMAND_TOKENS`** (module-level, below) is the
        canonical "what has real behaviour here" set -- `test_crew_console.
        py` asserts every member either returns a non-empty result or is a
        documented no-op (`stop_talking`). `wake_petrovich`/
        `cancel_nevermind` are never passed to this method at all (handled
        above it, per the module docstring); an unrecognized token
        (including a genuinely unknown one) is **logged**, not silently
        swallowed -- a recognised token reaching this method and doing
        nothing would be indistinguishable, from the cockpit, from not
        having been heard at all.

        **`say_again` is dispatched here too, but first and apart from the
        rest** -- see the early branch immediately below. It skips
        `_note_player_command`/`_reset_one_shot_command_state`/
        `ptt_release_wall`/the `self.silenced = False` reset entirely: "say
        again" asks Petrovich to repeat himself, not to command anything,
        so none of this method's per-dispatch state changes for it.

        `correlation_id` identifies which recognised transcript produced
        this dispatch -- `None` for typed-console dispatch and a committed
        confirm-band answer alike. Threaded to every positional-readback
        handler so a readback deferred because the channel was modeled busy
        can still be joined back to the command that asked for it once it
        is actually spoken."""
        # Checked first, before anything else this method does -- while
        # refused, nothing is dispatched, nothing counts as a command for
        # `commands_handled`/silence-ending purposes, and no per-dispatch
        # state (`last_command_target_contact_id`/`attack_run_transition`/
        # `observ_transition`) is touched. The pilot gets exactly the fixed
        # line and nothing else happens.
        refusal = self._refusal_response(now_sim, correlation_id=correlation_id)
        if refusal is not None:
            return refusal
        # Checked before `_note_player_command`/
        # `_reset_one_shot_command_state`/`ptt_release_wall`/the silence
        # reset below, on purpose: "say again" must not count as a command
        # for any of those, and must not end silence. `_handle_say_again`
        # returns a non-empty list on every branch.
        if token == "say_again":
            return self._handle_say_again(now_sim, correlation_id=correlation_id)
        command_available = (
            token in DISPATCHED_COMMAND_TOKENS or token in self.enabled_rule_ids
        )
        # An open target question is answered only by "group N"; any other
        # command drops it.
        if (
            token == "choose_group"
            and command_available
            and self._target_choice_option(now_sim, slots) is None
        ):
            lines = [render_say_again().text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            return lines
        if token != "choose_group":
            self._pending_target_choice = None
        self._note_player_command()
        self._reset_one_shot_command_state()
        # Set on every dispatch (not only a mark command's), so a stale
        # value from an earlier voice command can never leak into this one;
        # `mark.here()`'s closure is the one reader (`ptt_release_wall`'s
        # own field docstring).
        self.ptt_release_wall = ptt_release_wall
        # A repeated silence command must see the previous silence state.
        if token != "silence":
            self.silenced = False
        # a newer scan/target/engage (or a
        # cancel) supersedes a scan-first "target boresight" still
        # waiting for something to appear in the box. A boresight
        # select re-arms it in its own handler, after this. Ahead of
        # the on-ground gate below so even a refused look command
        # supersedes.
        # A typed scan without a bearing asks for clarification in Lua
        # before invoking the scan action. Apply its look gates here.
        incomplete_scan = (
            token == "scan_bearing_deg"
            and token in self.enabled_rule_ids
            and not isinstance((slots or {}).get("bearing_degrees"), int)
        )
        if (
            incomplete_scan
            or command_available
            and token
            in {
                "select_target",
                "engage",
                "cancel_scan",
                "cancel_task",
                "point",
            }
        ):
            self._pending_boresight_target = None
        # A look command on the ground is heard and understood -- it
        # already ended silence, above, like any other command -- but not
        # dispatched; perception is not running (`body.py`'s poll-loop
        # gate), so a `scan`/`watch`/`follow` here would register a task
        # that can never be fulfilled. This is the "unable", not "say
        # again", half of that distinction: the command was heard fine, it
        # just cannot be done right now.
        if self.on_ground and (
            incomplete_scan or command_available and token in _LOOK_COMMAND_TOKENS
        ):
            lines = [render_unable("ON_GROUND").text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            return lines
        # Supersession: set unconditionally for every member of the table,
        # *before* token-specific dispatch, so a second `look`/`point`
        # command's own "start" write (inside `_start_point` below) lands
        # after this "clear" in the same call and wins (last write to the
        # same attribute). A true no-op when nothing was pending/running --
        # `body.py` only applies this if `point_request_transition` is not
        # `None`, and clearing an already-`None` `bounded_look` costs
        # nothing.
        if (
            incomplete_scan
            or command_available
            and token in _POINT_LOOK_SUPERSEDING_TOKENS
        ):
            self.point_request_transition = "clear"
            # A look still waiting for the sight is superseded too --
            # otherwise it would start after "cancel scan".
            self.pending_point_request = None
        # Typed commands and brain replies still carry the directional IDs.
        if token in _CLOCK_REPORT_TOKENS:
            slots = {"clock": _CLOCK_REPORT_TOKENS[token]}
            token = "report"
        elif token in _BEARING_REPORT_TOKENS:
            slots = {"sector": _SECTOR_SCAN_LABELS[_BEARING_REPORT_TOKENS[token]]}
            token = "report"
        elif token == "report" and slots:
            # Drop malformed JSON filters before crossing the strictly typed
            # action boundary. The query widens just as for an unknown word.
            slots = {
                name: value
                for name, value in slots.items()
                if (
                    name == "clock"
                    and type(value) is int
                    and value in _CLOCK_REPORT_LABELS
                )
                or (name != "clock" and isinstance(value, str))
            }
        # Set `True` only for a flight-category rule's own readback while
        # flying (the `elif token in self.enabled_rule_ids` branch below);
        # every other dispatch keeps the default `bypass_gate=False`.
        bypass_gate = False
        # Set `True` only when this dispatch's `lines` were staged into
        # `pending_flight_readback_lines` rather than printed below (the
        # `elif token in self.enabled_rule_ids` branch below) -- wait for
        # Lua.
        deferred_flight_readback = False
        mark_send: Callable[[str | None], None] | None = None
        if token in self.enabled_rule_ids:
            self.rule_speech_context = (now_sim, correlation_id, token)
            dispatch = self._dispatch_write_buffer_local
            dispatch.mark_send_active = token == "send_wingman_mark"
            dispatch.mark_send = None
            try:
                lines = self._handle_rule(token, slots, now_sim)
                if lines == ["Copy."]:
                    mark_send = dispatch.mark_send
            finally:
                self.rule_speech_context = None
                dispatch.mark_send_active = False
                dispatch.mark_send = None
            # A flight-category rule's own readback may cut off an
            # in-flight routine callout (`CalloutScheduler.note_urgent`,
            # `_print`'s `bypass_gate` path): steering by voice is the one
            # class of speech where lateness has a real cost. Scoped to
            # flight-category rules (`"flight_control"`/
            # `"flight_control_heading"`/`"_speed"`/`"_altitude"`/`"_any"`)
            # and `"flight_handover"` (the two handover rules' own
            # category) while he actually has controls: an
            # `UNABLE("NOT_FLYING")`/held-timeout line is spoken with
            # `has_controls=False`, so this check also keeps those on the
            # ordinary, non-urgent path.
            category = self.rule_categories.get(token, "always")
            if (
                _is_flight_bypass_category(category)
                and self.current_crew_state().has_controls
            ):
                bypass_gate = True
            # Wait for Lua: this dispatch's `lines` are a flight-channel
            # readback to defer, rather than speak now, exactly when its
            # category is one of `flight_control*` (never
            # `flight_handover`, which defers via its own
            # `says`/`PendingTake` mechanism) and it actually queued a
            # numbered-channel transition this call
            # (`_flight_control_transition_queued`) -- a local refusal (a
            # gate `hold`/`unable`, or an action's own `RuleUnable`, e.g.
            # "turn left" in the AI overlay, or HVRT/CBTM/align in mode 1)
            # never reaches Lua at all, so its `lines` speak immediately
            # below. Empty `lines` (a gate `hold`) has nothing to defer
            # either.
            if (
                lines
                and _is_deferred_flight_readback_category(category)
                and self._flight_control_transition_queued()
            ):
                self.pending_flight_readback_lines = list(lines)
                deferred_flight_readback = True
        elif token in self._ever_enabled_rule_ids:
            # A rule id the adapter matched against a rule that has since
            # been dropped (a reload race, or a push rejection) -- heard
            # and understood, not a silent nothing: `_ever_enabled_rule_
            # ids`' own docstring. Distinct from the `else` below, which is
            # a token that was never a command at all.
            lines = [render_unable("NO_SUCH_COMMAND").text]
        else:
            logger.warning("no dispatch behaviour for command token %r", token)
            return []
        if not deferred_flight_readback and (
            lines or token not in {"silence", "stop_talking"}
        ):
            # Scoped to this one call site: nothing else can run between a
            # handler creating a fresh `PendingConfirmation` (the OBSERV-off
            # confirm flow, via `_handle_point`) and this same tail call
            # within one synchronous `handle_command` invocation, so a
            # timestamp match unambiguously means "this dispatch is the one
            # that just asked." Do not generalise this check to any other
            # call site: an unrelated message drained in the same poll could
            # be mis-tagged there.
            confirm = (
                self._pending_confirmation
                if self._pending_confirmation is not None
                and self._pending_confirmation.pending_since_sim == now_sim
                else None
            )
            asked = self._pending_target_choice
            target_choice = (
                asked if asked is not None and asked.asked_sim == now_sim else None
            )
            spoken_mark_ack = mark_send is not None and self._voiced()
            if mark_send is not None and spoken_mark_ack:
                correlation_id = correlation_id or uuid.uuid4().hex
                mark_send(correlation_id)
            self._print(
                lines,
                now_sim,
                bypass_gate=bypass_gate,
                correlation_id=correlation_id,
                mentions=self._pending_mentions,
                confirm=confirm,
                target_choice=target_choice,
            )
            if mark_send is not None and not spoken_mark_ack:
                mark_send(None)
            if target_choice is not None:
                self._pending_target_choice = replace(
                    target_choice, expires_sim=self._repair_expiry()
                )
        return lines

    def _handle_say_again(
        self, now_sim: float, correlation_id: str | None
    ) -> list[str]:
        """`say_again` -- repeats `self.last_message`, the latest message
        `_print` actually handed to speech: the latest *started* message,
        not "heard in full" (`[[BL-B158]]`).

        **While silenced**: answers "Unable, silence." and this one line
        *is* spoken, via `_print`'s `override_silence=True` -- the one
        stated exception to the absolute-silence invariant (see the module
        docstring and `silenced`'s own field docstring). Silence itself is
        left on (this method never reaches `handle_command`'s own
        `self.silenced = False` reset -- it is called instead of falling
        through to it, per `handle_command`'s early branch).

        **Nothing to repeat yet**: answers plain "Unable.".

        **Every branch calls `_print` with `record_as_last_message=
        False`** -- "say again" is a *read* of `self.last_message`, never
        a write to it. This is what keeps "Unable, silence."/"Unable."
        from clobbering the real content behind them (silence ending, or a
        later genuine message, still leaves the *original* content
        repeatable) and keeps a chain of several consecutive "say again"s
        idempotent, each repeating the same original message rather than
        the previous repeat's own echo.

        **Confirm re-arm**: if the repeated message was a confirm question
        (`last.confirm` set, captured once when `_print` first spoke it), a
        fresh `PendingConfirmation` is planted with `now_sim` as its
        `pending_since_sim` -- the pilot gets the full answer window again,
        and any `_confirmation_expired_sim` late-answer grace from an
        earlier, now-superseded question is cleared with it. Known gap: a
        brain-reply-driven confirm (`_handle_brain_confirm`'s `CONFIRM
        <token>`, `_handle_brain_ask`'s single-survivor pick) is not wired
        to this snapshot -- repeating one replays the text correctly but
        does not re-arm the window.

        **Urgency/ordering fall out of `_print`/`SpeechWorker` for free**:
        replaying with the recorded `urgent` flag as `bypass_gate` makes
        the repeat of an urgent message itself urgent; a routine repeat is
        simply appended to the FIFO behind whatever is already
        queued/playing -- no new ordering code needed here."""
        if self.silenced:
            lines = [render_unable("SILENCED").text]
            self._print(
                lines,
                now_sim,
                correlation_id=correlation_id,
                record_as_last_message=False,
                override_silence=True,
            )
            return lines
        last = self.last_message
        if last is None:
            lines = [render_unable("NOTHING_TO_REPEAT").text]
            self._print(
                lines,
                now_sim,
                correlation_id=correlation_id,
                record_as_last_message=False,
            )
            return lines
        confirm: PendingConfirmation | None = None
        if last.confirm is not None:
            self._pending_confirmation = replace(
                last.confirm, pending_since_sim=now_sim
            )
            self._confirmation_expired_sim = None
            confirm = self._pending_confirmation
        lines = list(last.lines)
        self._print(
            lines,
            now_sim,
            bypass_gate=last.urgent,
            correlation_id=correlation_id,
            mentions=last.mentions,
            confirm=confirm,
            record_as_last_message=False,
        )
        if last.target_choice is not None and self._pending_target_choice is not None:
            self._pending_target_choice = replace(
                self._pending_target_choice, expires_sim=self._repair_expiry()
            )
        if last.repair is not None and self._pending_repair is not None:
            # The ask was repeated, so its window restarts from when this
            # repeat will have been heard. Only while the hold is still
            # live -- a dropped hold is not brought back.
            self._pending_repair = replace(
                self._pending_repair, expires_sim=self._repair_expiry()
            )
        return lines

    def _believed_air_defence(self, facts: dict[str, object]) -> bool:
        """Whether this contact is *believed* to be air defence -- the
        predicate behind the F10 "Watch -> Nearest Air Defence" item.

        **Reads the folded classification belief, never DCS ground truth**
        (this project's no-omniscience invariant, `belief.percept`'s module
        docstring). A contact is air defence here only if Petrovich's held
        claim has actually resolved that far: the claim's lattice level must
        be `class` or `type` (`_KNOWN_CLASS_LEVELS`), and its value must
        resolve through `belief.classification.parent_class_of` into that
        module's `AIR_DEFENSE_OP_CLASSES` (the one copy).

        A `presence`-level contact -- "something is there", the naked-eye
        channel's `lowres` tier -- is therefore **never** matched, even if
        the thing really is an SA-8. That is the correct behaviour, not a
        gap to close later: the crew has no basis to call it air defence
        yet, and answering "nearest air defence" with an unidentified blob
        would be exactly the fabricated-knowledge failure the invariant
        exists to prevent. The honest consequence is that this command can
        report nothing while an unidentified SAM sits in plain sight."""
        classification = facts.get("classification")
        if not isinstance(classification, dict):
            return False
        level = classification.get("level")
        if not isinstance(level, str) or level not in _KNOWN_CLASS_LEVELS:
            return False
        value = classification.get("value")
        if not isinstance(value, str):
            return False
        return parent_class_of(value) in AIR_DEFENSE_OP_CLASSES

    def _nearest_contact_id(
        self,
        now_sim: float,
        predicate: Callable[[dict[str, object]], bool] | None = None,
    ) -> str | None:
        """The currently-nearest contact by range, for the F10 "Watch"
        items. `belief.tools`/`belief.attention` have no "nearest by range"
        helper, only `_highest_attention_contact`'s
        attention-tier-then-phase selection, a different question. Requires
        `self.enrichment` (range comes from `facts["relative_now"]
        ["range_m"]`) -- returns `None` when it is unset or no contact has
        a resolvable range.

        `predicate`, when given, restricts the search to contacts whose
        `facts` it accepts (`_believed_air_defence` for the air-defence
        item). It filters *before* the nearest-by-range comparison, so the
        result is the nearest matching contact, not "the nearest contact,
        if it happens to match"."""
        if self.enrichment is None:
            return None
        nearest_id: str | None = None
        nearest_range_m: float | None = None
        for result in get_contacts(self.store, now_sim, enrichment=self.enrichment):
            facts = result["facts"]
            if predicate is not None and not predicate(facts):
                continue
            relative_now = facts.get("relative_now")
            if not isinstance(relative_now, dict):
                continue
            range_m = relative_now.get("range_m")
            if not isinstance(range_m, float):
                continue
            if nearest_range_m is None or range_m < nearest_range_m:
                contact_id = facts["id"]
                assert isinstance(contact_id, str)
                nearest_range_m = range_m
                nearest_id = contact_id
        return nearest_id

    def _mark_watched_with_group(
        self, now_sim: float, contact_id: str, *, source: str = "player"
    ) -> tuple[bool, int]:
        """Marks `contact_id` watched, and every other member of its
        `belief.groups.Group`, if it is part of one with more than one
        member (user's rule: *"follow/watch group <where> should tag all
        units in that group as watched"*). Shared by `_handle_watch_nearest`
        and `_handle_follow`: both already resolve to exactly one winning
        `contact_id` before this is called, so the group-tagging step is
        identical regardless of how that id was picked.

        **Static, one-time tag, not a standing "watched group" concept**
        (user's choice: *"Tag once, static."*). Members at the moment of
        this call become watched; a unit that joins the group afterwards is
        not watched, one that leaves stays watched -- no new state, no
        watch-to-group identity binding, nothing to maintain as
        `belief.groups.GroupStore` reconciles the group across later polls.
        This deliberately does **not** key off the F10/voice descriptor
        word `"group"` (`_descriptor_score`'s own `"group"` branch, a
        classification match on `cardinality.lo > 1`) -- that is a
        different concept (`belief.cardinality`, a single contact's own
        estimated unit count) from `belief.groups.Group` (a set of
        separately-tracked contacts). This keys off whichever contact the
        resolver actually picked, through `self.store.group_for_contact`,
        exactly as `render_report`'s group-disclosure roll-up does.

        Returns `(found, marked)`: `found` is whether the resolved
        `contact_id` itself was marked (the caller's "no such contact"
        check keys off this); `marked` is the count of members **actually**
        marked -- not `len(member_ids)`, the intended count.
        `Group.member_contact_ids` is recomputed from the live `Contact`
        set by `belief.groups.GroupStore.reconcile`, so between a reconcile
        and this command a member id can stop resolving to a live contact;
        `set_attention`/`watch_contact_task` then return `False` for it,
        nothing is watched, and speaking `len(member_ids)` would assert a
        count the code never verified (the pilot cannot observe it, because
        the un-tagged member simply never reports). Counting successes
        means a group that lost members since the last reconcile falls back
        to the single-contact readback rather than overstating, which is
        the rule `render_group_disclosure` already applies to the same
        group (`belief.speech`: `None` unless at least two members
        resolve)."""
        belief_group = self.store.group_for_contact(contact_id)
        member_ids: frozenset[str]
        if belief_group is not None and len(belief_group.member_contact_ids) > 1:
            member_ids = belief_group.member_contact_ids
        else:
            member_ids = frozenset({contact_id})
        found = False
        marked = 0
        for member_id in member_ids:
            if self.tasks is not None:
                task = watch_contact_task(
                    self.store, self.tasks, member_id, now_sim, source=source
                )
                ok = task is not None
            else:
                ok = set_attention(self.store, member_id, "watch", source=source)
            if ok:
                marked += 1
            if member_id == contact_id:
                found = ok
        return found, marked

    def _handle_watch_nearest(
        self,
        now_sim: float,
        *,
        air_defence_only: bool = False,
        correlation_id: str | None = None,
    ) -> list[str]:
        """The F10 "Watch -> Nearest" and "Watch -> Nearest Air Defence"
        items. The two differ only in the selection predicate; everything
        after it -- marking the contact, the readback -- is shared, since
        what "watch this" *means* does not change with how the contact was
        picked. The empty-result wording does differ: "no air defence
        contact" is a materially different statement from "no contact",
        and collapsing them would let the crew hear the wrong one.

        **Registers a cancellable `belief.tasks.PendingIntent` when
        `self.tasks` is configured**, so "Cancel Task" has something to
        find. Without a task store this falls back to a direct
        `set_attention` call -- the same graceful-degradation shape
        `_handle_scan` follows for a missing `enrichment`, so watch still
        works standalone, it just is not cancellable.

        **Tags every member of the winning contact's `belief.groups.Group`
        watched, once, if it has more than one** (`_mark_watched_with_
        group`) -- the readback then names the group case distinctly
        (`render_watch_group_readback`) rather than the single-contact one.

        **The readback is deferred, not the selection**: `contact_id` is
        resolved and marked watched immediately and unconditionally; only
        the *speaking* of the readback waits for the channel if it is
        modeled busy, and is then re-rendered against belief at that later
        tick -- see `CrewConsole._speak_or_defer`."""
        contact_id = self._nearest_contact_id(
            now_sim,
            predicate=self._believed_air_defence if air_defence_only else None,
        )
        if contact_id is None:
            return [
                "no air defence contact to watch"
                if air_defence_only
                else "no contact to watch"
            ]
        found, marked = self._mark_watched_with_group(now_sim, contact_id)
        result = describe_contact(
            self.store, contact_id, now_sim, enrichment=self.enrichment
        )
        if not found or result is None:
            return [f"no such contact: {contact_id}"]

        # "watch nearest" names a subject just as plainly as "follow"
        # does, so it sets the referent too.
        mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]

        def _render(render_now_sim: float) -> list[str]:
            if marked > 1:
                return [render_watch_group_readback(marked).text]
            redone = describe_contact(
                self.store, contact_id, render_now_sim, enrichment=self.enrichment
            )
            if redone is None:
                return [render_lost_contact().text]
            return [render_watch_nearest_readback(redone["facts"]).text]

        return self._speak_or_defer(now_sim, correlation_id, _render, mentions=mentions)

    def _descriptor_score(self, descriptor: str, facts: dict[str, object]) -> float:
        """The descriptor term of `_resolve_follow_target`'s score --
        `0.0` on an exact match, `W_FOLLOW_DESC_UNKNOWN` when the contact
        is presence-level/unclassified ("he is pointing at a thing he
        *believes* is armour -- matching it is right"),
        `W_FOLLOW_DESC_WRONG` when it is a *different*, known class.

        **The verdict itself lives in the module-level
        `descriptor_verdict`**, shared with the slotted query's filter --
        this method is the verdict-to-weight mapping and nothing else. Do
        not reintroduce the lattice walk here; see that function's
        docstring for why one predicate rather than two."""
        verdict = descriptor_verdict(descriptor, facts)
        if verdict == "match":
            return 0.0
        if verdict == "unclassified":
            return W_FOLLOW_DESC_UNKNOWN
        return W_FOLLOW_DESC_WRONG

    def _resolve_referent_target(
        self,
        now_sim: float,
        *,
        descriptor: str | None = None,
        clock: int | None = None,
        sector: Sector | None = None,
        relative: RelativeSector | None = None,
        band: str | None = None,
    ) -> tuple[str | None, list[str]]:
        """The one call site every referent-bearing handler
        (`follow`/`select_target`/`engage`/`mark_target`/`where_is_it`,
        and the `watch` family via `follow`'s own handler) uses to resolve
        a pronoun ("it"/"that") to a contact id. Wraps `belief.referent.
        resolve_referent`, supplying the two things that function
        deliberately does not own itself (see its own docstring): the
        currently active attack target (for the target-priority clause),
        and a qualifier-filtering callable built from `_report_scope`'s
        own `restrict_to_ids` mode -- `None`/absent `self.enrichment`
        degrades to "no candidates survive the qualifier" rather than
        raising, mirroring every other `_report_scope`-dependent handler's
        own `self.enrichment is None` guard.

        **`descriptor == "group"` is handled separately, before any of
        that** ("that group" always takes the whole group).
        `_report_scope`'s own `descriptor_verdict` reads `"group"` as a
        *single contact's* multi-unit cardinality estimate
        (`cardinality.lo > 1`) -- a different concept from
        `belief.groups.Group` membership, the same distinction
        `_mark_watched_with_group`'s own docstring draws -- so routing it
        through the ordinary qualifier-filtering path would filter out
        exactly the `Mention(kind="group")` this qualifier means to
        select (a group's own *members* are each singular contacts, with
        `cardinality.lo == 1`)."""
        if descriptor == "group":
            return self._resolve_group_referent_target(now_sim)
        has_qualifier = any(
            value is not None for value in (descriptor, clock, sector, relative, band)
        )

        def _qualifier_scope(ids: Collection[str]) -> list[dict[str, object]]:
            if self.enrichment is None:
                return []
            return self._report_scope(
                now_sim,
                clock=clock,
                sector=sector,
                descriptor=descriptor,
                relative=relative,
                band=band,
                restrict_to_ids=ids,
            ).facts

        target_task = self._active_attack_target_task()
        active_attack_target_id = (
            target_task.contact_id if target_task is not None else None
        )
        return resolve_referent(
            self.store,
            self._referent_memory,
            now_sim,
            has_qualifier=has_qualifier,
            qualifier_scope=_qualifier_scope,
            active_attack_target_id=active_attack_target_id,
        )

    def _resolve_group_referent_target(
        self, now_sim: float
    ) -> tuple[str | None, list[str]]:
        """The `descriptor == "group"` branch of `_resolve_referent_target`
        -- the most recently mentioned `Mention(kind="group")` still inside
        the window, reduced to one contact id by `resolve_referent`'s own
        group-reduction step (via a throwaway `ReferentMemory` holding just
        that one mention, so the reduction logic is not duplicated here).
        **Any other qualifier (clock/sector/relative/band) accompanying
        "group" is not applied** -- a known scope limit, not built
        speculatively."""
        group_mentions = [
            mention
            for mention in self._referent_memory.recent(now_sim)
            if mention.kind == "group"
        ]
        if not group_mentions:
            return None, [render_unable("NO_REFERENT").text]
        throwaway = ReferentMemory()
        throwaway.record([group_mentions[-1]], now_sim)
        return resolve_referent(
            self.store,
            throwaway,
            now_sim,
            has_qualifier=False,
            qualifier_scope=lambda ids: [],
            active_attack_target_id=None,
        )

    def _resolve_follow_target(
        self,
        now_sim: float,
        descriptor: str | None,
        clock: int | None,
        range_km: int | None,
    ) -> tuple[str | None, list[str]]:
        """Scoring resolver for `follow` -- **a stopgap for the brain
        layer, not a model of anything** (user: "this really needs the
        brain so I can freetext tell which contact to follow"). Delete
        this, do not extend it, once free-text targeting exists; its
        weights are guesses standing in for comprehension.

        Candidate set is `_handle_report`'s own (`belief.tools.
        get_contacts`, drop `certainty == "lost"`, drop anything with no
        `relative_now`). Score is `(descriptor, clock, range)`, all
        optional and additive, lower is better -- ties within
        `FOLLOW_SEPARATION` are broken by nearer range rather than asked
        about (a confirm round trip costs seconds while the pilot is
        pointing at something *now*; `cancel watch` + re-issue is one
        utterance if the pick is wrong). Returns `(contact_id, [])` on a
        win, or `(None, [<line to speak>])` when nothing clears
        `FOLLOW_MATCH_FLOOR` or no candidate exists at all."""
        assert self.enrichment is not None
        candidates: list[dict[str, object]] = []
        for result in get_contacts(self.store, now_sim, enrichment=self.enrichment):
            facts = result["facts"]
            if facts.get("certainty") == "lost":
                continue
            if not isinstance(facts.get("relative_now"), dict):
                continue
            candidates.append(facts)

        if not candidates:
            return None, ["no contact to watch"]

        def _score(facts: dict[str, object]) -> float:
            total = 0.0
            relative_now = facts.get("relative_now")
            assert isinstance(relative_now, dict)
            if descriptor is not None:
                total += self._descriptor_score(descriptor, facts)
            if clock is not None:
                actual_clock = relative_now["clock_position"]
                assert isinstance(actual_clock, int)
                total += _clock_delta(clock, actual_clock) * W_FOLLOW_CLOCK
            if range_km is not None:
                actual_range_m = relative_now["range_m"]
                assert isinstance(actual_range_m, float)
                total += abs(range_km - actual_range_m / 1000.0) * W_FOLLOW_RANGE
            return total

        scored = sorted(
            ((_score(facts), facts) for facts in candidates), key=lambda item: item[0]
        )
        best_score, best_facts = scored[0]
        if best_score > FOLLOW_MATCH_FLOOR:
            only_clock = descriptor is None and range_km is None and clock is not None
            if only_clock:
                assert clock is not None
                label = f"{_CLOCK_REPORT_LABELS[clock]} o'clock"
                return None, [render_no_contact(label).text]
            return None, [render_no_contact().text]

        winner = best_facts
        tied = [
            facts for score, facts in scored if score - best_score < FOLLOW_SEPARATION
        ]
        if len(tied) > 1:
            # Ties prefer the nearer contact, never ask.
            def _range_m(facts: dict[str, object]) -> float:
                relative_now = facts.get("relative_now")
                assert isinstance(relative_now, dict)
                range_m = relative_now["range_m"]
                assert isinstance(range_m, float)
                return range_m

            winner = min(tied, key=_range_m)

        contact_id = winner["id"]
        assert isinstance(contact_id, str)
        return contact_id, []

    def _handle_follow(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`follow [<descriptor>] [<clock> o'clock] [<n> km]` -- resolves
        via `_resolve_follow_target` and, on a win, watches exactly the
        same way `_handle_watch_nearest` does (`_mark_watched_with_group`:
        a cancellable task per member when `self.tasks` is configured, a
        bare `set_attention` per member otherwise; every member of the
        resolved contact's `belief.groups.Group` gets tagged watched, once,
        statically, if it has more than one), with the identical readback
        shape (`render_watch_nearest_readback`/`render_watch_group_
        readback`) -- the player named no id either way, so the two
        commands describe their winner identically.

        **The readback is deferred, not the resolution** -- see
        `_handle_watch_nearest`'s identical note.

        **The `referent` slot** ("follow it"/"follow that [group]", or the
        `watch` family's own `_parse_watch_slots` reusing this same handler
        via the same token) resolves through `_resolve_referent_target`
        instead of `_resolve_follow_target`. `range_km` plays no part in a
        referent query -- `_report_scope` (what `_resolve_referent_target`
        filters through) has no exact-range slot, only `band`'s three
        tiers, so a referent qualified by range alone is not resolvable
        here; audio-adapter's `_parse_follow_slots` never combines one with
        a pronoun."""
        descriptor = slots.get("descriptor") if slots is not None else None
        clock = slots.get("clock") if slots is not None else None
        range_km = slots.get("range_km") if slots is not None else None
        referent = bool(slots.get("referent")) if slots is not None else False
        if not isinstance(descriptor, str):
            descriptor = None
        if not isinstance(clock, int):
            clock = None
        if not isinstance(range_km, int):
            range_km = None
        if descriptor is None and clock is None and range_km is None and not referent:
            # A malformed/empty-slots call -- unreachable from a real
            # `follow` match (the matcher never returns `token="follow"`
            # with `slots=None`), but a defensive, request-shape check
            # that comes before the environment check below, since "you
            # asked for nothing" is true regardless of what is configured.
            return ["say again -- follow needs at least one of what/where/how far"]
        if self.enrichment is None:
            return ["no world-model connection configured"]

        if referent:
            contact_id, no_match_lines = self._resolve_referent_target(
                now_sim, descriptor=descriptor, clock=clock
            )
        else:
            contact_id, no_match_lines = self._resolve_follow_target(
                now_sim, descriptor, clock, range_km
            )
        if contact_id is None:
            return no_match_lines

        self.last_command_target_contact_id = contact_id
        found, marked = self._mark_watched_with_group(now_sim, contact_id)
        result = describe_contact(
            self.store, contact_id, now_sim, enrichment=self.enrichment
        )
        if not found or result is None:
            return [f"no such contact: {contact_id}"]

        mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]

        def _render(render_now_sim: float) -> list[str]:
            if marked > 1:
                return [render_watch_group_readback(marked).text]
            redone = describe_contact(
                self.store, contact_id, render_now_sim, enrichment=self.enrichment
            )
            if redone is None:
                return [render_lost_contact().text]
            return [render_watch_nearest_readback(redone["facts"]).text]

        return self._speak_or_defer(now_sim, correlation_id, _render, mentions=mentions)

    def _resolve_boresight_target(
        self, now_sim: float, descriptor: str | None
    ) -> tuple[str | None, list[str]]:
        """Return the
        highest-ranked unit among contacts already known inside the HUD
        box, taken outright (engage never asks). Unlike "target
        boresight" there is **no scan-first here** -- nothing known
        there is the unable line, immediately."""
        outcome, _lines = self._choose_attack_target(
            now_sim, descriptor, None, None, None, None, boresight=True
        )
        if isinstance(outcome, Choice):
            return outcome.contact_ids[0], []
        if outcome is None:
            return None, [render_unable("BORESIGHT_CLEAR").text]
        return outcome.contact_id, []

    def _resolve_attack_target(
        self,
        now_sim: float,
        descriptor: str | None,
        clock: int | None,
        sector: Sector | None,
        relative: RelativeSector | None,
        band: str | None,
    ) -> tuple[str | None, list[str]]:
        """`engage <what> <where>`'s unit: the `_choose_attack_target`
        ranking, taking the top unit outright -- engage never asks (only
        *set/select target* does)."""
        outcome, lines = self._choose_attack_target(
            now_sim, descriptor, clock, sector, relative, band
        )
        if isinstance(outcome, Choice):
            return outcome.contact_ids[0], []
        if outcome is None:
            return None, lines
        return outcome.contact_id, []

    def _choose_attack_target(
        self,
        now_sim: float,
        descriptor: str | None,
        clock: int | None,
        sector: Sector | None,
        relative: RelativeSector | None,
        band: str | None,
        *,
        range_km: int | None = None,
        mark: int | None = None,
        mark_sector: Sector | None = None,
        boresight: bool = False,
        store: ContactStore | None = None,
        enrichment: EnrichmentContext | None = None,
        restrict_to_ids: Collection[str] | None = None,
        mark_xz: tuple[float, float] | None = None,
        require_unique: bool = False,
    ) -> tuple[Selected | Choice | None, list[str]]:
        """The units that fit what and where, ranked group first by IFF,
        believed danger and nearness (`belief.target_choice`).

        Where: the ownship frame (`_report_scope`'s clock/sector/relative/
        band), or the mark frame -- the compass sector seen *from* mark N,
        within `TARGET_MARK_RADIUS_M` of it. A spoken range keeps units
        within `TARGET_RANGE_TOLERANCE_FRAC` of it and measures nearness
        from it; otherwise nearness is from the mark or ownship.

        **Does not reuse `_resolve_follow_target`** -- that resolver's own
        docstring forbids it ("a stopgap... delete the resolver and these
        constants with it"). Candidates come from `_report_scope`, as
        `_handle_report`'s do.

        For set/select target, a nearest-versus-most-dangerous conflict is
        asked (`Choice`; user: *"ask: "which one? group 1, trucks, near.
        group 2, ZSU, mid distance.""*); `engage` never asks."""
        store = self.store if store is None else store
        enrichment = self.enrichment if enrichment is None else enrichment
        if enrichment is None:
            return None, ["no world-model connection configured"]
        if mark is not None and mark_xz is None:
            mark_xz = (
                self.mark_position(mark) if self.mark_position is not None else None
            )
            if mark_xz is None:
                return None, [f"Unable, no mark {self._digit_readback(mark)}."]
        scope = self._report_scope(
            now_sim,
            clock=clock,
            sector=sector,
            descriptor=descriptor,
            relative=relative,
            band=band,
            store=store,
            enrichment=enrichment,
            restrict_to_ids=restrict_to_ids,
        )
        facts_list = list(scope.facts)
        if mark_xz is not None and mark_sector is not None:
            facts_list = [
                f for f in facts_list if self._in_mark_sector(f, mark_xz, mark_sector)
            ]
        if range_km is not None:
            spoken_m = range_km * 1000.0
            facts_list = [
                f
                for f in facts_list
                if abs(_fact_range_m(f) - spoken_m)
                <= TARGET_RANGE_TOLERANCE_FRAC * spoken_m
            ]
        if boresight:
            # the HUD box filters, target ranking
            # (below, unchanged) decides among what is inside it.
            facts_list = [f for f in facts_list if self._fact_in_boresight(f)]
        if not facts_list:
            return None, [render_no_contact().text]

        if require_unique and len(facts_list) != 1:
            return None, []

        def _near(facts: Mapping[str, object]) -> float:
            if range_km is not None:
                return abs(_fact_range_m(facts) - range_km * 1000.0)
            if mark_xz is not None:
                x, z = _fact_xz(facts)
                return math.hypot(x - mark_xz[0], z - mark_xz[1])
            return _fact_range_m(facts)

        def _group_key(contact_id: str) -> str:
            group = store.group_for_contact(contact_id)
            return f"group:{group.id}" if group is not None else f"contact:{contact_id}"

        def _danger(contact_id: str) -> float:
            contact = store.contact(contact_id)
            if contact is None:
                return 0.0
            envelope = _envelope_for(contact.classification)
            return envelope.range_max_m if envelope is not None else 0.0

        outcome = choose(candidates_from(facts_list, _group_key, _danger, _near))
        if outcome is None:
            return None, [render_no_contact().text]
        return outcome, []

    def _fact_in_boresight(self, facts: Mapping[str, object]) -> bool:
        """Does this believed contact sit inside the
        HUD box from ownship right now (the pure predicate over
        the contact's believed position)?"""
        assert self.enrichment is not None
        contact_id = facts.get("id")
        if not isinstance(contact_id, str):
            return False
        contact = self.store.contact(contact_id)
        if contact is None:
            return False
        return contact_in_boresight_box(self.enrichment.ownship, contact.last_position)

    @staticmethod
    def _in_mark_sector(
        facts: Mapping[str, object], mark_xz: tuple[float, float], sector: Sector
    ) -> bool:
        """Within `TARGET_MARK_RADIUS_M` of the mark and inside the compass
        sector (centre +/-45 degrees) seen from it."""
        x, z = _fact_xz(facts)
        if math.hypot(x - mark_xz[0], z - mark_xz[1]) > TARGET_MARK_RADIUS_M:
            return False
        bearing = bearing_deg(
            GeoPosition(x=mark_xz[0], z=mark_xz[1], alt_m=0.0),
            GeoPosition(x=x, z=z, alt_m=0.0),
        )
        return angular_delta_deg(bearing, _SECTOR_CENTER_DEG[sector]) <= 45.0

    def _parse_target_extras(
        self, slots: dict[str, int | str] | None
    ) -> tuple[int | None, int | None, Sector | None]:
        """The target slots `range_km`, `mark` and `mark_sector`, validated."""
        if slots is None:
            return None, None, None
        raw_range = slots.get("range_km")
        range_km = (
            raw_range
            if isinstance(raw_range, int)
            and not isinstance(raw_range, bool)
            and 1 <= raw_range <= 20
            else None
        )
        raw_mark = slots.get("mark")
        mark = (
            raw_mark
            if isinstance(raw_mark, int)
            and not isinstance(raw_mark, bool)
            and 0 <= raw_mark <= 999
            else None
        )
        raw_sector = slots.get("mark_sector")
        mark_sector = (
            _SECTOR_FOR_WORD.get(raw_sector) if isinstance(raw_sector, str) else None
        )
        if mark is None or mark_sector is None:
            mark, mark_sector = None, None
        return range_km, mark, mark_sector

    def _parse_target_slots(
        self, slots: dict[str, int | str] | None
    ) -> tuple[
        str | None, int | None, Sector | None, RelativeSector | None, str | None
    ]:
        """`select target <what> <where>`'s five slots, validated against
        the exact tables that own their values -- the identical validation
        `_handle_slotted_report` already performs for `report`'s own
        five-slot schema, duplicated rather than shared: the two commands'
        slot shapes happen to coincide today, but nothing ties them
        together, and sharing a private helper across two independent
        commands would make a future divergence between them silent."""
        descriptor: str | None = None
        clock: int | None = None
        sector: Sector | None = None
        relative: RelativeSector | None = None
        band: str | None = None
        if slots is not None:
            raw_descriptor = slots.get("descriptor")
            if isinstance(raw_descriptor, str) and (
                raw_descriptor in _FOLLOW_DESCRIPTOR_OP_CLASSES
                or raw_descriptor == "group"
            ):
                descriptor = raw_descriptor
            raw_clock = slots.get("clock")
            if isinstance(raw_clock, int) and raw_clock in _CLOCK_REPORT_LABELS:
                clock = raw_clock
            raw_sector = slots.get("sector")
            if isinstance(raw_sector, str):
                sector = _SECTOR_FOR_WORD.get(raw_sector)
            raw_relative = slots.get("relative")
            if isinstance(raw_relative, str) and raw_relative in RELATIVE_SECTORS:
                relative = raw_relative
            raw_band = slots.get("band")
            if isinstance(raw_band, str) and raw_band in _REPORT_BAND_BOUNDS_M:
                band = raw_band
        return descriptor, clock, sector, relative, band

    def _handle_set_identification(
        self, now_sim: float, slots: dict[str, int | str] | None
    ) -> list[str]:
        """`set identification <what> <where> is friendly|enemy|neutral`.
        The target resolves as `follow`'s does (`_resolve_referent_target`
        for "that"/"it", else `_resolve_follow_target` -- called, not
        extended); the side is set on every member of its group
        (`ContactStore.pilot_iff`) and sticks until the pilot changes it.
        Readback *"Copy, <what> <clock> <IFF>"*."""
        verdict = slots.get("identification") if slots is not None else None
        if verdict not in ("friendly", "enemy", "neutral"):
            return ["say again -- friendly, enemy or neutral"]
        descriptor = slots.get("descriptor") if slots is not None else None
        clock = slots.get("clock") if slots is not None else None
        referent = bool(slots.get("referent")) if slots is not None else False
        if not isinstance(descriptor, str):
            descriptor = None
        if not isinstance(clock, int):
            clock = None
        if descriptor is None and clock is None and not referent:
            return ["say again -- set identification needs what and/or where"]
        if self.enrichment is None:
            return ["no world-model connection configured"]
        if referent:
            contact_id, no_match_lines = self._resolve_referent_target(
                now_sim, descriptor=descriptor, clock=clock
            )
        else:
            contact_id, no_match_lines = self._resolve_follow_target(
                now_sim, descriptor, clock, None
            )
            # `_resolve_follow_target` words its empty case for `follow`.
            no_match_lines = [
                "no contact" if line == "no contact to watch" else line
                for line in no_match_lines
            ]
        if contact_id is None:
            return no_match_lines
        result = describe_contact(
            self.store, contact_id, now_sim, enrichment=self.enrichment
        )
        if result is None:
            return [f"no such contact: {contact_id}"]
        group = self.store.group_for_contact(contact_id)
        members = group.member_contact_ids if group is not None else {contact_id}
        for member_id in members:
            self.store.pilot_iff[member_id] = verdict
        self.last_command_target_contact_id = contact_id
        return [render_iff_readback(result["facts"], verdict).text]

    def _handle_select_target(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`select|set target <what> <where>` -- resolves via
        `_resolve_attack_target`, then sets the winner's own attention to
        `"priority"` and registers the standing `attack_target` task
        (`tools.attack_target_task`). Every *other* member of the winner's
        `belief.groups.Group`, if it has more than one, gets the ordinary
        one-time `"watch"` tag (only the selected target itself reaches
        `"priority"` -- its group-mates get the same static tag a plain
        `watch` already gives a group, never overridden back to `"watch"`
        on the target itself, which is why this does not simply call
        `_mark_watched_with_group`).

        **The readback is deferred, not the selection**: resolving the
        target and registering the task above are unconditional; only the
        *speaking* of the readback waits for a modeled-busy channel and is
        then re-rendered against belief at that later tick.

        **The `referent` slot** ("target it"/"target that [11 o'clock
        armor]") resolves through `_resolve_referent_target` instead of
        `_resolve_attack_target` -- the same five-slot qualifier set either
        way."""
        descriptor, clock, sector, relative, band = self._parse_target_slots(slots)
        referent = bool(slots.get("referent")) if slots is not None else False
        # the HUD box as the where (matcher exact word).
        boresight = bool(slots.get("boresight")) if slots is not None else False
        range_km, mark, mark_sector = self._parse_target_extras(slots)
        unheard = slots.get("unheard") if slots is not None else None
        # A mis-heard part is asked for, never selected around (user:
        # *"ask"*); the pilot repeats the whole command.
        if unheard == "where":
            return ["Say again where."]
        if unheard == "class":
            return ["Say again class."]
        if (
            descriptor is None
            and clock is None
            and sector is None
            and relative is None
            and band is None
            and range_km is None
            and mark is None
            and not referent
            and not boresight
        ):
            return ["say again -- select target needs what and/or where"]
        if self.enrichment is None:
            return ["no world-model connection configured"]
        if self.tasks is None:
            return ["no task store configured"]
        if boresight:
            outcome, _no_match_lines = self._choose_attack_target(
                now_sim, descriptor, None, None, None, None, boresight=True
            )
            if isinstance(outcome, Choice):
                return self._ask_target_choice(
                    now_sim, outcome, descriptor, correlation_id
                )
            if outcome is not None:
                return self._select_contact(
                    now_sim, outcome.contact_id, descriptor, correlation_id
                )
            # Nothing known in the box yet: scan first, then let
            # `drain_boresight_target` target whatever the scan finds
            # there -- the pilot holding his nose on it is the mechanism.
            # On the ground the scan half cannot run (perception is
            # not running -- the same refusal every scan command gets
            # via `_LOOK_COMMAND_TOKENS`), so refuse it here rather
            # than registering a task that can never be fulfilled.
            # (Selecting an already-known contact on the ground stays
            # allowed, matching every other select_target form.)
            if self.on_ground:
                return [render_unable("ON_GROUND").text]
            self._pending_boresight_target = PendingBoresightTarget(
                asked_sim=now_sim,
                expires_sim=now_sim + BORESIGHT_TARGET_SCAN_TIMEOUT_S,
                descriptor=descriptor,
            )
            return self._handle_scan_boresight(now_sim)
        if referent:
            contact_id, no_match_lines = self._resolve_referent_target(
                now_sim,
                descriptor=descriptor,
                clock=clock,
                sector=sector,
                relative=relative,
                band=band,
            )
            if contact_id is None:
                return no_match_lines
            return self._select_contact(now_sim, contact_id, descriptor, correlation_id)
        outcome, no_match_lines = self._choose_attack_target(
            now_sim,
            descriptor,
            clock,
            sector,
            relative,
            band,
            range_km=range_km,
            mark=mark,
            mark_sector=mark_sector,
        )
        if isinstance(outcome, Choice):
            return self._ask_target_choice(now_sim, outcome, descriptor, correlation_id)
        if outcome is None:
            return no_match_lines
        return self._select_contact(
            now_sim, outcome.contact_id, descriptor, correlation_id
        )

    def resolve_wingman_target(
        self,
        now_sim: float,
        slots: dict[str, int | str],
        store: ContactStore,
        selected: str | None,
        *,
        frame: EnrichmentContext | None = None,
        mark_xz: tuple[float, float] | None = None,
        require_unique: bool = False,
    ) -> tuple[str | Choice | None, list[str]]:
        """Resolve local belief in the player's frame, without sharing IFF or IDs."""
        frame = self.enrichment if frame is None else frame
        if frame is None:
            return None, [WINGMAN_NO_CONTACT_READBACK]
        # Contact IDs are local to a store. Neither IFF nor the position cache
        # can be carried across that boundary.
        enrichment = replace(frame, cache=WorldEnrichmentCache(), iff_facts={})
        descriptor, clock, sector, relative, band = self._parse_target_slots(slots)
        distance, mark, mark_sector = self._parse_target_extras(slots)
        restrict_to_ids = None
        if slots.get("referent"):
            prior = store.contact(selected) if selected is not None else None
            if prior is None or certainty_of(prior, now_sim) == "lost":
                return None, [WINGMAN_NO_CONTACT_READBACK]
            restrict_to_ids = (prior.id,)
        outcome, lines = self._choose_attack_target(
            now_sim,
            descriptor,
            clock,
            sector,
            relative,
            band,
            range_km=distance,
            mark=mark,
            mark_sector=mark_sector,
            store=store,
            enrichment=enrichment,
            restrict_to_ids=restrict_to_ids,
            mark_xz=mark_xz,
            require_unique=require_unique,
        )
        if outcome is None and lines == [render_no_contact().text]:
            return None, [WINGMAN_NO_CONTACT_READBACK]
        if outcome is None or isinstance(outcome, Choice):
            return outcome, lines
        contact_id = outcome.contact_id
        result = describe_contact(store, contact_id, now_sim, enrichment=enrichment)
        if result is None:
            return None, [WINGMAN_NO_CONTACT_READBACK]
        return contact_id, [render_target_readback(result["facts"]).text]

    def wingman_target_matcher(
        self, slots: dict[str, int | str], selected: str | None
    ) -> Callable[[ContactStore, str, float], bool] | None:
        """Freeze the player's order-time reference frame for a later report."""
        if self.enrichment is None:
            return None
        referred = not slots or slots.get("referent")
        if referred and selected is None:
            return None
        distance, mark, _ = self._parse_target_extras(slots)
        if (
            not any(self._parse_target_slots(slots))
            and distance is None
            and mark is None
        ):
            if referred:
                return lambda _store, contact_id, _now: contact_id == selected
            return None
        mark_xz = (
            self.mark_position(mark)
            if mark is not None and self.mark_position
            else None
        )
        if mark is not None and mark_xz is None:
            return None
        frame = replace(self.enrichment, cache=WorldEnrichmentCache(), iff_facts={})

        def matches(store: ContactStore, contact_id: str, now: float) -> bool:
            resolved, _ = self.resolve_wingman_target(
                now,
                slots,
                store,
                selected,
                frame=frame,
                mark_xz=mark_xz,
                require_unique=True,
            )
            return resolved == contact_id

        return matches

    def share_wingman_contact(
        self, now: float, slots: dict[str, int | str], _correlation: str | None
    ) -> list[str]:
        if self.wingman_share_contact is None or self.enrichment is None:
            return ["Unable, radio unavailable."]
        contact_id = self.mark_target_contact_id()
        if slots.get("unheard") or (
            slots.get("mark") and self._parse_target_extras(slots)[1] is None
        ):
            return ["Say again target."]
        if slots:
            distance, mark, _ = self._parse_target_extras(slots)
            if (
                not any(self._parse_target_slots(slots))
                and distance is None
                and mark is None
                and not slots.get("referent")
            ):
                return ["Say again target."]
            resolved, lines = self.resolve_wingman_target(
                now, slots, self.store, contact_id, require_unique=True
            )
            if not isinstance(resolved, str):
                return lines or ["Say again target."]
            contact_id = resolved
        if contact_id is None:
            return ["Unable, no target selected."]
        result = describe_contact(
            self.store, contact_id, now, enrichment=self.enrichment
        )
        if result is None:
            return [WINGMAN_NO_CONTACT_READBACK]
        speech = render_radio_target_data(result["facts"])
        return (
            []
            if self.wingman_share_contact(contact_id, speech, now)
            else ["Unable, no recent target data."]
        )

    def _select_contact(
        self,
        now_sim: float,
        contact_id: str,
        descriptor: str | None,
        correlation_id: str | None,
    ) -> list[str]:
        """Select `contact_id` as the attack-run target: the standing
        `attack_target` task, its group-mates watched, the deferred
        readback."""
        assert self.tasks is not None
        task = attack_target_task(
            self.store, self.tasks, contact_id, now_sim, descriptor=descriptor
        )
        if task is None:
            return [f"no such contact: {contact_id}"]
        belief_group = self.store.group_for_contact(contact_id)
        if belief_group is not None and len(belief_group.member_contact_ids) > 1:
            for member_id in belief_group.member_contact_ids:
                if member_id == contact_id:
                    continue
                watch_contact_task(
                    self.store, self.tasks, member_id, now_sim, source="attack_target"
                )
        result = describe_contact(
            self.store, contact_id, now_sim, enrichment=self.enrichment
        )
        if result is None:
            return [f"no such contact: {contact_id}"]
        mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]

        def _render(render_now_sim: float) -> list[str]:
            redone = describe_contact(
                self.store, contact_id, render_now_sim, enrichment=self.enrichment
            )
            if redone is None:
                return [render_lost_contact().text]
            return [render_target_readback(redone["facts"]).text]

        return self._speak_or_defer(now_sim, correlation_id, _render, mentions=mentions)

    def _ask_target_choice(
        self,
        now_sim: float,
        choice: Choice,
        descriptor: str | None,
        correlation_id: str | None,
    ) -> list[str]:
        """The which-one question -- *"Which one? Group 1, ZSU-23-4, mid
        distance. Group 2, trucks, near."*, open until heard + the hold."""
        options: list[dict[str, object]] = []
        for contact_id in choice.contact_ids:
            described = describe_contact(
                self.store, contact_id, now_sim, enrichment=self.enrichment
            )
            if described is None:
                return [render_lost_contact().text]
            options.append(described["facts"])
        text = render_target_choice(options).text
        # Spoken by `handle_command`'s tail, which attaches this question to
        # the message and starts its window from when it will be heard.
        self._pending_target_choice = PendingTargetChoice(
            contact_ids=choice.contact_ids,
            descriptor=descriptor,
            question_text=text,
            asked_sim=now_sim,
            expires_sim=now_sim,
        )
        return [text]

    def _target_choice_option(
        self, now_sim: float, slots: dict[str, int | str] | None
    ) -> int | None:
        """The usable option number of a "group N", or `None`: no question
        open, the question expired (dropped silently), or N not offered --
        then "Say again?" and an unexpired question stays open."""
        pending = self._pending_target_choice
        if pending is not None and now_sim > pending.expires_sim:
            self._pending_target_choice = None
            return None
        option = slots.get("option") if slots is not None else None
        if (
            pending is None
            or not isinstance(option, int)
            or isinstance(option, bool)
            or not 1 <= option <= len(pending.contact_ids)
        ):
            return None
        return option

    def _handle_choose_group(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None,
    ) -> list[str]:
        """ "group N" -- selects option N of the open question, exactly as a
        direct selection would. `handle_command` has already checked the
        option (`_target_choice_option`)."""
        option = self._target_choice_option(now_sim, slots)
        pending = self._pending_target_choice
        if option is None or pending is None:
            return [render_say_again().text]
        self._pending_target_choice = None
        if self.tasks is None:
            return ["no task store configured"]
        return self._select_contact(
            now_sim, pending.contact_ids[option - 1], pending.descriptor, correlation_id
        )

    def _handle_drop_target(self) -> list[str]:
        """`drop target` -- ends the run and deselects, scoped to the one
        `attack_target` task kind rather than `_handle_cancel_task`'s
        all-modes form. The cancel/stop path (`cancel_task`'s bare
        `kinds=None` form) also deselects, for free -- it cancels every
        active task of every kind, `attack_target` included."""
        return self._handle_cancel_task(kinds=("attack_target",))

    def mark_target_contact_id(self) -> str | None:
        """`rules.actions`'s `mark.target()` wrapper's one read of "the
        currently selected target" (no pronoun/referent handling here --
        the referent slot covers "mark it"/"mark that" separately, upstream
        of this method, by resolving to the ordinary `mark_target` token
        before dispatch ever reaches here). `None` when no attack-run
        target is currently selected."""
        target_task = self._active_attack_target_task()
        if target_task is None:
            return None
        return target_task.contact_id

    def mark_referent_target_id(
        self, now_sim: float, descriptor: str | None, clock: int | None
    ) -> str | None:
        """`rules.actions`'s `mark.target_referent()` wrapper's one read of
        "it"/"that". Wraps `_resolve_referent_target` and discards its own
        `no_match_lines` -- the action layer's `NO_REFERENT` closed reason
        already covers every one of those cases with the same wording, so
        there is nothing for this method to add."""
        contact_id, _no_match_lines = self._resolve_referent_target(
            now_sim, descriptor=descriptor, clock=clock
        )
        return contact_id

    def fly_to_mark(
        self,
        mark_index: int,
        world_center: tuple[float, float],
        ownship: OwnshipState,
        now_sim: float,
        kind: Literal["mark", "waypoint"] = "mark",
    ) -> dict[str, object]:
        """Dispatch for "fly to mark N" -- and, with `kind="waypoint"`,
        "fly to waypoint N" (same steering; `kind` only names the target in
        the arrival line) -- `mark.fly_to`'s own body.
        `world_center`/`ownship` are already resolved by the caller
        (`body._mark_ops_fn`'s `fly_to` closure), per the import-direction
        wall (`mission_memory`/mark position resolution stays on the
        `body.py` side). Has-controls is already checked by the rule's own
        `"flight_control"` category gate before this is ever called (the
        gate owns the whole-category precondition -- the same reason
        `increment_ai_heading` carries no `current is None` check of its
        own).

        The first heading is issued synchronously, here, not left for the
        next poll's driver: after this call `mark_flight_goal` is non-None
        and the transition carries the first heading. The rare degenerate
        case (the mark is already within `MARK_FLIGHT_CPA_THRESHOLD_M`)
        answers `already_there=True` instead of starting a goal at all --
        nothing to fly to."""
        goal = MarkFlightGoal(
            mark_index=mark_index, world_center=world_center, kind=kind
        )
        new_goal, heading_deg, _says = decide_mark_flight(ownship, goal, now_sim)
        self.mark_flight_goal = new_goal
        if new_goal is None or heading_deg is None:
            return {"ok": True, "heading_deg": 0, "already_there": True}
        self._drive_mark_flight_heading(heading_deg)
        return {
            "ok": True,
            "heading_deg": round(heading_deg) % 360,
            "already_there": False,
        }

    def _drive_mark_flight_heading(self, deg: float) -> None:
        """The fly-to-mark driver's internal, non-speaking heading setter --
        mode-dispatched the same way `set_heading`/`axes_set_heading` are,
        but writing the one-shot transition field directly rather than
        going through either public, rule-facing method, so this driver's
        own write can never clear its own goal (every rule-facing method
        clears `mark_flight_goal` *first*, before setting its own
        transition)."""
        if self.flight_mode() == "axes":
            self.flight_control_goal_transition = FlightControlGoalRequest(
                heading_deg=deg
            )
        else:
            self.ai_pilot_goal_transition = AiPilotGoalRequest(
                param="heading", heading_deg=deg
            )

    def drain_mark_flight(self, now_sim: float) -> list[str]:
        """`body.py`'s per-poll driver for the fly-to-mark standing goal --
        called once per poll, alongside the other `drain_*` hooks. A true
        no-op whenever `mark_flight_goal` is `None`. Re-issues a heading
        only past the deadband (`decide_mark_flight`'s own job); speaks
        "Over mark N." exactly once, the poll the overflight is declared,
        then clears the goal (the aircraft holds whatever heading was last
        commanded, under ordinary control -- enforced simply by this
        function never being called again for that goal)."""
        goal = self.mark_flight_goal
        if goal is None or self.enrichment is None:
            return []
        new_goal, heading_deg, says = decide_mark_flight(
            self.enrichment.ownship, goal, now_sim
        )
        self.mark_flight_goal = new_goal
        if heading_deg is not None:
            self._drive_mark_flight_heading(heading_deg)
        if says is None:
            return []
        lines = [says]
        self._print(lines, now_sim)
        return lines

    def _active_attack_target_task(self) -> PendingIntent | None:
        """The currently active `attack_target` task, or `None` -- shared
        by `_handle_step`/`_handle_engage`/`drain_attack_run`/
        `drain_events`, every one of which needs "what the player has
        selected," not merely its id. `None` when `self.tasks` is unset
        (mirrors every other optional-task-store degradation in this
        class)."""
        if self.tasks is None:
            return None
        return next(
            (
                task
                for task in self.tasks.tasks
                if task.kind == "attack_target" and task.status != "cancelled"
            ),
            None,
        )

    def _step_candidates(
        self, now_sim: float, target_id: str, descriptor: str | None
    ) -> list[str]:
        """The candidate set `step` orders over -- `target_id`'s own
        `belief.groups.Group` (`store.group_for_contact`), filtered by
        `descriptor` via the shared `descriptor_verdict`, dropping only
        `"wrong"` (an unclassified contact stays a candidate, the identical
        reasoning `_descriptor_score` applies for `follow`). `[target_id]`
        alone when ungrouped or `descriptor is None` with no group --
        `_handle_step` is what turns "the only candidate is the current
        target itself" into `render_unable("NO_GROUP_MEMBERS")`, not this
        method, which only ever reports what exists."""
        belief_group = self.store.group_for_contact(target_id)
        if belief_group is None or len(belief_group.member_contact_ids) <= 1:
            return [target_id]
        if descriptor is None:
            return list(belief_group.member_contact_ids)
        candidates: list[str] = []
        for member_id in belief_group.member_contact_ids:
            result = describe_contact(
                self.store, member_id, now_sim, enrichment=self.enrichment
            )
            if result is None:
                continue
            if descriptor_verdict(descriptor, result["facts"]) != "wrong":
                candidates.append(member_id)
        return candidates

    def _handle_step(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`step [<count>] left/right/near/far` -- re-orders the current
        attack-run target's own group, **angularly around the bearing from
        ownship's present position to the current target, recomputed at
        every press** (for `left`/`right`), or by current range (for
        `near`/`far`); never a list fixed at selection time. User: *"it
        changes as/if we circle the contacts. Or the contacts move."*
        `step right` takes the smallest strictly-positive angular delta,
        `step left` the smallest-magnitude negative one, `step N <dir>` the
        Nth; `near`/`far` use the identical signed machinery keyed on
        `range_m` (a positive delta is farther, a negative one nearer -- no
        angular wraparound applies to range, so the sign convention is
        simpler but the ordering rule is the same).

        Reads the **world-anchored belief** bearing/range
        (`facts["relative_now"]`), not the tier-1 relative-direction
        channel -- `step` goes through the belief store, and that channel
        is a single-consumer fence (`attack_run.py`/`percept.py` only)."""
        direction = slots.get("direction") if slots is not None else None
        if direction not in ("left", "right", "near", "far"):
            # Defensive, request-shape check -- unreachable from a real
            # `step` match (`_parse_step_slots` never returns a token
            # without a direction), the same posture `_handle_follow`'s
            # own "malformed/empty slots" check documents.
            return ["say again -- step needs a direction"]
        assert isinstance(direction, str)
        count_raw = slots.get("count") if slots is not None else None
        count = count_raw if isinstance(count_raw, int) and count_raw >= 1 else 1

        target_task = self._active_attack_target_task()
        if target_task is None or target_task.contact_id is None:
            return ["no target selected"]
        current_id = target_task.contact_id

        if self.enrichment is None:
            return ["no world-model connection configured"]

        candidate_ids = self._step_candidates(
            now_sim, current_id, target_task.descriptor
        )
        others = [cid for cid in candidate_ids if cid != current_id]
        if not others:
            return [render_unable("NO_GROUP_MEMBERS").text]

        def _bearing_and_range(contact_id: str) -> tuple[float, float] | None:
            """`facts["relative_now"]`'s `bearing_deg`/`range_m` for
            `contact_id`, or `None` when the contact does not resolve or
            carries no world-anchored geometry yet -- narrows `object` to
            `float` explicitly, since `facts` is a plain `dict[str,
            object]` and `mypy --strict` cannot follow the dict lookup
            otherwise."""
            result = describe_contact(
                self.store, contact_id, now_sim, enrichment=self.enrichment
            )
            if result is None:
                return None
            relative_now = result["facts"].get("relative_now")
            if not isinstance(relative_now, dict):
                return None
            bearing = relative_now.get("bearing_deg")
            range_m = relative_now.get("range_m")
            if not isinstance(bearing, float) or not isinstance(range_m, float):
                return None
            return bearing, range_m

        current_geometry = _bearing_and_range(current_id)
        if current_geometry is None:
            return [f"no such contact: {current_id}"]
        current_bearing_deg, current_range_m = current_geometry

        def _signed_delta(candidate_id: str) -> float | None:
            candidate_geometry = _bearing_and_range(candidate_id)
            if candidate_geometry is None:
                return None
            bearing_deg, range_m = candidate_geometry
            if direction in ("left", "right"):
                return signed_angular_delta_deg(current_bearing_deg, bearing_deg)
            return range_m - current_range_m

        scored: list[tuple[float, str]] = []
        for candidate_id in others:
            delta = _signed_delta(candidate_id)
            if delta is None:
                continue
            if direction in ("right", "far") and delta > 0:
                scored.append((delta, candidate_id))
            elif direction in ("left", "near") and delta < 0:
                scored.append((abs(delta), candidate_id))
        scored.sort(key=lambda item: item[0])

        if len(scored) < count:
            # End of the ordering: stop, and say so -- wrapping would
            # silently re-target a unit the pilot has just stepped past, in
            # the seconds before release.
            return [render_unable("LAST_IN_ORDER").text]
        next_id = scored[count - 1][1]

        set_attention(self.store, current_id, "watch", source="attack_target")
        set_attention(self.store, next_id, "priority", source="attack_target")
        target_task.contact_id = next_id

        result = describe_contact(
            self.store, next_id, now_sim, enrichment=self.enrichment
        )
        if result is None:
            return [f"no such contact: {next_id}"]

        # Deferred, not the re-ordering above -- `next_id` is already
        # fixed; only its readback waits for the channel and is re-rendered
        # against belief at that later tick.
        def _render(render_now_sim: float) -> list[str]:
            redone = describe_contact(
                self.store, next_id, render_now_sim, enrichment=self.enrichment
            )
            if redone is None:
                return [render_lost_contact().text]
            return [render_target_readback(redone["facts"]).text]

        return self._speak_or_defer(now_sim, correlation_id, _render)

    def _handle_engage(
        self, now_sim: float, slots: dict[str, int | str] | None
    ) -> list[str]:
        """`engage`/`engage target`/`attack`/`attack run`, with or without
        `<what> <where> [weapon]`. When the slots carry a what/where
        descriptor, first selects a target exactly as `select target` does
        (via `_resolve_attack_target`) and registers (or moves) the
        standing task, then starts the run on whichever contact ends up
        selected -- a bare `engage`/`engage target` with no slots instead
        starts the run on whatever is already selected. **The weapon slot**
        (`[[BL-B67]]`): `"missiles"` gates on the guidance unit's
        readiness and, once engaged, starts (or continues) an ATGM run via
        `attack_run_weapon`/`drain_atgm_engage`; any other value (including
        `None`, a bare `engage`) is still read into `attack_run_weapon` but
        never gates anything -- `_parse_target_slots` has no weapon field
        of its own, so this reads `slots.get("weapon")` directly rather
        than through it.

        **The `referent` slot** ("engage it"/"engage that") is itself a
        positive signal the player means a specific contact, not nothing:
        it takes the same branch a what/where descriptor does
        (select-then-engage via `_resolve_referent_target`), rather than
        being read as the bare "resume the already-selected run" form
        below."""
        weapon_raw = slots.get("weapon") if slots is not None else None
        weapon = weapon_raw if isinstance(weapon_raw, str) else None
        # Gated synchronously here, before anything else this handler does
        # (target resolution included), the same posture
        # `_handle_observ_on`'s own readiness gate has: a request that
        # arrives before the guidance unit is ready is refused outright,
        # with **neither** `attack_run_state` nor `atgm_run_state` ever
        # created (`body.py`'s engage-apply block never runs, since
        # `attack_run_transition` is never set) -- never accepted and
        # silently never engaging. Only `"missiles"` is gated:
        # guns/rockets need no guidance unit at all -- the ASP-17V is the
        # pilot's own sight, ungated here.
        # Missiles need the 9K113's guidance (BL-18); guns and rockets run
        # on any aircraft.
        if weapon == "missiles" and self.lacks(EQUIPMENT_9K113):
            return [render_unable("NO_EQUIPMENT").text]
        if weapon == "missiles" and self.current_crew_state().seat != "copilot":
            # The 9K113 is unreachable outside the copilot seat, checked
            # ahead of the readiness gate below for the same reason
            # `_handle_point`'s own seat check runs first: the readiness
            # refusal would not be the real reason.
            return [render_unable("PILOT_SEAT").text]
        if weapon == "missiles" and not self.sight_ready:
            return [render_unable("GUIDANCE_NOT_READY").text]
        descriptor, clock, sector, relative, band = self._parse_target_slots(slots)
        referent = bool(slots.get("referent")) if slots is not None else False
        # the HUD box as the where; resolved below
        # with no scan-first and no question (engage never asks).
        boresight = bool(slots.get("boresight")) if slots is not None else False
        if (
            descriptor is not None
            or clock is not None
            or sector is not None
            or relative is not None
            or band is not None
            or referent
            or boresight
        ):
            if self.enrichment is None:
                return ["no world-model connection configured"]
            if self.tasks is None:
                return ["no task store configured"]
            if boresight:
                contact_id, no_match_lines = self._resolve_boresight_target(
                    now_sim, descriptor
                )
            elif referent:
                contact_id, no_match_lines = self._resolve_referent_target(
                    now_sim,
                    descriptor=descriptor,
                    clock=clock,
                    sector=sector,
                    relative=relative,
                    band=band,
                )
            else:
                contact_id, no_match_lines = self._resolve_attack_target(
                    now_sim, descriptor, clock, sector, relative, band
                )
            if contact_id is None:
                return no_match_lines
            task = attack_target_task(
                self.store, self.tasks, contact_id, now_sim, descriptor=descriptor
            )
            if task is None:
                return [f"no such contact: {contact_id}"]
            belief_group = self.store.group_for_contact(contact_id)
            if belief_group is not None and len(belief_group.member_contact_ids) > 1:
                for member_id in belief_group.member_contact_ids:
                    if member_id == contact_id:
                        continue
                    watch_contact_task(
                        self.store,
                        self.tasks,
                        member_id,
                        now_sim,
                        source="attack_target",
                    )
        else:
            target_task = self._active_attack_target_task()
            if target_task is None or target_task.contact_id is None:
                return ["no target selected"]
            contact_id = target_task.contact_id

        result = describe_contact(
            self.store, contact_id, now_sim, enrichment=self.enrichment
        )
        if result is None:
            return [f"no such contact: {contact_id}"]
        self.attack_run_transition = "engage"
        # The weapon slot: `"missiles"` starts an ATGM run; guns/rockets
        # carry it through unread by anything but the readiness gate
        # above. `body.py`'s engage-apply block reads this via
        # `drain_atgm_engage`, the same poll it applies
        # `attack_run_transition`.
        self.attack_run_weapon = weapon
        # Any attack run start arms the weapons. Converges on the same
        # field `_handle_weapons_armed` sets -- engaging while already
        # armed is a harmless re-write, never a conflicting state.
        self.weapon_safety_transition = "armed"
        # `handle_command`'s own tail `_print` call records this;
        # `_handle_engage` never defers (unlike `follow`/`select_target`),
        # so there is no `_speak_or_defer` call to pass `mentions` to.
        self._pending_mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]
        return [render_engage_readback(result["facts"]).text]

    def _handle_disengage(self) -> list[str]:
        """`disengage`/`stop attack`/`abort` -- ends the run's *phase* only
        (the `attack_run_transition` signal the poll loop applies onto
        `logger.ConsolePerceptionRunner.attack_run_state`, clearing it);
        the standing `attack_target` task, and therefore the selection, is
        left alone -- *"stop the run, keep the watch"*, and `drop
        target`/the cancel path are the separate commands that end the
        selection too. Speaks unconditionally, even if no run was active --
        harmless, and simpler than a check this class has no cheap way to
        make (the run's own phase lives on the caller, not here)."""
        self.attack_run_transition = "disengage"
        return [render_attack_run_off().text]

    def drain_atgm_engage(self, now_sim: float, *, observ_is_on: bool) -> str | None:
        """One-shot signal consumed by `body.py`'s engage-apply block, the
        same poll it applies `attack_run_transition == "engage"` -- the
        contact id to start (or continue) an ATGM run on, or `None` when
        this engage carried no `"missiles"` weapon slot, in which case the
        caller ends any standing ATGM run instead.

        `attack_run_weapon` is `_handle_engage`'s own one-shot slot;
        consumed here (reset to `None`), the same one-shot-signal
        convention `attack_run_transition` itself uses -- so a stale weapon
        value from an earlier dispatch this poll loop has not yet applied
        cannot leak into a later one. Re-reads `self.
        _active_attack_target_task()` rather than being handed the contact
        id directly: `_handle_engage` has already registered (or moved)
        that task by the time this runs, the same "already selected" read
        `drain_attack_run` itself performs.

        **Speaks "Observ on, wait." and sets `observ_transition = "on"`**
        -- the same effector trigger `_handle_observ_on`'s own command path
        fires, but driven by `engage ... missiles` rather than a separate
        pilot command (he brings OBSERV up himself). `observ_is_on` is the
        caller's current `OpticState.home_phase is SIGHTING` reading -- a
        true no-op (no speech, no transition) when OBSERV is already on,
        since turning on an already-on switch has nothing to announce. The
        readiness gate itself already ran, synchronously, inside
        `_handle_engage` -- by the time this method runs, the guidance unit
        is known ready."""
        weapon = self.attack_run_weapon
        self.attack_run_weapon = None
        if weapon != "missiles":
            return None
        target_task = self._active_attack_target_task()
        if target_task is None or target_task.contact_id is None:
            return None
        if not observ_is_on:
            self._print([render_observ_on_wait().text], now_sim)
            self.observ_transition = "on"
        return target_task.contact_id

    def _handle_where_is_it(self, slots: dict[str, int | str] | None) -> list[str]:
        """ "Where is it?" -- the pilot's own words: *"Add command 'where
        is it?' that gives me an update during an attack run based on A)
        seeing the target B) current belief ... use the standard attack run
        guidance phrase, just trigger it on that command."*
        `AttackRunState`/the current `OwnshipState`/the resolving optic all
        live on `logger.ConsolePerceptionRunner`, not here (the same
        division `attack_run_transition`'s own docstring states), so this
        handler cannot compute or speak the answer synchronously -- it only
        sets the one-shot signal `drain_where_is_it` (`body.py`'s poll
        loop) consumes, the same shape `_handle_engage`/`_handle_disengage`
        use for a runner-level effect, except here the signal gates the
        *entire* readback, not a side effect alongside an immediate one.
        Always returns `[]`, as documented by `NO_RETURN_VALUE_COMMAND_TOKENS`.

        `slots` is carried alongside the flag, not just the flag alone --
        `command_matcher._parse_where_is_it_slots`' explicit-"target"-anchor
        check keeps a literal "where is target" hard-bound to the attack
        target (that parser returns `None` for it, falling through to the
        phrase table, so `slots` is `None` here too); every other recorded
        phrasing ("where is it"/"where is it now") carries the pronoun "it"
        and so resolves as a referent, `{"referent": True, ...}`, for
        `drain_where_is_it` to resolve."""
        self.where_is_it_requested = True
        self.where_is_it_slots = slots
        return []

    def _handle_observ_on(self) -> dict[str, object]:
        """ "Observ on" -- OBSERV on only on pilot command (user's rule).
        Leaves `observ_transition` for the poll loop (`body.py`, which owns
        `OpticState.home_phase`) rather than mutating state this class
        cannot reach -- see that field's own docstring. Entering OBSERV
        does not itself point the sight or change what Petrovich is looking
        through this instant: the phase cycle
        (`belief.optic_policy.decide`) only moves into `SIGHTING` at its
        own next phase boundary, the structural rule that makes abandoning
        a scan mid-sweep to glass up (or sight up) an inexpressible state.
        **Unless the guidance unit is not ready**: gated synchronously
        here, before `observ_transition` is ever set, so a request that
        arrives before power-up completes is refused outright rather than
        accepted and silently never engaging -- the command is the moment
        to gate it, not a new branch inside `decide()`.

        **Returns success on acceptance** -- "Observ on." is the `observ-on`
        rule's switch row, spoken by
        `belief.effector_engine.advance` when its row completes, drained by
        `body.py`'s `CrewConsole.drain_effector_speech` call, not this
        handler. The readiness refusal never reaches the sequence at all.

        **Seat-gated** (OBSERV is a copilot-seat switch -- copilot only):
        checked before the readiness gate above, same bare "Unable." every
        other 9K113-family command answers from the pilot seat."""
        if self.lacks(EQUIPMENT_9K113):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        if self.current_crew_state().seat != "copilot":
            return {"ok": False, "reason": "PILOT_SEAT"}
        if not self.sight_ready:
            return {"ok": False, "reason": "GUIDANCE_NOT_READY"}
        self.observ_transition = "on"
        return {"ok": True}

    def _handle_observ_off(self) -> dict[str, object]:
        """ "Observ off" -- the pilot's own command to end OBSERV, and also
        what a violent manoeuvre does automatically
        (`belief.optic_policy._force_observ_off`) -- this handler is the
        pilot-commanded path only; the manoeuvre path never calls it. **No
        readiness gate** (OBSERV OFF needs no gating and no sequence).
        **Returns success**, same shape as `_handle_observ_on` -- "Observ
        off." is the `observ-off` rule's switch row.

        **Seat-gated too**: when Petrovich is pilot the player sits in the
        copilot seat, so OBSERV is under the player's own hand -- no
        stuck-on carve-out is needed."""
        if self.lacks(EQUIPMENT_9K113):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        if self.current_crew_state().seat != "copilot":
            return {"ok": False, "reason": "PILOT_SEAT"}
        self.observ_transition = "off"
        # The pilot's own "observ off" drops a look still waiting for the
        # sight, silently.
        self.pending_point_request = None
        return {"ok": True}

    def _handle_weapons_armed(self) -> dict[str, object]:
        """ "weapons armed" -- leaves `weapon_safety_transition` for the
        poll loop (`body.py`, which owns the real cockpit write), the same
        one-shot-signal shape `observ_transition` has. Converges on the
        same field `_handle_engage` sets -- an attack run started while
        already armed is a harmless re-write, never a conflicting state
        (and therefore "weapons armed" is spoken on that path too: the
        engine does not care which caller fired the trigger). **Returns
        success** -- "Weapons armed." is the `weapons-arm` rule's switch row, not a fixed string returned here.
        **Deliberately "weapons armed", never "weapons on"** (user's rule:
        "weapons armed/safe")."""
        if self.lacks(EQUIPMENT_9K113):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        self.weapon_safety_transition = "armed"
        return {"ok": True}

    def _handle_weapons_safe(self) -> dict[str, object]:
        """ "weapons safe" -- the pilot's own command to safe the weapons
        safety bar (user's rule: set SAFE on pilot command). Nothing arms or
        safes itself on a timer or on egress -- this handler is the only
        path that sets `weapon_safety_transition = "safe"`. **Returns
        success**, same shape as `_handle_weapons_armed` -- "Weapons safe." is
        the `weapons-safe` rule's switch row."""
        if self.lacks(EQUIPMENT_9K113):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        self.weapon_safety_transition = "safe"
        return {"ok": True}

    @staticmethod
    def _digit_readback(value: int) -> str:
        """Spells a non-negative integer digit by digit, space-separated
        ("3 1 5" for 315) -- the heading readback convention: the text is
        fed to TTS, and a generic voice pronounces "315" as "three hundred
        fifteen," not the aviation digit-by-digit convention this project
        wants."""
        return " ".join(str(int(value)))

    def level_flight(self) -> dict[str, object]:
        """`flight.level_flight` -- freezes heading, altitude *and* speed at
        their current *held* values in one command ("stabilise, not a
        numeric target the pilot names"). `ai_pilot_level_flight_
        transition` (not `ai_pilot_goal_transition`) carries this, since
        freezing three parameters at once needs `body.py`'s own live read
        of all three held values, not a single request this class could
        build itself.

        No "none of the three known yet" check: the `"flight_control_any"`
        category gate owns that precondition (`rules.gates.
        _flight_control_any`'s own "partial knowledge still passes" rule) --
        by the time dispatch reaches this far, at least one of the three is
        already known. Asserted, not re-checked, for the same reason
        `increment_ai_heading` asserts `held_heading is not None`.

        **Second wording, "level off":** `config/rules/flight.lua`'s
        `level_flight` rule takes either wording and calls this same method
        -- there is no second action, this is the one "spoken abort"
        `decide_ai_pilot_wheel`'s own step 2/3 comment refers to.
        `body.py`'s own call site performs the abort (entering
        `"recovering"` and seeding the recovery queue when `align_phase ==
        "launch_aligned"`, or simply letting `align_phase` fall back to
        `"none"` when it was `"aligning"` -- nothing to recover from); this
        method only decides which readback the rule should speak
        (*"leveling off"* spoken only in the recovering case, "level
        flight" otherwise)."""
        state = self.parked_flight_state
        assert (
            state.held_heading is not None
            or state.held_altitude is not None
            or state.held_speed is not None
        )
        leveling_off = state.align_phase == "launch_aligned"
        # A voice heading/turn/level-off command always ends a standing
        # "fly to mark N" first.
        self.mark_flight_goal = None
        self.ai_pilot_level_flight_transition = True
        return {"ok": True, "reason": None, "leveling_off": leveling_off}

    def set_heading(self, deg: int) -> dict[str, object]:
        """`flight.set_heading` -- "heading &lt;deg&gt;", the absolute form.
        The rule's own `heading` slot type (`rule_patterns.SLOT_TYPES`)
        already restricts the spoken value to `0..359` (three digits,
        exactly), so no `deg % 360` normalisation or "no heading heard"
        branch is needed here -- the pattern grammar guarantees it, the
        same reasoning `increment_ai_heading` uses for its gate-guaranteed
        precondition. There is no compass-word form ("heading north"): the
        heading is always a three-digit world compass number (user's rule).
        Returns an action result, never a readback -- the rule writes its
        own."""
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=float(deg)
        )
        return {"ok": True, "heading_deg": deg}

    def increment_ai_heading(self, delta_deg: int) -> dict[str, object]:
        """`flight.increment_heading` -- "turn left/right NN"
        (`config/rules/flight.lua`'s `turn_heading_relative` rule is the
        only caller, via `rules.actions.FLIGHT_ACTIONS`). Relative to the
        AI's own *held* heading at command time, computed once here rather
        than re-derived as the aircraft turns.

        Returns an action result (`{"ok", "reason"}`, `rules.actions.
        ActionContext`'s own shape), never a readback -- the rule writes
        its own readback; this method only ever sets the one-shot
        `ai_pilot_goal_transition` `body.py`'s poll loop applies.

        No `current is None -> NOT_READY` branch: `turn_heading_relative`'s
        `"flight_control"` category gate owns that precondition for the
        whole category, and by the time the gate has let dispatch reach
        this far, `settling` (`has_controls and held_heading is None`) was
        already false -- i.e. `held_heading is not None`. A branch here
        would read as a second source of truth for the same precondition."""
        current = self.parked_flight_state.held_heading
        assert current is not None
        target = (current + delta_deg) % 360.0
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=target
        )
        return {"ok": True, "reason": None}

    def set_speed(self, value: int) -> dict[str, object]:
        """`flight.set_speed` -- "speed &lt;value&gt;", the numeric branch
        (the literal "max" is a separate rule/action, `set_speed_max`,
        since the `speed_target` slot resolves that choice in Lua before
        either action is ever called). Readback info names "the value
        actually set" (`r["snapped"]`), computed the same way
        `set_parked_speed` computes it when `body.py` applies the
        transition -- `nearest_speed_step` is a pure function, so calling
        it here for the readback and again there for the write never
        disagrees. The `speed_target` grammar's numeric branch is always an
        int, so no slot-type guard is needed."""
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="speed", speed_kmh=float(value)
        )
        snapped = nearest_speed_step(float(value))
        if snapped >= AI_PILOT_SPEED_MAX_SENTINEL_KMH:
            return {"ok": True, "is_max": True, "speed_kmh": 0}
        return {"ok": True, "is_max": False, "speed_kmh": int(snapped)}

    def set_speed_max(self) -> dict[str, object]:
        """`flight.set_speed_max` -- "speed max" (the `speed_target`
        union's literal branch)."""
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="speed", speed_kmh="max"
        )
        return {"ok": True, "reason": None}

    def step_speed(self, sign: int) -> dict[str, object]:
        """`flight.step_speed` -- "slow down"/"speed up", one step from the
        AI's own *held* speed (the module-level `step_speed` helper), never
        from an in-flight goal target. `sign` (`+1`/`-1`) is resolved from
        the rule's own `<direction:down|up>` word-set slot in Lua before
        this is ever called, the same "Lua resolves a word-set into a
        number" idiom `increment_heading`'s own `s.direction == "left" and
        -s.degrees or s.degrees` uses.

        **`stepped is None -> NOT_READY` is a real branch, not an
        assert.** The `"flight_control_speed"` gate reads `flight_
        authority_state.ias_kmh`, this action reads the overlay's own
        `parked_flight_state.held_speed` -- two mirrors, so the gate
        passing does not guarantee this one is known (e.g. overlay text
        "MAX" once parsed as `None` while the gate passed; an assert then
        spoke "Action file error.", blaming the rules file for a state
        gap). `_parse_held_speed` handles that cause; this branch keeps any
        other mismatch an ordinary "unable, not ready"."""
        direction: Literal["up", "down"] = "up" if sign > 0 else "down"
        stepped = step_speed(self.parked_flight_state.held_speed, direction)
        if stepped is None:
            return {"ok": False, "reason": "NOT_READY"}
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="speed",
            speed_kmh="max" if stepped >= AI_PILOT_SPEED_MAX_SENTINEL_KMH else stepped,
        )
        if stepped >= AI_PILOT_SPEED_MAX_SENTINEL_KMH:
            return {"ok": True, "is_max": True, "speed_kmh": 0}
        return {"ok": True, "is_max": False, "speed_kmh": int(stepped)}

    def set_altitude(self, m: int, reference_code: int) -> dict[str, object]:
        """`flight.set_altitude` -- "alt[itude] &lt;value&gt;
        [radar/barometric]". The readback always names the reference
        actually about to be pursued (`resolve_altitude_reference`, the
        700 m radar cap), never the one the player said.

        `reference_code` (`0`=none heard, `1`=radar, `2`=barometric) is
        how the rule's own `[<reference:radar|barometric>]` optional
        word-set slot reaches this action -- `ActionParam` only ever
        carries a bounded int (`rules/actions.py`'s own docstring), so
        Lua maps its three-way directive onto one of three small integers
        before calling this, the same kind of word-to-number resolution
        `increment_heading`'s own sign flip does, just over a closed set of
        three rather than a continuous range."""
        requested: AiPilotAltitudeRef | None
        if reference_code == 1:
            requested = "radar"
        elif reference_code == 2:
            requested = "barometric"
        else:
            requested = None
        current_ref = altitude_ref_from_letter(
            self.parked_flight_state.held_altitude_ref
        )
        achieved = resolve_altitude_reference(float(m), requested, current_ref)
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="altitude", altitude_m=float(m), altitude_ref=achieved
        )
        return {"ok": True, "altitude_m": m, "barometric": achieved == "barometric"}

    def step_altitude(self, delta_m: int) -> dict[str, object]:
        """`flight.step_altitude` -- "climb/descend &lt;m&gt;", relative to
        the AI's own *held* altitude, same "current, not re-derived"
        posture `turn_heading_relative` has. `delta_m` is already signed
        (positive for "climb," negative for "descend") by the time Lua
        calls this, resolved from the rule's own
        `<direction:climb|descend>` word-set slot.

        The `"flight_control_altitude"` category gate guarantees
        `held_altitude is not None` -- asserted, not re-checked."""
        current = self.parked_flight_state.held_altitude
        assert current is not None
        target = current + delta_m
        current_ref = altitude_ref_from_letter(
            self.parked_flight_state.held_altitude_ref
        )
        achieved = resolve_altitude_reference(target, None, current_ref)
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="altitude", altitude_m=target, altitude_ref=achieved
        )
        target_int = round(target)
        return {
            "ok": True,
            "altitude_m": target_int,
            "barometric": achieved == "barometric",
        }

    def hold_altitude(self) -> dict[str, object]:
        """`flight.hold_altitude` -- "hold alt[itude]", freezes the goal at
        the current *held* altitude. No barometric/radar suffix in the
        readback -- unlike `set_altitude`/`step_altitude`, this command
        never names a reference.

        The `"flight_control_altitude"` category gate owns the
        known-altitude precondition."""
        current = self.parked_flight_state.held_altitude
        assert current is not None
        current_ref = altitude_ref_from_letter(
            self.parked_flight_state.held_altitude_ref
        )
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="altitude", altitude_m=current, altitude_ref=current_ref
        )
        return {"ok": True, "altitude_m": round(current)}

    def level_off(self) -> dict[str, object]:
        """`flight.level_off` -- "stop turn", stops a turn and holds the
        *current* heading. This is `"stop turn"`'s only meaning, in every
        `align_phase` -- the spoken abort is `level_flight`'s own second
        wording ("level off"), never this action; this method never reads
        or writes `align_phase`.

        The `"flight_control_heading"` category gate owns the
        known-heading precondition."""
        current = self.parked_flight_state.held_heading
        assert current is not None
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=current
        )
        return {"ok": True, "heading_deg": round(current) % 360}

    def cbtm_align(self) -> dict[str, object]:
        """`flight.cbtm_align` (mode 2). No refusal branch (CBTM is always
        reachable by one left press) -- the actual state transition
        (`belief.ai_pilot_wheel.cbtm_apply_align`) and the wire send both
        happen in `body.py`'s poll loop, same division of labour
        `ai_pilot_goal_transition` has."""
        self.ai_pilot_cbtm_transition = "align"
        return {"ok": True, "reason": None}

    def cbtm_align_for_launch(self) -> dict[str, object]:
        """Stage P3+P4's `flight.cbtm_align_for_launch` action. Same
        no-refusal posture as `cbtm_align`; the snapshot capture (Fix 1:
        a second "align for launch" mid-recovery keeps the first
        snapshot) is `belief.ai_pilot_wheel.cbtm_apply_align_for_launch`'s
        own job, applied by `body.py`, which has the live AGL reading
        this method does not need to carry itself."""
        self.ai_pilot_cbtm_transition = "align_for_launch"
        return {"ok": True, "reason": None}

    def cbtm_break(self, sign: Literal[-1, 1]) -> dict[str, object]:
        """`flight.cbtm_break` -- "break turn left/right" while flying
        through the AI overlay. `sign` is already resolved from the rule's
        own `<direction:left|right>` word-set slot (`-1`/`1`), the same
        "Lua resolves a directive into a number" idiom `turn_continuous`'s
        own `sign` uses. No refusal branch (same no-refusal posture as
        `cbtm_align`); "a break always wins" (dropping any outstanding
        heading goal, ending any alignment) lives in `decide_ai_pilot_
        wheel`, not here -- this method only ever carries the intent to
        `body.py`.

        **`mark_flight_goal` cleared here too**: "a break always wins" in
        `decide_ai_pilot_wheel` drops the outstanding *AiPilotWheelGoal*
        the break interrupts, but not this separate field, so a standing
        "fly to mark N" would otherwise re-fight the break on the very next
        poll (any new heading or turn command ends the flight to the
        mark)."""
        self.mark_flight_goal = None
        self.ai_pilot_cbtm_transition = "break_left" if sign < 0 else "break_right"
        return {"ok": True, "reason": None}

    def cbtm_break_away(self) -> dict[str, object]:
        """`flight.cbtm_break_away` -- "break away" (two long-left presses,
        `BREAK_AWAY_GAP_S` apart, Lua's own job). Same no-refusal division
        of labour as `cbtm_break` above, including clearing
        `mark_flight_goal`."""
        self.mark_flight_goal = None
        self.ai_pilot_cbtm_transition = "break_away"
        return {"ok": True, "reason": None}

    def _ai_pilot_hvrt_ready(self) -> bool:
        """The HVRT hover precondition: HVRT is entered from hover, and a
        bare direction word never brings the aircraft to a hover on its
        own -- "Hover" is the player's own command for that. `"HVRT"` itself
        also counts (already there, e.g. redirecting or stepping). **The
        action's own finer check, not the gate's**: it is specific to the
        HVRT sub-family, not a property of the whole `"flight_control"`
        category."""
        return self.parked_flight_state.ai_mode in ("HVR", "HVRT")

    def hvrt_translate(self, direction: AiPilotHvrtDirection) -> dict[str, object]:
        """Shared body for the four `flight.hvrt_translate_*` actions (one
        per bare direction word, `rules/actions.py`'s own comment on why) --
        a bare direction word cycles the wheel into HVRT automatically
        (Lua's own mode-cycle), the same cycle-then-press shape as
        `cbtm_align`/`cbtm_break`. "Unable, not ready" when not even in
        hover (the precondition), per the pilot's own answer --
        `_ai_pilot_hvrt_ready`'s own finer check, unaffected by the
        `"flight_control"` category gate (which only ever checks
        `has_controls`).

        **`mark_flight_goal` cleared here too** (user's rule: every hover
        command ends fly-to-mark): hovering near a mark is the pilot taking
        over the approach, the same reasoning as `cbtm_break`'s own clear --
        a standing "fly to mark N" would otherwise re-fight the translate
        the very next poll the bearing drifts past the deadband."""
        if not self._ai_pilot_hvrt_ready():
            return {"ok": False, "reason": "NOT_READY"}
        self.mark_flight_goal = None
        self.ai_pilot_hvrt_transition = direction
        return {"ok": True, "reason": None}

    def hvrt_hold(self) -> dict[str, object]:
        """`flight.hvrt_hold` -- "Hold," clears an open HVRT translate
        press.

        **Unconditional whenever a translate direction is already
        outstanding**: the cancel must never be gated on the same readiness
        check that gates the *start*, or a translate that gets stuck (the
        aircraft leaving hover while held is the realistic trigger --
        `ai_mode` then reads `"FLT"`, failing `_ai_pilot_hvrt_ready`)
        becomes uncancellable by voice -- the only recovery left would be
        unparking and re-parking. A bare "Hold" with nothing outstanding
        still needs the hover precondition (there is nothing to cancel, so
        the readiness check is what explains why "Hold" alone does nothing
        here).

        **`mark_flight_goal` cleared on both success paths** (every hover
        command ends fly-to-mark), same reasoning as `hvrt_translate`'s own
        clear above."""
        goal = self.parked_flight_state.goal
        if goal is not None and goal.hvrt_direction is not None:
            self.mark_flight_goal = None
            self.ai_pilot_hvrt_transition = "hold"
            return {"ok": True, "reason": None}
        if not self._ai_pilot_hvrt_ready():
            return {"ok": False, "reason": "NOT_READY"}
        self.mark_flight_goal = None
        self.ai_pilot_hvrt_transition = "hold"
        return {"ok": True, "reason": None}

    def hvrt_step(self, direction: Literal["up", "down"]) -> dict[str, object]:
        """Shared body for the two `flight.hvrt_step_*` actions -- "up"/
        "down," the 2 m HVRT altitude tap, no hold semantics at all.

        **`mark_flight_goal` cleared here too** (every hover command ends
        fly-to-mark), same reasoning as `hvrt_translate`'s own clear
        above."""
        if not self._ai_pilot_hvrt_ready():
            return {"ok": False, "reason": "NOT_READY"}
        self.mark_flight_goal = None
        self.ai_pilot_hvrt_step_transition = direction
        return {"ok": True, "reason": None}

    def _axes_current_heading(self) -> float | None:
        """The "held heading, or the measured heading in turn mode" value
        for `increment_heading`/`level_off` -- the same merge
        `current_crew_state()` applies for the gate, computed once here so
        an action and the gate that just let it through never disagree
        about what "current" means. "Held" reads `flight_authority_state`'s
        own desired-state mirror (`fd_heading`), not `flight_control_state`
        (which carries no `held_*` wire mirror -- that is
        `flight_desired`'s own job)."""
        authority = self.flight_authority_state
        return (
            authority.heading_deg
            if authority.heading_deg is not None
            else self.flight_control_state.measured_heading
        )

    def _axes_current_altitude(self) -> tuple[float | None, AltitudeRef | None]:
        """`(altitude, reference)` -- same held-or-measured merge as
        `_axes_current_heading`, for `hold_altitude`/`step_altitude`.
        The reference has no measured fallback of its own (there is no
        instrument that reports "AGL vs barometric" as a fact); it
        defaults to `"agl"` once a measured altitude exists with no
        reference commanded yet (user's rule: AGL is the default unless
        barometric is spoken)."""
        authority = self.flight_authority_state
        if authority.alt_m is not None:
            ref: AltitudeRef = "baro" if authority.alt_ref == "baro" else "agl"
            return authority.alt_m, ref
        state = self.flight_control_state
        if state.measured_altitude is not None:
            return state.measured_altitude, "agl"
        return None, None

    def _axes_current_speed(self) -> float | None:
        """Held-or-measured merge for `step_speed`, mirroring `_axes_
        current_heading`."""
        authority = self.flight_authority_state
        return (
            authority.ias_kmh
            if authority.ias_kmh is not None
            else self.flight_control_state.measured_speed
        )

    def take_controls(self, says: str) -> dict[str, object]:
        """`flight.take_controls` -- the rule-callable wrapper around
        `belief.flight_control.take_controls`'s pure request builder,
        supplying the live context it needs (`flight_mode() == "overlay"`,
        `self.on_ground`, `self.attack_run_engaged`). No IAS check --
        `take_controls` takes no speed input.

        **`says` is recorded, never spoken here** -- `body.py`'s
        `_apply_flight_requests` queues a `PendingTake`
        (`self.pending_take_says`) once it knows the request's own wire
        `seq`; `belief.flight_authority.resolve_pending_take`/`drain_
        flight_control` speak it only once `fd_acks` accepts that seq (the
        same "spoken when it actually lands" contract as `effector.write`'s
        `says`)."""
        if self.lacks(EQUIPMENT_FLIGHT_MODE1):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        result = take_controls(
            overlay_flying=self.flight_mode() == "overlay",
            on_ground=self.on_ground,
            attack_run_engaged=self.attack_run_engaged,
        )
        if result.get("acted"):
            self.pending_take_says = says
            self.flight_control_transition = "take"
        return result

    def release_controls(self) -> dict[str, object]:
        """`flight.release_controls` -- the rule-callable wrapper around
        `belief.flight_control.release_controls`'s pure request builder.

        `says` is recorded, never spoken here -- the same
        "landed-confirmation contract" `take_controls` above has.
        `body.py`'s `_apply_flight_requests` queues a `PendingTake`
        (`self.pending_release_says`) once it knows the request's own wire
        `seq`; `belief.flight_authority.resolve_pending_take`/`drain_
        flight_control` speak it only once `fd_acks` accepts that seq --
        never on `acted` alone, which is true the instant the request is
        queued, not once Lua has actually stopped writing axes."""
        result = release_controls(
            overlay_flying=self.flight_mode() == "overlay",
            flying_axes=self.flight_authority_state.fd_mode in ("taking", "m1"),
        )
        if result.get("acted"):
            self.mark_flight_goal = None  # ends any fly-to-mark
            self.pending_release_says = "You have controls."
            self.flight_control_transition = "release"
        return result

    def axes_turn_continuous(self, sign: Literal[-1, 0, 1]) -> dict[str, object]:
        """Mode-1 axes body for `flight.turn_continuous` -- "turn
        left/right" with no degrees heard. The overlay-mode `AI_OVERLAY`
        refusal is `rules.actions._turn_continuous`'s own job (there is no
        overlay body to dispatch to at all, unlike every other
        `_by_mode`-wrapped action -- see that wrapper's own docstring)."""
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.flight_control_goal_transition = FlightControlGoalRequest(turn=sign)
        return {"ok": True, "reason": None}

    def axes_increment_heading(self, delta_deg: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.increment_heading` -- "turn
        left/right NN", relative to `_axes_current_heading`'s own
        held-or-measured value, computed once (never re-derived as the
        aircraft turns, same posture `increment_ai_heading` has for
        mode 2)."""
        current = self._axes_current_heading()
        assert current is not None
        target = (current + delta_deg) % 360.0
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=target
        )
        return {"ok": True, "reason": None}

    def axes_set_heading(self, deg: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.set_heading` -- "heading
        &lt;deg&gt;", the absolute form. "Shortest way" is `Export.lua`'s
        own shaper's job, not encoded here."""
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=float(deg)
        )
        return {"ok": True, "heading_deg": deg}

    def axes_level_off(self) -> dict[str, object]:
        """Mode-1 axes body for `flight.level_off` -- "level off", a
        turn-rate goal of 0. The readback names the *measured* heading
        (the settle heading differs by a few degrees, inside the band), not
        the held goal -- there is no held heading to settle *to* here,
        this command is what starts holding one."""
        measured = self.flight_control_state.measured_heading
        assert measured is not None
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.flight_control_goal_transition = FlightControlGoalRequest(turn=0)
        return {"ok": True, "heading_deg": round(measured) % 360}

    def axes_level_flight(self) -> dict[str, object]:
        """Mode-1 axes body for `flight.level_flight` -- freezes heading
        (via a level-off), altitude, and speed at their current
        held-or-measured values in one request. `FlightControlGoalRequest`
        carries every field in one message (no rotation needed,
        `belief.flight_control`'s own module docstring), so this needs only
        one transition, unlike mode 2's `ai_pilot_level_flight_transition`
        + `body.py`'s own three-field read."""
        altitude, altitude_ref = self._axes_current_altitude()
        speed = self._axes_current_speed()
        aircraft_type = self.aircraft_config.type_name if self.aircraft_config else None
        self.mark_flight_goal = None  # ends any fly-to-mark
        self.flight_control_goal_transition = FlightControlGoalRequest(
            turn=0,
            altitude_m=clamp_altitude(altitude, altitude_ref or "agl")
            if altitude is not None
            else None,
            altitude_ref=altitude_ref,
            ias_kmh=clamp_speed(speed, aircraft_type) if speed is not None else None,
        )
        return {"ok": True, "reason": None}

    def axes_set_speed(self, value: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.set_speed` -- "speed
        &lt;value&gt;", clamped to `[0, max_ias_kmh_for(aircraft_type)]`
        (no floor; unlike mode 2, no discrete wheel steps -- this is a
        continuous goal). Review, BL-21 stage 3: the bound and the
        read-back must be the latched aircraft's own (e.g. 220 for the
        Mi-8MT), not the type-agnostic 280 -- `clamp_speed` silently
        differing from what `Export.lua` actually flies is the bug this
        fixes."""
        aircraft_type = self.aircraft_config.type_name if self.aircraft_config else None
        bound = max_ias_kmh_for(aircraft_type)
        clamped = clamp_speed(float(value), aircraft_type)
        self.flight_control_goal_transition = FlightControlGoalRequest(ias_kmh=clamped)
        is_max = clamped >= bound
        return {"ok": True, "is_max": is_max, "speed_kmh": int(clamped)}

    def axes_set_speed_max(self) -> dict[str, object]:
        """Mode-1 axes body for `flight.set_speed_max` -- "speed max", IAS
        goal = `max_ias_kmh_for(aircraft_type)` exactly (not mode 2's
        sentinel -- mode 1 has no wheel step to aim past, the ceiling
        itself is the goal)."""
        aircraft_type = self.aircraft_config.type_name if self.aircraft_config else None
        bound = max_ias_kmh_for(aircraft_type)
        self.flight_control_goal_transition = FlightControlGoalRequest(ias_kmh=bound)
        return {"ok": True, "is_max": True, "speed_kmh": int(bound)}

    def axes_step_speed(self, sign: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.step_speed` -- "slow down"/"speed
        up", one `SPEED_STEP_KMH` step from `_axes_current_speed`'s own
        held-or-measured value, clamped to the latched aircraft's own
        bound."""
        current = self._axes_current_speed()
        assert current is not None
        aircraft_type = self.aircraft_config.type_name if self.aircraft_config else None
        bound = max_ias_kmh_for(aircraft_type)
        clamped = clamp_speed(current + sign * SPEED_STEP_KMH, aircraft_type)
        self.flight_control_goal_transition = FlightControlGoalRequest(ias_kmh=clamped)
        is_max = clamped >= bound
        return {"ok": True, "is_max": is_max, "speed_kmh": int(clamped)}

    def axes_set_altitude(self, m: int, reference_code: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.set_altitude` -- "alt[itude]
        &lt;value&gt; [radar/barometric]". `reference_code` 0 (none heard)
        or 1 (radar) both give AGL; 2 (barometric) gives barometric --
        unlike mode 2, there is no "keep the current reference" default and
        no 700 m radar-cap resolution (mode 1 has no AI pilot wheel
        reference to cap against)."""
        ref: AltitudeRef = "baro" if reference_code == 2 else "agl"
        clamped = clamp_altitude(float(m), ref)
        self.flight_control_goal_transition = FlightControlGoalRequest(
            altitude_m=clamped, altitude_ref=ref
        )
        return {"ok": True, "altitude_m": round(clamped), "barometric": ref == "baro"}

    def axes_step_altitude(self, delta_m: int) -> dict[str, object]:
        """Mode-1 axes body for `flight.step_altitude` -- "climb/descend
        &lt;m&gt;", relative to `_axes_current_altitude`'s own
        held-or-measured value, in its current reference, clamped."""
        current, ref = self._axes_current_altitude()
        assert current is not None
        ref = ref or "agl"
        clamped = clamp_altitude(current + delta_m, ref)
        self.flight_control_goal_transition = FlightControlGoalRequest(
            altitude_m=clamped, altitude_ref=ref
        )
        return {"ok": True, "altitude_m": round(clamped), "barometric": ref == "baro"}

    def axes_hold_altitude(self) -> dict[str, object]:
        """Mode-1 axes body for `flight.hold_altitude` -- "hold
        alt[itude]", freezes the goal at `_axes_current_altitude`'s own
        held-or-measured value, in its current reference. No
        barometric/radar suffix in the readback, matching mode 2's
        `hold_altitude`."""
        current, ref = self._axes_current_altitude()
        assert current is not None
        ref = ref or "agl"
        self.flight_control_goal_transition = FlightControlGoalRequest(
            altitude_m=current, altitude_ref=ref
        )
        return {"ok": True, "altitude_m": round(current)}

    def axes_break_turn(
        self, sign: Literal[-1, 1], rate_deg_s: float
    ) -> dict[str, object]:
        """Mode-1 axes body for `flight.cbtm_break` -- "break turn
        left/right". `rate_deg_s` is the rule's own `BREAK_TURN_RATE_DEG_S`
        (`config/rules/flight.lua` -- the rate belongs to the command that
        set it, so it lives in the rule, not a Python constant), already
        validated as a bounded int by `ActionParam`. A break is a heading
        goal, current heading ±90° the break's own direction, flown at this
        faster rate -- a heading goal flown at a steeper bank, never a
        separate law state.

        **`current is None` answers `NOT_READY`, never an assert** --
        unlike `axes_increment_heading`'s own `assert`, this action's rule
        category is the plain `"flight_control"` (shared with mode 2's
        no-refusal `cbtm_break`, which needs no held value at all), not
        `"flight_control_heading"`'s own hold-until-known gate -- so a
        break commanded in the one-poll gap right after a take, before
        `fc_measured_heading` has ever been reported, is reachable here and
        must degrade gracefully rather than crash.

        **`mark_flight_goal` cleared here too** -- a break is a turn
        command and ends the flight to the mark, same as `cbtm_break`'s own
        clear."""
        current = self._axes_current_heading()
        if current is None:
            return {"ok": False, "reason": "NOT_READY"}
        target = (current + sign * 90.0) % 360.0
        self.mark_flight_goal = None
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=target, turn_rate_deg_s=sign * rate_deg_s
        )
        return {"ok": True, "reason": None}

    def axes_break_away(self, rate_deg_s: float) -> dict[str, object]:
        """Mode-1 axes body for `flight.cbtm_break_away` -- "break away",
        always a hard 180 to the left (same as mode 2's own break away:
        the Mi-24 turns faster left, a property of the aircraft). One
        continuous heading goal, never mode 2's two-presses-apart
        mechanism -- nothing the pilot sees should be a pause halfway. Same
        `current is None` -> `NOT_READY` posture as `axes_break_turn`
        above, for the same reason, including clearing
        `mark_flight_goal`."""
        current = self._axes_current_heading()
        if current is None:
            return {"ok": False, "reason": "NOT_READY"}
        target = (current - 180.0) % 360.0
        self.mark_flight_goal = None
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=target, turn_rate_deg_s=-rate_deg_s
        )
        return {"ok": True, "reason": None}

    def axes_hover_move(
        self, direction: HoverDirection, kmh: float
    ) -> dict[str, object]:
        """Mode-1 body for `flight.hover_move` (BL-B144) -- "move left/
        right/forward/back": a slide on the nose at `kmh` over the ground.
        The rule owns the speed and the hover test; Lua refuses it outside
        mode 1 (`wrong_mode`)."""
        self.flight_control_goal_transition = FlightControlGoalRequest(
            hover_h=direction, hover_kmh=float(kmh)
        )
        return {"ok": True, "reason": None}

    def axes_hover_vertical(
        self, direction: Literal["up", "down"], mps: float, stop_m: float | None
    ) -> dict[str, object]:
        """Mode-1 body for `flight.hover_vertical` (BL-B144) -- "move
        up/down" at `mps`; a move down ends by itself at `stop_m` AGL when
        the rule gives one (the rule decides whether it applies)."""
        self.flight_control_goal_transition = FlightControlGoalRequest(
            hover_v=direction,
            hover_mps=float(mps),
            hover_stop_m=None if stop_m is None else float(stop_m),
        )
        return {"ok": True, "reason": None}

    def axes_hover_hold(self) -> dict[str, object]:
        """Mode-1 body for `flight.hover_hold` (BL-B144) -- "hold": come to
        rest and keep that spot; any slide or move up/down ends."""
        self.flight_control_goal_transition = FlightControlGoalRequest(hover_h="hold")
        return {"ok": True, "reason": None}

    def _flight_control_transition_queued(self) -> bool:
        """Whether this dispatch's handler queued a one-shot transition
        that `body.py` will actually write onto the numbered `flight`
        channel this poll. Only the fields that reach a `write_flight` call
        count: `flight_control_goal_transition` (every mode-1 `flight_
        control*` command, one field for all of them) and `ai_pilot_
        goal_transition`/`ai_pilot_level_flight_transition` (the ordinary
        mode-2 heading/altitude/speed/level-flight voice goals,
        `body._apply_ai_pilot_wheel_goal`'s own dual-write). **Mode-2 HVRT
        (`ai_pilot_hvrt_transition`/`ai_pilot_hvrt_step_transition`) and
        CBTM (`ai_pilot_cbtm_transition`) are deliberately excluded** --
        neither is written onto this channel, so there is no ack to ever
        claim a staged readback against. Including them would stage lines
        that never get spoken at all."""
        return (
            self.ai_pilot_goal_transition is not None
            or self.ai_pilot_level_flight_transition
            or self.flight_control_goal_transition is not None
        )

    def take_pending_flight_readback_lines(self) -> list[str] | None:
        """Called by `body.py`'s `_apply_flight_requests`/`_apply_ai_
        pilot_wheel_goal`, exactly once, right after either mints the
        wire `seq` for the request a `flight_control*`-category
        dispatch just queued -- pops and returns `pending_flight_
        readback_lines` (clearing it to `None`), or `None` if the
        dispatch that ran this poll was not a `flight_control*` one (the
        ordinary case -- most polls dispatch nothing at all), or if the
        queued transition is instead dropped unsent (a mode flip before
        this poll's own send runs) -- that caller speaks "Unable, not
        ready." for whatever this returns itself, rather than queuing a
        `PendingFlightReadback` with no request behind it."""
        lines = self.pending_flight_readback_lines
        self.pending_flight_readback_lines = None
        return lines

    def _resolve_flight_readback_decisions(
        self, now_sim: float, *, suppress_accepted: bool = False
    ) -> list[FlightAuthorityDecision]:
        """3a's own ack-driven drain of `pending_flight_readbacks`,
        shared by `drain_flight_control`'s two call sites below (no
        pending take, and a take that just resolved accepted)."""
        new_pending, decisions = resolve_pending_flight_readbacks(
            self.pending_flight_readbacks,
            self.flight_authority_state.acks,
            now_sim,
            suppress_accepted=suppress_accepted,
        )
        self.pending_flight_readbacks = new_pending
        return decisions

    def drain_flight_control(
        self, now_sim: float, *, suppress_accepted_readbacks: bool = False
    ) -> list[str]:
        """Runs `belief.flight_authority.resolve_pending_take` once per poll
        against `self.flight_pending_take` and
        `self.flight_authority_state.acks`, and speaks whatever it decided.
        Called once per poll from `body.py`, after
        `self.flight_authority_state` has been refreshed this poll -- same
        spot `drain_ai_pilot_wheel_speech` is called from.

        `urgent=True` lines bypass the gate via `_print`'s own
        `bypass_gate`, the same posture every other urgent flight-control
        line has. The voice-take confirm/timeout handshake is driven by the
        numbered channel's own `fd_acks`. Body-layer seeds nothing on
        unpark: Lua's own m2->m1 edge carries `desired` (and any standing
        break's `turn_rate_deg_s`/`turn_style`) verbatim into the unpark
        seed (`flight_control.lua`'s `build_take_seed`).

        **Two rules for the flight-channel readback queue:**

        - A request sent while a take is still pending holds its own
          readback until the take resolves. Accepted -- the held readbacks
          speak, in seq order, right after "I have controls.". Refused or
          timed out -- only the take's own "Unable, not ready." speaks, and
          the held readbacks are dropped, never spoken (Lua cleared
          `desired` on taking->off, so nothing they set is being flown).
        - `suppress_accepted_readbacks=True` (`body.py`'s own forced-off-
          edge check, `decide_flight_speech`'s urgent result) drops only
          the *accepted* half of this poll's own readback resolution, never
          a refusal/timeout -- a change into off in the same read
          suppresses the readbacks of requests accepted in that read; the
          urgent line is the truth. Ignored while a take is still pending
          (unreachable in practice: `fd_mode` cannot be `"off"` with
          `decide_flight_speech`'s own silent-cause exception for
          `"taking"`'s own edge, but checked here rather than assumed)."""
        # The release's own ack, resolved independently of the
        # take/readback-queue logic below: a release never has anything
        # queued behind it the way a take can (`pending_flight_readbacks`
        # holds ordinary flight-category commands that arrived *while a
        # take was pending*; nothing stages a request behind a release the
        # same way), so there is no FIFO-holding behaviour to mirror here
        # -- just "don't speak until Lua acks."
        lines: list[str] = []
        if self.flight_pending_release is not None:
            new_release_pending, release_decision = resolve_pending_take(
                self.flight_pending_release, self.flight_authority_state.acks, now_sim
            )
            self.flight_pending_release = new_release_pending
            if release_decision is not None:
                lines.append(release_decision.says)
                self._print(
                    [release_decision.says],
                    now_sim,
                    bypass_gate=release_decision.urgent,
                )

        take_was_pending = self.flight_pending_take is not None
        new_pending, decision = resolve_pending_take(
            self.flight_pending_take, self.flight_authority_state.acks, now_sim
        )
        self.flight_pending_take = new_pending
        if decision is not None:
            lines.append(decision.says)
            self._print([decision.says], now_sim, bypass_gate=decision.urgent)
        if take_was_pending and self.flight_pending_take is not None:
            # Still waiting on the take -- every readback queued behind it
            # stays held, untouched, for a later poll.
            return lines
        if take_was_pending and not (decision is not None and decision.urgent):
            # The take was refused or timed out -- drop everything that was
            # held behind it, unspoken (3a's own "the held readbacks are
            # dropped").
            self.pending_flight_readbacks = []
            return lines
        # Either there was no pending take, or it just resolved accepted --
        # either way, the queue may now speak (seq order, 3a).
        readback_lines = [
            readback_decision.says
            for readback_decision in self._resolve_flight_readback_decisions(
                now_sim, suppress_accepted=suppress_accepted_readbacks
            )
        ]
        if readback_lines:
            # A flight-category readback may cut off an in-flight routine
            # callout while he actually has controls (`bypass_gate`). The
            # wait-for-Lua deferral does not change that: the readback is
            # still flight-category speech, simply spoken a poll or two
            # later.
            self._print(
                readback_lines,
                now_sim,
                bypass_gate=self.current_crew_state().has_controls,
            )
        lines.extend(readback_lines)
        return lines

    def speak_flight_authority_decision(
        self, decision: FlightAuthorityDecision, now_sim: float
    ) -> list[str]:
        """Speaks `belief.flight_authority.decide_flight_speech`'s own
        decision. `body.py` calls `decide_flight_speech` directly
        (comparing the authority mirror's state before/after this poll's
        refresh, the same "capture previous, then compare" idiom it uses
        for `parked_flight_state.player_seat`/`payload_station_counts_
        last_seen`) and this method is the one place that actually speaks
        the result, same division of labour as every other `drain_*`
        method on this class."""
        lines = [decision.says]
        self._print(lines, now_sim, bypass_gate=decision.urgent)
        return lines

    def drain_ai_pilot_wheel_speech(self, now_sim: float) -> list[str]:
        """`"mode_blocked"`'s own spoken line (user's rule: "unable, not
        ready" when the mode is not reachable), edge-triggered on
        `Export.lua`'s own `goal_progress` report so an attempt that stays
        blocked across many polls is announced once, not every poll. Called
        once per poll from `body.py`'s poll loop, after
        `advance_parked_flight_state`/`decide_ai_pilot_wheel` have run
        this poll, same spot `drain_events` is called from."""
        progress = self.parked_flight_state.lua_goal_progress
        if progress != "mode_blocked":
            self._ai_pilot_mode_blocked_spoken = False
            return []
        if self._ai_pilot_mode_blocked_spoken:
            return []
        self._ai_pilot_mode_blocked_spoken = True
        lines = [render_unable("NOT_READY").text]
        self._print(lines, now_sim)
        return lines

    def drain_attack_run(
        self,
        state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: Optic | None = None,
        vertical: bool = True,
        guidance_floor: Optic = UNAIDED_OPTIC,
        sun_elevation_deg: float | None = None,
    ) -> AttackRunState | None:
        """Pulls one tick of attack-run guidance and speaks it, if
        `belief.attack_run.decide` says to -- modelled on
        `logger.decide_optic`'s own `(state_in, ...) -> state_out` shape,
        except the state lives on the *caller*
        (`logger.ConsolePerceptionRunner.attack_run_state`) rather than on
        this class: this method is called with the current state and
        returns its replacement, the same contract `decide` itself has.

        `resolving_optic` is the optic that actually admitted this poll's
        percepts. **Not** the caller's `OpticState.guidance_optic` -- that
        is the ladder's own standing *grant*, which reads `None` through
        ordinary glassing with no guidance request at all, so testing
        against it mis-measures a live binocular look as the naked eye's
        own (narrower) range. User's rule: actual behaviour must measure by
        the optic used. The caller (`body.py`'s poll loop) passes its own
        `runner.optic` -- the same value `body._apply_active_gaze` just
        assigned onto `source.optic` for this poll, i.e. the optic
        `perception.visibility.check_visibility` actually resolved this
        tick's percepts against -- read *after* this same poll's
        `decide_optic` call (`body.py`'s own ordering comment on
        `requested_optic`/`drain_attack_run`), passed straight through to
        `belief.attack_run.decide`'s own `resolving_optic`. `None` (its
        default) for a caller with no optic ladder, read by `decide` as
        `UNAIDED_OPTIC`.

        `vertical` (`[[BL-B67]]`) is passed straight through to `decide`'s
        own keyword of the same name -- `False` for an ATGM run (`body.py`'s
        caller sets it from `runner.atgm_run_state is None`), `True` (the
        default) otherwise.

        `guidance_floor` (`[[BL-B67]]`) is passed straight through to
        `decide`'s own keyword of the same name -- see that docstring for
        why `SIGHT_WIDE_OPTIC` vs. `UNAIDED_OPTIC` (the default) is decided
        at the same granularity as `vertical` above, not narrowed further.

        `sun_elevation_deg` is passed straight through to `decide`'s own
        keyword of the same name -- `None` (the default) means no light
        adjustment. `body.py`'s poll loop passes `runner.light_level_sun_
        elevation_deg`, the same value this poll's own `decide_optic`/
        naked-eye assignment already used.

        **Resolves the target's `belief.groups.Group` and passes it to
        `decide`** -- tier 2's own projection input (`Group.heading_deg`),
        `None` whenever the contact is ungrouped; tier 1 never reads it.

        Called from `_run_crew_text_poll_loop`, immediately before
        `drain_events` -- the caller reads `self.scheduler.busy_until_sim`
        the same way `_print` does, so a deferred guidance line defers the
        scheduler's own candidates rather than the reverse.

        `None` in (not engaged), `None` out -- a true no-op. `state` is
        not `None` only once `engage` has set it, so a selected-but-not-
        engaged target produces no guidance at all.

        **The end condition is handled here** -- if the target's own
        `Contact` no longer resolves (a merge abandoned its id with no
        successor recorded anywhere; `LOST_THRESHOLD_S` retirement does not
        do this, per `belief.contacts.ContactStore`'s "full memory, never
        pruned" posture), guidance has nothing left to guide on. The run
        ends and says so once (`render_lost_contact`) -- silently
        continuing against a vanished target would make the guidance's
        silence a lie -- and the standing task is cancelled too (unlike
        `disengage`, there is no longer a selection left to keep).

        **Paused, not cancelled, while Petrovich is pilot and flying**
        (user's rule: keep the target, continue guidance with o'clock; if
        the player hands over controls, stop guidance):
        `self.current_crew_state().seat == "pilot" and ....has_controls`
        suppresses the print exactly like a scheduler-occupancy
        suppression does -- target, run state and `last_spoken_*` are
        all preserved untouched, and emission resumes the first tick his
        hands are free again."""
        if state is None:
            return state
        target_task = self._active_attack_target_task()
        if target_task is None or target_task.contact_id is None:
            # The standing task is gone (cancelled by `drop target`, or the
            # generic all-kinds `cancel`/`stop` path) -- treat this exactly
            # like the vanished-contact branch below: the run's phase ends
            # and `None` propagates out to `runner.attack_run_state`, which
            # is what `_active_gaze`'s `attack_run_engaged` reads. Returning
            # the unchanged `state` here would leave the gaze claim stuck on
            # after a bare `drop target`, inherited by the next `select
            # target` that never called `engage` at all.
            return None
        contact = self.store.contact(target_task.contact_id)
        if contact is None:
            if self.tasks is not None:
                cancel_task(self.store, self.tasks, target_task.id)
            self._print([render_lost_contact().text], now_sim)
            return None
        group = self.store.group_for_contact(contact.id)
        # Read once, reused below both to pick the station the mask-test
        # gate (inside `decide`) applies and to decide whether to pause
        # emission entirely.
        crew_state = self.current_crew_state()
        station = self.petrovich_station()
        new_state, speech = decide_attack_run(
            state,
            now_sim=now_sim,
            ownship=ownship,
            contact=contact,
            group=group,
            resolving_optic=resolving_optic,
            vertical=vertical,
            guidance_floor=guidance_floor,
            sun_elevation_deg=sun_elevation_deg,
            station=station,
        )
        if speech is None:
            return new_state
        # Pause, not cancel: Petrovich is pilot and flying, so his hands
        # (and the overlay's own alignment) are busy; the run's target and
        # state are kept exactly as this tick's own `new_state`/`state`
        # split already preserves for a scheduler-occupancy suppression
        # immediately below, not ended. Reusing that same "revert to
        # `state`, not `new_state`" branch means the comparison baseline
        # never moves while suppressed, so the first tick after his hands
        # are free again recomputes fresh rather than replaying a stale
        # remembered line.
        pilot_hands_busy = crew_state.seat == "pilot" and crew_state.has_controls
        if now_sim >= self.scheduler.busy_until_sim and not pilot_hands_busy:
            self._print(
                [speech.text],
                now_sim,
                attack_run_fields={
                    "attack_run_target_contact_id": contact.id,
                    "attack_run_tier": new_state.last_spoken_tier,
                    # `current_azimuth_deg`/`current_elevation_deg` are
                    # updated every tick regardless of emit, so they always
                    # read "this tick's" angles, which is exactly the tick
                    # that produced `speech.text` here.
                    "attack_run_azimuth_deg": new_state.current_azimuth_deg,
                    "attack_run_elevation_deg": new_state.current_elevation_deg,
                },
                # Attack-run steering lines set the referent like every
                # other line, not exempted.
                mentions=[Mention(kind="contact", id=contact.id, t_sim=now_sim)],
            )
            return new_state
        # Occupancy suppressed the print: `new_state` already has
        # `last_spoken_*` updated by `decide()` as if the line had been
        # spoken, which would make `_should_emit` hold its baseline against
        # a line nobody heard. Carry the *previous* `state` forward instead,
        # so the same change is re-offered on the next tick the channel is
        # free -- dropped, not queued (the reply lane does not defer; only
        # the push path does), and safe to drop because the baseline not
        # having moved means the next evaluation re-fires immediately once
        # the geometry (or the now-unchanged comparison) says to.
        return state

    def drain_atgm_run_speech(
        self,
        speech: tuple[OutgoingSpeech, ...],
        now_sim: float,
        contact_id: str,
    ) -> None:
        """Speaks `belief.atgm_run.decide`'s own returned `speech` tuple,
        in order -- `body.py`'s poll loop is the only caller, right beside
        `drain_attack_run`: `say` is not an action in `atgm_run`; the poll
        loop executes `fire`/`select_station` through `effector_engine` and
        `say` through the `CrewConsole._print`/scheduler path.

        **Does not gate on `self.scheduler.busy_until_sim`** the way
        `drain_attack_run` does -- that gate exists so a *dropped* guidance
        line can be safely re-offered next tick (the state it would have
        updated is rolled back when the gate holds). The ATGM run's own
        speech is a one-shot narration of a state transition that has
        *already happened* (a launch, an impact, a range call) -- there is
        nothing to re-offer next tick, and dropping it would mean "Impact."
        or a launch line is sometimes silently never spoken. `_print`
        itself still sequences multiple lines correctly (module docstring on
        why `speech` can carry two lines in one poll)."""
        if not speech:
            return
        self._print(
            [line.text for line in speech],
            now_sim,
            mentions=[Mention(kind="contact", id=contact_id, t_sim=now_sim)],
        )

    def drain_where_is_it(
        self,
        attack_run_state: AttackRunState | None,
        now_sim: float,
        ownship: OwnshipState,
        *,
        resolving_optic: Optic | None = None,
    ) -> list[str]:
        """Speaks "where is it?"'s answer -- called from `body.py`'s poll
        loop right beside `drain_attack_run`, consuming
        `self.where_is_it_requested` the same way the other one-shot
        signals are consumed (read, act, set back to `False`).

        **The gate is "is a target selected," not "is a run engaged."**
        `attack_run_state is None` (disengaged, or never engaged) does not
        refuse on its own -- the user's own words, *"if target is set, then
        answer. If no target ... then say 'No target'"*. An engaged run's
        own per-contact memory (held-terrain flag, remembered tier-2
        altitude) is reused when present; an unengaged query gets a
        throwaway, memoryless `AttackRunState`, the same fail-open posture a
        brand-new `engage` would start from. **Answering never engages or
        alters the run** -- the throwaway instance (when constructed) is
        discarded immediately after this call, never stored anywhere, and
        `attack_run.query` itself never writes `state` either way.

        A pronoun ("it"/"that") resolves through `_resolve_referent_target`
        rather than unconditionally through `_active_attack_target_task` --
        `self.where_is_it_slots` (set by `_handle_where_is_it`) carries
        whether this dispatch heard one. The resolved contact speaks the
        run-guidance phrase below *when it happens to be the current attack
        target* (the pilot's own worked example: "where is it" during a run
        means the target unless something else was mentioned more
        recently); any other resolved contact gets the plain positional
        answer (`render_contact_report`, "<o'clock> <distance> <world
        ref>") instead. A bare "where is target" (no pronoun,
        `where_is_it_slots is None`) binds to the attack target
        unconditionally."""
        slots = self.where_is_it_slots
        referent = bool(slots.get("referent")) if slots is not None else False
        target_task = self._active_attack_target_task()
        active_attack_target_id = (
            target_task.contact_id if target_task is not None else None
        )
        if referent:
            descriptor = slots.get("descriptor") if slots is not None else None
            clock = slots.get("clock") if slots is not None else None
            if not isinstance(descriptor, str):
                descriptor = None
            if not isinstance(clock, int):
                clock = None
            contact_id, no_match_lines = self._resolve_referent_target(
                now_sim, descriptor=descriptor, clock=clock
            )
            if contact_id is None:
                self._print(no_match_lines, now_sim)
                return no_match_lines
        else:
            if active_attack_target_id is None:
                lines = [render_no_target().text]
                self._print(lines, now_sim)
                return lines
            contact_id = active_attack_target_id

        contact = self.store.contact(contact_id)
        if contact is None:
            lines = [render_lost_contact().text]
            self._print(lines, now_sim)
            return lines

        mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]
        if contact_id == active_attack_target_id:
            group = self.store.group_for_contact(contact.id)
            state = (
                attack_run_state
                if attack_run_state is not None
                else AttackRunState(last_contact_id=contact.id)
            )
            speech = query_attack_run(
                state,
                now_sim=now_sim,
                ownship=ownship,
                contact=contact,
                group=group,
                resolving_optic=resolving_optic,
                # Same station derivation `drain_attack_run` uses, so
                # "where is it?" answers the mask test consistently with the
                # standing run's own guidance.
                station=self.petrovich_station(),
            )
            lines = [speech.text]
        else:
            # The plain positional answer for a referent that is not (or
            # is no longer) the current attack target --
            # `render_contact_report`'s own line already carries that
            # shape, reused rather than invented. `describe_contact`/
            # `render_contact_report` answer from belief regardless of
            # certainty -- only a `contact_id` that no longer exists in the
            # store at all fails, and that was already checked above.
            report_speech = render_contact_report(
                self.store, contact_id, now_sim, self.enrichment
            )
            if report_speech is None:
                lines = [render_lost_contact().text]
                self._print(lines, now_sim)
                return lines
            lines = [report_speech.text]
        self._print(lines, now_sim, mentions=mentions)
        return lines

    def _point_slots_label(self, slots: dict[str, int | str]) -> str:
        """The spoken place name for `point`'s already-resolved `where`
        slot, rendered the same way the sector/clock/bearing labels are
        elsewhere. Exactly one of `relative`/`clock`/`sector` is present --
        `command_matcher._where_slot_count`'s own guard already rejected a
        transcript naming more than one before this is ever reached."""
        relative = slots.get("relative")
        if isinstance(relative, str):
            return _RELATIVE_SCAN_LABELS[cast(RelativeSector, relative)]
        clock = slots.get("clock")
        if isinstance(clock, int):
            return f"{_CLOCK_REPORT_LABELS[clock]} o'clock"
        sector_word = slots.get("sector")
        if isinstance(sector_word, str):
            return _SECTOR_SCAN_LABELS[_SECTOR_FOR_WORD[sector_word]]
        raise AssertionError("_point_slots_label called with no where slot")

    def _start_point(
        self,
        slots: dict[str, int | str],
        now_sim: float,
        correlation_id: str | None = None,
    ) -> list[str]:
        """Dispatches an already-OBSERV-gated `look <where>`. Called either
        immediately (`_handle_point`, OBSERV already on) or from
        `drain_pending_point_request` once a deferred request's wait
        clears; the two paths must produce an identical result, which this
        single function call-site guarantees by construction.

        **Which branch runs differs by which `where`-slot fired.**
        `relative` reuses the commanded-sector dispatch (`_handle_scan`,
        exactly `scan left`'s own task registration) with the point-style
        readback substituted in; `clock`/`sector` (compass) starts the
        bounded search via `point_request_transition` instead (no
        `ScanPlan`/task at all -- the wedge is carried on `OpticState.
        bounded_look`, applied by `body.py`)."""
        label = self._point_slots_label(slots)
        readback_text = render_point_readback(label).text
        relative = slots.get("relative")
        if isinstance(relative, str):
            return self._handle_scan(
                now_sim,
                relative_sector=cast(RelativeSector, relative),
                sector_label=label,
                readback_text=readback_text,
            )
        clock = slots.get("clock")
        sector_word = slots.get("sector")
        if isinstance(clock, int):
            # No heading needed -- the o'clock wedge is already
            # body-relative by construction.
            center_deg, half_width_deg = clock_wedge_body_relative(clock)
        elif isinstance(sector_word, str):
            if self.enrichment is None:
                return ["no world-model connection configured"]
            absolute_bearing_deg = _SECTOR_CENTER_DEG[_SECTOR_FOR_WORD[sector_word]]
            center_deg, half_width_deg = compass_wedge_body_relative(
                absolute_bearing_deg, self.enrichment.ownship.heading_true_deg
            )
        else:
            return [render_say_again().text]
        distance_km = slots.get("distance_km")
        if isinstance(distance_km, int):
            # A stated distance narrows the search to a band around it
            # instead of the wedge's own full near-to-far reach.
            near_m = max((distance_km - POINT_DISTANCE_BAND_HALF_KM) * 1000.0, 0.0)
            far_m = (distance_km + POINT_DISTANCE_BAND_HALF_KM) * 1000.0
        else:
            near_m, far_m = _POINT_NEAR_M, _POINT_FAR_M
        self.point_request_transition = BoundedSightLook(
            center_azimuth_deg=center_deg,
            half_width_deg=half_width_deg,
            near_m=near_m,
            far_m=far_m,
            label=label,
        )
        return [readback_text]

    def _handle_point(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`look`/`sight`/`what is [at] <where>` -- the explicit 9K113
        request. `slots` `None` means the point-slot branch anchored a verb
        but resolved no `where`/`distance_km` slot at all
        (`command_matcher.py`'s own "say again" shape for an unresolved
        slotted token) -- not produced by `match_transcript` (it only ever
        returns `token="point"` alongside a non-`None` `slots`), handled
        anyway for the same defensive reason every other slotted handler
        checks it.

        **Attack-run refusal, checked first**: the sight is already
        committed to the run's own target, and nothing a `look` could ask
        for would be allowed to displace it -- `optic_policy._apply_
        guidance` would silently override it the very next poll even if
        queued, so this refuses outright rather than accepting a request
        that could never take effect.

        **OBSERV gating** (OBSERV on only on pilot command): an explicit
        `look` is itself the pilot's own OBSERV-on decision, so OBSERV
        on and aligned dispatches immediately, OBSERV on and still aligning
        queues the look behind "stand by"; OBSERV off asks via the confirm
        band (`PendingConfirmation.observ_request`, see `handle_transcript`'s
        own affirm branch) rather than refusing.

        **Seat-gated first** (user's rule: any 9K113-related command from
        the wrong seat answers "unable") -- the 9K113 is unreachable
        outside the copilot seat, checked ahead of every other refusal here
        since none of them would even be the real reason."""
        if self.lacks(EQUIPMENT_9K113):
            return [render_unable("NO_EQUIPMENT").text]
        if self.current_crew_state().seat != "copilot":
            return [render_unable("PILOT_SEAT").text]
        if self.attack_run_engaged:
            return [render_unable("ATTACK_RUN_ENGAGED").text]
        if slots is None:
            return [render_say_again().text]
        if self.sight_phase_is_sighting and self.sight_aligned:
            return self._start_point(slots, now_sim, correlation_id=correlation_id)
        if self.sight_phase_is_sighting:
            # OBSERV on, gyros still aligning: sweeping now would look blind.
            # Accepted, not yet acting -- "stand by" (`[[BL-B134]]`);
            # `drain_pending_point_request` starts it on alignment.
            self.pending_point_request = PendingPointRequest(
                slots=slots, requested_sim=now_sim
            )
            return [render_stand_by().text]
        self._pending_confirmation = PendingConfirmation(
            token=None,
            description="need observ",
            pending_since_sim=now_sim,
            observ_request=slots,
        )
        self._confirmation_expired_sim = None
        return [render_confirm_request("need observ").text]

    def scan_relative(self, direction: str, now_sim: float) -> dict[str, object]:
        """Start a sector scan from speech or a trigger, without speaking."""
        if direction not in _RELATIVE_SCAN_LABELS:
            raise ValueError("invalid scan direction")
        return self._rule_scan(now_sim, relative=direction)

    def scan_sector(self, word: str, now_sim: float) -> dict[str, object]:
        if word not in _SECTOR_FOR_WORD:
            raise ValueError("invalid compass direction")
        return self._rule_scan(now_sim, sector=_SECTOR_FOR_WORD[word])

    def scan_bearing(self, degrees: int, now_sim: float) -> dict[str, object]:
        return self._rule_scan(now_sim, sector=_nearest_sector(degrees))

    def _rule_scan(
        self,
        now_sim: float,
        *,
        relative: RelativeSector | None = None,
        sector: Sector | None = None,
        clock: int | None = None,
        boresight: bool = False,
    ) -> dict[str, object]:
        if clock is not None and clock not in _CLOCK_REPORT_LABELS:
            raise ValueError("invalid scan clock")
        self._pending_boresight_target = None
        if self.on_ground:
            return {"ok": False, "reason": "ON_GROUND"}
        self.point_request_transition = "clear"
        self.pending_point_request = None
        if self.enrichment is None:
            return {"ok": False, "reason": "NO_WORLD_MODEL"}
        if self.tasks is None:
            return {"ok": False, "reason": "NO_TASK_STORE"}
        label = _SECTOR_SCAN_LABELS[sector] if sector is not None else ""
        self._handle_scan(
            now_sim,
            sector=sector,
            relative_sector=relative,
            relative_clock_hour=clock,
            reason=BORESIGHT_SCAN_REASON if boresight else _SCAN_COMMAND_REASON,
            sector_label=label,
            readback_text="",
        )
        return {"ok": True, "direction": label}

    def report_contacts(
        self, now_sim: float, slots: dict[str, int | str]
    ) -> dict[str, object]:
        correlation_id = (
            self.rule_speech_context[1] if self.rule_speech_context else None
        )
        degrees = slots.get("bearing_degrees")
        if isinstance(degrees, int):
            lines = self._handle_report(
                now_sim, sector=_nearest_sector(degrees), correlation_id=correlation_id
            )
        else:
            lines = self._handle_slotted_report(
                now_sim, slots, correlation_id=correlation_id
            )
        # One summary utterance, or none when the scheduler deferred it.
        return {"ok": True, "text": lines[0] if lines else None}

    def scan_point(
        self, point: GeoPosition, radius_m: float, now_sim: float
    ) -> dict[str, object]:
        """`point.scan` rule action -- naked eye and binoculars: register a
        standing `scan_point` task (`belief.tools.scan_point_task`). The
        eye stares at `point`; with nothing worth a closer look the
        binoculars sweep `point` +- `radius_m` across and along the line
        of sight (`body._active_gaze`/`_search_sweep`). Ends on cancel or
        a newer scan command. Returns an action result (`{"ok",
        "reason"}`), never a readback -- the rule speaks its own.
        `point` must come from the pilot or Petrovich's belief, never DCS
        truth.

        Behaves like every voice scan command:

        - **On the ground: `ON_GROUND`**, no task (the
          `_LOOK_COMMAND_TOKENS` gate in `handle_command` -- perception is
          not running, so the task could not be fulfilled).
        - **Stops a running 9K113 bounded look** (`look two o'clock`, or
          `point.sight`), the same `point_request_transition = "clear"`
          every `_POINT_LOOK_SUPERSEDING_TOKENS` member sets. So a rule
          wanting both calls `point.scan` *first*, then `point.sight` --
          the sight's own start then lands after this clear and wins, the
          same "clear then start" a second `look` already relies on."""
        if self.on_ground:
            return {"ok": False, "reason": "ON_GROUND"}
        if self.tasks is None:
            return {"ok": False, "reason": "NOT_READY"}
        try:
            task = scan_point_task(self.tasks, point, radius_m, now_sim)
        except ValueError:
            return {"ok": False, "reason": None}
        self.point_request_transition = "clear"
        self.pending_point_request = None
        return {"ok": True, "reason": None, "task_id": task.id}

    def scan_line(
        self,
        start: GeoPosition | None,
        end: GeoPosition,
        half_width_m: float,
        now_sim: float,
    ) -> dict[str, object]:
        """`point.scan_line`/`point.scan_from_here` rule actions -- a line
        scan (`belief.tools.scan_line_task`; `start=None` starts at
        ownship). Same gates and 9K113-look clearing as `scan_point`."""
        if self.on_ground:
            return {"ok": False, "reason": "ON_GROUND"}
        if self.tasks is None:
            return {"ok": False, "reason": "NOT_READY"}
        try:
            task = scan_line_task(self.tasks, start, end, half_width_m, now_sim)
        except ValueError:
            return {"ok": False, "reason": None}
        self.point_request_transition = "clear"
        self.pending_point_request = None
        return {"ok": True, "reason": None, "task_id": task.id}

    def look_at_point(
        self,
        point: GeoPosition,
        radius_m: float,
        label: str = "point",
    ) -> dict[str, object]:
        """`point.sight` rule action -- point the 9K113 at a ground box,
        `point` +- `radius_m` across and along the line of sight, as a
        bounded sight look: the same `BoundedSightLook` a `look <where>`
        starts (`_start_point`), `POINT_SWEEP_COUNT` sweeps then
        "<label>, clear.", with the `point`/`radius_m` option set so
        `body._sight_point_sweep` rebuilds the box from the current pose
        every poll. Returns an action result (`{"ok", "reason"}`), never
        a readback -- the rule speaks its own.

        Same refusals as `_handle_point`, in the same order (seat, attack
        run). **OBSERV must already be on** (`GUIDANCE_NOT_READY`
        otherwise): a point cannot ride the voice confirm band's
        `observ_request` slots, so there is no "need observ, confirm?"
        here. A non-finite/non-positive `radius_m` or non-finite `point`
        fails with no reason. `point` must come from the pilot or
        Petrovich's belief, never DCS truth."""
        if not (math.isfinite(radius_m) and radius_m > 0.0) or not all(
            math.isfinite(v) for v in (point.x, point.z, point.alt_m)
        ):
            return {"ok": False, "reason": None}
        if self.lacks(EQUIPMENT_9K113):
            return {"ok": False, "reason": "NO_EQUIPMENT"}
        if self.current_crew_state().seat != "copilot":
            return {"ok": False, "reason": "PILOT_SEAT"}
        if self.attack_run_engaged:
            return {"ok": False, "reason": "ATTACK_RUN_ENGAGED"}
        if not self.sight_phase_is_sighting:
            return {"ok": False, "reason": "GUIDANCE_NOT_READY"}
        if self.enrichment is not None:
            ownship = self.enrichment.ownship
            box = scan_point_box(
                GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m),
                point,
                radius_m,
                ownship.heading_true_deg,
            )
            center_deg, half_width_deg = box.center_azimuth_deg, box.half_width_deg
            near_m, far_m = box.near_m, box.far_m
        else:
            # Recomputed from the live pose every poll regardless
            # (`BoundedSightLook.point`) -- these only describe the box
            # as of the request, and there is no pose to describe it from.
            center_deg = half_width_deg = near_m = far_m = 0.0
        self.point_request_transition = BoundedSightLook(
            center_azimuth_deg=center_deg,
            half_width_deg=half_width_deg,
            near_m=near_m,
            far_m=far_m,
            label=label,
            point=point,
            radius_m=radius_m,
        )
        return {"ok": True, "reason": None}

    def drain_pending_point_request(self, now_sim: float) -> list[str]:
        """Drains a `look <where>` deferred while OBSERV was off and now
        confirmed on -- called once per poll from `body.py`, alongside
        `drain_events`/`drain_pending_positional_replies`/`drain_brain`.

        Waits for *both* `sight_ready` (the power-up lamp -- already
        checked synchronously at `_handle_observ_on`, before OBSERV is
        even allowed to transition, so by the time a request is queued
        this is normally already `True`) **and** `sight_phase_is_sighting`
        (`decide()`'s own phase cycle catching up to `home_phase`, the one
        poll of lag genuinely still outstanding). `POINT_READY_TIMEOUT_S`
        is the backstop against something else intervening (e.g. a
        violated `sight_steady` forcing OBSERV back off) between the
        affirm and the next phase boundary."""
        if self.refused or self.pending_point_request is None:
            return []
        if self.attack_run_engaged:
            # An attack run owns the sight; the waiting look is dropped
            # silently, as `_handle_point` refuses one.
            self.pending_point_request = None
            return []
        if not (
            self.sight_ready and self.sight_phase_is_sighting and self.sight_aligned
        ):
            pending = self.pending_point_request
            if now_sim - pending.requested_sim > POINT_READY_TIMEOUT_S:
                self.pending_point_request = None
                lines = [render_unable("GUIDANCE_NOT_READY").text]
                self._print(lines, now_sim)
                return lines
            return []
        pending = self.pending_point_request
        self.pending_point_request = None
        lines = self._start_point(pending.slots, now_sim)
        self._print(lines, now_sim)
        return lines

    def drain_boresight_target(self, now_sim: float) -> list[str]:
        """The per-poll half of a scan-first
        "target boresight" (`body.py` calls this beside
        `drain_pending_point_request`). Each poll re-runs the
        known-in-box choice against the *current* nose position: the
        first hit selects exactly as an immediate "target boresight"
        would (target ranking, question included); expiry with no
        hit speaks "Unable, nothing on the nose." once. An engaged
        attack run drops the intent silently -- the run owns the
        target by then."""
        pending = self._pending_boresight_target
        if pending is None or self.refused:
            return []
        if self.attack_run_engaged:
            self._pending_boresight_target = None
            return []
        if now_sim > pending.expires_sim:
            self._pending_boresight_target = None
            lines = [render_unable("BORESIGHT_CLEAR").text]
            self._print(lines, now_sim)
            return lines
        if self.enrichment is None or self.tasks is None:
            return []
        # Cheap pre-check: the choice's
        # candidates are a subset of the store's contacts, so with
        # nothing believed inside the box at all the outcome is
        # certainly None -- skip the full scope/enrichment rebuild
        # this poll. Identical outcomes, by subset.
        if not any(
            contact_in_boresight_box(self.enrichment.ownship, c.last_position)
            for c in self.store.contacts
        ):
            return []
        outcome, _no_match_lines = self._choose_attack_target(
            now_sim, pending.descriptor, None, None, None, None, boresight=True
        )
        if outcome is None:
            return []
        self._pending_boresight_target = None
        if isinstance(outcome, Choice):
            lines = self._ask_target_choice(now_sim, outcome, pending.descriptor, None)
            choice = self._pending_target_choice
            if choice is not None:
                self._print(lines, now_sim, target_choice=choice)
                self._pending_target_choice = replace(
                    choice, expires_sim=self._repair_expiry()
                )
            return lines
        lines = self._select_contact(
            now_sim, outcome.contact_id, pending.descriptor, None
        )
        self._print(lines, now_sim)
        return lines

    def drain_pending_point_clear(self, now_sim: float) -> list[str]:
        """Speaks a bounded `look`'s "<where> clear." once `body.py` sets
        `pending_point_clear` from `OpticState.point_clear_label` -- called
        once per poll alongside `drain_pending_point_request`. Reuses
        `render_clear` verbatim, the same "<direction>, clear." the
        `report` family already speaks for an empty answer -- not a new
        wording."""
        if self.refused or self.pending_point_clear is None:
            return []
        label = self.pending_point_clear
        self.pending_point_clear = None
        lines = [render_clear(label).text]
        self._print(lines, now_sim)
        return lines

    def _handle_scan(
        self,
        now_sim: float,
        *,
        sector_label: str,
        sector: Sector | None = None,
        relative_sector: RelativeSector | None = None,
        relative_clock_hour: int | None = None,
        readback_text: str | None = None,
        reason: str = _SCAN_COMMAND_REASON,
    ) -> list[str]:
        """Registers a real `belief.tasks.PendingIntent` via `belief.tools.
        scan_area`, with `center`/`radius_m`/`reason` all fixed (ownship's
        own position, `None` (unbounded), `_SCAN_COMMAND_REASON`) rather than
        player-supplied, since an F10 button carries no bearing/range/
        free-text the way a typed `scan-area` command does. `radius_m=None`
        is deliberate, not a missing value: a sector scan gets everything
        visible within its wedge -- the area's own `radius_m` field
        documents the reasoning in full. At most one of `sector`/
        `relative_sector`/`relative_clock_hour` is set by the caller
        (`handle_command`'s lookup tables), never more than one --
        `scan_area`/`ContactStore.add_area` would raise `ValueError` if they
        were. The newest such task steers the naked-eye/binocular gaze
        (`body._active_gaze`).

        **Fires no DCS effector, deliberately.** `aircraft_client.
        trigger_petrovich_search` drives DCS Petrovich's **9K113 sight**,
        which the project glossary assigns to a different verb (`docs/
        concept/state-transitions.jpg`): *Scan = visual scan for targets*,
        *Observ = scan with 9K113*. Scan is this project's own
        naked-eye/binocular perception (`perception.naked_eye_source`), not
        the AI wheel.

        Requires both `self.enrichment` (for ownship's position) and
        `self.tasks` (to register the task) -- returns a plain one-line
        message without raising when either is unset, the same graceful-
        degradation shape `_handle_watch_nearest` follows for a missing
        `enrichment`.

        **`readback_text`** overrides `render_scan_readback`'s own
        "Scanning <where>." wording -- `_start_point`'s own `relative`-slot
        reuse of this method's task registration, which needs the
        point-style "<Where>." readback instead (`look` is its own verb, not
        a `scan` synonym). `None` keeps the scan readback."""
        if self.enrichment is None:
            return ["no world-model connection configured"]
        if self.tasks is None:
            return ["no task store configured"]
        ownship = self.enrichment.ownship
        center = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
        # The returned `PendingIntent` is deliberately not bound: the task
        # exists so `cancel_task` has something to cancel and `TaskStore.
        # tick` can complete it, and the readback names the sector rather
        # than the task, so nothing here reads it back.
        scan_area(
            self.store,
            self.tasks,
            center,
            None,
            reason,
            now_sim,
            sector=sector,
            relative_sector=relative_sector,
            relative_clock_hour=relative_clock_hour,
        )
        if readback_text is not None:
            return [readback_text]
        return [render_scan_readback(sector_label).text]

    def _handle_scan_boresight(self, now_sim: float) -> list[str]:
        """Scan boresight -- a standing scan of the
        pilot's HUD box: the 12 o'clock leg for the naked eye,
        plus `body._active_gaze`'s boresight search box for the
        binoculars (and the 9K113, only where it is already sighting --
        the sight's own sweep machinery reads that same box and never
        turns OBSERV on for a scan). Registered as a `scan_area` task
        with clock hour 12 and `BORESIGHT_SCAN_REASON`, so "cancel
        scan" and newer-scan supersession work through the existing
        machinery unchanged; `body.py` keys the box off the reason."""
        return self._handle_scan(
            now_sim,
            relative_clock_hour=12,
            sector_label="boresight",
            reason=BORESIGHT_SCAN_REASON,
        )

    def _handle_slotted_report(
        self,
        now_sim: float,
        slots: dict[str, int | str] | None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`report|describe [<what>] [<where>] [<how far>]` -- the slotted
        crew query's one dispatch branch. Reads the slots audio-adapter
        parsed and calls `_handle_report`; the answer itself is that
        method's job.

        **Every slot is validated, and an unrecognised value is dropped
        rather than refused.** Slots arrive as JSON over the HTTP seam, so
        nothing here can assume a well-formed value -- the same
        graceful-degradation posture `bearing_degrees` takes in
        `handle_command`, and the honest failure for a query is a wider
        answer, never silence. Mutual exclusion between the three *where*
        slots is audio-adapter's (it returns a detected recognition error
        before body-layer ever sees the token), so this side only has to
        pick one if a non-adapter caller sends two: the order below is
        clock, then sector, then relative, matching the user's *where*
        precedence ("typically clock hand").

        Each slot is validated against the table that owns its values on
        this side -- `_FOLLOW_DESCRIPTOR_OP_CLASSES` (plus `"group"`, which
        is not a classification), `_CLOCK_REPORT_LABELS`' forward hours,
        `_SECTOR_FOR_WORD`, `RELATIVE_SECTORS`, `_REPORT_BAND_BOUNDS_M` --
        so a drift across the seam drops a slot and widens the answer
        rather than raising mid-query."""
        descriptor: str | None = None
        clock: int | None = None
        sector: Sector | None = None
        relative: RelativeSector | None = None
        band: str | None = None
        if slots is not None:
            raw_descriptor = slots.get("descriptor")
            if isinstance(raw_descriptor, str) and (
                raw_descriptor in _FOLLOW_DESCRIPTOR_OP_CLASSES
                or raw_descriptor == "group"
            ):
                descriptor = raw_descriptor
            raw_clock = slots.get("clock")
            if isinstance(raw_clock, int) and raw_clock in _CLOCK_REPORT_LABELS:
                clock = raw_clock
            raw_sector = slots.get("sector")
            if isinstance(raw_sector, str):
                sector = _SECTOR_FOR_WORD.get(raw_sector)
            raw_relative = slots.get("relative")
            if isinstance(raw_relative, str) and raw_relative in RELATIVE_SECTORS:
                # No `cast` needed and `mypy --strict` rejects one as
                # redundant: a membership test against a tuple of
                # `Literal`s narrows `str` to `RelativeSector` on its own.
                relative = raw_relative
            raw_band = slots.get("band")
            if isinstance(raw_band, str) and raw_band in _REPORT_BAND_BOUNDS_M:
                band = raw_band
        return self._handle_report(
            now_sim,
            clock=clock,
            sector=sector,
            descriptor=descriptor,
            relative=relative,
            band=band,
            correlation_id=correlation_id,
        )

    def _handle_launch(self) -> list[str]:
        """ "launch" presses Fire Shturm (`_LAUNCH_DEVICE`/`_LAUNCH_CMD`, no
        clickable element, no arg) for `_LAUNCH_PRESS_S`, then releases.
        Press/sleep/release runs on a daemon thread so the caller's thread
        never blocks; the release is sent in a `finally` so a failed or
        interrupted hold never leaves the button down. Not an
        effector-sequence row. A required command, not a probe: only the
        copilot can press launch outside ED's own AI.

        **Seat-gated** -- the pilot seat cannot press Fire Shturm either,
        same bare "Unable." every other 9K113-family command answers from
        there."""
        if self.lacks(EQUIPMENT_9K113):
            return [render_unable("NO_EQUIPMENT").text]
        if self.current_crew_state().seat != "copilot":
            return [render_unable("PILOT_SEAT").text]
        client = self.aircraft_client
        if client is None:
            return ["Unable, no aircraft link."]

        def press() -> None:
            try:
                client.write_cockpit_switch(_LAUNCH_DEVICE, _LAUNCH_CMD, 1.0)
                time.sleep(_LAUNCH_PRESS_S)
            except Exception:
                logger.warning("launch press failed", exc_info=True)
            finally:
                try:
                    client.write_cockpit_switch(_LAUNCH_DEVICE, _LAUNCH_CMD, 0.0)
                except Exception:
                    logger.warning("launch release failed", exc_info=True)

        threading.Thread(target=press, name="launch-press", daemon=True).start()
        return ["Launching."]

    def _handle_report(
        self,
        now_sim: float,
        *,
        clock: int | None = None,
        sector: Sector | None = None,
        descriptor: str | None = None,
        relative: RelativeSector | None = None,
        band: str | None = None,
        correlation_id: str | None = None,
    ) -> list[str]:
        """`report_all`/`report_clock_<p>`/`report_bearing_<compass>`/
        `report_bearing_deg` (the last reduced to `sector` by
        `report_contacts` before this is ever called), and the slotted
        `report|describe [<what>] [<where>] [<how far>]` query via
        `_handle_slotted_report` -- **a read of current belief and nothing
        else.** No `AttentionArea`, no `PendingIntent`, no gaze change, no
        `aircraft_client` call -- "report is always about current belief.
        Scan tells to go look" (user's rule). At most one of
        `clock`/`sector`/`relative` is set (all three answer *where*); none
        set and no other slot means `report_all`.

        **The three slot filters**, each reusing a table or bound that
        already existed:

        - `descriptor` -- the shared `descriptor_verdict`. **An
          unclassified contact is included**, which is the same judgement
          `_descriptor_score` already records: he is pointing at a thing
          he *believes* is armour, and matching it is right. Only a
          positively-wrong known class is excluded.
        - `relative` -- `perception.gaze.SECTOR_WEDGE_DEG`, imported
          directly from that module (there is no `belief.attention`
          re-export to go looking for). It is the public alias bound to
          the *same object* as the private
          `_RELATIVE_SECTOR_WEDGE_DEG` that
          `attention.project_relative_area` reads, so `report left` and
          `scan left` agree on what "left" means by construction --
          identity, not two tables kept in step.
        - `band` -- `_REPORT_BAND_BOUNDS_M` against `relative_now
          ["range_m"]`, which `relative_geometry` already returns.

        **The clock filter is a span, not an equality**: +/-
        `callouts.CALLOUT_GROUP_CLOCK_SPAN_HOURS`, which is already
        documented as *"two reports whose clock positions are this close
        read as the same direction to a listener"* -- the project's
        existing answer to this exact question, so there is no second
        constant. A pilot saying "two o'clock" means *around* two, and the
        summary answer speaks a bearing *span*.

        **`contacts._callout_may_speak` is deliberately NOT applied here.**
        That gate belongs to the *push* path; applying it to a *pull* would
        answer "nothing there" about a contact Petrovich genuinely believes
        in, just because the aircraft has since turned away. Belief is
        already perception-bounded, so presence claims are safe regardless
        of where he is currently looking. The honest shape is **report it,
        qualified** ("last I saw"), never **withhold it**.

        **Source of facts, in order**: `belief.tools.get_contacts`, then
        drop `certainty == "lost"` (contacts are never pruned, so without
        this a report grows monotonically over a sortie -- `"estimated"`
        stays, since a remembered contact is still belief), then drop
        anything with no `relative_now` (no `self.enrichment` -> the whole
        family answers the same graceful-degradation line `_handle_scan`
        uses), then the family filter, then group+render.

        **The rear-hemisphere carve-out applies only to `sector`.** The
        clock family is safe by construction (`_CLOCK_REPORT_TOKENS` only
        names the eight-to-four forward hemisphere, same as
        `audio_adapter.vocabulary.FORWARD_CLOCK_POSITIONS` and for the
        identical reason) -- `report_all` never claims a direction at all.
        A `sector` request asks about an absolute compass direction that
        may sit behind the aircraft; answering "clear" there would claim a
        look the cockpit mask makes physically impossible, so an empty
        result for a rear-hemisphere `sector` speaks `render_no_view`
        instead of `render_clear`. A contact that *is* believed to sit
        there is still reported normally -- belief survives the aircraft
        turning away; only the *absence* claim is withheld.

        **Group+render** resolves each in-scope contact's
        `belief.groups.Group` first, so a pushed callout and a pulled
        "report" describe one group identically; contacts with no group go
        through `group_facts`/`render_group_report` report-space bucketing.

        **Deferred as a whole, not merely re-rendered**: unlike the
        target-keyed commands above, a report resolves nothing at command
        time to hold onto -- it is a pure read, so there is nothing *to*
        make unconditional-and-immediate the way a selection is. When the
        channel is modeled busy, the whole scope-and-render below simply
        runs again at the later tick's own `now_sim`, via
        `_speak_or_defer`."""
        if self.enrichment is None:
            return ["no world-model connection configured"]

        # Mutated by `_render` below when it actually runs, not filled
        # here: this report is "deferred as a whole," so the in-scope set
        # (and therefore the mention batch) can only be known at the tick
        # it is actually spoken, same as `facts_list` itself.
        # `_speak_or_defer` reads this same list object back, after
        # `_render` has populated it, whether that happens immediately
        # (this call) or later (`drain_pending_positional_replies`) -- see
        # that method's own docstring for why a mutable container, rather
        # than a second return value, is what makes that work without
        # changing every other caller's contract.
        mentions: list[Mention] = []

        def _render(render_now_sim: float) -> list[str]:
            # `self.enrichment` is re-checked here, not only above: this
            # closure may run on a later poll than the one that validated
            # it, and the crew session's own loud-refusal mode
            # (`[[BL-15]]`) can null it out in between -- `_report_scope`'s
            # own `assert self.enrichment is not None` would otherwise fire
            # on a state this method's caller never actually saw.
            if self.enrichment is None:
                return ["no world-model connection configured"]
            scope = self._report_scope(
                render_now_sim,
                clock=clock,
                sector=sector,
                descriptor=descriptor,
                relative=relative,
                band=band,
            )
            facts_list = scope.facts

            if not facts_list:
                if scope.rear_hemisphere:
                    assert scope.direction_label is not None
                    return [render_no_view(scope.direction_label).text]
                return [render_clear(scope.direction_label).text]

            # Every line sets the referent -- the whole in-scope batch, one
            # `_print` call, so the recorded order matches speaking order by
            # construction (`_print`'s own docstring).
            mentions.extend(
                Mention(kind="contact", id=cast(str, facts["id"]), t_sim=render_now_sim)
                for facts in facts_list
            )

            # The answer is one summary utterance, not the per-group
            # enumeration (user: *"B. I can also look myself, so a summary
            # is good, I then know where and what to look for."*).
            #
            # **`_render_report_lines` and `render_report`/
            # `REPORT_MAX_GROUPS` stay in place, unused by this path,
            # deliberately**: if the summary reads too thin in the air,
            # reverting is this one call site. Do not delete them.
            #
            # **But a revert is not free**: swapping back to
            # `_render_report_lines` reintroduces the group-roster leak --
            # a *filtered* query whose scope catches one member of a
            # cohered group speaks that group's out-of-scope members too,
            # because `render_group_full_disclosure` names the full roster
            # by design. `_render_report_lines`' own docstring has the
            # measurement (`report two o'clock near` answering *"Armor,
            # truck and infantry"* for a 1/3/7 km group). So reverting is
            # one call site **and** either accepting that leak or filtering
            # the roster; it is not one line on its own.
            return [
                render_report_summary(
                    facts_list,
                    band_label=self._band_label_for(facts_list, band),
                ).text
            ]

        return self._speak_or_defer(now_sim, correlation_id, _render, mentions=mentions)

    def _band_label_for(
        self, facts_list: list[dict[str, object]], band: str | None
    ) -> str:
        """The summary's distance clause.

        When the query named a band, that band's own label -- the pilot
        asked about *near*, so *"inside 2 kilometres"* is what bounds the
        answer. Otherwise it is bucketed from the **furthest** in-scope
        contact, since the clause's job is to say how far out the pilot has
        to look: the near edge would under-state where things are."""
        if band is not None:
            return _REPORT_BAND_LABELS[band]
        max_range_m = 0.0
        for facts in facts_list:
            relative_now = facts.get("relative_now")
            if not isinstance(relative_now, dict):
                continue
            range_m = relative_now["range_m"]
            assert isinstance(range_m, float)
            max_range_m = max(max_range_m, range_m)
        for candidate, (lo_m, hi_m) in _REPORT_BAND_BOUNDS_M.items():
            if lo_m <= max_range_m < hi_m:
                return _REPORT_BAND_LABELS[candidate]
        # Unreachable: the three bands tile [0, inf). Kept as the honest
        # fallback rather than an assert, because a report must answer.
        return _REPORT_BAND_LABELS["far"]

    def _report_scope(
        self,
        now_sim: float,
        *,
        clock: int | None,
        sector: Sector | None,
        descriptor: str | None,
        relative: RelativeSector | None,
        band: str | None,
        restrict_to_ids: Collection[str] | None = None,
        store: ContactStore | None = None,
        enrichment: EnrichmentContext | None = None,
    ) -> ReportScope:
        """Which contacts a report is *about*, plus how to answer when that
        set is empty -- `_handle_report`'s filtering half, pulled out as a
        named seam.

        Two reasons it is its own method rather than a block inside
        `_handle_report`. First, the summary is computed from **the
        in-scope facts, not from texts**, so the in-scope set has to be a
        thing a caller can hold. Second, it is the only honest way to test
        a filter: the spoken answer goes through
        `render_group_full_disclosure`, whose rule is to name a group's
        *full roster*, so an in-scope contact drags its out-of-scope
        group-mates into the text and a filter's effect is not readable
        off the sentence at all.

        **`restrict_to_ids` (`_resolve_referent_target`'s own
        qualifier-filtering mode) changes which contacts are even
        considered, not just how -- and it changes the certainty rule
        too.** A plain `report`/`_resolve_attack_target` call (this
        parameter absent/`None`) drops `certainty == "lost"`: a report
        should not keep re-announcing a contact that has gone cold. A
        referent query is the opposite case (user's rule: use belief if not
        visible) -- a mentioned contact must still resolve even after going
        `"lost"`, so this mode skips that drop entirely and filters to
        exactly `restrict_to_ids` instead. The two are mutually exclusive
        by construction: a caller passing `restrict_to_ids` is asking
        "which of *these* specific mentioned ids survive the qualifier,"
        not "which currently-live contacts match"."""
        store = self.store if store is None else store
        enrichment = self.enrichment if enrichment is None else enrichment
        assert enrichment is not None
        heading = enrichment.ownship.heading_true_deg
        # The rear-hemisphere label reads the mask for whichever station
        # Petrovich currently occupies, not always the co-pilot's.
        rear_cutoff_deg = mask_for(self.petrovich_station()).rear_cutoff_deg
        direction_label: str | None = None
        rear_hemisphere = False
        # The *where* wedge, as `(absolute center, half-width)` in true
        # degrees, or `None` for a query that names no compass/relative
        # direction. `sector` keeps its existing +/-45; `relative` reads
        # the shared wedge table and projects it onto the current heading
        # exactly as `attention.project_relative_area` does, so the two
        # cannot disagree about where "left" is.
        wedge: tuple[float, float] | None = None
        if clock is not None:
            direction_label = f"{_CLOCK_REPORT_LABELS[clock]} o'clock"
        elif sector is not None:
            direction_label = _SECTOR_SCAN_LABELS[sector]
            center = _SECTOR_CENTER_DEG[sector]
            wedge = (center, 45.0)
            rear_hemisphere = angular_delta_deg(center, heading) >= rear_cutoff_deg
        elif relative is not None:
            direction_label = _RELATIVE_SCAN_LABELS[relative]
            relative_center, half_width = SECTOR_WEDGE_DEG[relative]
            center = (heading + relative_center) % 360.0
            wedge = (center, half_width)
            # `render_no_view` extended to `relative` -- the absence claim
            # is withheld for a direction the cockpit mask makes
            # impossible, whichever frame named it.
            #
            # **Enumerated, because it can never fire and that must stay
            # visible:** all four `RelativeSector`s are body-relative and
            # forward by construction -- `ahead` (0 +/- 30), `left`
            # (-60 +/- 30), `right` (+60 +/- 30), `full` (0 +/- 90) -- so
            # the widest reaches 90 degrees relative, well inside the
            # 130-degree `rear_cutoff_deg`. The check is applied anyway
            # rather than hardcoded `False`, so that widening the wedge
            # table (or offering a rear sector, which `gaze.py` declines
            # to) cannot silently start claiming "left, clear" about
            # something Petrovich cannot see. `test_crew_console.py` pins
            # both halves: the four sectors are inside the mask, and a
            # relative query answers `render_clear`.
            #
            # Compared on the wedge *center*, exactly as the `sector`
            # branch above does with its own +/-45 -- one rule for both
            # frames rather than a second, edge-based one here.
            rear_hemisphere = angular_delta_deg(center, heading) >= rear_cutoff_deg

        band_bounds = _REPORT_BAND_BOUNDS_M[band] if band is not None else None
        facts_list: list[dict[str, object]] = []
        for result in get_contacts(store, now_sim, enrichment=enrichment):
            facts = result["facts"]
            if restrict_to_ids is not None:
                if facts.get("id") not in restrict_to_ids:
                    continue
            elif facts.get("certainty") == "lost":
                continue
            relative_now = facts.get("relative_now")
            if not isinstance(relative_now, dict):
                continue
            if clock is not None:
                actual_clock = relative_now["clock_position"]
                assert isinstance(actual_clock, int)
                if _clock_delta(clock, actual_clock) > CALLOUT_GROUP_CLOCK_SPAN_HOURS:
                    continue
            if wedge is not None:
                bearing_deg = relative_now["bearing_deg"]
                assert isinstance(bearing_deg, float)
                center_deg, half_width_deg = wedge
                if angular_delta_deg(bearing_deg, center_deg) > half_width_deg:
                    continue
            if band_bounds is not None:
                range_m = relative_now["range_m"]
                assert isinstance(range_m, float)
                lo_m, hi_m = band_bounds
                if not lo_m <= range_m < hi_m:
                    continue
            if descriptor is not None and descriptor_verdict(descriptor, facts) == (
                "wrong"
            ):
                continue
            facts_list.append(facts)

        return ReportScope(
            facts=facts_list,
            direction_label=direction_label,
            rear_hemisphere=rear_hemisphere,
        )

    def _render_report_lines(
        self, facts_list: list[dict[str, object]], now_sim: float
    ) -> list[str]:
        """`_handle_report`'s per-group enumeration renderer, unused by the
        summary path (see `_handle_report`).

        **Known limitation**: `render_group_full_disclosure` names a
        group's *full roster* by design, so a filtered query whose scope
        includes one member of a group has that group's out-of-scope
        members spoken too. Measured: three contacts at two o'clock at
        1/3/7 km cohere into one `Group`, and `report two o'clock near`
        then says *"Armor, truck and infantry"*. Correct for an unfiltered
        report; wrong once there is a filter. The summary uses aggregates
        over the in-scope facts instead, which cannot leak by
        construction."""
        assert self.enrichment is not None
        # A contact already in this report's scope may belong to a real,
        # persisted `belief.groups.Group` -- resolve those first and speak
        # each distinct group once via `render_group_full_disclosure`, so a
        # pushed callout and a pulled "report" describe the same group's
        # full composition (the "report" roll-up always names the full
        # roster, never a delta -- `render_group_disclosure`'s own taxonomy
        # gate is deliberately not used here, see that function's
        # docstring). Everything left over (no group at all) goes through
        # `group_facts`/`render_group_report`'s report-space bucketing.
        grouped_by_id: dict[str, list[dict[str, object]]] = {}
        ungrouped_facts_list: list[dict[str, object]] = []
        for facts in facts_list:
            contact_id = facts["id"]
            assert isinstance(contact_id, str)
            belief_group = self.store.group_for_contact(contact_id)
            if belief_group is None:
                ungrouped_facts_list.append(facts)
                continue
            grouped_by_id.setdefault(belief_group.id, []).append(facts)

        report_entries: list[tuple[tuple[int, int, float], str]] = []
        for in_scope_member_facts in grouped_by_id.values():
            leading_id = in_scope_member_facts[0]["id"]
            assert isinstance(leading_id, str)
            belief_group = self.store.group_for_contact(leading_id)
            assert belief_group is not None
            # A report is pull-based, so it always speaks fresh -- no
            # `last_spoken_signature`/delta-taxonomy gate here, that exists
            # only to throttle the push (`CalloutScheduler`) path.
            speech = render_group_full_disclosure(
                self.store, belief_group, now_sim, self.enrichment
            )
            if speech is None:
                # Fewer than two members currently resolve to a live
                # `Contact` -- fall back to this report's own ungrouped
                # bucketing for the in-scope member(s) rather than
                # silently dropping them from the report.
                ungrouped_facts_list.extend(in_scope_member_facts)
                continue
            priority = min(report_priority(facts) for facts in in_scope_member_facts)
            report_entries.append((priority, speech.text))

        for bucket in group_facts(ungrouped_facts_list):
            priority = min(report_priority(facts) for facts in bucket)
            text = (
                _contact_report_text(bucket[0])
                if len(bucket) == 1
                else render_group_report(bucket).text
            )
            report_entries.append((priority, text))

        report_entries.sort(key=lambda item: item[0])
        texts = [text for _, text in report_entries[:REPORT_MAX_GROUPS]]
        truncated = len(report_entries) > REPORT_MAX_GROUPS
        return [render_report(texts, truncated).text]

    def _describe_task_for_speech(self, task: PendingIntent) -> str | None:
        """A plain human phrase for `task`, for `speech.render_cancel_
        readback` -- `"the scan to the left"`, `"the scan north"`,
        `"the watch"` -- or `None` when the task's shape yields nothing
        better than "whatever you last asked for".

        For a `scan_area` task, reads the frame fields (`relative_sector`/
        `sector`/`relative_clock_hour`) straight off the task's captured
        `area`. Unlike the geometry fields, those three are never rewritten
        by `ContactStore.reproject_relative_areas` -- it replaces
        `center`/`wedge_deg` only -- so the captured reference is safe to
        read here, and going through `store.get_area` would return the
        same frame anyway. (`TaskStore.tick` *does* have to resolve the
        live area; see its own docstring for why the two differ.)

        For a `watch_contact` task, always `"the watch"` -- never the
        watched contact's id or type, matching `render_cancel_readback`'s
        own "no ids in speech" rule and keeping the phrase as terse as the
        scan fallback's own bare `"the scan"`."""
        if task.kind == "watch_contact":
            return "watch"
        if task.kind == "attack_target":
            # Same "no ids in speech" rule, same terse shape as
            # `watch_contact`'s own `"watch"` above.
            return "target"
        if task.kind == "scan_point":
            return "scan"
        if task.kind != "scan_area":
            return None
        area = task.area
        assert area is not None  # every scan_area task carries an area
        if area.relative_sector is not None:
            return f"scan {_RELATIVE_SCAN_LABELS[area.relative_sector]}"
        if area.relative_clock_hour is not None:
            return f"scan {_CLOCK_REPORT_LABELS[area.relative_clock_hour]} o'clock"
        if area.sector is not None:
            return f"scan {_SECTOR_SCAN_LABELS[area.sector]}"
        return "scan"

    def _handle_cancel_task(self, kinds: tuple[str, ...] | None = None) -> list[str]:
        """Cancels the currently-*governing* task of each selected kind in
        `self.tasks`, regardless of source. Every `scan_*` token registers
        a real task via `_handle_scan` above, and every `watch_nearest*`
        token does too, so a scan and/or a watch followed by "Cancel Task"
        genuinely cancels them.

        **`kinds` selects which standing modes to end; `None` means all of
        them.** *"Stop watching <unit>"* and *"stop scan"* are separate
        actions, and **one cancel must not silently end the other mode**
        (user's rule) -- stopping a scan while watching a contact is an
        ordinary thing to want. So the menu carries `cancel_scan` and
        `cancel_watch`, and `cancel_task` is the deliberate all-modes form:
        *"cancel that"* is a real thing to say when several things are
        running, and its readback names both, so it cannot be mistaken for
        a narrow cancel.

        **What gets cancelled is every active task of the selected kinds;
        what the readback NAMES is only the governing one per kind.**
        "Governing" means the single most-recently-created still-active
        task *per kind* (`_active_tasks_by_kind`) -- exactly the selection
        `body._active_gaze` uses for gaze ("most recent wins"), generalised
        to any kind. Cancelling only each kind's newest task would
        *resurrect* the one it had superseded: an older `scan_area` is inert
        precisely because a newer one outranks it, so cancelling the newer
        one would promote the older one straight back into governing the
        gaze. **Cancel everything must really cancel everything** -- the
        user's own words. The readback keeps naming only the governing
        tasks, because naming every stale scan would be noise about things
        that were not doing anything anyway.

        **"Active" means `status != "cancelled"`, not `status ==
        "pending"`.** A `scan_area` task is a standing mode
        (`belief.tasks.TaskStatus`'s own docstring) that `TaskStore.tick`
        can flip to `"succeeded"` within seconds of being issued (the moment
        any contact is seen in its area) -- under a `"pending"`-only filter
        it would already have dropped out of this list by the time a player
        heard it and said "Cancel Task". `TaskStore.cancel` follows the same
        definition, so cancelling a resolved task genuinely ends its mode
        (`body._active_gaze` stops honouring it). A `watch_contact` task
        never leaves `"pending"` on its own (`TaskStore.tick` skips any task
        with no `area`), so this same "active" definition covers it too
        without a separate case.

        The readback names *what* was cancelled, never the task id -- see
        `speech.render_cancel_readback` for why (the same no-ids-in-speech
        rule this codebase applies to contacts)."""
        # Both no-store and nothing-active say the same thing, and it is
        # deliberately *not* `render_cancel_readback` -- that template says
        # "Copy, stopping", which would claim to have stopped something
        # when nothing was cancelled at all.
        if self.tasks is None:
            return [_NOTHING_TO_STOP]
        # Cancel EVERY active task of the selected kinds, not only each
        # kind's newest -- see this method's "supersession is not
        # cancellation" note above. The readback still names only the
        # governing ones, so the wording is unchanged.
        governing = _active_tasks_by_kind(self.tasks.tasks)
        doomed = [task for task in self.tasks.tasks if task.status != "cancelled"]
        if kinds is not None:
            governing = [task for task in governing if task.kind in kinds]
            doomed = [task for task in doomed if task.kind in kinds]
        if not doomed:
            return [_NOTHING_TO_STOP]
        descriptions: list[str] = []
        for task in governing:
            description = self._describe_task_for_speech(task)
            if description is not None:
                descriptions.append(description)
        for task in doomed:
            cancel_task(self.store, self.tasks, task.id)
        return [render_cancel_readback(_join_task_descriptions(descriptions)).text]

    def _handle_stop_talking(self) -> None:
        """`stop_talking` -- interrupts whatever is currently playing and
        drops whatever is queued, and says **nothing at all** (user: *"'Stop'
        -- no readback or confirmation, just stop talking. That is exception
        to the normal read back/confirm rule. It's more of a debug tool than
        crew feature."*). Every other token this method's caller dispatches
        speaks a readback; `stop_talking` deliberately does not --
        acknowledging a request for silence with speech would defeat the
        request. That is why this method returns nothing and is never
        routed through `_print`: there is no line to print, push to the
        overlay, or speak.

        The interrupt is `speech_client.stop()` (`belief.audio_client.
        AudioAdapterClient.stop`, `POST /stop`), which reaches
        audio-adapter's `AudioSink.interrupt` without synthesizing or
        delivering any audio -- for `--target aircraft-layer` that forwards
        to `collector.audio_sender.AudioPlaybackSender.interrupt` (`POST
        /audio/stop`), which clears the routine queue and stops in-flight
        playback exactly as `play_audio(..., urgent=True)` does, without
        an enqueue. Routed through `self.speech_worker.interrupt()` when a
        worker is configured (every `speech_client` access behind its one
        owner), falling back to a direct `speech_client.stop()` call when no
        worker is wired. `SpeechWorker.interrupt()` never raises -- it logs
        its own failure internally -- so there is no `try`/`except` on that
        branch. Without `speech_client` configured (a test built
        `CrewConsole` without wiring one -- `main()` always does), there is
        nothing to interrupt and this is a true no-op."""
        self.scheduler.playback.clear()
        if self.speech_worker is not None:
            self.speech_worker.interrupt()
            return
        if self.speech_client is None:
            return
        try:
            self.speech_client.stop()
        except AudioAdapterError:
            logger.warning(
                "speech interrupt failed for stop_talking (continuing)",
                exc_info=True,
            )

    def _handle_silence(self, now_sim: float) -> None:
        """`silence` -- "make Petrovich not talk until my next command"
        (user's rule).

        **Already silenced -> a pure no-op**, not a toggle. A second
        `silence` while one is already in effect must not un-silence --
        the pilot has no reliable way to know he is silenced already
        (there is nothing to look at), so a toggle would make a repeated
        press ambiguous: did that just turn silence off? A no-op is the
        only reading that is always safe to repeat.

        **Speaks the one-word acknowledgement first, then sets
        `self.silenced`** -- in that order, deliberately. If the flag were
        set first, this method's own call to `_print` would suppress its
        own acknowledgement, which would make `silence` the one command
        whose confirmation the pilot never hears, on a speech-only setup
        where that confirmation is the only signal he gets that the
        command landed at all.

        Unlike every other token `handle_command` dispatches, this method
        returns nothing and its caller never reaches the shared
        `self._print(lines, now_sim)` tail call -- the acknowledgement
        has already gone out, from here, before `self.silenced` flips.
        `stop_talking` is this class's only other token with that
        shape, for an unrelated reason (see its own docstring).

        **Does not touch `speech_client.stop()`.** `silence` and
        `stop_talking` answer different questions -- "stop talking right
        now" vs. "say nothing from here on" -- and are independent:
        silencing does not imply an in-flight utterance needs interrupting
        (nothing may be playing), and ending silence does not resume
        anything it never stopped. A pilot who wants both says both."""
        if self.silenced:
            return
        self._print([render_silence_ack().text], now_sim)
        self.silenced = True

    def handle_transcript(
        self,
        transcript: str,
        confidence: float,
        token: str | None,
        match_ratio: float,
        verb_anchored: bool,
        ambiguous: bool,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        addressed: bool = False,
        ptt_release_wall: float | None = None,
        partial: Partial | None = None,
        continuations: tuple[Continuation, ...] = (),
        match_step: str | None = None,
        alternatives: tuple[Alternative, ...] = (),
        pick_candidates: tuple[PickCandidate, ...] = (),
    ) -> list[str]:
        """The voice-command entry point -- a sibling of `handle_line`/
        `handle_command`. Called with the fields
        `audio_adapter.command_matcher.MatchResult` already resolved (by
        the transcript poll, or by the `!voice` REPL harness, see
        `_handle_voice_test_command`). `slots` is `MatchResult.slots`
        carried through unchanged -- populated only for tokens that take a
        parsed slot (`scan_bearing_deg`/`report_bearing_deg`'s
        `"bearing_degrees"`, `follow`'s `"descriptor"`/`"clock"`/
        `"range_km"`).

        **A pending confirm-band question, if any, is checked first** --
        `classify_yes_no` decides whether this transcript commits, discards,
        or (implicitly) abandons it. Any answer other than affirm/negative
        discards the pending question *silently* and falls through to treat
        this transcript as its own new input (the stale question is
        discarded, not the player's new utterance). Affirm/negative are
        valid only inside this branch, i.e. only while a confirmation is
        pending -- outside it the same words are ordinary text and reach
        `belief.voice_commands.classify_response` like anything else.
        Committing (`affirm`) passes `pending.slots` through to
        `handle_command`, not this call's own `slots` -- the qualifiers
        belong to whichever transcript originally proposed the pending
        command, not to the (typically slot-less) "affirm" reply that
        commits it.

        **A yes/no word arriving just after the window is answered, not
        escalated** (`CONFIRM_LATE_ANSWER_GRACE_S`). It cannot commit
        anything -- the question and its slots are gone -- so it draws a
        "Say again?". Falling through instead would let the decider find no
        command in the word itself and answer "Unable, no such command.",
        which tells the pilot his *command* was rejected when in fact his
        *answer* was late -- a materially wrong readback.

        `correlation_id` is the capture-side id for this transcript, if the
        recognised clip carried one -- threaded into `_log_transcript`'s
        row and on to `_act_on_voice_decision`/`handle_command` so a
        dispatched command's own readback (and any deferred positional
        one) can be joined back to this utterance.

        `addressed` is audio-adapter's own `opens_with_wake_word` result,
        carried through unchanged -- `command_matcher.match_transcript`
        already forces `verb_anchored=False`/`token=None` whenever it is
        `True`, so this transcript always reaches `_act_on_voice_decision`'s
        `"fallthrough"` branch, which is the only place this flag matters.

        `ptt_release_wall` is the capture side's own PTT-release wall-clock
        timestamp, if the recognised clip carried one
        (`TranscriptEvent.t_ptt_release_wall`) -- threaded only to the
        `"act"` disposition's own `handle_command` call
        (`_act_on_voice_decision`); every other path (observ-on's own
        confirm-flow shortcut, a committed confirm-band affirm) leaves it
        `None`, since neither needs it (`mark_here`/`mark_target` are
        category `"always"` and dispatch on the `"act"` path, not
        confirm)."""
        # `[[BL-15]]`: checked before any of the confirm-band/late-answer/
        # classify logic below -- while refused, a pending confirmation (if
        # any) is left exactly as it was rather than being resolved by this
        # transcript, since the pilot's spoken words during a system error
        # are not being acted on at all.
        # The pilot spoke again -- whatever he says now wins over a pick
        # still waiting on the brain.
        self._drop_pick(now_sim, "superseded")
        refusal = self._refusal_response(now_sim, correlation_id=correlation_id)
        if refusal is not None:
            return refusal
        if self._pending_confirmation is not None:
            pending = self._pending_confirmation
            if now_sim - pending.pending_since_sim <= CONFIRM_WINDOW_S:
                answer = classify_yes_no(transcript, token is not None)
                self._pending_confirmation = None
                self._confirmation_expired_sim = None
                # `"observ on"` itself, spoken during the OBSERV-off confirm
                # window, also counts as the "yes" for *this*
                # pending-confirmation kind only: `classify_yes_no`'s own
                # rule 2 ("a resolved command token is never an answer")
                # would otherwise read it as `"other"` (it resolves the
                # real `observ_on` token) and silently drop the pending
                # look. Scoped to `pending.observ_request is not None` so
                # every other confirm kind's `classify_yes_no` behaviour
                # is unchanged.
                if pending.observ_request is not None and (
                    answer == "affirm" or token == "observ_on"
                ):
                    lines = self.handle_command(
                        "observ_on", now_sim, correlation_id=correlation_id
                    )
                    if self.observ_transition == "on":
                        # `_handle_observ_on` (via `handle_command` above)
                        # did not itself refuse (`GUIDANCE_NOT_READY`) --
                        # queue the deferred look to start once the phase
                        # cycle actually reaches `SIGHTING` (`drain_
                        # pending_point_request`'s own docstring).
                        self.pending_point_request = PendingPointRequest(
                            slots=pending.observ_request, requested_sim=now_sim
                        )
                    return lines
                if answer == "affirm":
                    if pending.contact_pick is not None:
                        # "Confirm the survivor" -- committing acts on the
                        # single candidate that survived revalidation,
                        # re-running the originally-escalated intent
                        # (`set_attention`/`describe_contact`) against it.
                        contact_id, parse = pending.contact_pick
                        return self._act(
                            replace(parse, referenced_contact_id=contact_id), now_sim
                        )
                    assert pending.token is not None
                    return self.handle_command(
                        pending.token,
                        now_sim,
                        slots=pending.slots,
                        correlation_id=correlation_id,
                    )
                if answer == "negative":
                    return []
                # else: falls through and this transcript is evaluated on
                # its own merits below.
            else:
                self._pending_confirmation = None
                self._confirmation_expired_sim = pending.pending_since_sim + (
                    CONFIRM_WINDOW_S
                )

        # A yes/no word arriving just *after* the window is a late answer,
        # not free speech. It cannot commit anything -- the question is
        # gone and its slots with it -- but it must not be escalated
        # either: the brain layer finds no command in "yes" and answers
        # "Unable, no such command.", which tells the pilot his command
        # was rejected when in fact his answer was late. "Say again?" is
        # the honest signal and prompts the retry that actually works.
        if (
            self._pending_confirmation is None
            and self._confirmation_expired_sim is not None
        ):
            since_expiry = now_sim - self._confirmation_expired_sim
            if (
                0.0 <= since_expiry <= CONFIRM_LATE_ANSWER_GRACE_S
                and classify_yes_no(transcript, token is not None) != "other"
            ):
                self._confirmation_expired_sim = None
                lines = [render_say_again().text]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines

        if self._pending_target_choice is not None and (
            addressed or token == "cancel_nevermind"
        ):
            dropped_by_disregard = token == "cancel_nevermind"
            self._pending_target_choice = None
            if dropped_by_disregard and self._pending_repair is None:
                lines = ["Copy."]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines
        clarify_lines = self._handle_clarification(
            transcript,
            confidence,
            token,
            addressed,
            now_sim,
            correlation_id=correlation_id,
            ptt_release_wall=ptt_release_wall,
        )
        if clarify_lines is not None:
            return clarify_lines
        repair_lines = self._handle_repair(
            transcript,
            confidence,
            token,
            addressed,
            now_sim,
            partial,
            continuations,
            correlation_id=correlation_id,
            ptt_release_wall=ptt_release_wall,
        )
        if repair_lines is not None:
            return repair_lines
        if ambiguous and alternatives and not addressed:
            open_lines = self._open_clarification(
                transcript,
                confidence,
                now_sim,
                alternatives,
                match_step,
                correlation_id=correlation_id,
            )
            if open_lines is not None:
                return open_lines

        decision = classify_response(
            token,
            match_ratio,
            confidence,
            verb_anchored,
            ambiguous,
            has_controls=self.current_crew_state().has_controls,
        )
        pick = (
            PickRequest(
                transcript=transcript,
                confidence=confidence,
                candidates=pick_candidates,
                correlation_id=correlation_id,
                ptt_release_wall=ptt_release_wall,
            )
            # Below `CONFIRM_FLOOR` even an exact command is "say again"
            # (`classify_response`); a garble that faint is not picked either.
            if pick_candidates
            and not addressed
            and token is None
            and confidence >= CONFIRM_FLOOR
            else None
        )
        if pick is not None and decision.disposition == "say_again":
            # What would have been "say again" goes to the brain's pick
            # first.
            self._log_transcript(
                transcript=transcript,
                confidence=confidence,
                token=token,
                match_ratio=match_ratio,
                verb_anchored=verb_anchored,
                ambiguous=ambiguous,
                now_sim=now_sim,
                disposition="pick_start",
                acted_token=None,
                correlation_id=correlation_id,
                match_step=match_step,
            )
            lines = self._start_pick(pick, now_sim)
            self._print(lines, now_sim, correlation_id=correlation_id)
            return lines
        self._log_transcript(
            transcript=transcript,
            confidence=confidence,
            token=token,
            match_ratio=match_ratio,
            verb_anchored=verb_anchored,
            ambiguous=ambiguous,
            now_sim=now_sim,
            disposition=decision.disposition,
            acted_token=decision.token,
            correlation_id=correlation_id,
            match_step=match_step,
        )
        return self._act_on_voice_decision(
            decision,
            transcript,
            now_sim,
            slots,
            correlation_id=correlation_id,
            addressed=addressed,
            ptt_release_wall=ptt_release_wall,
            pick=pick,
        )

    def _handle_clarification(
        self,
        transcript: str,
        confidence: float,
        token: str | None,
        addressed: bool,
        now_sim: float,
        *,
        correlation_id: str | None,
        ptt_release_wall: float | None,
    ) -> list[str] | None:
        """The reply to an open "Scan or report?". `None` means the
        transcript takes the normal path (the question, if any, is gone by
        then)."""
        pending = self._pending_clarification
        if pending is None:
            return None
        if now_sim > pending.expires_sim:
            self._pending_clarification = None
            self._log_clarify(
                transcript,
                confidence,
                now_sim,
                "clarify_dropped",
                correlation_id,
                reason="expired",
            )
            return None
        if token == "say_again":
            # "Say again" re-arms this question: repeat it, restart the window.
            lines = [pending.ask_text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            self._pending_clarification = replace(
                pending, expires_sim=self._repair_expiry()
            )
            return lines
        chosen = None if addressed else choose_alternative(pending, transcript, token)
        self._pending_clarification = None
        if chosen is None:
            self._log_clarify(
                transcript,
                confidence,
                now_sim,
                "clarify_dropped",
                correlation_id,
                reason="addressed" if addressed else "other",
            )
            if token == "cancel_nevermind":
                lines = ["Copy."]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines
            return None
        self._log_clarify(
            transcript,
            confidence,
            now_sim,
            "clarify_answered",
            correlation_id,
            reason=chosen.token,
        )
        return self.handle_transcript(
            transcript,
            confidence,
            chosen.token,
            1.0,
            True,
            False,
            now_sim,
            slots=dict(chosen.slots) or None,
            correlation_id=correlation_id,
            ptt_release_wall=ptt_release_wall,
        )

    def _open_clarification(
        self,
        transcript: str,
        confidence: float,
        now_sim: float,
        alternatives: tuple[Alternative, ...],
        match_step: str | None,
        *,
        correlation_id: str | None,
    ) -> list[str] | None:
        """A step-3 tie between different commands. Too faint to trust ->
        the ordinary path. An I/you tie -> plain "Say again?" (the user's
        "have controls" case). Otherwise ask which one; the new question
        replaces any other open one (one question at a time)."""
        if confidence < CONFIRM_FLOOR:
            return None
        if is_pronoun_tie(alternatives):
            lines = [render_say_again().text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            self._log_clarify(
                transcript,
                confidence,
                now_sim,
                "say_again",
                correlation_id,
                reason="pronoun_tie",
                match_step=match_step,
            )
            return lines
        self._pending_confirmation = None
        self._pending_repair = None
        self._pending_target_choice = None
        text = render_clarify_ask(alternatives)
        lines = [text]
        self._print(lines, now_sim, correlation_id=correlation_id)
        self._pending_clarification = PendingClarification(
            alternatives=alternatives,
            ask_text=text,
            expires_sim=self._repair_expiry(),
        )
        self._log_clarify(
            transcript,
            confidence,
            now_sim,
            "clarify_ask",
            correlation_id,
            reason=" / ".join(a.token for a in alternatives),
            match_step=match_step,
        )
        return lines

    def _log_clarify(
        self,
        transcript: str,
        confidence: float,
        now_sim: float,
        disposition: str,
        correlation_id: str | None,
        *,
        reason: str,
        match_step: str | None = None,
    ) -> None:
        self._log_transcript(
            transcript=transcript,
            confidence=confidence,
            now_sim=now_sim,
            disposition=disposition,
            reason=reason,
            correlation_id=correlation_id,
            match_step=match_step,
        )

    def _repair_expiry(self) -> float:
        """When a hold whose ask was just budgeted runs out: the estimated
        end of everything queued up to and including the ask
        (`scheduler.busy_until_sim`), plus slack, plus the hold itself (E5:
        counted from when the pilot has *heard* the ask)."""
        return self.scheduler.busy_until_sim + REPAIR_HEARD_BUFFER_S + REPAIR_HOLD_S

    def _ask_repair(
        self,
        pending: PendingRepair,
        transcript: str,
        confidence: float,
        now_sim: float,
        correlation_id: str | None,
        reason: str,
        garbled: tuple[str, ...] = (),
    ) -> list[str]:
        """Speak the ask for `pending`'s first missing part and (re)arm the
        hold from when the ask will have been heard."""
        text = render_repair_ask(pending.lead, pending.label, holdable=True)
        armed = replace(pending, ask_text=text)
        lines = [text]
        self._print(lines, now_sim, correlation_id=correlation_id, repair=armed)
        self._pending_repair = replace(armed, expires_sim=self._repair_expiry())
        self._log_repair(
            transcript,
            confidence,
            now_sim,
            "repair_ask",
            correlation_id,
            rule=pending.rule,
            reason=reason,
            missing=list(pending.missing),
            garbled=list(garbled),
        )
        return lines

    def _log_repair(
        self,
        transcript: str,
        confidence: float,
        now_sim: float,
        disposition: str,
        correlation_id: str | None,
        **extra: object,
    ) -> None:
        self._log_transcript(
            transcript=transcript,
            confidence=confidence,
            now_sim=now_sim,
            disposition=disposition,
            correlation_id=correlation_id,
            **extra,
        )

    def _handle_repair(
        self,
        transcript: str,
        confidence: float,
        token: str | None,
        addressed: bool,
        now_sim: float,
        partial: Partial | None,
        continuations: tuple[Continuation, ...],
        *,
        correlation_id: str | None,
        ptt_release_wall: float | None,
    ) -> list[str] | None:
        """The repair hold. Returns the lines spoken when this transcript
        was the hold's business, `None` to let it take the ordinary path.

        While a hold is open, in this order: expired -> dropped silently;
        "say again" -> the ordinary path, whose `_handle_say_again` repeats
        the ask and restarts the window; a reply that fills the asked part
        -> merged, and acted on through the ordinary bands once complete or
        asked again for what is left; "disregard"/"never mind"/bare
        "cancel" -> dropped, and nothing else is cancelled; any other
        command or "Petrovich, ..." -> dropped, that transcript handled
        normally; the same command half-heard again -> both attempts
        merged; anything else -> asked again, up to `REPAIR_MAX_ASKS`.

        With no hold open, a half-heard command opens one (holdable) or
        gets "Say again <part>." (short); a never-guess command keeps the
        plain "Say again?"."""
        pending = self._pending_repair
        if pending is not None and now_sim > pending.expires_sim:
            self._pending_repair = None
            self._log_repair(
                transcript,
                confidence,
                now_sim,
                "repair_dropped",
                correlation_id,
                rule=pending.rule,
                reason="expired",
            )
            pending = None
        if pending is not None:
            if token == "say_again":
                return None
            merged = choose_continuation(pending, continuations)
            if isinstance(merged, Merged):
                return self._apply_merge(
                    pending,
                    merged,
                    transcript,
                    confidence,
                    now_sim,
                    correlation_id=correlation_id,
                    ptt_release_wall=ptt_release_wall,
                )
            if token == "cancel_nevermind" or _is_bare_cancel(transcript):
                self._pending_repair = None
                self._log_repair(
                    transcript,
                    confidence,
                    now_sim,
                    "repair_dropped",
                    correlation_id,
                    rule=pending.rule,
                    reason="disregard",
                )
                lines = ["Copy."]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines
            if merged != AMBIGUOUS and (addressed or token is not None):
                self._pending_repair = None
                self._log_repair(
                    transcript,
                    confidence,
                    now_sim,
                    "repair_dropped",
                    correlation_id,
                    rule=pending.rule,
                    reason="other_command",
                )
                return None
            if (
                merged != AMBIGUOUS
                and partial is not None
                and partial.rule == pending.rule
            ):
                again = merge_attempts(pending, partial)
                if not again.missing:
                    return self._apply_merge(
                        pending,
                        Merged(slots=again.held, missing=(), ratio=1.0),
                        transcript,
                        confidence,
                        now_sim,
                        correlation_id=correlation_id,
                        ptt_release_wall=ptt_release_wall,
                    )
                pending = again
            elif merged != AMBIGUOUS and partial is not None:
                self._pending_repair = None
                self._log_repair(
                    transcript,
                    confidence,
                    now_sim,
                    "repair_dropped",
                    correlation_id,
                    rule=pending.rule,
                    reason="other_command",
                )
                return self._open_repair(
                    partial, transcript, confidence, now_sim, correlation_id
                )
            if pending.asks >= REPAIR_MAX_ASKS:
                self._pending_repair = None
                self._log_repair(
                    transcript,
                    confidence,
                    now_sim,
                    "repair_dropped",
                    correlation_id,
                    rule=pending.rule,
                    reason="max_asks",
                )
                lines = [render_say_again().text]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines
            return self._ask_repair(
                replace(pending, asks=pending.asks + 1),
                transcript,
                confidence,
                now_sim,
                correlation_id,
                reason="ambiguous" if merged == AMBIGUOUS else "not_understood",
                garbled=partial.garbled if partial is not None else (),
            )
        if partial is None or token is not None or addressed:
            return None
        return self._open_repair(
            partial, transcript, confidence, now_sim, correlation_id
        )

    def _open_repair(
        self,
        partial: Partial,
        transcript: str,
        confidence: float,
        now_sim: float,
        correlation_id: str | None,
    ) -> list[str] | None:
        """A half-heard command with no hold open. Too low a confidence to
        trust what was kept, or a never-guess command -> today's path."""
        if partial.rule in NEVER_GUESS_TOKENS or confidence < CONFIRM_FLOOR:
            return None
        if not partial.holdable:
            text = render_repair_ask((), partial.label, holdable=False)
            lines = [text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            self._log_repair(
                transcript,
                confidence,
                now_sim,
                "repair_ask_short",
                correlation_id,
                rule=partial.rule,
                missing=list(partial.missing),
                garbled=list(partial.garbled),
            )
            return lines
        pending = PendingRepair(
            rule=partial.rule,
            held=dict(partial.held),
            missing=partial.missing,
            label=partial.label,
            lead=partial.lead,
            ask_text="",
            asks=1,
            expires_sim=now_sim,
        )
        return self._ask_repair(
            pending,
            transcript,
            confidence,
            now_sim,
            correlation_id,
            reason="half_heard",
            garbled=partial.garbled,
        )

    def _apply_merge(
        self,
        pending: PendingRepair,
        merged: Merged,
        transcript: str,
        confidence: float,
        now_sim: float,
        *,
        correlation_id: str | None,
        ptt_release_wall: float | None,
    ) -> list[str]:
        """The reply filled what was asked: ask for what is still missing
        (E8 -- progress, not a failed ask, so `asks` is unchanged), or act
        on the complete command through the ordinary bands (E11)."""
        if confidence < CONFIRM_FLOOR:
            # The reply fit, but was heard too faintly to trust: nothing it
            # carries is kept or acted on; ask again.
            if pending.asks >= REPAIR_MAX_ASKS:
                self._pending_repair = None
                self._log_repair(
                    transcript,
                    confidence,
                    now_sim,
                    "repair_dropped",
                    correlation_id,
                    rule=pending.rule,
                    reason="max_asks",
                )
                lines = [render_say_again().text]
                self._print(lines, now_sim, correlation_id=correlation_id)
                return lines
            return self._ask_repair(
                replace(pending, asks=pending.asks + 1),
                transcript,
                confidence,
                now_sim,
                correlation_id,
                reason="low_confidence",
            )
        if merged.missing:
            return self._ask_repair(
                replace(
                    pending,
                    held=merged.slots,
                    missing=merged.missing,
                    label=spoken_name(merged.missing[0]),
                ),
                transcript,
                confidence,
                now_sim,
                correlation_id,
                reason="still_missing",
            )
        decision = classify_response(
            pending.rule,
            merged.ratio,
            confidence,
            True,
            False,
            has_controls=self.current_crew_state().has_controls,
        )
        self._pending_repair = None
        self._log_repair(
            transcript,
            confidence,
            now_sim,
            "repair_merged",
            correlation_id,
            rule=pending.rule,
            acted_disposition=decision.disposition,
        )
        return self._act_on_voice_decision(
            decision,
            transcript,
            now_sim,
            dict(merged.slots),
            correlation_id=correlation_id,
            ptt_release_wall=ptt_release_wall,
        )

    def _log_transcript(self, **row: object) -> None:
        """Write one row to `transcript_log`, if configured.

        Wrapped like every other optional sink: a logging failure must not
        cost the player the command they just spoke."""
        if self.transcript_log is None:
            return
        try:
            self.transcript_log(row)
        except Exception:  # noqa: BLE001 -- a debug sink, never load-bearing
            return

    def _act_on_voice_decision(
        self,
        decision: BandDecision,
        transcript: str,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        addressed: bool = False,
        ptt_release_wall: float | None = None,
        pick: PickRequest | None = None,
    ) -> list[str]:
        if decision.disposition == "fallthrough":
            # `handle_line` re-strips/re-checks the `!`-prefixed harness
            # commands, which a real transcript never begins with -- safe
            # to route straight through it rather than duplicating
            # `_handle_utterance` + `_print` here. `handle_line` takes no
            # `correlation_id` (F10/typed-console dispatch paths pass
            # none). `addressed` is passed explicitly -- this is always the
            # only disposition it can be `True` for, since
            # `command_matcher.match_transcript` forces
            # `verb_anchored=False` on a wake-prefixed utterance.
            return self.handle_line(transcript, now_sim, addressed=addressed, pick=pick)
        if decision.disposition == "act":
            assert decision.token is not None
            return self.handle_command(
                decision.token,
                now_sim,
                slots=slots,
                correlation_id=correlation_id,
                ptt_release_wall=ptt_release_wall,
            )
        if decision.disposition == "confirm":
            assert decision.token is not None
            description = _describe_token_for_confirm(decision.token, slots)
            self._pending_confirmation = PendingConfirmation(
                token=decision.token,
                description=description,
                pending_since_sim=now_sim,
                slots=slots,
            )
            # A fresh question supersedes any late-answer grace left over
            # from the previous one -- the pilot is answering this one now.
            self._confirmation_expired_sim = None
            lines = [render_confirm_request(description).text]
            # `self._pending_confirmation` was just constructed three lines
            # above, in this same function: an unambiguous snapshot for a
            # later "say again" to re-arm.
            self._print(
                lines,
                now_sim,
                correlation_id=correlation_id,
                confirm=self._pending_confirmation,
            )
            return lines
        # else: "say_again" (the confirm-band's own low-confidence
        # disposition -- "did you really say that?" -- a different thing
        # from the `say_again` *command token* `handle_command` dispatches;
        # see the module docstring). Never recorded as `last_message`
        # (`_print`'s own `lines != [render_say_again().text]` exclusion,
        # alignment answer 2): a later "say again" command must not echo
        # this prompt back.
        lines = [render_say_again().text]
        self._print(lines, now_sim, correlation_id=correlation_id)
        return lines

    def _parse_follow_slots_for_harness(
        self, transcript: str
    ) -> dict[str, int | str] | None:
        """A deliberately small, harness-only re-parse of `follow`'s three
        slots straight out of typed transcript text -- `!voice`'s own
        posture (module independence: body-layer cannot import
        `audio-adapter`'s real `parse_clock`/`parse_range_km`/
        `parse_descriptor`), extended to this one token so the resolver's
        weights can be tuned from the REPL without a redeploy. Narrower
        than the real parsers on purpose -- a dev aid, not a second
        production implementation."""
        words = transcript.lower().replace("'", "").replace("-", " ").split()
        slots: dict[str, int | str] = {}
        for word in words:
            if word in _FOLLOW_DESCRIPTOR_OP_CLASSES or word == "group":
                slots.setdefault("descriptor", word)
        for index, word in enumerate(words):
            if word in ("oclock", "o'clock") and index > 0:
                hour = _FOLLOW_HARNESS_CLOCK_WORDS.get(words[index - 1])
                if hour is not None:
                    slots["clock"] = hour
            if word in _FOLLOW_HARNESS_RANGE_UNIT_WORDS and index > 0:
                previous = words[index - 1]
                value = (
                    int(previous)
                    if previous.isdigit()
                    else _FOLLOW_HARNESS_RANGE_WORDS.get(previous)
                )
                if value is not None and 1 <= value <= 20:
                    slots["range_km"] = value
        return slots if slots else None

    def _handle_voice_test_command(self, line: str, now_sim: float) -> list[str]:
        """`!voice` -- a manually-typed test harness for `handle_transcript`,
        mirroring `!inject-urgent`'s "clearly-labelled test harness, not a
        production surface" posture. Body-layer cannot compute a real match
        itself (module independence: no import of `audio-adapter`'s
        `command_matcher`/`vocabulary`) -- this command instead takes the
        fields the adapter would have already produced as literal typed
        arguments, the same shape `GET /transcripts/poll` delivers, so a
        developer can drive the full act/confirm/say-again pipeline from
        the REPL without audio, a running adapter, or DCS.

        `!voice <token|-> <match_ratio> <confidence> <verb_anchored:0|1>
        <ambiguous:0|1> <transcript...>` -- `-` for `token` means "no
        match" (`None`). `<transcript...>` accepts an **optional trailing
        degrees argument**, populating `slots["bearing_degrees"]`: if the
        transcript's last word is a bare integer, it is peeled off and the
        remaining words are the transcript, mirroring `MatchResult.slots`'s
        real shape (a parsed value attached to, but distinct from, the
        transcript text) without a fixed positional argument. `!voice
        scan_bearing_deg 1.0 1.0 1 0 scan bearing three two zero 320` sets
        `slots={"bearing_degrees": 320}`; a transcript with no trailing
        integer is unaffected."""
        usage = [
            (
                "usage: !voice <token|-> <match_ratio> <confidence> "
                "<verb_anchored:0|1> <ambiguous:0|1> <transcript...>"
            )
        ]
        parts = line.split(maxsplit=6)
        if len(parts) != 7:
            self._print(usage, now_sim)
            return usage
        _, token_arg, ratio_arg, confidence_arg, verb_arg, ambiguous_arg, transcript = (
            parts
        )
        try:
            match_ratio = float(ratio_arg)
            confidence = float(confidence_arg)
        except ValueError:
            self._print(usage, now_sim)
            return usage
        if verb_arg not in ("0", "1") or ambiguous_arg not in ("0", "1"):
            self._print(usage, now_sim)
            return usage
        token = None if token_arg == "-" else token_arg
        slots: dict[str, int | str] | None = None
        if token == "follow":
            slots = self._parse_follow_slots_for_harness(transcript)
        else:
            split_transcript = transcript.rsplit(maxsplit=1)
            if len(split_transcript) == 2 and split_transcript[1].lstrip("-").isdigit():
                transcript, degrees_word = split_transcript
                slots = {"bearing_degrees": int(degrees_word)}
        return self.handle_transcript(
            transcript,
            confidence,
            token,
            match_ratio,
            verb_arg == "1",
            ambiguous_arg == "1",
            now_sim,
            slots=slots,
        )

    def _new_utterance_id(self) -> str:
        self._next_utterance_number += 1
        return f"{_UTTERANCE_ID_PREFIX}_{self._next_utterance_number}"

    def _handle_utterance(
        self,
        transcript: str,
        now_sim: float,
        addressed: bool,
        *,
        pick: PickRequest | None = None,
    ) -> list[str]:
        """`addressed` decides which of three things this utterance
        becomes: an *addressed* one always becomes a brain turn
        (`_start_brain_turn`) regardless of what `parse_utterance` makes of
        it -- its result still runs, but only as a `partial_parse` hint for
        the brain, never acted on directly. An *unaddressed* one is handled
        directly when `parse_utterance` resolves it (`"handled"`); when it
        does not, the deterministic degrade (`_handle_unaddressed_miss`)
        answers without ever calling the brain."""
        parse = parse_utterance(self.store, transcript, now_sim)
        if not addressed and parse.disposition == "handled":
            # The player asking for something *that was understood* is
            # itself evidence Petrovich's current optic activity matters
            # less than what was just asked -- unconditional across
            # surfaces, not a per-command special case, but only once
            # there is something to prefer over the current look. This is
            # the one point both `handle_line` (typed free text) and
            # voice's "fallthrough" disposition (which itself calls
            # `handle_line` -- see `_act_on_voice_decision`) pass through,
            # so counting here covers both without double-counting
            # `handle_command`'s own call for the token-dispatch surface.
            self._note_player_command()
            # A recognised free-text command ends silence too -- the
            # grammar resolved an actual intent here, which is a real
            # command, not the stray speech an unresolved utterance
            # represents. `handle_command`'s own "silence" branch is the
            # only place this reset is skipped, and this path can never
            # reach it: `parse_utterance`'s grammar has no `silence`
            # intent, so this branch is never how silence itself begins.
            self.silenced = False
            return self._act(parse, now_sim)
        if not addressed:
            return self._handle_unaddressed_miss(parse, now_sim, pick)
        return self._start_brain_turn(transcript, parse, now_sim)

    def _handle_unaddressed_miss(
        self, parse: PartialParse, now_sim: float, pick: PickRequest | None = None
    ) -> list[str]:
        """Speech with no wake word that neither the phrasebook nor
        `parse_utterance`'s grammar could place is answered
        deterministically, never by a model call (user's rule) -- "which
        one?" over the candidates the grammar itself already found,
        otherwise "say again". The pilot picks fast or slow by how he
        speaks, and unnecessary model calls are avoided.

        A voice clip that carries step-4 candidates goes to the brain's
        template pick instead of "say again" (user's rule: verb-lost
        garbles act too)."""
        candidates = parse.referenced_contact_candidates
        if len(candidates) >= 2:
            return [render_disambiguation(candidates).text]
        if pick is not None:
            return self._start_pick(pick, now_sim)
        return [render_say_again().text]

    def _start_brain_turn(
        self, transcript: str, parse: PartialParse, now_sim: float
    ) -> list[str]:
        """An addressed utterance always becomes a brain turn. Supersedes
        every older turn first, unconditionally and silently (brain-layer
        itself only ever holds one job in flight) -- including when this
        one turns out unavailable, since a turn nothing will ever answer is
        exactly the case that should not be left outstanding either.
        `available()` false speaks "Unable, no brain." immediately, with no
        escalation at all."""
        popped = self._pop_all_brain_turns()
        self._drop_positional_replies_for_turns(popped)
        # An answer still waiting or cut part-way answered the question this
        # one replaces (plan D12).
        self._pending_positional_replies = [
            entry for entry in self._pending_positional_replies if not entry.self_spoken
        ]
        self._say_parts_in_flight = {}
        if not self.brain_client.available():
            return [render_unable("NO_BRAIN").text]
        utterance = PlayerUtterance(
            id=self._new_utterance_id(),
            t_sim=now_sim,
            transcript=transcript,
            transcript_confidence=1.0,
            source="debug_console",
            parse=parse,
        )
        header_refs = self._header_contact_refs(now_sim)
        # Recorded before `handle_player_utterance` posts, not after --
        # the brain-layer client's own worker thread can in principle
        # complete faster than this method returns (an artificial
        # `delay_s=0` stub, say), and a reply for an utterance_id not yet
        # in `_brain_turns` would otherwise be silently dropped as
        # untracked.
        turn = BrainTurn(
            started_sim=now_sim,
            transcript=transcript,
            parse=parse,
            addressed=True,
            header_refs=header_refs,
        )
        # Header refs: every recently-mentioned contact is offered from
        # the first round, same as a tool observation's own handles. A
        # single header contact gets the same no-evidence trust a bare
        # "it"/"that" pronoun already gets on the voice path
        # (`belief.referent.resolve_referent` asks for no evidence
        # either) -- see `_header_contact_refs`'s own docstring. But once
        # the header offers **two or more** genuine candidates with equal
        # trust, the pronoun analogy no longer holds (the pronoun path
        # never has a "which one did it pick" question to ask evidence
        # of) -- so the set goes into `candidate_sets` too, and the
        # ambiguity-evidence rule applies the same verbatim-`because`
        # check a tool-returned multi-candidate pick already gets.
        turn.offered.update(cid for cid, _ in header_refs)
        if len(header_refs) >= 2:
            turn.candidate_sets.append(header_refs)
        self._brain_turns[utterance.id] = turn
        # Every addressed turn is the tool-loop mode, round 0, no steps
        # yet, the full query-tool surface, and the command allowlist.
        handle_player_utterance(
            self.store,
            utterance,
            self.brain_client,
            self.enrichment,
            mode="addressed",
            tools=BRAIN_TOOL_SPECS,
            commands=self.brain_catalogue.to_wire(),
            round=0,
            steps=(),
            recent_contacts=header_refs,
        )
        return []

    def _header_contact_refs(self, now_sim: float) -> tuple[tuple[str, str], ...]:
        """The turn's "header refs" -- every contact in `_referent_memory`'s
        short window ("recently mentioned", `belief.referent.
        REFERENT_WINDOW_S`), newest mention per id winning, each resolved to
        the same plain-text summary `belief.tool_api._find_contact_adapter`
        already builds for a tool observation's own candidates
        (class/certainty/clock/range/landmark text, **never a raw x/z**,
        same cap as a tool's own list, `BRAIN_TOOL_LIST_CAP`). This is what
        makes "Petrovich, where is it?" and "which one's the BMP?"
        answerable without a tool call at all -- both need only this
        turn's header, no `find_contact` round.

        Group mentions are not offered here (they have no single
        `describe_contact` summary of their own) -- a scoping choice, not
        an oversight."""
        seen: dict[str, None] = {}
        for mention in reversed(self._referent_memory.recent(now_sim)):
            if mention.kind != "contact" or mention.id in seen:
                continue
            seen[mention.id] = None
        refs: list[tuple[str, str]] = []
        for contact_id in seen:
            if len(refs) >= BRAIN_TOOL_LIST_CAP:
                break
            result = describe_contact(self.store, contact_id, now_sim, self.enrichment)
            if result is None:
                continue
            refs.append((contact_id, contact_line(result["facts"])))
        return tuple(refs)

    def _post_tool_continuation(self, utterance_id: str, turn: BrainTurn) -> None:
        """Brain-layer is stateless across rounds -- each continuation is a
        fresh `POST /escalate` with the same `utterance_id`, this turn's
        updated `round`, and its full `steps` record so far (not just the
        newest one). Reuses `handle_player_utterance` rather than building
        a second `EscalationPayload` constructor; the `PlayerUtterance`
        rebuilt here is a wire convenience, not a new utterance --
        `transcript_confidence`/`source` are not read again past the turn's
        first round.

        `turn.header_refs` is resent **unchanged** every round, never
        recomputed against `_referent_memory`'s own clock -- it was fixed
        into `turn.offered`/the wire at turn start, and a continuation
        payload offering a *different* header than the one already
        validated-offered would disagree with this turn's own record."""
        utterance = PlayerUtterance(
            id=utterance_id,
            t_sim=turn.started_sim,
            transcript=turn.transcript,
            transcript_confidence=1.0,
            source="debug_console",
            parse=turn.parse,
        )
        handle_player_utterance(
            self.store,
            utterance,
            self.brain_client,
            self.enrichment,
            mode="addressed",
            tools=BRAIN_TOOL_SPECS,
            commands=self.brain_catalogue.to_wire(),
            round=turn.round,
            steps=tuple(
                {"tool": step.tool, "args": step.args, "observation": step.observation}
                for step in turn.steps
            ),
            recent_contacts=turn.header_refs,
        )

    def _act(self, parse: PartialParse, now_sim: float) -> list[str]:
        contact_id = parse.referenced_contact_id
        assert contact_id is not None  # guaranteed by disposition == "handled"
        if parse.matched_intent == "set_attention":
            assert parse.attention_level is not None
            found = set_attention(
                self.store, contact_id, parse.attention_level, source="player"
            )
            if not found:
                return [f"no such contact: {contact_id}"]
            # `handle_line`'s/`_handle_brain_reply`'s own tail `_print` call
            # is what actually records this; only a *successful* readback
            # plants a mention (a "no such contact" line above must not
            # plant a referent for an id that does not resolve, the same
            # rule every other failure line follows).
            self._pending_mentions = [
                Mention(kind="contact", id=contact_id, t_sim=now_sim)
            ]
            return [render_readback(parse.attention_level, contact_id).text]
        if parse.matched_intent == "describe_contact":
            speech = render_contact_report(
                self.store, contact_id, now_sim, self.enrichment
            )
            if speech is None:
                return [f"no such contact: {contact_id}"]
            self._pending_mentions = [
                Mention(kind="contact", id=contact_id, t_sim=now_sim)
            ]
            return [speech.text]
        return []

    def _handle_inject_urgent(
        self, line: str, now_sim: float
    ) -> tuple[list[str], bool]:
        parts = line.split(maxsplit=2)
        if len(parts) != 3:
            return ["usage: !inject-urgent <contact_id> <text>"], False
        _, contact_id, text = parts
        speech = route_event(
            self.store, UrgentCall(contact_id=contact_id, text=text), now_sim
        )
        if speech is None:
            return [], False
        # `route_event` always returns a non-`None` `OutgoingSpeech` for an
        # `UrgentCall` (see that function's own body), and always with
        # `bypass_gate=True` -- read straight off the result rather than
        # re-deriving it, so this stays the single source of truth.
        return [speech.text], speech.bypass_gate

    def _voiced(self) -> bool:
        """Whether a line printed now is also handed to speech."""
        return (
            self.speech_worker is not None or self.speech_client is not None
        ) and not self.silenced

    def _print(
        self,
        lines: list[str],
        now_sim: float,
        bypass_gate: bool = False,
        attack_run_fields: dict[str, object] | None = None,
        correlation_id: str | None = None,
        mentions: list[Mention] | None = None,
        confirm: PendingConfirmation | None = None,
        record_as_last_message: bool = True,
        override_silence: bool = False,
        repair: PendingRepair | None = None,
        target_choice: PendingTargetChoice | None = None,
    ) -> None:
        """Prints each line to `output` and, when `speech_client` is
        configured, pushes the same line to the TTS audio pipeline
        (`AudioAdapterClient.push_speech`, `POST /speak`) -- the single
        funnel point every path that produces spoken text (`handle_line`,
        `drain_events`) goes through, so the sink needs no separate "what
        to push and when" logic to write or desync from what's printed. A
        failed push must not raise and must not stop the remaining lines in
        this batch from being printed/pushed/spoken.

        `bypass_gate` is threaded straight through as `push_speech`'s
        `urgent` argument -- the aircraft-layer's `AudioPlaybackSender` is
        what actually preempts routine playback for it. Two sources set it:
        an injected urgent call, and `handle_command`'s own flight-rule
        dispatch branches (a flight-category rule's readback while he has
        controls) -- one "skip the queue" mechanism, not two.

        `now_sim` is needed for exactly one thing here: when `bypass_gate`
        is True, this call is an urgent line that just pre-empted whatever
        the scheduler thought was in flight (`AudioPlaybackSender.
        interrupt`, on the real audio path, clears the routine queue and
        kills in-flight playback) -- `self.scheduler.note_urgent` resets
        `busy_until_sim` to the urgent line's own duration so the scheduler
        does not keep believing a routine line the audio layer has already
        destroyed is still playing. This loops over `lines` rather than
        assuming one urgent line, so it degrades correctly if that changes.

        **`self.silenced` gates speech only** -- `output` is untouched by
        it, since the use case is audio specifically ("during radio
        traffic", "near a friendly airbase"); the crew-text surface keeps
        working. The gate applies regardless of `bypass_gate`: an injected
        urgent call is suppressed exactly like a routine line while
        silenced -- the user's chosen reading of "absolute silence" (see
        `CrewConsole.silenced`'s own field docstring for the tradeoff).
        `speech_log_sink` and the scheduler bookkeeping (`note_urgent`/
        `note_reply`) below are **not** gated: they record what Petrovich
        *decided* to say, independent of whether it was actually voiced --
        "suppressed, not deferred": the scheduler keeps pacing choices as
        if each chosen line had been spoken, so nothing backs up to be
        dumped once silence ends.

        `attack_run_fields` is threaded straight through to
        `speech_log_sink` for every line in this call -- meaningful only
        for `drain_attack_run`'s own always-one-line call, `None` for every
        other caller.

        `correlation_id` identifies which command/transcript produced this
        line -- `None` for F10/typed dispatch and every push-lane line
        (callouts, attack-run guidance), which have no voice origin to
        correlate against. A voiced line without one gets a minted id, so
        its playback end can be matched (`AC-B6`, `scheduler.playback`):
        every voiced line is registered there, every unvoiced one holds
        for its estimate. The push is timed with `time.monotonic()`
        regardless of whether `correlation_id` is set; `push_sent_wall`/
        `push_acked_wall` are ordinary wall-clock, kept for
        ordering/context only (this process and audio-adapter are not
        assumed to share a clock) -- `push_duration_s`, derived from the
        monotonic bracket, is the trustworthy number. All three stay `None`
        when nothing was pushed (`speech_client` unset, or `self.silenced`).

        `mentions` records *this* call's subject(s) into
        `self._referent_memory` once per call, not once per line -- every
        line in `lines` is one logical reply/line-batch about the same
        subject(s). Recorded only when `lines` is non-empty: a call that
        ends up speaking nothing (an empty deferred-readback tail call, the
        common case once `_speak_or_defer` has already queued the real one)
        must not plant a referent for a line nobody heard.

        **With `speech_worker` configured, the push moves off whichever
        thread calls this method.** `self.speech_worker.enqueue(...)`
        returns immediately; the worker thread does the timed
        `push_speech` call and the connection-reporter bookkeeping, and
        deposits a result `CrewConsole.drain_speech_results` later drains
        **on the poll thread** to call `speech_log_sink` with the real
        timings -- not here, because that sink's own closure
        (`body._speech_log_sink`) reads poll-thread-owned state live and is
        only safe to call from that thread. `self.silenced` still gates
        whether anything is enqueued at all -- a silenced line is never
        queued, so it falls through to this method's own synchronous
        `speech_log_sink` call with `push_sent_wall`/`push_acked_wall`/
        `push_duration_s` all `None`. Without `speech_worker` configured,
        the push is the synchronous `speech_client.push_speech` call below.

        **`last_message` recording.** `record_as_last_message` (default
        `True`) lets a caller mark its own call as not eligible --
        `_handle_say_again` passes `False` on every branch, since "say
        again" is a *read* of `self.last_message`, never a write to it
        (this keeps "Unable, silence."/"Unable, nothing to repeat." from
        clobbering the real content behind them, and keeps a chain of
        several consecutive "say again"s idempotent). `confirm`, when set,
        is the `PendingConfirmation` this message *was* (the confirm band's
        own question, or the OBSERV-off confirm flow's), captured once here
        so a later "say again" can re-arm it (`_handle_say_again`'s own
        docstring) -- `None` for every ordinary line.

        **Recording is gated the same way the speech push itself is**
        (`not self.silenced`, or `override_silence` for the one line that
        uses it): a line `_print` never actually handed to speech was never
        heard, and must never become what a later "say again" repeats.
        `override_silence` exists for exactly one caller,
        `_handle_say_again`'s own "Unable, silence." line -- the one stated
        exception to "absolute silence" (user's rule: the pilot's direct
        answer to his own "say again" is spoken even while silenced;
        silence itself stays on, and `record_as_last_message=False` on that
        same call keeps the exception from also overwriting the real
        content behind it). Do not generalise `override_silence` to any
        other call site without the same review this one exception had."""
        if (
            record_as_last_message
            and lines
            and (not self.silenced or override_silence)
            and lines != [render_say_again().text]
        ):
            self.last_message = LastSpokenMessage(
                lines=list(lines),
                urgent=bypass_gate,
                confirm=confirm,
                mentions=mentions,
                repair=repair,
                target_choice=target_choice,
            )
        if lines and mentions:
            self._referent_memory.record(mentions, now_sim)
        for line in lines:
            if self.output is not None:
                print(line, file=self.output)
            push_sent_wall: float | None = None
            push_acked_wall: float | None = None
            push_duration_s: float | None = None
            deferred_to_worker = False
            voiced = self._voiced() or (
                override_silence
                and (self.speech_worker is not None or self.speech_client is not None)
            )
            # Every voiced line carries an id, so its playback end can be
            # matched (`AC-B6`); minted in capture's own format.
            line_correlation_id = (
                correlation_id
                if correlation_id is not None or not voiced
                else uuid.uuid4().hex[:12]
            )
            estimate_s = estimate_speech_duration_s(line)
            playback = self.scheduler.playback
            if bypass_gate:
                playback.clear()
            if voiced:
                assert line_correlation_id is not None
                playback.register(line_correlation_id, now_sim, estimate_s)
            else:
                playback.hold(now_sim + estimate_s + INTER_UTTERANCE_GAP_S)
            if self.speech_worker is not None:
                if voiced:
                    self.speech_worker.enqueue(
                        line, bypass_gate, line_correlation_id, attack_run_fields
                    )
                    deferred_to_worker = True
            elif self.speech_client is not None and voiced:
                assert line_correlation_id is not None
                push_sent_wall = time.time()
                t0 = time.monotonic()
                try:
                    self.speech_client.push_speech(
                        line, urgent=bypass_gate, correlation_id=line_correlation_id
                    )
                except AudioAdapterError as exc:
                    playback.ended(
                        line_correlation_id, "dropped", now_sim, remote=False
                    )
                    # Audio-adapter unreachable is the default-path case
                    # (speech is unconditional), not a rare opt-in failure --
                    # report through the shared reporter (warn-once-on-
                    # transition) instead of a full traceback on every push,
                    # which would flood the log the moment a sortie starts
                    # before audio-adapter does.
                    if self.audio_adapter_reporter is not None:
                        self.audio_adapter_reporter.report_failure(exc)
                    else:
                        logger.warning(
                            "speech push failed for crew-text line (continuing)",
                            exc_info=True,
                        )
                else:
                    if self.audio_adapter_reporter is not None:
                        self.audio_adapter_reporter.report_success()
                push_duration_s = time.monotonic() - t0
                push_acked_wall = time.time()
            if self.speech_log_sink is not None and not deferred_to_worker:
                try:
                    self.speech_log_sink(
                        line,
                        bypass_gate,
                        attack_run_fields,
                        line_correlation_id,
                        push_sent_wall,
                        push_acked_wall,
                        push_duration_s,
                    )
                except Exception:
                    # Deliberately broad: a debug log must never be the reason
                    # Petrovich stops talking.
                    logger.warning(
                        "speech log sink failed for crew-text line (continuing)",
                        exc_info=True,
                    )
            if bypass_gate:
                self.scheduler.note_urgent(now_sim, line)
            else:
                # Every reply (a readback or a report) claims the channel for
                # its own spoken duration, so a routine callout cannot queue
                # immediately behind one. `note_reply` extends (`max`), never
                # preempts, so a scheduler-drained callout line (already
                # accounted for by `CalloutScheduler.tick` itself) calling
                # this again is a harmless no-op, not a double-charge.
                self.scheduler.note_reply(now_sim, line)
