---
name: recurring-unbounded-sql-bind-parameter-list
description: world-model's "WHERE x IN (?,...)" shape, built from a caller-controlled-length list with no cap, has now recurred 3 times across 2 features and is caught only by Security, after the fact, each time
metadata:
  type: project
---

Three instances of the same mechanism, in world-model's query layer, across two feature branches:

1. `WM-B10` (2026-10-05 performance/security pass) — `features_in_bbox`'s per-candidate-id bind
   list, found first, filed as backlog, left unfixed as "latent risk at large candidate counts."
2. `features_by_ids()` (WM-M11 Stage 3, new code, same `WHERE id IN (...)` shape as #1,
   deliberately factored out of it) — Security reproduced `sqlite3.OperationalError: too many SQL
   variables` from a single-character `/find_place_by_name` query.
3. `kinds=` on the same endpoint (WM-M11 Stage 3, found in Security's *re-check* of the fix for
   #2) — an independent, unrelated-looking vector (`kind IN (?,...)`) built from an unvalidated
   comma-split query param, same underlying mechanism, missed by the first fix because it targeted
   a different SQL clause.

**Why this is a pattern, not three unrelated bugs:** every instance is "a SQL `IN (...)` clause
whose parameter count is controlled by something outside the function" — a candidate-id list sized
by an R*Tree query, a matched-row-id list sized by a substring search, a CSV query param sized by
the caller directly. Nothing in world-model's query-layer code systematically caps or chunks this
shape; each instance has been found by Security reading the new code after Implementer wrote it,
not by a check anyone runs while writing it.

**Why it's not more urgent than it looks**: both of this feature's instances turned out to have a
large real margin once *measured* (not assumed) — the real `SQLITE_LIMIT_VARIABLE_NUMBER` on this
project's target platforms is 8–16× the textbook 32,766 figure, and real match counts across all
four theatres sit at 11–13% of that measured floor. So this is not "ship a hard cap everywhere
reflexively" — it's "the shape keeps getting built without the question being asked until Security
asks it."

**How to apply — this is process debt, not code debt**: when a plan or implementation introduces a
new `WHERE <col> IN (?,...)` built from a list whose length the function does not control, ask the
bind-parameter-count question *before* Security does — at Architect (name it in the plan's Risks
section, as WM-M11 Stage 3's own plan already did for the sibling `features_in_bbox` risk it
explicitly deferred) or at Implementer (one line: "this list's length is bounded by X, not by the
caller" or "capped/chunked at N"). A standing per-feature security pass that catches this every
time is working as designed, but it is the expensive way to catch a mechanical, nameable shape —
worth a grep-able check (`grep -n "IN (\?" <subproject>/src` or a shared `chunked_in_clause()`
helper that every caller is expected to use) rather than three more rounds of the same finding.
