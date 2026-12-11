"""Tests for `schema.pilot_brief_page.build_pilot_brief_json` --
`plans/mi-brief-prose/plan.md` Stage 6. Builds the stored-JSON shape by
hand (same convention `test_service_briefing_text.py` already uses for
`render_pilot_briefing`) rather than running the whole pipeline."""

from __future__ import annotations

from schema.pilot_brief_page import build_pilot_brief_json


def _tagged(value: object) -> dict[str, object]:
    return {"value": value, "epistemic_status": "FACT", "basis": ["test"]}


def test_allied_operations_and_friendly_ground_filtered_to_relevant_only() -> None:
    """Plan Invariants/alignment Finding 2: every known own-side flight/
    ground group stays in `understanding.json`; the page is the one
    place that drops the non-relevant ones. 2026-12-08 brief-page
    feedback: renamed "Allied flights" -> "Allied operations" (now an
    object with `flights`/`notes`); the ground group's own editor name
    ("PAN") is dropped from the page (item 5)."""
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
                        "group_id": 21,
                    },
                    {
                        "callsign": "77",
                        "aircraft_type": "Su-33",
                        "count": 2,
                        "mission_label": "CAP",
                        "target_place_name": None,
                        "relevant": False,
                        "group_id": 77,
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

    assert page["allied_operations"] == {
        "flights": [
            {
                "callsign": "21, 252",
                "type": "Mi-8MTV2",
                "count": 2,
                "mission_label": "Transport",
                "target_place_name": None,
            }
        ],
        "notes": [],
    }
    assert page["friendly_ground"] == [
        {
            "unit_type": "BTR-82A",
            "nearest_waypoint_index": 1,
            "mgrs": "37S BV 314 505",
        }
    ]


def test_friendly_ground_sorted_by_waypoint_number() -> None:
    """2026-12-08 brief-page feedback, item 5: "sort by wp number (or
    other location param) so that it follows the route progression" --
    a group with no resolved waypoint sorts last."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "friendly_ground": [
                    {
                        "name": "BRONIA",
                        "unit_type": "T-72B",
                        "nearest_waypoint_index": 2,
                        "mgrs": "37T GH 24944 22121",
                        "relevant": True,
                    },
                    {
                        "name": "B2",
                        "unit_type": "ATZ-10",
                        "nearest_waypoint_index": 3,
                        "mgrs": "37T GH 26392 21414",
                        "relevant": True,
                    },
                    {
                        "name": "B1",
                        "unit_type": "Strela-10M3",
                        "nearest_waypoint_index": 2,
                        "mgrs": "37T GH 26042 21295",
                        "relevant": True,
                    },
                    {
                        "name": "OFFROUTE",
                        "unit_type": "ZSU-23-4",
                        "nearest_waypoint_index": None,
                        "mgrs": None,
                        "relevant": True,
                    },
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert [g["unit_type"] for g in page["friendly_ground"]] == [
        "Strela-10M3",
        "T-72B",
        "ATZ-10",
        "ZSU-23-4",
    ]


def test_mission_name_comes_from_briefing_facts() -> None:
    """2026-12-08 brief-page feedback, item 1: the page's title is the
    mission's own name, never the storage key hash -- `schema.
    briefing_facts._mission_name` already resolves the fallback, this
    page just passes the value through."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "mission_name": "Counteraction"}),
    }

    page = build_pilot_brief_json(understanding)

    assert page["mission_name"] == "Counteraction"


def test_theatre_passed_through_for_the_map_tab() -> None:
    """2026-12-11: the Map tab opens the chart viewer on the mission's
    own terrain (`?terrain=`), so the page carries `mission.theatre`."""
    assert build_pilot_brief_json({"theatre": _tagged("Syria")})["theatre"] == "Syria"
    assert build_pilot_brief_json({})["theatre"] is None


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


def test_loadout_totals_atgm_hardpoints_and_rocket_pods() -> None:
    """2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    stations" (the final word, no halving for any aircraft): the real
    CSAR mission's own loadout, `{B919B0F4...}` ("2 x 9M114 Shturm") on
    4 hardpoints (1, 2, 5, 6), is 8 missiles total; `{6A4B9E69...}`
    ("20 x S-8KOM") on 2 pylons (3, 4) is 40 rounds. No
    `ownship_unit_type` here, so pylon numbers print verbatim (the
    Mi-24 renumbering case is tested in `test_miz_weapon_short_names.py`)."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "loadout": {
                    "fuel_kg": 1700.0,
                    "pylons": [
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                        "{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}",
                        "{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}",
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                    ],
                    "stations": [1, 2, 3, 4, 5, 6],
                },
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["loadout"]["items"] == [
        "8 x 9M114 Shturm (pylons 1, 2, 5, 6)",
        "40 x S-8KOM (pylons 3, 4)",
    ]


def test_loadout_prints_mi24_missile_stations_when_ownship_is_mi24() -> None:
    """2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    stations": the LAN page threads `ownship_unit_type` through to
    `loadout_display_items` exactly like the console renderer does
    (`test_service_briefing_text.py`'s sibling test) -- same
    "Springfield" worked example."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "loadout": {
                    "fuel_kg": 1300.0,
                    "pylons": [
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                    ],
                    "stations": [1, 6],
                },
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["loadout"]["items"] == ["4 x 9M114 Shturm (stations 1, 2, 3, 4)"]


def test_comms_and_navaids_come_from_narrative() -> None:
    """With no `radio_presets` on `briefing_facts`, `comms` items carry
    no resolved channel -- nothing to resolve against. 2026-12-08
    brief-page feedback, item 8: "ndbs" renamed to "navaids" on the
    page's own JSON (the stored field name, `BriefingNarrative.ndbs`,
    is unchanged)."""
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
        {
            "name": "Volga",
            "radio_channel": "",
            "purpose": "zone control",
            "frequency": "119.700 MHz",
        }
    ]
    assert page["navaids"] == [
        {"name": "Al Hanadi", "frequency": "414 kHz", "mgrs": None}
    ]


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
            "name": "Volga",
            "radio_channel": "R-863\nch 0, 9",
            "purpose": "zone control",
            "frequency": "119.700 MHz",
        }
    ]


def test_comms_strips_models_own_radio_channel_wording_before_splitting() -> None:
    """Second review follow-up, 2026-12-08: the real CSAR mission's own
    Skala line showed the radio/channel fact twice -- once in the
    model's own "R-863 radio, ch 0" wording, once in the code-appended
    tag. That model wording also breaks the frequency segment's clean
    "<number> MHz" shape, so stripping it must happen *before*
    `_split_comms_line` is tried -- the line then rebuilds into the
    target format just like a mission whose model never wrote that
    wording in the first place, rather than getting stuck on the
    fallback path with the old wording merely removed."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {1: 127.5}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz, R-863 "
                        "radio, ch 0 - FARP contact."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Skala",
            "radio_channel": "R-863\nch 0",
            "purpose": "FARP ACHIGVARA",
            "frequency": "127.5 MHz",
        }
    ]


def test_comms_keeps_models_wording_when_no_channel_resolves() -> None:
    """The model's own wording is only ever removed because code's fact
    replaces it -- never because it "looks like" a radio/channel claim
    on its own. No preset table here, so nothing resolves and the line
    is untouched."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "ownship_unit_type": "Mi-24P"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz, R-863 "
                        "radio, ch 0 - FARP contact."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Skala",
            "radio_channel": "",
            "purpose": "FARP ACHIGVARA; R-863 radio, ch 0 - FARP contact",
            "frequency": "127.5 MHz",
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
        {
            "name": "Volga",
            "radio_channel": "",
            "purpose": "zone control",
            "frequency": "119.700 MHz",
        }
    ]


def test_comms_reads_whole_number_frequency_without_a_decimal_point() -> None:
    """2026-12-08 brief-comms feedback, root cause: `_FREQUENCY_RE` used
    to require a decimal point, so "124 MHz" was never read (only
    "124.550" matched) -- the real mission's own whole-number
    frequencies ("124 MHz", "133 MHz", "28 MHz") must resolve a channel
    the same way a decimal one does."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {6: 124, 19: 124}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Sarukh-Control - 124 MHz - VHF - control frequency."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Sarukh-Control",
            "radio_channel": "R-863\nch 5, 18",
            "purpose": "control frequency",
            "frequency": "124 MHz",
        }
    ]
    # Had a whole-number frequency a line only, this line would
    # otherwise have fallen through to the Allied-operations notes
    # (`_match_flight_line`/`_split_comms`) -- it must land in Comms.
    assert page["allied_operations"]["notes"] == []


def test_frequency_regex_does_not_match_a_bare_integer_with_no_mhz_following() -> None:
    """A callsign ("38th") or waypoint token ("WP2") is a bare integer
    with no "MHz" after it -- `_FREQUENCY_RE`'s lookahead, not a decimal
    point, is what keeps those from ever being read as a frequency."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "friendly_flights": []}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    "Syrian Army Observation Post (38th) - near WP2 - no radio text here."
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == []
    assert page["allied_operations"]["notes"] == [
        "Syrian Army Observation Post (38th) - near WP2 - no radio text here."
    ]


def test_comms_line_builder_rebuilds_name_radio_channel_purpose_frequency() -> None:
    """2026-12-08 brief-comms feedback, item 2's exact target shape:
    "<name> - <radio> <channel> - <what for> (<frequency>)", the band
    word ("FM") dropped once the radio is shown."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"2": {"channels": {4: 28}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Special Forces Group Commander, Tiger Forces (Almakfir) - "
                        "28 MHz - FM - for convoy support."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Special Forces Group Commander, Tiger Forces (Almakfir)",
            "radio_channel": "R-828\nch 3",
            "purpose": "convoy support",
            "frequency": "28 MHz",
        }
    ]


def test_comms_line_builder_lists_several_channels_for_one_frequency() -> None:
    """The real mission's own 124 MHz sits on two file channels (6 and
    19, cockpit ch5/ch18) -- both are shown, comma-separated, after the
    one radio name rather than picking one."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {6: 124, 19: 124}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Sarukh-Control - 124 MHz - VHF - control frequency."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"][0]["radio_channel"] == "R-863\nch 5, 18"


def test_comms_line_builder_drops_radio_segment_with_no_preset_match() -> None:
    """2026-12-08 brief-comms feedback: "no preset for the frequency:
    <name> - <what for> (<frequency>)" -- the radio segment is left out
    entirely rather than printed empty when nothing resolves."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "ownship_unit_type": "Mi-24P"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Abu ad-Duhur Ground (Sarukh) - 124.550 MHz - VHF - "
                        "for ground coordination."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Abu ad-Duhur Ground (Sarukh)",
            "radio_channel": "",
            "purpose": "ground coordination",
            "frequency": "124.550 MHz",
        }
    ]


def test_comms_line_builder_falls_back_when_not_cleanly_splittable() -> None:
    """A line whose frequency segment carries more than just "<number>
    MHz" (here, a second frequency mentioned in the same segment) still
    cannot be cleanly split into name/frequency/purpose even after
    `_comms_item`'s own pre-split strip, which only ever removes the
    model's own "<radio> radio, ch <n>" wording -- shown as before
    rather than losing text or mis-parsing it."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {1: 127.5}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Ops Desk - 127.5 MHz and 128.0 MHz as backup - standby."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": (
                "Ops Desk - 127.5 MHz and 128.0 MHz as backup - standby. [R-863 ch0]"
            ),
            "radio_channel": "",
            "purpose": "",
            "frequency": "",
        }
    ]


def test_comms_splits_a_line_with_an_extra_segment_before_the_frequency() -> None:
    """2026-12-08 late follow-up, the "Springfield" mission's own real
    line: an extra "call sign Almakfir" segment between the name and the
    frequency used to break the split entirely (positional code assumed
    the frequency was always the *second* segment), and the model's own
    "(R-863 Channel 6)" wording was never stripped at all. Segments are
    now classified by content, not position, and the extra segment is
    folded into the name in parentheses -- exact worked example from the
    task."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {7: 124.5}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Rayak-Control - call sign Almakfir - 124.500 MHz - "
                        "for Rayak control contact (R-863 Channel 6)."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Almakfir",
            "radio_channel": "R-863\nch 6",
            "purpose": "Rayak-Control",
            "frequency": "124.500 MHz",
        }
    ]


def test_comms_sole_candidate_call_sign_folds_into_name_not_purpose() -> None:
    """review-round4.md's required fix, the real CSAR reading's own
    line: with only **one** candidate segment between name and
    frequency, the old "sole candidate is the purpose, used verbatim"
    rule took a "call sign <X>" segment as the purpose -- the "What
    for" column showed a callsign. A callsign-shaped segment is never a
    purpose, however many candidates there are; folded into the name
    instead, leaving purpose empty (acceptable when the only candidate
    was a callsign)."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {10: 119.7}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Middle Zone Controller (up to 75 km from airbase) - "
                        "call sign Volga - 119.700 MHz R-863 CHANNEL 9"
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Volga",
            "radio_channel": "R-863\nch 9",
            "purpose": "Middle Zone Controller (up to 75 km from airbase)",
            "frequency": "119.700 MHz",
        }
    ]


def test_comms_fallback_strips_model_channel_wording_leaving_one_channel() -> None:
    """2026-12-08 late follow-up: "the fallback also states the radio
    channel twice (the model's wording plus the code's bracket)" -- the
    model's own "(R-863 Channel N)" wording (same as the splittable
    Rayak line above, but here inside a segment that also carries a
    second frequency, so the line still can't be cleanly split) must be
    stripped before the code's own "[R-863 ch0]" tag is appended, so the
    channel shows up exactly once."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {1: 127.5}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Ops Desk - 127.5 MHz and 128.0 MHz as backup "
                        "(R-863 Channel 0) - standby."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    name = page["comms"][0]["name"]
    assert name.count("R-863") == 1
    assert name.count("ch0") == 1
    assert name == (
        "Ops Desk - 127.5 MHz and 128.0 MHz as backup  - standby. [R-863 ch0]"
    )


def test_comms_data_shape_matches_the_table_columns() -> None:
    """2026-12-08 brief-comms feedback round 3 ("format comms list into
    table as well"): each `comms` item is exactly the four fields
    `static/index.html`'s Comms table reads -- `name`, `radio_channel`,
    `purpose`, `frequency` -- built server-side, never re-parsed from a
    single `text` string in the browser. Matches the task's own worked
    example: `| Sarukh-Control | R-863 ch5, ch18 | control frequency |
    124 MHz |`."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {6: 124, 19: 124}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Sarukh-Control - 124 MHz - VHF - control frequency."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Sarukh-Control",
            "radio_channel": "R-863\nch 5, 18",
            "purpose": "control frequency",
            "frequency": "124 MHz",
        }
    ]


def test_friendly_ground_data_shape_matches_the_table_columns() -> None:
    """2026-12-08 brief-comms feedback, item 3: the page now renders
    friendly ground as a `| what | where | MGRS |` table
    (`static/index.html`'s `renderAlliedOperations`) built from exactly
    these three fields -- `unit_type` ("what"), `nearest_waypoint_index`
    ("where"), `mgrs` ("MGRS")."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "friendly_ground": [
                    {
                        "name": "B1",
                        "unit_type": "Kub 1S91 str",
                        "nearest_waypoint_index": 0,
                        "mgrs": "37S CV 30023 56716",
                        "relevant": True,
                    }
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["friendly_ground"] == [
        {
            "unit_type": "Kub 1S91 str",
            "nearest_waypoint_index": 0,
            "mgrs": "37S CV 30023 56716",
        }
    ]


def test_nav_table_is_one_row_per_waypoint_wp0_through_the_last() -> None:
    """2026-12-08 late follow-up: "must include WP 0 ... since there's
    column WP, we don't need WP<N> in the From column. We don't need To
    column either, since that is the next waypoint on next line" -- one
    row per waypoint (WP0 through the route's own last waypoint, from
    two legs), not one row per leg. CRS/DIST on a row are the leg
    arriving *at* that waypoint (2026-12-09, user: "each line has course
    and distance to *that* waypoint ... WP0 will always have empty course
    and distance"). MGRS is each waypoint's own position."""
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
                        "from_mgrs": "37S BV 200 400",
                        "to_mgrs": "37S BV 305 498",
                    },
                    {
                        "from_index": 1,
                        "to_index": 2,
                        "from_place_name": None,
                        "to_place_name": "Tiyas",
                        "true_bearing_deg": 90.0,
                        "distance_m": 12000.0,
                        "from_mgrs": "37S BV 305 498",
                        "to_mgrs": "37S BV 420 498",
                    },
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    # `snail` is covered by its own test below.
    without_snail = [
        {k: v for k, v in row.items() if k != "snail"} for row in page["nav_table"]
    ]
    assert without_snail == [
        {
            "index": 0,
            "place_name": "Khmeimim",
            "true_bearing_deg": None,
            "distance_m": None,
            "mgrs": "37S BV 200 400",
        },
        {
            "index": 1,
            "place_name": None,
            "true_bearing_deg": 15.0,
            "distance_m": 28000.0,
            "mgrs": "37S BV 305 498",
        },
        {
            "index": 2,
            "place_name": "Tiyas",
            "true_bearing_deg": 90.0,
            "distance_m": 12000.0,
            "mgrs": "37S BV 420 498",
        },
    ]
    # No "WP<N>" text anywhere in a place name -- `static/index.html`
    # builds that label itself from `index`, never from this field
    # (`schema.briefing_facts.NavLeg`'s own docstring).
    for row in page["nav_table"]:
        if row["place_name"] is not None:
            assert "WP" not in row["place_name"]


def test_missing_briefing_facts_degrades_to_empty_sections_not_an_exception() -> None:
    page = build_pilot_brief_json({})

    assert page["allied_operations"] == {"flights": [], "notes": []}
    assert page["friendly_ground"] == []
    assert page["nav_table"] == []
    assert page["loadout"] is None
    assert page["images"] == []
    assert page["mission_name"] is None
    assert page["flight"]["note"] is None
    assert page["radio_presets"] == {}


def test_radio_presets_reshaped_to_cockpit_name_and_zero_based_channel() -> None:
    """2026-12-08 brief-page feedback, item 9: keyed by cockpit radio
    name, channel numbered from 0 (the file's own channel 1 -> cockpit
    ch0) -- the same shift the console brief and the comms channel
    resolution already use."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {
                    "1": {"channels": {1: 127.5, 2: 119.7}},
                    "2": {"channels": {1: 31.5}},
                },
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["radio_presets"] == {
        "R-863": [
            {"channel": "0", "frequency_mhz": 127.5},
            {"channel": "1", "frequency_mhz": 119.7},
        ],
        "R-828": [{"channel": "0", "frequency_mhz": 31.5}],
    }


def test_radio_presets_rejects_non_finite_stored_frequency() -> None:
    """ "Sane values, always" -- a NaN/Infinity stored in the mission
    file's own radio-preset table never reaches the page (review
    follow-up, 2026-12-08)."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {
                    "1": {"channels": {1: float("nan"), 2: float("inf"), 3: 127.5}}
                },
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["radio_presets"] == {
        "R-863": [{"channel": "2", "frequency_mhz": 127.5}]
    }


def test_comms_text_named_contact_matched_by_callsign_brings_role_into_table() -> None:
    """2026-12-08 brief-page feedback, item 7's amendment: a text-named
    contact line with no frequency, matched to a table row by its own
    "callsign <n>" mention, moves its "what they do" phrase onto that
    row rather than staying as a line under the table."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "friendly_flights": [
                    {
                        "callsign": "803",
                        "aircraft_type": "Su-25",
                        "count": 2,
                        "mission_label": "CAS",
                        "target_place_name": None,
                        "relevant": True,
                        "group_id": 52,
                    },
                ],
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Pair of Su-25 CAS (callsign 803) - coordinate/be aware "
                        "of friendly CAS."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["allied_operations"] == {
        "flights": [
            {
                "callsign": "803",
                "type": "Su-25",
                "count": 2,
                "mission_label": "coordinate/be aware of friendly CAS",
                "target_place_name": None,
            }
        ],
        "notes": [],
    }
    assert page["comms"] == []


def test_comms_text_named_contact_matched_by_type_and_count_when_callsign_disagrees() -> (
    None
):
    """The real CSAR mission's own discrepancy: the text's "callsign
    255" matches no table row (the DCS editor's own callsign for that
    pair is "111") -- falls back to the unique type+count match among
    unmatched rows, per the amendment's own words ("the text's callsign
    can differ from the editor's ... fall back to an unambiguous
    type+count match")."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "friendly_flights": [
                    {
                        "callsign": "111",
                        "aircraft_type": "Mi-24P",
                        "count": 2,
                        "mission_label": "Nothing",
                        "target_place_name": None,
                        "relevant": True,
                        "group_id": 144,
                    },
                    {
                        "callsign": "218",
                        "aircraft_type": "Mi-24P",
                        "count": 1,
                        "mission_label": "CAS",
                        "target_place_name": None,
                        "relevant": True,
                        "group_id": 55,
                    },
                ],
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["First pair of Mi-24P (callsign 255) - prior-strike pair."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    by_callsign = {f["callsign"]: f for f in page["allied_operations"]["flights"]}
    assert by_callsign["111"]["mission_label"] == "prior-strike pair"
    # The count-1 row shares the type but not the count hint ("pair" ==
    # 2) -- left unmatched, its own editor task label unchanged.
    assert by_callsign["218"]["mission_label"] == "CAS"
    assert page["allied_operations"]["notes"] == []


def test_comms_text_named_contact_with_no_match_stays_as_a_note() -> None:
    """A contact the text names that matches no table row at all (no
    callsign token, no type/count the table carries) stays as a line
    under the Allied operations table -- amendment, 2026-12-08: "lines
    without one move to Allied operations as lines under the table"."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "friendly_flights": []}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Airborne command - 'Zarya-1' - airborne command contact."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["allied_operations"] == {
        "flights": [],
        "notes": ["Airborne command - 'Zarya-1' - airborne command contact."],
    }


def test_own_flight_comms_line_dropped_when_it_says_nothing_more() -> None:
    """Amendment, 2026-12-08: the own-flight self-description belongs
    with the Flight line, not the table -- dropped entirely here since
    it says nothing beyond "own flight"."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "own_callsign": "220"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Second pair of Mi-24P (lead 218, player 220) - own flight."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["flight"]["note"] is None
    assert page["allied_operations"] == {"flights": [], "notes": []}
    assert page["comms"] == []


def test_own_flight_comms_line_attaches_extra_role_to_flight_line() -> None:
    """When the own-flight line says more than "own flight", that extra
    text becomes the Flight line's own `note` rather than being lost."""
    understanding = {
        "briefing_facts": _tagged({"side": "red", "own_callsign": "220"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "Second pair of Mi-24P (lead 218, player 220) - own "
                        "flight, second in strike sequence."
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["flight"]["note"] == "own flight, second in strike sequence"


def test_comms_purpose_after_colon_splits_and_drops_model_radio_remark() -> None:
    """2026-12-09, user: "comms extraction bugged" on the Mi-24P Outpost
    campaign's Khmeimim reading -- every line put the purpose after a
    colon in the frequency segment, so none split. The model's own
    "(R-863 channel not named here)" and the leading band word go once
    code shows the channel. Lines are the real reading's own text."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {11: 118.5, 10: 119.7}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "VHF ATC Khmeimim Air Base - call sign Baikal - 118.500 MHz "
                        "(R-863 channel not named here): air traffic control for "
                        "the airbase."
                    ),
                    (
                        "VHF Middle Zone Controller (up to 75 km from airbase) - "
                        "call sign Volga - 119.700 MHz: middle-zone air traffic "
                        "control."
                    ),
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Baikal",
            "radio_channel": "R-863\nch 10",
            "purpose": "ATC Khmeimim Air Base; air traffic control for the airbase",
            "frequency": "118.500 MHz",
        },
        {
            "name": "Volga",
            "radio_channel": "R-863\nch 9",
            "purpose": "Middle Zone Controller (up to 75 km from airbase); middle-zone air traffic control",
            "frequency": "119.700 MHz",
        },
    ]


def test_comms_band_word_kept_when_no_radio_resolves() -> None:
    """No channel resolved -> the model's band word is the only radio
    hint there is, so it stays in the name."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["VHF Wingman - 115.700 MHz: wingman coordination."],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "VHF Wingman",
            "radio_channel": "",
            "purpose": "wingman coordination",
            "frequency": "115.700 MHz",
        }
    ]


def test_navaids_split_into_name_frequency_rows() -> None:
    """2026-12-09, user: "format navaids into table | name (wrapped) |
    frequency | MGRS |". Real lines from the Outpost reading; MGRS stays
    empty until MI-B8. A line with no single frequency keeps its text."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [],
                "ndbs": [
                    "NDB Al Hanadi - 414 kHz",
                    "Middle marker of Khmeimim Air Base - 805 kHz",
                    "NDB FAC Zveroboy in the Tishrin Lake area - 737 kHz",
                    "NDB pair 414 kHz and 703 kHz",
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["navaids"] == [
        {"name": "NDB Al Hanadi", "frequency": "414 kHz", "mgrs": None},
        {
            "name": "Middle marker of Khmeimim Air Base",
            "frequency": "805 kHz",
            "mgrs": None,
        },
        {
            "name": "NDB FAC Zveroboy in the Tishrin Lake area",
            "frequency": "737 kHz",
            "mgrs": None,
        },
        {"name": "NDB pair 414 kHz and 703 kHz", "frequency": "", "mgrs": None},
    ]


def test_em_dash_separators_split_too() -> None:
    """Review round 5: a later model generation writes " — " -- the
    navaid name must not keep a dangling dash, and comms split the same."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": ["Wingman — 115.700 MHz"],
                "ndbs": ["NDB Al Hanadi — 414 kHz"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["navaids"] == [
        {"name": "NDB Al Hanadi", "frequency": "414 kHz", "mgrs": None}
    ]
    assert page["comms"] == [
        {
            "name": "Wingman",
            "radio_channel": "",
            "purpose": "",
            "frequency": "115.700 MHz",
        }
    ]


def test_comms_comma_and_em_dash_style_splits_on_the_frequency() -> None:
    """2026-12-09, user: "radio channel change did not work" -- a fresh
    model run of the Outpost mission wrote commas and an em dash. The
    split is anchored on the line's one "<n> MHz", so punctuation does
    not matter. Lines from the user's screenshot."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {11: 118.5, 10: 119.7}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "ATC Khmeimim Air Base, call sign Baikal, 118.500 MHz — "
                        "for airbase ATC contact/control."
                    ),
                    (
                        "VHF Middle Zone Controller (up to 75 km from airbase), "
                        "call sign Volga, 119.700 MHz — middle-zone control."
                    ),
                    (
                        "Shahab (Combat Control Officer, Army Headquarters), "
                        "VHF 132.430 MHz, to follow commands."
                    ),
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["comms"] == [
        {
            "name": "Baikal",
            "radio_channel": "R-863\nch 10",
            "purpose": "ATC Khmeimim Air Base; airbase ATC contact/control",
            "frequency": "118.500 MHz",
        },
        {
            "name": "Volga",
            "radio_channel": "R-863\nch 9",
            "purpose": "Middle Zone Controller (up to 75 km from airbase)",
            "frequency": "119.700 MHz",
        },
        {
            "name": "Shahab (Combat Control Officer, Army Headquarters)",
            "radio_channel": "",
            "purpose": "to follow commands",
            "frequency": "132.430 MHz",
        },
    ]


def test_epistemic_tag_stripped_and_khz_comms_lines_become_navaids() -> None:
    """2026-12-09, user, mission key 8180dad1d565: "These are in allied
    operation section, though they belong to navaids" and "both navaids
    and comms names start with INFERENCE". Lines from that reading."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "INFERENCE: Cover the SOF landing.",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    "INFERENCE: Outer marker Aleppo - 365 kHz",
                    "INFERENCE: NDB Al Safirah Military Base SAA - 723 kHz",
                    "INFERENCE: VHF RP Kuweires Air Base (call sign Altair) - 118.500 MHz",
                ],
                "ndbs": ["INFERENCE: NDB Al Safirah Military Base SAA - 723 kHz"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert page["mission_summary"] == "Cover the SOF landing."
    assert page["allied_operations"]["notes"] == []
    assert [(row["name"], row["purpose"]) for row in page["comms"]] == [
        ("Altair", "RP Kuweires Air Base")
    ]
    assert page["navaids"] == [
        {
            "name": "NDB Al Safirah Military Base SAA",
            "frequency": "723 kHz",
            "mgrs": None,
        },
        {"name": "Outer marker Aleppo", "frequency": "365 kHz", "mgrs": None},
    ]


def test_call_sign_is_the_name_and_meta_notes_dropped() -> None:
    """2026-12-09, user: name "Volga", what for "middle-zone controller up
    to 75 km from the airbase"; name "Rubin", what for "ATC Kuznetsov
    aircraft carrier". Lines from that reading, including the model's own
    "(name only; channel omitted)" notes and "purpose:" label."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "side": "red",
                "ownship_unit_type": "Mi-24P",
                "radio_presets": {"1": {"channels": {10: 119.7, 9: 115.7}}},
            }
        ),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "VHF MIDDLE ZONE CONTROLLER (up to 75 km from the airbase) - "
                        "call sign Volga - 119.700 MHz (name only; channel omitted) "
                        "- purpose: middle-zone controller up to 75 km from the airbase"
                    ),
                    (
                        "VHF ATC Kuznetsov aircraft carrier - call sign Rubin - "
                        "115.700 MHz (name only; channel omitted) - purpose: ATC for "
                        "the Kuznetsov aircraft carrier"
                    ),
                ],
                "ndbs": [
                    (
                        "NDB Al Hanadi - 414 kHz (name only; frequency value given, "
                        "radio name/channel omitted)"
                    )
                ],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert [(row["name"], row["purpose"]) for row in page["comms"]] == [
        ("Volga", "middle-zone controller up to 75 km from the airbase"),
        ("Rubin", "ATC Kuznetsov aircraft carrier"),
    ]
    assert page["navaids"] == [
        {"name": "NDB Al Hanadi", "frequency": "414 kHz", "mgrs": None}
    ]


def test_template_brackets_and_placeholders_removed() -> None:
    """2026-12-09, user: "`<middle zone controller>; follow commands` ->
    the '<' and '>' should not be there" and navaid name "`<name>` -> no
    '<' and '>'". Lines from that reading; a placeholder-only name stays
    empty rather than showing "name". A call sign written twice shows
    once."""
    understanding = {
        "briefing_facts": _tagged({"side": "red"}),
        "narrative": _tagged(
            {
                "mission_summary": "",
                "threat": "",
                "support": [],
                "friendly_operations": [],
                "comms": [
                    (
                        "<middle zone controller> - call sign Sambo-1 - "
                        "119.700 MHz - follow commands"
                    ),
                    (
                        "Middle zone controller (call sign Sambo-1) - call sign "
                        "Sambo-1 - 119.700 MHz - follow commands"
                    ),
                ],
                "ndbs": ["<name> - 723 kHz", "Palmyra (captured by ISIS) - 363 kHz"],
            }
        ),
    }

    page = build_pilot_brief_json(understanding)

    assert [(row["name"], row["purpose"]) for row in page["comms"]] == [
        ("Sambo-1", "middle zone controller; follow commands"),
        ("Sambo-1", "Middle zone controller; follow commands"),
    ]
    assert page["navaids"] == [
        {"name": "", "frequency": "723 kHz", "mgrs": None},
        {"name": "Palmyra (captured by ISIS)", "frequency": "363 kHz", "mgrs": None},
    ]


def test_nav_rows_carry_a_snail_reference_from_their_mgrs() -> None:
    """User, 2026-12-11: the page toggles each waypoint between MGRS and
    snail; the snail comes from the stored MGRS (`coords.SNAIL_DEPTH`)."""
    understanding = {
        "briefing_facts": _tagged(
            {
                "nav_table": [
                    {
                        "from_index": 0,
                        "to_index": 1,
                        "from_mgrs": "37S CU 72728 21106",
                        "to_mgrs": None,
                    }
                ]
            }
        ),
    }
    rows = build_pilot_brief_json(understanding)["nav_table"]
    assert rows[0]["snail"] is not None and rows[0]["snail"].startswith("37S CU 5-8-2-")
    assert rows[1]["snail"] is None
