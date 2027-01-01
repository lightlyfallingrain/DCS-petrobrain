"""The closed payload carried by WB-B12 over addressed radio."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

FLARE_COLORS: Final = ("red", "green", "yellow", "white")
RECOVERY_KIND: Final = "wingman_recovery"
COCKPIT_RECOVERY_TRIGGER: Final = "cockpit-recovery-request"
_POSITION = frozenset({"position", "rendezvous", "recall"})
_REQUESTS = frozenset({"request_position", "request_flare"})
_WINGMAN_RECOVERY = frozenset({"position", "flare", "copy"})


@dataclass(frozen=True)
class RecoveryMessage:
    code: str
    recipient: int | str
    request: int = 0
    x: int | None = None
    z: int | None = None
    color: str | None = None
    cockpit: bool = False

    def wire(self) -> dict[str, object]:
        result: dict[str, object] = {
            "kind": RECOVERY_KIND,
            "code": self.code,
            "recipient": self.recipient,
            "request": self.request,
        }
        if self.x is not None and self.z is not None:
            result.update(x=self.x, z=self.z)
        if self.color is not None:
            result["color"] = self.color
        if self.cockpit:
            result["cockpit"] = True
        return result

    @classmethod
    def from_wire(
        cls, data: Mapping[str, object], sender: str
    ) -> RecoveryMessage | None:
        code = data.get("code")
        recipient = data.get("recipient")
        request = data.get("request")
        cockpit = data.get("cockpit") is True
        if (
            data.get("kind") != RECOVERY_KIND
            or not isinstance(code, str)
            or not (
                (type(recipient) is int and 1 <= recipient <= 16)
                or recipient == "flight"
            )
            or type(request) is not int
            or not 0 <= request <= 2**53 - 1
        ):
            return None
        assert isinstance(recipient, (int, str))
        expected = {"kind", "code", "recipient", "request"}
        if code in _POSITION:
            expected.update(("x", "z"))
        if code == "flare":
            expected.add("color")
        if cockpit:
            expected.add("cockpit")
        if data.keys() != expected:
            return None
        x, z, color = data.get("x"), data.get("z"), data.get("color")
        if code in _POSITION and not (
            type(x) is int and type(z) is int and max(abs(x), abs(z)) <= 2_000_000
        ):
            return None
        if code == "flare" and color not in FLARE_COLORS:
            return None
        if sender == "player":
            if code not in {"rendezvous", "recall"} or request or cockpit:
                return None
        elif sender == "petrovich":
            if (
                type(recipient) is not int
                or code not in {"position", "flare"}
                or not request
                or cockpit
            ):
                return None
        elif code == "recall":
            if (
                not sender.startswith("wingman-")
                or type(recipient) is not int
                or request
                or cockpit
            ):
                return None
        elif (
            not sender.startswith("wingman-")
            or type(recipient) is not int
            or code not in _REQUESTS | _WINGMAN_RECOVERY
            or not request
            or (cockpit and code not in _REQUESTS | {"copy"})
        ):
            return None
        return cls(
            code,
            recipient,
            request,
            x if type(x) is int else None,
            z if type(z) is int else None,
            color if isinstance(color, str) else None,
            cockpit,
        )
