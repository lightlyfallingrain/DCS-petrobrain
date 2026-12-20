"""`OutgoingSpeech`, body-written templates, and `route_event` -- the
outbound speech Petrovich's body writes itself.

**Three templated classes**: command readbacks (`render_readback`),
contact reports (`render_contact_report`, single-contact only -- see the
"No contact clustering" note below), and urgent reactive calls
(`route_event` given an `UrgentCall`). All three are final text body
itself writes; no brain is ever consulted for them.

**`route_event` is the outbound routing gate.** It checks whether the thing
it was given is an urgent call *before* anything else: an `UrgentCall`
speaks immediately, pre-empting, with no cooldown/relevance/ack machinery
touched at all (urgent calls are exempt from cooldown, relevance scoring
and already-mentioned suppression, and pre-empt speech in progress).
Anything else is a `belief.events.Event` drained from `ContactStore`'s
queue -- rendered through a per-kind template if one exists, and
auto-acknowledged (`belief.tools.acknowledge_event`) the moment it is
spoken, since body has already produced final text for it and it must not
resurface through a brain's later `poll_events`/`list_events` call.

**Why `UrgentCall`, not a `bypass_gate` field on `belief.events.Event`.**
`Event` has no such field, and adding one to a shared, already-large
dataclass for one caller would also mean grafting a new value onto
`EventKind`'s closed literal, since no existing kind means "urgent call."
`UrgentCall` is a small, separate type instead: `route_event` accepts
`Event | UrgentCall` and dispatches on which one it got. No real
threat-detection channel produces one yet (missile launch, tracer), so
`UrgentCall` is only ever constructed by `belief.crew_console`'s
`!inject-urgent` test-harness command, never by `ContactStore.tick`.

**Which lifecycle kinds get a template.** `CONTACT_DETECTED`/
`CONTACT_REACQUIRED` render the full positional-callout format
(`_contact_report_text`, shared with `render_contact_report`) with **no id
spoken** -- the pilot cannot track `CONTACT_<n>` ids by ear, so speaking
one is net noise, not help (the id still exists internally and on
typed/console surfaces -- `watch <id>`, `status <id>`, the debug console --
this only governs what is *spoken*). `CONTACT_LOST` gets **no template at
all** -- `_render_lifecycle_text` returns `None` for it: there is no
current position to report, and a bare "lost" callout with nothing else
to say is not worth interrupting the pilot for.
`CONTACT_CLASSIFICATION_CHANGED` gets its own position-bearing
identification line, built from the contact's *current*
`facts["classification"]` via the same `_unit_type_display` helper
`_contact_report_text` uses -- not the raw `event.classification` enum
string. `CONTACT_ATTENTION_CHANGED` deliberately gets **no** template --
`route_event` returns `None` for it and does not acknowledge it -- because
every attention change the crew would care about either already got a
readback (the player's own `watch`/`ignore`/... command) or is an
area-driven change that is not narrated proactively; narrating one means
adding a template here, not changing this module's structure.

**No contact clustering in `render_contact_report` itself.** It reports one
contact at a time; `belief.callouts.render_group_report` builds a group
line from several contacts' `facts`, at *speech time*, without this module
gaining any notion of a persisted group. See that function's own docstring
and `belief.callouts`' module docstring for the full "report space, not
world space" argument -- grouping is a view over several `describe_contact`
results, not a new belief-state entity, and not a reuse of `perception.
clustering`'s optical-resolvability question.

**Contact report format.**
`"<unit type>[, <clock> o'clock, <range band>][ <landmark phrase>]."`
-- built by the shared, id-less `_contact_report_text` helper from
`facts["classification"]`/`facts["relative_now"]`/`facts["semantic"]`
directly rather than reusing `belief.tools._contact_summary` (which stays
certainty/recency-phrased for the console debug tool). `_unit_type_display`
reads the classification lattice's level+value straight off
`facts["classification"]` -- `"ground"`/`"contact"` at the
presence/unknown levels, `_OP_CLASS_DISPLAY`'s human word for a
`class`-level `OP_*` bucket, the value verbatim at `type` level (an
already-human reporting name/type string); all words lowercase, with
acronyms kept as acronyms. Clock/range are omitted entirely (not
"unknown") when `relative_now` is absent -- the same absent-not-null
convention `tools.py` itself uses. Range is spoken as a band word
(`_format_range_km`), never a figure. The landmark phrase comes from the
highest-confidence `belief.enrichment.SemanticFact` among
`facts["semantic"]` (omitted when absent/empty), rendered through
`_landmark_speech_text`: the feature's generic word ("a village"/"in the
town"/"a road"/"a river"), never a proper name and never a distance figure
(user's rule, `docs/acceptance/2026-10-20-sortie-feedback.md` F7).
`SemanticFact.text`/`feature_id` themselves, in `enrichment.py`, keep the
full name for the console/debug/mission-memory paths; this is a
display-only post-process scoped to this module.

**No coalition token from the sim.** Reading `LoGetWorldObjects`'s real
coalition into `Contact` would break the no-omniscience invariant
`percept.py` enforces, and a placeholder on every callout ("UNKNOWN
truck") is noise, not information. Side is spoken only from Petrovich's
own IFF belief (`facts["iff"]`, `_iff_lead`).

**The count clause.** A contact whose `Contact.cardinality` holds a plural
interval speaks a hedged quantity word ahead of the unit type --
`"several contacts, ..."`, `"handful trucks, ..."` -- a bare stem with no
article or connector (radio brevity), never an exact number unless the
contact is attended and its count exact (`_cardinality_phrase`).
**Grammar is polished only where it is obviously wrong, not where it is
merely imperfect** (user: *"Petrovich is Russian, we don't expect perfect
grammar. Value/effort is low on fine tuning grammar beyond obvious
mistakes."*). Slightly-off English is **in character** for a
Soviet-trained weapons operator speaking a second language, so
`"couple armor"` (a mass noun taking a count phrase) and `"three T-72"`
(an unpluralised type designation) are left as they are, deliberately.
The line worth fixing is the one a listener hears as a *defect* rather
than an accent. Do not add pluralisation rules, article handling, or
agreement logic here without a reason beyond tidiness; that cost buys
nothing this character needs.

A singular contact (or one with no cardinality fact at all) is
unaffected by construction (`_contact_report_text`'s guard).
`render_contact_report`, `_render_lifecycle_text`'s `CONTACT_DETECTED`/
`CONTACT_REACQUIRED` branches, and `render_watch_nearest_readback` all
gain the clause, since all three call `_contact_report_text` directly.
`CONTACT_CLASSIFICATION_CHANGED` does **not** -- it builds its own line
from `_unit_type_display`, not through `_contact_report_text`, so an
identification callout never volunteers unrequested count chatter.

**TTS respelling** (`_TTS_TOKEN_RESPELL`/`_respell_for_tts`) is a small,
explicit per-token table, deliberately **not** a blanket rule -- see the
table's own comment. The `enrichment.NEAR_FACT_RADIUS_M`-gated
"on {label}"/"next to {label}" short-range wording passes through
`_landmark_speech_text` unchanged (no distance figure at all, by
construction)."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from belief.attention import (
    _SECTOR_CENTER_DEG,
    SECTORS,
    Attention,
    Sector,
    effective_attention,
)
from belief.cardinality import CardinalityBelief
from belief.classification import (
    AIR_DEFENSE_OP_CLASSES,
    ClassificationBelief,
    SpecificityLevel,
    parent_class_of,
)
from belief.contacts import Contact, ContactStore
from belief.enrichment import CLOCK_BUCKET_DEG, EnrichmentContext, relative_geometry
from belief.events import (
    CONTACT_ABSENT,
    CONTACT_BURNING_SEEN,
    CONTACT_CARDINALITY_CHANGED,
    CONTACT_CLASSIFICATION_CHANGED,
    CONTACT_DETECTED,
    CONTACT_ENGAGEMENT_CHANGED,
    CONTACT_FIRING_SEEN,
    CONTACT_LOST,
    CONTACT_MOTION_CHANGED,
    CONTACT_RANGE_CROSSED,
    CONTACT_REACQUIRED,
    CONTACT_RELOCATED,
    Event,
)
from belief.group_view import CollapseDepth, CollapseNode, collapse_members
from belief.groups import Group
from belief.position_belief import Covariance2D, PositionEstimate
from belief.range_bands import CLOSE_RANGE_M, FAR_RANGE_M, VERY_CLOSE_RANGE_M, band_word
from belief.threat import envelope_for
from belief.tools import (
    ContactResult,
    acknowledge_event,
    describe_contact,
    describe_our_position,
)
from belief.utterance import ReferenceCandidate
from perception.geometry import GeoPosition, angular_delta_deg
from perception.source import OwnshipState

Template = Literal[
    "readback", "contact_report", "lifecycle_event", "threat_reaction", "attack_run"
]
Urgency = Literal["normal", "critical"]


@dataclass(frozen=True, slots=True)
class OutgoingSpeech:
    """One outgoing utterance -- `author` is always `"body_template"` here
    (brain-written speech is not produced by this module).

    `content_signature` is the substance of `text` with any purely
    positional clause (clock/range) stripped out -- `None` for every
    template that does not need the distinction (every caller then falls
    back to comparing `text` itself). Only `render_group_disclosure` sets
    it: a group's own re-disclosure trigger must fire on a *content*
    change (a new member, a firmed-up classification, a changed threat
    lead), never on range/clock alone -- the user's rule, from flying away
    from an already-fully-reported group while it re-spoke its entire
    composition every ~500 m of opening range: *"that's still constant
    reports that add no value... repeating the whole group composition
    every time adds noise."* Comparing `text` itself cannot do that, since
    clock/range is baked into `text` and changes on almost every tick a
    group is being closed on or opened from."""

    text: str
    template: Template
    bypass_gate: bool = False
    urgency: Urgency = "normal"
    author: Literal["body_template"] = "body_template"
    in_reply_to: str | None = None
    content_signature: str | None = None


@dataclass(frozen=True, slots=True)
class UrgentCall:
    """A manually-injected reactive urgent call -- see module docstring's
    "Why `UrgentCall`" note. `contact_id` is carried for logging/context
    only; `route_event` never looks the contact up for this path (an urgent
    call must speak even if body's own contact record is stale, gone, or
    was never associated with a specific contact at all -- "missile launch"
    is a threat-geometry event, not necessarily a per-contact one)."""

    contact_id: str
    text: str


#: Readback phrasing per attention level -- the worked example
#: ("watch C17" -> "Watching C17.") for `"watch"`; the other three levels
#: follow the same fixed-phrasing convention.
_READBACK_TEMPLATES: dict[Attention, str] = {
    "watch": "Watching {id}.",
    "priority": "Prioritizing {id}.",
    "ignore": "Ignoring {id}.",
    "normal": "No longer watching {id}.",
}


def render_readback(attention_level: Attention, contact_id: str) -> OutgoingSpeech:
    """A command readback -- confirmation, fast and identical every time
    never brain-worded."""
    text = _READBACK_TEMPLATES[attention_level].format(id=contact_id)
    return OutgoingSpeech(text=text, template="readback")


def render_point_readback(where_label: str) -> OutgoingSpeech:
    """`look <where>`'s own readback, a short acknowledgement naming the
    place -- `"Two o'clock."`/`"North."`, deliberately not `render_
    scan_readback`'s `"Scanning <where>."` wording: `look` is its own
    verb, not a `scan` synonym, so echoing `scan`'s own phrasing back would
    misname which command just ran. `where_label` is capitalized the same
    way `render_clear` capitalizes its own direction label -- `crew_
    console.py` owns picking the label, this function only formats it."""
    capitalized = where_label[:1].upper() + where_label[1:]
    return OutgoingSpeech(text=f"{capitalized}.", template="readback")


def render_scan_readback(sector_label: str) -> OutgoingSpeech:
    """The F10 "Scan" family's readback -- fixed phrasing, mirroring
    `render_readback`'s "fast and identical every time" posture rather than
    `render_watch_nearest_readback`'s contact-derived one, since a scan has
    no contact to describe yet. `sector_label` is a plain human phrase for
    the sector scanned (`"ahead"`, `"to the left"`, `"north"`, ...) --
    `crew_console.py` owns the token -> label mapping, this function only
    formats it."""
    return OutgoingSpeech(text=f"Scanning {sector_label}.", template="readback")


#: Radio brevity: English articles carry no information in a report and cost
#: speaking time (user's rule). `"scanning to the left"` becomes
#: `"scanning left"`, `"a couple of contacts"` becomes `"couple contacts"`.
#: This is a register, not a style preference -- it is how crews actually
#: talk on an intercom, and every word costs a slice of a channel one person
#: can occupy at a time.


def render_cancel_readback(what_was_cancelled: str | None) -> OutgoingSpeech:
    """The F10 "Cancel Task" readback. `what_was_cancelled` is a plain human
    phrase for the cancelled task (`"the scan to the left"`, `"the scan
    north"`), or `None` when the task's shape yields no better description
    than "whatever you last asked for".

    **Speaks no task id** -- the same rule this module applies to contacts
    (see `_contact_report_text`'s "no id spoken anywhere"). A pilot cannot
    track `TASK_<n>` any better than `CONTACT_<n>` by ear, and the id
    exists for the console and the task store, not for the crew.
    `crew_console.py` owns the task -> phrase mapping, this function only
    formats it."""
    if what_was_cancelled is None:
        return OutgoingSpeech(text="Copy, stopping.", template="readback")
    return OutgoingSpeech(text=f"Copy, stop {what_was_cancelled}.", template="readback")


def render_say_again() -> OutgoingSpeech:
    """Spoken when a voice transcript falls below
    `belief.voice_commands.CONFIRM_FLOOR`, or was a verb-anchored command
    attempt that resolved to nothing (an unmatched phrase, or an illegal
    bearing `audio_adapter.command_matcher` detected). Fixed phrasing, no
    caller-supplied description -- there is nothing coherent to describe
    yet at this confidence. **Not the same signal as silence**: a clip the
    adapter's own signal-level gate rejected never reaches this far and
    produces no speech at all -- this is only for speech that was heard
    and not understood."""
    return OutgoingSpeech(text="Say again?", template="readback")


# No `render_stop_acknowledged` here, deliberately: an acknowledgement of
# `stop_talking` would have to go out over the same channel it is
# interrupting, so asking Petrovich to stop talking would make him talk
# once more. `stop_talking` is the one dispatched token with **no readback
# at all** (`crew_console.CrewConsole._handle_stop_talking`'s own docstring)
# -- every render_* function in this module remains "templated,
# body-written" speech for a token that *does* speak; this is the
# deliberate, stated exception, not an omission.


def render_silence_ack() -> OutgoingSpeech:
    """`silence`'s one spoken acknowledgement (user's rule: one short
    spoken acknowledgement, then quiet -- on a speech-only setup it is the
    pilot's only confirmation the command landed). Fixed, one word,
    deliberately echoing the pilot's own request rather than a generic
    "Copy" -- `crew_console.CrewConsole._handle_silence` speaks this line
    *before* setting `self.silenced`, not after, so nothing is suppressed
    yet when it goes out.

    **Not a `stop_talking` acknowledgement.** That one cannot exist (see
    the comment above) because it would have to go out over the very
    channel it was interrupting. `silence` has no such paradox: the mute
    is not yet in effect at the moment this is spoken, so there is nothing
    for this line to contradict."""
    return OutgoingSpeech(text="Quiet.", template="readback")


#: The greeting echo -- the pilot's own word, not the sim clock (user's
#: rule). Keys match `crew_console._GREETING_TIMES_OF_DAY` exactly; that
#: set is this dict's own validity check on the caller side.
_GREETING_TEMPLATES: dict[str, str] = {
    "morning": "Good morning, commander.",
    "day": "Good day, commander.",
    "evening": "Good evening, commander.",
    "night": "Good night, commander.",
}


def render_radio_check() -> OutgoingSpeech:
    """The reply to "radio check": "Loud and clear." Fixed phrasing, no
    caller-supplied description: unlike `render_unable`'s closed-reason
    set, there is exactly one thing this command ever means."""
    return OutgoingSpeech(text="Loud and clear.", template="readback")


def render_greeting(time_of_day: str) -> OutgoingSpeech:
    """The reply to "good morning/day/evening/night Petrovich": "Good
    morning/day/evening/night, commander." `time_of_day` is expected to be
    one of `_GREETING_TEMPLATES`'s four keys (the caller,
    `crew_console.CrewConsole._handle_greeting`, validates it first); an
    unrecognised value degrades to a plain "Good day, commander." rather
    than raising, the same defensive posture `render_unable` already takes
    for an unrecognised reason."""
    return OutgoingSpeech(
        text=_GREETING_TEMPLATES.get(time_of_day, _GREETING_TEMPLATES["day"]),
        template="readback",
    )


def render_confirm_request(description: str) -> OutgoingSpeech:
    """The confirm-band interrogative readback:
    `render_confirm_request("scan left")` -> `"Scan left, confirm?"`.
    `description` is a plain human phrase for the best-matching candidate
    command -- `belief.voice_commands`/`belief.crew_console` own picking it
    (from the matched token, or from the best of two ambiguous
    candidates), this function only formats it, mirroring
    `render_scan_readback`'s division of labour."""
    capitalized = description[:1].upper() + description[1:] if description else ""
    return OutgoingSpeech(text=f"{capitalized}, confirm?", template="readback")


