"""Mission-start signal wire format -- `plans/bl15-mission-start/plan.md`
(BL-15 Stage 1).

`petrobrain-mission-start-hook.lua` registers `onSimulationStart`, increments
a local sequence counter, attempts to read the live mission's `theatre`
string, and sends one UDP datagram per mission (re)start to
`collector.mission_start_receiver.MissionStartReceiver` over loopback --
this is a one-shot push per mission start, not a per-frame drained
queue, so there is no per-poll Lua-side timer here.

Wire format, one JSON object per datagram, no newline needed (datagram
framing already provides it):

    {"sequence": <int>, "theatre": "<string>"|null,
     "qnh": <number>|null, "atmosphere_type": <int>|null}

`sequence` increments once per `onSimulationStart` firing within one DCS
process's lifetime (Hook-state-local counter, starting at 1) -- body-layer
compares it against the last sequence it saw to detect a genuine mission
(re)start versus re-reading the same cached event on an ordinary poll.
`theatre` is `null` when the Hook script could not resolve the live
mission's theatre string (mechanism per the investigator's note,
`aircraft-layer/research/2026-10-19-theatre-detection-at-mission-start.md`);
a schema that already allows `null` means Stage 1 can ship before that
resolution lands, and Stage 3's theatre-switching logic treats `null` as "no
new theatre information this (re)start" rather than a parse failure.

**No DCS model-time field**, the same stated exception the removed F10
command channel (`BL-B96`) once carried:
the Hook script would need extra, unverified mission-scripting API access
to stamp a sim-clock value onto this event, not worth adding for a
one-shot signal whose receiver (body-layer) only cares about wall-clock
ordering relative to its own last-seen sequence. Provenance here is
wall-clock-at-receipt only, stated explicitly rather than fabricating a
model-time value.

**Schema carries only what it validates today, built to grow.** Stage 2
(BL-15) will want a `mission_filename` field; this module does not add it
speculatively, but nothing about the wire shape or `from_dict`'s structure
needs to change to add one later -- an additional optional key, parsed the
same way `theatre` is.

**`qnh`/`atmosphere_type` added by `[[BL-B118]]`** (`plans/
bl16-qnh-mission-start/plan.md`), parsed/emitted the same best-effort,
`null`-on-failure way as `theatre`: `qnh` is the mission's QNH in mmHg
(`env.mission.weather.qnh`), the target body-layer's operator-altimeter
sync loop drives the cockpit toward. `atmosphere_type` (`env.mission.
weather.atmosphere_type`) rides beside it purely for the record -- a
dynamic-weather mission's `qnh` may not be meaningful (the recon note's
own caveat), and this field is what a later wrong-reading report would
cite; no code here special-cases its value.

**`mission_path`/`temp_mission_path` added by BL-15 Stage 2**
(`plans/bl15-mission-start/plan-stage2.md`, Stage 4) -- read the same
best-effort, `null`-on-failure way as `theatre`/`qnh`: `mission_path` is
`DCS.getMissionFilename()` made absolute by the Hook script
(`lfs.currentdir()`), the original file the player edits;
`temp_mission_path` is `lfs.tempdir() .. "tempMission.miz"`, the file DCS
actually flies from (Stage 0 probe findings, `aircraft-layer/research/
2026-12-04-mission-file-at-mission-start.md`). Both are parsed from the
wire exactly like `theatre` -- a string or `null`.

**`mission_key`/`mission_size_bytes`/`mission_file_error` are
collector-computed, not wire fields** -- `from_dict` never sets them
(they default to `None`/absent here); `collector.mission_start_receiver.
MissionStartReceiver` fills them in via `dataclasses.replace` after
calling `collector.mission_file.compute_mission_file_result` on the two
paths above, so they still round-trip through `to_dict()`/the
`GET /mission_start/latest` response for body-layer to read."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MissionStartParseError(ValueError):
    """Raised when a mission-start JSON object does not match the expected
    wire shape."""


@dataclass(frozen=True, slots=True)
class MissionStartEvent:
    """One `onSimulationStart` firing, as reported by the Hook script.
    `sequence` is the Hook-state-local counter value at the moment it
    fired; `theatre` is the live mission's theatre string, or `None` if the
    Hook script could not resolve it this firing (see module docstring)."""

    sequence: int
    theatre: str | None
    received_wall_clock_s: float
    #: `[[BL-B118]]` -- mission QNH, mmHg (`env.mission.weather.qnh`),
    #: `None` on absence/unreadable, same as `theatre`.
    qnh: float | None = None
    #: `[[BL-B118]]` -- `env.mission.weather.atmosphere_type`, carried for
    #: the record only (see module docstring); `None` on absence/unreadable.
    atmosphere_type: int | None = None
    #: BL-15 Stage 2 -- the original mission file's path (Hook-resolved,
    #: absolute), `None` on absence/unreadable. See module docstring.
    mission_path: str | None = None
    #: BL-15 Stage 2 -- the temp copy DCS actually flies from, `None` on
    #: absence/unreadable. See module docstring.
    temp_mission_path: str | None = None
    #: BL-15 Stage 2 -- collector-computed, never parsed from the wire.
    #: See module docstring.
    mission_key: str | None = None
    #: BL-15 Stage 2 -- collector-computed; the served temp-copy bytes'
    #: size, or `None` alongside `mission_file_error`.
    mission_size_bytes: int | None = None
    #: BL-15 Stage 2 -- collector-computed; a human-readable reason the
    #: mission file could not be read/validated, or `None` on success.
    mission_file_error: str | None = None

    @staticmethod
    def from_dict(
        data: dict[str, Any], *, received_wall_clock_s: float
    ) -> MissionStartEvent:
        sequence = data.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            raise MissionStartParseError(
                f"field 'sequence' must be an integer, got {sequence!r}"
            )

        theatre = data.get("theatre")
        if theatre is not None and not isinstance(theatre, str):
            raise MissionStartParseError(
                f"field 'theatre' must be a string or null, got {theatre!r}"
            )

        qnh = data.get("qnh")
        if qnh is not None and (
            isinstance(qnh, bool) or not isinstance(qnh, (int, float))
        ):
            raise MissionStartParseError(
                f"field 'qnh' must be a number or null, got {qnh!r}"
            )

        atmosphere_type = data.get("atmosphere_type")
        if atmosphere_type is not None and (
            isinstance(atmosphere_type, bool) or not isinstance(atmosphere_type, int)
        ):
            raise MissionStartParseError(
                f"field 'atmosphere_type' must be an integer or null, got "
                f"{atmosphere_type!r}"
            )

        mission_path = data.get("mission_path")
        if mission_path is not None and not isinstance(mission_path, str):
            raise MissionStartParseError(
                f"field 'mission_path' must be a string or null, got {mission_path!r}"
            )

        temp_mission_path = data.get("temp_mission_path")
        if temp_mission_path is not None and not isinstance(temp_mission_path, str):
            raise MissionStartParseError(
                "field 'temp_mission_path' must be a string or null, got "
                f"{temp_mission_path!r}"
            )

        return MissionStartEvent(
            sequence=sequence,
            theatre=theatre,
            received_wall_clock_s=received_wall_clock_s,
            qnh=float(qnh) if qnh is not None else None,
            atmosphere_type=atmosphere_type,
            mission_path=mission_path,
            temp_mission_path=temp_mission_path,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "qnh": self.qnh,
            "atmosphere_type": self.atmosphere_type,
            "theatre": self.theatre,
            "received_wall_clock_s": self.received_wall_clock_s,
            "mission_path": self.mission_path,
            "temp_mission_path": self.temp_mission_path,
            "mission_key": self.mission_key,
            "mission_size_bytes": self.mission_size_bytes,
            "mission_file_error": self.mission_file_error,
        }
