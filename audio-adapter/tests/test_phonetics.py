"""`[[AA-B11]]`: one computed, accent-tolerant sound comparison.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member, and
nothing here touches real hardware.

Covers the separable `phonetics` package, the adapter's lexicon, and the
AA-B11 ruling table end to end."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest
from shipped_rules import SHIPPED

from command_matcher import _resolve_hour, _sound_score, match_transcript
from phonetics import (
    CMUDICT_NOTICE,
    Lexicon,
    phoneme_similarity,
    spell,
    substitution_cost,
)
from pronunciation_vocabulary import expected_words
from rule_patterns import resolve_irsa
from speech_lexicon import LEXICON, PRONUNCIATIONS_PATH

_SRC = Path(__file__).resolve().parent.parent / "src"
_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "shipped_rules.json"


class TestDistance:
    def test_accent_classes_cost_less_than_unrelated_sounds(self) -> None:
        for a, b in (("V", "W"), ("TH", "T"), ("DH", "Z"), ("S", "SH")):
            assert substitution_cost(a, b) < substitution_cost("K", "M")

    def test_a_voicing_flip_is_cheapest(self) -> None:
        assert substitution_cost("P", "B") < substitution_cost("V", "W")

    def test_same_sounds_are_one(self) -> None:
        assert phoneme_similarity(("S", "K", "AE", "N"), ("S", "K", "AE", "N")) == 1.0

    def test_an_added_final_sound_costs_less_than_a_swap(self) -> None:
        scan = ("S", "K", "AE", "N")
        assert phoneme_similarity(scan, (*scan, "Z")) > phoneme_similarity(
            scan, ("K", "S", "AE", "N")
        )


class TestLetterRules:
    @pytest.mark.parametrize(
        ("word", "phonemes"),
        [
            ("fife", ("F", "AY", "F")),  # silent final e lengthens the vowel
            ("knight", ("N", "AY", "T")),  # silent opening, "igh"
            ("sero", ("S", "EH", "R", "OW")),  # r before a vowel opens a syllable
            ("xray", ("EH", "K", "S", "R", "EY")),  # x before a consonant: its name
            ("xenon", ("Z", "EH", "N", "AA", "N")),  # x before a vowel: z
        ],
    )
    def test_spell(self, word: str, phonemes: tuple[str, ...]) -> None:
        assert spell(word) == phonemes


class TestLexicon:
    def test_a_numeral_is_said_digit_by_digit(self) -> None:
        assert LEXICON.say("315") == LEXICON.say("three one five")

    def test_a_tie_asks(self) -> None:
        assert LEXICON.pick("bat", ["pat", "bad"], 0.5, 0.05) is None

    def test_a_short_word_needs_an_exact_sound(self) -> None:
        digits = [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
        ]
        assert LEXICON.pick("it", digits, 0.5, 0.05) is None
        assert LEXICON.pick("ate", digits, 0.5, 0.05) == ("eight", 1.0)

    def test_a_known_word_is_itself(self) -> None:
        lexicon = Lexicon({"near": ("N", "IH", "R"), "zero": ("Z", "IH", "R", "OW")})
        assert lexicon.pick("near", ["zero"], 0.5, 0.05) is None
        assert lexicon.pick("sero", ["zero"], 0.5, 0.05) is not None

    def test_every_expected_word_is_in_the_lexicon(self) -> None:
        """A new rule word needs a re-cut (`tools/cut_pronunciations.py`)."""
        rules = json.loads(_FIXTURE.read_text())
        missing = sorted(w for w in expected_words(rules) if not LEXICON.covers(w))
        assert missing == []

    def test_the_word_file_carries_the_cmu_licence(self) -> None:
        text = PRONUNCIATIONS_PATH.read_text()
        assert CMUDICT_NOTICE in text
        assert "Redistribution and use in source and binary forms" in text


@pytest.mark.parametrize("heard", [["x", "ray"], ["ex", "ray"], ["xray"]])
def test_x_ray_is_the_letter_x(heard: list[str]) -> None:
    """Whisper's spellings of "x-ray" read as x-ray, never as "echo"."""
    resolved = resolve_irsa(heard, 0)
    assert resolved is not None
    assert resolved[0] == "xray"


def test_an_unrelated_word_is_no_clock_hour() -> None:
    """ "blorp" sounds 0.61 like "four", no nearer than unrelated words
    sound: the hour is asked for, never guessed; a near miss still reads."""
    hours = [8, 9, 10, 11, 12, 1, 2, 3, 4]
    assert _resolve_hour("blorp", hours) is None
    assert _resolve_hour("elevan", hours) == 11


def test_a_garbled_phrase_never_outranks_the_same_phrase_heard_exactly() -> None:
    """Stretches credited for every word they span (two heard words for
    one, one for two) never lift the score past an exact hearing."""
    template = ["disregard", "scan", "north", "west"]
    garbled = _sound_score(["this", "record", "scan", "northwest"], template)
    assert garbled < _sound_score(template, template) == 1.0


def test_phonetics_imports_only_the_standard_library() -> None:
    """Separable (U5): no import from the host project."""
    for path in (_SRC / "phonetics").glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in sys.stdlib_module_names or top == "__future__", (
                    path.name,
                    name,
                )


class TestRulingTable:
    """`audio-adapter/ROADMAP/AA-B11.md`'s ruling table, end to end on the
    shipped rules."""

    def test_scan_vest_is_scan_west(self) -> None:
        assert match_transcript("Scan vest", rules=SHIPPED).token == "scan_bearing_w"

    def test_this_record_is_disregard(self) -> None:
        """Sounds 0.88 like "disregard": one command word heard as two words
        acts, word boundaries ignored (user ruling)."""
        result = match_transcript("This record.", rules=SHIPPED)
        assert result.token == "cancel_nevermind"
        assert result.match_step == "sound"

    def test_look_at_that_is_not_repeat_that(self) -> None:
        """ "look at" sounds only 0.65 like "repeat": a near sound, not the
        same sound, so it does not count as the two words it spans."""
        assert match_transcript("look at that", rules=SHIPPED).token is None

    def test_speed_two_two_show_asks_for_the_speed(self) -> None:
        """ "show" is as near "zero" as "four": the speed is asked for."""
        result = match_transcript("speed two two show", rules=SHIPPED)
        assert result.token is None
        assert result.partial is not None
        assert result.partial["label"] == "speed"

    def test_through_seven_zero_never_scans_a_wrong_bearing(self) -> None:
        """ "through" sounds nearest "three" (370 degrees, no bearing):
        say again, never a guessed bearing."""
        result = match_transcript("scan bearing through seven zero", rules=SHIPPED)
        assert result.token is None
        assert result.verb_anchored is True


@pytest.mark.parametrize(
    ("heard", "token"),
    [
        ("candle task", "cancel_task"),
        ("stop what", "cancel_watch"),
        ("I don't know", None),
        ("you don't know", None),
        ("trucks two o'clock", None),
    ],
)
def test_near_miss_bar_with_every_shipped_rule(heard: str, token: str | None) -> None:
    """User bar with every shipped rule installed: "stop" is an expected
    word, so it is never repaired into "step"; "don't know" has half the
    sound of "have controls"."""
    assert match_transcript(heard, rules=SHIPPED).token == token
