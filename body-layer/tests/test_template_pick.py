"""Body side of the brain's template pick -- every co-moving field of
`_pending_pick`, the wire parse, and the brain client.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

Candidates are built by hand in the shape `audio-adapter`'s
`MatchResult.pick_candidates` carries (module independence)."""

from __future__ import annotations

import io
import threading
from typing import Any

import pytest

import body as body_module
from belief.brain_client import BrainLayerClient, _payload_to_dict, _reply_from_dict
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.escalation import BrainReply, EscalationPayload
from belief.speech import render_say_again
from belief.template_pick import TEMPLATE_PICK_TIMEOUT_S, PickCandidate
from belief.utterance import PartialParse
from belief.voice_commands import CONFIRM_FLOOR
from belief.voice_repair import Partial

SAY_AGAIN = render_say_again().text

HEADING = PickCandidate("c1", "fly heading 120", "turn_heading", {"heading_deg": 120})
ALTITUDE = PickCandidate("c2", "altitude 120", "set_altitude", {"altitude_m": 120})
ALT_UNHEARD = PickCandidate(
    "c3",
    "altitude <altitude m>",
    "set_altitude",
    {},
    Partial(
        rule="set_altitude",
        holdable=False,
        missing=("altitude_m",),
        held={},
        label="altitude",
        lead=(),
        garbled=(),
    ),
)
OFFERED = (HEADING, ALTITUDE, ALT_UNHEARD)


class _Brain:
    def __init__(self, available: bool = True) -> None:
        self.payloads: list[EscalationPayload] = []
        self.replies: list[BrainReply] = []
        self.up = available

    def handle(self, payload: EscalationPayload) -> None:
        self.payloads.append(payload)

    def awaiting_reply_id(self) -> str | None:
        return None

    def poll_replies(self) -> list[BrainReply]:
        replies, self.replies = self.replies, []
        return replies

    def available(self) -> bool:
        return self.up


class _Console(CrewConsole):
    """Records dispatched commands instead of running handlers."""

    def __init__(self, brain: _Brain) -> None:
        super().__init__(store=ContactStore(), brain_client=brain)
        self.output = io.StringIO()
        self.dispatched: list[tuple[str, dict[str, int | str] | None]] = []
        self.rows: list[dict[str, object]] = []
        self.transcript_log = self.rows.append

    def handle_command(  # type: ignore[override]
        self,
        token: str,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        ptt_release_wall: float | None = None,
    ) -> list[str]:
        self.dispatched.append((token, slots))
        return ["Done."]


def _console(available: bool = True) -> tuple[_Console, _Brain]:
    brain = _Brain(available)
    return _Console(brain), brain


def _say(
    console: _Console,
    text: str,
    now: float,
    *,
    candidates: tuple[PickCandidate, ...] = OFFERED,
    verb_anchored: bool = True,
    token: str | None = None,
    confidence: float = 0.85,
    addressed: bool = False,
) -> list[str]:
    return console.handle_transcript(
        text,
        confidence,
        token,
        0.7 if token else 0.0,
        verb_anchored,
        False,
        now,
        addressed=addressed,
        pick_candidates=candidates,
    )


def _reply(brain: _Brain, choice: str | None, utterance_id: str | None = None) -> None:
    uid = utterance_id if utterance_id is not None else brain.payloads[-1].utterance_id
    brain.replies.append(BrainReply(utterance_id=uid, kind="template", choice=choice))


def _dispositions(console: _Console) -> list[object]:
    return [row.get("disposition") for row in console.rows]


class TestStart:
    def test_a_say_again_becomes_a_pick_and_says_nothing_yet(self) -> None:
        console, brain = _console()
        assert _say(console, "heading one two zero", 10.0) == []
        sent = brain.payloads[-1]
        assert sent.mode == "template_pick"
        assert sent.candidates == tuple({"id": c.id, "line": c.line} for c in OFFERED)
        assert console._pending_pick is not None

    def test_a_verb_lost_garble_becomes_a_pick(self) -> None:
        """User's choice: the `fallthrough` route too."""
        console, brain = _console()
        assert _say(console, "two nd twelve o'clock", 10.0, verb_anchored=False) == []
        assert brain.payloads[-1].mode == "template_pick"

    def test_no_candidates_is_say_again_as_before(self) -> None:
        console, brain = _console()
        assert _say(console, "uh", 10.0, candidates=()) == [SAY_AGAIN]
        assert brain.payloads == []

    def test_no_brain_is_say_again_and_nothing_posted(self) -> None:
        console, brain = _console(available=False)
        assert _say(console, "heading one two zero", 10.0) == [SAY_AGAIN]
        assert brain.payloads == []
        assert "pick_no_brain" in _dispositions(console)

    def test_addressed_never_picks(self) -> None:
        console, brain = _console()
        _say(console, "Petrovich, heading", 10.0, verb_anchored=False, addressed=True)
        assert all(p.mode != "template_pick" for p in brain.payloads)

    def test_a_garble_below_the_confirm_floor_is_not_picked(self) -> None:
        """Review fix: an exact command that faint is "say again" too."""
        console, brain = _console()
        lines = _say(
            console, "heading one two zero", 10.0, confidence=CONFIRM_FLOOR - 0.01
        )
        assert lines == [SAY_AGAIN]
        assert brain.payloads == []

    def test_a_heard_command_with_low_confidence_is_not_picked(self) -> None:
        console, brain = _console()
        lines = _say(console, "scan left", 10.0, token="scan_left", confidence=0.1)
        assert lines == [SAY_AGAIN]
        assert brain.payloads == []


