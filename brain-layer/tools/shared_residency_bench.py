"""Alternate brain commands and speech picks on one shared Qwen residency
(plans/brain-tool-calls/plan.md D7) after the representative warm-up. DCS World
video game add-on; nothing here touches real hardware.

Wired as `brain_layer.__main__` wires them: one num_ctx and keep-alive for both.
Reports per-request latency, correctness, and whether Ollama kept one runner.

From brain-layer with PYTHONPATH=src, Ollama idle, run
.venv/bin/python tools/shared_residency_bench.py --pairs 12
"""

import argparse
import statistics
import time

import br2_bench
import speech_match_bench
from ollama_compare import api, loaded, unload

from decider import TOOL_LOOP_TIMEOUT_S, ToolLoopDecider
from ollama_client import SHARED_KEEP_ALIVE, SHARED_NUM_CTX, OllamaClient
from template_pick import PICK_TIMEOUT_S, TemplatePicker

MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def residency():
    return [(m["name"], m.get("context_length")) for m in api("ps")["models"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=12)
    args = parser.parse_args()
    if loaded():
        parser.error(f"Start with Ollama idle. Unload these first: {loaded()}")
    commands = list(br2_bench.cases())
    picks = list(speech_match_bench.cases())
    decider = ToolLoopDecider(
        MODEL,
        OllamaClient(timeout_s=TOOL_LOOP_TIMEOUT_S, keep_alive=SHARED_KEEP_ALIVE),
        SHARED_NUM_CTX,
    )
    picker = TemplatePicker(
        MODEL, OllamaClient(timeout_s=PICK_TIMEOUT_S, keep_alive=SHARED_KEEP_ALIVE)
    )
    try:
        start = time.perf_counter()
        decider.warm_up(commands[0][0])
        print(f"Representative warm-up {time.perf_counter() - start:.2f}s")
        print(f"Resident after warm-up: {residency()}")
        timing = {"command": [], "pick": []}
        hits = {"command": 0, "pick": 0}
        runners = set()
        for i in range(args.pairs):
            for kind, cases in (("command", commands), ("pick", picks)):
                payload, expected = cases[i % len(cases)]
                start = time.perf_counter()
                if kind == "command":
                    reply = decider.decide(payload)
                    actual = br2_bench.score(payload, reply, [])
                else:
                    reply = picker.decide(payload)
                    actual = (
                        "NONE"
                        if reply["choice"] is None
                        else next(
                            c["line"]
                            for c in payload["candidates"]
                            if c["id"] == reply["choice"]
                        )
                    )
                elapsed = time.perf_counter() - start
                ok = actual in expected
                timing[kind].append(elapsed)
                hits[kind] += ok
                runners.add(tuple(residency()))
                print(
                    f"{elapsed:6.2f}s {'OK' if ok else 'FAIL'} {kind:7} "
                    f"{payload['transcript']} -> {actual}",
                    flush=True,
                )
        for kind, times in timing.items():
            print(
                f"{kind}: correct {hits[kind]}/{len(times)}, first {times[0]:.2f}s, "
                f"median {statistics.median(times):.2f}s, max {max(times):.2f}s"
            )
        print(f"Residency states seen: {sorted(runners)}")
    finally:
        unload(MODEL)


if __name__ == "__main__":
    main()
