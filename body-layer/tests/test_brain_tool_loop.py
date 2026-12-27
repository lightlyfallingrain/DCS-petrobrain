"""Tests for the BR-2 tool loop -- the part of
`belief.crew_console.CrewConsole.drain_brain` that executes a validated
`tool_call`, drives continuation rounds, and renders the eventual
`answer`/`ask`/`unable`/`command` final. A scripted fake `BrainClient` plus
a scripted fake `run_brain_tool` closure drive exact step sequences through
the real `CrewConsole`/`belief.brain_reply` code -- nothing here talks to
brain-layer or Ollama."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from dataclasses import dataclass, field

import pytest
from shipped_rules import install_rules

from audio_events_api import AudioEventInbox, PlaybackEvent
from belief import enrichment as enrichment_module
from belief.brain_reply import split_say
from belief.contacts import ContactStore
from belief.crew_console import BRAIN_MAX_TOOL_ROUNDS, CrewConsole
from belief.enrichment import EnrichmentContext
from belief.escalation import BrainReply, EscalationPayload
from belief.referent import Mention
from belief.tasks import TaskStore
from belief.tool_api import (
    BRAIN_TOOL_LIST_CAP,
    BRAIN_TOOLS_BY_NAME,
    ToolContext,
    ToolObservation,
)
from belief.tools import attack_target_task, watch_contact_task
from mission_memory.store import MissionMemory
from perception.hybrid_source import SOURCE_PETROVICH_DETECTION_ASSOCIATED
from perception.source import DerivedWorldPosition, Observation, OwnshipState


@dataclass
class _FakeDescription:
    nearest_settlement: object | None = None
    inside_settlement: object | None = None
    nearest_road: object | None = None
    nearest_water: object | None = None
    nearby_ridges: object | None = None
    nearby_valleys: object | None = None
    inside_landcover: object | None = None
    nearest_coastline: object | None = None


class _ScriptedBrainClient:
    """`belief.escalation.BrainClient`, scripted: every `handle()` call is
    recorded, and `poll_replies()` returns the next queued reply (if the
    queue holds one) and then empties -- a test drives a turn's rounds
    by pushing one reply, draining, pushing the next, draining again."""

    def __init__(self) -> None:
        self.payloads: list[EscalationPayload] = []
        self._queue: list[BrainReply] = []

    def handle(self, payload: EscalationPayload) -> None:
        self.payloads.append(payload)

    def awaiting_reply_id(self) -> str | None:
        return None

    def queue(self, reply: BrainReply) -> None:
        self._queue.append(reply)

    def poll_replies(self) -> list[BrainReply]:
        drained, self._queue = self._queue, []
        return drained

    def available(self) -> bool:
        return True


@dataclass
class _ScriptedToolRunner:
    """A scripted fake `CrewConsole.run_brain_tool` -- canned
    `ToolObservation`s keyed by tool name, and a call log for asserting
    "at most one tool execution per poll" / "repeated call" behaviour."""

    observations: dict[str, ToolObservation] = field(default_factory=dict)
    calls: list[tuple[str, dict[str, object], float]] = field(default_factory=list)

    def __call__(
        self, tool_name: str, args: dict[str, object], now_sim: float
    ) -> ToolObservation:
        self.calls.append((tool_name, dict(args), now_sim))
        return self.observations.get(tool_name, ToolObservation(summary="ok"))


def _ownship(x: float = 0.0, z: float = 0.0) -> OwnshipState:
    return OwnshipState(t_sim=0.0, x=x, z=z, alt_m=500.0, heading_true_deg=0.0)


def _observation(obs_id: str, classification_raw: str = "T-72") -> Observation:
    return Observation(
        id=obs_id,
        contact_id=None,
        t_sim=0.0,
        t_wall=0.0,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw=classification_raw,
        bearing_deg=0.0,
        range_m=1000.0,
        ownship_at_observation=_ownship(),
        derived_world_position=DerivedWorldPosition(
            x=99999.0, z=99999.0, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
    )


def _store_with_one_contact() -> ContactStore:
    store = ContactStore()
    store.ingest([_observation("OBS_1")], now_sim=0.0)
    return store


def _store_with_two_far_apart_contacts() -> ContactStore:
    """Two "T-72" contacts far enough apart that `ContactStore.ingest`
    keeps them distinct (mirrors `test_crew_console.py`'s own
    `_two_ambiguous_bmp_contacts` helper, kept as a local copy per that
    file's fixture convention)."""
    store = ContactStore()
    near = _observation("OBS_1", "T-72")
    far = Observation(
        id="OBS_2",
        contact_id=None,
        t_sim=0.0,
        t_wall=0.0,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw="T-72",
        bearing_deg=180.0,
        range_m=5000.0,
        ownship_at_observation=_ownship(),
        derived_world_position=DerivedWorldPosition(
            x=-5000.0, z=0.0, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
    )
    store.ingest([near, far], now_sim=0.0)
    assert len(store.contacts) == 2
    return store


def _start_turn(console: CrewConsole, brain_client: _ScriptedBrainClient) -> str:
    console.handle_line("Petrovich, where's the T-72?", now_sim=0.0)
    assert len(brain_client.payloads) == 1
    return brain_client.payloads[0].utterance_id


def test_scripted_tool_call_then_final_answer_drives_the_whole_turn() -> None:
    """The worked case: `find_contact` -> one contact -> a `contacts`
    answer naming it. Two polls: round 0 (tool_call) executes the tool and
    posts the continuation; round 1 (answer) speaks."""
    store = _store_with_one_contact()
    contact_id = store.contacts[0].id
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary=f"{contact_id}: T-72, observed.", handles=(contact_id,)
            )
        }
    )
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    lines = console.drain_brain(now_sim=1.0)
    assert lines == []
    assert tool_runner.calls == [("find_contact", {"text": "t-72"}, 1.0)]
    # The continuation was posted with the growing round/steps.
    assert len(brain_client.payloads) == 2
    continuation = brain_client.payloads[1]
    assert continuation.utterance_id == utterance_id
    assert continuation.round == 1
    assert continuation.mode == "addressed"
    assert len(continuation.steps) == 1
    assert continuation.steps[0]["tool"] == "find_contact"

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=1.0,
            form="contacts",
            refs=(contact_id,),
        )
    )
    lines = console.drain_brain(now_sim=2.0)
    assert len(lines) == 1
    assert "T-72" in lines[0]
    # The turn is over -- nothing left tracked for it.
    assert utterance_id not in console._brain_turns


