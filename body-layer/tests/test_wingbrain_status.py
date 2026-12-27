"""Status uses the addressed aircraft's observation at radio receive time."""

from typing import Any

import pytest
from test_radio_replies import _session
from test_wingbrain_lifecycle import FakeFeeds
from test_wingbrain_radio import Radio, _manager

from rules.loader import DEFAULT_RULES_DIR
from wingbrain.manager import STATUS_MAX_AGE_S
from wingbrain.radio import WingmanRadio
from wingbrain.radio_client import RadioCommand

_UNKNOWN = (
    "Weapons status unavailable. Total fuel unavailable. Damage status unavailable."
)


class StatusFeeds(FakeFeeds):
    age = 0.0
    sequence = 1
    fuel: float | None = 1340.0

    def get_unit_velocity_latest(self) -> dict[str, Any]:
        snapshot = super().get_unit_velocity_latest()
        assert snapshot is not None
        snapshot["received_wall_clock_s"] = 100.0 - self.age
        snapshot["wingman_status"] = {
            "sequence": self.sequence,
            "wingmen": {
                "Two": {"ammo": {"Shells": 28, "Rockets": 2}, "fuel_kg": self.fuel},
                "Three": {"ammo": {}, "fuel_kg": 0.0},
            },
        }
        return snapshot


@pytest.fixture(autouse=True)
def _freeze_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wingbrain.manager.time.time", lambda: 100.0)


def test_flight_status_queues_a_full_snapshot_for_each_wingman() -> None:
    feeds = StatusFeeds()
    manager = _manager(feeds, "Two", "Three")
    harness = Radio(DEFAULT_RULES_DIR, manager)
    replies, speech, clock, _ = _session()
    replies.refresh(1, {brain.number: brain for brain in manager.wingbrains})
    radio = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        status=manager.status,
    )

    assert not radio.receive(
        RadioCommand(
            "Flight, status", "wingman_status", None, frozenset({2, 3}), "flight"
        )
    )
    feeds.fuel = None
    feeds.age = STATUS_MAX_AGE_S + 1
    manager.poll(1, 1.0)
    assert manager.status(2) == _UNKNOWN

    replies.poll()
    (first,) = speech.queued
    assert (
        first.text
        == "Two, Weapons remaining, 2 Rockets, 28 Shells. Total fuel 1340 kilograms. Overall damage 20 percent."
    )
    assert first.claim()
    first.done(True)
    replies.playback_ended(first.correlation_id, clock.now)
    replies.poll()
    clock.now += 2
    replies.poll()
    assert (
        speech.queued[-1].text
        == "Three, No weapons remaining. Total fuel 0 kilograms. Overall damage 20 percent."
    )
    assert harness.queued() == []
    assert feeds.sent == []

    second = speech.queued[-1]
    assert second.claim()
    second.done(True)
    replies.playback_ended(second.correlation_id, clock.now)
    replies.poll()
    assert not radio.receive(
        RadioCommand("Two, status", "wingman_status", None, frozenset({2}), 2)
    )
    clock.now += 2
    replies.poll()
    assert len(speech.queued) == 3
    assert speech.queued[-1].text == f"Two, {_UNKNOWN}"


def test_status_is_current_and_mission_matched() -> None:
    feeds = StatusFeeds()
    manager = _manager(feeds, "Two")
    feeds.fuel = None
    manager.poll(1, 1.0)
    assert (
        manager.status(2)
        == "Weapons remaining, 2 Rockets, 28 Shells. Total fuel unavailable. Overall damage 20 percent."
    )
    feeds.sequence = 2
    manager.poll(1, 2.0)
    assert manager.status(2) == _UNKNOWN
    feeds.sequence = 1
    manager.poll(1, 3.0)
    assert manager.status(2) != _UNKNOWN
    feeds.down = True
    manager.poll(1, 4.0)
    assert manager.status(2) == _UNKNOWN
