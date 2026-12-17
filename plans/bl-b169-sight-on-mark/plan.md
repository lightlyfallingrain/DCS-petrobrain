# BL-B169 — 9K113 on a scanned mark: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the 9K113 is a simulated sight, marks are in-game map positions, nothing here touches real
hardware.

Architect role performed by the main loop under `/non-agentic-workflow`, 2026-12-17. Inputs:
`body-layer/ROADMAP/BL-B169.md` (the user's Q1/Q2 answers, verbatim), `alignment.md` (goal
check, ALIGNED, E1–E7), `plans/use-marks/explore-notes.md`, BL-20 Amendments 5–7 on
`feature/bl20-use-marks`.

### Goal

"scan mark N" puts the 9K113 on the mark when OBSERV is on — at once if the gyros are aligned,
after alignment if they are still aligning; with OBSERV off it says "scanning mark N. Recommend
observ on." and scans with eyes and binoculars, and a later "observ on" brings the 9K113 onto that
still-running mark scan once the gyros have aligned.

### What already exists (read before designing — CLAUDE.md "Do not reinvent the wheel")

| need | existing | used as |
|---|---|---|
| eyes + binoculars on a mark | `point.scan` (`CrewConsole.scan_point`, standing `scan_point` task) | unchanged |
| 9K113 on a ground box, rebuilt each poll, two sweeps then "<label>, clear." | `point.sight` (`CrewConsole.look_at_point` → `BoundedSightLook(point=…)`), no rule calls it yet | called by the rule |
| a sight look that waits for OBSERV to become usable | `PendingPointRequest` + `drain_pending_point_request` (the "look" → "need observ, confirm" → affirm path) | **generalised** to carry a ready-made point look, and taught to wait for gyro alignment |
| something to run when the pilot says "observ on" | `observ-on` effector trigger; `when.trigger("observ-on", role, fn)` (BL-B161) | the rule's "when" |
| state a rule branches on | `param.*` (`flying`, `flight_mode`, `player_seat`) | + `param.observ()` |
| mark ground height from DCS | `mark.get(i).altitude` (BL-B159) | unchanged; nil → "height not known yet" |
| gyro alignment signal | DCS lamp 898 → `SightHead.mode == "free"` (`belief/sight_head.py`) | the readiness condition (new mirror on the console) |

**Temporal constants checked** (architect step 3a): `POINT_READY_TIMEOUT_S` = 5 s (range 2–30)
governs exactly this wait — the backstop on a deferred sight look. **Re-tuned, not duplicated**
(D3). Measured alignment 10–13 s (`aircraft-layer/research/2026-10-22-9k113-ai-axis-obedience-
prior-art.md`, Л5/arg 898, runs 7/7b/8). `HANDS_BUSY_DURATION_S`, `SEARCH_STEP_S`,
`POINT_SWEEP_COUNT` are untouched.

### Design decisions

**D1 — The "when" lives in `marks.lua`; code supplies actions and state params** (CLAUDE.md
"Behaviour as actions and params"). The rule decides *whether* to put the sight on the mark and
*what to say*; the console decides *how* (now, or after alignment).

```mermaid
sequenceDiagram
  participant P as Pilot
  participant R as marks.lua
  participant C as CrewConsole
  participant B as body poll loop
  P->>R: "scan mark 3"
  R->>C: point.scan(mark)  (eyes + binoculars, task T)
  alt param.observ() == "off" (and recommend conditions hold)
    R-->>P: "scanning mark three. Recommend observ on."
    P->>C: "observ on"  → observ-on trigger
    B->>R: when.trigger("observ-on","copilot")
    R->>C: point.scan_active(T)? → yes → point.sight(mark, "mark three")
    C->>C: not aligned yet → PendingPointRequest(look)
    loop each poll, up to POINT_READY_TIMEOUT_S
      B->>C: sight_ready, sighting, sight_aligned (898)
    end
    C->>B: point_request_transition = BoundedSightLook(mark)
    B-->>P: two sweeps … "mark three, clear." (if nothing found)
  else param.observ() == "aligning" | "ready"
    R->>C: point.sight(mark, "mark three")  → now, or pending until aligned
    R-->>P: "scanning mark three."
  end
```