def test_unoffered_ref_is_rejected_and_costs_a_round() -> None:
    """A final `answer` naming a ref never offered this turn (no tool call
    ever returned it) degrades rather than being spoken -- here, with no
    candidate set recorded, it degrades to `unable CANNOT_ANSWER`."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = _ScriptedToolRunner()

    utterance_id = _start_turn(console, brain_client)

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=0.0,
            form="contacts",
            refs=("CONTACT_NEVER_OFFERED",),
        )
    )
    lines = console.drain_brain(now_sim=1.0)
    assert lines == ["Unable, don't know."]


def test_unoffered_tool_call_arg_is_rejected_as_invalid_and_continues() -> None:
    """A `contact_ref` argument naming a handle not offered this turn is
    rejected by `validate_tool_call` before `run_brain_tool` is ever
    called -- the round still advances (an `invalid: ...` observation), it
    does not crash or silently execute."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="describe_contact",
            args={"contact_ref": "CONTACT_NEVER_OFFERED"},
        )
    )
    console.drain_brain(now_sim=1.0)
    assert tool_runner.calls == []  # never executed
    turn = console._brain_turns[utterance_id]
    assert turn.round == 1
    assert turn.steps[0].observation.startswith("invalid:")


def test_ambiguous_answer_without_evidence_becomes_which_one() -> None:
    """The ambiguity-evidence rule: a `find_contact` call that returned two
    candidates, followed by an `answer(contacts, [one of them])` with no
    (or ungrounded) `because`, degrades to "which one?" over the two --
    never a silent pick."""
    store2 = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store2.contacts]

    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary=f"{ids[0]}: T-72, near the village.; {ids[1]}: T-72, near the road.",
                handles=tuple(ids),
                candidate_texts={
                    ids[0]: "T-72, near the village.",
                    ids[1]: "T-72, near the road.",
                },
            )
        }
    )
    console = CrewConsole(store=store2, brain_client=brain_client)
    install_rules(console)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=1.0,
            form="contacts",
            refs=(ids[0],),
            because=None,
        )
    )
    lines = console.drain_brain(now_sim=2.0)
    assert len(lines) == 1
    assert lines[0].startswith("Which one -- ")


def test_evidence_grounded_in_transcript_and_candidate_passes() -> None:
    """The same ambiguous pair, but this time `because` is a word from
    the transcript that appears in the picked candidate's own recorded
    text and in no other candidate's -- the answer is spoken, not
    degraded (`_validate_pick`'s own evidence test, reused)."""
    store2 = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store2.contacts]

    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary="ok",
                handles=tuple(ids),
                candidate_texts={
                    ids[0]: "T-72, near the village.",
                    ids[1]: "T-72, near the road.",
                },
            )
        }
    )
    console = CrewConsole(store=store2, brain_client=brain_client)
    install_rules(console)
    console.run_brain_tool = tool_runner

    console.handle_line("Petrovich, the one near the village", now_sim=0.0)
    utterance_id = brain_client.payloads[0].utterance_id
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=1.0,
            form="contacts",
            refs=(ids[0],),
            because="near the village",
        )
    )
    lines = console.drain_brain(now_sim=2.0)
    assert len(lines) == 1
    assert not lines[0].startswith("Which one")


def test_contact_lost_between_call_and_speech_says_lost_him() -> None:
    """Revalidation applies to the `contacts` answer form: the contact
    named existed when offered, but is gone from the store by the time the
    final reply lands -> "lost him," not a stale readback."""
    store = _store_with_one_contact()
    contact_id = store.contacts[0].id
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary=f"{contact_id}: T-72.", handles=(contact_id,)
            )
        }
    )
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)

    del store._contacts[contact_id]

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=1.0,
            form="contacts",
            refs=(contact_id,),
        )
    )
    lines = console.drain_brain(now_sim=2.0)
    assert lines == ["Lost him."]


def test_superseded_turn_never_speaks() -> None:
    """A new addressed utterance supersedes the outstanding turn silently
    -- a reply for the old `utterance_id` that lands afterwards is simply
    untracked and produces no speech at all."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = _ScriptedToolRunner()

    old_utterance_id = _start_turn(console, brain_client)

    console.handle_line("Petrovich, where are we?", now_sim=0.5)
    assert len(brain_client.payloads) == 2
    new_utterance_id = brain_client.payloads[1].utterance_id
    assert new_utterance_id != old_utterance_id

    brain_client.queue(
        BrainReply(
            utterance_id=old_utterance_id,
            kind="answer",
            t_sim=0.0,
            form="nothing_seen",
        )
    )
    lines = console.drain_brain(now_sim=1.0)
    assert lines == []


def test_at_most_one_tool_execution_per_poll() -> None:
    """Even if more than one `tool_call` reply were to arrive in a single
    `drain_brain` batch, only the first is executed this poll."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)

    # Queue two tool_call replies for the same turn at once -- an
    # artificial batch (a real transport would never queue two replies
    # for one still-open round), but exactly what the guard must survive.
    brain_client._queue = [
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        ),
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="describe_our_position",
            args={},
        ),
    ]
    console.drain_brain(now_sim=1.0)
    assert len(tool_runner.calls) == 1
    assert tool_runner.calls[0][0] == "find_contact"


def test_repeated_identical_tool_call_is_rejected() -> None:
    """The research note's design input: a `(tool, args)` pair already
    recorded this turn's own `steps` is rejected on a repeat, rather
    than executed (and costing) again."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)

    for _ in range(2):
        brain_client.queue(
            BrainReply(
                utterance_id=utterance_id,
                kind="tool_call",
                t_sim=0.0,
                tool="find_contact",
                args={"text": "t-72"},
            )
        )
        console.drain_brain(now_sim=1.0)

    assert len(tool_runner.calls) == 1  # executed once, rejected the second time
    turn = console._brain_turns[utterance_id]
    assert turn.round == 2
    assert turn.steps[1].observation.startswith("invalid:")
    assert "already called" in turn.steps[1].observation


def test_round_cap_exceeded_degrades_the_turn() -> None:
    """Exceeding `BRAIN_MAX_TOOL_ROUNDS` ends the turn in a degraded reply
    rather than looping forever."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)

    lines: list[str] = []
    for round_index in range(BRAIN_MAX_TOOL_ROUNDS + 1):
        brain_client.queue(
            BrainReply(
                utterance_id=utterance_id,
                kind="tool_call",
                t_sim=0.0,
                tool="describe_our_position",
                args={"_round": round_index},  # type: ignore[dict-item]
            )
        )
        lines = console.drain_brain(now_sim=float(round_index) + 1.0)

    # `describe_our_position` takes no arguments -- each of these calls
    # is itself rejected as an unknown-arg call, which is fine: the
    # point of this test is that the round counter advances regardless
    # and the turn ends once it exceeds the cap.
    assert utterance_id not in console._brain_turns
    assert lines == ["Unable, no answer."] or lines[0].startswith("Which one")


