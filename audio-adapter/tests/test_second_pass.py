"""`[[BL-B175]]` Stage 3 (`plans/bl-b175-whisper-vocabulary/plan.md`): the targeted second
whisper pass -- when it fires (T1-T3), what it is prompted with, and when its result is used.
Rule patterns hand-copied from body-layer (module independence), via `test_template_pick`.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from test_template_pick import RULES, SNAIL, TURN
from test_transcribe_api import _FakeTTSEngine, _NullSink, _post, _read_jsonl, _wav_b64

from clip_log import ClipLogWriter
from command_matcher import MatchResult, match_transcript
from rule_patterns import RuleRegistry, rule_anchor_words
from second_pass import SecondPass, choose, plan_second_pass, targeted_prompt
from server import TTSAdapterServer
from stt_engine import STTRecognitionError, Transcript
from transcript_queue import TranscriptQueue

_ANCHORS = rule_anchor_words(RULES)


def _match(text: str) -> MatchResult:
    return match_transcript(text, rules=RULES, anchor_words=_ANCHORS)


def _plan(text: str) -> tuple[str, str, str] | None:
    found = plan_second_pass(_match(text), RULES)
    return None if found is None else (found.trigger, found.rule.id, found.kind)


class TestTriggers:
    def test_t1_a_complete_letter_command_always_gets_the_second_pass(self) -> None:
        assert _plan("set mark snail alpha zulu one") == (
            "letters",
            "set_mark_snail",
            "letter",
        )

    def test_t2_a_missing_number_slot(self) -> None:
        assert _plan("turn heading") == ("missing", "turn_heading", "number")
        assert _plan("altitude") == ("missing", "set_altitude", "number")

    def test_t2_a_missing_letter_wins_over_a_missing_number(self) -> None:
        assert _plan("set mark snail") == ("missing", "set_mark_snail", "letter")

    def test_t2_only_the_number_missing(self) -> None:
        assert _plan("set mark nail bravo yankee") == (
            "missing",
            "set_mark_snail",
            "number",
        )

    def test_t3_best_pick_candidate_is_a_letter_rule(self) -> None:
        match = _match("set mock snail alfa brave oh one")
        assert match.token is None and match.partial is None
        assert match.pick_candidates[0]["token"] == "set_mark_snail"
        assert _plan("set mock snail alfa brave oh one") == (
            "pick",
            "set_mark_snail",
            "letter",
        )

    @pytest.mark.parametrize(
        "text",
        [
            "turn heading one two zero",  # complete number command
            "fence out",  # bare words, no value
            "petrovich what do you see",  # addressed: the brain's
            "scan left",  # legacy phrase token, not a rule
            "turn",  # missing value is an inline word set (left|right)
        ],
    )
    def test_never_fires(self, text: str) -> None:
        assert _plan(text) is None

    def test_an_addressed_clip_never_fires_even_with_a_letter_rule_partial(
        self,
    ) -> None:
        match = _match("set mark snail")
        assert plan_second_pass(replace(match, addressed=True), RULES) is None


class TestTargetedPrompt:
    def test_letter_rule_gets_its_words_the_alphabet_and_digits(self) -> None:
        prompt = targeted_prompt(SNAIL)
        assert prompt.startswith(
            "Helicopter crew intercom, pilot to gunner. set mark snail "
        )
        words = prompt.rstrip(".").split()
        assert {"alpha", "juliett", "xray", "zulu", "zero", "nine", "dash"} <= set(
            words
        )

    def test_number_rule_gets_no_alphabet(self) -> None:
        words = targeted_prompt(TURN).rstrip(".").split()
        assert "heading" in words and "zero" in words and "niner" in words
        assert "alpha" not in words and "dash" not in words

    def test_nothing_outside_the_rule_and_its_value_words(self) -> None:
        words = set(targeted_prompt(TURN).rstrip(".").split())
        assert "scan" not in words and "snail" not in words


class TestChoose:
    _PLAN = SecondPass("letters", SNAIL, "letter")

    def test_pass_two_used_when_it_matches_the_same_rule_completely(self) -> None:
        first = _match("set mark snail alpha zulu one")
        second = _match("set mark snail bravo yankee one")
        chosen, used = choose(first, second, self._PLAN)
        assert used and chosen is second

    def test_pass_one_kept_when_pass_two_is_partial(self) -> None:
        first = _match("set mark snail alpha zulu one")
        second = _match("set mark snail")
        assert choose(first, second, self._PLAN) == (first, False)

    def test_pass_one_kept_when_pass_two_matches_another_rule(self) -> None:
        first = _match("set mark snail")
        second = _match("fence out")
        assert choose(first, second, self._PLAN) == (first, False)


# --- wired into POST /transcribe -------------------------------------------------------------


class _ScriptedEngine:
    """Returns `texts[i]` on the i-th call and records each call's prompt override."""

    def __init__(self, *texts: str, fail_second: bool = False) -> None:
        self.texts = list(texts)
        self.prompts: list[str | None] = []
        self.fail_second = fail_second

    def transcribe(self, wav: bytes, prompt: str | None = None) -> Transcript:
        self.prompts.append(prompt)
        if self.fail_second and len(self.prompts) == 2:
            raise STTRecognitionError("second pass failed (test double)")
        return Transcript(
            text=self.texts[len(self.prompts) - 1], confidence=0.9, engine="fake"
        )


