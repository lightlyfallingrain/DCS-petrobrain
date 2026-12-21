"""`[[BL-B174]]` stage 1 (`plans/bl-b174-brain-template-pick/plan.md`): step-4
candidate lines for the brain's small model. Rule patterns hand-copied from
`body-layer/config/rules/flight.lua` (module independence).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import pytest
from direction_rules import DIRECTIONS

from command_matcher import match_transcript
from rule_patterns import CompiledPattern, CompiledRule, parse_pattern
from template_pick import (
    EXCLUDED_TOKENS,
    MAX_CANDIDATES,
    MAX_WORDS,
    build_candidates,
    to_wire,
)
from transcript_queue import TranscriptEvent


def _rule(rule_id: str, *patterns: str) -> CompiledRule:
    return CompiledRule(
        id=rule_id,
        patterns=tuple(CompiledPattern(p, parse_pattern(p)) for p in patterns),
    )


TURN = _rule("turn_heading", "<verb:turn|fly> heading <heading_deg:heading>")
ALTITUDE = _rule("set_altitude", "altitude <altitude_m:quantity>")
SPEED = _rule("set_speed", "speed <speed_target:speed_target>")
RELATIVE = _rule(
    "turn_heading_relative", "turn <direction:left|right> [<degrees:angle>]"
)
YOU_HAVE = _rule("you_have_controls", "you have controls")
I_HAVE = _rule("i_have_controls", "i have controls")
FENCE_OUT = _rule("fence_out", "fence out")
SNAIL = _rule(
    "set_mark_snail",
    "set mark snail <letter1:IRSA> <letter2:IRSA> <digits:snail_digits>",
)
RULES = (
    *DIRECTIONS,
    TURN,
    ALTITUDE,
    SPEED,
    RELATIVE,
    YOU_HAVE,
    I_HAVE,
    FENCE_OUT,
    SNAIL,
)


def _tokens(text: str) -> list[str]:
    return [c.token for c in build_candidates(text, RULES)]


class TestCommandWordNotHeard:
    def test_heading_without_its_verb_offers_the_heading(self) -> None:
        """Logged 4x in December ("heading one two zero", confidence up to
        1.0) and answered "say again": the rule opens with `<verb:turn|fly>`."""
        found = build_candidates("heading one two zero", RULES)
        assert found[0].token == "turn_heading"
        assert found[0].slots["heading_deg"] == 120
        assert found[0].partial is None
        lines = {c.line for c in found if c.token == "turn_heading"}
        assert lines == {"turn heading 120", "fly heading 120"}

    def test_an_opening_irsa_letter_is_never_filled(self) -> None:
        rule = _rule("grid", "<letter:IRSA> grid <n:quantity>")
        assert build_candidates("grid five", (rule,)) == ()


class TestValuesOnlyAsHeard:
    def test_unheard_value_is_missing_not_filled(self) -> None:
        found = [c for c in build_candidates("altitude k zero", RULES)]
        alt = next(c for c in found if c.token == "set_altitude")
        assert "altitude_m" not in alt.slots
        assert alt.partial is not None
        assert alt.partial["missing"] == ["altitude_m"]
        assert alt.line == "altitude <altitude m>"

    def test_incomplete_heading_is_asked_for(self) -> None:
        """ "fly heading seven zero" could be 070/170/270 (BL-B171 U3)."""
        turn = [
            c
            for c in build_candidates("fly heading seven zero", RULES)
            if c.token == "turn_heading"
        ]
        assert turn and all("heading_deg" not in c.slots for c in turn)
        assert all(c.partial is not None for c in turn)

    def test_heard_letters_render_as_spoken(self) -> None:
        found = build_candidates("set mark snail bravo victor to task nine", RULES)
        snail = next(c for c in found if c.token == "set_mark_snail")
        assert snail.slots["letter1"] == "B"
        assert snail.line.startswith("set mark snail bravo victor")

    def test_speed_value_renders_as_its_number(self) -> None:
        found = build_candidates("display two five zero", RULES)
        speed = next(c for c in found if c.token == "set_speed")
        assert speed.line == "speed 250"


class TestNeverOffered:
    @pytest.mark.parametrize(
        "text", ["you", "no have controls", "you will have", "i have control"]
    )
    def test_handover_is_never_a_candidate(self, text: str) -> None:
        """User answer 3 (2026-12-18): a lone "you" is "say again"."""
        assert not set(_tokens(text)) & EXCLUDED_TOKENS

    @pytest.mark.parametrize(
        "text", ["Subs by www.zeoranger.co.uk", "uh", "you", "hit", "save"]
    )
    def test_noise_offers_nothing(self, text: str) -> None:
        assert build_candidates(text, RULES) == ()

    def test_engage_boresight_is_never_a_candidate(
        self,
    ) -> None:
        """Exact-verb-only commands are never a guess --
        the brain pick must not offer "engage boresight" even for a
        clip that sounds like it."""
        found = build_candidates("engaje boresight", ())
        assert found == ()

    def test_over_long_clip_offers_nothing(self) -> None:
        text = "altitude " + " ".join(f"w{k}" for k in range(MAX_WORDS))
        assert build_candidates(text, RULES) == ()


class TestPhraseTemplates:
    def test_clock_family_without_an_hour_asks_for_the_clock(self) -> None:
        found = build_candidates("scam xx o'clock", DIRECTIONS)
        clock = [c for c in found if c.partial is not None]
        assert clock and clock[0].partial is not None
        assert clock[0].partial["missing"] == ["clock"]
        assert "<hour>" in clock[0].line

    def test_at_most_max_candidates(self) -> None:
        many = tuple(_rule(f"r{k}", f"altitude{k} <a:quantity>") for k in range(20))
        assert len(build_candidates("altitude five", many)) <= MAX_CANDIDATES


class TestOnlyWhenNothingResolved:
    @pytest.mark.parametrize(
        "text",
        [
            "fly heading one two zero",  # exact
            "altitude",  # partial: "say again altitude"
            "Petrovich, heading one two zero",  # addressed
            "and develop a clock",  # step 3b by sound
        ],
    )
    def test_resolved_clips_carry_no_candidates(self, text: str) -> None:
        assert match_transcript(text, RULES).pick_candidates == ()

    def test_unplaced_clip_carries_wire_candidates(self) -> None:
        result = match_transcript("heading one two zero", RULES)
        assert result.token is None and result.partial is None
        first = result.pick_candidates[0]
        assert first["id"] == "c1"
        assert first["token"] == "turn_heading"
        assert first["slots"] == {"heading_deg": 120, "verb": first["line"].split()[0]}
        assert "partial" not in first

    def test_wire_ids_are_positional(self) -> None:
        rows = to_wire(build_candidates("heading one two zero", RULES))
        assert [r["id"] for r in rows] == [f"c{k}" for k in range(1, len(rows) + 1)]


class TestPollRow:
    def _event(self, **kwargs: object) -> TranscriptEvent:
        return TranscriptEvent(
            transcript="x",
            confidence=0.8,
            token=None,
            match_ratio=0.0,
            verb_anchored=False,
            ambiguous=False,
            t_wall=0.0,
            **kwargs,  # type: ignore[arg-type]
        )

    def test_absent_when_empty(self) -> None:
        assert "pick_candidates" not in self._event().to_dict()

    def test_present_when_set(self) -> None:
        row = {"id": "c1", "line": "altitude 50", "token": "set_altitude", "slots": {}}
        assert self._event(pick_candidates=(row,)).to_dict()["pick_candidates"] == [row]
