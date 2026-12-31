"""Standalone mission marks through shipped ICS rules and loopback radio."""

from __future__ import annotations

from http.server import ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from typing import cast

import pytest
from test_radio_replies import _Clock, _Speech
from test_wingbrain_lifecycle import FakeFeeds, _roster

from aircraft_client import AircraftLayerClient
from audio_events_api import AudioEventInbox, PlaybackEvent
from belief.audio_client import AudioAdapterClient
from belief.briefing import MissionReading
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from body import ConsolePerceptionRunner, _bind_mark_radio, _mark_ops_fn
from dcs_coords.snail import snail_to_dcs
from mission_memory.marks import mark_point
from mission_memory.store import MissionMemory
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.manager import WingbrainManager
from wingbrain.mark_radio import MarkRadio
from wingbrain.radio import WingmanRadio, WingmanSpeech
from wingbrain.radio_client import (
    RadioClient,
    RadioCommand,
    RadioMarkCall,
    RadioReception,
)
from wingbrain.radio_exchange import ReplyScheduler
from wingbrain.radio_mark import MarkReport
from wingbrain.radio_replies import WingmanReplies
from wingbrain.radio_worker import RadioWorker
from wingbrain.wingbrain import Wingbrain

_FREQUENCY = 125_000_000
_GRID_A = "37T CG 5-3-1"
_GRID_B = "37T CG 1-1-3"


def _member(number: int) -> Wingbrain:
    return Wingbrain(str(number), "Mi-24P", number=number, next_tick_at=0.0)


class _ICS:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str]] = []

    def push_speech(self, text: str, *, urgent: bool, correlation_id: str) -> None:
        self.lines.append((text, correlation_id))


