"""Wingman targeting through local belief and synthetic DCS feeds."""

import pytest
from test_crew_console import _store_with_armor_and_truck
from test_wingbrain_lifecycle import FakeFeeds, _roster
from test_wingbrain_radio import DEFAULT_RULES_DIR, Radio, _poll

from belief.target_choice import Choice
from wingbrain.manager import WingbrainManager
from wingbrain.triggers import WINGMAN_TARGET_DESTROYED, WINGMAN_TARGET_LOST


@pytest.fixture
def flight(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeFeeds, Radio, str]:
    store, _, console, armor, _ = _store_with_armor_and_truck(monkeypatch)
    feeds = FakeFeeds()
    feeds.roster = _roster(1, ("Two", "Mi-24P", False))
    feeds.units = {"Two": (10, 40.0), "Second": (51, 50.0), "First": (50, 50.0)}
    manager = WingbrainManager(feeds)
    manager.poll(1, 0.0)
    manager.take_triggers()
    [wingman] = manager.wingbrains
    wingman.belief.ingest(list(store.observations.values()), now_sim=0.0)
    wingman.perception._last_observation.update(
        {51: "OBS_ARMOR", 52: "OBS_TRUCK", 50: "OBS_ARMOR"}
    )
    assert wingman.target_objects(armor.id) == {50, 51}
    radio = Radio(DEFAULT_RULES_DIR, manager)
    radio.ctx.console = console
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
    r.manager.wingbrains[0].belief.reset_for_new_mission()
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
    assert r.said[-1] == "Two, No contact."
    assert not r.queued()
    assert r.manager.view[0]["target"] is None
    r.radio.command(
        "target armor", "wingman_set_target", False, {"descriptor": "armor"}
    )
    now = _poll(r.manager, 0)
    assert r.manager.view[0]["target"] == cid
    assert not r.radio.command(
        "engage that truck",
        "wingman_engage",
        False,
        {"referent": 1, "descriptor": "truck"},
    )
    assert r.said[-1] == "Two, No contact."
    assert not r.queued()
    assert not r.radio.command("engage it", "wingman_engage", False, {"referent": 1})
    _poll(r.manager, now)
    assert r.said[-1] == "Two, Engaging."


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


def test_flight_command_keeps_recipient_ids_and_outcomes_local(
    flight: tuple[FakeFeeds, Radio, str],
) -> None:
    feeds, r, armor_id = flight
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    feeds.units.update({"Three": (11, 40.0), "Truck": (52, 50.0)})
    now = _poll(r.manager, 0)
    two, three = r.manager.wingbrains
    [truck] = three.belief.ingest([two.belief.observations["OBS_TRUCK"]], now_sim=0.0)
    three.perception._last_observation[52] = "OBS_TRUCK"
    assert truck.id == armor_id  # Each store assigns contact IDs independently.

    r.radio.command(
        "target truck",
        "wingman_set_target",
        False,
        {"descriptor": "truck"},
        frozenset({3}),
    )
    now = _poll(r.manager, now)
    assert three.target_contact == truck.id
    assert two.target_contact is None
    r.said.clear()

    r.radio.command(
        "engage armor at two o'clock",
        "wingman_engage",
        False,
        {"clock": 2, "descriptor": "armor"},
        frozenset({2, 3}),
    )
    assert r.said == ["Two, Engaging.", "Three, No contact."]
    now = _poll(r.manager, now)
    assert two.target_contact == three.target_contact == armor_id
    assert two.engaging and not three.engaging
    assert [entry["target"] for entry in feeds.sent] == ["First"]

    r.radio.command("engage", "wingman_engage", False, None, frozenset({3}))
    _poll(r.manager, now)
    assert three.engaging
    assert feeds.sent[-1]["target"] == "Truck"


def test_binding_loss_rejoins_without_claiming_destruction(
    flight: tuple[FakeFeeds, Radio, str],
) -> None:
    feeds, r, _ = flight
    r.radio.command("engage armor", "wingman_engage", False, {"descriptor": "armor"})
    now = _poll(r.manager, 0)
    assert feeds.sent[-1]["kind"] == "attack"
    [brain] = r.manager.wingbrains
    brain.perception._last_observation.clear()
    feeds.units["First"] = (50, 0.0)
    _poll(r.manager, now)
    assert feeds.sent[-1]["kind"] == "rejoin"
    assert r.manager.take_triggers() == [(WINGMAN_TARGET_LOST, 2)]


def test_filtered_engagement_does_not_fall_back_to_prior_contact(
    flight: tuple[FakeFeeds, Radio, str],
) -> None:
    feeds, r, armor_id = flight
    feeds.units["Truck"] = (52, 50.0)
    r.radio.command(
        "target armor", "wingman_set_target", False, {"descriptor": "armor"}
    )
    now = _poll(r.manager, 0)
    r.radio.command("engage truck", "wingman_engage", False, {"descriptor": "truck"})
    [brain] = r.manager.wingbrains
    # The pending selection's binding vanished before the queue drained.
    del brain.perception._last_observation[52]
    _poll(r.manager, now)
    assert brain.target_contact == armor_id
    assert not feeds.sent
    assert r.manager.take_triggers() == [(WINGMAN_TARGET_LOST, 2)]


@pytest.mark.parametrize("prior_selection", [False, True])
def test_separate_calls_use_selection_queued_before_next_poll(
    flight: tuple[FakeFeeds, Radio, str], prior_selection: bool
) -> None:
    feeds, r, _ = flight
    feeds.units["Truck"] = (52, 50.0)
    now = 0.0
    if prior_selection:
        r.radio.command(
            "target armor", "wingman_set_target", False, {"descriptor": "armor"}
        )
        now = _poll(r.manager, now)

    r.radio.command(
        "target truck", "wingman_set_target", False, {"descriptor": "truck"}
    )
    r.radio.command("engage", "wingman_engage", False, None)
    assert r.said[-1] == "Two, Engaging."
    _poll(r.manager, now)
    assert [entry["target"] for entry in feeds.sent] == ["Truck"]


def test_pending_selection_and_engage_do_not_cross_mission_restart(
    flight: tuple[FakeFeeds, Radio, str],
) -> None:
    feeds, r, armor_id = flight
    [old] = r.manager.wingbrains
    r.radio.command(
        "target armor", "wingman_set_target", False, {"descriptor": "armor"}
    )
    r.radio.command("engage", "wingman_engage", False, None)
    assert r.manager.rule_view()[0]["target"] == armor_id

    feeds.roster = _roster(2, ("Two", "Mi-24P", False))
    r.manager.poll(2, 1.0)
    [new] = r.manager.wingbrains
    assert old is not new
    assert old.target_contact is None
    assert r.manager.rule_view()[0]["target"] is None
    assert not feeds.sent
