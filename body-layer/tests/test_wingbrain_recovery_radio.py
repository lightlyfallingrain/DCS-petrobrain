from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from wingbrain.radio_client import RadioClient, RadioRecoveryCall
from wingbrain.radio_worker import RadioWorker
from wingbrain.recovery_message import FLARE_COLORS, RecoveryMessage
from wingbrain.recovery_radio import (
    FLARE_DELAY_S,
    REQUEST_RETRY_S,
    REQUEST_WAIT_S,
    SEARCH_S,
    AircraftPosition,
    RecoveryRadio,
)

FREQUENCY = 125_000_000


class Worker(RadioWorker):
    def __init__(self) -> None:
        super().__init__(RadioClient("http://unused"))
        self.sent: list[tuple[str, RecoveryMessage, int | None]] = []
        self.attempted: list[RecoveryMessage] = []
        self.admit = True

    @property
    def epoch(self) -> str:
        return "epoch"

    def recovery_frequency(self, number: int) -> int:
        return FREQUENCY

    def transmit_recovery(
        self,
        speech: str,
        message: RecoveryMessage,
        *,
        actor: int | None = None,
        petrovich: bool = False,
        expected_hz: int | None = None,
    ) -> bool:
        assert expected_hz in (FREQUENCY, FREQUENCY + 500)
        self.attempted.append(message)
        if self.admit:
            self.sent.append((speech, message, actor))
        return self.admit


@dataclass
class Fixture:
    now: float = 100.0
    worker: Worker = field(default_factory=Worker)
    members: dict[int, object] = field(
        default_factory=lambda: {3: object(), 4: object()}
    )
    presentation: list[dict[str, object]] = field(default_factory=list)
    moves: list[tuple[int, str, int | None, int | None]] = field(default_factory=list)
    visible_cue: tuple[float, float] | None = None
    state: dict[int, dict[str, object]] = field(
        default_factory=lambda: {4: {"episode": 10, "lead": 3, "visual": False}}
    )
    reject_dcs: bool = False
    rule_dispatch: Callable[[int | None], None] | None = None
    presentation_queue: Callable[[dict[str, object]], bool] | None = None
    clear_presentations: Callable[[], None] = lambda: None

    def __post_init__(self) -> None:
        self.radio = RecoveryRadio(
            self.worker,
            now=lambda: self.now,
            player=lambda: 1,
            source=lambda number: AircraftPosition(
                number, "Mi-24P" if number == 1 else "Mi-8MT", 1500, 1000, 200, self.now
            ),
            status=lambda number, _now: self.state.get(number, {}),
            move=self._move,
            sighting=lambda *_: self.visible_cue,
            present=self.presentation_queue or self._present,
            clear_presentations=self.clear_presentations,
            dispatch=self._dispatch,
        )
        self.radio.refresh(5, 0.0, self.members)

    def _move(
        self,
        actor: int,
        operation: str,
        _now: float,
        *,
        episode: int | None = None,
        x: int | None = None,
        z: int | None = None,
    ) -> bool:
        self.moves.append((actor, operation, x, z))
        return True

    def _present(self, message: dict[str, object]) -> bool:
        self.presentation.append(message)
        return not self.reject_dcs

    def _dispatch(self, actor: int | None) -> None:
        if self.rule_dispatch is not None:
            self.rule_dispatch(actor)
            return
        self.radio.action(actor, "respond", None)
        self.radio.action(actor, "receive", None)
        self.radio.action(actor, "flare_cue", 10)

    def receive(
        self,
        sender: str,
        message: RecoveryMessage,
        *recipients: int,
        cockpit_heard: bool = False,
    ) -> None:
        self.radio.receive(
            RadioRecoveryCall(
                message,
                sender,
                frozenset(recipients),
                ("epoch", 100),
                FREQUENCY + 500,
                cockpit_heard,
            )
        )


