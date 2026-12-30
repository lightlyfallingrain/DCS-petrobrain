"""`belief.effector_registry`. Every bad-content case is entry- or
file-scoped and collected rather than raised; the real committed files are
the round-trip fixture."""

from __future__ import annotations

from pathlib import Path

from belief.effector_registry import (
    DEFAULT_RAW_DUMP_DIR,
    EffectorDef,
    RegistryError,
    aircraft_dir_name,
    load_registries_by_aircraft,
    load_registry,
)

#: Frozen copy of `config/rules/`. Tests that pin the shipped effector
#: names, sequences or rows read this, not the real files, so editing the
#: shipped sequences cannot break them (user's rule). The raw dump stays
#: the real one: it is generated from DCS, not hand-edited.
_FIXTURE_CONFIG_DIR = Path(__file__).parent / "fixtures" / "effector_config"
_DEFAULT_CURATED_PATH = _FIXTURE_CONFIG_DIR / "mi-24p" / "effectors.toml"
_DEFAULT_RAW_DUMP_PATH = DEFAULT_RAW_DUMP_DIR / "mi-24p.toml"

_GOOD_RAW_DUMP = """
[elements.MISSILE-POWER-PTR]
device = 6
device_name = "WEAP_SYS"
cmds = [3028]
cmd_names = ["weapon_commands.Operator_URS_POWER"]
args = [773]
label = "Missiles Power"
shape = "default_2_position_tumb"
seat = "operator"
seat_explicit = true

[elements.OBSERVE-PTR]
device = 7
device_name = "I9K113"
cmds = [3002]
cmd_names = ["i9k113_commands.Observe"]
args = [886]
label = "OBSERVE"
shape = "default_2_position_tumb"
seat = "operator"
seat_explicit = true

[elements.WEAPON-SAFETY-PTR]
device = 6
device_name = "WEAP_SYS"
cmds = [3020]
cmd_names = ["weapon_commands.Operator_SWITCHER_SAFE_WEAP"]
args = [673]
label = "Main Weapon Safe Switch"
shape = "default_2_position_tumb"
seat = "operator"
seat_explicit = true
"""

_GOOD_CURATED = """
[effectors.missile_power]
source_element = "MISSILE-POWER-PTR"
values = { on = 1.0, off = 0.0 }

[effectors.observ]
source_element = "OBSERVE-PTR"
values = { on = 1.0, off = 0.0 }

[effectors.weapon_safety]
source_element = "WEAPON-SAFETY-PTR"
values = { armed = 1.0, safe = 0.0 }
"""


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_good_registry_resolves_every_entry(tmp_path: Path) -> None:
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)
    curated = _write(tmp_path / "curated.toml", _GOOD_CURATED)

    registry, errors = load_registry(raw, curated)

    assert errors == []
    assert set(registry) == {"missile_power", "observ", "weapon_safety"}
    assert registry["missile_power"] == EffectorDef(
        name="missile_power",
        source_element="MISSILE-POWER-PTR",
        device=6,
        cmd=3028,
        arg=773,
        values={"on": 1.0, "off": 0.0},
        shape="default_2_position_tumb",
        unverified=False,
    )
    assert registry["weapon_safety"].values == {"armed": 1.0, "safe": 0.0}


def test_unverified_flag_carried_through(tmp_path: Path) -> None:
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED.replace(
            "[effectors.missile_power]",
            "[effectors.missile_power]\nunverified = true",
        ),
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert errors == []
    assert registry["missile_power"].unverified is True
    assert registry["observ"].unverified is False


def test_blind_write_flag_carried_through(tmp_path: Path) -> None:
    """`blind_write` defaults `False` and is carried through like
    `unverified` above."""
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED.replace(
            "[effectors.missile_power]",
            "[effectors.missile_power]\nblind_write = true",
        ),
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert errors == []
    assert registry["missile_power"].blind_write is True
    assert registry["observ"].blind_write is False


def test_blind_write_must_be_a_bool(tmp_path: Path) -> None:
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED.replace(
            "[effectors.missile_power]",
            '[effectors.missile_power]\nblind_write = "yes"',
        ),
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert "missile_power" not in registry
    assert any(e.name == "missile_power" for e in errors)


