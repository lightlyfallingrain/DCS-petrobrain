"""`DebugBuffer` -- the collector half of the debug API (testing aid,
user direction 2026-12-04; DCS World video game add-on, nothing here
controls real hardware).

Holds what `Export.lua`'s `Petrobrain/debug_api.lua` sends while its flag
file is present: the flight trace (`{"ft": "<key=value line>"}`, one per
estimator step, about 30 per second) and the debug ops' answers
(`{"dbg_ack": "<text>"}`). Only built when the collector runs with
`--debug-api`; without it those lines are dropped.

**A ring buffer, deliberately**, against `aircraft-layer/CLAUDE.md`'s "no
ring buffer without a concrete consumer need for gap-free history": the
consumer is the debug API's reader, who polls every few seconds and must
not miss the rows between polls -- the whole point is reading what the
law did step by step.

The trace's model time restarts with each mission, so a row whose `t` is
more than `RESTART_STEP_BACK_S` below the newest held row clears the
buffer: rows from two missions never mix.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Any

#: About 2 minutes at the law's 30 steps per second.
TRACE_MAX_ROWS = 4000
ACK_MAX_ROWS = 200
RESTART_STEP_BACK_S = 1.0


def parse_trace_line(line: str) -> dict[str, Any]:
    """`key=value` tokens separated by spaces -> dict. A value that reads
    as a number becomes a float; `nil` becomes `None`; anything else stays
    a string. A token without `=` is skipped."""
    row: dict[str, Any] = {}
    for token in line.split():
        key, sep, raw = token.partition("=")
        if not sep or not key:
            continue
        value: Any
        if raw == "nil":
            value = None
        elif raw == "true":
            value = True
        elif raw == "false":
            value = False
        else:
            try:
                number = float(raw)
            except ValueError:
                value = raw
            else:
                value = number if math.isfinite(number) else raw
        row[key] = value
    return row


class DebugBuffer:
    """Thread-safe: the collector's listener thread pushes, the API's
    worker threads read."""

    def __init__(
        self, trace_max_rows: int = TRACE_MAX_ROWS, ack_max_rows: int = ACK_MAX_ROWS
    ) -> None:
        self._lock = threading.Lock()
        self._trace: deque[dict[str, Any]] = deque(maxlen=trace_max_rows)
        self._acks: deque[dict[str, Any]] = deque(maxlen=ack_max_rows)
        self._ack_seq = 0
        self._restarts = 0

    def push_trace_line(self, line: str) -> None:
        row = parse_trace_line(line)
        t = row.get("t")
        if not isinstance(t, float):
            return
        with self._lock:
            if self._trace:
                newest = self._trace[-1].get("t")
                if isinstance(newest, float) and t < newest - RESTART_STEP_BACK_S:
                    self._trace.clear()
                    self._restarts += 1
            self._trace.append(row)

    def push_ack(self, text: str) -> None:
        with self._lock:
            self._ack_seq += 1
            self._acks.append({"n": self._ack_seq, "wall_s": time.time(), "text": text})

    def trace_since(
        self,
        since_t: float | None,
        fields: list[str] | None,
        limit: int,
        every: int = 1,
    ) -> dict[str, Any]:
        """Rows with `t > since_t` (all held rows when `None`), oldest
        first, at most `limit` (the newest ones kept when more match),
        every `every`-th row. `fields` keeps only those keys (plus `t`)."""
        with self._lock:
            rows = [
                r
                for r in self._trace
                if since_t is None
                or (isinstance(r.get("t"), float) and r["t"] > since_t)
            ]
            restarts = self._restarts
            held = len(self._trace)
        if every > 1:
            rows = rows[::every]
        if len(rows) > limit:
            rows = rows[-limit:]
        if fields:
            keep = set(fields) | {"t"}
            rows = [{k: v for k, v in r.items() if k in keep} for r in rows]
        newest_t = rows[-1]["t"] if rows else None
        return {
            "rows": rows,
            "newest_t": newest_t,
            "held": held,
            "mission_restarts_seen": restarts,
        }

    def acks_since(self, since_n: int) -> list[dict[str, Any]]:
        with self._lock:
            return [a for a in self._acks if a["n"] > since_n]
