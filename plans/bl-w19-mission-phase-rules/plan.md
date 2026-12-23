# BL-W19 — mission phase + last waypoint for Lua rules: plan

Role: Architect. Baseline `370cd827`.

## Goal

Expose live mission phase and last-reached waypoint to Lua rules (`param.*` + two
`when.trigger` triggers), per `explore-notes.md` U1–U6, fixing the correctness bugs
(`alignment.md` F1/U3, F4) that would otherwise ship with it, and settling F3/F7.

## Scope

- `param.mission_phase()` → `"departure"` | `"return"` | `nil`.
- `param.waypoint_reached()` → last index reached on Petrovich's **held** waypoint list
  (`runner.waypoints`), or `nil`.
- Two new `EffectorTrigger` members: `mission-phase-change`, `waypoint-reached`.
- Same-base ramp fix (U3, both trackers), tracker-rebuild regression fix (F4),
  `WAYPOINT_CAPTURE_RADIUS_M` moved to the bounded tuning mechanism (F7).
- Docs: `config/rules/README.md` param table + trigger rules section,
  `config/sequences/triggers.md` (regenerated, not hand-edited).

## Non-scope

New phase names, brain's `get_situation` (F8 — stays open), changing the capture radius's
value, fixing air-start/adopted-mission phase availability (F3 — resolved below as a
documented `nil`, needing a mission-interpreter change, not this work).

## Design

### F3 — air start / adopted mission

`mission_phase_tracker` is only built from a *full* MI reading (`body.py` ~4167), from a
ground-start briefing. Air starts and adopted missions load the route only, so the tracker is
never built. Resolution: `param.mission_phase()` returns `nil` — same posture as every
`param.*` that degrades to `nil` before its data exists. Document in the README as a known
limit: mission-interpreter has no phases without the full reading.

### `param.mission_phase()`

Reads `runner.mission_phase_tracker.current_phase()` (via a new `ActionContext` field,
`mission_phase: Callable[[], str | None]`, built in `body.py` the same way `theatre` is):
`None` tracker or `None` phase → `nil`; else the phase's `name.lower()` (`"DEPARTURE"` →
`"departure"`). No new phase names (non-scope).

### U3 — same-base ramp fix, and the shared scan (covers both trackers)

Bug: the "jump to the *highest* in-range point" scan registers a coincident start/end point at
spawn before any real departure. Fixing only `MissionPhaseTracker` is not sufficient: the
held-list tracker below (U6) runs the identical scan over the held list, which usually
*starts out* as the same `.miz` route (`_load_route_waypoints` loads it onto
`runner.waypoints` too), so it has the same coincidence — `waypoint_reached()` would jump to
the last index on the ramp and `waypoint-reached` would fire there, never advancing
meaningfully afterwards. U3's fix covers both, as one shared gated scan, never two copies:
`scan_reached(points, position, last_reached_index, departed, gate_index, radius_m) ->
(new_last_reached_index, new_departed)`, `points` being `(index, x, y)` tuples,
`last_reached_index` starting at `-1`, `gate_index` naming the "start" point.

- Not yet `departed`: once `position` is **outside** `radius_m` of the point at `gate_index`
  (if present), flip `departed = True`. No such point found → treat `departed` as already
  `True` (nothing to gate against — defensive, not expected).
- A point with `index > gate_index` is only a scan candidate once `departed` is `True`; points
  with `index <= gate_index` are unaffected (reachable from spawn — this is what lets the
  *first* real phase/waypoint still fire there, see below).
- Otherwise: unchanged "highest not-yet-reached point within `radius_m`" scan, monotonic.

**`MissionPhaseTracker`** (`.miz` route): adds `has_departed: bool = False`; `gate_index` is
the lowest `waypoint_index` among `data.phases` named `"DEPARTURE"` (or the lowest phase
overall if absent — defensive). `update()` becomes a thin call to `scan_reached` over
`data.route`. No `data.phases` → unaffected (`current_phase()` already degrades to `None`).
This leaves the existing poll-gap-skip behaviour intact once airborne-and-away; it only
blocks the one case that was wrong — a same-base landing point reachable before departure.

### `param.waypoint_reached()` — held-list tracking (U6), same gating

