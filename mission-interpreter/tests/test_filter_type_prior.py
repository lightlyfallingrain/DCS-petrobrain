"""Tests for `filter.type_prior.derive_type_priors` -- the per-coalition
identification prior (`plans/mi-briefing-reading/plan.md` Stage 3), the
one deliberate exception to the author-only-knowledge boundary.

Uses hand-built `RawMission`/`Group`/`Unit` dataclasses (mirroring the
deleted `test_filter_threat_signals.py`'s own precedent) rather than the
shared synthetic `.miz` fixture, reproducing Flaming Aleppo's own real
type-overlap table (explore notes, "Second mission: Flaming Aleppo") --
checked directly against that sample mission's real bytes, 2026-12-07
(see `filter/type_prior.py`'s own module docstring).
"""

from __future__ import annotations

from filter.type_prior import DEFAULT_OP_CLASS, CoalitionTypePrior, derive_type_priors
from miz.tree import BriefingText, Coalition, Country, Group, RawMission, Unit

_EMPTY_BRIEFING = BriefingText(
    description_text=None,
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
)


def _unit(unit_id: int, unit_type: str, x: float = 0.0, y: float = 0.0) -> Unit:
    return Unit(
        unit_id=unit_id,
        name=f"Unit{unit_id}",
        type=unit_type,
        x=x,
        y=y,
        skill="Average",
        raw={},
    )


def _group(
    group_id: int,
    name: str,
    unit_types: tuple[str, ...],
    *,
    hidden: bool = False,
    late_activation: bool = False,
) -> Group:
    return Group(
        group_id=group_id,
        name=name,
        category="vehicle",
        hidden=hidden,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=late_activation,
        route=None,
        units=tuple(
            _unit(group_id * 100 + i, t, x=float(group_id), y=float(i))
            for i, t in enumerate(unit_types)
        ),
        raw={},
    )


def _mission(
    own_groups: tuple[Group, ...], enemy_groups: tuple[Group, ...]
) -> RawMission:
    own_country = Country(name="Russia", country_id=1, groups=own_groups)
    enemy_country = Country(name="USA", country_id=2, groups=enemy_groups)
    return RawMission(
        theatre="TestTheatre",
        date={"Year": 2013, "Month": 6, "Day": 5},
        weather={},
        coalitions=(
            Coalition(side="red", countries=(own_country,)),
            Coalition(side="blue", countries=(enemy_country,)),
        ),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={},
    )


def _prior_for(priors: tuple[CoalitionTypePrior, ...], side: str) -> CoalitionTypePrior:
    return next(p for p in priors if p.side == side)


# Flaming Aleppo's own type-overlap table (explore notes), reproduced
# directly as (object_type, expected_op_class, present_on_own, present_on_enemy).
_OVERLAP_TABLE: tuple[tuple[str, str, bool, bool], ...] = (
    ("T-55", "OP_ARMORED", True, True),
    ("BMP-2", "OP_ARMORED", True, True),
    ("tt_ZU-23", "OP_ZU23", False, True),
    ("ZU-23 Emplacement", "OP_ZU23", True, False),
    ("Soldier M4 GRG", "OP_INFANTRY", True, True),
    ("ZSU-23-4 Shilka", "OP_SPAAG", False, True),
    ("BMD-1", "OP_ARMORED", False, True),
    ("tt_DSHK", "OP_TRUCK", False, True),
    ("Soldier stinger", "OP_INFANTRY", False, True),
    ("T-72B", "OP_ARMORED", True, False),
    ("BTR-82A", "OP_ARMORED", True, False),
    ("Tigr_233036", "OP_ARMORED", True, False),
    ("MiG-21Bis", DEFAULT_OP_CLASS, True, False),
    ("Mi-24P", DEFAULT_OP_CLASS, True, False),
    ("Mi-8MT", DEFAULT_OP_CLASS, True, False),
)


def _flaming_aleppo_mission() -> RawMission:
    own_types = tuple(t for t, _, own, _ in _OVERLAP_TABLE if own)
    enemy_types = tuple(t for t, _, _, enemy in _OVERLAP_TABLE if enemy)
    own_group = _group(1, "SG", own_types)
    enemy_group = _group(2, "FSA", enemy_types, hidden=True)
    return _mission((own_group,), (enemy_group,))


