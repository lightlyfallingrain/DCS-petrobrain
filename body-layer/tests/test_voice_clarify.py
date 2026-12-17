"""`[[BL-B171]]` Amendment 1, item 4 (`plans/bl-b171-short-fuzzy/plan.md`):
a step-3 tie between different commands asks "which one?" instead of a
yes/no confirm; an I/you tie is a plain "say again"; every arrow of the
plan's Co-moving Fields table for `_pending_clarification`.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

`alternatives` are built by hand in the shape `audio-adapter`'s
`MatchResult.alternatives` carries (module independence)."""

from __future__ import annotations

import io

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.voice_clarify import (
    Alternative,
    PendingClarification,
    choose_alternative,
    render_clarify_ask,
)
from belief.voice_commands import PendingConfirmation
from belief.voice_repair import REPAIR_HEARD_BUFFER_S, REPAIR_HOLD_S, PendingRepair

SCAN = Alternative("scan_far_left", {}, "scan")
REPORT = Alternative("report_far_left", {}, "report")
I_HAVE = Alternative("i_have_controls", {}, "i")
YOU_HAVE = Alternative("you_have_controls", {}, "you")


class _Console(CrewConsole):
    """Records dispatched commands instead of running handlers."""

    def __init__(self) -> None:
        super().__init__(store=ContactStore())
        self.output = io.StringIO()
        self.dispatched: list[tuple[str, dict[str, int | str] | None]] = []
        self.rows: list[dict[str, object]] = []
        self.transcript_log = self.rows.append

    def handle_command(  # type: ignore[override]
        self,
        token: str,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        ptt_release_wall: float | None = None,
    ) -> list[str]:
        if token == "say_again":
            return super().handle_command(token, now_sim, slots, correlation_id)
        self.dispatched.append((token, slots))
        return ["Done."]


def _say(
    console: _Console,
    text: str,
    now: float,
    *,
    token: str | None = None,
    ambiguous: bool = False,
    alternatives: tuple[Alternative, ...] = (),
    addressed: bool = False,
    confidence: float = 0.85,
    match_step: str | None = None,
) -> list[str]:
    return console.handle_transcript(
        text,
        confidence,
        token,
        0.7 if token else 0.0,
        token is not None,
        ambiguous,
        now,
        addressed=addressed,
        match_step=match_step,
        alternatives=alternatives,
    )


def _asked(now: float = 10.0) -> _Console:
    console = _Console()
    lines = _say(
        console,
        "uh far left",
        now,
        token="scan_far_left",
        ambiguous=True,
        alternatives=(SCAN, REPORT),
        match_step="sound",
    )
    assert lines == ["Scan or report?"]
    return console


class TestPure:
    def test_ask_wording(self) -> None:
        assert render_clarify_ask((SCAN, REPORT)) == "Scan or report?"
        assert (
            render_clarify_ask((SCAN, REPORT, Alternative("x", {}, "watch")))
            == "Scan, report or watch?"
        )

    def test_reply_picks_one(self) -> None:
        pending = PendingClarification((SCAN, REPORT), "Scan or report?", 99.0)
        assert choose_alternative(pending, "Scan.") == SCAN
        assert choose_alternative(pending, "report") == REPORT
        assert choose_alternative(pending, "skan") == SCAN

    def test_another_command_is_not_an_answer(self) -> None:
        pending = PendingClarification((SCAN, REPORT), "Scan or report?", 99.0)
        assert choose_alternative(pending, "scan right", "scan_right") is None
        assert choose_alternative(pending, "scan", "scan_ahead") == SCAN

    def test_both_or_neither_picks_nothing(self) -> None:
        pending = PendingClarification((SCAN, REPORT), "Scan or report?", 99.0)
        assert choose_alternative(pending, "scan report") is None
        assert choose_alternative(pending, "banana") is None


