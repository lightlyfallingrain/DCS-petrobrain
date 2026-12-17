"""`[[BL-B166]]` Stage 2 (`plans/bl-b166-command-repair/plan.md`): the
adapter reports a half-heard command (`partial`) and every way a reply
could be part of a long command (`continuations`); it holds no state.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

from test_likely_template import RULES

from command_matcher import match_transcript
from transcript_queue import TranscriptEvent


def _partial(text: str) -> dict[str, object]:
    result = match_transcript(text, RULES)
    assert result.partial is not None, text
    assert result.token is None
    assert result.verb_anchored
    return dict(result.partial)


def _covering(text: str, rule: str, asked: str) -> list[dict[str, object]]:
    result = match_transcript(text, RULES)
    return [
        dict(c)
        for c in result.continuations
        if c["rule"] == rule and asked in c["covers"]  # type: ignore[operator]
    ]


class TestPartial:
    def test_snail_digits_garbled(self) -> None:
        """The diagram's example: the letters were heard, the digits not."""
        partial = _partial("set mark snail charlie uniform five banana won")
        assert partial["rule"] == "set_mark_snail"
        assert partial["holdable"] is True
        assert partial["missing"] == ["digits"]
        assert partial["held"] == {"letter1": "C", "letter2": "U"}
        assert partial["label"] == "rest"
        assert partial["lead"] == [
            {"kind": "word", "text": "mark"},
            {"kind": "word", "text": "snail"},
            {"kind": "letter", "text": "C"},
            {"kind": "letter", "text": "U"},
        ]
        assert partial["garbled"] == ["five", "banana", "won"]

    def test_snail_digits_absent(self) -> None:
        partial = _partial("set mark snail charlie uniform")
        assert partial["missing"] == ["digits"]
        assert partial["garbled"] == []

    def test_bearing_garbled_names_bearing(self) -> None:
        """ "say again bearing" (user's example); the held distance stays."""
        partial = _partial("set mark from waypoint two bearing banana distance two km")
        assert partial["missing"] == ["bearing_deg"]
        assert partial["label"] == "bearing"
        assert partial["held"] == {
            "origin_kind": "waypoint",
            "origin_index": 2,
            "anchor": "bearing",
            "distance": 2000,
        }
        assert partial["lead"] == [
            {"kind": "word", "text": "mark"},
            {"kind": "word", "text": "from"},
            {"kind": "word", "text": "waypoint"},
            {"kind": "number", "text": "2"},
        ]

    def test_short_rule_is_not_holdable(self) -> None:
        partial = _partial("turn heading tree one")
        assert partial["rule"] == "turn_heading"
        assert partial["holdable"] is False
        assert partial["label"] == "heading"

    def test_number_opening_rule_still_applies(self) -> None:
        partial = _partial("six mark snail bravo victor banana")
        assert partial["rule"] == "set_mark_snail"

    def test_two_templates_fit_equally_is_no_partial(self) -> None:
        """ "set mark <garbage>" fits both set-mark forms -- never pick."""
        assert match_transcript("set mark banana", RULES).partial is None

    def test_loosely_heard_fixed_word_is_no_partial(self) -> None:
        """ "charlie" passes the 0.5 repair floor for "altitude"; a partial
        needs its fixed words heard clearly."""
        assert match_transcript("charlie uniform banana", RULES).partial is None

    def test_missing_opening_is_no_partial(self) -> None:
        """ "bearing 315" is not a `turn heading` whose verb went missing."""
        assert match_transcript("bearing three one five", RULES).partial is None

    def test_resolved_command_has_no_partial(self) -> None:
        assert (
            match_transcript(
                "set mark snail charlie uniform five three one", RULES
            ).partial
            is None
        )


class TestContinuations:
    def test_user_snail_replies(self) -> None:
        """All three of the user's forms after "…say again rest"."""
        for reply in (
            "snail charlie uniform five three one",
            "charlie uniform five three one",
            "five three one",
        ):
            found = _covering(reply, "set_mark_snail", "digits")
            assert len(found) == 1, reply
            assert found[0]["slots"]["digits"] == "5-3-1"  # type: ignore[index]

    def test_bearing_reply(self) -> None:
        found = _covering("bearing three one five", "set_mark_from", "bearing_deg")
        assert found == [
            {
                "rule": "set_mark_from",
                "slots": {"anchor": "bearing", "bearing_deg": 315},
                "covers": ["anchor", "bearing_deg"],
                "ratio": 1.0,
            }
        ]

    def test_bare_number_also_reads_as_other_values(self) -> None:
        """ "three one five" fits several places; body-layer picks by what it
        asked for, so the adapter lists them all."""
        result = match_transcript("three one five", RULES)
        covers = {tuple(c["covers"]) for c in result.continuations}  # type: ignore[arg-type]
        assert ("bearing_deg",) in covers
        assert ("origin_index",) in covers

    def test_loose_word_never_sets_a_letter(self) -> None:
        """ "bearing" scored 0.5 against IRSA "tango" before the repair floor."""
        result = match_transcript("bearing three one five", RULES)
        assert not any(c["rule"] == "set_mark_snail" for c in result.continuations)

    def test_short_rules_have_no_continuations(self) -> None:
        result = match_transcript("heading three one five", RULES)
        assert not any(c["rule"] == "turn_heading" for c in result.continuations)

    def test_exact_match_carries_none(self) -> None:
        result = match_transcript(
            "set mark snail charlie uniform five three one", RULES
        )
        assert result.continuations == ()


def test_wire_row_carries_both() -> None:
    result = match_transcript("set mark snail charlie uniform", RULES)
    row = TranscriptEvent(
        transcript="x",
        confidence=0.9,
        token=result.token,
        match_ratio=result.match_ratio,
        verb_anchored=result.verb_anchored,
        ambiguous=result.ambiguous,
        t_wall=0.0,
        partial=result.partial,
        continuations=result.continuations,
    ).to_dict()
    assert row["partial"]["rule"] == "set_mark_snail"
    assert isinstance(row["continuations"], list)


def test_more_heard_wins_the_tie() -> None:
    """DoD card check: "turn heading banana" fits both `turn_heading` (heard
    "turn" as its verb value and "heading") and `turn <left|right>` (heard
    "turn" only) -- the first is the command, so "say again heading"."""
    from test_likely_template import _rule

    turn_relative = _rule(
        "turn_heading_relative", "turn <direction:left|right> [<degrees:angle>]"
    )
    turn_heading = _rule(
        "turn_heading", "<verb:turn|fly> heading <heading_deg:heading>"
    )
    result = match_transcript("turn heading banana", (turn_relative, turn_heading))
    assert result.partial is not None
    assert result.partial["rule"] == "turn_heading"
    assert result.partial["label"] == "heading"
