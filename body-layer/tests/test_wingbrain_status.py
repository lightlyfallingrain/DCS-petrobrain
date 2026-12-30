"""Status uses the addressed aircraft's observation at radio receive time."""

from types import SimpleNamespace
from typing import Any

import pytest
from test_radio_replies import _session
from test_wingbrain_auto_status import Harness
from test_wingbrain_lifecycle import FakeFeeds
from test_wingbrain_radio import Radio, _manager

from rules.loader import DEFAULT_RULES_DIR
from wingbrain.manager import STATUS_MAX_AGE_S
from wingbrain.radio import WingmanRadio
from wingbrain.radio_client import RadioCommand
from wingbrain.status import status_report

_UNKNOWN = "Weapons status unavailable. Fuel unavailable."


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
                "Two": {
                    "ammo": {"GSh-30-2K HE": 28, "S-8KOM HEAT/Frag": 2},
                    "fuel_kg": self.fuel,
                },
                "Three": {"ammo": {}, "fuel_kg": 0.0},
            },
        }
        return snapshot


class CollectorAgeFeeds(StatusFeeds):
    observation_age: object = 0.25

    def get_unit_velocity_latest(self) -> dict[str, Any]:
        snapshot = super().get_unit_velocity_latest()
        snapshot["observation_age_s"] = self.observation_age
        return snapshot


@pytest.fixture(autouse=True)
def _freeze_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wingbrain.manager.time.time", lambda: 100.0)


def test_flight_status_queues_a_full_snapshot_for_each_wingman() -> None:
    feeds = CollectorAgeFeeds()
    feeds.age = -120.0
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
    feeds.observation_age = STATUS_MAX_AGE_S + 1
    manager.poll(1, 1.0)
    assert manager.status(2) == _UNKNOWN

    replies.poll()
    (first,) = speech.queued
    assert (
        first.text
        == "Two, weapons: rockets 2 S 8, gun 28 rounds. Fuel 1300. Damage: overall 20 percent."
    )
    assert first.claim()
    first.done(True)
    replies.playback_ended(first.correlation_id, clock.now)
    replies.poll()
    clock.now += 2
    replies.poll()
    assert (
        speech.queued[-1].text
        == "Three, No weapons remaining. Fuel 0. Damage: overall 20 percent."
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
        == "weapons: rockets 2 S 8, gun 28 rounds. Fuel unavailable. Damage: overall 20 percent."
    )
    feeds.sequence = 2
    manager.poll(1, 2.0)
    assert manager.status(2) == _UNKNOWN
    feeds.sequence = 1
    manager.poll(1, 3.0)
    assert manager.status(2) != _UNKNOWN
    feeds.age = STATUS_MAX_AGE_S + 1
    manager.poll(1, 4.0)
    assert manager.status(2) == _UNKNOWN
    feeds.down = True
    manager.poll(1, 5.0)
    assert manager.status(2) == _UNKNOWN


@pytest.mark.parametrize("clock_offset", [-120.0, 120.0])
def test_collector_age_gates_both_status_consumers_without_clock_sync(
    monkeypatch: pytest.MonkeyPatch, clock_offset: float
) -> None:
    clock = SimpleNamespace(now=10.0)
    monkeypatch.setattr(
        "wingbrain.manager.time",
        SimpleNamespace(time=lambda: 100.0, monotonic=lambda: clock.now),
    )
    feeds = CollectorAgeFeeds()
    feeds.age = clock_offset
    manager = _manager(feeds, "Two")
    (two,) = manager.wingbrains

    assert manager.status(2) != _UNKNOWN
    assert manager.status_fields(two) is not None
    clock.now += STATUS_MAX_AGE_S
    assert manager.status(2) == _UNKNOWN
    assert manager.status_fields(two) is None

    # Repeated polls of the frozen observation leave it unavailable.
    feeds.observation_age = STATUS_MAX_AGE_S + 1
    manager.poll(1, 1.0)
    assert manager.status(2) == _UNKNOWN

    feeds.observation_age = 0.0
    manager.poll(1, 2.0)
    assert manager.status(2) != _UNKNOWN
    assert manager.status_fields(two) is not None

    feeds.sequence = 2
    manager.poll(1, 3.0)
    assert manager.status_fields(two) is None


def test_status_age_includes_request_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([10.0, 10.0 + STATUS_MAX_AGE_S])
    monkeypatch.setattr(
        "wingbrain.manager.time",
        SimpleNamespace(time=lambda: 100.0, monotonic=lambda: next(clock)),
    )
    manager = _manager(CollectorAgeFeeds(), "Two")
    assert manager.status(2) == _UNKNOWN


@pytest.mark.parametrize(
    "age", [None, -1.0, True, "0.5", float("inf"), float("nan"), 10**400]
)
def test_invalid_collector_age_does_not_fall_back_to_wall_clock(age: object) -> None:
    feeds = CollectorAgeFeeds()
    feeds.observation_age = age
    manager = _manager(feeds, "Two")
    assert manager.status(2) == _UNKNOWN


def test_automatic_bingo_uses_fresh_collector_age() -> None:
    feeds = CollectorAgeFeeds()
    feeds.age = -120.0
    feeds.fuel = 100.0
    feeds.observation_age = STATUS_MAX_AGE_S + 1
    manager = _manager(feeds, "Two")
    (two,) = manager.wingbrains
    automatic = Harness()
    members = {2: two}
    automatic.reports.observe(
        1, members, {2: manager.status_fields(two)}, bingo_fuel_kg=200
    )
    automatic.quiet()

    feeds.observation_age = 0.25
    manager.poll(1, 1.0)
    automatic.reports.observe(
        1, members, {2: manager.status_fields(two)}, bingo_fuel_kg=200
    )
    assert automatic.next().line == "Two, bingo fuel."


def test_status_combines_spoken_families_and_omits_undamaged_suffix() -> None:
    assert (
        status_report(
            {
                "ammo": {
                    "9M120 Ataka (AT-9 Spiral-2)": 4,
                    "9M120F Ataka (AT-9 Spiral-2)": 4,
                    "GSh-30-2K HE": 250,
                    "S-8KOM HEAT/Frag": 40,
                },
                "fuel_kg": 1599,
            },
            {"life": 100, "life0": 100},
        )
        == "weapons: missiles 8 Ataka, rockets 40 S 8, gun 250 rounds. Fuel 1600."
    )


def test_status_reports_pods_bombs_and_unclassified_stores() -> None:
    assert (
        status_report(
            {
                "ammo": {"Unknown Store": 1, "FAB-250 HE bomb": 2, "GSh-23L HE": 160},
                "fuel_kg": 1450,
            },
            None,
        )
        == "weapons: gun pods 160 rounds, bombs 2 FAB-250, 1 Unknown Store. Fuel 1500."
    )
