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

from belief.ptt_hold import PttHoldGate
from belief.speech_worker import SpeechWorker
from rules.actions import WingmanScope
from rules.engine import RuleSet, run_rule, run_trigger_handlers
from rules.gates import RADIO_CATEGORIES
from rules.sandbox import RuleSandbox
from wingbrain.radio_client import RADIO_CHECK_IN, RadioClient, member_id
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


class WingmanSpeech:
    """Deliver queued wingman transmissions after the player releases PTT."""

    def __init__(
        self, client: RadioClient, ptt_gate: PttHoldGate | None = None
    ) -> None:
        self._client = client
        self._worker = SpeechWorker(None, ptt_gate=ptt_gate)

    def open(self) -> None:
        self._worker.open()

    def close(self) -> None:
        self._worker.interrupt()
        self._worker.close()

    def say(self, number: int, text: str, kind: str) -> None:
        self._worker.drain_results()
        self._worker.enqueue(
            text,
            False,
            None,
            None,
            delivery=lambda: self._client.transmit(
                member_id(number), text, {"kind": kind}
            ),
        )


class WingmanRadio:
    """Runs radio commands and wingman triggers through the rules and speaks
    the wingmen's answers. `rule_set` is read on every call, so a rules
    reload is seen at once."""

    def __init__(
        self,
        rule_set: Callable[[], RuleSet],
        sandbox: RuleSandbox,
        scope: WingmanScope,
        say: Callable[[int, str, str], None] | None,
        aircraft_type: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._rule_set = rule_set
        self._sandbox = sandbox
        self._scope = scope
        self._speak = say
        self._aircraft_type = aircraft_type

    def token_for(
        self, transcript: str, token: str | None, ambiguous: bool
    ) -> str | None:
        if token == RADIO_CHECK_IN and not ambiguous:
            return token
        rule = self._rule_set().rules.get(token) if token is not None else None
        if ambiguous or rule is None or rule.category not in RADIO_CATEGORIES:
            logger.info('radio: "%s" not understood, dropped', transcript)
            return None
        return rule.id

    def command(
        self,
        transcript: str,
        token: str | None,
        ambiguous: bool,
        slots: dict[str, int | str] | None,
        recipients: frozenset[int] | None = None,
    ) -> bool:
        """Run a received command and transmit the addressed wingmen's readbacks."""
        token = self.token_for(transcript, token, ambiguous)
        if token is None:
            return False
        logger.info('radio: "%s" -> %s', transcript, token)
        if token == RADIO_CHECK_IN:
            for number in sorted(recipients or ()):
                self._say(number, f"{callsign(number)}.", "readback")
            return False
        self._scope.begin(recipients=recipients)
        try:
            outcome = run_rule(
                self._rule_set(), token, slots, self._sandbox, self._aircraft_type()
            )
        finally:
            numbers = self._scope.end()
        if outcome.error:
            return True
        if not numbers:
            logger.info("radio: %s reached no wingman, nobody answers", token)
            return False
        numbers.sort()
        for number, text in zip(numbers, readback(numbers, outcome.lines), strict=True):
            self._say(number, text, "readback")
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
            self._say(number, text, "trigger")
        return [], outcome.error

    def _say(self, number: int, text: str, kind: str) -> None:
        logger.info("wingman says: %s", text)
        if self._speak is not None:
            self._speak(number, text, kind)
