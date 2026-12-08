"""Tests for `miz.radio_presets` -- required fix, `plans/mi-brief-prose/
plan.md`'s review-stages4-6.md: the pilot brief page's comms channel
numbers come from `BriefingFacts.radio_presets` (the mission file), not
the model's own prose. Shared by `service.briefing_text` (console) and
`schema.pilot_brief_page` (LAN page); this module's own behaviour is
tested once here rather than through either caller."""

from __future__ import annotations

from miz.radio_presets import (
    channels_for_frequency,
    cockpit_radio_name,
    shifted_channel,
)

#: The real CSAR mission's own worked shape (`test_service_briefing_text
#: .test_r863_and_r828_presets_use_cockpit_numbering_from_zero`): R-863
#: holds 119.7 MHz on both file channel 1 (cockpit ch0) and file channel
#: 10 (cockpit ch9).
_CSAR_PRESETS = {
    "1": {"channels": {1: 119.7, 10: 119.7, 11: 118.5}},
    "2": {"channels": {1: 21.5}},
}


def test_cockpit_radio_name_resolves_mi24p_r863() -> None:
    assert cockpit_radio_name("Mi-24P", "1") == "R-863"
    assert cockpit_radio_name("Mi-24P", "2") == "R-828"


def test_cockpit_radio_name_falls_back_to_file_numbering_when_unmapped() -> None:
    assert cockpit_radio_name("UH-1H", "1") == "Radio 1"
    assert cockpit_radio_name(None, "1") == "Radio 1"


def test_shifted_channel_zero_bases_r863_and_r828() -> None:
    assert shifted_channel(10, "R-863") == "9"
    assert shifted_channel(1, "R-828") == "0"


def test_shifted_channel_leaves_unmapped_radios_unshifted() -> None:
    assert shifted_channel(10, "Radio 1") == "10"


def test_channels_for_frequency_returns_both_matching_channels() -> None:
    """Nothing in the file says which of the two the author meant, so
    both come back rather than one being picked arbitrarily (this
    module's own docstring)."""
    assert channels_for_frequency(_CSAR_PRESETS, "Mi-24P", 119.7) == [
        ("R-863", "0"),
        ("R-863", "9"),
    ]


def test_channels_for_frequency_single_match() -> None:
    assert channels_for_frequency(_CSAR_PRESETS, "Mi-24P", 21.5) == [("R-828", "0")]


def test_channels_for_frequency_no_match_returns_empty() -> None:
    assert channels_for_frequency(_CSAR_PRESETS, "Mi-24P", 30.0) == []


def test_channels_for_frequency_handles_missing_presets() -> None:
    assert channels_for_frequency(None, "Mi-24P", 119.7) == []


def test_channels_for_frequency_rejects_non_finite_stored_frequency() -> None:
    """ "Sane values, always" (root `CLAUDE.md`): a NaN/Infinity stored
    in the mission file's own radio-preset table is excluded rather than
    silently matching or crashing (review follow-up, 2026-12-08)."""
    presets = {
        "1": {
            "channels": {
                1: float("nan"),
                2: float("inf"),
                3: float("-inf"),
                4: 119.7,
            }
        }
    }

    assert channels_for_frequency(presets, "Mi-24P", float("nan")) == []
    assert channels_for_frequency(presets, "Mi-24P", float("inf")) == []
    assert channels_for_frequency(presets, "Mi-24P", 119.7) == [("R-863", "3")]
