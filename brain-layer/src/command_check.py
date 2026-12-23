"""Checks a `FINAL command` against the catalogue body sent this turn, so
the model can correct a wrong parameter once before body sees it
(`plans/brain-tool-calls/plan.md` D5). DCS World video game add-on;
nothing here touches real hardware.

Body re-validates every command against the rules in force
(`belief.brain_reply._validate_turn_command`); this check only spares a
round trip, it is not the trust boundary. Pure, never raises."""

from __future__ import annotations

from typing import Any


def _accepts(param: dict[str, Any], value: object) -> bool:
    choices = param.get("choices")
    if param.get("type") == "int":
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        if isinstance(choices, list) and choices:
            return value in choices
        low, high = param.get("min"), param.get("max")
        return isinstance(low, int) and isinstance(high, int) and low <= value <= high
    return isinstance(value, str) and isinstance(choices, list) and value in choices


def command_error(
    final: dict[str, Any], commands: tuple[dict[str, Any], ...]
) -> str | None:
    """Why `final` (a `final_reply.final_to_dict` `command` dict) is not a
    valid command, or `None`. An unknown rule id is not an error here: it
    means "not a command I may run", which body answers itself."""
    by_rule = {str(c.get("rule")): c for c in commands if isinstance(c, dict)}
    command = by_rule.get(str(final.get("token")))
    if command is None:
        return None
    params = {
        str(p.get("name")): p
        for p in command.get("params") or []
        if isinstance(p, dict)
    }
    slots = final.get("slots") or {}
    if not isinstance(slots, dict):
        return "parameters must be a JSON object"
    for name, value in slots.items():
        param = params.get(name)
        if param is None:
            return f"{command['rule']} has no parameter {name!r}"
        if not _accepts(param, value):
            return f"{name}: {value!r} is not an allowed value"
    if sum(name in slots for name in ("clock", "sector", "relative")) > 1:
        return "give only one of clock, sector, relative"
    has_target = final.get("target") is not None
    if has_target and not command.get("target"):
        return f"{command['rule']} takes no target"
    if has_target and ("descriptor" in slots or "clock" in slots):
        return "the target already names the contact: call again with target only, no descriptor or clock"
    missing = [
        name for name, p in params.items() if p.get("required") and name not in slots
    ]
    if missing:
        return f"{command['rule']} needs {', '.join(missing)}"
    return None


__all__ = ["command_error"]