def test_mark_exchange_and_mission_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    from flight_radio.__main__ import make_handler
    from flight_radio.service import PlayerRadio, Radio

    transmissions: list[tuple[str, int, str | None]] = []

    audio_available = True
    receive_frequency: int | None = _FREQUENCY
    selected_frequency: int | None = _FREQUENCY
    awaiting_mission: tuple[int, float] | None = (1, 10.0)

    def speak(text: str, frequency: int, correlation: str | None) -> bool:
        transmissions.append((text, frequency, correlation))
        return audio_available

    radio = Radio(
        lambda: (
            PlayerRadio(awaiting_mission=awaiting_mission)
            if awaiting_mission is not None
            else PlayerRadio(selected_frequency, receive_frequency)
        ),
        lambda *_: False,
        speak_petrovich=speak,
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        bootstrap = RadioClient(url)
        worker = RadioWorker(RadioClient(url))
        worker.open()
        try:
            assert (
                bootstrap.poll(1, (), startup_hz=_FREQUENCY, mission_receipt=10.0) == []
            )
            assert radio.state()["player"] == {
                "frequencies_hz": [_FREQUENCY],
                "receive_hz": None,
            }
            assert bootstrap.poll(None, ()) == []
            awaiting_mission = None
            members = {number: _member(number) for number in (2, 3, 4)}
            player_number: int | None = 1
            clock = _Clock(monotonic())
            speech, ics = _Speech(), _ICS()
            replies = WingmanReplies(
                cast(WingmanSpeech, speech),
                clock=clock,
                tuned=worker.tuned,
                scheduler=ReplyScheduler(
                    gap_s=0,
                    reply_timeout_s=1,
                    playback_timeout_s=5,
                    exchange_timeout_s=30,
                ),
            )
            marks = MarkRadio(worker, replies, clock=clock)
            inbox = AudioEventInbox()
            output = StringIO()
            console = CrewConsole(
                store=ContactStore(),
                output=output,
                speech_client=cast(AudioAdapterClient, ics),
                audio_events=inbox,
                wingman_playback_ended=marks.playback_ended,
            )
            console.reset_for_new_mission()
            assert console.wingman_playback_ended is not None
            runner = ConsolePerceptionRunner(
                aircraft_client=cast(AircraftLayerClient, object()),
                theatre="Caucasus",
                last_mission_start_sequence=1,
            )
            memory = MissionMemory()
            for index in range(1, 7):
                position = snail_to_dcs("Caucasus", _GRID_A if index == 3 else _GRID_B)
                mark_point(memory, *position, 0.0)
            mark_point(memory, -5239.783201155922, 115298.26840071048, 0.0)
            ctx = ActionContext(
                console=console,
                now_sim=lambda: 0.0,
                mark_ops=_mark_ops_fn(memory, runner, console),
                theatre=lambda: runner.theatre,
            )
            _bind_mark_radio(ctx, runner, console, marks)
            sandbox = RuleSandbox()
            rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)

            def dispatch(
                token: str, slots: dict[str, int | str] | None
            ) -> tuple[list[str], bool]:
                result = run_rule(rules, token, slots, sandbox)
                return result.lines, result.error

            console.rule_runner = dispatch
            console.set_enabled_rule_ids(
                frozenset(rules.rules), {r.id: r.category for r in rules.rules.values()}
            )
            crew_radio = WingmanRadio(
                lambda: rules,
                sandbox,
                ctx.wingman_scope,
                None,
                replies=replies,
                receive_mark=marks.receive,
            )

            def poll() -> list[RadioReception]:
                replies.refresh(1, members)
                calls = worker.poll(
                    1,
                    tuple(members),
                    initial_frequency_hz=_FREQUENCY,
                    identities=members,
                )
                marks.refresh(1, members, player_number)
                return calls

            def wait_for_call() -> RadioMarkCall:
                deadline = monotonic() + 2.0
                while monotonic() < deadline:
                    batch = poll()
                    if batch:
                        [call] = batch
                        assert isinstance(call, RadioMarkCall)
                        return call
                    sleep(0.01)
                pytest.fail("mark never reached the radio listeners")

            def wait_for_probe() -> None:
                # The worker sends the probe after any queued mark, even
                # if Petrovich's selected channel could not deliver it.
                worker.transmit("probe", "test_probe", None, 2)
                deadline = monotonic() + 2.0
                while monotonic() < deadline:
                    calls = poll()
                    assert not any(isinstance(call, RadioMarkCall) for call in calls)
                    if calls:
                        return
                    sleep(0.01)
                pytest.fail("radio probe did not arrive")

            def play(key: str, outcome: str = "finished") -> None:
                inbox.put(PlaybackEvent(key, outcome, "test", clock.now))
                console.drain_speech_results(0.0)

            def send(index: int, recipient: str | None = None) -> RadioMarkCall:
                slots: dict[str, int | str] = {
                    "index": index,
                    "recipient": recipient or "flight",
                }
                before = len(transmissions)
                assert console.handle_command("send_wingman_mark", 0.0, slots) == [
                    "Copy."
                ]
                assert len(transmissions) == before
                text, key = ics.lines.pop()
                assert text == "Copy."
                play(key)
                return wait_for_call()

            def complete(call: RadioMarkCall, outcome: str = "finished") -> None:
                assert not crew_radio.receive(call)
                play(call.correlation_id, outcome)
                marks.poll()

            def readback() -> str:
                replies.poll()
                [line] = speech.queued
                speech.queued.clear()
                assert line.claim()
                line.done(True)
                replies.playback_ended(line.correlation_id, clock.now)
                replies.poll()
                return line.text

            deadline = monotonic() + 2.0
            while worker.epoch is None and monotonic() < deadline:
                poll()
                sleep(0.01)
            assert worker.epoch is not None
            poll()

            flight = send(3)
            assert flight.recipients == {2, 3, 4}
            assert transmissions[-1] == (
                "Flight, One, set mark 3, snail Charlie Golf 5 3 1",
                _FREQUENCY,
                flight.correlation_id,
            )
            assert all(member.marks == {} for member in members.values())
            complete(flight)
            assert [readback() for _ in range(3)] == [
                "Two, mark 3, snail Charlie Golf 5 3 1",
                "Three",
                "Four",
            ]
            assert all(member.marks == {3: _GRID_A} for member in members.values())

            directed = send(5, "dragonfly12")
            assert directed.recipients == {2}
            assert transmissions[-1][0] == (
                "Dragonfly one two, Dragonfly one one, set mark 5, snail Charlie Golf 1 1 3"
            )
            complete(directed)
            assert readback() == "Dragonfly one two, mark 5, snail Charlie Golf 1 1 3"
            for index in (1, 6, 5):
                complete(send(index, "2"))
                assert readback().startswith(f"Two, mark {index},")
            assert members[2].marks == {1: _GRID_B, 3: _GRID_A, 5: _GRID_B, 6: _GRID_B}
            assert members[3].marks == {3: _GRID_A}

            exact = send(7, "2")
            assert exact.report.snail == "36T YQ 1-2-9"
            complete(exact)
            assert readback() == "Two, mark 7, snail Yankee Quebec 1 2 9"

            worker.retune(4, _FREQUENCY, _FREQUENCY + 100_000)
            partial_flight = send(4)
            assert partial_flight.recipients == {2, 3}
            complete(partial_flight)
            assert readback() == "Two, mark 4, snail Charlie Golf 1 1 3"
            assert readback() == "Three"
            assert members[4].marks == {3: _GRID_A}

            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 9, "recipient": "flight"}
            ) == ["Unable, no mark 9."]
            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 5, "recipient": "colt42"}
            ) == ["Unable, unknown recipient."]
            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 5, "recipient": "dragonfly1"}
            ) == ["Unable, unknown recipient."]
            assert console.handle_command("send_wingman_mark", 0.0, {"index": 5}) == [
                "Say again recipient."
            ]
            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 2, "recipient": "2"}
            ) == ["Copy."]
            _, cut_ics = ics.lines[-1]
            play(cut_ics, "interrupted")
            wait_for_probe()
            audio_available = False
            complete(send(2, "2"), "interrupted")
            assert members[2].marks[2] == _GRID_B
            assert readback() == "Two, mark 2, snail Charlie Golf 1 1 3"
            audio_available = True

            receive_frequency = None
            before = len(transmissions)
            complete(send(2, "3"))
            assert len(transmissions) == before
            assert members[3].marks[2] == _GRID_B
            assert readback() == "Three, mark 2, snail Charlie Golf 1 1 3"
            receive_frequency = _FREQUENCY

            stale = send(2, "2")
            members[2] = _member(2)
            poll()
            complete(stale)
            assert members[2].marks == {}
            replies.poll()
            assert speech.queued == []

            selected_frequency = None
            console.speech_client = None
            sequence = radio.state()["seq"]
            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 2, "recipient": "2"}
            ) == ["Copy."]
            deadline = monotonic() + 2.0
            while radio.state()["seq"] == sequence and monotonic() < deadline:
                sleep(0.01)
            assert radio.state()["seq"] != sequence
            selected_frequency = _FREQUENCY
            wait_for_probe()
            assert members[2].marks == {}
            assert output.getvalue().splitlines()[-1] == "Copy."
            console.speech_client = cast(AudioAdapterClient, ics)

            assert console.handle_command(
                "send_wingman_mark", 0.0, {"index": 4, "recipient": "flight"}
            ) == ["Copy."]
            _, pending_ics = ics.lines[-1]
            before = len(transmissions)
            marks.refresh(2, {}, None)
            play(pending_ics)
            wait_for_probe()
            assert len(transmissions) == before

            feeds = FakeFeeds()
            non_leader_roster = _roster(
                1, ("First", "Mi-24P", False), ("Third", "Mi-24P", False)
            )
            non_leader_roster["members"][0]["number"] = 1
            feeds.roster = non_leader_roster
            manager = WingbrainManager(feeds)
            manager.poll(1, clock.now)
            player_number = manager.player_number
            members = {member.number: member for member in manager.wingbrains}
            assert player_number == 2 and members.keys() == {1, 3}
            poll()

            complete(send(3))
            assert (
                transmissions[-1][0]
                == "Flight, Two, set mark 3, snail Charlie Golf 5 3 1"
            )
            assert readback() == "One, mark 3, snail Charlie Golf 5 3 1"
            assert readback() == "Three"
            complete(send(5, "1"))
            assert (
                transmissions[-1][0] == "One, Two, set mark 5, snail Charlie Golf 1 1 3"
            )
            assert readback() == "One, mark 5, snail Charlie Golf 1 1 3"

            runner.mission_reading = MissionReading(
                key="test",
                theatre="Caucasus",
                source_path=None,
                route=(),
                compact_artifact={
                    "briefing_facts": {"value": {"own_callsign": "Dragonfly12"}}
                },
            )
            complete(send(6, "dragonfly11"))
            assert transmissions[-1][0] == (
                "Dragonfly one one, Dragonfly one two, set mark 6, snail Charlie Golf 1 1 3"
            )
            assert readback() == "Dragonfly one one, mark 6, snail Charlie Golf 1 1 3"
            assert members[1].marks == {3: _GRID_A, 5: _GRID_B, 6: _GRID_B}
            assert members[3].marks == {3: _GRID_A}
        finally:
            worker.close()
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    "changes",
    [
        {"index": True},
        {"index": 0},
        {"index": 10000},
        {"addressee": True},
        {"addressee": None},
        {"snail": "CG 5-3-1"},
        {"snail": "00T CG 5-3-1"},
        {"snail": "37T CG 5-0-1"},
        {"snail": "37T CG 5-3-1-2"},
        {"extra": "value"},
    ],
)
def test_mark_wire_is_closed(changes: dict[str, object]) -> None:
    report = MarkReport(3, _GRID_A, "flight")
    assert MarkReport.from_wire(report.wire()) == report
    assert MarkReport.from_wire({**report.wire(), **changes}) is None


