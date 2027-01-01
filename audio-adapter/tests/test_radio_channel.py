"""The radio channel (`[[WB-4]]`): the wingmen's rules matched, prompted
and collision-checked apart from Petrovich's, the wingman voice on
`/speak`, and `/debug/say` on the radio. A real loopback server with
recording doubles, as `test_transcribe_api.py`."""

from __future__ import annotations

import base64
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest
from shipped_rules import RADIO, SHIPPED

from command_matcher import match_radio_transcript, match_transcript
from rule_patterns import RoutingProbeResult, RuleRegistry, compile_rules
from server import TTSAdapterServer
from stt_engine import Transcript
from vocabulary import RADIO_CALLSIGNS
from whisper_prompt import WhisperTokenCounter, radio_prompt, radio_prompt_overflow


class _FakeSTT:
    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str | None] = []

    def transcribe(self, wav: bytes, prompt: str | None = None) -> Transcript:
        self.prompts.append(prompt)
        return Transcript(text=self.text, confidence=0.9, engine="fake")


class _FakeTTS:
    def __init__(self) -> None:
        self.voices: list[str | None] = []

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        self.voices.append(voice)
        return b"WAV"


class _NullSink:
    def deliver(
        self, audio: bytes, urgent: bool, correlation_id: str | None = None
    ) -> None:
        pass

    def interrupt(self) -> None:
        pass


_RULES = {
    "version": "v1",
    "rules": [
        {
            "id": "set_speed",
            "patterns": ["speed <speed_kmh:quantity>"],
            "category": "flight_control",
        },
        {
            "id": "wingman_speed",
            "patterns": ["speed <speed_kmh:quantity>"],
            "category": "wingman",
            "channel": "radio",
        },
        {
            "id": "wingman_heading",
            "patterns": ["[fly] heading <heading_deg:heading>"],
            "category": "wingman",
            "channel": "radio",
        },
    ],
}


@pytest.fixture
def stt() -> _FakeSTT:
    return _FakeSTT("speed 200")


@pytest.fixture
def tts() -> _FakeTTS:
    return _FakeTTS()


@pytest.fixture
def server(stt: _FakeSTT, tts: _FakeTTS) -> Iterator[TTSAdapterServer]:
    srv = TTSAdapterServer(
        tts,
        _NullSink(),
        host="127.0.0.1",
        port=0,
        stt_engine=stt,
        debug_api=True,
        voices={"wingman": "en_US-ryan-medium"},
    )
    srv.open()
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.close()
        thread.join(timeout=5)


def _call(
    srv: TTSAdapterServer, method: str, path: str, body: object
) -> tuple[int, object]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{srv.port}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _poll(srv: TTSAdapterServer) -> list[dict[str, object]]:
    with urllib.request.urlopen(
        f"http://127.0.0.1:{srv.port}/transcripts/poll"
    ) as response:
        rows: list[dict[str, object]] = json.loads(response.read())
        return rows


def _clip(srv: TTSAdapterServer, channel: str) -> dict[str, object]:
    wav = base64.b64encode(b"CLIP").decode("ascii")
    status, _ = _call(srv, "POST", "/transcribe", {"wav_b64": wav, "channel": channel})
    assert status == 200
    (row,) = _poll(srv)
    return row


def test_the_same_wording_on_two_channels_does_not_collide(
    server: TTSAdapterServer,
) -> None:
    status, body = _call(server, "PUT", "/rules", _RULES)
    assert status == 200
    assert isinstance(body, dict)
    assert sorted(body["accepted"]) == ["set_speed", "wingman_heading", "wingman_speed"]
    assert body["rejected"] == []


def test_an_unknown_rule_channel_is_a_400(server: TTSAdapterServer) -> None:
    rules = {
        "version": "v1",
        "rules": [
            {"id": "x", "patterns": ["xyzzy"], "category": "always", "channel": "hf"}
        ],
    }
    status, body = _call(server, "PUT", "/rules", rules)
    assert status == 400
    assert isinstance(body, dict) and "channel" in str(body["error"])


