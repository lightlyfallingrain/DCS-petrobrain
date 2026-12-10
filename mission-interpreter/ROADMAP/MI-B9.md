# MI-B9 — nav-recompute has no cap on waypoint-array length, only on byte size

- [x] **MI-B9 — `POST /missions/{key}/nav-recompute` should reject a JSON waypoint array above a
  sane row count, not rely solely on the shared 100 MB body cap.** #status/done · filed 2026-12-10,
  fixed 2026-12-10 (`9bd82562672e63a373e30027e59e61e0d399f9eb`)
  (DCS World video game add-on)

  Security deep analysis, `feature/mi-brief-nav-edit` (`plans/mi-brief-nav-edit/security-review.md`,
  finding 1). `service.server._parse_nav_edit_waypoints` accepts any JSON array that fits under
  `MAX_MIZ_BODY_BYTES` (100 MB, sized for `.miz` uploads and reused here only because
  `_read_body` is shared — see that constant's own comment). A minimal waypoint object
  (`{"mgrs":"12345 67890"}`) is small enough that the byte cap alone allows an array of roughly
  a million-plus entries. `service.nav_edit.recompute_nav_table` walks every entry in order and,
  for each one with a non-blank `mgrs`, makes a **synchronous HTTP call** to world-model's
  `/mgrs_to_position` (`WorldModelClient.get_mgrs_to_position`) before moving to the next row.
  World-model's HTTP server is deliberately single-threaded (one shared `sqlite3.Connection` —
  `world-model/src/api/server.py`'s own module docstring), so a single oversized request here
  serializes that many round trips onto world-model's one request-handling thread, wedging every
  other caller's `/describe_position`/`/find_place_by_name`/`/line_of_sight` query for the
  duration. This is the "unbounded row count that wedges a listener" class the project's standing
  LAN threat model (malicious code in a dependency, or an infected LAN host sending hostile input)
  explicitly covers — not the "LAN peer sends a plausible command" non-issue.

  The pilot's own UI never sends more than a few dozen rows (the plan's own sizing assumption,
  `server.py`'s `MAX_MIZ_BODY_BYTES` comment: "small by construction"). A sane cap — e.g. a few
  hundred, an order of magnitude above any real waypoint count — in `_parse_nav_edit_waypoints`
  (reject with `400` before `recompute_nav_table` is ever called, same shape as world-model's
  existing `_MAX_KIND_FILTERS` guard on `/find_place_by_name`) closes this with no behavioural
  change for the real UI.

  **Done when** `_parse_nav_edit_waypoints` rejects a waypoint array above a stated row-count
  constant with `400`, before any per-row world-model call is made, with a test exercising the
  rejection.

  **Fixed** (`9bd82562672e63a373e30027e59e61e0d399f9eb`): `service.server._MAX_NAV_EDIT_WAYPOINTS`
  (500 — well above any real route) rejects an oversized array with `400` in
  `_parse_nav_edit_waypoints`, before `recompute_nav_table` is ever called.
  `test_nav_recompute_rejects_an_oversized_waypoint_array`
  (`mission-interpreter/tests/test_service_server.py`) exercises the rejection end to end.