**D2 — `point.sight` defers instead of refusing when the sight is not yet usable.** New semantics:

- refusals unchanged and first: non-finite → fail; `PILOT_SEAT`; `ATTACK_RUN_ENGAGED`;
- **usable now** (`sight_ready` and `sight_phase_is_sighting` and `sight_aligned`) → set
  `point_request_transition = BoundedSightLook(...)` as today → `{ok=true, started=true}`;
- **otherwise** → store `pending_point_request = PendingPointRequest(look=<the BoundedSightLook>,
  requested_sim=now)` → `{ok=true, started=false}`. The rule only calls it when OBSERV is on or
  was just commanded on; if OBSERV never becomes usable the request lapses (D4).

`GUIDANCE_NOT_READY` is no longer returned by `point.sight` (no rule called it; README row
updated). `ctx.now_sim` supplies `requested_sim`; `NOT_READY` when it is `None`, as `point.scan`.

**D3 — Readiness includes gyro alignment, for both deferred paths.** `PendingPointRequest` gains
`look: BoundedSightLook | None` beside `slots` (exactly one set). `drain_pending_point_request`
waits for `sight_ready and sight_phase_is_sighting and sight_aligned`, where `sight_aligned` is a
new per-poll console mirror of `runner.sight_head.mode == "free"`, refreshed in `body.py` beside
`sight_phase_is_sighting`. `POINT_READY_TIMEOUT_S` re-tuned **5 s → 25 s, range 5..60** (measured
10–13 s alignment, about 2× margin; stated first cut). Its `#:` comment and the rendered
`defaults.toml` line say it now covers alignment. **This also changes the existing "look" →
"need observ, confirm" → affirm path** (U1): today it starts the look on 960 + phase, while the
head is still caged, and the sweeps' clock (`_advance_bounded_look`, time-based) runs blind.

**D4 — A pending sight look ends without starting** on: timeout → "unable, guidance not ready."
(today's wording, `render_unable("GUIDANCE_NOT_READY")`, both paths — the pilot asked for OBSERV
and is owed word that the sight did not come); **silently** on a superseding command or the pilot's
own "observ off" (D5).

**D5 — Supersession clears the pending request too** (a pre-existing gap: today only the drain
ever clears `pending_point_request`, so "cancel scan" during the wait does not stop a queued
look). Every place that sets `point_request_transition = "clear"` (the
`_POINT_LOOK_SUPERSEDING_TOKENS` dispatch, `scan_point`) also sets `pending_point_request = None`;
`_handle_observ_off` and attack-run engage clear it. A new `point.sight` replaces an older pending
one (at most one, as today).

