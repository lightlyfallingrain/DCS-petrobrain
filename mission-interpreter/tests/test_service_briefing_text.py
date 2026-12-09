"""Tests for `service.briefing_text` -- Stage 7's fixed-template pilot's
brief (`plans/mi-briefing-reading/plan.md`), replacing the original
generic `render_briefing` key-value dump.

The Rescue Angels worked numbers below are the same ones
`test_schema_briefing_facts.py` reproduces from the real file -- this
file hand-builds the already-asdict()'d `facts`/`narrative` dicts
directly (the shape `render_pilot_briefing` actually consumes, see its
module docstring for why) rather than re-running the whole pipeline."""

from __future__ import annotations

from service.briefing_text import (
    answers_from_understanding,
    render_briefing_report,
    render_pilot_briefing,
)

_RESCUE_ANGELS_FACTS: dict[str, object] = {
    "start_date_iso": "2015-04-24",
    "start_time": "13:10:00",
    "side": "red",
    "flight": "Mi-8MT x1",
    "task": "Transport",
    "own_callsign": "800",
    "departure_field_name": "Taftanaz",
    "bullseye_name": "Reyhanli",
    "weather": {
        "temperature_c": 14.0,
        "qnh_hpa": 1013.25,
        "qnh_mmhg": 760.0,
        "qnh_inhg": 29.92,
        "cloud_base_m": 3200.0,
        "turbulence_mps": 1.3,
        "wind": [
            {
                "level": "atGround",
                "altitude_m": 0.0,
                "speed_mps": 5.0,
                "from_bearing_deg": 227.0,
            },
            {
                "level": "at2000",
                "altitude_m": 2000.0,
                "speed_mps": 24.0,
                "from_bearing_deg": 94.0,
            },
        ],
    },
    "nav_table": [
        {
            "from_index": 0,
            "to_index": 1,
            "true_bearing_deg": 326.0,
            "distance_m": 37900.0,
            "from_place_name": "Taftanaz",
            "to_place_name": "Reyhanli area",
        },
        {
            "from_index": 1,
            "to_index": 2,
            "true_bearing_deg": 146.0,
            "distance_m": 37900.0,
            "from_place_name": "Reyhanli area",
            "to_place_name": "Taftanaz",
        },
    ],
    "loadout": {"fuel_kg": 1200.0, "pylons": ()},
    "radio_presets": {
        "1": {"channels": {"1": 40.150, "2": 122.800}},
        "2": {"channels": {"1": 251.700, "2": 4.625}},
    },
    "friendly_flights": [{"callsign": "241"}],  # present, never rendered (U3)
}

_RESCUE_ANGELS_NARRATIVE: dict[str, object] = {
    "mission_summary": "CSAR, rescue ejected Su-24 pilots near Reyhanli.",
    "threat": "Terrorist groups around target area.",
    "support": ["2 x Mi-24 CAP, callsign 241 and 242"],
    "friendly_operations": [
        "2 x Mi-24 CAP, callsigns 241, 242",
        "1 x EAW (callsign 124) CnC",
        "ground attack aircraft near Aleppo region, callsigns 225, 226",
    ],
}