def test_run_brain_tool_raising_ends_the_turn_and_logs_rather_than_propagating(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A `BrainTool.invoke`/`run_brain_tool` exception must not propagate
    through `drain_brain` -- that would kill body.py's poll thread,
    taking perception/belief/speech down with it. The turn degrades to
    `unable NO_ANSWER` (the existing degrade, not a new reason), the
    exception is logged, and a second, unrelated utterance still works
    afterwards -- the console itself is still usable."""

    def _raising_tool_runner(
        tool_name: str, args: dict[str, object], now_sim: float
    ) -> ToolObservation:
        raise RuntimeError("adapter blew up")

    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = _raising_tool_runner

    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="describe_our_position",
            args={},
        )
    )
    with caplog.at_level(logging.ERROR):
        lines = console.drain_brain(now_sim=1.0)

    assert lines == ["Unable, no answer."]
    assert utterance_id not in console._brain_turns
    assert any(
        "adapter blew up" in record.message or record.exc_info is not None
        for record in caplog.records
    )

    # The console remains usable for the next utterance.
    console.handle_line("Petrovich, where's the T-72?", now_sim=2.0)
    utterance_id_2 = brain_client.payloads[-1].utterance_id
    assert utterance_id_2 != utterance_id
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id_2,
            kind="unable",
            t_sim=2.0,
            reason="NO_PLACE",
        )
    )
    lines_2 = console.drain_brain(now_sim=2.5)
    assert lines_2 == ["Unable, don't know that place."]


def test_serialised_tool_call_payload_carries_no_raw_coordinates() -> None:
    """Rule "no raw x/z" -- a grep-style check over the actual JSON this class
    would send on the continuation POST: `EscalationPayload.steps`/`.tools`
    never carries an `"x"`/`"z"` key anywhere, even though the contact
    involved has a real position in the store."""
    store = _store_with_one_contact()
    contact_id = store.contacts[0].id
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary=f"{contact_id}: T-72, observed.", handles=(contact_id,)
            )
        }
    )
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner

    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)

    continuation = brain_client.payloads[-1]
    serialised = json.dumps({"steps": continuation.steps, "tools": continuation.tools})
    assert '"x"' not in serialised
    assert '"z"' not in serialised


def test_describe_our_position_observation_has_no_x_or_z(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`belief.tool_api._describe_our_position_adapter`'s own observation
    text -- the compact string a model would actually read -- never
    contains the raw position it is built from, only the rendered
    summary (heading/altitude/semantic-fact text)."""
    monkeypatch.setattr(
        enrichment_module, "describe_position", lambda *a, **k: _FakeDescription()
    )
    conn = sqlite3.connect(":memory:")
    enrichment = EnrichmentContext(
        conn=conn, theatre="Syria", ownship=_ownship(x=12345.0, z=67890.0)
    )
    ctx = ToolContext(
        store=ContactStore(), enrichment=enrichment, memory=MissionMemory(), now_sim=0.0
    )
    tool = BRAIN_TOOLS_BY_NAME["describe_our_position"]
    observation = tool.invoke(ctx, {})
    assert "12345" not in observation.summary
    assert "67890" not in observation.summary


# ---------------------------------------------------------------------------
# Brain commands through `handle_command`.
# ---------------------------------------------------------------------------


def _dispatch_command_final(
    console: CrewConsole,
    brain_client: _ScriptedBrainClient,
    utterance_id: str,
    token: str,
    target: str | None,
    *,
    because: str | None = None,
    # Kept under `STAND_BY_AFTER_S` (2.0) from the turn's own
    # `started_sim` (every `_start_turn` helper call here starts at
    # `now_sim=0.0`) -- otherwise `drain_brain`'s own `_speak_stand_by_
    # if_due` speaks "stand by" first and bumps `self.scheduler.
    # busy_until_sim` past this call's `now_sim`, which would make any
    # `_speak_or_defer`-routed readback (`follow`/`mark_target`/etc.)
    # defer instead of speaking immediately -- a test-timing artefact,
    # not something this stage's dispatch logic should be judged by.
    now_sim: float = 1.0,
    slots: dict[str, object] | None = None,
) -> list[str]:
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="command",
            t_sim=now_sim,
            token=token,
            target=target,
            because=because,
            slots=dict(slots or {}),
        )
    )
    return console.drain_brain(now_sim=now_sim)


