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
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from aircraft_client import AircraftLayerError
from belief.ptt_hold import PttHoldGate
from belief.speech_worker import SpeechWorker
from rules.actions import RadioRuleActions, WingmanScope
from rules.engine import (
    DelayedDelivery,
    RuleSet,
    TriggerOutcome,
    run_radio_readback,
    run_rule,
    run_trigger_handlers,
)
from rules.gates import RADIO_CATEGORIES
from rules.sandbox import RuleSandbox
from wingbrain.auto_status import Claim, Complete
from wingbrain.formation import valid_formation
from wingbrain.radio_client import (
    RADIO_CHECK_IN,
    RadioClient,
    RadioCommand,
    RadioContactCall,
    RadioMarkCall,
    RadioReception,
    member_id,
)
from wingbrain.radio_replies import (
    PLAYBACK_TIMEOUT_S,
    ReadbackContinuation,
    WingmanReplies,
)
from wingbrain.status import status_report
from wingbrain.triggers import WINGMAN_LOST

if TYPE_CHECKING:
    from wingbrain.contact_radio import ContactRadio

logger = logging.getLogger(__name__)
_STATUS = "wingman_status"
_COVER_ME = "wingman_cover_me"
_BINGO_ACK = "wingman_bingo_ack"
_TARGET_RULES = frozenset({"wingman_set_target", "wingman_engage"})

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


def _speech_data(number: int, text: str, kind: str) -> dict[str, object]:
    data: dict[str, object] = {"kind": kind}
    if text.strip().removesuffix(".") == callsign(number):
        data["callsign_only"] = True
    return data


class WingmanSpeech:
    """Deliver queued wingman transmissions after the player releases PTT."""

    def __init__(
        self, client: RadioClient, ptt_gate: PttHoldGate | None = None
    ) -> None:
        self._client = client
        self._worker = SpeechWorker(None, ptt_gate=ptt_gate)
        self._lock = Lock()
        self._triggers: dict[str, tuple[int, float]] = {}
        self._completions: dict[str, Complete] = {}

    def open(self) -> None:
        self._worker.open()

    def close(self) -> None:
        self._worker.interrupt()
        self._worker.close()

    def say(
        self,
        number: int,
        text: str,
        kind: str,
        *,
        claim: Claim | None = None,
        done: Complete | None = None,
    ) -> None:
        correlation_id = uuid4().hex
        with self._lock:
            self._triggers[correlation_id] = (number, monotonic() + PLAYBACK_TIMEOUT_S)
            if done is not None:
                self._completions[correlation_id] = done

        def deliver() -> None:
            playback_queued = None
            sent = None
            try:
                with self._lock:
                    if correlation_id not in self._triggers:
                        return
                    self._triggers[correlation_id] = (
                        number,
                        monotonic() + PLAYBACK_TIMEOUT_S,
                    )
                if claim is not None and not claim():
                    return
                if done is None:
                    playback_queued = self._client.transmit(
                        member_id(number),
                        text,
                        _speech_data(number, text, kind),
                        correlation_id=correlation_id if kind == "trigger" else None,
                    )
                else:
                    sent = self._client.send(
                        member_id(number),
                        text,
                        _speech_data(number, text, kind),
                        correlation_id=correlation_id,
                        require_epoch=True,
                    )
                    playback_queued = sent is not None and sent.playback_queued
            finally:
                with self._lock:
                    callback = self._completions.pop(correlation_id, None)
                    if playback_queued and correlation_id in self._triggers:
                        self._triggers[correlation_id] = (
                            number,
                            monotonic() + PLAYBACK_TIMEOUT_S,
                        )
                    else:
                        self._triggers.pop(correlation_id, None)
                if callback is not None:
                    callback(sent)

        self._worker.enqueue(text, False, correlation_id, None, delivery=deliver)

    def queue_status(
        self, number: int, text: str, claim: Claim, done: Complete
    ) -> None:
        self.say(number, text, "trigger", claim=claim, done=done)

    def refresh(self) -> list[str]:
        self._worker.drain_results()
        dropped = self._worker.drain_dropped()
        callbacks = []
        with self._lock:
            now = monotonic()
            expired = {
                key for key, (_, deadline) in self._triggers.items() if now >= deadline
            }
            for key in expired.union(dropped):
                self._triggers.pop(key, None)
                callback = self._completions.pop(key, None)
                if callback is not None:
                    callbacks.append(callback)
        for callback in callbacks:
            callback(None)
        return dropped

    def playback_ended(self, correlation_id: str) -> None:
        with self._lock:
            self._triggers.pop(correlation_id, None)

    def reset(self) -> None:
        with self._lock:
            self._triggers.clear()
            callbacks = list(self._completions.values())
            self._completions.clear()
        self._worker.interrupt()
        for callback in callbacks:
            callback(None)

    def ready(self, number: int) -> bool:
        with self._lock:
            return all(
                busy_number != number for busy_number, _ in self._triggers.values()
            )

    def queue_reply(
        self,
        number: int,
        text: str,
        correlation_id: str,
        claim: Callable[[], bool],
        done: Callable[[bool | None], None],
        *,
        expected_frequency_hz: int | None = None,
    ) -> None:
        def deliver() -> None:
            result = None
            try:
                if claim():
                    result = self._client.transmit(
                        member_id(number),
                        text,
                        _speech_data(number, text, "readback"),
                        correlation_id=correlation_id,
                        expected_frequency_hz=expected_frequency_hz,
                    )
            finally:
                done(result)

        self._worker.enqueue(text, False, correlation_id, None, delivery=deliver)