def test_unresolved_source_element_drops_only_that_entry(tmp_path: Path) -> None:
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED
        + '\n[effectors.ghost]\nsource_element = "NO-SUCH-ELEMENT"\nvalues = { on = 1.0 }\n',
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert set(registry) == {"missile_power", "observ", "weapon_safety"}
    assert len(errors) == 1
    assert errors[0] == RegistryError(
        scope="entry",
        name="ghost",
        reason="source_element 'NO-SUCH-ELEMENT' not found in the raw dump",
    )


def test_missing_values_table_drops_only_that_entry(tmp_path: Path) -> None:
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED + '\n[effectors.bad]\nsource_element = "OBSERVE-PTR"\n',
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert "bad" not in registry
    assert set(registry) == {"missile_power", "observ", "weapon_safety"}
    assert len(errors) == 1
    assert errors[0].scope == "entry"
    assert errors[0].name == "bad"
    assert "values" in errors[0].reason


def test_index_out_of_range_drops_only_that_entry(tmp_path: Path) -> None:
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED
        + '\n[effectors.bad]\nsource_element = "OBSERVE-PTR"\nindex = 5\nvalues = { on = 1.0 }\n',
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert "bad" not in registry
    assert len(errors) == 1
    assert errors[0].name == "bad"
    assert "out of range" in errors[0].reason


def test_colliding_device_cmd_arg_first_wins(tmp_path: Path) -> None:
    """User's rule, "keep first": the entry declared earlier in the
    curated TOML file survives; the later one is dropped and reported,
    naming the winner."""
    curated = _write(
        tmp_path / "curated.toml",
        _GOOD_CURATED
        + '\n[effectors.missile_power_dup]\nsource_element = "MISSILE-POWER-PTR"\nvalues = { on = 1.0, off = 0.0 }\n',
    )
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)

    registry, errors = load_registry(raw, curated)

    assert "missile_power" in registry
    assert "missile_power_dup" not in registry
    assert set(registry) == {"missile_power", "observ", "weapon_safety"}
    assert len(errors) == 1
    assert errors[0].scope == "entry"
    assert errors[0].name == "missile_power_dup"
    assert "already claimed by 'missile_power'" in errors[0].reason


def test_unreadable_raw_dump_disables_the_whole_registry(tmp_path: Path) -> None:
    curated = _write(tmp_path / "curated.toml", _GOOD_CURATED)
    missing_raw = tmp_path / "does-not-exist.toml"

    registry, errors = load_registry(missing_raw, curated)

    assert registry == {}
    assert len(errors) == 1
    assert errors[0].scope == "raw-dump"
    assert errors[0].name is None


def test_unparsable_raw_dump_disables_the_whole_registry(tmp_path: Path) -> None:
    curated = _write(tmp_path / "curated.toml", _GOOD_CURATED)
    raw = _write(tmp_path / "raw.toml", "this is not [valid toml")

    registry, errors = load_registry(raw, curated)

    assert registry == {}
    assert len(errors) == 1
    assert errors[0].scope == "raw-dump"


def test_unreadable_curated_file_disables_the_whole_registry(tmp_path: Path) -> None:
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)
    missing_curated = tmp_path / "does-not-exist.toml"

    registry, errors = load_registry(raw, missing_curated)

    assert registry == {}
    assert len(errors) == 1
    assert errors[0].scope == "curated-file"


def test_unparsable_curated_file_disables_the_whole_registry(tmp_path: Path) -> None:
    raw = _write(tmp_path / "raw.toml", _GOOD_RAW_DUMP)
    curated = _write(tmp_path / "curated.toml", "this is not [valid toml")

    registry, errors = load_registry(raw, curated)

    assert registry == {}
    assert len(errors) == 1
    assert errors[0].scope == "curated-file"


# --- round-trip against the frozen fixture files --------------------------