def test_a_radio_clip_matches_the_radio_rule_with_the_radio_prompt(
    server: TTSAdapterServer, stt: _FakeSTT
) -> None:
    _call(server, "PUT", "/rules", _RULES)
    stt.text = "Two, speed 200"
    row = _clip(server, "radio")
    assert row["token"] == "wingman_speed"
    assert row["slots"] == {"speed_kmh": 200}
    assert row["channel"] == "radio"
    assert row["radio_addressee"] == 2
    (prompt,) = stt.prompts
    assert prompt is not None
    assert set(prompt.split()) == {
        "speed",
        "fly",
        "heading",
        "flight",
        "say",
        "again",
        "dragonfly",
        *RADIO_CALLSIGNS,
    }


def test_an_intercom_clip_matches_petrovichs_rule(
    server: TTSAdapterServer, stt: _FakeSTT
) -> None:
    _call(server, "PUT", "/rules", _RULES)
    row = _clip(server, "ics")
    assert row["token"] == "set_speed"
    assert row["channel"] == "ics"
    assert stt.prompts == [None]  # the engine's own intercom prompt


def test_a_petrovich_command_on_the_radio_matches_nothing(
    server: TTSAdapterServer, stt: _FakeSTT
) -> None:
    """Legacy commands, routing words and sound guesses are the intercom's."""
    _call(server, "PUT", "/rules", _RULES)
    stt.text = "scan north"
    row = _clip(server, "radio")
    assert row["token"] is None
    assert row["addressed"] is False


def test_a_radio_clip_before_any_push_matches_nothing(
    server: TTSAdapterServer,
) -> None:
    row = _clip(server, "radio")
    assert row["token"] is None
    assert row["channel"] == "radio"


def test_speak_in_the_wingman_voice(server: TTSAdapterServer, tts: _FakeTTS) -> None:
    status, _ = _call(server, "POST", "/speak", {"text": "Two.", "voice": "wingman"})
    assert status == 200
    status, _ = _call(server, "POST", "/speak", {"text": "Copy."})
    assert status == 200
    assert tts.voices == ["en_US-ryan-medium", None]


@pytest.mark.parametrize("voice", ["en_GB-alan-medium", 3, "x" * 40])
def test_speak_refuses_a_voice_that_is_not_a_configured_role(
    server: TTSAdapterServer, tts: _FakeTTS, voice: object
) -> None:
    """A role, never a model name from the request."""
    status, _ = _call(server, "POST", "/speak", {"text": "Two.", "voice": voice})
    assert status == 400
    assert tts.voices == []


def test_debug_say_on_the_radio(server: TTSAdapterServer) -> None:
    _call(server, "PUT", "/rules", _RULES)
    status, body = _call(
        server, "POST", "/debug/say", {"text": "heading 320", "channel": "radio"}
    )
    assert status == 200
    assert isinstance(body, dict) and body["token"] == "wingman_heading"
    (row,) = _poll(server)
    assert row["channel"] == "radio"
    assert row["slots"] == {"heading_deg": 320}


def test_debug_say_refuses_an_unknown_channel(server: TTSAdapterServer) -> None:
    status, _ = _call(
        server, "POST", "/debug/say", {"text": "heading 320", "channel": "hf"}
    )
    assert status == 400


def _compiled(*pairs: tuple[str, str]) -> RuleRegistry:
    accepted, rejected = compile_rules(
        [(rule_id, (pattern,)) for rule_id, pattern in pairs],
        routing_probe=lambda text: RoutingProbeResult(None, False, 0.0),
        free_speech_guard=(),
    )
    assert rejected == []
    registry = RuleRegistry()
    registry.swap(tuple(accepted), "v")
    return registry


def test_the_radio_prompt_biases_rules_and_addresses() -> None:
    registry = _compiled(
        ("a", "speed <s:quantity>"),
        ("b", "altitude <m:quantity> [<reference:radar|barometric>]"),
    )
    assert radio_prompt(registry.rules, frozenset()).split() == [
        "speed",
        "altitude",
        "radar",
        "barometric",
        "flight",
        "say",
        "again",
        "dragonfly",
        *RADIO_CALLSIGNS,
    ]


