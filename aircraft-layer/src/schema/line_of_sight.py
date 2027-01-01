"""DCS-driven line-of-sight wire format.

`petrobrain-line-of-sight-hook.lua` polls, once a second, the same
`net.dostring_in("scripting", ...)` bridge `petrobrain-mission-telemetry-
hook.lua` uses for unit velocity -- but unlike that feed, this one is
**cone-scoped**: the snippet only computes a sightline for an object
inside the currently-commanded look-direction wedge (`PB_LOOK_HOUR`/
`PB_LOOK_FOV_DEG`, set by the inbound look-direction command channel, see
`collector.command_sender.LookDirectionSender`), not for every object in
the player bubble.

**The enumerated population is AI units *and* static objects**
(`aircraft-layer/research/2026-10-06-unit-id-join-results.md`: statics
were 68.8% of one mission's objects, including Shilkas). A static is
**indistinguishable from a unit on this wire**: same entry shape, same
`unit_name` join key, nothing here branches on it. The field names
`units_in_bubble`/`units_in_wedge` count *objects* (units + statics).

Wire format (Hook -> collector), one JSON datagram per poll (matches
`petrobrain-mission-telemetry-hook.lua`'s own envelope shape):

    {"payload": "<compact string below>", "bridge_call_ms": <float>}

The compact string packs everything `dostring_in` can return across the
Hook/mission-scripting boundary (one scalar) into one delimited string,
mirroring `unit_velocity.py`'s own packing:

    "<units_in_bubble>|<units_in_wedge>|<sightlines_computed>|<hour_used>|"
    "<fov_half_deg_used>|<dcs_model_time_s>|<entries>"

`entries` is `"<unit_name>:<building_clear01>:<terrain_clear01>;..."`,
semicolon-separated, `01` meaning a literal `0`/`1` (never a bare Lua
boolean, which has no stable string form across a `dostring_in` round
trip). Empty population still returns a well-formed string (entries empty).

`units_in_bubble`/`units_in_wedge`/`sightlines_computed` are the
observability triad: `sightlines_computed < units_in_wedge` means the
`MAX_SIGHTLINES_PER_CALL` guard (a blow-up backstop, not a policy) bit.
Whether the cap of 128 binds with statics included is unmeasured; the
Hook logs it directly (`cap_hit`, plus its own `LOS cap bit` line) so a
sortie answers it by grep. `hour_used`/`fov_half_deg_used` are the wedge
the snippet actually queried with this poll, independent of whatever
body-layer most recently pushed -- see `annotate_los`'s own docstring
(`perception/detection_trace.py`) for why this is recorded per poll
rather than assumed to track the push.

`building_clear`/`terrain_clear` are two independently-computed,
separately published fields (`world.searchObjects`/`SEGMENT` and
`land.isVisible` respectively) -- never pre-ANDed on the wire, so a
misbehaviour stays attributable to one half. The join on the body-layer
side (`naked_eye_source._resolve_los_by_unit_name`) combines them into
one `live_los_clear` verdict.

`samples` is keyed by `unit_name`, the same join key `unit_velocity.py`
uses for the sibling feed (`LoGetWorldObjects`'s own `UnitName`) --
`LoGetWorldObjects` and the mission-scripting environment share no other
identifier. A duplicate `unit_name` within one poll is resolved
last-entry-wins at this parsing step, the same documented, accepted
limitation `unit_velocity.py`'s own `from_wire` carries.

`agl_m` is a fourth, optional field on each entry: `"<unit_name>:
<building_clear01>:<terrain_clear01>:<agl_m>"`. `None` when the field is
absent entirely (an older deployed Hook script) or present but empty (the
Hook's own `land.getHeight` pcall failed that poll) -- never a guessed
height, same tri-state discipline as `WorldObjectSample.is_ownship`.
Helicopter-landed/hovering detection is the only consumer.

**Point probes.** A second, independent query rides the same poll: up to
`MAX_PROBE_POINTS` *terrain points* (not units), pushed by the
collector's `probe_points` command, each answered clear only when
`land.isVisible` and the `SEGMENT` building search both pass, **fail closed** (unlike `terrain_clear` above,
which fails `True` on error -- see the Hook's own module docstring for
why a probe answer must never guess "clear"). The answer **rides in the
JSON envelope as its own optional key, never as an eighth pipe-delimited
field**, so an old collector with a new Hook, and the reverse, both keep
working:

    {"payload": "<...the seven pipe fields above...>",
     "bridge_call_ms": <float>,
     "probes": "<seq>|<i>:<0|1|>;..."}

`probes` is omitted, or an empty string, whenever no check is open (`N ==
0`) or the datagram came from an older Hook -- both read as "no probe
answers this poll", via `ProbeAnswers.from_wire`'s own optional-field
contract on `LineOfSightSnapshot.probes`. The timestamp is **not**
repeated on this sub-wire -- a probe answer is computed inside the same
mission-scripting poll as the rest of this snapshot, so it shares that
snapshot's own `dcs_model_time_s` (`LineOfSightReceiver` passes it in)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


class LineOfSightParseError(ValueError):
    """Raised when a line-of-sight wire payload does not match the
    expected shape."""


#: "Two open checks x three points". The collector-side cap on an inbound
#: `probe_points` command's own `points` list, matched by the Hook's own
#: `_safeClampInt`-bounded `PB_PROBE_N` and by `SET_PROBES_TEMPLATE`'s
#: fixed `2 + 2*6` `%d` conversions -- a protocol constant shared by both
#: ends of the wire, not a behaviour-affecting tunable (it bounds a
#: fixed-shape template, it does not change what Petrovich does).
MAX_PROBE_POINTS = 6

#: The collector-side cap on an inbound `terrain_points` command's own
#: `points` list, matched by the Hook's own `_safeClampInt`-bounded
#: `PB_TERRAIN_N` and by `SET_TERRAIN_TEMPLATE`'s fixed `2 + 2*32` `%d`
#: conversions -- same "protocol constant, not a behaviour tunable"
#: status as `MAX_PROBE_POINTS` above. The default grid (1 + 5*3 = 16
#: points) never reaches this cap; it exists so a wider
#: `TERRAIN_LOOKAHEAD_M`/narrower `TERRAIN_STEP_M` override cannot
#: overflow the fixed-shape Hook template.
MAX_TERRAIN_POINTS = 32


MAX_WINGMAN_RAYS = 12
WINGMAN_RAY_MAX_ID = 2**48 - 1
WINGMAN_RAY_COORD_MAX = 2_000_000


@dataclass(frozen=True, slots=True)
class WingmanSightlines:
    """One bounded batch of sightline answers in request order."""

    request_id: int
    clear: tuple[bool | None, ...]
    dcs_model_time_s: float
    received_wall_clock_s: float
    fog_visibility_m: float | None = None

    @classmethod
    def from_wire(
        cls, raw: str, *, dcs_model_time_s: float, received_wall_clock_s: float
    ) -> WingmanSightlines | None:
        request, separator, suffix = raw.partition("|")
        answers, _, fog = suffix.partition("|")
        if not (
            separator
            and 0 <= dcs_model_time_s < math.inf
            and 0 <= received_wall_clock_s < math.inf
            and 1 <= len(request) <= 15
            and request.isascii()
            and request.isdecimal()
            and 1 <= len(answers) <= MAX_WINGMAN_RAYS
            and all(token in "10?" for token in answers)
        ):
            return None
        request_id = int(request)
        if not 0 < request_id <= WINGMAN_RAY_MAX_ID:
            return None
        fog_visibility = None
        if 1 <= len(fog) <= 16:
            try:
                value = float(fog)
            except ValueError:
                pass
            else:
                if 0 <= value <= 2_000_000:
                    fog_visibility = value
        return cls(
            request_id,
            tuple(None if token == "?" else token == "1" for token in answers),
            dcs_model_time_s,
            received_wall_clock_s,
            fog_visibility,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "clear": list(self.clear),
            "dcs_model_time_s": self.dcs_model_time_s,
            "received_wall_clock_s": self.received_wall_clock_s,
            **(
                {"fog_visibility_m": self.fog_visibility_m}
                if self.fog_visibility_m is not None
                else {}
            ),
        }


@dataclass(frozen=True, slots=True)
class ProbeAnswer:
    """One queried point's terrain-and-buildings-clear verdict -- `index` is its
    position in the `probe_points` command's own `points` list (0-based),
    `clear` is `True`/`False`/`None`. **`None` means "cannot look", never
    "empty"**: the Hook's own `land.getHeight`/`land.isVisible`/building
    search failed, or this index was never answered at all -- both collapse to
    the same fail-closed `None` on this side, since nothing downstream may
    ever treat an unanswered probe as a clear terrain point."""

    index: int
    clear: bool | None


@dataclass(frozen=True, slots=True)
class ProbeAnswers:
    """All probe answers from one poll, `seq`-matched against whichever
    `probe_points` command they answer -- `belief.expected_area`'s own
    caller is the one place that compares `seq` and `dcs_model_time_s`
    against the open check's own look window; this class only parses and
    carries the wire shape.

    `clear` is a tuple indexed exactly like the wire's own `<i>` token,
    length `MAX_PROBE_POINTS`, `None` at every index the wire did not
    mention -- so a caller can always index it `0..MAX_PROBE_POINTS - 1`
    without checking length first."""

    seq: int
    #: This poll's own `dcs_model_time_s` (`LineOfSightSnapshot`'s, not a
    #: second wire field) -- module docstring's "not repeated on this
    #: sub-wire" note.
    dcs_model_time_s: float
    clear: tuple[bool | None, ...]

    @staticmethod
    def from_wire(raw: str, *, dcs_model_time_s: float) -> ProbeAnswers:
        """Parse one `"<seq>|<i>:<0|1|>;..."` sub-wire string. Raises
        `LineOfSightParseError` on a malformed string -- the caller
        (`LineOfSightReceiver`) drops the *whole* envelope's `probes` field
        on that, same "malformed -> dropped, never guessed" posture as
        every other parse in this module, but does not drop the rest of
        the snapshot (a bad probe sub-wire says nothing about whether the
        LOS payload itself parsed)."""
        seq_str, _, entries_str = raw.partition("|")
        seq = _parse_int(seq_str, "probes.seq")
        clear: list[bool | None] = [None] * MAX_PROBE_POINTS
        for entry in entries_str.split(";"):
            if not entry:
                continue
            index_str, _, flag_str = entry.partition(":")
            try:
                index = int(index_str)
            except ValueError as exc:
                raise LineOfSightParseError(
                    f"probes entry index must be an integer, got {entry!r}"
                ) from exc
            if not (0 <= index < MAX_PROBE_POINTS):
                raise LineOfSightParseError(
                    f"probes entry index {index} out of range in {entry!r}"
                )
            if flag_str == "":
                clear[index] = None
            elif flag_str == "1":
                clear[index] = True
            elif flag_str == "0":
                clear[index] = False
            else:
                raise LineOfSightParseError(
                    f"probes entry flag must be '0', '1', or empty, got {entry!r}"
                )
        return ProbeAnswers(
            seq=seq, dcs_model_time_s=dcs_model_time_s, clear=tuple(clear)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "dcs_model_time_s": self.dcs_model_time_s,
            "clear": list(self.clear),
        }


@dataclass(frozen=True, slots=True)
class TerrainAnswers:
    """`land.getHeight` answers for a `terrain_points` command, `seq`-
    matched against the composer's own sent points the same way
    `ProbeAnswers` is. Rides the envelope as its own `"terrain"` key,
    never folded into `payload` -- same reasoning as `probes` (module
    docstring's "never as an eighth pipe-delimited field").

    `heights` is a tuple indexed exactly like the wire's own `<i>`
    token, length `MAX_TERRAIN_POINTS`, `None` at every index the wire
    did not mention *or* whose height was non-finite -- a failed or
    non-finite `land.getHeight` answers missing, never `0.0` (a `0 m`
    reading would silently read as low ground and suppress a climb)."""

    seq: int
    #: This poll's own `dcs_model_time_s` (`LineOfSightSnapshot`'s, not a
    #: second wire field), same posture as `ProbeAnswers.dcs_model_
    #: time_s`.
    dcs_model_time_s: float
    heights: tuple[float | None, ...]

    @staticmethod
    def from_wire(raw: str, *, dcs_model_time_s: float) -> TerrainAnswers:
        """Parse one `"<seq>|<i>:<h>;..."` sub-wire string. Raises
        `LineOfSightParseError` on a malformed string -- same "malformed
        -> dropped, never guessed" posture as `ProbeAnswers.from_wire`;
        the caller (`LineOfSightReceiver`) drops the whole envelope's
        `terrain` field on that, never the rest of the snapshot."""
        seq_str, _, entries_str = raw.partition("|")
        seq = _parse_int(seq_str, "terrain.seq")
        heights: list[float | None] = [None] * MAX_TERRAIN_POINTS
        for entry in entries_str.split(";"):
            if not entry:
                continue
            index_str, _, height_str = entry.partition(":")
            try:
                index = int(index_str)
            except ValueError as exc:
                raise LineOfSightParseError(
                    f"terrain entry index must be an integer, got {entry!r}"
                ) from exc
            if not (0 <= index < MAX_TERRAIN_POINTS):
                raise LineOfSightParseError(
                    f"terrain entry index {index} out of range in {entry!r}"
                )
            if height_str == "":
                heights[index] = None
                continue
            try:
                height = float(height_str)
            except ValueError as exc:
                raise LineOfSightParseError(
                    f"terrain entry height must be a number or empty, got {entry!r}"
                ) from exc
            # Non-finite standing rule (root `CLAUDE.md`) -- a NaN/Inf
            # height is a missing point, never a guessed value, enforced
            # here too even though the Hook's own `land.getHeight` pcall
            # already guards it (defence against a future Lua change or
            # a hand-crafted datagram).
            if not math.isfinite(height):
                heights[index] = None
                continue
            heights[index] = height
        return TerrainAnswers(
            seq=seq, dcs_model_time_s=dcs_model_time_s, heights=tuple(heights)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "dcs_model_time_s": self.dcs_model_time_s,
            "heights": list(self.heights),
        }


@dataclass(frozen=True, slots=True)
class LineOfSightVerdict:
    """One unit's building/terrain LOS verdict for one poll. Two
    independently-computed fields, never pre-combined -- see the module
    docstring's "never pre-ANDed on the wire" note."""

    unit_name: str
    building_clear: bool
    terrain_clear: bool
    #: `None` when absent (older Hook) or empty (the Hook's own pcall
    #: failed that poll) -- see module docstring.
    agl_m: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "building_clear": self.building_clear,
            "terrain_clear": self.terrain_clear,
            "agl_m": self.agl_m,
        }


