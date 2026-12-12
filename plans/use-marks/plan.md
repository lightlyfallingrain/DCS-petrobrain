# BL-20 — Use marks: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

### Goal

Two new standing commands that consume a mark (`[[BL-19]]`): **"scan mark N [radius D]"** —
Petrovich searches a circle of ground around mark N at once, then keeps it watched, revisiting
periodically — and **"fly to mark N"** — while Petrovich has the controls, he steers the short way
to mark N and flies over it, heading only.

Every decision below that the user already settled is cited from `plans/use-marks/alignment.md`
("Settled"/"Answers (user, 2026-12-11)") rather than re-argued.

**Effort/value note, per role instructions step 1a.** This is architecturally non-trivial — a new
world-anchored (not body- or compass-relative) bounded search, a periodic revisit scheduler
sharing one `bounded_look` slot, a DCS terrain-probe budget already shared with
`[[BL-B111]]`'s expected-area checks, and a continuous heading-follow goal that must survive a
mode switch and not fight the one-shot goal mechanisms BL-16/BL-B154 already own. Nothing here is
new *in kind* — every mechanism reuses an existing pattern (the bounded "look," the probe-points
channel, the one-shot goal transition) — but the combination is exactly the shape root
`CLAUDE.md`'s "architecturally complex" trigger names. **If the user wants deeper scrutiny on the
geometry/scheduling design than a sonnet pass gives, re-invoking Architect with an opus override
on this plan before Implementer is a reasonable ask; I judged the existing precedents strong
enough to proceed without asking first, since every open question was already closed in
`alignment.md`.**

### Design Overview (diagrams)

```mermaid
flowchart TD
    subgraph Scan mark command
        A["scan mark N [radius D]"] --> B{mark N exists?}
        B -- no --> B1["unable, no mark N"]
        B -- yes --> C{reachable now?<br/>sight cone / naked eye / bubble / terrain}
        C -- neither reaches --> C1["unable, beyond range"]
        C -- eye only --> D2[naked-eye circle search]
        C -- sight reaches --> D1[9K113 circle search]
    end
    D1 --> E[MarkCircleLook: wedge recomputed<br/>every poll from live ownship position]
    D2 --> E
    E --> F{2 sweeps complete?}
    F -- found contact --> G[report once, keep sweeping]
    G --> F
    F -- no, still sweeping --> E
    F -- yes, fully visible --> H1["mark N clear"]
    F -- yes, partly hidden --> H2["mark N partly hidden, nothing seen"]
    H1 --> I[resume previous scan/task]
    H2 --> I
    I --> J[register watch_mark task]
    J --> K{revisit timer elapsed<br/>AND bounded_look slot free?}
    K -- yes --> L[one short look, 1 sweep]
    L --> M{new contact since last revisit?}
    M -- yes --> N[report it]
    M -- no --> O[stay quiet]
    N --> K
    O --> K
    K -- mark out of reach --> P[go quiet, no 'unable']
    P --> K
```

```mermaid
flowchart TD
    A["fly to mark N"] --> B{has controls?}
    B -- no --> B1["unable, not flying"]
    B -- yes --> C{mark N exists?}
    C -- no --> C1["unable, no mark N"]
    C -- yes --> D["turning to mark N, heading XYZ"
    one readback]
    D --> E[MarkFlightGoal: standing state,<br/>mode-agnostic]
    E --> F[every poll: bearing to mark<br/>vs current heading]
    F --> G{drifted beyond deadband?}
    G -- yes --> H["re-issue heading hold<br/>(mode 1: axes goal / mode 2: AI-wheel goal)"]
    G -- no --> I[hold]
    H --> J{closest point of approach reached?}
    I --> J
    J -- not yet --> F
    J -- yes --> K["over mark N"]
    K --> L[clear goal, keep flying straight<br/>on last heading, under control]
    subgraph Ends the goal early
        M["new heading/turn command,<br/>level off, I have controls"]
    end
    M -.clears.-> E
```

