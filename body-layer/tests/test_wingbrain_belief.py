"""WB-5 shared belief (`plans/wb-5-shared-belief/plan.md`), DCS World video
game add-on: every wingbrain holds Petrovich's own `ContactStore` as its
belief, and the debug view counts its contacts."""

from __future__ import annotations

from test_contacts_burning import _observation
from test_wingbrain_lifecycle import FakeFeeds, _roster

from belief.contacts import ContactStore
from perception.naked_eye_source import PROVENANCE_VISIBILITY_FILTER_ONLY
from wingbrain.manager import WingbrainManager


def _manager(store: ContactStore | None) -> tuple[FakeFeeds, WingbrainManager]:
    feeds = FakeFeeds()
    feeds.roster = _roster(1, ("Two", "Mi-24P", False), ("Three", "Mi-24P", False))
    feeds.units = {"Two": (10, 40.0), "Three": (11, 40.0)}
    manager = WingbrainManager(feeds, belief=store)
    manager.poll(1, 0.0)
    return feeds, manager


def _contact(store: ContactStore) -> None:
    store.ingest(
        [
            _observation(
                obs_id="OBS_1", t_sim=0.0, provenance=PROVENANCE_VISIBILITY_FILTER_ONLY
            )
        ],
        now_sim=0.0,
    )


def test_every_wingbrain_believes_what_petrovich_believes() -> None:
    store = ContactStore()
    _feeds, manager = _manager(store)
    assert [brain.belief for brain in manager.wingbrains] == [store, store]


def test_the_view_follows_petrovichs_belief() -> None:
    store = ContactStore()
    _feeds, manager = _manager(store)
    assert [entry["belief_contacts"] for entry in manager.view] == [0, 0]
    _contact(store)
    manager.poll(1, 1.0)
    assert [entry["belief_contacts"] for entry in manager.view] == [1, 1]
    store.reset_for_new_mission()
    manager.poll(1, 2.0)
    assert [entry["belief_contacts"] for entry in manager.view] == [0, 0]


def test_without_a_belief_nothing_is_known() -> None:
    _feeds, manager = _manager(None)
    assert [brain.belief for brain in manager.wingbrains] == [None, None]
    assert [entry["belief_contacts"] for entry in manager.view] == [0, 0]