class TestReply:
    def test_chosen_line_acts_on_its_own_heard_values(self) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        _reply(brain, "c1")
        assert console.drain_brain(11.0) == ["Done."]
        assert console.dispatched == [("turn_heading", {"heading_deg": 120})]
        assert console._pending_pick is None
        row = console.rows[-1]
        assert row["disposition"] == "pick_act"
        assert row["match_step"] == "brain"
        assert row["chosen"] == "fly heading 120"

    def test_chosen_line_with_an_unheard_value_asks_for_it(self) -> None:
        console, brain = _console()
        _say(console, "altitude k zero", 10.0)
        _reply(brain, "c3")
        lines = console.drain_brain(11.0)
        assert console.dispatched == []
        assert lines and "altitude" in lines[0].lower()
        assert lines != [SAY_AGAIN]

    @pytest.mark.parametrize("choice", [None, "c9", ""])
    def test_none_or_an_unoffered_id_is_say_again(self, choice: str | None) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        _reply(brain, choice)
        assert console.drain_brain(11.0) == [SAY_AGAIN]
        assert console.dispatched == []

    def test_a_reply_for_another_pick_is_ignored(self) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        _reply(brain, "c1", utterance_id="not-this-one")
        assert console.drain_brain(10.5) == []
        assert console.dispatched == []
        assert console._pending_pick is not None


class TestEnds:
    def test_timeout_says_again_once_and_a_late_reply_does_nothing(self) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        uid = brain.payloads[-1].utterance_id
        assert console.drain_brain(10.0 + TEMPLATE_PICK_TIMEOUT_S - 0.1) == []
        assert console.drain_brain(10.0 + TEMPLATE_PICK_TIMEOUT_S) == [SAY_AGAIN]
        assert console.drain_brain(12.0 + TEMPLATE_PICK_TIMEOUT_S) == []
        _reply(brain, "c1", utterance_id=uid)
        assert console.drain_brain(13.0 + TEMPLATE_PICK_TIMEOUT_S) == []
        assert console.dispatched == []
        assert "pick_timeout" in _dispositions(console)

    def test_a_newer_transcript_drops_the_pick_silently(self) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        uid = brain.payloads[-1].utterance_id
        lines = _say(console, "scan left", 10.5, token="scan_left")
        assert lines == ["Done."]
        assert console._pending_pick is None
        _reply(brain, "c1", utterance_id=uid)
        assert console.drain_brain(11.0) == []
        assert console.dispatched == [("scan_left", None)]
        assert "pick_superseded" in _dispositions(console)

    def test_refusal_drops_the_pick(self) -> None:
        console, brain = _console()
        _say(console, "heading one two zero", 10.0)
        uid = brain.payloads[-1].utterance_id
        console.refused = True
        _reply(brain, "c1", utterance_id=uid)
        assert console.drain_brain(11.0) == []
        assert console._pending_pick is None
        console.refused = False
        assert console.drain_brain(13.0) == []
        assert console.dispatched == []

    def test_a_pick_does_not_end_a_brain_turn(self) -> None:
        """A garbled command does not cancel the pilot's own "Petrovich,
        ..." question."""
        console, _brain = _console()
        _say(
            console, "Petrovich, what is that", 9.0, verb_anchored=False, addressed=True
        )
        turns = dict(console._brain_turns)
        assert turns
        _say(console, "heading one two zero", 10.0)
        assert console._brain_turns == turns


def _row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": "c1",
        "line": "fly heading 120",
        "token": "turn_heading",
        "slots": {"heading_deg": 120, "verb": "fly"},
    }
    row.update(over)
    return row


_PARTIAL = {
    "rule": "set_altitude",
    "holdable": False,
    "missing": ["altitude_m"],
    "held": {},
    "label": "altitude",
    "lead": [],
    "garbled": [],
}


