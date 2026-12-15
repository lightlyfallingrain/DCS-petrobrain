"""Per-coalition unit-type prior -- `plans/mi-briefing-reading/plan.md`
Stage 3 (U1, answered 2026-12-07 by the user, verbatim: "use the
categories perception already uses").

This is a second, MI-"briefing-reading"-specific author-only-knowledge
**exception**, distinct from both `crew_available.py`'s boundary (MI-1.5)
and the deleted `threat_signals.py`'s own boundary (MI-4, retired by this
plan's Stage 1). It walks **every** group on **every** side, deliberately
past every author-only marker (`hidden`/`hiddenOnPlanner`/`hiddenOnMFD`/
`lateActivation`) -- the one place in this pipeline that does so on
purpose, for every side including the player's own, specifically to
produce a per-coalition *type-category* set for identification (root
`CLAUDE.md`: "an identification prior... telling friend from foe on a
detected contact"). It never emits a position, a count, a name, or
activation timing -- see `CoalitionTypePrior`'s own docstring -- and never
reaches the player-facing brief (`service/briefing_text.py` has no code
path that can read this field).

**Categories are body-layer's own `op_class` vocabulary**
(`perception.object_model.ObjectTypeProfile.op_class`), not the deleted
`threat_signals._UNIT_TYPE_CATEGORY`'s own six-bucket scheme (U1's
originally-recommended `manpad`/`technical`/`aa_light` split is
superseded by the user's answer -- body-layer's table already separates
`OP_ZU23` (towed/emplaced guns) from `OP_SPAAG` (self-propelled) and
buckets MANPAD teams under `OP_INFANTRY`).

**Module independence preserved: mission-interpreter does not import
body-layer** (root `CLAUDE.md`'s rule). `_TYPE_TO_OP_CLASS` is a small,
hand-maintained, deliberately incomplete lookup -- an **exact** `Unit.type`
string match (not body-layer's substring/keyword scan), copied from
`perception.object_model.profile_for`'s own *result* for each unit-type
string actually present in this subproject's two real sample missions
(`mi-24-syria-flaming-aleppo/M04.miz`, `Mi-8MTV2 - Syria - Rescue
Angels.miz`) -- checked directly against both files, 2026-12-07, the same
"every subproject carries its own few lines" posture `miz.mission_key`'s
own copied hex constant already established for a cross-subproject value,
not a second implementation of body-layer's substring-matching algorithm.
An unmapped type (including every aircraft type observed -- body-layer's
own table has no distinct `OP_HELI`/`OP_JET`/... rows yet, so even
Mi-24P/Mi-8/MiG-21 fall through to the default bucket today) resolves to
`DEFAULT_OP_CLASS`, never a new "unknown" bucket invented here -- see
`tests/test_filter_type_prior.py`'s pinning test and this plan's Risks
section.
"""

from __future__ import annotations

from dataclasses import dataclass

from miz.tree import RawMission

#: Copied literally from body-layer's `perception.object_model.
#: DEFAULT_OP_CLASS` -- checked 2026-12-07. Not imported (module
#: independence).
DEFAULT_OP_CLASS = "OP_GROUPSOMETHING"

#: Hand-maintained, deliberately incomplete -- see module docstring. Exact
#: `Unit.type` string -> `op_class`, copied from `profile_for`'s own
#: result for each type actually present in the two real sample missions,
#: checked directly 2026-12-07.
_TYPE_TO_OP_CLASS: dict[str, str] = {
    # Armor (both sample missions)
    "T-55": "OP_ARMORED",
    "T-72B": "OP_ARMORED",
    "BMP-2": "OP_ARMORED",
    "BMD-1": "OP_ARMORED",
    "BTR-80": "OP_ARMORED",
    "BTR-82A": "OP_ARMORED",
    "BRDM-2": "OP_ARMORED",
    "PT_76": "OP_ARMORED",
    "Tigr_233036": "OP_ARMORED",
    # AAA
    "ZSU-23-4 Shilka": "OP_SPAAG",
    "ZU-23 Emplacement": "OP_ZU23",
    "tt_ZU-23": "OP_ZU23",
    "Ural-375 ZU-23 Insurgent": "OP_ZU23",
    # Logistics (DShK/Kord mounted on a technical -> OP_TRUCK, per
    # body-layer's own `profile_for` result for these exact strings)
    "tt_DSHK": "OP_TRUCK",
    "HL_DSHK": "OP_TRUCK",
    "tt_KORD": "OP_TRUCK",
    "HL_KORD": "OP_TRUCK",
    "KAMAZ Truck": "OP_TRUCK",
    # Infantry / MANPAD teams
    "Infantry AK": "OP_INFANTRY",
    "Infantry AK Ins": "OP_INFANTRY",
    "Soldier M4 GRG": "OP_INFANTRY",
    "Soldier RPG": "OP_INFANTRY",
    "Soldier stinger": "OP_INFANTRY",
    # SAM
    "Kub 1S91 str": "OP_MRSAM",
    "Kub 2P25 ln": "OP_MRSAM",
    "snr s-125 tr": "OP_SRSAM",
    "5p73 s-125 ln": "OP_SRSAM",
    "p-19 s-125 sr": "OP_SRSAM",
    # Aircraft -- body-layer's own table has no helicopter/jet-specific
    # `op_class` rows today, so these all fall to the same default bucket
    # body-layer itself would resolve them to; listed explicitly (rather
    # than left to the fallback) so a future table addition on either side
    # is a one-line diff to notice, not a silent re-derivation.
    "Mi-24P": DEFAULT_OP_CLASS,
    "Mi-24V": DEFAULT_OP_CLASS,
    "Mi-8MT": DEFAULT_OP_CLASS,
    "MiG-21Bis": DEFAULT_OP_CLASS,
    "L-39ZA": DEFAULT_OP_CLASS,
    "Su-24MR": DEFAULT_OP_CLASS,
    "Su-25": DEFAULT_OP_CLASS,
    "UAZ-469": DEFAULT_OP_CLASS,
}


