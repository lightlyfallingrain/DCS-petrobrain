"""`.miz` zip reading: open the archive, parse `mission` and
`l10n/DEFAULT/dictionary` via the vendored Lua parser, resolve every
`DictKey_*` reference tree-wide, and build the typed `RawMission`
intermediate representation (`miz.tree`).

No model/LLM involved -- deterministic parser only, per "code owns truth."
Kneeboard images are passed through as opaque zip-member paths; their
content is never read or parsed here (no OCR/VLM, per the plan's Stage 2
scope).

This parser is written against one real sample mission
(`mission-interpreter/research/samples/Mission 02-Bagram.miz`, gitignored,
see `mission-interpreter/research/2026-09-12-miz-validation-against-real-
sample.md`) -- expect it to need adjustment once tried against a second
mission file/DCS version, per the plan's own risk note. Fields not present
in the real sample are treated as optional with a sensible default rather
than a hard parse failure, so a merely-differently-populated mission
doesn't crash the whole parse.
"""

from __future__ import annotations

import math
import zipfile
import zlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from _vendor.dcs_lua import loads
from miz.dictionary import resolve_dict_keys
from miz.tree import (
    BriefingText,
    Coalition,
    Country,
    Group,
    RawMission,
    Route,
    RoutePoint,
    TriggerRule,
    TriggerZone,
    TriggerZoneVertex,
    Unit,
)

_MISSION_MEMBER = "mission"
_DICTIONARY_MEMBER = "l10n/DEFAULT/dictionary"
_THEATRE_MEMBER = "theatre"
_KNEEBOARD_PREFIX = "KNEEBOARD/"
#: `plans/mi-brief-prose/plan.md` Stage 1 -- a flat `ResKey -> filename`
#: table, real-bytes-confirmed present (`mission-interpreter/research/
#: 2026-12-08-pilot-brief-real-bytes.md`). Genuinely optional (not every
#: mission ships briefing images) -- tolerated the same way `_THEATRE_
#: MEMBER`'s absence already is, never a parse failure.
_MAP_RESOURCE_MEMBER = "l10n/DEFAULT/mapResource"
#: `mission.pictureFileName<R|B|N>` -- side-letter key -> the real,
#: top-level field name on `mission` (confirmed present as an array,
#: possibly empty, on every side; `pictureFileNameServer` is never read
#: here -- server-only content has no side, per the plan).
_BRIEFING_IMAGE_FIELDS: tuple[tuple[str, str], ...] = (
    ("pictureFileNameR", "R"),
    ("pictureFileNameB", "B"),
    ("pictureFileNameN", "N"),
)

#: Real coalition sides + unit-category keys confirmed against the sample
#: (`mission.coalition.<side>.country[N].<category>.group[]`). A category
#: this parser doesn't know about is skipped with no group produced for it
#: -- see `_parse_country`.
_COALITION_SIDES = ("blue", "red", "neutrals")
_UNIT_CATEGORIES = ("helicopter", "plane", "vehicle", "ship", "static")

#: Decompressed-size cap for the three Lua-table zip members (`mission`,
#: `l10n/DEFAULT/dictionary`, `l10n/DEFAULT/mapResource`) and the
#: zip-root `theatre` file. [[MI-B5]]. Measured 2026-12-08 across five
#: real sample missions (`mission-interpreter/research/samples/` and
#: `win-mac-sync/from-windows/mission-files/`, both gitignored --
#: `plans/miz-read-guards/implementation.md` has the numbers): the
#: largest `mission` entry measured was 2.52 MB (`M06.miz`); this cap
#: gives ~12x headroom over that for a much bigger mission.
MAX_LUA_MEMBER_BYTES = 32 * 1024 * 1024  # 32 MB

#: Decompressed-size cap for one briefing-image zip member
#: (`l10n/DEFAULT/<picture file>`, [[MI-B6]]'s own site in
#: `service/server.py`). Measured max ~5.0 MB (`MES-PL-M6-1-1.png`,
#: `M06.miz`) across the same sample set -- briefing images run several
#: times larger than any Lua entry, so this is its own, wider cap
#: rather than reusing `MAX_LUA_MEMBER_BYTES`.
MAX_IMAGE_MEMBER_BYTES = 64 * 1024 * 1024  # 64 MB

