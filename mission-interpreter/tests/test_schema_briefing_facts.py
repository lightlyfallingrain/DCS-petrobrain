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

import dataclasses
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
from schema.briefing_facts import (
    _build_weather,
    _route_point_name,
    build_briefing_facts,
    leg_bearing_distance_m,
)
from schema.build import find_ownship_side
from world_enrich.enrich import enrich_mission
from world_enrich.schema import WorldRef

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
    `describe_position` itself returning one. `distance_m` (2026-12-08
    brief-route-loadout feedback) is well within
    `_WAYPOINT_LABEL_RADIUS_M` so `_route_point_name`'s own qualification
    test passes for the nav-table tests that reuse this fake -- `_place_
    name` (every other caller) ignores `distance_m` entirely, so this
    addition changes nothing for them."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {
            "x": x,
            "z": z,
            "nearest_settlement": {"name": f"Place({x},{z})", "distance_m": 50.0},
        }

    def get_find_place_by_name(
        self, text: str, kinds: list[str] | None = None
    ) -> list[dict[str, Any]]:
        return [{"name": text, "kind": "settlement", "x": 0.0, "z": 0.0}]


class _NoPlaceWorldModelClient(_FakeWorldModelClient):
    """Resolves nothing nearby -- for the "genuinely no place there"
    case (an unset `{0, 0}` bullseye)."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {"x": x, "z": z, "nearest_settlement": None}


class _FakeWorldModelClientWithMgrs(_FakeWorldModelClient):
    """Plan Stage 6: `NavLeg.to_mgrs`/`FriendlyGround.mgrs` read
    `describe_position`'s own `mgrs` field -- `_FakeWorldModelClient`
    doesn't carry one (mirrors an older world-model build), so this
    variant is used only by the tests that exercise that field."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        result = super().get_describe_position(x, z)
        result["mgrs"] = f"MGRS({x},{z})"
        return result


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


def _build_facts(raw: RawMission, client: Any = None) -> Any:
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    if client is None:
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


def test_mission_name_from_sortie() -> None:
    """2026-12-08 brief-page feedback, item 1: the page's title is the
    mission's own `sortie` field, already DictKey-resolved."""
    import dataclasses

    raw = dataclasses.replace(
        _rescue_angels_mission(),
        briefing=dataclasses.replace(_EMPTY_BRIEFING, sortie="Counteraction"),
    )

    facts = _build_facts(raw)

    assert facts.mission_name == "Counteraction"


def test_mission_name_falls_back_to_theatre_when_sortie_is_absent() -> None:
    """Never the mission's storage key hash -- this function has no
    access to it at all and falls back to `raw.theatre` instead."""
    facts = _build_facts(_rescue_angels_mission())

    assert facts.mission_name == "TestTheatre"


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


def test_nav_table_uses_the_factored_leg_formula_byte_identical() -> None:
    """`plans/mi-brief-nav-edit/plan.md` Implementation Plan step 2:
    `_build_nav_table` must call `leg_bearing_distance_m` rather than
    reimplementing the math, so the recompute endpoint shares the exact
    same formula -- confirmed here by recomputing leg0 independently from
    the same mission's own route points and checking the two agree
    exactly, not just "close"."""
    raw = _rescue_angels_mission()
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
    facts = build_briefing_facts(
        raw, enriched, own_side, ownship_group, "Mi-8MT", client
    )
    start, end = ownship_group.route[0].point, ownship_group.route[1].point
    expected_bearing, expected_distance = leg_bearing_distance_m(
        start.x, start.y, end.x, end.y
    )

    leg0 = facts.nav_table[0]
    assert leg0.true_bearing_deg == expected_bearing
    assert leg0.distance_m == expected_distance


def test_leg_bearing_distance_m_known_case() -> None:
    # Due east, 3-4-5 triangle: a plain sanity check on the extracted
    # formula itself, independent of any mission fixture.
    bearing, distance = leg_bearing_distance_m(0.0, 0.0, 3.0, 4.0)
    assert round(bearing, 3) == round(math.degrees(math.atan2(4.0, 3.0)), 3)
    assert distance == 5.0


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


def _world_ref(position: dict[str, Any]) -> WorldRef:
    return WorldRef(position=position, name_matches=())


def test_route_point_name_inside_settlement_qualifies() -> None:
    """2026-12-08 brief-route-loadout feedback: "inside it" always
    qualifies -- `inside_settlement`'s own `distance_m` is forced to 0.0
    by `describe_position` (`world-model/src/query/describe.py`)."""
    name = _route_point_name(
        _world_ref({"inside_settlement": {"name": "Ozurgeti", "distance_m": 0.0}})
    )
    assert name == "Ozurgeti"


