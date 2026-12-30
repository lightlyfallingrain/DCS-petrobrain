"""The verdict word, the area word and the update line (DCS World video
game add-on). Renderers are fed facts dicts; the update line runs through
the real `CalloutScheduler` (`test_callouts.py`'s fixtures)."""

from __future__ import annotations

import pytest
from test_callouts import _enrichment_context, _observation, _xz_for_clock

from belief.area_picture import area_to_speak, parse_area_picture
from belief.callouts import CalloutScheduler
from belief.contacts import ContactStore
from belief.speech import (
    _contact_report_text,
    render_group_report,
    render_iff_update,
)

FRONT = {"points": [[0, 0], [20_000, 0]], "friendly_side": "left", "text": "f"}


def _facts(**extra: object) -> dict[str, object]:
    facts: dict[str, object] = {
        "classification": {"value": "OP_ARMORED", "level": "class"},
        "relative_now": {"clock_position": 2, "range_m": 6000.0},
    }
    facts.update(extra)
    return facts


def test_area_word_only_near_a_border_or_across_from_ownship() -> None:
    picture = parse_area_picture({"frontlines": [FRONT]})
    # Ownship 5 km west (friendly). Contact 1.5 km east: near the border.
    assert area_to_speak(picture, 5000, 1500, 5000, -5000) == "enemy"
    # Contact 8 km east: far from the line but across from ownship (Q1).
    assert area_to_speak(picture, 5000, 8000, 5000, -5000) == "enemy"
    # Ownship and contact both deep in enemy ground: redundant (G).
    assert area_to_speak(picture, 5000, 8000, 5000, 6000) is None
    # Nothing given: never.
    assert area_to_speak(parse_area_picture(None), 0, 0, 0, 0) is None


def test_neutral_area_is_always_said() -> None:
    neutral = {
        "kind": "neutral",
        "outline": [[0, 0], [0, 9000], [9000, 9000], [9000, 0]],
    }
    picture = parse_area_picture({"areas": [neutral]})
    assert area_to_speak(picture, 4500, 4500, 4600, 4600) == "neutral"


def test_no_verdict_area_only_first_call() -> None:
    # Round 2, C: "Vehicles, 2 o'clock, far, enemy area".
    assert (
        _contact_report_text(_facts(area="enemy"))
        == "armor, 2 o'clock, far, enemy area."
    )


def test_verdict_words_and_suspected() -> None:
    plain = {"verdict": "enemy", "strength": "plain", "friendly_position": False}
    weak = {"verdict": "friendly", "strength": "suspected", "friendly_position": False}
    assert _contact_report_text(_facts(iff=plain)) == "Enemy armor, 2 o'clock, far."
    assert _contact_report_text(_facts(iff=weak, area="enemy")).startswith(
        "Probably friendly armor, 2 o'clock, far, enemy area"
    )


def test_suspected_enemy_friendly_position_replaces_the_area_word() -> None:
    # Q5: "suspected enemy, friendly position".
    iff = {"verdict": "enemy", "strength": "suspected", "friendly_position": True}
    text = _contact_report_text(_facts(iff=iff, area="friendly"))
    assert text == "Suspected enemy armor, 2 o'clock, far, friendly position."


def test_never_unknown() -> None:
    assert "unknown" not in _contact_report_text(_facts()).lower()


def test_danger_lead_wins_over_the_verdict_word() -> None:
    iff = {"verdict": "enemy", "strength": "plain", "friendly_position": False}
    assert _contact_report_text(_facts(iff=iff), lead="Danger, ").startswith(
        "Danger, armor"
    )


def test_group_report_shares_one_verdict_or_says_none() -> None:
    enemy = {"verdict": "enemy", "strength": "plain", "friendly_position": False}
    friend = {"verdict": "friendly", "strength": "plain", "friendly_position": False}
    same = [_facts(iff=enemy), _facts(iff=enemy, area="enemy")]
    assert render_group_report(same).text.startswith("Enemy, ")
    mixed = [_facts(iff=enemy), _facts(iff=friend)]
    assert not render_group_report(mixed).text.startswith(("Enemy", "Friendly"))


def test_update_wording() -> None:
    # "update, <what> <where> is <IFF>".
    iff = {"verdict": "enemy", "strength": "plain", "friendly_position": False}
    speech = render_iff_update(_facts(iff=iff))
    assert speech is not None and speech.text == "Update, armor 2 o'clock is enemy."
    assert render_iff_update(_facts()) is None


