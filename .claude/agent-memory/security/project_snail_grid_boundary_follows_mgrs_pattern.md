---
name: project_snail_grid_boundary_follows_mgrs_pattern
description: feature/mi-snail-grid's new snail-reference wire field (nav-recompute's "snail") and dcs_coords.snail copy the already-hardened MGRS boundary exactly -- regex-bounded digit counts, ValueError-only exceptions, try/except at every call site, textContent-only DOM writes. Checked clean, nothing new to generalize.
metadata:
  type: project
---

Mode 2 deep analysis of `feature/mi-snail-grid` (tip `e737c932`), the Soviet "snail" grid
reference feature (BL-B155, spoken form deferred). New surface: `dcs-coords/src/dcs_coords/
snail.py` (pure math), `mission-interpreter/src/nav_edit/snail_input.py` (regex on untrusted
text), the `"snail"` field in `POST /missions/{key}/nav-recompute` (`server.py`/`nav_edit.py`),
and `static/index.html`'s MGRS|Snail toggle. All of it copies the pattern
`project_dcs_coords_mgrs_boundary_already_hardened.md` already verified clean, with no new
category introduced:

- **Regexes are bounded, not catastrophic.** `dcs_coords.snail._SNAIL_RE`
  (`[1-9](?:-[1-9])*`, unbounded group count) relies on `_check_depth` (called from
  `snail_centre_offset`/`snail_digits`, `1 <= depth <= MAX_DEPTH=10`) to reject over-long digit
  strings *after* matching -- the regex itself has no nested-quantifier ambiguity so matching an
  arbitrarily long string is still linear, just wasted work bounded by the field's own size.
  `nav_edit.snail_input._SNAIL_RE` bounds the digit-group count explicitly (`{0,9}`), so the
  wire-facing copy never needs the post-match depth check to do the limiting.
- **Every raise is `ValueError`.** Traced `snail_to_mgrs`/`snail_to_dcs`/`mgrs_to_snail` and
  confirmed no `KeyError`/`IndexError` path exists (the regex already restricts digits to
  `_CELL_OF_DIGIT`'s domain before any dict lookup) -- so `_resolve_snail_waypoint`'s single
  `except ValueError` in `nav_edit.py` is a complete catch, matching the MGRS path's own shape
  exactly (`_resolve_waypoint`).
- **No new per-element network call.** Unlike the MI-B9 wedge class
  (`project_body_cap_without_row_cap_amplifies_into_single_threaded_wedge.md`), snail resolution
  is pure in-process `dcs_coords` math (post-`refactor/dcs-coords`), so there is no new
  single-threaded-downstream amplification to check here -- the existing
  `_MAX_NAV_EDIT_WAYPOINTS = 500` cap (already present, that backlog item's own fix) covers it.
- **`static/index.html`'s toggle and snail column are DOM-safe.** `navCoordText`/`navSnailShort`
  render through the page's own `el()` helper, which only ever assigns server/typed strings via
  `node.textContent` (never `innerHTML` with interpolated data) -- checked the helper's full body,
  not just the call sites, since that is where a string would have to become markup.
- **No new dependency.** Pure stdlib (`re`) in both new modules.

Nothing filed; no finding met the bar for `plans/mi-snail-grid/security.md`'s backlog-filing
closing step.

See [[project_dcs_coords_mgrs_boundary_already_hardened]] and
[[project_body_cap_without_row_cap_amplifies_into_single_threaded_wedge]] for the boundary this
compares against.