def test_round_trip_against_the_fixture_registry() -> None:
    registry, errors = load_registry(_DEFAULT_RAW_DUMP_PATH, _DEFAULT_CURATED_PATH)

    assert errors == []
    expected = {
        "missile_power": (6, 3028, 773),
        "cplr_distr": (16, 3015, 761),
        "sight_power": (7, 3001, 885),
        "scho_pwr_b1": (6, 3030, 955),
        "observ": (7, 3002, 886),
        "weapon_safety": (6, 3020, 673),
        "rwr_signal": (67, 3002, 365),
        "sight_grid_brightness": (16, 3010, 567),
        "intercom_1": (55, 3018, 376),
        "intercom_2": (55, 3017, 377),
    }
    assert set(registry) == set(expected)
    for name, (device, cmd, arg) in expected.items():
        assert (registry[name].device, registry[name].cmd, registry[name].arg) == (
            device,
            cmd,
            arg,
        )
    assert registry["cplr_distr"].unverified is True
    assert registry["missile_power"].unverified is False
    assert registry["weapon_safety"].values == {"armed": 1.0, "safe": 0.0}


# --- aircraft_dir_name / load_registries_by_aircraft (R13) ------------------


def test_aircraft_dir_name_lower_cases_only() -> None:
    assert aircraft_dir_name("Mi-24P") == "mi-24p"
    assert aircraft_dir_name("MI-24P") == "mi-24p"
    assert aircraft_dir_name("mi-24p") == "mi-24p"


def test_load_registries_by_aircraft_discovers_the_mi24p_directory() -> None:
    by_aircraft = load_registries_by_aircraft(_FIXTURE_CONFIG_DIR)

    assert set(by_aircraft) == {"mi-24p"}
    registry, errors = by_aircraft["mi-24p"]
    assert errors == []
    assert set(registry) == {
        "missile_power",
        "cplr_distr",
        "sight_power",
        "scho_pwr_b1",
        "observ",
        "weapon_safety",
        "rwr_signal",
        "sight_grid_brightness",
        "intercom_1",
        "intercom_2",
    }


def test_load_registries_by_aircraft_isolates_a_bad_aircraft_directory(
    tmp_path: Path,
) -> None:
    """A bad registry under one aircraft directory must not affect a
    good registry under a second one (R13: "each aircraft directory is
    independent")."""
    config_dir = tmp_path / "rules"
    raw_dump_dir = tmp_path / "raw"
    raw_dump_dir.mkdir()
    config_dir.mkdir()

    good_dir = config_dir / "good-aircraft"
    good_dir.mkdir()
    _write(good_dir / "effectors.toml", _GOOD_CURATED)
    _write(raw_dump_dir / "good-aircraft.toml", _GOOD_RAW_DUMP)

    bad_dir = config_dir / "bad-aircraft"
    bad_dir.mkdir()
    _write(bad_dir / "effectors.toml", "this is not [valid toml")
    _write(raw_dump_dir / "bad-aircraft.toml", _GOOD_RAW_DUMP)

    helpers_dir = config_dir / "helpers"
    helpers_dir.mkdir()
    _write(helpers_dir / "example.lua", "return {}")

    incomplete_dir = config_dir / "incomplete-aircraft"
    incomplete_dir.mkdir()
    _write(incomplete_dir / "polled.toml", "")
    _write(raw_dump_dir / "incomplete-aircraft.toml", _GOOD_RAW_DUMP)

    by_aircraft = load_registries_by_aircraft(config_dir, raw_dump_dir)

    assert set(by_aircraft) == {"good-aircraft", "bad-aircraft", "incomplete-aircraft"}
    assert by_aircraft["incomplete-aircraft"][0] == {}
    assert [error.scope for error in by_aircraft["incomplete-aircraft"][1]] == [
        "curated-file"
    ]
    good_registry, good_errors = by_aircraft["good-aircraft"]
    assert good_errors == []
    assert set(good_registry) == {"missile_power", "observ", "weapon_safety"}
    bad_registry, bad_errors = by_aircraft["bad-aircraft"]
    assert bad_registry == {}
    assert len(bad_errors) == 1
    assert bad_errors[0].scope == "curated-file"


def test_load_registries_by_aircraft_missing_config_dir_is_empty(
    tmp_path: Path,
) -> None:
    by_aircraft = load_registries_by_aircraft(
        tmp_path / "does-not-exist", tmp_path / "raw"
    )
    assert by_aircraft == {}