@dataclass(frozen=True, slots=True)
class LineOfSightSnapshot:
    """All line-of-sight verdicts from one mission-scripting poll, plus
    that poll's dual-clock timestamps, the cone actually queried with
    (`hour_used`/`fov_half_deg_used`), and the observability triad
    (`units_in_bubble`/`units_in_wedge`/`sightlines_computed`) -- mirrors
    `UnitVelocitySnapshot`'s provenance shape."""

    dcs_model_time_s: float
    received_wall_clock_s: float
    hour_used: int
    fov_half_deg_used: int
    units_in_bubble: int
    units_in_wedge: int
    sightlines_computed: int
    bridge_call_ms: float
    verdicts: dict[str, LineOfSightVerdict]
    #: `None` when the envelope carried no `probes` key, or an empty one
    #: (no check open this poll, or an older Hook). See module docstring's
    #: "Point probes" section.
    probes: ProbeAnswers | None = None
    #: `None` when the envelope carried no `terrain` key, or an empty one
    #: (no terrain command sent yet, or an older Hook). Same optional-field
    #: contract as `probes` above.
    terrain: TerrainAnswers | None = None
    wingman_sightlines: WingmanSightlines | None = None

    @staticmethod
    def from_wire(
        payload: str,
        *,
        bridge_call_ms: float,
        received_wall_clock_s: float,
        probes_raw: str | None = None,
        terrain_raw: str | None = None,
        wingman_sightlines_raw: str | None = None,
    ) -> LineOfSightSnapshot:
        """Parse one compact wire string (module docstring) into a typed
        snapshot. `entries` may be empty (nothing in the queried wedge this
        poll).

        `probes_raw`/`terrain_raw` are the envelope's own separate
        `"probes"`/`"terrain"` keys (**not** part of `payload` -- module
        docstring's "never as an eighth pipe-delimited field"), passed
        through by `LineOfSightReceiver`. `None` or `""` both mean "no
        answers this poll" and leave the matching field at `None`;
        anything else is parsed via the matching `from_wire`, sharing
        this snapshot's own `dcs_model_time_s`."""
        parts = payload.split("|", 6)
        if len(parts) != 7:
            raise LineOfSightParseError(
                "expected '<units_in_bubble>|<units_in_wedge>|"
                "<sightlines_computed>|<hour_used>|<fov_half_deg_used>|"
                f"<t>|<entries>', got {payload!r}"
            )
        (
            units_in_bubble_str,
            units_in_wedge_str,
            sightlines_computed_str,
            hour_used_str,
            fov_half_deg_used_str,
            t_str,
            entries_str,
        ) = parts

        units_in_bubble = _parse_int(units_in_bubble_str, "units_in_bubble")
        units_in_wedge = _parse_int(units_in_wedge_str, "units_in_wedge")
        sightlines_computed = _parse_int(sightlines_computed_str, "sightlines_computed")
        hour_used = _parse_int(hour_used_str, "hour_used")
        fov_half_deg_used = _parse_int(fov_half_deg_used_str, "fov_half_deg_used")
        try:
            dcs_model_time_s = float(t_str)
        except ValueError as exc:
            raise LineOfSightParseError(
                f"field 'dcs_model_time_s' must be a number, got {t_str!r}"
            ) from exc

        verdicts: dict[str, LineOfSightVerdict] = {}
        for entry in entries_str.split(";"):
            if not entry:
                continue
            verdict = _parse_entry(entry)
            verdicts[verdict.unit_name] = verdict

        # A malformed `probes_raw` is dropped on its own -- never promoted
        # to a `LineOfSightParseError` that would also reject the (valid)
        # LOS payload this method already finished parsing above. Module
        # docstring: "a bad probe sub-wire says nothing about whether the
        # LOS payload itself parsed."
        probes: ProbeAnswers | None = None
        if probes_raw:
            try:
                probes = ProbeAnswers.from_wire(
                    probes_raw, dcs_model_time_s=dcs_model_time_s
                )
            except LineOfSightParseError:
                probes = None

        # Same "dropped on its own" posture as `probes_raw` above.
        terrain: TerrainAnswers | None = None
        if terrain_raw:
            try:
                terrain = TerrainAnswers.from_wire(
                    terrain_raw, dcs_model_time_s=dcs_model_time_s
                )
            except LineOfSightParseError:
                terrain = None

        return LineOfSightSnapshot(
            dcs_model_time_s=dcs_model_time_s,
            received_wall_clock_s=received_wall_clock_s,
            hour_used=hour_used,
            fov_half_deg_used=fov_half_deg_used,
            units_in_bubble=units_in_bubble,
            units_in_wedge=units_in_wedge,
            sightlines_computed=sightlines_computed,
            bridge_call_ms=bridge_call_ms,
            verdicts=verdicts,
            probes=probes,
            terrain=terrain,
            wingman_sightlines=WingmanSightlines.from_wire(
                wingman_sightlines_raw or "",
                dcs_model_time_s=dcs_model_time_s,
                received_wall_clock_s=received_wall_clock_s,
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "dcs_model_time_s": self.dcs_model_time_s,
            "received_wall_clock_s": self.received_wall_clock_s,
            "hour_used": self.hour_used,
            "fov_half_deg_used": self.fov_half_deg_used,
            "units_in_bubble": self.units_in_bubble,
            "units_in_wedge": self.units_in_wedge,
            "sightlines_computed": self.sightlines_computed,
            "bridge_call_ms": self.bridge_call_ms,
            "verdicts": {
                name: verdict.to_dict() for name, verdict in self.verdicts.items()
            },
            "probes": self.probes.to_dict() if self.probes is not None else None,
            "terrain": self.terrain.to_dict() if self.terrain is not None else None,
            **(
                {"wingman_sightlines": self.wingman_sightlines.to_dict()}
                if self.wingman_sightlines is not None
                else {}
            ),
        }


def _parse_int(raw: str, field: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise LineOfSightParseError(
            f"field {field!r} must be an integer, got {raw!r}"
        ) from exc


def _looks_like_agl_token(raw: str) -> bool:
    """`True` for an empty string (no verdict that poll) or anything
    `float()` accepts -- the shape the Lua side emits for the fourth
    field, never for `building_clear01`/`terrain_clear01` (always a
    literal `"0"`/`"1"`)."""
    if raw == "":
        return True
    try:
        float(raw)
    except ValueError:
        return False
    return True


def _parse_entry(entry: str) -> LineOfSightVerdict:
    # rsplit, not split: a unit_name is not expected to contain a colon, but
    # DCS mission-editor names are free text -- same defensive posture
    # `unit_velocity.py`'s own `_parse_entry` takes toward untrusted
    # Hook-side strings.
    #
    # `agl_m` is a fourth, optional trailing field, so an entry may have
    # either shape on the wire (an older deployed Hook emits three fields).
    # The two are told apart by content, not a version flag: the current
    # wire always emits `building_clear01`/`terrain_clear01` as a literal
    # `"0"`/`"1"` and `agl_m` as a float-or-empty token, so a four-way split
    # whose middle two fields are each `"0"`/`"1"` and whose last is
    # empty-or-numeric is accepted as the four-field shape; anything else
    # falls back to the three-field split. This cannot perfectly
    # disambiguate a colon-containing unit_name in every case -- the same
    # documented, accepted limitation `unit_velocity.py`'s own
    # `_parse_entry` carries for that field.
    four_fields = entry.rsplit(":", 3)
    if (
        len(four_fields) == 4
        and four_fields[1] in ("0", "1")
        and four_fields[2] in ("0", "1")
        and _looks_like_agl_token(four_fields[3])
    ):
        unit_name, building_str, terrain_str, agl_str = four_fields
    else:
        three_fields = entry.rsplit(":", 2)
        if len(three_fields) != 3:
            raise LineOfSightParseError(
                "expected '<unit_name>:<building_clear01>:<terrain_clear01>"
                "[:<agl_m>]', "
                f"got {entry!r}"
            )
        unit_name, building_str, terrain_str = three_fields
        agl_str = ""
    if not unit_name:
        raise LineOfSightParseError(f"empty unit_name in entry {entry!r}")
    building_clear = _parse_bool01(building_str, entry)
    terrain_clear = _parse_bool01(terrain_str, entry)
    agl_m = None if agl_str == "" else float(agl_str)
    return LineOfSightVerdict(
        unit_name=unit_name,
        building_clear=building_clear,
        terrain_clear=terrain_clear,
        agl_m=agl_m,
    )


def _parse_bool01(raw: str, entry: str) -> bool:
    if raw == "1":
        return True
    if raw == "0":
        return False
    raise LineOfSightParseError(
        f"expected a literal '0' or '1' clear flag, got {raw!r} in entry {entry!r}"
    )