#: Every exception that can escape `ZipFile.open(name).read(...)` once it
#: actually decompresses a member's content -- not just `zipfile.
#: BadZipFile` (open/list time, or a CRC mismatch surfacing once a capped
#: read stops short of a lying declared size, see `read_capped_zip_
#: member`'s own docstring): `zlib.error` (corrupted deflate stream),
#: `NotImplementedError` (unsupported compression method), `RuntimeError`
#: (an encrypted entry with no password set), `EOFError` (a truncated
#: member). Mirrors `aircraft-layer/src/collector/mission_file.py`'s own
#: `_DECOMPRESSION_ERRORS` (module independence -- no shared import, root
#: `CLAUDE.md`).
_DECOMPRESSION_ERRORS: tuple[type[Exception], ...] = (
    zipfile.BadZipFile,
    NotImplementedError,
    RuntimeError,
    EOFError,
    zlib.error,
)


class MizParseError(RuntimeError):
    """Raised when a `.miz` file is missing an expected zip member, a
    member exceeds its size cap, a member fails to decompress at all, or
    the Lua parse/tree-build itself fails -- distinct from an
    individually-optional field being absent inside `mission`, which is
    tolerated (see module docstring)."""


def read_capped_zip_member(archive: zipfile.ZipFile, name: str, cap: int) -> bytes:
    """Read zip member `name` from `archive`, raising `MizParseError` if
    it is missing, its declared or actual decompressed size exceeds
    `cap` bytes, or it cannot be decompressed at all (`_DECOMPRESSION_
    ERRORS`).

    **Checking `ZipInfo.file_size` before reading is necessary but not
    sufficient.** A crafted header can *understate* a member's real size,
    and `ZipFile.read(name)` -- an unbounded read (`n=-1`) -- ignores
    that declared size once decompression starts: confirmed live
    (`plans/miz-read-guards/implementation.md`'s "ZipExtFile" finding,
    MI-B2/B5/B6 debug pass) by patching a real zip's declared
    uncompressed-size field down to a few bytes while its actual payload
    stayed hundreds of megabytes -- `archive.read(name)` still
    decompressed the real, full payload into memory (peak RSS tracked
    the real size, not the declared one) before raising `BadZipFile` on
    the resulting CRC mismatch. So a pre-read size check alone can be
    bypassed by a lying header.

    This reads through `ZipFile.open(name)` instead, capped to `cap + 1`
    bytes: the underlying zlib decompressor is given `max_length=cap + 1`
    on every call, which bounds memory to roughly `cap` bytes regardless
    of what the header claims -- confirmed live the same way (peak RSS
    stayed near the cap against the same lying-header payload). The
    upfront `file_size` check stays as a cheap fast path for the common,
    honest case (rejects before opening the member at all), but the
    capped read is what actually enforces the bound."""
    try:
        info = archive.getinfo(name)
    except KeyError as exc:
        raise MizParseError(f"'.miz' archive is missing member {name!r}") from exc
    if info.file_size > cap:
        raise MizParseError(
            f"zip member {name!r} declares {info.file_size} bytes, over the "
            f"{cap}-byte cap"
        )
    try:
        with archive.open(name) as handle:
            data = handle.read(cap + 1)
    except _DECOMPRESSION_ERRORS as exc:
        raise MizParseError(f"could not decompress zip member {name!r}: {exc}") from exc
    if len(data) > cap:
        raise MizParseError(
            f"zip member {name!r} is over the {cap}-byte cap (read exceeded it)"
        )
    return data


def _read_capped_text_member(archive: zipfile.ZipFile, name: str, cap: int) -> str:
    data = read_capped_zip_member(archive, name, cap)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MizParseError(f"zip member {name!r} is not valid UTF-8: {exc}") from exc


