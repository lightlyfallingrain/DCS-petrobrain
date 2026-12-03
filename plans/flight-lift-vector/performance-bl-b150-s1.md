### Performance Review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game (Mi-24P/Petrovich); nothing reviewed here touches real hardware.

Batch: BL-B150 Stage 1 ("the lever is countered, in all flight") · one stage ·
`1f63dbab046970e1b826c70f470567306a832ad8..c98346651001f27499a5acc2938a7cd060648e0d` ·
`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, `flight_profile.lua`.

Hot path: `run_flight_control` (every DCS frame, ~140 Hz) and `law_update` (gated to `law_hz` ≈
30 Hz), inside DCS's Export environment. "No hard real-time budget in this phase" (root
`CLAUDE.md`; that constraint starts once Petrobrain Runtime work begins). Baseline cumulative cost
for this whole law (`performance-bl16-full.md`): ~130 µs of Lua-side CPU per second, judged not a
risk against DCS's per-frame budget. Prior local-count baseline: `performance-batch-
2026-12-01-predod.md`.

### Findings

#### New helpers (`law_stick_counter`, `law_raise_lag_s`, `law_lever_follow`) — bounded, no allocation, negligible added cost

- **Location:** `flight_control.lua` — `law_stick_counter` (new, ~6-knot table walk),
  `law_raise_lag_s` (new, O(1) scalar), `law_lever_follow` (new, O(1) scalar incl. one
  `math.exp`), all called once per `law_update` step (≈30 Hz), plus ~20 new scalar lines inline in
  `law_update` (the stick-counter/trim-pending/stick-lead block, the lowering-rate bound, the
  `u_c_want` rebasing).
- **Check:** `law_stick_counter` loops `#kmh` (the profile's `stick_counter_kmh` table, a fixed
  6-entry static config array, not something that grows at runtime) and returns four scalars by
  multiple return — no table constructed. `law_lever_follow`'s `math.exp` is a single library call
  per step, not in a loop. Grepped the whole diff for table constructors and `table.*` calls in
  `flight_control.lua`: none were added (`git diff ... | grep -E '^\+' | grep -E '\{|table\.'` —
  empty). The new state fields (`stick_lead`, `stick_trim_pending`, `u_c_lag`) are three more keys
  written into `next_state`, the table the law already allocates once per `law_update` call — not
  a new allocation site. Against the ~130 µs/s baseline (itself judged negligible against DCS's
  frame budget), a 6-iteration scalar loop plus one `exp()` call at 30 Hz is well under a
  measurable fraction of it.
- **Risk:** none credible. Bounded loop, no allocation, called at the already-accepted ~30 Hz
  cadence, not DCS's ~140 Hz frame rate.
- **Action:** none.

#### `stick_lead`, `stick_trim_pending`, `u_c_lag` — bounded, do not grow with flight time

- **Check:** `stick_lead` is clamped every step to `[-LEVER_TRAVEL × max_fade, 0.0]`
  (`law_clamp(stick_lead, -LEVER_TRAVEL * max_fade, 0.0)`). `stick_trim_pending` is capped above at
  `LEVER_TRAVEL × max_stay` on the lowering branch and only ever decays (by at most itself) on the
  raise branch, so it stays in `[0, LEVER_TRAVEL × max_stay]`. `u_c_lag` (`law_lever_follow`'s
  `lag`) is `want - lever` where `want` is itself clamped to `[-1, 1]` and `lever` sits between
  `u_c` and `want`; it decays toward 0 every raise step and is zeroed outright on a lowering or
  while a rank-1 guard holds the lever (`no_raise`). None of the three can ratchet upward over an
  arbitrarily long sortie — each is either re-clamped every step or structurally bounded by the
  lever's own ±1 travel.
- **Risk:** none credible — this was the one "growth with time" question worth checking given the
  new persistent per-state quantities, and all three are bounded by construction, not merely by
  observation over a short run.
- **Action:** none.

#### Trace fields (`stick_lead=`, `stick_trim_pending=`, `u_c_lag=`, `k_stick_stay=`, `k_stick_fade=`, `u_c_lag_s=`, `u_c_rate_want=`) — same gate as prior passes, zero cost when tracing is off

