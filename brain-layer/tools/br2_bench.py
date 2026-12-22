"""Measure Stage 1 native command tools (`ToolLoopDecider`, D1 incl. its D5
correction round) with the shipped Lua catalogue and query tools."""

import json
import os
import subprocess
import sys
from pathlib import Path

from ollama_compare import run

from decider import TOOL_LOOP_NUM_CTX, TOOL_LOOP_TIMEOUT_S, ToolLoopDecider


def catalogue():
    body = Path(__file__).resolve().parents[2] / "body-layer"
    python = (
        body
        / ".venv"
        / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    )
    code = """
import json
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.tool_api import BRAIN_TOOL_SPECS
from shipped_rules import install_rules
console=CrewConsole(store=ContactStore())
install_rules(console)
print(json.dumps(dict(commands=console.brain_catalogue.to_wire(),tools=BRAIN_TOOL_SPECS)))
"""
    paths = ["src", "tests", "../world-model/src", "../dcs-coords/src"]
    return json.loads(
        subprocess.check_output(
            [python, "-c", code],
            cwd=body,
            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)},
        )
    )


def command(token, **slots):
    return token + " " + json.dumps(slots, sort_keys=True)


def cases():
    base = catalogue()
    for text, expected in [
        ("scan left", command("scan_left")),
        ("report left", command("report", relative="left")),
        ("scan waypoint 3", command("scan_waypoint", index=3)),
        ("follow it", command("follow", target="C1")),
        ("launch a missile", "FIXED_COMMAND_ONLY"),
        ("cancel scan", command("cancel_scan")),
        ("report bearing 270", command("report_bearing_deg", bearing_degrees=270)),
        ("mark here", command("mark_here")),
        ("scan waypoint 7 radius 500", command("scan_waypoint", index=7, radius=500)),
        ("fence in", "FIXED_COMMAND_ONLY"),
        ("scan right", command("scan_right")),
        ("report trucks", command("report", descriptor="truck")),
    ]:
        header = (
            {"recent_contacts": [{"id": "C1", "summary": "truck left"}]}
            if text == "follow it"
            else {}
        )
        yield dict(base, transcript=text, situational_header=header), [expected]


def score(payload, reply, calls):
    if reply["kind"] == "command":
        slots = dict(reply["slots"])
        for k in ("target", "because"):
            if reply.get(k) is not None:
                slots[k] = reply[k]
        return command(reply["token"], **slots)
    return reply.get("reason", reply["kind"])


if __name__ == "__main__":
    run(
        __doc__,
        list(cases()),
        lambda name, meter, ctx: ToolLoopDecider(name, meter, ctx),
        score,
        TOOL_LOOP_NUM_CTX,
        TOOL_LOOP_TIMEOUT_S,
        TOOL_LOOP_TIMEOUT_S,
    )
