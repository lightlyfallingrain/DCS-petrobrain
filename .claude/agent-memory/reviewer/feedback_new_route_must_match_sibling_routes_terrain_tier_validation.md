---
name: feedback_new_route_must_match_sibling_routes_terrain_tier_validation
description: When a new HTTP route takes terrain/tier (or any similar known-set identifier) from the URL and uses it to build a filesystem path, check it validates BOTH segments against a known set the same way every sibling route in the file already does -- a route that validates only one half is a path-traversal gap, found in raster-chart-viewer's new PUT /api/v1/fits route (RC-4 Stage 2.5).
metadata:
  type: feedback
---

Reviewing RC-4 Stages 2.4-2.6 (`plans/hq-chart-layers/review-stage2-4-6.md`): the new
`PUT /api/v1/fits/<terrain>/<tier>` route (`server.py`'s `_handle_put_fit`) checks `terrain`
against the known `terrains` dict, but never checks `tier` against anything -- no
`index.tiles_for_label(tier)` call (the pattern `_handle_tier_info` already uses), no membership
check against the `calibration_stores` dict keyed by `(terrain, tier)` (the pattern every
calibration route already uses). `parse_fit` only requires `tier` to be "a non-empty string."
The route's own `fit.tier != tier` check compares two attacker-controlled values against each
other, which proves nothing. The write path is
`fits_dir / f"{terrain}-{tier}.json"`, and the route's own URL regex (`[^/]+`) excludes forward
slash but not backslash -- and this server's own docs (`raster-chart-viewer/CLAUDE.md`) say it
runs as Windows `python.exe`, where `pathlib` treats backslash as a path separator. A `tier` like
`x\..\..\..\..\Windows\Tasks\evil` climbs out of `fits_dir` on that platform (confirmed with
`ntpath.normpath` by hand, not just asserted).

**Why this matters generally, past this one route:** the codebase already had the safe pattern,
twice, in the same file. The gap was not "nobody thought to validate" -- it was "a new route
didn't follow the file's own established shape." That is a cheaper thing to check than it sounds:
read every other route in the same file that takes the same two URL segments, and confirm the new
one validates both the same way, before reading anything else about the new route's logic.

**How to apply:** whenever a plan/diff adds a new HTTP route parameterised by a terrain/tier pair
(or any other identifier drawn from a bounded, server-known set) and the handler uses that value
to build a filesystem path, grep the same source file for every *other* handler taking the same
parameter shape and diff their validation against the new one. A route that validates only one of
two segments, or validates format but not membership, is the specific shape to look for -- not
"is there a check" (there usually is one, on the easier half) but "is it the *same* check every
sibling route already uses." This generalises past raster-chart-viewer to any subproject's
`server.py`: the project's threat model for these LAN/no-auth servers (`security/
project_raster_chart_viewer_read_json_body_hardening_gaps.md`) already treats any reachable-by-
any-LAN-peer gap as in scope, write primitives more so than read/DoS ones.

See also [[project_hq_chart_layers_put_fits_tier_path_traversal]].
