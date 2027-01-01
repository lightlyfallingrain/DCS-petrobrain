"""The player aircraft's body-layer configuration (BL-18,
`plans/bl-18-aircraft-gating/plan.md`): which crew equipment the aircraft
carries, loaded from `config/rules/<aircraft-dir>/aircraft.toml` and
latched once per mission from the ownship line's DCS type name.

An aircraft without an `aircraft.toml` is a valid, known state, not an
error: no equipment (naked eye and binoculars only). A file that exists
but is malformed is a config error: logged loud, and the aircraft is then
treated as having no equipment rather than guessed at.

The `equipment` list must equal the Lua profile's
(`aircraft-layer/dcs-export/Petrobrain/profiles/<dir>.lua`); a parity test
holds the two equal."""

from __future__ import annotations

import logging
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from belief.effector_registry import aircraft_dir_name, aircraft_key
from rules import RULES_CONFIG_DIR

logger = logging.getLogger(__name__)

#: Equipment flags an aircraft may declare. Everything aircraft-bound
#: that is not one of these is present exactly when its mapping is.
EQUIPMENT_9K113: Final[str] = "9k113"
EQUIPMENT_AI_PILOT_WHEEL: Final[str] = "ai_pilot_wheel"
EQUIPMENT_FLIGHT_MODE1: Final[str] = "flight_mode1"
EQUIPMENT_FLAGS: Final[frozenset[str]] = frozenset(
    {EQUIPMENT_9K113, EQUIPMENT_AI_PILOT_WHEEL, EQUIPMENT_FLIGHT_MODE1}
)

#: DCS type names reach a file path; only plain identifier characters pass
#: (same rule as the Lua side's `aircraft.lua`).
_TYPE_NAME_RE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]+")

AIRCRAFT_FILE_NAME: Final[str] = "aircraft.toml"


@dataclass(frozen=True, slots=True)
class AircraftConfig:
    """One aircraft type's body-layer facts. `type_name` is DCS's own
    (`LoGetSelfData().Name`)."""

    type_name: str
    equipment: frozenset[str] = frozenset()

    def has(self, flag: str) -> bool:
        return flag in self.equipment


def load_aircraft_config(
    type_name: str, config_dir: Path = RULES_CONFIG_DIR
) -> AircraftConfig:
    """The configuration for `type_name`; never raises. No file: no
    equipment. A malformed file: logged as an error, no equipment."""
    bare = AircraftConfig(type_name=type_name)
    if not _TYPE_NAME_RE.fullmatch(type_name):
        logger.error(
            "aircraft config: type name %r is not a plain identifier; no equipment",
            type_name,
        )
        return bare
    path = config_dir / aircraft_dir_name(type_name) / AIRCRAFT_FILE_NAME
    if not path.is_file():
        logger.info(
            "aircraft config: no %s for %s -- naked eye and binoculars only",
            AIRCRAFT_FILE_NAME,
            type_name,
        )
        return bare
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        logger.error("aircraft config: %s unreadable (%s); no equipment", path, exc)
        return bare
    declared = data.get("type")
    key = aircraft_key(type_name)
    if declared != key:
        logger.error(
            "aircraft config: %s declares type %r, expected %r; no equipment",
            path,
            declared,
            key,
        )
        return bare
    raw_equipment = data.get("equipment", [])
    if not isinstance(raw_equipment, list) or not all(
        isinstance(flag, str) for flag in raw_equipment
    ):
        logger.error(
            "aircraft config: %s 'equipment' must be a list of strings; no equipment",
            path,
        )
        return bare
    unknown = sorted(set(raw_equipment) - EQUIPMENT_FLAGS)
    if unknown:
        logger.error(
            "aircraft config: %s names unknown equipment %s (known: %s); no equipment",
            path,
            unknown,
            sorted(EQUIPMENT_FLAGS),
        )
        return bare
    return AircraftConfig(type_name=type_name, equipment=frozenset(raw_equipment))


def _declared_type(aircraft_dir: Path) -> str | None:
    """The type `aircraft_dir`'s `aircraft.toml` declares, if it is the one
    that directory is named for; `None` otherwise or without one."""
    path = aircraft_dir / AIRCRAFT_FILE_NAME
    try:
        declared = tomllib.loads(path.read_text(encoding="utf-8")).get("type")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    if not isinstance(declared, str) or declared.lower() != aircraft_dir.name:
        return None
    return declared


def equipment_in_dir(aircraft_dir: Path) -> frozenset[str]:
    """The equipment of the aircraft whose config directory is
    `aircraft_dir` (`config/rules/<dir>/`), read from its
    `aircraft.toml`'s own `type`; empty without one."""
    declared = _declared_type(aircraft_dir)
    if declared is None:
        return frozenset()
    return load_aircraft_config(declared, aircraft_dir.parent).equipment


def known_aircraft_types(config_dir: Path = RULES_CONFIG_DIR) -> frozenset[str]:
    """Every aircraft with a configuration directory, by its key
    (`aircraft_key`): the names a rule's `aircraft` option may use."""
    if not config_dir.is_dir():
        return frozenset()
    return frozenset(
        declared
        for child in config_dir.iterdir()
        if child.is_dir() and (declared := _declared_type(child)) is not None
    )
