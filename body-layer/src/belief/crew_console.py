"""`CrewConsole` -- the typed-input/printed-output crew session (`plans/
bl5a-text-mode-crew-interaction/plan.md` Stage 4), simulating the player-
facing text channel a real SRS transport will eventually replace (PB-7/PB-8).

**Deliberately not an extension of `belief.console.Console`** (that module,
and the `--console` debug mode that drove it, were removed entirely by
`BL-B96`, `plans/default-crew-pipeline/plan.md` -- its own docstring was
explicit that it was a developer debug tool, one command mapping to one
`belief.tools` call, terse and tool-shaped, not conversational).
`CrewConsole` is the opposite kind of surface and is now the only one:
it runs typed sentences through `belief.utterance.parse_utterance`'s
grammar instead of fixed verbs, and it speaks *proactively* (`drain_events`)
in a way the debug console never did. See the plan's "Module boundary"
decision for the full argument.

**Dispatch** is by wake word first (`plans/brain-tool-calls/plan.md` D4),
then by `belief.utterance.parse_utterance`. An **addressed** line
("Petrovich, ...") always becomes a brain turn (`_start_brain_turn`) --
`parse_utterance` still runs, but only as a hint carried in the escalation
payload, never acted on directly, even when it resolves cleanly. An
**unaddressed** line that `parse_utterance` resolves (`"handled"`) acts
directly (`belief.tools.set_attention`/`describe_contact`) and speaks a
body-written template -- no brain call, unchanged from before this plan
(E1). An unaddressed line `parse_utterance` cannot resolve is answered
deterministically by `_handle_unaddressed_miss` (U1) -- "which one?" over
whatever candidates the grammar found, otherwise "say again" -- never a
brain call either; this supersedes the plan's own predecessor
(`plans/inbound-speech/plan.md`), which escalated this case and relied on
`belief.escalation.handle_player_utterance`'s stand-in `BrainClient`s
turning it into silence.

**`drain_events`.** Called once per poll, after each `ContactStore.tick()`,
it delegates to `self.scheduler.tick` (`belief.callouts.CalloutScheduler`, `plans/
callout-scheduling/plan.md`) rather than rendering every currently-
unacknowledged event itself. The scheduler picks **at most one** thing to
say per call -- re-rendered from current belief the instant it is chosen,
never pre-rendered ahead of time -- which is the fix for the "callouts
backlogged" sortie finding: nothing is ever spoken later than the moment it
was decided true. See `belief.callouts`' own module docstring for the full
design (speech-time scheduling, sim-time occupancy, report-space
aggregation).

**`handle_command`.** The single dispatcher for every player command
token, through the same `_print` funnel `handle_line`/`drain_events`
already use. Originally `plans/f10-crew-commands/plan.md`'s second,
non-text input surface for DCS F10 radio-menu tokens; that transport
(`aircraft_client.get_f10_commands`, the Hook script, the collector-side
receiver/queue) was removed entirely by `BL-B96` -- voice is now the only
transport that reaches this method, and `CrewConsole` still has no
separate "what the transport says" path to keep in sync with typed/spoken
output.

**Watch is a cancellable standing mode, coexisting with scan.**
(`plans/watch-as-standing-mode/plan.md`, fixing a 2026-09-21 sortie finding:
`_handle_watch_nearest` used to call `belief.tools.set_attention` directly,
registering nothing "Cancel Task" could ever find -- "watch closest" then
"cancel task" reported "nothing to stop".) `_handle_watch_nearest` now also
registers a `belief.tasks.PendingIntent` of kind `"watch_contact"`
(`belief.tools.watch_contact_task`) when `self.tasks` is configured. A
`watch_contact` task has no success/timeout lifecycle -- unlike
`scan_area`, watching does not "succeed" or "time out" -- it just persists
until cancelled. It is independent of `scan_area`'s own task, so scan and
watch can be commanded and cancelled without either disturbing the other
(`body._active_gaze` only ever reads `scan_area` tasks). Because one F10
"Cancel Task" item has no vocabulary to say *which* standing mode to end,
`_handle_cancel_task` cancels every currently-governing kind at once
(`_active_tasks_by_kind`) rather than guessing -- see that method's own
docstring for the full reasoning.

**`!inject-urgent <contact_id> <text...>`.** Stage 5's manual bypass_gate
proof (the plan's accepted decision: no real threat-detection channel
exists yet, so this is a clearly-labelled test harness, not a production
intent or a detector). Constructs a `belief.speech.UrgentCall` and routes it
through the same `route_event` gate the proactive path uses, demonstrating
ordering/pre-emption without pretending a real missile-launch/tracer
detector exists.

**`silence`.** (`plans/silence-command/plan.md`, user direction
2026-10-04.) "Make Petrovich not talk until my next command" -- **absolute**:
nothing is spoken while silenced, not even an urgent threat callout, a
deliberate choice made after showing the user the consequence in those
terms. One fixed word acknowledges the command (`speech.render_silence_ack`),
then nothing else until a real command -- a spoken token, or a free-text
utterance the grammar actually resolves -- ends it; stray speech recognised
as nothing does not. See `_handle_silence`'s own docstring for the full
account, including why `self.silenced` gates `_print`'s `speech_client` push
alone, never `output`.

**One stated exception (`[[BL-B157]]`, amended 2026-12-12):** "say again"
while silenced is answered with "Unable, silence." spoken aloud, via
`_print`'s `override_silence` parameter -- the pilot's own direct answer to
his own "say again", scoped to that one call site. It does not end silence
and no other line is let through; see `_handle_say_again`'s and `_print`'s
own docstrings.

**On the ground, Petrovich does not scan** (`plans/radio-check/plan.md`,
`[[BL-B82]]`, user direction 2026-10-19, replacing the `plans/
spu8-intercom/plan.md` Stage 5 on-ground silence default above). The gate
itself lives in `body.py`'s two poll loops (ownship AGL against
`ON_GROUND_AGL_THRESHOLD_M`, below), not here -- this class only answers
for it: `self.on_ground`, set every poll the same way `enrichment` is,
makes `handle_command` answer any `_LOOK_COMMAND_TOKENS` member with
"Unable, on the ground." (understood, not doable) rather than dispatching
it, while every other command -- including `radio_check`/`greeting`,
`[[BL-B81]]` -- is heard and answered normally."""

from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, Literal, TextIO, cast

import tuning
from aircraft_client import AircraftLayerClient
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
from belief.brain_reply import (
    validate_brain_reply,
    validate_tool_call,
    validate_turn_final,
)
from belief.callouts import (
    CALLOUT_GROUP_CLOCK_SPAN_HOURS,
    CalloutScheduler,
    group_facts,
    report_priority,
)
from belief.classification import AIR_DEFENSE_OP_CLASSES, parent_class_of
from belief.contacts import ContactStore
from belief.crew_state import CrewState
from belief.effector_sequences import EffectorTable
from belief.enrichment import EnrichmentContext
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
    MAX_IAS_KMH,
    SPEED_STEP_KMH,
    AltitudeRef,
    FlightControlGoalRequest,
    FlightControlState,
    clamp_altitude,
    clamp_speed,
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
    OutgoingSpeech,
    UrgentCall,
    _contact_report_text,
    render_attack_run_off,
    render_cancel_readback,
    render_clear,
    render_confirm_request,
    render_contact_answer,
    render_contact_report,
    render_disambiguation,
    render_engage_readback,
    render_greeting,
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
    render_radio_check,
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
    BRAIN_COMMAND_SPECS,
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
from perception.cockpit_mask import COCKPIT_MASKS, STATION_CO_PILOT, STATION_PILOT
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
from rules.gates import check_gate

#: Below this altitude AGL in metres, Petrovich is treated as on the
#: ground: perception stops and a look command is refused rather than
#: dispatched -- too high false-grounds him during genuine low-level/NOE
#: flight, too low lets him scan while the aircraft is still sitting on
#: the ramp. Used by `body.py`'s two poll loops and by
#: `CrewConsole.on_ground`/`_LOOK_COMMAND_TOKENS` above. A guessed
#: placeholder pending live-flight calibration -- same
#: debt class as `mission_phase.WAYPOINT_CAPTURE_RADIUS_M` -- since no
#: weight-on-wheels signal exists anywhere in this codebase; this is
#: `alt_agl_m` against a placeholder value, not a real ground-contact
#: sensor. Do not treat as validated. Wired through `tuning.py` by
#: `[[BL-B82]]` (review, 2026-10-19): it now gates perception in two poll
#: loops plus look-command refusal, not just a one-shot silence default,
#: so it earns the mechanism per root `CLAUDE.md`'s rule even though its
#: own value is unchanged.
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

#: `[[BL-B81]]`'s typed-crew-text recognition for "radio check" and the
#: four greetings -- checked in `handle_line` before it falls through to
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

#: `greeting`'s closed slot vocabulary -- `_handle_greeting`'s valid-value
#: check and `handle_line`'s own match both key off this one set.
_GREETING_TIMES_OF_DAY: frozenset[str] = frozenset(
    {"morning", "day", "evening", "night"}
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
#: RelativeSector` -- the ownship-relative half of the F10 scan vocabulary
#: (`plans/f10-command-vocabulary/plan.md` D1/D4). Also doubles as the
#: readback's spoken sector phrase.
_RELATIVE_SCAN_TOKENS: dict[str, RelativeSector] = {
    "scan_ahead": "ahead",
    "scan_left": "left",
    "scan_right": "right",
    "scan_full": "full",
}

#: Spoken phrasing for `_RELATIVE_SCAN_TOKENS`' sectors -- `render_scan_
#: readback`'s `sector_label` argument. `"full"` reads as "the full forward
#: arc" rather than the bare token, since "scanning full" alone reads oddly.
#: Articles dropped 2026-09-23 (user, from the five-fix sortie): "scanning
#: to the left" became "scanning left". Radio brevity is the register, not a
#: style preference -- an intercom is a channel one person occupies at a
#: time, and every article spends a slice of it carrying nothing.
_RELATIVE_SCAN_LABELS: dict[RelativeSector, str] = {
    "ahead": "ahead",
    "left": "left",
    "right": "right",
    "full": "full arc",
}

#: `scan_bearing_n`/... -> `belief.attention.Sector` -- the compass-absolute
#: half of the F10 scan vocabulary. Token suffixes match `Sector`'s own
#: literals lowercased, so this table is also how the token string is
#: parsed (no separate regex needed).
#: A local `_AIR_DEFENCE_OP_CLASSES` was declared here until 2026-10-11 --
#: a hand-enumerated copy, British spelling -- and is now
#: `belief.classification.AIR_DEFENSE_OP_CLASSES`, the one copy
#: (`BL-B51`). Its `<=` drift guard moved with it, from
#: `tests/test_crew_console.py` to `tests/test_classification.py`, so this
#: module's own tests no longer carry the only mechanism that could notice
#: `object_model` growing.
#:
#: **The reason this copy existed is recorded because it still holds**:
#: "which classes a *crew command* treats as air defence" is a
#: command-vocabulary question and not a property of the object model, so
#: `object_model` was the wrong home for it. The lattice module is the
#: right one -- the set is resolved through `parent_class_of`, which lives
#: there. A future `watch armour` would still declare its own set rather
#: than reaching into `object_model`.
#:
#: **`OP_LRSAM` was missing from this copy until 2026-09-24**, so "watch
#: nearest air defence" silently could not select an S-300 -- the one
#: emitter the vision calibration found visible out to 8.89 km, i.e. the
#: single contact this command most needed to return. That is the drift
#: `BL-B51` is about: the copy was written when `object_model`'s profile
#: table genuinely had no long-range SAM entry, and a set enumerated by
#: hand against another module's contents has no mechanism to notice when
#: that module grows.

#: The classification lattice levels at which an air-defence claim is
#: actually *known* rather than guessed -- `belief.classification.
#: SpecificityLevel`'s `CLASS` and `TYPE`, lowercased as
#: `tools._classification_facts` reports them.
_KNOWN_CLASS_LEVELS: frozenset[str] = frozenset({"class", "type"})

#: `_resolve_follow_target`'s descriptor -> `OP_*` class map (`plans/
#: watch-reporting/plan.md` Decision 2b-ii) -- `audio_adapter.vocabulary.
#: DESCRIPTOR_WORDS`'s hand-synced mirror on this side of the seam
#: (module independence -- body-layer cannot import `audio-adapter`).
#: `"sam"` maps to all three tiers deliberately: the descriptor vocabulary
#: is deliberately coarser than `speech._OP_CLASS_DISPLAY`'s three spoken
#: SAM words (Decision 4c's own finding that the `OP_SRSAM` bucket alone
#: spans a 4x range), since a pilot saying "follow SAM" has not yet
#: resolved which tier it is -- that is exactly what `follow` is for.
#: `"group"` is deliberately absent here -- it is not a classification
#: match at all, see `_descriptor_score`'s own `"group"` branch.
_FOLLOW_DESCRIPTOR_OP_CLASSES: dict[str, frozenset[str]] = {
    "armor": frozenset({"OP_ARMORED"}),
    "truck": frozenset({"OP_TRUCK"}),
    "infantry": frozenset({"OP_INFANTRY"}),
    "sam": frozenset({"OP_SRSAM", "OP_MRSAM", "OP_LRSAM"}),
    "aaa": frozenset({"OP_SPAAG", "OP_ZU23"}),
    "ship": frozenset({"OP_SHIP"}),
}

#: **Every weight and both thresholds below are guesses, uncalibrated in
#: the same way `callouts.SPEECH_RATE_WPS` is** (`plans/watch-reporting/
#: plan.md` Decision 2b-iii's own framing). `_resolve_follow_target` is a
#: stopgap for a brain-layer capability the user named explicitly -- when
#: free-text targeting arrives, delete the resolver and these constants
#: with it; do not tune them as if they modelled anything real.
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
#: unlike an uncertain clock estimate (Decision 2b-iii's own "a pilot's
#: eyeball estimate of which hour it sits in is routinely an hour out").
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

#: Every F10 scan command's fixed `belief.tools.scan_area` reason (Stage 6)
#: -- an F10 button supplies no free-text justification the way a typed
#: `scan-area` command's trailing `reason` argument does.
_SCAN_COMMAND_REASON = "F10 scan command"

#: `report_clock_<p>` -> the ownship-relative hour, for `handle_command`'s
#: dispatch and `_describe_token_for_confirm`'s fallback description
#: (`plans/voice-command-completeness/plan.md` Stage 2). The nine forward
#: hours `audio-adapter/src/vocabulary.py`'s `FORWARD_CLOCK_POSITIONS`
#: recognises -- deliberately not all twelve, for the same reason that
#: table gives: Petrovich cannot see behind the aircraft, so a report about
#: an hour he has no honest answer for is not worth wiring (the clock
#: family is safe by construction, see `_handle_report`'s own docstring).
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

#: `scan_clock_<p>` -> the ownship-relative hour to scan (Stage 5,
#: `plans/voice-command-completeness/plan.md` Decision 5) --
#: `_CLOCK_REPORT_TOKENS`'s direct sibling for the `scan` verb rather than
#: `report`, same nine forward hours for the same no-omniscience reason
#: (Petrovich cannot see behind the aircraft, so scanning an hour he has
#: no honest answer for is not worth wiring). This is the fine-grained
#: ownship-relative vocabulary `_RELATIVE_SCAN_TOKENS` lacks: `left` spans
#: three o'clock hours (11, 10, 9), and there was previously no way to say
#: "just there" relative to the nose.
_CLOCK_SCAN_TOKENS: dict[str, int] = {
    f"scan_clock_{p}": p for p in (8, 9, 10, 11, 12, 1, 2, 3, 4)
}

#: `[[BL-B172]]` -- the `reason` a `scan_boresight` task carries
#: (`tools.scan_area`'s reason parameter), which is how `body.
#: _active_gaze` tells a boresight scan (12 o'clock leg *plus* the HUD
#: search box) from a plain "scan twelve o'clock" (leg only).
BORESIGHT_SCAN_REASON = "scan boresight command"

#: `[[BL-B82]]`'s "look commands" -- tokens whose job is to direct a new
#: visual search, refused with "Unable, on the ground." while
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
    set(_RELATIVE_SCAN_TOKENS)
    | set(_BEARING_SCAN_TOKENS)
    | set(_CLOCK_SCAN_TOKENS)
    | {
        "scan_bearing_deg",
        # `[[BL-B172]]` -- "scan boresight" directs a new visual search
        # exactly like the scan families above.
        "scan_boresight",
        "watch_nearest",
        "watch_nearest_air_defence",
        "follow",
        # `look <where>` (`plans/9k113-scan-procedure/plan-stage2.md`) --
        # the explicit 9K113 request shares the same "on the ground,
        # perception is not running" refusal every other look command
        # already gets.
        "point",
    }
)

