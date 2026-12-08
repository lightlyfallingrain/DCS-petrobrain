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

## Follow-up: "Hardpoints, pylons, stations" (2026-12-08, supersedes the halving section above)

Per the acceptance doc's final section, which supersedes every earlier count section above:
**no halving, for any aircraft** — the `.miz`/editor "pylon" 1-6 is itself a hardpoint, so the
total is simply the launcher's own per-launcher count × the number of hardpoints carrying it. A
new, separate change: on a Mi-24 only, the brief renumbers an ATGM launcher's hardpoints to
missile-station numbers and every other store's hardpoints to rack (pylon) numbers, per the
user's own left/right table.

### Files Changed
- `mission-interpreter/src/miz/weapon_short_names.py`:
  - `_MI24P_PAIRED_ATGM_CLSIDS` renamed `_MI24_ATGM_CLSIDS`, kept as a set but **no longer used for
    counting** — `total_round_count` dropped the halving branch entirely
    (`per_launcher * pylon_count`, unconditional, any CLSID, any aircraft). The set now exists only
    so `loadout_display_items` can tell an ATGM launcher from any other store for display
    purposes.
  - Added `_is_mi24` (gates on `ownship_unit_type.startswith("Mi-24")`), `_MI24_EDITOR_TO_RACK`
    (editor hardpoint → rack number, non-ATGM store) and `_MI24_EDITOR_TO_STATIONS` (editor
    hardpoint → missile-station pair, ATGM only) — the mapping tables from the user's own
    left/right table in the feedback doc.
  - **Mid-task correction, handled live**: the first version of these two tables carried a comment
    flagging "editor 1 = left wingtip" as an unverified assumption (no DCS install tree reachable
    from this worktree to check it against, and a mission-editor screenshot the user mentioned
    reads the opposite way on a front view). The coordinator relayed the user's explicit
    confirmation mid-task — *"the mission editor numbers the Mi-24 pylons 1-6 from left to right,
    with 1 and 6 the outer pylons"* (2026-12-08) — before this was committed, so the comments now
    cite that confirmation directly rather than carrying a caveat. No code logic changed, only the
    comment's epistemic status.
  - `loadout_display_items` gained an `ownship_unit_type: str | None = None` parameter (default
    keeps every existing caller's behaviour unchanged) and a new private helper `_mi24_numbering`
    that, only when `_is_mi24` is true, maps an item's editor hardpoint numbers through
    `_MI24_EDITOR_TO_STATIONS` (ATGM, unioned and sorted ascending across every hardpoint carrying
    it) or `_MI24_EDITOR_TO_RACK` (everything else, including an empty `<CLEAN>` pylon — a wingtip
    hardpoint has no rack number, so it silently drops out of that mapped set rather than erroring).
    Every non-Mi-24 caller, and a Mi-24 caller that passes no `ownship_unit_type`, is byte-for-byte
    unchanged: raw editor numbers, sorted.
- `mission-interpreter/src/service/briefing_text.py`: `_departure_lines` now reads
  `facts.get("ownship_unit_type")` once and threads it through `_loadout_lines` →
  `_loadout_items` → `loadout_display_items` (previously it was read only for the radio-preset
  lines further down). `_loadout_lines`/`_loadout_items` both gained the new parameter.
- `mission-interpreter/src/schema/pilot_brief_page.py`: `_loadout` gained an `ownship_unit_type`
  parameter, threaded from `build_pilot_brief_json`'s own `facts.get("ownship_unit_type")` (already
  read at that call site for the comms split) into `loadout_display_items`.
- Tests updated: the two existing tests that asserted the old Mi-24P halving
  (`test_schema_pilot_brief_page.py::test_loadout_totals_atgm_pylon_pairs_and_rocket_pods`, renamed
  `..._hardpoints_and_rocket_pods`; `test_service_briefing_text.py::
  test_loadout_prints_weapon_names_with_pylons_and_no_8000m_wind`) now expect the un-halved totals
  and their docstrings cite the superseding feedback section instead of the withdrawn halving
  reading.

