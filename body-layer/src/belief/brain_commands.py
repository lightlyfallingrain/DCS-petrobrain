"""The commands the brain may give: the loaded Lua speech rules, by rule id
and typed parameters (`plans/brain-tool-calls/plan.md` D1-D5). DCS World
video game add-on; Petrovich is a simulated crew member, nothing here
touches real hardware.

**Rule id + parameters, never wording.** Speech patterns change; the rule
id and the slot fields its Lua handler reads (`s.clock`, `s.index`, ...)
are the contract. A brain command runs through `CrewConsole.handle_command`
exactly like a voice match, so it gets the voice path's readback, task,
marker and cancel behaviour.

**The catalogue is derived from the rule set in force.** A rule is offered
when its category is `BRAIN_RULE_CATEGORY` and its id is not in
`BRAIN_FIXED_ONLY_RULE_IDS`. Its parameters come from the slot types its
patterns declare: a filter type expands to the fields its handler reads
(`FILTER_SLOT_FIELDS`), any other slot is one field named after the slot.
Value domains are body's own (the caller passes them as `fields`, built
from the tables that already validate voice slots). A slot type this
module does not know means the rule is not offered, and the build says
why, so a new rule with a new slot type is noticed, never guessed at.

**`referent` is never a model parameter.** A rule whose filters accept
"it/that" takes a `target` (a contact ref the brain resolved through a
tool); the console plants it as the referent and sets `referent`, the
same mechanism "follow it" uses."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal

#: Only rules of this gate category reach the brain: flight and handover
#: commands are fixed-phrase only (A8).
BRAIN_RULE_CATEGORY: Final[str] = "always"

#: Fixed-phrase only (U2, user 2026-11-01; `launch`, `fence_in`/`fence_out`
#: 2026-12-22): weapons, the sight and the pilot's own fence calls. Asked
#: for through the brain, the answer is "Unable, fixed command only."
BRAIN_FIXED_ONLY_RULE_IDS: Final[frozenset[str]] = frozenset(
    {
        "engage",
        "disengage",
        "weapons_armed",
        "weapons_safe",
        "observ_on",
        "observ_off",
        "point",
        "launch",
        "fence_in",
        "fence_out",
    }
)

#: Filter slot types -> the fields their Lua handler reads, each with
#: whether the rule needs it. `referent`, `boresight`, `mark`,
#: `mark_sector` and `unheard` are left out: `referent` comes from
#: `target`, the rest are voice-only refinements.
FILTER_SLOT_FIELDS: Final[dict[str, tuple[tuple[str, bool], ...]]] = {
    "report_filters": (
        ("descriptor", False),
        ("clock", False),
        ("sector", False),
        ("relative", False),
        ("band", False),
    ),
    "follow_filters": (("descriptor", False), ("clock", False), ("range_km", False)),
    "watch_filters": (("descriptor", False), ("clock", False), ("range_km", False)),
    "target_filters": (
        ("descriptor", False),
        ("clock", False),
        ("sector", False),
        ("relative", False),
        ("band", False),
        ("range_km", False),
    ),
    # Voice reads descriptor/clock here only to narrow a heard "it/that"
    # (`s.referent`); without one the handler uses the attack target. The
    # brain names the contact with `target`, so it gets no fields.
    "referent_filters": (),
    "identification_filters": (
        ("identification", True),
        ("descriptor", False),
        ("clock", False),
    ),
    "step_filters": (("direction", True), ("count", False)),
}

#: Filter types whose handler resolves "it/that" -- the rule takes `target`.
REFERENT_FILTER_TYPES: Final[frozenset[str]] = frozenset(
    {
        "follow_filters",
        "watch_filters",
        "target_filters",
        "referent_filters",
        "identification_filters",
    }
)

#: Single-value slot types -> the field's integer bounds and meaning. The
#: field takes the slot's own name (`<index:quantity>` -> `index`).
PLAIN_SLOT_TYPES: Final[dict[str, tuple[int, int, str]]] = {
    "quantity": (0, 9999, "a whole number"),
    "distance": (1, 50000, "metres"),
    "bearing": (0, 359, "compass degrees"),
    "heading": (0, 359, "compass degrees"),
    "group_option": (1, 9, "the offered group number"),
}

#: Slot types never given to the brain: a rule using one is not offered.
NOT_FOR_BRAIN_SLOT_TYPES: Final[frozenset[str]] = frozenset(
    {"IRSA", "callsign", "mark_recipient", "snail_digits"}
)

#: At most one of these per command: the filters accept a single "where"
#: (rules README, "Slot types").
EXCLUSIVE_WHERE_FIELDS: Final[tuple[str, ...]] = ("clock", "sector", "relative")

#: Bounds on what the model may send -- far above any real command.
MAX_PARAMS: Final[int] = 8
MAX_WORD_LEN: Final[int] = 32

_SLOT_RE = re.compile(r"<(\w+):([^>]+)>")


@dataclass(frozen=True, slots=True)
class BrainParam:
    """One parameter. `kind="int"` takes `choices` when set, else
    `lo..hi`; `kind="word"` takes one of `choices`."""

    name: str
    kind: Literal["int", "word"]
    meaning: str
    choices: tuple[int | str, ...] = ()
    lo: int = 0
    hi: int = 0
    required: bool = False

    def accepts(self, value: object) -> bool:
        if self.kind == "int":
            if not isinstance(value, int) or isinstance(value, bool):
                return False
            if self.choices:
                return value in self.choices
            return self.lo <= value <= self.hi
        return isinstance(value, str) and value in self.choices

    def to_wire(self) -> dict[str, object]:
        row: dict[str, object] = {
            "name": self.name,
            "type": self.kind,
            "required": self.required,
            "meaning": self.meaning,
        }
        if self.choices:
            row["choices"] = list(self.choices)
        else:
            row["min"] = self.lo
            row["max"] = self.hi
        return row


@dataclass(frozen=True, slots=True)
class BrainRuleCommand:
    """One offered rule. `example` is the rule's first pattern -- a hint
    for the model, never matched against."""

    rule_id: str
    params: tuple[BrainParam, ...]
    takes_target: bool
    example: str

    def to_wire(self) -> dict[str, object]:
        return {
            "rule": self.rule_id,
            "params": [param.to_wire() for param in self.params],
            "target": self.takes_target,
            "example": self.example,
        }


@dataclass(frozen=True, slots=True)
class BrainCatalogue:
    """The offered rules by id, plus every eligible rule left out and why."""

    commands: Mapping[str, BrainRuleCommand]
    skipped: tuple[tuple[str, str], ...] = ()

    def to_wire(self) -> tuple[dict[str, object], ...]:
        return tuple(
            self.commands[rule_id].to_wire() for rule_id in sorted(self.commands)
        )


EMPTY_CATALOGUE: Final[BrainCatalogue] = BrainCatalogue(commands={})


def _declared_slots(pattern: str) -> list[tuple[str, str, bool]]:
    """`(slot name, slot type, optional)` for each `<name:type>` in one
    pattern; optional when inside `[...]`."""
    slots: list[tuple[str, str, bool]] = []
    depth = 0
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth = max(0, depth - 1)
        elif char == "<":
            match = _SLOT_RE.match(pattern, index)
            if match:
                slots.append((match.group(1), match.group(2), depth > 0))
                index = match.end()
                continue
        index += 1
    return slots


def _rule_command(
    rule_id: str, patterns: tuple[str, ...], fields: Mapping[str, BrainParam]
) -> BrainRuleCommand | str:
    """The rule as a brain command, or why it cannot be one."""
    per_pattern = [_declared_slots(pattern) for pattern in patterns]
    params: dict[str, BrainParam] = {}
    required_in: dict[str, int] = {}
    takes_target = False
    for declared in per_pattern:
        seen_required: set[str] = set()
        for slot_name, slot_type, optional in declared:
            if slot_type in NOT_FOR_BRAIN_SLOT_TYPES:
                return f"slot type {slot_type!r} is not for the brain"
            if slot_type in FILTER_SLOT_FIELDS:
                takes_target = takes_target or slot_type in REFERENT_FILTER_TYPES
                for field_name, field_required in FILTER_SLOT_FIELDS[slot_type]:
                    base = fields.get(field_name)
                    if base is None:
                        return f"no schema for field {field_name!r}"
                    current = params.get(field_name, base)
                    params[field_name] = replace(
                        current, required=current.required or field_required
                    )
                continue
            if "|" in slot_type:
                param = BrainParam(
                    name=slot_name,
                    kind="word",
                    meaning="one of the listed words",
                    choices=tuple(slot_type.split("|")),
                )
            elif slot_type in PLAIN_SLOT_TYPES:
                lo, hi, meaning = PLAIN_SLOT_TYPES[slot_type]
                param = BrainParam(
                    name=slot_name, kind="int", meaning=meaning, lo=lo, hi=hi
                )
            else:
                return f"unknown slot type {slot_type!r}"
            params.setdefault(slot_name, param)
            if not optional:
                seen_required.add(slot_name)
        for name in seen_required:
            required_in[name] = required_in.get(name, 0) + 1
    for name, count in required_in.items():
        if count == len(per_pattern):
            params[name] = replace(params[name], required=True)
    return BrainRuleCommand(
        rule_id=rule_id,
        params=tuple(params.values()),
        takes_target=takes_target,
        example=patterns[0] if patterns else rule_id,
    )


def build_catalogue(
    rules: Iterable[tuple[str, tuple[str, ...], str]],
    fields: Mapping[str, BrainParam],
) -> BrainCatalogue:
    """`rules` is `(id, patterns, category)` for every enabled rule."""
    commands: dict[str, BrainRuleCommand] = {}
    skipped: list[tuple[str, str]] = []
    for rule_id, patterns, category in rules:
        if category != BRAIN_RULE_CATEGORY or rule_id in BRAIN_FIXED_ONLY_RULE_IDS:
            continue
        command = _rule_command(rule_id, patterns, fields)
        if isinstance(command, str):
            skipped.append((rule_id, command))
        else:
            commands[rule_id] = command
    return BrainCatalogue(commands=commands, skipped=tuple(sorted(skipped)))


def command_slots(
    command: BrainRuleCommand, params: Mapping[str, object], has_target: bool
) -> dict[str, int | str] | str:
    """The slots `handle_command` receives for this command, or why the
    model's parameters are not acceptable. A `target` sets `referent` and
    may not be combined with `descriptor`/`clock` (the ref already says
    which contact)."""
    if len(params) > MAX_PARAMS:
        return "too many parameters"
    by_name = {param.name: param for param in command.params}
    slots: dict[str, int | str] = {}
    for name, value in params.items():
        param = by_name.get(name)
        if param is None:
            return f"{command.rule_id} has no parameter {name!r}"
        if isinstance(value, str) and len(value) > MAX_WORD_LEN:
            return f"{name}: too long"
        if not param.accepts(value):
            return f"{name}: {value!r} is not allowed"
        assert isinstance(value, (int, str))
        slots[name] = value
    if sum(name in slots for name in EXCLUSIVE_WHERE_FIELDS) > 1:
        return "give only one of clock, sector, relative"
    if has_target:
        if not command.takes_target:
            return f"{command.rule_id} takes no target"
        if "descriptor" in slots or "clock" in slots:
            return "give a target or descriptor/clock, not both"
        slots["referent"] = True
    missing = [
        param.name
        for param in command.params
        if param.required and param.name not in slots
    ]
    if missing:
        return f"{command.rule_id} needs {', '.join(missing)}"
    return slots


__all__ = [
    "BRAIN_FIXED_ONLY_RULE_IDS",
    "BRAIN_RULE_CATEGORY",
    "EMPTY_CATALOGUE",
    "BrainCatalogue",
    "BrainParam",
    "BrainRuleCommand",
    "build_catalogue",
    "command_slots",
]
