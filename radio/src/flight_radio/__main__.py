"""HTTP entry point for the simulated radio."""

from __future__ import annotations

import argparse
import json
import logging
import math
from contextlib import ExitStack
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from flight_radio.service import PlayerRadio, Radio

logger = logging.getLogger(__name__)
_MAX_BODY = 32_768


def _request(url: str, payload: dict[str, object] | None = None) -> object:
    request = Request(url)
    if payload is not None:
        request = Request(
            url,
            json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
            method="POST",
        )
    with urlopen(request, timeout=1 if payload is None else 10) as response:
        return json.loads(response.read(_MAX_BODY))


def _frequency(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("frequency_hz must be a positive integer")
    return value


def _name(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ValueError(
            "host and member names must be nonempty and at most 128 characters"
        )
    return value


def _member_frequencies(row: dict[str, object]) -> int | tuple[int, ...]:
    if "frequencies_hz" not in row:
        return _frequency(row.get("frequency_hz"))
    values = row["frequencies_hz"]
    if (
        "frequency_hz" in row
        or not isinstance(values, list)
        or not 1 <= len(values) <= 16
    ):
        raise ValueError("expected one frequency or a list of 1–16 frequencies")
    frequencies = tuple(_frequency(value) for value in values)
    if len(set(frequencies)) != len(frequencies):
        raise ValueError("duplicate member frequency")
    return frequencies


def _mission_identity(value: object) -> tuple[int, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("expected mission sequence and receipt time")
    sequence, receipt = value
    if type(sequence) is not int or sequence < 0:
        raise ValueError("invalid mission sequence")
    if type(receipt) not in (int, float) or not 0 < receipt < math.inf:
        raise ValueError("invalid mission receipt time")
    return sequence, float(receipt)


def _startup_offer(value: object) -> tuple[tuple[int, float], int]:
    if not isinstance(value, dict):
        raise TypeError("startup must be an object")
    return _mission_identity(value.get("mission")), _frequency(
        value.get("frequency_hz")
    )


def _cockpit_radio(state: object) -> PlayerRadio:
    if not isinstance(state, dict):
        return PlayerRadio()
    tx, rx = state.get("transmit"), state.get("receive")
    if not isinstance(tx, dict):
        mission = state.get("awaiting_mission")
        return PlayerRadio(
            awaiting_mission=_mission_identity(mission) if mission is not None else None
        )
    transmit_hz = _frequency(tx.get("frequency_hz"))
    gain = rx.get("gain") if isinstance(rx, dict) else None
    audible = (
        isinstance(gain, (int, float)) and not isinstance(gain, bool) and 0 < gain <= 1
    )
    receive_hz = (
        transmit_hz
        if audible and isinstance(rx, dict) and rx.get("frequency_hz") == transmit_hz
        else None
    )
    return PlayerRadio(transmit_hz, receive_hz)


def make_handler(radio: Radio) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def setup(self) -> None:
            self.request.settimeout(3)
            super().setup()

        def log_message(self, format: str, *args: object) -> None:
            logger.debug(format, *args)

        def _respond(self, status: int, result: dict[str, object]) -> None:
            body = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, object]:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= _MAX_BODY:
                raise ValueError("invalid body length")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise TypeError("expected a JSON object")
            return body

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            if parsed.path == "/state":
                self._respond(200, radio.state())
            elif parsed.path == "/receive":
                try:
                    args = parse_qs(parsed.query, max_num_fields=8)
                    host = _name(args.get("host", [""])[0])
                    after = int(args.get("after", ["0"])[0])
                    if after < 0:
                        raise ValueError("after must be nonnegative")
                except (ValueError, TypeError, RecursionError) as exc:
                    self._respond(400, {"error": str(exc)})
                    return
                self._respond(
                    200, radio.receive(host, after, args.get("epoch", [None])[0])
                )
            else:
                self._respond(404, {"error": "unknown endpoint"})

        def do_PUT(self) -> None:
            if self.path != "/members":
                self._respond(404, {"error": "unknown endpoint"})
                return
            try:
                payload = self._read_json()
                host = _name(payload.get("host"))
                rows = payload.get("members")
                if not isinstance(rows, list) or len(rows) > 16:
                    raise ValueError("members must be a list of at most 16 radios")
                members = {}
                for row in rows:
                    if not isinstance(row, dict):
                        raise TypeError("member must be an object")
                    member = _name(row.get("id"))
                    if member in {"player", "petrovich"} or member in members:
                        raise ValueError("invalid or duplicate member ID")
                    members[member] = _member_frequencies(row)
                if "startup" in payload:
                    radio.register(
                        host, members, startup=_startup_offer(payload["startup"])
                    )
                else:
                    radio.register(host, members)
            except (ValueError, TypeError, RecursionError) as exc:
                self._respond(400, {"error": str(exc)})
                return
            self._respond(200, {"ok": True})

        def do_POST(self) -> None:
            if self.path != "/transmit":
                self._respond(404, {"error": "unknown endpoint"})
                return
            try:
                payload = self._read_json()
                sender = _name(payload.get("from"))
                host = _name(payload["host"]) if "host" in payload else None
                speech, data = payload.get("speech"), payload.get("data")
                correlation_id = (
                    _name(payload["correlation_id"])
                    if "correlation_id" in payload
                    else None
                )
                expected_frequency_hz = (
                    _frequency(payload["expected_frequency_hz"])
                    if "expected_frequency_hz" in payload
                    else None
                )
                if (
                    not isinstance(speech, str)
                    or not speech.strip()
                    or not isinstance(data, dict)
                ):
                    raise ValueError("expected nonempty speech and a data object")
            except (ValueError, TypeError, RecursionError) as exc:
                self._respond(400, {"error": str(exc)})
                return
            self._respond(
                200,
                radio.transmit(
                    sender, speech, data, host, correlation_id, expected_frequency_hz
                ),
            )

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="listener address")
    parser.add_argument("--port", type=int, default=7808, help="listener port")
    parser.add_argument(
        "--aircraft-layer-url", required=True, help="aircraft-layer API"
    )
    parser.add_argument("--audio-adapter-url", required=True, help="audio-adapter API")
    parser.add_argument(
        "--transmission-log", help="append transmissions to this JSONL file"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    def read_cockpit() -> PlayerRadio:
        try:
            state = _request(args.aircraft_layer_url.rstrip("/") + "/radio/state")
            return _cockpit_radio(state)
        except (OSError, HTTPException, ValueError):
            logger.warning("could not read player radio state", exc_info=True)
            return PlayerRadio()

    def speak(
        text: str,
        frequency_hz: int,
        correlation_id: str | None,
        *,
        wingman: bool = True,
    ) -> bool:
        try:
            payload: dict[str, object] = {
                "text": text,
                "frequency_hz": frequency_hz,
            }
            if wingman:
                payload["voice"] = "wingman"
            if correlation_id is not None:
                payload["correlation_id"] = correlation_id
            _request(
                args.audio_adapter_url.rstrip("/") + "/speak",
                payload,
            )
            return correlation_id is not None
        except (OSError, HTTPException, ValueError):
            logger.warning("could not deliver radio speech", exc_info=True)
            return False

    with ExitStack() as stack:
        log = (
            stack.enter_context(open(args.transmission_log, "a", encoding="utf-8"))
            if args.transmission_log
            else None
        )
        radio = Radio(
            read_cockpit,
            speak,
            log,
            speak_petrovich=lambda text, hz, key: speak(text, hz, key, wingman=False),
        )
        server = stack.enter_context(
            ThreadingHTTPServer((args.host, args.port), make_handler(radio))
        )
        logger.info("radio listening on %s:%d", args.host, args.port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