def test_brain_command_mark_target_matches_phrasebook_dispatch() -> None:
    """Differential test: `mark_target` with a tool-resolved `target` (the
    brain path) and a bare "mark target" referent dispatch (the phrasebook
    path, the "mark it" shape) produce identical readback text from
    identical belief state -- `_handle_brain_command`'s own docstring:
    both ultimately call the same `handle_command`.

    This test covers the `target` shape; the parameter shape and the
    no-slot shape are covered by the tests after it -- every offered rule
    dispatches through the identical `_handle_brain_command` ->
    `handle_command` call."""
    marks: list[tuple[str, float]] = []

    def _rule_runner(
        console: CrewConsole,
    ) -> object:
        # `mark_target` is a Lua rule id, dispatched through
        # `enabled_rule_ids`/`rule_runner` (`turn_heading_relative`'s own
        # precedent), not a closure. The real referent resolution this
        # test's own subject is (`console.mark_referent_target_id`,
        # wrapping `_resolve_referent_target`) is not faked -- faking only
        # the rule-dispatch layer, mirroring `test_crew_console_rules.py`'s
        # own fakes, keeps this test about the thing it actually checks.
        def rule_runner(
            token: str, slots: dict[str, int | str] | None
        ) -> tuple[list[str], bool]:
            assert token == "mark_target"
            assert slots == {"referent": True}
            resolved_id = console.mark_referent_target_id(1.0, None, None)
            assert resolved_id is not None
            marks.append((resolved_id, 1.0))
            return ([f"mark N set on {resolved_id}"], False)

        return rule_runner

    # Phrasebook path: seed the referent directly (the voice "mark it"
    # shape) and dispatch through `handle_command`.
    phrasebook_store = _store_with_one_contact()
    contact_id = phrasebook_store.contacts[0].id
    phrasebook_console = CrewConsole(
        store=phrasebook_store,
        brain_client=_ScriptedBrainClient(),
    )
    phrasebook_console.rule_runner = _rule_runner(phrasebook_console)  # type: ignore[assignment]
    phrasebook_console.set_enabled_rule_ids(
        frozenset({"mark_target"}),
        {"mark_target": "always"},
        {"mark_target": ("mark target", "mark <filters:referent_filters>")},
    )
    phrasebook_console._referent_memory.record(
        [Mention(kind="contact", id=contact_id, t_sim=0.0)], 0.0
    )
    phrasebook_lines = phrasebook_console.handle_command(
        "mark_target", now_sim=1.0, slots={"referent": True}
    )

    # Brain path: resolve the same contact via a tool call, then a
    # validated `command` final naming it as `target`.
    brain_store = _store_with_one_contact()
    assert brain_store.contacts[0].id == contact_id
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(summary="x", handles=(contact_id,))
        }
    )
    brain_console = CrewConsole(store=brain_store, brain_client=brain_client)
    brain_console.rule_runner = _rule_runner(brain_console)  # type: ignore[assignment]
    brain_console.set_enabled_rule_ids(
        frozenset({"mark_target"}),
        {"mark_target": "always"},
        {"mark_target": ("mark target", "mark <filters:referent_filters>")},
    )
    brain_console.run_brain_tool = tool_runner
    utterance_id = _start_turn(brain_console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    brain_console.drain_brain(now_sim=1.0)
    brain_lines = _dispatch_command_final(
        brain_console, brain_client, utterance_id, "mark_target", contact_id
    )

    assert brain_lines == phrasebook_lines == [f"mark N set on {contact_id}"]
    assert marks == [(contact_id, 1.0), (contact_id, 1.0)]


def test_brain_command_cancel_task_matches_phrasebook_dispatch() -> None:
    """E3, a no-target command: `cancel_task` from the brain path (a
    `command` final with no `target`) cancels the same task and speaks
    the same readback a direct `handle_command("cancel_task", ...)` call
    would, from identical task state."""

    def _build() -> tuple[CrewConsole, TaskStore]:
        store = _store_with_one_contact()
        contact_id = store.contacts[0].id
        tasks = TaskStore()
        assert watch_contact_task(store, tasks, contact_id, now_sim=0.0) is not None
        console = CrewConsole(
            store=store, brain_client=_ScriptedBrainClient(), tasks=tasks
        )
        install_rules(console)
        return console, tasks

    phrasebook_console, phrasebook_tasks = _build()
    phrasebook_lines = phrasebook_console.handle_command("cancel_task", now_sim=1.0)

    brain_console, brain_tasks = _build()
    brain_client = brain_console.brain_client
    assert isinstance(brain_client, _ScriptedBrainClient)
    utterance_id = _start_turn(brain_console, brain_client)
    brain_lines = _dispatch_command_final(
        brain_console, brain_client, utterance_id, "cancel_task", None, now_sim=1.0
    )

    assert brain_lines == phrasebook_lines
    assert [t.status for t in brain_tasks.tasks] == [
        t.status for t in phrasebook_tasks.tasks
    ]


def test_brain_command_with_parameters_matches_voice_dispatch() -> None:
    """E3/E18: "Petrovich, what do you see on the left" carried as the
    `report` rule with `{"relative": "left"}` speaks what the voice
    "report left" speaks, from identical belief state."""

    def _console() -> CrewConsole:
        console = CrewConsole(
            store=_store_with_one_contact(), brain_client=_ScriptedBrainClient()
        )
        install_rules(console)
        return console

    voice = _console()
    voice_lines = voice.handle_command(
        "report", now_sim=1.0, slots={"relative": "left"}
    )

    brain = _console()
    brain_client = brain.brain_client
    assert isinstance(brain_client, _ScriptedBrainClient)
    utterance_id = _start_turn(brain, brain_client)
    brain_lines = _dispatch_command_final(
        brain, brain_client, utterance_id, "report", None, slots={"relative": "left"}
    )
    assert brain_lines == voice_lines
    assert brain_lines


def test_turn_payload_offers_the_rule_catalogue() -> None:
    """D2: the escalation carries body's catalogue, not a hand list."""
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=_store_with_one_contact(), brain_client=brain_client)
    install_rules(console)
    _start_turn(console, brain_client)
    rules = {command["rule"] for command in brain_client.payloads[0].commands}
    assert {"report", "scan_waypoint", "follow", "mark_here"} <= rules
    assert not rules & {"launch", "engage", "fly_to_waypoint"}


@pytest.mark.parametrize(
    "slots",
    [
        {"relative": "behind"},
        {"clock": 6},
        {"heading": 90},
        {"descriptor": "a" * 64},
    ],
)
def test_bad_parameters_are_unable_no_answer(slots: dict[str, object]) -> None:
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=_store_with_one_contact(), brain_client=brain_client)
    install_rules(console)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "report", None, slots=slots
    )
    assert lines == ["Unable, no answer."]


def test_missing_required_parameter_is_unable_no_answer() -> None:
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=_store_with_one_contact(), brain_client=brain_client)
    install_rules(console)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "scan_waypoint", None, slots={}
    )
    assert lines == ["Unable, no answer."]


@pytest.mark.parametrize(
    "token", ["launch", "fence_in", "fly_to_waypoint", "i_have_controls"]
)
def test_fixed_only_and_flight_rules_get_fixed_command_only(token: str) -> None:
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=_store_with_one_contact(), brain_client=brain_client)
    install_rules(console)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(console, brain_client, utterance_id, token, None)
    assert lines == ["Unable, fixed command only."]


def test_excluded_token_gets_fixed_command_only() -> None:
    """A token the brain is not allowed to dispatch (`engage`, one of the
    weapons/sight tokens excluded by policy) degrades to `unable
    FIXED_COMMAND_ONLY`, never dispatched."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(console, brain_client, utterance_id, "engage", None)
    assert lines == ["Unable, fixed command only."]


def test_unknown_token_also_gets_fixed_command_only() -> None:
    """A token that is not a real command at all (not merely excluded by
    policy) degrades identically -- there is no second reason to
    distinguish "excluded" from "not a command"."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "not_a_real_command", None
    )
    assert lines == ["Unable, fixed command only."]


def test_command_target_not_offered_is_rejected() -> None:
    """A `command` final naming a `target` never offered this turn (no tool
    call ever returned it, no header mention) degrades -- here, with no
    candidate set recorded, to `unable CANNOT_ANSWER`."""
    store = _store_with_one_contact()
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    install_rules(console)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "follow", "CONTACT_NEVER_OFFERED"
    )
    assert lines == ["Unable, don't know."]


def test_ambiguous_command_target_without_because_becomes_which_one() -> None:
    """The ambiguity-evidence rule, extended to a command's own `target`:
    a `find_contact` call that returned two candidates, followed by
    `command where_is_it target=<one of them>` with no `because`, degrades
    to "which one?" over the two -- the target is never silently
    dispatched on a guess."""
    store2 = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store2.contacts]
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary="two",
                handles=tuple(ids),
                candidate_texts={
                    ids[0]: "T-72, near the village.",
                    ids[1]: "T-72, near the road.",
                },
            )
        }
    )
    console = CrewConsole(store=store2, brain_client=brain_client)
    install_rules(console)
    console.run_brain_tool = tool_runner
    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "where_is_it", ids[0]
    )
    assert len(lines) == 1
    assert lines[0].startswith("Which one -- ")
    # Never dispatched -- `where_is_it_requested` stays false, the
    # degrade never reached `handle_command` at all.
    assert console.where_is_it_requested is False


