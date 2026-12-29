"""`[[BL-B166]]` Stage 0 (`plans/bl-b166-command-repair/plan.md`, Amendment 1
REVISED): digits read by sound wherever a number is expected, and the
hazard check that warns when a rule lets a digit-sounding word follow a
numeric slot.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from command_matcher import match_transcript
from rule_patterns import (
    CompiledPattern,
    CompiledRule,
    PatternError,
    digit_hazards,
    match_pattern,
    parse_pattern,
)
from vocabulary import (
    normalize_for_match,
    parse_bearing,
    parse_clock,
    parse_range_km,
    resolve_digit_word,
)


def _words(text: str) -> list[str]:
    return normalize_for_match(text).split()


def _rule(rule_id: str, *patterns: str) -> CompiledRule:
    return CompiledRule(
        id=rule_id,
        patterns=tuple(CompiledPattern(p, parse_pattern(p)) for p in patterns),
    )


class TestResolveDigitWord:
    @pytest.mark.parametrize(
        ("heard", "digit"),
        [
            # by sound (`[[AA-B11]]`): no table
            ("won", "1"),
            ("wan", "1"),
            ("to", "2"),
            ("tree", "3"),
            ("free", "3"),
            ("for", "4"),
            ("fife", "5"),
            ("sex", "6"),
            ("sven", "7"),
            ("ate", "8"),
            ("nein", "9"),
            ("niner", "9"),
            ("seben", "7"),
            ("zeero", "0"),
            ("sicks", "6"),
            ("nain", "9"),
            ("sero", "0"),
            # exact forms
            ("five", "5"),
            ("315", "315"),
        ],
    )
    def test_sounds_like_a_digit(self, heard: str, digit: str) -> None:
        assert resolve_digit_word(heard) == digit

    @pytest.mark.parametrize(
        "heard",
        [
            # spelling is close, sound is not
            "right",
            "sight",
            # a word the lexicon knows is itself, unless it sounds exactly
            # like a digit ("for")
            "the",
            "night",
            "near",
            "far",
            "then",
            "fine",
            "degrees",
            "radar",
            "bearing",
            "distance",
            # real numbers, never a single digit: "seventy" is not "seven"
            "seventy",
            "eighty",
            "hundred",
            "thousand",
            # too short to judge a near miss: only an exact sound counts
            "it",
            "on",
            "thee",
        ],
    )
    def test_not_a_digit(self, heard: str) -> None:
        assert resolve_digit_word(heard) is None

    def test_stop_word_is_never_read_by_the_fallback(self) -> None:
        assert resolve_digit_word("seben") == "7"
        assert resolve_digit_word("seben", frozenset({"seben"})) is None

    def test_stop_word_does_not_block_the_table(self) -> None:
        """A table entry is a digit by sound whatever follows; the hazard
        check, not `stop`, is what flags a rule that puts one after a slot."""
        assert resolve_digit_word("to", frozenset({"to"})) == "2"


class TestEveryNumericSlot:
    def test_heading_reads_sound_alikes(self) -> None:
        elements = parse_pattern("heading <deg:heading>")
        assert match_pattern(elements, _words("heading tree won five")) == {"deg": 315}

    def test_snail_digits_read_sound_alikes(self) -> None:
        elements = parse_pattern("snail <d:snail_digits>")
        assert match_pattern(elements, _words("snail five tree won")) == {"d": "5-3-1"}

    def test_quantity_digit_run(self) -> None:
        elements = parse_pattern("altitude <m:quantity>")
        assert match_pattern(elements, _words("altitude tree zero zero")) == {"m": 300}

    def test_oclock_hour(self) -> None:
        elements = parse_pattern("scan <c:oclock>")
        assert match_pattern(elements, _words("scan tree o'clock")) == {"c": 3}

    def test_distance(self) -> None:
        elements = parse_pattern("range <d:distance>")
        assert match_pattern(elements, _words("range tree km")) == {"d": 3000}

    def test_next_literal_is_not_swallowed(self) -> None:
        """A word the pattern itself needs next is never a digit, even when
        it would sound like one -- "seben" here is the pattern's literal."""
        elements = parse_pattern("altitude <m:quantity> seben")
        assert match_pattern(elements, _words("altitude three zero seben")) == {"m": 30}

    def test_word_set_after_slot_is_not_swallowed(self) -> None:
        elements = parse_pattern("altitude <m:quantity> [<ref:radar|barometric>]")
        assert match_pattern(elements, _words("altitude three zero zero radar")) == {
            "m": 300,
            "ref": "radar",
        }

    def test_right_is_not_a_digit_after_turn(self) -> None:
        """ "scan right" expects no number; "right" never became 8."""
        elements = parse_pattern("turn <dir:left|right> [<deg:angle>]")
        assert match_pattern(elements, _words("turn left right")) is None


