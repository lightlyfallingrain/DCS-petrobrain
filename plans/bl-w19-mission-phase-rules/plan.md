# BL-W19 — mission phase + last waypoint for Lua rules: plan

Role: Architect. Baseline `370cd827`.

## Goal

Expose live mission phase and last-reached waypoint to Lua rules (`param.*` + two
`when.trigger` triggers), per `explore-notes.md` U1–U6. Fix the two correctness bugs
(`alignment.md` F1/U3, F4) that would otherwise ship with it, and settle F3/F7 which were
left to this stage.

## Scope

- `param.mission_phase()` → `"departure"` | `"return"` | `nil`.
- `param.waypoint_reached()` → last index reached on Petrovich's **held** waypoint list
  (`runner.waypoints`), or `nil`.
- Two new `EffectorTrigger` members: `mission-phase-change`, `waypoint-reached`.
- Same-base ramp fix (U3), tracker-rebuild regression fix (F4), `WAYPOINT_CAPTURE_RADIUS_M`
  moved to the bounded tuning mechanism (F7).
- Docs: `config/rules/README.md` param table + trigger rules section,
  `config/sequences/triggers.md` (regenerated, not hand-edited).

## Non-scope

New phase names, brain's `get_situation` (F8 — stays open, separate ticket), changing the
capture radius's value, fixing air-start/adopted-mission phase availability (F3, resolved
below as a documented `nil`, not a fix — it needs mission-interpreter to produce phases
without a full ground briefing, a mission-interpreter change, not this work).

## Design

### F3 — air start / adopted mission

`mission_phase_tracker` is only ever built from a *full* MI reading (`body.py` ~4167), which
only arrives from a ground-start briefing (`briefing.py` `run_full`). Air starts and adopted
missions load the route only, so the tracker is never built and `current_phase()` is
unreachable. Resolution: `param.mission_phase()` returns `nil` in this case — same posture as
every other `param.*` that degrades to `nil` before its data exists (`ground_speed_kmh`,
`hover`). Document it in the README as a known limit, not a bug: mission-interpreter has no
phases to offer without the full reading.

### `param.mission_phase()`

Reads `runner.mission_phase_tracker.current_phase()` (via a new `ActionContext` field,
`mission_phase: Callable[[], str | None]`, built in `body.py` the same way `theatre` is):
`None` tracker or `None` phase → `nil`; else the phase's `name.lower()` (`"DEPARTURE"` →
`"departure"`). No new phase names (non-scope).

### `param.waypoint_reached()` — held-list tracking (U6)