def test_ambiguous_command_target_with_because_dispatches() -> None:
    """The same ambiguous pair, but `because` is a word from the
    transcript that appears in the picked candidate's own text and no
    other's -- the command dispatches (`handle_command` runs, the
    one-shot `where_is_it_requested` signal is set), not degraded."""
    store2 = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store2.contacts]
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary="two",
                handles=tuple(ids),
                candidate_texts={
                    ids[0]: "T-72, near the village.",
                    ids[1]: "T-72, near the road.",
                },
            )
        }
    )
    console = CrewConsole(store=store2, brain_client=brain_client)
    install_rules(console)
    console.run_brain_tool = tool_runner
    install_rules(console)
    console.handle_line("Petrovich, the one near the village", now_sim=0.0)
    utterance_id = brain_client.payloads[0].utterance_id
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    lines = _dispatch_command_final(
        console,
        brain_client,
        utterance_id,
        "where_is_it",
        ids[0],
        because="near the village",
    )
    # `where_is_it` has no return-value readback of its own (`body.py`'s
    # `drain_where_is_it` speaks it later) -- `[]` here is the dispatch
    # succeeding, not a degrade (contrast the previous test's single
    # "Which one" line).
    assert lines == []
    assert console.where_is_it_requested is True
    assert console.where_is_it_slots == {"referent": True}


def test_r1_brain_command_signal_survives_an_unrelated_command_same_poll() -> None:
    """R1 regression: `where_is_it`'s one-shot signal, set by a brain
    command dispatch in `drain_brain`, must not be wiped by an unrelated
    command dispatched later in the *same* poll (`_poll_transcripts`,
    which in the real loop runs after `drain_brain`) -- its consumer,
    `body.py`'s `drain_where_is_it`, does not run until the *next*
    poll's own earlier step."""
    store = _store_with_one_contact()
    contact_id = store.contacts[0].id
    brain_client = _ScriptedBrainClient()
    tool_runner = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(summary="x", handles=(contact_id,))
        }
    )
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = tool_runner
    install_rules(console)

    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    _dispatch_command_final(
        console, brain_client, utterance_id, "where_is_it", contact_id
    )

    assert console.where_is_it_requested is True
    assert console.where_is_it_slots == {"referent": True}

    # An unrelated command dispatched later in the same poll (standing in
    # for a transcript's own `_poll_transcripts` dispatch) must not wipe
    # the signal before `body.py`'s `drain_where_is_it` ever sees it.
    console.handle_command("report_all", now_sim=1.0)

    assert console.where_is_it_requested is True
    assert console.where_is_it_slots == {"referent": True}


def test_header_refs_offered_without_a_tool_call() -> None:
    """Header refs: a contact already in `_referent_memory`'s short window
    ("recently mentioned") is offered from the *first* round, with no tool
    call needed. A single header-offered contact (this test's shape) is
    not pushed into `candidate_sets`, so no `because` is demanded of it --
    the bare-pronoun trust `CrewConsole._start_brain_turn`'s own docstring
    describes. See `test_header_ref_ambiguity_without_because_becomes_
    which_one`/`test_header_ref_ambiguity_with_because_dispatches` below
    for the >=2-candidate header shape, which is pushed and does demand
    evidence."""
    store = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store.contacts]
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console._referent_memory.record(
        [Mention(kind="contact", id=ids[0], t_sim=0.0)], 0.0
    )

    install_rules(console)
    console.handle_line("Petrovich, where is it?", now_sim=0.5)
    assert len(brain_client.payloads) == 1
    payload = brain_client.payloads[0]
    utterance_id = payload.utterance_id

    header = payload.situational_header
    recent = header.get("recent_contacts")
    assert isinstance(recent, list)
    assert [entry["id"] for entry in recent] == [ids[0]]
    # "No raw x/z" -- the header's own recent-contact summaries never carry
    # a raw coordinate, even though the contact has a real position in the
    # store.
    serialised = json.dumps(header)
    assert '"x"' not in serialised
    assert '"z"' not in serialised

    # No tool call needed -- the header already offered it.
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, "where_is_it", ids[0]
    )
    assert lines == []
    assert console.where_is_it_requested is True


def _store_with_two_far_apart_differently_classed_contacts() -> ContactStore:
    """Like `_store_with_two_far_apart_contacts`, but one T-72 and one
    BMP -- so `tools.describe_contact`'s own summary text (what
    `CrewConsole._header_contact_refs` offers) differs between them, the
    same shape the `A4_which_ones_the_bmp` acceptance case uses."""
    store = ContactStore()
    t72 = _observation("OBS_1", "T-72")
    bmp = Observation(
        id="OBS_2",
        contact_id=None,
        t_sim=0.0,
        t_wall=0.0,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw="BMP",
        bearing_deg=180.0,
        range_m=5000.0,
        ownship_at_observation=_ownship(),
        derived_world_position=DerivedWorldPosition(
            x=-5000.0, z=0.0, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
    )
    store.ingest([t72, bmp], now_sim=0.0)
    assert len(store.contacts) == 2
    return store


def test_header_ref_ambiguity_without_because_becomes_which_one() -> None:
    """A header offering two or more recently-mentioned contacts is pushed
    into `turn.candidate_sets`, so the ambiguity-evidence rule applies to
    a header-seeded final exactly as it does to a tool-returned one. A
    final naming one of the two header contacts with no `because`
    degrades to "which one?" over the survivors."""
    store = _store_with_two_far_apart_differently_classed_contacts()
    ids = [contact.id for contact in store.contacts]
    bmp_id = next(c.id for c in store.contacts if c.classification.value == "BMP")
    other_id = next(i for i in ids if i != bmp_id)
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console._referent_memory.record(
        [
            Mention(kind="contact", id=other_id, t_sim=0.0),
            Mention(kind="contact", id=bmp_id, t_sim=0.0),
        ],
        0.0,
    )

    console.handle_line("Petrovich, which one's the BMP?", now_sim=0.5)
    assert len(brain_client.payloads) == 1
    utterance_id = brain_client.payloads[0].utterance_id

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=0.5,
            form="contacts",
            refs=(bmp_id,),
            because=None,
        )
    )
    lines = console.drain_brain(now_sim=1.0)
    assert len(lines) == 1
    assert lines[0].startswith("Which one -- ")


def test_header_ref_ambiguity_with_because_dispatches() -> None:
    """The same two header-offered contacts, but `because` is the
    pilot's own word from the transcript ("BMP") that appears in the
    chosen contact's own summary and in no other header contact's --
    the answer validates and is spoken, not degraded."""
    store = _store_with_two_far_apart_differently_classed_contacts()
    ids = [contact.id for contact in store.contacts]
    bmp_id = next(c.id for c in store.contacts if c.classification.value == "BMP")
    other_id = next(i for i in ids if i != bmp_id)
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console._referent_memory.record(
        [
            Mention(kind="contact", id=other_id, t_sim=0.0),
            Mention(kind="contact", id=bmp_id, t_sim=0.0),
        ],
        0.0,
    )

    console.handle_line("Petrovich, which one's the BMP?", now_sim=0.5)
    assert len(brain_client.payloads) == 1
    utterance_id = brain_client.payloads[0].utterance_id

    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="answer",
            t_sim=0.5,
            form="contacts",
            refs=(bmp_id,),
            because="BMP",
        )
    )
    lines = console.drain_brain(now_sim=1.0)
    assert len(lines) == 1
    assert not lines[0].startswith("Which one -- ")
    assert "BMP" in lines[0]


