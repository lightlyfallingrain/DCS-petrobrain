"""`[[BL-B166]]` Stage 1 (`plans/bl-b166-command-repair/plan.md`): a long
command whose *fixed* words were mis-heard still matches its template;
values are never guessed. The rule patterns are hand-copied from
`body-layer/config/rules/marks.lua` (module independence), plus one
made-up long rule so nothing here is mark-specific (user, 2026-12-17:
*"long command matching is not about marks only"*).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import time

import pytest

from command_matcher import match_transcript
from rule_patterns import (
    CompiledPattern,
    CompiledRule,
    is_holdable,
    parse_pattern,
)


def _rule(rule_id: str, *patterns: str) -> CompiledRule:
    return CompiledRule(
        id=rule_id,
        patterns=tuple(CompiledPattern(p, parse_pattern(p)) for p in patterns),
    )


SNAIL = _rule(
    "set_mark_snail",
    "set mark snail <letter1:IRSA> <letter2:IRSA> <digits:snail_digits>",
)
FROM = _rule(
    "set_mark_from",
    "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> "
    "<anchor:heading|bearing> <bearing_deg:heading> distance <distance:distance>",
    "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> "
    "<anchor:heading|bearing> <bearing_deg:heading> <distance:distance>",
)
#: Made up: a long, non-mark command.
ORBIT = _rule(
    "orbit_point",
    "orbit waypoint <index:quantity> radius <radius:distance> altitude <alt:quantity>",
)
ALTITUDE = _rule(
    "set_altitude", "altitude <altitude_m:quantity> [<reference:radar|barometric>]"
)
TURN = _rule("turn_heading", "<verb:turn|fly> heading <heading_deg:heading>")
RULES = (SNAIL, FROM, ORBIT, ALTITUDE, TURN)


class TestHoldable:
    def test_long_rules(self) -> None:
        assert is_holdable(SNAIL)
        assert is_holdable(FROM)
        assert is_holdable(ORBIT)

    def test_short_rules(self) -> None:
        assert not is_holdable(ALTITUDE)
        assert not is_holdable(TURN)


class TestMisheardFixedWords:
    @pytest.mark.parametrize(
        "heard",
        [
            "set mark snake bravo victor two nine",
            "set mark style bravo victor two nine",
            "said park snail bravo victor two nine",  # two near misses, both repaired
            "so set mark snail bravo victor two nine",  # one extra word in front
        ],
    )
    def test_snail(self, heard: str) -> None:
        result = match_transcript(heard, RULES)
        assert result.token == "set_mark_snail"
        assert result.slots == {"letter1": "B", "letter2": "V", "digits": "2-9"}
        assert not result.ambiguous

    def test_dropped_command_word_is_offered(self) -> None:
        """ "set" not heard: without its command word the command is offered,
        not acted (user bar, 2026-12-21: "trucks two o'clock")."""
        result = match_transcript("mark snail bravo victor two nine", RULES)
        assert result.token is None
        assert "set_mark_snail" in {c["token"] for c in result.pick_candidates}

    def test_misheard_from_is_offered(self) -> None:
        """ "for" sounds exactly like the digit four and only 0.65 like
        "from" (`[[AA-B11]]`): the command is offered, not acted."""
        result = match_transcript(
            "set mark for waypoint two bearing tree one five two km", RULES
        )
        assert result.token is None
        assert "set_mark_from" in {c["token"] for c in result.pick_candidates}

    def test_non_mark_long_rule(self) -> None:
        result = match_transcript(
            "orbit waypoint three radios two km altitude five zero zero", RULES
        )
        assert result.token == "orbit_point"
        assert result.slots == {"index": 3, "radius": 2000, "alt": 500}

    def test_ratio_shows_the_repair(self) -> None:
        clean = match_transcript("set mark snail bravo victor two nine", RULES)
        repaired = match_transcript("mark snail bravo victor two nine", RULES)
        assert clean.match_ratio == 1.0
        assert repaired.match_ratio < clean.match_ratio


class TestValuesAreNeverGuessed:
    def test_missing_value_is_not_a_likely_match(self) -> None:
        """ "set mark bearing ..." (the BL-B167 form) lacks the origin, a
        value -- not a likely match of `set_mark_from`."""
        result = match_transcript(
            "set mark bearing zero zero zero two kilometers", RULES
        )
        assert result.token is None

    def test_digit_is_never_read_as_a_letter(self) -> None:
        """ "five" scored 0.5 against IRSA "mike" before this item."""
        result = match_transcript("set mark snail bravo five tree won", RULES)
        assert result.token != "set_mark_snail" or result.slots != {
            "letter1": "B",
            "letter2": "M",
            "digits": "3-1",
        }
        assert result.token is None

    def test_value_word_is_not_discarded_as_extra(self) -> None:
        """A stray digit cannot be dropped as noise. (A number *opening* the
        transcript is the user's "first word is never a number" rule -- read
        as the verb mis-heard -- so this one sits mid-command.)"""
        result = match_transcript("set mark five snail bravo victor two nine", RULES)
        assert result.token is None

    def test_no_extra_word_after_a_value(self) -> None:
        """A trailing word after the digits could be the tail of the value."""
        result = match_transcript("set mark snail bravo victor two nine banana", RULES)
        assert result.token is None

    def test_two_misses_is_too_many(self) -> None:
        result = match_transcript("banana mark apple bravo victor two nine", RULES)
        assert result.token is None

    def test_no_extra_word_after_a_short_rules_value(self) -> None:
        result = match_transcript("altitood three zero zero banana", RULES)
        assert result.token is None


#: `[[BL-B171]]` short rules, hand-copied from `config/rules/flight.lua`,
#: plus a made-up one so nothing is keyed on a shipped id.
BREAK = _rule("cbtm_break", "break turn <direction:left|right>")
YOU_HAVE = _rule("you_have_controls", "you have controls")
I_HAVE = _rule("i_have_controls", "i have controls")
LEVEL = _rule("level_flight", "level <form:flight|off>")
ALIGN = _rule("cbtm_align", "align")
ALIGN_LAUNCH = _rule("cbtm_align_for_launch", "align for launch")
FENCE_OUT = _rule("fence_out", "fence out")
MOVE_UP = _rule("hvrt_step_up", "move up")
HOLD = _rule("hvrt_hold", "hold")
LAMP = _rule("lamp_bright", "lamp <level:bright|dim>")  # made up
SHORT = (
    BREAK,
    YOU_HAVE,
    I_HAVE,
    LEVEL,
    ALIGN,
    ALIGN_LAUNCH,
    FENCE_OUT,
    MOVE_UP,
    HOLD,
    LAMP,
)


class TestShortRules:
    """Logged say-agains (`docs/acceptance/2026-12-17-sortie-feedback.md`,
    every speech log to date) that now act, and the noise that must not."""

    @pytest.mark.parametrize(
        ("heard", "token", "slots"),
        [
            ("break right", "cbtm_break", {"direction": "right"}),
            ("brake left", "cbtm_break", {"direction": "left"}),
            ("break down right", "cbtm_break", {"direction": "right"}),
            ("you will have controls", "you_have_controls", None),
            ("now i have controls", "i_have_controls", None),
            ("line level flight", "level_flight", {"form": "flight"}),
            ("align the four lords", "cbtm_align_for_launch", None),
            ("lamp bride", "lamp_bright", {"level": "bright"}),
        ],
    )
    def test_misheard_fixed_word_acts(
        self, heard: str, token: str, slots: dict[str, object] | None
    ) -> None:
        result = match_transcript(heard, SHORT)
        assert result.token == token
        assert result.slots == slots
        assert not result.ambiguous

    @pytest.mark.parametrize(
        "heard",
        [
            "you",
            "uh",
            "hit",
            "roll up",
            "market tool",
            "lift",
            "option one",
            "speed thin",
        ],
    )
    def test_noise_does_not_act(self, heard: str) -> None:
        assert match_transcript(heard, SHORT).token is None

    def test_a_value_is_still_never_guessed(self) -> None:
        """One fixed word heard, the value not: no likely match."""
        assert match_transcript("break turn banana", SHORT).token is None

    def test_have_controls_alone_is_a_tie(self) -> None:
        """Both controls rules fit equally -- never a silent pick."""
        result = match_transcript("have controls", SHORT)
        assert result.ambiguous


def test_cost_on_the_longest_pattern() -> None:
    """The plan's backtracking-cost risk, measured rather than reasoned:
    a garbled 14-word transcript against every rule stays well under the
    ~1.5 s recognition time it follows."""
    heard = (
        "set mark for waypoint twelve bearing tree one five distance two point five km"
    )
    start = time.perf_counter()
    for _ in range(20):
        match_transcript(heard + " banana", RULES)
    per_call = (time.perf_counter() - start) / 20
    assert per_call < 0.05