The mission-file tracker indexes the `.miz` route; `waypoint.get`/`fly_to` index
`runner.waypoints` (the held list, replaced wholesale by MI's Send, each replacement bumping
`runner.waypoints.snapshot()`'s generation — confirmed in `_on_waypoints_changed`). A second,
independent tracker is needed: a small `HeldWaypointReachedTracker` (new, in `body.py` or a
new `belief/waypoint_reached.py`) holding `last_reached_index: int = -1` and
`last_generation: int | None`. Each poll (same call site as `mission_phase_tracker.update`):

1. If `runner.waypoints.snapshot()`'s generation differs from `last_generation`, reset
   `last_reached_index = -1` and store the new generation (U6: a Send renumbers, so the old
   index means nothing against the new list — never carried forward).
2. Otherwise run the same "highest not-yet-reached point within
   `WAYPOINT_CAPTURE_RADIUS_M`" scan as `MissionPhaseTracker.update`, over
   `runner.waypoints`' current entries (`x`, `z`), monotonic within one generation.

`param.waypoint_reached()` reads it: `-1` → `nil`, else the index. This is a distinct notion
of "reached" (held list) from `mission_phase`'s (`.miz` route) — kept separate rather than
unified, per U6's explicit split; same capture radius constant, reused, not duplicated.

### U3 — same-base ramp fix

Bug: `MissionPhaseTracker.update()` jumps to the *highest* in-range waypoint every poll. On a
mission that starts and ends at the same base, the landing waypoint is within
`WAYPOINT_CAPTURE_RADIUS_M` at spawn, so `last_reached_waypoint_index` jumps straight to it
and `"departure"` never appears.

Fix (smallest sufficient, keeps the existing poll-gap skip for everything else): add
`has_departed: bool = False` to `MissionPhaseTracker`. Let `departure_index` be the lowest
`waypoint_index` among `data.phases` named `"DEPARTURE"` (or the lowest phase overall if that
name is absent — defensive, not expected). Each `update()`:

- If not yet `has_departed`, check whether `position` is now **outside**
  `WAYPOINT_CAPTURE_RADIUS_M` of the route point at `departure_index`; if so, set
  `has_departed = True`.
- A route point with `index > departure_index` is only a candidate for
  `last_reached_waypoint_index` once `has_departed` is true. Points with `index <=
  departure_index` are unaffected (unblocked from spawn, as today).

This leaves the existing "jump past a skipped intermediate waypoint" behaviour intact once
airborne-and-away; it only blocks the one case that was wrong — a same-base landing point
being reachable before departure. No `data.phases` → unaffected (tracker already degrades to
`current_phase() is None` regardless).

### F4 — tracker-rebuild regression

Bug: `body.py`'s rebuild (~4167) replaces `runner.mission_phase_tracker` wholesale, resetting
`last_reached_waypoint_index` to `-1`, whenever **either** `route` or `phases` changes versus
the previous reading. In practice `phases` typically arrives later than `route` (full reading
vs. route-only), so the rebuild on "phases newly populated, route unchanged" throws away
progress already made against the unchanged route — `waypoint_reached()` can visibly step
back.

Fix: split the one rebuild condition into two. If `route` is unchanged but only `phases`
changed, build the new tracker with `last_reached_waypoint_index` carried forward from the
old tracker (same route, same index space — safe to carry). Reset to `-1` only when `route`
itself changed (a genuinely new index space, nothing to carry).

### Triggers (U1, U4, U5)

Add `EffectorTrigger.MISSION_PHASE_CHANGE = "mission-phase-change"` and
`EffectorTrigger.WAYPOINT_REACHED = "waypoint-reached"`, each with a `TRIGGER_INFO` entry
("every time" cardinality, like `seat-pilot`). Fired from the same per-poll block in
`body.py` that fires `CONTROLS_TO_PLAYER`/`HOVER_STOP` etc., via two new edge functions
(alongside `controls_to_player_edge` et al., same file convention):

- `mission_phase_change_edge(prev: str | None, new: str | None) -> bool`: `True` iff `new is
  not None and new != prev`. A `None` result (including the silent reset on mission restart,
  U4) never fires — only an arriving or differing phase does, which covers `nil → "departure"`
  (first fire, U4) and `"departure" → "return"` uniformly.
- `waypoint_reached_change_edge(prev: int | None, new: int | None) -> bool`: same shape,
  over the held-list tracker's `-1`-as-`None` value, firing once per real advance **and**
  once again after a Send resets and a new index is first reached (U6 — a fresh generation is
  a fresh "no waypoint reached yet" starting point).

Both read `param.mission_phase()` / `param.waypoint_reached()` inside the handler, same as
every other trigger (`hover-stop` → `param.hover_end()`). Role semantics: `any` is valid for
both (phase/waypoint are not seat-dependent); rule files choose `pilot`/`copilot`/`any` as
usual.

### F7 — tuning

Move `WAYPOINT_CAPTURE_RADIUS_M` in `belief/mission_phase.py` from a plain `Final[float]` to
`tuning.real("belief.mission_phase.WAYPOINT_CAPTURE_RADIUS_M", 3000.0, lo=500.0, hi=10000.0,
status="uncalibrated")` — same value, same "placeholder, not validated" posture the docstring
already states, now the bounded mechanism's job to say so. The held-list tracker (new code)
imports and reuses this same constant — never a second copy.

## Stages

1. `tuning.py`: add the key (or confirm `real()` covers it with no change needed) — check
   `config/defaults.toml` generation step.
2. `belief/mission_phase.py`: `WAYPOINT_CAPTURE_RADIUS_M` → `tuning.real`; add `has_departed`
   U3 fix to `MissionPhaseTracker`.
3. `body.py`: split the rebuild condition (F4); add `HeldWaypointReachedTracker` (or inline
   equivalent) and wire it into the same poll path as `mission_phase_tracker.update`; add
   `ActionContext.mission_phase`/`waypoint_reached` closures; wire the two new trigger fires
   with their edge functions next to the existing ones (~7470–7530 block).
4. `belief/effector_sequences.py`: two new `EffectorTrigger` members + `TRIGGER_INFO` entries.
5. `rules/actions.py`: `PARAMS["mission_phase"]`, `PARAMS["waypoint_reached"]`.
6. Regenerate `config/sequences/triggers.md` (`tools/render_triggers.py --write`); update
   `config/rules/README.md`'s param table and trigger-rules section by hand.
7. `tools/check_rules.py`: confirm its generic dry-run (Stage 4/5 docstring) already exercises
   the two new triggers/params with no special-casing; add one if the throwaway `CrewConsole`
   needs a non-`None` tracker to avoid a trivially-skipped branch.

## Tests / verification

- Unit: `MissionPhaseTracker` — same-base fixture (route where wp0 and wpN coincide within
  radius) now reads `None`→`DEPARTURE` before `RETURN`; existing poll-gap-skip test still
  passes unchanged.
- Unit: rebuild-preserves-index fixture — phases arrive after route with ownship already past
  waypoint 0; `last_reached_waypoint_index` does not drop to `-1`.
- Unit: held-list tracker — advance, a Send (generation bump) resets to `nil`, then a fresh
  advance on the new list.
- Unit: edge functions — `nil→"departure"` fires once; same-value poll does not re-fire;
  restart (`new=None`) does not fire.
- `tools/check_rules.py` clean run over `config/rules/`.
- `pytest` body-layer fast suite for touched modules; full suite at DoD.

## Risks

- Picking `departure_index` from phase data assumes `"DEPARTURE"` is always present when any
  phase is — true today (mission-interpreter's only two names); if that stops holding, the
  fallback (lowest phase) degrades gracefully, not silently wrong.
- Two independently-radiused "reached" notions (route vs. held list) read the same constant
  but walk different lists — kept deliberately separate per U6, documented at both trackers so
  a future reader doesn't try to unify them.

## U-ID coverage

U1 read+trigger — both params + both triggers. U2 phase+waypoint shape — as specified. U3
same-base fix — `has_departed` gating. U4 first-fire/restart-silent — edge function shape. U5
waypoint trigger — `waypoint-reached`. U6 held-list + generation reset — `HeldWaypointReachedTracker`.

## Decisions Requiring User Input

None — F1/F2/F3/F4/F5/F6/F7 are all resolved above within U1–U6's accepted shape; F8 (brain
closure) was already left to the user to decide at close, not a design question.
