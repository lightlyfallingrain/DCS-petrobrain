"""Tests for `server.TTSAdapterServer`'s `PUT /rules` and the
`X-Rules-Version` header on `GET /transcripts/poll` (`plans/
speech-rules/plan.md` D1/D2, Stage 1b; `category` added D16/Stage 3b;
`pattern` -> `patterns` D21/D25, `[[BL-17]]` multi-pattern stage).
Structural copy of `test_transcribe_api.py`'s pattern (real loopback
server, recording/fake collaborator doubles)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from server import TTSAdapterServer


class _FakeTTSEngine:
    def synthesize(self, text: str) -> bytes:
        return b"FAKE-WAV-BYTES"


class _NullSink:
    def deliver(
        self, audio: bytes, urgent: bool, correlation_id: str | None = None
    ) -> None:
        pass

    def interrupt(self) -> None:
        pass


@pytest.fixture
def running_server() -> Iterator[TTSAdapterServer]:
    server = TTSAdapterServer(
        _FakeTTSEngine(), _NullSink(), host="127.0.0.1", port=0, debug_api=True
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.close()
        thread.join(timeout=5)


def _put_rules(server: TTSAdapterServer, body: object) -> tuple[int, dict[str, object]]:
    url = f"http://127.0.0.1:{server.port}/rules"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="PUT"
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _poll_headers(server: TTSAdapterServer) -> dict[str, str]:
    url = f"http://127.0.0.1:{server.port}/transcripts/poll"
    with urllib.request.urlopen(url) as response:
        return dict(response.headers)


def test_a_valid_rule_is_accepted(running_server: TTSAdapterServer) -> None:
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "example_rule",
                    "patterns": ["xyzzy <direction:left|right> <degrees:angle>"],
                    "category": "flight_control",
                }
            ],
        },
    )
    assert status == 200
    assert body["version"] == "v1"
    assert body["accepted"] == ["example_rule"]
    assert body["rejected"] == []


def test_a_rule_with_several_patterns_is_accepted(
    running_server: TTSAdapterServer,
) -> None:
    """D21/D25 -- a rule may push more than one spoken pattern."""
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "mark_here",
                    "patterns": ["mark here", "mark this position"],
                    "category": "always",
                }
            ],
        },
    )
    assert status == 200
    assert body["accepted"] == ["mark_here"]
    assert body["rejected"] == []


def test_bad_grammar_is_rejected_with_a_reason(
    running_server: TTSAdapterServer,
) -> None:
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "bad",
                    "patterns": ["scan <deg:unknown_deg>"],
                    "category": "always",
                }
            ],
        },
    )
    assert status == 200
    assert body["accepted"] == []
    assert body["rejected"][0]["id"] == "bad"
    assert "bad grammar" in body["rejected"][0]["reason"]


def test_a_rule_colliding_with_an_existing_command_is_rejected(
    running_server: TTSAdapterServer,
) -> None:
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {"id": "new_rule", "patterns": ["say again"], "category": "always"}
            ],
        },
    )
    assert status == 200
    assert body["accepted"] == []
    assert body["rejected"][0]["id"] == "new_rule"


def test_a_mis_hearing_that_only_reaches_a_legacy_command_keeps_the_rule(
    running_server: TTSAdapterServer,
) -> None:
    """Both CBTM rules were rejected until 2026-11-19: their perturbed
    probes ("light", "repeat turn left") resolve to legacy `point`/`report`,
    which win those mis-hearings with or without the rule. The real legacy
    matcher and the real `flight.lua` patterns."""
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "cbtm_align",
                    "patterns": ["align"],
                    "category": "flight_control",
                },
                {
                    "id": "cbtm_break",
                    "patterns": ["break turn <direction:left|right>"],
                    "category": "flight_control",
                },
            ],
        },
    )
    assert status == 200
    assert sorted(body["accepted"]) == ["cbtm_align", "cbtm_break"]
    assert body["rejected"] == []


def test_missing_version_is_a_400(running_server: TTSAdapterServer) -> None:
    status, _body = _put_rules(running_server, {"rules": []})
    assert status == 400


def test_missing_rules_is_a_400(running_server: TTSAdapterServer) -> None:
    status, _body = _put_rules(running_server, {"version": "v1"})
    assert status == 400


def test_a_rule_missing_an_id_is_a_400(running_server: TTSAdapterServer) -> None:
    status, _body = _put_rules(
        running_server,
        {"version": "v1", "rules": [{"patterns": ["x"], "category": "always"}]},
    )
    assert status == 400


def test_a_rule_missing_a_category_is_a_400(running_server: TTSAdapterServer) -> None:
    """D16/Stage 3b -- `category` is required, same 400 shape as a
    missing `id`/`patterns`."""
    status, _body = _put_rules(
        running_server,
        {"version": "v1", "rules": [{"id": "x", "patterns": ["x"]}]},
    )
    assert status == 400


def test_a_rule_with_a_non_string_category_is_a_400(
    running_server: TTSAdapterServer,
) -> None:
    status, _body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [{"id": "x", "patterns": ["x"], "category": 1}],
        },
    )
    assert status == 400


def test_a_rule_missing_patterns_is_a_400(running_server: TTSAdapterServer) -> None:
    """D21/D25 -- `patterns` replaces `pattern` on the wire, not
    backward-compatible: the old field name alone is a 400."""
    status, _body = _put_rules(
        running_server,
        {"version": "v1", "rules": [{"id": "x", "pattern": "x", "category": "always"}]},
    )
    assert status == 400


def test_a_rule_with_an_empty_patterns_list_is_a_400(
    running_server: TTSAdapterServer,
) -> None:
    status, _body = _put_rules(
        running_server,
        {"version": "v1", "rules": [{"id": "x", "patterns": [], "category": "always"}]},
    )
    assert status == 400


def test_a_rule_with_a_non_string_pattern_element_is_a_400(
    running_server: TTSAdapterServer,
) -> None:
    status, _body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [{"id": "x", "patterns": ["x", 5], "category": "always"}],
        },
    )
    assert status == 400


def test_poll_has_no_version_header_before_any_push(
    running_server: TTSAdapterServer,
) -> None:
    headers = _poll_headers(running_server)
    assert "X-Rules-Version" not in headers


def test_poll_carries_the_version_header_after_a_push(
    running_server: TTSAdapterServer,
) -> None:
    _put_rules(running_server, {"version": "v7", "rules": []})
    headers = _poll_headers(running_server)
    assert headers["X-Rules-Version"] == "v7"


def test_pushing_the_same_set_twice_is_harmless(
    running_server: TTSAdapterServer,
) -> None:
    body = {
        "version": "v1",
        "rules": [
            {
                "id": "example_rule",
                "patterns": ["xyzzy <direction:left|right> <degrees:angle>"],
                "category": "flight_control",
            }
        ],
    }
    status1, response1 = _put_rules(running_server, body)
    status2, response2 = _put_rules(running_server, body)
    assert status1 == status2 == 200
    assert response1 == response2


def test_no_prompt_check_answers_an_empty_truncation(
    running_server: TTSAdapterServer,
) -> None:
    """`[[BL-B130]]` -- without a whisper model there is no prompt to fit."""
    status, body = _put_rules(running_server, {"version": "v1", "rules": []})
    assert status == 200
    assert body["prompt_truncated"] == []


def test_put_rules_reports_what_whisper_will_drop() -> None:
    """`[[BL-B130]]` -- the check runs after the swap, so it sees the new
    version, and its answer rides back to body-layer to be reported loudly."""
    seen_versions: list[str | None] = []
    server = TTSAdapterServer(
        _FakeTTSEngine(),
        _NullSink(),
        host="127.0.0.1",
        port=0,
        prompt_truncation=lambda: (
            seen_versions.append(server._rule_registry.version)
            or ("Helicopter", "crew")
        ),
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _put_rules(server, {"version": "v9", "rules": []})
    finally:
        server.close()
        thread.join(timeout=5)
    assert status == 200
    assert body["prompt_truncated"] == ["Helicopter", "crew"]
    assert seen_versions == ["v9"]


# `[[BL-B175]]` B -- a rule's mode on the push, Petrovich's modes on the poll.


def test_a_rule_mode_rides_onto_the_compiled_rule(
    running_server: TTSAdapterServer,
) -> None:
    status, _ = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "climb_rule",
                    "patterns": ["xyzzy climb"],
                    "category": "flight_control",
                    "mode": "flying",
                },
                {"id": "ask_rule", "patterns": ["xyzzy ask"], "category": "always"},
            ],
        },
    )
    assert status == 200
    modes = {r.id: r.mode for r in running_server._rule_registry.rules}
    assert modes == {"climb_rule": "flying", "ask_rule": None}


def test_an_unknown_rule_mode_is_a_400(running_server: TTSAdapterServer) -> None:
    status, body = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": [
                {
                    "id": "x",
                    "patterns": ["xyzzy"],
                    "category": "always",
                    "mode": "dancing",
                }
            ],
        },
    )
    assert status == 400
    assert "mode" in str(body["error"])


def _poll(server: TTSAdapterServer, query: str) -> None:
    url = f"http://127.0.0.1:{server.port}/transcripts/poll{query}"
    with urllib.request.urlopen(url) as response:
        response.read()


def test_the_poll_sets_petrovichs_modes(running_server: TTSAdapterServer) -> None:
    registry = running_server._rule_registry
    _poll(running_server, "?modes=flying,operator")
    assert registry.modes == frozenset({"flying", "operator"})
    _poll(running_server, "?modes=")
    assert registry.modes == frozenset()


def test_a_poll_without_modes_leaves_them_alone(
    running_server: TTSAdapterServer,
) -> None:
    """An older body-layer sends no `modes`."""
    _poll(running_server, "?modes=flying")
    _poll(running_server, "")
    assert running_server._rule_registry.modes == frozenset({"flying"})


def test_unknown_modes_on_the_poll_are_dropped(
    running_server: TTSAdapterServer,
) -> None:
    _poll(running_server, "?modes=flying,dancing")
    assert running_server._rule_registry.modes == frozenset({"flying"})


def test_briefing_callsign_template_tracks_rule_snapshot(
    running_server: TTSAdapterServer,
) -> None:
    rules = [
        {
            "id": "callsign_echo",
            "patterns": ["<address:callsign> echo <count:quantity>"],
            "category": "always",
        }
    ]

    def say(text: str) -> dict[str, object]:
        request = urllib.request.Request(
            f"http://127.0.0.1:{running_server.port}/debug/say",
            data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            result: dict[str, object] = json.loads(response.read())
        return result

    status, result = _put_rules(
        running_server,
        {
            "version": "v1",
            "rules": rules,
            "callsign_flights": ["Springfield1", "Colt4"],
        },
    )
    assert status == 200
    assert result["accepted"] == ["callsign_echo"]
    for callsign, expected in (
        ("six two", "62"),
        ("062", "062"),
        ("two", "2"),
        ("Springfield 1 2", "springfield12"),
        ("Springfield12", "springfield12"),
        ("Springfield 11", "springfield11"),
        ("Springfield 12", "springfield12"),
        ("Colt four one", "colt41"),
        ("Colt four two", "colt42"),
        ("Colt 42", "colt42"),
        ("Dragonfly one", "dragonfly1"),
        ("Dragonfly one two", "dragonfly12"),
        ("Dragonfly 12", "dragonfly12"),
    ):
        result = say(f"{callsign}, echo three")
        assert result["token"] == "callsign_echo", callsign
        assert result["slots"] == {"address": expected, "count": 3}

    for callsign in (
        "Springfield one",
        "Colt three two",
        "Uzi four two",
        "Colt4two",
        "Springfieldtwelve",
        "Springfield1 12",
        "Springfield 12 one",
        "Springfield thirteen",
        "Colt 12",
        "Colt four two one",
        "six two one four",
        "Dragonfly two one",
        "Dragonfly123",
    ):
        assert say(f"{callsign} echo three")["token"] is None, callsign

    status, result = _put_rules(running_server, {"version": "v2", "rules": rules})
    assert status == 200
    assert result["accepted"] == ["callsign_echo"]
    assert say("Colt four one echo three")["token"] is None
    assert say("Dragonfly one echo three")["slots"] == {
        "address": "dragonfly1",
        "count": 3,
    }