class TestTheQuestion:
    def test_tie_asks_and_holds(self) -> None:
        console = _asked()
        pending = console._pending_clarification
        assert pending is not None
        assert pending.alternatives == (SCAN, REPORT)
        assert console.dispatched == []
        assert console.rows[-1]["disposition"] == "clarify_ask"
        assert console.rows[-1]["match_step"] == "sound"

    def test_window_counts_from_the_heard_ask(self) -> None:
        console = _asked()
        pending = console._pending_clarification
        assert pending is not None
        assert pending.expires_sim == (
            console.scheduler.busy_until_sim + REPAIR_HEARD_BUFFER_S + REPAIR_HOLD_S
        )

    def test_answer_dispatches_that_command(self) -> None:
        console = _asked()
        _say(console, "report", 12.0)
        assert console.dispatched == [("report_far_left", None)]
        assert console._pending_clarification is None

    def test_other_command_drops_it_and_runs(self) -> None:
        console = _asked()
        _say(console, "scan right", 12.0, token="scan_right")
        assert console._pending_clarification is None
        assert console.dispatched == [("scan_right", None)]

    def test_unrecognised_reply_drops_it(self) -> None:
        console = _asked()
        _say(console, "banana", 12.0)
        assert console._pending_clarification is None
        assert console.dispatched == []

    def test_addressed_drops_it(self) -> None:
        console = _asked()
        _say(console, "Petrovich scan", 12.0, addressed=True)
        assert console._pending_clarification is None
        assert console.dispatched == []

    def test_disregard_drops_it(self) -> None:
        console = _asked()
        assert _say(console, "disregard", 12.0, token="cancel_nevermind") == ["Copy."]
        assert console._pending_clarification is None

    def test_expired_drops_silently(self) -> None:
        console = _asked()
        pending = console._pending_clarification
        assert pending is not None
        _say(console, "report", pending.expires_sim + 1.0)
        assert console.dispatched == []
        assert console._pending_clarification is None

    def test_pilot_say_again_repeats_and_restarts(self) -> None:
        console = _asked()
        lines = _say(console, "say again", 12.0, token="say_again")
        assert lines == ["Scan or report?"]
        assert console._pending_clarification is not None

    def test_low_confidence_keeps_todays_path(self) -> None:
        console = _Console()
        _say(
            console,
            "uh far left",
            10.0,
            token="scan_far_left",
            ambiguous=True,
            alternatives=(SCAN, REPORT),
            confidence=0.2,
        )
        assert console._pending_clarification is None


class TestOneQuestionAtATime:
    def test_new_question_clears_the_others(self) -> None:
        console = _Console()
        console._pending_confirmation = PendingConfirmation(
            token="x", description="x", pending_since_sim=9.0
        )
        console._pending_repair = PendingRepair(
            rule="r",
            held={},
            missing=("x",),
            label="x",
            lead=(),
            ask_text="",
            asks=1,
            expires_sim=99.0,
        )
        _say(
            console,
            "uh far left",
            10.0,
            token="scan_far_left",
            ambiguous=True,
            alternatives=(SCAN, REPORT),
        )
        assert console._pending_clarification is not None
        assert console._pending_confirmation is None
        assert console._pending_repair is None
        assert console._pending_target_choice is None


class TestControls:
    def test_i_you_tie_is_say_again(self) -> None:
        """User: *"In "have controls" case just "say again"."*"""
        console = _Console()
        lines = _say(
            console,
            "have controls",
            10.0,
            token="i_have_controls",
            ambiguous=True,
            alternatives=(I_HAVE, YOU_HAVE),
            match_step="likely",
        )
        assert lines == ["Say again?"]
        assert console._pending_clarification is None
        assert console._pending_confirmation is None
        assert console.dispatched == []


class TestExactPathTieUnchanged:
    def test_ambiguous_without_alternatives_still_confirms(self) -> None:
        console = _Console()
        _say(
            console, "ten twelve o clock", 10.0, token="report_clock_10", ambiguous=True
        )
        assert console._pending_clarification is None
        assert console._pending_confirmation is not None


class TestWireParse:
    def test_alternatives_all_or_nothing(self) -> None:
        from body import _parse_alternatives

        good = {"token": "scan_far_left", "slots": {}, "word": "scan"}
        other = {"token": "report_far_left", "slots": {}, "word": "report"}
        assert len(_parse_alternatives([good, other])) == 2
        assert _parse_alternatives([good]) == ()
        assert _parse_alternatives([good, other, good, other]) == ()
        assert _parse_alternatives([good, {**other, "word": "x" * 500}]) == ()
        assert _parse_alternatives([good, "junk"]) == ()
        assert _parse_alternatives(None) == ()

    def test_match_step_closed_set(self) -> None:
        from body import _repair_kwargs

        assert _repair_kwargs({"match_step": "sound"})["match_step"] == "sound"
        assert "match_step" not in _repair_kwargs({"match_step": "<script>"})
        assert "match_step" not in _repair_kwargs({"match_step": 3})

    def test_ordinary_row_logs_its_step(self) -> None:
        console = _Console()
        _say(console, "scan right", 10.0, token="scan_right", match_step="exact")
        assert console.rows[-1]["match_step"] == "exact"
