"""The pilot sets a side by voice (DCS World video game add-on, simulated
units). "set identification <what> <where> is friendly|enemy|neutral" ->
readback; the side sticks; contrary evidence is told once, the side
unchanged."""

from __future__ import annotations

import pytest
from shipped_rules import install_rules
from test_crew_console import _enrichment_context, _observation_for_follow
from test_iff import _contact, _context, _group

from belief.callouts import CalloutScheduler
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.iff import IffBelief, evaluate_iff
from belief.speech import render_iff_contradiction, render_iff_readback

# -- evaluator ----------------------------------------------------------------


def test_the_pilots_side_wins_over_every_cue() -> None:
    shilka = _contact("C1", 5000, 3000, "OP_SPAAG")  # red-only class
    result = evaluate_iff(_context(), [shilka], [], pilot_set={"C1": "friendly"})
    assert result["C1"] == IffBelief(
        "friendly", "plain", "pilot", pilot_set=True, contradicted_by="enemy"
    )


def test_no_contrary_cue_means_no_contradiction() -> None:
    truck = _contact("C1", 5000, 8000)  # area only, no verdict of its own
    result = evaluate_iff(_context(), [truck], [], pilot_set={"C1": "neutral"})
    assert result["C1"].verdict == "neutral" and result["C1"].contradicted_by is None


def test_a_pilot_enemy_can_still_be_hostile() -> None:
    shooter = _contact("C1", 5000, 3000)
    shooter.firing_targets_ownship = True
    result = evaluate_iff(_context(), [shooter], [], pilot_set={"C1": "enemy"})
    assert result["C1"].pilot_set and result["C1"].hostile


def test_the_pilots_friendly_wins_over_hostile_and_is_contradicted() -> None:
    # The pilot's side wins; hostile stays underneath, and his own "enemy"
    # is the contradiction told once.
    shooter = _contact("C1", 5000, -3000)
    shooter.firing_targets_ownship = True
    result = evaluate_iff(_context(), [shooter], [], pilot_set={"C1": "friendly"})
    assert result["C1"] == IffBelief(
        "friendly", "plain", "pilot", pilot_set=True, contradicted_by="enemy"
    )


def test_a_mate_takes_the_pilots_side_but_not_the_pilots_mark() -> None:
    truck = _contact("C1", 5000, 8000)
    mate = _contact("C2", 5050, 8000)
    group = _group({"C1", "C2"}, 5025, 8000)
    result = evaluate_iff(
        _context(), [truck, mate], [group], pilot_set={"C1": "friendly"}
    )
    assert result["C1"].pilot_set
    assert result["C2"].verdict == "friendly"
    assert not result["C2"].pilot_set and result["C2"].contradicted_by is None


def test_a_pilot_set_member_keeps_its_side_inside_a_disagreeing_group() -> None:
    shilka = _contact("C1", 5000, 3000, "OP_SPAAG")
    truck = _contact("C2", 5050, 3000)
    group = _group({"C1", "C2"}, 5025, 3000)
    result = evaluate_iff(
        _context(), [shilka, truck], [group], pilot_set={"C2": "friendly"}
    )
    assert result["C2"].verdict == "friendly" and result["C2"].pilot_set
    assert "C1" not in result  # the group disagrees: no verdict (Q2)


def test_an_unknown_pilot_word_is_ignored() -> None:
    truck = _contact("C1", 5000, 8000)
    assert evaluate_iff(_context(), [truck], [], pilot_set={"C1": "hostile"}) == {}


# -- store: merge and reset ---------------------------------------------------


def _store_with_two() -> tuple[ContactStore, str, str]:
    store = ContactStore()
    store.ingest(
        [
            _observation_for_follow(
                obs_id=f"OBS_{n}",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                clock=clock,
                range_m=3000.0,
            )
            for n, clock in ((1, 2), (2, 9))
        ],
        now_sim=0.0,
    )
    a, b = sorted(c.id for c in store.contacts)
    return store, a, b


@pytest.mark.parametrize(
    ("into_side", "source_side", "after"),
    [
        ("enemy", "enemy", "enemy"),
        (None, "friendly", "friendly"),
        ("enemy", None, "enemy"),
        ("enemy", "friendly", None),
    ],
)
def test_merge_keeps_an_agreed_side_and_drops_a_disputed_one(
    into_side: str | None, source_side: str | None, after: str | None
) -> None:
    store, a, b = _store_with_two()
    if into_side is not None:
        store.pilot_iff[a] = into_side
    if source_side is not None:
        store.pilot_iff[b] = source_side
    store.merge_contact(into=a, source=b)
    assert store.pilot_iff.get(a) == after
    assert b not in store.pilot_iff


_ENEMY = IffBelief("enemy", "plain", "type")
_HOSTILE = IffBelief("enemy", "plain", "firing_at_us", hostile=True)
_FRIENDLY = IffBelief("friendly", "plain", "type")