def test_rescue_angels_worked_example_sections_in_order() -> None:
    text = render_pilot_briefing(_RESCUE_ANGELS_FACTS, _RESCUE_ANGELS_NARRATIVE)
    lines = text.splitlines()

    assert lines[0] == "Mission: CSAR, rescue ejected Su-24 pilots near Reyhanli."
    # "Flight:" is printed once, in the side/flight/task block (2026-12-07).
    assert lines[1] == "Route:"
    # 2026-12-08 brief-route-loadout feedback: "always WP<N>", with the
    # qualifying place name appended -- never a place name standing in
    # for the waypoint index.
    assert "WP0 Taftanaz -> 326°, 37.9 km -> WP1 Reyhanli area" in lines[2]
    assert lines.count("Flight: Mi-8MT x1 callsign 800") == 1
    assert "Support:" in lines
    assert "  - 2 x Mi-24 CAP, callsign 241 and 242" in lines
    assert "Threat: Terrorist groups around target area." in lines
    assert "Friendly operations:" in lines
    assert "  - 1 x EAW (callsign 124) CnC" in lines
    assert "Bullseye: Reyhanli" in lines

    start_index = lines.index("Start date-time: 2015-04-24 13:10:00")
    assert lines[start_index + 1] == "Side: red"
    assert lines[start_index + 2] == "Flight: Mi-8MT x1 callsign 800"
    assert lines[start_index + 3] == "Task: Transport"

    assert "Weather:" in lines
    assert "  Temp: +14C" in lines
    assert "  QNH: 1013.25 hPa / 760 mmHg / 29.92 inHg" in lines
    assert "  Cloud cover: base 3200 m" in lines
    assert "  Nav wind:" in lines
    assert "    - at GRND 5 m/s, 227°" in lines
    assert "    - at 2000 m 24 m/s, 94°" in lines
    assert "  Turbulence: 1.3 m/s" in lines

    # Take off and departure is the final section; its radio-presets
    # lines are the very last content in the whole brief (decision #6).
    departure_index = lines.index("Take off and departure:")
    assert "  Group name: 800" in lines
    assert "  AB/FARP: Taftanaz" in lines
    assert "  Fuel: 1200 kg" in lines
    assert lines[departure_index + 1 :].count("  Radio presets:") == 1
    assert "    Radio 1: ch1: 40.150 MHz, ch2: 122.800 MHz" in lines
    assert lines[-1].startswith("    Radio 2:")


def test_no_narrative_omits_every_narrative_section() -> None:
    text = render_pilot_briefing(_RESCUE_ANGELS_FACTS, None)

    assert "Mission:" not in text
    assert "Support:" not in text
    assert "Threat:" not in text
    assert "Friendly operations:" not in text
    # Facts-only sections still render.
    assert "Flight: Mi-8MT x1 callsign 800" in text
    assert "Bullseye: Reyhanli" in text


def test_empty_section_header_is_never_printed() -> None:
    facts: dict[str, object] = {}

    text = render_pilot_briefing(facts, None)

    assert "Route:" not in text
    assert "Weather:" not in text
    assert "Take off and departure:" not in text
    assert "Radio presets:" not in text
    assert text == "\n"


def test_no_bullseye_name_omits_the_bullseye_line() -> None:
    facts = dict(_RESCUE_ANGELS_FACTS, bullseye_name=None)

    text = render_pilot_briefing(facts, _RESCUE_ANGELS_NARRATIVE)

    assert "Bullseye" not in text


def test_friendly_flights_present_on_facts_but_never_rendered() -> None:
    """U3: `friendly_flights` is carried on `BriefingFacts` for later
    use, never rendered into the printed brief this pass."""
    text = render_pilot_briefing(_RESCUE_ANGELS_FACTS, _RESCUE_ANGELS_NARRATIVE)

    assert "friendly_flights" not in text
    assert "241" in text  # callsign 241 does appear, but from the narrative text


def test_render_briefing_report_wraps_title_and_answers() -> None:
    answers = [("Is that a real threat?", True)]

    text = render_briefing_report(
        _RESCUE_ANGELS_FACTS,
        _RESCUE_ANGELS_NARRATIVE,
        answers,
        title="done: reading saved",
    )

    assert text.startswith("=== done: reading saved ===")
    assert "Mission: CSAR, rescue ejected Su-24 pilots near Reyhanli." in text
    assert "Your answers:" in text
    assert "  - Is that a real threat? -> True" in text
    assert text.rstrip("\n").endswith("=" * 40)


def test_render_briefing_report_omits_answers_section_when_none() -> None:
    text = render_briefing_report(_RESCUE_ANGELS_FACTS, None, [], title="done")

    assert "Your answers:" not in text


def test_answers_from_understanding_reads_stored_json_and_skips_junk() -> None:
    stored = {
        "player_intent": [
            {"value": {"question_text": "Real threat?", "parsed": True}},
            "junk",
            {"value": None},
        ]
    }

    assert answers_from_understanding(stored) == [("Real threat?", True)]
    assert answers_from_understanding(None) == []


