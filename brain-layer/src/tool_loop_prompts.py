"""The `ToolLoopDecider` prompt (`decider.py`) -- `plans/brain-tool-calls/
plan.md` D1, built from `brain-layer/research/2026-11-12-tool-call-form.md`'s
own measured prompt (its prompt text, command notes and three worked
examples), adapted to the wire shapes body-layer actually sends
(`belief.tool_api.BRAIN_TOOL_SPECS`'s `{name, params: [{name, kind,
required, choices, lo, hi, max_len}]}`) rather than the probe's own local
fixture dataclasses. Commands are native `cmd_<rule>` tools (D1), each
built from body's catalogue entry.

**Byte-stable prefix (R3).** `build_system_prompt` and `native_tools`
depend only on `tools`/`commands`, both fixed for the whole process (`tools` is
`belief.tool_api.BRAIN_TOOL_SPECS`, `commands` is the brain catalogue,
`belief.brain_commands.BrainCatalogue.to_wire`, fixed until the rules are
reloaded) -- so it is byte-stable across every round of every turn, as the
research note measured. Only `build_user_message`'s own steps block grows between
rounds."""

from __future__ import annotations

import json
import re
from typing import Any

_KIND_TO_JSON_TYPE: dict[str, str] = {
    "str": "string",
    "int": "integer",
    "bool": "boolean",
    "enum": "string",
    "contact_ref": "string",
    "place_ref": "string",
    "memory_ref": "string",
    "ref": "string",
}

#: The probe's closed grammar (`tools/stage0_tool_call_probe.py`'s
#: `_FINAL_GRAMMAR_BLOCK`) without its `FINAL command` line: a command is
#: a native `cmd_<rule>` tool call (plan D1), never a text line.
_FINAL_GRAMMAR_BLOCK = """When you have what you need, finish with ONE line, exactly one of:
FINAL answer <form> <json list of refs> [BECAUSE "<words>"]  -- form is one of: our_position (no refs), memory (mark refs), contacts (contact refs, at most 3), nothing_seen (no refs). Add BECAUSE "<words>" only when form is contacts with exactly one ref and more than one candidate fit -- quote the words the pilot said (or a tool told you) that pick this one over the others.
FINAL ask <json list of refs>                -- two or more candidates fit and nothing the pilot said tells them apart
FINAL unable <reason>                        -- reason is one of: FIXED_COMMAND_ONLY (the pilot orders an action that has no cmd_ tool, e.g. fire, launch, arm, fence in, fly), NO_PLACE (pilot named a place no tool knows), CANNOT_ANSWER (a question no tool covers)

Rules:
- The header below lists only what has already been offered this turn. It is EMPTY at the start of most turns. An empty header never means "nothing out there": if the pilot asks about something the header does not contain, call a tool first. That is how you find out.
- Every ref you name must be one offered to you this turn, in the header or in a tool's observation. Never invent a ref, a position, a bearing or a range.
- Do not reply FINAL unable just because the header is empty. Reply FINAL unable only for the reasons above.
- Never repeat a call already listed under "So far this turn": its observation is there, use it."""

_SYSTEM_PROMPT_HEAD = """You are Petrovich, the weapons officer in a Mi-24P attack helicopter, replying to your pilot who just spoke to you directly. You know only what the tools tell you this turn -- never invent a contact, a place, a position, a bearing, a range or a quantity that no tool gave you. Tools are how you look things up; use them before answering.

Reply with EXACTLY ONE line, nothing else, no explanation, no markdown, no thinking out loud. To look something up, call one of your tools -- do not write it out as text."""

#: Measured with the native prototype (`plans/brain-tool-calls/
#: implementation.md`); `tools/br2_bench.py` re-measures it.
_COMMANDS_SENTENCE = """To carry out a pilot command, call the matching cmd_ tool directly using only the parameters requested. A command tool ends the turn. Other tools are lookups. For an action without a matching cmd_ tool reply FINAL unable FIXED_COMMAND_ONLY."""

_NO_COMMANDS_SENTENCE = (
    "You have no commands yet -- answer with FINAL answer/ask/unable only."
)

#: Native command tools are `cmd_<rule id>`, so a rule id never collides
#: with a query tool's name.
COMMAND_TOOL_PREFIX = "cmd_"

#: Catalogue param `type` -> JSON schema type (`belief.brain_commands.
#: BrainParam.to_wire`).
_PARAM_TYPE_TO_JSON_TYPE: dict[str, str] = {"int": "integer", "word": "string"}