class TestWire:
    def test_valid_rows_parse(self) -> None:
        parsed = body_module._parse_pick_candidates(
            [
                _row(),
                _row(
                    id="c2",
                    line="altitude <altitude m>",
                    token="set_altitude",
                    slots={},
                    partial=_PARTIAL,
                ),
            ]
        )
        assert [c.id for c in parsed] == ["c1", "c2"]
        assert parsed[1].partial is not None

    def test_speed_union_slot_is_admitted(self) -> None:
        row = _row(
            token="set_speed", slots={"speed_target": {"kind": "number", "value": 250}}
        )
        assert body_module._parse_pick_candidates([row])

    @pytest.mark.parametrize(
        "bad",
        [
            [_row(), _row()],  # duplicate id
            [_row(slots={"heading_deg": [1]})],
            [_row(slots={"heading_deg": True})],
            [_row(line="")],
            [_row(line="x" * 121)],
            [_row(token=None)],
            [_row(partial={"rule": "x"})],  # malformed partial: never read as heard
            [_row(id=f"c{k}") for k in range(17)],
            "c1",
            [],
        ],
    )
    def test_malformed_lists_are_dropped_whole(self, bad: object) -> None:
        assert body_module._parse_pick_candidates(bad) == ()

    def test_poll_row_reaches_handle_transcript(self) -> None:
        console, brain = _console()

        class _Speech:
            def get_transcripts(
                self, modes: frozenset[str] | None = None
            ) -> tuple[list[dict[str, object]], str | None]:
                return (
                    [
                        {
                            "transcript": "heading one two zero",
                            "confidence": 0.9,
                            "token": None,
                            "match_ratio": 0.0,
                            "verb_anchored": False,
                            "ambiguous": False,
                            "t_wall": 1.0,
                            "pick_candidates": [_row()],
                        }
                    ],
                    None,
                )

        body_module._poll_transcripts(_Speech(), console, now_sim=5.0)  # type: ignore[arg-type]
        assert brain.payloads[-1].mode == "template_pick"


class TestBrainClient:
    def _pick_payload(self) -> EscalationPayload:
        return EscalationPayload(
            utterance_id="P1",
            transcript="heading one two zero",
            transcript_confidence=0.9,
            t_sim=1.0,
            partial_parse=PartialParse(
                matched_intent=None, confidence=0.0, disposition="escalated"
            ),
            situational_header={},
            mode="template_pick",
            candidates=({"id": "c1", "line": "fly heading 120"},),
        )

    def test_candidates_go_on_the_wire_only_for_picks(self) -> None:
        assert _payload_to_dict(self._pick_payload())["candidates"] == [
            {"id": "c1", "line": "fly heading 120"}
        ]

    def test_template_reply_parses(self) -> None:
        reply = _reply_from_dict(
            {"utterance_id": "P1", "kind": "template", "choice": "c1"}
        )
        assert reply is not None and reply.choice == "c1"
        assert (
            _reply_from_dict({"utterance_id": "P1", "kind": "template", "choice": 3})
            is None
        )

    def test_say_reply_parses(self) -> None:
        reply = _reply_from_dict({"utterance_id": "P1", "kind": "say", "text": "[A_1]"})
        assert reply is not None and reply.kind == "say" and reply.text == "[A_1]"
        assert (
            _reply_from_dict({"utterance_id": "P1", "kind": "say", "text": 3}) is None
        )

    def test_a_pick_does_not_replace_a_queued_turn(self) -> None:
        client = BrainLayerClient(base_url="http://127.0.0.1:9")
        posted: list[dict[str, Any]] = []
        client._post = lambda _path, data: posted.append(data)  # type: ignore[method-assign]
        turn = EscalationPayload(
            utterance_id="T1",
            transcript="Petrovich, what is that",
            transcript_confidence=1.0,
            t_sim=1.0,
            partial_parse=PartialParse(
                matched_intent=None, confidence=0.0, disposition="escalated"
            ),
            situational_header={},
            mode="addressed",
        )
        # An "alive" worker stands in, so `handle()` only queues.
        client._worker = threading.current_thread()
        client.handle(turn)
        client.handle(self._pick_payload())
        client._drain_pending_loop()
        assert sorted(p["utterance_id"] for p in posted) == ["P1", "T1"]

    def test_warm_up_posts_to_its_own_path_and_keeps_a_queued_pick(self) -> None:
        client = BrainLayerClient(base_url="http://127.0.0.1:9")
        posted: list[tuple[str, dict[str, Any]]] = []
        client._post = lambda path, data: posted.append((path, data))  # type: ignore[method-assign]
        client._worker = threading.current_thread()
        client.handle(self._pick_payload())
        client.warm_up({"tools": [], "commands": [{"rule": "report_all"}]})
        client._drain_pending_loop()
        assert [path for path, _ in posted] == ["/warm_up", "/escalate"]
        assert posted[0][1] == {"tools": [], "commands": [{"rule": "report_all"}]}
        assert posted[1][1]["utterance_id"] == "P1"