# ---------------------------------------------------------------------------
# The real registered `find_contact`/`get_contacts` `BrainTool`s
# (`belief.tool_api._find_contact_adapter`/`_list_contacts_adapter`) must
# enrich only the `BRAIN_TOOL_LIST_CAP` contacts they display, not every
# admitted contact before discarding the enrichment past the cap.
# ---------------------------------------------------------------------------


def _store_with_n_contacts(n: int, classification_raw: str = "T-72") -> ContactStore:
    """`n` contacts, each ingested in its own poll at a distinct `t_sim`
    (unambiguous most-recent-first order) and a bearing/range far enough
    apart (100 km steps) that the spatial gate can never fold two of them
    together -- confirmed by the assertion below rather than assumed."""
    store = ContactStore()
    for i in range(n):
        store.ingest(
            [
                Observation(
                    id=f"OBS_{i}",
                    contact_id=None,
                    t_sim=float(i),
                    t_wall=float(i),
                    source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
                    classification_raw=classification_raw,
                    bearing_deg=float((i * 73) % 360),
                    range_m=10_000.0 + i * 100_000.0,
                    ownship_at_observation=_ownship(),
                    derived_world_position=DerivedWorldPosition(
                        x=99999.0,
                        z=99999.0,
                        confidence=0.9,
                        method="bearing_range_terrain",
                    ),
                    provenance="test_fixture",
                )
            ],
            now_sim=float(i),
        )
    assert len(store.contacts) == n
    return store


def _counting_enrichment_context(
    monkeypatch: pytest.MonkeyPatch, calls: dict[str, int]
) -> EnrichmentContext:
    def _counting_describe_position(
        conn: object, theatre: str, x: float, z: float
    ) -> _FakeDescription:
        calls["n"] += 1
        return _FakeDescription()

    monkeypatch.setattr(
        enrichment_module, "describe_position", _counting_describe_position
    )
    monkeypatch.setattr(
        enrichment_module,
        "project_terrain_aware",
        lambda conn, theatre, observer, bearing, rng, *, max_iterations: observer,
    )
    monkeypatch.setattr(
        enrichment_module,
        "divides_between",
        lambda conn, theatre, observer, target: 0,
    )
    return EnrichmentContext(
        conn=sqlite3.connect(":memory:"), theatre="Syria", ownship=_ownship()
    )


def test_find_contact_adapter_caps_enrichment_before_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real registered `BrainTool` (`belief.tool_api.
    _find_contact_adapter`), not just `belief.tools.find_contact`
    directly: enriches only `BRAIN_TOOL_LIST_CAP` of 50 matching contacts,
    and the "and N more" note still reflects the full 50, counted before
    either call truncates."""
    calls = {"n": 0}
    enrichment = _counting_enrichment_context(monkeypatch, calls)
    store = _store_with_n_contacts(50)
    ctx = ToolContext(
        store=store, enrichment=enrichment, memory=MissionMemory(), now_sim=49.0
    )

    observation = BRAIN_TOOLS_BY_NAME["find_contact"].invoke(ctx, {"text": "T-72"})

    assert calls["n"] == BRAIN_TOOL_LIST_CAP
    assert len(observation.handles) == BRAIN_TOOL_LIST_CAP
    assert observation.summary.endswith(f"and {50 - BRAIN_TOOL_LIST_CAP} more")


def test_list_contacts_adapter_caps_enrichment_before_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Same fix, through `belief.tool_api._list_contacts_adapter`
    (`get_contacts`, no filter)."""
    calls = {"n": 0}
    enrichment = _counting_enrichment_context(monkeypatch, calls)
    store = _store_with_n_contacts(50)
    ctx = ToolContext(
        store=store, enrichment=enrichment, memory=MissionMemory(), now_sim=49.0
    )

    observation = BRAIN_TOOLS_BY_NAME["get_contacts"].invoke(ctx, {})

    assert calls["n"] == BRAIN_TOOL_LIST_CAP
    assert len(observation.handles) == BRAIN_TOOL_LIST_CAP
    assert observation.summary.endswith(f"and {50 - BRAIN_TOOL_LIST_CAP} more")


def test_brain_tool_results_and_which_one_use_callout_words() -> None:
    """D6 (sortie 2026-11-16): the brain is shown, and the pilot hears,
    callout words -- never `OP_*` codes, certainty words or seconds --
    and a contact not seen now is "seen earlier" (user 2026-12-22)."""
    store = ContactStore()
    store.ingest([_observation("OBS_1", "OP_LRSAM")], now_sim=0.0)
    ctx = ToolContext(
        store=store, enrichment=None, memory=MissionMemory(), now_sim=120.0
    )
    observation = BRAIN_TOOLS_BY_NAME["get_contacts"].invoke(ctx, {})
    assert "OP_" not in observation.summary
    assert "ago" not in observation.summary
    assert "SAM" in observation.summary
    assert "seen earlier" in observation.summary

    store2 = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store2.contacts]
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store2, brain_client=brain_client)
    console.run_brain_tool = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary="two",
                handles=tuple(ids),
                candidate_texts={ids[0]: "OP_X one", ids[1]: "OP_X two"},
            )
        }
    )
    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    brain_client.queue(
        BrainReply(utterance_id=utterance_id, kind="ask", t_sim=1.0, refs=tuple(ids))
    )
    lines = console.drain_brain(now_sim=1.0)
    assert len(lines) == 1
    assert lines[0].startswith("Which one -- ")
    assert "OP_" not in lines[0]


def test_two_where_parameters_are_unable_no_answer() -> None:
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=_store_with_one_contact(), brain_client=brain_client)
    install_rules(console)
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console,
        brain_client,
        utterance_id,
        "report",
        None,
        slots={"clock": 2, "relative": "left"},
    )
    assert lines == ["Unable, no answer."]


# ---------------------------------------------------------------------------
# Referent rules (review P1): `mark_target`/`where_is_it` read descriptor and
# clock only beside a referent, else they act on the attack target. The brain
# must name the contact by `target`; a bare filter is refused.
# ---------------------------------------------------------------------------