@pytest.mark.parametrize(
    ("text", "token", "addressee"),
    [
        ("2, heading 320", "wingman_heading", 2),
        ("2. Heading 320.", "wingman_heading", 2),
        ("uh, 2 heading 320", "wingman_heading", 2),
        ("Two, fly heading 320", "wingman_heading", 2),
        ("Sixteen, heading 320", "wingman_heading", 16),
        ("Flight, speed 100", "wingman_speed", "flight"),
        ("Flight", "radio_check_in", "flight"),
        ("Say again.", "radio_say_again", None),
        ("Flight, say again", None, None),
        ("Three, say again", "radio_say_again", 3),
        ("3 say again", "radio_say_again", 3),
        ("Dragonfly 13, say again", "radio_say_again", 3),
        ("Dragonfly 1, say again", None, None),
        ("-3 say again", None, None),
        ("repeat", None, None),
        ("Dragonfly one, speed 100", "wingman_speed", "flight"),
        ("Dragonfly one two heading 320", "wingman_heading", 2),
        ("Dragonfly won to heading 320", "wingman_heading", 2),
        ("Dragonfly1 to heading 320", "wingman_heading", 2),
        ("Dragonfly 12, heading 320", "wingman_heading", 2),
        ("Dragonfly12, heading 320", "wingman_heading", 2),
        ("Dragonfly12,heading 320", "wingman_heading", 2),
        ("Dragonfly1, heading 320", "wingman_heading", "flight"),
        ("Dragonfly -1 heading 320", None, None),
        ("Dragonfly one -2 heading 320", None, None),
        ("Dragonfly 1.2 heading 320", None, None),
        ("Dragonfly 1/2 heading 320", None, None),
        ("Dragonfly 20 heading 320", None, None),
        ("Dragonfly 10 heading 320", None, None),
        ("Dragonfly 123 heading 320", None, None),
        ("Dragonfly heading 320", None, None),
        ("Dragonfly one", None, None),
        ("17, heading 320", None, None),
        ("-2, heading 320", None, None),
        ("uh, -2, heading 320", None, None),
        ("1/2, heading 320", None, None),
        ("Seventeen, heading 320", None, None),
        ("Two, flight speed 100", None, None),
        ("Two, heading", None, None),
    ],
)
def test_radio_addresses_survive_transcript_delivery(
    server: TTSAdapterServer,
    text: str,
    token: str | None,
    addressee: int | str | None,
) -> None:
    _call(server, "PUT", "/rules", _RULES)
    status, _ = _call(server, "POST", "/debug/say", {"text": text, "channel": "radio"})
    assert status == 200
    (row,) = _poll(server)
    assert row["transcript"] == text
    assert row["token"] == token
    assert row.get("radio_addressee") == addressee


def test_radio_status_resolves_a_callsign_by_sound() -> None:
    match = match_radio_transcript("to status", RADIO)
    assert match.token == "wingman_status"
    assert match.radio_addressee == 2


def test_named_radio_status_resolves_digits_by_sound() -> None:
    match = match_radio_transcript("Dragonfly one to status", RADIO)
    assert match.token == "wingman_status"
    assert match.radio_addressee == 2


def test_the_radio_matcher_reads_a_likely_template_but_never_guesses_a_value() -> None:
    registry = _compiled(("wingman_speed", "speed <speed_kmh:quantity>"))
    assert match_radio_transcript("speed 250", registry.rules).token == "wingman_speed"
    assert match_radio_transcript("speed", registry.rules).token is None
    assert match_radio_transcript("", registry.rules).token is None


