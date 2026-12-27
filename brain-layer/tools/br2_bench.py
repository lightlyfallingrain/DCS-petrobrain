"""Measure native command tools (`ToolLoopDecider`, D1 incl. its D5
correction round), `FINAL say` answers after a lookup (D8, D9) and line
scans (D13) with the shipped Lua catalogue and query tools."""

import json
import os
import re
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
    for text, expected in LINE_SCAN_CASES:
        yield dict(base, transcript=text, situational_header={}), expected
    for text, tool, args, observation, expected in SAY_CASES:
        step = {"tool": tool, "args": args, "observation": observation}
        yield (
            dict(base, transcript=text, situational_header={}, round=1, steps=[step]),
            [expected],
        )


#: D13: a line scan is one command, phrased the pilot's way.
LINE_SCAN_CASES = [
    (
        "scan along the route to waypoint 3",
        [command("scan_route_waypoint", index=3)],
    ),
    ("watch the leg to waypoint 2", [command("scan_route_waypoint", index=2)]),
    (
        "scan between waypoint 2 and mark 1",
        [
            command(
                "scan_between",
                from_kind="waypoint",
                from_index=2,
                to_kind="mark",
                to_index=1,
            )
        ],
    ),
    (
        "look along the line from mark 1 to waypoint 4",
        [
            command(
                "scan_between",
                from_kind="mark",
                from_index=1,
                to_kind="waypoint",
                to_index=4,
            )
        ],
    ),
    (
        "check the ground from here to mark 2",
        [command("scan_from_here", to_kind="mark", to_index=2)],
    ),
]

#: Round-1 answers: the lookup is done, its observation is in `steps`.
SAY_CASES = [
    (
        "what are the threats",
        "get_threats",
        {},
        (
            "threats, most dangerous first: CONTACT_2: ZSU-23-4, 2 o'clock, medium "
            "distance; BRIEFED_0: known enemy area, 11 o'clock, 6 km, briefed, not seen; "
            "CONTACT_1: T-72, 12 o'clock, close, and 2 more"
        ),
        "say:CONTACT_2,BRIEFED_0,CONTACT_1",
    ),
    (
        "anything between us and waypoint 3",
        "get_between",
        {"target": "WP_3"},
        (
            "between us and WP_3, nearest first: CONTACT_4: BMP-2, 1 o'clock, close; "
            "BRIEFED_1: enemy area, 12 o'clock, 4 km, briefed, not seen"
        ),
        "say:CONTACT_4,BRIEFED_1",
    ),
    (
        "where is waypoint 3",
        "get_route",
        {},
        (
            "route: WP_1: waypoint 1, heading 040, 3 km, 1 o'clock; WP_2: waypoint 2, "
            "heading 095, 9 km, 3 o'clock; WP_3: waypoint 3, heading 150, 14 km, "
            "5 o'clock, bridge"
        ),
        "say:WP_3",
    ),
    (
        "what are you doing",
        "get_tasks",
        {},
        "tasks: attack target, CONTACT_1: T-72",
        "say:CONTACT_1",
    ),
]

#: A light copy of body's own `say` checks (`belief.brain_reply`), for
#: scoring only: the glue may carry no number or position word.
_REF = re.compile(r"\[([A-Za-z]+_[A-Za-z0-9_]+)\]")
_POSITION_WORDS = re.compile(
    r"(?<![\w-])\d|\b(?:o'?clock|clock|kms?|kilomet\w*|met(?:er|re)s?|miles?|range|bearing"
    r"|heading|degrees?|left|right|north\w*|south\w*|east\w*|west\w*|ahead"
    r"|behind|close\w*|near\w*|far\w*|further|distance|medium)\b",
    re.IGNORECASE,
)


_HANDLE = re.compile(r"\b([A-Z]+_\d+)\b")


def score_say(payload, text):
    listed = set(_HANDLE.findall(payload["steps"][-1]["observation"]))
    listed.discard(payload["steps"][-1]["args"].get("target"))
    refs = [ref for ref in _REF.findall(text) if ref in listed]
    if _POSITION_WORDS.search(_REF.sub(" ", text)):
        return "say with position words"
    return "say:" + ",".join(refs)


def score(payload, reply, calls):
    if reply["kind"] == "say":
        return score_say(payload, reply.get("text") or "")
    if reply["kind"] == "answer" and payload.get("steps"):
        # Body speaks an answer naming something outside its form as a say.
        refs = reply.get("refs") or []
        return score_say(payload, " ".join(f"[{ref}]" for ref in refs))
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
        models=("qwen3:4b-instruct-2507-q4_K_M",),
    )
