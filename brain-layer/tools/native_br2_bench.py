"""BR-2 first response with native command and query tools. No actions run.

From brain-layer with PYTHONPATH=src, run
.venv/bin/python tools/native_br2_bench.py qwen3:4b-instruct-2507-q4_K_M --runs 3 --out native.jsonl
"""

from br2_bench import cases, score
from ollama_compare import run

from decider import TOOL_LOOP_NUM_PREDICT, TOOL_LOOP_TIMEOUT_S, ToolLoopDecider
from ollama_client import OllamaRequestError
from tool_loop_prompts import (
    _FINAL_GRAMMAR_BLOCK,
    _SYSTEM_PROMPT_HEAD,
    build_user_message,
    tool_to_json_schema,
)

SYSTEM = (
    _SYSTEM_PROMPT_HEAD
    + """

To carry out a pilot command, call the matching cmd_ tool directly using only the parameters requested. A command tool ends the turn. Other tools are lookups. For an action without a matching cmd_ tool reply FINAL unable FIXED_COMMAND_ONLY.

"""
    + "\n".join(
        line.replace("commands listed below", "cmd_ tools")
        for line in _FINAL_GRAMMAR_BLOCK.splitlines()
        if not line.startswith("FINAL command ")
    )
)


def schema(rule):
    props = {}
    required = []
    for p in rule["params"]:
        prop = {
            "type": {"int": "integer", "word": "string"}[p["type"]],
            "description": p["meaning"],
        }
        for key, dest in [("min", "minimum"), ("max", "maximum"), ("choices", "enum")]:
            if key in p:
                prop[dest] = p[key]
        props[p["name"]] = prop
        if p["required"]:
            required.append(p["name"])
    if rule["target"]:
        props["target"] = {
            "type": "string",
            "description": "Offered contact ref instead of descriptor and clock",
        }
        props["because"] = {
            "type": "string",
            "description": "Quoted evidence only when choosing among multiple contacts",
        }
    return {
        "type": "function",
        "function": {
            "name": "cmd_" + rule["rule"],
            "description": rule["example"],
            "parameters": {"type": "object", "properties": props, "required": required},
        },
    }


class Native(ToolLoopDecider):
    def decide(self, payload):
        tools = [tool_to_json_schema(t) for t in payload["tools"]]
        tools.extend(schema(c) for c in payload["commands"])
        user = build_user_message(
            payload["transcript"], payload["situational_header"], ()
        )
        try:
            result = self.ollama_client.chat(
                self.model,
                [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": user},
                ],
                tools,
                self.num_ctx,
                TOOL_LOOP_NUM_PREDICT,
            )
        except OllamaRequestError:
            return {"kind": "error"}
        if not result.tool_calls:
            if result.content.strip() == "FINAL unable FIXED_COMMAND_ONLY":
                return {"kind": "unable", "reason": "FIXED_COMMAND_ONLY"}
            return {"kind": "text", "content": result.content}
        if len(result.tool_calls) != 1:
            return {"kind": "multiple", "names": [c.name for c in result.tool_calls]}
        call = result.tool_calls[0]
        if call.name.startswith("cmd_"):
            return {
                "kind": "command",
                "token": call.name[4:],
                "slots": dict(call.arguments),
            }
        return {"kind": "tool_call", "tool": call.name, "args": dict(call.arguments)}


if __name__ == "__main__":
    run(
        __doc__,
        list(cases()),
        Native,
        score,
        8192,
        TOOL_LOOP_TIMEOUT_S,
        TOOL_LOOP_TIMEOUT_S,
    )
