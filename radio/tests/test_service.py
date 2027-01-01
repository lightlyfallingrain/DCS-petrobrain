import io
import json
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen

from pytest import CaptureFixture, MonkeyPatch

from flight_radio.__main__ import _cockpit_radio, make_handler
from flight_radio.service import PlayerRadio, Radio


def test_routes_same_frequency_and_tags_member_speech() -> None:
    spoken = []
    audit = io.StringIO()

    def speak(text: str, hz: int, correlation_id: str | None) -> bool:
        spoken.append((text, hz, correlation_id))
        return correlation_id is not None

    radio = Radio(lambda: PlayerRadio(125_000_000, 125_000_000), speak, audit)
    radio.register("a", {"wingman-2": 125_001_000, "wingman-3": 125_001_001})
    radio.register("b", {"wingman-2": 125_000_000})
    data = {"command": "wingman_speed", "slots": {"speed_kmh": 200}}
    sent = radio.transmit("player", "Speed 200", data, None)
    batches = radio.receive("a", 0, None)
    assert sent["recipients"] == ["wingman-2", "wingman-2"]
    assert batches["transmissions"] == [
        {
            "seq": 1,
            "from": "player",
            "speech": "Speed 200",
            "data": data,
            "frequency_hz": 125_000_000,
            "recipients": ["wingman-2"],
        }
    ]
    assert radio.receive("other", 0, None)["transmissions"] == []

    result = radio.transmit("wingman-2", "Two.", {"kind": "readback"}, "a", "line-2")
    assert result["recipients"] == ["wingman-3", "wingman-2"]
    assert result["playback_queued"] is True
    assert spoken == [("Two.", 125_001_000, "line-2")]
    assert len(audit.getvalue().splitlines()) == 2


def test_stale_origin_does_not_transmit_on_retuned_frequency() -> None:
    spoken = []

    def speak(text: str, frequency_hz: int, correlation_id: str | None) -> bool:
        spoken.append(frequency_hz)
        return True

    radio = Radio(lambda: PlayerRadio(126_000_000, 126_000_000), speak)
    radio.register("a", {"wingman-2": 126_000_000})
    stale = radio.transmit(
        "wingman-2", "Two.", {}, "a", "old", expected_frequency_hz=125_000_000
    )
    assert stale["frequency_hz"] is None
    assert stale["playback_queued"] is False
    assert not spoken
    current = radio.transmit(
        "wingman-2", "Two.", {}, "a", "new", expected_frequency_hz=126_001_000
    )
    assert current["frequency_hz"] == 126_000_000
    assert spoken == [126_000_000]


def test_unknown_player_radio_is_logged_without_routing(
    capsys: CaptureFixture[str],
) -> None:
    audit = io.StringIO()
    radio = Radio(PlayerRadio, lambda _text, _hz, _correlation: False, audit)
    radio.register("a", {"wingman-2": 125_000_000})
    assert radio.transmit("player", "Speed 200", {}, None)["recipients"] == []
    assert radio.receive("a", 0, None)["transmissions"] == []
    assert json.loads(audit.getvalue())["frequency_hz"] is None
    assert capsys.readouterr().out == "Radio #1 'player': 'Speed 200'\n"


def test_membership_replaced_and_new_epoch_resets_cursor() -> None:
    radio = Radio(
        lambda: PlayerRadio(125_000_000, 125_000_000),
        lambda _text, _hz, _correlation: False,
    )
    radio.register("a", {"wingman-2": 125_000_000, "wingman-3": 125_000_000})
    radio.register("a", {"wingman-3": 125_000_000})
    radio.transmit("player", "Speed 200", {}, None)
    result = radio.receive("a", 50, "previous-service")
    assert result["transmissions"][0]["recipients"] == ["wingman-3"]
    assert not radio.receive("a", 50, result["epoch"])["transmissions"]