def _referent_rule_console() -> tuple[
    CrewConsole,
    _ScriptedBrainClient,
    list[tuple[str, dict[str, int | str] | None]],
    str,
    str,
]:
    """Real shipped rules, an attack target on one contact and a second,
    unrelated contact; rule dispatch recorded, then run for real."""
    store = _store_with_two_far_apart_contacts()
    attack_id, other_id = store.contacts[0].id, store.contacts[1].id
    tasks = TaskStore()
    assert attack_target_task(store, tasks, attack_id, 0.0) is not None
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client, tasks=tasks)
    install_rules(console)
    real_runner = console.rule_runner
    dispatched: list[tuple[str, dict[str, int | str] | None]] = []

    def recording_runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        dispatched.append((token, None if slots is None else dict(slots)))
        assert real_runner is not None
        return real_runner(token, slots)

    console.rule_runner = recording_runner  # type: ignore[assignment]
    return console, brain_client, dispatched, attack_id, other_id


@pytest.mark.parametrize("token", ["mark_target", "where_is_it"])
@pytest.mark.parametrize("slots", [{"clock": 2}, {"descriptor": "tank"}])
def test_referent_rule_with_a_bare_filter_is_refused(
    token: str, slots: dict[str, object]
) -> None:
    console, brain_client, dispatched, _, _ = _referent_rule_console()
    utterance_id = _start_turn(console, brain_client)
    lines = _dispatch_command_final(
        console, brain_client, utterance_id, token, None, slots=slots
    )
    assert lines == ["Unable, no answer."]
    assert dispatched == []
    assert console.where_is_it_requested is False


@pytest.mark.parametrize("token", ["mark_target", "where_is_it"])
def test_referent_rule_with_a_target_resolves_that_contact(token: str) -> None:
    console, brain_client, dispatched, attack_id, other_id = _referent_rule_console()
    console.run_brain_tool = _ScriptedToolRunner(
        observations={"find_contact": ToolObservation(summary="x", handles=(other_id,))}
    )
    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    _dispatch_command_final(console, brain_client, utterance_id, token, other_id)
    assert dispatched == [(token, {"referent": True})]
    resolved, _ = console._resolve_referent_target(1.0, descriptor=None, clock=None)
    assert resolved == other_id != attack_id


def test_bare_mark_target_keeps_the_attack_target_meaning() -> None:
    console, brain_client, dispatched, _, _ = _referent_rule_console()
    utterance_id = _start_turn(console, brain_client)
    _dispatch_command_final(console, brain_client, utterance_id, "mark_target", None)
    assert dispatched == [("mark_target", None)]  # as voice "mark target"


# --- plan D8/D9: `say` finals ------------------------------------------------


def _say_turn(
    more: int = 0,
) -> tuple[CrewConsole, _ScriptedBrainClient, str, list[str]]:
    """A turn whose one `get_threats` call showed two contacts and a
    briefed area, code-ordered, leaving `more` out."""
    store = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store.contacts]
    shown = (ids[1], "BRIEFED_0", ids[0])
    brain_client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=brain_client)
    console.run_brain_tool = _ScriptedToolRunner(
        observations={
            "get_threats": ToolObservation(
                summary="threats, most dangerous first: ...",
                handles=shown,
                complete_list=shown,
                more=more,
            )
        }
    )
    words = {
        ids[0]: "T-72, 12 o'clock, close",
        ids[1]: "T-72, 6 o'clock, far",
        "BRIEFED_0": "enemy area, 3 o'clock, 8 km, briefed, not seen",
    }
    console.render_brain_ref = lambda ref, now_sim: words.get(ref)
    utterance_id = _start_turn(console, brain_client)
    brain_client.queue(
        BrainReply(
            utterance_id=utterance_id,
            kind="tool_call",
            t_sim=0.0,
            tool="get_threats",
            args={},
        )
    )
    assert console.drain_brain(now_sim=1.0) == []
    return console, brain_client, utterance_id, list(shown)


#: The code's own rendering of `_say_turn`'s list (plan D9).
_LIST_LINES = [
    "T-72, 6 o'clock, far.",
    "Enemy area, 3 o'clock, 8 km, briefed, not seen.",
    "T-72, 12 o'clock, close.",
]


def _say(
    console: CrewConsole, client: _ScriptedBrainClient, uid: str, text: str
) -> list[str]:
    client.queue(BrainReply(utterance_id=uid, kind="say", t_sim=1.0, text=text))
    # "Stand by" (spoken at 2 s) holds the channel; the answer follows it.
    lines = console.drain_brain(now_sim=2.0)
    return lines + console.drain_pending_positional_replies(now_sim=30.0)


def test_say_renders_each_ref_and_code_adds_the_rest_count() -> None:
    console, client, uid, (a, area, b) = _say_turn(more=2)
    lines = _say(console, client, uid, f"worst is [{a}], then [{area}] and [{b}]")
    assert lines == [
        "Worst is T-72, 6 o'clock, far.",
        "Then enemy area, 3 o'clock, 8 km, briefed, not seen.",
        "And T-72, 12 o'clock, close. And 2 more.",
    ]
    assert {m.id for m in console._referent_memory.recent(2.0)} == {a, b}


@pytest.mark.parametrize("order", ["omit", "reorder"])
def test_say_that_drops_or_reorders_a_list_speaks_the_list(order: str) -> None:
    console, client, uid, (a, area, b) = _say_turn()
    text = f"[{a}] and [{b}]" if order == "omit" else f"[{b}], [{a}], [{area}]"
    lines = _say(console, client, uid, text)
    assert lines == _LIST_LINES


@pytest.mark.parametrize(
    "glue",
    [
        "[{a}] at 2 o'clock",
        "[{a}], three km",
        "[{a}] on the left",
        "[{a}] is closest",
        "[{a}] heading north",
        "[{a}] [UNCLOSED",
        "enemy [{a}]",
        "[{a}] is hostile",
        "friendly [{a}]",
        "[{a}], one of ours",
    ],
)
def test_say_with_position_words_of_its_own_is_refused(glue: str) -> None:
    console, client, uid, (a, _, _) = _say_turn()
    lines = _say(console, client, uid, glue.format(a=a))
    assert lines == ["Unable, don't know."]


def _add_between_list(
    console: CrewConsole,
    client: _ScriptedBrainClient,
    uid: str,
    shown: tuple[str, ...],
) -> None:
    """`_say_turn`'s turn also calls `get_between` (the selected target,
    `WP_3`), which lists `shown`."""
    runner = console.run_brain_tool
    assert isinstance(runner, _ScriptedToolRunner)
    runner.observations["get_between"] = ToolObservation(
        summary="between us and WP_3, nearest first: ...",
        handles=(*shown, "WP_3"),
        complete_list=shown,
    )
    client.queue(
        BrainReply(
            utterance_id=uid, kind="tool_call", t_sim=0.0, tool="get_between", args={}
        )
    )
    assert console.drain_brain(now_sim=1.0) == []
    words = console.render_brain_ref
    assert words is not None
    console.render_brain_ref = lambda ref, now_sim: (
        "waypoint 3, heading 090, 5 km" if ref == "WP_3" else words(ref, now_sim)
    )


