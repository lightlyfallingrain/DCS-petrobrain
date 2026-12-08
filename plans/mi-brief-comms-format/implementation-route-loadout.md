### Implementation Summary

Route/nav-leg waypoint labels (always `WP<N>`, place name appended only when the waypoint
qualifies) and loadout round counts (Mi-24P paired-ATGM halving restored and restricted to the
Mi-24P's own CLSIDs; the Ka-50's APU-6 Vikhr pod fixed to print its short name and its correct
total), per `docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`.

**Mid-task spec changes, in order:** (1) drop the Mi-24P halving entirely (uniform per-launcher ×
pylon-count rule) — implemented, then held before completion; (2) reverted via `git revert` on
instruction, with the user's final clarification restoring the Mi-24P halving but keyed on specific
CLSIDs rather than a generic "ATGM" name match, so the Ka-50's Vikhr (no separate pylon concept —
pylon == hardpoint there) is never halved.

### Files Changed
- `mission-interpreter/src/miz/weapon_short_names.py`:
  - `_is_paired_atgm`/`_ATGM_MARKER_RE`/`_PAIRED_ATGM_FAMILIES` (generic name-based match) replaced
    with `_MI24P_PAIRED_ATGM_CLSIDS`, a hand-maintained frozenset of the Mi-24P's own paired-rack
    CLSIDs (`{B919B0F4...}` confirmed from a real Mi-24P mission; the `_with_adapter` variants and
    `{2x9M120_Ataka_V}` kept per an existing test, flagged in the comment as not independently
    confirmed against a real Mi-24P Ataka loadout). `total_round_count` now keys the halving on
    `clsid in _MI24P_PAIRED_ATGM_CLSIDS`, never on the weapon's long name.
  - `_MISSILE_POD_RE` generalised to accept an optional leading `"<pod> - "` prefix, so the Ka-50's
    `"APU-6 - 6 x 9M127 Vikhr - ATGM, LOSBR, Tandem HEAT/Frag"` now matches the same one rule as the
    bare `"<N> x <name> - ATGM, ..."` shape, instead of falling through to the long name verbatim.
  - Fixed the docstring comment that claimed `loadout`'s one call site is "reachable exclusively
    from ownship's own loadout, and this project's ownship is always a Mi-24P" — the Convoy Hunt
    mission's Ka-50 ownship is the confirmed counter-example.