def test_overlap_table_reproduced_row_by_row() -> None:
    mission = _flaming_aleppo_mission()

    priors = derive_type_priors(mission)

    own_categories = _prior_for(priors, "red").categories
    enemy_categories = _prior_for(priors, "blue").categories

    for (
        unit_type,
        expected_op_class,
        present_on_own,
        present_on_enemy,
    ) in _OVERLAP_TABLE:
        if present_on_own:
            assert expected_op_class in own_categories, unit_type
        if present_on_enemy:
            assert expected_op_class in enemy_categories, unit_type


def test_hidden_enemy_group_still_contributes_its_type() -> None:
    """The one deliberate exception: `derive_type_priors` reads past
    `hidden` on purpose, for every side."""
    mission = _flaming_aleppo_mission()

    priors = derive_type_priors(mission)

    enemy_categories = _prior_for(priors, "blue").categories
    assert "OP_SPAAG" in enemy_categories  # ZSU-23-4 Shilka, hidden=True


def test_late_activation_group_still_contributes_its_type() -> None:
    late_group = _group(3, "Reserve", ("T-55",), late_activation=True)
    mission = _mission((late_group,), ())

    priors = derive_type_priors(mission)

    assert "OP_ARMORED" in _prior_for(priors, "red").categories


def test_unmapped_unit_type_surfaces_as_default_not_dropped() -> None:
    mystery_group = _group(4, "Mystery", ("SomeUnrecognizedVehicleType",))
    mission = _mission((mystery_group,), ())

    priors = derive_type_priors(mission)

    assert _prior_for(priors, "red").categories == (DEFAULT_OP_CLASS,)


def test_group_with_no_units_contributes_nothing() -> None:
    empty_group = _group(5, "Empty", ())
    mission = _mission((empty_group,), ())

    priors = derive_type_priors(mission)

    assert _prior_for(priors, "red").categories == ()


def test_one_prior_per_coalition_present_even_with_no_groups() -> None:
    mission = _mission((), ())

    priors = derive_type_priors(mission)

    sides = {p.side for p in priors}
    assert sides == {"red", "blue"}


def test_no_threat_signal_shaped_leak_anywhere_in_output() -> None:
    """Re-homed from the deleted `test_filter_threat_signals.py`'s own
    coordinate-leak regression test -- this is now the one module
    touching every group unconditionally. `CoalitionTypePrior` has no
    position/name/count field at all, so this is a structural check that
    nothing on the dataclass could carry one."""
    mission = _flaming_aleppo_mission()

    priors = derive_type_priors(mission)

    serialized = repr(priors)
    assert "SG" not in serialized
    assert "FSA" not in serialized
    for group in mission.coalitions[0].countries[0].groups:
        for unit in group.units:
            assert str(unit.x) not in serialized
            assert str(unit.y) not in serialized


def test_has_manpads_true_when_a_stinger_team_is_present() -> None:
    """`plans/mi-brief-prose/plan.md` Stage 2 -- Flaming Aleppo's enemy
    side carries "Soldier stinger" (`_OVERLAP_TABLE`), hidden; this is the
    one deliberate exception that reads past `hidden` on purpose (see
    `test_hidden_enemy_group_still_contributes_its_type`)."""
    mission = _flaming_aleppo_mission()

    priors = derive_type_priors(mission)

    assert _prior_for(priors, "blue").has_manpads is True


def test_has_manpads_false_when_no_manpad_keyword_matches() -> None:
    mission = _flaming_aleppo_mission()

    priors = derive_type_priors(mission)

    # The own ("red") side's own types (`_OVERLAP_TABLE`, `present_on_own`)
    # never include "Soldier stinger".
    assert _prior_for(priors, "red").has_manpads is False


def test_has_manpads_matches_case_insensitively() -> None:
    group = _group(6, "MANPAD team", ("Infantry MANPAD Team",))
    mission = _mission((group,), ())

    priors = derive_type_priors(mission)

    assert _prior_for(priors, "red").has_manpads is True