@dataclass
class _RuleRadioReply:
    # Radio actions can speak without superseding a pending flight order.
    recipients: set[int] = field(default_factory=set)
    on_sent: Callable[[int], None] | None = None
    after_readback: ReadbackContinuation | None = None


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
        replies: WingmanReplies | None = None,
        preset_frequency: Callable[[str, int], int | None] | None = None,
        retune: Callable[[int, int, int], None] | None = None,
        status: Callable[[int], str] = lambda _: status_report(None, None),
        acknowledge_bingo: Callable[[RadioCommand], None] | None = None,
        flight_numbers: Callable[[], Iterable[int]] = tuple,
        contacts: ContactRadio | None = None,
        request_formation: Callable[[str], bool] | None = None,
        request_cover_me: Callable[[], None] | None = None,
        receive_mark: Callable[[RadioMarkCall], None] | None = None,
        wingman_type: Callable[[int], str | None] = lambda _: None,
    ) -> None:
        self._rule_set = rule_set
        self._sandbox = sandbox
        self._scope = scope
        self._speak = say
        self._aircraft_type = aircraft_type
        self._replies = replies
        self._preset_frequency = preset_frequency
        self._retune = retune
        self._status = status
        self._acknowledge_bingo = acknowledge_bingo
        self._flight_numbers = flight_numbers
        self._contacts = contacts
        self._request_formation = request_formation
        self._request_cover_me = request_cover_me
        self._receive_mark = receive_mark
        self._wingman_type = wingman_type

    def receive(self, call: RadioReception) -> bool:
        if isinstance(call, RadioMarkCall):
            if self._receive_mark is not None:
                self._receive_mark(call)
            return False
        if isinstance(call, RadioContactCall):
            if self._contacts is not None:
                self._contacts.receive(call)
            return False
        return self.command(
            call.speech,
            call.token,
            False,
            call.slots,
            call.recipients,
            received=call,
        )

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
        *,
        received: RadioCommand | None = None,
    ) -> bool:
        """Run a received command and transmit the addressed wingmen's readbacks."""
        token = self.token_for(transcript, token, ambiguous)
        if token is None:
            self._respond([], [], received)
            return False
        # Wire integers must fit the Lua 5.4 integer type before building a slots table.
        if slots and any(
            type(value) is int and not -(2**63) <= value < 2**63
            for value in slots.values()
        ):
            self._respond([], [], received)
            return False
        logger.info('radio: "%s" -> %s', transcript, token)
        if token == RADIO_CHECK_IN:
            self._respond(sorted(recipients or ()), [], received, check_in=True)
            return False
        if token == _BINGO_ACK:
            if received is not None and self._acknowledge_bingo is not None:
                self._acknowledge_bingo(received)
            return False
        if token == _STATUS:
            reports = {
                number: f"{callsign(number)}, {self._status(number)}"
                for number in sorted(recipients or ())
            }
            if self._replies is not None and received is not None:
                self._replies.start(
                    received, frozenset(reports), lambda reply: reports[reply.number]
                )
            else:
                for number, line in reports.items():
                    self._say(number, line, "readback")
            return False
        if token == _COVER_ME:
            self._cover_me_command(recipients, received)
            return False
        if token in _TARGET_RULES:
            return self._target_command(token, slots, recipients, received)
        # Disengage uses a rejoin goal to stop an individual attack.
        four_heard = (
            received.four_heard
            if received is not None
            and received.addressee == 3
            and token != "wingman_disengage"
            else None
        )
        self._scope.begin(
            recipients=recipients,
            four_heard_element_order=four_heard,
        )
        radio_reply = _RuleRadioReply()
        rule_set = self._rule_set()
        try:
            outcome = run_rule(
                rule_set,
                token,
                slots,
                self._sandbox,
                self._aircraft_type(),
                role="wingman",
                deliver_delayed=self._delayed_delivery(),
                radio_actions=self._radio_actions(
                    received, radio_reply, rule_set, token
                )
                if received is not None
                else None,
            )
        finally:
            numbers = self._scope.end()
        if outcome.error or (
            outcome.trigger_error
            and (
                radio_reply.on_sent is not None
                or radio_reply.after_readback is not None
            )
        ):
            self._respond([], [], received)
            return True
        if self._contacts is not None:
            self._contacts.supersede(numbers)
        replies = set(numbers if four_heard is None else (n for n in numbers if n == 3))
        replies.update(radio_reply.recipients)
        if not replies:
            logger.info("radio: %s reached no wingman, nobody answers", token)
        self._respond(
            sorted(replies),
            outcome.lines,
            received,
            on_sent=radio_reply.on_sent,
            after_readback=radio_reply.after_readback,
        )
        return False

    def _cover_me_command(
        self,
        recipients: frozenset[int] | None,
        received: RadioCommand | None,
    ) -> None:
        flight = frozenset(self._flight_numbers())
        addressed = flight if recipients is None else recipients & flight
        if not addressed:
            self._respond([], [], received)
            return

        line = "Unable to send cover request."
        if self._request_cover_me is not None:
            try:
                # The stock shortcut addresses the flight even when this
                # transmission reached only one wingman.
                self._request_cover_me()
            except AircraftLayerError as exc:
                logger.warning("cover request not sent: %s", exc)
            else:
                line = "Requested cover from the flight."
        self._respond(sorted(addressed), [line], received)

    def _target_command(
        self,
        token: str,
        slots: dict[str, int | str] | None,
        recipients: frozenset[int] | None,
        received: RadioCommand | None,
    ) -> bool:
        # Keep a combined selection and its engage scoped to one recipient.
        readbacks: dict[int, tuple[str, ...]] = {}
        contacts = self._contacts
        error = False
        for number in sorted(
            self._flight_numbers() if recipients is None else recipients
        ):
            if contacts is not None:
                contacts.supersede((number,))
            self._scope.begin(number, recipients=frozenset({number}))
            try:
                outcome = run_rule(
                    self._rule_set(),
                    token,
                    slots,
                    self._sandbox,
                    self._aircraft_type(),
                    role="wingman",
                    deliver_delayed=self._delayed_delivery(),
                )
            finally:
                matcher = self._scope.contact_matcher
                addressed = self._scope.end()
            if outcome.error:
                error = True
            elif number in addressed:
                if (
                    contacts is not None
                    and received is not None
                    and matcher is not None
                    and contacts.request(number, received, matcher)
                ):
                    readbacks[number] = ("No contact. Send target data.",)
                else:
                    readbacks[number] = tuple(outcome.lines)
        if self._replies is not None and received is not None:
            self._replies.start(
                received,
                frozenset(readbacks),
                lambda reply: readback(
                    [reply.number], list(readbacks[reply.number]) if reply.full else []
                )[0],
                readbacks=readbacks,
            )
        else:
            spoken: set[tuple[str, ...]] = set()
            for number, lines in readbacks.items():
                text = readback([number], [] if lines in spoken else list(lines))[0]
                self._say(number, text, "readback")
                spoken.add(lines)
        return error

    def _radio_actions(
        self, call: RadioCommand, reply: _RuleRadioReply, rule_set: RuleSet, token: str
    ) -> RadioRuleActions:
        formation_attempted = False

        def request_formation(shape: str, spacing: str | None) -> str | None:
            nonlocal formation_attempted
            if not call.recipients:
                return "NO_RECIPIENTS"
            reply.recipients.update(call.recipients)
            flight = frozenset(self._flight_numbers())
            if call.recipients != flight or call.addressee not in (None, "flight"):
                return "WHOLE_FLIGHT_REQUIRED"
            if not valid_formation(shape, "normal" if spacing is None else spacing):
                return "INVALID_FORMATION"
            if self._request_formation is None or formation_attempted:
                return "FORMATION_UNAVAILABLE"
            formation_attempted = True
            preset = shape if spacing is None else f"{shape}:{spacing}"
            if not self._request_formation(preset):
                return "FORMATION_UNAVAILABLE"
            return None

        def set_radio_channel(radio: str, channel: int) -> bool:
            origin = call.frequency_hz
            retune = self._retune
            if (
                not call.recipients
                or radio not in ("R-863", "R-828")
                or origin is None
                or self._replies is None
                or self._preset_frequency is None
                or retune is None
                or reply.on_sent is not None
                or reply.after_readback is not None
            ):
                return False
            destination = self._preset_frequency(radio, channel)
            if destination is None:
                return False

            def on_sent(number: int) -> None:
                if number in call.recipients:
                    retune(number, origin, destination)

            reply.recipients.update(call.recipients)
            reply.on_sent = on_sent
            return True

        def after_readback(handler: Callable[[int, str | None], None]) -> bool:
            origin = call.frequency_hz
            retune = self._retune
            if (
                not call.recipients
                or origin is None
                or self._replies is None
                or retune is None
                or reply.after_readback is not None
                or reply.on_sent is not None
            ):
                return False

            def run(number: int) -> str | None:
                destination = None

                def set_frequency(hz: int) -> bool:
                    nonlocal destination
                    if destination is not None:
                        return False
                    destination = hz
                    return True

                recipients = frozenset({number})
                self._scope.begin(number, recipients=recipients)
                try:
                    outcome = run_radio_readback(
                        rule_set,
                        self._sandbox,
                        handler,
                        number,
                        self._wingman_type(number),
                        RadioRuleActions(
                            addressee=call.addressee,
                            recipients=recipients,
                            channel_frequency=self._preset_frequency,
                            set_frequency=set_frequency,
                        ),
                        rule_set.rules[token].file,
                    )
                finally:
                    self._scope.end()
                if outcome.error:
                    return None
                if destination is not None:
                    retune(number, origin, destination)
                return " ".join(outcome.lines) or None

            reply.recipients.update(call.recipients)
            reply.after_readback = ReadbackContinuation(
                run, lambda: self._rule_set() is rule_set
            )
            return True

        return RadioRuleActions(
            set_channel=set_radio_channel,
            request_formation=request_formation,
            addressee=call.addressee,
            recipients=call.recipients,
            formation_readback=reply.recipients.add,
            after_readback=after_readback,
        )

    def _respond(
        self,
        numbers: list[int],
        lines: list[str],
        received: RadioCommand | None,
        *,
        check_in: bool = False,
        on_sent: Callable[[int], None] | None = None,
        after_readback: ReadbackContinuation | None = None,
    ) -> None:
        if self._replies is not None and received is not None:
            self._replies.start(
                received,
                frozenset(numbers),
                lambda reply: readback([reply.number], lines if reply.full else [])[0],
                check_in=check_in,
                on_sent=on_sent,
                after_readback=after_readback,
            )
            return
        numbers.sort()
        for number, text in zip(numbers, readback(numbers, lines), strict=True):
            self._say(number, text, "readback")

    def _delayed_delivery(self, *, triggered: bool = False) -> DelayedDelivery:
        number = self._scope.number
        lost = self._scope.lost
        recipients = self._scope.recipients
        four_heard = self._scope.four_heard_element_order

        def deliver(run: Callable[[], TriggerOutcome]) -> TriggerOutcome:
            self._scope.begin(
                number,
                lost=lost,
                recipients=recipients,
                four_heard_element_order=four_heard,
            )
            try:
                outcome = run()
            finally:
                addressed = self._scope.end()
            if lost:
                return outcome
            if outcome.lines:
                if triggered and number is not None:
                    for text in readback([number], outcome.lines):
                        self._say(number, text, "trigger")
                else:
                    replies = [n for n in addressed if four_heard is None or n == 3]
                    self._respond(replies, outcome.lines, None)
            return TriggerOutcome([], outcome.error)

        return deliver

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
                deliver_delayed=self._delayed_delivery(triggered=True),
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
