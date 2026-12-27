"""`[[BL-B168]]` Stage 1 (`plans/bl-b168-target-selection/plan.md`): the
target-selection forms the pilot says -- spoken range, direction from a
mark, "triple A", a mis-heard part flagged, and "group <N>".

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; targets are simulated mission units."""

from __future__ import annotations

import pytest
from shipped_rules import RADIO, SHIPPED, TARGETING

from command_matcher import match_transcript
from vocabulary import parse_descriptor, parse_mark_origin, recognised_words


def _select(text: str) -> dict[str, object]:
    result = match_transcript(text, rules=TARGETING)
    assert result.token == "select_target", text
    assert result.slots is not None
    return dict(result.slots)


class TestUsersForms:
    """The user's own examples, round 2 (`BL-B168.md`)."""

    def test_clock_and_range(self) -> None:
        assert _select("set target, 12 o'clock, 2 km") == {"clock": 12, "range_km": 2}

    @pytest.mark.parametrize(
        "heard",
        [
            "set target, triple A, 1 o'clock, 3 km",
            "set target, triple-A, 1 o'clock, 3 km",
        ],
    )
    def test_triple_a(self, heard: str) -> None:
        assert _select(heard) == {"descriptor": "aaa", "clock": 1, "range_km": 3}

    @pytest.mark.parametrize("glue", ["of", "from"])
    def test_compass_from_a_mark(self, glue: str) -> None:
        assert _select(f"set target, armor, north east {glue} mark 3") == {
            "descriptor": "armor",
            "mark_sector": "northeast",
            "mark": 3,
        }

    def test_ahead_and_clock(self) -> None:
        assert _select("set target, ahead") == {"relative": "ahead"}
        assert _select("set target, 12 o'clock") == {"clock": 12}

    def test_target_that_unchanged(self) -> None:
        assert _select("target that") == {"referent": True}


class TestMisheardPart:
    def test_where_missing(self) -> None:
        assert _select("set target banana") == {"unheard": "where"}
        assert _select("set target armor banana") == {
            "descriptor": "armor",
            "unheard": "where",
        }

    def test_class_missing(self) -> None:
        assert _select("set target banana 12 o'clock") == {
            "clock": 12,
            "unheard": "class",
        }

    def test_complete_command_ignores_a_stray_word(self) -> None:
        slots = _select("set target armor banana 12 o'clock")
        assert "unheard" not in slots

    @pytest.mark.parametrize(
        "clean",
        [
            "set target, 12 o'clock, 2 km",
            "select target armor north",
            "set target the armor at 2 o'clock",
            "set target, sam, ahead, near",
            "set target, armor, north east of mark tree",
            "set target, 11 o'clock, 3 kilometers",
        ],
    )
    def test_no_false_alarm(self, clean: str) -> None:
        assert "unheard" not in _select(clean)


def test_mark_with_another_where_is_a_detected_error() -> None:
    result = match_transcript(
        "set target armor 12 o'clock north east of mark 3", rules=TARGETING
    )
    assert result.token is None
    assert result.verb_anchored


def test_mark_origin_reads_digits_by_sound() -> None:
    assert parse_mark_origin("north east from mark tree") == ("northeast", 3)
    assert parse_mark_origin("north east mark 3") is None
    assert parse_mark_origin("mark 3") is None


def test_descriptor_spoken_forms() -> None:
    assert parse_descriptor("anti aircraft left") == "aaa"
    assert parse_descriptor("triple a") == "aaa"
    assert parse_descriptor("a triple") is None


def test_spoken_forms_reach_the_prompt() -> None:
    words = set(recognised_words())
    assert {"triple", "anti", "aircraft"} <= words


class TestChooseGroup:
    @pytest.mark.parametrize(
        ("heard", "option"), [("group one", 1), ("group two", 2), ("group tree", 3)]
    )
    def test_option(self, heard: str, option: int) -> None:
        result = match_transcript(heard, rules=TARGETING)
        assert result.token == "choose_group"
        assert result.slots == {"option": option}

    @pytest.mark.parametrize(
        "heard", ["group", "group banana", "group zero", "group twelve"]
    )
    def test_not_an_option(self, heard: str) -> None:
        result = match_transcript(heard, rules=TARGETING)
        assert result.token != "choose_group" or result.slots is None

    def test_set_target_group_is_still_a_target_command(self) -> None:
        assert _select("set target group 12 o'clock") == {
            "descriptor": "group",
            "clock": 12,
        }


def test_target_that_with_a_stray_word_does_not_ask() -> None:
    """Review round 1: the referent is a complete where."""
    slots = _select("target that banana")
    assert slots == {"referent": True}


@pytest.mark.parametrize(
    ("text", "slots"),
    [
        ("send target data", {}),
        ("transmit target data", {}),
        (
            "send target data armor two o'clock three km",
            {
                "descriptor": "armor",
                "clock": 2,
                "range_km": 3,
            },
        ),
    ],
)
def test_send_target_data_is_an_intercom_command(
    text: str, slots: dict[str, object]
) -> None:
    result = match_transcript(text, rules=SHIPPED)
    assert result.token == "share_wingman_contact"
    assert (result.slots or {}) == slots
    assert match_transcript(text, rules=RADIO).token != result.token
