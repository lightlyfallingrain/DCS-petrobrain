---
name: one-law-ground-stage4-findings
description: BL-B154 amendment 9 (Stage 4 ground, 2026-12-06, DCS video game add-on) - no recorded terrain profile with relief exists on disk; the one law's sharing lends no speed for height; a waiting plan clock deadlocks once the goal moves and a protective need holds the aircraft off it; where the world-model store and its venv are for terrain profiles
metadata:
  type: project
---

Planning Stage 4 (ground ahead, radar altitude following) of the one flight law turned up four
things a later pass would otherwise rediscover.

1. **"Replay the recorded terrain profiles" named data that does not exist.** The Stage 4 row
   (amendment 2a) said so for two days. Reading every trace in `docs/acceptance/logs-2026-11-24` to
   `-12-01`: only s14a/b/c and s15a carry `h_m`, each over 3 m to 7 m of relief. The ground under a
   trace is `integral(v_u) - h_m` against `integral(vg)`; one short script answers it.
2. **`M.share_lift` scales a wanted acceleration toward zero and no further**, so a *held* speed
   lends nothing for a climb, although 1.4 and section 4 of the plan say "speed lends up to 10 %"
   and "the nose target comes up". With the collective at its top the law as built has no answer to
   rising ground. Measured climb at 250 km/h is 6.2 m/s (card 3), so 9 % is the steepest ground it
   follows there.
3. **A plan clock that waits (D6-2) deadlocks when its goal moves and something else holds the
   aircraft off the plan.** The clock's "ahead" comes from the sign of the plan's own rate; stopped
   while sinking, it keeps that sign at zero pace. With the floor's need holding the aircraft above
   it, the plan never runs again. A plan-level bench on real ground found it (135 s low); it cannot
   show over the sea at 500 m, where every card until then flew. The one-line cure: a plan whose
   rate points away from its goal does not wait. A first cure (direction from goal minus aircraft)
   made the opposite deadlock, 370 m high; bench both ways before writing one down.
4. **Terrain profiles for a card:** the full store is `/Users/sg/dcs-petrobrain-world-models/
   syria-full.sqlite` (not under `world-model/data/`, which holds only caches and one small
   region); grid `elevation`, SRTM, 500 m. Run with `world-model/.venv/bin/python` (numpy, pyproj),
   `coordinates.wgs84_to_dcs("Syria", lat, lon)` then `store.reader.sample_grid`. DCS x is north,
   z is east. It is external data: say so beside every number.

**Why:** each cost an hour here; (2) and (3) are interactions between amendments that were each
sound alone, the shape the whole-plan check exists for.

**How to apply:** before planning on "recorded X", list the files and measure X in them. Before
adding a moving goal or a protective input to a reference that waits, bench the pair on a profile
where the protection binds. When a plan says "A lends to B", read the function and check the sign
it can reach. Related: [[project_one_law_lift_lost_to_vertical_speed]] (a clock on a rate can stop
for good), [[feedback_relay_facts_not_control_quantities_across_latency]],
[[feedback_deadband_on_a_trigger_is_not_a_deadband_on_the_loop]].
