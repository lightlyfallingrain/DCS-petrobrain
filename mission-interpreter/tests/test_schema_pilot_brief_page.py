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

    assert page["comms"] == ["Volga, 119.700 MHz, zone control"]
    assert page["ndbs"] == ["Al Hanadi, 414 kHz"]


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
