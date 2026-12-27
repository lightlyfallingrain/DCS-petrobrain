"""`set identification <what> <where> is friendly|enemy|neutral` (BL-B12
Stage 8, `plans/bl-b12-iff/plan.md`; DCS World video game add-on --
friend and foe are simulated mission units)."""

from __future__ import annotations

import pytest
from shipped_rules import SHIPPED_PATTERNS, TARGETING

from command_matcher import match_transcript
from vocabulary import parse_identification


@pytest.mark.parametrize(
    ("text", "slots"),
    [
        (
            "set identification armor two o'clock is enemy",
            {"identification": "enemy", "descriptor": "armor", "clock": 2},
        ),
        (
            "set identification that is friendly",
            {"identification": "friendly", "referent": True},
        ),
        (
            "Set identification, truck ten o'clock is neutral.",
            {"identification": "neutral", "descriptor": "truck", "clock": 10},
        ),
        (
            "set ID armor two o'clock enemy",
            {"identification": "enemy", "descriptor": "armor", "clock": 2},
        ),
    ],
)
def test_set_identification_resolves_with_its_slots(
    text: str, slots: dict[str, object]
) -> None:
    result = match_transcript(text, rules=TARGETING)
    assert result.token == "set_identification"
    assert result.verb_anchored is True and result.ambiguous is False
    assert result.slots == slots


def test_a_missing_or_doubled_verdict_still_reaches_the_command_without_it() -> None:
    # Body-layer answers "say again" -- the phrase table must not guess.
    for text in (
        "set identification armor two o'clock",
        "set identification armor two o'clock friendly or enemy",
    ):
        result = match_transcript(text, rules=TARGETING)
        assert result.token == "set_identification"
        assert result.slots is not None and "identification" not in result.slots


def test_set_target_and_set_speed_are_untouched() -> None:
    assert (
        match_transcript("set target armor two o'clock", rules=TARGETING).token
        == "select_target"
    )
    assert (
        match_transcript("set target north", rules=TARGETING).token == "select_target"
    )


def test_the_shipped_rule_takes_the_spoken_forms() -> None:
    assert "set_identification" in SHIPPED_PATTERNS
    for phrase in (
        "set identification armor two o'clock is enemy",
        "set identification that is friendly",
        "set identification truck ten o'clock is neutral",
    ):
        assert match_transcript(phrase, rules=TARGETING).token == "set_identification"


def test_parse_identification_is_whole_word() -> None:
    assert parse_identification("they are enemies") is None
    assert parse_identification("is Friendly") == "friendly"