@pytest.mark.parametrize(
    "message",
    [
        "nil",
        '{speech = "Test", data = {kind = "contact"}}',
        '{speech = "Test", data = {kind = "mark", index = 1, snail = "37T CG 5-3-1", addressee = "2", x = 1}}',
    ],
)
def test_radio_transmit_rejects_malformed_lua_messages(
    tmp_path: Path, message: str
) -> None:
    (tmp_path / "test.lua").write_text(
        f'when.speech("test_call", "test call", "always", function() radio.transmit({message}) end)',
        encoding="utf-8",
    )

    def unexpected_transmit(*_args: object) -> str | None:
        pytest.fail("malformed Lua message passed validation")

    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        radio_transmit_mark=unexpected_transmit,
    )
    sandbox = RuleSandbox()
    rules = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    assert run_rule(rules, "test_call", None, sandbox).error


def test_peer_and_debug_orders_require_radio_reception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    from flight_radio.__main__ import make_handler
    from flight_radio.service import PlayerRadio, Radio

    other_hz = _FREQUENCY + 200_000
    player_hz = _FREQUENCY
    awaiting = True
    heard = []

    def speak(text: str, frequency: int, correlation: str | None) -> bool:
        heard.append(text)
        return True

    radio = Radio(
        lambda: (
            PlayerRadio(awaiting_mission=(1, 10.0))
            if awaiting
            else PlayerRadio(player_hz, player_hz)
        ),
        speak,
        speak_petrovich=speak,
    )
    reject_registration = Event()
    rejected = Event()

    class Handler(make_handler(radio)):
        def do_PUT(self) -> None:
            if reject_registration.is_set():
                rejected.set()
                self.send_error(503)
            else:
                super().do_PUT()

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        worker = RadioWorker(RadioClient(f"http://127.0.0.1:{server.server_port}"))
        members = {n: _member(n) for n in (2, 3, 4)}
        worker.open()
        try:

            def poll():
                return worker.poll(
                    1,
                    tuple(members),
                    initial_frequency_hz=_FREQUENCY,
                    identities=members,
                    mission_receipt=10.0,
                )

            def wait_for_call():
                deadline = monotonic() + 2.0
                while monotonic() < deadline:
                    if batch := poll():
                        assert len(batch) == 1
                        return batch[0]
                    sleep(0.01)
                pytest.fail("command did not reach the radio listeners")

            deadline = monotonic() + 2.0
            while worker.epoch is None and monotonic() < deadline:
                poll()
                sleep(0.01)
            assert worker.epoch is not None
            assert radio.state()["player"] == {"frequencies_hz": [], "receive_hz": None}
            awaiting = False
            reject_registration.set()
            worker.retune(2, _FREQUENCY, other_hz)
            worker.retune(3, _FREQUENCY, other_hz)
            assert rejected.wait(2.0)
            seq = radio.state()["seq"]
            assert worker.transmit(
                "Dropped peer course",
                "wingman_heading",
                {"heading_deg": 110},
                "flight",
                actor=2,
            )
            # A later player send proves the worker consumed the peer call while PUT failed.
            assert worker.transmit("probe", "test_probe", None, 2)
            deadline = monotonic() + 2.0
            while radio.state()["seq"] == seq and monotonic() < deadline:
                sleep(0.01)
            assert radio.state()["seq"] == seq + 1
            assert heard == []
            reject_registration.clear()
            assert worker.transmit(
                "Fly peer course",
                "wingman_heading",
                {"heading_deg": 110},
                "flight",
                actor=2,
            )
            peer = wait_for_call()
            assert isinstance(peer, RadioCommand)
            assert peer.sender == "wingman-2"
            assert peer.recipients == {3}
            assert heard == []

            assert worker.transmit_order({"kind": "fly", "heading_deg": 90})
            debug = wait_for_call()
            assert isinstance(debug, RadioCommand)
            assert debug.typed_order == {"kind": "fly", "heading_deg": 90}
            assert debug.recipients == {4}
            assert heard == []

            player_hz = other_hz
            assert worker.transmit(
                "Fly crew course",
                "wingman_heading",
                {"heading_deg": 60},
                3,
                petrovich=True,
            )
            crew = wait_for_call()
            assert isinstance(crew, RadioCommand)
            assert crew.sender == "petrovich"
            assert crew.recipients == {3}
            assert heard == ["Fly crew course"]
        finally:
            reject_registration.clear()
            worker.close()
            server.shutdown()
            thread.join()