def test_route_point_name_within_400m_of_settlement_qualifies() -> None:
    """The real Convoy Hunt mission's own WP1: 107.7 m from Ozurgeti."""
    name = _route_point_name(
        _world_ref({"nearest_settlement": {"name": "Ozurgeti", "distance_m": 107.67}})
    )
    assert name == "Ozurgeti"


def test_route_point_name_beyond_400m_does_not_qualify() -> None:
    """The real Convoy Hunt mission's own WP2: nearest settlement is
    unnamed anyway, but even a named one 3.3 km away must not qualify."""
    name = _route_point_name(
        _world_ref({"nearest_settlement": {"name": "Kobuleti", "distance_m": 3332.3}})
    )
    assert name is None


def test_route_point_name_airfield_preferred_over_settlement() -> None:
    """ "When both an airfield and a settlement qualify, use the airfield
    name" (`docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`)
    -- the real Convoy Hunt mission's own WP0/WP5: 241.7 m from
    Kobuleti's airfield, 2.7 km from the nearest *named* settlement
    (which wouldn't qualify anyway, but the airfield must win even when
    both are within range)."""
    name = _route_point_name(
        _world_ref(
            {
                "nearest_airfield": {"name": "Kobuleti", "distance_m": 241.7},
                "nearest_settlement": {"name": "Supsa", "distance_m": 300.0},
            }
        )
    )
    assert name == "Kobuleti"


def test_route_point_name_runway_also_qualifies_by_airfield_name() -> None:
    """`nearest_runway`'s own name field is `airfield_name`, not `name`
    -- a distinct shape from `nearest_airfield`/`nearest_settlement`."""
    name = _route_point_name(
        _world_ref(
            {"nearest_runway": {"airfield_name": "Kobuleti", "distance_m": 41.3}}
        )
    )
    assert name == "Kobuleti"


def test_route_point_name_nan_distance_never_qualifies() -> None:
    """ "Sane values, always" (root `CLAUDE.md`) -- a non-finite distance
    is rejected with `math.isfinite`, not treated as "close enough"."""
    name = _route_point_name(
        _world_ref(
            {"nearest_settlement": {"name": "Ozurgeti", "distance_m": float("nan")}}
        )
    )
    assert name is None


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


def test_static_own_side_group_is_not_a_friendly_flight() -> None:
    """Performance review, `plans/mi-brief-prose/performance.md`: a
    `category == "static"` own-side group is scenery, not a flight (451
    of 459 own-side candidates on the real CSAR mission were static) --
    it must never surface as a `FriendlyFlight`. Already covered by
    `_GROUND_CATEGORIES` for `vehicle`/`ship`; this is the third,
    previously-unfiltered category."""
    statue = Group(
        group_id=90,
        name="Statue",
        category="static",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=(
            Unit(
                unit_id=90,
                name="Statue",
                type="houses1arm",
                x=0.0,
                y=0.0,
                skill="",
                raw={},
            ),
        ),
        raw={},
    )
    raw = _with_extra_red_groups(_rescue_angels_mission(), statue)
    facts = _build_facts(raw)

    assert "Statue" not in {f.callsign for f in facts.friendly_flights}
    assert all(f.group_id != 90 for f in facts.friendly_flights)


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


def _with_extra_red_groups(raw: RawMission, *extra: Group) -> RawMission:
    """Appends `extra` own-side (`"red"`) groups to `raw`'s one country --
    the same "add on top of the base fixture rather than editing it"
    pattern `test_friendly_flight_near_own_route_is_relevant` already
    uses."""
    import dataclasses

    country = raw.coalitions[0].countries[0]
    return dataclasses.replace(
        raw,
        coalitions=(
            dataclasses.replace(
                raw.coalitions[0],
                countries=(
                    dataclasses.replace(country, groups=(*country.groups, *extra)),
                ),
            ),
            *raw.coalitions[1:],
        ),
    )


