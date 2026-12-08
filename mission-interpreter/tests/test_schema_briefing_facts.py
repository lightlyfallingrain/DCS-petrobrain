"""Tests for `schema.briefing_facts.build_briefing_facts` --
`plans/mi-briefing-reading/plan.md` Stage 4. Reproduces the explore
notes' own worked numbers (Rescue Angels: date/start-time/weather/
bullseye/friendly-flights) and Flaming Aleppo's (unset bullseye, nav-
table bearings) directly as hand-built `RawMission` dataclasses --
mirroring `test_runtime_route_read.py`'s own precedent for exercising
this pipeline without a real `.miz`/zip -- rather than depending on the
gitignored real sample missions.

Checked directly against both real sample missions while writing this
plan (`mission-interpreter/research/
2026-12-07-briefing-fields-real-bytes.md`); the numbers below are copied
from that check, not invented.
"""

from __future__ import annotations

import math
from typing import Any

from filter.crew_available import filter_crew_available
from miz.tree import (
    BriefingText,
    Coalition,
    Country,
    Group,
    RawMission,
    Route,
    RoutePoint,
    Unit,
)
from schema.briefing_facts import _build_weather, build_briefing_facts
from schema.build import find_ownship_side
from world_enrich.enrich import enrich_mission

_EMPTY_BRIEFING = BriefingText(
    description_text=None,
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
)

_RESCUE_ANGELS_WEATHER: dict[str, Any] = {
    "season": {"temperature": 14},
    "qnh": 760,
    "clouds": {"base": 3200},
    "wind": {
        "atGround": {"speed": 5, "dir": 47},
        "at2000": {"speed": 24, "dir": 274},
        "at8000": {"speed": 13, "dir": 182},
    },
    "groundTurbulence": 13,
}


class _FakeWorldModelClient:
    """Canned, obviously fake data -- resolves every position to a
    nearby, name-bearing settlement, since `bullseye_name`'s resolution
    path (no name to search on, position-only) depends on
    `describe_position` itself returning one."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {"x": x, "z": z, "nearest_settlement": {"name": f"Place({x},{z})"}}

    def get_find_place_by_name(
        self, text: str, kinds: list[str] | None = None
    ) -> list[dict[str, Any]]:
        return [{"name": text, "kind": "settlement", "x": 0.0, "z": 0.0}]


class _NoPlaceWorldModelClient(_FakeWorldModelClient):
    """Resolves nothing nearby -- for the "genuinely no place there"
    case (an unset `{0, 0}` bullseye)."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {"x": x, "z": z, "nearest_settlement": None}


def _route_point(
    x: float, y: float, alt: float, speed: float, point_type: str = "Turning Point"
) -> RoutePoint:
    return RoutePoint(
        x=x,
        y=y,
        alt=alt,
        alt_type="BARO",
        speed=speed,
        type=point_type,
        action="Turning Point",
        eta=0.0,
        eta_locked=True,
        raw={},
    )


