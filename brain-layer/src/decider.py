"""The `Decider` protocol and its implementations (`plans/brain-layer/plan.md`)
-- the thing that turns one escalation payload into one reply from the
closed vocabulary D5/D10/D11 define: `PICK <id> BECAUSE <words>`, `ASK`,
`CONFIRM <token>`, or `UNABLE <reason>`. `StubDecider` never calls Ollama;
`OllamaDecider` and `ToolLoopDecider` do, behind this same protocol.

**Wire shape, not prose.** Unlike the plan's D5/D10 discussion of a model's
raw one-line text answer, `Decider.decide` returns an already-structured
dict (`{"kind": "pick"|"ask"|"confirm"|"unable", ...}`) -- the "one line
drawn from a closed vocabulary" constraint is about what a *model* is
allowed to produce internally (`OllamaDecider`'s prompt/parse step, D10's
validator), not about the wire format between this process and
body-layer. `StubDecider` is plain code with nothing to parse, so it
builds the structured reply directly; `server.py` serialises whatever a
`Decider` returns straight onto `GET /replies/poll`.

**`structural_unable_reason` is deliberately its own function, not a
branch inside `StubDecider`.** D11: two of the three `UNABLE` reasons are
"decided structurally by code rather than by any decider... [it] usually
can[, n]either needs asking" -- i.e. this is a fact read off the payload,
not a judgement call, so it belongs in a shared helper both `StubDecider`
and `OllamaDecider` call *before* reaching for any model-specific logic."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from command_check import command_error
from final_reply import final_to_dict, parse_final_text
from ollama_client import (
    SHARED_NUM_CTX,
    WARM_UP_TIMEOUT_S,
    ChatResult,
    OllamaClient,
    OllamaRequestError,
)
from prompts import render_classify_prompt, render_discriminate_prompt
from tool_loop_prompts import (
    COMMAND_TOOL_PREFIX,
    build_system_prompt,
    build_user_message,
    native_tools,
    step_messages,
)

#: D11's closed set, minus `NO_LINE_OF_SIGHT` -- that reason needs a real
#: world-model LOS call this module has no access to (the payload crossing
#: the wire is plain JSON, no world-model connection), so it is not
#: structurally derivable here (see plan D11's own table).
_NO_SUCH_COMMAND = "NO_SUCH_COMMAND"
_NO_MATCH = "NO_MATCH"


def structural_unable_reason(payload: dict[str, Any]) -> str | None:
    """Whichever of D11's two structural `UNABLE` reasons `payload` already
    proves, or `None` when neither applies and genuine judgement (a real
    `PICK`/`ASK`/`CONFIRM` decision) remains.

    `payload["partial_parse"]` is `belief.utterance.PartialParse` carried
    across the wire (`belief.brain_client.BrainLayerClient`'s own
    serialisation) -- `matched_intent is None` means no verb in body's
    deterministic grammar matched at all (`NO_SUCH_COMMAND`);
    a matched intent with zero `referenced_contact_candidates` means the
    command needs a referent and none was found (`NO_MATCH`). One or more
    candidates is the genuine-judgement case (`ASK`/`PICK`), left to the
    caller."""
    parse = payload.get("partial_parse") or {}
    if parse.get("matched_intent") is None:
        return _NO_SUCH_COMMAND
    candidates = parse.get("referenced_contact_candidates") or []
    if not candidates:
        return _NO_MATCH
    return None


class Decider(Protocol):
    """One escalation payload in, one structured reply dict out. No I/O
    contract implied -- `StubDecider` does none; `OllamaDecider` calls
    Ollama from inside this method."""

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class StubDecider:
    """A deterministic `Decider`, no model call at all. Proves the async
    round trip (D2/D3/D4/D8) end to end with **zero model risk**: every
    hard part of the design is provable at the REPL with Ollama not
    running.

    `delay_s` is a configurable artificial delay (8.0 reproduces the
    plan's own worked scenario) -- stands in for real inference latency so
    `job.py`'s newest-wins/staleness machinery and `crew_console.py`'s
    stand-by/D4 revalidation logic are exercised without any model
    dependency.

    `reply`, when set, is returned verbatim regardless of `payload` -- test
    control, for forcing a specific `PICK`/`ASK`/`CONFIRM`/`UNABLE` case
    (including `UNABLE <reason>` with each of the three closed reasons).
    When unset, the stub falls back to `structural_unable_reason` and then,
    absent a structural reason, a bare `ASK` naming every candidate the
    payload itself offered -- there is no free judgement in a stub, and
    `ASK` is the honest answer to "which one" when nothing distinguishes
    them (the same degrade-rather-than-guess posture D10 requires of a real
    decider)."""

    delay_s: float = 0.0
    reply: dict[str, Any] | None = None

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.delay_s > 0:
            time.sleep(self.delay_s)
        if self.reply is not None:
            return dict(self.reply)
        reason = structural_unable_reason(payload)
        if reason is not None:
            return {"kind": "unable", "reason": reason}
        return {"kind": "ask"}


#: `num_ctx`, set explicitly rather than inherited from Ollama's own 32k
#: default (D6: "the default costs 4.6GB of nothing" -- measured 2026-09-25,
#: dropping to `num_ctx=2048` takes the default model's resident footprint
#: from 7.5GB to 2.9GB). These prompts measure ~155 tokens; 2048 is
#: comfortable headroom, not a tight fit.
DEFAULT_NUM_CTX = 2048

#: Generous above the ~6-token closed-vocabulary answer D6 measured, to
#: leave room for a `BECAUSE <words>` clause quoting several words of the
#: transcript -- still small enough that a runaway generation (the
#: fabricated-justification failure mode D6 also measured, "qwen3 told to
#: 'think step by step' produced 575 tokens") is capped well short of
#: that, not merely discouraged by the prompt's own wording.
DEFAULT_NUM_PREDICT = 40

#: `PICK <id> BECAUSE <words>` -- id is whatever token immediately follows
#: "PICK" (no internal whitespace, matching how `partial_parse`'s
#: candidate ids are always built body-side); `<words>` is everything
#: after "BECAUSE", trimmed. Case-insensitive on the two keywords only,
#: never on the id or the quoted words themselves.
_PICK_BECAUSE_RE = re.compile(
    r"^\s*PICK\s+(\S+)\s+BECAUSE\s+(.+?)\s*$", re.IGNORECASE | re.DOTALL
)
_ASK_RE = re.compile(r"^\s*ASK\s*$", re.IGNORECASE)
_CONFIRM_RE = re.compile(r"^\s*CONFIRM\s+(\S+)\s*$", re.IGNORECASE)
_UNABLE_RE = re.compile(r"^\s*UNABLE\s*$", re.IGNORECASE)

#: Quote characters the model wraps its `BECAUSE` evidence in, stripped by
#: `_unquote` below. Straight and typographic pairs both appear -- a model
#: that has read prose produces the latter.
_QUOTE_PAIRS: tuple[tuple[str, str], ...] = (
    ('"', '"'),
    ("'", "'"),
    ("“", "”"),
    ("‘", "’"),
)


def _unquote(words: str) -> str:
    """Strip one matched pair of surrounding quotes from a `PICK ...
    BECAUSE <words>` reply's evidence.

    **Not cosmetic -- without this, no `PICK` can ever pass D10's
    verbatim-quote check, whatever the model says.**
    `prompts.DISCRIMINATE_PROMPT` renders the transcript as `Pilot said:
    "..."`, so the model mirrors that quoting and answers `PICK CONTACT_7
    BECAUSE "near Gemerek"`. `belief.brain_reply`'s first rule then tests
    whether the evidence appears verbatim in the transcript -- and the
    transcript contains `near Gemerek`, never `"near Gemerek"`. The quote
    characters alone reject it, independently of whether the model chose
    a genuinely discriminating word (reproduced against the installed
    code).

    Deliberately strips only *one matched pair*, and only when the string
    both starts and ends with it: evidence that legitimately contains a
    quote mid-string is left alone, and an unbalanced quote is left for
    D10 to reject rather than silently repaired here -- repairing it
    would be this parser guessing at intent, which is exactly what the
    "structural parse only" rule forbids."""
    stripped = words.strip()
    for opening, closing in _QUOTE_PAIRS:
        if (
            len(stripped) >= 2
            and stripped.startswith(opening)
            and stripped.endswith(closing)
        ):
            return stripped[1:-1].strip()
    return stripped


def _parse_discriminate_reply(raw: str) -> dict[str, Any]:
    """Parses a model's raw text answer to `prompts.DISCRIMINATE_PROMPT`
    into a structured reply dict. **Never raises and never invents a
    pick** -- anything that is not cleanly `PICK <id> BECAUSE <words>` or
    `ASK` degrades to `{"kind": "ask"}`, the same "unparseable is not the
    same as wrong, but it is never acted on directly" posture D10's
    validator applies to a semantically-invalid reply (this function only
    handles *syntactic* parsing; D10's own membership/verbatim-quote
    checks run body-side, on the structured dict this function
    produces). `because` is passed through `_unquote` -- see that
    function's own docstring for why this is required, not optional."""
    pick_match = _PICK_BECAUSE_RE.match(raw)
    if pick_match is not None:
        contact_id, because = pick_match.groups()
        return {"kind": "pick", "contact_id": contact_id, "because": _unquote(because)}
    if _ASK_RE.match(raw) is not None:
        return {"kind": "ask"}
    return {"kind": "ask"}


def _parse_classify_reply(raw: str) -> dict[str, Any]:
    """Parses a model's raw text answer to `prompts.CLASSIFY_PROMPT` into
    a structured reply dict. Anything that is not cleanly
    `CONFIRM <command>` or `UNABLE` -- including outright unparseable
    text -- degrades to `{"kind": "unable", "reason": _NO_SUCH_COMMAND}`,
    the honest default for a call only ever reached because code already
    found no verb match (module docstring)."""
    confirm_match = _CONFIRM_RE.match(raw)
    if confirm_match is not None:
        return {"kind": "confirm", "token": confirm_match.group(1)}
    return {"kind": "unable", "reason": _NO_SUCH_COMMAND}


@dataclass
class OllamaDecider:
    """The model-backed `Decider` -- calls a local Ollama daemon through
    `ollama_client.OllamaClient`, using D5's two prompt shapes
    (`prompts.py`). Reuses `structural_unable_reason` exactly as
    `StubDecider` does (module docstring), so the two code-decidable
    `UNABLE` reasons never touch the model:

    - `NO_MATCH` (matched intent, zero candidates) -- returned directly,
      no model call. D11: "an empty candidate list *is* `NO_MATCH`... it
      needs no asking."
    - `NO_SUCH_COMMAND` (no matched intent at all) -- routed to the
      **classify** prompt. This is the one case `structural_unable_reason`
      surfaces without fully resolving: D11's scope also wants "plausibly
      a command the deterministic grammar missed" to become `CONFIRM
      <token>` rather than an automatic refusal, and only a model can make
      that call.
    - Neither reason (one or more candidates offered) -- routed to the
      **discriminate** prompt (`PICK <id> BECAUSE <words>` or `ASK`).

    `model`/`num_ctx`/`num_predict` are all plain fields, never hardcoded
    constants -- D6: "the model is expected to be swapped... no model
    name is compiled into any logic." `__main__.py`'s `--brain-model` is
    this field's one caller."""

    model: str
    ollama_client: OllamaClient = field(default_factory=OllamaClient)
    num_ctx: int = DEFAULT_NUM_CTX
    num_predict: int = DEFAULT_NUM_PREDICT

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        reason = structural_unable_reason(payload)
        if reason == _NO_MATCH:
            return {"kind": "unable", "reason": reason}
        transcript = payload.get("transcript")
        transcript_text = transcript if isinstance(transcript, str) else ""
        if reason == _NO_SUCH_COMMAND:
            return self._classify(transcript_text)
        return self._discriminate(transcript_text, payload)

    def _classify(self, transcript: str) -> dict[str, Any]:
        raw = self.ollama_client.generate(
            model=self.model,
            prompt=render_classify_prompt(transcript),
            num_ctx=self.num_ctx,
            num_predict=self.num_predict,
        )
        return _parse_classify_reply(raw)

    def _discriminate(self, transcript: str, payload: dict[str, Any]) -> dict[str, Any]:
        parse = payload.get("partial_parse") or {}
        raw_candidates = parse.get("referenced_contact_candidates") or []
        candidates: list[tuple[str, str]] = [
            (str(candidate.get("id", "")), str(candidate.get("why", "")))
            for candidate in raw_candidates
            if isinstance(candidate, dict)
        ]
        raw = self.ollama_client.generate(
            model=self.model,
            prompt=render_discriminate_prompt(transcript, candidates),
            num_ctx=self.num_ctx,
            num_predict=self.num_predict,
        )
        return _parse_discriminate_reply(raw)


#: The tool loop's context length: the one shared Qwen value
#: (`ollama_client.SHARED_NUM_CTX`, plan D7). Native command tools put the
#: prompt at ~4,750 tokens; 4,096 failed every request.
TOOL_LOOP_NUM_CTX = SHARED_NUM_CTX

#: Conclusion 3 -- `BRAIN_MAX_TOOL_ROUNDS`' body-side default (plan D9).
#: brain-layer has no tuning loader, so this stays a plain literal.
TOOL_LOOP_MAX_ROUNDS = 4

#: Generous relative to a `FINAL ...` line's own length (~20-60 tokens
#: measured) -- large enough that a `BECAUSE`/slots clause is never cut
#: off mid-line, small enough that a runaway generation is still capped,
#: same reasoning as `DEFAULT_NUM_PREDICT` above but sized for this
#: prompt's longer closed vocabulary (four final forms, not one).
TOOL_LOOP_NUM_PREDICT = 120

#: Per-round network timeout for the tool loop's own `OllamaClient`
#: instance -- independent of `ollama_client.DEFAULT_TIMEOUT_S` (5.0s,
#: `OllamaDecider`'s two-call-per-decide budget) because a tool-loop turn
#: can run up to `TOOL_LOOP_MAX_ROUNDS + 1` rounds, each needing to fit
#: inside `server.py`'s own `DEFAULT_DECIDE_TIMEOUT_S` (12.0s) -- a
#: single round, not the whole turn, is what `decide()` is called for
#: (D1: each round is its own `POST /escalate`), so this is sized for one
#: round rather than the whole turn's budget. Plain literal (no tuning
#: loader here).
TOOL_LOOP_TIMEOUT_S = 5.0


#: What the take-off warm-up asks (plan D7): a representative turn, so the
#: model and the byte-stable prompt prefix are loaded. Its reply is discarded.
WARM_UP_TRANSCRIPT = "Petrovich, report left"


def _command_from_call(name: str, arguments: dict[str, object]) -> dict[str, Any]:
    """A `cmd_<rule>` call -> the wire `command` reply body already
    decodes (`belief.escalation.BrainReply`). `target`/`because` are
    their own fields; every other argument is a slot."""
    slots = dict(arguments)
    target = slots.pop("target", None)
    because = slots.pop("because", None)
    return {
        "kind": "command",
        "token": name[len(COMMAND_TOOL_PREFIX) :],
        "slots": slots,
        "target": target,
        "because": because,
    }


def _assistant_message(result: ChatResult) -> dict[str, Any]:
    """The model's own reply, echoed back for the correction round."""
    message: dict[str, Any] = {"role": "assistant", "content": result.content}
    if result.tool_calls:
        message["tool_calls"] = [
            {"function": {"name": call.name, "arguments": dict(call.arguments)}}
            for call in result.tool_calls
        ]
    return message


@dataclass
class ToolLoopDecider:
    """`plans/brain-tool-calls/plan.md` D1's `Decider` for `mode ==
    "addressed"` -- one `decide()` call is one round (brain-layer is
    stateless across rounds; body-layer's `steps`/`round` carry the
    turn's own history on the wire, re-sent every POST). Builds the
    system prompt and native tools once per call from `payload["tools"]`/
    `["commands"]` (byte-stable within a turn, R3) and the user message
    from `payload["transcript"]`/`["situational_header"]`/`["steps"]`,
    then calls Ollama's native `/api/chat` `tools`.

    Returns one of the wire shapes `belief.escalation.BrainReply`
    decodes: `{"kind": "tool_call", ...}` for a query tool, `{"kind":
    "command", ...}` for one `cmd_<rule>` call (D1: it ends the turn), or
    `final_reply.final_to_dict`'s dict from a `FINAL answer|ask|unable`
    line. **Never raises and never invents** -- Ollama unreachable or
    wedged degrades to `{"kind": "unable", "reason": "NO_BRAIN"}`;
    anything else malformed degrades to `{"kind": "ask"}`, which body
    answers from the candidates it actually holds.

    D5: an invalid command, more than one call, or a text `FINAL command`
    line gets one correction round; nothing is executed before it. What
    comes back goes to body unchecked here -- body re-validates."""

    model: str
    ollama_client: OllamaClient = field(default_factory=OllamaClient)
    num_ctx: int = TOOL_LOOP_NUM_CTX
    num_predict: int = TOOL_LOOP_NUM_PREDICT

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        tools, commands = _offered(payload)
        transcript = payload.get("transcript")
        transcript_text = transcript if isinstance(transcript, str) else ""
        header = payload.get("situational_header")
        header_dict = header if isinstance(header, dict) else {}
        steps_raw = payload.get("steps") or []
        steps = tuple(s for s in steps_raw if isinstance(s, dict))

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt(commands)},
            {
                "role": "user",
                "content": build_user_message(transcript_text, header_dict),
            },
            *step_messages(steps),
        ]
        schemas = native_tools(tools, commands)
        try:
            result = self._chat(messages, schemas)
        except OllamaRequestError:
            return {"kind": "unable", "reason": "NO_BRAIN"}
        reply, error = _interpret(result, commands)
        if error is None:
            return reply
        messages.append(_assistant_message(result))
        if result.tool_calls:
            messages.append(
                {
                    "role": "tool",
                    "tool_name": result.tool_calls[0].name,
                    "content": f"Not done: {error}. Nothing was carried out.",
                }
            )
        else:
            messages.append({"role": "user", "content": f"Not valid: {error}."})
        try:
            retry = self._chat(messages, schemas)
        except OllamaRequestError:
            return {"kind": "unable", "reason": "NO_BRAIN"}
        reply, _ = _interpret(retry, commands)
        return {"kind": "ask"} if reply.get("kind") == "invalid" else reply

    def warm_up(self, payload: dict[str, Any]) -> None:
        """One representative native-tool turn (plan D7), reply discarded:
        nothing reaches the reply queue, so no action can follow. Raises
        `OllamaRequestError`; the server logs it."""
        tools, commands = _offered(payload)
        self._chat(
            [
                {"role": "system", "content": build_system_prompt(commands)},
                {
                    "role": "user",
                    "content": build_user_message(WARM_UP_TRANSCRIPT, {}),
                },
            ],
            native_tools(tools, commands),
            timeout_s=WARM_UP_TIMEOUT_S,
        )

    def _chat(
        self,
        messages: list[dict[str, Any]],
        schemas: list[dict[str, Any]],
        timeout_s: float | None = None,
    ) -> ChatResult:
        client = (
            self.ollama_client
            if timeout_s is None
            else replace(self.ollama_client, timeout_s=timeout_s)
        )
        return client.chat(
            model=self.model,
            messages=messages,
            tools=schemas,
            num_ctx=self.num_ctx,
            num_predict=self.num_predict,
        )