#: The closed set of unable reasons, spoken plainly -- `speech.py` owns the
#: wording (the model classifies against a closed set; it never writes what
#: Petrovich says), the decider only ever names the reason token.
_UNABLE_TEMPLATES: dict[str, str] = {
    "NO_SUCH_COMMAND": "Unable, no such command.",
    "NO_MATCH": "Unable, I don't see it.",
    "NO_LINE_OF_SIGHT": "Unable, no line of sight.",
    # `step` -- the ungrouped-target and end-of-ordering cases. Closed
    # tokens, like every other `render_unable` reason, rather than free
    # text -- see this dict's own "reason -> spoken text" contract above.
    "NO_GROUP_MEMBERS": "Unable, no other units in the group.",
    "LAST_IN_ORDER": "Unable, that's the last one.",
    # A look command (`watch`/`scan`/`follow`) while `CrewConsole.on_ground`
    # is set. Heard and understood, not doable -- the "unable" half of the
    # project's "say again" vs "unable" distinction, not "say again".
    "ON_GROUND": "Unable, on the ground.",
    # "target boresight" scanned the HUD box and found
    # nothing (or "engage boresight" with nothing known there): heard
    # and understood, nothing there to do it to.
    "BORESIGHT_CLEAR": "Unable, nothing on the nose.",
    # "Observ on" requested before the guidance-unit power-up sequence has
    # finished. Heard and understood, not doable yet -- the "unable" half
    # of the project's "say again" vs "unable" distinction, same shape as
    # `ON_GROUND` above.
    "GUIDANCE_NOT_READY": "Unable, guidance unit not ready.",
    # `look <where>` issued while an attack run is engaged -- the sight is
    # already committed to the run's own target and nothing a `look` could
    # ask for would be allowed to displace it (`optic_policy._apply_
    # guidance`'s own sight-ceiling re-check would override it the very
    # next poll regardless). Heard and understood, not doable right now --
    # the "unable" half of the project's "say again" vs "unable"
    # distinction, same shape as `ON_GROUND`/`GUIDANCE_NOT_READY` above.
    "ATTACK_RUN_ENGAGED": "Unable, attack run.",
    # A pronoun ("it"/"that") with nothing to point at: the referent window
    # expired, or nothing has been mentioned at all since the last mission
    # (re)start. Heard and understood, not resolvable -- the "unable" half
    # of the project's "say again" vs "unable" distinction, same shape as
    # `ON_GROUND`/`GUIDANCE_NOT_READY`.
    "NO_REFERENT": "Unable, no contact.",
    # The brain seam's own reasons. `NO_BRAIN` fires the instant an
    # addressed utterance is heard with no brain behind it
    # (`BrainClient.available()` false); the other four cover tool-loop
    # final-answer/command degradation and share this one closed
    # vocabulary. Wording is a first try, pending flight.
    "NO_BRAIN": "Unable, no brain.",
    "NO_ANSWER": "Unable, no answer.",
    "NO_PLACE": "Unable, don't know that place.",
    "CANNOT_ANSWER": "Unable, don't know.",
    "FIXED_COMMAND_ONLY": "Unable, fixed command only.",
    # Pilot's own words: the exhausted mode-cycle bound ("mode_blocked",
    # heading/altitude/speed) and the HVRT-translate hover precondition
    # both answer this exact phrase.
    "NO_WORLD_MODEL": "no world-model connection configured",
    "NO_TASK_STORE": "no task store configured",
    "NOT_READY": "Unable, not ready.",
    # `[[BL-17]]` -- every `"flight_control*"` category gate's own `UNABLE`
    # reason (`not state.has_controls`).
    # `"HANDS_BUSY"` is declared ahead of use -- a naked-eye/hands-busy
    # category's own gate -- so that category needs no `speech.py` change
    # of its own.
    "NOT_FLYING": "Unable, not flying.",
    "HANDS_BUSY": "Unable, hands busy.",
    # Every 9K113-family command token (`observ_on`/`observ_off`/`point`/
    # `launch`, and `engage`'s `weapon == "missiles"` branch) answers this
    # bare reply when `seat != "copilot"` (user's rule: just "unable") -- a
    # reason-less entry, same shape as `NOTHING_TO_REPEAT` above.
    "PILOT_SEAT": "Unable.",
    # The one closed reason reached from two places: `turn_continuous` with
    # no degrees heard while Petrovich flies through the AI overlay (no
    # "continuous turn" concept there), and `release_controls` ("I have
    # controls") said in the overlay, which does not give the stick back
    # there and is not remembered.
    "AI_OVERLAY": "Unable, AI overlay.",
    # The `briefing` rule's own fixed reply ("Petrovich, briefing" ->
    # "unable" until the walk-through exists), true whether or not a
    # reading currently exists -- distinct from `UNABLE_BRIEFING_LINE`
    # (`belief.crew_console`), which is the *proactive* one-shot line
    # spoken when a cold-start briefing attempt itself fails.
    "NO_BRIEFING_YET": "Unable, no briefing yet.",
    # `mark.target()` with nothing currently selected. Heard and
    # understood, not doable -- the "unable" half of the project's "say
    # again" vs "unable" distinction.
    "NO_SUCH_CONTACT": "Unable, no target selected.",
    # An offset mark (`mark.from_mark`) that computes a point outside the
    # loaded theatre's built region, and a snail reference with no
    # in-bounds `(zone, band)` candidate, both collapse onto this one
    # wording.
    "OFF_MAP": "Unable, not on this map.",
    "NOT_ON_MAP": "Unable, not on this map.",
    # A waypoint number not in the list.
    "NO_SUCH_WAYPOINT": "Unable, no such waypoint.",
    # "Say again" while silenced: spoken aloud despite silence -- the one
    # stated exception, see `belief.crew_console`'s module docstring.
    # Distinct wording from the bare "Unable." below so the pilot knows
    # *why* nothing more came back.
    "SILENCED": "Unable, silence.",
    # "Say again" before anything has ever been printed this mission. Same
    # text the unrecognised-reason fallback below already produces;
    # declared explicitly so the reason-to-wording mapping for this command
    # is self-documenting rather than relying on the fallback.
    "NOTHING_TO_REPEAT": "Unable.",
}


def render_unable(reason: str) -> OutgoingSpeech:
    """Spoken "unable, `<reason>`" -- one of the closed tokens the code (or, where
    genuine judgement remains, the decider) named. An unrecognised
    `reason` (defensive -- `StubDecider` never emits one) still speaks a
    plain "unable" rather than raising, the same degrade-rather-than-crash
    posture `belief.crew_console`'s other optional-input paths already
    take."""
    return OutgoingSpeech(
        text=_UNABLE_TEMPLATES.get(reason, "Unable."), template="readback"
    )


def render_lost_contact() -> OutgoingSpeech:
    """Spoken "lost him" when a brain reply names (or, for `ASK`,
    narrows to zero) a contact that is no longer in the store by the time
    the reply is drained. Not silence: the pilot asked for something and
    deserves to know why nothing happened."""
    return OutgoingSpeech(text="Lost him.", template="readback")


def render_target_readback(facts: dict[str, object]) -> OutgoingSpeech:
    """`select target`/`step`'s shared readback -- `"Target, armour, 2
    o'clock."`: unit type plus clock only, deliberately **no range** here
    -- range is spoken once, by `engage`'s own readback, never beyond the
    initial report. Reuses `_unit_type_display` exactly as every other
    readback in this module does."""
    classification = facts.get("classification")
    value = classification.get("value") if isinstance(classification, dict) else None
    level = classification.get("level") if isinstance(classification, dict) else None
    parts = [_unit_type_display(value, level)]
    relative_now = facts.get("relative_now")
    if isinstance(relative_now, dict):
        clock = relative_now.get("clock_position")
        if isinstance(clock, int):
            parts.append(f"{clock} o'clock")
    return OutgoingSpeech(text=f"Target, {', '.join(parts)}.", template="readback")


#: The distance word for one offered group, from the report bands; "mid
#: distance" is the user's own word (*"group 2, ZSU, mid distance"*).
def _choice_distance_word(facts: Mapping[str, object]) -> str | None:
    relative_now = facts.get("relative_now")
    if not isinstance(relative_now, dict):
        return None
    range_m = relative_now.get("range_m")
    if not isinstance(range_m, float):
        return None
    if range_m < CLOSE_RANGE_M:
        return "near"
    if range_m < FAR_RANGE_M:
        return "mid distance"
    return "far"


def render_target_choice(options: Sequence[Mapping[str, object]]) -> OutgoingSpeech:
    """*"Which one? Group 1, ZSU-23-4, mid distance. Group 2, trucks,
    near."*: each offered group named by the unit that would be selected
    in it, in number order."""
    parts = ["Which one?"]
    for number, facts in enumerate(options, start=1):
        classification = facts.get("classification")
        value = (
            classification.get("value") if isinstance(classification, dict) else None
        )
        level = (
            classification.get("level") if isinstance(classification, dict) else None
        )
        words = [f"Group {number}", _unit_type_display(value, level)]
        distance = _choice_distance_word(facts)
        if distance is not None:
            words.append(distance)
        parts.append(", ".join(words) + ".")
    return OutgoingSpeech(text=" ".join(parts), template="readback")


def render_engage_readback(facts: dict[str, object]) -> OutgoingSpeech:
    """`engage`'s own readback -- `"Attack run, armour, 2 o'clock,
    close."`, **range spoken exactly once, here**, never beyond the
    initial report (`render_target_readback`'s own sibling note). A
    terrain acquisition fragment is appended when available, exactly as
    `_contact_report_text` appends one -- not reused directly, since that
    helper also carries a count clause and a `", moving"` tail this
    readback does not call for; duplicating the two lines this function
    actually needs is cheaper than threading unwanted branches through a
    shared helper. The terrain fragment is **acquisition only** and
    `render_alignment` never repeats it past `"Lined up."` -- that
    boundary is this function's whole job, not something the two share."""
    classification = facts.get("classification")
    value = classification.get("value") if isinstance(classification, dict) else None
    level = classification.get("level") if isinstance(classification, dict) else None
    parts = [_unit_type_display(value, level)]
    relative_now = facts.get("relative_now")
    if isinstance(relative_now, dict):
        clock = relative_now.get("clock_position")
        if isinstance(clock, int):
            parts.append(f"{clock} o'clock")
        range_m = relative_now.get("range_m")
        if isinstance(range_m, float):
            parts.append(_format_range_km(range_m))
    text = f"Attack run, {', '.join(parts)}."
    terrain_qualifier = facts.get("terrain_qualifier")
    if isinstance(terrain_qualifier, str):
        text = f"{text[:-1]}, {terrain_qualifier}."
    else:
        semantic = facts.get("semantic")
        if isinstance(semantic, list) and semantic:
            best = max(semantic, key=lambda fact: fact["confidence"])
            text = f"{text[:-1]}, {_landmark_speech_text(best)}."
    return OutgoingSpeech(text=text, template="attack_run")


def render_attack_run_off() -> OutgoingSpeech:
    """`disengage`/`stop attack`/`abort` -- ends the run's phase only; the
    standing selection (and its own readback vocabulary) is untouched:
    stop the run, keep the watch."""
    return OutgoingSpeech(text="Attack run off.", template="attack_run")


def render_observ_on_wait() -> OutgoingSpeech:
    """`engage ... missiles`'s own OBSERV-up line (`[[BL-B67]]`: he brings
    OBSERV up, arms, selects a loaded pylon) -- spoken once, on the poll
    an ATGM run starts with OBSERV not already on
    (`belief.crew_console.drain_atgm_engage`'s own `observ_is_on` check,
    not this function: no line at all when it is already on, since
    turning on an already-on switch has nothing to announce)."""
    return OutgoingSpeech(text="Observ on, wait.", template="attack_run")


def render_range_state(*, in_range: bool) -> OutgoingSpeech:
    """The ATGM run's per-run range call (user's rule: per run, but only
    if out of range first; if the run starts in range, say nothing) --
    `belief.atgm_run._maybe_range_call` is the only caller, and only ever
    reaches here once for "Out of range." and once for "In range.", never
    twice for either in the same run (its own docstring has the latch
    bookkeeping)."""
    return OutgoingSpeech(
        text="In range." if in_range else "Out of range.", template="attack_run"
    )


#: Display word for each missile family (`belief.atgm_run.family_of`'s
#: own two keys) -- capitalised, the word a pilot would actually use.
_ATGM_FAMILY_DISPLAY: Final[Mapping[str, str]] = {
    "shturm": "Shturm",
    "ataka": "Ataka",
}


def render_atgm_launch(family: str | None, seconds: int | None) -> OutgoingSpeech:
    """The ATGM run's launch line (`S_EVENT_SHOT` + the weapon object is
    what triggers this). `family`/`seconds` are **both-or-neither**:
    `belief.atgm_run._render_launch_line` passes `None` for both the
    moment either the family or the believed range is unknown -- no
    invented number: never guess a flight time for a missile family this
    code cannot name, and never name a family with no time to go with it.
    `"Missile."` is the fallback either way, and `seconds == 1` speaks the
    singular ("1 second."), not "1 seconds.\""""
    if family is None or seconds is None:
        return OutgoingSpeech(text="Missile.", template="attack_run")
    label = _ATGM_FAMILY_DISPLAY.get(family, family.capitalize())
    unit = "second" if seconds == 1 else "seconds"
    return OutgoingSpeech(text=f"{label}, {seconds} {unit}.", template="attack_run")


def render_impact() -> OutgoingSpeech:
    """*"Impact."* -- the ATGM run's own tracked missile reporting gone,
    spoken only on the confirmed-gone path; `belief.atgm_run`'s backstop
    exit (after 25 s, leave the flight silently) never reaches this
    function at all."""
    return OutgoingSpeech(text="Impact.", template="attack_run")


def render_no_more_missiles() -> OutgoingSpeech:
    """*"No more missiles."* -- no ATGM loaded, at run start or once the
    last loaded station empties mid-run. The run itself does not end:
    Petrovich keeps tracking so a guns/rockets attack can follow (user:
    *"keep tracking for guns/rockets"*)."""
    return OutgoingSpeech(text="No more missiles.", template="attack_run")


def render_tracking() -> OutgoingSpeech:
    """*"Tracking."* -- the locked contact has just been resolved through
    the 9K113 sight itself during an engaged ATGM run (user: *"Say
    'tracking' when on target."*). `belief.crew_console.drain_sight_lock_
    tracking` is the only caller, and only on the False->True edge of
    "seen through the sight" -- never every poll it stays seen, and spoken
    again only after a later loss and re-acquisition."""
    return OutgoingSpeech(text="Tracking.", template="attack_run")


#: One row of an alignment word table: `(threshold_deg, positive_phrase,
#: negative_phrase)`, descending by `threshold_deg` -- the table's own
#: last (smallest) row is the axis's gate, not a separate concept.
#: `belief.attack_run` declares the actual tables (`AZIMUTH_WORD_TABLE`/
#: `ELEVATION_WORD_TABLE`) and passes them in here as data, rather than
#: this module importing them, so that `belief.attack_run` can import
#: `render_alignment` below without a circular import.
_AlignmentWordRow = tuple[float, str, str]

#: All twelve clock hours, spoken as words -- `_CLOCK_REPORT_LABELS`
#: (`crew_console.py`) only carries the nine *forward* hours (the
#: no-omniscience rule for routine reporting), but an attack-run target
#: the pilot has already selected can legitimately sit anywhere around
#: the nose as the aircraft manoeuvres, so this table is not narrowed the
#: same way.
_ALIGNMENT_CLOCK_WORDS: dict[int, str] = {
    1: "One",
    2: "Two",
    3: "Three",
    4: "Four",
    5: "Five",
    6: "Six",
    7: "Seven",
    8: "Eight",
    9: "Nine",
    10: "Ten",
    11: "Eleven",
    12: "Twelve",
}


def _alignment_phrase_for(
    signed_error_deg: float, table: tuple[_AlignmentWordRow, ...]
) -> str | None:
    """The first (largest) threshold in `table` that `signed_error_deg`'s
    magnitude exceeds, descending order -- `None` means the error is at or
    below the table's own last (smallest) threshold, i.e. inside that
    axis's gate. Shared by both axes' `render_alignment` calls below --
    `test_attack_run.py` asserts both go through this one helper, not two
    independently-maintained branches."""
    abs_error_deg = abs(signed_error_deg)
    for threshold_deg, positive_phrase, negative_phrase in table:
        if abs_error_deg > threshold_deg:
            return positive_phrase if signed_error_deg > 0 else negative_phrase
    return None


def _alignment_clock_hour(azimuth_deg: float) -> int:
    """`azimuth_deg` (signed, `0` = nose, positive = right) reduced to a
    1-12 clock hour, mirroring `belief.enrichment._clock_position`'s own
    formula over a `[0, 360)` relative bearing."""
    hour = round((azimuth_deg % 360.0) / CLOCK_BUCKET_DEG) % 12
    return 12 if hour == 0 else hour


def alignment_clock_hour(azimuth_deg: float) -> int | None:
    """The clock hour `render_alignment` would speak for `azimuth_deg`, or
    `None` when it is inside the 12 o'clock sector (the qualitative
    register applies instead) -- exported so `belief.attack_run.decide`
    can track `AttackRunState.last_spoken_clock_hour` against the *same*
    sector test `render_alignment`/`alignment_phrase` use internally,
    rather than a second one risking disagreement at the boundary."""
    outside_sector_deg = CLOCK_BUCKET_DEG / 2.0
    if abs(azimuth_deg) <= outside_sector_deg:
        return None
    return _alignment_clock_hour(azimuth_deg)


def alignment_phrase(
    azimuth_deg: float,
    elevation_deg: float,
    *,
    azimuth_table: tuple[_AlignmentWordRow, ...],
    elevation_table: tuple[_AlignmentWordRow, ...],
) -> str:
    """The bare guidance phrase -- lowercase, no terminal punctuation, no
    qualifier -- `"come left"` / `"lined up"` / `"three o'clock"`.
    `render_alignment` wraps this for the ordinary tick; `belief.
    attack_run.decide` also calls it directly to compose the "losing
    sight"/"regaining sight" transition sentences, which do not fit this
    module's plain qualifier-suffix shape.

    Outside the 12 o'clock sector (`alignment_clock_hour` returning a real
    hour) speaks the clock hour; inside it, the qualitative word tables,
    and `"lined up"` once both axes clear their own gate (the table's own
    last row)."""
    clock = alignment_clock_hour(azimuth_deg)
    if clock is not None:
        return f"{_ALIGNMENT_CLOCK_WORDS[clock]} o'clock".lower()
    azimuth_phrase = _alignment_phrase_for(azimuth_deg, azimuth_table)
    elevation_phrase = _alignment_phrase_for(elevation_deg, elevation_table)
    if azimuth_phrase is None and elevation_phrase is None:
        return "lined up"
    phrases = [phrase for phrase in (azimuth_phrase, elevation_phrase) if phrase]
    return ", ".join(phrases)


def render_alignment(
    azimuth_deg: float,
    elevation_deg: float,
    *,
    azimuth_table: tuple[_AlignmentWordRow, ...],
    elevation_table: tuple[_AlignmentWordRow, ...],
    qualifier: str | None = None,
    announce_twelve: bool = False,
) -> OutgoingSpeech:
    """The ongoing attack-run guidance utterance, built from
    `alignment_phrase` (the change-driven cadence is the caller's job, not
    this function's -- this renders one tick's state, it does not remember
    the last one).

    `azimuth_table`/`elevation_table` are supplied by the caller
    (`attack_run.decide`), not read from a tier-keyed lookup here --
    tier 1 passes `attack_run.AZIMUTH_WORD_TABLE`/`ELEVATION_WORD_TABLE`,
    tier 2 passes `attack_run.TIER2_AZIMUTH_WORD_TABLE` and the *same*
    `ELEVATION_WORD_TABLE` (its one row carries no large/small split
    either way).

    **`qualifier` is appended verbatim, caller-chosen rather than
    tier-driven** -- a leading `", "` is the caller's responsibility (e.g.
    `", obstructed"`), so this function stays ignorant of why a qualifier
    was or was not supplied. `None` (the ordinary tier-1 case, and
    tier-2's own `"unknown"`-cause fail-open case) speaks the bare phrase.
    The "too far" register's own transition sentences do **not** go
    through this parameter -- `belief.attack_run.decide` composes those
    directly from `alignment_phrase` instead, since their shape (an
    appended what/where/age clause, or an `"Eyes on, "` prefix) is not a
    suffix.

    **`announce_twelve` prefixes `"Twelve o'clock, "`** -- the ordering
    the user asked for (the announcement precedes the qualitative
    guidance), and it changes `text`, so `attack_run._should_emit`'s veto
    emits it with no special case."""
    text = alignment_phrase(
        azimuth_deg,
        elevation_deg,
        azimuth_table=azimuth_table,
        elevation_table=elevation_table,
    )
    if qualifier is not None:
        text = f"{text}{qualifier}"
    if announce_twelve:
        return OutgoingSpeech(text=f"Twelve o'clock, {text}.", template="attack_run")
    return OutgoingSpeech(text=f"{text[0].upper()}{text[1:]}.", template="attack_run")


def render_attack_run_lost_sight(
    phrase: str, what: str, where: str | None, ago_s: float
) -> OutgoingSpeech:
    """The "losing sight" transition -- spoken once, the moment the
    attack-run target's cause becomes `"too_far"` after a resolved
    (tier-1) look: the full remembered-sighting claim, `"<phrase> <what>
    <where>, last seen <age> ago."` -- the user's own template. `phrase`
    is `alignment_phrase`'s bare guidance word; `belief.attack_run.decide`
    tracks whether this has already been spoken for the current too-far
    episode (`AttackRunState.last_spoken_unresolved`), this function has
    no memory of its own.

    `where` is `None` when `belief.attack_run.decide` judges that it would
    restate `phrase` verbatim -- `phrase` outside the 12 o'clock sector is
    itself a clock-hour phrase, so a `<where>` clause there would speak
    the same position twice, once worded and once as a bare digit. This
    function only omits the clause on `None`; it is never the one
    deciding when that applies."""
    age = _attack_run_last_seen_phrase(ago_s)
    capitalized_phrase = f"{phrase[0].upper()}{phrase[1:]}"
    if where is None:
        sentence = f"{capitalized_phrase} {what}, last seen {age} ago"
    else:
        sentence = f"{capitalized_phrase} {what} {where}, last seen {age} ago"
    return OutgoingSpeech(text=f"{sentence}.", template="attack_run")