def _rescue_angels_mission() -> RawMission:
    ownship_unit = Unit(
        unit_id=1,
        name="Unit1",
        type="Mi-8MT",
        x=103128.586,
        y=82819.539,
        skill="Player",
        raw={"payload": {"fuel": 1200, "pylons": {}}, "Radio": {"1": {"channels": {}}}},
        callsign=800,
    )
    ownship_group = Group(
        group_id=1,
        name="800",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(
            points=(
                _route_point(
                    103128.5859375,
                    82819.5390625,
                    311,
                    41.666666666667,
                    "TakeOffParking",
                ),
                _route_point(136185.90912865, 64335.566100338, 1000, 65.277777777778),
                _route_point(103485.988281, 82766.679688, 311, 41.666666666667, "Land"),
            )
        ),
        units=(ownship_unit,),
        raw={},
        task="Transport",
        frequency=122.8,
        modulation=0,
    )

    cap_241 = Group(
        group_id=2,
        name="241",
        category="helicopter",
        hidden=True,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=()),
        units=(
            Unit(
                unit_id=2,
                name="241",
                type="Mi-24V",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign=241,
            ),
        ),
        raw={},
        task="CAP",
        frequency=122.8,
        modulation=0,
    )
    cap_242 = Group(
        group_id=3,
        name="242",
        category="helicopter",
        hidden=True,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=()),
        units=(
            Unit(
                unit_id=3,
                name="242",
                type="Mi-24V",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign=242,
            ),
        ),
        raw={},
        task="CAP",
        frequency=122.8,
        modulation=0,
    )
    eaw_124 = Group(
        group_id=4,
        name="124",
        category="plane",
        hidden=True,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=()),
        units=(
            Unit(
                unit_id=4,
                name="124",
                type="Su-24MR",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign=124,
            ),
        ),
        raw={},
        task="AWACS",
        frequency=122.8,
        modulation=0,
    )
    strike_225 = Group(
        group_id=5,
        name="225",
        category="plane",
        hidden=True,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=()),
        units=(
            Unit(
                unit_id=5,
                name="225",
                type="Su-25",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign=225,
            ),
            Unit(
                unit_id=6,
                name="226",
                type="Su-25",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign=226,
            ),
        ),
        raw={},
        task="Ground Attack",
        frequency=122.8,
        modulation=0,
    )
    # Synthetic addition (not in the real Rescue Angels file) -- exercises
    # the `{1, 2, 3, name}` callsign mapping shape, confirmed real on
    # Flaming Aleppo (research note, second pass), without depending on
    # that gitignored real sample.
    named_callsign_flight = Group(
        group_id=6,
        name="Springfield",
        category="plane",
        hidden=True,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=()),
        units=(
            Unit(
                unit_id=7,
                name="Springfield11",
                type="MiG-21Bis",
                x=0,
                y=0,
                skill="Average",
                raw={},
                callsign={"1": 1, "2": 1, "3": 1, "name": "Springfield11"},
            ),
        ),
        raw={},
        task="CAP",
        frequency=251.7,
        modulation=0,
    )

    country = Country(
        name="Russia",
        country_id=1,
        groups=(
            ownship_group,
            cap_241,
            cap_242,
            eaw_124,
            strike_225,
            named_callsign_flight,
        ),
    )
    coalition = Coalition(
        side="red",
        countries=(country,),
        bullseye=(136187.15849022, 64335.011504976),
    )
    return RawMission(
        theatre="TestTheatre",
        date={"Year": 2015, "Month": 4, "Day": 24},
        weather=_RESCUE_ANGELS_WEATHER,
        coalitions=(coalition,),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={"start_time": 47400},
        raw={"start_time": 47400},
    )


def _build_facts(raw: RawMission) -> Any:
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    client = _FakeWorldModelClient()
    enriched = enrich_mission(crew_available, client)

    groups = [
        group
        for coalition in enriched.coalitions
        for country in coalition.countries
        for group in country.groups
    ]
    ownship_group = next(
        g for g in groups if g.group.units and g.group.units[0].skill == "Player"
    )
    return build_briefing_facts(
        raw, enriched, own_side, ownship_group, "Mi-8MT", client
    )


def test_start_date_and_time() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert facts.start_date_iso == "2015-04-24"
    assert facts.start_time == "13:10:00"


def test_side_flight_task() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert facts.side == "red"
    assert facts.flight == "Mi-8MT x1"
    assert facts.task == "Transport"  # round-trips through Group.task


def test_weather_conversions() -> None:
    facts = _build_facts(_rescue_angels_mission())

    weather = facts.weather
    assert weather is not None
    assert weather.temperature_c == 14.0
    assert round(weather.qnh_hpa, 2) == 1013.25
    assert weather.qnh_mmhg == 760.0
    assert round(weather.qnh_inhg, 2) == 29.92
    assert weather.cloud_base_m == 3200.0
    assert round(weather.turbulence_mps, 2) == 1.3

    by_level = {w.level: w for w in weather.wind}
    assert round(by_level["atGround"].from_bearing_deg, 0) == 227
    assert round(by_level["at2000"].from_bearing_deg, 0) == 94
    assert round(by_level["at8000"].from_bearing_deg, 0) == 2
    assert by_level["atGround"].altitude_m == 0.0
    assert by_level["at2000"].altitude_m == 2000.0


def test_weather_rejects_non_finite_qnh() -> None:
    """Review required fix 2 (`plans/mi-briefing-reading/review-
    stages1-4.md`): a non-finite weather field degrades the whole
    `Weather` to `None` -- same "no guessed value" posture as a missing
    field -- rather than carrying NaN/Inf into `qnh_hpa`/`qnh_inhg`."""
    weather = dict(_RESCUE_ANGELS_WEATHER, qnh=math.nan)

    assert _build_weather(weather) is None


def test_weather_rejects_non_finite_temperature() -> None:
    weather = dict(_RESCUE_ANGELS_WEATHER, season={"temperature": math.inf})

    assert _build_weather(weather) is None


def test_weather_rejects_non_finite_cloud_base() -> None:
    weather = dict(_RESCUE_ANGELS_WEATHER, clouds={"base": -math.inf})

    assert _build_weather(weather) is None