def test_loadout_prints_weapon_names_with_pylons_and_no_8000m_wind() -> None:
    """User, 2026-12-07: "need proper weapon names"; the 8000 m wind and
    the "meteo" word are gone. Pylons from the Syria mission flown that
    day (stations 1..6).

    **Plan `mi-brief-prose` Stage 5 (2026-12-08)** switched this
    renderer from `miz.weapon_names.weapon_name` (the long name) to
    `miz.weapon_short_names.short_weapon_name` (count + designation
    only) -- this test's own expected strings are updated to match that
    planned behaviour change, per the Implementer's report."""
    facts = {
        "weather": {
            "wind": [
                {"level": "atGround", "speed_mps": 3.0, "from_bearing_deg": 300.0},
                {"level": "at8000", "speed_mps": 0.0, "from_bearing_deg": 180.0},
            ]
        },
        "loadout": {
            "fuel_kg": 1300.0,
            "pylons": [
                "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
                "{2x9M114_with_adapter}",
                "B_8V20A_OFP2",
                "B_8V20A_OFP2",
                "{2x9M114_with_adapter}",
                "{some-mod-store}",
            ],
            "stations": [1, 2, 3, 4, 5, 6],
        },
    }

    text = render_pilot_briefing(facts, None)

    assert "8000 m" not in text
    assert "meteo" not in text
    assert "    - at GRND 3 m/s, 300°" in text.splitlines()
    # 2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    # stations": no halving, for any aircraft -- 3 Shturm hardpoints is
    # 2 * 3 == 6 missiles; rockets are one launcher per pylon
    # (20 * 2 pylons == 40 rounds, not 20). No `ownship_unit_type` here,
    # so pylon numbers print verbatim.
    assert "    - 6 x 9M114 Shturm (pylons 1, 2, 5)" in text.splitlines()
    assert "    - 40 x S-8OFP2 (pylons 3, 4)" in text.splitlines()
    assert "    - {some-mod-store} (pylon 6)" in text.splitlines()


def test_loadout_prints_mi24_missile_stations_when_ownship_is_mi24() -> None:
    """2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    stations": `ownship_unit_type` on `facts` gates the Mi-24-specific
    renumbering -- the "Springfield" mission's own worked example."""
    facts = {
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

    text = render_pilot_briefing(facts, None)

    assert "    - 4 x 9M114 Shturm (stations 1, 2, 3, 4)" in text.splitlines()


def test_r863_and_r828_presets_use_cockpit_numbering_from_zero() -> None:
    """User, 2026-12-07: both R-863 and R-828 count from 0, in every
    aircraft that has them. The CSAR mission's own text gives Volga
    119.700 MHz as CHANNEL 9 -- the file's 10th preset. An aircraft whose
    radios are not mapped keeps the file's numbering."""
    presets = {
        "1": {"channels": {1: 119.7, 10: 119.7, 11: 118.5}},
        "2": {"channels": {1: 21.5}},
    }

    mi24 = render_pilot_briefing(
        {"radio_presets": presets, "ownship_unit_type": "Mi-24P"}, None
    ).splitlines()
    other = render_pilot_briefing(
        {"radio_presets": presets, "ownship_unit_type": "UH-1H"}, None
    ).splitlines()

    assert "    R-863: ch0: 119.700 MHz, ch9: 119.700 MHz, ch10: 118.500 MHz" in mi24
    assert "    R-828: ch0: 21.500 MHz" in mi24
    assert (
        "    Radio 1: ch1: 119.700 MHz, ch10: 119.700 MHz, ch11: 118.500 MHz" in other
    )


def test_console_brief_strips_leading_epistemic_tag() -> None:
    """Review round 8: the EVACUATION reading's console brief printed
    "Mission: INFERENCE: ..." -- the same tag the LAN page strips."""
    text = render_pilot_briefing(
        {},
        {
            "mission_summary": "INFERENCE: Cover the SOF landing.",
            "support": ["INFERENCE: Su-35S flight covers the landing group."],
            "threat": "ASSUMPTION: MANPADS near the LZ.",
            "friendly_operations": ["INFERENCE: Humanitarian operation begun."],
        },
    )

    assert "INFERENCE" not in text
    assert "ASSUMPTION" not in text
    assert "Mission: Cover the SOF landing." in text
    assert "Threat: MANPADS near the LZ." in text
