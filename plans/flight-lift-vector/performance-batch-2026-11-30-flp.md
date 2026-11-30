### Performance Review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game (Mi-24P/Petrovich); nothing reviewed here touches real hardware.

Batch reviewed: `b0afed44..685c0c4a` — BL-16 "Fly it like the pilot" (`767a82b9`, `67650795`,
`4438678f`, `26c132e3`, `c882a828`) plus the plan-check (`e184b36b`, `60a726db`, `817ea5fd`) and the
fix round (`148b8df9`, `685c0c4a`). Hot path: `flight_control.lua`'s `law_update`, inside DCS's
Export environment, runs every `law_hz` step per `CLAUDE.md`'s "no hard real-time budget in this
phase" (that constraint starts once Petrobrain Runtime work begins). Prior pass for the format and
baseline numbers: `plans/flight-lift-vector/performance-batch-2026-11-30.md`.

### Findings

#### Per-frame allocations and string formatting
- **Location:** `law_update` body (lines 1311–3038 this tip).
- **Check:** grepped the whole function body for `string.format`, `table.insert`, `table.concat`,
  bare `{}`/`{ ` table literals, and `..` string concatenation. The only hit is the pre-existing
  `local next_state = {}` plus its `for k, v in pairs(state) do next_state[k] = v end` copy — the
  established per-step state-snapshot pattern this file has used since before this batch, not new
  in this diff. No new table/closure allocation and no new string formatting were added to
  `law_update` itself by this batch (confirmed against the diff, not just the final text: every
  added `+` line touching `string.format`/`tostring`/`..` is inside `format_trace_line`, a
  different function — see below).
- **Risk:** none credible. Every new line in this batch is scalar arithmetic (`law_clamp`,
  `math.max`/`math.min`/`math.sqrt`/`math.abs`, comparisons) on locals already in registers — same
  cost class the last four passes have already accepted.
- **Action:** none.

#### Trace-line growth (`format_trace_line`)
- **Location:** `format_trace_line`, called from `run_active_frame`'s estimator-sample block.
- **Check:** the diff adds 5 new `tostring(l.*)` fields and removes 1 (net +4) to one of
  `format_trace_line`'s `string.format` calls (`floor_binding=%s terrain_routine=%s ias=%s …`).
  Confirmed every call site is still gated: `if ran and FLIGHT_TRACE_ENABLED then
  flight_trace_log(format_trace_line(...))` (line 5078–5079), and `FLIGHT_TRACE_ENABLED` is the
  same module-level flag the prior pass already verified never runs in normal flight.
- **Risk:** none at runtime — the extra `string.format` args and `tostring()` calls are the only
  allocation touched, and the whole call is skipped entirely unless a debug card turns tracing on.
  Growth here is cheap by design (the mechanism this project uses to get frame-internals into a
  trace without touching the hot path).
- **Action:** none.

#### `law_pedal_feedforward_rate` NaN guard (148b8df9)
- **Location:** `law_pedal_feedforward_rate`, collective term.
- **Check:** adds one `law_is_finite(u_c_rate)` scalar check to an existing `if
  collective_enabled then` branch, mirroring the guard already applied to the stick term.
- **Risk:** none — one extra boolean check, no allocation, not a new mechanism.
- **Action:** none.

#### `law_update` local-count ceiling — now the closest this series has come to the limit
- **Location:** `law_update` (lines 1311–3038 this tip), Lua 5.1's 200-local-per-function ceiling
  (hard compile-time error, not a runtime failure — but a real build-breaking risk, not a
  hypothetical one, once crossed).
- **Measurement:** independently recounted by the same methodology the prior four passes used
  (named `local` declarations in the function body + 5 parameters), on both ends of the range:
  - `b0afed44` (base): 143 body `local` statements + 5 params = **148/200 (74%)**.
  - `685c0c4a` (this tip): 166 body `local` statements + 5 params = **171/200 (85.5%)**.
  The implementer's own count in the fix-round commit message states **176/200**; the gap between
  171 (this count) and 176 (implementer's) is consistent with counting-convention differences (e.g.
  whether the two `for k, v in pairs(state)` loop variables are counted) rather than a disagreement
  about the trend — both counts land in the same 85–88% band, both well past the prior pass's
  measured 153/200.
- **Trend across the series:** 139 → 145 → 153 → 153 → **171–176**. This batch's growth (+18 to
  +23 locals) is **by far the largest single-batch jump in the series** — roughly the sum of the
  three previous batches' growth combined — driven by the number of independent new conditions this
  feature introduces (the height-scaled break release `s_h`, the routine/fast altitude-cap split,
  the pedal-margin-graded climb scale, the plain-shaper braking-distance ceiling, the two speed-up
  triggers, the VRS two-tier taper).
- **Risk:** credible and near-term, not hypothetical. The prior pass set a 90% (180/200) MONITOR
  threshold precisely because Lua 5.1 refuses to compile past 200 locals in one function — this is
  not a slowdown but a hard failure the moment the next addition pushes past it, and at the
  measured growth rate (this batch alone used more than half the remaining headroom from the
  153/200 baseline) the next similarly-sized BL-16 amendment is very likely to cross it. That failure
  mode is worse than the usual performance risk class this role screens for: it is a build-time
  wall, discovered only when `luac5.1 -p` (or DCS itself) refuses to load the file, mid-feature.
- **Action: NOW — split is due before the next addition, not merely worth monitoring.** Recommend
  flagging to Architect before BL-16's next law amendment lands: `law_update` has grown into several
  near-independent sub-computations (the heading/turn shaper; the altitude/terrain/floor-protection
  block; the speed shaper and its two speed-up triggers; the pedal-ceiling/margin block) that already
  read mostly from `state`/`measured`/`profile`/hoisted locals and write mostly to `next_state` or a
  handful of named outputs — each is a plausible candidate for extraction into its own
  `local function law_<stage>(...)` called from `law_update`, the same shape `law_terrain_w_floor`
  and `law_turn_rate_at_bank` already use. This is a structural change (how the law is decomposed,
  not what it computes), so it belongs with Architect, not as a Performance Reviewer-requested code
  edit.

### Verdict
APPROVED — MONITOR, with one change request: escalate the `law_update` local-count ceiling to
Architect for a splitting plan before the next BL-16 law amendment. Nothing in this batch's actual
runtime cost (allocations, string formatting, trace growth) is a regression or a credible risk —
every addition is bounded scalar arithmetic on the established pattern. The one real risk is
structural (the 200-local hard ceiling), not a runtime-cost finding, and is flagged rather than
blocking merge of this batch, which is itself safely under the limit.