def test_say_naming_a_whole_list_stands_when_another_list_shares_an_item() -> None:
    """A contact both a threat and between us and the target: a `say`
    naming the between list whole answers with it, not with the threats
    list it only partly names, and without the threats list's count."""
    console, client, uid, (_, _, b) = _say_turn(more=2)
    _add_between_list(console, client, uid, (b,))
    lines = _say(console, client, uid, f"between us and [WP_3]: [{b}]")
    assert lines == [
        "Between us and waypoint 3, heading 090, 5 km.",
        "T-72, 12 o'clock, close.",
    ]


def test_say_naming_part_of_every_list_speaks_the_latest_list() -> None:
    console, client, uid, (a, _, b) = _say_turn()
    _add_between_list(console, client, uid, (b, a))
    lines = _say(console, client, uid, f"[{a}]")
    assert lines == ["T-72, 12 o'clock, close.", "T-72, 6 o'clock, far."]


def test_say_may_name_a_type_with_digits() -> None:
    console, client, uid, (a, area, b) = _say_turn()
    lines = _say(console, client, uid, f"T-72s: [{a}], [{area}], [{b}]")
    assert lines[0] == "T-72s: T-72, 6 o'clock, far."


def test_say_with_an_unoffered_ref_is_refused() -> None:
    console, client, uid, _ = _say_turn()
    assert _say(console, client, uid, "[CONTACT_99] is moving") == [
        "Unable, don't know."
    ]


def test_say_names_a_lost_contact_honestly() -> None:
    console, client, uid, (a, area, b) = _say_turn()
    console.render_brain_ref = lambda ref, now_sim: None
    lines = _say(console, client, uid, f"[{a}], [{area}], [{b}]")
    assert lines == ["A contact now lost.", "Not known now.", "A contact now lost."]


def test_say_naming_one_of_several_candidates_asks_which() -> None:
    """D3: a `say` has no evidence words, so picking one of several
    `find_contact` candidates becomes "which one?"."""
    store = _store_with_two_far_apart_contacts()
    ids = [contact.id for contact in store.contacts]
    client = _ScriptedBrainClient()
    console = CrewConsole(store=store, brain_client=client)
    console.run_brain_tool = _ScriptedToolRunner(
        observations={
            "find_contact": ToolObservation(
                summary="two",
                handles=tuple(ids),
                candidate_texts={ids[0]: "T-72, north", ids[1]: "T-72, south"},
            )
        }
    )
    uid = _start_turn(console, client)
    client.queue(
        BrainReply(
            utterance_id=uid,
            kind="tool_call",
            t_sim=0.0,
            tool="find_contact",
            args={"text": "t-72"},
        )
    )
    console.drain_brain(now_sim=1.0)
    lines = _say(console, client, uid, f"there, [{ids[0]}]")
    assert len(lines) == 1 and "which" in lines[0].lower()


def test_contacts_answer_naming_a_briefed_area_is_spoken_as_a_say() -> None:
    console, client, uid, (a, area, b) = _say_turn()
    client.queue(
        BrainReply(
            utterance_id=uid,
            kind="answer",
            t_sim=1.0,
            form="contacts",
            refs=(a, area, b),
        )
    )
    console.drain_brain(now_sim=2.0)
    assert console.drain_pending_positional_replies(now_sim=30.0) == _LIST_LINES


# --- plan D12: an urgent callout cuts a `say` ---------------------------------


class _PushedSpeech:
    """Records each pushed line with its playback id."""

    def __init__(self) -> None:
        self.pushed: list[tuple[str, str | None]] = []

    def push_speech(
        self, text: str, urgent: bool, correlation_id: str | None = None
    ) -> None:
        self.pushed.append((text, correlation_id))

    def stop(self) -> None:
        pass


def _voiced_say_turn() -> tuple[
    CrewConsole,
    _ScriptedBrainClient,
    str,
    _PushedSpeech,
    AudioEventInbox,
    dict[str, str],
]:
    console, client, uid, (a, area, b) = _say_turn()
    speech = _PushedSpeech()
    inbox = AudioEventInbox()
    console.speech_client = speech  # type: ignore[assignment]
    console.audio_events = inbox
    words = {
        a: "T-72, 6 o'clock, far",
        area: "enemy area, 3 o'clock, 8 km, briefed, not seen",
        b: "T-72, 12 o'clock, close",
    }
    console.render_brain_ref = lambda ref, now_sim: words.get(ref)
    lines = _say(console, client, uid, f"[{a}], [{area}], [{b}]")
    assert lines == _LIST_LINES
    return console, client, uid, speech, inbox, words


def _end(inbox: AudioEventInbox, correlation_id: str | None, outcome: str) -> None:
    assert correlation_id is not None
    reason = {"finished": "played", "interrupted": "cut", "dropped": "preempted"}
    inbox.put(PlaybackEvent(correlation_id, outcome, reason[outcome], time.monotonic()))


def test_say_cut_by_an_urgent_callout_resumes_from_the_unheard_part() -> None:
    console, _, _, speech, inbox, words = _voiced_say_turn()
    first, second, third = (cid for _, cid in speech.pushed[-3:])
    _end(inbox, first, "finished")
    _end(inbox, second, "interrupted")
    _end(inbox, third, "dropped")
    # The last contact moved while the urgent callout played: re-rendered.
    words[list(words)[-1]] = "T-72, 1 o'clock, close"
    console.drain_speech_results(now_sim=40.0)
    resumed = [_LIST_LINES[1], "T-72, 1 o'clock, close."]
    assert console.drain_pending_positional_replies(now_sim=60.0) == resumed
    assert [text for text, _ in speech.pushed[-2:]] == resumed


def test_say_heard_in_full_is_not_repeated() -> None:
    console, _, _, speech, inbox, _ = _voiced_say_turn()
    for _, cid in speech.pushed[-3:]:
        _end(inbox, cid, "finished")
    console.drain_speech_results(now_sim=40.0)
    assert console.drain_pending_positional_replies(now_sim=60.0) == []


def test_a_new_question_drops_the_cut_remainder() -> None:
    console, _, _, speech, inbox, _ = _voiced_say_turn()
    _end(inbox, speech.pushed[-1][1], "interrupted")
    console.drain_speech_results(now_sim=40.0)
    console.handle_line("Petrovich, where's the T-72?", now_sim=41.0)
    assert console.drain_pending_positional_replies(now_sim=60.0) == []


def test_say_again_repeats_every_part() -> None:
    console, _, _, _, _, _ = _voiced_say_turn()
    assert console.last_message is not None
    assert console.last_message.lines == _LIST_LINES


def test_split_say_keeps_words_with_their_ref() -> None:
    assert split_say("worst is [A_1], then [B_2] and [C_3], hurry") == [
        "worst is [A_1]",
        ", then [B_2]",
        " and [C_3], hurry",
    ]
    assert split_say("negative") == ["negative"]
