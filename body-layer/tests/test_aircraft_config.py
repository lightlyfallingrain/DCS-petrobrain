"""BL-18: the player aircraft's body-layer configuration, loaded per DCS
type name and latched once per mission. DCS World video game add-on."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import cast

import pytest
from shipped_rules import install_rules

from aircraft_client import AircraftLayerClient
from belief import flight_control
from belief.aircraft_config import (
    EQUIPMENT_FLAGS,
    EQUIPMENT_FLIGHT_MODE1,
    AircraftConfig,
    known_aircraft_types,
    load_aircraft_config,
)
from belief.altimeter_qnh_sync import start_altimeter_qnh_sync
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.crew_state import CrewState
from belief.effector_registry import AIRCRAFT_KEYS, aircraft_dir_name, aircraft_key
from belief.speech import render_unable
from body import ConsolePerceptionRunner
from perception.cockpit_mask import (
    COCKPIT_MASKS,
    STATION_CO_PILOT,
    STATION_PILOT,
    UNMASKED,
    cockpit_station,
    is_visible,
    mask_for,
)
from perception.source import OwnshipState
from rules.engine import serves
from rules.gates import GateOutcome, check_gate

_REPO = Path(__file__).resolve().parents[2]
_LUA_PROFILES = _REPO / "aircraft-layer" / "dcs-export" / "Petrobrain" / "profiles"


def _write(tmp_path: Path, dir_name: str, text: str) -> Path:
    (tmp_path / dir_name).mkdir()
    (tmp_path / dir_name / "aircraft.toml").write_text(text, encoding="utf-8")
    return tmp_path


class TestLoad:
    def test_shipped_mi_24p_has_all_equipment(self) -> None:
        config = load_aircraft_config("Mi-24P")
        assert config == AircraftConfig("Mi-24P", EQUIPMENT_FLAGS)
        assert config.has("9k113")

    def test_unknown_type_has_no_equipment(self, tmp_path: Path) -> None:
        config = load_aircraft_config("UH-1H", tmp_path)
        assert config == AircraftConfig("UH-1H", frozenset())
        assert not config.has("9k113")

    def test_path_characters_in_type_name_never_reach_the_disk(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.ERROR):
            config = load_aircraft_config("../mi-24p")
        assert config.equipment == frozenset()
        assert "not a plain identifier" in caplog.text

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ('type = "Mi-24P"\nequipment = [', "unreadable"),
            ('type = "Mi-8MT"\nequipment = ["9k113"]', "declares type"),
            ('type = "Mi-24P"\nequipment = "9k113"', "list of strings"),
            ('type = "Mi-24P"\nequipment = ["laser"]', "unknown equipment"),
        ],
    )
    def test_malformed_file_fails_loud_with_no_equipment(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        text: str,
        message: str,
    ) -> None:
        sequences = _write(tmp_path, "mi-24p", text)
        with caplog.at_level(logging.ERROR):
            config = load_aircraft_config("Mi-24P", sequences)
        assert config.equipment == frozenset()
        assert message in caplog.text


def _lua_equipment(path: Path) -> list[str]:
    match = re.search(r"equipment\s*=\s*\{([^}]*)\}", path.read_text(encoding="utf-8"))
    assert match is not None, f"no equipment list in {path.name}"
    return re.findall(r'"([^"]+)"', match.group(1))


def test_lua_profiles_and_body_configs_declare_the_same_equipment() -> None:
    """The one fact both layers state (plan, Design: "One selection, two
    layers, same key"). Skips in a checkout without aircraft-layer."""
    if not _LUA_PROFILES.is_dir():
        pytest.skip("aircraft-layer not in this checkout")
    profiles = sorted(_LUA_PROFILES.glob("*.lua"))
    assert profiles, "no Lua aircraft profiles"
    for profile in profiles:
        type_match = re.search(
            r'type\s*=\s*"([^"]+)"', profile.read_text(encoding="utf-8")
        )
        assert type_match is not None, f"no type in {profile.name}"
        body = load_aircraft_config(type_match.group(1))
        assert profile.stem == type_match.group(1).lower()
        assert sorted(_lua_equipment(profile)) == sorted(body.equipment), profile.name


GAZELLES = ("SA342M", "SA342L", "SA342Minigun")


class TestSharedDefinition:
    def test_lua_and_body_share_one_key_map(self) -> None:
        aircraft_lua = _LUA_PROFILES.parent / "aircraft.lua"
        if not aircraft_lua.is_file():
            pytest.skip("aircraft-layer not in this checkout")
        block = re.search(
            r"local PROFILE_KEYS = \{(.*?)\n\}",
            aircraft_lua.read_text(encoding="utf-8"),
            re.DOTALL,
        )
        assert block is not None
        pairs = re.findall(r'\["([^"]+)"\] = "([^"]+)"', block.group(1))
        assert dict(pairs) == AIRCRAFT_KEYS
        assert len(pairs) == block.group(1).count("=")
        assert set(AIRCRAFT_KEYS) == set(GAZELLES)

    def test_other_types_are_their_own_key(self) -> None:
        for name in ("Mi-24P", "Mi-8MT", "UH-1H", "SA342", "SA342Mistral"):
            assert aircraft_key(name) == name
            assert aircraft_dir_name(name) == name.lower()

    @pytest.mark.parametrize("name", GAZELLES)
    def test_variants_load_the_shared_file_and_keep_their_own_type(
        self, tmp_path: Path, name: str
    ) -> None:
        config_dir = _write(
            tmp_path, "sa342", 'type = "SA342"\nequipment = ["flight_mode1"]'
        )
        assert load_aircraft_config(name, config_dir) == AircraftConfig(
            name, frozenset({EQUIPMENT_FLIGHT_MODE1})
        )
        assert known_aircraft_types(config_dir) == {"SA342"}

    def test_a_shared_file_naming_one_variant_is_refused(self, tmp_path: Path) -> None:
        config_dir = _write(
            tmp_path, "sa342", 'type = "SA342M"\nequipment = ["flight_mode1"]'
        )
        assert load_aircraft_config("SA342M", config_dir).equipment == frozenset()
        assert known_aircraft_types(config_dir) == frozenset()

    def test_variants_get_the_shared_limits(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for value, table in enumerate(_limit_tables().values(), start=1000):
            monkeypatch.setitem(table, "SA342", float(value))
        expected = flight_control.flight_control_limits(10.0, "SA342")
        assert expected != flight_control.flight_control_limits(10.0, "Mi-24P")
        for name in GAZELLES:
            assert flight_control.flight_control_limits(10.0, name) == expected
            assert flight_control.max_ias_kmh_for(name) >= 1000.0

    def test_a_rule_for_the_shared_key_serves_every_variant(self) -> None:
        gazelle = frozenset({"SA342"})
        assert all(serves(gazelle, name) for name in GAZELLES)
        assert not serves(gazelle, "Mi-24P")
        assert not serves(gazelle, None)
        assert not serves(frozenset({"Mi-24P"}), "SA342M")


def _limit_tables() -> dict[str, dict[str, float]]:
    return {
        name: table
        for name, table in vars(flight_control).items()
        if name.endswith("_BY_TYPE")
    }


def test_every_mode1_aircraft_has_its_own_limits() -> None:
    """`_by_type` falls back to the Mi-24P's number without a word, so an
    aircraft Petrovich can fly must have an entry in every table."""
    tables = _limit_tables()
    assert len(tables) == 5
    flown = {
        name
        for name in known_aircraft_types()
        if load_aircraft_config(name).has(EQUIPMENT_FLIGHT_MODE1)
    }
    assert {"Mi-24P", "Mi-8MT", "SA342"} <= flown
    for table_name, table in tables.items():
        assert flown <= set(table), table_name


def _runner() -> ConsolePerceptionRunner:
    return ConsolePerceptionRunner(aircraft_client=cast(AircraftLayerClient, object()))


def _ownship(t_sim: float, aircraft_type: str | None) -> OwnshipState:
    return OwnshipState(
        t_sim=t_sim,
        x=0.0,
        z=0.0,
        alt_m=100.0,
        heading_true_deg=0.0,
        aircraft_type=aircraft_type,
    )


class TestLatch:
    def test_first_sample_with_a_type_latches(self) -> None:
        runner = _runner()
        runner.latch_aircraft(_ownship(1.0, None))
        assert runner.aircraft_config is None
        runner.latch_aircraft(_ownship(2.0, "Mi-24P"))
        assert runner.aircraft_config is not None
        assert runner.aircraft_config.has("9k113")

    def test_type_change_mid_mission_is_logged_once_and_ignored(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        runner = _runner()
        runner.latch_aircraft(_ownship(1.0, "Mi-24P"))
        with caplog.at_level(logging.WARNING):
            runner.latch_aircraft(_ownship(2.0, "UH-1H"))
            runner.latch_aircraft(_ownship(3.0, "UH-1H"))
        assert runner.aircraft_config is not None
        assert runner.aircraft_config.type_name == "Mi-24P"
        assert caplog.text.count("mid-mission") == 1

    def test_previous_missions_cached_sample_never_latches(self) -> None:
        """After a mission reset the collector still serves the old
        mission's last sample (same `t_sim` as the baseline); only a fresh
        one may latch, even once the trigger fallback has stopped waiting."""
        runner = _runner()
        runner.latch_aircraft(_ownship(50.0, "Mi-24P"))
        runner.reset_for_new_mission()
        assert runner.aircraft_config is None
        runner.mission_start_fresh_sample_baseline_t_sim = 50.0
        runner.latch_aircraft(_ownship(50.0, "Mi-24P"))
        assert runner.aircraft_config is None
        runner.latch_aircraft(_ownship(0.2, "UH-1H"))
        assert runner.aircraft_config == AircraftConfig("UH-1H", frozenset())


def test_ownship_reads_the_type_from_telemetry() -> None:
    base = {
        "dcs_model_time_s": 1.0,
        "position_x_m": 0.0,
        "position_z_m": 0.0,
        "altitude_msl_m": 100.0,
        "heading_true_rad": 0.0,
        "pitch_rad": 0.0,
        "bank_rad": 0.0,
        "altitude_agl_m": 90.0,
    }
    assert OwnshipState.from_telemetry_dict(base).aircraft_type is None
    assert (
        OwnshipState.from_telemetry_dict(
            {**base, "aircraft_type": "Mi-24P"}
        ).aircraft_type
        == "Mi-24P"
    )
    assert (
        OwnshipState.from_telemetry_dict({**base, "aircraft_type": 3}).aircraft_type
        is None
    )


# --- Stage 3b: equipment refusals ------------------------------------------


_BARE_UNABLE = render_unable("NO_EQUIPMENT").text


def _console(equipment: frozenset[str] | None) -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.aircraft_config = (
        None if equipment is None else AircraftConfig("Test", equipment)
    )
    return console


class TestEquipmentRefusals:
    def test_bare_unable(self) -> None:
        assert _BARE_UNABLE == "Unable."

    def test_9k113_commands_refused_without_the_9k113(self) -> None:
        console = _console(frozenset())
        refused = {"ok": False, "reason": "NO_EQUIPMENT"}
        assert console._handle_weapons_armed() == refused
        assert console._handle_weapons_safe() == refused
        assert console._handle_launch() == [_BARE_UNABLE]
        assert console._handle_engage(0.0, {"weapon": "missiles"}) == [_BARE_UNABLE]
        assert console.attack_run_weapon is None

    def test_guns_and_rockets_engage_on_any_aircraft(self) -> None:
        console = _console(frozenset())
        for slots in ({"weapon": "rockets"}, {"weapon": "guns"}, None):
            assert console._handle_engage(0.0, slots) != [_BARE_UNABLE]
        assert console.weapon_safety_transition is None
        assert console.observ_transition is None

    @pytest.mark.parametrize("token", ["observ_on", "observ_off"])
    @pytest.mark.parametrize("aircraft_type", [None, "Mi-8MT"])
    def test_observ_commands_require_mi_24p(
        self, token: str, aircraft_type: str | None
    ) -> None:
        console = CrewConsole(store=ContactStore())
        console.sight_ready = True
        install_rules(console, aircraft_type=aircraft_type)

        assert console.handle_command(token, now_sim=0.0) == [_BARE_UNABLE]
        assert console.observ_transition is None

    def test_not_latched_is_not_refused_for_equipment(self) -> None:
        console = _console(None)
        assert console._handle_weapons_armed() == {"ok": True}

    def test_take_refused_without_mode1(self) -> None:
        console = _console(frozenset({"ai_pilot_wheel"}))
        assert console.take_controls("I have controls.") == {
            "ok": False,
            "reason": "NO_EQUIPMENT",
        }
        assert console.flight_control_transition is None

    def test_flight_commands_refused_when_neither_flight_mechanism_exists(self) -> None:
        assert _console(frozenset()).current_crew_state().flight_equipped is False
        assert (
            _console(frozenset({"flight_mode1"})).current_crew_state().flight_equipped
        )
        assert (
            _console(frozenset({"ai_pilot_wheel"})).current_crew_state().flight_equipped
        )
        assert _console(None).current_crew_state().flight_equipped
        state = CrewState(
            has_controls=False,
            held_heading=None,
            held_altitude=None,
            held_speed=None,
            seat="copilot",
            hands_free=True,
            eyes_free=True,
            flight_equipped=False,
        )
        outcome = check_gate("flight_control", state)
        assert outcome == GateOutcome("unable", "NO_EQUIPMENT")


# --- Stage 3c: AI-pilot wheel and QNH sync ---------------------------------


class TestQnhSyncFollowsTheWheel:
    def _armed(self) -> ConsolePerceptionRunner:
        runner = _runner()
        runner.altimeter_qnh_sync = start_altimeter_qnh_sync(760.0, now_wall=0.0)
        return runner

    def test_dropped_on_an_aircraft_without_the_wheel(self) -> None:
        runner = self._armed()
        runner.latch_aircraft(_ownship(10.0, "UH-1H"))
        assert runner.altimeter_qnh_sync is None

    def test_kept_with_its_time_limit_counted_from_the_latch(self) -> None:
        runner = self._armed()
        runner.latch_aircraft(_ownship(10.0, "Mi-24P"))
        assert runner.altimeter_qnh_sync is not None
        assert runner.altimeter_qnh_sync.started_wall > 0.0


# --- Stage 3d: cockpit masks by aircraft and station -----------------------


class TestCockpitMasksByAircraft:
    def test_mi_24p_stations_keep_their_measured_masks(self) -> None:
        assert cockpit_station("Mi-24P", "copilot") == STATION_CO_PILOT
        assert cockpit_station("Mi-24P", "pilot") == STATION_PILOT
        assert mask_for(STATION_CO_PILOT) is COCKPIT_MASKS[STATION_CO_PILOT]
        assert mask_for(STATION_PILOT) is COCKPIT_MASKS[STATION_PILOT]

    def test_before_the_latch_the_existing_masks_apply(self) -> None:
        assert cockpit_station(None, "copilot") == STATION_CO_PILOT

    def test_an_aircraft_without_a_measured_mask_is_unmasked(self) -> None:
        station = cockpit_station("UH-1H", "copilot")
        assert mask_for(station) is UNMASKED
        # Through the floor and behind: hidden in the Mi-24P, seen unmasked.
        assert not is_visible(mask_for(STATION_CO_PILOT), 150.0, -60.0)
        assert is_visible(UNMASKED, 150.0, -60.0)
        assert is_visible(UNMASKED, 0.0, -90.0)
        assert is_visible(UNMASKED, 179.0, 80.0)

    def test_console_station_follows_the_latched_aircraft(self) -> None:
        console = _console(None)
        assert console.petrovich_station() == STATION_CO_PILOT
        console.aircraft_config = AircraftConfig("UH-1H", frozenset())
        assert mask_for(console.petrovich_station()) is UNMASKED