def test_stores_and_spends_separate_flare_stocks_by_color() -> None:
    f = Fixture()
    for number in range(1, 10):
        request = RecoveryMessage("request_flare", 3, number)
        f.receive("wingman-4", request, 3)
    assert [row["color"] for row in f.presentation] == [
        color for color in FLARE_COLORS for _ in range(2)
    ]
    assert [sent.color for _, sent, _ in f.worker.sent] == [
        row["color"] for row in f.presentation
    ]
    f.receive("wingman-4", RecoveryMessage("request_flare", 3, 5), 3)
    assert len(f.presentation) == 8
    assert f.worker.sent[-1][1].color == f.presentation[4]["color"]
    f.receive("wingman-4", RecoveryMessage("request_flare", 1, 1, cockpit=True))
    assert len(f.presentation) == 8
    f.receive(
        "wingman-4",
        RecoveryMessage("request_flare", 1, 1, cockpit=True),
        cockpit_heard=True,
    )
    assert f.presentation[-1]["number"] == 1 and f.presentation[-1]["color"] == "red"
    assert len(f.radio.effects()) == 9
    f.radio.refresh(5, 100.0, f.members)
    assert not f.radio.effects()
    f.receive("wingman-4", RecoveryMessage("request_flare", 3, 1), 3)
    assert len(f.presentation) == 10 and f.presentation[-1]["color"] == "red"


def test_refused_presentation_reuses_single_modeled_cue_and_release() -> None:
    f = Fixture(reject_dcs=True)
    request = RecoveryMessage("request_flare", 3, 5)
    f.receive("wingman-4", request, 3)
    f.receive("wingman-4", request, 3)
    assert len(f.presentation) == len(f.radio.effects()) == 1
    assert [message.color for _, message, _ in f.worker.sent] == ["red", "red"]


def test_radio_report_acknowledgement_and_flare_require_active_request() -> None:
    f = Fixture()
    assert f.radio.action(4, "search", 10)["ok"]
    assert not f.radio.action(4, "request", 10)["ok"]
    f.now += SEARCH_S
    assert f.radio.action(4, "request", 10)["ok"]
    request = f.worker.sent[-1][1].request
    f.receive("wingman-3", RecoveryMessage("position", 4, request + 1, 101, 202), 4)
    assert len(f.moves) == 1
    f.receive("wingman-3", RecoveryMessage("position", 4, request, 101, 202), 4)
    assert f.moves[-1] == (4, "search", 101, 202)
    assert f.worker.sent[-1][1].code == "copy"
    f.now += FLARE_DELAY_S
    assert f.radio.action(4, "flare", 10)["ok"]
    f.receive("wingman-3", RecoveryMessage("flare", 4, request, color="green"), 4)
    assert len(f.moves) == 2  # A heard color supplies no sighting.
    f.visible_cue = (137.6, 248.1)
    f.radio.poll()
    assert f.moves[-1] == (4, "search", 138, 248)
    f.now += REQUEST_WAIT_S
    assert not f.radio.action(4, "fallback", 10)["ok"]


def test_fallback_requires_the_same_unanswered_episode() -> None:
    f = Fixture()
    f.radio.action(4, "search", 10)
    f.now += SEARCH_S
    f.radio.action(4, "request", 10)
    f.now += REQUEST_WAIT_S
    assert not f.radio.action(4, "fallback", 9)["ok"]
    assert f.radio.action(4, "fallback", 10)["ok"]
    assert f.moves[-1] == (4, "fallback", None, None)


def test_position_admission_retries_with_same_request_only_until_queued() -> None:
    f = Fixture()
    f.worker.admit = False
    f.radio.action(4, "search", 10)
    f.now += SEARCH_S
    assert f.radio.action(4, "request", 10) == {"ok": False, "retry_s": REQUEST_RETRY_S}
    assert not f.worker.sent
    f.now += REQUEST_RETRY_S
    f.worker.admit = True
    assert f.radio.action(4, "request", 10) == {"ok": True}
    assert len(f.worker.attempted) == 2
    assert f.worker.attempted[0] == f.worker.attempted[1]
    f.now += REQUEST_RETRY_S
    assert f.radio.action(4, "request", 10) == {"ok": False}
    assert len(f.worker.sent) == 1


def test_position_admission_stops_when_its_retry_window_expires() -> None:
    f = Fixture()
    f.worker.admit = False
    f.radio.action(4, "search", 10)
    f.now += SEARCH_S
    assert f.radio.action(4, "request", 10).get("retry_s")
    f.now += REQUEST_WAIT_S + 1
    assert f.radio.action(4, "request", 10) == {"ok": False}
    assert not f.radio.action(4, "fallback", 10)["ok"]
    assert len(f.worker.attempted) == 1


