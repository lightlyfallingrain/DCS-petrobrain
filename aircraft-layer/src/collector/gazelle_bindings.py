"""Read saved SA342 joystick assignments as a bounded Lua data format."""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from os import scandir
from pathlib import Path
from typing import Literal, TypeAlias

logger = logging.getLogger(__name__)

Channel = Literal["ics", "radio"]
Seat = Literal[0, 1]
LuaValue: TypeAlias = "str | bool | None | dict[str | int, LuaValue]"

SEAT_PROFILES = ("SA342 Pilot", "SA342 Copilot")
_MAX_BYTES = 512 * 1024
_MAX_ENTRIES = 256
_FILE = re.compile(
    r"(?P<label>[^{}]+) \{[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}\}\.diff\.lua",
    re.IGNORECASE | re.ASCII,
)
_PROFILE = re.compile(r"DCS(?:\.[A-Za-z0-9_-]{1,48})?", re.IGNORECASE | re.ASCII)
_TOKEN = re.compile(
    r"""\s*(?:(--[^\r\n]*)|("(?:[^"\\\r\n]|\\[^\r\n])*"|'(?:[^'\\\r\n]|\\[^\r\n])*')"""
    r"|([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
    r"|([A-Za-z_]\w*|[{}\[\]=,;]))",
    re.ASCII,
)
_IDS: dict[str, Channel] = {"1757": "ics", "1731": "radio"}
_NAMES: dict[str, Channel] = {
    "SA342 Intercom1 PTT (VOIP Intercom)": "ics",
    "SA342 Main PTT (VOIP)": "radio",
}
_BUTTON = re.compile(r"JOY_BTN([1-9]|[12][0-9]|3[012])")


@dataclass(frozen=True)
class SavedButton:
    label: str
    button: int
    channel: Channel


class _LuaData:
    """Only literals and tables in DCS's `local diff = {...}; return diff`."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.index = 0
        self.token = ""
        self._advance()

    def _advance(self) -> None:
        while self.index < len(self.source):
            match = _TOKEN.match(self.source, self.index)
            if match is None:
                if self.source[self.index :].isspace():
                    break
                raise ValueError("unexpected Lua input")
            self.index = match.end()
            if match[1] is None:
                self.token = match[0].lstrip()
                return
        self.token = ""

    def _take(self, expected: str) -> None:
        if self.token != expected:
            raise ValueError(f"expected {expected!r} in saved profile")
        self._advance()

    def _string(self) -> str:
        value = self.token
        if not value.startswith(('"', "'")):
            raise ValueError("expected Lua string")
        self._advance()
        return re.sub(r"""\\(["'\\])""", r"\1", value[1:-1])

    def _table(self, depth: int) -> dict[str | int, LuaValue]:
        if depth > 12:
            raise ValueError("Lua table nesting limit exceeded")
        self._take("{")
        result: dict[str | int, LuaValue] = {}
        while self.token != "}":
            self._take("[")
            key: str | int
            if self.token.isascii() and self.token.isdecimal() and len(self.token) <= 9:
                key = int(self.token)
                self._advance()
            else:
                key = self._string()
            self._take("]")
            self._take("=")
            if key in result:
                raise ValueError("duplicate key in saved profile")
            if self.token == "{":
                value: LuaValue = self._table(depth + 1)
            elif self.token.startswith(('"', "'")):
                value = self._string()
            elif self.token in {"true", "false", "nil"} or (
                self.token and self.token[0] in "0123456789.+-"
            ):
                value = {"true": True, "false": False}.get(self.token)
                self._advance()
            else:
                raise ValueError("expected a Lua data literal")
            result[key] = value
            if self.token in {",", ";"}:
                self._advance()
            elif self.token != "}":
                raise ValueError("missing Lua table separator")
        self._take("}")
        return result

    def read(self) -> dict[str | int, LuaValue]:
        for token in ("local", "diff", "="):
            self._take(token)
        result = self._table(0)
        if self.token == ";":
            self._advance()
        self._take("return")
        self._take("diff")
        if self.token == ";":
            self._advance()
        self._take("")
        return result


def _combos(value: LuaValue) -> list[tuple[int, bool]]:
    if not isinstance(value, dict):
        return []
    buttons = []
    for index, combo in value.items():
        if isinstance(index, int) and isinstance(combo, dict):
            key = combo.get("key")
            match = _BUTTON.fullmatch(key) if isinstance(key, str) else None
            if match is not None:
                reformers = combo.get("reformers")
                plain = "reformers" not in combo or (
                    isinstance(reformers, dict) and not reformers
                )
                buttons.append((int(match[1]), plain))
    return buttons


def parse_buttons(source: str) -> dict[int, Channel]:
    diffs = _LuaData(source).read().get("keyDiffs")
    if not isinstance(diffs, dict):
        return {}
    added: dict[int, set[Channel]] = {}
    removed: set[tuple[int, Channel]] = set()
    blocked = set()
    for signature, diff in diffs.items():
        if not isinstance(signature, str) or not isinstance(diff, dict):
            continue
        command = re.match(r"d([0-9]+)", signature)
        by_id = _IDS.get(command[1]) if command else None
        if command is not None and by_id is None:
            continue
        name = diff.get("name")
        by_name = _NAMES.get(name) if isinstance(name, str) else None
        channel = by_id or by_name
        if channel is None:
            continue
        for button, plain in _combos(diff.get("added")):
            if not plain or (by_id and by_name and by_id != by_name):
                blocked.add(button)
            else:
                added.setdefault(button, set()).add(channel)
        for button, plain in _combos(diff.get("removed")):
            if plain:
                removed.add((button, channel))
    result = {}
    for button, candidates in added.items():
        channels = candidates - {
            channel for channel in candidates if (button, channel) in removed
        }
        if button not in blocked and len(channels) == 1:
            result[button] = channels.pop()
    return result


def valid_profile(value: object) -> bool:
    return isinstance(value, str) and _PROFILE.fullmatch(value) is not None


def load_buttons(root: Path, seat: Seat) -> tuple[SavedButton, ...]:
    """Resolve one fixed seat directory below the selected Saved Games root."""
    try:
        root = root.resolve(strict=True)
        directory = (
            root / "Config" / "Input" / SEAT_PROFILES[seat] / "joystick"
        ).resolve(strict=True)
        if not directory.is_relative_to(root):
            return ()
        with scandir(directory) as entries:
            files = [
                directory / entry.name for entry in islice(entries, _MAX_ENTRIES + 1)
            ]
    except (OSError, RuntimeError):
        return ()
    if len(files) > _MAX_ENTRIES:
        logger.warning("Too many entries in the Gazelle joystick profile")
        return ()
    instances = [
        (path, match["label"].strip().casefold())
        for path in files
        if (match := _FILE.fullmatch(path.name)) is not None
    ]
    label_counts = Counter(label for _, label in instances)
    buttons = []
    for path, label in instances:
        if not label or label_counts[label] != 1:
            continue
        try:
            path = path.resolve(strict=True)
            if not path.is_relative_to(directory) or not path.is_file():
                continue
            with path.open("rb") as profile:
                data = profile.read(_MAX_BYTES + 1)
            if len(data) > _MAX_BYTES:
                raise ValueError("saved profile size limit exceeded")
            for button, channel in parse_buttons(data.decode("utf-8-sig")).items():
                buttons.append(SavedButton(label, button, channel))
        except (OSError, RuntimeError, ValueError):
            logger.warning("Ignoring an unreadable Gazelle joystick binding file")
    return tuple(buttons)
