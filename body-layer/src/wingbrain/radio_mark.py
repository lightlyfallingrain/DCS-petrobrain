"""A mission mark communicated as a three-digit snail cell."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from belief.voice_repair import phonetic_letter
from dcs_coords.snail import parse_snail

MarkAddressee = int | Literal["flight"]

MARK_INDEX_MAX = 9999
_CELL = re.compile(
    r"(?:[1-9]|[1-5][0-9]|60)[C-HJ-NP-X] [A-HJ-NP-Z]{2} [1-9]-[1-9]-[1-9]"
)


@dataclass(frozen=True)
class MarkReport:
    index: int
    snail: str
    addressee: MarkAddressee

    def wire(self) -> dict[str, object]:
        return {
            "kind": "mark",
            "index": self.index,
            "snail": self.snail,
            "addressee": self.addressee,
        }

    @classmethod
    def from_wire(cls, data: dict[str, object]) -> MarkReport | None:
        if data.keys() != {"kind", "index", "snail", "addressee"}:
            return None
        index, snail, recipient = data["index"], data["snail"], data["addressee"]
        if (
            data["kind"] != "mark"
            or type(index) is not int
            or not 1 <= index <= MARK_INDEX_MAX
            or not isinstance(snail, str)
            or len(snail) > 12
            or _CELL.fullmatch(snail) is None
        ):
            return None
        if type(recipient) is str and recipient == "flight":
            return cls(index, snail, "flight")
        if type(recipient) is int and 1 <= recipient <= 16:
            return cls(index, snail, recipient)
        return None


def mark_grid_words(snail: str) -> str | None:
    if len(snail) > 12 or _CELL.fullmatch(snail) is None:
        return None
    _, square, digits = parse_snail(snail)
    return " ".join(
        [phonetic_letter(letter).capitalize() for letter in square]
        + [str(digit) for digit in digits]
    )
