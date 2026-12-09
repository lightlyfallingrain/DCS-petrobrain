### Review Summary

Scope: `ccfeda04..5c800a9f` in `mission-interpreter/` (video game add-on, DCS World Mi-24P/Ka-50
mission briefing). Net diff: waypoint labels always `WP<N>` with a qualifying place name appended
(`_route_point_name`, 400 m radius constant), and the Mi-24P paired-ATGM pylon-halving rule
restricted to a CLSID frozenset instead of a name/family match, plus a `_MISSILE_POD_RE`
generalisation so the Ka-50's pod-prefixed Vikhr long name shortens correctly. The in-between WIP
commit ("drop the halving entirely") and its revert cancel out exactly — confirmed
`git diff ccfeda04 32ea477f -- mission-interpreter/src/miz/weapon_short_names.py` is empty.

Verified against `docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`'s "Clarification"
section (the superseding one): Mi-24P 2×9M114 on pylons 1,2,5,6 → 4 missiles; Ka-50 Vikhr 6×2 → 12;
rocket pods 20/pylon scale with every pylon carrying it. All three match the implemented rule and
are covered by new tests.

**Mutation/regression check on the regex generalisation**: ran `short_weapon_name` over every one
of the 186 entries in `miz.weapon_names.WEAPON_NAMES` before and after the `_MISSILE_POD_RE` change
— exactly one entry differs (`{A6FD14D3...}` Vikhr, the intended fix). No collateral mis-shortening
of any other table entry.

**CLSID-keyed halving, checked against the Convoy Hunt counter-example**: `total_round_count` now
keys the Mi-24P halving on `clsid in _MI24P_PAIRED_ATGM_CLSIDS`, never on a name/family match, so
the Ka-50's Vikhr (also nominally "ATGM") is correctly excluded. `{B919B0F4-7C25-455E-9A02-
CEA51DB895E3}` is confirmed against a real Mi-24P mission's loadout (per the implementation note
and `research/2026-12-07-briefing-fields-real-bytes.md`, which independently confirms
`{2x9M114_with_adapter}` appears as a real Mi-24P payload CLSID). `{2x9M120_Ataka_V}` /
`{2x9M120_Ataka_V_with_adapter}` are **not** independently confirmed against a real Mi-24P Ataka
loadout — the implementer flagged this honestly in the code comment, and it is not a new risk:
`git diff ccfeda04 5c800a9f` shows the net halving behaviour for these two CLSIDs is unchanged from
before this change (the prior name-based `_is_paired_atgm("ataka")` match already halved them); the
diff only makes the scoping mechanism more precise (CLSID vs. name) and documents the gap instead of
hiding it.

Waypoint-label consistency checked across all three renderers:
- `service/briefing_text.py`'s new `_waypoint_label` helper and `schema/briefing_facts.py`'s
  `_route_point_name` implement the same "always `WP<N>`, name appended only when qualifying" rule.
- `schema/pilot_brief_page.py` is unchanged — confirmed empty diff for this file across the range —
  because `_nav_table` is a pure passthrough of the already-fixed `from_place_name`/`to_place_name`
  fields; the implementation note's claim checks out.
- `static/index.html`'s new `waypointLabel()` JS helper mirrors the same rule and is rendered only
  via `el()`'s `text:` path, which sets `node.textContent` — confirmed no `innerHTML` use anywhere
  in the touched rendering code.

`_place_name`'s other call sites (departure field, bullseye, other flights' waypoints,
`_target_place_name`) are untouched — confirmed via diff; only `_build_nav_table`'s two call sites
were switched to `_route_point_name`.

`_named_within` rejects a non-finite `distance_m` via `math.isfinite` before comparing against the
radius — "sane values, always" compliance for a float newly read from the world-model HTTP response,
and it has a dedicated test (`test_route_point_name_nan_distance_never_qualifies`).

Priority order (airfield > runway > inside-settlement > nearest-settlement) matches the
acceptance doc's accepted worked example (WP0/WP5 → Kobuleti airfield, not the farther named
settlement) and is covered by a dedicated test for the tie-break case.

Checks run (mission-interpreter only, main checkout's `.venv`):
- `ruff format --check src tests`: pass (77 files)
- `ruff check src tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass, no issues, 48 source files
- `pytest tests -q`: 363 passed, 5 skipped

Tree is clean (`git status --porcelain` empty); no new files need staging.

### Required Fixes

None.

### Optional Refinements

- `{2x9M120_Ataka_V}` / `{2x9M120_Ataka_V_with_adapter}`'s Mi-24P-specific pairing is asserted in a
  code comment ("pydcs's own Mi-24P-specific variants") but has no corresponding dated entry in
  `mission-interpreter/research/` — unlike `{B919B0F4...}`/`{2x9M114_with_adapter}`, which trace to
  a real-bytes finding. Not a blocker (behaviour is unchanged from before this diff, and the gap is
  flagged in-line for whoever next has real Ataka-loadout bytes), but worth a short dated note in
  `research/` the next time this is touched, per the project's "no claim about DCS internals encoded
  as fact without a research/ entry" invariant — the comment currently carries the claim alone.

### Verdict
APPROVED

### Review Confidence
Full read — all touched files in the net diff read in full, regex change verified by mutation over
the entire weapon-name table (not just the diff), waypoint-label rule traced across all three
renderers, and the full checks suite run and passing.