### Tests Added
- `test_miz_weapon_short_names.py`: `test_total_round_count_mi24p_atgm_no_halving_csar`/
  `..._springfield` (the CSAR/"Springfield" worked examples, 8 and 4), `test_total_round_count_
  ub32_and_b8v20_examples` (64, 40 — the doc's own generic examples), plus five
  `loadout_display_items` tests: Mi-24 ATGM on CSAR's hardpoints (all 8 stations), Mi-24 ATGM on
  the "Springfield" hardpoints (stations 1,2,3,4 — the exact string the spec itself gives as an
  example), a Mi-24 non-ATGM rocket pod (rack numbering), a Mi-24 `<CLEAN>` wingtip pylon (drops to
  one rack number), a non-Mi-24 aircraft (Ka-50 Vikhr, editor numbers unchanged — the spec's own
  Convoy Hunt example), and the default (`ownship_unit_type` omitted) behaving like non-Mi-24.
- `test_service_briefing_text.py::test_loadout_prints_mi24_missile_stations_when_ownship_is_mi24` —
  the console renderer threads `ownship_unit_type` through, same "Springfield" example.
- `test_schema_pilot_brief_page.py::test_loadout_prints_mi24_missile_stations_when_ownship_is_mi24`
  — the LAN page's sibling test, identical loadout input, identical expected output string, proving
  both renderers produce the same text (the spec's "console and page both use the same output").

### Checks
(mission-interpreter/ only — no other subproject touched)
- `ruff format --check src tests`: pass (one file needed reformatting after the edits — fixed)
- `ruff check src tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass (run via the main checkout's venv, CWD set
  to this worktree's `mission-interpreter/`)
- `pytest tests -q`: 374 passed, 5 skipped

### Stored-reading replay (read-only, console renderer)

Replayed three stored readings from `~/dcs-petrobrain-mission-readings/` through
`render_pilot_briefing` directly against their own already-captured `briefing_facts` (no
re-derivation needed here, unlike the route-point-name fix above — this change is display-only over
data the readings already carry):

**"Springfield" — found by loadout shape (Shturm on hardpoints 1, 6; UB-32 on 2, 5), confirmed by
its own `own_callsign`: "Springfield11"** (reading directory
`fce7d9189fd43d94d589082fd5e61239ab1fbbd8dbdb60f7af4bd5d16af0ec15`, mission "SEE YOU, BEIRUT"):

```
  Loadout:
    - 4 x 9M114 Shturm (stations 1, 2, 3, 4)
    - 64 x S-5KO (pylons 1, 4)
```

Matches the spec's own worked example for this exact loadout shape verbatim.

**CSAR** (reading directory `37362d9f97addd7e26c7b4090d98d537188177e77396ff21dd83d00036dc67f1`,
9M120 Ataka on all four ATGM hardpoints 1, 2, 5, 6):

```
  Loadout:
    - 8 x 9M120 Ataka (stations 1, 2, 3, 4, 5, 6, 7, 8)
    - 40 x S-8OFP2 (pylons 2, 3)
```

8 missiles (2 × 4 hardpoints, no halving) across every one of the 8 missile stations, as the
mapping predicts when all four ATGM-capable hardpoints are loaded.

**Convoy Hunt** (reading directory
`a8a565e002c857afbd462e714607a38223d12b297d4117320f3b670df6a41c41`, Ka-50_3 ownship):

```
  Loadout:
    - 12 x 9M127 Vikhr (pylons 1, 4)
    - 40 x S-8OFP2 (pylons 2, 3)
    - <CLEAN> (pylons 5, 6)
```

Unchanged from the editor's own numbers, as expected for a non-Mi-24 airframe.

### Notable Discoveries
- The editor-1-is-left-wingtip mapping was flagged as unverified during implementation (no DCS
  install tree reachable from this worktree, and research notes in `aircraft-layer/research/`
  cover a different, unrelated pylon-numbering question — the `SHSCHO-KNOB-PTR` cockpit knob, not
  the mission editor). The user confirmed it directly mid-task before this was committed; see
  "Mid-task correction" above.
- `loadout_display_items` groups items by **short display name**, not CLSID — two different CLSIDs
  that render to the same short name (e.g. `{B919B0F4...}` and `{2x9M114_with_adapter}`, both "2 x
  9M114 Shturm") are merged into one line, using whichever CLSID happened to be seen last for
  `total_round_count`'s per-launcher lookup. Pre-existing behaviour, unchanged by this pass, but
  relevant to anyone debugging why a mixed-CLSID ATGM loadout (as several of the real readings
  above have) still produces a single correct line.
