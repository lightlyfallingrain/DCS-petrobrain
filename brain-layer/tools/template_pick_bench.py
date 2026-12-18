"""`[[BL-B174]]` stage 2 gate (testing aid): run step-4 pick requests through
the real model and report the pick and wall latency per clip.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

Input is JSON Lines, one `{"transcript": str, "candidates": [{"id", "line"},
...]}` per clip -- what audio-adapter puts on the poll row
(`template_pick.to_wire`). Produce it from `audio-adapter/` with
`command_matcher.match_transcript(text, rules).pick_candidates` over the
clips to test (module independence: this tool does not import
audio-adapter). Then, from `brain-layer/`:

    PYTHONPATH=src .venv/bin/python tools/template_pick_bench.py picks.jsonl \\
        [--model qwen3:4b-instruct-2507-q4_K_M] [--runs 1]

The first call is reported separately (cold model load).
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from ollama_client import OllamaClient
from template_pick import PICK_TIMEOUT_S, TemplatePicker


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--model", default="qwen3:4b-instruct-2507-q4_K_M")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()

    picker = TemplatePicker(
        model=args.model,
        ollama_client=OllamaClient(
            base_url=args.ollama_url, timeout_s=PICK_TIMEOUT_S * 5
        ),
    )
    cases = [json.loads(line) for line in args.cases.read_text().splitlines() if line]
    warm: list[float] = []
    first = True
    for case in cases:
        lines = {c["id"]: c["line"] for c in case["candidates"]}
        for _ in range(args.runs):
            start = time.perf_counter()
            reply = picker.decide({"mode": "template_pick", **case})
            elapsed = time.perf_counter() - start
            if first:
                print(f"(cold) {elapsed:.2f} s")
                first = False
            else:
                warm.append(elapsed)
            choice = reply["choice"]
            print(
                f"{elapsed:5.2f} s  {case['transcript']!r:45} -> "
                f"{lines.get(choice, 'NONE') if choice else 'NONE'}"
            )
    if warm:
        ordered = sorted(warm)
        p90 = ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]
        print(
            f"warm n={len(warm)} median {statistics.median(warm):.2f} s "
            f"p90 {p90:.2f} s max {max(warm):.2f} s"
        )


if __name__ == "__main__":
    main()
