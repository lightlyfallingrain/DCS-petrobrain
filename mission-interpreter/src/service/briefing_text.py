"""The pilot's printed brief: a fixed-template renderer, not a generic
key-value dump -- `plans/mi-briefing-reading/plan.md` Stage 7. Replaces
the original `render_briefing` (a generic walk over `RuntimeMissionUnderstanding`'s
own JSON shape), which is exactly the "little value in key-value pair
lists for me" the user named (explore notes, 2026-12-07).

**Section order follows the explore notes' own worked layout
verbatim** (`plans/mi-briefing-reading/explore-notes.md`): Mission /
Flight / Route / Support / Threat / Friendly operations / Bullseye, then
start date-time / Side / Flight / Task, then Weather, then Take off and
departure -- ending with the radio presets (decision #6: "take them,
append to end of briefing"). A section whose content is empty is omitted
entirely, never printed with an empty header.

**Operates on plain `Mapping[str, Any]` data (a `dataclasses.asdict()`'d
`BriefingFacts`/`BriefingNarrative`), not the dataclasses themselves** --
a deliberate deviation from the plan's own signature sketch
(`render_pilot_briefing(facts: BriefingFacts, narrative:
BriefingNarrative) -> str`), for one reason: `service/runs.py`'s
"reused reading" path (`_print_saved_reading`) has only the stored
`understanding.json`'s JSON dict to work from (`service/store.py`'s own
"loads return plain JSON-shaped dicts, never reconstructed dataclasses"
convention) -- reconstructing real dataclass instances from that JSON
would be a second, parallel deserializer this module has no other reader
that needs. A fresh run's own `BriefingFacts`/`BriefingNarrative`
instances are converted once, via `dataclasses.asdict`, at the one call
site in `runs.py`, so both paths share this one renderer.

**Nav-table rendering does not reproduce the mission author's exact
prose** (e.g. explore notes' "Taftanaz > 325 deg, 37 km > Ryehanli
area... ELT on ARK-UD channel 4, Taftanaz") -- that sentence blends
structured nav data with free-text operational detail (the ELT channel)
that is not itself a `BriefingFacts` field anywhere in this pipeline.
Each leg is rendered as `<place or WPn> -> <bearing>, <distance> ->
<place or WPn+1>`, using `NavLeg.from_place_name`/`.to_place_name` when a
waypoint resolved to a place, falling back to its index otherwise."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from miz.weapon_short_names import short_weapon_name

#: `weather.wind[*].level` -> a short display label -- real, DCS-shipped
#: keys (`schema.briefing_facts._WIND_LEVEL_ALTITUDES_M`), duplicated
#: here as a display-only mapping rather than imported (that dict is
#: keyed by the same raw strings, not by altitude, so there is nothing
#: to reuse beyond the three literal keys).
_WIND_LEVEL_LABELS: dict[str, str] = {
    "atGround": "GRND",
    "at2000": "2000 m",
}

#: Wind levels the brief does not print: 8000 m is far above where a
#: Mi-24P flies (user, 2026-12-07, "fix the other minor things"). The
#: data keeps it.
_WIND_LEVELS_NOT_PRINTED: frozenset[str] = frozenset({"at8000"})


def render_pilot_briefing(
    facts: Mapping[str, Any], narrative: Mapping[str, Any] | None
) -> str:
    """The fixed-template pilot's brief body (no title/footer -- see
    `service/runs.py` for how the MI service wraps this with a run
    title and the console-answers appendix)."""
    lines: list[str] = []

    mission_summary = narrative.get("mission_summary") if narrative else None
    if mission_summary:
        lines.append(f"Mission: {mission_summary}")

    # "Flight:" is printed once, in the side/flight/task block below
    # (user, 2026-12-07).
    flight_line = _flight_line(facts)

    nav_lines = _nav_table_lines(facts.get("nav_table"))
    if nav_lines:
        lines.append("Route:")
        lines.extend(f"  {line}" for line in nav_lines)

    support = narrative.get("support") if narrative else None
    if support:
        lines.append("Support:")
        lines.extend(f"  - {item}" for item in support)

    threat = narrative.get("threat") if narrative else None
    if threat:
        lines.append(f"Threat: {threat}")

    friendly_operations = narrative.get("friendly_operations") if narrative else None
    if friendly_operations:
        lines.append("Friendly operations:")
        lines.extend(f"  - {item}" for item in friendly_operations)

    bullseye_name = facts.get("bullseye_name")
    if bullseye_name:
        lines.append(f"Bullseye: {bullseye_name}")

    start_line = _start_line(facts)
    other_items: list[str] = []
    if start_line:
        other_items.append(f"Start date-time: {start_line}")
    if facts.get("side"):
        other_items.append(f"Side: {facts['side']}")
    if flight_line:
        other_items.append(f"Flight: {flight_line}")
    if facts.get("task"):
        other_items.append(f"Task: {facts['task']}")
    if other_items:
        lines.append("")
        lines.extend(other_items)

    weather_lines = _weather_lines(facts.get("weather"))
    if weather_lines:
        lines.append("")
        lines.append("Weather:")
        lines.extend(f"  {line}" for line in weather_lines)

    departure_lines = _departure_lines(facts)
    if departure_lines:
        lines.append("")
        lines.append("Take off and departure:")
        lines.extend(f"  {line}" for line in departure_lines)

    return "\n".join(lines) + "\n"


def _flight_line(facts: Mapping[str, Any]) -> str | None:
    flight = facts.get("flight")
    if not flight:
        return None
    own_callsign = facts.get("own_callsign")
    return f"{flight} callsign {own_callsign}" if own_callsign else str(flight)


def _nav_table_lines(nav_table: Any) -> list[str]:
    if not isinstance(nav_table, Sequence):
        return []
    lines: list[str] = []
    for leg in nav_table:
        if not isinstance(leg, Mapping):
            continue
        from_label = leg.get("from_place_name") or f"WP{leg.get('from_index')}"
        to_label = leg.get("to_place_name") or f"WP{leg.get('to_index')}"
        bearing = leg.get("true_bearing_deg")
        distance_m = leg.get("distance_m")
        if not isinstance(bearing, (int, float)) or not isinstance(
            distance_m, (int, float)
        ):
            continue
        lines.append(
            f"{from_label} -> {bearing:.0f}°, {distance_m / 1000.0:.1f} km -> "
            f"{to_label}"
        )
    return lines


def _start_line(facts: Mapping[str, Any]) -> str | None:
    date = facts.get("start_date_iso")
    time = facts.get("start_time")
    if date and time:
        return f"{date} {time}"
    return str(date or time) if (date or time) else None


def _weather_lines(weather: Any) -> list[str]:
    if not isinstance(weather, Mapping):
        return []
    lines: list[str] = []
    temperature_c = weather.get("temperature_c")
    if isinstance(temperature_c, (int, float)):
        lines.append(f"Temp: {temperature_c:+.0f}C")
    qnh_hpa = weather.get("qnh_hpa")
    qnh_mmhg = weather.get("qnh_mmhg")
    qnh_inhg = weather.get("qnh_inhg")
    if all(isinstance(v, (int, float)) for v in (qnh_hpa, qnh_mmhg, qnh_inhg)):
        lines.append(
            f"QNH: {qnh_hpa:.2f} hPa / {qnh_mmhg:.0f} mmHg / {qnh_inhg:.2f} inHg"
        )
    cloud_base_m = weather.get("cloud_base_m")
    if isinstance(cloud_base_m, (int, float)):
        lines.append(f"Cloud cover: base {cloud_base_m:.0f} m")
    wind = weather.get("wind")
    if isinstance(wind, Sequence) and wind:
        lines.append("Nav wind:")
        for reading in wind:
            if not isinstance(reading, Mapping):
                continue
            level = reading.get("level")
            speed = reading.get("speed_mps")
            from_bearing = reading.get("from_bearing_deg")
            if not isinstance(speed, (int, float)) or not isinstance(
                from_bearing, (int, float)
            ):
                continue
            if str(level) in _WIND_LEVELS_NOT_PRINTED:
                continue
            label = _WIND_LEVEL_LABELS.get(str(level), str(level))
            lines.append(f"  - at {label} {speed:.0f} m/s, {from_bearing:.0f}°")
    turbulence_mps = weather.get("turbulence_mps")
    if isinstance(turbulence_mps, (int, float)):
        lines.append(f"Turbulence: {turbulence_mps:.1f} m/s")
    return lines


def _departure_lines(facts: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    own_callsign = facts.get("own_callsign")
    if own_callsign:
        lines.append(f"Group name: {own_callsign}")
    departure_field_name = facts.get("departure_field_name")
    if departure_field_name:
        lines.append(f"AB/FARP: {departure_field_name}")
    lines.extend(_loadout_lines(facts.get("loadout")))
    unit_type = facts.get("ownship_unit_type")
    lines.extend(
        _radio_preset_lines(
            facts.get("radio_presets"),
            unit_type if isinstance(unit_type, str) else None,
        )
    )
    return lines


def _loadout_lines(loadout: Any) -> list[str]:
    if not isinstance(loadout, Mapping):
        return []
    lines: list[str] = []
    fuel_kg = loadout.get("fuel_kg")
    if isinstance(fuel_kg, (int, float)):
        lines.append(f"Fuel: {fuel_kg:.0f} kg")
    pylons = loadout.get("pylons")
    if isinstance(pylons, Sequence) and pylons:
        lines.append("Loadout:")
        lines.extend(f"  - {item}" for item in _loadout_items(pylons, loadout))
    return lines


def _loadout_items(pylons: Sequence[Any], loadout: Mapping[str, Any]) -> list[str]:
    """One line per distinct weapon, by short display name
    (`miz.weapon_short_names`, Stage 5: count + designation only, e.g.
    "20 x S-8OFP2" -- supersedes the long `miz.weapon_names.weapon_name`
    this used before Stage 5), with the pylon numbers it hangs on, in
    first-pylon order."""
    stations_raw = loadout.get("stations")
    stations: Sequence[Any] = stations_raw if isinstance(stations_raw, Sequence) else ()
    order: list[str] = []
    where: dict[str, list[str]] = {}
    for index, clsid in enumerate(pylons):
        name = short_weapon_name(str(clsid))
        if name not in where:
            order.append(name)
            where[name] = []
        station = stations[index] if index < len(stations) else None
        if isinstance(station, int) and not isinstance(station, bool):
            where[name].append(str(station))
    items: list[str] = []
    for name in order:
        numbers = where[name]
        if numbers:
            label = "pylon" if len(numbers) == 1 else "pylons"
            items.append(f"{name} ({label} {', '.join(numbers)})")
        else:
            items.append(name)
    return items


def _sorted_channel_keys(channels: Mapping[str, Any]) -> list[str]:
    try:
        return sorted(channels.keys(), key=int)
    except (TypeError, ValueError):
        return sorted(channels.keys())


#: Radios whose cockpit channel selector counts from 0 while the mission
#: file lists presets from 1 (user, 2026-12-07: "R-828 and R-863 behave
#: the same in all aircraft that have them", both from 0; a CSAR
#: mission's author text gives "119.700 MHz CHANNEL 9" for the file's
#: 10th R-863 preset).
_ZERO_BASED_RADIOS: frozenset[str] = frozenset({"R-863", "R-828"})

#: `(aircraft type, mission-file radio id)` -> that cockpit radio's name.
#: Mi-24P: confirmed against two real Syria missions' preset frequencies
#: (VHF on 1, FM 21.5-59.9 MHz on 2). Mi-8MT: same radio set, from DCS
#: knowledge, not yet checked against a real mission file. Radios not
#: listed print as "Radio <id>" with the file's own numbering.
_COCKPIT_RADIOS: dict[tuple[str, str], str] = {
    ("Mi-24P", "1"): "R-863",
    ("Mi-24P", "2"): "R-828",
    ("Mi-8MT", "1"): "R-863",
    ("Mi-8MT", "2"): "R-828",
}


def _radio_preset_lines(radio_presets: Any, unit_type: str | None) -> list[str]:
    """Appended at the very end of the whole brief (decision #6, "take
    them, append to end of briefing") -- this is always this renderer's
    last-written content, since `Take off and departure` is itself the
    template's last section. Channel numbers are the cockpit's own where
    `_COCKPIT_RADIOS` knows the radio."""
    if not isinstance(radio_presets, Mapping) or not radio_presets:
        return []
    lines: list[str] = ["Radio presets:"]
    wrote_any = False
    for radio_id in _sorted_channel_keys(radio_presets):
        radio = radio_presets[radio_id]
        channels = radio.get("channels") if isinstance(radio, Mapping) else None
        if not isinstance(channels, Mapping) or not channels:
            continue
        name = _COCKPIT_RADIOS.get(
            (unit_type or "", str(radio_id)), f"Radio {radio_id}"
        )
        offset = -1 if name in _ZERO_BASED_RADIOS else 0
        parts = [
            f"ch{_shifted(ch, offset)}: {channels[ch]:.3f} MHz"
            for ch in _sorted_channel_keys(channels)
            if isinstance(channels[ch], (int, float))
        ]
        if parts:
            lines.append(f"  {name}: {', '.join(parts)}")
            wrote_any = True
    return lines if wrote_any else []


def _shifted(channel: Any, offset: int) -> str:
    try:
        return str(int(str(channel)) + offset)
    except ValueError:
        return str(channel)


def render_briefing_report(
    facts: Mapping[str, Any],
    narrative: Mapping[str, Any] | None,
    answers: Sequence[tuple[str, object]],
    *,
    title: str,
) -> str:
    """Wraps `render_pilot_briefing` with the MI service console's own
    run title and the console-answers appendix -- `answers_from_
    understanding`'s own output is kept (still useful for "what did I
    answer"), moved under this renderer rather than the retired generic
    one. `service/runs.py`'s two print sites (a just-finished run, a
    reused saved reading) both call this, not `render_pilot_briefing`
    directly."""
    lines = [f"=== {title} ===", render_pilot_briefing(facts, narrative).rstrip("\n")]
    if answers:
        lines.append("Your answers:")
        for question_text, parsed in answers:
            lines.append(f"  - {question_text} -> {parsed!r}")
    lines.append("=" * 40)
    return "\n".join(lines) + "\n"


def answers_from_understanding(
    understanding: Mapping[str, Any] | None,
) -> list[tuple[str, object]]:
    """`(question_text, parsed)` pairs out of a stored, JSON-shaped
    `MissionUnderstanding` (`ReadingStore.load_understanding`); anything
    malformed is skipped rather than failing the printout."""
    if understanding is None:
        return []
    pairs: list[tuple[str, object]] = []
    for tagged in understanding.get("player_intent") or ():
        value = tagged.get("value") if isinstance(tagged, Mapping) else None
        if isinstance(value, Mapping):
            pairs.append((str(value.get("question_text")), value.get("parsed")))
    return pairs
