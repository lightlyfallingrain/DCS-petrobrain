"""`[[BL-B171]]` step 3b (`plans/bl-b171-short-fuzzy/plan.md` Stage 3 and
Amendment 1): a short phrase-table command STT garbled past the word score
acts on the phrase it sounds like, numbers never read from the whole
phrase's sound, and a clip that sounds like no command still resolves to
nothing. The transcripts are the logged say-agains (every speech log to
2026-12-17); the rule patterns are hand-copied from
`body-layer/config/rules/flight.lua` (module independence).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import time

import pytest
from shipped_rules import DIRECTIONS, SHIPPED

import command_matcher
from command_matcher import (
    SOUND_PHRASE_FLOOR,
    match_transcript,
)
from rule_patterns import (
    LIKELY_SHORT_FLOOR,
    CompiledPattern,
    CompiledRule,
    parse_pattern,
)
from transcript_queue import TranscriptEvent
from vocabulary import consonant_skeleton


def _rule(rule_id: str, pattern: str) -> CompiledRule:
    return CompiledRule(
        id=rule_id, patterns=(CompiledPattern(pattern, parse_pattern(pattern)),)
    )


RULES = (
    *DIRECTIONS,
    _rule("turn_heading", "<verb:turn|fly> heading <heading_deg:heading>"),
    _rule("turn_heading_relative", "turn <direction:left|right> [<degrees:angle>]"),
    _rule("set_speed", "speed <speed_target:speed_target>"),
    _rule(
        "set_altitude", "altitude <altitude_m:quantity> [<reference:radar|barometric>]"
    ),
    _rule("cbtm_break", "break turn <direction:left|right>"),
    _rule("you_have_controls", "you have controls"),
    _rule("i_have_controls", "i have controls"),
    _rule("mark_here", "mark here"),
    _rule("hvrt_step_up", "move up"),
)


class TestTheWorkedCase:
    def test_and_develop_a_clock_scans_twelve(self) -> None:
        """User: *"and develop a clock" -> "scan twelve o'clock"*, and on the
        hour: *"much closer to twelve o'clock"* (Amendment 1)."""
        result = match_transcript("and develop a clock", RULES)
        assert result.token == "scan_clock_12"
        assert result.match_step == "sound"
        assert not result.ambiguous
        assert result.match_ratio >= SOUND_PHRASE_FLOOR

    def test_a_clock_is_o_clock(self) -> None:
        assert match_transcript("skin twelve a clock", RULES).token == "scan_clock_12"

    def test_hour_skeleton_hears_twelve_not_eleven(self) -> None:
        assert consonant_skeleton("develop") == "tflp"
        assert consonant_skeleton("twelv") == "tlf"


class TestNumbersComeFromDigitLogic:
    def test_incomplete_heading_is_say_again_heading(self) -> None:
        """User: *"fly heading seven zero" ... could also be 170 or 270 ->
        "say again heading"* -- the rule partial stands; never a scan."""
        result = match_transcript("fly heading seven zero", RULES)
        assert result.token is None
        assert result.partial is not None
        assert result.partial["label"] == "heading"

    def test_bearing_phrases_are_never_matched_by_sound(self) -> None:
        for heard in (
            "ring zero three zero",
            "set mark bearing zero zero zero two kilometers",
        ):
            assert match_transcript(heard, RULES).match_step != "sound", heard

    def test_unreadable_hour_is_say_again_clock(self) -> None:
        """A clear "scan ... o'clock" whose hour neither step 1 nor the
        skeleton guess can read."""
        result = command_matcher._sound_phrase_match("and o clock", SHIPPED)
        assert result is not None
        assert result.token is None
        assert result.partial is not None
        assert result.partial["label"] == "clock"


class TestNoiseStaysUnmatched:
    @pytest.mark.parametrize(
        "heard",
        [
            "you",
            "uh",
            "hit",
            "kind of life",
            "lock it",
            "Remember it.",
            "you can",
            "skin rice",
            "front seat",
            "the tanks are on the ridge",
            "look at that",
            "that was a close call",
            "I saw that on the ridge",
        ],
    )
    def test_sounds_like_no_command(self, heard: str) -> None:
        assert match_transcript(heard, RULES).match_step != "sound", heard

    def test_slotted_phrases_are_not_sound_templates(self) -> None:
        """ "report right" is `report` with a slot; a sound match would act
        on the bare token ("correct right" did, 0.75)."""
        assert match_transcript("correct right", RULES).token != "report"


class TestTies:
    def test_different_commands_tie_carries_alternatives(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """U2: "which one?" -- each alternative names its word. No two
        shipped templates tie this way, so the table is made up."""
        monkeypatch.setattr(
            command_matcher,
            "_sound_templates",
            lambda rules: {
                ("scan", "far", "left"): {None: "scan_far_left"},
                ("report", "far", "left"): {None: "report_far_left"},
            },
        )
        result = command_matcher._sound_phrase_match("uh far left", ())
        assert result is not None
        assert result.ambiguous
        assert {(a["token"], a["word"]) for a in result.alternatives} == {
            ("scan_far_left", "scan"),
            ("report_far_left", "report"),
        }

    def test_synonyms_are_not_a_choice(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Two wordings of one command tying are not a choice. Shipped
        synonyms ("follow" / "watch") only tie with the command word
        missing, which never acts, so the table is made up."""
        monkeypatch.setattr(
            command_matcher,
            "_sound_templates",
            lambda rules: {
                ("watch", "nearest", "air", "defence"): {
                    None: "watch_nearest_air_defence"
                },
                ("wash", "nearest", "air", "defence"): {
                    None: "watch_nearest_air_defence"
                },
            },
        )
        result = command_matcher._sound_phrase_match("wosh nearest air defence", ())
        assert result is not None
        assert result.token == "watch_nearest_air_defence"
        assert not result.ambiguous

    def test_missing_command_word_never_acts(self) -> None:
        """User bar (2026-12-21): "trucks two o'clock" lacks the command
        word, so it is not a scan; "and develop a clock" still is."""
        assert (
            command_matcher._sound_phrase_match("trucks two o'clock", SHIPPED) is None
        )
        heard = command_matcher._sound_phrase_match("and develop a clock", SHIPPED)
        assert heard is not None
        assert heard.token == "scan_clock_12"

    def test_have_controls_tie_names_i_and_you(self) -> None:
        """Body-layer turns an I/you tie into a plain "say again" (U2)."""
        result = match_transcript("have controls", RULES)
        assert result.ambiguous
        assert result.match_step == "likely"
        assert {a["word"] for a in result.alternatives} == {"i", "you"}


