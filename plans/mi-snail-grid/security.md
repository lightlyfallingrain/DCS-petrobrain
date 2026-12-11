## Security Deep Analysis: mi-snail-grid

**Batch:** `feature/mi-snail-grid`, single-stage branch (one implementation commit + Reviewer +
the `dcs-coords/CLAUDE.md` review-note commit), commit range `82d71459..e737c932` (local `main`
at the time of this analysis, through the branch tip).

This is a DCS World video game add-on (Petrobrain, Mi-24P); nothing here touches real hardware.
Threat model per root `CLAUDE.md`/user direction: single-user, LAN-only; a LAN peer sending
Petrobrain a well-formed command or value is not a threat — only OWASP-style network-security
flaws (injection, unbounded/malformed input, memory/CPU exhaustion, listeners too wide, secrets)
are in scope.

### Dependency Status

No dependency change. Both new modules (`dcs_coords/snail.py`, `nav_edit/snail_input.py`) use
only the Python standard library (`re`) and the project's own already-reviewed `dcs_coords`
package.

### New Surface Reviewed

- `dcs-coords/src/dcs_coords/snail.py` — pure coordinate math, no I/O.
- `mission-interpreter/src/nav_edit/snail_input.py` — regex parse of untrusted free text (same
  shape as the existing `mgrs_input.complete_mgrs`).
- `mission-interpreter/src/coords/__init__.py` — thin wrappers (`position_to_snail`,
  `mgrs_text_to_snail`, `snail_to_position`), same shape as the existing MGRS wrappers.
- `mission-interpreter/src/service/server.py` / `service/nav_edit.py` — the new `"snail"` field
  and `defined_by: "snail"` case in `POST /missions/{key}/nav-recompute`'s parse/resolve path.
- `mission-interpreter/src/schema/pilot_brief_page.py` — derives a read-only `"snail"` display
  field from an already-stored, already-validated MGRS string.
- `mission-interpreter/static/index.html` — the MGRS | Snail toggle (`localStorage`-remembered)
  and the snail column's rendering.

This boundary (nav-recompute, `dcs_coords`, MI's `coords/__init__.py`) was already checked once
this session for the project's recurring NaN/Infinity/malformed-input-at-a-boundary class and
found clean (`plans/dcs-coords-refactor/security.md`, memorialised as
`project_dcs_coords_mgrs_boundary_already_hardened`). This feature adds a second typed-input kind
onto the same boundary rather than a new boundary, so the question was whether it repeats that
pattern faithfully or introduces a gap of its own.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `dcs_coords/snail.py:51` (`_SNAIL_RE`) | Regex with an unbounded `(?:-[1-9])*` repeat group | Not a ReDoS: no nested/ambiguous quantifiers, matching is linear in input length. The repeat count is bounded *after* matching by `_check_depth` (1–10) inside `snail_centre_offset`/`snail_digits`, called on every path that reaches a digit list — traced `mgrs_to_snail`, `snail_to_mgrs`, `dcs_to_snail`, `snail_to_dcs` and confirmed each one reaches a `_check_depth` call before using the digits. | None |
| `nav_edit/snail_input.py:14` (`_SNAIL_RE`) | Same pattern, wire-facing copy | Bounds the digit-group count explicitly (`{0,9}`, i.e. ≤10 digits) in the regex itself, so this copy doesn't rely on a later check at all — the stricter of the two. | None |
| `dcs_coords/snail.py` — `snail_to_mgrs`/`mgrs_to_snail`/`dcs_to_snail`/`snail_to_dcs` | Exception surface on malformed input | Read every raise statement in the file: all four public conversion functions raise only `ValueError`. The digit→cell dict lookup (`_CELL_OF_DIGIT[(col, row)]` / `_DIGIT_OF_CELL[(col,row)]`) can never miss because the regex restricts input digits to the dict's own domain before any lookup — no latent `KeyError` path. | None |
| `nav_edit.py:234` `_resolve_snail_waypoint` | Error handling at the resolve boundary | `try/except ValueError` around `snail_to_position`, identical shape to `_resolve_waypoint`'s handling of `mgrs_to_position`. Confirmed the `except` is exhaustive given the finding above. | None |
| `nav_edit.py` / `server.py` — `"snail"` field parsing | Untrusted string into the resolver | `isinstance(snail, str)` checked in `server.py:_parse_nav_edit_waypoints`; no explicit per-field length cap, but this mirrors the pre-existing `mgrs`/`place_name` string fields exactly (same request already capped at `MAX_MIZ_BODY_BYTES` total and `_MAX_NAV_EDIT_WAYPOINTS=500` elements — the fix for the one real amplification risk on this route, `MI-B9`, already in place). Not a new gap; same shape as fields already accepted here. | None |
| `recompute_nav_table` → `_resolve_snail_waypoint` | Per-element work added to the nav-recompute loop | Snail resolution is pure in-process math (`dcs_coords`, no network call), unlike the MI-B9 wedge class (a per-element HTTP round trip to world-model). Adding this case does not add a new single-threaded-downstream amplification vector. | None |
| `static/index.html` — `navCoordText`/`navSnailShort`/toggle | Rendering of server-returned `row.snail` and `row.mgrs` | All text insertion goes through the page's own `el()` helper, which assigns via `node.textContent` only (read the helper's full body, not just call sites) — never `innerHTML` with interpolated data. `innerHTML = ""` appears only to clear a container. No new DOM-injection path. | None |
| `static/index.html` — `NAV_COORD_KEY` in `localStorage` | Client-side toggle state | Per-viewer convenience (which column to show), not shared or trusted state; read back only to pick `"snail"` vs. default `"mgrs"`, no other branch. No risk. | None |

### Verdict
APPROVED

### Required Fixes (if any)
None.

### Notes

- Ran the actual test suites (not just read the Reviewer's claim) from an isolated snapshot of
  the branch tip, since the branch was checked out in another worktree:
  `dcs-coords/tests/test_snail.py` — 14 passed; `mission-interpreter/tests/
  test_nav_edit_snail_input.py`, `test_service_nav_edit.py`, `test_schema_pilot_brief_page.py` —
  77 passed.
- Checked `raster-chart-viewer/static/grid.js`'s pre-existing snail overlay (RC-3, unrelated
  diff) for conflicting assumptions — Reviewer already did this; re-confirmed it draws only
  unlabelled dividers, no digit claim, so there is nothing for this feature's digit layout to
  disagree with, and nothing for this security pass to add.
- Full memory and trace recorded at
  `.claude/agent-memory/security/project_snail_grid_boundary_follows_mgrs_pattern.md`.
