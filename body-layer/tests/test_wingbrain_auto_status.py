"""Automatic depletion and bingo reports from the production radio state."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import pytest

from wingbrain.auto_status import AutomaticStatus, Claim, Complete
from wingbrain.radio import WingmanRadio, WingmanSpeech, callsign
from wingbrain.radio_client import RadioClient, RadioCommand, RadioTransmission


@dataclass
class Delivery:
    number: int
    line: str
    claim: Claim
    done: Complete

    def send(self, sequence: int, frequency: int = 120_000_000) -> None:
        assert self.claim()
        self.done(RadioTransmission("radio", sequence, frequency, True))


class Harness:
    def __init__(self) -> None:
        self.now = 0.0
        self.members = {2: object(), 3: object()}
        self.pending: list[Delivery] = []
        self.reports = AutomaticStatus(self.enqueue, callsign, clock=lambda: self.now)

    def enqueue(self, number: int, line: str, claim: Claim, done: Complete) -> None:
        self.pending.append(Delivery(number, line, claim, done))

    def observe(
        self,
        two: Mapping[str, object] | None = None,
        three: Mapping[str, object] | None = None,
    ) -> None:
        self.reports.observe(1, self.members, {2: two, 3: three})

    def next(self) -> Delivery:
        self.reports.poll()
        (delivery,) = self.pending
        self.pending.clear()
        return delivery

    def quiet(self) -> None:
        self.reports.poll()
        assert self.pending == []


def ack(
    sequence: int,
    address: int | None = None,
    frequency: int = 120_000_000,
) -> RadioCommand:
    return RadioCommand(
        "roger bingo fuel",
        "wingman_bingo_ack",
        None,
        frozenset({2, 3}),
        address,
        ("radio", sequence),
        frequency,
    )


def test_known_depletion_once_per_type_and_restock() -> None:
    h = Harness()
    h.observe({"ammo": {}}, {"ammo": {}})
    h.quiet()
    h.observe({"ammo": {"rockets": 2, "internal gun": 4, "gun pod": 8}})
    h.quiet()
    h.observe({"ammo": None})
    h.quiet()
    h.observe({"ammo": {"internal gun": 4, "gun pod": 3}})
    rockets = h.next()
    assert rockets.line == "Two, out of rockets."
    rockets.send(1)
    h.quiet()
    h.observe({"ammo": {"rockets": 2, "internal gun": 2, "gun pod": 3}})
    h.observe({"ammo": {"gun pod": 2}})
    internal = h.next()
    assert internal.line == "Two, out of internal gun."
    internal.send(2)
    rockets = h.next()
    assert rockets.line == "Two, out of rockets."
    rockets.send(3)
    h.quiet()


def test_bingo_interval_begins_on_transmission_and_ack_cancels_queued_repeat() -> None:
    h = Harness()
    h.observe({"fuel_kg": 200.0})
    h.quiet()
    h.observe({"fuel_kg": 199.0})
    first = h.next()
    assert first.line == "Two, bingo fuel."
    h.now = 25.0
    h.reports.acknowledge(ack(1))
    h.quiet()
    first.send(2)
    h.now = 44.99
    h.quiet()
    h.now = 45.0
    repeat = h.next()
    for impossible in (ack(1), ack(2), ack(3, 3), ack(3, frequency=121_000_000)):
        h.reports.acknowledge(impossible)
    h.reports.acknowledge(ack(3, 2))
    assert not repeat.claim()
    repeat.done(None)
    h.now = 100
    h.quiet()
    h.observe({"fuel_kg": 201.0})
    h.observe({"fuel_kg": 0.0})
    assert h.next().line == "Two, bingo fuel."


def test_bare_ack_matches_latest_eligible_bingo_and_unknown_defers_retry() -> None:
    h = Harness()
    h.observe({"fuel_kg": 150}, {"fuel_kg": 160})
    h.next().send(2)
    h.next().send(3)
    h.reports.acknowledge(ack(4))
    h.now = 20
    h.observe(None, {"fuel_kg": 155})
    h.quiet()
    h.observe({"fuel_kg": 140}, {"fuel_kg": 155})
    repeat = h.next()
    assert repeat.number == 2
    repeat.send(5)
    h.quiet()


def test_failure_retries_and_replacement_invalidates_queued_warning() -> None:
    h = Harness()
    h.observe({"fuel_kg": 50})
    attempt = h.next()
    attempt.done(None)
    h.now = 1.99
    h.quiet()
    h.now = 2
    retry = h.next()
    h.members[2] = object()
    h.observe({"fuel_kg": 50})
    assert not retry.claim()
    retry.done(None)
    assert h.next().number == 2


def test_radio_dispatches_acknowledgement_as_a_read_only_action() -> None:
    from test_wingbrain_lifecycle import FakeFeeds
    from test_wingbrain_radio import Radio, _manager

    from rules.loader import DEFAULT_RULES_DIR

    harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two", "Three"))
    acknowledged: list[RadioCommand] = []
    radio = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        acknowledge_bingo=acknowledged.append,
    )
    call = ack(4)
    assert not radio.receive(call)
    assert acknowledged == [call]
    assert harness.queued() == []


def test_grouped_rockets_report_only_after_both_types_are_gone() -> None:
    h = Harness()
    h.observe({"ammo": {"Rocket A": 2, "Rocket B": 4}})
    h.observe({"ammo": {"Rocket A": 2, "Rocket B": 4}, "ammo_groups": {"rockets": 6}})
    h.quiet()
    h.observe({"ammo": {"Rocket B": 4}, "ammo_groups": {"rockets": 4}})
    h.quiet()
    h.observe({"ammo": {}})  # Lost companion cannot establish a change of state.
    h.quiet()
    h.observe({"ammo": {}, "ammo_groups": {}})
    assert h.next().line == "Two, out of rockets."


def test_speech_delivery_returns_radio_receipt_and_respects_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RadioClient("unused", 120_000_000)
    sent: list[str] = []
    receipt = RadioTransmission("radio", 4, 120_000_000, True)

    def send(
        sender: str, line: str, data: object, **kwargs: object
    ) -> RadioTransmission:
        assert sender == "wingman-2"
        assert data == {"kind": "trigger"}
        assert kwargs["require_epoch"] is True
        sent.append(line)
        return receipt

    speech = WingmanSpeech(client)
    deliver: list[Callable[[], None]] = []
    monkeypatch.setattr(client, "send", send)
    monkeypatch.setattr(
        speech._worker, "enqueue", lambda *args, delivery: deliver.append(delivery)
    )
    outcomes: list[RadioTransmission | None] = []
    speech.queue_status(2, "Two, bingo fuel.", lambda: False, outcomes.append)
    deliver.pop()()
    speech.queue_status(2, "Two, bingo fuel.", lambda: True, outcomes.append)
    deliver.pop()()
    assert sent == ["Two, bingo fuel."]
    assert outcomes == [None, receipt]


def test_acknowledgement_received_before_matching_radio_receipt() -> None:
    h = Harness()
    h.observe({"fuel_kg": 150}, {"fuel_kg": 160})
    h.next().send(1)
    second = h.next()
    assert second.claim()
    h.reports.acknowledge(ack(3))
    second.done(RadioTransmission("radio", 2, 120_000_000, True))
    h.now = 20
    retry = h.next()
    assert retry.number == 2  # The bare ack belongs to Three's later transmission.
    retry.send(4)
    h.quiet()


def test_acknowledgement_for_prior_warning_arrives_after_repeat_receipt() -> None:
    h = Harness()
    h.observe({"fuel_kg": 150})
    h.next().send(2)
    h.now = 20
    h.next().send(4)
    h.reports.acknowledge(ack(3, 2))
    h.now = 40
    h.quiet()


def test_pending_acknowledgement_does_not_transfer_to_replacement() -> None:
    h = Harness()
    h.observe({"fuel_kg": 150})
    first = h.next()
    assert first.claim()
    h.reports.acknowledge(ack(3, 2))
    h.members[2] = object()
    h.observe({"fuel_kg": 150})
    first.done(RadioTransmission("radio", 2, 120_000_000, True))
    h.next().send(4)
    h.now = 20
    assert h.next().number == 2


def test_acknowledgement_before_first_report_sequence_does_not_confirm() -> None:
    h = Harness()
    h.observe({"fuel_kg": 150})
    first = h.next()
    assert first.claim()
    h.reports.acknowledge(ack(3, 2))
    first.done(RadioTransmission("radio", 4, 120_000_000, True))
    h.now = 20
    assert h.next().number == 2


def test_briefing_threshold_is_shared_and_zero_cancels_pending_bingo() -> None:
    h = Harness()
    fields = {2: {"fuel_kg": 250}, 3: {"fuel_kg": 250}}
    h.reports.observe(1, h.members, fields)
    h.quiet()
    h.reports.observe(1, h.members, fields, bingo_fuel_kg=300)
    first = h.next()
    assert first.number == 2
    first.send(1)
    second = h.next()
    assert second.number == 3
    h.reports.observe(1, h.members, fields, bingo_fuel_kg=0)
    assert not second.claim()
    second.done(None)
    h.quiet()