**Ownership**: `belief/optic_policy.py` + a new `belief/mark_look.py` own the scan-mark wedge,
sweep/revisit state and the terrain-probe reasoning; `belief/tasks.py` owns the `watch_mark`
lifecycle; `belief/crew_console.py` owns dispatch, readback and the goal-vs-voice-command
arbitration; a new `belief/mark_flight.py` owns the fly-to-mark heading law (pure, no I/O);
`body.py` is the one per-poll driver for both, exactly as it already is for `terrain_ahead`/
`sight_head`.

### Affected modules / files

- `body-layer/config/rules/marks.lua` — two new rules, `scan_mark`/`fly_to_mark`, new categories
  (`always` for scan — gated internally like `look`; `flight_control_heading`-style for fly-to, see
  D9).
- `body-layer/src/rules/actions.py` — `mark.scan(index, radius_m)`, `mark.fly_to(index)` entries;
  `FLIGHT_ACTIONS`/a new `MARK_ACTIONS` addition, `_by_mode` wrap for `fly_to` (D9).
- `body-layer/src/belief/optic_policy.py` — extend `BoundedSightLook` with `world_center: tuple[
  float, float] | None = None`, `radius_m: float | None = None`, `sweep_count: int =
  POINT_SWEEP_COUNT` (D1); a pure `_recentre_mark_wedge` step inside `_advance_bounded_look`'s own
  per-poll path, run before the existing sweep-count logic, only when `world_center is not None`.
- `body-layer/src/belief/mark_look.py` (new) — the mark-circle geometry: wedge-from-circle
  (D2), the eye/sight/bubble/terrain reach check (D3), and the probe-point plan for partial
  visibility (D4). Pure functions, mirrors `expected_area.py`'s shape (state params in, a verdict
  out, no I/O).
- `body-layer/src/belief/tasks.py` — new `TaskKind` member `"watch_mark"` (D5), mirroring
  `watch_contact`'s no-lifecycle shape; `mark_id: str | None` field alongside `contact_id`.
- `body-layer/src/belief/mark_flight.py` (new) — `MarkFlightGoal`/`decide_mark_flight` (D6-D8),
  pure, no I/O.
- `body-layer/src/belief/crew_console.py` — `_handle_scan_mark`/`drain_mark_watch_revisits`/
  `_handle_fly_to_mark`/`drain_mark_flight` (new methods, mirroring `_start_point`/
  `drain_pending_point_request`/`set_heading`/`axes_set_heading`); extend `_handle_cancel_task`'s
  `cancel_watch` to also match `kind == "watch_mark"` (D5); every `flight.*` voice-rule body that
  sets `flight_control_goal_transition`/`ai_pilot_goal_transition` directly (not via the mark-flight
  driver) clears `self.mark_flight_goal` (Co-moving Fields table, D8).
- `body-layer/src/body.py` — per-poll: (a) the `watch_mark` revisit scheduler (only starts a
  revisit when `OpticState.bounded_look is None`); (b) the probe-points composition for an open
  mark-circle check, sharing the wire slot with `expected_area`'s own probes (D4, risk R1); (c) the
  `mark_flight_goal` driver, calling `crew_console`'s internal (non-speaking) heading setter each
  poll when active.