**D6 — `param.observ()`** → `"off"` | `"aligning"` | `"ready"`, from Petrovich's belief:
`"ready"` = the D2 "usable now" predicate; `"aligning"` = OBSERV commanded or observed on
(`observ_transition == "on"` or `sight_phase_is_sighting` or the guidance unit's observed 886)
but not ready; else `"off"`. Implementer reads the console's existing OBSERV fields and picks the
one that is belief, not DCS truth he could not perceive (the switch under his own hand is
perceivable). Added to `PARAMS`, `check_rules.py` dry-run values, README table.

**D7 — `point.scan_active(task_id)`** → `{ok=true, active=bool}`: true while that `scan_point`
task is not cancelled **and** is the newest non-cancelled `scan_area`/`scan_point` task — the
same recency rule `body._active_gaze` uses ("the newer scan command wins"), so a mark scan
superseded by "scan left" or another "scan mark" does not pull the sight back on observ-on.

**D8 — `marks.lua` changes** (the rule is the whole behaviour, readable in one place):

```lua
local active_mark_scan = nil  -- {task_id, x, z, alt, radius, index}; file-level, survives calls

local function sight_can_help()
  return param.player_seat() == "pilot" and param.flying() == "player"
end

-- in scan_mark, after point.scan succeeded (r.task_id):
--   active_mark_scan = {...}
--   local obs = param.observ()
--   if sight_can_help() and obs ~= "off" then point.sight(x, z, alt, radius, "mark " .. digits(i))
--      say("scanning mark N.")
--   elseif sight_can_help() then say("scanning mark N. Recommend observ on.")
--   else say("scanning mark N.") end

when.trigger("observ-on", "copilot", function()
  local m = active_mark_scan
  if m == nil or param.flying() ~= "player" then return end
  if not point.scan_active(m.task_id).active then active_mark_scan = nil return end
  point.sight(m.x, m.z, m.alt, m.radius, "mark " .. digits(m.index))
end)
```

(Illustrative — the Implementer writes the real handler and its readback wording against
`digits`.) `point.scan` failing (`ON_GROUND`) keeps today's behaviour. An attack run: `point.sight`
refuses `ATTACK_RUN_ENGAGED`; the readback still says only "scanning mark N." — no recommendation
while a run holds the sight. (Needs no param: the rule ignores the refusal.) **Recommend
conditions** (goal check finding 2): player in the pilot seat (OBSERV is Petrovich's switch) and
Petrovich not flying (no optics while he flies, BL-16 U6).

**D9 — Mark outside the sight's ±60° field of regard.** No new code: `body._sight_point_sweep`
already returns no steps for a box wholly outside it, and `_advance_bounded_look` then ends the
look **silently** (no "clear"). Eyes and binoculars continue. The recommendation is still given
(the pilot decides, per his Q1: *"Player can then command observ on or not depending on
situation"*). Pinned by a test.

### Amendment 1 (plan check, 2026-12-17) — D10: eyes and binoculars until the gyros align

**D10 — `decide()` does not enter `SIGHTING` while the head is caged.** New keyword
`sight_aligned: bool = True` on `optic_policy.decide` (default = today's behaviour for every
existing caller and test), passed from `body.py` as `runner.sight_head.mode == "free"` — the
**previous** poll's head, since `advance_sight_head` runs after `decide` (Implementer confirms the
order and says which poll it reads). While `home_phase is SIGHTING and not sight_aligned`, the
phase cycle runs the ordinary `SCANNING` branch (eyes, binoculars, the `scan_point` gaze) and does
not enter `SIGHTING`; once aligned it enters at the next phase boundary as today. A running
`SIGHTING` phase whose head drops back to caged (OBSERV cycled) leaves via `_back_to_home`, the
existing interruption path. Applies to **every** "observ on", not only the mark scan (U3).

Why: plan check finding 1 — without it E4 is contradicted for ~10–13 s after every "observ on".
Tests: `test_optic_policy*` — caged → no `SIGHTING` entry and eyes/binoculars decisions; aligned →
entry at the boundary; default `True` → existing tests unchanged. Co-moving: `OpticState.phase`
vs `home_phase` vs `sight_aligned` — `phase` may stay `SCANNING` while `home_phase is SIGHTING`
(already a legal pair: the glance-away), so no new state is introduced.

Stage 1 gains D10. Affected: `body-layer/src/belief/optic_policy.py` (`decide`,
`_decide_without_guidance`), `body-layer/src/body.py` (the `decide` call).

### Amendment 2 (user, 2026-12-17) — the sight searches whatever is commanded, standing, like the eyes

U2 follow-up, user verbatim: *"sight like eyes, wherever commanded (within gimbal limits of
course)"*.

**What exists:** with OBSERV on, the 9K113's own standing search cycle (wide near, wide far,
narrow far — `body._sight_in_regard_sweep`) already covers the **commanded** sector
(`_commanded_or_default_sector` → `_sight_commanded_sector(scan_plan)`), filtered to the gimbal's
field of regard. It ignores `ScanPlan.search_box`, so during a mark scan the sight searches the
default (flight direction), not the mark. The binoculars already sweep the box
(`_search_sweep`), and the bounded look already knows how to sweep a ground box with the sight
(`_sight_point_sweep`'s `point` branch).

**D11 — When the active scan is a `scan_point` (`ScanPlan.search_box` set), the sight's standing
search legs sweep that box** — near/far from the box, the box's azimuth span — rebuilt every poll
from the current pose, filtered through the same `within_field_of_regard` body-frame check
(gimbal limits; a box wholly outside yields no steps and the existing
leg-advance/`_idle_sight_rest` fallback applies). The box-to-steps code is shared with
`_sight_point_sweep`'s point branch, not copied. Standing: ends when the scan ends ("cancel scan",
a newer scan). **No "clear" callout** — the eyes' mark scan has none either; contacts found are
reported as any sighting is.