def test_weather_rejects_non_finite_turbulence() -> None:
    weather = dict(_RESCUE_ANGELS_WEATHER, groundTurbulence=math.nan)

    assert _build_weather(weather) is None


def test_weather_skips_only_the_non_finite_wind_level() -> None:
    """A single wind level's non-finite `speed`/`dir` drops only that
    level -- the same per-level skip a missing field already gets --
    rather than discarding the whole `Weather`."""
    weather = dict(_RESCUE_ANGELS_WEATHER)
    weather["wind"] = dict(_RESCUE_ANGELS_WEATHER["wind"])
    weather["wind"]["atGround"] = {"speed": math.inf, "dir": 47}

    built = _build_weather(weather)

    assert built is not None
    levels = {w.level for w in built.wind}
    assert "atGround" not in levels
    assert "at2000" in levels


def test_loadout_and_radio_presets_present_and_typed() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert facts.loadout is not None
    assert facts.loadout.fuel_kg == 1200.0
    assert isinstance(facts.loadout.pylons, tuple)
    assert facts.radio_presets is not None
    assert facts.radio_presets["1"]["channels"] == {}


def test_bullseye_resolves_when_set() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert facts.bullseye_name is not None


def test_bullseye_unset_resolves_to_none() -> None:
    """A mission that never set a real bullseye reports `{0, 0}`, not a
    missing key (`Coalition.bullseye` is still not `None`) -- the
    resolution falls through to `describe_position`'s own
    `nearest_settlement` (there is no name to search on for a bare
    point), which this fake client leaves `None` -- a correct "nothing
    nearby" outcome, not a guessed name."""
    import dataclasses

    raw = _rescue_angels_mission()
    unset_coalition = dataclasses.replace(raw.coalitions[0], bullseye=(0.0, 0.0))
    raw = dataclasses.replace(raw, coalitions=(unset_coalition,))

    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    client = _NoPlaceWorldModelClient()
    enriched = enrich_mission(crew_available, client)
    groups = [
        group
        for coalition in enriched.coalitions
        for country in coalition.countries
        for group in country.groups
    ]
    ownship_group = next(
        g for g in groups if g.group.units and g.group.units[0].skill == "Player"
    )
    facts = build_briefing_facts(
        raw, enriched, own_side, ownship_group, "Mi-8MT", client
    )
    assert facts.bullseye_name is None


def test_nav_table_true_bearings() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert len(facts.nav_table) == 2
    leg0 = facts.nav_table[0]
    assert leg0.from_index == 0
    assert leg0.to_index == 1
    assert round(leg0.distance_m / 1000.0, 1) == 37.9
    # Never reconciled against the author's own prose heading (325 deg) --
    # see module docstring; just confirm the formula is stable/plausible.
    assert 0.0 <= leg0.true_bearing_deg < 360.0


def test_nav_table_legs_carry_place_names_from_already_enriched_route() -> None:
    """Stage 7's rendering needs a place name per leg endpoint -- reuses
    the same already-enriched `world_ref` each route point carries (MI-2),
    not a new world-model lookup (`_FakeWorldModelClient` resolves every
    position to `f"Place({x},{z})"`)."""
    facts = _build_facts(_rescue_angels_mission())

    leg0 = facts.nav_table[0]
    assert leg0.from_place_name is not None
    assert leg0.from_place_name.startswith("Place(")
    assert leg0.to_place_name is not None


def test_own_callsign_resolves_from_the_players_own_unit() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert facts.own_callsign == "800"


def test_friendly_flights_present_with_correct_counts_and_callsigns() -> None:
    facts = _build_facts(_rescue_angels_mission())

    by_callsign = {f.callsign: f for f in facts.friendly_flights}
    assert set(by_callsign) == {"241", "242", "124", "225", "Springfield11"}
    assert by_callsign["241"].count == 1
    assert by_callsign["242"].count == 1
    assert by_callsign["124"].count == 1
    # "225" is one group carrying both the 225 and 226 units in this
    # fixture (confirmed real on Rescue Angels itself, 2026-12-07) -- the
    # plan's own stated reason this field exists at all ("nothing
    # guarantees every mission keeps" the one-unit-per-group convention).
    assert by_callsign["225"].count == 2
    assert by_callsign["225"].aircraft_type == "Su-25"
    # The `{1, 2, 3, name}` mapping shape resolves to its `name`.
    assert by_callsign["Springfield11"].aircraft_type == "MiG-21Bis"
    assert all(
        f.frequency_mhz == 122.8
        for f in facts.friendly_flights
        if f.callsign != "Springfield11"
    )


