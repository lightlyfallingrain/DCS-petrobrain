"""The wingmen on the radio (`[[WB-4]]`, `plans/wb-4-radio-commands/plan.md`):
radio commands run as `wingman`-category rules, wingman triggers run their
`wingman`-role rules, and what those rules say is spoken by the wingmen in
their own voice, flight number first.

Runs on the crew poll thread, where the rule sandbox and the wingbrain
manager live. A radio command is never Petrovich's: nothing here reaches
his speech, his brain or his "say again" -- except `wingman-lost`, whose
lines he speaks, because the lost wingman cannot."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Protocol

from belief.ptt_hold import PttHoldGate
from belief.speech_worker import SpeechWorker
from rules.actions import WingmanScope
from rules.engine import RuleSet, run_rule, run_trigger_handlers
from rules.gates import RADIO_CATEGORIES
from rules.sandbox import RuleSandbox
from wingbrain.triggers import WINGMAN_LOST

logger = logging.getLogger(__name__)

#: Spoken flight numbers. A flight has at most 16 members.
_CALLSIGNS: tuple[str, ...] = (
    "Zero",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
    "Thirteen",
    "Fourteen",
    "Fifteen",
    "Sixteen",
)

#: `/speak`'s voice role for the wingmen.
WINGMAN_VOICE = "wingman"


def callsign(number: int) -> str:
    return _CALLSIGNS[number] if 0 <= number < len(_CALLSIGNS) else str(number)


def readback(numbers: list[int], lines: list[str]) -> list[str]:
    """What the wingmen say: the first reads back in full, flight number
    first; each other answers with its number (`docs/concept/wingbrain.md`,
    "Commands from player")."""
    if not numbers:
        return []
    first = callsign(numbers[0])
    said = " ".join(line.strip() for line in lines if line.strip())
    out = [f"{first}, {said}" if said else f"{first}."]
    out.extend(f"{callsign(number)}." for number in numbers[1:])
    return out


class VoicedSpeechClient(Protocol):
    """`AudioAdapterClient.push_speech` with its voice role."""

    def push_speech(
        self,
        text: str,
        urgent: bool,
        correlation_id: str | None = None,
        voice: str | None = None,
    ) -> None: ...


class _WingmanVoiceClient:
    """`SpeechClient` that speaks in the wingman voice. `stop` does nothing:
    audio-adapter's stop silences every voice, and a wingman never cuts
    Petrovich off."""

    def __init__(self, client: VoicedSpeechClient) -> None:
        self._client = client

    def push_speech(
        self, text: str, urgent: bool, correlation_id: str | None = None
    ) -> None:
        self._client.push_speech(text, urgent, correlation_id, voice=WINGMAN_VOICE)

    def stop(self) -> None:
        return


class WingmanSpeech:
    """The wingmen's mouth: its own `SpeechWorker`, so a readback is never
    pushed from the poll thread and waits, like Petrovich's speech, while
    the player holds the talk control. `client` is the `AudioAdapterClient`."""

    def __init__(
        self, client: VoicedSpeechClient, ptt_gate: PttHoldGate | None = None
    ) -> None:
        self._worker = SpeechWorker(_WingmanVoiceClient(client), ptt_gate=ptt_gate)

    def open(self) -> None:
        self._worker.open()

    def close(self) -> None:
        self._worker.close()

    def say(self, text: str) -> None:
        # Nothing reads the worker's per-line results for the wingmen;
        # draining keeps them from piling up.
        self._worker.drain_results()
        self._worker.drain_dropped()
        self._worker.enqueue(text, False, None, None)


class WingmanRadio:
    """Runs radio commands and wingman triggers through the rules and speaks
    the wingmen's answers. `rule_set` is read on every call, so a rules
    reload is seen at once."""

    def __init__(
        self,
        rule_set: Callable[[], RuleSet],
        sandbox: RuleSandbox,
        scope: WingmanScope,
        say: Callable[[str], None] | None,
        aircraft_type: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._rule_set = rule_set
        self._sandbox = sandbox
        self._scope = scope
        self._speak = say
        self._aircraft_type = aircraft_type

    def command(
        self,
        transcript: str,
        token: str | None,
        ambiguous: bool,
        slots: dict[str, int | str] | None,
    ) -> bool:
        """One radio transcript. Not understood, or no wingman to answer, is
        logged and dropped. Returns `True` when the rule failed (a rule-file
        error, announced like any other)."""
        rule_set = self._rule_set()
        rule = rule_set.rules.get(token) if token is not None else None
        if ambiguous or rule is None or rule.category not in RADIO_CATEGORIES:
            logger.info('radio: "%s" not understood, dropped', transcript)
            return False
        logger.info('radio: "%s" -> %s', transcript, token)
        self._scope.begin()
        try:
            outcome = run_rule(
                rule_set, rule.id, slots, self._sandbox, self._aircraft_type()
            )
        finally:
            numbers = self._scope.end()
        if outcome.error:
            return True
        if not numbers:
            logger.info("radio: %s reached no wingman, nobody answers", token)
            return False
        for text in readback(numbers, outcome.lines):
            self._say(text)
        return False

    def trigger(self, trigger: str, number: int) -> tuple[list[str], bool]:
        """Runs the `wingman`-role rules bound to `trigger` for wingman
        `number`; that wingman speaks their lines. Returns the lines
        Petrovich speaks instead (`wingman-lost`) and whether a rule
        failed."""
        lost = trigger == WINGMAN_LOST
        self._scope.begin(number, lost=lost)
        try:
            outcome = run_trigger_handlers(
                self._rule_set(),
                trigger,
                "wingman",
                self._sandbox,
                self._aircraft_type(),
            )
        finally:
            self._scope.end()
        if lost:
            return outcome.lines, outcome.error
        for text in readback([number], outcome.lines) if outcome.lines else []:
            self._say(text)
        return [], outcome.error

    def _say(self, text: str) -> None:
        logger.info("wingman says: %s", text)
        if self._speak is not None:
            self._speak(text)
