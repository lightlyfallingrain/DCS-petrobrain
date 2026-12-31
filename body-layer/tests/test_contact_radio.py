"""WB-12 across shipped voice rules, loopback radio and local contact belief."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from typing import cast

import pytest
from shipped_rules import install_rules
from test_crew_console import _store_with_armor_and_truck
from test_radio_replies import _Clock, _Speech
from test_wingbrain_lifecycle import FakeFeeds
from test_wingbrain_radio import _manager

from belief.cardinality import OP_GROUP, new_cardinality_belief
from belief.contacts import ContactStore
from belief.decay import certainty_of
from perception.radio_report import TargetReport
from perception.source import SOURCE_PETROVICH_RADIO, OwnshipState
from perception.wingman_source import WingmanPerception
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.contact_radio import ContactRadio
from wingbrain.radio import WingmanRadio, WingmanSpeech
from wingbrain.radio_client import RadioClient, RadioCommand, RadioContactCall
from wingbrain.radio_exchange import ReplyScheduler
from wingbrain.radio_replies import WingmanReplies
from wingbrain.radio_worker import RadioWorker

_HZ = 125_000_000


@pytest.mark.parametrize(
    ("report_for", "interruption", "resumes"),
    [
        ("armor", None, True),
        ("group", None, True),
        ("truck", None, False),
        ("armor", "abort", False),
        ("armor", "readback", False),
        ("armor", "binding", False),
        ("armor", "retune", False),
        ("armor", "status-before", True),
        ("armor", "status-queued", True),
        ("armor", "status-during", True),
    ],
)
def test_report_round_trip_and_original_order(
    monkeypatch: pytest.MonkeyPatch,
    report_for: str,
    interruption: str | None,
    resumes: bool,
) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    from flight_radio.__main__ import make_handler
    from flight_radio.service import PlayerRadio, Radio

    store, _, console, armor, _truck = _store_with_armor_and_truck(monkeypatch)
    assert console.enrichment is not None
    original_frame = console.enrichment.ownship
    install_rules(console)
    manager = _manager(FakeFeeds(), "Two", "Three", "Four")
    members = {member.number: member for member in manager.wingbrains}
    source = WingmanPerception()
    source._last_observation.update({50: "OBS_ARMOR", 51: "OBS_TRUCK"})
    # Three already knows the contact. Four will be on another frequency.
    observation = store.observations["OBS_ARMOR"]
    group = report_for == "group"
    object_ids = {50}
    if group:
        armor.cardinality = new_cardinality_belief(OP_GROUP, 0.0)
        observation = replace(observation, count_bucket=OP_GROUP.name)
        object_ids.add(52)
    members[3].belief.ingest([observation], 0.0)
    for object_id in object_ids:
        source._last_observation[object_id] = observation.id
        members[3].perception._last_observation[object_id] = observation.id
    spoken: list[tuple[str, int, str | None]] = []

    def speak(text: str, frequency: int, correlation: str | None) -> bool:
        spoken.append((text, frequency, correlation))
        return True

    radio = Radio(
        lambda: PlayerRadio(_HZ, _HZ), lambda *_: False, speak_petrovich=speak
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        worker = RadioWorker(RadioClient(f"http://127.0.0.1:{server.server_port}"))
        worker.open()
        clock = _Clock(monotonic())
        speech = _Speech()
        replies = WingmanReplies(
            cast(WingmanSpeech, speech),
            clock=clock,
            tuned=worker.tuned,
            scheduler=ReplyScheduler(
                gap_s=0, reply_timeout_s=1, playback_timeout_s=5, exchange_timeout_s=30
            ),
        )
        contacts = ContactRadio(
            worker,
            replies,
            store,
            lambda: (source,),
            lambda: console.enrichment.ownship,
            lambda: 0.0,
            manager.submit,
            clock=clock,
        )
        console.wingman_share_contact = contacts.share
        ctx = ActionContext(
            console=console,
            now_sim=lambda: 0.0,
            wingman_command=manager.submit,
            wingman_view=manager.rule_view,
            wingman_belief=manager.belief,
            wingman_has_target=manager.has_target,
        )
        sandbox = RuleSandbox()
        rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)
        crew_radio = WingmanRadio(
            lambda: rules,
            sandbox,
            ctx.wingman_scope,
            None,
            replies=replies,
            contacts=contacts,
        )

        def poll_until(predicate):
            deadline = monotonic() + 2.0
            while monotonic() < deadline:
                calls = worker.poll(
                    1, tuple(members), initial_frequency_hz=_HZ, identities=members
                )
                if predicate(calls):
                    return calls
                sleep(0.01)
            pytest.fail("radio exchange timed out")

        def request_status() -> None:
            worker.transmit("status", "wingman_status", None, 2)
            [status] = poll_until(bool)
            assert isinstance(status, RadioCommand)
            assert status.token == "wingman_status"
            assert not crew_radio.receive(status)

        def wait_for_reply() -> None:
            for _ in range(4):
                replies.poll()
                if speech.queued:
                    return
                clock.now += 1.1
            pytest.fail("readback was never queued")

        def play_reply(
            *, finished: bool = True, during: Callable[[], None] | None = None
        ) -> str:
            wait_for_reply()
            [line] = speech.queued
            speech.queued.clear()
            assert line.claim()
            line.done(True)
            if during is not None:
                during()
            replies.playback_ended(line.correlation_id, clock.now, finished)
            replies.poll()
            return line.text

        try:
            poll_until(lambda _: worker.epoch is not None)
            worker.retune(4, _HZ, _HZ + 100_000)
            replies.refresh(1, members)
            contacts.refresh(1, members)
            designation = "group" if group else "armor"
            worker.transmit(
                f"engage {designation} at two o'clock three kilometres with guns",
                "wingman_engage",
                {
                    "descriptor": designation,
                    "clock": 2,
                    "range_km": 3,
                    "weapon": "guns",
                },
                "flight",
            )
            [order] = poll_until(bool)
            assert isinstance(order, RadioCommand)
            assert order.recipients == {2, 3}
            assert not crew_radio.receive(order)
            assert [
                (entry.command.kind, entry.command.number)
                for entry in manager._commands
            ] == [
                ("set_target", 3),
                ("engage", 3),
            ]
            manager._commands.clear()
            assert play_reply() == "Two, No contact. Send target data."
            assert play_reply() == "Three, Engaging."

            # Store the order-time reference frame. Petrovich reports after
            # the player's heading changes and that contact leaves clock two.
            console.enrichment.ownship = replace(original_frame, heading_true_deg=120.0)
            assert (
                console.handle_command(
                    "share_wingman_contact", 0.0, {"descriptor": report_for}
                )
                == []
            )
            source._last_observation[50] = "newer-visual"
            [incoming] = poll_until(bool)
            assert isinstance(incoming, RadioContactCall)
            assert incoming.recipients == {2, 3}
            assert spoken[0][1:] == (_HZ, incoming.correlation_id)
            assert spoken[0][0].startswith("Target data.")
            assert incoming.report.wire().keys() == {
                "kind",
                "key",
                "x",
                "z",
                "alt_m",
                "observed_sim",
                "classification",
                "level",
                "on_surface",
                "is_group",
                "uncertainty_m",
            }
            assert incoming.report.is_group == group
            if report_for != "truck":
                assert incoming.report.x == pytest.approx(armor.last_position.x)
                assert incoming.report.z == pytest.approx(armor.last_position.z)
            assert not crew_radio.receive(incoming)
            [contact] = members[2].belief.contacts
            assert contact.last_percept.source == SOURCE_PETROVICH_RADIO
            if group:
                assert contact.cardinality is not None
                assert contact.cardinality.lo > 1
            assert contact.last_percept.position_uncertainty is not None
            assert contact.live_los_clear is None
            assert certainty_of(contact, 0.0) != "observed"
            assert not members[4].belief.contacts
            assert not manager._commands
            # Duplicate delivery must retain a single measurement and covariance.
            estimate = contact.position
            assert not crew_radio.receive(incoming)
            assert members[2].belief.contacts == [contact]
            assert contact.position == estimate
            if resumes:
                assert members[2].target_objects(contact.id, 0.0) == object_ids
                assert contacts._orders[2].matches(members[2].belief, contact.id, 0.0)
            assert incoming.correlation_id is not None
            contacts.poll()
            replies.poll()
            assert not speech.queued
            if interruption == "abort":
                assert not crew_radio.receive(
                    RadioCommand("abort", "wingman_disengage", None, frozenset({2}))
                )
                assert manager._commands.popleft().command.kind == "rejoin"
                assert play_reply() == "Two."
            elif interruption == "binding":
                members[2].radio_objects._bindings.clear()
            elif interruption == "retune":
                worker.retune(2, _HZ, _HZ + 200_000)
            if interruption == "status-before":
                request_status()
            contacts.playback_ended(incoming.correlation_id, clock.now, True)
            contacts.poll()
            assert not manager._commands
            if interruption == "status-before":
                assert play_reply().startswith("Two, Weapons status unavailable.")
            elif interruption == "status-queued":
                wait_for_reply()
                assert speech.queued[0].text == "Two, Target data received."
                request_status()
            expected_number = "Three" if interruption == "retune" else "Two"
            assert (
                play_reply(
                    finished=interruption != "readback",
                    during=request_status if interruption == "status-during" else None,
                )
                == f"{expected_number}, Target data received."
            )
            if resumes:
                assert [
                    (
                        entry.command.kind,
                        entry.command.number,
                        entry.command.contact,
                        entry.command.weapon,
                    )
                    for entry in manager._commands
                ] == [
                    ("set_target", 2, contact.id, None),
                    ("engage", 2, contact.id, "cannon"),
                ]
            else:
                assert not manager._commands
            count = len(manager._commands)
            if interruption != "retune":
                assert play_reply() == "Three."
            if interruption in {"status-queued", "status-during"}:
                assert play_reply().startswith("Two, Weapons status unavailable.")
            assert len(manager._commands) == count
        finally:
            worker.close()
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("x", float("inf")),
        ("observed_sim", float("nan")),
        ("observed_sim", 10**400),
        ("uncertainty_m", -1.0),
        ("level", True),
        ("on_surface", "yes"),
        ("key", "42"),
        ("object_id", 1),
    ],
)
def test_contact_wire_validation(key: str, invalid: object) -> None:
    report = TargetReport("01" * 16, 50.0, 60.0, 0.0, 50.0, 2.0, "OP_ARMORED", 2, True)
    assert TargetReport.from_wire(report.wire()) == report
    assert TargetReport.from_wire({**report.wire(), key: invalid}) is None


def test_radio_group_preserves_position_age_uncertainty_and_provenance() -> None:
    report = TargetReport(
        "01" * 16, 300.0, 400.0, 42.0, 40.0, 5.0, "OP_ARMORED", 2, True, True
    )
    store = ContactStore()
    observer = OwnshipState(20.0, 100.0, 200.0, 500.0, 270.0)
    contact = store.ingest_radio_report(report, observer, 20.0)
    assert contact is not None
    assert contact.last_seen_sim == 5.0
    assert contact.last_position.x == pytest.approx(300.0)
    assert contact.last_position.z == pytest.approx(400.0)
    assert contact.last_position.alt_m == 42.0
    assert contact.cardinality is not None
    assert contact.cardinality.lo > 1
    assert contact.last_percept.source == SOURCE_PETROVICH_RADIO
    assert contact.last_position_uncertainty_m >= 40.0