def read_miz(path: str | Path) -> RawMission:
    """Read and parse a `.miz` file into a `RawMission`."""
    mission_lua, dictionary_lua, theatre_text, kneeboard_images, map_resource_lua = (
        _read_zip_members(path)
    )

    try:
        mission_root = loads(mission_lua)
    except (SyntaxError, RecursionError) as exc:
        raise MizParseError(f"failed to parse the 'mission' Lua table: {exc}") from exc
    try:
        dictionary_root = loads(dictionary_lua)
    except (SyntaxError, RecursionError) as exc:
        raise MizParseError(
            f"failed to parse the 'l10n/DEFAULT/dictionary' Lua table: {exc}"
        ) from exc

    if "mission" not in mission_root:
        raise MizParseError(
            "'mission' Lua file did not assign a top-level 'mission' variable"
        )
    dictionary: dict[str, str] = dictionary_root.get("dictionary", {})

    map_resource: dict[str, str] = {}
    if map_resource_lua is not None:
        try:
            map_resource_root = loads(map_resource_lua)
        except (SyntaxError, RecursionError) as exc:
            raise MizParseError(
                f"failed to parse the 'l10n/DEFAULT/mapResource' Lua table: {exc}"
            ) from exc
        raw_map_resource = map_resource_root.get("mapResource", {})
        if isinstance(raw_map_resource, dict):
            map_resource = {
                str(key): value
                for key, value in raw_map_resource.items()
                if isinstance(value, str)
            }

    try:
        mission_tree = resolve_dict_keys(mission_root["mission"], dictionary)
        return _build_raw_mission(
            theatre_text, mission_tree, kneeboard_images, map_resource
        )
    except TypeError as exc:
        # `_as_ordered_list`'s `sorted(value.keys())` raises `TypeError`
        # on a Lua table with mixed `str`/`int` keys -- [[MI-B2]] Finding
        # 3. Caught here, around the whole tree-build walk, rather than
        # at every individual `_as_ordered_list` call site.
        raise MizParseError(f"malformed mission table: {exc}") from exc


def _read_zip_members(
    path: str | Path,
) -> tuple[str, str, str, tuple[str, ...], str | None]:
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        for required in (_MISSION_MEMBER, _DICTIONARY_MEMBER):
            if required not in names:
                raise MizParseError(
                    f"'.miz' archive is missing required member {required!r}"
                )
        mission_lua = _read_capped_text_member(
            archive, _MISSION_MEMBER, MAX_LUA_MEMBER_BYTES
        )
        dictionary_lua = _read_capped_text_member(
            archive, _DICTIONARY_MEMBER, MAX_LUA_MEMBER_BYTES
        )
        theatre_text = (
            _read_capped_text_member(
                archive, _THEATRE_MEMBER, MAX_LUA_MEMBER_BYTES
            ).strip()
            if _THEATRE_MEMBER in names
            else ""
        )
        kneeboard_images = tuple(
            sorted(
                name
                for name in names
                if name.startswith(_KNEEBOARD_PREFIX) and not name.endswith("/")
            )
        )
        map_resource_lua = (
            _read_capped_text_member(
                archive, _MAP_RESOURCE_MEMBER, MAX_LUA_MEMBER_BYTES
            )
            if _MAP_RESOURCE_MEMBER in names
            else None
        )
    return mission_lua, dictionary_lua, theatre_text, kneeboard_images, map_resource_lua


def _resolve_briefing_images(
    mission: Mapping[str, Any], map_resource: Mapping[str, str]
) -> Mapping[str, tuple[str, ...]]:
    """`mission.pictureFileName<R|B|N>` (each an ordered list of
    `ResKey_ImageBriefing_*` strings, real-bytes-confirmed present as an
    array even when empty) resolved through `map_resource` -- a `ResKey`
    with no entry in `map_resource` (an absent/malformed map, or a key the
    table doesn't carry) is dropped rather than guessed at, never raising
    the whole parse."""
    images: dict[str, tuple[str, ...]] = {}
    for field, letter in _BRIEFING_IMAGE_FIELDS:
        res_keys = _as_ordered_list(mission.get(field, {}))
        images[letter] = tuple(
            map_resource[key]
            for key in res_keys
            if isinstance(key, str) and key in map_resource
        )
    return images