@pytest.mark.parametrize(
    ("heard", "token", "slots"),
    [
        ("speed 200", "wingman_speed", {"speed_kmh": 200}),
        ("heading 320", "wingman_heading", {"heading_deg": 320}),
        ("Two, fly heading 320", "wingman_heading", {"heading_deg": 320}),
        ("set target armor", "wingman_set_target", {"descriptor": "armor"}),
        ("engage with rockets", "wingman_engage", {"weapon": "rockets"}),
        ("engage armor", "wingman_engage", {"descriptor": "armor"}),
        ("engage target", "wingman_engage", {}),
        ("abort", "wingman_disengage", {}),
        ("status", "wingman_status", {}),
        ("Two, status", "wingman_status", {}),
        ("Flight, status", "wingman_status", {}),
        ("copy", "wingman_bingo_ack", {}),
        ("Two, roger", "wingman_bingo_ack", {}),
        ("copy bingo fuel", "wingman_bingo_ack", {}),
        ("Flight, roger bingo fuel", "wingman_bingo_ack", {}),
        ("Flight, set radio channel three", "wingman_radio_channel", {"channel": 3}),
        ("Two, set radio channel 0.", "wingman_radio_channel", {"channel": 0}),
        (
            "Flight, set radio channel three R eight six three",
            "wingman_radio_channel",
            {"channel": 3, "radio": "R-863"},
        ),
        (
            "Two, set radio channel 0 R-828",
            "wingman_radio_channel",
            {"channel": 0, "radio": "R-828"},
        ),
        (
            "Two, set radio channel 0 R eight to eight",
            "wingman_radio_channel",
            {"channel": 0, "radio": "R-828"},
        ),
        (
            "set radio channel 5 R828",
            "wingman_radio_channel",
            {"channel": 5, "radio": "R-828"},
        ),
        (
            "set radio channel: 3, R863",
            "wingman_radio_channel",
            {"channel": 3, "radio": "R-863"},
        ),
        (
            "target armor two o clock",
            "wingman_set_target",
            {"descriptor": "armor", "clock": 2},
        ),
        (
            "set target armor north east of mark 3",
            "wingman_set_target",
            {"descriptor": "armor", "mark": 3, "mark_sector": "northeast"},
        ),
        ("engage it", "wingman_engage", {"referent": True}),
        ("altitude 300", "wingman_altitude", {"altitude_m": 300}),
        (
            "altitude 800 barometric",
            "wingman_altitude",
            {"altitude_m": 800, "reference": "barometric"},
        ),
    ],
)
def test_the_shipped_radio_rules_match_their_wording(
    heard: str, token: str, slots: dict[str, object]
) -> None:
    match = match_radio_transcript(heard, RADIO)
    assert (match.token, dict(match.slots or {})) == (token, slots)


@pytest.mark.parametrize(
    ("text", "addressee", "formation"),
    [
        ("Flight, formation echelon left", "flight", "echelon left"),
        ("formation finger four", None, "finger four"),
        ("Flight, formation echelon left tight", "flight", "echelon left:tight"),
        ("formation wedge normal", None, "wedge:normal"),
        ("formation spread four spread", None, "spread four:spread"),
        ("Two, formation wedge", 2, "wedge"),
    ],
)
def test_shipped_formation_rule_parses_callsign_and_full_name(
    text: str, addressee: int | str | None, formation: str
) -> None:
    match = match_radio_transcript(text, RADIO)
    assert match.radio_addressee == addressee
    assert match.token == "wingman_formation"
    assert match.slots == {"formation": formation}


@pytest.mark.parametrize(
    "text", ["formation echelon", "formation loose", "formation wedge left"]
)
def test_formation_requires_a_complete_supported_name(text: str) -> None:
    assert match_radio_transcript(text, RADIO).token is None


@pytest.mark.parametrize("phrase", ["hold position", "hold position circle"])
def test_hold_position_matches_the_shipped_rule(phrase: str) -> None:
    match = match_radio_transcript(f"Two, {phrase}", RADIO)
    assert match.radio_addressee == 2
    assert match.token == "wingman_hold_position"


@pytest.mark.parametrize(
    ("text", "addressee", "token", "slots"),
    [
        ("Four, rendezvous mark seven", 4, "wingman_rendezvous_mark", {"index": 7}),
        (
            "Flight, rendezvous waypoint two",
            "flight",
            "wingman_rendezvous_waypoint",
            {"index": 2},
        ),
        ("Three, rejoin here", 3, "wingman_rejoin_here", {}),
    ],
)
def test_shipped_rendezvous_calls_preserve_address_and_point(
    text: str, addressee: int | str, token: str, slots: dict[str, int]
) -> None:
    match = match_radio_transcript(text, RADIO)
    assert match.radio_addressee == addressee
    assert match.token == token
    assert (match.slots or {}) == slots