def test_follow_linked_group_folds_into_one_friendly_flight() -> None:
    """Plan Stage 4: a `Follow` task on one group's route, naming
    another own-side group, folds into one `FriendlyFlight` -- count
    summed, `mission_label` from the lead group's own task (the CSAR
    21+252 worked example, `plans/mi-brief-prose/explore-notes.md`)."""
    lead = Group(
        group_id=21,
        name="21",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=(_route_point(500.0, 500.0, 400.0, 50.0),)),
        units=(
            Unit(
                unit_id=21,
                name="21",
                type="Mi-8MT",
                x=500.0,
                y=500.0,
                skill="Average",
                raw={},
                callsign=21,
            ),
        ),
        raw={},
        task="Transport",
    )
    follower_point = RoutePoint(
        x=600.0,
        y=600.0,
        alt=400.0,
        alt_type="BARO",
        speed=50.0,
        type="Turning Point",
        action="Turning Point",
        eta=0.0,
        eta_locked=True,
        raw={
            "task": {
                "params": {"tasks": {1: {"id": "Follow", "params": {"groupId": 21}}}}
            }
        },
    )
    follower = Group(
        group_id=22,
        name="22",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=(follower_point,)),
        units=(
            Unit(
                unit_id=22,
                name="22",
                type="Mi-8MT",
                x=600.0,
                y=600.0,
                skill="Average",
                raw={},
                callsign=22,
            ),
        ),
        raw={},
        task="Transport",
    )

    raw = _with_extra_red_groups(_rescue_angels_mission(), lead, follower)
    facts = _build_facts(raw)

    by_group_id = {f.group_id: f for f in facts.friendly_flights}
    assert 22 not in by_group_id
    merged = by_group_id[21]
    assert merged.count == 2
    assert merged.mission_label == "Transport"
    assert merged.callsign == "21, 22"


def test_own_group_follow_order_folds_lead_into_the_flight_line() -> None:
    """2026-12-08 brief-page feedback, item 3: when the player's own
    group is linked by a `Follow`/`Escort` order to a lead group, the
    Flight line counts the whole flight and that lead group leaves the
    Allied operations table entirely (data, not just the page filter --
    it is our own flight, not an ally's).

    **Measured against the real CSAR mission (this pass): no such
    structural link exists there** -- group `220`'s own route carries
    only an `EngageTargets` task, and `218`'s route carries none naming
    `220` either; the "220, wingman to 218" relationship in that
    mission's own `mission_summary` comes from the model reading the
    author's free-text briefing, not a `Follow`/`Escort` task. So this
    test exercises the mechanism against a synthetic fixture, the same
    posture `test_follow_linked_group_folds_into_one_friendly_flight`
    already uses for the predecessor Follow-fold case -- see this
    pass's `implementation.md` for the full finding."""
    lead = Group(
        group_id=218,
        name="218",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=(_route_point(700.0, 700.0, 400.0, 50.0),)),
        units=(
            Unit(
                unit_id=218,
                name="218",
                type="Mi-24P",
                x=700.0,
                y=700.0,
                skill="Average",
                raw={},
                callsign=218,
            ),
        ),
        raw={},
        task="CAS",
    )

    raw = _with_extra_red_groups(_rescue_angels_mission(), lead)
    # Ownship's own route carries a `Follow` task naming the lead
    # group's id -- the own-flight-direction case `filter.relevance.
    # named_in_order` already tests, reused here.
    ownship = next(g for g in raw.coalitions[0].countries[0].groups if g.name == "800")
    import dataclasses

    followed_wp0 = dataclasses.replace(
        ownship.route.points[0],
        raw={
            "task": {
                "params": {"tasks": {1: {"id": "Follow", "params": {"groupId": 218}}}}
            }
        },
    )
    new_ownship = dataclasses.replace(
        ownship, route=Route(points=(followed_wp0, *ownship.route.points[1:]))
    )
    country = raw.coalitions[0].countries[0]
    groups = tuple(g if g.name != "800" else new_ownship for g in country.groups)
    raw = dataclasses.replace(
        raw,
        coalitions=(
            dataclasses.replace(
                raw.coalitions[0],
                countries=(dataclasses.replace(country, groups=groups),),
            ),
        ),
    )

    facts = _build_facts(raw)

    assert facts.flight == "Mi-8MT x2"
    assert 218 not in {f.group_id for f in facts.friendly_flights}
    assert "218" not in {f.callsign for f in facts.friendly_flights}