def _build_raw_mission(
    theatre_text: str,
    mission: Mapping[str, Any],
    kneeboard_images: tuple[str, ...],
    map_resource: Mapping[str, str],
) -> RawMission:
    # `mission["theatre"]` (real bytes confirm this key exists inline too,
    # not just the zip-root `theatre` file) is preferred when present since
    # it's part of the substituted tree already; fall back to the zip-root
    # file otherwise.
    theatre = str(mission.get("theatre", theatre_text)) or theatre_text

    coalition_root: Mapping[str, Any] = mission.get("coalition", {})
    coalitions = tuple(
        _parse_coalition(side, coalition_root[side])
        for side in _COALITION_SIDES
        if side in coalition_root
    )

    triggers_root: Mapping[str, Any] = mission.get("triggers", {})
    trigger_zones = tuple(
        _parse_trigger_zone(z) for z in _as_ordered_list(triggers_root.get("zones", {}))
    )

    trigger_rules = tuple(
        _parse_trigger_rule(r) for r in _as_ordered_list(mission.get("trigrules", {}))
    )

    briefing = BriefingText(
        description_text=mission.get("descriptionText"),
        description_blue_task=mission.get("descriptionBlueTask"),
        description_red_task=mission.get("descriptionRedTask"),
        description_neutrals_task=mission.get("descriptionNeutralsTask"),
        sortie=mission.get("sortie"),
    )

    return RawMission(
        theatre=theatre,
        date=dict(mission.get("date", {})),
        weather=dict(mission.get("weather", {})),
        coalitions=coalitions,
        trigger_zones=trigger_zones,
        trigger_rules=trigger_rules,
        briefing=briefing,
        kneeboard_images=kneeboard_images,
        briefing_images=_resolve_briefing_images(mission, map_resource),
        trig_raw=dict(mission.get("trig", {})),
        raw=mission,
    )