def _offered(
    payload: dict[str, Any],
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    tools_raw = payload.get("tools") or []
    commands_raw = payload.get("commands") or []
    return (
        tuple(t for t in tools_raw if isinstance(t, dict)),
        tuple(c for c in commands_raw if isinstance(c, dict)),
    )


def _interpret(
    result: ChatResult, commands: tuple[dict[str, Any], ...]
) -> tuple[dict[str, Any], str | None]:
    """`(reply, error)`. `error` is set when the reply must not reach body
    as it stands (D5); `reply` is then `{"kind": "invalid"}`, or the
    checked command."""
    if len(result.tool_calls) > 1:
        return {"kind": "invalid"}, "call exactly one tool at a time"
    if result.tool_calls:
        call = result.tool_calls[0]
        if not call.name.startswith(COMMAND_TOOL_PREFIX):
            return {
                "kind": "tool_call",
                "tool": call.name,
                "args": dict(call.arguments),
            }, None
        command = _command_from_call(call.name, call.arguments)
        return command, command_error(command, commands)
    final = final_to_dict(parse_final_text(result.content))
    if final is None:
        return {"kind": "ask"}, None
    if final.get("kind") == "command":
        return {"kind": "invalid"}, "call the cmd_ tool instead of writing the command"
    return final, None
