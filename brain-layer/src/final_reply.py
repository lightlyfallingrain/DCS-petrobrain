"""The closed `FINAL ...` grammar -- the measured form
(`brain-layer/research/2026-11-12-tool-call-form.md` conclusion 1: native
`/api/chat` `tools` for the *call*, but every final reply stays this one
closed text line in `content`). `ToolLoopDecider` (`decider.py`) and
`tools/stage0_tool_call_probe.py` share this one parser, so the decider
runs the exact parser the probe was measured against, with no hand-synced
second copy.

**Pure parsing, no I/O, never raises.** Anything that is not cleanly one
of the four `FINAL ...` shapes is `ParsedLine(kind="malformed")` -- the
same "unparseable degrades, never invents" posture `decider.py`'s own
`_parse_discriminate_reply`/`_parse_classify_reply` have."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_FINAL_COMMAND_RE = re.compile(
    r"^\s*FINAL\s+command\s+(\w+)\s+(\{.*\})\s*$", re.IGNORECASE | re.DOTALL
)
#: `BECAUSE "<words>"` is optional and trailing -- D3's ambiguity-evidence
#: rule (`plans/brain-tool-calls/plan.md`) needs it only when `refs`/
#: `target` names one survivor out of a multi-candidate set this turn;
#: the overwhelming common case (a single candidate, or no candidates at
#: all) never needs it, so it is not threaded through the JSON blob the
#: `command` line already carries `target`/other slots in -- quoted the
#: same way `brain-layer/src/decider.py`'s own `PICK ... BECAUSE` is, for
#: one shared `_unquote`-style strip (`parse_final_text` below).
#: The ref list is a JSON list, or the bracketed handles the model also
#: writes in a `say` (`[CONTACT_2] [BRIEFED_0]`) -- `_refs`.
_FINAL_ANSWER_RE = re.compile(
    r'^\s*FINAL\s+answer\s+(\w+)\s+((?:\[[^\]]*\]\s*)+?)(?:\s*BECAUSE\s+"([^"]*)")?\s*$',
    re.IGNORECASE | re.DOTALL,
)
_FINAL_ASK_RE = re.compile(
    r"^\s*FINAL\s+ask\s+((?:\[[^\]]*\]\s*)+)$", re.IGNORECASE | re.DOTALL
)


def _refs(text: str) -> list[str] | None:
    """A JSON list of refs, else bare bracketed handles; `None` if neither."""
    try:
        refs = json.loads(text)
    except json.JSONDecodeError:
        handles = re.findall(r"\[([A-Za-z]+_[A-Za-z0-9_]+)\]", text)
        return handles if handles and len(handles) == text.count("[") else None
    if not isinstance(refs, list):
        return None
    return [str(ref) for ref in refs]


_FINAL_UNABLE_RE = re.compile(r"^\s*FINAL\s+unable\s+(\w+)\s*$", re.IGNORECASE)
#: Plan D8: free words with `[REF]` markers; body validates and renders.
_FINAL_SAY_RE = re.compile(r'^\s*FINAL\s+say\s+"(.*)"\s*$', re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class ParsedLine:
    """The parsed shape of one model reply line. `kind` is one of
    `"final_command"`, `"final_answer"`, `"final_ask"`, `"final_unable"`,
    `"malformed"` for anything `parse_final_text` itself produces. A bare
    tool call (Ollama's native `tool_calls`) is not this module's
    concern -- `decider.ToolLoopDecider` reads that straight off
    `ollama_client.ChatResult`, as the probe's own
    `_interpret_native_result` does.

    `tool`/`args` exist only for `tools/stage0_tool_call_probe.py`'s own
    *grammar*-form `"call"` kind (`CALL <tool> <json>>`, the measured and
    rejected alternative) -- `parse_final_text` never sets either, and
    `final_to_dict` never reads them."""

    kind: str
    tool: str | None = None
    args: dict[str, Any] | None = None
    token: str | None = None
    slots: dict[str, Any] | None = None
    form: str | None = None
    refs: list[str] | None = None
    reason: str | None = None
    #: D3's ambiguity-evidence words -- `"final_answer"`'s own optional
    #: trailing `BECAUSE "..."`, or `"final_command"`'s `slots["because"]`
    #: (popped out by `final_to_dict`, same as `slots["target"]`).
    because: str | None = None
    #: `"final_say"`'s words, `[REF]` markers included.
    text: str | None = None


def parse_final_text(text: str) -> ParsedLine:
    """The four `FINAL ...` shapes, exactly as measured -- used for a
    native reply's `content` (which must never itself contain a tool call;
    the model has the native `tools` field for that)."""
    stripped = text.strip()
    match = _FINAL_COMMAND_RE.match(stripped)
    if match:
        token, slots_json = match.groups()
        try:
            slots = json.loads(slots_json)
        except json.JSONDecodeError:
            return ParsedLine(kind="malformed")
        if not isinstance(slots, dict):
            return ParsedLine(kind="malformed")
        return ParsedLine(kind="final_command", token=token, slots=slots)
    match = _FINAL_ANSWER_RE.match(stripped)
    if match:
        form, refs_text, because = match.groups()
        refs = _refs(refs_text.strip())
        if refs is None:
            return ParsedLine(kind="malformed")
        return ParsedLine(kind="final_answer", form=form, refs=refs, because=because)
    match = _FINAL_ASK_RE.match(stripped)
    if match:
        refs = _refs(match.group(1).strip())
        if refs is None:
            return ParsedLine(kind="malformed")
        return ParsedLine(kind="final_ask", refs=refs)
    match = _FINAL_UNABLE_RE.match(stripped)
    if match:
        return ParsedLine(kind="final_unable", reason=match.group(1))
    match = _FINAL_SAY_RE.match(stripped)
    if match:
        return ParsedLine(kind="final_say", text=match.group(1).strip())
    return ParsedLine(kind="malformed")


def final_to_dict(parsed: ParsedLine) -> dict[str, Any] | None:
    """`ParsedLine` -> the wire dict shape `belief.escalation.BrainReply`
    decodes (`kind` plus that kind's own fields) -- `None` for anything
    that is not one of the four final shapes (a `"malformed"` line, or a
    bare tool call, which this function is never called for)."""
    if parsed.kind == "final_command":
        # `target`/`because` are dedicated `belief.escalation.BrainReply`
        # fields, not ordinary slots -- popped out here so `slots` holds
        # only whatever else the model tried to fill
        # (`belief.brain_reply._validate_turn_command` rejects a non-empty
        # one).
        slots = dict(parsed.slots or {})
        target = slots.pop("target", None)
        because = slots.pop("because", None)
        return {
            "kind": "command",
            "token": parsed.token,
            "slots": slots,
            "target": target,
            "because": because,
        }
    if parsed.kind == "final_answer":
        return {
            "kind": "answer",
            "form": parsed.form,
            "refs": parsed.refs or [],
            "because": parsed.because,
        }
    if parsed.kind == "final_ask":
        return {"kind": "ask", "refs": parsed.refs or []}
    if parsed.kind == "final_unable":
        return {"kind": "unable", "reason": parsed.reason}
    if parsed.kind == "final_say":
        return {"kind": "say", "text": parsed.text}
    return None


__all__ = ["ParsedLine", "final_to_dict", "parse_final_text"]