#: `plans/mi-brief-prose/plan.md` Stage 2, U1 (answered 2026-12-08:
#: "add `has_manpads` as a small, separate boolean"). Case-insensitive
#: substring match over `Unit.type` -- a second, narrower keyword layer
#: on top of `_TYPE_TO_OP_CLASS`'s own `OP_INFANTRY` bucket (MANPAD teams
#: are already infantry; this only flags *which* infantry carries one),
#: not a new `op_class`. Same deliberately-incomplete-table risk class as
#: `_TYPE_TO_OP_CLASS` itself -- an unmapped MANPAD type contributes
#: nothing (see module Risks).
_MANPAD_TYPE_KEYWORDS: tuple[str, ...] = ("stinger", "manpad")


def _has_manpads(unit_type: str) -> bool:
    lowered = unit_type.lower()
    return any(keyword in lowered for keyword in _MANPAD_TYPE_KEYWORDS)


@dataclass(frozen=True, slots=True)
class CoalitionTypePrior:
    """One coalition side's coarse unit-type set. `categories` is a
    sorted, de-duplicated `tuple[str, ...]` of `op_class` values -- never
    a position, count, name, or activation timing (see module
    docstring). A `tuple`, not a `frozenset`, because every
    `MissionUnderstanding` field must round-trip through
    `dataclasses.asdict()` -> `json.dumps` (`schema.tags.Tagged`'s own
    convention) and a `frozenset` is not JSON-serializable; sorted so
    the set-valued comparison this dataclass represents doesn't also
    depend on insertion order.

    `has_manpads` (Stage 2 above) is `True` iff any unit on this side
    matches `_MANPAD_TYPE_KEYWORDS` -- same no-position/no-count posture,
    read past every author-only marker the same way `categories` is."""

    side: str
    categories: tuple[str, ...]
    has_manpads: bool = False


def derive_type_priors(mission: RawMission) -> tuple[CoalitionTypePrior, ...]:
    """One `CoalitionTypePrior` per coalition in `mission` (whether or not
    it has any groups), walking every group regardless of `hidden`/
    `hidden_on_planner`/`hidden_on_mfd`/`late_activation` -- see module
    docstring for why this is the one deliberate exception to the
    author-only-knowledge boundary."""
    priors: list[CoalitionTypePrior] = []
    for coalition in mission.coalitions:
        categories: set[str] = set()
        has_manpads = False
        for country in coalition.countries:
            for group in country.groups:
                for unit in group.units:
                    categories.add(op_class_for(unit.type))
                    if _has_manpads(unit.type):
                        has_manpads = True
        priors.append(
            CoalitionTypePrior(
                side=coalition.side,
                categories=tuple(sorted(categories)),
                has_manpads=has_manpads,
            )
        )
    return tuple(priors)


def op_class_for(unit_type: str) -> str:
    """`unit_type`'s `op_class` from `_TYPE_TO_OP_CLASS` (exact match),
    `DEFAULT_OP_CLASS` when unmapped. Also read by `service.
    chart_route_sender` for friendly ground labels (MI-B12) -- a pure
    type lookup, carrying none of this module's walk past author-only
    markers."""
    return _TYPE_TO_OP_CLASS.get(unit_type, DEFAULT_OP_CLASS)
