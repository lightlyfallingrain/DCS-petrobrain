"""`--gather-log`: one JSON object per line for each thing the gatherer
does, so a flight can be checked afterwards: where ownship and the lead
point were, what the queue held, which cell was asked for, what came back
and how long DCS took, and why a step did nothing.

Every record has `t` (wall clock, ISO 8601) and `event`:

| event | when | fields |
|---|---|---|
| `session` | theatre (re)opened | `theatre`, `probe_store`, settings |
| `idle` | step did nothing | `reason`: `no_theatre`, `unknown_theatre`, `no_ownship`, `queue_empty`, `collector_unavailable` |
| `plan` | elevation queue rebuilt | `kind`, ownship, `lead_x`/`lead_z`/`lead_m`, `queried`, `queue_len`, `head` |
| `empty_cell` | cell with no lattice point | `cell`, `leaf` |
| `skip` | cell left out for the session | `cell`, `reason`: `oversized`, `incomplete` |
| `request` | gather sent | `seq`, `cell`, `leaf` (the cell itself or its parent), `runs`, `points` |
| `answer` | matching answer stored | `seq`, `cell`, `outcome`, `wait_s`, `bridge_call_ms`, counts, height range |
| `timeout` | no answer in time | `seq`, `cell`, `wait_s`, `latest_seq`; `kind` `scenery` for a search |
| `discard` | answer not stored | `seq`, `cell`, `reason`: `theatre_mismatch` (with `answer_theatre`, `store_theatre`) |
| `throttle` | request size switched | `deep` (asking leaf parts), `bridge_call_ms`, `leaf_projection_ms`, `budget_ms` |
| `scenery_request` | scenery search sent (WM-M14) | `seq`, `cell`, `leaf`, box `x0`/`y0`/`z0`/`x1`/`y1`/`z1` |
| `scenery_answer` | matching answer | `seq`, `cell`, `status`, `objects`, `wait_s`, `bridge_call_ms`, `outcome`: `stored` (`stored`: kept in the cell), `capped` (floor cell over the cap), `split` (asked in parts next), `failed` |
| `scenery_void` | cell recorded without a search | `cell`, `leaf`, `reason`: `water`, `empty` |
| `settlements` | settlement pass | `outcome`: `stored` (`objects`, `buildings`, `outlines`, `named`, `provisional`, `unclassified`: commonest non-building type names, `ms`), `no_store`, `store_error` |
| `towns` | `towns.lua` from the collector | `theatre`, `outcome`: `stored` (`places`), `unavailable`, `not_stored` (`error`) |
| `landform` | ridge/valley pass over one 11.1 km cell | `cell`, `outcome`: `stored` (`ridges`, `valleys`, `provisional`, `final`, `ms`), `waiting` (`gathered`: share of the window), `no_store`, `store_error` |

An `idle` record repeating the one just before it (same reason, nothing in
between) is not written again, so a gatherer waiting for a mission logs one
line, not one a second.

Without `--gather-log` nothing is written.
"""

import datetime
import json
from pathlib import Path
from typing import Any, TextIO


class GatherTrace:
    def __init__(self, path: Path | None) -> None:
        self._file: TextIO | None = None
        self._last_idle: str | None = None
        if path is not None:
            path = path.expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = path.open("a", encoding="utf-8")

    @property
    def enabled(self) -> bool:
        return self._file is not None

    def write(self, event: str, **fields: Any) -> None:
        if self._file is None:
            return
        if event == "idle":
            key = json.dumps(fields, sort_keys=True)
            if key == self._last_idle:
                return
            self._last_idle = key
        else:
            self._last_idle = None
        record = {
            "t": datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
            "event": event,
            **fields,
        }
        self._file.write(json.dumps(record, separators=(",", ":")) + "\n")
        self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