**Superseded by D11** (originals stay above for the record):
- **D1/D8's `point.sight` call and the `observ-on` trigger handler — dropped.** No rule calls
  `point.sight`; nothing in Lua remembers the scan. The sight follows the scan by itself: OBSERV
  on → (D10) eyes until aligned → the sight's normal cycle, which now covers the mark box.
- **D2 (point.sight defers), D4's "point" variant, D7 (`point.scan_active`), D9 — dropped.**
  `point.sight` stays as it is on `main`.
- **U2 — answered by this amendment.**

**Kept:** D3 (the deferred "look" path waits for alignment; `POINT_READY_TIMEOUT_S` 5 → 25 s;
`PendingPointRequest` keeps only `slots` — no `look` variant needed), D4 for that path (timeout →
"unable, guidance not ready."), D5 (supersession / observ off / engage clear the pending "look"),
D6 (`param.observ()` — the readback's off/on branch), D10 (U3).

**D8 revised — `marks.lua`:** after `point.scan` succeeds: if the player is in the pilot seat,
Petrovich is not flying, and `param.observ() == "off"` → *"scanning mark N. Recommend observ
on."*; else *"scanning mark N."*. Nothing else changes in the rule.

**Revised stages:**
1. **Stage 1 — sight/optic (body-layer code):** D10 (`decide(sight_aligned=…)`), D11 (box legs),
   `sight_aligned` console mirror. Tests: caged → no SIGHTING, eyes/binoculars; aligned → sight
   legs over the mark box when a `scan_point` task is active; box outside gimbal → no steps;
   sector scans unchanged.
2. **Stage 2 — deferred "look" path:** D3/D4/D5 (alignment wait, timeout re-tune, clears).
3. **Stage 3 — rule:** `param.observ`, D8 revised, README rows, `check_rules.py`; tests through
   the sandbox for each readback branch and E6.

Co-moving Fields: `pending_point_request` rows stand for the "look" path only; the `active_mark_scan`
Lua row and the `point.sight` rows are void.

### Amendment 3 (user, 2026-12-17) — one scan, all optics; an optic that cannot point is not used

User, verbatim, on Amendment 2's "mark past the gimbal limit → the 9K113 falls back to its normal
search":

> *"if scan mark is commanded and 9K113 can not point there, then do not use 9K113. Any scan
> command applies to all optics (eyes, binocular, 9K113). Is one or more is not available (off or
> out of limits) simply do not use it. There must not be a separate scan where 9K113 looks
> somewhere completely different."*

**D12 — With a commanded scan, the 9K113 searches only the commanded area or nothing.** The
fallback to the default (flight-direction) search applies only when **no** scan is commanded.
When a scan is commanded and the sight cannot reach any part of it this poll (box/sector wholly
outside the gimbal's field of regard), the sight is **not used**: `decide()` stays on the eyes and
binoculars branch exactly as D10 does for a caged head. D10's input generalises to
**`sight_usable`** = head aligned **and** (no commanded scan **or** the commanded area yields at
least one in-regard step). Partly reachable → the sight sweeps the reachable part (today's
in-regard split; the out-of-regard remainder stays the binoculars'). Recomputed every poll, so the
sight comes back as the turn brings the area into the gimbal.

**Applies to every scan command, not only the mark** (sector, o'clock, compass, bearing, mark).
Implementer checks `_sight_commanded_sector`/`_commanded_or_default_sector` for the case where a
commanded sector wholly outside the regard currently falls through to the default sector — that
path must become "not usable", not "default".

**Unchanged by this amendment:** "look <o'clock|compass>" (a bounded question, its own two-sweep
lifecycle) and the attack run's sight (its own target). Without OBSERV the 9K113 is simply off.

**Clarified (user, 2026-12-17, verbatim):** *"`look` is ok as it is. Default scan mode is full
scan. If observ is (turned) on, then 9K113 can/must be used to scan within it's available
sector."* So the "no scan commanded" case is itself the full scan, and the sight's default search
(its whole ±60° field of regard, centred on flight direction — `_commanded_or_default_sector`'s
default) is the full scan's reachable part: D12 holds with no special case. `look` unchanged.

Stage 1 gains D12. Tests: commanded mark/sector wholly outside regard → no SIGHTING, eyes and
binoculars; partly inside → sight on the in-regard part only; no scan commanded → default search as
today; area re-enters regard → sight resumes.

### Affected modules / files

- `body-layer/config/rules/marks.lua` — D8.
- `body-layer/src/rules/actions.py` — `point.sight` result shape (D2), `point.scan_active` (D7),
  `param.observ` (D6); `ActionContext` gains nothing new if `now_sim` and the console suffice.
- `body-layer/src/belief/crew_console.py` — `PendingPointRequest.look`, `look_at_point` defer (D2),
  `drain_pending_point_request` readiness + look variant (D3), clears (D5), `sight_aligned` field,
  `scan_point_is_active(task_id)` helper (D7).
- `body-layer/src/body.py` — refresh `crew_console.sight_aligned` beside `sight_phase_is_sighting`.
- `body-layer/src/belief/optic_policy.py` — `POINT_READY_TIMEOUT_S` default/range/comment (D3);
  regenerate `body-layer/config/defaults.toml`.
- `body-layer/tools/check_rules.py` (or wherever trigger dry-runs set params) — `observ` values.
- `body-layer/config/rules/README.md` — `point.sight` row, `point.scan_active` row, `param.observ`.
- Tests: `tests/test_rule_scan_mark.py` (extend), `tests/test_rules_point_action.py` (extend), the
  existing deferred-look tests in `test_crew_console*` / `test_optic*` (grep
  `pending_point_request`) extended for alignment and the clears.
- Command map (`/command-map`): "scan mark N" readback gains "Recommend observ on." — republish
  at DoD if the map shows readbacks.

### Implementation plan

1. **Stage 1 — console + actions (no rule change).** `sight_aligned` mirror; `PendingPointRequest.look`;
   `look_at_point` defer; drain readiness incl. alignment; timeout re-tune + defaults; D5 clears;
   `param.observ`; `point.scan_active`. Tests: deferred point look starts only once aligned;
   lapses with "unable, guidance not ready." after timeout; cancelled silently by "cancel scan",
   by `point.scan`, by "observ off"; the existing "look" deferred path now waits for alignment
   (extend its test); `scan_active` false after a newer scan / cancel.
2. **Stage 2 — `marks.lua` rule + trigger.** D8. Tests through the real sandbox: OBSERV ready →
   scan + sight now, plain readback; aligning → scan + pending sight, plain readback; off →
   recommendation readback, no sight; operator seat / Petrovich flying → plain readback, no sight,
   no recommendation; observ-on trigger with standing mark scan → sight pending; with cancelled or
   superseded scan → nothing; height unknown → unchanged refusal (E6); mark outside ±60° → no
   "clear" (D9). `check_rules.py` passes over the shipped files.
3. **Stage 3 — docs.** README rows; test card (flight) — both stages are one batch.

### Co-moving Fields

Built by grepping construction/write sites (`PendingPointRequest(`, `pending_point_request =`,
`point_request_transition =`): one construction today (`crew_console.py` ~8400), one new
(`look_at_point`).

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `pending_point_request` | console (`look_at_point`, affirm path), drain | `point.sight` while not usable | set, `look` xor `slots`; any older pending replaced |
| `pending_point_request` | drain | usable | `None`, and `point_request_transition` = its look |
| `pending_point_request` | drain | timeout | `None`; "unable, guidance not ready." spoken once |
| `pending_point_request` | superseding token / `point.scan` / observ off / engage | supersede | `None`, silent; `point_request_transition` per today's rules |
| `point_request_transition` | `point.scan` then `point.sight` same call | ready now | the sight's look (start after clear wins, as today) |
| `sight_aligned` | `body.py` per poll | head caged→free / OBSERV off | mirrors `runner.sight_head.mode == "free"` that poll |
| `active_mark_scan` (Lua) | `scan_mark` handler; trigger handler | new mark scan / found inactive | newest mark scan, or `nil` once `scan_active` says no |

### Risks & unknowns

- **R1 — Trigger timing.** The `observ-on` trigger handler runs in the poll loop the same poll
  `observ_transition` is consumed (`body.py` ~7905–7990), before the switch is written; D2's
  defer makes the order irrelevant. Implementer confirms by test, not by reading.
- **R2 — 898 never lights** (DCS refuses OBSERV with the cannon selected, `docs/acceptance/
  2026-10-17-9k113-procedures-direction.md`) → 25 s of silence, then "unable, guidance not ready."
  Accepted; flight card checks the normal path only.
- **R3 — U1 changes a flown path** ("look" after "need observ, confirm"): it now waits up to 25 s
  for alignment instead of starting blind. Its timeout wording is unchanged.
- **R4 — Lua file-level state** (`active_mark_scan`) is not reset on mission restart; harmless
  because `scan_active` is false for a task id the new task store does not hold. Implementer
  confirms task ids are not reused across a restart.

### Second-order effect

`point.sight` with a built-in alignment wait and `param.observ` are what `[[BL-B95]]`-style rules
need for any future "put the sight on X" behaviour (waypoints, a reported position), so the next
such rule is a few Lua lines.

### Decisions requiring user input

**Answered 2026-12-17 (user, verbatim):** *"U1 - yes / U2 - why is 9K113 and eyes behaviour
different? / U3 - yes"* — U1 and U3 accepted; U2 open (follow-up asked: the difference is two
existing mechanisms, not a design reason).

- **U1: The existing "look <where>" → "need observ, confirm" → yes path also waits for gyro
  alignment (up to 25 s) before its two sweeps, instead of starting while the gyros are caged.**
  — recommend: yes; why: today its sweep clock runs while the sight cannot point, so it can say
  "clear" after little or no real looking — the same defect this item must avoid.
- **U2 (Q-A from the goal check): after its two sweeps the 9K113 says "mark three, clear." and
  returns to its normal search; eyes and binoculars stay on the mark until "cancel scan".** —
  recommend: yes; why: it is today's `look` behaviour and your BL-20 *"scanned until scan is
  complete"*.
- **U3: After any "observ on", Petrovich keeps searching with eyes and binoculars until the gyros
  have aligned (~10–13 s), then goes to the sight** — today he may switch into the still-caged
  sight at once and see nothing through it until alignment. Applies to every "observ on" (attack
  runs, "look", the mark scan). — recommend: yes; why: your Q1 words, and a caged sight shows
  nothing, so the eyes are the only useful sensor in those seconds.