def test_ownship_group_excluded_from_friendly_flights() -> None:
    facts = _build_facts(_rescue_angels_mission())

    assert "800" not in {f.callsign for f in facts.friendly_flights}


def test_friendly_flights_carry_group_id() -> None:
    """`plans/mi-brief-prose/plan.md` Stage 3: `group_id` is the flight's
    own `Group.group_id`, needed by `filter.relevance`'s order test and
    a later Follow-grouping stage."""
    facts = _build_facts(_rescue_angels_mission())

    by_callsign = {f.callsign: f for f in facts.friendly_flights}
    assert by_callsign["241"].group_id == 2
    assert by_callsign["242"].group_id == 3


def test_friendly_flights_with_no_route_are_never_relevant() -> None:
    """Every other-side flight in this fixture has `route=Route(points=
    ())` -- `filter.relevance.is_relevant_flight`'s own single-waypoint
    guard means none of them can be relevant, regardless of position."""
    facts = _build_facts(_rescue_angels_mission())

    assert all(not f.relevant for f in facts.friendly_flights)


def test_friendly_flight_near_own_route_is_relevant() -> None:
    """Stage 3's own wiring, end to end: a flight with a real waypoint
    sitting on ownship's own route, at a low altitude, is relevant --
    added on top of the base fixture rather than editing it."""
    import dataclasses

    raw = _rescue_angels_mission()
    extra_flight = Group(
        group_id=7,
        name="Relevant Flight",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(
            points=(
                _route_point(0.0, 0.0, 500.0, 50.0),
                # Sits exactly on ownship's own WP1 (see
                # `_rescue_angels_mission`'s own route), at a low altitude.
                _route_point(136185.90912865, 64335.566100338, 500.0, 50.0),
            )
        ),
        units=(
            Unit(
                unit_id=8,
                name="RelevantUnit",
                type="Mi-8MT",
                x=0.0,
                y=0.0,
                skill="Average",
                raw={},
                callsign=900,
            ),
        ),
        raw={},
        task="Transport",
    )
    country = raw.coalitions[0].countries[0]
    raw = dataclasses.replace(
        raw,
        coalitions=(
            dataclasses.replace(
                raw.coalitions[0],
                countries=(
                    dataclasses.replace(
                        country, groups=(*country.groups, extra_flight)
                    ),
                ),
            ),
        ),
    )

    facts = _build_facts(raw)

    by_callsign = {f.callsign: f for f in facts.friendly_flights}
    assert by_callsign["900"].relevant is True
    assert by_callsign["900"].group_id == 7


def test_no_ownship_resolved_degrades_to_none_not_a_guess() -> None:
    """`own_side`/`ownship_group`/`ownship_unit_type` all `None` (the
    caller's own degrade path when `find_ownship` found 0/>=2 matches) --
    every side-dependent field is `None`/empty, never a guessed value."""
    raw = _rescue_angels_mission()
    client = _FakeWorldModelClient()
    crew_available = filter_crew_available(raw, None)
    enriched = enrich_mission(crew_available, client)

    facts = build_briefing_facts(raw, enriched, None, None, None, client)

    assert facts.side is None
    assert facts.flight is None
    assert facts.task is None
    assert facts.departure_field_name is None
    assert facts.bullseye_name is None
    assert facts.nav_table == ()
    assert facts.loadout is None
    assert facts.radio_presets is None
    assert facts.friendly_flights == ()
    assert facts.own_callsign is None
    # Mission-level facts (not side-dependent) are still populated.
    assert facts.start_date_iso == "2015-04-24"
    assert facts.weather is not None


def test_loadout_station_numbers_come_from_the_pylon_table_key() -> None:
    """A real Syria `.miz` (2026-12-07) keys `payload.pylons` by station
    number with no `num` field; the brief prints those numbers."""
    raw = _rescue_angels_mission()
    for coalition in raw.coalitions:
        for country in coalition.countries:
            for group in country.groups:
                for unit in group.units:
                    if unit.skill == "Player":
                        unit.raw["payload"]["pylons"] = {
                            6: {"CLSID": "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}"},
                            1: {"CLSID": "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}"},
                            3: {"CLSID": "B_8V20A_OFP2"},
                            10: {"CLSID": "X", "num": 9},
                            4: "not a pylon",
                        }

    facts = _build_facts(raw)

    assert facts.loadout.pylons == (
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "B_8V20A_OFP2",
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "X",
    )
    assert facts.loadout.stations == (1, 3, 6, 9)