def test_attack_task_names_a_static_target_but_not_a_mobile_one() -> None:
    """Plan Stage 4: `target_place_name` resolves only when the attack
    task's target group's `category == "static"` -- never for a mobile
    (e.g. `"vehicle"`) target (explore notes: "only if it is 'known
    unit'... fixed targets... yes. Non-fixed targets... not built yet")."""

    def _attacker(group_id: int, target_group_id: int) -> Group:
        point = RoutePoint(
            x=0.0,
            y=0.0,
            alt=1000.0,
            alt_type="BARO",
            speed=100.0,
            type="Turning Point",
            action="Turning Point",
            eta=0.0,
            eta_locked=True,
            raw={
                "task": {
                    "params": {
                        "tasks": {
                            1: {
                                "id": "AttackGroup",
                                "params": {"groupId": target_group_id},
                            }
                        }
                    }
                }
            },
        )
        return Group(
            group_id=group_id,
            name=f"Attacker{group_id}",
            category="plane",
            hidden=False,
            hidden_on_planner=False,
            hidden_on_mfd=False,
            late_activation=False,
            route=Route(points=(point,)),
            units=(
                Unit(
                    unit_id=group_id,
                    name=f"Attacker{group_id}",
                    type="Su-25",
                    x=0.0,
                    y=0.0,
                    skill="Average",
                    raw={},
                    callsign=group_id,
                ),
            ),
            raw={},
            task="CAS",
        )

    def _target(group_id: int, category: str) -> Group:
        return Group(
            group_id=group_id,
            name=f"Target{group_id}",
            category=category,
            hidden=False,
            hidden_on_planner=False,
            hidden_on_mfd=False,
            late_activation=False,
            route=None,
            units=(
                Unit(
                    unit_id=group_id,
                    name=f"Target{group_id}",
                    type="Building",
                    x=1000.0,
                    y=1000.0,
                    skill="",
                    raw={},
                ),
            ),
            raw={},
        )

    raw = _rescue_angels_mission()
    enemy_country = Country(
        name="Enemy",
        country_id=99,
        groups=(_target(900, "static"), _target(901, "vehicle")),
    )
    enemy_coalition = Coalition(side="blue", countries=(enemy_country,))
    raw = _with_extra_red_groups(raw, _attacker(30, 900), _attacker(31, 901))
    import dataclasses

    raw = dataclasses.replace(raw, coalitions=(*raw.coalitions, enemy_coalition))

    facts = _build_facts(raw)

    by_group_id = {f.group_id: f for f in facts.friendly_flights}
    assert by_group_id[30].target_place_name == "Place(1000.0,1000.0)"
    assert by_group_id[31].target_place_name is None


def test_friendly_ground_relevant_near_route_not_relevant_far() -> None:
    """Plan Stage 4, E10: an own-side `vehicle` group near the own
    route is `relevant`, one far away is kept as data but not relevant
    (CSAR's "PAN"/"SAA" worked example)."""
    pan = Group(
        group_id=40,
        name="PAN",
        category="vehicle",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=(
            Unit(
                unit_id=40,
                name="PAN",
                type="BTR-82A",
                x=103128.5859375,
                y=82819.5390625,
                skill="",
                raw={},
            ),
        ),
        raw={},
    )
    saa = Group(
        group_id=41,
        name="SAA",
        category="vehicle",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=(
            Unit(
                unit_id=41,
                name="SAA",
                type="BTR-80",
                x=0.0,
                y=0.0,
                skill="",
                raw={},
            ),
        ),
        raw={},
    )

    raw = _with_extra_red_groups(_caucasus_rescue_angels(), pan, saa)
    facts = _build_facts(raw, client=_FakeWorldModelClientWithMgrs())

    by_name = {g.name: g for g in facts.friendly_ground}
    assert by_name["PAN"].relevant is True
    assert by_name["PAN"].unit_type == "BTR-82A"
    assert by_name["PAN"].nearest_waypoint_index == 0
    assert by_name["PAN"].mgrs == "36T XS 82336 01243"
    assert by_name["SAA"].relevant is False


def test_friendly_ground_keeps_every_units_type_in_order() -> None:
    """MI-B12: the chart label summarises a group's main categories, so
    every unit's type is stored, not only the first."""
    units = tuple(
        Unit(
            unit_id=50 + i,
            name=f"MIX-{i}",
            type=unit_type,
            x=103128.5859375,
            y=82819.5390625,
            skill="",
            raw={},
        )
        for i, unit_type in enumerate(("T-72B", "Infantry AK", "T-72B"))
    )
    mixed = Group(
        group_id=50,
        name="MIX",
        category="vehicle",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=units,
        raw={},
    )
    raw = _with_extra_red_groups(_caucasus_rescue_angels(), mixed)
    facts = _build_facts(raw, client=_FakeWorldModelClientWithMgrs())

    (ground,) = [g for g in facts.friendly_ground if g.name == "MIX"]
    assert ground.unit_type == "T-72B"
    assert ground.unit_types == ("T-72B", "Infantry AK", "T-72B")
    assert ground.callsign is None