def render_attack_run_regained_sight(phrase: str) -> OutgoingSpeech:
    """The "regaining sight" transition -- `"Eyes on, <phrase>."`, spoken
    once on the not-sighted -> sighted (tier-2 -> tier-1) transition,
    symmetric with `render_attack_run_lost_sight`/`render_attack_run_
    behind_terrain`."""
    return OutgoingSpeech(text=f"Eyes on, {phrase}.", template="attack_run")


def render_attack_run_behind_terrain(phrase: str) -> OutgoingSpeech:
    """Spoken "Behind the ridge, <phrase>." on the sighted -> `cause ==
    "obstructed"` edge, symmetric with `render_attack_run_regained_sight`.
    "Ridge" is a fixed word for any terrain-blocked LOS, not a
    terrain-type classification (user's rule: ridge, hill, any terrain ->
    "ridge")."""
    return OutgoingSpeech(text=f"Behind the ridge, {phrase}.", template="attack_run")


def render_no_target() -> OutgoingSpeech:
    """ "No target." -- the "where is it?" answer when no `attack_target`
    task is standing (no selection, or the selection was dropped). The
    pilot's own wording: *"if no target ... then say 'No target'"* -- not
    one of `_UNABLE_TEMPLATES`' entries, since the command was heard and
    understood; there is simply nothing to report on (this project's
    "say again" vs "unable" distinction does not cover this case either
    -- it is its own, third kind of reply)."""
    return OutgoingSpeech(text="No target.", template="readback")


def render_stand_by() -> OutgoingSpeech:
    """Spoken once, deterministically by body (no model involvement), when
    a brain reply has not landed within `belief.crew_console.STAND_BY_
    AFTER_S` of the escalation that is still outstanding."""
    return OutgoingSpeech(text="Stand by.", template="readback")


def render_disambiguation(candidates: Sequence[ReferenceCandidate]) -> OutgoingSpeech:
    """The A/B question -- "which one -- the one by the village, or the
    one on the road?" -- built entirely from `candidates`' own `why`
    strings (`belief.tools.find_contact`'s summaries), never from a
    model-written sentence. No id is spoken (this module's "no id spoken
    anywhere" convention, see `_contact_report_text`'s docstring).

    Caps at the first three candidates for the spoken phrase -- more than
    that is unreadable as a spoken list and the question only exists to
    narrow, not enumerate, every survivor; the full candidate list is
    still what `belief.crew_console` revalidates the pilot's answer
    against, this function only decides what gets *said*."""
    phrases = [candidate.why for candidate in candidates[:3]]
    if not phrases:
        return OutgoingSpeech(text="Which one?", template="readback")
    if len(phrases) == 1:
        joined = phrases[0]
    else:
        joined = ", or ".join(phrases)
    return OutgoingSpeech(text=f"Which one -- {joined}?", template="readback")


def render_clear(direction_label: str | None) -> OutgoingSpeech:
    """The `report_*` family's empty answer (user's rule):
    `"Clear."` for `report_all`, `"<direction>, clear."` for a directional
    family with nothing in it (`"Three o'clock, clear."`, `"North,
    clear."`). `direction_label` is a plain, lowercase human phrase for the
    direction asked about (`"three o'clock"`, `"north"`) -- `None` for
    `report_all`, which names no direction at all. `crew_console.py` owns
    picking the label (the token -> label mapping is command-vocabulary
    territory, this function only formats and capitalizes it), mirroring
    `render_confirm_request`'s own division of labour.

    **Not used when the direction cannot be seen at all** -- see
    `render_no_view` for the rear-hemisphere carve-out this function must
    never paper over."""
    if direction_label is None:
        return OutgoingSpeech(text="Clear.", template="contact_report")
    capitalized = direction_label[:1].upper() + direction_label[1:]
    return OutgoingSpeech(text=f"{capitalized}, clear.", template="contact_report")


def render_no_view(direction_label: str) -> OutgoingSpeech:
    """The rear-hemisphere carve-out `render_clear` must never speak: a
    direction Petrovich cannot see at all is not "clear" -- answering
    "clear" would claim a look the cockpit mask (`perception.cockpit_
    mask`'s `rear_cutoff_deg`) makes physically impossible, the
    no-omniscience invariant inverted (asserting absence from nothing,
    rather than inventing presence from nothing). `direction_label` is
    lowercase and spoken mid-sentence, unlike `render_clear`'s
    sentence-initial capitalized one -- `"Can't see north."`, not `"Can't
    see North."`; `crew_console.py` owns picking the label, same division
    of labour as `render_clear`."""
    return OutgoingSpeech(
        text=f"Can't see {direction_label}.", template="contact_report"
    )


#: The "nothing seen" wording for a `nothing_seen(scope)` answer final --
#: always this, never "confirmed empty": the same no-omniscience posture
#: `render_clear`'s own docstring states for the `report_*` family --
#: Petrovich not having seen something is not a claim that there is
#: nothing there.
def render_nothing_seen() -> OutgoingSpeech:
    return OutgoingSpeech(text="Nothing seen.", template="readback")


def render_our_position_answer(enrichment: EnrichmentContext) -> OutgoingSpeech:
    """The `our_position` answer final -- `belief.tools.
    describe_our_position`'s own one-line summary (heading, altitude, the
    highest-confidence nearby semantic fact), already free of any raw
    coordinate (that function's own docstring)."""
    result = describe_our_position(enrichment)
    return OutgoingSpeech(text=str(result["summary"]), template="readback")


