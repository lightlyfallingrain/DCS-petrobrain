"""Tests for `schema.threat_line.build_threat_line` (`plans/mi-brief-
prose/plan.md` Stage 2)."""

from __future__ import annotations

from filter.type_prior import CoalitionTypePrior
from schema.threat_line import build_threat_line


def test_builds_sentence_from_enemy_categories_in_fixed_order() -> None:
    """Mock-matching example (explore notes, "Threat line: option B"):
    infantry+MANPADS, light AAA, self-propelled AAA, armor, technicals --
    in the table's own fixed display order, joined with "; "."""
    priors = (
        CoalitionTypePrior(side="red", categories=(), has_manpads=False),
        CoalitionTypePrior(
            side="blue",
            categories=(
                "OP_TRUCK",
                "OP_ARMORED",
                "OP_SPAAG",
                "OP_ZU23",
                "OP_INFANTRY",
            ),
            has_manpads=True,
        ),
    )

    line = build_threat_line(priors, own_side="red", narrative_threat=None)

    assert (
        line
        == "infantry with MANPADS; light AAA; self-propelled AAA; armor; technicals"
    )


def test_manpads_appended_standalone_when_no_infantry_category() -> None:
    priors = (
        CoalitionTypePrior(side="blue", categories=("OP_ARMORED",), has_manpads=True),
    )

    line = build_threat_line(priors, own_side="red", narrative_threat=None)

    assert line == "armor; MANPADS"


def test_own_side_categories_never_contribute() -> None:
    priors = (
        CoalitionTypePrior(side="red", categories=("OP_INFANTRY",), has_manpads=True),
    )

    line = build_threat_line(priors, own_side="red", narrative_threat="author text")

    # No enemy coalition yields a phrase -- falls back to the author's text.
    assert line == "author text"


def test_unmapped_default_op_class_contributes_nothing() -> None:
    priors = (
        CoalitionTypePrior(
            side="blue", categories=("OP_GROUPSOMETHING",), has_manpads=False
        ),
    )

    line = build_threat_line(priors, own_side="red", narrative_threat="author text")

    assert line == "author text"


def test_no_enemy_categories_and_no_author_text_is_none() -> None:
    priors = (CoalitionTypePrior(side="blue", categories=(), has_manpads=False),)

    line = build_threat_line(priors, own_side="red", narrative_threat=None)

    assert line is None


def test_flaming_aleppo_hidden_enemy_units_still_produce_the_full_line() -> None:
    """The user's own answer (explore notes, "Goal check answers", Q1):
    built from **all** enemy units, hidden and late-activation included --
    reproduces the same categories whether or not the enemy is visible,
    since `filter.type_prior.derive_type_priors` already walked past that
    marker before this function ever sees the data."""
    hidden_and_visible = CoalitionTypePrior(
        side="blue",
        categories=("OP_SPAAG", "OP_ARMORED"),
        has_manpads=True,
    )

    line = build_threat_line(
        (hidden_and_visible,), own_side="red", narrative_threat=None
    )

    assert line == "self-propelled AAA; armor; MANPADS"


def test_own_side_none_treats_every_coalition_as_enemy() -> None:
    """Deny-by-default, mirroring `filter.crew_available`'s own posture
    when no side is known as ours."""
    priors = (
        CoalitionTypePrior(side="red", categories=("OP_ARMORED",), has_manpads=False),
        CoalitionTypePrior(side="blue", categories=("OP_TRUCK",), has_manpads=False),
    )

    line = build_threat_line(priors, own_side=None, narrative_threat=None)

    assert line == "armor; technicals"