def _transcribe(
    engine: _ScriptedEngine, tmp_path: Path
) -> tuple[list[dict[str, object]], dict[str, object]]:
    registry = RuleRegistry()
    registry.swap(RULES, "v1")
    queue = TranscriptQueue()
    clip_log = ClipLogWriter(tmp_path)
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=engine,
        transcript_queue=queue,
        rule_registry=registry,
        clip_log=clip_log,
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _ = _post(server, "/transcribe", {"wav_b64": _wav_b64()})
        assert status == 200
    finally:
        server.close()
        thread.join(timeout=5)
    events = [json.loads(json.dumps(e.to_dict())) for e in queue.drain_all()]
    (row,) = _read_jsonl(clip_log.directory / "clips.jsonl")
    return events, row


def test_server_sends_pass_two_when_it_completes_the_command(tmp_path: Path) -> None:
    engine = _ScriptedEngine("set mark snail", "set mark snail bravo yankee two nine")
    (event,), row = _transcribe(engine, tmp_path)
    assert engine.prompts[0] is None
    assert engine.prompts[1] == targeted_prompt(SNAIL)
    assert event["token"] == "set_mark_snail"
    assert event["transcript"] == "set mark snail bravo yankee two nine"
    assert event["slots"]["letter1"] == "B"  # type: ignore[index]
    # The clip row describes pass 1, and pass 2 beside it.
    assert row["transcript"] == "set mark snail"
    second = row["second_pass"]
    assert isinstance(second, dict)
    assert second["trigger"] == "missing" and second["used"] is True
    assert second["token"] == "set_mark_snail"


def test_server_keeps_pass_one_when_pass_two_does_not_complete_it(
    tmp_path: Path,
) -> None:
    engine = _ScriptedEngine("set mark snail", "fence out")
    (event,), row = _transcribe(engine, tmp_path)
    assert event["token"] is None
    assert event["partial"] is not None
    assert event["transcript"] == "set mark snail"
    assert row["second_pass"]["used"] is False  # type: ignore[index]


def test_server_keeps_pass_one_when_pass_two_fails(tmp_path: Path) -> None:
    engine = _ScriptedEngine("set mark snail alpha zulu one", "", fail_second=True)
    (event,), row = _transcribe(engine, tmp_path)
    assert event["token"] == "set_mark_snail"
    assert event["slots"]["letter1"] == "A"  # type: ignore[index]
    assert row["second_pass"]["used"] is False  # type: ignore[index]
    assert "error" in row["second_pass"]  # type: ignore[operator]


def test_server_runs_one_pass_when_nothing_triggers(tmp_path: Path) -> None:
    """Shown red by forcing `plan_second_pass` to always fire: two calls then."""
    engine = _ScriptedEngine("turn heading one two zero")
    (event,), row = _transcribe(engine, tmp_path)
    assert engine.prompts == [None]
    assert event["token"] == "turn_heading"
    assert row["second_pass"] is None