def test_scheduler_tells_a_changed_verdict_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    enrichment = _enrichment_context(monkeypatch)
    store = ContactStore()
    scheduler = CalloutScheduler()
    ox, oz = _xz_for_clock(2, 3000.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                ownship_x=ox,
                ownship_z=oz,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    # BL-B186: "Contact, looking." first, then the report.
    assert scheduler.tick(store, now_sim=0.0, enrichment=enrichment)
    first = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim, enrichment=enrichment
    )
    assert len(first) == 1 and not first[0].startswith("Update")

    (contact,) = store.contacts
    enrichment.iff_facts = {
        contact.id: {
            "verdict": "enemy",
            "strength": "plain",
            "friendly_position": False,
        }
    }
    later = scheduler.busy_until_sim + 1.0
    update = scheduler.tick(store, now_sim=later, enrichment=enrichment)
    assert len(update) == 1 and update[0].startswith("Update, truck")
    assert update[0].endswith("is enemy.")
    # Told once: the same verdict is not repeated.
    again = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
    )
    assert not any(line.startswith("Update") for line in again)


def test_count_phrase_comes_before_the_verdict() -> None:
    iff = {"verdict": "enemy", "strength": "suspected", "friendly_position": False}
    facts = _facts(iff=iff, cardinality={"lo": 3, "hi": 6})
    facts["classification"] = {"value": "OP_TRUCK", "level": "class"}
    assert _contact_report_text(facts).startswith("several suspected enemy trucks")


def test_group_lead_keeps_an_acronym_capitalised() -> None:
    from belief.speech import _with_group_iff

    iff = {"verdict": "enemy", "strength": "plain", "friendly_position": False}
    assert (
        _with_group_iff("SAM and something", [{"iff": iff}])
        == "Enemy, SAM and something"
    )
    assert _with_group_iff("Pair of trucks", [{"iff": iff}]) == "Enemy, pair of trucks"


# -- hostile: never said (user's rule: "firing report only") -------------------


def test_hostile_is_said_enemy() -> None:
    hostile = {"verdict": "enemy", "strength": "plain", "hostile": True}
    assert _contact_report_text(_facts(iff=hostile)) == "Enemy armor, 2 o'clock, far."
    weak = {"verdict": "enemy", "strength": "suspected", "hostile": True}
    assert _contact_report_text(_facts(iff=weak)).startswith("Suspected enemy armor")
    group = [_facts(iff=hostile), _facts(iff=hostile)]
    assert render_group_report(group).text.startswith("Enemy, ")


def test_a_verdict_changed_by_firing_is_not_announced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A no-verdict truck fires at us: the firing report is the announcement.
    enrichment = _enrichment_context(monkeypatch)
    store = ContactStore()
    scheduler = CalloutScheduler()
    ox, oz = _xz_for_clock(2, 3000.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                ownship_x=ox,
                ownship_z=oz,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    (contact,) = store.contacts
    # BL-B186: "Contact, looking." first, then the report.
    assert scheduler.tick(store, now_sim=0.0, enrichment=enrichment)
    first = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim, enrichment=enrichment
    )
    assert len(first) == 1 and first[0].startswith("truck")
    enrichment.iff_facts = {
        contact.id: {
            "verdict": "enemy",
            "strength": "plain",
            "basis": "firing_at_us",
            "hostile": True,
        }
    }
    lines = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
    )
    assert not any(line.startswith("Update") for line in lines)
    assert not any("ostile" in line for line in lines)
    # Not deferred either: the told verdict moved on silently.
    later = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 30.0, enrichment=enrichment
    )
    assert not any(line.startswith("Update") for line in later)


def test_enemy_hostile_transition_is_not_announced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Q4: "say nothing on enemy/hostile transitions".
    enrichment = _enrichment_context(monkeypatch)
    store = ContactStore()
    scheduler = CalloutScheduler()
    ox, oz = _xz_for_clock(2, 3000.0)
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                ownship_x=ox,
                ownship_z=oz,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    (contact,) = store.contacts
    enemy = {"verdict": "enemy", "strength": "plain", "hostile": False}
    enrichment.iff_facts = {contact.id: enemy}
    # BL-B186: "Contact, looking." first, then the report.
    assert scheduler.tick(store, now_sim=0.0, enrichment=enrichment)
    first = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim, enrichment=enrichment
    )
    assert len(first) == 1 and first[0].startswith("Enemy truck")
    for hostile in (True, False):
        enrichment.iff_facts = {contact.id: {**enemy, "hostile": hostile}}
        lines = scheduler.tick(
            store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
        )
        assert not any(line.startswith("Update") for line in lines)
