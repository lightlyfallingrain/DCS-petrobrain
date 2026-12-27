"""Measure the speech fallback on frozen audio-adapter match_transcript shortlists.
The fixture uses the shipped rules at 762ecf87. Each row lists accepted lines.
"""

import json
from pathlib import Path

from ollama_compare import run

from template_pick import PICK_TIMEOUT_S, TemplatePicker, _normalise


def cases():
    for line in Path(__file__).with_name("speech_cases.jsonl").read_text().splitlines():
        row = json.loads(line)
        candidates = [{"id": f"c{i}", "line": s} for i, s in enumerate(row["lines"], 1)]
        yield (
            {
                "transcript": row["transcript"],
                "candidates": candidates,
                "mode": "template_pick",
            },
            row["expected"],
        )


def score(payload, reply, calls):
    if reply["choice"] is None:
        first = next((s for s in calls[-1]["raw"].splitlines() if s.strip()), "")
        return "NONE" if _normalise(first) == "none" else "INVALID"
    return next(c["line"] for c in payload["candidates"] if c["id"] == reply["choice"])


if __name__ == "__main__":
    run(
        __doc__,
        list(cases()),
        lambda name, meter, ctx: TemplatePicker(name, meter),
        score,
        None,
        1.5,
        PICK_TIMEOUT_S,
    )