#: The freshness phrase, spoken only when a `contacts` answer names a
#: contact that is not currently `"observed"` -- the model-facing tool
#: observation already carries this certainty (`belief.tools.
#: _contact_phrasing_hints`), but the answer is rendered fresh at speech
#: time from *current* belief, not from the turn's own snapshot, so this
#: is computed here rather than threaded through.
def _freshness_phrase(facts: dict[str, object], now_sim: float) -> str | None:
    if facts.get("certainty") == "observed":
        return None
    last_seen_ago_s = facts.get("last_seen_ago_s")
    if not isinstance(last_seen_ago_s, (int, float)):
        return "not seen recently"
    minutes = int(last_seen_ago_s // 60)
    if minutes < 1:
        return "not seen recently"
    unit = "minute" if minutes == 1 else "minutes"
    return f"not seen for {minutes} {unit}"


def render_contact_answer(
    store: ContactStore,
    contact_id: str,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> OutgoingSpeech | None:
    """The `contacts(refs)` answer final, one contact: `render_contact_
    report`'s own line, plus the freshness phrase above when the contact
    is not currently observed. `None` if `contact_id` no longer exists --
    the caller (`belief.crew_console`) is what turns that into "lost
    him" (revalidation at speech time)."""
    result = describe_contact(store, contact_id, now_sim, enrichment)
    if result is None:
        return None
    speech = render_contact_report(store, contact_id, now_sim, enrichment)
    assert speech is not None  # `describe_contact` above already found it
    freshness = _freshness_phrase(result["facts"], now_sim)
    if freshness is None:
        return speech
    return OutgoingSpeech(
        text=f"{speech.text} {freshness.capitalize()}.", template="readback"
    )


def render_memory_entry(
    entry: dict[str, object], ownship: OwnshipState
) -> OutgoingSpeech:
    """The `memory(refs)` answer final, one entry: `"Your mark one,
    6 o'clock, 4 km, by Gemerek."` -- reuses `relative_geometry`'s own
    clock/range derivation (the same one `_contact_report_text` reads via
    `facts["relative_now"]`), computed fresh against `ownship`'s *current*
    position rather than the position the entry was written at. `entry`
    is `mission_memory.query.entry_to_dict`'s shape -- no raw `x`/`z` is
    spoken, only the bearing/range this function derives from them and
    the entry's own frozen `landmark` phrase, never a coordinate."""
    payload = entry.get("payload")
    kind = entry.get("kind")
    if kind == "mark" and isinstance(payload, dict):
        index = payload.get("index")
        label = payload.get("label")
        subject = f"Your mark {index}" if isinstance(index, int) else "Your mark"
        if isinstance(label, str) and label:
            subject += f", {label}"
    else:
        subject = str(kind) if kind else "that entry"
    parts = [subject]
    pos = entry.get("pos")
    if isinstance(pos, dict):
        x, z = pos.get("x"), pos.get("z")
        if isinstance(x, (int, float)) and isinstance(z, (int, float)):
            geometry = relative_geometry(
                ownship, GeoPosition(x=float(x), z=float(z), alt_m=0.0)
            )
            clock_position = geometry["clock_position"]
            range_m_value = geometry["range_m"]
            assert isinstance(range_m_value, float)
            parts.append(f"{clock_position} o'clock")
            parts.append(_format_range_km(range_m_value))
        landmark = pos.get("landmark")
        if isinstance(landmark, str) and landmark:
            parts.append(f"by {landmark}")
    if entry.get("struck_by") is not None:
        parts.append("struck")
    return OutgoingSpeech(text=", ".join(parts) + ".", template="readback")


def render_report(group_texts: list[str], truncated: bool) -> OutgoingSpeech:
    """Joins a report's per-group texts (`crew_console.CrewConsole.
    _handle_report`'s own `_contact_report_text`/`render_group_report`
    calls, one full sentence each, already ending in a period) into the
    **one** utterance a report is always spoken as -- one utterance, not
    one line per group: never having more than one thing in flight is what
    prevents a speech backlog, and a report that pushed several lines
    through `_print` in a loop would reintroduce exactly that. `truncated`
    appends `" And more."` when the caller capped the group count
    (`REPORT_MAX_GROUPS`) below the number of groups that actually
    matched."""
    text = " ".join(group_texts)
    if truncated:
        text += " And more."
    return OutgoingSpeech(text=text, template="contact_report")


#: The slotted query's answer length budget, in words.
#:
#: **Derived from the answer the user chose, not guessed.** Two mock
#: answers to *"describe 2 o'clock near"* were put side by side -- **A**
#: enumerating every group, **B** summarising and deferring -- and he took
#: B: *"B. I can also look myself, so a summary is good, I then know where
#: and what to look for."* This is mock B's own length, rounded up, which
#: through `callouts.speech_duration_s` (`MIN_UTTERANCE_S + words /
#: SPEECH_RATE_WPS`) is about 10.6 s of talking.
#:
#: **It is calibrated against a mock read on the ground, not against a
#: flight.** Ten seconds is a long time in a hover, so this may need
#: roughly halving to ~13 words, which still carries count, direction and
#: band. A later tuner lowering it is contradicting a mock, not a
#: measurement -- which is exactly why the **drop order is specified** in
#: `render_report_summary` rather than left to wherever a formatter
#: happens to truncate.
REPORT_SUMMARY_MAX_WORDS: Final[int] = 25


def _summary_op_class(facts: dict[str, object]) -> str | None:
    """The `OP_*` bucket `facts`' believed classification resolves to, or
    `None` when the claim has not resolved that far (presence/unknown, or
    the object model's default bucket).

    **Goes through `classification.parent_class_of`, not `object_model.
    profile_for`.** The two are not interchangeable here and the
    difference is measured: `profile_for` keyword-matches *type* names, so
    `profile_for("BMP-2")` is `OP_ARMORED` but `profile_for("OP_ARMORED")`
    and `profile_for("OP_SRSAM")` both fall through to the default bucket.
    A `class`-level belief holds the `OP_*` value itself, so the lattice
    walk is the only lookup that resolves both forms -- and it is the one
    `crew_console.descriptor_verdict` already uses, so the summary's
    classes and the filter's classes agree by construction.

    It also returns `None` for every unresolved value on its own
    (`"ground"`, `"unknown"`, `"OP_GROUPSOMETHING"`), which is why there
    is no separate lattice-level check: "has not resolved to a bucket" and
    "is the default bucket" are the same answer to a summary."""
    classification = facts.get("classification")
    if not isinstance(classification, dict):
        return None
    value = classification.get("value")
    if not isinstance(value, str) or not value:
        return None
    return parent_class_of(value)


def _spoken_number(value: int) -> str:
    """A number word for TTS, or the numeral above twelve.

    Shares `_SPOKEN_NUMBERS` with `_cardinality_phrase`'s earned-precision
    branch deliberately -- a number word is a number word, and a second
    table would be two places to disagree about "eleven". One is added
    here because a count of exactly one is sayable in a summary ("One
    truck") where `_cardinality_phrase` has nothing to say about it."""
    if value == 1:
        return "one"
    return _SPOKEN_NUMBERS.get(value, str(value))


def _unit_word(count: int) -> str:
    """`"unit"`/`"units"`, agreeing with the number actually spoken.

    **All three of `_summary_count_clause`'s branches go through this, and
    the enumeration is the point.** Every branch can speak "one" -- the
    open-ended *"at least one"* and the midpoint *"about one"* (reachable
    when a `cardinality` interval's `lo` is zero, since the midpoint floors
    at one) as well as the exact total -- so each must inflect. Three noun
    sites is three places to disagree; one is none."""
    return "unit" if count == 1 else "units"


def _summary_count_clause(facts_list: Sequence[dict[str, object]]) -> tuple[str, int]:
    """The summary's leading count clause, **and the number it speaks**.

    The second element is not bookkeeping: `render_report_summary` folds
    a single in-scope class into this clause by substituting the unit
    noun, and the display word it substitutes has to agree with the
    number already spoken here ("One truck", not "One trucks"). Only this
    function knows which of the three branches ran and therefore what
    that number is, so it returns it rather than letting the caller
    re-derive it from the string.

    Sums each in-scope contact's `cardinality` interval, **treating an
    absent `cardinality` key as exactly one**. That is not a fallback: a
    contact with no count claim is still one thing Petrovich believes in,
    and `tools._cardinality_facts` omits the key precisely when the claim
    is the lattice root ("no cardinality claim at all"), which is the
    ordinary case for a single vehicle.

    Three shapes, in descending honesty about what is known: an exact
    total speaks the number; an open-ended one (`hi` is infinite) says
    *"at least"*; anything else hedges with *"about"* on the interval's
    midpoint -- which is where decision 13's own *"About eight units"*
    comes from."""
    total_lo = 0
    total_hi = 0.0
    for facts in facts_list:
        cardinality = facts.get("cardinality")
        lo = 1
        hi = 1.0
        if isinstance(cardinality, dict):
            raw_lo = cardinality.get("lo")
            raw_hi = cardinality.get("hi")
            if isinstance(raw_lo, int):
                lo = raw_lo
            if isinstance(raw_hi, (int, float)):
                hi = float(raw_hi)
        total_lo += lo
        total_hi += hi
    if math.isinf(total_hi):
        return f"at least {_spoken_number(total_lo)} {_unit_word(total_lo)}", total_lo
    if total_lo == total_hi:
        return f"{_spoken_number(total_lo)} {_unit_word(total_lo)}", total_lo
    midpoint = max(1, round((total_lo + total_hi) / 2))
    return f"about {_spoken_number(midpoint)} {_unit_word(midpoint)}", midpoint


#: Clock hour -> signed offset from the nose, 12 o'clock = 0, positive
#: clockwise. What makes a *span* well defined on a circle: sorting hours
#: by this orders them left-to-right across the windscreen, so min..max is
#: the arc the pilot would sweep rather than an arithmetic accident
#: ("eleven through one" is a 2-hour span, not a 10-hour one).
_CLOCK_SIGNED_OFFSET: Final[dict[int, int]] = {
    hour: (hour if hour <= 6 else hour - 12) for hour in range(1, 13)
}


def _summary_clock_clause(facts_list: Sequence[dict[str, object]]) -> str | None:
    """The bearing span -- `"at 2 o'clock"` when every in-scope contact
    shares one hour, `"1 o'clock through 2 o'clock"` otherwise, `None`
    when no contact has a clock position at all.

    **Numerals, not number words**, matching every report line this crew
    already speaks (`_contact_report_text`'s `", {clock_position}
    o'clock"`, `render_group_report`'s composition clause) -- one answer
    sounding different from every other is a worse outcome than diverging
    from a mock's typography."""
    hours: set[int] = set()
    for facts in facts_list:
        relative_now = facts.get("relative_now")
        if not isinstance(relative_now, dict):
            continue
        hour = relative_now.get("clock_position")
        if isinstance(hour, int) and hour in _CLOCK_SIGNED_OFFSET:
            hours.add(hour)
    if not hours:
        return None
    ordered = sorted(hours, key=lambda hour: _CLOCK_SIGNED_OFFSET[hour])
    if len(ordered) == 1:
        return f"at {ordered[0]} o'clock"
    return f"{ordered[0]} o'clock through {ordered[-1]} o'clock"


def _dominant_op_class(facts_list: Sequence[dict[str, object]]) -> str | None:
    """The summary's *mostly* class, or `None` when nothing in scope has
    resolved to one.

    **Weighted by believed unit count, not by contact count**, and the
    difference is not academic: decision 13's own example is one contact
    holding six-to-eight infantry alongside one truck, which by contacts
    is a 1-1 tie and by units is six-to-one. "Mostly" is a claim about
    what the pilot will see, and he sees units.

    **The tie-break is explicit because the obvious implementation is
    not deterministic.** `max(set(op_classes), key=op_classes.count)`
    iterates a set, so a genuine tie resolves by hash order -- it picked a
    different class across runs while this was being written, and since
    the dominant class is suppressed from the air-defence clause, that
    silently decided whether a SAM got named. Ties here break on the class
    name, which is arbitrary but stable and visible."""
    weights: dict[str, int] = {}
    for facts in facts_list:
        op_class = _summary_op_class(facts)
        if op_class is None:
            continue
        units = 1
        cardinality = facts.get("cardinality")
        if isinstance(cardinality, dict):
            lo = cardinality.get("lo")
            if isinstance(lo, int) and lo > 0:
                units = lo
        weights[op_class] = weights.get(op_class, 0) + units
    if not weights:
        return None
    return min(weights.items(), key=lambda item: (-item[1], item[0]))[0]


def _summary_air_defence_clause(
    facts_list: Sequence[dict[str, object]], dominant_op_class: str | None
) -> str | None:
    """Air defence, named individually even when everything else
    aggregates (user's rule: "air defense survives.").

    The reasoning is `_OP_CLASS_DISPLAY`'s own, and it is the project's
    standing test applied to a summary: *the difference between a
    short-range and a long-range SAM is the difference between a threat
    you can fly around and one you cannot*. A summary that renders seven
    infantry and one SAM as "mostly infantry" has failed the pilot it
    exists to serve.

    Skipped when air defence *is* the dominant class, since the
    dominant-class clause has already named it and saying it twice spends
    budget on nothing. Names each distinct tier, because collapsing the
    three to "SAM" is the exact flattening the display table refuses.

    **Membership is tested on `_summary_op_class`**, which resolves a
    *class*-level SAM belief (`"OP_SRSAM"`) as well as a type-level one
    -- precisely the case this clause exists for. See `_summary_op_
    class`'s own note on why the lattice walk and not `object_model.
    profile_for`; `_is_air_defence` resolves through the same helper, so
    the two agree by construction."""
    counts: dict[str, int] = {}
    for facts in facts_list:
        op_class = _summary_op_class(facts)
        if op_class is None or op_class == dominant_op_class:
            continue
        if op_class not in AIR_DEFENSE_OP_CLASSES:
            continue
        counts[op_class] = counts.get(op_class, 0) + 1
    if not counts:
        return None
    # `"and one short range SAM"`, never `"and a ..."`. The indefinite
    # article would have to agree with the following word's sound, and
    # `_OP_CLASS_DISPLAY`'s own vocabulary makes that a real bug rather
    # than a nicety: `"a AAA"` is wrong written, and wrong again spoken,
    # since `_respell_for_tts` turns that word into "triple A". A count
    # word sidesteps the agreement entirely and is the register the rest
    # of this module already speaks in.
    phrases: list[str] = []
    for op_class, count in counts.items():
        if count == 1:
            word = _OP_CLASS_DISPLAY.get(op_class)
            if word:
                phrases.append(f"one {_respell_for_tts(word)}")
            continue
        plural = _OP_CLASS_DISPLAY_PLURAL.get(op_class)
        if plural:
            phrases.append(f"{_spoken_number(count)} {_respell_for_tts(plural)}")
    if not phrases:
        return None
    return "and " + ", ".join(phrases)


def _summary_deferral_clause(facts_list: Sequence[dict[str, object]]) -> str | None:
    """*"Still checking the truck group."* -- **at most one**, for a
    contact `_needs_hedge` judges stale.

    This is the honest half of a summary: a summary can be vague where an
    enumeration would have to either lie or hedge four times (decision
    13's own argument), and the deferral is where the vagueness is
    declared rather than hidden. It is deliberately not emitted when
    *everything* in scope is stale -- the freshness qualifier already
    covers the whole answer then, and deferring to it as well would say
    the same thing twice."""
    stale = [facts for facts in facts_list if _needs_hedge(facts)]
    if not stale or len(stale) == len(facts_list):
        return None
    op_class = _summary_op_class(stale[0])
    if op_class is None:
        return "Still checking one more."
    # The **singular** display word, because `"group"` is already doing
    # the pluralising: decision 13's own wording is *"the truck group"*,
    # and `_OP_CLASS_DISPLAY_PLURAL` would make it "the trucks group".
    word = _OP_CLASS_DISPLAY.get(op_class)
    if not word:
        return "Still checking one more."
    return f"Still checking the {_respell_for_tts(word)} group."


def _needs_hedge(facts: dict[str, object]) -> bool:
    """Whether this contact's report-summary wording should hedge:
    `facts["certainty"] == "estimated"` (never "lost", already dropped from
    report scope by `crew_console.CrewConsole._report_scope`; never
    "observed"/"tracked", stated as fact). The certainty label is itself
    growth-distance-based (`belief.decay.certainty_of`), not a bare
    elapsed-time comparison this module would have to duplicate."""
    return facts.get("certainty") == "estimated"


def _spoken_age_phrase(ago_s: float) -> str:
    """How old a remembered contact is, in the register the user chose:
    *"a couple minutes old"*.

    **Rungs off a rounded minute count, with no named thresholds**, so
    every rung is true at every age inside it -- which is the whole point
    of the marker and the one way it could be worse than silence. Speaking
    *"a couple minutes old"* about a contact seen twenty seconds ago would
    be a fresh false claim dressed as honesty, so the sub-minute and
    one-minute cases get their own words rather than being rounded into
    the user's phrase.

    The `> 2` rung is unreachable from the pull path today -- `_report_
    scope` drops `certainty == "lost"`, so in-scope ages cap at `decay.
    LOST_THRESHOLD_S` (120 s) and `round(120/60)` is 2. It exists so that
    widening that bound produces a longer sentence rather than a wrong
    one."""
    minutes = round(ago_s / 60.0)
    if minutes <= 0:
        return "under a minute old"
    if minutes == 1:
        return "about a minute old"
    if minutes == 2:
        return "a couple minutes old"
    return f"about {_spoken_number(minutes)} minutes old"


def _attack_run_last_seen_phrase(ago_s: float) -> str:
    """`"last seen {phrase} ago"` 's own `{phrase}` -- deliberately **not**
    `_spoken_age_phrase`, which already ends in `"old"` and would double
    up against this caller's own trailing `"ago"` (`"last seen under a
    minute old ago"`). Same coarse-by-intent rungs, worded as a bare
    duration: *"a moment"*, *"a minute"*, *"a couple of minutes"*, *"about
    N minutes"* -- the user's own words (*"rounded to something sensible
    like 'moment' 'minute' 'couple of minutes'"*), because Petrovich is
    saying how stale his last look was, not reading a clock, the same
    instinct that keeps the guidance register qualitative rather than
    numeric."""
    minutes = round(ago_s / 60.0)
    if minutes <= 0:
        return "a moment"
    if minutes == 1:
        return "a minute"
    if minutes == 2:
        return "a couple of minutes"
    return f"about {_spoken_number(minutes)} minutes"


def _summary_air_defence_freshness_clause(
    facts_list: Sequence[dict[str, object]],
) -> str | None:
    """*"The long range SAM is a couple minutes old."* -- the **selective**
    freshness marker, for a stale *air-defence* contact in a scene that is
    not wholly stale.

    **User's rule: "Freshness is spoken only when a stale contact is air
    defence or otherwise decision-relevant; a stale truck passes
    unqualified. Shortest answers, but it means accepting that some stale
    belief is spoken as present tense."** The trade is deliberate: a stale
    truck gets no marker, and that is the accepted cost of the shortest
    answer, not an oversight.

    It exists because `render_report_summary`'s *all*-stale prefix alone
    is not enough: in-scope runs to `decay.LOST_THRESHOLD_S` (120 s) while
    the stale window is one scan cycle (16 s) -- so one contact refreshed
    in the current cycle would strip the qualifier off a two-minute-old
    SAM.

    **Membership is `_summary_op_class` + `AIR_DEFENSE_OP_CLASSES`, the
    same test `_summary_air_defence_clause` and `_is_air_defence` use.** It
    resolves a `class`-level SAM belief (`"OP_LRSAM"`) as well as a
    type-level one, which is the scene this marker exists for.

    **Age is the *oldest* stale air-defence contact's**, never the first
    one found: the hedge must not under-claim, and `get_contacts` order
    is arbitrary.

    Returns `None` when no in-scope air-defence contact is stale. The
    *wholly*-stale case is the caller's to exclude: the `"Last I saw"`
    prefix already covers the whole answer there, and saying both would
    say the same thing twice (`_summary_deferral_clause` declines for the
    same reason)."""
    op_classes: list[str] = []
    oldest_ago_s = 0.0
    for facts in facts_list:
        if not _needs_hedge(facts):
            continue
        op_class = _summary_op_class(facts)
        if op_class is None or op_class not in AIR_DEFENSE_OP_CLASSES:
            continue
        op_classes.append(op_class)
        ago_s = facts.get("last_seen_ago_s")
        if isinstance(ago_s, (int, float)):
            oldest_ago_s = max(oldest_ago_s, float(ago_s))
    if not op_classes:
        return None
    age = _spoken_age_phrase(oldest_ago_s)
    # The subject is named explicitly rather than left as an apposition on
    # the air-defence clause ("..., and one long range SAM, a couple
    # minutes old"), because that clause names *every* air-defence tier in
    # scope -- fresh ones included -- so an apposition would hedge a
    # contact seen a second ago. Naming the subject also means the marker
    # reads correctly in the case where there is no air-defence clause at
    # all to hang off: when air defence is the dominant class the clause
    # is suppressed as a duplicate, and a stale SAM would otherwise be
    # marked nowhere.
    if len(op_classes) == 1:
        word = _OP_CLASS_DISPLAY.get(op_classes[0])
        if word:
            return f"The {_respell_for_tts(word)} is {age}."
    elif len(set(op_classes)) == 1:
        plural = _OP_CLASS_DISPLAY_PLURAL.get(op_classes[0])
        if plural:
            return f"The {_respell_for_tts(plural)} are {age}."
    # Several tiers, or a class with no display word: one collective
    # subject rather than a list, which would cost more budget than the
    # clause that already named the tiers.
    return f"The air defence is {age}."


def render_report_summary(
    facts_list: list[dict[str, object]],
    *,
    band_label: str,
) -> OutgoingSpeech:
    """The slotted query's answer: **one summary utterance whose job is to
    aim the pilot's eyes**.

    *"About eight units, mostly infantry, 1 o'clock through 2 o'clock,
    inside 2 kilometres. Still checking the truck group."*

    The pilot has eyes; the copilot's answer is a **pointer** -- enough to
    aim a look, not a transfer of the picture. His own words: *"B. I can
    also look myself, so a summary is good, I then know where and what to
    look for."* It costs less time to say, which matters in a hover, and
    it degrades gracefully where an enumeration would have to lie or hedge
    four times.

    **Computed from the in-scope facts, never from rendered texts.** That
    is what makes it immune to the leak `crew_console._render_report_
    lines` documents: `render_group_full_disclosure` names a group's full
    roster, so the enumerated answer speaks group-mates a filter
    excluded. Aggregates over the filtered set cannot.

    `band_label` is the caller's, the same division of labour
    `render_clear`/`render_no_view` already follow -- the metre boundaries
    are a command-vocabulary fact (`crew_console._REPORT_BAND_BOUNDS_M`)
    and this function only formats what it is handed.

    **Freshness is spoken, not implied.** When *every* in-scope contact
    `_needs_hedge`s (`certainty == "estimated"`) the whole answer is
    prefixed *"Last I saw, "* -- a remembered contact must be spoken as
    remembered, which is the no-omniscience invariant's grip on a *pull*.
    Note what this is not: it is not a filter. A contact Petrovich
    believes in is reported **qualified**, never withheld, however long
    ago he saw it.

    **In the *mixed* case it is spoken selectively, which is a user
    decision and not an omission.** In-scope runs to `decay.
    LOST_THRESHOLD_S` (120 s) while the hedge boundary can trigger much
    earlier for a fast-moving class, so one contact refreshed in the
    current cycle leaves the rest unqualified by that prefix. User's rule:
    *"Freshness is spoken only when a stale contact is air defence or
    otherwise decision-relevant; a stale truck passes unqualified.
    Shortest answers, but it means accepting that some stale belief is
    spoken as present tense."* So a stale air-defence contact gets
    `_summary_air_defence_freshness_clause`, in the part of the answer the
    budget never drops; a stale truck gets nothing beyond the deferral it
    already had.

    **The drop order when the parts exceed `REPORT_SUMMARY_MAX_WORDS` is
    specified, not incidental**: the deferral clause goes first, then the
    dominant-class clause. Count, direction and band are the pointer, and
    the pointer is the whole product. The air-defence clause survives both
    drops -- the budget absorbs it by dropping the deferral, exactly as
    the user's answer says.

    An empty `facts_list` is a caller error: the empty answer is
    `render_clear`/`render_no_view`, which say different things, and only
    the caller knows which."""
    assert facts_list, "the empty answer is render_clear/render_no_view's"

    count_clause, spoken_count = _summary_count_clause(facts_list)
    dominant_op_class = _dominant_op_class(facts_list)
    classified = [facts for facts in facts_list if _summary_op_class(facts) is not None]
    single_class = dominant_op_class is not None and all(
        _summary_op_class(facts) == dominant_op_class for facts in classified
    )

    # One class in scope folds into the count ("Three armor"); several
    # keep the hedged "mostly", which is the clause the budget drops
    # second. Folding requires *every* in-scope contact to be that class:
    # an unclassified dot alongside three tanks makes "Four armor" a claim
    # Petrovich does not hold, so that scene hedges instead.
    class_clause: str | None = None
    folded_dominant = False
    if dominant_op_class is not None:
        plural = _OP_CLASS_DISPLAY_PLURAL.get(dominant_op_class)
        if single_class and len(classified) == len(facts_list):
            # **The folded word agrees with the number the count clause
            # just spoke**, which is why `_summary_count_clause` hands it
            # back. Six of the ten display classes genuinely inflect --
            # `OP_TRUCK`, the three SAM tiers, `OP_SHIP`, and
            # `OP_GROUPSOMETHING` (whose singular is "group" and plural
            # "contacts", a different word rather than a suffix) -- so a
            # count of one folded through the plural table says "One
            # trucks". The four that do not inflect are the mass nouns
            # and acronyms (`OP_ARMORED`, `OP_INFANTRY`, the two AAA
            # classes), and every fold test written before this used one
            # of them, which is why nothing caught it. Same singular
            # table, same `count == 1` reasoning, as
            # `_summary_air_defence_clause`'s own branch.
            display = (
                _OP_CLASS_DISPLAY.get(dominant_op_class)
                if spoken_count == 1
                else plural
            )
            if display:
                display = _respell_for_tts(display)
                count_clause = count_clause.replace(" units", f" {display}").replace(
                    " unit", f" {display}"
                )
                folded_dominant = True
        elif plural:
            # The hedge stays plural unconditionally: "mostly" is a claim
            # about a mix, which needs at least one unclassified contact
            # alongside the classified ones, so the count is never one.
            class_clause = f"mostly {_respell_for_tts(plural)}"

    clock_clause = _summary_clock_clause(facts_list)
    deferral_clause = _summary_deferral_clause(facts_list)
    all_stale = all(_needs_hedge(facts) for facts in facts_list)
    # Computed once, outside `_assemble`: it does not depend on which
    # candidate the budget settles on, because it is in no candidate's
    # droppable part.
    freshness_clause = (
        None if all_stale else _summary_air_defence_freshness_clause(facts_list)
    )

    def _assemble(with_deferral: bool, with_class: bool) -> str:
        parts = [count_clause]
        names_dominant = with_class and class_clause is not None
        if names_dominant:
            assert class_clause is not None
            parts.append(class_clause)
        if clock_clause is not None:
            parts.append(clock_clause)
        parts.append(band_label)
        # **Recomputed per candidate, not once.** The air-defence clause
        # skips a tier the dominant-class clause has already named -- but
        # that clause is the second thing the budget drops, and dropping
        # it would then leave an air-defence contact named *nowhere*.
        # Measured while writing this: a scene whose modal class was
        # `OP_LRSAM` lost the long-range SAM from the answer entirely,
        # which is precisely the failure Q2 exists to prevent. When the
        # class clause is not in this candidate, nothing is suppressed.
        #
        # `folded_dominant` counts as naming it: when the class folded
        # into the count ("Three short range SAMs") it is inside a clause
        # the budget never drops, so suppressing the duplicate is safe.
        air_defence_clause = _summary_air_defence_clause(
            facts_list,
            dominant_op_class if (names_dominant or folded_dominant) else None,
        )
        if air_defence_clause is not None:
            parts.append(air_defence_clause)
        sentence = ", ".join(parts)
        if all_stale:
            sentence = f"Last I saw, {sentence}"
        else:
            sentence = sentence[:1].upper() + sentence[1:]
        text = f"{sentence}."
        # **Appended in every candidate, which is what makes it
        # non-droppable.** It sits above the deferral deliberately: the
        # deferral is the first thing the budget drops, and the security
        # finding's whole substance is that the only honesty marker in the
        # mixed-staleness scene was the droppable one. Its words *do*
        # count against `REPORT_SUMMARY_MAX_WORDS`, so it buys itself room
        # by pushing the deferral and then the dominant class out -- which
        # is the intended order, not a side effect.
        if freshness_clause is not None:
            text = f"{text} {freshness_clause}"
        if with_deferral and deferral_clause is not None:
            text = f"{text} {deferral_clause}"
        return text

    for with_deferral, with_class in ((True, True), (False, True), (False, False)):
        text = _assemble(with_deferral, with_class)
        if len(text.split()) <= REPORT_SUMMARY_MAX_WORDS:
            break
    # The last candidate (no deferral, no class clause) is spoken even if
    # it still overruns: count, direction and band are the pointer, and a
    # too-long pointer beats no answer. There is deliberately nothing
    # below it to drop -- the budget trims what is explanatory, never what
    # aims a look.
    return OutgoingSpeech(text=text, template="contact_report")


def render_watch_nearest_readback(facts: dict[str, object]) -> OutgoingSpeech:
    """The F10 "Watch Nearest" readback. Unlike a typed `watch <id>`, the
    player named no contact, so the readback identifies it the way a
    contact report does -- `"Watching <contact report>"` via the shared
    `_contact_report_text`, no id spoken (see module docstring's "Contact
    report format" note). `facts` is `belief.tools.describe_contact`'s."""
    return OutgoingSpeech(
        text=f"Watching {_contact_report_text(facts)}", template="readback"
    )


def render_watch_group_readback(count: int) -> OutgoingSpeech:
    """The readback for a `follow`/`watch nearest` resolution that landed
    on a multi-member `belief.groups.Group`. The user's own settled
    framing: tag every member once, statically, at command time -- a unit
    that joins later is not watched, one that leaves stays watched -- so
    the readback has to make that one-time snapshot *audible*, closer to
    "watching four" than "watching that group", or the pilot is surprised
    the first time a late arrival goes unreported.

    Deliberately names only the count, not the group's own composition --
    `render_watch_nearest_readback` already speaks one contact's unit
    type/clock/range for the single-contact case; naming all `count`
    members' types here would make this the longest readback in the
    vocabulary for the one case where the player asked the simplest
    possible thing ("watch that group"). `count` is always >= 2 (the
    caller only reaches this branch for a real multi-member group);
    reuses `_SPOKEN_NUMBERS`' existing ladder (2-12) and its own "many"
    overflow convention (`_group_composition_clause`'s identical fallback)
    for the uncapped watch-count case."""
    spoken = _SPOKEN_NUMBERS.get(count, "many")
    return OutgoingSpeech(text=f"Watching {spoken}.", template="readback")


def render_no_contact(only_clock_label: str | None = None) -> OutgoingSpeech:
    """`follow`'s match-floor failure: "watch nothing and say so" rather
    than watching the least-bad candidate, which would be worse than
    admitting no match -- the pilot would get confident reports about the
    wrong object.

    `only_clock_label`, when given (already formatted, e.g. `"two
    o'clock"`), narrows the wording to `"Nothing at two o'clock."` -- used
    only when the clock was the sole qualifier the pilot gave, since
    naming the one thing he actually said is more informative than the
    generic line. `None` (descriptor or range was also given, or nothing
    was given at all) speaks the generic `"Nothing like that."`."""
    if only_clock_label is not None:
        return OutgoingSpeech(
            text=f"Nothing at {only_clock_label}.", template="contact_report"
        )
    return OutgoingSpeech(text="Nothing like that.", template="contact_report")


#: `class`-level `OP_*` buckets -> a human word, for the contact report's
#: unit-type field. See module docstring's "Contact report format" note.
#:
#: **Exhaustiveness is enforced by a test, not by this comment.**
#: `test_speech.py` derives the set of assigned classes from `object_model`
#: itself and asserts both tables cover it, so a class added to the object
#: model fails a test instead of reaching the audio channel as an internal
#: identifier read aloud (*"... is OP_LRSAM"*).
#:
#: The three SAM tiers are spoken apart rather than collapsed to "SAM"
#: (user's rule): the difference between a short-range and a long-range SAM
#: is the difference between a threat you can fly around and one you
#: cannot, so flattening them discards the most decision-relevant thing in
#: the call.
_OP_CLASS_DISPLAY: Final[dict[str, str]] = {
    "OP_ARMORED": "armor",
    "OP_TRUCK": "truck",
    "OP_INFANTRY": "infantry",
    "OP_SRSAM": "short range SAM",
    "OP_MRSAM": "medium range SAM",
    "OP_LRSAM": "long range SAM",
    "OP_SPAAG": "AAA",
    "OP_ZU23": "AAA",
    "OP_SHIP": "ship",
    # The object model's default class -- "some group of something", which
    # is what an unrecognised DCS type falls back to. It was documented here
    # as unreachable at `class` level; the same sortie disproved that
    # (*"unit at 9 o'clock, very close is OP_GROUPSOMETHING"*), so it gets a
    # sayable word rather than an assertion.
    "OP_GROUPSOMETHING": "group",
}

#: `_OP_CLASS_DISPLAY`'s plural sibling, for `_plural_unit_type_display`. See
#: module docstring's "The count clause" note. `"OP_GROUPSOMETHING"` has an
#: entry: a class-level classification can hold that value, and the
#: exhaustiveness test covers this table too.
_OP_CLASS_DISPLAY_PLURAL: Final[dict[str, str]] = {
    "OP_ARMORED": "armor",  # already a mass noun -- singular form doubles as plural
    "OP_TRUCK": "trucks",
    "OP_INFANTRY": "infantry",  # mass noun
    "OP_SRSAM": "short range SAMs",
    "OP_MRSAM": "medium range SAMs",
    "OP_LRSAM": "long range SAMs",
    "OP_SPAAG": "AAA",  # mass/acronym -- unchanged
    "OP_ZU23": "AAA",
    "OP_SHIP": "ships",
    "OP_GROUPSOMETHING": "contacts",  # "groups" reads as formations, not contacts
}

#: Matches a `belief.enrichment.SemanticFact.text` fragment's trailing
#: distance parenthetical (e.g. the `"(439m)"` in `"near a road (439m)"`).
#: See `_landmark_speech_text`/`_strip_trailing_distance`.
_TRAILING_DISTANCE_RE: Final = re.compile(r"\((\d+)m\)$")

#: `_landmark_speech_text`'s leading-preposition vocabulary -- `_proximity_
#: text`'s own `"on "`/`"next to "`/`"near "` plus `"inside "` (the
#: unconditional `f"inside {name}"` shape `semantic_facts_for`'s
#: `inside_settlement` branch always produces).
_LANDMARK_PREPOSITIONS: Final[tuple[str, ...]] = ("on ", "next to ", "near ", "inside ")

#: Per-token TTS respelling. A table, not a blanket rule, because a blanket
#: acronym-spacing rule would also mangle `"SAM"`, which TTS already reads
#: correctly on its own. Checked against the actual sayable vocabulary
#: rather than guessed: `"LR"` does not occur anywhere in
#: `_OP_CLASS_DISPLAY`/`_OP_CLASS_DISPLAY_PLURAL` or in
#: `perception.reporting_names`'s reporting-name catalogue (the full
#: vocabulary a `type`-level classification value can hold), so it is not
#: in this table. The `Mi-XX` family (`Mi-8`/`Mi-24`/`Mi-26`/`Mi-28`, the
#: only rotorcraft reporting names sharing that "letter(s)-dash-digits"
#: shape) is: only `"Mi-8"` was actually heard misread live, but all four
#: are the identical shape for the identical reason (a two-character
#: prefix plus digits reads as one blended token, not as characters), so
#: all four get the same fix.
_TTS_TOKEN_RESPELL: Final[dict[str, str]] = {
    # "AAA" reads as three letters; the crew word is "triple A" (user's
    # rule). Unlike the Mi-XX entries this is not a mis-reading fix but a
    # vocabulary one -- the letters are pronounced correctly and are still
    # the wrong thing to say.
    "aaa": "triple A",
    "mi-8": "M I 8",
    "mi-24": "M I 24",
    "mi-26": "M I 26",
    "mi-28": "M I 28",
}


def _respell_for_tts(text: str) -> str:
    """Apply `_TTS_TOKEN_RESPELL` word-by-word (space-separated tokens,
    case-insensitive match), leaving any token not in the table alone --
    the safe default a per-token table exists to preserve (see the table's
    own docstring on why this is not a blanket acronym rule)."""
    return " ".join(
        _TTS_TOKEN_RESPELL.get(token.lower(), token) for token in text.split(" ")
    )


def _identification_lead(value: object, unit_type: str) -> str:
    """The noun an identification line opens with: the contact's class when
    that is known, else `"unit"` (user's rule).

    *"armor 11 o'clock, very close is BTR-80"* tells the pilot what he is
    being asked to look at before it tells him what it turned out to be;
    *"unit at 11 o'clock..."* made him wait for the payload. The article
    goes with it, for the same brevity reason as everything else here.

    The class is derived from the identified type rather than read from the
    contact, because at the moment a classification *changes* the new value
    is the type and the previous class word is not carried in the event. A
    type whose profile falls to the object model's default class yields
    nothing sayable -- `BM-30` and `SA-10 Flap Lid radar` both do -- so
    those keep `"unit"` rather than opening with `"group"`, which would read
    as a formation rather than as a description. Nor does the lead repeat
    the payload: *"truck ... is truck"* is a stutter, not a report -- and
    so is *"truck ... is KrAZ truck"*, where the class word is not the
    *whole* type string but still reads back as the same word once
    spoken. So the check is a whole-word containment test (`\btruck\b`
    against `"kraz truck"`), not an exact match.
    """
    if not isinstance(value, str) or not value:
        return "unit"
    from perception import object_model

    op_class = object_model.profile_for(value).op_class
    if op_class == object_model.DEFAULT_OP_CLASS:
        return "unit"
    word = _OP_CLASS_DISPLAY.get(op_class)
    if not word:
        return "unit"
    spoken = _respell_for_tts(word)
    # "truck 11 o'clock ... is truck" says the same word twice and sounds
    # like a stutter rather than a report -- and so does "... is KrAZ
    # truck", where the class word appears as its own word inside a longer
    # type name. A whole-word containment test catches both; a bare
    # substring test would not (it would also risk a false hit on an
    # unrelated word that merely contains these letters, which `\b`
    # avoids).
    if re.search(rf"\b{re.escape(spoken.lower())}\b", unit_type.lower()):
        return "unit"
    return spoken


def _unmapped_class_display(value: str, generic: str) -> str:
    """What to say for a `class` value neither display table maps.

    **Internal identifiers are suppressed; everything else passes through.**
    A `class`-level value is not always an `OP_*` bucket -- it can be a raw
    DCS type name or free text from the scope/hybrid channel, and those are
    already sayable, so replacing them would throw away real information.
    Only the `OP_` prefix marks a value as this codebase's own vocabulary,
    which the pilot has no reason to have heard of.

    That distinction was learned the expensive way in both directions. The
    original behaviour returned every unmapped value verbatim, which is why
    a sortie heard *"...is OP_LRSAM"*. The first fix replaced every unmapped
    value with a generic word, which the existing tests immediately caught:
    it would have reduced *"BMP-2"* to *"contact"*.

    Falling back to a generic word costs one level of specificity, which is
    what an unrecognised classification means anyway. A vocabulary gap should
    cost specificity, never intelligibility.
    """
    if value.startswith("OP_"):
        return generic
    return value


def _unit_type_display(value: object, level: object) -> str:
    """The contact report's unit-type field, from `facts["classification"]`'s
    `value`/`level`. See module docstring's "Contact report format" note.
    Lowercase throughout, consistent with `_OP_CLASS_DISPLAY`'s own
    vocabulary (acronyms like `"SAM"`/`"AAA"` excepted)."""
    if level == "type" and isinstance(value, str) and value:
        return _respell_for_tts(value)
    if level == "class" and isinstance(value, str) and value:
        # Respelled as well as mapped: class words need it too ("AAA").
        return _respell_for_tts(
            _OP_CLASS_DISPLAY.get(value, _unmapped_class_display(value, "contact"))
        )
    if level == "presence":
        return "ground"
    return "contact"


def _plural_unit_type_display(value: object, level: object) -> str:
    """`_unit_type_display`'s plural sibling, used only when
    `_cardinality_phrase` returns a phrase (see `_contact_report_text`'s
    guard). Deliberately never pluralizes a `type`-level value (a raw DCS
    type string, e.g. `"T-72"`) -- a pluralization rule for arbitrary type
    strings is not worth inventing (module docstring, "The count clause").
    The presence/fallback branch returns `"contacts"`, not
    `_unit_type_display`'s `"ground"`/`"contact"` split -- a bare "ground"
    doesn't pluralize sensibly, and "several contacts" is what actually
    reads right."""
    if level == "type" and isinstance(value, str) and value:
        return _respell_for_tts(value)
    if level == "class" and isinstance(value, str) and value:
        return _respell_for_tts(
            _OP_CLASS_DISPLAY_PLURAL.get(
                value, _unmapped_class_display(value, "contacts")
            )
        )
    return "contacts"


#: Spoken numbers for an exactly-known count, used only where precision has
#: been earned (see `_cardinality_phrase`'s `attended` parameter). Digits are
#: spelled because TTS reads numerals inconsistently; beyond twelve the hedge
#: is used instead, since a crew member who says "seventeen" about vehicles he
#: is looking at is claiming a count no one makes by eye.
_SPOKEN_NUMBERS: Final[dict[int, str]] = {
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
}


def cardinality_phrase(lo: int, hi: float, attended: bool = False) -> str | None:
    """The count clause's vocabulary -- reads `lo`/`hi` magnitude directly
    rather than matching a `belief.cardinality.CountBucket` name, since a
    folded interval (an intersection or a contradiction hull) need not
    equal any one named bucket.

    `None` means "no clause at all" (an exactly-one interval). Otherwise the
    register is deliberately **hedged**, and returns bare stems with no
    leading article (radio brevity, see `render_scan_readback`'s sibling
    note): `"couple"` for two or three, `"handful"` for four or five,
    `"many"` from sixteen up, and the safe default `"several"` for
    everything else plural -- never wrong to say about any plural count.
    A caller composes its own grammar around the bare stem (`"several
    trucks"`, `"couple contacts"`); no phrase carries a connector of its own.

    **`attended` is where precision is earned** (user's rule: a group of
    watched/tracked contacts is more important and should get more detailed
    reports, including unit counts). An exact count is spoken only when it
    is both *available* and *useful* -- and attention is precisely the
    usefulness signal, since the crew deliberately marked this contact. So
    a watched or priority contact whose interval is exactly known
    (`lo == hi`) speaks the number; everything else keeps the hedge.

    The honesty condition is unchanged either way: an exact number is
    only ever spoken when the belief itself is exact, so attention buys
    *disclosure* of precision already held, never manufactured precision."""
    if lo == 1 and hi == 1:
        return None
    if attended and lo == hi and lo in _SPOKEN_NUMBERS:
        return _SPOKEN_NUMBERS[lo]
    if lo >= 16:
        return "many"
    if lo == 4 and hi <= 5:
        return "handful"
    if lo >= 2 and hi <= 3:
        return "couple"
    return "several"


#: `mission_memory.admission`'s own name for the function above, promoted
#: to public rather than copied: a count vocabulary existing in two places
#: diverges silently. Kept as a private alias so in-module call sites read
#: unchanged.
_cardinality_phrase = cardinality_phrase


#: The band edges live in `belief.range_bands` (shared with the watched
#: contact's band crossing in `belief.contacts`); re-exported here because
#: `crew_console` builds its report filter from the same module.
_VERY_CLOSE_RANGE_M: Final[float] = VERY_CLOSE_RANGE_M


def _format_range_km(range_m: float) -> str:
    """The spoken range band for a slant range in metres: `"very close"`
    under `_VERY_CLOSE_RANGE_M`, `"close"` under `CLOSE_RANGE_M`,
    `"medium distance"` under `FAR_RANGE_M`, else `"far"`. No figure
    (user's rule: every contact report says a range band). "medium
    distance" is the user's own wording (*"armor, 3 o'clock, next valley,
    medium distance"*) and does not collide with the "medium range SAM"
    class word."""
    return band_word(range_m)


#: The group extent guard: a group wider than this does not get a spoken
#: heading, or a single bearing, at all -- unconditional, not a fallback
#: for a declined option. **Same value as
#: `belief.groups.GROUP_REPORTING_EAGER_COHESION_CAP_M`, kept as its own
#: constant because the two ask different questions** (that one bounds a
#: *pair's* cohesion at cluster time; this one bounds what a *speech*-time
#: claim may cover) -- the identical "equal by coincidence, not by
#: derivation" posture that constant's own docstring already states for
#: its sibling, `GROUP_REPORTING_INSTALLATION_COHESION_CAP_M`. A group
#: wider than this contains members a single clock/range claim would
#: place wrongly, which is the point a single bearing stops being true of
#: all of them.
#:
#: **Why a guard is needed even with `GROUP_REPORTING_EAGER_COHESION_CAP_M`
#: in force.** That cap bounds a *pair*, not a cluster's total span, and
#: single-link chaining still permits a wider group -- pinned by
#: `tests/test_groups.py::test_the_eager_cap_still_chains_a_long_infantry_
#: line` (four infantry at 400 m spacing, 1 200 m extent, one group),
#: exactly the case this guard exists to catch at speech time.
_GROUP_SPOKEN_EXTENT_GUARD_M: Final[float] = 500.0

#: `heading_deg` -> compass word, for the spoken direction clause --
#: nearest of the same eight sectors `belief.attention.SECTORS`/`_SECTOR_
#: CENTER_DEG` already tile the compass into, using `perception.geometry.
#: angular_delta_deg` for the circular nearest-neighbour comparison rather
#: than a fresh one. Words mirror `crew_console._SECTOR_SCAN_LABELS`
#: exactly -- a duplicated vocabulary, not a new one, since `speech.py`
#: cannot import `crew_console.py` (the reverse import already exists).
_COMPASS_WORDS: dict[Sector, str] = {
    "N": "north",
    "NE": "northeast",
    "E": "east",
    "SE": "southeast",
    "S": "south",
    "SW": "southwest",
    "W": "west",
    "NW": "northwest",
}


def _compass_word(heading_deg: float) -> str:
    """Nearest of the eight compass words to `heading_deg` -- the spoken
    direction clause (`_render_full_group_composition`)."""
    nearest = min(
        SECTORS,
        key=lambda sector: angular_delta_deg(heading_deg, _SECTOR_CENTER_DEG[sector]),
    )
    return _COMPASS_WORDS[nearest]


def _strip_trailing_distance(text: str) -> str:
    """Drop a `SemanticFact.text` fragment's trailing `"(NNNm)"` distance
    parenthetical entirely (`"near a road (439m)"` -> `"near a road"`) --
    speech drops the figure, never rounds it (`_landmark_speech_text`).
    Text with no trailing distance parenthetical passes through
    unchanged."""
    match = _TRAILING_DISTANCE_RE.search(text)
    if match is None:
        return text
    return text[: match.start()].rstrip()


def _landmark_preposition(text: str) -> str:
    """The leading preposition off a `SemanticFact.text` fragment
    (`_LANDMARK_PREPOSITIONS`), defaulting to `"near "` for any fact whose
    `text` starts with none of them -- defensive: a hand-built fact dict in
    a test, or any future fact shape."""
    for preposition in _LANDMARK_PREPOSITIONS:
        if text.startswith(preposition):
            return preposition
    return "near "


def _landmark_speech_text(fact: dict[str, object]) -> str:
    """The name-free, distance-free spoken landmark phrase for one
    `belief.enrichment.SemanticFact` dict (user's rule,
    `docs/acceptance/2026-10-20-sortie-feedback.md` F7): "near a village"
    / "in the town" / "near a road" / "near a river", no proper names and
    no bracketed distance figure, anywhere speech renders a semantic fact.
    `SemanticFact.text`/`feature_id` themselves (`enrichment.py`) are
    untouched, so the console/debug and mission-memory paths that read
    them directly keep the full name (see this module's own docstring,
    "Contact report format").

    `feature_id`'s leading `kind:` segment (`enrichment.py`'s own encoding,
    see that module's docstring note on `SemanticFact.feature_id`) picks
    the wording:

    - `settlement`/`inside_settlement`: the size word is `feature_id`'s
      middle segment (`"village"`/`"town"`, `enrichment._settlement_
      size_word`). `inside_settlement` always speaks `"in the {word}"` --
      the user's own "in the town" example -- regardless of `text`'s own
      leading preposition (which stays `"inside "` there, the debug/
      mission-memory vocabulary, never the spoken one). `settlement`
      speaks `"{preposition}a {word}"`, `preposition` read off `text`
      itself (`_proximity_text`'s `"on "`/`"next to "`/`"near "`).
    - `road`: `"{preposition}a road"` -- `road.subtype`/`road.name` are
      always `None` in the current store (see `enrichment.py`'s own "What
      already exists" note), so no name-replacement logic is needed here.
    - `water`: `"{preposition}{word}"`, `word` being `feature_id`'s middle
      segment (`enrichment._unnamed_water_label`'s own output, already "a
      river"/"a lake"/"a reservoir"/"water").
    - `ridge`/`valley`/`landcover`: `text` unchanged -- these kinds never
      carried a name or a distance figure to begin with.
    - `coastline`: `text` with its trailing distance parenthetical
      stripped (`_strip_trailing_distance`) -- the wording itself ("near
      the coast"/"over the sea, off the coast") is already generic, so no
      word substitution is needed.
    - no `feature_id` at all, or an unrecognised kind (a hand-built fact
      dict, e.g. a test's bare `{"text": ..., "confidence": ...}`): strip
      only a trailing `"(...)"` distance parenthetical and return that."""
    text = fact["text"]
    assert isinstance(text, str)
    feature_id = fact.get("feature_id")
    if not isinstance(feature_id, str):
        return _strip_trailing_distance(text)

    kind, _, rest = feature_id.partition(":")
    if kind in ("ridge", "valley", "landcover"):
        return text
    if kind == "coastline":
        return _strip_trailing_distance(text)

    preposition = _landmark_preposition(text)
    word = rest.split(":", 1)[0]
    if kind == "inside_settlement":
        return f"in the {word}"
    if kind == "settlement":
        return f"{preposition}a {word}"
    if kind == "road":
        return f"{preposition}a road"
    if kind == "water":
        return f"{preposition}{word}"
    return _strip_trailing_distance(text)


#: The verdict word ahead of the unit type. "Suspected" for a weak cue
#: (user: *"yes, but "suspected" instead of likely"*); never "unknown".
_IFF_WORDS: dict[tuple[str, str], str] = {
    ("enemy", "plain"): "Enemy",
    ("enemy", "suspected"): "Suspected enemy",
    ("friendly", "plain"): "Friendly",
    ("friendly", "suspected"): "Suspected friendly",
    ("neutral", "plain"): "Neutral",
    ("neutral", "suspected"): "Suspected neutral",
}


def _iff_lead(facts: dict[str, object]) -> str | None:
    """`"Enemy"`/`"Suspected enemy"`/... from `facts["iff"]`, or `None`.
    Hostile is never said (user's rule: firing report only); a hostile
    contact is said "enemy"."""
    iff = facts.get("iff")
    if not isinstance(iff, dict):
        return None
    return _IFF_WORDS.get((str(iff.get("verdict")), str(iff.get("strength"))))


def _area_clause(facts: dict[str, object]) -> str | None:
    """`", enemy area"` and the like, or `", friendly position"` when the
    contact sits in a briefed friendly circle while another cue says enemy
    (user: *"suspected enemy, friendly position"*); `None` when there is
    nothing new to say (the rule is `belief.area_picture.area_to_
    speak`'s)."""
    iff = facts.get("iff")
    if isinstance(iff, dict) and iff.get("friendly_position") is True:
        return ", friendly position"
    area = facts.get("area")
    return f", {area} area" if isinstance(area, str) else None


def _what_where(facts: dict[str, object]) -> str:
    """`"armor 2 o'clock"` -- the unit word and its clock, as the update,
    readback and contradiction lines name a contact."""
    classification = facts["classification"]
    assert isinstance(classification, dict)
    what = _unit_type_display(classification.get("value"), classification.get("level"))
    relative_now = facts.get("relative_now")
    if isinstance(relative_now, dict):
        return f"{what} {relative_now['clock_position']} o'clock"
    return what


def render_iff_readback(facts: dict[str, object], verdict: str) -> OutgoingSpeech:
    """The pilot set a side by voice (user: *"Copy, <what> <clock>
    <IFF>"*)."""
    return OutgoingSpeech(
        text=f"Copy, {_what_where(facts)} {verdict}.", template="contact_report"
    )


def render_iff_contradiction(facts: dict[str, object], against: str) -> OutgoingSpeech:
    """Petrovich sees something against the side the pilot set; said once,
    the side unchanged. Wording is a first cut, named after the pilot's
    own command."""
    return OutgoingSpeech(
        text=f"Check identification, {_what_where(facts)} looks {against}.",
        template="contact_report",
    )


def render_iff_update(facts: dict[str, object]) -> OutgoingSpeech | None:
    """A verdict changed for something already reported (user: *"update,
    <what> <where> is <IFF>"*). `None` when `facts` carries no verdict --
    a verdict that is lost is not announced."""
    lead = _iff_lead(facts)
    if lead is None:
        return None
    return OutgoingSpeech(
        text=f"Update, {_what_where(facts)} is {lead.lower()}.",
        template="contact_report",
    )


def _contact_report_text(
    facts: dict[str, object],
    *,
    lead: str | None = None,
    event_clause: str | None = None,
) -> str:
    """The id-less, coalition-less positional-callout text shared by
    `render_contact_report` and `_render_lifecycle_text`'s `CONTACT_DETECTED`/
    `CONTACT_REACQUIRED` branches (see module docstring's "Contact report
    format" note). Format: `"<unit type>[, <clock> o'clock, <range band>][
    <landmark phrase>]."` -- clock/range omitted when `relative_now` is
    absent, the semantic fragment omitted when `facts["semantic"]` is
    absent/empty, both the module's existing absent-not-null convention.
    The semantic fragment picks the highest-confidence `belief.enrichment.
    SemanticFact` (`max(semantic, key=lambda fact: fact["confidence"])`).

    **`facts["terrain_qualifier"]`, when present, replaces the
    semantic-fragment selection above entirely** -- *"next valley"*/
    *"beyond the ridge"* outranks whatever `max(semantic, ...)` would
    otherwise have picked. Absent for a group report
    (`render_group_report` never reads this key): one member's divide
    crossing is not necessarily true of the whole group, same reasoning
    as that function's own dropped semantic fragment.

    **Count clause.** A plural cardinality prepends a hedged quantity word
    (`_cardinality_phrase`) and switches the unit-type word to its plural
    form (`_plural_unit_type_display`). This is a branch, not a literal
    early `return`, because the trailing clock/range/semantic logic below
    is shared by both branches and must not be duplicated. On the singular
    path (`facts["cardinality"]` absent, or present with an exactly-one
    interval) this calls `_unit_type_display` with the same arguments as
    any singular line and executes no count code.

    **`lead`/`event_clause`.** Both optional, both `None` by default.
    `lead`, when given, already carries its own trailing
    punctuation/spacing (`"Danger, "`, `"Safe from "`) and is simply
    prepended -- no separator logic here, since the two wordings join
    differently ("Danger, SAM..." vs. "Safe from SAM...") and baking a
    comma in would get one of them wrong. `event_clause`, when given, is
    inserted before the terminating period in place of -- not in addition
    to -- the automatic `", moving"` clause below: a motion callout that
    got both would read "armor, two o'clock, far, moving, moving.\""""
    classification = facts["classification"]
    assert isinstance(classification, dict)
    cardinality = facts.get("cardinality")
    phrase = None
    if isinstance(cardinality, dict):
        # `watch`/`priority` mean the crew deliberately picked this contact,
        # which is the "useful" half of the user's precision rule -- see
        # `_cardinality_phrase`'s `attended` parameter.
        attended = facts.get("attention") in ("watch", "priority")
        phrase = _cardinality_phrase(
            cardinality["lo"], cardinality["hi"], attended=attended
        )
    if phrase is None:
        text = _unit_type_display(
            classification.get("value"), classification.get("level")
        )
    else:
        text = (
            f"{phrase} "
            f"{_plural_unit_type_display(classification.get('value'), classification.get('level'))}"
        )
    iff_lead = _iff_lead(facts)
    if lead is not None:
        text = f"{lead}{text}"
    elif iff_lead is not None and phrase is not None:
        # After the count phrase: "several enemy trucks", not "Enemy
        # several trucks".
        text = f"{phrase} {iff_lead.lower()} {text[len(phrase) + 1 :]}"
    elif iff_lead is not None:
        text = f"{iff_lead} {text}"
    relative_now = facts.get("relative_now")
    if relative_now is not None:
        assert isinstance(relative_now, dict)
        clock = relative_now["clock_position"]
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        text += f", {clock} o'clock, {_format_range_km(range_m)}"
    area_clause = _area_clause(facts)
    if area_clause is not None:
        text += area_clause
    terrain_qualifier = facts.get("terrain_qualifier")
    if isinstance(terrain_qualifier, str):
        # The divide-relative form -- "next valley"/"beyond the ridge" --
        # replaces whatever the semantic-fact selection below would have
        # picked, rather than competing in it. "There is a ridge between
        # you and it" outranks "it is near a road" for a pilot deciding
        # whether to climb, and only fires when `belief.enrichment.
        # terrain_divide_qualifier` found exactly one divide crossed.
        text += f", {terrain_qualifier}"
    else:
        semantic = facts.get("semantic")
        if isinstance(semantic, list) and semantic:
            best = max(semantic, key=lambda fact: fact["confidence"])
            text += f", {_landmark_speech_text(best)}"
    if event_clause is not None:
        text += f", {event_clause}"
    else:
        motion = facts.get("motion")
        # One trimmable clause, deliberately last and deliberately thin.
        # Only `"moving"` is ever spoken: a crew member volunteers motion
        # when there IS motion to report, not a "stationary" clause on
        # every single contact report -- the semantic-fragment/count-clause
        # precedent above (both omitted rather than stated when there's
        # nothing notable to add). Suppressed entirely when `event_clause`
        # was supplied -- see this function's own docstring.
        if isinstance(motion, dict) and motion.get("state") == "moving":
            text += ", moving"
    text += "."
    return text


def render_contact_report(
    store: ContactStore,
    contact_id: str,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> OutgoingSpeech | None:
    """A single-contact report (see module docstring's "No contact
    clustering"/"Contact report format" notes). `None` if `contact_id` does
    not exist -- callers must not invent a contact for an unknown id, same
    convention as `belief.tools.describe_contact` itself."""
    result = describe_contact(store, contact_id, now_sim, enrichment=enrichment)
    if result is None:
        return None
    text = _contact_report_text(result["facts"])
    return OutgoingSpeech(text=text, template="contact_report")


def render_group_report(facts_list: list[dict[str, object]]) -> OutgoingSpeech:
    """A speech-time-only group report -- `belief.callouts.group_facts` has
    already decided `facts_list` all share the same `_unit_type_display`/
    `_format_range_km` words, so this function does no grouping decision of
    its own; it only composes one line from several `describe_contact`
    results, reusing exactly the vocabulary a single-contact report already
    uses rather than adding a second phrasing path. (`group_facts`'s caller
    is `belief.crew_console.CrewConsole._handle_report`'s residual
    bucketing of contacts with no persisted `belief.groups.Group`.)

    - the group interval is `lo = sum(member.lo)`, `hi = sum(member.hi)` --
      the same lower-bound idea as `belief.tools._estimated_units_lower_
      bound`, applied per group instead of over the whole store. A member
      with no `facts["cardinality"]` at all (the exactly-one default every
      contact is seeded with) contributes `(1, 1)`.
    - fed into the existing `_cardinality_phrase`/`_plural_unit_type_
      display`, so the register stays hedged ("several infantry", "couple
      trucks"). An exact count is spoken only when *every* member's own
      interval is exact (`lo == hi`) **and** every member is individually
      attended (`watch`/`priority`) -- tightened from `_cardinality_phrase`'s
      own single-contact `attended` rule, so a group never manufactures
      precision by averaging a mix of watched and unwatched members.
    - clock/range are taken from the group's **nearest** member (by
      `relative_now.range_m`) -- a crew reports the near edge of a cluster,
      not its centroid. Every member of a group is guaranteed to carry
      `relative_now` (`group_facts` only ever buckets members that have
      one).
    - the semantic-enrichment fragment is dropped entirely for a group --
      one enrichment fact true of one member (e.g. "near a road") is not
      necessarily true of the whole group, unlike `_contact_report_text`'s
      single-contact case."""
    classification = facts_list[0]["classification"]
    assert isinstance(classification, dict)
    value = classification.get("value")
    level = classification.get("level")

    lo_total = 0
    hi_total = 0.0
    all_exact = True
    all_attended = True
    for facts in facts_list:
        cardinality = facts.get("cardinality")
        if isinstance(cardinality, dict):
            lo = cardinality["lo"]
            hi = cardinality["hi"]
        else:
            lo = hi = 1
        lo_total += lo
        hi_total += hi
        if lo != hi:
            all_exact = False
        if facts.get("attention") not in ("watch", "priority"):
            all_attended = False

    phrase = _cardinality_phrase(
        lo_total, hi_total, attended=all_attended and all_exact
    )
    if phrase is None:
        text = _unit_type_display(value, level)
    else:
        text = f"{phrase} {_plural_unit_type_display(value, level)}"

    nearest_relative_now: dict[str, object] | None = None
    nearest_range_m = math.inf
    for facts in facts_list:
        relative_now = facts.get("relative_now")
        if not isinstance(relative_now, dict):
            continue
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        if range_m < nearest_range_m:
            nearest_range_m = range_m
            nearest_relative_now = relative_now
    if nearest_relative_now is not None:
        clock = nearest_relative_now["clock_position"]
        text += f", {clock} o'clock, {_format_range_km(nearest_range_m)}"
    text = _with_group_iff(text, facts_list)

    text += "."
    return OutgoingSpeech(text=text, template="contact_report")


def _with_group_iff(text: str, facts_list: Sequence[dict[str, object]]) -> str:
    """A group line's verdict lead and area word. The lead only when every
    member shares one verdict (`belief.iff.evaluate_iff` gives a group one
    verdict or none); the area word from the nearest member, the same
    member the clock and range come from."""
    leads = {_iff_lead(facts) for facts in facts_list}
    if len(leads) == 1:
        (lead,) = leads
        if lead is not None and not text.startswith("Danger"):
            first_word = text.split(" ", 1)[0].rstrip(",")
            if not first_word.isupper():
                text = text[0].lower() + text[1:]
            text = f"{lead}, {text}"
    nearest: dict[str, object] | None = None
    nearest_range = math.inf
    for facts in facts_list:
        relative_now = facts.get("relative_now")
        if isinstance(relative_now, dict):
            range_m = relative_now.get("range_m")
            if isinstance(range_m, float) and range_m < nearest_range:
                nearest, nearest_range = facts, range_m
    area_clause = _area_clause(nearest) if nearest is not None else None
    return text + area_clause if area_clause is not None else text


def _classification_key(facts: dict[str, object]) -> tuple[object, object]:
    """`(value, level)` out of `facts["classification"]` -- the grouping
    key `_group_composition_clause` buckets on, factored out so `render_
    group_disclosure`'s pair/couple wording (below) can ask the identical
    "do these members share one classification" question without
    duplicating the dict-shape assertion."""
    classification = facts["classification"]
    assert isinstance(classification, dict)
    return (classification.get("value"), classification.get("level"))


#: No indefinite article for any class/type word a count==1 composition
#: phrase can hold, mass noun or not. `"Armor"` is a mass noun -- `"an
#: armor"` is not English -- and every other singular rendering in this
#: file (`_contact_report_text`'s single-contact line,
#: `_identification_lead`'s `"armor 11 o'clock..."`) already speaks a bare
#: class/type noun with no leading article. So does every one of the
#: user's own worked examples: `"AAA in the group"`, `"Shilka and zsu"`,
#: `"SRSAM, Shilka, armor 2 o'clock 2.5 km"` -- count nouns (`"Shilka"`,
#: `"zsu"`) appear exactly as bare as mass nouns (`"AAA"`, `"armor"`) in a
#: composition list. There is accordingly no count-noun/mass-noun split to
#: maintain in this function at all.


def _undifferentiated_phrase(count: int) -> str:
    """How `_group_composition_clause` names member(s) with no class/type
    yet, aggregated into one phrase rather than one `"a ground"` per member
    -- the user's own worked examples are the specification: *"SAM and
    something"* for a single undifferentiated member alongside a known
    one, *"a couple of contacts"* / *"two contacts"* for more than one. A
    lone member is `"something"`, not `"a contact"` -- `_unit_type_
    display`'s own `"contact"` fallback reads as a tracked, nameable
    thing, while `"something"` reads as genuinely unclassified, matching
    the example's own word. More than one reuses `_plural_unit_type_
    display`'s presence-level fallback, `"contacts"`, counted the same way
    a real class would be. Where the examples do not cover a count (three
    or more undifferentiated members alongside a differentiated one), this
    follows the many-contacts fallback already used elsewhere in this
    function rather than inventing new wording."""
    if count == 1:
        return "something"
    if count in _SPOKEN_NUMBERS:
        return f"{_SPOKEN_NUMBERS[count]} contacts"
    return "many contacts"


#: `belief.group_view.CollapseNode.level` -> `_unit_type_display`/
#: `_plural_unit_type_display`'s own level vocabulary. `_group_composition_
#: clause` only ever requests `CollapseDepth.TYPE`, and at that depth
#: `group_view._class_children` never returns a bare `CLASS`-level leaf
#: (that rung only leafs when called with `max_depth == CollapseDepth.
#: CLASS` itself, see that function's own docstring) -- so a leaf this
#: function actually sees is always `SUBCLASS` (an `op_class` string, the
#: same shape a real `class`-level belief holds) or `TYPE` (a specific type
#: string). This table is total over both.
_LEAF_LEVEL_WORD: Final[dict[CollapseDepth, str]] = {
    CollapseDepth.SUBCLASS: "class",
    CollapseDepth.TYPE: "type",
}


def _leaf_nodes(node: CollapseNode) -> list[CollapseNode]:
    """Depth-first leaves of a collapsed tree (`belief.group_view.
    CollapseNode`) -- the per-class/sub-class/type buckets `_group_
    composition_clause` renders. `group_view`'s own "sorted at every level"
    invariant means this traversal order is canonical, not an accident of
    how `member_facts` happened to be ordered."""
    if not node.children:
        return [node]
    leaves: list[CollapseNode] = []
    for child in node.children:
        leaves.extend(_leaf_nodes(child))
    return leaves


def _contact_for_member_facts(facts: dict[str, object]) -> Contact:
    """A throwaway `Contact`, built from one `describe_contact` facts
    dict's own `classification`/`cardinality` sub-dicts, so that
    `_group_composition_clause` (below) can call `belief.group_view.
    collapse_members` -- which takes `Contact`s, since that module reads
    `Contact.classification`/`Contact.cardinality` directly and nothing
    else (`group_view`'s own module docstring). No other field this
    synthetic `Contact` carries is ever read by `collapse_members`, so
    `id`/`position`/`last_alt_m`/`last_class_raw` below are placeholders
    satisfying `Contact`'s required fields, not real belief state.

    An absent `cardinality` key is treated as exactly one, the same
    reading `_summary_count_clause` already gives it (`tools.
    _cardinality_facts` omits the key precisely when the held claim is the
    cardinality lattice's root -- "no cardinality claim at all," which is
    the ordinary case for a single vehicle) -- `_group_composition_clause`
    itself never reads this field (it counts members via `CollapseNode.
    contacts`, not summed cardinality), but `collapse_members` still needs
    a valid `CardinalityBelief` to build one."""
    classification_facts = facts["classification"]
    assert isinstance(classification_facts, dict)
    value = classification_facts.get("value")
    level_name = classification_facts.get("level")
    assert isinstance(level_name, str)
    level = SpecificityLevel[level_name.upper()]

    lo = 1
    hi = 1.0
    cardinality_facts = facts.get("cardinality")
    if isinstance(cardinality_facts, dict):
        raw_lo = cardinality_facts.get("lo")
        raw_hi = cardinality_facts.get("hi")
        if isinstance(raw_lo, int):
            lo = raw_lo
        if isinstance(raw_hi, (int, float)):
            hi = float(raw_hi)

    zero_covariance = Covariance2D(xx=0.0, zz=0.0, xz=0.0)
    placeholder_position = PositionEstimate(
        x=0.0,
        z=0.0,
        covariance=zero_covariance,
        as_of_sim=0.0,
        fused_at_sim=0.0,
        fused_covariance=zero_covariance,
    )
    return Contact(
        id="",
        position=placeholder_position,
        last_alt_m=0.0,
        last_class_raw=value if isinstance(value, str) else "",
        classification=ClassificationBelief(
            value=value if isinstance(value, str) else None,
            level=level,
            confidence=0.0,
            established_sim=0.0,
        ),
        cardinality=CardinalityBelief(
            lo=lo, hi=hi, confidence=0.0, established_sim=0.0
        ),
    )


def _group_composition_clause(member_facts: Sequence[dict[str, object]]) -> str:
    """The per-class member breakdown for `render_group_disclosure`'s
    composition line, expressed over `belief.group_view.collapse_members`
    at `CollapseDepth.TYPE`: the collapse supplies the grouping
    *structure* (which members share a class, sub-class or exact type),
    this function supplies the *words*.

    **An exact count, never a `_cardinality_phrase` hedge** -- `CollapseNode.
    contacts` is `len(members)` for that bucket (never `units_lo`/`units_hi`,
    `group_view`'s own invariant): a literal groupby over
    already-individuated, already-identified `Contact`s. Reuses
    `_SPOKEN_NUMBERS`/`_unit_type_display`/`_plural_unit_type_display`
    exactly as the single-contact vocabulary already does, so a mass-noun
    class (e.g. `"armor"`, which has no distinct plural form) reads the
    same way here as it already does in a single contact's own count
    clause -- a known, accepted quirk of that vocabulary.

    **Reads `Contact.classification` through the lattice
    (`classification.parent_class_of`), not the literal `(value, level)`
    pair `_classification_key` extracts**: a class-level air-defence belief
    (`"OP_LRSAM"`) and a type-level one bucket by the *class* they actually
    share rather than only by an exact string match, matching the collapse's
    canonical, order-independent grouping. A type-shaped raw string is
    only ever observed at `SpecificityLevel.TYPE`
    (`perception.naked_eye_source._classification_for_tier`/
    `perception.hybrid_source.py` are the only two producers).

    **Undifferentiated (`presence`/`unknown` level, or a class/type value
    the lattice cannot resolve at all) members are aggregated into one
    trailing phrase, never counted as their own noun phrase per member.**
    Calling `_unit_type_display(None, "presence")` per member and composing
    it like a real class would produce `"a ground and a truck"` for a
    2-member group with one undifferentiated member -- `"ground"` is
    `_unit_type_display`'s internal fallback word, not something a crew
    member says about an unclassified contact. `belief.group_view.
    _subclass_label` already names this same bucket `"unknown"` (gated on
    `SpecificityLevel.CLASS` before touching the value at all, so a
    presence-level member's own incidentally keyword-matchable raw string
    is never promoted), so this function treats any leaf so labelled as
    the aggregate rather than a real class -- see `_undifferentiated_
    phrase` for the aggregated wording, matched against the user's own
    examples (*"SAM and something"*).

    Callers must still not call this with an empty sequence, or with
    *only* undifferentiated members -- see `render_group_disclosure`'s own
    "Group"/"couple contacts" bare-word branches for that case, which
    this function deliberately leaves to the caller rather than rendering
    itself (a composition clause with nothing differentiated to lead with
    is a different sentence shape, not this one with an empty prefix)."""
    leaves: list[CollapseNode] = []
    contacts = [_contact_for_member_facts(facts) for facts in member_facts]
    if contacts:
        # `now_sim` is irrelevant at `CollapseDepth.TYPE`: only a
        # `CONTACT`-depth leaf's `confidence` field reads it
        # (`group_view`'s own "grouping is decay-free" docstring note), and
        # this function never requests `CONTACT` depth.
        tree = collapse_members(contacts, CollapseDepth.TYPE, now_sim=0.0)
        leaves = _leaf_nodes(tree)

    phrases: list[str] = []
    undifferentiated_count = 0
    for leaf in leaves:
        if leaf.label == "unknown":
            undifferentiated_count += leaf.contacts
            continue
        level_word = _LEAF_LEVEL_WORD[leaf.level]
        count = leaf.contacts
        if count == 1:
            phrases.append(_unit_type_display(leaf.label, level_word))
        elif count in _SPOKEN_NUMBERS:
            phrases.append(
                f"{_SPOKEN_NUMBERS[count]} "
                f"{_plural_unit_type_display(leaf.label, level_word)}"
            )
        else:
            phrases.append(f"many {_plural_unit_type_display(leaf.label, level_word)}")

    if undifferentiated_count:
        phrases.append(_undifferentiated_phrase(undifferentiated_count))

    assert phrases, (
        "_group_composition_clause called with only undifferentiated "
        "members -- see this function's own docstring"
    )
    if len(phrases) == 1:
        return phrases[0]
    return ", ".join(phrases[:-1]) + f" and {phrases[-1]}"


def _group_member_facts(
    store: ContactStore,
    group: Group,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> list[dict[str, object]] | None:
    """The member-facts gathering loop `render_group_disclosure` needs, and
    `belief.callouts.group_priority` needs too, for its own `range_m`/
    `attention_rank` -- extracted here rather than gathered twice, once per
    caller. Returns `None` under the same "fewer than two members still
    resolve" guard `render_group_disclosure` already enforces -- there is
    nothing coherent left to score or report as a group.

    Does not resolve `Contact` objects, only `describe_contact` facts --
    `render_group_disclosure`'s own threat-leading logic needs the real
    `Contact.classification` (`belief.threat.envelope_for`'s argument type),
    which this function deliberately does not gather, since `belief.
    callouts` has no use for it and no license to hold a `Contact` at all."""
    member_facts: list[dict[str, object]] = []
    for member_id in sorted(group.member_contact_ids):
        result = describe_contact(store, member_id, now_sim, enrichment=enrichment)
        if result is None:
            continue
        member_facts.append(result["facts"])
    if len(member_facts) < 2:
        return None
    return member_facts


def _member_contacts_for(
    store: ContactStore, member_facts: Sequence[dict[str, object]]
) -> list[Contact]:
    """`member_facts`' own `Contact` objects, in the same order -- the real
    `Contact.classification` `envelope_for`/the delta taxonomy need, which
    `describe_contact`'s facts dict deliberately does not carry (`belief.
    callouts` has no license to hold a `Contact` at all; this module, which
    already imports `Contact`, does)."""
    contacts_by_id = {contact.id: contact for contact in store.contacts}
    member_contacts: list[Contact] = []
    for facts in member_facts:
        contact_id = facts["id"]
        assert isinstance(contact_id, str)
        member_contacts.append(contacts_by_id[contact_id])
    return member_contacts


def _leading_index(member_contacts: Sequence[Contact]) -> int | None:
    """Index into `member_contacts` of the member with the widest
    resolvable engagement envelope (`belief.threat.envelope_for`), or
    `None` if no member resolves one. Shared by `render_group_disclosure`'s
    composition logic and `group_membership_state`'s leader-change
    bookkeeping, so the two never silently diverge on what "the leader"
    means."""
    leading_index: int | None = None
    leading_range_max_m = -1.0
    for index, contact in enumerate(member_contacts):
        envelope = envelope_for(contact.classification)
        if envelope is not None and envelope.range_max_m > leading_range_max_m:
            leading_range_max_m = envelope.range_max_m
            leading_index = index
    return leading_index


def _classification_level(facts: dict[str, object]) -> object:
    """`facts["classification"]["level"]`, typed through an explicit
    `isinstance` assertion rather than a bare `.get` on an `object`-typed
    dict value -- shared by every "is this member still undifferentiated"
    check in this module's group-disclosure taxonomy."""
    classification = facts["classification"]
    assert isinstance(classification, dict)
    return classification.get("level")


def _is_differentiated(member_facts: Sequence[dict[str, object]]) -> bool:
    """Whether any member has crossed from undifferentiated
    (`presence`/`unknown` classification level) to a real class/type --
    the first-differentiation signal both the full-disclosure branch and
    `group_membership_state` read."""
    return any(
        _classification_level(facts) not in ("presence", "unknown")
        for facts in member_facts
    )


def _is_air_defence(facts: dict[str, object]) -> bool:
    """Whether `facts`' believed classification resolves to one of
    `belief.classification.AIR_DEFENSE_OP_CLASSES` -- the delta taxonomy's
    "more air defence is always news" test. Reads the classification's raw
    *believed* value, never a DCS `object_type`.

    **Resolves via `_summary_op_class` (so, `classification.
    parent_class_of`), not `object_model.profile_for`.** `profile_for`
    keyword-matches *type* designations, so a belief held at *class* level
    carries an `OP_*` string that matches nothing and falls into the
    default bucket: `profile_for("OP_SRSAM")` and `profile_for("OP_LRSAM")`
    are both `OP_GROUPSOMETHING`. A class-level belief is what a contact
    holds *before* it is identified to type, which at range is most of the
    time -- so that lookup would be silent on the push path for the one
    thing `_OP_CLASS_DISPLAY` calls out as mattering most.

    **`parent_class_of` is a strict widening of `profile_for` here**: it
    (via `classification._op_class_of`) early-returns any non-default
    `OP_*` string and otherwise delegates to `profile_for`, so it agrees
    with `profile_for` everywhere `profile_for` resolves. Measured over
    1060 distinct candidate values (all declared `op_class` values, all
    keyword entries in `perception.object_model`, and all real DCS type
    names and reporting names in `perception.reporting_names`): 0
    air-defence verdicts lost, 4 gained -- exactly `OP_SRSAM`, `OP_MRSAM`,
    `OP_LRSAM`, `OP_SPAAG`.

    Reusing `_summary_op_class` rather than minting a second lattice walk
    is deliberate: it is what the pull path's `_summary_air_defence_
    clause` and `crew_console.descriptor_verdict` already use, so push
    and pull agree on what air defence is by construction instead of by
    coincidence. A `facts` dict with no (or a non-dict) `classification`
    answers `False`; no caller relies on a raise (both check
    `_classification_level` first)."""
    return _summary_op_class(facts) in AIR_DEFENSE_OP_CLASSES


def _nearest_clock_position(member_facts: Sequence[dict[str, object]]) -> int | None:
    """The clock position of the group's nearest member (by `relative_now.
    range_m`) -- the same "report the near edge of a cluster" convention
    `render_group_disclosure`'s own clock/range clause and `render_group_
    report` already use, factored out so the membership-delta branch can
    build its own "in {clock} o'clock group" clause without duplicating
    the nearest-member scan."""
    nearest_clock: int | None = None
    nearest_range_m = math.inf
    for facts in member_facts:
        relative_now = facts.get("relative_now")
        if not isinstance(relative_now, dict):
            continue
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        if range_m < nearest_range_m:
            nearest_range_m = range_m
            clock = relative_now["clock_position"]
            assert isinstance(clock, int)
            nearest_clock = clock
    return nearest_clock


def group_membership_state(
    store: ContactStore,
    group: Group,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> tuple[frozenset[str], str | None, bool] | None:
    """`(member_contact_ids, leading_contact_id, differentiated)` -- the
    three delta-taxonomy signals `render_group_disclosure` itself computes
    to decide *what* to say, gathered again here for a caller
    (`belief.callouts.CalloutScheduler.tick`) that needs the exact same
    values to pass to `GroupStore.mark_spoken`/`ContactStore.
    mark_group_spoken` *after* a successful disclosure, so the next call to
    `render_group_disclosure` reads back what was actually last spoken.

    Mirrors the existing double-`_group_member_facts`-call pattern already
    between this module and `belief.callouts` (that module gathers its own
    copy for `group_priority`) rather than growing `OutgoingSpeech` a new
    field to smuggle this out of `render_group_disclosure` -- the two calls
    are cheap `describe_contact` lookups, not a new I/O cost class.

    Returns `None` under the same `_group_member_facts` "fewer than two
    members still resolve" guard `render_group_disclosure` itself enforces."""
    member_facts = _group_member_facts(store, group, now_sim, enrichment)
    if member_facts is None:
        return None
    member_contacts = _member_contacts_for(store, member_facts)
    leading_index = _leading_index(member_contacts)
    leading_contact_id = (
        member_contacts[leading_index].id if leading_index is not None else None
    )
    member_ids = frozenset(contact.id for contact in member_contacts)
    differentiated = _is_differentiated(member_facts)
    return member_ids, leading_contact_id, differentiated


def may_be_callout_keeper(store: ContactStore, contact: Contact) -> bool:
    """**The single place keeper eligibility is decided** for `group_callout_
    member_id` below -- whether `contact` is allowed to be the one member
    whose `belief.callouts._WATCHED_ONLY_KINDS` event survives its group's
    suppression.

    A member is eligible when its *effective* attention is `("watch",
    "priority")`, which is the identical expression `belief.callouts.tick`
    itself gates these kinds on, via `describe_contact`'s
    `facts["attention"]` (`belief.tools`, which derives it from this same
    `belief.attention.effective_attention` call). So the filter's gate and
    the keeper election agree **by construction** rather than by
    coincidence -- and that is the whole reason this predicate exists.
    Electing an *ineligible* keeper is not a worse-leader bug, it is total
    silence: the filter drops the keeper's own event with a bare
    `continue` while every peer has already been `_consumed`, so nothing
    speaks for the group at all. Mixed-watched groups are not exotic:
    watch tagging is "tag once, static" while `GroupStore.reconcile`
    rebuilds `member_contact_ids` on every call, so a watched group
    routinely gains unwatched members.

    **Extend this predicate rather than adding a second contact-level gate
    beside it** -- any further *contact-level* reason the filter can drop
    an event reproduces the identical silence mode with a new trigger, and
    the fix is `and <the new condition>` here, in one place. Per-*event*
    gates cannot go here (see `group_callout_member_id`'s note on the
    observability gate). Cheap by design: pure arithmetic over
    `store.areas`, no `describe_contact`."""
    effective, _ = effective_attention(
        contact.attention, contact.last_position, store.areas
    )
    return effective in ("watch", "priority")


def group_callout_member_id(store: ContactStore, group: Group) -> str | None:
    """The one member of `group` whose own `belief.callouts.
    _WATCHED_ONLY_KINDS` callout survives that module's grouped-contact
    suppression -- `None` when the group has nothing coherent left to
    suppress on behalf of, in which case the caller suppresses nothing and
    the per-member callouts stand. Two ways that happens: fewer than two
    members still resolve (the same guard `_group_member_facts`/`render_
    group_disclosure` enforce), or no still-resolving member is eligible to
    be keeper at all (`may_be_callout_keeper` above).

    **Deliberately computes the leader without a single `describe_contact`
    call**, which is the whole point of the function: it is called from
    the filter that decides whether to *skip* an event, and the cost it
    exists to avoid is exactly the `describe_contact` the filter would
    otherwise do per member (one watched group would turn one event stream
    into N, at ~51 ms of `describe_position` per member). `_leading_index`
    needs only `Contact.classification`, and `describe_contact` returns
    `None` under precisely the condition `ContactStore.contact` does (an
    id that no longer resolves), so this resolves the same member set
    `group_membership_state` would, by the same ordering, for free.

    Falls back to the first eligible member in id order when no eligible
    member has a resolvable `belief.threat.envelope_for` envelope -- unlike
    `group_membership_state`'s `leading_contact_id`, which answers "who
    leads this group's disclosure line" and is legitimately `None` there,
    this answers "which single event survives" and must always name one
    once there is an eligible member at all, or suppression would silence
    that kind for the whole group.

    **It names a contact, and what gets suppressed is an event** -- so a
    keeper with no event of the kind being suppressed this tick still
    consumes its peers', and that kind goes unreported for the group. See
    `belief.callouts._WATCHED_ONLY_KINDS`' docstring and `[[BL-B41]]`; the
    fix is a per-event election, not a stronger predicate here.

    **Do not fold the observability gate into `may_be_callout_keeper`.**
    `ContactStore.callout_observable` takes a `now_sim` that predicate
    does not have, and the gate's own exemption is `event.kind in
    _OBSERVABILITY_EXEMPT_KINDS and event.engaged is True` -- per *event*.
    A contact-only predicate cannot see `event.engaged`, so folding the
    gate in there would suppress exactly the `engaged=True` danger call
    that gate goes out of its way to protect.

    The "fewer than two" guard counts **every** still-resolving member,
    not only the eligible ones: it is a question about the group's own
    coherence (is there still a cluster to speak for?), which eligibility
    has no bearing on. The leader is then chosen *within* the eligible
    subset, so an ineligible member can neither become keeper nor shift
    which eligible member does."""
    member_contacts: list[Contact] = []
    for member_id in sorted(group.member_contact_ids):
        contact = store.contact(member_id)
        if contact is None:
            continue
        member_contacts.append(contact)
    if len(member_contacts) < 2:
        return None
    eligible = [
        contact for contact in member_contacts if may_be_callout_keeper(store, contact)
    ]
    if not eligible:
        return None
    leading_index = _leading_index(eligible)
    if leading_index is None:
        return eligible[0].id
    return eligible[leading_index].id


def _render_full_group_composition(
    member_facts: list[dict[str, object]],
    leading_index: int | None,
    differentiated: bool,
    group: Group,
) -> tuple[str, str]:
    """The full-roster disclosure composition -- `(text, content_signature)`
    before either has its trailing `"."`/clock-range/watched clause
    stripped by the caller's own needs. One implementation shared by
    `render_group_disclosure`'s own never-spoken/first-differentiation
    branches (the push path, gated by the delta taxonomy) and
    `render_group_full_disclosure` below (the "report" pull path, which
    always wants the full roster and must never see a delta or a silent
    `None` -- see that function's own docstring for why the two paths
    cannot share one taxonomy-gated function).

    `group` is read only for the trailing `", moving {compass}"` clause
    below."""
    if leading_index is not None:
        leading_classification = member_facts[leading_index]["classification"]
        assert isinstance(leading_classification, dict)
        leading_word = _unit_type_display(
            leading_classification.get("value"),
            leading_classification.get("level"),
        )
        rest = member_facts[:leading_index] + member_facts[leading_index + 1 :]
        if rest:
            text = f"Danger, {leading_word}. Also {_group_composition_clause(rest)}"
        else:
            text = f"Danger, {leading_word}."
    else:
        is_pair = len(member_facts) == 2
        homogeneous = len({_classification_key(facts) for facts in member_facts}) == 1
        if differentiated and is_pair and homogeneous:
            value, level = _classification_key(member_facts[0])
            text = f"Pair of {_plural_unit_type_display(value, level)}"
        elif differentiated:
            composition = _group_composition_clause(member_facts)
            text = composition[0].upper() + composition[1:]
        elif is_pair:
            value, level = _classification_key(member_facts[0])
            # Read the shared hedge register instead of carrying a second,
            # inconsistent literal -- `_cardinality_phrase(2, 2)` never
            # returns `None` (that only happens for lo==hi==1), so the pair
            # branch always gets a word here.
            hedge = _cardinality_phrase(2, 2)
            assert hedge is not None
            text = f"{hedge.capitalize()} {_plural_unit_type_display(value, level)}"
        else:
            text = "Group"

    # `content_signature` (see `OutgoingSpeech`): the composition decided
    # above is the whole substance of a group disclosure -- clock/range is
    # positional, not content, and must not be part of what decides
    # whether this is "the same thing already said." Captured here,
    # before the clock/range clause below is appended to `text`, and
    # given the same trailing "watched"/"." treatment so the two strings
    # differ only by the clock/range clause itself.
    content_signature = text

    # The extent guard is unconditional: do not speak a heading or a
    # single bearing for a group wider than one believable bearing --
    # bearing, range and direction are all false for a wide group, not
    # direction alone. So this one condition gates both the clock/range
    # clause below and the direction clause further down; a group over
    # the threshold gets composition only, with nothing positional
    # appended at all.
    within_spoken_extent = group.extent_m <= _GROUP_SPOKEN_EXTENT_GUARD_M

    nearest_relative_now: dict[str, object] | None = None
    nearest_range_m = math.inf
    for facts in member_facts:
        relative_now = facts.get("relative_now")
        if not isinstance(relative_now, dict):
            continue
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        if range_m < nearest_range_m:
            nearest_range_m = range_m
            nearest_relative_now = relative_now
    if nearest_relative_now is not None and within_spoken_extent:
        clock = nearest_relative_now["clock_position"]
        text += f", {clock} o'clock, {_format_range_km(nearest_range_m)}"
    # After `content_signature` was taken, on purpose -- a verdict change
    # is told by the "Update, ..." line (`belief.callouts`), not by
    # re-disclosing the whole group.
    text = _with_group_iff(text, member_facts)

    # The spoken direction ("that column, now 2 o'clock, three kilometres,
    # still moving north on the road") -- this clause speaks only the
    # compass direction; road-following is not modelled.
    if (
        group.movement_state == "moving"
        and group.heading_deg is not None
        and within_spoken_extent
    ):
        direction_word = _compass_word(group.heading_deg)
        text += f", moving {direction_word}"
        content_signature += f", moving {direction_word}"

    watched = any(
        facts.get("attention") in ("watch", "priority") for facts in member_facts
    )
    if watched:
        text += ", watched"
        content_signature += ", watched"

    text += "."
    content_signature += "."
    return text, content_signature


def render_group_full_disclosure(
    store: ContactStore,
    group: Group,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> OutgoingSpeech | None:
    """The always-full-roster group disclosure for a pull-based query --
    `belief.crew_console.CrewConsole._handle_report`'s "report" command,
    per the user's worked example: *`Pilot: "report"` -> "SRSAM, Shilka,
    armor 2 o'clock 2.5 km. ..."`* -- the report roll-up always names the
    group's current full composition, never a delta, regardless of what
    the group last said on the push path.

    **Deliberately does not call `render_group_disclosure`.** That
    function's taxonomy decides full/delta/silent by comparing against
    `Group.last_spoken_*` -- exactly right for `CalloutScheduler`'s push
    path, which must not re-announce a group's whole roster on every tick,
    but exactly wrong for a report, which is pull-based and so always
    speaks fresh.

    Returns `None` under the same `_group_member_facts` "fewer than two
    members still resolve" guard every other group-reading function in this
    module uses -- the only reason this can return nothing, since there is
    no taxonomy gate here to also return `None`."""
    member_facts = _group_member_facts(store, group, now_sim, enrichment)
    if member_facts is None:
        return None
    member_contacts = _member_contacts_for(store, member_facts)
    leading_index = _leading_index(member_contacts)
    differentiated = _is_differentiated(member_facts)
    text, content_signature = _render_full_group_composition(
        member_facts, leading_index, differentiated, group
    )
    return OutgoingSpeech(
        text=text, template="contact_report", content_signature=content_signature
    )


def _render_member_delta_clause(
    delta_members: list[dict[str, object]],
    member_facts: list[dict[str, object]],
) -> tuple[str, str]:
    """`render_group_disclosure`'s one delta-clause rendering, shared by
    its two callers -- the opening line's "say only the new part" case
    (branch 1's partially-covered sub-case) and a later tick's own arrival
    delta (branch 4) -- which compose identically: just the newly-worth-
    announcing `delta_members`, suffixed with the *group's* own nearest
    clock position (`_nearest_clock_position(member_facts)`, never
    `delta_members`' own nearest) so a line about one new truck still
    reads as part of the group everyone already knows about, not as its
    own independent position report. Returns `(text, content_signature)`;
    the two are identical here -- this clause carries no clock/range
    figure of its own to strip for signature purposes (the worked
    examples in `render_group_disclosure`'s docstring)."""
    composition = _group_composition_clause(delta_members)
    composed = composition[0].upper() + composition[1:]
    clock = _nearest_clock_position(member_facts)
    if clock is not None:
        text = f"{composed}, in {clock} o'clock group."
    else:
        text = f"{composed}, in the group."
    return text, text


def render_group_disclosure(
    store: ContactStore,
    group: Group,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
    *,
    already_reported_contact_ids: frozenset[str] | None = None,
) -> OutgoingSpeech | None:
    """The disclosure ladder for a persisted `belief.groups.Group` --
    **not** `render_group_report` above, which is report-space bucketing
    of contacts with no persisted group. This function reads a real,
    persisted associative belief instead.

    Both `belief.callouts.CalloutScheduler.tick` (the live speech path)
    and `belief.crew_console.CrewConsole._handle_report` (the on-demand
    "report" command) read this same function so a pushed callout and a
    pulled report describe one group identically.

    Returns `None` if fewer than two members still resolve to a live
    `Contact` (`_group_member_facts` returns `None`), or if the delta
    taxonomy below decides this tick is silent at the group level.

    **The delta taxonomy** (built against worked utterances rather than
    rules inferred from them) decides whether this call is a full
    disclosure, a short delta clause, or silent, by comparing the group's
    *current* state against what it last said (`Group.last_spoken_
    signature`/`.last_spoken_member_contact_ids`/`.last_spoken_leading_
    contact_id`/`.last_spoken_differentiated`), in this priority order --
    first match decides, since only one utterance is ever returned per
    call:

    1. **Never spoken** (`last_spoken_signature is None`): full disclosure
       -- **unless every current member's own content has already reached
       the pilot some other way**, per the caller-supplied
       `already_reported_contact_ids`:

       - **Every member already reported**: silent. The grouping itself is
         never news on its own (user's rule: no "those are together",
         prioritize less speaking) -- a group whose members were each
         already told individually has nothing left to say by forming.
       - **Some, but not all, members already reported**: a delta clause
         naming only the unreported, differentiated members, through the
         identical "worth-announcing" filter branch 4 below already
         applies to a *later* arrival (new classification, or another
         instance of an already-known air-defence class) -- this is that
         same filter applied to the *opening* line instead, reusing one
         taxonomy rather than inventing a second rule for "new" at time
         zero. If nothing among the unreported members clears that filter,
         silent, same as branch 5.
       - **No member already reported** (the caller passed `None`, meaning
         no information, or an empty set, meaning genuinely nothing was
         ever said about any of them): full disclosure.

       `already_reported_contact_ids` is deliberately not a `Contact` or
       `Group` field -- it is a fact about *what `belief.callouts.
       CalloutScheduler` has actually said*, which only that scheduler's
       own `_last_spoken_signature` (plus the belief store's contact
       graph, for a member whose own announcement was itself merge-echo-
       suppressed -- see that scheduler's `_already_reported_member_ids`)
       can answer; `render_group_disclosure` has no such state of its own
       and is not the right place to grow one. `None` (the default) means
       "no information available," not "nothing was reported" -- a caller
       that does not pass it always gets full disclosure here.
    2. **The leading member changed** (a new leader, or leader gained --
       `None` to some contact id): a short `"Now leading: {type}."` delta,
       never a full restatement -- reusing `_identification_lead`'s sibling
       vocabulary, `_unit_type_display`. **Leader *lost* (some contact id
       to `None`) is deliberately NOT this branch** -- no worked example
       covers "the group just de-escalated," and losing the one
       threat-capable member is, in every case this taxonomy's departure
       rule already covers, a member *departing* the group (silent at
       group level, told via that member's own lifecycle event if it
       matters) rather than a new fact needing its own delta clause. A
       judgment call, not a worked-example-backed rule.
    3. **First differentiation** (`not last_spoken_differentiated and`
       differentiated now): full disclosure, once.
    4. **A newly arrived, differentiated member is worth announcing** --
       either its class was not already known among the group's
       *continuing* members (a genuinely new class joining), or it belongs
       to `belief.classification.AIR_DEFENSE_OP_CLASSES` (another instance
       of an already-known air-defence class still counts as news, user:
       *"more air defense does make a difference"*): a delta clause
       composing just the newly-worth-announcing arrivals via `_group_
       composition_clause`, suffixed `", in {clock} o'clock group"` -- the
       "group" disambiguation word the user's own examples use exactly
       here (*"so it's not a single shilka that is detected"*). An
       undifferentiated arrival (still `presence`/`unknown`) is never
       itself delta-worthy; it simply joins the roster silently until it
       differentiates (at which point it is a *continuing* member, not a
       new arrival, so branch 3 above is what would speak it, if anything
       does).
    5. **Otherwise, silent** -- covers "one more truck/armor makes no
       difference," "members only departed, no new arrivals, same leader,"
       and a non-leading member's own type refinement (already told via
       its own `CONTACT_CLASSIFICATION_CHANGED` event, per module
       docstring's "Which lifecycle kinds get a template").

    **Threat leads the full-disclosure line** (`belief.threat.envelope_for`,
    called on each member's own `Contact.classification` -- the
    no-omniscience boundary is upstream of this call, in `envelope_for`
    itself): the member with the widest resolvable engagement envelope
    leads with `"Danger, {type}."`, and every other member's composition
    follows as `"Also {composition}"`.

    **With no threat-capable member, the quantity word tracks classification
    specificity, the same rule `_cardinality_phrase` already applies to a
    single contact's own count clause -- never a precise count paired with
    a vague class, never a vague count paired with a precise one** (user's
    rule: count precision tracks classification specificity, across a
    group's members as within one contact's cardinality). A two-member
    group is the only size worded specially:

    - **Undifferentiated** (every member still at `presence`/`unknown`
      level -- nothing precise is known to speak): `"Couple {contacts}"`
      for a pair, the bare word `"Group"` for three or more. The pair's
      hedge word is `_cardinality_phrase(2, 2)` -- the identical register
      call, bare stem and all, that a single contact's own count clause
      uses for a lo-2-hi-3 interval -- because the quantity being hedged
      is genuinely the same kind of vague count. Three-or-more stays the
      bare word: there is no count to hedge, just a group Petrovich
      believes in as one thing.
    - **Differentiated, and every member shares one classification** (a
      real, identical class/type across the whole group): `"Pair of
      {plural}"` for a pair (e.g. *"Pair of T-72s"*) -- the exact-count form
      of the same word, earned because the classification being counted is
      itself exact. Three or more homogeneous members go through
      `_group_composition_clause`'s `_SPOKEN_NUMBERS` ladder (`"Three
      T-72s"`).
    - **Differentiated but mixed** (a real classification exists, but not
      every member shares it): `_group_composition_clause` --
      `"Armor and truck"` already names each member exactly once, with
      no quantity word to pick between at all and no indefinite article
      on either.

    A sentence never reaches for both "pair" and "couple" together,
    because the classification specificity that selects one rules out the
    other -- this is one ladder with two rungs, not two competing
    vocabularies needing a tiebreak.

    Clock/range are taken from the group's nearest member (`_contact_report_
    text`'s single-contact convention, restated here since a group has no
    such helper of its own); a trailing `", moving {compass}"` clause
    (*"that column, now 2 o'clock, three kilometres, still moving north"*)
    is appended when `Group.movement_state == "moving"`, a heading is
    established, and the group's `extent_m` clears the unconditional
    spoken-extent guard (`_GROUP_SPOKEN_EXTENT_GUARD_M`); and a trailing
    `", watched"` is appended when any member is under `watch`/`priority`
    attention -- the group-level analogue of a single contact's own
    trailing motion clause. **None of these three clauses/trailing-words is
    attached to a delta branch** (the user's worked examples --
    `"Now leading: SRSAM."`, `"Shilka, in 2 o'clock group"` -- carry no
    separate range figure, direction, or watched marker): the leader-delta
    carries no positional clause at all, and the membership-delta's own
    `", in {clock} o'clock group"` suffix already is its positional
    clause."""
    member_facts = _group_member_facts(store, group, now_sim, enrichment)
    if member_facts is None:
        return None
    member_contacts = _member_contacts_for(store, member_facts)
    leading_index = _leading_index(member_contacts)
    leading_contact_id = (
        member_contacts[leading_index].id if leading_index is not None else None
    )
    differentiated = _is_differentiated(member_facts)

    never_spoken = group.last_spoken_signature is None
    leader_changed = (
        leading_contact_id is not None
        and leading_contact_id != group.last_spoken_leading_contact_id
    )
    first_differentiation = not group.last_spoken_differentiated and differentiated

    current_member_ids = frozenset(contact.id for contact in member_contacts)

    # Never-spoken, but some/all current members' own content already
    # reached the pilot some other way -- see this function's own
    # docstring, branch 1's sub-cases. `already_reported_contact_ids is
    # None` (the default, no caller opinion) always takes the ordinary
    # full-disclosure path below, unchanged.
    already_reported_now: frozenset[str] = frozenset()
    if never_spoken and already_reported_contact_ids is not None:
        already_reported_now = current_member_ids & already_reported_contact_ids
    never_spoken_fully_covered = (
        never_spoken
        and already_reported_contact_ids is not None
        and already_reported_now == current_member_ids
    )
    never_spoken_partially_covered = (
        never_spoken and already_reported_now and not never_spoken_fully_covered
    )

    if never_spoken_fully_covered:
        # Every current member was already told about individually (or
        # via a merge-echo-suppressed duplicate) -- the grouping itself is
        # not news. Silent, not a candidate.
        return None

    delta_members: list[dict[str, object]] = []
    if never_spoken_partially_covered:
        known_classes = {
            _classification_key(facts)
            for facts in member_facts
            if facts["id"] in already_reported_now
            and _classification_level(facts) not in ("presence", "unknown")
        }
        unreported_ids = current_member_ids - already_reported_now
        for facts in member_facts:
            if facts["id"] not in unreported_ids:
                continue
            if _classification_level(facts) in ("presence", "unknown"):
                continue
            key = _classification_key(facts)
            is_new_class = key not in known_classes
            is_air_defence_repeat = not is_new_class and _is_air_defence(facts)
            if is_new_class or is_air_defence_repeat:
                delta_members.append(facts)
    elif not (never_spoken or leader_changed or first_differentiation):
        new_arrival_ids = current_member_ids - group.last_spoken_member_contact_ids
        known_classes = {
            _classification_key(facts)
            for facts in member_facts
            if facts["id"] in group.last_spoken_member_contact_ids
            and _classification_level(facts) not in ("presence", "unknown")
        }
        for facts in member_facts:
            if facts["id"] not in new_arrival_ids:
                continue
            if _classification_level(facts) in ("presence", "unknown"):
                continue
            key = _classification_key(facts)
            is_new_class = key not in known_classes
            is_air_defence_repeat = not is_new_class and _is_air_defence(facts)
            if is_new_class or is_air_defence_repeat:
                delta_members.append(facts)

    if never_spoken_partially_covered:
        if not delta_members:
            # Nothing among the unreported members clears the
            # worth-announcing filter -- silent, same as the "otherwise"
            # branch below gives a later tick's non-worth-announcing
            # arrival.
            return None
        text, content_signature = _render_member_delta_clause(
            delta_members, member_facts
        )
    elif never_spoken or first_differentiation:
        text, content_signature = _render_full_group_composition(
            member_facts, leading_index, differentiated, group
        )
    elif leader_changed:
        assert leading_index is not None
        leading_classification = member_facts[leading_index]["classification"]
        assert isinstance(leading_classification, dict)
        leading_word = _unit_type_display(
            leading_classification.get("value"), leading_classification.get("level")
        )
        text = f"Now leading: {leading_word}."
        content_signature = text
    elif delta_members:
        text, content_signature = _render_member_delta_clause(
            delta_members, member_facts
        )
    else:
        return None

    return OutgoingSpeech(
        text=text, template="contact_report", content_signature=content_signature
    )


def _render_lifecycle_text(result: ContactResult, event: Event) -> str | None:
    """The per-kind template text for one lifecycle/classification event,
    or `None` for a kind with no template (see module docstring's "Which
    lifecycle kinds get a template"). `CONTACT_DETECTED`/`CONTACT_REACQUIRED`
    speak the shared `_contact_report_text` positional-callout format
    directly, with no id spoken. `CONTACT_LOST` has no template at all --
    there is no current position to report. `CONTACT_CLASSIFICATION_CHANGED`
    speaks a position-bearing identification line built from the contact's
    *current* `facts["classification"]` via `_unit_type_display` (not the
    raw `event.classification` enum string). `CONTACT_CARDINALITY_CHANGED`
    gets no template either: a bare cardinality move is not worth
    interrupting for at this hedged register. The event is real, logged,
    and visible to `poll_events`/the debug console; it simply never
    renders to speech."""
    if event.kind == CONTACT_DETECTED or event.kind == CONTACT_REACQUIRED:
        return _contact_report_text(result["facts"])
    if event.kind == CONTACT_LOST:
        return None
    if event.kind == CONTACT_CLASSIFICATION_CHANGED:
        classification = result["facts"]["classification"]
        assert isinstance(classification, dict)
        unit_type = _unit_type_display(
            classification.get("value"), classification.get("level")
        )
        relative_now = result["facts"].get("relative_now")
        if relative_now is not None:
            assert isinstance(relative_now, dict)
            clock = relative_now["clock_position"]
            range_m = relative_now["range_m"]
            assert isinstance(range_m, float)
            lead = _identification_lead(classification.get("value"), unit_type)
            return (
                f"{lead} {clock} o'clock, {_format_range_km(range_m)} is {unit_type}."
            )
        return f"{_identification_lead(classification.get('value'), unit_type)} is {unit_type}."
    if event.kind == CONTACT_CARDINALITY_CHANGED:
        return None
    if event.kind == CONTACT_MOTION_CHANGED:
        # Watched-only (gated by `belief.callouts.CalloutScheduler.tick`,
        # not here; this function only renders). `event.motion` is `None`
        # only when `current is None`, which `belief.events.motion_event_
        # kind` already refuses to fire an event for -- reachable here only
        # if a caller routed a motion event through this function directly,
        # so this is defensive, not a real path.
        if event.motion is None:
            return None
        return _contact_report_text(result["facts"], event_clause=event.motion)
    if event.kind == CONTACT_RANGE_CROSSED:
        # The wording carries *which direction* the range band crossed (user's
        # rule, from flying it). Without that, a *belief update about a
        # contact he is not currently looking at* is word-for-word
        # indistinguishable from a fresh sighting -- heard while a
        # commanded `scan right` was in force, it reads as a detection
        # defect. The band alone cannot say which way it moved, because
        # the pilot does not hold the previous one in his head.
        #
        # The direction needs no new state: the event already snapshots
        # the band either side of the crossing, which is what
        # `belief.contacts`' range block compared to decide the event
        # fires at all.
        if event.range_band is None or event.previous_range_band is None:
            # Defensive only: `belief.events.range_crossing_event` never
            # emits this kind without both bands. Falling back to the bare
            # form is better than saying a direction we cannot support.
            return _contact_report_text(result["facts"])
        closing = event.range_band < event.previous_range_band
        lead = "Getting closer, " if closing else "Moving away, "
        return _contact_report_text(result["facts"], lead=lead)
    if event.kind == CONTACT_BURNING_SEEN:
        # The accepted wording, deliberately its own bespoke line rather
        # than `_contact_report_text`: that helper's generic form would
        # say "ground, two o'clock, far" for a `PRESENCE`-level contact
        # (`_unit_type_display`'s `"presence"` branch), not "something
        # burning" -- and would append a range the accepted wording does
        # not carry. No `_identification_lead`/unit-type claim either: this
        # is detection-only (module docstring on `check_visibility`'s
        # emitter bypass), never attribution (`"we got it"`/`"target
        # destroyed"` are forbidden -- user's rule).
        relative_now = result["facts"].get("relative_now")
        if relative_now is None:
            # No current bearing to report -- this line only makes sense
            # pointed at a clock position; silently say nothing rather
            # than a directionless "something burning" that invents a
            # look that was not taken.
            return None
        assert isinstance(relative_now, dict)
        clock = relative_now["clock_position"]
        return f"Something burning, {clock} o'clock."
    if event.kind == CONTACT_FIRING_SEEN:
        # The accepted wording for the bypass-needed case: detection-only,
        # no unit-type claim, no range (the literal word "far" instead of
        # a figure -- this is a `PRESENCE`-tier emitter-bypass admission,
        # so a precise range would overclaim what was actually perceived).
        # Silently says nothing when there is no current bearing to report,
        # the same "do not invent a look that was not taken" reasoning
        # `CONTACT_BURNING_SEEN` above follows.
        #
        # `event.firing_visible` is a third wording: a unit admitted
        # *without* the bypass is already carrying a real classification,
        # so it is reported the ordinary way -- `_contact_report_text`'s
        # ordinary unit-type/clock/range line -- with `"firing"` appended
        # in place of the (suppressed) motion clause via `event_clause`,
        # never alongside the muzzle-flash-only "something... far"
        # wording, which stays reserved for the bypass-needed case.
        relative_now = result["facts"].get("relative_now")
        if relative_now is None:
            return None
        assert isinstance(relative_now, dict)
        clock = relative_now["clock_position"]
        if event.targets_ownship:
            return f"Taking fire, {clock} o'clock."
        if event.firing_visible:
            return _contact_report_text(result["facts"], event_clause="firing")
        return f"Something firing, {clock} o'clock, far."
    if event.kind == CONTACT_ENGAGEMENT_CHANGED:
        # The two wordings, taken from `docs/concept/STATE_TRANSITIONS.md`'s
        # own "danger <unit> <where>"/"safe from <unit> <where>" rather
        # than invented. `lead` already carries its own trailing
        # punctuation/spacing, per `_contact_report_text`'s own docstring.
        if event.engaged is None:
            return None
        lead = "Danger, " if event.engaged else "Safe from "
        return _contact_report_text(result["facts"], lead=lead)
    if event.kind == CONTACT_RELOCATED:
        # Provisional wording -- deliberately *not* `_contact_report_text`,
        # which always leads with the unit-type word: this line's subject
        # is the group Petrovich already knows about, so it leads with
        # "that group" instead. No unit-type claim, no identification lead
        # -- A's own classification was already spoken when it was first
        # announced.
        relative_now = result["facts"].get("relative_now")
        if relative_now is None:
            # No current bearing to report -- say nothing rather than a
            # directionless "now ..." (same "do not invent a look that
            # was not taken" reasoning `CONTACT_BURNING_SEEN` follows).
            return None
        assert isinstance(relative_now, dict)
        clock = relative_now["clock_position"]
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        return f"That group, now {clock} o'clock, {_format_range_km(range_m)}."
    if event.kind == CONTACT_ABSENT:
        # A fixed line, no position: the whole point is that A is no longer
        # believed to be where it was, so there is no current place to
        # report.
        return "That group is no longer at its last place."
    return None


def route_event(
    store: ContactStore,
    event: Event | UrgentCall,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> OutgoingSpeech | None:
    """The outbound routing gate (see module docstring). Returns the speech
    to say, or `None` if there is nothing to say (a lifecycle kind with no
    template, or a contact that no longer exists)."""
    if isinstance(event, UrgentCall):
        return OutgoingSpeech(
            text=event.text,
            template="threat_reaction",
            bypass_gate=True,
            urgency="critical",
        )

    result = describe_contact(store, event.contact_id, now_sim, enrichment=enrichment)
    if result is None:
        return None
    text = _render_lifecycle_text(result, event)
    if text is None:
        return None
    acknowledge_event(store, event.id)
    return OutgoingSpeech(text=text, template="lifecycle_event")