The mission-file tracker indexes the `.miz` route; `waypoint.get`/`fly_to` index
`runner.waypoints` (the held list, replaced wholesale by MI's Send, each replacement bumping
`runner.waypoints.snapshot()`'s generation — confirmed in `_on_waypoints_changed`). A second,
independent tracker is needed: a small `HeldWaypointReachedTracker` (new, in `body.py` or a
new `belief/waypoint_reached.py`) holding `last_reached_index: int = -1`,
`departed: bool = False` and `last_generation: int | None`. Each poll (same call site as
`mission_phase_tracker.update`):

1. If `runner.waypoints.snapshot()`'s generation differs from `last_generation`: reset both
   `last_reached_index = -1` and `departed = False`, then store the new generation (U6: a Send
   renumbers, so the old index — and the old gate, anchored on the *old* list's index 0 — mean
   nothing against the new list). The held list's **gate point is its own index 0**, read
   fresh from whichever list is current — the held-list analogue of the mission file's
   `DEPARTURE`-phase anchor. A Send while airborne, away from the new WP0 (the normal case),
   clears the gate on the very next poll — `position` is already outside its radius, no
   visible delay. The gate only holds back anything if the new WP0 is in range at Send time,
   the same coincidence U3 guards against, now on this list too.
2. Otherwise call the same shared `scan_reached` (not a second copy) over
   `runner.waypoints`' current entries (`x`, `z`), with `gate_index=0`.

`param.waypoint_reached()` reads it: `-1` → `nil`, else the index. Reaching WP0 itself at
spawn **does** register (index `0 <= gate_index`, unblocked, same as the mission-file side),
so `nil → 0` **does** fire `waypoint-reached` — consistent with U4's "first phase fires
once" rule applied to the waypoint trigger.

Kept as a distinct notion of "reached" (per U6's split) — same radius and scan, never a
second copy.

### F4 — tracker-rebuild regression

Bug: `body.py`'s rebuild (~4167) replaces `runner.mission_phase_tracker` wholesale, resetting
`last_reached_waypoint_index`/`has_departed` to zero, whenever **either** `route` or `phases`
changes. `phases` typically arrives later than `route`, so "phases newly populated, route
unchanged" throws away progress already made — `waypoint_reached()` can visibly step back.

Fix: split the rebuild condition in two. If `route` is unchanged but only `phases` changed,
carry both fields forward from the old tracker (same index space — safe). Reset only when
`route` itself changed (a genuinely new index space, nothing to carry).

### Triggers (U1, U4, U5)

Add `EffectorTrigger.MISSION_PHASE_CHANGE = "mission-phase-change"` and
`EffectorTrigger.WAYPOINT_REACHED = "waypoint-reached"`, each with a `TRIGGER_INFO` entry
("every time" cardinality, like `seat-pilot`). Fired from the same per-poll block in
`body.py` that fires `CONTROLS_TO_PLAYER`/`HOVER_STOP`, via two new edge functions (alongside
`controls_to_player_edge` et al., same convention): `edge(prev, new) -> bool` is `True` iff
`new is not None and new != prev`, for both the phase name and the (held-list) index. A
`None` result — including the silent reset on mission restart (U4) or a Send (U6) — never
fires; only an arriving or differing value does, covering `nil → "departure"`/`nil → 0`
(first fire) and later changes uniformly, and re-firing cleanly after a Send resets the
held-list tracker. Handlers read `param.mission_phase()`/`param.waypoint_reached()` inside the
handler, same as `hover-stop` reads `param.hover_end()`. Role `any` is valid for both
(neither is seat-dependent); rule files still choose `pilot`/`copilot`/`any` as usual.

### F7 — tuning

Move `WAYPOINT_CAPTURE_RADIUS_M` from a plain `Final[float]` to `tuning.real(
"belief.mission_phase.WAYPOINT_CAPTURE_RADIUS_M", 3000.0, lo=500.0, hi=10000.0,
status="uncalibrated")` — same value, same placeholder posture the docstring already states,
now the tuning mechanism's job. The held-list tracker reuses this constant, never a copy.

## Stages

1. `belief/mission_phase.py`: radius → `tuning.real` (F7); add shared `scan_reached` (U3) and
   switch `MissionPhaseTracker.update()` to it.
2. `body.py`: split the rebuild condition (F4); add `HeldWaypointReachedTracker` on the same
   `scan_reached` import, wired into the same poll path, with its generation-triggered
   `departed` reset; add `ActionContext.mission_phase`/`waypoint_reached` closures; wire the
   two trigger fires with edge functions next to the existing ones (~7470–7530).
3. `belief/effector_sequences.py`: two `EffectorTrigger` members + `TRIGGER_INFO` entries.
4. `rules/actions.py`: `PARAMS["mission_phase"]`, `PARAMS["waypoint_reached"]`.
5. Regenerate `config/sequences/triggers.md`; update `config/rules/README.md`'s param table
   and trigger section by hand.
6. `tools/check_rules.py`: confirm its generic dry-run covers the new triggers/params; add
   coverage if the throwaway `CrewConsole` needs a non-`None` tracker to reach the branch.

## Tests / verification

- `scan_reached`: a coincident gate/later point stays blocked until `departed` flips; once
  departed, poll-gap-skip still works.
- `MissionPhaseTracker`: same-base route (wp0/wpN coincide) reads `None`→`DEPARTURE` before
  `RETURN`; existing poll-gap-skip test passes unchanged.
- Rebuild-preserves-index: phases arrive after route with ownship already past waypoint 0;
  `last_reached_waypoint_index` does not drop to `-1`.
- Held-list tracker: same-base held list does not jump to the last index at spawn; WP0
  registers (fires `waypoint-reached(0)`); a Send resets both `last_reached_index` and
  `departed`, and the new list's WP0 gates the same way.
- Edge functions: `nil→"departure"` fires once; same-value poll does not re-fire; restart
  (`new=None`) does not fire.
- `tools/check_rules.py` clean; `pytest` fast suite for touched modules, full suite at DoD.

## Risks

- `gate_index` assumes `"DEPARTURE"` is always present when any phase is — true today
  (mission-interpreter's only two names); the fallback (lowest phase) degrades gracefully if
  not.
- Route and held-list "reached" share `scan_reached` and the radius but walk different lists
  with different gate points (`DEPARTURE`'s index vs. held-list index 0) — kept deliberately
  separate per U6; documented so a future reader unifies only the scan logic, not the lists.

## U-ID coverage

U1 — both params + both triggers. U2 — phase+waypoint shape as specified. U3 — shared
`scan_reached` gate, applied to both trackers. U4 — edge function shape; WP0/first-phase both
allowed to fire at spawn. U5 — `waypoint-reached`. U6 — `HeldWaypointReachedTracker`, gated on
its own WP0, `departed` reset alongside the index on every Send.

## Decisions Requiring User Input

None — F1/F2/F3/F4/F5/F6/F7 are all resolved above within U1–U6's accepted shape; F8 (brain
closure) was already left to the user to decide at close, not a design question.