@pytest.mark.parametrize(
    ("into_held", "source_held", "after"),
    [
        (_ENEMY, _HOSTILE, _HOSTILE),
        (_HOSTILE, _FRIENDLY, _HOSTILE),
        (None, _FRIENDLY, _FRIENDLY),
        (_ENEMY, None, _ENEMY),
        (_ENEMY, _FRIENDLY, None),
    ],
)
def test_merge_keeps_hostile_from_either_side(
    into_held: IffBelief | None, source_held: IffBelief | None, after: IffBelief | None
) -> None:
    store, a, b = _store_with_two()
    store.held_iff[a] = into_held
    store.held_iff[b] = source_held
    store.iff_judged_at[b] = 0.0
    store.merge_contact(into=a, source=b)
    assert store.held_iff.get(a) == after
    assert b not in store.held_iff and b not in store.iff_judged_at


def test_mission_reset_clears_the_pilots_sides() -> None:
    store, a, _ = _store_with_two()
    store.pilot_iff[a] = "enemy"
    store.held_iff[a] = _HOSTILE
    store.iff_judged_at[a] = 1.0
    store.reset_for_new_mission()
    assert store.pilot_iff == {}
    assert store.held_iff == {} and store.iff_judged_at == {}


# -- the command ----------------------------------------------------------------


def _console(monkeypatch: pytest.MonkeyPatch) -> tuple[CrewConsole, ContactStore]:
    store = ContactStore()
    store.ingest(
        [
            _observation_for_follow(
                obs_id="OBS_TRUCK",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                clock=2,
                range_m=3000.0,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    console = CrewConsole(store=store, enrichment=_enrichment_context(monkeypatch))
    console.on_ground = False
    return console, store


def test_set_identification_sets_the_side_and_reads_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console, store = _console(monkeypatch)
    install_rules(console)
    lines = console.handle_command(
        "set_identification",
        now_sim=0.0,
        slots={"descriptor": "truck", "clock": 2, "identification": "enemy"},
    )
    (contact,) = store.contacts
    assert store.pilot_iff == {contact.id: "enemy"}
    assert lines == ["Copy, truck 2 o'clock enemy."]


def test_set_identification_without_a_side_or_a_target_says_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console, store = _console(monkeypatch)
    install_rules(console)
    missing_side = console.handle_command(
        "set_identification", now_sim=0.0, slots={"descriptor": "truck"}
    )
    missing_target = console.handle_command(
        "set_identification", now_sim=0.0, slots={"identification": "enemy"}
    )
    assert missing_side[0].startswith("say again")
    assert missing_target[0].startswith("say again")
    assert store.pilot_iff == {}


def test_set_identification_with_nothing_to_set_says_no_contact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console = CrewConsole(
        store=ContactStore(), enrichment=_enrichment_context(monkeypatch)
    )
    install_rules(console)
    console.on_ground = False
    lines = console.handle_command(
        "set_identification",
        now_sim=0.0,
        slots={"clock": 2, "identification": "friendly"},
    )
    assert lines == ["no contact"]


# -- speech -------------------------------------------------------------------


def _facts() -> dict[str, object]:
    return {
        "classification": {"value": "OP_TRUCK", "level": "class"},
        "relative_now": {"clock_position": 2, "range_m": 3000.0},
    }


def test_readback_and_contradiction_wording() -> None:
    # Readback: "Copy, <what> <clock> <IFF>".
    assert render_iff_readback(_facts(), "neutral").text == (
        "Copy, truck 2 o'clock neutral."
    )
    assert render_iff_contradiction(_facts(), "enemy").text == (
        "Check identification, truck 2 o'clock looks enemy."
    )


def test_scheduler_tells_a_contradiction_once_and_never_an_update_for_the_pilots_side(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console, store = _console(monkeypatch)
    enrichment = console.enrichment
    assert enrichment is not None
    scheduler = CalloutScheduler()
    (contact,) = store.contacts
    enrichment.iff_facts = {contact.id: {"verdict": "enemy", "strength": "plain"}}
    # BL-B186: "Contact, looking." first, then the report.
    assert scheduler.tick(store, now_sim=0.0, enrichment=enrichment)
    first = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim, enrichment=enrichment
    )
    assert first and first[0].startswith("Enemy truck")

    pilot = {"verdict": "friendly", "strength": "plain", "pilot_set": True}
    enrichment.iff_facts = {contact.id: {**pilot, "contradicted_by": None}}
    quiet = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
    )
    assert quiet == []  # the readback was the announcement

    enrichment.iff_facts = {contact.id: {**pilot, "contradicted_by": "enemy"}}
    told = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
    )
    assert told == ["Check identification, truck 2 o'clock looks enemy."]
    again = scheduler.tick(
        store, now_sim=scheduler.busy_until_sim + 1.0, enrichment=enrichment
    )
    assert again == []
