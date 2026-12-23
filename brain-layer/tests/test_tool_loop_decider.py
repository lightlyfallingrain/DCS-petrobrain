"""Tests for `decider.ToolLoopDecider` -- `plans/brain-tool-calls/plan.md`
D1's `Decider` for `mode == "addressed"`. Reuses `test_ollama_
client.py`'s own fake Ollama HTTP server (`_FakeOllamaServer`) rather
than a live Ollama daemon -- same "a small fake HTTP server standing in
for Ollama" posture that module's docstring states, applied here to the
decider sitting one layer above `OllamaClient` instead of to the client
itself. One round in, one round out -- continuation round handling
(round 2+ carrying `steps`) is exercised the same way the real
`belief.crew_console` would drive it: by calling `decide()` again with a
payload whose `steps`/`round` have grown."""

from __future__ import annotations

from typing import Any

import pytest
from test_ollama_client import _FakeOllamaServer, fake_ollama  # noqa: F401 -- fixture

from decider import ToolLoopDecider
from final_reply import final_to_dict, parse_final_text
from ollama_client import SHARED_NUM_CTX, OllamaClient

_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "find_contact",
        "params": [{"name": "text", "kind": "str", "required": True, "max_len": 40}],
    },
)


def _payload(
    *,
    transcript: str = "Petrovich, where's the Shilka?",
    steps: tuple[dict[str, Any], ...] = (),
    round_: int = 0,
) -> dict[str, Any]:
    return {
        "utterance_id": "U1",
        "transcript": transcript,
        "t_sim": 0.0,
        "mode": "addressed",
        "round": round_,
        "steps": list(steps),
        "tools": list(_TOOLS),
        "commands": [],
        "situational_header": {"contact_counts": 0, "estimated_units": 0},
    }


