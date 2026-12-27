"""Cockpit radio numbering shared by the console brief renderer
(`service.briefing_text`) and the LAN pilot-brief page
(`schema.pilot_brief_page`): the page's `comms` channel numbers must
come from the mission file (`BriefingFacts.radio_presets`), not be
trusted as the model's prose claims them ("file over prose").

Lives in `miz`, not `service` or `schema`, so both modules can import
it without crossing this project's layering direction (`schema` must
not import `service`, see `schema.pilot_brief_page`'s own module
docstring)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

#: Radios whose cockpit channel selector counts from 0 while the mission
#: file lists presets from 1 (user-confirmed: R-828 and R-863 behave the
#: same in all aircraft that have them, both from 0; a CSAR mission's
#: author text gives "119.700 MHz CHANNEL 9" for the file's
#: 10th R-863 preset).
ZERO_BASED_RADIOS: frozenset[str] = frozenset({"R-863", "R-828"})

#: `(aircraft type, mission-file radio id)` -> that cockpit radio's name.
#: Mi-24P: confirmed against two real Syria missions' preset frequencies
#: (VHF on 1, FM 21.5-59.9 MHz on 2). Mi-8MT: same radio set, from DCS
#: knowledge, not yet checked against a real mission file. Radios not
#: listed print as "Radio <id>" with the file's own numbering.
COCKPIT_RADIOS: dict[tuple[str, str], str] = {
    ("Mi-24P", "1"): "R-863",
    ("Mi-24P", "2"): "R-828",
    ("Mi-8MT", "1"): "R-863",
    ("Mi-8MT", "2"): "R-828",
}

PresetFrequenciesHz = dict[str, dict[int, int]]


def mi24_preset_frequencies_hz(raw: object) -> PresetFrequenciesHz:
    """Convert authored Mi-24P radio presets to cockpit channels and integer Hz."""
    if not isinstance(raw, Mapping):
        return {}
    frequencies: PresetFrequenciesHz = {}
    for radio_id, radio in raw.items():
        if type(radio_id) is not int:
            continue
        name = COCKPIT_RADIOS.get(("Mi-24P", str(radio_id)))
        if name is None:
            continue
        channels = radio.get("channels") if isinstance(radio, Mapping) else None
        if not isinstance(channels, Mapping):
            continue
        presets: dict[int, int] = {}
        for channel_id, frequency in channels.items():
            # Raw Lua presets use positive numeric indices. Keep channel
            # numbers and Hz representable as exact JSON integers.
            if type(channel_id) is not int or not 1 <= channel_id <= 2**53:
                continue
            if (
                not isinstance(frequency, (int, float))
                or isinstance(frequency, bool)
                or not 0 < frequency < 2**53 / 1_000_000
            ):
                continue
            hz = round(frequency * 1_000_000)
            if 0 < hz < 2**53:
                presets[int(shifted_channel(channel_id, name))] = hz
        if presets:
            frequencies[name] = presets
    return frequencies


def cockpit_radio_name(unit_type: str | None, radio_id: str) -> str:
    """The cockpit's own name for `radio_id`, or `"Radio <id>"` with the
    file's own numbering when `(unit_type, radio_id)` isn't known."""
    return COCKPIT_RADIOS.get((unit_type or "", str(radio_id)), f"Radio {radio_id}")


def shifted_channel(channel: Any, radio_name: str) -> str:
    """`channel` (the mission file's own 1-based preset number) shifted
    to the cockpit's own numbering for `radio_name` -- `-1` for
    `ZERO_BASED_RADIOS`, unchanged otherwise. Falls back to `str(channel)`
    unshifted when `channel` isn't an integer-shaped value."""
    offset = -1 if radio_name in ZERO_BASED_RADIOS else 0
    try:
        return str(int(str(channel)) + offset)
    except ValueError:
        return str(channel)


def _sorted_keys(mapping: Mapping[Any, Any]) -> list[Any]:
    try:
        return sorted(mapping.keys(), key=int)
    except (TypeError, ValueError):
        return sorted(mapping.keys(), key=str)


def channels_for_frequency(
    radio_presets: Mapping[str, Any] | None,
    unit_type: str | None,
    frequency_mhz: float,
) -> list[tuple[str, str]]:
    """Every `(cockpit radio name, cockpit channel number)` pair in
    `radio_presets` (`BriefingFacts.radio_presets`'s own raw shape --
    `{radio_id: {"channels": {channel: freq_mhz}}}`) whose stored
    frequency equals `frequency_mhz`.

    More than one pair can come back for the same frequency -- the real
    CSAR mission's own R-863 holds 119.7 MHz on both file channel 1
    (cockpit ch0) and file channel 10 (cockpit ch9). Nothing in the
    mission file says which of the two the author's prose meant, and
    picking one would be a guess this module has no evidence for, so
    every match is
    returned and the caller shows all of them."""
    if not isinstance(radio_presets, Mapping):
        return []
    found: list[tuple[str, str]] = []
    for radio_id in _sorted_keys(radio_presets):
        radio = radio_presets[radio_id]
        channels = radio.get("channels") if isinstance(radio, Mapping) else None
        if not isinstance(channels, Mapping):
            continue
        name = cockpit_radio_name(unit_type, str(radio_id))
        for channel_id in _sorted_keys(channels):
            freq = channels[channel_id]
            # "Sane values, always" (root `CLAUDE.md`): `freq` is raw
            # `.miz`-file content crossing the process boundary --
            # `isinstance` alone lets a NaN/Infinity through (neither
            # ever raises in `float()` and `NaN == NaN` is always
            # `False`, so a NaN would just never match here, but a
            # `math.isfinite` guard says so explicitly rather than by
            # accident, matching this module tree's sibling float-parses
            # (`briefing_facts._finite_or_none`, `miz.reader._finite_float`).
            is_number = (
                isinstance(freq, (int, float))
                and not isinstance(freq, bool)
                and math.isfinite(freq)
            )
            if is_number and freq == frequency_mhz:
                found.append((name, shifted_channel(channel_id, name)))
    return found