def test_friendly_ground_takes_the_first_units_callsign_that_has_one() -> None:
    """MI-B12 ground tag (user, 2026-12-16: "most don't, mission important
    ones may have")."""
    units = (
        Unit(
            unit_id=60,
            name="J-0",
            type="Hummer",
            x=103128.5859375,
            y=82819.5390625,
            skill="",
            raw={},
        ),
        Unit(
            unit_id=61,
            name="J-1",
            type="Hummer",
            x=103128.5859375,
            y=82819.5390625,
            skill="",
            raw={},
            callsign={"name": "Axeman11"},
        ),
    )
    jtac = Group(
        group_id=60,
        name="JTAC",
        category="vehicle",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=units,
        raw={},
    )
    raw = _with_extra_red_groups(_caucasus_rescue_angels(), jtac)
    facts = _build_facts(raw, client=_FakeWorldModelClientWithMgrs())

    (ground,) = [g for g in facts.friendly_ground if g.name == "JTAC"]
    assert ground.callsign == "Axeman11"


def _caucasus_rescue_angels() -> RawMission:
    """The fixture on a real, registered theatre: MGRS is converted
    in-process by `dcs_coords` now (user, 2026-12-11), which needs the
    theatre's projection -- `TestTheatre` has none, so it yields no MGRS."""
    return dataclasses.replace(_rescue_angels_mission(), theatre="Caucasus")


def test_nav_leg_carries_destination_mgrs() -> None:
    """Plan Stage 6: `NavLeg.to_mgrs` is the leg's destination waypoint's
    own MGRS, converted in-process (`coords`). 2026-12-08 late follow-up:
    `from_mgrs` is the same lookup against the leg's own *origin*
    waypoint -- the page's per-waypoint nav rows
    (`schema.pilot_brief_page._nav_table`) need each waypoint's own
    position, not only where each leg ends."""
    facts = _build_facts(
        _caucasus_rescue_angels(), client=_FakeWorldModelClientWithMgrs()
    )

    assert facts.nav_table[0].to_mgrs == "36T XS 63852 34300"
    assert facts.nav_table[0].from_mgrs == "36T XS 82336 01243"


class _CountingWorldModelClient(_FakeWorldModelClientWithMgrs):
    """Counts `describe_position` calls -- performance review,
    `plans/mi-brief-prose/performance.md`: `_mgrs_for` used to re-fetch a
    coordinate MI-2's own enrichment pass had already resolved. Wraps
    `_FakeWorldModelClientWithMgrs` so the `mgrs` field is still present,
    the same shape the fix reads off the already-enriched `world_ref`."""

    def __init__(self) -> None:
        self.describe_position_calls = 0

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        self.describe_position_calls += 1
        return super().get_describe_position(x, z)


def test_nav_table_and_friendly_ground_mgrs_make_no_extra_describe_position_call() -> (
    None
):
    """Stage 4's `to_mgrs`/`mgrs` fields read `mgrs` off the `WorldRef`
    MI-2's own enrichment pass already built for that exact coordinate
    (`world_enrich.enrich.enrich_mission`'s route-point and group-
    representative-position walks) -- never a second `describe_position`
    call for a coordinate already resolved. Counts calls across the
    whole `_build_facts` pipeline (enrichment + `build_briefing_facts`),
    so a regression anywhere in that path would show up here, not just
    at the two sites the performance review named."""
    pan = Group(
        group_id=40,
        name="PAN",
        category="vehicle",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=None,
        units=(
            Unit(
                unit_id=40,
                name="PAN",
                type="BTR-82A",
                x=103128.5859375,
                y=82819.5390625,
                skill="",
                raw={},
            ),
        ),
        raw={},
    )
    raw = _with_extra_red_groups(_caucasus_rescue_angels(), pan)
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    client = _CountingWorldModelClient()
    enriched = enrich_mission(crew_available, client)
    calls_after_enrichment = client.describe_position_calls
    assert calls_after_enrichment > 0  # the enrichment pass itself does call it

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

    # `to_mgrs`/`mgrs` are still populated (the fix reads real data, not
    # a dropped field) ...
    assert facts.nav_table[0].to_mgrs is not None
    by_name = {g.name: g for g in facts.friendly_ground}
    assert by_name["PAN"].mgrs is not None
    # ... but `build_briefing_facts` itself made zero further
    # `describe_position` calls for the nav leg / ground group whose
    # position was already enriched (only `_bullseye_name`'s own,
    # unrelated lookup may still run inside this call).
    bullseye_calls = 1  # _rescue_angels_mission() sets a bullseye.
    assert client.describe_position_calls == calls_after_enrichment + bullseye_calls