- **Check:** `format_trace_line` (which these seven fields were added to) is only ever called at
  `flight_control.lua:6347`, guarded by `if ran and FLIGHT_TRACE_ENABLED then`
  (`flight_control.lua:6346`) — the same gate the last several performance passes verified never
  runs in normal flight. The new fields cost nothing when `FLIGHT_TRACE_ENABLED` is false (the
  normal case); when tracing is on, it is seven more `tostring()`/`%s` substitutions in a
  `string.format` that was already doing dozens, at the same already-accepted ~30 Hz-or-slower
  tracing cadence.
- **Risk:** none.
- **Action:** none.

#### Lua 5.1 200-local compile-time ceiling — real, measured growth; still under every stated trigger, but worth a name check before Stage 2

- **Location:** `law_update` (`flight_control.lua:2980-4166`); the file's main chunk
  (module-level locals).
- **Check (measured, not estimated — `luac5.1 -p -l`'s own bytecode disassembly, same method as
  `performance-batch-2026-12-01-predod.md`):**
  - `law_update`: 5 params + 157 locals = **162/200 (81%)**, up from the prior pass's 150/200
    (75%) — **+12 locals from this one stage** (the stick-counter/lead/trim-pending block and the
    `u_c_want`/`lever_rate`/`lag_s` rebasing replaced, rather than purely added onto, the old
    "Fly it like the pilot" coupling block, but the net is still growth).
  - Main chunk (module-level locals): **173/200 (86.5%)**, up from 169/200 (84.5%) — **+4**,
    exactly the three new top-level helper functions plus the new `LEVER_TRAVEL` constant.
  - `law_altitude_shaper` (73 locals) and `law_speed_shaper` (24 locals): **unchanged** — this
    stage did not touch them, confirming the growth is localized to `law_update` and the module
    scope as expected.
  - `luac5.1 -p flight_control.lua` and `luac5.1 -p flight_profile.lua` both compile clean.
- **Risk:** not a runtime cost (the ceiling is a Lua 5.1 *compile-time* local-slot count, not a
  per-frame cost), but a real correctness-availability risk if crossed: past 200, the file fails
  to compile and mode 1 stops loading in DCS entirely — exactly the failure mode `[[BL-B151]]`
  documents for the main chunk and `[[BL-B147]]` fixed once for `law_update`. Neither of this
  stage's two counts has crossed a stated trigger: `[[BL-B151]]`'s own threshold for the main
  chunk is "before the count reaches about 190" (now 173, 17 locals of headroom); `law_update` has
  no open backlog item post-`[[BL-B147]]`'s split, but the split itself was triggered at
  171-176/200 — `law_update` is now at 162, approaching that same territory again after only one
  of BL-B150's six planned stages. The growth rate here (+12 to `law_update`, +4 to the main
  chunk, in one stage) is consistent with the historical pattern that previously required a split
  (BL-B147's own account: "139 → 145 → 153 → 153 → 171-176" over several batches, then split).
  Five more BL-B150 stages (2-6) are planned against this same file.
- **Action:** MONITOR, with a specific re-check point: re-run `luac5.1 -p -l` on `law_update` and
  the main chunk after Stage 2 (the next and largest remaining stage — the nose-rate and
  lever-give rank-1 guards), before Stage 3 lands. If `law_update` crosses roughly 175-180/200,
  escalate to Architect for a further split (the three existing per-axis-shaper extractions from
  `[[BL-B147]]` are the precedent and the pattern already proven not to change behaviour). If the
  main chunk reaches `[[BL-B151]]`'s own stated ~190, that backlog item's grouping refactor is due
  then, not before — no new backlog item needed; this finding just confirms BL-B151 is the right
  place and is 17 locals closer than the last measurement on file.

### Verdict
APPROVED — MONITOR. Stage 1's new per-frame/per-law-step work (the stick-counter table walk, the
raise lag, the lever-follow exponential catch-up, three new bounded state fields, seven gated
trace fields) is bounded, allocation-free, and negligible against the already-accepted ~130 µs/s
Lua-side baseline; none of the three new persistent state quantities can grow unboundedly over a
long sortie. The one real, measured risk is the Lua 5.1 200-local compile ceiling: `law_update` at
162/200 (81%, +12 this stage) and the main chunk at 173/200 (86.5%, +4 this stage). Neither has
crossed a stated trigger (`[[BL-B151]]`'s ~190 for the main chunk; `[[BL-B147]]`'s own 171-176
split point for `law_update`, not yet reached again), so nothing blocks this stage — but five more
BL-B150 stages are planned against the same file, and the growth rate this stage showed matches
the pattern that previously forced a split. Re-measure after Stage 2.