def test_hold_position_hover_does_not_match_circle() -> None:
    assert match_radio_transcript("Two, hold position hover", RADIO).token is None


def test_the_radio_prompt_contains_formation_names() -> None:
    prompt = radio_prompt(RADIO, frozenset()).split()
    assert {"formation", "echelon", "wedge", "abreast", "column"} <= set(prompt)


def test_shipped_cover_me_rule_parses_numbered_call() -> None:
    match = match_radio_transcript("Two, cover me", RADIO)
    assert match.radio_addressee == 2
    assert match.token == "wingman_cover_me"
    assert not match.slots


@pytest.mark.parametrize(
    ("text", "addressee", "direction"),
    [
        ("Two, break left", 2, "left"),
        ("Flight, break right", "flight", "right"),
    ],
)
def test_shipped_break_rule_parses_address_and_direction(
    text: str, addressee: int | str, direction: str
) -> None:
    match = match_radio_transcript(text, RADIO)
    assert match.radio_addressee == addressee
    assert match.token == "wingman_break"
    assert match.slots == {"direction": direction}
    assert not match.ambiguous


@pytest.mark.parametrize("phrase", ["Three, rejoin", "Three, rejoin formation"])
def test_shipped_rejoin_rule_keeps_threes_radio_address(phrase: str) -> None:
    match = match_radio_transcript(phrase, RADIO)
    assert match.radio_addressee == 3
    assert match.token == "wingman_rejoin"
    assert not match.ambiguous


def test_the_shipped_intercom_rules_do_not_include_the_radio_ones() -> None:
    assert {rule.id for rule in RADIO} == {
        "wingman_speed",
        "wingman_heading",
        "wingman_altitude",
        "wingman_break",
        "wingman_set_target",
        "wingman_engage",
        "wingman_disengage",
        "wingman_rejoin",
        "wingman_rejoin_here",
        "wingman_rendezvous_mark",
        "wingman_rendezvous_waypoint",
        "wingman_hold_position",
        "wingman_status",
        "wingman_formation",
        "wingman_cover_me",
        "wingman_bingo_ack",
        "wingman_radio_channel",
    }
    assert not {rule.id for rule in SHIPPED} & {rule.id for rule in RADIO}


@pytest.mark.parametrize(
    "suffix",
    [
        "3 R829",
        "3 radio",
        "3 R",
        "3.5",
        "-3",
        ".3",
        "3²",
        "3/4",
        "3,4",
        "three point five",
        "3 unknown radio",
        "3.5 R863",
        "-3 R863",
        "3 R863 thanks now",
        ": -3 R863",
        "—3 R863",
        "– 3 R863",
        "−3 R863",
        "－3 R863",
        ": (+3) R863",
        ".3 R863",
        "3/4 R863",
        "3,4 R863",
        "3² R863",
    ],
)
def test_radio_channel_rejects_unresolved_or_malformed_slots(suffix: str) -> None:
    assert match_radio_transcript(f"set radio channel {suffix}", RADIO).token is None


def test_channel_prompt_includes_the_two_canonical_radio_names_once() -> None:
    prompt = radio_prompt(RADIO, frozenset()).split()
    assert prompt.count("R-863") == prompt.count("R-828") == 1
    assert all(
        prompt.count(word) == 1 for word in ("status", "copy", "roger", "bingo", "fuel")
    )
    # This byte-only counter deliberately exercises overflow reporting.
    counter = WhisperTokenCounter(frozenset({b"x"}))
    dropped = radio_prompt_overflow(RADIO, counter, budget=220)
    assert dropped and list(dropped) == prompt[: len(dropped)]
    assert counter.count(" ".join(prompt[len(dropped) :])) <= 220
    assert counter.count(" ".join(prompt[len(dropped) - 1 :])) > 220


@pytest.mark.parametrize(
    "speech", ["copied", "roger bingo", "copy target", "roger fuel"]
)
def test_bingo_acknowledgement_is_literal(speech: str) -> None:
    assert match_radio_transcript(speech, RADIO).token != "wingman_bingo_ack"


def test_radio_repeat_has_a_separate_token_from_intercom() -> None:
    assert match_transcript("say again").token == "say_again"