def test_peer_recall_sends_own_position_and_only_current_lead_can_redirect() -> None:
    f = Fixture()
    assert not f.radio.recall_follower(3, 3)
    assert not f.radio.recall_follower(1, 4)
    assert f.radio.recall_follower(3, 4)
    _, recall, actor = f.worker.sent[-1]
    assert actor == 3 and recall == RecoveryMessage("recall", 4, 0, 1500, 1000)
    assert RecoveryMessage.from_wire(recall.wire(), "wingman-3") == recall
    assert (
        RecoveryMessage.from_wire(
            RecoveryMessage("recall", "flight", 0, 1500, 1000).wire(), "wingman-3"
        )
        is None
    )
    f.receive("player", RecoveryMessage("recall", 4, 0, 10, 20), 4)
    f.receive("wingman-3", recall)
    assert not f.moves
    f.receive("wingman-3", recall, 4)
    assert f.moves == [(4, "recall", 1500, 1000)]


@pytest.mark.parametrize("operation", ["rendezvous", "recall"])
def test_rendezvous_requires_received_player_order(operation: str) -> None:
    f = Fixture()
    f.state[3] = {"episode": 9, "lead": 1}
    order = RecoveryMessage(operation, "flight", 0, 600, 700)
    f.receive("player", order)
    assert not f.moves
    f.receive("player", order, 3, 4)
    assert f.moves == [(3, operation, 600, 700)]
    assert RecoveryMessage.from_wire(order.wire(), "wingman-3") is None