#: `plans/9k113-scan-procedure/plan-stage2.md`'s "Supersession" table --
#: every command class whose dispatch must replace or cancel a pending-
#: on-OBSERV or already-running `look <where>`. `handle_command` sets
#: `point_request_transition = "clear"` for any of these *before*
#: token-specific dispatch runs, so `_start_point`'s own "start" write
#: (for a second `look`) lands after it in the same call -- a clear
#: immediately followed by a start, net effect "replace" (the plan's own
#: "one write" framing).
#:
#: **Every scan/look token** (sector/bearing/clock families, `point`
#: itself) **plus the explicitly task-changing/destructive tokens** the
#: plan's table names: `cancel_task`/`cancel_scan`/`cancel_watch` (cancel
#: outright), `watch_nearest`/`watch_nearest_air_defence`/`follow`/
#: `select_target`/`engage`/`disengage`/`drop_target`/`step`
#: (task-changing -> replace/cancel). **Deliberately excludes**
#: `observ_on`/`observ_off`/`weapons_armed`/`weapons_safe` (run normally,
#: no dispatch-level cancel -- `observ_off` already tears a running
#: bounded look down as a side effect of `optic_policy._back_to_home`'s
#: own `[[BL-B98]]` rule, not because this set says so), `report`/
#: `describe`/`where_is_it`/`mark_here`/`mark_target` (pure queries/
#: mission-memory writes, no task-state change), and `silence` (gates
#: `_print` only, named and settled 2026-10-25 -- the plan's one flagged
#: case, not a default).
#:
#: **The `point.scan` Lua rule action clears it too** (`CrewConsole.
#: scan_point`), being a scan like the tokens above -- set inside the
#: action rather than via this set, since a rule's token is not a fixed
#: command token. A rule wanting both calls `point.scan` before
#: `point.sight`, so the sight's own start lands after the clear.
_POINT_LOOK_SUPERSEDING_TOKENS: frozenset[str] = frozenset(
    set(_RELATIVE_SCAN_TOKENS)
    | set(_BEARING_SCAN_TOKENS)
    | set(_CLOCK_SCAN_TOKENS)
    | {
        "scan_bearing_deg",
        "scan_boresight",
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
#: audio-adapter sends, which is what catches a drift across the seam
#: (`plans/crew-query-path/plan.md` Decision E).
_SECTOR_FOR_WORD: dict[str, Sector] = {
    word: sector for sector, word in _SECTOR_SCAN_LABELS.items()
}

#: The slotted query's `how far` slot -> `(lo, hi)` slant-range bounds in
#: metres, from decision 12's own numbers: *near* < 2 km, *medium* 2-5 km,
#: *far* 5 km+. The 2 000 / 5 000 boundaries are **the only two constants
#: this feature introduces** besides `speech.REPORT_SUMMARY_MAX_WORDS`
#: (`plans/crew-query-path/plan.md`'s constant inventory) -- everything else
#: reuses a table or bound that already existed.
#:
#: **The band filters, it does not merely sort** (Q1, user 2026-10-08:
#: *"filter"*). A tank at 2.1 km goes unmentioned to a pilot who asked
#: about *near*; he can ask a wider band, and shorter answers were the
#: point of the whole feature.
#:
#: Hand-synced mirror of `audio_adapter.vocabulary.BAND_WORDS`' three band
#: names (Decision E) -- the spoken synonyms live on that side, since a
#: recogniser has no business knowing metres, and the numbers live here,
#: since the adapter has no business knowing ranges. Each side tests its
#: own table's membership.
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

#: At most this many groups are spoken in one report, joined into one
#: utterance (`plans/voice-command-completeness/plan.md` Decision 1b) --
#: an uncalibrated placeholder pending a live sortie's judgment on whether
#: three groups is useful or too long to sit through (that plan's
#: "Decisions Requiring User Input" item 3), isolated here so retuning it
#: never touches `_handle_report`'s own logic.
REPORT_MAX_GROUPS: Final[int] = 3


@dataclass(frozen=True, slots=True)
class ReportScope:
    """What one report is *about* -- `CrewConsole._report_scope`'s result
    (`plans/crew-query-path/plan.md` Decision B/C).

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
    busy at command time (Stage 6, `plans/voice-latency-instrumentation/
    plan.md`) -- the F8 2026-10-20 sortie's "several seconds pass... but
    this is several seconds late" finding, extended per the user's own
    "all of them" to every command whose readback states current belief
    about a position: `select_target`, `mark_target`, `step`, `follow`,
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
    memory mark) already happened at command time, exactly as before --
    only the *speaking* of the readback is deferred."""

    correlation_id: str | None
    queued_since_sim: float
    render: Callable[[float], list[str]]
    #: `[[BL-B102]]` -- the referent-worthy subject(s) this readback is
    #: about, captured here (not on `self._pending_mentions`, which the
    #: next dispatch would overwrite before this entry is ever drained)
    #: so `drain_pending_positional_replies`'s own `_print` call records
    #: the same mention it would have recorded had the channel been clear.
    mentions: list[Mention] | None = None
    #: `plans/brain-tool-calls/plan.md` R6/Co-moving Fields -- which brain
    #: turn (`BrainTurn`, keyed by `utterance_id` on `CrewConsole.
    #: _brain_turns`) this readback belongs to, if any. `None` for every
    #: readback a phrasebook command defers today (Stage 1 never sets
    #: this to anything else: no brain command dispatches through
    #: `handle_command` yet). Once Stage 3 wires a brain command's own
    #: dispatch, a new addressed utterance superseding that turn must
    #: also drop any readback still waiting here for it -- a stale
    #: position re-rendered for a question the pilot has already
    #: replaced is exactly E5's "never answers a question the pilot has
    #: since replaced."
    brain_turn_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolStep:
    """One round of a brain turn's tool loop -- `plans/brain-tool-calls/
    plan.md` D1/D3: `args` is the already-D3-validated argument dict (the
    exact value `belief.tool_api.BrainTool.invoke` was called with, never
    the model's raw, unvalidated one), and `observation` is the plain-text
    result shown back to the model next round -- either a `ToolObservation
    .summary` or an `"invalid: <why>"` string. This is what rides the
    wire on every continuation POST (`EscalationPayload.steps`, D1:
    brain-layer is stateless across rounds) and what `validate_tool_call`'s
    repeated-call check reads back against."""

    tool: str
    args: dict[str, object]
    observation: str


@dataclass
class BrainTurn:
    """One addressed utterance currently awaiting (or mid) a brain turn --
    `plans/brain-tool-calls/plan.md`'s fold of the former `_pending_
    escalations`/`_stand_by_spoken_for` pair into one object, keyed by
    `utterance_id` on `CrewConsole._brain_turns`. A new addressed
    utterance supersedes every older turn outright and silently (D3:
    brain-layer itself holds only one job at a time) -- see `CrewConsole.
    _pop_all_brain_turns`.

    `round`/`steps`/`offered`/`candidate_sets` are Stage 2's tool-loop
    fields, declared now so this fold happens once rather than twice --
    Stage 1 leaves them at their defaults, since no tool call exists yet
    to populate them, and Stage 1's own turns still go through the BR-1
    decider (`parse`/`transcript` are what that decider's reply gets
    revalidated against, the same job `_pending_escalations`' tuple
    value used to do)."""

    started_sim: float
    transcript: str
    parse: PartialParse
    addressed: bool
    round: int = 0
    #: Stage 2's real shape for the placeholder Stage 1 declared: one
    #: entry per round that called a tool (valid or not), oldest first --
    #: both the record `validate_tool_call`'s repeated-call check reads
    #: and the `steps` list re-sent on every continuation POST (D1:
    #: brain-layer is stateless across rounds).
    steps: list[ToolStep] = field(default_factory=list)
    #: Stage 2: every `*_ref` offered to the brain this turn (header refs
    #: plus each observation's own handles) -- D3's "every `*_ref` must
    #: be offered" check reads this.
    offered: set[str] = field(default_factory=set)
    #: Stage 2's real shape: each entry is one `find_*` call's own
    #: `(handle, text)` pairs, for D3's ambiguity-evidence rule --
    #: redefined from Stage 1's bare-id-tuple placeholder (that
    #: declaration's own docstring invited this) since the evidence test
    #: needs each candidate's identifying text, not just its id.
    candidate_sets: list[tuple[tuple[str, str], ...]] = field(default_factory=list)
    stand_by_spoken: bool = False
    correlation_id: str | None = None
    #: Stage 3 (`plans/brain-tool-calls/plan.md` D4's "header refs"):
    #: `(handle, text)` pairs for every contact `CrewConsole.
    #: _header_contact_refs` found in `_referent_memory`'s short window
    #: at the moment this turn started, fixed once rather than
    #: recomputed per round -- `offered`/`candidate_sets` above are
    #: seeded from this same value at turn start, so resending a
    #: *different* set on a later continuation round would disagree with
    #: what was already validated-offered. `_post_tool_continuation`
    #: resends this unchanged on every round's `situational_header`.
    #: Reviewer fix (`plans/brain-tool-calls/review.md`): when this set
    #: has >=2 members it is also pushed into `candidate_sets` at turn
    #: start (`_start_brain_turn`), so a final naming one of several
    #: header-offered contacts needs the same verbatim `because` evidence
    #: a tool-returned multi-candidate pick already needs -- a single
    #: header contact still gets the bare-pronoun no-evidence trust.
    header_refs: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class PendingPointRequest:
    """A `look <where>` queued while OBSERV was off, confirmed on, and now
    waiting for the sight to actually become usable (`plans/
    9k113-scan-procedure/plan-stage2.md`'s "State" section) -- `slots` are
    the original command's own parsed `where`/`distance_km` slots,
    carried across the wait exactly as `PendingConfirmation.slots` carries
    them across the confirm round trip. `requested_sim` is `POINT_READY_
    TIMEOUT_S`'s own clock."""

    slots: dict[str, int | str]
    requested_sim: float


@dataclass(frozen=True, slots=True)
class LastSpokenMessage:
    """`[[BL-B157]]`'s "say again" repeat target -- the latest message
    `_print` recorded (every call that produced at least one line is one
    logical message, the same granularity `_print`'s own `mentions`
    param already uses). First build repeats the latest *started*
    message, not "heard in full" -- `[[BL-B158]]`, deferred.

    `confirm` carries a snapshot of the `PendingConfirmation` this
    message *was*, if it was a confirm question, captured once at the
    moment it was first spoken (`_handle_say_again`'s own docstring/plan
    Decision D3) -- never read back from `self._pending_confirmation` at
    repeat time, since that field is already cleared by the time a
    "say again" reaches `handle_command` (any transcript inside the
    confirm window clears it unconditionally). Safe to hold a plain
    reference: nothing in this codebase mutates a `PendingConfirmation`
    object in place, only replaces or clears it wholesale."""

    lines: list[str]
    urgent: bool
    confirm: PendingConfirmation | None
    mentions: list[Mention] | None
    #: `[[BL-B166]]` -- the held command this message asked to complete, so
    #: a "say again" repeats the ask and restarts its window (E9).
    repair: PendingRepair | None = None
    #: `[[BL-B168]]` -- the target question this message asked, so a "say
    #: again" repeats it and restarts its window.
    target_choice: PendingTargetChoice | None = None


#: `descriptor_verdict`'s three outcomes. Named rather than booleans
#: because the middle one is the whole point: an unclassified contact is
#: neither a match nor a mismatch, and collapsing it onto either is what
#: this verdict exists to stop.
DescriptorVerdict = Literal["match", "unclassified", "wrong"]


def descriptor_verdict(descriptor: str, facts: dict[str, object]) -> DescriptorVerdict:
    """Whether `facts` answers to the spoken `descriptor` -- the shared
    three-way verdict behind both `follow`'s scoring and the slotted
    query's filtering (`plans/crew-query-path/plan.md` Decision B).

    Extracted from `CrewConsole._descriptor_score`, which now maps this
    verdict onto its weights and nothing else. **Both callers must read one
    predicate**: `report <descriptor>` and `follow <descriptor>` are the
    same resolution problem one step along -- same descriptor vocabulary,
    same lattice walk -- differing only in filter-versus-score, and D10's
    structured-candidate work is meant to improve this function rather than
    `_resolve_follow_target`, so that it improves both at once instead of
    improving one and diverging from the other (that plan's second-order
    effect 1).

    - `"match"` -- the held classification resolves, through `belief.
      classification.parent_class_of`, into the `OP_*` set this descriptor
      names. `"group"` is not a classification at all and keeps its own
      meaning: `cardinality.lo > 1`.
    - `"unclassified"` -- presence-level or no classification claim held.
      Decision 2b-iii's judgement, which D13's graceful-degradation rule
      repeats: *"he is pointing at a thing he believes is armour --
      matching it is right"*. So `follow` penalises it only lightly and
      the report **includes** it, hedged in the wording.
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
    compass `Sector`s (`plans/voice-command-completeness/plan.md` Decision
    3) -- `scan_bearing_deg(320)` reduces to `scan_bearing_nw`,
    `report_bearing_deg(5)` reduces to `report_bearing_n`. Per the user's
    2026-09-23 direction ("o'clock direction is enough, no need for x
    degrees granularity now"), the numeric bearing tokens act on exactly
    the same eight buckets `scan_bearing_*`/`report_bearing_*` already do
    -- no new geometry, no `AttentionArea.wedge_deg` use. `degrees` is
    assumed already a legal, 5-degree-multiple bearing (`audio_adapter.
    vocabulary.parse_bearing`'s own checksum already rejected anything
    else upstream of this call)."""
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
    """The transcript is just "cancel" (U4: inside a repair hold it drops
    the held command only, never a standing task)."""
    words = [w.strip(".,!?").lower() for w in transcript.split()]
    return words == ["cancel"]


def _describe_token_for_confirm(
    token: str, slots: dict[str, int | str] | None = None
) -> str:
    """A plain human phrase for `token`, for `belief.speech.
    render_confirm_request`'s `description` argument (Stage 2,
    `plans/inbound-speech/plan.md`, extended by `plans/
    voice-command-completeness/plan.md` Stage 2/3). Reuses `handle_command`'s
    own token->label tables (`_describe_task_for_speech`'s sibling, same
    "one table, two readers" idea) for every token this module now
    dispatches; anything outside that set falls back to the token name
    with underscores turned to spaces, which is honest rather than
    polished: there is no dispatch behind it yet for the confirm to be
    about.

    **`report_bearing_deg`/`scan_bearing_deg` say the quantised sector, not
    the number** (Decision 3 item 5: `"scan northwest, confirm?"`, never
    `"scan bearing 317, confirm?"`) -- the confirm prompt's job is to
    expose a misunderstanding, and repeating the raw number while the
    dispatch itself acts on a coarser bucket would hide the only
    discrepancy worth hearing, the same reasoning `render_scan_readback`'s
    own call site already follows. `slots["bearing_degrees"]` is only
    consulted for those two tokens; every other token ignores it."""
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
        # The slotted crew query's readback (`plans/crew-query-path/
        # plan.md`), modelled on the `follow` branch above: compose the
        # heard slots back into the phrase the pilot would recognise as
        # his own, in the order decision 12 gives them -- *what*, *where*,
        # *how far*. A slot this version does not yet filter on is still
        # read back, because the confirm prompt's job is to expose a
        # mishearing, and hiding a word Petrovich heard would defeat it.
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
        # `select target <what> <where>` (`plans/attack-run/plan.md`
        # Decision 14) -- same composition shape as the `report` branch
        # above, for the identical reason: the confirm prompt's job is to
        # expose a mishearing, so every slot heard is read back.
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
        # BL-B12 Stage 8 -- every heard slot read back, as above.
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
        # `step [<count>] left/right/near/far` (Decision 6) -- read back
        # the heard direction and count, the same "expose a mishearing"
        # job the other slotted branches above serve.
        direction = slots.get("direction") if slots is not None else None
        count = slots.get("count") if slots is not None else None
        parts = []
        if isinstance(count, int) and count > 1:
            parts.append(str(count))
        if isinstance(direction, str):
            parts.append(direction)
        return f"step {' '.join(parts)}" if parts else "step"
    if token == "engage":
        # `engage [<what> <where>] [weapon]` (Decision 15) -- same
        # composition shape as `select_target` above; the weapon slot is
        # read back too (it is accepted even though nothing consumes it).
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


#: The canonical "what has real dispatch behaviour in `handle_command`" set
#: (`plans/voice-command-completeness/plan.md` Stage 1) -- every token this
#: method actually branches on, `stop_talking`/`silence` included (each a
#: documented, deliberate no-readback-via-return-value no-op, not a gap --
#: both speak by calling `_print` themselves, inside their own handler,
#: rather than through `handle_command`'s shared tail call; see
#: `_handle_stop_talking`'s and `_handle_silence`'s own docstrings).
#: Excludes `wake_petrovich`/`cancel_nevermind` (handled above
#: `handle_command` entirely, per the module docstring -- this method
#: never even sees those two tokens). `[[BL-B157]]`: `say_again` **is**
#: a member -- it now has real dispatch behaviour here (an early branch,
#: not the generic `elif` chain), via `_handle_say_again`. `scan_bearing_deg`/
#: `report_bearing_deg` are included even though a missing
#: `slots["bearing_degrees"]` degrades them to a "say again" line rather
#: than raising, matching every other graceful-degradation branch in this
#: class. `test_crew_console.py` asserts every member of this set either
#: returns a non-empty result from `handle_command`, or is one of the two
#: documented no-return exceptions.
#: Testing aid (2026-11-28) -- the operator's "Fire Shturm" key binding:
#: `devices.WEAP_SYS` (6), `weapon_commands.Operator_LAUNCH_URS` (3036),
#: from `Mi-24P/Cockpit/Scripts/{devices,command_defs}.lua`. Binding-only
#: (no clickable element, no arg), so not in the effector registry.
_LAUNCH_DEVICE: Final = 6
_LAUNCH_CMD: Final = 3036
_LAUNCH_PRESS_S: Final = 0.5

DISPATCHED_COMMAND_TOKENS: frozenset[str] = frozenset(
    set(_RELATIVE_SCAN_TOKENS)
    | set(_BEARING_SCAN_TOKENS)
    | set(_CLOCK_REPORT_TOKENS)
    | set(_CLOCK_SCAN_TOKENS)
    | set(_BEARING_REPORT_TOKENS)
    | {
        "scan_bearing_deg",
        # `[[BL-B172]]` -- always a scan readback (or the no-world-model
        # line), so no no-return-value exemption is needed.
        "scan_boresight",
        "report_bearing_deg",
        "report_all",
        # `[[BL-B157]]` (D1) -- an early branch in `handle_command`, ahead
        # of the generic `elif` chain (`_handle_say_again` always returns
        # a non-empty line: the repeat, "Unable, silence.", or "Unable.").
        "say_again",
        # `[[BL-B168]]` -- "group N", dispatched ahead of the generic chain.
        "choose_group",
        # The slotted crew query (`plans/crew-query-path/plan.md`). Like
        # `scan_bearing_deg`/`report_bearing_deg` above it is included even
        # though every slot is optional: a zero-slot `report` is a legal
        # whole-scene query, and audio-adapter resolves a bare "report" to
        # `report_all` anyway, so this token only ever arrives with slots.
        "report",
        "watch_nearest",
        "watch_nearest_air_defence",
        "follow",
        # BL-14's standing attack-run target selection (`plans/attack-run/
        # plan.md` Decisions 2/14) -- `select_target` always returns a
        # readback or a "say again"/"no such contact" line; `drop_target`
        # delegates to `_handle_cancel_task`, which always returns
        # something (`_NOTHING_TO_STOP` at worst), so neither needs the
        # no-return-value exemption.
        "select_target",
        "drop_target",
        # BL-B12 Stage 8 -- always a readback or a "say again"/no-contact
        # line.
        "set_identification",
        # Stage 4/5 of the same plan -- `step` always returns a readback
        # or an `"say again"`/`render_unable` line; `engage` always
        # returns a readback or a "no target selected"/"no such contact"
        # line; `disengage` always returns `render_attack_run_off`'s one
        # line unconditionally. None needs the no-return-value exemption.
        "step",
        "engage",
        "disengage",
        # "where is it?" (`plans/attack-run-los/plan.md` F3) -- one of
        # the two documented no-return exceptions
        # (`NO_RETURN_VALUE_COMMAND_TOKENS`): `_handle_where_is_it`
        # always returns `[]` by design, the real readback spoken later
        # by `drain_where_is_it` once the poll loop supplies the inputs
        # (`AttackRunState`/`OwnshipState`/the resolving optic) this
        # class cannot reach synchronously.
        "where_is_it",
        # `BL-B64` Stage 2, direction §6 -- "Observ on"/"Observ off"; and
        # `BL-B66` Stage 4 -- "weapons armed"/"weapons safe". All four are
        # dispatched (every token here is), but since `[[BL-B119]]` each
        # one's own accepted-path line is spoken by the engine when its
        # sequence row completes, not returned here -- all four are in
        # `NO_RETURN_VALUE_COMMAND_TOKENS` below. `_handle_observ_on` is
        # the one case with a second, non-`[]` path: "Unable, guidance
        # unit not ready." on refusal, unchanged and out of `[[BL-B119]]`'s
        # scope.
        "observ_on",
        "observ_off",
        "weapons_armed",
        "weapons_safe",
        "cancel_task",
        "cancel_scan",
        "cancel_watch",
        "stop_talking",
        "silence",
        # `[[BL-B81]]` -- the radio check / greeting, an ordinary command
        # like any other: `_handle_radio_check` always returns one fixed
        # line, `_handle_greeting` a readback or a "say again" line for a
        # missing/unrecognised `time_of_day` slot. Neither needs the
        # no-return-value exemption.
        "radio_check",
        "greeting",
        # Testing aid (2026-11-28): "launch" presses the operator's Fire
        # Shturm button (WEAP_SYS 6 / Operator_LAUNCH_URS 3036) for
        # `_LAUNCH_PRESS_S`, to test whether a binding-only command is
        # writable via performClickableAction. Always returns a line.
        "launch",
        # `look`/`sight`/`what is [at] <where>` (`plans/
        # 9k113-scan-procedure/plan-stage2.md`) -- `_handle_point` always
        # returns a refusal/confirm-question/readback line unconditionally
        # (`render_unable`/`render_confirm_request`/`render_point_
        # readback`/`render_say_again`), never `[]`. No no-return-value
        # exemption needed.
        "point",
        # BL-16 mode 2 Stage P2a/P2b's own FLT/HVR goal vocabulary --
        # `level_flight`/`turn_heading`/`set_speed`/`speed_step`/
        # `set_altitude`/`altitude_step`/`hold_altitude`/`level_off` and
        # the seven HVRT tokens (`hvrt_translate_left`/`_right`/
        # `_forward`/`_back`/`hvrt_hold`/`hvrt_step_up`/`_down`) all moved
        # out of this static set in `[[BL-17]]` Stage 4 -- every one is
        # now a rule id (`config/rules/flight.lua`), dispatched through
        # `enabled_rule_ids`/`_handle_rule`, not this table. No fallback:
        # every pre-rules Python handler these replaced is deleted in the
        # same stage (D6/E5's "a ported rule fails to load" answer --
        # "Action file error.", never a silent revert to the old path).
    }
)

#: `handle_command`'s "this token's call returns `[]`, by design, never a
#: silent dispatch gap" set -- `test_dispatched_command_tokens_all_return_
#: something`'s own exemption list, pulled out as a named constant so the
#: test and `handle_command`'s early-return branches read the same
#: definition rather than two independently-maintained lists of two.
#: `observ_on`/`observ_off`/`weapons_armed`/`weapons_safe` (`[[BL-B119]]`)
#: are here on their accepted path only -- `_handle_observ_on`'s own
#: readiness refusal still returns a real line, so the regression test
#: this set feeds must call it with `sight_ready` already `True`.
NO_RETURN_VALUE_COMMAND_TOKENS: frozenset[str] = frozenset(
    {
        "stop_talking",
        "silence",
        "where_is_it",
        "observ_on",
        "observ_off",
        "weapons_armed",
        "weapons_safe",
    }
)


def _active_tasks_by_kind(tasks: list[PendingIntent]) -> list[PendingIntent]:
    """The single most-recently-created non-`"cancelled"` task per `kind`
    (`plans/watch-as-standing-mode/plan.md`) -- generalises `logger.
    _active_gaze`'s own "most recent wins" selection (there, scoped to
    `scan_area` alone for gaze purposes) to any kind, for `_handle_
    cancel_task`'s "what is currently governing" question. `tasks` is
    already insertion order (`TaskStore.tasks`'s own docstring), so a plain
    left-to-right overwrite into a per-kind dict leaves each kind's
    *latest* active task as the final value -- an older, superseded task of
    the same kind (e.g. a since-replaced `scan_area` command) is real
    history but not currently active by this definition, even though its
    own `status` may still read `"pending"`/`"succeeded"` rather than
    `"cancelled"`."""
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


#: `plans/brain-layer/plan.md` D8 -- how long an outstanding brain turn
#: waits for a reply before Petrovich speaks "stand by" once, purely
#: deterministically (no model involvement). A round guess at human
#: patience, tunable (`plans/brain-tool-calls/plan.md` D9) so a sortie can
#: adjust it without a redeploy.
STAND_BY_AFTER_S: Final[float] = tuning.real(
    "belief.crew_console.STAND_BY_AFTER_S", 2.0, lo=0.5, hi=10.0, status="agreed-guess"
)

#: How long an addressed utterance waits for a brain reply before
#: Petrovich gives up and speaks the turn's unable reason. Too low cuts
#: off a genuinely slow but still-coming answer; too high leaves the
#: pilot wondering whether he was heard at all. `plans/brain-layer/
#: plan.md` D4 originally used this same constant only to discard a reply
#: that finally arrived too late; `plans/brain-tool-calls/plan.md` D9
#: repurposes it as the turn's own budget, checked every poll regardless
#: of whether a reply ever comes, so that old discard check now mostly
#: fires on a reply whose own timestamp is already old by the time it
#: lands, not on the turn's wait time. `hi=60.0` is the user's own hard
#: ceiling ("no more than 1 minute"), enforced by the bound itself.
BRAIN_REPLY_MAX_AGE_S: Final[float] = tuning.real(
    "belief.crew_console.BRAIN_REPLY_MAX_AGE_S",
    20.0,
    lo=1.0,
    hi=60.0,
    status="agreed-guess",
)

#: `plans/brain-tool-calls/plan.md` D9/D5 -- the tool loop's own round
#: cap, declared now alongside the turn-budget constants it is bounded
#: by though nothing calls it until Stage 2 builds that loop. When
#: exceeded, a turn degrades to D3's ask/unable rather than looping
#: forever against a model that keeps calling tools.
BRAIN_MAX_TOOL_ROUNDS: Final[int] = tuning.whole(
    "belief.crew_console.BRAIN_MAX_TOOL_ROUNDS", 4, lo=1, hi=8, status="agreed-guess"
)

#: `BL-15` Stage 3 (`plans/bl15-mission-start/plan.md`, user direction
#: 2026-10-19: *"On error loud refusal is better."*) -- the fixed line
#: every player command gets while `CrewConsole.refused` is set, i.e.
#: while the live mission's theatre could not be resolved to a loaded
#: world-model store. Deliberately a single literal string, not a
#: template: the user's own wording, verbatim, so a pilot who hears it
#: twice (voice, text, overlay) hears exactly the same words each time.
WORLD_MODEL_NOT_LOADED_REFUSAL: Final[str] = "system error, world model not loaded"

#: `plans/effector-sequences/plan.md` D5/D6, BL-B90 Stage 2 -- the one-
#: shot spoken line for "at least one effector sequence/registry file
#: failed to load at startup," held until the SPU-8 intercom gate reads
#: open (`drain_config_error`). Same "verbatim user wording" posture as
#: `WORLD_MODEL_NOT_LOADED_REFUSAL`; the console banner (`body.py`'s
#: startup) is the primary channel for the actual file/reason detail --
#: this line is only the pilot-facing heads-up that something is wrong.
CONFIG_ERROR_LINE: Final[str] = (
    "System error, bad sequence file, see the logs. Petrobrain will "
    "continue, but some functionality may not work."
)

#: `[[BL-B118]]` (`plans/bl16-qnh-mission-start/plan.md`, "The closed loop"
#: step 4) -- the two fixed lines `drain_altimeter_qnh_failed` speaks once
#: `belief.altimeter_qnh_sync.advance_altimeter_qnh_sync` terminates in a
#: failed phase, held until the SPU-8 intercom gate reads open, same
#: deferral `CONFIG_ERROR_LINE` already uses. "Unable, <because>" --
#: this project's own convention for an action that is unavailable rather
#: than misheard.
ALTIMETER_QNH_NO_RESPONSE_LINE: Final[str] = (
    "Unable, operator altimeter not responding."
)
ALTIMETER_QNH_TIMEOUT_LINE: Final[str] = "Unable, altimeter pressure not set."

#: `[[BL-17]]` (`plans/speech-rules/plan.md` D6, U13) -- the one fixed
#: phrase for **every** rule-file failure, load-time or dispatch-time
#: alike: a pattern clash, a Lua syntax error, a bad `when.speech` call, a
#: Lua error while a handler runs. User, verbatim: *"Rule clash or lua
#: error etc -> std error log and say aloud 'action file error'"* -- one
#: fixed phrase, not a per-cause description; the stderr banner/log line
#: `body.py` writes alongside it is the actual file/reason detail, same
#: split `CONFIG_ERROR_LINE`'s own docstring describes for sequence files.
ACTION_FILE_ERROR_LINE: Final[str] = "Action file error."

#: BL-16 fail-loud (2026-11-20, `docs/acceptance/
#: 2026-11-20-sortie-feedback.md`) -- `body._resolve_command_reset`'s own
#: one-shot spoken line for "the aircraft layer is up but has not echoed
#: this process's reset epoch after `body.COMMAND_RESET_CONFIRM_
#: TIMEOUT_S`," held until the SPU-8 intercom gate reads open, same
#: deferral `CONFIG_ERROR_LINE` already uses. The likely cause (a stale
#: deployed `Export.lua`/`Petrobrain/*.lua`) goes in the `WARNING` log
#: line, not here -- this is only the pilot-facing heads-up.
COMMAND_RESET_STALE_LINE: Final[str] = "System error, aircraft scripts out of date."

#: `plans/bl15-mission-start/plan-stage2.md`, "Lines (mine -- change
#: freely)" -- the three proactive briefing-status lines, each held
#: (never dropped) while the SPU-8 intercom is closed, `silenced` is on,
#: or the channel is modeled busy (`drain_briefing_ready`/`drain_
#: briefing_unable`'s own shared gating), and
#: spoken at most once per mission -- same deferral `CONFIG_ERROR_LINE`
#: already uses, plus the channel-clear check neither that line nor any
#: of the other one-shot system lines above needs ("when nothing else is
#: being said," the plan's own wording). The fourth line the plan names
#: ("Unable, no briefing yet.") is not here -- it is `speech.
#: _UNABLE_TEMPLATES["NO_BRIEFING_YET"]`, the `briefing` rule's own fixed
#: `unable(...)` reply, not a proactive one-shot.
BRIEFING_READY_LINE: Final[str] = "Briefing ready."
UNABLE_BRIEFING_LINE: Final[str] = "Unable briefing."
#: `[[BL-B143]]` (`plans/waypoints/plan.md`, amendment 4) -- spoken once
#: after the brief page's "Send to Petrovich" has replaced his waypoints,
#: held until the intercom is open (user, 2026-12-13: *"queue Petrovich
#: to say "Commander, new waypoints received". (when ICS channel is
#: active)"*). Same gating as the briefing lines above, and the same
#: code-side exception to "wording lives in the rule file" (no event
#: rules yet, `[[BL-B95]]`).
WAYPOINTS_RECEIVED_LINE: Final[str] = "Commander, new waypoints received."

#: BL-16 mode 1 Decision 22's own forced-handover/self-release wording
#: ("You have controls!", reused for both Co-moving row 9a's unpark-take
#: refusal and row 7's Lua envelope self-release) lives in `belief.
#: flight_control.decide_flight_control` -- that module owns it, not
#: this file, since it is the one place both of those code paths meet.
#: A code-side exception to "wording lives in the rule file" (there are
#: no event rules yet, `[[BL-B95]]`'s `when.event`) -- named here so the
#: exception is not mistaken for precedent, same posture `ALTIMETER_QNH_
#: NO_RESPONSE_LINE` already has.


def _is_flight_bypass_category(category: str) -> bool:
    """D19/U22's own urgent-readback scope -- every `"flight_control*"`
    category plus `"flight_handover"` (BL-16 mode 1 Decision 22), never
    `"always"`. One function so `handle_command`'s immediate bypass
    check and `drain_pending_rule_dispatch`'s deferred one can never
    silently diverge."""
    return category.startswith("flight_control") or category == "flight_handover"


def _is_deferred_flight_readback_category(category: str) -> bool:
    """BL-16 Stage 3b (`plans/flight-desired-state/plan.md`, section
    3a) -- every `"flight_control*"` category, **not** `"flight_
    handover"` (Decision 22's own `says`-based deferral, `PendingTake`,
    already waits for Lua and must not be double-deferred by this
    mechanism too) and never `"always"`. `handle_command`'s own tail
    uses this to decide whether a dispatch's readback lines are a
    flight-channel readback to stage rather than speak immediately."""
    return category.startswith("flight_control")


#: `[[BL-17]]` D16/U20 -- how long Petrovich holds an understood but not
#: yet actionable rule command, such as a flight command caught by the
#: takeover-settle window, before giving up and speaking "unable" instead
#: of flying it once ready. Raising it risks the pilot waiting through a
#: long silence for a command that was never going to settle (a genuine
#: fault, not a settle delay); lowering it risks "unable" on an ordinary
#: takeover that would have settled a moment later. 5.0 s default: the
#: ordinary settle is expected well under a second (one status push after
#: handover) -- a generous margin that still fails fast, rather than
#: leaving the pilot wondering for the ~14 s worst-case barometric-target
#: correction can take (U20, "as recommended" -- needs confirming against
#: a real takeover on the test card, same as every other timing constant
#: in this feature family).
RULE_GATE_HOLD_TIMEOUT_S: Final[float] = tuning.real(
    "belief.crew_console.RULE_GATE_HOLD_TIMEOUT_S",
    5.0,
    lo=1.0,
    hi=15.0,
    status="agreed-guess",
)


@dataclass(frozen=True)
class PendingRuleDispatch:
    """One rule matched while its category's gate said `HOLD` (D16, the
    takeover-settle vignette; Q12 "hold and fly when ready") -- re-
    checked every poll by `CrewConsole.drain_pending_rule_dispatch`
    against the *current* `CrewState`, not the one at match time. A
    second command matched while one is already held replaces this
    outright (`_handle_rule`'s own assignment, U21: "latest wins," the
    same convention `AiPilotGoalRequest` already has for an outstanding
    flight goal) -- nothing here needs to track "there was an earlier
    one," because there never is more than one at a time."""

    rule_id: str
    slots: dict[str, int | str] | None
    category: str
    held_since_sim: float


@dataclass(frozen=True)
class PendingEffectorWrite:
    """One validated `effector.write` dispatch, queued on `CrewConsole.
    pending_effector_writes` for the poll loop to apply (`[[BL-17]]` D20
    Stage 3d review, Required Fix 1) -- see that field's own docstring
    for why this is a queue rather than a single one-shot slot like
    `observ_transition`. `request_id` is minted by `body.py`'s closure
    at dispatch time (either thread -- `itertools.count.__next__` is
    GIL-atomic, so concurrent dispatches still mint distinct ids), not
    here.

    No `dispatch_token` field (Stage 3d re-review, Fix 4 round 2,
    `plans/speech-rules/review-stage3d.md`'s "Re-review (Fix 4)"
    section): round 1's identity-based rollback filtered this field out
    of the shared list *after* it was already visible there, which the
    poll loop's own unconditional drain (Required Fix 1) could win a
    race against -- draining an entry away before the rollback ever ran
    to remove it. Round 2 instead keeps a dispatch's own entries off the
    shared list entirely until the dispatch itself decides they stand;
    see `queue_effector_write`/`_dispatch_rule`."""

    request_id: str
    effector: str
    value: str
    says: str | None


#: Security deep analysis, `plans/voice-latency-instrumentation/security-review.md`
#: (2026-10-20, filed as `BL-B87`) -- bounds `_pending_positional_replies` the same
#: way `audio-adapter`'s `TranscriptQueue`/`aircraft-layer`'s `F10CommandQueue`
#: already bound themselves (same cap value, same drop-oldest reasoning: a
#: sustained flood of recognisable-command audio via the network-reachable
#: `/transcribe` path could otherwise grow this list unboundedly in the live
#: `CrewConsole` process's own memory, for the whole sortie). A dropped entry is
#: only a spoken echo, never an unexecuted action -- every command's own
#: immediate side effect (resolving a target, writing a mission-memory mark)
#: already ran unconditionally at command time, before `_speak_or_defer` is ever
#: reached.
_MAX_PENDING_POSITIONAL_REPLIES: Final[int] = 64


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
    #: BL-6's `Console.aircraft_client` equivalent (`plans/
    #: bl6-commands-inspect-adapt/plan.md`), wired by `body.py`'s
    #: `main()`. Read by `_handle_scan` (`plans/f10-command-vocabulary/
    #: plan.md` Stage 6) to fire the live `trigger_petrovich_search` call
    #: after a scan's `PendingIntent` is registered -- `None` (the default)
    #: means a scan still registers belief-state, it just never fires a
    #: live search.
    aircraft_client: AircraftLayerClient | None = None
    #: BL-6's `belief.tasks.TaskStore` (`plans/f10-crew-commands/plan.md`,
    #: mirroring `aircraft_client`'s own reserved-field pattern above) --
    #: `_handle_scan`'s registration call and `_handle_cancel_task` are
    #: this field's readers. `body.py`'s `main()` wires this to the same
    #: `ConsolePerceptionRunner.tasks` instance its poll loop already
    #: ticks (`TaskStore.tick`). `None` (the default) means every
    #: `scan_*` token reports "no task store configured" and "Cancel Task"
    #: always reports "no pending task", rather than raising.
    tasks: TaskStore | None = None
    #: `plans/brain-tool-calls/plan.md` D2 -- the one closure
    #: `_handle_brain_tool_call` calls to actually execute a validated
    #: tool call, built by `body.py`'s `_run_brain_tool_fn` the same
    #: "inject a callable over live state, this console never captures
    #: it" way the commanded-mark path's own closures used to (BL-8
    #: Stage 3, ported onto Lua rules + `rules.actions.MarkActionOps` by
    #: `plans/set-mark/plan.md` Stage 5 -- see `handle_command`'s
    #: `mark_here`/`mark_target` dispatch, now reached through
    #: `enabled_rule_ids` like every other ported command) (and for the
    #: same reason:
    #: `belief.tool_api.ToolContext` is bound to `runner.store`/
    #: `runner.enrichment`, read live, never to a value this console
    #: would otherwise have to re-import `mission_memory` to reach).
    #: `None` (every test double that does not wire it) means a tool
    #: call cannot be executed at all -- `_handle_brain_tool_call` then
    #: reports it as an `"invalid: tool execution unavailable"`
    #: observation, costing a round rather than raising.
    run_brain_tool: (
        Callable[[str, dict[str, object], float], ToolObservation] | None
    ) = None
    #: D7's `memory(refs)` answer final needs the entry's own raw
    #: position to re-render bearing/range against *current* ownship
    #: (D4) -- the turn's own cached observation text is not enough (it
    #: is a rendered string, not the position itself). Built by
    #: `body.py`'s `_lookup_memory_entry_fn` over the live
    #: `MissionMemory`, same injected-closure shape as `run_brain_tool`
    #: above, for the same `mission_memory` import-direction reason
    #: (`tool_api.py` is the one `belief/` file allowed to import it).
    lookup_memory_entry_fn: Callable[[str], dict[str, object] | None] | None = None
    #: How many player commands this console has dispatched, F10 or spoken
    #: -- typed free text and voice's `"fallthrough"` disposition alike
    #: (`plans/binocular-optic/plan.md` D4: "not a special case per
    #: command"). Incremented from the two surface-level entry points that
    #: are each reached regardless of *how* the player phrased the request
    #: -- `handle_command`'s own top (token dispatch) and
    #: `_handle_utterance`'s top (every free-text utterance, typed or
    #: fallen-through from voice) -- never per-intent inside either one. A
    #: counter rather than a flag or a callback: the poll loop compares it
    #: across one iteration to learn "did the player ask for anything just
    #: now", which stays true for a command surface added later without
    #: this class knowing what the answer is used for. It is deliberately
    #: not reset -- a monotonic count is what makes the comparison safe
    #: across any number of commands in one poll.
    commands_handled: int = 0
    #: `plans/sortie-2026-09-26-fixes/decisions.md` Decision 2's `follow
    #: <target>` continuation: the contact id `_handle_follow` most recently
    #: resolved its target to. Reset to `None` at the top of every
    #: `handle_command` dispatch (the only surface `_handle_follow` is
    #: reachable from) so a stale value from an earlier `follow` can never
    #: leak into an unrelated later command's evaluation. `body.py`'s
    #: "any command lowers binoculars" glue block reads this alongside
    #: `OpticState.look_contact_id` to decide whether the just-dispatched
    #: `follow` named the contact already being glassed -- if so, the look
    #: continues rather than being lowered and immediately re-pointed at
    #: the same target.
    last_command_target_contact_id: str | None = None
    #: `plans/set-mark/plan.md` Stage 3 -- the dispatching transcript's own
    #: "close enough" release-adjacent wall-clock timestamp, set at the
    #: top of every `handle_command` call (voice-originated calls carry a
    #: real value; every other caller -- F10-era/typed console,
    #: confirm-band affirm, the brain's planted `Mention` -- leaves it
    #: `None`). **U28 (user direction, 2026-12-11, verbatim): "use 'close
    #: enough'. Timestamp of the transmission, etc. If it's a few seconds
    #: off, that's ok."** `body._poll_transcripts` (this field's one real
    #: producer) therefore fills it from the capture side's own
    #: `t_ptt_release_wall` when the clip carried one, falling back to
    #: `t_wall` (recognition-receipt time, the closest thing to "the
    #: transmission" every real transcript always carries) otherwise --
    #: never the exact PTT-release instant alone, by the user's own
    #: answer to R1. `mark.here()`'s closure (`body.py`) is the one
    #: reader: a real value means look up `ownship_at_or_before` in the
    #: ring buffer rather than the live sample, so a mark lands close to
    #: where the pilot was when he spoke, not necessarily where the
    #: aircraft has since moved to during recognition latency; `None`
    #: (every non-voice caller) falls back further still, to the live
    #: sample at command-handling time -- the third link in the same
    #: fallback chain the user's answer names. A plain field rather than
    #: a `handle_command` parameter threaded all the way into the Lua
    #: action call because `mark.here()` takes no Lua-visible arguments
    #: at all (the grammar has nothing to carry it in) -- the closure
    #: built in `body.py` reads this console field live instead, the same
    #: way it already reads `runner.theatre` live rather than capturing
    #: it at construction time.
    ptt_release_wall: float | None = None
    #: `engage`/`disengage`'s one-shot signal to `body.py`'s poll loop
    #: (`plans/attack-run/plan.md` Decision 2, Stage 5's wiring) --
    #: `AttackRunState` itself lives on `logger.ConsolePerceptionRunner`
    #: (beside `optic_state`), not on this class, the same division
    #: `drain_attack_run`'s own docstring already states; this class has
    #: no way to replace that state directly, so it leaves a narrow
    #: instruction here instead. Reset to `None` at the top of every
    #: `handle_command` dispatch (the same convention `last_command_
    #: target_contact_id` follows), and consumed-and-cleared by the poll
    #: loop the moment it is applied, so a command that is never repeated
    #: does not re-fire every poll thereafter.
    attack_run_transition: Literal["engage", "disengage"] | None = None
    #: `engage ... missiles`'s own one-shot weapon slot (`[[BL-B67]]`,
    #: `plans/bl-b67-atgm-run/plan.md` Stage 1) -- `_handle_engage`'s own
    #: `slots.get("weapon")` reading, set alongside `attack_run_
    #: transition` and consumed by `drain_atgm_engage` the same poll
    #: `body.py`'s engage-apply block applies that transition. `"missiles"`
    #: starts (or continues) an ATGM run; anything else (`"guns"`/
    #: `"rockets"`/`None`, a bare `engage`) ends any standing one. Reset to
    #: `None` at the top of every `handle_command` dispatch, the same
    #: convention `attack_run_transition` already follows, so a stale
    #: weapon slot from an earlier dispatch this poll loop has not yet
    #: consumed cannot leak into an unrelated later command.
    attack_run_weapon: str | None = None
    #: "Observ on"/"Observ off"'s one-shot signal to `body.py`'s poll
    #: loop -- `BL-B64` Stage 2, direction §6 (`docs/concept/9K113.md`'s
    #: "Observ" glossary: *"Turn on OBSERV in guidance unit, tell pilot
    #: 'Observ on'"*). The same division `attack_run_transition` already
    #: states just above: `OpticState.home_phase` lives on `logger.
    #: ConsolePerceptionRunner`, not here, so this class leaves a narrow
    #: instruction instead of mutating state it cannot reach. Reset to
    #: `None` at the top of every `handle_command` dispatch, same
    #: convention as `last_command_target_contact_id`/`attack_run_
    #: transition`, and consumed-and-cleared by the poll loop the moment
    #: it is applied.
    observ_transition: Literal["on", "off"] | None = None
    #: "weapons armed"/"weapons safe", plus `_handle_engage`'s own
    #: existing attack-run trigger (`BL-B66` Stage 4, `plans/
    #: 9k113-effectors/plan.md` §4/Co-moving Fields) -- the same one-shot
    #: signal shape `observ_transition` already has, for the same reason:
    #: `GuidanceUnitState` lives on `logger.ConsolePerceptionRunner`, not
    #: here. Reset to `None` at the top of every `handle_command`
    #: dispatch, same convention as `observ_transition`, and
    #: consumed-and-cleared by the poll loop the moment it is applied.
    weapon_safety_transition: Literal["armed", "safe"] | None = None
    #: `effector.write`'s own cross-thread queue (`[[BL-17]]` D20 Stage 3d
    #: review, Required Fix 1) -- a **queue**, not a single one-shot slot
    #: like `observ_transition`/`weapon_safety_transition` above, because
    #: those two each carry exactly one domain fact at a time (OBSERV is
    #: on or off; the weapons bar is armed or safe), while an ad hoc write
    #: names an arbitrary effector and several *different* effectors can
    #: legitimately be requested before the poll loop next drains this
    #: field. Appended to only via `queue_effector_write` below -- never
    #: construct and append a `PendingEffectorWrite` directly outside a
    #: test. **Only ever holds entries from a dispatch that has already
    #: finished and succeeded** (Stage 3d re-review, Fix 4 round 2):
    #: while a `_dispatch_rule` call is in flight, any write its own Lua
    #: handler requests sits in that call's own thread-local buffer, not
    #: here -- `_dispatch_rule` extends this list with the buffer's
    #: contents on success, or drops the buffer untouched on error, only
    #: after `rule_runner` has already returned. This is what makes
    #: `list.extend`'s own GIL-atomicity sufficient (no lock, same as
    #: the plain `list.append` a write queued outside any dispatch still
    #: uses): the poll loop's unconditional per-poll drain, below, can
    #: only ever see a dispatch's writes in the all-or-nothing state its
    #: own rollback already decided, never a write it queued but has not
    #: yet decided to keep -- the race Fix 4 round 1's token-filter
    #: rollback was still exposed to (`project_bl17_fix4_rollback_races_
    #: fix1_drain.md`: round 1 filtered this field *after* an entry was
    #: already visible on it, which the drain could win a race to empty
    #: before the filter ever ran). Deliberately **not** reset by
    #: `_reset_one_shot_command_state` (same reasoning as `where_is_it_
    #: requested`): an entry committed
    #: by an earlier dispatch this poll has not yet drained must survive
    #: an unrelated later command in between, not just the next poll
    #: boundary. Resets to empty on a mission (re)start for free (not in
    #: `reset_for_new_mission`'s pass-through list) since `effector_state`
    #: itself is dropped wholesale then too (D11) -- a pre-restart request
    #: would otherwise apply against the wrong mission's state.
    #: Also carries Lua-built tables (`effector.execute(t)`,
    #: `plans/lua-trigger-rules/plan.md`), in request order with the
    #: writes, through the same buffer-then-commit path.
    pending_effector_writes: list[PendingEffectorWrite | EffectorTable] = field(
        default_factory=list
    )
    #: Thread-local holding the calling thread's own in-flight
    #: `_dispatch_rule` call's write buffer (Stage 3d re-review, Fix 4
    #: round 2) -- `None` outside any dispatch, else the `list[
    #: PendingEffectorWrite]` `_dispatch_rule` itself created for this
    #: call. `queue_effector_write` appends to this buffer when one is
    #: open, so a write requested mid-dispatch never reaches
    #: `pending_effector_writes` until `_dispatch_rule` commits it.
    #: Thread-local, not a plain field, because the poll thread and the
    #: REPL thread each run their own `_dispatch_rule` call independently
    #: and must never see or overwrite each other's buffer.
    _dispatch_write_buffer_local: threading.local = field(
        default_factory=threading.local, repr=False, compare=False
    )
    #: BL-16 mode 2 Stage P2a's own one-shot signal to `body.py`'s poll
    #: loop (`plans/flight-control/plan.md`, "Stage P2 ready to build")
    #: -- the same division `observ_transition`'s own docstring states:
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
    #: Stage P2b's own one-shot trigger for the 2 m altitude tap
    #: (`hvrt_step`) -- deliberately **separate** from `ai_pilot_hvrt_
    #: transition` above: it is a momentary action, not sticky state
    #: (`AircraftLayerClient.write_ai_pilot_goal`'s own `hvrt_step`
    #: parameter, Stage P2b's task list, not the plan's own "wire shape"
    #: section -- see that client method's docstring). Reset to `None` at
    #: the top of every `handle_command` dispatch, same convention.
    ai_pilot_hvrt_step_transition: Literal["up", "down"] | None = None
    #: Stage P3+P4's own one-shot signal (`plans/flight-control/plan.md`,
    #: "Revised 2026-11-18 -- Stages P3+P4 ready to build", "The CBTM
    #: one-shot wire channel") -- which `CbtmAction` to send to
    #: `Export.lua`'s CBTM tick next. Same one-shot-signal/reset
    #: convention as `ai_pilot_hvrt_step_transition` above: `body.py`'s
    #: poll loop is where the actual `cbtm_seq` bump and wire send live,
    #: and `align_phase`/`pre_align_snapshot`'s own mutation (for
    #: `"align"`/`"align_for_launch"`) happens there too, via `belief.
    #: ai_pilot_wheel.cbtm_apply_align`/`cbtm_apply_align_for_launch` --
    #: this field only ever carries the *intent*, never decides state.
    ai_pilot_cbtm_transition: CbtmAction | None = None
    #: BL-16 mode 1 Stage M1 (`plans/flight-control/plan.md`, "Revised
    #: 2026-11-18") -- `take_controls`/`release_controls`'s own one-shot
    #: signal to `body.py`'s poll loop (`_apply_flight_requests`, BL-16
    #: Stage 3), the same division `ai_pilot_goal_transition`'s own
    #: docstring states: the actual wire send (now on the numbered
    #: `flight` channel) lives in the poll loop, not here. `"take"` or
    #: `"release"` -- never both at once, since each action sets this
    #: itself, synchronously, the instant it decides to act. Reset to
    #: `None` at the top of every `handle_command` dispatch, same
    #: convention as `ai_pilot_goal_transition`.
    flight_control_transition: Literal["take", "release"] | None = None
    #: The mode-1 goal-channel sibling of `ai_pilot_goal_transition` --
    #: one `FlightControlGoalRequest` per `axes_*` action call, sent by
    #: `body.py`'s `_apply_flight_requests` as a `set`-kind request on
    #: the numbered `flight` channel (BL-16 Stage 3). **Not** a
    #: rotation/promotion structure like mode 2's `AiPilotWheelGoal` --
    #: mode 1's wire carries every goal field in one message with no
    #: shared physical button to arbitrate over (`belief.flight_
    #: control`'s own module docstring). Reset to `None` at the top of
    #: every `handle_command` dispatch, same convention.
    flight_control_goal_transition: FlightControlGoalRequest | None = None
    #: BL-16 Stage 3 -- the `says` text for a take request still waiting
    #: to be queued as a `PendingTake` (`_apply_flight_requests` builds
    #: the actual `PendingTake` once it knows the request's own wire
    #: `seq`; this field only carries the *text*, set synchronously by
    #: `CrewConsole.take_controls` alongside `flight_control_transition`
    #: so the two travel together without a second one-shot field).
    pending_take_says: str | None = None
    #: BL-16 Stage 3 -- the take request's own deferred ack (`belief.
    #: flight_authority.PendingTake`/`resolve_pending_take`), replacing
    #: the pre-Stage-3 `FlightControlState.took_at_sim`/`pending_take_
    #: says`/`take_seq`/`flight_control_system_release_pending`
    #: mechanism entirely. **Known gap, not closed this stage**: the
    #: plan's own 3a names a late-accepted ack arriving after body-
    #: layer's own timeout as a case to still speak (not silently
    #: swallow); `resolve_pending_take` does not implement that half --
    #: it drops the pending take at the timeout and never re-checks that
    #: `seq`. Flagged in `plans/flight-desired-state/implementation.md`.
    flight_pending_take: PendingTake | None = None
    #: Debug-2026-11-23 (`plans/flight-lift-vector/debug-2026-11-23.md`,
    #: problem 1) -- the release's own text, mirroring `pending_take_
    #: says` exactly: `release_controls` sets this instead of speaking
    #: "You have controls." immediately, so the line waits for Lua's
    #: own ack the same way the take's "I have controls." already did.
    #: Before this fix, `config/rules/flight.lua`'s `i_have_controls`
    #: handler spoke on `r.acted` alone -- true the instant the request
    #: is *queued*, not once Lua has actually released, so the sortie's
    #: own report ("I have controls" -> seat change -> "you have
    #: controls" -> Petrovich still held controls) could speak the
    #: handover before the axis writes had actually stopped.
    pending_release_says: str | None = None
    #: Debug-2026-11-23, problem 1 -- the release's own deferred ack,
    #: the exact `flight_pending_take` twin for the opposite handover
    #: direction.
    flight_pending_release: PendingTake | None = None
    #: BL-16 Stage 3b (`plans/flight-desired-state/plan.md`, section 3a)
    #: -- the readback lines an ordinary `flight_control*`-category
    #: dispatch computed this call, staged here instead of being spoken
    #: immediately. Claimed exactly once, by whichever of `body.py`'s
    #: `_apply_flight_requests`/`_apply_ai_pilot_wheel_goal` actually
    #: sends the numbered request this same poll (`take_pending_flight_
    #: readback_lines`) -- `None` between a dispatch that queued one and
    #: that claim. **Never speak this field directly** -- it has not
    #: been accepted by Lua yet; `pending_flight_readbacks` below is
    #: what speaks.
    pending_flight_readback_lines: list[str] | None = None
    #: BL-16 Stage 3b -- the FIFO of sent, not-yet-resolved flight-
    #: channel readbacks (3a's own "ack outcomes in seq order"),
    #: resolved against `fd_acks` by `drain_flight_control`/`belief.
    #: flight_authority.resolve_pending_flight_readbacks` every poll.
    #: Appended to in wire-send (`seq`) order, so the list is already in
    #: seq order by construction -- `resolve_pending_flight_readbacks`
    #: relies on that, not on sorting.
    pending_flight_readbacks: list[PendingFlightReadback] = field(
        default_factory=list, repr=False
    )
    #: "Where is it?"'s one-shot signal to `body.py`'s poll loop
    #: (`plans/attack-run-los/plan.md` F3) -- the same division `attack_
    #: run_transition`'s own docstring states: `AttackRunState`/`OwnshipState`/
    #: the resolving optic all live on `logger.ConsolePerceptionRunner`, not
    #: here, so this class leaves a narrow instruction instead of computing
    #: or speaking the answer synchronously (`_handle_where_is_it`'s own
    #: docstring). **Not** reset at the top of `handle_command` dispatch
    #: (unlike `attack_run_transition`/`observ_transition`) --
    #: `plans/brain-tool-calls/plan.md` R1: this signal's consumer,
    #: `drain_where_is_it`, runs at the top of the *next* poll rather
    #: than later in the same one, so an unrelated command dispatched in
    #: between (voice or brain) must not wipe it first. Only
    #: `_handle_where_is_it` sets it and only `drain_where_is_it`'s own
    #: consumption (or a mission reset) clears it.
    where_is_it_requested: bool = False
    #: `[[BL-B102]]`'s co-moving field alongside `where_is_it_requested` --
    #: *this* dispatch's slots (`referent`/`descriptor`/`clock`, or `None`
    #: for a bare "where is target"), set together with the flag above by
    #: `_handle_where_is_it` and consumed together by `drain_where_is_it`,
    #: which resets both. Never left holding an already-answered request's
    #: slots -- see `plans/that-it-referent/plan.md`'s "Co-moving Fields".
    where_is_it_slots: dict[str, int | str] | None = None
    #: `[[BL-B102]]` -- the short-window "what was Petrovich last talking
    #: about" ledger (`belief.referent.ReferentMemory`), recorded into by
    #: `_print` whenever a caller passes `mentions`, read by
    #: `_resolve_referent_target`. Not in `reset_for_new_mission`'s
    #: "survives" list, so a mission restart resets it to empty for free
    #: (`__init__`'s `default_factory` applies) -- a mention from a
    #: mission that just ended is not something "it"/"that" should still
    #: point at.
    _referent_memory: ReferentMemory = field(default_factory=ReferentMemory, repr=False)
    #: `[[BL-B102]]` -- the current dispatch's referent-worthy subject(s),
    #: set by a handler before returning and read by `handle_command`'s/
    #: `handle_line`'s/`_handle_brain_reply`'s own tail `_print` call, the
    #: same "handler sets a narrow instruction, the caller applies it"
    #: shape `last_command_target_contact_id` already uses. Reset to
    #: `None` at the top of every `handle_command`/`handle_line` dispatch
    #: so a stale value from an earlier command cannot leak into an
    #: unrelated later one's mention recording. A handler that defers its
    #: readback through `_speak_or_defer` passes `mentions` to that method
    #: directly instead (carried on the deferred entry, not through this
    #: field) -- see that method's own docstring.
    _pending_mentions: list[Mention] | None = field(default=None, repr=False)
    #: `[[BL-B157]]` -- "say again"'s repeat target: the latest message
    #: `_print` actually handed to speech (see `_print`'s own docstring
    #: for why recording is gated the same way the speech push itself
    #: is -- a line suppressed by `silenced` was never heard, so it must
    #: never become what a later "say again" repeats, E7). `None` until
    #: the first qualifying `_print` call of a mission. Not in `reset_for_
    #: new_mission`'s "survives" list, so a mission restart resets it to
    #: `None` for free -- a message from the mission that just ended is
    #: not something "say again" should still reach for.
    last_message: LastSpokenMessage | None = field(default=None, repr=False)
    #: `plans/brain-tool-calls/plan.md` R6 -- the brain turn (`BrainTurn.
    #: utterance_id`, i.e. `_brain_turns`' own key) currently dispatching
    #: through `handle_command`, if any. Set by `_handle_brain_command`
    #: for the duration of its one `handle_command(...)` call and reset
    #: to `None` immediately after (never through `handle_command`'s own
    #: reset-before-dispatch block -- it must survive that reset, not be
    #: wiped by it); read by `_speak_or_defer` so a positional readback a
    #: brain command defers is tagged with this turn id, the same way
    #: `correlation_id` is already threaded through. A later addressed
    #: utterance superseding this turn then drops the tagged entry
    #: (`_drop_positional_replies_for_turns`, wired since Stage 1).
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
    #: Spoken-audio sink (BL-10 first slice, `plans/tts-voice-output/
    #: plan.md`), `None`-means-no-op -- a second, separate optional field
    #: read by `_print`
    #: every time `CrewConsole` produces spoken text. `bypass_gate` (already computed for the overlay `"!! "`
    #: prefix) is threaded straight through as `push_speech`'s `urgent`
    #: argument -- no new signal invented, matching the plan's Decision 3.
    #: `body.py`'s `main()` always builds and wires one (BL-B96: speech
    #: in/out are unconditional), from a `belief.audio_client.
    #: AudioAdapterClient` built from the now-required `--audio-adapter-url`.
    speech_client: AudioAdapterClient | None = None
    #: Warn-and-keep-trying state machine for an unreachable audio
    #: adapter (`plans/default-crew-pipeline/plan.md`, BL-B96 Stage 4,
    #: user direction: "warn and keep trying ... as with a bad config
    #: file"). `None` (the default, every test that doesn't care about
    #: this) falls back to the pre-BL-B96 posture: a full traceback
    #: logged on every failed push. When `body.py`'s `main()` sets this,
    #: the *same* `connection_reporter.ConnectionReporter` instance is
    #: shared with `_poll_transcripts`'s own failure/success reporting
    #: (`main()` constructs exactly one, for exactly this reason) --
    #: without that sharing, a push failure and a poll failure for the
    #: same underlying outage would each independently announce
    #: "disconnected", and a success on either path would silence the
    #: other's still-true "disconnected" state. See that class's own
    #: docstring for why state is tri-valued and transition-only.
    audio_adapter_reporter: ConnectionReporter | None = None
    #: `[[BL-B106]]` (`plans/async-speech/plan.md`) -- the optional
    #: collaborator that moves `push_speech` off whichever thread calls
    #: `_print` and onto its own background worker thread. `None` (the
    #: default, every test that doesn't care about this) is a true no-op:
    #: `_print`'s speech branch falls back to the pre-existing synchronous
    #: `speech_client.push_speech` call, byte-for-byte unchanged -- same
    #: optional-collaborator shape as every other additive field on this
    #: class. `body.py`'s `main()` always constructs and wires one now
    #: that speech is unconditional (`BL-B96`); see that plan's Decision 1
    #: for why the risk of `main()` ever forgetting to pass this alongside
    #: `speech_client=` is flagged, not guarded against structurally.
    speech_worker: SpeechWorker | None = None

    #: Optional callback invoked for every line this console speaks, with
    #: `(line, urgent)` -- `body` wires it to `belief_truth_log.
    #: BeliefTruthLogWriter.write_speech` so what Petrovich says lands on
    #: the same timeline as the belief-versus-truth rows (user,
    #: 2026-09-25: "then all the information would be in one log file").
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
    #: **Third parameter (Stage 5, `plans/attack-run/plan.md`)** --
    #: `attack_run_fields`, a plain dict (`None` for every non-attack-run
    #: line) carrying the attack-run target's contact id, tier, and
    #: current azimuth/elevation error, so a sortie's guidance lines are
    #: triaged from the log instead of recalled. `drain_attack_run` is the
    #: only caller that ever supplies it, and always for a single-line
    #: `_print` call -- see that method's own call site.
    #:
    #: **Four more parameters (Stage 3, `plans/voice-latency-instrumentation/
    #: plan.md`)** -- `correlation_id` (the command/transcript that
    #: produced this line, `None` for F10/typed dispatch and every line
    #: with no voice origin) and the `push_speech` call's own
    #: `time.monotonic()` bracket (`push_sent_wall`/`push_acked_wall`/
    #: `push_duration_s`, all `None` when nothing was pushed to
    #: `speech_client` at all) -- `_print` measures these for the
    #: fallback (no-`speech_worker`) path; `[[BL-B106]]`'s `SpeechWorker`
    #: measures them for the worker path instead, and
    #: `CrewConsole.drain_speech_results` is what calls this callback for
    #: that path. Either way, this callback only carries them to
    #: `write_speech`.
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
    #: `plans/callout-scheduling/plan.md` -- the speech-time scheduler
    #: `drain_events` delegates to. One scheduler per `CrewConsole`
    #: (per-session occupancy state), mirroring every other optional-sink
    #: field above in spirit though it is never `None`: unlike
    #: `speech_client`, scheduling applies to *every*
    #: sink (the plan's Decision 1 -- "One crew voice, one channel"), so
    #: there is no no-op state for this field to have.
    scheduler: CalloutScheduler = field(default_factory=CalloutScheduler)
    _next_utterance_number: int = field(default=0, repr=False)
    #: Stage 2 of `plans/inbound-speech/plan.md`'s confirm-band state --
    #: set by `handle_transcript` when a matched command lands in the
    #: confirm band (or is ambiguous), cleared on the next call once it is
    #: answered, discarded, or expired (`CONFIRM_WINDOW_S`). `None` means
    #: no question is currently open.
    _pending_confirmation: PendingConfirmation | None = field(default=None, repr=False)
    #: `[[BL-B166]]` -- a long command heard with a part missing, held while
    #: Petrovich waits for that part (`belief.voice_repair`). Expiry is
    #: checked lazily on the next transcript: a silent drop needs no tick.
    _pending_repair: PendingRepair | None = field(default=None, repr=False)
    #: `[[BL-B174]]` -- the step-4 brain pick in flight, if any (plan
    #: `plans/bl-b174-brain-template-pick/plan.md`, Co-moving Fields).
    _pending_pick: PendingPick | None = field(default=None, repr=False)
    #: `[[BL-B168]]` -- the open "Which one? Group 1, ..." question; cleared
    #: by any other command, "disregard", an addressed utterance or expiry.
    _pending_target_choice: PendingTargetChoice | None = field(default=None, repr=False)
    #: `[[BL-B172]]` D3 -- a scan-first "target boresight" waiting for a
    #: contact to appear in the HUD box (`drain_boresight_target`).
    _pending_boresight_target: PendingBoresightTarget | None = field(
        default=None, repr=False
    )
    #: `[[BL-B171]]` -- the open "Scan or report?" question over a step-3
    #: tie; cleared by its answer, any other input, "disregard" or expiry.
    _pending_clarification: PendingClarification | None = field(
        default=None, repr=False
    )
    #: `[[BL-B168]]` -- mark N's believed position `(x, z)`, or `None` when
    #: there is no mark N; set by `body.py` over the mission memory.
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
    #: `plans/brain-layer/plan.md`, folded into one `BrainTurn` per
    #: `utterance_id` by `plans/brain-tool-calls/plan.md` (formerly two
    #: separately-kept-in-sync fields, `_pending_escalations`/`_stand_by_
    #: spoken_for`). `_handle_brain_reply` pops a turn once its reply
    #: lands; `_expire_overdue_brain_turns` pops one that outlived its
    #: budget; `_start_brain_turn` pops *every* entry when a new addressed
    #: utterance supersedes them (D3: brain-layer itself only ever holds
    #: one job in flight). `.pop`/`.get` on a dict degrade to `None`
    #: cleanly for a reply that arrives for a turn no longer tracked
    #: (raced by a newer escalation client-side, `belief.brain_client.
    #: BrainLayerClient`'s own newest-wins slot), rather than needing a
    #: separate "does this match what I'm tracking" branch.
    _brain_turns: dict[str, BrainTurn] = field(default_factory=dict, repr=False)
    #: Stage 6, `plans/voice-latency-instrumentation/plan.md` -- positional
    #: readbacks deferred because the channel was modeled busy at command
    #: time, drained once per poll by `drain_pending_positional_replies`.
    #: Not in `reset_for_new_mission`'s "survives" list, so a mission
    #: restart resets it to `[]` for free (`__init__`'s default applies) --
    #: a deferred readback from a mission that just ended has nothing left
    #: to be current about.
    _pending_positional_replies: list[_PendingPositionalReply] = field(
        default_factory=list, repr=False
    )
    #: `BL-B87` -- whether the one-time overflow warning below has already
    #: fired. Logged once rather than once per drop (mirroring `body.py`'s
    #: `_warn_live_los_coverage_gap_once` edge-trigger shape): under a
    #: sustained flood this list sits at `_MAX_PENDING_POSITIONAL_REPLIES`
    #: continuously, so "log on every drop" would flood the log for the rest
    #: of the sortie instead of saying it once. Not in `reset_for_new_
    #: mission`'s "survives" list, so a mission restart resets it to `False`
    #: for free, same as `_pending_positional_replies` itself.
    _positional_reply_overflow_warned: bool = field(default=False, repr=False)
    #: Set by `_handle_silence` while `silence` is in effect; cleared the
    #: moment any *other* command reaches `handle_command` or `_act`
    #: (`plans/silence-command/plan.md`, user direction 2026-10-04:
    #: "any subsequent command will end silence"). While `True`, `_print`
    #: never pushes to `speech_client` -- **absolute silence, including an
    #: injected urgent call** (`bypass_gate=True`), per the user's explicit
    #: choice: he was shown the risk in those terms (silenced near a
    #: friendly airbase, a Shilka opens up and says nothing) and chose
    #: absolute over "urgent still gets through" anyway. `output`
    #: (printed/crew-text) is deliberately **not**
    #: gated on this flag -- the use case is audio ("during radio
    #: traffic"), so the text surface keeps working; only spoken
    #: audio goes quiet. `self.scheduler` keeps ticking normally while
    #: this is `True` (`drain_events` is unconditional) so belief events
    #: are still chosen, rendered and consumed at the scheduler's own
    #: pace -- **suppressed, not deferred**: nothing is held back to be
    #: dumped the moment silence ends, it is simply never voiced.
    #: **`[[BL-B157]]` adds one stated exception** (amended 2026-12-12):
    #: `_handle_say_again`'s own "Unable, silence." line, pushed via
    #: `_print`'s `override_silence=True` -- the pilot's direct answer to
    #: his own "say again", and nothing else. `silenced` itself is not
    #: cleared by it (`_handle_say_again` returns before `handle_command`'s
    #: own `self.silenced = False` reset would otherwise run).
    silenced: bool = field(default=False, repr=False)

    #: `BL-15` Stage 3 -- set by `body._enter_refusal_mode` when a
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

    #: `[[BL-B82]]` -- refreshed every poll (`body.py`, the same place
    #: `enrichment` is refreshed) from `ownship.alt_agl_m <=
    #: ON_GROUND_AGL_THRESHOLD_M`. Read by `handle_command` to refuse a
    #: `_LOOK_COMMAND_TOKENS` member with "Unable, on the ground." --
    #: perception itself is gated in `body.py`'s poll loops, not here;
    #: this field only decides what `handle_command` answers. Defaults to
    #: `True` (reviewer, `plans/radio-check/review.md`, 2026-10-19): before
    #: the first telemetry poll resolves this from real `OwnshipState`,
    #: "on the ground" is the safe assumption to refuse look commands
    #: under, the same direction `alt_agl_m`'s own `0.0` default already
    #: takes.
    on_ground: bool = field(default=True, repr=False)

    #: `BL-B66` Stage 3 (`plans/9k113-effectors/plan.md` §3) -- refreshed
    #: every poll (`body.py`, the same place `on_ground`/`enrichment`
    #: are refreshed) from `belief.sight_effector.sight_ready(runner.
    #: guidance_unit_state)`. Read by `_handle_observ_on` to refuse an
    #: OBSERV-on request with `render_unable("GUIDANCE_NOT_READY")` while
    #: the guidance unit has not finished powering up -- perception/the
    #: power-up sequencer itself is driven in `body.py`, not here; this
    #: field only decides what `_handle_observ_on` answers. Defaults to
    #: `False` (not `on_ground`'s `True`): before the first poll resolves
    #: this from real `GuidanceUnitState`, "not ready" is the safe
    #: assumption to refuse OBSERV-on under.
    sight_ready: bool = field(default=False, repr=False)

    #: `plans/9k113-scan-procedure/plan-stage2.md`, "Attack-run
    #: interaction" -- refreshed every poll (`body.py`, the same place
    #: `on_ground`/`sight_ready` are), from `runner.attack_run_state is
    #: not None` (the same test `_active_gaze`'s own `attack_run_engaged`
    #: already uses). Read by `_start_point` to refuse a `look <where>`
    #: with `render_unable("ATTACK_RUN_ENGAGED")` while a run is engaged
    #: -- the attack run's own gaze claim already wins the sight once a
    #: decision is made (`optic_policy._apply_guidance`); this field only
    #: decides whether a new `look` command is *accepted* at all. Defaults
    #: to `False` (not `on_ground`'s `True`): before the first poll
    #: resolves this from real `AttackRunState`, no run can plausibly be
    #: engaged yet.
    attack_run_engaged: bool = field(default=False, repr=False)

    #: `plans/9k113-scan-procedure/plan-stage2.md`, "What 'ready' means"
    #: -- refreshed every poll (`body.py`, the same place `sight_ready` is)
    #: from `runner.optic_state.home_phase is OpticPhase.SIGHTING`. Read by
    #: `drain_pending_point_request` alongside `sight_ready` -- the main
    #: loop's own resolution of the plan's "ready" ambiguity is to wait
    #: for *both*: the lamp (`sight_ready`) is already checked
    #: synchronously, before a point request is ever queued, at
    #: `_handle_observ_on`; this field is the one poll of lag still
    #: outstanding once that lamp is lit (`decide()`'s own phase cycle
    #: moves `home_phase` into `SIGHTING` at its *next* phase boundary).
    #: Defaults to `False`, the safe "not yet" assumption before the first
    #: poll resolves it from real `OpticState`.
    sight_phase_is_sighting: bool = field(default=False, repr=False)

    #: `[[BL-B169]]` D3 -- refreshed every poll (`body.py`, beside
    #: `sight_phase_is_sighting`) from `runner.sight_head.mode == "free"`:
    #: the gyros have aligned (lamp 898), 10-13 s after "observ on" in
    #: DCS (`aircraft-layer/research/2026-10-22-9k113-ai-axis-obedience-
    #: prior-art.md`). A deferred look waits for it, so its sweeps never
    #: run while the sight cannot point. `False` until the first poll.
    sight_aligned: bool = field(default=False, repr=False)

    #: BL-16 mode 2 Stage P2a/P2b (`plans/flight-control/plan.md`, "Stage
    #: P2 ready to build") -- refreshed every poll (`body.py`, the same
    #: place `sight_ready`/`on_ground` are) from `runner.parked_flight_
    #: state`. Read-only state params for the handlers below (`ai_mode`/
    #: `held_heading`/`held_altitude`/`held_altitude_ref`/`held_speed`) --
    #: never mutated here; `body.py` owns the real write via `decide_ai_
    #: pilot_wheel`/the actions in `belief.ai_pilot_wheel`.
    parked_flight_state: ParkedFlightState = field(
        default_factory=ParkedFlightState, repr=False
    )

    #: BL-16 mode 1 Stage M1 -- the same "refreshed every poll, never
    #: mutated here" shape as `parked_flight_state` immediately above,
    #: from `runner.flight_control_state` (`advance_flight_control_
    #: state`, `body.py`). **BL-16 Stage 3**: a read-only diagnostics
    #: mirror only now (measured telemetry, handover-diagnostics fields,
    #: A9 bands, slip-ball) -- the handover phase it used to carry has
    #: no home on this class at all any more; `flight_authority_state`
    #: below is the one mode authority and `flight_pending_take` the
    #: one in-flight handover request.
    flight_control_state: FlightControlState = field(
        default_factory=FlightControlState, repr=False
    )

    #: BL-16 Stages 1-3 (`plans/flight-desired-state/plan.md`) -- the
    #: one mode-authority/desired-state mirror, refreshed every poll by
    #: `body.py` (`advance_flight_authority`, never mutated here).
    #: `flight_mode()`/`current_crew_state()`'s `has_controls`/`held_*`
    #: read this field, not `parked_flight_state.parked_active`/anything
    #: on `flight_control_state` -- Lua is the one mode authority
    #: (section 2 of the plan).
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

    #: `plans/9k113-scan-procedure/plan-stage2.md`'s "State" section -- a
    #: `look <where>` queued while OBSERV was off, confirmed on, and now
    #: waiting for `sight_ready`/`sight_phase_is_sighting` both to hold.
    #: Drained once per poll by `drain_pending_point_request`, the same
    #: deferred-action shape `_pending_positional_replies` already
    #: follows. At most one may be pending at a time -- a later `look`
    #: command supersedes it via the ordinary `point_request_transition`
    #: path, same as it would a running bounded look (the plan's own "at
    #: most one of `pending_point_request`/the active bounded-look state
    #: is set at a time" invariant).
    pending_point_request: PendingPointRequest | None = field(default=None, repr=False)

    #: `plans/9k113-scan-procedure/plan-stage2.md` -- the one-shot signal
    #: `body.py` sets (`OpticState.point_clear_label`, forwarded the same
    #: poll it is read) when a bounded `look` just completed `POINT_
    #: SWEEP_COUNT` traversals with nothing found. Drained (spoken) by
    #: `drain_pending_point_clear`, the same per-poll shape `drain_
    #: pending_positional_replies` already has.
    pending_point_clear: str | None = field(default=None, repr=False)

    #: `plans/9k113-scan-procedure/plan-stage2.md`'s "Supersession" --
    #: a one-shot signal `handle_command`/`drain_pending_point_request`
    #: set for `body.py` to apply to `runner.optic_state.bounded_look`,
    #: the one field this class cannot reach directly (it is owned by
    #: `body.ConsolePerceptionRunner`, not `CrewConsole`). `None` (the
    #: default, and the common case) means "nothing to apply this poll" --
    #: mirrors `attack_run_transition`/`observ_transition`/`weapon_safety_
    #: transition`'s own one-shot-signal shape. `"clear"` replaces
    #: `bounded_look` with `None` (a superseding command); a
    #: `BoundedSightLook` instance replaces it with that value (a new
    #: bounded look starting) -- the two are set from the same attribute
    #: because a *start* always implies a *clear* of whatever was running
    #: before it, so the last write in one dispatch is the only one that
    #: needs to reach `body.py`.
    point_request_transition: Literal["clear"] | BoundedSightLook | None = field(
        default=None, repr=False
    )

    #: `plans/effector-sequences/plan.md` D5/D6 -- set at startup (by
    #: `body.py`'s config-loading step) when at least one effector
    #: registry/sequence file failed to load; drained by `drain_config_
    #: error` the first poll the SPU-8 intercom gate reads open. **Not**
    #: in `reset_for_new_mission`'s preserved-field list below in the
    #: sense of being passed through *unconditionally* -- it is passed
    #: through deliberately (D6: "a mission restart does not clear it")
    #: since it describes this *process*'s own startup state, not
    #: per-mission state, the opposite default from every other field
    #: this class resets on a mission (re)start.
    config_error_pending: bool = field(default=False, repr=False)

    #: BL-16 fail-loud (2026-11-20) -- mirrors `body.ConsolePerception
    #: Runner.command_reset_confirmed`, refreshed every poll by `body.py`
    #: right after `_resolve_command_reset` runs (never cached beyond
    #: that one call site). Read by `current_crew_state()` and, through
    #: it, every `flight_control*` gate (`rules.gates._require_
    #: controls`): while `False`, a flight goal is refused `"unable, not
    #: ready"` immediately rather than accepted and held forever with no
    #: feedback. Defaults `True` -- a `CrewConsole` built without a poll
    #: loop driving it (the overwhelming majority of tests) is never
    #: gated by a reset it never runs.
    commands_ready: bool = field(default=True, repr=False)

    #: BL-16 fail-loud (2026-11-20) -- set by `body._resolve_command_
    #: reset` once the aircraft layer is up but the reset has not
    #: confirmed after `body.COMMAND_RESET_CONFIRM_TIMEOUT_S`; drained
    #: by `drain_command_reset_slow` the first poll the SPU-8 intercom
    #: gate reads open. **Preserved across a mission restart**, same
    #: reasoning as `config_error_pending` above -- it describes this
    #: process's own reset state, not per-mission state.
    command_reset_slow_pending: bool = field(default=False, repr=False)

    #: `[[BL-B118]]` -- set by `body._run_crew_text_poll_loop`'s poll
    #: block on a `running -> failed_*` phase transition of `runner.
    #: altimeter_qnh_sync`; drained by `drain_altimeter_qnh_failed` the
    #: first poll the SPU-8 intercom gate reads open. **Not** preserved
    #: across a mission (re)start (unlike `config_error_pending` above):
    #: this condition describes *this mission's* sync attempt, not the
    #: process's own startup state, so it resets with everything else and
    #: is re-armed fresh by the next mission's own attempt if that one
    #: also fails.
    altimeter_qnh_failed_pending: bool = field(default=False, repr=False)

    #: `plans/bl15-mission-start/plan-stage2.md` Stage 6 -- the three
    #: proactive briefing-status one-shot flags, set by `body.py`'s poll
    #: loop from `belief.briefing.BriefingEvents.say_ready`/`say_
    #: questions`/`say_unable`, drained by `drain_briefing_ready`/`drain_
    #: briefing_questions`/`drain_briefing_unable`. **Not** preserved
    #: across a mission (re)start (unlike `config_error_pending`) -- each
    #: describes *this mission's* briefing attempt, and
    #: `advance_briefing_state` re-arms them fresh (or not) from the new
    #: mission's own transitions, never from whatever the previous
    #: mission left pending.
    briefing_ready_pending: bool = field(default=False, repr=False)
    briefing_unable_pending: bool = field(default=False, repr=False)
    #: `[[BL-B143]]` -- set by the waypoint listener thread after MI's Send
    #: (a single bool store), drained by `drain_waypoints_received` on the
    #: poll thread. Not preserved across a mission (re)start.
    waypoints_received_pending: bool = field(default=False, repr=False)

    #: `[[BL-17]]` (`plans/speech-rules/plan.md` D4) -- `body.py`'s own
    #: closure over its `RuleSandbox`/current `RuleSet`/`ActionContext`;
    #: `(token, slots) -> (lines, error)`. Deliberately a plain tuple, not
    #: a `rules.engine.RuleOutcome`, so this module imports nothing from
    #: `rules.engine`/`rules.actions`/`rules.loader` -- the handler
    #: indirection D4 names (those three import `CrewConsole`, so this
    #: module importing any of them back would be the real cycle).
    #: `rules.gates` is a leaf module (depends only on `belief.crew_
    #: state`) with no edge back here, so `_handle_rule`'s own category
    #: gate check (D16) imports it directly -- D4's concern was always
    #: the handler/engine indirection, not every module under `rules/`.
    #: `None` is every test/caller that builds a `CrewConsole` with no
    #: rule engine wired -- `enabled_rule_ids` is then always empty too,
    #: so `handle_command` never reaches `_handle_rule` in that case.
    rule_runner: (
        Callable[[str, dict[str, int | str] | None], tuple[list[str], bool]] | None
    ) = field(default=None, repr=False)
    #: `plans/lua-trigger-rules/plan.md` -- `(trigger, role) -> (lines,
    #: error)`, running every rule bound to that trigger. Built in
    #: `body.py` beside `rule_runner`; `None` when no rule engine is wired.
    trigger_rule_runner: Callable[[str, str], tuple[list[str], bool]] | None = field(
        default=None, repr=False
    )
    #: The rule ids currently dispatchable -- loaded cleanly from
    #: `config/rules/*.lua` **and** accepted by the audio-adapter's own
    #: collision check (D4/D9). `DISPATCHED_COMMAND_TOKENS`'s own readers
    #: (this field's callers) now check static tokens **or** membership
    #: here; a rule id the adapter has since rejected (or that a reload
    #: dropped) is removed from this set by `body.py`, so a stale
    #: transcript naming it answers `NO_SUCH_COMMAND` rather than running.
    enabled_rule_ids: frozenset[str] = field(default_factory=frozenset, repr=False)
    #: `[[BL-17]]` D16 -- `rule_id -> category`, set alongside `enabled_
    #: rule_ids` by every `set_enabled_rule_ids` call (same lifecycle:
    #: reset to `{}` on mission restart, repopulated synchronously by
    #: `body.py`'s own reload handler, same as `enabled_rule_ids` above).
    #: `_handle_rule` falls back to `"always"` for a rule id this map
    #: does not carry -- every real load always sets it (`rules.engine`
    #: validates a rule's category at load time), so the fallback exists
    #: only for a hand-built test fake that enables a rule id without
    #: ever caring about gating.
    rule_categories: dict[str, str] = field(default_factory=dict, repr=False)
    #: Every rule id this process has ever had enabled, union across every
    #: `set_enabled_rule_ids` call -- grows, never shrinks, never reset by
    #: `reset_for_new_mission` (same reasoning as `config_error_pending`:
    #: this describes the process's own history, not per-mission state).
    #: What lets `handle_command`'s final `else` distinguish "a rule id
    #: the adapter just matched against a since-dropped rule" (D4: speaks
    #: `NO_SUCH_COMMAND`, never silent) from "a token that was never a
    #: command at all" (silent + logged, `test_unknown_token_returns_
    #: nothing_and_logs_a_warning`'s own unchanged case). Written only by
    #: `set_enabled_rule_ids` -- never assign `enabled_rule_ids` directly.
    _ever_enabled_rule_ids: frozenset[str] = field(
        default_factory=frozenset, repr=False
    )
    #: `[[BL-20]]` D8 -- "fly to mark N"'s own standing, mode-agnostic
    #: goal. Written by `fly_to_mark` (creation) and `body.py`'s per-poll
    #: driver (`drain_mark_flight`, which calls `belief.mark_flight.
    #: decide_mark_flight` and writes the result back here); cleared by
    #: every rule-facing heading/turn/level-off method and both handover
    #: paths (the Co-moving Fields table in `plans/use-marks/plan.md`) --
    #: `None` whenever no fly-to-mark is standing, including the common
    #: case where none was ever asked for.
    mark_flight_goal: MarkFlightGoal | None = field(default=None, repr=False)
    #: `[[BL-17]]` D6/U13 -- set (or re-set) by `body.py` every time a
    #: rule load/reload has at least one load-time failure. **Re-armed by
    #: every reload that has failures**, unlike `config_error_pending`: a
    #: reload is the user's edit-and-retry loop (U11), so the next load's
    #: own failure set is what matters, not whatever an earlier, possibly
    #: already-fixed load left pending. Resets to its declared default
    #: here and is **not** passed through by `reset_for_new_mission` --
    #: `body.py`'s mission-restart handler recomputes it synchronously
    #: from the fresh reload, the same shape `enabled_rule_ids` above has.
    action_file_error_pending: bool = field(default=False, repr=False)
    #: `[[BL-17]]` D16 -- one rule held pending its category's gate
    #: (`PendingRuleDispatch`'s own docstring). `None` the overwhelming
    #: majority of the time (every category this batch declares other
    #: than `flight_control`'s `settling` window resolves to `PASS`/
    #: `UNABLE` immediately, never `HOLD`). Reset to its declared default
    #: (`None`) on a mission (re)start, same as every other one-shot
    #: command-transition field -- a held command from the mission that
    #: just ended must never be flown into the new one.
    pending_rule_dispatch: PendingRuleDispatch | None = field(default=None, repr=False)

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start (`BL-15`
        Stage 1, `plans/bl15-mission-start/plan.md`). Re-invokes `__init__`
        on this same object, passing through only the fields that must
        survive the reset -- the shared `store`/`tasks` references (their
        own `reset_for_new_mission()` must already have run before this
        call, via `_reset_mission_state`'s explicit ordering, the same
        reasoning as `body.ConsolePerceptionRunner.reset_for_new_
        mission`), the injected collaborators (`brain_client`, `output`,
        `aircraft_client`, `transcript_
        log`, `speech_client`, `speech_log_sink`, `speech_worker`,
        `audio_adapter_reporter`), and
        `silenced` -- whether a pilot's deliberate mute should survive a
        mission restart is an open product question (see the plan's
        "Decisions Requiring User Input"); until decided, this preserves it
        (the conservative default: don't change behaviour the pilot
        explicitly asked for). **`config_error_pending` is also preserved**
        (`plans/effector-sequences/plan.md` D6: "a mission restart does not
        clear it") -- it describes this process's own startup state, not
        per-mission state. **`command_reset_slow_pending` is preserved for
        the same reason** -- it names this process's own reset-confirmation
        state, not this mission's. `commands_ready` is deliberately **not**
        in this list: it resets to its declared default (`True`) and is
        refreshed by `body.py`'s poll loop the very next poll, same
        "resets to default, refreshed by the very next thing that runs"
        shape `enrichment`/`sight_ready` already have below. Everything
        else (`scheduler`, `_pending_
        confirmation`, `_confirmation_expired_sim`, `_brain_turns`,
        `commands_handled`, `last_command_target_contact_id`,
        `attack_run_transition`, `observ_transition`,
        `weapon_safety_transition`, `where_is_it_slots`, `_referent_memory`,
        `_pending_mentions`, `last_message`, `on_ground`, `sight_ready`,
        `enrichment`, `refused`, `_positional_reply_overflow_
        warned`, `altimeter_qnh_failed_pending`, `pending_rule_dispatch`)
        resets to its declared
        default (`attack_run_weapon` among them, `[[BL-B67]]`'s own
        one-shot weapon slot) -- see `refused`'s own field docstring for
        why resetting it here is correct even though a mission (re)start
        is exactly the event that might need to set it right back.
        `on_ground` resetting
        to `True` is harmless either way: `body._check_for_new_mission`
        re-evaluates it from live telemetry the very next poll, same as
        `enrichment`.

        **`[[BL-B106]]` adds two things, both to this same pass-through
        list.** `speech_worker` survives like `speech_client`/
        `brain_client` already do -- the worker thread itself persists
        across a mission restart -- but its *queued content* must not:
        `self.speech_worker.interrupt()` (called below, before `__init__`
        re-runs, since it needs no state this call is about to reset)
        clears the queue first, so a stale pre-restart line (e.g.
        "contact lost" from the mission that just ended) is never spoken
        into the new one. **`audio_adapter_reporter` is added to the
        pass-through list for an unrelated reason: it was a pre-existing
        `BL-B96` omission**, found by checking this list field-by-field
        against the class's own fields rather than assumed -- without it,
        a mission restart silently dropped back to the full-traceback
        push-failure path (`self.audio_adapter_reporter` would reset to
        `None`, the field's own default, on every restart).

        **`[[BL-17]]` adds `rule_runner` to this same pass-through list** --
        the closure itself is built once by `body.py` at process start,
        wrapping a holder that reload updates in place (D2's own re-push
        mechanism), so nothing needs to rebuild it per mission. `enabled_
        rule_ids` **and `rule_categories` (D16)** deliberately reset to
        their declared defaults (empty) and are **not** passed through --
        unlike `rule_runner`, they name *which* rules are currently
        enabled and what category each belongs to, and D2/U11 reload the
        rule files at every mission (re)start; `body.py`'s mission-restart
        handler re-populates both synchronously, in the same
        `set_enabled_rule_ids` call, right after this reset -- the same
        "resets to default, refreshed by the very next thing that runs"
        shape `enrichment`/`sight_ready` already have, not a window where
        a stale set could dispatch a rule that no longer exists."""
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
            audio_adapter_reporter=self.audio_adapter_reporter,
            silenced=self.silenced,
            config_error_pending=self.config_error_pending,
            command_reset_slow_pending=self.command_reset_slow_pending,
            rule_runner=self.rule_runner,
            _ever_enabled_rule_ids=self._ever_enabled_rule_ids,
        )

    def _refusal_response(
        self, now_sim: float, correlation_id: str | None = None
    ) -> list[str] | None:
        """`BL-15` Stage 3's loud-refusal mode. `None` while `self.refused`
        is `False` -- the overwhelmingly common case -- so every caller's
        own dispatch logic runs unchanged; a non-`None` result is the
        fixed `WORLD_MODEL_NOT_LOADED_REFUSAL` line, already printed/
        pushed via `_print`, for the caller to return immediately without
        doing anything else.

        **Checked at the top of all three of this class's production
        entry points** (`handle_command`, `handle_line`, `handle_
        transcript`) rather than at one shared call site, because there
        is no single generic dispatcher all three already funnel through:
        F10 selections and a committed voice "act" disposition reach
        `handle_command` directly; typed crew-text and voice's
        "fallthrough" disposition reach `handle_line` directly (the latter
        via `_act_on_voice_decision`, not through `handle_command` first);
        voice itself enters through `handle_transcript`, which may act,
        confirm, say-again, or fall through without ever calling the other
        two. The same check, the same fixed string, at each, is the
        actual single source of truth here -- not a single call site."""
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
        """`addressed` (`plans/brain-tool-calls/plan.md` D4) is `None` for
        a typed console line -- this method's own entry point for that
        surface -- and computed here from `belief.utterance.
        opens_with_vocative`, the typed-console twin of `audio-adapter`'s
        `opens_with_wake_word`. Voice's "fallthrough" disposition
        (`_act_on_voice_decision`) instead passes the wire's own
        `addressed` flag explicitly, since body-layer cannot re-derive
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
        # `[[BL-B81]]`: typed "radio check" / greeting routes straight to
        # `handle_command` -- the single dispatcher -- same as voice's
        # "act" disposition already does, rather than through
        # `_handle_utterance`'s contact-reference grammar, which has no
        # row shaped for a reference-less command (see
        # `_match_radio_check_or_greeting`'s own docstring).
        radio_check_or_greeting = _match_radio_check_or_greeting(stripped)
        if radio_check_or_greeting is not None:
            token, slots = radio_check_or_greeting
            return self.handle_command(token, now_sim, slots=slots)
        # `[[BL-B102]]` -- reset before dispatch, same reason/convention as
        # `handle_command`'s own reset block: `_act` (via `_handle_
        # utterance`) sets this when it has a subject, and a stale value
        # from an earlier typed line must not leak into this one.
        self._pending_mentions = None
        if addressed is None:
            addressed = opens_with_vocative(stripped)
        lines = self._handle_utterance(stripped, now_sim, addressed, pick=pick)
        self._print(lines, now_sim, bypass_gate=False, mentions=self._pending_mentions)
        return lines

    def drain_events(self, now_sim: float) -> list[str]:
        """Speak at most one currently-unacknowledged event, chosen and
        rendered fresh from current belief by `self.scheduler.tick`
        (`belief.callouts.CalloutScheduler`, see that module's docstring
        and `_print`'s docstring). Called once per poll from `body.py`'s
        poll loop, after `ContactStore.tick()`.

        Passes the current attack-run target's contact id, if any
        (`plans/attack-run/plan.md` Decision 5), so the scheduler can
        suppress `_WATCHED_ONLY_KINDS` events about that one contact --
        the struck range countdown chief among them -- for the run's
        duration, without this method needing to know why.

        **`BL-15` Stage 3 fix: no proactive speech while `self.refused`.**
        Today's call graph only ever reaches refusal mode immediately
        after a full reset (`ContactStore` empty, nothing to drain), which
        makes this guard currently incidental rather than load-bearing --
        see the review that required it (`plans/bl15-mission-start/
        review.md`, Batch 2 "(a)") for why that was not good enough on its
        own. `self.scheduler.tick` still runs (so any event does get
        consumed out of the store rather than piling up to be spoken
        stale once refusal clears), its result is just never reached by
        `_print` or returned to the caller -- drain and discard, not leave
        queued."""
        target_task = self._active_attack_target_task()
        attack_run_target_contact_id = (
            target_task.contact_id if target_task is not None else None
        )
        spoken = self.scheduler.tick(
            self.store,
            now_sim,
            self.enrichment,
            attack_run_target_contact_id=attack_run_target_contact_id,
        )
        if self.refused:
            return []
        # A scheduler-drained line never carries `bypass_gate=True` (only an
        # injected `UrgentCall`, routed through `handle_line`'s
        # `!inject-urgent` branch, does) -- see `_print`'s docstring.
        # `[[BL-B102]]`: `scheduler.last_spoken_mention` is this same
        # `tick()` call's own subject, `None` when `spoken` is `[]`.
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
        edge of the real 960 (guidance-unit READY) lamp (`BL-B66` Stage 2,
        `plans/9k113-effectors/plan.md` explore-notes point 5: "One
        callout: 'Guidance unit ready'. No per-switch narration."; edge-
        only behaviour per `plans/9k113-sight-pointing/plan.md` decision
        2, "only on change").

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
        itself (`plans/atgm-run-sight-tracking/plan.md`, user: *"Say
        'tracking' when on target."*) -- the same edge-only shape `drain_
        guidance_unit_ready` already uses for the 960 lamp, read here
        from `body._sight_lock_seen` instead of a readback arg.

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
        silenced` (`plans/effector-sequences/plan.md` D5/D6). Called every
        poll, unconditionally, same shape as `drain_guidance_unit_ready`
        above -- the flag only ever gets set once, at startup, so there is
        no "re-arm" case to track across polls the way the lamp edge needs.

        `intercom_open` is the caller's own `GET /spu8/state` `gate_open is
        True` reading -- `None` (no SPU-8 sample yet, or an `Export.lua`
        predating that feed) must never open the gate, the console banner
        at startup is this line's fallback channel. Silenced defers
        (D6 doesn't say "lost if silenced") -- the flag stays set and this
        method tries again next poll, same posture `silenced`'s own field
        docstring describes for every other spoken line."""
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
        """`[[BL-B118]]` (`plans/bl16-qnh-mission-start/plan.md`, "The
        closed loop" step 4) -- mirrors `drain_config_error`'s shape
        exactly: speaks one of two fixed lines the first poll `self.
        altimeter_qnh_failed_pending and intercom_open and not self.
        silenced`, held (not dropped) while either gate is closed.

        `phase` is the sync run's own phase at drain time (the caller
        reads `runner.altimeter_qnh_sync.phase`, this class holds no
        reference to the run itself) -- `ALTIMETER_QNH_NO_RESPONSE_LINE`
        for `"failed_no_response"`, `ALTIMETER_QNH_TIMEOUT_LINE` for
        `"failed_timeout"`. `None` only if the flag is somehow pending
        with no run left to explain it (cannot happen on the one call
        site today, since a mission reset clears both together), treated
        as "nothing to say yet" rather than guessing a line."""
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
        """Shared gating for the three briefing lines (`plans/
        bl15-mission-start/plan-stage2.md` Stage 6, "Lines" section) --
        held while `not pending`, the intercom is closed, `self.silenced`,
        `self.refused` (`BL-15` Stage 3's loud-refusal mode -- the plan's
        own "Lines" prose and Stage 6's test list both name this as a
        fourth gate these three lines carry that `drain_config_error`
        does not), or the channel is modeled busy (`self.scheduler.
        busy_until_sim`, "when nothing else is being said"). Returns
        whether the line was actually spoken, so each public `drain_
        briefing_*` method only has to clear its own flag on `True`."""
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

    def drain_briefing_ready(self, now_sim: float, *, intercom_open: bool) -> None:
        """Speaks `BRIEFING_READY_LINE` the first poll `self.briefing_
        ready_pending` and every gate in `_drain_briefing_line` passes."""
        if self._drain_briefing_line(
            now_sim,
            intercom_open=intercom_open,
            pending=self.briefing_ready_pending,
            line=BRIEFING_READY_LINE,
        ):
            self.briefing_ready_pending = False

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
        that completed this poll (`[[BL-B119]]`) -- `belief.
        effector_engine.EffectorRunState.spoken`, already in execution
        order (row order within a trigger, fire order across triggers;
        see that module's docstring), fed through this class's normal
        speech path. Called once per poll from `body.py`, right after
        `advance_effectors` -- unconditionally, same "every poll" shape
        as `drain_config_error`; `_print` on an empty tuple is already a
        no-op, so no guard is needed here."""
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
        re-rendered at *that* later tick's own `now_sim` (Stage 6, `plans/
        voice-latency-instrumentation/plan.md`) -- the one piece shared by
        every positional readback (`select_target`, `mark_target`, `step`,
        `follow`, `watch_nearest`/`watch_nearest_air_defence`, the `report`
        family), so each only has to say *how* to re-render itself, never
        *whether* to.

        Returns `render`'s own lines when spoken now (the caller's existing
        `_print` call, via `handle_command`'s tail, is what actually speaks
        them -- this method only decides timing), or `[]` when deferred --
        indistinguishable, from `handle_command`'s own perspective, from any
        other command whose readback happens to be empty."""
        if now_sim >= self.scheduler.busy_until_sim:
            # `[[BL-B102]]` -- carried for `handle_command`'s/
            # `handle_line`'s own tail `_print` call to pick up, exactly as
            # `render`'s own closed-over `contact_id` is already known at
            # this same dispatch-time point; see `_pending_mentions`'
            # field docstring.
            self._pending_mentions = mentions
            return render(now_sim)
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
        self._pending_positional_replies.append(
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

    def drain_pending_positional_replies(self, now_sim: float) -> list[str]:
        """Speaks every deferred positional readback whose queueing
        command's channel-busy delay has now cleared (Stage 6, `plans/
        voice-latency-instrumentation/plan.md`) -- the F8 2026-10-20
        sortie's finding (*"current information, not old. Though the real
        problem here is the many second delay"*). Called once per poll from
        `body.py`, alongside `drain_events`/`drain_brain`.

        Entries are checked in queued order, and a spoken entry's own
        `_print` call can itself re-claim the channel (`note_reply`) --
        checked fresh on every iteration, not cached from the top of this
        method, so a later entry in the same poll correctly finds the
        channel busy again and keeps waiting rather than being spoken out
        of turn. No attempt is made to force every pending entry out in one
        poll regardless of occupancy; that would defeat the mechanism this
        method exists to serve.

        **`BL-15` Stage 3's same posture as `drain_events`/`drain_brain`:
        no proactive speech while `self.refused`** -- every currently
        pending entry is dropped rather than held, since a readback about a
        world model that was just unloaded would be speech about nothing
        this console can still vouch for; a mission (re)start would have
        reset this list anyway."""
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
        """`plans/brain-layer/plan.md` -- drains `self.brain_client.
        poll_replies()`, revalidates each reply against *current* belief
        (D4) and speaks the result; first expires any brain turn that has
        outlived its budget (D9, `_expire_overdue_brain_turns`), then
        speaks D8's deterministic "stand by" for any turn still
        outstanding past `STAND_BY_AFTER_S`. Called once per poll from
        `body.py`'s poll loop, alongside `drain_events`/`_poll_
        transcripts` -- the established pattern for pulling asynchronous
        input into this loop without ever blocking it (`belief.
        brain_client.BrainLayerClient.handle`'s own docstring is where
        the never-blocks guarantee actually lives; this method is a
        plain synchronous poll, like the other two).

        **`BL-15` Stage 3 fix: no proactive speech while `self.refused`.**
        `self.brain_client.poll_replies()` is still drained -- a reply
        left queued in the brain client here would otherwise surface
        later, once refusal clears, as speech about a world model it was
        never computed against -- but each reply only pops its turn from
        `_brain_turns`, **not** run through `_handle_brain_reply`. That
        method calls `self._print` unconditionally and, via `_handle_
        brain_pick`/`_handle_brain_confirm`, can call `self._act` -- both
        real side effects discarding a return value does not undo, so it
        cannot be reused here without defeating the guard it is meant to
        enforce. `_expire_overdue_brain_turns`/`_speak_stand_by_if_due`
        are skipped entirely for the same reason (nothing is "overdue" or
        worth announcing while refused). Drain and discard, matching
        `drain_events`'s identical choice -- see the review that required
        this (`plans/bl15-mission-start/review.md`, Batch 2 "(a)")."""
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
                # D6: "at most one tool execution per poll" -- a second
                # `tool_call` reply landing in the same poll's batch
                # (only possible if more than one accumulated in the
                # client's reply buffer between polls) is simply not
                # acted on this poll; it is still sitting in
                # `self.brain_client`'s own buffer only if a fresh
                # `poll_replies()` call would return it again, which it
                # would not (already drained above) -- so in practice
                # this guards the same-poll-batch case only, and a
                # dropped extra tool_call here means that round's own
                # continuation is simply never posted, which the turn's
                # budget expiry (D9) already covers if it recurs.
                if tool_executed_this_poll:
                    continue
                tool_executed_this_poll = True
            lines.extend(self._handle_brain_reply(reply, now_sim))
        lines.extend(self._expire_pick(now_sim))
        return lines

    # -- `[[BL-B174]]` step 4: the brain's template pick -------------------

    def _start_pick(self, request: PickRequest, now_sim: float) -> list[str]:
        """Post the offered lines and hold them (D2/D7). Nothing is spoken
        while the brain decides; with no brain, today's "say again". Returns
        the lines to speak -- the caller prints them."""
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
        """Past `TEMPLATE_PICK_TIMEOUT_S`: "say again", once (D7)."""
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
        unheard value, or say again (D3/D8). A reply for any pick but the
        current one is dropped."""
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
        """One speech-log row per pick end (D9): what was offered, what was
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
        """D9's turn budget: an addressed utterance that has waited
        `BRAIN_REPLY_MAX_AGE_S` with no reply is popped and answered
        `unable NO_ANSWER` once (`plans/brain-tool-calls/plan.md` D4
        table), replacing the old silent discard (E2). A reply that
        arrives for a turn already popped here is simply untracked --
        `_handle_brain_reply`'s own `turn is None` branch discards it,
        the same as any other reply raced by a newer escalation."""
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
        """Supersede every currently outstanding brain turn at once --
        `plans/brain-tool-calls/plan.md` Co-moving Fields: a new
        addressed utterance (`_start_brain_turn`) pops every older turn
        silently, and the same primitive is what `cancel_nevermind` would
        call once that token has a real dispatch path (it has none yet --
        `audio-adapter`'s `vocabulary.ROUTING_TOKENS` lists it, but no
        `command_matcher`/`crew_console` code resolves it to anything
        today). Returns the popped ids so the caller can drop any `_
        pending_positional_replies` entry tagged with one of them."""
        popped = tuple(self._brain_turns)
        self._brain_turns.clear()
        return popped

    def _drop_positional_replies_for_turns(self, turn_ids: Collection[str]) -> None:
        """Drop every deferred positional readback tagged
        (`_PendingPositionalReply.brain_turn_id`) with one of `turn_ids`
        -- a readback for a brain turn that has just been superseded or
        expired must never surface later as if it still answered the
        pilot's current question (E5). A no-op in Stage 1: nothing sets
        `brain_turn_id` yet (see that field's own docstring), so this
        always iterates to an unchanged list -- the mechanism is wired
        now so Stage 3's brain-command dispatch has somewhere to plug
        in without a second pass over this class."""
        if not turn_ids:
            return
        self._pending_positional_replies = [
            entry
            for entry in self._pending_positional_replies
            if entry.brain_turn_id not in turn_ids
        ]

    def drain_speech_results(self, now_sim: float) -> None:
        """`[[BL-B106]]` (`plans/async-speech/plan.md` Decision 2) --
        pops every result `self.speech_worker` has deposited since the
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
        every other `drain_*` method already has, but is not needed
        here: each result already carries its own real `push_sent_wall`/
        `push_acked_wall`/`push_duration_s`, measured by the worker at
        the moment the push actually happened, not derived from this
        call's own timing. A true no-op when `speech_worker` is unset
        (the fallback path's lines are logged synchronously by `_print`
        itself, and never reach a worker's results list at all)."""
        del now_sim  # unused -- see docstring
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

    def _speak_stand_by_if_due(self, now_sim: float) -> None:
        """D8: speak "stand by" **once** for any brain turn that has been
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
        """D4's revalidation table, in full -- plus D10's validator
        (`belief.brain_reply.validate_brain_reply`), run first: a reply
        this class did not itself ask for a valid answer to (a `PICK` of
        an unoffered id, an ungrounded `BECAUSE` quote, an unknown
        `CONFIRM` token, an unrecognised `UNABLE` reason) is degraded to
        `ASK`/`UNABLE NO_MATCH` *before* any of D4's own table applies --
        D4 revalidates a reply against *current* belief, D10 validates
        that it was ever a legal reply at all; the two are independent
        checks in sequence, not alternatives.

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

        if reply.kind in ("answer", "command", "ask", "unable"):
            # `plans/brain-tool-calls/plan.md` D1/D3/D7 -- every addressed
            # turn is the tool-loop mode now (`_start_brain_turn` always
            # sends `mode="addressed"`), so `ToolLoopDecider` is the only
            # thing that ever answers one, and it only ever emits these
            # four kinds plus `tool_call` (handled above). `pick`/
            # `confirm` below are the BR-1 decider's own kinds, kept for
            # that decider's own (now unaddressed-only, in practice
            # unreachable per U1) callers -- not a shape a tool-loop turn
            # can produce.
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
            # `[[BL-17]]` D4: "static tokens union enabled rule ids" --
            # even though this BR-1 decider path is, per the comment
            # below, unreachable in practice today.
            DISPATCHED_COMMAND_TOKENS | self.enabled_rule_ids,
        )

        if reply.t_sim is not None and now_sim - reply.t_sim > BRAIN_REPLY_MAX_AGE_S:
            logger.info(
                "discarding stale brain reply for %s (age %.1fs)",
                reply.utterance_id,
                now_sim - reply.t_sim,
            )
            return []

        # `[[BL-B102]]` -- reset before dispatch, same convention as
        # `handle_command`'s/`handle_line`'s own reset: only `_handle_
        # brain_pick` (via `_act`) ever sets this.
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
        """D3/D1: validate the call, execute it **at most once** (the
        caller, `drain_brain`, already enforces "at most one tool
        execution per poll" across the whole batch), append the step,
        advance `round`, and either post the continuation or -- past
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
                    # Security review (`plans/brain-tool-calls/
                    # security-review.md`): a `BrainTool.invoke` raising
                    # must not propagate through `drain_brain` into
                    # body.py's poll loop -- that thread also owns
                    # perception/belief/speech, same posture as
                    # `_poll_transcripts`'s own per-call isolation in
                    # `body.py`. Degrade this turn exactly like the
                    # round-cap path below, never a new reason.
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
        """D3 rule 6/D9's round-cap degrade: "which one?" (D4-revalidated,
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
        """D7's `ask(refs)` final: "Which one, ...?" over the candidates
        -- `refs` from the reply when it names a known candidate set,
        otherwise the turn's own most recently offered set, so a model
        that names no `refs` at all still gets a real question rather
        than a bare "Which one?" when candidates exist.

        **D4 revalidation applies here too**: a contact-shaped handle
        (`CONTACT_...`) no longer in the store by now is dropped from
        the survivors before asking -- `belief.crew_console`'s existing
        "ids are rechecked against current belief at speech time" rule,
        unchanged by which wire generation produced the reply. Zero
        survivors -> "lost him"; exactly one -> reported directly
        (there is nothing left to ask); two or more -> the question."""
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
        candidates = tuple(
            ReferenceCandidate(id=cid, why=text) for cid, text in survivors
        )
        return [render_disambiguation(candidates).text]

    def _handle_brain_turn_final(
        self, reply: BrainReply, turn: BrainTurn, now_sim: float
    ) -> list[str]:
        """D3's validator first (`validate_turn_final`), exactly the same
        "validate before acting" posture `_handle_brain_reply`'s old BR-1
        branch already has -- then D7's rendering per kind. `mentions`
        (`[[BL-B102]]`) are planted only by a successfully rendered
        `contacts`/`memory` answer, same convention as every other
        successful readback in this class.

        **`command` is special-cased ahead of the shared tail `_print`
        call below**, not folded into it: `_handle_brain_command`
        dispatches through `handle_command`, which already calls
        `self._print` itself (its own existing tail, exactly as any
        voice/confirm-band dispatch does) -- calling it a second time
        here would double-speak every brain command's readback."""
        reply = validate_turn_final(reply, turn, turn.transcript)
        if reply.kind == "command":
            return self._handle_brain_command(reply, now_sim)
        mentions: list[Mention] | None = None
        if reply.kind == "unable":
            lines = [render_unable(reply.reason or "CANNOT_ANSWER").text]
        elif reply.kind == "ask":
            lines = self._render_turn_ask(reply.refs, turn, now_sim)
        else:  # "answer"
            lines, mentions = self._render_turn_answer(reply, now_sim)
        self._print(lines, now_sim, mentions=mentions)
        return lines

    def _handle_brain_command(self, reply: BrainReply, now_sim: float) -> list[str]:
        """D5/Stage 3: a validated `command` final dispatches through the
        single `handle_command` dispatcher -- the exact phrasebook path
        (E3), so readback/task/marker/cancel semantics are the
        phrasebook's own, by construction. **`[[BL-B102]]`'s way (A7)**:
        a `target` is planted directly into `_referent_memory`, not
        `_pending_mentions` -- `handle_command` resets the latter on
        entry, and `_resolve_referent_target` (what `slots={"referent":
        True}` actually triggers) reads the former. The model never
        fills `descriptor`/`clock` itself (D5): a resolved `target`
        always arrives as a bare referent, letting whichever handler
        `token` dispatches to resolve it exactly as "follow it"/"mark
        that" already do on the voice path.

        `_pending_brain_turn_id` (R6) is set for the one `handle_command`
        call below so a positional readback it defers (`_speak_or_defer`)
        is tagged with this turn -- a later addressed utterance
        superseding this turn then drops it (`_drop_positional_replies_
        for_turns`, wired since Stage 1)."""
        token = reply.token
        assert token is not None  # guaranteed by `_validate_turn_command`
        slots: dict[str, int | str] | None = None
        if reply.target is not None:
            self._referent_memory.record(
                [Mention(kind="contact", id=reply.target, t_sim=now_sim)], now_sim
            )
            slots = {"referent": True}
        self._pending_brain_turn_id = reply.utterance_id
        try:
            return self.handle_command(token, now_sim, slots=slots)
        finally:
            self._pending_brain_turn_id = None

    def _render_turn_answer(
        self, reply: BrainReply, now_sim: float
    ) -> tuple[list[str], list[Mention] | None]:
        """D7's four answer forms, rendered at speech time against
        *current* belief (D4) -- a contact named by `form == "contacts"`
        that is gone by now speaks "lost him" (D4's own wording), never a
        stale readback."""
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
        """D9: a `CONFIRM <token>` reply sets `_pending_confirmation`,
        reusing the exact mechanism the voice confirm-band already built
        -- "there is not a second confirm mechanism." D10's membership
        check (`token` must be in `DISPATCHED_COMMAND_TOKENS`) is now
        `belief.brain_reply.validate_brain_reply`'s job, run by
        `_handle_brain_reply` before this method is ever called -- a
        `reply.kind` that reaches here as `"confirm"` has already had its
        token validated. The inline check below is kept as a second,
        cheap line of defence rather than removed, in case a future
        caller ever reaches this method without going through the
        validator first. `[[BL-17]]` widens the membership check to
        "static tokens or an enabled rule id" (D4), same as every other
        reader of `DISPATCHED_COMMAND_TOKENS`."""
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
        """D4: `PICK <id>`, contact still present -> act and read back as
        today; contact gone -> "lost him"."""
        contact_id = reply.contact_id
        if contact_id is None or _find_contact(self.store, contact_id) is None:
            return [render_lost_contact().text]
        return self._act(replace(parse, referenced_contact_id=contact_id), now_sim)

    def _handle_brain_ask(self, parse: PartialParse, now_sim: float) -> list[str]:
        """D4: `ASK` revalidates against *current* survivors among the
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
        command is evaluated -- extracted from `handle_command`'s own
        preamble (unchanged logic) so `[[BL-17]]`'s rule-dispatch error
        rollback (D6: "every one-shot transition field set during this
        dispatch is cleared") can call the identical reset rather than a
        second, driftable copy of the same field list.

        See `last_command_target_contact_id`'s own docstring for why a
        stale value from an earlier `follow` must not leak into this
        command's evaluation -- the same reasoning applies to every field
        reset here. `where_is_it_requested`/`where_is_it_slots` are
        deliberately **not** reset here (`plans/brain-tool-calls/plan.md`
        R1) -- see `handle_command`'s own history for the full reasoning;
        that reasoning does not change for the rollback call, since a rule
        dispatch never sets either field (no rule reaches `_handle_where_
        is_it`)."""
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
        self, ids: frozenset[str], categories: Mapping[str, str] | None = None
    ) -> None:
        """The one writer of `enabled_rule_ids`/`rule_categories` --
        `body.py` calls this instead of assigning either field directly,
        so `_ever_enabled_rule_ids` (that field's own docstring) always
        grows alongside `enabled_rule_ids`. `categories` is `None` only
        for a test that does not care about gating -- every real
        `body.py` call site passes the same `rule_id -> category` map,
        derived from the live `RuleSet`, on *every* call this reload
        makes (including `_push_rules`'s own later, narrower call), so
        the map is never half-updated between a reload's two calls."""
        self.enabled_rule_ids = ids
        self._ever_enabled_rule_ids |= ids
        if categories is not None:
            self.rule_categories = dict(categories)

    def flight_mode(self) -> Literal["overlay", "axes"] | None:
        """BL-16 Stage 2 (`plans/flight-desired-state/plan.md`) -- the
        **one** place that decides which mode is live, read by `rules.
        actions._by_mode` for every one of the 16 shipped flight actions
        it wraps. Reads `flight_authority_state.fd_mode` alone now --
        `Export.lua`'s `flight_desired` module is the one mode
        authority (section 2 of the plan: "Lua derives the mode every
        frame; nothing sets it directly"). `"overlay"` for `fd_mode ==
        "m2"`; `"axes"` for `fd_mode == "m1"`; `None` otherwise (`"off"`/
        `"taking"`/no sample yet -- nobody flying through either
        mechanism, or still mid-capture).

        **Never returns `"overlay"` unless the mirror says `m2`** (the
        plan's own "The mode-2 seam": `fd_has_m2=false` on an aircraft
        without mode 2 means `fd_mode` is never `"m2"` either, so this
        falls through to `None`/`"axes"` with no aircraft-type check
        needed here)."""
        fd_mode = self.flight_authority_state.fd_mode
        if fd_mode == "m2":
            return "overlay"
        if fd_mode == "m1":
            return "axes"
        return None

    def current_crew_state(self) -> CrewState:
        """`[[BL-17]]` D16/D17 -- built fresh from `self.flight_
        authority_state` on every call, never cached: the category gate
        (`_handle_rule`/`drain_pending_rule_dispatch`) and (Stage 3c)
        the decision to push `PUT /crew_state` must read the same
        computed value within one poll (plan's "Co-moving Fields"
        table). `seat` is derived from `self.parked_flight_state.
        player_seat` (`[[BL-B123]]`); `hands_free`/`eyes_free` remain
        named stubs -- see `CrewState`'s own docstring for why.

        **BL-16 Stage 2 (`plans/flight-desired-state/plan.md`): `has_
        controls`/`held_*` read the one `flight_authority_state` mirror
        now, not `parked_flight_state`/`flight_control_state`** --
        `has_controls` is true for `fd_mode` in `("taking", "m1",
        "m2")` (mid-capture counts: Decision 13's recovery phrase must
        always act, and a command given the instant a voice take lands
        should not be refused for a poll it was in flight). `held_
        heading`/`held_altitude`/`held_speed` are `flight_authority_
        state.heading_deg`/`alt_m`/`ias_kmh` directly -- `Export.lua`'s
        own edge handler already seeds these from the measured aircraft
        state at a take and from the overlay's set values at a park
        (`flight_desired.lua`'s `reseed_from_measured`/`reseed_from_
        overlay`), so the "fall back to measured when nothing commanded
        yet" merge this method used to do by hand is now Lua's own job.

        **`commands_ready` (BL-16 fail-loud, 2026-11-20)** is passed
        straight through from `self.commands_ready` -- a plain field
        `body.py`'s poll loop refreshes, not a derivation this method
        computes, since it names a fact about this process's reset
        channel, not about `flight_authority_state`."""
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
        )

    def queue_effector_write(
        self, request_id: str, effector: str, value: str, says: str | None
    ) -> None:
        """The one construction site for `PendingEffectorWrite`. Inside
        a `_dispatch_rule` call on the calling thread, appends to that
        call's own thread-local buffer (`_dispatch_write_buffer_local`)
        instead of `pending_effector_writes` directly -- the entry only
        reaches the shared list if and when `_dispatch_rule` itself
        commits the buffer, never before (Stage 3d re-review, Fix 4
        round 2: round 1 appended straight to the shared list and rolled
        back by identity afterward, which the poll loop's own
        unconditional drain could win a race against). Outside any
        dispatch -- the one caller that reaches this with no open buffer
        is a test that calls `run_rule` directly rather than through
        `handle_command`/`_dispatch_rule` -- there is no dispatch to
        commit against, and also none to roll back, so the entry is
        appended straight to the shared list exactly as before."""
        write = PendingEffectorWrite(
            request_id=request_id, effector=effector, value=value, says=says
        )
        buffer = getattr(self._dispatch_write_buffer_local, "buffer", None)
        if buffer is not None:
            buffer.append(write)
        else:
            self.pending_effector_writes.append(write)

    def queue_effector_table(self, table: EffectorTable) -> None:
        """`effector.execute(t)`'s queue entry (`plans/lua-trigger-
        rules/plan.md`) -- same buffer-then-commit path as
        `queue_effector_write`, so a speech rule that errors after
        `execute` queues nothing, as for `effector.write`."""
        buffer = getattr(self._dispatch_write_buffer_local, "buffer", None)
        if buffer is not None:
            buffer.append(table)
        else:
            self.pending_effector_writes.append(table)

    def _dispatch_rule(
        self, rule_id: str, slots: dict[str, int | str] | None
    ) -> list[str]:
        """The actual `rule_runner` call plus D6's error rollback --
        shared by `_handle_rule`'s immediate `PASS` and `drain_pending_
        rule_dispatch`'s later one, so the two dispatch paths can never
        disagree about what a Lua error does. `rule_runner` is only ever
        `None` in a test that builds a `CrewConsole` with no rule engine
        wired -- a category gate can only reach `PASS` for a `token`
        that is a member of `enabled_rule_ids` (empty by default), so
        this is unreachable in that case; the `assert` documents that
        rather than silently returning `[]`.

        Buffer-then-commit (Stage 3d re-review, Fix 4 round 2,
        `plans/speech-rules/review-stage3d.md`'s "Re-review (Fix 4)"
        section): opens a fresh thread-local buffer before calling
        `rule_runner`, so any `effector.write` the handler makes --
        possibly more than one -- lands in this call's own buffer via
        `queue_effector_write`, never directly on the shared
        `pending_effector_writes`. On success, the buffer's entries are
        extended onto the shared list in one `list.extend` call (GIL-
        atomic, same no-lock posture `list.append` already relied on);
        on a Lua error, the buffer is simply discarded -- nothing it
        holds was ever visible on the shared list for the poll loop's
        own unconditional drain (Required Fix 1) to pick up, so there is
        nothing left to roll back by the time this returns. This
        replaces round 1's identity-stamped filter-after-the-fact, which
        a drain landing between "write appended" and "rollback runs"
        could defeat (`project_bl17_fix4_rollback_races_fix1_drain.md`).
        This does not cover D20's own already-accepted case: an ad hoc
        write that commits cleanly here and only fails on a *later*
        poll, after this dispatch has already returned -- that is not a
        dispatch-time error at all, and stays unrolled-back exactly as
        D20 decided."""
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
        """Dispatches a rule id (`[[BL-17]]`, `plans/speech-rules/
        plan.md` D4/D16) -- looks up the matched rule's category and
        runs its gate (`rules.gates.check_gate`) **before** the rule's
        handler ever runs:

        - `PASS` -- calls `_dispatch_rule` exactly as `_handle_rule`
          always has.
        - `UNABLE` -- speaks the gate's own reason and never calls the
          runner at all (a spy runner in a test can assert zero calls).
        - `HOLD` -- speaks nothing yet; records `pending_rule_dispatch`
          for `drain_pending_rule_dispatch` to re-check on a later poll
          (the takeover-settle vignette, Q12 "hold and fly when ready").
          A rule id missing from `rule_categories` falls back to
          `"always"` -- see that field's own docstring."""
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

    def drain_pending_rule_dispatch(self, now_sim: float) -> list[str]:
        """`[[BL-17]]` D16's hold-and-retry. Called once per poll from
        `body.py`, beside `drain_ai_pilot_wheel_speech`, after `advance_
        parked_flight_state` has refreshed `parked_flight_state` this
        poll -- so `current_crew_state()` here sees the same poll's
        state `_handle_rule` would have. Re-checks the held category's
        gate against the *current* `CrewState`, not the one at match
        time:

        - `PASS` -- the command happens now, exactly as if it had been
          said at this later moment (never narrated as delayed, matching
          this project's existing "never narrate settlement" posture).
        - still `HOLD`, timeout not yet elapsed -- does nothing, waits
          for the next poll.
        - `UNABLE` (the player unparked while holding), or the timeout
          elapsed while still `HOLD` -- speaks `render_unable(reason)`
          once and clears the field.

        A second rule matched while one is already held replaces it in
        `_handle_rule` (latest wins, U21) -- this method only ever sees
        the most recently held one."""
        pending = self.pending_rule_dispatch
        if pending is None:
            return []
        outcome = check_gate(pending.category, self.current_crew_state())
        # D19/U22 -- same scoping as `handle_command`'s own rule branch:
        # a flight-category rule's own readback may cut off an in-flight
        # routine callout, but only while he actually has controls (an
        # `UNABLE` verdict here means he lost them while held, so this
        # stays `False` for that line). `flight_handover` never actually
        # reaches `HOLD` (its gate always `PASS`es, BL-16 mode 1 Decision
        # 22) so this branch is unreachable for it in practice -- widened
        # anyway to keep this check and `handle_command`'s own identical
        # one from silently diverging.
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
        """Dispatches one player-issued command token -- originally F10
        radio-menu selections only (`plans/f10-crew-commands/plan.md`),
        now the single dispatcher for every input surface that resolves
        to a token: a voice `"act"` disposition (`_act_on_voice_decision`)
        and a committed confirm-band answer (`handle_transcript`). The F10
        radio-menu transport (`aircraft_client.get_f10_commands`, the Hook
        script, the collector-side receiver/queue) was removed entirely by
        `BL-B96`. Renamed from `handle_f10_command`
        (`plans/voice-command-completeness/plan.md` Stage 1, Decision 4) --
        the F10 radio menu was the transport being retired, not the concept
        this method dispatches, which voice already shared with it.

        **`DISPATCHED_COMMAND_TOKENS`** (module-level, below) is the
        canonical "what has real behaviour here" set -- `test_crew_console.
        py` asserts every member either returns a non-empty result or is a
        documented no-op (`stop_talking`). `wake_petrovich`/
        `cancel_nevermind` are never passed to this method at
        all (handled above it, per the module docstring); an unrecognized
        token (including a genuinely unknown one) is now **logged**, not
        silently swallowed -- the failure mode this milestone exists to fix
        was silence: a recognised token reaching this method and doing
        nothing was indistinguishable, from the cockpit, from not having
        been heard at all.

        **`say_again` is dispatched here too, but first and apart from the
        rest** (`[[BL-B157]]`, `plans/say-again-repeat/plan.md` D1/D2) --
        see the early branch immediately below. It skips `_note_player_
        command`/`_reset_one_shot_command_state`/`ptt_release_wall`/the
        `self.silenced = False` reset entirely: "say again" asks Petrovich
        to repeat himself, not to command anything, so none of this
        method's per-dispatch state changes for it (E4).

        `correlation_id` (Stage 3, `plans/voice-latency-instrumentation/
        plan.md`) identifies which recognised transcript produced this
        dispatch -- `None` for F10/typed-console dispatch and a committed
        confirm-band answer alike, unchanged behaviour. Threaded to every
        positional-readback handler (Stage 6) so a readback deferred
        because the channel was modeled busy can still be joined back to
        the command that asked for it once it is actually spoken."""
        # `BL-15` Stage 3: checked first, before anything else this method
        # does -- while refused, nothing is dispatched, nothing counts
        # as a command for `commands_handled`/silence-ending purposes,
        # and no per-dispatch state (`last_command_target_contact_id`/
        # `attack_run_transition`/`observ_transition`) is touched. The
        # pilot gets exactly the fixed line and nothing else happens.
        refusal = self._refusal_response(now_sim, correlation_id=correlation_id)
        if refusal is not None:
            return refusal
        # `[[BL-B157]]` D1/D2 -- checked before `_note_player_command`/
        # `_reset_one_shot_command_state`/`ptt_release_wall`/the silence
        # reset below, on purpose: "say again" must not count as a command
        # for any of those, and must not end silence (E4, alignment answer
        # 8). `_handle_say_again` returns a non-empty list on every branch.
        if token == "say_again":
            return self._handle_say_again(now_sim, correlation_id=correlation_id)
        # `[[BL-B168]]` -- an open target question is answered only by
        # "group N"; any other command drops it (Amendment 1).
        if (
            token == "choose_group"
            and self._target_choice_option(now_sim, slots) is None
        ):
            lines = [render_say_again().text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            return lines
        if token != "choose_group":
            self._pending_target_choice = None
        self._note_player_command()
        self._reset_one_shot_command_state()
        # `plans/set-mark/plan.md` Stage 3 -- set on every dispatch (not
        # only a mark command's), so a stale value from an earlier voice
        # command can never leak into this one; `mark.here()`'s closure is
        # the one reader (`ptt_release_wall`'s own field docstring).
        self.ptt_release_wall = ptt_release_wall
        if token == "silence":
            # Checked *before* the general `self.silenced = False` reset
            # below, and dispatched before it -- `_handle_silence` is the
            # one place that needs to see whether silence was already in
            # effect (its own no-op-when-already-silent rule).
            self._handle_silence(now_sim)
            return []
        # Any other recognised command ends silence (`plans/
        # silence-command/plan.md`, "any subsequent command will end
        # silence") -- including a token this method has no dispatch
        # behaviour for (the `else` branch below): the player still
        # issued *something* command-shaped, which is the distinction
        # that matters here, not whether this class happens to act on it.
        self.silenced = False
        # `[[BL-B172]]` D3 lifecycle: a newer scan/target/engage (or a
        # cancel) supersedes a scan-first "target boresight" still
        # waiting for something to appear in the box. A boresight
        # select re-arms it in its own handler, after this. Ahead of
        # the on-ground gate below so even a refused look command
        # supersedes (review fix: the clear used to sit after it).
        if (
            token in _RELATIVE_SCAN_TOKENS
            or token in _BEARING_SCAN_TOKENS
            or token in _CLOCK_SCAN_TOKENS
            or token
            in {
                "scan_bearing_deg",
                "scan_boresight",
                "select_target",
                "engage",
                "cancel_scan",
                "cancel_task",
                "point",
            }
        ):
            self._pending_boresight_target = None
        # `[[BL-B82]]`: a look command on the ground is heard and
        # understood -- it already ended silence, above, like any other
        # command -- but not dispatched; perception is not running
        # (`body.py`'s poll-loop gate), so a `scan`/`watch`/`follow`
        # here would register a task that can never be fulfilled. This is
        # the "unable", not "say again", half of that distinction: the
        # command was heard fine, it just cannot be done right now.
        if self.on_ground and token in _LOOK_COMMAND_TOKENS:
            lines = [render_unable("ON_GROUND").text]
            self._print(lines, now_sim, correlation_id=correlation_id)
            return lines
        # `plans/9k113-scan-procedure/plan-stage2.md`'s "Supersession" --
        # set unconditionally for every member of the table, *before*
        # token-specific dispatch, so a second `look`/`point` command's
        # own "start" write (inside `_start_point` below) lands after this
        # "clear" in the same call and wins (last write to the same
        # attribute). A true no-op when nothing was pending/running --
        # `body.py` only applies this if `point_request_transition` is
        # not `None`, and clearing an already-`None` `bounded_look` costs
        # nothing.
        if token in _POINT_LOOK_SUPERSEDING_TOKENS:
            self.point_request_transition = "clear"
            # `[[BL-B169]]` D5: a look still waiting for the sight is
            # superseded too -- otherwise it would start after "cancel scan".
            self.pending_point_request = None
        bearing_degrees = slots.get("bearing_degrees") if slots is not None else None
        if not isinstance(bearing_degrees, int):
            bearing_degrees = None
        # `[[BL-17]]` D19/U22 -- set `True` only for a flight-category
        # rule's own readback while flying (the `elif token in self.
        # enabled_rule_ids` branch below); every other dispatch keeps the
        # default `bypass_gate=False` this method has always used.
        bypass_gate = False
        # BL-16 Stage 3b (section 3a) -- set `True` only when this
        # dispatch's `lines` were staged into `pending_flight_readback_
        # lines` rather than printed below (the `elif token in self.
        # enabled_rule_ids` branch below) -- U1's "wait for Lua."
        deferred_flight_readback = False
        if token in _RELATIVE_SCAN_TOKENS:
            relative_sector = _RELATIVE_SCAN_TOKENS[token]
            lines = self._handle_scan(
                now_sim,
                relative_sector=relative_sector,
                sector_label=_RELATIVE_SCAN_LABELS[relative_sector],
            )
        elif token in _BEARING_SCAN_TOKENS:
            sector = _BEARING_SCAN_TOKENS[token]
            lines = self._handle_scan(
                now_sim, sector=sector, sector_label=_SECTOR_SCAN_LABELS[sector]
            )
        elif token == "scan_bearing_deg":
            if bearing_degrees is None:
                lines = ["say again -- no bearing heard"]
            else:
                sector = _nearest_sector(bearing_degrees)
                lines = self._handle_scan(
                    now_sim, sector=sector, sector_label=_SECTOR_SCAN_LABELS[sector]
                )
        elif token in _CLOCK_SCAN_TOKENS:
            clock = _CLOCK_SCAN_TOKENS[token]
            lines = self._handle_scan(
                now_sim,
                relative_clock_hour=clock,
                sector_label=f"{_CLOCK_REPORT_LABELS[clock]} o'clock",
            )
        elif token == "scan_boresight":
            lines = self._handle_scan_boresight(now_sim)
        elif token == "watch_nearest":
            lines = self._handle_watch_nearest(now_sim, correlation_id=correlation_id)
        elif token == "watch_nearest_air_defence":
            lines = self._handle_watch_nearest(
                now_sim, air_defence_only=True, correlation_id=correlation_id
            )
        elif token == "follow":
            lines = self._handle_follow(now_sim, slots, correlation_id=correlation_id)
        elif token == "select_target":
            lines = self._handle_select_target(
                now_sim, slots, correlation_id=correlation_id
            )
        elif token == "choose_group":
            lines = self._handle_choose_group(now_sim, slots, correlation_id)
        elif token == "set_identification":
            lines = self._handle_set_identification(now_sim, slots)
        elif token == "drop_target":
            lines = self._handle_drop_target()
        elif token == "step":
            lines = self._handle_step(now_sim, slots, correlation_id=correlation_id)
        elif token == "engage":
            lines = self._handle_engage(now_sim, slots)
        elif token == "disengage":
            lines = self._handle_disengage()
        elif token == "point":
            lines = self._handle_point(now_sim, slots, correlation_id=correlation_id)
        elif token == "where_is_it":
            lines = self._handle_where_is_it(slots)
        elif token == "observ_on":
            lines = self._handle_observ_on()
        elif token == "observ_off":
            lines = self._handle_observ_off()
        elif token == "weapons_armed":
            lines = self._handle_weapons_armed()
        elif token == "weapons_safe":
            lines = self._handle_weapons_safe()
        elif token == "cancel_task":
            lines = self._handle_cancel_task()
        elif token == "cancel_scan":
            # A point scan is a scan too -- "cancel scan" ends both kinds.
            lines = self._handle_cancel_task(kinds=("scan_area", "scan_point"))
        elif token == "cancel_watch":
            lines = self._handle_cancel_task(kinds=("watch_contact",))
        elif token == "stop_talking":
            # No readback, no `_print` call at all -- `stop_talking` is a
            # stated exception to every other token's "dispatch, then
            # readback" shape (see `_handle_stop_talking`'s own docstring).
            self._handle_stop_talking()
            return []
        elif token == "report_all":
            lines = self._handle_report(now_sim, correlation_id=correlation_id)
        elif token in _CLOCK_REPORT_TOKENS:
            lines = self._handle_report(
                now_sim,
                clock=_CLOCK_REPORT_TOKENS[token],
                correlation_id=correlation_id,
            )
        elif token in _BEARING_REPORT_TOKENS:
            lines = self._handle_report(
                now_sim,
                sector=_BEARING_REPORT_TOKENS[token],
                correlation_id=correlation_id,
            )
        elif token == "report_bearing_deg":
            if bearing_degrees is None:
                lines = ["say again -- no bearing heard"]
            else:
                lines = self._handle_report(
                    now_sim,
                    sector=_nearest_sector(bearing_degrees),
                    correlation_id=correlation_id,
                )
        elif token == "report":
            lines = self._handle_slotted_report(
                now_sim, slots, correlation_id=correlation_id
            )
        elif token == "radio_check":
            lines = self._handle_radio_check()
        elif token == "launch":
            lines = self._handle_launch()
        elif token == "greeting":
            lines = self._handle_greeting(slots)
        elif token in self.enabled_rule_ids:
            # `[[BL-17]]` D4 -- checked last, after every static token, so
            # a rule id can never shadow one of this table's own branches
            # (ported rules keep the static token's exact name, D3, so
            # this never fires for them; a brand-new rule-only id only
            # ever reaches here).
            lines = self._handle_rule(token, slots, now_sim)
            # D19/U22 -- a flight-category rule's own readback may cut off
            # an in-flight routine callout (`CalloutScheduler.note_urgent`,
            # `_print`'s `bypass_gate` path): steering by voice is the one
            # class of speech where lateness has a real cost, confirmed as
            # a genuine behaviour change (U22). Scoped to flight-category
            # rules (`"flight_control"`/`"flight_control_heading"`/
            # `"_speed"`/`"_altitude"`/`"_any"`) and (BL-16 mode 1 Decision
            # 22) `"flight_handover"` -- the two handover rules moved off
            # `"always"` to their own category -- while he actually has
            # controls: an `UNABLE("NOT_FLYING")`/held-timeout line is
            # spoken with `has_controls=False`, so this check also keeps
            # those on the ordinary, non-urgent path.
            category = self.rule_categories.get(token, "always")
            if (
                _is_flight_bypass_category(category)
                and self.current_crew_state().has_controls
            ):
                bypass_gate = True
            # BL-16 Stage 3b, section 3a (U1: "wait for Lua") -- this
            # dispatch's `lines` are a flight-channel readback to defer,
            # rather than speak now, exactly when its category is one of
            # `flight_control*` (never `flight_handover`, which already
            # defers via its own `says`/`PendingTake` mechanism, D22) and
            # it actually queued a numbered-channel transition this call
            # (`_flight_control_transition_queued`) -- a local refusal
            # (a gate `hold`/`unable`, or an action's own `RuleUnable`,
            # e.g. "turn left" in the AI overlay, or HVRT/CBTM/align in
            # mode 1) never reaches Lua at all, so its `lines` speak
            # immediately below exactly as before this stage. Empty
            # `lines` (a gate `hold`) has nothing to defer either.
            if (
                lines
                and _is_deferred_flight_readback_category(category)
                and self._flight_control_transition_queued()
            ):
                self.pending_flight_readback_lines = list(lines)
                deferred_flight_readback = True
        elif token in self._ever_enabled_rule_ids:
            # D4 -- a rule id the adapter matched against a rule that has
            # since been dropped (a reload race, or a push rejection) --
            # heard and understood, not a silent nothing: `_ever_enabled_
            # rule_ids`' own docstring. Distinct from the `else` below,
            # which is a token that was never a command at all.
            lines = [render_unable("NO_SUCH_COMMAND").text]
        else:
            logger.warning("no dispatch behaviour for command token %r", token)
            return []
        if not deferred_flight_readback:
            # `[[BL-B157]]` D3 -- scoped to this one call site: nothing
            # else can run between a handler creating a fresh
            # `PendingConfirmation` (the OBSERV-off confirm flow, via
            # `_handle_point`) and this same tail call within one
            # synchronous `handle_command` invocation, so a timestamp match
            # unambiguously means "this dispatch is the one that just
            # asked." Do not generalise this check to any other call site
            # (plan Risks: an unrelated message drained in the same poll
            # could be mis-tagged there).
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
            self._print(
                lines,
                now_sim,
                bypass_gate=bypass_gate,
                correlation_id=correlation_id,
                mentions=self._pending_mentions,
                confirm=confirm,
                target_choice=target_choice,
            )
            if target_choice is not None:
                self._pending_target_choice = replace(
                    target_choice, expires_sim=self._repair_expiry()
                )
        return lines

    def _handle_say_again(
        self, now_sim: float, correlation_id: str | None
    ) -> list[str]:
        """`say_again` (`[[BL-B157]]`, `plans/say-again-repeat/plan.md`) --
        repeats `self.last_message`, the latest message `_print` actually
        handed to speech. First build: the latest *started* message, not
        "heard in full" (`[[BL-B158]]`, deferred).

        **While silenced** (D4, amended 2026-12-12): answers "Unable,
        silence." and this one line *is* spoken, via `_print`'s
        `override_silence=True` -- the project's absolute-silence
        invariant gains exactly this one stated exception (see the module
        docstring and `silenced`'s own field docstring). Silence itself is
        left on (this method never reaches `handle_command`'s own
        `self.silenced = False` reset -- it is called instead of falling
        through to it, per `handle_command`'s early branch).

        **Nothing to repeat yet**: answers plain "Unable." (alignment
        answer 3).

        **Every branch calls `_print` with `record_as_last_message=
        False`** -- "say again" is a *read* of `self.last_message`, never
        a write to it. This is what keeps "Unable, silence."/"Unable."
        from clobbering the real content behind them (silence ending, or a
        later genuine message, still leaves the *original* content
        repeatable) and keeps a chain of several consecutive "say again"s
        idempotent, each repeating the same original message rather than
        the previous repeat's own echo.

        **Confirm re-arm (D3)**: if the repeated message was a confirm
        question (`last.confirm` set, captured once when `_print` first
        spoke it), a fresh `PendingConfirmation` is planted with `now_sim`
        as its `pending_since_sim` -- the pilot gets the full answer
        window again (alignment answer 6), and any `_confirmation_expired_
        sim` late-answer grace from an earlier, now-superseded question is
        cleared with it. Known gap (D3): a brain-reply-driven confirm
        (`_handle_brain_confirm`'s `CONFIRM <token>`, `_handle_brain_ask`'s
        single-survivor pick) is not wired to this snapshot -- repeating
        one replays the text correctly but does not re-arm the window.

        **Urgency/ordering fall out of `_print`/`SpeechWorker` for free**:
        replaying with the recorded `urgent` flag as `bypass_gate` makes
        the repeat of an urgent message itself urgent (alignment answer
        10); a routine repeat is simply appended to the FIFO behind
        whatever is already queued/playing (answer 7) -- no new ordering
        code needed here."""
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
            # `[[BL-B166]]` E9: the ask was repeated, so its window restarts
            # from when this repeat will have been heard. Only while the
            # hold is still live -- a dropped hold is not brought back.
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
        module's `AIR_DEFENSE_OP_CLASSES` (the one copy, `BL-B51`).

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
        items. New glue logic, not a rediscovery of existing selection
        logic -- `belief.tools`/`belief.attention` have no "nearest by
        range" helper today, only `_highest_attention_contact`'s
        attention-tier-then-phase selection, a different question. Requires
        `self.enrichment` (range comes from `facts["relative_now"]
        ["range_m"]`, BL-3) -- returns `None` when it is unset or no
        contact has a resolvable range.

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
        """Marks `contact_id` watched, and -- sortie 2026-10-05 debrief,
        Item 3 (*"follow/watch group <where> should tag all units in that
        group as watched"*) -- every other member of its `belief.groups.
        Group`, if it is part of one with more than one member. Shared by
        `_handle_watch_nearest` and `_handle_follow`: both already resolve
        to exactly one winning `contact_id` before this is called, so the
        group-tagging step is identical regardless of how that id was
        picked.

        **Static, one-time tag, not a standing "watched group" concept**
        (settled by the user, 2026-10-05: *"Tag once, static."*). Members
        at the moment of this call become watched; a unit that joins the
        group afterwards is not watched, one that leaves stays watched --
        no new state, no watch-to-group identity binding, nothing to
        maintain as `belief.groups.GroupStore` reconciles the group across
        later polls. This deliberately does **not** key off the F10/voice
        descriptor word `"group"` (`_descriptor_score`'s own `"group"`
        branch, a classification match on `cardinality.lo > 1`) -- that is
        a different concept (`belief.cardinality`, a single contact's own
        estimated unit count) from `belief.groups.Group` (a set of
        separately-tracked contacts). This keys off whichever contact the
        resolver actually picked, through `self.store.group_for_contact`,
        exactly as `render_report`'s existing group-disclosure roll-up
        already does (above, `self.store.group_for_contact(contact_id)`).

        Returns `(found, marked)`: `found` is whether the resolved
        `contact_id` itself was marked (the caller's existing "no such
        contact" check keys off this, unchanged); `marked` is the count of
        members **actually** marked -- not `len(member_ids)`, the intended
        count. `Group.member_contact_ids` is recomputed from the live
        `Contact` set by `belief.groups.GroupStore.reconcile`, so between a
        reconcile and this command a member id can stop resolving to a live
        contact; `set_attention`/`watch_contact_task` then return `False`
        for it, nothing is watched, and speaking `len(member_ids)` would
        assert a count the code never verified (security review,
        2026-10-05, finding 1 -- the pilot cannot observe it, because the
        un-tagged member simply never reports). Counting successes means a
        group that lost members since the last reconcile falls back to the
        single-contact readback rather than overstating, which is the rule
        `render_group_disclosure` already applies to the same group
        (`belief.speech`: `None` unless at least two members resolve)."""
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
        `self.tasks` is configured** (`plans/watch-as-standing-mode/
        plan.md`, closing the root cause the 2026-09-21 sortie flagged:
        this used to call `set_attention` directly with nothing behind it
        for "Cancel Task" to find). Without a task store this falls back to
        the old direct `set_attention` call -- the same graceful-
        degradation shape `_handle_scan` already follows for a missing
        `enrichment`, so watch still works standalone, it just is not
        cancellable.

        **Tags every member of the winning contact's `belief.groups.Group`
        watched, once, if it has more than one** (`_mark_watched_with_
        group`, sortie 2026-10-05 debrief, Item 3) -- the readback then
        names the group case distinctly (`render_watch_group_readback`)
        rather than the single-contact one.

        **The readback is deferred, not the selection** (Stage 6, `plans/
        voice-latency-instrumentation/plan.md`): `contact_id` is resolved
        and marked watched immediately and unconditionally, exactly as
        before; only the *speaking* of the readback waits for the channel
        if it is modeled busy, and is then re-rendered against belief at
        that later tick -- see `CrewConsole._speak_or_defer`."""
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

        # `[[BL-B102]]` -- "watch nearest" names a subject just as plainly
        # as "follow" does (Decision 2: "every line... sets the
        # referent"), even though it is not named in the plan's own audit
        # table; see implementation.md.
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
        is presence-level/unclassified (Decision 2b-iii: "he is pointing
        at a thing he *believes* is armour -- matching it is right"),
        `W_FOLLOW_DESC_WRONG` when it is a *different*, known class.

        **The verdict itself now lives in the module-level `descriptor_
        verdict`**, shared with the slotted query's filter (`plans/
        crew-query-path/plan.md` Decision B) -- this method is the
        verdict-to-weight mapping and nothing else. Do not reintroduce the
        lattice walk here; see that function's docstring for why one
        predicate rather than two."""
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
        """`[[BL-B102]]` -- the one call site every referent-bearing
        handler (`follow`/`select_target`/`engage`/`mark_target`/`where_
        is_it`, and the `watch` family via `follow`'s own handler) uses to
        resolve a pronoun ("it"/"that") to a contact id. Wraps `belief.
        referent.resolve_referent`, supplying the two things that function
        deliberately does not own itself (see its own docstring): the
        currently active attack target (for the target-priority clause),
        and a qualifier-filtering callable built from `_report_scope`'s
        own `restrict_to_ids` mode -- `None`/absent `self.enrichment`
        degrades to "no candidates survive the qualifier" rather than
        raising, mirroring every other `_report_scope`-dependent handler's
        own `self.enrichment is None` guard.

        **`descriptor == "group"` is handled separately, before any of
        that** (Design, Decision 3's "'that group' always takes the
        whole group"). `_report_scope`'s own `descriptor_verdict`
        reads `"group"` as a *single contact's* multi-unit cardinality
        estimate (`cardinality.lo > 1`) -- a different concept from
        `belief.groups.Group` membership, the same distinction `_mark_
        watched_with_group`'s own docstring draws -- so routing it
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
        """`[[BL-B102]]`'s `descriptor == "group"` branch of `_resolve_
        referent_target` -- the most recently mentioned `Mention(kind=
        "group")` still inside the window, reduced to one contact id by
        `resolve_referent`'s own group-reduction step (via a throwaway
        `ReferentMemory` holding just that one mention, so the reduction
        logic is not duplicated here). **Any other qualifier (clock/
        sector/relative/band) accompanying "group" is not applied** --
        not reachable from any of the plan's own worked examples
        (`plans/that-it-referent/plan.md`), and noted as a scope limit
        in `implementation.md` rather than built speculatively."""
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
        """`plans/watch-reporting/plan.md` Decision 2b-iii's scoring
        resolver -- **a stopgap for the brain layer, not a model of
        anything** (the user's own framing, 2026-09-24: "this really
        needs the brain so I can freetext tell which contact to
        follow"). Delete this, do not extend it, once free-text
        targeting exists; its weights are guesses standing in for
        comprehension.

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
            # Decision 2b-iii: ties prefer the nearer contact, never ask.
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
        statically, if it has more than one -- sortie 2026-10-05 debrief,
        Item 3), with the identical readback shape
        (`render_watch_nearest_readback`/`render_watch_group_readback`) --
        the player named no id either way, so the two commands describe
        their winner identically.

        **The readback is deferred, not the resolution** (Stage 6, `plans/
        voice-latency-instrumentation/plan.md`) -- see `_handle_watch_
        nearest`'s identical note.

        **`[[BL-B102]]`'s `referent` slot** ("follow it"/"follow that
        [group]", or the `watch` family's own `_parse_watch_slots`
        reusing this same handler via the same token) resolves through
        `_resolve_referent_target` instead of `_resolve_follow_target`.
        `range_km` plays no part in a referent query -- `_report_scope`
        (what `_resolve_referent_target` filters through) has no exact-
        range slot, only `band`'s three tiers, so a referent qualified by
        range alone is not resolvable here; not a case either the plan's
        worked examples or `audio-adapter`'s `_parse_follow_slots` ever
        combine with a pronoun."""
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
        """`[[BL-B172]]` D4/D5 -- "engage boresight"'s unit: the
        BL-B168 top unit among contacts already known inside the HUD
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
        """`engage <what> <where>`'s unit (`plans/attack-run/plan.md`
        Decision 15): the `[[BL-B168]]` ranking, taking the top unit
        outright -- engage never asks (only *set/select target* does)."""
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
    ) -> tuple[Selected | Choice | None, list[str]]:
        """`[[BL-B168]]` -- the units that fit what and where, ranked group
        first by IFF, believed danger and nearness (`belief.target_choice`).
        Replaces BL-14 Decision 14's "watched first, then closest unit"
        (U1, user: *"yes, drop"*).

        Where: the ownship frame (`_report_scope`'s clock/sector/relative/
        band), or the mark frame -- the compass sector seen *from* mark N,
        within `TARGET_MARK_RADIUS_M` of it (Q4). A spoken range keeps units
        within `TARGET_RANGE_TOLERANCE_FRAC` of it (U2) and measures
        nearness from it; otherwise nearness is from the mark or ownship.

        **Does not reuse `_resolve_follow_target`** -- that resolver's own
        docstring forbids it ("a stopgap... delete the resolver and these
        constants with it"). Candidates come from `_report_scope`, as
        `_handle_report`'s do.

        BL-14 Decision 14 held that refusing as ambiguous would be wrong
        here, `step` being the correction. **Superseded for set/select
        target by `[[BL-B168]]` Q6** (user, 2026-12-17: *"ask: "which one?
        group 1, trucks, near. group 2, ZSU, mid distance.""*): a nearest-
        versus-most-dangerous conflict is asked (`Choice`); `engage` still
        never asks."""
        if self.enrichment is None:
            return None, ["no world-model connection configured"]
        mark_xz: tuple[float, float] | None = None
        if mark is not None:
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
            # `[[BL-B172]]` D1/D5: the HUD box filters, BL-B168 ranking
            # (below, unchanged) decides among what is inside it.
            facts_list = [f for f in facts_list if self._fact_in_boresight(f)]
        if not facts_list:
            return None, [render_no_contact().text]

        def _near(facts: Mapping[str, object]) -> float:
            if range_km is not None:
                return abs(_fact_range_m(facts) - range_km * 1000.0)
            if mark_xz is not None:
                x, z = _fact_xz(facts)
                return math.hypot(x - mark_xz[0], z - mark_xz[1])
            return _fact_range_m(facts)

        def _group_key(contact_id: str) -> str:
            group = self.store.group_for_contact(contact_id)
            return f"group:{group.id}" if group is not None else f"contact:{contact_id}"

        def _danger(contact_id: str) -> float:
            contact = self.store.contact(contact_id)
            if contact is None:
                return 0.0
            envelope = _envelope_for(contact.classification)
            return envelope.range_max_m if envelope is not None else 0.0

        outcome = choose(candidates_from(facts_list, _group_key, _danger, _near))
        if outcome is None:
            return None, [render_no_contact().text]
        return outcome, []

    def _fact_in_boresight(self, facts: Mapping[str, object]) -> bool:
        """`[[BL-B172]]` -- does this believed contact sit inside the
        HUD box from ownship right now (Stage 2's pure predicate over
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
        """`[[BL-B168]]`'s `range_km`, `mark` and `mark_sector`, validated."""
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
        """`set identification <what> <where> is friendly|enemy|neutral`
        (BL-B12 Stage 8, `plans/bl-b12-iff/plan.md`; user, round 1, Q4).
        The target resolves as `follow`'s does (`_resolve_referent_target`
        for "that"/"it", else `_resolve_follow_target` -- called, not
        extended); the side is set on every member of its group
        (`ContactStore.pilot_iff`) and sticks until the pilot changes it
        (Q3). Readback *"Copy, <what> <clock> <IFF>"* (U7)."""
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
        """`select|set target <what> <where>` (`plans/attack-run/plan.md`
        Decision 14) -- resolves via `_resolve_attack_target`, then sets
        the winner's own attention to `"priority"` and registers the
        standing `attack_target` task (`tools.attack_target_task`,
        Decision 2). Every *other* member of the winner's `belief.groups.
        Group`, if it has more than one, gets the ordinary one-time
        `"watch"` tag (Decision 5's own split: only the selected target
        itself reaches `"priority"` -- its group-mates get the same static
        tag a plain `watch` already gives a group, never overridden back to
        `"watch"` on the target itself, which is why this does not simply
        call `_mark_watched_with_group`).

        **The readback is deferred, not the selection** (Stage 6, `plans/
        voice-latency-instrumentation/plan.md` -- the F8 2026-10-20 sortie
        finding this stage exists to fix): resolving the target and
        registering the task above are unconditional, exactly as before;
        only the *speaking* of the readback waits for a modeled-busy
        channel and is then re-rendered against belief at that later tick.

        **`[[BL-B102]]`'s `referent` slot** ("target it"/"target that
        [11 o'clock armor]") resolves through `_resolve_referent_target`
        instead of `_resolve_attack_target` -- the same five-slot
        qualifier set either way."""
        descriptor, clock, sector, relative, band = self._parse_target_slots(slots)
        referent = bool(slots.get("referent")) if slots is not None else False
        # `[[BL-B172]]` -- the HUD box as the where (matcher exact word).
        boresight = bool(slots.get("boresight")) if slots is not None else False
        range_km, mark, mark_sector = self._parse_target_extras(slots)
        unheard = slots.get("unheard") if slots is not None else None
        # `[[BL-B168]]` Q3 (user: *"ask"*) -- a mis-heard part is asked for,
        # never selected around; the pilot repeats the whole command.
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
            # Nothing known in the box yet (D3): scan first, then let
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

    def _select_contact(
        self,
        now_sim: float,
        contact_id: str,
        descriptor: str | None,
        correlation_id: str | None,
    ) -> list[str]:
        """Select `contact_id` as the attack-run target: the standing
        `attack_target` task, its group-mates watched, the deferred readback
        (BL-14 Decision 14 and Stage 6, unchanged by `[[BL-B168]]`)."""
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
        """`[[BL-B168]]` Amendment 1 -- *"Which one? Group 1, ZSU-23-4, mid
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
        then "Say again?" and an unexpired question stays open (Amendment 1,
        item 3)."""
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
        """`drop target` (`plans/attack-run/plan.md` Decision 2) -- ends
        the run and deselects, scoped to the one `attack_target` task kind
        rather than `_handle_cancel_task`'s all-modes form. The existing
        cancel/stop path (`cancel_task`'s bare `kinds=None` form) also
        deselects, for free -- it cancels every active task of every kind,
        `attack_target` included."""
        return self._handle_cancel_task(kinds=("attack_target",))

    def mark_target_contact_id(self) -> str | None:
        """`plans/set-mark/plan.md` Stage 5 -- `rules.actions`'s `mark.
        target()` wrapper's one read of "the currently selected target"
        (U26: keep exactly today's rule, no new pronoun/referent
        handling -- `[[BL-B102]]`'s own referent slot covers "mark it"/
        "mark that" separately, upstream of this method, by resolving to
        the ordinary `mark_target` token before dispatch ever reaches
        here). `None` when no attack-run target is currently selected."""
        target_task = self._active_attack_target_task()
        if target_task is None:
            return None
        return target_task.contact_id

    def mark_referent_target_id(
        self, now_sim: float, descriptor: str | None, clock: int | None
    ) -> str | None:
        """`plans/set-mark/plan.md` Stage 5 -- `rules.actions`'s `mark.
        target_referent()` wrapper's one read of "it"/"that"
        (`[[BL-B102]]`). Wraps `_resolve_referent_target` and discards
        its own `no_match_lines` -- the action layer's `NO_REFERENT`
        closed reason (D9) already covers every one of those cases with
        the same wording, so there is nothing for this method to add."""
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
        """`[[BL-20]]` D6/D8's own dispatch for "fly to mark N" --
        and, with `kind="waypoint"`, "fly to waypoint N" (`[[BL-B143]]`,
        same steering; `kind` only names the target in the arrival line) --
        `mark.fly_to`'s own body. `world_center`/`ownship` are already
        resolved by the caller (`body._mark_ops_fn`'s `fly_to` closure),
        per the import-direction wall (`mission_memory`/mark position
        resolution stays on the `body.py` side). Has-controls is already
        checked by the rule's own `"flight_control"` category gate
        before this is ever called (D16's "the gate owns the whole-
        category precondition" posture -- the same reason
        `increment_ai_heading` carries no `current is None` check of its
        own any more).

        The first heading is issued synchronously, here, not left for
        the next poll's driver -- the Co-moving Fields table's own
        "`mark_flight_goal` ... Must hold true after: non-None;
        ...transition ... carries the first heading" row. The rare
        degenerate case (the mark is already within `MARK_FLIGHT_CPA_
        THRESHOLD_M`) answers `already_there=True` instead of starting a
        goal at all -- nothing to fly to."""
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
        """D8's own internal, non-speaking heading setter -- mode-
        dispatched the same way `set_heading`/`axes_set_heading` are,
        but writing the one-shot transition field directly rather than
        going through either public, rule-facing method, so this
        driver's own write can never trip its own Co-moving-Fields clear
        (every rule-facing method clears `mark_flight_goal` *first*,
        before setting its own transition -- see each one's own
        docstring update)."""
        if self.flight_mode() == "axes":
            self.flight_control_goal_transition = FlightControlGoalRequest(
                heading_deg=deg
            )
        else:
            self.ai_pilot_goal_transition = AiPilotGoalRequest(
                param="heading", heading_deg=deg
            )

    def drain_mark_flight(self, now_sim: float) -> list[str]:
        """`body.py`'s per-poll driver for D8's own standing goal --
        called once per poll, alongside the other `drain_*` hooks. A
        true no-op whenever `mark_flight_goal` is `None`. Re-issues a
        heading only past the deadband (`decide_mark_flight`'s own
        job); speaks "Over mark N." exactly once, the poll the
        overflight is declared, then clears the goal (E9: holds
        whatever heading was last commanded, under ordinary control --
        enforced simply by this function never being called again for
        that goal)."""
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
        """The candidate set `step` orders over (`plans/attack-run/
        plan.md` Decision 6) -- `target_id`'s own `belief.groups.Group`
        (`store.group_for_contact`), filtered by `descriptor` via the
        shared `descriptor_verdict`, dropping only `"wrong"` (an
        unclassified contact stays a candidate, the identical reasoning
        `_descriptor_score` already applies for `follow`). `[target_id]`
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
        """`step [<count>] left/right/near/far` (`plans/attack-run/
        plan.md` Decision 6) -- re-orders the current attack-run target's
        own group, **angularly around the bearing from ownship's present
        position to the current target, recomputed at every press** (for
        `left`/`right`), or by current range (for `near`/`far`); never a
        list fixed at selection time. The user's own words, direction
        document §3: *"it changes as/if we circle the contacts. Or the
        contacts move."* `step right` takes the smallest strictly-positive
        angular delta, `step left` the smallest-magnitude negative one,
        `step N <dir>` the Nth; `near`/`far` use the identical signed
        machinery keyed on `range_m` (a positive delta is farther, a
        negative one nearer -- no angular wraparound applies to range, so
        the sign convention is simpler but the ordering rule is the same).

        Reads the **world-anchored belief** bearing/range
        (`facts["relative_now"]`), not the tier-1 relative-direction
        channel -- Decision 6 explicitly routes `step` through the belief
        store, and that channel is Decision 16's single-consumer fence
        (`attack_run.py`/`percept.py` only) in the first place."""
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
            # End of the ordering: stop, and say so (Decision 6) --
            # wrapping would silently re-target a unit the pilot has just
            # stepped past, in the seconds before release.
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

        # Deferred, not the re-ordering above (Stage 6, `plans/
        # voice-latency-instrumentation/plan.md`) -- `next_id` is already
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
        `<what> <where> [weapon]` (`plans/attack-run/plan.md` Decision 15,
        the spec's "engage/attack <what> <where>" grammar). When the slots
        carry a what/where descriptor, first selects a target exactly as
        `select target` does (Decision 14's tie-break, via `_resolve_
        attack_target`) and registers (or moves) the standing task, then
        starts the run on whichever contact ends up selected -- a bare
        `engage`/`engage target` with no slots instead starts the run on
        whatever is already selected. **The weapon slot is now read**
        (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage 1, superseding
        Decision 15's "nothing reads it yet" -- `plans/attack-run/plan.md`
        Decision 15 is marked `REVISED` there): `"missiles"` gates on the
        guidance unit's readiness and, once engaged, starts (or continues)
        an ATGM run via `attack_run_weapon`/`drain_atgm_engage`; any other
        value (including `None`, a bare `engage`) is still read into
        `attack_run_weapon` but never gates anything -- `_parse_target_
        slots` still has no weapon field of its own, so this reads
        `slots.get("weapon")` directly rather than through it.

        **`[[BL-B102]]`'s `referent` slot** ("engage it"/"engage that") is
        itself a positive signal the player means a specific contact, not
        nothing -- decided here, local and reversible (Design): it takes
        the same branch a what/where descriptor does (select-then-engage
        via `_resolve_referent_target`), rather than being read as the
        bare "resume the already-selected run" form below."""
        weapon_raw = slots.get("weapon") if slots is not None else None
        weapon = weapon_raw if isinstance(weapon_raw, str) else None
        # `[[BL-B67]]` Stage 1 (`plans/bl-b67-atgm-run/plan.md`, Decision
        # 3: *"ok"*) -- gated synchronously here, before anything else
        # this handler does (target resolution included), the same
        # posture `_handle_observ_on`'s own readiness gate already has:
        # a request that arrives before the guidance unit is ready is
        # refused outright, with **neither** `attack_run_state` nor
        # `atgm_run_state` ever created (`body.py`'s engage-apply block
        # never runs, since `attack_run_transition` is never set) --
        # never accepted and silently never engaging. Only `"missiles"`
        # is gated: guns/rockets need no guidance unit at all -- the
        # ASP-17V is the pilot's own sight, ungated here (`project_
        # asp17v_not_petrovichs`).
        if weapon == "missiles" and self.current_crew_state().seat != "copilot":
            # `[[BL-B123]]` Stage 4, U3 -- the 9K113 is unreachable outside
            # the copilot seat, checked ahead of the readiness gate below
            # for the same reason `_handle_point`'s own seat check runs
            # first: the readiness refusal would not be the real reason.
            return [render_unable("PILOT_SEAT").text]
        if weapon == "missiles" and not self.sight_ready:
            return [render_unable("GUIDANCE_NOT_READY").text]
        descriptor, clock, sector, relative, band = self._parse_target_slots(slots)
        referent = bool(slots.get("referent")) if slots is not None else False
        # `[[BL-B172]]` D4 -- the HUD box as the where; resolved below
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
        # `[[BL-B67]]` Stage 1 -- the weapon slot, now actually consumed
        # (Decision 15's old "accepted and discarded" no longer applies
        # to `"missiles"`; guns/rockets still carry it through unread by
        # anything but the readiness gate above). `body.py`'s engage-
        # apply block reads this via `drain_atgm_engage`, the same poll
        # it applies `attack_run_transition`.
        self.attack_run_weapon = weapon
        # `BL-B66` Stage 4 (plan §4/Co-moving Fields): "ARMED ... any
        # attack run start" (procedures direction §4). Converges on the
        # same field `_handle_weapons_armed` sets -- engaging while
        # already armed is a harmless re-write, never a conflicting state.
        self.weapon_safety_transition = "armed"
        # `[[BL-B102]]` -- `handle_command`'s own tail `_print` call
        # records this; `_handle_engage` never defers (unlike `follow`/
        # `select_target`), so there is no `_speak_or_defer` call to pass
        # `mentions` to.
        self._pending_mentions = [Mention(kind="contact", id=contact_id, t_sim=now_sim)]
        return [render_engage_readback(result["facts"]).text]

    def _handle_disengage(self) -> list[str]:
        """`disengage`/`stop attack`/`abort` (`plans/attack-run/plan.md`
        Decision 2) -- ends the run's *phase* only (the `attack_run_
        transition` signal the poll loop applies onto `logger.
        ConsolePerceptionRunner.attack_run_state`, clearing it); the
        standing `attack_target` task, and therefore the selection, is left
        alone -- *"stop the run, keep the watch"* (the 2026-09-24 note),
        and `drop target`/the existing cancel path are the separate
        commands that end the selection too. Speaks unconditionally, even
        if no run was active -- harmless, and simpler than a check this
        class has no cheap way to make (the run's own phase lives on the
        caller, not here)."""
        self.attack_run_transition = "disengage"
        return [render_attack_run_off().text]

    def drain_atgm_engage(self, now_sim: float, *, observ_is_on: bool) -> str | None:
        """One-shot signal consumed by `body.py`'s engage-apply block, the
        same poll it applies `attack_run_transition == "engage"`
        (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage 1) -- the
        contact id to start (or continue) an ATGM run on, or `None` when
        this engage carried no `"missiles"` weapon slot, in which case
        the caller ends any standing ATGM run instead (Co-moving Fields:
        "engage without missiles while ATGM active").

        `attack_run_weapon` is `_handle_engage`'s own one-shot slot;
        consumed here (reset to `None`), the same one-shot-signal
        convention `attack_run_transition` itself already uses -- so a
        stale weapon value from an earlier dispatch this poll loop has
        not yet applied cannot leak into a later one. Re-reads `self.
        _active_attack_target_task()` rather than being handed the
        contact id directly: `_handle_engage` has already registered (or
        moved) that task by the time this runs, the same "already
        selected" read `drain_attack_run` itself performs.

        **Speaks "Observ on, wait." and sets `observ_transition = "on"`**
        -- the same effector trigger `_handle_observ_on`'s own command
        path fires, but driven by `engage ... missiles` rather than a
        separate pilot command (plan Goal: "He brings OBSERV up").
        `observ_is_on` is the caller's current `OpticState.home_phase is
        SIGHTING` reading -- a true no-op (no speech, no transition) when
        OBSERV is already on, since turning on an already-on switch has
        nothing to announce. The readiness gate itself already ran,
        synchronously, inside `_handle_engage` (Decision 3) -- by the
        time this method runs, the guidance unit is known ready."""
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
        """ "Where is it?" (`plans/attack-run-los/plan.md` F3) -- the
        pilot's own words: *"Add command 'where is it?' that gives me an
        update during an attack run based on A) seeing the target B)
        current belief ... use the standard attack run guidance phrase,
        just trigger it on that command."* `AttackRunState`/the current
        `OwnshipState`/the resolving optic all live on `logger.
        ConsolePerceptionRunner`, not here (the same division `attack_
        run_transition`'s own docstring states), so this handler cannot
        compute or speak the answer synchronously -- it only sets the
        one-shot signal `drain_where_is_it` (`body.py`'s poll loop)
        consumes, the same shape `_handle_engage`/`_handle_disengage`
        already use for a runner-level effect, except here the signal
        gates the *entire* readback, not a side effect alongside an
        immediate one. Always `[]` -- one of `NO_RETURN_VALUE_COMMAND_
        TOKENS`' two documented exceptions.

        **`[[BL-B102]]`'s Co-moving Fields**: `slots` is carried alongside
        the flag, not just the flag alone -- `command_matcher._parse_
        where_is_it_slots`' explicit-"target"-anchor check keeps a literal
        "where is target" hard-bound to the attack target (that parser
        returns `None` for it, falling through to the phrase table, so
        `slots` is `None` here too); every other recorded phrasing
        ("where is it"/"where is it now") carries the pronoun "it" and so
        resolves as a referent, `{"referent": True, ...}`, for `drain_
        where_is_it` to resolve."""
        self.where_is_it_requested = True
        self.where_is_it_slots = slots
        return []

    def _handle_observ_on(self) -> list[str]:
        """ "Observ on" -- `BL-B64` Stage 2, direction §6: *"OBSERV ON only
        on pilot command."* Leaves `observ_transition` for the poll loop
        (`body.py`, which owns `OpticState.home_phase`) rather than
        mutating state this class cannot reach -- see that field's own
        docstring. Entering OBSERV does not itself point the sight or
        change what Petrovich is looking through this instant: the phase
        cycle (`belief.optic_policy.decide`) only moves into `SIGHTING` at
        its own next phase boundary, the structural rule that makes
        abandoning a scan mid-sweep to glass up (or sight up) an
        inexpressible state. **Unless the guidance unit is not ready**
        (`BL-B66` Stage 3, `plans/9k113-effectors/plan.md` §3): gated
        synchronously here, before `observ_transition` is ever set, so a
        request that arrives before power-up completes is refused outright
        rather than accepted and silently never engaging -- see the
        plan's §3 for why this is the moment to gate it, not a new branch
        inside `decide()`.

        **Returns `[]` on acceptance** (`[[BL-B119]]`) -- "Observ on." is
        now the `observ-on` sequence file's own `petrovich-says` cell,
        spoken by `belief.effector_engine.advance` when its row
        completes, drained by `body.py`'s `CrewConsole.
        drain_effector_speech` call, not this handler. The readiness
        refusal above is unchanged: it never reaches the sequence at
        all.

        **Seat-gated** (`[[BL-B123]]` Stage 4, U1: "OBSERV is a copilot
        seat switch -- copilot only"): checked before the readiness gate
        above, same bare "Unable." every other 9K113-family command
        answers from the pilot seat."""
        if self.current_crew_state().seat != "copilot":
            return [render_unable("PILOT_SEAT").text]
        if not self.sight_ready:
            return [render_unable("GUIDANCE_NOT_READY").text]
        self.observ_transition = "on"
        return []

    def _handle_observ_off(self) -> list[str]:
        """ "Observ off" -- the pilot's own command to end OBSERV (direction
        §6), and also what a violent manoeuvre does automatically
        (`belief.optic_policy._force_observ_off`, direction §8) -- this
        handler is the pilot-commanded path only; the manoeuvre path never
        calls it. **No readiness gate** (plan §3: "OBSERV OFF needs no
        gating and no sequence"). **Returns `[]`** (`[[BL-B119]]`, same
        shape as `_handle_observ_on`) -- "Observ off." is the `observ-off`
        sequence file's own `petrovich-says` cell now.

        **Seat-gated too** (`[[BL-B123]]` Stage 4, U1, settled): when
        Petrovich is pilot the player sits in the copilot seat, so OBSERV
        is under the player's own hand -- the stuck-on worry the plan's
        own U1 question raised dissolves rather than needing a carve-out."""
        if self.current_crew_state().seat != "copilot":
            return [render_unable("PILOT_SEAT").text]
        self.observ_transition = "off"
        # `[[BL-B169]]` D5: the pilot's own "observ off" drops a look still
        # waiting for the sight, silently.
        self.pending_point_request = None
        return []

    def _handle_weapons_armed(self) -> list[str]:
        """ "weapons armed" -- `BL-B66` Stage 4 (`plans/9k113-effectors/
        plan.md` §4/Co-moving Fields). Leaves `weapon_safety_transition`
        for the poll loop (`body.py`, which owns the real cockpit
        write), the same one-shot-signal shape `observ_transition` already
        has. Converges on the same field `_handle_engage` already sets --
        an attack run started while already armed is a harmless re-write,
        never a conflicting state (and, per `[[BL-B119]]`, also therefore
        why "weapons armed" is spoken on that path too: the engine does
        not care which caller fired the trigger). **Returns `[]`**
        (`[[BL-B119]]`) -- "Weapons armed." is now the `weapons-arm`
        sequence file's own `petrovich-says` cell, not a fixed string
        returned here. **Deliberately the fixed phrase "weapons armed",
        never "weapons on"** (user direction 2026-10-21: "weapons
        armed/safe") -- that is why the shipped `weapons-arm.md` cell
        reads that way, even though this handler no longer carries the
        literal text itself."""
        self.weapon_safety_transition = "armed"
        return []

    def _handle_weapons_safe(self) -> list[str]:
        """ "weapons safe" -- the pilot's own command to safe the weapons
        safety bar (procedures direction §4: "set SAFE on -- pilot
        command"). Nothing arms or safes itself on a timer or on egress --
        this handler is the only path that sets `weapon_safety_transition
        = "safe"`. **Returns `[]`** (`[[BL-B119]]`, same shape as
        `_handle_weapons_armed`) -- "Weapons safe." is the `weapons-safe`
        sequence file's own `petrovich-says` cell now."""
        self.weapon_safety_transition = "safe"
        return []

    @staticmethod
    def _digit_readback(value: int) -> str:
        """Spells a non-negative integer digit by digit, space-separated
        ("3 1 5" for 315) -- Decision 10's own readback convention
        (`plans/flight-control/plan.md`, "Series -- unparked mode"),
        reused verbatim for Stage P2's heading readback: the text is fed
        to TTS, and a generic voice pronounces "315" as "three hundred
        fifteen," not the aviation digit-by-digit convention this
        project wants."""
        return " ".join(str(int(value)))

    def level_flight(self) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.level_flight` action, extracted
        from the pre-rules `_handle_level_flight` (deleted) -- freezes
        heading, altitude *and* speed at their current *held* values in
        one command (plan vocabulary table: "stabilise, not a numeric
        target the pilot names"). `ai_pilot_level_flight_transition` (not
        `ai_pilot_goal_transition`) carries this, since freezing three
        parameters at once needs `body.py`'s own live read of all three
        held values, not a single request this class could build itself.

        **The old "unable, not ready only if *none* of the three is
        known yet" branch is removed** (D16/D18): the `"flight_control_
        any"` category gate now owns that precondition (`rules.gates.
        _flight_control_any`'s own "partial knowledge still passes" rule,
        promoted from here) -- by the time dispatch reaches this far, at
        least one of the three is already known. Asserted, not
        re-checked, for the same reason `increment_ai_heading` asserts
        `held_heading is not None`.

        **Stage P3+P4's own second form, "level off" (F-P8, plan's
        "Follow-up on the goal check's open assumptions"):** `config/
        rules/flight.lua`'s `level_flight` rule now takes either wording
        and calls this same method -- there is no second action, this
        is the one "spoken abort" `decide_ai_pilot_wheel`'s own step 2/3
        comment refers to. `body.py`'s own call site is what actually
        performs the abort (entering `"recovering"` and seeding the
        recovery queue when `align_phase == "launch_aligned"`, or simply
        letting `align_phase` fall back to `"none"` when it was
        `"aligning"`, per Q1's "nothing to recover from" reasoning
        extended to this case); this method only decides which readback
        the rule should speak (Q0/Co-moving table: *"leveling off"*
        spoken only in the recovering case, "level flight" otherwise)."""
        state = self.parked_flight_state
        assert (
            state.held_heading is not None
            or state.held_altitude is not None
            or state.held_speed is not None
        )
        leveling_off = state.align_phase == "launch_aligned"
        # `[[BL-20]]` D8 Co-moving Fields -- a voice heading/turn/level-off
        # command always ends a standing "fly to mark N" first.
        self.mark_flight_goal = None
        self.ai_pilot_level_flight_transition = True
        return {"ok": True, "reason": None, "leveling_off": leveling_off}

    def set_heading(self, deg: int) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.set_heading` action, extracted
        from the pre-rules `_handle_turn_heading` (deleted) -- "heading
        &lt;deg&gt;", the absolute form. The ported rule's own `heading`
        slot type (`rule_patterns.SLOT_TYPES`) already restricts the
        spoken value to `0..359` (three digits, exactly), so the `deg %
        360` normalisation and the old "say again -- no heading heard"
        branch for a non-`int`/out-of-range slot are both dead by
        construction here -- the same "gate/grammar already guarantees
        it" reasoning `increment_ai_heading` uses for its own dead
        branch, just enforced by the pattern grammar instead of a gate.
        **The legacy compass-point form ("heading north") is dropped**
        in this port -- the shipped `heading` slot type is three digits
        only (D7's "always a world compass three digit number"), with no
        compass-word alternative; flagged in `implementation.md` as a
        user-visible narrowing, not a silent one.
        Returns an action result, never a readback -- the rule writes
        its own (D4/U4)."""
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=float(deg)
        )
        return {"ok": True, "heading_deg": deg}

    def increment_ai_heading(self, delta_deg: int) -> dict[str, object]:
        """`[[BL-17]]` Stage 2's `flight.increment_heading` action --
        "turn left/right NN", extracted from the pre-rules `_handle_turn_
        heading_relative` (deleted; `config/rules/flight.lua`'s
        `turn_heading_relative` rule is now the only caller, via `rules.
        actions.FLIGHT_ACTIONS`) so the rule and this method share the
        exact math: relative to the AI's own *held* heading at command
        time, computed once here rather than re-derived as the aircraft
        turns (the pre-rules handler's own "relative, not re-derived"
        note, unchanged).

        Returns an action result (`{"ok", "reason"}`, `rules.actions.
        ActionContext`'s own shape), never a readback -- the rule writes
        its own readback (D4/U4); this method only ever sets the one-shot
        `ai_pilot_goal_transition` `body.py`'s poll loop applies.

        **The old `current is None -> NOT_READY` branch is removed**
        (D16/D18): `turn_heading_relative`'s `"flight_control"` category
        gate now owns that precondition for the whole category, and by
        the time the gate has let dispatch reach this far, `settling`
        (`has_controls and held_heading is None`) was already false --
        i.e. `held_heading is not None`. Leaving the branch in place
        would read as a second source of truth for the same
        precondition the gate now owns."""
        current = self.parked_flight_state.held_heading
        assert current is not None
        target = (current + delta_deg) % 360.0
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=target
        )
        return {"ok": True, "reason": None}

    def set_speed(self, value: int) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.set_speed` action, extracted
        from the pre-rules `_handle_set_speed` (deleted) -- "speed
        &lt;value&gt;", the numeric branch (the literal "max" is a
        separate rule/action, `set_speed_max`, since the ported
        `speed_target` slot resolves that choice in Lua before either
        action is ever called -- D7's own union-slot convention). Readback
        info names "the value actually set" (`r["snapped"]`), computed
        the same way `set_parked_speed` will when `body.py` applies the
        transition -- `nearest_speed_step` is a pure function, so calling
        it here for the readback and again there for the write never
        disagrees. The old non-`int` slot guard is dead by construction
        (the `speed_target` grammar's numeric branch is always an int)."""
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="speed", speed_kmh=float(value)
        )
        snapped = nearest_speed_step(float(value))
        if snapped >= AI_PILOT_SPEED_MAX_SENTINEL_KMH:
            return {"ok": True, "is_max": True, "speed_kmh": 0}
        return {"ok": True, "is_max": False, "speed_kmh": int(snapped)}

    def set_speed_max(self) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.set_speed_max` action -- "speed
        max" (the `speed_target` union's literal branch). Extracted from
        the same pre-rules `_handle_set_speed`."""
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="speed", speed_kmh="max"
        )
        return {"ok": True, "reason": None}

    def step_speed(self, sign: int) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.step_speed` action, extracted
        from the pre-rules `_handle_speed_step` (deleted) -- "slow down"/
        "speed up", one step from the AI's own *held* speed (the module-
        level `step_speed` helper), never from an in-flight goal target.
        `sign` (`+1`/`-1`) is resolved from the rule's own `<direction:
        down|up>` word-set slot in Lua before this is ever called, the
        same "Lua resolves a word-set into a number" idiom `increment_
        heading`'s own `s.direction == "left" and -s.degrees or s.degrees`
        already uses.

        **`stepped is None -> NOT_READY` is a real branch, not an
        assert.** The `"flight_control_speed"` gate reads `flight_
        authority_state.ias_kmh` (BL-16 Stage 2), this action reads the
        overlay's own `parked_flight_state.held_speed` -- two mirrors, so
        the gate passing does not guarantee this one is known. The
        2026-11-28 sortie hit exactly that (overlay text "MAX" parsed as
        `None`, gate passed, the assert fired and the engine spoke
        "Action file error." -- blaming the rules file for a state gap).
        `_parse_held_speed` closes that cause; this branch keeps any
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
        """`[[BL-17]]` Stage 4's `flight.set_altitude` action, extracted
        from the pre-rules `_handle_set_altitude` (deleted) -- "alt[itude]
        &lt;value&gt; [radar/barometric]". The readback always names the
        reference actually about to be pursued (`resolve_altitude_
        reference`, the 700 m radar cap), never the one the player said
        (Decision 9/E-P3).

        `reference_code` (`0`=none heard, `1`=radar, `2`=barometric) is
        how the rule's own `[<reference:radar|barometric>]` optional
        word-set slot reaches this action -- `ActionParam` only ever
        carries a bounded int (`rules/actions.py`'s own docstring), so
        Lua maps its three-way directive onto one of three small integers
        before calling this, the same kind of word-to-number resolution
        `increment_heading`'s own sign flip already does, just over a
        closed set of three rather than a continuous range."""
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
        """`[[BL-17]]` Stage 4's `flight.step_altitude` action, extracted
        from the pre-rules `_handle_altitude_step` (deleted) -- "climb/
        descend &lt;m&gt;", relative to the AI's own *held* altitude, same
        "current, not re-derived" posture `turn_heading_relative` already
        has. `delta_m` is already signed (positive for "climb," negative
        for "descend") by the time Lua calls this, resolved from the
        rule's own `<direction:climb|descend>` word-set slot.

        **The old `current is None -> NOT_READY` branch is removed**
        (D16/D18): the `"flight_control_altitude"` category gate now
        guarantees `held_altitude is not None` -- asserted, not
        re-checked."""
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
        """`[[BL-17]]` Stage 4's `flight.hold_altitude` action, extracted
        from the pre-rules `_handle_hold_altitude` (deleted) -- "hold
        alt[itude]", freezes the goal at the current *held* altitude
        (plan vocabulary table: "freezes the goal at the current read
        altitude"). No barometric/radar suffix in the readback, matching
        the pre-rules handler's own text exactly -- unlike `set_altitude`/
        `step_altitude`, this command never names a reference.

        **The old `current is None -> NOT_READY` branch is removed**
        (D16/D18): the `"flight_control_altitude"` category gate owns it."""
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
        """`[[BL-17]]` Stage 4's `flight.level_off` action, extracted
        from the pre-rules `_handle_level_off` (deleted) -- "stop turn",
        stops a turn and holds the *current* heading (plan vocabulary
        table). **F-P8, settled**: this is `"stop turn"`'s only meaning,
        in every `align_phase` -- the spoken abort moved onto `level_
        flight`'s own second wording ("level off") instead, never onto
        this action; this method never reads or writes `align_phase`.

        **The old `current is None -> NOT_READY` branch is removed**
        (D16/D18): the `"flight_control_heading"` category gate owns it."""
        current = self.parked_flight_state.held_heading
        assert current is not None
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.ai_pilot_goal_transition = AiPilotGoalRequest(
            param="heading", heading_deg=current
        )
        return {"ok": True, "heading_deg": round(current) % 360}

    def cbtm_align(self) -> dict[str, object]:
        """Stage P3+P4's `flight.cbtm_align` action (plan, "Mode-2
        action bodies"). No refusal branch (U1: CBTM is always reachable
        by one left press) -- the actual state transition (`belief.
        ai_pilot_wheel.cbtm_apply_align`) and the wire send both happen
        in `body.py`'s poll loop, same division of labour `ai_pilot_
        goal_transition` already has."""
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
        """Stage P3+P4's `flight.cbtm_break` action -- "break turn
        left/right" while flying through the AI overlay. `sign` is
        already resolved from the rule's own `<direction:left|right>`
        word-set slot (`-1`/`1`), the same "Lua resolves a directive
        into a number" idiom `turn_continuous`'s own `sign` already
        uses. No refusal branch (same no-refusal posture as `cbtm_
        align`); F-P7's own "a break always wins" logic (dropping any
        outstanding heading goal, ending any alignment) lives in
        `decide_ai_pilot_wheel`, not here -- this method only ever
        carries the intent to `body.py`.

        **`mark_flight_goal` cleared here too** (review fix, `plans/
        use-marks/review-fly.md` Required Fix 1): F-P7's "a break
        always wins" in `decide_ai_pilot_wheel` drops the outstanding
        *AiPilotWheelGoal* the break interrupts, but never touched
        this separate field, so a standing "fly to mark N" could
        re-fight the break on the very next poll (E10: any new heading
        or turn command ends the flight to the mark)."""
        self.mark_flight_goal = None
        self.ai_pilot_cbtm_transition = "break_left" if sign < 0 else "break_right"
        return {"ok": True, "reason": None}

    def cbtm_break_away(self) -> dict[str, object]:
        """Stage P3+P4's `flight.cbtm_break_away` action -- "break
        away" (two long-left presses, `BREAK_AWAY_GAP_S` apart, Lua's
        own job). Same no-refusal/F-P7 division of labour as `cbtm_
        break` above, including clearing `mark_flight_goal` (review
        fix, `plans/use-marks/review-fly.md` Required Fix 1)."""
        self.mark_flight_goal = None
        self.ai_pilot_cbtm_transition = "break_away"
        return {"ok": True, "reason": None}

    def _ai_pilot_hvrt_ready(self) -> bool:
        """Stage P2b's own hover precondition (plan, "Decisions
        Requiring User Input (Stage P2) -- answered 2026-11-16"):
        HVRT is entered from hover, and a bare direction word never
        brings the aircraft to a hover on its own -- "Hover" is the
        player's own command for that. `"HVRT"` itself also counts
        (already there, e.g. redirecting or stepping). **Stays the
        action's own finer check, not promoted to the gate** (D16/D18):
        it is specific to the HVRT sub-family, not a property of the
        whole `"flight_control"` category."""
        return self.parked_flight_state.ai_mode in ("HVR", "HVRT")

    def hvrt_translate(self, direction: AiPilotHvrtDirection) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's shared body for the four `flight.hvrt_
        translate_*` actions (one per bare direction word, `rules/
        actions.py`'s own comment on why), extracted from the pre-rules
        `_handle_hvrt_translate` (deleted) -- a bare direction word cycles
        the wheel into HVRT automatically (Lua's own mode-cycle), the
        same cycle-then-press shape as `cbtm_align`/`cbtm_break`. "Unable,
        not ready" when not even in hover (the precondition), per the
        pilot's own answer -- `_ai_pilot_hvrt_ready`'s own finer check,
        unaffected by the `"flight_control"` category gate (which only
        ever checks `has_controls`).

        **`mark_flight_goal` cleared here too** (review fix, `plans/
        use-marks/review-fly.md` fix-round: "every hover command ends
        fly-to-mark"): hovering near a mark is the pilot taking over the
        approach, the same reasoning as `cbtm_break`'s own clear -- a
        standing "fly to mark N" otherwise re-fights the translate the
        very next poll the bearing drifts past the deadband (E10)."""
        if not self._ai_pilot_hvrt_ready():
            return {"ok": False, "reason": "NOT_READY"}
        self.mark_flight_goal = None
        self.ai_pilot_hvrt_transition = direction
        return {"ok": True, "reason": None}

    def hvrt_hold(self) -> dict[str, object]:
        """`[[BL-17]]` Stage 4's `flight.hvrt_hold` action, extracted from
        the pre-rules `_handle_hvrt_hold` (deleted) -- "Hold," clears an
        open HVRT translate press.

        **Unconditional whenever a translate direction is already
        outstanding (review fix, BL-16 Stage P2)**: the cancel must never
        be gated on the same readiness check that gates the *start*, or a
        translate that gets stuck (the aircraft leaving hover while held
        is the realistic trigger -- `ai_mode` then reads `"FLT"`, failing
        `_ai_pilot_hvrt_ready`) becomes uncancellable by voice -- the only
        recovery left would be unparking (E-P10) and re-parking. A bare
        "Hold" with nothing outstanding still needs the hover precondition
        (there is nothing to cancel, so the readiness check is what
        explains why "Hold" alone does nothing here).

        **`mark_flight_goal` cleared on both success paths** (review fix,
        `plans/use-marks/review-fly.md` fix-round: "every hover command
        ends fly-to-mark"), same reasoning as `hvrt_translate`'s own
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
        """`[[BL-17]]` Stage 4's shared body for the two `flight.hvrt_
        step_*` actions, extracted from the pre-rules `_handle_hvrt_step`
        (deleted) -- "up"/"down," the 2 m HVRT altitude tap, no hold
        semantics at all (plan vocabulary table).

        **`mark_flight_goal` cleared here too** (review fix, `plans/
        use-marks/review-fly.md` fix-round: "every hover command ends
        fly-to-mark"), same reasoning as `hvrt_translate`'s own clear
        above."""
        if not self._ai_pilot_hvrt_ready():
            return {"ok": False, "reason": "NOT_READY"}
        self.mark_flight_goal = None
        self.ai_pilot_hvrt_step_transition = direction
        return {"ok": True, "reason": None}

    def _axes_current_heading(self) -> float | None:
        """The "held heading, or the measured heading in turn mode"
        value Decision 21's table names for `increment_heading`/`level_
        off` -- the same merge `current_crew_state()` applies for the
        gate, computed once here so an action and the gate that just
        let it through never disagree about what "current" means.
        **BL-16 Stage 3**: "held" now reads `flight_authority_state`'s
        own desired-state mirror (`fd_heading`), not `flight_control_
        state` (which no longer carries a `held_*` wire mirror at all --
        that is `flight_desired`'s own job since the one channel)."""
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
        reference commanded yet (Decision 9 REVISED: AGL is the default
        unless barometric is spoken)."""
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
        """BL-16 mode 1 Decision 22's `flight.take_controls` -- the
        rule-callable wrapper around `belief.flight_control.take_
        controls`'s pure request builder, supplying the live context it
        needs (`flight_mode() == "overlay"`, `self.on_ground`, `self.
        attack_run_engaged`). **BL-16 lift-vector law, Stage LV-1
        (U1/U8)**: no IAS check any more -- `take_controls` no longer
        takes a `too_slow` parameter, so this wrapper no longer reads
        one either.

        **`says` is recorded, never spoken here** -- BL-16 Stage 3:
        `body.py`'s `_apply_flight_requests` queues a `PendingTake`
        (`self.pending_take_says`) once it knows the request's own wire
        `seq`; `belief.flight_authority.resolve_pending_take`/`drain_
        flight_control` speak it only once `fd_acks` accepts that seq
        (the same "spoken when it actually lands" contract as `effector.
        write`'s `says`, speech-rules D20)."""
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
        """BL-16 mode 1 Decision 22's `flight.release_controls` -- the
        rule-callable wrapper around `belief.flight_control.release_
        controls`'s pure request builder.

        **Debug-2026-11-23, problem 1**: `says` is recorded, never
        spoken here -- the exact same "landed-confirmation contract"
        `take_controls` above already has. `body.py`'s
        `_apply_flight_requests` queues a `PendingTake` (`self.pending_
        release_says`) once it knows the request's own wire `seq`;
        `belief.flight_authority.resolve_pending_take`/`drain_flight_
        control` speak it only once `fd_acks` accepts that seq -- never
        on `acted` alone, which is true the instant the request is
        queued, not once Lua has actually stopped writing axes."""
        result = release_controls(
            overlay_flying=self.flight_mode() == "overlay",
            flying_axes=self.flight_authority_state.fd_mode in ("taking", "m1"),
        )
        if result.get("acted"):
            self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
            self.pending_release_says = "You have controls."
            self.flight_control_transition = "release"
        return result

    def axes_turn_continuous(self, sign: Literal[-1, 0, 1]) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.turn_
        continuous` -- "turn left/right" with no degrees heard. The
        overlay-mode `AI_OVERLAY` refusal is `rules.actions._turn_
        continuous`'s own job (there is no overlay body to dispatch to
        at all, unlike every other `_by_mode`-wrapped action -- see that
        wrapper's own docstring)."""
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.flight_control_goal_transition = FlightControlGoalRequest(turn=sign)
        return {"ok": True, "reason": None}

    def axes_increment_heading(self, delta_deg: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.increment_
        heading` -- "turn left/right NN", relative to `_axes_current_
        heading`'s own held-or-measured value, computed once (never
        re-derived as the aircraft turns, same posture `increment_ai_
        heading` already has for mode 2)."""
        current = self._axes_current_heading()
        assert current is not None
        target = (current + delta_deg) % 360.0
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=target
        )
        return {"ok": True, "reason": None}

    def axes_set_heading(self, deg: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.set_heading`
        -- "heading &lt;deg&gt;", the absolute form. "Shortest way" is
        `Export.lua`'s own shaper's job (M2), not encoded here."""
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=float(deg)
        )
        return {"ok": True, "heading_deg": deg}

    def axes_level_off(self) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.level_off`
        -- "level off", a turn-rate goal of 0. The readback names the
        *measured* heading now (Decision 21's table: "settle heading
        differs by a few degrees, inside the band"), not the held goal
        -- there is no held heading to settle *to* here, this command
        is what starts holding one."""
        measured = self.flight_control_state.measured_heading
        assert measured is not None
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.flight_control_goal_transition = FlightControlGoalRequest(turn=0)
        return {"ok": True, "heading_deg": round(measured) % 360}

    def axes_level_flight(self) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.level_
        flight` -- freezes heading (via a level-off), altitude, and
        speed at their current held-or-measured values in one request.
        `FlightControlGoalRequest` carries every field in one message
        (no rotation needed, `belief.flight_control`'s own module
        docstring), so this needs only one transition, unlike mode 2's
        `ai_pilot_level_flight_transition` + `body.py`'s own three-field
        read."""
        altitude, altitude_ref = self._axes_current_altitude()
        speed = self._axes_current_speed()
        self.mark_flight_goal = None  # `[[BL-20]]` D8 Co-moving Fields
        self.flight_control_goal_transition = FlightControlGoalRequest(
            turn=0,
            altitude_m=clamp_altitude(altitude, altitude_ref or "agl")
            if altitude is not None
            else None,
            altitude_ref=altitude_ref,
            ias_kmh=clamp_speed(speed) if speed is not None else None,
        )
        return {"ok": True, "reason": None}

    def axes_set_speed(self, value: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.set_speed`
        -- "speed &lt;value&gt;", clamped to `[0, MAX_IAS_KMH]` (LV-1,
        U8: no floor any more; unlike mode 2, no discrete wheel steps --
        this is a continuous goal)."""
        clamped = clamp_speed(float(value))
        self.flight_control_goal_transition = FlightControlGoalRequest(ias_kmh=clamped)
        is_max = clamped >= MAX_IAS_KMH
        return {"ok": True, "is_max": is_max, "speed_kmh": int(clamped)}

    def axes_set_speed_max(self) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.set_speed_
        max` -- "speed max", IAS goal = `MAX_IAS_KMH` exactly (not mode
        2's sentinel -- mode 1 has no wheel step to aim past, the
        ceiling itself is the goal)."""
        self.flight_control_goal_transition = FlightControlGoalRequest(
            ias_kmh=MAX_IAS_KMH
        )
        return {"ok": True, "is_max": True, "speed_kmh": int(MAX_IAS_KMH)}

    def axes_step_speed(self, sign: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.step_speed`
        -- "slow down"/"speed up", one `SPEED_STEP_KMH` step from `_axes_
        current_speed`'s own held-or-measured value, clamped."""
        current = self._axes_current_speed()
        assert current is not None
        clamped = clamp_speed(current + sign * SPEED_STEP_KMH)
        self.flight_control_goal_transition = FlightControlGoalRequest(ias_kmh=clamped)
        is_max = clamped >= MAX_IAS_KMH
        return {"ok": True, "is_max": is_max, "speed_kmh": int(clamped)}

    def axes_set_altitude(self, m: int, reference_code: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.set_altitude`
        -- "alt[itude] &lt;value&gt; [radar/barometric]". **Decision 9
        REVISED**: `reference_code` 0 (none heard) or 1 (radar) both
        give AGL; 2 (barometric) gives barometric -- unlike mode 2,
        there is no "keep the current reference" default and no 700 m
        radar-cap resolution (mode 1 has no AI pilot wheel reference to
        cap against)."""
        ref: AltitudeRef = "baro" if reference_code == 2 else "agl"
        clamped = clamp_altitude(float(m), ref)
        self.flight_control_goal_transition = FlightControlGoalRequest(
            altitude_m=clamped, altitude_ref=ref
        )
        return {"ok": True, "altitude_m": round(clamped), "barometric": ref == "baro"}

    def axes_step_altitude(self, delta_m: int) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.step_
        altitude` -- "climb/descend &lt;m&gt;", relative to `_axes_
        current_altitude`'s own held-or-measured value, in its current
        reference, clamped."""
        current, ref = self._axes_current_altitude()
        assert current is not None
        ref = ref or "agl"
        clamped = clamp_altitude(current + delta_m, ref)
        self.flight_control_goal_transition = FlightControlGoalRequest(
            altitude_m=clamped, altitude_ref=ref
        )
        return {"ok": True, "altitude_m": round(clamped), "barometric": ref == "baro"}

    def axes_hold_altitude(self) -> dict[str, object]:
        """BL-16 mode 1 Decision 21's axes body for `flight.hold_
        altitude` -- "hold alt[itude]", freezes the goal at `_axes_
        current_altitude`'s own held-or-measured value, in its current
        reference. No barometric/radar suffix in the readback, matching
        mode 2's `hold_altitude`'s own text exactly."""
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
        """Mode-1 batch (`plans/flight-control/plan.md`, "Revised
        2026-11-19", Decision 27) -- the axes body for `flight.cbtm_
        break` -- "break turn left/right". `rate_deg_s` is the rule's
        own `BREAK_TURN_RATE_DEG_S` (`config/rules/flight.lua`, per
        F-M2 -- the rate belongs to the command that set it, lives in
        the rule, not a Python constant), already validated as a
        bounded int by `ActionParam`. A break is a heading goal, current
        heading ±90° the break's own direction, flown at this faster
        rate -- "no new state machine, a break is a heading goal flown
        at a steeper bank" -- never a separate law state.

        **`current is None` answers `NOT_READY`, never an assert** --
        unlike `axes_increment_heading`'s own `assert`, this action's
        rule category is the plain `"flight_control"` (shared with
        mode 2's no-refusal `cbtm_break`, which needs no held value at
        all), not `"flight_control_heading"`'s own hold-until-known
        gate -- so a break commanded in the one-poll gap right after a
        take, before `fc_measured_heading` has ever been reported, is
        reachable here and must degrade gracefully rather than crash.

        **`mark_flight_goal` cleared here too** (review fix, `plans/
        use-marks/review-fly.md` Required Fix 1) -- same "a break is a
        turn command and ends the flight to the mark" (E10) reasoning
        as `cbtm_break`'s own clear, for mode 1's axes body."""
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
        """Mode-1 batch Decision 27's axes body for `flight.cbtm_break_
        away` -- "break away", always a hard 180 to the left (E13, same
        as mode 2's own break away: "Mi-24 turn faster left," a
        property of the aircraft, reused here rather than re-derived).
        One continuous heading goal, never mode 2's two-presses-apart
        mechanism -- "nothing the pilot sees should be a pause
        halfway," and this mechanism has no pause to remove. Same
        `current is None` -> `NOT_READY` posture as `axes_break_turn`
        above, for the same reason, including clearing
        `mark_flight_goal` (review fix, `plans/use-marks/review-fly.md`
        Required Fix 1)."""
        current = self._axes_current_heading()
        if current is None:
            return {"ok": False, "reason": "NOT_READY"}
        target = (current - 180.0) % 360.0
        self.mark_flight_goal = None
        self.flight_control_goal_transition = FlightControlGoalRequest(
            heading_deg=target, turn_rate_deg_s=-rate_deg_s
        )
        return {"ok": True, "reason": None}

    def _flight_control_transition_queued(self) -> bool:
        """BL-16 Stage 3b (section 3a) -- whether this dispatch's
        handler queued a one-shot transition that `body.py` will
        actually dual-write/write onto the numbered `flight` channel
        this poll. Only the fields that reach a `write_flight` call
        count: `flight_control_goal_transition` (every mode-1 `flight_
        control*` command, one field for all of them) and `ai_pilot_
        goal_transition`/`ai_pilot_level_flight_transition` (the
        ordinary mode-2 heading/altitude/speed/level-flight voice goals,
        `body._apply_ai_pilot_wheel_goal`'s own dual-write). **Mode-2
        HVRT (`ai_pilot_hvrt_transition`/`ai_pilot_hvrt_step_
        transition`) and CBTM (`ai_pilot_cbtm_transition`) are
        deliberately excluded** -- neither is dual-written onto this
        channel this stage (`implementation.md`'s own deviation for
        CBTM, extended here to HVRT for the same reason: no wire send,
        so no ack to ever claim a staged readback against). Including
        them would stage lines that never get spoken at all."""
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
        """BL-16 mode 1, Stage 3 -- runs `belief.flight_authority.
        resolve_pending_take` once per poll (the one "when" apart from
        `take_controls`/`release_controls`, root `CLAUDE.md`'s
        "Behaviour as actions and params") against `self.flight_pending_
        take` and `self.flight_authority_state.acks`, and speaks
        whatever it decided. Called once per poll from `body.py`, after
        `self.flight_authority_state` has been refreshed this poll --
        same spot `drain_ai_pilot_wheel_speech` is called from.

        `urgent=True` lines bypass the gate via `_print`'s own `bypass_
        gate`, same posture D19 already gives every other urgent
        flight-control line. **Replaces `belief.flight_control.decide_
        flight_control` entirely** (deleted this stage) -- the voice-
        take confirm/timeout handshake is driven by the numbered
        channel's own `fd_acks` now, not by polling `fc_take_seq`/
        `fc_mode`. **The Decision-32 break-seed logic this method used
        to carry (`unparked_from_overlay`) is gone too** -- Lua's own
        m2->m1 edge now carries `desired` (and any standing break's
        `turn_rate_deg_s`/`turn_style`) verbatim into the unpark seed
        (`flight_control.lua`'s `build_take_seed`), so body-layer has
        nothing left to re-seed.

        **3a's own two rules for the ordinary flight-channel readback
        queue, generalised beyond the take itself:**

        - A request sent while a take is still pending holds its own
          readback until the take resolves (3a: "requests sent after a
          pending take hold their readbacks until the take resolves").
          Accepted -- the held readbacks speak, in seq order, right
          after "I have controls.". Refused or timed out -- only the
          take's own "Unable, not ready." speaks, and the held
          readbacks are dropped, never spoken (Lua cleared `desired` on
          taking->off, so nothing they set is being flown).
        - `suppress_accepted_readbacks=True` (`body.py`'s own forced-
          off-edge check, `decide_flight_speech`'s urgent result) drops
          only the *accepted* half of this poll's own readback
          resolution, never a refusal/timeout -- 3a: "a change into off
          in the same read suppresses the readbacks of requests
          accepted in that read ... the urgent line is the truth."
          Ignored while a take is still pending (unreachable in
          practice: `fd_mode` cannot be `"off"` with `decide_flight_
          speech`'s own silent-cause exception for `"taking"`'s own
          edge, but checked here rather than assumed)."""
        # Debug-2026-11-23, problem 1 -- the release's own ack, resolved
        # independently of the take/readback-queue logic below: a
        # release never has anything queued behind it the way a take
        # can (`pending_flight_readbacks` is 3a's own mechanism for
        # ordinary flight-category commands that arrived *while a take
        # was pending*; nothing stages a request behind a release the
        # same way), so there is no FIFO-holding behaviour to mirror
        # here -- just "don't speak until Lua acks."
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
            # D19/U22's own bypass -- a flight-category readback may cut
            # off an in-flight routine callout while he actually has
            # controls. That rule predates U1's wait-for-Lua deferral and
            # is unchanged by it: the readback is still flight-category
            # speech, it is simply spoken a poll or two later than before.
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
        """BL-16 Stages 1-2 (`plans/flight-desired-state/plan.md`) --
        speaks `belief.flight_authority.decide_flight_speech`'s own
        decision. `body.py` calls `decide_flight_speech` directly
        (comparing the authority mirror's state before/after this
        poll's refresh, the same "capture previous, then compare" idiom
        it already uses for `parked_flight_state.player_seat`/
        `payload_station_counts_last_seen`) and this method is the one
        place that actually speaks the result, same division of labour
        as every other `drain_*` method on this class."""
        lines = [decision.says]
        self._print(lines, now_sim, bypass_gate=decision.urgent)
        return lines

    def drain_ai_pilot_wheel_speech(self, now_sim: float) -> list[str]:
        """BL-16 mode 2 Stage P2a -- `"mode_blocked"`'s own spoken line
        (plan, "Decisions Requiring User Input (Stage P2) -- answered
        2026-11-16": *"'unable, not ready' when mode not reachable ->
        yes, that is good"*), edge-triggered on `Export.lua`'s own
        `goal_progress` report so an attempt that stays blocked across
        many polls is announced once, not every poll. Called once per
        poll from `body.py`'s poll loop, after `advance_parked_flight_
        state`/`decide_ai_pilot_wheel` have run this poll, same spot
        `drain_events` is called from."""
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
        `belief.attack_run.decide` says to (`plans/attack-run/plan.md`
        Stage 3/5/6/7) -- modelled on `logger.decide_optic`'s own
        `(state_in, ...) -> state_out` shape, except the state lives on the
        *caller* (`logger.ConsolePerceptionRunner.attack_run_state`, Stage
        5's wiring) rather than on this class: this method is called with
        the current state and returns its replacement, the same contract
        `decide` itself has.

        `resolving_optic` (`BL-B71`'s review, required fix) is the optic
        that actually admitted this poll's percepts. **Not** the caller's
        `OpticState.guidance_optic` -- that is the ladder's own standing
        *grant*, which reads `None` through ordinary glassing with no
        guidance request at all, so testing against it mis-measures a
        live binocular look as the naked eye's own (narrower) range. User
        direction, 2026-10-16: "actual behavior must measure by used
        optic." The caller (`body.py`'s poll loop) passes its own
        `runner.optic` -- the same value `body._apply_active_gaze` just
        assigned onto `source.optic` for this poll, i.e. the optic
        `perception.visibility.check_visibility` actually resolved this
        tick's percepts against -- read *after* this same poll's
        `decide_optic` call (`body.py`'s own ordering comment on
        `requested_optic`/`drain_attack_run`), passed straight through to
        `belief.attack_run.decide`'s own `resolving_optic`. `None` (its
        default) for a caller with no optic ladder, read by `decide` as
        `UNAIDED_OPTIC`.

        `vertical` (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage 1)
        is passed straight through to `decide`'s own keyword of the same
        name -- `False` for an ATGM run (`body.py`'s caller sets it from
        `runner.atgm_run_state is None`), `True` (the default) for every
        pre-existing caller.

        `guidance_floor` (`[[BL-B67]]` Stage 3) is passed straight
        through to `decide`'s own keyword of the same name -- see that
        docstring for why `SIGHT_WIDE_OPTIC` vs. `UNAIDED_OPTIC` (the
        default) is decided at the same granularity as `vertical` above,
        not narrowed further.

        `sun_elevation_deg` (`BL-B124` Stage 4, `plans/bl-b124-light-level/
        plan.md`) is passed straight through to `decide`'s own keyword of
        the same name -- `None` (the default) for every pre-existing
        caller. `body.py`'s poll loop passes `runner.light_level_sun_
        elevation_deg`, the same value this poll's own `decide_optic`/
        naked-eye assignment already used.

        **Resolves the target's `belief.groups.Group` and passes it to
        `decide` as of Stage 7** -- tier 2's own projection input (Decision
        10's `Group.heading_deg`), `None` whenever the contact is
        ungrouped; tier 1 never reads it.

        **Wired into `_run_crew_text_poll_loop`, immediately before
        `drain_events`, as of Stage 5** -- the caller reads `self.
        scheduler.busy_until_sim` the same way `_print` does, so a
        deferred guidance line defers the scheduler's own candidates
        rather than the reverse (Decision 1).

        `None` in (not engaged), `None` out -- a true no-op. `state` is
        not `None` only once `engage` has set it, so a selected-but-not-
        engaged target produces no guidance at all, matching the spec.

        **Decision 13's end condition is handled here, not deferred to
        Stage 5's wiring as the Stage 3 docstring once said** -- if the
        target's own `Contact` no longer resolves (a merge abandoned its
        id with no successor recorded anywhere; `LOST_THRESHOLD_S`
        retirement does not do this, per `belief.contacts.ContactStore`'s
        "full memory, never pruned" posture), guidance has nothing left
        to guide on. The run ends and says so once (`render_lost_contact`)
        -- silently continuing against a vanished target is the one thing
        that would make §4's silence lie -- and the standing task is
        cancelled too (unlike `disengage`, there is no longer a selection
        left to keep).

        **Paused, not cancelled, while Petrovich is pilot and flying**
        (`[[BL-B123]]` Stage 6, U3: "keep the target, continue guidance
        with o'clock. If player hands over controls ... stop guidance"):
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
            # the unchanged `state` here (the bug the Stage 4-5 review
            # found by reproduction) left the gaze claim stuck on after a
            # bare `drop target`, inherited by the next `select target`
            # that never called `engage` at all.
            return None
        contact = self.store.contact(target_task.contact_id)
        if contact is None:
            if self.tasks is not None:
                cancel_task(self.store, self.tasks, target_task.id)
            self._print([render_lost_contact().text], now_sim)
            return None
        group = self.store.group_for_contact(contact.id)
        # `[[BL-B123]]` -- read once, reused below both to pick the
        # station the mask-test gate (inside `decide`) applies and to
        # decide whether to pause emission entirely (Stage 6).
        crew_state = self.current_crew_state()
        station = STATION_PILOT if crew_state.seat == "pilot" else STATION_CO_PILOT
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
        # `[[BL-B123]]` Stage 6 (U3: "pause, not cancel") -- Petrovich is
        # pilot and flying, so his hands (and the overlay's own alignment)
        # are busy; the run's target and state are kept exactly as this
        # tick's own `new_state`/`state` split already preserves for a
        # scheduler-occupancy suppression immediately below, not ended.
        # Reusing that same "revert to `state`, not `new_state`" branch
        # means the comparison baseline never moves while suppressed, so
        # the first tick after his hands are free again recomputes fresh
        # rather than replaying a stale remembered line.
        pilot_hands_busy = crew_state.seat == "pilot" and crew_state.has_controls
        if now_sim >= self.scheduler.busy_until_sim and not pilot_hands_busy:
            self._print(
                [speech.text],
                now_sim,
                attack_run_fields={
                    "attack_run_target_contact_id": contact.id,
                    "attack_run_tier": new_state.last_spoken_tier,
                    # `plans/attack-run-sortie-fixes/plan.md` BL-B70 §1:
                    # `AttackRunState.last_spoken_azimuth_deg`/
                    # `last_spoken_elevation_deg` (the old cadence
                    # baseline) are removed -- `current_azimuth_deg`/
                    # `current_elevation_deg` are updated every tick
                    # regardless of emit, so they always read "this
                    # tick's" angles, which is exactly the tick that
                    # produced `speech.text` here.
                    "attack_run_azimuth_deg": new_state.current_azimuth_deg,
                    "attack_run_elevation_deg": new_state.current_elevation_deg,
                },
                # `[[BL-B102]]` -- Decision 2 names this explicitly:
                # attack-run steering lines are included in "every line
                # sets the referent," not exempted.
                mentions=[Mention(kind="contact", id=contact.id, t_sim=now_sim)],
            )
            return new_state
        # Occupancy suppressed the print (Stage 4-5 review, required fix
        # 1): `new_state` already has `last_spoken_*` updated by `decide()`
        # as if the line had been spoken, which would make `_should_emit`
        # hold its baseline against a line nobody heard. Carry the
        # *previous* `state` forward instead, so the same change is
        # re-offered on the next tick the channel is free -- dropped, not
        # queued (no deferral machinery here; the reply lane does not
        # defer, Decision 1 scopes that to the push path), and safe to drop
        # because the baseline not having moved means the next evaluation
        # re-fires immediately once the geometry (or the now-unchanged
        # comparison) says to.
        return state

    def drain_atgm_run_speech(
        self,
        speech: tuple[OutgoingSpeech, ...],
        now_sim: float,
        contact_id: str,
    ) -> None:
        """Speaks `belief.atgm_run.decide`'s own returned `speech` tuple,
        in order (`[[BL-B67]]` Stage 7) -- `body.py`'s poll loop is the
        only caller, right beside `drain_attack_run`, per that module's
        own docstring: *"`say` is not an action here... `body.py`'s poll
        loop (Stage 7) is the executor for both: `fire`/`select_station`
        through `effector_engine`, `say` through the existing
        `CrewConsole._print`/scheduler path."*

        **Does not gate on `self.scheduler.busy_until_sim`** the way
        `drain_attack_run` does -- that gate exists so a *dropped* BL-14
        guidance line can be safely re-offered next tick (the state it
        would have updated is rolled back when the gate holds). The ATGM
        run's own speech is a one-shot narration of a state transition
        that has *already happened* (a launch, an impact, a range call) --
        there is nothing to re-offer next tick, and dropping it would
        mean "Impact." or a launch line is sometimes silently never
        spoken. `_print` itself still sequences multiple lines
        correctly (module docstring on why `speech` can carry two lines
        in one poll)."""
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
        """Speaks "where is it?"'s answer (`plans/attack-run-los/plan.md`
        F3) -- called from `body.py`'s poll loop right beside `drain_
        attack_run`, consuming `self.where_is_it_requested` the same way
        the three existing one-shot signals are consumed (read, act,
        set back to `False`).

        **Decision 1: the gate is "is a target selected," not "is a run
        engaged."** `attack_run_state is None` (disengaged, or never
        engaged) no longer refuses on its own -- the user's own words,
        *"if target is set, then answer. If no target ... then say 'No
        target'"*. An engaged run's own per-contact memory (held-terrain
        flag, remembered tier-2 altitude) is reused when present; an
        unengaged query gets a throwaway, memoryless `AttackRunState`,
        the same fail-open posture a brand-new `engage` would start
        from. **Answering never engages or alters the run** -- the
        throwaway instance (when constructed) is discarded immediately
        after this call, never stored anywhere, and `attack_run.query`
        itself never writes `state` either way.

        **`[[BL-B102]]`, Decision 1 revised**: a pronoun ("it"/"that")
        now resolves through `_resolve_referent_target` rather than
        unconditionally through `_active_attack_target_task` -- `self.
        where_is_it_slots` (set by `_handle_where_is_it`, the Co-moving
        Fields table) carries whether this dispatch heard one. The
        resolved contact still speaks the existing run-guidance phrase
        below *when it happens to be the current attack target* (the
        pilot's own worked example: "where is it" during a run means the
        target unless something else was mentioned more recently); any
        other resolved contact gets the plain positional answer
        (`render_contact_report`, Decision 6's "<o'clock> <distance> <world
        ref>" shape) instead. A bare "where is target" (no pronoun,
        `where_is_it_slots is None`) keeps the original unconditional
        binding, unchanged."""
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
            query_seat = self.current_crew_state().seat
            speech = query_attack_run(
                state,
                now_sim=now_sim,
                ownship=ownship,
                contact=contact,
                group=group,
                resolving_optic=resolving_optic,
                # `[[BL-B123]]` -- same station derivation `drain_attack_
                # run` uses, so "where is it?" answers the mask test
                # consistently with the standing run's own guidance.
                station=STATION_PILOT if query_seat == "pilot" else STATION_CO_PILOT,
            )
            lines = [speech.text]
        else:
            # Decision 6: the plain positional answer for a referent that
            # is not (or is no longer) the current attack target --
            # `render_contact_report`'s own "<unit type>, <clock> o'clock,
            # <range> km[ <world ref>]." already carries that shape
            # (Facts section), reused rather than invented. `describe_
            # contact`/`render_contact_report` answer from belief
            # regardless of certainty (Decision 4) -- only a `contact_id`
            # that no longer exists in the store at all fails, and that
            # was already checked above.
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
        slot (`plans/9k113-scan-procedure/plan-stage2.md`: "renders the
        same way the sector/clock/bearing labels already do elsewhere").
        Exactly one of `relative`/`clock`/`sector` is present -- `command_
        matcher._where_slot_count`'s own guard already rejected a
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
        """Dispatches an already-OBSERV-gated `look <where>` -- `plans/
        9k113-scan-procedure/plan-stage2.md`'s "State" section. Called
        either immediately (`_handle_point`, OBSERV already on) or from
        `drain_pending_point_request` once a deferred request's wait
        clears; the two paths must produce an identical result (the
        plan's own Co-moving Fields requirement), which this single
        function call-site guarantees by construction.

        **Which branch runs differs by which `where`-slot fired** -- the
        plan's own structural change, not a detail. `relative` reuses the
        *existing* commanded-sector dispatch (`_handle_scan`, exactly
        `scan left`'s own task registration) with the point-style
        readback substituted in; `clock`/`sector` (compass) starts the
        new bounded search via `point_request_transition` instead (no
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
            # `plans/9k113-scan-procedure/plan-stage2.md`, "The sweep
            # itself": a stated distance narrows the search to a band
            # around it instead of the wedge's own full near-to-far reach.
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
        request (`plans/9k113-scan-procedure/plan-stage2.md`). `slots`
        `None` means the point-slot branch anchored a verb but resolved
        no `where`/`distance_km` slot at all (`command_matcher.py`'s own
        "say again" shape for an unresolved slotted token) -- never
        reached in practice today (`match_transcript` only ever returns
        `token="point"` alongside a non-`None` `slots`), handled anyway
        for the same defensive reason every other slotted handler checks
        it.

        **Attack-run refusal, checked first** (approved 2026-10-25,
        "Attack-run interaction"): the sight is already committed to the
        run's own target, and nothing a `look` could ask for would be
        allowed to displace it -- `optic_policy._apply_guidance` would
        silently override it the very next poll even if queued, so this
        refuses outright rather than accepting a request that could never
        take effect.

        **OBSERV gating** (`BL-B64`'s "OBSERV ON only on pilot command"):
        an explicit `look` is itself the pilot's own OBSERV-on decision,
        so OBSERV already on dispatches immediately; OBSERV off asks via
        the confirm band (`PendingConfirmation.observ_request`, see
        `handle_transcript`'s own affirm branch) rather than refusing.

        **Seat-gated first** (`[[BL-B123]]` Stage 4, U3: "any 9K113
        related command 'unable'") -- the 9K113 is unreachable outside
        the copilot seat, checked ahead of every other refusal here since
        none of them would even be the real reason."""
        if self.current_crew_state().seat != "copilot":
            return [render_unable("PILOT_SEAT").text]
        if self.attack_run_engaged:
            return [render_unable("ATTACK_RUN_ENGAGED").text]
        if slots is None:
            return [render_say_again().text]
        if self.sight_phase_is_sighting:
            return self._start_point(slots, now_sim, correlation_id=correlation_id)
        self._pending_confirmation = PendingConfirmation(
            token=None,
            description="need observ",
            pending_since_sim=now_sim,
            observ_request=slots,
        )
        self._confirmation_expired_sim = None
        return [render_confirm_request("need observ").text]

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

        - **On the ground: `ON_GROUND`**, no task (`[[BL-B82]]`, the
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
        confirmed on (`plans/9k113-scan-procedure/plan-stage2.md`'s
        "State" section) -- called once per poll from `body.py`, alongside
        `drain_events`/`drain_pending_positional_replies`/`drain_brain`.

        Waits for *both* `sight_ready` (the power-up lamp -- already
        checked synchronously at `_handle_observ_on`, before OBSERV is
        even allowed to transition, so by the time a request is queued
        this is normally already `True`) **and** `sight_phase_is_sighting`
        (`decide()`'s own phase cycle catching up to `home_phase`, the one
        poll of lag genuinely still outstanding) -- the main loop's own
        resolution of the plan's "ready" ambiguity. `POINT_READY_TIMEOUT_S`
        is the backstop against something else intervening (e.g. a
        violated `sight_steady` forcing OBSERV back off) between the
        affirm and the next phase boundary."""
        if self.refused or self.pending_point_request is None:
            return []
        if self.attack_run_engaged:
            # `[[BL-B169]]` D5: an attack run owns the sight; the waiting
            # look is dropped silently, as `_handle_point` refuses one.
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
        """`[[BL-B172]]` D3 -- the per-poll half of a scan-first
        "target boresight" (`body.py` calls this beside
        `drain_pending_point_request`). Each poll re-runs the
        known-in-box choice against the *current* nose position: the
        first hit selects exactly as an immediate "target boresight"
        would (BL-B168 ranking, question included); expiry with no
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
        # Cheap pre-check (performance review): the choice's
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
        `pending_point_clear` from `OpticState.point_clear_label`
        (`plans/9k113-scan-procedure/plan-stage2.md`'s "The sweep
        itself") -- called once per poll alongside `drain_pending_point_
        request`. Reuses `render_clear` verbatim, the same "<direction>,
        clear." the `report` family already speaks for an empty answer --
        not a new wording."""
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
        is a deliberate choice, not a missing value: an F10 sector scan
        should get everything visible within its wedge, per `todo/todo.md`'s
        "Scan geometry: drop the invented radius" -- the area's own
        `radius_m` field documents the reasoning in full. At most one of
        `sector`/`relative_sector`/`relative_clock_hour` (Stage 5's own
        o'clock family, `plans/voice-command-completeness/plan.md`
        Decision 5) is set by the caller (`handle_command`'s lookup
        tables), never more than one -- `scan_area`/`ContactStore.add_area`
        would raise `ValueError` if they were.

        **Fires no DCS effector, deliberately** (live-test finding
        2026-09-16). This handler used to call `aircraft_client.
        trigger_petrovich_search("forward")`, inherited from the hollow
        pre-`f10-command-vocabulary` `scan_forward` item and never
        questioned when D5 wrapped a real task around it. That drives DCS
        Petrovich's **9K113 sight**, which `docs/concept/
        state-transitions.jpg`'s own glossary assigns to a different verb:
        *Scan = visual scan for targets*, *Observ = scan with 9K113*. Scan
        is meant to be this project's own naked-eye/binocular perception
        (`perception.naked_eye_source`), not the AI wheel. The trigger
        stays available on `aircraft_client` for a future `Observ` command,
        which is blocked on the still-unidentified 9K113 OBSERV OFF control
        (`body-layer/ROADMAP.md`).

        **Known consequence: a scan currently changes attention, not
        perception.** `perception.visibility`'s naked-eye gate uses a fixed
        cockpit occlusion mask (`perception.cockpit_mask`,
        `plans/cockpit-visibility/plan.md`) that no command steers, so
        "scan left" registers an `AttentionArea` and a task but does not
        change which contacts are detected. Making the
        scanned sector actually drive perception is backlogged
        (`todo/todo.md`, "Scan commands should drive naked-eye perception")
        -- deliberately not done here, per user direction 2026-09-16 to
        unwire the wrong effector first and model the scan pattern
        separately.

        Requires both `self.enrichment` (for ownship's position) and
        `self.tasks` (to register the task) -- returns a plain one-line
        message without raising when either is unset, the same graceful-
        degradation shape `_handle_watch_nearest` already follows for a
        missing `enrichment`.

        **`readback_text`** (`plans/9k113-scan-procedure/plan-stage2.md`)
        overrides `render_scan_readback`'s own "Scanning <where>." wording
        -- `_start_point`'s own `relative`-slot reuse of this method's task
        registration, which needs the point-style "<Where>." readback
        instead (`look` is its own verb, not a `scan` synonym). `None`
        (every other caller) is the existing behaviour, unchanged."""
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
        """`[[BL-B172]]` "scan boresight" -- a standing scan of the
        pilot's HUD box (D1/D2): the 12 o'clock leg for the naked eye,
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
        crew query's one dispatch branch (`plans/crew-query-path/plan.md`
        Decision A, user decision 12). Reads the slots audio-adapter parsed
        and calls `_handle_report`; the answer itself is that method's job,
        unchanged.

        **Every slot is validated, and an unrecognised value is dropped
        rather than refused.** Slots arrive as JSON over the HTTP seam
        (Decision E), so nothing here can assume a well-formed value --
        this is the same graceful-degradation posture `bearing_degrees`
        already takes in `handle_command`, and the honest failure for a
        query is a wider answer, never silence. Mutual exclusion between
        the three *where* slots is audio-adapter's (it returns a detected
        recognition error before body-layer ever sees the token), so this
        side only has to pick one if a non-adapter caller sends two: the
        order below is clock, then sector, then relative, matching the
        *where* precedence decision 12 states ("typically clock hand").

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
        effector-sequence row: this started as a write-lands-at-all
        testing aid, but `[[BL-B153]]` (2026-12-01) found only the copilot
        can press launch outside ED's own AI -- a required command now,
        not a probe.

        **Seat-gated** (`[[BL-B123]]` Stage 4, U3) -- the pilot seat
        cannot press Fire Shturm either, same bare "Unable." every other
        9K113-family command answers from there."""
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

    def _handle_radio_check(self) -> list[str]:
        """`[[BL-B81]]` -- "radio check" -> "Loud and clear." Reads
        nothing, touches no belief: this is a liveness check ("intercom is
        on, Petrobrain is up"), not a query, so it has no on-the-ground or
        no-belief failure mode -- it always answers the same fixed line
        (unless `handle_command`'s own refusal/on-ground checks, which run
        before any token-specific dispatch, already returned first)."""
        return [render_radio_check().text]

    def _handle_greeting(self, slots: dict[str, int | str] | None) -> list[str]:
        """`[[BL-B81]]` -- "good morning/day/evening/night Petrovich" ->
        "Good morning/day/evening/night, commander.", echoing the pilot's
        own word rather than reading the sim clock (user, 2026-10-19). The
        word is carried as `slots["time_of_day"]` by whichever surface
        recognised the phrase (`handle_line`'s own literal match for typed
        crew-text; `audio-adapter`'s `command_matcher` for voice, once
        wired there) -- this method only renders it. A missing or
        unrecognised value is the harness/caller's bug, not the pilot's
        mistake, but the graceful-degradation posture every other
        slot-reading branch in this class takes (`scan_bearing_deg`'s
        missing-bearing case, directly above) is to degrade rather than
        raise, so this does too."""
        time_of_day = slots.get("time_of_day") if slots is not None else None
        if time_of_day not in _GREETING_TIMES_OF_DAY:
            return ["say again -- no greeting heard"]
        assert isinstance(time_of_day, str)
        return [render_greeting(time_of_day).text]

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
        `handle_command` before this is ever called), and the slotted
        `report|describe [<what>] [<where>] [<how far>]` query via
        `_handle_slotted_report` -- `plans/voice-command-completeness/
        plan.md` Decision 1: **a read of current belief and nothing else.**
        No `AttentionArea`, no `PendingIntent`, no gaze change, no
        `aircraft_client` call -- "report is always about current belief.
        Scan tells to go look" (user, 2026-09-23). At most one of
        `clock`/`sector`/`relative` is set (all three answer *where*);
        none set and no other slot means `report_all`.

        **The three slot filters** (`plans/crew-query-path/plan.md`
        Decision B), each reusing a table or bound that already existed:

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

        **The clock filter is a span, not an equality.** It was an exact
        hour; it is now +/- `callouts.CALLOUT_GROUP_CLOCK_SPAN_HOURS`,
        which is already documented as *"two reports whose clock positions
        are this close read as the same direction to a listener"* -- the
        project's existing answer to this exact question, so there is no
        second constant. A pilot saying "two o'clock" means *around* two,
        and D13's answer form speaks a bearing *span*. **This is a
        behaviour change to the shipped `report_clock_*` commands**, not
        purely additive: more contacts land in scope per query.

        **`contacts._callout_may_speak` is deliberately NOT applied here**
        (Decision D). That gate belongs to the *push* path and D11 extends
        it to every callout kind; applying it to a *pull* would answer
        "nothing there" about a contact Petrovich genuinely believes in,
        just because the aircraft has since turned away. Belief is already
        perception-bounded, so presence claims are safe regardless of
        where he is currently looking. The honest shape is **report it,
        qualified** ("last I saw"), never **withhold it**.

        **Source of facts, in order** (Decision 1's numbered steps):
        `belief.tools.get_contacts`, then drop `certainty == "lost"`
        (contacts are never pruned, so without this a report grows
        monotonically over a sortie -- `"estimated"` stays, since a
        remembered contact is still belief), then drop anything with no
        `relative_now` (no `self.enrichment` -> the whole family answers
        the same graceful-degradation line `_handle_scan` already uses),
        then the family filter, then group+render.

        **The rear-hemisphere carve-out (Decision 2) applies only to
        `sector`.** The clock family is safe by construction (`_CLOCK_
        REPORT_TOKENS` only names the eight-to-four forward hemisphere,
        same as `audio_adapter.vocabulary.FORWARD_CLOCK_POSITIONS` and for
        the identical reason) -- `report_all` never claims a direction at
        all. A `sector` request asks about an absolute compass direction
        that may sit behind the aircraft; answering "clear" there would
        claim a look the cockpit mask makes physically impossible, so an
        empty result for a rear-hemisphere `sector` speaks `render_no_view`
        instead of `render_clear`. A contact that *is* believed to sit
        there is still reported normally -- belief survives the aircraft
        turning away; only the *absence* claim is withheld.

        **Group+render (`plans/group-reporting/plan.md` Stage 4, section 6)**
        resolves each in-scope contact's `belief.groups.Group` first and
        speaks each distinct group once via `belief.speech.render_group_
        disclosure` -- the same renderer `CalloutScheduler.tick` uses for
        the push path, so a pushed callout and a pulled "report" describe
        one group identically. Contacts with no group still go through the
        pre-existing `group_facts`/`render_group_report` report-space
        bucketing.

        **Deferred as a whole, not merely re-rendered** (Stage 6, `plans/
        voice-latency-instrumentation/plan.md`): unlike the target-keyed
        commands above, a report resolves nothing at command time to hold
        onto -- it is a pure read, so there is nothing *to* make
        unconditional-and-immediate the way a selection is. When the
        channel is modeled busy, the whole scope-and-render below simply
        runs again at the later tick's own `now_sim`, via
        `_speak_or_defer`."""
        if self.enrichment is None:
            return ["no world-model connection configured"]

        # `[[BL-B102]]` -- mutated by `_render` below when it actually
        # runs, not filled here: this report is "deferred as a whole," so
        # the in-scope set (and therefore the mention batch) can only be
        # known at the tick it is actually spoken, same as `facts_list`
        # itself. `_speak_or_defer` reads this same list object back,
        # after `_render` has populated it, whether that happens
        # immediately (this call) or later (`drain_pending_positional_
        # replies`) -- see that method's own docstring for why a mutable
        # container, rather than a second return value, is what makes
        # that work without changing every other caller's contract.
        mentions: list[Mention] = []

        def _render(render_now_sim: float) -> list[str]:
            # `self.enrichment` is re-checked here, not only above: this
            # closure may run on a later poll than the one that validated
            # it, and the crew session's own loud-refusal mode (`BL-15`
            # Stage 3) can null it out in between -- `_report_scope`'s own
            # `assert self.enrichment is not None` would otherwise fire on
            # a state this method's caller never actually saw.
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

            # Decision 2's "every line... sets the referent" -- the whole
            # in-scope batch, one `_print` call, so the recorded order
            # matches speaking order by construction (`_print`'s own
            # docstring).
            mentions.extend(
                Mention(kind="contact", id=cast(str, facts["id"]), t_sim=render_now_sim)
                for facts in facts_list
            )

            # Decision C: the answer is one summary utterance, not the
            # per-group enumeration -- *"B. I can also look myself, so a
            # summary is good, I then know where and what to look for."*
            #
            # **`_render_report_lines` and `render_report`/
            # `REPORT_MAX_GROUPS` stay in place, unused by this path,
            # deliberately** (that plan's Decision C): if the summary reads
            # too thin in the air, reverting is this one call site, and
            # that has to stay true until the user has flown it. Do not
            # delete them.
            #
            # **But a revert is not free, and this is the comment a
            # reverter reads first, so it says so here**: swapping back to
            # `_render_report_lines` reintroduces the group-roster leak
            # that Stage 3 closed -- a *filtered* query whose scope catches
            # one member of a cohered group speaks that group's
            # out-of-scope members too, because
            # `render_group_full_disclosure` names the full roster by
            # design. `_render_report_lines`' own docstring has the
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
        contact (`plans/crew-query-path/plan.md` Decision C's table), since
        the clause's job is to say how far out the pilot has to look: the
        near edge would under-state where things are."""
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
    ) -> ReportScope:
        """Which contacts a report is *about*, plus how to answer when that
        set is empty -- `_handle_report`'s filtering half, pulled out as a
        named seam (`plans/crew-query-path/plan.md` Decision B/C).

        Two reasons it is its own method rather than a block inside
        `_handle_report`. First, Decision C's summary is computed from
        **the in-scope facts, not from texts**, so the in-scope set has to
        be a thing a caller can hold. Second, it is the only honest way to
        test a filter: the spoken answer goes through
        `render_group_full_disclosure`, whose rule is to name a group's
        *full roster*, so an in-scope contact drags its out-of-scope
        group-mates into the text and a filter's effect is not readable
        off the sentence at all.

        **`restrict_to_ids` (`[[BL-B102]]`, `_resolve_referent_target`'s
        own qualifier-filtering mode) changes which contacts are even
        considered, not just how -- and it changes the certainty rule
        too.** A plain `report`/`_resolve_attack_target` call (this
        parameter absent/`None`) drops `certainty == "lost"` as it always
        has: a report should not keep re-announcing a contact that has
        gone cold. A referent query is the opposite case (Decision 4,
        explore-notes: "use belief if not visible") -- a mentioned
        contact must still resolve even after going `"lost"`, so this mode
        skips that drop entirely and filters to exactly `restrict_to_ids`
        instead. The two are mutually exclusive by construction: a
        caller passing `restrict_to_ids` is asking "which of *these*
        specific mentioned ids survive the qualifier," not "which
        currently-live contacts match"."""
        assert self.enrichment is not None
        heading = self.enrichment.ownship.heading_true_deg
        # `[[BL-B123]]` -- the rear-hemisphere label reads the mask for
        # whichever station Petrovich currently occupies, not always the
        # co-pilot's.
        report_station = (
            STATION_PILOT
            if self.current_crew_state().seat == "pilot"
            else STATION_CO_PILOT
        )
        rear_cutoff_deg = COCKPIT_MASKS[report_station].rear_cutoff_deg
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
            # `render_no_view` extended to `relative` (`plans/
            # crew-query-path/plan.md` Decision D) -- the absence claim is
            # withheld for a direction the cockpit mask makes impossible,
            # whichever frame named it.
            #
            # **Enumerated, because today it can never fire and that must
            # stay visible:** all four `RelativeSector`s are body-relative
            # and forward by construction -- `ahead` (0 +/- 30), `left`
            # (-60 +/- 30), `right` (+60 +/- 30), `full` (0 +/- 90) -- so
            # the widest reaches 90 degrees relative, well inside the
            # 130-degree `rear_cutoff_deg`. The check is applied anyway
            # rather than hardcoded `False`, so that widening the wedge
            # table (or offering a rear sector, which `gaze.py` currently
            # declines to) cannot silently start claiming "left, clear"
            # about something Petrovich cannot see. `test_crew_console.py`
            # pins both halves: the four sectors are inside the mask, and
            # a relative query answers `render_clear`.
            #
            # Compared on the wedge *center*, exactly as the `sector`
            # branch above does with its own +/-45 -- one rule for both
            # frames rather than a second, edge-based one here.
            rear_hemisphere = angular_delta_deg(center, heading) >= rear_cutoff_deg

        band_bounds = _REPORT_BAND_BOUNDS_M[band] if band is not None else None
        facts_list: list[dict[str, object]] = []
        for result in get_contacts(self.store, now_sim, enrichment=self.enrichment):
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
        """`_handle_report`'s rendering half -- the per-group enumeration
        this command has always spoken, unchanged.

        **Known limitation, closed by Stage 3** (`plans/crew-query-path/
        plan.md` Decision C): `render_group_full_disclosure` names a
        group's *full roster* by design, so a filtered query whose scope
        includes one member of a group has that group's out-of-scope
        members spoken too. Measured: three contacts at two o'clock at
        1/3/7 km cohere into one `Group`, and `report two o'clock near`
        then says *"Armor, truck and infantry"*. Correct for the
        unfiltered report this renderer was written for; wrong once there
        is a filter. Decision C's summary replaces it with aggregates over
        the in-scope facts, which cannot leak by construction."""
        assert self.enrichment is not None
        # `plans/group-reporting/plan.md` Stage 4 design, section 6: a
        # contact already in this report's scope may belong to a real,
        # persisted `belief.groups.Group` -- resolve those first and speak
        # each distinct group once via `render_group_full_disclosure`, so a
        # pushed callout and a pulled "report" describe the same group's
        # full composition (`plans/group-cohesion-redesign/plan.md` §4's
        # "report" roll-up example always names the full roster, never a
        # delta -- `render_group_disclosure`'s own taxonomy gate is
        # deliberately not used here, see that function's docstring).
        # Everything left over (no group at all) still goes through
        # `group_facts`/`render_group_report`'s report-space bucketing
        # exactly as before.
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
        `sector`/`relative_clock_hour`, Stage 5's own o'clock field) straight
        off the task's captured `area`. Unlike the geometry fields, those
        three are never rewritten by `ContactStore.reproject_relative_areas`
        -- it replaces `center`/`wedge_deg` only -- so the captured
        reference is safe to read here, and going through `store.get_area`
        would return the same frame anyway. (`TaskStore.tick` *does* have to
        resolve the live area; see its own docstring for why the two
        differ.)

        For a `watch_contact` task (`plans/watch-as-standing-mode/
        plan.md`), always `"the watch"` -- never the watched contact's id
        or type, matching `render_cancel_readback`'s own "no ids in
        speech" rule and keeping the phrase as terse as the scan
        fallback's own bare `"the scan"`."""
        if task.kind == "watch_contact":
            return "watch"
        if task.kind == "attack_target":
            # `plans/attack-run/plan.md` Decision 2 -- same "no ids in
            # speech" rule, same terse shape as `watch_contact`'s own
            # `"watch"` above.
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
        """Cancels the single currently-*governing* task of each kind in
                `self.tasks`, regardless of source (plan Decision 3). Every
                `scan_*` token registers a real task via `_handle_scan` above (D5,
                `plans/f10-command-vocabulary/plan.md`), and every `watch_nearest*`
                token now does too (`plans/watch-as-standing-mode/plan.md`), so this
                is no longer the always-"no pending task" dead path it was before
                those fixes -- a scan and/or a watch followed by "Cancel Task"
                genuinely cancels them.

        **`kinds` selects which standing modes to end; `None` means all of
                them (2026-09-23, reversing this method's own earlier decision).**
                The original reasoning was sound given what existed: there was no
                vocabulary to say "cancel the watch" as opposed to the scan, so
                guessing was worse than stopping everything and naming each thing
                stopped. The user's answer once he had flown it was to supply the
                missing vocabulary instead -- *"stop watching <unit>"* and *"stop
                scan"* are separate actions, and **one cancel must not silently end
                the other mode**. Stopping a scan while watching a contact is an
                ordinary thing to want, and the cancel-everything reading made it
                impossible to express.

                So the menu now carries `cancel_scan` and `cancel_watch`, and
                `cancel_task` remains as the deliberate all-modes form -- kept, not
                left over: *"cancel that"* is a real thing to say when several
                things are running, and its readback names both, so it cannot be
                mistaken for a narrow cancel.

                **"Currently governing" means the single most-recently-created
                still-active task *per kind*, not literally every non-cancelled
                task ever created.** Superseding a scan with a newer one (or a
                watch with a newer one) does not retroactively cancel the earlier
                task -- `body._active_gaze` already only honours the newest
                `scan_area` task via its own "most recent wins" tie-break, and an
                older, superseded task of either kind is inert but not `cancelled`.
                Treating every merely-inert task as "active" would make one Cancel
                Task press cancel a whole session's worth of stale scans, so this
                groups active tasks by `kind` and keeps only each group's newest
                (`_active_tasks_by_kind`) -- exactly the selection
                `body._active_gaze` already uses for gaze, generalised to any
                kind.

                **That selection now decides only what the readback NAMES. What
                gets cancelled is every active task of the selected kinds
                (2026-09-25, user, after flying it).** Cancelling only each kind's
                newest task *resurrected* the one it had superseded: an older
                `scan_area` is inert precisely because a newer one outranks it in
                `body._active_gaze`'s "most recent wins" tie-break, so cancelling
                the newer one promotes the older one straight back into governing
                the gaze. He said "cancel", confirmed "cancel everything", heard
                both current modes named -- and an earlier "scan south" was still
                steering afterwards.

                The original worry ("a whole session's worth of stale scans") had
                it backwards: those stale tasks are exactly what resurrects, and
                cancelling them is free because they were already inert. **Cancel
                everything must really cancel everything** -- the user's own words.
                The readback keeps naming only the governing tasks, because naming
                every stale scan would be noise about things that were not doing
                anything anyway.

                **Cones 2C sortie fix, unchanged: "active" means `status !=
                "cancelled"`, not `status == "pending"`.** A `scan_area` task is a
                standing mode (`belief.tasks.TaskStatus`'s own docstring) that
                `TaskStore.tick` can flip to `"succeeded"` within seconds of being
                issued (the moment any contact is seen in its area) -- under a
                `"pending"`-only filter, that task had already dropped out of this
                list by the time a player heard it and said "Cancel Task," which
                produced the sortie's "'nothing to stop'" finding. `TaskStore.
                cancel` itself is fixed the same way, so cancelling a resolved task
                here now genuinely ends its mode (`body._active_gaze` stops
                honouring it), not just a bookkeeping no-op. A `watch_contact` task
                never leaves `"pending"` on its own (`TaskStore.tick` skips any task
                with no `area`), so this same "active" definition covers it too
                without a separate case.

                The readback names *what* was cancelled, never the task id
                (live-test finding 2026-09-16: the player heard `"cancelled task
                TASK_4"`). See `speech.render_cancel_readback` for why -- the same
                no-ids-in-speech rule this codebase already applies to contacts."""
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
        drops whatever is queued, and says **nothing at all** (user
        direction, 2026-09-20, verbatim: *"'Stop' -- no readback or
        confirmation, just stop talking. That is exception to the normal
        read back/confirm rule. It's more of a debug tool than crew
        feature."*). Every other token this method's caller dispatches
        speaks a readback (`belief.speech`'s module docstring, "Templated,
        body-written" class); `stop_talking` deliberately does not --
        acknowledging a request for silence with speech would defeat the
        request. That is why this method returns nothing and is never
        routed through `_print`: there is no line to print, push to the
        overlay, or speak.

        `handle_command`'s Stage 3 revision to this method (the
        original had this return a short `"Copy."` acknowledgement, pushed
        urgent through `_print` -- see plan Stage 3's own entry for that
        history) replaced *that* with a real interrupt-only call:
        `speech_client.stop()` (`belief.audio_client.AudioAdapterClient.
        stop`, `POST /stop`) reaches audio-adapter's `AudioSink.interrupt`
        without synthesizing or delivering any audio -- for `--target
        aircraft-layer` that forwards to `collector.audio_sender.
        AudioPlaybackSender.interrupt` (`POST /audio/stop`), which clears
        the routine queue and stops in-flight playback exactly as
        `play_audio(..., urgent=True)` already did, just without the
        enqueue that used to carry the acknowledgement. Without
        `speech_client` configured (a test built `CrewConsole` without
        wiring one -- `main()` always does now, BL-B96), there is nothing
        to interrupt and this is a true no-op -- the same
        None-means-no-op posture every other `speech_client` use already
        has.

        **`[[BL-B106]]` (Decision 3): routes through `self.speech_worker.
        interrupt()` when a worker is configured**, consolidating every
        `speech_client` access behind its one owner, and falling back to
        this method's own pre-existing direct `speech_client.stop()` call
        when no worker is wired (a test built `CrewConsole` without one).
        `SpeechWorker.interrupt()` never raises -- it logs its own
        failure internally -- so there is no `try`/`except` on that
        branch."""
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
        (user direction, 2026-10-04, `plans/silence-command/plan.md`).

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
        shape, for an unrelated reason (see its own docstring); the two
        are tracked together as `NO_RETURN_VALUE_COMMAND_TOKENS`.

        **Does not touch `speech_client.stop()`.** `silence` and
        `stop_talking` answer different questions -- "stop talking right
        now" vs. "say nothing from here on" -- and the plan's own
        decisions treat them as independent: silencing does not imply an
        in-flight utterance needs interrupting (nothing may be playing),
        and ending silence does not resume anything it never stopped. A
        pilot who wants both says both."""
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
        """`plans/inbound-speech/plan.md` Stage 2's voice-command entry
        point -- a sibling of `handle_line`/`handle_command`, per the
        module docstring's prediction of a third input surface. Called
        with the fields `audio_adapter.command_matcher.MatchResult` already
        resolved (Stage 3 wires the real HTTP poll; this stage is driven
        by tests and the `!voice` REPL harness, see `_handle_voice_test_
        command`). `slots` (`plans/watch-reporting/plan.md` Decision 2b-i,
        replacing the earlier single-purpose `bearing_degrees` parameter)
        is `MatchResult.slots` carried through unchanged -- populated only
        for tokens that take a parsed slot (`scan_bearing_deg`/
        `report_bearing_deg`'s `"bearing_degrees"`, `follow`'s
        `"descriptor"`/`"clock"`/`"range_km"`).

        **A pending confirm-band question, if any, is checked first** --
        `classify_yes_no` decides whether this transcript commits, discards,
        or (implicitly) abandons it. Any answer other than affirm/negative
        discards the pending question *silently* and falls through to treat
        this transcript as its own new input (Decision 4 Layer 3: "anything
        else, or the timeout, discards silently" -- read as discarding the
        stale question, not the player's new utterance). Affirm/negative
        are valid only inside this branch, i.e. only while a confirmation
        is pending -- outside it the same words are ordinary text and reach
        `belief.voice_commands.classify_response` like anything else.
        Committing (`affirm`) passes `pending.slots` through to
        `handle_command`, not this call's own `slots` -- the qualifiers
        belong to whichever transcript originally proposed the pending
        command, not to the (typically slot-less) "affirm" reply that
        commits it.

        **A yes/no word arriving just after the window is answered, not
        escalated** (`CONFIRM_LATE_ANSWER_GRACE_S`). It cannot commit
        anything -- the question and its slots are gone -- so it draws a
        "Say again?", which is what the 2026-09-26 sortie should have
        heard: the pilot's "yes" fell through to `_handle_utterance`
        instead, the decider found no command in the word itself, and
        Petrovich answered "Unable, no such command." That wording tells
        the pilot his *command* was rejected, when in fact his *answer*
        was late -- a materially wrong readback, and the reason this
        branch exists rather than leaving the fallthrough alone.

        `correlation_id` (Stage 3, `plans/voice-latency-instrumentation/
        plan.md`) is the capture-side id for this transcript, if the
        recognised clip carried one -- threaded into `_log_transcript`'s
        row and on to `_act_on_voice_decision`/`handle_command` so a
        dispatched command's own readback (and any deferred positional one,
        Stage 6) can be joined back to this utterance.

        `addressed` (`plans/brain-tool-calls/plan.md` D4) is `audio-
        adapter`'s own `opens_with_wake_word` result, carried through
        unchanged -- `command_matcher.match_transcript` already forces
        `verb_anchored=False`/`token=None` whenever it is `True`, so this
        transcript always reaches `_act_on_voice_decision`'s
        `"fallthrough"` branch, which is the only place this flag matters.

        `ptt_release_wall` (`plans/set-mark/plan.md` Stage 3, R1) is the
        capture side's own PTT-release wall-clock timestamp, if the
        recognised clip carried one (`TranscriptEvent.t_ptt_release_wall`)
        -- threaded only to the `"act"` disposition's own `handle_command`
        call (`_act_on_voice_decision`); every other path (observ-on's own
        confirm-flow shortcut, a committed confirm-band affirm) leaves it
        `None`, since neither currently needs it (U26: `mark_target` keeps
        today's selected-target rule; `mark_here`/`mark_target` are
        category `"always"` and dispatch on the `"act"` path, not
        confirm)."""
        # `BL-15` Stage 3: checked before any of the confirm-band/
        # late-answer/classify logic below -- while refused, a pending
        # confirmation (if any) is left exactly as it was rather than
        # being resolved by this transcript, since the pilot's spoken
        # words during a system error are not being acted on at all.
        # `[[BL-B174]]`: the pilot spoke again -- whatever he says now wins
        # over a pick still waiting on the brain (Co-moving Fields).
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
                # `plans/9k113-scan-procedure/plan-stage2.md`'s "OBSERV-off
                # confirm flow" -- `"observ on"` itself, spoken during the
                # confirm window, also counts as the "yes" for *this*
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
                    if self.sight_ready:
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
                        # `plans/brain-layer/plan.md` D4's "confirm the
                        # survivor" branch -- committing acts on the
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
            # `[[BL-B174]]` D2: what would have been "say again" goes to
            # the brain's pick first.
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
        """`[[BL-B171]]` -- the reply to an open "Scan or report?". `None`
        means the transcript takes the normal path (the question, if any,
        is gone by then)."""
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
            # BL-B157's re-arm, for this question: repeat it, restart the window.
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
        """A step-3 tie between different commands (U2). Too faint to
        trust -> today's path. An I/you tie -> plain "Say again?" (the
        user's "have controls" case). Otherwise ask which one; the new
        question replaces any other open one (one question at a time)."""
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
        """`[[BL-B166]]` -- the repair hold (`plans/bl-b166-command-repair/
        plan.md` Stage 3, "The hold, as the pilot meets it"). Returns the
        lines spoken when this transcript was the hold's business, `None`
        to let it take the ordinary path.

        While a hold is open, in this order: expired -> dropped silently
        (Q3); "say again" -> the ordinary path, whose `_handle_say_again`
        repeats the ask and restarts the window (E9); a reply that fills
        the asked part -> merged, and acted on through the ordinary bands
        once complete (E3, E11) or asked again for what is left (E8);
        "disregard"/"never mind"/bare "cancel" -> dropped, and nothing
        else is cancelled (U4); any other command or "Petrovich, ..." ->
        dropped, that transcript handled normally (Q1, Q2); the same
        command half-heard again -> both attempts merged; anything else
        -> asked again, up to `REPAIR_MAX_ASKS` (U2).

        With no hold open, a half-heard command opens one (holdable) or
        gets "Say again <part>." (short, Q5); a never-guess command keeps
        today's "Say again?" (E7)."""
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
            # carries is kept or acted on; ask again (E8, review round 1-2).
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
            # `correlation_id` (plan Stage 3: "F10/typed-console dispatch
            # paths pass no correlation id, unchanged behaviour") -- the
            # brain-layer free-text path this disposition is heading
            # towards gets its own instrumentation pass once it exists
            # (plan "Second-Order Effect"), not folded in here. `addressed`
            # is passed explicitly (`plans/brain-tool-calls/plan.md` D4) --
            # this is always the only disposition it can be `True` for,
            # since `command_matcher.match_transcript` forces `verb_
            # anchored=False` on a wake-prefixed utterance.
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
            # `[[BL-B157]]` D3 -- `self._pending_confirmation` was just
            # constructed three lines above, in this same function: an
            # unambiguous snapshot for a later "say again" to re-arm.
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
        weights can be tuned from the REPL without a redeploy (`plans/
        watch-reporting/plan.md` Decision 2b-iii: "exercisable from the
        `!voice` harness and the typed console before any redeploy").
        Narrower than the real parsers on purpose -- a dev aid, not a
        second production implementation."""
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
        arguments, exactly the shape Stage 3's real `GET /transcripts/poll`
        will eventually deliver, so a developer can drive the full
        act/confirm/say-again pipeline from the REPL without audio, a
        running adapter, or DCS.

        `!voice <token|-> <match_ratio> <confidence> <verb_anchored:0|1>
        <ambiguous:0|1> <transcript...>` -- `-` for `token` means "no
        match" (`None`). `<transcript...>` accepts an **optional trailing
        degrees argument** (`plans/voice-command-completeness/plan.md`
        Stage 3, decision 3 item 6, now populating `slots["bearing_
        degrees"]` -- `plans/watch-reporting/plan.md` Decision 2b-i): if
        the transcript's last word is a bare integer, it is peeled off and
        the remaining words are the transcript, mirroring `MatchResult.
        slots`'s real shape (a parsed value attached to, but distinct from,
        the transcript text) without adding a new fixed positional argument
        that would break every existing `!voice` invocation. `!voice
        scan_bearing_deg 1.0 1.0 1 0 scan bearing three two zero 320` sets
        `slots={"bearing_degrees": 320}`; a transcript with no trailing
        integer (every pre-existing test/harness use) is unaffected."""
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
        """`addressed` (`plans/brain-tool-calls/plan.md` D4) decides which
        of three things this utterance becomes: an *addressed* one always
        becomes a brain turn (`_start_brain_turn`) regardless of what
        `parse_utterance` makes of it -- its result still runs, but only
        as a `partial_parse` hint for the brain, never acted on directly
        (Stage 1 still routes that turn through the BR-1 decider; Stage 2
        onward is the tool loop). An *unaddressed* one keeps today's
        behaviour when `parse_utterance` resolves it (`"handled"`, E1);
        when it does not, U1's deterministic degrade
        (`_handle_unaddressed_miss`) answers without ever calling the
        brain -- superseding the implicit second escalation route
        `plans/inbound-speech/plan.md` Decision 4 REVISED AGAIN left open
        for exactly this case."""
        parse = parse_utterance(self.store, transcript, now_sim)
        if not addressed and parse.disposition == "handled":
            # `plans/binocular-optic/plan.md` D4, narrowed by `plans/
            # sortie-2026-09-26-fixes/decisions.md` Decision 2: the player
            # asking for something *that was understood* is itself
            # evidence Petrovich's current optic activity matters less
            # than what was just asked -- unconditional across surfaces,
            # not a per-command special case, but only once there is
            # something to prefer over the current look. This is the one
            # point both `handle_line` (typed free text) and voice's
            # "fallthrough" disposition (which itself calls `handle_line`
            # -- see `_act_on_voice_decision`) pass through, so counting
            # here covers both without double-counting `handle_command`'s
            # own call for the token-dispatch surface.
            self._note_player_command()
            # A recognised free-text command ends silence too (`plans/
            # silence-command/plan.md`) -- the grammar resolved an actual
            # intent here, which is a real command, not the stray speech
            # an unresolved utterance represents. `handle_command`'s own
            # "silence" branch is the only place this reset is skipped,
            # and this path can never reach it: `parse_utterance`'s
            # grammar has no `silence` intent, so this branch is never
            # how silence itself begins.
            self.silenced = False
            return self._act(parse, now_sim)
        if not addressed:
            return self._handle_unaddressed_miss(parse, now_sim, pick)
        return self._start_brain_turn(transcript, parse, now_sim)

    def _handle_unaddressed_miss(
        self, parse: PartialParse, now_sim: float, pick: PickRequest | None = None
    ) -> list[str]:
        """U1 (`plans/brain-tool-calls/plan.md`, user decision
        2026-11-01, verbatim: *"1,2,4 - as recommended"*): speech with no
        wake word that neither the phrasebook nor `parse_utterance`'s
        grammar could place is answered deterministically, never by a
        model call -- "which one?" over the candidates the grammar
        itself already found, otherwise "say again". Follows A4 (the
        pilot picks fast or slow by how he speaks) and A10 (avoid
        unnecessary model calls).

        **Revised for voice by `[[BL-B174]]`** (user, 2026-12-18, answer 1:
        verb-lost garbles act too): a voice clip that carries step-4
        candidates goes to the brain's template pick instead of "say again"."""
        candidates = parse.referenced_contact_candidates
        if len(candidates) >= 2:
            return [render_disambiguation(candidates).text]
        if pick is not None:
            return self._start_pick(pick, now_sim)
        return [render_say_again().text]

    def _start_brain_turn(
        self, transcript: str, parse: PartialParse, now_sim: float
    ) -> list[str]:
        """D4: an addressed utterance always becomes a brain turn.
        Supersedes every older turn first, unconditionally and silently
        (D3: brain-layer itself only ever holds one job in flight) --
        including when this one turns out unavailable, since a turn
        nothing will ever answer is exactly the case that should not be
        left outstanding either. `available()` false speaks "Unable, no
        brain." (A6) immediately, with no escalation at all."""
        popped = self._pop_all_brain_turns()
        self._drop_positional_replies_for_turns(popped)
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
        # D4's header refs: every recently-mentioned contact is offered
        # from the first round, same as a tool observation's own
        # handles. A single header contact gets the same no-evidence
        # trust a bare "it"/"that" pronoun already gets on the voice path
        # (`belief.referent.resolve_referent` asks for no evidence
        # either) -- see `_header_contact_refs`'s own docstring. But once
        # the header offers **two or more** genuine candidates with equal
        # trust, the pronoun analogy no longer holds (the pronoun path
        # never has a "which one did it pick" question to ask evidence
        # of) -- reviewer fix, `plans/brain-tool-calls/review.md`: push
        # the set into `candidate_sets` too, so D3's ambiguity-evidence
        # rule applies the same verbatim-`because` check a tool-returned
        # multi-candidate pick already gets.
        turn.offered.update(cid for cid, _ in header_refs)
        if len(header_refs) >= 2:
            turn.candidate_sets.append(header_refs)
        self._brain_turns[utterance.id] = turn
        # `plans/brain-tool-calls/plan.md` D1/D2/D5: every addressed turn
        # is the tool-loop mode, round 0, no steps yet, the full
        # query-tool surface, and (Stage 3) the command allowlist.
        handle_player_utterance(
            self.store,
            utterance,
            self.brain_client,
            self.enrichment,
            mode="addressed",
            tools=BRAIN_TOOL_SPECS,
            commands=BRAIN_COMMAND_SPECS,
            round=0,
            steps=(),
            recent_contacts=header_refs,
        )
        return []

    def _header_contact_refs(self, now_sim: float) -> tuple[tuple[str, str], ...]:
        """D4's "header refs" (plan Affected Modules) -- every contact in
        `_referent_memory`'s short window (`[[BL-B102]]`'s "recently
        mentioned", `belief.referent.REFERENT_WINDOW_S`), newest mention
        per id winning, each resolved to the same plain-text summary
        `belief.tool_api._find_contact_adapter` already builds for a
        tool observation's own candidates (class/certainty/clock/range/
        landmark text, **never a raw x/z** -- D2's rule, same cap as a
        tool's own list, `BRAIN_TOOL_LIST_CAP`). This is what makes
        "Petrovich, where is it?" and "which one's the BMP?" answerable
        without a tool call at all -- both are header-seeded acceptance-
        set cases (Stage 0's fixture), and both need only this turn's
        header, no `find_contact` round.

        Group mentions are not offered here (they have no single
        `describe_contact` summary of their own, and no acceptance-set
        case needs one yet) -- a scoping choice, not an oversight."""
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
            refs.append((contact_id, str(result["summary"])))
        return tuple(refs)

    def _post_tool_continuation(self, utterance_id: str, turn: BrainTurn) -> None:
        """D1: brain-layer is stateless across rounds -- each continuation
        is a fresh `POST /escalate` with the same `utterance_id`, this
        turn's updated `round`, and its full `steps` record so far (not
        just the newest one). Reuses `handle_player_utterance` rather than
        building a second `EscalationPayload` constructor; the
        `PlayerUtterance` rebuilt here is a wire convenience, not a new
        utterance -- `transcript_confidence`/`source` are not read again
        past the turn's first round.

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
            commands=BRAIN_COMMAND_SPECS,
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
            # `[[BL-B102]]` -- `handle_line`'s/`_handle_brain_reply`'s own
            # tail `_print` call is what actually records this; only a
            # *successful* readback plants a mention (a "no such contact"
            # line above must not plant a referent for an id that does not
            # resolve, the same rule every other failure line follows).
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
        """Prints each line to `output` (unchanged) and, when
        `speech_client` is configured, pushes the same
        line to the TTS audio pipeline
        (`AudioAdapterClient.push_speech`, `POST /speak` -- BL-10 first
        slice, `plans/tts-voice-output/plan.md`) -- the single funnel
        point every path that produces spoken text (`handle_line`,
        `drain_events`) already goes through, so that sink needs no
        separate "what to push and when" logic to write or desync from
        what's printed. The push is wrapped in its own
        `try/except`: a failed push must not
        raise and must not stop the remaining lines in this batch from being
        printed/pushed/spoken.

        `bypass_gate` is threaded straight through as `push_speech`'s
        `urgent` argument -- the aircraft-layer's `AudioPlaybackSender`
        is what actually preempts routine playback for it. Originally
        True only for an injected urgent call (`plans/
        overlay-speech-callouts/plan.md`'s resolved decision, Decision
        3/4: "no new signal invented"); `[[BL-17]]` D19/U22 added a
        second source, `handle_command`'s own flight-rule dispatch
        branches -- a flight-category rule's readback while he has
        controls, confirmed as a real behaviour change (U22), reusing
        this same mechanism rather than inventing a second "skip the
        queue without killing what's playing" path.

        `now_sim` (`plans/callout-scheduling/plan.md`) is needed for
        exactly one thing here: when `bypass_gate` is True, this call is an
        urgent line that just pre-empted whatever the scheduler thought was
        in flight (`AudioPlaybackSender.interrupt`, on the real audio path,
        clears the routine queue and kills in-flight playback) --
        `self.scheduler.note_urgent` resets `busy_until_sim` to the urgent
        line's own duration so the scheduler does not keep believing a
        routine line the audio layer has already destroyed is still
        playing. An urgent call is always exactly one line
        (`_handle_inject_urgent`'s only caller of this path), but this
        loops over `lines` rather than assuming that, so it degrades
        correctly if that ever changes.

        **`self.silenced` gates `speech_client` only** (`plans/
        silence-command/plan.md`, user direction 2026-10-04) -- `output`
        is untouched by it, since the use case is
        audio specifically ("during radio traffic", "near a friendly
        airbase"); the crew-text surface keeps working. The gate
        applies regardless of `bypass_gate`: an injected urgent call is
        suppressed exactly like a routine line while silenced -- this
        project's own chosen reading of "absolute silence," not an
        oversight (see `CrewConsole.silenced`'s own field docstring for
        the tradeoff the user was shown before choosing it).
        `speech_log_sink` and the scheduler bookkeeping
        (`note_urgent`/`note_reply`) below are **not** gated either: they
        record what Petrovich *decided* to say, independent of whether it
        was actually voiced, which is exactly the "suppressed, not
        deferred" behaviour `silenced`'s own docstring describes -- the
        scheduler keeps pacing choices as if each chosen line had been
        spoken, so nothing backs up to be dumped once silence ends.

        `attack_run_fields` (Stage 5, `plans/attack-run/plan.md`) is
        threaded straight through to `speech_log_sink` for every line in
        this call -- meaningful only for `drain_attack_run`'s own
        always-one-line call, `None` for every other caller.

        `correlation_id` (Stage 3, `plans/voice-latency-instrumentation/
        plan.md`) identifies which command/transcript produced this line --
        `None` for F10/typed dispatch and every push-lane line (callouts,
        attack-run guidance), which have no voice origin to correlate
        against. The `speech_client.push_speech` call below is wrapped in
        its own `time.monotonic()` bracket regardless of whether
        `correlation_id` is set, since the duration is useful on its own;
        `push_sent_wall`/`push_acked_wall` are ordinary wall-clock, kept for
        ordering/context only (this process and audio-adapter are not
        assumed to share a clock) -- `push_duration_s`, derived from the
        monotonic bracket, is the trustworthy number. All three stay `None`
        when nothing was pushed (`speech_client` unset, or `self.silenced`).

        `mentions` (`[[BL-B102]]`) records *this* call's subject(s) into
        `self._referent_memory` once per call, not once per line -- every
        line in `lines` is one logical reply/line-batch about the same
        subject(s). Recorded only when `lines` is non-empty: a call that
        ends up speaking nothing (an empty deferred-readback tail call,
        the common case once `_speak_or_defer` has already queued the
        real one) must not plant a referent for a line nobody heard.

        **`[[BL-B106]]` (Decisions 1/2): when `speech_worker` is
        configured, the push moves off whichever thread calls this
        method.** `self.speech_worker.enqueue(...)` returns immediately;
        the worker thread does the timed `push_speech` call and the
        connection-reporter bookkeeping that used to happen right here,
        and deposits a result `CrewConsole.drain_speech_results` later
        drains **on the poll thread** to call `speech_log_sink` with the
        real timings -- not here, because that sink's own closure
        (`body._speech_log_sink`) reads poll-thread-owned state live and
        is only safe to call from that thread (see that function's own
        docstring). `self.silenced` still gates whether anything is
        enqueued at all, exactly as it gates `speech_client` in the
        fallback branch below -- a silenced line is never queued, so it
        falls through to this method's own synchronous `speech_log_sink`
        call with `push_sent_wall`/`push_acked_wall`/`push_duration_s`
        all `None`, the same row shape the fallback path already produces
        for a silenced line. Without `speech_worker` configured, this
        method's speech branch is the pre-existing synchronous
        `speech_client.push_speech` call below, byte-for-byte
        unchanged.

        **`[[BL-B157]]`'s `last_message` recording.** `record_as_last_
        message` (default `True`) lets a caller mark its own call as not
        eligible -- `_handle_say_again` passes `False` on every branch,
        since "say again" is a *read* of `self.last_message`, never a
        write to it (plan Design section: this is what keeps "Unable,
        silence."/"Unable, nothing to repeat." from clobbering the real
        content behind them, and keeps a chain of several consecutive
        "say again"s idempotent). `confirm`, when set, is the
        `PendingConfirmation` this message *was* (the confirm band's own
        question, or the OBSERV-off confirm flow's), captured once here
        so a later "say again" can re-arm it (`_handle_say_again`'s own
        docstring) -- `None` for every ordinary line.

        **Recording is gated the same way the speech push itself is**
        (`not self.silenced`, or `override_silence` for the one line that
        uses it): a line `_print` never actually handed to speech was
        never heard, and must never become what a later "say again"
        repeats (player expectation E7, `plans/say-again-repeat/
        alignment.md`). `override_silence` exists for exactly one caller,
        `_handle_say_again`'s own "Unable, silence." line -- the
        project's "absolute silence" invariant above gains this one
        stated exception (amended 2026-12-12: the pilot's direct answer
        to his own "say again" is spoken even while silenced; silence
        itself stays on, and `record_as_last_message=False` on that same
        call keeps the exception from also overwriting the real content
        behind it). Do not generalise `override_silence` to any other
        call site without the same review this one exception had."""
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
            if self.speech_worker is not None:
                if not self.silenced or override_silence:
                    self.speech_worker.enqueue(
                        line, bypass_gate, correlation_id, attack_run_fields
                    )
                    deferred_to_worker = True
            elif self.speech_client is not None and (
                not self.silenced or override_silence
            ):
                push_sent_wall = time.time()
                t0 = time.monotonic()
                try:
                    self.speech_client.push_speech(
                        line, urgent=bypass_gate, correlation_id=correlation_id
                    )
                except AudioAdapterError as exc:
                    # BL-B96 Stage 4: audio-adapter unreachable is now the
                    # default-path case (speech is unconditional), not a
                    # rare opt-in failure -- report through the shared
                    # reporter (warn-once-on-transition) instead of a full
                    # traceback on every push, which would flood the log
                    # the moment a sortie starts before audio-adapter does.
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
                        correlation_id,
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
                # `plans/voice-command-completeness/plan.md` Decision 2 --
                # every reply (a readback or a report) claims the channel
                # for its own spoken duration, fixing a real latent defect:
                # every command readback has been unbudgeted since readbacks
                # existed, so a routine callout could queue immediately
                # behind one. `note_reply` extends (`max`), never preempts,
                # so a scheduler-drained callout line (already accounted
                # for by `CalloutScheduler.tick` itself) calling this again
                # is a harmless no-op, not a double-charge.
                self.scheduler.note_reply(now_sim, line)
