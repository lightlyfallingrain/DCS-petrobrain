## Security Deep Analysis: mi-brief-nav-edit

**Batch:** one-stage batch (Stage 1 of `feature/mi-brief-nav-edit`). Commit range
`e76afb3e..a0f2bb28` (fast-forwarded this worktree to the expected tip before analysis; see below).

(DCS World video game add-on — nothing in this review touches real hardware.)

**Worktree note:** `git rev-parse HEAD` reported `e76afb3e...` (main's tip), a strict ancestor of
the expected tip `a0f2bb28d69f3ec79babb70a9d802f76bafaca48`, with a clean tree — fast-forwarded
with `git merge --ff-only` as instructed, no separate worktree needed.

### Scope

New surfaces reviewed: world-model `GET /mgrs_to_position` (`world-model/src/coordinates/mgrs.py`,
`world-model/src/api/server.py`'s `_mgrs_to_position_response`), mission-interpreter
`POST /missions/{key}/nav-recompute` (`mission-interpreter/src/service/nav_edit.py`,
`service/server.py`'s `_handle_post_nav_recompute`/`_parse_nav_edit_waypoints`), `run_id` on
`GET /brief/current`, and the pilot-brief page's edit-mode JS (`static/index.html`). Reviewed
against the project's standing LAN threat model: single-user LAN, a peer sending a well-formed
command is a non-issue; malicious dependency code and OWASP-style network flaws (injection,
unbounded input, crashes/wedges, deserialization, XSS) are in scope.

### Dependency Status

No dependency change. `mgrs.py` uses `pyproj` (already a world-model dependency, per
`world-model/CLAUDE.md`'s WM-M1 decision) and stdlib `re`/`math` only.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission-interpreter/src/service/server.py` `_parse_nav_edit_waypoints` / `_handle_post_nav_recompute` | Unbounded row count on untrusted JSON array | `_read_body` caps the request at `MAX_MIZ_BODY_BYTES` (100 MB, sized for `.miz` uploads and reused here only because the helper is shared), but nothing caps the number of array elements. A minimal waypoint object is small enough that the byte cap alone still permits roughly a million-plus entries. `recompute_nav_table` walks every entry and makes a **synchronous HTTP call per row** to world-model's `/mgrs_to_position` for any row with a non-blank `mgrs`. World-model's server is deliberately single-threaded (one shared `sqlite3.Connection`, documented in `world-model/src/api/server.py`'s own module docstring), so one oversized request serializes that many round trips onto world-model's single request-handling thread, wedging every other caller's query for the duration. This is the "unbounded input that wedges a listener" class the project's own threat model names, realistic from an infected LAN host, not from a well-formed command. | **Probable risk — filed as `[[MI-B9]]`, not blocking.** See Risk below; recommend a row-count cap before implementing further on this surface, but the fix is small and the exposure (temporary single-threaded stall, no data loss, no code execution) does not rise to "must fix before merge" under this project's stated LAN/single-user scope. |
| `world-model/src/coordinates/mgrs.py` `mgrs_to_wgs84`/`wgs84_to_mgrs` | Regex-based parse of untrusted MGRS text | `_MGRS_RE`/`_FULL_RE`/`_SQUARE_ONLY_RE`/`_DIGITS_ONLY_RE` (mission-interpreter's `nav_edit/mgrs_input.py`) all use fixed-width digit groups (`\d{1,5}`/`\d{5}`) and a single `\s+` between fixed-shape groups — no nested/overlapping quantifiers, so no catastrophic-backtracking (ReDoS) shape. `wgs84_to_mgrs`/`mgrs_to_wgs84` both check `math.isfinite` and explicit range bounds before doing any transform, raising `ValueError` (never crashing the handler) on anything out of range. | False positive / clean. No action. |
| `world-model/src/api/server.py` `_mgrs_to_position_response` | `theatre`/`mgrs` taken from an unauthenticated LAN query string | `theatre` is checked against this server's own bound theatre (`_require_theatre`) before use, same posture the module already documents for every other route; `mgrs` only ever reaches `mgrs_to_wgs84`, which validates before transforming. No path, SQL, or shell construction from either value. | Clean. No action. |
| `world-model/src/api/server.py` `_mgrs_to_position_response`, world-model client `get_mgrs_to_position` | Recurring project pattern: non-finite value crossing a process boundary unchecked (see `.claude/agent-memory/security/project_nan_infinity_int_conversion_at_lan_boundary.md` and sibling memories — nine prior instances of this exact category) | Checked specifically because of that history. The mission-interpreter **client side already guards it**: `get_mgrs_to_position` requires `isinstance(x/z, (int, float))` *and* `math.isfinite(x)`/`math.isfinite(z)` before converting, raising `WorldModelClientError` otherwise — this instance does not repeat the pattern. World-model's own response side does not isfinite-check `lat`/`lon`/`x`/`z` before replying, but (a) `mgrs_to_wgs84` only reaches its transform after its own finite/range checks on the *parsed* input, so a non-finite output is not reachable through a well-formed-but-hostile MGRS string, and (b) this matches the same file's pre-existing convention everywhere else (`_describe_position_response`, `_require_float`) — Reviewer already flagged both the bbox-`None` no-op and this specific gap as optional, non-blocking refinements for the same reason. Not a new instance of the recurring category; the one place it could have reappeared (the client's receiving side) is the one place it was actually guarded. | Not filed — already recorded as optional refinements in `plans/mi-brief-nav-edit/review.md`, and the exploitable half (unvalidated input *reaching* the boundary) does not exist here. |
| `static/index.html` | XSS via `innerHTML`/text rendering of server/pilot-typed text | Confirmed every dynamic text site uses `.textContent` (`el()`'s `text` attribute path, the `#error` div) — no `innerHTML` is ever built from a template string concatenating user- or server-supplied text; the two `innerHTML = ""` sites only clear a container. Attribute values (e.g. input `value=`) go through `setAttribute`, which does not re-parse as HTML. `localStorage` reads/writes are wrapped in `try`/`catch` with a documented fallback. | Clean. No action. |
| `mission-interpreter/src/service/store.py` `is_valid_key` (pre-existing, reused by the new route) | Path traversal via `{key}` | Unchanged 64-hex-char regex gate, run before `key` reaches any filesystem path (`_handle_post_nav_recompute` calls `is_valid_key` before `store.load_route`/`load_understanding`). Correctly reused, not bypassed. | Clean. No action. |
| `mission-interpreter/src/world_enrich/world_model_client.py` `get_mgrs_to_position` | Query construction | Uses `urllib.parse.urlencode`, not string concatenation — no query-injection surface. | Clean. No action. |

### Risk: MI-B9 (nav-recompute row-count cap)

**Finding:** no cap on the number of waypoints `POST /missions/{key}/nav-recompute` will process,
only on total request bytes (reused from the unrelated `.miz`-upload cap).
**Location:** `mission-interpreter/src/service/server.py:_parse_nav_edit_waypoints`,
`mission-interpreter/src/service/nav_edit.py:recompute_nav_table`.
**Probability:** low — requires a LAN host sending a deliberately oversized or malformed body to
this specific endpoint; the real pilot-brief UI never sends more than a few dozen rows.
**Impact:** low/medium — world-model's single-threaded HTTP server would be tied up for the
duration of however many rows are sent, denying other legitimate queries meanwhile; no code
execution, no data loss, no persistent effect (the endpoint itself writes nothing to disk).
**Recommended action:** add a row-count constant (e.g. a few hundred) to
`_parse_nav_edit_waypoints`, rejecting with `400` before `recompute_nav_table` ever runs — same
shape as world-model's existing `_MAX_KIND_FILTERS` guard.

Options:
  (A) Ignore — document acceptance of this risk
  (B) Add to todo.md — fix in a future session
  (C) Fix now — address before continuing
  (D) Stop — do not proceed until resolved

Filed as `[[MI-B9]]` (`mission-interpreter/ROADMAP/MI-B9.md`) per the Closing-step rule — every
finding gets an ID or an explicit "not filed, intentionally." Not treated as a DoD blocker given
this project's stated LAN/single-user scope ("the risks are not very high") and that the real UI
cannot trigger it; the user can pick (A)/(B)/(C)/(D) above, defaulting to (B) if no preference is
given.

### Passed to Reviewer

(None — no player-experience/correctness findings surfaced in this pass; everything above is
security-shaped.)

### Verdict
APPROVED

### Required Fixes (if any)
None. `[[MI-B9]]` is a filed, non-blocking backlog item (see Risk above), not a required fix.