- `mission-interpreter/src/schema/briefing_facts.py`:
  - Added `_WAYPOINT_LABEL_RADIUS_M = 400.0` (named constant, comment cites the feedback doc's "a
    few hundred metres").
  - Added `_named_within`/`_route_point_name`: the qualification rule — inside a settlement
    (`inside_settlement`, whose `distance_m` `describe_position` always forces to `0.0`), or within
    400 m of `nearest_settlement`/`nearest_airfield`/`nearest_runway` (`nearest_runway`'s own name
    field is `airfield_name`, not `name` — handled explicitly). Airfield/runway wins over settlement
    when both qualify. A non-finite `distance_m` never qualifies (`math.isfinite`, "sane values,
    always").
  - `NavLeg.from_place_name`/`.to_place_name` now come from `_route_point_name`, not `_place_name` —
    docstring updated to state the label is always `WP<N>`, this field only ever appends a name.
    `_place_name` itself is unchanged and still backs `_departure_field_name`/`_bullseye_name`/
    `_build_waypoints` (other flights)/`_target_place_name`, none of which are in scope.
- `mission-interpreter/src/service/briefing_text.py`: `_nav_table_lines` now always renders
  `WP<index>`, with the qualifying name appended via a new `_waypoint_label` helper — replaces the
  old `leg.get("from_place_name") or f"WP{index}"` fallback, which let a place name stand in for the
  waypoint number entirely.
- `mission-interpreter/static/index.html`: added a `waypointLabel(index, name)` JS helper and used
  it in `renderNavTable`'s From/To columns, same rule as the console renderer.
- `mission-interpreter/src/schema/pilot_brief_page.py`: **no change** — `_nav_table` is a pure
  passthrough of `from_place_name`/`to_place_name`/`from_index`/`to_index`, so the already-upstream
  `_route_point_name` change reaches the LAN page with no edit needed here.
- Tests: `tests/test_miz_weapon_short_names.py`, `tests/test_schema_briefing_facts.py`,
  `tests/test_service_briefing_text.py` (see below). `tests/test_schema_pilot_brief_page.py`
  unchanged — its loadout test already asserted the Mi-24P's correct 4-missile total, which the
  CLSID-keyed halving still produces.

### Tests Added
- `test_miz_weapon_short_names.py::test_pod_prefixed_missile_pod_drops_the_pod_name_too` — the
  Vikhr's pod-prefixed long name shortens to `"6 x 9M127 Vikhr"`.
- `test_miz_weapon_short_names.py::test_total_round_count_rocket_pods_scale_with_every_pylon` — 4
  pods of a 20-round pod is 80 (the user's own "carrying 4 pods gives 80 rockets").
- `test_miz_weapon_short_names.py::test_total_round_count_ka50_vikhr_is_not_halved` — the Ka-50's
  APU-6 on 2 pylons is `6 * 2 == 12`, not halved.
- `test_schema_briefing_facts.py`: six new tests on `_route_point_name` directly — inside a
  settlement, within 400 m, beyond 400 m (does not qualify), airfield preferred over a settlement
  that also qualifies, `nearest_runway`'s `airfield_name` field, and a NaN `distance_m` never
  qualifying.
- Updated `_FakeWorldModelClient.get_describe_position` (same file) to carry a `distance_m` on its
  `nearest_settlement` stub — it previously had none, which the new `_route_point_name` rule treats
  as never qualifying; `_place_name` (every other caller of this fake) ignores `distance_m`
  entirely, so this is not a behaviour change for any other test.
- Updated `test_service_briefing_text.py::test_rescue_angels_worked_example_sections_in_order`'s one
  assertion to the new always-`WP<N>` rendering (`"WP0 Taftanaz -> ... -> WP1 Reyhanli area"`).

### Checks
(mission-interpreter/ only — no other subproject touched)
- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass (run via the main checkout's venv, CWD set
  to this worktree's `mission-interpreter/`, since this worktree has no `.venv` of its own)
- `pytest tests -q`: 363 passed, 5 skipped (full subproject suite — `fast-tests.sh` itself can't run
  here, it expects `mission-interpreter/.venv/bin/pytest` inside the worktree, which doesn't exist;
  ran the full suite directly against the main checkout's venv instead, which is a superset)

### Convoy Hunt replay (read-only, stored reading)

Replayed `~/dcs-petrobrain-mission-readings/a8a565e...41/understanding.json` (the Ka-50 Convoy Hunt
reading) through `_route_point_name` directly against each route point's already-captured
`world_ref.position` (the stored `nav_table`'s own `from_place_name`/`to_place_name` predate this
fix, so re-deriving them is the only way to exercise the real rule against real data), then through
`render_pilot_briefing`:

```
Route:
  WP0 Kobuleti -> 70°, 5.8 km -> WP1 Ozurgeti
  WP1 Ozurgeti -> 163°, 8.8 km -> WP2
  WP2 -> 232°, 11.7 km -> WP3
  WP3 -> 340°, 12.4 km -> WP4
  WP4 -> 70°, 5.8 km -> WP5 Kobuleti

Loadout:
  - 12 x 9M127 Vikhr (pylons 1, 4)
  - 40 x S-8OFP2 (pylons 2, 3)
  - <CLEAN> (pylons 5, 6)
```

Matches the acceptance doc's accepted expectation exactly: WP0/WP5 → Kobuleti (airfield, 242 m);
WP1 → Ozurgeti (settlement, 108 m, the known OSM-data fault accepted for this change); WP2/WP3/WP4 →
plain (WP3's nearest named settlement is 1.7 km away, too far; WP4's nearest settlement within range
is unnamed). Loadout: Vikhr 6 × 2 = 12 with the short name; S-8OFP2 20 × 2 = 40, unchanged.

### Notable Discoveries
- The Mi-24P's pylon-pairing CLSID set could not be independently verified against pydcs source
  (not vendored in this subproject, per its own "no pydcs dependency" decision) — `{2x9M120_Ataka_V}`
  (no `_with_adapter` suffix) is kept in `_MI24P_PAIRED_ATGM_CLSIDS` only because an existing test
  already asserted it halves; it is not confirmed against a real Mi-24P Ataka loadout the way
  `{B919B0F4...}` is. Flagged in the code comment for whoever next touches this with real bytes.
- No comments were pruned this pass — the touched blocks were either new or already cited their
  dates/sources correctly (the one stale comment, the "ownship is always a Mi-24P" line, was
  corrected rather than deleted since the surrounding reasoning is still otherwise accurate).