#: **The shared anchor, `mission_key`-style (review required fix 1,
#: `plans/mi-briefing-reading/review-stages1-4.md`).** `test_miz_mission_key
#: .py`'s own pin is against one *externally computed* value (a SHA-256
#: over fixture bytes) that both the mission-interpreter and collector
#: sides independently assert against -- a drift in *either* side's
#: implementation changes what it computes and fails that side's own
#: test. This table is the same shape: it was computed once, externally
#: to both implementations, by running body-layer's real `profile_for`
#: against every unit-type string below (checked directly, 2026-12-07 --
#: see `filter/type_prior.py`'s own module docstring) and is now copied
#: verbatim into **both** `test_filter_type_prior.py` (here) and
#: `body-layer/tests/test_object_model_type_prior_pin.py`. Neither
#: subproject imports the other (module independence) -- this test
#: catches a drift in `type_prior.py`'s own `_TYPE_TO_OP_CLASS`; the
#: body-layer test catches a drift in `profile_for`'s real result for
#: these same strings. Keep the two literal tuples identical; a future
#: change to either side's table that isn't mirrored in the other now
#: fails that side's own test, not silently.
_PINNED_TYPE_TO_OP_CLASS: tuple[tuple[str, str], ...] = (
    ("T-55", "OP_ARMORED"),
    ("T-72B", "OP_ARMORED"),
    ("BMP-2", "OP_ARMORED"),
    ("BMD-1", "OP_ARMORED"),
    ("BTR-80", "OP_ARMORED"),
    ("BTR-82A", "OP_ARMORED"),
    ("BRDM-2", "OP_ARMORED"),
    ("PT_76", "OP_ARMORED"),
    ("Tigr_233036", "OP_ARMORED"),
    ("ZSU-23-4 Shilka", "OP_SPAAG"),
    ("ZU-23 Emplacement", "OP_ZU23"),
    ("tt_ZU-23", "OP_ZU23"),
    ("Ural-375 ZU-23 Insurgent", "OP_ZU23"),
    ("tt_DSHK", "OP_TRUCK"),
    ("HL_DSHK", "OP_TRUCK"),
    ("tt_KORD", "OP_TRUCK"),
    ("HL_KORD", "OP_TRUCK"),
    ("KAMAZ Truck", "OP_TRUCK"),
    ("Infantry AK", "OP_INFANTRY"),
    ("Infantry AK Ins", "OP_INFANTRY"),
    ("Soldier M4 GRG", "OP_INFANTRY"),
    ("Soldier RPG", "OP_INFANTRY"),
    ("Soldier stinger", "OP_INFANTRY"),
    ("Kub 1S91 str", "OP_MRSAM"),
    ("Kub 2P25 ln", "OP_MRSAM"),
    ("snr s-125 tr", "OP_SRSAM"),
    ("5p73 s-125 ln", "OP_SRSAM"),
    ("p-19 s-125 sr", "OP_SRSAM"),
    ("Mi-24P", DEFAULT_OP_CLASS),
    ("Mi-24V", DEFAULT_OP_CLASS),
    ("Mi-8MT", DEFAULT_OP_CLASS),
    ("MiG-21Bis", DEFAULT_OP_CLASS),
    ("L-39ZA", DEFAULT_OP_CLASS),
    ("Su-24MR", DEFAULT_OP_CLASS),
    ("Su-25", DEFAULT_OP_CLASS),
    ("UAZ-469", DEFAULT_OP_CLASS),
)


def test_pinning_rows_match_the_shared_anchor_table() -> None:
    """Asserts `type_prior.py`'s own `_TYPE_TO_OP_CLASS` against the
    shared anchor above -- this is the mission-interpreter side of the
    cross-subproject drift check; see the anchor's own comment."""
    from filter.type_prior import _TYPE_TO_OP_CLASS

    expected = dict(_PINNED_TYPE_TO_OP_CLASS)
    assert _TYPE_TO_OP_CLASS == expected
    assert DEFAULT_OP_CLASS == "OP_GROUPSOMETHING"