def test_real_radio_only_delivers_heard_and_locally_submitted_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from http.server import ThreadingHTTPServer
    from importlib import import_module
    from pathlib import Path
    from threading import Thread

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    service = import_module("flight_radio.service")
    make_handler = import_module("flight_radio.__main__").make_handler
    cockpit_hz = FREQUENCY
    radio = service.Radio(
        lambda: service.PlayerRadio(cockpit_hz, cockpit_hz), lambda *_: False
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        server_thread = Thread(target=server.serve_forever)
        server_thread.start()
        client = RadioClient(f"http://127.0.0.1:{server.server_port}")
        members = ((3, FREQUENCY + 2_000_000), (4, FREQUENCY))
        try:
            assert not client.poll(5, members)
            one = RecoveryMessage("request_flare", 1, 1, cockpit=True)
            untrusted = client.send("wingman-4", "One, signal flare.", one.wire())
            assert untrusted is not None
            assert not client.poll(5, members)
            sent = client.send(
                "wingman-4", "One, signal flare.", one.wire(), record_command=True
            )
            assert sent is not None and not sent.playback_queued
            heard = client.poll(5, members)
            assert len(heard) == 1
            assert isinstance(heard[0], RadioRecoveryCall) and heard[0].cockpit_heard
            assert not heard[0].recipients
            assert not client.poll(5, members)
            three = RecoveryMessage("request_flare", 3, 2)
            assert client.send(
                "wingman-4", "Three, signal flare.", three.wire(), record_command=True
            )
            assert not client.poll(5, members)
            recall = RecoveryMessage("recall", 4, 0, 1500, 1000)
            assert client.send(
                "wingman-3", "Four, rejoin here.", recall.wire(), record_command=True
            )
            assert not client.poll(5, members)
            members = ((3, FREQUENCY), (4, FREQUENCY))
            assert not client.poll(5, members)
            assert client.send(
                "wingman-3", "Four, rejoin here.", recall.wire(), record_command=True
            )
            heard = client.poll(5, members)
            assert len(heard) == 1
            assert isinstance(heard[0], RadioRecoveryCall)
            assert heard[0].recipients == {4} and heard[0].message == recall
            cockpit_hz += 2_000_000
            assert client.send(
                "wingman-4", "One, signal flare.", one.wire(), record_command=True
            )
            assert not client.poll(5, members)
        finally:
            client.close()
            server.shutdown()
            server_thread.join()


def test_peer_recall_leaves_visual_formation_gate_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_wingbrain_visual_recovery import RecoveryFlight, _poll

    from perception.wingman_source import VisualSighting
    from wingbrain.lead_vision import LeadVision
    from wingbrain.manager import WingbrainManager

    monkeypatch.setattr("wingbrain.manager.CONTROLLER", 1)
    feeds = RecoveryFlight()
    manager = WingbrainManager(feeds, theatre=lambda: "Caucasus", sightline_feeds=feeds)
    sees_three = False

    def observe(
        _self: LeadVision,
        _perception: object,
        lead_id: int,
        now_sim: float,
        **_kwargs: object,
    ) -> VisualSighting | None:
        if sees_three and lead_id == 3:
            return VisualSighting(now_sim, 1500, 1000, 300, 10, "eye")
        return None

    monkeypatch.setattr(LeadVision, "update", observe)
    _poll(feeds, manager)
    _poll(feeds, manager)
    members = {member.number: member for member in manager.wingbrains}
    four = members[4]

    def dispatch(actor: int | None) -> None:
        radio.action(actor, "receive", None)

    radio = RecoveryRadio(
        Worker(),
        now=lambda: feeds.t_sim,
        player=lambda: 1,
        source=lambda _: None,
        status=manager.recovery_status,
        move=manager.recovery_action,
        sighting=manager.recovery_flare_sighting,
        present=lambda _: True,
        dispatch=dispatch,
    )
    radio.refresh(11, 0.0, members)
    assert manager.recovery_action(4, "rendezvous", feeds.t_sim, x=600, z=700)
    assert four.goal is not None and four.goal.kind == "rendezvous"
    radio.receive(
        RadioRecoveryCall(
            RecoveryMessage("recall", 4, 0, 10, 20),
            "player",
            frozenset({4}),
            ("epoch", 100),
            FREQUENCY,
        )
    )
    assert four.goal.kind == "rendezvous"
    radio.receive(
        RadioRecoveryCall(
            RecoveryMessage("recall", 4, 0, 1500, 1000),
            "wingman-3",
            frozenset({4}),
            ("epoch", 101),
            FREQUENCY,
        )
    )
    _poll(feeds, manager)
    assert four.goal.kind == "recover_to" and (four.goal.x, four.goal.z) == (1500, 1000)
    sees_three = True
    _poll(feeds, manager)
    assert four.goal.kind == "follow" and four.goal.leader == 3


def test_shipped_lua_retries_position_after_worker_refuses_admission() -> None:
    from belief.contacts import ContactStore
    from belief.crew_console import CrewConsole
    from rules.actions import ACTION_NAMESPACES, ActionContext
    from rules.engine import RuleSet
    from rules.loader import DEFAULT_RULES_DIR
    from rules.sandbox import RuleSandbox
    from wingbrain.radio import WingmanRadio
    from wingbrain.triggers import WINGMAN_NO_VISUAL

    f = Fixture()
    sandbox = RuleSandbox()
    context = ActionContext(
        console=CrewConsole(store=ContactStore()),
        now_sim=lambda: f.now,
        wingman_recovery_state=f.radio.state,
        wingman_recovery_action=f.radio.action,
    )
    rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, context)
    assert not rules.failures
    delivery = WingmanRadio(lambda: rules, sandbox, context.wingman_scope, None)
    f.worker.admit = False
    assert delivery.trigger(WINGMAN_NO_VISUAL, 4) == ([], False)
    f.now += SEARCH_S
    assert not rules.advance_delayed_triggers(f.now, sandbox, None).error
    assert len(f.worker.attempted) == 1 and not f.worker.sent
    f.worker.admit = True
    f.now += REQUEST_RETRY_S
    assert not rules.advance_delayed_triggers(f.now, sandbox, None).error
    assert len(f.worker.sent) == 1
    assert f.worker.attempted[0] == f.worker.attempted[1]


def test_shipped_lua_applies_only_effective_leads_received_recall() -> None:
    from belief.contacts import ContactStore
    from belief.crew_console import CrewConsole
    from rules.actions import ACTION_NAMESPACES, ActionContext
    from rules.engine import RuleSet
    from rules.loader import DEFAULT_RULES_DIR
    from rules.sandbox import RuleSandbox
    from wingbrain.radio import WingmanRadio
    from wingbrain.triggers import WINGMAN_RECOVERY_UPDATE

    f = Fixture()
    sandbox = RuleSandbox()
    context = ActionContext(
        console=CrewConsole(store=ContactStore()),
        now_sim=lambda: f.now,
        wingman_recovery_state=f.radio.state,
        wingman_recovery_action=f.radio.action,
    )
    rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, context)
    assert not rules.failures
    delivery = WingmanRadio(lambda: rules, sandbox, context.wingman_scope, None)

    def dispatch(actor: int | None) -> None:
        assert actor is not None
        assert delivery.trigger(WINGMAN_RECOVERY_UPDATE, actor) == ([], False)

    f.rule_dispatch = dispatch
    f.receive("player", RecoveryMessage("recall", 4, 0, 10, 20), 4)
    assert not f.moves
    f.receive("wingman-3", RecoveryMessage("recall", 4, 0, 1500, 1000), 4)
    assert f.moves == [(4, "recall", 1500, 1000)]