def test_http_member_transmit_and_receive(capsys: CaptureFixture[str]) -> None:
    radio = Radio(
        lambda: PlayerRadio(125_000_000, 125_000_000),
        lambda _text, _hz, correlation: correlation == "line-2",
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def request(path, method="GET", body=None):
            data = None if body is None else json.dumps(body).encode()
            with urlopen(
                Request(base + path, data=data, method=method), timeout=1
            ) as response:
                return json.load(response)

        try:
            assert request(
                "/members",
                "PUT",
                {
                    "host": "body",
                    "members": [
                        {
                            "id": "wingman-2",
                            "frequencies_hz": [125_000_000, 126_000_000],
                        },
                        {"id": "wingman-3", "frequency_hz": 127_000_000},
                    ],
                },
            ) == {"ok": True}
            assert request("/state")["members"]["body"] == {
                "wingman-2": [125_000_000, 126_000_000],
                "wingman-3": 127_000_000,
            }
            assert request(
                "/transmit",
                "POST",
                {"from": "player", "speech": "Speed 200", "data": {"command": "speed"}},
            )["recipients"] == ["wingman-2"]
            assert request("/receive?host=body&after=0")["transmissions"][0][
                "data"
            ] == {"command": "speed"}
            assert (
                request(
                    "/transmit",
                    "POST",
                    {
                        "host": "body",
                        "from": "wingman-2",
                        "speech": "Two",
                        "data": {"kind": "readback"},
                        "correlation_id": "line-2",
                    },
                )["playback_queued"]
                is True
            )
        finally:
            server.shutdown()
            thread.join()

    assert capsys.readouterr().out.splitlines() == [
        "Radio #1 'player': 'Speed 200'",
        "Radio #2 'wingman-2': 'Two'",
    ]


def test_petrovich_speaks_on_the_cockpit_frequency() -> None:
    crew: list[tuple[str, int, str | None]] = []

    def speak_petrovich(text: str, frequency: int, correlation: str | None) -> bool:
        crew.append((text, frequency, correlation))
        return True

    radio = Radio(
        lambda: PlayerRadio(126_000_000, 126_000_000),
        lambda *_: False,
        speak_petrovich=speak_petrovich,
    )
    radio.register("body", {"wingman-2": 125_000_000, "wingman-3": 126_000_000})
    data = {"kind": "target_report", "x": 4000, "z": 2000}
    assert radio.transmit("petrovich", "Target data.", data, "body", "report-a") == {
        "epoch": radio.state()["epoch"],
        "seq": 1,
        "frequency_hz": 126_000_000,
        "recipients": ["wingman-3"],
        "playback_queued": True,
    }
    assert crew == [("Target data.", 126_000_000, "report-a")]
    assert radio.receive("body", 0, None)["transmissions"] == [
        {
            "seq": 1,
            "from": "petrovich",
            "sender_host": "body",
            "speech": "Target data.",
            "data": data,
            "frequency_hz": 126_000_000,
            "recipients": ["wingman-3"],
            "correlation_id": "report-a",
        }
    ]


def test_say_again_replays_radio_words_without_the_original_payload() -> None:
    base_hz, other_hz = 125_000_000, 126_000_000
    player_hz = base_hz
    wingman = []
    crew = []

    def speak(text: str, hz: int, correlation: str | None) -> bool:
        wingman.append((text, hz, correlation))
        return True

    def speak_petrovich(text: str, hz: int, correlation: str | None) -> bool:
        crew.append((text, hz, correlation))
        return True

    radio = Radio(
        lambda: PlayerRadio(player_hz, player_hz),
        speak,
        speak_petrovich=speak_petrovich,
    )
    radio.register("a", {"wingman-2": base_hz + 1_000, "wingman-3": base_hz})
    radio.register("b", {"wingman-2": base_hz + 1_000, "wingman-4": other_hz})
    epoch = radio.state()["epoch"]

    def recall(after=0, service_epoch=epoch):
        return radio.transmit(
            "player",
            "Say again.",
            {"command": "radio_say_again", "epoch": service_epoch, "after": after},
            "a",
        )

    assert recall()["frequency_hz"] is None
    original = radio.transmit(
        "wingman-2", "Two, speed one hundred.", {"kind": "readback"}, "a", "initial"
    )
    radio.transmit("wingman-3", "Three.", {"callsign_only": True}, "a")
    radio.transmit("wingman-4", "Four, ready.", {}, "b")
    assert recall(service_epoch="old")["frequency_hz"] is None
    assert recall(after=original["seq"])["frequency_hz"] is None
    assert recall()["frequency_hz"] == base_hz + 1_000
    assert wingman[-1] == ("Two, speed one hundred.", base_hz + 1_000, None)
    assert recall()["frequency_hz"] == base_hz + 1_000
    assert wingman[-2:] == [("Two, speed one hundred.", base_hz + 1_000, None)] * 2

    # An identically named member on another host cannot speak for the owner.
    radio.register("a", {"wingman-2": other_hz, "wingman-3": base_hz})
    assert recall()["frequency_hz"] is None
    player_hz = other_hz
    assert recall()["frequency_hz"] == other_hz
    assert wingman[-1] == ("Four, ready.", other_hz, None)
    radio.transmit("petrovich", "Target data.", {"kind": "target_report"}, "a", "key")
    repeat = recall()
    assert crew == [("Target data.", other_hz, "key"), ("Target data.", other_hz, None)]
    assert radio.receive("b", repeat["seq"] - 1, None)["transmissions"] == [
        {
            "seq": repeat["seq"],
            "from": "petrovich",
            "sender_host": "a",
            "speech": "Target data.",
            "data": {"kind": "repeat"},
            "frequency_hz": other_hz,
            "recipients": ["wingman-4"],
        }
    ]


def test_directed_recall_uses_only_the_named_member_of_the_requesting_host():
    hz = 125_000_000
    spoken = []

    def speak(text, *_):
        spoken.append(text)
        return True

    radio = Radio(lambda: PlayerRadio(hz, hz), speak)
    radio.register("a", {"wingman-3": hz, "wingman-4": hz, "wingman-5": hz})
    radio.register("b", {"wingman-3": hz})
    radio.transmit("wingman-3", "Three, ready.", {}, "a")
    radio.transmit("wingman-3", "Other flight Three, ready.", {}, "b")
    radio.transmit("wingman-3", "Three.", {"callsign_only": True}, "a")
    radio.transmit("wingman-4", "Four, ready.", {}, "a")

    command = {
        "command": "radio_say_again",
        "epoch": radio.state()["epoch"],
        "after": 0,
    }
    assert (
        radio.transmit("player", "Three, say again", {**command, "addressee": 3}, "a")[
            "frequency_hz"
        ]
        == hz
    )
    assert spoken[-1] == "Three, ready."
    for address in (None, "flight", "3", True, 17, 2, 5):
        assert (
            radio.transmit(
                "player", "say again", {**command, "addressee": address}, "a"
            )["frequency_hz"]
            is None
        )
    assert (
        radio.transmit("player", "Three, say again", {**command, "addressee": 3}, None)[
            "frequency_hz"
        ]
        is None
    )
    radio.transmit("player", "say again", command, "a")
    assert spoken[-1] == "Four, ready."


def test_player_bootstrap_and_cockpit_routing_are_separate_from_volume(
    monkeypatch: MonkeyPatch,
) -> None:
    now = 0.0
    monkeypatch.setattr("flight_radio.service.monotonic", lambda: now)
    old_hz, new_hz = 125_000_000, 126_000_000
    cockpit = PlayerRadio(awaiting_mission=(1, 1.0))
    spoken = []

    def speak(text: str, hz: int, correlation_id: str | None) -> bool:
        spoken.append((text, hz, correlation_id))
        return True

    radio = Radio(lambda: cockpit, speak, speak_petrovich=speak)
    radio.register("body", {}, startup=((1, 1.0), old_hz))
    assert radio.state()["player"] == {"frequencies_hz": [old_hz], "receive_hz": None}
    radio.register("other", {"wingman-2": old_hz, "wingman-3": (old_hz, new_hz)})
    assert radio.transmit("player", "Flight", {}, None)["recipients"] == [
        "wingman-2",
        "wingman-3",
    ]

    cockpit = _cockpit_radio(
        {
            "transmit": {"frequency_hz": new_hz},
            "receive": {"frequency_hz": new_hz, "gain": 0.5},
        }
    )
    assert radio.state()["player"] == {"frequencies_hz": [new_hz], "receive_hz": new_hz}
    assert radio.transmit("player", "Flight", {}, None)["recipients"] == ["wingman-3"]
    assert not radio.transmit("wingman-2", "Two.", {}, "other")["playback_queued"]
    assert radio.transmit(
        "wingman-3", "Three.", {}, "other", expected_frequency_hz=new_hz
    )["playback_queued"]
    assert spoken == [("Three.", new_hz, None)]

    cockpit = _cockpit_radio(
        {
            "transmit": {"frequency_hz": new_hz},
            "receive": {"frequency_hz": new_hz, "gain": 0},
        }
    )
    sent = radio.transmit("petrovich", "Mark.", {}, None)
    assert sent["recipients"] == ["wingman-3"]
    assert not sent["playback_queued"]
    assert spoken == [("Three.", new_hz, None)]

    cockpit = PlayerRadio()
    assert radio.transmit("player", "Flight", {}, None)["recipients"] == []
    cockpit = PlayerRadio(awaiting_mission=(1, 2.0))
    assert radio.state()["player"] == {"frequencies_hz": [], "receive_hz": None}
    radio.register("body", {}, startup=((1, 2.0), new_hz))
    assert radio.state()["player"] == {"frequencies_hz": [new_hz], "receive_hz": None}
    radio.register("body", {})
    assert radio.state()["player"] == {"frequencies_hz": [], "receive_hz": None}

    radio.register("other", {"wingman-3": new_hz})
    cockpit = PlayerRadio(old_hz, old_hz)
    assert radio.transmit("player", "Flight", {}, None)["recipients"] == []
    cockpit = PlayerRadio(awaiting_mission=(1, 2.0))
    radio.register("body", {}, startup=((1, 2.0), new_hz))
    now = 16.0
    assert radio.state()["player"] == {"frequencies_hz": [], "receive_hz": None}


def test_recovery_request_cockpit_receipt_is_private_and_independent_of_audio() -> None:
    tuning_hz = 125_000_000
    cockpit = PlayerRadio(tuning_hz, tuning_hz)
    radio = Radio(lambda: cockpit, lambda *_: False)
    radio.register("flight", {"wingman-4": tuning_hz})
    radio.register("other", {"wingman-2": tuning_hz})
    data = {"kind": "wingman_recovery", "cockpit": True}
    first = radio.transmit("wingman-4", "One, say position.", data, "flight")
    own_rows = radio.receive("flight", 0, None)["transmissions"]
    assert isinstance(own_rows, list) and len(own_rows) == 1
    assert own_rows[0]["wingman_recovery_cockpit_heard"] is True
    assert own_rows[0]["recipients"] == []
    assert first["playback_queued"] is False
    other_rows = radio.receive("other", 0, None)["transmissions"]
    assert isinstance(other_rows, list)
    assert "wingman_recovery_cockpit_heard" not in other_rows[0]

    cockpit = PlayerRadio(tuning_hz, 130_000_000)
    radio.transmit("wingman-4", "One, say position.", data, "flight")
    cockpit = PlayerRadio(tuning_hz, tuning_hz)
    assert radio.receive("flight", 1, None)["transmissions"] == []

    reply = radio.transmit(
        "petrovich",
        "Four, my position.",
        {"kind": "wingman_recovery"},
        "flight",
        expected_frequency_hz=130_000_000,
    )
    assert reply["frequency_hz"] is None
