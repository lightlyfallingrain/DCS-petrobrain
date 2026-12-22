"""The `ToolLoopDecider` prompt (`decider.py`) -- `plans/brain-tool-calls/
plan.md` D1, built from `brain-layer/research/2026-11-12-tool-call-form.md`'s
own measured prompt (its prompt text, command notes and three worked
examples), adapted to the wire shapes body-layer actually sends
(`belief.tool_api.BRAIN_TOOL_SPECS`'s `{name, params: [{name, kind,
required, choices, lo, hi, max_len}]}`) rather than the probe's own local
fixture dataclasses.

**Byte-stable prefix (R3).** `build_system_prompt` depends only on
`tools`/`commands`, both fixed for the whole process (`tools` is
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
}

#: Same closed grammar the probe measured (`tools/stage0_tool_call_probe.py`'s
#: `_FINAL_GRAMMAR_BLOCK`), word for word except for the `command` line's
#: slot-schema wording. The `FINAL command ...` form itself is listed here,
#: since it is part of the closed grammar regardless of whether any
#: command happens to be offered; `_command_block` below is only the
#: per-command roster plus the one worked-example sentence that needs
#: `commands` to be non-empty to make sense.
_FINAL_GRAMMAR_BLOCK = """When you have what you need, finish with ONE line, exactly one of:
FINAL answer <form> <json list of refs> [BECAUSE "<words>"]  -- form is one of: our_position (no refs), memory (mark refs), contacts (contact refs, at most 3), nothing_seen (no refs). Add BECAUSE "<words>" only when form is contacts with exactly one ref and more than one candidate fit -- quote the words the pilot said (or a tool told you) that pick this one over the others.
FINAL ask <json list of refs>                -- two or more candidates fit and nothing the pilot said tells them apart
FINAL command <token> <json object>          -- run one of the commands listed below, and no other action. The object holds that command's parameters by name, only the ones listed for it, with allowed values. For a command marked "target", the object may instead hold "target" (a contact ref you already resolved) and, only when that ref came from two or more candidates, "because": "<words>" the same way answer's BECAUSE works; a target replaces descriptor and clock.
FINAL unable <reason>                        -- reason is one of: NO_PLACE (pilot named a place no tool knows), CANNOT_ANSWER (no tool covers the question), FIXED_COMMAND_ONLY (the pilot wants an action that is not one of the commands listed below)

Rules:
- The header below lists only what has already been offered this turn. It is EMPTY at the start of most turns. An empty header never means "nothing out there": if the pilot asks about something the header does not contain, call a tool first. That is how you find out.
- Every ref you name must be one offered to you this turn, in the header or in a tool's observation. Never invent a ref, a position, a bearing or a range.
- Do not reply FINAL unable just because the header is empty. Reply FINAL unable only for the reasons above.
- Never repeat a call already listed under "So far this turn": its observation is there, use it."""

_SYSTEM_PROMPT_HEAD = """You are Petrovich, the weapons officer in a Mi-24P attack helicopter, replying to your pilot who just spoke to you directly. You know only what the tools tell you this turn -- never invent a contact, a place, a position, a bearing, a range or a quantity that no tool gave you. Tools are how you look things up; use them before answering.

Reply with EXACTLY ONE line, nothing else, no explanation, no markdown, no thinking out loud. To look something up, call one of your tools -- do not write it out as text."""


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


def _render_param(param: dict[str, Any]) -> str:
    name = str(param.get("name"))
    choices = param.get("choices")
    if isinstance(choices, list) and choices:
        values = "|".join(str(choice) for choice in choices)
    else:
        values = f"{param.get('min')}-{param.get('max')}"
    meaning = param.get("meaning")
    required = " required" if param.get("required") else ""
    return f'"{name}": {values}{required}' + (f" ({meaning})" if meaning else "")


def _example(command: dict[str, Any]) -> str:
    """The rule's first speech pattern with `<name:type>` shortened to
    `<name>` -- a hint at what the command does, never matched."""
    example = str(command.get("example") or "")
    return re.sub(r"<(\w+):[^>]+>", r"<\1>", example)


def _family_key(command: dict[str, Any]) -> str | None:
    """Commands with no parameters and no target that share an id prefix
    (`scan_clock_8`, `scan_clock_9`, ...) render as one line."""
    if command.get("params") or command.get("target"):
        return None
    rule = str(command.get("rule"))
    head, _, tail = rule.rpartition("_")
    return head if head and tail else None


def _command_block(commands: tuple[dict[str, Any], ...]) -> str:
    """Command notes rendered from body's catalogue (`{"rule", "params",
    "target", "example"}` per entry), so the two cannot drift."""
    if not commands:
        return (
            "\n\nYou have no commands yet -- answer with FINAL answer/ask/unable only."
        )
    families: dict[str, list[dict[str, Any]]] = {}
    for command in commands:
        key = _family_key(command)
        if key is not None:
            families.setdefault(key, []).append(command)
    grouped = {key for key, members in families.items() if len(members) >= 3}
    lines: list[str] = []
    done: set[str] = set()
    for command in commands:
        key = _family_key(command)
        if key in grouped:
            if key in done:
                continue
            done.add(key)
            members = families[key]
            suffixes = "|".join(str(m["rule"]).rpartition("_")[2] for m in members)
            lines.append(f'- {key}_{{{suffixes}}} -- e.g. "{_example(members[0])}"')
            continue
        params = command.get("params") or []
        parts = [_render_param(p) for p in params if isinstance(p, dict)]
        if command.get("target"):
            parts.append('"target": <contact ref>')
        shape = (
            f"{command['rule']} {{{', '.join(parts)}}}"
            if parts
            else str(command["rule"])
        )
        lines.append(f'- {shape} -- e.g. "{_example(command)}"')
    return (
        "\n\nCommands you may issue as a FINAL command, and no others -- a request for "
        "any other action is FINAL unable FIXED_COMMAND_ONLY:\n" + "\n".join(lines)
    )


def build_system_prompt(
    tools: tuple[dict[str, Any], ...], commands: tuple[dict[str, Any], ...]
) -> str:
    """Byte-stable across every round of every turn (R3) -- nothing
    turn-specific belongs in here; see module docstring."""
    return f"{_SYSTEM_PROMPT_HEAD}{_command_block(commands)}\n\n{_FINAL_GRAMMAR_BLOCK}"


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
    "build_system_prompt",
    "build_user_message",
    "tool_to_json_schema",
]