def test_blocked_dcs_presentation_leaves_crew_and_radio_ready_and_clears_old_mission() -> (
    None
):
    from threading import Event

    from wingbrain.flare_presenter import FlarePresenter

    started, release, completed, second_sent = Event(), Event(), Event(), Event()
    calls: list[dict[str, object]] = []

    def post(message: dict[str, object]) -> None:
        calls.append(message)
        if len(calls) == 1:
            started.set()
            release.wait(2)
            completed.set()
        else:
            second_sent.set()

    presenter = FlarePresenter(post, lambda: 100.0, clock=lambda: 0.0)
    f = Fixture(
        presentation_queue=presenter.submit,
        clear_presentations=presenter.clear,
    )
    presenter.open()
    try:
        first = RecoveryMessage("request_flare", 3, 1)
        f.receive("wingman-4", first, 3)
        assert started.wait(1)
        assert not completed.is_set()
        f.receive("wingman-4", first, 3)
        f.receive("wingman-4", RecoveryMessage("request_flare", 3, 2), 3)
        assert len(f.radio.effects()) == 2
        assert [sent.color for _, sent, _ in f.worker.sent] == ["red", "red", "red"]
        assert len(calls) == 1
        assert not completed.is_set()

        # The Hook sequence can repeat after restart. The receipt changes.
        f.radio.refresh(5, 20.0, f.members)
        f.receive("wingman-4", RecoveryMessage("request_flare", 3, 3), 3)
        release.set()
        assert second_sent.wait(1)
        assert [call["goal_id"] for call in calls] == [1, 3]
        assert [effect.key for effect in f.radio.effects()] == [3]
    finally:
        presenter.close()
        release.set()
        presenter._thread.join(1)


def test_lua_can_select_temporary_two_only_for_four_after_unanswered_request(
    tmp_path: Path,
) -> None:
    from belief.contacts import ContactStore
    from belief.crew_console import CrewConsole
    from rules.actions import ACTION_NAMESPACES, ActionContext
    from rules.engine import RuleSet, run_trigger_handlers
    from rules.sandbox import RuleSandbox
    from wingbrain.radio import WingmanRadio
    from wingbrain.triggers import WINGMAN_RECOVERY_UPDATE

    f = Fixture()
    sandbox = RuleSandbox()
    context = ActionContext(
        console=CrewConsole(store=ContactStore()),
        wingman_recovery_state=f.radio.state,
        wingman_recovery_action=f.radio.action,
    )
    (tmp_path / "select.lua").write_text(
        """when.trigger("wingman-recovery-update", "wingman", function()
          wingman.recovery("fallback_two", 10)
        end)
        when.trigger("seat-pilot", "any", function()
          wingman.recovery("fallback_two", 10)
        end)""",
        encoding="utf-8",
    )
    rules = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, context)
    assert not rules.failures
    delivery = WingmanRadio(lambda: rules, sandbox, context.wingman_scope, None)
    f.radio.action(4, "search", 10)
    f.now += SEARCH_S
    assert f.radio.action(4, "request", 10)["ok"]
    assert delivery.trigger(WINGMAN_RECOVERY_UPDATE, 4) == ([], False)
    f.now += REQUEST_WAIT_S
    assert delivery.trigger(WINGMAN_RECOVERY_UPDATE, 3) == ([], False)
    assert not run_trigger_handlers(rules, "seat-pilot", "pilot", sandbox).error
    f.state[4]["episode"] = 11
    assert delivery.trigger(WINGMAN_RECOVERY_UPDATE, 4) == ([], False)
    assert f.moves == [(4, "search", None, None)]
    f.state[4]["episode"] = 10
    assert delivery.trigger(WINGMAN_RECOVERY_UPDATE, 4) == ([], False)
    assert f.moves[-1] == (4, "fallback_two", None, None)