def tool_to_json_schema(tool: dict[str, Any]) -> dict[str, Any]:
    """One `belief.tool_api.BRAIN_TOOL_SPECS` entry -> Ollama's native
    `/api/chat` `tools` entry shape (OpenAI-style function calling)."""
    properties: dict[str, Any] = {}
    required: list[str] = []
    for param in tool.get("params", []):
        prop: dict[str, Any] = {"type": _KIND_TO_JSON_TYPE.get(param["kind"], "string")}
        choices = param.get("choices")
        if choices:
            prop["enum"] = list(choices)
        properties[param["name"]] = prop
        if param.get("required"):
            required.append(param["name"])
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", tool["name"]),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def _example(command: dict[str, Any]) -> str:
    """The rule's first speech pattern with `<name:type>` shortened to
    `<name>` -- a hint at what the command does, never matched."""
    example = str(command.get("example") or "")
    return re.sub(r"<(\w+):[^>]+>", r"<\1>", example)


def command_to_json_schema(command: dict[str, Any]) -> dict[str, Any]:
    """One catalogue entry (`{"rule", "params", "target", "example"}`,
    `belief.brain_commands.BrainCatalogue.to_wire`) -> a native
    `cmd_<rule>` tool. Values and bounds come from body's catalogue; body
    re-validates every call (plan D5)."""
    properties: dict[str, Any] = {}
    required: list[str] = []
    for param in command.get("params") or []:
        if not isinstance(param, dict):
            continue
        prop: dict[str, Any] = {
            "type": _PARAM_TYPE_TO_JSON_TYPE.get(str(param.get("type")), "string"),
            "description": str(param.get("meaning") or param.get("name")),
        }
        for key, dest in (("min", "minimum"), ("max", "maximum"), ("choices", "enum")):
            if key in param:
                prop[dest] = param[key]
        properties[str(param.get("name"))] = prop
        if param.get("required"):
            required.append(str(param.get("name")))
    if command.get("target"):
        properties["target"] = {
            "type": "string",
            "description": "Offered contact ref. With a target give no descriptor or clock",
        }
        properties["because"] = {
            "type": "string",
            "description": "Quoted evidence only when choosing among multiple contacts",
        }
    return {
        "type": "function",
        "function": {
            "name": f"{COMMAND_TOOL_PREFIX}{command.get('rule')}",
            "description": _example(command),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def native_tools(
    tools: tuple[dict[str, Any], ...], commands: tuple[dict[str, Any], ...]
) -> list[dict[str, Any]]:
    """Query tools, then one `cmd_<rule>` tool per offered command. Stable
    for the same inputs (R3)."""
    return [tool_to_json_schema(tool) for tool in tools] + [
        command_to_json_schema(command) for command in commands
    ]


def build_system_prompt(commands: tuple[dict[str, Any], ...]) -> str:
    """Byte-stable across every round of every turn (R3) -- nothing
    turn-specific belongs in here; see module docstring."""
    sentence = _COMMANDS_SENTENCE if commands else _NO_COMMANDS_SENTENCE
    return f"{_SYSTEM_PROMPT_HEAD}\n\n{sentence}\n\n{_FINAL_GRAMMAR_BLOCK}"


def _render_header(header: dict[str, Any]) -> str:
    """The situational line (`contact_counts`/`estimated_units`/
    `our_position`, `belief.escalation._situational_header`) stays plain
    scene-setting prose -- none of it is an offered ref.
    `recent_contacts` (D4's "header refs") is different: each `{"id",
    "summary"}` pair *is* an offered ref -- this is what lets "Petrovich,
    where is it?"/"which one's the BMP?" answer without a tool call, so
    each one is listed by its own handle, as a tool observation's own
    candidates are (`_render_steps` below)."""
    counts = header.get("contact_counts")
    units = header.get("estimated_units")
    lines = [
        f"(Situation: {counts} contact(s), at least {units} unit(s) believed present.)"
    ]
    recent = header.get("recent_contacts")
    if isinstance(recent, list) and recent:
        lines.append("Recently mentioned, already offered to you:")
        for entry in recent:
            if isinstance(entry, dict):
                lines.append(f"- {entry.get('id')}: {entry.get('summary')}")
    return "\n".join(lines)


def _render_steps(steps: tuple[dict[str, Any], ...]) -> str:
    if not steps:
        return ""
    lines = ["", "So far this turn:"]
    for index, step in enumerate(steps, start=1):
        lines.append(f"{index}. CALL {step['tool']} {json.dumps(step['args'])}")
        lines.append(f"   OBSERVATION {json.dumps(step['observation'])}")
    return "\n".join(lines)


def build_user_message(
    transcript: str, header: dict[str, Any], steps: tuple[dict[str, Any], ...]
) -> str:
    """The per-round user message: the transcript and header are
    byte-stable across a turn's own rounds; only the steps block grows."""
    return (
        f'Pilot said: "{transcript}"\n\n{_render_header(header)}{_render_steps(steps)}'
    )


__all__ = [
    "COMMAND_TOOL_PREFIX",
    "build_system_prompt",
    "build_user_message",
    "command_to_json_schema",
    "native_tools",
    "tool_to_json_schema",
]