class TestHundredsAndThousands:
    @pytest.mark.parametrize(
        ("spoken", "metres"),
        [
            ("altitude two thousand", 2000),
            ("altitude two thousand five hundred", 2500),
            ("altitude tree thousand", 3000),
            ("altitude 2 thousand 5 hundred", 2500),
            ("altitude three hundred", 300),
            ("altitude tree hundred", 300),
            # digit-by-digit stays the default
            ("altitude two five zero zero", 2500),
        ],
    )
    def test_altitude_forms(self, spoken: str, metres: int) -> None:
        elements = parse_pattern("altitude <m:quantity>")
        assert match_pattern(elements, _words(spoken)) == {"m": metres}

    def test_thirty_is_kept(self) -> None:
        """D14's "turn left thirty" still parses (main loop's choice,
        Amendment 1 REVISED item 3)."""
        elements = parse_pattern("turn <dir:left|right> <deg:angle>")
        assert match_pattern(elements, _words("turn left thirty")) == {
            "dir": "left",
            "deg": 30,
        }


class TestLegacyReaders:
    def test_bearing(self) -> None:
        assert parse_bearing("scan bearing tree two zero").degrees == 320

    def test_clock(self) -> None:
        assert parse_clock("report tree o'clock") == 3

    def test_range(self) -> None:
        assert parse_range_km("follow tank tree kilometers") == 3


class TestDigitHazards:
    def test_table_word_after_a_slot_is_flagged(self) -> None:
        rule = _rule("bad", "fly <n:quantity> to mark")
        assert digit_hazards([rule]) == ["bad: 'to' after <n> sounds like the digit 2"]

    def test_hazard_inside_an_optional_tail(self) -> None:
        rule = _rule("bad", "scan <n:quantity> [for <r:distance>]")
        assert any("'for' after <n>" in line for line in digit_hazards([rule]))

    def test_clean_rule(self) -> None:
        rule = _rule("ok", "altitude <m:quantity> [<ref:radar|barometric>]")
        assert digit_hazards([rule]) == []


_RULES_DIR = Path(__file__).resolve().parents[2] / "body-layer" / "config" / "rules"


@pytest.mark.skipif(not _RULES_DIR.is_dir(), reason="body-layer rules not present")
def test_shipped_rule_files_have_no_digit_hazards() -> None:
    """Every pattern string the shipped Lua rules declare (read as text, not
    imported -- module independence), compiled one by one. Lua `..`
    concatenation between two quoted pieces is joined first."""
    rules: list[CompiledRule] = []
    for path in sorted(_RULES_DIR.glob("*.lua")):
        source = re.sub(r'"\s*\.\.\s*"', "", path.read_text(encoding="utf-8"))
        for index, text in enumerate(
            re.findall(r'"([^"\n]*<[^"\n]*>[^"\n]*)"', source)
        ):
            try:
                rules.append(_rule(f"{path.stem}:{index}", text))
            except PatternError:  # a comment or say() string, not a pattern
                continue
    assert rules, "no patterns found -- the extraction regex is wrong"
    assert digit_hazards(rules) == []


@pytest.mark.parametrize(
    ("text", "slots"),
    [
        ("send mark two to flight", {"index": 2, "recipient": "flight"}),
        ("send mark two to two", {"index": 2, "recipient": "2"}),
        ("send mark to to to", {"index": 2, "recipient": "2"}),
        ("send mark one to to flight", {"index": 12, "recipient": "flight"}),
        ("send mark one to to", {"index": 1, "recipient": "2"}),
        (
            "send mark five to Dragonfly one two",
            {"index": 5, "recipient": "dragonfly12"},
        ),
        ("send mark three to flight", {"index": 3, "recipient": "flight"}),
    ],
)
def test_send_mark_destination_disambiguates_to(
    text: str, slots: dict[str, int | str]
) -> None:
    from shipped_rules import SHIPPED

    match = match_transcript(text, SHIPPED)
    assert match.token == "send_wingman_mark"
    assert match.slots == slots


@pytest.mark.parametrize(
    "text",
    [
        "send mark five to",
        "send mark five to dragonfly",
        "send mark five to dragonfly one two flight",
        "send mark five to some flight",
        "send mark five too flight",
        "send mark to flight",
    ],
)
def test_send_mark_needs_an_explicit_destination(text: str) -> None:
    from shipped_rules import SHIPPED

    match = match_transcript(text, SHIPPED)
    assert match.token != "send_wingman_mark"