def test_local_wingman_authority_cannot_leak_to_another_dispatch(
    tmp_path: Path,
) -> None:
    (tmp_path / "test.lua").write_text(
        'when.speech("test_local", "test local", "always", function(s) wingman.fly(120, nil, nil, nil, s.number) end)',
        encoding="utf-8",
    )
    accepted: list[dict[str, object]] = []

    def submit(data: dict[str, object]) -> dict[str, object]:
        accepted.append(data)
        return {"ok": True, "numbers": [data["number"]]}

    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        radio_only_commands=True,
        wingman_command=submit,
    )
    sandbox = RuleSandbox()
    rules = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    ctx.wingman_scope.begin(recipients=frozenset({2}))
    thread = Thread(
        target=lambda: run_rule(rules, "test_local", {"number": 2}, sandbox)
    )
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert accepted == []
    ctx.wingman_scope.begin(2)
    run_rule(rules, "test_local", {"number": 3}, sandbox)
    assert accepted == []
    run_rule(rules, "test_local", {"number": 2}, sandbox)
    assert accepted == [{"kind": "fly", "heading_deg": 120, "number": 2}]
    ctx.wingman_scope.end()


def test_radio_only_formation_authority_preserves_queries_and_self_assignment(
    tmp_path: Path,
) -> None:
    (tmp_path / "test.lua").write_text(
        """
when.speech("queries", "query formation", "always", function()
  if wingman.get_formation().ok and wingman.get_position(2).ok
    and wingman.get_lead(2).ok and wingman.formation_layout("wedge").ok then
    say("Read")
  end
end)
when.speech("position", "change position", "always", function(s)
  wingman.set_position(s.number, -10, 20)
end)
when.speech("lead", "change lead", "always", function(s)
  wingman.set_lead(s.number, "flight_number", 1)
end)
when.speech("formation", "change formation", "always", function()
  wingman.set_formation("wedge")
end)
""",
        encoding="utf-8",
    )
    mutations: list[tuple[str, object]] = []

    def formation(
        name: str, args: dict[str, object], audience: frozenset[int] | None
    ) -> dict[str, object]:
        if name.startswith("set_"):
            assert audience is None
            mutations.append((name, args.get("wingman")))
        return {"ok": True}

    ctx = ActionContext(
        console=CrewConsole(store=ContactStore()),
        radio_only_commands=True,
        wingman_formation=formation,
    )
    sandbox = RuleSandbox()
    rules = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    assert run_rule(rules, "queries", None, sandbox).lines == ["Read"]

    for actor, lost in [(None, False), (2, True), (3, False), (2, False)]:
        ctx.wingman_scope.begin(actor, lost=lost)
        assert run_rule(rules, "queries", None, sandbox).lines == ["Read"]
        run_rule(rules, "position", {"number": 2}, sandbox)
        run_rule(rules, "lead", {"number": 2}, sandbox)
        run_rule(rules, "formation", None, sandbox)
        ctx.wingman_scope.end()
    assert mutations == [("set_position", 2), ("set_lead", 2)]