def _finite_float(value: Any) -> float | None:
    """`float(value)`, or `None` if `value` is missing or does not parse
    to a finite number (NaN/Inf included -- `math.isfinite` is the check,
    not `isinstance`, since `float("nan")` and `float("inf")` both parse
    without raising). Mirrors `runtime/route_read.py`'s own
    `math.isfinite` check for the same "a value parsed from the `.miz`
    file crosses a boundary" reason (root `CLAUDE.md`, "Sane values,
    always") -- here the caller's posture is "no guessed value" (the
    plan's own Invariants section), so a non-finite source value degrades
    to absent rather than raising/failing the whole parse."""
    if value is None:
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def _as_ordered_list(value: Any) -> list[Any]:
    """DCS's Lua tables use `[1]`, `[2]`, ... integer keys for what are
    really arrays; the vendored parser (`_vendor.dcs_lua.loads`) returns
    these as plain dicts keyed by int, not Python lists. This normalizes
    either shape (dict-of-ints or an already-empty-list `{}`) into an
    order-preserving list."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value[key] for key in sorted(value.keys())]
    return []


def _parse_coalition(side: str, node: Mapping[str, Any]) -> Coalition:
    countries = tuple(
        _parse_country(c) for c in _as_ordered_list(node.get("country", {}))
    )
    bullseye_node = node.get("bullseye")
    bullseye = None
    if (
        isinstance(bullseye_node, dict)
        and "x" in bullseye_node
        and "y" in bullseye_node
    ):
        bullseye_x = _finite_float(bullseye_node["x"])
        bullseye_y = _finite_float(bullseye_node["y"])
        if bullseye_x is not None and bullseye_y is not None:
            bullseye = (bullseye_x, bullseye_y)
    return Coalition(side=side, countries=countries, bullseye=bullseye)


def _parse_country(node: Mapping[str, Any]) -> Country:
    groups: list[Group] = []
    for category in _UNIT_CATEGORIES:
        category_node = node.get(category)
        if not isinstance(category_node, dict):
            continue
        for group_node in _as_ordered_list(category_node.get("group", {})):
            groups.append(_parse_group(group_node, category))
    return Country(
        name=str(node.get("name", "")),
        country_id=int(node.get("id", 0)),
        groups=tuple(groups),
    )


def _parse_group(node: Mapping[str, Any], category: str) -> Group:
    route_node = node.get("route")
    route = _parse_route(route_node) if isinstance(route_node, dict) else None
    units = tuple(_parse_unit(u) for u in _as_ordered_list(node.get("units", {})))
    frequency_raw = node.get("frequency")
    modulation_raw = node.get("modulation")
    return Group(
        group_id=int(node.get("groupId", 0)),
        name=str(node.get("name", "")),
        category=category,
        hidden=bool(node.get("hidden", False)),
        hidden_on_planner=bool(node.get("hiddenOnPlanner", False)),
        hidden_on_mfd=bool(node.get("hiddenOnMFD", False)),
        late_activation=bool(node.get("lateActivation", False)),
        route=route,
        units=units,
        raw=node,
        task=str(node.get("task", "")),
        frequency=_finite_float(frequency_raw),
        modulation=int(modulation_raw) if modulation_raw is not None else None,
    )


def _parse_unit(node: Mapping[str, Any]) -> Unit:
    return Unit(
        unit_id=int(node.get("unitId", 0)),
        name=str(node.get("name", "")),
        type=str(node.get("type", "")),
        x=float(node.get("x", 0.0)),
        y=float(node.get("y", 0.0)),
        skill=str(node.get("skill", "")),
        raw=node,
        callsign=_parse_callsign(node.get("callsign")),
    )


def _parse_callsign(raw: Any) -> int | Mapping[str, Any] | None:
    # Two real shapes, confirmed -- see `miz.tree.Unit`'s docstring. `bool`
    # is deliberately excluded even though it is an `int` subclass: no
    # real `callsign` value is ever boolean.
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    return None


def _parse_route(node: Mapping[str, Any]) -> Route:
    points = tuple(
        _parse_route_point(p) for p in _as_ordered_list(node.get("points", {}))
    )
    return Route(points=points)


def _parse_route_point(node: Mapping[str, Any]) -> RoutePoint:
    return RoutePoint(
        x=float(node.get("x", 0.0)),
        y=float(node.get("y", 0.0)),
        alt=float(node.get("alt", 0.0)),
        alt_type=str(node.get("alt_type", "")),
        speed=float(node.get("speed", 0.0)),
        type=str(node.get("type", "")),
        action=str(node.get("action", "")),
        eta=float(node.get("ETA", 0.0)),
        eta_locked=bool(node.get("ETA_locked", False)),
        raw=node,
    )


def _parse_trigger_zone(node: Mapping[str, Any]) -> TriggerZone:
    # DCS ships this key genuinely misspelled -- "verticies", not
    # "vertices". Do not respell it; see `miz.tree.TriggerZone`'s docstring.
    vertices_node = node.get("verticies")
    vertices = (
        tuple(
            TriggerZoneVertex(x=float(v.get("x", 0.0)), y=float(v.get("y", 0.0)))
            for v in _as_ordered_list(vertices_node)
        )
        if vertices_node is not None
        else None
    )
    radius = node.get("radius")
    return TriggerZone(
        zone_id=int(node.get("zoneId", 0)),
        name=str(node.get("name", "")),
        kind=int(node.get("type", 0)),
        x=float(node.get("x", 0.0)),
        y=float(node.get("y", 0.0)),
        radius=float(radius) if radius is not None else None,
        vertices=vertices,
        hidden=bool(node.get("hidden", False)),
        raw=node,
    )


def _parse_trigger_rule(node: Mapping[str, Any]) -> TriggerRule:
    conditions = tuple(_as_ordered_list(node.get("rules", {})))
    actions = tuple(_as_ordered_list(node.get("actions", {})))
    return TriggerRule(
        predicate=str(node.get("predicate", "")),
        comment=str(node.get("comment", "")),
        eventlist=str(node.get("eventlist", "")),
        conditions=conditions,
        actions=actions,
    )
