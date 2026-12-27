"""Serial, local-only Ollama benchmark runner for the DCS simulator."""

import argparse
import json
import math
import statistics
import time
import urllib.request
from pathlib import Path

from ollama_client import OllamaClient, OllamaRequestError


def api(endpoint, **body):
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(
        "http://127.0.0.1:11434/api/" + endpoint, data, timeout=120
    ) as response:
        return json.load(response)


def loaded():
    return [m["name"] for m in api("ps")["models"]]


def unload(name):
    if name in loaded():
        api("generate", model=name, keep_alive=0)
    for _ in range(60):
        if not loaded():
            return
        time.sleep(0.5)
    raise SystemExit(f"Still loaded: {loaded()}. Stopping before next model.")


class Meter(OllamaClient):
    def _post_json(self, path, body):
        start = time.perf_counter()
        call = {}
        self.__dict__.setdefault("calls", []).append(call)
        try:
            result = super()._post_json(path, body)
            call.update(
                prompt=result.get("prompt_eval_count"),
                generated=result.get("eval_count"),
                stop=result.get("done_reason"),
                raw=result.get(
                    "response", result.get("message", {}).get("content", "")
                ),
            )
            return result
        except OllamaRequestError as exc:
            call["error"] = str(exc)[:240]
            raise
        finally:
            call["seconds"] = round(time.perf_counter() - start, 4)


def run(
    description,
    cases,
    factory,
    score,
    ctx,
    budget,
    timeout,
    models=("qwen3:4b-instruct-2507-q4_K_M", "inkling-2-mini:latest"),
):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "models", nargs="*", help="Installed Ollama names including tags, in run order"
    )
    parser.add_argument(
        "--runs", type=int, default=1, help="Timed passes through the suite"
    )
    parser.add_argument(
        "--out", type=Path, help="New JSONL file for individual replies and timings"
    )
    parser.add_argument(
        "--timeout", type=float, default=timeout, help="Per-request timeout in seconds"
    )
    parser.add_argument(
        "--ctx",
        type=int,
        default=ctx,
        help="Ollama num_ctx (brain commands only)" if ctx else argparse.SUPPRESS,
    )
    args = parser.parse_args()
    if (
        args.runs < 1
        or not 0 < args.timeout <= 300
        or (ctx and args.ctx < 1)
        or (not ctx and args.ctx)
    ):
        parser.error("Invalid runs, timeout or context")
    names = args.models or list(models)
    installed = {m["name"]: m["digest"] for m in api("tags")["models"]}
    if missing := set(names) - installed.keys():
        parser.error(
            f"Missing exact model tags: {missing}. Installed: {list(installed)}"
        )
    if loaded():
        parser.error(f"Start with Ollama idle. Unload these first: {loaded()}")
    output = args.out.open("x") if args.out else None
    try:
        for name in names:
            if loaded():
                raise SystemExit("Another model is active")
            print(name, flush=True)
            try:
                start = time.perf_counter()
                OllamaClient(timeout_s=120).warm_up(name, args.ctx or 2048)
                warm = time.perf_counter() - start
                print(
                    f"Load + warm-up {warm:.2f}s (excluded), context {args.ctx or 2048}, timeout {args.timeout}s"
                )
                meter = Meter(timeout_s=args.timeout)
                decider = factory(name, meter, args.ctx)
                object.__setattr__(meter, "calls", [])
                if hasattr(decider, "warm_up") and cases:
                    start = time.perf_counter()
                    decider.warm_up(cases[0][0])
                    print(
                        f"Representative warm-up {time.perf_counter() - start:.2f}s (excluded)"
                    )
                times = []
                hits = timely = errors = 0
                for _ in range(args.runs):
                    for payload, expected in cases:
                        object.__setattr__(meter, "calls", [])
                        start = time.perf_counter()
                        reply = decider.decide(payload)
                        elapsed = time.perf_counter() - start
                        times.append(elapsed)
                        error = not meter.calls or any(
                            "error" in c for c in meter.calls
                        )
                        actual = (
                            score(payload, reply, meter.calls) if not error else "ERROR"
                        )
                        ok = actual in expected
                        hits += ok
                        timely += ok and elapsed <= budget
                        errors += error
                        print(
                            f"{elapsed:6.2f}s {'OK' if ok else 'FAIL'} {payload['transcript']} -> {actual}",
                            flush=True,
                        )
                        if output:
                            print(
                                json.dumps(
                                    {
                                        "model": name,
                                        "digest": installed[name],
                                        "ctx": args.ctx or 2048,
                                        "timeout": args.timeout,
                                        "warmup": warm,
                                        "transcript": payload["transcript"],
                                        "expected": expected,
                                        "reply": reply,
                                        "actual": actual,
                                        "ok": ok,
                                        "seconds": elapsed,
                                        "calls": meter.calls,
                                    }
                                ),
                                file=output,
                                flush=True,
                            )
                n = len(times)
                p95 = sorted(times)[math.ceil(0.95 * n) - 1]
                print(
                    f"Correct {hits}/{n}, correct within {budget:g}s {timely}/{n}, errors {errors}, "
                    f"median {statistics.median(times):.2f}s, p95 {p95:.2f}s, max {max(times):.2f}s",
                    flush=True,
                )
            finally:
                unload(name)
    finally:
        if output:
            output.close()
