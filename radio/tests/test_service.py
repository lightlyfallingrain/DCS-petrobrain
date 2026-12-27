import io
import json
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen

from flight_radio.__main__ import make_handler
from flight_radio.service import Radio


def test_routes_same_frequency_and_tags_member_speech() -> None:
    spoken = []
    audit = io.StringIO()
    radio = Radio(
        lambda: 125_000_000, lambda text, hz: spoken.append((text, hz)), audit
    )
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

    result = radio.transmit("wingman-2", "Two.", {"kind": "readback"}, "a")
    assert result["recipients"] == ["wingman-3", "wingman-2"]
    assert spoken == [("Two.", 125_001_000)]
    assert len(audit.getvalue().splitlines()) == 2


def test_unknown_player_radio_is_logged_without_routing() -> None:
    audit = io.StringIO()
    radio = Radio(lambda: None, lambda _text, _hz: None, audit)
    radio.register("a", {"wingman-2": 125_000_000})
    assert radio.transmit("player", "Speed 200", {}, None)["recipients"] == []
    assert radio.receive("a", 0, None)["transmissions"] == []
    assert json.loads(audit.getvalue())["frequency_hz"] is None


def test_membership_replaced_and_new_epoch_resets_cursor() -> None:
    radio = Radio(lambda: 125_000_000, lambda _text, _hz: None)
    radio.register("a", {"wingman-2": 125_000_000, "wingman-3": 125_000_000})
    radio.register("a", {"wingman-3": 125_000_000})
    radio.transmit("player", "Speed 200", {}, None)
    result = radio.receive("a", 50, "previous-service")
    assert result["transmissions"][0]["recipients"] == ["wingman-3"]
    assert not radio.receive("a", 50, result["epoch"])["transmissions"]


def test_http_member_transmit_and_receive() -> None:
    radio = Radio(lambda: 125_000_000, lambda _text, _hz: None)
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
                    "members": [{"id": "wingman-2", "frequency_hz": 125_000_000}],
                },
            ) == {"ok": True}
            assert request(
                "/transmit",
                "POST",
                {"from": "player", "speech": "Speed 200", "data": {"command": "speed"}},
            )["recipients"] == ["wingman-2"]
            assert request("/receive?host=body&after=0")["transmissions"][0][
                "data"
            ] == {"command": "speed"}
        finally:
            server.shutdown()
            thread.join()
