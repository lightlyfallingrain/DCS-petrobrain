---
name: project_mi8_mgrs_double_fetch
description: MI-8 pilot-brief-page MGRS fields re-fetch describe_position for a coordinate MI-2's own enrichment pass already resolved -- a real redundant-query pattern, not hypothetical
metadata:
  type: project
---

Found 2026-12-08 reviewing `feature/mi-brief-prose` (MI-8) Stages 0-6 — a concrete instance of
"redundant queries" worth watching for elsewhere in this subproject, since it is an easy pattern to
reintroduce: a new field is wired as a *fresh* `world_client.get_describe_position(x, y)` call when
the exact coordinate was already resolved during MI-2's `enrich_mission` pass and the raw JSON
(including the field being added) is already sitting on the `WorldRef` in hand.

Two sites in `mission-interpreter/src/schema/briefing_facts.py`, both calling the new `_mgrs_for`
helper: `_build_nav_table` (per nav leg, against `points[index+1].point`, which is the *same*
coordinate `points[index+1].world_ref.position` was built from in `enrich.py`'s route-point walk)
and `_build_friendly_ground` (per own-side vehicle/ship group, against `raw_group.units[0]`, the
same first-unit coordinate `EnrichedGroup.world_ref` was built from in `enrich.py`'s group walk —
`enrich.py:104`). `WorldModelClient.get_describe_position` has no caching, so every one of these is
a real extra 136.8 ms-mean HTTP+DB round trip (`world-model/research/2026-10-05-performance-
review.md`) for a value already in memory.

On the real CSAR mission this was small (1 nav leg + 5 ground groups = 6 calls, ~820 ms) because
that mission's own route is only 2 waypoints and it has only 5 own-side vehicle/ship groups — but
both counts are mission-specific and not bounded by the code, so a longer transit route or a denser
ground-forces mission scales this for free with zero benefit, since the fix is strictly cheaper
than the code written (read `.world_ref.position.get("mgrs")` off the object already in the loop,
no network call at all).

**Pattern to check for next time a new per-coordinate field is added anywhere in this pipeline**:
before writing `world_client.get_describe_position(x, y)` for *any* coordinate, check whether that
coordinate already has a `WorldRef` from an earlier enrichment pass (`world_enrich/enrich.py`'s
route-point and group-representative-position walks are the two existing sources) — the raw JSON
on `WorldRef.position` already carries every `describe_position` field, `mgrs` included, not just
the ones an earlier stage happened to read out of it.