def test_short_rule_floor_is_the_phrase_floor() -> None:
    assert LIKELY_SHORT_FLOOR == command_matcher.MATCH_FLOOR


def test_cost_on_the_miss_path() -> None:
    """Plan risk, measured: one sound pass over every template per
    unmatched transcript."""
    match_transcript("warm up", RULES)
    start = time.perf_counter()
    for _ in range(20):
        match_transcript("and develop a clock over the ridge line now", RULES)
    assert (time.perf_counter() - start) / 20 < 0.05


def test_wire_row_carries_step_and_alternatives() -> None:
    result = match_transcript("have controls", RULES)
    row = TranscriptEvent(
        transcript="have controls",
        confidence=0.9,
        token=result.token,
        match_ratio=result.match_ratio,
        verb_anchored=result.verb_anchored,
        ambiguous=result.ambiguous,
        t_wall=0.0,
        match_step=result.match_step,
        alternatives=result.alternatives,
    ).to_dict()
    assert row["match_step"] == "likely"
    assert {a["word"] for a in row["alternatives"]} == {"i", "you"}


def test_wire_row_omits_unset_fields() -> None:
    row = TranscriptEvent(
        transcript="x",
        confidence=0.9,
        token=None,
        match_ratio=0.0,
        verb_anchored=False,
        ambiguous=False,
        t_wall=0.0,
    ).to_dict()
    assert "match_step" not in row
    assert "alternatives" not in row


@pytest.mark.parametrize(
    "heard", ["report ³ o clock", "and ² a clock", "scan ① o clock", "heading ¹²³"]
)
def test_unicode_digits_never_raise(heard: str) -> None:
    """Security pass: `str.isdigit()` accepts superscript and circled digits
    that `int()` rejects; `normalize_for_match` folds them (NFKC)."""
    match_transcript(heard, RULES)