- `body-layer/src/tuning.py` / `config/defaults.toml` — `MARK_SCAN_DEFAULT_RADIUS_M` (1000, the
  user's own default), `MARK_SCAN_MAX_RADIUS_M` (a sane ceiling, D11), `MARK_WATCH_REVISIT_
  INTERVAL_S`, `MARK_FLIGHT_HEADING_DEADBAND_DEG`, `MARK_FLIGHT_CPA_THRESHOLD_M` (closest-point-
  of-approach declared "over the mark").
- `body-layer/tests/` — new `test_mark_look.py`, `test_mark_flight.py`, plus additions to
  `test_optic_policy.py`, `test_tasks.py`, `test_crew_console.py`, `test_body.py`.
- `aircraft-layer/`: **no changes** — `post_probe_points`/`post_terrain_points`/the `flight.*` wire
  all already exist; this plan is a consumer, not a protocol change.

### Decisions

**D1 — the circle is a wedge recomputed every poll, not a fixed one.** `BoundedSightLook` already
holds `(center_azimuth_deg, half_width_deg, near_m, far_m)`, fixed at creation, for a
body/compass-relative "look." A mark is a fixed *world* point; ownship moves under it while
scanning. So `world_center`/`radius_m` are added, and on every poll where they are set, `azimuth`/
`half_width`/`near_m`/`far_m` are **recomputed** from the live ownship position before the sweep
logic in `_advance_bounded_look` runs — bearing-to-mark becomes the centre, and the half-width/
near/far are derived so the wedge's "page" still covers the whole circle as seen from wherever
ownship now is (half-width = `asin(min(1, radius_m / range_m))` in degrees, clamped to the optic's
own `regard_azimuth_half_deg`; near/far = `range_m ∓ radius_m`, clamped at 0). `sweeps_completed`
is untouched by this recompute (same field, same "only `_advance_bounded_look`'s own completion
branch increments it" rule) — a mark scan still counts sweeps of its own wedge, which now happens
to move.

**D2 — reach is "by eye, or by sight, or neither," in that preference order (Q1, Q5).** Before
starting, `mark_look.reach()` checks, cheapest first: (a) is the player in the front/gunner seat
with the sight (Q5) → sight is unavailable regardless of geometry, fall through to eye only; (b)
is the mark within naked-eye presence range (`perception.optics.UNAIDED_OPTIC`'s own range, via
the same `tier_ranges` the naked-eye channel already uses) and inside the forward-hemisphere/
cockpit-mask visibility a naked-eye look already respects → search by eye; (c) else, is the mark
within the sight's own envelope — inside `PLAYER_BUBBLE_RADIUS_M` or the `SightCone` exemption
(reusing both exactly, per Q-R's answer, no second radius), and inside `SIGHT_WIDE_OPTIC`'s
`regard_azimuth_half_deg=60`/`regard_elevation_up/down_deg` from current bearing/elevation to the
mark's own ground point (D4's terrain height) → search with the sight; (d) neither → `"unable,
beyond range"`. This is the refinement Q1 added over Q-R's original three-way definition — not a
second "unable" wording, the same one, now reached only when both reach-checks fail.

**D3 — which optic does the circle search.** Reuses "scan" leaves the optic to Petrovich (BL-B89's
own settled answer) — if the sight is available (D2c), use it (`SIGHT_WIDE_OPTIC`, matching
`_start_point`'s own default); otherwise the naked-eye channel's own wedge search (same
`BoundedSightLook` shape, `_advance_bounded_look` does not care which optic is attached to the
wedge, only `home_phase`/`OpticState.phase`'s transition into `SEARCHING` vs `SIGHTING` differs).
No OBSERV-on confirm-band detour for the eye-only path (D2b) — only the sight path needs OBSERV,
exactly as `_handle_point` already gates.

**D4 — partial visibility, via the shared probe-points channel.** `mark_look.probe_points_for`
samples the circle at its centre and `±half_width_deg` along the current wedge's own azimuth arc
(2-3 points, not a full perimeter — the same "down-range ±2σ" economy `expected_area.
probe_points_for` already uses, not a new sampling philosophy) and pushes them through
`post_probe_points`/`land.isVisible`, exactly the `ProbeClear` tri-state `expected_area.py` already
defines (`True`/`False`/`None`, fail-closed). After `sweep_count` sweeps: every probe answer `True`
→ "mark N clear"; any `False` → "mark N partly hidden, nothing seen" (Q2's exact wording); any
`None` (cannot look) folds into the same "partly hidden" wording — honest about not knowing is the
same spoken case as honest about a blocked half, per the no-omniscience invariant; there is no
third wording for "cannot look" alone, since the pilot does not need the distinction `expected_
area` needs it for. `mark_look.ground_point_for` resolves the mark's own elevation via `post_
terrain_points` once per scan start (not every poll — the circle's ground does not move), the
same channel `terrain_ahead.py` already uses, for D2's elevation-limit check and for the probe
points' own height.

**R1 (risk, not a decision) — the probe-point budget is shared and small.** `MAX_PROBE_POINTS = 6`
wire-wide, already consumed up to the full 6 by two concurrent `[[BL-B111]]` expected-area checks
(`PROBE_POINTS_PER_CHECK = 3` each). A mark scan/revisit wanting 2-3 points of its own has nothing
left once two expected-area checks are already open. **Stage 2 must decide an explicit priority
order** (this plan recommends: expected-area checks first, since they already exist and silently
losing one degrades a different, older feature; a mark probe that cannot get a slot that poll
answers `None` for every point, which D4 already treats as "partly hidden" rather than refusing —
degrades to the honest answer, never blocks). Flagged for the Implementer to confirm against the
real wire cap, not assumed safe.

**D5 — the watch, as a new `TaskKind`, not the old area-watch.** `tasks.py`'s `"watch_mark"`
mirrors `"watch_contact"` exactly: no `area`, no success/timeout lifecycle, ends only by cancel or
superseding scan. `contact_id` stays `None`; a new `mark_id: str | None` carries the mark number.
**Deliberately not** the legacy `AttentionArea`-based watch (removed with the F10 menu, `tasks.py`'s
own docstring) — that mechanism turns every contact inside it into a watched contact, which Q4
explicitly forbids for marks. Several marks may be watched at once (Q8); `cancel_watch`
(`_handle_cancel_task(kinds=("watch_contact", "watch_mark"))`) ends all of them, same as it does
contacts today — a per-mark cancel ("stop watching mark 5") is not asked for and not built; flagged
as an open question below (U2) since Q8 only answered "can several be watched," not "can one be
named to stop."

**D6 — revisit scheduling shares the one `bounded_look` slot, at one sweep.** A watched mark's
revisit is `_handle_scan_mark`'s own path, `sweep_count=1` (not the global `POINT_SWEEP_COUNT=2`,
per the alignment's explicit "would not: the full two-sweep scan each time"). `body.py`'s per-poll
scheduler starts a revisit only when `OpticState.bounded_look is None` (the slot is free) **and**
`now_sim - watch_mark.last_revisit_sim >= MARK_WATCH_REVISIT_INTERVAL_S`, cycling through every
pending `watch_mark` task in creation order (oldest-due first) — never pre-empting a running look,
mirroring how a new commanded scan already supersedes the idle cycle rather than interrupting mid-
sweep. A mark out of reach when its turn comes is skipped silently (Q3: quietly reattempted next
cycle, no "unable") — `last_revisit_sim` is **not** advanced on a skip, so it is retried at the
next scheduler tick, not pushed a full interval back.

**D7 — reporting on revisit: once, then only on change (Q4).** The revisit's own contact
admission is ordinary `ContactStore.ingest` (nothing special) — what changes is *speech*.
`PendingIntent` (watch_mark) grows `reported_contact_ids: frozenset[str]`; a revisit speaks only
for contact ids found this revisit that are not already in that set, then adds them to it. First
scan: whatever is found is reported once (ordinary sighting callout), matching E4/E5. Crucially,
**the admission path for a mark-circle look must not call `tools.watch_contact_task`** on anything
it finds — a watched mark's own contacts are not watched contacts (Q4's second clause); this is a
one-line omission (do not call it), not new code, but worth stating since every other "found
something while watching" path in this codebase (BL-14's attack-run selection, the ordinary watch-
nearest flow) does call it, and a reviewer should check this one deliberately does not.

**D8 — fly-to-mark is a mode-agnostic standing goal, co-moving with the existing one-shots.**
`CrewConsole.mark_flight_goal: MarkFlightGoal | None`, set once by `_handle_fly_to_mark` (no mode
branch at the dispatch level — `flight_mode()` is read every poll by the *driver*, not at
command time, so a mode switch mid-flight-to-mark is transparent: next poll it just calls whichever
mode's setter is live). `body.py`'s per-poll driver calls `mark_flight.decide_mark_flight(ownship,
mark_xz, goal, now_sim)` → `(new_goal, heading_to_issue: float | None, says: str | None)`; a non-
`None` heading is applied via a new **internal, non-speaking** `CrewConsole._drive_mark_flight_
heading(deg)` (mode-dispatched the same way `set_heading`/`axes_set_heading` are, but setting the
transition field directly, bypassing the public rule-facing methods so this driver cannot trip its
own Co-moving-Fields clear, below). Re-issues only when bearing has drifted past `MARK_FLIGHT_
HEADING_DEADBAND_DEG` from the last issued heading (never every poll unconditionally) — the AI-
wheel's physical-knob-rotation convergence (`ai_pilot_wheel.py`) must not be re-targeted before it
settles, and mode 1's own axes goal should not be spammed either; this is a "Sane values, always"
requirement, not a style preference. Overflight: `decide_mark_flight` tracks range-to-mark and
declares closest-point-of-approach once range stops decreasing or falls under `MARK_FLIGHT_CPA_
THRESHOLD_M`, whichever comes first — speaks "over mark N" once, clears the goal, and issues no
further heading (E9: holds straight on whatever heading was last commanded, under ordinary
control).

### Co-moving Fields

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `mark_flight_goal` | internal (`body.py`'s per-poll driver, via `_drive_mark_flight_heading`) | goal created (`_handle_fly_to_mark`) | non-`None`; `flight_control_goal_transition`/`ai_pilot_goal_transition` (whichever mode is live) carries the first heading |
| `flight_control_goal_transition` / `ai_pilot_goal_transition` | external (any `flight.*` voice rule: `turn_heading_relative`, `turn_heading`, `level_off`, `level_flight`, `turn_continuous`) **and** internal (the mark-flight driver) | a voice heading/turn command, or "level off" | `mark_flight_goal` is cleared (E10) — every rule-facing method (`set_heading`, `axes_set_heading`, `increment_ai_heading`, `axes_increment_heading`, `level_off`, `axes_level_off`, `axes_turn_continuous`, `turn_continuous`'s overlay refusal path) sets `self.mark_flight_goal = None` at entry, **before** setting its own transition field |
| `mark_flight_goal` | external (`release_controls`/"I have controls") | handover to the player | cleared (E10) — `release_controls` also sets `self.mark_flight_goal = None` |
| `mark_flight_goal` | external (forced handover: unpark-mode-1-cannot-fly, Lua envelope self-release) | any forced loss of controls | cleared — same reasoning as "I have controls," checked at the one place `decide_flight_speech`'s urgent-handover branch is read, since a forced handover is not a rule call and has no `flight.*` entry point to hook |
| `mark_flight_goal` | internal | park/unpark mode switch (Decision 24, U5: controls unchanged, only mode changes) | **unchanged, survives** — this is the one transition that must *not* clear it; the driver simply starts calling the other mode's setter next poll. Grep every `OpticState`/`FlightControlState`/`AiPilotWheelGoal` construction site touched by a mode switch to confirm none of them is also a construction site that would silently drop a field named `mark_flight_goal` added to `CrewConsole` itself (it lives on `CrewConsole`, not on either mode's own per-mode state, precisely so a mode switch cannot drop it the way Co-moving row 11's leak did) |
| `OpticState.bounded_look` | internal (`_handle_scan_mark`, the revisit scheduler) | OBSERV off, attack-run engaged, a new commanded look superseding it | cleared the same way an ordinary `look`'s bounded search already clears (`_back_to_home`) — **no new behaviour needed here**, named because a mark-circle `bounded_look` is still just a `BoundedSightLook`, so every existing clearing path already covers it; the Implementer should run the existing `test_optic_policy.py` OBSERV-off/attack-run tests against a `world_center`-bearing instance too, not assume D1's new fields are exempt |

### Implementation Plan

1. **D1 geometry, no commands yet.** Extend `BoundedSightLook`; add `_recentre_mark_wedge` and
   call it from `_advance_bounded_look` guarded on `world_center is not None`. Unit tests only
   (`test_optic_policy.py`): a wedge recomputes correctly as a synthetic ownship orbits a fixed
   mark; `sweeps_completed` survives the recompute; an existing (non-mark) `BoundedSightLook` is
   untouched (`world_center is None` is a true no-op).
2. **`mark_look.py`: reach (D2) and optic choice (D3), pure, no commands yet.** `reach()` and
   `choose_optic()` against synthetic ownship/mark/seat fixtures — the eye-vs-sight-vs-neither
   matrix from Q1/Q5, including the near/off-axis case (finding 5) and the beyond-everything case.
3. **"scan mark N [radius D]" wired end to end, without partial-visibility or watch yet.**
   `config/rules/marks.lua`'s `scan_mark` rule, `mark.scan` action, `_handle_scan_mark` dispatching
   into the existing bounded-look machinery exactly as `_start_point` does for `look`. Default
   radius (`MARK_SCAN_DEFAULT_RADIUS_M`), spoken radius via the `distance` slot, ceiling
   (`MARK_SCAN_MAX_RADIUS_M`, ties to D11/U1), "no mark N", "beyond range", "attack-run engaged",
   resumes previous state on completion exactly like `look`. **Test checklist** (grep-able):
   `test_mark_scan_no_such_mark`, `test_mark_scan_beyond_range_neither_reach`,
   `test_mark_scan_by_eye_when_sight_unreachable`, `test_mark_scan_resumes_previous_scan`,
   `test_mark_scan_refused_during_attack_run`, `test_mark_scan_spoken_radius_capped`.
4. **Partial visibility (D4), on top of Stage 3.** `probe_points_for`/`ground_point_for` in
   `mark_look.py`; `body.py`'s per-poll probe composition and the shared-budget priority order
   (R1); "mark N clear" vs "mark N partly hidden, nothing seen" vs the honest-cannot-look fold.
   **Test checklist**: `test_mark_scan_clear_when_all_probes_true`,
   `test_mark_scan_partly_hidden_on_any_false`, `test_mark_scan_partly_hidden_on_cannot_look`,
   `test_mark_probe_budget_yields_to_expected_area_checks` (R1's priority order).
5. **Watch + revisit (D5-D7).** `tasks.py`'s `"watch_mark"`; `body.py`'s revisit scheduler;
   `reported_contact_ids`; `cancel_watch` extension; the "do not call `watch_contact_task`" omission
   checked explicitly. **Test checklist**: `test_watch_mark_registered_after_scan_completes`,
   `test_watch_mark_revisit_one_sweep_only`, `test_watch_mark_quiet_on_no_change`,
   `test_watch_mark_speaks_only_new_contact_on_revisit`, `test_watch_mark_quiet_when_out_of_reach`,
   `test_watch_mark_does_not_create_watched_contacts`, `test_cancel_watch_ends_mark_and_contact_
   watches_together`, `test_several_marks_watched_concurrently`.
6. **"fly to mark N" (D6/D8).** `mark_flight.py`'s pure `decide_mark_flight`; `config/rules/
   marks.lua`'s `fly_to_mark` rule + `mark.fly_to` action (mode-dispatched at the dispatch level
   only for the **refusal** category, D9); `body.py`'s per-poll driver and
   `_drive_mark_flight_heading`; every Co-moving-Fields clear site from the table above.
   **Test checklist**: `test_fly_to_mark_unable_not_flying`, `test_fly_to_mark_no_such_mark`,
   `test_fly_to_mark_turns_short_way`, `test_fly_to_mark_reissues_only_past_deadband`,
   `test_fly_to_mark_compensates_drift_before_overflight` (synthetic crosswind, finding 3),
   `test_fly_to_mark_says_over_mark_once_at_cpa`, `test_fly_to_mark_holds_heading_after_overflight`
   (finding 4/E9), `test_voice_heading_command_clears_mark_flight_goal` (every clearing site in the
   Co-moving table, one test per site), `test_i_have_controls_clears_mark_flight_goal`,
   `test_mark_flight_goal_survives_park_unpark_mode_switch`, `test_scan_and_fly_to_mark_run_
   together` (E11).
7. **Whole-feature pass.** Run `fast-tests.sh body-layer`; `--print-tuning` to confirm the four new
   constants render in `config/defaults.toml`; a short manual `--print-rules` check that `scan_mark`/
   `fly_to_mark` don't collide with existing wording. This is the one performance/security batch
   point per root `CLAUDE.md`'s cadence rule (stages 1-6 built back to back).

### Decisions already answered (cite, do not reopen)

- **U-prior-1 through U-prior-8** (the eight questions `alignment.md` put to the user,
  2026-12-11, "approved") are D2/D4/D5/D7's basis directly — see that file's "Answers" section;
  not re-listed here as open items.

### Decisions Requiring User Input

- **U1: the spoken-radius ceiling (`MARK_SCAN_MAX_RADIUS_M`).** Open assumption in `alignment.md`
  ("a sane ceiling... 'radius 50 kilometers' is either a mishearing or not a useful search").
  Recommend: 10 km, matching `PLAYER_BUBBLE_RADIUS_M` — a circle wider than the bubble itself
  cannot be usefully searched by anything this codebase models as "scan." Nothing in `alignment.md`
  settles the exact number.
- **U2: can a single watched mark be named to stop (`"stop watching mark 5"`), or only the
  blanket "cancel watch"?** Q8 answered "several can be watched," not this. Recommend: out of
  scope for this pass, same as `[[BL-B143]]`'s deferral pattern — `cancel_watch` already ends every
  mark watch together, and a per-mark cancel is a vocabulary addition, not a behaviour gap, that
  can land later without touching this plan's mechanism.
- **U3: R1's probe-budget priority (expected-area checks first, mark probes get leftover
  slots).** Stated as this plan's own recommendation in R1 above; flagging as a decision rather
  than folding it silently into D4, since reversing it (marks first) is an equally defensible
  reading and nothing in `alignment.md` picks between them.

### Risks & Unknowns

- **R1** (above) — the shared `MAX_PROBE_POINTS = 6` wire budget; needs U3's answer before Stage
  4 ships, not after.
- **R2 — `SIGHT_WIDE_OPTIC`'s elevation limits are themselves unverified against DCS** (the
  module's own docstring: "flags both FOV figures as user-supplied and explicitly unverified").
  D2's reach check depends on `regard_elevation_up/down_deg` being right; if a sortie shows a near,
  steep mark wrongly refused or wrongly accepted, the fix is in `optics.py`'s own sourced figures,
  not this plan's logic. Not investigated here since `research/2026-09-20-9k113-sight-optics-from-
  manual.md` already exists and already carries this caveat — re-flagging it, not re-researching.
- **R3 — the revisit scheduler's fairness across several watched marks** is "oldest-due-first,
  never pre-empt," which can starve a mark if the glass budget stays busy with ordinary scanning
  for long stretches. Same shape as the existing worst-revisit coupling `body-layer/CLAUDE.md`'s
  "Tuning" section already documents for `SCAN_PLAN`/`POSITION_HALF_LIFE_S`; `MARK_WATCH_REVISIT_
  INTERVAL_S` should be sanity-checked against that existing coupling once real numbers exist,
  not assumed independent.
- **R4 — mode-switch interaction with `mark_flight_goal` (Co-moving table's "survives" row) is the
  one row in this plan's whole table that is asserted, not yet proven against the real
  `ai_pilot_wheel.py`/`flight_control.py` transition code.** The Implementer must grep every
  construction site of `FlightControlState`/`ParkedFlightState`/`AiPilotWheelGoal` the way `BL-B71`'s
  own retro insists (root `CLAUDE.md` step 6a) — this plan's table is a hypothesis built by
  reading those modules' docstrings, not by tracing every call site line by line.
- **R5 — `MARK_FLIGHT_HEADING_DEADBAND_DEG`/`MARK_FLIGHT_CPA_THRESHOLD_M` are first-cut numbers
  with no sortie behind them yet** (status `agreed-guess` in `tuning.py`, per root `CLAUDE.md`'s
  "each bound names where its number comes from"). Flight data from `[[BL-16]]`/BL-B154 sorties
  should retune both once available.
- **Files shared with `feature/bl-b154-one-law`**: none of this plan's own edits touch
  `Export.lua`'s law files (`flight_control.lua`/`flight_profile.lua`) — `mark_flight.py` only ever
  issues the same bounded heading-hold goal every other voice command already issues, through the
  existing one-shot transition fields, per this plan's own constraint. The one real overlap is
  **`belief/crew_console.py`** itself (both branches touch the `flight.*` action bodies and
  `CrewConsole`'s own state) — a merge conflict there is expected, not a design collision; neither
  branch should need to change the other's law-facing code, only avoid colliding on line ranges
  inside the same file.

### Amendment 1 (user design review, 2026-12-11)

The diagrams were published for review with the main loop's one correction and four suggestions
(page: throwaway artifact). User, verbatim: *"approved"*. So:

- **Missing mark → "unable, no mark N"**, not "say again" (the command was understood and cannot
  be done; BL-19's convention, `[[project-say-again-vs-unable]]`). Both diagrams now say so; every
  stage and test that renders the missing-mark reply follows.
- **U1 answered:** `MARK_SCAN_MAX_RADIUS_M` = 10 km (matches `PLAYER_BUBBLE_RADIUS_M`); a larger
  spoken radius is a grammar non-match → "say again".
- **U2 answered:** no per-mark "stop watching mark N" in this pass; "cancel watch" ends every
  mark watch.
- **U3 answered:** expected-area checks take the shared 6-point terrain-probe budget first; a mark
  scan that gets too few probes reports "partly hidden" rather than waiting.
- **Fly-to-mark readback:** "Turning to mark N, heading HHH" (digits spoken as elsewhere), once,
  at the start.

### Amendment 2 (plan-check findings, user answers 2026-12-11)

Asked (plan check, `alignment.md` "Plan check"): (1) after a contact was reported during the scan,
does it still end "mark N clear"? suggestion: no closing line; (2) whole circle hidden by terrain:
suggestion: check terrain before starting and answer "unable, beyond range" when none of the circle
is visible, "partly hidden" only for a partly hidden circle. User, verbatim:

> *"1 - "Mark N scan complete, keeping an eye on it"*
> *2 - approved"*

So:

- **Closing line after a scan in which he reported something:** "Mark N scan complete, keeping an
  eye on it." (main-loop reading: this replaces the suggested silence; a scan that found nothing
  still ends "mark N clear" or "mark N partly hidden, nothing seen", both settled earlier). Do not
  inherit `optic_policy._advance_bounded_look`'s unconditional clear label for the mark scan.
- **Terrain is part of the reach check, before the scan starts** (D2 widened): when none of the
  circle is visible by DCS line of sight, "unable, beyond range" at once, as the settled Q-R
  definition says; partly hidden circles scan as planned. Within U3's budget: if the probes needed
  for this check cannot all be had at once, start the scan and let D4 decide ("partly hidden"),
  never refuse on missing probes.

### Amendment 3 (user, 2026-12-11)

User, verbatim, on the closing line when nothing was found: *"when nothing found: "Mark N scan
complete, no contancts, keeping an eye on it""*. So the end-of-scan lines are:

- something was reported: "Mark N scan complete, keeping an eye on it."
- nothing found: "Mark N scan complete, no contacts, keeping an eye on it." (replaces "mark N
  clear")
- nothing found, part of the circle hidden: open; main-loop interim reading "Mark N scan complete,
  partly hidden, no contacts, keeping an eye on it." until the user says otherwise.

### Amendment 4 (user, 2026-12-11/12)

The plan check's closing-line asymmetry was put to the user as a four-row table (found / not
found × whole circle visible / part hidden), two rows the user's own, two suggested. User,
verbatim: *"approved"*. The four end-of-scan lines, final:

| found something | whole circle visible | line |
|---|---|---|
| yes | yes | "Mark N scan complete, keeping an eye on it." |
| yes | part hidden | "Mark N scan complete, partly hidden, keeping an eye on it." |
| no | yes | "Mark N scan complete, no contacts, keeping an eye on it." |
| no | part hidden | "Mark N scan complete, partly hidden, no contacts, keeping an eye on it." |

Amendment 3's "open" row is closed by this.
