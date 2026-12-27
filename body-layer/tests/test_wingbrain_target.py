"""WB-7 radio through the shared belief and synthetic DCS feeds."""

import pytest
from test_crew_console import _store_with_armor_and_truck
from test_wingbrain_lifecycle import FakeFeeds, _roster
from test_wingbrain_radio import DEFAULT_RULES_DIR, Radio, _poll

from belief.target_choice import Choice
from perception.hybrid_source import HybridPerceptionSource
from perception.naked_eye_source import NakedEyePerceptionSource
from wingbrain.manager import WingbrainManager
from wingbrain.target import contact_object_ids
from wingbrain.triggers import WINGMAN_TARGET_DESTROYED


@pytest.fixture
def flight(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeFeeds, Radio, str]:
    store, _, console, armor, _ = _store_with_armor_and_truck(monkeypatch)
    eye = NakedEyePerceptionSource.__new__(NakedEyePerceptionSource)
    hybrid = HybridPerceptionSource.__new__(HybridPerceptionSource)
    eye._object_id_to_last_observation_id = {51: "OBS_ARMOR", 52: "OBS_TRUCK"}
    hybrid._object_id_to_last_observation_id = {50: "OBS_ARMOR"}

    def objects(cid: str) -> frozenset[int]:
        return contact_object_ids(store, [eye, hybrid], cid)

    assert objects(armor.id) == {50, 51}
    feeds = FakeFeeds()
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (10, 40.0), "Second": (51, 50.0), "First": (50, 50.0)}
    manager = WingbrainManager(feeds, belief=store, target_objects=objects)
    manager.poll(1, 0.0)
    manager.take_triggers()
    radio = Radio(DEFAULT_RULES_DIR, manager)
    radio.ctx.console = console
    radio.ctx.wingman_view = lambda: manager.view
    radio.ctx.wingman_objects = objects
    return feeds, radio, armor.id


def test_select_abort_resume_and_finish(flight: tuple[FakeFeeds, Radio, str]) -> None:
    feeds, r, cid = flight
    assert not r.radio.command(
        "set target armor",
        "wingman_set_target",
        False,
        {"descriptor": "armor", "clock": 2, "range_km": 3},
    )
    assert r.said[0].startswith("Two, Target")
    now = _poll(r.manager, 0)
    assert r.manager.view[0]["target"] == cid
    assert not feeds.sent
    assert not r.radio.command("engage", "wingman_engage", False, None)
    now = _poll(r.manager, now)
    assert feeds.sent[-1]["target"] == "First"
    assert not r.radio.command("abort", "wingman_disengage", False, None)
    now = _poll(r.manager, now)
    assert feeds.sent[-1]["kind"] == "rejoin"
    assert r.manager.view[0]["target"] == cid
    assert not r.radio.command(
        "engage with guns", "wingman_engage", False, {"weapon": "guns"}
    )
    now = _poll(r.manager, now)
    assert feeds.sent[-1]["weapons"] == ["cannon"]
    feeds.units["First"] = (50, 1.0)
    now = _poll(r.manager, now)
    assert feeds.sent[-1]["target"] == "Second"
    assert feeds.sent[-1]["weapons"] == ["cannon"]
    feeds.units["Second"] = (51, 0.0)
    _poll(r.manager, now)
    assert feeds.sent[-1]["kind"] == "rejoin"
    assert r.manager.view[0]["target"] is None
    assert r.manager.take_triggers() == [(WINGMAN_TARGET_DESTROYED, 2)]
    r.radio.trigger(WINGMAN_TARGET_DESTROYED, 2)
    assert r.said[-1] == "Two, Target destroyed."


def test_combined_and_lost(flight: tuple[FakeFeeds, Radio, str]) -> None:
    feeds, r, _ = flight
    assert not r.radio.command("engage", "wingman_engage", False, None)
    assert r.said == ["Two, Unable, no target."]
    assert not r.radio.command(
        "engage armor", "wingman_engage", False, {"descriptor": "armor"}
    )
    assert r.said[-1] == "Two, Engaging."
    _poll(r.manager, 0)
    assert feeds.sent[-1]["target"] == "First"
    r.ctx.console.store.reset_for_new_mission()
    assert not r.radio.command("engage", "wingman_engage", False, None)
    assert r.said[-1] == "Two, Unable, target lost."
    assert not r.queued()


def test_choice_refuses_without_queueing(
    flight: tuple[FakeFeeds, Radio, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, r, _ = flight
    monkeypatch.setattr(
        type(r.ctx.console),
        "_choose_attack_target",
        lambda *a, **kw: (Choice(("a", "b")), []),
    )
    assert not r.radio.command(
        "engage armor", "wingman_engage", False, {"descriptor": "armor"}
    )
    assert r.said == ["Two, Say again target."]
    assert not r.queued()


def test_mark_and_referent_use_console(
    flight: tuple[FakeFeeds, Radio, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, r, cid = flight
    console = r.ctx.console
    console.mark_position = lambda n: None
    assert not r.radio.command(
        "target northeast of mark 7",
        "wingman_set_target",
        False,
        {"mark": 7, "mark_sector": "northeast"},
    )
    assert r.said == ["Two, Unable, no mark 7."]
    assert not r.queued()
    monkeypatch.setattr(
        type(console), "_resolve_referent_target", lambda *a, **kw: (cid, [])
    )
    assert not r.radio.command("engage it", "wingman_engage", False, {"referent": 1})
    _poll(r.manager, 0)
    assert r.manager.view[0]["target"] == cid


def test_reselection_needs_another_engage(flight: tuple[FakeFeeds, Radio, str]) -> None:
    feeds, r, cid = flight
    assert not r.radio.command(
        "engage armor", "wingman_engage", False, {"descriptor": "armor"}
    )
    now = _poll(r.manager, 0)
    assert not r.radio.command(
        "target truck", "wingman_set_target", False, {"descriptor": "truck"}
    )
    feeds.units["First"] = (50, 0.0)
    _poll(r.manager, now)
    assert feeds.sent[-1]["kind"] == "rejoin"
    assert r.manager.view[0]["target"] not in (None, cid)
    assert not r.manager.take_triggers()


def test_nearest_live_member_and_disappearance(
    flight: tuple[FakeFeeds, Radio, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    feeds, r, _ = flight
    snapshot = feeds.get_world_objects_latest()
    assert snapshot
    for obj in snapshot["objects"]:
        if obj["unit_name"] == "First":
            obj["lat_deg"] += 0.1
    monkeypatch.setattr(feeds, "get_world_objects_latest", lambda: snapshot)
    assert not r.radio.command(
        "engage armor", "wingman_engage", False, {"descriptor": "armor"}
    )
    now = _poll(r.manager, 0)
    assert feeds.sent[-1]["target"] == "Second"
    del feeds.units["Second"]
    from wingbrain.wingbrain import WINGMAN_GONE_AFTER_S

    _poll(r.manager, now, ticks=int(WINGMAN_GONE_AFTER_S) + 2)
    assert feeds.sent[-1]["target"] == "First"
