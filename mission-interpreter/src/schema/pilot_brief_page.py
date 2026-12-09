"""Builds the pilot brief page's JSON payload (`plans/mi-brief-prose/
plan.md` Stage 6) from a stored `MissionUnderstanding` -- plain JSON
dict, same convention `service.briefing_text` already established (that
module's own docstring: reconstructing real dataclass instances from
the stored JSON would be a second, parallel deserializer no other
reader needs). `service.server`'s `GET /brief/current` handler is the
one caller; it fills in `"images"` from the separately-stored
`images.json` afterwards (`build_pilot_brief_json` always returns `[]`
for that key -- images are never part of `understanding.json`, see
`service.store`'s own module docstring).

**Code owns facts; the page filters, the data doesn't** -- every known
own-side `FriendlyFlight`/`FriendlyGround` stays in `understanding.json`
regardless of `relevant`; this is the *one* place that drops the
non-relevant ones, and only for this page (plan Invariants, alignment
Finding 2, carried forward from Stage 3/4).

Section order follows the explore notes' own accepted layout (mock 9,
2026-12-08), amended by the first real-flight feedback the same day
(`docs/acceptance/2026-12-08-brief-page-feedback.md`): Mission, Flight,
Loadout, Threat, Allied operations (renamed from "Allied flights",
including Friendly ground), Comms, Navigation plan (own frame), Navaids
(renamed from "NDBs"), Weather, Take off and departure, Radio presets --
reflected in this dict's own key order, which `static/index.html` walks
directly rather than re-deciding."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from filter.type_prior import CoalitionTypePrior
from miz.radio_presets import (
    ZERO_BASED_RADIOS,
    channels_for_frequency,
    cockpit_radio_name,
    shifted_channel,
)
from miz.weapon_short_names import loadout_display_items
from schema.threat_line import build_threat_line

#: A frequency is a number immediately followed by "MHz" -- with or
#: without a decimal part (2026-12-08 brief-comms feedback: a
#: whole-number frequency written as "124 MHz" was never read, only
#: "124.550" matched, because this used to require a decimal point).
#: The `(?=...MHz\b)` lookahead is what still keeps a bare channel
#: number ("channel 9") or a callsign/waypoint token ("38th", "WP2")
#: from ever matching as if it were a frequency -- those are never
#: followed by "MHz", so the lookahead alone is the guard, not the
#: presence of a decimal point. This still carries the required fix,
#: `plans/mi-brief-prose/plan.md`'s review-stages4-6.md: "channel
#: numbers on the page come from code, not the model" -- the frequency
#: is matched here only to look a channel up against the mission
#: file's own presets (`_resolved_channels`/`_split_comms_line`), never
#: to let the model's own prose claim the channel number.
_FREQUENCY_RE = re.compile(r"\b\d+(?:\.\d+)?(?=\s*MHz\b)", re.IGNORECASE)

#: The model's own band word, dropped from a cleanly-split comms line
#: once a radio is shown in its place (2026-12-08 brief-comms feedback,
#: item 2: "Drop the model's band word (VHF/UHF/FM/AM) when a radio is
#: shown").
_BAND_WORDS: frozenset[str] = frozenset({"VHF", "UHF", "FM", "AM"})

#: `_split_comms_line`'s own segment separator -- a hyphen or en dash,
#: each surrounded by one space, same as every worked example (2026-12-08
#: late follow-up: "Split on the ' - ' / ' – ' separators"). Segments are
#: classified by content (see `_split_comms_line`), not by position, so
#: an extra segment (the Springfield mission's own "call sign Almakfir")
#: between the name and the frequency no longer breaks the split.
#: Em dash too (2026-12-09 review round 5: a later model generation of
#: the Outpost reading writes " — ").
_COMMS_SEGMENT_SEP_RE = re.compile(" [-–—] ")

#: A comms-line segment that is exactly "<number> MHz" -- anchored
#: full-match, not a search, so a segment carrying extra text beyond
#: that (the older mission's own "127.5 MHz, R-863 radio, ch 0") is
#: rejected and falls back to `_comms_item_fallback` rather than being
#: parsed wrong.
_COMMS_FREQ_SEGMENT_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*MHz\s*$", re.IGNORECASE)

#: A "call sign <X>"-shaped segment -- folded into `name`, never taken
#: as the purpose, whatever the candidate count (review-round4.md's
#: required fix: the real CSAR reading's own "Middle Zone Controller
#: (up to 75 km from airbase) - call sign Volga - 119.700 MHz" has only
#: one candidate between name and frequency, and the "sole candidate is
#: the purpose" rule used to take it verbatim, putting a callsign in
#: the "What for" column). Classified by content, same as everything
#: else `_split_comms_line` sorts, so this applies before candidate
#: count is even considered.
_COMMS_CALLSIGN_SEGMENT_RE = re.compile(r"^call\s*sign\s+\S", re.IGNORECASE)

#: A purpose segment's own leading "for " -- always stripped, since the
#: Comms table's own column is "What for" (main loop, 2026-12-09, after
#: the Springfield replay showed "for ground contact" beside "Rayak control
#: contact" in one table). With several candidate segments, the one that
#: starts with "for " is the purpose (2026-12-08 late follow-up: "Rayak-
#: Control - call sign Almakfir - 124.500 MHz - for Rayak control contact
#: (R-863 Channel 6)." -> purpose "Rayak control contact").
_COMMS_PURPOSE_FOR_RE = re.compile(r"^for\s+", re.IGNORECASE)

#: A frequency segment with the purpose after a colon -- "118.500 MHz:
#: air traffic control for the airbase." (2026-12-09, the Mi-24P Outpost
#: campaign's Khmeimim reading: every comms line had this shape, so none
#: split and the whole line landed in NAME). Split into a frequency
#: segment and a purpose segment before classification.
_COMMS_FREQ_COLON_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?\s*MHz)\s*:\s*(\S.*)$", re.IGNORECASE
)

#: The model's own parenthetical remark about a radio -- "(R-863 channel
#: not named here)" (same reading). Stripped, like
#: `_MODEL_RADIO_CHANNEL_RE`, only when code resolved a channel for the
#: line: code's own fact then replaces whatever the model said about it.
_MODEL_RADIO_PAREN_RE = re.compile(
    r"\s*\(\s*(?:"
    + "|".join(re.escape(name) for name in sorted(ZERO_BASED_RADIOS))
    + r")\b[^)]*\)",
    re.IGNORECASE,
)

#: A navaid line's own frequency -- "NDB Al Hanadi - 414 kHz"
#: (2026-12-09, user: "format navaids into table | name (wrapped) |
#: frequency | MGRS |").
_NAVAID_FREQ_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kHz|MHz)\b", re.IGNORECASE)

#: The model's own radio/channel wording, written right beside a
#: frequency the model was given -- two forms seen in real missions so
#: far: "R-863 radio, ch 0" (review follow-up, 2026-12-08: the Skala
#: comms line showed this from the model's own text *and* the code-
#: appended "[R-863 ch0]" tag -- the same fact twice) and "(R-863
#: Channel 6)" (2026-12-08 late follow-up, the Springfield mission's own
#: Rayak-Control line). Stripped from the line, together with a leading
#: comma/opening-paren, only when code actually resolved a channel for
#: that line's own frequency ("file over prose": the model's wording is
#: removed because code's own fact replaces it, never because the
#: model's wording looks wrong on its own). Radio names come from
#: `miz.radio_presets.ZERO_BASED_RADIOS` -- the closed set of radios
#: this project models -- rather than a second hand list.
_MODEL_RADIO_CHANNEL_RE = re.compile(
    r"\(?,?\s*(?:"
    + "|".join(re.escape(name) for name in sorted(ZERO_BASED_RADIOS))
    + r")"
    r"\s+(?:radio,?\s*ch\.?\s*|channel\s*)\d+\)?",
    re.IGNORECASE,
)

#: A text-named contact's own "callsign <token>" mention (2026-12-08
#: brief-page feedback, item 7's amendment: "match the text line to its
#: table row ... callsign first"). The real CSAR mission's own comms
#: text writes it both bare (`"callsign 803"`) and quoted
#: (`"callsign 'Skala'"`); this module only ever matches the bare form
#: against a `FriendlyFlight.callsign`, since a quoted callsign never
#: belongs to a tracked flight (it is a person/FARP contact, handled by
#: `_FREQUENCY_RE` or left as a note).
_CALLSIGN_RE = re.compile(r"callsign\s+'?([\w-]+)'?", re.IGNORECASE)

#: The player's own flight describing itself (e.g. "Second pair of
#: Mi-24P (lead 218, player 220) - own flight.") -- belongs with the
#: Flight line, not the Allied operations table (amendment, 2026-12-08:
#: "drop it or attach its role to the Flight line if it says something
#: more than 'own flight'").
_OWN_FLIGHT_RE = re.compile(r"\bown flight\b", re.IGNORECASE)

#: A count word in a text-named contact's own description -- the
#: fallback match when no `callsign` token is given or it names no known
#: row (the real mission's own "First pair of Mi-24P (callsign 255)"
#: text names a callsign ("255") that matches no table row at all; the
#: DCS editor's own callsign for that pair is "111" -- amendment's own
#: words: "the text's callsign can differ from the editor's"). Used only
#: to disambiguate when more than one unmatched row shares a type.
_COUNT_WORDS: dict[str, int] = {"pair": 2, "pairs": 2, "single": 1, "lone": 1}


def build_pilot_brief_json(understanding: Mapping[str, Any]) -> dict[str, Any]:
    facts = _tagged_value(understanding.get("briefing_facts")) or {}
    narrative = _tagged_value(understanding.get("narrative"))
    type_priors = _type_priors(understanding.get("type_prior"))
    own_side = facts.get("side")

    threat = build_threat_line(
        type_priors, own_side, narrative.get("threat") if narrative else None
    )

    raw_flights = facts.get("friendly_flights")
    comms_items, roles, allied_notes, own_flight_note = _split_comms(
        narrative.get("comms") if narrative else None,
        facts.get("radio_presets"),
        facts.get("ownship_unit_type"),
        raw_flights,
    )

    return {
        "mission_name": facts.get("mission_name"),
        "mission_summary": narrative.get("mission_summary") if narrative else None,
        "flight": _flight(facts, own_flight_note),
        "loadout": _loadout(facts.get("loadout"), facts.get("ownship_unit_type")),
        "threat": threat,
        "allied_operations": {
            "flights": _allied_flights(raw_flights, roles),
            "notes": allied_notes,
        },
        "friendly_ground": _friendly_ground(facts.get("friendly_ground")),
        "comms": comms_items,
        "nav_table": _nav_table(facts.get("nav_table")),
        "navaids": [
            _navaid_item(line)
            for line in _string_list(narrative.get("ndbs") if narrative else None)
        ],
        "weather": facts.get("weather"),
        "departure": _departure(facts),
        "radio_presets": _radio_presets_cockpit(
            facts.get("radio_presets"), facts.get("ownship_unit_type")
        ),
        # Filled in by `service.server`'s caller from the separately
        # stored `images.json` -- see module docstring.
        "images": [],
    }


def _tagged_value(tagged: Any) -> Mapping[str, Any] | None:
    """Unwraps a stored `Tagged[...]`'s own JSON shape (`{"value": ...,
    ...}`) down to its `value` -- mirrors `service.runs._tagged_value`
    exactly (same small, private helper reused by both readers of this
    stored JSON shape; not imported from there to avoid a `service` ->
    `schema` dependency the other way around)."""
    if isinstance(tagged, Mapping):
        value = tagged.get("value")
        if isinstance(value, Mapping):
            return value
    return None


def _string_list(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    return [item for item in raw if isinstance(item, str)]


def _comms_item(
    line: str, presets: Mapping[str, Any] | None, unit_type: str | None
) -> dict[str, Any]:
    """One `narrative.comms` line, as a `{"name", "radio_channel",
    "purpose", "frequency"}` row for the Comms table (2026-12-08
    brief-comms feedback round 3: "format comms list into table as
    well ... put the split pieces into the page JSON as fields rather
    than re-parsing text in the browser"). The model's own radio/channel
    wording (either form `_MODEL_RADIO_CHANNEL_RE` matches) is stripped
    first, same as the fallback path always did, so a line like the real
    CSAR mission's own "... 127.5 MHz, R-863 radio, ch 0 - FARP contact."
    cleanly splits too (review follow-up, 2026-12-08: stripping only
    *after* trying the split left that line stuck on the fallback path,
    since the model's own wording broke the frequency segment's clean
    "<number> MHz" shape). Tries
    the clean "<name> | <radio> <channel(s)> | <what for> | <frequency>"
    rebuild on the stripped line next (`_split_comms_line`, brief-comms
    feedback item 2 -- "the R-863/828 channel is more important than
    frequency"); a line that still cannot be split that way falls back
    to `_comms_item_fallback`, which puts the whole line in the row's
    own `name` field (per the task's own "(or sits in the name
    column)") rather than losing text or mis-splitting it."""
    channels = _resolved_channels(line, presets, unit_type)
    stripped = (
        _MODEL_RADIO_PAREN_RE.sub("", _MODEL_RADIO_CHANNEL_RE.sub("", line))
        if channels
        else line
    )
    split = _split_comms_line(stripped, presets, unit_type)
    if split is not None:
        return split
    return _comms_item_fallback(line, channels)


def _resolved_channels(
    line: str, presets: Mapping[str, Any] | None, unit_type: str | None
) -> list[str]:
    """Every `"<radio> ch<n>"` fact the mission file's own radio presets
    give for any frequency `_FREQUENCY_RE` finds in `line` -- shared by
    `_comms_item`'s pre-split strip and `_comms_item_fallback`, which
    both need the same resolved set."""
    channels: list[str] = []
    for token in _FREQUENCY_RE.findall(line):
        for name, channel in channels_for_frequency(presets, unit_type, float(token)):
            label = f"{name} ch{channel}"
            if label not in channels:
                channels.append(label)
    return channels


def _split_comms_line(
    line: str, presets: Mapping[str, Any] | None, unit_type: str | None
) -> dict[str, Any] | None:
    """Splits `line` into the Comms table's own `{"name",
    "radio_channel", "purpose", "frequency"}` row -- `radio_channel`
    empty when nothing in `presets` resolves (2026-12-08 brief-comms
    feedback round 3: "radio/channel column empty when no preset
    matches") -- when it cleanly splits into exactly those parts on
    `_COMMS_SEGMENT_SEP_RE`; `None` otherwise, so the caller can fall
    back rather than guess. Code facts (the radio/channel) win over the
    model's own band word, which is dropped once a radio is shown
    (`_BAND_WORDS`).

    Segments are classified by content, not position (2026-12-08 late
    follow-up: the Springfield mission's own "Rayak-Control - call sign
    Almakfir - 124.500 MHz - for Rayak control contact (R-863 Channel
    6)." puts the frequency third, not second, because of the extra
    "call sign" segment between name and frequency). The first segment
    is always the name; among the rest, the one that fully matches
    `_COMMS_FREQ_SEGMENT_RE` is the frequency, a bare band word is
    dropped, and whatever is left are "purpose candidates" -- except a
    `_COMMS_CALLSIGN_SEGMENT_RE`-shaped candidate, which is never a
    purpose candidate at all and always folds into the name, whatever
    the remaining candidate count (the CSAR reading's own sole-
    candidate "call sign Volga" line). Of what remains: with one
    candidate, it is the purpose, used verbatim. With more than one, the
    candidate starting "for " is the purpose (`_COMMS_PURPOSE_FOR_RE`
    strips that prefix -- the "What for" column already says "for");
    every other candidate is folded into the name, in parentheses, in
    the order it appeared (the Rayak line's own "call sign Almakfir").
    If nothing remains once callsign segments are folded out, `purpose`
    is empty (acceptable when the only candidate was a callsign). No
    frequency returns `None`; a bare "<name> - <freq> MHz" line (2026-12-09,
    the CSAR "Wingman - 119.700 MHz") splits with an empty purpose."""
    segments: list[str] = []
    for segment in _COMMS_SEGMENT_SEP_RE.split(line):
        colon = _COMMS_FREQ_COLON_RE.match(segment)
        if colon is not None:
            segments.extend((colon.group(1), colon.group(2).strip()))
        else:
            segments.append(segment.strip())
    if len(segments) < 2:
        return None
    name = segments[0]
    if not name:
        return None

    freq_text: str | None = None
    candidates: list[str] = []
    for segment in segments[1:]:
        if freq_text is None:
            freq_match = _COMMS_FREQ_SEGMENT_RE.match(segment)
            if freq_match is not None:
                freq_text = freq_match.group(1)
                continue
        if segment.upper() in _BAND_WORDS:
            continue
        candidates.append(segment)
    if freq_text is None:
        return None

    extra_name_parts: list[str] = []
    purpose_candidates: list[str] = []
    for candidate in candidates:
        if _COMMS_CALLSIGN_SEGMENT_RE.match(candidate):
            extra_name_parts.append(candidate)
        else:
            purpose_candidates.append(candidate)

    if not purpose_candidates:
        purpose_text = ""
    elif len(purpose_candidates) == 1:
        purpose_text = purpose_candidates[0]
    else:
        chosen: str | None = None
        for candidate in purpose_candidates:
            for_match = _COMMS_PURPOSE_FOR_RE.match(candidate)
            if chosen is None and for_match is not None:
                chosen = candidate[for_match.end() :]
            else:
                extra_name_parts.append(candidate)
        # No candidate starts with "for " -- not seen in any real
        # mission's comms text so far; the last one is taken as the
        # purpose rather than guessing further.
        purpose_text = chosen if chosen is not None else extra_name_parts.pop()

    purpose = _COMMS_PURPOSE_FOR_RE.sub("", purpose_text.strip())
    purpose = purpose.rstrip(".").strip()
    if extra_name_parts:
        name = name + " (" + ", ".join(extra_name_parts) + ")"

    grouped: dict[str, list[str]] = {}
    for radio_name, channel in channels_for_frequency(
        presets, unit_type, float(freq_text)
    ):
        grouped.setdefault(radio_name, []).append(channel)
    radio_channel = ", ".join(
        f"{radio_name} " + ", ".join(f"ch{channel}" for channel in channels)
        for radio_name, channels in grouped.items()
    )

    if radio_channel:
        first, _, rest = name.partition(" ")
        if rest and first.upper() in _BAND_WORDS:
            name = rest

    return {
        "name": name,
        "radio_channel": radio_channel,
        "purpose": purpose,
        "frequency": f"{freq_text} MHz",
    }


def _navaid_item(line: str) -> dict[str, Any]:
    """One `narrative.ndbs` line as a `{"name", "frequency", "mgrs"}` row
    (2026-12-09, user: "format navaids into table | name (wrapped) |
    frequency | MGRS |"). The frequency is split out only when the line
    names exactly one; otherwise the whole line stays in `name`. `mgrs`
    is always `None` for now: designer-added beacons have no readable
    position, and matching theatre beacons by frequency is MI-B8 (user
    chose "Table now, MGRS later")."""
    text = line.strip().rstrip(".").strip()
    matches = list(_NAVAID_FREQ_RE.finditer(text))
    if len(matches) != 1:
        return {"name": text, "frequency": "", "mgrs": None}
    match = matches[0]
    name = (text[: match.start()] + text[match.end() :]).replace("()", "")
    name = name.strip(" -–—:,")
    if not name:
        return {"name": text, "frequency": "", "mgrs": None}
    unit = "kHz" if match.group(2).lower() == "khz" else "MHz"
    return {"name": name, "frequency": f"{match.group(1)} {unit}", "mgrs": None}


def _comms_item_fallback(line: str, channels: list[str]) -> dict[str, Any]:
    """One `narrative.comms` line that `_split_comms_line` could not
    cleanly rebuild even after `_comms_item`'s own pre-split strip
    (already verbatim-number checked by `synth.synthesize` -- see that
    module's docstring). The whole line -- with the model's own "<radio>
    radio, ch <n>" wording stripped and a resolved "[<radio> ch<n>]" tag
    appended when a channel was found, same as this project's prior
    display -- sits in the row's own `name` field, per 2026-12-08
    brief-comms feedback round 3's own "(or sits in the name column)":
    the `radio_channel`/`purpose`/`frequency` columns are left empty
    rather than guessed at from text that didn't cleanly split. The
    channel number is always code's, never the model's own prose claim
    about it ("file over prose" -- explore notes, 2026-12-07; required
    fix, `plans/mi-brief-prose/plan.md`'s review-stages4-6.md)."""
    text = _MODEL_RADIO_CHANNEL_RE.sub("", line) if channels else line
    if channels:
        text += " [" + ", ".join(channels) + "]"
    return {"name": text, "radio_channel": "", "purpose": "", "frequency": ""}


def _role_text(line: str) -> str:
    """The "what they do" phrase of a text-named contact line -- the
    text after its own first " - " (every worked example is `"<who/
    where> - <role>."`), falling back to the whole line, stripped of a
    trailing period, when there is no dash to split on."""
    _, _, rest = line.partition(" - ")
    text = rest if rest else line
    return text.strip().rstrip(".")


def _flight_candidate(
    flight: Any, matched_ids: set[object]
) -> tuple[str | None, str | None, int | None, object] | None:
    """`None` for a flight that cannot receive a matched role: already
    matched by an earlier line, or not `relevant` -- a role attached to
    a row the page never shows would just lose the information, so a
    line naming a non-relevant flight is left as a note instead (see
    `_split_comms`)."""
    if not isinstance(flight, Mapping) or not flight.get("relevant"):
        return None
    group_id = flight.get("group_id")
    if group_id in matched_ids:
        return None
    return (
        flight.get("callsign"),
        flight.get("aircraft_type"),
        flight.get("count"),
        group_id,
    )


def _match_flight_line(
    line: str, flights: Sequence[Any], matched_ids: set[object]
) -> object | None:
    """The `group_id` of the `FriendlyFlight` `line` describes, or
    `None` if it names none -- callsign first (`_CALLSIGN_RE`), falling
    back to an unambiguous type+count match among rows not already
    matched by an earlier line. Never guesses when more than one
    unmatched row shares a type (amendment, 2026-12-08: "if still
    ambiguous, keep the line under the table rather than guessing")."""
    candidates = [
        c for c in (_flight_candidate(f, matched_ids) for f in flights) if c is not None
    ]
    callsign_token = _CALLSIGN_RE.search(line)
    if callsign_token is not None:
        token = callsign_token.group(1)
        for callsign, _aircraft_type, _count, group_id in candidates:
            if callsign is not None and str(callsign) == token:
                return group_id

    lowered = line.lower()
    count_hint: int | None = None
    for word, number in _COUNT_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            count_hint = number
            break
    type_matches = [
        group_id
        for _callsign, aircraft_type, count, group_id in candidates
        if isinstance(aircraft_type, str)
        and aircraft_type.lower() in lowered
        and (count_hint is None or count == count_hint)
    ]
    if len(type_matches) == 1:
        return type_matches[0]
    return None


def _split_comms(
    raw: Any,
    radio_presets: Any,
    ownship_unit_type: Any,
    friendly_flights: Any,
) -> tuple[list[dict[str, Any]], dict[object, str], list[str], str | None]:
    """Splits `narrative.comms` into: the lines with a frequency (stay in
    Comms, resolved against the file's own radio presets); the
    text-named contacts matched to an Allied-operations table row (their
    "what they do" phrase becomes that row's own `role`, keyed by
    `group_id`); the ones matched to no row (returned as plain notes
    under the Allied operations table); and the player's own "own
    flight" self-description, if it says more than that (amendment,
    2026-12-08, item 7/3)."""
    presets = radio_presets if isinstance(radio_presets, Mapping) else None
    unit_type = ownship_unit_type if isinstance(ownship_unit_type, str) else None
    flights = friendly_flights if isinstance(friendly_flights, Sequence) else ()

    comms_items: list[dict[str, Any]] = []
    roles: dict[object, str] = {}
    notes: list[str] = []
    own_flight_note: str | None = None
    matched_ids: set[object] = set()

    for line in _string_list(raw):
        if _FREQUENCY_RE.search(line):
            comms_items.append(_comms_item(line, presets, unit_type))
            continue
        if _OWN_FLIGHT_RE.search(line):
            role = _role_text(line)
            if role.strip().lower() != "own flight":
                own_flight_note = role
            continue
        group_id = _match_flight_line(line, flights, matched_ids)
        if group_id is not None:
            matched_ids.add(group_id)
            roles[group_id] = _role_text(line)
            continue
        notes.append(line)

    return comms_items, roles, notes, own_flight_note


def _type_priors(raw: Any) -> tuple[CoalitionTypePrior, ...]:
    """Reconstructs `CoalitionTypePrior` instances from their stored
    `Tagged[...]` JSON list -- a few known fields on one small, frozen
    dataclass to satisfy `schema.threat_line.build_threat_line`'s own
    signature, not a general deserializer (`service.store`'s own
    "never reconstructed dataclasses" posture is about the *whole*
    `MissionUnderstanding` tree, not a single three-field value type)."""
    if not isinstance(raw, Sequence):
        return ()
    priors: list[CoalitionTypePrior] = []
    for tagged in raw:
        value = _tagged_value(tagged)
        if value is None:
            continue
        side = value.get("side")
        categories = value.get("categories")
        if not isinstance(side, str) or not isinstance(categories, Sequence):
            continue
        priors.append(
            CoalitionTypePrior(
                side=side,
                categories=tuple(c for c in categories if isinstance(c, str)),
                has_manpads=bool(value.get("has_manpads")),
            )
        )
    return tuple(priors)


def _flight(facts: Mapping[str, Any], own_flight_note: str | None) -> dict[str, Any]:
    return {
        "aircraft": facts.get("flight"),
        "callsign": facts.get("own_callsign"),
        "side": facts.get("side"),
        "start_date": facts.get("start_date_iso"),
        "start_time": facts.get("start_time"),
        "task": facts.get("task"),
        # The comms text's own "own flight" line, only when it says more
        # than that (`_split_comms`) -- `None` otherwise.
        "note": own_flight_note,
    }


def _loadout(loadout: Any, ownship_unit_type: Any) -> dict[str, Any] | None:
    if not isinstance(loadout, Mapping):
        return None
    pylons = loadout.get("pylons")
    stations_raw = loadout.get("stations")
    stations: Sequence[Any] = stations_raw if isinstance(stations_raw, Sequence) else ()
    unit_type = ownship_unit_type if isinstance(ownship_unit_type, str) else None
    return {
        "fuel_kg": loadout.get("fuel_kg"),
        # `miz.weapon_short_names.loadout_display_items` -- the one
        # shared formatter `service.briefing_text` also uses, totals the
        # per-launcher count across every pylon carrying it rather than
        # printing the launcher's own bare count (2026-12-08 brief-page
        # feedback, item 2), and renders Mi-24 missile-station numbers
        # for an ATGM launcher when `unit_type` is a Mi-24 ("Hardpoints,
        # pylons, stations", same feedback doc).
        "items": loadout_display_items(
            [str(clsid) for clsid in (pylons if isinstance(pylons, Sequence) else ())],
            [
                station
                if isinstance(station, int) and not isinstance(station, bool)
                else None
                for station in stations
            ],
            unit_type,
        ),
    }


def _allied_flights(raw: Any, roles: Mapping[object, str]) -> list[dict[str, Any]]:
    """Only `relevant == True` flights -- see module docstring. Every
    known own-side flight (relevant or not) stays in `understanding.json`
    untouched; this function is the drop. `roles` (from `_split_comms`,
    keyed by `group_id`) overrides a matched row's own editor task label
    with the comms text's own "what they do" phrase, which is usually
    far more informative than the bare editor task (e.g. "Nothing" vs.
    "prior-strike pair") -- amendment, 2026-12-08: "the *what they do*
    part is important, do bring that into the table"."""
    if not isinstance(raw, Sequence):
        return []
    flights: list[dict[str, Any]] = []
    for flight in raw:
        if not isinstance(flight, Mapping) or not flight.get("relevant"):
            continue
        role = roles.get(flight.get("group_id"))
        flights.append(
            {
                "callsign": flight.get("callsign"),
                "type": flight.get("aircraft_type"),
                "count": flight.get("count"),
                "mission_label": role
                if role is not None
                else flight.get("mission_label"),
                "target_place_name": flight.get("target_place_name"),
            }
        )
    return flights


def _friendly_ground_sort_key(ground: Mapping[str, Any]) -> tuple[int, str]:
    """Sorts by route progression (2026-12-08 brief-page feedback, item
    5) -- the nearest own-route waypoint number, a group with none
    (off-route or no route at all) sorted last; ties broken by name for
    a deterministic order. `BriefingFacts.friendly_ground` carries no
    along-route distance field (the page layer has no waypoint
    coordinates to compute one from -- only `nav_table`'s bearings/
    distances), so the waypoint number alone is this sort's "other
    location param", per the feedback's own "(or other location
    param)"."""
    index = ground.get("nearest_waypoint_index")
    name = ground.get("name")
    return (
        index if isinstance(index, int) else 2**31,
        str(name) if isinstance(name, str) else "",
    )


def _friendly_ground(raw: Any) -> list[dict[str, Any]]:
    """Only `relevant == True` groups, sorted by route progression. The
    group's own editor name (the quoted `"B1"`/`"PAN"` id) is dropped
    from the page -- amendment, 2026-12-08: "drop the 'ID's" / "drop the
    quoted group name" -- it stays in the data (`BriefingFacts.
    friendly_ground[].name`), just never reaches this page."""
    if not isinstance(raw, Sequence):
        return []
    grounds = [
        ground
        for ground in raw
        if isinstance(ground, Mapping) and ground.get("relevant")
    ]
    grounds.sort(key=_friendly_ground_sort_key)
    return [
        {
            "unit_type": ground.get("unit_type"),
            "nearest_waypoint_index": ground.get("nearest_waypoint_index"),
            "mgrs": ground.get("mgrs"),
        }
        for ground in grounds
    ]


def _nav_table(raw: Any) -> list[dict[str, Any]]:
    """One row per waypoint, WP0 through the route's own last waypoint
    (2026-12-08 late follow-up: "must include WP 0 ... since there's
    column WP, we don't need WP<N> in the From column. We don't need To
    column either, since that is the next waypoint on next line"). `raw`
    is `BriefingFacts.nav_table`'s own per-leg shape (`from_index`/
    `to_index`/`from_place_name`/.../`to_mgrs`/`from_mgrs`) -- unchanged,
    `service.briefing_text`'s console route lines still read it that
    way; this is the one place that re-keys it by waypoint instead.

    `place_name` is the leg's own `from_place_name`/`to_place_name` --
    never a `"WP<n>"` string (`NavLeg`'s own docstring: that field is
    always a place to *append* to the `WP<n>` label `static/index.html`
    builds, never a replacement for it). `true_bearing_deg`/`distance_m`
    are that waypoint's own leg *to* the next waypoint, `None` on the
    route's last row, which has no such leg. `mgrs` is the waypoint's
    *own* position: every waypoint but the last takes its `from_mgrs`
    (the leg that starts there); the last takes the final leg's own
    `to_mgrs`, since no leg starts at the route's last waypoint."""
    if not isinstance(raw, Sequence):
        return []
    legs = [leg for leg in raw if isinstance(leg, Mapping)]
    if not legs:
        return []
    rows: list[dict[str, Any]] = [
        {
            "index": leg.get("from_index"),
            "place_name": leg.get("from_place_name"),
            "true_bearing_deg": leg.get("true_bearing_deg"),
            "distance_m": leg.get("distance_m"),
            # A reading stored before `from_mgrs` existed: the previous
            # leg's own `to_mgrs` is this same waypoint.
            "mgrs": leg.get("from_mgrs")
            or (legs[i - 1].get("to_mgrs") if i > 0 else None),
        }
        for i, leg in enumerate(legs)
    ]
    last_leg = legs[-1]
    rows.append(
        {
            "index": last_leg.get("to_index"),
            "place_name": last_leg.get("to_place_name"),
            "true_bearing_deg": None,
            "distance_m": None,
            "mgrs": last_leg.get("to_mgrs"),
        }
    )
    return rows


def _departure(facts: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "departure_field_name": facts.get("departure_field_name"),
        "bullseye_name": facts.get("bullseye_name"),
    }


def _sorted_preset_keys(mapping: Mapping[Any, Any]) -> list[Any]:
    try:
        return sorted(mapping.keys(), key=int)
    except (TypeError, ValueError):
        return sorted(mapping.keys(), key=str)


def _radio_presets_cockpit(
    raw: Any, ownship_unit_type: Any
) -> dict[str, list[dict[str, Any]]]:
    """`BriefingFacts.radio_presets`'s raw file shape
    (`{radio_id: {"channels": {channel: freq_mhz}}}`), reshaped into the
    cockpit's own radio name and channel numbering (`miz.radio_presets`
    -- the same table `service.briefing_text`'s console renderer and
    this page's `comms` channel resolution both already use), keyed by
    cockpit radio name (`"R-863"`/`"R-828"`) rather than the file's own
    numeric radio id -- 2026-12-08 brief-page feedback, item 9: two
    tables, channel then frequency, channels numbered from 0."""
    if not isinstance(raw, Mapping):
        return {}
    unit_type = ownship_unit_type if isinstance(ownship_unit_type, str) else None
    result: dict[str, list[dict[str, Any]]] = {}
    for radio_id in _sorted_preset_keys(raw):
        radio = raw[radio_id]
        channels = radio.get("channels") if isinstance(radio, Mapping) else None
        if not isinstance(channels, Mapping):
            continue
        name = cockpit_radio_name(unit_type, str(radio_id))
        entries = result.setdefault(name, [])
        for channel_id in _sorted_preset_keys(channels):
            frequency = channels[channel_id]
            # "Sane values, always" -- `frequency` is raw `.miz`-file
            # content; `math.isfinite` rejects a NaN/Infinity the same
            # way every other float parse in this module tree does
            # (review follow-up, 2026-12-08).
            if (
                not isinstance(frequency, (int, float))
                or isinstance(frequency, bool)
                or not math.isfinite(frequency)
            ):
                continue
            entries.append(
                {
                    "channel": shifted_channel(channel_id, name),
                    "frequency_mhz": frequency,
                }
            )
    return result
