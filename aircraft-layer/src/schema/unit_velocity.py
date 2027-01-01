"""Unit-velocity wire format.

`petrobrain-mission-telemetry-hook.lua` polls `Object.getVelocity()` for
every unit and static object, once a second, via `net.dostring_in(
"scripting", ...)` (`aircraft-layer/research/
2026-09-22-mission-bridge-already-shipping.md`). `dostring_in` can only
return one simple scalar across the Hook/mission-scripting boundary, so
the mission-scripting snippet packs everything into one compact string:

    "<unit_count>|<dcs_model_time_s>|<unit_name>:<vx>:<vy>:<vz>:<life>:<life0>;..."

`unit_count` is the snippet's own count, first field (self-measurement).
`dcs_model_time_s` is stamped **inside the scripting state** via
`timer.getTime()`, never in the Hook via `DCS.getRealTime()` -- replay
determinism depends on it. Empty population still returns a well-formed
string (`"0|<t>|"`, entries empty).

**`life`/`life0` are the two trailing fields**, riding this feed because
it is already "per-unit mission-scripting state joined by `unit_name`";
only its *name* says velocity. Each is either a float or the literal
string `"nil"` (the Hook's own `getLife()`/`getLife0()` `pcall` failed or
returned a non-number) -- `UnitVelocitySample.life`/`life0` are `None` in
that case, never a guessed `0.0`, the same tri-state discipline
`WorldObjectCandidate.heading_true_deg` uses on the body-layer side.

**Entries without the trailing pair still parse**, for a deployed Hook
that lags the repo (`_parse_entry`'s own comment has the disambiguation
rule): a 4-field `"<unit_name>:<vx>:<vy>:<vz>"` entry is accepted with
`life`/`life0` both `None`.

The Hook script wraps that string plus its own `os.clock()`-measured
`bridge_call_ms` (the per-call bridge cost, unmeasurable from the Mac
side) into one JSON UDP datagram to
`collector.unit_velocity_receiver.UnitVelocityReceiver`:

    {"payload": "<compact string above>", "bridge_call_ms": <float>}

The optional `wingman_status` string starts with the census mission sequence.
Each following line is `<hex UTF-8 unit name>|<kg or ->|<ammo or ->`, where
ammo is a comma-separated list of `<hex UTF-8 weapon name>:<count>`.
An empty ammo list means known empty. The companion shares the snapshot's
timestamps and is decoded independently of velocity. The Hook omits a
companion larger than 8192 bytes or one that would overflow the UDP datagram.

The optional `unit_ids` companion carries `<hex UTF-8 unit name>|<mission ID>`
rows separated by newlines. It shares the snapshot timestamps and is omitted
first if the envelope would overflow the UDP datagram.

The optional `wingman_ammo_groups` companion uses the same row framing with
unused fuel fields and matches the same mission and weapon count. Older peers
continue to use the unchanged named ammunition counts.

`UnitVelocitySnapshot.from_wire` is the only supported way to turn the envelope
into the typed record the rest of the pipeline works with -- mirrors
`world_objects.WorldObjectsSnapshot.from_dict`'s role for that sibling feed.

Velocity components are DCS-native x/y/z, metres/second -- `y` is the
vertical axis (DCS convention, same as every other DCS vector this project
handles), `x`/`z` the north-like/east-like horizontal axes. Passed through
unconverted; unit conversion (if any) is `perception.motion`'s job on the
consuming side, not this schema's.

`samples` is keyed by `unit_name`, since `LoGetWorldObjects` and the
mission-scripting environment share no other identifier. Built from the
wire string's semicolon-separated entries; **a duplicate `unit_name`
within one poll is resolved last-entry-wins at this parsing step** (a
`dict` has no other way to hold two values under one key) -- a different,
cheaper concern from the "non-unique `UnitName`" collision in
`perception.association`'s join: that one is about two *world-object*
candidates sharing a name and needing both dropped to `None`, which
requires the candidate pool this module never sees. A duplicate purely
within the velocity feed itself (two Mission-Scripting units sharing a
name) is a rarer, mission-authoring-level oddity, not something this
schema can raise past without breaking `from_wire`'s single-pass parse."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any


class UnitVelocityParseError(ValueError):
    """Raised when a unit-velocity wire payload does not match the expected
    shape."""


@dataclass(frozen=True, slots=True)
class UnitVelocitySample:
    """One unit's velocity vector for one poll, DCS-native m/s, plus its
    optional life/life0 pair -- see module docstring. `life`/`life0` are
    `None` when the wire entry carried no life fields at all (a 4-field
    entry) or when the Hook's own read failed (the wire's `"nil"` literal)
    -- never a guessed `0.0`."""

    unit_name: str
    vx: float
    vy: float
    vz: float
    life: float | None = None
    life0: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"vx": self.vx, "vy": self.vy, "vz": self.vz}
        # Omitted, not `null`, when absent -- keeps readers of this dict
        # (and the shape `test_to_dict_round_trips_samples` pins)
        # byte-for-byte stable when no life data was carried.
        if self.life is not None:
            data["life"] = self.life
        if self.life0 is not None:
            data["life0"] = self.life0
        return data


@dataclass(frozen=True, slots=True)
class WingmanStatus:
    fuel_kg: float | None
    ammo: dict[str, int] | None
    ammo_groups: dict[str, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"fuel_kg": self.fuel_kg, "ammo": self.ammo}
        if self.ammo_groups is not None:
            data["ammo_groups"] = self.ammo_groups
        return data


def _parse_fuel(text: str) -> float | None:
    try:
        fuel = float(text)
    except ValueError:
        return None
    return fuel if math.isfinite(fuel) and fuel >= 0 else None


def _parse_ammo(text: str) -> dict[str, int] | None:
    if text == "-":
        return None
    ammo: dict[str, int] = {}
    entries = text.split(",") if text else []
    if len(entries) > 64:
        return None
    try:
        for entry in entries:
            weapon_hex, count_text = entry.split(":")
            if len(weapon_hex) > 256 or len(count_text) > 7:
                return None
            weapon = bytes.fromhex(weapon_hex).decode("utf-8")
            count = int(count_text)
            if not weapon.isprintable() or not 0 < count <= 1000000:
                return None
            ammo[weapon] = ammo.get(weapon, 0) + count
    except ValueError:
        return None
    return ammo


def _parse_wingman_status(raw: object) -> tuple[int, dict[str, WingmanStatus]] | None:
    """Optional sidecar with an independent failure boundary."""
    if not isinstance(raw, str) or not 1 <= len(raw) <= 8192:
        return None
    sequence, *rows = raw.split("\n")
    if (
        len(rows) > 16
        or len(sequence) > 12
        or not sequence.isascii()
        or not sequence.isdecimal()
    ):
        return None
    wingmen = {}
    try:
        for row in rows:
            name_hex, fuel_text, ammo_text = row.split("|")
            name = bytes.fromhex(name_hex).decode("utf-8")
            if not name or len(name_hex) > 512 or name in wingmen:
                return None
            wingmen[name] = WingmanStatus(
                _parse_fuel(fuel_text), _parse_ammo(ammo_text)
            )
    except ValueError:
        return None
    return int(sequence), wingmen


def _parse_wingman_attitude(
    raw: object,
) -> tuple[int, dict[str, tuple[float, float]]] | None:
    if not isinstance(raw, str) or not 1 <= len(raw) <= 8192:
        return None
    sequence, *rows = raw.split("\n")
    if (
        len(rows) > 16
        or len(sequence) > 12
        or not sequence.isascii()
        or not sequence.isdecimal()
    ):
        return None
    wingmen: dict[str, tuple[float, float]] = {}
    try:
        for row in rows:
            name_hex, pitch_text, bank_text = row.split("|")
            if not 1 <= len(name_hex) <= 512 or any(
                char not in "0123456789abcdefABCDEF" for char in name_hex
            ):
                return None
            name = bytes.fromhex(name_hex).decode("utf-8")
            pitch, bank = float(pitch_text), float(bank_text)
            if name in wingmen or not (
                -math.pi / 2 <= pitch <= math.pi / 2 and -math.pi <= bank <= math.pi
            ):
                return None
            wingmen[name] = pitch, bank
    except ValueError:
        return None
    return int(sequence), wingmen


def _parse_unit_ids(raw: object) -> dict[str, int]:
    if not isinstance(raw, str) or not 0 < len(raw) <= 32768:
        return {}
    rows: list[tuple[str, int]] = []
    for row in raw.split("\n"):
        encoded_name, sep, raw_id = row.partition("|")
        if not (
            sep
            and encoded_name
            and 0 < len(raw_id) <= 16
            and raw_id.isascii()
            and raw_id.isdecimal()
        ):
            return {}
        try:
            name = bytes.fromhex(encoded_name).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return {}
        unit_id = int(raw_id)
        if not name or not 0 < unit_id < 2**53:
            return {}
        rows.append((name, unit_id))
    names = Counter(name for name, _ in rows)
    ids = Counter(unit_id for _, unit_id in rows)
    return {
        name: unit_id
        for name, unit_id in rows
        if names[name] == 1 and ids[unit_id] == 1
    }


@dataclass(frozen=True, slots=True)
class UnitVelocitySnapshot:
    """All unit velocities from one mission-scripting poll, plus that poll's
    dual-clock timestamps -- mirrors `WorldObjectsSnapshot`'s provenance
    shape -- and the self-measurement diagnostics (`unit_count`,
    `bridge_call_ms`)."""

    dcs_model_time_s: float
    received_wall_clock_s: float
    unit_count: int
    bridge_call_ms: float
    samples: dict[str, UnitVelocitySample]
    wingman_status: tuple[int, dict[str, WingmanStatus]] | None = None
    wingman_attitude: tuple[int, dict[str, tuple[float, float]]] | None = None
    unit_ids: dict[str, int] | None = None

    @staticmethod
    def from_wire(
        payload: str,
        *,
        bridge_call_ms: float,
        received_wall_clock_s: float,
        wingman_status: object = None,
        wingman_ammo_groups: object = None,
        wingman_attitude: object = None,
        unit_ids: object = None,
    ) -> UnitVelocitySnapshot:
        """Parse one `"<unit_count>|<dcs_model_time_s>|<entries>"` compact
        string (module docstring) into a typed snapshot. `entries` may be
        empty (no units this poll)."""
        parts = payload.split("|", 2)
        if len(parts) != 3:
            raise UnitVelocityParseError(
                f"expected '<count>|<t>|<entries>', got {payload!r}"
            )
        count_str, t_str, entries_str = parts
        try:
            unit_count = int(count_str)
        except ValueError as exc:
            raise UnitVelocityParseError(
                f"field 'unit_count' must be an integer, got {count_str!r}"
            ) from exc
        try:
            dcs_model_time_s = float(t_str)
        except ValueError as exc:
            raise UnitVelocityParseError(
                f"field 'dcs_model_time_s' must be a number, got {t_str!r}"
            ) from exc

        samples: dict[str, UnitVelocitySample] = {}
        for entry in entries_str.split(";"):
            if not entry:
                continue
            sample = _parse_entry(entry)
            samples[sample.unit_name] = sample

        status = _parse_wingman_status(wingman_status)
        groups = _parse_wingman_status(wingman_ammo_groups)
        if status is not None and groups is not None and status[0] == groups[0]:
            for name, row in groups[1].items():
                current = status[1].get(name)
                if (
                    current is not None
                    and current.ammo is not None
                    and row.ammo is not None
                    and sum(current.ammo.values()) == sum(row.ammo.values())
                ):
                    status[1][name] = replace(current, ammo_groups=row.ammo)

        return UnitVelocitySnapshot(
            dcs_model_time_s=dcs_model_time_s,
            received_wall_clock_s=received_wall_clock_s,
            unit_count=unit_count,
            bridge_call_ms=bridge_call_ms,
            samples=samples,
            wingman_status=status,
            wingman_attitude=_parse_wingman_attitude(wingman_attitude),
            unit_ids=_parse_unit_ids(unit_ids) or None,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "dcs_model_time_s": self.dcs_model_time_s,
            "received_wall_clock_s": self.received_wall_clock_s,
            "unit_count": self.unit_count,
            "bridge_call_ms": self.bridge_call_ms,
            "samples": {
                name: sample.to_dict() for name, sample in self.samples.items()
            },
        }

        if self.unit_ids is not None:
            data["unit_ids"] = self.unit_ids
        if self.wingman_status is not None:
            sequence, wingmen = self.wingman_status
            data["wingman_status"] = {
                "sequence": sequence,
                "wingmen": {name: status.to_dict() for name, status in wingmen.items()},
            }
        if self.wingman_attitude is not None:
            sequence, attitudes = self.wingman_attitude
            data["wingman_attitude"] = {
                "sequence": sequence,
                "wingmen": {
                    name: {"pitch_rad": pitch, "bank_rad": bank}
                    for name, (pitch, bank) in attitudes.items()
                },
            }
        return data


def _parse_life_field(value: str, *, entry: str, field_name: str) -> float | None:
    if value == "nil":
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise UnitVelocityParseError(
            f"field {field_name!r} must be a number or 'nil', got {entry!r}"
        ) from exc


def _parse_entry(entry: str) -> UnitVelocitySample:
    # rsplit rather than split: a unit_name is not expected to contain a
    # colon, but DCS mission-editor names are free text and this keeps a
    # stray colon in the name from misaligning the trailing numeric fields
    # -- a defensive posture toward untrusted Hook-side strings.
    #
    # **Format disambiguated by field count, not by a version marker.** Try
    # the 6-field shape first (`rsplit(":", 5)`): it produces exactly 6
    # parts only when the entry carries at least 5 colons, which a 4-field
    # entry (at most 3 colons added by this schema, plus however many are
    # inside the name) cannot exceed by accident for the one real test case
    # this module pins (a name itself containing a colon, `test_unit_name_
    # containing_colon_is_handled_via_rsplit`) -- that entry has exactly 4
    # colons, so `rsplit(":", 5)` yields 5 parts, not 6, and correctly falls
    # through to the 4-field parse below. A pathological name with 5+
    # colons of its own could in principle still collide; that class of
    # risk is accepted rather than adding a field-count prefix on the wire.
    six_fields = entry.rsplit(":", 5)
    if len(six_fields) == 6:
        unit_name, vx_str, vy_str, vz_str, life_str, life0_str = six_fields
        if not unit_name:
            raise UnitVelocityParseError(f"empty unit_name in entry {entry!r}")
        try:
            vx, vy, vz = float(vx_str), float(vy_str), float(vz_str)
        except ValueError as exc:
            raise UnitVelocityParseError(
                f"velocity components must be numbers, got {entry!r}"
            ) from exc
        life = _parse_life_field(life_str, entry=entry, field_name="life")
        life0 = _parse_life_field(life0_str, entry=entry, field_name="life0")
        return UnitVelocitySample(
            unit_name=unit_name, vx=vx, vy=vy, vz=vz, life=life, life0=life0
        )

    fields = entry.rsplit(":", 3)
    if len(fields) != 4:
        raise UnitVelocityParseError(
            f"expected '<unit_name>:<vx>:<vy>:<vz>[:<life>:<life0>]', got {entry!r}"
        )
    unit_name, vx_str, vy_str, vz_str = fields
    if not unit_name:
        raise UnitVelocityParseError(f"empty unit_name in entry {entry!r}")
    try:
        vx, vy, vz = float(vx_str), float(vy_str), float(vz_str)
    except ValueError as exc:
        raise UnitVelocityParseError(
            f"velocity components must be numbers, got {entry!r}"
        ) from exc
    return UnitVelocitySample(unit_name=unit_name, vx=vx, vy=vy, vz=vz)
