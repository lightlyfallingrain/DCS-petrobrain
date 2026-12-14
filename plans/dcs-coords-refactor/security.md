## Security Deep Analysis: refactor/dcs-coords

**Batch:** cherry-picked `hq-chart-layers` Stage 1 (43b8f631, 97d46da6, aac555e8, c3199aa3) +
conflict resolution (01bc164f) + MI's switch to in-process `dcs_coords` conversion (ce133f0d) +
Reviewer's own commit (b7921e83). Commit range: `1acf7876..b7921e83` (DCS World video game
add-on; this is a flight-sim add-on, no real hardware involved).

This is a video game add-on (Petrobrain, DCS World Mi-24P); nothing reviewed here touches real
hardware.

### Scope

Mode 2, after Reviewer APPROVED (`plans/dcs-coords-refactor/review.md`). Focus per the task:
untrusted MGRS strings/numbers from the `nav-recompute` body reaching `pyproj` (DoS, exceptions
escaping as 500s, NaN/Inf), and the consequence of D1 "c" (dropping MI-9's U2 region-bounds
refusal) — reporting consequence only, not re-litigating the user's decision.

### Dependency Status

`pyproj>=3.6` added as an explicit dependency to `mission-interpreter/pyproject.toml`. **Not a
genuinely new package to the project** — `world-model` and `body-layer` already depend on it;
this only adds a third declarer of the same pin, per the project's own "transitive-but-explicit"
convention. Installed version in `mission-interpreter/.venv` is `3.7.2`. Searched for CVEs against
3.7.x: the only known advisory (CVE-2023-4863, a bundled-libwebp issue affecting macOS wheels) was
fixed in 3.6.1, well below the installed version — not reachable here. No other advisory found for
the 3.7 line. Not escalated.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `dcs-coords/src/dcs_coords/mgrs.py:68-213` | Untrusted MGRS string -> `pyproj` | `wgs84_to_mgrs`/`mgrs_to_wgs84`/`wgs84_to_utm`/`utm_to_wgs84` all check `math.isfinite` on every float input and range/zone/band/column/row bound every parsed component before using it; every failure path raises `ValueError`, never lets a malformed string reach `pyproj.Transformer.transform` un-vetted. No regex used has unbounded/nested quantifiers (`_MGRS_ZONE_BAND_RE = r"^(\d{1,2})([A-Za-z])$"`, bounded groups) — no ReDoS surface. | None — already the safe pattern this project's own memory (`project_nan_infinity_int_conversion_at_lan_boundary.md`) asks reviews to check for, applied correctly here. |
| `mission-interpreter/src/service/server.py:186-226` (`_parse_nav_edit_waypoints`) | JSON body from `POST /missions/{key}/nav-recompute` | Array length capped at `_MAX_NAV_EDIT_WAYPOINTS=500` before any per-row work; every field type-checked (`isinstance`, `bool` excluded before the `int\|float` check so `True`/`False` can't masquerade as a number); `_optional_number` converts `course_deg`/`distance_km` to `float` without an `int()` conversion, so NaN/Infinity (which `json.loads` accepts by non-standard default) survive the parse as `float('nan')`/`float('inf')` rather than raising — the known project-wide int-conversion gap does not apply here because there is no `int()` call on this path. | None required. |
| `mission-interpreter/src/service/nav_edit.py:227-238` (`_resolve_leg_waypoint`) | NaN/Infinity course/distance | `math.isfinite(course)` and `math.isfinite(distance_km)` are checked explicitly (in addition to the 0-360°/`0 < d <= MAX_LEG_KM` range checks) before either value is used in `math.cos`/`math.radians`/arithmetic — this is exactly where `_optional_number`'s NaN/Inf pass-through gets caught. Confirmed by reading the two checks together, not assumed. | None. |
| `mission-interpreter/src/service/nav_edit.py:202-207` (`_resolve_waypoint`) | `mgrs_to_position` call | Wrapped in `try/except ValueError`, turned into a per-row `error` string, never propagates. `coords.mgrs_to_position` (`mission-interpreter/src/coords/__init__.py:37-43`) itself only calls `mgrs_to_wgs84`/`wgs84_to_dcs`, both of which only raise `ValueError` (confirmed by reading `dcs_coords/mgrs.py` and `dcs_coords/__init__.py` in full — no other exception type is raised on any parse/range/zone failure path) — so the `except ValueError` is a complete catch, not a partial one that could still let something escape as an uncaught 500. | None. |
| `mission-interpreter/src/service/server.py:460-521` (`_handle_post_nav_recompute`) | Request handling around `recompute_nav_table` | `json.JSONDecodeError` and `ValueError` (from `_parse_nav_edit_waypoints`) each turn into `400`; `WorldModelClientError` turns into `503`; `recompute_nav_table` itself (and everything it calls, including `mgrs_to_position`) never raises past the per-row catches above, so there is no exception class left that could surface as an unhandled 500/stack-trace disclosure or kill the single-threaded `MissionInterpreterRequestHandler`'s request loop. Body cap (`MAX_MIZ_BODY_BYTES`, shared with `PUT /missions/{key}`) validated via `Content-Length` before `rfile.read`, same guarded pattern as `brain_layer/src/server.py`. | None. |
| `world-model/src/api/server.py` (import rename only: `coordinates` -> `dcs_coords`) | Pre-existing `/mgrs_to_position` endpoint | Unchanged behaviour — still wraps `mgrs_to_wgs84`/`wgs84_to_dcs` each in their own `try/except ValueError` -> `400`, still applies the bbox-margin out-of-theatre refusal. Reviewer's optional note (digit-count-floor gap for a hypothetical future 1-4-digit caller) stands as a documentation nit, not a code defect — no current caller exercises it. | None (pre-existing, not touched by this feature beyond the import path). |
| `mission-interpreter/src/coords/__init__.py:13-16`, `service/nav_edit.py:66-69` | **D1 "c": MI-9's region-bounds refusal removed** | Consequence, not re-litigated (user decision): a mistyped MGRS zone/band/square, or a chain of leg-defined rows, can place a waypoint arbitrarily far from the theatre with a finite, plausible-looking `course_deg`/`distance_m` in the nav table — no refusal banner, no error row. Verified empirically (not assumed) that this stays a **display-quality** issue, not a security one: chained 500 `leg`-defined rows at the max `MAX_LEG_KM=1000` each (500,000 km total drift, the worst case this one endpoint can produce) still returns finite `lat`/`lon`/`x`/`z` — ran `dcs_to_wgs84`/`wgs84_to_dcs` at that exact magnitude against `Syria`'s registered projection and got a finite, non-exceptional result. No NaN/Inf, no unbounded loop, no crash — "sane values, always" is not violated at the wire-protocol level, only at the player-facing "is this a sane place" level, which is the Reviewer's/Architect's accepted trade, already covered in `review.md`. |  None (consequence confirmed bounded; this is the behaviour the user explicitly accepted). |

### Verdict
APPROVED

### Required Fixes
None.

### Notes

- Checks run (same scope the Reviewer ran, re-confirmed independently): `dcs-coords/tests` via
  world-model's venv — 37 passed. `mission-interpreter/tests/test_service_nav_edit.py`,
  `test_service_server.py`, `test_schema_briefing_facts.py`, `test_player_intent_questions.py` via
  mission-interpreter's own venv (`pyproj 3.7.2` present) — 105 passed.
- No secrets, no new listeners, no new deserialization path, no shell-out/`eval`/`exec`/`dostring`
  introduced anywhere in this diff. `dcs_coords`/`coords` is pure math with no I/O.
- No finding here needed filing as a backlog item — every row above is either "already correct" or
  "consequence confirmed bounded, already accepted by the user in D1 'c'". Nothing is deferred.
