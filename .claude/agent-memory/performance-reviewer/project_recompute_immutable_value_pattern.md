---
name: recompute-immutable-value-pattern
description: Recurring bug class — a value that is immutable for a request's whole lifetime (e.g. a route's WP0) gets re-fetched/re-derived on every call instead of cached once; check for this in any "recompute on every edit" endpoint.
metadata:
  type: project
---

Found in `mission-interpreter/src/service/nav_edit.py`'s `recompute_nav_table` (`nav-recompute`
endpoint, mi-brief-nav-edit Stage 1, 2026-12-10): WP0's MGRS string is re-resolved via a full
`describe_position` call (136.8 ms mean / 497.7 ms p95 against `syria-full`, per `MI-B3`) on
**every** debounced edit, even though WP0 is explicitly read-only/immutable for the life of one
`(mission_key, run_id)`. The plan's own wording already said this ("never itself editable") —
the cost wasn't obviously wrong from reading the plan, only from tracing where the function is
called from (once per `POST`, not once per run).

**Why this keeps happening:** a value's immutability is usually stated in the data-model docs
("read-only", "never changes within a run") but the code computing it has no cache keyed to that
same scope, so each new caller re-derives it from scratch out of caution/simplicity. Cheap to
write, invisible in a single-call test, only shows up once you ask "how many times does this
handler run per user action, and does this call's result ever change between those runs."

**How to apply:** when reviewing any "recompute/refresh on every X" endpoint (debounced UI calls
are the classic shape), check every expensive sub-call inside it for whether its *result* is
scoped more coarsely than *the request* — per mission, per run, per session. If so, it belongs
cached at that coarser scope, not re-derived per request. Links to [[project_mi_b3_serial_http_per_item]] (the same subproject's existing serial-HTTP-per-item backlog item), which is about N real per-item calls, not a single wasted redundant one — the two are different-shaped findings, don't conflate them.

See also `mission-interpreter/ROADMAP/MI-B3.md` for the sibling finding about serial per-item
world-model calls with no batching (same server, same cost profile, different cause — real
distinct items, not a cached-but-recomputed constant).
