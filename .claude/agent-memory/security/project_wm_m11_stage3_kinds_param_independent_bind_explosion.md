---
name: project-wm-m11-stage3-kinds-param-independent-bind-explosion
description: find_place_by_name's text-length floor (bb8f21a4) does not protect the sibling kinds= query param, which binds one SQL variable per element independent of text/match-count -- reproduced crash, same class as WM-B10
metadata:
  type: project
---

Re-check of `plans/wm-m11-stage3/security-review.md`'s Required Fix 1 against fix commit
`bb8f21a4` (`_MIN_QUERY_LEN = 3` on `text`, chunking deliberately not built, per the user
2026-12-08). **The length floor closes the vector it targeted but a second, independent vector to
the identical uncaught `sqlite3.OperationalError` is untouched by it.**

**Mechanism.** `api/server.py`'s `_find_place_by_name_response` does
`kinds = kinds_param.split(",") if kinds_param is not None else None` with **no validation, no
cap, no dedup** -- any string the caller sends in `kinds=` becomes the list. That list reaches
`store.reader.feature_name_ascii_matches(conn, kinds, needle_ascii)`, which builds
`kind_placeholders = ",".join("?" for _ in kinds)` and binds `(*kinds, needle_ascii)` -- **one SQL
variable per `kinds` element, entirely independent of `text`'s length and of how many rows
actually match.** `_MIN_QUERY_LEN` only ever looks at `needle_ascii` (folded `text`); it has no
opinion on `kinds` at all.

**Reproduced directly** (`query.search.find_place_by_name` called in-process, no HTTP needed):
`text="LAT"` (passes the floor) with `kinds=[""] * 33000` (what `"," * 33000` -> `.split(",")`
produces -- all-empty tokens, no real kind name needed, works against an **empty store**) and the
connection's own `SQLITE_LIMIT_VARIABLE_NUMBER` set to 32,766 (`conn.setlimit(9, 32766)`, see
[[project_wm_m11_stage3_sqlite_bind_limit_by_platform]] for why 32,766 is the realistic floor on an
official Windows/macOS Python) raises `sqlite3.OperationalError: too many SQL variables` from
inside `feature_name_ascii_matches` itself, before `features_by_ids` or any match set is ever
reached. ~33 KB of commas does it -- comfortably inside the ~64 KB HTTP request-line cap
(`http.server`'s own `_MAXLINE`), so this is a single-request payload, not a multi-request
campaign. Neither `WorldModelRequestHandler._handle_find_place_by_name` nor
`MultiTheatreWorldModelRequestHandler._handle_find_place_by_name` (`api/server.py`) wraps the call
in `try/except`, so it propagates to `do_GET` uncaught -- same bounded impact as the original
finding (one failed request, traceback logged by `socketserver`'s `handle_error`, the
`serve_forever()` loop survives) but via a path the committed fix never touches.

**Classification**: Required fix remains open. This is not the residual the user already weighed
when declining chunking -- that decision was about the `text`-driven match-count vector
specifically; the `kinds`-driven vector is a different site nobody has decided about yet.
Recommended shape (for Implementer, not decided here): cap/validate `kinds` (the real vocabulary is
~4 kinds today, so even a generous bound like 64 forecloses this) and/or wrap both handlers'
`_find_place_by_name_response` call in a `sqlite3.OperationalError` catch -> clean 4xx, which also
hardens the already-mitigated `text` vector against any future store growth past today's measured
worst case. Not filed as a separate backlog ID -- a blocking Required Fix is tracked via the review
document itself until resolved, same as Required Fix 1 originally was.

**Generalizable lesson**: when a fix narrows one caller-controlled value that feeds an unbounded
`IN (?,...)` bind list, check every *other* caller-controlled value that feeds the same or a
sibling bind list before calling the class of bug closed -- a floor on one parameter says nothing
about a different parameter built into the same or a neighbouring query. `kind_placeholders`
(`feature_name_ascii_matches`) and the id-list placeholders (`features_by_ids`) are two separate
unbounded binds reached by one call; the fix addressed only the second one's input.
