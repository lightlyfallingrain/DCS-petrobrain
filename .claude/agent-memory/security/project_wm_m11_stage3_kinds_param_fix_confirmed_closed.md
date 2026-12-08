---
name: project-wm-m11-stage3-kinds-param-fix-confirmed-closed
description: find_place_by_name's kinds= bind-explosion (project_wm_m11_stage3_kinds_param_independent_bind_explosion) is closed by fix commit 07632519's _parse_kinds/_MAX_KIND_FILTERS=12 -- re-verified by reproduction, do not re-open without new evidence
metadata:
  type: project
---

Re-check of `plans/wm-m11-stage3/security-review.md`'s Required Fix 2 against fix commit
`07632519`, following on from [[project_wm_m11_stage3_kinds_param_independent_bind_explosion]].
**Closed.** `_parse_kinds` in `world-model/src/api/server.py` strips `kinds=`, drops empty tokens and
de-dupes. An empty result counts as "no kinds given", and more than `_MAX_KIND_FILTERS = 12` distinct
kinds gets a `400` before `store.reader.feature_name_ascii_matches` binds anything. Both
`WorldModelRequestHandler` and `MultiTheatreWorldModelRequestHandler` go through the one shared
`_find_place_by_name_response`.

Re-reproduced the 33,000-token payload, in both its all-empty and all-distinct forms:
- pre-fix (`f1aa335c`): still raises `sqlite3.OperationalError` at the 32,766 floor;
- post-fix (`07632519`): a clean `400`.

The branch's own `tests/test_api.py` kinds tests pass against a live `HTTPServer`. The 12-kind cap
does not reopen Required Fix 1's margin: its worst measured match count (5,203, Kola "jar") was taken
over all kinds.

No other uncaught-exception path found on `/find_place_by_name`. `WM-B10` (confirm
`SQLITE_LIMIT_VARIABLE_NUMBER` on the real Windows Python) stays open; it predates this branch.

**Lesson:** confirm that a cap or validation fix covers *every* caller path by reading the call
sites. Do not trust that it does because it sits in a "shared" function.
