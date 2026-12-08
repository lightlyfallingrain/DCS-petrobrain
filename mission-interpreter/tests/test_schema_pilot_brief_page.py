"""Tests for `schema.pilot_brief_page.build_pilot_brief_json` --
`plans/mi-brief-prose/plan.md` Stage 6. Builds the stored-JSON shape by
hand (same convention `test_service_briefing_text.py` already uses for
`render_pilot_briefing`) rather than running the whole pipeline."""

from __future__ import annotations

from schema.pilot_brief_page import build_pilot_brief_json


def _tagged(value: object) -> dict[str, object]:
    return {"value": value, "epistemic_status": "FACT", "basis": ["test"]}


def test_allied_flights_and_friendly_ground_filtered_to_relevant_only() -> None:
    """Plan Invariants/alignment Finding 2: every known own-side flight/
    ground group stays in `understanding.json`; the page is the one
    place that drops the non-relevant ones."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "friendly_flights": [
                    {
                        "callsign": "21, 252",
                        "aircraft_type": "Mi-8MTV2",
                        "count": 2,
                        "mission_label": "Transport",
                        "target_place_name": None,
                        "relevant": True,
                    },
                    {
                        "callsign": "77",
                        "aircraft_type": "Su-33",
                        "count": 2,
                        "mission_label": "CAP",
                        "target_place_name": None,
                        "relevant": False,
                    },
                ],
                "friendly_ground": [
                    {
                        "name": "PAN",
                        "unit_type": "BTR-82A",
                        "nearest_waypoint_index": 1,
                        "mgrs": "37S BV 314 505",
                        "relevant": True,
                    },
                    {
                        "name": "SAA",
                        "unit_type": "BTR-80",
                        "nearest_waypoint_index": 4,
                        "mgrs": "36S YE 608 367",
                        "relevant": False,
                    },
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["allied_flights"] == [
        {
            "callsign": "21, 252",
            "type": "Mi-8MTV2",
            "count": 2,
            "mission_label": "Transport",
            "target_place_name": None,
        }
    ]
    assert page["friendly_ground"] == [
        {
            "name": "PAN",
            "unit_type": "BTR-82A",
            "nearest_waypoint_index": 1,
            "mgrs": "37S BV 314 505",
        }
    ]


def test_threat_line_built_from_type_prior_falls_back_to_narrative() -> None:
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "CSAR.",
                "threat": "Terrorist groups.",
                "support": [],
                "friendly_operations": [],
            }
        ),
        "type_prior": [
            _tagged({"side": "red", "categories": [], "has_manpads": False}),
            _tagged(
                {"side": "blue", "categories": ["OP_ARMORED"], "has_manpads": True}
            ),
        ],
    }

    page = build_pilot_brief_json(understanding)

    assert page["threat"] == "armor; MANPADS"
    assert page["mission_summary"] == "CSAR."


def test_threat_line_falls_back_to_narrative_text_with_no_enemy_categories() -> None:
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "CSAR.",
                "threat": "Terrorist groups; enemy-held areas marked on the map.",
                "support": [],
                "friendly_operations": [],
            }
        ),
        "type_prior": [],
    }

    page = build_pilot_brief_json(understanding)

    assert page["threat"] == "Terrorist groups; enemy-held areas marked on the map."


def test_loadout_uses_short_weapon_names() -> None:
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "loadout": {
                    "fuel_kg": 1000.0,
                    "pylons": ["B_8V20A_OFP2", "{2x9M120_Ataka_V}"],
                    "stations": [3, 1],
                },
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["loadout"] == {
        "fuel_kg": 1000.0,
        "items": ["20 x S-8OFP2 (pylon 3)", "2 x 9M120 Ataka (pylon 1)"],
    }


def test_comms_and_ndbs_come_from_narrative() -> None:
    """With no `radio_presets` on `briefing_facts`, `comms` items carry
    no resolved channel -- nothing to resolve against."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Volga, 119.700 MHz, zone control"],
                "ndbs": ["Al Hanadi, 414 kHz"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {"text": "Volga, 119.700 MHz, zone control", "radio_channels": []}
    ]
    assert page["ndbs"] == ["Al Hanadi, 414 kHz"]


def test_comms_channel_resolved_from_ownship_radio_presets() -> None:
    """Required fix, `plans/mi-brief-prose/plan.md`'s review-stages4-6.md:
    the channel shown comes from `BriefingFacts.radio_presets` (file),
    never the model's own prose claim about which channel it is. The
    real CSAR mission's own R-863 holds 119.7 MHz on both file channel 1
    (cockpit ch0) and file channel 10 (cockpit ch9) -- nothing in the
    file disambiguates which the author meant, so both are shown rather
    than guessing (`miz.radio_presets.channels_for_frequency`'s own
    docstring)."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {1: 119.7, 10: 119.7, 11: 118.5}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                # The author's own text, mirroring the real mission, says
                # "CHANNEL 9" -- deliberately a *different* claim than
                # what this test checks for, so the assertion below
                # proves the channel came from the file, not this text.
                "comms": ["Volga, 119.700 MHz, zone control, CHANNEL 9"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "text": "Volga, 119.700 MHz, zone control, CHANNEL 9",
            "radio_channels": ["R-863 ch0", "R-863 ch9"],
        }
    ]


def test_comms_channel_not_resolved_when_frequency_matches_no_preset() -> None:
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {1: 30.0}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Volga, 119.700 MHz, zone control"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {"text": "Volga, 119.700 MHz, zone control", "radio_channels": []}
    ]


def test_nav_table_carries_mgrs_as_last_field() -> None:
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "nav_table": [
                    {
                        "from_index": 0,
                        "to_index": 1,
                        "from_place_name": "Khmeimim",
                        "to_place_name": None,
                        "true_bearing_deg": 15.0,
                        "distance_m": 28000.0,
                        "to_mgrs": "37S BV 305 498",
                    }
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["nav_table"] == [
        {
            "from_index": 0,
            "to_index": 1,
            "from_place_name": "Khmeimim",
            "to_place_name": None,
            "true_bearing_deg": 15.0,
            "distance_m": 28000.0,
            "to_mgrs": "37S BV 305 498",
        }
    ]


def test_missing_briefing_facts_degrades_to_empty_sections_not_an_exception() -> None:
    page = build_pilot_brief_json({})

    assert page["allied_flights"] == []
    assert page["friendly_ground"] == []
    assert page["nav_table"] == []
    assert page["loadout"] is None
    assert page["images"] == []