def test_native_tool_call_reply_becomes_tool_call_dict(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """Ollama's native `tool_calls` field -> `{"kind": "tool_call", ...}`
    -- D1's measured form (`research/2026-11-12-tool-call-form.md`
    conclusion 1)."""
    fake_ollama.chat_message = {
        "content": "",
        "tool_calls": [
            {"function": {"name": "find_contact", "arguments": {"text": "shilka"}}}
        ],
    }
    decider = ToolLoopDecider(
        model="qwen3:4b-instruct-2507-q4_K_M",
        ollama_client=OllamaClient(base_url=fake_ollama.base_url),
    )
    result = decider.decide(_payload())
    assert result == {
        "kind": "tool_call",
        "tool": "find_contact",
        "args": {"text": "shilka"},
    }


def test_multiple_native_tool_calls_degrades_to_ask(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """D1: more than one call is rejected without executing any. The
    model gets one correction round; still several -> a bare `ask`, never
    acted on as if the first one were the only one."""
    fake_ollama.chat_message = {
        "content": "",
        "tool_calls": [
            {"function": {"name": "find_contact", "arguments": {"text": "shilka"}}},
            {"function": {"name": "find_contact", "arguments": {"text": "bmp"}}},
        ],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    assert decider.decide(_payload()) == {"kind": "ask"}
    assert len(fake_ollama.received) == 2
    messages = fake_ollama.received[1]["messages"]
    assert isinstance(messages, list)
    assert messages[-1]["role"] == "tool"
    assert "exactly one tool" in messages[-1]["content"]


def test_final_answer_line_becomes_answer_dict(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    fake_ollama.chat_message = {
        "content": 'FINAL answer contacts ["CONTACT_1"]',
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_payload(round_=1))
    # `final_reply.final_to_dict` adds an optional `because` alongside `form`/`refs` for D3's ambiguity-evidence rule
    # -- `None` here since this line carries no trailing `BECAUSE "..."`.
    assert result == {
        "kind": "answer",
        "form": "contacts",
        "refs": ["CONTACT_1"],
        "because": None,
    }


def test_final_say_line_becomes_say_dict(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """Plan D8: the words go to body as written; body validates them."""
    fake_ollama.chat_message = {
        "content": 'FINAL say "[CONTACT_1] first, then [AREA_0]"',
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    assert decider.decide(_payload(round_=1)) == {
        "kind": "say",
        "text": "[CONTACT_1] first, then [AREA_0]",
    }


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            'FINAL answer contacts [CONTACT_2] [BRIEFED_0] BECAUSE "x"',
            {"kind": "answer", "form": "contacts", "refs": ["CONTACT_2", "BRIEFED_0"]},
        ),
        (
            "FINAL ask [CONTACT_1] [CONTACT_2]",
            {"kind": "ask", "refs": ["CONTACT_1", "CONTACT_2"]},
        ),
        ("FINAL answer contacts [junk]", None),
    ],
)
def test_bracketed_handles_stand_in_for_a_json_ref_list(
    line: str, expected: dict[str, Any] | None
) -> None:
    """The model writes refs the way a `say` does; body validates them."""
    result = final_to_dict(parse_final_text(line))
    if expected is None:
        assert result is None
        return
    assert result is not None
    assert {key: result[key] for key in expected} == expected


def test_final_unable_line_becomes_unable_dict(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    fake_ollama.chat_message = {
        "content": "FINAL unable CANNOT_ANSWER",
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    assert decider.decide(_payload()) == {"kind": "unable", "reason": "CANNOT_ANSWER"}


def test_malformed_content_degrades_to_ask(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """Free text that is neither a tool call nor a `FINAL ...` line --
    unparseable degrades to `ask`, never invents a reply (`final_reply.
    parse_final_text`'s own posture)."""
    fake_ollama.chat_message = {
        "content": "I think it's near the village",
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    assert decider.decide(_payload()) == {"kind": "ask"}


def test_transport_failure_degrades_to_unable_no_brain() -> None:
    """D4's own wording for this exact case: "If brain-layer is up but
    Ollama is not, brain-layer replies `unable NO_BRAIN`." An
    unreachable Ollama (no server listening at all) is the simplest way
    to force `OllamaRequestError` without a live daemon."""
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url="http://127.0.0.1:1")
    )
    assert decider.decide(_payload()) == {"kind": "unable", "reason": "NO_BRAIN"}


def test_continuation_round_replays_earlier_calls_natively(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """Round 2 carries round 1's `(tool, args, observation)` step as the
    model's own native tool call and its `tool` result (D1: brain-layer is
    stateless across rounds, body resends the full record every POST).
    Checked by reading the actual request body the fake server received."""
    fake_ollama.chat_message = {
        "content": "FINAL unable CANNOT_ANSWER",
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    steps = (
        {
            "tool": "find_contact",
            "args": {"text": "shilka"},
            "observation": "no matching contacts",
        },
    )
    decider.decide(_payload(steps=steps, round_=1))

    assert len(fake_ollama.received) == 1
    messages = fake_ollama.received[0]["messages"]
    assert isinstance(messages, list)
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool"]
    assert messages[2]["tool_calls"] == [
        {"function": {"name": "find_contact", "arguments": {"text": "shilka"}}}
    ]
    assert messages[3] == {
        "role": "tool",
        "tool_name": "find_contact",
        "content": "no matching contacts",
    }
    assert "find_contact" not in messages[1]["content"]


def test_system_prompt_is_identical_across_rounds(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """R3: the system prompt (tools/commands block) must be byte-stable
    across a turn's rounds, so Ollama's own KV cache can be reused --
    only the user message's steps block should differ."""
    fake_ollama.chat_message = {
        "content": "FINAL unable CANNOT_ANSWER",
        "tool_calls": [],
    }
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    decider.decide(_payload(round_=0))
    decider.decide(
        _payload(
            round_=1,
            steps=(
                {"tool": "find_contact", "args": {"text": "x"}, "observation": "ok"},
            ),
        )
    )
    system_prompts = [
        next(m["content"] for m in req["messages"] if m["role"] == "system")
        for req in fake_ollama.received
    ]
    assert system_prompts[0] == system_prompts[1]


_SCAN_WAYPOINT = {
    "rule": "scan_waypoint",
    "params": [
        {
            "name": "index",
            "type": "int",
            "required": True,
            "meaning": "a whole number",
            "min": 0,
            "max": 9999,
        }
    ],
    "target": False,
    "example": "scan waypoint <index:quantity>",
}


def _command_payload() -> dict[str, Any]:
    payload = _payload(transcript="Petrovich, scan along the route to waypoint 3")
    payload["commands"] = [_SCAN_WAYPOINT, _FOLLOW]
    return payload


_FOLLOW = {
    "rule": "follow",
    "params": [],
    "target": True,
    "example": "follow <filters:follow_filters>",
}


def _call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": "",
        "tool_calls": [{"function": {"name": name, "arguments": arguments}}],
    }


def test_command_tools_are_offered_natively(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """D1: one `cmd_<rule>` tool per offered rule, beside the query tools,
    with body's bounds as JSON schema."""
    fake_ollama.chat_message = _call("cmd_scan_waypoint", {"index": 3})
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    decider.decide(_command_payload())
    tools = fake_ollama.received[0]["tools"]
    assert isinstance(tools, list)
    names = [t["function"]["name"] for t in tools]
    assert names == ["find_contact", "cmd_scan_waypoint", "cmd_follow"]
    index = tools[1]["function"]["parameters"]["properties"]["index"]
    assert index == {
        "type": "integer",
        "description": "a whole number",
        "minimum": 0,
        "maximum": 9999,
    }
    assert tools[1]["function"]["parameters"]["required"] == ["index"]
    assert "target" in tools[2]["function"]["parameters"]["properties"]


def test_valid_command_call_is_one_round(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    fake_ollama.chat_message = _call("cmd_scan_waypoint", {"index": 3})
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    assert result == {
        "kind": "command",
        "token": "scan_waypoint",
        "slots": {"index": 3},
        "target": None,
        "because": None,
    }
    assert len(fake_ollama.received) == 1


def test_command_target_and_because_are_their_own_fields(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    fake_ollama.chat_message = _call(
        "cmd_follow", {"target": "CONTACT_2", "because": "the left one"}
    )
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    assert result["token"] == "follow"
    assert result["slots"] == {}
    assert result["target"] == "CONTACT_2"
    assert result["because"] == "the left one"


def test_invalid_command_call_gets_one_correction_round(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """D5: the model hears why its call is not valid, as the call's tool
    result, and replies once more; nothing ran in between."""
    fake_ollama.chat_queue = [
        _call("cmd_scan_waypoint", {"waypoint": 3}),
        _call("cmd_scan_waypoint", {"index": 3}),
    ]
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    assert len(fake_ollama.received) == 2
    messages = fake_ollama.received[1]["messages"]
    assert isinstance(messages, list)
    assert messages[-2]["role"] == "assistant"
    assert messages[-2]["tool_calls"][0]["function"]["name"] == "cmd_scan_waypoint"
    assert messages[-1]["role"] == "tool"
    assert "no parameter 'waypoint'" in messages[-1]["content"]
    assert result["slots"] == {"index": 3}


def test_still_invalid_after_correction_goes_to_body(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """Body re-validates (D5); a second bad call is not retried again."""
    fake_ollama.chat_message = _call("cmd_scan_waypoint", {"waypoint": 3})
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    assert len(fake_ollama.received) == 2
    assert result["kind"] == "command"
    assert result["slots"] == {"waypoint": 3}


def test_text_command_line_is_corrected_to_a_tool_call(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    fake_ollama.chat_queue = [
        {"content": 'FINAL command scan_waypoint {"index": 3}', "tool_calls": []},
        _call("cmd_scan_waypoint", {"index": 3}),
    ]
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    messages = fake_ollama.received[1]["messages"]
    assert isinstance(messages, list)
    assert messages[-1]["role"] == "user"
    assert "cmd_ tool" in messages[-1]["content"]
    assert result["token"] == "scan_waypoint"


def test_unknown_command_tool_goes_to_body_unretried(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """A `cmd_` name body did not offer is body's to refuse ("Unable,
    fixed command only")."""
    fake_ollama.chat_message = _call("cmd_launch", {})
    decider = ToolLoopDecider(
        model="m", ollama_client=OllamaClient(base_url=fake_ollama.base_url)
    )
    result = decider.decide(_command_payload())
    assert result["token"] == "launch"
    assert len(fake_ollama.received) == 1


def test_warm_up_runs_a_representative_turn_and_returns_nothing(
    fake_ollama: _FakeOllamaServer,  # noqa: F811
) -> None:
    """D7: the warm-up sends the real system prompt and native tools with
    the shared context length and keep-alive; the reply is discarded."""
    fake_ollama.chat_message = _call("cmd_scan_waypoint", {"index": 3})
    decider = ToolLoopDecider(
        model="m",
        ollama_client=OllamaClient(base_url=fake_ollama.base_url, keep_alive="60m"),
    )
    payload = _command_payload()
    assert decider.warm_up(payload) is None
    decider.decide(payload)
    warm, real = fake_ollama.received
    assert warm["tools"] == real["tools"]
    assert warm["messages"][0] == real["messages"][0]  # type: ignore[index]
    assert warm["options"]["num_ctx"] == SHARED_NUM_CTX  # type: ignore[index]
    assert warm["keep_alive"] == "60m"
